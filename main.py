#!/usr/bin/env python3
"""Sunflower Kitten - a cute cat picture painted entirely by code.

A fluffy ginger kitten is the heart of a giant sunflower: golden petals
halo the big amber eyes, a tiny butterfly rests on one ear, and the whole
frame glows with warm late-afternoon light. This program draws every
pixel itself from a fixed seed - no network, no clock, no files read at
run time - so each run writes byte-identical entry.png output.
"""

import math
import os
import random
import struct
import zlib

W = 1024
H = 1024
CX = 512
CY = 520
SEED = 20261130

# The canvas: one bytearray per scanline, RGB.
ROWS = [bytearray(W * 3) for _ in range(H)]


def _px(row, x, color, alpha):
    """Blend one pixel of a scanline toward a colour."""
    a = int(alpha)
    if a <= 0 or x < 0 or x >= W:
        return
    i = 3 * x
    if a >= 255:
        row[i] = color[0]
        row[i + 1] = color[1]
        row[i + 2] = color[2]
        return
    row[i] = (color[0] * a + row[i] * (255 - a)) // 255
    row[i + 1] = (color[1] * a + row[i + 1] * (255 - a)) // 255
    row[i + 2] = (color[2] * a + row[i + 2] * (255 - a)) // 255


def paint_span(y, xa, xb, color, alpha=255):
    """Paint one horizontal run on a scanline, feathered at both ends."""
    if y < 0 or y >= H:
        return
    xa = max(0.0, xa)
    xb = min(float(W), xb)
    if xb - xa <= 0:
        return
    row = ROWS[y]
    xl = int(math.floor(xa))
    xr = int(math.floor(xb))
    if xr > xl:
        _px(row, xl, color, alpha * (xl + 1 - xa))
        _px(row, xr, color, alpha * (xb - xr))
    else:
        # The whole span lands inside a single pixel.
        _px(row, xl, color, alpha * (xb - xa))
        return
    lo = xl + 1
    hi = xr
    if hi > lo:
        if alpha >= 255:
            row[lo * 3:hi * 3] = bytes(color) * (hi - lo)
        else:
            for x in range(lo, hi):
                _px(row, x, color, alpha)


def paint_ellipse(cx, cy, rx, ry, color, alpha=255):
    """Fill an axis-aligned ellipse, one span per scanline."""
    top = max(0, int(math.floor(cy - ry)))
    bot = min(H - 1, int(math.ceil(cy + ry)))
    for y in range(top, bot + 1):
        dy = (y + 0.5 - cy) / ry
        q = 1.0 - dy * dy
        if q <= 0:
            continue
        half = rx * math.sqrt(q)
        paint_span(y, cx - half, cx + half, color, alpha)


def paint_disc(cx, cy, r, color, alpha=255):
    paint_ellipse(cx, cy, r, r, color, alpha)


def paint_poly(points, color, alpha=255):
    """Fill a polygon with a scanline pass, antialiased at the edges."""
    ys = [p[1] for p in points]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(points)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x0, y0p = points[i]
            x1, y1p = points[(i + 1) % n]
            if (y0p <= yc < y1p) or (y1p <= yc < y0p):
                t = (yc - y0p) / (y1p - y0p)
                xs.append(x0 + t * (x1 - x0))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            paint_span(y, xs[k], xs[k + 1], color, alpha)


def paint_rellipse(cx, cy, rx, ry, angle_deg, color, alpha=255):
    """Fill a rotated ellipse, sampled as a 16-point polygon."""
    a = math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for i in range(16):
        t = 2.0 * math.pi * i / 16.0
        ex = rx * math.cos(t)
        ey = ry * math.sin(t)
        pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
    paint_poly(pts, color, alpha)


def paint_line(x0, y0, x1, y1, color, alpha=200, width=2):
    """Draw a soft line by stamping blended dots along it."""
    steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
    half = width // 2
    for i in range(steps + 1):
        t = i / steps
        x = int(round(x0 + (x1 - x0) * t))
        y = int(round(y0 + (y1 - y0) * t))
        for dy in range(-half, half + 1):
            if 0 <= y + dy < H:
                for dx in range(-half, half + 1):
                    _px(ROWS[y + dy], x + dx, color, alpha)


