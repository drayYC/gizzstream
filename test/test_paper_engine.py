"""The paper engine: today's look must send what it sent before, and the paper look must end in the same pictures.

The harness steps a renderer on a fake clock, with no thread and no sleep, over the real Display and the fake
panel of conftest.py. So a run is the same every time, and two renderers can be compared call by call.
"""
import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod

from .conftest import FakeBlockST7735R, FakeClock, FakePWMLED

ROOT = Path(__file__).resolve().parent.parent
FROZEN = ROOT / "test" / "fixtures" / "paper_engine" / "render_23cd9d8.py"
# git's id of timemachine/ui/render.py at 23cd9d8, written out so that the test needs no git and no history
FROZEN_BLOB = "fe5fb5bbac28a7847870e6b92e725f8a3b87af42"
T0 = 1000.0
MIN_ADVANCE = 1e-6  # a delay of 0 must still move the clock, or a stepped run could stand still


# --- harness ----------------------------------------------------------------------------------------


def load_file(path, name):
    """A module loaded from its file; sys.path is put back, as ui_demo.py edits it."""
    before = list(sys.path)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = before
    return module


class TracedLight(FakePWMLED):
    """A light that notes, for each value it is given, the time and how many blocks had reached the panel."""

    def __init__(self, clock, panel):
        self.trace = []
        self._when = lambda: (round(clock() - T0, 6), len(panel.blocks))
        super().__init__(19)

    @property
    def value(self):
        return super().value

    @value.setter
    def value(self, new):
        FakePWMLED.value.fset(self, new)
        self.trace.append((*self._when(), new))


class Stepped:
    """A renderer that is never started: the test calls its rounds and moves the clock between them."""

    def __init__(self, renderer_class, rotation):
        self.clock = FakeClock(T0)
        self.panel = FakeBlockST7735R("fake-spi", rotation=rotation, x_offset=0, y_offset=0, clock=self.clock)
        self.light = TracedLight(self.clock, self.panel)
        self.display = display_mod.Display(
            panel=self.panel, clock=self.clock, light=self.light, upside_down=rotation == 270,
            psychedelic_row=False, bgr=False, brightness=0.8,
        )
        self.problems = []
        self.renderer = renderer_class(
            self.display, clock=self.clock,
            on_slow_scene=lambda *args: self.problems.append(args),
            on_error=lambda *args: self.problems.append(args),
        )

    def run(self, seconds):
        """Every round that falls due in the next `seconds`; the clock ends exactly there."""
        end = self.clock.now + seconds
        while True:
            delay = self.renderer.step()
            if delay is None or self.clock.now + delay >= end:
                break
            self.clock.advance(max(delay, MIN_ADVANCE))
        self.clock.now = end

    def play(self, beats):
        for beat in beats:
            beat.do(self.renderer)
            self.run(beat.seconds)


def tour_beats(rotation):
    """The tour of tools/ui_demo.py with its made-ahead frames all built, so that no builder runs during a run."""
    demo = load_file(ROOT / "tools" / "ui_demo.py", "paper_engine_ui_demo")
    before = list(sys.path)
    try:
        eng = demo.load_engine()
    finally:
        sys.path[:] = before
    eng.ahead = demo.Ahead(eng, rotation)
    try:
        beats = demo.build_tour(eng)
        eng.ahead.wait()
        assert all(holder.finished.is_set() for holder in eng.ahead.made.values())
    finally:
        eng.ahead.builder.stop()
    return beats


def first_difference(old, new):
    """Where two lists of (box, bytes) part, in words; None when they are the same. Keeps bytes out of the report."""
    for i, ((old_box, old_data), (new_box, new_data)) in enumerate(zip(old, new)):
        if old_box != new_box:
            return f"call {i}: box {old_box} became {new_box}"
        if old_data != new_data:
            return f"call {i}: other bytes in box {old_box}"
    return None if len(old) == len(new) else f"{len(old)} calls became {len(new)}"


# --- today's look: the same bytes and boxes -----------------------------------------------------------


@pytest.fixture(scope="module")
def frozen_render():
    return load_file(FROZEN, "render_23cd9d8")


def test_r2_the_frozen_renderer_is_the_one_of_23cd9d8():
    data = FROZEN.read_bytes()
    assert hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == FROZEN_BLOB


@pytest.mark.parametrize("rotation", (90, 270))
def test_r2_the_tour_sends_the_same_blocks_and_light(rotation, frozen_render):
    beats = tour_beats(rotation)
    old, new = (Stepped(module.Renderer, rotation) for module in (frozen_render, render_mod))
    old.play(beats)
    new.play(beats)
    assert not old.problems and not new.problems
    assert len(old.panel.blocks) > 400 and set(old.panel.calls) == {"block"}
    assert first_difference(old.panel.blocks, new.panel.blocks) is None
    assert new.panel.calls == old.panel.calls
    assert old.light.trace and new.light.trace == old.light.trace
