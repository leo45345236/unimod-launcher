"""The launcher's own icons: outlines fading from blue to purple, with a few soft light-blue-to-pink fills.
Everything is drawn on a 24 x 24 grid. Run this file to make icon.ico and icon.png again."""
import math
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw

LINE = (26, 109, 255), (200, 34, 255)
SOFT = (109, 199, 255), (230, 171, 255)
SCALE = 32


def gradient(size, colours):
    a, b = colours
    strip = Image.new("RGB", (1, size[1]))
    for y in range(size[1]):
        t = y / max(1, size[1] - 1)
        strip.putpixel((0, y), tuple(round(p + (q - p) * t) for p, q in zip(a, b)))
    return strip.resize(size)


def bar(width, height):
    """A thin line fading from blue to purple, left to right."""
    return gradient((height, width), LINE).rotate(90, expand=True)


def arc(cx, cy, r, start, end):
    """Points on a circle. 0 is right, 90 is down."""
    n = max(8, int(abs(end - start) / 4))
    return [(cx + r * math.cos(math.radians(start + (end - start) * i / n)),
             cy + r * math.sin(math.radians(start + (end - start) * i / n))) for i in range(n + 1)]


def box(l, t, r, b, k):
    return arc(l + k, t + k, k, 180, 270) + arc(r - k, t + k, k, 270, 360) + arc(r - k, b - k, k, 0, 90) + arc(l + k, b - k, k, 90, 180)


# a body with one knob on top and one on the right
PUZZLE = (arc(4.5, 8.5, 1.5, 180, 270) + arc(9, 5, 2.9, 135, 405) + arc(15.5, 8.5, 1.5, 270, 360)
          + arc(19, 14, 2.9, 225, 495) + arc(15.5, 20.5, 1.5, 0, 90) + arc(4.5, 20.5, 1.5, 90, 180))

# name: (outlines as (points, closed), soft fills)
SHAPES = {
    "logo": ([(PUZZLE, True), ([(8, 11), (8, 17.6), (13.6, 14.3)], True)], [[(8, 11), (8, 17.6), (13.6, 14.3)]]),
    "play": ([([(6.5, 4), (6.5, 20), (19.5, 12)], True)], [[(6.5, 12), (19.5, 12), (6.5, 20)]]),
    "change": ([([(4, 20), (5, 15.5), (16, 4.5), (19.5, 8), (8.5, 19)], True), ([(13.2, 7.3), (16.7, 10.8)], False)],
               [[(13.2, 7.3), (16, 4.5), (19.5, 8), (16.7, 10.8)]]),
    "fix": ([([(20.6, 6.2), (17.4, 9.4), (14.6, 6.6), (17.8, 3.4)] + arc(16, 8, 4.9, 292, 160)
              + [(4.2, 16.8)] + arc(5.8, 18.2, 2.1, 220, 50) + [(14.3, 12.6)] + arc(16, 8, 4.9, 110, -20), True)],
            [[(4.2, 16.8), (8, 13), (11, 16), (7.2, 19.8), (5, 20)]]),
    "list": ([([(9.5, 6), (20, 6)], False), ([(9.5, 12), (20, 12)], False), ([(9.5, 18), (20, 18)], False)],
             [arc(5, y, 1.7, 0, 360) for y in (6, 12, 18)]),
    "notes": ([([(5.5, 3.5), (14, 3.5), (18.5, 8), (18.5, 20.5), (5.5, 20.5)], True), ([(9, 12), (15, 12)], False),
               ([(9, 16), (15, 16)], False)], [[(14, 3.5), (18.5, 8), (14, 8)]]),
    "folder": ([([(3.5, 5.5), (9.5, 5.5), (11.5, 8), (20.5, 8), (20.5, 19), (3.5, 19)], True)],
               [[(12, 12), (20.5, 12), (20.5, 19), (12, 19)]]),
    "refresh": ([(arc(12, 12, 7.5, -30, 270), False), ([(9.2, 1.8), (12.2, 4.5), (9.2, 7.4)], False)],
                [arc(12, 12, 2.2, 0, 360)]),
    "undo": ([([(8, 4), (3.8, 8.2), (8, 12.4)], False), ([(4, 8.2), (14, 8.2)] + arc(14, 13.7, 5.5, 270, 450) + [(8, 19.2)], False)],
             [arc(14, 13.7, 2.2, 0, 360)]),
    "send": ([([(3.5, 4), (21, 12), (3.5, 20), (6.5, 12)], True), ([(6.5, 12), (13, 12)], False)],
             [[(6.5, 12), (21, 12), (3.5, 20)]]),
    "power": ([(arc(12, 13, 7.5, -50, 230), False), ([(12, 3), (12, 11.5)], False)], [arc(12, 13, 2.2, 0, 360)]),
    "delete": ([([(4, 6.5), (20, 6.5)], False), ([(9, 6), (9.6, 3.2), (14.4, 3.2), (15, 6)], False),
                ([(5.8, 6.5), (7, 20.5), (17, 20.5), (18.2, 6.5)], False)], [[(9.5, 10.5), (14.5, 10.5), (14, 17), (10, 17)]]),
    "stop": ([(box(5, 5, 19, 19, 2), True)], [box(9, 9, 15, 15, 1)]),
    "chat": ([(arc(6, 6.5, 2.5, 180, 270) + arc(18, 6.5, 2.5, 270, 360) + arc(18, 14, 2.5, 0, 90)
               + [(11.5, 16.5), (7, 20.5), (7, 16.5)] + arc(6, 14, 2.5, 90, 180), True)],
             [arc(8.5, 10.2, 1.3, 0, 360), arc(15.5, 10.2, 1.3, 0, 360)]),
}


