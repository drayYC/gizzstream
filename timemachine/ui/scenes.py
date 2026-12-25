"""The 28 art scenes of the visualizer and the table of which scenes each band draws from.

A scene builds its tables once in setup() and returns a uint8 (h, w) index image from frame(t). Writing a new one:
subclass viz.Scene, draw random numbers only in setup() (their order fixes every later value), make no float array
in frame() (write into buffers made in setup() instead), and register the class in SCENES.
"""
import bisect
import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from timemachine.ui.viz import (
    TAU, Palette, Scene, by_light, flats, glow, heat, lift, ok_ramp, ok_stops, phase, sin_lut, time_phase, tints,
    two_layer, u8,
)


class Swirl(Scene):
    """Tie-dye spiral: colors flow outward along warped spiral arms."""

    name = "swirl"

    def setup(self):
        g, rng = self.g, self.rng
        self.arms = rng.integers(1, 4)
        tw = rng.uniform(1.2, 3.2) * rng.choice([-1, 1])
        self.p1, self.p2 = rng.uniform(0, TAU, 2)
        k = rng.integers(2, 6)
        self.base = u8((self.arms * g.th / TAU + tw * g.r) * 256)
        self.a1 = phase(k * g.th + 4 * g.r)
        self.a2 = phase((k + 3) * g.th - 7 * g.r)
        self.s1 = sin_lut(0.22 * 256)
        self.s2 = sin_lut(0.12 * 256)
        self.pal = Palette.smooth(self.colors)

    def frame(self, t):
        ph1 = (int(self.p1 * 256 / TAU) + time_phase(t, 0.5)) & 255
        ph2 = (int(self.p2 * 256 / TAU) - time_phase(t, 0.35)) & 255
        out = self.base + self.s1[self.a1 + np.uint8(ph1)]
        return out + self.s2[self.a2 + np.uint8(ph2)] - np.uint8(int(t * 22) & 255)


class Sunburst(Scene):
    """Poster rays that bend and breathe."""

    name = "sunburst"

    def setup(self):
        g, rng = self.g, self.rng
        self.rays = rng.choice([5, 6, 8, 10, 12])
        self.dir = rng.choice([-1, 1])
        self.base = u8(self.rays * g.th / TAU * 256 / 2)
        self.rad = phase(g.r * rng.uniform(3.0, 5.5))
        self.s = sin_lut(rng.uniform(18, 34))
        self.ring = u8(np.floor(g.r * rng.uniform(1.6, 2.6)) * 128)
        c = self.colors
        self.pal = Palette.bands([c[0], c[3], c[1], c[3], c[2], c[3]], plateau=0.7)

    def frame(self, t):
        out = self.base + self.s[self.rad - np.uint8(time_phase(t, 0.9))]
        return out + self.ring + np.uint8(int(self.dir * t * 12) & 255)


class _Fields(Scene):
    """Shared: two big wandering sine fields (the classic plasma trick)."""

    freq = (5.0, 9.0)
    speed = 1.0

    def setup(self):
        g, rng = self.g, self.rng
        R = g.R
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w].astype(np.float32)
        x = (xx - g.w) / R
        y = (yy - g.h) / R
        f = rng.uniform(*self.freq, 4)
        self.f1 = u8(64 * np.sin(x * f[0]) + 64 * np.sin(y * f[1] + x * 1.3))
        self.f2 = u8(64 * np.sin(np.hypot(x, y) * f[2]) + 64 * np.sin((x - y) * f[3] * 0.6))
        self.k = rng.uniform(0.6, 1.4, 4) * self.speed
        self.ph = rng.uniform(0, TAU, 4)

    def _offsets(self, t):
        """Where the two fields are read from at time t: (row a, column b, row c, column d)."""
        g, k, p = self.g, self.k, self.ph
        o = [
            math.sin(t * 0.31 * k[0] + p[0]),
            math.cos(t * 0.23 * k[1] + p[1]),
            math.sin(t * 0.19 * k[2] + p[2]),
            math.cos(t * 0.27 * k[3] + p[3]),
        ]
        return [
            int(g.h / 2 * (1 + o[0])),
            int(g.w / 2 * (1 + o[1])),
            int(g.h / 2 * (1 + o[2])),
            int(g.w / 2 * (1 + o[3])),
        ]


class Plasma(_Fields):
    """Lava lamp: slow, smooth color fields."""

    name = "plasma"

    def setup(self):
        super().setup()
        self.pal = Palette.smooth(self.colors)

    def frame(self, t):
        g = self.g
        a, b, c, d = self._offsets(t)
        return self.f1[a:a + g.h, b:b + g.w] + self.f2[c:c + g.h, d:d + g.w] + np.uint8(int(t * 14) & 255)


class Oil(_Fields):
    """Liquid light show: flat blobs of color with soft edges, like oil on a projector."""

    name = "oil"
    freq = (2.2, 4.2)
    speed = 0.7

    def setup(self):
        super().setup()
        self.pal = Palette.bands(self.colors, plateau=0.78)

    def frame(self, t):
        g = self.g
        a, b, c, d = self._offsets(t)
        return self.f1[a:a + g.h, b:b + g.w] + self.f2[c:c + g.h, d:d + g.w] + np.uint8(int(t * 6) & 255)


class Kaleido(_Fields):
    """Kaleidoscope: plasma folded into mirrored wedges."""

    name = "kaleido"
    freq = (6.0, 11.0)
    folds = None

    def setup(self):
        super().setup()
        g, rng = self.g, self.rng
        n = self.folds or rng.choice([6, 8, 10, 12])
        self.n = n
        wedge = TAU / n
        th = np.abs(np.mod(g.th + TAU, wedge) - wedge / 2)
        sx = g.r * np.cos(th) * 0.9
        sy = g.r * np.sin(th) * 0.9
        self.ix = np.clip(np.round(sx * g.R).astype(np.intp), 0, g.w - 1)
        self.iy = np.clip(np.round(sy * g.R).astype(np.intp), 0, g.h - 1)
        self.rad = phase(g.r * 2.0)
        self.s = sin_lut(20)
        self.pal = Palette.smooth(self.colors)

    def frame(self, t):
        a, b, c, d = self._offsets(t)
        out = self.f1[self.iy + a, self.ix + b] + self.f2[self.iy + c, self.ix + d]
        return out + self.s[self.rad - np.uint8(time_phase(t, 0.8))] + np.uint8(int(t * 10) & 255)


class Nonagon(Kaleido):
    """Nine-fold kaleidoscope."""

    name = "nonagon"
    folds = 9


class Ripple(Scene):
    """Interference rings from drifting centers."""

    name = "ripple"

    def setup(self):
        g, rng = self.g, self.rng
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w].astype(np.float32)
        d = np.hypot((xx - g.w) / g.R, (yy - g.h) / g.R)
        self.d = u8(d * rng.uniform(2.0, 3.2) * 256 / 2)
        self.k = rng.uniform(0.6, 1.4, 6)
        self.ph = rng.uniform(0, TAU, 6)
        self.pal = Palette.smooth(self.colors)

    def frame(self, t):
        g, k, p = self.g, self.k, self.ph
        out = np.uint8(int(-t * 30) & 255)
        for i in range(3):
            oy = int(g.h / 2 * (1 + 0.8 * math.sin(t * 0.21 * k[2 * i] + p[2 * i])))
            ox = int(g.w / 2 * (1 + 0.8 * math.cos(t * 0.17 * k[2 * i + 1] + p[2 * i + 1])))
            out = out + self.d[oy:oy + g.h, ox:ox + g.w]
        return out


class Tunnel(Scene):
    """Wormhole: spiral bands rushing toward you."""

    name = "tunnel"

    def setup(self):
        g, rng = self.g, self.rng
        self.arms = rng.integers(2, 5)
        self.dir = rng.choice([-1, 1])
        depth = 0.55 / np.maximum(g.r, 0.02)
        self.u = u8(self.arms * g.th / TAU * 256)
        self.v = u8(depth * 256 / 1.1)
        self.wob = phase(3 * g.th + depth * 2.0)
        self.s = sin_lut(16)
        # The one scene with a fog table: viz.fog() tests for the attribute.
        self.fog = np.clip((0.26 - g.r) / 0.20, 0, 1)  # 1 at the center, 0 beyond r = 0.26
        self.pal = Palette.smooth(self.colors)
        self.speed = 1.0

    def frame(self, t):
        out = self.u + self.v + np.uint8(int(t * 150 * self.speed) & 255)
        return out + self.s[self.wob + np.uint8(time_phase(t, 1.1))] + np.uint8(int(self.dir * t * 25) & 255)


