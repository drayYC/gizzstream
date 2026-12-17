"""Draws the built-in art pack into ./art/ (design reference, 2026-12-16, revision B).

Every picture here is an original drawing of a generic subject: an alligator, a goat, roses, lightning, a turtle,
ring donuts, a banjo, a dagger, a star, a firecracker. None is a band's logo, mascot or album art, and none is
traced from one. This pack ships in the repo and is what a box shows until its owner adds their own images.

    python make_art.py          # needs cairocffi (only here, on the Mac; the box never draws these)

Each motif is drawn once in color (a sprite) and, where useful, once as a white shape (a stencil).
Coordinates are in a 100-unit square; flat fills, one bold black line, in the manner of tattoo flash.
"""
import json
import math
import os

import cairocffi as cairo
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art")
PX = 160  # pixels per 100 units in the saved files
INK = (0.04, 0.03, 0.06)
LINE = 4.6

GD, KG, PH, BS, WP = ("GratefulDead", "KingGizzardAndTheLizardWizard", "Phish", "BillyStrings", "WidespreadPanic")


def rgb(r, g, b):
    return (r / 255, g / 255, b / 255)


class Pen:
    """A cairo context in 100-unit space. In stencil mode every fill is white and every line is a cut."""

    def __init__(self, w=100, h=100, stencil=False):
        self.w, self.h, self.stencil = w, h, stencil
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(w * PX / 100), int(h * PX / 100))
        self.c = cairo.Context(self.surface)
        self.c.scale(PX / 100, PX / 100)
        self.c.set_line_join(cairo.LINE_JOIN_ROUND)
        self.c.set_line_cap(cairo.LINE_CAP_ROUND)

    def paint(self, fill=None, line=LINE, ink=INK):
        """Fill and outline the current path."""
        c = self.c
        if fill is not None:
            c.set_source_rgb(*((1, 1, 1) if self.stencil else fill))
            c.fill_preserve()
        if line:
            c.set_line_width(line)
            if self.stencil:
                c.set_operator(cairo.OPERATOR_CLEAR)
                c.stroke()
                c.set_operator(cairo.OPERATOR_OVER)
            else:
                c.set_source_rgb(*ink)
                c.stroke()
        else:
            c.new_path()

    def poly(self, pts, close=True):
        self.c.move_to(*pts[0])
        for p in pts[1:]:
            self.c.line_to(*p)
        if close:
            self.c.close_path()

    def circle(self, x, y, r):
        self.c.new_sub_path()
        self.c.arc(x, y, r, 0, math.tau)

    def save(self, band, name):
        folder = os.path.join(ROOT, band)
        os.makedirs(folder, exist_ok=True)
        self.surface.write_to_png(os.path.join(folder, name))


def strip(pens, band, name):
    """Several pens side by side as one PNG (a sprite's frames)."""
    w = sum(p.surface.get_width() for p in pens)
    h = pens[0].surface.get_height()
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(out)
    x = 0
    for p in pens:
        c.set_source_surface(p.surface, x, 0)
        c.paint()
        x += p.surface.get_width()
    folder = os.path.join(ROOT, band)
    os.makedirs(folder, exist_ok=True)
    out.write_to_png(os.path.join(folder, name))


# ---------------------------------------------------------------- motifs
def rose(p, red=rgb(226, 40, 52), deep=rgb(150, 18, 40), leaf=rgb(40, 140, 86)):
    c = p.c
    cx, cy = 50, 44
    for side in (-1, 1):  # leaves
        c.move_to(cx + side * 16, cy + 26)
        c.curve_to(cx + side * 30, cy + 22, cx + side * 46, cy + 34, cx + side * 46, cy + 50)
        c.curve_to(cx + side * 30, cy + 52, cx + side * 18, cy + 44, cx + side * 16, cy + 26)
        p.paint(leaf)
        c.move_to(cx + side * 20, cy + 30)
        c.line_to(cx + side * 40, cy + 46)
        p.paint(None, LINE * 0.6)
    for k in range(5):  # outer petals
        a = -math.pi / 2 + k * math.tau / 5 + 0.3
        p.circle(cx + 23 * math.cos(a), cy + 23 * math.sin(a), 19)
        p.paint(red)
    for k in range(3):  # inner petals
        a = math.pi / 2 + k * math.tau / 3
        p.circle(cx + 10 * math.cos(a), cy + 10 * math.sin(a), 15)
        p.paint(deep if k else red)
    p.circle(cx, cy, 11)
    p.paint(deep)
    pts = [(cx + (1.5 + 1.25 * i) * math.cos(i * 0.62), cy + (1.5 + 1.25 * i) * math.sin(i * 0.62)) for i in range(8)]
    p.poly(pts, close=False)  # the bud
    p.paint(None, LINE * 0.7)


