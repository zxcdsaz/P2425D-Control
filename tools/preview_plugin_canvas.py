"""把插件脚本输出的画布 JSON 用 Qt 近似渲染成 PNG，用于设计检查（不依赖岛仔宿主）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication

TOKENS = {
    "$bg": "#0C1620",
    "$card": "#101B27",
    "$track": "#1E3042",
    "$text": "#EEF5FC",
    "$muted": "#8CA1B8",
    "$dim": "#5F7389",
    "$accent": "#4DA3FF",
    "$page": "#111B26",
}

app = QApplication.instance() or QApplication(sys.argv)


def color(value) -> QColor:
    if isinstance(value, str):
        return QColor(TOKENS.get(value, value))
    return QColor("#FFFFFF")


def make_grad(value):
    (x1, y1), (x2, y2) = value["linear"]
    g = QLinearGradient(QPointF(x1, y1), QPointF(x2, y2))
    for pos, c in value["stops"]:
        g.setColorAt(pos, QColor(TOKENS.get(c, c)))
    return g


def font(size: float, weight: int) -> QFont:
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(max(1, int(round(size))))
    f.setWeight(QFont.Weight(int(weight)))
    return f


def draw_node(p: QPainter, n: dict) -> None:
    p.save()
    p.setOpacity(p.opacity() * float(n.get("opacity", 1)))
    fill, stroke = n.get("fill"), n.get("stroke")
    pen_w = float(n.get("width", 1))
    if "rect" in n:
        x, y, w, h = n["rect"]
        r = n.get("r", 0)
        if isinstance(r, list):
            r = r[0]
        path = QPainterPath()
        path.addRoundedRect(QRectF(x, y, w, h), float(r), float(r))
        if fill is not None:
            if isinstance(fill, dict):
                p.fillPath(path, make_grad(fill))
            else:
                p.fillPath(path, color(fill))
        if stroke is not None:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(color(stroke), pen_w))
            p.drawPath(path)
    elif "circle" in n:
        cx, cy, r = n["circle"]
        p.setBrush(color(fill) if fill is not None else Qt.BrushStyle.NoBrush)
        p.setPen(QPen(color(stroke), pen_w) if stroke is not None else Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, cy), r, r)
    elif "line" in n:
        x1, y1, x2, y2 = n["line"]
        pen = QPen(color(stroke or fill or "$text"), pen_w)
        if n.get("cap") == "round":
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    elif "text" in n:
        x, y = n["at"]
        f = font(float(n.get("size", 14)), int(n.get("weight", 400)))
        p.setFont(f)
        fm = p.fontMetrics()
        text = str(n["text"])
        max_w = n.get("max_width")
        if max_w is not None:
            text = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(max_w))
        asc, desc = fm.ascent(), fm.descent()
        align = n.get("align", "left")
        p.setPen(color(fill if fill is not None else n.get("color", "$text")))
        if align == "center":
            width = float(max_w or 200)
            p.drawText(QRectF(x - width / 2, y - asc, width, asc + desc), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, text)
        elif align == "right":
            width = float(max_w or 200)
            p.drawText(QRectF(x - width, y - asc, width, asc + desc), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, text)
        elif max_w is not None:
            p.drawText(QRectF(x, y - asc, float(max_w), asc + desc), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop, text)
        else:
            p.drawText(QPointF(x, y), text)
    elif "group" in n:
        for child in n["group"]:
            draw_node(p, child)
    p.restore()


def render_output(data: dict, out_path: Path, page_bg: str = "#111B26") -> None:
    canvas = data["canvas"]
    width, height = 387, float(canvas["height"])
    scale = 3.0
    img = QImage(int(width * scale), int(height * scale), QImage.Format.Format_ARGB32)
    img.setDevicePixelRatio(scale)
    img.fill(QColor(page_bg))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    for n in canvas["nodes"]:
        draw_node(p, n)
    p.end()
    img.save(str(out_path))


def main() -> None:
    folder = Path(sys.argv[1])
    out_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else folder / "png"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in ["online", "boundaries", "pending", "receipt", "night", "offline", "unconfigured"]:
        src = folder / f"{name}.json"
        if not src.exists():
            continue
        data = json.loads(src.read_text(encoding="utf-8"))
        out = out_dir / f"plugin_{name}.png"
        render_output(data, out)
        print("rendered", out)


if __name__ == "__main__":
    main()
