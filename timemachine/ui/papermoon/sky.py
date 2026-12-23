"""The sky: sheets of paper with ragged holes, nested round the lamp. Still, it is the ground of the main screens; in motion, it is the way back."""

import functools
import math

import numpy as np

from .core import dim, ease, H, over, Rand, seed, TAU, W, XX, YY
from .record import MR, MX, MY, TN


class Sky:
    """The nested sheets. `z` moves the eye along the lamp's axis: the sheets stream outward and new ones open in the middle, and a still
    sky is a flight that has stopped. On the left the holes are pulled tight round the moon: whatever the gel, the date stands on dark paper.
    """

    LN = math.log(1.30)  # each sheet's hole is 1.3 times the one behind it
    P = [-7, -3, 0, 1, 2, 3, 4, 5, 7]  # sheets in front of the first one ...
    T = [0.0, 0.10, 0.31, 0.45, 0.59, 0.71, 0.80, 0.87, 0.96]  # ... their place on the gel, 0 the lamp and 1 the front sheet ...
    TO = [0, 0, 1, 5, 10, 16, 22, 28, 34]  # ... and how far their holes lean up and to the right, in pixels
    LAP = 12  # the ragged edges repeat after this many sheets, so a flight can end where it began

    def __init__(self):
        self.r0 = MR + 8.5
        self.d = np.hypot(XX - MX, YY - MY)
        self.ti = (np.arctan2(YY - MY, XX - MX) * TN / TAU).astype(np.int32) % TN
        self.th = np.arange(TN) * TAU / TN
        self.lean = np.maximum(np.cos(self.th + 0.32).astype(np.float32), -0.12)
        k = np.clip((np.cos(self.th - math.pi - 0.10) + 0.42) / 0.95, 0, 1)
        self.pull = (1 - 0.82 * k * k * (3 - 2 * k)).astype(np.float32)
        self.wob = {}

    def edge(self, k):
        """The ragged edge of sheet k: its hole's radius in every direction, about 1."""
        k %= self.LAP
        if k not in self.wob:
            r = Rand(seed("sheet", k))
            w = sum(a * np.sin(f * self.th + r.u(0, TAU)) for f, a in ((2, 0.05), (3, 0.05), (5, 0.034), (8, 0.018)))
            self.wob[k] = (1 + w).astype(np.float32)
        return self.wob[k]

    @functools.cached_property
    def fold(self):
        """The still sky as weights: how much of the lamp's color, and of each sheet's, every pixel takes. The same for every gel."""
        lamp = np.clip((self.d - 6) * 1.1, 0, 60).astype(np.intp)
        used, parts = [], []
        ones = np.ones((H, W), np.float32)
        for k in range(0, math.ceil(-6.2) - 1, -1):
            p = float(-k)
            rad = self.r0 * math.exp(p * self.LN)
            t, off = float(np.interp(p, self.P, self.T)), float(np.interp(p, self.P, self.TO))
            hole = rad * self.edge(k)
            hole = np.where(hole > MR, MR + (hole - MR) * self.pull, hole) + off * self.lean
            e = hole[self.ti] - self.d
            sh = np.clip(1 - e / min(8.5, 0.13 * rad + 0.6), 0, 1)
            m, lip = np.clip(0.5 - e, 0, 1), np.clip(1 - np.abs(e + 0.8) / 0.9, 0, 1) * 0.34
            keep = (1 - 0.44 * min(1, rad / 26) * sh * sh) * (1 - m) * (1 - lip)
            ones = ones * keep
            parts = [q * keep for q in parts] + [m * (1 - lip), lip]
            used += [int(np.clip(t, 0, 1) * 255), int(np.clip(t - 0.2, 0, 1) * 255)]
        return lamp, ones.astype(np.float32), np.array(used), np.stack(parts, -1).astype(np.float32)

    def still(self, gel):
        """The sky at rest, in the colors of a gel (its 256 steps)."""
        lamp, ones, used, parts = self.fold
        img = np.take(gel, lamp, axis=0).astype(np.float32)
        dim(img, ones)
        img += (parts.reshape(-1, len(used)) @ np.asarray(gel, np.float32)[used]).reshape(H, W, 3)
        return img


