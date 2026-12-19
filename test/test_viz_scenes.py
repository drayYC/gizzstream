"""Tests of the viz-scenes build: the 19 ported scenes against the design reference, the nine shipped scenes
against main, the scene rules, the OKLab color styles and the frame time.

The reference is `plans/viz-scenes/design/`. It is loaded by path under private module objects, so nothing of it
stays in `sys.modules` or `sys.path` and `register()` is never called: the repo's own tables are not touched.
No network, no sleep. HOME is an empty temporary folder in every test, so the owner's ~/.gizzstream is never read
and the art pack cache starts empty.

Tests are named `test_r<n>_...` after the requirement they prove (the naming rule V1 reads); the parity, strip and shipped-hash tests have
one case per scene, the scene's name being one whole dash-separated part of the id.
"""
import ast
import concurrent.futures
import contextlib
import copy
import datetime
import gc
import hashlib
import importlib.util
import inspect
import itertools
import json
import logging
import math
import os
import statistics
import subprocess
import sys
import threading
import time
import types
import weakref

import numpy as np
import pytest
from PIL import Image, ImageDraw

from timemachine.ui import adapters, anim, artpack, prebuild, records, scenes, screens, settings, states, theme, viz
from timemachine.ui import app as app_mod
from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod

from .ui_fakes import LIMIT, AppClock, MenuRig, RecordingRenderer, menu_lookup, menu_tapes_of

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESIGN = os.path.join(REPO, "plans", "viz-scenes", "design")

NEW_SCENES = ("liquid", "milk", "scope", "stars", "fire", "drip", "storm", "aurora", "dvd",
              "lino", "rings", "scales", "fuzz", "tiedye", "roses", "flash", "strings", "infinity", "fuse")
SHIPPED_SCENES = ("swirl", "sunburst", "plasma", "oil", "kaleido", "nonagon", "ripple", "tunnel", "trails")

DATE = (5, 8, 1977)
TIMES = (0.0, 2.0, 4.0, 8.0, 16.0, 32.0)
GEOMS = {
    "full": viz.Geom,
    "square": lambda: viz.Geom.square(200),
}


# ---------------------------------------------------------------- shared fixtures and helpers
@pytest.fixture(autouse=True)
def empty_home(tmp_path, monkeypatch):
    """HOME is an empty temporary folder and the art pack cache is fresh, before and after each test."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    artpack.clear()
    yield home
    artpack.clear()


@contextlib.contextmanager
def _swapped_modules(**modules):
    """Put modules in `sys.modules` for a moment, and put back exactly what was there (or nothing)."""
    missing = object()
    saved = {name: sys.modules.get(name, missing) for name in modules}
    sys.modules.update(modules)
    try:
        yield
    finally:
        for name, old in saved.items():
            if old is missing:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old


def _load_design(name):
    """One file of the design folder as a module nobody else can import. No bytecode file is written there."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(DESIGN, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Reference:
    """The design's `gizz_art`, `gizz_viz2` and `render_viz2`, loaded once and kept out of `sys.modules`."""

    def __init__(self):
        wrote = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            self.art = _load_design("gizz_art")
            self.v2 = _load_design("gizz_viz2")
            # render_viz2 imports the two by their plain names at the top.
            with self.imports():
                self.render = _load_design("render_viz2")
        finally:
            sys.dont_write_bytecode = wrote
        self.classes = {cls.name: cls for cls in self.v2.NEW}

    def imports(self):
        """The reference's modules under their plain names, for the `import gizz_art` its scenes do in setup()."""
        return _swapped_modules(gizz_art=self.art, gizz_viz2=self.v2)

    def scene(self, name, colors, geom, collection):
        """A reference scene built directly (not through its tables), seeded as `viz.make_scene` seeds.

        `collection` is passed on the way the reference's `_Wallpaper` needs after the port: the base class sets
        `self.collection`, which would hide the class attribute. `dvd` reads its band from the reference's context.
        """
        self.art._packs.clear()
        self.v2._context["collection"] = collection
        try:
            with self.imports():
                return self.classes[name](viz.seed(collection, *DATE, name, 0), colors, geom, collection)
        finally:
            self.v2._context["collection"] = None


@pytest.fixture(scope="module")
def ref():
    return Reference()


def band_colors(band):
    return theme.band(band)[2]


def collection_for(name, band):
    """The band whose art a scene draws: `roses` and `flash` name their own, which the reference passes."""
    return {"roses": "GratefulDead", "flash": "BillyStrings"}.get(name, band)


def run_frames(scene, times=TIMES):
    """Frames at `times` in order, copied (a scene may hand back the same buffer each time)."""
    return [np.array(scene.frame(t)) for t in times]


