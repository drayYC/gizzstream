"""Full-screen art, the smaller scenes: every one is cut from paper in this show's own colors, so none of them needs drawing for a band.
Each is Scene(st).draw(t), t in seconds. The same show and the same t give the same picture on every box.
The others are in rose.py, shirt.py, liquid.py, road.py, sea.py and works.py; program.py says which one comes when."""

import math
import os

import numpy as np
from PIL import Image, ImageDraw

from .core import blur, dim, ease, H, hue_of, lch, mix, over, place, Rand, shift, TAU, to_lab, W, window, XX, YY
from .record import polar_on, SPIN, TN
from .sheets import against, COLS, far_from, far_from_shape, Inks, inks_of, ladder, ROWS, shades, sides, slope, Stack
from .sky import SKY


# ------------------------------------------------------------------ the oscilloscope
class Scope:
    """The oscilloscope's line: a bright thread over sheets of paper that are cut to follow it. It keeps changing figure, from loops as
    many as the record has petals to the crossed curves of a real scope, and it hangs tilted in space."""

    EACH = 13.0  # seconds for a figure, the last fifth of them spent turning into the next

    def __init__(self, st):
        r = Rand(st.seed % 999809 + 29)
        self.n = sides(st)
        self.u = np.arange(220) * TAU / 220
        self.p = [r.u(0, TAU) for _ in range(6)]
        self.way, self.first = r.pick((-1, 1)), r.i(0, 4)
        self.s = Stack(st.R, tones=(214, 196, 178, 158, 136, 112, 88, 64, 40, 20), soft=5.5, lip=30)
        self.hot = np.asarray(st.c(0.02), np.float32)

    def figure(self, kind, t):
        u, n = self.u, self.n
        if kind % 4 == 0:  # loops round a ring
            k = 0.74 + 0.26 * math.sin(t * 0.31 + self.p[0])
            a, b = 1 / (1 + k), k / (1 + k)
            return a * np.cos(u) + b * np.cos((n - 1) * u + t * 0.4), a * np.sin(u) - b * np.sin((n - 1) * u + t * 0.4)
        if kind % 4 == 1:  # the scope's own figure, two swings against each other
            return 1.10 * np.sin(2 * u + t * 0.37), 0.92 * np.sin(3 * u + t * 0.22 + self.p[1])
        if kind % 4 == 2:  # a star that breathes
            k = 1 + (0.30 + 0.16 * math.sin(t * 0.5)) * np.cos(n * u + t * 0.6)
            return 0.70 * k * np.cos(u), 0.70 * k * np.sin(u)
        return 1.12 * np.sin(3 * u + t * 0.29 + self.p[2]), 0.92 * np.sin(4 * u + t * 0.2)

    def strands(self, t):
        """[points]: one closed line, or, while a figure changes, what is left of the old one and what there is of the new."""
        q = t / self.EACH
        k, f = int(q) + self.first, q % 1
        turn = self.way * 0.22 * math.sin(t * 0.13 + self.p[3])
        c, s = math.cos(turn), math.sin(turn)
        z = math.sin(t * 0.23 + self.p[4]) * 0.55  # tilted in space, a little to and fro
        kx, ky = 56 * (1.16 - 0.3 * abs(z)), 56 * math.sqrt(1 - z * z)

        def seen(kind):
            x, y = self.figure(kind, t)
            return W / 2 + (x * c - y * s) * kx, H / 2 + (x * s + y * c) * ky

        n = len(self.u)
        cut = int(round(n * ease((f - 0.80) / 0.20)))
        x, y = seen(k)
        if cut < 3:
            return [(np.append(x, x[0]), np.append(y, y[0]))]
        x2, y2 = seen(k + 1)
        out = [(x2[:cut], y2[:cut])]
        if n - cut > 2:
            out.append((np.append(x[cut:], x[0]), np.append(y[cut:], y[0])))
        return out

    def draw(self, t):
        lines = self.strands(t)
        v = far_from(lines)
        v *= -1 / 4.3
        v += 8.6
        img = self.s.draw(np.maximum(v, 0, out=v))
        im = Image.new("L", (W * 2, H * 2), 0)
        d = ImageDraw.Draw(im)
        for x, y in lines:
            pts = list(zip((x * 2 + 1).tolist(), (y * 2 + 1).tolist()))
            d.line(pts, fill=255, width=5)
            for a, b in (pts[0], pts[-1]):
                d.ellipse([a - 2, b - 2, a + 2, b + 2], fill=255)
        m = np.asarray(im.reduce(2), np.float32) / 255
        dim(img, 1 - blur(shift(m, 2, 3), 1.3) * 0.55)
        return over(img, self.hot, m)


