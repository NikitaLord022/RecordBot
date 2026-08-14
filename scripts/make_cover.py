"""Генерация обложки бота 640x360 (экран «What can this bot do?» в Telegram).

Премиальная тёмная сцена: глянцевый силуэт авто, неоновая подсветка, металлический
логотип «БЛЕСК» и подзаголовок. Рендерится в 2x и уменьшается для гладких краёв.

Запуск:  python -m scripts.make_cover
Вывод:   assets/bot_cover_640x360.png
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 2  # суперсэмплинг
W, H = 640 * S, 360 * S

NAVY_TOP = (12, 17, 32)
NAVY_BOT = (4, 6, 12)
CYAN = (64, 224, 255)
TEAL = (20, 160, 190)
GOLD = (255, 214, 130)
WHITE = (255, 255, 255)

FONTS = Path("C:/Windows/Fonts")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size * S)


def vgrad(w: int, h: int, top, bot) -> Image.Image:
    base = Image.new("RGB", (1, h))
    px = base.load()
    for y in range(h):
        t = y / max(1, h - 1)
        px[0, y] = tuple(round(top[i] + (bot[i] - top[i]) * t) for i in range(3))
    return base.resize((w, h))


def glow(size, xy, color, radius, alpha=255) -> Image.Image:
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x, y = xy
    d.ellipse([x - radius, y - radius, x + radius, y + radius], fill=color + (alpha,))
    return layer.filter(ImageFilter.GaussianBlur(radius * 0.55))


def text_gradient(text, fnt, top, bot, tracking=0):
    tmp = Image.new("L", (10, 10))
    td = ImageDraw.Draw(tmp)
    if tracking:
        widths = [td.textlength(ch, font=fnt) for ch in text]
        tw = int(sum(widths) + tracking * (len(text) - 1))
    else:
        tw = int(td.textlength(text, font=fnt))
    asc, desc = fnt.getmetrics()
    th = asc + desc
    mask = Image.new("L", (tw + 4, th + 4), 0)
    md = ImageDraw.Draw(mask)
    if tracking:
        cx = 2
        for ch in text:
            md.text((cx, 2), ch, font=fnt, fill=255)
            cx += td.textlength(ch, font=fnt) + tracking
    else:
        md.text((2, 2), text, font=fnt, fill=255)
    grad = vgrad(mask.width, mask.height, top, bot).convert("RGBA")
    out = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    return out


def paste_center(img, layer, cx, top_y):
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(top_y)))


def sparkle(d, x, y, r, color):
    d.polygon([(x, y - r), (x + r * 0.18, y - r * 0.18), (x + r, y),
               (x + r * 0.18, y + r * 0.18), (x, y + r), (x - r * 0.18, y + r * 0.18),
               (x - r, y), (x - r * 0.18, y - r * 0.18)], fill=color)


def car_layer() -> Image.Image:
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    s = S
    base_y = 255 * s
    # Силуэт спорткупе (профиль, нос вправо): низкая крыша, длинный капот.
    body = [
        (150 * s, base_y), (150 * s, 236 * s), (170 * s, 214 * s), (245 * s, 205 * s),
        (300 * s, 176 * s), (362 * s, 167 * s), (452 * s, 171 * s), (505 * s, 198 * s),
        (588 * s, 206 * s), (596 * s, 224 * s), (596 * s, base_y),
    ]
    # Маска кузова для заливки и бликов.
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(body, fill=255)
    # Глянцевая заливка (сверху светлее).
    fill = vgrad(W, H, (34, 48, 72), (7, 10, 17)).convert("RGBA")
    layer.paste(fill, (0, 0), mask)
    # Диагональный глянцевый блик по кузову.
    streak = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(streak).polygon(
        [(180 * s, 220 * s), (470 * s, 176 * s), (480 * s, 190 * s), (190 * s, 238 * s)],
        fill=WHITE + (45,),
    )
    streak = streak.filter(ImageFilter.GaussianBlur(6 * s))
    streak.putalpha(Image.composite(streak.getchannel("A"), Image.new("L", (W, H), 0), mask))
    layer.alpha_composite(streak)
    d = ImageDraw.Draw(layer)
    # Стеклянная зона (окна).
    d.polygon([(305 * s, 178 * s), (362 * s, 169 * s), (448 * s, 172 * s), (488 * s, 196 * s)],
              fill=(26, 46, 64, 255))
    # Неоновая кромка по верху кузова.
    top_edge = [(170 * s, 214 * s), (245 * s, 205 * s), (300 * s, 176 * s), (362 * s, 167 * s),
                (452 * s, 171 * s), (505 * s, 198 * s), (588 * s, 206 * s)]
    edge = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ed = ImageDraw.Draw(edge)
    ed.line(top_edge, fill=CYAN + (255,), width=3 * s, joint="curve")
    layer.alpha_composite(edge.filter(ImageFilter.GaussianBlur(4 * s)))
    layer.alpha_composite(edge)
    # Колёса с неоновыми дисками.
    for wx in (215 * s, 510 * s):
        d.ellipse([wx - 44 * s, base_y - 38 * s, wx + 44 * s, base_y + 50 * s],
                  fill=(7, 9, 15, 255))
        d.ellipse([wx - 44 * s, base_y - 38 * s, wx + 44 * s, base_y + 50 * s],
                  outline=CYAN + (255,), width=2 * s)
        d.ellipse([wx - 17 * s, base_y - 11 * s, wx + 17 * s, base_y + 23 * s],
                  outline=TEAL + (200,), width=2 * s)
    # Фара у носа (компактное свечение).
    layer.alpha_composite(glow((W, H), (586 * s, 210 * s), WHITE, 13 * s, 235))
    d.ellipse([583 * s, 207 * s, 591 * s, 215 * s], fill=WHITE + (255,))
    return layer


def main() -> None:
    img = vgrad(W, H, NAVY_TOP, NAVY_BOT).convert("RGBA")

    # Подсветка пола под авто.
    img.alpha_composite(glow((W, H), (330 * S, 250 * S), TEAL, 230 * S, 90))
    img.alpha_composite(glow((W, H), (470 * S, 150 * S), (40, 90, 130), 200 * S, 70))

    car = car_layer()
    # Отражение на «полу»: зеркалим относительно линии колёс (y0).
    y0 = 305 * S
    refl = car.transpose(Image.FLIP_TOP_BOTTOM)
    refl.putalpha(refl.getchannel("A").point(lambda a: int(a * 0.20)))
    img.paste(refl, (0, 2 * y0 - (H - 1)), refl)
    img.alpha_composite(car)

    # Логотип «БЛЕСК».
    logo = text_gradient("БЛЕСК", font("seguibl.ttf", 86), WHITE, GOLD, tracking=6 * S)
    paste_center(img, logo, W / 2, 30 * S)

    # Подзаголовок.
    sub = text_gradient("ДЕТЕЙЛИНГ-СТУДИЯ", font("seguisb.ttf", 22), CYAN, (150, 200, 220),
                        tracking=10 * S)
    paste_center(img, sub, W / 2, 140 * S)

    # Нижняя плашка-слоган.
    d = ImageDraw.Draw(img)
    tag_f = font("seguisb.ttf", 17)
    tag = "ОНЛАЙН-ЗАПИСЬ · 24/7"
    tw = d.textlength(tag, font=tag_f)
    pad = 18 * S
    bx0, by0 = W / 2 - tw / 2 - pad, 318 * S
    bx1, by1 = W / 2 + tw / 2 + pad, 346 * S
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=14 * S, fill=(255, 255, 255, 18),
                        outline=CYAN + (120,), width=1 * S)
    d.text((W / 2 - tw / 2, by0 + 4 * S), tag, font=tag_f, fill=(220, 240, 250))

    # Блики «блеска».
    sp = ImageDraw.Draw(img)
    for x, y, r in [(150, 60, 9), (505, 95, 7), (95, 120, 6), (560, 250, 8), (250, 70, 5)]:
        sparkle(sp, x * S, y * S, r * S, WHITE + (230,))

    out_dir = Path("assets")
    out_dir.mkdir(exist_ok=True)
    final = img.convert("RGB").resize((640, 360), Image.LANCZOS)
    out_path = out_dir / "bot_cover_640x360.png"
    final.save(out_path, "PNG")
    print(f"[OK] {out_path} ({final.width}x{final.height})")


if __name__ == "__main__":
    main()
