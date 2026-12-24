"""Windows DDC/CI 底层访问（dxva2.dll 的 Monitor Configuration API）。

这里只做三件事：枚举物理显示器、读取 VCP、写入 VCP。所有调用都应在同一个
后台线程里完成（由 controller.py 保证），避免多个线程同时操作 I²C 总线。
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass

IS_WINDOWS = sys.platform == "win32"

# 同一进程内的 GUI 控制器与岛仔桥接共用这把可重入锁，避免两条多步 DDC 序列在 I²C 上交错。
DDC_BUS_LOCK = threading.RLock()

# 写入后等待面板处理的时间。P2425D 在 0.2s 左右即可稳定读回新值。
SETTLE_SECONDS = 0.22
READ_RETRY_DELAY = 0.07


class DDCError(RuntimeError):
    """DDC/CI 通信失败。"""


@dataclass(frozen=True)
class VcpReading:
    code: int
    current: int
    maximum: int
    vcp_type: int


@dataclass
class DDCDevice:
    """一台物理显示器及其 DDC 句柄。"""

    handle: int
    description: str
    device_name: str
    rect: tuple[int, int, int, int]
    primary: bool
    _closed: bool = False

    def read_capabilities(self) -> str | None:
        """读取显示器能力字符串；显示器不支持时返回 None。"""
        api = _api()
        if self._closed:
            return None
        length = wintypes.DWORD(0)
        ctypes.set_last_error(0)
        if not api.get_caps_length(self.handle, ctypes.byref(length)) or length.value == 0:
            return None
        buf = ctypes.create_string_buffer(length.value)
        if not api.get_caps_reply(self.handle, buf, length.value):
            return None
        try:
            return buf.value.decode("ascii", "replace")
        except Exception:
            return None

    def read_vcp(self, code: int, retries: int = 2) -> VcpReading:
        """读取一个 VCP 代码的当前值与最大值。"""
        api = _api()
        if self._closed:
            raise DDCError("显示器连接已关闭")
        last_error = 0
        for attempt in range(retries + 1):
            current = wintypes.DWORD(0)
            maximum = wintypes.DWORD(0)
            vcp_type = wintypes.DWORD(0)
            ctypes.set_last_error(0)
            ok = api.get_vcp(
                self.handle,
                code,
                ctypes.byref(vcp_type),
                ctypes.byref(current),
                ctypes.byref(maximum),
            )
            if ok:
                return VcpReading(code, current.value, maximum.value, vcp_type.value)
            last_error = ctypes.get_last_error()
            if attempt < retries:
                time.sleep(READ_RETRY_DELAY)
        detail = _format_win_error(last_error)
        raise DDCError(f"读取 VCP 0x{code:02X} 失败：{detail}")

    def write_vcp(self, code: int, value: int) -> None:
        """写入一个 VCP 值（不做等待和回读，由上层负责验证）。"""
        api = _api()
        if self._closed:
            raise DDCError("显示器连接已关闭")
        ctypes.set_last_error(0)
        ok = api.set_vcp(self.handle, code, value)
        if not ok:
            err = ctypes.get_last_error()
            detail = _format_win_error(err)
            raise DDCError(f"写入 VCP 0x{code:02X} = {value} 失败：{detail}")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            _api().destroy(self.handle)
        except Exception:
            pass


# --------------------------------------------------------------------------- Win32 绑定


class _Api:
    """懒加载 user32 / dxva2，并固定所有函数签名（64 位句柄必须显式声明）。"""

    def __init__(self) -> None:
        if not IS_WINDOWS:
            raise DDCError("此程序仅支持 Windows 10 / 11")

        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.dxva2 = ctypes.WinDLL("dxva2", use_last_error=True)
        u, d = self.user32, self.dxva2

        self.enum_proc_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL,
            wintypes.HMONITOR,
            wintypes.HDC,
            ctypes.POINTER(wintypes.RECT),
            wintypes.LPARAM,
        )

        u.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, self.enum_proc_type, wintypes.LPARAM]
        u.EnumDisplayMonitors.restype = wintypes.BOOL
        u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
        u.GetMonitorInfoW.restype = wintypes.BOOL
        u.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p]
        u.EnumDisplaySettingsW.restype = wintypes.BOOL

        d.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [
            wintypes.HMONITOR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        d.GetNumberOfPhysicalMonitorsFromHMONITOR.restype = wintypes.BOOL
        d.GetPhysicalMonitorsFromHMONITOR.argtypes = [
            wintypes.HMONITOR,
            wintypes.DWORD,
            ctypes.c_void_p,
        ]
        d.GetPhysicalMonitorsFromHMONITOR.restype = wintypes.BOOL
        d.DestroyPhysicalMonitor.argtypes = [wintypes.HANDLE]
        d.DestroyPhysicalMonitor.restype = wintypes.BOOL
        d.GetCapabilitiesStringLength.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        d.GetCapabilitiesStringLength.restype = wintypes.BOOL
        d.CapabilitiesRequestAndCapabilitiesReply.argtypes = [
            wintypes.HANDLE,
            ctypes.c_char_p,
            wintypes.DWORD,
        ]
        d.CapabilitiesRequestAndCapabilitiesReply.restype = wintypes.BOOL
        d.GetVCPFeatureAndVCPFeatureReply.argtypes = [
            wintypes.HANDLE,
            wintypes.BYTE,
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
            ctypes.POINTER(wintypes.DWORD),
        ]
        d.GetVCPFeatureAndVCPFeatureReply.restype = wintypes.BOOL
        d.SetVCPFeature.argtypes = [wintypes.HANDLE, wintypes.BYTE, wintypes.DWORD]
        d.SetVCPFeature.restype = wintypes.BOOL

    # 方法名包一层，方便 DDCDevice 调用，也让 argtypes 保持在一处。
    def get_caps_length(self, handle, length_ptr):
        return self.dxva2.GetCapabilitiesStringLength(handle, length_ptr)

    def get_caps_reply(self, handle, buf, size):
        return self.dxva2.CapabilitiesRequestAndCapabilitiesReply(handle, buf, size)

    def get_vcp(self, handle, code, type_ptr, cur_ptr, max_ptr):
        return self.dxva2.GetVCPFeatureAndVCPFeatureReply(handle, code, type_ptr, cur_ptr, max_ptr)

    def set_vcp(self, handle, code, value):
        return self.dxva2.SetVCPFeature(handle, code, value)

    def destroy(self, handle):
        return self.dxva2.DestroyPhysicalMonitor(handle)

    def num_physical(self, hmon):
        n = wintypes.DWORD(0)
        ok = self.dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(n))
        return n.value if ok else 0

    def physical_monitors(self, hmon, count, arr):
        return self.dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, count, arr)


class _PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [
        ("hPhysicalMonitor", wintypes.HANDLE),
        ("szPhysicalMonitorDescription", wintypes.WCHAR * 128),
    ]


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", ctypes.c_long),
        ("dmPositionY", ctypes.c_long),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", wintypes.SHORT),
        ("dmDuplex", wintypes.SHORT),
        ("dmYResolution", wintypes.SHORT),
        ("dmTTOption", wintypes.SHORT),
        ("dmCollate", wintypes.SHORT),
        ("dmFormName", wintypes.WCHAR * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


_API: _Api | None = None


def _api() -> _Api:
    global _API
    if _API is None:
        _API = _Api()
    return _API


def reset_api_for_tests() -> None:
    """测试用：释放缓存的 DLL 绑定。"""
    global _API
    _API = None


def _format_win_error(code: int) -> str:
    if not code:
        return "系统未返回错误码"
    try:
        return f"Win32 错误 {code}：{ctypes.FormatError(code).strip()}"
    except Exception:
        return f"Win32 错误 {code}"


def enumerate_displays() -> list[DDCDevice]:
    """枚举所有物理显示器，打开它们的 DDC 句柄并返回。"""
    api = _api()
    found: list[DDCDevice] = []

    def callback(hmon, hdc, rect_ptr, lparam):
        try:
            count = api.num_physical(hmon)
            if count <= 0:
                return True
            arr = (_PHYSICAL_MONITOR * count)()
            if not api.physical_monitors(hmon, count, arr):
                return True

            info = _MONITORINFOEXW()
            info.cbSize = ctypes.sizeof(info)
            api.user32.GetMonitorInfoW(hmon, ctypes.byref(info))
            r = rect_ptr.contents
            rect = (r.left, r.top, r.right, r.bottom)
            primary = bool(info.dwFlags & 1)
            device_name = info.szDevice

            for i in range(count):
                pm = arr[i]
                handle = pm.hPhysicalMonitor
                if not handle:
                    continue
                desc = pm.szPhysicalMonitorDescription or ""
                found.append(
                    DDCDevice(
                        handle=handle,
                        description=desc.strip(),
                        device_name=device_name,
                        rect=rect,
                        primary=primary,
                    )
                )
        except Exception:
            # 回调里的异常会被 ctypes 吞掉，这里显式忽略单个异常显示器。
            pass
        return True

    cb = api.enum_proc_type(callback)
    ok = True
    # Windows 在刚加载 dxva2 或显示器刚从睡眠唤醒时，第一次枚举偶尔会返回 0 台物理显示器；
    # 短暂重试即可拿到稳定结果，避免启动时误报“没有找到显示器”。
    for attempt in range(3):
        found.clear()
        ctypes.set_last_error(0)
        ok = api.user32.EnumDisplayMonitors(None, None, cb, 0)
        if found:
            return found
        if attempt < 2:
            time.sleep(0.12)
    if not ok and not found:
        raise DDCError("无法枚举显示器：" + _format_win_error(ctypes.get_last_error()))
    return found


def get_display_timing(device_name: str) -> tuple[int, int, int] | None:
    """读取 Windows 当前输出给该显示器的分辨率与刷新率。"""
    if not device_name:
        return None
    try:
        api = _api()
        dm = _DEVMODEW()
        dm.dmSize = ctypes.sizeof(dm)
        ENUM_CURRENT_SETTINGS = 0xFFFFFFFF
        if api.user32.EnumDisplaySettingsW(device_name, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
            return int(dm.dmPelsWidth), int(dm.dmPelsHeight), int(dm.dmDisplayFrequency)
    except Exception:
        pass
    return None
