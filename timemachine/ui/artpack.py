"""Band art packs, read only: the owner's drawings in ~/.gizzstream/art, then the built-in ones.

A pack is <root>/<Collection>/pack.json and the PNG files it names (format 1). A stencil is a one-color shape;
a sprite is a small flat-color picture. Importing this module reads and decodes nothing: a band's folders are read
and converted once, on first use, and kept (a band with no pack is kept as well). Nothing is ever written, and
nothing raised here reaches a scene: a bad file or entry is dropped with one log line per process, which holds
the band, the entry and a fixed reason, never a path, an exception's text or a value from the owner's files.
The files are owner-supplied and untrusted: sizes are bounded before anything is decoded.
"""
import contextlib
import json
import logging
import math
import os
import stat
import struct
import threading
from io import BytesIO

import numpy as np
from PIL import Image, ImageFilter

from timemachine.ui import theme, viz

logger = logging.getLogger(__name__)

BUILTIN_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "art")

MAX_PACK_JSON = 64 * 1024  # bytes
MAX_FILE = 300 * 1024  # bytes per image
MAX_SIDE = 1024  # pixels, either side of an image
MAX_ITEMS = 8  # stencils, and sprites, per band
SPRITE_MAX_H = 48
SPRITE_MAX_W = 120  # a wallpaper tile is 124 px wide and a motif is drawn with a 2 px outline: wider would overlap itself
INK = (8, 8, 16)  # the outline around a sprite
_PNG = b"\x89PNG\r\n\x1a\n"

# Scenes can be made on several threads at once; one lock keeps a band from being read twice.
_lock = threading.Lock()
_arts = {}
_logged = set()
_record = None  # the list `inspect` is filling, else None; only touched with _lock held
PREVIEW_ROOTS = None  # set only by `preview` (the art tool): the roots a default lookup uses instead of home's


class _Bad(Exception):
    """A problem with a fixed text that is safe to log."""


class Pack:
    """One band's converted art. `stencils`: dicts with "mask" ((128, 160) uint8), "scenes", "file".
    `sprites`: dicts with the entry's settings plus "images" (RGBA frames), "w", "h" and "file". Do not modify."""

    def __init__(self, title, stencils, sprites):
        self.title, self.stencils, self.sprites = title, stencils, sprites

    def __bool__(self):
        return bool(self.stencils or self.sprites)


def clear():
    """Forget every pack and every logged problem (for tests)."""
    with _lock:
        _arts.clear()
        _logged.clear()


def pack_for(collection, roots=None):
    """The band's Pack (the owner's items first, then the built-in ones, at most 8 of each), or None."""
    key = _key(collection, roots)
    if key is None:
        return None
    with _lock:
        try:
            art = _art(key)
            if not art.built:
                art.built = True  # a failure below stays kept as "no pack"
                art.pack = _build(art)
            return art.pack
        except Exception as e:
            _note(key[0], -1, "pack", 0, type(e).__name__)
            return None


def peek(collection, roots=None):
    """(True, Pack or None) if the band is already built, else (False, None). For the render thread: it never waits
    for the lock (a build holds it), reads no file and logs nothing. A name that cannot be a folder is done: no pack."""
    key = _key(collection, roots)
    if key is None:
        return True, None
    if not _lock.acquire(blocking=False):
        return False, None
    try:
        art = _arts.get(key)
        return (True, art.pack) if art is not None and art.built else (False, None)
    finally:
        _lock.release()


def inspect(collection, roots):
    """(Pack or None, [(kind, number, reason)]): the band read afresh from `roots`, with every problem found,
    the icon's included, even one already logged, each once. Leaves no cache entry behind."""
    global _record
    key = _key(collection, roots)
    if key is None:
        return None, []
    found, pack = [], None
    with _lock:
        _arts.pop(key, None)
        _record = found
        try:
            try:
                art = _art(key)
                art.built = True
                pack = art.pack = _build(art)
            except Exception as e:
                _note(key[0], -1, "pack", 0, type(e).__name__)
            try:
                _icon_for(key)
            except Exception as e:
                _note(key[0], -1, "icon", 0, type(e).__name__)
        finally:
            _record = None
            _arts.pop(key, None)
    return pack, list(dict.fromkeys(found))  # a stencil that fails once for the pack and once as icon is one problem


@contextlib.contextmanager
def preview(root):
    """For the art tool: default lookups read `root` first, then the built-in art, never the owner's home folder."""
    global PREVIEW_ROOTS
    PREVIEW_ROOTS = (os.fspath(root), BUILTIN_ROOT)
    clear()
    try:
        yield
    finally:
        PREVIEW_ROOTS = None
        clear()


