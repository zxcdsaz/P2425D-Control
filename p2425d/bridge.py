"""本机回环桥接：让岛仔（Daozai）插件通过 DDC/CI 读取并控制 P2425D。

岛仔的 JS 插件运行在沙箱里，不能直接调用 Win32 / dxva2。它可以通过官方 SDK 的
「回环数据源 + 本机动作代理」访问本服务：

    GET  /p2425d/status   读取当前画面状态（亮度、对比度、锐度、预设、输入源等）
    POST /p2425d/action   执行一次受限的写入动作（亮度/对比度/锐度步进、预设、内置场景、输入源切换）

服务只监听 127.0.0.1，动作参数经过严格校验，不提供任意命令或文件访问。
也可以直接运行 `python -m p2425d.bridge`（或 P2425D Bridge.exe）作为独立后台服务。
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import __version__
from .capabilities import (
    FALLBACK_P2425D_CAPS,
    VCP_BLUE_GAIN,
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_GREEN_GAIN,
    VCP_INPUT,
    VCP_PRESET_ACTIVE,
    VCP_RED_GAIN,
    VCP_SHARPNESS,
    CapabilityParseError,
    MonitorInfo,
    build_monitor_info,
    clamp_snap,
    decode_input,
    feature_range,
    parse_capabilities,
)
from .ddc import DDC_BUS_LOCK, DDCDevice, DDCError, SETTLE_SECONDS, VcpReading, enumerate_displays, get_display_timing
from .scenes import BUILTIN_BY_ID

DEFAULT_BRIDGE_HOST = "127.0.0.1"
DEFAULT_BRIDGE_PORT = 39779
STATUS_PATH = "/p2425d/status"
ACTION_PATH = "/p2425d/action"
MAX_REQUEST_BYTES = 16 * 1024

_VALUE_ACTIONS = {
    "brightness": (VCP_BRIGHTNESS, "brightness", "亮度", "%", 10),
    "contrast": (VCP_CONTRAST, "contrast", "对比度", "%", 10),
    "sharpness": (VCP_SHARPNESS, "sharpness", "锐度", "", 30),
}
_READ_CODES = (
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_SHARPNESS,
    VCP_RED_GAIN,
    VCP_GREEN_GAIN,
    VCP_BLUE_GAIN,
    VCP_INPUT,
    VCP_PRESET_ACTIVE,
)


class BridgeError(RuntimeError):
    """桥接服务层错误。"""


class BridgeInputError(ValueError):
    """动作请求格式不合法。"""


def _friendly_error(exc: Exception) -> str:
    if isinstance(exc, (DDCError, BridgeError)):
        text = str(exc)
        if isinstance(exc, BridgeError):
            return text
        return "显示器没有响应 DDC/CI 指令，请确认显示器已开机且 OSD → 其他 → DDC/CI 已开启。"
    return f"显示桥接出错：{exc}"


def _error_snapshot(message: str) -> dict:
    return {
        "ok": False,
        "monitor": None,
        "error": message,
        "bridge_version": __version__,
        "updated_at": int(time.time()),
    }


def _as_int(value, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BridgeInputError(f"{field} 需要是整数")
    if isinstance(value, float) and not value.is_integer():
        raise BridgeInputError(f"{field} 需要是整数")
    ivalue = int(value)
    if abs(ivalue) > 100000:
        raise BridgeInputError(f"{field} 超出范围")
    return ivalue


class BridgeService:
    """串行访问 DDC/CI 的服务核心（线程安全）。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._device: DDCDevice | None = None
        self._info: MonitorInfo | None = None
        self._snapshot: dict | None = None
        self._snapshot_time = 0.0
        self._last_ok: dict | None = None
        self._link_down = False

    # ------------------------------------------------------------------ 连接与快照
    def _close_locked(self) -> None:
        if self._device is not None:
            try:
                self._device.close()
            except Exception:
                pass
        self._device = None
        self._info = None

    def close(self) -> None:
        with self._lock:
            self._close_locked()

    def _connect_locked(self) -> None:
        self._close_locked()
        try:
            devices = enumerate_displays()
        except DDCError as exc:
            raise BridgeError(_friendly_error(exc)) from exc
        if not devices:
            raise BridgeError("没有找到显示器，请检查视频线并确认显示器已开机。")

        best: tuple[DDCDevice, MonitorInfo] | None = None
        chosen: tuple[DDCDevice, MonitorInfo] | None = None
        for dev in devices:
            hint = "P2425D" in (dev.description or "").upper()
            fallback = False
            raw = None
            if hint:
                # P2425D 的 CAPABILITIES 请求在部分显卡/驱动上要花 1.8 秒以上，
                # 会超过岛仔对本机回环 GET 的 2 秒预算；桥接只服务 P2425D，直接用实测能力表。
                raw = FALLBACK_P2425D_CAPS
            else:
                try:
                    raw = dev.read_capabilities()
                except Exception:
                    raw = None
            if not raw:
                continue
            try:
                parsed = parse_capabilities(raw)
            except CapabilityParseError:
                continue
            info = build_monitor_info(
                parsed,
                description=dev.description,
                device_name=dev.device_name,
                primary=dev.primary,
                timing=get_display_timing(dev.device_name),
                fallback_caps=fallback,
            )
            candidate = (dev, info)
            if info.is_p2425d:
                chosen = candidate
                break
            if best is None:
                best = candidate

        chosen = chosen or best
        for dev in devices:
            if chosen is None or dev is not chosen[0]:
                try:
                    dev.close()
                except Exception:
                    pass
        if chosen is None:
            raise BridgeError("显示器没有返回可用的 DDC/CI 能力信息，请确认 OSD 中的 DDC/CI 已开启。")

        dev, info = chosen
        self._device = dev
        self._info = info

    def _read_values_locked(self, info: MonitorInfo) -> dict[int, VcpReading]:
        assert self._device is not None
        dev = self._device
        readings: dict[int, VcpReading] = {}
        codes = [code for code in _READ_CODES if info.has(code)]
        for index, code in enumerate(codes):
            try:
                readings[code] = dev.read_vcp(code)
            except DDCError:
                if index == 0:
                    raise
                continue
        return readings

    def _read_after_write_locked(
        self,
        code: int,
        expected: int | None = None,
        tries: int = 4,
        delay: float = 0.09,
    ) -> VcpReading | None:
        assert self._device is not None
        last: VcpReading | None = None
        last_exc: DDCError | None = None
        for attempt in range(tries):
            try:
                last = self._device.read_vcp(code, retries=1)
                last_exc = None
            except DDCError as exc:
                last_exc = exc
            else:
                if expected is None or last.current == expected:
                    return last
            if attempt < tries - 1:
                time.sleep(delay)
        if last is None and last_exc is not None:
            raise last_exc
        return last

    def _build_snapshot(self, info: MonitorInfo, readings: dict[int, VcpReading]) -> dict:
        preset_item = info.preset_by_e2.get(readings[VCP_PRESET_ACTIVE].current) if VCP_PRESET_ACTIVE in readings else None
        preset_id = preset_item.id if preset_item else None
        preset_label = preset_item.label if preset_item else "—"
        input_code = decode_input(readings[VCP_INPUT].current, info) if VCP_INPUT in readings else None
        input_label = next((opt.label for opt in info.inputs if opt.code == input_code), "—")
        if VCP_BRIGHTNESS not in readings:
            raise BridgeError("显示器没有返回亮度读数")
        contrast_rng = feature_range(info, VCP_CONTRAST, 100)
        gain_rng = feature_range(info, VCP_RED_GAIN, 100)
        sharp_rng = feature_range(info, VCP_SHARPNESS, 100)
        gains = [
            readings[VCP_RED_GAIN].current if VCP_RED_GAIN in readings else 100,
            readings[VCP_GREEN_GAIN].current if VCP_GREEN_GAIN in readings else 100,
            readings[VCP_BLUE_GAIN].current if VCP_BLUE_GAIN in readings else 100,
        ]
        return {
            "ok": True,
            "monitor": info.display_name,
            "model": info.model,
            "bridge_version": __version__,
            "brightness": readings[VCP_BRIGHTNESS].current,
            "contrast": readings[VCP_CONTRAST].current if VCP_CONTRAST in readings else None,
            "sharpness": readings[VCP_SHARPNESS].current if VCP_SHARPNESS in readings else None,
            "gains": gains,
            "preset": preset_id,
            "preset_label": preset_label,
            "input": input_label,
            "input_code": input_code,
            "inputs": [{"code": opt.code, "label": opt.label} for opt in info.inputs],
            "presets": [{"id": item.id, "label": item.label} for item in info.presets],
            "scenes": [{"id": sid, "label": scene.name} for sid, scene in BUILTIN_BY_ID.items()],
            "limits": {
                "brightness_min": feature_range(info, VCP_BRIGHTNESS, 100).minimum,
                "contrast_min": contrast_rng.minimum,
                "contrast_max": contrast_rng.maximum,
                "gain_min": gain_rng.minimum,
                "sharpness_step": sharp_rng.step,
                "sharpness_max": sharp_rng.maximum,
            },
            "updated_at": int(time.time()),
        }

    def _refresh_snapshot_locked(self) -> dict:
        try:
            if self._device is None or self._info is None:
                self._connect_locked()
            assert self._info is not None
            readings = self._read_values_locked(self._info)
            if not readings:
                raise BridgeError("无法读取显示器的当前参数。")
            snapshot = self._build_snapshot(self._info, readings)
            self._snapshot = snapshot
            self._last_ok = snapshot
            self._snapshot_time = time.monotonic()
            return copy.deepcopy(snapshot)
        except Exception as exc:
            self._close_locked()
            snapshot = _error_snapshot(_friendly_error(exc))
            self._snapshot = snapshot
            self._snapshot_time = time.monotonic()
            return copy.deepcopy(snapshot)

    def snapshot(self, max_age: float = 0.4) -> dict:
        """返回最新快照；短时间内的连续读取复用缓存，避免频繁占用 DDC 总线。"""
        with DDC_BUS_LOCK, self._lock:
            if self._snapshot is not None and (time.monotonic() - self._snapshot_time) < max_age:
                return copy.deepcopy(self._snapshot)
            return self._refresh_snapshot_locked()

    # ------------------------------------------------------------------ 写入辅助
    def _write_value_locked(self, code: int, target: int, label: str, unit: str) -> tuple[bool, str, int | None]:
        """写入并回读一个连续数值，返回 (ok, message, actual)。"""
        assert self._device is not None
        dev = self._device
        try:
            dev.write_vcp(code, target)
            time.sleep(SETTLE_SECONDS)
            reading = self._read_after_write_locked(code, expected=target)
        except DDCError as exc:
            self._link_down = True
            return False, _friendly_error(exc), None
        if reading is None:
            self._link_down = True
            return False, f"写入{label}后没有读回数值", None
        actual = reading.current
        if actual == target:
            return True, f"{label}已调整为 {actual}{unit}", actual
        return False, f"显示器返回了 {actual}{unit}，没有应用 {target}{unit}", actual

    def _write_preset_locked(self, info: MonitorInfo, item, force: bool = True, current_preset: str | None = None) -> tuple[bool, str]:
        assert self._device is not None
        if not force and current_preset == item.id:
            return True, f"色彩预设已经是「{item.label}」"
        dev = self._device
        try:
            dev.write_vcp(item.write_code, item.write_value)
            time.sleep(SETTLE_SECONDS)
            if info.has(VCP_PRESET_ACTIVE):
                reading = self._read_after_write_locked(VCP_PRESET_ACTIVE, expected=item.e2_value, tries=5, delay=0.08)
                if reading is None:
                    self._link_down = True
                    return False, "切换预设后没有读回当前预设"
                if reading.current != item.e2_value:
                    other = info.preset_by_e2.get(reading.current)
                    other_label = other.label if other else f"0x{reading.current:02X}"
                    return False, f"显示器返回了其他预设（{other_label}），请重试"
            else:
                reading = self._read_after_write_locked(item.write_code, expected=item.write_value)
                if reading is None:
                    self._link_down = True
                    return False, "切换预设后没有读回数值"
                if reading.current != item.write_value:
                    return False, "显示器没有应用这个色彩预设"
        except DDCError as exc:
            self._link_down = True
            return False, _friendly_error(exc)
        return True, f"色彩预设已切换为「{item.label}」"

    def _do_value_action(self, info: MonitorInfo, action: str, payload: dict, before: dict, after: dict) -> tuple[bool, str]:
        code, attr, label, unit, max_delta = _VALUE_ACTIONS[action]
        if not info.has(code):
            raise BridgeInputError("当前显示器不支持这项控制")
        current = before.get(attr)
        if not isinstance(current, int):
            raise BridgeInputError(f"当前{label}读数不可用")
        if "value" in payload and payload["value"] is not None:
            requested = _as_int(payload["value"], "value")
        elif "delta" in payload and payload["delta"] is not None:
            delta = _as_int(payload["delta"], "delta")
            if delta == 0 or abs(delta) > max_delta:
                raise BridgeInputError("步进超出允许范围")
            requested = current + delta
        else:
            raise BridgeInputError("缺少 value 或 delta")
        rng = feature_range(info, code, 100)
        target = clamp_snap(requested, rng)
        if target == current:
            if action == "contrast" and current == rng.minimum:
                return True, f"对比度已经是下限 {current}{unit}"
            return True, f"{label}已经是 {current}{unit}"
        ok, message, actual = self._write_value_locked(code, target, label, unit)
        if actual is not None:
            after[attr] = actual
        return ok, message

    def _do_input_action(self, info: MonitorInfo, code: int, before: dict, after: dict) -> tuple[bool, str]:
        option = next((opt for opt in info.inputs if opt.code == code), None)
        if option is None:
            raise BridgeInputError("当前显示器不支持这个输入源")
        label = option.label
        if before.get("input_code") == code:
            return True, f"当前已经使用 {label}"
        assert self._device is not None
        try:
            self._device.write_vcp(VCP_INPUT, code)
        except DDCError:
            self._link_down = True
            return False, _friendly_error(DDCError())
        last: VcpReading | None = None
        link_error = False
        for attempt in range(6):
            time.sleep(0.20 if attempt == 0 else 0.16)
            try:
                last = self._device.read_vcp(VCP_INPUT, retries=1)
            except DDCError:
                link_error = True
                break
            if decode_input(last.current, info) == code:
                break
        if link_error:
            # 切到另一路输入后，本机所在输入的 DDC 通道会消失——这通常意味着切换已生效。
            after["input"] = label
            after["input_code"] = code
            after["input_unverified"] = True
            return True, f"已发送切换到 {label} 的命令；当前接口无响应时请用显示器摇杆切回"
        if last is None:
            self._link_down = True
            return False, "切换输入源后没有读回数值"
        new_code = decode_input(last.current, info)
        new_label = next((opt.label for opt in info.inputs if opt.code == new_code), "—")
        after["input"] = new_label
        after["input_code"] = new_code
        after.pop("input_unverified", None)
        if new_code == code:
            return True, f"已切换到 {label}"
        return False, f"显示器仍停留在 {new_label}，输入源没有切换"

    def _do_scene_action(self, info: MonitorInfo, scene_id: str, after: dict) -> tuple[bool, str]:
        scene = BUILTIN_BY_ID.get(scene_id)
        if scene is None:
            raise BridgeInputError("未知的场景")
        failures: list[str] = []
        # 先切色彩预设，再写亮度、对比度、锐度；每个写入都回读，随后用实际值更新快照。
        preset_item = info.preset(scene.preset_id)
        if preset_item is not None:
            ok, _msg = self._write_preset_locked(info, preset_item, force=True)
            if ok:
                after["preset"] = preset_item.id
                after["preset_label"] = preset_item.label
            else:
                failures.append("色彩预设")
        for code, attr, target_value, label, unit in (
            (VCP_BRIGHTNESS, "brightness", scene.brightness, "亮度", "%"),
            (VCP_CONTRAST, "contrast", scene.contrast, "对比度", "%"),
            (VCP_SHARPNESS, "sharpness", scene.sharpness, "锐度", ""),
        ):
            if not info.has(code):
                continue
            rng = feature_range(info, code, 100)
            target = clamp_snap(target_value, rng)
            ok, _msg, actual = self._write_value_locked(code, target, label, unit)
            if actual is not None:
                after[attr] = actual
            if not ok:
                failures.append(label)
            if self._link_down:
                break
        if failures:
            return False, f"「{scene.name}」有 {len(failures)} 项未生效"
        return True, f"已应用「{scene.name}」"

    # ------------------------------------------------------------------ 动作入口
    def perform(self, payload: dict) -> dict:
        """执行一个动作并返回回执：{ok, message, snapshot}。"""
        with DDC_BUS_LOCK, self._lock:
            try:
                if not isinstance(payload, dict):
                    raise BridgeInputError("请求必须是 JSON 对象")
                action = payload.get("action")
                if not isinstance(action, str) or not action:
                    raise BridgeInputError("缺少 action 字段")
                if action == "refresh":
                    snap = self._refresh_snapshot_locked()
                    return {
                        "ok": bool(snap.get("ok")),
                        "message": "已刷新" if snap.get("ok") else snap.get("error", "刷新失败"),
                        "snapshot": snap,
                    }
                if action not in ("brightness", "contrast", "sharpness", "preset", "scene", "input"):
                    raise BridgeInputError("不支持的 action")

                before = self.snapshot(0.4)
                if not before.get("ok") or self._info is None or self._device is None:
                    message = before.get("error", "显示器未连接")
                    return {"ok": False, "message": message, "snapshot": before}
                info = self._info
                after = copy.deepcopy(before)
                self._link_down = False

                if action in _VALUE_ACTIONS:
                    ok, message = self._do_value_action(info, action, payload, before, after)
                elif action == "preset":
                    preset_id = payload.get("id")
                    if not isinstance(preset_id, str):
                        raise BridgeInputError("缺少预设 id")
                    item = info.preset(preset_id)
                    if item is None:
                        raise BridgeInputError("未知的色彩预设")
                    ok, message = self._write_preset_locked(info, item, force=False, current_preset=before.get("preset"))
                    if ok:
                        after["preset"] = item.id
                        after["preset_label"] = item.label
                elif action == "input":
                    code = _as_int(payload.get("code"), "code")
                    ok, message = self._do_input_action(info, code, before, after)
                else:
                    scene_id = payload.get("id")
                    if not isinstance(scene_id, str):
                        raise BridgeInputError("缺少场景 id")
                    ok, message = self._do_scene_action(info, scene_id, after)

                if self._link_down:
                    self._close_locked()
                    error_snapshot = _error_snapshot(message if not ok else "写入后显示器没有响应")
                    self._snapshot = error_snapshot
                    self._snapshot_time = time.monotonic()
                    return {"ok": False, "message": error_snapshot["error"], "snapshot": copy.deepcopy(error_snapshot)}
                after["updated_at"] = int(time.time())
                self._snapshot = copy.deepcopy(after)
                self._last_ok = copy.deepcopy(after)
                self._snapshot_time = time.monotonic()
                return {"ok": bool(ok), "message": message, "snapshot": after}
            except BridgeInputError as exc:
                fallback = copy.deepcopy(self._last_ok) if self._last_ok else _error_snapshot("")
                return {"ok": False, "message": str(exc), "snapshot": fallback}
            except Exception as exc:
                fallback = copy.deepcopy(self._last_ok) if self._last_ok else _error_snapshot("")
                return {"ok": False, "message": f"显示桥接出错：{exc}", "snapshot": fallback}