# ---------------------------------------------------------------- pixels equal to the design's
def _design_wallpaper_setup_wrapped(self):
    """The design's `_Wallpaper.setup`, copied, with only the dot's `ellipse` moved inside the 9-offset wrap loop.

    The design draws each dot once, so the dots on the tile's edges are cut; the port draws them whole. The design
    folder is not edited, so a case compares against this copy instead. The draws from `rng` and their order are
    the design's own.
    """
    import gizz_art
    import gizz_viz2 as v2

    g, rng = self.g, self.rng
    pack = gizz_art.pack_for(self.collection, self.colors, None)
    motifs = [s["images"][0] for s in (pack.sprites if pack else []) if s.get("wallpaper", True)]
    cw, ch = self.cell
    cols = 2
    rows = max(2, 2 * ((len(motifs) + 1) // 2))
    tile = Image.new("RGB", (cw * cols, ch * rows), self.ground)
    d = ImageDraw.Draw(tile)
    order = list(range(len(motifs)))
    k = 0
    for r in range(rows):
        for col in range(cols):
            cx = col * cw + cw // 2 + (cw // 2 if r % 2 else 0)
            cy = r * ch + ch // 2
            x, y = (cx + cw // 2) % tile.width, (cy + ch // 2) % tile.height
            for wx in (-tile.width, 0, tile.width):
                for wy in (-tile.height, 0, tile.height):
                    d.ellipse((x + wx - 2, y + wy - 2, x + wx + 2, y + wy + 2), fill=self.dots)
            if motifs:
                m = motifs[order[k % len(order)]]
                k += 1
                for wx in (-tile.width, 0, tile.width):
                    for wy in (-tile.height, 0, tile.height):
                        tile.paste(m, (cx - m.width // 2 + wx, cy - m.height // 2 + wy), m)
    q = tile.quantize(255, method=Image.MEDIANCUT, dither=Image.NONE)
    table = np.zeros((256, 3), np.float32)
    flat = np.array(q.getpalette()[:768], np.float32).reshape(-1, 3)
    table[:len(flat)] = flat
    self.pal = v2.Palette(table)
    idx = np.asarray(q, np.uint8)
    self.th, self.tw = idx.shape
    self.big = np.tile(idx, (g.h // self.th + 2, g.w // self.tw + 2))
    self.k = rng.uniform(0.8, 1.2, 2)
    self.dir = rng.choice([-1, 1])


@pytest.mark.parametrize("band", ["GratefulDead", "Phish"])
@pytest.mark.parametrize("geom", sorted(GEOMS))
@pytest.mark.parametrize("name", NEW_SCENES)
def test_r1_parity_with_reference(name, geom, band, ref, monkeypatch):
    if name in ("roses", "flash"):
        monkeypatch.setattr(ref.v2._Wallpaper, "setup", _design_wallpaper_setup_wrapped)  # undone when the case ends
    collection = collection_for(name, band)
    colors = band_colors(band)
    ours = viz.make_scene(name, collection, DATE, colors, geom=GEOMS[geom]())
    theirs = ref.scene(name, colors, GEOMS[geom](), collection)
    for t, mine, expected in zip(TIMES, run_frames(ours), run_frames(theirs)):
        assert mine.dtype == np.uint8 and mine.shape == expected.shape
        assert np.array_equal(mine, expected), f"{name} differs from the reference at t={t}"


# ---------------------------------------------------------------- the design's strip pictures
STRIP_LIMIT = 2.0  # mean absolute difference, in levels of 255


@pytest.mark.parametrize("name", NEW_SCENES)
def test_r2_strip_matches_reference_picture(name, ref):
    render = ref.render
    # The recipe of render_viz2.strips(): the first call of each interval is repeated, because scenes that keep
    # state between frames come out differently without it.
    scene = render.scene_for(name, render.band_of(name))
    tiles, last = [], 0.0
    for t in render.TIMES:
        tiles.append(render.panel(scene, render.run(scene, t, t_from=last)))
        last = t
    mine = np.hstack(tiles).astype(np.int16)
    with Image.open(os.path.join(DESIGN, "frames", f"{name}-strip.png")) as picture:
        expected = np.asarray(picture.convert("RGB"), np.int16)
    assert mine.shape == expected.shape
    difference = float(np.abs(mine - expected).mean())
    assert difference < STRIP_LIMIT, f"{name}: mean difference {difference:.3f} of 255"


# ---------------------------------------------------------------- the nine shipped scenes keep every pixel
# Taken from an export of 0ded49c (the base), never from this branch: SHA-256 of the frames at TIMES, in order,
# for each of the two cases of `shipped_digest`.
SHIPPED_DIGESTS = {
    "swirl": "af60d878ecb535700e04e325981aa87fbb62741d13ed4cfa0fcee0403f1b5712",
    "sunburst": "0f9acafb3c640bd3427684e67d7bee31c5f4cf715b6d7f853f7e7c5e04ee836c",
    "plasma": "a1ebc37ca63ee60014e0bf2421151dfbeaa3169077c19c6a7eb83bbf3de7f0cb",
    "oil": "93b4e183bc128bfc68709efa8d222709cb82ef16d3e067df764f7c2fedca123c",
    "kaleido": "f90f35cc7e1c9e47122e16479303edd1ff0d4aa8bc217fd838ca90c1bd7a37d0",
    "nonagon": "e64393973b028a598984d4247ec632bca1b5060e2f0fe2bbb807832f519f364c",
    "ripple": "0209e502ad3b1c1569c7ef76c044a7ccd9a2bf8d86f007f90be4b03e62ec9e7b",
    "tunnel": "c5927c0fab3e8363b2deb00c7fb96f7f41e649a5021ab759b8e0ead6172ac06d",
    "trails": "4d0dd9f69f46a4b552de8c61966c6e4c6333310a81ca21216b868091926c2035",
}
# Colors are written out, not read from `theme`, so a palette change cannot move these pictures.
SHIPPED_CASES = (
    ("GratefulDead", [(235, 35, 60), (255, 236, 214), (40, 90, 235), (14, 16, 70)], viz.Geom),
    ("Phish", [(30, 120, 255), (255, 60, 40), (250, 245, 235), (10, 14, 40)], lambda: viz.Geom.square(200)),
)


def shipped_digest(name):
    digest = hashlib.sha256()
    for collection, colors, make_geom in SHIPPED_CASES:
        scene = viz.make_scene(name, collection, DATE, colors, geom=make_geom())
        for t in TIMES:
            digest.update(np.ascontiguousarray(scene.frame(t)).tobytes())
    return digest.hexdigest()


@pytest.mark.parametrize("name", SHIPPED_SCENES)
def test_r3_shipped_scene_is_byte_identical_to_main(name):
    assert shipped_digest(name) == SHIPPED_DIGESTS[name]


# ---------------------------------------------------------------- the scene rules, for the new scenes
# Scenes that write into these arrays on every call: scratch, not tables. `view` is the part of `pad` that the
# picture shows, so it changes when `pad` does.
_PLOT = {"pad", "view", "px", "py"}
SCRATCH = {
    "scope": _PLOT | {"b1", "b2", "b3"},
    "strings": _PLOT | {"b1", "b2", "b3"},
    "infinity": _PLOT | {"b1", "b2", "b3"},
    "stars": _PLOT | {"z", "a", "b", "lev"},
    "fire": {"buf", "acc", "out"},
    "dvd": _PLOT,
    "fuse": _PLOT,
    "drip": {"canvas"},
    "rings": {"u", "v", "w"},
    "scales": {"u", "v", "w"},
}
RULE_GEOMS = {
    **GEOMS,
    "off_centre": lambda: viz.Geom(96, 72, cx=10),
    # Odd sides; smaller than this the `dvd` icon box (46 x 30) no longer fits, as in the reference.
    "small": lambda: viz.Geom(61, 41),
}
RULE_SHAPES = {"full": (128, 160), "square": (200, 200), "off_centre": (72, 96), "small": (41, 61)}
RULE_TIMES = (0.0, 1.0, 7.3, 7.35)


def make_new(name, geom=None, track=0):
    return viz.make_scene(name, "GratefulDead", DATE, band_colors("GratefulDead"), track, geom)


class SpyArray(np.ndarray):
    """A scene table that records each float array of frame size made from it (operators, astype, indexing)."""

    events = None  # the list a running spy fills; None when no spy runs
    floor = 0

    def __array_finalize__(self, obj):
        if SpyArray.events is None or not isinstance(obj, SpyArray):
            return
        if self.dtype.kind in "fc" and self.size >= SpyArray.floor \
                and not np.may_share_memory(self.view(np.ndarray), obj.view(np.ndarray)):
            SpyArray.events.append(f"new {self.dtype} array of shape {self.shape} made from a scene table")


class NumpySpy:
    """Stands in for the module name `np` while frame() runs: records float arrays of frame size that a numpy
    function makes out of nothing (np.zeros, np.where, np.hypot, ...)."""

    def __init__(self, events, floor):
        self.events, self.floor = events, floor

    def __getattr__(self, name):
        attr = getattr(np, name)
        if not callable(attr) or attr is np.ndarray:
            return attr

        def wrapped(*args, **kwargs):
            result = attr(*args, **kwargs)
            sources = [a.view(np.ndarray) for v in list(args) + list(kwargs.values())
                       for a in (v if isinstance(v, (list, tuple)) else [v]) if isinstance(a, np.ndarray)]
            for out in result if isinstance(result, (list, tuple)) else [result]:
                if isinstance(out, np.ndarray) and out.dtype.kind in "fc" and out.size >= self.floor \
                        and not any(np.may_share_memory(out.view(np.ndarray), s) for s in sources):
                    self.events.append(f"np.{name} made a {out.dtype} array of shape {out.shape}")
                    if out is result:  # what the scene does with it next is spied too
                        return result.view(SpyArray)
            return result

        return wrapped


@pytest.mark.parametrize("geom", sorted(GEOMS))
@pytest.mark.parametrize("name", NEW_SCENES)
def test_r4_frame_makes_no_float_array_of_frame_size(name, geom, monkeypatch):
    scene = make_new(name, GEOMS[geom]())
    plain = make_new(name, GEOMS[geom]())
    expected = run_frames(plain, RULE_TIMES)  # a spied scene must still draw the same picture
    for owner in (scene, scene.g):
        for key, value in list(vars(owner).items()):
            if isinstance(value, np.ndarray):
                setattr(owner, key, value.view(SpyArray))
    events, got = [], []
    with monkeypatch.context() as patch:
        floor = scene.g.h * scene.g.w
        patch.setattr(SpyArray, "events", events)
        patch.setattr(SpyArray, "floor", floor)
        for module in (scenes, viz):
            patch.setattr(module, "np", NumpySpy(events, floor))
        for t in RULE_TIMES:
            got.append(np.array(scene.frame(t)))
    assert events == [], f"{name} made float arrays in frame(): {events[:4]}"
    for t, want, mine in zip(RULE_TIMES, expected, got):
        assert np.array_equal(want, mine), f"{name} drew differently under the spy at t={t}"


def table_copies(scene):
    """Copies of every ndarray the scene, its palette and its Geom hold, except the scene's own scratch."""
    copies = {}
    for owner, obj in (("scene", scene), ("pal", scene.pal), ("g", scene.g)):
        for key, value in vars(obj).items():
            if isinstance(value, np.ndarray) and not (owner == "scene" and key in SCRATCH.get(scene.name, ())):
                copies[f"{owner}.{key}"] = value.copy()
    return copies


@pytest.mark.parametrize("name", NEW_SCENES)
def test_r4_frame_changes_no_table(name):
    scene = make_new(name)
    before = table_copies(scene)
    assert before  # there are tables to compare
    scene.frame(7.3)
    scene.frame(0.0)
    scene.frame(7.3)
    after = table_copies(scene)
    assert after.keys() == before.keys()
    for key, table in before.items():
        assert np.array_equal(after[key], table), f"{name}: frame() changed {key}"


@pytest.mark.parametrize("geom", sorted(RULE_GEOMS))
@pytest.mark.parametrize("name", NEW_SCENES)
def test_r4_any_geom_gives_uint8_of_its_shape(name, geom):
    scene = make_new(name, RULE_GEOMS[geom]())
    for t in RULE_TIMES:
        frame = scene.frame(t)
        assert frame.dtype == np.uint8
        assert frame.shape == RULE_SHAPES[geom]


@pytest.mark.parametrize("name", NEW_SCENES)
def test_r4_same_seed_same_picture(name):
    one, two = make_new(name), make_new(name)
    other_track = make_new(name, track=1)
    # Other scenes drawing random numbers in between must not matter: the scene's own generator is its only one.
    viz.Rand(5).uniform(0, 1, 7)
    for t, a, b in zip(RULE_TIMES, run_frames(one, RULE_TIMES), run_frames(two, RULE_TIMES)):
        assert np.array_equal(a, b), f"{name} differs between two scenes with one seed at t={t}"
    assert not all(np.array_equal(a, b) for a, b in zip(run_frames(one, RULE_TIMES), run_frames(other_track, RULE_TIMES))), \
        f"{name} ignores its seed"


# ---------------------------------------------------------------- the collection reaches the scene
class _Probe(viz.Scene):
    """Records the collection it holds while setup() runs, which is when a scene can use it."""

    name = "probe"
    seen = None

    def setup(self):
        type(self).seen = self.collection
        self.pal = viz.Palette.smooth(self.colors)

    def frame(self, t):
        return np.zeros((self.g.h, self.g.w), np.uint8)


def test_r5_scene_holds_its_collection_during_setup():
    _Probe.seen = None
    _Probe(1, band_colors("Phish"), None, "Phish")
    assert _Probe.seen == "Phish"
    _Probe(1, band_colors("Phish"), collection="BillyStrings")
    assert _Probe.seen == "BillyStrings"
    _Probe(1, band_colors("Phish"))
    assert _Probe.seen == ""  # a scene made without one still has the attribute


def test_r5_make_scene_passes_the_collection_on(monkeypatch):
    assert list(inspect.signature(viz.make_scene).parameters) == ["name", "collection", "date", "colors", "track", "geom"]
    monkeypatch.setitem(scenes.SCENES, "probe", _Probe)
    _Probe.seen = None
    viz.make_scene("probe", "WidespreadPanic", DATE, band_colors("WidespreadPanic"))
    assert _Probe.seen == "WidespreadPanic"
    assert viz.make_scene("roses", "BillyStrings", DATE, band_colors("BillyStrings")).collection == "BillyStrings"


@pytest.mark.parametrize("name", SHIPPED_SCENES)
def test_r5_shipped_class_does_not_mention_collection(name):
    cls = scenes.SCENES[name]
    # Its own source and that of the shipped helpers it builds on (a base in `scenes`; `Scene` itself is in viz).
    for klass in (k for k in cls.__mro__ if k.__module__ == scenes.__name__):
        assert "collection" not in inspect.getsource(klass), f"{klass.__name__} mentions the collection"


def test_r5_scenes_table_holds_28_names():
    assert len(scenes.SCENES) == 28
    assert set(scenes.SCENES) == set(SHIPPED_SCENES) | set(NEW_SCENES)
    assert all(cls.name == name for name, cls in scenes.SCENES.items())


# ---------------------------------------------------------------- the OKLab functions and the six styles
SETS = (
    [(235, 35, 60), (255, 236, 214), (40, 90, 235), (14, 16, 70)],
    [(0, 0, 0), (255, 255, 255), (128, 128, 128), (10, 200, 30)],
    [(242, 84, 48), (214, 44, 40), (236, 176, 44), (40, 130, 112), (22, 16, 20)],
    [(255, 104, 40), (255, 150, 30), (204, 62, 28), (6, 44, 54)],
)
ODD_LABS = [[0.5, 0.1, -0.1], [0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.7, -0.2, 0.15], [0.3, 0.3, 0.3]]
FUNCTION_CALLS = {
    "to_oklab": [(c,) for s in SETS for c in s] + [(np.array(SETS[0]),), ((0, 0, 0),), ((255, 255, 255),)],
    "from_oklab": [(lab,) for lab in ODD_LABS] + [(viz.to_oklab(c),) for s in SETS for c in s]
    + [(np.array(ODD_LABS),)],
    "hue_chroma": [(c,) for s in SETS for c in s],
    "lum": [(c,) for s in SETS for c in s],
    "ok_ramp": [(s,) for s in SETS] + [(SETS[0], 64, 0.5), (SETS[2], 100, 0.72), (SETS[1][:2], 256, 0.0)],
    "ok_stops": [(s,) for s in SETS] + [(SETS[0], 100, 0.8), (SETS[2], 40, 2.0), (SETS[1][:2], 256, 1.0)],
    "by_light": [(s,) for s in SETS],
    "lift": [(c, a) for s in SETS[:2] for c in s for a in (-0.3, -0.04, 0.0, 0.25, 0.9)],
}
STYLE_CALLS = {
    "flow": [(s,) for s in SETS],
    "flats": [(s,) for s in SETS] + [(SETS[0], 0.3)],
    "heat": [(s,) for s in SETS],
    "glow": [(s,) for s in SETS],
    "tints": [(s,) for s in SETS] + [(SETS[0], 2), (SETS[0], 8)],
    "two_layer": [(SETS[0], SETS[3], (255, 244, 220)), (SETS[2], SETS[1], (0, 0, 0)), (SETS[3], SETS[0], (10, 20, 30), 0.5)],
}
# The shipped Palette methods, as at 0ded49c: SHA-256 of rgb, lut565 and lut888 over the first three SETS.
PALETTE_DIGESTS = {
    "smooth": "414ecc82cd2f5d71a7d2f09589649fd3b2edaafb0b3be52be64650e20b539a20",
    "bands": "609bc1f9004f30c26347303160f43856e4f782f804be495873e0dcfb612bedf1",
    "bands_half": "4b7a5c514627f9cadf5fc5a73e16129c42a3086866d2f12b6fc1c51215018c0d",
    "glow": "0bb89f842a9853f33f1cbb97d11c499b8efef240e1fd840ef735237e47449f11",
}


def same_value(a, b):
    if isinstance(a, list):
        return len(a) == len(b) and all(same_value(x, y) for x, y in zip(a, b))
    return np.array_equal(np.asarray(a), np.asarray(b))


@pytest.mark.parametrize("function", sorted(FUNCTION_CALLS))
def test_r8_oklab_function_gives_the_reference_value(function, ref):
    for args in FUNCTION_CALLS[function]:
        assert same_value(getattr(viz, function)(*args), getattr(ref.v2, function)(*args)), f"{function}{args}"


@pytest.mark.parametrize("style", sorted(STYLE_CALLS))
def test_r8_style_gives_the_reference_table(style, ref):
    for args in STYLE_CALLS[style]:
        mine, theirs = getattr(viz, style)(*args), getattr(ref.v2, style)(*args)
        for table in ("rgb", "lut565", "lut888"):
            assert np.array_equal(getattr(mine, table), getattr(theirs, table)), f"{style}{args}: {table}"


@pytest.mark.parametrize("method", sorted(PALETTE_DIGESTS))
def test_r8_shipped_palette_method_is_unchanged(method):
    make = {"smooth": viz.Palette.smooth, "bands": viz.Palette.bands,
            "bands_half": lambda colors: viz.Palette.bands(colors, 0.5), "glow": viz.Palette.glow}[method]
    digest = hashlib.sha256()
    for colors in SETS[:3]:
        palette = make(colors)
        for table in (palette.rgb, palette.lut565, palette.lut888):
            digest.update(np.ascontiguousarray(table).tobytes())
    assert digest.hexdigest() == PALETTE_DIGESTS[method]


# ---------------------------------------------------------------- frame time against the reference
TIME_LIMIT = 2.0  # times the reference's
REFERENCE_FLOOR_MS = 0.05  # several scenes take about 0.01 ms, where a ratio is noise
TIMED_CALLS = 40  # per round, each side; frame times step by one tick (20 a second)
WARM_CALLS = 10
ROUNDS = 4


def timed_round(ours, theirs, start):
    """Median ms of `frame()` for each scene over one round, the two taking turns call by call.

    Which of them goes first alternates, so neither gains from the cache the other leaves warm. The collector
    is off while timing, so a pause in one scene's turn is not charged to it.
    """
    mine, other = [], []
    gc.collect()
    gc.disable()
    try:
        for i in range(TIMED_CALLS):
            t = start + 0.05 * i
            order = ((ours, mine), (theirs, other)) if i % 2 == 0 else ((theirs, other), (ours, mine))
            for scene, into in order:
                began = time.perf_counter_ns()
                scene.frame(t)
                into.append((time.perf_counter_ns() - began) / 1e6)
    finally:
        gc.enable()
    return statistics.median(mine), statistics.median(other)


@pytest.mark.parametrize("name", NEW_SCENES)
def test_r25_frame_takes_at_most_twice_the_reference(name, ref, capsys):
    collection = collection_for(name, "GratefulDead")
    colors = band_colors("GratefulDead")
    ours = viz.make_scene(name, collection, DATE, colors)
    theirs = ref.scene(name, colors, viz.Geom(), collection)
    for i in range(WARM_CALLS):  # first frames build caches and tables lazily in some scenes
        ours.frame(0.05 * i)
        theirs.frame(0.05 * i)
    start = 0.05 * WARM_CALLS
    # A busy machine only ever makes a round slower, so the quietest of a few rounds is the fairest reading of
    # each scene; a scene that really is slower than the limit is slower in every round.
    best = None
    for _ in range(ROUNDS):
        mine_ms, ref_ms = timed_round(ours, theirs, start)
        start += 0.05 * TIMED_CALLS
        ratio = mine_ms / max(ref_ms, REFERENCE_FLOOR_MS)
        if best is None or ratio < best[0]:
            best = (ratio, mine_ms, ref_ms)
    ratio, mine_ms, ref_ms = best
    with capsys.disabled():
        print(f"\nframe time {name}: ours {mine_ms:.3f} ms, reference {ref_ms:.3f} ms, ratio {ratio:.2f}")
    assert ratio <= TIME_LIMIT, f"{name}: ours {mine_ms:.3f} ms against the reference's {ref_ms:.3f} ms"


# ---------------------------------------------------------------- scene lists and tables
# Every list below is written out: none is read from the module under test. The first three bands are as at 0ded49c.
UNCHANGED_LISTS = {
    "DeadAndCompany": ["swirl", "oil", "ripple", "sunburst"],
    "JoeRussosAlmostDead": ["ripple", "swirl", "plasma", "trails"],
    "DarkStarOrchestra": ["oil", "swirl", "kaleido", "sunburst"],
}
NEW_LISTS = {
    "GratefulDead": ["tiedye", "roses", "storm", "liquid", "swirl", "trails", "drip", "dvd"],
    "KingGizzardAndTheLizardWizard": ["nonagon", "scales", "fuzz", "storm", "fire", "tunnel", "infinity", "milk", "dvd"],
    "Phish": ["rings", "lino", "liquid", "aurora", "plasma", "stars", "drip", "dvd"],
    "BillyStrings": ["flash", "sunburst", "strings", "liquid", "trails", "scope", "dvd"],
    "WidespreadPanic": ["fuse", "liquid", "fire", "plasma", "drip", "sunburst", "aurora", "dvd"],
}
GENERAL_LIST = ["swirl", "sunburst", "plasma", "oil", "kaleido", "ripple", "tunnel", "trails",
                "liquid", "milk", "scope", "stars", "fire", "drip", "storm", "aurora", "dvd"]
DEEP_LIST = ["tunnel", "stars", "milk", "scope"]
DEEP_BY_BAND = {
    "GratefulDead": ["stars", "milk", "trails"],
    "KingGizzardAndTheLizardWizard": ["tunnel", "milk", "infinity"],
    "Phish": ["stars", "aurora", "milk"],
    "BillyStrings": ["strings", "scope", "stars"],
    "WidespreadPanic": ["fire", "milk", "stars"],
}
NOT_HOME_NAMES = ("scope", "infinity", "strings", "stars", "fire", "fuse", "storm", "aurora", "drip", "dvd")
CUE_ROWS = [
    (("dark star", "space", "star", "stars", "cosmic", "moon", "galaxy", "planet", "mars"), "stars"),
    (("lightning", "thunder", "storm", "rain", "hurricane", "tempest", "bolt"), "storm"),
    (("fire", "flame", "burn", "burning", "dragon", "hell", "inferno", "smoke"), "fire"),
    (("rose", "roses", "rosalie", "scarlet", "sugar magnolia", "magnolia", "bloom"), "roses"),
    (("sun", "sunshine", "sunrise", "daylight", "morning", "dawn"), "sunburst"),
    (("river", "water", "waves", "wave", "ocean", "sea", "lake", "flood", "tide"), "ripple"),
    (("wheel", "eyes", "mirror", "nonagon", "kaleidoscope", "prism"), "kaleido"),
    (("drums", "tunnel", "train", "truckin", "road", "highway", "run"), "tunnel"),
    (("wine", "oil", "honey", "slime", "ooze", "lava", "jelly"), "liquid"),
    (("north", "northern", "aurora", "sky", "steam", "wind"), "aurora"),
]
ALL_LISTS = {**UNCHANGED_LISTS, **NEW_LISTS, "SomeOtherBand": GENERAL_LIST}  # an unknown band draws GENERAL


@pytest.fixture
def global_overrides():
    """The theme's global overrides, put back after a test that sets them."""
    saved = theme.overrides()
    yield theme.set_overrides
    theme.set_overrides(saved)


@pytest.fixture
def fresh_records():
    records.clear_art()
    yield
    records.clear_art()


def own_seed(*parts):
    """The show seed written out again, so a home scene is worked out without the code under test."""
    return int(hashlib.md5("|".join(str(p) for p in parts).encode()).hexdigest()[:8], 16)


def test_r6_unchanged_bands_keep_their_lists_name_for_name():
    for band, expected in UNCHANGED_LISTS.items():
        assert scenes.BAND_SCENES[band] == expected
        assert scenes.band_scenes(band) == expected


def test_r6_five_bands_have_the_new_lists():
    for band, expected in NEW_LISTS.items():
        assert scenes.BAND_SCENES[band] == expected
        assert scenes.band_scenes(band) == expected
    assert set(scenes.BAND_SCENES) == set(UNCHANGED_LISTS) | set(NEW_LISTS)


def test_r6_general_is_the_longer_general_list():
    assert scenes.GENERAL == GENERAL_LIST
    assert scenes.band_scenes("SomeOtherBand") == GENERAL_LIST
    assert scenes.band_scenes("SomeOtherBand") is not scenes.GENERAL  # a copy: a caller may rotate it


def test_r6_deep_lists_and_not_home_are_the_designs(ref):
    assert scenes.DEEP == DEEP_LIST == list(ref.v2.DEEP)
    assert scenes.BAND_DEEP == DEEP_BY_BAND == {k: list(v) for k, v in ref.v2.BAND_DEEP.items()}
    assert tuple(scenes.NOT_HOME) == NOT_HOME_NAMES == tuple(ref.v2.NOT_HOME)


def test_r6_cue_table_is_the_designs(ref):
    assert [(tuple(words), scene) for words, scene in scenes.CUES] == CUE_ROWS
    assert [(tuple(words), scene) for words, scene in ref.v2.CUES] == CUE_ROWS


def test_r6_every_name_in_the_tables_is_a_scene():
    names = set(scenes.GENERAL) | set(scenes.DEEP) | set(scenes.NOT_HOME) | {scene for _, scene in scenes.CUES}
    for table in (scenes.BAND_SCENES, scenes.BAND_DEEP):
        for listed in table.values():
            names |= set(listed)
    assert names <= set(scenes.SCENES)


def test_r6_tables_are_plain_literals():
    tree = ast.parse(open(scenes.__file__, encoding="utf-8").read())
    wanted = {"GENERAL", "BAND_SCENES", "DEEP", "BAND_DEEP", "NOT_HOME", "CUES"}
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", None) in wanted:
            found[node.targets[0].id] = ast.literal_eval(node.value)  # raises for anything but a literal
    assert set(found) == wanted


# ---------------------------------------------------------------- the home scene
DATES = [(m, d, y) for y in range(1965, 2026) for m in range(1, 13) for d in (1, 15, 28)]
# Base values (0ded49c): the shipped rule is names[seed % len], rotated to it.
BASE_HOMES = {
    ("DeadAndCompany", (5, 8, 1977)): ["ripple", "sunburst", "swirl", "oil"],
    ("DeadAndCompany", (12, 31, 1995)): ["swirl", "oil", "ripple", "sunburst"],
    ("DeadAndCompany", (7, 4, 1989)): ["ripple", "sunburst", "swirl", "oil"],
    ("JoeRussosAlmostDead", (5, 8, 1977)): ["trails", "ripple", "swirl", "plasma"],
    ("JoeRussosAlmostDead", (6, 2, 2019)): ["swirl", "plasma", "trails", "ripple"],
    ("JoeRussosAlmostDead", (7, 4, 1989)): ["ripple", "swirl", "plasma", "trails"],
    ("DarkStarOrchestra", (5, 8, 1977)): ["kaleido", "sunburst", "oil", "swirl"],
    ("DarkStarOrchestra", (1, 1, 2016)): ["oil", "swirl", "kaleido", "sunburst"],
    ("DarkStarOrchestra", (6, 2, 2019)): ["swirl", "kaleido", "sunburst", "oil"],
}


def rotated(names, i):
    return names[i:] + names[:i]


@pytest.mark.parametrize("band", sorted(ALL_LISTS))
def test_r7_home_is_never_a_not_home_scene(band):
    homes = set()
    for date in DATES:
        names = viz.show_scenes(band, date)
        homes.add(names[0])
        if any(n not in NOT_HOME_NAMES for n in ALL_LISTS[band]):
            assert names[0] not in NOT_HOME_NAMES, f"{band} {date}: home {names[0]}"
    # Every scene that may be a home is one, somewhere in the range: the draw is not stuck on the first.
    assert homes == {n for n in ALL_LISTS[band] if n not in NOT_HOME_NAMES} or not homes - set(ALL_LISTS[band])
    assert homes >= {n for n in ALL_LISTS[band] if n not in NOT_HOME_NAMES}


@pytest.mark.parametrize("band", sorted(ALL_LISTS))
def test_r7_home_is_drawn_by_position_from_the_candidates(band):
    lst = ALL_LISTS[band]
    candidates = [i for i, n in enumerate(lst) if n not in NOT_HOME_NAMES] or list(range(len(lst)))
    for date in DATES:
        i = candidates[own_seed(band, *date, "scene") % len(candidates)]
        assert viz.show_scenes(band, date) == rotated(lst, i), f"{band} {date}"


@pytest.mark.parametrize("band", sorted(UNCHANGED_LISTS))
def test_r7_a_list_with_no_not_home_scene_gives_the_shipped_home_and_order(band):
    lst = UNCHANGED_LISTS[band]
    assert not set(lst) & set(NOT_HOME_NAMES)
    for date in DATES:
        assert viz.show_scenes(band, date) == rotated(lst, own_seed(band, *date, "scene") % len(lst))
    for (name, date), expected in BASE_HOMES.items():
        if name == band:
            assert viz.show_scenes(band, date) == expected


def test_r7_a_list_of_only_not_home_scenes_still_gives_a_home():
    lst = ["scope", "dvd", "fire", "stars"]
    over = {"Custom": {"scenes": lst}}
    homes = set()
    for date in DATES:
        names = viz.show_scenes("Custom", date, over)
        assert sorted(names) == sorted(lst) and names in [rotated(lst, i) for i in range(len(lst))]
        assert names == rotated(lst, own_seed("Custom", *date, "scene") % len(lst))
        homes.add(names[0])
    assert homes == set(lst)


def test_r7_a_name_listed_twice_is_counted_by_position():
    lst = ["swirl", "dvd", "swirl", "oil", "scope"]
    over = {"Custom": {"scenes": lst}}
    seen = set()
    for date in DATES:
        i = [0, 2, 3][own_seed("Custom", *date, "scene") % 3]
        assert viz.show_scenes("Custom", date, over) == rotated(lst, i)
        seen.add(i)
    assert seen == {0, 2, 3}


def test_r7_global_overrides_are_read_when_none_are_given(global_overrides):
    global_overrides({"Custom": {"scenes": ["dvd", "oil", "scope", "plasma"]}})
    for date in DATES[:200]:
        assert viz.show_scenes("Custom", date)[0] in ("oil", "plasma")


# ---------------------------------------------------------------- band accents and palettes
# Rows of BANDS as at 0ded49c, except the two the build changes. (name, accent, palette, years)
BAND_ROWS = {
    "GratefulDead": ("Grateful Dead", (255, 64, 84),
                     [(235, 35, 60), (255, 236, 214), (40, 90, 235), (14, 16, 70)], (1965, 1995)),
    "DeadAndCompany": ("Dead & Co", (70, 215, 120),
                       [(60, 200, 110), (255, 220, 120), (30, 70, 170), (8, 24, 30)], (2015, 2026)),
    "JoeRussosAlmostDead": ("JRAD", (60, 220, 200),
                            [(60, 220, 200), (250, 250, 240), (240, 80, 120), (10, 30, 50)], (2013, 2026)),
    "DarkStarOrchestra": ("DSO", (160, 130, 255),
                          [(150, 120, 255), (255, 170, 60), (30, 30, 120), (8, 8, 30)], (1997, 2026)),
    "KingGizzardAndTheLizardWizard": ("King Gizzard", (196, 255, 40),
                                      [(196, 255, 30), (255, 110, 0), (130, 20, 210), (14, 8, 40)], (2010, 2026)),
    "BillyStrings": ("Billy Strings", (242, 84, 48),
                     [(214, 44, 40), (236, 176, 44), (40, 130, 112), (22, 16, 20)], (2012, 2026)),
    "WidespreadPanic": ("Widespread Panic", (255, 104, 40),
                        [(255, 150, 30), (204, 62, 28), (250, 225, 180), (6, 44, 54)], (1986, 2026)),
    "Phish": ("Phish", (60, 160, 255),
              [(40, 150, 255), (255, 60, 60), (250, 250, 250), (8, 20, 60)], (1983, 2026)),
}
AMBER_RGB = (255, 190, 40)
MIN_HUE_GAP = 40.0


def oklch_hue(rgb):
    """Hue angle in degrees of an sRGB color (Ottosson's OKLab), written out here rather than taken from viz."""
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb)]
    r, g, b = lin
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    c = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return math.degrees(math.atan2(c, a)) % 360


def hue_gap(one, other):
    return abs((oklch_hue(one) - oklch_hue(other) + 180) % 360 - 180)


def test_r9_billy_strings_has_the_tattoo_flash_look():
    name, accent, palette, years = theme.BANDS["BillyStrings"]
    assert (name, accent, years) == (BAND_ROWS["BillyStrings"][0], (242, 84, 48), (2012, 2026))
    assert palette == [(214, 44, 40), (236, 176, 44), (40, 130, 112), (22, 16, 20)]
    assert theme.band("BillyStrings") == ("Billy Strings", (242, 84, 48), palette)


def test_r9_widespread_panic_has_the_red_orange_accent_and_teal_dark():
    name, accent, palette, years = theme.BANDS["WidespreadPanic"]
    assert (name, accent, years) == (BAND_ROWS["WidespreadPanic"][0], (255, 104, 40), (1986, 2026))
    assert palette == [(255, 150, 30), (204, 62, 28), (250, 225, 180), (6, 44, 54)]
    assert theme.band("WidespreadPanic") == ("Widespread Panic", (255, 104, 40), palette)


@pytest.mark.parametrize("band", sorted(BAND_ROWS))
def test_r9_every_band_accent_is_far_from_amber_in_hue(band):
    assert theme.BANDS[band][1] == BAND_ROWS[band][1]
    assert hue_gap(theme.BANDS[band][1], AMBER_RGB) >= MIN_HUE_GAP, band
    assert theme.AMBER == AMBER_RGB


def test_r9_the_hue_measure_sees_amber_and_the_old_panic_accent():
    # The measure itself: the shipped Panic accent sat 21 degrees from amber, the new one is farther than 40.
    assert hue_gap(AMBER_RGB, AMBER_RGB) == 0
    assert 15 < hue_gap((255, 150, 30), AMBER_RGB) < 30
    assert hue_gap((255, 104, 40), AMBER_RGB) >= 41
    assert hue_gap((242, 84, 48), AMBER_RGB) >= 47


@pytest.mark.parametrize("band", sorted(set(BAND_ROWS) - {"BillyStrings", "WidespreadPanic"}))
def test_r9_no_other_band_row_changes(band):
    assert theme.BANDS[band] == BAND_ROWS[band]
    assert theme.NEUTRAL == [(255, 190, 40), (244, 244, 236), (96, 96, 120), (18, 18, 26)]


def test_r9_the_table_holds_exactly_the_eight_bands():
    assert set(theme.BANDS) == set(BAND_ROWS)


# ---------------------------------------------------------------- show_colors and the era tables
DEAD_ERAS = [
    (1965, [(255, 120, 20), (235, 40, 150), (120, 215, 60), (40, 10, 70)]),
    (1972, [(235, 35, 60), (255, 236, 214), (40, 90, 235), (14, 16, 70)]),
    (1980, [(255, 70, 60), (255, 205, 40), (30, 190, 160), (60, 30, 140)]),
]
GIZZ_ERAS = [
    (2010, [(240, 190, 40), (40, 160, 150), (200, 70, 40), (40, 20, 30)]),
    (2016, [(255, 60, 20), (255, 215, 0), (150, 20, 60), (16, 6, 10)]),
    (2017, [(255, 225, 30), (60, 190, 90), (40, 130, 255), (20, 30, 60)]),
    (2019, [(255, 110, 20), (190, 255, 40), (96, 120, 30), (18, 12, 10)]),
    (2021, [(255, 90, 200), (255, 220, 60), (70, 220, 235), (50, 20, 90)]),
    (2022, [(196, 255, 30), (255, 110, 0), (130, 20, 210), (14, 8, 40)]),
    (2023, [(255, 80, 0), (255, 200, 40), (150, 30, 200), (24, 6, 30)]),
    (2024, [(60, 170, 255), (255, 215, 60), (235, 60, 40), (16, 30, 70)]),
]
ERA_TABLES = {"GratefulDead": DEAD_ERAS, "KingGizzardAndTheLizardWizard": GIZZ_ERAS}


def band_palette(band):
    return BAND_ROWS[band][2]


def test_r10_era_tables_are_the_designs(ref):
    assert theme.ERAS == ERA_TABLES
    assert {k: [(y, [tuple(c) for c in cols]) for y, cols in v] for k, v in ref.v2.ERAS.items()} == ERA_TABLES


@pytest.mark.parametrize("band", sorted(ERA_TABLES))
def test_r10_each_era_starts_in_its_first_year(band):
    for first, colors in ERA_TABLES[band]:
        assert theme.show_colors(band, (6, 1, first)) == colors
        assert theme.show_colors(band, (1, 1, first)) == colors
        assert theme.show_colors(band, (12, 31, first)) == colors


@pytest.mark.parametrize("band", sorted(ERA_TABLES))
def test_r10_the_year_before_an_era_gives_the_row_before(band):
    rows = ERA_TABLES[band]
    for (_, before), (first, _) in zip(rows, rows[1:]):
        assert theme.show_colors(band, (12, 31, first - 1)) == before


@pytest.mark.parametrize("band", sorted(ERA_TABLES))
def test_r10_a_year_before_the_first_era_gives_the_band_palette(band):
    first = ERA_TABLES[band][0][0]
    assert theme.show_colors(band, (12, 31, first - 1)) == band_palette(band)
    assert theme.show_colors(band, (1, 1, 1)) == band_palette(band)


@pytest.mark.parametrize("band", sorted(ERA_TABLES))
def test_r10_the_last_era_runs_on_after_its_first_year(band):
    last_year, colors = ERA_TABLES[band][-1]
    assert theme.show_colors(band, (6, 1, last_year + 40)) == colors
    assert theme.show_colors(band, (6, 1, 9999)) == colors


@pytest.mark.parametrize("band", sorted(BAND_ROWS))
@pytest.mark.parametrize("date", [(0, 0, 0), (5, 8, 0), (12, 0, 0)])
def test_r10_no_year_gives_the_band_palette(band, date):
    assert theme.show_colors(band, date) == band_palette(band)


@pytest.mark.parametrize("band", sorted(set(BAND_ROWS) - set(ERA_TABLES)))
def test_r10_a_band_without_eras_keeps_its_palette_in_every_year(band):
    for year in (1960, 1977, 1995, 2017, 2024):
        assert theme.show_colors(band, (6, 1, year)) == band_palette(band)


def test_r10_gives_four_tuples_even_from_an_owners_lists():
    colors = theme.show_colors("GratefulDead", (6, 1, 1977))
    assert isinstance(colors, list) and len(colors) == 4 and all(isinstance(c, tuple) for c in colors)
    over = {"GratefulDead": {"palette": [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]}}
    colors = theme.show_colors("GratefulDead", (6, 1, 1977), over)
    assert colors == [(1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)] and all(isinstance(c, tuple) for c in colors)


def test_r10_an_override_palette_wins_over_override_eras_and_the_table():
    mine = [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]
    other = [[9, 9, 9], [8, 8, 8], [7, 7, 7], [6, 6, 6]]
    over = {"GratefulDead": {"palette": mine, "eras": [[1970, other]]}}
    for year in (1960, 1965, 1971, 1985, 2000):
        assert theme.show_colors("GratefulDead", (6, 1, year), over) == [tuple(c) for c in mine]
    over = {"GratefulDead": {"palette": mine}}  # and over the built-in table alone
    assert theme.show_colors("GratefulDead", (6, 1, 1966), over) == [tuple(c) for c in mine]


def test_r10_override_eras_win_over_the_built_in_table():
    rows = [[1970, [[1, 1, 1], [2, 2, 2], [3, 3, 3], [4, 4, 4]]], [1990, [[5, 5, 5], [6, 6, 6], [7, 7, 7], [8, 8, 8]]]]
    over = {"GratefulDead": {"eras": rows}}
    assert theme.show_colors("GratefulDead", (6, 1, 1970), over) == [(1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 4, 4)]
    assert theme.show_colors("GratefulDead", (6, 1, 1989), over) == [(1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 4, 4)]
    assert theme.show_colors("GratefulDead", (6, 1, 1990), over) == [(5, 5, 5), (6, 6, 6), (7, 7, 7), (8, 8, 8)]
    assert theme.show_colors("GratefulDead", (6, 1, 2005), over) == [(5, 5, 5), (6, 6, 6), (7, 7, 7), (8, 8, 8)]
    # 1966 is a built-in era year (1965 row); the owner's table has no row for it, so the band palette shows.
    assert theme.show_colors("GratefulDead", (6, 1, 1966), over) == band_palette("GratefulDead")
    assert theme.show_colors("GratefulDead", (0, 0, 0), over) == band_palette("GratefulDead")
    # A band without a built-in table can have one from the owner.
    assert theme.show_colors("Phish", (6, 1, 1985), {"Phish": {"eras": rows}}) == [(1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 4, 4)]
    assert theme.show_colors("Phish", (6, 1, 1995), {"Phish": {"eras": rows}}) == [(5, 5, 5), (6, 6, 6), (7, 7, 7), (8, 8, 8)]


def test_r10_overrides_of_the_theme_are_read_when_none_are_given(global_overrides):
    rows = [[1970, [[1, 1, 1], [2, 2, 2], [3, 3, 3], [4, 4, 4]]]]
    global_overrides({"GratefulDead": {"eras": rows}})
    assert theme.show_colors("GratefulDead", (6, 1, 1980)) == [(1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 4, 4)]
    global_overrides({"GratefulDead": {"palette": [[1, 2, 3]] * 4, "eras": rows}})
    assert theme.show_colors("GratefulDead", (6, 1, 1980)) == [(1, 2, 3)] * 4
    global_overrides(None)
    assert theme.show_colors("GratefulDead", (6, 1, 1980)) == DEAD_ERAS[2][1]


def test_r10_accents_do_not_change_by_era(global_overrides):
    rows = [[1970, [[1, 1, 1], [2, 2, 2], [3, 3, 3], [4, 4, 4]]]]
    for band, table in ERA_TABLES.items():
        for first, _ in table:
            theme.show_colors(band, (6, 1, first))
            assert theme.band(band)[1] == BAND_ROWS[band][1]
    global_overrides({"GratefulDead": {"eras": rows}})
    theme.show_colors("GratefulDead", (6, 1, 1980))
    assert theme.band("GratefulDead")[1] == BAND_ROWS["GratefulDead"][1]
    assert theme.band("GratefulDead")[2] == band_palette("GratefulDead")  # the band's own palette is not an era's


def test_r10_matches_the_designs_era_palette_for_every_band_and_a_range_of_years(ref):
    for band in BAND_ROWS:
        for year in (0, 1, 1964, 1965, 1971, 1972, 1979, 1980, 1995, 2009, 2010, 2016, 2017, 2018, 2019, 2021, 2022,
                     2023, 2024, 2026):
            date = (6, 1, year)
            assert theme.show_colors(band, date) == [tuple(c) for c in ref.v2.era_palette(band, date)], (band, year)


# ---------------------------------------------------------------- record art and the step-0 scene agree
def show_view(collection, date, n=1, N=3):
    return screens.ShowView(collection, date, track="A Song", n=n, N=N)


ERA_SHOWS = (
    ("GratefulDead", (6, 1, 1967), DEAD_ERAS[0][1]),  # home tiedye; a 1966 home, roses, ignores its palette
    ("GratefulDead", (5, 8, 1977), DEAD_ERAS[1][1]),
    ("GratefulDead", (7, 4, 1989), DEAD_ERAS[2][1]),
    ("KingGizzardAndTheLizardWizard", (6, 1, 2017), GIZZ_ERAS[2][1]),
    ("KingGizzardAndTheLizardWizard", (6, 1, 2024), GIZZ_ERAS[7][1]),
    ("Phish", (12, 31, 1995), BAND_ROWS["Phish"][2]),
)


def frames_of(scene, times=(0.0, 1.0)):
    # frame() is the index image: the colors only show once the scene's palette turns it into RGB.
    return [np.array(viz.to_rgb(scene, scene.frame(t))) for t in times]


@pytest.mark.parametrize("collection, date, colors", ERA_SHOWS)
def test_r11_record_art_is_the_home_scene_in_the_shows_era_colors(collection, date, colors, fresh_records):
    home = viz.show_scenes(collection, date)[0]
    art = np.asarray(records.art(collection, date))
    assert np.array_equal(art, np.asarray(viz.texture(home, collection, date, colors)))
    if colors != band_palette(collection):
        assert not np.array_equal(art, np.asarray(viz.texture(home, collection, date, band_palette(collection))))


@pytest.mark.parametrize("collection, date, colors", ERA_SHOWS)
def test_r11_step_zero_scene_uses_the_same_four_colors_as_the_record(collection, date, colors):
    home = viz.show_scenes(collection, date)[0]
    got = frames_of(screens.scene_for(show_view(collection, date)))
    for mine, expected in zip(got, frames_of(viz.make_scene(home, collection, date, colors))):
        assert np.array_equal(mine, expected)
    if colors != band_palette(collection):
        other = frames_of(viz.make_scene(home, collection, date, band_palette(collection)))
        assert not all(np.array_equal(a, b) for a, b in zip(got, other))


@pytest.mark.parametrize("collection, date", [("GratefulDead", (6, 1, 1967)), ("KingGizzardAndTheLizardWizard", (6, 1, 2017))])
def test_r11_travels_tunnel_keeps_the_band_palette(collection, date):
    band_colors_ = band_palette(collection)
    era_colors = theme.show_colors(collection, date)
    assert era_colors != band_colors_  # else the case proves nothing
    got = frames_of(screens.scene_for(show_view(collection, date), name="tunnel"))
    assert all(np.array_equal(a, b) for a, b in zip(got, frames_of(viz.make_scene("tunnel", collection, date, band_colors_))))
    assert not all(np.array_equal(a, b) for a, b in zip(got, frames_of(viz.make_scene("tunnel", collection, date, era_colors))))


def test_r11_a_named_scene_after_step_zero_uses_the_era_colors():
    collection, date = "KingGizzardAndTheLizardWizard", (6, 1, 2017)
    view = show_view(collection, date, n=4)
    got = frames_of(screens.scene_for(view, step=2, name="milk"))
    expected = frames_of(viz.make_scene("milk", collection, date, GIZZ_ERAS[2][1], 4))
    assert all(np.array_equal(a, b) for a, b in zip(got, expected))


def test_r11_a_step_without_a_name_uses_the_era_colors_and_the_list():
    collection, date = "GratefulDead", (6, 1, 1967)
    names = viz.show_scenes(collection, date)
    got = frames_of(screens.scene_for(show_view(collection, date, n=2), step=3))
    expected = frames_of(viz.make_scene(names[3], collection, date, DEAD_ERAS[0][1], 2))
    assert all(np.array_equal(a, b) for a, b in zip(got, expected))


DATELESS_FIRST = {
    "GratefulDead": "tiedye", "KingGizzardAndTheLizardWizard": "nonagon", "Phish": "rings",
    "BillyStrings": "flash", "WidespreadPanic": "liquid",  # fuse comes first for Panic and is a NOT_HOME scene
    "DeadAndCompany": "swirl", "SomeOtherBand": "swirl",
}


@pytest.mark.parametrize("band", sorted(DATELESS_FIRST))
def test_r11_dateless_art_is_drawn_from_a_scene_that_can_be_home(band, fresh_records):
    colors = BAND_ROWS[band][2] if band in BAND_ROWS else theme.band(band)[2]
    expected = viz.texture(DATELESS_FIRST[band], band, (0, 0, 0), colors)
    assert np.array_equal(np.asarray(records.art(band)), np.asarray(expected))
    assert DATELESS_FIRST[band] not in NOT_HOME_NAMES


def test_r11_dateless_art_of_a_list_with_only_not_home_scenes_uses_its_first(global_overrides, fresh_records):
    global_overrides({"Custom": {"scenes": ["scope", "dvd", "fire"]}})
    colors = theme.band("Custom")[2]
    assert np.array_equal(np.asarray(records.art("Custom")), np.asarray(viz.texture("scope", "Custom", (0, 0, 0), colors)))


def test_r11_dateless_art_skips_leading_not_home_scenes_of_an_owners_list(global_overrides, fresh_records):
    global_overrides({"Custom": {"scenes": ["scope", "dvd", "oil", "plasma"]}})
    colors = theme.band("Custom")[2]
    assert np.array_equal(np.asarray(records.art("Custom")), np.asarray(viz.texture("oil", "Custom", (0, 0, 0), colors)))


# ---------------------------------------------------------------- the design's era and record sheets
SHEET_LIMIT = 2.0  # mean absolute difference, in levels of 255


def sheet_difference(mine, name):
    with Image.open(os.path.join(DESIGN, "frames", name)) as picture:
        expected = np.asarray(picture.convert("RGB"), np.int16)
    mine = np.asarray(mine.convert("RGB") if isinstance(mine, Image.Image) else mine, np.int16)
    assert mine.shape == expected.shape
    return float(np.abs(mine - expected).mean())


def test_r12_eras_sheet_is_reproduced(ref):
    # The recipe of render_viz2.eras(): each band's home scene at t = 0, once per era, in that era's colors; the
    # colors are asked of show_colors for a show in the era's first year, the home scene of the band's list.
    rows = []
    for band in ref.v2.ERAS:
        home = ref.v2.BAND_SCENES2[band][0]
        tiles = []
        for first, _ in ref.v2.ERAS[band]:
            scene = viz.make_scene(home, band, (6, 1, first), theme.show_colors(band, (6, 1, first)))
            tiles.append(ref.render.panel(scene, scene.frame(0.0)))
        tiles += [np.zeros((viz.H, viz.W, 3), np.uint8)] * (8 - len(tiles))
        rows.append(np.hstack(tiles))
    difference = sheet_difference(Image.fromarray(np.vstack(rows)), "eras.png")
    assert difference < SHEET_LIMIT, f"eras.png: mean difference {difference:.3f} of 255"


def test_r12_records_sheet_is_reproduced(ref, fresh_records):
    # The recipe of render_viz2.record_sheet(): six shows of each of the five bands, the show's home scene in its
    # era's colors, a record of each with the band's accent as its ring.
    sheet = Image.new("RGB", (6 * 104, 5 * 104), (0, 0, 0))
    for j, band in enumerate(ref.v2.BAND_SCENES2):
        for i, date in enumerate(ref.render.SHOWS[band]):
            home = viz.show_scenes(band, date)[0]
            texture = viz.texture(home, band, date, theme.show_colors(band, date))
            record = records.record(texture, 50, 0.5 * i, ring=theme.band(band)[1])
            sheet.paste(record, (i * 104 + 2, j * 104 + 2), record)
    difference = sheet_difference(viz.to_panel(sheet), "records.png")
    assert difference < SHEET_LIMIT, f"records.png: mean difference {difference:.3f} of 255"


def test_r12_the_sheet_check_notices_a_wrong_color(ref):
    # A made-up change of one era's lead color must show: the limit is not so wide that any picture passes.
    band, (first, colors) = "GratefulDead", ref.v2.ERAS["GratefulDead"][1]
    wrong = [(0, 255, 0)] + [tuple(c) for c in colors[1:]]
    tiles = []
    for year, cols in ref.v2.ERAS[band]:
        scene = viz.make_scene("tiedye", band, (6, 1, year), wrong if year == first else cols)
        tiles.append(ref.render.panel(scene, scene.frame(0.0)))
    mine = np.hstack(tiles).astype(np.int16)
    with Image.open(os.path.join(DESIGN, "frames", "eras.png")) as picture:
        expected = np.asarray(picture.convert("RGB"), np.int16)[:viz.H, :mine.shape[1]]
    assert float(np.abs(mine - expected).mean()) > SHEET_LIMIT


# ---------------------------------------------------------------- the next scene
NAMES = ["n0", "n1", "n2", "n3"]  # made-up list names, so that a pick from a table can never equal a list pick


def pick(step=1, n=2, N=5, title="", elapsed=0.0, collection="GratefulDead", cues=None, names=NAMES):
    return scenes.next_scene(names, step, n, N, title, elapsed, collection, cues)


@pytest.mark.parametrize("row", range(len(CUE_ROWS)), ids=[f"{r[1]}{i}" for i, r in enumerate(CUE_ROWS)])
def test_r13_each_cue_row_is_found_by_a_title_holding_its_word(row):
    words, scene = CUE_ROWS[row]
    for word in words:
        for title in (word, f"The {word.title()} Suite", f"Song of {word.upper()}!", f"Intro > {word} (Reprise)"):
            assert pick(title=title) == scene, f"{word!r} in {title!r}"


def test_r13_a_phrase_matches_through_punctuation_and_case():
    assert pick(title="Dark-Star") == "stars"
    assert pick(title="DARK   STAR>") == "stars"
    assert pick(title="Sugar Magnolia") == "roses"
    assert pick(title="Sugar, Magnolia") == "roses"


@pytest.mark.parametrize("row", range(len(CUE_ROWS)), ids=[f"{r[1]}{i}" for i, r in enumerate(CUE_ROWS)])
def test_r13_only_whole_words_match(row):
    for word in CUE_ROWS[row][0]:
        # A phrase glued at its front would leave its last word whole, so a phrase is glued at its end only.
        glued = (word + "zq", word + "9", word.replace(" ", "")) if " " in word else \
                (word + "zq", "zq" + word, "zq" + word + "zq", word + "9")
        for title in glued:
            assert pick(title=title) == "n1", f"{word!r} found inside {title!r}"
    assert pick(title="Rosebud") == "n1"
    assert pick(title="Starship") == "n1"


def test_r13_a_cue_word_inside_a_longer_phrase_needs_its_neighbours_whole():
    assert pick(title="Darkstar") == "n1"
    assert pick(title="Dark Starling") == "n1"
    assert pick(title="Sugarmagnolia") == "n1"


def test_r13_a_title_without_a_cue_takes_the_next_name():
    for title in ("", "Jam", "Untitled 7", "Track 3", None):
        assert pick(title=title) == "n1"


def test_r13_the_first_cue_row_wins_when_a_title_has_two():
    assert pick(title="Fire and Rain") == "storm"  # storm's row comes before fire's
    assert pick(title="Sunrise Rose") == "roses"


def test_r13_the_owners_cues_come_before_the_built_in_ones():
    mine = [[["rose"], "milk"]]
    assert pick(title="Rose Garden", cues=mine) == "milk"  # built-in: roses
    assert pick(title="Dark Star", cues=mine) == "stars"  # not in the owner's rows: the built-in one answers
    assert pick(title="Dark Star", cues=[[["dark star"], "liquid"]]) == "liquid"  # both match: the owner's
    first_wins = [[["jam"], "scope"], [["jam"], "milk"]]
    assert pick(title="A Jam", cues=first_wins) == "scope"
    assert pick(title="A Jam", cues=[[["no", "jam"], "milk"]]) == "milk"  # any word of a row


def test_r13_the_owners_words_are_matched_as_a_title_is_cleaned():
    assert pick(title="St. Stephen", cues=[[["st stephen"], "fire"]]) == "fire"
    assert pick(title="St. Stephen", cues=[[["St. Stephen"], "fire"]]) == "fire"  # a raw word behaves as a stored one
    assert pick(title="Stephen", cues=[[["st stephen"], "fire"]]) == "n1"
    assert pick(title="Anything", cues=[[[""], "fire"]]) == "n1"  # an empty word matches no title
    assert pick(title="", cues=[[[""], "fire"]]) == "n1"


def test_r13_no_owner_cues_is_the_same_as_none():
    assert pick(title="Dark Star", cues=[]) == pick(title="Dark Star", cues=None) == "stars"


def test_r13_step_zero_is_the_home_scene_before_every_other_rule():
    assert pick(step=0, n=5, N=5, title="Dark Star", elapsed=600.0) == "n0"
    assert pick(step=0, n=1, N=1, title="Rose", elapsed=0.0) == "n0"


def test_r13_the_last_track_comes_home_before_a_cue():
    assert pick(step=3, n=5, N=5, title="Dark Star", elapsed=0.0) == "n0"
    assert pick(step=3, n=5, N=5, title="Dark Star", elapsed=179.9) == "n0"
    assert pick(step=3, n=5, N=5, title="", elapsed=0.0, cues=[[["a"], "milk"]]) == "n0"


def test_r13_the_last_track_comes_home_only_in_its_first_three_minutes():
    assert pick(step=3, n=5, N=5, title="Dark Star", elapsed=180.0) == "n3"  # no cue after 180, not yet deep
    assert pick(step=3, n=5, N=5, title="", elapsed=539.9) == "n3"
    assert pick(step=3, n=5, N=5, elapsed=540.0, collection="GratefulDead") == "stars"  # deep


def test_r13_a_single_track_show_is_not_a_last_track():
    assert pick(step=2, n=1, N=1, title="") == "n2"
    assert pick(step=2, n=1, N=1, title="Dark Star") == "stars"
    assert pick(step=2, n=2, N=1, title="") == "n2"


def test_r13_a_cue_is_asked_only_in_the_first_three_minutes():
    assert pick(title="Dark Star", elapsed=179.99) == "stars"
    assert pick(title="Dark Star", elapsed=180.0) == "n1"
    assert pick(title="Dark Star", elapsed=539.99) == "n1"
    assert pick(title="Dark Star", elapsed=600.0) == "stars"  # the deep list's pick for Dead at 600 s is "stars" too...
    assert pick(title="Rose", elapsed=600.0, collection="BillyStrings") == "strings"  # ...so tell them apart here


# What each band's deep list gives at 540, 720, 900 and 1080 s: the list index is the 3-minute count, wrapping.
DEEP_PICKS = {
    "GratefulDead": ["stars", "milk", "trails", "stars"],
    "KingGizzardAndTheLizardWizard": ["tunnel", "milk", "infinity", "tunnel"],
    "Phish": ["stars", "aurora", "milk", "stars"],
    "BillyStrings": ["strings", "scope", "stars", "strings"],
    "WidespreadPanic": ["fire", "milk", "stars", "fire"],
    "DeadAndCompany": ["scope", "tunnel", "stars", "milk"],  # no deep list of their own: DEEP
    "SomeOtherBand": ["scope", "tunnel", "stars", "milk"],
}


@pytest.mark.parametrize("band", sorted(DEEP_PICKS))
def test_r13_the_deep_list_starts_at_540_seconds(band):
    for elapsed, expected in zip((540.0, 720.0, 900.0, 1080.0), DEEP_PICKS[band]):
        assert pick(collection=band, elapsed=elapsed) == expected, (band, elapsed)
    for elapsed, expected in zip((540.0, 720.0, 900.0, 1080.0), DEEP_PICKS[band]):
        assert pick(collection=band, elapsed=elapsed + 179.9) == expected  # the same 3-minute slot


@pytest.mark.parametrize("band", sorted(DEEP_PICKS))
def test_r13_not_deep_at_539_seconds(band):
    for elapsed in (539.0, 539.9, 539.999):
        assert pick(collection=band, elapsed=elapsed) == "n1"


def test_r13_deep_wraps_round_a_long_list_of_slots():
    # The slot is int(elapsed // 180): 3600 s is slot 20, Dead & Co's 4-name DEEP list at 20 % 4 = 0.
    assert pick(collection="DeadAndCompany", elapsed=3600.0) == "tunnel"
    assert pick(collection="GratefulDead", elapsed=3600.0) == "trails"  # slot 20, 20 % 3 = 2
    assert pick(collection="GratefulDead", elapsed=3780.0) == "stars"  # slot 21, 21 % 3 = 0


def test_r13_elapsed_zero_is_never_deep():
    for band in DEEP_PICKS:
        for step in range(1, 6):
            assert pick(step=step, collection=band, elapsed=0.0, n=2, N=9) == NAMES[step % 4]


def test_r13_deep_beats_the_next_name_and_a_late_cue_is_ignored():
    assert pick(step=2, collection="Phish", elapsed=600.0, title="Dark Star") == "stars"
    assert pick(step=2, collection="Phish", elapsed=760.0, title="Lightning") == "aurora"


def test_r13_the_next_name_wraps_the_list():
    for step in range(1, 12):
        assert pick(step=step, n=2, N=9) == NAMES[step % 4]
    assert pick(step=4, names=["a"]) == "a"


@pytest.mark.parametrize("n, N", [(0, 5), (-1, 5), (6, 5), (99, 5), (0, 0), (-3, -3), (1, 0), (0, 1)])
def test_r13_a_bad_track_index_raises_nothing_and_never_comes_home(n, N):
    assert pick(step=2, n=n, N=N, title="") == "n2"
    assert pick(step=2, n=n, N=N, title=None) == "n2"
    assert pick(step=2, n=n, N=N, title="", elapsed=0.0) != "n0"


def test_r13_an_empty_title_matches_no_cue_even_with_owner_cues():
    assert pick(title="", cues=[[["a"], "milk"]]) == "n1"


# ---------------------------------------------------------------- the repeat rule
def test_r14_it_gives_the_next_name_after_the_current_one():
    names = ["a", "b", "c", "d"]
    assert scenes.other_scene(names, "a", 7) == "b"
    assert scenes.other_scene(names, "b", 7) == "c"
    assert scenes.other_scene(names, "c", 0) == "d"


def test_r14_it_wraps_round_the_end_of_the_list():
    names = ["a", "b", "c"]
    assert scenes.other_scene(names, "c", 1) == "a"


def dead_show_with_home(home):
    """The first date in the range whose Dead home scene is `home`, found with the written-out seed."""
    lst = NEW_LISTS["GratefulDead"]
    candidates = [n for n in lst if n not in NOT_HOME_NAMES]
    for date in DATES:
        if candidates[own_seed("GratefulDead", *date, "scene") % len(candidates)] == home:
            return date
    raise AssertionError(f"no date in the range has the home {home}")


def test_r14_with_the_home_scene_as_current_it_gives_the_second_name():
    date = dead_show_with_home("trails")
    names = viz.show_scenes("GratefulDead", date)
    assert names[:3] == ["trails", "drip", "dvd"]
    assert scenes.other_scene(names, "trails", 1) == names[1] == "drip"
    assert scenes.other_scene(names, names[0], 99) == names[1]


def test_r14_a_name_listed_twice_is_stepped_over():
    assert scenes.other_scene(["a", "b", "a", "c"], "a", 1) == "b"
    assert scenes.other_scene(["x", "a", "a", "y"], "a", 1) == "y"
    assert scenes.other_scene(["a", "a", "b"], "a", 1) == "b"
    assert scenes.other_scene(["b", "a", "a"], "a", 1) == "b"  # across the wrap


def test_r14_a_current_name_not_on_the_list_takes_the_name_by_step():
    names = ["a", "b", "c"]
    assert scenes.other_scene(names, "zz", 0) == "a"
    assert scenes.other_scene(names, "zz", 1) == "b"
    assert scenes.other_scene(names, "zz", 5) == "c"
    assert scenes.other_scene(names, "", 2) == "c"


def test_r14_a_list_of_one_scene_has_no_other():
    assert scenes.other_scene(["a"], "a", 3) is None
    assert scenes.other_scene(["a", "a", "a"], "a", 3) is None


def test_r14_it_never_gives_the_current_name():
    lists = (["a"], ["a", "a"], ["a", "b"], ["a", "b", "a"], ["a", "a", "b", "b"], ["a", "b", "c", "d", "e"],
             NEW_LISTS["GratefulDead"], GENERAL_LIST)
    for names in lists:
        for current in names:
            for step in range(0, 9):
                other = scenes.other_scene(names, current, step)
                assert other != current
                assert other is None or other in names
                assert (other is None) == (set(names) == {current})


# ---------------------------------------------------------------- ui.json: eras and cues
BAND = "GratefulDead"
GOOD = "[[255,0,0],[0,255,0],[0,0,255],[10,10,10]]"
LINE = "ui.json: bands field {}.{} is not valid; dropped"


def parsed(text):
    """JSON as the file loader reads it: NaN, Infinity and 1e999 come out as floats, as in a real ui.json."""
    return json.loads(text)


def checked(entry, caplog):
    """validate_bands over one band's entry, and the log lines of the settings module."""
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger=settings.logger.name):
        result = settings.validate_bands({BAND: entry})
    return result, [r.getMessage() for r in caplog.records if r.name == settings.logger.name]


def era_rows(count, first=1000):
    return [[first + i, parsed(GOOD)] for i in range(count)]


def test_r24_good_eras_are_kept_in_year_order(caplog):
    shuffled = [[1990, parsed(GOOD)], [1975, [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]], [1982, parsed(GOOD)]]
    result, lines = checked({"eras": shuffled}, caplog)
    assert result == {BAND: {"eras": [[1975, [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]],
                                       [1982, parsed(GOOD)], [1990, parsed(GOOD)]]}}
    assert lines == []


def test_r24_the_stored_eras_are_new_lists_and_the_input_is_not_changed(caplog):
    entry = {"eras": [[1990, parsed(GOOD)], [1975, parsed(GOOD)]], "cues": [[["Dark  STAR"], "stars"]]}
    before = copy.deepcopy(entry)
    result, _ = checked(entry, caplog)
    assert entry == before
    assert result[BAND]["eras"] is not entry["eras"] and result[BAND]["cues"] is not entry["cues"]
    assert all(isinstance(c, list) for _, cols in result[BAND]["eras"] for c in cols)


@pytest.mark.parametrize("years", [(1, 9999), (1, 2), (9998, 9999), (1965, 1966)])
def test_r24_eras_accept_years_at_the_edges(years, caplog):
    rows = [[y, parsed(GOOD)] for y in years]
    result, lines = checked({"eras": rows}, caplog)
    assert result == {BAND: {"eras": [[y, parsed(GOOD)] for y in sorted(years)]}} and lines == []


def test_r24_eras_accept_one_row_and_thirty_two(caplog):
    for count in (1, 32):
        result, lines = checked({"eras": era_rows(count)}, caplog)
        assert result == {BAND: {"eras": era_rows(count)}} and lines == []


def test_r24_eras_accept_colors_at_their_edges(caplog):
    cols = [[0, 0, 0], [255, 255, 255], [0, 255, 0], [255, 0, 255]]
    result, lines = checked({"eras": [[2000, cols]]}, caplog)
    assert result == {BAND: {"eras": [[2000, cols]]}} and lines == []


BAD_ERAS = {
    "null": "null", "object": "{}", "string": '"x"', "number": "5", "true": "true", "inf": "1e999", "nan": "NaN",
    "empty list": "[]", "thirty-three rows": json.dumps(era_rows(33)),
    "row null": "[null]", "row object": "[{}]", "row string": '["ab"]', "row number": "[5]", "row empty": "[[]]",
    "row of one": "[[1990]]", "row of three": f"[[1990, {GOOD}, 1]]",
    "year null": f"[[null, {GOOD}]]", "year true": f"[[true, {GOOD}]]", "year float": f"[[1990.5, {GOOD}]]",
    "year whole float": f"[[1990.0, {GOOD}]]", "year string": f'[["1990", {GOOD}]]', "year inf": f"[[1e999, {GOOD}]]",
    "year nan": f"[[NaN, {GOOD}]]", "year list": f"[[[1990], {GOOD}]]", "year object": f"[[{{}}, {GOOD}]]",
    "year zero": f"[[0, {GOOD}]]", "year negative": f"[[-5, {GOOD}]]", "year 10000": f"[[10000, {GOOD}]]",
    "year twice": f"[[1990, {GOOD}], [1990, {GOOD}]]",
    "colors null": "[[1990, null]]", "colors empty": "[[1990, []]]", "colors object": "[[1990, {}]]",
    "colors string": '[[1990, "abcd"]]', "colors number": "[[1990, 4]]",
    "three colors": "[[1990, [[1,2,3],[4,5,6],[7,8,9]]]]", "five colors": "[[1990, [[1,2,3],[4,5,6],[7,8,9],[1,1,1],[2,2,2]]]]",
    "color of four": "[[1990, [[1,2,3,4],[4,5,6],[7,8,9],[1,1,1]]]]", "color of two": "[[1990, [[1,2],[4,5,6],[7,8,9],[1,1,1]]]]",
    "color 256": "[[1990, [[256,2,3],[4,5,6],[7,8,9],[1,1,1]]]]", "color -1": "[[1990, [[-1,2,3],[4,5,6],[7,8,9],[1,1,1]]]]",
    "color float": "[[1990, [[1.5,2,3],[4,5,6],[7,8,9],[1,1,1]]]]", "color inf": "[[1990, [[1e999,2,3],[4,5,6],[7,8,9],[1,1,1]]]]",
    "color nan": "[[1990, [[NaN,2,3],[4,5,6],[7,8,9],[1,1,1]]]]", "color true": "[[1990, [[true,2,3],[4,5,6],[7,8,9],[1,1,1]]]]",
    "color string": '[[1990, [["a","b","c"],[4,5,6],[7,8,9],[1,1,1]]]]', "color null": "[[1990, [null,[4,5,6],[7,8,9],[1,1,1]]]]",
    "color nested": "[[1990, [[[1],[2],[3]],[4,5,6],[7,8,9],[1,1,1]]]]", "color object": "[[1990, [{},[4,5,6],[7,8,9],[1,1,1]]]]",
    "one bad row of three": f"[[1990, {GOOD}], [1991, null], [1992, {GOOD}]]",
}


@pytest.mark.parametrize("case", sorted(BAD_ERAS))
def test_r24_a_bad_eras_value_is_dropped_whole_with_one_line(case, caplog):
    entry = {"name": "Keep", "accent": [1, 2, 3], "eras": parsed(BAD_ERAS[case])}
    result, lines = checked(entry, caplog)
    assert result == {BAND: {"name": "Keep", "accent": [1, 2, 3]}}
    assert lines == [LINE.format(BAND, "eras")]


def test_r24_good_cues_are_kept_with_their_words_cleaned(caplog):
    rows = [[["Dark  STAR!", "space"], "stars"], [["St. Stephen"], "fire"], [["Rosé", "99 Red Balloons"], "roses"]]
    result, lines = checked({"cues": rows}, caplog)
    assert result == {BAND: {"cues": [[["dark star", "space"], "stars"], [["st stephen"], "fire"],
                                      [["rosé", "99 red balloons"], "roses"]]}}
    assert lines == []


def test_r24_cues_accept_their_limits(caplog):
    for rows in ([[["a"], "stars"]], [[[f"w{i}"], "milk"] for i in range(64)],
                 [[[f"w{i}" for i in range(32)], "scope"]], [[["a"], name] for name in sorted(scenes.SCENES)][:28]):
        result, lines = checked({"cues": rows}, caplog)
        assert result == {BAND: {"cues": rows}} and lines == []


def test_r24_every_scene_name_is_a_good_cue_target(caplog):
    for name in scenes.SCENES:
        result, lines = checked({"cues": [[["a"], name]]}, caplog)
        assert result == {BAND: {"cues": [[["a"], name]]}} and lines == []


def test_r24_repeated_words_and_rows_are_allowed(caplog):
    rows = [[["a", "a"], "stars"], [["a", "a"], "stars"]]
    result, lines = checked({"cues": rows}, caplog)
    assert result == {BAND: {"cues": rows}} and lines == []


BAD_CUES = {
    "null": "null", "object": "{}", "string": '"x"', "number": "5", "true": "true", "inf": "1e999", "nan": "NaN",
    "empty list": "[]", "sixty-five rows": json.dumps([[["w"], "stars"]] * 65),
    "row null": "[null]", "row object": "[{}]", "row string": '["ab"]', "row number": "[5]", "row empty": "[[]]",
    "row of one": '[[["a"]]]', "row of three": '[[["a"], "stars", 1]]',
    "words null": '[[null, "stars"]]', "words string": '[["rose", "stars"]]', "words object": '[[{}, "stars"]]',
    "words number": '[[5, "stars"]]', "words empty": '[[[], "stars"]]',
    "thirty-three words": json.dumps([[[f"w{i}" for i in range(33)], "stars"]]),
    "word number": '[[[5], "stars"]]', "word float": '[[[1.5], "stars"]]', "word inf": '[[[1e999], "stars"]]',
    "word nan": '[[[NaN], "stars"]]', "word true": '[[[true], "stars"]]', "word null": '[[[null], "stars"]]',
    "word list": '[[[["a"]], "stars"]]', "word object": '[[[{}], "stars"]]',
    "word empty": '[[[""], "stars"]]', "word blank": '[[["  "], "stars"]]', "word punctuation": '[[["!!! ..."], "stars"]]',
    "one empty word among good": '[[["a", "", "b"], "stars"]]',
    "scene unknown": '[[["a"], "nope"]]', "scene upper case": '[[["a"], "Stars"]]', "scene number": '[[["a"], 5]]',
    "scene null": '[[["a"], null]]', "scene list": '[[["a"], ["stars"]]]', "scene object": '[[["a"], {}]]',
    "scene empty": '[[["a"], ""]]', "scene true": '[[["a"], true]]',
    "one bad row of three": '[[["a"], "stars"], [["b"], "nope"], [["c"], "milk"]]',
}


@pytest.mark.parametrize("case", sorted(BAD_CUES))
def test_r24_a_bad_cues_value_is_dropped_whole_with_one_line(case, caplog):
    entry = {"name": "Keep", "years": [1990, 2000], "cues": parsed(BAD_CUES[case])}
    result, lines = checked(entry, caplog)
    assert result == {BAND: {"name": "Keep", "years": [1990, 2000]}}
    assert lines == [LINE.format(BAND, "cues")]


def test_r24_a_bad_field_leaves_every_other_field_of_the_band(caplog):
    entry = {"name": "N", "accent": [1, 2, 3], "palette": parsed(GOOD), "scenes": ["milk", "oil"], "years": [1960, 1999],
             "eras": parsed("[[1990, null]]"), "cues": [[["a b"], "stars"]]}
    result, lines = checked(entry, caplog)
    assert result == {BAND: {"name": "N", "accent": [1, 2, 3], "palette": parsed(GOOD), "scenes": ["milk", "oil"],
                             "years": [1960, 1999], "cues": [[["a b"], "stars"]]}}
    assert lines == [LINE.format(BAND, "eras")]


def test_r24_two_bad_fields_give_one_line_each(caplog):
    result, lines = checked({"name": "N", "eras": "x", "cues": "y"}, caplog)
    assert result == {BAND: {"name": "N"}}
    assert sorted(lines) == sorted([LINE.format(BAND, "eras"), LINE.format(BAND, "cues")])


def test_r24_a_line_holds_no_value_from_the_file(caplog):
    secret = "/Users/someone/private-token-1e999"
    result, lines = checked({"name": "N", "eras": [[1990, secret]], "cues": [[[secret], "nope"]]}, caplog)
    assert result == {BAND: {"name": "N"}}
    assert not any(secret in line or "token" in line for line in lines)


def test_r24_a_band_entry_without_eras_or_cues_loads_as_before(caplog):
    entry = {"name": "N", "accent": [1, 2, 3], "palette": parsed(GOOD), "scenes": ["milk", "oil"], "years": [1960, 1999]}
    result, lines = checked(entry, caplog)
    assert result == {BAND: entry} and lines == []
    assert settings.BAND_FIELDS == ("name", "accent", "palette", "scenes", "years", "eras", "cues")


def test_r24_a_ui_json_file_with_odd_numbers_loads_its_good_fields(tmp_path, caplog):
    path = tmp_path / "ui.json"
    path.write_text('{"bands": {"GratefulDead": {"name": "Dead", "eras": [[1990, [[1,2,3],[4,5,6],[7,8,9],[1e999,1,1]]]],'
                    ' "cues": [[["Dark Star"], "stars"]]}, "Phish": {"eras": [[2000, NaN]], "accent": [9, 9, 9]}}}',
                    encoding="utf-8")
    with caplog.at_level(logging.DEBUG, logger=settings.logger.name):
        loaded = settings.load(str(path))
    assert loaded.bands == {"GratefulDead": {"name": "Dead", "cues": [[["dark star"], "stars"]]},
                            "Phish": {"accent": [9, 9, 9]}}
    assert sorted(r.getMessage() for r in caplog.records if r.name == settings.logger.name) == sorted(
        [LINE.format("GratefulDead", "eras"), LINE.format("Phish", "eras")])


def test_r24_a_ui_json_file_without_the_new_fields_loads_unchanged(tmp_path, caplog):
    path = tmp_path / "ui.json"
    path.write_text('{"visuals": false, "bands": {"Phish": {"name": "P", "years": [1983, 2000]}}}', encoding="utf-8")
    with caplog.at_level(logging.DEBUG, logger=settings.logger.name):
        loaded = settings.load(str(path))
    assert loaded.visuals is False and loaded.bands == {"Phish": {"name": "P", "years": [1983, 2000]}}
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


def test_r24_stored_eras_and_cues_are_what_the_theme_and_the_cue_rule_read(caplog):
    stored, _ = checked({"eras": [[1990, [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]]],
                         "cues": [[["St. Stephen"], "fire"]]}, caplog)
    assert theme.show_colors(BAND, (6, 1, 1995), stored) == [(1, 2, 3), (4, 5, 6), (7, 8, 9), (10, 11, 12)]
    assert scenes.cue_for("The St Stephen Jam", stored[BAND]["cues"]) == "fire"


# ---------------------------------------------------------------- imports
MODULES = ("scenes", "viz", "theme", "artpack")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".tif", ".tiff")

# One fresh interpreter per import order. The audit hook sees every open() from the first import on, which a
# patched Image.open could not (a pack is also read as bytes), and a pack of the owner's is in HOME to be found.
IMPORT_ORDER_PROBE = """
import importlib
import os
import sys

opened = []


def hook(event, args):
    if event == "open":
        try:
            opened.append(os.fsdecode(args[0]))
        except (TypeError, ValueError):
            pass


sys.addaudithook(hook)

from PIL import Image, ImageDraw, ImageFont


def forbidden(*args, **kwargs):
    raise AssertionError("drawn or read at import")


for owner, name in ((ImageFont, "truetype"), (ImageFont, "load"), (ImageFont, "load_default"),
                    (ImageDraw, "Draw"), (Image, "new"), (Image, "fromarray"), (Image, "open")):
    setattr(owner, name, forbidden)

for module in sys.argv[1].split(","):
    importlib.import_module("timemachine.ui." + module)
if len(sys.argv) > 3:  # the control: the hook must see an image opened here
    open(sys.argv[3], "rb").close()

suffixes = tuple(sys.argv[2].split(","))
home = os.environ["HOME"]
found = [p for p in opened if p.lower().endswith(suffixes) or os.path.basename(p) == "pack.json"
         or os.sep + os.path.join("ui", "art") + os.sep in p or p.startswith(os.path.join(home, ".gizzstream"))]
assert not found, "opened an image or pack file: %s" % found
missing = [m for m in sys.argv[1].split(",") if "timemachine.ui." + m not in sys.modules]
assert not missing, "not imported: %s" % missing
print("ok")
"""


def run_import_order(order, tmp_path, *extra):
    home = tmp_path / "home"
    pack = home / ".gizzstream" / "art" / "GratefulDead"
    pack.mkdir(parents=True, exist_ok=True)
    (pack / "pack.json").write_text('{"pack": 1, "stencils": [{"file": "a.png"}]}', encoding="utf-8")
    (pack / "a.png").write_bytes(b"not an image")
    env = {"PYTHONPATH": REPO, "PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-c", IMPORT_ORDER_PROBE, ",".join(order), ",".join(IMAGE_SUFFIXES), *extra],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)


def test_r26_the_four_modules_import_in_any_order_and_open_no_image_or_pack(tmp_path):
    orders = list(itertools.permutations(MODULES))
    assert len(orders) == 24
    folders = []
    for i in range(len(orders)):  # each interpreter has its own HOME, so the runs share nothing
        folder = tmp_path / f"run{i}"
        folder.mkdir()
        folders.append(folder)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda args: run_import_order(*args), zip(orders, folders)))
    failures = [(",".join(o), r.stderr[-300:]) for o, r in zip(orders, results) if r.returncode or r.stdout.strip() != "ok"]
    assert failures == []


