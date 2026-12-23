"""Cut paper, for the full-screen art. One recipe, taken from the rose: every sheet is lighter at its cut edge, the sheet in front throws
a soft shadow on the one behind it, the light comes from the upper left, and a shadow is a deeper color, not black.

A scene only has to say how high the paper stands at every point, counted in sheets. The rest is done here, in about half a millisecond
on a laptop core (5 to 6 ms on the Pi 4)."""

import math

import numpy as np

from .core import H, hue_of, lch, ramp, TAU, to_lab, W
from .looks import from_palette

DARK = 238.0  # the backdrop's place on the gel, out of 255
COLS, ROWS = np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32)


def lean_of(gx, gy, px):
    """How much an edge faces the light: 1 looks straight at it, -1 looks away."""
    gx = gx * 0.5
    gx += gy * 0.86
    gx *= px
    return np.clip(gx, -1, 1, out=gx)


def slope(a, turn=0):
    """(pixels from one sheet's edge to the next, how much the edge faces the light) for a height counted in sheets.
    turn: how many sheets the height jumps by where an angle comes full circle."""
    gx, gy = np.empty_like(a), np.empty_like(a)
    np.subtract(a[:, 2:], a[:, :-2], out=gx[:, 1:-1])
    gx[:, 0], gx[:, -1] = gx[:, 1], gx[:, -2]
    np.subtract(a[2:], a[:-2], out=gy[1:-1])
    gy[0], gy[-1] = gy[1], gy[-2]
    if turn:
        gx -= turn * np.floor(gx / turn + 0.5)
        gy -= turn * np.floor(gy / turn + 0.5)
    gx *= 0.5
    gy *= 0.5
    px = gx * gx
    px += gy * gy
    px += 4e-5
    np.sqrt(px, out=px)
    np.divide(1, px, out=px)
    return px, lean_of(gx, gy, px)


def relief(e, nxt, px, lean, lip, soft, shade, wide):
    """The light on a sheet, in steps along its color. e: pixels in from its own cut edge. nxt: pixels to the edge of the sheet in front."""
    t = px * 1.3
    t += 2
    np.divide(e, t, out=t)
    np.minimum(t, 1, out=t)
    t *= 36
    k = np.abs(e - 0.6)
    k *= -1 / 0.95
    k += 1
    np.maximum(k, 0, out=k)
    k *= lean * (0.55 * lip) + lip
    t -= k
    return t, shadow(nxt, px, lean, soft, shade, wide)


def shadow(nxt, px, lean, soft, shade, wide):
    """The soft shadow of the sheet in front, longer on the side away from the light."""
    reach = lean * (-0.45 * soft)
    reach += soft
    np.minimum(reach, px * 0.8 + 1.5, out=reach)
    s = nxt / reach
    np.subtract(1, s, out=s)
    np.maximum(s, 0, out=s)
    s *= s
    s *= shade * np.minimum(1, wide / px)
    return s


class Stack:
    """Sheets stacked where a height field is high, all in one gel: the further up, the nearer the lamp. Below zero the same again on a
    second gel, so two colors can share a picture without ever mixing."""

    def __init__(self, gel, other=None, tones=(204, 172, 140, 110, 82, 58, 38, 22, 10, 3), soft=6.5, shade=70, lip=34):
        gel = np.asarray(gel, np.float32)
        other = gel if other is None else np.asarray(other, np.float32)
        k = np.clip((np.arange(256) - 196) / 34, 0, 1).astype(np.float32)[:, None]  # both colors stand on the same backdrop
        self.lut = np.concatenate([gel, other * (1 - k) + gel * k])
        t = np.asarray((DARK, *tones, tones[-1], tones[-1]), np.float32)
        self.top = len(tones)
        self.tone = t.copy()
        self.tone[1:] -= 14
        self.low = np.concatenate([t[:1], t[:-1] + 22 * (np.arange(len(t) - 1) > 0) + shade])  # the sheet behind, in full shadow
        self.high = np.concatenate([t[1:], t[-1:]]) - 14 - lip * 0.4  # the next sheet's edge
        self.soft, self.shade, self.lip = soft, shade, lip

    def index(self, v):
        """The picture as places on the gel."""
        a = np.abs(v)
        np.minimum(a, self.top + 0.98, out=a)
        px, lean = slope(a)
        n = a.astype(np.int32)  # the sheet you see here, 0 for the backdrop
        a -= n
        e = a * px  # pixels in from its edge
        nxt = px - e  # pixels to the next one's
        t, sh = relief(e, nxt, px, lean, self.lip, self.soft, self.shade, 22)
        on = n > 0
        t *= on
        sh *= n < self.top
        t += sh
        t += np.take(self.tone, n)
        k = np.maximum(0.5 - e, 0)  # an edge that crosses a pixel shares it between the two sheets
        k *= on
        t += (np.take(self.low, n) - t) * k
        k = np.maximum(0.5 - nxt, 0)
        t += (np.take(self.high, n) - t) * k
        return t

    def draw(self, v):
        i = self.index(v)
        i = np.clip(i, 0, 252, out=i).astype(np.int32)
        i += (v < 0) * 256
        return np.take(self.lut, i, axis=0)


