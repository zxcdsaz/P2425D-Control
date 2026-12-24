"""真实硬件上的桥接自测（会短暂修改并恢复显示器参数）。

运行：python tools/bridge_selftest.py
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from p2425d.app import _enable_dpi_awareness  # noqa: E402
from p2425d.bridge import BridgeServer  # noqa: E402


def main() -> int:
    _enable_dpi_awareness()
    server = BridgeServer(port=0)
    port = server.start()
    base = f"http://127.0.0.1:{port}"
    failures: list[str] = []
    originals: dict = {}

    def check(cond: bool, label: str) -> None:
        print(("PASS " if cond else "FAIL ") + label)
        if not cond:
            failures.append(label)

    def get(path: str):
        with urllib.request.urlopen(base + path, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def post(payload: dict):
        req = urllib.request.Request(
            base + "/p2425d/action",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        started = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            data = json.loads(exc.read().decode("utf-8"))
            data["http_error"] = exc.code
        return data, time.perf_counter() - started

    def restore() -> None:
        if not originals:
            return
        for payload in (
            {"action": "brightness", "value": originals["brightness"]},
            {"action": "contrast", "value": originals["contrast"]},
            {"action": "sharpness", "value": originals["sharpness"]},
            {"action": "preset", "id": originals["preset"]},
        ):
            try:
                post(payload)
            except Exception:
                pass

    try:
        root = get("/")
        check(root.get("service") == "P2425D Bridge", "根路径返回服务信息")
        snap = get("/p2425d/status")
        print("初始状态:", {k: snap.get(k) for k in ("monitor", "brightness", "contrast", "sharpness", "preset", "input")})
        check(snap.get("ok") is True, "读取状态成功")
        check(snap.get("monitor") == "DELL P2425D", "识别到 DELL P2425D")
        check(len(snap.get("presets", [])) == 6 and len(snap.get("scenes", [])) == 4, "预设 6 项 / 场景 4 项")
        originals.update({k: snap[k] for k in ("brightness", "contrast", "sharpness", "preset")})

        r, dt = post({"action": "brightness", "delta": 5})
        check(r["ok"] and r["snapshot"]["brightness"] == originals["brightness"] + 5, f"亮度 +5%（{dt * 1000:.0f}ms）")
        check(dt < 2.5, "亮度动作耗时在 2.5 秒内")
        r, _ = post({"action": "brightness", "value": originals["brightness"]})
        check(r["ok"] and r["snapshot"]["brightness"] == originals["brightness"], "恢复亮度")

        r, _ = post({"action": "sharpness", "value": 55})
        expected_sharp = 60 if originals["sharpness"] != 60 else 50
        check(r["ok"] and r["snapshot"]["sharpness"] == expected_sharp, "锐度 55 被面板吸附到 60")
        r, _ = post({"action": "sharpness", "value": originals["sharpness"]})
        check(r["ok"] and r["snapshot"]["sharpness"] == originals["sharpness"], "恢复锐度")

        r, _ = post({"action": "contrast", "value": 0})
        check(r["ok"] and r["snapshot"]["contrast"] == 25, "对比度下限 25")
        r, _ = post({"action": "contrast", "delta": -5})
        check(r["ok"] and r["snapshot"]["contrast"] == 25 and "下限" in r["message"], "对比度到达下限后保持 25")
        r, _ = post({"action": "contrast", "value": originals["contrast"]})
        check(r["ok"] and r["snapshot"]["contrast"] == originals["contrast"], "恢复对比度")

        r, _ = post({"action": "preset", "id": "warm"})
        check(r["ok"] and r["snapshot"]["preset"] == "warm" and r["snapshot"]["preset_label"] == "暖色", "切换暖色预设")
        r, _ = post({"action": "preset", "id": "warm"})
        check(r["ok"] and "已经" in r["message"], "重复选择同一预设不重复写入")
        r, _ = post({"action": "preset", "id": originals["preset"]})
        check(r["ok"] and r["snapshot"]["preset"] == originals["preset"], "恢复原预设")

        r, dt = post({"action": "scene", "id": "night"})
        s = r["snapshot"]
        check(r["ok"] and (s["brightness"], s["contrast"], s["sharpness"], s["preset"]) == (22, 45, 40, "warm"), f"应用深夜护眼场景（{dt * 1000:.0f}ms）")
        check(dt < 2.9, "场景动作耗时在 2.9 秒内")
        restore()
        snap = get("/p2425d/status")
        check({k: snap[k] for k in originals} == originals, "场景后恢复原始状态")

        bad, _ = post({"action": "reset-factory"})
        check(bad["ok"] is False and "不支持" in bad["message"], "拒绝未知动作")
        bad, _ = post({"action": "brightness", "delta": 999})
        check(bad["ok"] is False, "拒绝越界步进")
        bad, _ = post({"action": "preset", "id": "nope"})
        check(bad["ok"] is False, "拒绝未知预设")
        bad, _ = post({"action": "brightness", "delta": 1.5})
        check(bad["ok"] is False, "拒绝非整数步进")
        bad, _ = post(["not", "an", "object"])
        check(bad.get("http_error") == 400, "非对象 JSON 返回 400")

        snap = get("/p2425d/status")
        size = len(json.dumps(snap, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        check(size < 4096, f"状态 JSON 体积 {size} 字节")
    finally:
        restore()
        server.stop()

    print("RESULT", "ALL PASS" if not failures else f"FAILURES: {failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
