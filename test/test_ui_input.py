"""Tests for timemachine.ui.input: the input model, GpioInput and PressGuard.

The model tests make up every time and count from T0, so they read no clock and do not sleep. T0 is not
zero, so the times are ordinary floats (1000.7 - 1000.0 is not exactly 0.7), but from 1000.0 the "at n"
windows never fall just short. The 1 microsecond allowance on them is tested from start times that do
fall short (the boundaries tests that name an allowance).

The GpioInput tests run on fake devices with a fake clock that stands still until a test moves it. Their
thread tests wait for a queue item or an event with a limit of 10 s, never count ticks, and never limit
how far apart two ticks may be: a busy machine stretches a 50 ms wait to 200 ms, and only early ticks
are a fault. Every GpioInput is closed at the end of its test, also when the test fails.
"""
import ast
import inspect
import logging
import queue
import re
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest
from gpiozero import RotaryEncoder

from timemachine import controls
from timemachine.ui import input as ui_input
from timemachine.ui.input import BUTTONS, KNOBS, REPEATING, GpioInput, InputEvent, InputModel, PressGuard

ROOT = Path(__file__).resolve().parent.parent
INPUT_PY = ROOT / "timemachine" / "ui" / "input.py"
T0 = 1000.0
HOLDS = ("select", "play_pause", "day", "ffwd", "rewind")  # the controls with a hold on the test screen


def at(ms):
    """The made-up time `ms` milliseconds after T0."""
    return T0 + ms / 1000


def ms_of(event):
    return round((event.t - T0) * 1000)


def ks(events):
    """(kind, ms) of each event, for the tables that only name kinds."""
    return [(e.kind, ms_of(e)) for e in events]


def shape(events):
    """(kind, ms, direction, steps, undo) of each event, for the knob tables."""
    return [(e.kind, ms_of(e), e.direction, e.steps, e.undo) for e in events]


def TURN(ms, direction):
    return ("turn", ms, direction, 1, False)


def UNDO(ms, direction, steps):
    return ("turn", ms, direction, steps, True)


def PRESS(ms):
    return ("press", ms, 0, 0, False)


class Rig:
    """An InputModel with callbacks that count their calls and can be changed between calls."""

    def __init__(self, holds=HOLDS, screen="A"):
        self.labels = {c: "HOLD: " + c.upper() for c in holds}
        self.screen = screen
        self.calls = []  # ("label", control) and ("screen",) in the order called
        self.model = InputModel(self._label, self._screen)

    def _label(self, control):
        self.calls.append(("label", control))
        return self.labels.get(control)

    def _screen(self):
        self.calls.append(("screen",))
        return self.screen

    @property
    def label_calls(self):
        return sum(1 for c in self.calls if c[0] == "label")

    @property
    def screen_calls(self):
        return sum(1 for c in self.calls if c[0] == "screen")

    def press(self, control, ms):
        return self.model.press(control, at(ms))

    def release(self, control, ms):
        return self.model.release(control, at(ms))

    def step(self, knob, direction, ms):
        return self.model.step(knob, direction, at(ms))

    def tick(self, ms):
        return self.model.tick(at(ms))

    def ticks(self, start, stop, every=50):
        """Ticks at start, start + every, ... up to and including stop; returns all their events."""
        events = []
        for ms in range(start, stop + 1, every):
            events += self.tick(ms)
        return events

    def run(self, script, control):
        """Run "P20 R24 +300 -70 T50" style ops: P press, R release, + and - knob steps, T tick."""
        events = []
        for op in script.split():
            kind, ms = op[0], int(op[1:])
            if kind == "P":
                events += self.press(control, ms)
            elif kind == "R":
                events += self.release(control, ms)
            elif kind == "T":
                events += self.tick(ms)
            else:
                events += self.step(control, 1 if kind == "+" else -1, ms)
        return events


def mirrored(script):
    """The same script with every knob direction reversed."""
    return " ".join({"+": "-", "-": "+"}.get(op[0], op[0]) + op[1:] for op in script.split())


# --- model_is_pure ------------------------------------------------------------------------


def test_model_is_pure__made_up_times_give_the_results():
    rig = Rig()
    threads_before = threading.active_count()
    assert rig.press("select", 0) == []
    assert ks(rig.tick(300)) == [("hold_progress", 300)]
    assert ks(rig.release("select", 400)) == [("hold_cancel", 400), ("tap", 400)]
    # The time may be any number on any one clock.
    other = InputModel(lambda control: None, lambda: "A")
    assert other.press("stop", 5.0) == [InputEvent("press", "stop", 5.0, "A")]
    assert threading.active_count() == threads_before


class Forbidden:
    """Stands in for a module the model must not use: any use of it fails the test."""

    def __init__(self, name):
        self._name = name

    def __getattr__(self, attribute):
        raise AssertionError(f"the model used {self._name}.{attribute}")


def test_model_is_pure__no_clock_is_read_and_no_thread_is_started(monkeypatch):
    # A thread that ends at once, or a clock that is read and ignored, would leave no other trace.
    monkeypatch.setattr(ui_input, "time", Forbidden("time"))
    monkeypatch.setattr(ui_input, "threading", Forbidden("threading"))
    rig = Rig()
    rig.press("ffwd", 0)
    rig.ticks(50, 1300)
    rig.release("ffwd", 1400)
    rig.press("select", 2000)
    rig.release("select", 2100)
    rig.step("month", 1, 3000)
    rig.press("month", 3100)
    rig.release("month", 3200)
    rig.press("stop", 4000)
    assert rig.model.any_down


def test_model_is_pure__any_down_follows_accepted_presses():
    rig = Rig()
    assert not rig.model.any_down
    rig.press("ffwd", 0)
    assert rig.model.any_down
    rig.press("stop", 10)
    rig.release("ffwd", 20)
    assert rig.model.any_down
    rig.release("stop", 30)
    assert not rig.model.any_down


def test_model_is_pure__constants_and_names():
    assert BUTTONS == ("select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year")
    assert KNOBS == ("month", "day", "year")
    assert REPEATING == ("ffwd", "rewind")
    assert (ui_input.BOUNCE_SECONDS, ui_input.PRESS_GUARD_SECONDS, ui_input.BAR_SECONDS) == (0.03, 0.12, 0.25)
    assert (ui_input.HOLD_SECONDS, ui_input.REPEAT_SECONDS, ui_input.KNOB_GUARD_SECONDS) == (0.7, 0.5, 0.15)
    assert (ui_input.REVERSE_SECONDS, ui_input.TICK_SECONDS) == (0.06, 0.05)


def test_model_is_pure__event_is_frozen():
    event = InputEvent("press", "stop", T0, "A")
    assert (event.label, event.progress, event.direction, event.steps, event.undo) == (None, None, 0, 0, False)
    with pytest.raises(AttributeError):
        event.kind = "tap"


@pytest.mark.parametrize("call", [
    lambda m: m.press("volume", T0),
    lambda m: m.release("volume", T0),
    lambda m: m.step("select", 1, T0),  # a button, but not a knob
    lambda m: m.step("volume", 1, T0),
])
def test_model_is_pure__unknown_name_raises(call):
    rig = Rig()
    with pytest.raises((KeyError, ValueError)):
        call(rig.model)
    assert rig.calls == []  # nothing was read for a name that is refused


def test_model_is_pure__bad_direction_raises():
    for direction in (0, 2, -2):
        with pytest.raises(ValueError):
            Rig().model.step("month", direction, T0)


def test_model_is_pure__callback_errors_are_not_caught():
    def boom():
        raise RuntimeError("screen")

    model = InputModel(lambda control: None, boom)
    with pytest.raises(RuntimeError):
        model.press("stop", T0)


# --- boundaries ---------------------------------------------------------------------------


@pytest.mark.parametrize("ms, expected", [(249, ["tap"]), (250, ["hold_cancel", "tap"]),
                                          (699, ["hold_cancel", "tap"]), (700, ["hold"])])
def test_boundaries__release_at_250_and_700(ms, expected):
    rig = Rig()
    rig.press("select", 0)
    assert [e.kind for e in rig.release("select", ms)] == expected


@pytest.mark.parametrize("ms, expected", [(249, []), (250, ["hold_progress"]), (699, ["hold_progress"]),
                                          (700, ["hold_progress", "hold"])])
def test_boundaries__tick_at_250_and_700(ms, expected):
    rig = Rig()
    rig.press("select", 0)
    assert [e.kind for e in rig.tick(ms)] == expected


