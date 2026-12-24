"""应用入口。"""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime

from . import APP_ID, APP_NAME, __version__
from .store import default_config_dir


def _write_crash_log(text: str) -> None:
    try:
        folder = default_config_dir()
        folder.mkdir(parents=True, exist_ok=True)
        log = folder / "crash.log"
        with log.open("a", encoding="utf-8") as fh:
            fh.write(f"\n===== {datetime.now().isoformat(timespec='seconds')} =====\n{text}\n")
    except Exception:
        pass


def _enable_dpi_awareness() -> None:
    """与打包 EXE 的 manifest 一致，声明 per-monitor DPI aware。

    未声明时 Windows 的 DPI 虚拟化可能让 dxva2 枚举不到物理显示器（源码运行时尤其明显）。
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _install_excepthook() -> None:
    def hook(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        try:
            sys.stderr.write(text)
        except Exception:
            pass
        _write_crash_log(text)

    sys.excepthook = hook


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--version" in args:
        print(__version__)
        return 0
    no_bridge = "--no-bridge" in args or bool(os.environ.get("P2425D_NO_BRIDGE"))
    qt_args = [sys.argv[0]] + [arg for arg in args if arg != "--no-bridge"]

    _enable_dpi_awareness()
    _install_excepthook()
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QApplication
    except Exception as exc:  # pragma: no cover - 依赖缺失时给出明确提示
        sys.stderr.write(f"缺少 PySide6：{exc}\n请先运行：python -m pip install -r requirements.txt\n")
        return 1

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(qt_args)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("P2425D")
    app.setStyle("Fusion")

    from .ui import icons, theme
    from .ui.main_window import MainWindow

    theme.apply_app_theme(app)
    app.setWindowIcon(icons.app_icon())

    # 内置岛仔插件桥接：只监听 127.0.0.1，窗口最小化到托盘时继续为插件服务。
    bridge_server = None
    if not no_bridge:
        try:
            from .bridge import start_bridge_from_env

            bridge_server = start_bridge_from_env(False)
        except Exception:
            _write_crash_log(traceback.format_exc())
            bridge_server = None

    window = MainWindow()
    window.bridge_server = bridge_server  # 保持引用，退出时停止
    window.show()
    try:
        return app.exec()
    finally:
        if bridge_server is not None:
            bridge_server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