def paint_glow(cx, cy, r, color, alpha):
    """A soft radial glow built from fading concentric discs."""
    rings = 14
    for i in range(rings, 0, -1):
        frac = i / rings
        paint_ellipse(cx, cy, r * frac, r * frac, color,
                      alpha * (1.0 - frac) * 0.28)


def paint_soft_disc(cx, cy, r, color, alpha):
    """A small disc with a smooth radial falloff."""
    y0 = max(0, int(math.floor(cy - r)))
    y1 = min(H - 1, int(math.ceil(cy + r)))
    x0 = max(0, int(math.floor(cx - r)))
    x1 = min(W - 1, int(math.ceil(cx + r)))
    r2 = r * r
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        row = ROWS[y]
        for x in range(x0, x1 + 1):
            dx = x + 0.5 - cx
            d2 = dx * dx + dy * dy
            if d2 < r2:
                f = 1.0 - d2 / r2
                _px(row, x, color, alpha * f * f)


def hash01(x, y, salt):
    """A tiny deterministic hash: integer coordinates in, 0..1 out."""
    h = (x * 374761393 + y * 668265263 + salt * 974634211) & 0xFFFFFFFF
    h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
    h = (h ^ (h >> 16)) & 0xFFFFFFFF
    return h / 4294967295.0


# ---------------------------------------------------------------- palette
CREAM_TOP = (255, 243, 214)
PEACH_BOTTOM = (255, 214, 158)
GOLD_DEEP = (232, 164, 32)
GOLD = (255, 196, 66)
GOLD_LIGHT = (255, 216, 120)
DISC_OUTER = (80, 48, 22)
DISC_INNER = (104, 66, 30)
SEED_DARK = (70, 42, 18)
SEED_LIGHT = (130, 86, 42)
FUR = (244, 178, 105)
FUR_LIGHT = (252, 222, 180)
FUR_DARK = (214, 130, 70)
EAR_PINK = (240, 160, 165)
EYE_RIM = (96, 58, 18)
EYE_AMBER = (222, 148, 44)
EYE_LIGHT = (240, 176, 74)
PUPIL = (20, 12, 8)
NOSE = (232, 120, 130)
MOUTH = (150, 90, 60)
BLUSH = (244, 150, 150)


def draw_background(rng):
    for y in range(H):
        t = y / (H - 1)
        r = int(CREAM_TOP[0] + (PEACH_BOTTOM[0] - CREAM_TOP[0]) * t)
        g = int(CREAM_TOP[1] + (PEACH_BOTTOM[1] - CREAM_TOP[1]) * t)
        b = int(CREAM_TOP[2] + (PEACH_BOTTOM[2] - CREAM_TOP[2]) * t)
        ROWS[y][:] = bytes((r, g, b)) * W
    # Warm afternoon glow pooled behind the flower.
    paint_glow(CX, CY - 50, 560, (255, 222, 130), 90)
    # Lazy golden bokeh drifting through the light.
    for _ in range(14):
        bx = rng.uniform(40, W - 40)
        by = rng.uniform(40, H - 40)
        br = rng.uniform(16, 58)
        bcol = rng.choice([(255, 236, 180), (255, 210, 140),
                           (255, 244, 214)])
        paint_soft_disc(bx, by, br, bcol, rng.uniform(28, 70))