def edge(start, limit):
    """start + limit, after checking that the raw difference falls short of limit.

    That is the case the 1 microsecond allowance is for. If a start time stops falling short (a change of
    Python's float handling, or a typo), this fails instead of the test silently ceasing to test it."""
    t = start + limit
    assert t - start < limit, f"({start} + {limit}) - {start} is no longer under {limit}"
    return t


# From these start times the difference is just under the limit; from 1000.0 it never is.
SHORT_BAR_START = 15.9  # (15.9 + 0.25) - 15.9 < 0.25 and (15.9 + 0.5) - 15.9 < 0.5
SHORT_HOLD_START = 10.0  # (10.0 + 0.7) - 10.0 < 0.7


def test_boundaries__allowance_bar_tick_at_250():
    rig = Rig()
    rig.model.press("select", SHORT_BAR_START)
    assert [e.kind for e in rig.model.tick(edge(SHORT_BAR_START, 0.25))] == ["hold_progress"]


def test_boundaries__allowance_bar_release_at_250():
    rig = Rig()
    rig.model.press("select", SHORT_BAR_START)
    kinds = [e.kind for e in rig.model.release("select", edge(SHORT_BAR_START, 0.25))]
    assert kinds == ["hold_cancel", "tap"]


def test_boundaries__allowance_hold_tick_at_700():
    rig = Rig()
    rig.model.press("select", SHORT_HOLD_START)
    assert [e.kind for e in rig.model.tick(edge(SHORT_HOLD_START, 0.7))] == ["hold_progress", "hold"]


def test_boundaries__allowance_hold_release_at_700():
    rig = Rig()
    rig.model.press("select", SHORT_HOLD_START)
    assert [e.kind for e in rig.model.release("select", edge(SHORT_HOLD_START, 0.7))] == ["hold"]


def test_boundaries__allowance_repeat_at_500():
    rig = Rig()
    rig.model.press("ffwd", 15.0)
    assert [e.kind for e in rig.model.tick(SHORT_BAR_START)] == ["hold_progress", "hold"]  # the repeat counts from here
    assert [e.kind for e in rig.model.tick(edge(SHORT_BAR_START, 0.5))] == ["repeat"]


@pytest.mark.parametrize("ms, accepted", [(119, False), (120, False), (121, True)])
def test_boundaries__press_guard_120(ms, accepted):
    rig = Rig()
    assert [e.kind for e in rig.press("stop", 0)] == ["press"]
    assert [e.kind for e in rig.press("stop", ms)] == (["press"] if accepted else [])


@pytest.mark.parametrize("ms, expected", [(1199, []), (1200, ["repeat"])])
def test_boundaries__repeat_at_500(ms, expected):
    rig = Rig()
    rig.press("ffwd", 0)
    rig.tick(700)
    assert [e.kind for e in rig.tick(ms)] == expected


@pytest.mark.parametrize("ms, undone", [(149, True), (150, True), (151, False)])
def test_boundaries__undo_window_150(ms, undone):
    rig = Rig(holds=())
    rig.step("month", 1, 0)
    kinds = [(e.kind, e.undo) for e in rig.press("month", ms)]
    assert kinds == ([("turn", True)] if undone else []) + [("press", False)]


@pytest.mark.parametrize("ms, accepted", [(149, False), (150, False), (151, True)])
def test_boundaries__steps_after_release_150(ms, accepted):
    rig = Rig(holds=())
    rig.press("month", 0)
    rig.release("month", 10)
    assert len(rig.step("month", 1, 10 + ms)) == (1 if accepted else 0)


@pytest.mark.parametrize("ms, dropped", [(59, True), (60, True), (61, False)])
def test_boundaries__reverse_filter_60(ms, dropped):
    rig = Rig()
    assert len(rig.step("month", 1, 0)) == 1
    assert len(rig.step("month", -1, ms)) == (0 if dropped else 1)


# --- press_without_hold -------------------------------------------------------------------


def test_press_without_hold__press_at_once_then_nothing():
    rig = Rig()
    events = rig.press("stop", 0)
    assert events == [InputEvent("press", "stop", at(0), "A")]
    assert rig.model.any_down
    assert rig.ticks(50, 3000) == []  # no bar, no hold, no repeat
    assert rig.release("stop", 3100) == []
    assert not rig.model.any_down


def test_press_without_hold__knob_button_and_a_control_with_a_label_elsewhere():
    rig = Rig(holds=("select",))
    assert ks(rig.press("year", 0)) == [("press", 0)]
    assert ks(rig.press("ffwd", 500)) == [("press", 500)]  # ffwd has no hold on this screen
    assert rig.ticks(550, 2000) == []
    assert rig.release("ffwd", 2100) == []


# --- policy_read_at_press_down ------------------------------------------------------------


def test_policy_read_at_press_down__one_call_of_each_in_order():
    rig = Rig()
    rig.press("select", 0)
    assert rig.calls == [("screen",), ("label", "select")]


def test_policy_read_at_press_down__a_later_change_does_not_affect_the_press():
    rig = Rig()
    rig.press("select", 0)
    rig.labels["select"] = None  # the policy changes while the button is held
    events = rig.ticks(250, 700)
    assert {e.label for e in events} == {"HOLD: SELECT"}
    assert rig.label_calls == 1


def test_policy_read_at_press_down__a_later_change_does_not_make_a_press_a_hold():
    rig = Rig(holds=())
    rig.press("select", 0)
    rig.labels["select"] = "HOLD: LATE"
    assert rig.ticks(50, 1000) == []
    assert rig.release("select", 1100) == []


def test_policy_read_at_press_down__release_gives_a_tap_with_the_press_down_label():
    rig = Rig()
    rig.press("select", 0)
    rig.labels["select"] = "HOLD: OTHER"
    [tap] = rig.release("select", 100)
    assert (tap.kind, tap.label) == ("tap", "HOLD: SELECT")


def test_policy_read_at_press_down__call_counts():
    rig = Rig()

    def counts():
        return rig.label_calls, rig.screen_calls

    rig.press("select", 0)
    assert counts() == (1, 1)  # accepted press
    rig.press("select", 50)
    assert counts() == (1, 1)  # ignored press (R8)
    rig.ticks(50, 300)
    assert counts() == (1, 1)  # ticks
    rig.release("select", 400)
    assert counts() == (1, 2)  # release that gives a tap

    rig.press("ffwd", 1000)
    rig.ticks(1050, 1700)  # the hold fires
    assert counts() == (2, 3)
    rig.release("ffwd", 1800)
    assert counts() == (2, 3)  # release after hold

    rig.press("rewind", 2000)
    rig.release("rewind", 2800)  # at or after 700 ms with no tick: a hold, not a tap
    assert counts() == (3, 4)

    rig.press("stop", 3000)  # no hold on stop
    assert counts() == (4, 5)
    rig.release("stop", 3100)
    assert counts() == (4, 5)  # release of a control with no hold

    rig.release("day", 3200)
    assert counts() == (4, 5)  # unmatched release

    rig.step("month", 1, 4000)
    assert counts() == (4, 6)  # accepted step
    rig.step("month", -1, 4010)
    assert counts() == (4, 6)  # dropped step (R7)
    rig.press("month", 5000)
    rig.step("month", 1, 5050)
    assert counts() == (5, 7)  # an accepted press; the step while it is down is ignored (R6)


def test_policy_read_at_press_down__an_undo_reads_the_screen_once_with_its_press():
    rig = Rig(holds=())
    rig.step("month", 1, 0)
    assert rig.screen_calls == 1
    rig.screen = "B"
    undo, press = rig.press("month", 100)
    assert rig.screen_calls == 2
    assert (undo.screen, press.screen) == ("B", "B")


def test_policy_read_at_press_down__release_after_screen_change_still_reads_the_screen():
    rig = Rig()
    rig.press("select", 0)
    rig.screen = "B"
    assert rig.release("select", 100) == []
    assert rig.screen_calls == 2


def test_policy_read_at_press_down__release_before_a_late_hold_reads_nothing():
    rig = Rig()
    rig.press("select", 0)
    before = list(rig.calls)
    rig.release("select", 700)
    assert rig.calls == before


# --- tap_and_hold -------------------------------------------------------------------------


@pytest.mark.parametrize("control", HOLDS)
def test_tap_and_hold__069_is_a_tap(control):
    rig = Rig()
    rig.press(control, 0)
    ticks = rig.ticks(50, 650)
    assert "hold" not in [e.kind for e in ticks]
    assert ks(rig.release(control, 690)) == [("hold_cancel", 690), ("tap", 690)]


