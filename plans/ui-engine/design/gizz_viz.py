"""gizzstream visualizer engine (design reference, 2026-12-13).

Time-driven, generative "scenes" for the 160x128 panel. No audio input.

How it stays fast enough for a Raspberry Pi in Python:
- Scenes draw an 8-bit *index* image (which palette entry each pixel shows).
- Geometry (angles, distances, sine tables) is worked out once per scene, so a
  frame is a handful of whole-array integer adds and table lookups.
- One lookup turns indexes into panel-ready RGB565 with ordered dithering:
  `Palette.lut565[bayer, index]`.

Writing a scene (see SPEC.md "Scenes"): subclass Scene, build tables in
`setup()`, return a uint8 (h, w) array from `frame(t)`. `t` is seconds, so
motion speed never depends on the frame rate. Register it in SCENES.
"""
import hashlib, math
import numpy as np
from PIL import Image, ImageChops, ImageDraw

W, H = 160, 128
FULL_R = 80.0                   # pixels per unit radius, full screen
TAU = 2 * math.pi

def seed(*parts):
    return int(hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()[:8], 16)

class Rand:
    """A small repeatable random stream (xorshift32). The same seed gives the same art on
    every machine and every numpy version, so a show's record never changes under you."""
    def __init__(self, sd): self.s = (sd & 0xFFFFFFFF) or 1
    def _next(self):
        s = self.s; s ^= (s << 13) & 0xFFFFFFFF; s ^= s >> 17; s ^= (s << 5) & 0xFFFFFFFF; self.s = s; return s
    def uniform(self, a, b, n=None):
        one = lambda: a + (b - a) * self._next() / 4294967296.0
        return one() if n is None else np.array([one() for _ in range(n)])
    def integers(self, a, b): return a + self._next() % (b - a)          # a <= x < b
    def choice(self, seq): return seq[self._next() % len(seq)]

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
        out.append(np.clip(np.round((rgb[..., c] + off[..., 0] * st) / st), 0, (1 << bits) - 1).astype(np.uint16))
    return out

def _ramp(colors, n=256, plateau=0.0):
    """Cyclic ramp through `colors`. plateau = share of each segment held flat."""
    k = len(colors); P = np.array(colors, np.float32)
    t = np.arange(n) / n * k; i = np.floor(t).astype(int); f = t - i
    if plateau > 0: f = np.clip((f - plateau) / (1 - plateau), 0, 1)
    f = f * f * (3 - 2 * f)
    return P[i % k] * (1 - f[:, None]) + P[(i + 1) % k] * f[:, None]

