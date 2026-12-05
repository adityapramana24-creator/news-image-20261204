#!/usr/bin/env python3
"""Build FA1 bitmap font atlases from DejaVu TrueType files.

FA1 is my own atlas format (defined here, nothing copied in):
  header:  magic b"FA1\\x00" (4 bytes)
           u16 version (=1)
           u16 ascent, u16 descent, u16 line_height
           u32 glyph_count, u32 atlas_w, u32 atlas_h
  glyph table, one record per glyph sorted by codepoint:
           u32 codepoint, i16 x, i16 y, u16 w, u16 h,
           i16 bearing_x, i16 bearing_y, u16 advance
           (x, y = top-left corner of the glyph bitmap inside the atlas;
            bearing_x = bitmap left minus pen x;
            bearing_y = baseline minus bitmap top;
            advance = pen advance in pixels)
  pixel data: atlas_w * atlas_h bytes, 8-bit alpha (0 transparent).

Glyphs are rasterised with Pillow from the DejaVu fonts shipped with
the system. Output files go to ../fonts/ next to this script's parent.
Run:  python3 tools/gen_font.py
"""
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

MAGIC = b"FA1\x00"
VERSION = 1
ATLAS_W = 512
PAD = 2

DEJAVU = "/usr/share/fonts/truetype/dejavu"

# ASCII printable plus the punctuation this page needs.
EXTRA = ["\u2013", "\u2014", "\u2212", "\u00b7", "\u00b0", "\u00bd",
         "\u2019", "\u2018", "\u201c", "\u201d", "\u2026"]
CHARS = [chr(c) for c in range(32, 127)] + EXTRA

# (ttf file, pixel size, output name)
SPECS = [
    ("DejaVuSans.ttf", 11, "sans11.fnt"),
    ("DejaVuSans.ttf", 13, "sans13.fnt"),
    ("DejaVuSans.ttf", 14, "sans14.fnt"),
    ("DejaVuSans-Bold.ttf", 11, "sansb11.fnt"),
    ("DejaVuSans-Bold.ttf", 13, "sansb13.fnt"),
    ("DejaVuSans-Bold.ttf", 16, "sansb16.fnt"),
    ("DejaVuSans-Bold.ttf", 20, "sansb20.fnt"),
    ("DejaVuSans-Bold.ttf", 34, "sansb34.fnt"),
    ("DejaVuSerif-Bold.ttf", 21, "serifb21.fnt"),
    ("DejaVuSerif-Bold.ttf", 31, "serifb31.fnt"),
    ("DejaVuSerif-Bold.ttf", 58, "serifb58.fnt"),
]


def rasterise(font, ch):
    """Return (bitmap_bytes, w, h, bearing_x, bearing_y, advance)."""
    advance = int(round(font.getlength(ch)))
    ascent, descent = font.getmetrics()
    cell_h = ascent + descent + 2 * PAD
    cell_w = max(advance + 2 * PAD, 8)
    img = Image.new("L", (cell_w, cell_h), 0)
    d = ImageDraw.Draw(img)
    d.text((PAD, PAD), ch, font=font, fill=255)
    box = img.getbbox()
    if box is None:
        return b"", 0, 0, 0, 0, advance
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    crop = img.crop((x0, y0, x1, y1))
    bearing_x = x0 - PAD
    bearing_y = (PAD + ascent) - y0
    return crop.tobytes(), w, h, bearing_x, bearing_y, advance


def build(ttf_path, size, out_path):
    font = ImageFont.truetype(ttf_path, size)
    ascent, descent = font.getmetrics()
    line_height = ascent + descent + 2
    glyphs = []
    for ch in CHARS:
        px, w, h, bx, by, adv = rasterise(font, ch)
        glyphs.append((ord(ch), px, w, h, bx, by, adv))
    # Shelf packing, glyphs already in codepoint order (deterministic).
    atlas = Image.new("L", (ATLAS_W, 64), 0)
    rows = []
    cx, cy, row_h = 0, 0, 0
    placed = []
    for cp, px, w, h, bx, by, adv in glyphs:
        if w == 0 or h == 0:
            placed.append((cp, 0, 0, 0, 0, bx, by, adv))
            continue
        if cx + w + PAD > ATLAS_W:
            cy += row_h + PAD
            cx, row_h = 0, 0
        if cy + h + PAD > atlas.height:
            # Grow without resampling: paste the old atlas into a new,
            # taller image (resize would stretch every glyph already
            # placed).
            grown = Image.new("L", (ATLAS_W, atlas.height + 128), 0)
            grown.paste(atlas, (0, 0))
            atlas = grown
        atlas.paste(Image.frombytes("L", (w, h), px), (cx, cy))
        placed.append((cp, cx, cy, w, h, bx, by, adv))
        cx += w + PAD
        row_h = max(row_h, h)
    atlas_h = cy + row_h + PAD
    atlas = atlas.crop((0, 0, ATLAS_W, atlas_h))
    data = atlas.tobytes()
    header = struct.pack(
        "<4sHHHHIII", MAGIC, VERSION, ascent, descent, line_height,
        len(placed), ATLAS_W, atlas_h)
    body = b"".join(
        struct.pack("<IhhHHhhH", cp, x, y, w, h, bx, by, adv)
        for (cp, x, y, w, h, bx, by, adv) in placed)
    with open(out_path, "wb") as f:
        f.write(header + body + data)
    print("wrote %s (%d glyphs, atlas %dx%d, %d bytes)"
          % (out_path, len(placed), ATLAS_W, atlas_h,
             len(header) + len(body) + len(data)))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_dir = os.path.join(os.path.dirname(here), "fonts")
    os.makedirs(out_dir, exist_ok=True)
    for ttf, size, name in SPECS:
        build(os.path.join(DEJAVU, ttf), size,
              os.path.join(out_dir, name))


if __name__ == "__main__":
    main()
