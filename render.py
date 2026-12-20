"""Sıralamayı PNG resme çevirir."""

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).parent / "assets"

WIDTH = 900
BG = (11, 11, 15)
CARD = (22, 22, 30)
WHITE = (245, 245, 250)
MUTED = (155, 155, 172)
RED = (229, 45, 45)
GOLD = (255, 200, 60)
SILVER = (198, 205, 218)
BRONZE = (210, 132, 82)
RANK_COLORS = [GOLD, SILVER, BRONZE]


def _font(size, bold=False):
    name = "Poppins-Bold.ttf" if bold else "Poppins-Regular.ttf"
    path = ASSETS / name
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default(size=size)


def _fit(draw, text, font, max_width):
    if draw.textlength(text, font=font) <= max_width:
        return text
    while text and draw.textlength(text + "…", font=font) > max_width:
        text = text[:-1]
    return text + "…"


def _avatar_circle(img, avatar_bytes, size, xy, fallback_letter, fallback_color):
    x, y = xy
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    pasted = False
    if avatar_bytes:
        try:
            av = Image.open(io.BytesIO(avatar_bytes)).convert("RGBA").resize((size, size), Image.LANCZOS)
            img.paste(av, (x, y), mask)
            pasted = True
        except Exception:
            pasted = False
    if not pasted:
        d = ImageDraw.Draw(img)
        d.ellipse((x, y, x + size - 1, y + size - 1), fill=fallback_color)
        f = _font(int(size * 0.45), bold=True)
        d.text((x + size / 2, y + size / 2), fallback_letter, font=f, fill=WHITE, anchor="mm")
    # ince çerçeve
    d = ImageDraw.Draw(img)
    d.ellipse((x, y, x + size - 1, y + size - 1), outline=(255, 255, 255, 60), width=2)


def _format_gold(amount):
    return f"{int(amount):,}".replace(",", ".")


def leaderboard_image(rows):
    """rows: [{"rank": 1, "name": "Ali", "gold": 1200, "avatar": bytes|None}, ...]

    PNG baytlarını döndürür.
    """
    top_h = 150
    row_h = 88
    gap = 10
    pad = 26
    pad_bottom = 36
    count = max(len(rows), 1)
    height = top_h + count * (row_h + gap) - gap + pad_bottom

    img = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(img)

    # Üstte kırmızı parıltı
    glow = Image.new("RGB", (WIDTH, top_h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for y in range(top_h):
        t = (1 - y / top_h) ** 2
        gd.line([(0, y), (WIDTH, y)], fill=(int(105 * t), int(10 * t), int(14 * t)))
    img.paste(glow, (0, 0))

    # Başlık
    title_font = _font(52, bold=True)
    sub_font = _font(20)
    draw.text((WIDTH / 2, 54), "ABBYS SMP", font=title_font, fill=WHITE, anchor="mm")
    draw.text((WIDTH / 2, 104), "ALTIN SIRALAMASI", font=sub_font, fill=RED, anchor="mm")
    draw.line([(pad, top_h - 6), (WIDTH - pad, top_h - 6)], fill=(60, 18, 22), width=2)

    name_font = _font(28, bold=True)
    gold_font = _font(27, bold=True)
    rank_font = _font(26, bold=True)
    tiny_font = _font(17)

    y = top_h
    for row in rows:
        rank = row["rank"]
        color = RANK_COLORS[rank - 1] if rank <= 3 else RED
        x0, x1 = pad, WIDTH - pad
        draw.rounded_rectangle((x0, y, x1, y + row_h), radius=20, fill=CARD)
        # Sol renk şeridi
        draw.rounded_rectangle((x0, y, x0 + 10, y + row_h), radius=5, fill=color)
        # Sıra numarası
        draw.text((x0 + 52, y + row_h / 2), str(rank), font=rank_font, fill=color, anchor="mm")
        # Avatar
        av_size = 58
        _avatar_circle(
            img,
            row.get("avatar"),
            av_size,
            (x0 + 84, y + (row_h - av_size) // 2),
            row["name"][:1].upper() if row["name"] else "?",
            (70, 22, 26),
        )
        # İsim
        gold_text = f"{_format_gold(row['gold'])} altın"
        gold_w = draw.textlength(gold_text, font=gold_font)
        name_x = x0 + 160
        max_name_w = x1 - 26 - gold_w - 20 - name_x
        name = _fit(draw, row["name"], name_font, max_name_w)
        draw.text((name_x, y + row_h / 2), name, font=name_font, fill=WHITE, anchor="lm")
        draw.text((x1 - 26, y + row_h / 2), gold_text, font=gold_font, fill=GOLD, anchor="rm")
        y += row_h + gap

    draw.text((WIDTH - pad, height - 8), "Abbys SMP", font=tiny_font, fill=MUTED, anchor="rb")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()