class Palette:
    """256 colors plus the dithered RGB565 lookup tables built from them."""
    def __init__(self, rgb):
        self.rgb = np.asarray(rgb, np.float32)                         # (256, 3)
        b = np.arange(16)[:, None] * np.ones(256, int)[None, :]
        r, g, bl = quantize565(np.broadcast_to(self.rgb, (16, 256, 3)), b)
        self.lut565 = ((r << 11) | (g << 5) | bl).astype(">u2")        # (16, 256) big-endian, ready for SPI
        self.lut888 = np.dstack([r * 255 // 31, g * 255 // 63, bl * 255 // 31]).astype(np.uint8)  # same pixels, for PNGs

    @classmethod
    def smooth(cls, colors): return cls(_ramp(colors))
    @classmethod
    def bands(cls, colors, plateau=0.72): return cls(_ramp(colors, plateau=plateau))
    @classmethod
    def glow(cls, colors):
        """Black -> colors -> white. For line art with trails (index 0 is black)."""
        stops = [(0, 0, 0), tuple(c * 0.35 for c in colors[0]), colors[0], colors[1 % len(colors)], (255, 255, 255)]
        P = np.array(stops, np.float32); t = (np.arange(256) / 255.0) ** 0.8 * (len(stops) - 1)
        i = np.minimum(np.floor(t).astype(int), len(stops) - 2); f = (t - i)[:, None]
        return cls(P[i] * (1 - f) + P[i + 1] * f)

# ---------------------------------------------------------------- geometry
class Geom:
    """Pixel grid in scene units. Full screen: Geom(). A square texture: Geom.square(n)."""
    def __init__(self, w=W, h=H, cx=None, cy=None, R=FULL_R):
        self.w, self.h, self.R = w, h, R
        cx = (w - 1) / 2 if cx is None else cx; cy = (h - 1) / 2 if cy is None else cy
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        self.x = (xx - cx) / R; self.y = (yy - cy) / R
        self.r = np.hypot(self.x, self.y); self.th = np.arctan2(self.y, self.x)
    @classmethod
    def square(cls, n, extent=1.3):
        """n x n grid covering radius `extent` (records use the r <= 1 disc of it)."""
        return cls(n, n, R=n / (2 * extent))

def _u8(a):   return np.mod(np.round(a), 256).astype(np.uint8)      # wrap to 0..255
def _phase(a): return _u8(a * 256 / TAU)                             # radians -> 0..255
def _sin_lut(amp):                                                   # 256-entry sine, as wrapped uint8 offsets
    return _u8(amp * np.sin(np.arange(256) * TAU / 256))
def _tp(t, rate): return int(t * rate * 256 / TAU) & 255             # time -> phase step

# ---------------------------------------------------------------- scenes
class Scene:
    """Base class. `colors` is the band's 4-color palette; `rng` is seeded per show (and track)."""
    name = "scene"; fps = 20
    def __init__(self, sd, colors, geom=None):
        self.g = geom or Geom(); self.rng = Rand(sd); self.colors = list(colors)
        self.setup()
    def setup(self): raise NotImplementedError
    def frame(self, t): raise NotImplementedError

class Swirl(Scene):
    """Tie-dye spiral: colors flow outward along warped spiral arms."""
    name = "swirl"
    def setup(self):
        g, rng = self.g, self.rng
        self.arms = rng.integers(1, 4); tw = rng.uniform(1.2, 3.2) * rng.choice([-1, 1])
        self.p1, self.p2 = rng.uniform(0, TAU, 2); k = rng.integers(2, 6)
        self.base = _u8((self.arms * g.th / TAU + tw * g.r) * 256)
        self.a1 = _phase(k * g.th + 4 * g.r); self.a2 = _phase((k + 3) * g.th - 7 * g.r)
        self.s1, self.s2 = _sin_lut(0.22 * 256), _sin_lut(0.12 * 256)
        self.pal = Palette.smooth(self.colors)
    def frame(self, t):
        ph1 = (int(self.p1 * 256 / TAU) + _tp(t, 0.5)) & 255; ph2 = (int(self.p2 * 256 / TAU) - _tp(t, 0.35)) & 255
        return self.base + self.s1[self.a1 + np.uint8(ph1)] + self.s2[self.a2 + np.uint8(ph2)] - np.uint8(int(t * 22) & 255)

class Sunburst(Scene):
    """Poster rays that bend and breathe."""
    name = "sunburst"
    def setup(self):
        g, rng = self.g, self.rng
        self.rays = rng.choice([5, 6, 8, 10, 12]); self.dir = rng.choice([-1, 1])
        self.base = _u8(self.rays * g.th / TAU * 256 / 2)
        self.rad = _phase(g.r * rng.uniform(3.0, 5.5)); self.s = _sin_lut(rng.uniform(18, 34))
        self.ring = _u8(np.floor(g.r * rng.uniform(1.6, 2.6)) * 128)
        c = self.colors; self.pal = Palette.bands([c[0], c[3], c[1], c[3], c[2], c[3]], plateau=0.7)
    def frame(self, t):
        return self.base + self.s[self.rad - np.uint8(_tp(t, 0.9))] + self.ring + np.uint8(int(self.dir * t * 12) & 255)

class _Fields(Scene):
    """Shared: two big wandering sine fields (the classic plasma trick)."""
    freq = (5.0, 9.0); speed = 1.0
    def setup(self):
        g, rng = self.g, self.rng; R = g.R
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w].astype(np.float32)
        x = (xx - g.w) / R; y = (yy - g.h) / R
        f = rng.uniform(*self.freq, 4)
        self.f1 = _u8(64 * np.sin(x * f[0]) + 64 * np.sin(y * f[1] + x * 1.3))
        self.f2 = _u8(64 * np.sin(np.hypot(x, y) * f[2]) + 64 * np.sin((x - y) * f[3] * 0.6))
        self.k = rng.uniform(0.6, 1.4, 4) * self.speed; self.ph = rng.uniform(0, TAU, 4)
    def _offsets(self, t):
        g, k, p = self.g, self.k, self.ph
        o = [math.sin(t * 0.31 * k[0] + p[0]), math.cos(t * 0.23 * k[1] + p[1]), math.sin(t * 0.19 * k[2] + p[2]), math.cos(t * 0.27 * k[3] + p[3])]
        return [int(g.h / 2 * (1 + o[0])), int(g.w / 2 * (1 + o[1])), int(g.h / 2 * (1 + o[2])), int(g.w / 2 * (1 + o[3]))]

class Plasma(_Fields):
    """Lava lamp: slow, smooth color fields."""
    name = "plasma"
    def setup(self):
        super().setup(); self.pal = Palette.smooth(self.colors)
    def frame(self, t):
        g = self.g; a, b, c, d = self._offsets(t)
        return self.f1[a:a + g.h, b:b + g.w] + self.f2[c:c + g.h, d:d + g.w] + np.uint8(int(t * 14) & 255)

class Oil(_Fields):
    """Liquid light show: flat blobs of color with soft edges, like oil on a projector."""
    name = "oil"; freq = (2.2, 4.2); speed = 0.7
    def setup(self):
        super().setup(); self.pal = Palette.bands(self.colors, plateau=0.78)
    def frame(self, t):
        g = self.g; a, b, c, d = self._offsets(t)
        return self.f1[a:a + g.h, b:b + g.w] + self.f2[c:c + g.h, d:d + g.w] + np.uint8(int(t * 6) & 255)

class Kaleido(_Fields):
    """Kaleidoscope: plasma folded into mirrored wedges."""
    name = "kaleido"; freq = (6.0, 11.0); folds = None
    def setup(self):
        super().setup(); g, rng = self.g, self.rng
        n = self.folds or rng.choice([6, 8, 10, 12]); self.n = n
        wedge = TAU / n; th = np.abs(np.mod(g.th + TAU, wedge) - wedge / 2)
        sx = g.r * np.cos(th) * 0.9; sy = g.r * np.sin(th) * 0.9
        self.ix = np.clip(np.round(sx * g.R).astype(np.intp), 0, g.w - 1); self.iy = np.clip(np.round(sy * g.R).astype(np.intp), 0, g.h - 1)
        self.rad = _phase(g.r * 2.0); self.s = _sin_lut(20)
        self.pal = Palette.smooth(self.colors)
    def frame(self, t):
        a, b, c, d = self._offsets(t)
        return self.f1[self.iy + a, self.ix + b] + self.f2[self.iy + c, self.ix + d] + self.s[self.rad - np.uint8(_tp(t, 0.8))] + np.uint8(int(t * 10) & 255)

class Nonagon(Kaleido):
    """Nine-fold kaleidoscope."""
    name = "nonagon"; folds = 9

class Ripple(Scene):
    """Interference rings from drifting centers."""
    name = "ripple"
    def setup(self):
        g, rng = self.g, self.rng
        yy, xx = np.mgrid[0:2 * g.h, 0:2 * g.w].astype(np.float32)
        d = np.hypot((xx - g.w) / g.R, (yy - g.h) / g.R)
        self.d = _u8(d * rng.uniform(2.0, 3.2) * 256 / 2)
        self.k = rng.uniform(0.6, 1.4, 6); self.ph = rng.uniform(0, TAU, 6)
        self.pal = Palette.smooth(self.colors)
    def frame(self, t):
        g, k, p = self.g, self.k, self.ph; out = np.uint8(int(-t * 30) & 255)
        for i in range(3):
            oy = int(g.h / 2 * (1 + 0.8 * math.sin(t * 0.21 * k[2 * i] + p[2 * i]))); ox = int(g.w / 2 * (1 + 0.8 * math.cos(t * 0.17 * k[2 * i + 1] + p[2 * i + 1])))
            out = out + self.d[oy:oy + g.h, ox:ox + g.w]
        return out

class Tunnel(Scene):
    """Wormhole: spiral bands rushing toward you."""
    name = "tunnel"
    def setup(self):
        g, rng = self.g, self.rng
        self.arms = rng.integers(2, 5); self.dir = rng.choice([-1, 1])
        depth = 0.55 / np.maximum(g.r, 0.02)
        self.u = _u8(self.arms * g.th / TAU * 256); self.v = _u8(depth * 256 / 1.1)
        self.wob = _phase(3 * g.th + depth * 2.0); self.s = _sin_lut(16)
        self.fog = np.clip((0.26 - g.r) / 0.20, 0, 1)                    # 1 at the center, 0 beyond r = 0.26
        self.pal = Palette.smooth(self.colors); self.speed = 1.0
    def frame(self, t):
        return self.u + self.v + np.uint8(int(t * 150 * self.speed) & 255) + self.s[self.wob + np.uint8(_tp(t, 1.1))] + np.uint8(int(self.dir * t * 25) & 255)

class Trails(Scene):
    """A glowing rose curve whose echoes drift outward and fade."""
    name = "trails"
    def setup(self):
        g, rng = self.g, self.rng
        self.zoom = 1.055; self.turn = 0.03 * rng.choice([-1, 1])
        self.petals = rng.choice([3, 4, 5, 6, 7]); self.inner = rng.choice([2, 3, 4])
        self.k = rng.uniform(0.7, 1.3, 3)
        self.decay = (np.arange(256) * 0.945).astype(np.uint8); self.tick = 0
        self.im = Image.new("L", (g.w, g.h), 0); self.last = None
        self.pal = Palette.glow(self.colors)
    def _curve(self, t, n=120):
        g = self.g; a = np.linspace(0, TAU, n)
        breathe = 0.30 + 0.07 * math.sin(t * 0.5 * self.k[0])
        rad = breathe * (1 + 0.45 * np.cos(self.petals * a + t * 0.6 * self.k[1]) + 0.18 * np.cos(self.inner * a - t * 0.9 * self.k[2]))
        x = (g.w - 1) / 2 + rad * np.cos(a + t * 0.25) * g.R; y = (g.h - 1) / 2 + rad * np.sin(a + t * 0.25) * g.R
        return list(zip(x.tolist(), y.tolist()))
    def _step(self, t):
        g = self.g; cx, cy = (g.w - 1) / 2, (g.h - 1) / 2
        c, s_ = math.cos(self.turn) / self.zoom, math.sin(self.turn) / self.zoom
        # last frame, pushed outward and turned a little, then dimmed: that is the trail
        im = self.im.transform((g.w, g.h), Image.AFFINE, (c, -s_, cx - c * cx + s_ * cy, s_, c, cy - s_ * cx - c * cy), resample=Image.BILINEAR)
        im = im.point(self.decay.tolist())
        # every sixth tick the curve flashes bright, so the trail reads as rings of echoes
        self.tick += 1; bright = 255 if self.tick % 6 == 0 else 150
        line = Image.new("L", (g.w, g.h), 0)
        ImageDraw.Draw(line).line(self._curve(t), fill=bright, width=max(2, round(g.R / 32)))
        self.im = ImageChops.lighter(im, line)
    def frame(self, t):
        # the trail depends on history: step forward in fixed 1/20 s ticks up to time t
        if self.last is None or t < self.last or t - self.last > 5: self.last = t - 2.5; self.tick = 0; self.im.paste(0, (0, 0, self.g.w, self.g.h))
        while self.last + 0.05 <= t + 1e-6:
            self.last += 0.05; self._step(self.last)
        return np.asarray(self.im)

SCENES = {c.name: c for c in (Swirl, Sunburst, Plasma, Oil, Kaleido, Nonagon, Ripple, Tunnel, Trails)}
GENERAL = ["swirl", "sunburst", "plasma", "oil", "kaleido", "ripple", "tunnel", "trails"]

# Which scenes each band draws from, first = most typical. Unknown bands use GENERAL.
BAND_SCENES = {
    "GratefulDead":                  ["swirl", "trails", "oil", "sunburst"],
    "DeadAndCompany":                ["swirl", "oil", "ripple", "sunburst"],
    "JoeRussosAlmostDead":           ["ripple", "swirl", "plasma", "trails"],
    "DarkStarOrchestra":             ["oil", "swirl", "kaleido", "sunburst"],
    "KingGizzardAndTheLizardWizard": ["nonagon", "tunnel", "plasma", "ripple"],
    "BillyStrings":                  ["sunburst", "ripple", "swirl", "trails"],
    "WidespreadPanic":               ["oil", "plasma", "swirl", "sunburst"],
    "Phish":                         ["ripple", "kaleido", "plasma", "tunnel"],
}

def show_scenes(collection, date):
    """Scene names for a show: its home scene first, then the band's others in order."""
    names = BAND_SCENES.get(collection, GENERAL)
    i = seed(collection, *date, "scene") % len(names)
    return names[i:] + names[:i]

def make_scene(name, collection, date, colors, track=0, geom=None):
    return SCENES[name](seed(collection, *date, name, track), colors, geom)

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

def rgb_to_panel(rgb, y0=0, x0=0):
    """Float or uint8 RGB (h, w, 3) -> uint8 RGB at exact dithered 565 levels."""
    a = np.asarray(rgb, np.float32); r, g, b = quantize565(a, bayer_map(a.shape[0], a.shape[1], y0, x0))
    return np.dstack([r * 255 // 31, g * 255 // 63, b * 255 // 31]).astype(np.uint8)

def fog(scene, rgb):
    """Fade a tunnel's vanishing point to black."""
    return rgb * (1 - scene.fog[..., None]) if hasattr(scene, "fog") else rgb