def wallpaper_motifs(collection, own):
    """The first frame (RGBA) of each wallpaper sprite of the band's pack; if it has none, of `own`'s; else []."""
    for name in (collection, own):
        pack = pack_for(name)
        motifs = [s["images"][0] for s in pack.sprites if s["wallpaper"]] if pack else []
        if motifs:
            return motifs
    return []


def icon_mask(collection, box_w, box_h, roots=None):
    """A read-only bool mask no larger than the box: the first usable of the owner's icon, the owner's stencils,
    the built-in icon, the built-in stencils. None when there is none."""
    key = _key(collection, roots)
    if key is None:
        return None
    with _lock:
        try:
            return _icon_for(key, box_w, box_h)
        except Exception as e:
            _note(key[0], -1, "icon", 0, type(e).__name__)
            return None


def _icon_for(key, box_w=46, box_h=30):
    art = _art(key)
    if (box_w, box_h) not in art.icons:
        art.icons[(box_w, box_h)] = _icon(art, box_w, box_h)
    return art.icons[(box_w, box_h)]


# ---------------------------------------------------------------- looking up and reading
def _key(collection, roots):
    """(collection, roots) with home looked up now, or None for a name that cannot be a plain folder."""
    try:
        if (not isinstance(collection, str) or not collection or collection[0] == "."
                or any(c in "/\\" or ord(c) < 32 for c in collection)):
            return None
        if roots is None:
            roots = PREVIEW_ROOTS if PREVIEW_ROOTS is not None else (
                os.path.expanduser(os.path.join("~", ".gizzstream", "art")), BUILTIN_ROOT)
        return collection, tuple(os.fspath(r) for r in roots)
    except Exception:
        return None


def _note(collection, root, kind, number, reason):
    """Log a problem once per process; callers hold the lock. An active `inspect` hears every one, logged or not."""
    if _record is not None:
        _record.append((kind, number, reason))
    key = (collection, root, kind, number, reason)
    if key not in _logged:
        _logged.add(key)
        logger.warning("art pack %s: %s %d: %s", collection, kind, number, reason)


def _reason(exc):
    if isinstance(exc, _Bad):
        return str(exc)
    return "not found" if isinstance(exc, FileNotFoundError) else type(exc).__name__


def _read(path, limit):
    """The bytes of a regular file of at most `limit` bytes. Links are followed; a pipe cannot block the open."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise _Bad("not a file")
        if info.st_size > limit:
            raise _Bad("too big")
        data, left = [], limit + 1
        while left > 0:
            chunk = os.read(fd, min(left, 65536))
            if not chunk:
                break
            data.append(chunk)
            left -= len(chunk)
    finally:
        os.close(fd)
    data = b"".join(data)
    if len(data) > limit:
        raise _Bad("too big")
    return data


def _decode(root, name):
    """An RGBA image from a PNG in the pack's folder. The size is read from the header before any pixel is."""
    data = _read(os.path.join(root.folder, name), MAX_FILE)
    if len(data) < 24 or data[:8] != _PNG or data[12:16] != b"IHDR":
        raise _Bad("not a PNG")
    w, h = struct.unpack(">II", data[16:24])
    if not w or not h:
        raise _Bad("not a PNG")
    if max(w, h) > MAX_SIDE:
        raise _Bad("too large")
    im = Image.open(BytesIO(data), formats=["PNG"])
    # Pillow takes the size from the last IHDR chunk, not the first one checked above, and opening allocates no pixels.
    if max(im.size) > MAX_SIDE:
        raise _Bad("too large")
    return im.convert("RGBA")


# ---------------------------------------------------------------- pack.json
class _Root:
    """One folder's readable pack.json, as entries not yet converted."""

    def __init__(self, index, folder):
        self.index, self.folder = index, folder
        self.title, self.icon, self.alone = "", None, False
        self.stencils, self.sprites = [], []


class _Art:
    def __init__(self, collection, roots):
        self.collection, self.roots = collection, []
        self.built, self.pack = False, None
        self.icons, self.shape, self.shaped = {}, None, False
        for index, folder in enumerate(roots):
            root = _read_root(collection, index, os.path.join(folder, collection))
            if root is not None:
                self.roots.append(root)
                if root.alone:
                    break  # "replace": the folders after this one are not read


def _art(key):
    art = _arts.get(key)
    if art is None:
        art = _arts[key] = _Art(*key)
    return art