class Trails(Scene):
    """A glowing rose curve whose echoes drift outward and fade.

    The curve is a float computation that runs every tick. Its tables and scratch buffers are made in setup(),
    after the random draws, and filled with out= in the same order of operations as the plain expression
    would use, so frame() allocates no float array and the points are bit for bit the same.
    """

    name = "trails"
    points = 120

    def setup(self):
        g, rng = self.g, self.rng
        self.zoom = 1.055
        self.turn = 0.03 * rng.choice([-1, 1])
        self.petals = rng.choice([3, 4, 5, 6, 7])
        self.inner = rng.choice([2, 3, 4])
        self.k = rng.uniform(0.7, 1.3, 3)
        self.decay = (np.arange(256) * 0.945).astype(np.uint8)
        self.tick = 0
        self.im = Image.new("L", (g.w, g.h), 0)
        self.last = None
        self.pal = Palette.glow(self.colors)
        # Made after the draws so they cannot move a random value.
        self.angle = np.linspace(0, TAU, self.points)
        self.petal_angle = self.petals * self.angle
        self.inner_angle = self.inner * self.angle
        self.rad = np.empty(self.points)
        self.turned = np.empty(self.points)
        self.px = np.empty(self.points)
        self.py = np.empty(self.points)

    def _curve(self, t):
        """The 120 (x, y) points of the curve at time t, in pixels, as Python floats."""
        g, k = self.g, self.k
        breathe = 0.30 + 0.07 * math.sin(t * 0.5 * k[0])
        # rad = breathe * (1 + 0.45 * cos(petals * a + ...) + 0.18 * cos(inner * a - ...)), term by term.
        np.add(self.petal_angle, t * 0.6 * k[1], out=self.rad)
        np.cos(self.rad, out=self.rad)
        np.multiply(self.rad, 0.45, out=self.rad)
        np.add(self.rad, 1, out=self.rad)
        np.subtract(self.inner_angle, t * 0.9 * k[2], out=self.turned)
        np.cos(self.turned, out=self.turned)
        np.multiply(self.turned, 0.18, out=self.turned)
        np.add(self.rad, self.turned, out=self.rad)
        np.multiply(self.rad, breathe, out=self.rad)
        # x = cx + rad * cos(a + t * 0.25) * R, and y the same with sin: the product by R comes last.
        np.add(self.angle, t * 0.25, out=self.turned)
        np.cos(self.turned, out=self.px)
        np.multiply(self.px, self.rad, out=self.px)
        np.multiply(self.px, g.R, out=self.px)
        np.add(self.px, (g.w - 1) / 2, out=self.px)
        np.sin(self.turned, out=self.py)
        np.multiply(self.py, self.rad, out=self.py)
        np.multiply(self.py, g.R, out=self.py)
        np.add(self.py, (g.h - 1) / 2, out=self.py)
        return list(zip(self.px.tolist(), self.py.tolist()))

    def _step(self, t):
        g = self.g
        cx, cy = (g.w - 1) / 2, (g.h - 1) / 2
        c = math.cos(self.turn) / self.zoom
        s_ = math.sin(self.turn) / self.zoom
        # last frame, pushed outward and turned a little, then dimmed: that is the trail
        matrix = (c, -s_, cx - c * cx + s_ * cy, s_, c, cy - s_ * cx - c * cy)
        im = self.im.transform((g.w, g.h), Image.AFFINE, matrix, resample=Image.BILINEAR)
        im = im.point(self.decay.tolist())
        # every sixth tick the curve flashes bright, so the trail reads as rings of echoes
        self.tick += 1
        bright = 255 if self.tick % 6 == 0 else 150
        line = Image.new("L", (g.w, g.h), 0)
        # round() is Python's (half to even): the line width is part of the picture.
        ImageDraw.Draw(line).line(self._curve(t), fill=bright, width=max(2, round(g.R / 32)))
        self.im = ImageChops.lighter(im, line)

    def frame(self, t):
        # the trail depends on history: step forward in fixed 1/20 s ticks up to time t
        if self.last is None or t < self.last or t - self.last > 5:
            self.last = t - 2.5
            self.tick = 0
            self.im.paste(0, (0, 0, self.g.w, self.g.h))
        while self.last + 0.05 <= t + 1e-6:
            self.last += 0.05
            self._step(self.last)
        return np.asarray(self.im)


class _Drift(Scene):
    """Three double-size sine fields read through moving windows (the shipped `_Fields`, plus a third)."""

    freq = (2.0, 3.6)
    speed = 0.7

    def _fields(self):
        g, rng = self.g, self.rng
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w].astype(np.float32)
        x = (xx - g.w) / g.R
        y = (yy - g.h) / g.R
        f = rng.uniform(*self.freq, 6)
        self.f1 = u8(64 * np.sin(x * f[0]) + 64 * np.sin(y * f[1] + x * 1.3))
        self.f2 = u8(64 * np.sin(np.hypot(x, y) * f[2]) + 64 * np.sin((x - y) * f[3] * 0.6))
        self.f3 = u8(64 * np.sin(x * f[4] * 0.55 + y * 0.8) + 64 * np.sin(y * f[5] * 0.55 - x * 0.5))
        self.k = rng.uniform(0.6, 1.4, 6) * self.speed
        self.ph = rng.uniform(0, TAU, 6)
        self.dist = np.clip(np.hypot(x, y) * 200, 0, 255).astype(np.uint8)  # 200 per unit radius

    def _win(self, i, t, table):
        g, k, p = self.g, self.k, self.ph
        rates = (0.31, 0.23, 0.19, 0.27, 0.13, 0.17)
        a = int(g.h / 2 * (1 + math.sin(t * rates[i] * k[i] + p[i])))
        j = (i + 1) % 6
        b = int(g.w / 2 * (1 + math.cos(t * rates[j] * k[j] + p[j])))
        return table[a:a + g.h, b:b + g.w]


class _Glow(Scene):
    """An 8-bit picture that dims a little every 1/20 s while new marks are drawn on top."""

    decay = 0.945
    warm = 2.5  # seconds of history built before the first frame

    def _begin(self):
        g = self.g
        self.im = Image.new("L", (g.w, g.h), 0)
        self.fade = [int(i * self.decay) for i in range(256)]
        self.last = None
        self.tick = 0
        self.cx, self.cy = (g.w - 1) / 2, (g.h - 1) / 2
        self.pen = max(1, round(g.R / 60))

    def _warp(self, im):
        return im

    def _mark(self, t):
        """This tick's new marks, as an L image."""
        raise NotImplementedError

    def _step(self, t):
        im = self._warp(self.im).point(self.fade)
        self.tick += 1
        self.im = ImageChops.lighter(im, self._mark(t))

    def frame(self, t):
        # The picture depends on history: step forward in fixed 1/20 s ticks up to time t.
        if self.last is None or t < self.last or t - self.last > 5:
            self.last = t - self.warm
            self.tick = 0
            self.im.paste(0, (0, 0, self.g.w, self.g.h))
        while self.last + 0.05 <= t + 1e-6:
            self.last += 0.05
            self._step(self.last)
        return np.asarray(self.im)


class _Points:
    """Plots float points into a padded uint8 buffer without making float arrays: points that leave the
    picture land in the margin."""

    def _points_setup(self, n, margin=3):
        g = self.g
        self.m = margin
        self.pad = np.zeros((g.h + 2 * margin, g.w + 2 * margin), np.uint8)
        self.view = self.pad[margin:margin + g.h, margin:margin + g.w]
        self.stride = g.w + 2 * margin
        self.px = np.empty(n)
        self.py = np.empty(n)
        self.index = np.intp  # kept here so frame() names no dtype through the module

    def _flat(self, size=0):
        """Flat indexes into `pad` for the points in px, py (pixels). `size` keeps room for a (size+1) square."""
        g, m = self.g, self.m
        np.clip(self.px, -m, g.w + m - 1 - size, out=self.px)
        np.clip(self.py, -m, g.h + m - 1 - size, out=self.py)
        return (self.py.astype(self.index) + m) * self.stride + self.px.astype(self.index) + m


class _Roto(Scene):
    """Rotozoomer: one small tile, turned and zoomed across the screen with integer math."""

    tile_px = 128
    turn = 0.11  # radians a second
    cells = 2.2  # tiles across one unit radius at zoom 1

    def _tile(self, n):
        raise NotImplementedError

    def setup(self):
        g, rng = self.g, self.rng
        self.dir = rng.choice([-1, 1])
        self.k = rng.uniform(0.7, 1.3, 3)
        self.ph = rng.uniform(0, TAU, 3)
        n = self.tile_px
        self.tile = self._tile(n)
        scale = n * self.cells
        self.X = np.round(g.x * scale).astype(np.int32)
        self.Y = np.round(g.y * scale).astype(np.int32)
        self.u = np.empty_like(self.X)
        self.v = np.empty_like(self.X)
        self.w = np.empty_like(self.X)
        self.mask = n - 1

    def frame(self, t):
        k, p = self.k, self.ph
        ang = self.dir * t * self.turn * k[0] + 0.5 * math.sin(t * 0.13 * k[1] + p[1])
        zoom = 1.0 + 0.42 * math.sin(t * 0.21 * k[2] + p[2])
        c = int(round(math.cos(ang) * zoom * 256))
        s = int(round(math.sin(ang) * zoom * 256))
        np.multiply(self.X, c, out=self.u)
        np.multiply(self.Y, s, out=self.w)
        np.subtract(self.u, self.w, out=self.u)
        np.add(self.u, int(t * 9 * 256), out=self.u)
        np.right_shift(self.u, 8, out=self.u)
        np.bitwise_and(self.u, self.mask, out=self.u)
        np.multiply(self.X, s, out=self.v)
        np.multiply(self.Y, c, out=self.w)
        np.add(self.v, self.w, out=self.v)
        np.right_shift(self.v, 8, out=self.v)
        np.bitwise_and(self.v, self.mask, out=self.v)
        return self.tile[self.v, self.u]


class Liquid(_Drift):
    """Liquid light show: two layers of flat color pushing into each other, a bright rim where they meet,
    and bubbles that swell, show the other layer through themselves, and pop."""

    name = "liquid"
    bubbles = 6
    speed = 0.6

    def setup(self):
        self._fields()
        rng, c = self.rng, self.colors
        self.bub = [(rng.uniform(-0.8, 0.8), rng.uniform(-0.55, 0.55), rng.uniform(6.0, 13.0),
                     rng.uniform(0, 13.0), rng.uniform(0.12, 0.36)) for _ in range(self.bubbles)]
        d = by_light(c)
        v = np.arange(256)
        self.top = np.where(v >= 128, 255, 0).astype(np.uint8)  # which layer shows
        self.rim = np.where(np.abs(v - 128) < 3, 255, 0).astype(np.uint8)  # the meeting line
        self.half = np.minimum(v >> 1, 126).astype(np.uint8)
        self.byte = np.uint8  # kept here so frame() names no dtype through the module
        # Layer A leads with the band's first color, layer B with its third: the two layers are never the same
        # color at the same time, and the dark sits between the brights in both so opposites never touch.
        self.pal = two_layer([c[0], d[0], c[1], d[0]], [c[2], lift(d[0], 0.08), c[0], c[1]], lift(c[1], 0.12))

    def frame(self, t):
        g = self.g
        a = self.half[self._win(0, t, self.f1) + self._win(1, t, self.f2) + np.uint8(int(t * 4) & 255)]
        b = self.half[self._win(2, t, self.f2) + self._win(3, t, self.f1) - np.uint8(int(t * 3) & 255)]
        sel = self._win(4, t, self.f3) + self._win(5, t, self.f1)
        top = self.top[sel]
        edge = self.rim[sel]
        for x, y, life, t0, rmax in self.bub:
            age = ((t + t0) % life) / life
            if age > 0.85:  # popped
                continue
            rad = min(250, int(rmax * 200 * (age / 0.85) ** 0.55))
            oy = min(g.h, max(0, int(g.h / 2 - y * g.R)))
            ox = min(g.w, max(0, int(g.w / 2 - x * g.R)))
            d = self.dist[oy:oy + g.h, ox:ox + g.w]
            inside = d < np.uint8(rad)
            top = top ^ (inside.view(self.byte) * np.uint8(255))
        out = (a & ~top) | ((b | np.uint8(128)) & top)
        return out | edge  # 255 is the rim color


