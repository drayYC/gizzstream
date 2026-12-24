"""One show's stage: its colors, its record, its town and building, its sign and its weather. Laid out once, then kept."""

import functools
import math
from dataclasses import dataclass

import numpy as np

from . import cuts, letters, places
from .core import blur, dim, H, mix, noise1, over, place, ramp, Rand, seed, shape, Shelf, TAU, under, W, XX, YY
from .letters import BOLD
from .looks import look
from .paper import Sheet
from .record import MX, Rosette
from .sky import SKY
from .words import fit_sign

KIND = dict(sbd="SOUNDBOARD", matrix="MATRIX", aud="AUDIENCE TAPE", fm="FM BROADCAST", webcast="WEBCAST")


@dataclass
class View:
    """What the app knows about a show. Any field may be missing."""

    band: str = ""
    code: str = ""
    date: tuple = (1, 1, 1970)
    venue: str = ""
    track: str = ""
    n: int = 1
    N: int = 1
    frac: float = 0.0
    kind: str = ""
    room: str = ""
    tapes: int = 1
    bands: int = 1
    offline: bool = False  # it plays, but nothing is coming in
    flac: bool = False  # the room was sent lossless files
    saved: bool = False  # it plays from the copy on this box
    kept: bool = False  # a favorite
    sets: tuple = ()  # the first song of every set, such as (1, 10, 21). For later: today nothing fills it in
    part: str = ""  # what begins with this song, such as "Second set" or "Encore". For later too


def layer(draw):
    """What draw(img) does, folded into (light left, color added), so that it can be laid again in one step."""
    lo, hi = np.zeros((H, W, 3), np.float32), np.full((H, W, 3), 255, np.float32)
    draw(lo)
    draw(hi)
    return (hi - lo) / 255, lo


def fold(*steps):
    """The same from its steps, in one go: (color, mask) lays a color, (None, field) darkens."""
    m = steps[0][1]
    k, c = np.ones(m.shape, np.float32), np.zeros((*m.shape, 3), np.float32)
    for color, m in steps:
        if color is None:
            k *= m
            dim(c, m)
        else:
            k *= 1 - m
            over(c, color, m)
    return np.repeat(k[..., None], 3, 2), c


def laid(img, lay_, dy=0, a=1.0):
    """Lay a folded layer on img, moved down by dy rows."""
    k, c = lay_
    dy = int(round(dy))
    if dy >= H:
        return img
    s, q = (np.s_[dy:], np.s_[: H - dy]) if dy >= 0 else (np.s_[: H + dy], np.s_[-dy:])
    if a >= 1:
        img[s] *= k[q]
        img[s] += c[q]
    else:
        img[s] = img[s] * (1 - (1 - k[q]) * a) + c[q] * a
    return img


# ------------------------------------------------------------------ one gel, shared by every show that wears it
class Gel:
    """What depends on the colors alone: the ramp, the lit and the unlit sky, the hills and the bulbs of the Dial. A click of a knob
    brings a new show but nearly always the same gel, so the next picture has little left to draw."""

    def __init__(self, stops):
        self.R = ramp([np.asarray(c, np.float32) for c in stops], 256)
        self.shelf = Shelf(48)
        self.lamp = SKY.still(self.R)

    def c(self, t):
        return self.R[int(min(1, max(0, t)) * 255)]

    @functools.cached_property
    def dark(self):
        return SKY.still(ramp([self.c(0.66), self.c(0.76), self.c(0.85), self.c(0.93), self.c(1)], 256))

    def keep(self, key, make):
        return self.shelf.get(key, make)


@functools.lru_cache(maxsize=8)
def gel_for(stops):
    return Gel(stops)


