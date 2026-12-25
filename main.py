#!/usr/bin/env python3
"""Deterministic procedural family portrait: Grandma and her robot relatives."""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2
SW = SH = W * SS


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def hexc(h):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def mix(c1, c2, t):
    return tuple(clamp(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.buf = bytearray(SW * SH * 3)

    def blend(self, x, y, col, a=1.0):
        if x < 0 or y < 0 or x >= SW or y >= SH or a <= 0:
            return
        i = (y * SW + x) * 3
        b = self.buf
        if a >= 1:
            b[i], b[i + 1], b[i + 2] = col
        else:
            ia = 1 - a
            b[i] = clamp(b[i] * ia + col[0] * a)
            b[i + 1] = clamp(b[i + 1] * ia + col[1] * a)
            b[i + 2] = clamp(b[i + 2] * ia + col[2] * a)

    def box(self, x0, y0, x1, y1, col, a=1.0):
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(SW, int(x1)), min(SH, int(y1))
        if x1 <= x0 or y1 <= y0:
            return
        if a >= 1:
            row = bytes(col) * (x1 - x0)
            for y in range(y0, y1):
                i = (y * SW + x0) * 3
                self.buf[i:i + len(row)] = row
        else:
            for y in range(y0, y1):
                for x in range(x0, x1):
                    self.blend(x, y, col, a)

    def background(self, top, bottom, glow_col, gx, gy, gr):
        for y in range(SH):
            t = y / SH
            base = mix(top, bottom, t)
            for x in range(SW):
                d = math.hypot((x - gx) / gr, (y - gy) / gr)
                g = max(0.0, 1.0 - d)
                g = g * g * 0.55
                i = (y * SW + x) * 3
                c = mix(base, glow_col, g)
                self.buf[i], self.buf[i + 1], self.buf[i + 2] = c

    def ellipse(self, cx, cy, rx, ry, col, a=1.0, angle=0.0, outline=None, ow=0):
        ca, sa = math.cos(angle), math.sin(angle)
        rad = max(rx, ry) + ow + 2
        x0, x1 = max(0, int(cx - rad)), min(SW, int(cx + rad) + 1)
        y0, y1 = max(0, int(cy - rad)), min(SH, int(cy + rad) + 1)
        irx, iry = max(1e-6, rx - ow), max(1e-6, ry - ow)
        for y in range(y0, y1):
            dy = y - cy
            for x in range(x0, x1):
                dx = x - cx
                u = (dx * ca + dy * sa) / rx
                v = (-dx * sa + dy * ca) / ry
                d2 = u * u + v * v
                if d2 <= 1:
                    if outline is not None and ow > 0:
                        u2 = (dx * ca + dy * sa) / irx
                        v2 = (-dx * sa + dy * ca) / iry
                        if u2 * u2 + v2 * v2 < 1:
                            continue
                        self.blend(x, y, outline, a)
                    else:
                        self.blend(x, y, col, a)

    def rrect(self, x, y, w, h, r, col, a=1.0, outline=None, ow=0):
        r = min(r, w / 2, h / 2)
        x0, y0 = max(0, int(x - ow - 1)), max(0, int(y - ow - 1))
        x1, y1 = min(SW, int(x + w + ow + 2)), min(SH, int(y + h + ow + 2))
        for py in range(y0, y1):
            for px in range(x0, x1):
                qx = max(x + r - px, 0, px - (x + w - r))
                qy = max(y + r - py, 0, py - (y + h - r))
                d = math.hypot(qx, qy)
                if d <= r:
                    if outline is not None and ow > 0 and d > r - ow:
                        self.blend(px, py, outline, a)
                    else:
                        self.blend(px, py, col, a)

    def capsule(self, x1, y1, x2, y2, r, col, a=1.0, outline=None, ow=0):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        pad = r + ow + 2
        x0, x1b = max(0, int(min(x1, x2) - pad)), min(SW, int(max(x1, x2) + pad) + 1)
        y0, y1b = max(0, int(min(y1, y2) - pad)), min(SH, int(max(y1, y2) + pad) + 1)
        for py in range(y0, y1b):
            for px in range(x0, x1b):
                t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
                d = math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
                if d <= r:
                    if outline is not None and ow > 0 and d > r - ow:
                        self.blend(px, py, outline, a)
                    else:
                        self.blend(px, py, col, a)

    def poly(self, pts, col, a=1.0, outline=None, ow=0):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1 = max(0, int(min(xs) - ow - 2)), min(SW, int(max(xs) + ow + 2) + 1)
        y0, y1 = max(0, int(min(ys) - ow - 2)), min(SH, int(max(ys) + ow + 2) + 1)
        n = len(pts)
        for py in range(y0, y1):
            for px in range(x0, x1):
                inside = False
                for i in range(n):
                    ax, ay = pts[i]
                    bx, by = pts[(i + 1) % n]
                    if (ay > py) != (by > py):
                        if px < ax + (py - ay) * (bx - ax) / (by - ay):
                            inside = not inside
                if inside:
                    edge = False
                    if outline is not None and ow > 0:
                        for i in range(n):
                            ax, ay = pts[i]
                            bx, by = pts[(i + 1) % n]
                            dx, dy = bx - ax, by - ay
                            L2 = dx * dx + dy * dy
                            t = 0 if L2 == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L2))
                            if math.hypot(px - ax - t * dx, py - ay - t * dy) <= ow:
                                edge = True
                                break
                    self.blend(px, py, outline if edge else col, a)

    def arc(self, cx, cy, r, a0, a1, w, col):
        steps = max(12, int(abs(a1 - a0) * r / 2))
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            self.ellipse(cx + math.cos(t) * r, cy + math.sin(t) * r, w / 2, w / 2, col)

    def downsample_png(self, path):
        raw = bytearray()
        for y in range(H):
            raw.append(0)
            y0 = y * SS
            for x in range(W):
                x0 = x * SS
                r = g = b = 0
                for dy in range(SS):
                    for dx in range(SS):
                        i = ((y0 + dy) * SW + x0 + dx) * 3
                        r += self.buf[i]
                        g += self.buf[i + 1]
                        b += self.buf[i + 2]
                raw.extend((r // 4, g // 4, b // 4))

        def chunk(tag, data):
            return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

        png = b'\x89PNG\r\n\x1a\n'
        png += chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
        png += chunk(b'IDAT', zlib.compress(bytes(raw), 9))
        png += chunk(b'IEND', b'')
        with open(path, 'wb') as f:
            f.write(png)


# Palette
CREAM = hexc('#f8ead5')
WARM = hexc('#e8c8a0')
GLOW = hexc('#fff6d8')
SOFA = hexc('#c98e6a')
SOFA_D = hexc('#a86b4c')
SKIN = hexc('#f4c4a2')
SKIN_D = hexc('#e0a381')
BLUSH = hexc('#e98c84')
HAIR = hexc('#f0eeec')
HAIR_D = hexc('#cfcdd0')
CARDIGAN = hexc('#c76883')
CARDIGAN_D = hexc('#a54c68')
LACE = hexc('#fff4e6')
EYE = hexc('#4b3b35')
STEEL = hexc('#b9c6d2')
STEEL_D = hexc('#708294')
STEEL_L = hexc('#e2eaf0')
BRASS = hexc('#d7a379')
BRASS_D = hexc('#9c6d4d')
MINT = hexc('#93d3cc')
MINT_D = hexc('#5b9b96')
BLUE = hexc('#7f9cb8')
BLUE_D = hexc('#4d6884')
CYAN = hexc('#68e8ff')
AMBER = hexc('#ffd15c')
CORAL = hexc('#ff8a70')
DARK = hexc('#39434e')


def S(v):
    return v * SS


def robot_head(c, cx, cy, rw, rh, body, dark, light, eye, kind='square'):
    """Draw a clearly mechanical head with panel seams, bolts, ears and LED eyes."""
    # Neck and collar bolts
    c.rrect(S(cx - rw * 0.22), S(cy + rh * 0.82), S(rw * 0.44), S(rh * 0.42), S(6), dark)
    c.ellipse(S(cx - rw * 0.34), S(cy + rh * 0.96), S(6), S(6), light)
    c.ellipse(S(cx + rw * 0.34), S(cy + rh * 0.96), S(6), S(6), light)
    # Side ear pods
    c.ellipse(S(cx - rw - 6), S(cy), S(15), S(22), dark, outline=light, ow=S(3))
    c.ellipse(S(cx + rw + 6), S(cy), S(15), S(22), dark, outline=light, ow=S(3))
    # Head shell
    if kind == 'round':
        c.ellipse(S(cx), S(cy), S(rw), S(rh), body, outline=dark, ow=S(4))
        c.ellipse(S(cx - rw * 0.32), S(cy - rh * 0.45), S(rw * 0.28), S(rh * 0.16), light, 0.55)
    else:
        c.rrect(S(cx - rw), S(cy - rh), S(rw * 2), S(rh * 2), S(rw * 0.28), body, outline=dark, ow=S(4))
        c.rrect(S(cx - rw * 0.8), S(cy - rh * 0.78), S(rw * 1.6), S(rh * 0.32), S(6), light, 0.45)
    # Face plate seam
    c.rrect(S(cx - rw * 0.78), S(cy - rh * 0.42), S(rw * 1.56), S(rh * 1.02), S(rw * 0.16), dark)
    c.rrect(S(cx - rw * 0.72), S(cy - rh * 0.36), S(rw * 1.44), S(rh * 0.9), S(rw * 0.13), light)
    # Bolts on corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            c.ellipse(S(cx + sx * rw * 0.85), S(cy + sy * rh * 0.78), S(4.5), S(4.5), dark)
            c.ellipse(S(cx + sx * rw * 0.85), S(cy + sy * rh * 0.78), S(2), S(2), light)
    # Antenna
    c.capsule(S(cx), S(cy - rh), S(cx + rw * 0.18), S(cy - rh - 34), S(4), dark)
    c.ellipse(S(cx + rw * 0.18), S(cy - rh - 38), S(9), S(9), eye, outline=dark, ow=S(2))
    c.ellipse(S(cx + rw * 0.16), S(cy - rh - 41), S(3), S(3), hexc('#ffffff'))
    # LED eyes
    er = rw * 0.19
    ex = rw * 0.36
    for sx in (-1, 1):
        c.ellipse(S(cx + sx * ex), S(cy - rh * 0.06), S(er * 1.32), S(er * 1.32), dark)
        c.ellipse(S(cx + sx * ex), S(cy - rh * 0.06), S(er), S(er), eye)
        c.ellipse(S(cx + sx * ex - er * 0.3), S(cy - rh * 0.06 - er * 0.35), S(er * 0.32), S(er * 0.32), hexc('#ffffff'), 0.92)
    # Welded happy mouth grille
    c.rrect(S(cx - rw * 0.34), S(cy + rh * 0.36), S(rw * 0.68), S(rh * 0.15), S(5), dark)
    for k in range(-2, 3):
        c.capsule(S(cx + k * rw * 0.12), S(cy + rh * 0.39), S(cx + k * rw * 0.12), S(cy + rh * 0.48), S(2), light)


def robot_body(c, cx, cy, w, h, body, dark, light, tie=None):
    c.rrect(S(cx - w), S(cy - h * 0.2), S(w * 2), S(h), S(w * 0.28), body, outline=dark, ow=S(4))
    c.rrect(S(cx - w * 0.35), S(cy - h * 0.2), S(w * 0.7), S(h * 0.92), S(10), light, 0.85, outline=dark, ow=S(2))
    # Chest bolts and status lamps
    for sx in (-1, 1):
        c.ellipse(S(cx + sx * w * 0.68), S(cy + h * 0.14), S(6), S(6), dark)
        c.ellipse(S(cx + sx * w * 0.68), S(cy + h * 0.14), S(2.5), S(2.5), light)
    c.ellipse(S(cx), S(cy + h * 0.22), S(7), S(7), CORAL)
    if tie:
        c.poly([(S(cx - 11), S(cy - h * 0.16)), (S(cx + 11), S(cy - h * 0.16)),
                (S(cx + 7), S(cy + h * 0.1)), (S(cx), S(cy + h * 0.2)),
                (S(cx - 7), S(cy + h * 0.1))], tie)


def robot_arm(c, x1, y1, x2, y2, x3, y3, r, body, dark, light):
    c.capsule(S(x1), S(y1), S(x2), S(y2), S(r), body, outline=dark, ow=S(3))
    c.capsule(S(x2), S(y2), S(x3), S(y3), S(r * 0.88), body, outline=dark, ow=S(3))
    c.ellipse(S(x2), S(y2), S(r * 0.92), S(r * 0.92), dark, outline=light, ow=S(2))
    c.ellipse(S(x3), S(y3), S(r * 0.8), S(r * 0.8), light, outline=dark, ow=S(2))
    for k in (-1, 0, 1):
        c.capsule(S(x3 + k * 6), S(y3 + 3), S(x3 + k * 8), S(y3 + 16), S(3), dark)


def draw_grandma(c):
    """The single human in the frame: beaming, hugged, center stage."""
    cx = 512
    # Chair back
    c.rrect(S(340), S(470), S(344), S(400), S(80), SOFA_D)
    c.rrect(S(356), S(484), S(312), S(370), S(70), SOFA)
    # Silver bun high behind the head
    c.ellipse(S(cx + 6), S(288), S(56), S(50), HAIR_D)
    c.ellipse(S(cx - 12), S(276), S(28), S(22), HAIR)
    c.capsule(S(cx - 38), S(306), S(cx + 42), S(306), S(6), hexc('#d5a06b'))
    # Body: fitted rose cardigan with rounded shoulders
    c.ellipse(S(cx), S(785), S(168), S(158), CARDIGAN, outline=CARDIGAN_D, ow=S(4))
    c.rrect(S(cx - 150), S(660), S(300), S(160), S(36), CARDIGAN)
    # Cream lace collar as a soft V under the chin
    c.poly([(S(cx - 86), S(596)), (S(cx + 86), S(596)), (S(cx), S(706))], LACE)
    c.rrect(S(cx - 13), S(640), S(26), S(274), S(6), CARDIGAN_D)
    for yy in range(675, 895, 38):
        c.ellipse(S(cx), S(yy), S(4), S(4), LACE)
    # Her own warm arms: left hand around the little bot, right hand waving clear of the cake
    c.capsule(S(cx - 128), S(692), S(cx - 196), S(760), S(24), CARDIGAN, outline=CARDIGAN_D, ow=S(3))
    c.ellipse(S(cx - 204), S(770), S(22), S(18), SKIN, outline=SKIN_D, ow=S(2))
    c.capsule(S(cx + 120), S(678), S(cx + 88), S(596), S(22), CARDIGAN, outline=CARDIGAN_D, ow=S(3))
    c.ellipse(S(cx + 84), S(580), S(21), S(19), SKIN, outline=SKIN_D, ow=S(2))
    for k in (-1, 0, 1):
        c.capsule(S(cx + 80 + k * 9), S(568), S(cx + 82 + k * 10), S(544), S(5), SKIN)
    # Hair framing the head (not a helmet)
    c.ellipse(S(cx), S(408), S(114), S(124), HAIR_D)
    c.ellipse(S(cx), S(390), S(116), S(108), HAIR)
    for hx, hy, hr in [(cx - 96, 372, 30), (cx - 88, 418, 26), (cx + 96, 372, 30), (cx + 88, 418, 26)]:
        c.ellipse(S(hx), S(hy), S(hr), S(hr * 0.8), HAIR)
    # Face, larger and warmer
    c.ellipse(S(cx), S(434), S(100), S(116), SKIN, outline=SKIN_D, ow=S(3))
    c.ellipse(S(cx - 92), S(448), S(13), S(19), SKIN_D)
    c.ellipse(S(cx + 92), S(448), S(13), S(19), SKIN_D)
    # Swept silver bangs
    c.ellipse(S(cx - 52), S(344), S(48), S(26), HAIR)
    c.ellipse(S(cx + 12), S(336), S(56), S(28), HAIR)
    c.ellipse(S(cx + 68), S(352), S(36), S(22), HAIR)
    c.arc(S(cx - 52), S(338), 22, math.pi * 1.15, math.pi * 1.9, S(3), HAIR_D)
    # Warm cheeks
    c.ellipse(S(cx - 60), S(466), S(26), S(17), BLUSH, 0.48)
    c.ellipse(S(cx + 60), S(466), S(26), S(17), BLUSH, 0.48)
    # Laughing crescent eyes
    c.arc(S(cx - 40), S(428), 18, math.pi * 1.12, math.pi * 1.88, S(6), EYE)
    c.arc(S(cx + 40), S(428), 18, math.pi * 1.12, math.pi * 1.88, S(6), EYE)
    # Crow's feet and smile lines
    for sx in (-1, 1):
        c.capsule(S(cx + sx * 66), S(422), S(cx + sx * 82), S(416), S(2), SKIN_D, 0.7)
        c.capsule(S(cx + sx * 66), S(432), S(cx + sx * 83), S(434), S(2), SKIN_D, 0.7)
        c.capsule(S(cx + sx * 36), S(488), S(cx + sx * 48), S(478), S(2), SKIN_D, 0.65)
    c.ellipse(S(cx), S(458), S(10), S(7), SKIN_D, 0.65)
    # Big beaming open smile
    c.ellipse(S(cx), S(498), S(37), S(23), hexc('#b8545c'), outline=hexc('#9c414b'), ow=S(2))
    c.rrect(S(cx - 29), S(480), S(58), S(11), S(5), hexc('#fffdf7'))
    c.ellipse(S(cx), S(516), S(17), S(7), hexc('#eb8a90'))
    # Round glasses, left lens slightly tilted from the tiny bot's tug
    c.ellipse(S(cx - 40), S(428), S(33), S(29), hexc('#6b5548'), outline=hexc('#4c3b32'), ow=S(4))
    c.ellipse(S(cx - 40), S(428), S(28), S(24), hexc('#fffbe8'), 0.16)
    c.ellipse(S(cx + 42), S(426), S(33), S(29), hexc('#6b5548'), outline=hexc('#4c3b32'), ow=S(4))
    c.ellipse(S(cx + 42), S(426), S(28), S(24), hexc('#fffbe8'), 0.16)
    c.capsule(S(cx - 7), S(427), S(cx + 9), S(426), S(4), hexc('#5c473c'))
    # Little heart pin on cardigan
    hx, hy = cx + 68, 676
    c.ellipse(S(hx - 8), S(hy - 6), S(9), S(9), CORAL)
    c.ellipse(S(hx + 8), S(hy - 6), S(9), S(9), CORAL)
    c.poly([(S(hx - 16), S(hy - 2)), (S(hx + 16), S(hy - 2)), (S(hx), S(hy + 18))], CORAL)


def draw_family(c):
    # Back row: Dad bot (left) and Mom bot (right)
    # Dad
    robot_body(c, 245, 540, 108, 210, STEEL, STEEL_D, STEEL_L, tie=hexc('#b45d68'))
    robot_arm(c, 325, 560, 382, 610, 428, 640, 17, STEEL, STEEL_D, STEEL_L)
    robot_arm(c, 155, 560, 118, 650, 150, 720, 17, STEEL, STEEL_D, STEEL_L)
    robot_head(c, 245, 415, 82, 90, STEEL, STEEL_D, STEEL_L, CYAN, 'square')
    # Mom
    robot_body(c, 778, 540, 106, 210, BRASS, BRASS_D, hexc('#f0d2b4'))
    robot_arm(c, 700, 560, 640, 610, 594, 642, 16, BRASS, BRASS_D, hexc('#f0d2b4'))
    robot_arm(c, 862, 560, 906, 660, 874, 726, 16, BRASS, BRASS_D, hexc('#f0d2b4'))
    robot_head(c, 778, 420, 78, 84, BRASS, BRASS_D, hexc('#f0d2b4'), AMBER, 'round')

    # Grandma in front of back-row shoulders
    draw_grandma(c)

    # Front-left: tiny grandson bot on a footstool, reaching for Grandma's glasses
    c.rrect(S(214), S(884), S(128), S(24), S(6), hexc('#b98e67'), outline=hexc('#8d6849'), ow=S(3))
    c.rrect(S(224), S(908), S(14), S(56), S(4), hexc('#8d6849'))
    c.rrect(S(318), S(908), S(14), S(56), S(4), hexc('#8d6849'))
    robot_body(c, 278, 798, 64, 126, MINT, MINT_D, hexc('#d2f1ec'))
    robot_arm(c, 326, 766, 376, 620, 444, 466, 10, MINT, MINT_D, hexc('#d2f1ec'))
    robot_arm(c, 228, 772, 198, 826, 216, 874, 10, MINT, MINT_D, hexc('#d2f1ec'))
    robot_head(c, 278, 712, 58, 60, MINT, MINT_D, hexc('#d2f1ec'), AMBER, 'round')
    # Tiny metal fingers tugging the left glasses rim
    for k in range(3):
        c.capsule(S(442 + k * 5), S(460), S(452 + k * 5), S(443), S(3), MINT_D)

    # Front-right: uncle bot holding a cake that has tipped sideways
    robot_body(c, 826, 792, 74, 140, BLUE, BLUE_D, hexc('#c2d5e6'))
    robot_arm(c, 768, 760, 728, 742, 700, 712, 12, BLUE, BLUE_D, hexc('#c2d5e6'))
    robot_arm(c, 884, 762, 920, 726, 900, 684, 12, BLUE, BLUE_D, hexc('#c2d5e6'))
    robot_head(c, 826, 702, 66, 68, BLUE, BLUE_D, hexc('#c2d5e6'), CORAL, 'square')
    # Plate on his palm
    c.ellipse(S(690), S(716), S(58), S(12), STEEL_L, outline=STEEL_D, ow=S(3))
    # Tilted round layer cake sliding off the plate toward his head
    c.poly([(S(634), S(706)), (S(734), S(676)), (S(726), S(626)), (S(644), S(654))], hexc('#e7b281'), outline=hexc('#c48d5d'), ow=S(2))
    c.poly([(S(640), S(654)), (S(730), S(626)), (S(724), S(608)), (S(646), S(636))], hexc('#fff8ec'))
    c.ellipse(S(668), S(642), S(9), S(8), hexc('#e35d6a'))
    c.ellipse(S(704), S(630), S(9), S(8), hexc('#e35d6a'))
    # Two candles, one already tipping over
    c.capsule(S(674), S(636), S(668), S(592), S(4), hexc('#f2c56b'))
    c.ellipse(S(668), S(584), S(5), S(8), AMBER)
    c.capsule(S(710), S(620), S(742), S(598), S(4), hexc('#8ecfc5'))
    c.ellipse(S(747), S(594), S(5), S(8), AMBER)
    # Frosting sliding off toward his face
    c.capsule(S(720), S(630), S(774), S(620), S(10), hexc('#fff8ec'))
    c.ellipse(S(782), S(618), S(12), S(10), hexc('#fff8ec'))
    c.ellipse(S(790), S(612), S(6), S(6), hexc('#e35d6a'))
    # A big dollop of cream and a strawberry right on uncle's metal forehead
    c.ellipse(S(838), S(652), S(22), S(13), hexc('#fff8ec'))
    c.ellipse(S(852), S(642), S(9), S(8), hexc('#e35d6a'))
    # Dad's awkward stiff robot peace sign near his cheek
    c.capsule(S(158), S(598), S(135), S(555), S(8), STEEL_L, outline=STEEL_D, ow=S(2))
    c.capsule(S(178), S(598), S(182), S(548), S(8), STEEL_L, outline=STEEL_D, ow=S(2))
    c.ellipse(S(168), S(608), S(18), S(16), STEEL, outline=STEEL_D, ow=S(2))


def draw_room(c):
    c.background(CREAM, WARM, GLOW, S(512), S(360), S(560))
    # Soft wall paneling
    c.box(0, S(790), SW, SH, hexc('#d9b48a'))
    c.box(0, S(786), SW, S(796), hexc('#b98e67'))
    # Warm halo behind Grandma
    c.ellipse(S(512), S(470), S(300), S(300), GLOW, 0.26)
    # Simple framed abstract art, no letters
    for fx, fy, fc in [(95, 160, hexc('#d2e3df')), (820, 155, hexc('#f1d7c3'))]:
        c.rrect(S(fx), S(fy), S(118), S(136), S(8), hexc('#b78b63'), outline=hexc('#8d6849'), ow=S(4))
        c.rrect(S(fx + 12), S(fy + 12), S(94), S(112), S(4), fc)
        c.ellipse(S(fx + 60), S(fy + 70), S(28), S(28), hexc('#e9a68e'), 0.75)
        c.ellipse(S(fx + 76), S(fy + 88), S(20), S(20), hexc('#9cc4b8'), 0.7)
    # Ceiling lamp glow
    c.capsule(S(512), S(0), S(512), S(78), S(4), hexc('#9a785b'))
    c.ellipse(S(512), S(92), S(44), S(22), hexc('#f5d79b'))
    c.ellipse(S(512), S(102), S(16), S(10), GLOW, 0.95)
    # Soft sofa behind the group
    c.rrect(S(130), S(515), S(764), S(330), S(48), SOFA_D)
    c.rrect(S(146), S(530), S(732), S(290), S(40), SOFA)
    # Vase with flowers at far right (warmth, no text)
    c.ellipse(S(960), S(780), S(26), S(46), hexc('#9ab8b2'), outline=hexc('#6e9089'), ow=S(3))
    for ax, ay, col in [(945, 690, CORAL), (975, 680, AMBER), (960, 665, hexc('#f6c5cf'))]:
        c.capsule(S(960), S(745), S(ax), S(ay), S(3), hexc('#6d8c66'))
        c.ellipse(S(ax), S(ay), S(12), S(12), col)
    # Soft vignette
    for y in range(SH):
        for x in range(SW):
            d = math.hypot((x - S(512)) / S(620), (y - S(510)) / S(620))
            if d > 0.75:
                c.blend(x, y, hexc('#7b5a42'), min(0.28, (d - 0.75) * 0.55))


def main():
    c = Canvas()
    draw_room(c)
    draw_family(c)
    dest = '/output/entry.png'
    try:
        os.makedirs('/output', exist_ok=True)
        c.downsample_png(dest)
    except OSError:
        dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'entry.png')
        c.downsample_png(dest)


if __name__ == '__main__':
    main()
