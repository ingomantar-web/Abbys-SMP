"""Komut cevaplarını ve sıralamayı PNG resme çevirir."""

import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS = Path(__file__).parent / "assets"

WIDTH = 900
PAD = 26
CARD_PAD = 24
FIELD_ROW_H = 92
BG = (11, 11, 15)
CARD = (22, 22, 30)
WHITE = (245, 245, 250)
MUTED = (155, 155, 172)
RED = (229, 45, 45)
GOLD = (255, 200, 60)
SILVER = (198, 205, 218)
BRONZE = (210, 132, 82)
RANK_COLORS = [GOLD, SILVER, BRONZE]

ACCENTS = {
    "blue": (88, 101, 242),
    "red": (229, 45, 45),
    "green": (46, 204, 113),
    "gold": (255, 200, 60),
    "purple": (155, 89, 182),
}

# Poppins yazı tipinde emoji yok; resimde kutu çıkmasın diye emojileri sileriz.
EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u23FF\u2460-\u24FF"
    "\u2600-\u27BF\u2B00-\u2BFF\uFE0E\uFE0F\u200D\u20E3]"
)


def _clean(text):
    return re.sub(r"[ \t]+", " ", EMOJI_RE.sub("", str(text))).strip()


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


def _wrap(draw, text, font, max_width):
    lines = []
    for para in text.split("\n"):
        if not para.strip():
            lines.append("")
            continue
        cur = ""
        for word in para.split(" "):
            candidate = word if not cur else cur + " " + word
            if draw.textlength(candidate, font=font) <= max_width:
                cur = candidate
                continue
            if cur:
                lines.append(cur)
                cur = ""
            while draw.textlength(word, font=font) > max_width and len(word) > 1:
                cut = len(word) - 1
                while cut > 1 and draw.textlength(word[:cut], font=font) > max_width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            cur = word
        lines.append(cur)
    return lines