@pytest.mark.parametrize("control", HOLDS)
def test_tap_and_hold__071_is_a_hold(control):
    rig = Rig()
    rig.press(control, 0)
    events = rig.ticks(50, 710)
    assert [(e.kind, ms_of(e)) for e in events if e.kind == "hold"] == [("hold", 700)]
    assert rig.release(control, 710) == []


def test_tap_and_hold__the_hold_event_carries_control_label_and_press_down_token():
    rig = Rig()
    rig.press("day", 0)
    rig.screen = "B"
    [*_, hold] = rig.ticks(50, 700)
    assert hold == InputEvent("hold", "day", at(700), "A", "HOLD: DAY")


def test_tap_and_hold__a_quick_tap():
    rig = Rig()
    rig.press("select", 0)
    assert rig.release("select", 4) == [InputEvent("tap", "select", at(4), "A", "HOLD: SELECT")]


# --- hold_fires_once ----------------------------------------------------------------------


@pytest.mark.parametrize("control", ["select", "ffwd"])
def test_hold_fires_once__many_ticks_one_hold(control):
    rig = Rig()
    rig.press(control, 0)
    events = rig.ticks(50, 3000)
    assert [e.kind for e in events].count("hold") == 1
    assert [e.kind for e in events].count("hold_progress") == 10  # 250 to 700 every 50 ms
    assert rig.release(control, 3100) == []


def test_hold_fires_once__release_after_hold_gives_nothing_and_a_new_press_starts_over():
    rig = Rig()
    rig.press("select", 0)
    rig.ticks(50, 700)
    assert rig.release("select", 800) == []
    rig.press("select", 1000)
    assert [e.kind for e in rig.ticks(1050, 1700)].count("hold") == 1


# --- hold_progress ------------------------------------------------------------------------


def test_hold_progress__zero_at_250_one_at_700_then_hold_last():
    rig = Rig()
    rig.press("select", 0)
    assert rig.ticks(50, 200) == []
    events = rig.ticks(250, 700)
    assert [e.kind for e in events] == ["hold_progress"] * 10 + ["hold"]
    progress = [e.progress for e in events if e.kind == "hold_progress"]
    assert progress[0] == pytest.approx(0.0)
    assert progress[0] >= 0.0  # clamped, never a tiny negative from rounding
    assert progress[-1] == 1.0  # exactly
    assert progress[1] == pytest.approx(0.05 / 0.45)
    assert progress == sorted(progress)
    assert {e.label for e in events} == {"HOLD: SELECT"}
    assert [ms_of(e) for e in events] == [250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 700]
    assert events[-1].progress is None


def test_hold_progress__first_tick_late_is_clamped():
    rig = Rig()
    rig.press("select", 0)
    first, second = rig.tick(5000)
    assert (first.kind, first.progress, second.kind) == ("hold_progress", 1.0, "hold")
    assert rig.tick(5050) == []


def test_hold_progress__value_is_elapsed_over_the_bar_length():
    rig = Rig()
    rig.press("select", 0)
    [event] = rig.tick(475)
    assert event.progress == pytest.approx(0.5)


# --- hold_cancel --------------------------------------------------------------------------


@pytest.mark.parametrize("ms", [250, 251, 400, 699])
def test_hold_cancel__from_250_cancel_then_tap_without_any_tick(ms):
    rig = Rig()
    rig.press("play_pause", 0)
    assert ks(rig.release("play_pause", ms)) == [("hold_cancel", ms), ("tap", ms)]


@pytest.mark.parametrize("ms", [0, 4, 100, 249])
def test_hold_cancel__before_250_only_a_tap(ms):
    rig = Rig()
    rig.press("play_pause", 0)
    assert ks(rig.release("play_pause", ms)) == [("tap", ms)]


def test_hold_cancel__carries_the_label_and_press_down_token():
    rig = Rig()
    rig.press("rewind", 0)
    rig.ticks(250, 400)
    cancel, tap = rig.release("rewind", 450)
    assert (cancel.label, cancel.screen, tap.label, tap.screen) == ("HOLD: REWIND", "A", "HOLD: REWIND", "A")


# --- late_tick ----------------------------------------------------------------------------


def test_late_tick__one_hold_and_no_tap():
    rig = Rig()
    rig.press("select", 0)
    assert ks(rig.tick(900)) == [("hold_progress", 900), ("hold", 900)]
    assert rig.release("select", 950) == []


def test_late_tick__a_late_release_with_no_tick_gives_one_hold_and_no_tap():
    rig = Rig()
    rig.press("select", 0)
    assert ks(rig.release("select", 900)) == [("hold", 900)]
    assert rig.tick(950) == []
    assert not rig.model.any_down


def test_late_tick__a_release_after_ticks_to_650_and_none_after():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.ticks(50, 650)
    assert ks(rig.release("ffwd", 1500)) == [("hold", 1500)]


# --- repeat -------------------------------------------------------------------------------


@pytest.mark.parametrize("control", REPEATING)
def test_repeat__at_1200_and_1700(control):
    rig = Rig()
    rig.press(control, 0)
    events = rig.ticks(50, 1800)
    assert [(e.kind, ms_of(e)) for e in events if e.kind in ("hold", "repeat")] == [
        ("hold", 700), ("repeat", 1200), ("repeat", 1700)]
    assert {e.label for e in events if e.kind == "repeat"} == {"HOLD: " + control.upper()}


def test_repeat__one_per_tick_after_a_gap():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.ticks(50, 700)
    assert ks(rig.tick(3000)) == [("repeat", 3000)]  # not a burst of five
    assert rig.tick(3050) == []
    assert rig.tick(3499) == []
    assert ks(rig.tick(3500)) == [("repeat", 3500)]


def test_repeat__is_timed_from_the_hold_even_when_the_hold_was_late():
    rig = Rig()
    rig.press("rewind", 0)
    assert [e.kind for e in rig.tick(800)] == ["hold_progress", "hold"]
    assert rig.tick(1299) == []
    assert ks(rig.tick(1300)) == [("repeat", 1300)]


def test_repeat__stops_at_release():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.ticks(50, 1250)
    assert rig.release("ffwd", 1300) == []
    assert rig.ticks(1350, 3000) == []


@pytest.mark.parametrize("control", ["select", "play_pause", "day"])
def test_repeat__not_for_other_controls(control):
    rig = Rig()
    rig.press(control, 0)
    kinds = [e.kind for e in rig.ticks(50, 3000)]
    assert "repeat" not in kinds
    assert kinds.count("hold") == 1


# --- screen_change ------------------------------------------------------------------------


@pytest.mark.parametrize("ms", [100, 300, 699])
def test_screen_change__no_tap_and_no_hold_cancel(ms):
    rig = Rig()
    rig.press("select", 0)
    rig.screen = "B"
    assert rig.release("select", ms) == []


def test_screen_change__the_token_is_compared_only_at_release():
    rig = Rig()
    rig.press("select", 0)
    rig.screen = "B"
    assert rig.tick(300) != []  # the bar goes on; nothing cancels it before release
    rig.screen = "A"
    assert ks(rig.release("select", 400)) == [("hold_cancel", 400), ("tap", 400)]


def test_screen_change__tokens_compare_with_equality():
    rig = Rig(screen=["dial", (5, 8, 1977)])
    rig.press("select", 0)
    rig.screen = ["dial", (5, 8, 1977)]  # a different object that is equal
    assert ks(rig.release("select", 100)) == [("tap", 100)]


def test_screen_change__a_hold_during_a_change_carries_the_old_token():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.screen = "B"
    events = rig.ticks(50, 1300)
    assert {e.screen for e in events} == {"A"}
    assert [e.kind for e in events].count("hold") == 1
    assert rig.release("ffwd", 1400) == []


def test_screen_change__a_late_release_after_a_change_is_still_a_hold():
    rig = Rig()
    rig.press("select", 0)
    rig.screen = "B"
    [hold] = rig.release("select", 800)
    assert (hold.kind, hold.screen) == ("hold", "A")


# --- one_press_one_skip (the model half) --------------------------------------------------


def test_one_press_one_skip__model_gives_one_tap():
    rig = Rig()
    events = rig.run("P0 R4 P6 R86", "ffwd")
    assert events == [InputEvent("tap", "ffwd", at(4), "A", "HOLD: FFWD")]
    assert rig.label_calls == 1  # the second press never reached the policy
    assert not rig.model.any_down


# --- repeat_guard -------------------------------------------------------------------------