def bolt(p, fill=rgb(255, 214, 40)):
    p.poly([(62, 3), (20, 54), (44, 54), (30, 97), (80, 40), (54, 40), (74, 3)])
    p.paint(fill)


def turtle(p, frame=0, shell=rgb(38, 150, 96), skin=rgb(150, 205, 110), plate=rgb(250, 214, 80)):
    c = p.c
    swing = (-1, 1)[frame] * 10
    for sx, sy, sw in ((-1, -1, swing), (1, -1, -swing), (-1, 1, -swing), (1, 1, swing)):  # flippers
        c.save()
        c.translate(50 + sx * 22, 50 + sy * 22)
        c.rotate(math.radians(sx * sy * 45 + sw))
        c.scale(1, 0.5)
        p.circle(sx * 10, 0, 13)
        c.restore()
        p.paint(skin)
    p.poly([(46, 80), (50, 95), (54, 80)])  # tail
    p.paint(skin)
    p.circle(50, 14, 10)  # head
    p.paint(skin)
    c.save()
    c.translate(50, 52)
    c.scale(1, 1.15)
    p.circle(0, 0, 28)
    c.restore()
    p.paint(shell)
    p.poly([(50 + 12 * math.cos(a), 52 + 13 * math.sin(a)) for a in (math.radians(30 + 60 * k) for k in range(6))])
    p.paint(plate, LINE * 0.7)
    for k in range(6):
        a = math.radians(30 + 60 * k)
        c.move_to(50 + 12 * math.cos(a), 52 + 13 * math.sin(a))
        c.line_to(50 + 27 * math.cos(a), 52 + 31 * math.sin(a))
        p.paint(None, LINE * 0.6)
    if not p.stencil:
        for sx in (-1, 1):
            p.circle(50 + sx * 4, 11, 1.6)
            p.paint(INK, 0)


def gator(p, phase=0.0, body=rgb(120, 200, 40), dark=rgb(40, 110, 40), eye=rgb(255, 214, 40)):
    """An alligator seen from above, swimming to the right in an S. The pen is 160 x 70 units."""
    c = p.c
    s = np.linspace(0, 1, 60)
    x = 150 - 140 * s
    y = 35 + 13 * np.sin(math.tau * 1.1 * s + phase) * (0.10 + 0.9 * s)
    half = np.interp(s, [0, 0.02, 0.10, 0.15, 0.21, 0.38, 0.55, 0.72, 1.0], [5.5, 8.0, 8.6, 10.8, 8.8, 14.0, 11.5, 6.5, 0.8])
    dx, dy = np.gradient(x), np.gradient(y)
    n = np.hypot(dx, dy)
    nx, ny = -dy / n, dx / n

    def at(q):
        i = int(q * 59)
        return x[i], y[i], nx[i], ny[i], half[i]

    for q, back in ((0.27, 0.9), (0.53, 1.2)):  # legs, behind the body
        px, py, ux, uy, hw = at(q)
        for side in (-1, 1):
            tip = (px + side * ux * (hw + 8) - back * 6, py + side * uy * (hw + 8))
            c.move_to(px + side * ux * (hw - 2), py + side * uy * (hw - 2))
            c.line_to(*tip)
            c.set_line_width(13.5)
            c.set_source_rgb(*((1, 1, 1) if p.stencil else INK))
            c.stroke()
            if not p.stencil:
                c.move_to(px + side * ux * (hw - 2), py + side * uy * (hw - 2))
                c.line_to(*tip)
                c.set_line_width(8.5)
                c.set_source_rgb(*body)
                c.stroke()
    left = list(zip(x + nx * half, y + ny * half))
    right = list(zip(x - nx * half, y - ny * half))
    p.poly(left + right[::-1])
    p.paint(body)
    if p.stencil:
        for q in np.linspace(0.24, 0.9, 12):  # the ridge down the back, as cuts
            px, py, _, _, hw = at(q)
            p.circle(px, py, max(0.8, hw * 0.26))
            c.set_operator(cairo.OPERATOR_CLEAR)
            c.fill()
            c.set_operator(cairo.OPERATOR_OVER)
        return
    for row in (-0.42, 0.0, 0.42):  # three rows of scutes
        for q in np.linspace(0.23, 0.9, 13):
            px, py, ux, uy, hw = at(q)
            p.circle(px + ux * hw * row, py + uy * hw * row, max(0.7, hw * 0.17))
            p.paint(dark, 0)
    px, py, ux, uy, hw = at(0.15)
    for side in (-1, 1):
        p.circle(px + side * ux * 7.4, py + side * uy * 7.4, 3.3)
        p.paint(eye, LINE * 0.45)
    px, py, ux, uy, hw = at(0.015)
    for side in (-1, 1):
        p.circle(px + side * ux * 3.2, py + side * uy * 3.2, 1.1)
        p.paint(INK, 0)


