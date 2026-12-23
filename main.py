#!/usr/bin/env python3
"""It Was Already Like That.

A procedural flat-illustration picture, drawn with nothing but the Python
standard library: a house cat sits very calmly beside a freshly knocked-over
coffee mug, wearing a halo and an expression of total innocence, while a
trail of coffee paw prints leads from the spill straight to its paw.

The scene is composed from vector shapes (polygons, ellipses, beziers and
thick polylines) rasterised at twice the final size and box-downsampled for
clean anti-aliased edges, then written as a 1024x1024 PNG.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final picture is SIZE x SIZE
SS = 2               # supersampling factor while drawing
W = SIZE * SS        # canvas width/height in device pixels


# --------------------------------------------------------------------------
# Canvas: an RGB bytearray plus scanline polygon fills.
# All public coordinates are in final-picture units; helpers scale by SS.
# --------------------------------------------------------------------------

class Canvas:
    def __init__(self):
        self.px = bytearray(W * W * 3)

    def _span(self, y, x0, x1, color, alpha):
        """Fill device row y from x0 to x1 (exclusive) with color/alpha."""
        if y < 0 or y >= W:
            return
        x0 = max(0, x0)
        x1 = min(W, x1)
        if x1 <= x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            r, g, b = color
            ia = 255 - alpha
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = (r * alpha + px[i] * ia) // 255
                px[i + 1] = (g * alpha + px[i + 1] * ia) // 255
                px[i + 2] = (b * alpha + px[i + 2] * ia) // 255

    def poly(self, points, color, alpha=255):
        """Even-odd scanline fill of a polygon in picture coordinates."""
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(W - 1, int(math.ceil(max(ys))))
        edges = list(zip(pts, pts[1:] + pts[:1]))
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            xs = []
            for (ax, ay), (bx, by) in edges:
                if (ay <= yc < by) or (by <= yc < ay):
                    xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(round(xs[i])), int(round(xs[i + 1])),
                           color, alpha)

    def rect(self, x, y, w, h, color, alpha=255):
        self.poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
                  color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0, seg=72):
        ca, sa = math.cos(rot), math.sin(rot)
        pts = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.poly(pts, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha, seg=56)

    def ring(self, cx, cy, rx, ry, width, color, alpha=255, rot=0.0):
        """An elliptical outline, drawn as many small overlapping discs."""
        steps = 90
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(steps):
            t = 2 * math.pi * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            self.circle(cx + ex * ca - ey * sa, cy + ex * sa + ey * ca,
                        width / 2, color, alpha)

    def thick_line(self, points, width, color, alpha=255):
        """A polyline with round joints and caps."""
        r = width / 2
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length * r, dx / length * r
            self.poly([(ax + nx, ay + ny), (bx + nx, by + ny),
                       (bx - nx, by - ny), (ax - nx, ay - ny)], color, alpha)
        for x, y in points:
            self.circle(x, y, r, color, alpha)

    def vgradient(self, x, y, w, h, top, bottom):
        bands = 48
        for i in range(bands):
            t = i / (bands - 1)
            color = tuple(int(top[c] + (bottom[c] - top[c]) * t)
                          for c in range(3))
            self.rect(x, y + h * i / bands, w, h / bands + 1, color)


def bezier(p0, p1, p2, p3, steps=36):
    """Sample a cubic bezier curve into a polyline."""
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = (u**3 * p0[0] + 3 * u * u * t * p1[0]
             + 3 * u * t * t * p2[0] + t**3 * p3[0])
        y = (u**3 * p0[1] + 3 * u * u * t * p1[1]
             + 3 * u * t * t * p2[1] + t**3 * p3[1])
        pts.append((x, y))
    return pts


def blob(cx, cy, radii, squash=1.0):
    """A closed organic blob: radii around a centre, smoothed by beziers."""
    anchors = []
    n = len(radii)
    for i, r in enumerate(radii):
        t = 2 * math.pi * i / n
        anchors.append((cx + r * math.cos(t), cy + r * squash * math.sin(t)))
    pts = []
    for i in range(n):
        a = anchors[i]
        b = anchors[(i + 1) % n]
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        # Pull the control points toward the centre for a smooth wobble.
        c1 = (a[0] + (mid[0] - cx) * 0.08, a[1] + (mid[1] - cy) * 0.08)
        c2 = (b[0] + (mid[0] - cx) * 0.08, b[1] + (mid[1] - cy) * 0.08)
        pts.extend(bezier(a, c1, c2, b, steps=10)[:-1])
    return pts


# --------------------------------------------------------------------------
# Palette: warm kitchen, ginger cat, teal mug, dark coffee.
# --------------------------------------------------------------------------

WALL_TOP = (250, 236, 210)
WALL_BOT = (238, 214, 176)
COUNTER = (196, 141, 88)
COUNTER_DARK = (160, 108, 62)
FRONT = (146, 96, 54)
FRONT_DARK = (122, 78, 42)
CAT = (232, 145, 58)
CAT_DARK = (199, 111, 36)
CAT_LIGHT = (245, 178, 105)
CREAM = (255, 243, 224)
PINK = (244, 150, 150)
INK = (58, 40, 30)
MUG = (46, 127, 134)
MUG_DARK = (33, 96, 103)
MUG_LIGHT = (84, 160, 166)
COFFEE = (74, 44, 23)
COFFEE_LIGHT = (112, 72, 40)
GOLD = (240, 190, 70)
WHITE = (255, 252, 246)
SHADOW = (90, 58, 34)


# --------------------------------------------------------------------------
# Scene pieces
# --------------------------------------------------------------------------

def draw_room(c):
    c.vgradient(0, 0, SIZE, 760, WALL_TOP, WALL_BOT)
    # Soft pool of window light behind the cat.
    c.ellipse(400, 420, 430, 400, (255, 248, 226), alpha=90)
    c.ellipse(400, 420, 300, 290, (255, 250, 234), alpha=80)
    # Framed fish picture, top left.
    c.rect(84, 92, 176, 140, (150, 104, 62))
    c.rect(98, 106, 148, 112, (214, 233, 232))
    fish = bezier((126, 162), (160, 128), (196, 128), (222, 162))
    fish += bezier((222, 162), (196, 196), (160, 196), (126, 162))
    c.poly(fish, (96, 158, 168))
    c.poly([(222, 162), (244, 140), (244, 184)], (96, 158, 168))
    c.circle(148, 156, 6, WHITE)
    c.circle(148, 156, 3, INK)
    # Shelf with jars and a plant, top right.
    c.rect(700, 236, 262, 16, (150, 104, 62))
    c.rect(724, 168, 52, 68, (226, 214, 196))
    c.rect(724, 156, 52, 14, MUG)
    c.rect(792, 184, 44, 52, (238, 226, 204))
    c.rect(792, 174, 44, 12, (196, 96, 72))
    c.poly([(884, 236), (894, 196), (934, 196), (944, 236)], (196, 96, 72))
    for dx, dy, r in [(-16, -34, 20), (2, -48, 24), (20, -32, 19),
                      (-4, -24, 18)]:
        c.circle(914 + dx, 196 + dy, r, (104, 156, 92))
    # Counter: top surface, then the front face the caption sits on.
    c.rect(0, 760, SIZE, 142, COUNTER)
    c.rect(0, 760, SIZE, 10, (214, 162, 108))
    for x in (150, 380, 640, 880):
        c.thick_line([(x, 902), (x + 60, 766)], 4, COUNTER_DARK, alpha=110)
    c.rect(0, 902, SIZE, 122, FRONT)
    c.rect(0, 902, SIZE, 8, FRONT_DARK)
    for x in (256, 512, 768):
        c.rect(x, 916, 5, 108, FRONT_DARK, alpha=120)


def draw_shadow(c, cx, cy, rx, ry):
    c.ellipse(cx, cy, rx, ry, SHADOW, alpha=70)
    c.ellipse(cx, cy, rx * 0.72, ry * 0.72, SHADOW, alpha=60)


def paw_print(c, cx, cy, scale, rot, alpha, color=COFFEE):
    """One coffee paw print: a pad plus four toes, rotated as a group."""
    ca, sa = math.cos(rot), math.sin(rot)

    def place(dx, dy):
        return (cx + (dx * ca - dy * sa) * scale,
                cy + (dx * sa + dy * ca) * scale)

    x, y = place(0, 8)
    c.ellipse(x, y, 17 * scale, 13 * scale, color, alpha=alpha, rot=rot)
    for dx, dy in [(-22, -8), (-8, -16), (8, -16), (22, -8)]:
        x, y = place(dx, dy)
        c.ellipse(x, y, 7.5 * scale, 10 * scale, color,
                  alpha=alpha, rot=rot)


def draw_spill(c):
    # The puddle: a wide wobbly blob spreading left from the mug's mouth,
    # with a thinner runnel reaching toward the cat.
    puddle = blob(722, 882, [158, 140, 108, 112, 148, 164, 132, 104],
                  squash=0.28)
    c.poly(puddle, COFFEE)
    runnel = bezier((548, 876), (508, 894), (482, 888), (456, 900))
    runnel += bezier((456, 900), (498, 910), (540, 904), (572, 894))
    c.poly(runnel, COFFEE)
    # Glossy highlights on the coffee surface.
    c.ellipse(652, 862, 84, 14, COFFEE_LIGHT, alpha=170, rot=-0.06)
    c.ellipse(748, 890, 52, 10, COFFEE_LIGHT, alpha=140, rot=0.05)
    c.ellipse(560, 890, 28, 6, COFFEE_LIGHT, alpha=130)
    # Splash droplets flung around the puddle.
    for x, y, r in [(520, 846, 9), (562, 824, 6), (600, 836, 5),
                    (884, 852, 8), (912, 884, 6), (826, 912, 7),
                    (640, 918, 6), (498, 880, 5), (934, 824, 5),
                    (588, 786, 5), (906, 788, 4)]:
        c.circle(x, y, r, COFFEE)
    # The evidence: paw prints walking away from the spill, fading as the
    # coffee wears off, ending right at the cat's front paw.
    paw_print(c, 588, 828, 0.82, -0.6, 240)
    paw_print(c, 548, 864, 0.8, -1.0, 210)
    paw_print(c, 508, 836, 0.76, -0.5, 175)


def draw_mug(c):
    draw_shadow(c, 748, 884, 168, 26)
    # Handle first (behind the body): a fat arc standing up off the top.
    handle = bezier((796, 742), (852, 668), (932, 700), (906, 786), steps=40)
    c.thick_line(handle, 34, MUG_DARK)
    c.thick_line(handle, 24, MUG)
    # Body on its side: a tapered barrel from mouth (left) to base (right).
    body = bezier((648, 724), (730, 706), (812, 714), (856, 742))
    body += bezier((856, 742), (872, 800), (872, 838), (856, 872))
    body += bezier((856, 872), (800, 896), (716, 894), (648, 876))
    body += bezier((648, 876), (632, 800), (632, 760), (648, 724))
    c.poly(body, MUG)
    # A lighter band and a paw-print logo on the barrel.
    band = bezier((700, 716), (760, 706), (820, 716), (848, 740))
    band += bezier((848, 740), (856, 762), (856, 776), (850, 792))
    band += bezier((850, 792), (800, 772), (740, 768), (694, 776))
    band += bezier((694, 776), (692, 748), (694, 728), (700, 716))
    c.poly(band, MUG_LIGHT, alpha=200)
    paw_print(c, 772, 824, 0.8, 0.25, 235, color=CREAM)
    # Mouth: rim ellipse, dark inside, coffee still sloshing at the lip.
    c.ellipse(648, 800, 40, 78, MUG_LIGHT)
    c.ellipse(646, 800, 31, 67, (24, 66, 72))
    c.ellipse(644, 822, 27, 44, COFFEE)
    c.ellipse(640, 806, 16, 22, COFFEE_LIGHT, alpha=160)
    # Drips running from the lip into the puddle.
    c.thick_line([(630, 856), (622, 884)], 9, COFFEE)
    c.circle(620, 892, 8, COFFEE)
    # Steam curls rising off the spill.
    for x, sway in [(648, 16), (706, -14), (764, 12)]:
        steam = []
        for i in range(25):
            t = i / 24
            steam.append((x + sway * math.sin(t * 5.2), 712 - t * 118))
        c.thick_line(steam, 11, WHITE, alpha=110)


def draw_cat(c):
    draw_shadow(c, 402, 888, 238, 30)
    # Tail curled around the front, striped, tip resting by the spill.
    tail = bezier((586, 812), (640, 872), (540, 916), (420, 912), steps=40)
    tail += bezier((420, 912), (322, 908), (238, 884), (226, 838), steps=40)
    c.thick_line(tail, 52, CAT)
    for i in range(4, len(tail) - 6, 11):
        x, y = tail[i]
        c.circle(x, y, 21, CAT_DARK, alpha=95)
    # Body: a calm pear, haunches wide at the base.
    body = bezier((402, 452), (300, 470), (238, 600), (232, 760))
    body += bezier((232, 760), (230, 852), (300, 892), (402, 892))
    body += bezier((402, 892), (504, 892), (574, 852), (572, 760))
    body += bezier((572, 760), (566, 600), (504, 470), (402, 452))
    c.poly(body, CAT)
    # Haunch shading and side stripes.
    c.ellipse(282, 788, 62, 92, CAT_DARK, alpha=90, rot=0.35)
    c.ellipse(522, 788, 62, 92, CAT_DARK, alpha=90, rot=-0.35)
    for sx, sy, rot in [(268, 640, 0.5), (262, 706, 0.35),
                        (536, 640, -0.5), (542, 706, -0.35)]:
        c.ellipse(sx, sy, 34, 11, CAT_DARK, alpha=170, rot=rot)
    # Cream belly.
    c.ellipse(402, 726, 104, 150, CREAM)
    # Front legs straight down, paws neatly together: the pose of a cat
    # that has been sitting here the whole time and done nothing at all.
    for lx in (352, 452):
        c.thick_line([(lx, 646), (lx, 848)], 62, CAT)
        c.ellipse(lx, 862, 42, 26, CAT_LIGHT)
        for tx in (-16, 0, 16):
            c.thick_line([(lx + tx, 848), (lx + tx, 868)], 5, CAT_DARK,
                         alpha=160)
    # One paw is faintly coffee-stained. Pure coincidence, obviously.
    c.ellipse(452, 856, 34, 20, COFFEE, alpha=90)
    c.ellipse(466, 846, 14, 9, COFFEE, alpha=110)
    # Ears, up and attentive.
    for ex, flip in [(268, -1), (536, 1)]:
        ear = [(ex, 300), (ex + flip * 26, 128), (ex + flip * 128, 226)]
        ear += bezier(ear[2], (ex + flip * 70, 286), (ex + flip * 20, 306),
                      ear[0], steps=16)
        c.poly(ear, CAT)
        inner = [(ex + flip * 18, 272), (ex + flip * 30, 168),
                 (ex + flip * 92, 232)]
        c.poly(inner, PINK)
    # Head.
    c.ellipse(402, 368, 192, 168, CAT)
    c.ellipse(402, 300, 150, 96, CAT_LIGHT, alpha=110)
    # Forehead stripes.
    for sx, sy, rot in [(402, 226, 0.0), (344, 238, -0.35), (460, 238, 0.35)]:
        c.ellipse(sx, sy, 12, 34, CAT_DARK, alpha=180, rot=rot)
    # Cheek stripes.
    for sx, sy, rot in [(238, 392, 0.25), (246, 438, 0.45),
                        (566, 392, -0.25), (558, 438, -0.45)]:
        c.ellipse(sx, sy, 36, 10, CAT_DARK, alpha=160, rot=rot)
    # Muzzle.
    c.ellipse(402, 462, 96, 62, CREAM)
    c.ellipse(402, 430, 54, 34, CREAM)
    # Blush: the faintest hint of a conscience.
    c.ellipse(272, 452, 34, 18, PINK, alpha=120, rot=0.2)
    c.ellipse(532, 452, 34, 18, PINK, alpha=120, rot=-0.2)
    # Eyes: huge, wide, and looking pointedly away from the mug.
    for ex in (322, 482):
        c.ellipse(ex, 362, 56, 66, WHITE)
        c.circle(ex - 22, 336, 21, INK)          # pupil glancing up-left
        c.circle(ex - 29, 328, 7, WHITE)         # catchlight
        c.circle(ex - 13, 346, 3.5, WHITE)
        # Upper lid line and a raised, innocent brow.
        lid = bezier((ex - 54, 344), (ex - 30, 292), (ex + 30, 292),
                     (ex + 54, 344), steps=24)
        c.thick_line(lid, 7, CAT_DARK)
        brow = bezier((ex - 44, 272), (ex - 16, 252), (ex + 24, 252),
                      (ex + 46, 270), steps=24)
        c.thick_line(brow, 8, CAT_DARK, alpha=200)
    # Nose and a small, flat, unbothered mouth.
    c.poly([(384, 438), (420, 438), (402, 458)], (226, 110, 110))
    mouth = bezier((402, 458), (402, 474), (386, 482), (368, 476), steps=16)
    mouth += bezier((402, 458), (402, 474), (418, 482), (436, 476),
                    steps=16)[::-1]
    c.thick_line(mouth, 6, INK)
    c.ellipse(452, 506, 8, 13, COFFEE, alpha=215)
    c.circle(448, 522, 4, COFFEE, alpha=200)
    # Whiskers.
    for wy, tilt in [(438, -14), (458, 0), (478, 14)]:
        c.thick_line([(306, wy), (196, wy + tilt)], 5, WHITE, alpha=210)
        c.thick_line([(498, wy), (608, wy + tilt)], 5, WHITE, alpha=210)
    # The halo: slightly crooked, because nobody here is perfect.
    c.ring(402, 128, 118, 30, 17, GOLD, alpha=70, rot=-0.07)
    c.ring(402, 128, 118, 30, 10, GOLD, alpha=235, rot=-0.07)
    c.ring(402, 124, 118, 30, 4, (255, 224, 140), alpha=235, rot=-0.07)


# --------------------------------------------------------------------------
# Caption: a tiny 5x7 bitmap font, just the letters the caption needs.
# --------------------------------------------------------------------------

FONT = {
    "a": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "d": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "e": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "h": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "i": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "k": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "l": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "r": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "s": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "t": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "w": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    ".": [".....", ".....", ".....", ".....", ".....", ".##..", ".##.."],
    " ": ["....."] * 7,
}


def draw_caption(c, text, cx, cy, scale, color):
    advance = 6 * scale
    x = cx - advance * len(text) / 2
    for ch in text:
        glyph = FONT[ch]
        for row_i, row in enumerate(glyph):
            for col_i, cell in enumerate(row):
                if cell == "#":
                    c.rect(x + col_i * scale, cy + row_i * scale,
                           scale, scale, color)
        x += advance


# --------------------------------------------------------------------------
# Output: box-downsample the supersampled canvas and encode a PNG.
# --------------------------------------------------------------------------

def downsample(px):
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        dst = y * SIZE * 3
        for x in range(SIZE):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            j = dst + 3 * x
            out[j] = (px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) // 4
            out[j + 1] = (px[i0 + 1] + px[i0 + 4]
                          + px[i1 + 1] + px[i1 + 4]) // 4
            out[j + 2] = (px[i0 + 2] + px[i0 + 5]
                          + px[i1 + 2] + px[i1 + 5]) // 4
    return out


def png_bytes(rgb):
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)  # filter: none
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    canvas = Canvas()
    draw_room(canvas)
    draw_mug(canvas)
    draw_cat(canvas)
    draw_spill(canvas)
    draw_caption(canvas, "it was already like that.", 512, 936, 6.4,
                 (255, 240, 214))
    picture = png_bytes(downsample(canvas.px))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(picture)


if __name__ == "__main__":
    main()
