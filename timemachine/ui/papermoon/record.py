"""The record: rings of cut paper petals. It is the moon over every screen, the bus's hubcap, the wheel in the works, and the shutter
that opens from any picture to the next."""

import functools
import math

import numpy as np

from .core import dim, H, over, Rand, TAU, W, XX, YY

MX, MY, MR = 121.0, 38.0, 29.0  # the moon
SPIN = TAU / 16  # the paper moon turns once in 16 seconds
TN = 1024


class Rosette:
    """The record: rings of cut petals, each sheet with a smaller hole than the one in front of it."""

    def __init__(self, sd, colors, n=8, kinds=("round", "point")):
        r = Rand(sd)
        self.colors = np.asarray(colors, np.float32)  # outer sheet first, lamp last
        self.n = n
        rings = len(colors) - 1
        th = np.arange(TN) * TAU / TN
        self.curves, self.spin = [], []
        for i in range(rings):
            kind = kinds[i % len(kinds)]
            k = n * (2 if i % 3 == 1 else 1)
            u = (th * k + (i % 2) * math.pi + r.u(0, 0.3)) % TAU
            if kind == "round":
                s = np.abs(np.sin(u / 2))
            elif kind == "point":
                s = 1 - np.abs(np.sin(u / 2))
            elif kind == "wave":
                s = 0.5 + 0.5 * np.sin(u)
            elif kind == "leaf":
                s = np.abs(np.sin(u / 2)) ** 0.55
            else:  # gear
                s = np.clip(0.5 + 1.8 * np.sin(u), 0, 1)
            base = 1 - (i + 0.62) / (rings + 1.05)
            amp = 0.66 / (rings + 1.05) * (1.0 if k == n else 0.6)
            self.curves.append((base - amp / 2 + amp * s).astype(np.float32))
            self.spin.append((1.0, -0.5, 0.75)[i % 3])
        self.low, self.mean = ([float(f(c)) for c in self.curves] for f in (np.min, np.mean))
        self.table = np.concatenate(self.curves).astype(np.float32)

    def draw(self, r, ti, rot=0.0, px=0.03, lip=0.34, shade=0.48, dusk=None):
        """r: radius field, 1 at the rim. ti: angle index field. px: one pixel in units of r.
        dusk: a dark color the sheets sink into as they come close to the eye and leave the lamp behind."""
        cols = self.colors
        if dusk is not None:
            R = 1 / px
            sizes = np.array([1.0] + [float(c.mean()) for c in self.curves]) * R
            k = np.clip((sizes - 34) / 100, 0, 1)[:, None] ** 0.7
            shade_ = cols * np.array((0.34, 0.20, 0.50), np.float32)  # what is left of a color once the lamp is behind you
            cols = cols * (1 - k) + (shade_ * 0.72 + np.asarray(dusk, np.float32) * 0.28) * k
        out = np.empty(r.shape + (3,), np.float32)
        out[:] = cols[0]
        for i, c in enumerate(self.curves):
            edge = c[(ti + int(rot * self.spin[i] * TN / TAU)) % TN]
            d = (edge - r) / px  # pixels inside the hole
            cov = np.clip(d + 0.5, 0, 1)
            sh = np.clip(1 - d / 3.6, 0, 1)
            col = cols[i + 1] * (1 - shade * sh * sh)[..., None]
            rim = np.clip(1 - np.abs(d + 0.7) / 0.8, 0, 1) * lip
            out += (255 - out) * rim[..., None]
            out *= (1 - cov)[..., None]
            out += col * cov[..., None]
        return out


def polar(cx, cy, R, x=None, y=None):
    dx, dy = (XX if x is None else x) - cx, (YY if y is None else y) - cy
    return np.hypot(dx, dy) / R, (np.arctan2(dy, dx) * TN / TAU).astype(np.int32) % TN


