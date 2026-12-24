#!/usr/bin/env python3
"""A cat secretly running a Christmas bakery, drawn from scratch.

Pure-stdlib procedural illustration: a supersampled raster canvas with
span-filled shapes, downscaled to 1024x1024 and written as a PNG.
No network, no assets, fully deterministic.
"""
import math
import os
import struct
import sys
import zlib

S = 2                 # supersampling factor
W = H = 1024
IW, IH = W * S, H * S
px = bytearray(IW * IH * 3)


def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))


def span(y, x0, x1, col):
    if y < 0 or y >= IH:
        return
    x0 = max(0, int(x0)); x1 = min(IW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * IW + x0) * 3
    px[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    for yy in range(int(y * S), int((y + h) * S)):
        span(yy, x * S, (x + w) * S - 1, col)


def ellipse(cx, cy, rx, ry, col):
    y0, y1 = int((cy - ry) * S), int((cy + ry) * S)
    for yy in range(y0, y1 + 1):
        t = ((yy / S) - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, (cx - dx) * S, (cx + dx) * S, col)


def circle(cx, cy, r, col):
    ellipse(cx, cy, r, r, col)


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col)


def poly(pts, col):
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
        y = yy / S
        xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i] * S, xs[i + 1] * S, col)


def line(x1, y1, x2, y2, w, col):
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) / 2))
    for i in range(n + 1):
        t = i / n
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col)


def curve(pts, w, col):
    for i in range(len(pts) - 1):
        line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, col)


def glow(cx, cy, r, col, alpha):
    """Soft radial light, alpha-blended per pixel."""
    for yy in range(int((cy - r) * S), int((cy + r) * S) + 1):
        if yy < 0 or yy >= IH:
            continue
        dy = yy / S - cy
        if abs(dy) > r:
            continue
        dx = math.sqrt(r * r - dy * dy)
        for xx in range(int((cx - dx) * S), int((cx + dx) * S) + 1):
            if xx < 0 or xx >= IW:
                continue
            d = math.hypot(xx / S - cx, dy) / r
            a = alpha * (1 - d) ** 2
            i = (yy * IW + xx) * 3
            px[i] = int(px[i] * (1 - a) + col[0] * a)
            px[i + 1] = int(px[i + 1] * (1 - a) + col[1] * a)
            px[i + 2] = int(px[i + 2] * (1 - a) + col[2] * a)


