"""Test setup that lets gizzstream's logic and screen drawing run on any machine.

The Pi-only libraries (board, digitalio, adafruit_rgb_display, gpiozero, mpv) are replaced
by the fakes below before any timemachine module is imported. The fakes are installed
always, even on the Pi, so a test run never drives real pins, the real display or audio.
"""
import os
import re
import sys
import types
from pathlib import Path

import pytest

SCREENSHOTS_ENV = "GIZZ_SCREENSHOTS"
ARCHIVE_TESTS_ENV = "GIZZ_ARCHIVE_TESTS"
ARCHIVE_TEST_FILE = "test_archivary.py"


# --- fakes -----------------------------------------------------------------------------


class FakeST7735R:
    """Stands in for the 160x128 display. Keeps a copy of every image it is shown."""

    instances = []  # every display built since the current test started

    def __init__(self, spi, rotation=0, width=128, height=160, **kwargs):
        # The real driver keeps width/height unrotated; controls.screen swaps them itself.
        self.spi = spi
        self.rotation = rotation
        self.width = width
        self.height = height
        self.options = kwargs
        self.images = []
        FakeST7735R.instances.append(self)

    def image(self, image):
        # Copy: the caller keeps drawing on the same PIL image after sending it.
        self.images.append(image.copy())


class FakePin:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs


class FakeLED(FakePin):
    def __init__(self, pin, initial_value=False, **kwargs):
        super().__init__(pin, **kwargs)
        self.is_lit = bool(initial_value)

    def on(self):
        self.is_lit = True

    def off(self):
        self.is_lit = False


class FakeButton(FakePin):
    pass


class FakeRotaryEncoder(FakePin):
    """`steps` is a plain attribute, so a test turns a knob by assigning to it."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.steps = 0


class FakeMPV:
    """Stands in for mpv.MPV: properties live in a dict, nothing is played.

    Only `loadfile` is understood; any other command raises NotImplementedError so a test
    cannot pass on a silent no-op. An unset property reads as None here; the real mpv may
    raise or behave differently for an unknown property, which this fake does not copy.
    """

    def __init__(self, *args, **kwargs):
        self.properties = {}
        self.playlist = []  # real mpv holds dicts with a 'filename' key

    def _set_property(self, name, value):
        self.properties[name] = value

    def _get_property(self, name):
        return self.properties.get(name)

    def command(self, name, *args):
        if name == "loadfile":
            entry = {"filename": args[0]}
            if len(args) > 1 and args[1] == "append":
                self.playlist.append(entry)
            else:
                self.playlist = [entry]  # mpv's default mode replaces the playlist
        else:
            raise NotImplementedError(f"FakeMPV does not implement command {name!r}")

    def playlist_clear(self):
        self.playlist = []


def _color565(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def _fake_module(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    return module


def install_fakes():
    st7735 = _fake_module("adafruit_rgb_display.st7735", ST7735R=FakeST7735R)
    adafruit = _fake_module("adafruit_rgb_display", st7735=st7735, color565=_color565)
    adafruit.__path__ = []  # marks it as a package so the submodule import resolves
    fakes = {
        "board": _fake_module("board", D24="D24", D25="D25", SPI=lambda: "fake-spi"),
        "digitalio": _fake_module("digitalio", DigitalInOut=FakePin),
        "adafruit_rgb_display": adafruit,
        "adafruit_rgb_display.st7735": st7735,
        "gpiozero": _fake_module("gpiozero", LED=FakeLED, Button=FakeButton, RotaryEncoder=FakeRotaryEncoder),
        "mpv": _fake_module("mpv", MPV=FakeMPV),
    }
    sys.modules.update(fakes)  # unconditional: a real library on the Pi must not win
    return fakes


FAKES = install_fakes()


# --- collection rule and screenshots ---------------------------------------------------


def should_ignore_archive_tests(path, env_value):
    """True when `path` is the archive test file and the opt-in value is not exactly "1".

    Importing that file runs sudo and needs local archives or the network.
    """
    return Path(str(path)).name == ARCHIVE_TEST_FILE and env_value != "1"


def pytest_ignore_collect(collection_path, config):
    if should_ignore_archive_tests(collection_path, os.environ.get(ARCHIVE_TESTS_ENV)):
        return True
    return None


def pytest_pycollect_makemodule(module_path, parent):
    # pytest skips pytest_ignore_collect for a file named on the command line, so without this
    # `pytest test/test_archivary.py` would import it (and run sudo) without the opt-in.
    if should_ignore_archive_tests(module_path, os.environ.get(ARCHIVE_TESTS_ENV)):
        raise pytest.UsageError(f"{ARCHIVE_TEST_FILE} runs sudo; set {ARCHIVE_TESTS_ENV}=1 to run it")
    return None


def last_recorded_image():
    """The newest image any display built during the current test was shown, or None."""
    for display in reversed(FakeST7735R.instances):
        if display.images:
            return display.images[-1]
    return None


def save_screenshot(folder, test_name, image):
    """Write `image` as <folder>/<test_name>.png. Returns the path, or None if nothing is written."""
    if not folder or image is None:
        return None
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", test_name)
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{safe_name}.png"
    image.save(path)
    return path


@pytest.fixture(autouse=True)
def _screenshot_of_last_image(request):
    FakeST7735R.instances.clear()
    yield
    save_screenshot(os.environ.get(SCREENSHOTS_ENV), request.node.name, last_recorded_image())


# --- fixtures --------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def shell_calls(request, monkeypatch):
    """Records os.system commands instead of running them (they return 0).

    GDPlayer() runs `sudo service pulseaudio stop`, which would prompt for a password on
    a Mac and cut live audio on a Pi. The archive tests keep the real os.system.
    """
    calls = []
    if request.module.__name__.rsplit(".", 1)[-1] == Path(ARCHIVE_TEST_FILE).stem:
        return calls

    def record(command):
        calls.append(command)
        return 0

    monkeypatch.setattr(os, "system", record)
    return calls


@pytest.fixture
def screen():
    """A controls.screen on the fake display.

    The dict is fresh and complete: when psychedelic_row or bgr is missing, controls.screen
    reads ~/.screen_desc, which would make results depend on the machine.
    """
    from timemachine import controls

    desc = {"upside_down": False, "psychedelic_row": False, "bgr": False}
    return controls.screen(desc)


@pytest.fixture
def encoders():
    """Year, month and day knobs, all at 0 steps."""
    return FakeRotaryEncoder(), FakeRotaryEncoder(), FakeRotaryEncoder()


class FakeTape:
    def __init__(self, artist):
        self.artist = artist


class FakeArchive:
    """The parts of an archive that date_knob_reader reads."""

    def __init__(self, show_dates, artist="Grateful Dead"):
        self.dates = sorted(show_dates)  # ISO strings: string order is date order
        self.tape_dates = {d: [FakeTape(artist)] for d in self.dates}

    def year_list(self):
        return sorted({int(d[:4]) for d in self.dates})  # only years that have shows


@pytest.fixture
def archive():
    """Two shows in March 1969, a gap in April, May 1969, no shows in 1970, then 1971."""
    return FakeArchive(["1969-03-05", "1969-03-12", "1969-05-20", "1971-06-01"])
