"""启动桌面浮条版并截图，同时验证悬停展开/移开收起。运行：python tools/edge_capture.py [输出目录]"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
os.environ["P2425D_NO_TRAY"] = "1"
os.environ["P2425D_NO_BRIDGE"] = "1"

from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from p2425d.app import _enable_dpi_awareness, _install_excepthook
from p2425d.store import AppStore
from p2425d.ui import icons
from p2425d.ui.edge_window import EdgeWindow, apply_edge_theme

_enable_dpi_awareness()
_install_excepthook()
QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
app = QApplication(sys.argv)
app.setApplicationName("P2425D 桌面浮条")
app.setStyle("Fusion")
apply_edge_theme(app)
app.setWindowIcon(icons.app_icon())

outdir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "assets" / "screenshots"
outdir.mkdir(parents=True, exist_ok=True)
store_path = Path(os.environ.get("TEMP", str(ROOT))) / "p2425d-edge-capture-settings.json"
if store_path.exists():
    try:
        store_path.unlink()
    except OSError:
        pass
store = AppStore(store_path)
win = EdgeWindow(store=store, no_tray=True, auto_connect=False)
win.show()

phase = {"done": False, "failed": False}


def wait(ms: int) -> None:
    QTest.qWait(ms)
    app.processEvents()


def capture(name: str) -> None:
    # 把半透明窗口合成到深色渐变背景上，便于README展示
    from PIL import Image

    pix = win.grab()
    tmp = outdir / f"_{name}_raw.png"
    pix.save(str(tmp))
    w, h = pix.width(), pix.height()
    bg = Image.new("RGBA", (w, h), (13, 20, 26, 255))
    px = bg.load()
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(13 + 10 * t)
        g = int(20 + 16 * t)
        b = int(26 + 22 * t)
        for x in range(w):
            px[x, y] = (r, g, b, 255)
    fg = Image.open(tmp).convert("RGBA")
    out = Image.alpha_composite(bg, fg)
    path = outdir / f"{name}.png"
    out.convert("RGB").save(path)
    tmp.unlink(missing_ok=True)
    print("saved", path, out.size, flush=True)


def run() -> None:
    wait(500)
    # 1) 收起态（顶部边缘）
    win._set_expanded(False, animate=False)
    QCursor.setPos(10, 400)
    wait(250)
    capture("edge_collapsed")

    # 2) 真实悬停展开（指向收起胶囊左侧亮度区域；右侧是滤镜/接口快捷按钮）
    def pill_hover_point():
        if not win._expanded and win.pill.isVisible():
            return win.pill._value.mapToGlobal(win.pill._value.rect().center())
        return win.frameGeometry().center()

    QCursor.setPos(pill_hover_point())
    expanded = False
    for _ in range(30):
        wait(80)
        if (not win._expanded) and (not win._cursor_inside()):
            # 极少数情况下首次 SetCursorPos 会被系统忽略，重放一次
            QCursor.setPos(pill_hover_point())
        if win._expanded and win._anim is None:
            expanded = True
            break
    print("hover expand:", expanded, "geom", win.geometry().getRect(), flush=True)
    wait(250)
    capture("edge_expanded")

    # 3) 移开后自动收起
    QCursor.setPos(20, 420)
    collapsed = False
    for _ in range(30):
        wait(80)
        if (not win._expanded) and win._anim is None:
            collapsed = True
            break
    print("auto collapse:", collapsed, "geom", win.geometry().getRect(), flush=True)

    # 4) 其他吸附边（手动展开截图）
    for edge in ("bottom", "left"):
        win.set_edge(edge)
        win._set_expanded(True, animate=False)
        QCursor.setPos(win.frameGeometry().center())
        wait(220)
        capture(f"edge_expanded_{edge}")
    win.set_edge("top")
    win._set_expanded(False, animate=False)
    QCursor.setPos(10, 420)
    wait(150)

    phase["done"] = True
    win._allow_close = True
    win.close()
    app.quit()


def on_connected(info, state) -> None:
    QTimer.singleShot(600, run)


def on_failed(msg: str) -> None:
    print("CONNECT FAILED:", msg, flush=True)
    phase["failed"] = True
    win._allow_close = True
    win.close()
    app.quit()


win.controller.connected.connect(on_connected)
win.controller.connect_failed.connect(on_failed)
QTimer.singleShot(0, win.controller.connect_monitor)
QTimer.singleShot(16000, lambda: (print("TIMEOUT", flush=True), win._allow_close, win.close(), app.quit()))
app.exec()
print("finished", phase, flush=True)
sys.exit(0 if phase["done"] else 1)