def stroke(d, points, closed, width):
    pts = [(x * SCALE, y * SCALE) for x, y in points]
    if closed:
        pts.append(pts[0])
    w = round(width * SCALE)
    d.line(pts, fill=255, width=w)
    for x, y in pts:                      # round corners and ends
        d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=255)


@lru_cache(None)
def draw(name, size=24, white=False, width=1.9):
    n = 24 * SCALE
    lines, soft = Image.new("L", (n, n), 0), Image.new("L", (n, n), 0)
    outlines, fills = SHAPES[name]
    for f in fills:
        ImageDraw.Draw(soft).polygon([(x * SCALE, y * SCALE) for x, y in f], fill=140 if white else 255)
    for points, closed in outlines:
        stroke(ImageDraw.Draw(lines), points, closed, width)
    plain = ((255, 255, 255),) * 2
    image = gradient((n, n), plain if white else SOFT).convert("RGBA")
    image.putalpha(soft)
    top = gradient((n, n), plain if white else LINE).convert("RGBA")
    top.putalpha(lines)
    return Image.alpha_composite(image, top).resize((size, size), Image.LANCZOS)


def app_icon(size, tile=True):
    """The puzzle piece on a black tile. Small sizes get thicker lines so they stay readable."""
    n = max(256, size * 4)
    width = 2.9 if size <= 24 else 2.5 if size <= 48 else 1.9
    if not tile:
        return draw("logo", size, width=width)
    image, mask = Image.new("RGBA", (n, n), (0, 0, 0, 255)), Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle((n * .02, n * .02, n * .98, n * .98), n * .2, fill=255)
    piece = draw("logo", round(n * .86), width=width)
    image.alpha_composite(piece, (round(n * .07), round(n * .05)))
    image.putalpha(mask)
    return image.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    here, sizes = Path(__file__).resolve().parent, [16, 20, 24, 32, 40, 48, 64, 128]
    app_icon(256).save(here / "icon.png")
    app_icon(256).save(here / "icon.ico", sizes=[(s, s) for s in sizes + [256]], append_images=[app_icon(s) for s in sizes])
