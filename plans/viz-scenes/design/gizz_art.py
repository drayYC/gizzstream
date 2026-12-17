"""gizzstream band art packs (design reference, 2026-12-16).

A pack is a folder of PNGs and one `pack.json` for one band. Two kinds of art:

- a STENCIL is a one-color shape. It is never drawn in its own colors: inside the shape the running scene is
  shifted half-way round its palette, so the scene flows through the mark.
- a SPRITE is a small flat-color picture (or a strip of frames) that crosses the screen slowly in a row.

Where packs live (first hit wins, per band):
    ~/.gizzstream/art/<Collection>/pack.json      the owner's art, never in the repo
    <repo>/timemachine/ui/art/<Collection>/       the built-in pack of original drawings shipped with the code (here: ./art/)
A band's art is the owner's images first, then the built-in ones after them. A band with neither gets no
overlay and runs its scenes as today.

    PYTHONPATH=~/dev/gizzstream python gizz_art.py add ~/gizz-art GratefulDead ~/Downloads/some-logo.jpg
                                                                               # take any image as it comes
    PYTHONPATH=~/dev/gizzstream python gizz_art.py check ~/gizz-art            # is every pack valid?
    PYTHONPATH=~/dev/gizzstream python gizz_art.py sheet ~/gizz-art out.png    # how it will look on the panel
    PYTHONPATH=~/dev/gizzstream python gizz_art.py bench                       # cost of the overlay per frame

Everything is converted once when a pack is first used and kept in memory; nothing is converted per frame.
"""
import json
import logging
import math
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

from timemachine.ui import viz

LOG = logging.getLogger(__name__)

USER_ROOT = os.path.join("~", ".gizzstream", "art")
BUILTIN_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art")

PREVIEW_ROOT = None  # set by `sheet` so a folder on the Mac is looked at in place of ~/.gizzstream/art


def _roots(roots=None):
    return roots or (PREVIEW_ROOT or os.path.expanduser(USER_ROOT), BUILTIN_ROOT)


MAX_FILE = 300 * 1024  # bytes per image
MAX_SIDE = 1024  # pixels, either side of a source image
MAX_ITEMS = 8  # stencils per pack, and sprites per pack
SPRITE_MAX_H = 48
INK = (8, 8, 16)  # the outline around a sprite

# How a scene takes a stencil. Anything not listed takes none.
# SHIFT: inside the shape the scene's colors move this far round its palette (128 = half-way: the opposite colors).
SHIFT = {name: 128 for name in ("swirl", "sunburst", "plasma", "oil", "kaleido", "nonagon", "ripple", "tunnel",
                                "liquid", "rings", "scales", "tiedye", "fuzz")}
SHIFT["lino"] = 4  # the linocut swaps its inks inside the shape
# GLOW: scenes drawn as light on black. The shape is laid in as a flat glow at this palette entry.
GLOW = {"trails": 150, "scope": 120, "infinity": 120, "strings": 120, "milk": 150, "fire": 150, "aurora": 120,
        "storm": 150}

# Scenes that take no band art on top at all.
BARE = ("dvd", "roses", "flash")

# The overlay's clock, in seconds since the scene came on screen. It repeats every CYCLE.
CYCLE = 80.0
STENCIL_IN, STENCIL_OUT, FADE = 10.0, 40.0, 2.0
PARADE_IN, PARADE_OUT = 44.0, 78.0
LEVELS = 8


# ---------------------------------------------------------------- reading a pack
def _clamp(value, low, high, default):
    try:
        return min(high, max(low, type(default)(value)))
    except (TypeError, ValueError):
        return default


def _names(value):
    return [n for n in value if isinstance(n, str)] if isinstance(value, list) else []


def _image_path(folder, entry, problems):
    name = entry.get("file") if isinstance(entry, dict) else None
    if not isinstance(name, str) or os.path.basename(name) != name or not name.lower().endswith(".png"):
        problems.append(f"{name!r}: 'file' must be a PNG file name in the pack folder")
        return None
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        problems.append(f"{name}: file not found")
        return None
    if os.path.getsize(path) > MAX_FILE:
        problems.append(f"{name}: over {MAX_FILE // 1024} KB")
        return None
    return path


