#!/usr/bin/env python3
"""Draw the frog button's icons and write src/tdmcp_core/launcher/frog_icons.py (needs Pillow).

  scripts/draw_frog.py            # rewrite frog_icons.py
  scripts/draw_frog.py preview    # also save /tmp/frog_preview.png

One flat colour per state on a coarse 10x9 grid, no outline and no other colours: the eyes and the
mouth are holes. The image has the button's 20x18 shape; the frog sits in its middle about 11 units tall,
a little taller than the capitals of the "Pane Layout" label next to it (Verdana 9), so the button keeps
its click area and the frog matches the bar's text.
"""

import base64
import io
import os
import sys

from PIL import Image

UNIT = 8                     # image pixels per button unit: the 20x18 button is 160x144
CELL = 10                    # image pixels per grid pixel: the frog is 100x90, 12.5x11.25 units
BUTTON = (20, 18)            # toolbar.SIZE
GRID = [                     # X frog, . clear
    ".XXX..XXX.",
    ".X.XXXX.X.",
    ".XXXXXXXX.",
    ".X.XXXX.X.",
    ".XX....XX.",
    "..XXXXXX..",
    ".XXXXXXXX.",
    "XX.XXXX.XX",
    "XX.X..X.XX",
]
COLORS = {
    "ok": (61, 219, 128, 255),     # the launcher's green accent
    "error": (232, 86, 72, 255),
    "off": (128, 134, 138, 255),
}
OUT = os.path.join(os.path.dirname(__file__), "..", "src", "tdmcp_core", "launcher", "frog_icons.py")


def frog(color):
    w, h = len(GRID[0]), len(GRID)
    small = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y, row in enumerate(GRID):
        assert len(row) == w, row
        for x, cell in enumerate(row):
            if cell == "X":
                small.putpixel((x, y), color)
    canvas = Image.new("RGBA", (BUTTON[0] * UNIT, BUTTON[1] * UNIT), (0, 0, 0, 0))
    big = small.resize((w * CELL, h * CELL), Image.NEAREST)
    canvas.alpha_composite(big, ((canvas.width - big.width) // 2, (canvas.height - big.height) // 2))
    return canvas


def main():
    images = {state: frog(color) for state, color in COLORS.items()}
    w, h = images["ok"].size
    lines = ['"""The frog button\'s icons (10x9 pixel art centred on %dx%d, one colour per state, drawn for tdmcp),' % (w, h),
             "base64 so they ship inside the release .tox.",
             "", 'Made by scripts/draw_frog.py; edit that script, not this file."""', "", "PNG = {"]
    for state, im in images.items():
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=True)
        data = base64.b64encode(buf.getvalue()).decode()
        lines.append('    "%s": (' % state)
        lines.extend('        "%s"' % data[i:i + 100] for i in range(0, len(data), 100))
        lines.append("    ),")
    lines.append("}")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    if "preview" in sys.argv[1:]:
        sheet = Image.new("RGBA", (3 * (w + 20) + 20, h + 60), (40, 41, 43, 255))
        for i, im in enumerate(images.values()):
            x = 20 + i * (w + 20)
            sheet.alpha_composite(im, (x, 10))
            sheet.alpha_composite(im.resize((w // 4, h // 4), Image.NEAREST), (x + w // 2 - w // 8, h + 25))
        sheet.save("/tmp/frog_preview.png")
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
