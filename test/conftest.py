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


class FakeClock:
    """A clock a test moves by hand: `clock()` reads it, `clock.advance(s)` moves it.

    FakeBlockST7735R moves it too, so that a slow push can be acted out without a sleep.
    """

    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds
        return self.now


class FakeBlockST7735R(FakeST7735R):
    """The display with the driver's `_block`, which FakeST7735R does not have.

    Keeps the panel's memory like the driver does: `_block` adds x_offset and y_offset itself,
    `image()` turns the picture by `rotation` and writes it at 0, 0. `picture` is the memory read back
    as the landscape (128, 160) array of big-endian RGB565. `blocks` lists every `_block` call.

    A test moves the fake clock by setting `block_seconds` and `image_seconds`, makes either call
    fail with `block_error` and `image_error` (an exception), or runs `on_block(rect, data)` first
    (held there by an event, for instance). `calls` lists "block" and "image" in order.
    """

    def __init__(self, spi, rotation=0, width=128, height=160, clock=None, block_seconds=0.0, image_seconds=0.0, **kwargs):
        import numpy as np

        super().__init__(spi, rotation=rotation, width=width, height=height, **kwargs)
        self.clock = clock
        self.block_seconds = block_seconds
        self.image_seconds = image_seconds
        self.block_error = None
        self.image_error = None
        self.on_block = None
        self.blocks = []
        self.calls = []
        self.memory = np.zeros((height, width), ">u2")

    def _advance(self, seconds):
        if self.clock is not None and seconds:
            self.clock.advance(seconds)

    def _write(self, x0, y0, x1, y1, pixels):
        dx, dy = self.options.get("x_offset", 0), self.options.get("y_offset", 0)
        top, left, bottom, right = y0 + dy, x0 + dx, y1 + dy, x1 + dx
        if top < 0 or left < 0 or bottom >= self.memory.shape[0] or right >= self.memory.shape[1]:
            raise IndexError(f"block {(x0, y0, x1, y1)} is outside the panel memory")
        self.memory[top:bottom + 1, left:right + 1] = pixels.reshape(y1 - y0 + 1, x1 - x0 + 1)

    def _block(self, x0, y0, x1, y1, data):
        import numpy as np

        self.calls.append("block")
        if self.on_block is not None:
            self.on_block((x0, y0, x1, y1), data)
        if self.block_error is not None:
            raise self.block_error
        pixels = np.frombuffer(data, ">u2")
        if pixels.size != (x1 - x0 + 1) * (y1 - y0 + 1):
            raise ValueError("data does not fit the block")
        self._write(x0, y0, x1, y1, pixels)
        self.blocks.append(((x0, y0, x1, y1), bytes(data)))
        self._advance(self.block_seconds)

    def image(self, image):
        import numpy as np

        self.calls.append("image")
        if self.image_error is not None:
            raise self.image_error
        super().image(image)
        turned = np.asarray(image.convert("RGB").rotate(self.rotation, expand=True)).astype(np.uint16)
        packed = ((turned[..., 0] >> 3) << 11) | ((turned[..., 1] >> 2) << 5) | (turned[..., 2] >> 3)
        height, width = packed.shape
        self._write(0, 0, width - 1, height - 1, packed.astype(">u2").reshape(-1))
        self._advance(self.image_seconds)

    @property
    def picture(self):
        import numpy as np

        dx, dy = self.options.get("x_offset", 0), self.options.get("y_offset", 0)
        portrait = self.memory[dy:dy + 160, dx:dx + 128]
        return np.rot90(portrait, -(1 if self.rotation == 90 else 3))


class FakePWMLED:
    """gpiozero.PWMLED: `values` lists every value the pin was given, the first being `initial_value`.

    Like the real one it refuses a value outside 0 to 1.
    """

    def __init__(self, pin, initial_value=0, **kwargs):
        self.pin = pin
        self.kwargs = kwargs
        self.values = [initial_value]
        self.closed = False

    @property
    def value(self):
        return self.values[-1]

    @value.setter
    def value(self, new):
        if not 0 <= new <= 1:
            raise ValueError("PWM value must be between 0 and 1")
        self.values.append(new)

    def close(self):
        self.closed = True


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
        "gpiozero": _fake_module("gpiozero", LED=FakeLED, PWMLED=FakePWMLED, Button=FakeButton, RotaryEncoder=FakeRotaryEncoder),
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
def fake_clock():
    return FakeClock()


@pytest.fixture
def make_panel(fake_clock):
    """Builds a FakeBlockST7735R on `fake_clock`, sized like the driver for the offset (0 or 1)."""

    def make(rotation=90, offset=0, **kwargs):
        return FakeBlockST7735R(
            "fake-spi", rotation=rotation, width=128 + offset, height=160 + offset,
            x_offset=offset, y_offset=offset, clock=fake_clock, **kwargs,
        )

    return make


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
