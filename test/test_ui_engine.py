"""Tests for the timemachine.ui engine: packaging, fonts, theme, scenes and records.

The golden data it compares with is in test/fixtures/; nothing here reads plans/.
"""
import ast
import colorsys
import copy
import functools
import hashlib
import io
import json
import lzma
import platform
import random
import re
import subprocess
import sys
import types
from pathlib import Path

import numpy as np
import PIL
import pytest
from PIL import Image

from timemachine.ui import records, scenes, theme, viz

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "test" / "fixtures" / "ui_engine_golden.npz.xz"
FIXTURE_LIMIT = 500_000
PLAIN_FRAMES = ("kaleido", "nonagon")  # stored as plain arrays, the others as differences
SHOW_COLLECTION = {"gd": "GratefulDead", "osees": "Osees"}
FONT_FILES = [
    "LeagueGothic-Regular.ttf",
    "Inter-Bold.otf",
    "Inter-SemiBold.otf",
    "Inter-Medium.otf",
]
LICENSE_FILES = ["Inter-OFL.txt", "LeagueGothic-OFL.txt"]


def _setup_kwargs():
    """Read the keyword arguments of the setup() call in setup.py without running it."""
    tree = ast.parse((ROOT / "setup.py").read_text())
    for node in ast.walk(tree):
        is_setup = isinstance(node, ast.Call) and getattr(node.func, "id", None) == "setup"
        if is_setup:
            # version= is a variable, so only the literal arguments are evaluated.
            literal = {}
            for kw in node.keywords:
                try:
                    literal[kw.arg] = ast.literal_eval(kw.value)
                except ValueError:
                    continue
            return literal
    raise AssertionError("no setup() call in setup.py")


def test_packaging():
    kwargs = _setup_kwargs()
    assert "timemachine.ui" in kwargs["packages"]
    assert kwargs["package_dir"]["timemachine.ui"] == "timemachine/ui"
    assert "numpy" in kwargs["install_requires"]
    data = kwargs["package_data"]["timemachine"]
    wanted = [f"fonts/{name}" for name in FONT_FILES] + [f"fonts/licenses/{name}" for name in LICENSE_FILES]
    for entry in wanted:
        assert entry in data
    for entry in data:
        if entry.startswith("fonts/"):
            assert (ROOT / "timemachine" / entry).is_file(), entry
    requirements = (ROOT / "requirements.txt").read_text().split()
    assert "numpy" in requirements


# --- shared helpers: the golden data and the parity failure message ---------------------------


class Golden:
    """The golden data, read once from the fixture. The arrays are read-only: tests only look at them."""

    def __init__(self, raw):
        npz = np.load(io.BytesIO(lzma.decompress(raw)), allow_pickle=False)
        self.arrays = {}
        for name in npz.files:
            a = npz[name]
            a.flags.writeable = False
            self.arrays[name] = a
        self.meta = json.loads(bytes(self.arrays["meta"]).decode())

    def array(self, name):
        """A stored array by its name in the fixture."""
        return self.arrays[name]

    def frame(self, scene, show, tag):
        """A stored index frame, with the row and column differences of the compressed ones undone."""
        a = self.arrays[f"frame__{scene}__{show}__{tag}"]
        if scene in PLAIN_FRAMES:
            return a
        return np.cumsum(np.cumsum(a, axis=-2, dtype=np.uint8), axis=-1, dtype=np.uint8)


@functools.lru_cache(maxsize=None)
def golden():
    """The one shared Golden of this test run."""
    return Golden(FIXTURE.read_bytes())


def running_versions():
    """Versions of the interpreter and libraries running the tests, in the shape the fixture stores."""
    return {"python": platform.python_version(), "numpy": np.__version__, "pillow": PIL.__version__}


def parity_message(scene, show, t, detail=""):
    """The failure text of a parity test: what differs, and the stored and running versions."""
    text = f"parity failure: scene={scene} show={show} t={t}"
    if detail:
        text += f" ({detail})"
    return f"{text}; stored versions {golden().meta['versions']}, running versions {running_versions()}"


def stored_palette(show):
    """The band palette of a stored show, as tuples, from the fixture's own band table."""
    return [tuple(c) for c in golden().meta["bands"][SHOW_COLLECTION[show]][2]]


# --- fixture ----------------------------------------------------------------------------------


def test_fixture_size():
    assert FIXTURE.stat().st_size < FIXTURE_LIMIT
    assert set(golden().meta["versions"]) == {"python", "numpy", "pillow"}


# --- package ----------------------------------------------------------------------------------


def test_init_is_docstring_only():
    tree = ast.parse((ROOT / "timemachine" / "ui" / "__init__.py").read_text())
    assert len(tree.body) == 1
    doc = ast.get_docstring(tree)
    assert doc
    for word in ("viz.py", "theme.py", "scenes.py", "records.py", "docs/UI.md"):
        assert word in doc


def test_scene_has_no_fog():
    # fog() tests for the attribute; only Tunnel may have it.
    assert not hasattr(viz.Scene, "fog")


# --- Rand -------------------------------------------------------------------------------------


class FixedRand(viz.Rand):
    """A Rand that returns chosen raw values, to reach the ends of a range."""

    def __init__(self, values):
        super().__init__(1)
        self.values = iter(values)

    def _next(self):
        return next(self.values)


def test_rand_known_values():
    rand = viz.Rand(1)
    assert [rand._next() for _ in range(4)] == [270369, 67634689, 2647435461, 307599695]


def test_rand_known_values__seed_zero_is_one():
    zero = viz.Rand(0)
    one = viz.Rand(1)
    assert zero.s == 1
    assert [zero._next() for _ in range(4)] == [one._next() for _ in range(4)]


def test_rand_known_values__seed_masked_to_32_bits():
    assert viz.Rand(2**32 + 5).s == 5


def test_rand_known_values__integers_ends():
    top = 2**32 - 1
    rand = FixedRand([0, top, 3, 4])
    # n % (b - a) is 0 and 3 for a = 5, b = 9: both ends of the range.
    assert [rand.integers(5, 9) for _ in range(4)] == [5, 8, 8, 5]


def test_rand_known_values__integers_cover_range():
    rand = viz.Rand(7)
    seen = {rand.integers(3, 7) for _ in range(1000)}
    assert seen == {3, 4, 5, 6}


def test_rand_known_values__choice_ends():
    rand = FixedRand([0, 2, 3])
    items = ["a", "b", "c"]
    assert [rand.choice(items) for _ in range(3)] == ["a", "c", "a"]
    assert viz.Rand(5).choice(["only"]) == "only"


def test_rand_known_values__uniform_ends():
    rand = FixedRand([0, 2**32 - 1])
    assert rand.uniform(2.0, 4.0) == 2.0
    top = rand.uniform(2.0, 4.0)
    assert 3.99 < top < 4.0


def test_rand_known_values__uniform_array():
    values = viz.Rand(3).uniform(0, 1, 5)
    assert isinstance(values, np.ndarray)
    assert values.shape == (5,)
    assert values.dtype == np.float64
    again = viz.Rand(3)
    assert [again.uniform(0, 1) for _ in range(5)] == values.tolist()


# --- small engine helpers ---------------------------------------------------------------------


def test_u8_phase_time_phase():
    assert viz.u8(np.array([-1.0, 255.5, 256.0, 0.4])).tolist() == [255, 0, 0, 0]
    assert viz.phase(np.array([viz.TAU / 4])).tolist() == [64]
    assert viz.time_phase(1.0, viz.TAU) == 256 & 255
    # int() cuts toward zero: -40.7 becomes -40, so the phase is 216 and not 215.
    assert viz.time_phase(-1.0, 1.0) == 216


def test_u8_phase_time_phase__multiplies_before_dividing():
    # Each value sits within one rounding step of a .5: a * 256 / TAU gives 5.499999999999999 and 14.5, which round
    # to 5 and 14, while a * (256 / TAU) gives 5.5 and 14.500000000000002, which would round to 6 and 15.
    assert viz.phase(np.array([0.1349903093339364, 0.35588354278946877])).tolist() == [5, 14]


def test_geom_shapes_and_types():
    full = viz.Geom()
    assert full.x.shape == (128, 160)
    for table in (full.x, full.y, full.r, full.th):
        assert table.dtype == np.float32
    square = viz.Geom.square(200)
    assert square.R == 200 / 2.6
    assert square.th.shape == (200, 200)
    off = viz.Geom(96, 72, cx=10)
    assert off.x.shape == (72, 96)


def test_bayer_map_offsets_y_before_x():
    assert viz.bayer_map(2, 2, 1, 0)[0].tolist() == [12, 4]
    assert viz.bayer_map(2, 2, 0, 1)[0].tolist() == [8, 2]
    assert viz.bayer_map(2, 2, 4, 4).tolist() == viz.bayer_map(2, 2).tolist()


# --- palettes and panel conversion ------------------------------------------------------------

STYLES = {
    "smooth": viz.Palette.smooth,
    "bands72": viz.Palette.bands,
    "bands78": lambda c: viz.Palette.bands(c, plateau=0.78),
    "sunburst6": lambda c: viz.Palette.bands([c[0], c[3], c[1], c[3], c[2], c[3]], plateau=0.7),
    "glow": viz.Palette.glow,
}


@pytest.mark.parametrize("show", sorted(SHOW_COLLECTION))
@pytest.mark.parametrize("style", sorted(STYLES))
def test_parity_luts(show, style):
    palette = STYLES[style](stored_palette(show))
    stored565 = golden().array(f"lut565__{show}__{style}")
    stored888 = golden().array(f"lut888__{show}__{style}")
    assert palette.lut565.dtype == stored565.dtype == np.dtype(">u2")
    assert np.array_equal(palette.lut565, stored565), parity_message(f"lut565 {style}", show, "-")
    assert palette.lut888.dtype == stored888.dtype
    assert np.array_equal(palette.lut888, stored888), parity_message(f"lut888 {style}", show, "-")