def _read_root(collection, index, folder):
    try:
        raw = json.loads(_read(os.path.join(folder, "pack.json"), MAX_PACK_JSON).decode("utf-8"))
        if not isinstance(raw, dict) or raw.get("pack") != 1:
            raise _Bad("not a pack")
    except (FileNotFoundError, NotADirectoryError):
        return None  # no pack here
    except Exception as e:
        _note(collection, index, "pack", index + 1, _reason(e))
        return None
    root = _Root(index, folder)
    root.alone = raw.get("replace") is True
    if isinstance(raw.get("title"), str):
        root.title = raw["title"][:60]
    if "icon" in raw:
        try:
            root.icon = _file_name(raw["icon"])
        except _Bad as e:
            _note(collection, index, "icon", 1, str(e))
    root.stencils = _items(collection, root, raw, "stencils", "stencil", _stencil_entry)
    root.sprites = _items(collection, root, raw, "sprites", "sprite", _sprite_entry)
    return root


def _file_name(name):
    if (not isinstance(name, str) or not name.lower().endswith(".png") or os.path.basename(name) != name
            or any(c in "/\\\0" for c in name)):
        raise _Bad("bad file name")
    return name


def _items(collection, root, raw, key, kind, make):
    if key not in raw:
        return []
    if not isinstance(raw[key], list):
        _note(collection, root.index, kind, 1, "not a list")
        return []
    items = []
    for number, entry in enumerate(raw[key][:MAX_ITEMS], 1):
        try:
            item = make(entry)
        except Exception as e:
            _note(collection, root.index, kind, number, _reason(e))
            continue
        if item.pop("bad"):
            _note(collection, root.index, kind, number, "bad number")
        item["n"] = number
        items.append(item)
    return items


def _num(entry, key, low, high, default, bad):
    """A number from the entry within its limits. A value that is not a finite number takes the default."""
    if key not in entry:
        return default
    try:
        value = entry[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError
        value = type(default)(value)
    except (ValueError, TypeError, OverflowError):
        bad.append(key)
        return default
    return min(high, max(low, value))


def _names(value):
    return [n for n in value if isinstance(n, str)] if isinstance(value, list) else []


def _stencil_entry(entry):
    entry = entry if isinstance(entry, dict) else {}
    bad = []
    return {"file": _file_name(entry.get("file")), "size": _num(entry, "size", 40, 112, 96, bad),
            "invert": bool(entry.get("invert", False)), "scenes": _names(entry.get("scenes")), "bad": bad}


def _sprite_entry(entry):
    entry = entry if isinstance(entry, dict) else {}
    bad = []
    lane, colors = entry.get("lane", "bottom"), entry.get("colors", "keep")
    return {
        "file": _file_name(entry.get("file")),
        "frames": _num(entry, "frames", 1, 8, 1, bad),
        "height": _num(entry, "height", 0, SPRITE_MAX_H, 0, bad),
        "count": _num(entry, "count", 1, 8, 4, bad),
        "lane": lane if lane in ("top", "mid", "bottom") else "bottom",
        "speed": _num(entry, "speed", 2.0, 14.0, 8.0, bad),
        "dir": -1 if entry.get("dir") == -1 else 1,
        "bob": _num(entry, "bob", 0.0, 10.0, 1.0, bad),
        "gap": _num(entry, "gap", 0, 80, 12, bad),
        "fps": _num(entry, "fps", 0.5, 6.0, 3.0, bad),
        "colors": colors if colors in ("keep", "band", "accent") else "keep",
        "outline": bool(entry.get("outline", True)),
        "wallpaper": bool(entry.get("wallpaper", True)),
        "scenes": _names(entry.get("scenes")),
        "bad": bad,
    }


# ---------------------------------------------------------------- converting images (once)
def _build(art):
    """Convert the entries, the owner's first, until each list holds MAX_ITEMS. A bad one is dropped and logged."""
    stencils, sprites, band = [], [], None
    for root in art.roots:
        for s in root.stencils:
            if len(stencils) >= MAX_ITEMS:
                break
            try:
                mask = _stencil(_decode(root, s["file"]), s["size"], s["invert"])
            except Exception as e:
                _note(art.collection, root.index, "stencil", s["n"], _reason(e))
                continue
            stencils.append({"mask": mask, "scenes": s["scenes"], "file": s["file"]})
        for s in root.sprites:
            if len(sprites) >= MAX_ITEMS:
                break
            try:
                if s["colors"] != "keep" and band is None:
                    band = theme.band(art.collection)  # the band's own four, not a show's era colors
                frames = _sprite(_decode(root, s["file"]), s["frames"], s["height"], s["colors"], s["outline"],
                                 band[2] if band else None, band[1] if band else None)
            except Exception as e:
                _note(art.collection, root.index, "sprite", s["n"], _reason(e))
                continue
            sprites.append(dict(s, images=frames, w=frames[0].width, h=frames[0].height))
    return Pack(art.roots[0].title if art.roots else "", stencils, sprites) if stencils or sprites else None


def _shape(im, invert):
    """The shape of a one-color image as an 'L' mask cropped to its box: its transparency if it has any, else
    dark on light (light on dark with `invert`)."""
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] < 250:
        mask = alpha
    else:
        gray = im.convert("L")
        mask = gray if invert else gray.point(lambda v: 255 - v)
    box = mask.getbbox()
    if box is None:
        raise _Bad("empty image")
    return mask.crop(box)


