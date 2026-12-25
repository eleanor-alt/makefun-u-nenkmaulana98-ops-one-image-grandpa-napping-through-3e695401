#!/usr/bin/env python3
"""Grandpa napping through his own surprise birthday.

Pure-stdlib deterministic renderer: flat vector-style primitives drawn on a
2x supersampled buffer, box-downsampled to 1024x1024, written as a PNG
built by hand with struct + zlib. No text, no randomness, no assets.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersample factor
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)


def _blend_row(y, x0, x1, color, alpha):
    if x1 < x0 or y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        buf[i:i + n * 3] = bytes(color) * n
    else:
        a = alpha / 255.0
        ia = 1.0 - a
        r, g, b = color
        for k in range(i, i + n * 3, 3):
            buf[k] = int(buf[k] * ia + r * a)
            buf[k + 1] = int(buf[k + 1] * ia + g * a)
            buf[k + 2] = int(buf[k + 2] * ia + b * a)


def rect(x, y, w, h, color, alpha=255):
    x0, y0 = int(x * SS), int(y * SS)
    x1, y1 = int((x + w) * SS) - 1, int((y + h) * SS) - 1
    for yy in range(max(0, y0), min(SH, y1 + 1)):
        _blend_row(yy, x0, x1, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    y0, y1 = int(cy - ry), int(cy + ry)
    for yy in range(max(0, y0), min(SH, y1 + 1)):
        t = (yy + 0.5 - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _blend_row(yy, int(cx - dx), int(cx + dx), color, alpha)


def circle(cx, cy, r, color, alpha=255):
    ellipse(cx, cy, r, r, color, alpha)


def poly(points, color, alpha=255):
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for yy in range(max(0, y0), min(SH, y1 + 1)):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                xs.append(x1 + (yc - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _blend_row(yy, int(xs[i]), int(xs[i + 1]), color, alpha)


def rrect(x, y, w, h, r, color, alpha=255):
    rect(x + r, y, w - 2 * r, h, color, alpha)
    rect(x, y + r, w, h - 2 * r, color, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, color, alpha)


def line(p1, p2, width, color, alpha=255):
    """Thick segment: quad plus round caps."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
    circle(x1, y1, width / 2, color, alpha)
    circle(x2, y2, width / 2, color, alpha)


def polyline(points, width, color, alpha=255):
    for a, b in zip(points, points[1:]):
        line(a, b, width, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=255):
    steps = max(8, int(abs(a1 - a0) / 6))
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    polyline(pts, width, color, alpha)


def ring(cx, cy, rx, ry, width, color, alpha=255):
    arc(cx, cy, rx, ry, 0, 360, width, color, alpha)


# ---------------------------------------------------------------- palette
CREAM = (255, 241, 220)
INK = (74, 48, 44)
SKIN1 = (246, 196, 154)   # grandpa
SKIN2 = (198, 132, 92)    # woman
SKIN3 = (250, 208, 170)   # kid
SKIN4 = (232, 168, 124)   # man
SKIN5 = (160, 102, 70)    # girl
WHITE = (255, 252, 246)
GREY_HAIR = (240, 238, 235)
CHAIR = (158, 54, 66)
CHAIR_D = (128, 40, 52)
CHAIR_L = (182, 78, 88)
TEAL = (34, 118, 124)
MUSTARD = (238, 172, 60)
CORAL = (244, 110, 88)
PINK = (244, 150, 178)
PURPLE = (128, 92, 180)
GREEN = (92, 176, 110)
BLUE = (86, 150, 220)
NAVY = (52, 64, 120)


def party_hat(cx, cy, w, h, tilt, color, dot):
    """Cone hat; tilt shifts the apex sideways. Base sits at cy."""
    apex = (cx + tilt, cy - h)
    poly([(cx - w / 2, cy), (cx + w / 2, cy), apex], color)
    # stripe bands as shrinking triangles near the base
    for f in (0.30, 0.58):
        bx = cx + tilt * f
        by = cy - h * f
        bw = w * (1 - f) / 2
        line((bx - bw, by), (bx + bw, by), 7, dot)
    circle(apex[0], apex[1], 11, dot)
    ellipse(cx, cy, w / 2, 8, dot)