@pytest.mark.parametrize("show", sorted(SHOW_COLLECTION))
def test_parity_to_panel(show):
    playing = Image.fromarray(np.array(golden().array(f"playing__{show}")))
    at_origin = np.asarray(viz.to_panel(playing))
    stored_origin = golden().array(f"to_panel__{show}__x0y0")
    assert np.array_equal(at_origin, stored_origin), parity_message("to_panel", show, "x0=0 y0=0")
    # x is the first offset of to_panel; 3 and 1 differ, so a swap shows.
    shifted = np.asarray(viz.to_panel(playing, 3, 1))
    stored_shifted = golden().array(f"to_panel__{show}__x3y1")
    assert np.array_equal(shifted, stored_shifted), parity_message("to_panel", show, "x0=3 y0=1")
    swapped = np.asarray(viz.to_panel(playing, 1, 3))
    assert not np.array_equal(swapped, shifted)


@pytest.mark.parametrize("show", sorted(SHOW_COLLECTION))
def test_parity_to_panel__rgb_to_panel(show):
    playing = np.array(golden().array(f"playing__{show}"))
    # y is the first offset of rgb_to_panel, the other way round from to_panel.
    out = viz.rgb_to_panel(playing, y0=1, x0=3)
    assert out.dtype == np.uint8
    stored = golden().meta["digests"]["rgb_to_panel_y1x3"][show]
    running = hashlib.sha256(np.ascontiguousarray(out).tobytes()).hexdigest()
    assert running == stored, parity_message("rgb_to_panel", show, "y0=1 x0=3")


def test_parity_to_panel__white_rounds_differently():
    white = Image.new("RGB", (8, 8), (255, 255, 255))
    through_to_panel = np.asarray(viz.to_panel(white))
    assert set(np.unique(through_to_panel[..., 0])) == {246, 255}
    assert set(np.unique(through_to_panel[..., 1])) == {255}
    assert set(np.unique(through_to_panel[..., 2])) == {246, 255}
    through_rgb = viz.rgb_to_panel(np.full((8, 8, 3), 255, np.uint8))
    assert set(np.unique(through_rgb)) == {255}


# --- band, year range, overrides --------------------------------------------------------------


def as_plain(band_value):
    """A band() result as the JSON shape of the fixture: lists, not tuples."""
    name, accent, palette = band_value
    return [name, list(accent), [list(c) for c in palette]]


def test_parity_band():
    stored = golden().meta["bands"]
    assert len(stored) == 11
    for collection, expected in stored.items():
        if collection in CHANGED_BANDS:
            assert expected != CHANGED_BANDS[collection]  # the fixture still holds the old look
            expected = CHANGED_BANDS[collection]
        assert as_plain(theme.band(collection)) == expected, parity_message("band", collection, "-")


def test_known_names_from_table():
    assert len(theme.BANDS) == 8
    for collection, (name, accent, palette, years) in theme.BANDS.items():
        assert theme.band(collection) == (name, accent, palette)
        assert theme.year_range(collection) == years
    assert theme.fmt_date(5, 8, 1977) == "MAY 8 1977"
    assert theme.NEUTRAL[0] == theme.AMBER


def test_known_names_from_table__unknown_band_year_range():
    assert theme.year_range("Osees") is None


def hue_degrees(color):
    """The hue of an RGB tuple, in degrees."""
    return colorsys.rgb_to_hsv(*(c / 255 for c in color))[0] * 360


def test_unknown_hue_avoids_amber():
    # One generated name for each of the 360 starting hues.
    by_hue = {}
    index = 0
    while len(by_hue) < 360:
        by_hue.setdefault(viz.seed(f"Band{index}") % 360, f"Band{index}")
        index += 1
        assert index < 200_000, "not every starting hue was reached"
    assert 36.5 < hue_degrees(theme.AMBER) < 57.5
    for hue, name in by_hue.items():
        degrees = hue_degrees(theme.band(name)[1])
        assert not 36.5 <= degrees <= 57.5, f"{name} starts at {hue} and ends at {degrees}"


def test_unknown_hue_avoids_amber__little_feat_moves_clear():
    assert viz.seed("LittleFeat") % 360 == 46
    assert 74 < hue_degrees(theme.band("LittleFeat")[1]) < 75.5


def test_unknown_band_names():
    # A space goes before each capital after the first character; the first character is left alone.
    assert theme.band("X")[0] == "X"
    assert theme.band("ABC")[0] == "A B C"
    assert theme.band("grateful")[0] == "grateful"
    assert theme.band("TheStringCheeseIncident")[0] == "The String Cheese Incident"
    assert len(theme.band("x")[2]) == 4


OVERRIDES = {
    "GratefulDead": {
        "name": "The Dead",
        "accent": [1, 2, 3],
        "palette": [[1, 1, 1], [2, 2, 2], [3, 3, 3], [4, 4, 4]],
        "scenes": ["plasma"],
        "years": [1970, 1972],
    },
    "Phish": {"name": "Fish"},
    "Osees": {"accent": [9, 8, 7], "years": [2000, 2020]},
    "LittleFeat": {"name": "", "accent": None, "palette": [], "years": []},
}


def test_overrides_win__band_and_year_range():
    overrides = copy.deepcopy(OVERRIDES)
    bands_before = copy.deepcopy(theme.BANDS)
    name, accent, palette = theme.band("GratefulDead", overrides)
    assert name == "The Dead"
    assert accent == (1, 2, 3)
    assert palette == [(1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 4, 4)]
    assert all(isinstance(c, tuple) for c in palette)
    assert theme.year_range("GratefulDead", overrides) == (1970, 1972)
    # A field left out keeps its table value.
    assert theme.band("Phish", overrides) == ("Fish",) + theme.band("Phish")[1:]
    assert theme.year_range("Phish", overrides) == theme.BANDS["Phish"][3]
    # A band with no entry is untouched.
    assert theme.band("BillyStrings", overrides) == theme.band("BillyStrings")
    # The mapping and the table are never changed.
    assert overrides == OVERRIDES
    assert theme.BANDS == bands_before


def test_overrides_win__unknown_band_accent_only():
    overrides = copy.deepcopy(OVERRIDES)
    plain = theme.band("Osees")
    name, accent, palette = theme.band("Osees", overrides)
    assert accent == (9, 8, 7)
    assert isinstance(accent, tuple)
    assert (name, palette) == (plain[0], plain[2])
    assert theme.year_range("Osees", overrides) == (2000, 2020)
    assert overrides == OVERRIDES


def test_overrides_win__empty_and_none_fields_keep_normal_value():
    overrides = copy.deepcopy(OVERRIDES)
    assert theme.band("LittleFeat", overrides) == theme.band("LittleFeat")
    assert theme.year_range("LittleFeat", overrides) is None
    assert theme.band("GratefulDead", {}) == theme.band("GratefulDead")
    assert theme.band("GratefulDead", {"GratefulDead": {}}) == theme.band("GratefulDead")


# --- fonts ------------------------------------------------------------------------------------


def test_fonts_load():
    assert Path(theme.FONTS_DIR) == ROOT / "timemachine" / "fonts"
    assert theme.DISPLAY(23).getname()[0] == "League Gothic"
    expected = {"Bold": "Inter", "SemiBold": "Inter SemiBold", "Medium": "Inter Medium"}
    for weight, family in expected.items():
        assert theme.TEXT(12, weight).getname()[0] == family
    assert theme.TEXT(12).getname()[0] == "Inter SemiBold"
    assert theme.LABEL().getname()[0] == "Inter"


def test_fonts_load__same_arguments_same_object():
    assert theme.DISPLAY(23) is theme.DISPLAY(23)
    assert theme.TEXT(12) is theme.TEXT(12, "SemiBold")
    assert theme.TEXT(12) is not theme.TEXT(13)
    assert theme.LABEL() is theme.TEXT(11, "Bold")


def test_fonts_load__missing_weight_or_file_raises(tmp_path, monkeypatch):
    with pytest.raises(OSError):
        theme.TEXT(12, "Black")
    monkeypatch.setattr(theme, "_fonts", {})
    monkeypatch.setattr(theme, "FONTS_DIR", str(tmp_path))
    with pytest.raises(OSError):
        theme.DISPLAY(10)


# --- scenes: helpers --------------------------------------------------------------------------

