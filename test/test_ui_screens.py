"""Tests of the new screens and of the classic text fix in controls._getfontsize.

Without raqm, every test whose result depends on text layout fails with one message; none skips.
"""
import ast
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from collections import namedtuple
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont, features

from timemachine import showdata
from timemachine.ui import records, screens, text, theme

from . import ui_samples

ROOT = Path(__file__).resolve().parent.parent
FONTS = "timemachine/fonts/"
INK = (255, 255, 255)


def need_raqm():
    """Fail, never skip: a skipped comparison looks like a pass."""
    problem = ui_samples.raqm_problem()
    if problem:
        pytest.fail(problem, pytrace=False)


def font_file(name):
    return str(Path(__file__).resolve().parent.parent / FONTS / name)


# --- raqm_message -------------------------------------------------------------------------


def test_raqm_message__without_raqm_the_guard_fails_and_names_the_install_command(monkeypatch):
    monkeypatch.setattr(features, "check", lambda name: False)
    expected = (
        "raqm text layout is off, so text spacing cannot match the references. "
        "On a Mac: brew install fribidi. See DEVELOP.md."
    )
    assert ui_samples.raqm_problem() == expected
    # BaseException, so a guard that skips is caught here and fails the test, not skipped by it.
    with pytest.raises(BaseException) as raised:
        need_raqm()
    assert isinstance(raised.value, pytest.fail.Exception)
    assert str(raised.value) == expected


def test_raqm_message__with_raqm_nothing_is_reported(monkeypatch):
    monkeypatch.setattr(features, "check", lambda name: True)
    assert ui_samples.raqm_problem() is None
    need_raqm()


def test_raqm_message__the_check_asks_for_raqm(monkeypatch):
    asked = []
    monkeypatch.setattr(features, "check", lambda name: asked.append(name) or True)
    ui_samples.raqm_problem()
    assert asked == ["raqm"]


# --- the classic text fix -----------------------------------------------------------------

# The test's own fonts: file, size and the attribute of controls.screen they stand for.
CLASSIC_FONTS = {
    "boldfont": ("DejaVuSansMono-Bold.ttf", 33),
    "boldsmall": ("DejaVuSansMono-Bold.ttf", 22),
    "font": ("ariallgt.ttf", 30),
    "smallfont": ("ariallgt.ttf", 20),
    "oldfont": ("FreeMono.ttf", 20),
    "largefont": ("FreeMono.ttf", 30),
    "hugefont": ("FreeMono.ttf", 40),
}
PLAIN_TEXTS = ["Grateful Dead", "Wi-Fi 12/31", "Update failed", "Hello, World", "x"]


def own_font(attribute):
    file, size = CLASSIC_FONTS[attribute]
    return ImageFont.truetype(font_file(file), size)


def own_picture(width, height, text, font, loc=(0, 0)):
    picture = Image.new("RGB", (width, height))
    ImageDraw.Draw(picture).text(loc, text, font=font, fill=INK)
    return picture


def ink_bands(picture):
    """Runs of consecutive rows that hold any ink, as (first, last) pairs."""
    width, height = picture.size
    pixels = picture.load()
    inked = [any(pixels[x, y] != (0, 0, 0) for x in range(width)) for y in range(height)]
    bands = []
    for y, row in enumerate(inked):
        if row and (not bands or bands[-1][1] != y - 1):
            bands.append([y, y])
        elif row:
            bands[-1][1] = y
    return bands


def test_classic_multiline_text__three_lines_are_drawn_as_three_bands_and_match_plain_drawing(screen):
    need_raqm()
    text = "Time\n  Machine\n   Loading..."
    screen.show_text(text)
    assert len(ink_bands(screen.image)) == 3
    expected = own_picture(screen.width, screen.height, text, own_font("font"))
    assert screen.image.tobytes() == expected.tobytes()


def test_classic_multiline_text__a_line_break_is_measured_as_a_space(screen):
    from timemachine import controls

    need_raqm()
    font = own_font("smallfont")
    left, top, right, bottom = font.getbbox("A B")
    assert controls._getfontsize(font, "A\n\nB") == (abs(right - left), abs(bottom - top) + 2)
    assert controls._getfontsize(font, "A\nB") == (abs(right - left), abs(bottom - top) + 2)


def test_classic_multiline_text__a_failure_that_remains_goes_to_the_caller():
    from timemachine import controls

    class Refuses:
        calls = []

        def getbbox(self, message):
            self.calls.append(message)
            raise RuntimeError("refused")

    font = Refuses()
    with pytest.raises(RuntimeError):
        controls._getfontsize(font, "A\nB")
    assert font.calls == ["A\nB", "A B"]


@pytest.mark.parametrize("attribute", list(CLASSIC_FONTS))
def test_classic_text_unchanged__the_font_is_the_one_loaded_today(screen, attribute):
    need_raqm()
    loaded, own = getattr(screen, attribute), own_font(attribute)
    assert loaded.size == own.size
    assert loaded.layout_engine == own.layout_engine
    assert loaded.getname() == own.getname()


@pytest.mark.parametrize("attribute", list(CLASSIC_FONTS))
def test_classic_text_unchanged__measuring_without_a_line_break_is_getbbox_plus_two(attribute):
    from timemachine import controls

    need_raqm()
    font = own_font(attribute)
    for text in PLAIN_TEXTS:
        left, top, right, bottom = font.getbbox(text)
        assert controls._getfontsize(font, text) == (abs(right - left), abs(bottom - top) + 2), text


@pytest.mark.parametrize("attribute", list(CLASSIC_FONTS))
def test_classic_text_unchanged__drawn_pixels_equal_plain_drawing(screen, attribute):
    need_raqm()
    font = own_font(attribute)
    for text in PLAIN_TEXTS:
        screen.show_text(text, font=getattr(screen, attribute), loc=(3, 5), clear=True)
        expected = own_picture(screen.width, screen.height, text, font, loc=(3, 5))
        assert screen.image.tobytes() == expected.tobytes(), text


def test_classic_text_unchanged__a_font_that_accepts_a_line_break_is_asked_once_and_unaltered():
    from timemachine import controls

    class Accepts:
        def __init__(self):
            self.calls = []

        def getbbox(self, message):
            self.calls.append(message)
            return (2, 3, 12, 11)

    font = Accepts()
    assert controls._getfontsize(font, "A\nB\n\nC") == (10, 10)
    assert font.calls == ["A\nB\n\nC"]


# --- import_light -------------------------------------------------------------------------

HARDWARE_MODULES = "board,digitalio,adafruit_rgb_display,gpiozero,mpv,spidev,RPi"

# What each module may import, read from its source: nothing from the app, the player or the clock.
ALLOWED_IMPORTS = {
    "text": {"timemachine.showdata", "timemachine.ui.theme"},
    # "timemachine.ui" stands for `from timemachine.ui import viz`.
    "screens": {
        "math", "dataclasses", "numpy", "PIL", "timemachine.ui",
        "timemachine.ui.records", "timemachine.ui.text", "timemachine.ui.theme",
    },
}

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
# showdata is the one module outside ui that text may load: pure, standard library only.
others = sorted(n for n in sys.modules if n.startswith("timemachine.") and not n.startswith("timemachine.ui")
                and n != "timemachine.showdata")
