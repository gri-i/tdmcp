#!/usr/bin/env python3
"""Draw the frog button's icons and write src/tdmcp_core/launcher/frog_icons.py (needs Pillow).

  scripts/draw_frog.py            # rewrite frog_icons.py
  scripts/draw_frog.py preview    # also save /tmp/frog_preview.png
"""

import base64
import io
import os
import sys

from PIL import Image

SIZE, SCALE = 64, 4          # a 16x16 pixel grid, each pixel 4x4
GRID = [                     # . clear, G face, L light, D dark, W white, K pupil, P cheek
    "................",
    "..LLLL....LLLL..",
    ".LWWWWG..GWWWWL.",
    ".GWWKKG..GWWKKG.",
    ".GWWKKGGGGWWKKG.",
    ".GGWWGGGGGGWWGG.",
    "GGGGGGGGGGGGGGGG",
    "GGGGGGDGGDGGGGGG",
    "GPPGGGGGGGGGGPPG",
    "GGDGGGGGGGGGGDGG",
    ".GGDDDDDDDDDDGG.",
    ".GGGGGGGGGGGGGG.",
    "..GGGGGGGGGGGG..",
    "...GG......GG...",
    "..GGGG....GGGG..",
    "................",
]
COLORS = {  # state: (face, light, dark)
    "ok": ((61, 219, 128, 255), (140, 240, 180, 255), (18, 92, 50, 255)),   # the launcher's green accent
    "error": ((232, 86, 72, 255), (250, 160, 150, 255), (110, 30, 24, 255)),
    "off": ((128, 134, 138, 255), (180, 186, 190, 255), (60, 64, 66, 255)),
}
OUT = os.path.join(os.path.dirname(__file__), "..", "src", "tdmcp_core", "launcher", "frog_icons.py")


def frog(face, light, dark):
    palette = {"G": face, "L": light, "D": dark, "W": (255, 255, 255, 255), "K": (16, 18, 20, 255),
               "P": (255, 150, 160, 255), ".": (0, 0, 0, 0)}
    im = Image.new("RGBA", (16, 16))
    for y, row in enumerate(GRID):
        for x, cell in enumerate(row):
            im.putpixel((x, y), palette[cell])
    return im.resize((SIZE, SIZE), Image.NEAREST)


def main():
    images = {state: frog(*colors) for state, colors in COLORS.items()}
    lines = ['"""The frog button\'s icons (16x16 pixel art at 64x64, drawn for tdmcp), base64 so they ship inside the release .tox.',
             "", 'Made by scripts/draw_frog.py; edit that script, not this file."""', "", "PNG = {"]
    for state, im in images.items():
        buf = io.BytesIO()
        im.save(buf, "PNG")
        data = base64.b64encode(buf.getvalue()).decode()
        lines.append('    "%s": (' % state)
        lines.extend('        "%s"' % data[i:i + 100] for i in range(0, len(data), 100))
        lines.append("    ),")
    lines.append("}")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    if "preview" in sys.argv[1:]:
        sheet = Image.new("RGBA", (3 * 80 + 20, 130), (40, 40, 40, 255))
        for i, im in enumerate(images.values()):
            sheet.alpha_composite(im, (10 + i * 80, 8))
            sheet.alpha_composite(im.resize((20, 20), Image.NEAREST), (30 + i * 80, 100))
        sheet.save("/tmp/frog_preview.png")
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
