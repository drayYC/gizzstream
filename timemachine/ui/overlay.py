"""The band's art over an ambient scene: a stencil laid into the scene's index image and a parade of sprites
pasted on the finished picture, on an 80 second clock that starts when the scene comes on screen.

`Art` is a converted `artpack.Pack` plus the stencils' fade tables, made once per Pack object by `prepare`.
`prepare` and `warm` convert and allocate, so they run only on the pre-build thread; the render thread uses
`prepared`, `for_scene` and `Overlay`, which never wait, read a file or convert anything.
"""
import math
import threading

import numpy as np

from timemachine.ui import artpack, viz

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

_lock = threading.Lock()
_arts = {}  # id(Pack) -> Art; the Art holds its Pack, so an id is never reused while its entry is here
_enabled = True


class Art:
    """A Pack with fade tables: `stencils` are dicts with "fade" (LEVELS + 1 uint8 (128, 160) arrays), "scenes" and
    "file"; `sprites` is the Pack's own list. Read only."""

    def __init__(self, pack, stencils):
        """`stencils` are the pack's stencils already converted, each with its fade tables."""
        self.pack, self.stencils, self.sprites = pack, stencils, pack.sprites


def _fade_tables(mask):
    wide = mask.astype(np.uint16)  # a uint8 product would wrap at 255 for every level above 1
    return [(wide * k // LEVELS).astype(np.uint8) for k in range(LEVELS + 1)]


def prepare(pack):
    """The Art of `pack`, made once per Pack object (None for None). Pre-build thread only."""
    if pack is None:
        return None
    art = prepared(pack)
    if art is not None:
        return art
    with _lock:
        art = prepared(pack)
        if art is None:
            stencils = [{"fade": _fade_tables(s["mask"]), "scenes": s["scenes"], "file": s["file"]}
                        for s in pack.stencils]
            art = Art(pack, stencils)
            _arts[id(pack)] = art  # stored only when every table is made
    return art


def prepared(pack):
    """The Art `prepare` made for this very Pack object, else None. No lock, no work, no file."""
    art = _arts.get(id(pack))
    return art if art is not None and art.pack is pack else None


def warm(collection):
    """Read the band's pack and make its Art, unless art is switched off. Pre-build thread only."""
    pack = artpack.pack_for(collection)
    if enabled():
        prepare(pack)


def set_enabled(on):
    """The `art` setting's switch: off means no stencils and no parades (wallpapers and the icon stay)."""
    global _enabled
    _enabled = bool(on)


def enabled():
    """Whether stencils and parades are drawn."""
    return _enabled


def clear():
    """Forget every Art and switch art back on (for tests)."""
    global _enabled
    with _lock:
        _arts.clear()
    _enabled = True


def for_scene(scene, show, step):
    """(Overlay or None, pending). Never waits: a pack or Art that is not ready gives (None, True) so the caller
    asks again on its next visit; art off, a bare scene, no pack or nothing to draw give (None, False)."""
    if not enabled() or scene.name in BARE:
        return None, False
    done, pack = artpack.peek(show.collection)
    if not done:
        return None, True
    if pack is None:
        return None, False
    art = prepared(pack)
    if art is None:
        return None, True
    made = Overlay(art, scene.name, show.collection, tuple(show.date), show.n if step else 0, step)
    return (made if made.stencils or made.sprites else None), False


class Overlay:
    """The band art over one scene, for one visit of that scene.

    index(idx, t)  puts the stencil into the scene's index image (before the palette lookup);
    paint(im, t)   pastes the sprites on the RGB picture (after it, before the caption and the bar).
    `t` is seconds since the scene came on screen. Which stencil and which sprite is fixed by the show, the
    track and the step, so the same show looks the same on every box.
    """

    def __init__(self, art, scene_name, collection, date, track=0, step=0):
        self.mode = "shift" if scene_name in SHIFT else "glow" if scene_name in GLOW else None
        amount = SHIFT.get(scene_name) or GLOW.get(scene_name) or 0
        self.scale = np.array([v * amount // 255 for v in range(256)], np.uint8)  # mask value -> palette steps
        self.hard = amount < 16  # a swap of a few flat inks cannot fade: it is on or off
        self.stencils = [s for s in art.stencils if not s["scenes"] or scene_name in s["scenes"]] if self.mode else []
        self.sprites = [s for s in art.sprites if not s["scenes"] or scene_name in s["scenes"]]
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
