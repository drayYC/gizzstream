"""Tests of the art overlay (stencils and sprites drawn over the scenes), the `art` setting, the pack reader's
additions, and `tools/art_pack.py` (add, check, sheet, push). Nothing here needs a Pi or the network: only the
built-in art and images drawn under `tmp_path` are read, with HOME at an empty temporary folder."""
import gc
import importlib.util
import json
import logging
import os
import shlex
import sys
import threading
import time
import tracemalloc
import types
import weakref
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from timemachine.ui import anim, artpack, overlay, prebuild, screens, scenes, settings, theme, viz
from timemachine.ui import app as app_mod
from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod

from .ui_fakes import LIMIT

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESIGN = os.path.join(REPO, "plans", "viz-scenes", "design")


# ---------------------------------------------------------------- shared fixtures and helpers
@pytest.fixture(autouse=True)
def empty_home(tmp_path, monkeypatch):
    """HOME is an empty temporary folder, the art caches are fresh, no preview root is set and the pack reader's log
    level is unset, before and after each test."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(artpack, "PREVIEW_ROOTS", None)
    artpack.logger.setLevel(logging.NOTSET)
    artpack.clear()
    overlay.clear()
    yield home
    artpack.clear()
    overlay.clear()
    artpack.logger.setLevel(logging.NOTSET)


def png_bytes(size=(8, 8), color=(200, 40, 40, 255)):
    out = BytesIO()
    Image.new("RGBA", size, color).save(out, "PNG")
    return out.getvalue()


def put_pack(root, band, manifest, files=None):
    """Write <root>/<band>/pack.json (a dict is dumped, a str is written as is) and the named files."""
    folder = root / band
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "pack.json").write_text(manifest if isinstance(manifest, str) else json.dumps(manifest))
    for name, data in (files or {}).items():
        (folder / name).write_bytes(data)
    return folder


def pack_log_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == artpack.logger.name]


# ---------------------------------------------------------------- artpack: peek
def test_r8_peek_reports_not_built_then_built(tmp_path):
    owner = tmp_path / "owner"
    put_pack(owner, "Test", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()})
    roots = (str(owner),)
    assert artpack.peek("Test", roots) == (False, None)
    pack = artpack.pack_for("Test", roots)
    assert pack
    done, seen = artpack.peek("Test", roots)
    assert done and seen is pack


def test_r8_peek_of_a_band_with_no_pack_is_done_once_read(tmp_path):
    roots = (str(tmp_path / "none"),)
    assert artpack.peek("Nobody", roots) == (False, None)
    assert artpack.pack_for("Nobody", roots) is None
    assert artpack.peek("Nobody", roots) == (True, None)


def test_r8_peek_of_an_impossible_name_is_done():
    assert artpack.peek("../x") == (True, None)


def test_r8_peek_never_waits(tmp_path):
    owner = tmp_path / "owner"
    put_pack(owner, "Test", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()})
    roots = (str(owner),)
    artpack.pack_for("Test", roots)  # built: only the lock keeps peek from answering
    held, release, answers = threading.Event(), threading.Event(), []

    def holder():
        with artpack._lock:
            held.set()
            release.wait(5)

    thread = threading.Thread(target=holder)
    thread.start()
    try:
        assert held.wait(5)
        worker = threading.Thread(target=lambda: answers.append(artpack.peek("Test", roots)))
        worker.start()
        worker.join(1)
        assert not worker.is_alive(), "peek waited for the lock"
        assert answers == [(False, None)]
    finally:
        release.set()
        thread.join(5)
    assert artpack.peek("Test", roots)[0] is True  # the lock is free again


def test_r8_peek_reads_no_disk(tmp_path, monkeypatch, caplog):
    owner = tmp_path / "owner"
    put_pack(owner, "Test", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()})
    roots = (str(owner),)

    def refuse(*args, **kwargs):
        raise AssertionError("peek touched the disk")

    monkeypatch.setattr(artpack, "_read_root", refuse)
    monkeypatch.setattr(artpack, "_read", refuse)
    monkeypatch.setattr(os, "open", refuse)
    monkeypatch.setattr("builtins.open", refuse)
    with caplog.at_level(logging.DEBUG, logger=artpack.logger.name):
        assert artpack.peek("Test", roots) == (False, None)
        assert artpack.peek("Test") == (False, None)
    assert pack_log_lines(caplog) == []


# ---------------------------------------------------------------- artpack: inspect (the problem recorder)
def broken_pack(tmp_path):
    """An owner pack with one bad stencil (not a PNG), one bad sprite number, and a missing icon file."""
    owner = tmp_path / "owner"
    put_pack(owner, "Test",
             {"pack": 1, "icon": "gone.png", "stencils": [{"file": "s.png"}],
              "sprites": [{"file": "a.png", "speed": "fast"}]},
             {"s.png": b"not a png", "a.png": png_bytes()})
    return (str(owner),)


def test_r11_inspect_clean_pack_has_no_problems(tmp_path):
    owner = tmp_path / "owner"
    put_pack(owner, "Test", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()})
    pack, problems = artpack.inspect("Test", (str(owner),))
    assert pack and [s["file"] for s in pack.sprites] == ["a.png"]
    assert problems == []


def test_r11_inspect_lists_every_problem(tmp_path):
    pack, problems = artpack.inspect("Test", broken_pack(tmp_path))
    assert ("stencil", 1, "not a PNG") in problems
    assert ("sprite", 1, "bad number") in problems
    assert any(kind == "icon" for kind, _, _ in problems)
    assert len(problems) == len(set(problems))


def test_r11_inspect_reports_again_after_the_log_line_was_written(tmp_path, caplog):
    roots = broken_pack(tmp_path)
    with caplog.at_level(logging.WARNING, logger=artpack.logger.name):
        first = artpack.inspect("Test", roots)[1]
        second = artpack.inspect("Test", roots)[1]
    assert first and second == first
    assert len(pack_log_lines(caplog)) == len(first)  # the log still speaks once per process


def test_r11_inspect_problems_equal_the_log_lines(tmp_path, caplog):
    roots = broken_pack(tmp_path)
    problems = artpack.inspect("Test", roots)[1]
    artpack.clear()
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=artpack.logger.name):
        artpack.pack_for("Test", roots)
        artpack.icon_mask("Test", 46, 30, roots)
    assert sorted(pack_log_lines(caplog)) == sorted(
        f"art pack Test: {kind} {number}: {reason}" for kind, number, reason in problems)


def test_r11_inspect_reads_afresh_and_leaves_no_cache(tmp_path):
    owner = tmp_path / "owner"
    put_pack(owner, "Test", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()})
    roots = (str(owner),)
    assert artpack.pack_for("Test", roots)
    put_pack(owner, "Test", {"pack": 1, "sprites": [{"file": "b.png"}]}, {"b.png": png_bytes()})
    pack, _ = artpack.inspect("Test", roots)
    assert [s["file"] for s in pack.sprites] == ["b.png"]
    assert artpack.peek("Test", roots) == (False, None)  # the kept entry went; nothing was left behind


def test_r11_inspect_of_an_impossible_name_is_empty():
    assert artpack.inspect("a/b", ("x",)) == (None, [])


def test_r11_inspect_stops_recording_after_an_error(tmp_path, monkeypatch):
    def boom(art):
        raise RuntimeError("x")

    monkeypatch.setattr(artpack, "_build", boom)
    pack, problems = artpack.inspect("Test", (str(tmp_path),))
    assert pack is None and ("pack", 0, "RuntimeError") in problems
    assert artpack._record is None


def test_default_state_still_logs_a_problem_once(tmp_path, caplog):
    roots = broken_pack(tmp_path)
    with caplog.at_level(logging.WARNING, logger=artpack.logger.name):
        artpack.pack_for("Test", roots)
        artpack.icon_mask("Test", 46, 30, roots)
        count = len(pack_log_lines(caplog))
        artpack.pack_for("Test", roots)
        artpack.inspect("Test", roots)  # recording must not add log lines
    assert count == 3 and len(pack_log_lines(caplog)) == count


# ---------------------------------------------------------------- artpack: preview roots
def test_r12_preview_reads_root_then_builtin_never_home(tmp_path, empty_home):
    put_pack(empty_home / ".gizzstream" / "art", "GratefulDead",
             {"pack": 1, "title": "Poisoned", "sprites": [{"file": "p.png"}]}, {"p.png": png_bytes()})
    owner = tmp_path / "owner"
    put_pack(owner, "GratefulDead", {"pack": 1, "title": "Mine", "sprites": [{"file": "m.png"}]},
             {"m.png": png_bytes()})
    with artpack.preview(owner):
        assert artpack.PREVIEW_ROOTS == (str(owner), artpack.BUILTIN_ROOT)
        pack = artpack.pack_for("GratefulDead")
        assert pack.title == "Mine"
        assert [s["file"] for s in pack.sprites][0] == "m.png"
        assert len(pack.sprites) > 1  # the built-in drawings come after the root's
    assert artpack.PREVIEW_ROOTS is None
    assert artpack.pack_for("GratefulDead").title == "Poisoned"  # the cache of the preview was dropped


def test_r12_preview_reset_after_error(tmp_path):
    with pytest.raises(RuntimeError):
        with artpack.preview(tmp_path):
            assert artpack.PREVIEW_ROOTS is not None
            artpack.pack_for("GratefulDead")
            raise RuntimeError("tool failed")
    assert artpack.PREVIEW_ROOTS is None
    assert artpack.peek("GratefulDead") == (False, None)  # cleared too


# ---------------------------------------------------------------- the design's overlay, and a converted pack to share
def _load_gizz_art():
    """The design's `gizz_art` as a module nobody else can import; no bytecode file is written there."""
    wrote = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("gizz_art", os.path.join(DESIGN, "gizz_art.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.dont_write_bytecode = wrote


@pytest.fixture(scope="module")
def ref():
    return _load_gizz_art()


@pytest.fixture(scope="module")
def dead_art():
    """The Grateful Dead built-in pack with its fade tables: built once, read only by the tests."""
    pack = artpack.pack_for("GratefulDead", roots=(artpack.BUILTIN_ROOT,))
    try:
        return overlay.prepare(pack)
    finally:
        artpack.clear()
        overlay.clear()


DEAD = "GratefulDead"
DEAD_DATE = (5, 8, 1977)
R1_TIMES = (0, 9.9, 10.5, 11, 20, 38.5, 39.9, 44, 60, 77.9, 80, 90.5)
R1_SCENES = sorted(overlay.SHIFT) + sorted(overlay.GLOW) + ["roses", "drip"]
# roses draws nothing over itself; drip takes no stencil, only the sprites
NO_INDEX_DRAWING, NO_PAINT_DRAWING = ("roses", "drip"), ("roses",)


def clone(image):
    return Image.fromarray(np.asarray(image).copy())


def ambient_base(scene, idx):
    """The picture `screens.scene_frame` makes from an index image, before any paint."""
    return Image.fromarray(np.clip(viz.fog(scene, viz.smooth_rgb(scene, idx)), 0, 255).astype(np.uint8))


def run_both(ref, art, name, kind, times=R1_TIMES):
    """Yield (t, port result, reference result, input) of `kind` ("index" or "paint") for one scene, in time order.
    The input is what both were given, untouched, so a caller can tell whether the overlay drew anything."""
    colors = theme.band(DEAD)[2]
    scene = viz.make_scene(name, DEAD, DEAD_DATE, colors)
    mine = overlay.Overlay(art, name, DEAD, DEAD_DATE)
    theirs = ref.Overlay(art, name, DEAD, DEAD_DATE)
    for t in times:
        idx = np.array(scene.frame(t))
        if kind == "index":
            yield t, mine.index(idx.copy(), t), theirs.index(idx.copy(), t), idx
        else:
            base = ambient_base(scene, idx)
            yield t, mine.paint(clone(base), t), theirs.paint(clone(base), t), base


# ---------------------------------------------------------------- overlay: port parity with the design
def test_r1_tables_equal_reference(ref):
    assert overlay.SHIFT == ref.SHIFT and overlay.GLOW == ref.GLOW and overlay.BARE == ref.BARE
    for name in ("CYCLE", "STENCIL_IN", "STENCIL_OUT", "FADE", "PARADE_IN", "PARADE_OUT", "LEVELS"):
        assert getattr(overlay, name) == getattr(ref, name), name


@pytest.mark.parametrize("scene", R1_SCENES)
def test_r1_index_matches_reference(scene, ref, dead_art):
    drew = False
    for t, mine, theirs, before in run_both(ref, dead_art, scene, "index"):
        assert mine.dtype == theirs.dtype and np.array_equal(mine, theirs), f"{scene} differs at t={t}"
        drew = drew or not np.array_equal(mine, before)
    if scene not in NO_INDEX_DRAWING:  # equal to a reference that draws nothing would prove nothing
        assert drew, f"{scene}: the overlay changed no index frame"


@pytest.mark.parametrize("scene", R1_SCENES)
def test_r1_paint_matches_reference(scene, ref, dead_art):
    drew = False
    for t, mine, theirs, before in run_both(ref, dead_art, scene, "paint"):
        assert mine.tobytes() == theirs.tobytes(), f"{scene} differs at t={t}"
        drew = drew or mine.tobytes() != before.tobytes()
    if scene not in NO_PAINT_DRAWING:
        assert drew, f"{scene}: the overlay changed no painted frame"


def test_r1_hard_lino_matches_reference(ref, dead_art):
    assert overlay.Overlay(dead_art, "lino", DEAD, DEAD_DATE).hard
    changed = False
    scene = viz.make_scene("lino", DEAD, DEAD_DATE, theme.band(DEAD)[2])
    mine = overlay.Overlay(dead_art, "lino", DEAD, DEAD_DATE)
    theirs = ref.Overlay(dead_art, "lino", DEAD, DEAD_DATE)
    for t in (0, 10.5, 11, 11.5, 12, 20, 38.5, 39.9, 90.5, 100):
        idx = np.array(scene.frame(t))
        got = mine.index(idx.copy(), t)
        assert np.array_equal(got, theirs.index(idx.copy(), t)), f"lino differs at t={t}"
        changed = changed or not np.array_equal(got, idx)
    assert changed, "the hard stencil never showed"


def test_r1_overlay_without_art_is_the_scene_untouched(dead_art):
    bare = overlay.Overlay(dead_art, "roses", DEAD, DEAD_DATE)
    assert bare.stencils == [] and bare.sprites == []
    idx = np.zeros((viz.H, viz.W), np.uint8)
    assert bare.index(idx, 20) is idx
    image = Image.new("RGB", (viz.W, viz.H))
    assert bare.paint(image, 60) is image
    drip = overlay.Overlay(dead_art, "drip", DEAD, DEAD_DATE)
    assert drip.stencils == [] and drip.sprites  # a parade, no stencil


# ---------------------------------------------------------------- overlay: fade tables
def mask_pack(*masks):
    return artpack.Pack("test", [{"mask": m, "scenes": [], "file": f"s{i}.png"} for i, m in enumerate(masks)], [])


def test_r2_fade_tables_made_once_per_pack(monkeypatch):
    pack = artpack.pack_for(DEAD, roots=(artpack.BUILTIN_ROOT,))
    made = []
    real = overlay._fade_tables
    monkeypatch.setattr(overlay, "_fade_tables", lambda mask: made.append(1) or real(mask))
    assert overlay.prepared(pack) is None
    art = overlay.prepare(pack)
    assert len(made) == len(pack.stencils) == len(art.stencils) > 1
    assert overlay.prepare(pack) is art and overlay.prepared(pack) is art
    assert len(made) == len(pack.stencils)
    for stencil in art.stencils:
        assert len(stencil["fade"]) == overlay.LEVELS + 1
        assert all(f.dtype == np.uint8 and f.shape == (128, 160) for f in stencil["fade"])
    assert art.sprites is pack.sprites and art.pack is pack
    assert overlay.prepare(None) is None


def test_r2_fade_tables_do_not_wrap():
    full = np.full((128, 160), 255, np.uint8)
    half = np.full((128, 160), 100, np.uint8)
    art = overlay.prepare(mask_pack(full, half))
    fade = art.stencils[0]["fade"]
    assert [int(f[0, 0]) for f in fade] == [255 * k // 8 for k in range(9)]
    assert int(fade[8][5, 5]) == 255
    assert [int(f[0, 0]) for f in art.stencils[1]["fade"]] == [100 * k // 8 for k in range(9)]


def test_r2_no_float_arrays_per_frame(dead_art):
    scene = overlay.Overlay(dead_art, "swirl", DEAD, DEAD_DATE)
    glow = overlay.Overlay(dead_art, "trails", DEAD, DEAD_DATE)
    idx = np.zeros((viz.H, viz.W), np.uint8)
    image = Image.new("RGB", (viz.W, viz.H))
    for ov in (scene, glow):  # every table is uint8; the peak below is under one float64 frame (160 KB)
        assert ov.scale.dtype == np.uint8
        assert all(f.dtype == np.uint8 for s in ov.stencils for f in s["fade"])
    tracemalloc.start()
    try:
        for ov in (scene, glow):
            for t in (11, 20, 39.5, 60):
                assert ov.index(idx, t).dtype == np.uint8
                ov.paint(image, t)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 150 * 1024, f"a frame held {peak} bytes"


def test_r2_new_pack_after_clear_never_gets_old_art():
    old = artpack.pack_for(DEAD, roots=(artpack.BUILTIN_ROOT,))
    old_art = overlay.prepare(old)
    artpack.clear()
    del old
    new = artpack.pack_for(DEAD, roots=(artpack.BUILTIN_ROOT,))
    assert overlay.prepared(new) is None
    new_art = overlay.prepare(new)
    assert new_art is not old_art and new_art.pack is new
    assert overlay.prepared(new) is new_art


# ---------------------------------------------------------------- overlay: what is ready, what is not
def test_r8_for_scene_waits_for_pack_and_tables_then_draws():
    scene = viz.make_scene("swirl", DEAD, DEAD_DATE, theme.band(DEAD)[2])
    show = screens.ShowView(DEAD, DEAD_DATE, n=3)
    assert overlay.for_scene(scene, show, 0) == (None, True)  # pack not read yet
    pack = artpack.pack_for(DEAD)
    assert overlay.for_scene(scene, show, 0) == (None, True)  # pack read, tables not made
    overlay.prepare(pack)
    made, pending = overlay.for_scene(scene, show, 1)
    assert pending is False and made.stencils and made.sprites
    assert made.rng0 == viz.seed(DEAD, *DEAD_DATE, "art", 3, 1)
    assert overlay.for_scene(scene, show, 0)[0].rng0 == viz.seed(DEAD, *DEAD_DATE, "art", 0, 0)
    bare = viz.make_scene("roses", DEAD, DEAD_DATE, theme.band(DEAD)[2])
    assert overlay.for_scene(bare, show, 0) == (None, False)
    overlay.set_enabled(False)
    assert overlay.for_scene(scene, show, 0) == (None, False)
    overlay.clear()
    assert overlay.enabled() is True


def test_r8_for_scene_with_no_pack_is_not_pending(tmp_path):
    scene = viz.make_scene("swirl", "Nobody", DEAD_DATE, theme.band(DEAD)[2])
    show = screens.ShowView("Nobody", DEAD_DATE)
    assert overlay.for_scene(scene, show, 0) == (None, True)
    assert artpack.pack_for("Nobody") is None
    assert overlay.for_scene(scene, show, 0) == (None, False)


# ---------------------------------------------------------------- overlay: the clock
def sprite_overlay(**settings):
    """An Overlay of one sprite of solid white 120 x 48 art over a black picture; `settings` change the sprite."""
    sprite = {"scenes": [], "w": 120, "h": 48, "gap": 80, "count": 8, "speed": 2.0, "lane": "bottom", "fps": 0.5,
              "dir": 1, "bob": 10.0, "images": [Image.new("RGBA", (120, 48), (255, 255, 255, 255))]}
    sprite.update(settings)
    pack = artpack.Pack("test", [], [sprite])
    return overlay.Overlay(overlay.Art(pack, []), "swirl", DEAD, DEAD_DATE)


def painted(ov, t):
    """The picture after the parade at t, as an array (black where nothing was drawn)."""
    return np.asarray(ov.paint(Image.new("RGB", (viz.W, viz.H)), t))


def test_r4_silent_windows(dead_art):
    ov = overlay.Overlay(dead_art, "swirl", DEAD, DEAD_DATE)
    for cycle in (0, 1, 3):
        for u in (0, 0.5, 5, 9.99, 40, 41.5, 43.99, 78, 79, 79.99):
            t = cycle * overlay.CYCLE + u
            if not 44 <= u < 78:
                assert not painted(sprite_overlay(), t).any(), f"parade at u={u}"
            if not 10 <= u < 40:
                assert ov.stencil_level(t) == 0, f"stencil at u={u}"
                idx = np.full((viz.H, viz.W), 7, np.uint8)
                assert ov.index(idx, t) is idx


def test_r4_stencil_levels_rise_and_fall(dead_art):
    ov = overlay.Overlay(dead_art, "swirl", DEAD, DEAD_DATE)
    rise = [ov.stencil_level(10 + i / 100) for i in range(200)]
    hold = [ov.stencil_level(12 + i / 10) for i in range(260)]
    fall = [ov.stencil_level(38 + i / 100) for i in range(200)]
    assert rise[0] == 1 and rise[-1] == 8 and rise == sorted(rise) and set(rise) == set(range(1, 9))
    assert set(hold) == {8}
    assert fall[0] == 8 and fall[-1] == 1 and fall == sorted(fall, reverse=True) and set(fall) == set(range(1, 9))
    assert ov.stencil_level(10 + 80) == 1 and ov.stencil_level(25 + 160) == 8  # the same on every cycle


def test_r4_parade_off_by_78():
    # The slowest speed the reader allows (2) and the longest train (8 sprites, 120 wide, 80 apart) are sped up so
    # the last sprite reaches the screen edge exactly at u = 78: a moment before, at most the edge column or two
    # shows (int() of the position), and at 78 the window is closed.
    for direction in (1, -1):
        ov = sprite_overlay(dir=direction)
        assert painted(ov, 70).any(), "the parade never showed"
        for base in (0, 80):
            columns = np.flatnonzero(painted(ov, base + 77.99).any(axis=(0, 2)))
            assert len(columns) <= 2, f"{len(columns)} columns of art at u=77.99"
            assert not painted(ov, base + 78).any()


@pytest.mark.parametrize("lane", ["top", "mid", "bottom"])
def test_r4_sprites_never_below_121(lane):
    ov = sprite_overlay(lane=lane, gap=14, count=3)
    seen = 0
    for i in range(0, 340):
        rows = np.flatnonzero(painted(ov, 44 + i / 10).any(axis=(1, 2)))
        if len(rows):
            seen += 1
            assert rows.max() <= 121, f"{lane}: art on row {rows.max()}"
    assert seen


def test_r4_stencils_above_118(tmp_path):
    big = Image.new("RGBA", (900, 1000), (0, 0, 0, 255))
    out = BytesIO()
    big.save(out, "PNG")
    owner = tmp_path / "owner"
    put_pack(owner, "Test", {"pack": 1, "stencils": [{"file": "s.png", "size": 112}]}, {"s.png": out.getvalue()})
    packs = [artpack.pack_for("Test", (str(owner),))]
    packs += [artpack.pack_for(band, (artpack.BUILTIN_ROOT,)) for band in os.listdir(artpack.BUILTIN_ROOT)]
    stencils = [s for pack in packs for s in pack.stencils]
    assert len(stencils) > 4
    for stencil in stencils:
        assert not stencil["mask"][118:].any(), f"{stencil['file']} reaches row 118"


def test_r4_pick_is_fixed_by_show_and_cycle(dead_art):
    def picks(track=0, step=0, date=DEAD_DATE, collection=DEAD):
        ov = overlay.Overlay(dead_art, "swirl", collection, date, track, step)
        return [(ov._pick(ov.stencils, c, "stencil")["file"], ov._pick(ov.sprites, c, "sprite")["file"])
                for c in range(10)]

    assert picks() == picks()
    assert len({a for a, _ in picks()}) > 1 and len({b for _, b in picks()}) > 1  # three items: cycles differ
    assert picks(track=4, step=1) == picks(track=4, step=1)
    assert any(picks(track=n, step=1) != picks() for n in range(1, 8))
    assert picks(date=(1, 2, 1970)) != picks() or picks(collection="Phish") != picks()


def test_r4_run_on_keeps_the_cycle(dead_art):
    # A run-on _Live goes on from its own clock, so past 80 s the overlay is on its second cycle.
    ov = overlay.Overlay(dead_art, "swirl", DEAD, DEAD_DATE)
    live = anim._Live(screens.ShowView(DEAD, DEAD_DATE), object())
    first = live.at(0, 20)
    for i in range(1, 1900):
        t = live.at(i, 20)
    assert first == 0.0 and t > overlay.CYCLE
    assert int(t // overlay.CYCLE) == 1
    assert ov.stencil_level(t) == ov.stencil_level(t - overlay.CYCLE)
    assert any(ov._pick(ov.stencils, c, "stencil") is not ov._pick(ov.stencils, 0, "stencil") for c in range(1, 10))


# ---------------------------------------------------------------- wiring: shared helpers
SHOW = screens.ShowView(DEAD, DEAD_DATE, track="A Song", n=3, N=5)  # step 0 of this show is tiedye
STENCIL_T, PARADE_T = 24.0, 62.0  # inside the stencil window and inside the parade's


def swirl():
    return viz.make_scene("swirl", DEAD, DEAD_DATE, theme.band(DEAD)[2])


def same_picture(a, b):
    return a.tobytes() == b.tobytes()


class Spy:
    """Wraps an Overlay and records the order of its calls in `log`."""

    def __init__(self, real, log):
        self.real, self.log = real, log

    def index(self, idx, t):
        self.log.append("index")
        return self.real.index(idx, t)

    def paint(self, im, t):
        self.log.append("paint")
        return self.real.paint(im, t)


# ---------------------------------------------------------------- scene_frame and ambient
def test_r5_scene_frame_order_matches_ambient_picture(dead_art, monkeypatch):
    # index goes in before the palette lookup (smooth_rgb), paint after the fog; the picture is that composition.
    log = []
    for name in ("smooth_rgb", "fog"):
        real = getattr(viz, name)
        monkeypatch.setattr(viz, name, lambda *a, _real=real, _name=name: log.append(_name) or _real(*a))
    for t in (STENCIL_T, PARADE_T):
        ov = overlay.Overlay(dead_art, "swirl", DEAD, DEAD_DATE)
        log.clear()
        got = screens.scene_frame(swirl(), t, Spy(ov, log))
        assert log == ["index", "smooth_rgb", "fog", "paint"]
        by_hand = swirl()
        want = ov.paint(ambient_base(by_hand, ov.index(np.array(by_hand.frame(t)), t)), t)
        assert same_picture(got, want)
        assert not same_picture(got, screens.scene_frame(swirl(), t))  # and the art did draw something


def test_r5_no_overlay_is_unchanged():
    for t in (0.0, STENCIL_T, PARADE_T):
        scene = swirl()
        want = ambient_base(scene, np.array(scene.frame(t)))
        assert same_picture(screens.scene_frame(swirl(), t), want)
        assert same_picture(screens.scene_frame(swirl(), t, None), want)
        assert same_picture(screens.ambient(SHOW, t, sc=swirl(), overlay=None), screens.ambient(SHOW, t, sc=swirl()))


def built_opening(rotation=90):
    """A holder with every Opening frame of SHOW built by the builder's own steps (no thread)."""
    holder = prebuild.Prebuilt("Opening", SHOW.collection, SHOW.date, rotation)
    builder = prebuild.Builder(rotation)
    holder.want_text(SHOW)
    builder._jobs.put(holder)
    while builder.step():
        pass
    return holder


def test_r5_only_ambient_passes_an_overlay(monkeypatch):
    overlay.warm(DEAD)
    seen = []
    real = screens.scene_frame
    monkeypatch.setattr(screens, "scene_frame", lambda sc, t, ov=None: seen.append(ov) or real(sc, t, ov))
    shared = {}
    opening = anim.Opening(SHOW).start(shared)
    assert shared[anim.HOME][1].overlay is not None  # the art is ready, and Opening still does not draw it
    for i in range(anim.OPENING_FRAMES):
        opening.frame(i)
    holder = built_opening()
    anim.Opening(SHOW, holder).start({}).frame(15)
    for i in range(14, 22):
        holder.frame(i, SHOW)
    screens.travel(SHOW, 1.0, 1990)
    closing = anim.Closing(SHOW).start({})
    for i in range(anim.CLOSING_FRAMES):
        closing.frame(i)
    landing = anim.Landing(SHOW).start({})
    for i in range(anim.LANDING_FRAMES):  # its late frames blend in the ambient picture, which must come without art
        landing.frame(i)
    assert seen and all(ov is None for ov in seen)
    seen.clear()
    ambient = anim.Ambient(SHOW).start(shared)
    ambient.frame(0)
    assert len(seen) == 1 and isinstance(seen[0], overlay.Overlay)


def test_r5_opening_prebuilt_frames_byte_identical():
    overlay.warm(DEAD)
    holder = built_opening()
    built = anim.Opening(SHOW, holder).start({})
    shared = {}
    live = anim.Opening(SHOW).start(shared)
    assert shared[anim.HOME][1].overlay is not None and overlay.enabled()
    for i in range(14, 22):
        frame = built.frame(i)
        assert frame.panel is not None, i
        assert frame.panel == display_mod.pack_panel(live.frame(i).image, 90), i


def test_r6_nothing_drawn_while_caption_shows(dead_art):
    for t in (STENCIL_T, PARADE_T):
        ov = overlay.Overlay(dead_art, "swirl", DEAD, DEAD_DATE)
        withheld = screens.ambient(SHOW, t, sc=swirl(), title=0.4, overlay=ov)
        assert same_picture(withheld, screens.ambient(SHOW, t, sc=swirl(), title=0.4))


def test_r6_drawn_again_after_caption(dead_art):
    for t in (STENCIL_T, PARADE_T):
        ov = overlay.Overlay(dead_art, "swirl", DEAD, DEAD_DATE)
        assert not same_picture(screens.ambient(SHOW, t, sc=swirl(), overlay=ov), screens.ambient(SHOW, t, sc=swirl()))


def test_r6_caption_run_draws_the_overlay_only_after_the_caption(monkeypatch):
    overlay.warm(DEAD)
    seen = []
    real = screens.scene_frame
    monkeypatch.setattr(screens, "scene_frame", lambda sc, t, ov=None: seen.append(ov) or real(sc, t, ov))
    shared = {}
    run = anim.Ambient(SHOW, 0, True).start(shared)
    live = shared[anim.HOME][1]
    after = anim.CAPTION_IN + anim.CAPTION_HOLD + anim.CAPTION_IN
    run.frame(3)
    run.frame(after + 1)
    assert seen[0] is None and seen[1] is live.overlay is not None


def test_r6_melt_keeps_old_overlay_on_old_scene(monkeypatch):
    overlay.warm(DEAD)
    shared = {}
    anim.Ambient(SHOW, 0).start(shared)
    old = shared[anim.HOME][1]
    run = anim.Ambient(SHOW, 1, False, "swirl").start(shared)
    new = shared[anim.HOME][1]
    assert old.overlay is not None and new.overlay is not None and old.overlay is not new.overlay
    calls = []
    real = screens.ambient
    monkeypatch.setattr(screens, "ambient", lambda s, t, sc=None, title=0.0, overlay=None:
                        calls.append((sc, overlay)) or real(s, t, sc=sc, title=title, overlay=overlay))
    run.frame(0)
    assert (new.scene, new.overlay) in calls and (old.scene, old.overlay) in calls
    assert all((sc is old.scene) == (ov is old.overlay) for sc, ov in calls)


# ---------------------------------------------------------------- _live: made and dropped with the scene
def test_r7_overlay_made_with_live_scene():
    overlay.warm(DEAD)
    shared = {}
    anim.Ambient(SHOW).start(shared)
    live = shared[anim.HOME][1]
    assert live.scene.name == "tiedye" and isinstance(live.overlay, overlay.Overlay) and live.pending is False
    ref = weakref.ref(live.overlay)
    run = anim.Ambient(SHOW, 1, False, "swirl").start(shared)
    del live
    assert ref() is not None  # the melt still draws the old scene with its art
    run.frame(0)
    run.frame(anim.MELT_FRAMES)  # the melt is over: the old scene and its overlay are dropped
    gc.collect()
    assert ref() is None


def test_r7_kept_live_keeps_overlay():
    shared = {}
    anim.Ambient(SHOW).start(shared)
    live = shared[anim.HOME][1]
    assert live.overlay is None and live.pending is True  # the pack was not ready: none for that visit
    live.t = 5.0
    overlay.warm(DEAD)
    anim.Ambient(SHOW).start(shared)
    assert shared[anim.HOME][1] is live and live.t == 5.0 and live.pending is False
    ov = live.overlay
    assert isinstance(ov, overlay.Overlay)
    anim.Ambient(SHOW).start(shared)
    assert live.overlay is ov  # made once for this key


def test_r7_seed_uses_track_and_step():
    overlay.warm(DEAD)
    shared = {}
    anim.Ambient(SHOW, 0).start(shared)
    assert shared[anim.HOME][1].overlay.rng0 == viz.seed(DEAD, *DEAD_DATE, "art", 0, 0)
    anim.Ambient(SHOW, 2, False, "swirl").start(shared)
    assert shared[anim.HOME][1].overlay.rng0 == viz.seed(DEAD, *DEAD_DATE, "art", SHOW.n, 2)


def test_r7_bare_scene_has_none():
    overlay.warm(DEAD)
    for name in overlay.BARE:
        shared = {}
        anim.Ambient(SHOW, 1, False, name).start(shared)
        live = shared[anim.HOME][1]
        assert live.scene.name == name and live.overlay is None and live.pending is False, name


def test_r7_drip_stars_fuse_parade_only():
    overlay.warm(DEAD)
    for name in ("drip", "stars", "fuse"):
        shared = {}
        anim.Ambient(SHOW, 1, False, name).start(shared)
        ov = shared[anim.HOME][1].overlay
        assert ov is not None and ov.stencils == [] and ov.sprites, name


# ---------------------------------------------------------------- pre-build thread only
def test_r8_conversion_and_tables_only_on_prebuild(monkeypatch):
    threads = []
    real_build, real_tables = artpack._build, overlay._fade_tables
    monkeypatch.setattr(artpack, "_build", lambda art: threads.append(("pack", threading.current_thread().name))
                        or real_build(art))
    monkeypatch.setattr(overlay, "_fade_tables", lambda mask: threads.append(("tables", threading.current_thread().name))
                        or real_tables(mask))
    scene = swirl()
    assert overlay.for_scene(scene, SHOW, 0) == (None, True)
    assert overlay.prepared(None) is None and artpack.peek(DEAD) == (False, None)
    assert threads == []  # looking costs no conversion
    builder = prebuild.Builder(0)
    held = prebuild.ArtWarm(DEAD)
    builder.queue(held)
    try:
        assert held.finished.wait(LIMIT) and held.frames == {0: True}
    finally:
        builder.stop(LIMIT)
    assert threads and {name for _, name in threads} == {"ui-prebuild"}
    assert {kind for kind, _ in threads} == {"pack", "tables"}
    assert overlay.for_scene(scene, SHOW, 0)[0] is not None


def test_r8_slow_pack_no_long_render_frame(make_panel, fake_clock, monkeypatch, capsys):
    # A 500 ms pack conversion on ui-prebuild (a real sleep); on any other thread it would cost the fake clock 0.5 s.
    tick = 0.05
    display = display_mod.Display(panel=make_panel(), clock=fake_clock, psychedelic_row=False, bgr=False,
                                  brightness=0.8, light=sys.modules["gpiozero"].PWMLED(19))
    errors = []
    renderer = render_mod.Renderer(display, clock=fake_clock, fps_cap=20, on_slow_scene=lambda *a: None,
                                   on_error=lambda name, error: errors.append((name, error)))
    started, off_thread = threading.Event(), []
    real_build = artpack._build

    def slow_build(art):
        if threading.current_thread().name == "ui-prebuild":
            started.set()
            time.sleep(0.5)
        else:
            off_thread.append(threading.current_thread().name)
            fake_clock.advance(0.5)
        return real_build(art)

    visits, real_for_scene = [], overlay.for_scene
    monkeypatch.setattr(artpack, "_build", slow_build)
    monkeypatch.setattr(overlay, "for_scene", lambda *a: visits.append(real_for_scene(*a)) or visits[-1])
    builder = prebuild.Builder(0)
    longest_fake = longest_real = 0.0

    def drawn_step():
        nonlocal longest_fake, longest_real
        fake_clock.advance(tick)
        before, real_before = fake_clock(), time.perf_counter()
        renderer.step()
        longest_fake = max(longest_fake, fake_clock() - before)
        longest_real = max(longest_real, time.perf_counter() - real_before)

    try:
        renderer.post(anim.Ambient(SHOW, 0))
        for _ in range(3):
            drawn_step()
        held = prebuild.ArtWarm(DEAD)
        builder.queue(held)
        assert started.wait(LIMIT)
        renderer.post(anim.Ambient(SHOW, 1, False, "swirl"))  # a visit made while the pack is converting
        deadline = time.monotonic() + 5
        while not held.finished.is_set():
            if time.monotonic() > deadline:
                pytest.fail("the art warm-up did not finish within 5 s")
            drawn_step()
            time.sleep(0.005)
        assert held.finished.wait(LIMIT) and held.frames == {0: True}
        renderer.post(anim.Ambient(SHOW, 2, False, "swirl"))  # a later visit
        for _ in range(30):
            drawn_step()
    finally:
        builder.stop(LIMIT)
    assert errors == [] and off_thread == []
    assert [ov for ov, _ in visits[:2]] == [None, None] and [pending for _, pending in visits[:2]] == [True, True]
    assert visits[2][0] is not None
    assert longest_fake <= tick, longest_fake
    assert longest_real < 0.25, longest_real  # a real wait on the render thread would show here
    with capsys.disabled():
        print(f"\nR8: longest render frame {longest_real * 1000:.1f} ms")


def test_r8_prepared_returns_while_prepare_builds(monkeypatch):
    pack = artpack.pack_for(DEAD)
    entered, release = threading.Event(), threading.Event()
    real = overlay._fade_tables

    def blocked(mask):
        entered.set()
        assert release.wait(LIMIT)
        return real(mask)

    monkeypatch.setattr(overlay, "_fade_tables", blocked)
    worker = threading.Thread(target=overlay.prepare, args=(pack,), name="ui-prebuild")
    worker.start()
    try:
        assert entered.wait(LIMIT)
        began = time.perf_counter()
        assert overlay.prepared(pack) is None
        assert overlay.for_scene(swirl(), SHOW, 0) == (None, True)
        assert time.perf_counter() - began < 0.05
    finally:
        release.set()
        worker.join(LIMIT)
    assert overlay.prepared(pack) is not None


def test_r8_app_warm_queues_art_warm():
    queued, holders = [], []
    pool = types.SimpleNamespace(
        lookup=lambda iso, n: (DEAD, None), _artists={}, _holders={}, builder=types.SimpleNamespace(queue=queued.append),
        _holder=lambda *args: holders.append(args))
    app_mod.App._warm(pool, "1977-05-08", 1)
    assert holders == [("Landing", DEAD, DEAD_DATE)]
    assert len(queued) == 1 and isinstance(queued[0], prebuild.ArtWarm) and queued[0].collection == DEAD


def test_r8_scene_warm_warms_pack():
    held = prebuild.SceneWarm(SHOW, 0, "")
    held.build(0, {})
    assert held.frames[0].name == "tiedye"
    assert overlay.prepared(artpack.pack_for(DEAD)) is not None


def test_r8_scene_warm_keeps_scene_when_warm_raises(monkeypatch, caplog):
    def broken(pack):
        raise RuntimeError("no tables")

    monkeypatch.setattr(overlay, "prepare", broken)
    held = prebuild.SceneWarm(SHOW, 0, "")
    with caplog.at_level(logging.WARNING, logger=prebuild.LOG.name):
        held.build(0, {})
    assert held.frames[0].name == "tiedye"
    assert [r.getMessage() for r in caplog.records if r.name == prebuild.LOG.name] == [
        f"art pack warm-up for {DEAD} stopped: RuntimeError"]


# ---------------------------------------------------------------- the `art` key
def write_ui(tmp_path, content):
    path = tmp_path / "ui.json"
    path.write_text(content if isinstance(content, str) else json.dumps(content))
    return path


def test_r9_art_defaults_true():
    assert settings.Settings().art is True and "art" in settings.SETTING_KEYS
    assert settings.load(os.path.join(os.sep, "nowhere", "ui.json")).art is True


def test_r9_non_bool_gets_default_and_log_line(tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger=settings.logger.name):
        loaded = settings.load(write_ui(tmp_path, {"art": "yes"}))
    assert loaded.art is True
    assert "ui.json: art has the wrong type; using the default" in [r.getMessage() for r in caplog.records]


def test_r9_false_no_stencil_or_parade():
    settings.apply(settings.Settings(art=False))
    overlay.warm(DEAD)
    assert overlay.prepared(artpack.pack_for(DEAD)) is None  # no tables are made for a switched-off art
    assert overlay.for_scene(swirl(), SHOW, 0) == (None, False)
    shared = {}
    anim.Ambient(SHOW).start(shared)
    assert shared[anim.HOME][1].overlay is None and shared[anim.HOME][1].pending is False


def test_r9_false_keeps_wallpapers_and_icon(monkeypatch):
    settings.apply(settings.Settings(art=False))
    assert artpack.wallpaper_motifs(DEAD, "") and artpack.icon_mask(DEAD, 46, 30) is not None
    asked = []
    real = artpack.wallpaper_motifs
    monkeypatch.setattr(artpack, "wallpaper_motifs", lambda *a: asked.append((a, real(*a))) or asked[-1][1])

    def roses_frame():
        return np.array(viz.make_scene("roses", DEAD, DEAD_DATE, theme.band(DEAD)[2]).frame(0.0))

    off = roses_frame()
    assert len(asked) == 1 and asked[0][0][0] == DEAD and asked[0][1]  # the band's own motifs were read, art off
    settings.apply(settings.Settings(art=True))
    assert np.array_equal(roses_frame(), off)  # and the picture is the one the art-on setting makes


def test_r9_save_does_not_add_art(tmp_path):
    path = write_ui(tmp_path, {"visuals": False, "extra": 1})
    loaded = settings.load(path)
    loaded.tour = True
    assert settings.save(loaded, path)
    assert json.loads(path.read_text()) == {"visuals": False, "extra": 1, "tour": True}


def test_r9_save_new_file_has_no_art(tmp_path):
    path = tmp_path / "fresh" / "ui.json"
    assert settings.save(settings.Settings(), path)
    written = json.loads(path.read_text())
    assert "art" not in written and "visuals" in written
    loaded = settings.load(path)
    assert settings.save(loaded, path) and "art" not in json.loads(path.read_text())


def test_r9_save_broken_file_has_no_art(tmp_path):
    path = write_ui(tmp_path, "{not json")
    loaded = settings.load(path)
    assert settings.save(loaded, path)
    assert (tmp_path / "ui.json.broken").read_text() == "{not json"
    assert "art" not in json.loads(path.read_text())


def test_r9_save_keeps_a_non_bool_art_as_written(tmp_path):
    path = write_ui(tmp_path, {"art": "yes"})
    loaded = settings.load(path)
    assert loaded.art is True
    loaded.tour = True
    assert settings.save(loaded, path)
    assert json.loads(path.read_text()) == {"art": "yes", "tour": True}


def test_r9_save_keeps_owner_art(tmp_path):
    path = write_ui(tmp_path, {"art": False})
    loaded = settings.load(path)
    assert loaded.art is False
    loaded.tour = True
    assert settings.save(loaded, path)
    assert json.loads(path.read_text()) == {"art": False, "tour": True}
    loaded.art = True  # a change by the app is written
    assert settings.save(loaded, path) and json.loads(path.read_text())["art"] is True


def test_r9_apply_sets_overlay_switch():
    settings.apply(settings.Settings(art=False))
    assert overlay.enabled() is False
    settings.apply(settings.Settings())
    assert overlay.enabled() is True


# ---------------------------------------------------------------- tools/art_pack.py: add, check, help
ART_TOOL = os.path.join(REPO, "tools", "art_pack.py")


@pytest.fixture
def tool(monkeypatch):
    """tools/art_pack.py loaded from its file, as the tests of the other tools do."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("art_pack_under_test", ART_TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def draw(kind, path):
    """One of the pictures `add` meets, drawn here: a plain background, a clear one, a checkerboard, dark lines."""
    from PIL import ImageDraw

    if kind == "clear":
        im = Image.new("RGBA", (120, 90), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse((20, 10, 100, 80), fill=(200, 40, 40, 255))
    elif kind == "checker":
        im = Image.new("RGB", (120, 90), (255, 255, 255))
        pen = ImageDraw.Draw(im)
        for x in range(0, 120, 10):
            for y in range(0, 90, 10):
                if (x // 10 + y // 10) % 2:
                    pen.rectangle((x, y, x + 9, y + 9), fill=(204, 204, 204))
        pen.rectangle((30, 20, 90, 70), fill=(40, 120, 200))
    else:
        im = Image.new("RGB", (120, 90), (255, 255, 255))
        pen = ImageDraw.Draw(im)
        pen.rectangle((20, 10, 100, 80), fill=(230, 180, 40))
        pen.rectangle((20, 10, 100, 80), outline=(20, 20, 90), width=6 if kind == "dark" else 1)
        pen.line((20, 45, 100, 45), fill=(20, 20, 90) if kind == "dark" else (0, 0, 0), width=5)
    im.save(path)
    return str(path)


def folder_files(folder):
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir())}


@pytest.mark.parametrize("kind", ["plain", "clear", "checker", "dark"])
def test_r10_add_matches_reference(kind, tool, ref, tmp_path, capsys):
    picture = draw(kind, tmp_path / f"{kind}.png")
    extra = ["dark"] if kind == "dark" else []
    mine, theirs = tmp_path / "mine", tmp_path / "theirs"
    assert tool.main(["add", str(mine), "GratefulDead", picture, *extra]) == 0
    printed = capsys.readouterr().out.splitlines()
    assert ref.add(str(theirs), "GratefulDead", picture, "both", 1, "dark" if extra else "black") == 0
    expected = capsys.readouterr().out.splitlines()
    assert printed[:-1] == expected[:-1] and len(printed) == len(expected)
    assert printed[-1].startswith(f"added to {mine / 'GratefulDead' / 'pack.json'}.")
    assert "tools/art_pack.py sheet" in printed[-1]
    assert folder_files(mine / "GratefulDead") == folder_files(theirs / "GratefulDead")
    manifest = json.loads((mine / "GratefulDead" / "pack.json").read_text())
    assert manifest["icon"] == f"{kind}-stencil.png"


def test_r10_add_keeps_the_pack_it_adds_to_and_is_read_by_the_reader(tool, tmp_path):
    root = tmp_path / "art"
    assert tool.main(["add", str(root), "Phish", draw("clear", tmp_path / "a.png")]) == 0
    assert tool.main(["add", str(root), "Phish", draw("plain", tmp_path / "b.png"), "sprite"]) == 0
    pack, problems = artpack.inspect("Phish", (str(root),))
    assert problems == []
    assert [s["file"] for s in pack.sprites] == ["b.png", "a.png"]
    assert [s["file"] for s in pack.stencils] == ["a-stencil.png"]


@pytest.mark.parametrize("name", ["../x", ".x", "a/b", "", "a\x01b"], ids=["dotdot", "dot", "slash", "empty", "control"])
def test_r10_bad_collection_writes_nothing(name, tool, tmp_path, capsys):
    root = tmp_path / "art"
    assert tool.main(["add", str(root), name, draw("clear", tmp_path / "a.png")]) == 1
    assert capsys.readouterr().out == f"not a band folder name: {name}\n"
    assert not root.exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.png", "home"]


def test_r10_writes_only_inside_band_folder(tool, tmp_path):
    root = tmp_path / "art"
    picture = draw("plain", tmp_path / "..x.png")  # dots in the picture's name become dashes, then are trimmed
    before = {p for p in tmp_path.rglob("*")}
    assert tool.main(["add", str(root), "Phish", picture]) == 0
    made = {p for p in tmp_path.rglob("*")} - before
    assert made and all(str(p).startswith(str(root)) for p in made)
    assert {p.relative_to(root).parts[0] for p in made if p != root} == {"Phish"}
    assert sorted(p.name for p in (root / "Phish").iterdir()) == ["pack.json", "x-stencil.png", "x.png"]


def test_r10_add_expands_the_root_and_never_defaults_it(tool, tmp_path, empty_home):
    assert tool.main(["add", "~/mine", "Phish", draw("clear", tmp_path / "a.png")]) == 0
    assert (empty_home / "mine" / "Phish" / "pack.json").is_file()
    assert not (empty_home / ".gizzstream").exists()


def test_r10_stencil_needs_one_frame(tool, tmp_path, capsys):
    root = tmp_path / "art"
    assert tool.main(["add", str(root), "Phish", draw("clear", tmp_path / "a.png"), "3"]) == 0
    assert "no stencil" in capsys.readouterr().out
    manifest = json.loads((root / "Phish" / "pack.json").read_text())
    assert manifest["stencils"] == [] and "icon" not in manifest
    assert manifest["sprites"][0]["frames"] == 3
    assert sorted(p.name for p in (root / "Phish").iterdir()) == ["a.png", "pack.json"]
    assert tool.main(["add", str(root), "Phish", draw("clear", tmp_path / "b.png"), "stencil", "3"]) == 0
    assert "no stencil" in capsys.readouterr().out
    assert json.loads((root / "Phish" / "pack.json").read_text())["stencils"] == []


def test_r10_add_refuses_what_it_cannot_use(tool, tmp_path, capsys):
    root = tmp_path / "art"
    broken = tmp_path / "broken.png"
    broken.write_bytes(b"not a picture")
    assert tool.main(["add", str(root), "Phish", str(broken)]) == 1
    assert tool.main(["add", str(root), "Phish", str(tmp_path / "missing.png")]) == 1
    flat = tmp_path / "flat.png"
    Image.new("RGB", (40, 40), (255, 255, 255)).save(flat)
    assert tool.main(["add", str(root), "Phish", str(flat)]) == 1
    assert "nothing left after the background was cut" in capsys.readouterr().out
    assert not root.exists()


@pytest.mark.parametrize("text", ['{"pack": 1, "stencils": [],}', '["a", "b"]', '{"pack": 1, "sprites": "x"}',
                                  '{"pack": 1, "sprites": ["x"]}', '{"pack": 1, "stencils": [1]}'],
                         ids=["trailing-comma", "json-list", "sprites-not-a-list", "sprite-entry-not-an-object",
                              "stencil-entry-not-an-object"])
def test_r10_add_refuses_a_pack_json_it_cannot_use(text, tool, tmp_path, capsys):
    # a missing pack.json starts a new one (the first add in the test above); one that exists but cannot be used is
    # left alone, and nothing is written beside it
    root = tmp_path / "art"
    folder = root / "Phish"
    folder.mkdir(parents=True)
    (folder / "pack.json").write_text(text)
    assert tool.main(["add", str(root), "Phish", draw("clear", tmp_path / "a.png")]) == 1
    assert capsys.readouterr().out == f"pack.json in {folder} is not valid; fix it or remove it\n"
    assert [p.name for p in folder.iterdir()] == ["pack.json"]
    assert (folder / "pack.json").read_text() == text


@pytest.mark.parametrize("how", ["directory", "not-utf8", "permission-denied"])
def test_r10_add_refuses_a_pack_json_it_cannot_read(how, tool, tmp_path, capsys, monkeypatch):
    # the file is there but cannot be read as text: the same refusal, and it is neither replaced nor started over
    root = tmp_path / "art"
    folder = root / "Phish"
    folder.mkdir(parents=True)
    target = folder / "pack.json"
    if how == "directory":
        target.mkdir()
    elif how == "not-utf8":
        target.write_bytes(b"\xff\xfe\x00")
    else:
        target.write_text('{"pack": 1}')
        real_open = open

        def deny(file, *args, **kwargs):
            if os.fspath(file) == str(target):
                raise PermissionError(13, "Permission denied", str(target))
            return real_open(file, *args, **kwargs)

        monkeypatch.setattr("builtins.open", deny)
    picture = draw("clear", tmp_path / "a.png")
    assert tool.main(["add", str(root), "Phish", picture]) == 1
    assert capsys.readouterr().out == f"pack.json in {folder} is not valid; fix it or remove it\n"
    assert [p.name for p in folder.iterdir()] == ["pack.json"]  # nothing written beside it
    if how == "directory":
        assert target.is_dir() and list(target.iterdir()) == []
    elif how == "not-utf8":
        assert target.read_bytes() == b"\xff\xfe\x00"
    else:
        assert target.read_text() == '{"pack": 1}'


def test_r10_add_refusing_a_bad_pack_json_adds_no_files_beside_it(tool, tmp_path):
    root = tmp_path / "art"
    root.mkdir()
    assert tool.main(["add", str(root), "Phish", draw("clear", tmp_path / "a.png")]) == 0
    (root / "Phish" / "pack.json").write_text("{")
    assert tool.main(["add", str(root), "Phish", draw("plain", tmp_path / "b.png")]) == 1
    assert sorted(p.name for p in (root / "Phish").iterdir()) == ["a-stencil.png", "a.png", "pack.json"]
    assert (root / "Phish" / "pack.json").read_text() == "{"


def test_r10_add_usage_errors_exit_2(tool, tmp_path, capsys):
    picture = draw("clear", tmp_path / "a.png")
    assert tool.main(["add", str(tmp_path / "art"), "Phish", picture, "huge"]) == 2
    assert tool.main(["add", str(tmp_path / "art"), "Phish", picture, "0"]) == 2
    assert tool.main(["add", str(tmp_path / "art")]) == 2
    assert tool.main(["nonsense"]) == 2
    assert not (tmp_path / "art").exists()


def test_r10_add_keeps_a_sprite_file_under_the_size_limit(tool, tmp_path):
    from PIL import ImageDraw

    noisy = Image.fromarray(np.random.default_rng(3).integers(0, 255, (700, 700, 4), dtype=np.uint8), "RGBA")
    ImageDraw.Draw(noisy).rectangle((0, 0, 3, 3), fill=(0, 0, 0, 0))
    picture = tmp_path / "noise.png"
    noisy.save(picture)
    root = tmp_path / "art"
    assert tool.main(["add", str(root), "Phish", str(picture), "sprite"]) == 0
    assert (root / "Phish" / "noise.png").stat().st_size <= artpack.MAX_FILE


def clean_root(tmp_path, bands=("Phish",)):
    from PIL import ImageDraw

    shape = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(shape).ellipse((5, 5, 55, 55), fill=(255, 255, 255, 255))
    out = BytesIO()
    shape.save(out, "PNG")
    root = tmp_path / "art"
    for band in bands:
        put_pack(root, band,
                 {"pack": 1, "stencils": [{"file": "s.png", "size": 80}],
                  "sprites": [{"file": "a.png", "frames": 2, "count": 3}]},
                 {"s.png": out.getvalue(), "a.png": png_bytes((40, 20))})
    return root


def test_r11_clean_root_exits_0(tool, tmp_path, capsys):
    root = clean_root(tmp_path, ("Phish", "BillyStrings"))
    assert tool.main(["check", str(root)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("BillyStrings: 1 stencils, 1 sprites, ")
    pack = artpack.pack_for("Phish", (str(root),))
    w, h = pack.sprites[0]["w"], pack.sprites[0]["h"]
    assert lines[1] == f"    sprite  a.png                  {w}x{h} px, 2 frame(s), row of 3"
    assert lines[2] == "    stencil s.png"
    assert lines[3].startswith("Phish: 1 stencils, 1 sprites, ")
    assert lines[-1].startswith("total ") and lines[-1].endswith(" KB on the card")
    assert not any("PROBLEM" in line for line in lines)


def test_r11_kb_is_the_band_folders_file_sizes(tool, tmp_path, capsys):
    root = clean_root(tmp_path)
    (root / "Phish" / "extra.bin").write_bytes(b"x" * 5000)
    expected = round(sum(p.stat().st_size for p in (root / "Phish").iterdir()) / 1024)
    tool.main(["check", str(root)])
    out = capsys.readouterr().out
    assert f"Phish: 1 stencils, 1 sprites, {expected} KB" in out and f"total {expected} KB on the card" in out


BAD_CASES = {
    "stencil-not-png": ({"pack": 1, "stencils": [{"file": "s.png"}]}, {"s.png": b"not a png"}),
    "sprite-bad-number": ({"pack": 1, "sprites": [{"file": "a.png", "speed": "fast"}]}, {"a.png": png_bytes()}),
    "missing-file": ({"pack": 1, "sprites": [{"file": "gone.png"}]}, {}),
    "bad-file-name": ({"pack": 1, "stencils": [{"file": "../s.png"}]}, {}),
    "not-a-list": ({"pack": 1, "stencils": "x"}, {}),
    "not-a-pack": ({"pack": 2}, {}),
    "broken-json": ("{nope", {}),
    "bad-icon": ({"pack": 1, "icon": "gone.png", "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()}),
}


@pytest.mark.parametrize("case", sorted(BAD_CASES))
def test_r11_problems_equal_artpack_log(case, tool, tmp_path, capsys, caplog):
    manifest, files = BAD_CASES[case]
    root = tmp_path / "art"
    put_pack(root, "Test", manifest, files)
    assert tool.main(["check", str(root)]) == 1
    printed = sorted(line.strip()[len("PROBLEM "):] for line in capsys.readouterr().out.splitlines()
                     if line.strip().startswith("PROBLEM "))
    artpack.clear()
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=artpack.logger.name):
        artpack.pack_for("Test", (str(root),))
        artpack.icon_mask("Test", 46, 30, (str(root),))
    logged = sorted(m[len("art pack Test: "):] for m in pack_log_lines(caplog))
    assert printed and printed == logged


def test_r11_bad_icon_reported(tool, tmp_path, capsys):
    root = tmp_path / "art"
    put_pack(root, "Test", {"pack": 1, "icon": "gone.png", "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()})
    assert tool.main(["check", str(root)]) == 1
    out = capsys.readouterr().out
    assert "    PROBLEM icon " in out and "Test: 0 stencils, 1 sprites" in out


def test_r11_check_of_a_missing_root_is_one_plain_line(tool, tmp_path, capsys):
    missing = tmp_path / "missing"
    assert tool.main(["check", str(missing)]) == 1
    assert capsys.readouterr().out == f"no band folder with a pack.json in {missing}\n"
    assert not missing.exists()


def test_r11_no_band_folder_exits_1(tool, tmp_path, capsys):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert tool.main(["check", str(empty)]) == 1
    assert capsys.readouterr().out == f"no band folder with a pack.json in {empty}\n"
    assert tool.main(["check", str(tmp_path / "missing")]) == 1
    (empty / "NoPack").mkdir()
    (empty / ".Hidden").mkdir()
    (empty / ".Hidden" / "pack.json").write_text("{}")
    assert tool.main(["check", str(empty)]) == 1


def test_r11_a_root_that_is_one_pack_is_not_read(tool, tmp_path, capsys):
    one = tmp_path / "Phish"
    put_pack(tmp_path, "Phish", {"pack": 1, "sprites": [{"file": "a.png"}]}, {"a.png": png_bytes()})
    assert tool.main(["check", str(one)]) == 1
    assert capsys.readouterr().out == f"no band folder with a pack.json in {one}\n"


def test_r11_reads_root_alone(tool, tmp_path, capsys, empty_home):
    root = tmp_path / "art"
    put_pack(root, "GratefulDead", {"pack": 1, "sprites": [{"file": "m.png"}]}, {"m.png": png_bytes()})
    put_pack(empty_home / ".gizzstream" / "art", "GratefulDead",
             {"pack": 1, "sprites": [{"file": "p.png"}]}, {"p.png": png_bytes()})
    assert tool.main(["check", str(root)]) == 0
    out = capsys.readouterr().out
    assert "GratefulDead: 0 stencils, 1 sprites" in out and "m.png" in out and "p.png" not in out


def test_r11_main_restores_artpack_log_level(tool, tmp_path):
    logger = logging.getLogger(artpack.logger.name)
    original = tool.check
    try:
        for before in (logging.NOTSET, logging.INFO):
            logger.setLevel(before)
            seen = []

            def spy(root, _seen=seen):
                _seen.append(logger.level)
                return original(root)

            tool.check = spy
            assert tool.main(["check", str(clean_root(tmp_path))]) == 0
            assert seen == [logging.ERROR]
            assert logger.level == before
            assert tool.main(["check", str(tmp_path / "nothing")]) == 1  # a refusal
            assert logger.level == before
            assert tool.main(["check"]) == 2  # a usage error
            assert logger.level == before
            assert tool.main(["--help"]) == 0
            assert logger.level == before
    finally:
        tool.check = original
        logger.setLevel(logging.NOTSET)


def test_r11_main_restores_the_log_level_when_a_command_raises(tool, tmp_path, monkeypatch):
    logger = logging.getLogger(artpack.logger.name)
    monkeypatch.setattr(tool, "check", lambda root: 1 / 0)
    try:
        logger.setLevel(logging.INFO)
        with pytest.raises(ZeroDivisionError):
            tool.main(["check", str(tmp_path)])
        assert logger.level == logging.INFO
    finally:
        logger.setLevel(logging.NOTSET)


def test_r14_help_names_the_flow(tool, capsys, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["art_pack.py"])  # a bare call reads sys.argv
    for argv in (["--help"], [], None):
        assert tool.main(argv) == 0
        text = capsys.readouterr().out
        for word in ("add", "sheet", "push", "check"):
            assert f"art_pack.py {word}" in text
        assert text.index("art_pack.py add") < text.index("art_pack.py sheet") < text.index("art_pack.py push")
        assert "~/.venvs/gizzstream/bin/python" in text
        assert "Terminal" in text and "not over SSH" in text


# ---------------------------------------------------------------- the tool: sheet
def test_r12_sheet_writes_png(tool, tmp_path, capsys):
    root = clean_root(tmp_path, ("Phish", "GratefulDead"))
    out = tmp_path / "sheet.png"
    assert tool.main(["sheet", str(root), str(out)]) == 0
    assert capsys.readouterr().out.strip() == f"wrote {out}"
    with Image.open(out) as im:
        assert im.size[0] % 2 == 0 and im.size[1] == 2 * 2 * (viz.H + tool.GAP)  # two band rows, drawn at x2
        assert im.size[0] >= 2 * (viz.W + tool.GAP)
        assert im.getbbox() is not None
    assert artpack.PREVIEW_ROOTS is None


def test_r12_sheet_first_tile_is_the_stencil_over_its_scene(tool, tmp_path):
    # One band, one stencil: the first tile of the row is the first stencil scene at t=24, drawn by hand here and
    # enlarged as the sheet does, and it is not the same scene drawn without the art.
    root = clean_root(tmp_path)
    out = tmp_path / "sheet.png"
    assert tool.main(["sheet", str(root), str(out), "--look", "now"]) == 0
    band, date = "Phish", tool.SHEET_DATE
    name = next(n for n in scenes.band_scenes(band) if n in overlay.SHIFT or n in overlay.GLOW)
    pack = artpack.pack_for(band, (str(root), artpack.BUILTIN_ROOT))
    art = overlay.prepare(pack)
    over = overlay.Overlay(art, name, band, date)
    over.stencils = [art.stencils[0]]

    def tile(ov):
        scene = viz.make_scene(name, band, date, theme.show_colors(band, date))
        return viz.to_panel(screens.scene_frame(scene, 24.0, ov)).convert("RGB").resize(
            (2 * viz.W, 2 * viz.H), Image.NEAREST)

    with Image.open(out) as sheet:
        box = (tool.GAP, tool.GAP, tool.GAP + 2 * viz.W, tool.GAP + 2 * viz.H)  # tile 0 of row 0, at x2
        got = sheet.convert("RGB").crop(box)
    assert got.tobytes() == tile(over).tobytes()
    assert got.tobytes() != tile(None).tobytes()


def test_r12_sheet_band_without_a_pack_is_one_row_of_bare_scenes(tool, tmp_path, capsys):
    # pack.json is there but holds no usable pack ("pack": 2): the row is the scenes drawn from the band's own art
    root = tmp_path / "art"
    put_pack(root, "Nobody", {"pack": 2})
    out = tmp_path / "sheet.png"
    assert tool.main(["sheet", str(root), str(out), "--look", "now"]) == 0
    assert capsys.readouterr().out.strip() == f"wrote {out}"
    bare = [n for n in scenes.band_scenes("Nobody") if n in overlay.BARE]
    assert bare
    with Image.open(out) as sheet:
        assert sheet.size == (2 * len(bare) * (viz.W + tool.GAP), 2 * (viz.H + tool.GAP))
        assert sheet.getbbox() is not None


def test_sheet_unwritable_output_is_one_plain_line(tool, tmp_path, capsys):
    root = clean_root(tmp_path, ("Phish",))
    out = tmp_path / "missing-folder" / "sheet.png"
    assert tool.main(["sheet", str(root), str(out)]) == 1
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith("cannot write ") and "missing-folder" in lines[0]
    assert artpack.PREVIEW_ROOTS is None


def test_add_unwritable_output_is_one_plain_line(tool, tmp_path, capsys):
    root = tmp_path / "mine"
    root.mkdir()
    (root / "Phish").write_text("a file where the band folder should be")
    assert tool.main(["add", str(root), "Phish", draw("clear", tmp_path / "a.png")]) == 1
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith("cannot write ") and "Phish" in lines[0]


def test_r12_sheet_with_no_band_folder_exits_1(tool, tmp_path, capsys):
    assert tool.main(["sheet", str(tmp_path), str(tmp_path / "s.png")]) == 1
    assert capsys.readouterr().out.strip() == f"no band folder with a pack.json in {tmp_path}"
    assert not (tmp_path / "s.png").exists()


def test_r12_reads_root_then_builtin_only(tool, tmp_path, empty_home, monkeypatch):
    # The owner's art folder in $HOME holds a pack for the same band; the sheet must never open it.
    home_art = empty_home / ".gizzstream" / "art"
    put_pack(home_art, "Phish", {"pack": 1, "title": "Poisoned", "sprites": [{"file": "p.png"}]},
             {"p.png": png_bytes()})
    root = clean_root(tmp_path, ("Phish",))
    folders = []
    real = artpack._read_root

    def spy(collection, index, folder):
        folders.append(folder)
        return real(collection, index, folder)

    monkeypatch.setattr(artpack, "_read_root", spy)
    assert tool.main(["sheet", str(root), str(tmp_path / "s.png")]) == 0
    assert folders and all(
        f in (os.path.join(str(root), "Phish"), os.path.join(artpack.BUILTIN_ROOT, "Phish")) for f in folders)
    assert folders[0] == os.path.join(str(root), "Phish")
    assert not any(str(home_art) in f for f in folders)


def test_r12_sheet_resets_preview_after_error(tool, tmp_path, monkeypatch):
    root = clean_root(tmp_path)
    seen = []

    def fail(band):
        seen.append(artpack.PREVIEW_ROOTS)
        raise RuntimeError("drawing failed")

    monkeypatch.setattr(tool, "_sheet_row", fail)
    with pytest.raises(RuntimeError):
        tool.main(["sheet", str(root), str(tmp_path / "s.png")])
    assert seen == [(str(root), artpack.BUILTIN_ROOT)]
    assert artpack.PREVIEW_ROOTS is None


# ---------------------------------------------------------------- the tool: push
class RunRecorder:
    """Stands in for subprocess.run: records each argv and answers with the next code (0 once they run out).
    Given `printed` (a function returning all that was printed so far), it also records, at the moment of each call,
    the last `$ ` line printed: `shown[i]` is the line that was on screen when `calls[i]` ran."""

    def __init__(self, codes=(), missing=(), printed=None):
        self.calls, self.codes, self.missing, self.printed, self.shown = [], list(codes), missing, printed, []

    def __call__(self, argv, **kwargs):
        assert isinstance(argv, list) and not kwargs  # a list, no shell, no check=True
        self.calls.append(argv)
        if self.printed:
            self.shown.append(([ln for ln in self.printed().splitlines() if ln.startswith("$ ")] or [None])[-1])
        if argv[0] in self.missing:
            raise FileNotFoundError(argv[0])
        return types.SimpleNamespace(returncode=self.codes.pop(0) if self.codes else 0)


HOST = "gizz@box.local"


def pushed(tool, root, run, *extra, host=HOST):
    return tool.main(["push", str(root), host, *extra], run=run)


def test_r13_push_argv_exact(tool, tmp_path, capsys):
    root = clean_root(tmp_path)
    run = RunRecorder()
    assert pushed(tool, root, run) == 0
    assert run.calls == [
        ["rsync", "-av", "--delete", str(root) + "/", "gizz@box.local:.gizzstream/art/"],
        ["ssh", "gizz@box.local", "sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]]
    assert capsys.readouterr().out.splitlines()[-1] == "pushed; the box is restarting"


def test_r13_source_is_absolute_even_for_a_relative_root(tool, tmp_path, monkeypatch):
    clean_root(tmp_path)
    monkeypatch.chdir(tmp_path)
    run = RunRecorder()
    assert tool.main(["push", "art", HOST, "--dry-run"], run=run) == 0
    assert run.calls[0][-2] == str(tmp_path / "art") + "/"


def test_r13_stops_on_bad_pack(tool, tmp_path, capsys):
    root = clean_root(tmp_path)
    (root / "Phish" / "a.png").write_bytes(b"not a png")
    run = RunRecorder()
    assert pushed(tool, root, run) == 1
    assert run.calls == []
    out = capsys.readouterr().out
    assert "PROBLEM" in out and out.splitlines()[-1] == "check found problems; nothing pushed"


def test_r13_refuses_root_without_packs(tool, tmp_path, capsys):
    (tmp_path / "Phish").mkdir()  # a band folder with no pack.json
    run = RunRecorder()
    assert pushed(tool, tmp_path, run) == 1
    assert run.calls == []
    assert capsys.readouterr().out.strip() == f"no band folder with a pack.json in {tmp_path}; nothing pushed"


def test_r13_refuses_a_root_that_is_one_pack(tool, tmp_path, capsys):
    put_pack(tmp_path, ".", {"pack": 1}, {})
    run = RunRecorder()
    assert pushed(tool, tmp_path, run) == 1
    assert run.calls == []


@pytest.mark.parametrize("dry", [False, True])
def test_r13_delete_only_on_art_folder(tool, tmp_path, dry):
    root = clean_root(tmp_path)
    run = RunRecorder()
    assert pushed(tool, root, run, *(["--dry-run"] if dry else [])) == 0
    with_delete = [c for c in run.calls if "--delete" in c]
    assert len(with_delete) == 1 and with_delete[0][0] == "rsync"
    assert with_delete[0][-1] == f"{HOST}:.gizzstream/art/"
    assert all("--delete" not in c for c in run.calls if c is not with_delete[0])


def test_r13_dry_run(tool, tmp_path, capsys):
    root = clean_root(tmp_path)
    run = RunRecorder()
    assert pushed(tool, root, run, "--dry-run") == 0
    assert run.calls == [["rsync", "-av", "--delete", "-n", str(root) + "/", f"{HOST}:.gizzstream/art/"]]
    assert capsys.readouterr().out.splitlines()[-1] == "dry run: nothing copied, the box was not restarted"


def test_r13_refused_restart_exits_1(tool, tmp_path, capsys):
    root = clean_root(tmp_path)
    run = RunRecorder(codes=[0, 1])
    assert pushed(tool, root, run) == 1
    assert len(run.calls) == 2
    assert capsys.readouterr().out.splitlines()[-1] == "The box did not restart: use Menu > Restart on the box."


def test_r13_rsync_failure_no_restart(tool, tmp_path, capsys):
    root = clean_root(tmp_path)
    run = RunRecorder(codes=[23])
    assert pushed(tool, root, run) == 1
    assert [c[0] for c in run.calls] == ["rsync"]
    assert capsys.readouterr().out.splitlines()[-1] == "rsync failed (exit 23); the box was not restarted"


@pytest.mark.parametrize("tool_name", ["rsync", "ssh"])
def test_r13_missing_tool_exits_1(tool, tmp_path, capsys, tool_name):
    root = clean_root(tmp_path)
    run = RunRecorder(missing=(tool_name,))
    assert pushed(tool, root, run) == 1
    assert capsys.readouterr().out.splitlines()[-1] == f"{tool_name} not found"


@pytest.mark.parametrize("host", ["-oProxyCommand=x@h", "box.local", "a@-b", "-a@b", "a@", "@b", "a b@c", "a@b;c",
                                  "a@b/c", "é@b", ""])
def test_r13_bad_host_exits_2(tool, tmp_path, host):
    root = clean_root(tmp_path)
    run = RunRecorder()
    assert pushed(tool, root, run, host=host) == 2
    assert run.calls == []


def test_r13_prints_each_command(tool, tmp_path, capsys):
    root = clean_root(tmp_path)
    run = RunRecorder(printed=lambda: sys.stdout.getvalue())  # capsys's own stream, read without emptying it
    assert pushed(tool, root, run) == 0
    assert len(run.calls) == 2
    assert run.shown == ["$ " + shlex.join(c) for c in run.calls]  # each was printed before its program ran
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("$ ")]
    assert lines == ["$ " + shlex.join(c) for c in run.calls]
    assert lines[0].startswith("$ rsync -av --delete ") and lines[1].startswith("$ ssh gizz@box.local sudo -n ")


# ---------------------------------------------------------------- the band frames of the design (row 2)
def _load_design(name):
    """One file of the design folder as a module nobody else can import; no bytecode file is written there."""
    wrote = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, os.path.join(DESIGN, name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.dont_write_bytecode = wrote


@pytest.fixture(scope="module")
def render(ref):
    """The design's `render_viz2`, loaded for its `run` and `SHOWS` only; `band_sheets` is never called.

    It imports `gizz_art` and `gizz_viz2` by their plain names, so the two stand in `sys.modules` while it loads.
    """
    v2 = _load_design("gizz_viz2")
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(sys.modules, "gizz_art", ref)
        patch.setitem(sys.modules, "gizz_viz2", v2)
        return _load_design("render_viz2")


BANDS = ("BillyStrings", "GratefulDead", "KingGizzardAndTheLizardWizard", "Phish", "WidespreadPanic")


def port_tile(render, art, band, name, t, stencil=None, sprite=None):
    """One overlay tile of a band frame, as `render_viz2.overlay_frame` makes it but drawn by the repo's code."""
    date = render.SHOWS[band][0]
    sc = viz.make_scene(name, band, date, theme.show_colors(band, date))
    ov = overlay.Overlay(art, name, band, date)
    if stencil is not None and ov.stencils:
        ov.stencils = [art.stencils[stencil % len(art.stencils)]]
    if sprite is not None and ov.sprites:
        ov.sprites = [art.sprites[sprite % len(art.sprites)]]
    render.run(sc, t)  # history scenes build up by stepping, as on the box
    return np.asarray(viz.to_panel(screens.scene_frame(sc, t, ov)))


@pytest.mark.parametrize("band", BANDS)
def test_r3_band_sheet_row_matches_reference(band, render):
    art = overlay.prepare(artpack.pack_for(band, roots=(artpack.BUILTIN_ROOT,)))
    takes = [n for n in scenes.band_scenes(band) if n in overlay.SHIFT or n in overlay.GLOW]
    second, third = takes[1 % len(takes)], takes[2 % len(takes)]
    row = [port_tile(render, art, band, takes[0], 11.0, 0), port_tile(render, art, band, takes[0], 24.0, 0),
           port_tile(render, art, band, second, 24.0, 1), port_tile(render, art, band, third, 24.0, 0),
           port_tile(render, art, band, takes[0], 60.0, None, 0), port_tile(render, art, band, second, 62.0, None, 1),
           port_tile(render, art, band, third, 64.0, None, 2)]
    sheet = np.asarray(Image.open(os.path.join(DESIGN, "frames", f"band-{band}.png")).convert("RGB"))
    wanted = sheet[viz.H:2 * viz.H].astype(np.int16)
    assert wanted.shape[0] == viz.H and wanted.shape[1] >= len(row) * viz.W
    row += [np.zeros((viz.H, viz.W, 3), np.uint8)] * (wanted.shape[1] // viz.W - len(row))  # blank tiles, as drawn
    got = np.hstack(row).astype(np.int16)
    assert got.shape == wanted.shape
    assert np.abs(got - wanted).mean() < 2, f"{band}: mean difference {np.abs(got - wanted).mean():.3f}/255"


# ---------------------------------------------------------------- speed: the port against the design
SPEED_RUNS, SPEED_FRAMES = 5, 200
# kind -> (scene, first t, step): the stencil kinds draw inside the stencil window, the parade inside the parade's
SPEED_KINDS = {"shift": ("swirl", 20.0, 0.1), "hard": ("lino", 20.0, 0.1), "glow": ("trails", 20.0, 0.1),
               "sprites": ("swirl", 46.0, 0.15)}


@pytest.mark.parametrize("kind", list(SPEED_KINDS))
def test_r16_overlay_within_2x_reference(kind, ref, dead_art, capsys):
    # Both sides run the same inputs, interleaved, so a busy moment hits both; the best of five runs stands for
    # each, and only their ratio is judged, never an absolute time.
    name, first, step = SPEED_KINDS[kind]
    scene = viz.make_scene(name, DEAD, DEAD_DATE, theme.band(DEAD)[2])
    frames = []
    for i in range(SPEED_FRAMES):
        t = first + i * step
        idx = np.array(scene.frame(t))
        frames.append((t, idx, ambient_base(scene, idx)))
    mine = overlay.Overlay(dead_art, name, DEAD, DEAD_DATE)
    theirs = ref.Overlay(dead_art, name, DEAD, DEAD_DATE)
    assert mine.hard == (kind == "hard") and bool(mine.stencils if kind != "sprites" else mine.sprites)

    def per_frame(ov):
        work = [(t, idx.copy(), clone(base)) for t, idx, base in frames]  # fresh: both calls change their inputs
        gc.collect()
        began = time.perf_counter()
        made = [(ov.index(idx, t), ov.paint(image, t)) for t, idx, image in work]
        spent = 1000 * (time.perf_counter() - began) / SPEED_FRAMES
        if kind == "sprites":
            drew = any(image.tobytes() != base.tobytes() for (_, image), (_, _, base) in zip(made, frames))
        else:
            drew = any(not np.array_equal(index, orig) for (index, _), (_, orig, _) in zip(made, frames))
        assert drew, f"{kind}: the timed frames drew nothing"  # a timing of an idle overlay would prove nothing
        return spent

    best_ref = best_port = float("inf")
    for _ in range(SPEED_RUNS):
        best_ref = min(best_ref, per_frame(theirs))
        best_port = min(best_port, per_frame(mine))
    with capsys.disabled():
        print(f"\nR16 {kind}: reference {best_ref:.2f} ms, port {best_port:.2f} ms per frame")
    assert best_port <= 2 * best_ref, f"{kind}: port {best_port:.2f} ms against reference {best_ref:.2f} ms"


# ---------------------------------------------------------------- original art only
def test_r17_no_new_art_files(tmp_path):
    art = os.path.join(REPO, "timemachine", "ui", "art")
    on_disk = sorted(os.path.relpath(os.path.join(folder, f), art) for folder, _, files in os.walk(art) for f in files)
    assert sum(f.endswith(".png") for f in on_disk) == 22 and sum(f.endswith("pack.json") for f in on_disk) == 5
    assert len(on_disk) == 27 and sorted(os.listdir(art)) == list(BANDS)
    with open(os.path.join(REPO, "setup.py"), encoding="utf-8") as f:
        listed = sorted(line.strip().strip(",").strip('"')[len("ui/art/"):] for line in f
                        if line.strip().startswith('"ui/art/'))
    assert listed == on_disk  # what ships is what is in the folder
