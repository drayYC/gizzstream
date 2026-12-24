"""The rose that never stops opening."""

import math

import numpy as np

from .core import H, Rand, TAU, W, XX, YY
from .record import TN


# ------------------------------------------------------------------ full-screen art: the rose that never stops opening
class Bloom:
    """Petals of cut paper, the newest in front. Every layer has five petals, turned by the golden angle from the
    one before, so no two edges line up. The color follows the gel from the heart outward."""

    GOLD = TAU * 0.381966

    def __init__(self, sd, gel, cx=84.0, cy=60.0, petals=5):
        self.gel, self.cx, self.cy = gel, cx, cy
        self.r = np.hypot(XX - cx, YY - cy).astype(np.float32)
        th = np.arctan2(YY - cy, XX - cx)
        self.ti = (th * TN / TAU).astype(np.int32) % TN
        rng = Rand(sd)
        a = np.arange(TN) * TAU / TN
        self.lobes = []
        for _ in range(7):
            e = np.abs(np.cos(petals / 2 * a)) ** 0.62
            e = 0.80 + 0.27 * e + 0.025 * np.sin(2 * a + rng.u(0, TAU)) + 0.02 * np.sin(3 * a + rng.u(0, TAU))
            self.lobes.append(e.astype(np.float32))
        self.least = [float(e.min()) for e in self.lobes]
        # the pixels in order of their distance from the heart: a layer is then one stretch of them, from where the layer in front
        # of it still hides everything to where its own shadow ends
        order = np.argsort(self.r, axis=None, kind="stable")
        self.rs, self.tis = self.r.ravel()[order], self.ti.ravel()[order]
        self.back = np.empty_like(order)
        self.back[order] = np.arange(len(order))
        self.back = self.back.reshape(H, W)
        self.tilt = rng.arr(7, -0.04, 0.04)

    LN = 0.235

    def draw(self, t, speed=0.62, turn=0.05):
        """The whole flower is worked out as one number for each pixel, its place on the gel, and colored once at the end.
        A shadow is a step down the gel, not black, so shaded petals keep their color."""
        z = t * speed
        idx = np.full(H * W, 238.0, np.float32)
        k_far = math.ceil(math.log(118.0 / 3.2) / self.LN) + 1
        for j in range(k_far, -1, -1):
            age = j + (z - math.floor(z))  # 0 is just born
            k = math.floor(z) - j
            rad = 3.2 * math.exp(age * self.LN)
            if rad > 190:
                continue
            hidden = rad * math.exp(-self.LN) * self.least[(k + 1) % 7] - 0.6 if j else 0.0
            i0, i1 = self.rs.searchsorted(np.array((hidden, rad * 1.16 + 8), np.float32))
            if i1 <= i0:
                continue
            q = np.s_[i0:i1]
            ph = int((k * self.GOLD + t * turn) * TN / TAU) % TN
            at = self.tis[q] - ph
            at &= TN - 1
            e = np.take(self.lobes[k % 7], at)  # pixels inside this petal layer
            e *= rad
            e -= self.rs[q]
            width = rad * (1 - math.exp(-self.LN)) * 1.5 + 1
            sub = idx[q]
            sh = e / min(7.0, 0.16 * rad + 0.8)
            sh += 1
            np.clip(sh, 0, 1, out=sh)
            sh *= e < 0.5
            sh *= sh
            sh *= 72 * min(1, rad / 16)
            sub += sh
            tone = 8 + 205 * min(1.0, (rad / 112) ** 0.80) + 9 * ((k * 7) % 3 - 1)
            face = e / width
            np.clip(face, 0, 1, out=face)
            face *= 46
            face += tone - 20
            lip = e - 0.6
            np.abs(lip, out=lip)
            lip *= -34 / 0.9
            lip += 34
            np.maximum(lip, 0, out=lip)
            face -= lip
            face -= sub
            e += 0.5
            np.clip(e, 0, 1, out=e)
            face *= e
            sub += face
        np.clip(idx, 0, 252, out=idx)
        return np.take(self.gel, np.take(idx.astype(np.int32), self.back), axis=0)


class Rose:
    """A paper rose that never stops opening."""

    def __init__(self, st):
        self.b = Bloom(st.seed % 9973 + 3, st.R)

    def draw(self, t):
        return self.b.draw(20 + t)
