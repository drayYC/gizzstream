"""The words that stay in one place: band, date, song and the strip along the foot."""

import functools
import math

import numpy as np

from .core import blur, dim, mix, over, shift, TAU, W, window, XX, YY
from .letters import AMBER, BOLD, CUT, fit_to, INK, lay, line_box, MON, put, SONG
from .words import fit_song

CAP_D, CAP_Y, TOP, LEFT = 21.5, 27.0, 17.0, 5.0  # month and day, year: sized so that no date of the 366 reaches the moon


# ------------------------------------------------------------------ the words that stay in one place
def star_field(cx, cy, r, X=XX, Y=YY):
    a = np.arctan2(X - cx, cy - Y)
    k = np.abs(((a / TAU * 5) % 1) - 0.5) * 2  # 1 at a point, 0 between two
    return np.clip((r * (0.44 + 0.56 * k**1.25) - np.hypot(X - cx, Y - cy)) + 0.5, 0, 1)


HEART = (255, 86, 88)


@functools.lru_cache(maxsize=64)
def _heart(fx, fy, r):
    """A small cut heart: (its shape, its lit edge), 24 x 24 pixels, its middle (fx, fy) past pixel 11."""
    q = (np.arange(24 * 6, dtype=np.float32) + 0.5) / 6 - 0.5
    x, y = (q[None] - 11 - fx) / (r * 0.88), (11 + fy - q[:, None]) / (r * 0.88) + 0.12
    inside = ((x * x + y * y - 1) ** 3 - x * x * y**3 < 0).astype(np.float32)
    m = inside.reshape(24, 6, 24, 6).mean((1, 3))
    return m, np.clip(m - shift(m, 1, 1), 0, 1)


def heart(img, x, y, r, a=1.0, color=HEART):
    """The mark of a show that is kept."""
    ix, iy = math.floor(x), math.floor(y)
    m, lit = _heart(round((x - ix) * 8) / 8, round((y - iy) * 8) / 8, round(r * 8) / 8)
    s, m = window(m, ix - 11, iy - 11)
    if s is None:
        return img
    _, lit = window(lit, ix - 11, iy - 11)
    over(img[s], color, np.clip(blur(m, 3.2) * 0.55 * a, 0, 0.4))
    dim(img[s], 1 - blur(shift(m, 1, 1), 0.8) * 0.45 * a)
    over(img[s], color, m * a)
    over(img[s], (255, 214, 200), lit * 0.75 * a)
    return img


def band_line(img, st, a=1.0, text=None, kept=None, heart_r=5.2):
    """The band, top left, with a heart before it when the show is kept. A name too long for the dark of the sky hangs on its own strip of paper."""
    t = (text or st.v.band).upper()
    kept = st.v.kept if kept is None else kept
    x = 17.5 if kept else 6
    for cap in (8, 7.5, 7):
        if BOLD.width(t, cap, 0.5) <= 84 - x:
            put(img, t, BOLD, cap, x, 12.5, mix(st.c(0.12), INK, 0.45), track=0.5, shadow=0.62, alpha=a)
            return heart(img, 9.5, 8.8, heart_r, a) if kept and heart_r else img
    for cap in (7.6, 7.2, 6.8):
        if BOLD.width(t, cap, 0.4) <= 152 - x:
            break
    t = fit_to(t, BOLD, cap, 156 - x, 0.4)
    w = BOLD.width(t, cap, 0.4) + 5 + x
    s = np.s_[0:22, 0 : min(W, int(w) + 12)]
    X, Y = XX[s], YY[s]
    e = np.minimum(np.minimum(X + 9, w - X - np.abs(Y - 8.5) * 0.5), np.minimum(Y - 2.5, 14 - Y))  # the end is cut to a point
    m = np.clip(e + 0.5, 0, 1) * a
    dim(img[s], 1 - np.clip(blur(shift(m, 0, 1), 2) * 0.7, 0, 0.6))
    over(img[s], st.c(0.93), m)
    put(img, t, BOLD, cap, x, 12.3, mix(st.c(0.12), INK, 0.45), track=0.4, alpha=a)
    return heart(img, 9.5, 8.8, heart_r, a) if kept and heart_r else img