# ------------------------------------------------------------------ one show
class Night:
    """A show's stage: sky, record, town, building, sign, weather. Laid out once."""

    def __init__(self, v):
        self.v = v
        self.p = places.read(v.venue)
        self.building = places.building(self.p)
        self.land = self.p["where"] or ("road" if self.building == "road" else "hills")
        self.wx = places.weather(v.date, self.p)
        gel, ros = look(v.code, v.date)
        self.g = gel_for(tuple(tuple(float(x) for x in c) for c in gel))
        self.R = self.g.R
        self.ros = Rosette(seed(v.code, *v.date), **ros)
        rng = Rand(seed(v.code, *v.date, "stage"))
        stars = np.asarray([(rng.i(1, W - 1), rng.i(1, 66), rng.u(0.2, 0.9)) for _ in range(54)], np.float32)
        self.star_at = (stars[:, 1].astype(np.intp), stars[:, 0].astype(np.intp))
        self.star_lit = (np.clip((SKY.d[self.star_at] - 56) / 22, 0, 1) * stars[:, 2]).astype(np.float32)[:, None]
        self.bits = [(rng.u(0, W), rng.u(0, H), rng.u(0.6, 1), rng.u(0, TAU), rng.u(0, 1)) for _ in range(34 if self.wx == "snow" else 13)]
        self.seed = rng.next()
        self.lamp = self.pin(self.g.lamp.copy())
        self.shelf = Shelf(32)

    def c(self, t):
        return self.R[int(min(1, max(0, t)) * 255)]

    def pin(self, img, a=1.0):
        """Stars, where the sky is dark enough for them."""
        k = self.star_lit * a
        img[self.star_at] = img[self.star_at] * (1 - k) + np.asarray(self.c(0.12)) * k
        return img

    def keep(self, key, make):
        """What was drawn for this show, for as long as there is room: 32 things, at most about 15 MB."""
        return self.shelf.get(key, make)

    @property
    def dark(self):
        """The same sky with the lamp off."""
        return self.keep("dark", lambda: self.pin(self.g.dark.copy(), 1.3))

    # -------------------------------------------------- town
    def town(self):
        def make():
            far, trees, dots = cuts.land(self.land, Rand(self.seed))
            draw, windows, _ = cuts.BUILDINGS[self.building]
            x = np.arange(W, dtype=np.float32)
            snow = self.wx == "snow"
            ridge = under(83.5 + 1.4 * noise1(Rand(self.seed + 1), x, 2, 50))
            hall = np.maximum(ridge, shape(lambda d, ss: draw(d, ss, MX, 88)))
            front = np.maximum(under(90.5 + 1.0 * noise1(Rand(self.seed + 2), x, 2, 44)), trees)
            return (
                Sheet(far, self.c(0.54), 0.40, 3),
                Sheet(hall, self.c(0.80), 0.55, 3.2, snow=mix(self.c(0.36), (255, 255, 255), 0.5) if snow else None),
                Sheet(front, self.c(0.97), 0.5, 3.4, snow=mix(self.c(0.80), self.c(0.55), 0.75) if snow else None),
                shape(lambda d, ss: windows(d, ss, MX, 88)),
                dots,
            )

        return self.keep("town", make)

    def lights(self, img, w, on):
        if on > 0:
            over(img, (255, 180, 90), np.clip(blur(w, 2.6) * 1.1 * on, 0, 0.55))
        return over(img, np.asarray((255, 232, 170), np.float32) * on + np.asarray(self.c(0.93)) * (1 - on), w)

    # -------------------------------------------------- sign
    @functools.cached_property
    def turns(self):
        """Everything the sign has to say, in order. The first one is where the show was."""
        p, v = self.p, self.v
        say = [p["hall"]] + p["more"] if p["hall"] else []
        town = places.place_name(p)
        say += [town] if town else []
        say = say or ["On the road"]
        say = [v.part] + say if v.part else say
        out = [t for s in say if s for t in fit_sign(s)]
        for extra in (KIND.get(v.kind), v.room, "Lossless FLAC" if v.flac else None, "Saved on this box" if v.saved else None):
            out += fit_sign(extra) if extra else ()
        return out

    @functools.cached_property
    def board(self):
        """(left, width) of the sign: as wide as the widest thing it says, from the building out to the left."""
        w = max(46.0, max(BOLD.width(t, cap, 0.5) for t, cap in self.turns) + 9)
        w = round(w / 2) * 2
        return (MX - w / 2 if w <= 70 else 157 - w), w

    def sign(self, img, now, flip=1.0, old=None, on=1.0, dy=0.0, color=None):
        """now, old: (text, cap). The board turns over from old to now."""
        x0, w = self.board
        need = BOLD.width(now[0], now[1], 0.5) + 8
        if need > w:  # a notice longer than the show's own words
            x0, w = (MX - need / 2 if need <= 70 else 157 - need), need
        y = 80.5 + dy
        x1 = x0 + w
        s = np.s_[max(0, int(y) - 22) : min(H, int(y) + 24), max(0, int(x0) - 18) : W]
        if s[0].stop <= s[0].start:
            return img
        X, Y, sub = XX[s], YY[s], img[s]
        if x0 < 82 or self.building == "road":  # it stands on its own legs past the wall
            for a in ((x0 + 5, x1 - 6) if self.building == "road" else (x0 + 5,) + ((x0 + (84 - x0) / 2 + 8,) if x0 < 40 else ())):
                over(sub, self.c(0.90), np.clip(1.5 - np.abs(X - a), 0, 1) * (Y > y) * (Y < y + 14))
        bd = np.clip(np.minimum(np.minimum(X - x0, x1 - 1 - X), np.minimum(Y - (y - 6), y + 5 - Y)) + 1, 0, 1)
        lit = np.asarray((255, 236, 190), np.float32) * on + np.asarray(self.c(0.70)) * (1 - on)
        if on > 0:
            over(
                sub, (255, 196, 110), np.clip(blur(bd, 5) * (1 - bd) * on * 1.2, 0, 0.6) * np.clip((y + 9 - Y) / 4, 0, 1)
            )  # its light stops short of the song
        over(sub, lit, bd)
        ink = np.asarray(color if color is not None else (40, 14, 40), np.float32)
        for t, p in ((now, 1 - flip), (old, -flip)):
            if t is None or abs(p) >= 1:
                continue
            tx = x0 + w / 2 - BOLD.width(t[0], t[1], 0.5) / 2
            m, ox, oy = BOLD.mask(t[0], t[1], tx - math.floor(tx), 0.5)
            mx, my = math.floor(tx) + ox, oy
            q = y + t[1] / 2 + p * 11
            if letters.PROBE is not None:
                letters.PROBE.append((t[0], BOLD, t[1], tx, q, "l", 0.5))
            iy, f = math.floor(q), q - math.floor(q)
            m = np.pad(m, ((0, 1), (0, 0))) * (1 - f) + np.pad(m, ((1, 0), (0, 0))) * f
            full = place(m, mx, my + iy)[s]
            over(sub, ink, full * bd)
        return img

    # -------------------------------------------------- weather
    @functools.cached_property
    def flakes(self):
        """The weather as columns of numbers: x, y, speed, phase, size, and a color for each."""
        b = np.asarray(self.bits, np.float32)
        kinds = dict(
            snow=((255, 250, 244),),
            leaves=((255, 190, 60), (240, 100, 40), (255, 226, 120)),
            petals=((255, 214, 226), (255, 180, 206), (255, 240, 240)),
            fireflies=((236, 255, 120),),
        )
        c = kinds.get(self.wx, ((0, 0, 0),))
        return b.T, np.asarray([c[i % len(c)] for i in range(len(b))], np.float32)

    def weather(self, img, t, a=1.0, board=True):
        """Snow, leaves, petals or fireflies, all in one step. Nothing passes in front of the sign."""
        if self.wx == "none" or a <= 0:
            return img
        (x, y, sp, ph, sz), color = self.flakes
        floor = 92.0
        if self.wx == "fireflies":
            xx, yy, r = (
                (x + 9 * np.sin(t * 0.31 * sp + ph) + t * 1.2) % W,
                72 + (y % 24) + 4 * np.sin(t * 0.5 + ph * 2),
                np.full(len(x), 0.8, np.float32),
            )
            k = np.maximum(0, np.sin(t * 1.3 * sp + ph)) ** 3
        else:
            fall, sway, drift = dict(snow=(15, 5, 4), leaves=(11, 9, 7), petals=(7, 9, 7))[self.wx]
            yy, xx = (y + t * fall * sp) % (floor + 6) - 3, (
                x + sway * np.sin(t * (0.8 if self.wx == "snow" else 1.1) * sp + ph) + t * drift
            ) % W
            r = 0.42 + 0.3 * sz if self.wx == "snow" else 0.5 + 0.5 * np.abs(np.sin(t * 2.3 * sp + ph))
            k = np.clip((floor - yy) / 8, 0, 1) * (0.55 + 0.45 * sp if self.wx == "snow" else 1)
        x0, w = self.board if board else (-99, 0)
        k = np.where((xx > x0 - r) & (xx < x0 + w + r) & (yy > 74 - r) & (yy < 87 + r), 0, k) * a
        px, py = np.floor(xx).astype(np.intp), np.floor(yy).astype(np.intp)
        gx, gy = np.meshgrid(np.arange(-1, 3), np.arange(-1, 3))
        X, Y = px[:, None] + gx.ravel(), py[:, None] + gy.ravel()  # the 16 pixels round each one
        m = np.clip(r[:, None] + 0.5 - np.hypot(X - xx[:, None], Y - yy[:, None]), 0, 1) * k[:, None]
        ok = (m > 0.004) & (X >= 0) & (X < W) & (Y >= 0) & (Y < H)
        i, who = (Y * W + X)[ok], np.nonzero(ok)[0]
        flat, m = img.reshape(-1, 3), m[ok][:, None]
        flat[i] = flat[i] * (1 - m) + color[who] * m
        return img
