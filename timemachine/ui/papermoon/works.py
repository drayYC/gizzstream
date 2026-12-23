"""The works inside the time machine: paper gears that really mesh, with the show's record on the wheel that drives them all."""

import math

import numpy as np

from .core import dim, H, over, Rand, TAU, to_lab, W, XX, YY
from .record import know, polar_on
from .sheets import inks_of, shades, Stack

TH = 512  # steps of a full turn: half a pixel at the rim of the largest wheel


class Gear:
    """One wheel, drawn once in its own polar coordinates. Turning it is only a matter of reading it from another angle; the light stays
    where it is, because an edge knows whether it runs round the wheel or outward."""

    TALL = 3.3  # how far a tooth stands out from the pitch circle, and how far the gap goes in

    def __init__(self, teeth, module, inks, rng, record=False):
        self.n, self.r = teeth, teeth * module / 2
        r = self.r
        self.size = r + self.TALL + 6
        rho = (np.arange(int(self.size * 2) + 2, dtype=np.float32) / 2)[:, None]
        th = (np.arange(TH, dtype=np.float32) * TAU / TH)[None]
        shape_ = (rho.shape[0], TH)
        safe = np.maximum(rho, 1.0)
        tone, ink = np.zeros(shape_, np.float32), np.zeros(shape_, np.int32)
        wr, wt, alpha, solid = (np.zeros(shape_, np.float32) for _ in range(4))
        solid -= 99

        def sheet_(e, nr, nt, k, base=20.0):
            """e: pixels in from the sheet's edge. (nr, nt): which way the edge faces, outward and round."""
            nonlocal tone, ink, wr, wt, alpha, solid
            e, nr, nt = (np.broadcast_to(a, shape_).astype(np.float32) for a in (e, nr, nt))
            on = e > 0
            sh = np.clip(1 + e / 4.6, 0, 1) ** 2 * ~on  # its shadow on the sheets below
            w = np.clip(1 - np.abs(e - 0.7) / 1.05, 0, 1)
            tone = np.where(on, base + 13 * np.minimum(e / 9, 1) - 13 * w, tone + 26 * sh)
            wr, wt = np.where(on, -w * nr * 13, wr), np.where(on, -w * nt * 13, wt)
            ink = np.where(on, k, ink)
            alpha = np.maximum(alpha, np.clip(e + 0.5, 0, 1))
            solid = np.maximum(solid, e)

        def ring(outer, inner):
            a, b = outer - rho, rho - inner
            return np.minimum(a, b), np.where(a < b, 1.0, -1.0)

        # the web, with windows cut between its spokes
        rim, hub = r * 0.78 - 1, max(6.0, r * 0.30)
        k = rng.pick((3, 4, 5, 6)) if r < 34 else rng.pick((5, 6, 7, 8))
        way = ((th * k / TAU + 0.5) % 1 - 0.5) * TAU / k  # the angle from the middle of a window
        width = rng.u(2.6, 3.8) + r * 0.035
        side = (math.pi / k - np.abs(way)) * safe - width
        q = np.stack([np.broadcast_to(a, shape_) for a in (rim - 2.5 - rho, rho - hub - 2.0, side)])
        s = 2.6  # rounds the corners
        w = np.exp(-np.clip(q, -30, 30) / s)
        e = -np.log(w.sum(0)) * s  # pixels inside a window
        w /= w.sum(0)
        web = np.minimum(r * 0.84 - rho, -e)
        sheet_(web, w[0] - w[1], w[2] * np.sign(way), 1, base=26)
        # the rim, and its teeth
        u = (th * teeth / TAU) % 1
        a = np.abs(u - 0.5) * 2  # 1 in the middle of a gap... 0 on the middle of a tooth
        top, foot = 0.40, 0.66
        R = r + self.TALL * (1 - 2 * np.clip((a - top) / (foot - top), 0, 1))
        dR = np.where((a > top) & (a < foot), -2 * self.TALL / (foot - top) * np.sign(u - 0.5) * 2 * teeth / TAU, 0.0)
        z = np.sqrt(1 + (dR / safe) ** 2)
        teeth_ = (R - rho) / z
        inner = rho - rim
        e = np.minimum(teeth_, inner)
        out = teeth_ < inner
        sheet_(e, np.where(out, 1 / z, -1.0), np.where(out, -dR / safe / z, 0.0), 0, base=18)
        if r > 24 and not record:  # a line of holes round the rim
            m = teeth if teeth < 14 else teeth // 2
            b = ((th * m / TAU) % 1 - 0.5) * TAU / m * safe
            d = np.hypot(b, rho - (rim + r - self.TALL) / 2)
            e = 1.5 - d
            tone, ink = np.where(e > 0, 40, tone), np.where(e > 0, 3, ink)
            wr, wt = np.where(e > -1, 0, wr), np.where(e > -1, 0, wt)
        if not record:  # the hub, a flower with the show's petals, and its axle
            m = rng.pick((5, 6, 8))
            edge = hub * (0.86 + 0.16 * np.cos(th * m))
            sheet_((edge - rho) * 0.95, 1.0, 0.0, 2, base=16)
            e = hub * 0.36 - rho
            tone, ink = np.where(e > 0, 34 + 8 * np.clip(e, 0, 1), tone), np.where(e > 0, 3, ink)
            wr = np.where(e > -1, 0, wr)
        self.tone, self.wr, self.wt = tone.astype(np.float32), wr.astype(np.float32), wt.astype(np.float32)
        self.ink = (ink * 64).astype(np.int32)
        self.alpha = alpha.astype(np.float32)
        self.shade = (0.62 * np.clip(0.62 + solid / 7, 0, 1) ** 2).astype(np.float32)
        self.lut = np.concatenate([shades(c) for c in inks]).astype(np.float32)


