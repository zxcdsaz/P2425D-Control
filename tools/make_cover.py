"""生成岛仔插件封面 daozai-plugin/cover.png（16:9，<256 KiB）。"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "daozai-plugin" / "cover.png"
S = 2  # 超采样
W, H = 1280 * S, 720 * S

FONT_DIR = Path(r"C:\Windows\Fonts")


def font(name_candidates, size, weight="normal"):
    for name in name_candidates:
        p = FONT_DIR / name
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size * S)
            except Exception:
                continue
    return ImageFont.load_default()


def ui(size, bold=False):
    return font(["msyhbd.ttc", "msyh.ttc", "simhei.ttf"] if bold else ["msyh.ttc", "simhei.ttf"], size)


def num(size, bold=True):
    return font(["bahnschrift.ttf", "segoeuib.ttf", "arialbd.ttf"] if bold else ["bahnschrift.ttf", "segoeui.ttf", "arial.ttf"], size)


def rr(draw, box, radius, fill=None, outline=None, width=1):
    x0, y0, x1, y1 = [int(v * S) for v in box]
    draw.rounded_rectangle((x0, y0, x1, y1), radius=int(radius * S), fill=fill, outline=outline, width=max(1, int(width * S)))


def text(draw, xy, s, f, fill, anchor="la"):
    draw.text((int(xy[0] * S), int(xy[1] * S)), s, font=f, fill=fill, anchor=anchor)


def background():
    base = Image.new("RGB", (W, H), "#091320")
    # 垂直渐变
    top = (8, 16, 28)
    bottom = (9, 27, 43)
    grad = Image.new("RGB", (W, H))
    px = grad.load()
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = c
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((int(420 * S), int(-260 * S), int(1460 * S), int(560 * S)), fill=(45, 133, 235, 110))
    gd.ellipse((int(820 * S), int(300 * S), int(1650 * S), int(1050 * S)), fill=(31, 190, 171, 70))
    gd.ellipse((int(-280 * S), int(360 * S), int(480 * S), int(1100 * S)), fill=(30, 85, 150, 60))
    glow = glow.filter(ImageFilter.GaussianBlur(95 * S))
    base = Image.alpha_composite(base.convert("RGBA"), glow)
    return base


def main():
    img = background()
    d = ImageDraw.Draw(img, "RGBA")

    # 细网格 / 装饰线
    for i in range(1, 9):
        y = 60 + i * 70
        d.line((0, y * S, W, y * S), fill=(120, 170, 220, 10), width=S)

    # ---------------- 左侧文案
    text(d, (72, 102), "岛仔插件", ui(19, True), "#6FA9E0")
    text(d, (72 + d.textlength("岛仔插件", font=ui(19, True)) / S + 14, 102), "DAOZAI PLUGIN", num(19, True), "#6FA9E0")
    text(d, (70, 144), "P2425D 显示控制", ui(66, True), "#F4F9FE")
    d.line((72 * S, 248 * S, 132 * S, 248 * S), fill="#4DA3FF", width=5 * S)
    text(d, (72, 272), "亮度 · 对比度 · 锐度 · 色彩预设 · 一键场景", ui(27, True), "#C9DBEE")
    text(d, (72, 324), "在岛仔页面里直接调整 Dell P2425D，", ui(21), "#8FA7BF")
    text(d, (72, 358), "本机回环桥接，数值全部来自显示器回读。", ui(21), "#8FA7BF")

    # 功能小胶囊
    chips = [("DDC/CI 本机桥接", "#4DA3FF"), ("127.0.0.1:39779", "#35D0BA"), ("常驻岛体显示", "#F4B65E")]
    x = 72
    for label, color in chips:
        f = ui(17, True)
        tw = d.textlength(label, font=f) / S
        w = tw + 46
        rr(d, (x, 418, x + w, 460), 21, fill=(255, 255, 255, 14), outline=_rgba(color, 120), width=1.4)
        d.ellipse(((x + 15) * S, 435 * S, (x + 22) * S, 442 * S), fill=color)
        text(d, (x + 31, 428), label, f, "#D9E8F6")
        x += w + 12

    # 左下角：应用图标 + 说明
    icon_path = ROOT / "assets" / "app.png"
    if icon_path.exists():
        icon = Image.open(icon_path).convert("RGBA").resize((82 * S, 82 * S), Image.Resampling.LANCZOS)
        img.alpha_composite(icon, (66 * S, 558 * S))
    text(d, (166, 574), "P2425D 控制中心", ui(23, True), "#EAF3FC")
    text(d, (166, 608), "桌面控制中心同时充当岛仔的本机桥接服务", ui(17), "#7F97AF")

    # ---------------- 右侧：插件页面示意面板
    px0, py0, px1, py1 = 770, 82, 1222, 642
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((px0 * S, (py0 + 24) * S, px1 * S, (py1 + 24) * S), radius=34 * S, fill=(0, 0, 0, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(30 * S))
    img = Image.alpha_composite(img, shadow)
    d = ImageDraw.Draw(img, "RGBA")
    rr(d, (px0, py0, px1, py1), 30, fill=(13, 24, 37, 242), outline="#2B4B6A", width=1.6)

    # 顶部标题
    text(d, (px0 + 28, py0 + 24), "P2425D 显示控制", ui(21, True), "#F0F7FD")
    rr(d, (px1 - 120, py0 + 22, px1 - 26, py0 + 54), 16, fill=(24, 42, 60, 255), outline="#2D4863", width=1.2)
    d.ellipse(((px1 - 108) * S, (py0 + 32) * S, (px1 - 100) * S, (py0 + 40) * S), fill="#3ED598")
    text(d, (px1 - 92, py0 + 27), "DDC 在线", ui(14.5, True), "#DCEAF7")
    d.line(((px0 + 26) * S, (py0 + 72) * S, (px1 - 26) * S, (py0 + 72) * S), fill="#1D3348", width=S)

    inner_x = px0 + 26
    inner_w = (px1 - 26) - inner_x

    # 小显示器插画
    bx, by = inner_x, py0 + 90
    rr(d, (bx, by, bx + 62, by + 42), 8, fill="#0B1623", outline="#B9D2EA", width=1.6)
    rr(d, (bx + 6, by + 6, bx + 56, by + 35), 4, fill="#2E7BC4")
    d.line(((bx + 12) * S, (by + 16) * S, (bx + 36) * S, (by + 16) * S), fill=(255, 255, 255, 200), width=3 * S)
    d.line(((bx + 12) * S, (by + 23) * S, (bx + 27) * S, (by + 23) * S), fill=(255, 255, 255, 120), width=3 * S)
    rr(d, (bx + 23, by + 42, bx + 39, by + 47), 2, fill="#C3D6EA")
    rr(d, (bx + 14, by + 47, bx + 48, by + 51), 2, fill="#9FB9D4")
    text(d, (bx + 78, by + 2), "DELL P2425D", num(23, True), "#F2F8FD")
    text(d, (bx + 78, by + 30), "2560×1440 · HDMI · 标准", ui(14), "#8198B0")

    # 三行控制条
    rows = [
        ("亮度", "70%", 0.70, "#F4B65E"),
        ("对比度", "59%", 0.48, "#4DA3FF"),
        ("锐度", "50", 0.50, "#35D0BA"),
    ]
    ry = py0 + 160
    for name, val, pct, color in rows:
        rr(d, (inner_x, ry, inner_x + inner_w, ry + 58), 14, fill="#101C2A", outline="#1D3145", width=1.2)
        rr(d, (inner_x + 16, ry + 15, inner_x + 19.5, ry + 43), 2, fill=color)
        text(d, (inner_x + 28, ry + 12), name, ui(15.5, True), "#DCE9F5")
        text(d, (inner_x + 104, ry + 9), val, num(24, True), color)
        # 进度条
        tx0, tx1, ty = inner_x + 28, inner_x + inner_w - 110, ry + 45
        rr(d, (tx0, ty, tx1, ty + 5), 2.5, fill="#22364A")
        rr(d, (tx0, ty, tx0 + (tx1 - tx0) * pct, ty + 5), 2.5, fill=color)
        kx = tx0 + (tx1 - tx0) * pct
        d.ellipse(((kx - 5) * S, (ty - 2.5) * S, (kx + 5) * S, (ty + 7.5) * S), fill="#F5FAFE", outline=color, width=2 * S)
        # + - 按钮
        for j, sym in enumerate(("−", "+")):
            ax = inner_x + inner_w - 94 + j * 44
            rr(d, (ax, ry + 11, ax + 38, ry + 47), 10, fill="#1A2C3F", outline="#28425A", width=1)
            text(d, (ax + 19, ry + 11), sym, ui(22, True), "#C9DCED", anchor="ma")
        ry += 65

    # 色彩预设 chips
    text(d, (inner_x + 2, ry + 6), "色彩预设", ui(12.5, True), "#8198B0")
    text(d, (inner_x + inner_w - 2, ry + 6), "点按切换", ui(12), "#61788F", anchor="ra")
    presets = [("标准", "#4DA3FF", True), ("电影", "#FFA45C", False), ("游戏", "#E36BFF", False),
               ("暖色", "#FFB55C", False), ("冷色", "#7AD7FF", False), ("自定义", "#B48BFF", False)]
    cw = (inner_w - 5 * 5) / 6
    cy = ry + 28
    for i, (label, color, sel) in enumerate(presets):
        cx = inner_x + i * (cw + 5)
        rr(d, (cx, cy, cx + cw, cy + 34), 10, fill=color if sel else "#182A3C", outline=color if sel else "#23394E", width=1.2)
        d.ellipse(((cx + 8) * S, (cy + 15) * S, (cx + 13) * S, (cy + 20) * S), fill="#0A1622" if sel else color)
        text(d, (cx + cw / 2 + 5, cy + 6.5), label, ui(12.5, sel), "#0A1622" if sel else "#C6D8E9", anchor="ma")

    # 一键场景
    text(d, (inner_x + 2, cy + 48), "一键场景", ui(12.5, True), "#8198B0")
    text(d, (inner_x + inner_w - 2, cy + 48), "整组写入", ui(12), "#61788F", anchor="ra")
    scenes = [("日间办公", "#F4B65E"), ("阅读时光", "#3ED598"), ("影音之夜", "#B48BFF"), ("深夜护眼", "#7AD7FF")]
    sw = (inner_w - 3 * 7) / 4
    sy = cy + 70
    for i, (label, color) in enumerate(scenes):
        sx = inner_x + i * (sw + 7)
        rr(d, (sx, sy, sx + sw, sy + 34), 10, fill="#182A3C", outline="#23394E", width=1.2)
        d.ellipse(((sx + 12) * S, (sy + 14) * S, (sx + 19) * S, (sy + 21) * S), fill=color)
        text(d, (sx + 25, sy + 6.5), label, ui(12.5, True), "#C6D8E9")

    # 面板底部状态行
    text(d, (inner_x + 2, sy + 46), "亮度已调整为 70% · 全部读数来自显示器回读", ui(12), "#7188A0")

    final = img.convert("RGB").resize((960, 540), Image.Resampling.LANCZOS)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    final.save(OUT, format="PNG", optimize=True)
    print("wrote", OUT, OUT.stat().st_size, "bytes")


def _rgba(hex_color, alpha):
    c = hex_color.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)


if __name__ == "__main__":
    main()
