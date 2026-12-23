"""The paper sea: rows of cut waves on a toy stage, each on its own crank, a boat between them, and something large that lives below."""

import math

import numpy as np
from PIL import Image, ImageDraw

from .core import dot, from_lab, H, hue_of, lch, Rand, TAU, to_lab, W, XX, YY
from .looks import from_palette
from .paper import box
from .record import know, polar_on, SPIN
from .road import _stamp, long_mask, moved, on_top, paper, Strip
from .sheets import against, inks_of, ladder, shades, Stack


def bez(*p, n=9):
    t = np.linspace(0, 1, n)[:, None]
    a, b, c, d = (np.asarray(q, float) for q in p)
    return a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t * t * (1 - t) + d * t**3


# one wave, one long and one high: up its back, over the top, round the curl, and down its hollow front
CREST = np.concatenate(
    [
        bez((0, 0), (0.30, 0), (0.40, 1.0), (0.62, 1.0)),
        bez((0.62, 1), (0.79, 1.0), (0.92, 0.74), (0.87, 0.44))[1:],
        bez((0.87, 0.44), (0.85, 0.62), (0.73, 0.72), (0.665, 0.50))[1:],
        bez((0.665, 0.50), (0.60, 0.24), (0.76, 0), (1, 0))[1:],
    ]
)


def water_of(st):
    """The color of the water: the record's paper that stands furthest from the sky. A sky made from a palette has all its colors in it, so
    there the water takes the coolest of them."""
    if not from_palette(st.v.code):
        return against(st)
    papers = [tuple(float(x) for x in c) for c in st.ros.colors[1:6] if hue_of(c)[1] > 0.05]
    return min(papers, key=lambda c: abs((hue_of(c)[0] - 235 + 180) % 360 - 180)) if papers else against(st)


