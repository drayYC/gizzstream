"""The drawing core: seeds, color, the panel, soft masks. numpy and Pillow only; every picture is (128, 160, 3) float32, 0 to 255."""

import collections
import hashlib
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 160, 128
FPS = 30  # pictures a second. Measured on the Pi 4: a whole picture takes 11 ms to send, and 30 a second were sent with none left out
TAU = 2 * math.pi
FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fonts")
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


class Shelf:
    """The last `most` things that were made, by key. Any thread may ask; two that ask at once may both make it, and that is all."""

    def __init__(self, most):
        self.most, self.have = most, collections.OrderedDict()

    def get(self, key, make):
        got = self.have.get(key)
        if got is None:
            got = self.have[key] = make()
            while len(self.have) > self.most:
                self.have.popitem(last=False)
        else:
            try:
                self.have.move_to_end(key)
            except KeyError:  # another thread has just thrown it out
                pass
        return got


# ------------------------------------------------------------------ seeds and noise
def seed(*parts):
    return int(hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()[:8], 16)


class Rand:
    """xorshift32: the same numbers on every machine."""

    def __init__(self, sd):
        self.s = (sd & 0xFFFFFFFF) or 1

    def next(self):
        s = self.s
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        self.s = s
        return s

    def u(self, a=0.0, b=1.0):
        return a + (b - a) * self.next() / 4294967296.0

    def i(self, a, b):
        return a + self.next() % (b - a)

    def pick(self, seq):
        return seq[self.next() % len(seq)]

    def arr(self, n, a=0.0, b=1.0):
        return np.array([self.u(a, b) for _ in range(n)], np.float32)


def noise1(rng, x, octaves=3, period=32):
    """Smooth 1-D noise in about -1..1 at positions x (any array)."""
    out = np.zeros_like(x, np.float32)
    amp, tot = 1.0, 0.0
    f = 1.0 / period
    for _ in range(octaves):
        tab = rng.arr(64, -1, 1)
        p = x * f + 7.3
        i = np.floor(p).astype(int)
        t = p - i
        t = t * t * (3 - 2 * t)
        out += amp * (tab[i % 64] * (1 - t) + tab[(i + 1) % 64] * t)
        tot += amp
        amp *= 0.5
        f *= 2.03
    return out / tot


def noise2(rng, x, y, octaves=3, period=40):
    """Smooth 2-D value noise, about -1..1."""
    out = np.zeros(np.broadcast(x, y).shape, np.float32)
    amp, tot, f = 1.0, 0.0, 1.0 / period
    for _ in range(octaves):
        tab = rng.arr(32 * 32, -1, 1).reshape(32, 32)
        px, py = x * f + 3.7, y * f + 9.1
        ix, iy = np.floor(px).astype(int), np.floor(py).astype(int)
        tx, ty = px - ix, py - iy
        tx = tx * tx * tx * (tx * (tx * 6 - 15) + 10)
        ty = ty * ty * ty * (ty * (ty * 6 - 15) + 10)
        a = tab[iy % 32, ix % 32] * (1 - tx) + tab[iy % 32, (ix + 1) % 32] * tx
        b = tab[(iy + 1) % 32, ix % 32] * (1 - tx) + tab[(iy + 1) % 32, (ix + 1) % 32] * tx
        out += amp * (a * (1 - ty) + b * ty)
        tot += amp
        amp *= 0.5
        f *= 2.01
    return out / tot


# ------------------------------------------------------------------ color
_M1 = np.array(
    [[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]]
)
_M2 = np.array(
    [[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]]
)
_M1I, _M2I = np.linalg.inv(_M1), np.linalg.inv(_M2)


