"""The renderer: one thread that draws, and in today's look also pushes.

In the paper look `push.PaperRenderer` runs this code on the same thread, and `ui-push` sends what it draws.

Other threads call `post()`, `hold()`, `release()`, `sleep()`, `wake()` and `stats()`; each takes one short
lock that guards an assignment, sets an event and returns. Nothing is drawn, pushed, logged or called back
under that lock. Everything else lives on the renderer thread, which is only `while not stopped: wait(step())`.
A test calls `step()` itself with a fake clock.

There is one slot each for the picture, the hold bar and the light (`sleep` or `wake`), so a new picture can
never lose a `sleep()` or a `wake()`, and they never lose a picture.

A picture to send is a Pillow picture, dithered on the way, or a finished RGB565 array (`Frame.packed`), whose
pixels are sent as they are.
"""
import collections
import functools
import logging
import threading
import time

import numpy as np
from PIL import Image

from timemachine.ui import anim, screens, viz
from timemachine.ui.display import HEIGHT, WIDTH, _unpack565, pack565

logger = logging.getLogger(__name__)

GRID_EPS = 1e-9  # a frame number is a floor: 0.15 s of 1/20 s frames must not land on frame 2 by rounding
GAP_ROWS = 4  # changed rows this close share one push
FADE_IN = 0.4  # seconds, after the first picture
WAKE_IN = 0.3  # seconds, after the picture of a wake
SLEEP_OUT = 0.6  # seconds, and then nothing is drawn
RESEND_EVERY = 1.0  # seconds between whole frames while the panel takes nothing
ERROR_PAUSE = 1.0  # seconds before the thread goes on after an error it did not expect
GREY = 0x2104  # RGB565 of a dark grey, for when not even the notice can be drawn
FADE_BLENDS = 3  # pictures of a crossfade: 1/4, 2/4 and 3/4 of the way to the new request's first frame
FADE_RATE = 20.0  # frames a second of a crossfade
HOLD_FILL = 0.45  # seconds the hold bar takes to fill, from hold()
BAR_BOX = (0, 0, WIDTH, 17)  # the hold bar: x, y, w, h

TIERS = (20, 15, 10)  # frames a second, fastest first
SLOW_DOWN = (None, 0.035, 0.055)  # an average cost above this moves down to that tier, also from further up
SPEED_UP = (None, 0.030, 0.050)  # at or below this for UP_AFTER seconds moves up from that tier: lower than the
#                                  limits for going down, or the speed would switch back and forth
WINDOW = 2.0  # seconds of running frames before the cost is judged
UP_AFTER = 5.0  # seconds of keeping up before the speed climbs
PAUSE = 0.5  # a longer gap between frames means the animation was not running: the window starts again
GUARD_FPS = 12  # a watched scene under this many pushed frames a second ...
GUARD_WINDOW = 5.0  # ... over this many seconds is called slow; with fps_cap below it, nobody asked for more


def _runs(rows):
    """Row numbers, ascending -> [first, last] pairs; rows less than GAP_ROWS apart share a pair."""
    runs = []
    for row in map(int, rows):
        if runs and row - runs[-1][1] < GAP_ROWS:
            runs[-1][1] = row
        else:
            runs.append([row, row])
    return runs


def _soonest(*delays):
    due = [d for d in delays if d is not None]
    return min(due) if due else None


def _unpacked(packed):
    """The picture of a finished RGB565 array, with the levels the panel shows."""
    return Image.fromarray(_unpack565(packed), "RGB")


def _kept(frame):
    """`frame`, and when it is a finished picture: its array checked and copied, its picture made only if asked for."""
    if frame.packed is None:
        return frame
    packed = _checked(frame.packed)
    return anim.Frame(functools.partial(_unpacked, packed), packed=packed)


def _checked(packed):
    """A finished picture's array, checked and copied: what drew it may draw the next one into the same array."""
    packed = np.asarray(packed)
    if packed.shape != (HEIGHT, WIDTH) or packed.dtype.kind != "u" or packed.dtype.itemsize != 2:
        raise ValueError(f"a packed frame of shape {packed.shape} and type {packed.dtype}")
    return packed.astype(">u2")


def _over(packed, base, barred):
    """`packed` with the pixels in which `barred` differs from `base`, its picture, dithered.

    Only those: a second dither of the rest would move some of its levels.
    """
    changed = (np.asarray(barred) != np.asarray(base)).any(axis=2)
    out = packed.copy()
    out[changed] = pack565(viz.to_panel(barred))[changed]
    return out


def _name(request):
    if request is None:
        return "the screen"
    return getattr(request, "name", type(request).__name__)