# --------------------------------------------------------------------------- HTTP 服务


class _BridgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, handler, service: BridgeService, verbose: bool = False):
        self.service = service
        self.verbose = verbose
        super().__init__(address, handler)

    def server_bind(self):
        # Windows 的 SO_REUSEADDR 允许多个进程同时监听同一端口；桥接需要独占，
        # 这样「第二个实例」会立即失败，GUI 也能据此发现已有桥接在运行。
        if os.name == "nt":
            self.allow_reuse_address = False
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class _BridgeHandler(BaseHTTPRequestHandler):
    server_version = f"P2425DBridge/{__version__}"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # 默认静默，避免污染 GUI 控制台
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    def _send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass
        self.close_connection = True

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == STATUS_PATH:
            self._send_json(200, self.server.service.snapshot())  # type: ignore[attr-defined]
        elif path == "/":
            self._send_json(200, {"ok": True, "service": "P2425D Bridge", "version": __version__, "status": STATUS_PATH})
        else:
            self._send_json(404, {"ok": False, "error": "未知路径"})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path != ACTION_PATH:
            self._send_json(404, {"ok": False, "error": "未知路径"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length <= 0 or length > MAX_REQUEST_BYTES:
            self._send_json(400, {"ok": False, "error": "请求体为空或过大"})
            return
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            self._send_json(400, {"ok": False, "error": "请求不是有效的 JSON"})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"ok": False, "error": "请求必须是 JSON 对象"})
            return
        result = self.server.service.perform(payload)  # type: ignore[attr-defined]
        self._send_json(200, result)

    def do_OPTIONS(self) -> None:
        self.send_response(405)
        self.send_header("Allow", "GET, POST")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_PUT(self) -> None:
        self._send_json(405, {"ok": False, "error": "仅支持 GET 与 POST"})

    do_DELETE = do_PUT
    do_PATCH = do_PUT


