"""用真实显示器启动界面并截取每个页面，用于视觉检查与 README 配图。

运行：python tools/ui_capture.py [输出目录]
不会写入任何显示器参数（只读连接 + 自动同步）。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["P2425D_NO_TRAY"] = "1"

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from p2425d.app import _enable_dpi_awareness, _install_excepthook
from p2425d.store import AppStore
from p2425d.ui import icons, theme
from p2425d.ui.main_window import MainWindow
from p2425d.ui.pages import PAGE_ORDER

_enable_dpi_awareness()
_install_excepthook()
QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
app = QApplication(sys.argv)
app.setApplicationName("P2425D 控制中心")
app.setStyle("Fusion")
theme.apply_app_theme(app)
app.setWindowIcon(icons.app_icon())

outdir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "screenshots"
outdir.mkdir(parents=True, exist_ok=True)
store_path = Path(os.environ.get("TEMP", str(ROOT))) / "p2425d-ui-capture-settings.json"
if store_path.exists():
    try:
        store_path.unlink()
    except OSError:
        pass
store = AppStore(store_path)
win = MainWindow(store=store, no_tray=True)
win.resize(1220, 840)
win.show()

phase = {"done": False, "failed": False}


def capture_all() -> None:
    QTest.qWait(400)
    app.processEvents()
    for key in PAGE_ORDER:
        win.navigate(key)
        app.processEvents()
        QTest.qWait(260)
        pix = win.grab()
        path = outdir / f"{key}.png"
        pix.save(str(path))
        print("saved", path, pix.width(), pix.height())
    QTest.qWait(120)
    phase["done"] = True
    win._allow_close = True
    win.close()
    app.quit()


def on_failed(msg: str) -> None:
    print("CONNECT FAILED:", msg)
    phase["failed"] = True
    win._allow_close = True
    win.close()
    app.quit()


win.controller.connected.connect(lambda info, state: QTimer.singleShot(700, capture_all))
win.controller.connect_failed.connect(on_failed)
QTimer.singleShot(16000, lambda: (print("TIMEOUT"), win._allow_close, win.close(), app.quit()))
app.exec()
print("finished", phase)
sys.exit(0 if phase["done"] else 1)