def face_eyes(cx, cy, gap, look, r=11):
    """Wide awake eyes, pupils glancing toward `look` (-1 left, +1 right)."""
    for s in (-1, 1):
        ex = cx + s * gap
        ellipse(ex, cy, r, r * 1.15, WHITE)
        circle(ex + look * r * 0.38, cy + 1, r * 0.45, (40, 30, 28))
        circle(ex + look * r * 0.38 + 2, cy - 3, r * 0.16, WHITE)


def brows(cx, cy, gap, color=(70, 48, 36), w=6, lift=0):
    for s in (-1, 1):
        arc(cx + s * gap, cy - lift, 15, 10, 200, 340, w, color)


def balloon(cx, cy, rx, ry, color):
    # string first, wavy
    pts = [(cx + 8 * math.sin(i / 3.0), cy + ry + i * 9) for i in range(12)]
    polyline(pts, 3, (150, 120, 110))
    ellipse(cx, cy, rx, ry, color)
    ellipse(cx - rx * 0.35, cy - ry * 0.38, rx * 0.28, ry * 0.20, WHITE, 110)
    poly([(cx - 7, cy + ry - 2), (cx + 7, cy + ry - 2), (cx, cy + ry + 12)], color)


def confetti():
    spots = [
        (120, 180, CORAL), (250, 120, TEAL), (360, 90, MUSTARD),
        (660, 85, PINK), (770, 130, GREEN), (905, 190, PURPLE),
        (180, 330, MUSTARD), (845, 330, CORAL), (300, 210, PINK),
        (725, 215, BLUE), (95, 470, GREEN), (935, 480, MUSTARD),
        (420, 150, CORAL), (600, 140, TEAL), (255, 300, PURPLE),
        (765, 300, PINK), (60, 600, BLUE), (965, 600, TEAL),
    ]
    for i, (x, y, c) in enumerate(spots):
        if i % 3 == 0:
            circle(x, y, 6, c)
        elif i % 3 == 1:
            line((x - 9, y + 5), (x + 9, y - 5), 6, c)
        else:
            poly([(x, y - 9), (x + 8, y + 7), (x - 8, y + 7)], c)


def background():
    # wall gradient
    for y in range(0, 768, 4):
        t = y / 768
        c = (int(255 - 6 * t), int(240 - 34 * t), int(218 - 52 * t))
        rect(0, y, W, 4, c)
    # soft glow behind the chair
    ellipse(512, 500, 360, 340, (255, 226, 180), 120)
    ellipse(512, 500, 270, 260, (255, 234, 196), 120)
    # floor
    rect(0, 768, W, 256, (178, 118, 74))
    for i, y in enumerate(range(800, 1024, 44)):
        rect(0, y, W, 4, (152, 96, 58))
    for x in range(90, 1024, 170):
        rect(x, 768, 4, 256, (160, 104, 64), 160)
    rect(0, 752, W, 18, (240, 214, 182))          # baseboard
    # rug
    ellipse(512, 912, 448, 104, (196, 84, 78))
    ellipse(512, 912, 408, 90, (238, 196, 150))
    ellipse(512, 912, 350, 74, (214, 120, 96))
    ellipse(512, 912, 286, 58, (244, 220, 182))


def bunting():
    cols = [CORAL, MUSTARD, TEAL, PINK, GREEN, PURPLE, BLUE]
    for swag, (x0, x1, dip) in enumerate(((-20, 512, 118), (512, 1044, 118))):
        pts = []
        for i in range(41):
            t = i / 40
            x = x0 + (x1 - x0) * t
            y = 6 + dip * 4 * t * (1 - t)
            pts.append((x, y))
        polyline(pts, 4, (140, 100, 84))
        for i in range(9):
            t = (i + 0.5) / 9
            x = x0 + (x1 - x0) * t
            y = 6 + dip * 4 * t * (1 - t)
            slope = dip * 4 * (1 - 2 * t) / (x1 - x0)
            dx, dy = 30, 30 * slope
            poly([(x - dx, y - dy), (x + dx, y + dy), (x, y + 62)],
                 cols[(i + swag * 3) % len(cols)])


def balloons():
    balloon(88, 215, 52, 66, CORAL)
    balloon(168, 160, 46, 58, TEAL)
    balloon(128, 300, 42, 54, MUSTARD)
    balloon(936, 215, 52, 66, PURPLE)
    balloon(856, 160, 46, 58, PINK)
    balloon(896, 300, 42, 54, GREEN)