def _stencil(im, size, invert):
    """A full-screen (128, 160) uint8 mask, 0 outside the shape and 255 inside, with soft edges; at most `size`
    pixels high and 148 wide, centered."""
    mask = _shape(im, invert)
    k = min(size / mask.height, 148 / mask.width)
    w, h = max(1, round(mask.width * k)), max(1, round(mask.height * k))
    mask = mask.resize((w, h), Image.LANCZOS)
    mask = mask.point(lambda v: 0 if v < 40 else 255 if v > 215 else int((v - 40) * 255 / 175))
    full = Image.new("L", (viz.W, viz.H), 0)
    full.paste(mask, ((viz.W - w) // 2, max(2, (118 - h) // 2)))
    return np.asarray(full)


def _snap565(rgb):
    """A color moved to the nearest one the panel shows exactly, so flat art is not dithered."""
    r, g, b = (int(round(v)) for v in rgb)
    return (round(r / 255 * 31) * 255 // 31, round(g / 255 * 63) * 255 // 63, round(b / 255 * 31) * 255 // 31)


def _sprite(strip, frames, height, colors, outline, palette, accent):
    """RGBA frames at the size they are drawn: flat colors, hard alpha, a 1 px dark outline. Art up to 64 px high
    (and at most SPRITE_MAX_W wide) is pixel art, scaled by a whole number; larger art is scaled smoothly and cut to
    6 colors, and shrunk if it would be wider than SPRITE_MAX_W."""
    fw = strip.width // frames
    if fw < 1:
        raise _Bad("more frames than pixels")
    made = []
    for i in range(frames):
        im = strip.crop((i * fw, 0, (i + 1) * fw, strip.height))
        # A wide logo is not pixel art even when it is short: it is shrunk smoothly to fit the tile instead.
        pixel_art = im.height <= 64 and im.width <= SPRITE_MAX_W
        if pixel_art:
            want = height or (im.height * 2 if im.height * 2 <= SPRITE_MAX_H else im.height)
            k = max(1, round(want / im.height))
            while (im.height * k > SPRITE_MAX_H or im.width * k > SPRITE_MAX_W) and k > 1:
                k -= 1
            im = im.resize((im.width * k, im.height * k), Image.NEAREST)
        else:
            want = height or 32
            wide = max(1, round(im.width * want / im.height))
            if wide > SPRITE_MAX_W:  # sized before the resize, so a 1024 px strip never becomes a huge picture
                want, wide = max(1, round(SPRITE_MAX_W * im.height / im.width)), SPRITE_MAX_W
            im = im.resize((wide, want), Image.LANCZOS)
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


# ---------------------------------------------------------------- the icon
def _icon(art, box_w, box_h):
    if not art.shaped:
        art.shaped, art.shape = True, _icon_shape(art)
    shape = art.shape
    if shape is None or box_w <= 0 or box_h <= 0:
        return None
    k = min(box_w / shape.width, box_h / shape.height)
    mask = shape.resize((max(1, round(shape.width * k)), max(1, round(shape.height * k))), Image.LANCZOS)
    mask = np.asarray(mask) > 150  # a high bar, so thin cut lines survive at icon size
    mask.flags.writeable = False
    return mask


def _icon_shape(art):
    """The first image that works, in the order: a pack's icon, then its stencils; the owner's pack first."""
    for root in art.roots:
        if root.icon:
            try:
                return _shape(_decode(root, root.icon), False)
            except Exception as e:
                _note(art.collection, root.index, "icon", 1, _reason(e))
        for s in root.stencils:
            try:
                return _shape(_decode(root, s["file"]), s["invert"])
            except Exception as e:
                _note(art.collection, root.index, "stencil", s["n"], _reason(e))
    return None
