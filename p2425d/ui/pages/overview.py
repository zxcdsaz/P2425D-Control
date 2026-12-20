"""概览页：实时预览、快速控制、场景速选。"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ...capabilities import (
    VCP_BRIGHTNESS,
    VCP_CONTRAST,
    VCP_PRESET_ACTIVE,
    VCP_RED_GAIN,
    VCP_GREEN_GAIN,
    VCP_BLUE_GAIN,
    input_label,
    language_label,
)
from ...scenes import BUILTIN_SCENES, preset_label
from .. import icons, theme
from ..theme import C, accent_color, font
from ..widgets import Card, MonitorPreview, ValueSlider, hbox, icon_tile, make_label, vbox
from .base import BasePage


class QuickSceneRow(QFrame):
    clicked = Signal(object)

    def __init__(self, scene, info, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.scene = scene
        self.setObjectName("quickSceneRow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(46)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        accent = accent_color(scene.accent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 5)
        layout.setSpacing(10)
        layout.addWidget(icon_tile(scene.icon, accent, 30, 16, 9))

        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(1)
        texts.addWidget(make_label(scene.name, size=13, weight=QFont.Weight.DemiBold, color="#E4EEF8"))
        summary = f"亮度 {scene.brightness}%  ·  对比 {scene.contrast}  ·  锐度 {scene.sharpness}  ·  {preset_label(info, scene.preset_id)}"
        self._summary = make_label(summary, size=11, color="#7C91A7")
        self._summary.setToolTip(summary)
        self._summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._summary.setMinimumWidth(0)
        texts.addWidget(self._summary)
        layout.addLayout(texts, 1)

        arrow = QLabel()
        arrow.setPixmap(icons.svg_pixmap("chevron-right", "#5F758B", 14, 2.0))
        layout.addWidget(arrow, 0, Qt.AlignmentFlag.AlignVCenter)
        self.setToolTip(f"应用「{scene.name}」")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # 窄宽度下省略摘要文本，避免撑破卡片
        avail = max(80, self.width() - 78)
        fm = QFontMetrics(self._summary.font())
        text = self._summary.property("fulltext") or self._summary.text()
        if self._summary.property("fulltext") is None:
            self._summary.setProperty("fulltext", text)
        self._summary.setText(fm.elidedText(text, Qt.TextElideMode.ElideRight, avail))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.scene)
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.scene)
            event.accept()
            return
        super().keyPressEvent(event)


class OverviewPage(BasePage):
    openScenesRequested = Signal()

    def __init__(self, controller, info, state, notify, parent=None) -> None:
        super().__init__(controller, info, state, notify, parent)
        self._build_ui()
        self.apply_state(state)

    # ------------------------------------------------------------------ 构建界面
    def _build_ui(self) -> None:
        columns = QHBoxLayout()
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(16)

        # ---------------- 左列：显示器预览 + OSD 专属
        left_col = QVBoxLayout()
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(16)

        hero = Card(margins=(22, 18, 22, 18), spacing=10)
        hero_top = QHBoxLayout()
        hero_top.setContentsMargins(0, 0, 0, 0)
        hero_top.setSpacing(8)
        live_dot = QLabel("●")
        live_dot.setStyleSheet(f"color: {C.GREEN}; font-size: 10px;")
        hero_top.addWidget(live_dot)
        hero_top.addWidget(make_label("实时预览", size=12, weight=QFont.Weight.DemiBold, color="#A9BDD2"))
        hero_top.addStretch(1)
        self._preset_chip = make_label("预设 · 标准", object_name="chipAccent")
        hero_top.addWidget(self._preset_chip)
        hero.body.addLayout(hero_top)

        self.preview = MonitorPreview()
        self.preview.setMinimumHeight(280)
        hero.body.addWidget(self.preview, 1)

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(2, 4, 2, 0)
        meta_row.setSpacing(14)
        self._meta_input = self._meta_column(meta_row, "当前输入")
        meta_row.addWidget(self._vline())
        self._meta_preset = self._meta_column(meta_row, "色彩预设")
        meta_row.addWidget(self._vline())
        self._meta_brightness = self._meta_column(meta_row, "亮度")
        hero.body.addLayout(meta_row)
        left_col.addWidget(hero, 1)

        osd_card = Card(margins=(22, 16, 22, 16), spacing=10)
        osd_head = QHBoxLayout()
        osd_head.setContentsMargins(0, 0, 0, 0)
        osd_head.setSpacing(8)
        osd_head.addWidget(icon_tile("info", "#8FA6BD", 26, 14, 8))
        osd_head.addWidget(make_label("需要用显示器摇杆调整的项目", size=13, weight=QFont.Weight.DemiBold, color="#DCE8F4"))
        osd_head.addStretch(1)
        osd_card.body.addLayout(osd_head)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for idx, text in enumerate(("宽高比", "响应时间", "输入色彩格式", "自动选择输入源")):
            chip = make_label(text, size=11, color="#9DB2C8")
            chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chip.setStyleSheet(
                "background-color: #0D1822; border: 1px solid #24394D; border-radius: 9px; "
                "padding: 7px 8px; color: #A6BAD0; font-size: 11px;"
            )
            grid.addWidget(chip, idx // 2, idx % 2)
        osd_card.body.addLayout(grid)
        osd_note = make_label(
            "这四项在 P2425D 上没有可用的 DDC/CI 寄存器，只能通过显示器背后的 OSD 摇杆调整。",
            size=11,
            color="#6F849A",
            wrap=True,
        )
        osd_card.body.addWidget(osd_note)
        left_col.addWidget(osd_card, 0)

        left_wrap = QWidget()
        left_wrap.setLayout(left_col)
        columns.addWidget(left_wrap, 11)

        # ---------------- 右列：快速控制 + 场景速选
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(16)

        quick = Card(margins=(22, 18, 22, 16), spacing=10)
        q_head = QHBoxLayout()
        q_head.setContentsMargins(0, 0, 0, 0)
        q_text = QVBoxLayout()
        q_text.setContentsMargins(0, 0, 0, 0)
        q_text.setSpacing(2)
        q_text.addWidget(make_label("快速控制", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        q_sub = make_label("拖动滑块预览，松开后写入显示器并回读", size=12, color="#7F93A8", wrap=True)
        q_sub.setStyleSheet("color: #7F93A8; line-height: 130%;")
        q_text.addWidget(q_sub)
        q_head.addLayout(q_text, 1)
        q_head.addWidget(make_label("VCP 0x10 · 0x12", size=11, color="#5F7389", family=theme.FONT_MONO), 0, Qt.AlignmentFlag.AlignTop)
        quick.body.addLayout(q_head)

        if self.info.has(VCP_BRIGHTNESS):
            rng = self.range_for(VCP_BRIGHTNESS)
            self.quick_brightness = ValueSlider(
                "亮度", "背光亮度 · VCP 0x10", "sun", VCP_BRIGHTNESS,
                accent=C.AMBER, minimum=rng.minimum, maximum=rng.maximum, step=rng.step,
                initial=self.state.brightness if self.state.brightness is not None else 50,
            )
            self.quick_brightness.previewed.connect(self._on_brightness_preview)
            self.quick_brightness.committed.connect(self._commit_value)
            quick.body.addWidget(self.quick_brightness)
        else:
            self.quick_brightness = None
        if self.info.has(VCP_CONTRAST):
            quick.body.addWidget(self._hline())
            rng = self.range_for(VCP_CONTRAST)
            self.quick_contrast = ValueSlider(
                "对比度", "明暗层次 · VCP 0x12", "contrast", VCP_CONTRAST,
                accent=C.ACCENT, minimum=rng.minimum, maximum=rng.maximum, step=rng.step,
                initial=self.state.contrast if self.state.contrast is not None else 50,
            )
            self.quick_contrast.committed.connect(self._commit_value)
            quick.body.addWidget(self.quick_contrast)
        else:
            self.quick_contrast = None
        right_col.addWidget(quick, 0)

        scenes_card = Card(margins=(18, 16, 18, 12), spacing=6)
        s_head = QHBoxLayout()
        s_head.setContentsMargins(4, 0, 4, 2)
        s_text = QVBoxLayout()
        s_text.setContentsMargins(0, 0, 0, 0)
        s_text.setSpacing(2)
        s_text.addWidget(make_label("场景速选", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        s_sub = make_label("一键写入整组画面参数，不影响输入源", size=12, color="#7F93A8", wrap=True)
        s_sub.setStyleSheet("color: #7F93A8; line-height: 130%;")
        s_text.addWidget(s_sub)
        s_head.addLayout(s_text, 1)
        all_btn = make_label("全部场景  ›", size=12, color="#7FB9F2")
        all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        all_btn.mouseReleaseEvent = lambda event: self.openScenesRequested.emit()
        s_head.addWidget(all_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        scenes_card.body.addLayout(s_head)
        scenes_card.body.addSpacing(2)
        for scene in BUILTIN_SCENES:
            row = QuickSceneRow(scene, self.info)
            row.clicked.connect(self._apply_scene)
            scenes_card.body.addWidget(row)
        scenes_card.body.addStretch(1)
        right_col.addWidget(scenes_card, 1)

        right_wrap = QWidget()
        right_wrap.setLayout(right_col)
        columns.addWidget(right_wrap, 10)

        self.root.addLayout(columns)

    def _meta_column(self, parent_layout: QHBoxLayout, title: str) -> QLabel:
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        col.addWidget(make_label(title, size=11, color="#6E8399"))
        value = make_label("—", size=15, weight=QFont.Weight.DemiBold, color="#EAF2FA")
        col.addWidget(value)
        parent_layout.addLayout(col, 1)
        return value

    @staticmethod
    def _vline() -> QFrame:
        from ..widgets import VLine

        return VLine()

    @staticmethod
    def _hline() -> QFrame:
        from ..widgets import HLine

        return HLine()

    # ------------------------------------------------------------------ 交互
    def _on_brightness_preview(self, code: int, value: int) -> None:
        self.preview.set_state(brightness=value)
        self._meta_brightness.setText(f"{value}%")

    def _commit_value(self, code: int, value: int) -> None:
        self.controller.set_value(code, value)

    def _apply_scene(self, scene) -> None:
        self.controller.apply_scene(scene)

    # ------------------------------------------------------------------ 状态同步
    def apply_state(self, state) -> None:
        super().apply_state(state)
        if self.quick_brightness is not None:
            self.quick_brightness.set_value(state.brightness)
        if self.quick_contrast is not None:
            self.quick_contrast.set_value(state.contrast)

        preset = self.info.preset(state.preset_id)
        preset_text = preset.label if preset else "—"
        input_text = input_label(self.info, state.input_code)
        if self.quick_brightness is None or not self.quick_brightness.is_dragging:
            self.preview.set_state(brightness=state.brightness if state.brightness is not None else 0)

        self.preview.set_state(preset_id=state.preset_id or "standard", input_label=input_text)
        self._preset_chip.setText(f"预设 · {preset_text}")
        self._meta_input.setText(input_text)
        self._meta_preset.setText(preset_text)
        if self.quick_brightness is None or not self.quick_brightness.is_dragging:
            self._meta_brightness.setText(f"{state.brightness}%" if state.brightness is not None else "—")

    def is_interacting(self) -> bool:
        for slider in (self.quick_brightness, self.quick_contrast):
            if slider is not None and slider.is_dragging:
                return True
        return False
