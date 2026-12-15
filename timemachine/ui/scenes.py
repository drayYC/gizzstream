"""The nine art scenes of the visualizer and the table of which scenes each band draws from.

A scene builds its tables once in setup() and returns a uint8 (h, w) index image from frame(t). Writing a new one:
subclass viz.Scene, draw random numbers only in setup() (their order fixes every later value), make no float array
in frame() (write into buffers made in setup() instead), and register the class in SCENES.
"""
import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from timemachine.ui.viz import TAU, Palette, Scene, phase, sin_lut, time_phase, u8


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


SCENES = {c.name: c for c in (Swirl, Sunburst, Plasma, Oil, Kaleido, Nonagon, Ripple, Tunnel, Trails)}
GENERAL = ["swirl", "sunburst", "plasma", "oil", "kaleido", "ripple", "tunnel", "trails"]

# Which scenes each band draws from, first = most typical. Unknown bands use GENERAL.
BAND_SCENES = {
    "GratefulDead": ["swirl", "trails", "oil", "sunburst"],
    "DeadAndCompany": ["swirl", "oil", "ripple", "sunburst"],
    "JoeRussosAlmostDead": ["ripple", "swirl", "plasma", "trails"],
    "DarkStarOrchestra": ["oil", "swirl", "kaleido", "sunburst"],
    "KingGizzardAndTheLizardWizard": ["nonagon", "tunnel", "plasma", "ripple"],
    "BillyStrings": ["sunburst", "ripple", "swirl", "trails"],
    "WidespreadPanic": ["oil", "plasma", "swirl", "sunburst"],
    "Phish": ["ripple", "kaleido", "plasma", "tunnel"],
}


def band_scenes(collection, overrides=None):
    """The scene names a band draws from: its override, else its table entry, else GENERAL.

    Always a new list, so a caller can rotate or slice it without touching the tables or the overrides. A scene
    name in an override is not checked here; make_scene raises KeyError for one that does not exist. With
    overrides=None the ones set by theme.set_overrides are used (viz.show_scenes passes None through).
    """
    if overrides is None:
        # Imported here because theme imports viz, and this module should need only viz at its top.
        from timemachine.ui import theme

        overrides = theme.overrides()
    # Same rule as theme.band: a field that is None or empty keeps its normal value.
    chosen = (overrides or {}).get(collection, {}).get("scenes")
    if chosen is None or len(chosen) == 0:
        chosen = BAND_SCENES.get(collection, GENERAL)
    return list(chosen)