class _Tiers:
    """Which step of speed the Pi keeps up with, judged by what running frames cost.

    `down` and `up` hold one limit for each step, fastest first, as SLOW_DOWN and SPEED_UP do for TIERS.

    The tier belongs to the animation: `enter` names the one that begins, and an animation that comes back gets
    the tier it last held. The window starts again after a change, after a pause and on a new animation, so a
    short transition or one slow frame changes nothing. `add` returns (new index, average seconds) when a frame
    moves the tier, else None.
    """

    def __init__(self, down=SLOW_DOWN, up=SPEED_UP):
        self._down, self._up = down, up
        self.index = 0
        self._kind = None  # the animation whose cost the window judges
        self._held = {}  # name -> the index that animation held when another took over
        self.reset()

    def enter(self, name, moves_tier=True):
        """A request begins. A short transition (`moves_tier` False) runs at the tier in force and is no animation."""
        if not moves_tier or name == self._kind:
            return
        if self._kind is not None:
            self._held[self._kind] = self.index
        self._kind, self.index = name, self._held.get(name, 0)
        self.reset()

    def reset(self):
        self._samples = collections.deque()  # (end, cost) of the last UP_AFTER seconds
        self._start = self._end = None

    def add(self, started, ended, cost=None):
        """One frame. Its cost is the time it took, unless the caller knows better: draw and push may overlap."""
        if self._end is not None and started - self._end > PAUSE:
            self.reset()
        if self._start is None:
            self._start = started
        self._end = ended
        samples = self._samples
        samples.append((ended, ended - started if cost is None else cost))
        while samples[0][0] <= ended - UP_AFTER:
            samples.popleft()
        span = ended - self._start
        if span < WINDOW:
            return None
        recent = [cost for end, cost in samples if end > ended - WINDOW]
        average = sum(recent) / len(recent)
        # The slowest step whose limit is passed, so that one move can go down several
        wanted = next((i for i in range(len(self._down) - 1, 0, -1) if average > self._down[i]), self.index)
        if wanted > self.index:
            return self._move(wanted, average)
        if span >= UP_AFTER and self.index > 0:
            average = sum(cost for _, cost in samples) / len(samples)
            if average <= self._up[self.index]:
                return self._move(self.index - 1, average)
        return None

    def _move(self, index, average):
        self.index = index
        self.reset()
        return index, average


class _Guard:
    """Calls a watched scene slow once: GUARD_WINDOW seconds under GUARD_FPS pushed frames a second.

    A run names the scene it shows in `watch`; a new scene gets a new count and may be called slow again.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self._scene = self._start = None
        self._frames = 0
        self._called = False

    def add(self, scene, started, ended):
        """One pushed frame. The frames a second when this frame is the one that calls the scene slow, else None."""
        if scene is None:
            self.reset()
            return None
        if scene is not self._scene:
            self.reset()
            self._scene, self._start = scene, started
        if self._called:
            return None
        self._frames += 1
        if ended - self._start < GUARD_WINDOW:
            return None
        fps = self._frames / (ended - self._start)
        self._start, self._frames = ended, 0
        self._called = fps < GUARD_FPS
        return fps if self._called else None


class _Fade:
    """The blends of a crossfade: `old` and `new` are the last picture and the new request's first frame."""

    def __init__(self, old, new, t0):
        self.old, self.new, self.t0 = old, new, t0
        self.last = -1  # the last blend drawn
        self.due = t0

    def end(self):
        return self.t0 + FADE_BLENDS / FADE_RATE


class _Numbers:
    """What one animation cost: frames, the average and worst draw, push and wait time, the frames skipped and
    the frames pushed from bytes made ahead.

    A wait is the idle from the end of one push to the start of the next frame drawn. A skipped frame is a number
    the grid passed without drawing it, counted from the first frame drawn.
    """

    def __init__(self):
        self.frames = self.skipped = self.built = 0
        self.first = self.last = self.ended = 0.0
        self.number = -1  # of the last frame drawn
        self.draw = self.push = self.wait = 0.0  # sums, seconds
        self.draw_worst = self.push_worst = self.wait_worst = 0.0

    def add(self, started, draw, push, number=None, built=False):
        if not self.frames:
            self.first = started
        else:
            wait = max(0.0, started - self.ended)
            self.wait += wait
            self.wait_worst = max(self.wait_worst, wait)
            if number is not None:
                self.skipped += max(0, number - self.number - 1)
        if number is not None:
            self.number = number
        self.last = started
        self.ended = started + draw + push
        self.frames += 1
        self.built += bool(built)
        self.draw += draw
        self.push += push
        self.draw_worst = max(self.draw_worst, draw)
        self.push_worst = max(self.push_worst, push)

    def values(self, tier):
        frames, span = self.frames, self.last - self.first
        return {
            "frames": frames,
            "fps": (frames - 1) / span if frames > 1 and span > 0 else 0.0,
            "draw_avg_ms": 1000 * self.draw / frames,
            "draw_worst_ms": 1000 * self.draw_worst,
            "push_avg_ms": 1000 * self.push / frames,
            "push_worst_ms": 1000 * self.push_worst,
            "wait_avg_ms": 1000 * self.wait / max(1, frames - 1),
            "wait_worst_ms": 1000 * self.wait_worst,
            "skipped": self.skipped,
            "built": self.built,
            "tier": tier,
        }


