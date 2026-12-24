"""The way back: SELECT on the Dial, the flight, and the landing on the stage. It can be any length, because a show can take any time to load."""

import math
import re
import time

import numpy as np

from .core import blur, dim, ease, out_back, out_cubic, over, shift, XX, YY
from .dial import bus, hills, wire, years_of
from .letters import AMBER, BOLD, INK, line_mask
from .looks import gel_of_year
from .night import laid, layer
from .playing import playing
from .record import MR, MX, MY, polar_on, SPIN
from .sky import FLY
from .standing import band_line, date_block, song, strip

SPEED = 7.0  # sheets a second in full flight
AWAY, LAND = 9, 30  # frames: the street falls away, the landing
FAR = 6.0  # sheets still to go when the landing starts
SHORT = 24  # the flight is never shorter than this
FLICKER = (0, 0, 0.5, 0.15, 0, 0.7, 1)  # the lamps of the hall come on, one step for each twentieth of a second


class Trip:
    """frame(i, land): i counts from SELECT in twentieths of a second (it may lie between two); land is the moment the sound was ready, or None
    while the box still waits."""

    def __init__(self, st, now=2026, days=(), counts=None, label=None):
        self.st, self.now, self.days, self.counts, self.label = st, now, frozenset(days), counts or {}, label
        y = st.v.date[2]
        self.y, self.gels = y, {}
        self.kY = max(6, min(15, 5 + abs(now - y) / 5))  # sheets until the count is home
        self.z = [0.0]
        self.k0 = None
        self.now_z = self.now_w = 0.0

    def at(self, i):
        """Sheets gone by at moment i, before the landing."""
        k = int(i)
        while len(self.z) <= k + 1:
            self.z.append(self.z[-1] + SPEED / 20 * ease(len(self.z) / 11))
        return self.z[k] + (self.z[k + 1] - self.z[k]) * (i - k)

    def gel(self, k):
        if k is None:  # the light at the very back: it turns with the sheets that come out of it
            f = ease(self.now_z / 3) * (1 - self.now_w)
            return self.st.R * (1 - f) + self.gel(math.floor(self.now_z + 7)) * f if f > 0 else self.st.R
        if self.k0 is not None and k >= self.k0 or k <= 0:
            return self.st.R
        if k not in self.gels:
            f = min(1, k / self.kY)
            self.gels[k] = gel_of_year(self.now - (self.now - self.y) * f)
        return self.gels[k]

    def piece(self, name, lamp=0.0):
        """A piece of the stage that comes up at the landing, as a folded layer. Made once."""
        st = self.st
        far, hall, front, windows, _ = st.town()
        draw = dict(
            far=far.lay,
            house=lambda im: st.lights(hall.lay(im), windows, lamp),
            front=front.lay,
            sign=lambda im: st.sign(im, st.turns[0], 1.0, None, lamp),
        )
        return st.keep(("rise", name, lamp), lambda: layer(draw[name]))

    def prepare(self, rest=0.005):
        """The stage and every piece of it, for a thread of its own during the flight. The landing waits until this is done.
        rest: seconds between two pieces, so that the drawing gets its turn."""
        jobs = [lambda: playing(self.st, 0.0), lambda: self.piece("far"), lambda: self.piece("front")]
        for lamp in sorted(set(FLICKER)):
            jobs += [lambda lamp=lamp: self.piece("house", lamp), lambda lamp=lamp: self.piece("sign", lamp)]
        for job in jobs:
            job()
            time.sleep(rest)

    def frame(self, i, land=None):
        st, v = self.st, self.st.v
        if land is not None:
            land = max(SHORT, land)
        landing = land is not None and i >= land
        if landing:
            if self.k0 is None:
                self.k0 = math.floor(self.at(land) + FAR)
            z0 = self.at(land)
            u = min(1.0, (i - land + 1) / LAND)
            far = self.k0 - z0
            q = SPEED / 20 * LAND / far
            z = z0 + far * (1 - (1 - u) ** max(1.2, q))
            w = ease(u * 2.4)
        else:
            z, u, w = self.at(i), 0.0, 0.0
        if landing and u >= 1:
            img = st.lamp.copy()
        else:
            self.now_z, self.now_w = z, w
            # the still sky has no sheet this close to the moon, so none shows up there when a flight starts or ends
            img = FLY.fly(z, self.gel, self.k0, w, (1,) if self.k0 is None else (1, self.k0 + 1))
            if i < 7:  # the still sky melts into the flight
                m = ease((i + 1) / 8)
                img = st.lamp * (1 - m) + img * m
            if u > 0.8:  # the last of the way melts into the still sky
                m = ease((u - 0.8) / 0.2)
                img = img * (1 - m) + st.lamp * m
        # the moon you left by, opening over you
        r_out = MR * math.exp(z * FLY.LN)
        if r_out < 330:
            polar_on(
                img, st.ros, MX, MY, r_out, z * 0.16, st.c, string=max(0, 1 - z * 3), hub=max(0, 1 - z * 2.5), dusk=st.c(0.90), hollow=True
            )
        if not landing:  # the one you are going to, a point of light
            polar_on(img, st.ros, MX, MY, min(5.0, 1.2 + z * 0.25), i * 0.12, st.c, string=0, hub=0, a=min(1, max(0, (z - 2) / 3)))
        else:
            r = 5.0 + (MR - 5.0) * out_back(min(1, u * 1.15), 0.7)
            polar_on(
                img,
                st.ros,
                MX,
                MY,
                r,
                i * 0.12 * (1 - u) + i / 20 * SPIN * u,
                st.c,
                string=ease((u - 0.75) / 0.2),
                hub=ease((u - 0.5) / 0.3),
            )
        # the Dial's street falls out of the frame
        if i < AWAY and self.counts:
            laid(
                img,
                st.keep(
                    ("away", self.days, tuple(sorted(self.counts.items()))),
                    lambda: layer(lambda im: street(im, st, self.days, self.counts)),
                ),
                62 * ((i + 1) / AWAY) ** 2,
            )
        lamp = 0.0
        if landing:
            j = i - land
            k = lambda a, n: min(1.0, max(0.0, (j - a) / n))
            lamp = FLICKER[min(6, max(0, int(j - 26)))]
            if j > 8:
                laid(img, self.piece("far"), 58 * (1 - out_cubic(k(8, 14))))
            dy = 60 * (1 - out_back(k(13, 13), 0.9))
            if j > 13:
                laid(img, self.piece("house", lamp), dy)
            if j > 17:
                laid(img, self.piece("front"), 44 * (1 - out_cubic(k(17, 11))))
            if j > 13:
                laid(img, self.piece("sign", lamp), dy)
            if j > 28:
                st.weather(img, i / 20, k(28, 12))
        f = min(1.0, z / self.kY)
        f = 1 - (1 - f) ** 1.6
        yr = self.y if landing and u > 0.3 or f >= 1 else round(self.now - (self.now - self.y) * f)
        name = self.label if self.label and not landing else None
        laid(img, st.keep(("name", name), lambda: layer(lambda im: band_line(im, st, text=name))))
        date_block(img, v.date, year=self.y if i < 2 else yr)
        if landing:
            if j > 25:
                song(img, st, a=ease(k(25, 7)), dy=round(6 * (1 - out_cubic(k(25, 8)))))
            if j > 29:
                strip(img, st, 0.0, a=ease(k(29, 7)))
        return img

    @staticmethod
    def length(land):
        """Frames from SELECT until Playing takes over."""
        return max(SHORT, land) + LAND + 11