def yellow(h, c):
    """0 to 1: does a paper of this hue and strength darken the way yellow does? Its shadow is brown. Every other color goes on toward blue
    in the dark, and yellow would turn olive if it did the same."""
    return 0.0 if c < 0.09 else min(1.0, max(0.0, min((h - 36) / 22, (118 - h) / 10)))


def ladder(rgb, turn=0.0):
    """A gel of 256 steps made from one color: near white, the color, then down into the dark, its hue drifting a little on the way."""
    h, c, L = hue_of(rgb)
    w = yellow(h, c)
    c = max(c, 0.13)
    down = [h + turn + cool * (1 - w) + warm * w for cool, warm in ((0, -14), (10, -26), (18, -36), (24, -43))]
    return ramp(
        [
            lch(0.97, 0.03, h - 24 + turn),
            lch(0.88, c * 0.62, h - 16 + turn),
            lch(0.74, c, h - 6 + turn),
            lch(0.55, c * 1.1, down[0]),
            lch(0.37, c * 0.9, down[1]),
            lch(0.21, c * 0.6, down[2]),
            lch(0.10, 0.035, down[3]),
        ],
        256,
    )


def shades(rgb):
    """64 steps of one paper, from its lit edge down to its deepest shadow."""
    h, c, L = hue_of(rgb)
    w = yellow(h, c)
    down = [h + cool * (1 - w) + warm * w for cool, warm in ((4, -5), (12, -24), (24, -39))]
    return ramp(
        [
            lch(min(0.97, L + 0.16), c * 0.75, h),
            lch(min(0.93, L + 0.04), c, h),
            lch(L * 0.86, c, down[0]),
            lch(L * 0.50, c * 0.8, down[1]),
            lch(L * 0.22 + 0.04, c * 0.45, down[2]),
        ],
        64,
    )


class Inks:
    """The same stack of paper, but every sheet keeps a color of its own, one after another."""

    def __init__(self, inks, soft=6.0, calm=False):
        self.n, self.soft = len(inks), soft
        self.lut = np.stack([shades(c) for c in inks]).astype(np.float32).reshape(-1, 3)
        # where the sheets lie closer than the panel can show they sink into the dark between them, instead of flickering
        self.calm = np.asarray(shades(min(inks, key=lambda c: to_lab(c)[0]))[26], np.float32) if calm else None

    def draw(self, a, sl=None):
        px, lean = sl or slope(a)
        n = np.floor(a)
        a = a - n
        n = n.astype(np.int32)
        e = a * px
        nxt = px - e
        t = self.light(e, nxt, px, lean)
        n %= self.n
        img = np.take(self.lut, n * 64 + t.astype(np.int32), axis=0)
        # where an edge crosses a pixel, the sheets on both sides share it
        share = np.minimum(e, nxt)
        near = np.nonzero(share < 0.5) if self.calm is None else np.nonzero(np.minimum(share, px - 1.9) < 0.5)
        e, nxt, px, lean, n = e[near], nxt[near], px[near], lean[near], n[near]
        below = e < nxt
        e2 = np.where(below, e + px, -nxt)
        n2 = np.where(below, n - 1, n + 1) % self.n
        t2 = self.light(np.maximum(e2, 0), np.where(below, 0, px), px, lean)
        c = img[near]
        c += (np.take(self.lut, n2 * 64 + t2.astype(np.int32), axis=0) - c) * np.maximum(0.5 - np.minimum(e, nxt), 0)[:, None]
        if self.calm is not None:
            c += (self.calm - c) * (np.clip((2.4 - px) / 1.7, 0, 1) * 0.92)[:, None]
        img[near] = c
        return img

    def light(self, e, nxt, px, lean):
        t = px + 2
        np.divide(e, t, out=t)
        np.minimum(t, 1, out=t)
        t *= 9
        k = np.abs(e - 0.6)
        k *= -1 / 0.95
        k += 1
        np.maximum(k, 0, out=k)
        k *= lean * 8.5 + 17
        t -= k
        t += 20
        t += shadow(nxt, px, lean, self.soft, 30, 16)
        return np.clip(t, 0, 63, out=t)


