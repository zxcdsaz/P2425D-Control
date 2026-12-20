"""生成应用图标 assets/app.png 与 assets/app.ico（不依赖 Qt）。"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
S = 1024


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def vertical_gradient(size, top, bottom):
    w, h = size
    arr = np.zeros((h, w, 4), dtype=np.uint8)
    for y in range(h):
        t = y / max(1, h - 1)
        arr[y, :, :3] = lerp(top, bottom, t)
        arr[y, :, 3] = 255
    return Image.fromarray(arr, "RGBA")


def diagonal_gradient(size, c1, c2, c3):
    w, h = size
    y, x = np.mgrid[0:h, 0:w]
    t = (x / w + y / h) / 2.0
    t = np.clip(t, 0, 1)
    out = np.zeros((h, w, 4), dtype=np.uint8)
    for i in range(3):
        a = c1[i] + (c2[i] - c1[i]) * np.clip(t * 2, 0, 1)
        b = c2[i] + (c3[i] - c2[i]) * np.clip(t * 2 - 1, 0, 1)
        out[:, :, i] = np.where(t < 0.5, a, b).astype(np.uint8)
    out[:, :, 3] = 255
    return Image.fromarray(out, "RGBA")


def rounded_mask(size, radius):
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    return mask


def build():
    # 背景圆角方块（带一点玻璃高光）
    margin = 52
    box = S - margin * 2
    bg = diagonal_gradient((box, box), (56, 156, 245), (24, 98, 180), (9, 40, 72))
    mask = rounded_mask((box, box), 224)
    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    canvas.paste(bg, (margin, margin), mask)

    # 左上角柔光
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((80, -40, 720, 520), fill=(120, 200, 255, 85))
    glow = glow.filter(ImageFilter.GaussianBlur(110))
    glow_masked = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    glow_masked.paste(glow, (0, 0), mask.resize((S, S))) if False else None
    # 用遮罩裁剪光晕
    gmask = Image.new("L", (S, S), 0)
    gmask.paste(mask, (margin, margin))
    canvas = Image.composite(Image.alpha_composite(canvas, glow), canvas, gmask)

    d = ImageDraw.Draw(canvas, "RGBA")

    # 外描边
    d.rounded_rectangle((margin, margin, S - margin, S - margin), radius=224, outline=(140, 205, 255, 95), width=6)

    # ---- 显示器机身
    body = (196, 236, 828, 668)
    # 底部投影
    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle((226, 650, 798, 690), radius=24, fill=(2, 10, 20, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(16))
    canvas = Image.alpha_composite(canvas, shadow)
    d = ImageDraw.Draw(canvas, "RGBA")

    # 支架颈与底座
    d.rounded_rectangle((470, 652, 554, 728), radius=14, fill=(228, 240, 252, 235))
    d.rounded_rectangle((356, 720, 668, 770), radius=25, fill=(232, 243, 254, 238))
    d.rounded_rectangle((400, 738, 624, 746), radius=4, fill=(150, 190, 225, 150))

    # 机身外壳
    d.rounded_rectangle(body, radius=52, fill=(6, 17, 30, 255), outline=(236, 245, 255, 240), width=30)

    # 屏幕内容
    sx0, sy0, sx1, sy1 = 246, 286, 778, 602
    screen = diagonal_gradient((sx1 - sx0, sy1 - sy0), (46, 138, 224), (17, 74, 134), (9, 38, 70))
    smask = rounded_mask((sx1 - sx0, sy1 - sy0), 26)
    canvas.paste(screen, (sx0, sy0), smask)
    d = ImageDraw.Draw(canvas, "RGBA")

    # 屏幕内柔光球
    glow2 = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    g2 = ImageDraw.Draw(glow2)
    g2.ellipse((560, 220, 860, 520), fill=(120, 225, 255, 105))
    g2.ellipse((150, 420, 470, 700), fill=(62, 150, 255, 90))
    glow2 = glow2.filter(ImageFilter.GaussianBlur(46))
    g2mask = Image.new("L", (S, S), 0)
    g2mask.paste(smask, (sx0, sy0))
    clipped = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    clipped.paste(glow2, (0, 0), g2mask)
    canvas = Image.alpha_composite(canvas, clipped)
    d = ImageDraw.Draw(canvas, "RGBA")

    # 三条控制滑块
    lines = [
        (376, 760, 0.66, (255, 255, 255)),
        (376, 760, 0.42, (126, 224, 255)),
        (376, 760, 0.78, (255, 214, 138)),
    ]
    ys = (372, 444, 516)
    for (x0, x1, ratio, color), y in zip(lines, ys):
        d.rounded_rectangle((x0, y - 8, x1, y + 8), radius=8, fill=(255, 255, 255, 68))
        kx = x0 + (x1 - x0) * ratio
        active = (int(color[0]), int(color[1]), int(color[2]), 245)
        d.rounded_rectangle((x0, y - 8, kx, y + 8), radius=8, fill=active)
        d.ellipse((kx - 27, y - 27, kx + 27, y + 27), fill=(250, 253, 255, 255))
        d.ellipse((kx - 27, y - 27, kx + 27, y + 27), outline=active, width=9)

    # 高光斜线
    sheen = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sheen)
    shd.polygon([(margin, margin + 360), (margin + 360, margin), (margin + 430, margin), (margin, margin + 430)], fill=(255, 255, 255, 34))
    sm = Image.new("L", (S, S), 0)
    sm.paste(mask, (margin, margin))
    sheen_clip = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sheen_clip.paste(sheen, (0, 0), sm)
    canvas = Image.alpha_composite(canvas, sheen_clip)

    ASSETS.mkdir(parents=True, exist_ok=True)
    png512 = canvas.resize((512, 512), Image.Resampling.LANCZOS)
    png512.save(ASSETS / "app.png")
    canvas.resize((256, 256), Image.Resampling.LANCZOS).save(
        ASSETS / "app.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("wrote", ASSETS / "app.png", ASSETS / "app.ico")


if __name__ == "__main__":
    build()