def disc(ros, r, ti, rot, px, lip=0.34, shade=0.48, dusk=None, far=1.0):
    """The record's colors for radius r (1 at the rim) and angle index ti. Works out which sheet each pixel lies on and how dark it is there,
    and colors the whole at once. far: the largest r in the picture, so that sheets that have grown past it cost nothing."""
    cols = ros.colors
    if dusk is not None:  # sheets sink into dusk as they come close to the eye and leave the lamp behind
        sizes = np.array([1.0] + [float(c.mean()) for c in ros.curves]) / px
        k = np.clip((sizes - 34) / 100, 0, 1)[:, None] ** 0.7
        cols = cols * (1 - k) + (cols * np.array((0.34, 0.20, 0.50), np.float32) * 0.72 + np.asarray(dusk, np.float32) * 0.28) * k
    which = np.zeros(r.shape, np.intp)
    light = np.ones(r.shape, np.float32)
    rims = np.zeros(r.shape, np.float32)
    seams = []
    for i, c in enumerate(ros.curves):
        turn = int(rot * ros.spin[i] * TN / TAU)
        if far < 1 and far < float(c.min()) - 5 * px:  # the whole picture is inside this hole
            which[:], light[:], rims[:] = i + 1, 1.0, 0
            seams.clear()
            continue
        d = np.take(c, (ti + turn) & (TN - 1))
        d -= r
        d /= px  # pixels inside the hole
        inside = d >= 0.5
        sh = np.clip(1 - d / 3.6, 0, 1)
        dark = 1 - shade * sh * sh
        rim = np.clip(1 - np.abs(d + 0.7) / 0.8, 0, 1) * lip
        which[inside] = i + 1
        light = np.where(inside, dark, light)
        rims = np.where(inside, 0, np.maximum(rims, rim))
        e = np.flatnonzero((d > -0.5) & (d < 0.5))
        if e.size:
            seams.append((e, d.ravel()[e] + 0.5, i + 1, dark.ravel()[e]))
    out = np.take(cols.astype(np.float32), which, axis=0)
    dim(out, light)
    over(out, (255, 255, 255), rims)
    flat = out.reshape(-1, 3)
    for e, cov, i, dark in seams:  # soft edges
        flat[e] = flat[e] * (1 - cov)[:, None] + cols[i] * (dark * cov)[:, None]
    return out


def _known(cx, cy):
    d, ti = polar(cx, cy, 1.0)
    return d.astype(np.float32), ti, np.cos(np.arctan2(YY - cy, XX - cx) + 2.2).astype(np.float32)


KNOWN = {(MX, MY): _known(MX, MY), (W / 2, H / 2): _known(W / 2, H / 2)}  # the moon on Playing, and the middle of the screen


def know(cx, cy):
    """A middle that will be used in every picture of a scene: work out its distances and angles once."""
    if (cx, cy) not in KNOWN:
        KNOWN[cx, cy] = _known(cx, cy)
    return cx, cy


@functools.lru_cache(maxsize=8)
def _by_distance(cx, cy):
    """The pixels in order of their distance from a middle that is used again and again: (distance, angle, light, where each one is)."""
    d, ti, side = KNOWN[cx, cy]
    order = np.argsort(d, axis=None, kind="stable")
    return d.ravel()[order], ti.ravel()[order], side.ravel()[order], order