@functools.lru_cache(maxsize=72)
def pressed(t, cap, x, y):
    """A piece of the date, ready to lay: (place, light left by its shadow, mask)."""
    m, x0, y0 = line_box(t, CUT, cap, x, y)
    s, m = window(m, x0, y0, 9)
    sh = blur(np.clip(shift(m, 0, 2) * 1.4, 0, 1), 2.2)
    dark = 1 - np.clip(sh * 0.9, 0, 0.60)
    ys, xs = np.nonzero((dark < 0.999) | (m > 0))  # no larger than it has to be
    q = np.s_[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    s = np.s_[s[0].start + ys.min() : s[0].start + ys.max() + 1, s[1].start + xs.min() : s[1].start + xs.max() + 1]
    dark, m = dark[q], m[q]
    return (
        s,
        np.repeat((dark * (1 - m))[..., None], 3, 2),
        {h: (np.asarray(c, np.float32) * m[..., None]).astype(np.float32) for h, c in ((False, INK), (True, AMBER))},
        dark,
        m,
    )


def _rolled(face, parts, cap, x, y):
    """Texts on a reel, seen through a window as tall as the line: (mask, left, top). parts: (text, how far below its place)."""
    boxes = [line_box(t, face, cap, x, y) + (off,) for t, off in parts]
    x0, x1 = min(b[1] for b in boxes), max(b[1] + b[0].shape[1] for b in boxes)
    y0, y1 = int(y - cap - 2), int(y + 2)
    out = np.zeros((y1 - y0, x1 - x0), np.float32)
    for m, bx, by, off in boxes:
        iy = math.floor(off)
        f = off - iy
        for k, w in ((iy, 1 - f), (iy + 1, f)):
            if w <= 0:
                continue
            top = by + k - y0
            a, b = max(0, top), min(out.shape[0], top + m.shape[0])
            if b > a:
                sl = np.s_[a:b, bx - x0 : bx - x0 + m.shape[1]]
                out[sl] = np.minimum(1, out[sl] + m[a - top : b - top] * w)
    return out, x0, y0


def date_block(img, date, hot=None, roll=None, a=1.0, year=None, skip=None, only=None):
    """MAY 8 over 1977. hot: 0 month, 1 day, 2 year. roll: (old text, progress, direction) of the hot part. year: a text or number to show instead."""
    mon, day, yr = MON[date[0] - 1], str(date[1]), str(year if year is not None else date[2])
    y1, y2 = TOP + CAP_D, TOP + CAP_D + 4 + CAP_Y
    cy = CAP_Y if CUT.width(yr, CAP_Y) <= 80 else CAP_Y * 80 / CUT.width(yr, CAP_Y)  # "1977-79"
    for i, (t, cap, x, y) in enumerate(
        ((mon, CAP_D, LEFT, y1), (day, CAP_D, LEFT + CUT.width(mon, CAP_D) + CAP_D * 0.30, y1), (yr, cy, LEFT, y2))
    ):
        if i == skip or only is not None and i != only:
            continue
        color = np.asarray(AMBER, np.float32) if hot == i else INK
        if roll and hot == i:
            old, p, dr = roll
            off = (1 - p) * (cap + 5) * dr
            m, x0, y0 = _rolled(CUT, ((t, off), (old, off - (cap + 5) * dr)), cap, x, y)
            lay(img, m * a, x0, y0, color, 0.60, 2.2, 2)
        else:
            s, k, ink, dark, m = pressed(t, cap, x, y)
            if a >= 1:
                img[s] *= k
                img[s] += ink[hot == i]
            else:
                dim(img[s], 1 - (1 - dark) * a)
                over(img[s], color, m * a)
    return img


def lamp_line(img, t, face, cap, x, y, color, glow, amount, soft=3.5, a=1.0):
    """A line cut through the sheet with the lamp behind it: the paper round it warms up."""
    m, x0, y0 = line_box(t, face, cap, x, y)
    s, m = window(m * a, x0, y0, int(soft * 3) + 1 if amount > 0 else 0)
    if s is None:
        return img
    if amount > 0:
        over(img[s], glow, np.clip(blur(m, soft) * amount, 0, 0.75))
    over(img[s], color, m)
    return img


def song_rows(cap, n):
    """(rows from one line to the next, last baseline). The step clears the tail of a g and the top of an h below it."""
    return math.ceil(cap * 1.33 + 0.1), {1: 116, 2: 120, 3: 121}[n]


def song(img, st, page=0, a=1.0, dy=0.0, text=None):
    pages = fit_song(st.v.track if text is None else text) or fit_song(f"Track {st.v.n}")  # no name, or none in letters we have
    cap, lines = pages[page % len(pages)]
    step, base = song_rows(cap, len(lines))
    for k, ln in enumerate(lines):
        lamp_line(img, ln, SONG, cap, LEFT, base - (len(lines) - 1 - k) * step + dy, INK, st.R[70], 0.28, a=a)
    return img


def strip(img, st, frac=None, a=1.0, y=124, n=None):
    """The whole show along the foot. Up to 40 songs it is a row of slots; past that the slots would be dust, so it is one line.
    n, frac: another song and place in it than the show is at, such as 1 and 0 for a show that will start over."""
    v = st.v
    N = max(1, v.N)
    n = min(max(1, v.n if n is None else n), N)
    frac = min(1, max(0, v.frac if frac is None else frac))
    cuts = [k for k in v.sets if 1 < k <= N]  # a wider gap before the first song of a set
    lamp, dim, off = st.R[22], st.R[118], st.R[190]
    s = np.s_[y : y + 3, :]
    X = XX[s]

    def slot(x0, x1, c):
        over(img[s], c, np.clip(np.minimum(X - x0 + 0.5, x1 - X - 0.5) + 0.5, 0, 1) * a)

    if N > 40:
        at = 5 + 150 * (n - 1) / N
        slot(5, 155, off)
        slot(5, at, dim)
        slot(at, at + max(2.5, 150 / N), off)
        slot(at, at + max(1.5, max(2.5, 150 / N) * frac), lamp)
        for k in cuts:
            slot(4 + 150 * (k - 1) / N, 6 + 150 * (k - 1) / N, st.R[247])
        return img
    long = 30.0 if N > 3 else 150 / N - (2 if N > 1 else 0)
    gap = 1.0 if N > 26 else 2.0
    small = (150 - long - gap * (N - 1) - 3.0 * len(cuts)) / max(1, N - 1)
    x = 5.0
    for i in range(1, N + 1):
        ln = long if i == n else small
        x += 3.0 if i in cuts else 0.0
        slot(x, x + ln, dim if i < n else off)
        if i == n:
            slot(x, x + max(1.5, ln * frac), lamp)
        x += ln + gap
    return img
