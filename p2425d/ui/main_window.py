"""主窗口：加载 / 错误视图、侧边栏、顶部栏、页面栈、托盘与 Toast。"""
from __future__ import annotations

import ctypes
import os
import sys
import time

from PySide6.QtCore import QByteArray, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__
from ..capabilities import VCP_BRIGHTNESS, VCP_PRESET_ACTIVE, input_label, language_label, power_label
from ..controller import DDCController, MonitorState, WriteResult
from ..store import AppStore
from . import icons, theme
from .pages import PAGE_META, PAGE_ORDER, ColorPage, DiagnosticsPage, OverviewPage, PicturePage, ScenesPage, SystemPage
from .theme import C, accent_color, font, letter_spaced, num_font
from .widgets import HLine, NavButton, Spinner, StatusPill, Toast, icon_tile, make_button, make_icon_button, make_label

SIDEBAR_WIDTH = 226


def _enable_dark_titlebar(window: QMainWindow) -> None:
    if sys.platform != "win32":
        return
    try:
        from ctypes import wintypes

        hwnd = int(window.winId())
        dwmapi = ctypes.WinDLL("dwmapi")
        # 必须显式声明 64 位签名，否则 HWND 会被截断成 32 位，调用静默失败。
        dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        value = ctypes.c_int(1)
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE（Win10 2004+ / 旧版编号）
            dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), attribute, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


# --------------------------------------------------------------------------- 加载视图


class LoadingView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dots = 0
        self._timer = QTimer(self)
        self._timer.setInterval(380)
        self._timer.timeout.connect(self._tick)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(0)
        root.addStretch(2)

        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(94, 2.0))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(logo)
        root.addSpacing(18)

        title = make_label(APP_NAME, size=25, weight=QFont.Weight.DemiBold, color="#F3F9FE", align=Qt.AlignmentFlag.AlignCenter)
        root.addWidget(title)
        root.addSpacing(6)
        sub = make_label("DELL PRO 24 PLUS · QHD 2560 × 1440", size=11, weight=QFont.Weight.Medium, color="#6E8BAA", align=Qt.AlignmentFlag.AlignCenter)
        sub.setFont(letter_spaced(font(11, QFont.Weight.DemiBold), 1.5))
        root.addWidget(sub)
        root.addSpacing(34)

        spin_row = QHBoxLayout()
        spin_row.addStretch(1)
        self.spinner = Spinner(size=36, width=3.2)
        spin_row.addWidget(self.spinner)
        spin_row.addStretch(1)
        root.addLayout(spin_row)
        root.addSpacing(16)

        self.status = make_label("正在连接显示器", size=13, color="#B4C6D9", align=Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.status)
        root.addSpacing(4)
        tip = make_label("读取显示器能力字符串与当前参数，通常只需要一两秒", size=12, color="#6F849A", align=Qt.AlignmentFlag.AlignCenter)
        root.addWidget(tip)

        root.addStretch(3)
        foot = make_label("Windows DDC/CI · dxva2.dll · 本地运行，无网络请求", size=11, color="#4F6378", align=Qt.AlignmentFlag.AlignCenter)
        root.addWidget(foot)

    def start(self) -> None:
        self._dots = 0
        self._set_status()
        self.spinner.start()
        self._timer.start()

    def stop(self) -> None:
        self.spinner.stop()
        self._timer.stop()

    def _set_status(self) -> None:
        self.status.setText("正在连接显示器" + "·" * (self._dots + 1))

    def _tick(self) -> None:
        self._dots = (self._dots + 1) % 3
        self._set_status()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        self.spinner.stop()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._timer.isActive():
            self.spinner.start()
            self._timer.start()


# --------------------------------------------------------------------------- 错误视图


