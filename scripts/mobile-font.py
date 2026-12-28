#!/usr/bin/env python3
"""Compile printable ASCII coverage maps into the guest renderer."""
from pathlib import Path
from PIL import ImageFont

fonts = Path("/usr/share/fonts/noto")
print("static const unsigned char coverage[] = {")
offset = 0
tables = []
for size, weight in [(18, "Regular"), (21, "Bold"), (24, "Regular"), (27, "Bold"),
                     (30, "Regular"), (36, "Bold"), (43, "Bold"), (96, "Regular")]:
    font = ImageFont.truetype(str(fonts / f"NotoSans-{weight}.ttf"), size)
    rows = []
    for code in range(32, 127):
        mask, (x, y) = font.getmask2(chr(code), mode="L", anchor="ls")
        rows.append((offset, x, y, *mask.size, round(font.getlength(chr(code)))))
        pixels = bytes(mask)
        for start in range(0, len(pixels), 32):
            print(",".join(map(str, pixels[start:start+32])), end=",\n")
        offset += len(pixels)
    tables.append(rows)
print("};\nstatic const struct glyph fonts[][95] = {")
for rows in tables:
    print("{")
    for row in rows:
        print("{", ",".join(map(str, row)), "},")
    print("},")
print("};")