class BridgeServer:
    """在后台线程运行回环 HTTP 服务。"""

    def __init__(self, host: str = DEFAULT_BRIDGE_HOST, port: int = DEFAULT_BRIDGE_PORT, verbose: bool = False) -> None:
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("桥接服务只允许监听本机回环地址")
        self.host = host
        self.port = int(port)
        self.verbose = verbose
        self.service = BridgeService()
        self._httpd: _BridgeHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.bound_port: int | None = None

    def start(self) -> int:
        """启动服务并返回实际监听端口；端口被占用时抛出 OSError。"""
        if self._httpd is not None:
            return self.bound_port or self.port
        httpd = _BridgeHTTPServer((self.host, self.port), _BridgeHandler, self.service, verbose=self.verbose)
        self._httpd = httpd
        self.bound_port = int(httpd.server_address[1])
        self._thread = threading.Thread(target=httpd.serve_forever, name="p2425d-bridge", daemon=True)
        self._thread.start()
        return self.bound_port

    def stop(self) -> None:
        httpd, self._httpd = self._httpd, None
        if httpd is not None:
            try:
                httpd.shutdown()
                httpd.server_close()
            except Exception:
                pass
        self.service.close()

    @property
    def running(self) -> bool:
        return self._httpd is not None

    @property
    def status_url(self) -> str:
        port = self.bound_port or self.port
        return f"http://{self.host}:{port}{STATUS_PATH}"


