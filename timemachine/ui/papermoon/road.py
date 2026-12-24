"""The tour bus, in cut paper: a landscape in six sheets that slide past each other, and the road the bus drives on is the edge of one."""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from . import cuts, places
from .core import blur, contrast, dim, dot, H, hue_of, lch, mix, over, place, Rand, shape, TAU, to_lab, under, W, XX, YY
from .letters import BOLD, CUT, fit_to, INK, MON
from .paper import box, oak, pine
from .record import MR, MX, MY, polar_on, SPIN, TN
from .sheets import against, inks_of, ladder
from .sky import FlightSky

LAMP = (255, 214, 130)  # the light in a window
_grid = np.arange(W, dtype=np.float32)


# ------------------------------------------------------------------ long sheets that slide past
class Strip:
    """A long sheet of cut paper, kept as (light left, color added). It starts again at its end. It is cut twice, half a pixel apart,
    so slow sheets glide and still have sharp edges."""

    def __init__(self, n, y0, y1, make):
        """make(shift) draws it moved half a pixel, or not: returns k and c of (y1 - y0, n, 3)."""
        self.n, self.s = n, np.s_[y0:y1]
        self.kc = []
        for half in (0.0, 0.5):
            k, c = make(half)
            self.kc.append([np.ascontiguousarray(np.concatenate([a, a[:, : W + 1]], 1)).astype(np.float32) for a in (k, c)])

    def lay(self, img, x):
        x = (x % self.n) * 2
        i = int(x)
        k, c = self.kc[i & 1]
        i >>= 1
        sub = img[self.s]
        sub *= k[:, i : i + W]
        sub += c[:, i : i + W]
        return img


def long_mask(n, h, half, draw, ss=4, pad=60):
    """A mask n wide and h high, from draw(ImageDraw, ss), the same at both ends: what sticks out on the right comes back on the left."""
    im = Image.new("L", ((n + 2 * pad) * ss, h * ss), 0)
    draw(ImageDraw.Draw(im), ss)
    o = int(half * ss)
    m = np.asarray(im.crop((o, 0, o + (n + 2 * pad) * ss, h * ss)).resize((n + 2 * pad, h), Image.BOX), np.float32) / 255
    out = m[:, pad : pad + n].copy()
    out[:, :pad] = np.maximum(out[:, :pad], m[:, pad + n :])
    out[:, -pad:] = np.maximum(out[:, -pad:], m[:, :pad])
    return out


def blur_long(m, s):
    """Blurred, and still the same at both ends."""
    p = int(3 * s) + 2
    a = np.concatenate([m[:, -p:], m, m[:, :p]], 1)
    return blur(a, s)[:, p:-p]


def moved(m, dx, dy):
    a = np.roll(m, dx, 1)
    if dy:
        a = np.roll(a, dy, 0)
        a[:dy] = 0
    return a


def paper(m, tone, lut, lip=30, deep=26, shade=0.55, soft=3.0, drop=(2, 1)):
    """One sheet with this outline: lit along its cut edge, deeper further in, and its shadow on what lies behind."""
    core = blur_long(m, 2.6)
    t = tone + deep * np.clip(core * 2.4 - 1.5, 0, 1)
    t = t - lip * np.clip(m - moved(m, 1, 1), 0, 1) - lip * 0.35 * np.clip(m - moved(m, 0, 1), 0, 1)
    c = np.asarray(lut, np.float32)[np.clip(t, 0, len(lut) - 1).astype(int)] * m[..., None]
    k = (1 - m) * (1 - shade * np.clip(blur_long(moved(m, *drop), soft) * 1.3, 0, 1))
    return np.repeat(k[..., None], 3, 2), c


def on_top(kc, color, m):
    """Lay a color on a sheet that is still being made."""
    k, c = kc
    dim(k, 1 - m)
    over(c, color, m)
    return kc