SCENE_NAMES = list(scenes.SCENES)
# The golden data holds only these scenes, so the golden and digest tests run over them and nothing later joins in.
SHIPPED_NAMES = ["swirl", "sunburst", "plasma", "oil", "kaleido", "nonagon", "ripple", "tunnel", "trails"]
ALL_NAMES = SHIPPED_NAMES + [
    "liquid", "milk", "scope", "stars", "fire", "drip", "storm", "aurora", "dvd",
    "lino", "rings", "scales", "fuzz", "tiedye", "roses", "flash", "strings", "infinity", "fuse",
]
# Scene lists as written in the design's tables, for the bands and the general list that changed.
GENERAL_LIST = [
    "swirl", "sunburst", "plasma", "oil", "kaleido", "ripple", "tunnel", "trails",
    "liquid", "milk", "scope", "stars", "fire", "drip", "storm", "aurora", "dvd",
]
DEAD_LIST = ["tiedye", "roses", "storm", "liquid", "swirl", "trails", "drip", "dvd"]
PHISH_LIST = ["rings", "lino", "liquid", "aurora", "plasma", "stars", "drip", "dvd"]
CHANGED_LISTS = {
    "GratefulDead": DEAD_LIST,
    "KingGizzardAndTheLizardWizard": ["nonagon", "scales", "fuzz", "storm", "fire", "tunnel", "infinity", "milk", "dvd"],
    "Phish": PHISH_LIST,
    "BillyStrings": ["flash", "sunburst", "strings", "liquid", "trails", "scope", "dvd"],
    "WidespreadPanic": ["fuse", "liquid", "fire", "plasma", "drip", "sunburst", "aurora", "dvd"],
    "LittleFeat": GENERAL_LIST,
    "Osees": GENERAL_LIST,
    "TheStringCheeseIncident": GENERAL_LIST,
}
# The home scene of the fixture's three dates for each changed band: the seed picks among the names that are not in
# scenes.NOT_HOME. Worked out with viz.seed from the lists above, not read back from show_scenes.
CHANGED_HOMES = {
    "BillyStrings": {"0-0-0": "sunburst", "5-8-1977": "liquid", "9-14-2024": "flash"},
    "GratefulDead": {"0-0-0": "swirl", "5-8-1977": "tiedye", "9-14-2024": "roses"},
    "KingGizzardAndTheLizardWizard": {"0-0-0": "tunnel", "5-8-1977": "tunnel", "9-14-2024": "fuzz"},
    "LittleFeat": {"0-0-0": "kaleido", "5-8-1977": "kaleido", "9-14-2024": "trails"},
    "Osees": {"0-0-0": "sunburst", "5-8-1977": "milk", "9-14-2024": "swirl"},
    "Phish": {"0-0-0": "lino", "5-8-1977": "liquid", "9-14-2024": "liquid"},
    "TheStringCheeseIncident": {"0-0-0": "oil", "5-8-1977": "oil", "9-14-2024": "tunnel"},
    "WidespreadPanic": {"0-0-0": "liquid", "5-8-1977": "liquid", "9-14-2024": "plasma"},
}
# The two fixture shows, which changed their lists: Dead on 5/8/1977 and Osees on 6/2/2019.
FIXTURE_HOMES = {"gd": "tiedye", "osees": "milk"}
# Billy Strings and Widespread Panic as the table now has them; every other band is still as the fixture stored it.
CHANGED_BANDS = {
    "BillyStrings": ["Billy Strings", [242, 84, 48], [[214, 44, 40], [236, 176, 44], [40, 130, 112], [22, 16, 20]]],
    "WidespreadPanic": ["Widespread Panic", [255, 104, 40], [[255, 150, 30], [204, 62, 28], [250, 225, 180], [6, 44, 54]]],
}
TIMES = {"t0": 0.0, "t1": 1.0, "t7p3": 7.3}
CURVE_TIMES = {"t0": 0.0, "t7p3": 7.3, "t1234p5": 1234.5}
SEQ_A = [0, 1.0, 7.3]
SEQ_B = [7.3, 7.35, 7.4, 7.6, 2.0, 30.0]
SIZES = {"full": viz.Geom, "sq200": lambda: viz.Geom.square(200)}
DATES = {"gd": (5, 8, 1977), "osees": (6, 2, 2019)}


def make_show_scene(name, show, geom=None, track=0):
    """A fresh scene of a stored show, built the way the fixture's generator builds it."""
    collection = golden().meta["shows"][show]["collection"]
    return viz.make_scene(name, collection, DATES[show], stored_palette(show), track, geom)


def digest(a):
    """SHA-256 of an array's bytes in C order."""
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def stored_digest(group, key, show=None):
    """A digest from the fixture; `key` is "<scene>|<show>" unless `show` is given for a group keyed by show."""
    digests = golden().meta["digests"][group]
    return digests[key] if show is None else digests[key][show]


def rotated(names, home):
    """A scene list turned so that `home` leads, the rest following in order."""
    i = names.index(home)
    return names[i:] + names[:i]


def test_shows_stored_in_fixture_match_test_dates():
    for show, meta in golden().meta["shows"].items():
        assert tuple(meta["date"]) == DATES[show]


# --- parity: index frames ---------------------------------------------------------------------


@pytest.mark.parametrize("tag", sorted(TIMES))
@pytest.mark.parametrize("show", sorted(DATES))
@pytest.mark.parametrize("name", SHIPPED_NAMES)
def test_parity_frames(name, show, tag):
    frame = make_show_scene(name, show).frame(TIMES[tag])
    stored = golden().frame(name, show, tag)
    assert frame.dtype == np.uint8
    assert frame.shape == stored.shape == (128, 160)
    if not np.array_equal(frame, stored):
        wrong = np.argwhere(frame != stored)
        first = tuple(int(i) for i in wrong[0])
        detail = f"{len(wrong)} pixels differ, first at (row, col) {first}"
        pytest.fail(parity_message(name, show, TIMES[tag], detail))


def test_parity_frames__scene_table_order():
    assert SCENE_NAMES == ALL_NAMES
    assert len(set(SCENE_NAMES)) == 28
    for name, cls in scenes.SCENES.items():
        assert cls.name == name


# --- parity: Trails and its call history ------------------------------------------------------


@pytest.mark.parametrize("show", sorted(DATES))
def test_parity_trails_sequences__ascending_calls(show):
    scene = make_show_scene("trails", show)  # one kept scene: Trails depends on the calls before
    running = [digest(scene.frame(t)) for t in SEQ_A]
    assert running == stored_digest("trails_seq_a", f"trails|{show}"), parity_message("trails", show, SEQ_A)


@pytest.mark.parametrize("show", sorted(DATES))
def test_parity_trails_sequences__rewind_and_jump(show):
    # 7.3 -> 7.35 -> 7.4 -> 7.6 steps in ticks, 2.0 goes backwards and 30.0 jumps more than 5 s.
    scene = make_show_scene("trails", show)
    running = [digest(scene.frame(t)) for t in SEQ_B]
    assert running == stored_digest("trails_seq_b", f"trails|{show}"), parity_message("trails", show, SEQ_B)


def test_parity_trails_sequences__curve_points():
    exact = np.__version__ == golden().meta["versions"]["numpy"]
    for size, geom in SIZES.items():
        for tag, t in CURVE_TIMES.items():
            points = make_show_scene("trails", "gd", geom())._curve(t)
            assert isinstance(points, list)
            assert len(points) == 120
            assert all(type(x) is float and type(y) is float for x, y in points)
            running = np.array(points, np.float64)
            stored = golden().array(f"curve__{size}__{tag}")
            assert running.shape == stored.shape == (120, 2)
            where = parity_message("trails curve", "gd", t, f"size {size}")
            if exact:
                assert np.array_equal(running, stored), where
            else:
                # Another numpy may round the last bit of sin and cos differently.
                assert np.max(np.abs(running - stored)) <= 1e-9, where


def test_parity_trails_sequences__same_t_twice():
    scene = make_show_scene("trails", "gd")
    first = scene.frame(7.3).copy()
    ticks = scene.tick
    second = scene.frame(7.3)
    assert np.array_equal(first, second)
    assert scene.tick == ticks


def test_parity_trails_sequences__tick_tolerance():
    # Less than one 0.05 s tick later nothing steps; within 1e-6 s short of a tick it still steps.
    early = make_show_scene("trails", "gd")
    early.frame(7.3)
    held = early.frame(7.3 + 0.04).copy()
    assert np.array_equal(held, early.frame(7.3))
    on_time = make_show_scene("trails", "gd")
    on_time.frame(7.3)
    stepped = on_time.frame(7.35).copy()
    close = make_show_scene("trails", "gd")
    close.frame(7.3)
    assert np.array_equal(close.frame(7.35 - 5e-7), stepped)
    assert not np.array_equal(stepped, held)


def test_parity_trails_sequences__restart_depends_only_on_t():
    # After a rewind or a jump the trail starts again 2.5 s back, as a fresh scene does.
    for later in (2.0, 30.0):
        used = make_show_scene("trails", "gd")
        used.frame(7.3)
        again = used.frame(later).copy()
        assert np.array_equal(again, make_show_scene("trails", "gd").frame(later))


def test_parity_trails_sequences__jump_limit_is_five_seconds():
    # A call 4.5 s after the last keeps the trail, so it equals stepping on by small calls; a call 5.5 s after it
    # starts the trail again 2.5 s back, as a fresh scene does. The tick count tells them apart whatever the pixels
    # hold: the first call restarts at 2.5 s back (50 ticks), a continued trail adds 4.5 s (90 more), a restart is 50.
    stepped = make_show_scene("trails", "gd")
    stepped.frame(7.3)
    assert stepped.tick == 50
    for i in range(1, 90):
        stepped.frame(7.3 + 0.05 * i)
    assert stepped.tick == 139
    continued = stepped.frame(11.8).copy()
    assert stepped.tick == 140
    jumped = make_show_scene("trails", "gd")
    jumped.frame(7.3)
    assert np.array_equal(jumped.frame(11.8), continued)
    assert jumped.tick == 140
    far = make_show_scene("trails", "gd")
    far.frame(7.3)
    assert np.array_equal(far.frame(12.8), make_show_scene("trails", "gd").frame(12.8))
    assert far.tick == 50


def test_parity_trails_sequences__buffers_made_after_random_draws():
    # The tables hold the same values however the buffers are used, and they come from setup().
    scene = make_show_scene("trails", "gd")
    assert scene.angle.shape == (120,)
    assert np.array_equal(scene.petal_angle, scene.petals * scene.angle)
    assert np.array_equal(scene.inner_angle, scene.inner * scene.angle)
    before = scene.angle.copy()
    scene._curve(3.0)
    assert np.array_equal(scene.angle, before)


# --- parity: show_scenes, texture, digests ----------------------------------------------------


def test_parity_show_scenes():
    stored = golden().meta["show_scenes"]
    assert len(stored) == 11
    for collection, by_date in stored.items():
        assert len(by_date) == 3
        for key, expected in by_date.items():
            if collection in CHANGED_LISTS:
                # The list changed and the home is drawn from fewer names: the stored order no longer applies.
                expected = rotated(CHANGED_LISTS[collection], CHANGED_HOMES[collection][key])
            date = tuple(int(part) for part in key.split("-"))
            running = viz.show_scenes(collection, date)
            assert running == expected, parity_message("show_scenes", collection, key)
    unchanged = set(stored) - set(CHANGED_LISTS)
    assert unchanged == {"DarkStarOrchestra", "DeadAndCompany", "JoeRussosAlmostDead"}