def street(img, st, days, counts):
    """The Dial's lower half on its own."""
    line, at = years_of(counts)
    hill, ground = hills(st, counts, 1.0)
    laid(img, hill)
    wire(img, st, days, st.v.date[1])
    laid(img, ground)
    if st.v.date[2] in at:
        bus(img, st, min(151.0, max(9.0, at[st.v.date[2]])), line)
    return img


def travel(st, p, label=None, now=2026):
    """One picture from the middle of a flight, p of the way there. (picture, year)"""
    t = Trip(st, now, label=label)
    i = next((i for i in range(200) if t.at(i) >= t.kY * p), 20)
    return t.frame(i), None


def hold(img, st, text, p):
    """A strip of paper over the top line that fills while a button is held."""
    t = "Hold: " + re.sub(r"^hold:\s*", "", text, flags=re.I)
    q = next((c for c in (8, 7.6, 7.2) if BOLD.width(t.upper(), c, 0.4) <= 146), 7)
    s = np.s_[0:24, :]
    X, Y = XX[s], YY[s]
    e = np.minimum(np.minimum(X + 9, 160 - X - np.abs(Y - 8.5) * 0.5), np.minimum(Y - 1, 16 - Y))
    m = np.clip(e + 0.5, 0, 1)
    sub = img[s]
    dim(sub, 1 - np.clip(blur(shift(m, 0, 1), 2) * 0.8, 0, 0.65))
    over(sub, st.c(0.93), m)
    over(sub, AMBER, m * np.clip(p * 160 - X + 0.5, 0, 1))
    a = line_mask(t.upper(), BOLD, q, 6, 8.5 + q / 2, "l", 0.4)[s]
    left = np.clip(p * 160 - X + 0.5, 0, 1)
    over(sub, INK, a * (1 - left))
    over(sub, (50, 20, 20), a * left)
    img[s] = sub
    return img