assert not others, "other timemachine modules loaded: %s" % others
print("ok")
"""


def imported_names(module):
    """Every module the source of timemachine/ui/<module>.py imports, wherever in the file the import stands."""
    tree = ast.parse((ROOT / "timemachine" / "ui" / f"{module}.py").read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
    return names


@pytest.mark.parametrize("module", list(ALLOWED_IMPORTS))
def test_import_light__importing_draws_nothing_and_loads_no_hardware(module, tmp_path):
    env = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(
        [sys.executable, "-c", IMPORT_PROBE, f"timemachine.ui.{module}", HARDWARE_MODULES],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"{module}: {result.stderr[-800:]}"
    assert result.stdout.strip() == "ok"


@pytest.mark.parametrize("module", list(ALLOWED_IMPORTS))
def test_import_light__the_source_imports_only_the_allowed_modules(module):
    assert imported_names(module) == ALLOWED_IMPORTS[module]


# --- one_line_text ------------------------------------------------------------------------

BREAKS = {
    "lf": "\n",
    "cr": "\r",
    "crlf": "\r\n",
    "nel": "\u0085",
    "file-separator": "\u001c",
    "line-separator": " ",
    "paragraph-separator": " ",
    # Not white space to str.split, so only a function that really cleans its text treats it as a space.
    "control": "\x01",
}


def on_picture(call):
    """What `call` returns and the pixels it drew, on a fresh 160x128 picture."""
    picture = Image.new("RGB", (160, 128))
    return call(ImageDraw.Draw(picture)), picture.tobytes()


# Each entry takes one text and returns what can be compared. Later builds add the screens here.
TEXT_TAKERS = {
    "fit": lambda t: on_picture(lambda d: text.fit(d, t, theme.TEXT(14), 60)),
    "wrap": lambda t: on_picture(lambda d: text.wrap(d, t, theme.TEXT(14), 60, 2)),
    "shrink": lambda t: on_picture(lambda d: text.shrink(d, t, (30, 20, 12), 60).size),
    "label": lambda t: on_picture(lambda d: text.label(d, (4, 40), t, theme.INK)),
    "label_backed": lambda t: on_picture(lambda d: text.label(d, (150, 40), t, theme.INK, anchor="ra", backed=True)),
    "chip": lambda t: on_picture(lambda d: text.chip(d, 4, 40, t, theme.AMBER)),
    "tape_row": lambda t: text.tape_row(f"gd77.sbd.{t}"),
    "clean_track": lambda t: text.clean_track(t, 3),
}


def sample(separator):
    return f"Alpha{separator}Beta Gamma Delta Epsilon"


def test_one_line_text__the_function_changes_only_breaks_controls_and_the_ends():
    assert text.one_line(None) == ""
    assert text.one_line("  A  ") == "A"
    assert text.one_line("\n A \n") == "A"
    assert text.one_line("A\r\n\r\nB") == "A B"
    assert text.one_line("A\x00\x01B") == "A B"
    # The run becomes one space; the spaces around it stay.
    assert text.one_line("A \n B") == "A   B"
    assert text.one_line("A  B") == "A  B"
    # A no-break space and a zero-width space are neither breaks nor controls.
    assert text.one_line("A B​C") == "A B​C"
    assert text.one_line("Café…") == "Café…"


@pytest.mark.parametrize("separator", list(BREAKS.values()), ids=list(BREAKS))
def test_one_line_text__the_function_makes_each_break_one_space(separator):
    assert text.one_line(f"A{separator}B") == "A B"
    assert text.one_line(f"A{separator}{separator}B") == "A B"


@pytest.mark.parametrize("name", list(TEXT_TAKERS))
@pytest.mark.parametrize("separator", list(BREAKS.values()), ids=list(BREAKS))
def test_one_line_text__a_helper_treats_a_break_as_a_space(name, separator):
    need_raqm()
    assert TEXT_TAKERS[name](sample(separator)) == TEXT_TAKERS[name](sample(" "))


@pytest.mark.parametrize("name", ["label", "chip", "fit"])
def test_one_line_text__two_ordinary_spaces_stay_two(name):
    need_raqm()
    assert TEXT_TAKERS[name]("A  B") != TEXT_TAKERS[name]("A B")


# --- clean_track --------------------------------------------------------------------------

# Position of the track in the show for every title of the table.
N = 7


@pytest.mark.parametrize(
    "title, expected",
    [
        pytest.param("03 Chilly Water", "Chilly Water", id="leading-zero-number"),
        pytest.param("25 or 6 to 4", "25 or 6 to 4", id="number-is-part-of-the-name"),
        pytest.param("d1t03 Sugaree", "Sugaree", id="disc-and-track-number"),
        pytest.param("7 Foo", "Foo", id="number-equals-position"),
        pytest.param("8 Foo", "8 Foo", id="number-differs-from-position"),
        pytest.param("", "Track 7", id="empty"),
        pytest.param(None, "Track 7", id="none"),
        pytest.param("Audio Track", "Track 7", id="audio-track"),
        pytest.param("Track", "Track 7", id="track"),
        pytest.param("Untitled", "Track 7", id="untitled"),
        pytest.param("Set Break", "Set Break", id="set-break"),
        pytest.param("Scarlet Begonias ->", "Scarlet Begonias ->", id="segue"),
        pytest.param("Dark Star (encore)", "Dark Star (encore)", id="parentheses"),
        pytest.param("KingGizzard2022-10-05t00 - pre show.mp3", "Pre show", id="name-date-track-and-extension"),
        pytest.param("pre show.mp3", "pre show", id="extension-only-keeps-case"),
        pytest.param("Audio Track.mp3", "Track 7", id="audio-track-with-extension"),
        pytest.param("gd77-05-08d1t02 Sugaree.flac", "Sugaree", id="short-year-date"),
        pytest.param("gd1977-05-08s2t02 - 02 dark star.shn", "Dark star", id="prefix-then-number-then-capital"),
        pytest.param("ph951231d1t01 punch you in the eye.flac", "Punch you in the eye", id="date-without-separators"),
        pytest.param("gd1977-05-08d1t02.flac", "Track 7", id="prefix-is-the-whole-title"),
        pytest.param("gd1977-05-08.mp3", "Track 7", id="file-code-only-is-nameless"),
        pytest.param("Live 1977-05-08", "Live 1977-05-08", id="date-not-glued-to-a-name"),
        pytest.param("Sugaree (http://archive.org/x.mp3)", "Sugaree", id="url-in-brackets"),
        pytest.param("Sugaree - www.archive.org", "Sugaree", id="url-at-the-end"),
        pytest.param("http://a.org/b", "Track 7", id="url-only"),
        pytest.param("Awww.yeah", "Awww.yeah", id="www-in-the-middle-of-a-word"),
        pytest.param("Blues in 3.5", "Blues in 3.5", id="number-with-a-dot"),
        pytest.param("03.mp3", "03", id="number-with-extension-stays"),
        pytest.param("Wharf Rat\r\n(reprise)", "Wharf Rat (reprise)", id="real-line-break"),
    ],
)
def test_clean_track(title, expected):
    assert text.clean_track(title, N) == expected


def test_clean_track__a_number_is_dropped_only_when_it_equals_the_position():
    assert text.clean_track("12 Foo", 12) == "Foo"
    assert text.clean_track("12 Foo", 13) == "12 Foo"


def test_clean_track__the_steps_run_in_order():
    # A URL goes before the extension: the extension is trailing only once the URL is gone.
    assert text.clean_track("Sugaree.mp3 http://archive.org/x", N) == "Sugaree"
    # The prefix goes before the number rule: a number can follow it.
    assert text.clean_track("gd1977-05-08t02 07 Foo", N) == "Foo"


def run_of(unit, head="", tail=""):
    """`head`, then `unit` repeated, then `tail`: always exactly 50,000 characters."""
    size = 50_000 - len(head) - len(tail)
    return head + (unit * (size // len(unit) + 1))[:size] + tail


# Shapes that make a careless pattern backtrack: long runs, many tokens, nesting, and runs that almost match.
ADVERSARIAL_TITLES = {
    "letters": run_of("a"),
    "digits": run_of("1"),
    "hyphens": run_of("-"),
    "spaces": run_of(" "),
    "open-round": run_of("("),
    "open-square": run_of("["),
    "close-round": run_of(")"),
    "letter-then-hyphens": run_of("-", head="x"),
    "digit-then-separators": run_of(" -", head="1"),
    "words": run_of("ab "),
    "numbered-words": run_of("12 "),
    "zero-words": run_of("0 "),
    "hyphen-words": run_of("a-"),
    "digit-hyphens": run_of("1-"),
    "dotted-digits": run_of("1."),
    "repeated-www": run_of("www."),
    "repeated-www-words": run_of("www.a "),
    "repeated-http": run_of("http://"),
    "repeated-mp3": run_of(".mp3"),
    "repeated-mp3-then-letter": run_of(".mp3", tail="x"),
    "mixed-extensions": run_of(".flac.WAV.ogg.Shn.mp3"),
    "repeated-brackets-and-url": run_of("(http://x)"),
    "empty-pairs-around-url": run_of("( )", head="www.a "),
    "empty-pairs-then-url": run_of("( )", tail=" www.a"),
    "nested-empty-pairs": run_of("(", tail="www.a" + ")" * 24_000),
    "prefix-name-and-digits": run_of("1", head="gd"),
    "prefix-name-and-hyphens": run_of("-", head="gd1977"),
    "prefix-then-separators": run_of(" -._)", head="gd1977-05-08t01"),
    "prefix-then-numbered-words": run_of("12 ", head="gd1977-05-08t01 "),
    "prefix-repeated": run_of("gd1977-05-08t01 "),
    "disc-and-track": run_of("d1t1 "),
    "breaks": run_of("a\r\n"),
}


def test_clean_track__time_bound():
    assert all(len(title) == 50_000 for title in ADVERSARIAL_TITLES.values())
    slow = {}
    for name, title in ADVERSARIAL_TITLES.items():
        started = time.perf_counter()
        result = text.clean_track(title, N)
        elapsed = time.perf_counter() - started
        assert isinstance(result, str), name
        if elapsed >= 1.0:
            slow[name] = round(elapsed, 2)
    assert slow == {}


# --- tape_row -----------------------------------------------------------------------------


def test_tape_row__the_names_are_the_kind_names():
    assert text.KIND_NAMES == showdata.KIND_NAMES
    assert showdata.KIND_NAMES == {
        "sbd": "SOUNDBOARD",
        "matrix": "MATRIX",
        "aud": "AUDIENCE",
        "fm": "FM",
        "webcast": "WEBCAST",
        "unknown": "RECORDING",
    }


@pytest.mark.parametrize(
    "identifier, expected",
    [
        pytest.param("gd77.sbd.hicks.4982.sbeok.shnf", ("SOUNDBOARD", "hicks.4982.sbeok.shnf"), id="sbd"),
        pytest.param("gd77.aud.smith.1234.flac16", ("AUDIENCE", "smith.1234.flac16"), id="aud"),
        pytest.param("gd77.mtx.jones.77", ("MATRIX", "jones.77"), id="mtx"),
        pytest.param("gd77.matrix.jones.77", ("MATRIX", "jones.77"), id="matrix"),
        pytest.param("gd77.fm.radio.5", ("FM", "radio.5"), id="fm"),
        pytest.param("GD77.SBD.Hicks.4982", ("SOUNDBOARD", "Hicks.4982"), id="upper-case-sbd"),
        pytest.param("gd77.Matrix.x", ("MATRIX", "x"), id="mixed-case-matrix"),
        pytest.param("gd77.hicks.4982.shnf", ("RECORDING", "hicks.4982.shnf"), id="no-source-token"),
        pytest.param("gd77.sbd.aud.x", ("MATRIX", "x"), id="sbd-and-aud-tokens-name-a-matrix"),
        pytest.param("gd77.sbd", ("SOUNDBOARD", "gd77.sbd"), id="nothing-left-gives-the-whole-identifier"),
        pytest.param("gd77", ("RECORDING", "gd77"), id="single-token"),
        pytest.param("sbd.hicks", ("SOUNDBOARD", "hicks"), id="source-in-the-first-token"),
        pytest.param("gd77.sbd.a\nb", ("SOUNDBOARD", "a b"), id="line-break"),
    ],
)
def test_tape_row(identifier, expected):
    assert text.tape_row(identifier) == expected


def test_tape_row__a_given_kind_wins_over_the_identifier():
    assert text.tape_row("gd77.sbd.x.1", showdata.AUD) == ("AUDIENCE", "x.1")
    assert text.tape_row("gd77.x.1", showdata.MATRIX) == ("MATRIX", "x.1")
    assert text.tape_row("gd77.x.1", showdata.WEBCAST) == ("WEBCAST", "x.1")


@pytest.mark.parametrize("kind", sorted(showdata.KIND_NAMES))
def test_tape_row__every_kind_has_a_name(kind):
    assert text.tape_row("gd77.x.1", kind)[0] == showdata.KIND_NAMES[kind]


# --- the references -----------------------------------------------------------------------

SCREEN_NAMES = (
    "S01-boot-wifi S01b-boot-wifi-slow S02-loading S03-collecting S03b-collecting-many S03c-collecting-many-start "
    "S04a-dial-first-run S04b-dial "
    "S04b2-dial-rolling S04c-dial-noshow S04d-dial-noyear S04e-dial-while-playing S04f-dial-today S04g-dial-all-bands S04h-dial-two-bands "
    "S05-travel S06a-playing S06b-playing-sonos S06c-playing-generic S06d-playing-noband S06e-seek "
    "S06f-offline S06g-hold S07a-paused S07b-stopped S07c-ended S08-tape-list S08b-tape-list-stars S08c-tape-list-stars-5sel S08d-tape-list-stars-0sel S09-travel-random "
    "S10a-menu S10b-menu-scrolled S10c-menu-end S11a-artist S11b-artist-scrolled S11c-switching "
    "S12-info S13a-confirm-shutdown S13b-confirm-restart S13c-shutting-down S13d-restarting S13e-confirm-wifi "
    "S15-dial-year-range S16a-speaker-searching S16b-speaker S16c-speaker-none S16d-speaker-set "
    "S17-sonos-missing S18-fetch-failed S19-no-wifi S20a-ambient S20b-ambient-title S20c-ambient-gizz "
    "S21a-setup-qr S21b-setup-text S21c-setup-qr-menu S21d-setup-phone S21e-setup-joining S21f-setup-joined "
    "S21g-setup-failed S21h-setup-refused S21i-setup-leaving S21j-setup-trying S21k-setup-cable "
    "S22a-this-day S22b-this-day-scrolled S23a-volume S23b-volume-zero S24a-band-pick "
    "S25a-playing-heart S25b-dial-heart S25c-dial-heart-tapes S25d-favorites S25e-favorites-status "
    "S25f-favorites-empty S25g-favorite-added S25h-favorite-remove"
).split()

# name: (frames, crop x, y, w, h); a crop of None is the whole 160x128 frame
STRIP_SHAPES = {
    "A1-record-spin": (36, (84, 0, 76, 66)),
    "A2-travel": (17, None),
    "A3-landing": (16, None),
    "A12-reel-roll": (3, (60, 17, 31, 36)),
    "A13-opening": (22, None),
    "A14-closing": (12, None),
}


def reference_screen(name):
    return Image.open(ui_samples.REFERENCES / "screens" / f"{name}.png").convert("RGB")


def reference_strip(name):
    return Image.open(ui_samples.REFERENCES / "anim" / f"{name}-strip.png").convert("RGB")


def fresh(render, *args, **kwargs):
    """Render with an empty art cache: the cache key leaves out the palette."""
    records.clear_art()
    return render(*args, **kwargs)


def test_references_complete__the_names_are_the_61_and_6():
    assert len(SCREEN_NAMES) == 78
    assert len(set(SCREEN_NAMES)) == 78
    assert len(STRIP_SHAPES) == 6


def test_references_complete__the_files_are_exactly_these():
    shot = ui_samples.REFERENCES
    assert sorted(p.name for p in (shot / "screens").iterdir()) == sorted(f"{n}.png" for n in SCREEN_NAMES)
    assert sorted(p.name for p in (shot / "anim").iterdir()) == sorted(f"{n}-strip.png" for n in STRIP_SHAPES)


def test_references_complete__the_samples_are_exactly_these():
    assert sorted(ui_samples.SCREENS) == sorted(SCREEN_NAMES)
    assert sorted(ui_samples.STRIPS) == sorted(STRIP_SHAPES)
    for name, (frames, crop) in STRIP_SHAPES.items():
        assert ui_samples.STRIPS[name][1] == crop, name


@pytest.mark.parametrize("name", SCREEN_NAMES)
def test_references_complete__a_screen_is_160_by_128(name):
    assert reference_screen(name).size == (160, 128)


@pytest.mark.parametrize("name", list(STRIP_SHAPES))
def test_references_complete__a_strip_has_its_frames_stacked(name):
    frames, crop = STRIP_SHAPES[name]
    w, h = (crop[2], crop[3]) if crop else (160, 128)
    assert reference_strip(name).size == (w, h * frames)


def screens_docstrings():
    tree = ast.parse((ROOT / "timemachine" / "ui" / "screens.py").read_text(encoding="utf-8"))
    return [ast.get_docstring(n) or "" for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]


def test_references_complete__every_name_stands_in_a_docstring_of_screens():
    docs = "\n".join(screens_docstrings())
    missing = [n for n in [*SCREEN_NAMES, *STRIP_SHAPES] if n not in docs]
    assert missing == []


# --- parity -------------------------------------------------------------------------------


@pytest.mark.parametrize("name", SCREEN_NAMES)
def test_screen_parity(name):
    need_raqm()
    found = ui_samples.compare(reference_screen(name), fresh(ui_samples.render_screen, name))
    assert found.ok, f"{name}: {found!r}"


@pytest.mark.parametrize("name", list(STRIP_SHAPES))
def test_strip_parity(name):
    need_raqm()
    frames = fresh(ui_samples.strip_frames, name)
    assert len(frames) == STRIP_SHAPES[name][0]
    found = ui_samples.compare_strip(reference_strip(name), frames)
    assert found.ok, f"{name}: {found!r}"


# --- parity_can_fail ----------------------------------------------------------------------

GREY = (100, 100, 100)


def flat(w=160, h=128, color=GREY):
    return Image.new("RGB", (w, h), color)


def with_pixels(base, count, color):
    out = base.copy()
    for i in range(count):
        out.putpixel((i, 0), color)
    return out


def test_parity_can_fail__the_limits_are_2_24_and_10():
    assert (ui_samples.MEAN_LIMIT, ui_samples.PIXEL_DELTA, ui_samples.PIXEL_LIMIT) == (2, 24, 10)


def test_parity_can_fail__identical_pictures_pass():
    found = ui_samples.compare(flat(), flat())
    assert (found.ok, found.mean, found.pixels) == (True, 0.0, 0)


def test_parity_can_fail__one_channel_off_by_3_fails_and_by_1_passes():
    assert not ui_samples.compare(flat(), flat(color=(103, 100, 100))).ok
    assert not ui_samples.compare(flat(), flat(color=(100, 100, 97))).ok
    assert ui_samples.compare(flat(), flat(color=(101, 100, 100))).ok


def test_parity_can_fail__nine_clearly_different_pixels_pass_and_ten_fail():
    assert ui_samples.compare(flat(), with_pixels(flat(), 9, (150, 100, 100))).ok
    assert not ui_samples.compare(flat(), with_pixels(flat(), 10, (150, 100, 100))).ok


def test_parity_can_fail__a_difference_of_24_does_not_count_and_25_does():
    assert ui_samples.compare(flat(), with_pixels(flat(), 50, (124, 100, 100))).ok
    assert not ui_samples.compare(flat(), with_pixels(flat(), 10, (125, 100, 100))).ok
    assert not ui_samples.compare(flat(), with_pixels(flat(), 10, (100, 75, 100))).ok  # the other direction


def test_parity_can_fail__a_wrong_size_fails():
    assert not ui_samples.compare(flat(), flat(159, 128)).ok
    assert not ui_samples.compare(flat(), flat(160, 127)).ok


def strip_of(frames):
    out = Image.new("RGB", (20, 10 * len(frames)))
    for i, f in enumerate(frames):
        out.paste(f, (0, 10 * i))
    return out


def test_parity_can_fail__one_bad_frame_in_a_good_strip_fails():
    good = flat(20, 10)
    reference = strip_of([good] * 6)
    assert ui_samples.compare_strip(reference, [good] * 6).ok
    # 10 clearly different pixels in frame 4: the strip's average is tiny, the frame is not.
    found = ui_samples.compare_strip(reference, [good] * 4 + [with_pixels(good, 10, (200, 100, 100))] + [good])
    assert not found.ok
    assert found.frame == 4
    # A frame off by 3 everywhere: its mean is over the limit, the strip's mean is 0.5.
    assert not ui_samples.compare_strip(reference, [good] * 5 + [flat(20, 10, (103, 103, 103))]).ok


def test_parity_can_fail__a_strip_with_the_wrong_frames_fails():
    good = flat(20, 10)
    reference = strip_of([good] * 3)
    assert not ui_samples.compare_strip(reference, [good] * 2).ok
    assert not ui_samples.compare_strip(reference, [flat(20, 11)] * 3).ok
    assert not ui_samples.compare_strip(reference, []).ok


def break_play_icon(monkeypatch):
    real = ImageDraw.ImageDraw.polygon
    monkeypatch.setattr(
        ImageDraw.ImageDraw, "polygon", lambda self, xy, fill=None, outline=None, width=1: real(self, xy, theme.MUTE, outline, width)
    )


def break_counter_right(monkeypatch):
    real = ImageDraw.ImageDraw.text

    def moved(self, xy, t, *args, **kw):
        return real(self, (xy[0] + 4, xy[1]) if t == "12/22" else xy, t, *args, **kw)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", moved)


def break_venue_size(monkeypatch):
    real = theme.TEXT
    monkeypatch.setattr(screens, "TEXT", lambda size, weight="SemiBold": real(11 if (size, weight) == (12, "Medium") else size, weight))


BREAKS_OF_PLAYING = {
    "play-icon-in-mute": break_play_icon,
    "counter-4px-right": break_counter_right,
    "venue-at-size-11": break_venue_size,
}


def render_last_landing_frame():
    """Frame 15 of A3-landing, the last: the Playing screen with its text fully shown."""
    records.clear_art()
    frame = screens.landing(ui_samples.GD, 15, 16 * ui_samples.step(), Image.new("RGB", (160, 128)))
    return ui_samples.viz.to_panel(frame)


@pytest.mark.parametrize("name", list(BREAKS_OF_PLAYING))
def test_parity_can_fail__a_broken_screen_fails(name, monkeypatch):
    need_raqm()
    reference = reference_screen("S06a-playing")
    assert ui_samples.compare(reference, fresh(ui_samples.render_screen, "S06a-playing")).ok
    BREAKS_OF_PLAYING[name](monkeypatch)
    found = ui_samples.compare(reference, fresh(ui_samples.render_screen, "S06a-playing"))
    assert not found.ok, repr(found)


@pytest.mark.parametrize("name", list(BREAKS_OF_PLAYING))
def test_parity_can_fail__a_broken_last_frame_of_a_strip_fails(name, monkeypatch):
    need_raqm()
    h = 128
    last = reference_strip("A3-landing").crop((0, 15 * h, 160, 16 * h))
    assert ui_samples.compare(last, render_last_landing_frame()).ok
    BREAKS_OF_PLAYING[name](monkeypatch)
    found = ui_samples.compare(last, render_last_landing_frame())
    assert not found.ok, repr(found)


# --- pure_functions -----------------------------------------------------------------------


@pytest.fixture(scope="module")
def first_renders():
    """The first render of each sample, shared by the purity checks."""
    cache = {}

    def get(name):
        if name not in cache:
            cache[name] = fresh(ui_samples.render_screen, name).tobytes()
        return cache[name]

    return get


@pytest.mark.parametrize("name", SCREEN_NAMES)
def test_pure_functions__a_second_call_gives_the_same_picture(name, first_renders):
    need_raqm()
    first = first_renders(name)
    assert fresh(ui_samples.render_screen, name).tobytes() == first


def test_pure_functions__hold_bar_leaves_its_input_alone():
    base = fresh(screens.playing, ui_samples.GD, 0.4)
    before = base.tobytes()
    out = screens.hold_bar(base, "HOLD: RANDOM SHOW", 0.6)
    assert base.tobytes() == before
    assert out is not base
    assert out.tobytes() != before


def test_pure_functions__playing_is_the_same_after_other_shows_were_drawn():
    first = fresh(screens.playing, ui_samples.GD, 0.4).tobytes()
    screens.playing(ui_samples.KG, 1.2, seek=(30, 761, 1082))
    screens.playing(ui_samples.PH, 2.6, state="ended")
    screens.dial(ui_samples.GD, ui_samples.MAY77, ui_samples.GD_YEARS, hot=1)
    assert screens.playing(ui_samples.GD, 0.4).tobytes() == first


def test_pure_functions__the_arguments_are_not_changed():
    days, years = set(ui_samples.MAY77), dict(ui_samples.GD_YEARS)
    rows, tapes, pairs = list(ui_samples.MAIN_ROWS), list(ui_samples.TAPES), list(ui_samples.INFO_PAIRS)
    seek = (30, 761, 1082)
    screens.dial(ui_samples.GD, days, years, hot=1, now_playing=ui_samples.KG, footer="years")
    screens.main_menu(rows, 2, ui_samples.GD_ACC)
    screens.tape_list(tapes, 2, ui_samples.GD_ACC)
    screens.info(pairs)
    screens.playing(ui_samples.KG, 1.2, seek=seek)
    screens.collecting(list(ui_samples.ALL), 2, 0.5, 100)
    assert (days, years, rows, tapes, pairs, seek) == (
        ui_samples.MAY77, ui_samples.GD_YEARS, ui_samples.MAIN_ROWS, ui_samples.TAPES, ui_samples.INFO_PAIRS, (30, 761, 1082)
    )
    assert ui_samples.GD.date == (5, 8, 1977)


# --- not_wired ----------------------------------------------------------------------------


WIRED = {"timemachine.ui.screens", "timemachine.ui.text", "ui.screens", "ui.text"}


def importers_of_screens(folder):
    """The files under `folder`, outside its `ui` package, that import `screens` or `text` of the ui package."""
    offenders = []
    for path in sorted(folder.rglob("*.py")):
        if path.relative_to(folder).parts[0] == "ui":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = set()
            if isinstance(node, ast.Import):
                names = {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                # A relative import keeps only its dots out of the name: `from .ui import screens` is `ui.screens`.
                base = node.module or ""
                names = {base} | {f"{base}.{a.name}" if base else a.name for a in node.names}
            if names & WIRED:
                offenders.append(f"{path.name}: {sorted(names)}")
    return offenders


def test_not_wired__nothing_outside_ui_imports_screens_or_text():
    assert importers_of_screens(ROOT / "timemachine") == []


@pytest.mark.parametrize(
    "line",
    [
        "import timemachine.ui.screens",
        "import timemachine.ui.text as t",
        "from timemachine.ui import screens",
        "from timemachine.ui import text",
        "from timemachine.ui.screens import dial",
        "from timemachine.ui.text import fit",
        "from .ui import screens",
        "from .ui.text import fit",
        "from ..ui.screens import dial",
        "import ui.text",
    ],
)
def test_not_wired__a_planted_import_is_found(tmp_path, line):
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "screens.py").write_text("import os\n")
    (tmp_path / "livemusic.py").write_text(f"x = 1\n{line}\n")
    found = importers_of_screens(tmp_path)
    assert len(found) == 1
    assert found[0].startswith("livemusic.py: ")


@pytest.mark.parametrize(
    "line",
    ["import os", "from timemachine.ui import theme", "from timemachine.ui.viz import to_panel", "from . import ui"],
)
def test_not_wired__other_imports_are_not_found(tmp_path, line):
    (tmp_path / "livemusic.py").write_text(f"{line}\n")
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "screens.py").write_text("from timemachine.ui import text\n")
    assert importers_of_screens(tmp_path) == []


def test_not_wired__a_file_in_a_subfolder_is_found(tmp_path):
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "x.py").write_text("from timemachine.ui import screens\n")
    assert importers_of_screens(tmp_path) == ["x.py: ['timemachine.ui', 'timemachine.ui.screens']"]


# --- tape_list_back -----------------------------------------------------------------------


@pytest.fixture
def drawn_texts(monkeypatch):
    """Every (text, fill) that `ImageDraw.text` is asked to draw."""
    calls = []
    real = ImageDraw.ImageDraw.text

    def spy(self, xy, t, *args, **kw):
        calls.append((t, kw.get("fill", args[0] if args else None)))
        return real(self, xy, t, *args, **kw)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    return calls


def test_tape_list_back__the_last_row_is_back_and_the_counter_includes_it(drawn_texts):
    screens.tape_list(ui_samples.TAPES, 9, ui_samples.GD_ACC)
    texts = [t for t, _ in drawn_texts]
    assert "BACK" in texts
    assert "Keep the current tape" in texts
    assert "10/10" in texts  # nine tapes and Back


def test_tape_list_back__the_row_is_added_after_the_tapes(drawn_texts):
    screens.tape_list(ui_samples.TAPES[:2], 2, ui_samples.GD_ACC)
    texts = [t for t, _ in drawn_texts]
    assert "3/3" in texts
    assert texts.index("BACK") > texts.index("SOUNDBOARD")


def test_tape_list_back__the_playing_tape_has_a_dot_and_accent_text_when_not_selected(drawn_texts):
    acc = ui_samples.GD_ACC
    shown = screens.tape_list(ui_samples.TAPES, 1, acc, playing_index=0)
    # Row 0 is at y 16 to 51; its dot is at x 145 to 151 and y 25 to 31, the selected row has an arrow instead.
    assert shown.getpixel((148, 28)) == acc
    assert ("SOUNDBOARD", acc) in drawn_texts
    plain = screens.tape_list(ui_samples.TAPES, 1, acc)
    assert plain.getpixel((148, 28)) == theme.BLACK
    assert ("SOUNDBOARD", theme.INK) in drawn_texts


# --- seek_chip ----------------------------------------------------------------------------


def test_seek_chip__forward_is_plus_30s_and_backward_is_minus_15s_with_an_en_dash(drawn_texts):
    screens.playing(ui_samples.KG, 1.2, seek=(30, 761, 1082))
    forward = [t for t, _ in drawn_texts]
    drawn_texts.clear()
    screens.playing(ui_samples.KG, 1.2, seek=(-15, 761, 1082))
    backward = [t for t, _ in drawn_texts]
    assert "+30s" in forward
    assert "–15s" in backward
    assert "−15s" not in backward  # not the minus sign
    assert "-15s" not in backward


def test_seek_chip__the_label_font_has_ink_for_the_dash():
    need_raqm()
    assert theme.LABEL().getmask("–").getbbox() is not None


# --- stopped_has_no_progress --------------------------------------------------------------


def accent_or_track_pixels(picture, acc):
    return sum(1 for y in range(125, 128) for x in range(160) if picture.getpixel((x, y)) in (acc, theme.OFF))


@pytest.mark.parametrize("state", ["stop", "ended"])
def test_stopped_has_no_progress(state):
    acc = theme.band(ui_samples.GD.collection)[1]
    shot = screens.playing(ui_samples.GD, 0.4, state=state)
    assert accent_or_track_pixels(shot, acc) == 0
    # The counter and the chips stay: ink in the counter's box, accent in the SBD chip's.
    box = [shot.getpixel((x, y)) for y in range(108, 124) for x in range(17, 70)]
    assert theme.INK in box
    assert acc in box


@pytest.mark.parametrize("state", ["play", "pause"])
def test_stopped_has_no_progress__playing_and_paused_have_a_bar(state):
    acc = theme.band(ui_samples.GD.collection)[1]
    shot = screens.playing(ui_samples.GD, 0.4, state=state)
    assert accent_or_track_pixels(shot, acc) > 0


def test_stopped_has_no_progress__the_record_is_dimmed():
    play = screens.playing(ui_samples.GD, 0.4, ui=0)
    stop = screens.playing(ui_samples.GD, 0.4, state="stop", ui=0)
    brighter = max(max(play.getpixel((136, y))) for y in range(0, 60))
    dimmer = max(max(stop.getpixel((136, y))) for y in range(0, 60))
    assert dimmer < brighter


# --- year_footer_range --------------------------------------------------------------------


def footer_row(shot):
    """Colour of each x on the bottom row (y 124) of the years footer."""
    return [shot.getpixel((x, 124)) for x in range(160)]


def test_year_footer_range__a_known_band_takes_its_table_range():
    # The Grateful Dead's table range is 1965 to 1995: 31 years over 150 px. 1990 is the 26th: x 125 to 128.
    s = replace(ui_samples.GD, date=(5, 8, 1990))
    row = footer_row(screens.dial(s, ui_samples.MAY77, {1990: 4}))
    assert [row[x] for x in (125, 126, 127, 128)] == [theme.AMBER] * 4
    assert row[124] == theme.BLACK and row[129] == theme.BLACK  # the gaps between bars
    assert row[130] == theme.OFF  # 1991, no shows
    # 1965 is the first year: x 5 to 7, no shows, the off colour. A count in 1999 widens the range to 1965-1999
    # (35 years): 1999 is the last bar, x 153, in the band's accent at 45%, and the column after it is black.
    row = footer_row(screens.dial(s, ui_samples.MAY77, {1990: 4, 1999: 9}))
    assert [row[x] for x in (5, 6, 7)] == [theme.OFF] * 3
    assert row[153] == (114, 28, 37) and row[154] == theme.BLACK


def test_year_footer_range__an_unknown_band_takes_the_range_of_its_counts():
    s = replace(ui_samples.GD, collection="SomeNewBand", date=(5, 8, 2002))
    acc = theme.band("SomeNewBand")[1]
    row = footer_row(screens.dial(s, set(), {2000: 3, 2002: 6, 2004: 6}))
    # 2000 to 2004 is five years over 150 px, 30 each: 2000 at x 5 to 33, 2002 at 65 to 93, 2004 at 125 to 153.
    dim = tuple(int(c * 0.45) for c in acc)
    assert row[5] == dim and row[33] == dim
    assert row[40] == theme.OFF  # 2001 has no shows
    assert row[65] == theme.AMBER and row[93] == theme.AMBER
    assert row[125] == dim and row[153] == dim
    assert row[154] == theme.BLACK


def test_year_footer_range__an_unknown_band_without_counts_shows_the_one_year_of_the_date():
    s = replace(ui_samples.GD, collection="SomeNewBand", date=(5, 8, 2002))
    shot = screens.dial(s, set(), {})
    row = footer_row(shot)
    assert row[5] == theme.AMBER and row[153] == theme.AMBER
    assert row[4] == theme.BLACK and row[154] == theme.BLACK


# --- travel_years -------------------------------------------------------------------------


def test_travel_years__2026_to_1977_gives_the_twenty_years_of_the_design():
    assert screens.travel_years(2026, 1977) == [
        2019, 2013, 2007, 2002, 1998, 1994, 1990, 1988, 1985, 1983,
        1981, 1980, 1979, 1978, 1978, 1977, 1977, 1977, 1977, 1977,
    ]


def test_travel_years__the_same_year_twice_stays():
    assert screens.travel_years(1977, 1977) == [1977] * 20


def test_travel_years__counting_up_ends_on_the_target_and_never_goes_back():
    years = screens.travel_years(1965, 1995)
    assert years[-1] == 1995
    assert years == sorted(years)
    assert years[0] > 1965


def test_travel_years__the_number_of_frames_is_a_parameter():
    years = screens.travel_years(2000, 1990, frames=5)
    assert len(years) == 5
    assert years[-1] == 1990


# --- scene_is_given -----------------------------------------------------------------------


class Counting:
    """A scene whose `frame` is counted: asks what time each frame was made for."""

    def __init__(self, scene):
        self.scene, self.times = scene, []

    def __getattr__(self, name):
        return getattr(self.scene, name)

    def frame(self, t):
        self.times.append(t)
        return self.scene.frame(t)


def test_scene_is_given__scene_for_makes_a_new_scene_on_every_call():
    one = screens.scene_for(ui_samples.GD)
    two = screens.scene_for(ui_samples.GD)
    assert one is not two


def test_scene_is_given__scene_for_asks_the_engine_each_time(monkeypatch):
    made = []
    real = ui_samples.viz.make_scene
    monkeypatch.setattr(ui_samples.viz, "make_scene", lambda *a: made.append(a[0]) or real(*a))
    screens.scene_for(ui_samples.GD, name="tunnel")
    screens.scene_for(ui_samples.GD, name="tunnel")
    assert made == ["tunnel", "tunnel"]


def test_scene_is_given__travel_opening_and_ambient_use_the_scene_they_are_given():
    for call, expected in (
        (lambda sc: screens.travel(ui_samples.GD, 0.9, 1991, sc=sc), [0.9]),
        (lambda sc: screens.opening(ui_samples.GD, 14, 0.0, 0.5, sc=sc), [0.5]),
        (lambda sc: screens.ambient(ui_samples.GD, 4.0, sc=sc), [4.0]),
    ):
        given = Counting(screens.scene_for(ui_samples.GD, name="tunnel"))
        call(given)
        assert given.times == expected


def test_scene_is_given__without_one_travel_makes_a_tunnel(monkeypatch):
    made = []
    real = ui_samples.viz.make_scene
    monkeypatch.setattr(ui_samples.viz, "make_scene", lambda *a: made.append(a[0]) or real(*a))
    screens.travel(ui_samples.GD, 0.9, 1991)
    assert made == ["tunnel"]


# --- text on screens: shared helpers ------------------------------------------------------

Shot = namedtuple("Shot", "text xy anchor font fill size box")
GD, KG, WSP = ui_samples.GD, ui_samples.KG, ui_samples.WSP
ACC = ui_samples.GD_ACC
ROW = ui_samples.Row
FULL = (160, 128)
# 200 characters with no line break, and one word of 200 characters.
LONG = ("Wolfmother Wonders Wandering " * 8)[:200]
LONG_WORD = "W" * 200
VENUE_200 = ("Barton Hall Cornell University " * 7)[:200]


@pytest.fixture
def shoot(monkeypatch):
    """`shoot(call)` returns what `call` returned and a Shot for every ImageDraw.text call, on a clean art cache."""
    real = ImageDraw.ImageDraw.text
    measure = ImageDraw.ImageDraw.textbbox
    seen = []

    def spy(self, xy, t, *args, **kw):
        box = measure(self, xy, t, font=kw.get("font"), anchor=kw.get("anchor")) if t.strip() else None
        seen.append(Shot(t, xy, kw.get("anchor"), kw.get("font"), kw.get("fill"), self.im.size, box))
        return real(self, xy, t, *args, **kw)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)

    def run(call):
        seen.clear()
        records.clear_art()
        return call(), list(seen)

    return run


def texts_of(shots):
    return [s.text for s in shots]


def blank():
    return Image.new("RGB", FULL)


def dial_of(show, **kw):
    return screens.dial(show, ui_samples.MAY77, ui_samples.GD_YEARS, **kw)


# Each takes one text for every text field of one screen function and returns the picture.
SCREEN_TAKERS = {
    "hold_bar": lambda t: screens.hold_bar(blank(), t, 0.5),
    "playing": lambda t: screens.playing(replace(KG, venue=t, room=t, track=t), 0.3),
    "playing_offline": lambda t: screens.playing(replace(KG, venue=t, track=t, offline=True, sbd=True), 0.3),
    "dial": lambda t: dial_of(replace(GD, venue=t, year_text=t), top_left=t),
    "dial_tapes": lambda t: dial_of(replace(GD, venue=t)),
    "travel": lambda t: screens.travel(GD, 0.5, 1991, chip_text=t),
    "boot": lambda t: screens.boot(0.5, title=(t, t), status=t, sub=t),
    "main_menu": lambda t: screens.main_menu([ROW(t, t), ROW("B", "C")], 0, ACC, title=t, current=t),
    "list_menu": lambda t: screens.list_menu(t, [ROW(t), ROW(t, kind="searching"), ROW("B")], 0, ACC, current=t, rot=1),
    "confirm": lambda t: screens.confirm(t, t, t, t, 1, ACC),
    "info": lambda t: screens.info([(t, t), ("A", "B")]),
    "notice": lambda t: screens.notice(t, t, t),
    "tape_list": lambda t: screens.tape_list([f"gd1977-05-08.sbd.{t}.123.flac16"], 0, ACC),
}
# A band id is also a seed for the band's colors, so a break in it changes the picture; only the texts compare.
ID_TAKERS = {
    "switching": lambda t: screens.switching(t, 0.5),
    "collecting": lambda t: screens.collecting([t, "Phish"], 0, 0.5, 12),
    "playing": lambda t: screens.playing(replace(GD, collection=t), 0.3),
    "dial": lambda t: dial_of(replace(GD, collection=t)),
    "travel": lambda t: screens.travel(replace(GD, collection=t), 0.5, 1991),
    "list_menu": lambda t: screens.list_menu("Artist", [ROW("A", collection=t)], 0, ACC),
}
BREAK_CHARS = "\n\r\x01\x1c\x85  "


# --- one_line_text on screens -------------------------------------------------------------


@pytest.mark.parametrize("name", list(SCREEN_TAKERS))
@pytest.mark.parametrize("separator", list(BREAKS.values()), ids=list(BREAKS))
def test_one_line_text__a_screen_given_a_break_equals_the_screen_given_a_space(name, separator, shoot):
    need_raqm()
    broken, broken_shots = shoot(lambda: SCREEN_TAKERS[name](sample(separator)))
    plain, plain_shots = shoot(lambda: SCREEN_TAKERS[name](sample(" ")))
    assert texts_of(broken_shots) == texts_of(plain_shots)
    assert broken.tobytes() == plain.tobytes()
    assert not any(c in t for t in texts_of(broken_shots) for c in BREAK_CHARS)


@pytest.mark.parametrize("name", list(ID_TAKERS))
@pytest.mark.parametrize("separator", list(BREAKS.values()), ids=list(BREAKS))
def test_one_line_text__a_band_id_with_a_break_draws_the_same_texts_as_with_a_space(name, separator, shoot):
    need_raqm()
    _, broken = shoot(lambda: ID_TAKERS[name](f"Alpha{separator}Beta"))
    _, plain = shoot(lambda: ID_TAKERS[name]("Alpha Beta"))
    assert texts_of(broken) == texts_of(plain)
    assert not any(c in t for t in texts_of(broken) for c in BREAK_CHARS)


@pytest.mark.parametrize("separator", list(BREAKS.values()), ids=list(BREAKS))
def test_one_line_text__a_band_name_with_a_break_is_drawn_as_with_a_space(separator, shoot, monkeypatch):
    need_raqm()
    real = screens.band
    named = {}
    monkeypatch.setattr(screens, "band", lambda c: (named["name"], *real("Phish")[1:]))
    named["name"] = f"Alpha{separator}Beta"
    broken, broken_shots = shoot(lambda: screens.switching("Phish", 0.5))
    broken_play, broken_play_shots = shoot(lambda: screens.playing(GD, 0.3))
    named["name"] = "Alpha Beta"
    plain, plain_shots = shoot(lambda: screens.switching("Phish", 0.5))
    plain_play, plain_play_shots = shoot(lambda: screens.playing(GD, 0.3))
    assert texts_of(broken_shots) == texts_of(plain_shots)
    assert broken.tobytes() == plain.tobytes()
    assert texts_of(broken_play_shots) == texts_of(plain_play_shots)
    assert broken_play.tobytes() == plain_play.tobytes()


@pytest.mark.parametrize("name", ["hold_bar", "main_menu", "list_menu", "confirm", "info", "notice", "boot"])
def test_one_line_text__two_ordinary_spaces_in_a_screen_text_stay_two(name, shoot):
    need_raqm()
    _, shots = shoot(lambda: SCREEN_TAKERS[name]("Alpha  Beta"))
    assert any("ALPHA  BETA" in t.upper() for t in texts_of(shots))


def test_one_line_text__a_text_that_is_only_breaks_draws_no_text(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.notice("T", "\n\r", "\x01"))
    assert [t for t in texts_of(shots) if t.strip()] == ["T"]


# --- overflow_venue and overflow_room -----------------------------------------------------


def test_overflow_venue__playing_shows_one_line_cut_with_an_ellipsis(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(replace(GD, venue=VENUE_200)))
    assert [t for t in texts_of(shots) if t.startswith("Barton")] == ["Barton Hall Cornell Univ…"]


def test_overflow_venue__the_dial_shows_two_lines_and_the_second_is_cut(shoot):
    need_raqm()
    _, shots = shoot(lambda: dial_of(replace(GD, venue=VENUE_200)))
    venue_lines = [s.text for s in shots if s.xy[0] == 5 and 50 < s.xy[1] < 100]
    assert venue_lines == ["Barton Hall Cornell", "University Barton Hall…"]


@pytest.mark.parametrize("empty", ["", None, "   ", "\n"])
def test_overflow_venue__an_empty_venue_is_venue_unknown_on_both_screens(empty, shoot):
    need_raqm()
    _, playing = shoot(lambda: screens.playing(replace(GD, venue=empty)))
    _, dial = shoot(lambda: dial_of(replace(GD, venue=empty)))
    assert texts_of(playing).count("Venue unknown") == 1
    assert texts_of(dial).count("Venue unknown") == 1


def room_shot(shots):
    return [s for s in shots if s.anchor == "ra" and s.xy[1] > 100]


def test_overflow_room__a_room_that_does_not_fit_is_cut_at_size_10(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(replace(KG, room="Living Room And Kitchen Upstai")))
    (room,) = room_shot(shots)
    assert (room.text, room.font.size) == ("Living Roo…", 10)


def test_overflow_room__main_kitchen_is_whole_at_size_10(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(replace(KG, room="Main Kitchen")))
    (room,) = room_shot(shots)
    assert (room.text, room.font.size) == ("Main Kitchen", 10)


def test_overflow_room__a_short_room_keeps_size_11(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(replace(KG, room="Den")))
    (room,) = room_shot(shots)
    assert (room.text, room.font.size) == ("Den", 11)


# --- text_stays_in_picture ----------------------------------------------------------------


def top_row(shots):
    return [s for s in shots if s.box and s.size == FULL and s.box[1] < 15]


def assert_stays(shots, sliding=False):
    """`sliding`: a rolling reel draws its digits across the edge of its tile, which clips them, so only they may leave it."""
    for s in shots:
        if s.box:
            assert 0 <= s.box[0] and s.box[2] <= s.size[0], (s.text, s.box, s.size)
            if not (sliding and s.size != FULL):
                assert 0 <= s.box[1] and s.box[3] <= s.size[1], (s.text, s.box, s.size)
    row = top_row(shots)
    for i, a in enumerate(row):
        for b in row[i + 1:]:
            assert a.box[2] <= b.box[0] or b.box[2] <= a.box[0], (a.text, a.box, b.text, b.box)


@pytest.mark.parametrize("long", [LONG, LONG_WORD], ids=["200-characters", "one-200-character-word"])
@pytest.mark.parametrize("name", list(SCREEN_TAKERS))
def test_text_stays_in_picture__a_200_character_text_in_every_field(name, long, shoot):
    need_raqm()
    picture, shots = shoot(lambda: SCREEN_TAKERS[name](long))
    assert picture.size == FULL
    assert shots
    assert_stays(shots)


@pytest.mark.parametrize("name", list(ID_TAKERS))
def test_text_stays_in_picture__a_200_character_band_id(name, shoot):
    need_raqm()
    picture, shots = shoot(lambda: ID_TAKERS[name](LONG))
    assert picture.size == FULL
    assert_stays(shots)


EXTREME = {
    "playing_offline_wide": lambda: screens.playing(
        replace(KG, n=9999, N=9999, offline=True, sbd=True, flac=True, room=LONG, venue=LONG, track=LONG), 0.3),
    "playing_seek": lambda: screens.playing(replace(KG, n=9999, N=9999, sbd=True, flac=True), seek=(30, 761, 1082)),
    "dial_tapes_wide": lambda: dial_of(replace(WSP, tapes=10**9, venue=LONG), hint=True),
    "dial_rolling": lambda: dial_of(GD, hot=2, settled=False, roll=(LONG, 0.5, 1)),
    "dial_rolling_day": lambda: dial_of(GD, hot=1, settled=False, roll=("99", 0.5, -1)),
    "travel_year": lambda: screens.travel(GD, 0.5, 10**15, chip_text=LONG),
    "collecting_wide": lambda: screens.collecting([LONG, LONG], 1, 0.5, 10**15),
    "collecting_digits": lambda: screens.collecting(ui_samples.ALL, 1, 0.5, 123_456_789_012),
    "main_menu_title_and_counter": lambda: screens.main_menu([ROW(LONG, LONG)] * 120, 99, ACC, title=LONG),
    "list_menu_current": lambda: screens.list_menu("Speaker", [ROW(LONG)] * 12, 5, ACC, current=LONG),
    "confirm_wide_buttons": lambda: screens.confirm(LONG, LONG, LONG, LONG, 0, ACC),
    "info_five": lambda: screens.info([(LONG, LONG)] * 5),
    "boot_long_words": lambda: screens.boot(0.5, title=(LONG_WORD, LONG_WORD), status=LONG_WORD, sub=LONG_WORD),
}


@pytest.mark.parametrize("name", list(EXTREME))
def test_text_stays_in_picture__extreme_inputs(name, shoot):
    need_raqm()
    picture, shots = shoot(EXTREME[name])
    assert picture.size == FULL
    assert_stays(shots, sliding=name.startswith("dial_rolling"))


def test_text_stays_in_picture__the_confirm_title_ends_left_of_the_black_box(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.confirm(LONG, "Q?", "note", "Yes", 0, ACC))
    (title,) = [s for s in top_row(shots) if s.text != "1/1"]
    assert title.text.endswith("…")
    assert title.box[2] <= 120


def test_text_stays_in_picture__a_menu_title_leaves_room_for_the_counter(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.main_menu(ui_samples.MAIN_ROWS, 3, ACC, title=LONG))
    title = [s for s in top_row(shots) if s.text != "4/14"][0]
    counter = [s for s in top_row(shots) if s.text == "4/14"][0]
    assert title.text.endswith("…")
    assert title.box[2] + 6 <= counter.box[0] + 1


def test_text_stays_in_picture__widespread_panic_beside_9_tapes_is_cut(shoot):
    need_raqm()
    _, shots = shoot(lambda: dial_of(replace(WSP, tapes=9)))
    assert "WIDESPREAD P…" in texts_of(shots)
    assert "9 TAPES" in texts_of(shots)


def test_text_stays_in_picture__widespread_panic_alone_is_whole(shoot):
    need_raqm()
    _, shots = shoot(lambda: dial_of(replace(WSP, tapes=1)))
    assert "WIDESPREAD PANIC" in texts_of(shots)


@pytest.mark.parametrize(
    "count, size",
    [(1_234_567, 54), (12_345_678, 46), (123_456_789, 38), (12_345_678_901, 30), (5, 54), (0, 54)],
)
def test_text_stays_in_picture__the_count_takes_the_first_size_that_fits(count, size, shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.collecting(ui_samples.ALL, 1, 0.5, count))
    (big,) = [s for s in shots if s.xy == (4, 66)]
    assert (big.text, big.font.size) == (f"{count:,}", size)
    assert big.box[2] <= 154


def chips_of(shots):
    return [s.text for s in shots if s.xy[1] == 110 and s.text in ("SBD", "MTX", "FLAC", "OFFLINE")]


# --- tape rows with stars -----------------------------------------------------------------

MUTE = theme.MUTE


def star_pixels(rows, row=0):
    """How many pixels of the star area of one unselected tape row are drawn in the value colour."""
    picture = screens.tape_list(["gd77.x.1"] * len(rows), len(rows), ACC, rows=rows)
    y = 16 + 37 * row
    area = picture.crop((8, y + 24, 8 + 50, y + 34))
    return int((np.asarray(area) == MUTE).all(axis=2).sum())


def test_tape_list__stars_grow_with_the_value():
    counts = [star_pixels([(showdata.SBD, v, 3)]) for v in (0.0, 0.5, 2.0, 3.5, 5.0)]
    assert counts == sorted(counts) and len(set(counts)) == 5


def test_tape_list__a_value_under_half_is_five_empty_stars_and_a_half_is_a_half_star():
    assert star_pixels([(showdata.SBD, 0.4, 1)]) == star_pixels([(showdata.SBD, 0.0, 1)]) > 0
    assert star_pixels([(showdata.SBD, 0.5, 1)]) > star_pixels([(showdata.SBD, 0.0, 1)])
    assert star_pixels([(showdata.SBD, 4.9, 1)]) == star_pixels([(showdata.SBD, 4.5, 1)])
    assert star_pixels([(showdata.SBD, 9.0, 1)]) == star_pixels([(showdata.SBD, 5.0, 1)])


@pytest.mark.parametrize("value", ["x", float("nan"), float("inf"), -3, None])
def test_tape_list__a_bad_star_value_draws_without_raising(value):
    screens.main_menu([ROW("A", "b", stars=value, reviews="many")], 0, ACC)


def test_tape_list__no_stars_draws_no_star_area_and_no_count(shoot):
    need_raqm()
    picture, shots = shoot(lambda: screens.tape_list(["gd77.sbd.x.1"], 1, ACC, rows=[(None, None, 0)]))
    assert "x.1" in texts_of(shots)
    assert not any(t.startswith("(") for t in texts_of(shots))
    assert picture.getpixel((60, 16 + 28)) != MUTE


def test_tape_list__the_count_and_the_rest_follow_the_stars(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.tape_list(["gd77.sbd.hicks.4982"], 1, ACC, rows=[(showdata.SBD, 3.5, 12)]))
    (value,) = [s for s in shots if s.text.startswith("(")]
    assert value.text == "(12) hicks.4982"
    assert value.xy[0] >= 8 + 5 * screens.STAR_PITCH and value.box[2] <= 160 - 12


def test_tape_list__a_long_rest_is_cut_before_the_chevron(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.tape_list([f"gd77.sbd.{LONG_WORD}"], 0, ACC, rows=[(showdata.SBD, 5.0, 123456)]))
    (value,) = [s for s in shots if s.text.startswith("(")]
    assert value.box[2] <= 160 - 12


def test_tape_list__rows_of_another_length_than_the_identifiers_are_ignored():
    plain = screens.tape_list(["gd77.sbd.x", "gd77.aud.y"], 0, ACC)
    assert screens.tape_list(["gd77.sbd.x", "gd77.aud.y"], 0, ACC, rows=[(showdata.SBD, 5.0, 1)]).tobytes() == plain.tobytes()


def test_tape_list__the_kind_given_names_the_row(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.tape_list(["gd77.sbd.x.1"], 0, ACC, rows=[(showdata.WEBCAST, None, 0)]))
    assert "WEBCAST" in texts_of(shots)


# --- chips --------------------------------------------------------------------------------

BARE = replace(GD, sbd=False, mtx=False, flac=False)  # the sample show has the SBD chip on


@pytest.mark.parametrize(
    "show, expected",
    [
        pytest.param(BARE, [], id="none"),
        pytest.param(replace(BARE, sbd=True), ["SBD"], id="sbd"),
        pytest.param(replace(BARE, mtx=True), ["MTX"], id="mtx"),
        pytest.param(replace(BARE, flac=True), ["FLAC"], id="flac"),
        pytest.param(replace(BARE, mtx=True, flac=True), ["MTX", "FLAC"], id="mtx-then-flac"),
        pytest.param(replace(BARE, sbd=True, flac=True), ["SBD", "FLAC"], id="sbd-then-flac"),
    ],
)
def test_tags__the_kind_comes_before_the_format(show, expected):
    assert screens._tags(show) == expected


def test_tags__the_view_has_the_new_field_last_and_off():
    assert screens.ShowView.__dataclass_fields__["mtx"].default is False
    fields = list(screens.ShowView.__dataclass_fields__)
    assert fields[-3:] == ["mtx", "bands", "fav"]
    assert screens.ShowView.__dataclass_fields__["bands"].default == 1


def test_text_key__differs_on_mtx_and_between_kinds():
    from timemachine.ui import prebuild

    assert prebuild.text_key(replace(BARE, mtx=True)) != prebuild.text_key(BARE)
    assert prebuild.text_key(replace(GD, mtx=True)) == prebuild.text_key(replace(GD, mtx=True))
    assert prebuild.text_key(replace(BARE, sbd=True)) != prebuild.text_key(replace(BARE, mtx=True))


def test_chips__mtx_is_drawn_and_leaves_the_offline_chip_room(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(replace(BARE, mtx=True, flac=True), 0.3))
    assert chips_of(shots) == ["MTX", "FLAC"]
    _, shots = shoot(lambda: screens.playing(replace(BARE, mtx=True, flac=True, offline=True, n=9999, N=9999), 0.3))
    assert chips_of(shots) == ["OFFLINE"]


@pytest.mark.parametrize(
    "show, expected",
    [
        pytest.param(replace(GD, sbd=True, flac=True, offline=True), ["SBD", "OFFLINE"], id="12-22-drops-flac"),
        pytest.param(replace(GD, sbd=True, flac=True, offline=True, n=9999, N=9999), ["OFFLINE"], id="9999-drops-both"),
        pytest.param(replace(GD, sbd=False, flac=True, offline=True), ["FLAC", "OFFLINE"], id="flac-alone-stays"),
        pytest.param(replace(GD, sbd=True, flac=False, offline=True), ["SBD", "OFFLINE"], id="sbd-alone-stays"),
        pytest.param(replace(GD, sbd=True, flac=True, offline=False), ["SBD", "FLAC"], id="online-keeps-both"),
        pytest.param(replace(GD, sbd=False, flac=False, offline=True), ["OFFLINE"], id="no-tags"),
    ],
)
def test_text_stays_in_picture__offline_leaves_out_flac_then_sbd_when_it_would_not_fit(show, expected, shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(show))
    assert chips_of(shots) == expected
    offline = [s for s in shots if s.text == "OFFLINE"]
    if offline:
        assert offline[0].box[2] + 2 <= 155  # the chip's rectangle ends 2 px right of the text


@pytest.mark.parametrize("offline", [True, False], ids=["offline", "online"])
@pytest.mark.parametrize("big", [10**12, 99999999], ids=["10-to-the-12", "99999999"])
def test_text_stays_in_picture__a_huge_track_count_is_cut_and_the_offline_chip_stays_whole(big, offline, shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(replace(GD, n=big, N=big, sbd=True, flac=True, offline=offline)))
    (count,) = [s for s in shots if s.xy == (17, 110)]
    assert count.box[2] <= 155
    assert count.text.endswith("…") == (big == 10**12 or offline)
    assert chips_of(shots) == (["OFFLINE"] if offline else [])
    for s in shots:
        assert s.box[2] + (2 if s.text == "OFFLINE" else 0) <= 155, (s.text, s.box)


def test_text_stays_in_picture__a_huge_seek_length_is_cut_at_x_155(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(GD, seek=(30, 10**11, 10**12)))
    (times,) = [s for s in shots if s.xy[1] == 110 and s.text not in ("+30s",)]
    assert times.text.endswith("…") and times.box[2] <= 155


def test_text_stays_in_picture__a_seek_that_fits_is_not_cut(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(KG, 1.2, seek=(30, 761, 1082)))
    assert "12:41 / 18:02" in texts_of(shots)


@pytest.mark.parametrize("delta", [None, "x", float("nan"), float("inf")], ids=["none", "text", "nan", "inf"])
def test_edge_inputs__a_seek_delta_that_is_not_a_number_reads_plus_0s(delta, shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.playing(GD, seek=(delta, 5, 60)))
    assert "+0s" in texts_of(shots)


# --- edge_inputs --------------------------------------------------------------------------


def same(a, b):
    return a.tobytes() == b.tobytes()


def nonblank(shots):
    return [s.text for s in shots if s.text.strip()]


def test_edge_inputs__frac_none_or_out_of_range_is_limited_to_0_to_1_on_playing():
    need_raqm()
    zero = fresh(screens.playing, replace(GD, frac=0.0), 0.3)
    one = fresh(screens.playing, replace(GD, frac=1.0), 0.3)
    assert not same(zero, one)
    for odd in (None, -1, -0.5, float("nan")):
        assert same(fresh(screens.playing, replace(GD, frac=odd), 0.3), zero), odd
    for odd in (1.5, 5, float("inf")):
        assert same(fresh(screens.playing, replace(GD, frac=odd), 0.3), one), odd


def test_edge_inputs__frac_none_or_out_of_range_is_limited_to_0_to_1_in_hold_bar():
    base = blank()
    zero, one = screens.hold_bar(base, "HOLD", 0.0), screens.hold_bar(base, "HOLD", 1.0)
    assert not same(zero, one)
    assert same(screens.hold_bar(base, "HOLD", None), zero)
    assert same(screens.hold_bar(base, "HOLD", -3), zero)
    assert same(screens.hold_bar(base, "HOLD", 7), one)


def test_edge_inputs__frac_none_or_out_of_range_is_limited_to_0_to_1_on_ambient():
    zero, one = screens.ambient(replace(GD, frac=0.0), 1.0), screens.ambient(replace(GD, frac=1.0), 1.0)
    assert not same(zero, one)
    assert same(screens.ambient(replace(GD, frac=None), 1.0), zero)
    assert same(screens.ambient(replace(GD, frac=9), 1.0), one)
    assert same(screens.ambient(replace(GD, frac=-9), 1.0), zero)


def seek_texts(seek, shoot):
    _, shots = shoot(lambda: screens.playing(KG, 0.3, seek=seek))
    return [s.text for s in shots if " / " in s.text or s.text[:1] in "+–"]


def test_edge_inputs__a_seek_with_length_0_shows_0_of_0_and_an_empty_bar(shoot):
    need_raqm()
    assert seek_texts((30, 10, 0), shoot) == ["+30s", "0:00 / 0:00"]
    zero = fresh(screens.playing, KG, 0.3, seek=(30, 0, 0))
    assert same(fresh(screens.playing, KG, 0.3, seek=(30, 10, 0)), zero)
    assert same(fresh(screens.playing, KG, 0.3, seek=(30, 0, -5)), zero)


def test_edge_inputs__a_seek_position_outside_the_track_is_limited_to_it(shoot):
    need_raqm()
    assert seek_texts((-15, 5000, 1082), shoot) == ["–15s", "18:02 / 18:02"]
    assert same(fresh(screens.playing, KG, 0.3, seek=(-15, 5000, 1082)), fresh(screens.playing, KG, 0.3, seek=(-15, 1082, 1082)))
    assert seek_texts((30, -40, 1082), shoot) == ["+30s", "0:00 / 18:02"]
    assert same(fresh(screens.playing, KG, 0.3, seek=(30, -40, 1082)), fresh(screens.playing, KG, 0.3, seek=(30, 0, 1082)))


def test_edge_inputs__float_seconds_are_rounded_down(shoot):
    need_raqm()
    assert seek_texts((30.9, 761.9, 1082.7), shoot) == ["+30s", "12:41 / 18:02"]
    assert seek_texts((-15.9, 761.9, 1082.7), shoot) == ["–15s", "12:41 / 18:02"]
    assert same(fresh(screens.playing, KG, 0.3, seek=(30.9, 761.9, 1082.7)), fresh(screens.playing, KG, 0.3, seek=(30, 761, 1082)))


def test_edge_inputs__tapes_none_is_one(shoot):
    need_raqm()
    assert same(fresh(dial_of, replace(GD, tapes=None)), fresh(dial_of, replace(GD, tapes=1)))
    assert same(fresh(screens.playing, replace(GD, tapes=None)), fresh(screens.playing, replace(GD, tapes=1)))
    _, shots = shoot(lambda: dial_of(replace(GD, tapes=None)))
    assert not any("TAPES" in t for t in texts_of(shots))


def test_edge_inputs__venue_track_and_room_none_are_empty(shoot):
    need_raqm()
    empty = fresh(screens.playing, replace(KG, venue="", track="", room=""), 0.3)
    assert same(fresh(screens.playing, replace(KG, venue=None, track=None, room=None), 0.3), empty)
    assert same(fresh(dial_of, replace(GD, venue=None)), fresh(dial_of, replace(GD, venue="")))
    _, shots = shoot(lambda: screens.playing(replace(KG, venue=None, track=None, room=None)))
    assert "Venue unknown" in texts_of(shots)


def test_edge_inputs__value_message_and_hint_none_are_empty(shoot):
    need_raqm()
    rows_none, rows_empty = [ROW("A", None)], [ROW("A", "")]
    assert same(screens.main_menu(rows_none, 0, ACC), screens.main_menu(rows_empty, 0, ACC))
    assert same(screens.notice("T", None, None), screens.notice("T", "", ""))
    assert same(screens.notice("T", "M", None), screens.notice("T", "M", ""))
    _, shots = shoot(lambda: screens.notice("T", None, None))
    assert nonblank(shots) == ["T"]


@pytest.mark.parametrize("years", [{}, {1977: 0, 1978: 0}], ids=["empty", "all-zero"])
def test_edge_inputs__no_year_counts_draw_the_bars_at_their_lowest(years):
    need_raqm()
    lowest = screens.dial(GD, ui_samples.MAY77, {1977: 0})
    assert same(screens.dial(GD, ui_samples.MAY77, years), lowest)


def test_edge_inputs__an_unknown_band_without_counts_shows_the_one_year_of_the_date():
    show = replace(GD, collection="NoSuchBandAnywhere", date=(5, 8, 1977))
    for years in ({}, {1977: 0}):
        row = footer_row(screens.dial(show, ui_samples.MAY77, years))
        assert row[5] == theme.AMBER and row[153] == theme.AMBER
        assert row[4] == theme.BLACK and row[154] == theme.BLACK


def test_edge_inputs__footer_now_without_now_playing_is_the_years_footer():
    need_raqm()
    assert same(fresh(dial_of, GD, footer="now"), fresh(dial_of, GD, footer="years"))
    assert not same(fresh(dial_of, GD, footer="now", now_playing=GD), fresh(dial_of, GD, footer="years"))


def test_edge_inputs__switching_with_a_one_word_name_has_one_title_line(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.switching("Phish", 0.3))
    assert [s.text for s in shots if s.font.size == 30] == ["PHISH", ""]


def test_edge_inputs__switching_with_no_name_has_two_empty_title_lines(shoot, monkeypatch):
    need_raqm()
    real = screens.band
    monkeypatch.setattr(screens, "band", lambda c: ("", *real(c)[1:]))
    _, shots = shoot(lambda: screens.switching("Phish", 0.3))
    assert [s.text for s in shots if s.font.size == 30] == ["", ""]
    assert "Switching bands" in texts_of(shots)


def test_edge_inputs__collecting_with_no_bands_shows_0_of_0_and_no_records(shoot):
    need_raqm()
    picture, shots = shoot(lambda: screens.collecting([], 0, 0.3, None))
    assert nonblank(shots) == ["COLLECTING SHOWS", "0/0", "First time only"]
    assert picture.crop((0, 104, 160, 128)).getbbox() is None
    assert same(picture, fresh(screens.collecting, None, 3, 0.3, None))


def test_edge_inputs__collecting_with_no_bands_but_a_count_still_draws_the_count(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.collecting([], 0, 0.3, 5))
    assert [(s.text, s.font.size) for s in shots if s.xy == (4, 66)] == [("5", 54)]
    assert "0/0" in texts_of(shots)


def test_edge_inputs__collecting_with_count_none_draws_no_large_number(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.collecting(ui_samples.ALL, 2, 0.3, None))
    assert not [s for s in shots if s.xy == (4, 66)]
    assert not [s for s in shots if s.font.size in (54, 46, 38, 30)]
    assert "3/8" in texts_of(shots)


@pytest.mark.parametrize("odd", ["many", object(), float("nan"), float("inf")], ids=["str", "object", "nan", "inf"])
def test_edge_inputs__a_count_that_is_not_a_number_draws_no_large_number(odd, shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.collecting(ui_samples.ALL, 2, 0.3, odd))
    assert nonblank([s for s in shots if s.xy == (4, 66)]) == []


def test_edge_inputs__collecting_done_outside_the_bands_is_limited(shoot):
    need_raqm()
    _, high = shoot(lambda: screens.collecting(ui_samples.ALL, 99, 0.3, 1))
    _, low = shoot(lambda: screens.collecting(ui_samples.ALL, -4, 0.3, 1))
    assert "8/8" in texts_of(high)
    assert "1/8" in texts_of(low)


def collecting_labels(shots):
    """The texts of the "First time only" line (y 88) as (text, xy, anchor)."""
    return [(s.text, s.xy, s.anchor) for s in shots if s.xy[1] == 88]


@pytest.mark.parametrize("n", [1, 3, 7, 8])
def test_collecting_row__up_to_8_bands_is_the_row_it_always_was(shoot, n):
    need_raqm()
    bands = [ui_samples.MANY[i] for i in range(n)]
    picture, shots = shoot(lambda: screens.collecting(bands, n - 1, 0.3, 5))
    assert collecting_labels(shots) == [("First time only", (5, 88), None)]
    assert f"{n}/{n}" in texts_of(shots)
    assert screens.collecting_row(n, n - 1) == (0, min(19, 150 // n), n)


@pytest.mark.parametrize(
    "done, left, right", [(0, None, "+19"), (3, None, "+19"), (4, "+1", "+18"), (12, "+9", "+10"), (22, "+19", None), (25, "+19", None)])
def test_collecting_row__from_9_bands_a_window_of_7_with_the_hidden_shows_counted(shoot, done, left, right):
    need_raqm()
    _, shots = shoot(lambda: screens.collecting(ui_samples.MANY, done, 0.3, 5))
    expected = [("First time only", (80, 88), "ma")]
    expected += [(left, (5, 88), None)] if left else []
    expected += [(right, (155, 88), "ra")] if right else []
    assert sorted(collecting_labels(shots), key=lambda t: t[1]) == sorted(expected, key=lambda t: t[1])
    assert f"{done + 1}/26" in texts_of(shots)


@pytest.mark.parametrize("n", [9, 13, 26])
def test_collecting_row__the_window_stays_in_the_row_and_holds_done(n):
    for done in range(n):
        first, step, seen = screens.collecting_row(n, done)
        assert (step, seen) == (19, 7)
        assert 0 <= first <= n - 7 and first <= done < first + 7
        if 3 <= done <= n - 4:
            assert done - first == 3


@pytest.mark.parametrize("n", [1, 7, 8, 9, 13, 26])
def test_collecting_row__nothing_overlaps_and_nothing_leaves_the_panel(shoot, n):
    need_raqm()
    bands = ui_samples.MANY[:n]
    for done in range(n):
        picture, shots = shoot(lambda: screens.collecting(bands, done, 0.3, 123_456))
        boxes = [s.box for s in shots if s.xy[1] == 88]
        for box in boxes:
            assert box[0] >= 0 and box[2] <= 160 and box[1] >= 0 and box[3] <= 128
        for a, b in zip(sorted(boxes), sorted(boxes)[1:]):
            assert a[2] < b[0], (n, done, a, b)  # side by side, a gap between
        assert all(box[3] <= 103 for box in boxes)  # the line ends where the rings begin
        first, step, seen = screens.collecting_row(n, done)
        last = 14 + (seen - 1) * step + 11  # the ring of the loading record is the widest
        assert last < 160 and picture.crop((last + 1, 103, 160, 128)).getbbox() is None


@pytest.mark.parametrize("sel", [0, 3, 99, -2])
def test_edge_inputs__empty_rows_give_the_frame_the_title_and_0_of_0(sel, shoot):
    need_raqm()
    for picture, shots, title in (
        (*shoot(lambda: screens.main_menu([], sel, ACC)), "MENU"),
        (*shoot(lambda: screens.list_menu("Artist", [], sel, ACC)), "ARTIST"),
    ):
        assert nonblank(shots) == [title, "0/0"]
        assert picture.crop((0, 16, 160, 128)).getbbox() is None


def test_edge_inputs__a_selection_outside_the_rows_is_limited_to_them():
    need_raqm()
    rows = ui_samples.MAIN_ROWS
    assert same(screens.main_menu(rows, 99, ACC), screens.main_menu(rows, len(rows) - 1, ACC))
    assert same(screens.main_menu(rows, -5, ACC), screens.main_menu(rows, 0, ACC))
    assert same(screens.list_menu("Speaker", ui_samples.SPEAKERS, 99, ACC), screens.list_menu("Speaker", ui_samples.SPEAKERS, 5, ACC))


def test_edge_inputs__info_with_more_than_four_pairs_shows_the_first_four():
    need_raqm()
    pairs = ui_samples.INFO_PAIRS + [("Fifth", "pair")]
    assert same(screens.info(pairs), screens.info(ui_samples.INFO_PAIRS))
    assert same(screens.info(pairs * 3), screens.info(ui_samples.INFO_PAIRS))


def test_edge_inputs__an_empty_info_is_the_title_alone(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.info([]))
    assert nonblank(shots) == ["INFO"]


def test_edge_inputs__opening_landing_and_closing_past_the_last_frame_give_the_last_frame():
    need_raqm()
    travel_last = fresh(screens.travel, GD, 0.5, 1991, sc=screens.scene_for(GD, name="tunnel"))
    ambient_last = fresh(screens.ambient, GD, 3.0)
    for past in (22, 99):
        assert same(fresh(screens.landing, GD, past, 0.3, travel_last), fresh(screens.landing, GD, 15, 0.3, travel_last))
        assert same(fresh(screens.closing, GD, past, 0.3, ambient_last), fresh(screens.closing, GD, 11, 0.3, ambient_last))
    for past in (22, 99):
        sc = screens.scene_for(GD, name="tunnel")
        assert same(fresh(screens.opening, GD, past, 0.3, sc=sc), fresh(screens.opening, GD, 21, 0.3, sc=sc))
    assert not same(fresh(screens.landing, GD, 14, 0.3, travel_last), fresh(screens.landing, GD, 15, 0.3, travel_last))


def test_edge_inputs__a_negative_frame_is_the_first_frame():
    need_raqm()
    sc = screens.scene_for(GD, name="tunnel")
    assert same(fresh(screens.opening, GD, -3, 0.3, sc=sc), fresh(screens.opening, GD, 0, 0.3, sc=sc))


# --- the other rows of the overflow table -------------------------------------------------


def row_texts(shots, y):
    return [(s.text, s.font.size) for s in shots if s.xy[1] == y and s.text.strip()]


@pytest.mark.parametrize(
    "name, text, size, shown",
    [
        ("short", "Living Room", 24, "LIVING ROOM"),
        ("second-size", "Kitchen And Dining", 21, "KITCHEN AND DINING"),
        ("last-size", "Living Room + Kitchen", 18, "LIVING ROOM + KITCHEN"),
        ("cut", "Master Bedroom Upstairs", 18, "MASTER BEDROOM UPST…"),
    ],
)
def test_text_stays_in_picture__a_list_row_takes_size_24_then_21_then_18_then_is_cut(name, text, size, shown, shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.list_menu("Speaker", [ROW(text)], 0, ACC))
    (row,) = [s for s in shots if s.xy == (7, 29)]
    assert (row.text, row.font.size) == (shown, size)
    assert row.box[2] <= 160 - 22 + 1


@pytest.mark.parametrize("rot", [0, 1, 2, 3, 4.9])
def test_text_stays_in_picture__a_searching_row_keeps_room_for_all_three_dots(rot, shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.list_menu("Speaker", [ROW("Looking for speakers in the house", kind="searching")], 0, ACC, rot=rot))
    (row,) = [s for s in shots if s.xy == (7, 29)]
    dots = 1 + int(rot) % 3
    assert row.font.size == 21
    assert row.text.endswith("…" + "." * dots)
    # The dots of every turn fit: the three-dot width is what the text was fitted for.
    assert row.box[2] <= 160 - 22 + 1
    _, three = shoot(lambda: screens.list_menu("Speaker", [ROW("Looking for speakers in the house", kind="searching")], 0, ACC, rot=2))
    assert [s.text.rstrip(".") for s in three if s.xy == (7, 29)] == [row.text.rstrip(".")]


def test_text_stays_in_picture__a_searching_row_that_fits_is_not_cut(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.list_menu("Speaker", [ROW("Looking", kind="searching")], 0, ACC, rot=1))
    assert [s.text for s in shots if s.xy == (7, 29)] == ["LOOKING.."]


def test_text_stays_in_picture__a_year_text_that_does_not_fit_is_cut_to_154(shoot):
    need_raqm()
    _, shots = shoot(lambda: dial_of(replace(GD, year_text="1977–1979–1980–1990 and more and more")))
    (years,) = [s for s in shots if s.xy[1] == 50 and s.text.startswith("1977")]
    assert years.text == "1977–19…"
    assert years.font.size == 32
    assert years.box[2] <= 154
    _, fits = shoot(lambda: dial_of(replace(GD, year_text="1977–79")))
    assert [s.text for s in fits if s.xy[1] == 50] == ["MAY", "8", "1977–79"]


def test_text_stays_in_picture__the_travel_chip_is_cut_to_140(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.travel(GD, 0.5, 1991, chip_text="X" * 60))
    (chip,) = [s for s in shots if s.xy[1] == 105]
    assert chip.text == "XXXXXXXXXXXXX…"
    assert chip.box[2] - chip.box[0] <= 140


def test_text_stays_in_picture__boot_lines_are_cut_to_152_and_155(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.boot(0.5, title=("W" * 30, "W" * 30), status="W" * 60, sub="W" * 60))
    assert [s.text for s in shots if s.font.size == 30] == ["WWWWWWWW…"] * 2
    status, sub = [s for s in shots if s.xy[1] in (72, 90)]
    assert status.text.endswith("…") and sub.text.endswith("…")
    assert status.box[2] <= 155 and sub.box[2] <= 155


def test_text_stays_in_picture__a_reference_boot_line_of_152_px_is_whole(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.boot(1.4, status="Still looking for Wi-Fi", sub="Check that the router is on"))
    assert "Still looking for Wi-Fi" in texts_of(shots)
    assert "Check that the router is on" in texts_of(shots)


def test_text_stays_in_picture__confirm_question_note_and_button_are_cut(shoot):
    need_raqm()
    _, shots = shoot(lambda: screens.confirm("t", "Q" * 100, "n" * 100, "B" * 50, 1, ACC))
    question = [s for s in shots if s.xy == (5, 50)][0]
    note = [s for s in shots if s.xy == (5, 63)][0]  # a note too long for one line takes two, small
    button = [s for s in shots if s.xy == (7, 114)][0]
    assert question.font.size == 30 and question.text.endswith("…") and question.box[2] <= 155
    assert note.font.size == 10 and note.text.endswith("…") and note.box[2] <= 155
    assert [s for s in shots if s.xy == (5, 56)] == []
    assert button.text.endswith("…") and button.box[2] - button.box[0] <= 130


def test_text_stays_in_picture__hold_text_and_info_labels_are_cut_to_150(shoot):
    need_raqm()
    _, held = shoot(lambda: screens.hold_bar(blank(), LONG, 0.5))
    assert held[0].text.endswith("…") and held[0].box[2] <= 156
    _, shots = shoot(lambda: screens.info([(LONG, "v")]))
    label = [s for s in shots if s.xy == (5, 16)][0]
    assert label.text.endswith("…") and label.box[2] <= 156


def test_text_stays_in_picture__the_dial_title_leaves_room_for_the_tapes_label(shoot):
    need_raqm()
    _, shots = shoot(lambda: dial_of(replace(GD, collection="A" * 80, tapes=9)))
    title = [s for s in top_row(shots) if s.anchor == "la"][0]
    tapes = [s for s in top_row(shots) if s.text == "9 TAPES"][0]
    assert title.text.endswith("…")
    assert title.box[2] + 5 <= tapes.box[0]


# --- the render tool ----------------------------------------------------------------------

TOOL = ROOT / "tools" / "render_screens.py"
SMALL_SCREENS = ["S12-info", "S19-no-wifi", "S18-fetch-failed", "S17-sonos-missing", "S16d-speaker-set"]
SMALL_STRIP = "A12-reel-roll"


def tree_state(folder):
    """Every file below a folder with its size and time, so that a change anywhere shows."""
    found = {}
    for path in Path(folder).rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            stat = path.stat()
            found[str(path.relative_to(folder))] = (stat.st_size, stat.st_mtime_ns)
    return found


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("render_screens_under_test", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def full_run(tmp_path_factory):
    """The one full render of this module: a child process started from another folder, as a person would."""
    work = tmp_path_factory.mktemp("elsewhere")
    out = work / "out"
    before = tree_state(ROOT / "test")
    done = subprocess.run([sys.executable, str(TOOL), "--out", str(out)], cwd=work, capture_output=True,
                          text=True, timeout=120)
    return SimpleNamespace(done=done, out=out, before=before, after=tree_state(ROOT / "test"))


def test_tool_renders__one_full_run_writes_61_screens_6_strips_and_the_sheet(full_run):
    need_raqm()
    assert full_run.done.returncode == 0, full_run.done.stderr
    expected = {f"screens/{n}.png" for n in SCREEN_NAMES} | {f"anim/{n}-strip.png" for n in STRIP_SHAPES}
    written = {p.relative_to(full_run.out).as_posix() for p in full_run.out.rglob("*") if p.is_file()}
    assert {w for w in written if not w.startswith("diff/")} == expected | {"contact-sheet.png"}
    assert {Path(w).suffix for w in written} == {".png"}
    assert all(w.startswith("diff/") for w in written - expected - {"contact-sheet.png"})


def test_tool_renders__the_pictures_are_the_panel_converted_references(full_run):
    need_raqm()
    for name in SCREEN_NAMES:
        found = ui_samples.compare(reference_screen(name), Image.open(full_run.out / "screens" / f"{name}.png"))
        assert found.ok, f"{name}: {found!r}"
    for name in STRIP_SHAPES:
        found = ui_samples.compare(reference_strip(name), Image.open(full_run.out / "anim" / f"{name}-strip.png"))
        assert found.ok, f"{name}: {found!r}"


def test_tool_renders__the_table_has_a_line_for_each_picture_and_marks_none_here(full_run):
    need_raqm()
    lines = full_run.done.stdout.splitlines()
    table = [l for l in lines if l.startswith(tuple(SCREEN_NAMES + list(STRIP_SHAPES)))]
    assert len(table) == 84
    assert all("mean" in l and "different pixels" in l for l in table)
    assert sorted(l.split()[0] for l in table) == sorted(SCREEN_NAMES + list(STRIP_SHAPES))
    assert not any("FAIL" in l for l in lines)
    assert lines[-1].startswith("84 pictures, 0 fail")
    assert {l.split()[0] for l in table if "worst frame" in l} == set(STRIP_SHAPES)


def test_tool_renders__the_sheet_holds_all_screens_at_3x(full_run):
    sheet = Image.open(full_run.out / "contact-sheet.png")
    assert sheet.width >= 480 and sheet.height >= 384
    assert sheet.width * sheet.height >= 68 * 480 * 384


def test_tool_renders__test_folder_is_unchanged(full_run):
    assert full_run.after == full_run.before


@pytest.fixture
def small(monkeypatch, tmp_path, tool):
    """Five cheap screens and the three-frame strip, with a temporary copy of their references."""
    monkeypatch.setattr(sys, "path", list(sys.path))  # the tool puts the repo root first
    monkeypatch.setattr(ui_samples, "SCREENS", {n: ui_samples.SCREENS[n] for n in SMALL_SCREENS})
    monkeypatch.setattr(ui_samples, "STRIPS", {SMALL_STRIP: ui_samples.STRIPS[SMALL_STRIP]})
    refs = tmp_path / "refs"
    (refs / "screens").mkdir(parents=True)
    (refs / "anim").mkdir()
    for n in SMALL_SCREENS:
        shutil.copy(ui_samples.REFERENCES / "screens" / f"{n}.png", refs / "screens")
    shutil.copy(ui_samples.REFERENCES / "anim" / f"{SMALL_STRIP}-strip.png", refs / "anim")
    out = tmp_path / "out"

    def run(*argv, references=refs):
        return tool.main(["--out", str(out), *argv], references=references)

    return SimpleNamespace(refs=refs, out=out, run=run, tmp=tmp_path, tool=tool)


def ref_file(small, name):
    return small.refs / ("anim" if name == SMALL_STRIP else "screens") / (
        f"{name}-strip.png" if name == SMALL_STRIP else f"{name}.png")


def out_file(small, name):
    return small.out / ("anim" if name == SMALL_STRIP else "screens") / (
        f"{name}-strip.png" if name == SMALL_STRIP else f"{name}.png")


def one_pixel_off(path):
    picture = Image.open(path).convert("RGB")
    r, g, b = picture.getpixel((0, 0))
    picture.putpixel((0, 0), (255 - r, g, b))
    picture.save(path)


def box_painted(path):
    picture = Image.open(path).convert("RGB")
    picture.paste((255, 0, 255), (10, 10, 40, 40))
    picture.save(path)


def tampered(small):
    """S12 clearly wrong, S19 and the strip one pixel off, S18 untouched, S17 missing, S16d the wrong size."""
    box_painted(ref_file(small, "S12-info"))
    one_pixel_off(ref_file(small, "S19-no-wifi"))
    one_pixel_off(ref_file(small, SMALL_STRIP))
    ref_file(small, "S17-sonos-missing").unlink()
    Image.open(ref_file(small, "S16d-speaker-set")).crop((0, 0, 100, 100)).save(ref_file(small, "S16d-speaker-set"))
    return {p: p.read_bytes() for p in small.refs.rglob("*.png")}


def same_picture(a, b):
    a, b = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    return a.size == b.size and np.array_equal(np.asarray(a), np.asarray(b))


def test_tool_updates_references__without_names_only_failing_ones_are_rewritten(small):
    need_raqm()
    before = tampered(small)
    assert small.run("--update-references") == 0
    for name in ["S12-info", "S17-sonos-missing", "S16d-speaker-set"]:  # clearly wrong, missing, wrong size
        assert same_picture(ref_file(small, name), out_file(small, name)), name
    for name in ["S19-no-wifi", "S18-fetch-failed", SMALL_STRIP]:  # one pixel off, identical, one pixel off
        if ref_file(small, name) in before:
            assert ref_file(small, name).read_bytes() == before[ref_file(small, name)], name


def test_tool_updates_references__the_difference_images_exist_for_each_that_differs(small):
    need_raqm()
    tampered(small)
    assert small.run("--update-references") == 0
    differing = {p.stem for p in (small.out / "diff").iterdir()}
    assert differing == {"S12-info", "S19-no-wifi", "S17-sonos-missing", "S16d-speaker-set", SMALL_STRIP}
    sheet = Image.open(small.out / "diff" / "S12-info.png")
    assert sheet.size == (480, 128)
    # The third part is the difference made 8 times brighter: the painted box is there, the rest is black.
    delta = np.asarray(sheet.crop((320, 0, 480, 128)))
    assert delta[20, 20].tolist() == [255, 0, 255] and delta[100, 100].tolist() == [0, 0, 0]
    assert Image.open(small.out / "diff" / "S17-sonos-missing.png").size == (480, 128)  # a missing reference is fine


def test_tool_updates_references__with_names_only_those_that_differ_are_rewritten(small):
    need_raqm()
    before = tampered(small)
    assert small.run("--update-references", "S19-no-wifi", "S18-fetch-failed", SMALL_STRIP) == 0
    assert same_picture(ref_file(small, "S19-no-wifi"), out_file(small, "S19-no-wifi"))  # one pixel, named
    assert same_picture(ref_file(small, SMALL_STRIP), out_file(small, SMALL_STRIP))
    assert ref_file(small, "S18-fetch-failed").read_bytes() == before[ref_file(small, "S18-fetch-failed")]  # identical
    assert ref_file(small, "S12-info").read_bytes() == before[ref_file(small, "S12-info")]  # fails, not named
    assert ref_file(small, "S16d-speaker-set").read_bytes() == before[ref_file(small, "S16d-speaker-set")]
    assert not ref_file(small, "S17-sonos-missing").exists()


def test_tool_updates_references__an_unknown_name_writes_nothing(small, capsys):
    need_raqm()
    before = tampered(small)
    assert small.run("--update-references", "S19-no-wifi", "S99-nowhere") == 2
    assert not small.out.exists()
    assert {p: p.read_bytes() for p in small.refs.rglob("*.png")} == before
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "S99-nowhere" in err[0]


def test_tool_updates_references__without_raqm_the_flag_is_refused_and_nothing_is_written(small, monkeypatch, capsys):
    before = tampered(small)
    monkeypatch.setattr(features, "check", lambda *a, **k: False)
    assert small.run("--update-references") == 2
    assert small.run("--update-references", "S19-no-wifi") == 2
    assert not small.out.exists()
    assert {p: p.read_bytes() for p in small.refs.rglob("*.png")} == before
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 2 and all(ui_samples.RAQM_MESSAGE in l for l in err)


def test_tool_updates_references__without_raqm_and_without_the_flag_it_says_so_and_goes_on(small, monkeypatch, capsys):
    before = tampered(small)
    monkeypatch.setattr(features, "check", lambda *a, **k: False)
    assert small.run() == 0
    assert capsys.readouterr().out.splitlines()[0] == ui_samples.RAQM_MESSAGE
    assert out_file(small, "S12-info").exists() and (small.out / "contact-sheet.png").exists()
    assert {p: p.read_bytes() for p in small.refs.rglob("*.png")} == before


def test_tool_updates_references__without_the_flag_the_references_are_only_read(small):
    need_raqm()
    before = tampered(small)
    assert small.run() == 0
    assert {p: p.read_bytes() for p in small.refs.rglob("*.png")} == before
    assert (small.out / "diff" / "S12-info.png").exists()


def test_tool_updates_references__the_table_marks_the_failing_ones(small, capsys):
    need_raqm()
    tampered(small)
    assert small.run() == 0
    marked = {l.split()[0] for l in capsys.readouterr().out.splitlines() if l.endswith("FAIL")}
    assert marked == {"S12-info", "S17-sonos-missing", "S16d-speaker-set"}


def test_tool_renders__a_run_without_out_writes_under_the_current_folder_and_deletes_nothing(small, monkeypatch, tool):
    need_raqm()
    monkeypatch.chdir(small.tmp)
    stray = small.tmp / "ui-renders" / "screens" / "keep.txt"
    stray.parent.mkdir(parents=True)
    stray.write_text("mine")
    assert tool.main([], references=small.refs) == 0
    assert (small.tmp / "ui-renders" / "contact-sheet.png").exists()
    assert stray.read_text() == "mine"


def test_tool_renders__the_sheet_has_the_screen_at_3x_and_its_name(small, monkeypatch):
    need_raqm()
    monkeypatch.setattr(ui_samples, "SCREENS", {"S12-info": ui_samples.SCREENS["S12-info"]})
    monkeypatch.setattr(ui_samples, "STRIPS", {})
    assert small.run() == 0
    sheet = np.asarray(Image.open(small.out / "contact-sheet.png").convert("RGB"))
    big = np.asarray(reference_screen("S12-info").resize((480, 384), Image.NEAREST))
    # Find the block by its rarest colour, then compare the whole of it.
    colours, counts = np.unique(big.reshape(-1, 3), axis=0, return_counts=True)
    rare = colours[counts.argmin()]
    y0, x0 = np.argwhere((big == rare).all(axis=2))[0]
    found = False
    for y, x in np.argwhere((sheet == rare).all(axis=2)):
        top, left = y - y0, x - x0
        if top >= 0 and left >= 0 and np.array_equal(sheet[top:top + 384, left:left + 480], big):
            found = True
            break
    assert found
    around = sheet.copy()
    around[top:top + 384, left:left + 480] = sheet[0, 0]
    assert (around != sheet[0, 0]).any()  # the name is drawn beside the screen


REFUSED = {"test": lambda tmp: ROOT / "test", "below": lambda tmp: ROOT / "test" / "zz-none" / "deeper",
           "dotdot": lambda tmp: f"{ROOT}/tools/../test/zz-dotdot", "link": lambda tmp: tmp / "link" / "zz-link"}
if (ROOT / "TEST").exists():  # on a case-sensitive file system "TEST" is another folder, and there is nothing to refuse
    REFUSED["case"] = lambda tmp: ROOT / "TEST" / "zz-case"


@pytest.mark.parametrize("flag", [[], ["--update-references"]], ids=["plain", "update"])
@pytest.mark.parametrize("where", list(REFUSED))
def test_tool_refuses_test_folder(where, flag, small, monkeypatch, capsys):
    (small.tmp / "link").symlink_to(ROOT / "test", target_is_directory=True)
    monkeypatch.setattr(ui_samples, "SCREENS", {})
    monkeypatch.setattr(ui_samples, "STRIPS", {})
    before = tree_state(ROOT / "test")
    out = REFUSED[where](small.tmp)
    assert small.tool.main(["--out", str(out), *flag], references=small.refs) == 2
    assert tree_state(ROOT / "test") == before
    if where != "test":
        assert not (Path(out) / "contact-sheet.png").exists() and not Path(out).exists()
    err = capsys.readouterr().err.strip().splitlines()
    assert len(err) == 1 and "test folder" in err[0]


def test_tool_refuses_test_folder__whatever_the_references_are(small, monkeypatch, capsys):
    monkeypatch.setattr(ui_samples, "SCREENS", {})
    monkeypatch.setattr(ui_samples, "STRIPS", {})
    before = tree_state(ROOT / "test")
    out = ROOT / "test" / "zz-references"
    assert small.tool.main(["--out", str(out)], references=ui_samples.REFERENCES) == 2
    assert tree_state(ROOT / "test") == before and not out.exists()
    assert len(capsys.readouterr().err.strip().splitlines()) == 1


def test_tool_refuses_test_folder__a_folder_beside_test_is_allowed(small, monkeypatch):
    monkeypatch.setattr(ui_samples, "SCREENS", {})
    monkeypatch.setattr(ui_samples, "STRIPS", {})
    assert small.tool.main(["--out", str(small.tmp / "test-renders")], references=small.refs) == 0
    assert (small.tmp / "test-renders" / "contact-sheet.png").exists()


# --- long_title_ambient and long_title_now_playing -----------------------------------------

# One title as words and one as a single word, each 200 characters.
TITLES = {"words": LONG, "one_word": LONG_WORD}


def assert_inside(shots):
    # Text drawn on a smaller layer (the record's label) is not in this check; the full picture is.
    for s in shots:
        if s.box is not None and s.size == FULL:
            left, top, right, bottom = s.box
            assert 0 <= left and 0 <= top and right <= 160 and bottom <= 128, s


@pytest.mark.parametrize("kind, expected", [
    ("words", ["Wolfmother Wonders", "Wandering Wolfmot…"]),
    # A single long word leaves the first line empty and cuts the second.
    ("one_word", ["", "WWWWWWWWW…"]),
])
def test_long_title_ambient(kind, expected, shoot):
    need_raqm()
    picture, shots = shoot(lambda: screens.ambient(replace(GD, track=TITLES[kind]), 1.0, title=1.0))
    assert picture.size == FULL
    caption = [s for s in shots if s.xy[0] == 5 and s.font.size == 14]
    assert [s.text for s in caption] == expected
    # Two lines: the block starts at 108 - 15 * 2 = 78 and each line sits 1 below it, 15 apart.
    assert [s.xy for s in caption] == [(5, 79), (5, 94)]
    assert caption[-1].text.endswith("…")
    assert caption[-1].box[2] <= 155
    assert_inside(shots)


@pytest.mark.parametrize("kind, expected", [("words", "Wolfmothe…"), ("one_word", "WWWWW…")])
def test_long_title_now_playing(kind, expected, shoot):
    need_raqm()
    now = replace(GD, track=TITLES[kind])
    picture, shots = shoot(lambda: dial_of(GD, now_playing=now))
    assert picture.size == FULL
    line = [s for s in shots if s.xy[1] == 105 and s.xy[0] > 17]
    assert [s.text for s in line] == [expected]
    assert line[0].box[2] <= 155
    assert_inside(shots)


# --- empty_year_bars and empty_seek_bar ----------------------------------------------------


def test_empty_year_bars():
    # 1977 in the Grateful Dead's 1965 to 1995 range is the bar at x 63 to 65; every other year has no shows.
    picture = fresh(screens.dial, GD, ui_samples.MAY77, {})
    # The chosen year is three rows tall; a year without shows is one row.
    for y in (122, 123, 124):
        row = [picture.getpixel((x, y)) for x in range(160)]
        assert row[63:66] == [(255, 190, 40)] * 3
        if y < 124:
            assert all(c in ((0, 0, 0), (255, 190, 40)) for c in row), y
    row = [picture.getpixel((x, 124)) for x in range(160)]
    for x in range(5, 155):
        if x not in (63, 64, 65) and row[x] != (0, 0, 0):  # black is the gap between two bars
            assert row[x] == (46, 46, 58), (x, row[x])
    assert (46, 46, 58) in row


def test_empty_seek_bar():
    picture = fresh(screens.playing, KG, 0.3, seek=(30, 0, 0))
    for y in range(123, 128):
        assert [picture.getpixel((x, y)) for x in range(160)] == [(46, 46, 58)] * 160, y


# --- imports_from_package_are_seen ---------------------------------------------------------


def resolved_imports(path):
    """Every module a source file imports, with `from a import b` read as `a.b` as well as `a`."""
    names = set()
    for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_imports_from_package_are_seen__a_planted_import_in_a_copy(tmp_path):
    copy = tmp_path / "screens.py"
    copy.write_text((ROOT / "timemachine" / "ui" / "screens.py").read_text(encoding="utf-8")
                    + "\nfrom timemachine.ui import input\n", encoding="utf-8")
    assert "timemachine.ui.input" in resolved_imports(copy)


def test_imports_from_package_are_seen__screens_names_the_modules_it_takes_from_the_package():
    names = resolved_imports(ROOT / "timemachine" / "ui" / "screens.py")
    assert names >= {"timemachine.ui.viz", "timemachine.ui.records", "timemachine.ui.text", "timemachine.ui.theme"}
    assert "timemachine.ui.input" not in names