class Sea:
    ROWS = [  # (where the water stands, how high a wave is, how long, pixels a second, the size of its crank)
        (69, 3.2, 17, 3.0, 1.0),
        (74, 4.6, 24, -3.8, 1.4),
        (80, 6.6, 33, 4.8, 2.0),
        (88, 9.2, 45, -6.0, 2.7),
        (97, 12.4, 60, 7.4, 3.5),
        (108, 15.5, 80, -9.4, 4.4),
        (120, 19.0, 107, 12.0, 5.2),
    ]
    BOAT, BEAST = 3, 5  # they pass behind these rows

    def __init__(self, st):
        self.st = st
        r = Rand(st.seed % 999377 + 23)
        r.next()
        self.ph = [r.u(0, TAU) for _ in range(9)]
        self.water = water_of(st)
        gel, water = st.R, ladder(self.water)
        d = np.hypot(XX - W / 2, YY - 44)
        th = np.arctan2(YY - 44, XX - W / 2)
        p = [r.u(0, TAU) for _ in range(3)]
        d = d * (1 + 0.05 * np.sin(3 * th + p[0]) + 0.035 * np.sin(5 * th + p[1]))
        self.sky = Stack(gel, tones=(214, 196, 176, 154, 130, 106, 84, 64, 46, 32), soft=6).draw(
            np.maximum(0.02, 10.2 - (d - 24) / 9.4).astype(np.float32)
        )
        at = [(r.i(1, W - 1), r.i(1, 62), r.u(0.25, 0.95)) for _ in range(60)]
        for x, y, q in at:
            k = q * min(1, max(0, (d[y, x] - 62) / 24))
            self.sky[y, x] = self.sky[y, x] * (1 - k) + np.asarray(st.c(0.10)) * k
        self.rows = []
        for k, (y, h, w, v, _) in enumerate(self.ROWS):
            tone = np.interp(k, [0, 6], [66, 196])
            self.rows.append(self.row(y, h, w, v < 0, tone, water if k % 2 == 0 else self.between(gel, water)))
        far = (
            1.12 - 0.36 * np.clip(np.abs(XX[64:] - W / 2) / (30 + (YY[64:] - 60) * 0.7) - 0.55, 0, 1) ** 0.8
        )  # the path of the moon on the water
        far = 1 + (far - 1) * np.clip((YY[64:] - 65) / 14, 0, 1)
        self.light = np.repeat(far[..., None], 3, 2).astype(np.float32)
        self.boat = [self.ship(a) for a in np.arange(-4, 5) * 2.5]
        self.beast = self.serpent() if (r.u() < 0.5) or st.v.code == "KingGizzardAndTheLizardWizard" else self.whale()
        self.way = r.pick((-1, 1))
        know(W / 2, 44.0)

    @staticmethod
    def between(a, b):
        """A gel between two: the water where it takes the color of the sky."""
        la, lb = to_lab(np.asarray(a, np.float32)), to_lab(np.asarray(b, np.float32))
        return np.clip(from_lab(la * 0.45 + lb * 0.55), 0, 255).astype(np.float32)

    def row(self, y, h, w, left, tone, lut):
        n = w * max(1, round(170 / w))
        y0, y1 = int(y - h - 4), H + 12
        pts = CREST[::-1] * (-1, 1) + (1, 0) if left else CREST

        def draw(d, ss, up=0.0):
            p = 60
            k = -math.ceil(p / w) - 1
            line = []
            while k * w < n + 2 * p:
                line += [((k * w + a * w + p - math.floor(p / w) * 0) * ss, (y + up - b * h - y0) * ss) for a, b in pts]
                k += 1
            d.polygon([(line[0][0], (y1 - y0) * ss)] + line + [(line[-1][0], (y1 - y0) * ss)], fill=255)

        out = []
        for up in (0.0, 0.5):

            def make(half):
                m = long_mask(n, y1 - y0, half, lambda d, ss: draw(d, ss, up))
                kc = paper(m, tone, lut, lip=52, deep=34, shade=0.55, soft=2.0 + h * 0.10, drop=(1, 1))
                q = max(2, int(round(1.6 + h * 0.11)))  # a line that follows the edge, further in
                line = np.clip(np.minimum(moved(m, 0, q), moved(m, 1, q)) - np.minimum(moved(m, 0, q + 1), moved(m, 1, q + 1)), 0, 1)
                on_top(kc, np.asarray(lut)[int(max(0, tone - 40))], line * 0.62)
                return kc

            s = Strip(n, 0, y1 - y0, make)
            out.append(s)
        return y0, out

    def lay_row(self, img, k, t):
        y0, two = self.rows[k]
        _, _, _, v, a = self.ROWS[k]
        q = t * 1.35 + k * 1.15 + self.ph[0]
        x = -v * t - a * 1.5 * math.sin(q)
        dy = a * math.cos(q) * 2
        i = int(math.floor(dy))
        s = two[i & 1]
        top = y0 + (i >> 1)
        k_, c = s.kc[int((x % s.n) * 2) & 1]
        j = int((x % s.n) * 2) >> 1
        a0, a1 = max(0, top), min(H, top + k_.shape[0])
        sub = img[a0:a1]
        sub *= k_[a0 - top : a1 - top, j : j + W]
        sub += c[a0 - top : a1 - top, j : j + W]

    # -------------------------------------------------- what is on the water
    def cutout(self, parts, w, h, lean=0.0, foot=(0, 0), ss=4, shade=0.45):
        """A few sheets one over the other, turned together. parts: (draw, tone or color, lut)."""
        k, c = np.ones((h, w, 3), np.float32), np.zeros((h, w, 3), np.float32)
        for draw, tone, lut in parts:
            im = Image.new("L", (w * ss, h * ss), 0)
            draw(ImageDraw.Draw(im), ss)
            if lean:
                im = im.rotate(lean, Image.BILINEAR, center=(foot[0] * ss, foot[1] * ss))
            m = np.asarray(im.resize((w, h), Image.BOX), np.float32) / 255
            m[0], m[:, 0], m[:, -1] = 0, 0, 0
            if lut is None:
                q = [np.repeat((1 - m)[..., None], 3, 2), np.asarray(tone, np.float32) * m[..., None]]
            else:
                q = paper(
                    m, tone, lut, lip=9 if len(lut) == 64 else 44, deep=9 if len(lut) == 64 else 22, shade=shade, soft=1.8, drop=(1, 1)
                )
            c = c * q[0] + q[1]
            k = k * q[0]
        return k.astype(np.float32), c.astype(np.float32)

    def ship(self, lean):
        """A small boat of folded paper with two sails and a lamp at its mast."""
        st = self.st
        ink = inks_of(st, 5)
        warm = [q for q in ink if to_lab(q)[0] < 0.85] or ink
        hull = max(warm, key=lambda q: float(np.hypot(*to_lab(q)[1:])))
        sail, stripe = lch(0.93, 0.03, hue_of(st.c(0.1))[0]), self.water
        X, Y = 24, 40
        P = lambda pts: (lambda d, ss: d.polygon([((X + a) * ss, (Y + b) * ss) for a, b in pts], fill=255))
        dark = st.c(0.93)
        parts = [
            (lambda d, ss: box(d, ss, X - 0.8, Y - 35, X + 0.8, Y - 4), 40, shades(dark)),
            (P([(1.6, -34), (1.6, -34), (7, -30), (11.5, -23), (14, -14), (14.6, -9.5), (1.6, -8.5)]), 18, shades(sail)),
            (P([(1.6, -20.5), (13, -18.2), (14.1, -13.6), (1.6, -15.5)]), 18, shades(stripe)),
            (P([(-1.8, -31), (-6, -25), (-10, -17), (-12.4, -9.5), (-1.8, -9)]), 22, shades(sail)),
            (P([(0.8, -35.4), (0.8, -39), (8.4, -37.2)]), 16, shades(hull)),
            (P([(-17.5, -9.4), (-13, -7.4), (13, -7.4), (18.5, -10.4), (14.6, 0), (12, 5), (-11, 5), (-14.4, 0)]), 20, shades(hull)),
            (
                P([(-16.4, -6.0), (-13, -4.6), (13.4, -4.6), (17.0, -6.6), (16.4, -4.6), (13.2, -3.0), (-13, -3.0), (-15.6, -4.2)]),
                14,
                shades(sail),
            ),
        ]
        k, c = self.cutout(parts, 50, 50, lean, (X, Y))
        y, x = np.mgrid[0:50, 0:50].astype(np.float32)
        a = math.radians(lean)
        lx, ly = X - 14.6 * math.cos(a) - 12.6 * math.sin(a), Y - 12.6 * math.cos(a) + 14.6 * math.sin(a)
        d = np.hypot(x - lx, y - ly)
        on_top((k, c), (255, 244, 206), np.clip(1.9 - d, 0, 1))
        c += np.exp(-((d / 4.6) ** 2))[..., None] * np.asarray((150, 96, 34), np.float32)
        return k, c

    def hide(self):
        """The creature's color: strong, and neither the water's nor the boat's."""
        st = self.st
        chroma = lambda q: float(np.hypot(*to_lab(q)[1:]))
        off = lambda a, b: float(np.hypot(*(to_lab(a) - to_lab(b))[1:]))
        pool = [tuple(float(x) for x in q) for q in st.ros.colors[1:6]] + [st.c(0.18), st.c(0.34), st.c(0.46)]
        hull = max([q for q in inks_of(st, 5) if to_lab(q)[0] < 0.85] or inks_of(st, 5), key=chroma)
        best = max(pool, key=lambda q: min(off(q, self.water), 0.16) + 0.8 * min(off(q, hull), 0.12) + 0.5 * min(chroma(q), 0.16))
        h, c, L = hue_of(best)
        return shades(lch(min(0.80, max(0.56, L)), max(0.12, c), h))

    def serpent(self):
        """Humps that follow each other, a head in front."""
        lut = self.hide()

        def hump(r0, w):
            def draw(d, ss):
                d.pieslice([(24 - r0) * ss, (30 - r0) * ss, (24 + r0) * ss, (30 + r0) * ss], 180, 360, fill=255)
                d.rectangle([(24 - r0) * ss, 30 * ss, (24 + r0) * ss, 60 * ss], fill=255)
                for k in range(7):  # fins down its back
                    a = math.radians(200 + k * 24)
                    x, y = 24 + r0 * math.cos(a), 30 + r0 * math.sin(a)
                    d.polygon(
                        [
                            (x * ss - 2.6 * ss * math.sin(a), y * ss + 2.6 * ss * math.cos(a)),
                            ((x + 4.6 * math.cos(a - 0.5)) * ss, (y + 4.6 * math.sin(a - 0.5)) * ss),
                            (x * ss + 2.6 * ss * math.sin(a), y * ss - 2.6 * ss * math.cos(a)),
                        ],
                        fill=255,
                    )

            def hole(d, ss):
                q = r0 - w
                d.pieslice([(24 - q) * ss, (31 - q) * ss, (24 + q) * ss, (31 + q) * ss], 180, 360, fill=255)
                d.rectangle([(24 - q) * ss, 31 * ss, (24 + q) * ss, 60 * ss], fill=255)

            return draw, hole

        out = []
        for r0, w in ((15, 9), (13, 8), (10.5, 6.6), (7.5, 5)):
            a, b = hump(r0, w)

            im = Image.new("L", (48 * 4, 60 * 4), 0)
            a(ImageDraw.Draw(im), 4)
            h = Image.new("L", im.size, 0)
            b(ImageDraw.Draw(h), 4)
            m = (
                np.clip(
                    np.asarray(im.resize((48, 60), Image.BOX), np.float32) - np.asarray(h.resize((48, 60), Image.BOX), np.float32), 0, 255
                )
                / 255
            )
            m[:, 0] = m[:, -1] = 0
            kc = paper(m, 24, lut, lip=12, deep=12, shade=0.4, soft=2.0, drop=(1, 1))
            out.append(tuple(q.astype(np.float32) for q in kc))

        def head(d, ss):
            d.line(
                [(q[0] * ss, q[1] * ss) for q in bez((14, 60), (12, 34), (14, 16), (27, 15), n=14)], fill=255, width=9 * ss, joint="curve"
            )
            d.ellipse([20 * ss, 8.5 * ss, 34 * ss, 21 * ss], fill=255)
            d.polygon([(28 * ss, 10 * ss), (42 * ss, 14.6 * ss), (43 * ss, 17.6 * ss), (29 * ss, 20.6 * ss)], fill=255)
            for k in range(4):
                x, y = (10.4, 41 - k * 9) if k < 3 else (15, 13)
                d.polygon([(x * ss, (y + 4) * ss), ((x - 5.4) * ss, (y - 3) * ss), ((x + 1.5) * ss, (y - 3.6) * ss)], fill=255)
            d.polygon([(23 * ss, 10 * ss), (19 * ss, 2 * ss), (28 * ss, 9 * ss)], fill=255)

        kc = self.cutout([(head, 24, lut)], 48, 60)
        y, x = np.mgrid[0:60, 0:48].astype(np.float32)
        on_top(kc, (255, 246, 220), np.clip(2.3 - np.hypot(x - 28.4, y - 13), 0, 1))
        on_top(kc, (20, 14, 40), np.clip(1.4 - np.hypot(x - 28.9, y - 13), 0, 1))
        return [kc] + out

    def whale(self):
        """Its back, and then its tail."""
        lut = self.hide()

        def back(d, ss):
            d.ellipse([2 * ss, 14 * ss, 78 * ss, 74 * ss], fill=255)
            d.polygon([(60 * ss, 20 * ss), (69 * ss, 11 * ss), (68 * ss, 27 * ss)], fill=255)

        def tail(d, ss):
            pts = np.concatenate(
                [
                    bez((21, 60), (22, 40), (23, 30), (22, 22)),
                    bez((22, 22), (16, 20), (6, 16), (2, 5)),
                    bez((2, 5), (12, 6), (20, 8), (24, 15)),
                    bez((24, 15), (28, 8), (36, 6), (46, 5)),
                    bez((46, 5), (42, 16), (32, 20), (27, 22)),
                    bez((27, 22), (27, 32), (29, 44), (32, 60)),
                ]
            )
            d.polygon([(a * ss, b * ss) for a, b in pts], fill=255)

        b = self.cutout([(back, 26, lut)], 82, 60)
        y, x = np.mgrid[0:60, 0:82].astype(np.float32)
        on_top(b, (255, 246, 220), np.clip(1.9 - np.hypot(x - 15, y - 34), 0, 1))
        on_top(b, (20, 14, 40), np.clip(1.1 - np.hypot(x - 15, y - 34), 0, 1))
        return [b, self.cutout([(tail, 26, lut)], 48, 60)]

    def surface(self, img, t):
        """Whatever lives down there comes up now and then."""
        n, q = divmod(t + 6, 21.0)
        if q > 11:
            return
        way = 1 if (int(n) + int(self.way > 0)) % 2 else -1
        up = lambda a: max(0.0, math.sin(min(1, max(0, a)) * math.pi)) ** 0.7
        flip = (lambda kc: kc) if way > 0 else (lambda kc: tuple(a[:, ::-1] for a in kc))
        if len(self.beast) == 2:  # the whale breathes, dives, and shows its tail
            x = 80 - way * (44 - q * 8)
            b, tail = self.beast
            y = 116 - 48 * up(q / 6.2)
            _stamp(img, tuple(a[:, ::-1] for a in b) if way > 0 else b, int(round(x)) - 41, int(round(y)))
            if 1.4 < q < 4.6:
                self.spout(img, x + way * 14, y + 15, q - 1.4)
            _stamp(img, tail if way > 0 else flip(tail), int(round(x + way * 8)) - 24, int(round(118 - 54 * up((q - 5.4) / 5.0))))
        else:
            for i, kc in reversed(list(enumerate(self.beast))):
                a = q - i * 1.15
                x = 80 - way * (62 - q * 12) - way * i * (21 - i)
                rise = up(a / 6.6) * (56 if i == 0 else 47) + 3 * math.sin(t * 3 - i * 1.3) * (a > 0)
                if a > 0:
                    _stamp(img, flip(kc), int(round(x)) - 24, int(round(122 - max(0, rise))))

    def spout(self, img, x, y, q):
        for i in range(10):
            a = (q * 1.5 + i / 10) % 1
            s = -1 if i % 2 else 1
            dot(
                img,
                x + s * (2 + i % 3) * 3.2 * a,
                y - 17 * 4 * a * (1 - a) * (0.7 + 0.1 * (i % 4)),
                1.5 - 0.6 * a,
                self.st.c(0.05),
                a=0.9 * (1 - a) ** 0.4 * min(1, (3.2 - q) * 2),
            )

    def draw(self, t):
        st = self.st
        img = self.sky.copy()
        polar_on(img, st.ros, W / 2, 44.0, 27, t * SPIN, st.c, string=0)
        for k in range(len(self.rows)):
            if k == self.BOAT:
                span = 236.0
                u = (t * 5.2 + 104) % (2 * span)
                go = u if u < span else 2 * span - u
                x = go - 38
                q = t * 1.35 + (k - 0.5) * 1.15 + self.ph[0]
                lean = 7 * math.sin(q * 0.9) + 2 * math.sin(t * 2.3)
                i = int(np.clip(round(lean / 2.5) + 4, 0, 8))
                kc = self.boat[i]
                if u >= span:
                    kc = tuple(a[:, ::-1] for a in kc)
                _stamp(img, kc, int(round(x)) - (24 if u < span else 25), int(round(83 + 3.0 * math.cos(q))) - 40)
            if k == self.BEAST:
                self.surface(img, t)
            self.lay_row(img, k, t)
        img[64:] *= self.light
        np.minimum(img, 255, out=img)
        return st.weather(img, t, board=False)
