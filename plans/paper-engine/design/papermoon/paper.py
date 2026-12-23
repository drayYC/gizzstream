"""Sheets of paper and the shapes that are cut from them."""

import math

import numpy as np

from .core import blur, dim, H, over, TAU


# ------------------------------------------------------------------ cut shapes
def poly(d, ss, pts):
    d.polygon([(a * ss, b * ss) for a, b in pts], fill=255)


def box(d, ss, x0, y0, x1, y1, fill=255):
    d.rectangle([x0 * ss, y0 * ss, x1 * ss - 1, y1 * ss - 1], fill=fill)


def pine(d, ss, x, y, h, w):
    n = max(3, int(h / 4.5))
    left, right = [], []
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        a, b = y - h + h * 0.9 * t0, y - h + h * 0.9 * t1
        s0, s1 = w / 2 * t0 * 0.6, w / 2 * (0.24 + 0.76 * t1)
        left += [(x - s0, a), (x - s1, b)]
        right += [(x + s0, a), (x + s1, b)]
    poly(d, ss, [(x, y - h)] + right + left[::-1])
    box(d, ss, x - 0.8, y - h * 0.12, x + 0.8, y + 1)


def oak(d, ss, rng, x, y, h, w):
    """A spreading live oak."""
    for s in (-1, 1):
        d.line([x * ss, y * ss, (x + s * w * 0.16) * ss, (y - h * 0.55) * ss], fill=255, width=int(1.7 * ss))
    for _ in range(16):
        a, q = rng.u(0, TAU), rng.u(0, 1) ** 0.5
        cx, cy, r = x + math.cos(a) * q * w * 0.4, y - h * 0.68 + math.sin(a) * q * h * 0.2, rng.u(0.1, 0.17) * w
        d.ellipse([(cx - r) * ss, (cy - r * 0.8) * ss, (cx + r) * ss, (cy + r * 0.8) * ss], fill=255)


def agave(d, ss, x, y, h):
    for k in range(-4, 5):
        a = math.radians(90 + k * 19)
        tx, ty = x + math.cos(a) * h * (1 - abs(k) * 0.03), y - math.sin(a) * h
        nx, ny = -math.sin(a) * h * 0.09, -math.cos(a) * h * 0.09
        poly(d, ss, [(x - nx, y + ny * -1), (tx, ty), (x + nx, y - ny * -1)])


def barton(d, ss, x, y):
    """A stone drill hall: gable, corner towers. (x, y) is the middle of its foot. 74 px wide."""
    poly(d, ss, [(x - 27, y), (x - 27, y - 20), (x, y - 31), (x + 27, y - 20), (x + 27, y)])
    for s in (-1, 1):
        cx = x + s * 31
        box(d, ss, cx - 5.5, y - 27, cx + 5.5, y)
        for q in range(3):
            box(d, ss, cx - 5.5 + q * 4, y - 29.5, cx - 5.5 + q * 4 + 3, y - 26)


def barton_windows(d, ss, x, y):
    for i in range(7):
        a = x - 21 + i * 7
        box(d, ss, a - 1.4, y - 18, a + 1.4, y - 13)
        d.ellipse([(a - 1.4) * ss, (y - 19.4) * ss, (a + 1.4) * ss, (y - 16.6) * ss], fill=255)
    d.ellipse([(x - 2.4) * ss, (y - 26.6) * ss, (x + 2.4) * ss, (y - 21.8) * ss], fill=255)
    for s in (-1, 1):
        for k in (0, 1):
            box(d, ss, x + s * 31 - 1.2, y - 22 + k * 8, x + s * 31 + 1.2, y - 18 + k * 8)


def slide(m, dx, dy):
    """Shift a mask by a whole dx and a fractional dy; the bottom row carries on below, the rest is empty."""
    iy = math.floor(dy)
    f = dy - iy

    def at(k):
        out = np.zeros_like(m)
        if k >= 0:
            if k < H:
                out[k:] = m[: H - k]
        else:
            out[: H + k] = m[-k:]
            out[H + k :] = m[-1]
        return out

    out = at(iy) * (1 - f) + at(iy + 1) * f if f else at(iy)
    if dx:
        out = np.roll(out, dx, 1)
        if dx > 0:
            out[:, :dx] = 0
        else:
            out[:, dx:] = 0
    return out


class Sheet:
    """One sheet of paper: its mask, its color, how far it throws a shadow."""

    def __init__(self, mask, color, shade=0.45, soft=3.0, lip=0.0, snow=None):
        self.m, self.c, self.shade, self.soft = mask, np.asarray(color, np.float32), shade, soft
        self.sh = blur(mask, soft) * (1 - mask)
        self.lip = lip
        self.snow = snow

    def lay(self, img, dy=0.0, dx=0, a=1.0):
        m, sh = self.m, self.sh
        if dy or dx:
            m, sh = slide(m, dx, dy), slide(sh, dx, dy)
        dim(img, 1 - np.clip(sh * 1.25, 0, 1) * self.shade * a)
        over(img, self.c, m * a)
        if self.snow is not None:
            cap = np.clip(m - slide(m, 0, 1.6), 0, 1)
            over(img, self.snow, cap * a)
        elif self.lip:
            cap = np.clip(m - slide(m, 0, 1), 0, 1)
            over(img, (255, 255, 255), cap * self.lip * a)
        return img