class Pass:
    """Many wheels read in one go: which wheel every pixel looks at is worked out once, so a frame costs the same however many there are."""

    def __init__(self, book, who, spots, at=None):
        """who: the number of the wheel at every pixel, or -1. at: the places of the pixels, when they are only a few."""
        self.at = at
        X, Y = (XX, YY) if at is None else (XX[at], YY[at])
        off = getattr(book, "drop", (0, 0))
        n = np.maximum(who, 0)
        cx, cy = np.asarray([c[0] for c in spots], np.float32), np.asarray([c[1] for c in spots], np.float32)
        dx, dy = X - cx[n] - off[0], Y - cy[n] - off[1]
        d = np.hypot(dx, dy)
        last = np.asarray([g.tone.shape[0] - 1 for g in book.gears])[n]
        row = np.where(who >= 0, np.minimum((d * 2 + 0.5).astype(np.int64), last), last)
        self.base = (np.asarray(book.start)[n] + row * TH).astype(np.int32)
        self.th = (np.arctan2(dy, dx) * TH / TAU).astype(np.int32) & (TH - 1)
        self.who = n.astype(np.int32)
        d = np.maximum(d, 0.5)
        self.lr = ((-0.5 * dx - 0.86 * dy) / d).astype(np.float32)  # how much an edge that faces outward looks at the light
        self.lt = ((0.5 * dy - 0.86 * dx) / d).astype(np.float32)  # and one that faces round

    def where(self, turn):
        i = np.take(turn, self.who)
        i += self.th
        i &= TH - 1
        i += self.base
        return i


