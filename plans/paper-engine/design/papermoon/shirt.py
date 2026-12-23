"""Tie-dye in cut paper. A fold decides everything: where the dye runs (across), and where the cloth was pleated (along). Color bands
follow the first, and every pleat pulls their edges out into a point, as it does in cloth."""

import math

import numpy as np

from .core import dim, H, hue_of, lch, Rand, TAU, to_lab, W, XX, YY
from .sheets import against, Inks, inks_of, sides, slope


def _rand(r, n, lo, hi):
    return np.array([r.u(lo, hi) for _ in range(n)], np.float32)


class Fold:
    """across: how far the dye had to run to get here, in bands. pleat: which pleat, counting along. deep: how far a pleat pulls the edge.
    ring: how many pleats go once round, where an angle comes full circle (0: it never does). turn: how many bands it jumps by there."""

    def __init__(self, across, pleat, deep, ring=0, turn=0, flow=1.0, spin=0.0, knot=None):
        self.across, self.pleat, self.deep = (np.asarray(a, np.float32) for a in (across, pleat, deep))
        self.ring, self.turn, self.flow, self.spin = ring, turn, flow, spin
        self.knot = None if knot is None else np.asarray(knot, np.int32)  # which knot a point belongs to, where there are several


def _polar(cx=W / 2, cy=H / 2):
    dx, dy = XX - cx, YY - cy
    return np.hypot(dx, dy) + 0.01, np.arctan2(dy, dx)


def fold_mandala(r, n):
    """Folded into a wedge like a paper snowflake: rings that are pulled into petals and points, the same in every wedge."""
    d, th = _polar()
    a = np.abs(((th / TAU * n) % 1) - 0.5) * 2  # 0 in the middle of a wedge, 1 on its fold
    petal = r.u(6, 11) * (1 - a ** r.u(1.2, 2.2)) + r.u(-3, 3) * np.cos(a * math.pi * 2)
    return Fold((d - petal * np.clip(d / 30, 0, 1.25)) / 15.0, a * r.u(2.6, 3.6) + d / 60, 0.62 * np.clip(d / 34, 0, 1.3), spin=0.22)


def fold_v(r, n):
    """The deep V: folded down the middle, tied in slanting lines."""
    x = np.abs(XX - W / 2 + 0.5)
    k = r.u(0.85, 1.15)
    along = (x - YY * k) / math.hypot(1, k)
    return Fold(
        (YY + x * k - 20) / math.hypot(1, k) / 12.5 + 9, along / 8.6 + 40, np.full((H, W), 0.72) * np.clip(0.55 + x / 40, 0, 1), spin=-0.35
    )


def fold_spider(r, n):
    """Many small knots, each its own web: circles that grow until they meet."""
    pts = [
        (r.u(22, 50), r.u(20, 44), 1.05),
        (r.u(104, 138), r.u(12, 38), 0.85),
        (r.u(10, 40), r.u(92, 118), 0.85),
        (r.u(78, 100), r.u(62, 86), 1.25),
        (r.u(134, 154), r.u(92, 118), 0.9),
    ]
    ds = np.stack([_polar(cx, cy)[0] / k for cx, cy, k in pts])
    ts = np.stack([_polar(cx, cy)[1] for cx, cy, k in pts])
    who = ds.argmin(0)
    two = np.sort(ds, 0)
    best, th = two[0], np.take_along_axis(ts, who[None], 0)[0]
    edge = np.clip((two[1] - two[0]) / 9, 0, 1)  # the pleats go flat where two webs meet
    return Fold(best / 9.4, (th / TAU + 0.5) * 14, 0.50 * np.clip(best / 13, 0, 1.2) * edge, ring=14, spin=0.45, knot=who)


def fold_geode(r, n):
    """Tied round a stone: thin bands of agate, then crystals that point inward."""
    d, th = _polar(W / 2 + r.u(-8, 8), H / 2 + r.u(-5, 5))
    p = [r.u(0, TAU) for _ in range(5)]
    wob = 1 + 0.17 * np.sin(2 * th + p[0]) + 0.11 * np.sin(3 * th + p[1]) + 0.06 * np.sin(5 * th + p[2]) + 0.03 * np.sin(9 * th + p[3])
    q = d / wob
    sharp = np.clip(1 - np.abs(q - 30) / 24, 0, 1)
    return Fold(q / 11.0, (th / TAU + 0.5) * 24, 0.10 + 1.15 * sharp**1.4, ring=24, spin=0.30)