@pytest.mark.parametrize("script, expected", [
    # the second press is exactly 120 ms after the first, so it is ignored; 121 is accepted
    ("P0 R50 P120 P121", [("press", 0), ("press", 121)]),
    # an ignored press does not restart the 120 ms
    ("P0 R10 P100 R110 P130", [("press", 0), ("press", 130)]),
])
def test_repeat_guard__no_hold_scripts(script, expected):
    assert ks(Rig(holds=()).run(script, "stop")) == expected


def test_repeat_guard__ffwd_with_a_hold_the_ignored_press_changes_nothing():
    rig = Rig()
    events = rig.run("P0 P50 R90", "ffwd")
    events += rig.ticks(50, 1300)
    assert ks(events) == [("tap", 90)]  # no hold and no repeat
    assert rig.label_calls == 1


def test_repeat_guard__the_next_release_ends_the_accepted_press_and_a_later_one_is_unmatched():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.press("ffwd", 60)
    assert rig.model.any_down
    assert ks(rig.release("ffwd", 70)) == [("tap", 70)]
    assert not rig.model.any_down
    assert rig.release("ffwd", 90) == []


def test_repeat_guard__an_ignored_press_after_the_hold_does_not_stop_the_repeat():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.ticks(50, 700)
    assert rig.press("ffwd", 110) == []  # 110 ms after the first accepted press, so ignored
    assert ks(rig.ticks(750, 1200)) == [("repeat", 1200)]


def test_repeat_guard__two_buttons_do_not_guard_each_other():
    rig = Rig(holds=())
    assert ks(rig.press("ffwd", 0)) == [("press", 0)]
    assert ks(rig.press("rewind", 10)) == [("press", 10)]
    assert ks(rig.press("stop", 20)) == [("press", 20)]
    assert rig.press("ffwd", 30) == []  # its own guard still holds


def test_repeat_guard__a_press_after_121_ms_is_accepted_with_a_hold():
    rig = Rig()
    rig.run("P0 R10", "ffwd")
    assert rig.press("ffwd", 121) == []
    assert rig.label_calls == 2
    assert ks(rig.release("ffwd", 200)) == [("tap", 200)]


# --- unmatched_release --------------------------------------------------------------------


@pytest.mark.parametrize("control", BUTTONS)
def test_unmatched_release__gives_nothing_and_reads_nothing(control):
    rig = Rig()
    assert rig.release(control, 0) == []
    assert rig.calls == []
    assert not rig.model.any_down


def test_unmatched_release__a_second_release_after_a_tap_gives_nothing():
    rig = Rig()
    rig.press("select", 0)
    assert len(rig.release("select", 100)) == 1
    assert rig.release("select", 110) == []


def test_unmatched_release__a_press_whose_release_was_lost_is_replaced():
    rig = Rig()
    rig.press("ffwd", 0)
    assert rig.press("ffwd", 200) == []  # accepted: only what a new press returns
    assert rig.label_calls == 2
    assert "hold" not in [e.kind for e in rig.ticks(250, 850)]
    assert ks(rig.tick(900)) == [("hold_progress", 900), ("hold", 900)]  # counted from 200, not from 0


def test_unmatched_release__a_replaced_press_without_hold_returns_only_a_press():
    rig = Rig(holds=())
    rig.press("stop", 0)
    assert ks(rig.press("stop", 200)) == [("press", 200)]


# --- two_controls -------------------------------------------------------------------------


def test_two_controls__each_has_its_own_times_label_and_token():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.screen = "B"
    rig.press("play_pause", 300)
    events = rig.tick(700)
    assert [(e.kind, e.control, e.label, e.screen) for e in events] == [
        ("hold_progress", "ffwd", "HOLD: FFWD", "A"),
        ("hold", "ffwd", "HOLD: FFWD", "A"),
        ("hold_progress", "play_pause", "HOLD: PLAY_PAUSE", "B"),
    ]
    assert events[2].progress == pytest.approx(0.15 / 0.45)
    # releasing one leaves the other alone
    assert rig.release("ffwd", 750) == []
    assert rig.model.any_down
    assert ks(rig.release("play_pause", 800)) == [("hold_cancel", 800), ("tap", 800)]


def test_two_controls__a_tick_serves_them_in_the_order_they_were_pressed():
    rig = Rig()
    rig.press("rewind", 0)
    rig.press("select", 10)
    rig.press("ffwd", 20)
    assert [e.control for e in rig.tick(300)] == ["rewind", "select", "ffwd"]


def test_two_controls__a_screen_change_only_cancels_the_tap_of_the_press_that_started_before_it():
    rig = Rig()
    rig.press("select", 0)
    rig.screen = "B"
    rig.press("play_pause", 10)
    assert rig.release("select", 100) == []
    assert ks(rig.release("play_pause", 110)) == [("tap", 110)]


def test_two_controls__repeats_are_timed_per_control():
    rig = Rig()
    rig.press("ffwd", 0)
    rig.press("rewind", 100)
    events = rig.ticks(50, 1700)
    assert [(e.control, ms_of(e)) for e in events if e.kind == "repeat"] == [
        ("ffwd", 1200), ("rewind", 1300), ("ffwd", 1700)]


# --- knob_press_undo ----------------------------------------------------------------------


@pytest.mark.parametrize("script, expected", [
    ("+0 P100 +110 R200 +350 +351", [TURN(0, 1), UNDO(100, -1, 1), PRESS(100), TURN(351, 1)]),
    ("+0 +40 +80 P100", [TURN(0, 1), TURN(40, 1), TURN(80, 1), UNDO(100, -1, 3), PRESS(100)]),
    ("+0 P150", [TURN(0, 1), UNDO(150, -1, 1), PRESS(150)]),
    ("+0 P151", [TURN(0, 1), PRESS(151)]),
    ("+0 -70 P100", [TURN(0, 1), TURN(70, -1), PRESS(100)]),
    ("+0 -50 P100", [TURN(0, 1), UNDO(100, -1, 1), PRESS(100)]),
])
@pytest.mark.parametrize("sign", [1, -1])
def test_knob_press_undo__table(script, expected, sign):
    script = script if sign == 1 else mirrored(script)
    expected = [(k, ms, d * sign, n, u) for k, ms, d, n, u in expected]
    assert shape(Rig(holds=()).run(script, "month")) == expected


@pytest.mark.parametrize("knob", KNOBS)
def test_knob_press_undo__each_knob_has_its_own_press(knob):
    rig = Rig(holds=())
    rig.step(knob, -1, 0)
    undo, press = rig.press(knob, 100)
    assert (undo.control, undo.direction, undo.steps, undo.undo, press.kind) == (knob, 1, 1, True, "press")


def test_knob_press_undo__another_knobs_steps_stay():
    rig = Rig(holds=())
    rig.step("month", 1, 0)
    rig.step("day", 1, 10)
    rig.step("day", 1, 20)
    assert shape(rig.press("month", 100)) == [UNDO(100, -1, 1), PRESS(100)]
    # the day knob's steps are still there to be undone by its own press
    assert shape(rig.press("day", 130)) == [UNDO(130, -1, 2), PRESS(130)]


def test_knob_press_undo__the_undo_comes_before_the_press_and_before_a_hold_label_is_used():
    rig = Rig(holds=("day",))
    rig.step("day", 1, 0)
    [undo] = rig.press("day", 100)  # the day knob has a hold here: no press yet, only the undo
    assert (undo.kind, undo.undo, undo.label, undo.screen) == ("turn", True, None, "A")
    assert ks(rig.release("day", 150)) == [("tap", 150)]


def test_knob_press_undo__the_steps_are_undone_once():
    rig = Rig(holds=())
    rig.step("month", 1, 90)
    assert shape(rig.press("month", 100)) == [UNDO(100, -1, 1), PRESS(100)]
    rig.release("month", 101)
    # 131 ms after the step, so inside the 150 ms window, but it was undone already
    assert shape(rig.press("month", 221)) == [PRESS(221)]


def test_knob_press_undo__a_lone_ignored_press_does_not_undo():
    rig = Rig(holds=())
    rig.press("month", 0)
    rig.release("month", 10)
    assert rig.press("month", 60) == []


def test_knob_press_undo__after_many_steps_an_undo_sums_only_the_last_150_ms():
    rig = Rig(holds=())
    for i in range(500):
        rig.step("month", 1, i * 200)  # the last is at 99800
    rig.step("month", 1, 99830)
    rig.step("month", 1, 99860)
    assert shape(rig.press("month", 99900)) == [UNDO(99900, -1, 3), PRESS(99900)]


