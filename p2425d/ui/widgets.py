"""自绘控件集合：导航、滑块、显示器预览、预设卡片、状态胶囊、Toast 等。"""
from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..capabilities import FeatureRange, PresetItem, describe_range
from . import icons, theme
from .theme import C, accent_color, font, letter_spaced, mono_font, num_font

# --------------------------------------------------------------------------- 小工具


def qss_rgba(hex_color: str, alpha: int) -> str:
    """QSS 用的 rgba()（Qt 使用百分比表示 alpha）。"""
    color = QColor(hex_color)
    pct = max(0, min(100, round(alpha * 100 / 255)))
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {pct}%)"


def hbox(spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout


def vbox(spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout


def make_label(
    text: str = "",
    *,
    object_name: str | None = None,
    size: int | None = None,
    weight: QFont.Weight | None = None,
    color: str | None = None,
    family: str | None = None,
    wrap: bool = False,
    align: Qt.AlignmentFlag | None = None,
) -> QLabel:
    lbl = QLabel(text)
    if object_name:
        lbl.setObjectName(object_name)
    if size or weight or family:
        lbl.setFont(font(size or 13, weight or QFont.Weight.Normal, family or theme.FONT_UI))
    if color:
        lbl.setStyleSheet(f"color: {color};")
    if wrap:
        lbl.setWordWrap(True)
    if align is not None:
        lbl.setAlignment(align)
    # 不要设置 WA_TranslucentBackground：它会让 QLabel 的 QSS 背景（chip 胶囊）失效。
    return lbl


def icon_tile(icon_name: str, accent: str, size: int = 38, icon_size: int = 20, radius: int = 11) -> QLabel:
    tile = QLabel()
    tile.setFixedSize(size, size)
    tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tile.setPixmap(icons.svg_pixmap(icon_name, accent, icon_size, 2.0))
    tile.setStyleSheet(
        f"background-color: {qss_rgba(accent, 30)};"
        f"border: 1px solid {qss_rgba(accent, 86)};"
        f"border-radius: {radius}px;"
    )
    return tile


def make_button(
    text: str,
    style: str = "secondary",
    icon_name: str | None = None,
    icon_color: str = "#D6E4F2",
    *,
    height: int | None = 36,
) -> QPushButton:
    btn = QPushButton(text)
    btn.setObjectName(style)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        btn.setIcon(icons.svg_icon(icon_name, icon_color, 16))
        btn.setIconSize(QSize(16, 16))
    if height:
        btn.setMinimumHeight(height)
    return btn


def make_icon_button(icon_name: str, tooltip: str = "", color: str = "#A9BDD2", size: int = 40) -> QPushButton:
    btn = QPushButton()
    btn.setObjectName("iconButton")
    btn.setFixedSize(size, size)
    btn.setIcon(icons.svg_icon(icon_name, color, 18))
    btn.setIconSize(QSize(18, 18))
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


def notice_box(
    text: str,
    icon_name: str = "info",
    accent: str = C.ACCENT,
    title: str = "",
    *,
    wrap: bool = True,
) -> QFrame:
    """带图标的小提示条，用于说明硬件限制、注意事项。"""
    box = QFrame()
    box.setObjectName("inset")
    layout = QHBoxLayout(box)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(11)
    icon = QLabel()
    icon.setFixedSize(20, 20)
    icon.setPixmap(icons.svg_pixmap(icon_name, accent, 18, 2.0))
    icon.setAlignment(Qt.AlignmentFlag.AlignTop)
    layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
    texts = QVBoxLayout()
    texts.setContentsMargins(0, 0, 0, 0)
    texts.setSpacing(2)
    if title:
        texts.addWidget(make_label(title, size=12, weight=QFont.Weight.DemiBold, color="#DCE8F4"))
    body = make_label(text, size=12, color="#8FA3B8", wrap=wrap)
    body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    body.setStyleSheet("color: #8FA3B8; line-height: 140%;")
    texts.addWidget(body)
    layout.addLayout(texts, 1)
    return box


def repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


# --------------------------------------------------------------------------- 基础容器


class Card(QFrame):
    def __init__(
        self,
        margins: tuple[int, int, int, int] = (22, 20, 22, 20),
        spacing: int = 14,
        object_name: str = "card",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)


class HLine(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("topLine")
        self.setFixedHeight(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


class VLine(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("vLine")
        self.setFixedWidth(1)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)


# --------------------------------------------------------------------------- 导航


class NavButton(QWidget):
    clicked = Signal(str)

    def __init__(self, key: str, text: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self.text = text
        self.icon_name = icon_name
        self._active = False
        self._hover = False
        self._pressed = False
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setToolTip(text)

    def set_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        was = self._pressed
        self._pressed = False
        self.update()
        if was and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.key)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.key)
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 12, 12)

        if self._active:
            grad = QLinearGradient(r.topLeft(), r.bottomRight())
            grad.setColorAt(0.0, QColor("#1A2F44"))
            grad.setColorAt(1.0, QColor("#132334"))
            p.fillPath(path, grad)
            p.setPen(QPen(QColor("#2B4D6C"), 1.0))
            p.drawPath(path)
            # 左侧高亮条
            bar = QRectF(0.5, (r.height() - 18) / 2, 3.2, 18)
            bar_path = QPainterPath()
            bar_path.addRoundedRect(bar, 2, 2)
            p.fillPath(bar_path, QColor(C.ACCENT))
            icon_color = "#8FCBFF"
            text_color = "#F4FAFF"
            weight = QFont.Weight.DemiBold
        elif self._hover:
            bg = QColor("#16212C") if not self._pressed else QColor("#101922")
            p.fillPath(path, bg)
            p.setPen(QPen(QColor("#223445"), 1.0))
            p.drawPath(path)
            icon_color = "#B3C8DD"
            text_color = "#DCE8F4"
            weight = QFont.Weight.Medium
        else:
            icon_color = "#7E94AA"
            text_color = "#AABCCE"
            weight = QFont.Weight.Medium

        icon_pm = icons.svg_pixmap(self.icon_name, icon_color, 19, 2.0)
        p.drawPixmap(QPointF(17, (self.height() - 19) / 2), icon_pm)
        p.setFont(font(13, weight))
        p.setPen(QColor(text_color))
        p.drawText(QRectF(47, 0, self.width() - 55, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text)

        if self.hasFocus():
            focus = QPainterPath()
            focus.addRoundedRect(r.adjusted(2.5, 2.5, -2.5, -2.5), 10, 10)
            p.setPen(QPen(QColor(77, 163, 255, 150), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(focus)
        p.end()


# --------------------------------------------------------------------------- 状态胶囊


class StatusPill(QFrame):
    STATE_COLORS = {
        "ok": C.GREEN,
        "busy": C.ACCENT,
        "warn": C.AMBER,
        "error": C.RED,
        "idle": "#8A9CB0",
    }

    def __init__(self, text: str = "正在连接", state: str = "busy", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._state = state
        self.setFixedHeight(32)
        self._resize_to_text()

    def set_state(self, state: str, text: str) -> None:
        self._state = state
        self._text = text
        self._resize_to_text()
        self.update()

    def _resize_to_text(self) -> None:
        fm = QFontMetrics(font(12, QFont.Weight.DemiBold))
        width = 28 + fm.horizontalAdvance(self._text) + 14
        self.setFixedWidth(max(92, width))

    def paintEvent(self, event) -> None:
        color = QColor(self.STATE_COLORS.get(self._state, C.ACCENT))
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 16, 16)
        bg = QColor(color)
        bg.setAlpha(22)
        p.fillPath(path, bg)
        border = QColor(color)
        border.setAlpha(90)
        p.setPen(QPen(border, 1.0))
        p.drawPath(path)

        # 状态圆点 + 光晕
        cx, cy = 15.5, self.height() / 2
        glow = QColor(color)
        glow.setAlpha(46)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), 7.0, 7.0)
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy), 3.6, 3.6)

        text_color = QColor(color).lighter(135)
        p.setPen(text_color)
        p.setFont(font(12, QFont.Weight.DemiBold))
        p.drawText(QRectF(27, 0, self.width() - 34, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
        p.end()


# --------------------------------------------------------------------------- 滑块


class _JumpSlider(QSlider):
    """点击轨道任意位置直接跳到该值，拖动时实时预览，松开才提交。"""

    def __init__(self, orientation: Qt.Orientation, parent: QWidget | None = None) -> None:
        super().__init__(orientation, parent)
        self._dragging = False
        self.setFixedHeight(24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _value_from_x(self, x: float) -> int:
        margin = 10.0
        usable = max(1.0, self.width() - 2 * margin)
        ratio = max(0.0, min(1.0, (x - margin) / usable))
        step = max(1, self.singleStep())
        raw = self.minimum() + ratio * (self.maximum() - self.minimum())
        steps = math.floor((raw - self.minimum()) / step + 0.5)
        val = self.minimum() + steps * step
        if val > self.maximum():
            val = self.minimum() + ((self.maximum() - self.minimum()) // step) * step
        return int(max(self.minimum(), min(self.maximum(), val)))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._dragging = True
            self.sliderPressed.emit()
            self.setValue(self._value_from_x(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            self.setValue(self._value_from_x(event.position().x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self.setValue(self._value_from_x(event.position().x()))
            self._dragging = False
            self.sliderReleased.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event) -> None:
        # 一次滚轮只走一个步进，避免锐度一次从 50 跳到 100。
        delta = event.angleDelta().y()
        if delta == 0:
            event.ignore()
            return
        if self.isEnabled():
            step = max(1, self.singleStep())
            direction = 1 if delta > 0 else -1
            self.setValue(max(self.minimum(), min(self.maximum(), self.value() + direction * step)))
            event.accept()
        else:
            event.ignore()


class ValueSlider(QWidget):
    """图标 + 标题 + 大数字 + 滑块的组合控件。"""

    committed = Signal(int, int)  # code, value（拖动结束 / 滚轮停顿后）
    previewed = Signal(int, int)  # code, value（拖动过程中实时）
    interactionChanged = Signal(bool)

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon_name: str,
        code: int,
        accent: str = C.ACCENT,
        minimum: int = 0,
        maximum: int = 100,
        step: int = 1,
        suffix: str = "%",
        initial: int = 50,
        compact: bool = False,
        number_size: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.code = code
        self.accent = accent
        self.suffix = suffix
        self._compact = compact
        self._number_size = number_size or (26 if compact else 32)
        self._value = initial
        self._dragging = False
        self._guard = False
        self._enabled = True

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(480)
        self._timer.timeout.connect(self._on_debounce)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6 if compact else 8)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(11)
        tile_size = 34 if compact else 40
        self._tile = icon_tile(icon_name, accent, tile_size, 18 if compact else 20, 10 if compact else 11)
        top.addWidget(self._tile, 0, Qt.AlignmentFlag.AlignVCenter)

        titles = QVBoxLayout()
        titles.setContentsMargins(0, 0, 0, 0)
        titles.setSpacing(2)
        self._title_label = make_label(title, size=13 if compact else 14, weight=QFont.Weight.DemiBold, color="#ECF3FA")
        self._title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._title_label.setMinimumWidth(0)
        titles.addWidget(self._title_label)
        self._subtitle_label = make_label(subtitle, size=11, color="#7E93A9")
        # 标题/副标题不参与最小宽度计算，避免把整页撑得比视口更宽；实际宽度由布局分配。
        self._subtitle_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._subtitle_label.setMinimumWidth(0)
        if subtitle:
            titles.addWidget(self._subtitle_label)
        else:
            self._subtitle_label.hide()
        top.addLayout(titles, 1)

        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.setSpacing(3)
        self._value_label = QLabel(str(initial))
        self._value_label.setFont(num_font(self._number_size, QFont.Weight.DemiBold))
        self._value_label.setStyleSheet("color: #F7FBFF;")
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        self._value_label.setMinimumWidth(46 if compact else int(self._number_size * 1.25))
        value_row.addWidget(self._value_label, 0, Qt.AlignmentFlag.AlignBottom)
        self._suffix_label = QLabel(suffix)
        self._suffix_label.setFont(font(12, QFont.Weight.DemiBold))
        self._suffix_label.setStyleSheet("color: #8298AE;")
        self._suffix_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        if suffix:
            value_row.addWidget(self._suffix_label, 0, Qt.AlignmentFlag.AlignBottom)
        top.addLayout(value_row)
        root.addLayout(top)

        self.slider = _JumpSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setSingleStep(step)
        self.slider.setPageStep(max(step, ((maximum - minimum) // 10 // step) * step or step))
        self.slider.setValue(initial)
        self.slider.valueChanged.connect(self._on_value_changed)
        self.slider.sliderPressed.connect(self._on_pressed)
        self.slider.sliderReleased.connect(self._on_released)
        root.addWidget(self.slider)

        range_row = QHBoxLayout()
        range_row.setContentsMargins(2, 0, 2, 0)
        range_row.setSpacing(6)
        self._min_label = make_label(str(minimum), size=11, color="#5F7389")
        self._max_label = make_label(str(maximum), size=11, color="#5F7389")
        self._range_hint = make_label(describe_range(FeatureRange(minimum, maximum, step)), size=11, color="#647B92")
        self._range_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        range_row.addWidget(self._min_label)
        range_row.addStretch(1)
        range_row.addWidget(self._range_hint)
        range_row.addStretch(1)
        range_row.addWidget(self._max_label)
        root.addLayout(range_row)

        self._apply_style()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    # ---- 外观
    def _apply_style(self) -> None:
        accent = self.accent
        dim = QColor(accent)
        dim.setAlpha(150)
        # 用不带 alpha 的混色做渐变起点
        bg = QColor("#0A0F15")
        dim_mix = QColor(
            int(dim.red() * 0.55 + bg.red() * 0.45),
            int(dim.green() * 0.55 + bg.green() * 0.45),
            int(dim.blue() * 0.55 + bg.blue() * 0.45),
        ).name()
        self._tile.setStyleSheet(
            f"background-color: {qss_rgba(accent, 30)};"
            f"border: 1px solid {qss_rgba(accent, 86)};"
            f"border-radius: {10 if self._compact else 11}px;"
        )
        self.slider.setStyleSheet(
            f"""
            QSlider::groove:horizontal {{
                height: 6px;
                background: #1A2938;
                border-radius: 3px;
            }}
            QSlider::sub-page:horizontal {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {dim_mix}, stop:1 {accent});
                border-radius: 3px;
            }}
            QSlider::add-page:horizontal {{
                background: #1A2938;
                border-radius: 3px;
            }}
            QSlider::handle:horizontal {{
                width: 16px;
                height: 16px;
                margin: -7px 0px;
                border-radius: 10px;
                background: #F5F9FD;
                border: 2px solid {accent};
            }}
            QSlider::handle:horizontal:hover {{
                background: #FFFFFF;
                border: 2px solid #FFFFFF;
            }}
            QSlider::handle:horizontal:focus {{
                border: 2px solid {accent};
            }}
            """
        )

    # ---- 公共接口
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

    def configure(self, minimum: int, maximum: int, step: int = 1) -> None:
        self._timer.stop()
        self.slider.blockSignals(True)
        self.slider.setRange(minimum, maximum)
        self.slider.setSingleStep(step)
        self.slider.setPageStep(max(step, ((maximum - minimum) // 10 // step) * step or step))
        self.slider.setValue(max(minimum, min(maximum, self._value)))
        self.slider.blockSignals(False)
        self._min_label.setText(str(minimum))
        self._max_label.setText(str(maximum))
        self._range_hint.setText(describe_range(FeatureRange(minimum, maximum, step)))
        self._apply_style()

    # ---- 内部事件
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


# --------------------------------------------------------------------------- 预设视觉

PRESET_SUBTITLES = {
    "standard": "Standard · 6500K",
    "movie": "Movie",
    "game": "Game",
    "warm": "Warm · 5700K",
    "cool": "Cool · 9300K",
    "custom": "Custom Color",
}

PRESET_DESCRIPTIONS = {
    "standard": "均衡的日常色彩，适合办公与网页浏览。",
    "movie": "更深的暗部与更饱满的色调，适合观影。",
    "game": "强化暗部细节与色彩冲击，适合游戏。",
    "warm": "温暖的低色温画面，降低蓝光、舒缓眼睛。",
    "cool": "更高的色温，画面更清冷通透。",
    "custom": "手动调整 R / G / B 三通道增益。",
    "srgb": "标准 sRGB 色域，适合色彩敏感的工作。",
}

PRESET_ACCENTS = {
    "standard": "#4DA3FF",
    "movie": "#FFA45C",
    "game": "#E36BFF",
    "warm": "#FFB55C",
    "cool": "#7AD7FF",
    "custom": "#B48BFF",
    "srgb": "#4DA3FF",
}

# 显示器预览壁纸主题：(左上, 右下, 光斑1, 光斑2)
PREVIEW_THEMES = {
    "standard": ("#0B2440", "#1A5C8C", "#4DA3FF", "#35D0BA"),
    "movie": ("#191532", "#3D2A5E", "#FFA45C", "#B48BFF"),
    "game": ("#22113A", "#471B63", "#FF4FD8", "#6FE7FF"),
    "warm": ("#382214", "#7A4A24", "#FFB55C", "#FFD792"),
    "cool": ("#0C2839", "#1D5E7C", "#7AD7FF", "#C5EDFF"),
    "custom": ("#19212E", "#354154", "#FF6B6E", "#4DA3FF"),
    "srgb": ("#0B2440", "#1A5C8C", "#4DA3FF", "#35D0BA"),
}


def preset_accent(preset_id: str | None) -> str:
    return PRESET_ACCENTS.get(preset_id or "standard", C.ACCENT)


def _draw_swatch(p: QPainter, rect: QRectF, preset_id: str) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addEllipse(rect)
    p.setClipPath(path)
    if preset_id == "custom":
        grad = QConicalGradient(rect.center(), 90)
        for pos, col in (
            (0.0, "#FF6B6E"),
            (0.17, "#FFB55C"),
            (0.34, "#8EE06B"),
            (0.5, "#35D0BA"),
            (0.66, "#4DA3FF"),
            (0.83, "#B48BFF"),
            (1.0, "#FF6B6E"),
        ):
            grad.setColorAt(pos, QColor(col))
        p.fillRect(rect, grad)
        inner = QRadialGradient(rect.center(), rect.width() * 0.5)
        inner.setColorAt(0.0, QColor(255, 255, 255, 70))
        inner.setColorAt(0.55, QColor(255, 255, 255, 0))
        inner.setColorAt(1.0, QColor(0, 0, 0, 80))
        p.fillRect(rect, inner)
    else:
        stops = {
            "standard": ("#6FC3FF", "#2C6EC0", "#1B3B66"),
            "movie": ("#FFD08A", "#E07B4C", "#3C2555"),
            "game": ("#FF7BE6", "#8A4DFF", "#1D2F6B"),
            "warm": ("#FFE0A6", "#FFA24F", "#8F4A21"),
            "cool": ("#E2F6FF", "#7AD1FF", "#1F6A9E"),
            "srgb": ("#8CD0FF", "#2F7BCB", "#1B3B66"),
        }.get(preset_id, ("#8CD0FF", "#2F7BCB", "#1B3B66"))
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0.0, QColor(stops[0]))
        grad.setColorAt(0.55, QColor(stops[1]))
        grad.setColorAt(1.0, QColor(stops[2]))
        p.fillRect(rect, grad)
        # 左上高光
        hl = QRadialGradient(QPointF(rect.left() + rect.width() * 0.30, rect.top() + rect.height() * 0.24), rect.width() * 0.55)
        hl.setColorAt(0.0, QColor(255, 255, 255, 125))
        hl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(rect, hl)
    p.restore()
    # 外圈细边
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 36), 1.0))
    p.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))


class PresetCard(QAbstractButton):
    def __init__(self, item: PresetItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.item = item
        self._selected = False
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedHeight(108)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(f"{item.label} · {PRESET_SUBTITLES.get(item.id, item.en)}")

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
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
        return QSize(270, 108)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        accent = preset_accent(self.item.id)
        accent_color_q = QColor(accent)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(r, 14, 14)

        if self._selected:
            grad = QLinearGradient(r.topLeft(), r.bottomRight())
            grad.setColorAt(0.0, QColor("#182B3D"))
            c2 = QColor(accent_color_q)
            c2.setAlpha(34)
            base = QColor("#0F1924")
            grad.setColorAt(1.0, base)
            p.fillPath(path, grad)
            # 顶部一层淡色
            tint = QColor(accent_color_q)
            tint.setAlpha(10)
            p.fillPath(path, tint)
            border = QColor(accent_color_q)
            border.setAlpha(190)
            p.setPen(QPen(border, 1.4))
            p.drawPath(path)
        else:
            grad = QLinearGradient(r.topLeft(), r.bottomRight())
            grad.setColorAt(0.0, QColor("#111C27"))
            grad.setColorAt(1.0, QColor("#0C141D"))
            p.fillPath(path, grad)
            p.setPen(QPen(QColor("#2C435A") if self._hover else QColor("#1D2D3E"), 1.0))
            p.drawPath(path)

        # 左上方色样
        swatch = QRectF(20, 18, 38, 38)
        _draw_swatch(p, swatch, self.item.id)

        # 标题与英文副标题
        text_x = 70
        p.setPen(QColor("#F5FAFF") if self._selected else QColor("#E3EDF7"))
        p.setFont(font(15, QFont.Weight.DemiBold))
        p.drawText(QRectF(text_x, 15, self.width() - text_x - 44, 22), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.item.label)
        p.setPen(QColor("#8FA6BC"))
        p.setFont(font(11, QFont.Weight.Medium))
        subtitle = PRESET_SUBTITLES.get(self.item.id, self.item.en)
        p.drawText(QRectF(text_x, 38, self.width() - text_x - 28, 18), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, subtitle)

        # 右上角选中标记
        if self._selected:
            circle = QPointF(self.width() - 25, 27)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent_color_q)
            p.drawEllipse(circle, 9.5, 9.5)
            check = icons.svg_pixmap("check", "#07121C", 12, 2.0)
            p.drawPixmap(QPointF(circle.x() - 6, circle.y() - 6), check)
        elif self._hover:
            p.setPen(QPen(QColor(255, 255, 255, 60), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(self.width() - 25, 27), 8.5, 8.5)

        # 描述
        desc = PRESET_DESCRIPTIONS.get(self.item.id, "Dell 色彩预设。")
        p.setPen(QColor("#8B9FB5"))
        p.setFont(font(11))
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap
        p.drawText(QRectF(20, 66, self.width() - 38, 36), flags, desc)

        if self.hasFocus():
            focus = QPainterPath()
            focus.addRoundedRect(r.adjusted(2.5, 2.5, -2.5, -2.5), 11, 11)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 110), 1.1))
            p.drawPath(focus)
        p.end()


# --------------------------------------------------------------------------- 显示器预览


class MonitorPreview(QWidget):
    """根据亮度与色彩预设实时变化的 P2425D 矢量插画。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._brightness = 60
        self._preset_id = "standard"
        self._input_label = "HDMI"
        self.setMinimumSize(280, 236)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_state(
        self,
        *,
        brightness: int | None = None,
        preset_id: str | None = None,
        input_label: str | None = None,
    ) -> None:
        changed = False
        if brightness is not None and brightness != self._brightness:
            self._brightness = max(0, min(100, brightness))
            changed = True
        if preset_id is not None and preset_id != self._preset_id:
            self._preset_id = preset_id
            changed = True
        if input_label is not None and input_label != self._input_label:
            self._input_label = input_label
            changed = True
        if changed:
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(440, 310)

    def minimumSizeHint(self) -> QSize:
        return QSize(280, 236)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        bright = max(0.0, min(1.0, self._brightness / 100.0))
        theme_colors = PREVIEW_THEMES.get(self._preset_id, PREVIEW_THEMES["standard"])
        top_col, bottom_col, glow_a, glow_b = theme_colors
        accent = QColor(preset_accent(self._preset_id))

        # ---- 环境光晕（随亮度变化）
        glow = QColor(glow_a)
        glow.setAlpha(int(20 + 36 * bright))
        ambient = QRadialGradient(QPointF(w / 2, h * 0.40), w * 0.48)
        ambient.setColorAt(0.0, glow)
        ambient.setColorAt(1.0, QColor(glow_a).darker(100))
        ambient.setColorAt(1.0, QColor(0, 0, 0, 0))
        # 末尾的透明色保证光晕完全淡出到背景
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ambient)
        p.drawEllipse(QRectF(w * 0.12, h * 0.04, w * 0.76, h * 0.74))

        # ---- 尺寸计算（16:9 屏幕）
        avail_w, avail_h = w - 24, h - 16
        bezel, chin, gap, neck_h, base_h = 9.0, 19.0, 6.0, 24.0, 8.0
        screen_w = min(avail_w * 0.88, 470.0, (avail_h - 22 - (bezel + chin + gap + neck_h + base_h - 0)) * 16 / 9)
        screen_w = max(180.0, screen_w)
        screen_h = screen_w * 9.0 / 16.0
        body_w = screen_w + 2 * bezel
        body_h = screen_h + bezel + chin
        total_h = body_h + gap + neck_h + base_h
        x0 = (w - body_w) / 2
        y0 = max(4.0, (h - total_h) / 2 - 2.0)
        body_rect = QRectF(x0, y0, body_w, body_h)
        screen_rect = QRectF(x0 + bezel, y0 + bezel, screen_w, screen_h)

        # ---- 底座阴影
        base_w = body_w * 0.44
        base_x = w / 2 - base_w / 2
        base_y = y0 + body_h + gap + neck_h
        p.setPen(Qt.PenStyle.NoPen)
        shadow = QRadialGradient(QPointF(w / 2, base_y + base_h + 3), base_w * 0.62)
        shadow.setColorAt(0.0, QColor(0, 0, 0, 120))
        shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setBrush(shadow)
        p.drawEllipse(QRectF(w / 2 - base_w * 0.7, base_y - 2, base_w * 1.4, base_h + 14))

        # ---- 支架（颈）
        neck_w = max(34.0, body_w * 0.105)
        neck_rect = QRectF(w / 2 - neck_w / 2, y0 + body_h - 1, neck_w, gap + neck_h + 3)
        neck_grad = QLinearGradient(neck_rect.topLeft(), neck_rect.topRight())
        neck_grad.setColorAt(0.0, QColor("#17232F"))
        neck_grad.setColorAt(0.45, QColor("#2B3E51"))
        neck_grad.setColorAt(1.0, QColor("#131D28"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(neck_grad)
        p.drawRoundedRect(neck_rect, 4, 4)

        # ---- 底座
        base_rect = QRectF(base_x, base_y, base_w, base_h)
        base_grad = QLinearGradient(base_rect.topLeft(), base_rect.bottomLeft())
        base_grad.setColorAt(0.0, QColor("#33485D"))
        base_grad.setColorAt(0.45, QColor("#233343"))
        base_grad.setColorAt(1.0, QColor("#131D28"))
        p.setBrush(base_grad)
        p.setPen(QPen(QColor(255, 255, 255, 20), 0.8))
        p.drawRoundedRect(base_rect, 4.2, 4.2)

        # ---- 机身
        body_grad = QLinearGradient(body_rect.topLeft(), body_rect.bottomLeft())
        body_grad.setColorAt(0.0, QColor("#131B24"))
        body_grad.setColorAt(0.08, QColor("#080C11"))
        body_grad.setColorAt(1.0, QColor("#070B10"))
        body_path = QPainterPath()
        body_path.addRoundedRect(body_rect, 11, 11)
        p.setBrush(body_grad)
        p.setPen(QPen(QColor("#2E4255"), 1.2))
        p.drawPath(body_path)
        # 顶部细高光
        p.setPen(QPen(QColor(255, 255, 255, 28), 0.9))
        p.drawLine(QPointF(body_rect.left() + 12, body_rect.top() + 1.0), QPointF(body_rect.right() - 12, body_rect.top() + 1.0))

        # ---- 屏幕内容
        screen_path = QPainterPath()
        screen_path.addRoundedRect(screen_rect, 3.5, 3.5)
        p.save()
        p.setClipPath(screen_path)

        bg_grad = QLinearGradient(screen_rect.topLeft(), screen_rect.bottomRight())
        bg_grad.setColorAt(0.0, QColor(top_col))
        bg_grad.setColorAt(1.0, QColor(bottom_col))
        p.fillRect(screen_rect, bg_grad)

        # 光斑 1（右上）
        ga = QColor(glow_a)
        ga.setAlpha(int(135 + 50 * bright))
        g1 = QRadialGradient(
            QPointF(screen_rect.left() + screen_w * 0.74, screen_rect.top() + screen_h * 0.28),
            screen_w * 0.44,
        )
        g1.setColorAt(0.0, ga)
        g1.setColorAt(0.45, QColor(ga.red(), ga.green(), ga.blue(), 70))
        g1.setColorAt(1.0, QColor(ga.red(), ga.green(), ga.blue(), 0))
        p.fillRect(screen_rect, g1)

        # 光斑 2（左下）
        gb = QColor(glow_b)
        gb.setAlpha(int(110 + 40 * bright))
        g2 = QRadialGradient(
            QPointF(screen_rect.left() + screen_w * 0.18, screen_rect.top() + screen_h * 0.86),
            screen_w * 0.40,
        )
        g2.setColorAt(0.0, gb)
        g2.setColorAt(0.5, QColor(gb.red(), gb.green(), gb.blue(), 55))
        g2.setColorAt(1.0, QColor(gb.red(), gb.green(), gb.blue(), 0))
        p.fillRect(screen_rect, g2)

        # 抽象波纹线条
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1.0))
        for i in range(3):
            wave = QPainterPath()
            amp = screen_h * (0.075 - i * 0.012)
            cy = screen_rect.top() + screen_h * (0.57 + i * 0.12)
            wave.moveTo(screen_rect.left() - 4, cy)
            wave.cubicTo(
                screen_rect.left() + screen_w * 0.26, cy - amp * 2.0,
                screen_rect.left() + screen_w * 0.40, cy + amp * 2.0,
                screen_rect.left() + screen_w * 0.60, cy - amp * 0.2,
            )
            wave.cubicTo(
                screen_rect.left() + screen_w * 0.78, cy - amp * 1.8,
                screen_rect.left() + screen_w * 0.90, cy + amp * 0.8,
                screen_rect.right() + 4, cy - amp * 0.4,
            )
            p.drawPath(wave)

        # 桌面“窗口”小卡片，让预览更像真实桌面
        win_rect = QRectF(
            screen_rect.left() + screen_w * 0.085,
            screen_rect.top() + screen_h * 0.14,
            screen_w * 0.34,
            screen_h * 0.43,
        )
        win_path = QPainterPath()
        win_path.addRoundedRect(win_rect, 6, 6)
        p.fillPath(win_path, QColor(9, 16, 26, 96))
        p.setPen(QPen(QColor(255, 255, 255, 38), 0.9))
        p.drawPath(win_path)
        # 三个小圆点
        for j, dot_col in enumerate(("#FF6B6E", "#F4B65E", "#3ED598")):
            p.setPen(Qt.PenStyle.NoPen)
            dc = QColor(dot_col)
            dc.setAlpha(210)
            p.setBrush(dc)
            p.drawEllipse(QPointF(win_rect.left() + 11 + j * 9, win_rect.top() + 11), 2.2, 2.2)
        # 文本线条
        p.setPen(Qt.PenStyle.NoPen)
        bar_color = QColor(255, 255, 255, 60)
        p.setBrush(bar_color)
        for j, frac in enumerate((0.62, 0.44, 0.74, 0.34)):
            bar = QRectF(
                win_rect.left() + 10,
                win_rect.top() + 25 + j * 10,
                (win_rect.width() - 20) * frac,
                3.2,
            )
            p.drawRoundedRect(bar, 1.6, 1.6)

        # 底部 dock 条
        dock_w = screen_w * 0.34
        dock_rect = QRectF(screen_rect.center().x() - dock_w / 2, screen_rect.bottom() - 19, dock_w, 13)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawRoundedRect(dock_rect, 6.5, 6.5)
        for j in range(5):
            dot = QColor(255, 255, 255, 85)
            p.setBrush(dot)
            p.drawEllipse(QPointF(dock_rect.left() + dock_w * (0.17 + j * 0.165), dock_rect.center().y()), 2.2, 2.2)

        # 亮度遮罩
        darkness = (1.0 - bright) * 0.66
        if darkness > 0.004:
            p.fillRect(screen_rect, QColor(2, 5, 9, int(darkness * 255)))

        # 玻璃反光
        refl = QLinearGradient(screen_rect.topLeft(), QPointF(screen_rect.left() + screen_w * 0.55, screen_rect.bottom()))
        refl.setColorAt(0.0, QColor(255, 255, 255, 30))
        refl.setColorAt(0.35, QColor(255, 255, 255, 6))
        refl.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(screen_rect, refl)
        p.restore()

        # 屏幕描边
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 120), 1.2))
        p.drawPath(screen_path)

        # 品牌字标（下巴）
        p.setPen(QColor("#64788C"))
        wordmark = font(8, QFont.Weight.DemiBold, "Segoe UI")
        wordmark.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.6)
        p.setFont(wordmark)
        chin_rect = QRectF(body_rect.left(), screen_rect.bottom(), body_rect.width(), chin)
        p.drawText(chin_rect, Qt.AlignmentFlag.AlignCenter, "DELL")
        # 电源指示灯
        p.setPen(Qt.PenStyle.NoPen)
        led = QColor(accent)
        led.setAlpha(210)
        p.setBrush(led)
        p.drawEllipse(QPointF(body_rect.right() - 16, chin_rect.center().y()), 1.5, 1.5)
        p.end()


# --------------------------------------------------------------------------- RGB 混合预览


class ColorMixPreview(QWidget):
    """三个加色光斑的叠加预览，实时反映 R/G/B 增益。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._r, self._g, self._b = 100, 100, 100
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_rgb(self, r: int | None, g: int | None, b: int | None) -> None:
        nr = 100 if r is None else max(0, min(100, r))
        ng = 100 if g is None else max(0, min(100, g))
        nb = 100 if b is None else max(0, min(100, b))
        if (nr, ng, nb) != (self._r, self._g, self._b):
            self._r, self._g, self._b = nr, ng, nb
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(300, 205)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = float(self.width()), float(self.height())
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        bg_path = QPainterPath()
        bg_path.addRoundedRect(outer, 14, 14)
        p.fillPath(bg_path, QColor("#070C12"))
        p.setPen(QPen(QColor("#1B2A3A"), 1.0))
        p.drawPath(bg_path)

        p.save()
        p.setClipPath(bg_path)
        # 极淡的点阵，增加质感
        p.setPen(Qt.PenStyle.NoPen)
        for gy in range(12, int(h), 18):
            for gx in range(12, int(w), 18):
                p.setBrush(QColor(255, 255, 255, 9))
                p.drawEllipse(QPointF(gx, gy), 0.9, 0.9)

        cx, cy = w / 2, (h - 22) / 2
        radius = min(w, h) * 0.30
        offsets = [(-radius * 0.52, -radius * 0.34), (radius * 0.52, -radius * 0.34), (0.0, radius * 0.52)]
        gains = [self._r, self._g, self._b]
        colors = [(255, 86, 96), (66, 214, 132), (74, 144, 255)]

        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for (ox, oy), gain, (cr, cg, cb) in zip(offsets, gains, colors):
            level = 0.12 + 0.88 * (gain / 100.0)
            grad = QRadialGradient(QPointF(cx + ox, cy + oy), radius)
            grad.setColorAt(0.0, QColor(cr, cg, cb, int(210 * level)))
            grad.setColorAt(0.35, QColor(cr, cg, cb, int(120 * level)))
            grad.setColorAt(1.0, QColor(cr, cg, cb, 0))
            p.setBrush(grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx + ox, cy + oy), radius, radius)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

        # 底部读数
        p.setFont(num_font(12, QFont.Weight.Medium))
        p.setPen(QColor("#9FB4C9"))
        text = f"R {self._r:>3}    G {self._g:>3}    B {self._b:>3}"
        p.drawText(QRectF(0, h - 32, w, 22), Qt.AlignmentFlag.AlignCenter, text)
        p.restore()
        p.end()


# --------------------------------------------------------------------------- 场景卡片


class SceneCard(QFrame):
    applyRequested = Signal(object)
    deleteRequested = Signal(object)

    def __init__(self, scene, info, parent: QWidget | None = None) -> None:
        from ..scenes import scene_summary

        super().__init__(parent)
        self.scene = scene
        self.setObjectName("sceneCard")
        self.setProperty("matched", False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(146)

        accent = accent_color(scene.accent)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(12)
        self._tile = icon_tile(scene.icon, accent, 42, 21, 12)
        top.addWidget(self._tile, 0, Qt.AlignmentFlag.AlignTop)

        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(8)
        title = make_label(scene.name, size=15, weight=QFont.Weight.DemiBold, color="#F0F6FC")
        title_row.addWidget(title)
        if not scene.builtin:
            badge = make_label("自定义", object_name="chip")
            badge.setFont(font(10, QFont.Weight.Medium))
            title_row.addWidget(badge)
        title_row.addStretch(1)
        self._matched_chip = make_label("当前匹配", object_name="chipAccent")
        self._matched_chip.setFont(font(10, QFont.Weight.DemiBold))
        self._matched_chip.hide()
        title_row.addWidget(self._matched_chip)
        texts.addLayout(title_row)
        desc = make_label(scene.description, size=12, color="#8296AC", wrap=True)
        desc.setStyleSheet("color: #8296AC; line-height: 135%;")
        desc.setMinimumHeight(34)
        texts.addWidget(desc)
        top.addLayout(texts, 1)
        root.addLayout(top)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(8)
        summary = make_label(scene_summary(scene, info), size=11, color="#7D93A9")
        summary.setToolTip(scene_summary(scene, info))
        bottom.addWidget(summary, 1)
        if not scene.builtin:
            delete_btn = QPushButton("删除")
            delete_btn.setObjectName("linkDanger")
            delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            delete_btn.setToolTip("删除这个自定义场景")
            delete_btn.clicked.connect(lambda: self.deleteRequested.emit(self.scene))
            bottom.addWidget(delete_btn)
        apply_btn = QPushButton("应用")
        apply_btn.setObjectName("apply")
        apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_btn.setIcon(icons.svg_icon("arrow-right", "#A9D6FF", 14))
        apply_btn.setIconSize(QSize(14, 14))
        apply_btn.setToolTip(f"应用「{scene.name}」的整组画面参数")
        apply_btn.clicked.connect(lambda: self.applyRequested.emit(self.scene))
        bottom.addWidget(apply_btn)
        root.addLayout(bottom)

    def set_matched(self, matched: bool) -> None:
        if bool(self.property("matched")) != bool(matched):
            self.setProperty("matched", bool(matched))
            self._matched_chip.setVisible(bool(matched))
            repolish(self)


# --------------------------------------------------------------------------- 下拉选择


class SelectBox(QPushButton):
    changed = Signal(int)

    def __init__(self, options: list[tuple[int, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.options = list(options)
        self._value: int | None = None
        self.setObjectName("selectBox")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(40)
        self.setMinimumWidth(176)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setIconSize(QSize(16, 16))
        self.setIcon(icons.svg_icon("chevron-down", "#8FA5BC", 16))
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

    def set_value(self, value: int | None) -> None:
        self._value = value
        label = next((lbl for v, lbl in self.options if v == value), "—")
        self.setText(label)
        fm = QFontMetrics(font(13, QFont.Weight.Medium))
        self.setFixedWidth(max(176, 40 + fm.horizontalAdvance(label) + 22))

    def value(self) -> int | None:
        return self._value

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self._open_menu()
            return
        super().mouseReleaseEvent(event)

    def _open_menu(self) -> None:
        menu = QMenu(self)
        menu.setMinimumWidth(self.width())
        for value, label in self.options:
            action = menu.addAction(label)
            if value == self._value:
                action.setIcon(icons.svg_icon("check", C.ACCENT, 15))
                action.setIconVisibleInMenu(True)
            action.triggered.connect(lambda checked=False, v=value: self._choose(v))
        menu.exec(self.mapToGlobal(QPoint(0, self.height() + 6)))

    def _choose(self, value: int) -> None:
        if value == self._value:
            return
        self.changed.emit(value)


# --------------------------------------------------------------------------- Toast


class Toast(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 11, 12, 11)
        layout.setSpacing(10)
        self._icon = QLabel()
        self._icon.setFixedSize(18, 18)
        layout.addWidget(self._icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self._label = QLabel("")
        self._label.setFont(font(13, QFont.Weight.Medium))
        self._label.setStyleSheet("color: #EDF5FC;")
        self._label.setWordWrap(False)
        layout.addWidget(self._label, 1)
        close_btn = QPushButton()
        close_btn.setObjectName("iconButton")
        close_btn.setFixedSize(24, 24)
        close_btn.setIcon(icons.svg_icon("x", "#8FA5BC", 12))
        close_btn.setIconSize(QSize(12, 12))
        close_btn.setStyleSheet("QPushButton { border: none; background: transparent; border-radius: 7px; } QPushButton:hover { background: rgba(255,255,255,10%); }")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(1.0)
        self.setGraphicsEffect(self._opacity)
        self._anim = None
        self.hide()

    def show_message(self, text: str, kind: str = "success", duration: int = 3400, parent: QWidget | None = None) -> None:
        colors = {"success": C.GREEN, "error": C.RED, "info": C.ACCENT, "warn": C.AMBER}
        icons_map = {"success": "check", "error": "alert", "info": "info", "warn": "alert"}
        color = colors.get(kind, C.ACCENT)
        self._icon.setPixmap(icons.svg_pixmap(icons_map.get(kind, "info"), color, 18, 2.0))
        self._label.setText(text)
        long = len(text) > 54
        self._label.setWordWrap(long)
        self._label.setMaximumWidth(470 if long else 800)
        self.setStyleSheet(
            f"QFrame#toast {{ background-color: #182531; border: 1px solid {qss_rgba(color, 110)}; border-radius: 13px; }}"
        )
        self.adjustSize()
        # 淡入
        self._opacity.setOpacity(0.0)
        self.show()
        self.raise_()
        from PySide6.QtCore import QPropertyAnimation

        self._anim = QPropertyAnimation(self._opacity, b"opacity", self)
        self._anim.setDuration(160)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.start()
        self._timer.start(duration)

    def reposition(self, parent_width: int, parent_height: int, left_margin: int = 0) -> None:
        self.adjustSize()
        x = int(left_margin + (parent_width - left_margin - self.width()) / 2)
        y = int(parent_height - self.height() - 26)
        self.move(max(0, x), max(0, y))


# --------------------------------------------------------------------------- 旋转指示器


class Spinner(QWidget):
    def __init__(self, parent: QWidget | None = None, size: int = 34, color: str = C.ACCENT, width: float = 3.0) -> None:
        super().__init__(parent)
        self._angle = 0.0
        self._color = QColor(color)
        self._width = width
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(size, size)

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def _tick(self) -> None:
        self._angle = (self._angle + 5.2) % 360.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        m = self._width + 1.0
        rect = QRectF(self.rect()).adjusted(m, m, -m, -m)
        p.setPen(QPen(QColor("#1D2D3F"), self._width))
        p.drawEllipse(rect)
        pen = QPen(self._color, self._width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, int(-self._angle * 16), int(-250 * 16))
        p.end()