def petal_points(angle_deg, base_r, tip_r, half_w):
    """One pointed petal as a polygon, fanning out from the flower's heart."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    px, py = -dy, dx
    left = []
    right = []
    for s in (0.0, 0.15, 0.3, 0.5, 0.7, 0.85, 1.0):
        rr = base_r + (tip_r - base_r) * s
        wdt = half_w * math.sin(math.pi * (s ** 0.8))
        mx = CX + dx * rr
        my = CY + dy * rr
        left.append((mx + px * wdt, my + py * wdt))
        right.append((mx - px * wdt, my - py * wdt))
    return left + right[::-1]


def draw_sunflower(rng):
    # Rear petal ring in deeper gold, turned half a step so it peeks out.
    for i in range(16):
        ang = i * 22.5 + 11.25
        paint_poly(petal_points(ang, 150, 428, 58), GOLD_DEEP)
    # Front ring, brighter, each petal lit by a pale stripe down its middle.
    for i in range(16):
        ang = i * 22.5
        paint_poly(petal_points(ang, 150, 430, 62), GOLD)
        paint_poly(petal_points(ang, 190, 400, 26), GOLD_LIGHT, 170)
    # The flower's dark heart, a ring of seeds showing past the face.
    paint_disc(CX, CY, 268, DISC_OUTER)
    paint_disc(CX, CY, 252, DISC_INNER)
    # Speckle the visible ring with seeds, two browns alternating.
    for sy in range(CY - 268, CY + 269, 13):
        for sx in range(CX - 268, CX + 269, 13):
            dx = sx - CX
            dy = sy - CY
            d2 = dx * dx + dy * dy
            if 218 * 218 < d2 < 262 * 262 and hash01(sx, sy, 7) > 0.35:
                shade = SEED_DARK if hash01(sx, sy, 11) > 0.5 else SEED_LIGHT
                paint_disc(sx, sy, 3.5, shade)


def draw_ears():
    # Big soft ears with gently rounded tips, pink lining tucked inside.
    paint_poly([(348, 408), (312, 312), (336, 292), (446, 352)], FUR)
    paint_poly([(370, 382), (344, 322), (360, 308), (416, 354)], EAR_PINK)
    paint_poly([(676, 408), (712, 312), (688, 292), (578, 352)], FUR)
    paint_poly([(654, 382), (680, 322), (664, 308), (608, 354)], EAR_PINK)


def draw_face(rng):
    # A soft ruff of fur bumps ringing the face, drawn before the face.
    for i in range(20):
        ang = 2.0 * math.pi * i / 20.0 + rng.uniform(-0.08, 0.08)
        rr = 206 + rng.uniform(-3, 6)
        tx = CX + rr * math.cos(ang)
        ty = CY + rr * math.sin(ang)
        paint_rellipse(tx, ty, 12, 16, math.degrees(ang), FUR)
    paint_disc(CX, CY, 205, FUR)
    # Lighter muzzle cheeks and a soft patch on the forehead.
    paint_ellipse(CX - 48, CY + 78, 52, 36, FUR_LIGHT)
    paint_ellipse(CX + 48, CY + 78, 52, 36, FUR_LIGHT)
    paint_ellipse(CX, CY - 118, 92, 62, FUR_LIGHT, 150)
    # Small ginger tabby marks across the forehead and on the cheeks.
    paint_rellipse(CX - 56, CY - 158, 24, 7, -14, FUR_DARK, 200)
    paint_rellipse(CX, CY - 168, 24, 7, 0, FUR_DARK, 200)
    paint_rellipse(CX + 56, CY - 158, 24, 7, 14, FUR_DARK, 200)
    paint_rellipse(CX - 158, CY - 30, 22, 7, -28, FUR_DARK, 220)
    paint_rellipse(CX + 158, CY - 30, 22, 7, 28, FUR_DARK, 220)


def draw_eye(ex, ey):
    # Wide, round, bright eyes: the whole picture hangs on this gaze.
    paint_ellipse(ex, ey, 52, 58, EYE_RIM)
    paint_ellipse(ex, ey, 48, 54, EYE_AMBER)
    paint_ellipse(ex, ey + 8, 36, 40, EYE_LIGHT)
    # Round pupil, wide open in the golden light, with a darker core.
    paint_ellipse(ex, ey, 15, 27, PUPIL)
    paint_ellipse(ex, ey, 7, 20, (45, 26, 12))
    # Two sparkles: one big catchlight, one small echo below it.
    paint_disc(ex - 16, ey - 20, 14, (255, 255, 255))
    paint_disc(ex + 15, ey + 22, 6, (255, 255, 255), 225)


def draw_muzzle():
    paint_disc(CX - 42, CY + 88, 10, BLUSH, 70)
    paint_disc(CX + 42, CY + 88, 10, BLUSH, 70)
    paint_poly([(488, 575), (536, 575), (512, 600)], NOSE)
    paint_disc(504, 582, 5, (255, 190, 195), 200)
    # Little "w" mouth under the nose.
    for pts in ([(512, 600), (500, 614), (488, 612)],
                [(512, 600), (524, 614), (536, 612)]):
        for i in range(len(pts) - 1):
            paint_line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                       MOUTH, 210, 3)
    # A tiny pink tongue peeking out, mid-lick.
    paint_rellipse(CX, CY + 104, 10, 8, 0, (240, 140, 150))
    # Whiskers, three a side, fine and light, mirrored across the face.
    for (x0, y0, x1, y1) in ((470, 590, 330, 560), (468, 605, 325, 610),
                             (472, 620, 340, 660)):
        paint_line(x0, y0, x1, y1, (120, 85, 50), 170, 2)
        paint_line(1024 - x0, y0, 1024 - x1, y1, (120, 85, 50), 170, 2)


def draw_fur(rng):
    """Hundreds of tiny strokes give the coat its fluffy texture."""
    for _ in range(700):
        ang = rng.uniform(0, 2.0 * math.pi)
        rad = rng.uniform(30, 198)
        sx = CX + rad * math.cos(ang)
        sy = CY + rad * math.sin(ang)
        ln = rng.uniform(5, 10)
        tilt = ang + rng.uniform(-0.5, 0.5)
        shade = FUR_DARK if rng.random() < 0.5 else FUR_LIGHT
        paint_line(sx, sy, sx + ln * math.cos(tilt), sy + ln * math.sin(tilt),
                   shade, 55, 1)


def draw_paws():
    # Two little paws peeking out at the bottom, gripping a petal.
    for px in (430, 594):
        paint_ellipse(px, 712, 58, 40, (250, 214, 165))
        paint_ellipse(px, 700, 40, 24, FUR_LIGHT, 160)
        for toe in (px - 18, px + 18):
            paint_line(toe, 700, toe, 726, (200, 140, 85), 200, 3)


def draw_butterfly():
    """A tiny visitor with spread wings, resting on the left ear tip."""
    paint_rellipse(318, 296, 20, 12, -35, (150, 200, 240))
    paint_rellipse(326, 318, 15, 10, -25, (240, 170, 205))
    paint_rellipse(352, 294, 19, 11, 30, (150, 200, 240))
    paint_rellipse(346, 316, 14, 9, 20, (240, 170, 205))
    paint_line(334, 288, 338, 322, (60, 50, 70), 230, 3)
    paint_line(336, 290, 326, 278, (60, 50, 70), 200, 2)
    paint_line(336, 290, 348, 278, (60, 50, 70), 200, 2)


def draw_vignette():
    # A whisper of shade in the corners holds the eye in the middle.
    for (vx, vy) in ((0, 0), (W, 0), (0, H), (W, H)):
        paint_soft_disc(vx, vy, 300, (60, 30, 10), 26)


def encode_png():
    """Encode the canvas as PNG, picking the smaller of two row filters."""
    raw_none = bytearray()
    raw_up = bytearray()
    prev = bytes(W * 3)
    for row in ROWS:
        raw_none.append(0)
        raw_none += row
        raw_up.append(2)
        raw_up += bytes(map(lambda a, b: (a - b) & 0xFF, row, prev))
        prev = bytes(row)
    data_none = zlib.compress(bytes(raw_none), 9)
    data_up = zlib.compress(bytes(raw_up), 9)
    # Keep whichever filtered stream compresses smaller.
    body = data_up if len(data_up) < len(data_none) else data_none

    def chunk(kind, payload):
        return (struct.pack(">I", len(payload)) + kind + payload +
                struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", ihdr)
    png += chunk(b"IDAT", body)
    png += chunk(b"IEND", b"")
    return png


def main():
    # One fixed seed drives every random choice, so runs agree byte for byte.
    rng = random.Random(SEED)
    draw_background(rng)
    draw_sunflower(rng)
    draw_ears()
    draw_face(rng)
    draw_eye(CX - 84, CY - 15)
    draw_eye(CX + 84, CY - 15)
    draw_muzzle()
    draw_fur(rng)
    draw_paws()
    draw_butterfly()
    draw_vignette()
    png = encode_png()
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(png)
    print("wrote %s (%d bytes)" % (path, len(png)))


if __name__ == "__main__":
    main()