class ErrorView(QWidget):
    retryRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.addStretch(1)

        row = QHBoxLayout()
        row.addStretch(1)
        card = QFrame()
        card.setObjectName("card")
        card.setFixedWidth(640)
        body = QVBoxLayout(card)
        body.setContentsMargins(34, 30, 34, 28)
        body.setSpacing(14)

        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(14)
        head.addWidget(icon_tile("alert", C.AMBER, 46, 23, 13), 0, Qt.AlignmentFlag.AlignVCenter)
        ht = QVBoxLayout()
        ht.setContentsMargins(0, 0, 0, 0)
        ht.setSpacing(3)
        ht.addWidget(make_label("未能连接显示器", size=22, weight=QFont.Weight.DemiBold, color="#F3F8FD"))
        ht.addWidget(make_label("P2425D 控制中心需要与显示器建立 DDC/CI 通信", size=12, color="#7F93A8"))
        head.addLayout(ht, 1)
        body.addLayout(head)

        self.message = make_label("", size=13, color="#B4C6D9", wrap=True)
        self.message.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self.message)

        checks = QFrame()
        checks.setObjectName("inset")
        cl = QVBoxLayout(checks)
        cl.setContentsMargins(15, 12, 15, 12)
        cl.setSpacing(8)
        cl.addWidget(make_label("可以按顺序检查这几项", size=12, weight=QFont.Weight.DemiBold, color="#DCE8F4"))
        tips = [
            "确认显示器已开机，并用 HDMI 或 DisplayPort 线直连电脑；",
            "在显示器摇杆菜单的“其他”里，确认 DDC/CI 处于开启状态；",
            "如果经过扩展坞、KVM 或转接器，请尝试直连后再重新扫描。",
        ]
        for text in tips:
            r = QHBoxLayout()
            r.setContentsMargins(0, 0, 0, 0)
            r.setSpacing(8)
            dot = make_label("•", size=12, color=C.ACCENT)
            r.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
            lbl = make_label(text, size=12, color="#8FA3B8", wrap=True)
            r.addWidget(lbl, 1)
            cl.addLayout(r)
        body.addWidget(checks)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 4, 0, 0)
        btn_row.setSpacing(12)
        retry = make_button("重新扫描", "primary", "refresh", "#FFFFFF", height=40)
        retry.setMinimumWidth(132)
        retry.clicked.connect(self.retryRequested.emit)
        btn_row.addWidget(retry)
        hint = make_label("快捷键 F5", size=11, color="#62778D")
        btn_row.addWidget(hint)
        btn_row.addStretch(1)
        body.addLayout(btn_row)

        row.addWidget(card)
        row.addStretch(1)
        root.addLayout(row)
        root.addStretch(1)
        foot = make_label("若仍无法连接，可在另一台电脑上运行并导出诊断信息，或查阅 README 的排查章节。", size=11, color="#4F6378", align=Qt.AlignmentFlag.AlignCenter)
        root.addWidget(foot)

    def set_message(self, message: str) -> None:
        self.message.setText(message)


# --------------------------------------------------------------------------- 主窗口