def test_r26_the_open_watch_sees_an_image_that_is_opened(tmp_path):
    picture = tmp_path / "picture.png"
    picture.write_bytes(b"x")
    result = run_import_order(MODULES, tmp_path, str(picture))
    assert result.returncode != 0 and "opened an image or pack file" in result.stderr


def test_r26_the_open_watch_sees_a_pack_that_is_opened(tmp_path):
    pack = tmp_path / "pack.json"
    pack.write_text("{}", encoding="utf-8")
    result = run_import_order(MODULES, tmp_path, str(pack))
    assert result.returncode != 0 and "opened an image or pack file" in result.stderr


THREAD_NETWORK_PLAYER = {
    # threads
    "threading", "_thread", "queue", "concurrent", "multiprocessing", "asyncio", "sched",
    # network
    "socket", "ssl", "select", "selectors", "http", "urllib", "urllib3", "requests", "httpx", "websocket",
    "websockets", "aiohttp", "ftplib", "smtplib", "xmlrpc", "socketserver", "paramiko",
    # players and hardware
    "mpv", "vlc", "pygame", "pyaudio", "sounddevice", "subprocess", "board", "digitalio", "gpiozero", "spidev", "RPi",
    # this package's modules that start threads, talk to a speaker or the archive, or drive the display
    "timemachine.sonos", "timemachine.livemusic", "timemachine.Archivary", "timemachine.GD", "timemachine.controls",
    "timemachine.main", "timemachine.utils", "timemachine.updater", "timemachine.bluetoothctl", "timemachine.config",
    "timemachine.ui.prebuild", "timemachine.ui.app", "timemachine.ui.adapters", "timemachine.ui.render",
    "timemachine.ui.display", "timemachine.ui.input",
}


