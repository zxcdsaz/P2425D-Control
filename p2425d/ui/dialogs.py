"""确认弹窗与保存场景弹窗（无边框、圆角、居中于主窗口）。"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .theme import C
from .widgets import icon_tile, make_label

_DIALOG_QSS = f"""
QFrame#dialogCard {{
    background-color: #111B26;
    border: 1px solid #2B435B;
    border-radius: 18px;
}}
QLabel#dialogTitle {{
    color: #F3F8FD;
    font-size: 17px;
    font-weight: 600;
}}
QLabel#dialogBody {{
    color: #B9C9DA;
    font-size: 13px;
}}
QLabel#dialogDetail {{
    color: #8FA6BD;
    font-size: 12px;
}}
QFrame#dialogInset {{
    background-color: #0B131B;
    border: 1px solid #1D2E40;
    border-radius: 11px;
}}
QLineEdit#dialogInput {{
    background-color: #0B131B;
    border: 1px solid #2A4259;
    border-radius: 11px;
    padding: 11px 13px;
    color: #F0F6FC;
    font-size: 14px;
}}
QLineEdit#dialogInput:focus {{
    border-color: #4DA3FF;
    background-color: #0D1722;
}}
"""


class _BaseDialog(QDialog):
    def __init__(self, parent: QWidget | None, title: str, *, width: int = 460) -> None:
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setStyleSheet(_DIALOG_QSS)
        self.setWindowTitle(title)
        self._drag_pos: QPoint | None = None
        self._card = QFrame()
        self._card.setObjectName("dialogCard")
        self._card.setFixedWidth(width)
        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(46)
        shadow.setOffset(0, 14)
        shadow.setColor(QColor(0, 0, 0, 175))
        self._card.setGraphicsEffect(shadow)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 26, 26, 26)
        outer.addWidget(self._card)
        self.root = QVBoxLayout(self._card)
        self.root.setContentsMargins(24, 22, 24, 20)
        self.root.setSpacing(14)

    def _build_header(self, title: str, icon_name: str, accent: str) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addWidget(icon_tile(icon_name, accent, 40, 20, 11), 0, Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(make_label(title, object_name="dialogTitle"), 1)
        self.root.addLayout(row)

    def _button_row(self, cancel_text: str, confirm_text: str, *, danger: bool = False) -> tuple[QPushButton, QPushButton]:
        row = QHBoxLayout()
        row.setContentsMargins(0, 6, 0, 0)
        row.setSpacing(10)
        row.addStretch(1)
        cancel = QPushButton(cancel_text)
        cancel.setObjectName("secondary")
        cancel.setMinimumHeight(38)
        cancel.setMinimumWidth(86)
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        confirm = QPushButton(confirm_text)
        confirm.setObjectName("solidDanger" if danger else "primary")
        confirm.setMinimumHeight(38)
        confirm.setMinimumWidth(104)
        confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        confirm.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(confirm)
        self.root.addLayout(row)
        if danger:
            confirm.setAutoDefault(False)
            cancel.setDefault(True)
            cancel.setFocus()
        else:
            confirm.setDefault(True)
            confirm.setFocus()
        return cancel, confirm

    # 拖动对话框
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            center = parent.window().frameGeometry().center()
        else:
            screen0 = QGuiApplication.primaryScreen()
            center = screen0.availableGeometry().center() if screen0 is not None else QPoint(0, 0)
        x = center.x() - self.width() // 2
        y = center.y() - self.height() // 2
        screen = QGuiApplication.screenAt(center) or QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            x = max(avail.x(), min(avail.x() + avail.width() - self.width(), x))
            y = max(avail.y(), min(avail.y() + avail.height() - self.height(), y))
        self.move(x, y)
        self.activateWindow()


class ConfirmDialog(_BaseDialog):
    """重要操作确认。默认焦点在“取消”上，避免误触危险操作。"""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        detail: str = "",
        confirm_text: str = "确认",
        cancel_text: str = "取消",
        *,
        danger: bool = False,
        icon_name: str = "alert",
        accent: str | None = None,
        width: int = 460,
    ) -> None:
        super().__init__(parent, title, width=width)
        accent = accent or (C.RED if danger else C.ACCENT)
        self._build_header(title, icon_name, accent)
        body = make_label(message, object_name="dialogBody", wrap=True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.root.addWidget(body)
        if detail:
            box = QFrame()
            box.setObjectName("dialogInset")
            box_layout = QVBoxLayout(box)
            box_layout.setContentsMargins(13, 11, 13, 11)
            box_layout.setSpacing(0)
            detail_lbl = make_label(detail, object_name="dialogDetail", wrap=True)
            box_layout.addWidget(detail_lbl)
            self.root.addWidget(box)
        self._button_row(cancel_text, confirm_text, danger=danger)


class SaveSceneDialog(_BaseDialog):
    def __init__(self, parent: QWidget | None, default_name: str, summary: str, info, preset_id: str | None) -> None:
        super().__init__(parent, "保存为自定义场景", width=470)
        self._build_header("保存为自定义场景", "bookmark", C.TEAL)
        body = make_label("把显示器当前的亮度、对比度、锐度与色彩预设保存成一键场景。", object_name="dialogBody", wrap=True)
        self.root.addWidget(body)

        summary_box = QFrame()
        summary_box.setObjectName("dialogInset")
        sl = QVBoxLayout(summary_box)
        sl.setContentsMargins(14, 12, 14, 12)
        sl.setSpacing(4)
        sl.addWidget(make_label("当前设置", size=11, weight=QFont.Weight.Medium, color="#6F859B"))
        from ..scenes import preset_label

        summary_lbl = make_label(
            f"亮度 {summary.get('brightness', '—')}  ·  对比度 {summary.get('contrast', '—')}  ·  "
            f"锐度 {summary.get('sharpness', '—')}  ·  {preset_label(info, preset_id)}",
            size=13,
            weight=QFont.Weight.Medium,
            color="#DCE8F4",
        )
        sl.addWidget(summary_lbl)
        self.root.addWidget(summary_box)

        self._input = QLineEdit()
        self._input.setObjectName("dialogInput")
        self._input.setPlaceholderText("例如：写代码、设计修图、周末游戏")
        self._input.setText(default_name)
        self._input.setMaxLength(24)
        self._input.returnPressed.connect(self._try_accept)
        self.root.addWidget(self._input)

        self._hint = make_label("", size=11, color="#FF9EA0")
        self._hint.hide()
        self.root.addWidget(self._hint)
        self._button_row("取消", "保存场景")
        self._input.setFocus()
        self._input.selectAll()

    def _try_accept(self) -> None:
        if not self._input.text().strip():
            self._hint.setText("请输入场景名称。")
            self._hint.show()
            return
        self.accept()

    def name(self) -> str:
        return self._input.text().strip()
