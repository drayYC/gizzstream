"""Turns raw button and knob events into the events of the redesigned UI (GZ-D-017, GZ-D-018).

InputModel is pure: it is fed times and returns events, so it has no thread, clock, sleep or hardware.
The events are press, tap, hold, repeat, hold_progress, hold_cancel and turn. The rules it follows are
R2 to R4, R6 to R8 and R11 of the input model.

GpioInput connects the model to a board and puts the events on a queue (R1). A gpiozero callback takes one
lock, reads the clock, calls the model, posts the events and returns. One daemon thread ticks the model
every 50 ms, only while a control is down. Nothing here waits on the GPIO callback thread or touches the
player.

PressGuard drops a second press of one button within 120 ms (R8). The classic UI uses it on its own.

Standard library only, so importing this module stays cheap at start-up. It starts no thread.
"""
import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

# Seconds.
BOUNCE_SECONDS = 0.03  # R8, hardware; controls.py writes the number itself
PRESS_GUARD_SECONDS = 0.12  # R8
BAR_SECONDS = 0.25  # R4
HOLD_SECONDS = 0.7  # R3
REPEAT_SECONDS = 0.5  # R2
KNOB_GUARD_SECONDS = 0.15  # R6
REVERSE_SECONDS = 0.06  # R7
TICK_SECONDS = 0.05  # 20 Hz, the screen's frame rate

# Floating point puts 10.7 - 10.0 slightly under 0.7, so every window allows this much.
_EPSILON = 1e-6

BUTTONS = ("select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year")
KNOBS = ("month", "day", "year")
REPEATING = ("ffwd", "rewind")


@dataclass(frozen=True)
class InputEvent:
    """One semantic event.

    kind       press, tap, hold, repeat, hold_progress, hold_cancel or turn.
    control    a name from BUTTONS, or for turn from KNOBS.
    t          time of the call that produced the event.
    screen     the token from press-down. For a plain turn, the token when the step arrived. For an
               undo turn, the token of the press that caused it.
    label      the hold policy's label for that press; None on press and turn.
    progress   0 to 1 on hold_progress (R4), otherwise None.
    direction  +1 (clockwise) or -1 on turn, otherwise 0.
    steps      detents in a turn: 1, or the total of an undo. Otherwise 0.
    undo       True only on the turn that reverses steps (R6).
    """

    kind: str
    control: str
    t: float
    screen: Any
    label: Optional[str] = None
    progress: Optional[float] = None
    direction: int = 0
    steps: int = 0
    undo: bool = False


class _Press:
    """An accepted press that is still held."""

    __slots__ = ("t", "screen", "label", "fired", "repeat_ref")

    def __init__(self, t, screen, label):
        self.t = t
        self.screen = screen
        self.label = label
        self.fired = False
        self.repeat_ref = None  # time of the hold, then of each repeat


class _Knob:
    """What the model remembers about one knob and its button."""

    __slots__ = ("sent", "last", "dropped", "down", "up_t")

    def __init__(self):
        self.sent = []  # (t, direction) of the turns returned, for the undo (R6)
        self.last = None  # (t, direction) of the last accepted step (R7)
        self.dropped = 0  # direction of a step just dropped as a reversal; 0 if none
        self.down = False  # the contact itself, so an ignored press counts (R6)
        self.up_t = None  # time of the last release, or None


