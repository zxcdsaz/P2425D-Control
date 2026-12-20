"""页面基类与公共辅助。"""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QWidget

from ...capabilities import MonitorInfo, feature_range
from ...controller import DDCController, MonitorState, WriteResult
from ..dialogs import ConfirmDialog
from ..theme import C


class BasePage(QWidget):
    def __init__(
        self,
        controller: DDCController,
        info: MonitorInfo,
        state: MonitorState,
        notify: Callable[..., None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.info = info
        self.state = state
        self.notify = notify
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 0)
        self.root.setSpacing(16)

    def apply_state(self, state: MonitorState) -> None:
        self.state = state

    def is_interacting(self) -> bool:
        return False

    def on_write_result(self, result: WriteResult) -> None:
        pass

    def range_for(self, code: int, report_max: int | None = None):
        raw = self.state.raw.get(code)
        maximum = report_max if report_max is not None else (raw.maximum if raw is not None else 100)
        return feature_range(self.info, code, maximum)

    def confirm(
        self,
        title: str,
        message: str,
        detail: str = "",
        confirm_text: str = "确认",
        cancel_text: str = "取消",
        *,
        danger: bool = False,
        icon_name: str = "alert",
        accent: str | None = None,
    ) -> bool:
        dialog = ConfirmDialog(
            self.window(),
            title,
            message,
            detail,
            confirm_text,
            cancel_text,
            danger=danger,
            icon_name=icon_name,
            accent=accent,
        )
        return dialog.exec() == QDialog.DialogCode.Accepted
