"""Every list: the words are cut through the front sheet, and the small moon rolls to the row you are on."""

import functools
import math

import numpy as np

from .core import blur, dim, dot, ease, H, mix, over, W, XX, YY
from .letters import AMBER, best_fit, CUT, fit_to, INK, lay, line_box, put, SONG, TEXT
from .record import polar_on
from .standing import lamp_line, star_field
from .words import _lines

SLOT_X, SLOT_W = 143.0, 11.0


# ------------------------------------------------------------------ lists: the small moon rolls to the row you are on
def _gelmix(a, b, f):
    return a if f <= 0 else b if f >= 1 else a * (1 - f) + b * f


def _name(t, room, has):
    """The chosen row's name: one big line, or two when it is long. (cap, lines)"""
    for q in (17, 16, 15, 14, 13, 12):
        if SONG.width(t, q) <= room:
            return q, (t,)
    for q in ((11.5, 11, 10.5, 10) if has else (14, 13.5, 13, 12.5, 12, 11.5, 11, 10.5, 10)):
        got = _lines(t, SONG, q, room, 2)
        if got:
            return q, got[1]
    for q in () if has else (9.4, 9, 8.6):
        got = _lines(t, SONG, q, room, 3)
        if got:
            return q, got[1]
    return 9.5, (fit_to(t, SONG, 9.5, room),)


@functools.lru_cache(maxsize=512)
def _small(t, room):
    """The size of a row's name when you are not on it: whole if it can be."""
    return next((q / 4 for q in range(38, 28, -1) if SONG.width(t, q / 4) <= room), 7.25)


def _soft(box, a):
    m, x, y = box
    return m * a, x, y


def fit_value(text, room):
    """The small line of a row: (text, cap). A text with commas in it, such as a venue, gives up its last parts before a word is cut."""
    parts = text.split(", ")
    for k in range(len(parts), 0, -1):
        t = ", ".join(parts[:k])
        q = next((q for q in (8.5, 8, 7.5, 7) if TEXT.width(t, q) <= room), None)
        if q:
            return t, q
    if len(parts) > 2 and "  " in parts[0]:  # "2006  Great American Music Hall, San Francisco, CA": the town says more than half a hall
        t = parts[0].split("  ")[0] + "  " + ", ".join(parts[-2:])
        q = next((q for q in (8.5, 8, 7.5, 7) if TEXT.width(t, q) <= room), None)
        if q:
            return t, q
    return fit_to(parts[0], TEXT, 7, room), 7


class Looks:
    """The looks of a long list, each one made when its row is first reached. 26 bands at once would keep the panel waiting for a fifth
    of a second; the row you are on and the next are all that rows() asks for. make: a function for every row, or a Night."""

    def __init__(self, make):
        self.make = list(make)

    def __len__(self):
        return len(self.make)

    def __getitem__(self, i):
        if callable(self.make[i]):
            self.make[i] = self.make[i]()
        return self.make[i]


