"""内联 SVG 图标与应用图标加载（不依赖任何外部图标库）。"""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..resources import asset_path

_STROKE = "none"

_PATHS: dict[str, str] = {
    "overview": (
        '<rect x="3" y="3" width="7.5" height="7.5" rx="2"/>'
        '<rect x="13.5" y="3" width="7.5" height="7.5" rx="2"/>'
        '<rect x="3" y="13.5" width="7.5" height="7.5" rx="2"/>'
        '<rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2"/>'
    ),
    "picture": (
        '<line x1="6" y1="3.5" x2="6" y2="6.4"/><circle cx="6" cy="9" r="2.5"/><line x1="6" y1="11.5" x2="6" y2="20.5"/>'
        '<line x1="12" y1="3.5" x2="12" y2="12.4"/><circle cx="12" cy="15" r="2.5"/><line x1="12" y1="17.5" x2="12" y2="20.5"/>'
        '<line x1="18" y1="3.5" x2="18" y2="4.4"/><circle cx="18" cy="7" r="2.5"/><line x1="18" y1="9.5" x2="18" y2="20.5"/>'
    ),
    "palette": (
        '<path d="M12 3a9 9 0 1 0 0 18h1.7a2.2 2.2 0 0 0 1.6-3.7 2.2 2.2 0 0 1 1.6-3.7H19a2 2 0 0 0 2-2A8.6 8.6 0 0 0 12 3z"/>'
        '<circle cx="8.1" cy="10.4" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="11.6" cy="7.7" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="15.1" cy="9.2" r="1" fill="{color}" stroke="none"/>'
        '<circle cx="7.9" cy="14.2" r="1" fill="{color}" stroke="none"/>'
    ),
    "scenes": (
        '<path d="M11 3l1.9 5.4L18.3 10.3l-5.4 1.9L11 17.6l-1.9-5.4L3.7 10.3l5.4-1.9z"/>'
        '<path d="M18.2 14.6l.9 2.4 2.4.9-2.4.9-.9 2.4-.9-2.4-2.4-.9 2.4-.9z"/>'
    ),
    "input": (
        '<path d="M9 2.5v6"/><path d="M15 2.5v6"/>'
        '<path d="M6 8.5h12v3.8a6 6 0 0 1-6 6 6 6 0 0 1-6-6z"/>'
        '<path d="M12 18.3v3.2"/>'
    ),
    "diagnostics": '<path d="M3 12h3.8l2.5-6.2 5 12.4 2.6-6.2H21"/>',
    "sun": (
        '<circle cx="12" cy="12" r="4"/>'
        '<line x1="12" y1="2.5" x2="12" y2="5"/><line x1="12" y1="19" x2="12" y2="21.5"/>'
        '<line x1="2.5" y1="12" x2="5" y2="12"/><line x1="19" y1="12" x2="21.5" y2="12"/>'
        '<line x1="5.3" y1="5.3" x2="7.1" y2="7.1"/><line x1="16.9" y1="16.9" x2="18.7" y2="18.7"/>'
        '<line x1="18.7" y1="5.3" x2="16.9" y2="7.1"/><line x1="7.1" y1="16.9" x2="5.3" y2="18.7"/>'
    ),
    "contrast": (
        '<circle cx="12" cy="12" r="8.6"/>'
        '<path d="M12 3.4a8.6 8.6 0 0 1 0 17.2z" fill="{color}" stroke="none"/>'
    ),
    "sharpness": '<path d="M12 2.8l2.7 6.5 6.5 2.7-6.5 2.7L12 21.2 9.3 14.7 2.8 12l6.5-2.7z"/>',
    "droplet": '<path d="M12 3.2c3.4 4 6 7 6 10.3a6 6 0 0 1-12 0C6 10.2 8.6 7.2 12 3.2z"/>',
    "refresh": (
        '<path d="M20 11.2a8.1 8.1 0 1 0-2.4 6.1"/>'
        '<path d="M20 4.6v6.6h-6.6"/>'
    ),
    "rotate-ccw": (
        '<path d="M4 11.2a8.1 8.1 0 1 1 2.4 6.1"/>'
        '<path d="M4 4.6v6.6h6.6"/>'
    ),
    "monitor": '<rect x="2.5" y="4" width="19" height="12.5" rx="2.2"/><path d="M8 20.5h8"/><path d="M12 16.5v4"/>',
    "dp": '<path d="M5 8h14v7.4l-2.6 1.6h-8.8L5 15.4z"/><path d="M8.6 11.6h6.8"/>',
    "hdmi": '<path d="M4 7h16v7.2l-3 3H7l-3-3z"/><path d="M8 11v3"/><path d="M12 11v3"/><path d="M16 11v3"/>',
    "usbc": '<rect x="3" y="8" width="18" height="8" rx="4"/><path d="M8 12h8"/>',
    "vga": '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h10"/><path d="M7 14h10"/>',
    "check": '<path d="M5 12.6l4.2 4.2L19 7"/>',
    "chevron-down": '<path d="M6 9l6 6 6-6"/>',
    "chevron-right": '<path d="M9 6l6 6-6 6"/>',
    "arrow-right": '<path d="M4.5 12h15"/><path d="M13.5 6l6 6-6 6"/>',
    "plus": '<path d="M12 5v14"/><path d="M5 12h14"/>',
    "trash": '<path d="M4 7h16"/><path d="M9.2 7V4h5.6v3"/><path d="M6.5 7l1 13h9l1-13"/><path d="M10 11v5.5"/><path d="M14 11v5.5"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2.2"/><path d="M5 15V6.2A2.2 2.2 0 0 1 7.2 4H16"/>',
    "download": '<path d="M12 4v11"/><path d="M7.5 10.5L12 15l4.5-4.5"/><path d="M5 19.5h14"/>',
    "info": '<circle cx="12" cy="12" r="8.8"/><path d="M12 11v5.4"/><circle cx="12" cy="7.9" r="0.95" fill="{color}" stroke="none"/>',
    "alert": '<path d="M12 3.8L21 19.5H3z"/><path d="M12 10v4.6"/><circle cx="12" cy="17" r="0.95" fill="{color}" stroke="none"/>',
    "power": '<path d="M12 3v9"/><path d="M6.3 6.8a8 8 0 1 0 11.4 0"/>',
    "moon": '<path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11z"/>',
    "book": (
        '<path d="M4 19.5V6.2A3.2 3.2 0 0 1 7.2 3H20v16.3H7.2A3.2 3.2 0 0 0 4 22.5"/>'
        '<path d="M7.2 16.5H20"/><path d="M8.2 7.5h7.6"/><path d="M8.2 11h5.4"/>'
    ),
    "film": (
        '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M8 4.5v15"/><path d="M16 4.5v15"/>'
        '<path d="M3 9.5h5"/><path d="M3 14.5h5"/><path d="M16 9.5h5"/><path d="M16 14.5h5"/>'
    ),
    "bookmark": '<path d="M6.5 4h11v17l-5.5-4-5.5 4z"/>',
    "x": '<path d="M6 6l12 12"/><path d="M18 6L6 18"/>',
    "clock": '<circle cx="12" cy="12" r="8.6"/><path d="M12 7.2V12l3.2 2.1"/>',
    "gauge": '<path d="M4.5 17.5a8.5 8.5 0 1 1 15 0"/><path d="M12 13l4-4"/><circle cx="12" cy="13.4" r="1.4" fill="{color}" stroke="none"/>',
    "layers": '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 12.5l9 5 9-5"/><path d="M3 16.8l9 5 9-5"/>',
    "spark": '<path d="M12 3l1.8 5.5L19 10.3l-5.2 1.8L12 17.6l-1.8-5.5L5 10.3l5.2-1.8z"/>',
    "save": '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v5h7V4"/><path d="M8 20v-6h8v6"/>',
    "pin": '<path d="M9 3h6l-1 6 4 3v2H6v-2l4-3z"/><path d="M12 14v7"/>',
    "more": (
        '<circle cx="5" cy="12" r="1.7" fill="{color}" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.7" fill="{color}" stroke="none"/>'
        '<circle cx="19" cy="12" r="1.7" fill="{color}" stroke="none"/>'
    ),
}


