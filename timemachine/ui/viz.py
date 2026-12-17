"""Engine core of the visualizer: random stream, palettes, geometry, scene base class and panel output.

Time-driven, generative "scenes" for the 160x128 panel. No audio input.

How it stays fast enough for a Raspberry Pi in Python:
- Scenes draw an 8-bit index image (which palette entry each pixel shows).
- Geometry (angles, distances, sine tables) is worked out once per scene, so a frame is a handful of
  whole-array integer adds and table lookups.
- One lookup turns indexes into panel-ready RGB565 with ordered dithering: `Palette.lut565[bayer, index]`.

The nine scenes themselves are in scenes.py.
"""
import functools
import hashlib
import math

import numpy as np
from PIL import Image

W, H = 160, 128
FULL_R = 80.0  # pixels per unit radius, full screen
TAU = 2 * math.pi


def seed(*parts):
    """A repeatable 32-bit seed from any parts."""
    return int(hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()[:8], 16)


class Rand:
    """A small repeatable random stream (xorshift32). The same seed gives the same art on
    every machine and every numpy version, so a show's record never changes under you."""

    def __init__(self, sd):
        self.s = (sd & 0xFFFFFFFF) or 1

    def _next(self):
        s = self.s
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        self.s = s
        return s

    def uniform(self, a, b, n=None):
        """A float in [a, b), or an array of n of them."""

        def one():
            return a + (b - a) * self._next() / 4294967296.0

        if n is None:
            return one()
        return np.array([one() for _ in range(n)])

    def integers(self, a, b):
        """An int with a <= x < b."""
        return a + self._next() % (b - a)

    def choice(self, seq):
        """One item of seq."""
        return seq[self._next() % len(seq)]


# ---------------------------------------------------------------- palettes
_BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.uint8)


def bayer_map(h, w, y0=0, x0=0):
    """Bayer threshold index (0..15) for each pixel, anchored to screen coordinates."""
    return np.tile(_BAYER4, (h // 4 + 2, w // 4 + 2))[y0 % 4:y0 % 4 + h, x0 % 4:x0 % 4 + w]


def quantize565(rgb, bayer):
    """rgb float (...,3) 0..255, bayer int (...) 0..15 -> (r5, g6, b5) uint16 arrays."""
    off = (bayer.astype(np.float32) / 16.0 - 0.5)[..., None]
    out = []
    for c, bits in enumerate((5, 6, 5)):
        st = 255.0 / ((1 << bits) - 1)
        level = np.clip(np.round((rgb[..., c] + off[..., 0] * st) / st), 0, (1 << bits) - 1)
        out.append(level.astype(np.uint16))
    return out


def _ramp(colors, n=256, plateau=0.0):
    """Cyclic ramp through `colors`. plateau = share of each segment held flat."""
    k = len(colors)
    P = np.array(colors, np.float32)
    t = np.arange(n) / n * k
    i = np.floor(t).astype(int)
    f = t - i
    if plateau > 0:
        f = np.clip((f - plateau) / (1 - plateau), 0, 1)
    f = f * f * (3 - 2 * f)
    return P[i % k] * (1 - f[:, None]) + P[(i + 1) % k] * f[:, None]


class Palette:
    """256 colors plus the dithered RGB565 lookup tables built from them."""

    def __init__(self, rgb):
        self.rgb = np.asarray(rgb, np.float32)  # (256, 3)
        b = np.arange(16)[:, None] * np.ones(256, int)[None, :]
        r, g, bl = quantize565(np.broadcast_to(self.rgb, (16, 256, 3)), b)
        self.lut565 = ((r << 11) | (g << 5) | bl).astype(">u2")  # (16, 256) big-endian, ready for SPI
        # Same pixels as lut565, as 8-bit RGB for PNGs and for to_rgb().
        self.lut888 = np.dstack([r * 255 // 31, g * 255 // 63, bl * 255 // 31]).astype(np.uint8)

    @classmethod
    def smooth(cls, colors):
        """A smooth cyclic ramp through the colors."""
        return cls(_ramp(colors))

    @classmethod
    def bands(cls, colors, plateau=0.72):
        """Flat bands of each color with soft edges."""
        return cls(_ramp(colors, plateau=plateau))

    @classmethod
    def glow(cls, colors):
        """Black -> colors -> white. For line art with trails (index 0 is black)."""
        stops = [(0, 0, 0), tuple(c * 0.35 for c in colors[0]), colors[0], colors[1 % len(colors)], (255, 255, 255)]
        P = np.array(stops, np.float32)
        t = (np.arange(256) / 255.0) ** 0.8 * (len(stops) - 1)
        i = np.minimum(np.floor(t).astype(int), len(stops) - 2)
        f = (t - i)[:, None]
        return cls(P[i] * (1 - f) + P[i + 1] * f)


# ---------------------------------------------------------------- OKLab color styles
# Ramps are mixed in OKLab, not RGB: an RGB mix of two opposite colors passes through gray-brown mud, while an
# OKLab mix keeps its lightness even and its hue clean. The styles below are plain functions so a scene can call
# `glow(colors)` without touching `Palette.glow`, which older scenes still use.
_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                [0.0883024619, 0.2817188376, 0.6299787005]])
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                [0.0259040371, 0.7827717662, -0.8086757660]])