# ---------------------------------------------------------------- family
def woman_with_cake():
    cx = 212
    # dress
    poly([(cx - 52, 470), (cx + 52, 470), (cx + 86, 800), (cx - 86, 800)], PURPLE)
    poly([(cx - 52, 470), (cx + 52, 470), (cx + 62, 600), (cx - 62, 600)],
         (146, 112, 198))
    ellipse(cx, 806, 88, 16, (108, 76, 156))
    # tiptoe feet
    ellipse(cx - 44, 838, 30, 12, (90, 56, 120))
    ellipse(cx + 52, 826, 30, 12, (90, 56, 120))
    # shoulders + neck so the dress is not a bare rectangle
    rect(cx - 14, 452, 28, 34, SKIN2)
    ellipse(cx, 486, 58, 30, (146, 112, 198))
    # arms reaching right, hands visible under the cake tray
    line((cx + 42, 512), (cx + 62, 584), 32, (146, 112, 198))   # sleeves
    line((cx + 62, 584), (cx + 80, 658), 24, SKIN2)
    line((cx + 34, 556), (cx + 92, 612), 32, (146, 112, 198))
    line((cx + 92, 612), (cx + 158, 662), 24, SKIN2)
    circle(cx + 82, 666, 15, SKIN2)
    circle(cx + 162, 670, 15, SKIN2)
    # head
    circle(cx, 408, 60, SKIN2)
    arc(cx, 396, 62, 58, 180, 360, 34, (52, 34, 30))       # hair cap
    circle(cx - 52, 352, 24, (52, 34, 30))                  # bun
    ellipse(cx - 58, 430, 14, 34, (52, 34, 30))
    party_hat(cx + 18, 356, 62, 84, 16, CORAL, MUSTARD)
    face_eyes(cx + 6, 412, 24, look=1, r=12)
    brows(cx + 6, 388, 24, lift=4)
    ellipse(cx + 14, 452, 10, 13, (122, 52, 48))            # whispering "o"
    ellipse(cx - 34, 442, 13, 9, PINK, 130)
    ellipse(cx + 48, 442, 13, 9, PINK, 130)


def cake():
    cx, top = 352, 520
    # tray
    ellipse(cx, 648, 96, 16, (206, 210, 218))
    ellipse(cx, 642, 96, 15, (232, 236, 242))
    # layers
    rrect(cx - 78, 586, 156, 58, 12, (250, 214, 228))
    rrect(cx - 62, 540, 124, 52, 12, (255, 240, 246))
    # icing drips
    for x in range(cx - 66, cx + 70, 22):
        ellipse(x, 592, 12, 16, (244, 150, 178))
    for x in range(cx - 50, cx + 56, 20):
        ellipse(x, 546, 11, 14, (244, 110, 88))
    # berries
    for x in (cx - 40, cx - 14, cx + 14, cx + 40):
        circle(x, 536, 9, (196, 52, 78))
        circle(x - 3, 533, 3, WHITE, 180)
    # candles + flames
    for i, x in enumerate((cx - 44, cx - 22, cx, cx + 22, cx + 44)):
        rect(x - 5, 486, 10, 46, [TEAL, MUSTARD, CORAL, BLUE, GREEN][i])
        ellipse(x, 472, 9, 15, (255, 176, 64))
        ellipse(x, 476, 4.5, 8, (255, 232, 150))
        ellipse(x, 470, 20, 24, (255, 200, 90), 60)