def nonagon_eye(p):
    c = 50
    for outer, inner in ((49, 41), (34, 27)):
        p.poly([(c + outer * math.cos(-math.pi / 2 + math.tau * i / 9), c + outer * math.sin(-math.pi / 2 + math.tau * i / 9))
                for i in range(9)])
        p.paint((1, 1, 1), 0)
        p.poly([(c + inner * math.cos(-math.pi / 2 + math.tau * i / 9), c + inner * math.sin(-math.pi / 2 + math.tau * i / 9))
                for i in range(9)])
        p.c.set_operator(cairo.OPERATOR_CLEAR)
        p.c.fill()
        p.c.set_operator(cairo.OPERATOR_OVER)
    p.c.move_to(32, 50)  # a reptile's eye: an almond with a slit
    p.c.curve_to(42, 36, 58, 36, 68, 50)
    p.c.curve_to(58, 64, 42, 64, 32, 50)
    p.paint((1, 1, 1), 0)
    p.c.move_to(50, 39)
    p.c.curve_to(54, 46, 54, 54, 50, 61)
    p.c.curve_to(46, 54, 46, 46, 50, 39)
    p.c.set_operator(cairo.OPERATOR_CLEAR)
    p.c.fill()
    p.c.set_operator(cairo.OPERATOR_OVER)


def donut(p, ring=rgb(240, 52, 48), shade=rgb(170, 20, 40), shine=rgb(255, 236, 214)):
    c = p.c
    p.circle(50, 50, 44)
    p.paint(ring)
    if not p.stencil:
        c.arc(50, 50, 31, math.radians(20), math.radians(150))
        c.set_line_width(7)
        c.set_source_rgb(*shade)
        c.stroke()
        c.arc(50, 50, 33, math.radians(205), math.radians(275))
        c.set_line_width(5)
        c.set_source_rgb(*shine)
        c.stroke()
    p.circle(50, 50, 17)
    if p.stencil:
        c.set_operator(cairo.OPERATOR_CLEAR)
        c.fill()
        c.set_operator(cairo.OPERATOR_OVER)
    else:
        c.set_operator(cairo.OPERATOR_CLEAR)
        c.fill_preserve()
        c.set_operator(cairo.OPERATOR_OVER)
        p.paint(None)


def donuts(p):
    """Stencil: one big ring and two small ones. The pen is 140 x 100."""
    for x, y, r in ((52, 50, 46), (112, 24, 21), (114, 76, 21)):
        p.circle(x, y, r)
        p.paint((1, 1, 1), 0)
        p.circle(x, y, r * 0.42)
        p.c.set_operator(cairo.OPERATOR_CLEAR)
        p.c.fill()
        p.c.set_operator(cairo.OPERATOR_OVER)