class InputModel:
    """The input rules of R2 to R4, R6 to R8 and R11 as a model fed with times.

    `hold_label(control)` returns the label of the hold on the current screen, or None when the control
    has none (R2, R4). `current_screen()` returns any value that compares with ==; a press whose token
    changed before release gives no tap (R11). Both are called only where listed below, so an app can
    count on it:

    - hold_label: once at each accepted press.
    - current_screen: once at each accepted press, once at each accepted step, and once at a release
      that can still give a tap. Never from an ignored press, an ignored or dropped step, a tick, or
      any other release.

    Times are seconds on one clock and never go backwards. Every window includes its edge and allows
    one microsecond for rounding. The model does not catch exceptions from the two callbacks.
    An unknown control or knob raises KeyError; a step direction other than 1 or -1 raises ValueError.
    """

    def __init__(self, hold_label: Callable[[str], Optional[str]], current_screen: Callable[[], Any]):
        self._hold_label = hold_label
        self._current_screen = current_screen
        self._held = {}  # control -> _Press, in the order the presses were accepted
        self._accepted_t = {}  # control -> time of the last accepted press (R8)
        self._knobs = {name: _Knob() for name in KNOBS}

    @property
    def any_down(self):
        """True while an accepted press is held."""
        return bool(self._held)

    def press(self, control, t):
        """A control went down. Returns events: a press now, or nothing yet if it has a hold."""
        if control not in BUTTONS:
            raise KeyError(control)
        knob = self._knobs.get(control)
        if knob is not None:
            knob.down = True  # the contact is down whether or not the press is accepted (R6)
        last = self._accepted_t.get(control)
        if last is not None and t - last <= PRESS_GUARD_SECONDS + _EPSILON:
            return []  # R8; it does not restart the 120 ms
        self._accepted_t[control] = t
        screen = self._current_screen()
        label = self._hold_label(control)
        # A press whose release was lost is replaced, and goes to the back of the order.
        self._held.pop(control, None)
        self._held[control] = _Press(t, screen, label)
        events = []
        if knob is not None:
            events = self._undo(control, knob, t, screen)
        if label is None:
            events.append(InputEvent("press", control, t, screen))  # R2
        return events

    def release(self, control, t):
        """A control went up. Returns a tap, or what a hold that was not yet reported needs."""
        if control not in BUTTONS:
            raise KeyError(control)
        knob = self._knobs.get(control)
        if knob is not None:
            knob.down = False
            knob.up_t = t
        press = self._held.pop(control, None)
        if press is None or press.label is None or press.fired:
            return []
        elapsed = t - press.t
        if elapsed >= HOLD_SECONDS - _EPSILON:
            # A late thread must not turn a hold into a tap (R2, R3).
            return [InputEvent("hold", control, t, press.screen, press.label)]
        if self._current_screen() != press.screen:
            return []  # R11
        events = []
        if elapsed >= BAR_SECONDS - _EPSILON:
            events.append(InputEvent("hold_cancel", control, t, press.screen, press.label))
        events.append(InputEvent("tap", control, t, press.screen, press.label))
        return events

    def step(self, knob, direction, t):
        """A knob moved one detent. Returns one turn, or nothing if R6 or R7 drops it."""
        if knob not in KNOBS:
            raise KeyError(knob)
        if direction not in (1, -1):
            raise ValueError(direction)
        state = self._knobs[knob]
        if state.down or (state.up_t is not None and t - state.up_t <= KNOB_GUARD_SECONDS + _EPSILON):
            return []  # R6; an ignored step leaves no trace
        last = state.last
        if last is not None and direction == -last[1] and state.dropped != direction \
                and t - last[0] <= REVERSE_SECONDS + _EPSILON:
            state.dropped = direction  # R7: the next step this way is accepted whatever its timing
            return []
        state.dropped = 0
        state.last = (t, direction)
        # Only the last 150 ms can be undone, so older steps are dropped to keep the list short.
        state.sent = [s for s in state.sent if t - s[0] <= KNOB_GUARD_SECONDS + _EPSILON]
        state.sent.append((t, direction))
        return [InputEvent("turn", knob, t, self._current_screen(), direction=direction, steps=1)]

    def tick(self, t):
        """Time passed. Returns the bar, hold and repeat events of every held control, oldest press first."""
        events = []
        for control, press in self._held.items():
            if press.label is None:
                continue
            elapsed = t - press.t
            if not press.fired:
                if elapsed >= HOLD_SECONDS - _EPSILON:
                    press.fired = True
                    press.repeat_ref = t
                    events.append(InputEvent("hold_progress", control, t, press.screen, press.label, 1.0))
                    events.append(InputEvent("hold", control, t, press.screen, press.label))
                elif elapsed >= BAR_SECONDS - _EPSILON:
                    progress = min(1.0, max(0.0, (elapsed - BAR_SECONDS) / (HOLD_SECONDS - BAR_SECONDS)))
                    events.append(InputEvent("hold_progress", control, t, press.screen, press.label, progress))
            elif control in REPEATING and t - press.repeat_ref >= REPEAT_SECONDS - _EPSILON:
                # At most one per tick, timed from the last one: a late tick never sends a burst (R2).
                press.repeat_ref = t
                events.append(InputEvent("repeat", control, t, press.screen, press.label))
        return events

    def _undo(self, control, knob, t, screen):
        """The knob's press is accepted: reverse the steps it may have caused, and forget them (R6)."""
        total = sum(d for st, d in knob.sent if t - st <= KNOB_GUARD_SECONDS + _EPSILON)
        knob.sent = []
        knob.last = None
        knob.dropped = 0
        if total == 0:
            return []
        return [InputEvent("turn", control, t, screen, direction=-1 if total > 0 else 1, steps=abs(total), undo=True)]


# The attribute of the board that holds each control. The knobs are rotary encoders, the rest buttons.
_BUTTON_ATTRS = {"select": "select", "play_pause": "play_pause", "stop": "stop", "ffwd": "ffwd",
                 "rewind": "rewind", "month": "m_button", "day": "d_button", "year": "y_button"}
_KNOB_ATTRS = {"month": "m", "day": "d", "year": "y"}


class PressGuard:
    """Passes a button's press to `handler(button)` unless it comes within 120 ms of the last one passed (R8).

    The first press passes, and so does each press more than 120 ms after the last one that passed. A
    dropped press does not restart the 120 ms. The time is recorded before the handler runs, and an
    exception from the handler is passed on. One guard serves one button.

    Assign the bound method `guard.pressed`, not the guard: gpiozero refuses an object that has __call__.

    This does not cover a release bounce more than 120 ms after the press-down. There the contact opens
    and closes again, which looks like a new press. The 30 ms hardware debounce covers that case.
    """

    def __init__(self, handler: Callable[[Any], Any], clock: Callable[[], float] = time.monotonic):
        self._handler = handler
        self._clock = clock
        self._last = None  # time of the last press that passed

    def pressed(self, button):
        now = self._clock()
        if self._last is not None and now - self._last <= PRESS_GUARD_SECONDS + _EPSILON:
            return
        self._last = now
        self._handler(button)