class Milk(_Glow):
    """Feedback, MilkDrop style: each frame is the last one pulled through a slowly changing swirl, with a
    wobbling ring and a bright core drawn on top."""

    name = "milk"
    decay = 0.962
    grid = (10, 8)
    meshes = 12

    def setup(self):
        g, rng = self.g, self.rng
        self.k = rng.uniform(0.7, 1.3, 5)
        zoom = rng.uniform(1.03, 1.05)
        turn = rng.uniform(0.015, 0.04) * rng.choice([-1, 1])
        swirl = rng.uniform(0.03, 0.07) * rng.choice([-1, 1])
        lobes = rng.choice([2, 3, 4, 5])
        self.waves = [(rng.choice([2, 3, 4, 5, 6]), rng.uniform(0.6, 1.6), rng.uniform(0, TAU)) for _ in range(3)]
        self.pal = heat(self.colors)
        self._begin()
        cx, cy = self.cx, self.cy
        nx, ny = self.grid
        xs = [round(i * g.w / nx) for i in range(nx + 1)]
        ys = [round(j * g.h / ny) for j in range(ny + 1)]
        self.mesh = []
        for m in range(self.meshes):  # the warp itself breathes: a loop of meshes, stepped through slowly
            q = TAU * m / self.meshes

            def source(px, py, q=q):
                dx, dy = (px - cx) / g.R, (py - cy) / g.R
                r = math.hypot(dx, dy)
                th = math.atan2(dy, dx)
                z = zoom + 0.022 * math.sin(lobes * th + q)
                a = turn + swirl * math.cos(q) * (1 - min(r, 1.3))
                c, s = math.cos(a) / z, math.sin(a) / z
                return (cx + (c * dx - s * dy) * g.R, cy + (s * dx + c * dy) * g.R)

            quads = []
            for j in range(ny):
                for i in range(nx):
                    x0, y0, x1, y1 = xs[i], ys[j], xs[i + 1], ys[j + 1]
                    quads.append(((x0, y0, x1, y1), source(x0, y0) + source(x0, y1) + source(x1, y1) + source(x1, y0)))
            self.mesh.append(quads)
        self.ang = [TAU * i / 72 for i in range(73)]

    def _warp(self, im):
        return im.transform(im.size, Image.MESH, self.mesh[(self.tick // 10) % self.meshes], resample=Image.BILINEAR)

    def _mark(self, t):
        g, k = self.g, self.k
        line = Image.new("L", (g.w, g.h), 0)
        d = ImageDraw.Draw(line)
        base = (0.26 + 0.06 * math.sin(t * 0.5 * k[0])) * g.R
        pts = []
        for a in self.ang:  # a ring that wobbles like a waveform
            r = base
            for n, rate, p0 in self.waves:
                r += 0.035 * g.R * math.sin(n * a + t * rate * k[1] + p0)
            pts.append((self.cx + r * math.cos(a + t * 0.2), self.cy + r * math.sin(a + t * 0.2)))
        d.line(pts, fill=255 if self.tick % 6 == 0 else 200, width=self.pen + 1)
        core = (0.075 + 0.03 * math.sin(t * 1.3 * k[2])) * g.R  # a core, so the middle is never a hole
        d.ellipse((self.cx - core, self.cy - core, self.cx + core, self.cy + core), fill=235)
        for j in (0, 1):  # two comets on slow loops feed the outer arms
            arc = []
            for back in (0.05, 0.025, 0.0):
                a = (t - back) * (0.8 + 0.35 * j) * k[3 + j] + j * 2.4
                arc.append((self.cx + 0.62 * g.R * math.cos(a), self.cy + 0.46 * g.R * math.sin(a * 1.31)))
            d.line(arc, fill=240, width=self.pen + 2)
        return line


class Scope(_Glow, _Points):
    """Oscilloscope: a beam drawing figures on a phosphor screen with a graticule. The beam is brightest
    where it moves slowest, as on a real scope, and the figure changes every 24 s."""

    name = "scope"
    modes = ("knot", "rose", "harmono", "waves", "knot", "eight")
    beam = 900
    decay = 0.82
    hold = 24.0  # seconds per figure

    def setup(self):
        g, rng = self.g, self.rng
        order = list(self.modes)
        for i in range(len(order) - 1, 0, -1):  # a seeded shuffle
            j = rng.integers(0, i + 1)
            order[i], order[j] = order[j], order[i]
        self.order = order
        self.k = rng.uniform(0.7, 1.3, 6)
        self.p = rng.uniform(0, TAU, 6)
        self.abc = [rng.choice([(1, 2, 3), (2, 3, 5), (3, 4, 1), (3, 2, 5), (1, 3, 2), (4, 3, 5)]) for _ in range(4)]
        self.petals = [rng.choice([(5, 3), (7, 2), (8, 3), (7, 4), (9, 4), (5, 2)]) for _ in range(4)]
        self.pal = glow(self.colors)
        self._begin()
        n = self.beam
        self._points_setup(n)
        self.u = np.linspace(0, 1, n, endpoint=False)
        self.tau = self.u * TAU
        self.b1, self.b2, self.b3 = np.empty(n), np.empty(n), np.empty(n)
        self.third = np.repeat(np.arange(3), n // 3 + 1)[:n]
        self.sweep = np.tile(np.linspace(-1, 1, n // 3 + 1), 3)[:n]
        self.rest = (self.third - 1) * 0.42  # where each of the three traces rests
        self.lag = self.third * 1.7
        # The graticule: a dim grid every quarter unit, brighter on the axes.
        grid = np.zeros((g.h, g.w), np.uint8)
        step = g.R * 0.25
        for i in range(-8, 9):
            x, y = round(self.cx + i * step), round(self.cy + i * step)
            if 0 <= x < g.w:
                grid[:, x] = 52 if i == 0 else 30
            if 0 <= y < g.h:
                grid[y, :] = 52 if i == 0 else 30
        tick = max(1, round(g.R / 40))
        for i in range(-40, 41):  # tick marks along the two axes
            x, y = round(self.cx + i * step / 5), round(self.cy + i * step / 5)
            if 0 <= x < g.w:
                grid[max(0, round(self.cy) - tick):round(self.cy) + tick + 1, x] = 52
            if 0 <= y < g.h:
                grid[y, max(0, round(self.cx) - tick):round(self.cx) + tick + 1] = 52
        self.grid = Image.fromarray(grid)
        self.gain = max(2, int(40 * (g.R / 80.0) ** 2 * 900 / n))

    # Each figure fills b1 (x) and b2 (y) in scene units, about -1..1.
    def _knot(self, t, v):
        a, b, c = self.abc[v % 4]
        k, p = self.k, self.p
        np.multiply(self.tau, a, out=self.b1)
        np.add(self.b1, p[0] + t * 0.11 * k[0], out=self.b1)
        np.sin(self.b1, out=self.b1)  # X
        np.multiply(self.tau, c, out=self.b3)
        np.add(self.b3, p[1], out=self.b3)
        np.sin(self.b3, out=self.b3)  # Z
        turn = t * 0.35 * k[1]
        np.multiply(self.b1, math.cos(turn), out=self.b1)
        np.multiply(self.b3, math.sin(turn), out=self.b3)
        np.add(self.b1, self.b3, out=self.b1)  # turned about the upright axis: the figure is solid
        np.multiply(self.b1, 0.86, out=self.b1)
        np.multiply(self.tau, b, out=self.b2)
        np.add(self.b2, t * 0.07 * k[2], out=self.b2)
        np.sin(self.b2, out=self.b2)
        np.multiply(self.b2, 0.66, out=self.b2)

    def _rose(self, t, v):
        n, d = self.petals[v % 4]
        k = self.k
        np.multiply(self.tau, d, out=self.b3)  # the angle runs d turns
        np.multiply(self.b3, n / d, out=self.b1)
        np.add(self.b1, t * 0.4 * k[3], out=self.b1)
        np.cos(self.b1, out=self.b1)
        np.multiply(self.b1, 0.30 + 0.12 * math.sin(t * 0.23 * k[4]), out=self.b1)
        np.add(self.b1, 0.42, out=self.b1)  # radius
        np.add(self.b3, t * 0.12, out=self.b3)
        np.sin(self.b3, out=self.b2)
        np.cos(self.b3, out=self.b3)
        np.multiply(self.b2, self.b1, out=self.b2)
        np.multiply(self.b1, self.b3, out=self.b1)

    def _harmono(self, t, v):
        k, p = self.k, self.p
        np.multiply(self.u, -2.2, out=self.b3)
        np.exp(self.b3, out=self.b3)  # the pendulum runs down along the trace
        np.multiply(self.tau, 6.0, out=self.b1)
        np.add(self.b1, p[2] + t * 0.21 * k[0], out=self.b1)
        np.sin(self.b1, out=self.b1)
        np.multiply(self.b1, self.b3, out=self.b1)
        np.multiply(self.b1, 0.9, out=self.b1)
        np.multiply(self.tau, 6.0 * (1.5 + 0.004 * math.sin(t * 0.05)) + 0.02, out=self.b2)
        np.add(self.b2, t * 0.13 * k[1], out=self.b2)
        np.sin(self.b2, out=self.b2)
        np.multiply(self.b2, self.b3, out=self.b2)
        np.multiply(self.b2, 0.7, out=self.b2)

    def _waves(self, t, v):
        k = self.k
        np.copyto(self.b1, self.sweep)
        np.multiply(self.b1, 0.98, out=self.b1)
        np.copyto(self.b2, self.rest)  # three traces, one above the other
        for i, (f, amp) in enumerate(((2 + v % 3, 0.16), (5, 0.07), (9 + v % 2, 0.035))):
            np.multiply(self.sweep, math.pi * f, out=self.b3)
            np.add(self.b3, self.lag, out=self.b3)
            np.add(self.b3, t * (0.9 + 0.5 * i) * k[i], out=self.b3)
            np.sin(self.b3, out=self.b3)
            np.multiply(self.b3, amp * (0.6 + 0.4 * math.cos(t * (0.7 + 0.2 * i) * k[i + 3])), out=self.b3)
            np.add(self.b2, self.b3, out=self.b2)

    def _eight(self, t, v):
        k = self.k
        tilt = 0.4 * math.sin(t * 0.23 * k[1])
        squash = 0.55 + 0.25 * math.sin(t * 0.31 * k[2])
        size = 0.82 + 0.08 * math.sin(t * 0.5 * k[0])
        np.cos(self.tau, out=self.b1)
        np.multiply(self.tau, 2.0, out=self.b2)
        np.sin(self.b2, out=self.b2)
        np.multiply(self.b2, 0.5 * squash, out=self.b2)
        np.multiply(self.b1, math.sin(tilt), out=self.b3)
        np.multiply(self.b1, math.cos(tilt) * size, out=self.b1)
        np.multiply(self.b2, -math.sin(tilt) * size, out=self.px)
        np.add(self.b1, self.px, out=self.b1)
        np.multiply(self.b2, math.cos(tilt), out=self.b2)
        np.add(self.b2, self.b3, out=self.b2)
        np.multiply(self.b2, size, out=self.b2)

    def _mark(self, t):
        g = self.g
        slot = int(max(0.0, t) // self.hold)
        into = max(0.0, t) - slot * self.hold
        getattr(self, "_" + self.order[slot % len(self.order)])(t, slot)
        np.multiply(self.b1, g.R, out=self.px)
        np.add(self.px, self.cx, out=self.px)
        np.multiply(self.b2, g.R, out=self.py)
        np.add(self.py, self.cy, out=self.py)
        level = min(1.0, into / 1.0, (self.hold - into) / 1.0)  # the beam fades between figures
        # The trace itself, unbroken; then the dwell on top: the beam is hotter where it moves slowly.
        trace = Image.new("L", (g.w, g.h), 0)
        d = ImageDraw.Draw(trace)
        xs, ys = self.px.tolist(), self.py.tolist()
        cut = len(xs) // 3 + 1 if self.order[slot % len(self.order)] == "waves" else len(xs)
        for a in range(0, len(xs), cut):
            pts = list(zip(xs[a:a + cut], ys[a:a + cut]))
            if cut == len(xs) and self.order[slot % len(self.order)] != "harmono":
                pts.append(pts[0])  # closed figures join up
            d.line(pts, fill=int(150 * level), width=self.pen + 1)
        hits = np.bincount(self._flat(), minlength=self.pad.size)
        np.minimum(hits * int(self.gain * level), 255, out=hits)
        self.pad[:] = hits.reshape(self.pad.shape)
        fresh = ImageChops.add(trace, Image.fromarray(self.view))
        bloom = fresh.filter(ImageFilter.BoxBlur(self.pen + 1))
        return ImageChops.lighter(ImageChops.lighter(fresh, bloom), self.grid)


class Infinity(Scope):
    """The scope, leaning on the figure eight."""

    name = "infinity"
    modes = ("eight", "knot", "eight", "rose")


class Strings(Scope):
    """The scope, leaning on plucked-string traces and pendulum figures."""

    name = "strings"
    modes = ("waves", "harmono", "waves", "rose")


class Stars(Scene, _Points):
    """A 3D starfield: you fly through it. Near stars are bigger, brighter and streak; the heading drifts,
    the field rolls, and now and then the ship jumps to speed."""

    name = "stars"
    count = 230

    def setup(self):
        g, rng = self.g, self.rng
        n = self.count
        self.sx = rng.uniform(-1.9, 1.9, n)  # where each star sits across the tunnel
        self.sy = rng.uniform(-1.6, 1.6, n)
        self.z0 = rng.uniform(0, 1, n)
        self.band = np.array([rng.choice([0, 0, 1, 1, 2, 3]) for _ in range(n)], np.uint8) * np.uint8(64)
        self.k = rng.uniform(0.7, 1.3, 4)
        self.roll = rng.choice([-1, 1]) * rng.uniform(0.04, 0.08)
        self._points_setup(n, margin=5)
        self.z = np.empty(n)
        self.a = np.empty(n)
        self.b = np.empty(n)
        self.lev = np.empty(n)
        self.pal = tints(self.colors)
        self.cx, self.cy = (g.w - 1) / 2, (g.h - 1) / 2
        self.big = max(1, round(g.R / 80))
        self.byte = np.uint8  # kept here so frame() names no dtype through the module

    def _travel(self, t):
        """Distance flown by time t: steady, with a surge every 38 s."""
        n, into = divmod(max(0.0, t) + 30.0, 38.0)
        burst, extra = 0.0, 0.0
        if into >= 30:
            f = (into - 30) / 8
            burst = 0.5 - 0.5 * math.cos(f * TAU)
            extra = 0.55 * (f - math.sin(f * TAU) / TAU)
        return 0.16 * self.k[0] * t + 0.55 * n + extra, burst

    def _plot(self, dist, roll, hx, hy, fade, size):
        g = self.g
        np.subtract(self.z0, dist, out=self.z)
        np.mod(self.z, 1.0, out=self.z)
        np.add(self.z, 0.07, out=self.z)  # depth: 0.07 (at the glass) to 1.07
        c, s = math.cos(roll), math.sin(roll)
        np.multiply(self.sx, c, out=self.a)
        np.multiply(self.sy, s, out=self.b)
        np.subtract(self.a, self.b, out=self.a)
        np.divide(self.a, self.z, out=self.a)
        np.multiply(self.a, 0.21 * g.R, out=self.px)
        np.add(self.px, self.cx + hx, out=self.px)
        np.multiply(self.sx, s, out=self.a)
        np.multiply(self.sy, c, out=self.b)
        np.add(self.a, self.b, out=self.a)
        np.divide(self.a, self.z, out=self.a)
        np.multiply(self.a, 0.21 * g.R, out=self.py)
        np.add(self.py, self.cy + hy, out=self.py)
        np.subtract(1.1, self.z, out=self.lev)  # 0 far away, 1 at the glass
        np.multiply(self.lev, self.lev, out=self.lev)
        np.multiply(self.lev, 58 * fade, out=self.lev)
        np.add(self.lev, 1, out=self.lev)
        val = self.lev.astype(self.byte) + self.band
        flat = self._flat(size)
        pad = self.pad.reshape(-1)
        pad[flat] = val
        if size:
            near = self.z < 0.5
            flat = flat[near]
            val = val[near]
            for dy in range(size + 1):
                for dx in range(size + 1):
                    pad[flat + dy * self.stride + dx] = val
        if size:
            close = self.z < 0.2
            flat = self._flat(size)[close]
            val = (self.lev.astype(self.byte) + self.band)[close]
            for dy in range(size + 2):
                for dx in range(size + 2):
                    pad[np.minimum(flat + dy * self.stride + dx, pad.size - 1)] = val

    def frame(self, t):
        g, k = self.g, self.k
        self.pad[:] = 0
        dist, burst = self._travel(t)
        roll = t * self.roll
        hx = 0.16 * g.R * math.sin(t * 0.11 * k[1])  # the heading wanders: the vanishing point moves
        hy = 0.12 * g.R * math.sin(t * 0.09 * k[2] + 1.0)
        reach = 0.0035 + 0.03 * burst  # how far back the streak runs
        for i, fade in ((6, 0.18), (5, 0.26), (4, 0.36), (3, 0.48), (2, 0.62), (1, 0.8)):
            self._plot(dist - reach * i, roll, hx, hy, fade, 0)
        self._plot(dist, roll, hx, hy, 1.0, self.big)
        return self.view


class Fire(Scene):
    """A fire burning up from the bottom edge: tongues that rise, lean, split and die back."""

    name = "fire"

    def setup(self):
        g, rng = self.g, self.rng
        self.buf = np.zeros((g.h + 3, g.w), np.uint16)
        self.acc = np.zeros((g.h + 1, g.w), np.uint16)
        self.spark = np.array([rng.integers(0, 256) for _ in range(40 * g.w)], np.uint16).reshape(40, g.w)
        lump = max(6, round(g.R / 5))
        cols = g.w // lump + 3
        heat_rows = np.array([rng.choice([90, 150, 200, 235, 255, 255]) for _ in range(24 * cols)], np.float32).reshape(24, cols)
        wide = Image.fromarray(heat_rows).resize((cols * lump, 24), Image.BILINEAR)  # how hot the bed is, along its length
        self.bed = np.asarray(wide).astype(np.uint16)
        self.lump = lump
        self.loss = 63  # of 256 kept per row, where 64 would keep it all
        self.lean = rng.choice([-1, 1])
        self.out = np.zeros((g.h, g.w), np.uint8)
        self.last = None
        self.tick = 0
        self.pal = heat(self.colors)
        self.byte = np.uint8  # kept here so frame() names no dtype through the module

    def _step(self):
        b, g = self.buf, self.g
        self.tick += 1
        slide = (self.tick // 3) % self.lump  # the bed of embers creeps sideways
        bed = self.bed[(self.tick // 14) % 24, slide:slide + g.w]
        row = (self.spark[self.tick % 40] < bed).view(self.byte) * np.uint16(255)  # each ember is lit or not
        b[-1] = row
        b[-2] = row
        src = b[1:-1]
        acc = self.acc
        np.copyto(acc, src)
        acc[:, 1:] += src[:, :-1]
        acc[:, 0] += src[:, 0]
        acc[:, :-1] += src[:, 1:]
        acc[:, -1] += src[:, -1]
        acc += b[2:]
        acc *= self.loss
        acc >>= 8  # the mean of the four, less a little: the flame cools as it climbs
        if self.tick % 4 == 0:  # a side wind leans the whole fire
            acc[:-6] = np.roll(acc[:-6], self.lean, axis=1)
        b[:-2] = acc

    def frame(self, t):
        # Fire has history: step forward in fixed 1/20 s ticks up to time t.
        if self.last is None or t < self.last or t - self.last > 5:
            self.last = t - 6.0
            self.tick = 0
            self.buf[:] = 0
        while self.last + 0.05 <= t + 1e-6:
            self.last += 0.05
            self._step()
        np.minimum(self.buf, 255, out=self.buf)
        self.out[:] = self.buf[:self.g.h]
        return self.out


class Drip(Scene):
    """Action painting: long poured lines and splats are drawn on, one after another, over raw canvas, and
    pile up for as long as the scene runs."""

    name = "drip"
    strokes = 16
    parts = 8  # a stroke is laid down in this many pieces
    parts_per_second = 15.0
    primed = 44  # strokes already down at t = 0, so the record is a painting

    def setup(self):
        g, rng = self.g, self.rng
        R = g.R
        self.shapes = []
        for i in range(self.strokes):
            n = int(R * rng.uniform(1.1, 1.9))
            pieces = [Image.new("L", (n, n), 0) for _ in range(self.parts)]
            if i % 5:  # a poured line: a long loop whose width swells where the hand slows
                x, y = rng.uniform(0.2, 0.8) * n, rng.uniform(0.2, 0.8) * n
                a = rng.uniform(0, TAU)
                bend = rng.uniform(-0.25, 0.25)
                steps = 96
                weight = rng.uniform(0.6, 1.5)
                for s in range(steps):
                    bend += rng.uniform(-0.09, 0.09)
                    bend = max(-0.42, min(0.42, bend))
                    a += bend
                    x += math.cos(a) * n * 0.022
                    y += math.sin(a) * n * 0.022
                    wide = weight * R / 150 * (1.0 + 1.6 * abs(bend) / 0.42)
                    if rng.uniform(0, 1) < 0.05:
                        wide *= 2.4  # a bead
                    d = ImageDraw.Draw(pieces[s * self.parts // steps])
                    d.ellipse((x - wide, y - wide, x + wide, y + wide), fill=255)
                    if rng.uniform(0, 1) < 0.10:  # a drop flung off the line
                        ox, oy = x + rng.uniform(-0.06, 0.06) * n, y + rng.uniform(-0.06, 0.06) * n
                        e = rng.uniform(0.3, 0.9) * R / 70
                        d.ellipse((ox - e, oy - e, ox + e, oy + e), fill=255)
            else:  # a splat: a lumpy middle, then its spray
                for j in range(6):
                    e = rng.uniform(0.02, 0.045) * n
                    x, y = n / 2 + rng.uniform(-0.05, 0.05) * n, n / 2 + rng.uniform(-0.05, 0.05) * n
                    ImageDraw.Draw(pieces[0]).ellipse((x - e, y - e, x + e, y + e), fill=255)
                for j in range(26):
                    a, far = rng.uniform(0, TAU), rng.uniform(0.09, 0.44) * n
                    e = rng.uniform(0.004, 0.022) * n * (1.1 - far / n)
                    x, y = n / 2 + math.cos(a) * far, n / 2 + math.sin(a) * far
                    ImageDraw.Draw(pieces[1 + j * (self.parts - 1) // 26]).ellipse((x - e, y - e, x + e, y + e), fill=255)
            self.shapes.append([np.asarray(p) > 110 for p in pieces])
        m = 320  # which stroke, where, which ink, for stroke number k (repeats after m)
        self.plan = [(rng.integers(0, self.strokes), rng.uniform(-0.1, 1.1), rng.uniform(-0.1, 1.1),
                      rng.choice([1, 1, 1, 2, 2, 3, 4, 4, 5])) for _ in range(m)]
        self.canvas = np.zeros((g.h, g.w), np.uint8)
        self.done = None
        c = self.colors
        d = by_light(c)
        # Raw canvas, black and white, and the band's three colors: a neutral ground lets any palette sit well.
        inks = [(196, 174, 138), (16, 14, 16), (248, 244, 232), c[0], d[2] if d[2] != c[0] else d[3], lift(d[1], -0.05)]
        table = np.zeros((256, 3), np.float32)
        table[:len(inks)] = inks
        self.pal = Palette(table)

    def _stamp(self, part):
        g = self.g
        which, fx, fy, ink = self.plan[(part // self.parts) % len(self.plan)]
        shape = self.shapes[which][part % self.parts]
        n = shape.shape[0]
        x0, y0 = int(fx * g.w - n / 2), int(fy * g.h - n / 2)
        xa, ya = max(0, x0), max(0, y0)
        xb, yb = min(g.w, x0 + n), min(g.h, y0 + n)
        if xa < xb and ya < yb:
            np.putmask(self.canvas[ya:yb, xa:xb], shape[ya - y0:yb - y0, xa - x0:xb - x0], np.uint8(ink))

    def frame(self, t):
        want = self.primed * self.parts + int(max(0.0, t) * self.parts_per_second)
        if self.done is None or want < self.done:
            self.canvas[:] = 0
            self.done = 0
        if want - self.done > 6000:
            self.done = want - 6000
        while self.done < want:
            self._stamp(self.done)
            self.done += 1
        return self.canvas


class Storm(_Glow):
    """A thunderstorm: slow clouds, and lightning that forks down, flickers and leaves an afterglow."""

    name = "storm"
    decay = 0.86
    warm = 1.0
    bolts = 10

    def setup(self):
        g, rng = self.g, self.rng
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w].astype(np.float32)
        x = (xx - g.w) / g.R
        y = (yy - g.h) / g.R
        f = rng.uniform(1.4, 2.6, 3)
        self.cloud = (u8(128 + 50 * np.sin(x * f[0] + y * 0.7) + 50 * np.sin(y * f[1] * 1.6 - x * 0.4)
                         + 27 * np.sin(np.hypot(x, y * 2) * f[2])) >> 2) + np.uint8(4)  # 4..67
        self.k = rng.uniform(0.6, 1.4, 2)
        self.paths = []
        for _ in range(self.bolts):
            x0 = rng.uniform(0.15, 0.85) * g.w
            pts = [(x0, -2.0)]
            reach = rng.uniform(0.6, 1.0) * g.h
            steps = 11
            for i in range(1, steps + 1):
                x0 += rng.uniform(-0.085, 0.085) * g.w
                pts.append((x0, reach * i / steps))
            forks = []
            for _ in range(rng.integers(1, 4)):
                at = rng.integers(2, steps - 2)
                bx, by = pts[at]
                lean = rng.choice([-1, 1])
                branch = [(bx, by)]
                for i in range(1, rng.integers(3, 6)):
                    bx += lean * rng.uniform(0.02, 0.07) * g.w
                    by += rng.uniform(0.03, 0.07) * g.h
                    branch.append((bx, by))
                forks.append(branch)
            self.paths.append((pts, forks))
        # When each strike starts (in ticks) and which bolt it is: a plan that repeats after ~2 minutes.
        self.plan, at = {}, 10
        while at < 2400:
            self.plan[at] = rng.integers(0, self.bolts)
            at += rng.integers(20, 70)
        self.flick = (255, 110, 255, 220, 0, 180, 130, 90)  # brightness of the bolt, tick by tick, after it strikes
        self.live = None
        self._begin()
        d = by_light(self.colors)
        low = ok_stops([lift(d[0], -0.06), d[0], lift(d[1], -0.2), lift(d[1], -0.02)], 96)
        high = ok_stops([lift(d[1], -0.05), d[2], d[3], (255, 255, 255)], 160, gamma=0.75)
        self.pal = Palette(np.vstack([low, high]))
        v = np.arange(256)
        self.lit = np.where(v > 6, 96 + (v * 159) // 255, 0).astype(np.uint8)
        self.sky = 0

    def _mark(self, t):
        g = self.g
        line = Image.new("L", (g.w, g.h), 0)
        key = self.tick % 2400
        if key in self.plan:
            self.live = (self.plan[key], self.tick)
        self.sky = 0
        if self.live is not None:
            which, born = self.live
            age = self.tick - born
            if age < 0 or age >= len(self.flick):  # over, or left from before the picture was reset
                self.live = None
            elif self.flick[age]:
                pts, forks = self.paths[which]
                d = ImageDraw.Draw(line)
                v = self.flick[age]
                d.line(pts, fill=v * 5 // 8, width=self.pen + 4, joint="curve")
                for branch in forks:
                    d.line(branch, fill=v // 2, width=self.pen + 1)
                line = line.filter(ImageFilter.BoxBlur(self.pen + 1))  # the halo
                d = ImageDraw.Draw(line)
                d.line(pts, fill=v, width=self.pen + 1, joint="curve")  # the white-hot core
                for branch in forks:
                    d.line(branch, fill=v * 3 // 4, width=self.pen)
                self.sky = v // 9  # the whole sky lifts for an instant
        return line

    def frame(self, t):
        g = self.g
        bolt = self.lit[super().frame(t)]
        a = int(g.h / 2 * (1 + math.sin(t * 0.07 * self.k[0])))
        b = int(g.w / 2 * (1 + math.cos(t * 0.05 * self.k[1])))
        cloud = self.cloud[a:a + g.h, b:b + g.w] + np.uint8(self.sky)
        return np.maximum(cloud, bolt)


class Aurora(Scene):
    """Northern lights: curtains of light that fold and drift over a dark line of pines."""

    name = "aurora"

    def setup(self):
        g, rng = self.g, self.rng
        self.f = rng.uniform(1.4, 2.4, 2)
        self.k = rng.uniform(0.7, 1.3, 4)
        self.col = phase(g.x * self.f[0] * 3.4)  # where along the curtain
        self.fold = phase(g.y * 2.4 + g.x * 0.9)  # the curtain hangs in folds
        self.rays = u8(22 + 14 * np.sin(g.x * g.R * 0.9) + 8 * np.sin(g.x * g.R * 2.3))  # fine upright rays, 0..44
        self.s1 = sin_lut(40)
        self.s2 = sin_lut(22)
        v = np.arange(256)
        ridge = (0.5 + 0.5 * np.cos(v * TAU / 256)) ** 3.0  # bright where the curtain is, dark between
        self.ridge = (ridge * 190 + 10).astype(np.uint8)
        top = np.clip((g.y * g.R / g.h + 0.5), 0, 1)  # 0 at the top of the picture, 1 at the bottom
        low = np.clip(top * 1.15 - 0.05, 0, 1) ** 1.3 * 235  # the light thins out toward the ground
        self.fall = np.clip(low + 44, 0, 250).astype(np.uint8)  # 44 takes the rays back out of the dark sky
        ground = np.zeros((g.h, g.w), bool)
        hills = g.h * 0.90 - 0.03 * g.h * np.sin(np.arange(g.w) / g.w * TAU * rng.uniform(0.6, 1.4))
        peak = np.full(g.w, float(g.h))
        x = 0.0
        while x < g.w:  # pines
            tall = rng.uniform(0.05, 0.15) * g.h
            wide = tall * rng.uniform(0.28, 0.4)
            xs = np.arange(g.w)
            tree = hills - tall * np.clip(1 - np.abs(xs - x) / wide, 0, 1)
            peak = np.minimum(peak, tree)
            x += rng.uniform(0.3, 1.1) * wide * 2
        ground |= np.arange(g.h)[:, None] >= np.minimum(hills, peak)[None, :]
        self.sky = np.where(ground, 0, 255).astype(np.uint8)
        d = by_light(self.colors)
        lead = self.colors[0]
        self.pal = Palette(ok_stops([(0, 0, 0), lift(d[0], -0.04), lift(lead, -0.3), lead, lift(lead, 0.18), lift(self.colors[1], 0.2)], gamma=0.8))

    def frame(self, t):
        k = self.k
        where = self.col + self.s1[self.fold + np.uint8(time_phase(t, 0.23 * k[0]))]
        where = where + self.s2[self.fold - np.uint8(time_phase(t, 0.37 * k[1]))] + np.uint8(int(t * 5 * k[2]) & 255)
        light = self.ridge[where] + self.rays
        light = np.maximum(light, self.fall) - self.fall  # brightest high up, gone by the ground
        return (light + np.uint8(6)) & self.sky


class Fuse(_Glow, _Points):
    """Fireworks: a rocket climbs, bursts into a shell of sparks that arc, fall and fade; then the next."""

    name = "fuse"
    decay = 0.90
    sparks = 120
    every = 1.2  # seconds between launches

    def setup(self):
        g, rng = self.g, self.rng
        self.shells = []
        for _ in range(16):
            n = self.sparks
            ang = rng.uniform(0, TAU, n)
            speed = rng.uniform(0.35, 1.0, n) * rng.uniform(0.32, 0.55)
            if rng.uniform(0, 1) < 0.25:
                speed = np.full(n, rng.uniform(0.32, 0.46))  # a clean ring
            self.shells.append((rng.uniform(-0.7, 0.7), rng.uniform(-0.45, 0.0), np.cos(ang) * speed,
                                np.sin(ang) * speed, rng.integers(0, 4) * 64, rng.uniform(2.0, 2.8)))
        self._begin()
        self._points_setup(self.sparks, margin=3)
        self.fade = [(i & 0xC0) | int((i & 63) * self.decay) for i in range(256)]  # a spark keeps its color as it dims
        self.pal = tints(self.colors)

    def _mark(self, t):
        g = self.g
        self.pad[:] = 0
        pad = self.pad.reshape(-1)
        first = int(max(0.0, t) // self.every)
        for n in (first - 2, first - 1, first):
            if n < 0:
                continue
            cx, cy, vx, vy, band, life = self.shells[n % len(self.shells)]
            age = t - n * self.every
            rise = 0.75
            if age < rise:  # the rocket: one spark climbing from the bottom edge
                f = age / rise
                self.px[:] = self.cx + cx * g.R + 0.04 * g.R * math.sin(age * 20)
                self.py[:] = (g.h - 1) + (self.cy + cy * g.R - (g.h - 1)) * (1 - (1 - f) ** 2)
                pad[self._flat(1)[:1]] = np.uint8(192 + 50)
                continue
            age -= rise
            if age > life:
                continue
            level = int(63 * max(0.0, 1 - age / life) ** 0.6)
            val = np.uint8(band + level)
            for back in (0.0, 0.017, 0.034):  # three plots a tick, so a fast spark leaves a line and not dots
                a = max(0.0, age - back)
                reach = (1 - math.exp(-2.6 * a)) / 2.6 * 3.0  # fast out, then drag slows it
                np.multiply(vx, reach * g.R, out=self.px)
                np.add(self.px, self.cx + cx * g.R, out=self.px)
                np.multiply(vy, reach * g.R, out=self.py)
                np.add(self.py, self.cy + cy * g.R + 0.11 * g.R * a * a, out=self.py)  # and gravity
                flat = self._flat(1)
                pad[flat] = val
                if back == 0.0:  # the head of the spark is a 2 x 2 dot
                    pad[flat + 1] = val
                    pad[flat + self.stride] = val
                    pad[flat + self.stride + 1] = val
        return Image.fromarray(self.view)


class Lino(_Drift):
    """Linocut: bold black lines cut along slow contours, swelling and thinning like an engraver's, over two
    flat inks on paper, with the flecks of a hand-pulled print."""

    name = "lino"
    freq = (1.5, 2.6)
    speed = 0.5

    def setup(self):
        self._fields()
        g = self.g
        v = np.arange(256)
        # The field's top two bits are the ink zone; a key line runs along every zone edge.
        self.zone = np.array([0, 1, 0, 2], np.uint8)[v >> 6]
        self.key = (v & 63) < 5
        yy, xx = np.mgrid[0:g.h, 0:g.w]
        noise = (xx * 73856093) ^ (yy * 19349663) ^ ((xx * yy) * 83492791)
        self.fleck = (noise % 97) < 4  # paper showing through the ink
        self.wide = np.clip(84 + (v.astype(int) - 128) * 0.9, 36, 176).astype(np.uint8)  # line weight from tone
        c = self.colors
        paper, black = (244, 236, 214), (14, 12, 16)
        inks = [paper, c[0], c[1], black, black, c[1], c[0], paper]  # 4-7: the same print with its inks swapped
        table = np.zeros((256, 3), np.float32)
        table[:8] = inks
        self.pal = Palette(table)

    def frame(self, t):
        f = self._win(0, t, self.f1) + self._win(1, t, self.f2) + np.uint8(int(t * 3) & 255)
        tone = self._win(2, t, self.f3) + self._win(3, t, self.f2)
        out = self.zone[f]
        np.putmask(out, self.fleck, np.uint8(0))
        cut = (f * np.uint8(7)) < self.wide[tone]  # seven lines to each turn of the field, weight set by tone
        np.putmask(out, cut | self.key[f], np.uint8(3))
        return out


class Rings(_Roto):
    """A field of ring donuts that drifts, turns and breathes."""

    name = "rings"

    def _tile(self, n):
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
        d = np.hypot((xx + .5) / n - .5, (yy + .5) / n - .5)
        ring = np.clip(1 - np.abs(d - 0.27) / 0.105, 0, 1)
        return np.clip(np.clip(ring * 2.4, 0, 1) * 255, 0, 255).astype(np.uint8)

    def setup(self):
        super().setup()
        c = self.colors
        self.pal = Palette(ok_stops([c[0], c[0], c[2], c[1], c[1]]))  # field, a light rim, the ring


class Scales(_Roto):
    """Reptile skin: rows of overlapping scales that slide and turn."""

    name = "scales"
    cells = 1.5
    turn = 0.05

    def _tile(self, n):
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
        x = (xx + .5) / n
        y = (yy + .5) / n
        val = np.ones((n, n), np.float32)
        for row in range(4, -3, -1):
            cy = row * 0.5 - 0.25
            for col in range(-1, 4):
                cx = col * 0.5 + (0.25 if row % 2 else 0.0)
                d = np.hypot(x - cx, (y - cy) * 0.8) / 0.40
                val = np.where(d < 1.0, d, val)
        return np.clip(val ** 1.3 * 255, 0, 255).astype(np.uint8)

    def setup(self):
        super().setup()
        d = by_light(self.colors)
        self.pal = Palette(ok_stops([d[2], d[3], d[3], d[3], lift(d[3], -0.22), lift(d[3], -0.3), d[0]]))


class TieDye(Scene):
    """A spiral tie-dye: bands of dye wound from the middle, pleated and bled, with white where the ties held."""

    name = "tiedye"

    def setup(self):
        g, rng = self.g, self.rng
        self.arms = rng.choice([2, 3, 3, 4])
        wind = rng.uniform(1.6, 2.6) * rng.choice([-1, 1])
        # Bleed: coarse random blotches, smoothed, so each band's edge wanders like dye in cloth.
        coarse = np.array([rng.uniform(-1, 1) for _ in range(12 * 12)], np.float32).reshape(12, 12)
        blot = np.asarray(Image.fromarray(coarse).resize((g.w, g.h), Image.BICUBIC))
        pleat = 0.05 * np.sin(g.th * 46 + blot * 3.0) * np.clip(g.r * 1.4, 0, 1)  # the folds, fanning from the middle
        self.base = u8((self.arms * g.th / TAU + wind * np.sqrt(g.r + 0.02) + 0.09 * blot + pleat) * 256)
        self.a1 = phase(3 * g.th + 5 * g.r)
        self.s1 = sin_lut(0.07 * 256)
        self.p1 = rng.uniform(0, TAU)
        c = self.colors
        d = by_light(c)
        white = (250, 246, 236)
        dyes = [c[0], c[1], c[2], lift(d[0], 0.22)]
        ramp = ok_ramp(dyes, 256, plateau=0.25)
        pos = (np.arange(256) / 256.0 * len(dyes)) % 1.0
        vein = np.clip(1 - np.abs(pos - 0.62) / 0.07, 0, 1)[:, None] ** 1.5  # a thin white line where two dyes meet
        self.pal = Palette(ramp * (1 - vein * 0.85) + np.array(white) * vein * 0.85)

    def frame(self, t):
        ph = (int(self.p1 * 256 / TAU) + time_phase(t, 0.4)) & 255
        return self.base + self.s1[self.a1 + np.uint8(ph)] - np.uint8(int(t * 9) & 255)


class Fuzz(Scene):
    """Op-art: two sets of fine rings whose centers wander, so broad moire petals bloom and slide between them."""

    name = "fuzz"

    def setup(self):
        g, rng = self.g, self.rng
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w].astype(np.float32)
        d = np.hypot((xx - g.w) / g.R, (yy - g.h) / g.R)
        self.d = u8(d * rng.uniform(5.5, 7.0) * 256)  # a ring every seventh of a unit or so
        self.k = rng.uniform(0.6, 1.4, 4)
        self.ph = rng.uniform(0, TAU, 4)
        c = self.colors
        dk = by_light(c)[0]
        self.pal = flats([c[0], dk, c[1], dk, c[2], dk], plateau=0.55)

    def frame(self, t):
        g, k, p = self.g, self.k, self.ph
        out = np.uint8(int(-t * 14) & 255)
        a = t * 0.11 * k[0] + p[0]
        far = (0.16 + 0.07 * math.sin(t * 0.07 * k[1] + p[1])) * g.R  # each center's distance from the middle
        for i in range(2):
            b = a + (math.pi + 0.5 * math.sin(t * 0.05 * k[2])) * i  # the second sits across from the first
            oy = int(g.h / 2 + far * math.sin(b))
            ox = int(g.w / 2 + far * math.cos(b))
            ring = self.d[oy:oy + g.h, ox:ox + g.w]
            out = out + (ring >> 1 if i == 0 else np.uint8(255) - (ring >> 1))
        return out


class _Wallpaper(Scene):
    """A sheet of the band's own motifs, drifting. The motifs are the show's band's wallpaper sprites; a band with
    none gets the sprites of the scene's own set (`art`), and with none at all the sheet is ground and dots."""

    art = ""
    ground = (244, 230, 196)
    dots = (214, 44, 40)
    cell = (62, 56)
    drift = (6.0, 3.5)  # pixels a second

    def setup(self):
        from timemachine.ui import artpack  # here, so importing this module reads no art

        g, rng = self.g, self.rng
        motifs = artpack.wallpaper_motifs(self.collection, self.art)
        cw, ch = self.cell
        cols = 2
        rows = max(2, 2 * ((len(motifs) + 1) // 2))
        tile = Image.new("RGB", (cw * cols, ch * rows), self.ground)
        d = ImageDraw.Draw(tile)
        k = 0
        for r in range(rows):
            for col in range(cols):
                cx = col * cw + cw // 2 + (cw // 2 if r % 2 else 0)
                cy = r * ch + ch // 2
                x, y = (cx + cw // 2) % tile.width, (cy + ch // 2) % tile.height  # a small mark between the motifs
                for wx in (-tile.width, 0, tile.width):  # a dot on an edge is whole on the far side too
                    for wy in (-tile.height, 0, tile.height):
                        d.ellipse((x + wx - 2, y + wy - 2, x + wx + 2, y + wy + 2), fill=self.dots)
                if motifs:
                    m = motifs[k % len(motifs)]
                    k += 1
                    for wx in (-tile.width, 0, tile.width):  # wrap round the tile's edges
                        for wy in (-tile.height, 0, tile.height):
                            tile.paste(m, (cx - m.width // 2 + wx, cy - m.height // 2 + wy), m)
        q = tile.quantize(255, method=Image.MEDIANCUT, dither=Image.NONE)
        table = np.zeros((256, 3), np.float32)
        flat = np.array(q.getpalette()[:768], np.float32).reshape(-1, 3)
        table[:len(flat)] = flat
        self.pal = Palette(table)
        idx = np.asarray(q, np.uint8)
        self.th, self.tw = idx.shape
        self.big = np.tile(idx, (g.h // self.th + 2, g.w // self.tw + 2))
        self.k = rng.uniform(0.8, 1.2, 2)
        self.dir = rng.choice([-1, 1])

    def frame(self, t):
        g = self.g
        ox = int(t * self.drift[0] * self.k[0] + 5 * math.sin(t * 0.3)) % self.tw
        oy = int(self.dir * t * self.drift[1] * self.k[1] + 4 * math.sin(t * 0.23)) % self.th
        return self.big[oy:oy + g.h, ox:ox + g.w]


class Flash(_Wallpaper):
    """A sheet of tattoo flash, drifting by."""

    name = "flash"
    art = "BillyStrings"


class Roses(_Wallpaper):
    """Roses, bolts and turtles on midnight blue."""

    name = "roses"
    art = "GratefulDead"
    ground = (16, 18, 74)
    dots = (255, 236, 214)


class Dvd(Scene, _Points):
    """The bouncing-logo screensaver, with the wish granted: the band's mark drifts round the screen, changes
    color on every wall, and every few bounces lands dead in a corner, which goes off like a firework.

    The path is planned in setup(): at each wall the mark either reflects as usual or, when a corner lies ahead
    at a natural-looking angle, is aimed straight at it. Nothing is kept between frames."""

    name = "dvd"
    speed = 30.0  # pixels a second on the full screen
    legs = 500
    aim = 0.8  # chance of taking a corner when one is on offer
    sparks = 70

    def _icon(self, box_w, box_h):
        """The mark as a bool mask: the band's icon from its art pack, else a little record."""
        from timemachine.ui import artpack  # here, so importing this module reads no art

        mask = artpack.icon_mask(self.collection, box_w, box_h)
        if mask is not None:
            return mask
        r = box_h / 2.0
        yy, xx = np.mgrid[0:box_h, 0:box_h]
        d = np.hypot(xx + .5 - r, yy + .5 - r) / r
        return (d < 1.0) & ~((d > 0.36) & (d < 0.44)) & ~((d > 0.66) & (d < 0.71)) & (d > 0.1)

    def setup(self):
        g, rng = self.g, self.rng
        k = g.R / 80.0
        self.icon = self._icon(round(46 * k), round(30 * k))  # shared and read-only when it comes from a pack
        ih, iw = self.icon.shape
        bar = round(3 * g.h / 128.0)  # the progress bar is the floor
        W, H = float(g.w - iw), float(g.h - bar - ih)
        v = self.speed * k
        # The plan: one row per leg (start time, x0, y0, x1, y1), and the corner hits.
        x, y = W * rng.uniform(0.3, 0.7), H * rng.uniform(0.3, 0.7)
        sx, sy = rng.choice([-1, 1]), rng.choice([-1, 1])
        ang = math.radians(45)
        t, since, last_hit = 0.0, 9, 0.0
        self.t0, self.leg, self.hits = [], [], []
        for n in range(self.legs):
            dx, dy = sx * math.cos(ang), sy * math.sin(ang)
            tx = ((W - x) if sx > 0 else x) / abs(dx)
            ty = ((H - y) if sy > 0 else y) / abs(dy)
            run = min(tx, ty)
            nx, ny = x + dx * run, y + dy * run
            corner = abs(tx - ty) < 1e-6
            self.t0.append(t)
            self.leg.append((x, y, nx, ny))
            t += run / v
            x, y = min(W, max(0.0, nx)), min(H, max(0.0, ny))
            if corner:
                self.hits.append((t, 0 if x < 1 else 1, 0 if y < 1 else 1, n % 4))
                sx, sy, since, last_hit = -sx, -sy, 0, t
                ang = math.radians(rng.uniform(36, 54))  # leave the corner on a fresh line
                continue
            if tx < ty:
                sx = -sx
            else:
                sy = -sy
            since += 1
            cx, cy = (W if sx > 0 else 0.0), (H if sy > 0 else 0.0)  # the corner ahead
            want = math.atan2(abs(cy - y), abs(cx - x))
            far = math.hypot(cx - x, cy - y)
            overdue = t - last_hit > 14  # a long while without one: accept a steeper or shallower line
            low, high = (14, 76) if overdue else (24, 66)
            if (since >= 1 and math.radians(low) < want < math.radians(high) and far > 50 * k
                    and (overdue or rng.uniform(0, 1) < self.aim)):
                ang = want  # dead on
            else:
                ang = math.radians(45 + rng.uniform(-6, 6))
        self.total = t
        self._points_setup(self.sparks, margin=4)
        a = np.array([rng.uniform(0.06, math.pi / 2 - 0.06) for _ in range(self.sparks)])
        sp = np.array([rng.uniform(0.35, 1.0) for _ in range(self.sparks)]) * 1.15 * g.R
        self.vx, self.vy = np.cos(a) * sp, np.sin(a) * sp
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w]
        self.dist = np.clip(np.hypot(xx - g.w, yy - g.h) / k, 0, 255).astype(np.uint8)  # full-screen pixels from a corner
        self.mark = max(2, round(7 * k))
        self.pal = tints(self.colors)
        self.play_h = g.h - bar

    def _where(self, t):
        t = t % self.total
        i = bisect.bisect_right(self.t0, t) - 1
        x0, y0, x1, y1 = self.leg[i]
        end = self.t0[i + 1] if i + 1 < len(self.t0) else self.total
        f = (t - self.t0[i]) / max(1e-9, end - self.t0[i])
        last = None
        j = bisect.bisect_right(self.hits, (t, 9, 9, 9)) - 1
        if j >= 0:
            last = self.hits[j]
        return x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, i % 4, last

    def frame(self, t):
        g = self.g
        x, y, band, last = self._where(max(0.0, t))
        since = (max(0.0, t) % self.total - last[0]) if last else 99.0
        view = self.view
        self.pad[:] = 0
        if since < 1.6:  # a corner was just hit: the room flashes, rings and sparks leave that corner
            _, right, low, hue = last
            base = np.uint8(hue * 64)
            glow = int(15 * math.exp(-since * 3.6))  # a tint, not a strobe
            if glow:
                view[:] = base + np.uint8(glow)
            cx = g.w - 1 if right else 0
            cy = self.play_h - 1 if low else 0
            d = self.dist[g.h - cy:2 * g.h - cy, g.w - cx:2 * g.w - cx]
            for lag in (0.0, 0.22, 0.44):
                age = since - lag
                if 0 < age < 1.1:
                    r = age * 150
                    if r < 250:
                        ring = (d >= np.uint8(r)) & (d < np.uint8(min(255, r + 5 - 3 * age)))
                        np.putmask(view, ring, base + np.uint8(int(60 * (1 - age / 1.1))))
            level = int(63 * max(0.0, 1 - since / 1.6) ** 0.7)
            if level > 2:
                pad = self.pad.reshape(-1)
                for back in (0.0, 0.02, 0.04):
                    a = max(0.0, since - back)
                    reach = (1 - math.exp(-2.2 * a)) / 2.2
                    np.multiply(self.vx, (-1 if right else 1) * reach, out=self.px)
                    np.add(self.px, cx, out=self.px)
                    np.multiply(self.vy, (-1 if low else 1) * reach, out=self.py)
                    np.add(self.py, cy + (0.25 * g.R * a * a if not low else -0.05 * g.R * a), out=self.py)
                    flat = self._flat(1)
                    val = np.uint8(((hue + 1) % 4) * 64 + level)
                    pad[flat] = val
                    pad[flat + 1] = val
        m = self.mark  # the four pockets: small corner marks, lit when theirs was the last hit
        for right in (0, 1):
            for low in (0, 1):
                lit = last is not None and since < 3.0 and (last[1], last[2]) == (right, low)
                val = np.uint8((last[3] * 64 + 50) if lit else 12)
                xs = slice(g.w - m, g.w) if right else slice(0, m)
                ys = slice(self.play_h - m, self.play_h) if low else slice(0, m)
                view[self.play_h - 1 if low else 0, xs] = val
                view[ys, g.w - 1 if right else 0] = val
        ix, iy = int(round(x)), int(round(y))
        ih, iw = self.icon.shape
        hot = last is not None and since < 0.3
        np.putmask(view[iy:iy + ih, ix:ix + iw], self.icon, np.uint8((last[3] if hot else band) * 64 + (63 if hot else 46)))
        return view


SCENES = {
    c.name: c
    for c in (
        Swirl, Sunburst, Plasma, Oil, Kaleido, Nonagon, Ripple, Tunnel, Trails,
        Liquid, Milk, Scope, Stars, Fire, Drip, Storm, Aurora, Dvd,
        Lino, Rings, Scales, Fuzz, TieDye, Roses, Flash, Strings, Infinity, Fuse,
    )
}
GENERAL = [
    "swirl", "sunburst", "plasma", "oil", "kaleido", "ripple", "tunnel", "trails",
    "liquid", "milk", "scope", "stars", "fire", "drip", "storm", "aurora", "dvd",
]
# Names an owner may write in ui.json that only the paper look draws. Today's look skips them.
PAPER_ONLY = ("rose", "art", "dish", "drive", "sea", "works", "feathers", "rays", "donuts", "bounce")

# Which scenes each band draws from, first = most typical. Unknown bands use GENERAL.
BAND_SCENES = {
    "GratefulDead": ["tiedye", "roses", "storm", "liquid", "swirl", "trails", "drip", "dvd"],
    "DeadAndCompany": ["swirl", "oil", "ripple", "sunburst"],
    "JoeRussosAlmostDead": ["ripple", "swirl", "plasma", "trails"],
    "DarkStarOrchestra": ["oil", "swirl", "kaleido", "sunburst"],
    "KingGizzardAndTheLizardWizard": ["nonagon", "scales", "fuzz", "storm", "fire", "tunnel", "infinity", "milk", "dvd"],
    "BillyStrings": ["flash", "sunburst", "strings", "liquid", "trails", "scope", "dvd"],
    "WidespreadPanic": ["fuse", "liquid", "fire", "plasma", "drip", "sunburst", "aurora", "dvd"],
    "Phish": ["rings", "lino", "liquid", "aurora", "plasma", "stars", "drip", "dvd"],
}

# What a band's 3-minute melts draw from once a track has run 9 minutes; bands not listed use DEEP.
DEEP = ["tunnel", "stars", "milk", "scope"]
BAND_DEEP = {
    "GratefulDead": ["stars", "milk", "trails"],
    "KingGizzardAndTheLizardWizard": ["tunnel", "milk", "infinity"],
    "Phish": ["stars", "aurora", "milk"],
    "BillyStrings": ["strings", "scope", "stars"],
    "WidespreadPanic": ["fire", "milk", "stars"],
}

# Scenes that are mostly black, only make sense upright, or (drip) are a picture still being made. They run in
# ambient but are never a show's home scene, so no show gets a near-black, lopsided or half-empty record.
NOT_HOME = ("scope", "infinity", "strings", "stars", "fire", "fuse", "storm", "aurora", "drip", "dvd")

# Track-title words that ask for a scene, checked in order; a word may be a phrase.
CUES = [
    (("dark star", "space", "star", "stars", "cosmic", "moon", "galaxy", "planet", "mars"), "stars"),
    (("lightning", "thunder", "storm", "rain", "hurricane", "tempest", "bolt"), "storm"),
    (("fire", "flame", "burn", "burning", "dragon", "hell", "inferno", "smoke"), "fire"),
    (("rose", "roses", "rosalie", "scarlet", "sugar magnolia", "magnolia", "bloom"), "roses"),
    (("sun", "sunshine", "sunrise", "daylight", "morning", "dawn"), "sunburst"),
    (("river", "water", "waves", "wave", "ocean", "sea", "lake", "flood", "tide"), "ripple"),
    (("wheel", "eyes", "mirror", "nonagon", "kaleidoscope", "prism"), "kaleido"),
    (("drums", "tunnel", "train", "truckin", "road", "highway", "run"), "tunnel"),
    (("wine", "oil", "honey", "slime", "ooze", "lava", "jelly"), "liquid"),
    (("north", "northern", "aurora", "sky", "steam", "wind"), "aurora"),
]


def band_scenes(collection, overrides=None):
    """The scene names a band draws from: its override, else its table entry, else GENERAL.

    Always a new list, so a caller can rotate or slice it without touching the tables or the overrides. Names of
    PAPER_ONLY in an override are skipped, and an override with no other name counts as none. No other name is
    checked here; make_scene raises KeyError for one that does not exist. With overrides=None the ones set by
    theme.set_overrides are used (viz.show_scenes passes None through).
    """
    if overrides is None:
        # Imported here because theme imports viz, and this module should need only viz at its top.
        from timemachine.ui import theme

        overrides = theme.overrides()
    # Same rule as theme.band: a field that is None or empty keeps its normal value.
    chosen = (overrides or {}).get(collection, {}).get("scenes")
    chosen = [name for name in chosen or () if name not in PAPER_ONLY]
    return chosen or list(BAND_SCENES.get(collection, GENERAL))


def cue_words(text):
    """Lower case, anything but letters and digits as single spaces: the form a title and a cue word are compared in."""
    return " ".join("".join(ch if ch.isalnum() else " " for ch in (text or "").lower()).split())


def cue_for(title, cues=None):
    """The scene a track title asks for, or None. The owner's cues are tried first, then CUES.

    A word matches only whole: "rose" is not found in "rosebud". A row whose scene is in PAPER_ONLY is skipped, so
    a later row can still answer.
    """
    text = " " + cue_words(title) + " "
    for rows in (cues or (), CUES):
        for words, scene in rows:
            if scene in PAPER_ONLY:
                continue
            for word in words:
                key = cue_words(word)
                # An empty key would match the padding of any title.
                if key and " " + key + " " in text:
                    return scene
    return None


def next_scene(names, step, n, N, title, elapsed_s, collection, cues=None):
    """The scene for this step of a show's ambient run; `names` is viz.show_scenes for the show.

    In order: step 0 is the home scene; the last track of the show comes home; a new track whose title holds a cue
    word goes to that scene; a track past 9 minutes takes its 3-minute melts from the band's deep list; otherwise the
    next name on the list.
    """
    if step == 0:
        return names[0]
    if N > 1 and n == N and elapsed_s < 180:
        return names[0]
    if elapsed_s < 180:
        cued = cue_for(title, cues)
        if cued in SCENES:
            return cued
    if elapsed_s >= 540:
        deep = BAND_DEEP.get(collection, DEEP)
        return deep[int(elapsed_s // 180) % len(deep)]
    return names[step % len(names)]


def other_scene(names, current, step):
    """The first name after `current` on the list, wrapping, that differs from it; None if there is no other name."""
    if current not in names:
        return names[step % len(names)] if names else None
    i = names.index(current)
    for k in range(1, len(names)):
        name = names[(i + k) % len(names)]
        if name != current:
            return name
    return None