def goat(p, coat=rgb(244, 230, 196), horn=rgb(236, 176, 44), red=rgb(214, 44, 40), eye=rgb(255, 214, 40)):
    c = p.c
    for side in (-1, 1):  # horns
        def X(v):
            return 50 + side * v
        c.move_to(X(5), 32)
        c.curve_to(X(13), 10, X(32), 0, X(46), 7)
        c.curve_to(X(37), 13, X(28), 22, X(23), 35)
        c.close_path()
        p.paint(horn)
        for k in range(3):  # ridges
            t = 0.3 + 0.2 * k
            c.move_to(X(8 + 22 * t), 27 - 17 * t)
            c.line_to(X(15 + 17 * t), 32 - 12 * t)
            p.paint(None, LINE * 0.55)
    for side in (-1, 1):  # ears
        def X(v):
            return 50 + side * v
        c.move_to(X(15), 40)
        c.curve_to(X(28), 34, X(40), 38, X(46), 48)
        c.curve_to(X(36), 54, X(24), 52, X(15), 46)
        c.close_path()
        p.paint(coat)
        c.move_to(X(21), 43)
        c.curve_to(X(28), 41, X(35), 43, X(39), 47)
        p.paint(None, LINE * 0.55, red)
    p.poly([(43, 80), (50, 99), (57, 80)])  # beard
    p.paint(coat)
    c.move_to(31, 34)  # face
    c.curve_to(36, 22, 64, 22, 69, 34)
    c.curve_to(68, 52, 62, 66, 59, 76)
    c.curve_to(56, 84, 44, 84, 41, 76)
    c.curve_to(38, 66, 32, 52, 31, 34)
    c.close_path()
    p.paint(coat)
    if p.stencil:
        for side in (-1, 1):
            p.circle(50 + side * 9, 46, 5)
            c.set_operator(cairo.OPERATOR_CLEAR)
            c.fill()
            c.set_operator(cairo.OPERATOR_OVER)
        return
    for side in (-1, 1):  # eyes with a goat's level pupil
        p.circle(50 + side * 9, 46, 5)
        p.paint(eye, LINE * 0.6)
        c.rectangle(50 + side * 9 - 3.4, 45, 6.8, 2.2)
        p.paint(INK, 0)
    p.poly([(45, 68), (55, 68), (50, 74)])  # nose
    p.paint(red, LINE * 0.6)
    c.move_to(50, 74)
    c.line_to(50, 79)
    p.paint(None, LINE * 0.55)


def dagger(p, steel=rgb(236, 232, 220), grip=rgb(214, 44, 40), gold=rgb(236, 176, 44)):
    c = p.c
    c.save()
    c.translate(50, 50)
    c.rotate(math.radians(35))
    c.translate(-50, -50)
    p.poly([(50, 98), (43, 40), (57, 40)])  # blade
    p.paint(steel)
    c.move_to(50, 92)
    c.line_to(50, 42)
    p.paint(None, LINE * 0.5)
    c.rectangle(30, 33, 40, 8)  # guard
    p.paint(gold)
    c.rectangle(45, 12, 10, 21)  # grip
    p.paint(grip)
    p.circle(50, 8, 6.5)  # pommel
    p.paint(gold)
    c.restore()


def star(p, light=rgb(244, 230, 196), dark=rgb(40, 130, 112)):
    """A nautical star: each point split into a light and a dark half."""
    c = 50
    tips = [(c + 47 * math.cos(-math.pi / 2 + math.tau * i / 5), c + 47 * math.sin(-math.pi / 2 + math.tau * i / 5)) for i in range(5)]
    dips = [(c + 18 * math.cos(-math.pi / 2 + math.tau * (i + 0.5) / 5), c + 18 * math.sin(-math.pi / 2 + math.tau * (i + 0.5) / 5))
            for i in range(5)]
    for i in range(5):
        p.poly([(c, c), dips[i - 1], tips[i]])
        p.paint(light, LINE * 0.7)
        p.poly([(c, c), tips[i], dips[i]])
        p.paint(dark, LINE * 0.7)