# --- knob_press_ignores_steps -------------------------------------------------------------


@pytest.mark.parametrize("script, expected", [
    ("P20 R24 P26 +300 R400 +550 +551", [PRESS(20), TURN(551, 1)]),  # an ignored press still counts as down
    ("R0 +150 +151", [TURN(151, 1)]),  # an unmatched release also starts the 150 ms
    ("P0 +50 +100 R200 +350 +351", [PRESS(0), TURN(351, 1)]),
])
@pytest.mark.parametrize("sign", [1, -1])
def test_knob_press_ignores_steps__table(script, expected, sign):
    script = script if sign == 1 else mirrored(script)
    expected = [(k, ms, d * sign, n, u) for k, ms, d, n, u in expected]
    assert shape(Rig(holds=()).run(script, "month")) == expected


def test_knob_press_ignores_steps__the_release_of_an_ignored_press_ends_the_contact():
    rig = Rig(holds=())
    rig.run("P0 P50", "month")  # the second is ignored, the first is still held
    assert rig.step("month", 1, 100) == []
    assert rig.release("month", 120) == []  # ends the accepted press, and the contact
    assert rig.step("month", 1, 270) == []
    assert len(rig.step("month", 1, 271)) == 1


def test_knob_press_ignores_steps__ignored_steps_leave_no_trace_in_the_undo():
    rig = Rig(holds=())
    rig.run("P0 R5 +50", "month")
    assert shape(rig.press("month", 130)) == [PRESS(130)]


def test_knob_press_ignores_steps__ignored_steps_leave_no_trace_for_the_reverse_filter():
    rig = Rig(holds=())
    rig.run("P0 R5 +155", "month")  # ignored: 150 ms after the release is 155
    # accepted, because the ignored step was not remembered as a step to reverse
    assert shape(rig.step("month", -1, 160)) == [TURN(160, -1)]


def test_knob_press_ignores_steps__a_knob_button_does_not_silence_other_knobs():
    rig = Rig(holds=())
    rig.press("month", 0)
    assert len(rig.step("day", 1, 10)) == 1
    assert len(rig.step("year", -1, 20)) == 1
    assert rig.step("month", 1, 30) == []


def test_knob_press_ignores_steps__other_buttons_do_not_silence_a_knob():
    rig = Rig(holds=())
    rig.press("stop", 0)
    assert len(rig.step("month", 1, 10)) == 1


# --- reverse_filter -----------------------------------------------------------------------


@pytest.mark.parametrize("script, expected", [
    ("+0 -40 +80", [TURN(0, 1), TURN(80, 1)]),  # a lone reverse step is dropped
    ("+0 -40 -80 -120", [TURN(0, 1), TURN(80, -1), TURN(120, -1)]),  # a reversal loses one step
    ("+0 -60", [TURN(0, 1)]),
    ("+0 -61", [TURN(0, 1), TURN(61, -1)]),
    ("+0 -40 +50 -90 -95", [TURN(0, 1), TURN(50, 1), TURN(95, -1)]),  # an accepted step ends the state
    ("+0 -20 -30", [TURN(0, 1), TURN(30, -1)]),  # the next step in the new direction, whatever its timing
    ("+0 -20 +40", [TURN(0, 1), TURN(40, 1)]),  # only the false step back is lost
    ("+0 -20 -30 +40", [TURN(0, 1), TURN(30, -1)]),  # the accepted -30 is a step like any other: +40 is a reverse
    ("+0 +10 -20", [TURN(0, 1), TURN(10, 1)]),
])
@pytest.mark.parametrize("sign", [1, -1])
def test_reverse_filter__table(script, expected, sign):
    script = script if sign == 1 else mirrored(script)
    expected = [(k, ms, d * sign, n, u) for k, ms, d, n, u in expected]
    assert shape(Rig(holds=()).run(script, "month")) == expected


def test_reverse_filter__the_model_keeps_no_position_and_never_clamps():
    rig = Rig()
    events = [e for i in range(300) for e in rig.step("year", 1, i * 100)]
    assert len(events) == 300
    assert {(e.direction, e.steps) for e in events} == {(1, 1)}


def test_reverse_filter__each_knob_has_its_own_memory():
    rig = Rig()
    assert len(rig.step("month", 1, 0)) == 1
    assert len(rig.step("day", -1, 10)) == 1
    assert len(rig.step("year", -1, 20)) == 1


def test_reverse_filter__a_plain_turn_carries_the_token_when_the_step_arrived():
    rig = Rig()
    rig.step("month", 1, 0)
    rig.screen = "B"
    [turn] = rig.step("month", 1, 500)
    assert (turn.screen, turn.label, turn.progress, turn.steps, turn.undo) == ("B", None, None, 1, False)


# --- import_is_light ----------------------------------------------------------------------

IMPORT_PROBE = """
import sys
import threading

before = set(sys.modules)
import timemachine.ui.input

new = sorted(set(sys.modules) - before)
allowed = ("timemachine", "timemachine.ui", "timemachine.ui.input")
others = [n for n in new if n.startswith("timemachine") and n not in allowed]
assert not others, "other repo modules loaded: %s" % others
foreign = [n for n in new if n.split(".")[0] not in sys.stdlib_module_names
           and not n.startswith("timemachine") and not n.startswith("_")]
assert not foreign, "modules that are not the standard library: %s" % foreign
banned = [n for n in sys.modules if n.split(".")[0] in ("numpy", "gpiozero", "PIL", "lgpio", "mpv", "board")]
assert not banned, "loaded: %s" % banned
assert threading.active_count() == 1, "a thread was started"
print("ok")
"""