def icon_svg(name: str, color: str, stroke_width: float = 1.8) -> str:
    body = _PATHS.get(name, _PATHS["info"]).replace("{color}", color)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="{stroke_width}" stroke-linecap="round" '
        f'stroke-linejoin="round">{body}</svg>'
    )


@lru_cache(maxsize=512)
def svg_pixmap(name: str, color: str, size: int = 20, dpr: float = 2.0) -> QPixmap:
    """把内联 SVG 渲染为高 DPI 的 QPixmap。"""
    pixel = max(1, int(round(size * dpr)))
    pixmap = QPixmap(pixel, pixel)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(icon_svg(name, color).encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, pixel, pixel))
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


@lru_cache(maxsize=256)
def svg_icon(name: str, color: str, size: int = 20, active_color: str | None = None) -> QIcon:
    icon = QIcon()
    icon.addPixmap(svg_pixmap(name, color, size, 2.0), QIcon.Mode.Normal, QIcon.State.Off)
    if active_color:
        icon.addPixmap(svg_pixmap(name, active_color, size, 2.0), QIcon.Mode.Normal, QIcon.State.On)
        icon.addPixmap(svg_pixmap(name, active_color, size, 2.0), QIcon.Mode.Active, QIcon.State.On)
    icon.addPixmap(svg_pixmap(name, "#56677A", size, 2.0), QIcon.Mode.Disabled, QIcon.State.Off)
    return icon


def _fallback_app_pixmap(pixel: int) -> QPixmap:
    pixmap = QPixmap(pixel, pixel)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = QRectF(0, 0, pixel, pixel)
    grad = QLinearGradient(0, 0, pixel, pixel)
    grad.setColorAt(0.0, QColor("#1E6FC4"))
    grad.setColorAt(1.0, QColor("#0B2742"))
    path = QPainterPath()
    path.addRoundedRect(rect.adjusted(pixel * 0.04, pixel * 0.04, -pixel * 0.04, -pixel * 0.04), pixel * 0.24, pixel * 0.24)
    p.fillPath(path, grad)
    renderer = QSvgRenderer(QByteArray(icon_svg("monitor", "#FFFFFF", 2.0).encode("utf-8")))
    renderer.render(p, QRectF(pixel * 0.2, pixel * 0.2, pixel * 0.6, pixel * 0.6))
    p.end()
    return pixmap


@lru_cache(maxsize=32)
def app_pixmap(size: int = 64, dpr: float = 2.0) -> QPixmap:
    pixel = max(1, int(round(size * dpr)))
    path = asset_path("app.png")
    if path.exists():
        source = QPixmap(str(path))
    else:
        source = _fallback_app_pixmap(512)
    scaled = source.scaled(pixel, pixel, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    scaled.setDevicePixelRatio(dpr)
    return scaled


def app_icon() -> QIcon:
    icon = QIcon()
    path = asset_path("app.ico")
    if path.exists():
        icon.addFile(str(path))
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(app_pixmap(size, 1.0))
    return icon