def fold_blocks(r, n):
    """Folded into triangles between two blocks: stars that repeat across the cloth."""
    s = 74.0
    a = math.radians(r.u(-9, 9))
    x, y = (XX - W / 2) * math.cos(a) - (YY - H / 2) * math.sin(a), (YY - H / 2) * math.cos(a) + (XX - W / 2) * math.sin(a)
    q, w = x / s, y / (s * math.sqrt(3))  # the nearest middle of a hexagon
    a1, a2 = (q - np.round(q), w - np.round(w)), (q - 0.5 - np.round(q - 0.5), w - 0.5 - np.round(w - 0.5))
    first = a1[0] ** 2 + 3 * a1[1] ** 2 < a2[0] ** 2 + 3 * a2[1] ** 2
    hx, hy = np.where(first, a1[0], a2[0]) * s, np.where(first, a1[1], a2[1]) * s * math.sqrt(3)
    th, d = np.arctan2(hy, hx), np.hypot(hx, hy)
    k = np.abs((th / TAU * 6) % 1 - 0.5) * 2
    return Fold(d * (0.70 + 0.42 * k) / 8.4, k * 2.4 + d / 40, 0.55 * np.clip(d / 14, 0, 1.1))


def fold_spiral(r, n):
    """Pinched in the middle and twisted: the one everybody knows, with more arms, and pleats that break every one of them."""
    way = r.pick((-1, 1))
    d, th = _polar(W / 2 + r.u(-6, 6), H / 2 + r.u(-4, 4))
    th, lr = th * way, np.log(d + 9)
    arms, B, m = 6, 2.5, 30
    return Fold(
        -arms * 0.927 / TAU * th - B * lr + 60,
        m / TAU * (th - arms * 0.927 / TAU / B * lr) + 100,
        0.85 * np.clip((d - 6) / 34, 0.05, 1),
        ring=m,
        turn=arms,
        spin=0.5,
    )


def blur_(a, s):
    """A field made a little smoother, without the 8 bits of a picture."""
    x = np.arange(-4, 5)
    k = np.exp(-x * x / (2 * s * s))
    k /= k.sum()
    a = np.pad(a, 4, mode="edge")
    a = np.apply_along_axis(np.convolve, 0, a, k, "valid")
    return np.apply_along_axis(np.convolve, 1, a, k, "valid")