def rows(st, items, sel, looks=None, head=None, top_room=0.0, full=None):
    """items: (name, value, flags) with flags of "on" (this one is in use) and "dim" (can't be chosen).
    looks: a Night for each row, or Looks, so a list of bands wears each band's colors as you pass it. head: (title, small) above a
    short list.
    full: for each row None, or how much of a copy is here, 0 to 1: the small moon is lit that far, like a waxing moon."""
    n = len(items)
    i0, f = int(math.floor(sel)), sel - math.floor(sel)
    L = lambda i: (looks[min(i, n - 1)] if looks else st)
    R = _gelmix(L(i0).R, L(i0 + 1).R, f) if looks else st.R
    c = lambda t: R[int(min(1, max(0, t)) * 255)]
    lo, hi = 16.0, 39.0
    near = [max(0.0, 1 - abs(i - sel)) for i in range(n)]
    tall_ = lambda r: hi + (
        9 if r[1] and len(_name(r[0], 118 - (9 if "on" in r[2] else 0), True)[1]) > 1 else 0
    )  # a long name over a second line
    hs = [lo + ((tall_(items[i]) if k > 0 else hi) - lo) * ease(k) for i, k in enumerate(near)]
    top = np.cumsum([0] + hs)
    mid = lambda i: top[i] + hs[i] / 2
    at = mid(i0) * (1 - f) + (mid(min(n - 1, i0 + 1)) * f if f else 0)
    y0 = top_room
    if top[-1] <= H - y0 - 4:  # a short list stands still
        off = y0 + (H - y0 - top[-1]) / 2
        want = at + off
    else:
        edge = [23, 40, 56]
        want = (
            float(np.interp(sel, [0, 1, 2, n - 3, n - 2, n - 1], [y0 + 23, y0 + 40, y0 + 56, 72, 88, 105]))
            if n > 5
            else y0 + 23 + (H - y0 - 46) * (sel / max(1, n - 1))
        )
        off = want - at
    img = np.zeros((H, W, 3), np.float32) + c(0.96)
    ys = YY[:, 0]
    fall = np.clip(1 - (SLOT_X - XX[0]) / 175, 0, 1) ** 1.6 * (XX[0] < SLOT_X)
    img += (np.asarray(c(0.64)) - c(0.96)) * ((np.exp(-(((ys - want) / 17.0) ** 2)) * 0.62)[:, None] * fall[None, :])[..., None]
    y1, y2 = (6 if not top_room else top_room + 2) + SLOT_W, H - 7 - SLOT_W
    w = np.s_[:, int(SLOT_X - SLOT_W) - 3 : min(W, int(SLOT_X + SLOT_W) + 5)]
    dist = np.hypot(XX[w] - SLOT_X, YY[w] - np.clip(YY[w], y1, y2))
    m = np.clip(SLOT_W + 0.5 - dist, 0, 1)
    inner = 1 - blur(1 - m, 2.6) * m * 0.75
    d = np.hypot(XX[w] - SLOT_X, YY[w] - want)
    sub = over(img[w], dim(np.take(R, np.clip(20 + d * 2.5, 0, 214).astype(np.intp), axis=0).astype(np.float32), inner), m)
    over(sub, c(0.45), np.clip(1 - np.abs(dist - SLOT_W - 0.8) / 0.8, 0, 1) * np.exp(-(((YY[w] - want) / 26) ** 2)) * 0.7)
    k_ = ease(f)
    on_ = i0 if f < 0.5 else i0 + 1
    part = full[min(on_, n - 1)] if full else None
    sx = 1 if not looks else abs(math.cos(k_ * math.pi)) if 0 < f < 1 else 1
    whole = lambda im, lit: polar_on(
        im, L(on_).ros, SLOT_X, want, SLOT_W - 1.2, want / (SLOT_W - 1.2), c, lit=lit, string=0.9, top=int(y1 - SLOT_W), sx=sx
    )
    if part is None or part >= 1:
        whole(img, 1.0)
    else:
        rm = SLOT_W - 1.2
        s_ = np.s_[max(0, int(want - rm - 2)) : int(want + rm + 3), int(SLOT_X - rm - 2) : W]
        dark_ = whole(img.copy(), 0.0)
        whole(img, 1.0)
        yy = np.clip((YY[s_] - want) / rm, -1, 1)
        edge = SLOT_X + rm * sx * math.cos(math.pi * part) * np.sqrt(1 - yy * yy)  # lit from the right, as a young moon is
        m_ = np.clip(edge - XX[s_] + 0.5, 0, 1)[..., None]
        img[s_] += (dark_[s_] - img[s_]) * m_
    dimc = mix(c(0.36), (196, 188, 212), 0.55)
    for i, (name, value, flags) in enumerate(items):
        y = top[i] + off
        if y > H or y + hs[i] < y0:
            continue
        k = ease(near[i])
        has = bool(value)
        room = 118 - (9 if "on" in flags else 0)
        big, lines = _name(name, room, has)
        small = _small(name, room)
        cap = small + (big - small) * k
        two = len(lines) - 1 if k > 0.5 else 0  # lines below the first
        name_ = lines[0] if two else " ".join(lines)
        wide = SONG.width(name_, cap)
        if not two and wide > room:  # a long name is whole when you are on it. On the way there it grows only as far as there is room
            cap = max(small, cap * room / wide * 0.995)
            name_ = name_ if SONG.width(name_, cap) <= room else fit_to(name_, SONG, cap, room)
        gap = big * 0.26
        tall = cap + (cap + gap) * two
        base = y + hs[i] / 2 + tall / 2 - (5.6 if has else 0) * k - (cap + gap) * two
        vis = min(1.0, max(0.0, (y + hs[i] - y0 - 2) / 12), max(0.0, (H + 3 - y) / 12)) * (0.8 if "dim" in flags else 1)
        col = mix(dimc, INK, k)
        for j, ln in enumerate(lines if two else [name_]):
            if k > 0:
                lamp_line(img, ln, SONG, round(cap * 4) / 4, 8, base + j * (cap + gap), col, R[70], 0.45 * k, a=vis)
            else:
                lay(img, *_soft(line_box(ln, SONG, round(cap * 4) / 4, 8, base), vis), col)
        if two:
            base += (cap + gap) * two
            name_ = lines[-1]
        if "on" in flags:  # a lit bulb: this one is in use
            x = 8 + SONG.width(name_, cap) + 6
            dot(img, x, base - cap * 0.38, 4.5, AMBER, 0.35 * vis)
            dot(img, x, base - cap * 0.38, 2.1, AMBER, vis)
        if has and k > 0.72:
            a = (k - 0.72) / 0.28
            stars_, text = value if isinstance(value, tuple) else (None, value)
            x = 8.0
            if stars_ is not None:
                x = star_row(img, x, base + 9.6, stars_, c, a) + 4
            text, vc = fit_value(text, 126 - x)
            put(img, text, TEXT, vc, x, base + 13, mix(c(0.16), INK, 0.35), alpha=a)
    if head:
        cover = np.clip(top_room - 1 - YY, 0, 1)
        over(img, c(0.96), cover)
        cap, lines = best_fit(head[0], CUT, (20, 18, 16, 15), 146, 1)
        put(img, lines[0], CUT, cap, 7, 8 + cap, INK, shadow=0.5)
        if head[1]:
            vc = next((q for q in (8.5, 8, 7.5, 7) if TEXT.width(head[1], q) <= 146), 7)
            put(img, fit_to(head[1], TEXT, vc, 146), TEXT, vc, 7, 8 + cap + 13, mix(c(0.16), INK, 0.35))
    return img


def star_row(img, x, y, n, c, a=1.0):
    for i in range(5):
        cx = x + 3.6 + i * 8.4
        s = np.s_[max(0, int(y) - 6) : int(y) + 7, max(0, int(cx) - 6) : min(W, int(cx) + 7)]
        m = star_field(cx, y, 4.3, XX[s], YY[s])
        over(img[s], c(0.62), m * a)
        fill = min(1, max(0, n - i))
        if fill > 0:
            over(img[s], AMBER, m * np.clip(cx - 4.3 + 8.6 * fill - XX[s] + 0.5, 0, 1) * a)
    return x + 5 * 8.4