def probe_bridge(host: str = DEFAULT_BRIDGE_HOST, port: int = DEFAULT_BRIDGE_PORT, timeout: float = 0.8) -> bool:
    """检查端口上是否已经有一个 P2425D Bridge 在运行。"""
    import urllib.request

    url = f"http://{host}:{port}/"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read(512).decode("utf-8"))
            return bool(isinstance(data, dict) and data.get("service") == "P2425D Bridge")
    except Exception:
        return False


def start_or_reuse_bridge(host: str = DEFAULT_BRIDGE_HOST, port: int = DEFAULT_BRIDGE_PORT, verbose: bool = False) -> tuple[BridgeServer | None, bool]:
    """供 GUI 调用：启动桥接；若端口已被另一个桥接占用则返回 (None, True)。"""
    server = BridgeServer(host, port, verbose=verbose)
    try:
        server.start()
        return server, False
    except OSError:
        if probe_bridge(host, port):
            return None, True
        return None, False


def start_bridge_from_env(no_bridge: bool = False) -> BridgeServer | None:
    """桌面程序（完整版 / 浮条）启动时调用的桥接启动器。"""
    if no_bridge or os.environ.get("P2425D_NO_BRIDGE"):
        return None
    try:
        port = int(os.environ.get("P2425D_BRIDGE_PORT", str(DEFAULT_BRIDGE_PORT)))
    except ValueError:
        port = DEFAULT_BRIDGE_PORT
    try:
        server, _reused = start_or_reuse_bridge(port=port)
        return server
    except Exception:
        return None


