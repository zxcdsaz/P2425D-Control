"""生成插件测试夹具：online.json / offline.json（从真实桥接快照或样例状态生成）。"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIX = ROOT / "fixtures"
FIX.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT.parent))

SAMPLE = {
    "ok": True,
    "monitor": "DELL P2425D",
    "model": "P2425D",
    "bridge_version": "1.0.0",
    "brightness": 59,
    "contrast": 59,
    "sharpness": 50,
    "gains": [100, 100, 100],
    "preset": "standard",
    "preset_label": "标准",
    "input": "HDMI",
    "input_code": 17,
    "inputs": [
        {"code": 15, "label": "DisplayPort"},
        {"code": 17, "label": "HDMI"},
    ],
    "presets": [
        {"id": "standard", "label": "标准"},
        {"id": "movie", "label": "电影"},
        {"id": "game", "label": "游戏"},
        {"id": "warm", "label": "暖色"},
        {"id": "cool", "label": "冷色"},
        {"id": "custom", "label": "自定义"},
    ],
    "scenes": [
        {"id": "office", "label": "日间办公"},
        {"id": "reading", "label": "阅读时光"},
        {"id": "cinema", "label": "影音之夜"},
        {"id": "night", "label": "深夜护眼"},
    ],
    "limits": {
        "brightness_min": 0,
        "contrast_min": 25,
        "contrast_max": 100,
        "gain_min": 30,
        "sharpness_step": 10,
        "sharpness_max": 100,
    },
    "updated_at": 1797316800,
}


def write(name: str, snapshot: dict) -> None:
    mock = {
        "settings": {},
        "storage": None,
        "now": 1797316800123,
        "sources": {"default": {"status": "ready", "text": json.dumps(snapshot, ensure_ascii=False)}},
    }
    (FIX / name).write_text(json.dumps(mock, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", FIX / name)


write("online.json", SAMPLE)
offline = {"ok": False, "monitor": None, "error": "显示器没有响应 DDC/CI 指令，请确认显示器已开机且 OSD → 其他 → DDC/CI 已开启。", "bridge_version": "1.0.0", "updated_at": 1797316800}
write("offline.json", offline)
admin = dict(SAMPLE, brightness=100, contrast=25, sharpness=100, preset="custom", preset_label="自定义", updated_at=1797316860)
write("boundaries.json", admin)