# ------------------------------------------------------------------ the bus
class Bus:
    """The band's own bus, seen from the side. Its wheels are two little records of the show."""

    L, SSB = 104, 4  # the window it is cut in, and how much larger it is cut first
    LEANS = np.arange(-4, 5) * 2.75  # degrees
    AXLES = (-14.0, 14.5)

    def __init__(self, st):
        self.st = st
        h, c, L = hue_of(self.color(st))
        sunny = max(0, 1 - abs((h - 92 + 180) % 360 - 180) / 48)  # yellow is only yellow while it is light
        self.paint = lch(min(0.62 + 0.20 * sunny, max(0.52 + 0.22 * sunny, L)), max(c, 0.16), h)
        self.cream = lch(0.93, 0.035, hue_of(st.c(0.10))[0])
        self.dark = lch(0.17, 0.05, hue_of(st.c(0.80))[0])
        self.r = Rand(st.seed % 999331 + 5)
        self.body = [self.cut(q) for q in self.LEANS]
        self.wheels = [self.wheel(i / 8) for i in range(8)]

    @staticmethod
    def color(st):
        """The strong color of the record that stands furthest from the hills and from the road."""
        hill, land = to_lab(against(st)), to_lab(st.c(0.50))
        best, far = (228, 60, 60), -1.0
        for q in [*st.ros.colors[1:6], st.c(0.16), st.c(0.30)]:
            q = tuple(float(x) for x in q)
            lab = to_lab(q)
            chroma = float(np.hypot(lab[1], lab[2]))
            d = min(float(np.hypot(*(lab - hill)[1:])), 0.8 * float(np.hypot(*(lab - land)[1:])) + 0.06) + 0.5 * min(chroma, 0.16)
            if chroma > 0.07 and d > far:
                best, far = q, d
        return best

    def art(self):
        """The bus at four times its size, as (color picture, mask), standing at (36, 40) of a 104 x 52 window, the nose to the right."""
        s, L = self.SSB, self.L
        im = Image.new("RGB", (L * s, 52 * s), (0, 0, 0))
        m = Image.new("L", im.size, 0)
        d, dm = ImageDraw.Draw(im), ImageDraw.Draw(m)
        X, Y = 36, 40
        c8 = lambda q: tuple(int(max(0, min(255, v))) for v in q)
        P = lambda pts: [((X + a) * s, (Y + b) * s) for a, b in pts]

        def put_(pts, color):
            d.polygon(P(pts), fill=c8(color))
            dm.polygon(P(pts), fill=255)

        def box_(x0, y0, x1, y1, color, r=0.0):
            q = [(X + x0) * s, (Y + y0) * s, (X + x1) * s - 1, (Y + y1) * s - 1]
            d.rounded_rectangle(q, r * s, fill=c8(color))
            dm.rounded_rectangle(q, r * s, fill=255)

        shade = lambda q, k: tuple(v * k for v in q)
        # what is tied on the roof
        inks = inks_of(self.st, 5)
        box_(-19, -26.6, 9.5, -25.8, self.dark)
        for x in (-18, -9, 0, 9):
            box_(x - 0.4, -26.4, x + 0.4, -23.4, self.dark)
        case = inks[1] if to_lab(inks[1])[0] < 0.7 else inks[2]
        put_(
            [(-17.5, -27), (-17.8, -30.2), (-15.4, -31.4), (-12, -30.4), (-9.6, -31), (-7.2, -30), (-6.6, -28.8), (1.8, -28.6), (2.2, -27)],
            shade(case, 0.8),
        )
        put_([(-17.0, -27.8), (-17.2, -30.0), (-15.3, -30.8), (-12, -29.8), (-9.6, -30.4), (-7.6, -29.5), (-7.2, -28.4), (-9, -28)], case)
        box_(3.2, -31.6, 8.4, -27, inks[0], 0.7)
        box_(3.8, -29.6, 7.8, -29.0, self.dark)
        # the body: cream above, the show's color below, and between them a line that dips to the nose
        outline = [(-25, -4)] + [(-25 + 5.5 * (1 - math.cos(a)), -19 - 5.2 * math.sin(a)) for a in np.linspace(0, math.pi / 2, 8)]
        outline += [(-6, -24.7), (8, -24.6)] + [
            (13 + 9.0 * math.sin(a), -24.4 + 7.6 * (1 - math.cos(a))) for a in np.linspace(0, math.pi / 2, 9)
        ]
        outline += [(24.4, -12.5), (25.2, -9), (25.2, -4)]
        put_(outline, self.cream)
        low = [(-25, -4), (-25, -12.6), (11, -12.6), (17, -11.6), (21.5, -9.4), (25.1, -6.4), (25.2, -4)]
        put_(low, self.paint)
        put_(
            [
                (-25, -12.9),
                (11, -12.9),
                (17, -11.9),
                (21.5, -9.7),
                (25.1, -6.7),
                (25.1, -7.6),
                (21.6, -10.7),
                (17, -12.8),
                (11, -13.8),
                (-25, -13.8),
            ],
            shade(self.dark, 1.2),
        )
        box_(-25.4, -5.2, 25.8, -3.4, shade(self.cream, 0.86), 0.8)  # the bumper line
        for x in self.AXLES:  # the arches over the wheels
            d.ellipse([(X + x - 6.3) * s, (Y - 11.0) * s, (X + x + 6.3) * s, (Y + 1.6) * s], fill=c8(shade(self.dark, 0.8)))
        # door and a round badge
        d.line(P([(6.2, -13), (6.2, -5)]), fill=c8(shade(self.paint, 0.62)), width=int(0.5 * s))
        d.line(P([(-1.2, -13), (-1.2, -5)]), fill=c8(shade(self.paint, 0.62)), width=int(0.5 * s))
        return im, m

    WINDOWS = ((-23.2, -18.6), (-17.2, -11.6), (-10.2, -4.6), (-3.2, 2.4), (3.8, 9.4))

    def glass(self):
        """The windows as a mask, and who sits in them."""
        s, X, Y = self.SSB, 36, 40
        g, w = Image.new("L", (self.L * s, 52 * s), 0), Image.new("L", (self.L * s, 52 * s), 0)
        d, dw = ImageDraw.Draw(g), ImageDraw.Draw(w)
        for x0, x1 in self.WINDOWS:
            d.rounded_rectangle([(X + x0) * s, (Y - 21.6) * s, (X + x1) * s, (Y - 15.6) * s], 0.9 * s, fill=255)
        d.polygon(
            [((X + a) * s, (Y + b) * s) for a, b in ((11, -21.8), (14.4, -21.8), (18.6, -19.6), (21.6, -15.4), (11, -15.4))], fill=255
        )
        r = self.r
        for i, (x0, x1) in enumerate(self.WINDOWS):
            if r.u() < 0.8 or i in (1, 4):
                cx, q = (x0 + x1) / 2 + r.u(-0.9, 0.9), r.u(1.15, 1.5)
                dw.ellipse([(X + cx - q) * s, (Y - 19.0 - q) * s, (X + cx + q) * s, (Y - 19.0 + q) * s], fill=255)
                if r.u() < 0.5:  # a hat, or long hair
                    dw.rectangle(
                        [(X + cx - q - 0.8) * s, (Y - 19.5 - q * 0.4) * s, (X + cx + q + 0.8) * s, (Y - 19.0 - q * 0.4) * s], fill=255
                    )
                else:
                    dw.rectangle([(X + cx - q) * s, (Y - 19.0) * s, (X + cx + q) * s, (Y - 17.0) * s], fill=255)
                dw.rounded_rectangle([(X + cx - 2.2) * s, (Y - 17.2) * s, (X + cx + 2.2) * s, (Y - 14) * s], s, fill=255)
        dw.ellipse([(X + 14.4) * s, (Y - 20.6) * s, (X + 17.2) * s, (Y - 17.8) * s], fill=255)  # the driver
        dw.rounded_rectangle([(X + 13.0) * s, (Y - 17.6) * s, (X + 17.6) * s, (Y - 14) * s], s, fill=255)
        return g, w

    def cut(self, lean):
        """The bus at one slope of the road, as (light left, color added)."""
        if not hasattr(self, "big"):
            self.big = self.art(), self.glass()
        (im, m), (g, w) = self.big
        s, L = self.SSB, self.L
        turn = lambda q: q.rotate(lean, Image.BILINEAR, center=(36 * s, 40 * s)).resize((L, 52), Image.BOX)
        m1 = np.asarray(turn(m), np.float32) / 255
        c1 = np.asarray(turn(im), np.float32)
        g1 = np.asarray(turn(g), np.float32) / 255
        w1 = np.asarray(turn(ImageChops.multiply(g, w)), np.float32) / 255
        c = c1.copy()
        # light from the upper left: a lit top edge, a deeper belly
        up = np.clip(m1 - moved(m1, 1, 1), 0, 1)
        y, x = np.mgrid[0:52, 0:L].astype(np.float32)
        dim(c, 1.06 - 0.30 * np.clip((y - 17) / 22, 0, 1))
        over(c, (255, 250, 236), up * 0.55)
        glow = 1 - 0.22 * np.clip((y - 19) / 6, 0, 1)
        lit = np.asarray(LAMP, np.float32)[None, None] * glow[..., None]
        k = 1 - g1
        for i in range(3):
            c[..., i] = c[..., i] * k + lit[..., i] * g1
        over(c, self.dark, w1 * 0.92)
        a = math.radians(lean)
        ca, sa = math.cos(a), math.sin(a)
        X, Y = (x - 36) * ca - (y - 40) * sa, (x - 36) * sa + (y - 40) * ca
        lamp = np.clip(2.0 - np.hypot(X - 24.2, Y + 9.2), 0, 1)
        over(c, (255, 252, 230), lamp)
        tail = np.clip(1.6 - np.hypot(X + 24.6, (Y + 9.4) * 0.7), 0, 1)
        over(c, (255, 74, 50), tail)
        light = np.maximum(m1, np.maximum(lamp, tail))
        # what it throws: a shadow, the light of its windows, two lamps
        sh = np.clip(blur(moved(m1, 1, 2), 2.2) * 1.2, 0, 1) * (1 - light)
        kk = (1 - light) * (1 - 0.55 * sh)
        add = np.zeros_like(c)
        beam = (
            np.clip((X - 24.5) / 3, 0, 1)
            * np.clip((1.5 + (X - 24.5) * 0.22 - np.abs(Y + 7.6 - (X - 24.5) * 0.10)) / (1 + (X - 24.5).clip(0) * 0.05), 0, 1)
            * np.clip(1 - (X - 24.5) / 38, 0, 1) ** 1.7
        )
        for q, col in (
            (beam * 0.62, (255, 232, 170)),
            (np.exp(-((np.hypot(X - 25, Y + 9) / 5.0) ** 2)) * 0.55, (255, 236, 170)),
            (np.exp(-((np.hypot(X + 25.4, Y + 9.4) / 3.4) ** 2)) * 0.5, (255, 60, 40)),
            (np.clip(blur(np.maximum(g1, 0), 4.0) * 0.45, 0, 1), (255, 170, 80)),
        ):
            add += (q * (1 - m1))[..., None] * np.asarray(col, np.float32)
        c = c * light[..., None] + add
        return np.repeat(kk[..., None], 3, 2).astype(np.float32), c.astype(np.float32)

    def wheel(self, p):
        """The show's record, very small, on a black tire."""
        y, x = np.mgrid[-7:8, -7:8].astype(np.float32)
        d = np.hypot(x, y)
        big = np.zeros((15 * 4, 15 * 4, 3), np.float32)
        Y, X = np.mgrid[0:60, 0:60].astype(np.float32)
        X, Y = (X + 0.5) / 4 - 7.5, (Y + 0.5) / 4 - 7.5
        q = np.hypot(X, Y)
        ti = (np.arctan2(Y, X) * TN / TAU).astype(np.int32) % TN
        big = self.st.ros.draw(q / 3.9, ti, p * TAU / self.st.ros.n, 1 / 15.6)
        rec = np.clip((3.9 - q) * 4 + 0.5, 0, 1)[..., None]
        tire = np.asarray(self.dark, np.float32) * 0.62 + 14 * np.clip((X * -0.5 + Y * -0.86) / 5.4, 0, 1)[..., None]
        c = (big * rec + tire * (1 - rec)) * np.clip((5.4 - q) * 4 + 0.5, 0, 1)[..., None]
        c = c.reshape(15, 4, 15, 4, 3).mean((1, 3))
        m = np.clip(5.4 - d + 0.5, 0, 1)
        return np.repeat((1 - m)[..., None], 3, 2).astype(np.float32), c.astype(np.float32)

    def lay(self, img, x, y, slope, turn, hop=0.0):
        """Standing on the road at (x, y). slope: how much the road rises to the right. turn: how far it has driven, in pixels."""
        deg = math.degrees(math.atan(slope))
        i = int(np.clip(round((deg - self.LEANS[0]) / 2.75), 0, len(self.LEANS) - 1))
        a = math.radians(self.LEANS[i])
        _stamp(img, self.body[i], int(round(x)) - 36, int(round(y + hop)) - 40)
        w = self.wheels[int(turn / 5.4 * self.st.ros.n / TAU * 8) % 8]
        for q in self.AXLES:
            wx, wy = x + q * math.cos(a) - 4.6 * math.sin(a), y - q * math.sin(a) - 4.6 * math.cos(a)
            _stamp(img, w, int(round(wx)) - 7, int(round(wy)) - 7)
        return img