class Book:
    """Some wheels on one level, their drawings bound together. All that is known about a point of a wheel is packed into one number:
    how light it is (6 bits), which way its edge faces (5 and 5), its paper (6), how solid it is (4), and the shadow it throws (5).
    One look into one table for each pixel: that is what makes seven wheels cheap on the box."""

    SOLID = (np.arange(16) / 15).astype(np.float32)
    SHADE = (1 - np.arange(32) / 31 * 0.62).astype(np.float32)

    def __init__(self, gears, spots, dark=0.0, hidden=None):
        self.gears, self.spots = gears, spots
        self.start = np.concatenate([[0], np.cumsum([g.tone.size for g in gears])[:-1]])
        pages = []
        for i, g in enumerate(gears):
            r = lambda a, hi: np.clip(np.round(a), 0, hi).astype(np.int64)
            v = r(g.tone + dark, 63) | r(g.wr + 16, 31) << 6 | r(g.wt + 16, 31) << 11 | (g.ink // 64 + 4 * i).astype(np.int64) << 16
            v |= r(g.alpha * 15, 15) << 22 | r(g.shade / 0.62 * 31, 31) << 26
            pages.append(v.ravel())
        self.pages = np.concatenate(pages).astype(np.int32)
        self.lut = np.concatenate([g.lut for g in gears])
        # the wheel in front at every pixel, and where two of them reach into each other the one behind it
        near = np.stack([np.hypot(XX - x, YY - y) < g.r + g.TALL + 1 for g, (x, y) in zip(gears, spots)])
        front = np.where(near.any(0), near.argmax(0), -1)
        rest = near.copy()
        np.put_along_axis(rest, np.maximum(front, 0)[None], False, 0)
        second = np.nonzero(rest.any(0))
        self.seen = None if hidden is None else np.nonzero(~hidden & (front >= 0))
        self.front = Pass(self, front if hidden is None else front[self.seen], spots, self.seen)
        self.second = Pass(self, rest.argmax(0)[second], spots, second) if len(second[0]) else None
        self.drop = (2, 3)
        near = np.stack([np.hypot(XX - x - 2, YY - y - 3) < g.size - 1 for g, (x, y) in zip(gears, spots)])
        self.under = Pass(self, np.where(near.any(0), near.argmax(0), -1), spots)

    def read(self, p, turn):
        v = np.take(self.pages, p.where(turn))
        n = v >> 6
        n &= 31
        t = n.astype(np.float32)
        t -= 16
        t *= p.lr
        np.right_shift(v, 11, out=n)
        n &= 31
        w = n.astype(np.float32)
        w -= 16
        w *= p.lt
        t += w
        np.bitwise_and(v, 63, out=n)
        t += n.astype(np.float32)
        np.clip(t, 0, 63, out=t)
        w = np.right_shift(v, 10)  # the paper, times the 64 steps of each
        w &= 63 << 6
        w += t.astype(np.int32)
        np.right_shift(v, 22, out=n)
        n &= 15
        return np.take(self.lut, w, axis=0), np.take(self.SOLID, n)

    def draw(self, img, angles):
        turn = np.asarray([int(-a * TH / TAU) & (TH - 1) for a in angles], np.int32)
        v = np.take(self.pages, self.under.where(turn))
        v >>= 26
        dim(img, np.take(self.SHADE, v))
        if self.second:
            c, a = self.read(self.second, turn)
            at = self.second.at
            q = img[at]
            q += (c - q) * a[:, None]
            img[at] = q
        c, a = self.read(self.front, turn)
        if self.seen is None:
            over(img, c, a)
        else:
            q = img[self.seen]
            q += (c - q) * a[:, None]
            img[self.seen] = q
        return img

    def always(self):
        """The pixels that these wheels hide however they stand."""
        out = np.zeros((H, W), bool)
        for g, (x, y) in zip(self.gears, self.spots):
            full_ = g.alpha.min(1) > 0.99
            d = np.hypot(XX - x, YY - y)
            i = (d * 2 + 0.5).astype(int)
            ok = i < len(full_)
            out |= ok & full_[np.minimum(i, len(full_) - 1)]
        return out


class Works:
    """The gears. One drives, all the others follow it tooth by tooth. The machine runs, hesitates, goes back a little, and runs again."""

    M = 5.0  # the module: pixels of the wheel's width for each tooth

    def __init__(self, st):
        self.st = st
        r = Rand(st.seed % 999221 + 41)
        r.next()
        ink = inks_of(st, 5)
        light, dark = st.c(0.06), st.c(0.90)
        bright = [c for c in ink if to_lab(c)[0] < 0.9] or ink
        flip = r.pick((0, 1))
        X = (lambda x: W - x) if flip else (lambda x: x)
        f = -1 if flip else 1

        def three(i):
            a, b = bright[i % len(bright)], bright[(i + 1) % len(bright)]
            return a, b, light if i % 2 else dark, st.c(0.95)

        # (teeth, whom it meshes with, in which direction, inks)
        plan = [(17, None, None, 0), (11, 0, -50, 1), (9, 0, 33, 2), (12, 1, 41, 3), (12, 0, 128, 1), (10, 0, 214, 3), (13, 2, 62, 0)]
        self.at, self.gears, self.turn = [], [], []
        for i, (n, who, deg, k) in enumerate(plan):
            g = Gear(n, self.M, (st.c(0.13), st.c(0.30), light, st.c(0.95)) if i == 0 else three(k), r, record=i == 0)
            if who is None:
                c, self.turn = (X(61.0), 68.0), [(1.0, 0.0)]
            else:
                a = math.radians(deg if f > 0 else 180 - deg)
                d = self.gears[who].r + g.r + 0.6
                c = (self.at[who][0] + d * math.cos(a), self.at[who][1] + d * math.sin(a))
                n0, (k0, p0) = self.gears[who].n, self.turn[who]
                # a tooth of the one falls into a gap of the other
                p = (n0 * (a - p0) + n * (a + math.pi) - math.pi) / n
                self.turn.append((-k0 * n0 / n, p))
            self.at.append(c)
            self.gears.append(g)
        order = [0, 2, 1, 3, 6, 4, 5]
        self.order = order
        self.train = Book([self.gears[i] for i in order], [self.at[i] for i in order])
        # behind them two big slow wheels, deep in the case
        deep = [
            Gear(26, self.M, (st.c(0.62), st.c(0.70), st.c(0.80), st.c(0.95)), r),
            Gear(22, self.M, (st.c(0.70), st.c(0.62), st.c(0.80), st.c(0.95)), r),
        ]
        self.back = Book(
            deep,
            [(X(118), 40), (X(20), 112)],
            dark=8,
            hidden=self.train.always() | (np.hypot(XX - self.at[0][0], YY - self.at[0][1]) < self.gears[0].r * 0.74 - 1),
        )
        know(*self.at[0])
        d = np.hypot(XX - self.at[0][0], YY - self.at[0][1])
        wob = d * (1 + 0.05 * np.sin(5 * np.arctan2(YY - self.at[0][1], XX - self.at[0][0])))
        self.wall = Stack(st.R, tones=(200, 176, 150, 126, 104, 84, 66, 50, 38, 28), soft=6).draw(
            np.maximum(0.02, 8.6 - wob / 15).astype(np.float32)
        )

    def draw(self, t):
        st = self.st
        go = 0.50 * t + 1.35 * math.sin(t * TAU / 17) + 0.035 * math.sin(t * TAU * 1.0)
        img = self.wall.copy()
        self.back.draw(img, (go * -0.21, go * 0.26))
        self.train.draw(img, [self.turn[i][1] + go * self.turn[i][0] for i in self.order])
        cx, cy = self.at[0]
        return polar_on(img, st.ros, cx, cy, self.gears[0].r * 0.74, go, st.c, string=0)