def _record(img, ros, cx, cy, r, rot, c, lit, hub, a, dusk, hollow):
    """polar_on for a middle that is known. All rings are looked up at once: how many holes a pixel lies in says which sheet it is on,
    the last of them how deep it lies in shadow, and the next one whether it is on a cut edge."""
    ds, tis, sides, order = _by_distance(cx, cy)
    at = lambda q: int(ds.searchsorted(np.float32(q)))
    n = at(r + 0.5)
    lo = at(ros.low[-1] * r - 0.5) if hollow else 0  # nothing inside the innermost hole
    n -= lo
    if n <= 0:
        return img
    cols = ros.colors
    if dusk is not None:  # sheets sink into dusk as they come close to the eye and leave the lamp behind
        k = np.clip((np.array([1.0] + ros.mean) * r - 34) / 100, 0, 1)[:, None] ** 0.7
        cols = cols * (1 - k) + (cols * np.array((0.34, 0.20, 0.50), np.float32) * 0.72 + np.asarray(dusk, np.float32) * 0.28) * k
    cols = np.asarray(cols, np.float32)
    dist, angle, rings = ds[lo : lo + n], tis[lo : lo + n], len(ros.curves)
    d = np.empty((rings + 2, n), np.float32)  # pixels inside each hole; above the first and below the last there is nothing to see
    d[0], d[-1] = 99, -99
    i = (angle[None] + np.array([int(rot * q * TN / TAU) for q in ros.spin], np.int32)[:, None]) & (TN - 1)
    i += np.arange(rings, dtype=np.int32)[:, None] * TN
    np.take(ros.table, i, out=d[1:-1])
    d[1:-1] *= r
    d[1:-1] -= dist
    which = np.count_nonzero(d[1:-1] >= 0.5, axis=0)
    i = which * n
    i += np.arange(n)
    d = d.ravel()
    here, edge = np.take(d, i), np.take(d, i + n)
    here /= -3.6
    here += 1
    np.maximum(here, 0, out=here)
    here *= here
    here *= -0.48
    here += 1  # the shadow of the sheet in front
    light = sides[lo : lo + n] * np.minimum(dist * (1.3 / r), 1)
    light *= 0.13
    light += 0.90
    rim = np.abs(edge + 0.7)
    rim *= -0.34 / 0.8
    rim += 0.34
    np.maximum(rim, 0, out=rim)
    out = np.take(cols, which, axis=0)
    # one factor and one part of white for all three channels
    here *= 1 - rim
    here *= light
    rim *= 255
    rim *= light
    out *= np.repeat(here[:, None], 3, 1)
    out += np.repeat(rim[:, None], 3, 1)
    e = np.flatnonzero((edge > -0.5) & (which < rings))  # a pixel that the next cut crosses belongs to both sheets
    if e.size:
        q = edge[e]
        dark = (1 - 0.48 * np.clip(1 - q / 3.6, 0, 1) ** 2) * light[e]
        q += 0.5
        out[e] = out[e] * (1 - q)[:, None] + cols[which[e] + 1] * (dark * q)[:, None]
    if hub > 0 and not hollow:
        k = at(0.075 * r + 0.5)
        m = (np.clip(0.075 * r - dist[:k] + 0.5, 0, 1) * hub)[:, None]
        out[:k] += (np.asarray((14, 10, 30), np.float32) - out[:k]) * m
    if lit < 1:
        g = (out @ np.asarray((0.3, 0.59, 0.11), np.float32) / 255)[:, None]
        far, near = np.asarray(c(0.86), np.float32), np.asarray(c(0.66), np.float32)
        out = out * lit + (far + g * (near - far) * 1.4) * (1 - lit)
    flat, where = img.reshape(-1, 3), order[lo : lo + n]
    k = max(0, at(r - 0.5) - lo)
    if a >= 1 and not hollow:  # only the rim mixes with what is behind it
        old = np.take(flat, where[k:], axis=0)
        out[k:] = old + (out[k:] - old) * (r - dist[k:] + 0.5)[:, None]
    else:
        m = np.full(n, a, np.float32)
        m[k:] *= np.clip(r - dist[k:] + 0.5, 0, 1)
        if hollow:
            m *= np.clip(0.5 - d[-2 * n : -n], 0, 1)
        old = np.take(flat, where, axis=0)
        out -= old
        out *= np.repeat(m[:, None], 3, 1)
        out += old
    flat[where] = out
    return img