def kid():
    cx, cy = 148, 700
    # body: striped tee + shorts, leaning in on tiptoe
    poly([(cx - 44, cy), (cx + 44, cy), (cx + 52, cy + 96), (cx - 52, cy + 96)], TEAL)
    rect(cx - 50, cy + 34, 100, 16, MUSTARD)
    rect(cx - 52, cy + 78, 104, 14, CORAL)
    poly([(cx - 52, cy + 96), (cx + 52, cy + 96), (cx + 46, cy + 140),
          (cx + 8, cy + 140), (cx, cy + 112), (cx - 8, cy + 140),
          (cx - 46, cy + 140)], NAVY)
    line((cx - 26, cy + 138), (cx - 34, cy + 196), 20, SKIN3)
    line((cx + 28, cy + 138), (cx + 52, cy + 188), 20, SKIN3)
    ellipse(cx - 40, cy + 204, 26, 11, CORAL)               # flat foot
    ellipse(cx + 66, cy + 192, 24, 11, CORAL)               # tiptoe foot
    # left arm up holding a balloon string
    line((cx - 40, cy + 24), (cx - 84, cy - 58), 20, SKIN3)
    circle(cx - 86, cy - 62, 12, SKIN3)
    balloon(cx - 92, cy - 168, 40, 50, BLUE)
    # right arm: finger to lips
    line((cx + 42, cy + 26), (cx + 74, cy - 6), 20, SKIN3)
    line((cx + 74, cy - 6), (cx + 30, cy - 44), 18, SKIN3)
    # head
    circle(cx, cy - 62, 52, SKIN3)
    arc(cx, cy - 74, 54, 48, 180, 360, 30, (120, 74, 40))
    party_hat(cx - 10, cy - 108, 58, 78, -18, MUSTARD, CORAL)
    face_eyes(cx + 8, cy - 60, 21, look=1, r=11)
    brows(cx + 8, cy - 84, 21, lift=5)
    ellipse(cx - 30, cy - 34, 11, 8, PINK, 140)
    # shushing finger over the mouth
    line((cx + 26, cy - 52), (cx + 26, cy - 20), 13, SKIN3)
    circle(cx + 26, cy - 54, 8, SKIN3)


def man_with_popper():
    cx = 812
    # trousers + shoes (one heel lifted)
    poly([(cx - 50, 640), (cx + 50, 640), (cx + 44, 826), (cx + 6, 826),
          (cx, 700), (cx - 8, 826), (cx - 46, 826)], (70, 84, 110))
    ellipse(cx - 34, 840, 32, 12, (60, 44, 40))
    ellipse(cx + 44, 830, 30, 12, (60, 44, 40))
    # shirt
    poly([(cx - 58, 472), (cx + 58, 472), (cx + 50, 652), (cx - 50, 652)], GREEN)
    poly([(cx - 58, 472), (cx + 58, 472), (cx + 54, 560), (cx - 54, 560)],
         (112, 194, 128))
    # shoulders + neck
    rect(cx - 14, 452, 28, 34, SKIN4)
    ellipse(cx, 486, 62, 30, (112, 194, 128))
    # left arm frozen mid-cheer, fist up beside the chair
    line((cx - 50, 508), (cx - 104, 452), 27, SKIN4)
    line((cx - 104, 452), (cx - 96, 388), 25, SKIN4)
    circle(cx - 95, 380, 17, SKIN4)
    # right arm bent, hand hovering near his mouth in a hush
    line((cx + 52, 512), (cx + 92, 572), 27, SKIN4)
    line((cx + 92, 572), (cx + 34, 486), 24, SKIN4)
    circle(cx + 30, 480, 14, SKIN4)
    # head
    circle(cx, 408, 60, SKIN4)
    arc(cx, 394, 62, 56, 185, 355, 30, (40, 32, 30))
    party_hat(cx - 16, 354, 62, 84, -14, TEAL, PINK)
    face_eyes(cx - 6, 412, 24, look=-1, r=12)
    brows(cx - 6, 388, 24, lift=5)
    ellipse(cx + 38, 442, 13, 9, PINK, 120)
    # a party blower drooping limp from his lips: he dares not blow it
    poly([(cx - 22, 448), (cx - 4, 458), (cx - 66, 512), (cx - 84, 494)], CORAL)
    polyline([(cx - 74, 502), (cx - 104, 528), (cx - 92, 556), (cx - 66, 548)],
             10, MUSTARD)
    line((cx + 16, 436), (cx + 16, 468), 13, SKIN4)         # shush finger
    circle(cx + 16, 434, 8, SKIN4)


