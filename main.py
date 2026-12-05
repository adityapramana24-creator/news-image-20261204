#!/usr/bin/env python3
"""THE WORLD IN ONE DAY — Friday 4 December 2026.

Draws a full-colour one-page magazine of the day's world news as a
single 1024x1024 PNG using only the Python standard library.
Glyphs come from .twf bitmap atlases in fonts/ (baked at build time
by tools/gen_font.py). Deterministic: two runs are byte-identical.
Output: $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).

Written fresh for news-image-20261204. Every story is dated
4 December 2026 (or a 1–3 Dec event still leading the 4 Dec cycle);
the date-check box names the traps that are NOT 4 December.
"""
import os
import struct
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- PNG out

def _chunk(tag, data):
    body = struct.pack(">I", len(data)) + tag + data
    body += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return body


def encode_png(pix, w, h):
    """pix: bytearray of w*h*3 RGB bytes. One filter per row, best of
    Sub / Up by a cheap sum-of-absolute-residuals score."""
    raw = bytearray()
    stride = w * 3
    prev = bytes(stride)
    for y in range(h):
        row = bytes(pix[y * stride:(y + 1) * stride])
        sub = bytearray(stride)
        up = bytearray(stride)
        for i in range(stride):
            left = row[i - 3] if i >= 3 else 0
            sub[i] = (row[i] - left) & 0xFF
            up[i] = (row[i] - prev[i]) & 0xFF

        def score(buf):
            total = 0
            for v in buf:
                total += v if v < 128 else 256 - v
            return total

        if score(sub) <= score(up):
            raw.append(1)
            raw += sub
        else:
            raw.append(2)
            raw += up
        prev = row
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + _chunk(b"IEND", b""))

# ---------------------------------------------------------------- canvas

