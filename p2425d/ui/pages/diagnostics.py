"""诊断页：型号与状态摘要、实时 VCP 读数表、能力字符串与导出。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtGui import QColor, QFont, QTextOption
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QPlainTextEdit,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ... import APP_NAME, __version__
from ...capabilities import (
    VCP_DOCS,
    describe_diagnostic,
    diagnostic_codes,
    format_vcp_version,
    input_label,
)
from ..theme import C, font, mono_font, num_font
from ..widgets import Card, make_button, make_label
from .base import BasePage

_ACCESS_COLORS = {"读写": "#8FE3BD", "只读": "#879CB3", "写入": "#F2C477"}


class _StatTile(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("tile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(3)
        layout.addWidget(make_label(title, size=11, color="#70859B"))
        self.value = make_label("—", size=19, weight=QFont.Weight.DemiBold, color="#F1F7FC", family="Bahnschrift")
        layout.addWidget(self.value)
        self.sub = make_label("", size=11, color="#71869C")
        self.sub.setWordWrap(False)
        layout.addWidget(self.sub)


class DiagnosticsPage(BasePage):
    def __init__(self, controller, info, state, notify, parent=None) -> None:
        super().__init__(controller, info, state, notify, parent)
        self._codes = diagnostic_codes(info)
        self._build_ui()
        self.apply_state(state)

    def _build_ui(self) -> None:
        # ---------------- 状态摘要
        tiles = QHBoxLayout()
        tiles.setContentsMargins(0, 0, 0, 0)
        tiles.setSpacing(12)
        self._tile_model = _StatTile("型号")
        self._tile_model.value.setText(self.info.model or "—")
        self._tile_model.sub.setText("Dell Pro 24 Plus QHD" if self.info.is_p2425d else "DDC/CI 显示器")
        self._tile_input = _StatTile("当前输入源")
        self._tile_timing = _StatTile("显示时序")
        self._tile_preset = _StatTile("当前预设")
        if self.info.timing:
            w, h, hz = self.info.timing
            self._tile_timing.value.setText(f"{w} × {h} @ {hz} Hz")
            self._tile_timing.value.setFont(num_font(19, QFont.Weight.DemiBold))
            self._tile_timing.sub.setText("Windows 当前输出")
        else:
            self._tile_timing.value.setText("—")
            self._tile_timing.sub.setText("系统未返回时序")
        for tile in (self._tile_model, self._tile_input, self._tile_timing, self._tile_preset):
            tiles.addWidget(tile, 1)
        self.root.addLayout(tiles)

        # ---------------- 下方：VCP 表 + 能力字符串/导出
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)

        table_card = Card(margins=(20, 18, 16, 14), spacing=10)
        th = QHBoxLayout()
        th.setContentsMargins(2, 0, 4, 0)
        t_text = QVBoxLayout()
        t_text.setContentsMargins(0, 0, 0, 0)
        t_text.setSpacing(2)
        t_text.addWidget(make_label("VCP 读数", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        t_text.addWidget(make_label("实时回读值，仅显示能力字符串中声明的功能项", size=12, color="#7F93A8", wrap=True))
        th.addLayout(t_text, 1)
        th.addWidget(make_label(f"{len(self._codes)} 项", object_name="chip"), 0, Qt.AlignmentFlag.AlignVCenter)
        table_card.body.addLayout(th)

        self.table = QTableWidget(len(self._codes), 5)
        self.table.setHorizontalHeaderLabels(["代码", "名称", "当前值", "范围", "权限"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setWordWrap(False)
        self.table.setMinimumHeight(220)
        header = self.table.horizontalHeader()
        header.setHighlightSections(False)
        header.setFixedHeight(32)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 58)
        self.table.setColumnWidth(1, 114)
        self.table.setColumnWidth(2, 150)
        self.table.setColumnWidth(4, 48)
        self.table.verticalHeader().setDefaultSectionSize(34)
        table_card.body.addWidget(self.table, 1)
        row.addWidget(table_card, 14)

        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(16)

        caps_card = Card(margins=(20, 18, 20, 16), spacing=10)
        ch = QHBoxLayout()
        ch.setContentsMargins(0, 0, 0, 0)
        ch.setSpacing(8)
        c_text = QVBoxLayout()
        c_text.setContentsMargins(0, 0, 0, 0)
        c_text.setSpacing(2)
        c_text.addWidget(make_label("能力字符串", size=16, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        c_sub = make_label("CAPABILITIES 请求的原始回复", size=12, color="#7F93A8", wrap=True)
        c_sub.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        c_sub.setMinimumWidth(0)
        c_text.addWidget(c_sub)
        ch.addLayout(c_text, 1)
        if self.info.fallback_caps:
            ch.addWidget(make_label("内置回退表", object_name="chipWarn"), 0, Qt.AlignmentFlag.AlignTop)
        copy_btn = make_button("复制", "ghost", "copy", "#A9BCCF", height=30)
        copy_btn.setToolTip("复制能力字符串到剪贴板")
        copy_btn.clicked.connect(self._copy_caps)
        ch.addWidget(copy_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        caps_card.body.addLayout(ch)

        caps_box = QFrame()
        caps_box.setObjectName("inset")
        cl = QVBoxLayout(caps_box)
        cl.setContentsMargins(12, 10, 8, 10)
        self._caps_text = QPlainTextEdit()
        self._caps_text.setObjectName("capsText")
        self._caps_text.setReadOnly(True)
        self._caps_text.setFrameShape(QFrame.Shape.NoFrame)
        self._caps_text.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)
        self._caps_text.setPlainText(self.info.caps_raw)
        self._caps_text.setMinimumHeight(140)
        cl.addWidget(self._caps_text)
        caps_card.body.addWidget(caps_box, 1)
        right_col.addWidget(caps_card, 1)

        export_card = Card(margins=(20, 16, 20, 16), spacing=10)
        e_text = QVBoxLayout()
        e_text.setContentsMargins(0, 0, 0, 0)
        e_text.setSpacing(3)
        e_text.addWidget(make_label("导出诊断信息", size=15, weight=QFont.Weight.DemiBold, color="#EFF5FB"))
        e_desc = make_label("把型号、能力字符串与全部读数保存为 JSON，方便留档或排查问题。", size=12, color="#7F93A8", wrap=True)
        e_desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        e_desc.setMinimumWidth(0)
        e_text.addWidget(e_desc)
        export_card.body.addLayout(e_text)
        export_btn = make_button("导出 JSON", "primary", "download", "#FFFFFF", height=36)
        export_btn.clicked.connect(self._export)
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 0, 0, 0)
        btn_row.addWidget(export_btn)
        btn_row.addStretch(1)
        export_card.body.addLayout(btn_row)
        right_col.addWidget(export_card, 0)

        row.addLayout(right_col, 6)
        self.root.addLayout(row, 1)

    # ------------------------------------------------------------------ 交互
    def _copy_caps(self) -> None:
        from PySide6.QtWidgets import QApplication

        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self.info.caps_raw)
        self.notify("已复制能力字符串到剪贴板。", "success", 2200)

    def _build_payload(self) -> dict:
        info, state = self.info, self.state
        vcp_rows = []
        for code in self._codes:
            reading = state.raw.get(code)
            name, cur, rng, access = describe_diagnostic(
                info, code, reading.current if reading else None, reading.maximum if reading else None
            )
            vcp_rows.append(
                {
                    "code": f"0x{code:02X}",
                    "name": name,
                    "current_text": cur,
                    "range_text": rng,
                    "access": access,
                    "raw_current": reading.current if reading else None,
                    "raw_maximum": reading.maximum if reading else None,
                }
            )
        return {
            "app": {"name": APP_NAME, "version": __version__},
            "exported_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "monitor": {
                "model": info.model,
                "display_name": info.display_name,
                "description": info.description,
                "device_name": info.device_name,
                "primary": info.primary,
                "is_dell": info.is_dell,
                "is_p2425d": info.is_p2425d,
                "mccs_version": info.mccs_ver,
                "panel_type": info.panel_type,
                "timing": list(info.timing) if info.timing else None,
                "capabilities_from_fallback": info.fallback_caps,
                "capabilities_raw": info.caps_raw,
            },
            "state": {
                "brightness": state.brightness,
                "contrast": state.contrast,
                "sharpness": state.sharpness,
                "gain_red": state.gain_red,
                "gain_green": state.gain_green,
                "gain_blue": state.gain_blue,
                "preset_id": state.preset_id,
                "input_code": state.input_code,
                "input_label": input_label(info, state.input_code),
                "language": state.language,
                "power": state.power,
                "updated_at": datetime.fromtimestamp(state.updated_at).astimezone().isoformat(timespec="seconds")
                if state.updated_at
                else None,
            },
            "vcp": vcp_rows,
        }

    def _export(self) -> None:
        docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or str(Path.home())
        default_path = str(Path(docs) / f"P2425D-diagnostics-{datetime.now():%Y%m%d-%H%M%S}.json")
        path, _ = QFileDialog.getSaveFileName(self.window(), "导出诊断信息", default_path, "JSON 文件 (*.json)")
        if not path:
            return
        try:
            payload = self._build_payload()
            Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as exc:
            self.notify(f"导出失败：{exc}", "error", 4200)
            return
        self.notify(f"已导出诊断信息：{Path(path).name}", "success", 3200)

    # ------------------------------------------------------------------ 状态同步
    def apply_state(self, state) -> None:
        super().apply_state(state)
        info = self.info
        # 状态摘要
        input_text = input_label(info, state.input_code)
        self._tile_input.value.setText(input_text)
        self._tile_input.value.setFont(font(19, QFont.Weight.DemiBold) if not input_text.isascii() else num_font(20, QFont.Weight.DemiBold))
        self._tile_input.sub.setText("由 VCP 0x60 解码")

        preset = info.preset(state.preset_id)
        preset_text = preset.label if preset else "—"
        self._tile_preset.value.setText(preset_text)
        self._tile_preset.value.setFont(
            font(18, QFont.Weight.DemiBold) if not preset_text.isascii() else num_font(20, QFont.Weight.DemiBold)
        )
        version_reading = state.raw.get(0xDF)
        version_text = format_vcp_version(version_reading.current) if version_reading is not None else (info.mccs_ver or "—")
        self._tile_preset.sub.setText(f"VCP 0xE2 · MCCS {version_text}")

        # VCP 表
        for row, code in enumerate(self._codes):
            reading = state.raw.get(code)
            name, cur, rng, access = describe_diagnostic(
                info, code, reading.current if reading else None, reading.maximum if reading else None
            )
            doc = VCP_DOCS.get(code)
            code_item = QTableWidgetItem(f"0x{code:02X}")
            code_item.setFont(mono_font(12))
            code_item.setForeground(QColor("#7FB9F2"))
            code_item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)

            name_item = QTableWidgetItem(name)
            name_item.setFont(font(12, QFont.Weight.Medium))
            name_item.setForeground(QColor("#DCE8F4"))
            if doc and doc.note:
                name_item.setToolTip(doc.note)

            cur_item = QTableWidgetItem(cur)
            cur_item.setFont(mono_font(12) if any(ch in cur for ch in "0123456789x") and cur.isascii() else font(12))
            cur_item.setForeground(QColor("#F2F7FC"))
            cur_item.setToolTip(cur)

            rng_item = QTableWidgetItem(rng)
            rng_item.setFont(mono_font(11) if rng.isascii() else font(11))
            rng_item.setForeground(QColor("#8DA2B8"))
            rng_item.setToolTip(rng)

            access_item = QTableWidgetItem(access)
            access_item.setFont(font(11, QFont.Weight.DemiBold))
            access_item.setForeground(QColor(_ACCESS_COLORS.get(access, "#A9BDD2")))
            access_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

            for col, item in enumerate((code_item, name_item, cur_item, rng_item, access_item)):
                self.table.setItem(row, col, item)
