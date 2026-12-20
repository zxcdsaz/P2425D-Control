"""DDC/CI 控制器：单线程串行执行所有读写，向界面发射 Qt 信号。

设计要点（均来自 P2425D 真机行为）：
  * 每次写入后等待约 0.22 秒再回读，界面永远显示回读值而不是请求值；
  * 面板会吸附数值（锐度 55 → 60），吸附属于成功；
  * 0xE2 只读，用来确认当前预设；切换 RGB 增益会自动进入“自定义”预设；
  * 切换输入源 / 待机 / 关机后 DDC 链路可能消失，此时按“已发送”处理。
"""
from __future__ import annotations

import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QObject, Signal

from .capabilities import (
    CONTINUOUS_CODES,
    CORE_STATE_CODES,
    FALLBACK_P2425D_CAPS,
    INFO_CODES,
    QUICK_REFRESH_CODES,
    VCP_BLUE_GAIN,
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_FACTORY_RESET,
    VCP_GREEN_GAIN,
    VCP_INPUT,
    VCP_OSD_LANGUAGE,
    VCP_POWER,
    VCP_PRESET_ACTIVE,
    VCP_RED_GAIN,
    VCP_RESET_COLOR,
    VCP_RESET_LUMINANCE,
    VCP_SHARPNESS,
    CapabilityParseError,
    MonitorInfo,
    build_monitor_info,
    clamp_snap,
    decode_input,
    feature_range,
    input_label,
    parse_capabilities,
    power_label,
)
from .ddc import (
    DDC_BUS_LOCK,
    DDCDevice,
    DDCError,
    SETTLE_SECONDS,
    VcpReading,
    enumerate_displays,
    get_display_timing,
)
from .scenes import Scene

_STATE_ATTRS: dict[int, str] = {
    VCP_BRIGHTNESS: "brightness",
    VCP_CONTRAST: "contrast",
    VCP_SHARPNESS: "sharpness",
    VCP_RED_GAIN: "gain_red",
    VCP_GREEN_GAIN: "gain_green",
    VCP_BLUE_GAIN: "gain_blue",
}
_GAIN_CODES = (VCP_RED_GAIN, VCP_GREEN_GAIN, VCP_BLUE_GAIN)
_RESET_COMMANDS = {
    VCP_FACTORY_RESET: ("恢复出厂设置", 4.0),
    VCP_RESET_LUMINANCE: ("重置亮度 / 对比度", 1.2),
    VCP_RESET_COLOR: ("重置颜色", 1.2),
}


@dataclass
class MonitorState:
    brightness: int | None = None
    contrast: int | None = None
    sharpness: int | None = None
    gain_red: int | None = None
    gain_green: int | None = None
    gain_blue: int | None = None
    preset_id: str | None = None
    input_code: int | None = None
    language: int | None = None
    power: int | None = None
    raw: dict[int, VcpReading] = field(default_factory=dict)
    updated_at: float = 0.0

    def clone(self) -> "MonitorState":
        return replace(self, raw=dict(self.raw))


@dataclass
class WriteResult:
    kind: str  # value / preset / input / language / power / command / scene
    ok: bool
    message: str = ""
    detail: str = ""
    code: int | None = None
    requested: int | None = None
    actual: int | None = None
    snapped: bool = False
    unverified: bool = False
    preset_id: str | None = None
    input_code: int | None = None
    scene_id: str | None = None
    title: str = ""
    target_label: str = ""
    items: list["WriteResult"] = field(default_factory=list)


def _ddc_failure_message(exc: Exception | None = None) -> str:
    base = "显示器没有响应 DDC/CI 指令。请确认显示器已开机，并在 OSD → 其他 → DDC/CI 中开启 DDC/CI。"
    if exc is not None and str(exc):
        return base
    return base


