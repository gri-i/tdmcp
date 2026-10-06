#!/usr/bin/env python3
"""Draw the frog button's icons and write src/tdmcp_core/launcher/frog_icons.py (needs Pillow).

  scripts/draw_frog.py            # rewrite frog_icons.py
  scripts/draw_frog.py preview    # also save /tmp/frog_preview.png
"""

import base64
import io
import os
import sys

from PIL import Image, ImageDraw

SIZE, SCALE = 64, 8
COLORS = {  # state: (face, dark lines)
    "ok": ((61, 219, 128, 255), (18, 92, 50, 255)),        # the launcher's green accent
    "error": ((232, 86, 72, 255), (110, 30, 24, 255)),
    "off": ((128, 134, 138, 255), (60, 64, 66, 255)),
}
OUT = os.path.join(os.path.dirname(__file__), "..", "src", "tdmcp_core", "launcher", "frog_icons.py")


def frog(face, dark):
    w = SIZE * SCALE
    im = Image.new("RGBA", (w, w), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def ellipse(x0, y0, x1, y1, fill):
        d.ellipse([x0 * SCALE, y0 * SCALE, x1 * SCALE, y1 * SCALE], fill=fill)

    ellipse(6, 8, 28, 30, face)          # eye bumps
    ellipse(36, 8, 58, 30, face)
    ellipse(3, 18, 61, 58, face)         # head
    for x in (10, 40):                   # eyes: white, pupil, glint
        ellipse(x, 12, x + 14, 26, (255, 255, 255, 255))
        ellipse(x + 4, 15, x + 12, 24, (20, 22, 24, 255))
        ellipse(x + 5.5, 16, x + 8.5, 19, (255, 255, 255, 255))
    ellipse(27, 33, 29.5, 35.5, dark)    # nostrils
    ellipse(34.5, 33, 37, 35.5, dark)
    d.arc([14 * SCALE, 26 * SCALE, 50 * SCALE, 48 * SCALE], start=25, end=155, fill=dark, width=int(2.6 * SCALE))
    ellipse(9, 36, 16, 42, (255, 140, 150, 110))   # cheeks
    ellipse(48, 36, 55, 42, (255, 140, 150, 110))
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def main():
    images = {state: frog(*colors) for state, colors in COLORS.items()}
    lines = ['"""The frog button\'s icons (64x64 PNG, drawn for tdmcp), base64 so they ship inside the release .tox.',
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
            sheet.alpha_composite(im.resize((20, 20), Image.LANCZOS), (30 + i * 80, 100))
        sheet.save("/tmp/frog_preview.png")
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