FONT = {
    'A': "01110 10001 10001 11111 10001 10001 10001",
    'B': "11110 10001 10001 11110 10001 10001 11110",
    'C': "01110 10001 10000 10000 10000 10001 01110",
    'D': "11100 10010 10001 10001 10001 10010 11100",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'G': "01110 10001 10000 10111 10001 10001 01111",
    'H': "10001 10001 10001 11111 10001 10001 10001",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'K': "10001 10010 10100 11000 10100 10010 10001",
    'L': "10000 10000 10000 10000 10000 10000 11111",
    'M': "10001 11011 10101 10101 10001 10001 10001",
    'N': "10001 11001 10101 10011 10001 10001 10001",
    'O': "01110 10001 10001 10001 10001 10001 01110",
    'P': "11110 10001 10001 11110 10000 10000 10000",
    'R': "11110 10001 10001 11110 10100 10010 10001",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'U': "10001 10001 10001 10001 10001 10001 01110",
    'Y': "10001 10001 01010 00100 00100 00100 00100",
    '!': "00100 00100 00100 00100 00100 00000 00100",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def text(s, cx, y, size, col):
    w = len(s) * 6 * size - size
    x = cx - w / 2
    for ch in s:
        rows = FONT[ch].split()
        for r, row in enumerate(rows):
            for c, bit in enumerate(row):
                if bit == '1':
                    rect(x + c * size, y + r * size, size, size, col)
        x += 6 * size


# palette
WALL, WALL2 = C('#1d4a47'), C('#123330')
WOOD, WOOD2, WOOD3 = C('#8a5a33'), C('#6e4423'), C('#a9743f')
CREAM, FLOUR = C('#f7ead2'), C('#fffaf0')
CAT, CAT2, CAT3 = C('#e8913a'), C('#c96f22'), C('#f6b563')
RED, RED2 = C('#c22f2f'), C('#9c2222')
GREEN, GREEN2 = C('#2e7d4f'), C('#1f5c39')
GOLD, NIGHT = C('#f2b544'), C('#16294d')
INK = C('#2b1d12')


def background():
    for y in range(H):                      # wall gradient
        t = y / H
        col = tuple(int(WALL[i] * (1 - t) + WALL2[i] * t) for i in range(3))
        rect(0, y, W, 1, col)
    rect(0, 806, W, 218, C('#5d3d22'))      # floor
    for i in range(9):
        rect(0, 806 + i * 26, W, 3, C('#4a2f18'))
    for i in range(7):
        rect(60 + i * 150, 806, 3, 218, C('#52361d'))
    ellipse(512, 950, 430, 62, C('#7a2e2e'))          # rug
    ellipse(512, 950, 390, 50, C('#8f3a34'))
    ellipse(512, 950, 330, 38, C('#7a2e2e'))


def window():
    rrect(52, 92, 272, 356, 90, WOOD2)
    rrect(70, 110, 236, 320, 76, NIGHT)
    circle(248, 176, 34, C('#f4e3b2'))                # moon
    circle(232, 164, 30, NIGHT)
    for x, y, r in [(110, 150, 3), (150, 210, 2), (120, 280, 3), (270, 260, 2),
                    (200, 140, 2), (90, 340, 2), (280, 330, 3), (170, 330, 2)]:
        circle(x, y, r, C('#ffeec2'))
    for i in range(46):                               # snow
        x = 84 + (i * 53) % 210; y = 126 + (i * 37) % 280
        circle(x, y, 2.5, C('#dfeaf5'))
    ellipse(188, 436, 130, 26, C('#e8f0f7'))          # snowy sill drift
    rect(182, 110, 10, 320, WOOD2)
    rect(70, 262, 236, 10, WOOD2)
    rrect(40, 440, 296, 22, 8, WOOD)
    # hanging CLOSED sign: nobody should be here
    line(140, 286, 140, 318, 3, INK); line(238, 286, 238, 318, 3, INK)
    rrect(118, 318, 142, 52, 8, C('#f3e2c2'))
    rrect(124, 324, 130, 40, 6, C('#e8d3ac'))
    text("CLOSED", 189, 334, 3.4, RED2)


def garland(x0, x1, y, sag):
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((x0 + (x1 - x0) * t, y + sag * 4 * t * (1 - t)))
    curve(pts, 9, GREEN2)
    curve(pts, 5, GREEN)
    cols = [RED, GOLD, C('#e86a92'), C('#7fc8bc'), C('#f28c4b')]
    for i in range(1, 14):
        t = i / 14
        x = x0 + (x1 - x0) * t; yy = y + sag * 4 * t * (1 - t)
        circle(x, yy + 12, 9, cols[i % len(cols)])
        circle(x - 3, yy + 9, 3, C('#fff3d6'))


def sign_and_clock():
    rrect(326, 64, 452, 84, 14, WOOD2)
    rrect(336, 74, 432, 64, 10, WOOD)
    text("SHHH! NIGHT BAKERY", 552, 92, 3.9, CREAM)
    circle(838, 150, 62, WOOD2)                       # midnight clock
    circle(838, 150, 52, CREAM)
    for i in range(12):
        a = i * math.pi / 6
        circle(838 + 42 * math.sin(a), 150 - 42 * math.cos(a), 3.5, INK)
    line(838, 150, 838, 112, 6, INK)                  # both hands on 12
    line(838, 150, 846, 118, 4, RED)
    circle(838, 150, 6, RED)


def shelf():
    for y in (512, 606):
        rrect(44, y, 262, 16, 6, WOOD)
        rect(60, y + 16, 12, 26, WOOD2); rect(278, y + 16, 12, 26, WOOD2)
    jars = [(84, RED), (140, GOLD), (196, GREEN), (252, C('#e86a92'))]
    for x, col in jars:                               # jam jars, top shelf
        rrect(x - 22, 452, 44, 60, 10, C('#e9dcc0'))
        rrect(x - 18, 466, 36, 42, 8, col)
        rect(x - 24, 444, 48, 12, WOOD2)
    for i, x in enumerate((86, 150, 214, 268)):       # loaves, lower shelf
        ellipse(x, 584, 34, 22, C('#d99a4e'))
        ellipse(x, 576, 30, 16, C('#eab26a'))
        for k in (-14, 0, 14):
            line(x + k - 6, 566, x + k + 4, 576, 4, C('#b97c33'))


def oven():
    rrect(706, 356, 268, 452, 22, C('#8c4a38'))       # brick body
    for row in range(11):
        y = 372 + row * 40
        rect(706, y, 268, 4, C('#74402f'))
        for i in range(4):
            rect(740 + i * 66 + (33 if row % 2 else 0), y - 36, 4, 36, C('#74402f'))
    rect(876, 250, 44, 120, C('#6e6e74'))             # chimney pipe
    rect(866, 238, 64, 20, C('#56565e'))
    ellipse(898, 224, 16, 10, C('#cfd6da'))           # a puff of smoke
    ellipse(922, 204, 22, 13, C('#e2e8ec'))
    ellipse(952, 182, 28, 16, C('#eef2f4'))
    rrect(736, 424, 208, 196, 80, INK)                # mouth
    rrect(750, 438, 180, 168, 68, C('#e8641e'))
    rrect(764, 462, 152, 144, 56, C('#f59a2e'))
    for i, x in enumerate((800, 852, 900)):           # loaves inside
        ellipse(x, 566, 30, 20, C('#a85a1e'))
        ellipse(x, 558, 26, 15, C('#c97a2e'))
    for x, h in ((786, 46), (824, 64), (862, 52), (898, 40)):   # flames
        poly([(x - 13, 606), (x, 606 - h), (x + 13, 606)], C('#ffd23e'))
        poly([(x - 7, 606), (x, 606 - h * 0.62), (x + 7, 606)], C('#fff3b0'))
    rrect(730, 630, 220, 20, 8, C('#56565e'))         # door ledge
    for x in (772, 840, 908):                         # knobs
        circle(x, 692, 17, C('#3c3c42')); circle(x, 692, 10, GOLD)
        line(x, 692, x + 8, 684, 4, INK)
    rrect(742, 728, 196, 56, 10, C('#74402f'))        # wood store
    for i, x in enumerate((776, 828, 880)):
        rrect(x - 24, 740, 48, 34, 14, WOOD)
        circle(x - 24, 757, 15, C('#d9b078')); circle(x - 24, 757, 7, WOOD3)
    # oven mitt on a hook
    line(958, 470, 958, 492, 4, INK)
    rrect(932, 492, 52, 72, 20, RED)
    ellipse(926, 530, 16, 24, RED)
    rrect(932, 492, 52, 16, 8, CREAM)


def counter():
    rect(70, 742, 884, 176, WOOD2)
    for i in range(6):                                # front panels
        rrect(96 + i * 146, 776, 118, 112, 10, WOOD)
        rrect(108 + i * 146, 788, 94, 88, 8, WOOD3)
    rrect(52, 716, 920, 34, 10, C('#c08a4e'))         # top slab
    rrect(52, 716, 920, 12, 6, C('#d8a868'))
    for i, x in enumerate((196, 668, 884)):           # stockings
        col = [RED, GREEN, RED][i]
        rrect(x - 24, 752, 48, 22, 8, CREAM)
        poly([(x - 20, 770), (x + 20, 770), (x + 20, 826),
              (x + 44, 848), (x + 40, 876), (x - 20, 862)], col)
        circle(x + 40, 862, 13, col)


def cake(x, y, scale=1.0):
    ellipse(x, y, 62 * scale, 13 * scale, C('#d9dee2'))
    rect(x - 6 * scale, y, 12 * scale, 26 * scale, C('#b9c0c6'))
    ellipse(x, y + 28 * scale, 34 * scale, 9 * scale, C('#d9dee2'))
    rrect(x - 48 * scale, y - 52 * scale, 96 * scale, 48 * scale, 10, C('#f6d7e0'))
    ellipse(x, y - 52 * scale, 48 * scale, 14 * scale, FLOUR)
    for i in range(7):                                # icing drips
        dx = -40 + i * 13
        ellipse(x + dx * scale, y - 40 * scale, 7 * scale, 12 * scale, FLOUR)
    for dx in (-30, -10, 12, 32):
        circle(x + dx * scale, y - 62 * scale, 8 * scale, RED)
        circle(x + dx * scale - 2, y - 65 * scale, 2.5 * scale, C('#ffb3b3'))


def gingerbread_house(x, y):
    rrect(x - 58, y - 74, 116, 74, 6, C('#9c5a28'))
    poly([(x - 70, y - 70), (x, y - 128), (x + 70, y - 70)], C('#7c451c'))
    poly([(x - 70, y - 70), (x, y - 128), (x + 70, y - 70),
          (x + 58, y - 70), (x, y - 114), (x - 58, y - 70)], FLOUR)
    rrect(x - 17, y - 48, 34, 48, 14, C('#6e3c16'))
    circle(x + 9, y - 24, 4, GOLD)
    for dx in (-38, 38):
        circle(x + dx, y - 44, 13, C('#ffd98a'))
        circle(x + dx, y - 44, 13, C('#ffd98a'))
        line(x + dx - 13, y - 44, x + dx + 13, y - 44, 4, FLOUR)
        line(x + dx, y - 57, x + dx, y - 31, 4, FLOUR)
    for i in range(8):
        circle(x - 52 + i * 15, y - 6, 5, [RED, GREEN, GOLD][i % 3])


def counter_goods():
    cake(196, 700)
    gingerbread_house(838, 716)
    # mince pies on a plate
    ellipse(706, 712, 70, 14, C('#d9dee2'))
    for dx, dy in ((-42, -8), (0, -16), (42, -8), (-20, 2), (22, 2)):
        ellipse(706 + dx, 700 + dy, 24, 13, C('#c98a3e'))
        ellipse(706 + dx, 696 + dy, 18, 9, C('#e0aa58'))
        line(706 + dx - 9, 694 + dy, 706 + dx + 9, 698 + dy, 3.5, C('#a86f2c'))
        line(706 + dx - 9, 698 + dy, 706 + dx + 9, 694 + dy, 3.5, C('#a86f2c'))
    # croissants
    for dx in (-30, 8, 44):
        for k in range(5):
            t = k / 4
            circle(330 + dx + (t - 0.5) * 52, 706 - math.sin(t * math.pi) * 14,
                   8 + math.sin(t * math.pi) * 9, C('#d99a4e'))
    # flour dust + paw prints on the counter
    for x, y, r in ((470, 728, 40), (560, 734, 30), (760, 730, 34)):
        ellipse(x, y, r, 8, FLOUR)
    paw(492, 726, 0.8, C('#e8dcc4')); paw(548, 732, 0.8, C('#e8dcc4'))


def paw(x, y, s, col):
    ellipse(x, y, 11 * s, 9 * s, col)
    for dx, dy in ((-13, -9), (-5, -14), (5, -14), (13, -9)):
        ellipse(x + dx * s, y + dy * s, 5 * s, 6.5 * s, col)


def flour_sacks():
    for x, y, s in ((120, 852, 1.0), (196, 872, 0.8)):
        poly([(x - 52 * s, y + 66 * s), (x - 40 * s, y - 30 * s),
              (x + 40 * s, y - 30 * s), (x + 52 * s, y + 66 * s)], C('#d9c49a'))
        ellipse(x, y - 30 * s, 42 * s, 14 * s, C('#c9b183'))
        ellipse(x, y - 34 * s, 34 * s, 11 * s, FLOUR)
        text("FLOUR", x, y + 6 * s, 2.6 * s, WOOD2) if s == 1.0 else None
    # a mouse accomplice peeking out of the big sack
    circle(120, 806, 17, C('#9aa0a8'))
    circle(106, 792, 10, C('#9aa0a8')); circle(106, 792, 5.5, C('#e8b7c4'))
    circle(134, 792, 10, C('#9aa0a8')); circle(134, 792, 5.5, C('#e8b7c4'))
    circle(113, 804, 3, INK); circle(127, 804, 3, INK)
    circle(120, 812, 3.5, C('#e86a92'))


def cat():
    # tail curling up behind, striped
    curve([(566, 800), (648, 780), (686, 690), (668, 590), (700, 520)], 44, CAT)
    curve([(566, 800), (648, 780), (686, 690), (668, 590), (700, 520)], 44, CAT)
    for x, y in ((656, 742), (684, 648), (672, 566)):
        line(x - 18, y + 8, x + 18, y - 8, 13, CAT2)
    circle(700, 512, 24, CREAM)
    # feet and body
    ellipse(372, 918, 58, 26, CAT); ellipse(512, 918, 58, 26, CAT)
    for x in (372, 512):
        for dx in (-22, 0, 22):
            line(x + dx, 904, x + dx, 922, 5, CAT2)
    ellipse(442, 676, 152, 238, CAT)
    ellipse(442, 700, 104, 196, C('#f9d9ae'))
    for i in range(4):                                # side stripes
        y = 560 + i * 74
        line(306, y, 344, y + 14, 13, CAT2)
        line(578, y, 540, y + 14, 13, CAT2)
    # apron
    poly([(368, 548), (516, 548), (548, 884), (336, 884)], FLOUR)
    poly([(368, 548), (516, 548), (524, 640), (360, 640)], C('#f1e6d2'))
    line(368, 548, 396, 472, 12, FLOUR); line(516, 548, 488, 472, 12, FLOUR)
    rrect(392, 742, 100, 92, 12, C('#f1e6d2'))        # pocket
    rrect(392, 742, 100, 18, 8, RED)
    line(420, 742, 404, 668, 17, C('#d9a45e'))        # rolling pin in pocket
    circle(402, 660, 13, C('#b97c33'))
    line(466, 742, 484, 676, 11, WOOD3)               # wooden spoon
    ellipse(487, 662, 15, 20, WOOD3)
    for x, y in ((380, 820), (510, 856), (430, 880)):  # flour smudges
        ellipse(x, y, 26, 10, C('#ffffff'))
    # left arm raised, balancing a tray of gingerbread men
    curve([(330, 600), (256, 548), (218, 486)], 52, CAT)
    circle(216, 480, 30, CAT)
    ellipse(216, 452, 112, 20, C('#c7ccd2'))
    ellipse(216, 446, 112, 18, C('#e2e6ea'))
    for dx in (-58, 0, 58):
        gx, gy = 216 + dx, 406
        circle(gx, gy - 26, 17, C('#a86428'))
        rrect(gx - 15, gy - 12, 30, 42, 12, C('#a86428'))
        line(gx - 14, gy, gx - 34, gy + 16, 13, C('#a86428'))
        line(gx + 14, gy, gx + 34, gy + 16, 13, C('#a86428'))
        circle(gx - 6, gy - 30, 3, FLOUR); circle(gx + 6, gy - 30, 3, FLOUR)
        circle(gx, gy - 2, 4, RED); circle(gx, gy + 12, 4, GREEN)
    # head
    poly([(332, 300), (356, 168), (428, 252)], CAT)   # ears
    poly([(552, 300), (528, 168), (456, 252)], CAT)
    poly([(350, 282), (364, 202), (408, 252)], C('#e8a0ae'))
    poly([(534, 282), (520, 202), (476, 252)], C('#e8a0ae'))
    ellipse(442, 372, 158, 138, CAT)
    ellipse(442, 428, 92, 66, C('#f9d9ae'))           # muzzle
    for dx in (-44, 0, 44):                           # forehead stripes
        line(442 + dx, 244, 442 + dx, 282, 13, CAT2)
    for sgn in (-1, 1):                               # cheek stripes
        line(442 + sgn * 146, 392, 442 + sgn * 104, 404, 11, CAT2)
        line(442 + sgn * 142, 430, 442 + sgn * 104, 434, 11, CAT2)
    # wide caught-in-the-act eyes, glancing at the viewer
    for dx in (-62, 62):
        ellipse(442 + dx, 360, 34, 42, FLOUR)
        ellipse(442 + dx, 366, 21, 30, C('#3f7d4e'))
        ellipse(442 + dx, 368, 10, 22, INK)
        circle(442 + dx - 8, 348, 7, FLOUR)
        circle(442 + dx + 7, 380, 3.5, FLOUR)
    poly([(442, 414), (424, 402), (460, 402)], C('#d95f7e'))   # nose
    ellipse(442, 446, 15, 18, C('#7c3b2e'))           # little "o" mouth
    ellipse(442, 450, 9, 10, C('#a8543f'))
    for sgn in (-1, 1):                               # whiskers, flour-dusted
        for dy, tilt in ((-8, -14), (4, 0), (16, 14)):
            line(442 + sgn * 66, 420 + dy, 442 + sgn * 168, 420 + dy + tilt,
                 4, FLOUR)
    for x, y, r in ((356, 318, 12), (528, 330, 10), (402, 470, 9),
                    (492, 466, 8), (442, 292, 8)):    # flour on the face
        ellipse(x, y, r, r * 0.55, FLOUR)
    # right arm: paw pressed to the mouth, "shhh"
    curve([(556, 612), (606, 536), (536, 462)], 52, CAT)
    circle(524, 450, 34, CAT)
    for dx in (-18, 0, 18):
        line(524 + dx, 426, 524 + dx, 446, 5, CAT2)
    ellipse(524, 468, 20, 13, C('#f2b8c6'))
    # green scarf with a red bow
    ellipse(442, 508, 104, 34, GREEN)
    ellipse(442, 500, 104, 30, GREEN2)
    poly([(442, 516), (392, 492), (392, 540)], RED)
    poly([(442, 516), (492, 492), (492, 540)], RED)
    circle(442, 516, 15, RED2)
    # Santa hat flopping to one side
    poly([(330, 268), (470, 150), (612, 196), (648, 292),
          (588, 300), (520, 238), (420, 252)], RED)
    poly([(470, 150), (612, 196), (648, 292), (588, 300), (520, 238)], RED2)
    rrect(322, 252, 248, 44, 22, FLOUR)
    circle(646, 300, 34, FLOUR)
    circle(634, 288, 12, C('#ffffff'))


def foreground():
    garland(30, 500, 26, 54)
    garland(524, 994, 26, 54)
    # tiny mouse witness, caught snacking while the baker works in secret
    curve([(58, 962), (30, 944), (34, 914), (58, 900)], 6, C('#c98f92'))
    ellipse(112, 940, 54, 34, C('#8d929e'))
    ellipse(126, 932, 42, 27, C('#a7adb8'))
    circle(160, 912, 30, C('#a7adb8'))
    circle(140, 884, 17, C('#8d929e'))
    circle(140, 884, 9, C('#e8a7b4'))
    poly([(182, 900), (214, 920), (184, 932)], C('#b7bdc7'))
    circle(212, 920, 6, C('#d96b7e'))
    circle(166, 906, 6, INK)
    circle(168, 904, 2, C('#ffffff'))
    line(196, 924, 226, 916, 3, C('#e8e2d4'))
    line(196, 930, 224, 934, 3, C('#e8e2d4'))
    poly([(132, 888), (164, 852), (188, 892)], RED)
    rrect(126, 882, 68, 14, 7, FLOUR)
    circle(166, 850, 11, FLOUR)
    ellipse(150, 954, 24, 12, C('#c98a4b'))
    circle(142, 950, 3, CREAM); circle(158, 950, 3, RED)
    ellipse(92, 972, 30, 8, C('#e8dcc4'))
    # festive bunting strung along both visible ends of the counter front
    for x0, x1 in ((64, 316), (592, 962)):
        pts = [(x0 + (x1 - x0) * i / 24,
                736 + 26 * 4 * (i / 24) * (1 - i / 24)) for i in range(25)]
        curve(pts, 4, C('#f3e2c2'))
        flag_cols = (RED, GREEN, GOLD, C('#e86a92'))
        for i in range(7):
            t = (i + 0.5) / 7
            fx = x0 + (x1 - x0) * t
            fy = 736 + 104 * t * (1 - t)
            poly([(fx - 15, fy), (fx + 15, fy), (fx, fy + 34)],
                 flag_cols[i % len(flag_cols)])
    # warm steam curls rising from the fresh cake and gingerbread house
    for sx, sy in ((176, 612), (208, 606), (838, 604)):
        curve([(sx, sy), (sx - 10, sy - 22), (sx + 10, sy - 42),
               (sx - 4, sy - 62)], 5, C('#f7ead2'))
    # golden sparkles around the baker's hat pom-pom for a caught-in-the-act glint
    for sx, sy, sr in ((688, 262, 13), (716, 318, 9), (664, 348, 8)):
        line(sx - sr, sy, sx + sr, sy, 4, GOLD)
        line(sx, sy - sr, sx, sy + sr, 4, GOLD)
        circle(sx, sy, 4, C('#fff3d6'))
    # flour paw-print trail across the floor toward the oven
    for x, y, s in ((610, 922, 1.0), (676, 896, 0.95), (736, 922, 0.9),
                    (796, 896, 0.85), (852, 920, 0.8)):
        paw(x, y, s, C('#e8dcc4'))
    for x, y, r in ((300, 936, 44), (560, 956, 52), (880, 952, 40)):
        ellipse(x, y, r, 10, C('#e8dcc4'))


def main():
    background()
    window()
    sign_and_clock()
    shelf()
    oven()
    counter()
    counter_goods()
    flour_sacks()
    glow(840, 540, 300, C('#ff9a3c'), 0.35)           # oven light
    glow(442, 430, 420, C('#ffd9a0'), 0.16)           # warm room light
    cat()
    foreground()
    glow(512, 512, 720, C('#000000'), 0.0)            # no-op keeps order clear

    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    try:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    except OSError:
        out = "output/entry.png"
        os.makedirs("output", exist_ok=True)
    raw = bytearray()
    for y in range(H):                                # box downscale
        raw.append(0)
        r0 = (2 * y) * IW * 3
        r1 = (2 * y + 1) * IW * 3
        for x in range(W):
            i0 = r0 + 6 * x; i1 = r1 + 6 * x
            raw += bytes(((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) >> 2,
                          (px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) >> 2,
                          (px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) >> 2))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(out, "wb") as f:
        f.write(png)
    print(out, len(png))


if __name__ == "__main__":
    main()
