"""输入与系统页：输入源、OSD 语言、电源模式与重置命令。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSizePolicy, QVBoxLayout, QWidget

from ...capabilities import (
    VCP_FACTORY_RESET,
    VCP_OSD_LANGUAGE,
    VCP_POWER,
    VCP_RESET_COLOR,
    VCP_RESET_LUMINANCE,
    input_label,
)
from .. import icons
from ..theme import C
from ..widgets import Card, HLine, SelectBox, icon_tile, make_button, make_label, notice_box, qss_rgba, repolish
from .base import BasePage


class InputTile(QFrame):
    clicked = Signal(int)

    def __init__(self, option, active: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.option = option
        self._active = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(126)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(7)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self._icon = icon_tile(option.icon, C.ACCENT, 40, 20, 11)
        top.addWidget(self._icon)
        top.addStretch(1)
        self._badge = make_label("当前输入", object_name="chipAccent")
        top.addWidget(self._badge, 0, Qt.AlignmentFlag.AlignTop)
        self._hint = make_label("点击切换", size=11, color="#6F849A")
        top.addWidget(self._hint, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(top)

        name = make_label(option.label, size=17, weight=QFont.Weight.DemiBold, color="#F1F7FC")
        root.addWidget(name)
        detail = make_label(option.detail, size=12, color="#8296AC")
        root.addWidget(detail)
        root.addStretch(1)
        self.set_active(active)

    def set_active(self, active: bool) -> None:
        self._active = bool(active)
        self.setObjectName("tileAccent" if active else "tile")
        icon_color = "#8FCBFF" if active else "#8FA6BD"
        self._icon.setPixmap(icons.svg_pixmap(self.option.icon, icon_color, 20, 2.0))
        if active:
            self._icon.setStyleSheet(
                f"background-color: {qss_rgba(C.ACCENT, 34)}; border: 1px solid {qss_rgba(C.ACCENT, 95)}; border-radius: 11px;"
            )
        else:
            self._icon.setStyleSheet(
                f"background-color: {qss_rgba('#8FA6BD', 22)}; border: 1px solid {qss_rgba('#8FA6BD', 62)}; border-radius: 11px;"
            )
        self._badge.setVisible(active)
        self._hint.setVisible(not active)
        self.setToolTip("当前正在使用这个输入源" if active else f"点击切换到 {self.option.label}（会先确认）")
        repolish(self)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.option.code)
            return
        super().mouseReleaseEvent(event)


class SystemPage(BasePage):
    def __init__(self, controller, info, state, notify, parent=None) -> None:
        super().__init__(controller, info, state, notify, parent)
        self._tiles: dict[int, InputTile] = {}
        self._active_chip = None
        self._language_select: SelectBox | None = None
        self._build_ui()
        self.apply_state(state)

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        # ---------------- 输入源
        input_card = Card(margins=(22, 18, 22, 18), spacing=12)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        h_text = QVBoxLayout()
        h_text.setContentsMargins(0, 0, 0, 0)
        h_text.setSpacing(2)
        h_text.addWidget(make_label("输入源", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        h_text.addWidget(make_label("P2425D 提供 DisplayPort 与 HDMI 两个接口，切换前会先向你确认", size=12, color="#7F93A8", wrap=True))
        head.addLayout(h_text, 1)
        self._active_chip = make_label("当前 · —", object_name="chipAccent")
        head.addWidget(self._active_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        input_card.body.addLayout(head)

        tiles = QHBoxLayout()
        tiles.setContentsMargins(0, 2, 0, 0)
        tiles.setSpacing(12)
        for option in self.info.inputs:
            tile = InputTile(option, active=(option.code == self.state.input_code))
            tile.clicked.connect(self._on_input_clicked)
            self._tiles[option.code] = tile
            tiles.addWidget(tile, 1)
        if self._tiles:
            input_card.body.addLayout(tiles)
        else:
            input_card.body.addWidget(make_label("当前显示器没有声明可切换的输入源。", size=12, color="#8FA3B8"))

        warn = QFrame()
        warn.setObjectName("inset")
        wl = QHBoxLayout(warn)
        wl.setContentsMargins(13, 10, 13, 10)
        wl.setSpacing(9)
        from PySide6.QtWidgets import QLabel

        wi = QLabel()
        wi.setPixmap(icons.svg_pixmap("alert", C.AMBER, 16, 2.0))
        wi.setFixedSize(18, 18)
        wl.addWidget(wi, 0, Qt.AlignmentFlag.AlignTop)
        wtext = make_label(
            "如果切到的接口没有信号，屏幕可能黑屏。此时按显示器背后的摇杆，把 Input Source 切回有信号的接口即可。",
            size=12,
            color="#9A8E7C",
            wrap=True,
        )
        wl.addWidget(wtext, 1)
        input_card.body.addWidget(warn)
        self.root.addWidget(input_card, 0)

        # ---------------- 显示设置与重置
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)

        # 左：显示器设置
        settings = Card(margins=(22, 18, 22, 18), spacing=12)
        s_head = QVBoxLayout()
        s_head.setContentsMargins(0, 0, 0, 0)
        s_head.setSpacing(2)
        s_head.addWidget(make_label("显示器设置", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        s_head.addWidget(make_label("语言与电源模式同样通过 DDC/CI 写入并回读", size=12, color="#7F93A8", wrap=True))
        settings.body.addLayout(s_head)
        settings.body.addSpacing(2)

        if self.info.has(VCP_OSD_LANGUAGE) and self.info.languages:
            lang_row = QHBoxLayout()
            lang_row.setContentsMargins(0, 0, 0, 0)
            lang_row.setSpacing(12)
            lang_text = QVBoxLayout()
            lang_text.setContentsMargins(0, 0, 0, 0)
            lang_text.setSpacing(2)
            lang_text.addWidget(make_label("OSD 语言", size=13, weight=QFont.Weight.DemiBold, color="#DFEAF5"))
            lang_text.addWidget(make_label("显示器自带菜单的显示语言", size=11, color="#7F93A8"))
            lang_row.addLayout(lang_text, 1)
            self._language_select = SelectBox([(o.value, o.label) for o in self.info.languages])
            self._language_select.changed.connect(self._on_language_changed)
            self._language_select.set_value(self.state.language)
            lang_row.addWidget(self._language_select, 0, Qt.AlignmentFlag.AlignVCenter)
            settings.body.addLayout(lang_row)

        if self.info.has(VCP_POWER) and self.info.power_modes:
            if self.info.has(VCP_OSD_LANGUAGE):
                settings.body.addWidget(HLine())
            power_row = QHBoxLayout()
            power_row.setContentsMargins(0, 0, 0, 0)
            power_row.setSpacing(8)
            p_text = QVBoxLayout()
            p_text.setContentsMargins(0, 0, 0, 0)
            p_text.setSpacing(2)
            p_text.addWidget(make_label("电源模式", size=13, weight=QFont.Weight.DemiBold, color="#DFEAF5"))
            p_text.addWidget(make_label("待机或关机后，需按显示器电源键重新唤醒", size=11, color="#7F93A8"))
            power_row.addLayout(p_text, 1)
            if 0x04 in {o.value for o in self.info.power_modes}:
                standby = make_button("待机", "ghost", height=34)
                standby.setToolTip("让显示器进入待机（VCP 0xD6 = 0x04）")
                standby.clicked.connect(lambda: self._on_power_clicked(0x04))
                power_row.addWidget(standby)
            if 0x05 in {o.value for o in self.info.power_modes}:
                off = make_button("关机", "danger", height=34)
                off.setToolTip("关闭显示器（VCP 0xD6 = 0x05）")
                off.clicked.connect(lambda: self._on_power_clicked(0x05))
                power_row.addWidget(off)
            settings.body.addLayout(power_row)

        settings.body.addWidget(HLine())
        ddc_row = QHBoxLayout()
        ddc_row.setContentsMargins(0, 0, 0, 0)
        ddc_row.setSpacing(10)
        d_row_text = QVBoxLayout()
        d_row_text.setContentsMargins(0, 0, 0, 0)
        d_row_text.setSpacing(2)
        d_row_text.addWidget(make_label("连接方式", size=13, weight=QFont.Weight.DemiBold, color="#DFEAF5"))
        d_row_text.addWidget(make_label("Windows Monitor Configuration API · dxva2.dll", size=11, color="#7F93A8"))
        ddc_row.addLayout(d_row_text, 1)
        ddc_chip = make_label("DDC/CI 正常工作", object_name="chipGreen")
        ddc_row.addWidget(ddc_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        settings.body.addLayout(ddc_row)
        settings.body.addStretch(1)
        row.addWidget(settings, 11)

        # 右：重置
        reset = Card(margins=(22, 18, 22, 18), spacing=12)
        r_head = QVBoxLayout()
        r_head.setContentsMargins(0, 0, 0, 0)
        r_head.setSpacing(2)
        r_head.addWidget(make_label("重置", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        r_head.addWidget(make_label("命令直接写入显示器，执行前会再次确认", size=12, color="#7F93A8", wrap=True))
        reset.body.addLayout(r_head)
        reset.body.addSpacing(2)

        reset_rows = [
            (VCP_RESET_LUMINANCE, "重置亮度 / 对比度", "恢复这两项的出厂默认值", "执行", False),
            (VCP_RESET_COLOR, "重置颜色", "恢复色彩预设与 RGB 增益的默认值", "执行", False),
            (VCP_FACTORY_RESET, "恢复出厂设置", "恢复全部 OSD 设置，不可撤销", "恢复出厂", True),
        ]
        first = True
        for code, title, desc, btn_text, is_danger in reset_rows:
            if not self.info.has(code):
                continue
            if not first:
                reset.body.addWidget(HLine())
            first = False
            rr = QHBoxLayout()
            rr.setContentsMargins(0, 0, 0, 0)
            rr.setSpacing(10)
            rt = QVBoxLayout()
            rt.setContentsMargins(0, 0, 0, 0)
            rt.setSpacing(2)
            rt.addWidget(make_label(title, size=13, weight=QFont.Weight.DemiBold, color="#FFB3B4" if is_danger else "#DFEAF5"))
            rt.addWidget(make_label(desc, size=11, color="#7F93A8"))
            rr.addLayout(rt, 1)
            btn = make_button(btn_text, "danger" if is_danger else "ghost", height=34)
            btn.setToolTip(f"执行 VCP 0x{code:02X} = 0x01")
            btn.clicked.connect(lambda checked=False, c=code: self._on_reset_clicked(c))
            rr.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)
            reset.body.addLayout(rr)
        reset.body.addStretch(1)
        row.addWidget(reset, 10)

        self.root.addLayout(row, 0)
        self.root.addWidget(
            notice_box(
                "宽高比、响应时间、输入色彩格式与自动选择输入源没有可用的 DDC/CI 寄存器，"
                "请使用显示器背面的 OSD 摇杆调整；它们不会出现在本程序中，以免给出看似可用的无效控制。",
                icon_name="info",
                accent=C.ACCENT,
            )
        )
        self.root.addStretch(1)

    # ------------------------------------------------------------------ 交互
    def _on_input_clicked(self, code: int) -> None:
        if code == self.state.input_code:
            self.notify(f"当前已经使用 {input_label(self.info, code)}。", "info", 2200)
            return
        label = input_label(self.info, code)
        ok = self.confirm(
            "切换输入源",
            f"确定要把显示器切换到 {label} 吗？",
            "切换后，画面会改由目标接口输出。如果该接口没有信号，屏幕可能黑屏，"
            "需要使用显示器背后的摇杆把 Input Source 切回当前接口。",
            f"切换到 {label}",
            "取消",
            danger=False,
            icon_name="input",
            accent=C.AMBER,
        )
        if ok:
            self.controller.set_input(code)

    def _on_language_changed(self, value: int) -> None:
        if value == self.state.language:
            return
        self.controller.set_language(value)

    def _on_power_clicked(self, mode: int) -> None:
        is_off = mode == 0x05
        action = "关闭显示器" if is_off else "让显示器进入待机"
        ok = self.confirm(
            action,
            f"确定要{action}吗？",
            "命令发送后，本程序会暂时无法通过 DDC/CI 读取显示器状态，自动同步也会暂停。"
            "需要按显示器机身上的电源键才能重新唤醒，唤醒后可点击右上角的刷新按钮重新连接。",
            "关机" if is_off else "进入待机",
            "取消",
            danger=True,
            icon_name="power",
        )
        if ok:
            self.controller.set_power(mode)

    def _on_reset_clicked(self, code: int) -> None:
        if code == VCP_FACTORY_RESET:
            ok = self.confirm(
                "恢复出厂设置",
                "确定要把显示器恢复到出厂设置吗？",
                "色彩预设、亮度、对比度、锐度、OSD 语言等所有设置都会回到出厂状态，"
                "也包括你在本程序之外做过的调整。此操作不可撤销。",
                "恢复出厂设置",
                "取消",
                danger=True,
                icon_name="alert",
            )
        elif code == VCP_RESET_LUMINANCE:
            b = self.state.brightness if self.state.brightness is not None else "—"
            c = self.state.contrast if self.state.contrast is not None else "—"
            ok = self.confirm(
                "重置亮度与对比度",
                "确定把亮度与对比度恢复为出厂默认值吗？",
                f"显示器会重新加载这两项的默认值，其他设置不受影响。当前值：亮度 {b}、对比度 {c}。",
                "重置",
                "取消",
                danger=False,
                icon_name="rotate-ccw",
                accent=C.AMBER,
            )
        else:
            ok = self.confirm(
                "重置颜色",
                "确定把色彩设置恢复为出厂默认值吗？",
                "色彩预设与 RGB 增益会回到默认值，亮度和对比度不受影响。",
                "重置颜色",
                "取消",
                danger=False,
                icon_name="rotate-ccw",
                accent=C.AMBER,
            )
        if ok:
            self.controller.run_command(code)

    # ------------------------------------------------------------------ 状态同步
    def apply_state(self, state) -> None:
        super().apply_state(state)
        for code, tile in self._tiles.items():
            tile.set_active(code == state.input_code)
        label = input_label(self.info, state.input_code)
        self._active_chip.setText(f"当前 · {label}")
        if self._language_select is not None:
            self._language_select.set_value(state.language)