def test_import_is_light__child_process_loads_no_other_module(tmp_path):
    env = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run([sys.executable, "-c", IMPORT_PROBE], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr[-800:]
    assert result.stdout.strip() == "ok"


def test_import_is_light__imports_are_standard_library_only():
    tree = ast.parse(INPUT_PY.read_text())
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            names.append(node.module)
    assert names
    assert all(n.split(".")[0] in sys.stdlib_module_names for n in names), names


def test_import_is_light__docs_cite_only_gz_ids_and_no_plan_references():
    text = INPUT_PY.read_text()
    assert not re.findall(r"(?<!GZ-)\bD-\d+", text)  # a build's own decision numbers
    assert not re.findall(r"\bS\d+\b", text)  # requirement numbers of a spec
    assert not re.findall(r"plans/|spec\.md|AMENDMENTS|BRIEF|\bsection \d", text)
    assert set(re.findall(r"GZ-D-\d+", text)) == {"GZ-D-017", "GZ-D-018"}
    assert not re.findall(r"\bR(?:1[4-9]|[2-9]\d)\b", text)  # only R1 to R13 exist


# --- GpioInput and PressGuard: the harness ------------------------------------------------

LOGGER = "timemachine.ui.input"
TICK_THREAD = "ui-input-tick"
LIMIT = 10  # seconds a test waits for another thread
BUTTON_ATTRS = {"select": "select", "play_pause": "play_pause", "stop": "stop", "ffwd": "ffwd",
                "rewind": "rewind", "month": "m_button", "day": "d_button", "year": "y_button"}
KNOB_ATTRS = {"month": "m", "day": "d", "year": "y"}
ALL_ATTRS = list(BUTTON_ATTRS.values()) + list(KNOB_ATTRS.values())  # the eleven devices of the board
BUTTON_HANDLERS = ("when_pressed", "when_released")
KNOB_HANDLERS = ("when_rotated_clockwise", "when_rotated_counter_clockwise")


def make_board():
    """The eight buttons as setup_buttons makes them, and three encoders, all fakes."""
    board = types.SimpleNamespace()
    controls.Time_Machine_Board.setup_buttons(board)
    for attr in KNOB_ATTRS.values():
        setattr(board, attr, RotaryEncoder())
    return board


def tick_threads():
    return [t for t in threading.enumerate() if t.name == TICK_THREAD]


def logged_errors(caplog):
    return [r for r in caplog.records if r.name == LOGGER and r.levelno >= logging.ERROR]


def gpiozero_check(fn, device):
    """gpiozero 2.0.1's test of a handler when it is assigned (mixins.py, `event._wrap_callback`), without
    its handling of functools.partial, which GpioInput does not use. The fakes do not run it.

    Returns the function gpiozero would call with no argument; raises like gpiozero does."""
    if not callable(fn):
        raise ValueError("value must be None or a callable")
    try:
        inspect.getcallargs(fn)
        return fn
    except TypeError:
        try:
            inspect.getcallargs(fn, device)
            return lambda: fn(device)
        except TypeError:
            raise ValueError("value must be a callable which accepts up to one mandatory parameter")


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


class TickSpy:
    """Stands in for the model's tick: records the real time and `any_down` of every call, then calls it."""

    def __init__(self, model, raise_first=False, enough=4):
        self._model = model
        self._real = model.tick
        self._raise_first = raise_first
        self._enough = enough
        self.calls = []  # (time.monotonic(), any_down)
        self.enough = threading.Event()
        model.tick = self

    def __call__(self, t):
        self.calls.append((time.monotonic(), self._model.any_down))
        if len(self.calls) >= self._enough:
            self.enough.set()
        if self._raise_first:
            self._raise_first = False
            raise RuntimeError("tick")
        return self._real(t)


def close_within_limit(gpio_input):
    """Calls close() in a thread of its own and fails clearly if it has not returned after LIMIT seconds.

    A close() that waits for a lock held for good would otherwise hang the test run."""
    outcome = []

    def run():
        try:
            gpio_input.close()
            outcome.append(None)
        except BaseException as error:  # reported below, in the test's thread
            outcome.append(error)

    closer = threading.Thread(target=run, name="test-close", daemon=True)
    closer.start()
    closer.join(LIMIT)
    if closer.is_alive():
        pytest.fail(f"close() did not return within {LIMIT} s: the lock is held for good", pytrace=False)
    if outcome[0] is not None:
        raise outcome[0]


@pytest.fixture
def make_gpio():
    """Builds Gpio objects and closes every one at the end, also when the test fails or close() hangs."""
    made = []

    def make(**kwargs):
        made.append(Gpio(**kwargs))
        return made[-1]

    yield make
    failures = []
    for gpio in made:
        try:
            close_within_limit(gpio.input)
        except BaseException as error:  # the other inputs are still closed
            failures.append(error)
    if failures:
        raise failures[0]


# --- gpio_attaches ------------------------------------------------------------------------


def test_gpio_attaches__22_callbacks_each_gives_its_own_control_and_direction(make_gpio):
    gpio = make_gpio(holds=BUTTONS)  # every control has a hold: a press gives nothing, a release a tap
    for knob in KNOBS:
        gpio.turn(knob, 1)
        gpio.clock.advance(1000)
        gpio.turn(knob, -1)
        gpio.clock.advance(1000)
    assert [(e.kind, e.control, e.direction, e.steps) for e in gpio.taken()] == [
        ("turn", knob, direction, 1) for knob in KNOBS for direction in (1, -1)]
    for control in BUTTONS:
        gpio.press(control)
        assert gpio.taken() == []
        gpio.release(control)
        assert [(e.kind, e.control) for e in gpio.taken()] == [("tap", control)]
        gpio.clock.advance(1000)


def test_gpio_attaches__sets_22_callbacks_and_nothing_else(make_gpio):
    board = make_board()
    before = {attr: dict(vars(getattr(board, attr))) for attr in ALL_ATTRS}
    make_gpio(board=board)
    assert set(vars(board)) == set(ALL_ATTRS)
    set_count = 0
    for control, attr in BUTTON_ATTRS.items():
        device = getattr(board, attr)
        added = {k: v for k, v in vars(device).items() if k not in before[attr]}
        assert set(added) == set(BUTTON_HANDLERS), control
        assert all(callable(v) for v in added.values())
        assert {k: v for k, v in vars(device).items() if k in before[attr]} == before[attr]
        set_count += len(added)
    for knob, attr in KNOB_ATTRS.items():
        device = getattr(board, attr)
        added = {k: v for k, v in vars(device).items() if k not in before[attr]}
        assert set(added) == set(KNOB_HANDLERS), knob
        assert all(callable(v) for v in added.values())
        assert {k: v for k, v in vars(device).items() if k in before[attr]} == before[attr]
        set_count += len(added)
    assert set_count == 22


def test_gpio_attaches__the_handlers_are_all_different(make_gpio):
    handlers = make_gpio().handlers()
    assert len(handlers) == 22
    assert len({id(h) for h in handlers}) == 22


@pytest.mark.parametrize("missing", ALL_ATTRS)
def test_gpio_attaches__a_board_missing_a_device_is_left_unchanged(missing):
    board = make_board()
    delattr(board, missing)
    before = {attr: dict(vars(getattr(board, attr))) for attr in ALL_ATTRS if attr != missing}
    with pytest.raises(AttributeError):
        GpioInput(board, lambda control: None, lambda: "A")
    assert {attr: dict(vars(getattr(board, attr))) for attr in before} == before
    assert tick_threads() == []


def test_gpio_attaches__a_board_with_no_knobs_is_left_unchanged():
    board = make_board()
    for attr in KNOB_ATTRS.values():
        delattr(board, attr)
    before = {attr: dict(vars(getattr(board, attr))) for attr in BUTTON_ATTRS.values()}
    with pytest.raises(AttributeError):
        GpioInput(board, lambda control: None, lambda: "A")
    assert {attr: dict(vars(getattr(board, attr))) for attr in before} == before


# --- handler_signatures -------------------------------------------------------------------


def test_handler_signatures__gpiozeros_check_accepts_all_22_handlers(make_gpio):
    gpio = make_gpio()
    device = gpio.button("ffwd")
    for handler in gpio.handlers():
        assert gpiozero_check(handler, device) is handler  # takes no argument, so gpiozero keeps it as it is


def test_handler_signatures__the_bound_method_of_a_guard_is_accepted_and_gets_the_button():
    got = []
    guard = PressGuard(got.append, clock=FakeClock())
    device = object()
    assert inspect.ismethod(guard.pressed)
    gpiozero_check(guard.pressed, device)()  # gpiozero wraps it so it is called with the device
    assert got == [device]


def test_handler_signatures__a_handler_with_two_required_arguments_is_refused():
    def two(a, b):
        pass

    with pytest.raises(ValueError):
        gpiozero_check(two, object())


def test_handler_signatures__an_object_with_call_is_refused():
    class WithCall:
        def __call__(self, button):
            pass

    with pytest.raises(AttributeError):
        gpiozero_check(WithCall(), object())
    assert not callable(PressGuard(lambda button: None))  # so the guard itself cannot be assigned either


# --- gpio_posts ---------------------------------------------------------------------------


def test_gpio_posts__a_press_and_release_put_the_right_events_in_order(make_gpio):
    gpio = make_gpio(holds=("ffwd",))
    assert isinstance(gpio.input.events, queue.Queue) and gpio.input.events.maxsize == 0
    gpio.clock.set(0)
    gpio.press("stop")  # no hold: a press at once
    gpio.clock.set(100)
    gpio.press("ffwd")  # a hold: nothing yet
    gpio.clock.set(400)
    gpio.release("ffwd")  # after the bar began: the cancel comes before the tap
    gpio.clock.set(500)
    gpio.release("stop")
    gpio.turn("year", 1)
    # A tick between the two changes of the clock may add a hold_progress; the rest is exact.
    assert [e for e in gpio.taken() if e.kind != "hold_progress"] == [
        InputEvent("press", "stop", at(0), "A"),
        InputEvent("hold_cancel", "ffwd", at(400), "A", "HOLD: FFWD"),
        InputEvent("tap", "ffwd", at(400), "A", "HOLD: FFWD"),
        InputEvent("turn", "year", at(500), "A", direction=1, steps=1),
    ]


def test_gpio_posts__a_hold_comes_from_the_tick_thread_with_the_clocks_time(make_gpio):
    gpio = make_gpio()
    gpio.clock.set(0)
    gpio.press("select")
    gpio.clock.set(800)
    events = gpio.wait_for("hold", "select")
    assert (events[-1].t, events[-1].label, events[-1].screen) == (at(800), "HOLD: SELECT", "A")
    assert {e.kind for e in events} <= {"hold_progress", "hold"}
    gpio.release("select")
    assert [e for e in gpio.taken() if e.kind != "hold_progress"] == []  # a release after the hold gives nothing


# --- gpio_never_blocks --------------------------------------------------------------------


def test_gpio_never_blocks__every_callback_ends_while_the_tick_thread_waits(make_gpio, monkeypatch):
    # A wait that does not end by itself during the test, so the thread is inside it for all the callbacks.
    monkeypatch.setattr(ui_input, "TICK_SECONDS", 3600.0)
    gpio = make_gpio()
    in_wait = threading.Event()
    condition = gpio.input._cond
    real_wait = condition.wait

    def spy(timeout=None):
        if timeout is not None:  # the wait between ticks; the idle wait has no limit
            in_wait.set()
        return real_wait(timeout)

    condition.wait = spy
    gpio.press("ffwd")
    assert in_wait.wait(LIMIT), f"the tick thread never reached its wait within {LIMIT} s"
    assert len(tick_threads()) == 1
    threads = [threading.Thread(target=handler, daemon=True) for handler in gpio.handlers()]
    for thread in threads:
        thread.start()
    end = time.monotonic() + LIMIT
    for thread in threads:
        thread.join(max(0.0, end - time.monotonic()))
    assert [t for t in threads if t.is_alive()] == []
    assert len(threads) == 22


def test_gpio_never_blocks__input_py_has_no_sleep():
    found = []
    for node in ast.walk(ast.parse(INPUT_PY.read_text())):
        if isinstance(node, ast.Name) and node.id == "sleep":
            found.append(("name", node.lineno))
        elif isinstance(node, ast.Attribute) and node.attr == "sleep":
            found.append(("attribute", node.lineno))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if any("sleep" in (a.name.split(".")[-1], a.asname) for a in node.names):
                found.append(("import", node.lineno))
            if getattr(node, "module", None) and node.module.split(".")[-1] == "sleep":
                found.append(("import", node.lineno))
    assert found == []


# --- tick_thread_runs_only_while_down -----------------------------------------------------


def test_tick_thread_runs_only_while_down__none_before_a_press_none_early_none_after_the_release(make_gpio):
    gpio = make_gpio()
    spy = TickSpy(gpio.input._model)
    assert tick_threads() == []  # no thread before the first press
    gpio.press("ffwd")
    # Other buttons go down and up all the time during the hold. A press must not bring a tick early.
    others = ("stop", "play_pause", "rewind", "select")
    end = time.monotonic() + LIMIT
    i = 0
    while not spy.enough.is_set():
        assert time.monotonic() < end, "the tick thread made no ticks"
        control = others[i % len(others)]
        i += 1
        gpio.clock.advance(200)
        gpio.press(control)
        gpio.release(control)
        time.sleep(0.001)
    gpio.release("ffwd")
    calls = list(spy.calls)
    threading.Event().wait(0.3)  # long enough for any tick that should not come: the thread waits 50 ms
    assert len(spy.calls) == len(calls)
    assert all(down for _, down in calls)
    gaps = [b[0] - a[0] for a, b in zip(calls, calls[1:])]
    assert gaps and min(gaps) >= 0.045  # 5 ms allowed for rounding; never an upper limit
    assert len(tick_threads()) == 1  # it waits for the next press


# --- tick_thread_restarts -----------------------------------------------------------------


def test_tick_thread_restarts__a_hold_fires_after_many_quick_presses_and_an_idle_wait(make_gpio):
    gpio = make_gpio()
    for _ in range(300):
        gpio.press("select")
        gpio.release("select")
        gpio.clock.advance(200)
    threading.Event().wait(0.5)  # nothing is down, so the thread waits for a notify
    gpio.taken()
    gpio.press("ffwd")
    gpio.clock.advance(800)
    gpio.wait_for("hold", "ffwd")
    assert len(tick_threads()) == 1


def test_tick_thread_restarts__a_tick_that_raises_is_logged_and_a_later_tick_gives_the_hold(make_gpio, caplog):
    gpio = make_gpio()
    TickSpy(gpio.input._model, raise_first=True)
    gpio.press("ffwd")
    gpio.clock.advance(800)
    gpio.wait_for("hold", "ffwd")
    errors = logged_errors(caplog)
    assert errors and errors[0].exc_info[0] is RuntimeError
    assert len(tick_threads()) == 1


# --- gpio_close ---------------------------------------------------------------------------


def test_gpio_close__the_thread_ends_the_callbacks_are_none_and_an_old_callback_does_nothing(make_gpio):
    gpio = make_gpio(holds=())
    gpio.press("ffwd")  # held at close: the thread is in its wait between ticks
    [thread] = tick_threads()
    old = gpio.handlers()
    gpio.taken()
    close_within_limit(gpio.input)
    thread.join(LIMIT)
    assert not thread.is_alive()
    assert all(getattr(gpio.button(c), h) is None for c in BUTTONS for h in BUTTON_HANDLERS)
    assert all(getattr(gpio.knob(k), h) is None for k in KNOBS for h in KNOB_HANDLERS)
    gpio.clock.advance(1000)
    for handler in old:
        handler()
    assert gpio.taken() == []
    assert tick_threads() == []
    close_within_limit(gpio.input)  # a second close is safe


def test_gpio_close__without_any_press_there_is_no_thread_and_a_second_close_is_safe(make_gpio):
    gpio = make_gpio()
    close_within_limit(gpio.input)
    close_within_limit(gpio.input)
    assert tick_threads() == []
    assert all(getattr(gpio.button(c), h) is None for c in BUTTONS for h in BUTTON_HANDLERS)


def test_gpio_close__does_not_hold_the_lock_while_it_joins(make_gpio):
    gpio = make_gpio()
    gpio.press("ffwd")
    [thread] = tick_threads()
    close_within_limit(gpio.input)
    # The thread needs the lock to leave its wait, so a close that held the lock would only return after
    # its 1 s join ran out, and the thread would still be alive here.
    assert not thread.is_alive()


# --- press_guard --------------------------------------------------------------------------


def test_press_guard__passes_the_first_press_and_each_one_over_120_ms_after_the_last_passed():
    clock = FakeClock()
    got = []
    guard = PressGuard(lambda button: got.append((round((clock.now - T0) * 1000), button)), clock=clock)
    for ms in (0, 6, 120, 121, 200, 242):
        clock.set(ms)
        guard.pressed("B")
    assert got == [(0, "B"), (121, "B"), (242, "B")]


def test_press_guard__a_dropped_press_does_not_restart_the_120_ms():
    clock = FakeClock()
    got = []
    guard = PressGuard(got.append, clock=clock)
    for ms, button in ((0, 1), (100, 2), (130, 3)):
        clock.set(ms)
        guard.pressed(button)
    assert got == [1, 3]  # 130 is 130 ms after the press that passed, though only 30 after the dropped one


def test_press_guard__each_guard_serves_one_button():
    clock = FakeClock()
    got = []
    a, b = PressGuard(got.append, clock=clock), PressGuard(got.append, clock=clock)
    a.pressed("A")
    b.pressed("B")
    a.pressed("A2")
    assert got == ["A", "B"]


def test_press_guard__the_time_is_recorded_before_the_handler_and_an_error_is_passed_on():
    clock = FakeClock()

    def broken(button):
        raise RuntimeError("handler")

    guard = PressGuard(broken, clock=clock)
    with pytest.raises(RuntimeError):
        guard.pressed("B")
    clock.set(50)
    got = []
    guard._handler = got.append
    guard.pressed("B")
    assert got == []  # the press that failed still counts as passed
    clock.set(121)
    guard.pressed("B")
    assert got == ["B"]


def test_press_guard__the_default_clock_is_the_monotonic_clock():
    assert inspect.signature(PressGuard).parameters["clock"].default is time.monotonic


def test_gpio_posts__the_default_clock_is_the_monotonic_clock():
    assert inspect.signature(GpioInput).parameters["clock"].default is time.monotonic


# --- one_press_one_skip (PressGuard and GpioInput) ----------------------------------------


def test_one_press_one_skip__a_guard_passes_one_of_the_presses_at_0_and_6_ms():
    clock = FakeClock()
    skips = []
    guard = PressGuard(lambda button: skips.append(button), clock=clock)
    for ms in (0, 6):
        clock.set(ms)
        guard.pressed("ffwd")
    assert skips == ["ffwd"]


def test_one_press_one_skip__gpio_gives_one_tap_for_press_0_release_4_press_6_release_86(make_gpio):
    gpio = make_gpio()
    for ms, action in ((0, gpio.press), (4, gpio.release), (6, gpio.press), (86, gpio.release)):
        gpio.clock.set(ms)
        action("ffwd")
    assert gpio.taken() == [InputEvent("tap", "ffwd", at(4), "A", "HOLD: FFWD")]


# --- app_callback_raises ------------------------------------------------------------------


def test_app_callback_raises__hold_label_gives_a_press_with_no_hold_and_the_next_press_works(make_gpio, caplog):
    gpio = make_gpio()
    gpio.fail.add("label")
    gpio.press("ffwd")  # nothing reaches the caller
    assert [(e.kind, e.label) for e in gpio.taken()] == [("press", None)]
    assert len(logged_errors(caplog)) == 1 and "hold_label" in logged_errors(caplog)[0].getMessage()
    assert logged_errors(caplog)[0].exc_info[0] is RuntimeError
    gpio.release("ffwd")
    assert gpio.taken() == []
    gpio.fail.clear()
    gpio.clock.advance(1000)
    gpio.press("ffwd")
    gpio.release("ffwd")
    assert [(e.kind, e.label) for e in gpio.taken()] == [("tap", "HOLD: FFWD")]


def test_app_callback_raises__current_screen_at_both_ends_gives_a_tap_with_the_token_none(make_gpio, caplog):
    gpio = make_gpio()
    gpio.fail.add("screen")
    gpio.press("select")
    gpio.release("select")
    assert [(e.kind, e.screen) for e in gpio.taken()] == [("tap", None)]
    assert len(logged_errors(caplog)) == 2 and "current_screen" in logged_errors(caplog)[0].getMessage()
    gpio.fail.clear()
    gpio.clock.advance(1000)
    gpio.press("select")
    gpio.release("select")
    assert [(e.kind, e.screen) for e in gpio.taken()] == [("tap", "A")]


@pytest.mark.parametrize("fails_at", ["press", "release"])
def test_app_callback_raises__current_screen_at_one_end_only_gives_no_tap(make_gpio, caplog, fails_at):
    gpio = make_gpio()
    if fails_at == "press":
        gpio.fail.add("screen")
    gpio.press("select")
    gpio.fail.symmetric_difference_update({"screen"})
    gpio.release("select")
    assert gpio.taken() == []  # the tokens differ, so the press is taken as swallowed
    assert len(logged_errors(caplog)) == 1
    gpio.fail.clear()
    gpio.clock.advance(1000)
    gpio.press("select")
    gpio.release("select")
    assert [(e.kind, e.screen) for e in gpio.taken()] == [("tap", "A")]


def test_app_callback_raises__current_screen_at_a_step_gives_a_turn_with_the_token_none(make_gpio, caplog):
    gpio = make_gpio()
    gpio.fail.add("screen")
    gpio.turn("month", 1)
    assert [(e.kind, e.screen) for e in gpio.taken()] == [("turn", None)]
    assert len(logged_errors(caplog)) == 1
    gpio.fail.clear()
    gpio.clock.advance(1000)
    gpio.turn("month", 1)
    assert [(e.kind, e.screen) for e in gpio.taken()] == [("turn", "A")]


# --- the classic UI: bounce time and wiring ------------------------------------------------

LIVEMUSIC_PY = ROOT / "timemachine" / "livemusic.py"
OLD_BUTTON_ARGUMENTS = {  # what setup_buttons passed before the debounce, per button attribute
    "m_button": {},
    "d_button": {"hold_time": 0.3, "hold_repeat": False},
    "y_button": {"hold_time": 0.5},
    "rewind": {},
    "ffwd": {},
    "play_pause": {},
    "select": {"hold_time": 2, "hold_repeat": True},
    "stop": {},
}
PRESS_HANDLERS = {  # button attribute -> the classic handler its press runs
    "play_pause": "play_pause_button",
    "select": "select_button",
    "ffwd": "ffwd_button",
    "rewind": "rewind_button",
    "stop": "stop_button",
    "m_button": "month_button",
    "d_button": "day_button",
    "y_button": "year_button",
}
HOLD_HANDLERS = {  # button attribute -> the classic handler its hold runs; the Month hold is gone
    "play_pause": "play_pause_button_longpress",
    "select": "select_button_longpress",
    "ffwd": "ffwd_button_longpress",
    "rewind": "rewind_button_longpress",
    "stop": "stop_button_longpress",
    "d_button": "day_button_longpress",
    "y_button": "year_button_longpress",
}


def livemusic_tree():
    return ast.parse(LIVEMUSIC_PY.read_text())


def tmb_assignments(handler):
    """{button attribute: assigned value} for every `TMB.<button>.<handler> = value` in livemusic.py.

    A list per button, so a duplicate shows. livemusic.py cannot be imported, so it is read as source.
    """
    found = {}
    for node in ast.walk(livemusic_tree()):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if (
            isinstance(target, ast.Attribute)
            and target.attr == handler
            and isinstance(target.value, ast.Attribute)
            and isinstance(target.value.value, ast.Name)
            and target.value.value.id == "TMB"
        ):
            found.setdefault(target.value.attr, []).append(node.value)
    return found


def dump_of(source):
    return ast.dump(ast.parse(source, mode="eval").body)


def test_bounce_time_on_every_button__all_eight_have_0_03_and_their_old_arguments():
    board = types.SimpleNamespace()
    controls.Time_Machine_Board.setup_buttons(board)
    assert set(vars(board)) == set(OLD_BUTTON_ARGUMENTS)
    for attr, old in OLD_BUTTON_ARGUMENTS.items():
        assert getattr(board, attr).kwargs == {"bounce_time": 0.03, **old}, attr


def test_classic_wiring__each_press_goes_through_its_own_guard_around_its_own_handler():
    assigned = tmb_assignments("when_pressed")
    assert set(assigned) == set(PRESS_HANDLERS)
    for attr, handler in PRESS_HANDLERS.items():
        assert len(assigned[attr]) == 1, attr
        expected = dump_of(f"PressGuard(lambda button: {handler}(button, state)).pressed")
        assert ast.dump(assigned[attr][0]) == expected, attr


def test_classic_wiring__livemusic_imports_the_guard_from_the_input_module():
    imports = [
        n
        for n in livemusic_tree().body
        if isinstance(n, ast.ImportFrom) and n.module == "timemachine.ui.input"
    ]
    assert [[a.name for a in n.names] for n in imports] == [["PressGuard"]]
    assert imports[0].names[0].asname is None
    assert imports[0].level == 0


def test_classic_wiring__nothing_else_is_connected_to_the_new_module():
    tree = livemusic_tree()
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not names & {"InputModel", "GpioInput", "InputEvent"}
    sources = [
        ROOT / "timemachine" / "controls.py",
        ROOT / "timemachine" / "ui" / "__init__.py",
    ]
    assert all("ui.input" not in p.read_text() for p in sources)


def test_month_hold_removed__no_month_hold_is_connected_and_its_handler_is_still_defined():
    held = tmb_assignments("when_held")
    assert "m_button" not in held
    functions = {n.name for n in livemusic_tree().body if isinstance(n, ast.FunctionDef)}
    assert "month_button_longpress" in functions


def test_month_hold_removed__the_other_seven_holds_remain_unchanged():
    held = tmb_assignments("when_held")
    assert set(held) == set(HOLD_HANDLERS)
    for attr, handler in HOLD_HANDLERS.items():
        assert len(held[attr]) == 1, attr
        assert ast.dump(held[attr][0]) == dump_of(f"lambda button: {handler}(button, state)"), attr


# --- docs/UI.md: the input model section ------------------------------------------------------

UI_DOC = ROOT / "docs" / "UI.md"
EVENT_KINDS = ("press", "tap", "hold", "repeat", "hold_progress", "hold_cancel", "turn")
DOC_TIMINGS = ("30 ms", "120 ms", "0.25 s", "0.7 s", "0.5 s", "150 ms", "60 ms")


def input_model_section():
    """The text of the "Input model" section only, up to the next top-level heading."""
    match = re.search(r"^## Input model\n(.*?)(?=^## |\Z)", UI_DOC.read_text(), flags=re.DOTALL | re.MULTILINE)
    assert match, "docs/UI.md has no 'Input model' section"
    return match.group(1)


def test_docs_input_model__section_names_all_seven_kinds():
    section = input_model_section()
    for kind in EVENT_KINDS:
        assert f"| `{kind}` |" in section, kind


def test_docs_input_model__layout_table_marks_input_py_as_existing():
    rows = [line for line in UI_DOC.read_text().splitlines() if line.startswith("| `input.py` |")]
    assert len(rows) == 1
    assert rows[0].rstrip().endswith("| exists |")


def test_docs_input_model__section_lists_the_seven_timings():
    section = input_model_section()
    for timing in DOC_TIMINGS:
        assert f"| {timing} |" in section, timing


def test_docs_input_model__page_keeps_one_python_block_and_the_section_has_none():
    assert len(re.findall(r"^```python$", UI_DOC.read_text(), flags=re.MULTILINE)) == 1
    assert "```" not in input_model_section()