def imported_modules(source):
    """Every module a source file imports, at any level, as dotted names with the package's own relative ones
    written in full (`from . import prebuild` is timemachine.ui.prebuild)."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = ("timemachine.ui" if node.level == 1 else "timemachine" if node.level == 2 else "") + \
                   (("." if node.level else "") + node.module if node.module else "")
            base = base.replace("timemachine.ui..", "timemachine.ui.").strip(".")
            names.add(base)
            names.update(f"{base}.{alias.name}" for alias in node.names)
    return names


def forbidden_imports(source):
    return sorted(n for n in imported_modules(source)
                  if n in THREAD_NETWORK_PLAYER or n.split(".")[0] in THREAD_NETWORK_PLAYER
                  or any(n.startswith(f + ".") for f in THREAD_NETWORK_PLAYER))


def test_r26_states_imports_no_thread_network_or_player_module():
    source = open(os.path.join(REPO, "timemachine", "ui", "states.py"), encoding="utf-8").read()
    names = imported_modules(source)
    assert {"datetime", "logging", "random", "timemachine.ui.scenes", "timemachine.ui.viz"} <= names  # the reader works
    assert forbidden_imports(source) == []


@pytest.mark.parametrize("line", [
    "import threading", "import queue", "from concurrent import futures", "import socket", "import requests",
    "from urllib import request", "import urllib.request", "import mpv", "import subprocess",
    "from timemachine import sonos", "from timemachine.sonos import Sonos", "from . import prebuild",
    "from .prebuild import SceneWarm", "from timemachine.ui import prebuild", "from ..sonos import x",
    "def late():\n    import threading", "from threading import Thread",
])
def test_r26_the_import_check_refuses_a_planted_import(line):
    assert forbidden_imports(line + "\n") != [], line


@pytest.mark.parametrize("line", ["import datetime", "from . import scenes, viz", "from .anim import Ambient",
                                  "from timemachine.ui import theme", "from dataclasses import dataclass"])
def test_r26_the_import_check_allows_what_states_uses(line):
    assert forbidden_imports(line + "\n") == []


# ---------------------------------------------------------------- later sections (added by the next tasks)
# ---------------------------------------------------------------- art packs, wallpapers, the dvd icon, packaging
# Every pack here is written under pytest's temporary folder: the owner's folder is a temporary one, or the
# `.gizzstream/art` of the temporary HOME. The built-in folder is only read, and the tests prove it stays as it was.
import fnmatch
import io
import stat
import struct
import tracemalloc
import zlib

PK_LOGGER = artpack.logger.name
PK_GREEN = (0, 255, 0)  # a color no built-in drawing, ground or dot uses
PK_BUILTIN_BANDS = ("BillyStrings", "GratefulDead", "KingGizzardAndTheLizardWizard", "Phish", "WidespreadPanic")
PK_SIG = b"\x89PNG\r\n\x1a\n"


def pk_png(w=8, h=8, color=(200, 30, 30, 255), pad_to=0, kind="PNG"):
    """A solid picture as bytes; `pad_to` appends zeros after the last chunk (a PNG reader stops at IEND)."""
    out = io.BytesIO()
    Image.new("RGBA" if kind == "PNG" else "RGB", (w, h), color if kind == "PNG" else color[:3]).save(out, kind)
    return out.getvalue().ljust(pad_to, b"\0")


def pk_noise_png(side=64):
    """A picture that does not compress, so cutting it short loses real pixel data."""
    noise = np.random.RandomState(7).randint(0, 256, (side, side, 4)).astype(np.uint8)
    out = io.BytesIO()
    Image.fromarray(noise, "RGBA").save(out, "PNG")
    return out.getvalue()


def pk_chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def pk_ihdr(w, h):
    return pk_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))


def pk_two_headers(first, second):
    """A PNG that says `first` (w, h) in its first header and `second` in a later one. Pillow takes the later
    size. The pixels fit `second` when it is one or two rows high, else they are one stray byte."""
    rows = second[1] if second[1] <= 2 else 0
    raw = (b"\0" + bytes(4 * second[0])) * rows if rows else b"\0"
    return PK_SIG + pk_ihdr(*first) + pk_ihdr(*second) + pk_chunk(b"IDAT", zlib.compress(raw)) + pk_chunk(b"IEND", b"")


def pk_put(root, collection, pack=None, files=None, raw=None):
    """<root>/<collection>/pack.json (the JSON of `pack`, or the bytes `raw`) and the named files."""
    folder = root / collection
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in (files or {}).items():
        (folder / name).write_bytes(data)
    if raw is not None:
        (folder / "pack.json").write_bytes(raw)
    elif pack is not None:
        (folder / "pack.json").write_text(json.dumps(pack))
    return folder


def pk_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == PK_LOGGER]


def pk_files(items):
    """The file names of a list of stencils or sprites."""
    return [i["file"] for i in items]


def pk_snapshot(*roots):
    """Every entry under the roots (links not followed): mode, size, mtime, and the bytes or the link's target."""
    seen = {}
    for root in roots:
        for here, dirs, names in os.walk(root):
            for name in dirs + names:
                path = os.path.join(here, name)
                info = os.lstat(path)
                entry = (info.st_mode, info.st_size, info.st_mtime_ns)
                if stat.S_ISLNK(info.st_mode):
                    entry += (os.readlink(path),)
                elif stat.S_ISREG(info.st_mode):
                    with open(path, "rb") as f:
                        entry += (f.read(),)
                seen[path] = entry
    return seen