class Canvas:
    """A plain RGB pixel buffer with small flat-vector helpers.
    Nothing here clips: every scene must keep its own drawing
    inside the box it was given."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.pix = bytearray(w * h * 3)
        self.fill_rect(0, 0, w, h, bg)

    def set(self, x, y, col):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.pix[i] = col[0]
            self.pix[i + 1] = col[1]
            self.pix[i + 2] = col[2]

    def blend(self, x, y, col, a):
        if 0 <= x < self.w and 0 <= y < self.h and a > 0:
            i = (y * self.w + x) * 3
            if a >= 255:
                self.pix[i] = col[0]
                self.pix[i + 1] = col[1]
                self.pix[i + 2] = col[2]
            else:
                ia = 255 - a
                self.pix[i] = (self.pix[i] * ia + col[0] * a) // 255
                self.pix[i + 1] = (self.pix[i + 1] * ia + col[1] * a) // 255
                self.pix[i + 2] = (self.pix[i + 2] * ia + col[2] * a) // 255

    def fill_rect(self, x, y, w, h, col):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(col) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.pix[i:i + len(row)] = row

    def rect_outline(self, x, y, w, h, col, t=1):
        self.fill_rect(x, y, w, t, col)
        self.fill_rect(x, y + h - t, w, t, col)
        self.fill_rect(x, y, t, h, col)
        self.fill_rect(x + w - t, y, t, h, col)

    def circle(self, cx, cy, r, col):
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            rem = r * r - dy * dy
            if rem < 0:
                continue
            dx = int(rem ** 0.5)
            self.fill_rect(cx - dx, yy, 2 * dx + 1, 1, col)

    def ring(self, cx, cy, r, col, t=2):
        for yy in range(cy - r, cy + r + 1):
            dy = yy - cy
            rem = r * r - dy * dy
            if rem < 0:
                continue
            dx = int(rem ** 0.5)
            for xx in (cx - dx, cx + dx):
                for k in range(t):
                    self.set(xx + (k if xx >= cx else -k), yy, col)

    def line(self, x0, y0, x1, y1, col, t=1):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        r = t // 2
        for i in range(steps + 1):
            x = x0 + (x1 - x0) * i // steps
            y = y0 + (y1 - y0) * i // steps
            if r <= 0:
                self.set(x, y, col)
            else:
                self.circle(x, y, r, col)

    def dashed_line(self, x0, y0, x1, y1, col, t=1, dash=5, gap=4):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(steps + 1):
            if (i % (dash + gap)) < dash:
                x = x0 + (x1 - x0) * i // steps
                y = y0 + (y1 - y0) * i // steps
                self.set(x, y, col)

    def poly(self, pts, col):
        ys = [p[1] for p in pts]
        y0, y1 = max(0, min(ys)), min(self.h - 1, max(ys))
        n = len(pts)
        for yy in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                xa, ya = pts[i]
                xb, yb = pts[(i + 1) % n]
                if (ya <= yy < yb) or (yb <= yy < ya):
                    xs.append(xa + (yy - ya) * (xb - xa) / (yb - ya))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.fill_rect(int(xs[i]), yy,
                               int(xs[i + 1]) - int(xs[i]) + 1, 1, col)

    def tri(self, a, b, c, col):
        self.poly([a, b, c], col)

# ---------------------------------------------------------------- fonts

class Font:
    """One TWF1 atlas: header + per-glyph records + alpha blob."""

    def __init__(self, path):
        data = open(path, "rb").read()
        assert data[:4] == b"TWF1", path
        count, self.line_height, self.ascent, self.descent = \
            struct.unpack_from("<HHHH", data, 4)
        self.glyphs = {}
        off = 12
        recs = []
        for _ in range(count):
            cp, xoff, yoff, w, h, adv, doff = \
                struct.unpack_from("<IhhHHHI", data, off)
            recs.append((cp, xoff, yoff, w, h, adv, doff))
            off += 18
        blob = data[off:]
        for (cp, xoff, yoff, w, h, adv, doff) in recs:
            self.glyphs[cp] = (xoff, yoff, w, h, adv,
                               blob[doff:doff + w * h])

    def width(self, text):
        total = 0
        space = self.glyphs[32][4]
        for ch in text:
            g = self.glyphs.get(ord(ch))
            total += g[4] if g else space
        return total

    def draw(self, cv, x, y, text, col):
        """y is the baseline. Returns the x just past the last glyph."""
        cx = x
        for ch in text:
            g = self.glyphs.get(ord(ch))
            if g is None:
                g = self.glyphs[32]
            xoff, yoff, w, h, adv, bmp = g
            if w and h:
                gx = cx + xoff
                gy = y + yoff
                for row in range(h):
                    base = row * w
                    yy = gy + row
                    if 0 <= yy < cv.h:
                        for col_i in range(w):
                            a = bmp[base + col_i]
                            if a:
                                cv.blend(gx + col_i, yy, col, a)
            cx += adv
        return cx


def wrap(font, text, maxw):
    lines = []
    cur = ""
    for word in text.split(" "):
        trial = word if not cur else cur + " " + word
        if font.width(trial) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(cv, font, x, y_top, text, col, maxw, leading=None,
                 max_lines=None):
    """Draw text wrapped to maxw starting at y_top. Returns the y just
    below the last line drawn."""
    if leading is None:
        leading = font.line_height
    lines = wrap(font, text, maxw)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
    for i, ln in enumerate(lines):
        font.draw(cv, x, y_top + font.ascent + i * leading, ln, col)
    return y_top + len(lines) * leading

# ---------------------------------------------------------------- palette

PAPER = (247, 242, 231)
CARD = (255, 253, 247)
NAVY = (13, 40, 71)
NAVY2 = (22, 58, 99)
INK = (26, 26, 26)
GREY = (96, 92, 82)
LINE = (206, 198, 178)
RED = (190, 18, 38)
AMBER = (232, 160, 32)
GOLD = (214, 164, 32)
TEAL = (14, 124, 123)
GREEN = (38, 122, 54)
SKY = (168, 205, 228)
SKY2 = (120, 172, 208)

CHIP = {
    "OFFICIAL": (27, 78, 140),
    "CONFIRMED": (38, 122, 54),
    "REPORTED": (196, 118, 16),
    "CLAIM": (178, 34, 52),
    "FORECAST": (110, 74, 168),
    "SCHEDULED": (110, 74, 168),
    "TODAY": (14, 124, 123),
}

F = {}


def load_fonts(base):
    for name in ("serif64", "serif31", "serif21", "sansb34", "sansb16",
                 "sansb13", "sans17", "sans14", "sans13", "sans11"):
        F[name] = Font(os.path.join(base, "fonts", name + ".twf"))


def chip(cv, x_right, y, label):
    f = F["sansb13"]
    w = f.width(label) + 14
    col = CHIP.get(label, NAVY2)
    cv.fill_rect(x_right - w, y, w, 17, col)
    f.draw(cv, x_right - w + 7, y + f.ascent + 1, label, (255, 255, 255))
    return w


def badge(cv, cx, cy, num):
    cv.circle(cx, cy, 13, RED)
    cv.ring(cx, cy, 13, (255, 255, 255), 2)
    f = F["sansb16"]
    s = str(num)
    f.draw(cv, cx - f.width(s) // 2, cy + f.ascent // 2 - 1, s,
           (255, 255, 255))


def tag(cv, x_right, y, text, col=RED):
    f = F["sansb13"]
    w = f.width(text) + 12
    cv.fill_rect(x_right - w, y, w, 17, col)
    f.draw(cv, x_right - w + 6, y + f.ascent + 1, text, (255, 255, 255))

# ---------------------------------------------------------------- scenes
# Each scene draws strictly inside (x, y, w, h). Original flat
# vector drawings — no photographs, no copied bitmaps.


def scene_candles(cv, x, y, w, h):
    # Kyiv mourns: night sky, a dark hall, five candles, a flag
    # flying at half-mast.
    cv.fill_rect(x, y, w, h, (16, 26, 50))
    for i in range(18):                                       # stars
        cv.set(x + (i * 61) % w, y + (i * 29) % (h // 2),
               (210, 214, 230))
    ground = y + h - 12
    cv.fill_rect(x, ground, w, 12, (10, 14, 26))
    bx, bw = x + w // 5, (w * 3) // 5                         # dark hall
    cv.fill_rect(bx, ground - 44, bw, 44, (44, 52, 74))
    cv.poly([(bx - 6, ground - 44), (bx + bw + 6, ground - 44),
             (bx + bw // 2, ground - 62)], (34, 40, 60))
    for i in range(5):                                        # lit windows
        cv.fill_rect(bx + 12 + i * (bw - 24) // 4, ground - 34, 8, 12,
                     (250, 214, 120))
    for i in range(5):                                        # candles
        cx = x + w // 2 - 56 + i * 28
        cv.fill_rect(cx - 4, ground - 20, 8, 20, (244, 240, 226))
        cv.fill_rect(cx - 5, ground - 22, 10, 2, (200, 190, 170))
        cv.tri((cx - 3, ground - 23), (cx + 3, ground - 23),
               (cx, ground - 34), (240, 150, 40))
        cv.tri((cx - 1, ground - 24), (cx + 1, ground - 24),
               (cx, ground - 30), (252, 220, 110))
    px = x + w - 26                                           # flag pole
    cv.fill_rect(px, y + 8, 3, ground - y - 8, (180, 180, 180))
    cv.fill_rect(px + 3, y + 30, 26, 15, (250, 214, 90))      # half-mast
    cv.fill_rect(px + 3, y + 30, 26, 7, (70, 110, 200))


def scene_village(cv, x, y, w, h):
    # Papua highlands: hills, stilt houses, cooking smoke.
    cv.fill_rect(x, y, w, h, (176, 214, 232))
    cv.circle(x + w - 34, y + 18, 12, (250, 214, 90))         # sun
    cv.poly([(x, y + h - 18), (x + w // 3, y + h - 52),
             (x + 2 * w // 3, y + h - 18)], (110, 168, 110))
    cv.poly([(x + w // 3, y + h - 18), (x + 3 * w // 4, y + h - 58),
             (x + w, y + h - 18)], (88, 148, 92))
    cv.fill_rect(x, y + h - 18, w, 18, (70, 122, 74))         # valley floor
    for i, hx in enumerate((x + 24, x + w // 2 - 22, x + w - 78)):
        hy = y + h - 18
        cv.fill_rect(hx, hy - 22, 44, 22, (222, 196, 150))    # house
        cv.poly([(hx - 5, hy - 22), (hx + 49, hy - 22),
                 (hx + 22, hy - 38)], (150, 80, 50))          # roof
        cv.fill_rect(hx + 18, hy - 12, 9, 12, (90, 60, 40))   # door
        if i == 1:                                            # smoke
            cv.circle(hx + 38, hy - 46, 6, (200, 200, 200))
            cv.circle(hx + 42, hy - 56, 8, (214, 214, 214))
    cv.fill_rect(x + 8, y + h - 30, 3, 12, (110, 80, 50))     # tree
    cv.circle(x + 9, y + h - 36, 8, (60, 130, 70))


def scene_jet(cv, x, y, w, h):
    # F-16 down over Hormuz: jet, parachute, drone boat on the sea.
    sea = y + (h * 55) // 100
    cv.fill_rect(x, y, w, sea - y, (150, 196, 226))           # sky
    cv.fill_rect(x, sea, w, y + h - sea, (24, 88, 138))       # sea
    for i in range(6):                                        # wave marks
        wx = x + 10 + (i * 53) % (w - 24)
        cv.line(wx, sea + 10 + (i * 7) % 18, wx + 12,
                sea + 10 + (i * 7) % 18, (120, 180, 210), 2)
    jx, jy = x + 26, y + 16                                   # jet, diving
    cv.poly([(jx, jy + 6), (jx + 74, jy + 26), (jx + 66, jy + 32),
             (jx - 2, jy + 14)], (52, 58, 66))                # fuselage
    cv.poly([(jx + 30, jy + 12), (jx + 52, jy + 34),
             (jx + 40, jy + 36)], (40, 46, 54))               # wing
    cv.poly([(jx + 62, jy + 22), (jx + 78, jy + 18),
             (jx + 76, jy + 28)], (40, 46, 54))               # tail fin
    cv.circle(jx + 6, jy + 9, 3, (200, 220, 240))             # canopy
    for i in range(3):                                        # smoke trail
        cv.circle(jx - 8 - i * 10, jy + 2 - i * 2, 4,
                  (190, 190, 190))
    px = x + (w * 3) // 4                                     # parachute
    py = y + 22
    # Upper half of an r=18 circle, as literal offsets (15-degree steps).
    dome = [(-18, 0), (-17, -5), (-16, -9), (-13, -13), (-9, -16),
            (-5, -17), (0, -18), (5, -17), (9, -16), (13, -13),
            (16, -9), (17, -5), (18, 0)]
    cv.poly([(px + dx, py + dy) for dx, dy in dome],
            (240, 240, 244))                                  # canopy dome
    cv.line(px - 18, py, px + 18, py, (200, 60, 50), 2)       # canopy rim
    for dx in (-14, 0, 14):
        cv.line(px + dx, py + 14, px + dx // 3, py + 30, (120, 120, 120), 1)
    cv.circle(px, py + 32, 4, (70, 52, 40))                  # pilot
    bx = x + 24                                               # drone boat
    by = sea + (y + h - sea) // 2
    cv.poly([(bx, by), (bx + 56, by), (bx + 46, by + 10),
             (bx + 10, by + 10)], (200, 200, 200))
    cv.fill_rect(bx + 24, by - 12, 3, 12, (90, 90, 90))
    cv.circle(bx + 25, by - 14, 4, (250, 214, 90))


def scene_chart(cv, x, y, w, h):
    # AI rout: a line chart falling hard.
    cv.fill_rect(x, y, w, h, (18, 32, 54))
    for i in range(1, 4):                                     # grid
        cv.line(x + 4, y + i * h // 4, x + w - 4, y + i * h // 4,
                (44, 62, 88), 1)
    pts = [(x + 8, y + 5), (x + w // 3, y + h // 4),
           (x + 2 * w // 3, y + h // 2), (x + w - 14, y + h - 6)]
    for a, b in zip(pts, pts[1:]):
        cv.line(a[0], a[1], b[0], b[1], (232, 70, 60), 3)
    ex, ey = pts[-1]
    cv.poly([(ex, ey), (ex + 12, ey - 2), (ex + 2, ey + 10)],
            (232, 70, 60))
    for px, py in pts[:-1]:
        cv.circle(px, py, 3, (250, 214, 90))


def scene_bars(cv, x, y, w, h):
    # Payrolls: bars shrinking, the last one below zero.
    cv.fill_rect(x, y, w, h, (240, 238, 230))
    base = y + h // 2
    cv.line(x + 4, base, x + w - 4, base, (120, 120, 120), 2)
    vals = [(16, (30, 90, 140)), (12, (30, 90, 140)),
            (8, (30, 90, 140)), (-12, (196, 30, 40))]
    bw = (w - 24) // len(vals)
    for i, (v, col) in enumerate(vals):
        bx = x + 12 + i * bw
        if v >= 0:
            cv.fill_rect(bx, base - v, bw - 6, v, col)
        else:
            cv.fill_rect(bx, base, bw - 6, -v, col)


def scene_bank(cv, x, y, w, h):
    # RBI: a columned central-bank building.
    cv.fill_rect(x, y, w, h, (232, 226, 210))
    cx = x + w // 2
    cv.poly([(cx - 52, y + 10), (cx + 52, y + 10), (cx, y + 2)],
            (150, 132, 100))
    for i in range(4):
        colx = cx - 44 + i * 26
        cv.fill_rect(colx, y + 12, 7, h - 20, (250, 246, 236))
    cv.fill_rect(cx - 52, y + 12, 104, 3, (150, 132, 100))
    cv.fill_rect(cx - 8, y + h - 14, 16, 8, (110, 80, 60))    # door
    cv.fill_rect(x + 8, y + h - 6, w - 16, 3, (150, 132, 100))
    cv.circle(x + w - 18, y + 8, 5, (214, 164, 32))           # coin


def scene_reactor(cv, x, y, w, h):
    # Sarov: a research building, a warning triangle, thin smoke.
    # Deliberately NO mushroom cloud: the IAEA says it was not a
    # nuclear incident.
    cv.fill_rect(x, y, w, h, (214, 220, 224))
    bx = x + 10
    cv.fill_rect(bx, y + 12, w - 70, h - 12, (170, 178, 186))
    cv.circle(bx + (w - 70) // 2, y + 12, 9, (140, 150, 158))  # dome
    for i in range(3):
        cv.fill_rect(bx + 8 + i * 16, y + 18, 9, 8, (240, 230, 170))
    cx = x + w - 26                                           # chimney
    cv.fill_rect(cx, y + 6, 8, h - 6, (120, 126, 132))
    cv.circle(cx + 4, y + 2, 3, (226, 226, 226))
    cv.circle(cx + 10, y + 4, 2, (226, 226, 226))
    tx, ty = x + w - 44, y + h - 16                          # warning
    cv.tri((tx, ty), (tx + 18, ty), (tx + 9, ty - 14),
           (240, 190, 40))
    cv.fill_rect(tx + 8, ty - 11, 2, 7, (30, 30, 30))
    cv.set(tx + 9, ty - 2, (30, 30, 30))


def scene_boat(cv, x, y, w, h):
    # Tunisia: an overturned hull, heads in the water.
    mid = y + h // 2
    cv.fill_rect(x, y, w, mid - y, (146, 196, 224))           # sky
    cv.circle(x + w - 22, y + 10, 8, (250, 214, 90))          # sun
    cv.fill_rect(x, mid, w, y + h - mid, (28, 96, 140))       # sea
    for i in range(5):                                        # wave crests
        wx = x + 8 + (i * 37) % (w - 20)
        wy = mid + 5 + (i * 11) % (h // 2 - 8)
        cv.line(wx, wy, wx + 10, wy - 3, (170, 216, 238), 2)
        cv.line(wx + 10, wy - 3, wx + 20, wy, (170, 216, 238), 2)
    hx, hy = x + w // 2, mid + 3                             # capsized hull
    cv.poly([(hx - 52, hy), (hx + 52, hy), (hx + 30, hy - 14),
             (hx - 30, hy - 14)], (216, 110, 40))
    cv.fill_rect(hx - 28, hy - 19, 56, 5, (150, 66, 30))      # keel
    cv.line(hx - 40, hy - 13, hx - 58, hy - 28, (90, 90, 90), 2)
    for dx in (-34, -10, 16, 38):                             # heads
        cv.circle(hx + dx, hy + 8, 4, (70, 52, 40))
    cv.poly([(x + 6, y + h - 6), (x + 34, y + h - 16),
             (x + 58, y + h - 6)], (238, 226, 196))           # far shore


def scene_gavel(cv, x, y, w, h):
    # Bolton: a courthouse and a gavel.
    cv.fill_rect(x, y, w, h, (232, 226, 210))
    bx, bw = x + 10, w - 66
    cv.poly([(bx, y + 10), (bx + bw, y + 10), (bx + bw // 2, y + 2)],
            (150, 132, 100))
    for i in range(3):
        cv.fill_rect(bx + 6 + i * (bw - 12) // 2, y + 12, 6, h - 20,
                     (250, 246, 236))
    cv.fill_rect(bx, y + h - 6, bw, 3, (150, 132, 100))
    gx, gy = x + w - 46, y + 8                                # gavel
    cv.line(gx, gy, gx + 22, gy + 20, (120, 84, 40), 4)
    cv.fill_rect(gx - 4, gy - 2, 14, 8, (150, 104, 52))
    cv.fill_rect(gx + 12, gy + 14, 14, 8, (150, 104, 52))


def scene_scales(cv, x, y, w, h):
    # Yoon: the scales of justice.
    cv.fill_rect(x, y, w, h, (234, 230, 216))
    cx = x + w // 2
    cv.fill_rect(cx - 2, y + 6, 4, h - 12, (120, 96, 50))
    cv.fill_rect(cx - 30, y + 5, 60, 3, (120, 96, 50))
    cv.circle(cx, y + 4, 3, (120, 96, 50))
    for sgn in (-1, 1):
        px = cx + sgn * 28
        cv.line(px, y + 8, px - 7, y + 20, (120, 96, 50), 2)
        cv.line(px, y + 8, px + 7, y + 20, (120, 96, 50), 2)
        cv.poly([(px - 10, y + 20), (px + 10, y + 20), (px, y + 28)],
                (170, 140, 80))
    cv.fill_rect(cx - 18, y + h - 5, 36, 3, (120, 96, 50))


def scene_plane(cv, x, y, w, h):
    # Havana: a small plane dropping leaflets.
    cv.fill_rect(x, y, w, h, (168, 205, 228))
    cv.circle(x + 22, y + 8, 6, (244, 248, 252))              # clouds
    cv.circle(x + w - 30, y + 6, 7, (244, 248, 252))
    px, py = x + w // 2 - 30, y + 6                           # plane
    cv.fill_rect(px, py + 4, 52, 7, (240, 240, 240))
    cv.poly([(px + 52, py + 4), (px + 62, py + 7),
             (px + 52, py + 11)], (220, 60, 50))
    cv.poly([(px + 18, py + 4), (px + 30, py - 3),
             (px + 34, py + 4)], (200, 200, 200))
    cv.poly([(px + 20, py + 11), (px + 30, py + 18),
             (px + 34, py + 11)], (200, 200, 200))
    for i, (lx, ly) in enumerate(((px + 8, py + 18), (px + 22, py + 22),
                                  (px + 36, py + 19), (px + 48, py + 24),
                                  (px + 14, py + 27))):
        cv.fill_rect(lx, ly, 6, 4, (255, 255, 255))           # leaflets


def scene_climate(cv, x, y, w, h):
    # El Nino: temperature bars climbing past 2C.
    cv.fill_rect(x, y, w, h, (250, 246, 236))
    base = y + h - 6
    cv.line(x + 22, base, x + w - 4, base, (120, 120, 120), 2)
    vals = [0.92, 0.98, 1.05, 1.12, 1.21, 1.33, 1.44, 1.58, 1.76, 2.05]
    bw = (w - 40) // len(vals)
    for i, v in enumerate(vals):
        bh = int((v / 2.2) * (h - 12))
        if v < 1.5:
            col = (232, 160, 32)
        elif v < 2.0:
            col = (224, 108, 32)
        else:
            col = (196, 30, 40)
        cv.fill_rect(x + 26 + i * bw, base - bh, bw - 2, bh, col)
    for frac, lab in ((1.0, "1C"), (1.5, "1.5C"), (2.0, "2C")):
        yy = base - int((frac / 2.2) * (h - 12))
        cv.dashed_line(x + 22, yy, x + w - 4, yy, (150, 60, 60), 1, 4, 3)
        F["sans11"].draw(cv, x + 1, yy + 4, lab, (150, 60, 60))


def scene_train(cv, x, y, w, h):
    # Italy: a train stopped at a platform.
    cv.fill_rect(x, y, w, h, (196, 222, 235))                 # sky
    cv.poly([(x, y + h - 12), (x + w // 3, y + 6),
             (x + w // 2, y + h - 12)], (140, 178, 150))
    cv.poly([(x + w // 3, y + h - 12), (x + 2 * w // 3, y + 2),
             (x + w, y + h - 12)], (116, 160, 128))
    cv.fill_rect(x, y + h - 10, w, 10, (104, 96, 84))         # platform
    cv.fill_rect(x, y + h - 3, w, 2, (60, 56, 50))            # rail
    tx, ty = x + 12, y + h - 26                               # train body
    tw, th = w - 24, 14
    cv.fill_rect(tx, ty, tw, th, (38, 92, 62))
    cv.fill_rect(tx, ty, tw, 3, (196, 30, 44))                # red stripe
    cv.fill_rect(tx + tw - 16, ty + 1, 14, th - 2, (30, 76, 52))
    for i in range(5):                                        # windows
        cv.fill_rect(tx + 6 + i * (tw - 28) // 4, ty + 5, 8, 5,
                     (214, 238, 246))
    for i in range(5):                                        # wheels
        cv.circle(tx + 10 + i * (tw - 20) // 4, ty + th + 1, 3,
                  (40, 40, 44))


SCENES = {
    "candles": scene_candles, "village": scene_village,
    "jet": scene_jet, "chart": scene_chart, "bars": scene_bars,
    "bank": scene_bank, "reactor": scene_reactor, "boat": scene_boat,
    "gavel": scene_gavel, "scales": scene_scales,
    "plane": scene_plane, "climate": scene_climate,
    "train": scene_train,
}

# ---------------------------------------------------------------- world map
# Simplified continent outlines as (lon, lat) polygons, drawn
# equirectangular: x = (lon + 180) / 360 * w, y = (78 - lat) / 140 * h.

CONTINENTS = [
    [(-168, 66), (-140, 70), (-125, 72), (-110, 68), (-95, 70), (-85, 66),
     (-80, 62), (-78, 58), (-85, 55), (-90, 50), (-80, 45), (-70, 44),
     (-66, 45), (-60, 46), (-65, 50), (-78, 42), (-75, 38), (-76, 34),
     (-80, 31), (-81, 25), (-84, 29), (-89, 29), (-94, 29), (-97, 26),
     (-97, 22), (-94, 18), (-90, 20), (-87, 16), (-83, 15), (-79, 9),
     (-81, 12), (-87, 13), (-92, 15), (-97, 18), (-102, 20), (-105, 24),
     (-110, 28), (-114, 32), (-117, 34), (-122, 38), (-124, 44), (-124, 48),
     (-130, 54), (-140, 60), (-152, 60), (-162, 62)],
    [(-79, 9), (-72, 11), (-64, 10), (-55, 6), (-50, 0), (-44, -3),
     (-35, -8), (-38, -14), (-40, -20), (-48, -26), (-56, -33), (-62, -39),
     (-65, -45), (-67, -52), (-69, -55), (-72, -52), (-73, -44), (-73, -37),
     (-71, -30), (-70, -20), (-75, -15), (-79, -8), (-80, -4), (-77, 3)],
    [(-9, 43), (-2, 48), (-5, 50), (0, 52), (5, 53), (8, 55), (8, 57),
     (12, 56), (18, 56), (21, 60), (24, 62), (30, 64), (32, 68), (45, 68),
     (60, 69), (75, 70), (90, 72), (105, 72), (120, 71), (135, 72),
     (150, 70), (162, 66), (170, 66), (178, 65), (178, 60), (162, 58),
     (156, 52), (142, 50), (140, 44), (134, 42), (128, 40), (122, 38),
     (120, 34), (121, 30), (118, 26), (110, 22), (108, 16), (106, 9),
     (103, 2), (100, 7), (98, 12), (94, 16), (90, 21), (86, 20), (80, 15),
     (76, 9), (72, 18), (68, 22), (64, 25), (58, 25), (54, 26), (50, 28),
     (48, 30), (50, 26), (54, 24), (58, 23), (59, 19), (55, 17), (48, 14),
     (44, 12), (40, 14), (38, 20), (36, 28), (34, 31), (30, 34), (28, 36),
     (30, 41), (24, 40), (20, 40), (16, 38), (12, 42), (8, 44), (3, 42),
     (0, 39), (-2, 37), (-6, 36), (-9, 38)],
    [(-6, 35), (0, 36), (10, 37), (20, 32), (30, 31), (32, 31), (34, 28),
     (36, 22), (38, 20), (40, 15), (43, 12), (48, 11), (51, 12), (48, 8),
     (42, -2), (40, -10), (38, -18), (36, -24), (34, -28), (28, -33),
     (20, -35), (18, -32), (16, -28), (14, -22), (13, -16), (12, -8),
     (13, -2), (9, 0), (9, 4), (4, 6), (-4, 5), (-8, 4), (-13, 7),
     (-17, 12), (-17, 16), (-16, 21), (-13, 27), (-10, 31)],
    [(113, -22), (114, -30), (118, -35), (124, -33), (130, -32), (134, -33),
     (138, -35), (141, -38), (146, -39), (150, -37), (153, -30), (153, -25),
     (150, -22), (146, -18), (143, -12), (142, -11), (137, -12), (135, -15),
     (132, -12), (129, -14), (126, -14), (122, -17), (117, -20)],
    [(-2, 50), (-4, 53), (-6, 56), (-3, 58), (-1, 55), (0, 52)],  # Britain
    [(127, 34), (129, 36), (130, 38), (128, 40), (126, 38), (126, 35)],  # Korea
    [(130, 31), (133, 34), (137, 35), (140, 36), (141, 40), (141, 44),
     (140, 44), (139, 39), (136, 36), (132, 33), (130, 32)],  # Japan
    [(95, 5), (98, 3), (101, 1), (104, 2), (103, 5), (99, 7), (96, 6)],  # Malaya
    [(106, -6), (110, -7), (114, -7), (118, -8), (114, -9), (108, -8)],  # Java
]


def draw_map(cv, x, y, w, h, pins):
    cv.fill_rect(x, y, w, h, (222, 234, 238))
    for cont in CONTINENTS:
        pts = [(x + int((lon + 180) / 360.0 * w),
                y + int((78 - lat) / 140.0 * h)) for lon, lat in cont]
        cv.poly(pts, (168, 198, 158))
    for num, lon, lat in pins:
        px = x + int((lon + 180) / 360.0 * w)
        py = y + int((78 - lat) / 140.0 * h)
        cv.circle(px, py, 8, RED)
        s = str(num)
        F["sans11"].draw(cv, px - F["sans11"].width(s) // 2, py + 4, s,
                         (255, 255, 255))

# ---------------------------------------------------------------- content

NUMBERS = [
    ("62", "Papua riot dead, police toll"),
    ("13", "mourned in Kyiv"),
    ("−5.0%", "Seoul's KOSPI, one day"),
    ("−6,000", "US jobs in November"),
    ("6.00%", "India repo rate, +0.5 pt"),
    ("41.1°C", "Sydney heat, Friday"),
]

TIMELINE = [
    ("MORNING", "RBI hike"),
    ("13:30 UTC", "US payrolls"),
    ("14:00 UTC", "Chess Game 9"),
    ("20:05 UTC", "TSMC $100bn"),
]

HEROES = []
CARDS = []
ALSO = []
DATE_CHECK = ""
PINS = []


def fill_content():
    global HEROES, CARDS, ALSO, DATE_CHECK, PINS
    HEROES = [
        dict(num=1, scene="candles", tag="13 MOURNED",
             kicker="UKRAINE · WAR",
             headline="Kyiv mourns 13 killed in strikes",
             body="Half-mast flags Friday for 13 dead in 2–3 Dec strikes; "
                  "missiles hit again Friday night.",
             why="Klitschko: Kyiv \u201cwill not be broken\u201d.",
             source="REUTERS · KYIV CITY", label="CONFIRMED"),
        dict(num=2, scene="village", tag="62 DEAD",
             kicker="PAPUA · RIOTS",
             headline="Papua riot toll rises to 62 dead",
             body="Police: 62 dead, 69 hurt, 11,000+ displaced; "
                  "Wamena worst, 39 dead.",
             why="Unrest since 2 Dec.",
             source="REUTERS · POLRI", label="OFFICIAL"),
        dict(num=3, scene="jet", tag="PILOT RESCUED",
             kicker="HORMUZ · US–IRAN",
             headline="F-16 down over Strait of Hormuz",
             body="Pilot rescued by a drone boat off Oman; cause disputed "
                  "— missile or friendly fire.",
             why="The day's most-covered story.",
             source="WSJ · CNN · CENTCOM", label="CONFIRMED"),
    ]
    CARDS = [
        dict(num=4, scene="chart", tag="−5.0%", kicker="MARKETS · AI",
             headline="AI rout: KOSPI drops 5%",
             body="Nvidia −7.8% on delayed 10-Q; Nasdaq −2.4%.",
             source="WSJ", label="CONFIRMED"),
        dict(num=5, scene="bars", tag="−6,000", kicker="USA · JOBS",
             headline="US payrolls fall 6,000",
             body="Nov −6,000 vs +90,000 expected; jobless 4.0%.",
             source="BLS · REUTERS", label="OFFICIAL"),
        dict(num=6, scene="bank", tag="+0.50 PT", kicker="INDIA · RATES",
             headline="RBI lifts repo rate 0.5 pt",
             body="+50 bps to 6.00% from 5.50%; inflation high.",
             source="RBI · REUTERS", label="OFFICIAL"),
        dict(num=7, scene="reactor", tag="5 DEAD",
             kicker="RUSSIA · NUCLEAR",
             headline="Blast at Sarov arms centre",
             body="5 dead Thursday; IAEA: not nuclear, no radiation.",
             source="REUTERS", label="CONFIRMED"),
        dict(num=8, scene="boat", tag="23 DEAD",
             kicker="TUNISIA · MIGRATION",
             headline="Boat sinks off Tunisia",
             body="23 African migrants dead en route to Italy.",
             source="AFP · REUTERS", label="CONFIRMED"),
        dict(num=9, scene="gavel", tag="6 MONTHS", kicker="USA · JUSTICE",
             headline="Bolton jailed for 6 months",
             body="Jailed over classified info; fined $2.25m.",
             source="CNN · AP", label="CONFIRMED"),
        dict(num=10, scene="scales", tag="23 YEARS",
             kicker="S. KOREA · JUSTICE",
             headline="Yoon's term cut to 23 years",
             body="Court cuts ex-president's term from 30 years.",
             source="REUTERS", label="OFFICIAL"),
        dict(num=11, scene="plane", tag="LEAFLETS", kicker="CUBA · AIRSPACE",
             headline="Leaflets over Havana",
             body="Pilot drops free-election leaflets; Cuba condemns.",
             source="AP", label="CONFIRMED"),
        dict(num=12, scene="climate", tag="+3.7°C",
             kicker="GLOBAL · CLIMATE",
             headline="El Niño hits record high",
             body="WMO: Pacific +3.7°C; Nov 2°C over pre-industrial.",
             source="WMO · AFP", label="OFFICIAL"),
        dict(num=13, scene="train", tag="24-HOUR", kicker="ITALY · STRIKE",
             headline="24-hour strike hits Italy",
             body="Unions halt trains, flights and schools Friday.",
             source="REUTERS", label="CONFIRMED"),
    ]
    ALSO = [
        dict(num=14, lead="TSMC", text="adds $100bn US chip bet",
             source="REUTERS"),
        dict(num=15, lead="KIM", text="wraps up first China state visit",
             source="REUTERS"),
        dict(num=16, lead="MANILA", text="Sara Duterte testifies at trial",
             source="RAPPLER"),
        dict(num=17, lead="CHESS", text="Sindarov leads Gukesh 5½–3½",
             source="FIDE"),
        dict(num=18, lead="GAZA", text="stabilisation force in 30–60 days",
             source="AP"),
        dict(num=19, lead="PARIS",
             text="fake Macron transcript: envoys called", source="AP"),
        dict(num=20, lead="PARIS",
             text="40 nations tighten shadow-fleet net", source="AP"),
        dict(num=21, lead="BRUSSELS", text="EU cuts Russian visas",
             source="EURONEWS"),
        dict(num=22, lead="KYIV", text="Kyiv says it hit Sverdlov plant",
             source="REUTERS"),
        dict(num=23, lead="BEIRUT",
             text="Hezbollah 'day of rage', 13 held", source="REUTERS"),
        dict(num=24, lead="MONTEVIDEO", text="Mercosur chair to Milei",
             source="REUTERS"),
        dict(num=25, lead="NEPAL", text="disaster toll now 5,366",
             source="REUTERS"),
        dict(num=26, lead="HONG KONG", text="Abby Choi killers get life",
             source="REUTERS"),
        dict(num=27, lead="DOORDASH", text="reveals AI-tool breach",
             source="CYBERSEC DIVE"),
        dict(num=28, lead="DC", text="Trump signs energy law; 63 pardons",
             source="AP"),
        dict(num=29, lead="WASHINGTON", text="China hackers hit CIA, FBI",
             source="NYT"),
        dict(num=30, lead="SYDNEY", text="bakes at 41.1°C",
             source="REUTERS"),
        dict(num=31, lead="PNG", text="Bougainville independence rejected",
             source="REUTERS"),
        dict(num=32, lead="CONGO", text="rebels advance; Ebola tops 6,000",
             source="AP/WHO"),
        dict(num=33, lead="CHANNEL", text="schoolgirl dies in crossing",
             source="BBC"),
        dict(num=34, lead="BAGHDAD", text="Sadr crowd fills Tahrir Sq",
             source="AL JAZEERA"),
        dict(num=35, lead="OTTAWA", text="Carney: Canada to miss 2030 goal",
             source="AP"),
        dict(num=36, lead="DC", text="Hasan execution can proceed",
             source="REUTERS"),
        dict(num=37, lead="SPORT", text="Wembanyama 40; Scheffler leads",
             source="ESPN"),
    ]
    DATE_CHECK = ("\u201c3 tankers hit mines\u201d: 1–2 Dec claim — Hormuz "
                  "story is the F-16 · Kim left 3 Dec 21:00 UTC · Huang "
                  "testified 3 Dec — Nvidia news is the delayed 10-Q · "
                  "Kyiv strikes 2–3 Dec, mourning only · Waltz press "
                  "secretary announced 5 Dec")
    PINS = [
        (1, 30.5, 50.4), (2, 140.7, -2.5), (3, 56.3, 26.5),
        (4, -74.0, 40.7), (5, -77.0, 38.9), (6, 72.8, 19.1),
        (7, 43.3, 54.9), (8, 11.0, 35.5), (9, -76.9, 39.0),
        (10, 127.0, 37.5), (11, -82.4, 23.1), (12, -150.0, 0.0),
        (13, 12.5, 41.9),
    ]

# ---------------------------------------------------------------- layout

def hero_box(cv, x, y, w, h, it):
    cv.fill_rect(x, y, w, h, CARD)
    cv.rect_outline(x, y, w, h, LINE, 1)
    sh = 96
    SCENES[it["scene"]](cv, x + 1, y + 1, w - 2, sh)
    if it.get("tag"):
        tag(cv, x + w - 6, y + sh - 21, it["tag"])
    badge(cv, x + 16, y + 14, it["num"])
    ky = y + sh + 5
    F["sansb13"].draw(cv, x + 10, ky + F["sansb13"].ascent, it["kicker"],
                      RED)
    hy = ky + 18
    end = draw_wrapped(cv, F["serif31"], x + 10, hy, it["headline"], INK,
                       w - 20, 35, 2)
    by = end + 3
    end = draw_wrapped(cv, F["sans14"], x + 10, by, it["body"],
                       (52, 50, 46), w - 20, 17, 2)
    if it.get("why"):
        wy = end + 5
        lab = "WHY IT MATTERS "
        F["sansb13"].draw(cv, x + 10, wy + F["sansb13"].ascent, lab, NAVY2)
        lw = F["sansb13"].width(lab)
        draw_wrapped(cv, F["sans13"], x + 10 + lw, wy + 1, it["why"],
                     (52, 50, 46), w - 20 - lw, 15, 1)
    fy = y + h - 18
    F["sans11"].draw(cv, x + 10, fy + F["sans11"].ascent, it["source"], GREY)
    chip(cv, x + w - 8, fy, it["label"])


def card_box(cv, x, y, w, h, it):
    cv.fill_rect(x, y, w, h, CARD)
    cv.rect_outline(x, y, w, h, LINE, 1)
    sh = 36
    SCENES[it["scene"]](cv, x + 1, y + 1, w - 2, sh)
    if it.get("tag"):
        tag(cv, x + w - 4, y + sh - 19, it["tag"])
    badge(cv, x + 13, y + 12, it["num"])
    ky = y + sh + 4
    F["sansb13"].draw(cv, x + 8, ky + F["sansb13"].ascent, it["kicker"],
                      RED)
    hy = ky + 17
    end = draw_wrapped(cv, F["serif21"], x + 8, hy, it["headline"], INK,
                       w - 16, 21, 2)
    by = end + 1
    draw_wrapped(cv, F["sans13"], x + 8, by, it["body"], (52, 50, 46),
                 w - 16, 12, 2)
    fy = y + h - 16
    F["sans11"].draw(cv, x + 8, fy + F["sans11"].ascent, it["source"], GREY)
    chip(cv, x + w - 6, fy, it["label"])


def build_page():
    cv = Canvas(W, H, PAPER)
    # ---- masthead, with the UTC timeline inside it
    cv.fill_rect(0, 0, W, 140, NAVY)
    F["sansb16"].draw(cv, 16, 24, "THE WORLD IN ONE DAY", AMBER)
    r1 = "37 STORIES · 12 REGIONS"
    r2 = "13 DRAWN SCENES · EVERY STORY SOURCED"
    F["sansb13"].draw(cv, W - 16 - F["sansb13"].width(r1), 18, r1,
                      (255, 255, 255))
    F["sansb13"].draw(cv, W - 16 - F["sansb13"].width(r2), 36, r2,
                      (255, 255, 255))
    F["serif64"].draw(cv, 14, 94, "Friday 4 December 2026",
                      (255, 255, 255))
    sub = ("Kyiv mourns 13 · F-16 down over Hormuz, pilot rescued · "
           "Papua toll hits 62 · AI stocks rout · US jobs −6,000")
    F["sans17"].draw(cv, 16, 118, sub, (196, 216, 238))
    tx = 14
    for when, what in TIMELINE:
        cv.fill_rect(tx, 126, 3, 11, RED)
        F["sansb13"].draw(cv, tx + 7, 126 + F["sansb13"].ascent, when,
                          AMBER)
        wx = tx + 7 + F["sansb13"].width(when) + 5
        F["sans11"].draw(cv, wx, 126 + F["sans11"].ascent + 1, what,
                         (220, 230, 244))
        tx = wx + F["sans11"].width(what) + 10
    cv.fill_rect(0, 140, W, 4, RED)
    # ---- numbers strip
    cv.fill_rect(0, 144, W, 46, NAVY2)
    cw = W // 6
    for i, (val, lab) in enumerate(NUMBERS):
        x = i * cw + 14
        F["sansb34"].draw(cv, x, 172, val, (255, 255, 255))
        F["sans11"].draw(cv, x + 2, 187, lab, (196, 216, 238))
        if i:
            cv.fill_rect(i * cw, 150, 1, 34, (70, 110, 150))
    # ---- heroes
    hy = 198
    hh = 272
    hw = (W - 28 - 2 * 14) // 3
    for i, it in enumerate(HEROES):
        hero_box(cv, 14 + i * (hw + 14), hy, hw, hh, it)
    # ---- cards
    cy = hy + hh + 8
    ch = 146
    cw5 = (W - 28 - 4 * 10) // 5
    for r in range(2):
        for cix in range(5):
            it = CARDS[r * 5 + cix]
            card_box(cv, 14 + cix * (cw5 + 10), cy + r * (ch + 6),
                     cw5, ch, it)
    # ---- bottom band: map + ALSO
    by = cy + 2 * ch + 14
    bh = 946 - by
    cv.fill_rect(14, by, 300, bh, CARD)
    cv.rect_outline(14, by, 300, bh, LINE, 1)
    F["sansb13"].draw(cv, 22, by + 5 + F["sansb13"].ascent,
                      "THE DAY ON THE MAP", NAVY)
    draw_map(cv, 22, by + 26, 284, bh - 52, PINS)
    F["sans11"].draw(cv, 22, by + bh - 15,
                     "Pins 1–13 match the stories above.", GREY)
    ax = 326
    aw = W - 14 - ax
    cv.fill_rect(ax, by, aw, bh, CARD)
    cv.rect_outline(ax, by, aw, bh, LINE, 1)
    F["sansb13"].draw(cv, ax + 10, by + 5 + F["sansb13"].ascent,
                      "ALSO ON FRIDAY 4 DECEMBER", NAVY)
    cnt = "%d MORE STORIES" % len(ALSO)
    F["sansb13"].draw(cv, ax + aw - 10 - F["sansb13"].width(cnt),
                      by + 5 + F["sansb13"].ascent, cnt, RED)
    colw = (aw - 30) // 2
    per = (len(ALSO) + 1) // 2
    for ci in range(2):
        x0 = ax + 10 + ci * (colw + 10)
        yy = by + 28
        for it in ALSO[ci * per:(ci + 1) * per]:
            num = "%d " % it["num"]
            F["sansb13"].draw(cv, x0, yy + F["sansb13"].ascent - 3, num,
                              RED)
            nx = x0 + F["sansb13"].width(num)
            line = it["lead"] + " " + it["text"] + " — " + it["source"]
            draw_wrapped(cv, F["sans11"], nx, yy, line, (52, 50, 46),
                         x0 + colw - nx, 11, 1)
            yy += 11
    # ---- date check
    dy = 950
    cv.fill_rect(14, dy, W - 28, 34, (252, 244, 238))
    cv.rect_outline(14, dy, W - 28, 34, RED, 2)
    lab = "DATE CHECK — NOT 4 DEC: "
    F["sansb13"].draw(cv, 22, dy + 8 + F["sansb13"].ascent, lab, RED)
    dx = 22 + F["sansb13"].width(lab)
    draw_wrapped(cv, F["sans13"], dx, dy + 3, DATE_CHECK, (90, 40, 40),
                 W - 28 - dx - 8, 15, 2)
    # ---- footer
    fy = 990
    F["sans11"].draw(cv, 16, fy + F["sans11"].ascent,
                     "Every story above happened or was first reported on "
                     "Friday 4 December 2026 (any time zone). Scenes are "
                     "drawn, not photographs.", GREY)
    leg = ("OFFICIAL authority's word · CONFIRMED 2+ outlets · "
           "REPORTED one outlet · CLAIM one side, unverified")
    F["sans11"].draw(cv, W - 16 - F["sans11"].width(leg),
                     fy + 16 + F["sans11"].ascent, leg, GREY)
    return cv


def main():
    base = os.path.dirname(os.path.abspath(__file__))
    load_fonts(base)
    fill_content()
    cv = build_page()
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "entry.png")
    with open(path, "wb") as f:
        f.write(encode_png(cv.pix, W, H))
    print("wrote", path)


if __name__ == "__main__":
    main()