def banjo(p, head=rgb(244, 230, 196), rim=rgb(236, 176, 44), neck=rgb(150, 70, 40)):
    c = p.c
    c.save()
    c.translate(50, 50)
    c.rotate(math.radians(-38))
    c.translate(-50, -50)
    c.rectangle(46, 4, 8, 50)  # neck
    p.paint(neck)
    c.rectangle(43, -4, 14, 12)  # peghead
    p.paint(neck)
    p.circle(50, 70, 25)
    p.paint(rim)
    p.circle(50, 70, 18)
    p.paint(head, LINE * 0.7)
    for dx in (-2.4, 0, 2.4):  # strings
        c.move_to(50 + dx, 6)
        c.line_to(50 + dx, 80)
        p.paint(None, LINE * 0.3)
    c.restore()


def firecracker(p, frame=0, paper=rgb(226, 44, 36), band=rgb(250, 228, 185), spark=rgb(255, 200, 40)):
    c = p.c
    c.save()
    c.translate(50, 56)
    c.rotate(math.radians(-28))
    c.rectangle(-13, -26, 26, 60)
    p.paint(paper)
    for y in (-14, 22):
        c.rectangle(-13, y, 26, 6)
        p.paint(band, LINE * 0.6)
    c.move_to(0, -26)  # fuse
    c.curve_to(-2, -38, 12, -36, 10, -48)
    p.paint(None, LINE * 0.8)
    c.restore()
    sx, sy = 36, 8
    r1, r2 = (11, 5) if frame == 0 else (8, 3.5)
    pts = []
    for i in range(16):
        a = i * math.tau / 16 + frame * 0.4
        r = r1 if i % 2 == 0 else r2
        pts.append((sx + r * math.cos(a), sy + r * math.sin(a)))
    p.poly(pts)
    p.paint(spark, LINE * 0.5)


def burst(p):
    """Stencil: a firework burst, long and short rays round a ring."""
    c = 50
    for i in range(24):
        a = i * math.tau / 24
        far = 49 if i % 2 == 0 else 36
        w = 0.085 if i % 2 == 0 else 0.06
        p.poly([(c + far * math.cos(a), c + far * math.sin(a)),
                (c + 17 * math.cos(a - w * 2.2), c + 17 * math.sin(a - w * 2.2)),
                (c + 17 * math.cos(a + w * 2.2), c + 17 * math.sin(a + w * 2.2))])
        p.paint((1, 1, 1), 0)
    p.circle(c, c, 11)
    p.paint((1, 1, 1), 0)


# ---------------------------------------------------------------- the pack
def draw_all():
    # Grateful Dead: roses, lightning, a turtle
    q = Pen(); rose(q); q.save(GD, "rose.png")
    q = Pen(stencil=True); rose(q); q.save(GD, "rose-stencil.png")
    q = Pen(); bolt(q); q.save(GD, "bolt.png")
    q = Pen(stencil=True); bolt(q); q.save(GD, "bolt-stencil.png")
    frames = []
    for f in (0, 1):
        q = Pen(); turtle(q, f); frames.append(q)
    strip(frames, GD, "turtle.png")
    q = Pen(stencil=True); turtle(q); q.save(GD, "turtle-stencil.png")

    # King Gizzard: the alligator, the nonagon
    frames = []
    for k in range(4):
        q = Pen(160, 70); gator(q, k * math.tau / 4); frames.append(q)
    strip(frames, KG, "gator.png")
    q = Pen(160, 70, stencil=True); gator(q, 0.6); q.save(KG, "gator-stencil.png")
    q = Pen(stencil=True); nonagon_eye(q); q.save(KG, "nonagon-eye.png")
    q = Pen(); bolt(q, rgb(196, 255, 30)); q.save(KG, "bolt.png")

    # Phish: donuts
    q = Pen(); donut(q); q.save(PH, "donut.png")
    q = Pen(140, 100, stencil=True); donuts(q); q.save(PH, "donuts-stencil.png")

    # Billy Strings: a sheet of flash
    q = Pen(); goat(q); q.save(BS, "goat.png")
    q = Pen(stencil=True); goat(q); q.save(BS, "goat-stencil.png")
    q = Pen(); rose(q, rgb(214, 44, 40), rgb(150, 24, 36), rgb(40, 130, 112)); q.save(BS, "rose.png")
    q = Pen(); dagger(q); q.save(BS, "dagger.png")
    q = Pen(); star(q); q.save(BS, "star.png")
    q = Pen(); banjo(q); q.save(BS, "banjo.png")
    q = Pen(stencil=True); banjo(q); q.save(BS, "banjo-stencil.png")

    # Widespread Panic: light fuse, get away
    frames = []
    for f in (0, 1):
        q = Pen(); firecracker(q, f); frames.append(q)
    strip(frames, WP, "firecracker.png")
    q = Pen(stencil=True); burst(q); q.save(WP, "burst-stencil.png")
    q = Pen(stencil=True); bolt(q); q.save(WP, "bolt-stencil.png")


