"""画面页：亮度、对比度、锐度，以及范围对照与调校建议。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ...capabilities import (
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_SHARPNESS,
    FeatureRange,
    describe_range,
)
from ..theme import C, font, num_font
from ..widgets import Card, HLine, ValueSlider, icon_tile, make_label
from .base import BasePage


class RangeBar(QWidget):
    """一行范围对照条：标题、当前值、进度条与范围说明。"""

    def __init__(self, title: str, accent: str, rng: FeatureRange, value: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        self.accent = accent
        self.rng = rng
        self.value = value
        self.setFixedHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, value: int) -> None:
        value = int(max(self.rng.minimum, min(self.rng.maximum, value)))
        if value != self.value:
            self.value = value
            self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        # 标题
        p.setFont(font(12, QFont.Weight.DemiBold))
        p.setPen(QColor("#DCE8F4"))
        p.drawText(QRectF(0, 0, w * 0.6, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.title)
        # 当前值
        p.setFont(num_font(15, QFont.Weight.DemiBold))
        p.setPen(QColor(self.accent).lighter(120))
        p.drawText(QRectF(w * 0.5, 0, w * 0.5, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{self.value}")

        # 轨道
        bar_y, bar_h = 25.0, 7.0
        bar_rect = QRectF(0, bar_y, w, bar_h)
        track = QPainterPath()
        track.addRoundedRect(bar_rect, bar_h / 2, bar_h / 2)
        p.fillPath(track, QColor("#192838"))

        span = max(1, self.rng.maximum - self.rng.minimum)
        ratio = max(0.0, min(1.0, (self.value - self.rng.minimum) / span))
        if ratio > 0.001:
            fill_rect = QRectF(0, bar_y, max(bar_h, w * ratio), bar_h)
            fill = QPainterPath()
            fill.addRoundedRect(fill_rect, bar_h / 2, bar_h / 2)
            grad = QLinearGradient(0, 0, w, 0)
            dim = QColor(self.accent)
            dim.setAlpha(165)
            grad.setColorAt(0.0, dim)
            grad.setColorAt(1.0, QColor(self.accent))
            p.fillPath(fill, grad)

        # 步进刻度（例如锐度 0,10,...,100）
        if self.rng.step > 1:
            count = (self.rng.maximum - self.rng.minimum) // self.rng.step
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(count + 1):
                x = w * i / max(1, count)
                passed = i / max(1, count) <= ratio + 1e-6
                p.setBrush(QColor(255, 255, 255, 190 if passed else 65))
                p.drawEllipse(QPointF(x, bar_y + bar_h + 5.5), 1.7, 1.7)

        # 端点值
        p.setFont(font(10))
        p.setPen(QColor("#62788E"))
        bottom_y = bar_y + bar_h + 9.0
        p.drawText(QRectF(0, bottom_y, w * 0.3, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(self.rng.minimum))
        p.drawText(QRectF(w * 0.7, bottom_y, w * 0.3, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, str(self.rng.maximum))
        p.setPen(QColor("#5F7389"))
        p.drawText(QRectF(w * 0.2, bottom_y, w * 0.6, 18), Qt.AlignmentFlag.AlignCenter, describe_range(self.rng))
        p.end()


class _TipRow(QWidget):
    def __init__(self, icon_name: str, accent: str, title: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(icon_tile(icon_name, accent, 34, 17, 10), 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(2)
        texts.addWidget(make_label(title, size=13, weight=QFont.Weight.DemiBold, color="#E2ECF6"))
        body = make_label(text, size=12, color="#8397AC", wrap=True)
        body.setStyleSheet("color: #8397AC; line-height: 140%;")
        texts.addWidget(body)
        layout.addLayout(texts, 1)


class PicturePage(BasePage):
    def __init__(self, controller, info, state, notify, parent=None) -> None:
        super().__init__(controller, info, state, notify, parent)
        self._sliders: dict[int, ValueSlider] = {}
        self._bars: dict[int, RangeBar] = {}
        self._build_ui()
        self.apply_state(state)

    def _build_ui(self) -> None:
        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 0, 0, 0)
        row1.setSpacing(16)

        self._add_feature_card(
            row1,
            VCP_BRIGHTNESS,
            title="亮度",
            subtitle="背光亮度 · VCP 0x10",
            icon_name="sun",
            accent=C.AMBER,
            note="亮度直接调节背光。建议随环境光在 30–75 之间选择，夜间可更低。",
        )
        self._add_feature_card(
            row1,
            VCP_CONTRAST,
            title="对比度",
            subtitle="明暗层次 · VCP 0x12",
            icon_name="contrast",
            accent=C.ACCENT,
            note="P2425D 在 DDC 下最低只接受 25，低于 25 的请求会被面板钳制到 25。",
        )
        self._add_feature_card(
            row1,
            VCP_SHARPNESS,
            title="锐度",
            subtitle="边缘清晰度 · VCP 0x87",
            icon_name="sharpness",
            accent=C.TEAL,
            note="锐度按 10 吸附：例如请求 55 会落到 60。默认 50 适合大多数内容。",
        )
        self.root.addLayout(row1, 5)

        row2 = QHBoxLayout()
        row2.setContentsMargins(0, 0, 0, 0)
        row2.setSpacing(16)

        # ---- 左：范围对照
        bars_card = Card(margins=(22, 18, 22, 18), spacing=12)
        bars_card.body.addStretch(1)
        bars_head = QVBoxLayout()
        bars_head.setContentsMargins(0, 0, 0, 0)
        bars_head.setSpacing(2)
        bars_head.addWidget(make_label("参数范围对照", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        bars_head.addWidget(make_label("滑块位置对应显示器的真实可写范围，数值来自回读", size=12, color="#7F93A8", wrap=True))
        bars_card.body.addLayout(bars_head)
        bars_card.body.addSpacing(4)
        for code, title, accent in (
            (VCP_BRIGHTNESS, "亮度", C.AMBER),
            (VCP_CONTRAST, "对比度", C.ACCENT),
            (VCP_SHARPNESS, "锐度", C.TEAL),
        ):
            if not self.info.has(code):
                continue
            rng = self.range_for(code)
            bar = RangeBar(title, accent, rng, getattr(self.state, self._attr(code)) or 0)
            self._bars[code] = bar
            bars_card.body.addWidget(bar)
        bars_card.body.addStretch(1)
        row2.addWidget(bars_card, 11)

        # ---- 右：调校建议
        tips_card = Card(margins=(22, 18, 22, 18), spacing=12)
        tips_card.body.addStretch(1)
        tips_head = QVBoxLayout()
        tips_head.setContentsMargins(0, 0, 0, 0)
        tips_head.setSpacing(2)
        tips_head.addWidget(make_label("调校建议", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        tips_head.addWidget(make_label("三条不费眼的原则，比追求“参数拉满”更有用", size=12, color="#7F93A8", wrap=True))
        tips_card.body.addLayout(tips_head)
        tips_card.body.addSpacing(2)
        tips = [
            ("sun", C.AMBER, "让亮度跟着环境光走", "白天 55–75、晚上 25–45 是舒适区间；屏幕不应比周围环境亮太多。"),
            ("contrast", C.ACCENT, "对比度别压得太低", "50–65 能保留明暗层次；把对比度拉到 25 会让暗部细节明显丢失。"),
            ("sharpness", C.TEAL, "锐度保持或略高于 50", "50 是默认值；文字发虚可试 60，过高会在图标和文字边缘出现白边。"),
        ]
        for icon_name, accent, title, text in tips:
            tips_card.body.addWidget(_TipRow(icon_name, accent, title, text))
        tips_card.body.addStretch(1)
        row2.addWidget(tips_card, 10)

        self.root.addLayout(row2, 6)

    @staticmethod
    def _attr(code: int) -> str:
        return {VCP_BRIGHTNESS: "brightness", VCP_CONTRAST: "contrast", VCP_SHARPNESS: "sharpness"}[code]

    def _add_feature_card(
        self,
        parent_layout: QHBoxLayout,
        code: int,
        *,
        title: str,
        subtitle: str,
        icon_name: str,
        accent: str,
        note: str,
    ) -> None:
        if not self.info.has(code):
            return
        rng = self.range_for(code)
        initial = getattr(self.state, self._attr(code))
        if initial is None:
            initial = rng.minimum
        card = Card(margins=(20, 18, 20, 16), spacing=10)
        slider = ValueSlider(
            title,
            subtitle,
            icon_name,
            code,
            accent=accent,
            minimum=rng.minimum,
            maximum=rng.maximum,
            step=rng.step,
            initial=initial,
            compact=True,
            number_size=42,
        )
        slider.committed.connect(self._on_commit)
        slider.previewed.connect(self._on_preview)
        self._sliders[code] = slider
        card.body.addStretch(1)
        card.body.addWidget(slider)
        card.body.addWidget(HLine())
        note_row = QHBoxLayout()
        note_row.setContentsMargins(0, 0, 0, 0)
        note_row.setSpacing(8)
        info_icon = QLabel()
        info_icon.setPixmap(icons_pixmap(accent))
        info_icon.setFixedSize(16, 16)
        note_row.addWidget(info_icon, 0, Qt.AlignmentFlag.AlignTop)
        note_label = make_label(note, size=11, color="#7A8FA5", wrap=True)
        note_label.setStyleSheet("color: #7A8FA5; line-height: 140%;")
        note_row.addWidget(note_label, 1)
        card.body.addLayout(note_row)
        card.body.addStretch(1)
        parent_layout.addWidget(card, 1)

    def _on_commit(self, code: int, value: int) -> None:
        self.controller.set_value(code, value)

    def _on_preview(self, code: int, value: int) -> None:
        bar = self._bars.get(code)
        if bar is not None:
            bar.set_value(value)

    def apply_state(self, state) -> None:
        super().apply_state(state)
        for code, slider in self._sliders.items():
            value = getattr(state, self._attr(code))
            slider.set_value(value if value is not None else slider.value)
            bar = self._bars.get(code)
            if bar is not None and not slider.is_dragging and value is not None:
                bar.set_value(value)

    def is_interacting(self) -> bool:
        return any(slider.is_dragging for slider in self._sliders.values())


def icons_pixmap(accent: str):
    from .. import icons

    return icons.svg_pixmap("info", accent, 15, 2.0)