def _stamp(img, kc, x, y):
    k, c = kc
    h, w = k.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 > x0 and y1 > y0:
        q = np.s_[y0 - y : y1 - y, x0 - x : x1 - x]
        sub = img[y0:y1, x0:x1]
        sub *= k[q]
        sub += c[q]
    return img


def _open_sky(st):
    """The sky without its dark left side: there is no date to keep clear."""
    s = FlightSky()
    s.pull = np.ones_like(s.pull)
    s.lean = s.lean * 0.55
    return s.fly(0.0001, lambda k: st.R, None, 1.0)


# ------------------------------------------------------------------ the drive
class Drive:
    """The bus on its way through the tour. stops: [(date, venue line)], this show first and then the ones that came after it."""

    LEG = 17.0  # seconds from one town to the next
    FAR, MID, NEAR, ROAD, FRONT, AIR = 7.0, 13.0, 26.0, 38.0, 66.0, 4.6  # pixels a second

    def __init__(self, st, stops):
        self.st = st
        self.stops = []
        for d, v in stops:  # two nights in one hall are one stop
            p = places.read(v)
            if not self.stops or (p["hall"], p["town"]) != (self.stops[-1][1]["hall"], self.stops[-1][1]["town"]):
                self.stops.append((d, p))
        self.stops = self.stops[:4]
        self.n = max(2, len(self.stops))
        self.rng = Rand(st.seed % 999431 + 17)
        gel, other = st.R, ladder(against(st))
        self.gel, self.other = gel, other
        self.sky = st.pin(_open_sky(st))
        self.bus = Bus(st)
        self.far = self._far()
        self.mid = self._mid()
        self.near = self._near()
        self.front = self._front()
        self.pole = self._pole()
        self.clouds = self._clouds()
        self.road = self._road()

    def kind(self, k):
        p = self.stops[k % len(self.stops)][1]
        w = p["where"] or "hills"
        return "hills" if w == "road" else w

    # -------------------------------------------------- the far country: what the land looks like where the next show is
    def _far(self):
        step = int(self.FAR * self.LEG)
        n, y0, y1 = step * self.n, 40, 98
        out, lit = np.zeros((H, n), np.float32), np.zeros((H, n), np.float32)
        x = np.arange(W)
        for k in range(self.n):
            far, _, dots = cuts.land(self.kind(k), Rand(self.st.seed + k))
            if self.kind(k) in ("pines", "oaks", "hills"):  # ridges, one behind the other
                q = Rand(self.st.seed + 300 + k)
                a, b, c = q.u(0, TAU), q.u(0, TAU), q.u(0, TAU)
                far = under(
                    (76 - 8.5 * np.sin(x * 0.034 + a) - 3.6 * np.sin(x * 0.083 + b) - 1.1 * np.sin(x * 0.21 + c)).astype(np.float32)
                )
            edge = np.minimum(x, W - 1 - x)
            sink = 26 * np.clip(1 - edge / ((W - step) / 2 + 14), 0, 1) ** 2
            at = (x + step * k + (step - W) // 2) % n
            up = 7
            for i in range(W):
                s = int(sink[i])
                col = np.concatenate([far[up:, i], np.ones(up, np.float32)])
                a = np.concatenate([np.zeros(s, np.float32), col[: H - s]])
                out[:, at[i]] = np.maximum(out[:, at[i]], a)
                if dots is not None:
                    b = np.concatenate([np.zeros(s, np.float32), dots[up:, i], np.zeros(up, np.float32)])[:H]
                    lit[:, at[i]] = np.maximum(lit[:, at[i]], b)

        def make(half):
            m, w = out, lit
            if half:
                m, w = (m + np.roll(m, -1, 1)) / 2, (w + np.roll(w, -1, 1)) / 2
            kc = paper(m, 104, self.gel, lip=34, deep=24, shade=0.45, soft=2.6)
            on_top(kc, self.st.c(0.10), w * 0.85)
            return tuple(a[y0:y1] for a in kc)

        return Strip(n, y0, y1, make)

    # -------------------------------------------------- the towns: every hall of the tour, its lights on
    def _mid(self):
        st, step = self.st, int(self.MID * self.LEG)
        n, y0, y1 = step * self.n, 48, 112
        r = Rand(st.seed + 77)
        x = np.arange(n)
        p = [r.u(0, TAU) for _ in range(4)]
        hill = 87 + 3.0 * np.sin(x * TAU * self.n / n + p[0]) + 1.8 * np.sin(x * TAU * 3 * self.n / n + p[1])
        for k in range(self.n):  # flat ground under a hall
            cx = step * (k + 0.5)
            f = np.clip(1.6 - np.abs(x - cx) / 34, 0, 1)
            hill = hill * (1 - f) + 87.5 * f
        at = lambda a: float(hill[int(a) % n])
        halls = [(step * (k + 0.5), places.building(self.stops[k % len(self.stops)][1])) for k in range(self.n)]
        trees = []
        for k in range(self.n):
            for j in range(9):
                a = step * k + (j + 0.5) * step / 9 + r.u(-6, 6)
                if abs(a - step * (k + 0.5)) > 40:
                    trees.append((a, self.kind(k), r.u(9, 17), r.u(6, 11), r.next()))
        pad, f = 60, 0.84

        def outline(d, ss):
            d.polygon(
                [(0, H * ss)] + [((i + pad) * ss, at(i) * ss) for i in range(-pad, n + pad, 2)] + [((n + 2 * pad) * ss, H * ss)], fill=255
            )
            for cx, kind in halls:
                cuts.BUILDINGS[kind][0](d, ss * f, (cx + pad) / f, (at(cx) + 1.5) / f)
            for a, kind, h, w, sd in trees:
                if kind in ("pines", "rockies", "oldtown", "bay", "redrocks"):
                    pine(d, ss, a + pad, at(a) + 2, h * 1.15, w)
                elif kind not in ("desert", "egypt", "coast"):
                    oak(d, ss, Rand(sd), a + pad, at(a) + 2, h, w * 1.3)

        def windows(d, ss):
            for cx, kind in halls:
                cuts.BUILDINGS[kind][1](d, ss * f, (cx + pad) / f, (at(cx) + 1.5) / f)

        def make(half):
            m = long_mask(n, H, half, outline)
            w = long_mask(n, H, half, windows)
            kc = paper(m, 128, self.other, lip=40, deep=26, shade=0.55, soft=3.2)
            on_top(kc, (255, 176, 84), np.clip(blur_long(w, 2.4), 0, 0.45) * m)
            on_top(kc, (255, 236, 176), w)
            return tuple(a[y0:y1] for a in kc)

        return Strip(n, y0, y1, make)

    # -------------------------------------------------- the field by the road: trees of the country, and the sign for the next town
    def _near(self):
        st, step = self.st, int(self.NEAR * self.LEG)
        n, y0, y1 = step * self.n, 50, 120
        r = Rand(st.seed + 91)
        x = np.arange(n)
        p = [r.u(0, TAU) for _ in range(4)]
        field = 99 + 2.4 * np.sin(x * TAU * 2 * self.n / n + p[0]) + 1.3 * np.sin(x * TAU * 5 * self.n / n + p[1])
        at = lambda a: float(field[int(a) % n])
        base = np.clip(np.arange(H, dtype=np.float32)[:, None] - field[None] + 0.5, 0, 1).astype(np.float32)
        for k in range(self.n):  # the trees that the stage of a show has at its sides, set along the road
            trees = cuts.land(self.kind(k), Rand(st.seed + k))[1]
            for j, a in enumerate((step * (k + 0.52), step * (k + 0.80))):
                col = (np.arange(W) + int(a)) % n
                g = np.round(field[col] - 96.5).astype(int)
                for i in range(W):
                    s = g[i]
                    q = trees[max(0, -s) : H - max(0, s), i]
                    base[max(0, s) : max(0, s) + len(q), col[i]] = np.maximum(base[max(0, s) : max(0, s) + len(q), col[i]], q)
        signs = []
        for k in range(self.n):
            d, q = self.stops[k % len(self.stops)]
            town = (q["town"] or q["hall"] or "").upper()
            if town:
                signs.append((step * (k + 0.22), town, f"{MON[d[0] - 1]} {d[1]}" if not isinstance(d, str) else ""))

        def make(half):
            m = base
            if half:
                m = (m + np.roll(m, -1, 1)) / 2
            kc = paper(m, 182, self.gel, lip=46, deep=24, shade=0.6, soft=3.4)
            for cx, town, day in signs:
                self.sign(kc, n, cx - half, at(cx), town, day)
            return tuple(a[y0:y1] for a in kc)

        return Strip(n, y0, y1, make)

    def sign(self, kc, n, cx, ground, town, day):
        st = self.st
        cap, rows = next((c for c in (9.4, 8.6, 7.8, 7.0) if CUT.width(town, c, 0.4) < 84), 6.6), [town]
        if CUT.width(town, cap, 0.4) > 88 and " " in town:  # a very long name takes two lines
            words = town.split()
            cuts_ = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
            rows = list(min(cuts_, key=lambda q: max(CUT.width(t, cap, 0.4) for t in q)))
        rows = [fit_to(t, CUT, cap, 92, 0.4) for t in rows]
        w = max(max(CUT.width(t, cap, 0.4) for t in rows), BOLD.width(day, 5.2, 0.5) + 4) + 12
        tall = len(rows) * (cap + 2.6) - 2.6
        top, low = ground - 41 - (tall - cap), ground - 41 + cap + 15
        x0 = int(cx - w / 2 - 12)
        col = (np.arange(int(w) + 26) + x0) % n
        X, Y = (np.arange(int(w) + 26) + x0 - cx)[None].astype(np.float32), np.arange(H, dtype=np.float32)[:, None]
        k, c = kc[0][:, col], kc[1][:, col]
        rect = lambda a, b, y0, y1, r=0.0: np.clip(
            0.5
            + r
            - np.hypot(
                np.maximum(np.abs(X - (a + b) / 2) - (b - a) / 2 + r, 0), np.maximum(np.abs(Y - (y0 + y1) / 2) - (y1 - y0) / 2 + r, 0)
            ),
            0,
            1,
        )
        posts = np.maximum(rect(-w * 0.32 - 1, -w * 0.32 + 1, low - 2, ground + 3), rect(w * 0.32 - 1, w * 0.32 + 1, low - 2, ground + 3))
        board = rect(-w / 2, w / 2, top, low, 2.2)
        both = np.maximum(posts, board)
        sh = np.clip(blur(np.roll(np.roll(both, 2, 1), 2, 0), 2.4) * 1.2, 0, 1) * 0.5
        dim(k, 1 - sh)
        dim(c, 1 - sh)
        h, ch, L = hue_of(against(st))
        ink = lch(L, ch, h)
        while contrast(ink, (255, 226, 150)) < 4.8 and L > 0.2:  # dark enough for its letters
            L -= 0.02
            ink = lch(L, ch, h)
        for color, m in (
            (st.c(0.93), posts),
            ((255, 248, 232), board),
            (mix(ink, INK, 0.3), rect(-w / 2 + 1.4, w / 2 - 1.4, top + 1.4, low - 1.4, 1.4)),
            (ink, rect(-w / 2 + 2.4, w / 2 - 2.4, top + 2.4, low - 2.4, 1)),
        ):
            on_top((k, c), color, m)
        lines = [(t, CUT, cap, top + 4.4 + cap + i * (cap + 2.6), (255, 250, 238), 0.4) for i, t in enumerate(rows)]
        for text, face, cp, base_, color, tr in lines + [(day, BOLD, 5.2, low - 3.8, (255, 226, 150), 0.5)]:
            if text:
                a = cx - x0 - face.width(text, cp, tr) / 2
                ix = math.floor(a)
                m, ox, oy = face.mask(text, cp, a - ix, tr)
                on_top((k, c), color, place(m, ix + ox, int(round(base_)) + oy, w=k.shape[1], h=H))
        kc[0][:, col], kc[1][:, col] = k, c

    # -------------------------------------------------- close by: brush, flowers, and the poles with their wires
    def _front(self):
        st, n, y0, y1 = self.st, 460, 104, 128
        r = Rand(st.seed + 5)
        blades = [(k * n / 19 + r.u(-7, 7), r.u(8, 19), r.next()) for k in range(19)]
        x = np.arange(n)
        edge = 122 + 2.0 * np.sin(x * TAU * 3 / n) + 1.2 * np.sin(x * TAU * 7 / n + 2)

        def grass(d, ss):
            pad = 60
            d.polygon(
                [(0, H * ss)] + [((i + pad) * ss, edge[i % n] * ss) for i in range(-pad, n + pad, 2)] + [((n + 2 * pad) * ss, H * ss)],
                fill=255,
            )
            for a, h, sd in blades:
                q = Rand(sd)
                for j in range(-2, 3):
                    tip = (a + pad + j * h * 0.42 + q.u(-1.5, 1.5), 125 - h * (1 - abs(j) * 0.16) * q.u(0.8, 1.1))
                    mid = (a + pad + j * h * 0.16, 125 - h * 0.45)
                    d.polygon(
                        [
                            ((a + pad - 2.0 + j * 1.2) * ss, 128 * ss),
                            ((mid[0] - 1.5) * ss, mid[1] * ss),
                            (tip[0] * ss, tip[1] * ss),
                            ((mid[0] + 1.5) * ss, mid[1] * ss),
                            ((a + pad + 2.0 + j * 1.2) * ss, 128 * ss),
                        ],
                        fill=255,
                    )

        def make(half):
            kc = paper(long_mask(n, H, half, grass), 218, self.gel, lip=66, deep=18, shade=0.55, soft=2.4)
            return tuple(a[y0:y1] for a in kc)

        return Strip(n, y0, y1, make)

    def _pole(self):
        """A telephone pole, 28 wide, from row 26 down."""

        def draw(d, ss):
            box(d, ss, 12.7, 2, 15.3, 102)
            for y, w in ((8, 12), (15, 9)):
                box(d, ss, 14 - w, y, 14 + w, y + 1.8)
                for q in (-w + 1, -w * 0.45, w * 0.45, w - 1):
                    box(d, ss, 14 + q - 0.7, y - 2.4, 14 + q + 0.7, y)

        m = shape(draw, 40, 102)
        kc = paper(m, 226, self.gel, lip=70, deep=14, shade=0.35, soft=2.0)
        return tuple(a[:, :34].astype(np.float32) for a in kc)

    def _clouds(self):
        """Clouds cut from thin paper: each takes its tone from the sky behind it, a little deeper."""
        r, n = Rand(self.st.seed + 9), 300
        puffs = []
        for k in range(3):
            cx, cy, w = (k + 0.5) * n / 3 + r.u(-22, 22), (15, 52, 33)[k] + r.u(-3, 3), r.u(15, 27)
            for j in range(9):
                q = j / 8 * 2 - 1
                puffs.append((cx + q * w, cy - (1 - q * q) * w * 0.17 + r.u(-1, 1), (1 - 0.75 * q * q) * w * 0.22 + 2.2))
            puffs.append((cx, cy, None, w))

        def draw(d, ss):
            for q in puffs:
                if q[2] is None:
                    d.rounded_rectangle(
                        [(q[0] - q[3] * 1.12 + 60) * ss, (q[1] - 1) * ss, (q[0] + q[3] * 1.12 + 60) * ss, (q[1] + 4.6) * ss],
                        2.8 * ss,
                        fill=255,
                    )
                else:
                    cuts.disc_(d, ss, q[0] + 60, q[1], q[2])

        out = []
        for half in (0.0, 0.5):
            m = long_mask(n, H, half, draw)[:70]
            for q in puffs:  # flat underneath
                pass
            core = blur_long(m, 2.6)
            t = 34 + 20 * np.clip(core * 2.4 - 1.5, 0, 1) - 44 * np.clip(m - moved(m, 1, 1), 0, 1) - 14 * np.clip(m - moved(m, 0, 1), 0, 1)
            sh = 0.42 * np.clip(blur_long(moved(m, 2, 2), 2.8) * 1.3, 0, 1) * (1 - m)
            out.append([np.ascontiguousarray(np.concatenate([a, a[:, : W + 1]], 1)).astype(np.float32) for a in (m, t, 1 - sh)])
        d = np.hypot(XX[:70] - MX, YY[:70] - MY)
        self.glow = (np.interp(d, [0, 30, 60, 100, 150], [18, 30, 78, 138, 176])).astype(np.float32)
        return out, n

    def lay_clouds(self, img, x):
        out, n = self.clouds
        x = (x % n) * 2
        i = int(x)
        m, t, sh = (a[:, i // 2 : i // 2 + W] for a in out[i & 1])
        sub = img[:70]
        dim(sub, sh)
        over(sub, np.take(self.gel, (np.clip(self.glow + t, 0, 255)).astype(np.int32), axis=0), m)

    # -------------------------------------------------- the road
    ROWS = np.s_[92:128]

    def _road(self):
        """What lies at every depth below the road's edge, in quarters of a pixel: (light left, color added) from 10 above to 40 below."""
        st = self.st
        d = np.arange(-40, 164, dtype=np.float32) / 4
        k, c = np.ones((len(d), 3), np.float32), np.zeros((len(d), 3), np.float32)
        k *= (1 - 0.55 * np.clip(1 + d / 9, 0, 1) ** 2 * (d < 0))[:, None]

        def put_(color, m):
            m = m[:, None].astype(np.float32)
            k[:] *= 1 - m
            c[:] = c * (1 - m) + np.asarray(color, np.float32) * m

        into = np.clip(d + 0.5, 0, 1)
        tone = 206 + 22 * np.clip(d / 14, 0, 1)
        put_(st.R[np.clip(tone, 0, 255).astype(int)], into)
        put_(st.c(0.44), np.clip(1.1 - np.abs(d - 0.6), 0, 1) * 0.95)  # the cut edge, lit
        put_(st.c(0.62), np.clip(0.9 - np.abs(d - 2.6), 0, 1) * 0.5)  # and the line at the side
        put_(st.c(0.62), np.clip(0.9 - np.abs(d - 14.6), 0, 1) * 0.55)
        return k, c

    @staticmethod
    def rise(x):
        """How high the road runs, at a place along it: the row its edge is on."""
        return 106.5 + 4.2 * np.sin(x * 0.0205) + 2.3 * np.sin(x * 0.0463 + 1.0)

    def draw(self, t):
        st = self.st
        t = t + 0.06 * self.LEG
        img = self.sky.copy()
        polar_on(img, st.ros, MX, MY, MR - 3, t * SPIN, st.c)
        self.lay_clouds(img, t * self.AIR)
        self.far.lay(img, t * self.FAR)
        self.mid.lay(img, t * self.MID)
        self.near.lay(img, t * self.NEAR)
        x = _grid + t * self.ROAD
        top = self.rise(x).astype(np.float32)
        d = np.clip((YY[self.ROWS] - top) * 4 + 40.5, 0, 203).astype(np.int32)
        sub = img[self.ROWS]
        sub *= np.take(self.road[0], d, axis=0)
        sub += np.take(self.road[1], d, axis=0)
        dash = np.clip(5.5 - np.abs((x % 24) - 12) + 0.5, 0, 1).astype(np.float32)
        over(sub, st.c(0.16), np.clip(1.25 - np.abs(YY[self.ROWS] - top - 8.2), 0, 1) * dash * 0.95)
        bx = 60 + 7 * math.sin(t * 0.23)
        a = bx + t * self.ROAD
        slope = -float(self.rise(a + 14) - self.rise(a - 14)) / 28
        self.bus.lay(
            img, bx, float(self.rise(a)) + 4.6, slope, t * self.ROAD, hop=-0.8 * max(0, math.sin(t * 6.1)) * (math.sin(t * 0.9) > 0.3)
        )
        y = float(self.rise(a - 26))
        for i in range(3):
            q = (t * 1.3 + i / 3) % 1
            dot(img, bx - 27 - 15 * q, y - 2.5 - 7 * q, 1.0 + 2.9 * q, st.c(0.26 + 0.3 * q), a=0.75 * (1 - q) ** 0.7)
        st.weather(img, t, board=False)
        self.front.lay(img, t * self.FRONT)
        gap = 236  # the poles, and the wires between them
        o = (t * self.FRONT) % gap
        for w, (y, e) in enumerate(((33.4, -11), (33.4, 11), (40.4, -8))):
            u = ((_grid + o - e) % gap) / gap
            yy = y + 4 * 17 * u * (1 - u)
            i = np.floor(yy).astype(int)
            f = (yy - i).astype(np.float32)[:, None]
            col = np.asarray(st.c(0.93), np.float32)
            for j, m in ((0, (1 - f) * 0.62), (1, f * 0.62)):
                img[i + j, np.arange(W)] = img[i + j, np.arange(W)] * (1 - m) + col * m
        for x0 in (-o, gap - o):
            _stamp(img, self.pole, int(round(x0)) - 14, 26)
        return np.minimum(img, 255, out=img)
