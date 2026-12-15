#!/usr/bin/env python3
"""Deny Everything: a golden retriever, an exploded sofa cushion, no regrets.

Pure-stdlib editorial cartoon renderer. Draws at 2x supersampling with a
small polygon rasterizer, box-downscales to 1024x1024 and writes a PNG.
"""
import math
import os
import struct
import zlib

SS = 2            # supersampling factor
SIZE = 1024       # final image is SIZE x SIZE
W = SIZE * SS
H = SIZE * SS

# --- palette -------------------------------------------------------------
WALL = (246, 223, 194)
WALL_D = (238, 208, 172)
FLOOR = (201, 139, 94)
FLOOR_D = (172, 112, 70)
RUG = (184, 74, 57)
RUG_D = (158, 58, 45)
TEAL = (23, 107, 102)
TEAL_D = (15, 77, 74)
TEAL_L = (42, 138, 130)
TEAL_XD = (11, 59, 56)
FLUFF = (255, 255, 255)
FLUFF_S = (220, 233, 242)
FLUFF_O = (141, 153, 174)
GOLD = (233, 169, 78)
GOLD_D = (201, 127, 46)
GOLD_XD = (185, 111, 36)
CREAM = (255, 241, 214)
INK = (58, 38, 24)
NOSE = (51, 48, 46)
RED = (196, 52, 48)
HALO = (242, 193, 78)
PINK = (244, 178, 160)
TEXT = (38, 50, 56)


class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def _span(self, y, x0, x1, color):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.buf[i:i + n * 3] = bytes(color) * n

    def poly(self, pts, color):
        """Scanline even-odd polygon fill. Points are in final-image units."""
        p = [(x * SS, y * SS) for x, y in pts]
        ys = [q[1] for q in p]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(H - 1, int(math.ceil(max(ys))))
        n = len(p)
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, yy1 = p[i]
                x2, yy2 = p[(i + 1) % n]
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    nodes.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(y, int(round(nodes[i])), int(round(nodes[i + 1])), color)

    def ellipse_pts(self, cx, cy, rx, ry, rot=0.0, seg=56):
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(seg):
            t = 2 * math.pi * i / seg
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        return pts

    def ellipse(self, cx, cy, rx, ry, color, rot=0.0):
        self.poly(self.ellipse_pts(cx, cy, rx, ry, rot), color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def rrect_pts(self, x, y, w, h, r, seg=10):
        pts = []
        for cx, cy, start in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0),
                              (x + r, y + h - r, 90), (x + r, y + r, 180)):
            for i in range(seg + 1):
                t = math.radians(start + 90 * i / seg)
                pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
        return pts

    def rrect(self, x, y, w, h, r, color):
        self.poly(self.rrect_pts(x, y, w, h, r), color)

    def line(self, pts, width, color, closed=False):
        """Thick polyline with round joints and caps."""
        seq = list(pts) + ([pts[0]] if closed else [])
        r = width / 2.0
        for (x1, y1), (x2, y2) in zip(seq, seq[1:]):
            dx, dy = x2 - x1, y2 - y1
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length * r, dx / length * r
            self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                       (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color)
        for x, y in seq:
            self.circle(x, y, r, color)

    def bezier(self, p0, p1, p2, p3, n=28):
        pts = []
        for i in range(n + 1):
            t = i / n
            u = 1 - t
            pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t ** 3 * p3[0],
                        u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t ** 3 * p3[1]))
        return pts

    def shape(self, pts, color, outline=INK, width=7):
        self.poly(pts, color)
        if outline:
            self.line(pts, width, outline, closed=True)

    def blob(self, cx, cy, rx, ry, color, outline=INK, width=7, rot=0.0):
        self.shape(self.ellipse_pts(cx, cy, rx, ry, rot), color, outline, width)

    def puff(self, cx, cy, r, shade=False):
        """One wobbly lump of cushion stuffing, never a perfect circle."""
        phase = (cx * 7 + cy * 13) % 360
        def wobble(scale):
            pts = []
            for i in range(18):
                t = 2 * math.pi * i / 18
                rr = r * scale * (1 + 0.15 * math.sin(3 * t + phase)
                                  + 0.08 * math.sin(5 * t + phase * 2))
                pts.append((cx + rr * math.cos(t), cy + rr * 0.88 * math.sin(t)))
            return pts
        self.poly(wobble(1.07), FLUFF_O)
        self.poly(wobble(1.0), FLUFF_S if shade else FLUFF)
        self.ellipse(cx - r * 0.3, cy - r * 0.36, r * 0.5, r * 0.3, FLUFF)
        for k in (-0.35, 0.15):
            arc = [(cx + r * (k + 0.3 * math.sin(a)), cy + r * 0.42 * math.cos(a)
                    + r * 0.18) for a in (i / 6 for i in range(7))]
            self.line(arc, max(3.0, r * 0.07), FLUFF_S)

    def cloud(self, puffs):
        for cx, cy, r in puffs:
            self.puff(cx, cy, r)

    def tuft(self, cx, cy, s=1.0):
        """A small drifting wisp of fluff."""
        for dx, dy, r in ((-16, 4, 15), (0, -6, 20), (17, 3, 16), (2, 8, 17)):
            self.puff(cx + dx * s, cy + dy * s, r * s)