def polar_on(img, ros, cx, cy, r, rot, c, lit=1.0, string=1.0, hub=1.0, a=1.0, sx=1.0, dusk=None, hollow=False, top=0):
    """The record, wherever and however big. c(t): the gel, for the string and for paper seen in the dark."""
    x0, x1, y0, y1 = max(0, int(cx - r - 3)), min(W, int(cx + r + 4)), max(0, int(cy - r - 3)), min(H, int(cy + r + 4))
    if x1 <= x0 or y1 <= y0:
        return img
    if string > 0 and cy - r > top and 0 <= int(cx) < W:
        s = np.s_[top : int(cy - r), int(cx)]
        img[s] += (np.asarray(c(0.95)) - img[s]) * 0.55 * string
    s = np.s_[y0:y1, x0:x1]
    sx = max(0.06, abs(sx))
    if (cx, cy) in KNOWN and sx == 1 and r >= 8 and img.shape == (H, W, 3) and img.flags.c_contiguous:
        return _record(img, ros, cx, cy, r, rot, c, lit, hub, a, dusk, hollow)
    if (cx, cy) in KNOWN and sx == 1:
        d, ti, side = KNOWN[cx, cy]
        rr, ti, side = d[s] / r, ti[s], side[s]
    else:
        rr, ti = polar(cx, cy, r, cx + (XX[s] - cx) / sx, YY[s])
        side = np.cos(np.arctan2(YY[s] - cy, XX[s] - cx) + 2.2)
    col = disc(ros, rr, ti, rot, 1 / r, dusk=dusk, far=131.0 / r if r > 120 else 1.0)
    dim(col, 0.90 + 0.13 * side * np.clip(rr * 1.3, 0, 1))
    if hub > 0:
        over(col, (14, 10, 30), np.clip((0.075 - rr) * r + 0.5, 0, 1) * hub)
    if lit < 1:
        g = (col @ np.asarray((0.3, 0.59, 0.11), np.float32) / 255)[..., None]
        col = col * lit + (np.asarray(c(0.86)) + g * (np.asarray(c(0.66)) - np.asarray(c(0.86))) * 1.4) * (1 - lit)
    m = np.clip((1 - rr) * r * (sx**0.5) + 0.5, 0, 1) * a
    if sx < 1:
        col = col * (0.55 + 0.45 * sx)
    if hollow:
        last = ros.curves[-1][(ti + int(rot * ros.spin[len(ros.curves) - 1] * TN / TAU)) & (TN - 1)]
        m = m * np.clip((rr - last) * r + 0.5, 0, 1)
    over(img[s], col, m)
    return img


# ------------------------------------------------------------------ from one picture to the next: always through the record
FAR = 1500.0  # the record this big has its innermost hole past every corner of the screen


def through(st, outside, inside, p, cx=W / 2, cy=H / 2, r0=8.0, rot=0.0):
    """The record opens like a shutter: the old picture lies outside it, the new one shows through the hole in its middle.
    p goes from 0 to 1. r0: how big the record is at 0 (the moon's size, when it opens from the moon). Run p backward to close.
    Both pictures can stand still for as long as this lasts (0.8 s): the record is what moves. (cx, cy): the moon's place or the middle."""
    if p <= 0:
        return outside
    r = r0 * (FAR / r0) ** (p * (0.6 + 0.4 * p))  # it starts at once, and speeds up as it comes at you
    if p >= 1:
        return inside
    d = KNOWN[cx, cy][0]
    if r > float(d.max()) + 1:  # the old picture is out of sight
        img = inside.copy()
    else:
        img = outside.copy()
        q = int(r + 6 + r * 0.10)
        s = np.s_[max(0, int(cy) - q) : int(cy) + q + 1, max(0, int(cx) - q) : int(cx) + q + 1]
        e = d[s] - r
        k = np.clip(1 - e / (3 + r * 0.10), 0, 1)
        k *= k
        k *= -0.55 * (e > -1)
        k += 1
        dim(img[s], k)  # the record's shadow on the picture behind it
        over(img[s], inside[s], np.clip(-e, 0, 1))
    return polar_on(img, st.ros, cx, cy, r, rot, st.c, string=0, hub=0, dusk=st.c(0.90), hollow=True)
