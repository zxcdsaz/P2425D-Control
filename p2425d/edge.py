"""P2425D 桌面浮条入口：吸附屏幕边缘、悬停展开的极简控制版。"""
from __future__ import annotations

import os
import sys
import traceback

from . import __version__
from .app import _enable_dpi_awareness, _install_excepthook, _write_crash_log
from .bridge import start_bridge_from_env


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--version" in args:
        print(__version__)
        return 0
    no_bridge = "--no-bridge" in args or bool(os.environ.get("P2425D_NO_BRIDGE"))
    qt_args = [sys.argv[0]] + [a for a in args if a != "--no-bridge"]

    _enable_dpi_awareness()
    _install_excepthook()
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QApplication
    except Exception as exc:  # pragma: no cover
        sys.stderr.write(f"缺少 PySide6：{exc}\n请先运行：python -m pip install -r requirements.txt\n")
        return 1

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(qt_args)
    app.setApplicationName("P2425D 桌面浮条")
    app.setApplicationDisplayName("P2425D 桌面浮条")
    app.setOrganizationName("P2425D")
    app.setStyle("Fusion")

    from .ui import icons
    from .ui.edge_window import EdgeWindow, apply_edge_theme

    apply_edge_theme(app)
    app.setWindowIcon(icons.app_icon())

    bridge_server = None
    if not no_bridge:
        try:
            bridge_server = start_bridge_from_env(False)
        except Exception:
            _write_crash_log(traceback.format_exc())
            bridge_server = None

    window = EdgeWindow()
    window._bridge_server = bridge_server
    window.show()
    try:
        return app.exec()
    finally:
        if bridge_server is not None:
            bridge_server.stop()


if __name__ == "__main__":
    raise SystemExit(main())
