#!/usr/bin/env python3
"""Bake .twf bitmap font atlases from the system DejaVu TTFs (PIL).

Build-time only: the shipped main.py never imports PIL — it only
reads the .twf files this script produces. Written fresh for
news-image-20261204.

TWF1 file layout (integers are little-endian):
  bytes 0..3   magic b"TWF1"
  u16 glyph count, u16 line height, u16 ascent, u16 descent
  one 18-byte record per glyph:
      u32 codepoint, i16 x-offset, i16 y-offset, u16 width,
      u16 height, u16 advance, u32 bitmap offset
  then the bitmap blob: 8-bit alpha, width*height bytes per glyph,
  in the same order as the records. Offsets count from the blob start.
"""
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "fonts")
DEJAVU = "/usr/share/fonts/truetype/dejavu"

# Punctuation / symbols the page actually prints, beyond ASCII.
EXTRA = [
    0x2013,  # en dash
    0x2014,  # em dash
    0x2018, 0x2019,  # single quotes
    0x201C, 0x201D,  # double quotes
    0x2026,  # ellipsis
    0x00B0,  # degree
    0x00B7,  # middle dot
    0x00BD,  # one half
    0x00D7,  # multiplication sign
    0x00E9, 0x00E8,  # e acute/grave
    0x00F1,  # n tilde (El Nino)
    0x00FC, 0x00F6, 0x00E4,  # umlauts
    0x00DF,  # sharp s
    0x00E7,  # c cedilla
    0x2212,  # minus sign
    0x2265,  # greater-or-equal
    0x2192,  # right arrow
    0x2011,  # non-breaking hyphen
    0x00A0,  # non-breaking space
]
CODEPOINTS = list(range(32, 127)) + EXTRA

# (atlas name, TTF file, pixel size)
ATLASSES = [
    ("serif64", "DejaVuSerif-Bold.ttf", 64),
    ("serif31", "DejaVuSerif-Bold.ttf", 31),
    ("serif21", "DejaVuSerif-Bold.ttf", 21),
    ("sansb34", "DejaVuSans-Bold.ttf", 34),
    ("sansb16", "DejaVuSans-Bold.ttf", 16),
    ("sansb13", "DejaVuSans-Bold.ttf", 13),
    ("sans17", "DejaVuSans.ttf", 17),
    ("sans14", "DejaVuSans.ttf", 14),
    ("sans13", "DejaVuSans.ttf", 13),
    ("sans11", "DejaVuSans.ttf", 11),
]


def bake_one(name, ttf_path, size):
    font = ImageFont.truetype(ttf_path, size)
    ascent, descent = font.getmetrics()
    line_height = ascent + descent
    records = []
    blob = bytearray()
    pad = 10
    for cp in CODEPOINTS:
        ch = chr(cp)
        if cp in (32, 0xA0):
            adv = int(round(font.getlength(" ")))
            records.append((cp, 0, 0, 0, 0, adv, len(blob)))
            continue
        adv = int(round(font.getlength(ch)))
        # A probe canvas big enough for the whole line box; PIL draws
        # with the baseline at pad + ascent.
        probe = Image.new("L", (adv + 2 * pad + 8, line_height + 2 * pad), 0)
        ImageDraw.Draw(probe).text((pad, pad), ch, font=font, fill=255)
        box = probe.getbbox()
        if box is None:
            records.append((cp, 0, 0, 0, 0, adv, len(blob)))
            continue
        x0, y0, x1, y1 = box
        glyph = probe.crop(box)
        xoff = x0 - pad
        yoff = y0 - (pad + ascent)
        records.append((cp, xoff, yoff, x1 - x0, y1 - y0, adv, len(blob)))
        blob.extend(glyph.tobytes())
    out = bytearray(b"TWF1")
    out += struct.pack("<HHHH", len(records), line_height, ascent, descent)
    for rec in records:
        out += struct.pack("<IhhHHHI", *rec)
    out += blob
    os.makedirs(OUT_DIR, exist_ok=True)
    dest = os.path.join(OUT_DIR, name + ".twf")
    with open(dest, "wb") as fh:
        fh.write(out)
    print(f"{name}: {len(out)} bytes, line_height={line_height}, "
          f"glyphs={len(records)}")


def main():
    for name, ttf, size in ATLASSES:
        path = os.path.join(DEJAVU, ttf)
        if not os.path.exists(path):
            print("MISSING", path, file=sys.stderr)
            sys.exit(1)
        bake_one(name, path, size)


if __name__ == "__main__":
    main()