class MainWindow(QMainWindow):
    def __init__(
        self,
        controller: DDCController | None = None,
        store: AppStore | None = None,
        *,
        no_tray: bool = False,
        auto_connect: bool = True,
    ) -> None:
        super().__init__()
        self.controller = controller or DDCController()
        self.store = store or AppStore()
        self._no_tray = no_tray or bool(os.environ.get("P2425D_NO_TRAY"))
        self._auto_connect = auto_connect

        self._info = None
        self._state: MonitorState | None = None
        self._pages: dict[str, QWidget] = {}
        self._nav_buttons: dict[str, NavButton] = {}
        self._page_stack: QStackedWidget | None = None
        self._current_page = "overview"
        self._link_ok = False
        self._link_text = "未连接"
        self._scanning = False
        self._writes_inflight = 0
        self._last_state_time = 0.0
        self._allow_close = False
        self._dark_title_applied = False
        self._tray: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None
        self._tray_inc = None
        self._tray_dec = None
        self._tray_hint_shown = False

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.resize(1220, 840)
        self.setMinimumSize(1060, 720)
        self.setStyleSheet("QMainWindow { background: #0A0F15; }")

        self._build_root()
        self._connect_controller()
        self._build_tray()
        self._restore_window_state()

        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(5000)
        self._auto_timer.timeout.connect(self._auto_refresh)

        # 快捷键
        shortcut = QShortcut(QKeySequence("F5"), self)
        shortcut.activated.connect(self._rescan)
        for i, key in enumerate(PAGE_ORDER):
            sc = QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self)
            sc.activated.connect(lambda k=key: self.navigate(k))

        self.loading_view.start()
        if auto_connect:
            QTimer.singleShot(0, self._start_connect)

    # ------------------------------------------------------------------ 界面搭建
    def _build_root(self) -> None:
        self._root = QFrame()
        self._root.setObjectName("root")
        self.setCentralWidget(self._root)
        root_layout = QVBoxLayout(self._root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.stack = QStackedWidget()
        root_layout.addWidget(self.stack)

        self.loading_view = LoadingView()
        self.stack.addWidget(self.loading_view)

        self.error_view = ErrorView()
        self.error_view.retryRequested.connect(self._start_connect)
        self.stack.addWidget(self.error_view)

        self.shell = self._build_shell()
        self.stack.addWidget(self.shell)
        self.stack.setCurrentWidget(self.loading_view)

        self.toast = Toast(self._root)
        self.toast.setVisible(False)

    def _build_shell(self) -> QWidget:
        shell = QWidget()
        shell.setObjectName("shell")
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ---------------- 侧边栏
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(SIDEBAR_WIDTH)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 22, 16, 16)
        side.setSpacing(6)

        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setFixedSize(40, 40)
        logo.setPixmap(icons.app_pixmap(40, 2.0))
        brand.addWidget(logo)
        b_text = QVBoxLayout()
        b_text.setContentsMargins(0, 0, 0, 0)
        b_text.setSpacing(0)
        b_text.addWidget(make_label("P2425D", size=21, weight=QFont.Weight.DemiBold, color="#F4F9FE", family=theme.FONT_NUM))
        b_text.addWidget(make_label("控制中心", size=11, color="#7F94AA"))
        brand.addLayout(b_text)
        brand.addStretch(1)
        side.addLayout(brand)
        side.addSpacing(12)

        sec1 = make_label("控 制", size=10, weight=QFont.Weight.DemiBold, color="#586C82")
        sec1.setFont(letter_spaced(font(10, QFont.Weight.DemiBold), 1.8))
        sec1.setContentsMargins(12, 6, 0, 4)
        side.addWidget(sec1)

        for key in PAGE_ORDER:
            _, _, _, icon_name = PAGE_META[key]
            label = {"overview": "概览", "picture": "画面", "color": "色彩", "scenes": "场景", "system": "输入与系统", "diagnostics": "诊断"}[key]
            btn = NavButton(key, label, icon_name)
            btn.clicked.connect(self.navigate)
            btn.setToolTip(label + f"（Ctrl+{PAGE_ORDER.index(key) + 1}）")
            self._nav_buttons[key] = btn
            side.addWidget(btn)
            side.addSpacing(2)

        side.addStretch(1)

        sec2 = make_label("设 备", size=10, weight=QFont.Weight.DemiBold, color="#586C82")
        sec2.setFont(letter_spaced(font(10, QFont.Weight.DemiBold), 1.8))
        sec2.setContentsMargins(12, 4, 0, 4)
        side.addWidget(sec2)

        device = QFrame()
        device.setObjectName("deviceCard")
        device.setStyleSheet(
            "QFrame#deviceCard { background-color: rgba(18, 29, 41, 70%); border: 1px solid #1B2B3C; border-radius: 12px; }"
        )
        dl = QHBoxLayout(device)
        dl.setContentsMargins(10, 10, 10, 10)
        dl.setSpacing(10)
        self._device_icon = icon_tile("monitor", C.ACCENT, 32, 17, 9)
        dl.addWidget(self._device_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        d_text = QVBoxLayout()
        d_text.setContentsMargins(0, 0, 0, 0)
        d_text.setSpacing(2)
        self._device_name = make_label("DELL P2425D", size=12, weight=QFont.Weight.DemiBold, color="#E0ECF7")
        d_text.addWidget(self._device_name)
        self._device_sub = make_label("正在连接…", size=11, color="#7F94AA")
        d_text.addWidget(self._device_sub)
        dl.addLayout(d_text, 1)
        side.addWidget(device)
        side.addSpacing(8)

        ver = make_label(f"v{__version__} · DDC/CI", size=10, color="#4F6378")
        ver.setContentsMargins(6, 0, 0, 0)
        side.addWidget(ver)
        if not self._no_tray:
            hint = make_label("关闭窗口会最小化到系统托盘", size=10, color="#4F6378")
            hint.setContentsMargins(6, 0, 0, 0)
            side.addWidget(hint)

        layout.addWidget(sidebar)

        # ---------------- 主内容区
        main = QWidget()
        main_layout = QVBoxLayout(main)
        main_layout.setContentsMargins(28, 20, 28, 0)
        main_layout.setSpacing(12)

        topbar = QHBoxLayout()
        topbar.setContentsMargins(2, 0, 6, 0)
        topbar.setSpacing(16)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(3)
        self._eyebrow = make_label("", object_name="eyebrow")
        self._eyebrow.setFont(letter_spaced(font(11, QFont.Weight.DemiBold), 1.5))
        titles.addWidget(self._eyebrow)
        self._title_label = make_label("", object_name="title")
        titles.addWidget(self._title_label)
        self._subtitle_label = make_label("", object_name="subtitle")
        self._subtitle_label.setWordWrap(False)
        titles.addWidget(self._subtitle_label)
        topbar.addLayout(titles, 1)

        toolbar_col = QVBoxLayout()
        toolbar_col.setContentsMargins(0, 0, 0, 2)
        toolbar_col.addStretch(1)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(10)
        self.status_pill = StatusPill("正在连接…", "busy")
        toolbar.addWidget(self.status_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        self.refresh_btn = make_icon_button("refresh", "重新扫描并同步显示器状态 (F5)", "#A9BDD2", 40)
        self.refresh_btn.clicked.connect(self._rescan)
        toolbar.addWidget(self.refresh_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        toolbar_col.addLayout(toolbar)
        topbar.addLayout(toolbar_col, 0)
        main_layout.addLayout(topbar)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("pageScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll.viewport().setStyleSheet("background: transparent;")
        self.page_host = QWidget()
        self.page_host.setObjectName("pageContent")
        self.page_layout = QVBoxLayout(self.page_host)
        self.page_layout.setContentsMargins(0, 2, 8, 22)
        self.page_layout.setSpacing(0)
        self.scroll.setWidget(self.page_host)
        main_layout.addWidget(self.scroll, 1)

        layout.addWidget(main, 1)
        return shell

    def _connect_controller(self) -> None:
        c = self.controller
        c.connecting.connect(self._on_connecting)
        c.connected.connect(self._on_connected)
        c.connect_failed.connect(self._on_connect_failed)
        c.state_changed.connect(self._on_state_changed)
        c.write_started.connect(self._on_write_started)
        c.write_finished.connect(self._on_write_finished)
        c.link_changed.connect(self._on_link_changed)

    # ------------------------------------------------------------------ 窗口状态与托盘
    def _restore_window_state(self) -> None:
        saved_page = self.store.get("last_page", "overview")
        if saved_page in PAGE_META:
            self._current_page = saved_page
        geometry = self.store.get("window_geometry")
        restored = False
        if isinstance(geometry, str) and geometry:
            try:
                restored = self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))
            except Exception:
                restored = False
        if not restored:
            self._center_on_screen()
        else:
            self._ensure_on_screen()

    def _center_on_screen(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        w = min(self.width(), avail.width() - 40)
        h = min(self.height(), avail.height() - 40)
        self.resize(w, h)
        self.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)

    def _ensure_on_screen(self) -> None:
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            self._center_on_screen()

    def _save_window_state(self) -> None:
        try:
            self.store.data["window_geometry"] = bytes(self.saveGeometry().toBase64()).decode("ascii")
            self.store.data["last_page"] = self._current_page
            self.store.save()
        except Exception:
            pass

    def _build_tray(self) -> None:
        if self._no_tray or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(icons.app_icon(), self)
        self._tray.setToolTip(f"{APP_NAME} · 正在连接")
        menu = QMenu(self)
        show_action = menu.addAction("显示主窗口")
        show_action.triggered.connect(self._tray_show)
        menu.addSeparator()
        self._tray_inc = menu.addAction("亮度 +10%")
        self._tray_inc.triggered.connect(lambda: self._tray_brightness(10))
        self._tray_dec = menu.addAction("亮度 -10%")
        self._tray_dec.triggered.connect(lambda: self._tray_brightness(-10))
        menu.addSeparator()
        quit_action = menu.addAction("退出")
        quit_action.triggered.connect(self._quit_app)
        menu.aboutToShow.connect(self._update_tray_menu)
        self._tray_menu = menu
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._tray_activated)
        self._tray.show()

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._tray_show()

    def _tray_show(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _tray_brightness(self, delta: int) -> None:
        if not (self._link_ok and self._state is not None and self._state.brightness is not None):
            return
        if self._writes_inflight > 0 or self._scanning:
            return
        target = max(0, min(100, self._state.brightness + delta))
        if target != self._state.brightness:
            self.controller.set_value(VCP_BRIGHTNESS, target)

    def _update_tray_menu(self) -> None:
        if self._tray_inc is None or self._tray_dec is None:
            return
        state = self._state
        available = bool(self._link_ok and state is not None and state.brightness is not None and self._writes_inflight == 0 and not self._scanning)
        self._tray_inc.setEnabled(available and (state.brightness or 0) < 100)
        self._tray_dec.setEnabled(available and (state.brightness or 0) > 0)
        if state is not None and state.brightness is not None:
            self._tray_inc.setText(f"亮度 +10%（当前 {state.brightness}%）")
            self._tray_dec.setText(f"亮度 -10%（当前 {state.brightness}%）")

    def _update_tray_tooltip(self) -> None:
        if self._tray is None:
            return
        if self._info is None:
            self._tray.setToolTip(f"{APP_NAME} · 正在连接")
            return
        if self._link_ok and self._state is not None:
            preset = self._info.preset(self._state.preset_id)
            preset_text = preset.label if preset else "—"
            self._tray.setToolTip(f"{APP_NAME}\nDDC/CI 已连接 · 亮度 {self._state.brightness}% · {preset_text}")
        else:
            self._tray.setToolTip(f"{APP_NAME}\n{self._short_link_text()}")

    def _quit_app(self) -> None:
        self._allow_close = True
        if self._tray is not None:
            self._tray.hide()
        self.close()
        QApplication.quit()

    # ------------------------------------------------------------------ 连接生命周期
    def _start_connect(self) -> None:
        self.controller.connect_monitor()

    def _rescan(self) -> None:
        if self._pages:
            self._scanning = True
            self._refresh_pill()
        self.controller.connect_monitor()

    def _on_connecting(self) -> None:
        self._scanning = True
        if not self._pages:
            self.loading_view.start()
            self.stack.setCurrentWidget(self.loading_view)
        else:
            self._refresh_pill()

    def _on_connected(self, info, state) -> None:
        was_connected = self._info is not None
        self._scanning = False
        self._info = info
        self._state = state
        self._link_ok = True
        self._link_text = "DDC/CI 已连接"
        self._last_state_time = time.monotonic()
        self.loading_view.stop()
        self._rebuild_pages(info, state)
        self.stack.setCurrentWidget(self.shell)
        self._device_name.setText(info.display_name)
        self._update_sidebar_device()
        self._refresh_pill()
        self._update_tray_tooltip()
        self._auto_timer.start()
        if was_connected:
            self._notify("已重新扫描并同步显示器状态。", "success", 2400)

    def _on_connect_failed(self, message: str) -> None:
        self._scanning = False
        self.loading_view.stop()
        self._auto_timer.stop()
        self._link_ok = False
        self._link_text = "未连接"
        if self._pages:
            self._refresh_pill()
            self._update_sidebar_device()
            self._update_tray_tooltip()
            self._notify("重新扫描失败：" + message, "error", 5200)
        else:
            self.error_view.set_message(message)
            self.stack.setCurrentWidget(self.error_view)
            self._update_tray_tooltip()

    def _on_link_changed(self, ok: bool, text: str) -> None:
        was_ok = self._link_ok
        self._link_ok = ok
        self._link_text = text if not ok else "DDC/CI 已连接"
        self._refresh_pill()
        self._update_sidebar_device()
        self._update_tray_tooltip()
        if was_ok and not ok and self._writes_inflight == 0:
            self._notify(f"与显示器的 DDC/CI 通信中断：{self._short_link_text()}。点击右上角刷新可重新连接。", "warn", 4200)

    def _on_state_changed(self, state) -> None:
        self._state = state
        self._last_state_time = time.monotonic()
        if not self._pages:
            return
        for page in self._pages.values():
            page.apply_state(state)
        self._update_sidebar_device()
        self._refresh_pill()
        self._update_tray_tooltip()

    def _on_write_started(self) -> None:
        self._writes_inflight += 1
        self._refresh_pill()

    def _on_write_finished(self, result: WriteResult) -> None:
        for page in self._pages.values():
            try:
                page.on_write_result(result)
            except Exception:
                pass
        self._show_result_toast(result)
        self._writes_inflight = max(0, self._writes_inflight - 1)
        self._refresh_pill()
        self._update_tray_menu()

    def _show_result_toast(self, result: WriteResult) -> None:
        info = self._info
        kind = result.kind
        if not result.ok:
            self._notify(result.message or "操作没有成功，请重试。", "error", 4800)
            return
        if kind == "value":
            if result.snapped:
                self._notify(result.message or "显示器将数值吸附到了最近的合法档位。", "info", 3000)
            return
        if kind == "preset":
            self._notify(f"色彩预设已切换为「{result.target_label}」。", "success", 2600)
        elif kind == "input":
            text = result.message or f"已切换到 {result.target_label}。"
            self._notify(text, "warn" if result.unverified else ("info" if "已经" in text else "success"), 4400 if result.unverified else 2600)
        elif kind == "language":
            label = language_label(info, self._state.language if self._state else result.requested) if info else str(result.requested)
            self._notify(f"OSD 语言已切换为 {label}。", "success", 2600)
        elif kind == "power":
            self._notify(result.message or "已发送电源命令。", "warn", 4200)
        elif kind == "command":
            self._notify(result.message or "已发送重置命令。", "warn" if result.unverified else "success", 4200)
        elif kind == "scene":
            self._notify(result.message or "场景已应用。", "success", 2800)

    # ------------------------------------------------------------------ 页面
    def _rebuild_pages(self, info, state) -> None:
        if self._page_stack is not None:
            self.page_layout.removeWidget(self._page_stack)
            self._page_stack.setParent(None)
            self._page_stack.deleteLater()
            self._page_stack = None
        self._pages = {}
        stack = QStackedWidget()
        stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self._page_stack = stack

        overview = OverviewPage(self.controller, info, state, self._notify)
        overview.openScenesRequested.connect(lambda: self.navigate("scenes"))
        pages: dict[str, QWidget] = {
            "overview": overview,
            "picture": PicturePage(self.controller, info, state, self._notify),
            "color": ColorPage(self.controller, info, state, self._notify),
            "scenes": ScenesPage(self.controller, info, state, self._notify, self.store),
            "system": SystemPage(self.controller, info, state, self._notify),
            "diagnostics": DiagnosticsPage(self.controller, info, state, self._notify),
        }
        for key in PAGE_ORDER:
            page = pages[key]
            self._pages[key] = page
            stack.addWidget(page)
        self.page_layout.addWidget(stack)

        if self._current_page not in self._pages:
            self._current_page = "overview"
        for page in self._pages.values():
            page.apply_state(state)
        self.navigate(self._current_page)

    def navigate(self, key: str) -> None:
        if key not in self._pages or self._page_stack is None:
            return
        self._current_page = key
        self._page_stack.setCurrentWidget(self._pages[key])
        for nav_key, btn in self._nav_buttons.items():
            btn.set_active(nav_key == key)
        eyebrow, title, subtitle, _ = PAGE_META[key]
        self._eyebrow.setText(eyebrow)
        self._title_label.setText(title)
        self._subtitle_label.setText(subtitle)
        self.scroll.verticalScrollBar().setValue(0)

    # ------------------------------------------------------------------ 状态与提示
    def _short_link_text(self) -> str:
        text = self._link_text or ""
        if "待机" in text:
            return "显示器已待机"
        if "关机" in text:
            return "显示器已关机"
        if "输入源" in text:
            return "等待新的输入信号"
        if "重新初始化" in text:
            return "显示器正在重新初始化"
        if "未连接" in text:
            return "未连接"
        if self._scanning:
            return "正在扫描显示器"
        return "DDC 无响应"

    def _refresh_pill(self) -> None:
        if not hasattr(self, "status_pill"):
            return
        if self._writes_inflight > 0:
            self.status_pill.set_state("busy", "正在写入显示器…")
        elif self._scanning:
            self.status_pill.set_state("busy", "正在扫描显示器…")
        elif self._link_ok:
            self.status_pill.set_state("ok", "DDC/CI 已连接")
        else:
            short = self._short_link_text()
            state = "warn" if any(w in short for w in ("待机", "关机", "输入", "初始化")) else "error"
            self.status_pill.set_state(state, short)

    def _update_sidebar_device(self) -> None:
        info, state = self._info, self._state
        if info is not None:
            self._device_name.setText(info.display_name)
        if info is None or state is None:
            self._device_sub.setText("正在连接…")
            return
        if self._link_ok:
            self._device_sub.setText(f"{input_label(info, state.input_code)} · 已连接")
        else:
            self._device_sub.setText(self._short_link_text())

    def _notify(self, text: str, kind: str = "success", duration: int = 3400) -> None:
        self.toast.show_message(text, kind, duration)
        self._position_toast()

    def _position_toast(self) -> None:
        if not hasattr(self, "toast"):
            return
        root = self.centralWidget()
        if root is not None:
            self.toast.reposition(root.width(), root.height(), SIDEBAR_WIDTH)

    # ------------------------------------------------------------------ 自动刷新
    def _auto_refresh(self) -> None:
        if not self._link_ok or not self._pages:
            return
        if not self.isVisible() or self.isMinimized():
            return
        if self.controller.has_pending or self._writes_inflight > 0 or self._scanning:
            return
        if QApplication.activeModalWidget() is not None:
            return
        if any(page.is_interacting() for page in self._pages.values()):
            return
        if time.monotonic() - self._last_state_time < 1.2:
            return
        self.controller.refresh(full=False)

    # ------------------------------------------------------------------ Qt 事件
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_toast()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._dark_title_applied:
            self._dark_title_applied = True
            # Qt 在 showEvent 返回后才真正把窗口映射到桌面；稍后再设置一次深色标题栏，
            # 否则部分 Windows 10 驱动会在映射时把属性重置回浅色。
            QTimer.singleShot(0, lambda: _enable_dark_titlebar(self))
            QTimer.singleShot(180, lambda: _enable_dark_titlebar(self))
        self._position_toast()
        if self._info is not None and self._link_ok and not self.controller.has_pending and self._pages:
            QTimer.singleShot(250, self._refresh_after_show)

    def _refresh_after_show(self) -> None:
        if self.isVisible() and not self.isMinimized() and self._link_ok and not self.controller.has_pending and self._writes_inflight == 0:
            self.controller.refresh(full=False)

    def closeEvent(self, event) -> None:
        self._save_window_state()
        if self._tray is not None and not self._allow_close:
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self._tray.showMessage(
                    APP_NAME,
                    "窗口已最小化到系统托盘。点击托盘图标可重新打开，右键可快速调节亮度或退出。",
                    QSystemTrayIcon.MessageIcon.Information,
                    3600,
                )
            return
        self.loading_view.stop()
        self._auto_timer.stop()
        if self._tray is not None:
            self._tray.hide()
        self.controller.shutdown()
        event.accept()
