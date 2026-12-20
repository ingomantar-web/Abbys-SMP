"""Bot avatar ve banner resimlerini üretir (assets/avatar.png, assets/banner.png)."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ASSETS = Path(__file__).parent


def gradient(size, top, bottom):
    w, h = size
    img = Image.new("RGB", size, top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(h - 1, 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return img


def make_avatar():
    S = 512
    img = gradient((S, S), (16, 28, 64), (6, 10, 26))
    d = ImageDraw.Draw(img)

    # Parlama
    glow = Image.new("RGB", (S, S), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((60, 40, S - 60, S - 120), fill=(40, 60, 140))
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    img = Image.blend(img, Image.blend(img, glow, 0.45), 0.55)
    d = ImageDraw.Draw(img)

    # Altın halka
    d.ellipse((26, 26, S - 26, S - 26), outline=(255, 200, 60), width=10)
    d.ellipse((46, 46, S - 46, S - 46), outline=(200, 150, 40), width=3)

    # Kalkan
    cx = S // 2
    shield = [
        (cx, 104),
        (cx + 108, 142),
        (cx + 108, 262),
        (cx + 84, 330),
        (cx, 392),
        (cx - 84, 330),
        (cx - 108, 262),
        (cx - 108, 142),
    ]
    d.polygon(shield, fill=(245, 247, 252), outline=(255, 200, 60))
    d.line(shield + [shield[0]], fill=(255, 200, 60), width=8, joint="curve")
    inner = [
        (cx, 132),
        (cx + 84, 162),
        (cx + 84, 256),
        (cx + 64, 312),
        (cx, 360),
        (cx - 64, 312),
        (cx - 84, 256),
        (cx - 84, 162),
    ]
    d.polygon(inner, fill=(18, 36, 92))

    # Taç
    crown = [(cx - 62, 110), (cx - 70, 62), (cx - 32, 86), (cx, 48), (cx + 32, 86), (cx + 70, 62), (cx + 62, 110)]
    d.polygon(crown, fill=(255, 200, 60))
    for px, py in ((cx - 70, 58), (cx, 42), (cx + 70, 58)):
        d.ellipse((px - 9, py - 9, px + 9, py + 9), fill=(255, 225, 120))
    d.rectangle((cx - 62, 104, cx + 62, 118), fill=(214, 160, 35))

    # Futbol topu
    r = 52
    cy = 238
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255), outline=(15, 20, 35), width=5)
    # merkez beşgen
    import math

    pent = []
    for i in range(5):
        a = math.radians(-90 + i * 72)
        pent.append((cx + 22 * math.cos(a), cy + 22 * math.sin(a)))
    d.polygon(pent, fill=(15, 20, 35))
    for i in range(5):
        a = math.radians(-90 + i * 72)
        px, py = cx + 47 * math.cos(a), cy + 47 * math.sin(a)
        d.ellipse((px - 9, py - 9, px + 9, py + 9), fill=(15, 20, 35))
    for i in range(5):
        a1 = math.radians(-90 + i * 72)
        a2 = math.radians(-90 + i * 72 + 36)
        x1, y1 = cx + 21 * math.cos(a1), cy + 21 * math.sin(a1)
        x2, y2 = cx + 40 * math.cos(a2), cy + 40 * math.sin(a2)
        d.line((x1, y1, x2, y2), fill=(15, 20, 35), width=4)

    # Yıldızlar
    for i, off in enumerate((-70, 0, 70)):
        sx, sy = cx + off, 338
        star = []
        for k in range(10):
            ang = math.radians(-90 + k * 36)
            rr = 13 if k % 2 == 0 else 6
            star.append((sx + rr * math.cos(ang), sy + rr * math.sin(ang)))
        d.polygon(star, fill=(255, 200, 60))

    img.save(ASSETS / "avatar.png")


def make_banner(src):
    img = Image.open(src).convert("RGB")
    target = (960, 540)
    tr = target[1] / target[0]
    w, h = img.size
    if w / h > 1 / tr:
        nw = int(h / tr)
        img = img.crop(((w - nw) // 2, 0, (w + nw) // 2, h))
    else:
        nh = int(w * tr)
        img = img.crop((0, (h - nh) // 2, w, (h + nh) // 2))
    img = img.resize(target, Image.LANCZOS)
    # Kenarlara hafif karartma
    overlay = Image.new("RGBA", target, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for x in range(160):
        a = int(150 * (1 - x / 160))
        od.line([(x, 0), (x, target[1])], fill=(4, 8, 22, a))
        od.line([(target[0] - 1 - x, 0), (target[0] - 1 - x, target[1])], fill=(4, 8, 22, a))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    img.save(ASSETS / "banner.png")


if __name__ == "__main__":
    make_avatar()
    make_banner("/tmp/banner_src.jpg")
    print("hazir")
