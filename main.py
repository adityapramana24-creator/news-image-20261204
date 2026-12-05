#!/usr/bin/env python3
"""THE WORLD IN ONE DAY -- Friday 4 December 2026.

One 1024x1024 magazine page summing up the day's world news: 37 dated
stories (3 pictured heroes + 10 cards + 24 ALSO lines), 13 drawn vector
scenes, a pin map, a UTC timeline and a DATE CHECK box. Drawn from
scratch with the Python standard library only (os/struct/zlib); text
comes from FA1 bitmap atlases in fonts/ (built by tools/gen_font.py).

Output: entry.png in $MAKEFUN_OUTPUT_DIR, else /output when it exists,
else out/ next to this file. Two runs write identical bytes.
"""
import os
import struct
import zlib

W, H = 1024, 1024

# ---- palette (mine) ------------------------------------------------------
PAPER = (246, 241, 230)
PAPER2 = (238, 232, 216)
INK = (24, 24, 24)
GREY = (96, 94, 86)
FAINT = (150, 146, 134)
NAVY = (13, 40, 68)
NAVY2 = (19, 54, 92)
NAVY_LINE = (42, 84, 128)
GOLD = (232, 160, 32)
GOLD_SOFT = (240, 196, 110)
RED = (176, 38, 28)
RED_DARK = (140, 28, 20)
GREEN = (28, 118, 52)
BLUE = (29, 76, 158)
AMBER = (176, 106, 0)
SKY = (168, 205, 228)
SKY_DEEP = (52, 110, 160)
SEA = (38, 98, 148)
LAND = (188, 208, 166)
LAND_LINE = (140, 165, 118)
WHITE = (255, 255, 255)
CREAM = (250, 246, 236)
CARD_LINE = (206, 198, 178)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else v