class Renderer:
    # The speeds it draws at, fastest first, with `_Tiers`' limits for them, and the highest `fps_cap` it takes.
    # A subclass that sends on another thread has its own, and replaces the few methods where a picture's fate is
    # known: `_frame_out`, `_pushed`, `_panel_has_picture` and `_show_trouble`.
    STEPS, DOWN, UP, FASTEST = TIERS, SLOW_DOWN, SPEED_UP, 20

    def __init__(self, display, clock=time.monotonic, fps_cap=20, on_slow_scene=None, on_error=None, on_shown=None):
        self._display = display
        self._clock = clock
        self._fps_cap = min(self.FASTEST, max(1, fps_cap))
        self._on_slow_scene = on_slow_scene
        self._on_shown = on_shown
        self._on_error = on_error
        # Shared with other threads, under the lock
        self._lock = threading.Lock()
        self._wake = threading.Event()  # a post, a sleep or wake, or stop
        self._halt = threading.Event()  # stop: ends the pause after an error
        self._slot = None  # (request, knob, time of post) not yet taken
        self._light = None  # "sleep" or "wake", the newer of the two, not yet taken
        self._hold = None  # ("hold", text, time of hold()) or ("release",), the newer of the two, not yet taken
        self._stopped = False
        self._thread = None
        self._tiers = _Tiers(self.DOWN, self.UP)
        self._published = {"tier": self._fps(), "animations": {}}  # for stats()
        # The renderer thread only
        self._shared = {}  # what runs keep between requests
        self._request = None  # the request being shown, or the last one that was
        self._run = None  # its run, None once nothing is due
        self._t0 = 0.0  # when its frame 0 is due
        self._last = -1  # the last frame of the run that was drawn
        self._due_at = 0.0  # when the next frame may be drawn: on the grid of the tier, never earlier than its frame
        self._image = None  # the last frame's picture, without the hold bar, or the function that makes it
        self._packed = None  # the last frame's finished RGB565 array, when it came as one: `_image` is then made from it
        self._sent = None  # what the last push meant the panel to show: the picture with the bar if there is one; None: `_base()`
        self._bar = None  # (text, time of hold()) while a hold bar is up
        self._bar_fill = None  # the fill, in pixels, last pushed; None while the bar is not on the panel
        self._bar_rows = 0  # rows from the top that the bar last pushed covers: not every bar is as high
        self._bar_at = 0.0  # when the bar may be pushed again
        self._drawn = False  # a picture has reached the panel
        self._resend_at = None  # when to send the picture whole again: a push failed
        self._resend_push = None  # what sends it
        self._light_after = FADE_IN  # seconds of the fade up that waits for a picture, or None
        self._asleep = False
        self._dark_at = None  # when the fade out of sleep() is done and drawing stops
        self._held = None  # the newest request posted while asleep
        self._pending = None  # (request, frame of the run at which it takes over, what follows it or None): waits its turn
        self._follow = None  # the request that takes the place of `after` of the one running
        self._fade = None  # the crossfade in progress: the request's own run waits for its end
        self._first = None  # (run, frame 0, as made for the crossfade): drawn once, not again when the run starts
        self._told = False  # `on_shown` has been called for the request being shown
        self._guard = _Guard()
        self._current = None  # (name, _Numbers) of the animation on show
        self._values = {}  # name -> the numbers of its last run
        self._from_bytes = False  # the last whole-picture push went out as bytes made ahead

    # ------------------------------------------------------------------ any thread

    def start(self):
        with self._lock:
            if self._thread is not None or self._stopped:
                return
            # Started under the lock, and kept only once it runs: a stop() never finds a thread it cannot join
            thread = threading.Thread(target=self._loop, name="ui-renderer", daemon=True)
            thread.start()
            self._thread = thread

    def stop(self, timeout=2.0):
        """End the thread after the frame in hand; picture and light stay as they are. True when it has ended.

        Called on the renderer thread (from a callback) it does not wait for itself, and says False.
        """
        with self._lock:
            self._stopped = True
            thread = self._thread
        self._halt.set()
        self._wake.set()
        if thread is None:
            return True
        if thread is threading.current_thread():
            return False
        thread.join(timeout)
        return not thread.is_alive()

    def post(self, request, knob=False):
        """Show this now. It never waits for a frame; of several posts before the next round, the last is drawn.

        `knob` is True for a change the user's hand made, which is never crossfaded. The time of the post is
        kept with the request: a Dial judges its detents by it, not by when a round draws them.
        """
        posted = self._clock()
        with self._lock:
            if self._stopped:
                return
            self._slot = (request, knob, posted)
            self._wake.set()

    def hold(self, text):
        """Lay a bar with this text over what is shown; it fills in 0.45 s and stays until `release()` or a post."""
        started = self._clock()
        with self._lock:
            if self._stopped:
                return
            self._hold = ("hold", text, started)
            self._wake.set()

    def release(self):
        """Take the hold bar away: the top of the picture underneath comes back."""
        with self._lock:
            if self._stopped:
                return
            self._hold = ("release",)
            self._wake.set()

    def sleep(self):
        """Fade out in 0.6 s, then draw nothing. A request posted meanwhile is kept for `wake()`."""
        with self._lock:
            if self._stopped:
                return
            self._light = "sleep"
            self._wake.set()

    def wake(self, request=None):
        """Draw the newest request (this one, if given), then fade in over 0.3 s."""
        posted = self._clock()
        with self._lock:
            if self._stopped:
                return
            self._light = "wake"
            if request is not None:
                self._slot = (request, False, posted)
            self._wake.set()

    def stats(self):
        """{"tier": frames a second, "animations": {name: frames, fps, draw and push ms (average, worst), tier}}"""
        with self._lock:
            published = self._published
        # The published numbers are replaced as a whole, never changed, so copying them needs no lock
        return {"tier": published["tier"], "animations": {k: dict(v) for k, v in published["animations"].items()}}

    # ------------------------------------------------------------------ the thread

    def _loop(self):
        while not self._stopped:
            try:
                delay = self.step()
            except Exception:
                logger.exception("The renderer's round failed; going on in %s s", ERROR_PAUSE)
                self._halt.wait(ERROR_PAUSE)
                continue
            if self._stopped:
                break  # the round took the stop's wake-up with it: waiting now could be for ever
            self._wake.wait(delay)

    def step(self):
        """One round: take what was posted, draw what is due. Seconds until the next is due, or None.

        The fade of the light and the frames of an animation are due at different moments: the earlier counts.
        """
        picture, light, hold = self._take()
        self._apply(picture, light)
        self._apply_hold(hold)  # after the picture: a hold taken with a post is a bar over that post
        advance = self._advance()  # a frame drawn now carries the bar, so the bar is judged after it
        return _soonest(advance, self._bar_due(), self._resend_due(), self._display.tick(), self._dark_delay())

    def _take(self):
        self._wake.clear()  # before reading, so that a post that comes after the read sets it again
        with self._lock:
            picture, self._slot = self._slot, None
            light, self._light = self._light, None
            hold, self._hold = self._hold, None
        return picture, light, hold

    # ------------------------------------------------------------------ sleep and wake

    def _apply(self, picture, light):
        request, knob, posted = picture if picture is not None else (None, False, None)
        now = self._clock()
        if light == "sleep":
            self._fall_asleep(now)
        if request is not None:
            self._end_bar()  # a new picture ends the bar; its first frame draws over the rows
        if light == "wake":
            self._wake_up(request, now, posted)
        elif request is not None:
            if self._asleep:
                self._held = request  # kept, not drawn
            else:
                self._post(request, knob, posted, now)

    def _post(self, request, knob, posted, now):
        """A request posted while awake takes over now, unless it declares that it waits or is what follows."""
        if self._run is not None and self._defer(request, now):
            return
        try:
            fade_from = self._picture() if not knob and self._fades(request) else None
        except Exception as error:
            self._drop_picture(request, error)
            return
        self._begin(request, now, posted=posted, fade_from=fade_from)

    def _defer(self, request, now):
        """True when `request` does not take over now: it replaces what follows the running request, or waits.

        The newest post wins: whatever was waiting is replaced by it, or dropped when it takes over now. A request
        that follows a waiting one is carried with it, so that it is what that one hands over to. This is asked
        of the request, which says in `replaces_follow_up(base)` and `waits_for(current)` how it meets the one
        that is running: the renderer holds no list of names.
        """
        current, run = self._request, self._run
        replaces = getattr(request, "replaces_follow_up", None)
        if replaces is not None:
            base = self._pending[0] if self._pending is not None else current
            if replaces(base):
                if self._pending is not None:
                    self._pending = (self._pending[0], self._pending[1], request)
                    return True
                if run.length is not None and getattr(current, "after", None) is not None:
                    self._follow = request
                    return True
        waits = getattr(request, "waits_for", None)
        frame = waits(current) if waits is not None else None
        if frame is None:
            frame = self._align_wait(request, current, run, now)
        if frame is not None and self._frame_now(now) < frame:
            self._pending = (request, frame, None)
            return True
        return False

    def _align_wait(self, request, current, run, now):
        """The frame of the playing spin at which `request` takes over, when it needs the record at an angle (`align`).

        The record's angle is that of the frame the clock is at, not of the last one drawn: at a slow tier frames
        are skipped, and counting from the drawn one would plan the hand-over for the wrong angle. The request
        takes over the frame after the one that puts the record at `align`, and `_hand_over` settles the angle.
        """
        align = getattr(request, "align", None)
        if align is None or getattr(current, "name", None) != "Spin" or not hasattr(run, "angle_at"):
            return None
        if round(self._shared.get(anim.ANGLE, 0.0) / anim.STEP) % anim.TURN == align:
            return None  # the record on show is already there
        here = self._frame_now(now)
        index = round(run.angle_at(here) / anim.STEP) % anim.TURN
        return here + (align - index) % anim.TURN + 1

    def _hand_over(self, run, request, frame):
        """The record stands at the angle of the frame before `frame` when `request` takes over, drawn or skipped."""
        if getattr(request, "align", None) is not None and hasattr(run, "angle_at"):
            self._shared[anim.ANGLE] = run.angle_at(frame - 1)

    def _frame_now(self, now):
        return max(0, int((now - self._t0) * self._run.rate + GRID_EPS))

    def _fades(self, request):
        """A11: the kind of request changes, and there is a picture on the panel to blend from."""
        return (
            getattr(request, "crossfades", True) and self._request is not None and self._image is not None
            and type(request) is not type(self._request)
            and self._panel_has_picture()  # last: asking may have to wait for it
        )

    def _fall_asleep(self, now):
        if self._asleep:
            return
        waiting = (self._pending[2] or self._pending[0]) if self._pending is not None else self._follow
        if waiting is not None and self._held is None:
            self._held = waiting  # what the transition was going to end in is what the screen wakes to
        self._pending = self._follow = None
        self._asleep, self._light_after, self._dark_at = True, None, now + SLEEP_OUT
        self._end_bar()  # nobody holds a button in the dark; the light is going out
        self._display.fade(0.0, SLEEP_OUT)
        self._tiers.reset()
        self._guard.reset()

    def _wake_up(self, request, now, posted=None):
        if not self._asleep:
            if request is not None:
                self._begin(request, now, posted=posted)  # never crossfaded
            return
        chosen = next((r for r in (request, self._held, self._request) if r is not None), None)
        self._asleep, self._dark_at, self._held = False, None, None
        self._tiers.reset()
        self._guard.reset()
        if chosen is None:
            self._display.fade(1.0, WAKE_IN)  # the display waits for the first picture by itself
            return
        self._light_after = WAKE_IN  # the light follows the picture, never goes before it
        self._begin(chosen, now, posted=posted if chosen is request else None)

    def _dark_delay(self):
        return None if self._dark_at is None else max(0.0, self._dark_at - self._clock())

    def _go_dark(self):
        self._dark_at = self._run = self._resend_at = self._fade = self._first = None
        self._pending = self._follow = None
        self._end_animation()

    # ------------------------------------------------------------------ requests and time

    def _begin(self, request, t0, posted=None, follow=None, fade_from=None):
        """Start `request`: its frame 0 is due at `t0`, unless its run continues the one that was going.

        A continuing run keeps that run's clock (the frame numbers and so the angles stay on the old grid) and
        is drawn at once, as a first frame, at the frame that is due now: the same one, with the new text, if no
        step is due. What is due next is then the next point of the old grid.

        `posted` is when `post()` was called for it (None for a hand-over), `follow` the request that takes the
        place of its `after`. With `fade_from`, the last picture, the run is held back by a crossfade to its first frame.
        """
        shown = self._request if self._run is not None else None
        last, clock = self._request, self._t0
        self._request, self._t0, self._last, self._due_at = request, t0, -1, t0
        self._told = False
        self._tiers.enter(_name(request), getattr(request, "moves_tier", True))
        self._run = None
        if self._resend_at is not None and self._image is not None:
            self._resend_push = self._resend_whole  # until a whole picture gets through, it is the newest that is owed
        self._pending, self._follow, self._fade, self._first = None, follow, None, None
        if self._current is not None and self._current[0] != _name(request):
            self._end_animation()
        keeps = getattr(request, "keeps", ())
        for key in anim.SCENES:
            if key not in keeps:
                self._shared.pop(key, None)  # a scene lives as long as the screen that shows it
        context = {anim.SHOWN: shown, anim.LAST: last, anim.POSTED: posted, anim.PICTURE: self._picture}
        self._shared.update(context)
        try:
            self._run = request.start(self._shared)
        except Exception as error:
            self._fail(request, error)
        else:
            if getattr(self._run, "continues", False):
                self._t0 = clock
            else:
                if posted is not None:
                    # Its clock starts when `start()` is done: a scene that took 100 ms to warm costs no first frames
                    self._t0 = self._due_at = self._clock()
                if fade_from is not None:
                    self._start_fade(fade_from)
        finally:
            for key in context:  # a failed start may have begun its follow-up, which popped them
                self._shared.pop(key, None)

    def _start_fade(self, old):
        """Make the new request's frame 0 now, once: it is the end of the blends and then the first frame drawn."""
        run = self._run
        try:
            frame = _kept(run.frame(0))  # copied now: the run may draw over its array while the blends run
            image = frame.image() if callable(frame.image) else frame.image
        except Exception as error:
            self._fail(self._request, error)
            return
        self._first = (run, anim.Frame(image, frame.push, frame.ready, packed=frame.packed))
        self._fade = _Fade(old.convert("RGB"), image.convert("RGB"), self._clock())  # after the slow first frame, if any
        self._t0 = self._due_at = self._fade.end()  # the request's own clock starts when the blends are over

    def _advance(self):
        """Draw the frame that is due, or hand over to what follows. Seconds until the next is due, or None."""
        if self._dark_at is not None and self._clock() >= self._dark_at:
            self._go_dark()
        while self._run is not None:
            run, now = self._run, self._clock()
            if self._fade is not None:
                delay = self._fade_step(now)
                if delay is not None:
                    return delay
                continue  # the blends are over: the request's own first frame is due
            n = int((now - self._t0) * run.rate + GRID_EPS)
            if self._pending is not None and n >= self._pending[1]:
                request, frame, follow = self._pending
                self._run = None
                self._hand_over(run, request, frame)
                self._begin(request, self._t0 + frame / run.rate, follow=follow)  # at its planned moment, as a hand-over
                continue
            ended = run.length is not None and n >= run.length
            after = self._follow or self._request.after
            if ended and after is None and self._last >= run.length - 1 and getattr(self._request, "dark_after", False):
                self._run = None  # the last frame is on the panel: the light goes out, and then it is dark
                self._fall_asleep(now)
                continue
            if ended and after is not None:
                # At the planned end, not now: lateness must not add up
                self._run = None  # it has ended: what follows does not continue it
                finish = getattr(run, "finish", None)
                if finish is not None:
                    finish()  # the run says where it ended, also when its last frame was skipped
                self._begin(after, self._t0 + run.length / run.rate)
                continue
            if ended:
                n = run.length - 1  # the last frame is always shown, however late
                wanted = n > self._last
            else:
                # A wake for something else must not draw a frame that was skipped
                wanted = n > self._last and now + GRID_EPS >= self._due_at
            if wanted:
                self._draw(run, n)
                if self._run is not run:
                    continue  # it failed, and the request's follow-up (if any) is next
            return self._due(run)
        return None

    def _due(self, run):
        ready = max(self._due_at, self._t0 + (self._last + 1) / run.rate)
        if run.length is not None:
            end = self._t0 + run.length / run.rate
            if self._last >= run.length - 1:
                if self._request.after is None and not getattr(self._request, "dark_after", False):
                    self._run = None  # a still picture, or a sequence that has ended: nothing is due
                    self._end_animation()
                    return None
                ready = end
            else:
                ready = min(ready, end)
        if self._pending is not None:
            ready = min(ready, self._t0 + self._pending[1] / run.rate)
        return max(0.0, ready - self._clock())

    def _fade_step(self, now):
        """Draw the blend that is due. Seconds until the next is due; None when the blends are over."""
        fade = self._fade
        n = int((now - fade.t0) * FADE_RATE + GRID_EPS)
        if n >= FADE_BLENDS:
            self._fade = None
            return None
        if n > fade.last and now + GRID_EPS >= fade.due:
            self._draw_blend(fade, n)
            if self._fade is not fade:
                return None  # it failed: the request is dropped and what follows it is next
        ready = max(fade.due, fade.t0 + (fade.last + 1) / FADE_RATE)
        return max(0.0, min(ready, fade.end()) - self._clock())

    def _draw_blend(self, fade, n):
        try:
            blend = Image.blend(fade.old, fade.new, (n + 1) / (FADE_BLENDS + 1))
            ok, whole = self._push(anim.Frame(blend), first=False)
        except Exception as error:
            self._fail(self._request, error)
            return
        ended = self._clock()
        fade.last = n
        rate = min(FADE_RATE, self._fps())  # the same grid as a frame of the request, at this tier
        fade.due = fade.t0 + (int((ended - fade.t0) * rate + GRID_EPS) + 1) / rate
        self._after_push(ok, whole)

    def _fps(self):
        return min(self._fps_cap, self.STEPS[self._tiers.index])

    def _grid_after(self, run, now):
        """The first point after `now` of this tier's grid. The frame drawn there is still floor(elapsed x rate)."""
        rate = min(run.rate, self._fps())
        return self._t0 + (int((now - self._t0) * rate + GRID_EPS) + 1) / rate

    def _draw(self, run, n):
        started = self._clock()
        first, self._first = self._first, None
        try:
            # The frame 0 made for a crossfade is drawn once; a late start that skips it makes the frame that is due
            frame = first[1] if first is not None and first[0] is run and n == 0 else run.frame(n)
            drawn = self._clock()
            ok, whole = self._push(frame, first=self._last < 0)
        except Exception as error:
            self._fail(self._request, error)
            return
        ended = self._clock()
        self._last = n
        # A late frame is skipped, never queued: the next one is due on the next grid point after the push
        self._due_at = self._grid_after(run, ended)
        self._frame_out(run, ok, whole, started, drawn, ended, n)

    def _frame_out(self, run, ok, whole, started, drawn, ended, n):
        """What follows the push of a run's own frame `n`: the resend, the numbers, and `on_shown`."""
        self._after_push(ok, whole)
        self._measure(run, ok, started, drawn, ended, n)
        if ok and not self._asleep and not self._told:
            self._told = True  # once per request: the first of its own frames that reached the panel
            self._call(self._on_shown, self._request)

    def _after_push(self, ok, whole):
        """Only a whole picture that got through settles a failed push; boxes after it leave the resend due."""
        self._pushed(ok and whole)
        if ok:
            if whole:
                self._resend_at = None
        else:
            self._resend_push = self._resend_whole
            self._resend_at = self._clock() + RESEND_EVERY

    def _fail(self, request, error):
        """Drop the request: no retry. The last good picture stays; what follows it is shown next."""
        name = _name(request)
        logger.error("Drawing %s failed; the request is dropped", name, exc_info=error)
        self._call(self._on_error, name, error)
        self._run = self._fade = self._first = None
        follow = self._follow or getattr(request, "after", None)
        if follow is None and self._pending is not None:
            follow = self._pending[2] or self._pending[0]  # what waited for this request takes its place
        if follow is not None:
            self._begin(follow, self._clock())
            return
        self._request = None  # a wake must not draw it again
        self._end_animation()
        if not self._panel_has_picture():
            self._show_trouble()
        else:
            self._light_up()  # the last good picture stays, and the light with it
        if getattr(request, "dark_after", False):
            self._fall_asleep(self._clock())  # a shutdown that cannot be drawn still ends in the dark

    def _call(self, callback, *args):
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:
            logger.exception("A renderer callback failed")

    # ------------------------------------------------------------------ numbers, tiers and the guard

    def _measure(self, run, ok, started, drawn, ended, number=None):
        if not ok or self._asleep:
            return
        request = self._request
        name = _name(request)
        numbers = self._numbers(name)
        numbers.add(started, drawn - started, ended - drawn, number, self._from_bytes)
        self._judge(run, request, started, ended)
        self._publish(name, numbers)

    def _numbers(self, name):
        """The numbers of the animation on show, begun under `name` if there are none."""
        if self._current is None:
            self._current = (name, _Numbers())
        return self._current[1]

    def _judge(self, run, request, started, ended, cost=None):
        """What a frame of the request on show says about the speed: for the tier, and for the slow-scene guard."""
        self._count_for_tier(run, request, started, ended, cost)
        if self._fps_cap >= GUARD_FPS:
            fps = self._guard.add(getattr(run, "watch", None), started, ended)
            if fps is not None:
                self._call(self._on_slow_scene, _name(request), fps)

    def _count_for_tier(self, run, request, started, ended, cost=None):
        if not getattr(request, "moves_tier", True):
            return  # a short transition runs at the tier in force and says nothing about it
        running = run.length is None or run.length > 1 or request.after is not None
        if not running:
            self._tiers.reset()  # a still picture says nothing about how fast the Pi is
            return
        moved = self._tiers.add(started, ended, cost)
        if moved is not None:
            logger.info("Frame rate now %d a second (frames took %.0f ms on average)", self._fps(), moved[1] * 1000)
            self._due_at = self._grid_after(run, ended)

    def _publish(self, name, numbers):
        """Put `numbers`, those of `name`, where `stats()` reads them."""
        self._values[name] = numbers.values(self._fps())
        published = {"tier": self._fps(), "animations": dict(self._values)}
        with self._lock:
            self._published = published

    def _end_animation(self):
        if self._current is None:
            return
        name, numbers = self._current
        self._current = None
        v = numbers.values(self._fps())
        logger.debug(
            "%s: %d frames, %.1f fps, draw %.1f ms (worst %.1f), push %.1f ms (worst %.1f), %d fps tier",
            name, v["frames"], v["fps"], v["draw_avg_ms"], v["draw_worst_ms"], v["push_avg_ms"], v["push_worst_ms"], v["tier"],
        )

    # ------------------------------------------------------------------ pushing

    def _push(self, frame, first):
        """Push the frame. (whether it all went through, whether what was pushed is the whole picture)

        Until a whole picture has reached the panel every push is one: boxes on top of nothing, or on top of a
        picture that never arrived, would leave the rest of the panel wrong.
        """
        frame = _kept(frame)  # before anything changes: a bad array leaves the last good picture
        self._image, self._packed = frame.image, frame.packed
        self._from_bytes = False
        mode = anim.ROWS if first or not self._drawn else frame.push
        if frame.packed is not None and self._bar is None:
            self._sent = None
            return self._send_picture(frame.packed), True  # whole: boxes of it could leave the rest of the panel behind
        if frame.panel is not None and self._bar is None and mode is anim.WHOLE:
            # Built ahead: no dither, pack or turn. Not the first frame, not under the bar, not as rows: those
            # need the picture, which `frame.image` still makes
            self._sent = None
            self._from_bytes = True
            return self._display.push_rotated(frame.panel, 0, 0, WIDTH, HEIGHT), True
        if frame.ready is not None and self._bar is None and mode not in (anim.ROWS, anim.WHOLE):
            # Boxes that are ready go as they are: no composing, dithering or packing. The whole picture is
            # made only if a failed push, a hold or the first frame of the next request needs it.
            self._sent = None
            ok = True
            for box, data in zip(mode, frame.ready):
                ok = self._display.push(data, *box) and ok
            return ok, False
        image = self._picture()
        fill = rows = None
        if self._bar is not None:
            # The bar is part of every picture while it is up, so a box that crosses its rows keeps it right
            image, fill, rows = self._barred(image)
            self._bar_at = self._clock() + 1 / self._fps()
        self._sent = image
        ok, whole = self._push_picture(image, mode, new_fill=fill is not None and fill != self._bar_fill)
        if fill is not None and ok:
            self._bar_fill, self._bar_rows = fill, rows  # shown only when the push worked: else the bar goes again
        return ok, whole

    def _push_picture(self, image, mode, new_fill):
        if isinstance(image, np.ndarray):
            return self._send_picture(image), True
        if mode == anim.ROWS:
            return self._push_rows(image), True  # what differs from the panel's picture, which is the whole of it
        if mode is anim.WHOLE:
            return self._send_picture(image), True
        boxes = [BAR_BOX, *mode] if new_fill else mode  # the part of the bar left of the box
        ok = True
        for box in boxes:
            sent = self._send_picture(image, box)
            ok = ok and sent
        return ok, False

    def _send_picture(self, picture, box=None):
        """Push a picture to send, or the box (x, y, w, h) of it."""
        finished = isinstance(picture, np.ndarray)
        if box is None:
            return self._display.push(picture, 0, 0, WIDTH, HEIGHT) if finished else self._display.push_image(picture)
        x, y, w, h = box
        if finished:
            return self._display.push(picture[y:y + h, x:x + w], x, y, w, h)
        return self._display.push_image(picture.crop((x, y, x + w, y + h)), x, y)

    def _base(self):
        """The last frame as it is sent when no hold bar is over it."""
        return self._packed if self._packed is not None else self._picture()

    def _picture(self):
        """The last frame's picture, made now if the frame left it to be made."""
        if callable(self._image):
            self._image = self._image()
        return self._image

    def _resend_whole(self):
        return self._send_picture(self._sent if self._sent is not None else self._base())

    # ------------------------------------------------------------------ the hold bar

    def _apply_hold(self, hold):
        if hold is None:
            return
        if hold[0] == "release":
            on_panel = self._bar_fill is not None  # some of the bar has been pushed
            rows = self._bar_rows
            self._end_bar()
            if self._image is None:
                return
            self._sent = None  # the picture underneath: that is what a resend owed meanwhile must send, not the bar
            if self._resend_at is not None:
                self._resend_push = self._resend_whole
            if on_panel:
                try:
                    self._push_strip(self._base(), rows)  # its top rows
                except Exception as error:
                    self._drop_picture(self._request, error)
            return
        if not self._asleep:
            self._bar, self._bar_fill = (hold[1], hold[2]), None

    def _end_bar(self):
        self._bar = self._bar_fill = None
        self._bar_rows = 0

    def _barred(self, image):
        """The picture to send for `image`, the last frame's, under the bar as it is now; the bar's fill in pixels;
        and the rows from the top that it covers.

        A request may draw the bar in its own look, with `hold_bar(blend, text, frac)` and `bar_rows`. It returns
        the whole finished picture, which is sent as it is. `blend` is `image` when that is no finished picture,
        as between two requests: else the request knows better what is on show than these levels do.
        """
        text, started = self._bar
        frac = min(1.0, (self._clock() - started) / HOLD_FILL)
        own = getattr(self._request, "hold_bar", None)
        if own is not None:
            barred = _checked(own(image if self._packed is None else None, text, frac))
            rows = self._request.bar_rows
        else:
            barred, rows = screens.hold_bar(image, text, frac), BAR_BOX[3]
            if self._packed is not None:
                barred = _over(self._packed, image, barred)
        return barred, int((WIDTH - 1) * frac), rows

    def _bar_due(self):
        """Push the bar when its fill moved, at most once a frame. Seconds until it is next due, or None.

        The bar fills over a picture that is still, and over one whose frames come slower than the bar moves.
        A frame that carries the bar has pushed it already.
        """
        if self._bar is None or self._image is None or self._asleep:
            return None
        now = self._clock()
        end = self._bar[1] + HOLD_FILL
        if self._bar_fill is not None and now < end and now + GRID_EPS < self._bar_at:
            return min(self._bar_at, end) - now  # pushed a moment ago
        try:
            image, fill, rows = self._barred(self._picture())
        except Exception as error:
            self._drop_picture(self._request, error)
            return 0.0  # what follows the dropped request is due now, and this round has done its drawing
        if fill != self._bar_fill:
            self._sent = image
            # A higher bar may still be there, of a request that has handed over: its rows are written over too
            if self._push_strip(image, max(rows, self._bar_rows)):
                self._bar_fill, self._bar_rows = fill, rows  # counted as shown only when it went
        self._bar_at = now + 1 / self._fps()
        return None if now >= end else max(0.0, min(self._bar_at, end) - now)

    def _push_strip(self, image, rows):
        """Push the top `rows` of `image`, a picture to send, or all of it while no whole picture has reached the panel.

        If the panel takes nothing, the whole of it goes again later; only a whole picture that got through
        cancels that.
        """
        whole = not self._drawn
        ok = self._send_picture(image, None if whole else (0, 0, WIDTH, rows))
        self._pushed(ok and whole)
        if not ok:
            self._resend_push = functools.partial(self._send_picture, image)
            self._resend_at = self._clock() + RESEND_EVERY
        elif whole:
            self._resend_at = None
        return ok

    def _drop_picture(self, request, error):
        """The last frame's picture cannot be made: the request is dropped like any drawing error, and the picture with it."""
        self._image = self._packed = self._sent = None
        self._resend_at = None
        self._end_bar()
        self._fail(request, error)

    def _push_rows(self, image):
        """Push what differs from the panel's picture: runs of rows, each cut to its changed columns."""
        packed = pack565(viz.to_panel(image))
        if not self._drawn:
            return self._display.push(packed.tobytes(), 0, 0, WIDTH, HEIGHT)
        changed = packed != self._display.shown
        ok = True
        for top, bottom in _runs(np.flatnonzero(changed.any(axis=1))):
            columns = np.flatnonzero(changed[top:bottom + 1].any(axis=0))
            left, right = int(columns[0]), int(columns[-1])
            part = packed[top:bottom + 1, left:right + 1]
            sent = self._display.push(part.tobytes(), left, top, right - left + 1, bottom - top + 1)
            ok = ok and sent
        return ok

    def _panel_has_picture(self):
        """Has a whole picture reached the panel? Here a push has said so before anyone can ask."""
        return self._drawn

    def _pushed(self, ok):
        if ok:
            self._drawn = True
            self._light_up()

    def _light_up(self):
        """The fade up that was waiting for a picture, if one is: after the first picture, and after a wake."""
        seconds, self._light_after = self._light_after, None
        if seconds is not None:
            self._display.fade(1.0, seconds)

    def _resend_due(self):
        """While the panel takes nothing, the whole picture goes again, at most once a second."""
        if self._resend_at is None:
            return None
        now = self._clock()
        if now < self._resend_at:
            return self._resend_at - now
        try:
            ok = self._resend_push()
        except Exception as error:  # the picture to send cannot be made: it would raise again every round
            self._drop_picture(self._request, error)
            return 0.0
        self._pushed(ok)
        self._resend_at = None if ok else self._clock() + RESEND_EVERY
        return None if ok else RESEND_EVERY

    def _show_trouble(self):
        """Nothing was ever drawn: a dark box would hide the fault, so say it, and if even that fails, show grey.

        When neither reaches the panel the same attempt is made again once a second, like any whole picture.
        """
        notice, grey = self._trouble_pictures()
        pushes = [] if notice is None else [functools.partial(self._display.push_image, notice)]
        pushes.append(functools.partial(self._display.push, grey.tobytes(), 0, 0, WIDTH, HEIGHT))
        self._resend_push = functools.partial(self._first_that_works, pushes)
        ok = self._resend_push()
        self._pushed(ok)
        self._resend_at = None if ok else self._clock() + RESEND_EVERY

    @staticmethod
    def _trouble_pictures():
        """The notice, or None when it cannot be drawn, and the grey picture (RGB565) for when it does not get there."""
        notice = None
        try:
            notice = screens.notice("Screen trouble", "Could not draw this screen", "Turn the box off and on.")
        except Exception:
            logger.exception("The notice could not be drawn")
        return notice, np.full((HEIGHT, WIDTH), GREY, ">u2")

    @staticmethod
    def _first_that_works(pushes):
        for push in pushes:
            try:
                if push():
                    return True
            except Exception:
                logger.exception("A whole frame could not be pushed")
        return False