def girl_with_gift():
    cx, cy = 880, 706
    # dress
    poly([(cx - 42, cy), (cx + 42, cy), (cx + 66, cy + 150), (cx - 66, cy + 150)],
         CORAL)
    ellipse(cx, cy + 152, 68, 14, (222, 88, 70))
    ellipse(cx - 34, cy + 186, 24, 10, (120, 60, 90))
    ellipse(cx + 42, cy + 176, 24, 10, (120, 60, 90))
    line((cx + 30, cy + 146), (cx + 46, cy + 172), 18, SKIN5)
    # arms holding a gift box out toward grandpa
    line((cx - 38, cy + 30), (cx - 84, cy + 66), 20, SKIN5)
    line((cx + 38, cy + 30), (cx - 30, cy + 92), 20, SKIN5)
    gx, gy = cx - 128, cy + 34
    rrect(gx, gy, 92, 76, 8, TEAL)
    rrect(gx - 6, gy - 16, 104, 26, 8, (28, 100, 106))
    rect(gx + 38, gy - 16, 16, 92, MUSTARD)
    ellipse(gx + 30, gy - 30, 20, 12, MUSTARD)
    ellipse(gx + 62, gy - 30, 20, 12, MUSTARD)
    circle(gx + 46, gy - 24, 9, CORAL)
    circle(cx - 88, cy + 70, 12, SKIN5)
    # head with puffs
    circle(cx, cy - 58, 50, SKIN5)
    circle(cx - 46, cy - 96, 24, (36, 26, 24))
    circle(cx + 46, cy - 96, 24, (36, 26, 24))
    arc(cx, cy - 70, 52, 46, 180, 360, 26, (36, 26, 24))
    party_hat(cx, cy - 104, 56, 76, 10, PINK, TEAL)
    face_eyes(cx - 8, cy - 56, 20, look=-1, r=11)
    brows(cx - 8, cy - 80, 20, color=(36, 26, 24), lift=5)
    ellipse(cx - 14, cy - 18, 9, 11, (110, 44, 40))         # whispering "o"
    ellipse(cx - 36, cy - 32, 11, 8, PINK, 150)
    ellipse(cx + 24, cy - 32, 11, 8, PINK, 150)


# ---------------------------------------------------------------- grandpa
def armchair():
    ellipse(512, 872, 268, 40, (90, 50, 40), 90)            # floor shadow
    # high back with wings
    rrect(330, 286, 364, 486, 96, CHAIR_D)
    rrect(352, 306, 320, 452, 84, CHAIR)
    ellipse(356, 470, 52, 168, CHAIR)
    ellipse(668, 470, 52, 168, CHAIR)
    ellipse(356, 470, 34, 140, CHAIR_L)
    ellipse(668, 470, 34, 140, CHAIR_L)
    # button tufts
    for x in (432, 512, 592):
        for y in (392, 478, 564):
            circle(x, y, 7, CHAIR_D)
    # seat cushion
    rrect(372, 688, 280, 92, 36, CHAIR_L)
    rrect(372, 688, 280, 40, 20, (198, 96, 104))
    # armrests
    rrect(292, 566, 108, 216, 48, CHAIR)
    rrect(624, 566, 108, 216, 48, CHAIR)
    ellipse(346, 580, 56, 34, CHAIR_L)
    ellipse(678, 580, 56, 34, CHAIR_L)
    # feet
    rect(352, 782, 30, 66, (96, 62, 44))
    rect(642, 782, 30, 66, (96, 62, 44))


