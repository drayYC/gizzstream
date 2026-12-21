"""The new UI's display and renderer: what reaches the panel, and when.

Nothing here sleeps: the display and the renderer take a clock, and FakeBlockST7735R (conftest.py)
moves the fake clock by the time a push is said to take.
"""
import logging
import importlib.util
import math
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw

from timemachine.ui import anim
from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod
from timemachine.ui import prebuild, records, screens, theme, viz

from . import ui_samples as samples

ROOT = Path(__file__).resolve().parent.parent
DISPLAY_FILE = ROOT / "timemachine" / "ui" / "display.py"
HARDWARE_MODULES = ("board", "digitalio", "adafruit_rgb_display", "gpiozero", "mpv", "spidev", "RPi")
PANEL_BOX = (0, 0, 127, 159)  # a whole frame, in the driver's portrait order, for both rotations
TO_PANEL = viz.to_panel  # kept apart, so that a test of the dither does not follow a change made to viz

SHOW = ("GratefulDead", (5, 8, 1977))


# --- helpers ----------------------------------------------------------------------------------------


def gpiozero():
    return sys.modules["gpiozero"]


def st7735():
    return sys.modules["adafruit_rgb_display.st7735"]


def expected565(rgb):
    """Pack 8-bit RGB made of exact 565 levels into big-endian values, by rounding (the code under test shifts)."""
    wide = np.asarray(rgb).astype(np.uint16)
    r = np.rint(wide[..., 0] * 31 / 255).astype(np.uint16)
    g = np.rint(wide[..., 1] * 63 / 255).astype(np.uint16)
    b = np.rint(wide[..., 2] * 31 / 255).astype(np.uint16)
    return ((r << 11) | (g << 5) | b).astype(">u2")


def wire(landscape, rotation):
    """What the driver is sent for these landscape rows: the same turn that viz.to_panel_bytes makes."""
    return np.rot90(landscape, 1 if rotation == 90 else 3).tobytes()


def pattern(h, w, seed=1):
    """Pseudo-random RGB565 values for a region of h rows and w columns."""
    return np.random.default_rng(seed).integers(0, 65536, (h, w)).astype(">u2")


def new_display(panel, fake_clock, **kwargs):
    kwargs.setdefault("psychedelic_row", False)
    kwargs.setdefault("bgr", False)
    kwargs.setdefault("brightness", 0.8)  # the light asserts below were written at 0.8; Display itself defaults to 0.65
    kwargs.setdefault("light", gpiozero().PWMLED(19))
    return display_mod.Display(panel=panel, clock=fake_clock, **kwargs)


def with_picture(make_panel, fake_clock, rotation=90, offset=0, **kwargs):
    """A display whose first picture (black) is already on the panel. Returns (display, panel)."""
    panel = make_panel(rotation=rotation, offset=offset)
    disp = new_display(panel, fake_clock, upside_down=rotation == 270, psychedelic_row=bool(offset), **kwargs)
    assert disp.push(bytes(2 * 160 * 128), 0, 0, 160, 128)
    return disp, panel


@pytest.fixture(scope="module", autouse=True)
def shared_records():
    """Each distinct record picture is drawn once for the whole file, and every caller gets its own copy.

    Drawing a record (a rotation, a resize and the sheen) is the dearest step of a frame, and the code under test and the
    reference pictures draw the same ones again and again. The key holds the art's pixels, the angle and every other
    argument, so a frame at another angle, show or colour is still drawn for real, and a counter placed over `anim.record`
    inside a test still sees every call of the renderer.
    """
    patch = pytest.MonkeyPatch()
    made = {}

    def sharing(real):
        def shared(tex, *args, **kwargs):
            key = (real.__name__, hash(tex.tobytes()), tex.size, tex.mode, repr(args), repr(sorted(kwargs.items())))
            if key not in made:
                made[key] = real(tex, *args, **kwargs)
            return made[key].copy()

        return shared

    shared_record, shared_zoomed = sharing(records.record), sharing(records.zoomed_record)
    for module in (records, anim, screens):
        patch.setattr(module, "record", shared_record)
    for module in (records, screens):
        patch.setattr(module, "zoomed_record", shared_zoomed)
    yield
    patch.undo()


@pytest.fixture(scope="module")
def swirl():
    """A full swirl frame: the index image, its dithered RGB, and the scene (for to_panel_bytes)."""
    collection, date = SHOW
    scene = viz.make_scene("swirl", collection, date, theme.band(collection)[2])
    idx = scene.frame(1.0).copy()
    return scene, idx, viz.to_rgb(scene, idx)


# --- S1: the same panel as the classic screen -------------------------------------------------------


@pytest.mark.parametrize(
    "upside_down, psychedelic_row, bgr",
    [(False, False, False), (False, True, True), (True, False, True), (True, True, False)],
    ids=["90", "90-offset-bgr", "270-bgr", "270-offset"],
)
def test_panel_arguments(upside_down, psychedelic_row, bgr):
    built = st7735().ST7735R.instances
    before = len(built)
    disp = display_mod.Display(upside_down=upside_down, psychedelic_row=psychedelic_row, bgr=bgr)
    assert len(built) == before + 1
    driver = built[-1]
    offset = 1 if psychedelic_row else 0
    assert driver.spi == "fake-spi"
    assert driver.rotation == (270 if upside_down else 90)
    assert (driver.width, driver.height) == (128 + offset, 160 + offset)
    assert driver.options["cs"] is None
    assert driver.options["dc"].args == ("D24",)
    assert driver.options["rst"].args == ("D25",)
    assert driver.options["baudrate"] == 40000000
    assert (driver.options["x_offset"], driver.options["y_offset"]) == (offset, offset)
    assert driver.options["bgr"] is bgr
    assert disp.panel is driver


def test_panel_arguments__flags_come_from_the_file_when_not_given(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".screen_desc").write_text("psychedelic_row : true\nbgr: true\n")
    disp = display_mod.Display()
    options = disp.panel.options
    assert (disp.panel.width, disp.panel.height) == (129, 161)
    assert options["x_offset"] == options["y_offset"] == 1
    assert options["bgr"] is True


@pytest.fixture
def desc_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path / ".screen_desc"


FALSE = {"psychedelic_row": False, "bgr": False}


def test_screen_flags__no_file(desc_home):
    assert not desc_home.exists()
    assert display_mod.screen_flags() == FALSE


def test_screen_flags__no_home(monkeypatch):
    monkeypatch.delenv("HOME")
    assert display_mod.screen_flags() == FALSE


def test_screen_flags__psychedelic_row_true(desc_home):
    desc_home.write_text("psychedelic_row : true\n")
    assert display_mod.screen_flags() == {"psychedelic_row": True, "bgr": False}


def test_screen_flags__bgr_true(desc_home):
    desc_home.write_text("bgr: true\n")
    assert display_mod.screen_flags() == {"psychedelic_row": False, "bgr": True}


def test_screen_flags__psychedelic_row_false(desc_home):
    desc_home.write_text("psychedelic_row : false\nbgr: true\n")
    assert display_mod.screen_flags() == {"psychedelic_row": False, "bgr": True}


def test_screen_flags__bgr_false(desc_home):
    desc_home.write_text("bgr: false\npsychedelic_row: true\n")
    assert display_mod.screen_flags() == {"psychedelic_row": True, "bgr": False}


def test_screen_flags__capitals(desc_home):
    # `true` and the start of the bgr line may be in any case; the word psychedelic_row is matched as written, as today.
    desc_home.write_text("BGR: TRUE\npsychedelic_row: TRUE\n")
    assert display_mod.screen_flags() == {"psychedelic_row": True, "bgr": True}
    desc_home.write_text("PSYCHEDELIC_ROW: true\n")
    assert display_mod.screen_flags() == FALSE


def test_screen_flags__another_word_before_psychedelic_row(desc_home):
    # psychedelic_row is found anywhere in a line; bgr only at the start of one.
    desc_home.write_text("# psychedelic_row: true\n")
    assert display_mod.screen_flags() == {"psychedelic_row": True, "bgr": False}
    desc_home.write_text("# bgr: true\n")
    assert display_mod.screen_flags() == FALSE


def test_screen_flags__an_unreadable_file_is_false(desc_home):
    desc_home.mkdir()  # exists, but cannot be read as a file
    assert display_mod.screen_flags() == FALSE


# --- S1: controls.py keeps the classic behaviour ------------------------------------------------------


def classic_screen(desc):
    from timemachine import controls

    return controls.screen(desc)


def test_classic_screen_unchanged__a_key_already_set_is_not_read_or_logged(desc_home, caplog):
    desc_home.write_text("psychedelic_row: true\nbgr: true\n")
    desc = {"upside_down": False, "psychedelic_row": False, "bgr": False}
    with caplog.at_level(logging.INFO):
        classic_screen(desc)
    assert desc == {"upside_down": False, "psychedelic_row": False, "bgr": False}
    assert not [r for r in caplog.records if r.getMessage() in ("psychedelic_row False", "bgr False", "psychedelic_row True", "bgr True")]


def test_classic_screen_unchanged__the_file_gives_the_results_and_two_log_lines(desc_home, caplog):
    desc_home.write_text("psychedelic_row: true\nbgr: true\n")
    desc = {"upside_down": False}
    with caplog.at_level(logging.INFO):
        scr = classic_screen(desc)
    assert (desc["psychedelic_row"], desc["bgr"]) == (True, True)
    messages = [r.getMessage() for r in caplog.records if r.name == "timemachine.controls"]
    assert "psychedelic_row True" in messages and "bgr True" in messages
    assert (scr.disp.options["x_offset"], scr.disp.options["y_offset"], scr.disp.options["bgr"]) == (1, 1, True)


def test_classic_screen_unchanged__without_a_file_both_are_false(desc_home, caplog):
    desc = {"upside_down": True}
    with caplog.at_level(logging.INFO):
        classic_screen(desc)
    assert (desc["psychedelic_row"], desc["bgr"]) == (False, False)
    messages = [r.getMessage() for r in caplog.records if r.name == "timemachine.controls"]
    assert "psychedelic_row False" in messages and "bgr False" in messages


def test_classic_screen_unchanged__controls_imports_only_screen_flags():
    import ast

    tree = ast.parse((ROOT / "timemachine" / "controls.py").read_text())
    from_ui = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and (n.module or "").startswith("timemachine.ui")]
    assert [(n.module, [a.name for a in n.names]) for n in from_ui] == [("timemachine.ui.display", ["screen_flags"])]
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Import) and any(a.name.startswith("timemachine.ui") for a in n.names)]


# --- S1: import-light ---------------------------------------------------------------------------------

IMPORT_PROBE = """
import importlib
import sys

sys.path.insert(0, sys.argv[2])
module = importlib.import_module("timemachine.ui.display")
module.screen_flags()
heavy = sorted(n for n in sys.modules if n.split(".")[0] in sys.argv[1].split(","))
assert not heavy, "loaded on import: %s" % heavy
others = sorted(n for n in sys.modules if n.startswith("timemachine") and n not in
                ("timemachine", "timemachine.ui", "timemachine.ui.display"))
assert not others, "other timemachine modules loaded: %s" % others
print("ok")
"""


def display_source():
    return DISPLAY_FILE.read_text()