# ------------------------------------------------------------------ the tunnel
class Tunnel:
    """A tunnel of paper frames, each turned a little from the one before. As many sides as the show's record has petals."""

    LN, R0 = 0.27, 3.0  # each frame is this much bigger than the last (as a power of e); the smallest one
    J = 5  # tables start this many frames below the smallest

    def __init__(self, st):
        n = sides(st)
        a = np.arange(TN) * TAU / TN
        seg = TAU / n
        # how far inside its corners a frame's edge runs, counted in frames: 0 at a corner, below 0 in the middle of a side
        self.edge = (np.log(math.cos(seg / 2) / np.cos((a % seg) - seg / 2)) / self.LN).astype(np.float32)
        self.way = Rand(st.seed % 999931 + 3).pick((-1, 1))
        self.lut = np.concatenate([st.R, ladder(against(st))]).astype(np.float32)
        self.hot = st.c(0.02)

    def draw(self, t, speed=0.85):
        z = t * speed
        home, f = math.floor(z), z % 1
        dx, dy = COLS - (W / 2 + 7 * math.sin(t * 0.21)), ROWS - (H / 2 + 5 * math.sin(t * 0.27 + 1))
        L = (dx * dx)[None] + (dy * dy)[:, None]
        L += 0.05
        px = np.sqrt(L)
        r = px
        L = np.log(L)
        L *= 0.5 / self.LN
        L -= math.log(self.R0) / self.LN + f - self.J
        th = (np.arctan2(dy[:, None], dx[None]) * (TN / TAU)).astype(np.int32)
        j = np.arange(-self.J, 24)
        rad = self.R0 * np.exp((j + f) * self.LN)
        k = home - j
        turn = np.round(self.way * (k * 0.155 + 0.35 * math.sin(t * 0.11)) * TN / TAU).astype(np.int32)
        size = np.minimum(1, (rad / 118) ** 0.72)
        tone = (-2 + 206 * size).astype(np.float32)
        gel = np.where(k % 3 == 0, 256, 0).astype(np.int32)
        near_ = np.minimum(1, rad / 14)
        dark, reach = near_.astype(np.float32), (1 / np.minimum(8.0, 0.2 * rad + 0.7)).astype(np.float32)
        slant = (1 / (rad * 0.34 + 1)).astype(np.float32)

        j0 = L.astype(np.int32)
        L -= j0
        ja = j0 + 1
        ea = L - 1
        ea -= np.take(self.edge, (th - np.take(turn, ja)) & (TN - 1))
        up = ea > 0  # the next frame already covers this point
        jo = j0 + 2 * up
        eo = L - 2 * up
        eo -= np.take(self.edge, (th - np.take(turn, jo)) & (TN - 1))
        r *= self.LN
        jv = j0 + up
        e = np.where(up, ea, eo)
        e *= r  # pixels in from the edge of the frame you see
        nxt = np.where(up, eo, ea)
        nxt *= -r  # and to the edge of the one in front of it
        t_ = e * np.take(slant, jv)
        np.minimum(t_, 1, out=t_)
        t_ *= 40
        t_ += np.take(tone, jv)
        q = np.abs(e - 0.6)
        q *= -1 / 0.95
        q += 1
        np.maximum(q, 0, out=q)
        q *= 36
        t_ -= q
        jn = jv + 1
        q = nxt * np.take(reach, jn)
        np.subtract(1, q, out=q)
        np.maximum(q, 0, out=q)
        q *= q
        q *= np.take(dark, jn)
        t_ += q * 74
        i = np.clip(t_, 0, 250, out=t_).astype(np.int32)
        i += np.take(gel, jv)
        img = np.take(self.lut, i, axis=0)
        q *= -0.62
        q += 1
        dim(img, q)
        at = np.nonzero(np.minimum(e, nxt) < 0.5)  # an edge that crosses a pixel shares it between the two frames
        e, nxt, jv = e[at], nxt[at], jv[at]
        behind = e < nxt
        j2 = np.where(behind, jv - 1, jv + 1)
        d = np.take(dark, jv) * behind  # the frame behind lies in the deepest of the shadow
        t2 = np.take(tone, j2) + np.where(behind, 40 + 74 * d, -14)
        c = img[at]
        c += (np.take(self.lut, np.clip(t2, 0, 250).astype(np.int32) + np.take(gel, j2), axis=0) * (1 - 0.62 * d)[:, None] - c) * (
            0.5 - np.minimum(e, nxt)
        )[:, None]
        img[at] = c
        r /= self.LN
        s = np.s_[max(0, int(H / 2 - 16)) : int(H / 2 + 17), max(0, int(W / 2 - 18)) : int(W / 2 + 19)]
        over(img[s], self.hot, np.clip((6.5 - r[s]) / 4.5, 0, 1))  # the light at the end
        return img


# ------------------------------------------------------------------ the kaleidoscope
class Kaleido:
    """The liquid seen through a kaleidoscope: folded into mirrored wedges, as many as the show's record has petals."""

    def __init__(self, st):
        r = Rand(st.seed % 999907 + 41)
        self.n = sides(st)
        self.r = np.hypot(XX - W / 2, YY - H / 2).astype(np.float32)
        self.th = np.arctan2(YY - H / 2, XX - W / 2).astype(np.float32) + 20 * TAU
        self.b = [
            (
                r.u(6, 100),
                r.u(5, 11) + k * 1.1,
                r.u(5.5, 8.6) * (1 if k % 2 else -1),
                r.u(8, 22),
                r.u(0.16, 0.34),
                r.u(0, TAU),
                r.u(0.12, 0.3),
                r.u(0, TAU),
            )
            for k in range(10)
        ]
        self.s = Stack(st.R, ladder(against(st)), soft=5.0)
        self.way = r.pick((-1, 1))

    def draw(self, t):
        seg = TAU / self.n
        a = self.th + (self.way * t * 0.05) % seg
        a -= seg * np.floor(a / seg)
        a -= seg / 2
        np.abs(a, out=a)
        x, y = np.cos(a), np.sin(a)
        x *= self.r
        y *= self.r
        up, down = np.full((H, W), 1e-3, np.float32), np.full((H, W), 1e-3, np.float32)
        for rad, w, h, far, f, p, g, q in self.b:
            c = rad + far * math.sin(t * f + p)
            d = max(4.0, c * math.tan(seg / 2)) * (0.5 + 0.5 * math.sin(t * g + q))
            k = x - c
            k *= k
            m = y - d
            m *= m
            m *= 1.2
            k += m
            k *= -1 / (w * w)
            np.exp(k, out=k)
            k *= h * h
            if h > 0:
                up += k
            else:
                down += k
        v = np.sqrt(up, out=up) - np.sqrt(down, out=down)
        v += np.copysign(0.30, v)
        return self.s.draw(v)