def grandpa():
    # legs stretched out, slippers up
    line((448, 716), (424, 806), 62, (96, 88, 118))         # trouser legs
    line((576, 716), (604, 806), 62, (96, 88, 118))
    line((424, 800), (410, 884), 48, (96, 88, 118))
    line((604, 800), (620, 884), 48, (96, 88, 118))
    ellipse(404, 902, 46, 24, CORAL)                        # slippers
    ellipse(628, 902, 46, 24, CORAL)
    ellipse(404, 890, 30, 15, (250, 150, 128))
    ellipse(628, 890, 30, 15, (250, 150, 128))
    circle(382, 884, 12, WHITE)                             # pom-poms
    circle(650, 884, 12, WHITE)
    # torso: cardigan over a shirt, round belly
    ellipse(512, 618, 138, 142, TEAL)
    ellipse(512, 648, 114, 108, (44, 132, 138))
    poly([(472, 512), (552, 512), (512, 640)], (250, 240, 220))
    for y in (560, 612, 664, 712):
        circle(512, y, 8, MUSTARD)
    # arms resting, hands folded on the belly
    line((392, 556), (356, 652), 52, TEAL)
    line((632, 556), (668, 652), 52, TEAL)
    line((356, 652), (472, 690), 44, TEAL)
    line((668, 652), (552, 690), 44, TEAL)
    ellipse(488, 694, 34, 22, SKIN1)
    ellipse(540, 694, 34, 22, SKIN1)
    arc(512, 688, 40, 20, 20, 160, 5, (214, 158, 118))
    # head, tilted in sleep
    circle(420, 438, 22, SKIN1)                             # ears
    circle(604, 438, 22, SKIN1)
    circle(512, 428, 96, SKIN1)
    ellipse(512, 372, 62, 34, (250, 210, 172))               # bald shine
    # white hair at the sides
    ellipse(428, 402, 30, 58, GREY_HAIR)
    ellipse(596, 402, 30, 58, GREY_HAIR)
    ellipse(436, 356, 26, 30, GREY_HAIR)
    ellipse(588, 356, 26, 30, GREY_HAIR)
    # beard
    ellipse(512, 512, 84, 62, GREY_HAIR)
    ellipse(512, 540, 58, 42, (228, 226, 222))
    # nose
    ellipse(512, 462, 20, 26, (240, 178, 132))
    # moustache + small open snoring mouth
    ellipse(484, 494, 30, 13, GREY_HAIR)
    ellipse(540, 494, 30, 13, GREY_HAIR)
    ellipse(512, 516, 15, 19, (150, 76, 70))
    ellipse(512, 524, 9, 9, (196, 110, 104))
    # rosy cheeks
    ellipse(446, 478, 22, 15, PINK, 150)
    ellipse(578, 478, 22, 15, PINK, 150)
    # closed, contented eyes
    arc(468, 432, 24, 16, 15, 165, 7, INK)
    arc(556, 432, 24, 16, 15, 165, 7, INK)
    # bushy white brows
    arc(468, 406, 28, 15, 195, 345, 13, GREY_HAIR)
    arc(556, 406, 28, 15, 195, 345, 13, GREY_HAIR)
    # glasses slipped down his nose, one side lower
    ring(468, 446, 34, 30, 6, (90, 64, 52))
    ring(558, 456, 34, 30, 6, (90, 64, 52))
    line((502, 448), (524, 454), 6, (90, 64, 52))
    line((434, 440), (420, 432), 6, (90, 64, 52))
    line((592, 450), (604, 440), 6, (90, 64, 52))
    # party hat perched crookedly, already on him
    party_hat(486, 348, 84, 118, -34, MUSTARD, CORAL)
    # a stray piece of confetti resting on his beard
    line((556, 548), (576, 538), 7, TEAL)
    circle(462, 556, 6, PINK)


def zzz():
    """Three Z's drifting up from the snore, growing as they rise."""
    for cx, cy, s, w in ((598, 486, 17, 8), (636, 422, 24, 10), (688, 340, 33, 13)):
        polyline([(cx - s, cy - s), (cx + s, cy - s), (cx - s, cy + s),
                  (cx + s, cy + s)], w, NAVY)


def cat():
    """The cat, also fast asleep on the rug, tiny hat and all."""
    cx, cy = 742, 924
    ellipse(cx, cy, 74, 34, (240, 160, 96))
    arc(cx + 62, cy - 6, 34, 26, -60, 130, 15, (240, 160, 96))   # curled tail
    circle(cx - 62, cy - 12, 32, (240, 160, 96))
    poly([(cx - 88, cy - 30), (cx - 76, cy - 58), (cx - 58, cy - 34)], (240, 160, 96))
    poly([(cx - 52, cy - 38), (cx - 38, cy - 62), (cx - 28, cy - 34)], (240, 160, 96))
    poly([(cx - 82, cy - 36), (cx - 76, cy - 50), (cx - 66, cy - 38)], PINK)
    arc(cx - 74, cy - 14, 10, 7, 15, 165, 4, INK)                 # closed eyes
    arc(cx - 46, cy - 14, 10, 7, 15, 165, 4, INK)
    ellipse(cx - 60, cy - 2, 6, 4, (216, 110, 120))               # nose
    for dx in (-10, 26, 58):                                      # stripes
        arc(cx + dx, cy - 8, 16, 22, 200, 340, 6, (214, 128, 70))
    party_hat(cx - 60, cy - 40, 40, 52, 12, TEAL, MUSTARD)
    # its own tiny z
    polyline([(cx - 118, cy - 66), (cx - 100, cy - 66), (cx - 118, cy - 48),
              (cx - 100, cy - 48)], 6, NAVY)


def scene():
    background()
    bunting()
    balloons()
    woman_with_cake()
    man_with_popper()
    armchair()
    grandpa()
    cake()
    kid()
    girl_with_gift()
    cat()
    confetti()
    zzz()


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = r0 + SW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) >> 2
            out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) >> 2
            o += 3
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    scene()
    pixels = downsample()
    out_dir = "/output" if os.path.isdir("/output") else "out"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(path, pixels)
    print(f"wrote {path}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
