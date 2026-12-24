"""Windows 系统颜色滤镜（辅助功能）的读取与快速开关。

颜色滤镜状态保存在 HKCU\\Software\\Microsoft\\ColorFiltering：
  Active        0/1  当前是否开启
  FilterType    0..4 灰度 / 反色 / 绿色弱 / 红色弱 / 蓝色弱
  HotkeyEnabled 0/1  是否允许 Win+Ctrl+C 快捷键

切换通过模拟系统快捷键 Win+Ctrl+C 完成（与设置面板行为一致、立即生效），
再回读注册表确认；不直接改注册表，避免只改状态不刷新屏幕。
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass

FILTER_TYPE_LABELS: dict[int, str] = {
    0: "灰度",
    1: "反色",
    2: "绿色弱",
    3: "红色弱",
    4: "蓝色弱",
}

_REG_PATH = r"Software\Microsoft\ColorFiltering"


@dataclass(frozen=True)
class ColorFilterState:
    supported: bool = False
    active: bool = False
    filter_type: int = 0
    hotkey_enabled: bool = False

    @property
    def filter_label(self) -> str:
        return FILTER_TYPE_LABELS.get(self.filter_type, f"类型 {self.filter_type}")


def read_color_filter_state() -> ColorFilterState:
    """读取当前 Windows 颜色滤镜状态；不支持的系统返回 supported=False。"""
    if sys.platform != "win32":
        return ColorFilterState()
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_PATH) as key:
            def query(name: str, default: int) -> int:
                try:
                    return int(winreg.QueryValueEx(key, name)[0])
                except OSError:
                    return default

            return ColorFilterState(
                supported=True,
                active=query("Active", 0) != 0,
                filter_type=query("FilterType", 0),
                hotkey_enabled=query("HotkeyEnabled", 0) != 0,
            )
    except OSError:
        return ColorFilterState()


def _send_hotkey() -> None:
    import ctypes

    user32 = ctypes.windll.user32
    vk_lwin, vk_control, vk_c = 0x5B, 0x11, 0x43
    key_up = 0x0002
    try:
        user32.keybd_event(vk_control, 0, 0, 0)
        time.sleep(0.015)
        user32.keybd_event(vk_lwin, 0, 0, 0)
        time.sleep(0.015)
        user32.keybd_event(vk_c, 0, 0, 0)
        time.sleep(0.03)
    finally:
        user32.keybd_event(vk_c, 0, key_up, 0)
        time.sleep(0.015)
        user32.keybd_event(vk_lwin, 0, key_up, 0)
        time.sleep(0.015)
        user32.keybd_event(vk_control, 0, key_up, 0)


def toggle_color_filter() -> tuple[bool, str, ColorFilterState]:
    """快速开启/关闭系统颜色滤镜，返回 (是否成功, 提示文字, 切换后的状态)。"""
    before = read_color_filter_state()
    if not before.supported:
        return False, "当前系统没有可用的颜色滤镜设置。", before
    if not before.hotkey_enabled:
        return False, "颜色滤镜快捷键未开启：请先在 Windows 设置 → 辅助功能 → 颜色滤镜 中开启快捷键。", before
    target = not before.active
    try:
        _send_hotkey()
    except Exception as exc:
        return False, f"发送颜色滤镜快捷键失败：{exc}", before
    deadline = time.monotonic() + 1.2
    state = read_color_filter_state()
    while time.monotonic() < deadline and state.active != target:
        time.sleep(0.05)
        state = read_color_filter_state()
    if state.active == target:
        if target:
            return True, f"系统颜色滤镜已开启（{state.filter_label}）", state
        return True, "系统颜色滤镜已关闭", state
    return False, "颜色滤镜没有切换成功；请确认 Windows 设置中已开启颜色滤镜快捷键。", state
