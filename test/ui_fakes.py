"""Shared fakes of the UI tests: the board and its Gpio driver, the recording renderer, a player that blocks
until a test lets it go, the app clock, and the menu fakes (MenuRig, discovery, Info readers, the sudo runner
and the restart hook).

A helper, not a test file: pytest collects nothing from it. RecordingRenderer, BlockingPlayer and the menu fakes
raise NotImplementedError from `__getattr__` on a name they do not have, so a test cannot pass on something that
did nothing. Gpio raises only the failures a test arms in `fail`; the other fakes have no such guard.
"""
import datetime
import queue
import threading
import time
import types

from gpiozero import RotaryEncoder

from timemachine import controls
from timemachine.ui import adapters, states
from timemachine.ui.input import BUTTONS, KNOBS, GpioInput, InputEvent

T0 = 1000.0
HOLDS = ("select", "play_pause", "day", "ffwd", "rewind", "year")  # the controls with a hold on the test screen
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

    def play(self, *args, wait=True):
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


# --- the menu fakes -----------------------------------------------------------------------------------------

MENU_DATES = ("1969-03-05", "1969-03-12", "1969-05-20", "1971-06-01", "1972-05-08", "1977-05-08")
MENU_TITLES = ("One", "Two", "Three", "Four", "Five", "Six")
MENU_TWO = "1969-03-05"  # the one date of the rig with two tapes


def menu_lookup(iso, shownum):
    return "GratefulDead", f"Venue of {iso}"


def menu_tapes_of(iso):
    return tuple(f"gd{iso[:4]}.{iso}.sbd.src{i}.shnf" for i in range(2 if iso == MENU_TWO else 1))


def menu_snapshot():
    return adapters.Snapshot(MENU_DATES, {d: ("Grateful Dead",) for d in MENU_DATES},
                             {d: 2 if d == MENU_TWO else 1 for d in MENU_DATES},
                             tuple(sorted({int(d[:4]) for d in MENU_DATES})))


class MenuRig:
    """A Controller on the made-up clock and the recording renderer, driven by hand: no thread, no sleep.

    The date `MENU_TWO` has two tapes, the settings are the ones the controller reads, and `run` moves the
    player's position a second at a time. `settings` overrides any of them; `extra` goes to the Controller, so a
    later task passes the seams it adds without a second rig. `today` is the day the controller reads, a date or a
    function that returns one (a test moves the day between two reads). `favorites` are the rows the app would
    post; None is an app with favorites off."""

    def __init__(self, extra=None, today=datetime.date(2026, 5, 8), favorites=(), **settings):
        values = {"seen_dial_hint": True, "visuals": True, "ambient_delay_s": 45, "bands": {}, **settings}
        self.clock, self.renderer, self.pos = AppClock(), RecordingRenderer(), 0.0
        self.ctl = states.Controller(self.renderer, self.clock, menu_lookup, types.SimpleNamespace(**values),
                                     today=today if callable(today) else (lambda: today), tapes_of=menu_tapes_of,
                                     **(extra or {}))
        if favorites is not None:
            self.ctl.on_favorites(favorites)

    @property
    def last(self):
        return self.renderer.requests()[-1]

    def event(self, kind, control, **kw):
        return InputEvent(kind, control, self.clock(), self.ctl.screen, **kw)

    def press(self, control):
        self.ctl.handle(self.event("press", control))

    def turn(self, control, direction=1, steps=1):
        self.ctl.handle(self.event("turn", control, direction=direction, steps=steps))

    def hold(self, control, kind="hold"):
        self.ctl.handle(self.event(kind, control, label="HOLD"))

    def after(self, seconds):
        self.clock.advance(seconds)
        self.ctl.step()

    def dial(self, saved=None, snapshot=None, volume=None):
        self.ctl.on_ip("192.168.1.9")
        self.ctl.on_loaded(adapters.DateModel(snapshot or menu_snapshot()), saved, volume)
        return self

    def go_to(self, iso):
        self.ctl.model.set_date(datetime.date.fromisoformat(iso))

    def start_show(self, iso="1969-03-05", titles=MENU_TITLES):
        """Dial the date, press Select, and let the player start: Playing with no call in flight."""
        self.dial() if self.ctl.state == "boot" else None
        self.go_to(iso)
        self.press("select")
        self.ctl.on_playing(states.Tape("GratefulDead", datetime.date.fromisoformat(iso), venue="The Hall",
                                        titles=titles, sbd=True))
        self.ctl.call_done("play")
        self.ctl.take_commands()
        self.ctl.on_position(0.0, 200.0, self.clock())
        return self

    def run(self, seconds, track=None):
        """One second at a time, with the player reporting a position that moves."""
        for _ in range(int(seconds)):
            self.clock.advance(1.0)
            self.pos += 1.0
            self.ctl.on_position(self.pos, 200.0, self.clock(), track)
            self.ctl.step()

    def commands(self):
        """The commands the controller emitted since the last call, oldest first."""
        return self.ctl.take_commands()