def to_oklab(rgb):
    """sRGB 0..255 (a color or an array of them) -> OKLab."""
    c = np.asarray(rgb, np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return np.cbrt(lin @ _M1.T) @ _M2.T


def from_oklab(lab):
    """OKLab -> sRGB 0..255 float, clipped to the displayable range."""
    lms = (np.asarray(lab) @ np.linalg.inv(_M2).T) ** 3
    lin = np.clip(lms @ np.linalg.inv(_M1).T, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055) * 255.0


def hue_chroma(rgb):
    """(hue in degrees, chroma, lightness) of a color in OKLCH."""
    L, a, b = to_oklab(rgb)
    return (math.degrees(math.atan2(b, a)) % 360, math.hypot(a, b), L)


def lum(c):
    """OKLab lightness of a color."""
    return to_oklab(c)[0]


def ok_ramp(colors, n=256, plateau=0.0):
    """Cyclic ramp through `colors`, mixed in OKLab. plateau = share of each segment held flat."""
    k = len(colors)
    P = to_oklab(colors)
    t = np.arange(n) / n * k
    i = np.floor(t).astype(int)
    f = t - i
    if plateau > 0:
        f = np.clip((f - plateau) / (1 - plateau), 0, 1)
    f = f * f * (3 - 2 * f)
    return from_oklab(P[i % k] * (1 - f[:, None]) + P[(i + 1) % k] * f[:, None])


def ok_stops(stops, n=256, gamma=1.0):
    """A ramp through `stops` that does not wrap, mixed in OKLab."""
    P = to_oklab(stops)
    t = (np.arange(n) / (n - 1.0)) ** gamma * (len(stops) - 1)
    i = np.minimum(np.floor(t).astype(int), len(stops) - 2)
    f = (t - i)[:, None]
    return from_oklab(P[i] * (1 - f) + P[i + 1] * f)


def by_light(colors):
    """The colors from darkest to lightest."""
    return sorted(colors, key=lum)


def lift(c, amount):
    """A color moved toward white (amount > 0) or black (amount < 0) in OKLab, hue kept."""
    lab = to_oklab(c).copy()
    lab[0] = min(1.0, max(0.0, lab[0] + amount))
    lab[1:] *= 1 - abs(amount) * 0.6
    return tuple(from_oklab(lab))


def flow(colors):
    """Smooth cyclic ramp for flowing scenes."""
    return Palette(ok_ramp(colors))


def flats(colors, plateau=0.72):
    """Flat bands with soft edges."""
    return Palette(ok_ramp(colors, plateau=plateau))


def heat(colors):
    """Black, then the band's colors from darkest to lightest, then near white. A value that fades walks back
    down through band colors and never through gray (dark grays crush on this panel)."""
    d = by_light(colors)
    return Palette(ok_stops([(0, 0, 0), lift(d[0], -0.05), d[1], d[2], d[3], lift(d[3], 0.25)], gamma=0.85))


def glow(colors):
    """Black to the two brightest band colors to white: for line art."""
    d = by_light(colors)
    return Palette(ok_stops([(0, 0, 0), lift(d[2], -0.45), d[2], d[3], (255, 255, 255)], gamma=0.8))


def tints(colors, bands=4):
    """`bands` hue bands of 256/bands levels each: black up to one band color and on to near white.
    index = band * step + level. For particles that each keep their own color while they fade."""
    step = 256 // bands
    d = by_light(colors)[1:] + [(255, 244, 220)]
    out = [ok_stops([(0, 0, 0), lift(d[b % len(d)], -0.3), d[b % len(d)], lift(d[b % len(d)], 0.3)], step, 0.8)
           for b in range(bands)]
    return Palette(np.vstack(out))


def two_layer(a, b, rim, plateau=0.74):
    """Entries 0-126: flat bands of colors `a`. 128-254: flat bands of `b`. 127 and 255: the rim color."""
    out = np.vstack([ok_ramp(a, 128, plateau), ok_ramp(b, 128, plateau)])
    out[127] = out[255] = rim
    return Palette(out)


# ---------------------------------------------------------------- geometry
class Geom:
    """Pixel grid in scene units. Full screen: Geom(). A square texture: Geom.square(n)."""

    def __init__(self, w=W, h=H, cx=None, cy=None, R=FULL_R):
        self.w, self.h, self.R = w, h, R
        cx = (w - 1) / 2 if cx is None else cx
        cy = (h - 1) / 2 if cy is None else cy
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        self.x = (xx - cx) / R
        self.y = (yy - cy) / R
        self.r = np.hypot(self.x, self.y)
        self.th = np.arctan2(self.y, self.x)

    @classmethod
    def square(cls, n, extent=1.3):
        """n x n grid covering radius `extent` (records use the r <= 1 disc of it)."""
        return cls(n, n, R=n / (2 * extent))


def u8(a):
    """Wrap to 0..255."""
    return np.mod(np.round(a), 256).astype(np.uint8)


def phase(a):
    """Radians -> 0..255."""
    return u8(a * 256 / TAU)


def sin_lut(amp):
    """256-entry sine, as wrapped uint8 offsets."""
    return u8(amp * np.sin(np.arange(256) * TAU / 256))


def time_phase(t, rate):
    """Time -> phase step."""
    return int(t * rate * 256 / TAU) & 255


# ---------------------------------------------------------------- scenes
class Scene:
    """Base class. `colors` is the band's 4-color palette; `rng` is seeded per show (and track).

    Only Tunnel has a `fog` attribute: fog() tests for it, so this class must not define one.
    """

    name = "scene"
    fps = 20

    def __init__(self, sd, colors, geom=None, collection=""):
        self.g = geom or Geom()
        self.rng = Rand(sd)
        self.colors = list(colors)
        self.collection = collection  # the show's band; set before setup() so a scene can read it there
        self.setup()

    def setup(self):
        """Build the tables once; the order of random draws here fixes every later value."""
        raise NotImplementedError

    def frame(self, t):
        """The uint8 (h, w) index image at time t, in seconds."""
        raise NotImplementedError


def show_scenes(collection, date, overrides=None):
    """Scene names for a show: its home scene first, then the band's others in order.

    The home is drawn only from scenes that make a good record (not scenes.NOT_HOME); a list with none of those
    draws from all of them. Positions are counted, not names, so a list that repeats a name keeps its order.
    """
    # Imported here because scenes.py imports this module at its top: a top-level import would be a circle.
    from timemachine.ui import scenes

    names = scenes.band_scenes(collection, overrides)
    homes = [i for i, name in enumerate(names) if name not in scenes.NOT_HOME] or range(len(names))
    i = homes[seed(collection, *date, "scene") % len(homes)]
    return names[i:] + names[:i]


def make_scene(name, collection, date, colors, track=0, geom=None):
    """A ready scene, seeded by the show, the scene name and the track."""
    # Imported here for the same reason as in show_scenes.
    from timemachine.ui import scenes

    return scenes.SCENES[name](seed(collection, *date, name, track), colors, geom, collection)


# ---------------------------------------------------------------- output
_BMAP = bayer_map(H, W)


def to_rgb(scene, idx, y0=0, x0=0):
    """Index image -> RGB image holding exactly the dithered RGB565 the panel gets."""
    b = _BMAP if idx.shape == (H, W) and not (y0 or x0) else bayer_map(*idx.shape, y0, x0)
    return scene.pal.lut888[b, idx]


def to_panel_bytes(scene, idx, rotation=90):
    """Index image -> bytes for the panel (native portrait order, big-endian RGB565).
    In the build, pre-rotate the scene's tables once instead of rotating every frame."""
    px = scene.pal.lut565[_BMAP, idx]
    return np.rot90(px, 1 if rotation == 90 else 3).tobytes()


def smooth_rgb(scene, idx):
    """Index image -> undithered float RGB (for textures that get resized or rotated)."""
    return scene.pal.rgb[idx]


def texture(name, collection, date, colors, n=200, t=0.0):
    """Square n x n still of a scene, covering radius 1.3. The record shows the r <= 1 disc;
    blown up 1.6x it lines up with the full-screen scene at the same moment."""
    sc = make_scene(name, collection, date, colors, geom=Geom.square(n))
    return Image.fromarray(np.clip(smooth_rgb(sc, sc.frame(t)), 0, 255).astype(np.uint8))


# The two dither functions below are separate on purpose: they round differently (rgb_to_panel works in
# float32 with quantize565 and integer scaling, to_panel in float64 and multiplies back by the step) and
# they take their offsets in a different order (rgb_to_panel: y before x; to_panel: x before y).
def rgb_to_panel(rgb, y0=0, x0=0):
    """Float or uint8 RGB (h, w, 3) -> uint8 RGB at exact dithered 565 levels."""
    a = np.asarray(rgb, np.float32)
    r, g, b = quantize565(a, bayer_map(a.shape[0], a.shape[1], y0, x0))
    return np.dstack([r * 255 // 31, g * 255 // 63, b * 255 // 31]).astype(np.uint8)


_BAYER_UNIT = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 - 0.5
_STEPS = np.array([255 / ((1 << bits) - 1) for bits in (5, 6, 5)])  # one level of R, G and B, in 0..255
_TOPS = np.array([(1 << bits) - 1 for bits in (5, 6, 5)], np.float64)


@functools.lru_cache(maxsize=16)
def _bayer_steps(h, w, x_phase, y_phase):
    """(offsets, steps, tops), each (h, w, 3) float64, for a region of this size and phase.

    The map repeats every 4 pixels, so x0 and y0 matter only modulo 4. Without the cache each push built the
    tiled map and its product with the step again. Same-shape arrays keep every operation of to_panel on
    contiguous data, which is faster here than broadcasting a 3-value step along the last axis.
    """
    tile = np.tile(_BAYER_UNIT, (h // 4 + 2, w // 4 + 2))[y_phase:y_phase + h, x_phase:x_phase + w]
    made = (tile[..., None] * _STEPS, np.broadcast_to(_STEPS, (h, w, 3)).copy(),
            np.broadcast_to(_TOPS, (h, w, 3)).copy())
    for array in made:
        array.flags.writeable = False  # shared by every thread that dithers
    return made


def to_panel(im, x0=0, y0=0):
    """Ordered dither to exact RGB565 levels, anchored to screen coordinates
    (pass the region's x0, y0 when converting a partial update)."""
    a = np.asarray(im.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    # float64 throughout and a float32 hop before uint8, exactly as the per-channel loop did, so every byte is
    # the same; only the temporaries are fewer.
    offsets, steps, tops = _bayer_steps(h, w, x0 % 4, y0 % 4)
    t = a + offsets
    t /= steps
    np.round(t, out=t)
    np.maximum(t, 0, out=t)
    np.minimum(t, tops, out=t)
    t *= steps
    return Image.fromarray(t.astype(np.float32).astype(np.uint8))


def fog(scene, rgb):
    """Fade a tunnel's vanishing point to black."""
    return rgb * (1 - scene.fog[..., None]) if hasattr(scene, "fog") else rgb
