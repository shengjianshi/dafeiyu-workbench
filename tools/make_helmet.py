# -*- coding: utf-8 -*-
"""Q 版安全帽 v4：更扁更宽、整体压低，更接近工地硬帽。"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

S = 4
W = H = 1024
CX = 255

GREEN = (0, 110, 107)
DEEP = (0, 40, 38)
LIGHT = (127, 201, 197)
WHITE = (243, 251, 250)
SHADE = (215, 234, 232)

BRIM = (CX - 100, 104, CX + 100, 126)
DOME = (CX - 80, 48, CX + 80, 118)
BAND = (CX - 82, 82, CX + 82, 92)
RIDGE = (CX - 26, 50, CX + 26, 62)
HILITE = (CX - 64, 54, CX - 8, 76)
BOLT = [(CX - 44, 64), (CX - 52, 80), (CX - 46, 80), (CX - 51, 94),
        (CX - 35, 76), (CX - 42, 76), (CX - 37, 64)]


def make(cap, band, emblem_color, brim=None, ridge=LIGHT) -> Image.Image:
    brim = brim or cap

    sil = Image.new("L", (W * S, H * S), 0)
    ds = ImageDraw.Draw(sil)
    ds.ellipse([BRIM[0] * S, BRIM[1] * S, BRIM[2] * S, BRIM[3] * S], fill=255)
    ds.pieslice([DOME[0] * S, DOME[1] * S, DOME[2] * S, DOME[3] * S], 180, 360, fill=255)
    ds.rectangle([DOME[0] * S, 83 * S, DOME[2] * S, DOME[3] * S], fill=255)

    grow = sil.filter(ImageFilter.MaxFilter(2 * 3 + 1))
    outline = Image.new("RGBA", (W * S, H * S), DEEP + (0,))
    outline.putalpha(grow)

    body = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    ImageDraw.Draw(body).bitmap((0, 0), sil, fill=cap)

    brim_layer = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    ImageDraw.Draw(brim_layer).ellipse(
        [BRIM[0] * S, BRIM[1] * S, BRIM[2] * S, BRIM[3] * S], fill=brim
    )

    detail = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    dd = ImageDraw.Draw(detail)
    dd.rectangle([BAND[0] * S, BAND[1] * S, BAND[2] * S, BAND[3] * S], fill=band)
    dd.ellipse([RIDGE[0] * S, RIDGE[1] * S, RIDGE[2] * S, RIDGE[3] * S], fill=ridge)
    dd.ellipse([HILITE[0] * S, HILITE[1] * S, HILITE[2] * S, HILITE[3] * S],
               fill=tuple(min(255, c + 55) for c in cap))
    if emblem_color:
        dd.polygon([(x * S, y * S) for x, y in BOLT], fill=emblem_color)

    detail.putalpha(ImageChops.multiply(detail.getchannel("A"), sil))
    body.alpha_composite(brim_layer)
    body.alpha_composite(detail)

    out = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    out.alpha_composite(outline)
    out.alpha_composite(body)
    return out.resize((W, H), Image.LANCZOS)


out_dir = Path("_pet_preview")
variants = {
    "h4_a": make(GREEN, WHITE, WHITE, brim=(0, 52, 50)),
    "h4_b": make(WHITE, GREEN, GREEN, brim=SHADE, ridge=SHADE),
    "h4_c": make(GREEN, LIGHT, WHITE, brim=(0, 52, 50), ridge=WHITE),
}
for name, img in variants.items():
    img.save(out_dir / f"{name}.png")
    print(name, img.getbbox())