class DDCController(QObject):
    connecting = Signal()
    connected = Signal(object, object)  # MonitorInfo, MonitorState
    connect_failed = Signal(str)
    state_changed = Signal(object)  # MonitorState
    write_finished = Signal(object)  # WriteResult
    link_changed = Signal(bool, str)  # ok, 状态说明
    write_started = Signal()
    busy_changed = Signal(bool)

    _op_done = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="p2425d-ddc")
        self._pending = 0
        self._closed = False
        self._device: DDCDevice | None = None
        self._info: MonitorInfo | None = None
        self._state: MonitorState | None = None
        self.link_ok = False
        self._op_done.connect(self._on_op_done)

    # ------------------------------------------------------------------ 任务调度

    @property
    def info(self) -> MonitorInfo | None:
        return self._info

    @property
    def state(self) -> MonitorState | None:
        return self._state

    @property
    def has_pending(self) -> bool:
        return self._pending > 0

    def _submit(self, fn, *args, write: bool = False) -> None:
        if self._closed:
            return
        self._pending += 1
        if self._pending == 1:
            self.busy_changed.emit(True)
        if write:
            self.write_started.emit()
        self._executor.submit(self._run_task, fn, args)

    def _run_task(self, fn, args) -> None:
        try:
            with DDC_BUS_LOCK:
                fn(*args)
        except Exception:
            traceback.print_exc()
        finally:
            self._op_done.emit()

    def _on_op_done(self) -> None:
        self._pending = max(0, self._pending - 1)
        if self._pending == 0:
            self.busy_changed.emit(False)

    # ------------------------------------------------------------------ 公共 API

    def connect_monitor(self) -> None:
        self.connecting.emit()
        self._submit(self._task_connect)

    def rescan(self) -> None:
        self.connect_monitor()

    def refresh(self, full: bool = False) -> None:
        if self._closed:
            return
        self._submit(self._task_refresh, full)

    def set_value(self, code: int, value: int) -> None:
        self._submit(self._task_set_value, int(code), int(value), write=True)

    def set_preset(self, preset_id: str) -> None:
        self._submit(self._task_set_preset, str(preset_id), write=True)

    def set_input(self, code: int) -> None:
        self._submit(self._task_set_input, int(code), write=True)

    def set_language(self, value: int) -> None:
        self._submit(self._task_set_language, int(value), write=True)

    def set_power(self, value: int) -> None:
        self._submit(self._task_set_power, int(value), write=True)

    def run_command(self, code: int) -> None:
        self._submit(self._task_command, int(code), write=True)

    def apply_scene(self, scene: Scene) -> None:
        self._submit(self._task_apply_scene, scene.to_dict(), write=True)

    def shutdown(self) -> None:
        self._closed = True
        try:
            self._executor.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass

    # ------------------------------------------------------------------ 连接与刷新

    def _close_device(self) -> None:
        if self._device is not None:
            try:
                self._device.close()
            except Exception:
                pass
        self._device = None
        self.link_ok = False

    def _task_connect(self) -> None:
        self._close_device()
        self._info = None
        self._state = None
        try:
            devices = enumerate_displays()
        except DDCError as exc:
            self.connect_failed.emit(str(exc))
            return
        except Exception as exc:
            self.connect_failed.emit(f"枚举显示器时出错：{exc}")
            return

        if not devices:
            self.connect_failed.emit(
                "没有找到显示器。请检查视频线连接，并确认显示器已开机；"
                "如果使用扩展坞或转接器，请尝试直接连接电脑。"
            )
            return

        best: tuple[DDCDevice, MonitorInfo] | None = None
        p2425: tuple[DDCDevice, MonitorInfo] | None = None

        for dev in devices:
            desc_hint = "P2425D" in (dev.description or "").upper()
            fallback = False
            raw = None
            if desc_hint:
                # P2425D 的 CAPABILITIES 请求在部分驱动上要 1.8 秒以上；直接使用真机实测的能力表，
                # 让启动更快，也兼容个别转接器下能力字符串读取失败的情况。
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
                if desc_hint and not fallback:
                    try:
                        parsed = parse_capabilities(FALLBACK_P2425D_CAPS)
                        raw = FALLBACK_P2425D_CAPS
                        fallback = True
                    except CapabilityParseError:
                        continue
                else:
                    continue
            timing = get_display_timing(dev.device_name)
            info = build_monitor_info(
                parsed,
                description=dev.description,
                device_name=dev.device_name,
                primary=dev.primary,
                timing=timing,
                fallback_caps=fallback,
            )
            candidate = (dev, info)
            if info.is_p2425d:
                p2425 = candidate
                break
            if best is None:
                best = candidate

        chosen = p2425 or best
        for dev in devices:
            if chosen is None or dev is not chosen[0]:
                try:
                    dev.close()
                except Exception:
                    pass
        if chosen is None:
            self.connect_failed.emit(
                "显示器未返回可用的 DDC/CI 能力信息。请确认 OSD → 其他 → DDC/CI 处于开启状态，"
                "然后重试；如果经过扩展坞或转接器，请尝试直连。"
            )
            return

        dev, info = chosen
        try:
            state = self._read_initial_state(dev, info)
        except DDCError as exc:
            dev.close()
            self.connect_failed.emit(_ddc_failure_message(exc))
            return
        except Exception as exc:
            dev.close()
            self.connect_failed.emit(f"读取显示器状态失败：{exc}")
            return

        self._device = dev
        self._info = info
        self._state = state
        self.link_ok = True
        self.connected.emit(info, state.clone())
        self.link_changed.emit(True, "DDC/CI 已连接")

    def _read_initial_state(self, dev: DDCDevice, info: MonitorInfo) -> MonitorState:
        codes = [c for c in CORE_STATE_CODES if info.has(c)]
        codes += [c for c in INFO_CODES if info.has(c)]
        if not codes:
            raise DDCError("能力字符串中没有可读取的状态项")
        raw = self._read_many(dev, codes, essential=(VCP_BRIGHTNESS, VCP_INPUT, VCP_PRESET_ACTIVE))
        if not raw:
            raise DDCError("无法读取任何 VCP 状态")
        state = MonitorState(raw=raw)
        self._apply_raw(info, state, raw)
        return state

    def _read_many(
        self,
        dev: DDCDevice,
        codes,
        essential: tuple[int, ...] = (VCP_BRIGHTNESS, VCP_INPUT),
    ) -> dict[int, VcpReading]:
        """读取一组 VCP；首个关键项失败视为链路断开，其余单项失败忽略。"""
        out: dict[int, VcpReading] = {}
        for code in codes:
            try:
                out[code] = dev.read_vcp(code)
            except DDCError:
                if not out and code in essential:
                    raise
                continue
        return out

    def _task_refresh(self, full: bool) -> None:
        if not (self._device and self._info and self._state):
            return
        codes = [c for c in (CORE_STATE_CODES if full else QUICK_REFRESH_CODES) if self._info.has(c)]
        if full:
            codes += [c for c in INFO_CODES if self._info.has(c)]
        if not codes:
            return
        try:
            raw = self._read_many(self._device, codes)
        except DDCError:
            self._mark_link_failure("显示器无响应")
            return
        if not raw:
            self._mark_link_failure("显示器无响应")
            return
        old_link = self.link_ok
        self._apply_raw(self._info, self._state, raw)
        self.link_ok = True
        if not old_link:
            self.link_changed.emit(True, "DDC/CI 已连接")
        self.state_changed.emit(self._state.clone())

    # ------------------------------------------------------------------ 状态工具

    def _apply_raw(self, info: MonitorInfo, state: MonitorState, raw: dict[int, VcpReading]) -> None:
        if not raw:
            return
        for code, reading in raw.items():
            state.raw[code] = reading
        for code, attr in _STATE_ATTRS.items():
            if code in raw:
                setattr(state, attr, raw[code].current)
        if VCP_PRESET_ACTIVE in raw:
            item = info.preset_by_e2.get(raw[VCP_PRESET_ACTIVE].current)
            if item is not None:
                state.preset_id = item.id
        if VCP_INPUT in raw:
            state.input_code = decode_input(raw[VCP_INPUT].current, info)
        if VCP_OSD_LANGUAGE in raw:
            state.language = raw[VCP_OSD_LANGUAGE].current
        if VCP_POWER in raw:
            state.power = raw[VCP_POWER].current
        state.updated_at = time.time()

    def _put_raw_write(self, info: MonitorInfo, state: MonitorState, code: int, value: int) -> None:
        """写入成功后没有回读时，用请求值更新本地 raw 缓存与状态字段。"""
        old = state.raw.get(code)
        if old is not None:
            maximum = max(old.maximum, value)
            vtype = old.vcp_type
        else:
            maximum = 255 if code in (VCP_PRESET_ACTIVE, VCP_OSD_LANGUAGE, VCP_POWER) else 100
            vtype = 1
        self._apply_raw(info, state, {code: VcpReading(code, value, maximum, vtype)})

    def _mark_link_ok(self) -> None:
        if not self.link_ok:
            self.link_ok = True
            self.link_changed.emit(True, "DDC/CI 已连接")

    def _mark_link_failure(self, text: str = "显示器无响应") -> None:
        if self.link_ok:
            self.link_ok = False
            self.link_changed.emit(False, text)

    def _read_after_write(
        self,
        dev: DDCDevice,
        code: int,
        expected: int | None = None,
        tries: int = 4,
        delay: float = 0.10,
    ) -> VcpReading | None:
        last: VcpReading | None = None
        last_exc: DDCError | None = None
        for attempt in range(tries):
            try:
                last = dev.read_vcp(code)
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

    def _try_read(self, dev: DDCDevice, code: int, tries: int = 2) -> VcpReading | None:
        for attempt in range(tries):
            try:
                return dev.read_vcp(code)
            except DDCError:
                if attempt < tries - 1:
                    time.sleep(0.08)
        return None

    def _deliver(self, result: WriteResult, emit_state: bool = True) -> None:
        if emit_state and self._state is not None:
            self.state_changed.emit(self._state.clone())
        self.write_finished.emit(result)

    def _not_ready_result(self, kind: str) -> WriteResult:
        return WriteResult(kind=kind, ok=False, message="尚未连接显示器，请稍后再试。")

    def _fail_result(self, kind: str, exc: Exception) -> WriteResult:
        self._mark_link_failure()
        if not isinstance(exc, DDCError):
            traceback.print_exc()
        return WriteResult(kind=kind, ok=False, message=_ddc_failure_message(exc), detail=str(exc))

    # ------------------------------------------------------------------ 连续数值

    def _task_set_value(self, code: int, value: int) -> None:
        if not (self._device and self._info and self._state):
            self._deliver(self._not_ready_result("value"))
            return
        try:
            result = self._set_value_sync(code, value)
        except Exception as exc:
            result = self._fail_result("value", exc)
        self._deliver(result)

    def _set_value_sync(self, code: int, value: int) -> WriteResult:
        assert self._device is not None and self._info is not None and self._state is not None
        dev, info, state = self._device, self._info, self._state
        if code not in CONTINUOUS_CODES or not info.has(code):
            return WriteResult(kind="value", ok=False, code=code, message="当前显示器不支持这项控制。")

        attr = _STATE_ATTRS[code]
        prev_raw = state.raw.get(code)
        prev = getattr(state, attr, None)
        maximum = prev_raw.maximum if prev_raw is not None else 100
        rng = feature_range(info, code, maximum)
        requested = clamp_snap(value, rng)

        try:
            dev.write_vcp(code, requested)
            time.sleep(SETTLE_SECONDS)
            reading = self._read_after_write(dev, code)
            if reading is None:
                raise DDCError("写入后没有读回数值")
            actual = reading.current
            self._apply_raw(info, state, {code: reading})

            # RGB 增益写入后，面板会自动进入“自定义颜色”；读一次 E2 让状态同步。
            if code in _GAIN_CODES and info.has(VCP_PRESET_ACTIVE):
                e2 = self._try_read(dev, VCP_PRESET_ACTIVE, tries=2)
                if e2 is not None:
                    self._apply_raw(info, state, {VCP_PRESET_ACTIVE: e2})

            self._mark_link_ok()

            if actual == requested:
                return WriteResult(
                    kind="value", ok=True, code=code, requested=requested, actual=actual
                )
            if prev is not None and actual != prev:
                return WriteResult(
                    kind="value",
                    ok=True,
                    code=code,
                    requested=requested,
                    actual=actual,
                    snapped=True,
                    message=f"显示器将数值吸附为 {actual}。",
                )
            return WriteResult(
                kind="value",
                ok=False,
                code=code,
                requested=requested,
                actual=actual,
                message=f"显示器没有应用这个数值（仍为 {actual}）。",
            )
        except DDCError as exc:
            return self._fail_result("value", exc)

    # ------------------------------------------------------------------ 色彩预设（合并 0xDC / 0x14，回读 0xE2）

    def _task_set_preset(self, preset_id: str) -> None:
        if not (self._device and self._info and self._state):
            self._deliver(self._not_ready_result("preset"))
            return
        try:
            result = self._set_preset_sync(preset_id)
        except Exception as exc:
            result = self._fail_result("preset", exc)
        self._deliver(result)

    def _set_preset_sync(self, preset_id: str) -> WriteResult:
        assert self._device is not None and self._info is not None and self._state is not None
        dev, info, state = self._device, self._info, self._state
        item = info.preset(preset_id)
        if item is None:
            return WriteResult(kind="preset", ok=False, preset_id=preset_id, message="当前显示器不支持这个色彩预设。")

        try:
            dev.write_vcp(item.write_code, item.write_value)
            time.sleep(SETTLE_SECONDS)
            if info.has(VCP_PRESET_ACTIVE):
                reading = self._read_after_write(
                    dev, VCP_PRESET_ACTIVE, expected=item.e2_value, tries=5, delay=0.10
                )
                if reading is None:
                    raise DDCError("切换预设后没有读回当前预设")
                actual_e2 = reading.current
                self._apply_raw(info, state, {VCP_PRESET_ACTIVE: reading})
                if actual_e2 != item.e2_value:
                    self._mark_link_ok()
                    current = info.preset_by_e2.get(actual_e2)
                    actual_label = current.label if current else f"0x{actual_e2:02X}"
                    return WriteResult(
                        kind="preset",
                        ok=False,
                        preset_id=preset_id,
                        requested=item.write_value,
                        actual=actual_e2,
                        target_label=item.label,
                        message=f"显示器返回了其他预设（{actual_label}），请重试。",
                    )
                self._put_raw_write(info, state, item.write_code, item.write_value)
                state.preset_id = item.id
            else:
                reading = self._read_after_write(dev, item.write_code, expected=item.write_value)
                if reading is None:
                    raise DDCError("切换预设后没有读回数值")
                self._apply_raw(info, state, {item.write_code: reading})
                if reading.current != item.write_value:
                    return WriteResult(
                        kind="preset",
                        ok=False,
                        preset_id=preset_id,
                        message="显示器没有应用这个色彩预设。",
                    )
                state.preset_id = item.id
            self._mark_link_ok()
            return WriteResult(
                kind="preset",
                ok=True,
                preset_id=item.id,
                code=item.write_code,
                requested=item.write_value,
                actual=item.e2_value,
                target_label=item.label,
            )
        except DDCError as exc:
            return self._fail_result("preset", exc)

    # ------------------------------------------------------------------ 输入源

    def _task_set_input(self, code: int) -> None:
        if not (self._device and self._info and self._state):
            self._deliver(self._not_ready_result("input"))
            return
        try:
            result = self._set_input_sync(code)
        except Exception as exc:
            result = self._fail_result("input", exc)
        self._deliver(result)

    def _set_input_sync(self, code: int) -> WriteResult:
        assert self._device is not None and self._info is not None and self._state is not None
        dev, info, state = self._device, self._info, self._state
        if code not in {opt.code for opt in info.inputs}:
            return WriteResult(kind="input", ok=False, input_code=code, message="当前显示器不支持这个输入源。")
        label = input_label(info, code)
        if state.input_code == code:
            return WriteResult(
                kind="input", ok=True, input_code=code, actual=code, target_label=label,
                message=f"当前已经使用 {label}。",
            )
        try:
            dev.write_vcp(VCP_INPUT, code)
        except DDCError as exc:
            return self._fail_result("input", exc)

        last: VcpReading | None = None
        link_error = False
        for attempt in range(6):
            time.sleep(0.20 if attempt == 0 else 0.16)
            try:
                last = dev.read_vcp(VCP_INPUT, retries=1)
            except DDCError:
                link_error = True
                break
            if decode_input(last.current, info) == code:
                break

        if link_error:
            # 切到另一路输入后，本机所在输入的 DDC 通道会消失——这通常意味着切换已生效。
            state.input_code = code
            self._put_raw_write(info, state, VCP_INPUT, code)
            self.link_ok = False
            self.link_changed.emit(False, "输入源切换中，当前链路无响应")
            return WriteResult(
                kind="input",
                ok=True,
                unverified=True,
                input_code=code,
                actual=code,
                target_label=label,
                message=(
                    f"已发送切换到 {label} 的命令。当前 DDC 链路已无响应；"
                    "若目标接口没有信号，屏幕可能黑屏，可使用显示器摇杆切回。"
                ),
            )

        if last is None:
            return self._fail_result("input", DDCError("没有读回输入源"))
        self._apply_raw(info, state, {VCP_INPUT: last})
        self._mark_link_ok()
        new_code = decode_input(last.current, info)
        if new_code == code:
            return WriteResult(
                kind="input", ok=True, input_code=code, actual=code, target_label=label
            )
        return WriteResult(
            kind="input",
            ok=False,
            input_code=code,
            actual=new_code,
            target_label=label,
            message=f"显示器仍停留在 {input_label(info, new_code)}，输入源没有切换。",
        )

    # ------------------------------------------------------------------ OSD 语言

    def _task_set_language(self, value: int) -> None:
        if not (self._device and self._info and self._state):
            self._deliver(self._not_ready_result("language"))
            return
        try:
            result = self._set_language_sync(value)
        except Exception as exc:
            result = self._fail_result("language", exc)
        self._deliver(result)

    def _set_language_sync(self, value: int) -> WriteResult:
        assert self._device is not None and self._info is not None and self._state is not None
        dev, info, state = self._device, self._info, self._state
        if value not in info.values(VCP_OSD_LANGUAGE):
            return WriteResult(kind="language", ok=False, code=VCP_OSD_LANGUAGE, message="当前显示器不支持这个语言。")
        try:
            dev.write_vcp(VCP_OSD_LANGUAGE, value)
            time.sleep(SETTLE_SECONDS)
            reading = self._read_after_write(dev, VCP_OSD_LANGUAGE, expected=value)
            if reading is None:
                raise DDCError("设置语言后没有读回数值")
            self._apply_raw(info, state, {VCP_OSD_LANGUAGE: reading})
            self._mark_link_ok()
            if reading.current == value:
                return WriteResult(kind="language", ok=True, code=VCP_OSD_LANGUAGE, requested=value, actual=value)
            return WriteResult(
                kind="language", ok=False, code=VCP_OSD_LANGUAGE, requested=value, actual=reading.current,
                message="显示器没有应用这个语言设置。",
            )
        except DDCError as exc:
            return self._fail_result("language", exc)

    # ------------------------------------------------------------------ 电源模式

    def _task_set_power(self, value: int) -> None:
        if not (self._device and self._info and self._state):
            self._deliver(self._not_ready_result("power"))
            return
        try:
            result = self._set_power_sync(value)
        except Exception as exc:
            result = self._fail_result("power", exc)
        self._deliver(result)

    def _set_power_sync(self, value: int) -> WriteResult:
        assert self._device is not None and self._info is not None and self._state is not None
        dev, info, state = self._device, self._info, self._state
        if value not in info.values(VCP_POWER):
            return WriteResult(kind="power", ok=False, code=VCP_POWER, message="当前显示器不支持这个电源模式。")
        label = power_label(info, value)
        try:
            dev.write_vcp(VCP_POWER, value)
        except DDCError as exc:
            return self._fail_result("power", exc)
        time.sleep(0.25)
        self._put_raw_write(info, state, VCP_POWER, value)
        if value != 0x01:
            self.link_ok = False
            self.link_changed.emit(False, f"显示器已{label}")
            return WriteResult(
                kind="power",
                ok=True,
                unverified=True,
                code=VCP_POWER,
                requested=value,
                actual=value,
                target_label=label,
                message=f"已发送“{label}”命令。需要按显示器电源键才能重新唤醒。",
            )
        reading = self._try_read(dev, VCP_POWER, tries=2)
        if reading is not None:
            self._apply_raw(info, state, {VCP_POWER: reading})
        self._mark_link_ok()
        return WriteResult(kind="power", ok=True, code=VCP_POWER, requested=value, actual=value, target_label=label)

    # ------------------------------------------------------------------ 重置命令

    def _task_command(self, code: int) -> None:
        if not (self._device and self._info and self._state):
            self._deliver(self._not_ready_result("command"))
            return
        try:
            result = self._run_command_sync(code)
        except Exception as exc:
            result = self._fail_result("command", exc)
        self._deliver(result)

    def _run_command_sync(self, code: int) -> WriteResult:
        assert self._device is not None and self._info is not None and self._state is not None
        dev, info, state = self._device, self._info, self._state
        if code not in _RESET_COMMANDS or not info.has(code):
            return WriteResult(kind="command", ok=False, code=code, message="当前显示器不支持该重置命令。")
        title, wait_seconds = _RESET_COMMANDS[code]
        try:
            dev.write_vcp(code, 0x01)
        except DDCError as exc:
            return self._fail_result("command", exc)
        time.sleep(wait_seconds)
        # 面板重置后重新读取所有可读状态；读取失败也认为命令已发送。
        codes = [c for c in CORE_STATE_CODES if info.has(c)] + [c for c in INFO_CODES if info.has(c)]
        unverified = False
        try:
            raw = self._read_many(dev, codes)
            if raw:
                self._apply_raw(info, state, raw)
                self._mark_link_ok()
            else:
                unverified = True
        except DDCError:
            unverified = True
            self.link_ok = False
            self.link_changed.emit(False, "显示器正在重新初始化")
        message = f"已发送“{title}”命令。" + (
            "正在等待显示器重新响应，请稍后点击刷新。" if unverified else "显示器已重新加载默认设置。"
        )
        return WriteResult(kind="command", ok=True, unverified=unverified, code=code, title=title, message=message)

    # ------------------------------------------------------------------ 场景

    def _task_apply_scene(self, scene_data: dict) -> None:
        if not (self._device and self._info and self._state):
            self._deliver(self._not_ready_result("scene"))
            return
        try:
            scene = Scene.from_dict(scene_data)
            result = self._apply_scene_sync(scene)
        except Exception as exc:
            result = self._fail_result("scene", exc)
        self._deliver(result)

    def _apply_scene_sync(self, scene: Scene) -> WriteResult:
        assert self._info is not None and self._state is not None
        info = self._info
        items: list[WriteResult] = []

        # 先切色彩预设，再写亮度/对比度/锐度，保证最终数值以场景为准。
        if info.preset(scene.preset_id) is not None:
            items.append(self._set_preset_sync(scene.preset_id))
        for code, target in (
            (VCP_BRIGHTNESS, scene.brightness),
            (VCP_CONTRAST, scene.contrast),
            (VCP_SHARPNESS, scene.sharpness),
        ):
            if info.has(code):
                items.append(self._set_value_sync(code, target))

        if not items:
            return WriteResult(
                kind="scene", ok=False, scene_id=scene.id, title=scene.name,
                message="当前显示器没有可应用的场景参数。",
            )
        failed = [r for r in items if not r.ok]
        if not failed:
            return WriteResult(
                kind="scene", ok=True, scene_id=scene.id, title=scene.name, items=items,
                message=f"已应用「{scene.name}」。",
            )
        labels = {
            VCP_BRIGHTNESS: "亮度",
            VCP_CONTRAST: "对比度",
            VCP_SHARPNESS: "锐度",
        }
        reasons: list[str] = []
        for r in failed:
            if r.kind == "preset":
                reasons.append("色彩预设")
            elif r.code in labels:
                reasons.append(labels[r.code])
        return WriteResult(
            kind="scene",
            ok=False,
            scene_id=scene.id,
            title=scene.name,
            items=items,
            message=f"「{scene.name}」有 {len(failed)} 项未生效：" + "、".join(reasons or ["未知项"]) + "。",
        )