def read_manifest(folder):
    """(manifest with only valid entries, list of problems). A missing or broken pack.json gives (None, problems)."""
    problems = []
    try:
        with open(os.path.join(folder, "pack.json"), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        return None, [f"pack.json could not be read ({type(e).__name__})"]
    if not isinstance(raw, dict) or raw.get("pack") != 1:
        return None, ['pack.json must be an object with "pack": 1']
    out = {"stencils": [], "sprites": [], "title": str(raw.get("title", ""))[:60], "icon": None}
    if isinstance(raw.get("icon"), str):
        out["icon"] = _image_path(folder, {"file": raw["icon"]}, problems)
    for entry in (raw.get("stencils") or [])[:MAX_ITEMS]:
        path = _image_path(folder, entry, problems)
        if path:
            out["stencils"].append({
                "path": path,
                "size": _clamp(entry.get("size", 96), 40, 112, 96),
                "invert": bool(entry.get("invert", False)),
                "scenes": _names(entry.get("scenes")),
            })
    for entry in (raw.get("sprites") or [])[:MAX_ITEMS]:
        path = _image_path(folder, entry, problems)
        if path:
            lane = entry.get("lane", "bottom")
            colors = entry.get("colors", "keep")
            out["sprites"].append({
                "path": path,
                "frames": _clamp(entry.get("frames", 1), 1, 8, 1),
                "height": _clamp(entry.get("height", 0), 0, SPRITE_MAX_H, 0),
                "count": _clamp(entry.get("count", 4), 1, 8, 4),
                "lane": lane if lane in ("top", "mid", "bottom") else "bottom",
                "speed": _clamp(entry.get("speed", 8.0), 2.0, 14.0, 8.0),
                "dir": -1 if entry.get("dir") == -1 else 1,
                "bob": _clamp(entry.get("bob", 1.0), 0.0, 10.0, 1.0),
                "gap": _clamp(entry.get("gap", 12), 0, 80, 12),
                "fps": _clamp(entry.get("fps", 3.0), 0.5, 6.0, 3.0),
                "colors": colors if colors in ("keep", "band", "accent") else "keep",
                "outline": bool(entry.get("outline", True)),
                "wallpaper": bool(entry.get("wallpaper", True)),
                "scenes": _names(entry.get("scenes")),
            })
    return out, problems


def find_pack(collection, roots=None):
    """The folder of a band's pack, or None. The owner's folder wins over the built-in placeholder."""
    for root in _roots(roots):
        folder = os.path.join(root, collection)
        if os.path.isfile(os.path.join(folder, "pack.json")):
            return folder
    return None


# ---------------------------------------------------------------- converting images (once)
def _open(path):
    im = Image.open(path)
    if max(im.size) > MAX_SIDE:
        raise ValueError("image is larger than %d px" % MAX_SIDE)
    return im.convert("RGBA")


def _snap565(rgb):
    """A color moved to the nearest one the panel shows exactly, so flat art is not dithered."""
    r, g, b = (int(round(v)) for v in rgb)
    return (round(r / 255 * 31) * 255 // 31, round(g / 255 * 63) * 255 // 63, round(b / 255 * 31) * 255 // 31)


def convert_stencil(path, size=96, invert=False):
    """A full-screen (128, 160) uint8 mask, 0 outside the shape and 255 inside, with soft edges.

    Uses the image's transparency when it has any; otherwise dark-on-light art is read as the shape
    (`invert` reads light-on-dark instead). Scaled to `size` pixels high (at most 148 wide) and centered.
    """
    im = _open(path)
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] < 250:
        mask = alpha
    else:
        gray = im.convert("L")
        mask = gray if invert else gray.point(lambda v: 255 - v)
    box = mask.getbbox()
    if box is None:
        raise ValueError("image is empty")
    mask = mask.crop(box)
    k = min(size / mask.height, 148 / mask.width)
    w, h = max(1, round(mask.width * k)), max(1, round(mask.height * k))
    mask = mask.resize((w, h), Image.LANCZOS)
    mask = mask.point(lambda v: 0 if v < 40 else 255 if v > 215 else int((v - 40) * 255 / 175))
    full = Image.new("L", (viz.W, viz.H), 0)
    full.paste(mask, ((viz.W - w) // 2, max(2, (118 - h) // 2)))
    return np.asarray(full)


def convert_sprite(path, frames=1, height=0, colors="keep", outline=True, palette=None, accent=None):
    """A list of RGBA frames at the size they are drawn: flat colors, hard alpha, a 1 px dark outline.

    Source up to 64 px high is taken as pixel art and scaled by a whole number; larger art is scaled smoothly
    and cut to 6 flat colors. `height` 0 means: pixel art at 2x (1x if that passes 48 px), other art at 32 px.
    """
    strip = _open(path)
    fw = strip.width // frames
    made = []
    for i in range(frames):
        im = strip.crop((i * fw, 0, (i + 1) * fw, strip.height))
        pixel_art = im.height <= 64
        if pixel_art:
            want = height or (im.height * 2 if im.height * 2 <= SPRITE_MAX_H else im.height)
            k = max(1, round(want / im.height))
            while im.height * k > SPRITE_MAX_H and k > 1:
                k -= 1
            im = im.resize((im.width * k, im.height * k), Image.NEAREST)
        else:
            want = height or 32
            im = im.resize((max(1, round(im.width * want / im.height)), want), Image.LANCZOS)
        alpha = im.getchannel("A").point(lambda v: 255 if v >= 128 else 0)
        rgb = im.convert("RGB")
        if colors == "accent" and accent:
            rgb = Image.new("RGB", im.size, _snap565(accent))
        elif colors == "band" and palette:
            ordered = sorted(palette, key=lambda c: 0.30 * c[0] + 0.59 * c[1] + 0.11 * c[2])
            lut = []
            for channel in range(3):
                lut += [_snap565(ordered[min(3, v * 4 // 256)])[channel] for v in range(256)]
            gray = rgb.convert("L")
            rgb = Image.merge("RGB", (gray, gray, gray)).point(lut)
        else:
            if not pixel_art:
                rgb = rgb.quantize(6, method=Image.MEDIANCUT, dither=Image.NONE).convert("RGB")
            a = np.asarray(rgb).astype(np.int32)  # snap every color to an exact panel level
            a[..., 0] = (a[..., 0] * 31 + 127) // 255 * 255 // 31
            a[..., 1] = (a[..., 1] * 63 + 127) // 255 * 255 // 63
            a[..., 2] = (a[..., 2] * 31 + 127) // 255 * 255 // 31
            rgb = Image.fromarray(a.astype(np.uint8))
        if outline:
            pad = Image.new("L", (im.width + 2, im.height + 2), 0)
            pad.paste(alpha, (1, 1))
            grown = pad.filter(ImageFilter.MaxFilter(3))
            out = Image.new("RGBA", pad.size, _snap565(INK) + (0,))
            out.putalpha(grown)
            out.paste(rgb, (1, 1), alpha)
        else:
            out = rgb.copy()
            out.putalpha(alpha)
        made.append(out)
    return made


class Pack:
    """One band's art, converted and ready to draw."""

    def __init__(self, folder, palette=None, accent=None):
        self.folder = folder
        manifest, self.problems = read_manifest(folder)
        self.stencils, self.sprites = [], []
        if manifest is None:
            return
        self.title = manifest["title"]
        for s in manifest["stencils"]:
            try:
                mask = convert_stencil(s["path"], s["size"], s["invert"]).astype(np.uint16)
            except (OSError, ValueError) as e:
                self.problems.append(f"{os.path.basename(s['path'])}: {e}")
                continue
            # mask * k / LEVELS for k = 0..LEVELS: the overlay scales these to the scene's own shift or glow
            fade = [((mask * k) // LEVELS).astype(np.uint8) for k in range(LEVELS + 1)]
            self.stencils.append({"fade": fade, "scenes": s["scenes"], "file": s["path"]})
        for s in manifest["sprites"]:
            try:
                frames = convert_sprite(s["path"], s["frames"], s["height"], s["colors"], s["outline"], palette, accent)
            except (OSError, ValueError) as e:
                self.problems.append(f"{os.path.basename(s['path'])}: {e}")
                continue
            self.sprites.append(dict(s, images=frames, w=frames[0].width, h=frames[0].height))

    def __bool__(self):
        return bool(self.stencils or self.sprites)

    def disk_bytes(self):
        return sum(os.path.getsize(os.path.join(self.folder, f)) for f in os.listdir(self.folder))


_packs = {}


def pack_for(collection, palette=None, accent=None, roots=None):
    """The band's art, or None: the owner's pack first, then the built-in drawings after it, as one pack.

    An owner's pack.json with "replace": true stands alone. Loaded once and kept."""
    key = (collection, tuple(roots or ()))
    if key not in _packs:
        merged = None
        for root in _roots(roots):
            folder = os.path.join(root, collection)
            if not os.path.isfile(os.path.join(folder, "pack.json")):
                continue
            pack = Pack(folder, palette, accent)
            for problem in pack.problems:
                LOG.warning("art pack %s: %s", collection, problem[:120])
            if not pack:
                continue
            if merged is None:
                merged = pack
                if _stands_alone(folder):
                    break
            else:
                merged.stencils = (merged.stencils + pack.stencils)[:MAX_ITEMS]
                merged.sprites = (merged.sprites + pack.sprites)[:MAX_ITEMS]
        _packs[key] = merged
    return _packs[key]


def _stands_alone(folder):
    try:
        with open(os.path.join(folder, "pack.json"), encoding="utf-8") as f:
            return json.load(f).get("replace") is True
    except (OSError, ValueError):
        return False


def icon_mask(collection, box_w, box_h, roots=None):
    """The band's icon as a bool mask no larger than the box, or None when the band has no art.

    The icon is the first of: the owner's pack "icon", the owner's first stencil, the same two of the built-in
    pack. Used by the `dvd` scene."""
    path = None
    for root in _roots(roots):
        folder = os.path.join(root, collection or "")
        if not collection or not os.path.isfile(os.path.join(folder, "pack.json")):
            continue
        manifest, _ = read_manifest(folder)
        if manifest:
            path = manifest["icon"] or (manifest["stencils"][0]["path"] if manifest["stencils"] else None)
        if path:
            break
    if not path:
        return None
    try:
        im = _open(path)
    except (OSError, ValueError):
        return None
    alpha = im.getchannel("A")
    mask = alpha if alpha.getextrema()[0] < 250 else im.convert("L").point(lambda v: 255 - v)
    box = mask.getbbox()
    if box is None:
        return None
    mask = mask.crop(box)
    k = min(box_w / mask.width, box_h / mask.height)
    mask = mask.resize((max(1, round(mask.width * k)), max(1, round(mask.height * k))), Image.LANCZOS)
    return np.asarray(mask) > 150  # a high bar, so thin cut lines survive at icon size


# ---------------------------------------------------------------- drawing
class Overlay:
    """The band art over one scene, for one visit of that scene.

    index(idx, t)  puts the stencil into the scene's index image (before the palette lookup);
    paint(im, t)   pastes the sprites on the RGB picture (after it, before the caption and the bar).
    `t` is seconds since the scene came on screen. Which stencil and which sprite is fixed by the show, the
    track and the step, so the same show looks the same on every box.
    """

    def __init__(self, pack, scene_name, collection, date, track=0, step=0):
        self.mode = "shift" if scene_name in SHIFT else "glow" if scene_name in GLOW else None
        amount = SHIFT.get(scene_name) or GLOW.get(scene_name) or 0
        self.scale = np.array([v * amount // 255 for v in range(256)], np.uint8)  # mask value -> palette steps
        self.hard = amount < 16  # a swap of a few flat inks cannot fade: it is on or off
        self.stencils = [s for s in pack.stencils if not s["scenes"] or scene_name in s["scenes"]] if self.mode else []
        self.sprites = [s for s in pack.sprites if not s["scenes"] or scene_name in s["scenes"]]
        if scene_name in BARE:
            self.stencils, self.sprites = [], []
        self.rng0 = viz.seed(collection, *date, "art", track, step)

    def _pick(self, items, cycle, salt):
        return items[viz.seed(self.rng0, cycle, salt) % len(items)]

    def stencil_level(self, t):
        """How far the stencil is faded in at time t: 0 (not there) to LEVELS."""
        u = t % CYCLE
        if u < STENCIL_IN or u >= STENCIL_OUT:
            return 0
        edge = min(u - STENCIL_IN, STENCIL_OUT - u) / FADE
        return max(1, min(LEVELS, int(edge * LEVELS) + 1)) if edge < 1 else LEVELS

    def index(self, idx, t):
        if not self.stencils:
            return idx
        level = self.stencil_level(t)
        if level == 0:
            return idx
        stencil = self._pick(self.stencils, int(t // CYCLE), "stencil")
        if self.hard:
            return idx + self.scale[(stencil["fade"][LEVELS] >> 7) * np.uint8(255)] if level > LEVELS // 2 else idx
        if self.mode == "shift":
            return idx + self.scale[stencil["fade"][level]]
        return np.maximum(idx, self.scale[stencil["fade"][level]])

    def paint(self, im, t):
        if not self.sprites:
            return im
        u = t % CYCLE
        if u < PARADE_IN or u >= PARADE_OUT:
            return im
        s = self._pick(self.sprites, int(t // CYCLE), "sprite")
        pitch = s["w"] + s["gap"]
        train = s["count"] * pitch - s["gap"]
        speed = max(s["speed"], (viz.W + train) / (PARADE_OUT - PARADE_IN))  # always off screen by PARADE_OUT
        moved = (u - PARADE_IN) * speed
        top = {"top": 4, "mid": (118 - s["h"]) // 2, "bottom": 122 - s["h"]}[s["lane"]]
        flip = int(u * s["fps"])
        for i in range(s["count"]):
            if s["dir"] > 0:
                x = int(moved) - train + i * pitch
            else:
                x = viz.W - int(moved) + i * pitch
            if x <= -s["w"] or x >= viz.W:
                continue
            y = top + int(round(s["bob"] * math.sin(u * 1.7 + i * 1.3)))
            y = min(122 - s["h"], max(0, y))  # never over the progress bar
            frame = s["images"][(flip + i) % len(s["images"])]
            im.paste(frame, (x, y), frame)
        return im


def ambient_picture(scene, overlay, t):
    """One ambient frame as the shipped `screens.ambient` makes it, with the overlay in its two places.
    (The caption and the progress bar are drawn after this, as today.)"""
    idx = scene.frame(t)
    if overlay is not None:
        idx = overlay.index(idx, t)
    im = Image.fromarray(np.clip(viz.fog(scene, viz.smooth_rgb(scene, idx)), 0, 255).astype(np.uint8))
    if overlay is not None:
        overlay.paint(im, t)
    return im


# ---------------------------------------------------------------- taking an image as it comes
def _cut_background(im, tolerance=40):
    """An RGBA copy with the background made clear. An image that already has transparency is kept as is.

    The background is whatever plain color runs round the border. A "transparent" checkerboard that was saved
    into the picture (two light grays in squares) counts as one background. Only background that is joined to
    the border is cut, so white inside the art stays."""
    im = im.convert("RGBA")
    if im.getchannel("A").getextrema()[0] < 250:
        return im
    rgb = np.asarray(im.convert("RGB")).astype(np.int32)
    h, w = rgb.shape[:2]
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    keys, counts = np.unique(border // 8, axis=0, return_counts=True)
    order = np.argsort(-counts)
    grounds = [keys[order[0]] * 8 + 4]
    if len(order) > 1 and counts[order[1]] > 0.2 * len(border):  # a second common border color: a checkerboard
        second = keys[order[1]] * 8 + 4
        if second.min() > 150 and grounds[0].min() > 150 and (second.max() - second.min()) < 24:
            grounds.append(second)
    like = np.zeros((h, w), bool)
    for ground in grounds:
        like |= np.abs(rgb - ground).sum(axis=2) < tolerance
    if len(grounds) == 2:  # and the soft seams between the squares
        low, high = np.minimum(*grounds) - 10, np.maximum(*grounds) + 10
        flat = (rgb.max(axis=2) - rgb.min(axis=2)) < 14
        like |= flat & (rgb >= low).all(axis=2) & (rgb <= high).all(axis=2)
    field = Image.fromarray(np.where(like, 255, 0).astype(np.uint8)).copy()  # a copy, so it can be filled
    from PIL import ImageDraw as _D

    step_x, step_y = max(1, w // 40), max(1, h // 40)
    edge = [(x, y) for x in range(0, w, step_x) for y in (0, h - 1)] + [(x, y) for y in range(0, h, step_y) for x in (0, w - 1)]
    for xy in edge:
        if field.getpixel(xy) == 255:
            _D.floodfill(field, xy, 128)
    clear = np.asarray(field) == 128
    # one pixel more, to take the pale fringe a soft edge leaves behind
    from PIL import ImageFilter as _F

    clear = np.asarray(Image.fromarray(np.where(clear, 255, 0).astype(np.uint8)).filter(_F.MaxFilter(3))) > 0
    out = np.dstack([np.asarray(im.convert("RGB")), np.where(clear, 0, 255).astype(np.uint8)])
    return Image.fromarray(out, "RGBA")


def _to_stencil(im, lines="black"):
    """A white-on-clear shape from any cut-out image, and a word on how it was read.

    Art that is mostly one dark color is the shape itself. Art in several colors becomes its whole outline,
    with its black lines cut back in so the inside still reads. `lines="dark"` also cuts dark colors (a navy
    outline, say), for art whose lines are not black."""
    a = np.asarray(im).astype(np.int32)
    solid = a[..., 3] > 128
    light = (a[..., 0] * 30 + a[..., 1] * 59 + a[..., 2] * 11) // 100
    dark = solid & (light < 72)
    black = solid & (a[..., :3].max(axis=2) < 84)
    share = dark.sum() / max(1, solid.sum())
    cut = dark if lines == "dark" else black
    if share > 0.8:
        shape, how = dark, "dark art read as the shape"
    elif cut.sum() / max(1, solid.sum()) > 0.02:
        shape, how = solid & ~cut, "outline, with the %s lines cut in" % lines
    else:
        shape, how = solid, "outline"
    out = np.zeros(a.shape[:2] + (4,), np.uint8)
    out[shape] = (255, 255, 255, 255)
    return Image.fromarray(out, "RGBA"), how


def add(root, collection, image_path, kind="both", frames=1, lines="black"):
    """Take any image (PNG, JPG, WebP, GIF; any size; plain or clear background) into a band's pack:
    cut its background, trim it, size it, write the stencil and sprite files and their pack.json entries."""
    folder = os.path.join(os.path.expanduser(root), collection)
    os.makedirs(folder, exist_ok=True)
    name = "".join(ch if ch.isalnum() else "-" for ch in os.path.splitext(os.path.basename(image_path))[0].lower()).strip("-") or "art"
    im = _cut_background(Image.open(os.path.expanduser(image_path)))
    box = im.getchannel("A").getbbox()
    if box is None:
        print("nothing left after the background was cut: is the picture on a plain background?")
        return 1
    if frames == 1:
        im = im.crop(box)
    if max(im.size) > 512 * frames:
        k = 512 * frames / max(im.size)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    manifest_path = os.path.join(folder, "pack.json")
    try:
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError):
        manifest = {"pack": 1, "title": "My " + collection + " art", "stencils": [], "sprites": []}
    manifest.setdefault("stencils", [])
    manifest.setdefault("sprites", [])
    if kind in ("both", "sprite"):
        file = name + ".png"
        keep = im
        im.save(os.path.join(folder, file))
        while os.path.getsize(os.path.join(folder, file)) > MAX_FILE and max(im.size) > 96:  # too heavy: go smaller
            im = im.resize((max(1, im.width * 3 // 4), max(1, im.height * 3 // 4)), Image.LANCZOS)
            im.save(os.path.join(folder, file))
        im, small = keep, im
        manifest["sprites"] = [s for s in manifest["sprites"] if s.get("file") != file]
        fw = im.width / frames
        print(f"sprite   {file}  {small.width // frames}x{small.height} px source")
        tall = int(min(38, max(14, round(64 * im.height / fw))))  # no wider than about 64 px on the panel
        wide = tall * fw / im.height
        manifest["sprites"].insert(0, {"file": file, "frames": frames, "height": tall,
                                       "count": 4 if wide <= 40 else 3 if wide <= 56 else 2, "lane": "bottom",
                                       "speed": 7, "bob": 2, "gap": 14})
    if kind in ("both", "stencil") and frames == 1:
        shape, how = _to_stencil(im, lines)
        file = name + "-stencil.png"
        shape.save(os.path.join(folder, file))
        manifest["stencils"] = [s for s in manifest["stencils"] if s.get("file") != file]
        manifest["stencils"].insert(0, {"file": file, "size": 106})
        manifest["icon"] = file  # the newest stencil is also the band's bouncing icon
        print(f"stencil  {file}  ({how})")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")
    print(f"added to {manifest_path}. Now look at it:  python gizz_art.py sheet {root} sheet.png")
    return 0


# ---------------------------------------------------------------- command line
def _packs_in(root):
    root = os.path.expanduser(root)
    if os.path.isfile(os.path.join(root, "pack.json")):
        return [(os.path.basename(os.path.normpath(root)), root)]
    return [(name, os.path.join(root, name)) for name in sorted(os.listdir(root))
            if os.path.isfile(os.path.join(root, name, "pack.json"))]


def check(root):
    """Print what each pack holds and anything wrong with it. Returns 0 when every pack is clean."""
    bad = 0
    total = 0
    for name, folder in _packs_in(root):
        pack = Pack(folder)
        size = pack.disk_bytes()
        total += size
        print(f"{name}: {len(pack.stencils)} stencils, {len(pack.sprites)} sprites, {size / 1024:.0f} KB")
        for s in pack.sprites:
            print(f"    sprite  {os.path.basename(s['path']):22s} {s['w']}x{s['h']} px, {len(s['images'])} frame(s), row of {s['count']}")
        for s in pack.stencils:
            print(f"    stencil {os.path.basename(s['file'])}")
        for problem in pack.problems:
            bad += 1
            print(f"    PROBLEM {problem}")
    print(f"total {total / 1024:.0f} KB on the card")
    return 1 if bad else 0


def sheet(root, out_path):
    """A contact sheet: every stencil and sprite of every pack over that band's scenes, as the panel shows it."""
    import gizz_viz2 as v2
    from timemachine.ui import scenes, theme

    import gizz_art as shared  # the copy the scenes import; this file may be running as __main__

    v2.register()
    rows = []
    if not os.path.isfile(os.path.join(os.path.expanduser(root), "pack.json")):
        shared.PREVIEW_ROOT = os.path.expanduser(root)  # the scenes made of band art look here, not on the box
        shared._packs.clear()
    for name, folder in _packs_in(root):
        date = (5, 8, 1977) if name == "GratefulDead" else (10, 10, 2022)
        colors = v2.era_palette(name, date)
        pack = Pack(folder, colors, theme.band(name)[1])
        names = scenes.band_scenes(name)
        tiles = []
        for k, st in enumerate(pack.stencils):
            for scene_name in [n for n in names if (n in SHIFT or n in GLOW) and (not st["scenes"] or n in st["scenes"])][:2]:
                sc = v2.make_scene2(scene_name, name, date, colors)
                ov = Overlay(pack, scene_name, name, date)
                ov.stencils = [st]
                tiles.append(viz.to_panel(ambient_picture(sc, ov, 24.0)))
        for sp in pack.sprites:
            scene_name = next((n for n in names if n not in BARE and (not sp["scenes"] or n in sp["scenes"])), "swirl")
            sc = v2.make_scene2(scene_name, name, date, colors)
            ov = Overlay(pack, scene_name, name, date)
            ov.sprites = [sp]
            tiles.append(viz.to_panel(ambient_picture(sc, ov, 62.0)))
        tiles = tiles[:6]
        for extra in [n for n in names if n in BARE]:  # the scenes made of the band's art, and the bouncing icon
            sc = v2.make_scene2(extra, name, date, colors)
            t = sc.hits[0][0] + 0.45 if extra == "dvd" else 5.0
            tiles.append(viz.to_panel(ambient_picture(sc, None, t)))
        rows.append(tiles)
    width = max(len(r) for r in rows)
    im = Image.new("RGB", (width * (viz.W + 4), len(rows) * (viz.H + 4)), (24, 24, 28))
    for j, row in enumerate(rows):
        for i, tile in enumerate(row):
            im.paste(tile, (i * (viz.W + 4) + 2, j * (viz.H + 4) + 2))
    im.resize((im.width * 2, im.height * 2), Image.NEAREST).save(out_path)
    print("wrote", out_path)


def bench(frames=200):
    """Cost per frame of the overlay alone, at its busiest moments, and of the whole ambient picture."""
    import time

    import gizz_viz2 as v2
    from timemachine.ui import theme

    v2.register()
    name, date = "GratefulDead", (5, 8, 1977)
    colors = v2.era_palette(name, date)
    pack = pack_for(name, colors, theme.band(name)[1])
    if not pack:
        print("no pack for", name)
        return
    sc = viz.make_scene("swirl", name, date, colors)
    ov = Overlay(pack, "swirl", name, date)
    idx = sc.frame(1.0)
    im = Image.new("RGB", (viz.W, viz.H))

    def ms(fn):
        fn(0)
        t0 = time.perf_counter()
        for i in range(frames):
            fn(i)
        return 1000 * (time.perf_counter() - t0) / frames

    print(f"overlay ms: stencil={ms(lambda i: ov.index(idx, 20.0 + i / 20)):.3f} "
          f"sprites={ms(lambda i: ov.paint(im, 55.0 + i / 20)):.3f}")
    print(f"ambient picture ms (swirl): plain={ms(lambda i: ambient_picture(sc, None, 55 + i / 20)):.2f} "
          f"with stencil={ms(lambda i: ambient_picture(sc, ov, 20 + i / 20)):.2f} "
          f"with sprites={ms(lambda i: ambient_picture(sc, ov, 55 + i / 20)):.2f}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["add"] and len(args) >= 4:
        kind = next((x for x in args[4:] if x in ("stencil", "sprite", "both")), "both")
        frames = next((int(x) for x in args[4:] if x.isdigit()), 1)
        sys.exit(add(args[1], args[2], args[3], kind, frames, "dark" if "dark" in args[4:] else "black"))
    elif args[:1] == ["check"] and len(args) == 2:
        sys.exit(check(args[1]))
    elif args[:1] == ["sheet"] and len(args) == 3:
        sheet(args[1], args[2])
    elif args[:1] == ["bench"]:
        bench()
    else:
        print(__doc__)