@contextlib.contextmanager
def pk_unchanged(*roots):
    before = pk_snapshot(*roots)
    assert before, "the roots hold nothing, so the check proves nothing"
    yield
    assert pk_snapshot(*roots) == before


@contextlib.contextmanager
def pk_no_files():
    """Any attempt to open a file, a picture or a folder listing fails for the length of the block."""
    import builtins

    def refuse(*args, **kwargs):
        raise AssertionError("a file was opened")

    saved = (builtins.open, os.open, os.scandir, os.listdir, Image.open)
    builtins.open, os.open, os.scandir, os.listdir, Image.open = (refuse,) * 5
    try:
        yield
    finally:
        builtins.open, os.open, os.scandir, os.listdir, Image.open = saved


@pytest.fixture
def pk_art(empty_home):
    """The owner's art folder of the temporary HOME, where the scenes look (home is read at each call)."""
    root = empty_home / ".gizzstream" / "art"
    root.mkdir(parents=True)
    return root


def pk_make(name, collection="GratefulDead", seed_collection=None):
    """A scene of the show's band. The seed is the one of `seed_collection`, so two bands can draw the same plan."""
    colors = band_colors("GratefulDead")
    sd = viz.seed(seed_collection or collection, *DATE, name, 0)
    return scenes.SCENES[name](sd, colors, None, collection)


def pk_scenes_made(collection="GratefulDead"):
    """Each scene that reads art is still made, and draws a frame of the right shape."""
    made = {}
    for name in ("roses", "flash", "dvd"):
        scene = pk_make(name, collection)
        frame = scene.frame(1.0)
        assert frame.shape == (scene.g.h, scene.g.w) and frame.dtype == np.uint8
        made[name] = scene
    return made


def pk_sheet_colors(scene):
    """The colors a wallpaper sheet is drawn in."""
    return {tuple(int(round(v)) for v in scene.pal.rgb[i]) for i in np.unique(scene.big)}


# ---- owner first, replace, missing folders
def test_r19_the_owners_items_come_before_the_built_in_ones(tmp_path):
    owner = tmp_path / "owner"
    pk_put(owner, "GratefulDead", {"pack": 1, "title": "Mine", "stencils": [{"file": "s.png"}],
                                   "sprites": [{"file": "a.png"}]},
           {"s.png": pk_png(), "a.png": pk_png()})
    pack = artpack.pack_for("GratefulDead", roots=(str(owner), artpack.BUILTIN_ROOT))
    assert pk_files(pack.sprites) == ["a.png", "rose.png", "turtle.png", "bolt.png"]
    assert pk_files(pack.stencils) == ["s.png", "rose-stencil.png", "bolt-stencil.png", "turtle-stencil.png"]
    assert pack.title == "Mine"
    assert [s["n"] for s in pack.sprites] == [1, 1, 2, 3]  # each entry keeps its number within its own folder


def test_r19_the_built_in_pack_alone_is_used_when_the_owner_has_none(tmp_path):
    pack = artpack.pack_for("GratefulDead", roots=(str(tmp_path / "none"), artpack.BUILTIN_ROOT))
    assert pk_files(pack.sprites) == ["rose.png", "turtle.png", "bolt.png"]
    assert pack.title == "Built-in art (original drawings)"