class Canvas(object):
    """RGB canvas with a small vector drawing vocabulary."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.px = bytearray(w * h * 3)
        self.fill(0, 0, w, h, bg)

    def set(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i] = color[0]
            self.px[i + 1] = color[1]
            self.px[i + 2] = color[2]

    def blend(self, x, y, color, alpha):
        if 0 <= x < self.w and 0 <= y < self.h and alpha > 0:
            i = (y * self.w + x) * 3
            a = alpha
            self.px[i] = (color[0] * a + self.px[i] * (255 - a)) // 255
            self.px[i + 1] = (color[1] * a + self.px[i + 1] * (255 - a)) // 255
            self.px[i + 2] = (color[2] * a + self.px[i + 2] * (255 - a)) // 255

    def fill(self, x, y, w, h, color):
        x0 = max(x, 0)
        y0 = max(y, 0)
        x1 = min(x + w, self.w)
        y1 = min(y + h, self.h)
        if x1 <= x0 or y1 <= y0:
            return
        r, g, b = color
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            for xx in range(x1 - x0):
                i = base + xx * 3
                self.px[i] = r
                self.px[i + 1] = g
                self.px[i + 2] = b

    def hline(self, x, y, w, color):
        self.fill(x, y, w, 1, color)

    def vline(self, x, y, h, color):
        self.fill(x, y, 1, h, color)

    def rect(self, x, y, w, h, color, lw=1):
        self.fill(x, y, w, lw, color)
        self.fill(x, y + h - lw, w, lw, color)
        self.fill(x, y, lw, h, color)
        self.fill(x + w - lw, y, lw, h, color)

    def line(self, x0, y0, x1, y1, color, thick=1):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        half = thick // 2
        while True:
            self.fill(x0 - half, y0 - half, thick, thick, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, color, filled=True):
        if filled:
            for yy in range(cy - r, cy + r + 1):
                dx = int((r * r - (yy - cy) ** 2) ** 0.5)
                self.fill(cx - dx, yy, 2 * dx + 1, 1, color)
        else:
            # Midpoint circle outline (integer-only, no trig).
            x, y, d = r, 0, 1 - r
            while x >= y:
                for px, py in ((cx + x, cy + y), (cx + y, cy + x),
                               (cx - y, cy + x), (cx - x, cy + y),
                               (cx - x, cy - y), (cx - y, cy - x),
                               (cx + y, cy - x), (cx + x, cy - y)):
                    self.set(px, py, color)
                y += 1
                if d <= 0:
                    d += 2 * y + 1
                else:
                    x -= 1
                    d += 2 * (y - x) + 1

    def ellipse(self, cx, cy, rx, ry, color):
        for yy in range(cy - ry, cy + ry + 1):
            t = 1.0 - ((yy - cy) / float(ry)) ** 2
            if t < 0:
                continue
            dx = int(rx * t ** 0.5)
            self.fill(cx - dx, yy, 2 * dx + 1, 1, color)

    def poly(self, pts, color):
        """Scanline fill of a simple polygon."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for yy in range(max(min(ys), 0), min(max(ys), self.h - 1) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    if y1 != y0:
                        xs.append(x0 + (yy - y0) * (x1 - x0) / float(y1 - y0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.fill(int(xs[k]), yy, max(int(xs[k + 1]) - int(xs[k]), 1), 1, color)

    def tri(self, ax, ay, bx, by, cx, cy, color):
        self.poly([(ax, ay), (bx, by), (cx, cy)], color)


# ---- PNG writer (filter 0, zlib level 9; no ancillary chunks) ------------
def write_png(path, canvas):
    w, h = canvas.w, canvas.h
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += canvas.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
        return out

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return png


# ---- FA1 bitmap font -----------------------------------------------------
class Font(object):
    def __init__(self, path):
        with open(path, "rb") as f:
            data = f.read()
        magic, ver, self.ascent, self.descent, self.line_h, n, aw, ah = \
            struct.unpack_from("<4sHHHHIII", data, 0)
        if magic != b"FA1\x00" or ver != 1:
            raise ValueError("bad FA1 font: %s" % path)
        self.glyphs = {}
        off = 24
        for _ in range(n):
            cp, x, y, w, h, bx, by, adv = struct.unpack_from(
                "<IhhHHhhH", data, off)
            off += 18
            self.glyphs[cp] = (x, y, w, h, bx, by, adv)
        self.pixels = data[off:]
        self.atlas_w = aw
        self.atlas_h = ah
        self.space_adv = self.glyphs.get(32, (0, 0, 0, 0, 0, 0, 6))[6]

    def advance(self, ch):
        g = self.glyphs.get(ord(ch))
        return g[6] if g else self.space_adv

    def width(self, text):
        return sum(self.advance(c) for c in text)

    def draw(self, cv, x, y, text, color):
        """Draw text; y is the top of the line."""
        pen = x
        base = y + self.ascent
        for ch in text:
            g = self.glyphs.get(ord(ch))
            if g is None:
                pen += self.space_adv
                continue
            gx, gy, gw, gh, bx, by, adv = g
            if gw and gh:
                for row in range(gh):
                    src = (gy + row) * self.atlas_w + gx
                    for col in range(gw):
                        a = self.pixels[src + col]
                        if a:
                            cv.blend(pen + bx + col, base - by + row,
                                     color, a)
            pen += adv
        return pen

    def wrap(self, text, max_w):
        """Greedy word wrap; returns a list of lines."""
        words = text.split(" ")
        lines = []
        cur = ""
        for wd in words:
            trial = wd if not cur else cur + " " + wd
            if self.width(trial) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        return lines


def load_fonts(base):
    names = ["sans11", "sans13", "sans14", "sansb11", "sansb13", "sansb16",
             "sansb20", "sansb34", "serifb21", "serifb31", "serifb58"]
    return {n: Font(os.path.join(base, n + ".fnt")) for n in names}


def text(cv, font, x, y, s, color):
    return font.draw(cv, x, y, s, color)


def text_r(cv, font, x_right, y, s, color):
    return font.draw(cv, x_right - font.width(s), y, s, color)


def text_c(cv, font, x_mid, y, s, color):
    return font.draw(cv, x_mid - font.width(s) // 2, y, s, color)


# ---- small UI pieces -----------------------------------------------------
def chip(cv, fonts, x, y, s, bg):
    """Left-aligned confidence chip; returns its width."""
    f = fonts["sansb11"]
    w = f.width(s) + 12
    cv.fill(x, y, w, 16, bg)
    f.draw(cv, x + 6, y + 3, s, WHITE)
    return w


def chip_r(cv, fonts, x_right, y, s, bg):
    f = fonts["sansb11"]
    w = f.width(s) + 12
    cv.fill(x_right - w, y, w, 16, bg)
    f.draw(cv, x_right - w + 6, y + 3, s, WHITE)
    return w


def badge(cv, fonts, cx, cy, n, r=11):
    cv.circle(cx, cy, r, RED)
    cv.circle(cx, cy, r, WHITE, filled=False)
    text_c(cv, fonts["sansb13"] if r >= 13 else fonts["sansb11"],
           cx, cy - 6 if r >= 13 else cy - 5, str(n), WHITE)


def scene_tag(cv, fonts, x, y, w, s):
    """Red tag at the top-right inside a scene rect."""
    f = fonts["sansb11"]
    tw = f.width(s) + 12
    cv.fill(x + w - tw, y, tw, 16, RED)
    f.draw(cv, x + w - tw + 6, y + 3, s, WHITE)


# ---- hero scenes (drawn in rect x, y, w, h) ------------------------------
def scene_kyiv(cv, x, y, w, h):
    cv.fill(x, y, w, h, (16, 24, 44))
    # stars
    for sx, sy in ((0.08, 0.12), (0.22, 0.07), (0.38, 0.15), (0.55, 0.08),
                   (0.70, 0.14), (0.85, 0.07), (0.93, 0.18), (0.47, 0.20)):
        cv.fill(x + int(sx * w), y + int(sy * h), 2, 2, (220, 220, 200))
    # distant skyline
    cv.fill(x, y + int(0.55 * h), w, int(0.45 * h), (28, 38, 62))
    for bx, bw, bh in ((0.02, 0.16, 0.30), (0.22, 0.12, 0.38),
                       (0.38, 0.20, 0.26), (0.62, 0.14, 0.34),
                       (0.80, 0.18, 0.30)):
        cv.fill(x + int(bx * w), y + h - int(bh * h), int(bw * w),
                int(bh * h), (20, 30, 52))
        for wy in range(2):
            for wx in range(3):
                cv.fill(x + int(bx * w) + 4 + wx * 12,
                        y + h - int(bh * h) + 5 + wy * 10, 3, 4, (232, 196, 90))
    # flagpole, flag at half-mast
    px = x + int(0.78 * w)
    cv.fill(px, y + int(0.10 * h), 3, int(0.62 * h), (200, 200, 190))
    cv.fill(px + 3, y + int(0.16 * h), int(0.16 * w), int(0.07 * h),
            (0, 91, 172))
    cv.fill(px + 3, y + int(0.23 * h), int(0.16 * w), int(0.07 * h),
            (255, 213, 0))
    # three candles in front
    for i, cx in enumerate((0.12, 0.22, 0.32)):
        bx = x + int(cx * w)
        by = y + h - 8
        cv.fill(bx - 3, by - 26, 6, 26, (240, 235, 220))
        cv.ellipse(bx, by - 30, 4, 6, (255, 190, 60))
        cv.ellipse(bx, by - 30, 2, 3, (255, 240, 160))


def scene_papua(cv, x, y, w, h):
    cv.fill(x, y, w, h, (168, 208, 232))
    cv.circle(x + int(0.86 * w), y + int(0.16 * h), 13, (255, 214, 90))
    # hills (radii, not diameters: keep them inside the scene rect)
    cv.ellipse(x + int(0.25 * w), y + int(0.80 * h), int(0.22 * w),
               int(0.18 * h), (96, 158, 88))
    cv.ellipse(x + int(0.75 * w), y + int(0.82 * h), int(0.24 * w),
               int(0.16 * h), (70, 134, 70))
    cv.fill(x, y + int(0.78 * h), w, int(0.22 * h), (88, 146, 78))
    # houses: wall + roof + door
    for hx, hw, hh, wall, roof in (
            (0.06, 0.20, 0.30, (232, 196, 140), (168, 74, 52)),
            (0.36, 0.24, 0.36, (240, 220, 170), (140, 60, 44)),
            (0.68, 0.18, 0.28, (226, 188, 132), (176, 84, 56))):
        bx = x + int(hx * w)
        bw = int(hw * w)
        bh = int(hh * h)
        by = y + h - bh - int(0.06 * h)
        cv.tri(bx - 4, by, bx + bw // 2, by - int(0.14 * h), bx + bw + 4,
               by, roof)
        cv.fill(bx, by, bw, bh, wall)
        cv.fill(bx + bw // 2 - 4, by + bh - 14, 8, 14, (90, 60, 40))
        cv.fill(bx + 5, by + 6, 8, 8, (60, 90, 120))
        cv.fill(bx + bw - 13, by + 6, 8, 8, (60, 90, 120))
    # trees
    for tx in (0.30, 0.62, 0.90):
        bx = x + int(tx * w)
        cv.fill(bx - 2, y + h - 26, 4, 20, (110, 80, 50))
        cv.circle(bx, y + h - 30, 9, (44, 110, 58))


def scene_hormuz(cv, x, y, w, h):
    cv.fill(x, y, w, h, (140, 190, 222))
    cv.circle(x + int(0.14 * w), y + int(0.16 * h), 12, (255, 220, 120))
    # jet silhouette (dark, banking down to the right)
    jx, jy = x + int(0.10 * w), y + int(0.30 * h)
    cv.poly([(jx, jy), (jx + 96, jy + 6), (jx + 118, jy + 12),
             (jx + 96, jy + 16), (jx + 40, jy + 14), (jx + 30, jy + 30),
             (jx + 18, jy + 28), (jx + 26, jy + 12), (jx + 4, jy + 8)],
            (40, 44, 52))
    cv.fill(jx + 52, jy + 2, 26, 5, (40, 44, 52))
    # parachute: red half-disc canopy + white centre stripe
    px = x + int(0.82 * w)
    py = y + int(0.10 * h)
    arc = []
    for k in range(13):
        # angles 180..360 deg (top half), unit vectors hardcoded
        ux, uy = ((-1.0, 0.0), (-0.966, -0.259), (-0.866, -0.5),
                  (-0.707, -0.707), (-0.5, -0.866), (-0.259, -0.966),
                  (0.0, -1.0), (0.259, -0.966), (0.5, -0.866),
                  (0.707, -0.707), (0.866, -0.5), (0.966, -0.259),
                  (1.0, 0.0))[k]
        arc.append((int(px + 26 * ux), int(py + 8 + 12 * uy)))
    cv.poly([(px, py + 8)] + arc, RED)
    cv.fill(px - 5, py - 4, 10, 12, WHITE)
    for lx in (-20, 0, 20):
        cv.line(px + lx, py + 10, px + lx // 3, py + 34, (60, 60, 60), 1)
    cv.circle(px, py + 38, 3, (40, 44, 52))
    # sea
    cv.fill(x, y + int(0.62 * h), w, h - int(0.62 * h), SEA)
    for wy, wl in ((0.68, 0.30), (0.76, 0.55), (0.86, 0.40)):
        yy = y + int(wy * h)
        for k in range(6):
            xx = x + int((0.04 + k * 0.16) * w)
            cv.line(xx, yy, xx + int(0.08 * w), yy, (200, 225, 240), 2)
    # uncrewed rescue boat (white hull, mast, light)
    bx = x + int(0.42 * w)
    by = y + int(0.72 * h)
    cv.poly([(bx, by), (bx + 64, by), (bx + 56, by + 12), (bx + 8, by + 12)],
            (240, 240, 235))
    cv.fill(bx + 28, by - 16, 3, 16, (200, 200, 195))
    cv.circle(bx + 29, by - 19, 3, (255, 220, 90))
    cv.fill(bx + 12, by - 8, 18, 8, (30, 60, 90))


# ---- card scenes (small strips) ------------------------------------------
def scene_markets(cv, x, y, w, h):
    cv.fill(x, y, w, h, (24, 34, 54))
    # bars
    vals = (0.30, 0.45, 0.38, 0.55, 0.42, 0.62, 0.50)
    bw = w // 9
    for i, v in enumerate(vals):
        bh = int(v * h * 0.8)
        cv.fill(x + 8 + i * (bw + 2), y + h - 6 - bh, bw, bh,
                (90, 120, 160))
    # red falling line
    pts = [(x + 8, y + int(0.22 * h)), (x + int(0.30 * w), y + int(0.34 * h)),
           (x + int(0.52 * w), y + int(0.30 * h)),
           (x + int(0.74 * w), y + int(0.58 * h)),
           (x + w - 10, y + int(0.72 * h))]
    for a, b in zip(pts, pts[1:]):
        cv.line(a[0], a[1], b[0], b[1], RED, 3)
    cv.circle(pts[-1][0], pts[-1][1], 3, RED)


def scene_jobs(cv, x, y, w, h):
    cv.fill(x, y, w, h, (226, 232, 238))
    cv.fill(x, y + h - 8, w, 2, (120, 130, 140))
    bars = (0.55, 0.70, 0.62, 0.80, 0.20)
    bw = w // 7
    for i, v in enumerate(bars):
        bh = int(v * (h - 14))
        col = RED if i == 4 else (52, 110, 160)
        cv.fill(x + 10 + i * (bw + 3), y + h - 10 - bh, bw, bh, col)


def scene_rbi(cv, x, y, w, h):
    cv.fill(x, y, w, h, (238, 228, 204))
    cx = x + w // 2
    cv.tri(cx - 42, y + 16, cx, y + 2, cx + 42, y + 16, (120, 90, 50))
    cv.fill(cx - 44, y + 16, 88, 3, (120, 90, 50))
    for i in range(4):
        colx = cx - 38 + i * 24
        cv.fill(colx, y + 20, 7, h - 26, (150, 120, 74))
    cv.fill(cx - 48, y + h - 6, 96, 4, (120, 90, 50))
    cv.fill(cx - 5, y + 26, 10, h - 34, (90, 66, 36))


def scene_sarov(cv, x, y, w, h):
    cv.fill(x, y, w, h, (210, 208, 200))
    cv.fill(x + int(0.08 * w), y + int(0.45 * h), int(0.84 * w),
            int(0.55 * h), (120, 118, 112))
    for i in range(4):
        wx = x + int((0.16 + i * 0.20) * w)
        cv.fill(wx, y + int(0.55 * h), 10, 12, (255, 220, 120))
    # starburst (no mushroom cloud); 12 rays, unit vectors hardcoded
    cx, cy = x + int(0.72 * w), y + int(0.30 * h)
    for ux, uy in ((1.0, 0.0), (0.866, 0.5), (0.5, 0.866), (0.0, 1.0),
                   (-0.5, 0.866), (-0.866, 0.5), (-1.0, 0.0),
                   (-0.866, -0.5), (-0.5, -0.866), (0.0, -1.0),
                   (0.5, -0.866), (0.866, -0.5)):
        cv.line(cx, cy, int(cx + 16 * ux), int(cy + 16 * uy),
                (230, 120, 30), 3)
    cv.circle(cx, cy, 8, (255, 180, 60))
    cv.circle(cx, cy, 4, (255, 230, 140))


def scene_boat(cv, x, y, w, h):
    cv.fill(x, y, w, h, (150, 196, 224))
    cv.circle(x + int(0.82 * w), y + int(0.18 * h), 9, (255, 214, 100))
    cv.fill(x, y + int(0.58 * h), w, h - int(0.58 * h), (38, 98, 148))
    for wy in (0.66, 0.80, 0.92):
        yy = y + int(wy * h)
        for k in range(5):
            xx = x + int((0.05 + k * 0.19) * w)
            cv.line(xx, yy, xx + 14, yy, (200, 225, 240), 2)
    bx, by = x + int(0.30 * w), y + int(0.46 * h)
    cv.poly([(bx, by), (bx + 58, by), (bx + 48, by + 12), (bx + 10, by + 12)],
            (120, 70, 44))
    cv.fill(bx + 26, by - 16, 3, 16, (90, 60, 40))
    cv.tri(bx + 29, by - 16, bx + 29, by - 2, bx + 44, by - 2, (240, 235, 220))


def scene_bolton(cv, x, y, w, h):
    cv.fill(x, y, w, h, (228, 228, 224))
    for i in range(5):
        cv.fill(x + 12 + i * 16, y + 4, 4, h - 8, (90, 90, 90))
    # gavel
    gx, gy = x + int(0.62 * w), y + int(0.42 * h)
    cv.line(gx - 22, gy + 12, gx + 22, gy - 12, (120, 84, 50), 5)
    cv.fill(gx - 26, gy - 18, 16, 12, (96, 66, 38))
    cv.fill(gx + 10, gy - 6, 16, 12, (96, 66, 38))
    cv.fill(gx - 24, gy + 16, 44, 4, (150, 118, 78))


def scene_yoon(cv, x, y, w, h):
    cv.fill(x, y, w, h, (236, 230, 214))
    cx, cy = x + w // 2, y + int(0.30 * h)
    cv.fill(cx - 2, y + 6, 4, h - 14, (110, 88, 52))
    cv.fill(cx - 30, cy, 60, 3, (110, 88, 52))
    cv.circle(cx, cy - 4, 4, (110, 88, 52))
    for sgn in (-1, 1):
        px = cx + sgn * 26
        cv.line(px, cy + 2, px - 8, cy + 16, (110, 88, 52), 1)
        cv.line(px, cy + 2, px + 8, cy + 16, (110, 88, 52), 1)
        cv.tri(px - 10, cy + 16, px + 10, cy + 16, px, cy + 24,
               (176, 142, 84))
    cv.fill(cx - 22, y + h - 8, 44, 4, (110, 88, 52))


def scene_havana(cv, x, y, w, h):
    cv.fill(x, y, w, h, (168, 206, 230))
    jx, jy = x + int(0.12 * w), y + int(0.30 * h)
    cv.poly([(jx, jy), (jx + 52, jy + 4), (jx + 66, jy + 8),
             (jx + 52, jy + 11), (jx + 24, jy + 9), (jx + 18, jy + 20),
             (jx + 10, jy + 18), (jx + 16, jy + 8), (jx + 2, jy + 5)],
            (250, 250, 248))
    # falling leaflets
    for lx, ly, rot in ((0.55, 0.45, 0), (0.68, 0.60, 1), (0.80, 0.38, 0),
                        (0.62, 0.78, 1), (0.88, 0.66, 0)):
        px = x + int(lx * w)
        py = y + int(ly * h)
        if rot:
            cv.poly([(px, py), (px + 10, py + 2), (px + 8, py + 12),
                     (px - 2, py + 10)], WHITE)
        else:
            cv.fill(px, py, 11, 13, WHITE)
            cv.fill(px + 2, py + 3, 7, 1, (160, 160, 160))
            cv.fill(px + 2, py + 6, 7, 1, (160, 160, 160))


def scene_elnino(cv, x, y, w, h):
    cv.fill(x, y, w, h, (250, 214, 140))
    cv.circle(x + int(0.20 * w), y + int(0.26 * h), 13, (255, 140, 40))
    sx, sy = x + int(0.20 * w), y + int(0.26 * h)
    for ux, uy in ((1.0, 0.0), (0.707, 0.707), (0.0, 1.0),
                   (-0.707, 0.707), (-1.0, 0.0), (-0.707, -0.707),
                   (0.0, -1.0), (0.707, -0.707)):
        cv.line(int(sx + 17 * ux), int(sy + 17 * uy),
                int(sx + 24 * ux), int(sy + 24 * uy), (255, 140, 40), 3)
    # thermometer
    tx = x + int(0.58 * w)
    cv.fill(tx - 4, y + 6, 8, h - 16, WHITE)
    cv.rect(tx - 4, y + 6, 8, h - 16, (120, 60, 40), 1)
    cv.fill(tx - 2, y + 10, 4, h - 26, (220, 60, 30))
    cv.circle(tx, y + h - 10, 7, (220, 60, 30))
    # waves
    for wy in (0.72, 0.86):
        yy = y + int(wy * h)
        for k in range(6):
            xx = x + int((0.04 + k * 0.16) * w)
            cv.line(xx, yy, xx + 14, yy, (190, 90, 30), 2)


def scene_italy(cv, x, y, w, h):
    cv.fill(x, y, w, h, (206, 222, 232))
    # rails
    cv.fill(x, y + h - 10, w, 3, (120, 120, 120))
    cv.fill(x, y + h - 16, w, 2, (120, 120, 120))
    # train front
    tx = x + int(0.10 * w)
    tw = int(0.52 * w)
    cv.fill(tx, y + 6, tw, h - 22, (200, 40, 36))
    cv.fill(tx + 6, y + 10, tw - 12, 14, (180, 220, 235))
    cv.fill(tx + 6, y + 28, 10, 6, (255, 230, 120))
    cv.fill(tx + tw - 16, y + 28, 10, 6, (255, 230, 120))
    # stop octagon (8 vertices, unit vectors hardcoded)
    ox, oy = x + int(0.80 * w), y + h // 2
    oct_pts = [(int(ox + 14 * ux), int(oy + 14 * uy)) for ux, uy in
               ((0.924, 0.383), (0.383, 0.924), (-0.383, 0.924),
                (-0.924, 0.383), (-0.924, -0.383), (-0.383, -0.924),
                (0.383, -0.924), (0.924, -0.383))]
    cv.poly(oct_pts, RED)
    cv.line(ox - 7, oy, ox + 7, oy, WHITE, 3)


# ---- world map -----------------------------------------------------------
EURASIA = [(-10, 36), (-9, 43), (-2, 48), (0, 51), (5, 53), (8, 57),
           (10, 59), (5, 62), (12, 66), (20, 70), (30, 70), (40, 68),
           (50, 69), (60, 69), (68, 66), (65, 62), (60, 58), (55, 55),
           (50, 52), (48, 46), (42, 44), (40, 41), (36, 36), (33, 31),
           (30, 36), (26, 38), (23, 36), (19, 40), (15, 38), (12, 44),
           (8, 44), (3, 42), (0, 38), (-5, 36)]
N_AMERICA = [(-168, 65), (-150, 70), (-135, 69), (-125, 71), (-115, 68),
             (-100, 69), (-90, 68), (-82, 66), (-78, 71), (-70, 62),
             (-65, 60), (-60, 55), (-65, 49), (-70, 44), (-75, 40),
             (-76, 35), (-80, 32), (-81, 26), (-84, 30), (-90, 29),
             (-97, 26), (-105, 23), (-110, 24), (-115, 29), (-120, 34),
             (-125, 40), (-125, 49), (-130, 55), (-140, 60), (-155, 58),
             (-165, 60)]
S_AMERICA = [(-80, 10), (-75, 11), (-68, 11), (-62, 10), (-55, 5),
             (-50, 0), (-45, -5), (-40, -10), (-38, -15), (-40, -22),
             (-48, -28), (-55, -35), (-62, -40), (-68, -50), (-73, -53),
             (-70, -45), (-73, -35), (-72, -25), (-75, -18), (-80, -12),
             (-81, -5), (-80, 2)]
AFRICA = [(-6, 35), (0, 36), (10, 37), (20, 32), (30, 31), (35, 28),
          (40, 20), (43, 12), (48, 11), (51, 10), (45, 5), (40, 0),
          (38, -5), (40, -10), (35, -18), (32, -26), (28, -33), (20, -35),
          (15, -30), (12, -18), (9, -5), (9, 4), (4, 6), (-8, 5),
          (-13, 8), (-17, 12), (-17, 20), (-16, 25), (-10, 30)]
AUSTRALIA = [(113, -22), (114, -30), (115, -35), (120, -34), (124, -33),
             (129, -32), (132, -32), (135, -35), (137, -38), (140, -38),
             (142, -39), (145, -38), (147, -39), (150, -37), (153, -32),
             (153, -27), (150, -22), (146, -19), (142, -15), (142, -11),
             (137, -12), (135, -15), (132, -12), (130, -13), (126, -14),
             (122, -17), (118, -20)]
UK = [(-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 57), (0, 53), (1, 51),
      (-3, 50)]
JAPAN = [(130, 31), (132, 33), (134, 34), (136, 35), (138, 36),
         (140, 38), (141, 40), (142, 42), (140, 44), (138, 42),
         (136, 39), (134, 37), (132, 35), (130, 33)]
MADAGASCAR = [(44, -16), (47, -15), (50, -16), (49, -20), (47, -24),
              (44, -25), (43, -21)]
NEW_ZEALAND = [(167, -45), (170, -42), (173, -40), (175, -38),
               (177, -38), (174, -41), (171, -44), (168, -46)]

PINS = [(30.5, 50.4), (138.9, -4.1), (56.5, 26.6), (127.0, 37.5),
        (-77.0, 38.9), (77.2, 28.6), (43.3, 54.9), (10.0, 34.0),
        (-76.9, 39.0), (127.0, 37.5), (-82.4, 23.1), (-150.0, 0.0),
        (12.5, 41.9)]
PIN_DX = {8: 10, 9: -12}  # nudge overlapping pins (0-based: pin 9, 10)


def draw_map(cv, fonts, x, y, w, h):
    cv.fill(x, y, w, h, (196, 220, 234))
    cv.rect(x, y, w, h, CARD_LINE, 1)

    def proj(lon, lat):
        px = x + int((lon + 180.0) / 360.0 * w)
        py = y + int((90.0 - lat) / 150.0 * h)  # lat 90..-60
        return px, py

    for land in (EURASIA, N_AMERICA, S_AMERICA, AFRICA, AUSTRALIA, UK,
                 JAPAN, MADAGASCAR, NEW_ZEALAND):
        cv.poly([proj(lon, lat) for lon, lat in land], LAND)
    # Indonesia dots
    for lon, lat in ((95, 0), (102, -2), (110, -6), (115, -8), (120, -4),
                     (128, -3), (135, -4), (140, -6)):
        px, py = proj(lon, lat)
        cv.ellipse(px, py, 3, 2, LAND)
    # pins
    for i, (lon, lat) in enumerate(PINS):
        px, py = proj(lon, lat)
        dx = PIN_DX.get(i, 0)
        if dx:
            cv.line(px, py, px + dx, py + 6, (120, 120, 120), 1)
            px += dx
            py += 6
        cv.circle(px, py, 8, RED)
        cv.circle(px, py, 8, WHITE, filled=False)
        text_c(cv, fonts["sansb11"], px, py - 5, str(i + 1), WHITE)


# ---- content -------------------------------------------------------------
CONF_COLOR = {"CONFIRMED": GREEN, "OFFICIAL": BLUE, "REPORTED": AMBER,
              "CLAIM": (110, 110, 110)}

HEROES = [
    {"n": 1, "kick": "UKRAINE · WAR",
     "title": "Kyiv mourns 13 killed in strikes",
     "body": "Half-mast flags Friday for 13 dead in 2–3 Dec strikes; "
             "missiles hit again Friday night.",
     "why": "Klitschko: Kyiv will not be destroyed.",
     "src": "REUTERS · KYIV CITY", "conf": "CONFIRMED",
     "tag": "13 MOURNED", "scene": scene_kyiv},
    {"n": 2, "kick": "PAPUA · RIOTS",
     "title": "Papua riot toll rises to 62 dead",
     "body": "Police: 62 dead, 69 hurt, 11,000+ displaced; "
             "Wamena worst, 39 dead.",
     "why": "Unrest since 2 Dec.",
     "src": "REUTERS · POLRI", "conf": "OFFICIAL",
     "tag": "62 DEAD", "scene": scene_papua},
    {"n": 3, "kick": "HORMUZ · US-IRAN",
     "title": "F-16 down over Strait of Hormuz",
     "body": "Pilot rescued by drone boat off Oman; cause disputed — "
             "missile or friendly fire.",
     "why": "The day's most-covered story.",
     "src": "WSJ · CNN · CENTCOM", "conf": "CONFIRMED",
     "tag": "PILOT RESCUED", "scene": scene_hormuz},
]

CARDS = [
    {"n": 4, "kick": "MARKETS · AI",
     "title": "AI rout: KOSPI drops 5%",
     "body": "Nvidia −7.8% on delayed 10-Q; Nasdaq −2.4%.",
     "src": "WSJ", "conf": "CONFIRMED", "tag": "−5.0%",
     "scene": scene_markets},
    {"n": 5, "kick": "USA · JOBS",
     "title": "US payrolls fall 6,000",
     "body": "Nov −6,000 vs +90,000 expected; jobless 4.0%.",
     "src": "BLS · REUTERS", "conf": "OFFICIAL", "tag": "−6,000",
     "scene": scene_jobs},
    {"n": 6, "kick": "INDIA · RATES",
     "title": "RBI lifts repo rate 0.5 pt",
     "body": "+50 bps to 6.00% from 5.50%; inflation high.",
     "src": "RBI · REUTERS", "conf": "OFFICIAL", "tag": "+0.50 PT",
     "scene": scene_rbi},
    {"n": 7, "kick": "RUSSIA · NUCLEAR",
     "title": "Blast at Sarov arms centre",
     "body": "5 dead Thursday; IAEA: not nuclear, no radiation.",
     "src": "REUTERS", "conf": "CONFIRMED", "tag": "5 DEAD",
     "scene": scene_sarov},
    {"n": 8, "kick": "TUNISIA · MIGRATION",
     "title": "Boat sinks off Tunisia",
     "body": "23 African migrants dead en route to Italy.",
     "src": "AFP · REUTERS", "conf": "CONFIRMED", "tag": "23 DEAD",
     "scene": scene_boat},
    {"n": 9, "kick": "USA · JUSTICE",
     "title": "Bolton jailed for 6 months",
     "body": "Jailed over classified info; fined $2.25m.",
     "src": "CNN · AP", "conf": "CONFIRMED", "tag": "6 MONTHS",
     "scene": scene_bolton},
    {"n": 10, "kick": "S. KOREA · JUSTICE",
     "title": "Yoon's term cut to 23 years",
     "body": "Court cuts ex-president's term from 30 years.",
     "src": "REUTERS", "conf": "OFFICIAL", "tag": "23 YEARS",
     "scene": scene_yoon},
    {"n": 11, "kick": "CUBA · AIRSPACE",
     "title": "Leaflets over Havana",
     "body": "Pilot drops free-election leaflets; Cuba condemns.",
     "src": "AP", "conf": "CONFIRMED", "tag": "LEAFLETS",
     "scene": scene_havana},
    {"n": 12, "kick": "GLOBAL · CLIMATE",
     "title": "El Niño hits record high",
     "body": "WMO: Pacific +3.7°C; Nov 2°C over pre-industrial.",
     "src": "WMO · AFP", "conf": "OFFICIAL", "tag": "+3.7°C",
     "scene": scene_elnino},
    {"n": 13, "kick": "ITALY · STRIKE",
     "title": "24-hour strike hits Italy",
     "body": "Unions halt trains, flights and schools Friday.",
     "src": "REUTERS", "conf": "CONFIRMED", "tag": "24-HOUR",
     "scene": scene_italy},
]

NUMBERS = [
    ("62", "Papua riot dead, police"),
    ("13", "mourned in Kyiv"),
    ("−5.0%", "Seoul's KOSPI, one day"),
    ("−6,000", "US jobs in November"),
    ("6.00%", "India repo rate, +0.50 pt"),
    ("41.1°C", "Sydney heat, Friday"),
]

TICKER = ["Kyiv mourns 13", "F-16 down over Hormuz, pilot rescued",
          "Papua toll hits 62", "AI stocks rout", "US jobs −6,000"]

ALSO = [
    (14, "TSMC adds $100bn US chip bet — REUTERS"),
    (15, "KIM wraps up first China state visit — REUTERS"),
    (16, "MANILA Sara Duterte testifies at trial — RAPPLER"),
    (17, "CHESS Sindarov leads Gukesh 5½–3½ — FIDE"),
    (18, "GAZA stabilisation force in 30–60 days — AP"),
    (19, "PARIS fake Macron transcript: envoys called — AP"),
    (20, "PARIS 40 nations tighten shadow-fleet net — AP"),
    (21, "BRUSSELS EU cuts Russian tourist visas — EURONEWS"),
    (22, "KYIV Kyiv says it hit Sverdlov plant — REUTERS"),
    (23, "BEIRUT Hezbollah 'day of rage', 13 held — REUTERS"),
    (24, "MONTEVIDEO Mercosur chair to Milei — REUTERS"),
    (25, "NEPAL disaster toll now 5,366 — REUTERS"),
    (26, "HONG KONG Abby Choi killers get life — REUTERS"),
    (27, "DOORDASH AI-tool breach — CYBERSECURITY DIVE"),
    (28, "WASHINGTON Energy law signed; 63 pardons — AP"),
    (29, "WASHINGTON NYT: China hackers hit CIA, FBI — NYT"),
    (30, "SYDNEY bakes at 41.1°C — REUTERS"),
    (31, "PNG Bougainville independence rejected — REUTERS"),
    (32, "CONGO rebels advance on Uvira; Ebola 6,000 — AP"),
    (33, "CHANNEL schoolgirl dies in crossing — BBC"),
    (34, "BAGHDAD Sadr followers fill Tahrir Sq — AL JAZEERA"),
    (35, "OTTAWA Carney: Canada to miss 2030 goal — AP"),
    (36, "WASHINGTON Hasan execution to proceed — REUTERS"),
    (37, "SPORT Wembanyama 40; Scheffler leads — ESPN"),
]

TIMELINE = [("04:30", "RBI hike"), ("06:30", "KOSPI closes −5.0%"),
            ("13:30", "US payrolls"), ("14:00", "Chess Game 9"),
            ("20:05", "TSMC $100bn")]

DATE_CHECK_1 = ("“3 tankers hit mines”: 1–2 Dec claim — Hormuz story is "
                "the F-16 · Kim left 3 Dec 21:00 UTC · Huang testified 3 Dec")
DATE_CHECK_2 = ("Nvidia news is the delayed 10-Q · Kyiv strikes 2–3 Dec, "
                "mourning only · Waltz press secretary announced 5 Dec · "
                "Jobless claims 181k were 3 Dec")


# ---- layout --------------------------------------------------------------
def draw_hero(cv, fonts, x, y, w, hero):
    hero["scene"](cv, x, y, w, 118)
    scene_tag(cv, fonts, x, y, w, hero["tag"])
    badge(cv, fonts, x + 15, y + 15, hero["n"], r=13)
    text(cv, fonts["sansb11"], x + 2, y + 122, hero["kick"], RED)
    yy = y + 136
    for ln in fonts["serifb31"].wrap(hero["title"], w - 4)[:2]:
        text(cv, fonts["serifb31"], x + 2, yy, ln, INK)
        yy += 32
    yy = y + 204
    for ln in fonts["sans13"].wrap(hero["body"], w - 4)[:2]:
        text(cv, fonts["sans13"], x + 2, yy, ln, INK)
        yy += 14
    wx = text(cv, fonts["sansb11"], x + 2, y + 236, "WHY: ", BLUE)
    text(cv, fonts["sans11"], wx, y + 236, hero["why"], GREY)
    text(cv, fonts["sans11"], x + 2, y + 250, hero["src"], GREY)
    chip_r(cv, fonts, x + w - 2, y + 247, hero["conf"],
           CONF_COLOR[hero["conf"]])


def draw_card(cv, fonts, x, y, w, card):
    cv.fill(x, y, w, 134, CREAM)
    cv.rect(x, y, w, 134, CARD_LINE, 1)
    card["scene"](cv, x + 1, y + 1, w - 2, 41)
    scene_tag(cv, fonts, x + 1, y + 1, w - 2, card["tag"])
    badge(cv, fonts, x + 13, y + 13, card["n"], r=11)
    text(cv, fonts["sansb11"], x + 4, y + 45, card["kick"], RED)
    yy = y + 58
    for ln in fonts["sansb16"].wrap(card["title"], w - 8)[:2]:
        text(cv, fonts["sansb16"], x + 4, yy, ln, INK)
        yy += 17
    yy = y + 94
    for ln in fonts["sans11"].wrap(card["body"], w - 8)[:2]:
        text(cv, fonts["sans11"], x + 4, yy, ln, INK)
        yy += 12
    text(cv, fonts["sans11"], x + 4, y + 121, card["src"], GREY)
    chip_r(cv, fonts, x + w - 4, y + 118, card["conf"],
           CONF_COLOR[card["conf"]])


def build(fonts):
    cv = Canvas(W, H, PAPER)
    # masthead
    cv.fill(0, 0, W, 92, NAVY)
    text(cv, fonts["sansb16"], 10, 10, "THE WORLD IN ONE DAY", GOLD)
    text_r(cv, fonts["sansb11"], 1014, 8, "37 STORIES · 12 REGIONS",
           GOLD_SOFT)
    text_r(cv, fonts["sansb11"], 1014, 24,
           "13 DRAWN SCENES · EVERY STORY SOURCED", WHITE)
    text(cv, fonts["serifb58"], 10, 30, "Friday 4 December 2026", WHITE)
    # ticker + red rule
    tx = 10
    f = fonts["sansb13"]
    for i, seg in enumerate(TICKER):
        tx = f.draw(cv, tx, 99, seg, INK)
        if i < len(TICKER) - 1:
            tx = f.draw(cv, tx, 99, "  ·  ", RED)
    cv.fill(0, 114, W, 3, RED)
    # numbers strip
    cv.fill(0, 117, W, 60, NAVY2)
    for i, (num, label) in enumerate(NUMBERS):
        cx = 10 + i * 167
        if i:
            cv.vline(cx - 5, 121, 52, NAVY_LINE)
        text(cv, fonts["sansb34"], cx + 4, 121, num, WHITE)
        text(cv, fonts["sans11"], cx + 4, 163, label, GOLD_SOFT)
    # heroes
    for i, hero in enumerate(HEROES):
        draw_hero(cv, fonts, 10 + i * 338, 185, 328, hero)
    # cards: 2 rows x 5
    for r in range(2):
        for c in range(5):
            card = CARDS[r * 5 + c]
            draw_card(cv, fonts, 10 + c * 202, 456 + r * 142, 194, card)
    # map (left) + ALSO (right)
    text(cv, fonts["sansb16"], 10, 740, "THE DAY ON THE MAP", INK)
    draw_map(cv, fonts, 10, 758, 326, 154)
    text(cv, fonts["sansb16"], 346, 740, "ALSO ON FRIDAY 4 DECEMBER", INK)
    text_r(cv, fonts["sansb11"], 1014, 743, "24 MORE STORIES", RED)
    f11 = fonts["sans11"]
    fb11 = fonts["sansb11"]
    for i, (num, line) in enumerate(ALSO):
        col = i // 12
        row = i % 12
        ax = 346 + col * 334
        ay = 758 + row * 13
        num_s = str(num)
        fb11.draw(cv, ax, ay, num_s, RED)
        tx = ax + fb11.width(num_s) + 6
        # Backstop: never draw past the column edge; cut at a word
        # boundary so no line is ever truncated mid-word.
        edge = 674 if col == 0 else 1014
        if f11.width(line) > edge - tx:
            words = line.split(" ")
            line = ""
            for wd in words:
                trial = wd if not line else line + " " + wd
                if f11.width(trial + " …") > edge - tx and line:
                    break
                line = trial
            line = line + " …"
        f11.draw(cv, tx, ay, line, INK)
    # timeline
    text(cv, fonts["sansb11"], 10, 918, "THE DAY IN UTC", RED)
    cv.hline(150, 929, 864, (170, 164, 148))
    for i, (tm, label) in enumerate(TIMELINE):
        mx = 200 + i * 175
        cv.circle(mx, 929, 4, RED)
        text_c(cv, fonts["sansb11"], mx, 914, tm, RED)
        text_c(cv, fonts["sans11"], mx, 935, label, INK)
    # DATE CHECK
    cv.fill(10, 952, 1004, 38, (255, 240, 235))
    cv.rect(10, 952, 1004, 38, RED, 2)
    lx = text(cv, fonts["sansb13"], 18, 956, "DATE CHECK — NOT 4 DEC:  ",
              RED)
    text(cv, fonts["sans13"], lx, 956, DATE_CHECK_1, INK)
    text(cv, fonts["sans13"], 18, 973, DATE_CHECK_2, INK)
    # footer
    text_c(cv, fonts["sans11"], 512, 994,
           "Every story above happened or was first reported on Friday "
           "4 December 2026 (any time zone). Scenes are drawn, not "
           "photographs.", GREY)
    text_c(cv, fonts["sans11"], 512, 1008,
           "OFFICIAL authority's word · CONFIRMED 2+ outlets · REPORTED "
           "one outlet · CLAIM one side, unverified", GREY)
    return cv


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    fonts = load_fonts(os.path.join(here, "fonts"))
    cv = build(fonts)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not out_dir:
        if os.path.isdir("/output"):
            out_dir = "/output"
        else:
            out_dir = os.path.join(here, "out")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    png = write_png(path, cv)
    print("WROTE %s %d bytes" % (path, len(png)))


if __name__ == "__main__":
    main()