# ------------------------------------------------------------------ a show's own numbers
def against(st):
    """The color of the record that stands furthest from the show's gel."""
    lab = to_lab(np.asarray([st.c(0.36), *st.ros.colors[1:6]], np.float32))
    far = np.hypot(lab[1:, 1] - lab[0, 1], lab[1:, 2] - lab[0, 2]) * (np.hypot(lab[1:, 1], lab[1:, 2]) > 0.05)
    return tuple(float(x) for x in st.ros.colors[1 + int(np.argmax(far))])


def sides(st):
    """How many times a figure repeats: the petals of the show's record. King Gizzard is always nine."""
    return 9 if st.v.code == "KingGizzardAndTheLizardWizard" else max(5, st.ros.n)


def inks_of(st, n=4):
    """n paper colors for a show, from its record and its gel. Light and dark take turns, so every edge shows."""
    ros = [tuple(float(x) for x in c) for c in st.ros.colors[1:6]]
    # a gel made from a palette is only clean at its own stops: half way between two strangers it is gray
    more = (1 / 3, 1 / 6, 0.5) if from_palette(st.v.code) else (0.42, 0.16, 0.60)
    pool = []
    for c in ros + [st.c(q) for q in more]:
        if all(np.linalg.norm(to_lab(c) - to_lab(p)) > 0.16 for p in pool):
            pool.append(c)
    light = lambda c: float(to_lab(c)[0])
    pool = sorted(pool[: n - 1], key=light) + [st.c(0.84)]  # the dark one is always there
    lo, hi = sorted(pool, key=light)[: len(pool) // 2], sorted(pool, key=light)[len(pool) // 2 :]
    out = []
    while lo or hi:
        if hi:
            out.append(hi.pop())
        if lo:
            out.append(lo.pop(0))
    return out


# ------------------------------------------------------------------ smooth fields at half size, and distances
def _spline(n, m):
    """The matrix that fills in n points from m that stand 2 apart, the first at -1. A cubic, so the edges stay round."""
    out = np.zeros((n, m), np.float32)
    for i in range(n):
        x = (i + 1) / 2
        k, f = int(x), x - int(x)
        for j, w in zip(
            range(k - 1, k + 3),
            ((-f + 2 * f * f - f**3) / 2, (2 - 5 * f * f + 3 * f**3) / 2, (f + 4 * f * f - 3 * f**3) / 2, (-f * f + f**3) / 2),
        ):
            out[i, min(m - 1, max(0, j))] += w
    return out


HX, HY = np.arange(W // 2 + 2, dtype=np.float32) * 2 - 1, np.arange(H // 2 + 2, dtype=np.float32) * 2 - 1
_UX, _UY = _spline(W, len(HX)).T.copy(), _spline(H, len(HY))


def full(f):
    """A smooth field worked out at half size (on HX by HY), filled in to the whole screen."""
    return _UY @ f @ _UX


def far_from(lines, s=3.4):
    """Pixels from every point of the screen to the nearest of some lines, each given as points. The nearest wins softly, so corners
    come out round."""
    px, py, w = [], [], []
    for x, y in lines:
        d = np.hypot(np.diff(x), np.diff(y)) * 0.5
        px.append(x)
        py.append(y)
        w.append(np.append(d, 0) + np.append(0, d))
    px, py, w = np.concatenate(px), np.concatenate(py), np.concatenate(w)
    k = -0.5 / (s * s)
    gx = np.exp((HX.astype(np.float64)[None] - px[:, None]) ** 2 * k) * w[:, None]
    gy = np.exp((HY.astype(np.float64)[:, None] - py[None]) ** 2 * k)
    v = gy @ gx
    v /= s * math.sqrt(TAU)
    v += 1e-40
    d = full((np.log(v) / k).astype(np.float32))
    return np.sqrt(np.maximum(d, 0, out=d), out=d)


_table = {}


def far_from_shape(m, s=3.0):
    """Pixels from every point to the edge of a shape: below zero inside it. Corners grow rounder the further out you go."""
    if s not in _table:
        d = np.linspace(-8 * s, 26 * s, 900)
        v = np.array([0.5 * math.erfc(x / (s * math.sqrt(2))) for x in d])
        _table[s] = (np.log(np.maximum(v, 1e-300))[::-1], d[::-1])
    x, y = COLS.astype(np.float64), ROWS.astype(np.float64)
    gx = np.exp(-((x[None] - x[:, None]) ** 2) / (2 * s * s)) / (s * math.sqrt(TAU))
    gy = np.exp(-((y[None] - y[:, None]) ** 2) / (2 * s * s)) / (s * math.sqrt(TAU))
    v = gy @ m.astype(np.float64) @ gx
    return np.interp(np.log(np.maximum(v, 1e-300)), *_table[s]).astype(np.float32)
