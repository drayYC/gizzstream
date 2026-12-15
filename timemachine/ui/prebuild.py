"""Landing, Opening and Closing built ahead, as the panel bytes the renderer pushes as they are.

Only the art-only frames are built: a record opening or closing, with no text and no progress. They draw
nothing from the track, the position or the room, so the key is the show (collection and date) and, for
Opening, the angle the record turns from. The frames with text and the blends stay live, and so does any
frame that is not ready: the renderer asks `Prebuilt.frame(i)` and draws live when it gets None.

`Builder` makes one frame per `step()` on its own thread and yields between frames, so a frame the
renderer is drawing is never held up for long. The thread has its own fonts (theme keeps them per thread).
"""
import logging
import os
import queue
import sys
import threading

from timemachine.ui import display, screens

LOG = logging.getLogger(__name__)

YIELD = 0.005  # seconds the builder leaves between two frames
NICE = 10  # added to the builder thread's priority where the system allows it
ANGLES = 36  # whole steps in one turn of the record

# The frames of each kind that draw only the record.
RANGES = {"Landing": range(4, 12), "Opening": range(4, 14), "Closing": range(3, 9)}


def _opening_turns():
    """How far the record has turned at each Opening frame since it started, as `_OpeningRun` adds it up."""
    from timemachine.ui import anim  # inside: anim may import this module

    turns, total = [], 0.0
    for k in range(anim.OPENING_FRAMES):
        total += anim.STEP * max(0.0, 1 - k / anim.COAST_FRAMES)
        turns.append(total)
    return turns


def _draw(kind, show, i, index, turns):
    """The live picture of frame `i` of `kind`, from the same `screens.playing` call the live frame makes."""
    from timemachine.ui import anim

    if kind == "Landing":
        return screens.playing(show, (i + 1) * anim.STEP, ui=0, k=1 - (i - 3) / 8)
    if kind == "Opening":
        return screens.playing(show, index * anim.STEP + turns[i], ui=0, k=(i - 3) / 10)
    return screens.playing(show, i * anim.STEP, ui=0, k=1 - (i - 2) / 6)


class Prebuilt:
    """One transition's frames for one show: `frames` maps a frame number to its panel bytes.

    Compared by identity, so a request that carries it with `compare=False` is still the same request.
    `align` is the angle index Opening is built for (None means 0); the other kinds have no angle.
    """

    def __init__(self, kind, collection, date, rotation, align=None):
        if kind not in RANGES:
            raise ValueError(f"no pre-built frames for {kind!r}")
        self.kind, self.collection, self.date = kind, collection, tuple(date)
        self.rotation, self.align = rotation, align
        self.frames = {}
        self.finished = threading.Event()  # set when the builder is done with it, built or not
        self._cancelled = threading.Event()

    @property
    def key(self):
        return (self.kind, self.collection, self.date)

    @property
    def angle_index(self):
        """The spin's angle index (0 to 35) Opening's frames start from."""
        return (self.align or 0) % ANGLES

    @property
    def cancelled(self):
        return self._cancelled.is_set()

    @property
    def ready(self):
        """True when every frame is built and the holder was not cancelled."""
        return not self.cancelled and len(self.frames) == len(RANGES[self.kind])

    def frame(self, i):
        """The bytes of frame `i`, or None when it is not built (or this was cancelled): draw it live."""
        return None if self.cancelled else self.frames.get(i)

    def cancel(self):
        """The show changed: drop the bytes and build no more."""
        self._cancelled.set()
        self.frames.clear()


class Builder:
    """Builds `Prebuilt` holders one frame at a time, in the order they were queued."""

    def __init__(self, rotation):
        self.rotation = rotation
        self._jobs = queue.Queue()
        self._job = None  # (holder, frame numbers left, turns)
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()  # for starting the thread once

    def queue(self, prebuilt):
        """Build `prebuilt`, on the builder's thread (started on the first call)."""
        self._jobs.put(prebuilt)
        with self._lock:
            if self._thread is None and not self._stop.is_set():
                self._thread = threading.Thread(target=self._run, name="ui-prebuild", daemon=True)
                self._thread.start()
        self._wake.set()

    def step(self):
        """Build one frame. Returns False when there is nothing to build."""
        while self._job is None:
            try:
                p = self._jobs.get_nowait()
            except queue.Empty:
                return False
            if p.cancelled:
                p.finished.set()
                continue
            turns = _opening_turns() if p.kind == "Opening" else None
            self._job = (p, list(RANGES[p.kind]), turns)
        p, left, turns = self._job
        try:
            if p.cancelled:
                left.clear()
            else:
                i = left.pop(0)
                show = screens.ShowView(p.collection, p.date)
                p.frames[i] = display.pack_panel(_draw(p.kind, show, i, p.angle_index, turns), p.rotation)
                if p.cancelled:  # cancelled while this frame was being made
                    p.frames.clear()
        except Exception as e:  # a frame that fails is drawn live; the type only, as the text may hold a path
            LOG.warning("pre-build of %s stopped: %s", p.kind, type(e).__name__)
            left.clear()
        if not left:
            p.finished.set()
            self._job = None
        return True

    def stop(self, timeout=2.0):
        """End the thread and drop what is queued."""
        self._stop.set()
        self._wake.set()
        t = self._thread
        if t is not None:
            t.join(timeout)
        if self._job is not None:
            self._job[0].finished.set()
            self._job = None

    def _run(self):
        try:
            if sys.platform.startswith("linux"):  # elsewhere the thread id is not one setpriority takes
                os.setpriority(os.PRIO_PROCESS, threading.get_native_id(),
                               min(19, os.getpriority(os.PRIO_PROCESS, threading.get_native_id()) + NICE))
        except (AttributeError, OSError):
            pass
        while not self._stop.is_set():
            if self.step():
                self._stop.wait(YIELD)
            else:
                self._wake.wait()
                self._wake.clear()