# --------------------------------------------------------------------------- 命令行入口


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="p2425d-bridge",
        description="P2425D 控制中心 · 岛仔插件本机桥接（仅监听 127.0.0.1）",
    )
    parser.add_argument("--host", default=DEFAULT_BRIDGE_HOST, choices=["127.0.0.1", "localhost", "::1"])
    parser.add_argument("--port", type=int, default=DEFAULT_BRIDGE_PORT)
    parser.add_argument("--verbose", action="store_true", help="打印每个 HTTP 请求")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    from .app import _enable_dpi_awareness

    _enable_dpi_awareness()
    server = BridgeServer(args.host, args.port, verbose=args.verbose)
    try:
        port = server.start()
    except OSError as exc:
        print(f"无法监听 {args.host}:{args.port}：{exc}")
        if probe_bridge(args.host, args.port):
            print("检测到同端口的 P2425D Bridge 已经在运行，无需重复启动。")
            return 0
        return 2

    print("P2425D Bridge 正在运行")
    print(f"  读取地址：http://{args.host}:{port}{STATUS_PATH}")
    print(f"  写入路径：POST http://{args.host}:{port}{ACTION_PATH}")
    print("  只监听本机回环地址，不访问网络；按 Ctrl+C 退出。", flush=True)
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        print("\n正在停止…")
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