def test_r19_the_default_roots_are_the_owners_art_folder_of_the_current_home_then_the_built_in_folder(
        tmp_path, monkeypatch):
    one, two = tmp_path / "one", tmp_path / "two"
    pk_put(one / ".gizzstream" / "art", "Phish", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    pk_put(two / ".gizzstream" / "art", "Phish", {"pack": 1, "sprites": [{"file": "b.png"}]}, {"b.png": pk_png()})
    monkeypatch.setenv("HOME", str(one))
    assert pk_files(artpack.pack_for("Phish").sprites) == ["a.png", "donut.png", "donut.png"]
    monkeypatch.setenv("HOME", str(two))  # home is looked up at each call, and the pack is kept by its roots
    assert pk_files(artpack.pack_for("Phish").sprites) == ["b.png", "donut.png", "donut.png"]


def test_r19_replace_leaves_the_built_in_folder_unread(tmp_path, monkeypatch):
    owner = tmp_path / "owner"
    pk_put(owner, "GratefulDead", {"pack": 1, "replace": True, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    opened = []
    real = artpack._read
    monkeypatch.setattr(artpack, "_read", lambda path, limit: opened.append(path) or real(path, limit))
    pack = artpack.pack_for("GratefulDead", roots=(str(owner), artpack.BUILTIN_ROOT))
    assert pk_files(pack.sprites) == ["a.png"] and pack.stencils == []
    assert opened and not any(p.startswith(artpack.BUILTIN_ROOT) for p in opened)


@pytest.mark.parametrize("value", ["true", 1, "yes", [True], None, False])
def test_r19_only_the_value_true_replaces(tmp_path, value):
    owner = tmp_path / "owner"
    pk_put(owner, "Phish", {"pack": 1, "replace": value, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    pack = artpack.pack_for("Phish", roots=(str(owner), artpack.BUILTIN_ROOT))
    assert pk_files(pack.sprites) == ["a.png", "donut.png", "donut.png"]


def test_r19_replace_counts_only_in_a_readable_pack(tmp_path, caplog):
    owner = tmp_path / "owner"
    pk_put(owner, "Phish", {"pack": 2, "replace": True, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    pack = artpack.pack_for("Phish", roots=(str(owner), artpack.BUILTIN_ROOT))
    assert pk_files(pack.sprites) == ["donut.png", "donut.png"]  # a file that is not a pack rules nothing
    assert len(pk_lines(caplog)) == 1


def test_r19_replace_with_nothing_usable_gives_no_pack_and_does_not_bring_the_built_in_ones_back(tmp_path, caplog):
    owner = tmp_path / "owner"
    pk_put(owner, "GratefulDead", {"pack": 1, "replace": True, "sprites": [{"file": "broken.png"}]},
           {"broken.png": b"nothing"})
    assert artpack.pack_for("GratefulDead", roots=(str(owner), artpack.BUILTIN_ROOT)) is None
    assert len(pk_lines(caplog)) == 1


def test_r19_a_missing_folder_gives_no_pack_and_no_line(tmp_path, caplog):
    (tmp_path / "plain-file").write_bytes(b"x")
    roots = (str(tmp_path / "missing"), str(tmp_path / "plain-file"))
    assert artpack.pack_for("Nobody", roots=roots) is None
    assert artpack.icon_mask("Nobody", 46, 30, roots=roots) is None
    assert artpack.pack_for("Phish", roots=roots) is None  # the folder of the root is missing, not the band's
    assert pk_lines(caplog) == []


@pytest.mark.parametrize("collection", ["a/b", "..", ".hidden", "", "a\\b", "x\x01y", "/abs", None, 5])
def test_r19_a_collection_that_is_not_a_plain_folder_name_has_no_pack_no_line_and_opens_nothing(
        collection, pk_art, caplog):
    if isinstance(collection, str) and collection.startswith("."):
        pk_put(pk_art, collection, {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    with pk_no_files():
        assert artpack.pack_for(collection) is None
        assert artpack.icon_mask(collection, 46, 30) is None
        assert artpack.wallpaper_motifs(collection, collection) == []
    assert pk_lines(caplog) == []
    if isinstance(collection, str):
        pk_scenes_made(collection)  # a scene is still made, with no art
    assert pk_lines(caplog) == []


# ---- the limits
def pk_one_sprite_pack(tmp_path, data, **entry):
    """A one-sprite owner pack in a new folder; the pack of band `Test` read from it alone."""
    owner = tmp_path / "owner"
    pk_put(owner, "Test", {"pack": 1, "sprites": [dict({"file": "a.png"}, **entry)]}, {"a.png": data})
    return artpack.pack_for("Test", roots=(str(owner),))


def pk_pack_file(count, key="sprites"):
    return {"pack": 1, key: [{"file": f"f{i}.png"} for i in range(count)]}


def test_r19_at_most_8_sprites_and_the_owners_fill_the_places_first(tmp_path):
    owner = tmp_path / "owner"
    pk_put(owner, "BillyStrings", pk_pack_file(5), {f"f{i}.png": pk_png() for i in range(5)})
    pack = artpack.pack_for("BillyStrings", roots=(str(owner), artpack.BUILTIN_ROOT))
    assert pk_files(pack.sprites) == [f"f{i}.png" for i in range(5)] + ["goat.png", "rose.png", "dagger.png"]


def test_r19_at_most_8_stencils_and_a_full_owner_list_leaves_no_place_for_the_built_in_ones(tmp_path):
    owner = tmp_path / "owner"
    pk_put(owner, "GratefulDead", pk_pack_file(12, "stencils"), {f"f{i}.png": pk_png() for i in range(12)})
    pack = artpack.pack_for("GratefulDead", roots=(str(owner), artpack.BUILTIN_ROOT))
    assert pk_files(pack.stencils) == [f"f{i}.png" for i in range(8)]
    assert pk_files(pack.sprites) == ["rose.png", "turtle.png", "bolt.png"]


def test_r19_only_the_first_8_entries_of_a_list_are_read_and_the_rest_cost_no_line(tmp_path, caplog):
    owner = tmp_path / "owner"
    pack_file = pk_pack_file(8)
    pack_file["sprites"][2] = {"file": "bad.png"}  # one of the first eight is broken: seven remain, no ninth comes in
    pack_file["sprites"] += [{"file": "f9.png"}, {"file": "../x.png"}, 7, None]
    pk_put(owner, "Test", pack_file, {f"f{i}.png": pk_png() for i in range(8)} | {"f9.png": pk_png(),
                                                                                     "bad.png": b"x"})
    pack = artpack.pack_for("Test", roots=(str(owner),))
    assert pk_files(pack.sprites) == ["f0.png", "f1.png", "f3.png", "f4.png", "f5.png", "f6.png", "f7.png"]
    assert len(pk_lines(caplog)) == 1


@pytest.mark.parametrize("size, kept", [(64 * 1024, True), (64 * 1024 + 1, False)])
def test_r19_a_pack_json_of_64_kb_is_read_and_one_byte_more_is_not(tmp_path, caplog, size, kept):
    owner = tmp_path / "owner"
    text = json.dumps({"pack": 1, "sprites": [{"file": "a.png"}]}).encode()
    pk_put(owner, "Test", files={"a.png": pk_png()}, raw=text.ljust(size))  # spaces are white space in JSON
    pack = artpack.pack_for("Test", roots=(str(owner),))
    if kept:
        assert pk_files(pack.sprites) == ["a.png"] and pk_lines(caplog) == []
    else:
        assert pack is None and [line.rpartition(": ")[2] for line in pk_lines(caplog)] == ["too big"]


@pytest.mark.parametrize("size, kept", [(300 * 1024, True), (300 * 1024 + 1, False)])
def test_r19_an_image_of_300_kb_is_read_and_one_byte_more_is_not(tmp_path, caplog, size, kept):
    pack = pk_one_sprite_pack(tmp_path, pk_png(pad_to=size))
    if kept:
        assert pk_files(pack.sprites) == ["a.png"] and pk_lines(caplog) == []
    else:
        assert pack is None and [line.rpartition(": ")[2] for line in pk_lines(caplog)] == ["too big"]


@pytest.mark.parametrize("w, h, kept", [(1024, 2, True), (2, 1024, True), (1025, 2, False), (2, 1025, False)])
def test_r19_an_image_1024_px_a_side_is_read_and_1025_is_not(tmp_path, caplog, w, h, kept):
    pack = pk_one_sprite_pack(tmp_path, pk_png(w, h))
    if kept:
        assert len(pack.sprites) == 1 and pk_lines(caplog) == []
    else:
        assert pack is None and [line.rpartition(": ")[2] for line in pk_lines(caplog)] == ["too large"]


@pytest.mark.parametrize("second, kept", [((1024, 1), True), ((1025, 1), False)])
def test_r19_the_size_of_the_last_header_counts_as_well_as_the_first(tmp_path, caplog, second, kept):
    """A file whose first header is small and whose later one is 1024 or 1025 wide."""
    pack = pk_one_sprite_pack(tmp_path, pk_two_headers((8, 8), second))
    if kept:
        assert len(pack.sprites) == 1 and pk_lines(caplog) == []
    else:
        assert pack is None and [line.rpartition(": ")[2] for line in pk_lines(caplog)] == ["too large"]


def test_r19_a_picture_that_claims_9000_by_9000_after_a_small_header_is_refused_before_any_pixel_is_made(
        tmp_path, caplog, monkeypatch):
    owner = tmp_path / "owner"
    data = pk_two_headers((8, 8), (9000, 9000))
    assert len(data) < 1024
    pk_put(owner, "Test", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": data})
    pk_put(owner, "Warm", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    artpack.pack_for("Warm", roots=(str(owner),))  # one-off set-up costs are paid before the measure

    def no_pixels(self, *args, **kwargs):
        raise AssertionError("pixels were decoded")

    monkeypatch.setattr(Image.Image, "convert", no_pixels)
    monkeypatch.setattr(Image.Image, "load", no_pixels)
    tracemalloc.start()
    try:
        assert artpack.pack_for("Test", roots=(str(owner),)) is None
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 4 * 1024 * 1024  # the picture it claims would be 324 MB
    assert [line.rpartition(": ")[2] for line in pk_lines(caplog)] == ["too large"]  # one line, and not a decode error


def test_r19_a_strip_1024_wide_and_1_high_is_shrunk_and_kept_with_a_small_peak_of_memory(tmp_path):
    owner = tmp_path / "owner"
    pk_put(owner, "Test", {"pack": 1, "sprites": [{"file": "a.png", "height": 48}]}, {"a.png": pk_png(1024, 1)})
    pk_put(owner, "Warm", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    artpack.pack_for("Warm", roots=(str(owner),))
    tracemalloc.start()
    try:
        pack = artpack.pack_for("Test", roots=(str(owner),))
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert (pack.sprites[0]["w"], pack.sprites[0]["h"]) == (122, 3)  # 120 wide and 1 high, with the outline
    assert peak < 4 * 1024 * 1024  # about 66 KB: the strip is sized before it is resized


# A picture of w by h, the entry's height (0 = not given), and the size drawn with its 1 px outline all round.
SPRITE_SIZES = [
    (1024, 64, 0, (122, 10)), (800, 100, 0, (122, 17)), (400, 60, 0, (122, 20)), (130, 40, 0, (106, 34)),
    (100, 20, 48, (102, 22)), (1024, 1, 48, (122, 3)),
    (60, 24, 48, (122, 50)), (120, 48, 48, (122, 50)), (200, 100, 0, (66, 34)), (48, 48, 0, (50, 50)),
    (30, 20, 0, (62, 42)),
]


@pytest.mark.parametrize("w, h, height, drawn", SPRITE_SIZES)
def test_r19_a_sprite_is_scaled_to_fit_never_dropped_and_never_wider_than_120_px(tmp_path, w, h, height, drawn):
    pack = pk_one_sprite_pack(tmp_path, pk_png(w, h), **({"height": height} if height else {}))
    sprite = pack.sprites[0]
    assert (sprite["w"], sprite["h"]) == drawn
    assert sprite["images"][0].size == drawn
    assert sprite["w"] <= 122  # 120 and the outline: a wallpaper tile is 124 wide


# What the five built-in packs draw: (file, drawn w, drawn h, frames, takes part in wallpapers).
BUILTIN_SPRITES = {
    "BillyStrings": [("goat.png", 46, 46, 1, True), ("rose.png", 38, 38, 1, True), ("dagger.png", 42, 42, 1, True),
                     ("star.png", 32, 32, 1, True), ("banjo.png", 46, 46, 1, True)],
    "GratefulDead": [("rose.png", 42, 42, 1, True), ("turtle.png", 36, 36, 2, True), ("bolt.png", 42, 42, 1, True)],
    "KingGizzardAndTheLizardWizard": [("gator.png", 71, 32, 4, True), ("gator.png", 52, 24, 4, False),
                                      ("bolt.png", 38, 38, 1, False)],
    "Phish": [("donut.png", 32, 32, 1, True), ("donut.png", 24, 24, 1, False)],
    "WidespreadPanic": [("firecracker.png", 42, 42, 2, True)],
}


@pytest.mark.parametrize("band", PK_BUILTIN_BANDS)
def test_r19_the_built_in_sprites_keep_their_sizes(band, tmp_path):
    pack = artpack.pack_for(band, roots=(str(tmp_path / "none"), artpack.BUILTIN_ROOT))
    got = [(s["file"], s["w"], s["h"], len(s["images"]), s["wallpaper"]) for s in pack.sprites]
    assert got == BUILTIN_SPRITES[band]
    assert all(im.size == (s["w"], s["h"]) for s in pack.sprites for im in s["images"])


@pytest.mark.parametrize("band", PK_BUILTIN_BANDS)
def test_r19_every_built_in_band_has_a_pack_with_stencils(band, tmp_path):
    pack = artpack.pack_for(band, roots=(str(tmp_path / "none"), artpack.BUILTIN_ROOT))
    assert pack and pack.stencils
    assert all(s["mask"].shape == (viz.H, viz.W) and s["mask"].dtype == np.uint8 for s in pack.stencils)


# ---- once, and only once; nothing written
def test_r19_a_second_call_opens_no_file(tmp_path):
    owner = tmp_path / "owner"
    pk_put(owner, "Duo", {"pack": 1, "icon": "i.png", "sprites": [{"file": "a.png"}]},
           {"a.png": pk_png(), "i.png": pk_png(color=(0, 0, 0, 255))})
    roots = (str(owner), str(tmp_path / "none"))
    first = artpack.pack_for("Duo", roots=roots)
    icon = artpack.icon_mask("Duo", 46, 30, roots=roots)
    assert first and icon is not None
    assert artpack.pack_for("Nobody", roots=roots) is None and artpack.icon_mask("Nobody", 46, 30, roots=roots) is None
    with pk_no_files():
        assert artpack.pack_for("Duo", roots=roots) is first
        assert artpack.icon_mask("Duo", 46, 30, roots=roots) is icon
        assert artpack.icon_mask("Duo", 92, 60, roots=roots).shape == (60, 60)  # another size: no second decode
        assert artpack.pack_for("Nobody", roots=roots) is None  # a band with no pack is kept as well
        assert artpack.icon_mask("Nobody", 46, 30, roots=roots) is None


def test_r19_a_second_call_through_the_scenes_opens_no_file(pk_art):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    pk_scenes_made()
    with pk_no_files():
        pk_scenes_made()


def test_r19_clear_forgets_every_pack(tmp_path):
    owner = tmp_path / "owner"
    pk_put(owner, "Duo", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    roots = (str(owner),)
    first = artpack.pack_for("Duo", roots=roots)
    assert artpack.pack_for("Duo", roots=roots) is first
    artpack.clear()
    again = artpack.pack_for("Duo", roots=roots)
    assert again is not first and pk_files(again.sprites) == ["a.png"]


def test_r19_a_pack_is_kept_for_its_roots_and_two_root_lists_do_not_share_one(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    pk_put(one, "Duo", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    pk_put(two, "Duo", {"pack": 1, "sprites": [{"file": "b.png"}]}, {"b.png": pk_png()})
    assert pk_files(artpack.pack_for("Duo", roots=(str(one),)).sprites) == ["a.png"]
    assert pk_files(artpack.pack_for("Duo", roots=(str(two),)).sprites) == ["b.png"]


def test_r19_two_threads_asking_at_once_convert_once(tmp_path, monkeypatch):
    """Scenario: thread 0 is inside the conversion of the band's one image and is held there. Four more threads then
    ask for the same band; once all four have asked, thread 0 is let go. One image was decoded, and all five get the
    one pack. (Without the lock the four would find the band 'being built' and get no pack, or build again.)"""
    owner = tmp_path / "owner"
    pk_put(owner, "Duo", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    roots = (str(owner),)
    decoded, asked = [], []
    inside, all_asked, release = threading.Event(), threading.Event(), threading.Event()
    real_key, real_decode, count = artpack._key, artpack._decode, threading.Lock()

    def key(*args, **kwargs):
        with count:
            asked.append(1)
            if len(asked) == 5:
                all_asked.set()
        return real_key(*args, **kwargs)

    def decode(root, name):
        decoded.append(name)
        if len(decoded) == 1:
            inside.set()
            assert release.wait(10)
        return real_decode(root, name)

    monkeypatch.setattr(artpack, "_key", key)
    monkeypatch.setattr(artpack, "_decode", decode)
    results = {}

    def ask(i):
        results[i] = artpack.pack_for("Duo", roots=roots)

    threads = [threading.Thread(target=ask, args=(i,), daemon=True) for i in range(5)]
    threads[0].start()
    assert inside.wait(10)
    for t in threads[1:]:
        t.start()
    assert all_asked.wait(10)
    release.set()
    for t in threads:
        t.join(10)
        assert not t.is_alive()
    assert decoded == ["a.png"]
    assert results[0] is not None and all(results[i] is results[0] for i in range(5))


def test_r19_nothing_under_either_root_is_written_or_changed(tmp_path, pk_art, caplog):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "icon": "i.png", "stencils": [{"file": "bad.png"}],
                                    "sprites": [{"file": "a.png"}, {"file": "bad.png"}]},
           {"a.png": pk_png(), "i.png": pk_png(color=(0, 0, 0, 255)), "bad.png": b"not a picture"})
    pk_put(pk_art, "Phish", raw=b"{broken")
    with pk_unchanged(str(pk_art), artpack.BUILTIN_ROOT):
        for band in PK_BUILTIN_BANDS:
            artpack.pack_for(band)
            artpack.icon_mask(band, 46, 30)
            artpack.wallpaper_motifs(band, "GratefulDead")
        pk_scenes_made("GratefulDead")
        pk_scenes_made("Phish")
        artpack.clear()
        pk_scenes_made("GratefulDead")
    assert pk_lines(caplog)  # the broken entries were met, and the folder is as it was


# ---- bad entries
BAD_IMAGES = {
    # name: (bytes of the file, the fixed reason in the log line or None when only the line count matters)
    "not-a-png": (pk_png(kind="JPEG"), "not a PNG"),
    "text": (b"this is not a picture at all, just text" * 3, "not a PNG"),
    "corrupt": (PK_SIG + pk_ihdr(8, 8) + pk_chunk(b"IDAT", b"junk" * 8) + pk_chunk(b"IEND", b""), None),
    "truncated": (pk_noise_png()[:6000], None),
    "oversized": (pk_png(pad_to=300 * 1024 + 1), "too big"),
    "bomb-first-header": (pk_two_headers((9000, 9000), (9000, 9000)), "too large"),
    "bomb-later-header": (pk_two_headers((8, 8), (9000, 9000)), "too large"),
    "too-wide": (pk_png(1025, 1), "too large"),
}
BAD_NAMES = {  # the entry's `file`; every one is refused whole, whatever is at that place
    "separator": "sub/x.png", "dot-dot": "../outside.png", "absolute": "/etc/hosts.png", "backslash": "a\\b.png",
    "not-png-name": "bad.txt", "number": 5, "null": None, "empty": "",
}
BAD_LISTS = ("sprites", "stencils")


def pk_good_pack(folder):
    """Write the one good sprite and stencil of a pack and return its pack.json as a dict."""
    (folder / "good.png").write_bytes(pk_png(color=PK_GREEN + (255,)))
    (folder / "good-stencil.png").write_bytes(pk_png(color=(0, 0, 0, 255)))
    return {"pack": 1, "stencils": [{"file": "good-stencil.png"}], "sprites": [{"file": "good.png"}]}


def pk_check_line(line, secrets):
    head, _, reason = line.rpartition(": ")
    assert head.startswith("art pack GratefulDead: ")
    assert reason and all(c.isalpha() or c == " " for c in reason), line  # fixed text or a type name
    assert "/" not in line and "\\" not in line and "tmp" not in line.lower() and "pytest" not in line
    assert not any(isinstance(s, str) and s and s in line for s in secrets), line
    return reason


def pk_exercise(caplog, tmp_path, pk_art, pack_file, expect_reason=None, secrets=()):
    """Everything that reads art, in the order a show meets it: the icon, the pack, the wallpapers, the scenes.
    One log line comes out in all, no path in it, and the owner's and the built-in folders are as they were."""
    caplog.clear()
    with pk_unchanged(str(pk_art), artpack.BUILTIN_ROOT):
        icon = artpack.icon_mask("GratefulDead", 46, 30)
        pack = artpack.pack_for("GratefulDead")
        artpack.wallpaper_motifs("GratefulDead", "GratefulDead")
        pk_scenes_made("GratefulDead")
    lines = pk_lines(caplog)
    assert len(lines) == 1, lines
    reason = pk_check_line(lines[0], tuple(secrets) + (str(tmp_path),))
    if expect_reason is not None:
        assert reason == expect_reason
    assert icon is not None and pack is not None  # the good entries and the built-in ones remain
    return pack


@pytest.mark.parametrize("where", BAD_LISTS)
@pytest.mark.parametrize("name", sorted(BAD_IMAGES))
def test_r20_a_bad_image_is_dropped_with_one_line_and_the_good_entries_stay(
        name, where, tmp_path, pk_art, caplog):
    data, reason = BAD_IMAGES[name]
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    (folder / "bad-file.png").write_bytes(data)
    pack_file[where].insert(0, {"file": "bad-file.png"})
    pk_put(pk_art, "GratefulDead", pack_file)
    pack = pk_exercise(caplog, tmp_path, pk_art, pack_file, reason, secrets=("bad-file",))
    got = pk_files(pack.sprites if where == "sprites" else pack.stencils)
    assert "bad-file.png" not in got and "good.png" in pk_files(pack.sprites)
    assert "good-stencil.png" in pk_files(pack.stencils)


@pytest.mark.parametrize("where", BAD_LISTS)
@pytest.mark.parametrize("name", sorted(BAD_NAMES))
def test_r20_a_file_name_that_is_not_a_plain_png_name_is_dropped_and_nothing_outside_the_folder_is_read(
        name, where, tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    (pk_art / "outside.png").write_bytes(pk_png())  # what "../outside.png" would reach
    pack_file[where].insert(0, {"file": BAD_NAMES[name]})
    pk_put(pk_art, "GratefulDead", pack_file)
    pack = pk_exercise(caplog, tmp_path, pk_art, pack_file, "bad file name", secrets=(str(BAD_NAMES[name]),))
    assert "outside.png" not in pk_files(pack.sprites) + pk_files(pack.stencils)
    assert "good.png" in pk_files(pack.sprites) and "good-stencil.png" in pk_files(pack.stencils)


def pk_links(tmp_path):
    """Three links in the pack's folder (made by the test): broken, to a folder, to a file over the limit."""
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / "a-folder").mkdir(parents=True)
    (elsewhere / "big.png").write_bytes(pk_png(pad_to=300 * 1024 + 1))
    return {"dangling": (elsewhere / "no-such-file.png", "not found"),
            "to-a-folder": (elsewhere / "a-folder", "not a file"),
            "to-a-big-file": (elsewhere / "big.png", "too big")}


@pytest.mark.parametrize("where", BAD_LISTS)
@pytest.mark.parametrize("kind", sorted(["dangling", "to-a-folder", "to-a-big-file"]))
def test_r20_a_bad_symlink_is_dropped_with_one_line(kind, where, tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    target, reason = pk_links(tmp_path)[kind]
    os.symlink(target, folder / "link.png")
    pack_file[where].insert(0, {"file": "link.png"})
    pk_put(pk_art, "GratefulDead", pack_file)
    pack = pk_exercise(caplog, tmp_path, pk_art, pack_file, reason, secrets=("link", "elsewhere"))
    assert "link.png" not in pk_files(pack.sprites) + pk_files(pack.stencils)
    assert "good.png" in pk_files(pack.sprites) and "good-stencil.png" in pk_files(pack.stencils)


def test_r20_a_symlink_to_a_good_picture_is_followed(tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "real.png").write_bytes(pk_png())
    os.symlink(tmp_path / "elsewhere" / "real.png", folder / "link.png")
    pack_file["sprites"].append({"file": "link.png"})
    pk_put(pk_art, "GratefulDead", pack_file)
    assert pk_files(artpack.pack_for("GratefulDead").sprites)[:2] == ["good.png", "link.png"]
    assert pk_lines(caplog) == []


PACK_FILES = {  # bytes of a pack.json that cannot be used, and the fixed reason
    "not-json": (b"{ this is not json", "JSONDecodeError"),
    "empty": (b"", "JSONDecodeError"),
    "not-an-object": (b'[{"pack": 1}]', "not a pack"),
    "null": (b"null", "not a pack"),
    "not-utf8": (b'\xff\xfe{"pack": 1}', "UnicodeDecodeError"),
    "no-pack-number": (b'{"sprites": []}', "not a pack"),
}


@pytest.mark.parametrize("name", sorted(PACK_FILES))
def test_r20_a_pack_json_that_cannot_be_used_drops_that_folder_with_one_line(name, tmp_path, pk_art, caplog):
    raw, reason = PACK_FILES[name]
    folder = pk_put(pk_art, "GratefulDead", raw=raw)
    pk_good_pack(folder)
    pack = pk_exercise(caplog, tmp_path, pk_art, None, reason)
    assert pk_files(pack.sprites) == ["rose.png", "turtle.png", "bolt.png"]  # the built-in folder is still read


def test_r20_a_pack_json_over_64_kb_drops_that_folder_with_one_line(tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead", raw=json.dumps({"pack": 1}).encode().ljust(64 * 1024 + 1))
    pk_good_pack(folder)
    pack = pk_exercise(caplog, tmp_path, pk_art, None, "too big")
    assert pk_files(pack.sprites) == ["rose.png", "turtle.png", "bolt.png"]


@pytest.mark.parametrize("value", ['"text"', "null", '{"file": "good.png"}', "7", "1e999", "true"])
@pytest.mark.parametrize("key", BAD_LISTS)
def test_r20_a_list_that_is_not_a_list_is_dropped_with_one_line_and_the_other_list_stays(
        key, value, tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    pack_file[key] = "@RAW@"
    pk_put(pk_art, "GratefulDead", raw=json.dumps(pack_file).replace('"@RAW@"', value).encode())
    pack = pk_exercise(caplog, tmp_path, pk_art, None, "not a list")
    if key == "sprites":
        assert pk_files(pack.sprites) == ["rose.png", "turtle.png", "bolt.png"]
        assert "good-stencil.png" in pk_files(pack.stencils)
    else:
        assert "good.png" in pk_files(pack.sprites)
        assert pk_files(pack.stencils) == ["rose-stencil.png", "bolt-stencil.png", "turtle-stencil.png"]


@pytest.mark.parametrize("value", ["1e999", "-1e999", '"fast"', "[1, 2]", "null", '{"a": 1}', "true"])
def test_r20_a_value_that_is_not_a_number_takes_the_default_with_one_line_and_the_entry_stays(
        value, tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    numbers = ("frames", "height", "count", "speed", "bob", "gap", "fps")  # one entry holds all seven: one line
    pack_file["sprites"][0].update({k: "@RAW@" for k in numbers})
    pack_file["stencils"][0]["size"] = "@RAW@"
    text = json.dumps(pack_file).replace('"@RAW@"', value)
    pk_put(pk_art, "GratefulDead", raw=text.encode())
    caplog.clear()
    pack = artpack.pack_for("GratefulDead")
    sprite, stencil = pack.sprites[0], pack.stencils[0]
    assert sprite["file"] == "good.png" and stencil["file"] == "good-stencil.png"
    assert (sprite["frames"], sprite["height"], sprite["count"]) == (1, 0, 4)
    assert (sprite["speed"], sprite["bob"], sprite["gap"], sprite["fps"]) == (8.0, 1.0, 12, 3.0)
    lines = pk_lines(caplog)
    assert [pk_check_line(line, (value,)) for line in lines] == ["bad number", "bad number"]  # sprite 1, stencil 1
    assert sorted(line.split(": ")[1] for line in lines) == ["sprite 1", "stencil 1"]
    caplog.clear()
    pk_scenes_made("GratefulDead")
    assert pk_lines(caplog) == []


def test_r20_a_number_outside_its_limits_is_clamped_with_no_line(tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    pack_file["sprites"][0].update({"speed": 1000, "bob": -5, "count": 99, "gap": 1e6, "fps": 0})
    pack_file["stencils"][0]["size"] = 1
    pk_put(pk_art, "GratefulDead", pack_file)
    sprite = artpack.pack_for("GratefulDead").sprites[0]
    assert (sprite["speed"], sprite["bob"], sprite["count"], sprite["gap"], sprite["fps"]) == (14.0, 0.0, 8, 80, 0.5)
    assert pk_lines(caplog) == []


def test_r20_every_bad_entry_of_one_pack_is_dropped_one_line_each_and_the_scenes_are_made(
        tmp_path, pk_art, caplog):
    """The five kinds of trouble together: one line for each, the good entries and the built-in ones stay."""
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    (folder / "text.png").write_bytes(b"not a picture")
    os.symlink(tmp_path / "gone.png", folder / "dangling.png")
    pack_file["sprites"] += [{"file": "text.png"}, {"file": "dangling.png"}, {"file": "../x.png"}, 5,
                             {"file": "good.png", "speed": "@RAW@"}]
    pk_put(pk_art, "GratefulDead", raw=json.dumps(pack_file).replace('"@RAW@"', "1e999").encode())
    caplog.clear()
    with pk_unchanged(str(pk_art), artpack.BUILTIN_ROOT):
        pack = artpack.pack_for("GratefulDead")
        pk_scenes_made("GratefulDead")
    assert sorted(pk_check_line(line, (str(tmp_path),)) for line in pk_lines(caplog)) == [
        "bad file name", "bad file name", "bad number", "not a PNG", "not found"]
    assert pk_files(pack.sprites) == ["good.png", "good.png", "rose.png", "turtle.png", "bolt.png"]


def test_r20_a_problem_is_logged_once_per_process_and_again_after_clear(tmp_path, pk_art, caplog):
    folder = pk_put(pk_art, "GratefulDead")
    pack_file = pk_good_pack(folder)
    pack_file["sprites"].append({"file": "../x.png"})
    pk_put(pk_art, "GratefulDead", pack_file)
    for _ in range(3):
        artpack.pack_for("GratefulDead")
        artpack.icon_mask("GratefulDead", 46, 30)
    assert len(pk_lines(caplog)) == 1
    artpack.clear()
    artpack.pack_for("GratefulDead")
    assert len(pk_lines(caplog)) == 2


# ---- the dvd icon
def pk_rect(w, h, color=(0, 0, 0, 255)):
    return pk_png(w, h, color=color)


def pk_icon_tiers(tmp_path, broken=0, replace=False):
    """A band `Duo` whose owner's and built-in folders both hold an icon and a stencil of four different shapes;
    the first `broken` of the four, in the order they are tried, are not pictures. Returns the roots and the
    mask shape (h, w) each tier gives in a 46 by 30 box."""
    owner, builtin = tmp_path / "owner", tmp_path / "builtin"
    tiers = [  # (folder, role, w, h, shape in the box)
        (owner, "icon", 40, 10, (12, 46)), (owner, "stencil", 10, 40, (30, 8)),
        (builtin, "icon", 20, 20, (30, 30)), (builtin, "stencil", 30, 15, (23, 46))]
    for index, (root, role, w, h, _) in enumerate(tiers):
        folder = root / "Duo"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{role}.png").write_bytes(b"broken" if index < broken else pk_rect(w, h))
    for root in (owner, builtin):
        pack = {"pack": 1, "icon": "icon.png", "stencils": [{"file": "stencil.png"}]}
        if root is owner and replace:
            pack["replace"] = True
        (root / "Duo" / "pack.json").write_text(json.dumps(pack))
    return (str(owner), str(builtin)), [t[4] for t in tiers]


@pytest.mark.parametrize("broken", [0, 1, 2, 3])
def test_r22_the_icon_is_the_first_usable_of_owner_icon_owner_stencil_built_in_icon_built_in_stencil(
        broken, tmp_path, caplog):
    roots, shapes = pk_icon_tiers(tmp_path, broken)
    mask = artpack.icon_mask("Duo", 46, 30, roots=roots)
    assert mask.shape == shapes[broken] and mask.dtype == bool and mask.all()
    assert len(pk_lines(caplog)) == broken  # a broken one falls to the next with one line


def test_r22_with_no_usable_picture_there_is_no_icon(tmp_path, caplog):
    roots, _ = pk_icon_tiers(tmp_path, 4)
    assert artpack.icon_mask("Duo", 46, 30, roots=roots) is None
    assert len(pk_lines(caplog)) == 4


@pytest.mark.parametrize("broken, shape", [(0, (12, 46)), (1, (30, 8)), (2, None)])
def test_r22_replace_keeps_the_built_in_icon_and_stencils_out(broken, shape, tmp_path):
    roots, _ = pk_icon_tiers(tmp_path, broken, replace=True)
    mask = artpack.icon_mask("Duo", 46, 30, roots=roots)
    assert (None if mask is None else mask.shape) == shape


def test_r22_a_stencil_is_read_light_on_dark_only_with_invert(tmp_path):
    owner = tmp_path / "owner"
    image = Image.new("RGBA", (40, 40), (0, 0, 0, 255))
    image.paste((255, 255, 255, 255), (10, 15, 30, 25))  # a 20 by 10 white bar on black
    out = io.BytesIO()
    image.save(out, "PNG")
    for invert, shape in ((True, (23, 46)), (False, (30, 30))):
        pk_put(owner, f"Inv{int(invert)}", {"pack": 1, "stencils": [{"file": "s.png", "invert": invert}]},
               {"s.png": out.getvalue()})
        assert artpack.icon_mask(f"Inv{int(invert)}", 46, 30, roots=(str(owner),)).shape == shape


def test_r22_a_stencil_with_transparency_is_read_by_its_alpha(tmp_path):
    owner = tmp_path / "owner"
    image = Image.new("RGBA", (40, 40), (255, 255, 255, 0))
    image.paste((255, 255, 255, 255), (0, 10, 40, 20))  # an opaque white bar: dark-on-light would find nothing
    out = io.BytesIO()
    image.save(out, "PNG")
    pk_put(owner, "Alpha", {"pack": 1, "stencils": [{"file": "s.png"}]}, {"s.png": out.getvalue()})
    assert artpack.icon_mask("Alpha", 46, 30, roots=(str(owner),)).shape == (12, 46)


@pytest.mark.parametrize("box", [(46, 30), (92, 60), (23, 15), (10, 40), (1, 1)])
def test_r22_the_mask_is_read_only_kept_per_box_and_no_larger_than_the_box(box, tmp_path):
    roots, _ = pk_icon_tiers(tmp_path)
    mask = artpack.icon_mask("Duo", *box, roots=roots)
    assert mask.shape[1] <= box[0] and mask.shape[0] <= box[1] and mask.shape[0] >= 1 and mask.shape[1] >= 1
    assert mask.flags.writeable is False
    assert artpack.icon_mask("Duo", *box, roots=roots) is mask
    with pytest.raises(ValueError):
        mask[0, 0] = False


@pytest.mark.parametrize("box", [(0, 30), (46, 0), (-1, 5)])
def test_r22_a_box_with_no_size_has_no_icon(box, tmp_path):
    roots, _ = pk_icon_tiers(tmp_path)
    assert artpack.icon_mask("Duo", *box, roots=roots) is None


def test_r22_a_broken_icon_is_decoded_once_across_calls_and_sizes_with_one_line_and_again_after_clear(
        tmp_path, caplog, monkeypatch):
    roots, shapes = pk_icon_tiers(tmp_path, broken=3)  # owner icon, owner stencil, built-in icon: all broken
    decoded = []
    real = artpack._decode
    monkeypatch.setattr(artpack, "_decode", lambda root, name: decoded.append((root.index, name)) or real(root, name))
    for box in ((46, 30), (92, 60), (46, 30), (23, 15), (92, 60)):
        assert artpack.icon_mask("Duo", *box, roots=roots) is not None
    assert decoded == [(0, "icon.png"), (0, "stencil.png"), (1, "icon.png"), (1, "stencil.png")]
    assert len(pk_lines(caplog)) == 3
    artpack.clear()
    caplog.clear()
    decoded.clear()
    for box in ((46, 30), (92, 60)):
        assert artpack.icon_mask("Duo", *box, roots=roots) is not None
    assert len(decoded) == 4 and len(pk_lines(caplog)) == 3


def test_r22_the_icon_does_not_convert_the_sprites(tmp_path, monkeypatch):
    roots, _ = pk_icon_tiers(tmp_path)
    for root in roots:
        pack = json.loads(open(os.path.join(root, "Duo", "pack.json")).read())
        pack["sprites"] = [{"file": "sprite.png"}]
        with open(os.path.join(root, "Duo", "pack.json"), "w") as f:
            json.dump(pack, f)
        with open(os.path.join(root, "Duo", "sprite.png"), "wb") as f:
            f.write(pk_png())
    decoded = []
    real = artpack._decode
    monkeypatch.setattr(artpack, "_decode", lambda root, name: decoded.append(name) or real(root, name))
    assert artpack.icon_mask("Duo", 46, 30, roots=roots) is not None
    assert decoded == ["icon.png"]


def pk_dvd(collection="GratefulDead"):
    scene = pk_make("dvd", collection)
    k = scene.g.R / 80.0
    return scene, (round(46 * k), round(30 * k))


def test_r22_dvd_bounces_the_owners_icon_and_shares_the_read_only_mask(pk_art):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "icon": "i.png"}, {"i.png": pk_rect(40, 10)})
    scene, box = pk_dvd()
    assert box == (46, 30)
    assert scene.icon.shape == (12, 46) and scene.icon.all()
    assert scene.icon is artpack.icon_mask("GratefulDead", *box)
    assert scene.icon.flags.writeable is False
    assert scene.frame(3.0).shape == (scene.g.h, scene.g.w)


def test_r22_dvd_bounces_the_owners_first_stencil_when_there_is_no_icon(pk_art):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "stencils": [{"file": "s.png"}]}, {"s.png": pk_rect(10, 40)})
    assert pk_dvd()[0].icon.shape == (30, 8)


def test_r22_dvd_falls_from_a_broken_icon_to_the_next_with_one_line(pk_art, caplog):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "icon": "i.png", "stencils": [{"file": "s.png"}]},
           {"i.png": b"broken", "s.png": pk_rect(10, 40)})
    scene, _ = pk_dvd()
    assert scene.icon.shape == (30, 8)
    pk_dvd()
    assert [line.rpartition(": ")[0] for line in pk_lines(caplog)] == ["art pack GratefulDead: icon 1"]


def test_r22_dvd_uses_the_built_in_stencil_when_the_owner_has_nothing_and_the_small_record_when_no_band_has_art(
        pk_art):
    built_in = artpack.icon_mask("GratefulDead", 46, 30, roots=(str(pk_art), artpack.BUILTIN_ROOT))
    scene, box = pk_dvd()
    assert scene.icon.shape == built_in.shape == (30, 30) and (scene.icon == built_in).all()
    record, _ = pk_dvd("Nobody")  # no pack at all: the little record, 30 high and 30 wide
    assert record.icon.shape == (30, 30) and record.icon.dtype == bool
    assert not (record.icon == built_in).all()
    assert not record.icon[15, 15] and record.icon[15, 3] and not record.icon[0, 0]  # a hole, a disc, round corners


@pytest.mark.parametrize("pack_file, files", [
    ({"pack": 1, "replace": True, "icon": "i.png"}, {"i.png": b"broken"}),
    ({"pack": 1, "replace": True, "stencils": [{"file": "s.png"}]}, {"s.png": b"broken"}),
    ({"pack": 1, "replace": True}, {}),
])
def test_r22_replace_with_nothing_usable_gives_the_small_record(pk_art, pack_file, files):
    pk_put(pk_art, "GratefulDead", pack_file, files)
    assert (pk_dvd()[0].icon == pk_dvd("Nobody")[0].icon).all()


def test_r22_dvd_never_borrows_another_bands_icon(pk_art):
    pk_put(pk_art, "Phish", {"pack": 1, "icon": "i.png"}, {"i.png": pk_rect(40, 10)})
    record = pk_dvd("Nobody")[0].icon
    assert (pk_dvd("Nobody")[0].icon == record).all()  # a band with no art does not get Phish's icon
    assert pk_dvd("Phish")[0].icon.shape == (12, 46)


@pytest.mark.parametrize("width, height", [(160, 128), (61, 41), (200, 200)])
def test_r22_the_icon_box_follows_the_geometry(pk_art, width, height):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "icon": "i.png"}, {"i.png": pk_rect(40, 10)})
    geom = viz.Geom.square(width) if width == height else viz.Geom(width, height)
    scene = scenes.SCENES["dvd"](viz.seed("GratefulDead", *DATE, "dvd", 0), band_colors("GratefulDead"), geom,
                                 "GratefulDead")
    k = geom.R / 80.0
    box = (round(46 * k), round(30 * k))
    assert scene.icon is artpack.icon_mask("GratefulDead", *box)
    assert scene.icon.shape[1] <= box[0] and scene.icon.shape[0] <= box[1]
    assert scene.frame(2.0).shape == (geom.h, geom.w)


# ---- wallpapers
def test_r21_roses_and_flash_name_their_own_sets_and_ask_for_the_shows_band_first(pk_art, monkeypatch):
    asked = []
    real = artpack.wallpaper_motifs
    monkeypatch.setattr(artpack, "wallpaper_motifs", lambda *args: asked.append(args) or real(*args))
    pk_make("roses", "Phish")
    pk_make("flash", "Phish")
    assert asked == [("Phish", "GratefulDead"), ("Phish", "BillyStrings")]
    assert (scenes.Roses.art, scenes.Flash.art) == ("GratefulDead", "BillyStrings")


def test_r21_the_sheet_holds_the_owners_sprites_before_the_built_in_ones(pk_art):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "sprites": [{"file": "a.png"}, {"file": "b.png"}]},
           {"a.png": pk_png(color=PK_GREEN + (255,)), "b.png": pk_png(color=(255, 0, 255, 255))})
    pack = artpack.pack_for("GratefulDead")
    motifs = artpack.wallpaper_motifs("GratefulDead", "GratefulDead")
    assert motifs == [s["images"][0] for s in pack.sprites]  # the very images, in pack order
    assert pk_files(pack.sprites) == ["a.png", "b.png", "rose.png", "turtle.png", "bolt.png"]
    shown = np.array(motifs[0]).reshape(-1, 4)
    assert PK_GREEN in {tuple(int(v) for v in px[:3]) for px in shown if px[3]}


@pytest.mark.parametrize("name", ["roses", "flash"])
def test_r21_the_sheet_is_drawn_in_the_owners_colors_among_the_built_in_ones(name, pk_art):
    before = pk_make(name)
    assert PK_GREEN not in pk_sheet_colors(before)
    pk_put(pk_art, "GratefulDead", {"pack": 1, "sprites": [{"file": "a.png"}]},
           {"a.png": pk_png(color=PK_GREEN + (255,))})
    artpack.clear()
    after = pk_make(name)
    assert PK_GREEN in pk_sheet_colors(after)
    assert pk_sheet_colors(after) > pk_sheet_colors(before)  # every color it had, and the owner's
    assert not (after.frame(2.0) == before.frame(2.0)).all()


def test_r21_the_sheet_of_a_band_is_drawn_from_the_pack_of_that_band(pk_art):
    pk_put(pk_art, "Phish", {"pack": 1, "replace": True, "sprites": [{"file": "a.png"}]},
           {"a.png": pk_png(color=PK_GREEN + (255,))})
    assert PK_GREEN in pk_sheet_colors(pk_make("roses", "Phish"))
    assert PK_GREEN not in pk_sheet_colors(pk_make("roses", "GratefulDead"))


def test_r21_replace_leaves_the_sheet_with_the_owners_sprites_only(pk_art):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "replace": True, "sprites": [{"file": "a.png"}]},
           {"a.png": pk_png(color=PK_GREEN + (255,))})
    colors = pk_sheet_colors(pk_make("roses"))
    assert PK_GREEN in colors
    assert not colors & {(220, 40, 40), (222, 41, 41)}  # the built-in rose's red is not in it
    pack = artpack.pack_for("GratefulDead")
    assert pk_files(pack.sprites) == ["a.png"]


def test_r21_wallpaper_false_opts_a_sprite_out(pk_art):
    pk_put(pk_art, "GratefulDead",
           {"pack": 1, "sprites": [{"file": "a.png", "wallpaper": False}, {"file": "b.png"}]},
           {"a.png": pk_png(color=PK_GREEN + (255,)), "b.png": pk_png(color=(255, 0, 255, 255))})
    pack = artpack.pack_for("GratefulDead")
    assert [s["wallpaper"] for s in pack.sprites][:2] == [False, True]
    motifs = artpack.wallpaper_motifs("GratefulDead", "GratefulDead")
    assert motifs[0] is pack.sprites[1]["images"][0] and pack.sprites[0]["images"][0] not in motifs
    colors = pk_sheet_colors(pk_make("roses"))
    assert PK_GREEN not in colors and (255, 0, 255) in colors


def test_r21_the_built_in_packs_opt_out_the_same_way(tmp_path):
    for band, rows in BUILTIN_SPRITES.items():
        pack = artpack.pack_for(band, roots=(str(tmp_path / "none"), artpack.BUILTIN_ROOT))
        wanted = [s["images"][0] for s, row in zip(pack.sprites, rows) if row[4]]
        assert artpack.wallpaper_motifs(band, "Nobody") == wanted and wanted


PK_NO_WALLPAPER = {
    "stencils-only": ({"pack": 1, "stencils": [{"file": "s.png"}]}, {"s.png": pk_png()}),
    "only-opted-out": ({"pack": 1, "sprites": [{"file": "a.png", "wallpaper": False}]}, {"a.png": pk_png()}),
    "only-broken": ({"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": b"broken"}),
    "no-sprites": ({"pack": 1, "sprites": []}, {}),
}


@pytest.mark.parametrize("scene_name, own", [("roses", "GratefulDead"), ("flash", "BillyStrings")])
@pytest.mark.parametrize("case", sorted(PK_NO_WALLPAPER))
def test_r21_a_band_with_no_usable_wallpaper_sprite_gets_the_scenes_own_set(case, scene_name, own, pk_art):
    pack_file, files = PK_NO_WALLPAPER[case]
    pk_put(pk_art, "Nobody", pack_file, files)
    assert artpack.wallpaper_motifs("Nobody", own) == artpack.wallpaper_motifs(own, own)
    mine = pk_make(scene_name, "Nobody", seed_collection="Same")
    theirs = pk_make(scene_name, own, seed_collection="Same")
    for t in TIMES:
        assert (mine.frame(t) == theirs.frame(t)).all()
    assert len(pk_sheet_colors(mine)) > 2  # drawings, not just ground and dots


@pytest.mark.parametrize("scene_name, ground, dots", [("roses", (16, 18, 74), (255, 236, 214)),
                                                     ("flash", (244, 230, 196), (214, 44, 40))])
def test_r21_with_no_pack_at_all_the_sheet_is_ground_and_dots(scene_name, ground, dots, pk_art):
    cls = scenes.SCENES[scene_name]
    assert (cls.ground, cls.dots) == (ground, dots)
    owner = {"roses": "GratefulDead", "flash": "BillyStrings"}[scene_name]
    pk_put(pk_art, owner, {"pack": 1, "replace": True, "sprites": [{"file": "a.png"}]}, {"a.png": b"broken"})
    assert artpack.wallpaper_motifs(owner, owner) == [] and artpack.wallpaper_motifs("Nobody", "Nobody") == []
    assert pk_sheet_colors(pk_make(scene_name, owner)) == {ground, dots}
    assert pk_sheet_colors(pk_make(scene_name, "Phish")) > {ground, dots}  # a band with a pack of its own still draws it


def test_r21_a_sheet_of_motifs_drifts_and_wraps_with_every_frame_the_right_shape(pk_art):
    pk_put(pk_art, "GratefulDead", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": pk_png()})
    for name in ("roses", "flash"):
        scene = pk_make(name)
        frames = [scene.frame(t) for t in (0.0, 5.0, 60.0, 600.0)]
        assert all(f.shape == (scene.g.h, scene.g.w) for f in frames)
        assert not (frames[0] == frames[1]).all()


# ---- packaging
SETUP = os.path.join(REPO, "setup.py")
ART = os.path.join(REPO, "timemachine", "ui", "art")
DESIGN_ART = os.path.join(DESIGN, "art")


def pk_package_data():
    """`package_data` of the `setup(...)` call, read as a literal; setup.py is never run."""
    with open(SETUP, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "setup":
            for keyword in node.keywords:
                if keyword.arg == "package_data":
                    return ast.literal_eval(keyword.value)
    raise AssertionError("setup.py has no package_data")


def pk_tree(root):
    """Every file under `root`, as a path with / and relative to it."""
    return sorted(os.path.relpath(os.path.join(here, name), root).replace(os.sep, "/")
                  for here, _, names in os.walk(root) for name in names)


def test_r23_the_art_folder_holds_27_files_of_five_bands():
    files = pk_tree(ART)
    assert len(files) == 27
    assert sorted({f.split("/")[0] for f in files}) == sorted(PK_BUILTIN_BANDS)
    assert sorted(f for f in files if f.endswith("pack.json")) == sorted(f"{b}/pack.json" for b in PK_BUILTIN_BANDS)
    assert all(f.endswith((".png", ".json")) for f in files)


def test_r23_package_data_is_matched_by_every_art_file():
    patterns = pk_package_data()["timemachine"]
    files = ["ui/art/" + f for f in pk_tree(ART)]
    assert len(files) == 27
    missed = [f for f in files if not any(fnmatch.fnmatchcase(f, p) for p in patterns)]
    assert missed == []


def test_r23_no_art_entry_of_package_data_names_a_file_that_is_not_there():
    entries = [p for p in pk_package_data()["timemachine"] if p.startswith("ui/art")]
    files = ["ui/art/" + f for f in pk_tree(ART)]
    assert len(entries) == len(set(entries)) == 27
    assert [p for p in entries if not any(fnmatch.fnmatchcase(f, p) for f in files)] == []
    assert [p for p in entries if os.path.isabs(p) or ".." in p.split("/")] == []


def test_r23_package_data_is_a_plain_literal_and_keeps_the_other_files():
    data = pk_package_data()
    assert list(data) == ["timemachine"] and all(isinstance(p, str) for p in data["timemachine"])
    assert {"options.txt", ".latest_tag", "fonts/FreeMono.ttf", "metadata/set_breaks.csv"} <= set(data["timemachine"])


def test_r23_the_art_files_are_byte_copies_of_the_design_art():
    assert pk_tree(ART) == pk_tree(DESIGN_ART)
    for name in pk_tree(ART):
        with open(os.path.join(ART, name), "rb") as mine, open(os.path.join(DESIGN_ART, name), "rb") as theirs:
            assert mine.read() == theirs.read(), name


def test_r23_the_package_data_check_notices_a_missing_entry():
    patterns = [p for p in pk_package_data()["timemachine"] if p != "ui/art/Phish/pack.json"]
    files = ["ui/art/" + f for f in pk_tree(ART)]
    assert [f for f in files if not any(fnmatch.fnmatchcase(f, p) for p in patterns)] == ["ui/art/Phish/pack.json"]
# ---------------------------------------------------------------- controller, request and renderer
# The Dead show whose home is `trails`, and its names from that home on, written out as a literal.
TRAILS_ORDER = ["trails", "drip", "dvd", "tiedye", "roses", "storm", "liquid", "swirl"]
AMB_TITLES = ("One", "Two", "Dark Star", "Four", "Five", "Six", "Seven", "Eight")  # track 2 asks for `stars`
OTHER_DAY = "1966-02-04"  # a later Dead date, for a tour that goes on to a next show


def trails_date():
    """The first date in the range whose Dead home is `trails`, found through `show_scenes`."""
    date = next(d for d in DATES if viz.show_scenes("GratefulDead", d)[0] == "trails")
    assert viz.show_scenes("GratefulDead", date) == TRAILS_ORDER
    return date


def iso_of(date):
    month, day, year = date
    return f"{year:04d}-{month:02d}-{day:02d}"


class Holders:
    """The controller's `warm_for`: the real `App.warm_scene` on a builder that has no thread.

    A stopped builder takes a holder in its queue and never builds it, so a holder is finished only when the test
    finishes it (`land`, `fail`); a test of the thread passes a running builder instead."""

    def __init__(self, events, builder=None):
        self.events, self.made = events, []
        self.guard = builder is None
        if builder is None:
            builder = prebuild.Builder(0)
            builder.stop()
        self.builder = builder

    def __call__(self, view, step, name):
        self.events.append(("warm", step, name))
        held = app_mod.App.warm_scene(self, view, step, name)
        if self.guard:
            held.finished = NeverWait(held.finished)
        self.made.append(held)
        return held


class NeverWait:
    """A holder's `finished` event for a test with no builder thread: asking is allowed, waiting is not, so a
    controller that blocks on a holder fails the test and does not hang it."""

    def __init__(self, event):
        self._event = event

    def is_set(self):
        return self._event.is_set()

    def set(self):
        self._event.set()

    def clear(self):
        self._event.clear()

    def wait(self, timeout=None):
        raise AssertionError("the controller waited on a holder")


class AmbientRig(MenuRig):
    """A controller playing a Dead show on the fake clock, with `Holders` behind `warm_for` and every call that
    matters kept in `events`, in order: ("warm", step, name), ("pre", kind) and ("post", request)."""

    def __init__(self, titles=AMB_TITLES, warm=True, builder=None, date=None, tour=False, **settings):
        self.events = []
        self.holders = Holders(self.events, builder)
        extra = {"pre_for": self._pre}
        if warm:
            extra["warm_for"] = self.holders
        super().__init__(extra=extra, tour=tour, **settings)
        post = self.renderer.post

        def kept(request, knob=False):
            self.events.append(("post", request))
            post(request, knob)

        self.renderer.post = kept
        self.iso = iso_of(date or trails_date())
        dates = (self.iso, OTHER_DAY) if tour else (self.iso,)
        self.dial(snapshot=adapters.Snapshot(dates, {d: ("Grateful Dead",) for d in dates}, {d: 1 for d in dates},
                                             tuple(sorted({int(d[:4]) for d in dates}))))
        self.start_show(self.iso, titles)
        self.pos, self.asked_at = 0.0, self.clock()

    def _pre(self, kind, view):
        self.events.append(("pre", kind))

    def tick(self, seconds=1.0, track=None, read="moving", late=0.0):
        """One round of the app: the clock moves, the player reports (`read` says how) and the controller steps."""
        self.clock.advance(seconds)
        if read == "moving":
            self.pos += seconds
        if read in ("moving", "frozen"):
            self.ctl.on_position(self.pos, 3600.0, self.clock() - late, track)
        elif read == "unknown":
            self.ctl.on_position(None, 3600.0, self.clock(), track)
        asked = len(self.holders.made)
        self.ctl.step()
        if len(self.holders.made) > asked:
            self.asked_at = self.clock()

    def open(self):
        """Tick until the ambient screen has opened; the events and the 180 s count start from there."""
        for _ in range(120):
            if self.ctl.state == "ambient":
                break
            self.tick()
        else:
            raise AssertionError("ambient never opened")
        self.events.clear()
        self.asked_at = self.clock()
        return self

    def next_step(self, position):
        """Tick, one second at a time, up to the 180 s step, with the track at `position` seconds when it comes.
        Returns the holder it asked for, or None when it asked for none."""
        made = len(self.holders.made)
        wait = round(180 - (self.clock() - self.asked_at))
        self.pos = position - wait
        for _ in range(wait):
            self.tick()
        self.asked_at = self.clock()
        return self.holders.made[made] if len(self.holders.made) > made else None

    def land(self, held):
        """The builder finishes `held` with a scene, and one round of the app follows."""
        finish(held)
        self.tick()
        return self.last

    def ambients(self):
        return [r for r in self.renderer.requests() if isinstance(r, anim.Ambient)]

    def melts(self):
        """(step, scene) of each scene the screen showed, oldest first."""
        seen = []
        for a in self.ambients():
            if not seen or seen[-1] != (a.step, a.scene):
                seen.append((a.step, a.scene))
        return seen


def finish(held, scene="a scene"):
    held.frames[0] = scene
    held.finished.set()


def fail(held):
    held.finished.set()


# ---- the names the controller posts
def test_r15_the_first_three_minute_step_at_900_s_of_a_trails_show_posts_the_second_name():
    assert DEEP_BY_BAND["GratefulDead"][int(900 // 180) % 3] == "trails"  # the pick is the home scene on screen
    rig = AmbientRig().open()
    held = rig.next_step(900)
    assert (held.step, held.name) == (1, "drip")  # names[1]
    assert rig.melts() == [(0, "")]  # asked for, not yet posted
    posted = rig.land(held)
    assert posted == anim.Ambient(posted.show, 1, False, "drip")
    assert posted.warm is held


def test_r15_a_pick_other_than_the_scene_on_screen_is_posted_as_it_is():
    rig = AmbientRig().open()
    held = rig.next_step(720)  # deep list at 720 s: index 1
    assert held.name == DEEP_BY_BAND["GratefulDead"][1] == "milk"
    assert rig.land(held).scene == "milk"


def test_r15_a_timed_step_posts_a_new_step_number_and_the_name_every_180_s():
    rig = AmbientRig().open()
    clock_at_open = rig.clock()
    held = rig.next_step(720)
    assert rig.clock() - clock_at_open == 180
    rig.land(held)
    again = rig.next_step(1260)  # 180 s after the step was asked for, not after it was posted
    assert (held.step, again.step) == (1, 2)
    assert again.name == "dvd"  # the deep pick `milk` is on screen: the second step takes names[2]
    assert rig.land(again).step == 2


def test_r15_no_three_minute_melt_names_the_scene_on_screen():
    rig = AmbientRig().open()
    shown = "trails"  # the home scene is on screen at step 0
    for position, expected in ((900, "drip"), (1260, "milk"), (1440, "trails"), (2520, "drip")):
        held = rig.next_step(position)
        assert held.name == expected, position
        assert rig.land(held).scene == expected != shown
        shown = expected


def test_r15_a_pick_that_is_not_on_the_list_is_replaced_by_the_name_at_the_step_number():
    rig = AmbientRig().open()
    assert rig.land(rig.next_step(1080)).scene == "stars"  # deep list at 1080 s: index 0; not on the Dead's list
    held = rig.next_step(1620)  # index 0 again: `stars` is on screen, and the third step takes names[3]
    assert (held.step, held.name) == (2, TRAILS_ORDER[2])  # `stars` is not on the list: names[step], "dvd"


def test_r15_the_position_is_counted_when_playing():
    rig = AmbientRig().open()
    assert rig.next_step(720).name == "milk"


def test_r15_a_paused_box_has_elapsed_zero():
    rig = AmbientRig().open()
    rig.pos = 720 - 180
    for _ in range(179):
        rig.tick()
    # Pausing leaves ambient in the app, so the state is set the way a stalled pause would leave it.
    rig.ctl.play_state = "pause"
    rig.tick()
    assert rig.holders.made[-1].name == TRAILS_ORDER[1]  # names[1], not the deep pick `milk`


@pytest.mark.parametrize("where", ("before", "after"))
def test_r13_a_track_index_outside_the_titles_still_asks_for_a_scene(where):
    rig = AmbientRig().open()
    rig.ctl.track = -1 if where == "before" else len(rig.ctl.tape.titles)  # state a bad read leaves, set directly
    held = rig.next_step(100)
    assert held is not None and held.name in scenes.SCENES


def test_r15_an_offline_box_has_elapsed_zero():
    rig = AmbientRig().open()
    rig.pos = 720 - 175
    for _ in range(175):
        rig.tick()
    for _ in range(5):
        rig.tick(read="frozen")  # the position stops: more than 3 s of it is offline
    assert rig.ctl.offline
    assert (rig.pos, rig.holders.made[-1].name) == (720, TRAILS_ORDER[1])


def test_r15_an_unknown_position_has_elapsed_zero():
    rig = AmbientRig().open()
    rig.pos = 720 - 179
    for _ in range(179):
        rig.tick()
    rig.tick(read="unknown")
    assert rig.holders.made[-1].name == TRAILS_ORDER[1]


def test_r15_a_position_read_earlier_is_carried_forward_to_now():
    rig = AmbientRig().open()
    rig.pos = 718 - 180
    for _ in range(179):
        rig.tick()
    rig.tick(late=2.0)  # 718 s, read 2 s ago: 720 s now; without the 2 s it would be 718, deep index 0
    assert rig.holders.made[-1].name == "milk"


def test_r15_an_old_tracks_position_at_a_track_change_is_not_used():
    rig = AmbientRig().open()
    rig.pos = 719
    rig.tick(track=1)  # the player still reports the old track's 720 s
    held = rig.holders.made[-1]
    assert (held.step, held.name) == (1, TRAILS_ORDER[1])  # names[1] at elapsed 0, not the deep `milk`


def test_r15_a_track_change_posts_the_cue_or_the_list_name_with_a_new_step():
    rig = AmbientRig().open()
    rig.tick(track=2)  # "Dark Star"
    held = rig.holders.made[-1]
    assert (held.step, held.name) == (1, "stars")
    posted = rig.land(held)
    assert (posted.step, posted.scene, posted.caption) == (1, "stars", True)


def test_r15_a_track_change_to_the_last_track_names_the_home_scene_even_when_it_is_on_screen():
    rig = AmbientRig().open()
    rig.tick(track=len(AMB_TITLES) - 1)
    held = rig.holders.made[-1]
    assert held.name == "trails"  # the repeat rule is for the timer only: a new track gets a new seed
    assert rig.land(held).scene == "trails"


# ---- the request
def test_r16_ambient_at_step_zero_equals_the_openings_hand_over():
    view = show_view("GratefulDead", DATE)
    assert anim.Ambient(view, 0) == anim.Opening(view).after
    assert anim.Opening(view).after.scene == ""
    assert anim.Ambient(view, 1) != anim.Opening(view).after


def test_r16_the_poster_drops_the_ambient_that_only_repeats_the_hand_over():
    view = show_view("GratefulDead", DATE)
    poster = app_mod._Poster(RecordingRenderer())
    poster.post(anim.Opening(view))
    poster.post(anim.Ambient(view, 0))
    assert [type(r).__name__ for r in poster._renderer.requests()] == ["Opening"]
    poster.post(anim.Ambient(view, 1, False, "drip"))  # another step after it is posted as it is
    assert [type(r).__name__ for r in poster._renderer.requests()] == ["Opening", "Ambient"]


def test_r16_step_zero_always_has_an_empty_scene_name():
    rig = AmbientRig().open()
    rig.land(rig.next_step(900))
    rig.press("month")  # the menu opens over the scene and comes back as a cut
    rig.press("month")
    rig.press("select")  # any control closes ambient; the next ambient starts again at step 0
    for _ in range(120):
        rig.tick()
    zero = [a for a in rig.ambients() if a.step == 0]
    assert zero and all(a.scene == "" and a.warm is None for a in zero)
    assert rig.ambients()[-1].step == 0 and rig.ambients()[-1].scene == ""
    assert anim.Ambient(show_view("Phish", DATE)).scene == ""


def test_r16_the_holder_takes_no_part_in_equality():
    view = show_view("GratefulDead", DATE)
    one, two = prebuild.SceneWarm(view, 1, "drip"), prebuild.SceneWarm(view, 1, "drip")
    assert anim.Ambient(view, 1, False, "drip", one) == anim.Ambient(view, 1, False, "drip", two)
    assert anim.Ambient(view, 1, False, "drip", one) == anim.Ambient(view, 1, False, "drip")
    assert anim.Ambient(view, 1, False, "drip", one) != anim.Ambient(view, 1, False, "dvd", one)


# ---- the controller table
def test_r18_a_track_change_cancels_the_pending_step_counts_up_names_and_warms_then_asks_for_closing():
    rig = AmbientRig().open()
    rig.tick(track=1)
    first = rig.holders.made[-1]
    assert not first.cancelled
    rig.events.clear()
    rig.tick(track=2)
    second = rig.holders.made[-1]
    assert first.cancelled and not second.cancelled
    assert (first.step, second.step) == (1, 2)  # a step number is never used twice
    assert second.name == "stars"  # next_scene at elapsed 0 for the title of track 3
    kinds = [e[:2] if e[0] != "post" else e[0] for e in rig.events]
    assert kinds.index(("warm", 2)) < kinds.index(("pre", "closing"))


def test_r18_a_timed_step_with_no_other_scene_asks_for_none_and_the_180_s_start_again():
    bands = {"GratefulDead": {"scenes": ["trails"]}}
    rig = AmbientRig(bands=bands).open()
    assert rig.next_step(100) is None
    assert rig.holders.made == []
    bands["GratefulDead"]["scenes"] = ["trails", "drip"]  # a second name appears 100 s later
    for _ in range(100):
        rig.tick()
    assert rig.holders.made == []  # not asked again at once: the 180 s began at the step that asked nothing
    for _ in range(79):
        rig.tick()
    assert rig.holders.made == []
    rig.tick()
    assert [(h.step, h.name) for h in rig.holders.made] == [(1, "drip")]  # the none did not use up a number


def test_r18_a_repost_while_a_step_is_pending_carries_the_shown_step_scene_and_warm():
    rig = AmbientRig().open()
    rig.tick(track=1)
    for _ in range(4):
        rig.tick()
    assert {(a.step, a.scene, a.warm) for a in rig.ambients()} == {(0, "", None)}
    shown = rig.holders.made[-1]
    rig.land(shown)
    assert rig.last.warm is shown
    rig.tick(track=2)
    pending = rig.holders.made[-1]
    count = len(rig.ambients())
    for _ in range(4):
        rig.tick()
    reposts = rig.ambients()[count:]
    assert reposts and all((a.step, a.scene) == (1, "drip") and a.warm is shown for a in reposts)
    assert not pending.finished.is_set()


def test_r18_a_step_is_posted_when_its_holder_is_ready_and_not_before():
    rig = AmbientRig().open()
    rig.tick(track=1)
    held = rig.holders.made[-1]
    for _ in range(5):
        rig.tick()
    assert rig.melts() == [(0, "")]  # the scene on screen runs on while the holder is not finished
    finish(held)
    rig.tick()
    assert rig.melts() == [(0, ""), (1, "drip")]


def test_r18_none_comes_in_the_first_second_after_opening():
    rig = AmbientRig().open()
    rig.tick(0.5, track=1)
    finish(rig.holders.made[-1])
    rig.tick(0.25)
    assert rig.melts() == [(0, "")]  # 0.75 s after the Opening handed over
    rig.tick(0.25)
    assert rig.melts() == [(0, ""), (1, "drip")]  # 1.0 s


def test_r18_a_newer_step_during_a_melt_waits_it_out():
    rig = AmbientRig().open()
    rig.tick(track=1)
    rig.land(rig.holders.made[-1])  # the melt to step 1 is posted now
    assert rig.melts()[-1] == (1, "drip")
    rig.tick(0.5, track=2)
    finish(rig.holders.made[-1])
    rig.tick(0.25)
    assert rig.melts()[-1] == (1, "drip")  # 0.75 s into the melt: it is not cut
    rig.tick(0.25)
    assert rig.melts() == [(0, ""), (1, "drip"), (2, "stars")]


def test_r18_a_newer_step_replaces_an_older_one_and_only_the_newest_is_posted():
    rig = AmbientRig().open()
    rig.tick(track=1)
    rig.tick(track=2)
    older, newer = rig.holders.made
    assert older.cancelled and not newer.cancelled
    finish(older)  # a late finish of the dropped holder changes nothing
    rig.tick()
    assert rig.melts() == [(0, "")]
    rig.land(newer)
    assert rig.melts() == [(0, ""), (2, "stars")]
    assert rig.last.warm is newer


def test_r18_a_timed_step_replaces_a_pending_track_step():
    rig = AmbientRig().open()
    rig.tick(track=1)
    older = rig.holders.made[-1]
    newer = rig.next_step(720)
    assert older.cancelled and (newer.step, newer.name) == (2, "milk")


def test_r18_a_failed_warm_drops_the_step_the_scene_stays_and_the_next_step_works():
    rig = AmbientRig().open()
    rig.tick(track=1)
    broken = rig.holders.made[-1]
    fail(broken)
    for _ in range(3):
        rig.tick()
    assert not broken.ready
    assert rig.melts() == [(0, "")]
    assert (rig.last.step, rig.last.scene) == (0, "")
    healthy = rig.next_step(720)
    assert (healthy.step, healthy.name) == (2, "milk")
    assert rig.land(healthy).scene == "milk"


def test_r18_a_warm_that_never_finishes_blocks_nothing_and_the_next_step_or_a_screen_drops_it():
    rig = AmbientRig().open()
    rig.tick(track=1)
    stuck = rig.holders.made[-1]
    for _ in range(30):
        rig.tick()  # the loop ends: nothing waits for the holder
    assert not stuck.finished.is_set() and not stuck.cancelled
    assert rig.melts() == [(0, "")] and rig.last.step == 0
    rig.tick(track=2)
    again = rig.holders.made[-1]
    assert stuck.cancelled and not again.cancelled
    rig.press("select")
    assert again.cancelled


@pytest.mark.parametrize("leave", ["menu", "closing", "pause", "end", "travel", "sleep", "dial"])
def test_r18_leaving_ambient_for_any_state_cancels_and_clears_the_pending_step(leave):
    rig = AmbientRig(tour=leave == "travel").open()
    rig.tick(track=1)
    held = rig.holders.made[-1]
    assert not held.cancelled and rig.ctl.state == "ambient"
    if leave == "menu":
        rig.press("month")
    elif leave == "closing":
        rig.press("select")
    elif leave == "pause":
        rig.press("play_pause")
    elif leave == "end":
        rig.ctl.on_ended()
    elif leave == "travel":
        rig.ctl.on_ended()
    elif leave == "sleep":
        rig.ctl._sleep()  # the screen sleeps from Dial and Paused only; `_enter` is the same call from any state
    else:
        rig.turn("day")
    assert rig.ctl.state != "ambient"
    assert held.cancelled
    finish(held)
    for _ in range(3):
        rig.tick()
    assert rig.melts() == [(0, "")]  # nothing of it is posted afterwards


@pytest.mark.parametrize("leave", ["menu", "sleep"])
def test_r18_a_menu_and_sleep_return_to_the_same_scene_as_a_cut(leave):
    rig = AmbientRig().open()
    rig.tick(track=1)
    shown = rig.holders.made[-1]
    rig.land(shown)
    rig.tick(track=2)  # a newer step is pending when the screen goes
    pending = rig.holders.made[-1]
    rig.press("month") if leave == "menu" else rig.ctl._sleep()
    assert pending.cancelled
    made = len(rig.holders.made)
    rig.tick(track=5)  # the track changes meanwhile
    rig.press("month") if leave == "menu" else rig.press("select")
    assert rig.ctl.state == "ambient"
    if leave == "menu":
        back, knob = rig.renderer.posts[-1]
        assert knob
    else:
        back = [c for c in rig.renderer.calls if c[0] == "wake"][-1][1]
    assert isinstance(back, anim.Ambient)
    assert (back.step, back.scene, back.caption) == (1, "drip", False)
    assert back.warm is shown  # the cut shows the scene on screen, made before its first frame
    for _ in range(3):
        rig.tick()
    assert len(rig.holders.made) == made  # the tracks that changed meanwhile ask for no step


def test_r18_the_cut_back_from_a_menu_counts_as_a_melt_for_the_one_second_gap():
    rig = AmbientRig().open()
    rig.press("month")
    rig.press("month")
    rig.tick(0.5, track=1)
    finish(rig.holders.made[-1])
    rig.tick(0.25)
    assert rig.melts() == [(0, "")]
    rig.tick(0.25)
    assert rig.melts() == [(0, ""), (1, "drip")]


def test_r18_opening_ambient_again_starts_at_step_zero_scene_empty_and_numbers_from_one():
    rig = AmbientRig().open()
    rig.land(rig.next_step(900))
    assert rig.last.step == 1
    rig.press("select")
    rig.open()
    assert (rig.last.step, rig.last.scene, rig.last.warm) == (0, "", None)
    rig.tick(0.5, track=1)
    again = rig.holders.made[-1]
    assert again.step == 1  # counted again from one
    finish(again)
    rig.tick(0.25)
    assert rig.last.step == 0  # the first melt is 1.0 s after the hand-over at the earliest
    rig.tick(0.25)
    assert rig.last.step == 1


def test_r18_the_caption_starts_with_the_melt_and_lasts_seven_seconds():
    rig = AmbientRig().open()
    rig.tick(track=2)
    held = rig.holders.made[-1]
    for _ in range(3):
        rig.tick()
    assert not any(a.caption for a in rig.ambients())  # not at the track change
    finish(held)
    rig.tick()
    assert (rig.last.step, rig.last.caption) == (1, True)
    for _ in range(6):
        rig.tick()
        assert rig.last.caption
    rig.tick()
    assert not rig.last.caption  # 7 s after the melt


def test_r18_a_caption_already_up_runs_its_course_while_a_warm_is_pending():
    rig = AmbientRig().open()
    rig.tick(track=2)
    rig.land(rig.holders.made[-1])  # the caption is up from here for 7 s
    rig.tick()
    rig.tick(track=3)  # another step is asked for: its warm is pending
    assert not rig.holders.made[-1].finished.is_set()
    for _ in range(4):
        rig.tick()
        assert rig.last.caption and rig.last.step == 1
    rig.tick()
    assert not rig.last.caption and rig.last.step == 1  # 7 s after the melt, with the warm still pending


@pytest.mark.parametrize("warm", [True, False])
def test_r18_a_controller_can_be_made_with_and_without_a_warm_seam(warm):
    fields = ("_amb_step", "_amb_scene", "_amb_warm", "_amb_want", "_amb_count", "_amb_melt", "_amb_track", "_amb_last")
    seen = {}

    class Probe(states.Controller):
        def _enter(self, state):
            seen.setdefault("first", {f: hasattr(self, f) for f in fields})  # `_enter` reads the pending step
            super()._enter(state)

    values = types.SimpleNamespace(seen_dial_hint=True, visuals=True, ambient_delay_s=45, bands={})
    extra = {"warm_for": Holders([])} if warm else {}
    ctl = Probe(RecordingRenderer(), AppClock(), menu_lookup, values, today=lambda: datetime.date(2026, 5, 8),
                tapes_of=menu_tapes_of, **extra)
    assert seen["first"] == dict.fromkeys(fields, True)
    assert ctl.state == "boot"


def test_r18_without_a_warm_seam_the_melt_goes_at_once_and_closing_is_asked_before_it():
    rig = AmbientRig(warm=False).open()
    rig.tick(track=2)
    assert rig.holders.made == []
    posts = [i for i, e in enumerate(rig.events) if e[0] == "post" and e[1].step == 1]
    closing = [i for i, e in enumerate(rig.events) if e == ("pre", "closing")]
    assert len(posts) == 1 and closing and closing[0] < posts[0]  # in the same round, the way out first
    assert (rig.last.step, rig.last.scene, rig.last.warm) == (1, "stars", None)
    rig.tick(0.5, track=3)  # a newer step goes at once too: with no holder there is nothing to wait for
    assert (rig.last.step, rig.last.scene) == (2, "dvd")


# ---- the holder on the builder thread
@pytest.fixture
def builder():
    """A real builder; its thread is stopped and joined when the test ends, even when it fails."""
    made = prebuild.Builder(0)
    try:
        yield made
    finally:
        made.stop(LIMIT)
        assert not [t for t in threading.enumerate() if t.name == "ui-prebuild" and t.is_alive()]


class Made:
    """What a stand-in `warmed_scene` makes: it can be weakly referenced, and it has a frame."""

    def frame(self, t):
        return None


class Gate:
    """A stand-in `warmed_scene` that holds in its first call until the test lets it go, with a limit."""

    def __init__(self):
        self.entered, self.release = threading.Event(), threading.Event()
        self.refs, self.threads = [], []

    def __call__(self, show, step, name=None):
        made = Made()
        self.refs.append(weakref.ref(made))
        self.threads.append(threading.current_thread().name)
        self.entered.set()
        assert self.release.wait(LIMIT), "the build was never released"
        return made


def collected(ref):
    gc.collect()
    return ref() is None


def test_r18_a_holder_cancelled_before_its_build_makes_nothing(builder, monkeypatch):
    calls = []
    monkeypatch.setattr(anim, "warmed_scene", lambda *a, **k: calls.append(a) or Made())
    held = prebuild.SceneWarm(show_view("GratefulDead", DATE), 1, "drip")
    held.cancel()
    builder.queue(held)
    assert held.finished.wait(LIMIT)
    assert calls == [] and held.frames == {} and not held.ready and held.take() is None


def test_r18_a_holder_cancelled_during_its_build_keeps_no_scene(builder, monkeypatch):
    gate = Gate()
    monkeypatch.setattr(anim, "warmed_scene", gate)
    held = prebuild.SceneWarm(show_view("GratefulDead", DATE), 1, "drip")
    try:
        builder.queue(held)
        assert gate.entered.wait(LIMIT)
        held.cancel()
    finally:
        gate.release.set()
    assert held.finished.wait(LIMIT)
    assert gate.threads == ["ui-prebuild"]
    assert held.frames == {} and not held.ready and held.take() is None
    assert collected(gate.refs[0])  # no one holds the scene the build made


def test_r18_a_holder_cancelled_after_its_build_drops_the_scene(builder, monkeypatch):
    gate = Gate()
    gate.release.set()
    monkeypatch.setattr(anim, "warmed_scene", gate)
    held = prebuild.SceneWarm(show_view("GratefulDead", DATE), 1, "drip")
    builder.queue(held)
    assert held.finished.wait(LIMIT)
    assert held.ready and 0 in held.frames
    held.cancel()
    assert held.frames == {} and not held.ready and held.take() is None
    assert collected(gate.refs[0])


def test_r18_a_holder_not_cancelled_gives_its_scene_once(builder, monkeypatch):
    gate = Gate()
    gate.release.set()
    monkeypatch.setattr(anim, "warmed_scene", gate)
    held = prebuild.SceneWarm(show_view("GratefulDead", DATE), 1, "drip")
    assert held.take() is None  # not before it is finished
    builder.queue(held)
    assert held.finished.wait(LIMIT)
    scene = held.take()
    assert isinstance(scene, Made) and held.take() is None


def test_r18_a_failed_build_is_logged_once_with_the_kind_and_type_and_the_next_holder_builds(builder, monkeypatch, caplog):
    outcomes = iter([ValueError("a path /home/x"), Made()])

    def warmed(show, step, name=None):
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(anim, "warmed_scene", warmed)
    view = show_view("GratefulDead", DATE)
    broken, healthy = prebuild.SceneWarm(view, 1, "drip"), prebuild.SceneWarm(view, 2, "dvd")
    with caplog.at_level(logging.WARNING, logger=prebuild.LOG.name):
        builder.queue(broken)
        assert broken.finished.wait(LIMIT)
        builder.queue(healthy)
        assert healthy.finished.wait(LIMIT)
    lines = [r.getMessage() for r in caplog.records if "pre-build" in r.getMessage()]
    assert lines == ["pre-build of Ambient scene stopped: ValueError"]  # the type only: no path
    assert not broken.ready and broken.take() is None
    assert healthy.ready


def test_r18_a_failed_warm_through_the_real_builder_leaves_the_scene_and_the_next_step_works(builder, monkeypatch):
    names = []

    def warmed(show, step, name=None):
        names.append(name)
        if name == "stars":
            raise RuntimeError("no scene")
        return Made()

    monkeypatch.setattr(anim, "warmed_scene", warmed)
    rig = AmbientRig(builder=builder).open()
    rig.tick(track=2)  # "Dark Star": asks for `stars`, which fails
    broken = rig.holders.made[-1]
    assert broken.finished.wait(LIMIT) and not broken.ready
    for _ in range(3):
        rig.tick()
    assert rig.melts() == [(0, "")]
    rig.tick(track=3)  # the next step is "Four": `names[2]`
    healthy = rig.holders.made[-1]
    assert healthy.finished.wait(LIMIT) and healthy.ready
    rig.tick()
    assert rig.melts() == [(0, ""), (2, "dvd")]
    assert names == ["stars", "dvd"]


def test_r18_a_holder_queued_on_a_stopped_builder_never_finishes_and_blocks_nothing(builder, monkeypatch):
    monkeypatch.setattr(anim, "warmed_scene", lambda *a, **k: Made())
    first = prebuild.SceneWarm(show_view("GratefulDead", DATE), 1, "drip")
    builder.queue(first)  # starts the thread
    assert first.finished.wait(LIMIT)
    builder.stop(LIMIT)  # joins it
    rig = AmbientRig(builder=builder).open()
    rig.tick(track=1)
    stuck = rig.holders.made[-1]
    for _ in range(20):
        rig.tick()
    assert not stuck.finished.is_set()
    assert rig.melts() == [(0, "")]
    rig.tick(track=2)
    assert stuck.cancelled and not rig.holders.made[-1].finished.is_set()
    rig.press("select")
    assert rig.holders.made[-1].cancelled


# ---- the render thread
class SceneProbe:
    """A real scene that counts its `frame` calls; the first one can be made slow by `on_first`."""

    def __init__(self, real, on_first=None):
        self._real, self._on_first, self.calls = real, on_first, []

    def frame(self, t):
        first = not self.calls
        self.calls.append(t)
        if first and self._on_first is not None:
            self._on_first()
        return self._real.frame(t)

    def __getattr__(self, name):  # only reached for what the probe does not have
        return getattr(self._real, name)


def test_r17_a_slow_first_frame_runs_on_the_builder_thread_and_the_render_step_never_waits(
        make_panel, fake_clock, monkeypatch, capsys):
    tick = 0.05
    panel = make_panel()
    display = display_mod.Display(panel=panel, clock=fake_clock, psychedelic_row=False, bgr=False, brightness=0.8,
                                  light=sys.modules["gpiozero"].PWMLED(19))
    errors = []
    renderer = render_mod.Renderer(display, clock=fake_clock, fps_cap=20, on_slow_scene=lambda *a: None,
                                   on_error=lambda name, error: errors.append((name, error)))
    entered, release, threads = threading.Event(), threading.Event(), []

    def slow_first_frame():
        threads.append(threading.current_thread().name)
        if threads[-1] == "ui-prebuild":
            entered.set()
            assert release.wait(LIMIT), "the first frame was never released"
        else:
            fake_clock.advance(0.15)  # on any other thread the frame costs 150 ms of the fake clock and returns

    made = {}
    real_scene_for = screens.scene_for

    def scene_for(show, step=0, name=None):
        probe = SceneProbe(real_scene_for(show, step=step, name=name), slow_first_frame if name == "milk" else None)
        made[step] = probe
        return probe

    monkeypatch.setattr(screens, "scene_for", scene_for)
    view = show_view("GratefulDead", DATE)
    pool = types.SimpleNamespace(builder=prebuild.Builder(0))
    longest_fake = longest_real = 0.0

    def drawn_step():
        nonlocal longest_fake, longest_real
        fake_clock.advance(tick)
        before, real_before = fake_clock(), time.perf_counter()
        renderer.step()
        longest_fake = max(longest_fake, fake_clock() - before)
        longest_real = max(longest_real, time.perf_counter() - real_before)

    try:
        renderer.post(anim.Ambient(view, 0))
        for _ in range(3):
            drawn_step()
        old = made[0]
        held = app_mod.App.warm_scene(pool, view, 1, "milk")
        assert entered.wait(LIMIT)  # the first frame of the new scene is in hand on the builder thread
        before = len(old.calls)
        for _ in range(3):  # 150 ms of ticks while it is held
            drawn_step()
        assert not held.finished.is_set()
        assert len(old.calls) - before >= 3
        release.set()
        assert held.finished.wait(LIMIT) and held.ready
        at_post = len(old.calls)
        renderer.post(anim.Ambient(view, 1, False, "milk", held))
        for _ in range(30):
            drawn_step()
        assert len(old.calls) - at_post == 20  # the old scene took part in the 20 frames of the melt, and no more
        assert len(made[1].calls) >= 1 + 20
    finally:
        release.set()
        pool.builder.stop(LIMIT)
    assert threads == ["ui-prebuild"]  # the frame ran there, and nowhere else
    assert errors == []
    assert longest_fake <= tick, longest_fake
    with capsys.disabled():
        print(f"\nlongest render step: {longest_fake * 1000:.1f} ms on the fake clock, "
              f"{longest_real * 1000:.1f} ms on the Mac's real clock")
