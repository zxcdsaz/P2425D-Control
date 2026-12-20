"""色彩页：合并的色彩预设 + RGB 三通道增益与混合预览。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ...capabilities import (
    VCP_BLUE_GAIN,
    VCP_GREEN_GAIN,
    VCP_RED_GAIN,
    feature_range,
)
from ..theme import C, accent_color, font, num_font
from ..widgets import (
    Card,
    ColorMixPreview,
    HLine,
    PresetCard,
    _JumpSlider,
    icon_tile,
    make_button,
    make_label,
)
from .base import BasePage

CHANNELS = (
    (VCP_RED_GAIN, "gain_red", "红色", "R", "#FF6B6E", "droplet"),
    (VCP_GREEN_GAIN, "gain_green", "绿色", "G", "#3ED598", "droplet"),
    (VCP_BLUE_GAIN, "gain_blue", "蓝色", "B", "#4DA3FF", "droplet"),
)


class ChannelControl(QWidget):
    """RGB 单通道控制：标题、数值、滑块、范围。"""

    committed = Signal(int, int)
    previewed = Signal(int, int)
    interactionChanged = Signal(bool)

    def __init__(
        self,
        code: int,
        label: str,
        letter: str,
        icon_name: str,
        accent: str,
        minimum: int,
        maximum: int,
        step: int,
        initial: int,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.code = code
        self.letter = letter
        self.accent = accent
        self._value = initial
        self._dragging = False
        self._guard = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(480)
        self._timer.timeout.connect(self._on_debounce)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(7)
        top.addWidget(icon_tile(icon_name, accent, 28, 15, 8))
        title = make_label(label, size=12, weight=QFont.Weight.DemiBold, color="#DCE8F4")
        top.addWidget(title)
        top.addStretch(1)
        self._value_label = QLabel(str(initial))
        self._value_label.setFont(num_font(23, QFont.Weight.DemiBold))
        self._value_label.setStyleSheet("color: #F6FAFE;")
        top.addWidget(self._value_label, 0, Qt.AlignmentFlag.AlignBottom)
        suffix = make_label("%", size=11, color="#7F94AA", weight=QFont.Weight.DemiBold)
        top.addWidget(suffix, 0, Qt.AlignmentFlag.AlignBottom)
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

        bottom = QHBoxLayout()
        bottom.setContentsMargins(2, 0, 2, 0)
        bottom.setSpacing(4)
        bottom.addWidget(make_label(str(minimum), size=10, color="#5F7389"))
        bottom.addStretch(1)
        bottom.addWidget(make_label(f"DDC 下限 {minimum}", size=10, color="#5F7389"))
        bottom.addStretch(1)
        bottom.addWidget(make_label(str(maximum), size=10, color="#5F7389"))
        root.addLayout(bottom)

        self._apply_style()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _apply_style(self) -> None:
        accent = self.accent
        bg = QColor("#0A0F15")
        a = QColor(accent)
        dim_mix = QColor(
            int(a.red() * 0.55 + bg.red() * 0.45),
            int(a.green() * 0.55 + bg.green() * 0.45),
            int(a.blue() * 0.55 + bg.blue() * 0.45),
        ).name()
        self.slider.setStyleSheet(
            f"""
            QSlider::groove:horizontal {{ height: 6px; background: #1A2938; border-radius: 3px; }}
            QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {dim_mix}, stop:1 {accent}); border-radius: 3px; }}
            QSlider::add-page:horizontal {{ background: #1A2938; border-radius: 3px; }}
            QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -7px 0px; border-radius: 10px; background: #F5F9FD; border: 2px solid {accent}; }}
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


class ColorPage(BasePage):
    def __init__(self, controller, info, state, notify, parent=None) -> None:
        super().__init__(controller, info, state, notify, parent)
        self._cards: dict[str, PresetCard] = {}
        self._channels: dict[int, ChannelControl] = {}
        self._pending_preset: str | None = None
        self._build_ui()
        self.apply_state(state)

    def _build_ui(self) -> None:
        # ---------------- 色彩预设
        presets_card = Card(margins=(22, 18, 22, 18), spacing=12)
        p_head = QHBoxLayout()
        p_head.setContentsMargins(0, 0, 0, 0)
        p_text = QVBoxLayout()
        p_text.setContentsMargins(0, 0, 0, 0)
        p_text.setSpacing(2)
        p_text.addWidget(make_label("色彩预设", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        p_text.addWidget(make_label("与 OSD 的“预设模式”一一对应，当前项由 VCP 0xE2 只读回读", size=12, color="#7F93A8", wrap=True))
        p_head.addLayout(p_text, 1)
        self._active_chip = make_label("当前 · 标准", object_name="chipAccent")
        p_head.addWidget(self._active_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        presets_card.body.addLayout(p_head)

        if self.info.presets:
            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(10)
            for idx, item in enumerate(self.info.presets):
                card = PresetCard(item)
                card.clicked.connect(lambda checked=False, pid=item.id: self._select_preset(pid))
                self._cards[item.id] = card
                grid.addWidget(card, idx // 3, idx % 3)
            for col in range(min(3, len(self.info.presets))):
                grid.setColumnStretch(col, 1)
            presets_card.body.addLayout(grid)
        else:
            presets_card.body.addWidget(
                make_label("当前显示器没有声明可合并的色彩预设寄存器（0xDC + 0x14）。", size=12, color="#8FA3B8")
            )
        self.root.addWidget(presets_card, 0)

        # ---------------- 下方：RGB 增益 + 混合预览
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(16)

        rgb_card = Card(margins=(22, 18, 22, 16), spacing=10)
        rgb_head = QVBoxLayout()
        rgb_head.setContentsMargins(0, 0, 0, 0)
        rgb_head.setSpacing(2)
        rgb_head.addWidget(make_label("RGB 通道增益", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        rgb_head.addWidget(make_label("调整任一通道会自动切换到“自定义”预设，并实时回读", size=12, color="#7F93A8", wrap=True))
        rgb_card.body.addLayout(rgb_head)

        channels_row = QHBoxLayout()
        channels_row.setContentsMargins(0, 4, 0, 0)
        channels_row.setSpacing(18)
        for code, attr, label, letter, accent, icon_name in CHANNELS:
            if not self.info.has(code):
                continue
            raw = self.state.raw.get(code)
            maximum = raw.maximum if raw is not None else 100
            rng = feature_range(self.info, code, maximum)
            initial = getattr(self.state, attr)
            if initial is None:
                initial = maximum
            ctrl = ChannelControl(code, label, letter, icon_name, accent, rng.minimum, rng.maximum, rng.step, initial)
            ctrl.committed.connect(self._on_channel_commit)
            ctrl.previewed.connect(self._on_channel_preview)
            ctrl.interactionChanged.connect(lambda _active: None)
            self._channels[code] = ctrl
            channels_row.addWidget(ctrl, 1)
        if self._channels:
            rgb_card.body.addLayout(channels_row)
        else:
            rgb_card.body.addWidget(make_label("当前显示器没有声明 RGB 增益控制（0x16 / 0x18 / 0x1A）。", size=12, color="#8FA3B8"))

        rgb_note = QHBoxLayout()
        rgb_note.setContentsMargins(0, 2, 0, 0)
        rgb_note.setSpacing(8)
        from .. import icons as _icons

        note_icon = QLabel()
        note_icon.setPixmap(_icons.svg_pixmap("info", C.VIOLET, 15, 2.0))
        note_icon.setFixedSize(16, 16)
        rgb_note.addWidget(note_icon, 0, Qt.AlignmentFlag.AlignTop)
        note = make_label(
            "P2425D 在 DDC 下的增益下限为 30；三个通道相等时接近中性白，可在此基础上微调色偏。",
            size=11,
            color="#7A8FA5",
            wrap=True,
        )
        note.setStyleSheet("color: #7A8FA5; line-height: 140%;")
        rgb_note.addWidget(note, 1)
        rgb_card.body.addLayout(rgb_note)
        rgb_card.body.addSpacing(2)
        rgb_card.body.addWidget(HLine())
        rgb_card.body.addSpacing(2)
        rgb_card.body.addWidget(make_label("快速修正色偏", size=12, weight=QFont.Weight.DemiBold, color="#C9D9E9"))
        chips_row = QHBoxLayout()
        chips_row.setContentsMargins(0, 0, 0, 0)
        chips_row.setSpacing(8)
        for text in ("画面偏红 · 降低 R", "画面偏绿 · 降低 G", "画面偏蓝 · 降低 B"):
            chip = make_label(text, object_name="chip")
            chip.setFont(font(11, QFont.Weight.Medium))
            chips_row.addWidget(chip)
        chips_row.addStretch(1)
        rgb_card.body.addLayout(chips_row)
        bias_hint = make_label(
            "降低某个通道会让画面偏向它的补色：降蓝更暖，降红更冷，降绿偏品红。",
            size=11,
            color="#7A8FA5",
            wrap=True,
        )
        rgb_card.body.addWidget(bias_hint)
        rgb_card.body.addStretch(1)
        bottom.addWidget(rgb_card, 11)

        preview_card = Card(margins=(20, 18, 20, 16), spacing=10)
        pv_head = QHBoxLayout()
        pv_head.setContentsMargins(0, 0, 0, 0)
        pv_text = QVBoxLayout()
        pv_text.setContentsMargins(0, 0, 0, 0)
        pv_text.setSpacing(2)
        pv_text.addWidget(make_label("三通道混合预览", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        pv_text.addWidget(make_label("加色叠加效果，仅用于直观感受通道变化", size=12, color="#7F93A8", wrap=True))
        pv_head.addLayout(pv_text, 1)
        preview_card.body.addLayout(pv_head)
        self.mix_preview = ColorMixPreview()
        self.mix_preview.setMinimumHeight(196)
        preview_card.body.addWidget(self.mix_preview, 1)
        bottom.addWidget(preview_card, 9)

        self.root.addLayout(bottom, 1)

    # ------------------------------------------------------------------ 交互
    def _select_preset(self, preset_id: str) -> None:
        if self._pending_preset is not None:
            return
        if preset_id == (self.state.preset_id or ""):
            return
        self._pending_preset = preset_id
        self._sync_preset_cards()
        self.controller.set_preset(preset_id)

    def on_write_result(self, result) -> None:
        if result.kind == "preset" and result.preset_id == self._pending_preset:
            self._pending_preset = None
            self.apply_state(self.state)

    def _on_channel_commit(self, code: int, value: int) -> None:
        self.controller.set_value(code, value)

    def _on_channel_preview(self, code: int, value: int) -> None:
        self.mix_preview.set_rgb(
            self._channels[VCP_RED_GAIN].value if VCP_RED_GAIN in self._channels else (self.state.gain_red or 100),
            self._channels[VCP_GREEN_GAIN].value if VCP_GREEN_GAIN in self._channels else (self.state.gain_green or 100),
            self._channels[VCP_BLUE_GAIN].value if VCP_BLUE_GAIN in self._channels else (self.state.gain_blue or 100),
        )

    def _sync_preset_cards(self) -> None:
        target = self._pending_preset or self.state.preset_id
        for pid, card in self._cards.items():
            card.set_selected(pid == target)
        if self._pending_preset:
            item = self.info.preset(self._pending_preset)
            label = item.label if item else "…"
            self._active_chip.setText(f"正在应用 · {label}")
        else:
            item = self.info.preset(self.state.preset_id)
            self._active_chip.setText(f"当前 · {item.label if item else '—'}")

    # ------------------------------------------------------------------ 状态同步
    def apply_state(self, state) -> None:
        super().apply_state(state)
        self._sync_preset_cards()
        for code, attr, *_ in CHANNELS:
            ctrl = self._channels.get(code)
            if ctrl is not None:
                value = getattr(state, attr)
                if value is not None:
                    ctrl.set_value(value)
        self.mix_preview.set_rgb(state.gain_red, state.gain_green, state.gain_blue)

    def is_interacting(self) -> bool:
        return any(ctrl.is_dragging for ctrl in self._channels.values())
