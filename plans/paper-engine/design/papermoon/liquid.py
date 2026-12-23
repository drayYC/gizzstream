"""Liquid, two ways: paint poured and stirred in the show's own inks, and the light show's dish, rocked until its colors stretch and fold."""

import math

import numpy as np

from .core import Rand, TAU
from .sheets import against, full, HX, HY, Inks, ladder, Stack
from .shirt import dyes

_GX, _GY = np.meshgrid(HX, HY)


class Liquid:
    """Paint runs from three cans at once and is stirred the whole time. Every band is a moment older than the one inside it, so the
    picture is a record of its own last ten seconds. A small real flow, worked out at half size: it curls, stretches and folds."""

    DT = 1 / 30
    RATE = 1.55  # bands a second
    OLD = 11.0  # bands until the paint has settled

    def __init__(self, st):
        r = Rand(st.seed % 999961 + 19)
        self.spoons = [
            (
                r.u(26, 134),
                r.u(22, 106),
                r.u(18, 42),
                r.u(12, 30),
                r.u(0.25, 0.6),
                r.u(0.25, 0.6),
                r.u(0, TAU),
                r.u(0, TAU),
                (1 if i % 2 else -1) * r.u(720, 1280),
                r.u(110, 260),
            )
            for i in range(6)
        ]
        self.cans = [
            (
                80 + 58 * math.cos(i * TAU / 3 + r.u(-0.5, 0.5)),
                64 + 40 * math.sin(i * TAU / 3 + r.u(-0.5, 0.5)),
                r.u(12, 26),
                r.u(8, 20),
                r.u(0.2, 0.45),
                r.u(0.2, 0.45),
                r.u(0, TAU),
                r.u(0, TAU),
            )
            for i in range(3)
        ]
        light, dark, colors = dyes(st)
        seq, wide = [], []
        for k, q in enumerate(colors):
            seq += [q, light, dark] if k % 3 == 1 else [q, dark] if k % 3 == 2 else [q]
            wide += [1.0, 0.34, 0.5] if k % 3 == 1 else [1.0, 0.5] if k % 3 == 2 else [1.0]
        self.k = Inks(seq, 5.5, calm=True)
        self.period, self.total = len(seq), sum(wide)
        self.steps = np.concatenate([[0], np.cumsum(wide)])
        self.p = [r.u(0, TAU) for _ in range(2)]
        self.t = 0.0
        self.a = (-np.hypot(_GX - 80, _GY - 64) * 0.11 + 0.8 * np.sin(_GX * 0.05 + 1) + 0.8 * np.sin(_GY * 0.06)).astype(np.float32)
        for _ in range(420):
            self.step()
        self.start, self.n = None, 0

    def step(self):
        self.t += self.DT
        t = self.t
        U = np.repeat((20 * np.sin(t * 0.8) * np.cos((HY - 64) * 0.03))[:, None], len(HX), 1).astype(np.float32)
        V = np.repeat((14 * np.sin(t * 0.63 + 1) * np.cos((HX - 80) * 0.024))[None], len(HY), 0).astype(np.float32)
        for cx, cy, ax, ay, fx, fy, px, py, g, s2 in self.spoons:
            dx, dy = HX - (cx + ax * math.sin(t * fx + px)), HY - (cy + ay * math.sin(t * fy + py))
            k = (dx * dx)[None] + (dy * dy)[:, None]
            k += s2
            np.divide(g * (1 + 0.5 * math.sin(t * 0.9 + px)), k, out=k)
            U -= k * dy[:, None]
            V += k * dx[None]
        far = []
        for cx, cy, ax, ay, fx, fy, px, py in self.cans:
            dx, dy = HX - (cx + ax * math.sin(t * fx + px)), HY - (cy + ay * math.sin(t * fy + py))
            q = (dx * dx)[None] + (dy * dy)[:, None]
            k = 430 / (q + 90)
            U += k * dx[None]
            V += k * dy[:, None]
            far.append(q)
        # every point asks where its paint was a moment ago
        n, m = len(HX), len(HY)
        U *= -self.DT / 2
        U += (_GX + 1) / 2
        V *= -self.DT / 2
        V += (_GY + 1) / 2
        np.clip(U, 0, n - 1.002, out=U)
        np.clip(V, 0, m - 1.002, out=V)
        i, j = U.astype(np.int32), V.astype(np.int32)
        U -= i
        V -= j
        j *= n
        j += i
        f = self.a.reshape(-1)
        a = np.take(f, j)
        a += (np.take(f, j + 1) - a) * U
        j += n
        b = np.take(f, j)
        b += (np.take(f, j + 1) - b) * U
        a += (b - a) * V
        now = t * self.RATE
        for q in far:
            k = np.exp(q * (-1 / 46.0))
            k *= now - np.sqrt(q) * 0.09 - a
            a += k * 0.6
        # the oldest paint runs together into broad waves, so no part of the picture falls behind or goes flat
        old = (2.4 * np.sin(HX * 0.052 + t * 0.23 + self.p[0]))[None] + (2.0 * np.sin(HY * 0.064 - t * 0.19 + self.p[1]))[:, None]
        old += now - self.OLD - a
        a += np.maximum(old, 0, out=old) * 0.05
        self.a = a.astype(np.float32)

    def draw(self, t):
        due = round((t - self.start) / self.DT) - self.n if self.start is not None else 99
        if not 0 <= due < 6:  # the first picture, or it was left alone for a while: the paint has waited
            self.start, due = t - (self.n + 1) * self.DT, 1
        for _ in range(min(due, 3)):
            self.step()
            self.n += 1
        a = full(self.a)
        a += 60 * self.total
        turns = np.floor(a / self.total)
        a -= turns * self.total
        s = np.interp(a, self.steps, np.arange(self.period + 1)).astype(np.float32)
        s += turns * self.period
        return self.k.draw(s)


class Dish:
    """The light show's dish of oil and water on the lamp, rocked to and fro: cells that stretch into tongues, fold and snap back."""

    def __init__(self, st):
        r = Rand(st.seed % 999983 + 11)
        self.p = [r.u(0, TAU) for _ in range(12)]
        self.s = Stack(st.R, ladder(against(st)), soft=6.0)

    def draw(self, t):
        p, x, y = self.p, HX - 79.5, HY - 63.5
        t = t * 1.12
        rock, roll = math.sin(t * 1.05), math.sin(t * 0.63 + p[0])
        X = (
            x[None] * (1 + 0.18 * math.sin(t * 0.5))
            + (30 * rock * np.sin(y * 0.030 + p[1] + t * 0.35) + 9 * np.sin(y * 0.085 - t * 1.7 + p[2]))[:, None]
        )
        Y = y[:, None] + 24 * roll * np.sin(X * 0.028 + p[3] - t * 0.42) + 8 * np.sin(X * 0.075 + t * 1.5 + p[4])
        X += 14 * np.sin(Y * 0.05 + t * 0.8 + p[5])
        v = (
            2.9 * np.sin(X * 0.062 + p[6] + t * 0.5)
            + 2.9 * np.sin(Y * 0.070 + p[7] - t * 0.33)
            + 2.1 * np.sin((X + Y) * 0.046 + t * 0.9 + p[8])
        )
        v += 1.7 * np.sin(np.sqrt(X * X + Y * Y * 1.2) * 0.11 - t * 2.0)
        v = full(v.astype(np.float32))
        v += np.copysign(0.45, v)
        return self.s.draw(v)
