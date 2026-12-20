"""颜色、字体与全局样式表。"""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

FONT_UI = "Microsoft YaHei UI"
FONT_NUM = "Bahnschrift"
FONT_MONO = "Consolas"


class C:
    BG = "#0A0F15"
    BG_2 = "#0C1219"
    SIDEBAR = "#0A1017"
    CARD = "#111923"
    CARD_HI = "#141F2B"
    INSET = "#0B1219"
    BORDER = "#1C2A39"
    BORDER_HI = "#2B4056"
    TEXT = "#EEF4FA"
    TEXT_2 = "#A8B8CA"
    TEXT_3 = "#70849A"
    ACCENT = "#4DA3FF"
    ACCENT_2 = "#2C8BE8"
    ACCENT_DEEP = "#1D6FC0"
    GREEN = "#3ED598"
    AMBER = "#F4B65E"
    RED = "#FF6B6E"
    VIOLET = "#B48BFF"
    TEAL = "#35D0BA"
    PINK = "#FF7EB6"
    WHITE = "#FFFFFF"


ACCENTS: dict[str, str] = {
    "blue": C.ACCENT,
    "amber": C.AMBER,
    "green": C.GREEN,
    "violet": C.VIOLET,
    "teal": C.TEAL,
    "rose": C.RED,
    "red": C.RED,
}


def accent_color(name: str | None) -> str:
    return ACCENTS.get(name or "blue", C.ACCENT)


def font(size: int = 13, weight: QFont.Weight = QFont.Weight.Normal, family: str = FONT_UI) -> QFont:
    f = QFont(family)
    f.setPixelSize(size)
    f.setWeight(weight)
    return f


def num_font(size: int = 28, weight: QFont.Weight = QFont.Weight.DemiBold) -> QFont:
    return font(size, weight, FONT_NUM)


def mono_font(size: int = 11, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    return font(size, weight, FONT_MONO)


def letter_spaced(f: QFont, spacing: float) -> QFont:
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def apply_app_theme(app: QApplication) -> None:
    app.setFont(font(13))
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(C.BG))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(C.TEXT))
    palette.setColor(QPalette.ColorRole.Base, QColor(C.INSET))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(C.CARD))
    palette.setColor(QPalette.ColorRole.Text, QColor(C.TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(C.CARD))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(C.TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(C.ACCENT_2))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(C.WHITE))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#182430"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(C.TEXT))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(C.TEXT_3))
    app.setPalette(palette)
    app.setStyleSheet(build_qss())