# --- stroke lettering for the speech bubble ------------------------------
def arc_pts(cx, cy, rx, ry, a0, a1, n=18):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


GLYPHS = {
    "W": [[(0, 0), (0.24, 1), (0.5, 0.34), (0.76, 1), (1, 0)]],
    "H": [[(0.08, 0), (0.08, 1)], [(0.92, 0), (0.92, 1)],
          [(0.08, 0.5), (0.92, 0.5)]],
    "A": [[(0, 1), (0.5, 0), (1, 1)], [(0.24, 0.62), (0.76, 0.62)]],
    "T": [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    "C": [arc_pts(0.54, 0.5, 0.46, 0.5, -52, -308)],
    "U": [[(0.06, 0), (0.06, 0.62)] + arc_pts(0.5, 0.62, 0.44, 0.38, 180, 0)
          + [(0.94, 0)]],
    "S": [[(0.86, 0.16), (0.62, 0.0), (0.3, 0.04), (0.14, 0.24),
           (0.26, 0.44), (0.72, 0.56), (0.88, 0.74), (0.7, 0.97),
           (0.34, 1.0), (0.12, 0.86)]],
    "I": [[(0.5, 0), (0.5, 1)], [(0.16, 0), (0.84, 0)],
          [(0.16, 1), (0.84, 1)]],
    "O": [arc_pts(0.5, 0.5, 0.47, 0.5, 0, 360, 30)],
    "N": [[(0.06, 1), (0.06, 0), (0.94, 1), (0.94, 0)]],
    "?": [arc_pts(0.5, 0.3, 0.4, 0.3, 180, 425) + [(0.5, 0.68)]],
}


def draw_text(cv, text, cx, y, letter_w=36, letter_h=56, gap=11, width=13):
    total = len(text) * letter_w + (len(text) - 1) * gap
    x = cx - total / 2
    for ch in text:
        if ch == "?":
            cv.circle(x + letter_w / 2, y + letter_h + 4, width * 0.62, TEXT)
        for stroke in GLYPHS.get(ch, []):
            cv.line([(x + px * letter_w, y + py * letter_h) for px, py in stroke],
                    width, TEXT)
        x += letter_w + gap


# --- the cartoon ---------------------------------------------------------
def draw():
    cv = Canvas()

    # room: wall, skirting, floorboards, rug
    cv.poly([(0, 0), (1024, 0), (1024, 706), (0, 706)], WALL)
    cv.poly([(0, 0), (1024, 0), (1024, 120), (0, 190)], WALL_D)
    cv.poly([(0, 706), (1024, 706), (1024, 1024), (0, 1024)], FLOOR)
    for i in range(7):
        y = 736 + i * 46
        cv.line([(0, y), (1024, y - 14)], 5, FLOOR_D)
    for x in (140, 420, 700, 940):
        cv.line([(x, 712), (x - 70, 1024)], 5, FLOOR_D)
    cv.blob(512, 918, 430, 92, RUG, RUG_D, 8)
    cv.ellipse(512, 918, 356, 68, RUG_D)
    cv.ellipse(512, 918, 300, 52, RUG)

    # crooked picture frame, knocked sideways by the blast
    frame = [(96, 96), (308, 66), (332, 252), (120, 282)]
    cv.shape(frame, (122, 79, 46), INK, 7)
    inner = [(118, 112), (292, 86), (312, 236), (138, 262)]
    cv.shape(inner, (176, 216, 222), INK, 5)
    cv.poly([(126, 238), (196, 158), (248, 212), (282, 176), (306, 232)], TEAL_L)
    cv.circle(268, 122, 21, HALO)

    # sofa: back, back cushions, arms, base, legs
    cv.shape(cv.rrect_pts(118, 332, 788, 330, 64), TEAL, INK, 8)
    cv.shape(cv.rrect_pts(150, 362, 336, 252, 46), TEAL_L, TEAL_XD, 6)
    cv.shape(cv.rrect_pts(538, 362, 336, 252, 46), TEAL_L, TEAL_XD, 6)
    for x in (318, 706):  # cushion buttons
        cv.circle(x, 486, 11, TEAL_D)
    cv.shape(cv.rrect_pts(96, 596, 832, 196, 44), TEAL, INK, 8)
    cv.shape(cv.rrect_pts(128, 600, 252, 118, 36), TEAL_L, TEAL_XD, 6)
    cv.shape(cv.rrect_pts(644, 600, 252, 118, 36), TEAL_L, TEAL_XD, 6)
    for x in (58, 824):  # rolled arms
        cv.shape(cv.rrect_pts(x, 452, 142, 330, 58), TEAL_D, INK, 8)
        cv.blob(x + 71, 466, 60, 36, TEAL_L, INK, 7)
        cv.circle(x + 71, 466, 13, TEAL_D)
    for x in (168, 812):
        cv.shape([(x, 786), (x + 44, 786), (x + 36, 852), (x + 6, 852)],
                 (122, 79, 46), INK, 6)

    # the exploded centre cushion: crater, torn fabric flaps, burst seam
    cv.ellipse(512, 716, 272, 92, TEAL_XD)
    flaps = [
        [(318, 700), (196, 560), (252, 668), (196, 668), (286, 756), (238, 776),
         (356, 772)],
        [(706, 700), (828, 560), (772, 668), (828, 668), (738, 756), (786, 776),
         (668, 772)],
        [(392, 776), (356, 852), (452, 806), (470, 862), (528, 796)],
        [(632, 776), (668, 852), (572, 806), (554, 862), (496, 796)],
    ]
    for flap in flaps:
        cv.shape(flap, TEAL_L, INK, 6)
    cv.line([(330, 668), (420, 640), (512, 664), (604, 640), (694, 668)],
            7, CREAM)  # ripped seam stitching

    # stuffing bursting out behind and around the dog
    cv.cloud([(300, 668, 52), (372, 622, 60), (652, 622, 60), (724, 668, 52),
              (262, 724, 46), (762, 724, 46), (420, 596, 48), (604, 596, 48)])

    # tail, wagging with entirely unearned confidence
    tail = cv.bezier((636, 716), (756, 764), (856, 724), (876, 632))
    cv.line(tail, 64, GOLD_D)
    cv.line(tail, 64, INK)
    cv.line(tail, 50, GOLD)
    cv.line(tail[-9:], 50, CREAM)

    # haunches and body, planted dead centre of the crater
    cv.blob(392, 700, 96, 104, GOLD, INK, 8, rot=18)
    cv.blob(632, 700, 96, 104, GOLD, INK, 8, rot=-18)
    cv.blob(512, 592, 178, 198, GOLD, INK, 8)
    cv.ellipse(512, 646, 108, 136, CREAM)
    # chest ruff, zigzag cream
    ruff = [(432, 502), (466, 538), (490, 516), (512, 546), (534, 516),
            (558, 538), (592, 502), (578, 596), (446, 596)]
    cv.poly(ruff, CREAM)

    # front legs straight down into the fluff, paws crossed in innocence
    for x in (438, 528):
        cv.shape(cv.rrect_pts(x, 596, 58, 176, 28), GOLD, INK, 7)

    # collar and tag
    cv.poly([(424, 452), (600, 452), (612, 496), (412, 496)], RED)
    cv.line([(424, 452), (600, 452), (612, 496), (412, 496)], 6, INK, closed=True)
    cv.blob(512, 516, 27, 27, HALO, INK, 6)
    cv.circle(512, 516, 9, GOLD_D)

    # ears: long, floppy, not listening to accusations
    left_ear = cv.bezier((400, 210), (312, 238), (296, 372), (330, 462)) + \
        [(356, 428), (378, 478), (402, 436), (428, 472)] + \
        cv.bezier((428, 472), (438, 380), (430, 272), (400, 210))
    right_ear = [(1024 - x, y) for x, y in left_ear]
    cv.shape(left_ear, GOLD_XD, INK, 8)
    cv.shape(right_ear, GOLD_XD, INK, 8)
    cv.line(cv.bezier((374, 278), (344, 368), (352, 436), (380, 462)), 16, GOLD_D)
    cv.line(cv.bezier((650, 278), (680, 368), (672, 436), (644, 462)), 16, GOLD_D)

    # head, chin up
    cv.blob(512, 308, 158, 144, GOLD, INK, 8)
    cv.ellipse(512, 238, 112, 66, (244, 188, 102))  # forehead light
    cv.ellipse(398, 386, 34, 22, PINK, rot=-14)
    cv.ellipse(626, 386, 34, 22, PINK, rot=14)

    # muzzle, nose, smug little mouth
    cv.blob(512, 384, 92, 64, CREAM, INK, 7)
    cv.blob(512, 348, 40, 29, NOSE, INK, 6)
    cv.ellipse(496, 338, 14, 8, (140, 138, 134), rot=-18)
    cv.line([(512, 376), (512, 398)], 7, INK)
    cv.line(cv.bezier((512, 398), (488, 420), (458, 418), (446, 400)), 8, INK)
    cv.line(cv.bezier((512, 398), (542, 424), (580, 416), (586, 392)), 8, INK)
    scrap = [(578, 398), (632, 420), (612, 446), (640, 462), (596, 486),
             (584, 446), (560, 462), (566, 422)]
    cv.shape(scrap, TEAL, INK, 6)
    cv.line([(584, 414), (606, 448), (592, 472)], 5, CREAM)
    for x, y in ((452, 372), (470, 384), (560, 384), (576, 370)):
        cv.circle(x, y, 4, GOLD_D)

    # half-lidded side-eye: looking away from the evidence
    for cx in (442, 582):
        cv.blob(cx, 300, 37, 30, FLUFF, INK, 7)
        cv.circle(cx - 15, 306, 14, NOSE)
        cv.circle(cx - 20, 300, 5, FLUFF)
        lid = cv.bezier((cx - 38, 292), (cx - 12, 262), (cx + 22, 262),
                        (cx + 38, 288))
        cv.poly(lid + [(cx + 38, 268), (cx - 38, 268)], GOLD)
        cv.line(lid, 9, INK)
        brow = cv.bezier((cx - 34, 238), (cx, 220), (cx + 34, 236),
                         (cx + 38, 248))
        cv.line(brow, 10, GOLD_XD)

    # a halo, slightly crooked, and a tuft of evidence on the head
    halo = cv.ellipse_pts(512, 128, 92, 24, rot=-7)
    cv.line(halo, 15, INK, closed=True)
    cv.line(halo, 10, HALO, closed=True)
    cv.tuft(428, 178, 0.95)
    cv.tuft(648, 430, 0.8)   # fluff stuck to one ear
    cv.circle(560, 356, 13, FLUFF)  # and one piece on the muzzle
    cv.circle(560, 356, 16, FLUFF_O)
    cv.circle(560, 356, 13, FLUFF)

    # the great drift of stuffing in front of the sofa
    cv.cloud([(182, 806, 46), (262, 842, 54), (352, 866, 58), (452, 880, 60),
              (556, 884, 62), (656, 872, 58), (752, 848, 54), (842, 814, 46),
              (300, 792, 48), (410, 812, 54), (512, 822, 58), (614, 812, 54),
              (724, 792, 48), (462, 796, 46), (566, 798, 46)])
    for px in (458, 566):  # paws resting on top of the drift
        cv.blob(px, 798, 56, 38, CREAM, INK, 7)
        for dx in (-26, 0, 26):
            cv.line(cv.bezier((px + dx - 11, 812), (px + dx - 11, 792),
                              (px + dx + 11, 792), (px + dx + 11, 812)), 6, INK)
    # drifts on the arms and floor, wisps still falling
    cv.tuft(150, 592, 1.15)
    cv.tuft(884, 560, 1.0)
    cv.tuft(120, 902, 1.0)
    cv.tuft(912, 910, 1.0)
    cv.tuft(214, 392, 0.8)
    cv.tuft(128, 470, 0.65)  # one last wisp on the left arm
    cv.tuft(806, 330, 0.75)
    cv.tuft(700, 512, 0.7)
    cv.tuft(322, 512, 0.7)
    for x, y, r in ((262, 300, 12), (742, 212, 11), (176, 520, 10),
                    (852, 470, 12), (386, 120, 10)):
        cv.puff(x, y, r)

    # speech bubble: the entire defence, in two words
    cv.shape([(646, 196), (612, 322), (712, 232)], FLUFF, INK, 7)
    cv.shape(cv.rrect_pts(598, 48, 398, 196, 48), FLUFF, INK, 8)
    cv.poly([(640, 210), (700, 150), (760, 214)], FLUFF)  # hide tail seam
    draw_text(cv, "WHAT", 797, 78, letter_w=40, letter_h=58, gap=12, width=14)
    draw_text(cv, "CUSHION?", 797, 156, letter_w=38, letter_h=58, gap=8, width=14)

    return cv


def encode_png(cv):
    """Box-downscale the supersampled buffer and encode a PNG."""
    rows = []
    buf = cv.buf
    for y in range(SIZE):
        row = bytearray()
        base = y * SS * W * 3
        for x in range(SIZE):
            i = base + x * SS * 3
            j = i + W * 3
            row += bytes(((buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2,
                          (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4] + 2) >> 2,
                          (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5] + 2) >> 2))
        rows.append(b"\x00" + bytes(row))
    raw = b"".join(rows)

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    png = encode_png(draw())
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        with open(path, "wb") as fh:
            fh.write(png)
    except OSError:
        with open("entry.png", "wb") as fh:
            fh.write(png)


if __name__ == "__main__":
    main()
