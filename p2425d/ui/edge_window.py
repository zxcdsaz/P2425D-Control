"""P2425D 桌面浮条（Edge 版）：吸附屏幕边缘、悬停展开的极简控制器。

视觉参考岛仔的状态页：深色圆角面板贴在屏幕边缘，收起时只留一条细胶囊，
鼠标移入后展开亮度 / 对比度 / 锐度、色彩预设和一键场景，移开自动收回。
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..capabilities import (
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_SHARPNESS,
    MonitorInfo,
)
from ..color_filter import ColorFilterState, read_color_filter_state, toggle_color_filter
from ..controller import DDCController, MonitorState, WriteResult
from ..scenes import BUILTIN_SCENES, Scene, scene_matches
from ..store import AppStore
from . import icons
from .dialogs import ConfirmDialog
from .theme import C, font, num_font
from .widgets import _JumpSlider, qss_rgba

# --------------------------------------------------------------------------- 尺寸与配色

CARD_W = 392          # 展开面板的逻辑宽度
PILL_W = 148          # 收起胶囊的逻辑宽度（容纳亮度、「滤镜」和接口快捷按钮）
PILL_H = 28
PANEL_H = 436         # 比旧版 +60：底部增加「显示器接口」切换区
SHADOW_M = 14         # 窗口四周留给阴影的透明边距
HOVER_EXPAND_DELAY_MS = 450  # 胶囊悬停停留多久才展开（避免鼠标划过误触）
WIN_W_MIN = PILL_W + 2 * SHADOW_M
WIN_W_MAX = CARD_W + 2 * SHADOW_M
WIN_H_PILL = PILL_H + 2 * SHADOW_M
WIN_H_PANEL = PANEL_H + 2 * SHADOW_M

E_BG_TOP = "#131C22"
E_BG_BOTTOM = "#0E151A"
E_BORDER = "#2B3A43"
E_TILE = "#182228"
E_TILE_BORDER = "#26343D"
E_TRACK = "#26343D"
E_TEXT = "#EFF5F7"
E_TEXT_2 = "#B7C6CE"
E_MUTED = "#8A9BA5"
E_DIM = "#63757F"
E_AMBER = "#F4B65E"
E_BLUE = "#56A8FF"
E_TEAL = "#3AD3BD"
E_GREEN = "#3ED598"
E_RED = "#FF7A7D"

EDGES: list[tuple[str, str]] = [("top", "屏幕顶部"), ("bottom", "屏幕底部"), ("left", "屏幕左侧"), ("right", "屏幕右侧")]

EDGE_PRESETS: list[tuple[str, str, str]] = [
    ("standard", "标准", "#4DA3FF"),
    ("movie", "电影", "#FFA45C"),
    ("game", "游戏", "#E36BFF"),
    ("warm", "暖色", "#FFB55C"),
    ("cool", "冷色", "#7AD7FF"),
    ("custom", "自定义", "#B48BFF"),
]
EDGE_PRESET_LABELS = {pid: label for pid, label, _ in EDGE_PRESETS}

EDGE_INPUT_ACCENTS: dict[int, str] = {
    0x0F: "#56A8FF",   # DisplayPort
    0x11: "#3ED598",   # HDMI
}

EDGE_STYLE = f"""
QFrame#edgeCard {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {E_BG_TOP}, stop:1 {E_BG_BOTTOM});
    border: 1px solid {E_BORDER};
    border-radius: 14px;
}}
QFrame#edgeCard[mode="pill"] {{
    background: rgba(255, 255, 255, 205);
    border: 1px solid rgba(255, 255, 255, 170);
}}
QFrame#edgeTile {{
    background-color: {E_TILE};
    border: 1px solid {E_TILE_BORDER};
    border-radius: 14px;
}}
QPushButton#edgeIconBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 0px;
}}
QPushButton#edgeIconBtn:hover {{
    background-color: #1D2B34;
    border-color: #31444F;
}}
QPushButton#edgeIconBtn:checked {{
    background-color: {qss_rgba(E_BLUE, 34)};
    border-color: {qss_rgba(E_BLUE, 100)};
}}
QPushButton#edgeLinkBtn {{
    background-color: transparent;
    border: none;
    color: #8FC7FF;
    font-size: 11px;
    font-weight: 600;
    padding: 0px 2px;
}}
QPushButton#edgeLinkBtn:hover {{
    color: #C0E0FF;
}}
QPushButton#edgeFilterBtn {{
    background-color: transparent;
    border: 1px solid #2B3B46;
    border-radius: 8px;
    color: #AFC2CE;
    font-size: 11px;
    font-weight: 600;
    padding: 0px 6px;
}}
QPushButton#edgeFilterBtn:hover {{
    background-color: #1D2B34;
    border-color: #31444F;
    color: #EFF5F7;
}}
QPushButton#edgeFilterBtn:checked {{
    background-color: {qss_rgba(E_AMBER, 34)};
    border-color: {qss_rgba(E_AMBER, 125)};
    color: #FFD592;
}}
QPushButton#edgeFilterBtn:disabled {{
    color: #5B6B75;
    border-color: #1E2A32;
}}
"""


def apply_edge_theme(app: QApplication) -> None:
    """在通用主题基础上追加浮条专用样式。"""
    from . import theme

    theme.apply_app_theme(app)
    app.setStyleSheet(app.styleSheet() + EDGE_STYLE)


# --------------------------------------------------------------------------- 小部件


class EdgeSlider(QWidget):
    """浮条里的滑条：大号（亮度）或紧凑（对比度 / 锐度）。"""

    committed = Signal(int, int)
    previewed = Signal(int, int)
    interactionChanged = Signal(bool)

    def __init__(
        self,
        title: str,
        code: int,
        accent: str,
        minimum: int,
        maximum: int,
        step: int = 1,
        suffix: str = "%",
        initial: int = 50,
        large: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.code = code
        self.accent = accent
        self.suffix = suffix
        self._large = large
        self._value = initial
        self._dragging = False
        self._guard = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(480)
        self._timer.timeout.connect(self._on_debounce)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4 if large else 3)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {accent}; font-size: {12 if large else 10}px;")
        dot.setFixedWidth(12 if large else 10)
        top.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self._make_title(title))
        top.addStretch(1)
        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(2)
        self._value_label = QLabel(str(initial))
        self._value_label.setFont(num_font(33 if large else 21, QFont.Weight.DemiBold))
        self._value_label.setStyleSheet(f"color: {E_TEXT};")
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        self._value_label.setMinimumWidth(62 if large else 36)
        value_row.addWidget(self._value_label, 0, Qt.AlignmentFlag.AlignBottom)
        self._suffix = QLabel(suffix)
        self._suffix.setFont(font(12 if large else 10, QFont.Weight.DemiBold))
        self._suffix.setStyleSheet(f"color: {E_MUTED};")
        self._suffix.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        if suffix:
            value_row.addWidget(self._suffix, 0, Qt.AlignmentFlag.AlignBottom)
        top.addLayout(value_row)
        root.addLayout(top)

        self.slider = _JumpSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setSingleStep(step)
        self.slider.setPageStep(max(step, ((maximum - minimum) // 10 // step) * step or step))
        self.slider.setValue(initial)
        self.slider.setFixedHeight(24 if large else 22)
        self.slider.valueChanged.connect(self._on_value_changed)
        self.slider.sliderPressed.connect(self._on_pressed)
        self.slider.sliderReleased.connect(self._on_released)
        root.addWidget(self.slider)

        self._apply_style()

    def _make_title(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(font(13 if self._large else 12, QFont.Weight.DemiBold))
        lbl.setStyleSheet(f"color: {E_TEXT};")
        return lbl

    def _apply_style(self) -> None:
        accent = self.accent
        bg = QColor("#0A0F15")
        a = QColor(accent)
        dim_mix = QColor(
            int(a.red() * 0.55 + bg.red() * 0.45),
            int(a.green() * 0.55 + bg.green() * 0.45),
            int(a.blue() * 0.55 + bg.blue() * 0.45),
        ).name()
        groove = 8 if self._large else 6
        margin = -6 if self._large else -7
        self.slider.setStyleSheet(
            f"""
            QSlider::groove:horizontal {{ height: {groove}px; background: {E_TRACK}; border-radius: {groove / 2}px; }}
            QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {dim_mix}, stop:1 {accent}); border-radius: {groove / 2}px; }}
            QSlider::add-page:horizontal {{ background: {E_TRACK}; border-radius: {groove / 2}px; }}
            QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: {margin}px 0px; border-radius: 10px; background: #F4F8FB; border: 2px solid {accent}; }}
            QSlider::handle:horizontal:hover {{ background: #FFFFFF; border: 2px solid #FFFFFF; }}
            """
        )

    @property
    def value(self) -> int:
        return self._value

    @property
    def is_dragging(self) -> bool:
        return self._dragging

    def set_value(self, value: int | None) -> None:
        if value is None:
            return
        v = int(max(self.slider.minimum(), min(self.slider.maximum(), int(value))))
        self._value = v
        self._value_label.setText(str(v))
        if self._dragging or self.slider.isSliderDown():
            return
        self._guard = True
        self.slider.blockSignals(True)
        self.slider.setValue(v)
        self.slider.blockSignals(False)
        self._guard = False

    def _on_value_changed(self, value: int) -> None:
        self._value = int(value)
        self._value_label.setText(str(self._value))
        if self._guard:
            return
        self.previewed.emit(self.code, self._value)
        if not self._dragging:
            self._timer.start()

    def _on_pressed(self) -> None:
        self._timer.stop()
        self._dragging = True
        self.interactionChanged.emit(True)

    def _on_released(self) -> None:
        self._dragging = False
        self.interactionChanged.emit(False)
        self._emit_commit()

    def _on_debounce(self) -> None:
        if not self._dragging:
            self._emit_commit()

    def _emit_commit(self) -> None:
        self._timer.stop()
        self.committed.emit(self.code, self._value)


class PillChip(QAbstractButton):
    """色彩预设 / 场景使用的胶囊按钮。"""

    def __init__(
        self,
        label: str,
        accent: str,
        *,
        filled: bool = True,
        show_dot: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.label = label
        self.accent = accent
        self._filled = filled
        self._show_dot = show_dot
        self._selected = False
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(label)

    def set_selected(self, selected: bool) -> None:
        selected = bool(selected)
        if selected != self._selected:
            self._selected = selected
            self.update()

    def is_selected(self) -> bool:
        return self._selected

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def sizeHint(self) -> QSize:
        return QSize(52, 28)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            p.setOpacity(0.42)
        accent = QColor(self.accent)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 9, 9)

        text_color = QColor("#D2E0E8")
        dot_color = accent
        if self._selected and self._filled:
            p.fillPath(path, accent)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPath(path)
            text_color = QColor("#07131C")
            dot_color = QColor("#07131C")
        elif self._selected:
            p.fillPath(path, QColor("#1D3447"))
            p.setPen(QPen(accent, 1.3))
            p.drawPath(path)
            text_color = QColor("#F4FAFD")
            dot_color = accent
        else:
            p.fillPath(path, QColor("#1C2B38") if self._hover else QColor("#1A2630"))
            p.setPen(QPen(QColor("#3A566B") if self._hover else QColor("#2B3B46"), 1.0))
            p.drawPath(path)
        if self._show_dot:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(dot_color)
            p.drawEllipse(QPointF(9.5, self.height() / 2), 2.3, 2.3)
        p.setPen(text_color)
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.DemiBold if self._selected and self._filled else QFont.Weight.Medium)
        p.setFont(f)
        fm = p.fontMetrics()
        if self._show_dot:
            text_rect = QRectF(7, 0, self.width() - 7, self.height())
            max_text = self.width() - 16
        else:
            text_rect = QRectF(0, 0, self.width(), self.height())
            max_text = self.width() - 8
        p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, fm.elidedText(self.label, Qt.TextElideMode.ElideRight, int(max_text)))
        if self.hasFocus():
            ring = QPainterPath()
            ring.addRoundedRect(r.adjusted(2, 2, -2, -2), 7, 7)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 90), 1.0))
            p.drawPath(ring)
        p.end()


class DragSurface(QFrame):
    """支持按住拖动和右键菜单的面板区域（QFrame 以便 #edgeCard 样式生效）。"""

    dragStarted = Signal(QPoint)
    dragMoved = Signal(QPoint)
    dragFinished = Signal()
    menuRequested = Signal(QPoint)

    def __init__(self, parent: QWidget | None = None, *, hand: bool = True) -> None:
        super().__init__(parent)
        self._hand = hand
        self._pressed = False
        if hand:
            self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            if self._hand:
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.dragStarted.emit(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._pressed:
            self.dragMoved.emit(event.globalPosition().toPoint())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._pressed and event.button() == Qt.MouseButton.LeftButton:
            self._pressed = False
            if self._hand:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.dragFinished.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        self.menuRequested.emit(event.globalPos())
        event.accept()


def _short_input_label(label: str) -> str:
    low = label.lower()
    if low.startswith("displayport"):
        return "DP"
    if low.startswith("hdmi"):
        return "HDMI"
    if low.startswith("usb-c"):
        return "USB-C"
    if low.startswith("vga"):
        return "VGA"
    return label[:5]


class QuickInputButton(QAbstractButton):
    """收起胶囊上的接口快捷切换按钮（显示当前接口的短标签）。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = "HDMI"
        self._accent = QColor(E_GREEN)
        self._hover = False
        self._font = QFont("Microsoft YaHei UI")
        self._font.setPixelSize(9)
        self._font.setWeight(QFont.Weight.DemiBold)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._sync_size()

    def text(self) -> str:
        return self._label

    def set_display(self, label: str, accent: str) -> None:
        self._label = label
        self._accent = QColor(accent)
        self._sync_size()
        self.update()

    def _sync_size(self) -> None:
        fm = QFontMetrics(self._font)
        width = max(22, fm.horizontalAdvance(self._label) + 10)
        self.setFixedSize(width, 18)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 7, 7)
        fill = QColor(255, 255, 255, 245 if self._hover else 195)
        p.fillPath(path, fill)
        border = QColor(self._accent)
        border.setAlpha(235 if self._hover else 160)
        p.setPen(QPen(border, 1.0))
        p.drawPath(path)
        p.setPen(QColor("#10212B"))
        p.setFont(self._font)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._label)
        p.end()


class PillFilterButton(QAbstractButton):
    """收起胶囊上的系统颜色滤镜快捷开关（「滤镜」，长度与 HDMI 徽标相近略长）。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._active = False
        self._hover = False
        self._font = QFont("Microsoft YaHei UI")
        self._font.setPixelSize(9)
        self._font.setWeight(QFont.Weight.DemiBold)
        self.setFixedSize(40, 18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def is_active(self) -> bool:
        return self._active

    def set_active(self, active: bool) -> None:
        active = bool(active)
        if active != self._active:
            self._active = active
            self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        enabled = self.isEnabled()
        if self._active:
            fill = QColor(244, 182, 94, 150 if self._hover else 122)
            border = QColor("#D08E32")
            if not enabled:
                border.setAlpha(110)
            text_color = QColor("#6E4100") if enabled else QColor("#95866F")
        else:
            fill = QColor(255, 255, 255, 245 if self._hover else 190)
            border = QColor("#9DB1BE" if self._hover else "#C2D0D8")
            text_color = QColor("#10212B") if self._hover else QColor("#3A5361")
            if not enabled:
                text_color = QColor("#93A5AE")
        p.fillPath(path, fill)
        p.setPen(QPen(border, 1.0))
        p.drawPath(path)
        p.setPen(text_color)
        p.setFont(self._font)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "滤镜")
        p.end()


class PillWidget(DragSurface):
    """收起状态：极窄小胶囊，显示亮度百分比、系统滤镜开关与接口快捷切换。"""

    quickInputClicked = Signal()
    filterClicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(2)

        logo = QLabel()
        logo.setFixedSize(12, 12)
        logo.setPixmap(icons.app_pixmap(12, 2.0))
        logo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)

        self._dot = QLabel("●")
        self._dot.setFixedWidth(5)
        self._dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._dot.setStyleSheet("color: #D18A2E; font-size: 7px;")
        layout.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._value = QLabel("连接中…")
        self._value.setStyleSheet("color: #5A6D78; font-size: 10px; font-weight: 500;")
        layout.addWidget(self._value, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addStretch(1)
        self.filter_btn = PillFilterButton(self)
        self.filter_btn.setToolTip("点击开启系统颜色滤镜")
        self.filter_btn.clicked.connect(lambda checked=False: self.filterClicked.emit())
        self.filter_btn.hide()
        layout.addWidget(self.filter_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.input_btn = QuickInputButton(self)
        self.input_btn.setToolTip("点击快速切换显示器接口")
        self.input_btn.clicked.connect(lambda checked=False: self.quickInputClicked.emit())
        self.input_btn.hide()
        layout.addWidget(self.input_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        for child in (self._dot, self._value):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._mode = "connecting"
        self._brightness = None

    def set_filter_info(self, supported: bool, active: bool, filter_label: str, usable: bool) -> None:
        self.filter_btn.setVisible(supported)
        self.filter_btn.setEnabled(usable)
        self.filter_btn.set_active(active)
        if not supported:
            return
        if not usable:
            self.filter_btn.setToolTip("颜色滤镜快捷键未开启：请先在 Windows 设置 → 辅助功能 → 颜色滤镜 中开启快捷键")
        elif active:
            self.filter_btn.setToolTip(f"系统颜色滤镜：已开启（{filter_label}）· 点击关闭")
        else:
            self.filter_btn.setToolTip(f"系统颜色滤镜：已关闭 · 点击开启（当前类型：{filter_label}）")

    def set_connecting(self) -> None:
        self._mode = "connecting"
        self._dot.setStyleSheet("color: #D18A2E; font-size: 7px;")
        self._value.setText("连接中…")
        self._value.setStyleSheet("color: #5A6D78; font-size: 10px; font-weight: 500;")
        self.input_btn.hide()

    def set_offline(self) -> None:
        self._mode = "offline"
        self._dot.setStyleSheet("color: #C9484E; font-size: 7px;")
        self._value.setText("离线")
        self._value.setStyleSheet("color: #C9484E; font-size: 10px; font-weight: 500;")
        self.input_btn.hide()

    def set_online(self, brightness: int | None, preset_label: str = "", update_brightness: bool = True) -> None:
        self._mode = "online"
        self._dot.setStyleSheet("color: #1B9E6B; font-size: 7px;")
        self._value.setStyleSheet("color: #13222C; font-size: 10px; font-weight: 600;")
        if update_brightness:
            self._brightness = brightness
            self._refresh_brightness()

    def set_input_info(self, current_label: str | None, next_label: str | None = None, accent: str = E_GREEN) -> None:
        if not current_label or not next_label:
            self.input_btn.hide()
            return
        self.input_btn.set_display(_short_input_label(current_label), accent)
        self.input_btn.setToolTip(f"当前接口：{current_label} · 点击快速切换到 {next_label}（会先确认）")
        self.input_btn.show()

    def preview_brightness(self, value: int) -> None:
        if self._mode != "online":
            return
        self._brightness = value
        self._refresh_brightness()

    def _refresh_brightness(self) -> None:
        if self._brightness is None:
            self._value.setText("—")
        else:
            self._value.setText(f"{self._brightness}%")


# --------------------------------------------------------------------------- 主窗口


class EdgeWindow(QWidget):
    def __init__(
        self,
        controller: DDCController | None = None,
        store: AppStore | None = None,
        *,
        no_tray: bool = False,
        auto_connect: bool = True,
    ) -> None:
        super().__init__(None)
        self.controller = controller or DDCController()
        self.store = store or AppStore()
        self._no_tray = no_tray or bool(os.environ.get("P2425D_NO_TRAY"))
        self._auto_connect = auto_connect

        saved_edge = self.store.get("edge_side", "top")
        self._edge = saved_edge if saved_edge in {e for e, _ in EDGES} else "top"
        try:
            anchor = float(self.store.get("edge_anchor", 0.5))
        except (TypeError, ValueError):
            anchor = 0.5
        self._anchor = max(0.0, min(1.0, anchor))
        self._pinned = bool(self.store.get("edge_pinned", False))
        self._screen_name = str(self.store.get("edge_screen", "") or "")
        self._expanded = False
        self._anim: QPropertyAnimation | None = None
        self._closing = False
        self._allow_close = False
        self._menu_open = False
        self._drag_active = False
        self._drag_moved = False
        self._drag_origin = QPoint()
        self._drag_press = QPoint()

        self._info: MonitorInfo | None = None
        self._state: MonitorState | None = None
        self._link_ok = False
        self._connecting = False
        self._writes_inflight = 0
        self._last_state_time = 0.0
        self._pending_preset: str | None = None
        self._pending_input: int | None = None
        self._scene_busy = False
        self._color_filter: ColorFilterState = ColorFilterState()
        self._footer_token = 0

        self._tray: QSystemTrayIcon | None = None
        self._tray_menu: QMenu | None = None

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowTitle("P2425D 桌面浮条")
        self.setWindowIcon(icons.app_icon())

        self._build_ui()
        self._build_timers()
        self._refresh_color_filter_ui()
        self._connect_controller()
        self._build_tray()

        # 初始几何：未固定时收起，固定时直接展开
        self._set_expanded(self._pinned, animate=False)
        if not self._link_ok:
            self.pill.set_connecting()
            self._set_footer("正在连接显示器…", "muted", persist=True)

        if auto_connect:
            QTimer.singleShot(0, self.controller.connect_monitor)

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        self._card = DragSurface(self, hand=False)
        self._card.setObjectName("edgeCard")
        self._card.menuRequested.connect(self._open_menu)
        self._card.dragStarted.connect(self._begin_drag)
        self._card.dragMoved.connect(self._update_drag)
        self._card.dragFinished.connect(self._end_drag)
        self._card_shadow = QGraphicsDropShadowEffect(self._card)
        self._card_shadow.setBlurRadius(26)
        self._card_shadow.setOffset(0, 5)
        self._card_shadow.setColor(QColor(0, 0, 0, 170))
        self._card.setGraphicsEffect(self._card_shadow)

        self._panel = self._build_panel(self._card)
        self.pill = PillWidget(self._card)
        self.pill.setToolTip("P2425D 显示控制 · 悬停片刻展开，按住拖动可移动位置，右键更多")
        self.pill.menuRequested.connect(self._open_menu)
        self.pill.dragStarted.connect(self._begin_drag)
        self.pill.dragMoved.connect(self._update_drag)
        self.pill.dragFinished.connect(self._end_drag)
        self.pill.quickInputClicked.connect(self._quick_switch_input)
        self.pill.filterClicked.connect(self._on_filter_clicked)

        # 首次布局尺寸
        self.resize(WIN_W_MIN, WIN_H_PILL)
        self._layout_children()

    def _build_panel(self, parent: QWidget) -> QWidget:
        panel = QWidget(parent)
        panel.setFixedSize(CARD_W, PANEL_H)
        root = QVBoxLayout(panel)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(0)

        # ---- 顶栏（按住可拖动浮条到屏幕任意位置，松开后吸附到最近的边缘）
        header = DragSurface(panel)
        self._header = header
        header.setFixedHeight(30)
        header.setToolTip("按住拖动可移动浮条位置")
        header.menuRequested.connect(self._open_menu)
        header.dragStarted.connect(self._begin_drag)
        header.dragMoved.connect(self._update_drag)
        header.dragFinished.connect(self._end_drag)
        h = QHBoxLayout(header)
        h.setContentsMargins(2, 0, 0, 0)
        h.setSpacing(8)
        logo = QLabel()
        logo.setFixedSize(24, 24)
        logo.setPixmap(icons.app_pixmap(24, 2.0))
        logo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(0)
        title = QLabel("P2425D")
        title.setFont(num_font(15, QFont.Weight.DemiBold))
        title.setStyleSheet(f"color: {E_TEXT};")
        titles.addWidget(title)
        self._subtitle = QLabel("显示控制 · 连接中")
        self._subtitle.setFont(font(10.5))
        self._subtitle.setStyleSheet(f"color: {E_MUTED};")
        titles.addWidget(self._subtitle)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._subtitle.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        h.addLayout(titles)
        h.addStretch(1)
        self._filter_btn = QPushButton("滤镜")
        self._filter_btn.setObjectName("edgeFilterBtn")
        self._filter_btn.setFixedSize(46, 24)
        self._filter_btn.setCheckable(True)
        self._filter_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._filter_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._filter_btn.setToolTip("系统颜色滤镜")
        self._filter_btn.clicked.connect(self._on_filter_clicked)
        h.addWidget(self._filter_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._pin_btn = QPushButton()
        self._pin_btn.setObjectName("edgeIconBtn")
        self._pin_btn.setFixedSize(28, 28)
        self._pin_btn.setIconSize(QSize(16, 16))
        self._pin_btn.setCheckable(True)
        self._pin_btn.setChecked(self._pinned)
        self._pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pin_btn.setIcon(icons.svg_icon("pin", "#93A7B4", 16, active_color="#8FCBFF"))
        self._pin_btn.setToolTip("固定展开")
        self._pin_btn.toggled.connect(self._on_pin_toggled)
        h.addWidget(self._pin_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._menu_btn = QPushButton()
        self._menu_btn.setObjectName("edgeIconBtn")
        self._menu_btn.setFixedSize(28, 28)
        self._menu_btn.setIconSize(QSize(16, 16))
        self._menu_btn.setIcon(icons.svg_icon("more", "#93A7B4", 16))
        self._menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._menu_btn.setToolTip("更多：固定、切换吸附边、居中、重新连接、退出")
        self._menu_btn.clicked.connect(self._on_menu_button)
        h.addWidget(self._menu_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(header)
        root.addSpacing(8)

        # ---- 亮度卡片
        bright_tile = self._tile(panel)
        bl = QVBoxLayout(bright_tile)
        bl.setContentsMargins(12, 8, 12, 8)
        bl.setSpacing(0)
        self.brightness_slider = EdgeSlider(
            "亮度", VCP_BRIGHTNESS, E_AMBER, 0, 100, 1, "%",
            self._state.brightness if self._state and self._state.brightness is not None else 59,
            large=True,
        )
        self.brightness_slider.previewed.connect(self._on_preview)
        self.brightness_slider.committed.connect(self._on_commit)
        bl.addWidget(self.brightness_slider)
        bright_tile.setFixedHeight(88)
        root.addWidget(bright_tile)
        root.addSpacing(8)

        # ---- 对比度 + 锐度
        second = QWidget(panel)
        second.setFixedHeight(72)
        sl = QHBoxLayout(second)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(10)

        contrast_tile = self._tile(panel)
        cl = QVBoxLayout(contrast_tile)
        cl.setContentsMargins(11, 8, 11, 8)
        cl.setSpacing(0)
        self.contrast_slider = EdgeSlider(
            "对比度", VCP_CONTRAST, E_BLUE, 25, 100, 1, "%",
            self._state.contrast if self._state and self._state.contrast is not None else 59,
            large=False,
        )
        self.contrast_slider.committed.connect(self._on_commit)
        cl.addWidget(self.contrast_slider)
        sl.addWidget(contrast_tile, 1)

        sharp_tile = self._tile(panel)
        shl = QVBoxLayout(sharp_tile)
        shl.setContentsMargins(11, 8, 11, 8)
        shl.setSpacing(0)
        self.sharpness_slider = EdgeSlider(
            "锐度", VCP_SHARPNESS, E_TEAL, 0, 100, 10, "",
            self._state.sharpness if self._state and self._state.sharpness is not None else 50,
            large=False,
        )
        self.sharpness_slider.committed.connect(self._on_commit)
        shl.addWidget(self.sharpness_slider)
        sl.addWidget(sharp_tile, 1)
        root.addWidget(second)
        root.addSpacing(10)

        # ---- 色彩预设
        cap1 = QHBoxLayout()
        cap1.setContentsMargins(2, 0, 2, 0)
        cap1.setSpacing(4)
        cap1.addWidget(self._caption("色彩预设"))
        cap1.addStretch(1)
        cap1.addWidget(self._caption("点按切换", dim=True))
        root.addLayout(cap1)
        root.addSpacing(5)

        self._preset_chips: dict[str, PillChip] = {}
        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(5)
        for pid, label, accent in EDGE_PRESETS:
            chip = PillChip(label, accent, filled=True, show_dot=True)
            chip.setToolTip(f"切换到「{label}」预设")
            chip.clicked.connect(lambda checked=False, p=pid: self._select_preset(p))
            self._preset_chips[pid] = chip
            preset_row.addWidget(chip, 1)
        root.addLayout(preset_row)
        root.addSpacing(8)

        # ---- 一键场景
        cap2 = QHBoxLayout()
        cap2.setContentsMargins(2, 0, 2, 0)
        cap2.setSpacing(4)
        cap2.addWidget(self._caption("一键场景"))
        cap2.addStretch(1)
        cap2.addWidget(self._caption("整组写入", dim=True))
        root.addLayout(cap2)
        root.addSpacing(5)

        self._scene_chips: dict[str, PillChip] = {}
        scene_row = QHBoxLayout()
        scene_row.setContentsMargins(0, 0, 0, 0)
        scene_row.setSpacing(6)
        for scene in BUILTIN_SCENES:
            chip = PillChip(scene.name, _scene_color(scene), filled=False, show_dot=True)
            chip.setToolTip(self._scene_hint(scene))
            chip.clicked.connect(lambda checked=False, sc=scene: self._apply_scene(sc))
            self._scene_chips[scene.id] = chip
            scene_row.addWidget(chip, 1)
        root.addLayout(scene_row)
        root.addSpacing(8)

        # ---- 显示器接口（输入源切换；连接后按实际支持的接口生成胶囊）
        input_section = QWidget(panel)
        input_layout = QVBoxLayout(input_section)
        input_layout.setContentsMargins(0, 0, 0, 0)
        input_layout.setSpacing(5)
        cap3 = QHBoxLayout()
        cap3.setContentsMargins(2, 0, 2, 0)
        cap3.setSpacing(4)
        cap3.addWidget(self._caption("显示器接口"))
        cap3.addStretch(1)
        cap3.addWidget(self._caption("切换前确认", dim=True))
        input_layout.addLayout(cap3)
        self._input_row_widget = QWidget(input_section)
        self._input_row = QHBoxLayout(self._input_row_widget)
        self._input_row.setContentsMargins(0, 0, 0, 0)
        self._input_row.setSpacing(6)
        input_layout.addWidget(self._input_row_widget)
        self._input_section = input_section
        self._input_section.hide()
        self._input_chips: dict[int, PillChip] = {}
        root.addWidget(self._input_section)
        root.addStretch(1)

        # ---- 底部状态行
        footer = QWidget(panel)
        footer.setFixedHeight(18)
        fl = QHBoxLayout(footer)
        fl.setContentsMargins(2, 0, 0, 0)
        fl.setSpacing(6)
        self._footer = QLabel("读数来自显示器回读")
        self._footer.setFont(font(10.5))
        self._footer.setStyleSheet(f"color: {E_MUTED};")
        fl.addWidget(self._footer, 1)
        self._retry_btn = QPushButton("重试")
        self._retry_btn.setObjectName("edgeLinkBtn")
        self._retry_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._retry_btn.setToolTip("重新连接显示器")
        self._retry_btn.clicked.connect(self._reconnect)
        self._retry_btn.hide()
        fl.addWidget(self._retry_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addWidget(footer)
        return panel

    @staticmethod
    def _tile(parent: QWidget) -> QFrame:
        tile = QFrame(parent)
        tile.setObjectName("edgeTile")
        return tile

    @staticmethod
    def _caption(text: str, dim: bool = False) -> QLabel:
        lbl = QLabel(text)
        lbl.setFont(font(10.5, QFont.Weight.DemiBold if not dim else QFont.Weight.Normal))
        lbl.setStyleSheet(f"color: {E_DIM if dim else E_MUTED};")
        return lbl

    @staticmethod
    def _scene_hint(scene: Scene) -> str:
        return f"亮度 {scene.brightness}% · 对比 {scene.contrast} · 锐度 {scene.sharpness} · {EDGE_PRESET_LABELS.get(scene.preset_id, scene.preset_id)}"

    # ------------------------------------------------------------------ 几何与动画
    def _target_screen(self):
        for screen in QGuiApplication.screens():
            if screen.name() == self._screen_name:
                return screen
        if not self._screen_name:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                self._screen_name = screen.name()
            return screen
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            self._screen_name = screen.name()
        return screen

    def _target_geometry(self, expanded: bool, screen=None) -> QRect:
        """按吸附边 + 沿边锚点（0~1）计算窗口矩形。

        卡片可见边缘精确贴住屏幕边缘：阴影透明边距留在窗口外侧（允许窗口坐标到
        屏幕外 SHADOW_M 像素），因此吸附后不会出现一条透明空隙。
        """
        screen = screen or self._target_screen()
        win_w = (CARD_W if expanded else PILL_W) + 2 * SHADOW_M
        win_h = (PANEL_H if expanded else PILL_H) + 2 * SHADOW_M
        if screen is None:
            return QRect(100, 100, int(win_w), int(win_h))
        avail = screen.availableGeometry()
        # 窗口含四周 SHADOW_M 的透明阴影边距；让窗口的卡片区域（而非整个窗口）贴边。
        x_min = avail.x() - SHADOW_M
        x_max = avail.x() + avail.width() - win_w + SHADOW_M
        y_min = avail.y() - SHADOW_M
        y_max = avail.y() + avail.height() - win_h + SHADOW_M
        if self._edge in ("top", "bottom"):
            center_x = avail.x() + self._anchor * avail.width()
            x = int(round(center_x - win_w / 2))
            x = max(x_min, min(x_max, x))
            y = y_min if self._edge == "top" else y_max
        else:
            center_y = avail.y() + self._anchor * avail.height()
            y = int(round(center_y - win_h / 2))
            y = max(y_min, min(y_max, y))
            x = x_min if self._edge == "left" else x_max
        return QRect(int(x), int(y), int(win_w), int(win_h))

    def _layout_children(self) -> None:
        card_w = max(1, self.width() - 2 * SHADOW_M)
        card_h = max(1, self.height() - 2 * SHADOW_M)
        self._card.setGeometry(SHADOW_M, SHADOW_M, card_w, card_h)
        if self._edge == "bottom":
            panel_y, pill_y = card_h - PANEL_H, card_h - PILL_H
        elif self._edge in ("left", "right"):
            panel_y, pill_y = (card_h - PANEL_H) // 2, (card_h - PILL_H) // 2
        else:
            panel_y, pill_y = 0, 0
        if self._edge == "left":
            panel_x, pill_x = 0, 0
        elif self._edge == "right":
            panel_x, pill_x = card_w - CARD_W, card_w - PILL_W
        else:
            panel_x, pill_x = (card_w - CARD_W) // 2, (card_w - PILL_W) // 2
        self._panel.setGeometry(panel_x, panel_y, CARD_W, PANEL_H)
        self.pill.setGeometry(pill_x, pill_y, PILL_W, PILL_H)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._layout_children()

    def _set_card_mode(self, mode: str) -> None:
        """收起胶囊使用白色半透明底色，展开面板使用深色卡片底色。"""
        if self._card.property("mode") == mode:
            return
        self._card.setProperty("mode", mode)
        style = self._card.style()
        style.unpolish(self._card)
        style.polish(self._card)
        self._card.update()

    def _set_expanded(self, expanded: bool, animate: bool = True) -> None:
        if self._closing:
            return
        self._expand_timer.stop()
        expanded = bool(expanded)
        target = self._target_geometry(expanded)
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self._expanded = expanded
        if expanded:
            self._set_card_mode("panel")
            self.pill.hide()
            self._panel.show()
            self._panel.raise_()
        if not animate or not self.isVisible():
            self.setGeometry(target)
            self._layout_children()
            if not expanded:
                self._set_card_mode("pill")
                self._panel.hide()
                self.pill.show()
                self.pill.raise_()
            return
        if self.geometry() == target:
            if not expanded:
                self._set_card_mode("pill")
                self._panel.hide()
                self.pill.show()
                self.pill.raise_()
            return
        anim = QPropertyAnimation(self, b"geometry", self)
        anim.setDuration(210 if expanded else 180)
        anim.setStartValue(self.geometry())
        anim.setEndValue(target)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.finished.connect(self._on_anim_finished)
        self._anim = anim
        anim.start()

    def _on_anim_finished(self) -> None:
        self._anim = None
        if not self._expanded:
            self._set_card_mode("pill")
            self._panel.hide()
            self.pill.show()
            self.pill.raise_()
        self._layout_children()

    # ------------------------------------------------------------------ 拖动位置与边缘吸附
    def _begin_drag(self, global_pos: QPoint) -> None:
        if self._closing:
            return
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
            self._set_card_mode("panel" if self._expanded else "pill")
            self._layout_children()
        self._collapse_timer.stop()
        self._expand_timer.stop()
        self._drag_active = True
        self._drag_moved = False
        self._drag_press = QPoint(global_pos)
        self._drag_origin = self.pos()

    def _update_drag(self, global_pos: QPoint) -> None:
        if not self._drag_active:
            return
        delta = global_pos - self._drag_press
        if not self._drag_moved and abs(delta.x()) + abs(delta.y()) >= 4:
            self._drag_moved = True
        self.move(self._drag_origin + delta)

    def _end_drag(self) -> None:
        if not self._drag_active:
            return
        self._drag_active = False
        if not self._drag_moved:
            return
        screen = QGuiApplication.screenAt(self.geometry().center()) or self._target_screen()
        if screen is not None:
            avail = screen.availableGeometry()
            center = self.geometry().center()
            dist = {
                "top": center.y() - avail.y(),
                "bottom": avail.y() + avail.height() - 1 - center.y(),
                "left": center.x() - avail.x(),
                "right": avail.x() + avail.width() - 1 - center.x(),
            }
            edge = min(dist, key=lambda key: dist[key])
            if edge in ("top", "bottom"):
                anchor = (center.x() - avail.x()) / max(1, avail.width())
            else:
                anchor = (center.y() - avail.y()) / max(1, avail.height())
            self._edge = edge
            self._anchor = max(0.0, min(1.0, anchor))
            self._screen_name = screen.name()
            self.store.data["edge_side"] = edge
            self.store.data["edge_anchor"] = round(self._anchor, 5)
            self.store.data["edge_screen"] = self._screen_name
            self.store.save()
        self._set_expanded(self._expanded, animate=True)

    # ------------------------------------------------------------------ 鼠标悬停
    def _build_timers(self) -> None:
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(110)
        self._hover_timer.timeout.connect(self._poll_hover)
        self._expand_timer = QTimer(self)
        self._expand_timer.setSingleShot(True)
        self._expand_timer.setInterval(HOVER_EXPAND_DELAY_MS)
        self._expand_timer.timeout.connect(self._try_expand)
        self._collapse_timer = QTimer(self)
        self._collapse_timer.setSingleShot(True)
        self._collapse_timer.setInterval(520)
        self._collapse_timer.timeout.connect(self._try_collapse)
        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(5000)
        self._auto_timer.timeout.connect(self._auto_refresh)
        self._auto_timer.timeout.connect(self._refresh_color_filter_ui)

    def _interacting(self) -> bool:
        return any(slider.is_dragging for slider in (self.brightness_slider, self.contrast_slider, self.sharpness_slider))

    def _cursor_inside(self) -> bool:
        return self.frameGeometry().contains(QCursor.pos())

    def _cursor_over_quick_input(self) -> bool:
        """光标是否悬停在收起胶囊的快捷按钮（接口切换或滤镜开关）上。"""
        if self._expanded or not self.pill.isVisible():
            return False
        cursor = QCursor.pos()
        for btn in (self.pill.input_btn, self.pill.filter_btn):
            if btn.isVisible() and btn.rect().contains(btn.mapFromGlobal(cursor)):
                return True
        return False

    def _try_expand(self) -> None:
        if self._closing or self._expanded or self._anim is not None or self._menu_open or self._drag_active:
            return
        if not self.isVisible() or not self._cursor_inside() or self._cursor_over_quick_input():
            return
        self._refresh_color_filter_ui()
        self._set_expanded(True, animate=True)

    def _poll_hover(self) -> None:
        if not self.isVisible() or self._closing or self._anim is not None or self._menu_open or self._drag_active:
            self._expand_timer.stop()
            return
        inside = self._cursor_inside()
        if inside:
            self._collapse_timer.stop()
            if not self._expanded:
                # 悬停在收起胶囊的接口快捷按钮上时保持收起，方便直接点击切换
                if self._cursor_over_quick_input():
                    self._expand_timer.stop()
                elif not self._expand_timer.isActive():
                    # 胶囊主体需要停留一段时间才展开，快速划过不会误触
                    self._expand_timer.start()
            return
        self._expand_timer.stop()
        if not self._expanded:
            self._collapse_timer.stop()
            return
        if self._pinned or self._interacting() or QApplication.activePopupWidget() is not None:
            return
        if not self._collapse_timer.isActive():
            self._collapse_timer.start()

    def _try_collapse(self) -> None:
        if self._closing or self._pinned or self._interacting() or self._menu_open or self._drag_active:
            return
        if QApplication.activePopupWidget() is not None:
            return
        if self._cursor_inside():
            return
        if self._expanded:
            self._set_expanded(False, animate=True)

    # ------------------------------------------------------------------ 控制器与刷新
    def _connect_controller(self) -> None:
        c = self.controller
        c.connecting.connect(self._on_connecting)
        c.connected.connect(self._on_connected)
        c.connect_failed.connect(self._on_connect_failed)
        c.state_changed.connect(self._on_state_changed)
        c.write_started.connect(self._on_write_started)
        c.write_finished.connect(self._on_write_finished)
        c.link_changed.connect(self._on_link_changed)

    def _on_connecting(self) -> None:
        self._connecting = True
        self._link_ok = False
        self._subtitle.setText("显示控制 · 正在连接…")
        self.pill.set_connecting()
        self._retry_btn.hide()
        self._set_footer("正在连接显示器…", "muted", persist=True)

    def _on_connected(self, info: MonitorInfo, state: MonitorState) -> None:
        self._connecting = False
        self._link_ok = True
        self._info = info
        self._state = state
        self._last_state_time = time.monotonic()
        self._subtitle.setText("显示控制 · 已连接")
        self._retry_btn.hide()
        self._set_footer("读数来自显示器回读", "muted", persist=True)
        self._rebuild_input_chips(info)
        self._apply_state(state)
        self._auto_timer.start()

    def _on_connect_failed(self, message: str) -> None:
        self._connecting = False
        self._link_ok = False
        self._auto_timer.stop()
        self._subtitle.setText("显示控制 · 未连接")
        self.pill.set_offline()
        self._footer_token += 1
        self._footer.setText("未检测到 P2425D · 点击重试")
        self._footer.setStyleSheet(f"color: {E_RED};")
        self._footer.setToolTip(message)
        self._retry_btn.setToolTip(message)
        self._retry_btn.show()

    def _on_link_changed(self, ok: bool, text: str) -> None:
        self._link_ok = ok
        if ok:
            if not self._connecting:
                self._subtitle.setText("显示控制 · 已连接")
            self._retry_btn.hide()
            if self._writes_inflight == 0 and not self._connecting:
                self._set_footer("读数来自显示器回读", "muted", persist=True)
            self._sync_pill_input()
            return
        self._subtitle.setText("显示控制 · 未连接")
        self.pill.set_offline()
        self._retry_btn.show()
        if self._writes_inflight == 0:
            self._footer_token += 1
            self._footer.setText("显示器无响应 · 点击重试")
            self._footer.setStyleSheet(f"color: {E_RED};")
            self._footer.setToolTip(text)

    def _on_state_changed(self, state: MonitorState) -> None:
        self._state = state
        self._last_state_time = time.monotonic()
        if not self._link_ok and not self._connecting:
            return
        self._apply_state(state)

    def _on_write_started(self) -> None:
        self._writes_inflight += 1

    def _on_write_finished(self, result: WriteResult) -> None:
        if result.kind == "preset":
            self._pending_preset = None
        elif result.kind == "scene":
            self._scene_busy = False
            for chip in self._scene_chips.values():
                chip.setEnabled(True)
        elif result.kind == "input":
            self._pending_input = None
        if self._state is not None:
            self._apply_state(self._state)
        self._describe_result(result)
        self._writes_inflight = max(0, self._writes_inflight - 1)

    def _describe_result(self, result: WriteResult) -> None:
        kind = result.kind
        if not result.ok:
            self._set_footer(result.message or "操作没有成功，请重试。", "error")
            return
        if kind == "value":
            if result.snapped and result.message:
                self._set_footer(result.message, "info")
            return
        if kind == "preset":
            self._set_footer(f"预设已切换为「{result.target_label}」", "success")
        elif kind == "scene":
            self._set_footer(result.message or "场景已应用", "success")
        elif kind == "input":
            if result.unverified:
                self._set_footer(f"已发送切换到「{result.target_label}」的命令，等待信号…", "warn")
                self._footer.setToolTip(result.message or "")
            else:
                self._set_footer(result.message or f"已切换到「{result.target_label}」", "success")

    def _apply_state(self, state: MonitorState) -> None:
        self.brightness_slider.set_value(state.brightness)
        self.contrast_slider.set_value(state.contrast)
        self.sharpness_slider.set_value(state.sharpness)
        target = self._pending_preset or state.preset_id
        for pid, chip in self._preset_chips.items():
            chip.set_selected(pid == target)
        for scene in BUILTIN_SCENES:
            chip = self._scene_chips.get(scene.id)
            if chip is not None:
                chip.set_selected(scene_matches(scene, state))
        self._sync_input_chips()
        preset_label = EDGE_PRESET_LABELS.get(state.preset_id or "", "—")
        if self._link_ok:
            self.pill.set_online(
                state.brightness,
                preset_label,
                update_brightness=not self.brightness_slider.is_dragging,
            )
        else:
            self.pill.set_offline()
        self._sync_pill_input()

    # ------------------------------------------------------------------ 显示器接口（输入源）
    def _rebuild_input_chips(self, info: MonitorInfo | None) -> None:
        while self._input_row.count():
            item = self._input_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._input_chips.clear()
        options = list(info.inputs) if info is not None else []
        self._input_section.setVisible(bool(options))
        if not options:
            return
        for option in options:
            accent = EDGE_INPUT_ACCENTS.get(option.code, E_BLUE)
            chip = PillChip(option.label, accent, filled=True, show_dot=True)
            chip.setToolTip(f"点击切换到 {option.label}（会先确认）")
            chip.clicked.connect(lambda checked=False, code=option.code: self._on_input_clicked(code))
            self._input_chips[option.code] = chip
            self._input_row.addWidget(chip, 1)
        self._sync_input_chips()

    def _input_label_for(self, code: int | None) -> str:
        if code is None or self._info is None:
            return "—"
        for option in self._info.inputs:
            if option.code == code:
                return option.label
        return "—"

    def _sync_input_chips(self) -> None:
        if not self._input_chips:
            return
        target = self._pending_input
        if target is None and self._state is not None:
            target = self._state.input_code
        for code, chip in self._input_chips.items():
            selected = code == target
            chip.set_selected(selected)
            label = self._input_label_for(code)
            chip.setToolTip("当前正在使用这个显示器接口" if selected else f"点击切换到 {label}（会先确认）")

    def _sync_pill_input(self) -> None:
        """同步收起胶囊上的接口快捷按钮。"""
        if not self._link_ok or self._state is None or self._info is None or len(self._info.inputs) < 2:
            self.pill.set_input_info(None, None)
            return
        inputs = self._info.inputs
        code = self._pending_input if self._pending_input is not None else self._state.input_code
        idx = next((i for i, opt in enumerate(inputs) if opt.code == code), 0)
        current = inputs[idx]
        next_option = inputs[(idx + 1) % len(inputs)]
        accent = EDGE_INPUT_ACCENTS.get(current.code, E_BLUE)
        self.pill.set_input_info(current.label, next_option.label, accent)

    def _next_input_code(self) -> int | None:
        if self._info is None or len(self._info.inputs) < 2:
            return None
        inputs = self._info.inputs
        code = self._pending_input
        if code is None and self._state is not None:
            code = self._state.input_code
        idx = next((i for i, opt in enumerate(inputs) if opt.code == code), 0)
        return inputs[(idx + 1) % len(inputs)].code

    def _quick_switch_input(self) -> None:
        code = self._next_input_code()
        if code is not None:
            self._on_input_clicked(code)

    # ------------------------------------------------------------------ 系统颜色滤镜
    def _refresh_color_filter_ui(self) -> None:
        self._set_color_filter_state_ui(read_color_filter_state())

    def _set_color_filter_state_ui(self, state: ColorFilterState) -> None:
        self._color_filter = state
        usable = state.supported and state.hotkey_enabled
        btn = self._filter_btn
        btn.setEnabled(usable)
        btn.blockSignals(True)
        btn.setChecked(state.active)
        btn.blockSignals(False)
        if not state.supported:
            tip = "当前系统没有可用的颜色滤镜设置"
        elif not state.hotkey_enabled:
            tip = "系统颜色滤镜快捷键未开启：请先在 Windows 设置 → 辅助功能 → 颜色滤镜 中开启快捷键"
        elif state.active:
            tip = f"系统颜色滤镜：已开启（{state.filter_label}）· 点击关闭（快捷键 Win+Ctrl+C）"
        else:
            tip = f"系统颜色滤镜：已关闭 · 点击开启（当前类型：{state.filter_label}，快捷键 Win+Ctrl+C）"
        btn.setToolTip(tip)
        self.pill.set_filter_info(state.supported, state.active, state.filter_label, usable)

    def _on_filter_clicked(self, *args) -> None:
        ok, message, state = toggle_color_filter()
        self._set_color_filter_state_ui(state)
        self._set_footer(message, "success" if ok else "error")

    def _on_input_clicked(self, code: int) -> None:
        if self._pending_input is not None or self._pending_preset is not None or self._scene_busy:
            return
        label = self._input_label_for(code)
        if self._state is not None and code == self._state.input_code:
            self._set_footer(f"当前已经使用 {label}。", "info")
            return
        # 弹窗期间暂停自动收起，避免确认时浮条缩回
        self._collapse_timer.stop()
        self._menu_open = True
        try:
            dialog = ConfirmDialog(
                self,
                "切换显示器接口",
                f"确定把显示器切换到 {label} 吗？",
                "切换后画面会改由目标接口输出。如果该接口没有信号，屏幕可能黑屏，"
                "需要使用显示器背后的摇杆把 Input Source 切回当前接口。",
                f"切换到 {label}",
                "取消",
                danger=False,
                icon_name="input",
                accent=E_AMBER,
                width=430,
            )
            accepted = bool(dialog.exec())
        finally:
            self._menu_open = False
        if not accepted:
            return
        self._pending_input = code
        self._sync_input_chips()
        self._sync_pill_input()
        self._set_footer(f"正在切换到「{label}」…", "info")
        self.controller.set_input(code)

    def _auto_refresh(self) -> None:
        if not self._link_ok or self._closing or not self.isVisible():
            return
        if self.controller.has_pending or self._writes_inflight > 0 or self._connecting:
            return
        if self._interacting() or QApplication.activePopupWidget() is not None or self._menu_open:
            return
        if time.monotonic() - self._last_state_time < 1.2:
            return
        self.controller.refresh(full=False)

    # ------------------------------------------------------------------ 交互
    def _on_preview(self, code: int, value: int) -> None:
        if code == VCP_BRIGHTNESS:
            self.pill.preview_brightness(value)

    def _on_commit(self, code: int, value: int) -> None:
        self.controller.set_value(code, value)

    def _select_preset(self, preset_id: str) -> None:
        if self._pending_preset is not None or self._scene_busy or self._pending_input is not None:
            return
        if self._state is not None and preset_id == self._state.preset_id:
            return
        self._pending_preset = preset_id
        for pid, chip in self._preset_chips.items():
            chip.set_selected(pid == preset_id)
        self._set_footer(f"正在切换到「{EDGE_PRESET_LABELS.get(preset_id, preset_id)}」…", "info")
        self.controller.set_preset(preset_id)

    def _apply_scene(self, scene: Scene) -> None:
        if self._scene_busy or self._pending_input is not None:
            return
        self._scene_busy = True
        for chip in self._scene_chips.values():
            chip.setEnabled(False)
        self._set_footer(f"正在应用「{scene.name}」…", "info")
        self.controller.apply_scene(scene)

    def _set_footer(self, text: str, kind: str = "muted", persist: bool = False) -> None:
        colors = {
            "muted": E_MUTED,
            "info": "#9AC9F5",
            "success": "#8FE3BD",
            "warn": E_AMBER,
            "error": "#FF9294",
        }
        self._footer_token += 1
        token = self._footer_token
        self._footer.setText(text)
        self._footer.setStyleSheet(f"color: {colors.get(kind, E_MUTED)};")
        self._footer.setToolTip(text)
        if not persist:
            QTimer.singleShot(4200, lambda: self._expire_footer(token))

    def _expire_footer(self, token: int) -> None:
        if token != self._footer_token or self._closing:
            return
        if self._link_ok and not self._connecting:
            self._footer_token += 1
            self._footer.setText("读数来自显示器回读")
            self._footer.setStyleSheet(f"color: {E_MUTED};")
            self._footer.setToolTip("")

    # ------------------------------------------------------------------ 固定、吸附、托盘
    def _on_pin_toggled(self, checked: bool) -> None:
        self._set_pinned(checked)

    def _set_pinned(self, pinned: bool) -> None:
        pinned = bool(pinned)
        if pinned == self._pinned:
            return
        self._pinned = pinned
        if self._pin_btn.isChecked() != pinned:
            self._pin_btn.blockSignals(True)
            self._pin_btn.setChecked(pinned)
            self._pin_btn.blockSignals(False)
        self._pin_btn.setToolTip("已固定展开 · 点击取消" if pinned else "固定展开")
        self.store.data["edge_pinned"] = pinned
        self.store.save()
        if pinned:
            self._collapse_timer.stop()
            self._set_expanded(True, animate=True)

    def set_edge(self, edge: str, anchor: float | None = None) -> None:
        """切换到指定吸附边；默认居中。anchor 为沿边的中心锚点（0~1）。"""
        if edge not in {e for e, _ in EDGES}:
            return
        self._edge = edge
        self._anchor = 0.5 if anchor is None else max(0.0, min(1.0, float(anchor)))
        self.store.data["edge_side"] = edge
        self.store.data["edge_anchor"] = round(self._anchor, 5)
        self.store.save()
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self.setGeometry(self._target_geometry(self._expanded))
        self._layout_children()

    def _move_to_cursor_screen(self) -> None:
        screen = QGuiApplication.screenAt(QCursor.pos())
        if screen is None:
            return
        self._screen_name = screen.name()
        self.store.data["edge_screen"] = self._screen_name
        self.store.save()
        if self._anim is not None:
            self._anim.stop()
            self._anim = None
        self.setGeometry(self._target_geometry(self._expanded))
        self._layout_children()

    def _reconnect(self) -> None:
        self._retry_btn.hide()
        self._footer_token += 1
        self._footer.setText("正在重新连接显示器…")
        self._footer.setStyleSheet(f"color: {E_MUTED};")
        self.controller.connect_monitor()

    def _on_menu_button(self) -> None:
        pos = self._menu_btn.mapToGlobal(QPoint(self._menu_btn.width() - 188, self._menu_btn.height() + 6))
        self._open_menu(pos)

    def _populate_menu(self, menu: QMenu, include_visibility: bool = False) -> None:
        menu.clear()
        if include_visibility:
            action = menu.addAction("隐藏浮条" if self.isVisible() else "显示浮条")
            action.triggered.connect(self.toggle_visible)
            menu.addSeparator()
        pin = menu.addAction("固定展开")
        pin.setCheckable(True)
        pin.setChecked(self._pinned)
        pin.triggered.connect(self._set_pinned)
        filter_state = read_color_filter_state()
        if filter_state.supported and filter_state.hotkey_enabled:
            filter_label = "关闭系统颜色滤镜" if filter_state.active else "开启系统颜色滤镜"
        elif filter_state.supported:
            filter_label = "系统颜色滤镜（需先在 Windows 设置开启快捷键）"
        else:
            filter_label = "系统颜色滤镜不可用"
        filter_act = menu.addAction(filter_label)
        filter_act.setEnabled(filter_state.supported and filter_state.hotkey_enabled)
        filter_act.triggered.connect(self._on_filter_clicked)
        sub = menu.addMenu("吸附到屏幕边缘")
        for edge, label in EDGES:
            act = sub.addAction(label)
            act.setCheckable(True)
            act.setChecked(self._edge == edge)
            act.triggered.connect(lambda checked=False, e=edge: self.set_edge(e))
        center = menu.addAction("回到边缘中间")
        center.triggered.connect(lambda: self.set_edge(self._edge))
        move = menu.addAction("移到鼠标所在屏幕")
        move.triggered.connect(self._move_to_cursor_screen)
        retry = menu.addAction("重新连接显示器")
        retry.triggered.connect(self._reconnect)
        menu.addSeparator()
        quit_act = menu.addAction("退出 P2425D 浮条")
        quit_act.triggered.connect(self.quit_app)

    def _open_menu(self, global_pos: QPoint) -> None:
        self._menu_open = True
        self._collapse_timer.stop()
        self._expand_timer.stop()
        self._refresh_color_filter_ui()
        try:
            menu = QMenu(self)
            self._populate_menu(menu, include_visibility=False)
            menu.exec(global_pos)
        finally:
            self._menu_open = False

    def _build_tray(self) -> None:
        if self._no_tray or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(icons.app_icon(), self)
        tray.setToolTip("P2425D 桌面浮条")
        menu = QMenu(self)
        menu.aboutToShow.connect(self._refresh_color_filter_ui)
        menu.aboutToShow.connect(lambda: self._populate_menu(menu, include_visibility=True))
        self._tray_menu = menu
        self._tray = tray
        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.toggle_visible()

    def toggle_visible(self) -> None:
        if self.isVisible():
            self._collapse_timer.stop()
            self.hide()
            return
        self.show()
        self.raise_()
        if self._pinned:
            self._set_expanded(True, animate=False)
        else:
            self._set_expanded(False, animate=False)

    def quit_app(self) -> None:
        self._closing = True
        self._allow_close = True
        self._hover_timer.stop()
        self._expand_timer.stop()
        self._collapse_timer.stop()
        self._auto_timer.stop()
        if self._tray is not None:
            self._tray.hide()
        self.controller.shutdown()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    # ------------------------------------------------------------------ 事件
    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._closing:
            self._hover_timer.start()

    def hideEvent(self, event) -> None:
        self._collapse_timer.stop()
        self._expand_timer.stop()
        self._hover_timer.stop()
        super().hideEvent(event)

    def closeEvent(self, event) -> None:
        if self._tray is not None and not self._allow_close and not self._closing:
            event.ignore()
            self._collapse_timer.stop()
            self.hide()
            return
        self._closing = True
        self._hover_timer.stop()
        self._expand_timer.stop()
        self._collapse_timer.stop()
        self._auto_timer.stop()
        if self._tray is not None:
            self._tray.hide()
        self.controller.shutdown()
        event.accept()


def _scene_color(scene: Scene) -> str:
    return {
        "amber": E_AMBER,
        "green": E_GREEN,
        "violet": "#B48BFF",
        "blue": "#7AD7FF",
    }.get(scene.accent, E_BLUE)