def build_qss() -> str:
    return f"""
* {{
    outline: none;
}}
QWidget {{
    color: {C.TEXT};
    font-family: "{FONT_UI}";
    font-size: 13px;
}}
QMainWindow {{
    background: {C.BG};
}}
QFrame#root {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0B1118, stop:0.45 #0A0F15, stop:1 #0A1017);
}}
QFrame#sidebar {{
    background: rgba(8, 13, 19, 84%);
    border-right: 1px solid #162330;
}}
QFrame#quickSceneRow {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 11px;
}}
QFrame#quickSceneRow:hover {{
    background: #152333;
    border-color: #223B52;
}}
QFrame#quickSceneRow:pressed {{
    background: #101C29;
}}
QFrame#sceneCard {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #111C27, stop:1 #0D151E);
    border: 1px solid #1E2F41;
    border-radius: 16px;
}}
QFrame#sceneCard:hover {{
    border-color: #2D475F;
}}
QFrame#sceneCard[matched="true"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #162B3F, stop:1 #0F1C29);
    border: 1px solid #2E6595;
}}
QPushButton#selectBox {{
    background: #0C141D;
    border: 1px solid #24394D;
    border-radius: 10px;
    color: #E0EBF6;
    font-size: 13px;
    font-weight: 500;
    text-align: left;
    padding: 0px 12px;
}}
QPushButton#selectBox:hover {{
    background: #101B27;
    border-color: #3A5A7A;
}}
QPushButton#selectBox:pressed {{
    background: #0A1118;
}}
QFrame#topLine {{
    background: #182634;
    max-height: 1px;
    min-height: 1px;
    border: none;
}}
QFrame#vLine {{
    background: #192838;
    max-width: 1px;
    min-width: 1px;
    border: none;
}}
QFrame#card {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 #131D28, stop:1 #0F1721);
    border: 1px solid {C.BORDER};
    border-radius: 18px;
}}
QFrame#cardSoft {{
    background: #0E161F;
    border: 1px solid #1A2837;
    border-radius: 16px;
}}
QFrame#inset {{
    background: #0B131B;
    border: 1px solid #1A2837;
    border-radius: 12px;
}}
QFrame#tile {{
    background: #101A25;
    border: 1px solid #1C2C3D;
    border-radius: 14px;
}}
QFrame#tileAccent {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #15283A, stop:1 #101C29);
    border: 1px solid #2A5C8A;
    border-radius: 14px;
}}

QLabel {{
    background: transparent;
}}
QLabel#eyebrow {{
    color: #5C8FBE;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#title {{
    color: #F3F8FD;
    font-size: 27px;
    font-weight: 600;
}}
QLabel#subtitle {{
    color: #8DA0B5;
    font-size: 13px;
}}
QLabel#cardTitle {{
    color: #EFF5FB;
    font-size: 16px;
    font-weight: 600;
}}
QLabel#cardSub {{
    color: #7F93A8;
    font-size: 12px;
}}
QLabel#sectionTitle {{
    color: #E5EEF7;
    font-size: 15px;
    font-weight: 600;
}}
QLabel#muted {{
    color: #7F93A8;
    font-size: 12px;
}}
QLabel#dim {{
    color: #5F7389;
    font-size: 11px;
}}
QLabel#chip {{
    background: #142130;
    border: 1px solid #22374B;
    border-radius: 10px;
    padding: 4px 10px;
    color: #A9BDD2;
    font-size: 11px;
}}
QLabel#chipAccent {{
    background: #122A40;
    border: 1px solid #25537B;
    border-radius: 10px;
    padding: 4px 10px;
    color: #93CBFF;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#chipWarn {{
    background: #2B2317;
    border: 1px solid #564425;
    border-radius: 10px;
    padding: 4px 10px;
    color: #F2C477;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#chipGreen {{
    background: #10291F;
    border: 1px solid #1F4D3B;
    border-radius: 10px;
    padding: 4px 10px;
    color: #7BE3B6;
    font-size: 11px;
    font-weight: 600;
}}

QPushButton {{
    background: transparent;
    border: none;
    color: #D6E2EF;
    font-family: "{FONT_UI}";
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#primary {{
    background-color: #2C8BE8;
    border: 1px solid #57A9F6;
    color: #FFFFFF;
    border-radius: 10px;
    padding: 9px 18px;
}}
QPushButton#primary:hover {{
    background-color: #3D9BF2;
    border-color: #7CC0FF;
}}
QPushButton#primary:pressed {{
    background-color: #2477C8;
    border-color: #3D8EDB;
}}
QPushButton#primary:disabled {{
    background-color: #1B3045;
    border-color: #24425F;
    color: #607C98;
}}
QPushButton#secondary {{
    background: #142130;
    border: 1px solid #273C51;
    color: #D6E4F2;
    border-radius: 10px;
    padding: 8px 14px;
}}
QPushButton#secondary:hover {{
    background: #1A2C3E;
    border-color: #385673;
}}
QPushButton#secondary:pressed {{
    background: #101B27;
}}
QPushButton#ghost {{
    background: transparent;
    border: 1px solid #223548;
    color: #A9BCCF;
    border-radius: 10px;
    padding: 7px 12px;
}}
QPushButton#ghost:hover {{
    background: #132130;
    color: #E8F1FA;
    border-color: #35506A;
}}
QPushButton#danger {{
    background: rgba(255, 107, 110, 10%);
    border: 1px solid rgba(255, 107, 110, 36%);
    color: #FF9EA0;
    border-radius: 10px;
    padding: 7px 12px;
}}
QPushButton#danger:hover {{
    background: rgba(255, 107, 110, 19%);
    border-color: rgba(255, 107, 110, 60%);
    color: #FFD0D1;
}}
QPushButton#solidDanger {{
    background-color: #D84A4F;
    border: 1px solid #F07B7F;
    color: #FFFFFF;
    border-radius: 10px;
    padding: 9px 18px;
}}
QPushButton#solidDanger:hover {{
    background-color: #E65B60;
    border-color: #FF9EA0;
}}
QPushButton#iconButton {{
    background: #111B26;
    border: 1px solid #203244;
    border-radius: 12px;
    padding: 0px;
}}
QPushButton#iconButton:hover {{
    background: #18283A;
    border-color: #34526E;
}}
QPushButton#iconButton:pressed {{
    background: #0E1720;
}}
QPushButton#small {{
    background: #142231;
    border: 1px solid #263D54;
    color: #BFD4E8;
    border-radius: 9px;
    padding: 6px 12px;
    font-size: 12px;
}}
QPushButton#small:hover {{
    background: #1B2F43;
    border-color: #385B7C;
    color: #FFFFFF;
}}
QPushButton#apply {{
    background-color: #16324D;
    border: 1px solid #2C6090;
    color: #B5DCFF;
    border-radius: 9px;
    padding: 6px 14px;
    font-size: 12px;
}}
QPushButton#apply:hover {{
    background: #1F4770;
    color: #FFFFFF;
}}
QPushButton#linkDanger {{
    background: transparent;
    border: none;
    color: #8FA4BA;
    font-size: 12px;
    font-weight: 500;
    padding: 4px 6px;
}}
QPushButton#linkDanger:hover {{
    color: #FF9EA0;
}}
QPushButton#linkButton {{
    background: transparent;
    border: none;
    color: #7FB9F2;
    font-size: 12px;
    font-weight: 500;
    padding: 4px 6px;
}}
QPushButton#linkButton:hover {{
    color: #B5D9FF;
}}

QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px 0px 2px 0px;
}}
QScrollBar::handle:vertical {{
    background: #24374B;
    min-height: 32px;
    border-radius: 4px;
}}
QScrollBar::handle:vertical:hover {{
    background: #36536F;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    width: 0px;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    height: 0px;
}}

QLineEdit {{
    background: #0B131B;
    border: 1px solid #24394E;
    border-radius: 10px;
    padding: 10px 12px;
    color: {C.TEXT};
    font-size: 13px;
}}
QLineEdit:focus {{
    border-color: #3F8FDB;
    background: #0D1721;
}}
QLineEdit::placeholder {{
    color: #5D7288;
}}

QMenu {{
    background-color: #111B26;
    border: 1px solid #2A3F55;
    border-radius: 10px;
    padding: 6px;
    color: #D6E3F0;
}}
QMenu::item {{
    padding: 8px 28px 8px 12px;
    border-radius: 7px;
    background: transparent;
    font-size: 13px;
}}
QMenu::item:selected {{
    background: #1B2E42;
    color: #FFFFFF;
}}
QMenu::item:disabled {{
    color: #5E7389;
}}
QMenu::separator {{
    height: 1px;
    background: #1F3042;
    margin: 5px 8px;
}}
QMenu::icon {{
    padding-left: 6px;
}}

QToolTip {{
    background-color: #182531;
    color: #E9F2FB;
    border: 1px solid #2E465D;
    border-radius: 6px;
    padding: 5px 8px;
    font-size: 12px;
}}

QTableWidget {{
    background: transparent;
    border: none;
    gridline-color: transparent;
    outline: 0;
    color: #CDDBEA;
}}
QTableWidget::item {{
    border: none;
    border-bottom: 1px solid #182533;
    padding: 0px 8px;
}}
QHeaderView::section {{
    background: transparent;
    color: #70859B;
    border: none;
    border-bottom: 1px solid #223345;
    padding: 6px 8px;
    font-size: 11px;
    font-weight: 600;
}}
QPlainTextEdit#capsText {{
    background: transparent;
    border: none;
    color: #B4C7DA;
    font-family: "{FONT_MONO}";
    font-size: 11px;
    selection-background-color: #245C93;
    selection-color: #FFFFFF;
}}
QTableCornerButton::section {{
    background: transparent;
    border: none;
}}
QAbstractScrollArea::corner {{
    background: transparent;
}}
"""