class FakeDiscovery:
    """Stands in for `sonos.find_rooms`: records each search and returns `rooms` at its end.

    A test reports rooms early by hand with `report(names, search)`, as the search thread would through
    `on_found`; `error` makes the search raise instead. `log` is a shared list that keeps the order of calls
    across fakes."""

    def __init__(self, rooms=(), error=None, log=None):
        self.rooms, self.error, self.log = list(rooms), error, log if log is not None else []
        self.searches, self.callbacks = [], []

    def __call__(self, *args, on_found=None, **kwargs):
        self.searches.append((args, kwargs))
        self.callbacks.append(on_found)
        self.log.append(("discover",))
        if self.error:
            raise self.error
        return list(self.rooms)

    def report(self, names, search=-1):
        callback = self.callbacks[search]
        assert callback is not None, "the search was started with no on_found"
        callback(list(names))

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"FakeDiscovery has no {name}")


class FakeInfoReaders:
    """The four Info readers (`wifi`, `ip`, `version`, `mac`) with made-up values.

    `fail[name]` is an exception to raise; `block[name]` is an Event the reader waits on, so a test can hold one
    reader for as long as it likes without a sleep. `calls` keeps `(name, thread name)`, so a test can see that
    no reader ran on `ui-app`."""

    NAMES = ("wifi", "ip", "version", "mac")

    def __init__(self, log=None):
        self.values = {"wifi": "Test-Net", "ip": "10.0.0.2", "version": "gizzstream v0.0 (abc1234)",
                       "mac": "02:00:00:00:00:01"}
        self.fail, self.block, self.calls = {}, {}, []
        self.log = log if log is not None else []

    def _read(self, name):
        self.calls.append((name, threading.current_thread().name))
        self.log.append(("info", name))
        if name in self.block:
            assert self.block[name].wait(LIMIT), f"{name} was never released"
        if name in self.fail:
            raise self.fail[name]
        return self.values[name]

    def wifi(self):
        return self._read("wifi")

    def ip(self):
        return self._read("ip")

    def version(self):
        return self._read("version")

    def mac(self):
        return self._read("mac")

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"FakeInfoReaders has no {name}")


class FakeSudo:
    """Stands in for the app's `run`: records each argv list and never starts a process.

    It takes an argv list and no shell, and raises on anything else, so a test cannot pass on a shell string.
    `code` is the exit code it returns; `error` makes it raise (an OSError acts out a missing `sudo`)."""

    def __init__(self, code=0, error=None, log=None):
        self.code, self.error, self.calls = code, error, []
        self.log = log if log is not None else []

    def __call__(self, argv, **kwargs):
        if not isinstance(argv, list):
            raise TypeError(f"FakeSudo takes an argv list, not {type(argv).__name__}")
        if kwargs.get("shell"):
            raise TypeError("FakeSudo takes no shell")
        self.calls.append((list(argv), kwargs))
        self.log.append(("run", list(argv)))
        if self.error:
            raise self.error
        return types.SimpleNamespace(returncode=self.code)

    @property
    def argvs(self):
        return [argv for argv, _ in self.calls]

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"FakeSudo has no {name}")


class FakeRestart:
    """Stands in for the restart hook (`os.execv` in the app): counts the calls and never replaces the process."""

    def __init__(self, log=None):
        self.calls = 0
        self.log = log if log is not None else []

    def __call__(self):
        self.calls += 1
        self.log.append(("restart",))

    def __getattr__(self, name):  # only reached for a name this fake lacks
        raise NotImplementedError(f"FakeRestart has no {name}")