def test_display_imports_light(tmp_path):
    # A copy of the package holding only display.py, in a fresh interpreter: nothing else can be what it loads.
    tree = tmp_path / "tree"
    (tree / "timemachine" / "ui").mkdir(parents=True)
    (tree / "timemachine" / "__init__.py").write_text("")
    (tree / "timemachine" / "ui" / "__init__.py").write_text("")
    (tree / "timemachine" / "ui" / "display.py").write_text(display_source())
    heavy = ",".join(("numpy", "PIL") + HARDWARE_MODULES)
    result = subprocess.run(
        [sys.executable, "-I", "-c", IMPORT_PROBE, heavy, str(tree)],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert result.stdout == "ok\n"


# --- S2: where a region lands -------------------------------------------------------------------------

BOXES = {
    "full": ((0, 0, 160, 128), {90: (0, 0, 127, 159), 270: (0, 0, 127, 159)}),
    "spin": ((84, 0, 76, 66), {90: (0, 0, 65, 75), 270: (62, 84, 127, 159)}),
    "collecting": ((3, 103, 22, 22), {90: (103, 135, 124, 156), 270: (3, 3, 24, 24)}),
    "collecting_last_slot": ((117, 103, 22, 22), {90: (103, 21, 124, 42), 270: (3, 117, 24, 138)}),
}


@pytest.mark.parametrize("rotation", [90, 270])
@pytest.mark.parametrize("name", list(BOXES))
def test_panel_rect(name, rotation):
    box, expected = BOXES[name]
    assert display_mod.panel_rect(*box, rotation) == expected[rotation]


@pytest.mark.parametrize(
    "box",
    [(-1, 0, 10, 10), (0, -1, 10, 10), (150, 0, 11, 10), (0, 120, 10, 9), (0, 0, 161, 128), (0, 0, 0, 5), (0, 0, 5, 0)],
)
def test_panel_rect__outside_the_picture_raises(box):
    with pytest.raises(ValueError):
        display_mod.panel_rect(*box, 90)


def test_panel_rect__only_90_and_270():
    with pytest.raises(ValueError):
        display_mod.panel_rect(0, 0, 10, 10, 180)


# --- S2, S3: bytes of a push ----------------------------------------------------------------------------

OFFSETS = [pytest.param(0, id="no-offset"), pytest.param(1, id="offset")]


@pytest.mark.parametrize("offset", OFFSETS)
@pytest.mark.parametrize("rotation", [90, 270])
def test_partial_push_bytes(rotation, offset, make_panel, fake_clock):
    disp, panel = with_picture(make_panel, fake_clock, rotation, offset)
    region = pattern(66, 76)  # the spin box (84, 0, 76, 66): 66 rows of 76 pixels
    assert disp.push(region.tobytes(), 84, 0, 76, 66) is True
    rect, data = panel.blocks[-1]
    # The rectangle is the unshifted one: the driver adds the offset itself.
    assert rect == {90: (0, 0, 65, 75), 270: (62, 84, 127, 159)}[rotation]
    assert data == np.rot90(region, 1 if rotation == 90 else 3).tobytes()
    expected = np.zeros((128, 160), ">u2")
    expected[0:66, 84:160] = region
    assert np.array_equal(panel.picture, expected)
    assert np.array_equal(disp.shown, expected)


@pytest.mark.parametrize("offset", OFFSETS)
@pytest.mark.parametrize("rotation", [90, 270])
def test_full_push_bytes(rotation, offset, make_panel, fake_clock, swirl):
    scene, idx, rgb = swirl
    disp, panel = with_picture(make_panel, fake_clock, rotation, offset)
    # The dithered frame, packed, is what the engine's own bytes are: nothing is dithered a second time.
    assert disp.push(display_mod.pack565(rgb).tobytes(), 0, 0, 160, 128)
    rect, data = panel.blocks[-1]
    assert rect == PANEL_BOX
    assert data == viz.to_panel_bytes(scene, idx, rotation)
    assert np.array_equal(panel.picture, expected565(rgb))


def test_pack565__levels_of_both_conversions_come_back(swirl):
    scene, idx, rgb = swirl
    assert np.array_equal(display_mod.pack565(rgb), expected565(rgb))
    picture = TO_PANEL(Image.fromarray(rgb))
    assert np.array_equal(display_mod.pack565(picture), expected565(np.asarray(picture)))
    assert display_mod.pack565(rgb).dtype == np.dtype(">u2")


def test_push_image__is_dithered_once_and_anchored_to_the_screen(make_panel, fake_clock):
    disp, panel = with_picture(make_panel, fake_clock)
    rng = np.random.default_rng(3)
    im = Image.fromarray(rng.integers(0, 256, (30, 50, 3)).astype(np.uint8))
    assert disp.push_image(im, 10, 6)
    # to_panel with the box's own corner: the pattern of the whole screen, not one that starts at the box.
    expected = expected565(np.asarray(TO_PANEL(im, 10, 6)))
    rect, data = panel.blocks[-1]
    assert rect == display_mod.panel_rect(10, 6, 50, 30, 90)
    assert data == wire(expected, 90)
    assert np.array_equal(panel.picture[6:36, 10:60], expected)


def test_push_rotated__panel_order_data_lands_on_the_same_pixels(make_panel, fake_clock):
    disp, panel = with_picture(make_panel, fake_clock, 270)
    region = pattern(66, 76, seed=5)
    assert disp.push_rotated(np.rot90(region, 3).tobytes(), 84, 0, 76, 66)
    assert panel.blocks[-1] == ((62, 84, 127, 159), np.rot90(region, 3).tobytes())
    assert np.array_equal(disp.shown[0:66, 84:160], region)
    assert np.array_equal(panel.picture[0:66, 84:160], region)


@pytest.mark.parametrize("size", [0, 1, 66 * 76 * 2 - 2, 66 * 76 * 2 + 2])
def test_push__data_of_the_wrong_length_sends_nothing(size, make_panel, fake_clock):
    disp, panel = with_picture(make_panel, fake_clock)
    sent = len(panel.blocks)
    with pytest.raises(ValueError):
        disp.push(bytes(size), 84, 0, 76, 66)
    assert len(panel.blocks) == sent and not panel.images


def test_push__a_region_outside_the_picture_sends_nothing(make_panel, fake_clock):
    disp, panel = with_picture(make_panel, fake_clock)
    sent = len(panel.blocks)
    with pytest.raises(ValueError):
        disp.push(bytes(2 * 20 * 10), 150, 0, 20, 10)
    assert len(panel.blocks) == sent


# --- S4: no garbage at the start ---------------------------------------------------------------------


def test_first_push_is_whole(make_panel, fake_clock):
    panel = make_panel()
    disp = new_display(panel, fake_clock)
    region = pattern(66, 76, seed=2)
    assert disp.push(region.tobytes(), 84, 0, 76, 66)
    # One push, the whole panel, with the region inside a black frame; nothing extra on a panel without the offset.
    expected = np.zeros((128, 160), ">u2")
    expected[0:66, 84:160] = region
    assert panel.blocks == [(PANEL_BOX, wire(expected, 90))]
    assert np.array_equal(disp.shown, expected)
    # From then on only the region goes.
    assert disp.push(region.tobytes(), 84, 0, 76, 66)
    assert panel.blocks[-1][0] == (0, 0, 65, 75)
    assert len(panel.blocks) == 2


def test_psychedelic_edge_is_black(make_panel, fake_clock):
    panel = make_panel(offset=1)
    panel.memory[:] = 0xFFFF  # old memory
    disp = new_display(panel, fake_clock, psychedelic_row=True)
    region = pattern(66, 76, seed=2)
    assert disp.push(region.tobytes(), 84, 0, 76, 66)
    first, second = panel.blocks
    assert first == ((-1, -1, 127, 159), bytes(2 * 129 * 161))
    assert second[0] == PANEL_BOX
    # The row and the column that no picture reaches are black.
    assert not panel.memory[0, :].any() and not panel.memory[:, 0].any()
    # Only the first push gets it.
    assert disp.push(region.tobytes(), 84, 0, 76, 66)
    assert len(panel.blocks) == 3


# --- S5: fallback ---------------------------------------------------------------------------------------


def warnings_of(caplog):
    return [r for r in caplog.records if r.levelno >= logging.WARNING and r.name == display_mod.logger.name]


def two_pushes(disp):
    first, second = pattern(66, 76, seed=2), pattern(22, 22, seed=4)
    assert disp.push(first.tobytes(), 84, 0, 76, 66)
    assert disp.push(second.tobytes(), 3, 103, 22, 22)
    return first, second


def check_whole_pictures(disp, images):
    assert len(images) == 2  # a whole picture each time, not the region
    assert all(im.size == (160, 128) for im in images)
    assert np.array_equal(expected565(np.asarray(images[-1])), disp.shown)
    assert disp.shown[103:125, 3:25].any() and disp.shown[0:66, 84:160].any()
    assert disp.path == "image"


def test_fallback__block_is_missing(fake_clock, caplog):
    panel = st7735().ST7735R("fake-spi", rotation=90, width=128, height=160)
    assert not hasattr(panel, "_block")
    disp = new_display(panel, fake_clock)
    with caplog.at_level(logging.INFO, logger=display_mod.logger.name):
        two_pushes(disp)
    check_whole_pictures(disp, panel.images)
    assert len(warnings_of(caplog)) == 1  # logged once, not on every push


def test_fallback__block_raises(make_panel, fake_clock, caplog):
    panel = make_panel()
    panel.block_error = RuntimeError("spi")
    disp = new_display(panel, fake_clock)
    with caplog.at_level(logging.INFO, logger=display_mod.logger.name):
        two_pushes(disp)
    check_whole_pictures(disp, panel.images)
    # `_block` is tried once and then left alone; the log says it once.
    assert panel.calls == ["block", "image", "image"]
    assert len(warnings_of(caplog)) == 1
    assert np.array_equal(panel.picture, disp.shown)


def test_fallback__stock_starts_there(make_panel, fake_clock, caplog):
    panel = make_panel(offset=1)
    disp = new_display(panel, fake_clock, stock=True, psychedelic_row=True)
    with caplog.at_level(logging.INFO, logger=display_mod.logger.name):
        two_pushes(disp)
    check_whole_pictures(disp, panel.images)
    assert panel.calls == ["image", "image"]  # no `_block` at all, the black edge push included
    assert not warnings_of(caplog)


def test_fallback_fails_too(make_panel, fake_clock, caplog):
    panel = make_panel()
    panel.block_error = RuntimeError("spi")
    panel.image_error = OSError("spi")
    disp = new_display(panel, fake_clock)
    region = pattern(66, 76, seed=2)
    with caplog.at_level(logging.INFO, logger=display_mod.logger.name):
        assert disp.push(region.tobytes(), 84, 0, 76, 66) is False
        assert disp.push(region.tobytes(), 84, 0, 76, 66) is False
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert len(errors) == 1  # one line, however often it fails
    assert not disp.shown.any()  # `shown` is what the panel holds: still nothing
    # Whenever one works, the picture is whole and the display is back.
    panel.image_error = None
    assert disp.push(region.tobytes(), 84, 0, 76, 66) is True
    assert np.array_equal(disp.shown[0:66, 84:160], region)
    assert len(panel.images) == 1


# --- S6: backlight ---------------------------------------------------------------------------------------


def test_light_waits_for_picture(make_panel, fake_clock):
    panel = make_panel()
    light = gpiozero().PWMLED(19)
    disp = new_display(panel, fake_clock, light=light)
    assert light.values == [0]  # created at 0
    disp.fade(1, 0.4)
    assert disp.tick() is None  # nothing runs yet
    fake_clock.advance(1.0)
    assert disp.tick() is None
    assert light.values == [0]
    # A fade that is not up does not wait.
    disp.fade(0, 0.4)
    assert disp.tick() is None
    # A picture that did not arrive does not start it either.
    panel.block_error = RuntimeError("spi")
    panel.image_error = RuntimeError("spi")
    disp.fade(1, 0.4)
    assert disp.push(bytes(2 * 160 * 128), 0, 0, 160, 128) is False
    assert disp.tick() is None and light.values == [0]
    # The fade starts when the picture is on the panel, not when it was asked for.
    panel.image_error = None
    assert disp.push(bytes(2 * 160 * 128), 0, 0, 160, 128) is True
    started = fake_clock()
    assert disp.tick() == pytest.approx(0.4 / 12)
    fake_clock.advance(0.4)
    assert disp.tick() is None
    assert light.values[-1] == 0.8 and fake_clock() == started + 0.4


def test_fade_steps(make_panel, fake_clock):
    light = gpiozero().PWMLED(19)
    disp, _ = with_picture(make_panel, fake_clock, light=light)
    disp.fade(1, 0.6)
    assert light.values == [0]  # starting a fade sets nothing and does not wait
    assert disp.tick() == pytest.approx(0.05)
    for k in range(1, 13):
        fake_clock.advance(0.05)
        left = disp.tick()
        assert light.values[-1] == pytest.approx(0.8 * k / 12), k
        assert left == (pytest.approx(0.05) if k < 12 else None), k
    assert len(light.values) == 13  # 12 steps, each set once
    assert light.values[-1] == 0.8  # the last value is exact
    assert disp.tick() is None and len(light.values) == 13

    # Late steps are skipped: half the time has passed, so the sixth value is next.
    disp.fade(0, 0.6)
    fake_clock.advance(0.31)
    assert disp.tick() == pytest.approx(0.04, abs=1e-6)  # the seventh step is due at 0.35 s
    assert light.values[-1] == pytest.approx(0.4) and len(light.values) == 14
    fake_clock.advance(5)
    assert disp.tick() is None
    assert light.values[-1] == 0 and len(light.values) == 15  # no step in between was made up

    # A new fade starts from the present value, not from where the last one began or ended.
    disp.fade(1, 0.6)
    fake_clock.advance(0.3)
    disp.tick()
    halfway = light.values[-1]
    assert halfway == pytest.approx(0.4)
    disp.fade(0, 0.6)
    fake_clock.advance(0.05)
    disp.tick()
    assert light.values[-1] == pytest.approx(0.4 * (1 - 1 / 12))


def test_light_without_pwm__missing(make_panel, fake_clock, monkeypatch, caplog):
    monkeypatch.delattr(gpiozero(), "PWMLED")  # the harness's default has none to start with
    made = []

    class Led(gpiozero().LED):
        def __init__(self, pin, **kwargs):
            super().__init__(pin, **kwargs)
            self.calls = []
            made.append(self)

        def on(self):
            self.calls.append("on")
            super().on()

        def off(self):
            self.calls.append("off")
            super().off()

    monkeypatch.setattr(gpiozero(), "LED", Led)
    panel = make_panel()
    disp = display_mod.Display(panel=panel, clock=fake_clock, psychedelic_row=False, bgr=False)
    assert disp.light_kind == "on/off"
    (led,) = made
    assert led.args == (19,) and led.is_lit is False  # off at first
    disp.push(bytes(2 * 160 * 128), 0, 0, 160, 128)
    disp.fade(1, 0.4)
    assert led.is_lit  # on when a fade in starts
    fake_clock.advance(0.4)
    disp.tick()
    disp.fade(0, 0.6)
    fake_clock.advance(0.3)
    disp.tick()
    assert led.is_lit  # still on while it fades out
    fake_clock.advance(0.3)
    disp.tick()
    assert not led.is_lit  # off when the fade out ends
    assert led.calls == ["on", "off"]


def test_light_without_pwm__any_error_leads_to_the_plain_led(make_panel, fake_clock, monkeypatch):
    class Broken:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("pin factory")  # not an ImportError: the kind depends on the pin library

    monkeypatch.setattr(gpiozero(), "PWMLED", Broken)
    disp = display_mod.Display(panel=make_panel(), clock=fake_clock, psychedelic_row=False, bgr=False)
    assert disp.light_kind == "on/off" and not disp.light.is_lit


def test_light_without_pwm__a_pwm_light_leaves_the_pin_alone(make_panel, fake_clock, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("a second device on the pin")

    monkeypatch.setattr(gpiozero(), "LED", forbidden)
    disp = display_mod.Display(panel=make_panel(), clock=fake_clock, psychedelic_row=False, bgr=False)
    assert disp.light_kind == "pwm"
    assert disp.light.pin == 19 and disp.light.values == [0]


def test_light_without_pwm__no_light_at_all(make_panel, fake_clock, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise RuntimeError("no pin")

    monkeypatch.setattr(gpiozero(), "PWMLED", broken)
    monkeypatch.setattr(gpiozero(), "LED", broken)
    with caplog.at_level(logging.INFO, logger=display_mod.logger.name):
        disp = display_mod.Display(panel=make_panel(), clock=fake_clock, psychedelic_row=False, bgr=False)
    assert disp.light_kind == "none" and disp.light is None
    assert len([r for r in caplog.records if r.levelno >= logging.WARNING]) == 1
    # Drawing goes on without a light.
    assert disp.push(bytes(2 * 160 * 128), 0, 0, 160, 128)
    disp.fade(1, 0.4)
    assert disp.tick() is None
    disp.close()


def test_light_pin_is_the_classic_one():
    from timemachine import config

    assert display_mod.LIGHT_PIN == config.screen_led_pin == 19


def test_brightness_limits(make_panel, fake_clock):
    def levels(brightness, to):
        light = gpiozero().PWMLED(19)
        disp, _ = with_picture(make_panel, fake_clock, light=light, brightness=brightness)
        disp.fade(to, 0.6)
        for _ in range(14):
            fake_clock.advance(0.05)
            disp.tick()
        return disp.brightness, light.values

    for asked, full in ((0.05, 0.1), (0.0, 0.1), (0.8, 0.8), (1.0, 1.0), (2.5, 1.0)):
        brightness, values = levels(asked, 1)
        assert brightness == full
        assert max(values) == full and values[-1] == full  # full light is the brightness, whatever is asked
    brightness, values = levels(0.8, 7)  # a fade past full stops at full
    assert max(values) == 0.8 and values[-1] == 0.8
    brightness, values = levels(0.8, -3)  # and one below dark stops at dark
    assert values == [0]


def test_display__close_turns_the_light_off_and_releases_the_pin(make_panel, fake_clock):
    light = gpiozero().PWMLED(19)
    disp, _ = with_picture(make_panel, fake_clock, light=light)
    disp.fade(1, 0)
    assert light.values[-1] == 0.8  # no time: at once
    disp.close()
    assert light.values[-1] == 0 and light.closed
    disp.close()  # safe to call twice
    disp.fade(1, 0.4)
    assert disp.tick() is None and light.values[-1] == 0


# ---------------------------------------------------------------------- the renderer

def solid(color):
    return Image.new("RGB", (160, 128), color)


def marked(*boxes):
    """A black picture with white boxes (x0, y0, x1, y1, both ends in): white dithers to something above black everywhere."""
    im = Image.new("RGB", (160, 128))
    draw = ImageDraw.Draw(im)
    for box in boxes:
        draw.rectangle(box, fill=(255, 255, 255))
    return im


class Scene:
    """A request for the tests: `length` frames (None: for ever) at `rate`, frame i drawn by draw(i)."""

    def __init__(self, name, draw, rate=20.0, length=1, after=None, push=anim.WHOLE, fail_at=None, fail_start=None, watch=None):
        self.name, self.draw, self.rate, self.length, self.after = name, draw, rate, length, after
        self.push, self.fail_at, self.fail_start, self.watch = push, fail_at, fail_start, watch
        self.started = 0
        self.attempts = []  # frames asked for
        self.drawn = []  # frames that were drawn

    def start(self, shared):
        self.started += 1
        if self.fail_start is not None:
            raise self.fail_start
        return SimpleNamespace(rate=self.rate, length=self.length, frame=self._frame, watch=self.watch)

    def _frame(self, i):
        self.attempts.append(i)
        if i == self.fail_at:
            raise RuntimeError(f"{self.name} cannot draw frame {i}")
        self.drawn.append(i)
        return anim.Frame(self.draw(i), self.push)


def spy_pushes(disp):
    """The boxes the display is asked to push, in order (push_image goes through push)."""
    seen = []
    real = disp.push

    def push(data, x, y, w, h):
        seen.append((x, y, w, h))
        return real(data, x, y, w, h)

    disp.push = push
    return seen


def rig(make_panel, fake_clock, fps_cap=20, **panel_kwargs):
    panel = make_panel(**panel_kwargs)
    light = gpiozero().PWMLED(19)
    disp = new_display(panel, fake_clock, light=light)
    errors, slow = [], []
    renderer = render_mod.Renderer(
        disp, clock=fake_clock, fps_cap=fps_cap,
        on_slow_scene=lambda name, fps: slow.append((name, fps)),
        on_error=lambda name, error: errors.append((name, error)),
    )
    return SimpleNamespace(r=renderer, disp=disp, panel=panel, light=light, errors=errors, slow=slow, pushes=spy_pushes(disp))


def run_until_idle(r, clock, limit=200):
    for _ in range(limit):
        delay = r.step()
        if delay is None:
            return
        clock.advance(delay)
    raise AssertionError("the renderer never went idle")


def wait_until(condition, timeout=5.0):
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, "gave up waiting"
        time.sleep(0.001)


@pytest.fixture
def threads():
    """Renderers whose thread a test starts; each is stopped at the end."""
    made = []
    yield made
    for r in made:
        r.stop()


def render_errors(caplog):
    return [rec for rec in caplog.records if rec.name == render_mod.__name__ and rec.levelno == logging.ERROR]


def test_idle(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    still = anim.Static("still", lambda: solid((200, 60, 30)))
    g.r.post(still)
    run_until_idle(g.r, fake_clock)  # the light fades in, and then there is nothing due
    assert g.pushes == [(0, 0, 160, 128)]
    assert g.light.values[-1] == 0.8
    for _ in range(10):
        fake_clock.advance(5)
        assert g.r.step() is None  # a picture that stands still is not drawn again
    assert g.pushes == [(0, 0, 160, 128)]
    g.r.post(anim.Static("same", lambda: solid((200, 60, 30))))
    run_until_idle(g.r, fake_clock)
    assert g.pushes == [(0, 0, 160, 128)]  # the same picture sends nothing
    assert g.panel.blocks and len(g.panel.blocks) == 1


def test_post_never_blocks(make_panel, fake_clock, threads):
    g = rig(make_panel, fake_clock)
    entered, release = threading.Event(), threading.Event()
    g.panel.on_block = lambda rect, data: (entered.set(), release.wait(5))
    first = Scene("first", lambda i: solid((200, 60, 30)))
    second = Scene("second", lambda i: solid((20, 60, 230)))
    threads.append(g.r)
    g.r.start()
    g.r.post(first)
    assert entered.wait(5)  # the renderer is inside a push
    done = threading.Event()
    poster = threading.Thread(target=lambda: (g.r.post(second), done.set()))
    poster.start()
    assert done.wait(1.0)  # the post did not wait for the push
    poster.join()
    release.set()
    wait_until(lambda: second.drawn == [0])
    assert first.drawn == [0]


def test_newest_wins(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    scenes = [Scene(name, lambda i, c=color: solid(c)) for name, color in
              (("a", (200, 0, 0)), ("b", (0, 200, 0)), ("c", (0, 0, 200)))]
    for scene in scenes:
        g.r.post(scene)
    g.r.step()
    assert [s.drawn for s in scenes] == [[], [], [0]]
    assert [s.started for s in scenes] == [0, 0, 1]  # the others were never even started


def test_late_frames_are_skipped(make_panel, fake_clock):
    g = rig(make_panel, fake_clock, block_seconds=0.12, image_seconds=0.12)

    def moving(i):
        im = solid((0, 0, 0))
        im.putpixel((i, 5), (255, 255, 255))
        return im

    ticker = Scene("ticker", moving, rate=20.0, length=None, push=anim.ROWS)
    g.r.post(ticker)
    start = fake_clock.now
    for _ in range(100):
        if fake_clock.now - start >= 0.7:
            break
        delay = g.r.step()
        fake_clock.advance(0.01 if delay is None else delay)
    # Every push takes 0.12 s, so 2 frames are missed each time, and the ones that come are on the grid
    assert ticker.drawn == [0, 3, 6, 9, 12]


@pytest.mark.parametrize("how", [{"fail_at": 0}, {"fail_start": RuntimeError("no start")}], ids=["frame", "start"])
def test_draw_error_keeps_picture(how, make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    g.r.post(Scene("good", lambda i: solid((200, 60, 30))))
    run_until_idle(g.r, fake_clock)
    picture, light, pushes, calls = g.disp.shown.copy(), list(g.light.values), len(g.pushes), list(g.panel.calls)

    bad = Scene("bad", lambda i: solid((0, 0, 0)), **how)
    g.r.post(bad)
    run_until_idle(g.r, fake_clock)
    for _ in range(5):
        fake_clock.advance(2)
        g.r.step()
    assert np.array_equal(g.disp.shown, picture)
    assert g.light.values == light  # the light was not touched
    assert len(g.pushes) == pushes and g.panel.calls == calls  # and nothing went to the panel
    assert len(render_errors(caplog)) == 1
    assert render_errors(caplog)[0].exc_info[1] is g.errors[0][1]
    assert [name for name, _ in g.errors] == ["bad"]

    again = Scene("again", lambda i: solid((20, 60, 230)))
    g.r.post(again)
    run_until_idle(g.r, fake_clock)
    assert again.drawn == [0]


def test_draw_error_first(make_panel, fake_clock, monkeypatch, caplog):
    g = rig(make_panel, fake_clock)
    g.r.post(Scene("bad", lambda i: solid((0, 0, 0)), fail_at=0))
    run_until_idle(g.r, fake_clock)
    notice = screens.notice("Screen trouble", "Could not draw this screen", "Turn the box off and on.")
    assert np.array_equal(g.disp.shown, display_mod.pack565(TO_PANEL(notice)))  # said, not left dark
    assert g.light.values[-1] == 0.8  # and the light is on to show it
    assert len(render_errors(caplog)) == 1

    # If the notice cannot be drawn either, there is still a lit grey box rather than a dark one
    h = rig(make_panel, fake_clock)

    def broken(*args, **kwargs):
        raise RuntimeError("no notice")

    monkeypatch.setattr(screens, "notice", broken)
    h.r.post(Scene("bad", lambda i: solid((0, 0, 0)), fail_start=RuntimeError("no start")))
    run_until_idle(h.r, fake_clock)
    assert np.all(h.disp.shown == 0x2104)
    assert h.light.values[-1] == 0.8


def test_draw_error_moves_on(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    follow = Scene("follow", lambda i: solid((20, 60, 230)))
    bad = Scene("bad", lambda i: solid((0, 0, 0)), after=follow, fail_at=0)
    g.r.post(bad)
    run_until_idle(g.r, fake_clock)
    for _ in range(5):
        fake_clock.advance(2)
        g.r.step()
    assert bad.attempts == [0]  # tried once, not again
    assert follow.drawn == [0]  # and what follows it was shown
    assert [name for name, _ in g.errors] == ["bad"]
    assert np.array_equal(g.disp.shown, display_mod.pack565(TO_PANEL(solid((20, 60, 230)))))


def test_callback_error(make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    calls = []

    def on_error(name, error):
        calls.append(name)
        raise RuntimeError("the callback is broken too")

    r = render_mod.Renderer(g.disp, clock=fake_clock, on_error=on_error)
    r.post(Scene("bad", lambda i: solid((0, 0, 0)), fail_at=0))
    run_until_idle(r, fake_clock)  # does not raise
    assert calls == ["bad"]
    assert len(render_errors(caplog)) == 2  # the draw, and the callback
    good = Scene("good", lambda i: solid((20, 60, 230)))
    r.post(good)
    run_until_idle(r, fake_clock)
    assert good.drawn == [0]


def test_thread_survives(make_panel, fake_clock, monkeypatch, threads, caplog):
    g = rig(make_panel, fake_clock)
    monkeypatch.setattr(render_mod, "ERROR_PAUSE", 0.01)
    real_tick, failures = g.disp.tick, []

    def tick():
        if not failures:
            failures.append(1)
            raise RuntimeError("the light is broken")
        return real_tick()

    monkeypatch.setattr(g.disp, "tick", tick)
    first = Scene("first", lambda i: solid((200, 60, 30)))
    second = Scene("second", lambda i: solid((20, 60, 230)))
    threads.append(g.r)
    g.r.post(first)
    g.r.start()
    wait_until(lambda: failures)
    wait_until(lambda: any("failed" in rec.getMessage() for rec in caplog.records))
    g.r.post(second)
    wait_until(lambda: second.drawn == [0])  # the thread went on
    assert first.drawn == [0]


def test_start_and_stop(make_panel, fake_clock, threads):
    g = rig(make_panel, fake_clock)
    first = Scene("first", lambda i: solid((200, 60, 30)))
    g.r.post(first)  # before start: kept
    threads.append(g.r)
    g.r.start()
    g.r.start()  # a second start does nothing
    wait_until(lambda: first.drawn == [0])
    assert [t.name for t in threading.enumerate()].count("ui-renderer") == 1
    assert g.r.stop() is True
    assert g.r.stop() is True  # twice is safe
    assert "ui-renderer" not in [t.name for t in threading.enumerate()]
    later = Scene("later", lambda i: solid((20, 60, 230)))
    g.r.post(later)  # ignored once stopped
    g.r.step()
    assert later.started == 0


def test_start_and_stop__stop_from_a_callback(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    answers = []
    r = render_mod.Renderer(g.disp, clock=fake_clock, on_error=lambda name, error: answers.append(r.stop(timeout=5)))
    r.start()
    r.post(Scene("bad", lambda i: solid((0, 0, 0)), fail_at=0))
    wait_until(lambda: answers)
    assert answers == [False]  # it did not wait for itself
    wait_until(lambda: "ui-renderer" not in [t.name for t in threading.enumerate()])
    assert r.stop() is True


BASE = solid((0, 0, 0))
SPOTS = (
    (20, 10, 30, 10), (50, 12, 50, 12),  # rows 2 apart: one push
    (5, 40, 5, 40), (100, 43, 110, 43),  # rows 3 apart: one push
    (60, 47, 60, 47),  # 4 apart from the last: its own
    (159, 100, 159, 100),
)


def test_changed_rows(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    changed = marked(*SPOTS)
    scene = Scene("rows", lambda i: (BASE, changed)[i], length=2, push=anim.ROWS)
    g.r.post(scene)
    run_until_idle(g.r, fake_clock)
    assert g.pushes == [
        (0, 0, 160, 128),  # nothing was drawn yet: the whole picture
        (20, 10, 31, 3),  # rows 10 to 12, from the first changed column to the last
        (5, 40, 106, 4),
        (60, 47, 1, 1),
        (159, 100, 1, 1),
    ]
    assert np.array_equal(g.disp.shown, display_mod.pack565(TO_PANEL(changed)))

    # The first frame of the next request is pushed as rows too, whatever it asks for
    del g.pushes[:]
    g.r.post(Scene("next", lambda i: marked(*SPOTS, (3, 4, 3, 4)), push=anim.WHOLE))
    run_until_idle(g.r, fake_clock)
    assert g.pushes == [(3, 4, 1, 1)]


def test_changed_rows__boxes(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    full = marked((30, 20, 60, 50))
    scene = Scene("boxes", lambda i: (BASE, full)[i], length=2, push=((30, 20, 20, 10), (40, 40, 21, 11)))
    g.r.post(scene)
    run_until_idle(g.r, fake_clock)
    assert g.pushes[1:] == [(30, 20, 20, 10), (40, 40, 21, 11)]
    assert np.array_equal(g.disp.shown[20:30, 30:50], display_mod.pack565(TO_PANEL(full))[20:30, 30:50])


def test_failed_push_is_tried_again_once_a_second(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(Scene("one", lambda i: solid((200, 60, 30))))
    run_until_idle(g.r, fake_clock)
    g.panel.block_error = g.panel.image_error = RuntimeError("the cable is out")
    two = Scene("two", lambda i: solid((20, 60, 230)))
    g.r.post(two)
    g.r.step()
    assert two.drawn == [0]
    tries = len(g.panel.calls)
    fake_clock.advance(0.5)
    assert 0 < g.r.step() <= 0.5
    assert len(g.panel.calls) == tries  # not yet
    fake_clock.advance(0.5)
    g.r.step()
    assert len(g.panel.calls) > tries  # once
    tries = len(g.panel.calls)
    g.panel.block_error = g.panel.image_error = None
    fake_clock.advance(1.0)
    run_until_idle(g.r, fake_clock)
    assert len(g.panel.calls) > tries
    assert np.array_equal(g.disp.shown, display_mod.pack565(TO_PANEL(solid((20, 60, 230)))))


# --- sleep and wake, tiers, the guard, the numbers ---------------------------------------------------


def play(g, clock, seconds):
    """Step the renderer, moving the fake clock to each due moment, until `seconds` have passed."""
    end = clock() + seconds
    while clock() < end:
        delay = g.r.step()
        clock.advance(min(delay, end - clock()) if delay is not None else end - clock())


def slow_panel(g, seconds):
    g.panel.block_seconds = g.panel.image_seconds = seconds


def running(name="run", rate=20.0, **kwargs):
    return Scene(name, lambda i: solid((i % 200, 40, 90)), rate=rate, length=None, **kwargs)


def test_sleep_and_wake(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(Scene("one", lambda i: solid((200, 60, 30))))
    run_until_idle(g.r, fake_clock)
    assert g.light.values[-1] == 0.8

    # sleep and a picture posted in the same round: neither takes the other's place
    two = Scene("two", lambda i: solid((20, 60, 230)))
    g.r.sleep()
    g.r.post(two)
    calls = len(g.panel.calls)
    start = fake_clock()
    play(g, fake_clock, 0.5)
    assert 0 < g.light.values[-1] < 0.8  # fading out, not dark yet
    play(g, fake_clock, 0.2)
    assert fake_clock() - start == pytest.approx(0.7)
    assert g.light.values[-1] == 0
    assert two.started == 0 and len(g.panel.calls) == calls  # kept, not drawn
    g.r.post(Scene("three", lambda i: solid((1, 2, 3))))  # a post while asleep: the newest is kept
    newest = Scene("newest", lambda i: solid((90, 200, 20)))
    g.r.post(newest)
    play(g, fake_clock, 1.0)
    assert newest.started == 0 and len(g.panel.calls) == calls and g.light.values[-1] == 0

    # wake: the picture first, then the light, over 0.3 s
    seen = []
    real, real_fade = g.disp.push, g.disp.fade

    def push(data, x, y, w, h):
        seen.append("push")
        return real(data, x, y, w, h)

    def fade(to, seconds):
        seen.append(("fade", to, seconds))
        return real_fade(to, seconds)

    g.disp.push, g.disp.fade = push, fade
    g.r.wake()
    delay = g.r.step()
    assert newest.drawn == [0]
    assert seen[0] == "push" and seen[-1] == ("fade", 1.0, 0.3)  # the light is asked for after the picture, never before
    assert np.array_equal(g.disp.shown, display_mod.pack565(TO_PANEL(solid((90, 200, 20)))))
    start = fake_clock()
    play(g, fake_clock, 0.15)
    assert 0 < g.light.values[-1] < 0.8
    play(g, fake_clock, 0.3)
    assert fake_clock() - start == pytest.approx(0.45)
    assert g.light.values[-1] == 0.8
    assert delay is None or delay <= 0.3

    # wake with a request: that one is the newest
    g.r.sleep()
    play(g, fake_clock, 1.0)
    four = Scene("four", lambda i: solid((250, 250, 20)))
    g.r.wake(four)
    play(g, fake_clock, 0.5)
    assert four.drawn == [0] and g.light.values[-1] == 0.8


def test_sleep_and_wake__the_light_follows_a_late_picture(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(Scene("one", lambda i: solid((200, 60, 30))))
    run_until_idle(g.r, fake_clock)
    g.r.sleep()
    play(g, fake_clock, 1.0)
    g.panel.block_error = g.panel.image_error = RuntimeError("the cable is out")
    g.r.wake(Scene("two", lambda i: solid((20, 60, 230))))
    play(g, fake_clock, 1.0)
    assert g.light.values[-1] == 0  # nothing reached the panel: the light stays off
    g.panel.block_error = g.panel.image_error = None
    play(g, fake_clock, 2.0)
    assert g.light.values[-1] == 0.8


def test_sleep_and_wake__a_fade_and_an_animation_are_both_due(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(running())
    g.r.step()
    g.r.sleep()
    delay = g.r.step()
    assert 0 < delay < 0.05  # the next frame is no later than the fade's next step, and neither waits for the other
    play(g, fake_clock, 0.7)
    assert g.light.values[-1] == 0
    assert g.r.step() is None  # asleep: nothing is due, nothing is drawn


def test_tiers_down__40_ms_goes_to_15(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    start, times = fake_clock(), {}
    scene = Scene("run", lambda i: times.setdefault(i, fake_clock()) and solid((i % 200, 40, 90)), length=None)
    g.r.post(scene)
    slow_panel(g, 0.040)
    play(g, fake_clock, 1.5)
    assert g.r.stats()["tier"] == 20  # the window is not full
    play(g, fake_clock, 1.0)
    assert g.r.stats()["tier"] == 15
    count = len(scene.drawn)
    play(g, fake_clock, 2.0)
    assert 28 <= len(scene.drawn) - count <= 32  # 15 a second
    for i, t in times.items():  # the frame is floor(elapsed x 20) at every tier: slower shows fewer frames, not slower motion
        assert i == int((t - start) * 20 + 1e-6)
    assert len(times) < int((fake_clock() - start) * 20)


def test_tiers_down__36_ms_goes_to_15(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(running())
    slow_panel(g, 0.036)  # just over the 35 ms limit
    play(g, fake_clock, 3.5)
    assert g.r.stats()["tier"] == 15


def test_tiers_down__54_ms_stays_at_15(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(running())
    slow_panel(g, 0.054)  # over 35 ms, but under the 55 ms limit of the next step down
    play(g, fake_clock, 3.5)
    assert g.r.stats()["tier"] == 15
    play(g, fake_clock, 6.0)
    assert g.r.stats()["tier"] == 15


def test_tiers_down__60_ms_goes_to_10(make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    g.r.post(running())
    slow_panel(g, 0.060)
    with caplog.at_level(logging.INFO, logger=render_mod.logger.name):
        play(g, fake_clock, 2.6)
    assert g.r.stats()["tier"] == 10  # straight from 20
    lines = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert len(lines) == 1 and "10" in lines[0] and "60 ms" in lines[0]


def test_tiers_up(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(running())
    slow_panel(g, 0.060)
    play(g, fake_clock, 3.0)
    assert g.r.stats()["tier"] == 10
    slow_panel(g, 0.045)  # at or under 50 ms for 5 s: 10 -> 15, not before
    play(g, fake_clock, 3.4)
    assert g.r.stats()["tier"] == 10
    play(g, fake_clock, 1.0)
    assert g.r.stats()["tier"] == 15
    slow_panel(g, 0.033)  # over 30 ms: stays at 15, and does not fall either
    play(g, fake_clock, 8.0)
    assert g.r.stats()["tier"] == 15
    slow_panel(g, 0.020)
    play(g, fake_clock, 6.0)
    assert g.r.stats()["tier"] == 20


def test_tiers_ignore_short_bursts(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(running())
    for _ in range(3):  # slow for 1.5 s, then a pause: the window never fills
        slow_panel(g, 0.200)
        play(g, fake_clock, 1.5)
        g.r.post(Scene("still", lambda i: solid((1, 2, 3))))
        slow_panel(g, 0.0)
        play(g, fake_clock, 0.6)
        g.r.post(running())
    assert g.r.stats()["tier"] == 20
    # a long run of fast frames with one very slow frame in the window changes nothing either
    slow_panel(g, 0.0)
    play(g, fake_clock, 1.0)
    slow_panel(g, 0.300)
    g.r.step()
    fake_clock.advance(0.05)
    slow_panel(g, 0.0)
    play(g, fake_clock, 4.0)
    assert g.r.stats()["tier"] == 20


def test_tiers_ignore_short_bursts__a_still_picture_does_not_count(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    slow_panel(g, 0.080)
    for i in range(30):
        g.r.post(Scene(f"still{i}", lambda i: solid((i, 0, 0))))
        play(g, fake_clock, 0.1)
    assert g.r.stats()["tier"] == 20


def test_fps_cap(make_panel, fake_clock):
    g = rig(make_panel, fake_clock, fps_cap=10)
    scene = running()
    g.r.post(scene)
    play(g, fake_clock, 4.0)
    assert g.r.stats()["tier"] == 10
    assert 38 <= len(scene.drawn) <= 41  # 10 a second, at the first tier already
    slow_panel(g, 0.001)
    play(g, fake_clock, 12.0)
    assert g.r.stats()["tier"] == 10  # fast frames never climb above the cap

    h = rig(make_panel, fake_clock, fps_cap=15)
    h.r.post(running())
    play(h, fake_clock, 12.0)
    assert h.r.stats()["tier"] == 15

    k = rig(make_panel, fake_clock, fps_cap=100)  # more than 20 is 20
    k.r.post(running())
    play(k, fake_clock, 1.0)
    assert k.r.stats()["tier"] == 20


def test_fps_cap__a_cap_under_12_turns_the_guard_off(make_panel, fake_clock):
    g = rig(make_panel, fake_clock, fps_cap=10)
    g.r.post(running("Ambient", watch=object()))
    play(g, fake_clock, 12.0)
    assert g.slow == []


def test_ambient_guard(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    first = object()
    g.r.post(running("Ambient", watch=first))
    slow_panel(g, 0.100)  # 10 frames a second
    play(g, fake_clock, 4.5)
    assert g.slow == []  # not over 5 s yet
    play(g, fake_clock, 1.0)
    assert [name for name, _ in g.slow] == ["Ambient"] and g.slow[0][1] < 12
    play(g, fake_clock, 20.0)
    assert len(g.slow) == 1  # once for each scene shown, not at every check
    g.r.post(running("Travel", watch=object()))  # a new scene: again, once
    play(g, fake_clock, 6.0)
    assert [name for name, _ in g.slow] == ["Ambient", "Travel"]
    g.r.post(running("Other"))  # not watched
    play(g, fake_clock, 10.0)
    assert len(g.slow) == 2


def test_ambient_guard__a_scene_that_keeps_up_is_not_called_slow(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(running("Ambient", watch=object()))
    slow_panel(g, 0.010)
    play(g, fake_clock, 12.0)
    assert g.slow == []


def test_stats(make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    assert g.r.stats() == {"tier": 20, "animations": {}}
    scene = Scene("wave", lambda i: solid((i, 50, 50)), length=40)
    after = Scene("done", lambda i: solid((9, 9, 9)))
    scene.after = after
    clock_draw = [0.002, 0.004]  # draw time, moved by the draw itself

    def draw(i):
        fake_clock.advance(clock_draw[i % 2])
        return solid((i, 50, 50))

    scene.draw = draw
    g.panel.block_seconds = g.panel.image_seconds = 0.010
    with caplog.at_level(logging.DEBUG, logger=render_mod.logger.name):
        g.r.post(scene)
        play(g, fake_clock, 1.0)
        assert not [r for r in caplog.records if r.levelno == logging.DEBUG]  # not before it ends
        play(g, fake_clock, 2.5)
    s = g.r.stats()
    assert s["tier"] == 20
    wave = s["animations"]["wave"]
    assert wave["frames"] == 40
    assert wave["draw_avg_ms"] == pytest.approx(3.0, abs=0.01)
    assert wave["draw_worst_ms"] == pytest.approx(4.0, abs=0.01)
    assert wave["push_avg_ms"] == pytest.approx(10.0, abs=0.01)
    assert wave["push_worst_ms"] == pytest.approx(10.0, abs=0.01)
    assert wave["fps"] == pytest.approx(20.0, abs=0.5)
    assert wave["tier"] == 20
    # a returned copy: changing it changes nothing
    s["animations"]["wave"]["frames"] = 0
    assert g.r.stats()["animations"]["wave"]["frames"] == 40
    logged = [r.getMessage() for r in caplog.records if r.levelno == logging.DEBUG and r.getMessage().startswith("wave")]
    assert len(logged) == 1 and logged[0].startswith("wave: 40 frames")
    assert "worst 4.0" in logged[0] and "worst 10.0" in logged[0]


def test_stats__any_thread_while_the_renderer_runs(make_panel, fake_clock, threads):
    g = rig(make_panel, fake_clock)
    threads.append(g.r)
    g.r.start()
    g.r.post(Scene("one", lambda i: solid((1, 2, 3))))
    wait_until(lambda: g.r.stats()["animations"].get("one", {}).get("frames") == 1)
    g.r.sleep()
    g.r.wake()
    for _ in range(100):
        g.r.stats()


def test_draw_error_first__a_notice_that_does_not_arrive_is_sent_again_once_a_second(make_panel, fake_clock, monkeypatch):
    g = rig(make_panel, fake_clock)
    g.panel.block_error = g.panel.image_error = RuntimeError("the cable is out")
    g.r.post(Scene("bad", lambda i: solid((0, 0, 0)), fail_at=0))
    g.r.step()
    tries = len(g.panel.calls)
    assert tries > 0 and not g.disp.shown.any()
    fake_clock.advance(0.5)
    assert 0 < g.r.step() <= 0.5
    assert len(g.panel.calls) == tries  # not yet
    fake_clock.advance(0.5)
    g.r.step()
    assert len(g.panel.calls) > tries  # once a second
    g.panel.block_error = g.panel.image_error = None
    play(g, fake_clock, 2.0)
    notice = screens.notice("Screen trouble", "Could not draw this screen", "Turn the box off and on.")
    assert np.array_equal(g.disp.shown, display_mod.pack565(TO_PANEL(notice)))
    assert g.light.values[-1] == 0.8
    assert g.r.step() is None  # and then it stops


# --- records, menus and the hold bar ------------------------------------------------------------------

GD = samples.GD
STEP = samples.step()  # the record's turn per frame, from the samples and not from anim
SPIN_RECT = (84, 0, 76, 66)
BAR_RECT = (0, 0, 160, 17)
HOLD_TEXT = "HOLD: RANDOM SHOW"


MEANT = {}  # (size, mode, pixel hash) of a picture -> the packed RGB565 that to_panel makes of it


def panel_matches(g, image):
    """After a push: the panel holds viz.to_panel(image), all 20480 pixels, in the display's record and in the memory.

    `image` is what the screen's own function draws for the frame that was meant, never the renderer's frame.
    """
    key = (image.size, image.mode, hash(image.tobytes()))
    if key not in MEANT:  # a picture checked again (a loop of 36 frames is) is dithered once; the key is its size, mode and pixels
        MEANT[key] = display_mod.pack565(TO_PANEL(image))
    want = MEANT[key]
    for name, got in (("the display's record", g.disp.shown), ("the panel's memory", g.panel.picture)):
        wrong = np.argwhere(got != want)
        assert not len(wrong), f"{name} differs from the frame meant at {len(wrong)} pixels, the first at (row, col) {tuple(wrong[0])}"


def tick(g, clock, seconds=0.05):
    clock.advance(seconds)
    return g.r.step()


@pytest.fixture(scope="module")
def spin_frames():
    """The 36 frames of the record turning, as `screens.playing` draws them."""
    return [screens.playing(GD, i * STEP) for i in range(36)]


def test_panel_matches(make_panel, fake_clock, spin_frames, monkeypatch):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    panel_matches(g, spin_frames[0])
    wrong = spin_frames[0].copy()
    wrong.putpixel((159, 127), (255, 255, 255))  # one pixel, in the last corner
    with pytest.raises(AssertionError, match="1 pixels"):
        panel_matches(g, wrong)
    g.panel.memory[5, 5] ^= 0x0841  # the panel's memory drifting from what the display believes
    with pytest.raises(AssertionError, match="panel's memory"):
        panel_matches(g, spin_frames[0])
    g.panel.memory[5, 5] ^= 0x0841
    panel_matches(g, spin_frames[0])
    # A box one column too narrow leaves a stripe of the last frame at the right edge, which only a whole check sees
    monkeypatch.setattr(anim, "SPIN_BOX", (84, 0, 75, 66))
    tick(g, fake_clock)
    with pytest.raises(AssertionError):
        panel_matches(g, spin_frames[1])


def test_spin_box_only(make_panel, fake_clock, spin_frames):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    assert g.pushes == [(0, 0, 160, 128)]  # nothing was drawn yet
    panel_matches(g, spin_frames[0])
    for i in range(1, 40):  # past one turn: the loop of 36 starts again
        del g.pushes[:]
        tick(g, fake_clock)
        assert g.pushes == [SPIN_RECT]
        panel_matches(g, spin_frames[i % 36])


def test_strips__A1_record_spin(make_panel, fake_clock):
    strip = samples.strip_frames("A1-record-spin")
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    for i in range(36):
        if i:
            tick(g, fake_clock)
        assert np.array_equal(g.disp.shown[0:66, 84:160], display_mod.pack565(strip[i])), f"frame {i}"


def count_work(monkeypatch):
    """Lists that get one item for each record drawn, each dither and each pack of pixels, in anim and in render."""
    work = SimpleNamespace(records=[], dithers=[], packs=[])

    def counting(real, into, at=None):
        def wrapped(*args, **kwargs):
            into.append(args[at] if at is not None else None)
            return real(*args, **kwargs)
        return wrapped

    monkeypatch.setattr(anim, "record", counting(anim.record, work.records, 2))
    monkeypatch.setattr(viz, "to_panel", counting(viz.to_panel, work.dithers))
    monkeypatch.setattr(anim, "pack565", counting(anim.pack565, work.packs))
    monkeypatch.setattr(render_mod, "pack565", counting(render_mod.pack565, work.packs))
    return work


def done(work):
    return len(work.records), len(work.dithers), len(work.packs)


def test_spin_cache(make_panel, fake_clock, spin_frames, monkeypatch):
    work = count_work(monkeypatch)
    made = work.records
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    assert len(made) == 1  # a frame is made when it is first needed
    for i in range(1, 36):
        tick(g, fake_clock)
        assert len(made) == i + 1
    assert len(g.r._shared["spin"][1]) == 36
    # The second turn costs the push and nothing else: no record, no dither, no pack, not even a picture
    spent = done(work)
    for i in range(36, 80):
        del g.pushes[:]
        tick(g, fake_clock)
        assert g.pushes == [SPIN_RECT]
        assert done(work) == spent, f"frame {i} was made again"
        panel_matches(g, spin_frames[i % 36])  # the check itself dithers, with the copy of viz kept apart
    # Progress, a new track, a seek, a pause and a resume all keep the 36 frames: only the first frame of each
    # request is composed, as the whole picture whose changed rows are pushed
    for show, state, seek in (
        (replace(GD, frac=0.6), "play", None),
        (replace(GD, track="Dark Star", n=3, frac=0.1), "play", None),
        (GD, "play", (10, 62, 540)),
        (GD, "pause", None),
        (GD, "play", None),
    ):
        before = len(made)
        g.r.post(anim.Spin(show, state, seek))
        play(g, fake_clock, 0.5)
        assert len(made) == before + 1, (state, seek)
        assert len(g.r._shared["spin"][1]) == 36
    # Another date of the same band: made again, from its first frame on
    before = len(made)
    other = replace(GD, date=(5, 9, 1977))
    g.r.post(anim.Spin(other))
    play(g, fake_clock, 2.0)
    assert len(made) == before + 36
    # One show only: the first show's frames are gone
    before = len(made)
    g.r.post(anim.Spin(GD))
    play(g, fake_clock, 2.0)
    assert len(made) == before + 36
    # The text over the spin box is part of the key
    real_ui = screens.playing_ui

    def marked_ui(*args, **kwargs):
        ov = real_ui(*args, **kwargs)
        ImageDraw.Draw(ov).rectangle((100, 20, 110, 30), fill=(255, 255, 255, 255))
        return ov

    monkeypatch.setattr(screens, "playing_ui", marked_ui)
    before = len(made)
    g.r.post(anim.Spin(GD))
    play(g, fake_clock, 2.0)
    assert len(made) == before + 36


def test_spin_cache__a_failed_push_of_a_ready_frame_is_sent_again_whole(make_panel, fake_clock, spin_frames):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    for _ in range(4):
        tick(g, fake_clock)
    g.panel.block_error = g.panel.image_error = RuntimeError("the cable is out")
    tick(g, fake_clock)  # frame 5 is a ready frame, and does not arrive
    g.panel.block_error = g.panel.image_error = None
    assert g.r._resend_at is not None
    assert g.r._resend_push()  # what goes out is the picture of that frame, made now
    panel_matches(g, spin_frames[5])


def boxed(name="boxed", ground=(40, 90, 160), **kwargs):
    """A run whose frames differ only inside the box it pushes: the ground outside it is what a first push must carry."""
    def draw(i):
        im = solid(ground)
        ImageDraw.Draw(im).rectangle((0, 0, 10 + i % 40, 10 + i % 40), fill=(255, 255, 255))
        return im

    return Scene(name, draw, length=None, push=((0, 0, 60, 60),), **kwargs)


CABLE_OUT = RuntimeError("the cable is out")
FIRST_REQUESTS = {
    "Spin": lambda: anim.Spin(GD),
    "Boot": lambda: anim.Boot(),
    "Collecting": lambda: anim.Collecting(tuple(samples.MANY), 12, len(samples.MANY)),
    "ShutDown": lambda: anim.ShutDown(),
    "boxes": lambda: boxed(),
}


def cable(g, out):
    g.panel.block_error = g.panel.image_error = CABLE_OUT if out else None


def play_checking(g, clock, seconds, check):
    """Tick the renderer for `seconds`; after each tick, `check` is told whether the light is on."""
    for _ in range(round(seconds / 0.05)):
        tick(g, clock)
        check(g.light.values[-1] > 0)


@pytest.mark.parametrize("name", FIRST_REQUESTS)
def test_first_picture_that_fails_is_not_followed_by_boxes(name, make_panel, fake_clock):
    # Sequence: the first push fails (the cable is out), the cable comes back, the next frames are box frames.
    # Until a whole picture is on the panel every push must be one, and the light must stay off until then.
    g = rig(make_panel, fake_clock)
    cable(g, True)
    g.r.post(FIRST_REQUESTS[name]())
    g.r.step()
    assert g.light.values[-1] == 0 and not g.r._drawn
    cable(g, False)

    def lit_means_right(lit):
        if lit:
            panel_matches(g, g.r._picture())

    play_checking(g, fake_clock, 0.9, lit_means_right)  # before the resend is due
    panel_matches(g, g.r._picture())
    assert g.light.values[-1] == 0.8


def test_first_picture_that_fails__a_hold_bar_before_it_got_through(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    picture = screens.playing(GD, 5 * STEP, "pause")
    cable(g, True)
    g.r.post(anim.Static("still", lambda: picture))
    g.r.step()
    g.r.hold(HOLD_TEXT)
    play_checking(g, fake_clock, 0.2, lambda lit: None)
    cable(g, False)

    def lit_means_right(lit):
        if lit:  # under the bar's rows the picture is whole, and the panel is what the display believes
            assert np.array_equal(g.panel.picture, g.disp.shown)
            assert np.array_equal(g.disp.shown[17:], display_mod.pack565(TO_PANEL(picture))[17:])

    play_checking(g, fake_clock, 1.5, lit_means_right)
    assert g.light.values[-1] == 0.8
    panel_matches(g, screens.hold_bar(picture, HOLD_TEXT, 1.0))
    cable(g, True)
    g.r.release()
    g.r.step()
    cable(g, False)
    play_checking(g, fake_clock, 1.5, lambda lit: None)
    panel_matches(g, picture)  # what was owed meanwhile is the picture underneath, not the bar


def test_first_picture_that_fails__after_a_wake(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(boxed("before"))
    play(g, fake_clock, 0.5)
    g.r.sleep()
    play(g, fake_clock, 1.0)
    cable(g, True)
    g.r.wake(boxed("after", ground=(200, 30, 30)))
    g.r.step()
    cable(g, False)

    def lit_means_right(lit):
        if lit:
            panel_matches(g, g.r._picture())

    assert g.light.values[-1] == 0
    play_checking(g, fake_clock, 0.9, lit_means_right)
    assert g.light.values[-1] == 0  # boxes went through, but the whole picture is still owed
    play_checking(g, fake_clock, 1.5, lit_means_right)
    panel_matches(g, g.r._picture())
    assert g.light.values[-1] == 0.8


def test_first_picture_that_fails__a_crossfade_and_the_boxes_after_it(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Static("still", lambda: solid((200, 30, 30))))
    run_until_idle(g.r, fake_clock)
    cable(g, True)
    g.r.post(boxed())  # another kind of request: three blends, then the first frame, none of which arrives
    play_checking(g, fake_clock, 0.3, lambda lit: None)
    cable(g, False)
    play_checking(g, fake_clock, 0.5, lambda lit: None)  # box frames, which must not settle the failed whole picture
    play_checking(g, fake_clock, 1.5, lambda lit: None)
    panel_matches(g, g.r._picture())


def test_first_picture_that_fails__the_notice_is_not_settled_by_boxes(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    cable(g, True)
    g.r.post(Scene("bad", lambda i: solid((0, 0, 0)), fail_at=0))
    g.r.step()  # nothing can be drawn, and the notice does not arrive
    assert g.light.values[-1] == 0
    g.r.post(boxed())
    cable(g, False)
    play_checking(g, fake_clock, 1.5, lambda lit: None)
    panel_matches(g, g.r._picture())
    assert g.light.values[-1] == 0.8


class Ready(Scene):
    """Frames after the first are boxes that are ready, with a picture that cannot be made when something asks for it."""

    def __init__(self, name, **kwargs):
        super().__init__(name, lambda i: solid((40, 90, 160)), length=None, **kwargs)

    def _frame(self, i):
        self.attempts.append(i)
        self.drawn.append(i)

        def picture():
            raise RuntimeError("the picture cannot be made")

        return anim.Frame(solid((40, 90, 160)), anim.ROWS) if i == 0 else anim.Frame(picture, ((0, 0, 10, 10),), [bytes(200)])


@pytest.mark.parametrize("sleep_too", [False, True], ids=["post", "post and sleep"])
def test_picture_that_cannot_be_made__a_post(sleep_too, make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    g.r.post(Ready("ready"))
    g.r.step()
    tick(g, fake_clock)  # a ready frame: its picture is not made
    follow = Scene("follow", lambda i: solid((20, 60, 230)))
    new = Scene("new", lambda i: solid((200, 60, 30)), after=follow)  # another kind of request: a crossfade needs the picture
    g.r.post(new)
    if sleep_too:
        g.r.sleep()
    g.r.step()  # does not raise
    if sleep_too:
        assert new.started == 0 and g.r._asleep  # the sleep happened, and the post is kept for the wake
        play(g, fake_clock, 1.0)
        assert g.light.values[-1] == 0
        g.r.wake()
        play(g, fake_clock, 1.0)
        assert new.drawn == [0] and g.light.values[-1] == 0.8
        return
    assert new.started == 0 and [name for name, _ in g.errors] == ["new"]  # dropped, and logged once
    assert len(render_errors(caplog)) == 1
    play(g, fake_clock, 0.5)
    assert follow.drawn == [0]  # its follow-up starts
    g.r.sleep()
    play(g, fake_clock, 1.0)
    assert g.light.values[-1] == 0


def test_picture_that_cannot_be_made__a_resend(make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    g.r.post(Ready("ready"))
    g.r.step()
    cable(g, True)
    tick(g, fake_clock)  # a ready frame whose push fails: the whole picture is owed, and it cannot be made
    cable(g, False)
    for _ in range(30):  # the resend falls due: no round raises, however many follow
        tick(g, fake_clock)
    assert [name for name, _ in g.errors] == ["ready"] and len(render_errors(caplog)) == 1
    g.r.sleep()
    play(g, fake_clock, 1.0)
    assert g.light.values[-1] == 0  # the light's fade goes on
    g.r.wake(Scene("later", lambda i: solid((20, 60, 230))))
    play(g, fake_clock, 1.0)
    panel_matches(g, solid((20, 60, 230)))
    assert g.light.values[-1] == 0.8


def test_picture_that_cannot_be_made__a_hold_release(make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    g.r.post(Ready("ready"))
    g.r.step()
    g.r.hold(HOLD_TEXT)
    g.r.step()  # the bar is on the panel
    assert g.r._bar_fill is not None

    def cannot():
        raise RuntimeError("the picture cannot be made")

    g.r._image = cannot  # what a frame leaves when it has pushed ready boxes and left its picture to be made
    g.r.release()
    g.r.step()  # the top rows must be sent again, and the picture for them cannot be made: no raise
    assert [name for name, _ in g.errors] == ["ready"] and len(render_errors(caplog)) == 1
    assert g.r._bar is None
    g.r.post(Scene("later", lambda i: solid((20, 60, 230))))
    play(g, fake_clock, 0.5)
    panel_matches(g, solid((20, 60, 230)))


def test_picture_that_cannot_be_made__the_hold_bar(make_panel, fake_clock, caplog):
    g = rig(make_panel, fake_clock)
    ready = Ready("ready")
    g.r.post(ready)
    g.r.step()
    tick(g, fake_clock)
    g.r.hold(HOLD_TEXT)
    g.r.step()  # does not raise; the bar needed a picture that is not there
    assert [name for name, _ in g.errors] == ["ready"] and len(render_errors(caplog)) == 1
    assert g.r._bar is None
    follow = Scene("follow", lambda i: solid((20, 60, 230)))
    g.r.post(follow)
    g.r.sleep()
    g.r.step()
    assert g.r._asleep  # the round's sleep is not lost
    play(g, fake_clock, 1.0)
    assert g.light.values[-1] == 0


def test_start_and_stop__a_stop_between_the_two_halves_of_start(make_panel, fake_clock, monkeypatch):
    g = rig(make_panel, fake_clock)
    r = render_mod.Renderer(g.disp, clock=fake_clock)
    real, outcome = threading.Thread, {"answers": [], "errors": [], "held": None}
    settled, real_stop = threading.Event(), r.stop

    class Watched:
        """The renderer's lock, which says what the stopper's first try at it found: taken, or free."""

        def __init__(self):
            self._lock = threading.Lock()

        def acquire(self, *args, **kwargs):
            if threading.current_thread().name != "stopper":
                return self._lock.acquire(*args, **kwargs)
            if self._lock.acquire(False):  # free: nothing held the stop back
                settled.set()
                return True
            outcome["held"] = True  # taken, and the stopper now waits for it
            settled.set()
            return self._lock.acquire()

        def release(self):
            self._lock.release()

        def __enter__(self):
            self.acquire()
            return self

        def __exit__(self, *exc):
            self.release()

    def stopper():
        try:
            outcome["answers"].append(real_stop(timeout=5))
        except Exception as error:
            outcome["errors"].append(error)
            settled.set()

    helper = real(target=stopper, name="stopper")

    class Slow(real):
        def start(self):  # a stop() comes in just before the thread is started, and is seen to be held back
            helper.start()
            settled.wait(5)  # set at the moment the stopper has found the lock taken (or free): no waiting for luck
            if outcome["held"] is None:
                outcome["held"] = False
            super().start()

    r._lock = Watched()
    fake_threading = SimpleNamespace(
        Thread=Slow, Lock=threading.Lock, Event=threading.Event, current_thread=threading.current_thread
    )
    monkeypatch.setattr(render_mod, "threading", fake_threading)
    r.start()
    assert outcome["held"] is True, "start() did not hold the lock until the thread was running: the stop got through"
    helper.join(5)
    assert outcome == {"answers": [True], "errors": [], "held": True}
    assert r._thread is not None and not r._thread.is_alive()  # the stop found the thread and joined it
    assert "ui-renderer" not in [t.name for t in threading.enumerate()]


def test_start_and_stop__stop_before_start_and_at_any_moment_around_it(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    early = render_mod.Renderer(g.disp, clock=fake_clock)
    assert early.stop() is True
    early.start()  # after a stop it never starts
    assert early._thread is None
    for _ in range(40):
        r = render_mod.Renderer(g.disp, clock=fake_clock)
        starter = threading.Thread(target=r.start)
        starter.start()
        assert r.stop(timeout=5) is True
        starter.join()
        assert r._thread is None or not r._thread.is_alive()
    assert "ui-renderer" not in [t.name for t in threading.enumerate()]


class SlowStart(Scene):
    """A request whose start takes time on the fake clock, as warming a scene does."""

    def __init__(self, *args, clock, seconds, **kwargs):
        super().__init__(*args, **kwargs)
        self.clock, self.seconds = clock, seconds

    def start(self, shared):
        self.clock.advance(self.seconds)
        return super().start(shared)


def test_posted_clock_starts_after_start__the_first_frames_are_not_lost(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    slow = SlowStart("warm", lambda i: solid((i % 200, 40, 90)), length=None, clock=fake_clock, seconds=0.1)
    g.r.post(slow)
    g.r.step()
    assert slow.attempts == [0]  # not frame 2: the 100 ms of start() were not spent
    tick(g, fake_clock)
    assert slow.attempts == [0, 1]


def test_posted_clock_starts_after_start__a_crossfade_keeps_all_its_blends(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Static("still", lambda: solid((200, 30, 30))))
    run_until_idle(g.r, fake_clock)
    slow = SlowStart("warm", lambda i: solid((i % 200, 40, 90)), length=None, clock=fake_clock, seconds=0.1)
    del g.pushes[:]
    g.r.post(slow)
    g.r.step()
    assert g.r._fade is not None and g.r._fade.last == 0  # the first blend, not the third
    play(g, fake_clock, 0.3)
    assert len(g.pushes) >= 4 and slow.attempts[0] == 0  # three blends, then its first frame, which is frame 0


def test_posted_clock_starts_after_start__the_old_scene_of_a_melt_does_not_jump(make_panel, fake_clock, monkeypatch):
    real = screens.scene_for

    def slow_scene(show, *args, **kwargs):
        if kwargs.get("step"):
            fake_clock.advance(0.1)  # making and warming the new scene
        return real(show, *args, **kwargs)

    monkeypatch.setattr(screens, "scene_for", slow_scene)
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Ambient(GD))
    g.r.step()
    for _ in range(3):
        tick(g, fake_clock)
    old_t = g.r._shared[anim.HOME][1].t
    g.r.post(anim.Ambient(NEXT, 1, True))
    g.r.step()
    assert g.r._last == 0  # the melt's first frame
    assert g.r._shared[anim.OLD].t == pytest.approx(old_t + 0.05)  # one frame on, not three


def test_pause_holds_angle(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    for _ in range(12):
        tick(g, fake_clock)
    held = 12 * STEP
    g.r.post(anim.Spin(GD, "pause"))
    assert g.r.step() is None  # a still picture sleeps
    panel_matches(g, screens.playing(GD, held, "pause"))
    pushed = len(g.pushes)
    fake_clock.advance(5.0)
    assert g.r.step() is None and len(g.pushes) == pushed
    # A stopped record is dimmed, and holds the angle the same way
    g.r.post(anim.Spin(GD, "stop"))
    assert g.r.step() is None
    panel_matches(g, screens.playing(GD, held, "stop"))
    # Resuming goes on from where it stopped
    g.r.post(anim.Spin(GD))
    g.r.step()
    panel_matches(g, screens.playing(GD, held))
    tick(g, fake_clock)
    panel_matches(g, screens.playing(GD, held + STEP))
    assert g.r._shared[anim.ANGLE] == pytest.approx(held + STEP)  # where Landing and Closing hand it on


def follow_clock(g, clock, first, posts, meant, seconds=4.0):
    """Post `first`, then each request of `posts` at its time in seconds from then (off the grid of 0.05 s).

    Every 0.01 s the angle on show must be that of frame floor(elapsed x 20) from the first post, as if nothing
    had been posted; at each post the panel is `meant(n, request)` of that frame, and the next step is due where it was.
    """
    start = clock()
    g.r.post(first)
    g.r.step()
    waiting = list(posts)
    while clock() - start < seconds:
        clock.advance(0.01)
        elapsed = clock() - start
        n = int(elapsed * 20 + 1e-6)
        if waiting and elapsed + 1e-6 >= waiting[0][0]:
            _, request = waiting.pop(0)
            g.r.post(request)
            delay = g.r.step()
            panel_matches(g, meant(n, request))
            assert delay == pytest.approx((n + 1) / 20 - elapsed, abs=1e-6), f"at {elapsed:.2f} s"
        else:
            g.r.step()
        turn = (g.r._shared[anim.ANGLE] - n * STEP + math.pi) % (2 * math.pi) - math.pi  # 0, up to the wrap round
        assert abs(turn) < 1e-6, f"at {elapsed:.2f} s the record is {turn / STEP:+.2f} steps off"
    assert not waiting


def test_pause_holds_angle__a_new_spin_of_the_show_keeps_the_clock(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    posts = [(at, anim.Spin(replace(GD, frac=at / 10))) for at in (0.57, 1.03, 1.58, 2.21, 2.76, 3.34, 3.71)]
    follow_clock(g, fake_clock, anim.Spin(GD), posts, lambda n, spin: screens.playing(spin.show, n * STEP))


def test_pause_holds_angle__a_new_boot_text_keeps_the_clock(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    title = ("TIME", "MACHINE")
    posts = [(at, anim.Boot(title, f"Loading {at}", "Almost there")) for at in (0.57, 1.03, 1.58, 2.21, 2.76, 3.34)]
    follow_clock(
        g, fake_clock, anim.Boot(title, "Connecting to Wi-Fi", "This can take a minute"), posts,
        lambda n, boot: screens.boot(n * STEP, boot.title, boot.status, boot.sub),
    )


def test_pause_holds_angle__another_show_or_a_resume_starts_a_new_grid(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    play(g, fake_clock, 0.57)  # frame 11 is on show, and frame 12 is due at 0.60 s
    assert g.r._shared[anim.ANGLE] == pytest.approx(11 * STEP)
    # Another date is another record: its first frame is the angle held, and its next is a whole frame later
    g.r.post(anim.Spin(replace(GD, date=(5, 9, 1977))))
    assert g.r.step() == pytest.approx(0.05)
    assert g.r._shared[anim.ANGLE] == pytest.approx(11 * STEP)
    # A pause ends the turn; the resume goes on from the held angle, on a grid of its own
    fake_clock.advance(0.013)
    g.r.post(anim.Spin(replace(GD, date=(5, 9, 1977)), "pause"))
    g.r.step()
    fake_clock.advance(2.0)
    g.r.post(anim.Spin(replace(GD, date=(5, 9, 1977))))
    assert g.r.step() == pytest.approx(0.05)
    assert g.r._shared[anim.ANGLE] == pytest.approx(11 * STEP)


def test_boot_cache(make_panel, fake_clock, monkeypatch):
    made = []
    real = screens.boot

    def counted(*args, **kwargs):
        made.append(args[0])
        return real(*args, **kwargs)

    monkeypatch.setattr(screens, "boot", counted)
    work = count_work(monkeypatch)
    title = ("TIME", "MACHINE")
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Boot(title, "Connecting to Wi-Fi", "This can take a minute"))
    g.r.step()
    for _ in range(11):
        tick(g, fake_clock)
    panel_matches(g, real(11 * STEP, title, "Connecting to Wi-Fi", "This can take a minute"))
    for _ in range(24):  # to the last frame of the first turn
        tick(g, fake_clock)
    assert len(made) == 36  # each frame of the box once: the first frame's picture is that of its box
    # The second turn costs the push and nothing else: no screen drawn, no dither, no pack
    spent = done(work)
    for i in range(40):
        del g.pushes[:]
        tick(g, fake_clock)
        assert g.pushes == [SPIN_RECT]
        assert done(work) == spent and len(made) == 36, f"frame {36 + i} was made again"
    panel_matches(g, real(g.r._shared[anim.ANGLE], title, "Connecting to Wi-Fi", "This can take a minute"))
    # New status text keeps the frames: only the picture of the text is drawn again
    before = len(made)
    g.r.post(anim.Boot(title, "Loading shows", "Almost there"))
    g.r.step()
    for _ in range(3):
        tick(g, fake_clock)
    assert len(made) == before + 1
    held = round(g.r._shared[anim.ANGLE] / STEP)
    panel_matches(g, real(held * STEP, title, "Loading shows", "Almost there"))
    # Other words over the box are another cache
    g.r.post(anim.Boot(("SEE YOU", "SOON"), "Shutting down", "Unplug when it goes dark"))
    play(g, fake_clock, 2.0)
    assert len(made) == before + 1 + 36
    # The switching screen is its own too, in its band's colors
    g.r.post(anim.Boot(collection="GratefulDead"))
    g.r.step()
    angle = g.r._shared[anim.ANGLE]
    panel_matches(g, screens.switching("GratefulDead", angle))


def collect(g, clock, bands, done, count, box):
    """A5 from its first frame on: the whole picture, then only the box, and the panel is always the screen's."""
    g.r.post(anim.Collecting(tuple(bands), done, count))
    g.r.step()
    assert g.pushes == [(0, 0, 160, 128)]
    panel_matches(g, screens.collecting(bands, done, 0.0, count))
    for i in range(1, 6):
        del g.pushes[:]
        tick(g, clock)
        assert g.pushes == [box]
        panel_matches(g, screens.collecting(bands, done, i * STEP, count))


def box_of(n, done):
    """The turning record's box: its slot in the row, which from 9 bands is a window of 7 that follows `done`."""
    if n < 9:
        return (3 + done * min(19, 150 // n), 103, 22, 22)
    first = max(0, min(done - 3, n - 7))
    return (3 + (done - first) * 19, 103, 22, 22)


def test_collecting_box(make_panel, fake_clock):
    # In the middle of a window of 7, where the records have neighbors on both sides
    bands = samples.ALL + ["Band Nine", "Band Ten", "Band Eleven", "Band Twelve"]
    n = len(bands)
    assert n >= 9
    collect(rig(make_panel, fake_clock), fake_clock, bands, n // 2, 12345, box_of(n, n // 2))
    collect(rig(make_panel, fake_clock), fake_clock, bands[:3], 1, None, box_of(3, 1))


@pytest.mark.parametrize("done", [0, 2, 3, 12, 22, 23, 25])
def test_collecting_box__the_window_follows_done(make_panel, fake_clock, done):
    bands = samples.MANY
    assert len(bands) == 26
    collect(rig(make_panel, fake_clock), fake_clock, bands, done, 777, box_of(26, done))


def test_collecting_box__done_below_0(make_panel, fake_clock):
    bands = samples.ALL
    collect(rig(make_panel, fake_clock), fake_clock, bands, -3, 9, box_of(len(bands), 0))


def test_collecting_box__done_is_n(make_panel, fake_clock):
    bands = samples.ALL
    n = len(bands)
    collect(rig(make_panel, fake_clock), fake_clock, bands, n, 9, box_of(n, n - 1))
    collect(rig(make_panel, fake_clock), fake_clock, bands, n + 7, 9, box_of(n, n - 1))


def test_collecting_box__no_bands(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Collecting((), 0, None))
    run_until_idle(g.r, fake_clock)  # no division by zero, and then nothing is due
    assert g.pushes == [(0, 0, 160, 128)]
    panel_matches(g, screens.collecting([], 0, 0.0, None))
    fake_clock.advance(10.0)
    assert g.r.step() is None and len(g.pushes) == 1


def test_search_dots(make_panel, fake_clock):
    rows, acc = samples.SPEAKERS_SEARCH, samples.GD_ACC

    def screen(i):
        return screens.list_menu("Speaker", rows, 1, acc, current="This box", rot=i)

    g = rig(make_panel, fake_clock)
    g.r.post(anim.ListMenu("Speaker", rows, 1, acc, "This box"))
    g.r.step()
    assert g.pushes == [(0, 0, 160, 128)]
    panel_matches(g, screen(0))
    for i in range(1, 7):  # 2.5 frames a second: one every 0.4 s, nothing in between
        del g.pushes[:]
        tick(g, fake_clock, 0.2)
        assert g.pushes == []
        tick(g, fake_clock, 0.2)
        assert len(g.pushes) == 1
        x, y, w, h = g.pushes[0]
        assert 16 + 2 * 27 <= y and y + h <= 16 + 3 * 27  # inside the searching row
        panel_matches(g, screen(i))
    # With nothing searching a menu is one picture, and sleeps
    still = rig(make_panel, fake_clock)
    still.r.post(anim.ListMenu("Speaker", samples.SPEAKERS, 3, acc, "Living Room"))
    run_until_idle(still.r, fake_clock)
    assert still.pushes == [(0, 0, 160, 128)]
    panel_matches(still, screens.list_menu("Speaker", samples.SPEAKERS, 3, acc, current="Living Room"))
    fake_clock.advance(10.0)
    assert still.r.step() is None


def test_menu_scroll(make_panel, fake_clock):
    acc = samples.GD_ACC

    def main(sel):
        return screens.main_menu(samples.MAIN_ROWS, sel, acc)

    g = rig(make_panel, fake_clock)
    g.r.post(anim.Static("menu", lambda: main(0)))
    run_until_idle(g.r, fake_clock)
    panel_matches(g, main(0))
    for sel in range(1, len(samples.MAIN_ROWS)):
        del g.pushes[:]
        g.r.post(anim.Static("menu", lambda sel=sel: main(sel)))
        g.r.step()  # one round of pushes
        panel_matches(g, main(sel))
        assert any(y < 16 for _, y, _, _ in g.pushes), f"the counter at {sel}"
        assert any(y >= 16 for _, y, _, _ in g.pushes), f"the rows at {sel}"
        if 2 <= sel <= 6:  # the window moves with the knob, and so does the scrollbar at the right edge
            assert any(x + w == 160 for x, _, w, _ in g.pushes), f"the scrollbar at {sel}"
        run_until_idle(g.r, fake_clock)
    # The same in a list of four rows, going down and back up
    artists = samples.ARTISTS
    last = len(artists) - 1
    for sel in (1, 2, 3, 4, last, last - 1, 0):
        want = screens.list_menu("Artist", artists, sel, acc, current="Grateful Dead")
        g.r.post(anim.ListMenu("Artist", tuple(artists), sel, acc, "Grateful Dead"))
        run_until_idle(g.r, fake_clock)
        panel_matches(g, want)


def settle(g, clock, picture):
    g.r.post(anim.Static("still", lambda: picture))
    run_until_idle(g.r, clock)
    del g.pushes[:]


def test_hold_bar__over_a_still_picture(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    picture = screens.playing(GD, 5 * STEP, "pause")
    settle(g, fake_clock, picture)  # its run has ended: nothing is due
    held_at = fake_clock()
    g.r.hold(HOLD_TEXT)
    for _ in range(40):
        delay = g.r.step()
        frac = min(1.0, (fake_clock() - held_at) / 0.45)  # the fill runs for 0.45 s from hold()
        panel_matches(g, screens.hold_bar(picture, HOLD_TEXT, frac))
        if delay is None:
            break
        fake_clock.advance(delay)
    assert frac == 1.0 and fake_clock() - held_at == pytest.approx(0.45)
    assert set(g.pushes) == {BAR_RECT} and 5 <= len(g.pushes) <= 12
    # Full, it stays so, and nothing is pushed
    pushed = len(g.pushes)
    fake_clock.advance(10.0)
    assert g.r.step() is None and len(g.pushes) == pushed
    panel_matches(g, screens.hold_bar(picture, HOLD_TEXT, 1.0))
    # The release brings back the top of the picture underneath, and only that
    g.r.release()
    assert g.r.step() is None
    assert g.pushes[pushed:] == [BAR_RECT]
    panel_matches(g, picture)
    # A new post ends a bar, whatever the new picture is
    other = screens.playing(GD, 9 * STEP, "stop")
    g.r.hold(HOLD_TEXT)
    g.r.step()
    g.r.post(anim.Static("other", lambda: other))
    run_until_idle(g.r, fake_clock)
    panel_matches(g, other)
    g.r.post(anim.Static("again", lambda: other))
    run_until_idle(g.r, fake_clock)
    panel_matches(g, other)
    # Asleep, nobody holds a button: the bar is not drawn, and is not there when the screen wakes
    g.r.hold(HOLD_TEXT)
    g.r.step()
    g.r.sleep()
    play(g, fake_clock, 1.0)
    pushed = len(g.pushes)
    g.r.hold(HOLD_TEXT)
    play(g, fake_clock, 1.0)
    assert len(g.pushes) == pushed
    g.r.wake()
    run_until_idle(g.r, fake_clock)
    panel_matches(g, other)


def test_hold_bar__over_a_spinning_record_then_released(make_panel, fake_clock, spin_frames):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    i = 0
    for _ in range(10):
        tick(g, fake_clock)
        i += 1
    del g.pushes[:]
    held_at = fake_clock()
    g.r.hold(HOLD_TEXT)
    g.r.step()
    assert g.pushes == [BAR_RECT]
    panel_matches(g, screens.hold_bar(spin_frames[i], HOLD_TEXT, 0.0))
    fill = 0
    for _ in range(14):  # past the end of the fill: the bar's rows stay right on every spin frame
        del g.pushes[:]
        tick(g, fake_clock)
        i += 1
        frac = min(1.0, (fake_clock() - held_at) / 0.45)
        panel_matches(g, screens.hold_bar(spin_frames[i % 36], HOLD_TEXT, frac))
        moved = int(159 * frac) != fill
        fill = int(159 * frac)
        # The spin box goes out with the bar over its rows; the bar's own rectangle only when its fill moved
        assert g.pushes == ([BAR_RECT, SPIN_RECT] if moved else [SPIN_RECT])
    assert frac == 1.0 and not moved
    # Released: the top of the picture underneath comes back, the record goes on without the bar
    del g.pushes[:]
    g.r.release()
    g.r.step()
    assert g.pushes == [BAR_RECT]
    panel_matches(g, spin_frames[i % 36])
    del g.pushes[:]
    tick(g, fake_clock)
    i += 1
    assert g.pushes == [SPIN_RECT]
    panel_matches(g, spin_frames[i % 36])


# --- the dial, the trip, the landing and the crossfade -----------------------------------------------------

FULL = (0, 0, 160, 128)
MAY77, GD_YEARS = samples.MAY77, samples.GD_YEARS
OTHER = replace(GD, date=(5, 9, 1977))  # another show: another record


@pytest.fixture(scope="module")
def trip():
    """The 34 frames of Travel and the 16 of Landing, as ui_samples draws them, before the panel's dither."""
    return samples._trip(GD)


def start_travel(g, clock, ticks=33):
    """Post Travel and run it to frame `ticks`: the picture on show is the Travel frame `ticks`."""
    g.r.post(anim.Travel(GD, 2026))
    g.r.step()
    for _ in range(ticks):
        tick(g, clock)


def to_landing(g, clock, ticks=0):
    """Travel for 34 frames, then Landing, `ticks` frames into it (it takes over at once: Travel has run 24 frames)."""
    start_travel(g, clock)
    g.r.post(anim.Landing(GD))
    g.r.step()
    for _ in range(ticks):
        tick(g, clock)


def test_strips__A2_travel(make_panel, fake_clock, trip):
    strip = samples.strip_frames("A2-travel")
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Travel(GD, 2026))
    g.r.step()
    for i in range(34):
        if i:
            del g.pushes[:]
            tick(g, fake_clock)
            assert g.pushes == [FULL]
        panel_matches(g, trip[i])
        if i % 2 == 0:
            assert np.array_equal(g.disp.shown, display_mod.pack565(strip[i // 2])), f"frame {i}"


def holder_of(kind, show, rotation=90):
    """The frames of `kind` built ahead for `show`, as the builder makes them (no thread), or None for live frames."""
    p = prebuild.Prebuilt(kind, show.collection, show.date, rotation)
    b = prebuild.Builder(rotation)
    b._jobs.put(p)
    p.want_text(show)
    while b.step():
        pass
    return p


@pytest.fixture(params=["live", "prebuilt"])
def ahead(request):
    """Builds a holder for a kind, or gives None: each strip below runs both ways and must show the same pixels."""
    return (lambda kind, show: holder_of(kind, show)) if request.param == "prebuilt" else (lambda kind, show: None)


def test_strips__A3_landing(make_panel, fake_clock, trip, ahead):
    strip = samples.strip_frames("A3-landing")
    g = rig(make_panel, fake_clock)
    start_travel(g, fake_clock)
    panel_matches(g, trip[33])
    g.r.post(anim.Landing(GD, ahead("Landing", GD)))
    for i in range(16):
        g.r.step() if i == 0 else tick(g, fake_clock)
        assert np.array_equal(g.disp.shown, display_mod.pack565(strip[i])), f"frame {i}"
        panel_matches(g, trip[34 + i])
    # It hands over at its planned end, and the record goes on by one step: it does not stand still for a frame
    tick(g, fake_clock)
    assert g.r._shared[anim.ANGLE] == pytest.approx(17 * STEP)
    panel_matches(g, screens.playing(GD, 17 * STEP))
    del g.pushes[:]
    tick(g, fake_clock)
    assert g.pushes == [SPIN_RECT]
    panel_matches(g, screens.playing(GD, 18 * STEP))


def test_strips__A12_reel_roll(make_panel, fake_clock):
    strip = samples.strip_frames("A12-reel-roll")
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Dial(replace(GD, date=(5, 7, 1977)), MAY77, GD_YEARS, hot=1))
    g.r.step()
    fake_clock.advance(1.0)
    g.r.post(anim.Dial(GD, MAY77, GD_YEARS, hot=1))
    for i in range(3):
        g.r.step() if i == 0 else tick(g, fake_clock)
        assert np.array_equal(g.disp.shown[17:53, 60:91], display_mod.pack565(strip[i])), f"frame {i}"


REELS = {
    "month": (0, (4, 8, 1977), (3, 17, 52, 36)),
    "day": (1, (5, 7, 1977), (60, 17, 31, 36)),
    "year": (2, (5, 8, 1976), (96, 17, 61, 36)),
}


@pytest.mark.parametrize("hot, before, box", REELS.values(), ids=REELS.keys())
def test_reel_box_only(make_panel, fake_clock, hot, before, box):
    prev = replace(GD, date=before)
    rolled = samples._rolled(prev, GD, hot, MAY77)
    direction = 1 if GD.date[::-1] > prev.date[::-1] else -1
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Dial(prev, MAY77, GD_YEARS, hot=hot))
    run_until_idle(g.r, fake_clock)  # a still picture: the light's fade-in is all that is left to wait for
    panel_matches(g, screens.dial(prev, MAY77, GD_YEARS, hot=hot))
    fake_clock.advance(1.0)
    del g.pushes[:]
    g.r.post(anim.Dial(GD, MAY77, GD_YEARS, hot=hot, direction=direction))
    g.r.step()
    # The detent's first frame pushes all that changed: the reel, and the text under the reels that waits for the end
    assert any(y < 53 for _, y, _, _ in g.pushes) and any(y >= 53 for _, y, _, _ in g.pushes)
    panel_matches(g, rolled[0])
    for i in (1, 2):
        del g.pushes[:]
        delay = tick(g, fake_clock)
        assert g.pushes == [box]
        panel_matches(g, rolled[i])
    assert delay is None


def test_reel_box_only__a_year_range_is_one_line_and_does_not_roll(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Dial(replace(GD, date=(5, 8, 1976)), MAY77, GD_YEARS, hot=2))
    g.r.step()
    fake_clock.advance(1.0)
    ranged = replace(GD, year_text="1977–79")
    g.r.post(anim.Dial(ranged, MAY77, GD_YEARS, hot=2))
    assert g.r.step() is None  # one frame
    panel_matches(g, screens.dial(ranged, MAY77, GD_YEARS, hot=2))


def test_fast_detents(make_panel, fake_clock):
    days = [replace(GD, date=(5, d, 1977)) for d in (7, 8, 9, 10, 11, 12)]

    def end(prev, new):  # the roll at its end, which is the whole of a detent that comes too soon
        return screens.dial(new, MAY77, GD_YEARS, hot=1, settled=False, roll=(str(prev.date[1]), 1.0, 1))

    g = rig(make_panel, fake_clock)
    g.r.post(anim.Dial(days[0], MAY77, GD_YEARS, hot=1))
    g.r.step()
    fake_clock.advance(0.5)
    g.r.post(anim.Dial(days[1], MAY77, GD_YEARS, hot=1))  # a detent of its own: it rolls
    g.r.step()
    panel_matches(g, samples._rolled(days[0], days[1], 1, MAY77)[0])
    # A new detent 40 ms after, by the time of post: the roll is snapped, and this one shows its end at once. The
    # round that draws it comes late, which changes nothing: the time is that of the post
    fake_clock.advance(0.04)
    g.r.post(anim.Dial(days[2], MAY77, GD_YEARS, hot=1))
    fake_clock.advance(0.3)
    assert g.r.step() is None  # one frame, nothing after it
    panel_matches(g, end(days[1], days[2]))
    # 300 ms after the post of the one before: a roll again, in three frames, from where the last one ended
    g.r.post(anim.Dial(days[3], MAY77, GD_YEARS, hot=1))
    g.r.step()
    rolled = samples._rolled(days[2], days[3], 1, MAY77)
    panel_matches(g, rolled[0])
    tick(g, fake_clock)
    tick(g, fake_clock)
    panel_matches(g, rolled[2])
    assert g.r.step() is None
    # 110 ms after a post: a roll. 90 ms after the next: its end at once
    fake_clock.advance(0.01)
    g.r.post(anim.Dial(days[4], MAY77, GD_YEARS, hot=1))
    g.r.step()
    panel_matches(g, samples._rolled(days[3], days[4], 1, MAY77)[0])
    fake_clock.advance(0.09)
    g.r.post(anim.Dial(days[5], MAY77, GD_YEARS, hot=1))
    assert g.r.step() is None
    panel_matches(g, end(days[4], days[5]))


# S9: what takes over now, and what waits


def test_retarget__a_playing_spin_of_the_show_does_not_cut_a_landing(make_panel, fake_clock, trip):
    g = rig(make_panel, fake_clock)
    to_landing(g, fake_clock, ticks=5)
    update = replace(GD, frac=0.4, track="Dark Star", n=3)
    g.r.post(anim.Spin(update))
    g.r.step()
    panel_matches(g, trip[34 + 5])  # still the landing: the update is what it hands over to
    for i in range(6, 16):
        tick(g, fake_clock)
        panel_matches(g, trip[34 + i])
    tick(g, fake_clock)
    panel_matches(g, screens.playing(update, 17 * STEP))  # at the planned end, with the new text, one step on
    tick(g, fake_clock)
    panel_matches(g, screens.playing(update, 18 * STEP))


@pytest.mark.parametrize(
    "request_, meant",
    [
        (anim.Spin(GD, "pause"), lambda a: screens.playing(GD, a, "pause")),
        (anim.Spin(GD, "play", (10, 62, 540)), lambda a: screens.playing(GD, a, "play", (10, 62, 540))),
        (anim.Spin(OTHER), lambda a: screens.playing(OTHER, a)),
        (anim.Dial(GD, MAY77, GD_YEARS), lambda a: screens.dial(GD, MAY77, GD_YEARS)),
    ],
    ids=["paused", "seek", "another show", "dial"],
)
def test_retarget__any_other_request_takes_over_at_once(make_panel, fake_clock, request_, meant):
    g = rig(make_panel, fake_clock)
    to_landing(g, fake_clock, ticks=5)
    g.r.post(request_, knob=True)  # a change of the hand has no crossfade, which is another test
    g.r.step()  # the next round: the frame time of the landing is not waited for
    panel_matches(g, meant(6 * STEP))
    for _ in range(20):
        tick(g, fake_clock)  # the landing's end would have come, and has no say
    assert g.r._request is request_


def test_retarget__a_waiting_landing_keeps_its_place(make_panel, fake_clock, trip):
    g = rig(make_panel, fake_clock)
    start_travel(g, fake_clock, ticks=5)
    g.r.post(anim.Landing(GD))
    g.r.step()
    panel_matches(g, trip[5])
    update = replace(GD, frac=0.7)
    g.r.post(anim.Spin(update))  # what the landing is to hand over to: it must not cut the Travel, nor drop the Landing
    g.r.step()
    panel_matches(g, trip[5])
    for i in range(6, 24):  # rounds between, with nothing posted
        tick(g, fake_clock)
        panel_matches(g, trip[i])
    tick(g, fake_clock)  # Travel has run 24 frames: the landing takes over, from the last Travel picture
    panel_matches(g, screens.landing(GD, 0, STEP, trip[23]))
    for _ in range(15):
        tick(g, fake_clock)
    tick(g, fake_clock)
    panel_matches(g, screens.playing(update, 17 * STEP))


def test_retarget__of_two_waiting_posts_the_newest_wins(make_panel, fake_clock, trip):
    g = rig(make_panel, fake_clock)
    start_travel(g, fake_clock, ticks=5)
    g.r.post(anim.Landing(GD))
    g.r.step()
    g.r.post(anim.Landing(OTHER))
    g.r.step()
    for _ in range(19):
        tick(g, fake_clock)
    assert g.r._request == anim.Landing(OTHER)
    # Anything that takes over at once drops what waits
    g2 = rig(make_panel, fake_clock)
    start_travel(g2, fake_clock, ticks=5)
    g2.r.post(anim.Landing(GD))
    g2.r.step()
    g2.r.post(anim.Dial(GD, MAY77, GD_YEARS), knob=True)
    g2.r.step()
    for _ in range(40):
        tick(g2, fake_clock)
    panel_matches(g2, screens.dial(GD, MAY77, GD_YEARS))
    assert g2.r._request.name == "Dial"


def test_retarget__a_waiting_landing_survives_sleep_and_wake(make_panel, fake_clock, trip):
    g = rig(make_panel, fake_clock)
    start_travel(g, fake_clock, ticks=5)
    g.r.post(anim.Landing(GD))
    g.r.step()
    g.r.sleep()
    play(g, fake_clock, 1.0)
    shown = g.r._last  # the Travel frame that was on show when the light went out
    g.r.wake()
    g.r.step()
    panel_matches(g, screens.landing(GD, 0, STEP, trip[shown]))  # not Travel again from its first frame
    # With a Spin of the show behind it, the wake is to that, where the landing would have ended
    g2 = rig(make_panel, fake_clock)
    start_travel(g2, fake_clock, ticks=5)
    g2.r.post(anim.Landing(GD))
    g2.r.step()
    update = replace(GD, frac=0.7)
    g2.r.post(anim.Spin(update))
    g2.r.step()
    g2.r.sleep()
    play(g2, fake_clock, 1.0)
    g2.r.wake()
    g2.r.step()
    panel_matches(g2, screens.playing(update, 0.0))


def test_updates_do_not_cut(make_panel, fake_clock, trip):
    g = rig(make_panel, fake_clock)
    to_landing(g, fake_clock)
    updates = {3: replace(GD, frac=0.1), 4: replace(GD, frac=0.2), 9: replace(GD, track="Dark Star", n=3), 14: replace(GD, frac=0.9)}
    panel_matches(g, trip[34])
    for i in range(1, 16):
        tick(g, fake_clock)
        if i in updates:
            g.r.post(anim.Spin(updates[i]))
            g.r.step()
        panel_matches(g, trip[34 + i])  # every frame of the landing is drawn, however often the app posts
    tick(g, fake_clock)
    panel_matches(g, screens.playing(updates[14], 17 * STEP))  # the last update is what it hands over to
    assert g.errors == []


def test_travel_runs_24_frames(make_panel, fake_clock, trip):
    g = rig(make_panel, fake_clock)
    start_travel(g, fake_clock, ticks=2)
    g.r.post(anim.Landing(GD))
    g.r.step()
    panel_matches(g, trip[2])  # Travel has run 3 frames: the Landing waits
    for i in range(3, 24):
        tick(g, fake_clock)
        panel_matches(g, trip[i])
    delay = tick(g, fake_clock)  # 1.2 s after Travel began
    panel_matches(g, screens.landing(GD, 0, STEP, trip[23]))
    assert delay == pytest.approx(0.05)
    # A round that is late takes the Landing over from the moment it was due: its frame 0 was due at 1.2 s
    g2 = rig(make_panel, fake_clock)
    start_travel(g2, fake_clock, ticks=2)
    g2.r.post(anim.Landing(GD))
    assert g2.r.step() > 0  # it waits
    fake_clock.advance(1.15)  # 1.25 s after Travel began
    g2.r.step()
    panel_matches(g2, screens.landing(GD, 1, 2 * STEP, trip[2]))
    # Already run 24 frames: at once
    g3 = rig(make_panel, fake_clock)
    start_travel(g3, fake_clock, ticks=24)
    g3.r.post(anim.Landing(GD))
    g3.r.step()
    panel_matches(g3, screens.landing(GD, 0, STEP, trip[24]))


def test_random_trip(make_panel, fake_clock):
    years = tuple(range(1990, 2010))
    shown = [*years, *screens.travel_years(years[-1], GD.date[2], 12)]  # the easing starts from the last year given
    sc = screens.scene_for(GD, name="tunnel")

    def meant(i):
        return screens.travel(GD, i / 20, shown[min(i, 31)], "RANDOM SHOW" if i < 32 else None, sc)

    for posted in (None, anim.Travel(GD, 1960)):  # a Travel meanwhile is what the trip hands over to; its year does not count
        g = rig(make_panel, fake_clock)
        g.r.post(anim.RandomTrip(GD, years))
        g.r.step()
        panel_matches(g, meant(0))
        scene = g.r._shared[anim.TUNNEL][1]
        for i in range(1, 50):
            tick(g, fake_clock)
            if i == 10 and posted is not None:
                g.r.post(posted)
                g.r.step()
            panel_matches(g, meant(i))
        assert g.r._shared[anim.TUNNEL][1] is scene  # made once, and kept from the trip into Travel
        assert g.r._request.name == "Travel" and g.r._run.watch is scene
        assert g.errors == []


def test_random_trip__travel_runs_declare_the_scene_to_watch(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    slow_panel(g, 0.12)  # a frame takes 0.24 s with both pushes of a whole picture: a few frames a second
    g.r.post(anim.Travel(GD, 2026))
    play(g, fake_clock, 7.0)
    assert [name for name, _ in g.slow] == ["Travel"]  # once, for the tunnel


# A11: the crossfade


def blends(old, new):
    return [Image.blend(old.convert("RGB"), new.convert("RGB"), k / 4) for k in (1, 2, 3)]


def test_crossfade(make_panel, fake_clock, monkeypatch):
    first = screens.dial(GD, MAY77, GD_YEARS)
    made = []
    real = screens.dial
    monkeypatch.setattr(screens, "dial", lambda *a, **k: made.append(1) or real(*a, **k))
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    for _ in range(3):
        tick(g, fake_clock)
    old = screens.playing(GD, 3 * STEP)
    panel_matches(g, old)
    del g.pushes[:]
    g.r.post(anim.Dial(GD, MAY77, GD_YEARS))
    delay = g.r.step()
    assert 0 < delay <= 0.05  # the next blend
    for k, blend in enumerate(blends(old, first)):
        if k:
            tick(g, fake_clock)
        panel_matches(g, blend)  # 1/4, 2/4, 3/4: the whole screen each
    assert g.pushes == [FULL] * 3
    tick(g, fake_clock)
    panel_matches(g, first)  # the request starts, with the frame that was made for the blends
    assert len(made) == 1  # drawn once, not four times
    del g.pushes[:]
    run_until_idle(g.r, fake_clock)
    assert g.pushes == []  # a still picture: nothing more is drawn


def test_crossfade__the_request_runs_from_the_end_of_the_blends(make_panel, fake_clock):
    years = tuple(range(1990, 2010))
    sc = screens.scene_for(GD, name="tunnel")
    shown = [*years, *screens.travel_years(years[-1], GD.date[2], 12)]
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    g.r.post(anim.RandomTrip(GD, years))
    g.r.step()
    for _ in range(3):  # the blends are drawn, and the third tick is the request's frame 0
        tick(g, fake_clock)

    def meant(i):
        return screens.travel(GD, i / 20, shown[min(i, 31)], "RANDOM SHOW" if i < 32 else None, sc)

    panel_matches(g, meant(0))
    for i in range(1, 34):  # 32 frames of the trip, then its Travel, with no blend between
        tick(g, fake_clock)
        panel_matches(g, meant(i))


def test_crossfade__a_post_in_the_middle_blends_from_what_is_on_the_panel(make_panel, fake_clock):
    first = screens.dial(GD, MAY77, GD_YEARS)
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    old = screens.playing(GD, 0.0)
    g.r.post(anim.Dial(GD, MAY77, GD_YEARS))
    g.r.step()
    tick(g, fake_clock)
    half = blends(old, first)[1]
    panel_matches(g, half)
    # Another kind: the blend on the panel is the picture it fades from, and the dial's own frame is never shown
    g.r.post(anim.Boot())
    g.r.step()
    new = screens.boot(0.0)
    for k, blend in enumerate(blends(half, new)):
        if k:
            tick(g, fake_clock)
        panel_matches(g, blend)
    tick(g, fake_clock)
    panel_matches(g, new)
    # The same kind as the request that is fading in: no blend, it takes over (a data update must not wait)
    g.r.post(anim.Spin(GD))
    g.r.step()
    g.r.post(anim.Spin(OTHER))
    g.r.step()
    panel_matches(g, screens.playing(OTHER, 0.0))


@pytest.mark.parametrize("case", ["knob", "same kind", "landing", "declared", "wake", "nothing before"])
def test_crossfade_skipped(make_panel, fake_clock, case):
    first = screens.dial(GD, MAY77, GD_YEARS)
    g = rig(make_panel, fake_clock)
    if case == "nothing before":
        g.r.post(anim.Dial(GD, MAY77, GD_YEARS))
        g.r.step()
        panel_matches(g, first)
        return
    g.r.post(anim.Spin(GD))
    g.r.step()
    old = screens.playing(GD, 0.0)
    if case == "knob":
        g.r.post(anim.Dial(GD, MAY77, GD_YEARS), knob=True)
        meant = first
    elif case == "same kind":
        g.r.post(anim.Spin(OTHER))
        meant = screens.playing(OTHER, 0.0)
    elif case == "landing":
        g.r.post(anim.Landing(GD))
        meant = screens.landing(GD, 0, STEP, old)
    elif case == "declared":  # Opening, Closing and ShutDown say it the same way
        g.r.post(Scene("own way in", lambda i: solid((9, 99, 199)), length=1))
        g.r.step()
        g.r.post(NoFade("own way in too", lambda i: solid((99, 9, 19))))
        meant = solid((99, 9, 19))
    else:
        g.r.sleep()
        play(g, fake_clock, 1.0)
        g.r.wake(anim.Dial(GD, MAY77, GD_YEARS))
        meant = first
    g.r.step()
    panel_matches(g, meant)  # the new request's own first frame in the first round, with no blend before it


class NoFade(Scene):
    crossfades = False


def test_crossfade_skipped__a_hand_over_has_none(make_panel, fake_clock, trip):
    g = rig(make_panel, fake_clock)
    to_landing(g, fake_clock, ticks=15)
    del g.pushes[:]
    tick(g, fake_clock)  # Landing to Spin: the Spin's first frame, and no blend
    panel_matches(g, screens.playing(GD, 17 * STEP))
    assert FULL not in g.pushes


# --- the way into ambient, the melt, the way out, and the shutdown ------------------------------------------

SEE_YOU = (("SEE YOU", "SOON"), "Shutting down", "Unplug when it goes dark")
NEXT = replace(GD, n=13, track="Morning Dew", frac=0.0)  # the track after GD's: a melt to the next scene


def coasted(start, i):
    """The angle of frame i of Opening: it starts from the spin's angle and the turn dies away over 14 frames."""
    return start + STEP * sum(max(0.0, 1 - k / 14) for k in range(i + 1))


def slowed(i):
    """The angle of frame i of the shutdown, added up one frame at a time: the speed is 0.92 of the one before."""
    angle, speed = 0.0, STEP
    for _ in range(i + 1):
        angle += speed
        speed *= 0.92
    return angle


def shut_down_picture(angle):
    return screens.boot(angle, *SEE_YOU)


@pytest.fixture(scope="module")
def opening_frames():
    """The 22 frames of Opening from a record at rest: the scene at t=0 throughout, the record coasting."""
    home = screens.scene_for(GD)
    return [screens.opening(GD, i, coasted(0.0, i), 0.0, home) for i in range(22)]


def test_strips__A13_opening(make_panel, fake_clock, opening_frames, ahead):
    strip = samples.strip_frames("A13-opening")
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Opening(GD, ahead("Opening", GD)))
    for i in range(22):
        g.r.step() if i == 0 else tick(g, fake_clock)
        panel_matches(g, opening_frames[i])
        assert g.r._shared[anim.ANGLE] == pytest.approx(coasted(0.0, i) % (2 * math.pi))
    # The strip draws each frame with the record at rest, which the last frame does not show: the scene alone
    assert np.array_equal(g.disp.shown, display_mod.pack565(strip[21]))
    # Ambient takes the scene over where it stands, at t=0, and then runs it on
    tick(g, fake_clock)
    assert g.r._request.name == "Ambient"
    panel_matches(g, opening_frames[21])
    tick(g, fake_clock)
    panel_matches(g, screens.ambient(GD, 0.05, screens.scene_for(GD)))


def test_strips__A14_closing(make_panel, fake_clock, ahead):
    strip = samples.strip_frames("A14-closing")
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Ambient(GD))
    g.r.step()
    for _ in range(3):
        fake_clock.advance(1.0)  # a late round: the scene's clock goes on by a second at most
        g.r.step()
    panel_matches(g, screens.ambient(GD, 3.0))
    last = g.r._picture().copy()
    g.r.post(anim.Closing(GD, ahead("Closing", GD)))
    for i in range(12):
        g.r.step() if i == 0 else tick(g, fake_clock)
        panel_matches(g, screens.closing(GD, i, i * STEP, last))
        assert np.array_equal(g.disp.shown, display_mod.pack565(strip[i])), f"frame {i}"
        assert g.r._shared[anim.ANGLE] == pytest.approx(i * STEP)  # whole steps


def test_angle_runs_on(make_panel, fake_clock):
    # Landing to Spin: the first spin frame is a step on from the last landing frame, not the same angle again
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Landing(GD))
    g.r.step()
    for _ in range(15):
        tick(g, fake_clock)
    assert g.r._shared[anim.ANGLE] == pytest.approx(16 * STEP)
    for k in (17, 18, 19):
        tick(g, fake_clock)
        assert g.r._shared[anim.ANGLE] == pytest.approx(k * STEP)
    panel_matches(g, screens.playing(GD, 19 * STEP))
    # A pause and a resume start from the held angle: the record that is on show does not move
    held = g.r._shared[anim.ANGLE]
    g.r.post(anim.Spin(GD, "pause"))
    g.r.step()
    assert g.r._shared[anim.ANGLE] == held
    g.r.post(anim.Spin(GD))
    g.r.step()
    assert g.r._shared[anim.ANGLE] == held
    panel_matches(g, screens.playing(GD, held))
    # Closing to Spin: it ends on whole steps, and the spin goes on
    g2 = rig(make_panel, fake_clock)
    g2.r.post(anim.Ambient(GD))
    g2.r.step()
    g2.r.post(anim.Closing(GD))
    g2.r.step()
    for _ in range(11):
        tick(g2, fake_clock)
    assert g2.r._shared[anim.ANGLE] == pytest.approx(11 * STEP)
    for k in (12, 13):
        tick(g2, fake_clock)
        assert g2.r._shared[anim.ANGLE] == pytest.approx(k * STEP)
    assert g2.r._request.name == "Spin"
    panel_matches(g2, screens.playing(GD, 13 * STEP))
    # Opening begins at the angle the spin has, and coasts on from it
    g3 = rig(make_panel, fake_clock)
    g3.r.post(anim.Spin(GD))
    g3.r.step()
    for _ in range(3):
        tick(g3, fake_clock)
    g3.r.post(anim.Opening(GD))
    g3.r.step()
    assert g3.r._shared[anim.ANGLE] == pytest.approx(coasted(3 * STEP, 0))
    tick(g3, fake_clock)
    assert g3.r._shared[anim.ANGLE] == pytest.approx(coasted(3 * STEP, 1))


@pytest.mark.parametrize("transition", ["landing", "closing"])
@pytest.mark.parametrize("fps_cap, late", [(10, False), (15, False), (20, True)], ids=["10fps", "15fps", "late-round"])
def test_angle_runs_on__skipped_last_frame(make_panel, fake_clock, transition, fps_cap, late):
    # The slow tiers and a late round skip the last frame of a transition. The spin that takes over at its planned
    # end still starts one step after where the plan ends, not after the last angle that was drawn.
    g = rig(make_panel, fake_clock, fps_cap=fps_cap)
    if transition == "landing":
        g.r.post(anim.Landing(GD))
        length, last_angle = 16, 16 * STEP
    else:
        g.r.post(anim.Ambient(GD))
        g.r.step()
        g.r.post(anim.Closing(GD))
        length, last_angle = 12, 11 * STEP
    for _ in range(100):
        before = g.r._shared.get(anim.ANGLE)
        delay = g.r.step()
        if g.r._request.name == "Spin":
            break
        # A late round: after the frame before the last one the next round comes a whole 0.1 s on
        fake_clock.advance(0.1 if late and g.r._last == length - 2 else delay)
    assert g.r._request.name == "Spin"
    assert g.r._last == 0  # the spin's own first frame
    assert before == pytest.approx(last_angle - STEP)  # the frame before the last was the last one drawn
    assert g.r._shared[anim.ANGLE] == pytest.approx(last_angle + STEP)
    panel_matches(g, screens.playing(GD, last_angle + STEP))


def test_angle_runs_on__a_cut_transition_keeps_the_angle_on_show(make_panel, fake_clock):
    # Another request cuts a landing short: the spin after it starts where the record was seen, not at the plan's end
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Landing(GD))
    g.r.step()
    for _ in range(6):
        tick(g, fake_clock)
    shown = g.r._shared[anim.ANGLE]
    assert shown == pytest.approx(7 * STEP)
    g.r.post(anim.Static("notice", lambda: solid((10, 20, 30))))
    g.r.step()
    g.r.post(anim.Spin(GD))
    g.r.step()
    assert g.r._shared[anim.ANGLE] == pytest.approx(shown)  # (the panel itself shows a crossfade to it)


def test_scene_made_once(make_panel, fake_clock, monkeypatch):
    made = []
    real = screens.scene_for
    monkeypatch.setattr(screens, "scene_for", lambda *a, **k: made.append(k.get("step", 0)) or real(*a, **k))
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Opening(GD))
    g.r.step()
    home = g.r._shared[anim.HOME][1]
    fake_clock.advance(1.2)  # Opening is over: Ambient takes the scene over
    g.r.step()
    assert g.r._request.name == "Ambient" and g.r._run.watch is home.scene
    assert g.r._shared[anim.HOME][1] is home and made == [0]
    # An update of the app is the same screen: the scene goes on
    g.r.post(anim.Ambient(replace(GD, frac=0.5)))
    g.r.step()
    assert g.r._shared[anim.HOME][1] is home and made == [0]
    # A melt keeps the two, and the second one is made once
    g.r.post(anim.Ambient(NEXT, 1, True))
    g.r.step()
    new = g.r._shared[anim.HOME][1]
    assert new is not home and g.r._shared[anim.OLD] is home and made == [0, 1]
    tick(g, fake_clock)
    assert g.r._shared[anim.HOME][1] is new and made == [0, 1]
    fake_clock.advance(1.5)
    g.r.step()  # the melt is over: the old scene goes
    assert anim.OLD not in g.r._shared and g.r._shared[anim.HOME][1] is new
    # They go with the screen
    g.r.post(anim.Spin(GD))
    g.r.step()
    assert anim.HOME not in g.r._shared and anim.OLD not in g.r._shared
    assert made == [0, 1]


def test_scene_warmed_first(make_panel, fake_clock, monkeypatch):
    in_frame, calls = [], []
    for run in (anim._OpeningRun, anim._AmbientRun):
        monkeypatch.setattr(run, "frame", flagged(run.frame, in_frame))
    real = screens.scene_for

    def spied(*args, **kwargs):
        scene = real(*args, **kwargs)
        inner = scene.frame

        def frame(t):
            if not [c for c in calls if c[0] is scene]:
                calls.append((scene, t, bool(in_frame), len(g.pushes)))
                fake_clock.advance(0.2)  # the slow first call
            return inner(t)

        scene.frame = frame
        return scene

    monkeypatch.setattr(screens, "scene_for", spied)
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Opening(GD))
    g.r.step()
    assert [c[1:] for c in calls] == [(0.0, False, 0)]  # before the run's first frame, and before any push
    fake_clock.advance(1.2)
    g.r.step()
    pushed = len(g.pushes)
    g.r.post(anim.Ambient(NEXT, 1, True))
    g.r.step()
    assert [c[1:] for c in calls][1:] == [(0.0, False, pushed)]  # the new scene, while the old one is what is on show
    for _ in range(25):
        tick(g, fake_clock)
    assert len(calls) == 2
    for name in ("Opening", "Ambient"):
        assert g.r.stats()["animations"][name]["draw_worst_ms"] < 100, name  # the 200 ms are in no frame's draw time


def flagged(frame, flag):
    def wrapped(self, i):
        flag.append(1)
        try:
            return frame(self, i)
        finally:
            flag.pop()
    return wrapped


def test_melt_and_caption(make_panel, fake_clock):
    old_ref, new_ref = screens.scene_for(GD), screens.scene_for(NEXT, step=1)
    new_ref.frame(0.0)  # warmed when the request starts
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Ambient(GD))
    g.r.step()
    told = 0.0
    for _ in range(3):
        tick(g, fake_clock)
        told += 0.05
    panel_matches(g, screens.ambient(GD, told, old_ref))  # without caption=True there is none
    g.r.post(anim.Ambient(NEXT, 1, True))
    g.r.step()
    tnew, last = 0.0, -1

    def caption(i):
        out = i - 126
        return i / 6 if i < 6 else 1.0 if out < 0 else max(0.0, 1 - out / 6)

    def check(first=False):
        nonlocal told, tnew, last
        i = g.r._last
        dt = min(1.0, (i - last) / 20)
        told += 1 / 20 if first else dt  # the old scene steps a frame at the first one, the new one stands at t=0
        tnew += 0.0 if first else dt
        new = screens.ambient(NEXT, tnew, new_ref, caption(i))
        want = Image.blend(screens.ambient(GD, told, old_ref), new, (i + 1) / 20) if i < 20 else new
        panel_matches(g, want)
        last = i
        return i

    assert check(first=True) == 0
    for k in (1, 2):
        tick(g, fake_clock)
        assert check() == k
    tick(g, fake_clock, 0.85)  # a late round: the clocks go on by that, and no frame is made up
    assert check() == 19
    tick(g, fake_clock)
    assert check() == 20 and anim.OLD not in g.r._shared  # the melt is over: the new scene alone
    tick(g, fake_clock, 5.25)  # the caption holds for 6 s, and the clock never leaps by more than a second
    assert check() == 125
    tick(g, fake_clock, 0.2)
    assert check() == 129  # half way out
    tick(g, fake_clock, 0.15)
    assert check() == 132  # gone


def test_ambient_runs_declare_the_scene_to_watch(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    slow_panel(g, 0.25)  # a few frames a second
    g.r.post(anim.Ambient(GD))
    play(g, fake_clock, 6.0)
    assert [name for name, _ in g.slow] == ["Ambient"]  # once, for the scene
    first = g.r._run.watch
    g.r.post(anim.Ambient(NEXT, 1, False))
    g.r.step()
    assert g.r._run.watch is not first  # the scene of the melt: counted on its own
    play(g, fake_clock, 6.0)
    assert [name for name, _ in g.slow] == ["Ambient", "Ambient"]  # it may be called slow again


def test_retarget__ambient_during_opening_replaces_what_follows(make_panel, fake_clock, opening_frames):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    g.r.post(anim.Opening(GD))  # its own way in: no blend, the first frame at once
    g.r.step()
    panel_matches(g, opening_frames[0])
    for _ in range(5):
        tick(g, fake_clock)
    later = anim.Ambient(replace(GD, frac=0.5), 0, False)
    g.r.post(later)
    g.r.step()
    panel_matches(g, opening_frames[5])  # Opening is not cut
    tick(g, fake_clock)
    panel_matches(g, opening_frames[6])
    fake_clock.advance(1.2)
    g.r.step()
    assert g.r._request is later
    panel_matches(g, screens.ambient(later.show, 0.0, screens.scene_for(GD)))


def test_retarget__a_playing_spin_during_closing_replaces_what_follows(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Ambient(GD))
    g.r.step()
    last = g.r._picture().copy()
    g.r.post(anim.Closing(GD))
    g.r.step()
    panel_matches(g, screens.closing(GD, 0, 0.0, last))  # no blend in
    for _ in range(3):
        tick(g, fake_clock)
    update = replace(GD, frac=0.4)
    spin = anim.Spin(update)
    g.r.post(spin)
    g.r.step()
    panel_matches(g, screens.closing(GD, 3, 3 * STEP, last))  # Closing is not cut
    fake_clock.advance(1.0)
    g.r.step()
    assert g.r._request is spin
    # A Spin with a seek, or a paused one, is not what Closing hands over to: it takes over at once
    g.r.post(anim.Ambient(GD))
    g.r.step()
    g.r.post(anim.Closing(GD))
    g.r.step()
    g.r.post(anim.Spin(GD, "pause"))
    g.r.step()
    assert g.r._request.name == "Spin"


def test_shutdown_has_its_own_way_in(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Spin(GD))
    g.r.step()
    g.r.post(anim.ShutDown())
    g.r.step()
    panel_matches(g, shut_down_picture(slowed(0)))  # no blend between


def test_shutdown_slows(make_panel, fake_clock, monkeypatch):
    boots, fits = [], []
    real_boot, real_fit = screens.boot, anim.fit
    monkeypatch.setattr(screens, "boot", lambda *a, **k: boots.append(a) or real_boot(*a, **k))
    monkeypatch.setattr(anim, "fit", lambda *a, **k: fits.append(a[1]) or real_fit(*a, **k))
    g = rig(make_panel, fake_clock)
    g.r.post(anim.ShutDown())
    for i in range(40):
        g.r.step() if i == 0 else tick(g, fake_clock)
        assert g.r._shared[anim.ANGLE] == pytest.approx(slowed(i))
        if i in (0, 1, 2, 9, 23, 39):  # the same picture as the boot screen's, at angles that are not whole steps
            panel_matches(g, real_boot(slowed(i), *SEE_YOU))
    assert len(boots) == 1 and fits == ["SEE YOU", "SOON"]  # what stands still is composed once, not for each frame
    assert all(abs(slowed(i) / STEP - round(slowed(i) / STEP)) > 1e-3 for i in (1, 2, 9, 23, 39))
    assert g.pushes[0] == FULL and set(g.pushes[1:]) == {SPIN_RECT} and len(g.pushes) == 40  # only the record is turned
    # Then the light fades out over 0.6 s, and the screen is dark
    assert g.light.values[-1] > 0
    play(g, fake_clock, 0.5)
    assert g.light.values[-1] > 0
    play(g, fake_clock, 0.5)
    assert g.light.values[-1] == 0 and g.r._asleep and g.r.step() is None
    assert len(g.pushes) == 40


def test_shutdown_slows__a_failed_drawing_still_goes_dark(make_panel, fake_clock, monkeypatch):
    real, calls = anim.record, []

    def breaking(*args, **kwargs):
        calls.append(1)
        if len(calls) > 3:
            raise RuntimeError("no record")
        return real(*args, **kwargs)

    monkeypatch.setattr(anim, "record", breaking)
    g = rig(make_panel, fake_clock)
    g.r.post(anim.ShutDown())
    g.r.step()
    play(g, fake_clock, 3.0)
    assert [name for name, _ in g.errors] == ["ShutDown"]
    assert g.light.values[-1] == 0 and g.r._asleep


def test_shutdown_slows__after_it_is_dark(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.ShutDown())
    g.r.step()
    fake_clock.advance(2.0)  # late: the last frame is still drawn
    play(g, fake_clock, 1.0)
    angle = g.r._shared[anim.ANGLE]
    assert angle == pytest.approx(slowed(39)) and g.light.values[-1] == 0
    pushed, lit = len(g.pushes), len(g.light.values)
    g.r.sleep()  # nothing to do: it is dark
    g.r.post(anim.Spin(GD, "pause"))  # kept for the wake, not drawn
    play(g, fake_clock, 1.0)
    assert len(g.pushes) == pushed and len(g.light.values) == lit
    g.r.wake()
    run_until_idle(g.r, fake_clock)
    panel_matches(g, screens.playing(GD, angle, "pause"))
    assert g.light.values[-1] == 0.8
    # A wake with nothing posted shows the shutdown again, which ends in the dark again
    h = rig(make_panel, fake_clock)
    h.r.post(anim.ShutDown())
    h.r.step()
    fake_clock.advance(2.0)
    play(h, fake_clock, 1.0)
    h.r.wake()
    h.r.step()
    panel_matches(h, shut_down_picture(slowed(0)))
    play(h, fake_clock, 3.0)
    assert h.light.values[-1] == 0


def test_shutdown_slows__a_post_in_the_middle_takes_over(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(anim.ShutDown())
    g.r.step()
    for _ in range(8):
        tick(g, fake_clock)
    angle = g.r._shared[anim.ANGLE]
    g.r.post(anim.Spin(GD, "pause"))
    run_until_idle(g.r, fake_clock)
    panel_matches(g, screens.playing(GD, angle, "pause"))  # the record is where the shutdown left it, and the light stays
    assert g.light.values[-1] == 0.8 and not g.r._asleep
    # Once dark, two posts: the newest is what the wake shows, not the shutdown
    h = rig(make_panel, fake_clock)
    h.r.post(anim.ShutDown())
    h.r.step()
    fake_clock.advance(2.0)
    play(h, fake_clock, 1.0)
    assert h.light.values[-1] == 0
    h.r.post(anim.Spin(OTHER, "pause"))
    h.r.post(anim.Spin(GD, "stop"))
    play(h, fake_clock, 1.0)
    h.r.wake()
    run_until_idle(h.r, fake_clock)
    panel_matches(h, screens.playing(GD, h.r._shared[anim.ANGLE], "stop"))
    assert h.light.values[-1] == 0.8


def test_sleep_and_wake__twice(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    g.r.post(Scene("one", lambda i: solid((200, 60, 30))))
    run_until_idle(g.r, fake_clock)
    g.r.sleep()
    g.r.sleep()  # the light is already going out: not started again
    play(g, fake_clock, 1.0)
    assert g.light.values[-1] == 0
    pushed, lit = len(g.pushes), len(g.light.values)
    g.r.sleep()  # dark already
    play(g, fake_clock, 1.0)
    assert len(g.pushes) == pushed and len(g.light.values) == lit
    g.r.wake()
    g.r.wake()
    run_until_idle(g.r, fake_clock)
    panel_matches(g, solid((200, 60, 30)))
    assert g.light.values[-1] == 0.8
    lit = len(g.light.values)
    g.r.wake()  # awake already, nothing posted: nothing happens
    play(g, fake_clock, 1.0)
    assert len(g.light.values) == lit and g.light.values[-1] == 0.8
    panel_matches(g, solid((200, 60, 30)))


@pytest.mark.parametrize("case", ["crossfade", "melt", "opening"])
def test_sleep_and_wake__in_the_middle_of_a_transition(make_panel, fake_clock, case):
    g = rig(make_panel, fake_clock)
    shown_again = None  # the request the wake begins, for the melt and the opening
    if case == "crossfade":
        g.r.post(anim.Spin(GD, "pause"))
        run_until_idle(g.r, fake_clock)
        want = screens.dial(GD, MAY77, GD_YEARS)
        g.r.post(anim.Dial(GD, MAY77, GD_YEARS))
    elif case == "melt":
        g.r.post(anim.Ambient(GD))
        g.r.step()
        want = None
        shown_again = anim.Ambient(NEXT, 1, False)
        g.r.post(shown_again)
    else:
        want = None
        shown_again = anim.Opening(GD)
        g.r.post(shown_again)
    g.r.step()
    for _ in range(2):
        tick(g, fake_clock)
    g.r.sleep()
    play(g, fake_clock, 1.0)
    assert g.light.values[-1] == 0
    dark_at = g.r._last  # the frame the scene stood at when the light went out: the fade-out drew on to here
    assert dark_at >= 10 or case == "crossfade"
    g.r.wake()
    g.r.step()
    if shown_again is not None:
        assert g.r._request == shown_again  # the wake begins the request that was on show, not an earlier one
    play(g, fake_clock, 2.0)  # the request is shown again from its start, and its blends or frames run out
    assert g.light.values[-1] == 0.8 and g.errors == []
    assert anim.OLD not in g.r._shared  # no half-melt left over
    if want is not None:
        panel_matches(g, want)
    else:
        # The scene of the request, made apart and set to the time its clock must have. A melt's new scene went
        # on from where it stood in the dark, one frame (1/20 s) for each frame since. An opening leaves the
        # scene at 0 and hands it to Ambient at 0, which runs it on from there.
        ended = anim.Ambient(shown_again.show, getattr(shown_again, "step", 0), False)
        assert g.r._request == ended
        frames = g.r._last
        assert frames >= 10
        scene = screens.scene_for(ended.show, step=ended.step)
        scene.frame(0.0)
        at = (dark_at + frames) / 20 if case == "melt" else frames / 20
        panel_matches(g, screens.ambient(ended.show, at, scene))


def test_hold_bar__over_a_running_ambient_then_released(make_panel, fake_clock):
    ref = screens.scene_for(GD)
    g = rig(make_panel, fake_clock)
    g.r.post(anim.Ambient(GD))
    g.r.step()
    told = 0.0
    for _ in range(3):
        tick(g, fake_clock)
        told += 0.05
    held_at = fake_clock()
    g.r.hold(HOLD_TEXT)
    g.r.step()
    panel_matches(g, screens.hold_bar(screens.ambient(GD, told, ref), HOLD_TEXT, 0.0))
    for _ in range(12):  # past the end of the fill: the bar is over every new frame of the scene
        tick(g, fake_clock)
        told += 0.05
        frac = min(1.0, (fake_clock() - held_at) / 0.45)
        panel_matches(g, screens.hold_bar(screens.ambient(GD, told, ref), HOLD_TEXT, frac))
    assert frac == 1.0
    del g.pushes[:]
    g.r.release()
    g.r.step()
    assert g.pushes == [BAR_RECT]  # the top of the picture underneath, and only that
    panel_matches(g, screens.ambient(GD, told, ref))
    tick(g, fake_clock)
    told += 0.05
    panel_matches(g, screens.ambient(GD, told, ref))  # the scene goes on, with no bar


def test_angle_runs_on__a_closing_cut_short_by_another_spin(make_panel, fake_clock):
    for other in (anim.Spin(OTHER), anim.Spin(GD, "pause")):
        g = rig(make_panel, fake_clock)
        g.r.post(anim.Spin(GD))
        g.r.step()
        g.r.post(anim.Closing(GD))
        g.r.step()
        for _ in range(4):
            tick(g, fake_clock)
        angle = g.r._shared[anim.ANGLE]
        g.r.post(other, knob=True)  # a change of the hand has no crossfade
        g.r.step()
        panel_matches(g, screens.playing(other.show, angle, other.state))  # at once, on the angle that was on show


# --- tools/ui_demo.py and tools/pi_bench.py -------------------------------------------------------------

DEMO = ROOT / "tools" / "ui_demo.py"
PI_BENCH = ROOT / "tools" / "pi_bench.py"
STAT_LINE = (
    r"[A-Za-z]+( \(\d+\))?: \d+\.\d fps, draw \d+\.\d ms \(worst \d+\.\d\), "
    r"push \d+\.\d ms \(worst \d+\.\d\), wait \d+\.\d ms \(worst \d+\.\d\), skipped \d+, built \d+/\d+, "
    r"(20|15|10) fps tier, \d+ frames"
)
HEADER_LINE = (
    r"rotation (90|270), offset [01], colour order (rgb|bgr), push path (block|image), brightness [0-9.]+, "
    r"light (pwm|on/off|none)"
)
# The tour in the order of the brief: boot, dial and its rolls, travel, landing, the playing spin, the hold bar,
# the menus, the opening into ambient, the melt, closing, pause, sleep and wake
TOUR_CALLS = (
    [("post", "Boot")] * 2 + [("post", "Dial")] * 7
    + [("post", "Travel"), ("post", "Landing"), ("hold", None), ("release", None), ("post", "ListMenu")]
    + [("post", "Menu")] * 5
    + [("post", "Spin"), ("post", "Opening"), ("post", "Ambient"), ("post", "Closing"), ("post", "Spin"),
       ("sleep", None), ("wake", None)]
)


def load_tool(path, name, monkeypatch):
    """A tool's module, loaded from its file. sys.path is put back afterwards, as the tool edits it."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tool_env(home):
    """A short, explicit environment for a program the tests start: no proxies, no secrets, no user shell."""
    return {"PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"}


def paste_block(out):
    head, marker, block = out.partition("--- paste this back ---\n")
    assert marker, "the paste-back marker is missing"
    return block.splitlines()


def nap(seconds):
    """A wait of a millisecond or two that yields the processor and does not trust the timer: a busy Mac stretches
    time.sleep(0.004) to tenths of a second, and a tour makes dozens of them."""
    end = time.monotonic() + min(seconds, 0.0015)
    while time.monotonic() < end:
        time.sleep(0)


def run_demo(demo, monkeypatch, tmp_path, argv, desc=None, beats=None, ready=None, pace=0.05, draw=True):
    """Run ui_demo.main on the fake panel, with the real renderer thread and a wait of a few ms at most.

    Returns (exit code, the renderer calls made by the tour as (method, request name), the panel, the light).
    `ready` is polled by every wait until it is true, so that a short tour has drawn something. With `draw` False the
    calls are only written down, and the renderer is never asked to draw them.
    """
    monkeypatch.setenv("HOME", str(tmp_path))
    if desc is not None:
        (tmp_path / ".screen_desc").write_text(desc)
    calls, lights = [], []
    for method in ("post", "hold", "release", "sleep", "wake"):
        def spy(self, *args, _real=getattr(render_mod.Renderer, method), _method=method, **kwargs):
            calls.append((_method, getattr(args[0], "name", None) if args else None))
            return _real(self, *args, **kwargs) if draw else None

        monkeypatch.setattr(render_mod.Renderer, method, spy)
    real_light = gpiozero().PWMLED
    monkeypatch.setattr(gpiozero(), "PWMLED", lambda *a, **k: lights.append(real_light(*a, **k)) or lights[-1])

    def sleep(seconds):
        if ready is not None:
            stop = time.monotonic() + 2.0
            while not ready() and time.monotonic() < stop:
                time.sleep(0.002)
        nap(seconds)

    code = demo.main(argv, pace=pace, sleep=sleep, tour=beats)
    assert not [t for t in threading.enumerate() if t.name.startswith("ui-")]  # the thread has stopped
    return code, calls, st7735().ST7735R.instances[-1], (lights[-1] if lights else None)


def test_demo_tour(monkeypatch, tmp_path, capsys):
    demo = load_tool(DEMO, "ui_demo_under_test", monkeypatch)
    code, calls, panel, light = run_demo(demo, monkeypatch, tmp_path, [])
    assert code == 0
    assert calls == TOUR_CALLS
    lines = paste_block(capsys.readouterr().out)
    assert re.fullmatch(HEADER_LINE, lines[0]), lines[0]
    assert all(re.fullmatch(STAT_LINE, line) for line in lines[1:] if re.match(r"[A-Za-z]+( \(\d+\))?:", line)), lines
    assert light.values[-1] == 0 and light.closed  # faded out and released


def test_demo_tour__a_swapped_step_is_seen(monkeypatch, tmp_path, capsys):
    # The order is the point of the tour: the same run with two steps the other way round does not match
    demo = load_tool(DEMO, "ui_demo_swapped", monkeypatch)
    real = demo.build_tour

    def swapped(eng):
        beats = real(eng)
        beats[-1], beats[-2] = beats[-2], beats[-1]
        return beats

    monkeypatch.setattr(demo, "build_tour", swapped)
    # Only the order of the calls is looked at here, so nothing is drawn (the plain tour above draws all of it)
    _, calls, *_ = run_demo(demo, monkeypatch, tmp_path, [], draw=False)
    assert calls != TOUR_CALLS and sorted(map(str, calls)) == sorted(map(str, TOUR_CALLS))


def test_demo_tour__repeated_animations_keep_their_numbers(monkeypatch):
    demo = load_tool(DEMO, "ui_demo_repeats", monkeypatch)
    numbers = iter([{"frames": n, "fps": 20.0, "draw_avg_ms": 1.0, "draw_worst_ms": 2.0, "push_avg_ms": 1.0,
                     "push_worst_ms": 2.0, "wait_avg_ms": 3.0, "wait_worst_ms": 4.0, "skipped": 0, "built": 0,
                     "tier": 20} for n in (30, 12, 40)])
    renderer = SimpleNamespace(stats=lambda: {"animations": {"Spin": next(numbers)}}, post=lambda r: None)
    out = []
    beats = [demo.Beat("spin", lambda r: None, 0.0, "Spin") for _ in range(3)]
    demo.play(renderer, beats, 1.0, lambda s: None, {}, out)
    assert [label for label, _ in out] == ["Spin", "Spin (2)", "Spin (3)"]
    assert [v["frames"] for _, v in out] == [30, 12, 40]


@pytest.mark.parametrize(
    "argv, desc, rotation, offset, order, brightness, path",
    [
        ([], None, 90, 0, "rgb", "0.65", "block"),
        (["--flip", "--bgr", "--brightness", "0.5"], None, 270, 0, "bgr", "0.5", "block"),
        (["--rgb"], "bgr: true\npsychedelic_row: true\n", 90, 1, "rgb", "0.65", "block"),
        ([], "bgr: true\n", 90, 0, "bgr", "0.65", "block"),
        (["--stock", "--brightness", "1"], None, 90, 0, "rgb", "1", "image"),
        (["--in-order"], None, 90, 0, "rgb", "0.65", "block"),
    ],
    ids=["none", "flip-bgr-dim", "rgb-over-file", "bgr-file", "stock", "in-order"],
)
def test_demo_flags(monkeypatch, tmp_path, capsys, argv, desc, rotation, offset, order, brightness, path):
    blocks = []
    monkeypatch.setattr(st7735().ST7735R, "_block", lambda self, *a: blocks.append(a), raising=False)
    demo = load_tool(DEMO, "ui_demo_flags", monkeypatch)
    beats = [demo.Beat("boot", lambda r: r.post(anim.Boot("GIZZSTREAM")), 0.5, "Boot")]
    panel_of = lambda: st7735().ST7735R.instances and (blocks or st7735().ST7735R.instances[-1].images)
    code, calls, panel, light = run_demo(demo, monkeypatch, tmp_path, argv, desc, beats=beats, ready=panel_of)
    assert code == 0
    assert panel.rotation == rotation and panel.options["bgr"] is (order == "bgr")
    assert panel.options.get("x_offset", 0) == offset
    assert paste_block(capsys.readouterr().out)[0] == (
        f"rotation {rotation}, offset {offset}, colour order {order}, push path {path}, brightness {brightness}, light pwm"
    )
    assert bool(blocks) == (path == "block") and bool(panel.images) == (path == "image")
    assert light.closed and light.values[-1] == 0 and max(light.values) <= float(brightness)


def test_demo_flags__a_panel_that_cannot_be_opened(monkeypatch, tmp_path, capsys):
    def refuses(*args, **kwargs):
        raise OSError("SPI is busy")

    monkeypatch.setattr(st7735(), "ST7735R", refuses)
    demo = load_tool(DEMO, "ui_demo_closed", monkeypatch)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert demo.main([], pace=0.01) == 1
    out = capsys.readouterr().out
    assert "Could not open the panel" in out and "SPI is busy" in out
    assert "sudo systemctl stop timemachine" in out
    assert "--- paste this back ---" not in out


def test_demo_flags__a_bad_pair_of_flags_is_refused(monkeypatch, capsys):
    demo = load_tool(DEMO, "ui_demo_pair", monkeypatch)
    with pytest.raises(SystemExit):
        demo.main(["--rgb", "--bgr"])
    capsys.readouterr()


def test_demo_flags__ctrl_c_still_cleans_up(monkeypatch, tmp_path, capsys):
    demo = load_tool(DEMO, "ui_demo_interrupt", monkeypatch)

    def interrupt(renderer):
        renderer.post(anim.Boot("GIZZSTREAM"))
        raise KeyboardInterrupt

    code, _, panel, light = run_demo(demo, monkeypatch, tmp_path, [], beats=[demo.Beat("boot", interrupt, 0.1)])
    out = capsys.readouterr().out
    assert code == 130 and "Interrupted" in out
    assert light.closed and light.values[-1] == 0
    assert paste_block(out)[0].startswith("rotation 90")


def run_demo_that_raises(demo, monkeypatch, tmp_path, lights=None, **kwargs):
    """ui_demo.main on the fake panel; returns (the exception it raised or None, the code, the lights)."""
    monkeypatch.setenv("HOME", str(tmp_path))
    lights = [] if lights is None else lights
    real_light = gpiozero().PWMLED
    monkeypatch.setattr(gpiozero(), "PWMLED", lambda *a, **k: lights.append(real_light(*a, **k)) or lights[-1])
    error, code = None, None
    try:
        code = demo.main([], pace=0.05, **kwargs)
    except BaseException as caught:  # a second Ctrl-C is a BaseException too
        error = caught
    assert not [t for t in threading.enumerate() if t.name.startswith("ui-")]
    return error, code, lights


def test_demo_flags__a_tour_that_cannot_be_built_still_cleans_up(monkeypatch, tmp_path, capsys):
    demo = load_tool(DEMO, "ui_demo_no_tour", monkeypatch)

    def broken(eng):
        raise RuntimeError("no tour today")

    monkeypatch.setattr(demo, "build_tour", broken)
    error, _, lights = run_demo_that_raises(demo, monkeypatch, tmp_path, sleep=lambda s: None)
    capsys.readouterr()
    assert isinstance(error, RuntimeError) and "no tour today" in str(error)
    assert lights and lights[-1].closed and lights[-1].values[-1] == 0  # the pins are released, the light is off


def test_demo_flags__a_renderer_that_cannot_be_built_still_cleans_up(monkeypatch, tmp_path, capsys):
    demo = load_tool(DEMO, "ui_demo_no_renderer", monkeypatch)

    def broken(*args, **kwargs):
        raise RuntimeError("no renderer today")

    monkeypatch.setattr(render_mod, "Renderer", broken)
    error, _, lights = run_demo_that_raises(demo, monkeypatch, tmp_path, sleep=lambda s: None)
    capsys.readouterr()
    assert isinstance(error, RuntimeError) and "no renderer today" in str(error)
    assert lights and lights[-1].closed and lights[-1].values[-1] == 0


def test_demo_flags__a_second_ctrl_c_while_shutting_down_still_cleans_up(monkeypatch, tmp_path, capsys):
    demo = load_tool(DEMO, "ui_demo_twice", monkeypatch)

    def interrupt(renderer):
        renderer.post(anim.Boot("GIZZSTREAM"))
        stop = time.monotonic() + 2.0
        while not (lights and lights[-1].values[-1] > 0) and time.monotonic() < stop:
            time.sleep(0.002)  # until the first picture has lit the light, so that there is a fade to cut short
        raise KeyboardInterrupt

    def sleep(seconds):  # only the fade out at the end of the tour sleeps: the beat raised before its own sleep
        raise KeyboardInterrupt

    lights = []  # the same list the helper fills
    error, code, _ = run_demo_that_raises(
        demo, monkeypatch, tmp_path, lights=lights, tour=[demo.Beat("boot", interrupt, 0.1)], sleep=sleep
    )
    out = capsys.readouterr().out
    assert error is None and code == 130 and "Interrupted again" in out
    assert lights[-1].closed and lights[-1].values[-1] == 0


def test_bar_fill_counts_as_shown_only_when_its_push_worked(make_panel, fake_clock):
    g = rig(make_panel, fake_clock)
    picture = screens.playing(GD, 5 * STEP, "pause")
    g.r.post(anim.Static("still", lambda: picture))
    run_until_idle(g.r, fake_clock)
    cable(g, True)
    g.r.hold(HOLD_TEXT)
    play(g, fake_clock, 0.3)
    assert g.r._bar_fill is None  # the bar never reached the panel
    cable(g, False)
    play(g, fake_clock, 1.5)
    assert g.r._bar_fill is not None
    assert np.array_equal(g.panel.picture, g.disp.shown)  # and it has been sent again, so the panel and the record agree
    assert g.disp.shown[:17, :].any() and not np.array_equal(g.disp.shown, display_mod.pack565(TO_PANEL(picture)))


def test_bench_light_is_off_until_the_first_push_worked(monkeypatch, tmp_path):
    bench = load_tool(PI_BENCH, "pi_bench_light", monkeypatch)
    monkeypatch.setenv("HOME", str(tmp_path))
    lights, out = [], {"cable": True}
    real_light = gpiozero().PWMLED
    monkeypatch.setattr(gpiozero(), "PWMLED", lambda *a, **k: lights.append(real_light(*a, **k)) or lights[-1])

    def block(self, *args):
        if out["cable"]:
            raise RuntimeError("the cable is out")

    def image(self, *args, **kwargs):
        if out["cable"]:
            raise RuntimeError("the cable is out")

    monkeypatch.setattr(st7735().ST7735R, "_block", block, raising=False)
    monkeypatch.setattr(st7735().ST7735R, "image", image, raising=False)
    disp = bench.open_display(False, False)
    assert lights[-1].values[-1] == 0  # nothing has reached the panel yet
    assert bench.push_frame(disp, bytes(160 * 128 * 2)) is False
    for _ in range(5):
        disp.tick()
    assert lights[-1].values[-1] == 0
    out["cable"] = False
    assert bench.push_frame(disp, bytes(160 * 128 * 2)) is True
    for _ in range(40):
        disp.tick()
    assert lights[-1].values[-1] == 1.0
    disp.close()


DEMO_PROBE = """
import runpy
import sys
import time

ns = runpy.run_path(sys.argv[1], run_name="ui_demo_probe")
assert sys.path[0] == sys.argv[2], sys.path[0]
names = sys.argv[3].split(",") + ["timemachine", "test", "numpy", "PIL"]
loaded = sorted(n for n in sys.modules if n.split(".")[0] in names)
assert not loaded, "loaded with the file: %s" % loaded
code = ns["main"](["--no-panel"], pace=0.01, sleep=lambda s: time.sleep(min(s, 0.001)))
assert code == 0, code
hardware = sorted(n for n in sys.modules if n.split(".")[0] in sys.argv[3].split(","))
assert not hardware, "hardware modules loaded: %s" % hardware
print("ok", file=sys.stderr)
"""


def test_demo_without_panel(tmp_path):
    # A fresh interpreter, so that what the tests have imported (and their fake hardware) cannot hide anything
    result = subprocess.run(
        [sys.executable, "-c", DEMO_PROBE, str(DEMO), str(ROOT), ",".join(HARDWARE_MODULES)],
        cwd=tmp_path, env=tool_env(tmp_path), capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr[-1200:]
    assert result.stderr.endswith("ok\n"), result.stderr[-1200:]
    lines = paste_block(result.stdout)
    assert lines[0] == "rotation 90, offset 0, colour order rgb, push path block, brightness 0.65, light none", lines[0]
    assert all(re.fullmatch(STAT_LINE, line) for line in lines[1:] if re.match(r"[A-Za-z]+( \(\d+\))?:", line))


def test_bench_uses_display(monkeypatch, tmp_path, capsys):
    bench = load_tool(PI_BENCH, "pi_bench_via_display", monkeypatch)
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".screen_desc").write_text("psychedelic_row: true\nbgr: true\n")
    monkeypatch.setattr(bench, "run_math", lambda *a, **k: ({"swirl": 1.0}, 2.0, 3.0), raising=False)
    # The bench paces its frames with a real sleep, which a busy Mac stretches to tenths of a second
    monkeypatch.setattr(bench, "time", SimpleNamespace(perf_counter=time.perf_counter, sleep=lambda seconds: None))
    pushes, lights = [], []
    monkeypatch.setattr(
        st7735().ST7735R, "_block", lambda self, x0, y0, x1, y1, data: pushes.append(((x0, y0, x1, y1), len(data))),
        raising=False,
    )
    real_light = gpiozero().PWMLED
    monkeypatch.setattr(gpiozero(), "PWMLED", lambda *a, **k: lights.append(real_light(*a, **k)) or lights[-1])
    assert bench.main(["--screen"], scene_seconds=0.02) == 0
    capsys.readouterr()
    panel = st7735().ST7735R.instances[-1]
    assert panel.options["bgr"] is True
    assert (panel.options["x_offset"], panel.options["y_offset"]) == (1, 1)
    # The offset of a psychedelic panel: its edge is cleared first, then every push is the whole panel
    assert pushes[0][0] == (-1, -1, 127, 159)
    assert {box for box, _ in pushes[1:]} == {(0, 0, 127, 159)}
    assert lights[0].values[-1] == 1.0 and not lights[0].closed  # the full light of the bench, left on as before
