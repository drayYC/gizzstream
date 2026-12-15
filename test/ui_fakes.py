"""Shared fakes of the UI tests: the board and its Gpio driver, the recording renderer, a player that blocks
until a test lets it go, and the app clock.

A helper, not a test file: pytest collects nothing from it. RecordingRenderer and BlockingPlayer raise
NotImplementedError from `__getattr__` on a name they do not have, so a test cannot pass on something that did
nothing. Gpio raises only the failures a test arms in `fail`; the other fakes have no such guard.
"""
import queue
import threading
import time
import types

from gpiozero import RotaryEncoder

from timemachine import controls
from timemachine.ui.input import BUTTONS, KNOBS, GpioInput

T0 = 1000.0
HOLDS = ("select", "play_pause", "day", "ffwd", "rewind")  # the controls with a hold on the test screen
LIMIT = 10  # seconds a test waits for another thread
BUTTON_ATTRS = {"select": "select", "play_pause": "play_pause", "stop": "stop", "ffwd": "ffwd",
                "rewind": "rewind", "month": "m_button", "day": "d_button", "year": "y_button"}
KNOB_ATTRS = {"month": "m", "day": "d", "year": "y"}
BUTTON_HANDLERS = ("when_pressed", "when_released")
KNOB_HANDLERS = ("when_rotated_clockwise", "when_rotated_counter_clockwise")


def at(ms):
    """The made-up time `ms` milliseconds after T0."""
    return T0 + ms / 1000


def make_board():
    """The eight buttons as setup_buttons makes them, and three encoders, all fakes."""
    board = types.SimpleNamespace()
    controls.Time_Machine_Board.setup_buttons(board)
    for attr in KNOB_ATTRS.values():
        setattr(board, attr, RotaryEncoder())
    return board


class FakeClock:
    """Stands still until a test moves it, so a real tick never changes the model's time."""

    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now

    def set(self, ms):
        self.now = at(ms)

    def advance(self, ms):
        self.now += ms / 1000


class Gpio:
    """A GpioInput on fake devices and a fake clock, with the app callbacks of the model tests."""

    def __init__(self, holds=HOLDS, screen="A", board=None):
        self.board = board or make_board()
        self.clock = FakeClock()
        self.labels = {c: "HOLD: " + c.upper() for c in holds}
        self.screen = screen
        self.fail = set()  # "label" or "screen": that callback raises
        self.input = GpioInput(self.board, self._label, self._screen, clock=self.clock)

    def _label(self, control):
        if "label" in self.fail:
            raise RuntimeError("label")
        return self.labels.get(control)

    def _screen(self):
        if "screen" in self.fail:
            raise RuntimeError("screen")
        return self.screen

    def button(self, control):
        return getattr(self.board, BUTTON_ATTRS[control])

    def knob(self, name):
        return getattr(self.board, KNOB_ATTRS[name])

    def handlers(self):
        """The 22 callbacks as set on the devices."""
        found = [getattr(self.button(c), h) for c in BUTTONS for h in BUTTON_HANDLERS]
        return found + [getattr(self.knob(k), h) for k in KNOBS for h in KNOB_HANDLERS]

    def press(self, control):
        self.button(control).when_pressed()

    def release(self, control):
        self.button(control).when_released()

    def turn(self, knob, direction):
        device = self.knob(knob)
        (device.when_rotated_clockwise if direction > 0 else device.when_rotated_counter_clockwise)()

    def taken(self):
        """Everything on the queue now, removed."""
        events = []
        while True:
            try:
                events.append(self.input.events.get_nowait())
            except queue.Empty:
                return events

    def wait_for(self, kind, control=None):
        """Takes events off the queue until one of `kind` (and `control`) arrives, for at most LIMIT seconds.
        Returns all it took, the match last."""
        end = time.monotonic() + LIMIT
        taken = []
        while True:
            remaining = end - time.monotonic()
            assert remaining > 0, f"no {kind} within {LIMIT} s; took {[(e.kind, e.control) for e in taken]}"
            try:
                event = self.input.events.get(timeout=remaining)
            except queue.Empty:
                continue
            taken.append(event)
            if event.kind == kind and control in (None, event.control):
                return taken


class AppClock:
    """The clock of the app tests, in seconds. `sleep` moves it and never waits, so a timer of 20 s or 60 min
    runs at once; `advance` moves it by hand."""

    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds
        return self.now

    def sleep(self, seconds):
        self.advance(seconds)


class RecordingRenderer:
    """Stands in for `render.Renderer`: keeps every call in order, so a test sees exactly what the app posted.

    `posts` holds `(request, knob)`; `calls` holds `(name, argument)` for every call including posts. Any
    other attribute raises, so the app cannot lean on a method this fake does not have."""

    def __init__(self, frames=0):
        self.posts = []
        self.calls = []
        self.frames = frames  # what stats() reports as drawn; a test raises it to act out a first frame

    def post(self, request, knob=False):
        self.posts.append((request, knob))
        self.calls.append(("post", request))

    def hold(self, text):
        self.calls.append(("hold", text))

    def release(self):
        self.calls.append(("release", None))

    def sleep(self):
        self.calls.append(("sleep", None))

    def wake(self, request=None):
        self.calls.append(("wake", request))

    def stats(self):
        self.calls.append(("stats", None))
        return types.SimpleNamespace(frames=self.frames)

    def requests(self):
        """The posted requests alone, oldest first."""
        return [request for request, _ in self.posts]

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"RecordingRenderer has no {name}")


class BlockingPlayer:
    """A player whose `play` waits on an Event until the test sets `release`, never on a sleep.

    `entered` is set once `play` is inside, so a test knows the call is in flight. Every other call is
    recorded in `calls` and returns at once; an unknown call raises."""

    def __init__(self, block_on="play"):
        self.block_on = block_on
        self.release = threading.Event()
        self.entered = threading.Event()
        self.calls = []

    def _call(self, name, *args):
        self.calls.append((name, *args))
        if name == self.block_on:
            self.entered.set()
            assert self.release.wait(LIMIT), f"{name} was never released"

    def play(self, *args):
        self._call("play", *args)

    def pause(self):
        self._call("pause")

    def stop(self):
        self._call("stop")

    def next(self):
        self._call("next")

    def prev(self):
        self._call("prev")

    def jump_to(self, index):
        self._call("jump_to", index)

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"BlockingPlayer has no {name}")