MANIFESTS = {
    GD: {
        "stencils": [{"file": "rose-stencil.png", "size": 106},
                     {"file": "bolt-stencil.png", "size": 110},
                     {"file": "turtle-stencil.png", "size": 100}],
        "sprites": [{"file": "rose.png", "height": 40, "count": 4, "lane": "bottom", "speed": 6, "bob": 2, "gap": 14},
                    {"file": "turtle.png", "frames": 2, "height": 34, "count": 3, "lane": "bottom", "speed": 5, "bob": 0,
                     "gap": 20, "fps": 2},
                    {"file": "bolt.png", "height": 40, "count": 5, "lane": "top", "speed": 9, "bob": 3, "gap": 16}],
    },
    KG: {
        "stencils": [{"file": "gator-stencil.png", "size": 60},
                     {"file": "nonagon-eye.png", "size": 110}],
        "sprites": [{"file": "gator.png", "frames": 4, "height": 30, "count": 2, "lane": "mid", "speed": 9, "bob": 3,
                     "gap": 30, "fps": 5},
                    {"file": "gator.png", "frames": 4, "height": 22, "count": 3, "lane": "bottom", "speed": 7, "bob": 1,
                     "gap": 24, "fps": 5, "wallpaper": False},
                    {"file": "bolt.png", "height": 36, "count": 4, "lane": "top", "speed": 10, "bob": 2, "gap": 22,
                     "wallpaper": False}],
    },
    PH: {
        "stencils": [{"file": "donuts-stencil.png", "size": 100}],
        "sprites": [{"file": "donut.png", "height": 30, "count": 5, "lane": "bottom", "speed": 8, "bob": 4, "gap": 8},
                    {"file": "donut.png", "height": 22, "count": 6, "lane": "top", "speed": 6, "bob": 2, "gap": 12,
                     "wallpaper": False}],
    },
    BS: {
        "stencils": [{"file": "goat-stencil.png", "size": 110},
                     {"file": "banjo-stencil.png", "size": 108}],
        "sprites": [{"file": "goat.png", "height": 44, "count": 3, "lane": "bottom", "speed": 6, "bob": 1, "gap": 18},
                    {"file": "rose.png", "height": 36, "count": 4, "lane": "bottom", "speed": 6, "bob": 2, "gap": 16},
                    {"file": "dagger.png", "height": 40, "count": 4, "lane": "top", "speed": 7, "bob": 2, "gap": 18},
                    {"file": "star.png", "height": 30, "count": 5, "lane": "top", "speed": 8, "bob": 3, "gap": 14},
                    {"file": "banjo.png", "height": 44, "count": 3, "lane": "bottom", "speed": 6, "bob": 2, "gap": 20}],
    },
    WP: {
        "stencils": [{"file": "burst-stencil.png", "size": 110},
                     {"file": "bolt-stencil.png", "size": 106}],
        "sprites": [{"file": "firecracker.png", "frames": 2, "height": 40, "count": 4, "lane": "bottom", "speed": 7,
                     "bob": 2, "gap": 16, "fps": 6}],
    },
}


def main():
    import shutil

    if os.path.isdir(ROOT):
        shutil.rmtree(ROOT)
    draw_all()
    for band, body in MANIFESTS.items():
        manifest = {"pack": 1, "title": "Built-in art (original drawings)"}
        manifest.update(body)
        with open(os.path.join(ROOT, band, "pack.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
            f.write("\n")
    print("wrote", ROOT)


if __name__ == "__main__":
    main()
