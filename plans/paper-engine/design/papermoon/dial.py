"""The Dial: a landscape made of the band's years, a bulb for every day of the month, and the bus where you are."""

import functools
import math
import re

import numpy as np
from PIL import Image, ImageFilter

from . import places
from .core import blur, H, mix, noise1, over, Rand, seed, under, W, XX, YY
from .letters import AMBER, fit_to, INK, MON, put, TEXT
from .night import fold, laid, layer
from .paper import slide
from .record import MR, MX, MY, polar_on
from .standing import band_line, date_block, LEFT
from .words import fit_place, tidy


# ------------------------------------------------------------------ Dial
def wire_y(x):
    return 76.0 + 1.2 * np.sin((x - 20) / 160 * math.pi * 3.0)


def years_of(counts):
    """The band's years as hills: (ground line for each column, {year: x}). Works for one year and for sixty."""
    if not counts or not any(counts.values()):
        return None, {}
    ys = sorted(y for y, c in counts.items() if c)
    lo, hi = ys[0], ys[-1]
    n = hi - lo + 1
    pitch = min(12.0, 142.0 / max(1, n - 1))
    x0 = 79.5 - pitch * (n - 1) / 2
    xs = np.array([x0 + i * pitch for i in range(n)])
    top = max(counts.values())
    h = np.array([0.0 if not counts.get(lo + i) else 2.0 + 11.5 * (counts[lo + i] / top) ** 0.72 for i in range(n)])
    skirt = max(6.0, pitch * 0.8) if n > 3 else 17.0
    X = np.r_[xs[0] - skirt, xs, xs[-1] + skirt]
    Hh = np.r_[0, h, 0]
    grid = np.arange(0, W * 4) / 4.0
    i = np.clip(np.searchsorted(X, grid) - 1, 0, len(X) - 2)
    f = np.clip((grid - X[i]) / (X[i + 1] - X[i]), 0, 1)
    f = f * f * (3 - 2 * f)
    line = Hh[i] * (1 - f) + Hh[i + 1] * f
    k = max(3, int(min(pitch, 5) * 2) | 1)
    line = np.convolve(np.pad(line, k // 2, mode="edge"), np.ones(k) / k, "valid")
    return line.reshape(W, 4).mean(1).astype(np.float32), {lo + j: float(xs[j]) for j in range(n)}


BASE = 104.0  # where the hills stand


def _bus(st, fx, fy, slope, on, face):
    """The bus on a window of 64 x 34 whose point (31, 24) is the ground under it, as a folded layer."""
    Y0, X0 = np.mgrid[0:34, 0:64].astype(np.float32)
    X0, Y0 = X0 - 31 - fx, Y0 - 24 - fy
    ang = -math.atan(slope)
    ca, sa = math.cos(ang), math.sin(ang)
    X, Y = (X0 * ca + Y0 * sa) * face, -X0 * sa + Y0 * ca  # the bus's own ground: Y is 0 at the wheels, up is minus, the nose points to +X

    def block(x0, x1, y0, y1, r=0.0):
        if r:
            return r - np.hypot(np.maximum(np.maximum(x0 + r - X, X - (x1 - r)), 0), np.maximum(np.maximum(y0 + r - Y, Y - (y1 - r)), 0))
        return np.minimum(np.minimum(X - x0, x1 - X), np.minimum(Y - y0, y1 - Y))

    body = np.clip(block(-7.2, 7.2, -9.4, -1.2, 2.2) + 0.5, 0, 1)
    wheels = np.maximum(np.clip(2.3 - np.hypot(X + 4.1, Y + 1.3), 0, 1), np.clip(2.3 - np.hypot(X - 4.1, Y + 1.3), 0, 1))
    whole = np.maximum(body, wheels)
    steps = []
    lay = lambda color, m: steps.append((color, m.astype(np.float32)))
    if on > 0:
        beam = np.clip((X - 6.5) / 2, 0, 1) * np.clip(1 - (X - 6.5) / 20, 0, 1) * np.clip(1.4 + (X - 6.5) * 0.22 - np.abs(Y + 3.4), 0, 1)
        lay((255, 240, 190), beam * 0.42 * on)
        lay((255, 170, 60), np.clip(blur(whole, 3.5) * 0.9 * on, 0, 0.5))
    edge = np.clip(
        np.asarray(Image.fromarray((whole * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3)), np.float32) / 255 - whole, 0, 1
    )
    lay(st.c(0.97), edge * 0.8)
    lay(st.c(0.97), wheels)
    lay(np.asarray(AMBER, np.float32) * on + np.asarray(st.c(0.70)) * (1 - on), body * np.clip(1 - wheels, 0, 1))
    lay(
        (255, 250, 232) if on > 0.5 else mix(st.c(0.50), INK, 0.2), np.clip(block(-6.4, 6.6, -4.6, -3.4) + 0.5, 0, 1) * 0.85
    )  # the pale stripe
    for q in (-5.6, -1.7, 2.2):
        lay(st.c(0.95), np.clip(block(q, q + 3.0, -8.2, -5.4) + 0.5, 0, 1))
    return fold(*steps)


def bus(img, st, x, line, on=1.0, face=-1, dy=0.0, a=1.0):
    """The tour bus: where you are in the band's years. It drives over the hills as Year turns, nose up or down with the slope.
    face: -1 is heading back in time, 1 forward. on 0: parked with its lights off, because nobody played that year."""
    grid = np.arange(W, dtype=np.float32)
    at = (lambda q: 0.0) if line is None else (lambda q: float(np.interp(q, grid, line)))
    slope = round(max(-0.5, min(0.5, (at(x + 5) - at(x - 5)) / 10)) * 12) / 12
    y = BASE - at(x) + dy
    x, y = round(x * 4) / 4, round(y * 4) / 4
    ix, iy = math.floor(x), math.floor(y)

    k, c = st.g.keep(("bus", x - ix, y - iy, slope, on, face), lambda: _bus(st, x - ix, y - iy, slope, on, face))
    x0, y0 = ix - 31, iy - 24
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + 64), min(H, y0 + 34)
    if xb > xa and yb > ya:
        q = np.s_[ya - y0 : yb - y0, xa - x0 : xb - x0]
        s = np.s_[ya:yb, xa:xb]
        img[s] = img[s] * (k[q] if a >= 1 else 1 - (1 - k[q]) * a) + c[q] * a
    return img


WIRE = np.s_[62:92]  # the rows the bulbs and their light can touch
DAY_X = lambda i: 4.5 + (i - 1) * 151 / 30  # noqa: E731


@functools.lru_cache(maxsize=1)
def _bulbs():
    """The wire, the distance to the nearest bulb and the light round them all. The same for every show."""
    X, Y = XX[WIRE], YY[WIRE]
    near, halo = np.full(X.shape, 1e6, np.float32), np.zeros(X.shape, np.float32)
    for i in range(1, 32):
        d = np.hypot(X - DAY_X(i), Y - wire_y(DAY_X(i))).astype(np.float32)
        near = np.minimum(near, d)
        halo += np.exp(-((d / 3.0) ** 2))
    line = np.clip(1 - np.abs(Y - wire_y(X) + 1.7) / 0.8, 0, 1) * 0.6
    return [q.astype(np.float32) for q in (line, np.clip(halo * 0.30, 0, 0.42), np.clip(1.9 - near, 0, 1), np.clip(1.3 - near, 0, 1))]


def wire(img, st, days, day, part="all", dy=0):
    """A bulb for every day of the month, lit when there is a show. Day n hangs in the same place in every month."""
    if part != "day":
        line, glow, lit, out = _bulbs()
        k1, c1 = st.g.keep("bulbs lit", lambda: fold((st.c(0.96), line), (st.c(0.25), glow), (mix(st.c(0.10), INK, 0.4), lit)))
        k0, c0 = st.g.keep("bulbs out", lambda: fold((st.c(0.96), line), (st.c(0.78), out)))
        on = np.zeros(33, np.float32)
        on[[d for d in days if 0 < d < 32 and not (d == day and part == "all")]] = 1
        at = (np.arange(W, dtype=np.float32) - 4.5) * 30 / 151 + 1
        i = np.clip(np.floor(at + 0.5), 0, 32).astype(np.intp)
        f = np.clip((np.abs(at - i) - 0.34) / 0.16, 0, 1) * 0.5  # half way to its neighbor the light of one becomes the light of the other
        w = on[i] * (1 - f) + on[np.clip(i + np.sign(at - i).astype(np.intp), 0, 32)] * f
        w = np.repeat(w[None, :, None], 3, 2).astype(np.float32)
        dy = int(round(dy))
        a, b = 62 + dy, min(H, 92 + dy)
        if b > a:
            img[a:b] *= (k0 + (k1 - k0) * w)[: b - a]
            img[a:b] += (c0 + (c1 - c0) * w)[: b - a]
    if part != "wire" and day:
        x, y = DAY_X(day), float(wire_y(DAY_X(day))) + dy
        s = np.s_[max(0, int(y) - 14) : min(H, int(y) + 15), max(0, int(x) - 14) : min(W, int(x) + 15)]
        if s[0].stop > s[0].start:
            d, sub = np.hypot(XX[s] - x, YY[s] - y), img[s]
            over(sub, AMBER, np.exp(-((d / 5.0) ** 2)) * 0.7)
            over(sub, st.c(0.97), np.clip(4.4 - d, 0, 1) * 0.5)
            over(sub, AMBER, np.clip(3.6 - d, 0, 1))
            over(sub, (255, 244, 212) if day in days else st.c(0.95), np.clip((1.6 if day in days else 2.2) - d, 0, 1))
    return img


def _sheet(m, shade, soft):
    """A sheet of paper as (what its shadow leaves of the light, its mask)."""
    return (1 - np.clip(blur(m, soft) * (1 - m) * 1.25, 0, 1) * shade).astype(np.float32), m.astype(np.float32)


@functools.lru_cache(maxsize=32)
def _far(band):
    return _sheet(under(70 + 2.2 * noise1(Rand(band), np.arange(W, dtype=np.float32), 3, 44)), 0.40, 3)


@functools.lru_cache(maxsize=32)
def _near(key):
    line, _ = years_of(dict(key))
    ground = _sheet(under(np.full(W, BASE, np.float32) + 0.5 * noise1(Rand(5), np.arange(W, dtype=np.float32), 2, 40)), 0.45, 2.2)
    if line is None:
        return None, None, ground
    m = under(BASE - line)
    return _sheet(m, 0.45, 2.6), (np.clip(m - slide(m, 0, 1), 0, 1) * 0.22).astype(np.float32), ground


def hills(st, counts, lit):
    """The Dial's landscape without its bulbs: the far hill, then the band's years with the ground they stand on. As folded layers."""
    key, band = tuple(sorted(counts.items())), seed(st.v.code, "dial")

    def far():
        sh, m = _far(band)
        return fold((None, sh), (mix(st.c(0.84), st.c(0.62), lit), m))

    def near():
        years, lip, (sh, m) = _near(key)
        up = () if years is None else ((None, years[0]), (st.c(0.84), years[1]), ((255, 255, 255), lip))
        return fold(*up, (None, sh), (st.c(0.97), m))

    return st.g.keep(("hill", band, float(lit)), far), st.g.keep(("ground", key), near)


def dial(
    st,
    days=(),
    counts=None,
    hot=None,
    roll=None,
    lit=1.0,
    rot=0.0,
    say=None,
    year=None,
    drop=0.0,
    va=1.0,
    sky=None,
    moon=True,
    ros=None,
    label=None,
    sx=1.0,
    now=None,
    face=-1,
    bus_x=None,
    date=True,
    kept=None,
    heart_r=5.2,
    page=0,
    count=None,
):
    """page: which part of a very long hall is up. say: two lines in place of the venue. count: a text in place of the number of tapes. year: the year shown (a number, or a text for a range). now: a View that is playing meanwhile."""
    v = st.v
    days, counts = frozenset(days), counts or {}
    img = (st.lamp if sky is None else sky).copy()
    if lit < 1:
        img = img * lit + st.dark * (1 - lit)
    if moon:
        polar_on(img, ros or st.ros, MX, MY, MR, rot, st.c, lit=lit, sx=sx)
    line, at = st.g.keep(("years", tuple(sorted(counts.items()))), lambda: years_of(counts))
    yr = year if isinstance(year, int) else v.date[2]
    if 0 < lit < 1:  # the lamp coming on: between the two
        (h0, ground), (h1, _) = hills(st, counts, 0.0), hills(st, counts, 1.0)
        img *= h0[0] * (1 - lit) + h1[0] * lit
        img += h0[1] * (1 - lit) + h1[1] * lit
    else:
        hill, ground = hills(st, counts, lit)
        laid(img, hill, drop * 0.8)
    wire(img, st, days, 0, "wire", dy=drop * 0.9)
    laid(img, ground, drop)
    wire(img, st, days, v.date[1], "day", dy=drop * 0.9)
    if at and drop < 40:
        lo, hi = min(at), max(at)
        px = at.get(yr) if yr in at else (at[lo] - 9 if yr < lo else at[hi] + 9)
        px = min(151.0, max(9.0, px if bus_x is None else bus_x))
        bus(img, st, px, line, 1.0 if counts.get(yr) else 0.0, face, dy=drop)
    many = count if count is not None else f"{v.bands} bands" if v.bands > 1 else f"{v.tapes} tapes" if v.tapes > 1 else ""

    def words(im, va=1.0):
        if date:
            band_line(im, st, text=label, kept=kept, heart_r=heart_r)
            date_block(im, v.date, hot, None, year=year, skip=hot if roll else None)
        soft = mix(st.c(0.2), INK, 0.45)
        if now is not None:  # another show plays on: its small moon turns beside its name
            full = [", ".join(q for q in (st.p["hall"], places.place_name(st.p)) if q) or "Somewhere on the road", st.p["hall"]]
            one = next((t for t in full if t and TEXT.width(t, 8) <= 150), None) or fit_to(full[-1] or full[0], TEXT, 8, 150)
            put(im, one, TEXT, 8, LEFT, 113, INK, alpha=va)
            nv, song = now.v, tidy(now.v.track) or f"Track {now.v.n}"
            when = f"{MON[nv.date[0] - 1].title()} {nv.date[1]} {nv.date[2]}  "
            cut = [song] + [
                song[: m.end() - 1].strip() for m in reversed(list(re.finditer(r" >(?= )", song)))
            ]  # a long medley ends after a whole song
            line = next((when + t for t in cut if TEXT.width(when + t, 7.6) <= 136), "Still playing " + when.strip())
            put(im, line, TEXT, 7.6, 19, 124.6, soft)
            return
        w2 = 150.0 - (TEXT.width(many, 8) + 7 if many else 0)
        pages = (((say[0], 8.5), (say[1], 8.5), False),) if say else fit_place(st.p, 150.0, w2)
        a, b, room = pages[page % len(pages)]
        put(im, a[0], TEXT, a[1], LEFT, 113 + drop, INK, alpha=va)
        put(im, b[0], TEXT, b[1], LEFT, 125 + drop, soft, alpha=va)
        if many and room:
            put(im, many, TEXT, 8, 155, 125 + drop, mix(st.c(0.42), INK, 0.5), "r", alpha=va)

    if drop == 0 and va == 1:
        k, c = st.keep(
            (
                "dialwords",
                label,
                hot,
                bool(roll),
                year,
                say,
                id(now) if now else 0,
                date,
                v.kept if kept is None else kept,
                heart_r,
                page,
                count,
            ),
            lambda: layer(words),
        )
        img *= k
        img += c
    else:
        words(img, va)
    if roll:
        date_block(img, v.date, hot, roll, year=year, only=hot)
    if now is not None:
        polar_on(img, now.ros, 10, 121.4, 5.2, rot * 2, now.c, string=0)
    return img
