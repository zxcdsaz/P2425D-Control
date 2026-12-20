"""场景页：内置场景 + 自定义场景的保存、应用与删除。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ...scenes import (
    BUILTIN_SCENES,
    Scene,
    make_custom_scene,
    preset_label,
    scene_matches,
    scene_summary,
)
from ..dialogs import SaveSceneDialog
from ..theme import C
from ..widgets import Card, SceneCard, icon_tile, make_button, make_label, notice_box
from .base import BasePage


class ScenesPage(BasePage):
    def __init__(self, controller, info, state, notify, store, parent=None) -> None:
        super().__init__(controller, info, state, notify, parent)
        self.store = store
        self._custom: list[Scene] = self._load_custom()
        self._cards: list[SceneCard] = []
        self._builtin_cards: dict[str, SceneCard] = {}
        self._applying = False
        self._build_ui()
        self.apply_state(state)

    def _load_custom(self) -> list[Scene]:
        result: list[Scene] = []
        raw = self.store.get("custom_scenes", [])
        if isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, dict):
                    try:
                        scene = Scene.from_dict(entry)
                    except Exception:
                        continue
                    scene.builtin = False
                    if scene.id and scene.id not in {s.id for s in result}:
                        result.append(scene)
        return result

    def _save_custom(self) -> None:
        self.store.set("custom_scenes", [s.to_dict() for s in self._custom])

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        # ---- 内置场景
        builtin_head = QHBoxLayout()
        builtin_head.setContentsMargins(2, 0, 2, 0)
        b_text = QVBoxLayout()
        b_text.setContentsMargins(0, 0, 0, 0)
        b_text.setSpacing(2)
        b_text.addWidget(make_label("内置场景", size=15, weight=QFont.Weight.DemiBold, color="#EAF2FA"))
        b_text.addWidget(make_label("四组经过 P2425D 实际范围校验的常用组合，不改变输入源与语言", size=12, color="#7F93A8", wrap=True))
        builtin_head.addLayout(b_text, 1)
        self.root.addLayout(builtin_head)

        self._builtin_grid = QGridLayout()
        self._builtin_grid.setContentsMargins(0, 0, 0, 0)
        self._builtin_grid.setHorizontalSpacing(12)
        self._builtin_grid.setVerticalSpacing(12)
        for idx, scene in enumerate(BUILTIN_SCENES):
            card = SceneCard(scene, self.info)
            card.applyRequested.connect(self._apply_scene)
            self._builtin_cards[scene.id] = card
            self._cards.append(card)
            self._builtin_grid.addWidget(card, idx // 2, idx % 2)
        self._builtin_grid.setColumnStretch(0, 1)
        self._builtin_grid.setColumnStretch(1, 1)
        self.root.addLayout(self._builtin_grid)

        # ---- 自定义场景
        custom_head = QHBoxLayout()
        custom_head.setContentsMargins(2, 8, 2, 0)
        c_text = QVBoxLayout()
        c_text.setContentsMargins(0, 0, 0, 0)
        c_text.setSpacing(2)
        c_text.addWidget(make_label("我的场景", size=15, weight=QFont.Weight.DemiBold, color="#EAF2FA"))
        c_text.addWidget(make_label("把当前的亮度、对比度、锐度与色彩预设保存下来，保存在本机", size=12, color="#7F93A8", wrap=True))
        custom_head.addLayout(c_text, 1)
        self._save_btn = make_button("保存当前设置", "primary", "plus", "#FFFFFF", height=36)
        self._save_btn.setToolTip("把显示器当前的四项画面参数保存成自定义场景")
        self._save_btn.clicked.connect(self._save_current)
        custom_head.addWidget(self._save_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        self.root.addLayout(custom_head)

        self._custom_host = QWidget()
        self._custom_grid = QGridLayout(self._custom_host)
        self._custom_grid.setContentsMargins(0, 0, 0, 0)
        self._custom_grid.setHorizontalSpacing(12)
        self._custom_grid.setVerticalSpacing(12)
        self._render_custom_grid()
        self.root.addWidget(self._custom_host)
        self.root.addSpacing(2)
        self.root.addWidget(
            notice_box(
                "场景只会写入色彩预设、亮度、对比度与锐度，不会更改输入源、语言或电源设置；"
                "若其中某一项失败，其余项仍会继续应用，并在提示中列出未生效的项目。",
                icon_name="info",
                accent=C.ACCENT,
            )
        )
        self.root.addStretch(1)

    def _render_custom_grid(self) -> None:
        """（重新）渲染自定义场景区域。"""
        while self._custom_grid.count():
            item = self._custom_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._cards = [c for c in self._cards if c in self._builtin_cards.values()]
        self._custom_grid.setColumnStretch(0, 1)
        self._custom_grid.setColumnStretch(1, 1)

        if not self._custom:
            empty = QFrame()
            empty.setObjectName("inset")
            empty.setMinimumHeight(92)
            layout = QHBoxLayout(empty)
            layout.setContentsMargins(18, 16, 18, 16)
            layout.setSpacing(14)
            layout.addWidget(icon_tile("bookmark", C.TEAL, 40, 20, 12), 0, Qt.AlignmentFlag.AlignVCenter)
            texts = QVBoxLayout()
            texts.setContentsMargins(0, 0, 0, 0)
            texts.setSpacing(3)
            texts.addWidget(make_label("还没有自定义场景", size=13, weight=QFont.Weight.DemiBold, color="#DCE8F4"))
            desc = make_label(
                "先把显示器的亮度、对比度、锐度与色彩预设调到喜欢的状态，再点击「保存当前设置」。",
                size=12,
                color="#7F93A8",
                wrap=True,
            )
            texts.addWidget(desc)
            layout.addLayout(texts, 1)
            self._custom_grid.addWidget(empty, 0, 0, 1, 2)
            return

        for idx, scene in enumerate(self._custom):
            card = SceneCard(scene, self.info)
            card.applyRequested.connect(self._apply_scene)
            card.deleteRequested.connect(self._delete_scene)
            card.set_matched(scene_matches(scene, self.state))
            self._cards.append(card)
            self._custom_grid.addWidget(card, idx // 2, idx % 2)

    # ------------------------------------------------------------------ 操作
    def _apply_scene(self, scene: Scene) -> None:
        if self._applying:
            self.notify("上一个场景还在应用中，请稍候。", "info", 2200)
            return
        self._applying = True
        self._set_cards_enabled(False)
        self.controller.apply_scene(scene)

    def _set_cards_enabled(self, enabled: bool) -> None:
        for card in self._cards:
            card.setEnabled(enabled)

    def on_write_result(self, result) -> None:
        if result.kind == "scene":
            self._applying = False
            self._set_cards_enabled(True)
            self.apply_state(self.state)

    def _save_current(self) -> None:
        existing_ids = {s.id for s in BUILTIN_SCENES} | {s.id for s in self._custom}
        number = len(self._custom) + 1
        default_name = f"自定义场景 {number}"
        while default_name in {s.name for s in self._custom}:
            number += 1
            default_name = f"自定义场景 {number}"
        summary = {
            "brightness": self.state.brightness if self.state.brightness is not None else "—",
            "contrast": self.state.contrast if self.state.contrast is not None else "—",
            "sharpness": self.state.sharpness if self.state.sharpness is not None else "—",
        }
        dialog = SaveSceneDialog(self.window(), default_name, summary, self.info, self.state.preset_id)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name = dialog.name()
        # 名称不能与已有自定义场景重复
        if any(s.name == name for s in self._custom):
            self.notify("已有同名场景，请换一个名称。", "warn", 2600)
            return
        scene = make_custom_scene(name, self.state, self.info, existing_ids)
        self._custom.append(scene)
        self._save_custom()
        self._render_custom_grid()
        self.apply_state(self.state)
        self.notify(f"已保存场景「{scene.name}」。", "success", 2800)

    def _delete_scene(self, scene: Scene) -> None:
        ok = self.confirm(
            "删除自定义场景",
            f"确定要删除场景「{scene.name}」吗？",
            "这只会删除本机保存的场景，不会改变显示器当前的设置。",
            "删除",
            "取消",
            danger=True,
            icon_name="trash",
        )
        if not ok:
            return
        self._custom = [s for s in self._custom if s.id != scene.id]
        self._save_custom()
        self._render_custom_grid()
        self.apply_state(self.state)
        self.notify(f"已删除场景「{scene.name}」。", "info", 2400)

    # ------------------------------------------------------------------ 状态同步
    def apply_state(self, state) -> None:
        super().apply_state(state)
        for card in self._cards:
            card.set_matched(scene_matches(card.scene, state))