# ------------------------------------------------------------------ poster rays
class Rays:
    """Poster rays as pleated paper fans, one on the other, turning against each other round the record."""

    def __init__(self, st):
        self.st = st
        c, n = inks_of(st, 5), sides(st)
        m = n + n % 2  # two papers take turns, so every fan has an even number of pleats
        q = lambda i: c[i % len(c)]
        self.f = []
        # radius, pleats, two papers, how fast it turns, how deep its edge is cut
        for rad, k, a, b, w, cut in (
            (200.0, n * 2, q(0), q(1), 0.055, 0),
            (74.0, n * 2, q(2), q(3), -0.085, 5.0),
            (47.0, m, q(1), q(0), 0.12, 4.0),
            (28.0, m, q(3), q(2), -0.16, 3.0),
        ):
            far = min(200, int(rad * 1.04 + cut + 10))
            s = np.s_[max(0, H // 2 - far) : min(H, H // 2 + far + 1), max(0, W // 2 - far) : min(W, W // 2 + far + 1)]
            r = np.hypot(XX[s] - W / 2, YY[s] - H / 2).astype(np.float32)
            u = ((np.arctan2(YY[s] - H / 2, XX[s] - W / 2) / TAU + 1) * k).astype(np.float32)
            half = r * (TAU / k / 2)  # pixels from valley to ridge
            lut = np.concatenate([shades(a), shades(b)]).astype(np.float32)
            self.f.append((rad, k, w, cut, s, r, u, half, 14 * np.minimum(1, half / 5), lut))
        r = np.hypot(XX - W / 2, YY - H / 2)
        k = np.clip(1 - (r - 15) / 7, 0, 1)
        self.ring = (1 - k * k * 0.6).astype(np.float32)

    def draw(self, t):
        img = np.empty((H, W, 3), np.float32)
        for i, (rad, n, w, cut, s, r, u, half, lit, lut) in enumerate(self.f):
            u = u + (t * w * n / TAU) % n
            k = np.floor(u)
            u -= k  # 0 to 1 across a pleat
            side = u * 2
            side -= 1
            q = side * half  # one side of every pleat faces the lamp, the other does not
            q += 0.5
            np.clip(q, 0, 1, out=q)
            q *= lit
            np.abs(side, out=side)
            np.subtract(1, side, out=side)  # 0 in the valleys, 1 on the ridge
            e = side * cut
            e += rad * (1 + 0.035 * math.sin(t * 0.6 + i * 1.7)) - cut * 0.5
            e -= r
            v = side * half
            q += 23
            q -= side * 8
            f = v * (-1 / 3.4)
            f += 1
            np.maximum(f, 0, out=f)
            f *= 8
            q += f  # the fold itself is dark
            if i:
                f = np.abs(e - 0.6)
                f *= -1 / 0.95
                f += 1
                np.maximum(f, 0, out=f)
                f *= 18
                q -= f
            q = np.clip(q, 0, 63, out=q).astype(np.int32)
            k = k.astype(np.int32) & 1
            col = np.take(lut, k * 64 + q, axis=0)
            at = np.nonzero(v < 0.5)  # where two papers meet, they share the pixel
            c = col[at]
            c += (np.take(lut, (1 - k[at]) * 64 + q[at], axis=0) - c) * (0.5 - v[at])[:, None]
            col[at] = c
            if i:
                f = e / 8.0
                f += 1
                np.clip(f, 0, 1, out=f)
                f *= f
                f *= -0.62
                f += 1
                dim(img[s], f)
                e += 0.5
                over(img[s], col, np.clip(e, 0, 1, out=e))
            else:
                img[:] = col
        dim(img, self.ring)
        return polar_on(img, self.st.ros, W / 2, H / 2, 16.5, t * SPIN, self.st.c, string=0)


def turned_(a, x0, y0, k=1.0):
    """The screen's points turned by a, made k times as big, the middle of the screen landing on (x0, y0)."""
    c, s = math.cos(a) * k, math.sin(a) * k
    dx, dy = COLS - W / 2, ROWS - H / 2
    return (dx * c + x0)[None] - (dy * s)[:, None], (dx * s + y0)[None] + (dy * c)[:, None]


# ------------------------------------------------------------------ a cell that repeats
class Lattice:
    """Points in rows, every other row half a step along. For any place in the plane, quickly: which point owns it, and what is known
    about that place inside the point's own cell. make(x, y): the cell worked out once, four samples to a pixel."""

    FINE = 4

    def __init__(self, wx, wy, make):
        self.wx, self.wy = wx, wy
        self.nx, self.ny = int(round(wx * self.FINE)), int(round(2 * wy * self.FINE))
        y, x = np.meshgrid((np.arange(self.ny) + 0.5) * 2 * wy / self.ny, (np.arange(self.nx) + 0.5) * wx / self.nx, indexing="ij")
        self.t = [np.asarray(a).reshape(-1) for a in make(x, y)]

    def find(self, x, y):
        """(where in the cell, the column and the row of the cell) for every point."""
        x, y = x / self.wx, y / (2 * self.wy)
        i, j = np.floor(x), np.floor(y)
        x -= i
        y -= j
        x *= self.nx
        y *= self.ny
        s = y.astype(np.int32)
        s *= self.nx
        s += x.astype(np.int32)
        return s, i.astype(np.int32), j.astype(np.int32)


class Scales:
    """Overlapping scales, each its own piece of paper. Color runs over them in slow waves, and they lift a little as it passes."""

    WX, WY, R_ = 27.0, 13.5, 18.5
    NI, NJ = 16, 24  # room for every scale that can be on the screen

    def __init__(self, st):
        r = Rand(st.seed % 999863 + 13)
        self.p = [r.u(0, TAU) for _ in range(4)]
        self.lut = np.concatenate([st.R, ladder(against(st))]).astype(np.float32)
        self.tilt = r.pick((-1, 1)) * r.u(0.10, 0.22)
        self.cell = Lattice(self.WX, self.WY, self.make)

    def make(self, x, y):
        """The scales that lie over one another in a cell: the one on top, the one that shares its edge, and how deep in shadow it is."""
        far = np.full(x.shape, 99.0)
        top, tone, side_, tone2, share = (np.zeros(x.shape) for _ in range(5))
        got = np.zeros(x.shape, bool)
        for j in range(-2, 5):  # a row lies on top of the one below it
            ox = 0 if j % 2 == 0 else self.WX / 2
            for i in range(-1, 3):
                dx, dy = x - (i * self.WX + ox), y - j * self.WY
                e = self.R_ - (np.hypot(dx * 1.30, dy) + 1.6 * np.abs(dx) / self.WX)
                k = 88 + 30 * np.clip(1 - dy / self.R_, 0, 1) - np.clip(1 - np.abs(e - 0.8), 0, 1) * 40
                k += np.clip(1 - np.abs(dx) / 1.1, 0, 1) * np.clip((dy - 2) / 6, 0, 1) * 16  # a crease down the middle
                code = j * self.NI + i
                new = (e > 0) & ~got
                top, tone = np.where(new, code, top), np.where(new, k, tone)
                # just outside an upper scale's edge, that edge has part of the pixel
                rim = (e <= 0) & (e > -0.5) & ~got
                side_, tone2, share = np.where(rim, code, side_), np.where(rim, 74.0 + 14, tone2), np.where(rim, 0.5 + e, share)
                just = new & (e < 0.5)
                share = np.where(just, 0.5 - e, share)
                side_, tone2 = np.where(just, code + self.NI, side_), np.where(just, 88 + 62.0, tone2)
                far = np.where(got | new, far, np.minimum(far, -e))
                got |= new
        return (
            top.astype(np.int32),
            tone.astype(np.float32),
            side_.astype(np.int32),
            tone2.astype(np.float32),
            share.astype(np.float32),
            far.astype(np.float32),
        )

    def draw(self, t):
        x0, y0 = 400 + 5 * math.sin(t * 0.13), 400 + t * 3.0
        x, y = turned_(self.tilt, x0, y0)
        s, i, j = self.cell.find(x, y)
        i0, j0 = int(i.min()) - 1, 2 * int(j.min()) - 2
        ii, jj = np.meshgrid(np.arange(self.NI) + i0, np.arange(self.NJ) + j0)
        cx, cy = ii * self.WX + np.where(jj % 2 == 0, 0, self.WX / 2), jj * self.WY
        p = self.p
        wave = np.sin(cx * 0.031 + cy * 0.024 - t * 0.55 + p[0]) + 0.7 * np.sin(cx * -0.021 + cy * 0.043 - t * 0.38 + p[1])
        lift = 0.5 + 0.5 * np.sin(cx * 0.05 + cy * 0.037 - t * 0.9 + p[2])
        color = (16 - 50 * wave + ((ii * 7 + jj * 3) % 3 - 1) * 9).astype(np.float32).reshape(-1)
        reach = (1 / (3.5 + 5 * lift)).astype(np.float32).reshape(-1)
        gel = np.where(wave < -0.75, 256, 0).astype(np.int32).reshape(-1)
        j *= 2 * self.NI
        j += i
        j -= j0 * self.NI + i0
        top, tone, side_, tone2, share, far = self.cell.t
        a = j + np.take(top, s)
        v = np.take(far, s)
        v *= np.take(reach, a)
        np.subtract(1, v, out=v)
        np.maximum(v, 0, out=v)
        v *= v
        v *= 86
        v += np.take(tone, s)
        v += np.take(color, a)
        j += np.take(side_, s)
        k = np.take(tone2, s)
        k += np.take(color, j)
        k -= v
        k *= np.take(share, s)
        v += k
        v = np.clip(v, 4, 246, out=v).astype(np.int32)
        v += np.take(gel, a)
        return np.take(self.lut, v, axis=0)


class Donuts:
    """Paper donuts that bob on their strings, the near ones bigger, with the longer shadows. Each is two sheets: a ring of dough, and
    the icing on top of it, its edge cut in uneven waves."""

    PX, PY = 43.0, 37.0
    NI, NJ = 12, 14

    def __init__(self, st):
        r = Rand(st.seed % 999853 + 17)
        c = inks_of(st, 5)
        self.p = [r.u(0, TAU) for _ in range(4)]
        self.n, self.way = len(c), r.pick((-1, 1))
        self.bg = min(range(len(c)), key=lambda i: to_lab(c[i])[0])
        dough = mix(st.c(0.12), (206, 146, 84), 0.72)
        self.lut = np.concatenate([shades(x) for x in c] + [shades(dough)]).astype(np.float32)
        self.t0 = r.u(0, 60)
        a = np.arange(256) * TAU / 256
        wave = 0.62 * np.cos(5 * a) + 0.40 * np.cos(8 * a + 1) + 0.30 * np.cos(3 * a + 2)
        self.wave = wave.astype(np.float32)
        self.cell = Lattice(self.PX, self.PY, self.make)

    def make(self, x, y):
        """Whose cell each place is in, and where that place is from its middle."""
        best = np.full(x.shape, 1e9)
        out = [np.zeros(x.shape) for _ in range(3)]
        for j in range(-1, 4):
            ox = 0 if j % 2 == 0 else self.PX / 2
            for i in range(-1, 3):
                dx, dy = x - (i * self.PX + ox), y - j * self.PY
                d = dx * dx + dy * dy
                new = d < best
                best = np.where(new, d, best)
                out = [np.where(new, a, b) for a, b in zip((j * self.NI + i, dx, dy), out)]
        return (
            out[0].astype(np.int32),
            out[1].astype(np.float32),
            out[2].astype(np.float32),
            (np.arctan2(out[2], out[1]) * 256 / TAU).astype(np.int32),
        )

    def draw(self, t):
        a = self.way * (0.25 + (t + self.t0) * 0.022)
        k = 1 / (1 + 0.10 * math.sin(t * 0.17))
        x, y = turned_(a, 4000 + t * 4.5, 4000 + t * 2.0, k)
        lx, ly = 0.35 * math.cos(a) + 0.9 * -math.sin(a), 0.35 * math.sin(a) + 0.9 * math.cos(a)  # the light, in the sheet's own frame
        s, i, j = self.cell.find(x, y)
        i0, j0 = int(i.min()) - 2, 2 * int(j.min()) - 4
        ii, jj = np.meshgrid(np.arange(self.NI) + i0, np.arange(self.NJ) + j0)
        cx, cy = ii * self.PX + np.where(jj % 2 == 0, 0, self.PX / 2), jj * self.PY
        h = (0.5 + 0.5 * np.sin(cx * 0.043 + cy * 0.061 - t * 1.1 + self.p[0])).astype(np.float32).reshape(-1)  # how near each one is
        q = ((ii * 2 + jj) % (self.n - 1)).reshape(-1)
        ink = ((q + (q >= self.bg)) * 64).astype(np.int32)
        out_, in_, off = 13.8 + 1.8 * h, 5.2 + 0.6 * h, 2.0 + 5.5 * h
        turn = ((cx * 71 + cy * 97 + t * np.where((ii + jj) % 2, 26, -26)) % 256).astype(np.int32).reshape(-1)
        who, tx, ty, ang = self.cell.t
        base = -(j0 * self.NI + i0)

        def ring(s, i, j, shade):
            j *= 2 * self.NI
            j += i
            j += base
            j += np.take(who, s)
            dx, dy = np.take(tx, s), np.take(ty, s)
            if shade:  # this ring's own shadow lands a little nearer or further than the middle one's
                o = 4.75 - np.take(off, j)
                dx += o * lx
                dy += o * ly
            r1, r2 = np.take(out_, j), np.take(in_, j)
            d = dx * dx
            d += dy * dy
            np.sqrt(d, out=d)
            return j, dx, dy, r1, r2, d

        # the sheet behind, with every ring's shadow on it
        s2, i2, j2 = self.cell.find(x - 4.75 * lx, y - 4.75 * ly)
        b, _, _, r1, r2, d = ring(s2, i2, j2, True)
        e = np.minimum(r1 - d, d - r2)
        z = np.take(h, b)
        e /= 2.0 + 3.0 * z
        e += 0.5
        np.clip(e, 0, 1, out=e)
        e *= 0.95 - 0.35 * z
        e *= 26
        e += 28 + self.bg * 64
        img = np.take(self.lut, e.astype(np.int32), axis=0)
        # the rings: only the points that lie on one
        b, dx, dy, r1, r2, d = ring(s, i, j, False)
        e = np.minimum(r1 - d, d - r2)
        at = np.nonzero(e > -0.5)
        e, b, s, dx, dy, r1, r2, d = e[at], b[at], s[at], dx[at], dy[at], r1[at], r2[at], d[at]
        dx *= lx
        dy *= ly
        dx += dy
        dx /= d  # how much this side of the ring faces away from the light
        w = np.take(self.wave, (np.take(ang, s) + np.take(turn, b)) & 255)
        r1 -= 2.1
        r2 += 1.5
        i = np.minimum(r1 + w - d, d - r2 + w * 0.6)  # pixels in from the edge of the icing
        half = (r1 - r2) * 0.5
        up = np.maximum(1 - np.abs(i - 0.7) / 0.95, 0)
        z = (d - r2 - half) / half * dx * 10 + 15 - up * 13 - np.take(h, b) * 3
        k = 17 + 7 * dx - np.maximum(1 - np.abs(e - 0.6) / 0.9, 0) * 12 + np.clip(1 + i * 0.5, 0, 1) * 15
        lut = self.lut
        c = np.take(lut, np.clip(k, 0, 63).astype(np.int32) + self.n * 64, axis=0)
        c += (np.take(lut, np.clip(z, 0, 63).astype(np.int32) + np.take(ink, b), axis=0) - c) * np.clip(i + 0.5, 0, 1)[:, None]
        old = img[at]
        c -= old
        c *= np.clip(e + 0.5, 0, 1)[:, None]
        c += old
        img[at] = c
        return img


class Feathers:
    """A fan of feathers that never ends: row after row streams out of the record, each feather with an eye in it, and waves of light
    run through them all. The rows are the same shape at every size, so they can grow for ever."""

    WX, WY, R_ = 27.0, 13.5, 18.5

    def __init__(self, st):
        r = Rand(st.seed % 999667 + 67)
        self.st, self.n = st, {5: 10, 6: 9, 7: 8, 8: 8, 9: 9}.get(sides(st), 8)
        light, dark = st.c(0.05), st.c(0.90)
        eye = [against(st), light, inks_of(st, 5)[1 if to_lab(inks_of(st, 5)[1])[0] < 0.6 else 2], dark, light]
        self.lut = np.concatenate([st.R, ladder(against(st))] + [shades(c) for c in eye]).astype(np.float32)
        d = np.hypot(XX - W / 2, YY - H / 2) + 0.3
        k = self.WX * self.n / TAU
        self.x0 = ((np.arctan2(YY - H / 2, XX - W / 2) + math.pi) * k).astype(np.float32)
        self.y0 = (np.log(d) * k).astype(np.float32)
        self.d = d.astype(np.float32)
        self.p = [r.u(0, TAU) for _ in range(5)]
        self.way = r.pick((-1, 1))
        self.cell = Lattice(self.WX, self.WY, self.make)
        self.near = np.clip((d - 13) / 26, 0, 1).astype(np.float32)

    def make(self, x, y):
        """One feather over another, and the eye in each: (which feather, which paper, how light, how deep in shadow)."""
        far = np.full(x.shape, 99.0)
        top, tone, zone = np.zeros(x.shape), np.zeros(x.shape), np.zeros(x.shape)
        got = np.zeros(x.shape, bool)
        for j in range(-2, 5):
            ox = 0 if j % 2 == 0 else self.WX / 2
            for i in range(-1, 3):
                dx, dy = x - (i * self.WX + ox), y - j * self.WY
                e = self.R_ - (np.hypot(dx * 1.30, dy) + 1.6 * np.abs(dx) / self.WX)
                k = 92 + 26 * np.clip(1 - dy / self.R_, 0, 1) - np.clip(1 - np.abs(e - 0.8), 0, 1) * 40
                barb = np.abs(((np.abs(dx) * 0.9 + dy * 0.7) / 2.6) % 1 - 0.5) * 2  # the barbs of the feather
                k = k + np.clip(barb - 0.55, 0, 1) * 22 * (e > 2)
                z = np.zeros(x.shape)
                for n, (rad, drop) in enumerate(((8.2, 0), (6.5, 0.3), (5.0, 0.7), (3.1, 1.3), (1.1, 0.1))):
                    s = rad - np.hypot(dx * 1.12, dy - 8.2 - drop)
                    lit = 19 - np.clip(1 - np.abs(s - 0.7) / 0.9, 0, 1) * 15 + np.clip(1 - s / 5, 0, 1) * 2
                    k = np.where(
                        s > 0, lit, np.where((s > -2.4) & (z == n), k + (np.clip(1 + s / 2.4, 0, 1) ** 2) * (60 if n == 0 else 18), k)
                    )
                    z = np.where(s > 0, n + 1, z)
                new = (e > 0) & ~got
                top, tone, zone = np.where(new, j * 4096 + i, top), np.where(new, k, tone), np.where(new, z, zone)
                far = np.where(got | new, far, np.minimum(far, -e))
                got |= new
        return top.astype(np.int32), tone.astype(np.float32), zone.astype(np.int32), far.astype(np.float32)

    def draw(self, t):
        y = self.y0 - t * 9.0 + 4000 * self.WY  # the rows stream outward
        x = self.x0 + self.way * (5.0 * np.sin(self.y0 * 0.030 - t * 0.9) + t * 1.6) + 40 * self.WX * self.n
        s, i, j = self.cell.find(x, y)
        top, tone, zone, far = self.cell.t
        a = np.take(top, s)
        row = (a + 2048) >> 12
        i += a - (row << 12)
        j *= 2
        j += row
        i %= self.n
        # what a whole feather shares: how light it is, and which gel it is cut from
        j0 = int(j.min())
        rows_ = np.arange(j0, int(j.max()) + 1)[:, None]
        th = (np.arange(self.n)[None] + (rows_ % 2) * 0.5) * TAU / self.n
        p = self.p
        wave = np.sin(2 * th + rows_ * 0.55 - t * 1.3 + p[0]) + 0.8 * np.sin(-3 * th + rows_ * 0.8 - t * 0.9 + p[1])
        lift = 0.5 + 0.5 * np.sin(th + rows_ * 0.7 - t * 1.6 + p[2])
        light = (-6 - 44 * wave).astype(np.float32).reshape(-1)
        reach = (1 / (4.0 + 5.5 * lift)).astype(np.float32).reshape(-1)
        other = np.where(rows_ % 3 == 0, 256, 0) + 0 * th
        gel = other.astype(np.int32).reshape(-1)
        a = (j - j0) * self.n + i
        z = np.take(zone, s)
        v = np.take(far, s) * np.take(reach, a)
        np.subtract(1, v, out=v)
        np.maximum(v, 0, out=v)
        v *= v
        b = np.take(tone, s)
        on = z > 0
        b += v * np.where(on, 34.0, 88.0)
        li = np.take(light, a)
        b += np.where(on, li * 0.16, li)
        b = np.where(on, np.clip(b, 0, 63), np.clip(b, 4, 246)).astype(np.int32)
        b += np.where(on, 512 + (z - 1) * 64, np.take(gel, a))
        img = np.take(self.lut, b, axis=0)
        dim(img, 0.25 + 0.75 * self.near)
        return polar_on(img, self.st.ros, W / 2, H / 2, 17, -self.way * t * SPIN, self.st.c, string=0)


# ------------------------------------------------------------------ band art
def _artpack():
    """The app's own art packs (timemachine/ui/artpack.py), or None where this runs without the app."""
    try:
        from timemachine.ui import artpack
    except ImportError:
        return None
    return artpack


def solid(m):
    """A shape with its holes filled: what is left when you flood it from the outside."""
    im = Image.new("L", (W + 2, H + 2), 0)
    im.paste(Image.fromarray(np.where(m > 0.5, 255, 0).astype(np.uint8)), (1, 1))
    ImageDraw.floodfill(im, (0, 0), 128)
    return np.asarray(im)[1:-1, 1:-1] != 128


def _fitted(m, w, h):
    """A mask made to fit a w x h box, in the middle of the screen."""
    ys, xs = np.nonzero(m > 40)
    if not len(ys):
        return None
    im = Image.fromarray(m).crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    k = min(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255
    return place(a, (W - im.width) // 2, (H - im.height) // 2)


def band_art(code):
    """(the owner's own?, [(mask 0..1, color picture or None)]) at screen size: his own art if there is any, else the drawings that come
    with the app. Reads the packs the app already has, so nothing needs converting."""
    ap = _artpack()
    if not ap:
        return False, []
    home = os.path.expanduser(os.path.join("~", ".gizzstream", "art"))
    for own, roots in ((True, (home,)), (False, (home, ap.BUILTIN_ROOT))):  # "replace" in his pack keeps the built-in drawings out of both
        pack, out = ap.pack_for(code, roots), []
        if not pack:
            continue
        for s in pack.stencils:
            m = _fitted(s["mask"], 92, 74)
            if m is not None:
                out.append((m, None))
        for s in pack.sprites if own else ():  # color pictures, a little larger than on a wallpaper
            im = s["images"][0].convert("RGBA")
            if im.width < 20 or im.height < 16:
                continue
            k = min(1.6, 92 / im.width, 70 / im.height)
            im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
            a = np.asarray(im, np.float32)
            x, y = (W - im.width) // 2, (H - im.height) // 2
            out.append((place(a[..., 3] / 255, x, y), np.stack([place(a[..., c], x, y) for c in range(3)], axis=-1)))
        if out:
            return own, out[:8]
    return False, []


class BandArt:
    """The band's own art, cut through sheet after sheet of paper. The outline spreads outward, and one picture turns into the next."""

    EACH = 11.0  # seconds for a picture

    def __init__(self, st):
        r = Rand(st.seed % 999763 + 47)
        self.st = st
        self.own, art = band_art(st.v.code)
        self.art = [(m, far_from_shape(solid(m)), pic) for m, pic in art]
        self.count = len(self.art)
        if not self.art:  # a band without art: the shape of its record
            c = st.ros.curves[0][SKY.ti] * 52
            m = np.clip(c - np.hypot(XX - W / 2, YY - H / 2) + 0.5, 0, 1).astype(np.float32)
            self.art = [(None, far_from_shape(m > 0.5), None)]
        self.k = Inks(inks_of(st, 5), 6.0)
        self.p = r.u(0, TAU)
        self.mat, self.light = st.c(0.93), np.clip(1.06 - 0.30 * (YY - 24) / 80, 0.7, 1.06)[..., None] * np.asarray(st.c(0.07), np.float32)

    def draw(self, t):
        n = len(self.art)
        q = t / self.EACH
        i, f = int(q), q % 1
        m, d, pic = self.art[i % n]
        go = ease((f - 0.87) / 0.13) if n > 1 else 0
        if go:
            d = d + (self.art[(i + 1) % n][1] - d) * go
        a = 3.2 - d  # pixels in from the edge of the mat
        k = np.minimum(a, 6.2)
        k *= 1 / (8.5 + 1.3 * math.sin(t * 0.31 + self.p))
        k += 60
        sl = slope(k)
        k += t * 0.42
        img = self.k.draw(k, sl)
        sh = a / 6.5
        sh += 1
        np.clip(sh, 0, 1, out=sh)
        sh *= sh
        sh *= -0.6 * (a < 0.5)
        sh += 1
        dim(img, sh)
        over(img, self.mat, np.clip(a + 0.5, 0, 1))
        a = 1.0
        if n > 1:  # each picture is there for most of its turn, then sinks into the mat while the outline moves on
            a = (1 - ease((f - 0.84) / 0.06)) * ease(f / 0.05 + (0 if q >= 1 else 1))
        if m is None:
            polar_on(img, self.st.ros, W / 2, H / 2, 46, t * SPIN, self.st.c, string=0)
        elif a > 0:
            m = m * a
            dim(img, 1 - blur(shift(m, 1, 2), 1.0) * 0.5)
            over(img, self.light if pic is None else pic, m)
        return img


# ------------------------------------------------------------------ the icon that bounces
class Bounce:
    """The band's icon drifts from wall to wall inside a paper box, takes a new color at every wall, and finds a corner every 16 seconds.
    Then the box lights up from the middle out and paper bursts from the corner."""

    TX, TY = 4.0, 3.2  # seconds from wall to wall, across and down
    CORNER = 16.0  # the first moment that is a whole number of both

    def __init__(self, st):
        r = Rand(st.seed % 999749 + 53)
        self.st = st
        ap = _artpack()
        m = ap.icon_mask(st.v.code, 58 * 2, 42 * 2) if ap else None
        self.disc = m is None  # no icon: the record itself bounces
        if self.disc:
            m = np.hypot(np.arange(84)[None] - 41.5, np.arange(84)[:, None] - 41.5) < 42
        im = Image.fromarray(np.asarray(m, np.uint8) * 255)
        k = min(58 / im.width, 42 / im.height)
        im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        self.m = np.pad(np.asarray(im, np.float32) / 255, 2)
        self.h, self.w = self.m.shape
        # its papers: light ones that stand clear of the lit middle of the box and of its dark edge
        mid, edge = to_lab(st.c(0.36)), to_lab(st.c(0.8))
        pool = [st.c(0.03)]
        for c in [tuple(map(float, c)) for c in st.ros.colors[1:6]]:
            hh, cc, L = hue_of(c)
            pool.append(lch(max(L, 0.78), min(cc, 0.15), hh))
        clear = lambda c: min(np.linalg.norm(to_lab(c) - mid), np.linalg.norm(to_lab(c) - edge))
        self.inks = [pool[0]]
        for c in sorted(pool[1:], key=lambda c: -clear(c)):
            if clear(c) > 0.2 and all(np.linalg.norm(to_lab(c) - to_lab(o)) > 0.09 for o in self.inks):
                self.inks.append(c)
        self.inks = [np.asarray(c, np.float32) for c in (self.inks if len(self.inks) > 1 else [pool[0], st.c(0.14)])]
        self.papers = [np.asarray(c, np.float32) for c in inks_of(st, 5) if to_lab(c)[0] > 0.35]
        rx, ry = np.abs(XX - 79.5) / 80, np.abs(YY - 63.5) / 64
        self.v = (1 - (rx**5 + ry**5) ** (1 / 5)).astype(np.float32)  # the box: paper frames, each a little deeper and nearer the lamp
        self.s = Stack(st.R, tones=(226, 210, 192, 172, 150, 128, 108, 90, 74, 60), soft=7.0, shade=46, lip=20)
        self.bits = [
            ((k + r.u(0.1, 0.9)) / 30, r.u(70, 190), r.u(1.8, 3.6), r.u(0, TAU), r.pick((-1, 1)) * r.u(4, 9), r.i(0, 60)) for k in range(30)
        ]

    def where(self, t):
        tri = lambda q: 1 - abs(q % 2 - 1)
        return tri(t / self.TX) * (W - self.w + 4) - 2, tri(t / self.TY) * (H - self.h + 4) - 2

    def draw(self, t):
        x, y = self.where(t)
        hits = int(t / self.TX) + int(t / self.TY) - int(t / self.CORNER)  # both walls at once count as one
        since = t % self.CORNER if t >= self.CORNER else 99.0
        v = self.v * (8.8 + 1.0 * math.sin(t * 0.5)) + 0.85
        if since < 1.8:  # a wave of light runs from the middle to the edge
            glow = (1 - since / 1.8) ** 2
            v += glow * 3.0 * np.clip(1 - np.abs((1 - self.v) * 3 - since * 3.2 + 0.3), 0, 1)
        img = self.s.draw(v)
        if since < 2.0:  # paper thrown from the corner, behind the icon
            right, down = x > W / 2 - self.w / 2, y > H / 2 - self.h / 2
            for q, speed, r, p, w, k in self.bits:
                ang = q * TAU / 4
                far = speed * (1 - math.exp(-since * 2.2)) / 1.25
                bx, by = math.cos(ang) * far, math.sin(ang) * far
                bx, by = (W - bx if right else bx), (H - by if down else by) + 40 * since * since
                self.bit(img, bx, by, r * min(1, (2.0 - since) * 2.0), p + w * since, self.papers[k % len(self.papers)])
        ix, iy = math.floor(x), math.floor(y)
        fx, fy = x - ix, y - iy
        m = np.pad(self.m, ((0, 1), (0, 1)))
        r1 = m * (1 - fx)
        r1[:, 1:] += m[:, :-1] * fx
        m = r1 * (1 - fy)
        m[1:] += r1[:-1] * fy
        s, m = window(m, ix, iy, 16)
        a = img[s]
        dim(a, 1 - blur(shift(m, 5, 7), 3.0) * 0.55)
        ink = self.inks[hits % len(self.inks)]
        hi, lo = m - shift(m, 1, 1), m - shift(m, -1, -1)
        np.clip(hi, 0, 1, out=hi)
        np.clip(lo, 0, 1, out=lo)
        for ch in range(3):
            c = ink[ch] * (1 + 0.4 * hi - 0.35 * lo) + 30 * hi
            np.minimum(c, 255, out=c)
            q = a[..., ch]
            q += (c - q) * m
        if self.disc:
            polar_on(img, self.st.ros, x + self.w / 2 - 0.5, y + self.h / 2 - 0.5, self.w / 2 - 2, t * SPIN, self.st.c, string=0)
        return img

    def bit(self, img, x, y, r, turn, ink):
        if r < 0.4 or not (-4 < x < W + 4 and -4 < y < H + 4):
            return
        s = np.s_[max(0, int(y) - 5) : max(0, int(y) + 6), max(0, int(x) - 5) : max(0, int(x) + 6)]
        if not img[s].size:
            return
        c, q = math.cos(turn), math.sin(turn)
        dx, dy = XX[s] - x, YY[s] - y
        far = lambda dx, dy: np.maximum(np.abs(dx * c + dy * q), np.abs(dy * c - dx * q) * 1.3)
        dim(img[s], 1 - 0.4 * np.clip(r + 1 - far(dx - 1.5, dy - 2), 0, 1))
        over(img[s], ink * (0.82 + 0.18 * math.cos(turn * 1.3)), np.clip(r + 0.5 - far(dx, dy), 0, 1))