def test_parity_show_scenes__shows_of_the_fixture():
    lists = {"gd": DEAD_LIST, "osees": GENERAL_LIST}
    for show, meta in golden().meta["shows"].items():
        running = viz.show_scenes(meta["collection"], tuple(meta["date"]))
        assert running == rotated(lists[show], FIXTURE_HOMES[show]), parity_message("show_scenes", show, "-")
        assert isinstance(running, list)


@pytest.mark.parametrize("show", sorted(DATES))
def test_parity_texture(show):
    meta = golden().meta["shows"][show]
    home = meta["scenes"][0]
    image = viz.texture(home, meta["collection"], tuple(meta["date"]), stored_palette(show))
    running = np.asarray(image.convert("RGB"))
    stored = golden().array(f"texture__{show}")
    assert running.shape == stored.shape == (200, 200, 3)
    # Only a different Pillow release may move a level, and by one at most.
    same_pillow = PIL.__version__ == golden().meta["versions"]["pillow"]
    worst = int(np.max(np.abs(running.astype(int) - stored.astype(int))))
    assert worst <= (0 if same_pillow else 1), parity_message("texture", show, 0.0, f"largest difference {worst}")


@pytest.mark.parametrize("show", sorted(DATES))
@pytest.mark.parametrize("name", SHIPPED_NAMES)
def test_parity_digests__frames_and_panels(name, show):
    key = f"{name}|{show}"
    square = make_show_scene(name, show, viz.Geom.square(200)).frame(7.3)
    assert digest(square) == stored_digest("frame200_t7p3", key), parity_message(name, show, 7.3, "200x200")
    scene = make_show_scene(name, show)
    idx = scene.frame(7.3).copy()
    for rotation in (90, 270):
        data = viz.to_panel_bytes(scene, idx, rotation)
        running = hashlib.sha256(data).hexdigest()
        where = parity_message(name, show, 7.3, f"panel {rotation}")
        assert running == stored_digest(f"panel{rotation}_t7p3", key), where
    rgb = viz.to_rgb(scene, idx, 1, 3)
    assert digest(rgb) == stored_digest("rgb_y1x3_t7p3", key), parity_message(name, show, 7.3, "to_rgb y0=1 x0=3")
    track = make_show_scene(name, show, track=3).frame(7.3)
    assert digest(track) == stored_digest("track3_t7p3", key), parity_message(name, show, 7.3, "track 3")


@pytest.mark.parametrize("show", sorted(DATES))
def test_parity_digests__fog(show):
    stored_rgb = golden().meta["digests"]["smooth_rgb_t1"]
    stored_fog = golden().meta["digests"]["fog_t1"]
    for name in ("tunnel", "swirl"):
        scene = make_show_scene(name, show)
        rgb = viz.smooth_rgb(scene, scene.frame(1.0))
        fogged = viz.fog(scene, rgb)
        key = f"{name}|{show}"
        assert digest(rgb.astype(np.float32)) == stored_rgb[key], parity_message(name, show, 1.0, "smooth_rgb")
        assert digest(fogged.astype(np.float32)) == stored_fog[key], parity_message(name, show, 1.0, "fog")
        if name == "swirl":
            assert fogged is rgb  # no fog table: the input comes back unchanged
        else:
            assert fogged is not rgb
            assert not np.array_equal(fogged, rgb)
    for size, geom in (("full", None), ("sq200", viz.Geom.square(200))):
        table = make_show_scene("tunnel", show, geom).fog
        running = digest(table.astype(np.float32))
        assert running == stored_digest("fog_table", f"{size}|{show}"), parity_message("tunnel", show, 0, f"fog {size}")


def test_parity_digests__only_tunnel_has_fog():
    for name in SCENE_NAMES:
        assert hasattr(make_show_scene(name, "gd"), "fog") == (name == "tunnel")


def test_parity_digests__fog_table_range():
    table = make_show_scene("tunnel", "gd").fog
    assert float(table.min()) == 0.0
    assert float(table.max()) == 1.0
    assert table[64, 80] == 1.0  # at the centre, 1; beyond r = 0.26, 0
    assert table[0, 0] == 0.0


# --- determinism, shapes, panel bytes ---------------------------------------------------------


def test_deterministic__show_scenes_and_make_scene_repeat():
    first = viz.show_scenes("Osees", (6, 2, 2019))
    frame = viz.make_scene("swirl", "Osees", (6, 2, 2019), theme.band("Osees")[2]).frame(2.0).copy()
    # Other random streams in between must not matter: no global state is shared.
    random.seed(99)
    random.random()
    np.random.default_rng(5).random(10)
    viz.Rand(77).uniform(0, 1, 5)
    viz.make_scene("plasma", "Phish", (1, 2, 1990), theme.band("Phish")[2]).frame(1.0)
    assert viz.show_scenes("Osees", (6, 2, 2019)) == first
    again = viz.make_scene("swirl", "Osees", (6, 2, 2019), theme.band("Osees")[2]).frame(2.0)
    assert np.array_equal(frame, again)


@pytest.mark.parametrize("name", SCENE_NAMES)
def test_deterministic__two_scenes_same_inputs(name):
    one = make_show_scene(name, "gd")
    two = make_show_scene(name, "gd")
    assert np.array_equal(one.frame(3.0), two.frame(3.0))


def test_deterministic__track_changes_the_art():
    base = make_show_scene("swirl", "gd").frame(7.3)
    other = make_show_scene("swirl", "gd", track=3).frame(7.3)
    assert not np.array_equal(base, other)