SKY = Sky()


class FlightSky(Sky):
    """The same nested sheets, drawn as one number for each pixel (which sheet, how deep in the gel) and colored once at the end."""

    def edge_of(self, k, k0, w):
        """The ragged edge of sheet k. Near the end of a flight it eases into the shape that the still sky has."""
        if k0 is None or w <= 0:
            return self.edge(k)
        a, b = self.edge(k), self.edge(k - k0)
        return b if w >= 1 else a * (1 - w) + b * w

    @functools.cached_property
    def by_distance(self):
        """The pixels in order of their distance from the moon. What can be seen of one sheet, from just inside its own hole to the edge
        of the next larger one, is then a single stretch of them, and nothing is worked out twice."""
        order = np.argsort(self.d, axis=None, kind="stable")
        back = np.empty(len(order), np.intp)
        back[order] = np.arange(len(order))
        glow = np.exp(-((self.d / 9) ** 2)).astype(np.float32)
        y, x = np.nonzero(glow > 0.004)
        return self.d.ravel()[order], self.ti.ravel()[order], back.reshape(H, W), glow, np.s_[y.min() : y.max() + 1, x.min() : x.max() + 1]

    def fly(self, z, gels, k0=None, w=0.0, skip=()):
        """z: how many sheets have gone by. gels(k): the 256-color ramp of sheet k. skip: sheets that are left out."""
        ds, tis, back, glow, near = self.by_distance
        first, last = math.ceil(z - 6.2), math.floor(z + 6)
        n = last - first + 2
        pull = 1 - (1 - self.pull) * (1 - 0.8 * ease(z / 3) * (1 - w))  # in flight the sheets stream over the whole picture
        tone = ds - 6  # place on the gel, 0..255
        tone *= 1.1
        np.clip(tone, 0, 60, out=tone)
        which = np.full(H * W, n - 1, np.int32)
        holes = {}
        sheets = [k for k in range(last, first - 2, -1) if k not in skip]
        for k in sheets:
            p = z - k
            rad = self.r0 * math.exp(p * self.LN)
            hole = rad * self.edge_of(k, k0, w)
            holes[k] = rad, (np.where(hole > MR, MR + (hole - MR) * pull, hole) + float(np.interp(p, self.P, self.TO)) * self.lean).astype(
                np.float32
            )
        for at, k in enumerate(sheets[:-1]):
            rad, hole = holes[k]
            t = float(np.interp(z - k, self.P, self.T))
            soft = min(8.5, 0.13 * rad + 0.6)
            i0 = int(ds.searchsorted(np.float32(hole.min() - max(soft, 2.0) - 0.1)))  # further in there is neither its shadow nor its lip
            i1 = (
                int(ds.searchsorted(np.float32(holes[sheets[at + 1]][1].max() + 1.5))) if at < len(sheets) - 2 else len(ds)
            )  # further out the next sheet lies over it
            if i1 <= i0:
                continue
            q = np.s_[i0:i1]
            e = np.take(hole, tis[q])
            e -= ds[q]  # pixels inside the hole
            here = tone[q]
            sh = e / soft
            np.subtract(1, sh, out=sh)
            np.clip(sh, 0, 1, out=sh)
            sh *= sh
            sh *= 56 * min(1, rad / 26)  # a shadow is a step down the gel
            here += sh
            m = 0.5 - e
            np.clip(m, 0, 1, out=m)
            m *= t * 255 - here
            here += m
            lip = e + 0.8
            np.abs(lip, out=lip)
            lip *= -22 / 0.9
            lip += 22
            np.maximum(lip, 0, out=lip)
            here -= lip  # the lit lip of the cut
            which[q][e < 0] = k - first
        table = np.stack([gels(first + i) for i in range(n - 1)] + [gels(None)]).reshape(-1, 3).astype(np.float32)
        np.clip(tone, 0, 252, out=tone)
        which *= 256
        which += tone.astype(np.int32)
        img = np.take(table, np.take(which, back), axis=0)
        if w < 1:
            over(img[near], (255, 252, 240), glow[near] * (1 - w))
        return img


FLY = FlightSky()