def fold_heart(r, n):
    """Folded once down the middle and tied in half a heart. A show that is a favorite wears this one. Inside, the bands are smaller
    and smaller hearts; outside, they keep the heart's distance."""
    size, x0, y0 = 40.0, W / 2 - 0.5, 59.0
    x, y = np.abs(XX - x0) / size, -(YY - y0) / size
    t = np.linspace(0, math.pi, 200)
    hx, hy = np.sin(t) ** 3, (13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)) / 16
    length = np.concatenate([[0], np.cumsum(np.hypot(np.diff(hx), np.diff(hy)))])
    # seen from a point under the notch, the outline has one distance in every direction
    cy = -0.06
    way, reach = np.arctan2(hx, hy - cy), np.hypot(hx, hy - cy)
    th, d = np.arctan2(x, y - cy), np.hypot(x, y - cy)
    inside = d / np.interp(th, way, reach)
    along = np.interp(th, way, length)  # the pleats run out from that point
    # outside: how far it is to the outline
    out = np.zeros((H, W))
    for j in range(H):
        out[j, W // 2 :] = np.sqrt(((x[j, W // 2 :, None] - hx) ** 2 + (y[j, 0] - hy) ** 2).min(-1))
    out[:, : W // 2] = out[:, : W // 2 - 1 : -1]
    q = blur_(np.where(inside < 1, inside * 27, 27 + out * size), 1.3)
    return Fold(q / 12.0, along * 4.6 + 20, 0.66 * np.clip((q - 5) / 22, 0, 1.2), spin=0.3)


FOLDS = dict(mandala=fold_mandala, v=fold_v, spider=fold_spider, geode=fold_geode, blocks=fold_blocks, spiral=fold_spiral, heart=fold_heart)


def dyes(st):
    """The show's dyes: its own inks, and between every two of them the color they make where they run together."""
    c = inks_of(st, 5)
    by = sorted(c, key=lambda q: -to_lab(q)[0])
    light, dark = by[0], by[-1]
    if to_lab(light)[0] < 0.86:
        light = st.c(0.04)
    mid = [q for q in c if q is not by[0] and q is not by[-1]] or [st.c(0.4)]
    if len(mid) < 3:
        mid.append(tuple(against(st)))
    mid = sorted(mid, key=lambda q: hue_of(q)[0])
    out = []
    for i, q in enumerate(mid):
        a, b = hue_of(q), hue_of(mid[(i + 1) % len(mid)])
        turn = (b[0] - a[0] + 180) % 360 - 180
        out += [q, lch((a[2] + b[2]) / 2 + 0.03, max(a[1], b[1], 0.13) * 0.95, a[0] + turn / 2)]
    return light, dark, out


class Shirt:
    """The show's own shirt. It is tied again and again: every so often the next pattern soaks through from its own knots."""

    HOLD, SOAK = 11.0, 1.7  # seconds

    def __init__(self, st, fold=None):
        r = Rand(st.seed % 999701 + 61 + 977 * st.v.n)
        r.next()
        self.st = st
        if fold:
            names = [fold]
        else:
            names = ["mandala", "v", "spider", "geode", "blocks", "spiral"]
            for i in range(len(names) - 1, 0, -1):
                j = r.i(0, i + 1)
                names[i], names[j] = names[j], names[i]
            if st.v.kept:
                names = ["heart"] + names
        self.names = names
        light, dark, colors = dyes(st)
        seq, wide = [], []
        for k, q in enumerate(
            colors
        ):  # a wide band of dye; then a thin white line where the string kept it off, or a dark one where two met
            seq += [q, light] if k % 2 else [q, dark]
            wide += [0.92, 0.26] if k % 2 else [1.0, 0.30]
        self.period = len(seq)
        self.k = Inks(seq[::-1], 5.0, calm=True)
        self.folds = [self.tie(FOLDS[n](r, sides(st)), wide, len(colors)) for n in names]
        self.amp, self.skew = _rand(r, 256, 0.40, 1.25), _rand(r, 256, 0.30, 0.70)
        self.p = [r.u(0, TAU) for _ in range(4)]

    @staticmethod
    def tie(f, wide, colors):
        if f.turn:  # a whole number of colors has to go once round
            k = max(1, round(f.turn / colors))
            wide = [x * f.turn * 0.927 / (k * sum(wide)) for x in wide]
        f.total = sum(wide)
        f.steps = np.concatenate([[0], np.cumsum(wide)])
        f.least = float(f.across.min()) if not f.turn else None
        return f

    def field(self, f, t):
        """How high every point lies, in sheets, and how far the dye had to run to get there, in pixels."""
        p = f.pleat + 0.10 * np.sin(f.across * 0.8 - t * 0.9 + self.p[0]) + t * f.spin
        k = np.floor(p)
        z = p - k
        i = k.astype(np.int32)
        if f.ring:
            i %= f.ring
        if f.knot is not None:
            i += f.knot * 29
        i &= 255
        m = np.take(self.skew, i)  # the ridge of a pleat is not in its middle
        z = np.where(z < m, z / m, (1 - z) / (1 - m))
        z *= z * (1.6 - 0.6 * z)  # drawn out to a point
        pull = z * f.deep * np.take(self.amp, i) * (1 + 0.25 * math.sin(t * 0.9 + self.p[1]))
        a = f.across - pull
        run = (a - f.least) * 12 if f.least is not None else _polar()[0] - pull * 12
        a = a - (t * 0.95 + 0.42 * math.sin(t * 1.1)) * f.flow + 40 * f.total  # the dye comes in surges
        turns = np.floor(a / f.total)  # bands of different widths: the same field, counted in sheets
        a -= turns * f.total
        s = np.interp(a, f.steps, np.arange(self.period + 1)).astype(np.float32)
        s += turns * self.period
        return self.period * 900 - s, run  # the inner band lies on top

    def draw(self, t):
        n, q = divmod(t, self.HOLD)
        f = self.folds[int(n) % len(self.folds)]
        s, _ = self.field(f, t)
        turn = self.period if f.turn else 0
        q -= self.HOLD - self.SOAK
        if q <= 0 or len(self.folds) == 1:
            return self.k.draw(s, slope(s, turn))
        g = self.folds[(int(n) + 1) % len(self.folds)]
        s2, run = self.field(g, t)
        far = float(run.max())
        e = q / self.SOAK
        e = run - (far + 16) * e * (0.35 + 0.65 * e) + 8  # pixels to the edge of the new dye: below zero it is there
        new = e < 0
        a, b = slope(s, turn), slope(s2, self.period if g.turn else 0)
        img = self.k.draw(np.where(new, s2, s), (np.where(new, b[0], a[0]), np.where(new, b[1], a[1])))
        k = np.where(new, 1 + 0.5 * np.clip(1 + e / 2.2, 0, 1), 1 - 0.62 * np.clip(1 - e / 9, 0, 1) ** 2)  # a lit edge, and its shadow
        dim(img, k.astype(np.float32))
        return np.minimum(img, 255, out=img)