# Each of these scenes writes into the arrays named on every call; they are scratch, not tables. `view` is the
# part of `pad` the picture shows, so it changes when `pad` does.
_PLOT = {"pad", "view", "px", "py"}
SCRATCH = {
    "trails": {"rad", "turned", "px", "py"},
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


def table_copies(scene):
    """Copies of every ndarray the scene holds, its palette's and its Geom's too, keyed by where they live."""
    copies = {}
    for owner, obj in (("scene", scene), ("pal", scene.pal), ("g", scene.g)):
        for key, value in vars(obj).items():
            if isinstance(value, np.ndarray) and key not in SCRATCH.get(scene.name, ()):
                copies[f"{owner}.{key}"] = value.copy()
    return copies


@pytest.mark.parametrize("name", SCENE_NAMES)
def test_frame_changes_no_table(name):
    scene = make_show_scene(name, "gd")
    before = table_copies(scene)
    assert before  # the scene has tables to compare
    first = scene.frame(7.3).copy()
    scene.frame(0.0)
    again = scene.frame(7.3).copy()
    after = table_copies(scene)
    assert after.keys() == before.keys()
    for key, table in before.items():
        assert np.array_equal(after[key], table), f"{name}: frame() changed {key}"
    fresh = make_show_scene(name, "gd").frame(7.3)
    assert np.array_equal(first, fresh), name
    assert np.array_equal(again, fresh), name


GEOMS = {
    "full": (viz.Geom, (128, 160)),
    "square": (lambda: viz.Geom.square(200), (200, 200)),
    "off_centre": (lambda: viz.Geom(96, 72, cx=10), (72, 96)),
}


@pytest.mark.parametrize("kind", sorted(GEOMS))
@pytest.mark.parametrize("name", SCENE_NAMES)
def test_scene_shapes(name, kind):
    make_geom, shape = GEOMS[kind]
    scene = make_show_scene(name, "gd", make_geom())
    for t in (0.0, 1.0, 7.3):
        frame = scene.frame(t)
        assert frame.dtype == np.uint8
        assert frame.shape == shape


def test_scene_shapes__sunburst_needs_four_colors():
    with pytest.raises(IndexError):
        viz.make_scene("sunburst", "GratefulDead", DATES["gd"], theme.band("GratefulDead")[2][:3])


def test_scene_time_step__ripple_cuts_toward_zero():
    # With the ring table zeroed, a ripple frame is the time step alone: int(-t * 30) & 255 in every pixel.
    # -16.5 cuts to -16 (240), -220.5 to -220 (36), and -30.0 is whole (226); a floor would give 239 and 35.
    scene = make_show_scene("ripple", "gd")
    scene.d = np.zeros_like(scene.d)
    for t, value in ((0.55, 240), (7.35, 36), (1.0, 226)):
        assert np.unique(scene.frame(t)).tolist() == [value], t


def rgb565_big_endian(rgb):
    """Pack an 8-bit RGB image made of exact 565 levels into big-endian 16-bit values."""
    wide = rgb.astype(np.uint16)  # uint8 times 31 would wrap
    r = np.rint(wide[..., 0] * 31 / 255).astype(np.uint16)
    g = np.rint(wide[..., 1] * 63 / 255).astype(np.uint16)
    b = np.rint(wide[..., 2] * 31 / 255).astype(np.uint16)
    return ((r << 11) | (g << 5) | b).astype(">u2")


@pytest.mark.parametrize("rotation", [90, 270])
@pytest.mark.parametrize("name", SCENE_NAMES)
def test_panel_bytes(name, rotation):
    scene = make_show_scene(name, "gd")
    idx = scene.frame(7.3).copy()
    data = viz.to_panel_bytes(scene, idx, rotation)
    assert isinstance(data, bytes)
    assert len(data) == 40960
    portrait = np.rot90(rgb565_big_endian(viz.to_rgb(scene, idx)), 1 if rotation == 90 else 3)
    assert portrait.shape == (160, 128)
    assert data == portrait.tobytes()


def test_panel_bytes__rotations_differ():
    scene = make_show_scene("swirl", "gd")
    idx = scene.frame(7.3).copy()
    assert viz.to_panel_bytes(scene, idx, 90) != viz.to_panel_bytes(scene, idx, 270)
    assert viz.to_panel_bytes(scene, idx) == viz.to_panel_bytes(scene, idx, 90)


# --- overrides: scenes ------------------------------------------------------------------------


def test_overrides_win__band_scenes_without_overrides():
    for collection, names in scenes.BAND_SCENES.items():
        assert scenes.band_scenes(collection) == names
    assert scenes.band_scenes("Osees") == scenes.GENERAL
    assert scenes.band_scenes("Osees", {}) == scenes.GENERAL


def test_overrides_win__scenes_field():
    overrides = {
        "GratefulDead": {"scenes": ["plasma", "oil", "tunnel"]},
        "Phish": {"scenes": ("kaleido", "ripple")},
        "Osees": {"scenes": ["trails"]},
        "BillyStrings": {"scenes": None},
        "WidespreadPanic": {"name": "WSP"},
    }
    before = copy.deepcopy(overrides)
    tables_before = (copy.deepcopy(scenes.BAND_SCENES), list(scenes.GENERAL))
    assert scenes.band_scenes("GratefulDead", overrides) == ["plasma", "oil", "tunnel"]
    assert scenes.band_scenes("Osees", overrides) == ["trails"]
    # A tuple in the mapping still comes back as a list.
    tuple_result = scenes.band_scenes("Phish", overrides)
    assert tuple_result == ["kaleido", "ripple"]
    assert type(tuple_result) is list
    # Fields that are None or missing keep the table's list.
    assert scenes.band_scenes("BillyStrings", overrides) == scenes.BAND_SCENES["BillyStrings"]
    assert scenes.band_scenes("WidespreadPanic", overrides) == scenes.BAND_SCENES["WidespreadPanic"]
    assert scenes.band_scenes("DarkStarOrchestra", overrides) == scenes.BAND_SCENES["DarkStarOrchestra"]
    # Neither the mapping nor the tables change.
    assert overrides == before
    assert (scenes.BAND_SCENES, scenes.GENERAL) == tables_before


def test_overrides_win__result_is_a_copy():
    result = scenes.band_scenes("Phish")
    result.append("swirl")
    assert scenes.band_scenes("Phish") == PHISH_LIST
    general = scenes.band_scenes("Osees")
    general.clear()
    assert scenes.GENERAL == GENERAL_LIST
    mine = ["plasma"]
    scenes.band_scenes("Osees", {"Osees": {"scenes": mine}}).append("oil")
    assert mine == ["plasma"]


def test_overrides_win__show_scenes_rotation():
    names = ["plasma", "oil", "tunnel"]
    overrides = {"GratefulDead": {"scenes": names}}
    start = viz.seed("GratefulDead", 5, 8, 1977, "scene") % 3
    expected = names[start:] + names[:start]
    assert viz.show_scenes("GratefulDead", (5, 8, 1977), overrides) == expected
    assert sorted(expected) == sorted(names)
    assert names == ["plasma", "oil", "tunnel"]
    # Without the override the table's own rotation is used.
    table_rotation = rotated(DEAD_LIST, FIXTURE_HOMES["gd"])
    assert viz.show_scenes("GratefulDead", (5, 8, 1977)) == table_rotation
    assert viz.show_scenes("GratefulDead", (5, 8, 1977), {}) == table_rotation


def test_overrides_win__empty_scenes_list_keeps_table():
    overrides = {"GratefulDead": {"scenes": []}, "Osees": {"scenes": []}}
    assert viz.show_scenes("GratefulDead", (5, 8, 1977), overrides) == rotated(DEAD_LIST, FIXTURE_HOMES["gd"])
    assert viz.show_scenes("Osees", (6, 2, 2019), overrides) == viz.show_scenes("Osees", (6, 2, 2019))


def test_overrides_win__unknown_scene_name_fails_in_make_scene():
    overrides = {"Osees": {"scenes": ["nonesuch", "swirl"]}}
    names = viz.show_scenes("Osees", (6, 2, 2019), overrides)
    assert sorted(names) == ["nonesuch", "swirl"]
    with pytest.raises(KeyError):
        viz.make_scene("nonesuch", "Osees", (6, 2, 2019), theme.band("Osees")[2])


# --- float allocation spy ---------------------------------------------------------------------
#
# Sequence of one spied run (the spy is installed after setup(), so setup() may allocate freely):
#
#   test            spy                    scene.frame(t)                numpy
#    | wrap tables   |                          |                           |
#    |-------------->| tables become SpyArray   |                           |
#    | patch np      |                          |                           |
#    |-------------->| np -> NumpySpy           |                           |
#    | frame(t) ---------------------------->   | operator / astype / take  |
#    |               |<-- __array_finalize__ ---|-------------------------->| new float array?
#    |               |<-- NumpySpy.wrapped -----|-- np.zeros / np.where --->| new float array?
#    | events == []? |                          |                           |

xp = np  # the broken scenes below use xp as their numpy, so the spy can replace it as it replaces scenes.np


def plain_view(array):
    """The same memory as a plain ndarray, so numpy calls made by the spy itself are not spied."""
    return array.view(np.ndarray)


def float_arrays_made(result, args, kwargs):
    """The float arrays in a numpy call's result that do not share memory with any array it was given."""
    sources = []
    for value in list(args) + list(kwargs.values()):
        for item in value if isinstance(value, (list, tuple)) else [value]:
            if isinstance(item, np.ndarray):
                sources.append(plain_view(item))
    made = []
    for out in result if isinstance(result, (list, tuple)) else [result]:
        is_float_array = isinstance(out, np.ndarray) and out.dtype.kind in "fc" and out.ndim > 0
        if is_float_array and not any(np.may_share_memory(plain_view(out), s) for s in sources):
            made.append(out)
    return made


class SpyArray(np.ndarray):
    """A scene table that records each new float array made from it.

    Covers operators and ufuncs without out=, indexing with an index array, and methods such as astype, copy
    and take (through __array_finalize__), and numpy functions such as np.where (through __array_function__).
    """

    events = None  # the list a running spy fills; None when no spy runs

    def __array_finalize__(self, obj):
        if SpyArray.events is None or not isinstance(obj, SpyArray):
            return
        if self.dtype.kind in "fc" and self.ndim > 0 and not np.may_share_memory(plain_view(self), plain_view(obj)):
            SpyArray.events.append(f"new {self.dtype} array of shape {self.shape} made from a scene table")

    def __array_function__(self, func, types, args, kwargs):
        result = super().__array_function__(func, types, args, kwargs)
        if SpyArray.events is not None:
            for made in float_arrays_made(result, args, kwargs):
                SpyArray.events.append(f"np.{func.__name__} made a {made.dtype} array of shape {made.shape}")
        return result


class NumpySpy:
    """Stands in for the module name np: records float arrays that numpy functions return from nothing."""

    def __init__(self, events):
        self.events = events

    def __getattr__(self, name):
        attr = getattr(np, name)
        if not callable(attr) or attr is np.ndarray:
            return attr

        def wrapped(*args, **kwargs):
            result = attr(*args, **kwargs)
            for made in float_arrays_made(result, args, kwargs):
                self.events.append(f"np.{name} made a {made.dtype} array of shape {made.shape}")
                if made is result:
                    # Spy on what the scene does with it next: operators on it make float arrays too.
                    return result.view(SpyArray)
            return result

        return wrapped


def wrap_tables(scene):
    """Replace the scene's arrays and its Geom's arrays by SpyArray views of the same memory."""
    for owner in (scene, scene.g):
        for name, value in list(vars(owner).items()):
            if isinstance(value, np.ndarray):
                setattr(owner, name, value.view(SpyArray))


def spied_frames(make_scene_object, times, monkeypatch, modules):
    """Run frame() at each time on a plain scene and on a spied one.

    Returns (events, plain frames, spied frames). `modules` are (module, attribute) pairs whose numpy name is
    replaced while the spied scene draws.
    """
    plain = make_scene_object()
    plain_frames = [np.array(plain.frame(t)) for t in times]
    spied = make_scene_object()
    wrap_tables(spied)
    events = []
    spied_frames_ = []
    with monkeypatch.context() as patch:
        patch.setattr(SpyArray, "events", events)
        for module, attribute in modules:
            patch.setattr(module, attribute, NumpySpy(events))
        for t in times:
            spied_frames_.append(np.array(spied.frame(t)))
    return events, plain_frames, spied_frames_


SPY_MODULES = [(scenes, "np"), (viz, "np"), (sys.modules[__name__], "xp")]
SPY_TIMES = [0, 1.0, 7.3, 7.35]


@pytest.mark.parametrize("size", sorted(SIZES))
@pytest.mark.parametrize("name", SCENE_NAMES)
def test_no_float_allocation(name, size, monkeypatch):
    def make():
        return make_show_scene(name, "gd", SIZES[size]())

    events, plain_frames, spied = spied_frames(make, SPY_TIMES, monkeypatch, SPY_MODULES)
    assert events == [], f"{name} at {size} made float arrays in frame(): {events[:5]}"
    for t, expected, got in zip(SPY_TIMES, plain_frames, spied):
        assert np.array_equal(expected, got), f"the spy changed {name} at t={t}"


class Broken(viz.Scene):
    """A small scene with an integer table, a float table and an index table, for the broken cases."""

    name = "broken"

    def setup(self):
        h, w = self.g.h, self.g.w
        self.ints = (np.arange(h * w) % 7).astype(np.uint8).reshape(h, w)
        self.ftable = np.linspace(0, 200, 16).astype(np.float32)
        self.idx = (np.arange(h * w) % 16).astype(np.intp).reshape(h, w)
        self.mask = self.ints > 3
        self.pal = viz.Palette.smooth(self.colors)


class BrokenOperator(Broken):
    """An operator on a float table."""

    def frame(self, t):
        return (self.ftable * 2.0)[self.idx].astype(np.uint8)


class BrokenReduced(Broken):
    """An operator on a float table whose result is reduced to a Python number: only the operator can be caught."""

    def frame(self, t):
        return self.ints + np.uint8(int((self.ftable * 2.0).sum()) & 255)


class BrokenAstype(Broken):
    """astype to float32."""

    def frame(self, t):
        return self.ints.astype(np.float32).astype(np.uint8)


class BrokenZeros(Broken):
    """np.zeros in frame()."""

    def frame(self, t):
        return xp.zeros(self.ints.shape).astype(np.uint8) + self.ints


class BrokenIndex(Broken):
    """An index array into a float table."""

    def frame(self, t):
        return self.ftable[self.idx].astype(np.uint8)


class BrokenWhere(Broken):
    """np.where with float values."""

    def frame(self, t):
        return xp.where(self.mask, 1.5, 0.0).astype(np.uint8)


class BrokenLinspace(Broken):
    """A Trails-like np.linspace made on every call."""

    def frame(self, t):
        return xp.linspace(0, 255, self.g.w).astype(np.uint8)[None, :] + self.ints


class BrokenCopy(Broken):
    """A copy of a float table."""

    def frame(self, t):
        return self.ftable.copy()[self.idx].astype(np.uint8)


class BrokenTake(Broken):
    """take on a float table."""

    def frame(self, t):
        return self.ftable.take(self.idx).astype(np.uint8)


class Clean(Broken):
    """Allowed work: slices, scalars, Python floats and writing into buffers made in setup()."""

    def setup(self):
        super().setup()
        self.buf = np.empty(self.ints.shape, np.uint8)
        self.fbuf = np.empty(4, np.float32)

    def frame(self, t):
        np.multiply(self.ftable[:4], 2.0, out=self.fbuf)
        scale = float(self.ftable[3]) + float(self.ftable.sum()) * t
        xp.add(self.ints, np.uint8(int(scale) & 255), out=self.buf)
        return self.buf


BROKEN = [
    BrokenOperator,
    BrokenReduced,
    BrokenAstype,
    BrokenZeros,
    BrokenIndex,
    BrokenWhere,
    BrokenLinspace,
    BrokenCopy,
    BrokenTake,
]


def small_scene(cls):
    """A broken or clean scene on a 16 x 8 grid."""
    return cls(1, theme.NEUTRAL, viz.Geom(16, 8))


@pytest.mark.parametrize("cls", BROKEN, ids=lambda cls: cls.__name__)
def test_float_spy_catches(cls, monkeypatch):
    events, plain_frames, spied = spied_frames(lambda: small_scene(cls), [0, 1.0], monkeypatch, SPY_MODULES)
    assert events, f"{cls.__name__} made a float array and the spy saw nothing"
    # The spy changes nothing about the picture.
    for expected, got in zip(plain_frames, spied):
        assert expected.shape == (8, 16)
        assert np.array_equal(expected, got)


def test_float_spy_catches__operator_alone(monkeypatch):
    # The float result is summed to a number: no index, astype, copy or take follows, so the operator is all there is.
    events, plain_frames, spied = spied_frames(lambda: small_scene(BrokenReduced), [0, 1.0], monkeypatch, SPY_MODULES)
    assert len(events) == 2  # one multiplication per frame
    assert all(event.startswith("new float32 array of shape (16,)") for event in events), events
    for expected, got in zip(plain_frames, spied):
        assert np.array_equal(expected, got)


def test_float_spy_catches__clean_scene_is_not_flagged(monkeypatch):
    events, plain_frames, spied = spied_frames(lambda: small_scene(Clean), [0, 1.0], monkeypatch, SPY_MODULES)
    assert events == []
    for expected, got in zip(plain_frames, spied):
        assert np.array_equal(expected, got)


def test_float_spy_catches__spy_is_off_afterwards(monkeypatch):
    spied_frames(lambda: small_scene(BrokenOperator), [0], monkeypatch, SPY_MODULES)
    assert SpyArray.events is None
    assert scenes.np is np
    assert viz.np is np
    assert xp is np


# --- records: art cache, record parity, import order ------------------------------------------

NEUTRAL_COLORS = theme.NEUTRAL
HARDWARE_MODULES = ("board", "digitalio", "adafruit_rgb_display", "gpiozero", "mpv", "spidev", "RPi")


@pytest.fixture
def fresh_art_cache():
    """Empty the art cache, which all tests share, before and after a test that fills it."""
    records.clear_art()
    yield
    records.clear_art()


def accent_of(show):
    """The accent of a stored show's band, from the fixture's own band table."""
    return tuple(golden().meta["bands"][SHOW_COLLECTION[show]][1])


def stored_home(show):
    """The scene a stored show was drawn with when the fixture was made."""
    return golden().meta["shows"][show]["scenes"][0]


def worst_level_difference(running, stored):
    """The largest per-channel difference between two uint8 images."""
    assert running.shape == stored.shape
    return int(np.max(np.abs(running.astype(int) - stored.astype(int))))


def assert_record_matches(image, stored_name, show, detail):
    """The Pillow rule: exact on the fixture's Pillow version, 1 level per channel on another one."""
    running = np.asarray(image)
    stored = golden().array(stored_name)
    same_pillow = PIL.__version__ == golden().meta["versions"]["pillow"]
    worst = worst_level_difference(running, stored)
    where = parity_message("record", show, 0.4, f"{detail}; largest difference {worst}")
    assert worst <= (0 if same_pillow else 1), where


@pytest.mark.parametrize("show", sorted(DATES))
def test_parity_record(show, fresh_art_cache):
    collection = SHOW_COLLECTION[show]
    # The scene is the one the fixture was made with: the home scenes have changed since, the pixels have not.
    tex = records.art(collection, DATES[show], scene=stored_home(show))
    image = records.record(tex, 50, 0.4, ring=accent_of(show))
    assert image.mode == "RGBA"
    assert image.size == (100, 100)
    assert_record_matches(image, f"record50__{show}", show, "R=50 rot=0.4")


def test_parity_record__small_ring_record(fresh_art_cache):
    tex = records.art("GratefulDead", DATES["gd"], scene=stored_home("gd"))
    image = records.record(tex, 16, ring=accent_of("gd"))
    assert image.size == (32, 32)
    assert_record_matches(image, "record16ring__gd", "gd", "R=16 with ring")


def test_parity_record__mini_record(fresh_art_cache):
    image = records.mini_record("GratefulDead", scene=stored_home("gd"))
    assert image.mode == "RGBA"
    assert image.size == (16, 16)
    assert_record_matches(image, "mini_record__gd", "gd", "mini_record")


def test_parity_record__label_is_drawn_only_when_asked(fresh_art_cache):
    tex = records.art("GratefulDead", DATES["gd"])
    with_label = np.asarray(records.record(tex, 50, label=True))
    without = np.asarray(records.record(tex, 50, label=False))
    centre = (slice(48, 52), slice(48, 52))
    assert not np.array_equal(with_label[centre], without[centre])
    assert np.array_equal(with_label[..., 3], without[..., 3])  # the disc outline is the same


def test_parity_record__final_cast_cuts_instead_of_rounding(fresh_art_cache):
    # A flat grey texture has a known value at the rim of a record without a label: 100 * 0.82 = 82.0 before
    # the sheen and the shade. The result must be what astype(uint8) gives for the float before the cast.
    tex = Image.new("RGB", (200, 200), (100, 100, 100))
    image = np.asarray(records.record(tex, 50, label=False))
    assert image.dtype == np.uint8
    yy, xx = np.mgrid[0:100, 0:100]
    x = xx + .5 - 50
    y = yy + .5 - 50
    dist = np.hypot(x, y)
    r = dist / 50
    sheen = np.clip(np.cos(2 * (np.arctan2(y, x) + 0.9)), 0, 1) ** 6 * np.clip(r * 1.2, 0, 1)
    col = np.full((100, 100, 3), 100, np.float32) * 0.82 + sheen[..., None] * 70
    col *= np.clip(1.15 - 0.35 * r, 0, 1)[..., None]
    expected = np.clip(col, 0, 255).astype(np.uint8)
    rounded = np.round(np.clip(col, 0, 255)).astype(np.uint8)
    assert not np.array_equal(expected, rounded)  # the test can tell the two casts apart
    assert np.array_equal(image[..., :3], expected)


# --- digests: neutral art and the offset dither of a screen -----------------------------------


@pytest.mark.parametrize("show", sorted(DATES))
def test_parity_digests__rgb_to_panel(show):
    playing = np.array(golden().array(f"playing__{show}"))
    out = viz.rgb_to_panel(playing, 1, 3)
    where = parity_message("rgb_to_panel", show, "-", "y0=1 x0=3")
    assert digest(out) == stored_digest("rgb_to_panel_y1x3", show), where
    assert digest(viz.rgb_to_panel(playing, 3, 1)) != digest(out)  # the offsets are not interchangeable


def neutral_pixels_without_pillow_drawing():
    """The neutral art built from numpy alone: the scene's frame, smoothed, clipped and cast."""
    scene = viz.make_scene("swirl", "TimeMachine", (0, 0, 0), NEUTRAL_COLORS, geom=viz.Geom.square(200))
    return np.clip(viz.smooth_rgb(scene, scene.frame(0.0)), 0, 255).astype(np.uint8)


def test_parity_digests__neutral_art(fresh_art_cache):
    running = np.asarray(records.neutral_art().convert("RGB"))
    assert running.shape == (200, 200, 3)
    stored = golden().meta["digests"]["neutral_art"]
    # A hash has no tolerance, and Pillow's only part in the neutral art is wrapping an array (fromarray), with
    # no resampling. So the stored hash is compared with the numpy-only picture on any Pillow version, and the
    # picture from neutral_art() must equal that one: the check is exact everywhere and never skipped.
    independent = neutral_pixels_without_pillow_drawing()
    assert digest(independent) == stored, parity_message("neutral_art", "-", 0.0, "numpy-only picture")
    assert np.array_equal(running, independent), parity_message("neutral_art", "-", 0.0)
    if PIL.__version__ == golden().meta["versions"]["pillow"]:
        assert digest(running) == stored


# --- art cache --------------------------------------------------------------------------------


def test_art_cache__same_key_gives_the_same_picture(fresh_art_cache):
    first = records.art("GratefulDead", DATES["gd"])
    assert records.art("GratefulDead", DATES["gd"]) is first
    assert records.art("GratefulDead", list(DATES["gd"])) is first  # a list date has the same key
    assert records.art("GratefulDead", DATES["osees"]) is not first
    assert records.art("Osees", DATES["gd"]) is not first


def test_art_cache__palette_is_not_part_of_the_key(fresh_art_cache):
    first = records.art("GratefulDead", DATES["gd"])
    other = [(250, 0, 0), (0, 250, 0), (0, 0, 250), (20, 20, 20)]
    assert records.art("GratefulDead", DATES["gd"], palette=other) is first
    records.clear_art()
    recoloured = records.art("GratefulDead", DATES["gd"], palette=other)
    assert recoloured is not first
    assert not np.array_equal(np.asarray(recoloured), np.asarray(first))


def test_art_cache__scene_is_part_of_the_key(fresh_art_cache):
    home = records.art("GratefulDead", DATES["gd"])
    swirl = records.art("GratefulDead", DATES["gd"], scene="swirl")
    assert swirl is not home
    assert records.art("GratefulDead", DATES["gd"], scene="swirl") is swirl
    palette = theme.band("GratefulDead")[2]
    expected = viz.texture("swirl", "GratefulDead", DATES["gd"], palette)
    assert np.array_equal(np.asarray(swirl), np.asarray(expected))


def test_art_cache__clear_art_empties_it(fresh_art_cache):
    first = records.art("GratefulDead", DATES["gd"])
    records.clear_art()
    again = records.art("GratefulDead", DATES["gd"])
    assert again is not first
    assert np.array_equal(np.asarray(again), np.asarray(first))
    assert "clear_art" in records.art.__doc__
    assert "palette" in records.art.__doc__


def test_art_cache__dated_show_uses_its_home_scene(fresh_art_cache):
    home = viz.show_scenes("Osees", DATES["osees"])[0]
    expected = viz.texture(home, "Osees", DATES["osees"], theme.band("Osees")[2])
    assert np.array_equal(np.asarray(records.art("Osees", DATES["osees"])), np.asarray(expected))


@pytest.mark.parametrize("collection", ["GratefulDead", "Osees", "SomeNewBand"])
def test_art_cache__date_zero_uses_the_first_scene_of_the_band(collection, fresh_art_cache):
    first = scenes.band_scenes(collection)[0]
    expected = viz.texture(first, collection, (0, 0, 0), theme.band(collection)[2])
    default = records.art(collection)
    assert np.array_equal(np.asarray(default), np.asarray(expected))
    assert records.art(collection, (0, 0, 0)) is default  # the default date is (0, 0, 0)


def test_art_cache__home_scenes_of_changed_bands(fresh_art_cache):
    # Dead on 5/8/1977 draws tiedye in its era's colors. A band on its own skips a first scene that cannot be a
    # home: Widespread Panic lists fuse first and so draws liquid.
    dated = viz.texture("tiedye", "GratefulDead", DATES["gd"], theme.show_colors("GratefulDead", DATES["gd"]))
    assert np.array_equal(np.asarray(records.art("GratefulDead", DATES["gd"])), np.asarray(dated))
    assert scenes.band_scenes("WidespreadPanic")[0] == "fuse"
    alone = viz.texture("liquid", "WidespreadPanic", (0, 0, 0), theme.band("WidespreadPanic")[2])
    assert np.array_equal(np.asarray(records.art("WidespreadPanic")), np.asarray(alone))


def test_art_cache__any_non_zero_part_of_the_date_counts_as_a_show(fresh_art_cache):
    date = (0, 0, 1977)
    home = viz.show_scenes("GratefulDead", date)[0]
    expected = viz.texture(home, "GratefulDead", date, theme.band("GratefulDead")[2])
    assert np.array_equal(np.asarray(records.art("GratefulDead", date)), np.asarray(expected))


def test_art_cache__neutral_art_is_the_swirl_in_neutral_colors(fresh_art_cache):
    neutral = records.neutral_art()
    assert records.neutral_art() is neutral
    expected = viz.texture("swirl", "TimeMachine", (0, 0, 0), NEUTRAL_COLORS)
    assert np.array_equal(np.asarray(neutral), np.asarray(expected))


def test_art_cache__mini_record_is_16_by_16_without_a_label(fresh_art_cache):
    mini = records.mini_record("GratefulDead", rot=0.3)
    assert mini.size == (16, 16)
    tex = records.art("GratefulDead")
    assert np.array_equal(np.asarray(mini), np.asarray(records.record(tex, 8, 0.3, label=False)))
    other = records.mini_record("GratefulDead", scene="plasma")
    assert not np.array_equal(np.asarray(mini), np.asarray(other))


# --- import order -----------------------------------------------------------------------------

IMPORT_PROBE = """
import importlib
import sys

from PIL import Image, ImageDraw, ImageFont


def forbidden(*args, **kwargs):
    raise AssertionError("drawn or read at import")


# Anything that draws a picture or reads a font file at import would reach one of these.
for owner, name in ((ImageFont, "truetype"), (ImageFont, "load"), (ImageFont, "load_default"),
                    (ImageDraw, "Draw"), (Image, "new"), (Image, "fromarray"), (Image, "open")):
    setattr(owner, name, forbidden)

importlib.import_module(sys.argv[1])

loaded = sorted(n for n in sys.modules if n.split(".")[0] in sys.argv[2].split(","))
assert not loaded, "hardware modules loaded: %s" % loaded
theme = sys.modules.get("timemachine.ui.theme")
assert theme is None or not theme._fonts, "a font was loaded"
records = sys.modules.get("timemachine.ui.records")
assert records is None or not records._art, "art was made"
others = sorted(n for n in sys.modules if n.startswith("timemachine.") and not n.startswith("timemachine.ui"))
assert not others, "other timemachine modules loaded: %s" % others
print("ok")
"""


@pytest.mark.parametrize("module", ["viz", "theme", "scenes", "records", "artpack"])
def test_import_order(module, tmp_path):
    env = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [sys.executable, "-c", IMPORT_PROBE, f"timemachine.ui.{module}", ",".join(HARDWARE_MODULES)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"{module} first: {result.stderr[-800:]}"
    assert result.stdout.strip() == "ok"


# --- tools/pi_bench.py ------------------------------------------------------------------------

PI_BENCH = ROOT / "tools" / "pi_bench.py"
BENCH_SHOW = ("GratefulDead", (5, 8, 1977))
BENCH_IMPORT_PROBE = """
import runpy
import sys

ns = runpy.run_path(sys.argv[1], run_name="pi_bench_probe")
assert callable(ns["main"])
assert sys.path[0] == sys.argv[2], sys.path[0]
loaded = sorted(n for n in sys.modules if n.split(".")[0] in sys.argv[3].split(","))
assert not loaded, "hardware modules loaded: %s" % loaded
assert "timemachine" not in sys.modules, "the engine was imported at load time"
print("ok")
"""


def bench_env(home):
    """A short, explicit environment for a program the tests start: no proxies, no secrets, no user shell."""
    return {"PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"}


def load_bench(monkeypatch):
    """The tool's module, loaded from its file. sys.path is put back afterwards, as the tool edits it."""
    import importlib.util

    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("pi_bench_under_test", PI_BENCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pi_bench_imports(tmp_path):
    # A fresh interpreter, so that what the tests already imported cannot hide a load-time import.
    result = subprocess.run(
        [sys.executable, "-c", BENCH_IMPORT_PROBE, str(PI_BENCH), str(ROOT), ",".join(HARDWARE_MODULES)],
        cwd=tmp_path,
        env=bench_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert result.stdout == "ok\n"  # nothing was printed by loading the file


def test_pi_bench_imports__flags_are_checked(monkeypatch, capsys):
    bench = load_bench(monkeypatch)
    with pytest.raises(SystemExit):
        bench.main(["--rgb", "--bgr"])
    capsys.readouterr()


def test_pi_bench_math_only(tmp_path):
    result = subprocess.run(
        [sys.executable, str(PI_BENCH)],
        cwd=tmp_path,
        env=bench_env(tmp_path),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-800:]
    head, marker, block = result.stdout.partition("--- paste this back ---\n")
    assert marker, "the paste-back marker is missing"
    assert "new show" in head
    lines = block.splitlines()
    assert len(lines) == 6, lines  # no push line and no fps lines without --screen
    pairs = "".join(f" {name}=\\d+\\.\\d" for name in scenes.SCENES)
    assert re.fullmatch(f"scenes ms:{pairs}", lines[0]), lines[0]
    assert re.fullmatch(r"record ms: \d+\.\d   new-show art ms: \d+", lines[1]), lines[1]
    firsts = "".join(f" {name}=\\d+" for name in scenes.SCENES)
    assert re.fullmatch(f"first-frame ms:{firsts}", lines[2]), lines[2]
    assert re.fullmatch(r"overlay ms: stencil=\d+\.\d\d sprites=\d+\.\d\d", lines[3]), lines[3]
    assert re.fullmatch(r"ambient picture ms: plain=\d+\.\d stencil=\d+\.\d sprites=\d+\.\d", lines[4]), lines[4]
    assert re.fullmatch(r"art packs: \d+ bands converted in \d+ ms, \+\d+\.\d MB", lines[5]), lines[5]
    assert result.stdout.endswith("\n".join(lines) + "\n")  # the block is the last thing printed


def bench_expected_swirl(rotation):
    """The swirl picture the tool pushes first, as bytes, and the same picture as an image."""
    collection, date = BENCH_SHOW
    scene = viz.make_scene("swirl", collection, date, theme.band(collection)[2])
    idx = scene.frame(1.0)
    return viz.to_panel_bytes(scene, idx, rotation), Image.fromarray(viz.to_rgb(scene, idx))


def test_pi_bench_screen_on_fakes(monkeypatch, tmp_path, capsys):
    bench = load_bench(monkeypatch)
    monkeypatch.setenv("HOME", str(tmp_path))  # never the real ~/.screen_desc
    desc_file = tmp_path / ".screen_desc"
    # The math part is timed by the subprocess test above; here it is replaced so that five runs stay fast.
    order = []  # what main calls, in the order it calls them
    monkeypatch.setattr(bench, "run_math", lambda eng, rotation: order.append("math") or ({"swirl": 1.0}, 2.0, 3.0))
    art_lines = [
        "first-frame ms: swirl=4",
        "overlay ms: stencil=5.00 sprites=6.00",
        "ambient picture ms: plain=7.0 stencil=8.0 sprites=9.0",
    ]
    packs_line = "art packs: 5 bands converted in 10 ms, +1.0 MB"
    monkeypatch.setattr(bench, "run_art", lambda eng: order.append("art") or art_lines)
    monkeypatch.setattr(bench, "run_packs", lambda eng: order.append("packs") or packs_line)
    display_class = sys.modules["adafruit_rgb_display.st7735"].ST7735R
    assert not hasattr(display_class, "_block")  # the harness's display has none
    pushes = []

    def block(self, x0, y0, x1, y1, data):
        pushes.append(((x0, y0, x1, y1), data))

    cases = [
        # argv, ~/.screen_desc text or None, rotation, bgr
        (["--screen"], None, 90, False),
        (["--screen", "--flip", "--bgr"], None, 270, True),
        (["--screen", "--rgb"], "bgr: true\n", 90, False),
        (["--screen"], "bgr: true\n", 90, True),
        (["--screen"], "bgr: false\n", 90, False),
    ]
    with monkeypatch.context() as patch:
        patch.setattr(display_class, "_block", block, raising=False)
        for argv, desc, rotation, bgr in cases:
            pushes.clear()
            order.clear()
            built = display_class.instances
            before = len(built)
            if desc is None:
                desc_file.unlink(missing_ok=True)
            else:
                desc_file.write_text(desc)
            assert bench.main(argv, scene_seconds=0.05) == 0
            out = capsys.readouterr().out
            label = f"{argv} desc={desc!r}"
            # the packs are converted before any scene is drawn, or the later scenes would convert them unseen
            assert order == ["packs", "math", "art"], label

            assert len(built) == before + 1, label
            disp = built[-1]
            assert disp.rotation == rotation, label
            assert disp.options["bgr"] is bgr, label
            assert disp.options["baudrate"] == 40000000, label
            assert (disp.width, disp.height) == (128, 160), label
            assert disp.options["dc"].args == ("D24",), label
            assert disp.options["rst"].args == ("D25",), label

            assert pushes, label
            assert {box for box, _ in pushes} == {(0, 0, 127, 159)}, label
            assert {len(data) for _, data in pushes} == {40960}, label
            expected_bytes, expected_image = bench_expected_swirl(rotation)
            assert pushes[0][1] == expected_bytes, label
            # Every scene is played: the direct push timing, then at least one frame of each scene.
            assert len(pushes) >= 40 + len(scenes.SCENES), label

            last = disp.images[-1]
            assert last.size == (160, 128), label
            assert np.array_equal(np.asarray(last), np.asarray(expected_image)), label

            block_lines = out.partition("--- paste this back ---\n")[2].splitlines()
            assert block_lines[:2] == ["scenes ms: swirl=1.0", "record ms: 2.0   new-show art ms: 3"], label
            assert block_lines[2:5] == art_lines, label
            assert block_lines[5] == packs_line, label
            assert re.fullmatch(r"push ms: direct=\d+\.\d stock=\d+\.\d", block_lines[6]), label
            fps_lines = block_lines[7:]
            assert [line.split(":")[0] for line in fps_lines] == list(scenes.SCENES), label
            for line in fps_lines:
                assert re.fullmatch(r"\w+: \d+\.\d fps, worst \d+ ms", line), line
    assert not hasattr(display_class, "_block")  # removed again, so no other test sees it
    assert pushes  # the cases ran


def test_pi_bench_run_art_for_a_band_with_no_pack(monkeypatch):
    bench = load_bench(monkeypatch)
    real = bench.load_engine()
    # a band with no pack, and one scene so that the plain picture is the only thing drawn
    eng = types.SimpleNamespace(
        **{**vars(real), "artpack": types.SimpleNamespace(pack_for=lambda band: None),
           "scenes": types.SimpleNamespace(SCENES={"swirl": None})})

    def fixed_ms(fn, n=1):
        fn(0)  # the picture is still drawn once, so a broken draw would fail here; the time is a fixed 2.0
        return 2.0

    monkeypatch.setattr(bench, "ms", fixed_ms)
    first, overlay_line, ambient = bench.run_art(eng)
    assert re.fullmatch(r"first-frame ms: swirl=\d+", first), first
    assert overlay_line == "overlay ms: stencil=- sprites=-"
    assert ambient == "ambient picture ms: plain=2.0 stencil=- sprites=-"


def test_pi_bench_run_packs_never_reports_a_negative_growth(monkeypatch):
    bench = load_bench(monkeypatch)
    real = bench.load_engine()
    eng = types.SimpleNamespace(
        **{**vars(real), "artpack": types.SimpleNamespace(
            BUILTIN_ROOT=real.artpack.BUILTIN_ROOT, clear=lambda: None, pack_for=lambda band: None)})
    sizes = iter([100.0, 90.0])  # the process shrank while the packs were converted
    monkeypatch.setattr(bench, "resident_mb", lambda: next(sizes))
    line = bench.run_packs(eng)
    assert re.fullmatch(r"art packs: 5 bands converted in \d+ ms, \+0\.0 MB", line), line


def test_pi_bench_screen_on_fakes__rotations_differ():
    up, _ = bench_expected_swirl(90)
    down, _ = bench_expected_swirl(270)
    assert up != down
    assert len(up) == len(down) == 40960


# --- docs/UI.md: the example scene ------------------------------------------------------------

UI_DOC = ROOT / "docs" / "UI.md"


def docs_example_source():
    """The one python block of docs/UI.md, so the page cannot drift from what is tested."""
    blocks = re.findall(r"^```python\n(.*?)^```$", UI_DOC.read_text(), flags=re.DOTALL | re.MULTILINE)
    assert len(blocks) == 1, f"docs/UI.md must hold exactly one python block, found {len(blocks)}"
    return blocks[0]


def load_docs_example(source):
    """Run the source in a fresh module. Returns (module, the Scene subclass it defines)."""
    module = types.ModuleType("docs_example")
    exec(compile(source, "docs/UI.md", "exec"), module.__dict__)
    found = [
        value
        for value in vars(module).values()
        if isinstance(value, type) and issubclass(value, viz.Scene) and value is not viz.Scene
    ]
    assert len(found) == 1, f"expected one Scene subclass in the example, found {found}"
    return module, found[0]


def test_docs_example_scene(monkeypatch):
    table_before = dict(scenes.SCENES)
    module, cls = load_docs_example(docs_example_source())
    assert "np" in vars(module)  # the example binds its own np: the spy must replace this name too
    assert cls.name not in scenes.SCENES
    assert scenes.SCENES == table_before  # running the block does not register the scene

    def make(make_geom):
        return cls(1, stored_palette("gd"), make_geom())

    for kind, (make_geom, shape) in GEOMS.items():
        scene = make(make_geom)
        for t in (0.0, 1.0, 7.3):
            frame = scene.frame(t)
            assert frame.dtype == np.uint8, kind
            assert frame.shape == shape, kind
        events, plain_frames, spied = spied_frames(
            lambda: make(make_geom), SPY_TIMES, monkeypatch, SPY_MODULES + [(module, "np")]
        )
        assert events == [], f"the example made float arrays in frame() at {kind}: {events[:5]}"
        for t, expected, got in zip(SPY_TIMES, plain_frames, spied):
            assert np.array_equal(expected, got), f"the spy changed the example at {kind}, t={t}"
    assert scenes.SCENES == table_before
    assert module.np is np


def test_docs_example_scene__spy_sees_floats_made_through_the_example_np(monkeypatch):
    source = docs_example_source()
    ends = "        return out + np.uint8(int(t * 20) & 255)\n"
    assert source.count(ends) == 1
    broken = source.replace(ends, "        np.zeros(out.shape)\n" + ends)  # a float array from nothing, not used
    module, cls = load_docs_example(broken)

    def make():
        return cls(1, stored_palette("gd"), viz.Geom())

    # With only the engine's own np replaced, the float made through the example's np is missed.
    missed, _, _ = spied_frames(make, SPY_TIMES, monkeypatch, SPY_MODULES)
    assert missed == []
    events, plain_frames, spied = spied_frames(make, SPY_TIMES, monkeypatch, SPY_MODULES + [(module, "np")])
    assert events, "the broken example made a float array and the spy saw nothing"
    for expected, got in zip(plain_frames, spied):
        assert np.array_equal(expected, got)
    assert module.np is np


def test_docs_example_scene__one_python_block(monkeypatch, tmp_path):
    page = tmp_path / "UI.md"
    for text in ("no code here\n", "```python\nx = 1\n```\n\n```python\ny = 2\n```\n"):
        page.write_text(text)
        monkeypatch.setattr(sys.modules[__name__], "UI_DOC", page)
        with pytest.raises(AssertionError, match="exactly one python block"):
            docs_example_source()