def _header(img, draw, top_h, accent_rgb, title, subtitle=None):
    glow = Image.new("RGB", (WIDTH, top_h), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    r, g, b = accent_rgb
    for y in range(top_h):
        t = (1 - y / top_h) ** 2
        gd.line([(0, y), (WIDTH, y)], fill=(int(r * 0.42 * t), int(g * 0.42 * t), int(b * 0.42 * t)))
    img.paste(glow, (0, 0))

    size = 42
    title_font = _font(size, bold=True)
    while draw.textlength(title, font=title_font) > WIDTH - 2 * PAD and size > 20:
        size -= 2
        title_font = _font(size, bold=True)
    if subtitle:
        draw.text((WIDTH / 2, 48), title, font=title_font, fill=WHITE, anchor="mm")
        draw.text((WIDTH / 2, 94), subtitle, font=_font(18), fill=accent_rgb, anchor="mm")
    else:
        draw.text((WIDTH / 2, top_h / 2 - 2), title, font=title_font, fill=WHITE, anchor="mm")
    draw.line([(PAD, top_h - 4), (WIDTH - PAD, top_h - 4)], fill=(60, 24, 30), width=2)


def card_image(title, blocks, accent="blue", subtitle="ABBYS FC", footer="Abbys FC • /yardim"):
    """Genel kart resmi döndürür (PNG baytları).

    blocks:
      ("text", "çok satırlı yazı")
      ("fields", [("Etiket", "Değer"), ...])  -> iki sütunlu kutu
    """
    accent_rgb = ACCENTS.get(accent, ACCENTS["blue"])
    title = _clean(title) or "Abbys SMP"
    subtitle = _clean(subtitle) if subtitle else None
    footer = _clean(footer) if footer else None

    body_font = _font(25)
    label_font = _font(16)
    value_font = _font(26, bold=True)
    foot_font = _font(15)

    measure = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    box = measure.textbbox((0, 0), "AgyÇŞ", font=body_font)
    line_h = (box[3] - box[1]) + 12

    inner_x = PAD + CARD_PAD
    inner_w = WIDTH - 2 * inner_x
    top_h = 128 if subtitle else 104
    gap = 14
    y = top_h
    layout = []
    for block in blocks:
        kind = block[0]
        if kind == "text":
            lines = _wrap(measure, _clean(block[1]), body_font, inner_w) or [""]
            h = CARD_PAD * 2 + len(lines) * line_h - 12
            layout.append(("text", lines, y, h))
        elif kind == "fields":
            fields = [(_clean(k), _clean(v)) for k, v in block[1]]
            rows = max((len(fields) + 1) // 2, 1)
            h = CARD_PAD * 2 + rows * FIELD_ROW_H - 16
            layout.append(("fields", fields, y, h))
        else:
            continue
        y += h + gap
    content_bottom = y - gap
    height = content_bottom + (38 if footer else 12)

    img = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(img)
    _header(img, draw, top_h, accent_rgb, title, subtitle)

    for kind, data, y, h in layout:
        draw.rounded_rectangle((PAD, y, WIDTH - PAD, y + h), radius=18, fill=CARD)
        draw.rounded_rectangle((PAD, y, PAD + 8, y + h), radius=4, fill=accent_rgb)
        if kind == "text":
            for i, line in enumerate(data):
                if line:
                    draw.text((inner_x, y + CARD_PAD + i * line_h + 4), line, font=body_font, fill=WHITE, anchor="la")
        elif kind == "fields":
            col_w = (inner_w - 20) / 2
            for i, (label, value) in enumerate(data):
                col, row = i % 2, i // 2
                cx = inner_x + col * (col_w + 20)
                cy = y + CARD_PAD + row * FIELD_ROW_H
                draw.text((cx, cy), label.upper(), font=label_font, fill=MUTED, anchor="la")
                draw.text(
                    (cx, cy + 26),
                    _fit(draw, value, value_font, col_w),
                    font=value_font,
                    fill=WHITE,
                    anchor="la",
                )

    if footer:
        draw.text((WIDTH - PAD, height - 12), footer, font=foot_font, fill=MUTED, anchor="rb")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()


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
    draw.text((WIDTH / 2, 54), "ABBYS FC", font=title_font, fill=WHITE, anchor="mm")
    draw.text((WIDTH / 2, 104), "LİG SIRALAMASI", font=sub_font, fill=RED, anchor="mm")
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
        row_name = _clean(row["name"]) or "?"
        _avatar_circle(
            img,
            row.get("avatar"),
            av_size,
            (x0 + 84, y + (row_h - av_size) // 2),
            row_name[:1].upper(),
            (70, 22, 26),
        )
        # İsim
        gold_text = f"{_format_gold(row['gold'])} altın"
        gold_w = draw.textlength(gold_text, font=gold_font)
        name_x = x0 + 160
        max_name_w = x1 - 26 - gold_w - 20 - name_x
        name = _fit(draw, row_name, name_font, max_name_w)
        draw.text((name_x, y + row_h / 2), name, font=name_font, fill=WHITE, anchor="lm")
        draw.text((x1 - 26, y + row_h / 2), gold_text, font=gold_font, fill=GOLD, anchor="rm")
        y += row_h + gap

    draw.text((WIDTH - pad, height - 8), "Abbys FC", font=tiny_font, fill=MUTED, anchor="rb")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()


def table_image(title, rows, accent="gold", subtitle="ABBYS FC", footer="Abbys FC • /yardim", unit=""):
    """Sıralama tablosu resmi. rows: [(isim, alt_yazi, deger), ...]"""
    accent_rgb = ACCENTS.get(accent, ACCENTS["gold"])
    title = _clean(title)
    subtitle = _clean(subtitle) if subtitle else None
    footer = _clean(footer) if footer else None
    top_h = 128 if subtitle else 104
    row_h = 82
    gap = 10
    count = max(len(rows), 1)
    height = top_h + 18 + count * (row_h + gap) - gap + (40 if footer else 16)

    img = Image.new("RGB", (WIDTH, height), BG)
    draw = ImageDraw.Draw(img)
    _header(img, draw, top_h, accent_rgb, title, subtitle)

    rank_font = _font(30, bold=True)
    name_font = _font(27, bold=True)
    sub_font = _font(17)
    value_font = _font(27, bold=True)

    y = top_h + 18
    for i, (name, sub, value) in enumerate(rows, start=1):
        color = RANK_COLORS[i - 1] if i <= 3 else accent_rgb
        x0, x1 = PAD, WIDTH - PAD
        draw.rounded_rectangle((x0, y, x1, y + row_h), radius=18, fill=CARD)
        draw.rounded_rectangle((x0, y, x0 + 9, y + row_h), radius=4, fill=color)
        draw.text((x0 + 46, y + row_h / 2), str(i), font=rank_font, fill=color, anchor="mm")
        value_text = _clean(str(value)) + (" " + unit if unit else "")
        value_w = draw.textlength(value_text, font=value_font)
        name_x = x0 + 92
        max_w = x1 - 26 - value_w - 16 - name_x
        draw.text((name_x, y + row_h / 2 - 12), _fit(draw, _clean(name), name_font, max_w), font=name_font, fill=WHITE, anchor="lm")
        draw.text((name_x, y + row_h / 2 + 18), _fit(draw, _clean(sub), sub_font, max_w), font=sub_font, fill=MUTED, anchor="lm")
        draw.text((x1 - 26, y + row_h / 2), value_text, font=value_font, fill=accent_rgb, anchor="rm")
        y += row_h + gap

    if footer:
        draw.text((WIDTH - PAD, height - 10), footer, font=_font(15), fill=MUTED, anchor="rb")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()


def emoji_png(kind):
    """Bot emojileri için 128x128 PNG üretir."""
    import base64

    size = 128
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if kind == "ball":
        d.ellipse((8, 8, 120, 120), fill=(250, 250, 250), outline=(20, 20, 30), width=7)
        d.polygon([(64, 40), (86, 56), (78, 82), (50, 82), (42, 56)], fill=(20, 20, 30))
        for x, y in ((64, 18), (104, 46), (88, 106), (40, 106), (24, 46)):
            d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(20, 20, 30))
    elif kind == "trophy":
        d.rounded_rectangle((40, 14, 88, 66), radius=10, fill=(255, 200, 60), outline=(160, 110, 10), width=5)
        d.arc((10, 20, 44, 58), 90, 270, fill=(255, 200, 60), width=10)
        d.arc((84, 20, 118, 58), 270, 90, fill=(255, 200, 60), width=10)
        d.rectangle((56, 66, 72, 92), fill=(214, 160, 35))
        d.rounded_rectangle((34, 92, 94, 114), radius=7, fill=(160, 110, 10))
    elif kind == "boot":
        d.polygon([(22, 26), (58, 26), (66, 74), (104, 86), (104, 102), (22, 102)], fill=(88, 101, 242), outline=(20, 30, 80))
        d.rectangle((22, 102, 40, 114), fill=(30, 30, 40))
        d.rectangle((48, 102, 66, 114), fill=(30, 30, 40))
        d.rectangle((74, 102, 92, 114), fill=(30, 30, 40))
    elif kind == "glove":
        color = (255, 200, 60)
        d.rounded_rectangle((28, 44, 100, 116), radius=18, fill=color, outline=(150, 100, 10), width=5)
        for x in (36, 54, 72, 90):
            d.rounded_rectangle((x - 8, 16, x + 8, 56), radius=8, fill=color, outline=(150, 100, 10), width=4)
        d.rounded_rectangle((18, 62, 36, 92), radius=8, fill=color, outline=(150, 100, 10), width=4)
    else:  # fire
        d.polygon([(64, 8), (96, 60), (88, 100), (64, 120), (40, 100), (32, 60)], fill=(255, 120, 40))
        d.polygon([(64, 52), (80, 86), (64, 108), (48, 86)], fill=(255, 220, 70))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