def to_lab(rgb):
    c = np.asarray(rgb, np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return np.cbrt(lin @ _M1.T) @ _M2.T


def from_lab(lab):
    lms = (np.asarray(lab) @ _M2I.T) ** 3
    lin = np.clip(lms @ _M1I.T, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055) * 255.0


def lch(L, C, h):
    """OKLCH to an sRGB tuple; chroma is pulled in until the color fits the gamut."""
    a, b = math.cos(math.radians(h)), math.sin(math.radians(h))
    for k in range(40):
        c = C * (1 - k / 40)
        lms = (np.array([L, c * a, c * b]) @ _M2I.T) ** 3
        lin = lms @ _M1I.T
        if lin.min() >= -0.0005 and lin.max() <= 1.0005:
            break
    return tuple(float(v) for v in from_lab([L, c * a, c * b]))


def hue_of(rgb):
    lab = to_lab(rgb)
    return math.degrees(math.atan2(lab[2], lab[1])) % 360, math.hypot(lab[1], lab[2]), lab[0]


def mix(a, b, t):
    return tuple(from_lab(to_lab(a) * (1 - t) + to_lab(b) * t))


def ramp(stops, n=256, pos=None):
    """n colors through `stops`, mixed in OKLab. pos: where each stop sits, 0..1."""
    P = to_lab(stops)
    pos = np.linspace(0, 1, len(stops)) if pos is None else np.asarray(pos, float)
    t = np.linspace(0, 1, n)
    return from_lab(np.stack([np.interp(t, pos, P[:, k]) for k in range(3)], 1)).astype(np.float32)


def lum(c):
    """WCAG relative luminance."""
    c = np.asarray(c, float) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(lin @ [0.2126, 0.7152, 0.0722])


def contrast(a, b):
    a, b = lum(a), lum(b)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


# ------------------------------------------------------------------ the panel
_BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float32) / 16 - 0.5
_STEP = np.array([255 / 31, 255 / 63, 255 / 31], np.float32)
_TOP = np.array([31, 63, 31], np.float32)
_OFF = np.tile(_BAYER, (H // 4, W // 4))[..., None] * _STEP


def to565(rgb):
    """Float or uint8 RGB (128,160,3) -> uint16 RGB565 with the shipped 4x4 ordered dither."""
    a = np.asarray(rgb, np.float32)
    q = np.clip(np.rint((a + _OFF) / _STEP), 0, _TOP).astype(np.uint16)
    return (q[..., 0] << 11) | (q[..., 1] << 5) | q[..., 2]


def from565(p):
    """RGB565 -> the uint8 RGB that the panel shows."""
    p = np.asarray(p).astype(np.uint16)
    r, g, b = (p >> 11) & 31, (p >> 5) & 63, p & 31
    return np.dstack([r * 255 // 31, g * 255 // 63, b * 255 // 31]).astype(np.uint8)


def panel(rgb):
    """What the panel shows, as a Pillow picture."""
    return Image.fromarray(from565(to565(rgb)))


# ------------------------------------------------------------------ shapes and layers
SS = 4


def shape(draw, w=W, h=H, ss=SS):
    """A mask 0..1 from draw(ImageDraw, scale) at ss times size, averaged down."""
    im = Image.new("L", (w * ss, h * ss), 0)
    draw(ImageDraw.Draw(im), ss)
    return np.asarray(im.resize((w, h), Image.BOX), np.float32) / 255


def under(ys, ss=1):
    """Mask of everything below the curve ys (one y per pixel column), with a soft edge."""
    return np.clip(YY - ys[None, :].astype(np.float32) + 0.5, 0, 1)


def blur(m, s):
    im = Image.fromarray(np.clip(m * 255, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(s)), np.float32) / 255


def dot(img, x, y, r, color, a=1.0, hole=0.0):
    """A small round dot (or ring, with a hole) drawn only where it lands. Changes img."""
    x0, x1, y0, y1 = max(0, int(x - r - 1)), min(W, int(x + r + 2)), max(0, int(y - r - 1)), min(H, int(y + r + 2))
    if x1 <= x0 or y1 <= y0:
        return img
    s = np.s_[y0:y1, x0:x1]
    d = np.hypot(XX[s] - x, YY[s] - y)
    m = np.clip(r + 0.5 - d, 0, 1) * a
    if hole:
        m = m * np.clip(d - hole + 0.5, 0, 1)
    over(img[s], color, m)
    return img


def shift(m, dx, dy):
    out = np.zeros_like(m)
    h, w = m.shape
    x0, x1 = max(0, dx), min(w, w + dx)
    y0, y1 = max(0, dy), min(h, h + dy)
    out[y0:y1, x0:x1] = m[y0 - dy : y1 - dy, x0 - dx : x1 - dx]
    return out


def over(img, color, m):
    """Lay a flat color (or an image) on img through the mask m. Changes img.
    One channel at a time: numpy is several times slower when it has to stretch a mask over three channels."""
    k = 1 - m
    if isinstance(color, np.ndarray) and color.ndim == 3:
        for c in range(3):
            ch = img[..., c]
            ch *= k
            ch += color[..., c] * m
    else:
        for c in range(3):
            ch = img[..., c]
            ch *= k
            ch += m * np.float32(color[c])
    return img


def dim(img, k):
    """Multiply every channel of img by the field k. Changes img."""
    for c in range(3):
        ch = img[..., c]
        ch *= k
    return img


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def out_cubic(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def out_back(t, s=1.4):
    t = min(1.0, max(0.0, t)) - 1
    return t * t * ((s + 1) * t + s) + 1


def place(m, x, y, w=W, h=H):
    """A small mask set into a w x h field with its top left at (x, y)."""
    out = np.zeros((h, w), np.float32)
    mh, mw = m.shape
    x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x + mw), min(h, y + mh)
    if x1 > x0 and y1 > y0:
        out[y0:y1, x0:x1] = m[y0 - y : y1 - y, x0 - x : x1 - x]
    return out


def window(m, x0, y0, pad=0):
    """The part of the field that a small mask set at (x0, y0) can touch, with room for a shadow round it: (slice, mask)."""
    mh, mw = m.shape
    xa, ya, xb, yb = max(0, x0 - pad), max(0, y0 - pad), min(W, x0 + mw + pad), min(H, y0 + mh + pad)
    if xb <= xa or yb <= ya:
        return None, None
    out = np.zeros((yb - ya, xb - xa), np.float32)
    xc, yc, xd, yd = max(xa, x0), max(ya, y0), min(xb, x0 + mw), min(yb, y0 + mh)
    if xd > xc and yd > yc:
        out[yc - ya : yd - ya, xc - xa : xd - xa] = m[yc - y0 : yd - y0, xc - x0 : xd - x0]
    return np.s_[ya:yb, xa:xb], out