class GpioInput:
    """Connects an InputModel to a board and puts its events on `events`, a queue.Queue without a limit.

    `board` is a Time_Machine_Board on which setup_knobs and setup_buttons have run. All eleven devices
    are looked up first, so a board without knobs raises AttributeError and is left unchanged. It then
    sets when_pressed and when_released on the eight buttons and the two rotation handlers on the three
    knobs, and nothing else. A classic when_pressed on the same buttons is replaced, and a classic
    when_held must not be connected beside it.

    A callback takes the one lock, reads `clock`, calls the model, posts the events and returns (R1). One
    daemon thread named ui-input-tick ticks the model every 50 ms while a control is down, under the same
    lock. It is created at the first accepted press and kept until close().

    `hold_label` and `current_screen` are the model's callbacks. They run under the lock, on the gpiozero
    or tick thread's time, so they must be quick, must not wait, and must not call GpioInput. If one
    raises, the error is logged and the result is None: no hold, or the token None. Nothing reaches
    gpiozero's thread.

    The queue is read by the app's main loop. close() must not be called from an app callback.
    """

    def __init__(self, board, hold_label: Callable[[str], Optional[str]], current_screen: Callable[[], Any],
                 clock: Callable[[], float] = time.monotonic):
        self.events = queue.Queue()
        self._hold_label = hold_label
        self._current_screen = current_screen
        self._clock = clock
        self._model = InputModel(self._label, self._screen)
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)  # the tick thread waits on it, under the same lock
        self._closed = False
        self._thread = None
        self._attached = []  # (device, attribute) of every callback set, for close()
        # Look up every device before setting anything, so a missing one leaves the board unchanged.
        buttons = [(control, getattr(board, _BUTTON_ATTRS[control])) for control in BUTTONS]
        knobs = [(knob, getattr(board, _KNOB_ATTRS[knob])) for knob in KNOBS]
        for control, device in buttons:
            self._attach(device, "when_pressed", self._on_press, control)
            self._attach(device, "when_released", self._on_release, control)
        for knob, device in knobs:
            self._attach(device, "when_rotated_clockwise", self._on_step, knob, 1)
            self._attach(device, "when_rotated_counter_clockwise", self._on_step, knob, -1)

    def close(self):
        """Detaches every callback and ends the tick thread. Safe to call twice."""
        with self._cond:
            if self._closed:
                return
            self._closed = True
            self._cond.notify_all()
            thread = self._thread
            attached, self._attached = self._attached, []
        for device, attribute in attached:
            setattr(device, attribute, None)
        if thread is not None:
            thread.join(1.0)  # not under the lock: the thread needs it to finish

    def _attach(self, device, attribute, callback, *args):
        # gpiozero refuses an object with __call__ and reads a plain function's arguments, so each
        # handler is a function with none. Making it here gives each one its own `args`.
        def handler():
            callback(*args)

        setattr(device, attribute, handler)
        self._attached.append((device, attribute))

    def _label(self, control):
        try:
            return self._hold_label(control)
        except Exception:
            logger.exception("hold_label failed for %s; the press has no hold", control)
            return None

    def _screen(self):
        try:
            return self._current_screen()
        except Exception:
            logger.exception("current_screen failed; the token is None")
            return None

    def _post(self, events):
        for event in events:
            self.events.put(event)

    def _on_press(self, control):
        with self._cond:
            if self._closed:
                return
            self._post(self._model.press(control, self._clock()))
            if self._model.any_down:
                if self._thread is None:
                    self._thread = threading.Thread(target=self._run, name="ui-input-tick", daemon=True)
                    self._thread.start()
                self._cond.notify_all()  # a press is the only thing that ends the idle wait, besides close()

    def _on_release(self, control):
        with self._lock:
            if not self._closed:
                self._post(self._model.release(control, self._clock()))

    def _on_step(self, knob, direction):
        with self._lock:
            if not self._closed:
                self._post(self._model.step(knob, direction, self._clock()))

    def _run(self):
        """The tick thread. Holds the lock except while it waits."""
        with self._cond:
            while True:
                while not (self._closed or self._model.any_down):
                    self._cond.wait()
                if self._closed:
                    return
                self._wait_one_tick()
                # Checked again under the same hold as the tick, so none runs after the last release returned.
                if self._closed:
                    return
                if not self._model.any_down:
                    continue
                try:
                    self._post(self._model.tick(self._clock()))
                except Exception:
                    logger.exception("input tick failed; its events are lost")

    def _wait_one_tick(self):
        """Waits 50 ms, ending early only for close(). A press must not shorten it, or two ticks could come
        less than 50 ms apart; a plain wait(0.05) would return at the press, so it waits out the rest."""
        deadline = time.monotonic() + TICK_SECONDS
        while not self._closed:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            self._cond.wait(remaining)
