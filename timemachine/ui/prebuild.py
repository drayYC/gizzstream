"""Landing, Opening and Closing built ahead, as the panel bytes the renderer pushes as they are.

Every frame is built except the ones that blend the panel's last picture (Landing 0-3, Closing 0-2), which are
not known until the animation starts. Three kinds of frame, by what they draw:

- record frames draw the record alone, so the key is the show (collection and date) and, for Opening, the angle
  the record turns from;
- scene frames (Opening 14-21) blend the record into the show's ambient scene at t=0, which the builder makes and
  warms itself;
- text frames (Landing 12-15, Opening 0-3, Closing 9-11) also draw the track's text. They are built for one view
  and carry a key of the fields they draw (`text_key`); a frame whose key is not the key of the view it is asked
  for is not handed out, and the renderer draws it live.

The progress bar (rows 125-127) is the one thing that changes while the text does not, so it is patched into the
built bytes for the view's `frac` when a frame is asked for. The dither is anchored to screen coordinates and
works per pixel, so the patched rows are what a live draw would have dithered to. Pixels equal the live frame;
a frame that cannot be made equal is not built, and is drawn live.

`Builder` makes one frame per `step()` on its own thread and yields between frames, so a frame the renderer is
drawing is never held up for long. The thread has its own fonts (theme keeps them per thread).
"""
import dataclasses
import logging
import os
import queue
import sys
import threading

import numpy as np
from PIL import Image, ImageDraw

from timemachine.ui import display, screens, viz

LOG = logging.getLogger(__name__)

YIELD = 0.005  # seconds the builder leaves between two frames
NICE = 10  # added to the builder thread's priority where the system allows it
ANGLES = 36  # whole steps in one turn of the record

# The frames of each kind by what they draw (see the module docstring).
RECORD = {"Landing": range(4, 12), "Opening": range(4, 14), "Closing": range(3, 9)}
SCENE = {"Landing": range(0), "Opening": range(14, 22), "Closing": range(0)}
TEXT = {"Landing": range(12, 16), "Opening": range(0, 4), "Closing": range(9, 12)}
RANGES = {"Landing": range(4, 16), "Opening": range(0, 22), "Closing": range(3, 12)}

BAR_TOP = 125  # first row of the progress bar, which is three rows high
# How far the text layer is faded in at each text frame, as `screens.landing`, `opening` and `closing` pass it.
TEXT_UI = {"Landing": lambda i: (i - 11) / 4, "Opening": lambda i: 1 - (i + 1) / 4, "Closing": lambda i: (i - 8) / 3}


def text_key(view):
    """What a text frame draws of a view, bar aside: the show, the venue, the cleaned title, n/N, the tags, the room,
    offline, the heart."""
    return (view.collection, tuple(view.date), view.venue or "", screens.clean_track(view.track, view.n),
            view.n, view.N, bool(view.sbd), bool(view.mtx), bool(view.flac), view.room or "", bool(view.offline),
            bool(view.fav))


def _opening_turns():
    """How far the record has turned at each Opening frame since it started, as `_OpeningRun` adds it up."""
    from timemachine.ui import anim  # inside: anim may import this module

    turns, total = [], 0.0
    for k in range(anim.OPENING_FRAMES):
        total += anim.STEP * max(0.0, 1 - k / anim.COAST_FRAMES)
        turns.append(total)
    return turns


def _text_rows(acc, frac, ui):
    """Rows 125-127 of a text frame on its black panel, made as `playing` makes them: the bar on the layer, the layer faded."""
    im = Image.new("RGB", (screens.W, screens.H), screens.BLACK)
    layer = Image.new("RGBA", (screens.W, screens.H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rectangle((0, screens.PANEL_Y, screens.W, screens.H), fill=screens.BLACK)
    screens._progress(d, frac, acc)
    if ui < 1:
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * ui)))
    im.paste(layer, (0, 0), layer)
    return im.crop((0, BAR_TOP, screens.W, screens.H))


def _scene_rows(acc, frac, record_rows, alpha):
    """Rows 125-127 of an Opening scene frame: the record's rows blended with the ambient bar, as `opening` does."""
    amb = Image.new("RGB", (screens.W, screens.H))
    screens._progress(ImageDraw.Draw(amb), frac, acc, track=screens.BLACK)  # the bar covers the three rows entirely
    return Image.blend(record_rows, amb.crop((0, BAR_TOP, screens.W, screens.H)), alpha)


def _splice(data, rotation, rows):
    """`data` (a whole frame in panel order) with rows 125-127 replaced by the dithered, packed `rows`."""
    turns = display._turns(rotation)
    whole = np.rot90(np.frombuffer(data, ">u2").reshape(viz.W, viz.H), -turns).copy()  # back to landscape
    whole[BAR_TOP:] = display.pack565(viz.to_panel(rows, 0, BAR_TOP))
    return np.rot90(whole, turns).tobytes()


class Prebuilt:
    """One transition's frames for one show: `frames` maps a frame number to its panel bytes.

    Compared by identity, so a request that carries it with `compare=False` is still the same request.
    `align` is the angle index Opening is built for (None means 0); the other kinds have no angle.
    The text frames are built only once `want_text(view)` has named the view they are for.
    """

    def __init__(self, kind, collection, date, rotation, align=None):
        if kind not in RANGES:
            raise ValueError(f"no pre-built frames for {kind!r}")
        self.kind, self.collection, self.date = kind, collection, tuple(date)
        self.rotation, self.align = rotation, align
        self.frames = {}
        self.keys = {}  # text frame -> the text key of the view it was built for
        self.view = None  # the view the text frames are built for, or None while there is none
        self._bars = {}  # frame -> how to remake its rows 125-127: ("text", ui) or ("scene", record rows, alpha)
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
        """True when every frame that needs no view (the record and scene frames) is built and the holder was not cancelled."""
        wanted = list(RECORD[self.kind]) + list(SCENE[self.kind])
        return not self.cancelled and all(i in self.frames for i in wanted)

    def want_text(self, view):
        """Name the view the text frames are built for. A holder is for one show: another show's view is refused."""
        if (view.collection, tuple(view.date)) != (self.collection, self.date):
            raise ValueError("the view is not of this holder's show")
        self.view = view

    def missing(self):
        """The frame numbers still to build: those not built, and the text frames of another key than the view's."""
        out = [i for i in list(RECORD[self.kind]) + list(SCENE[self.kind]) if i not in self.frames]
        if self.view is not None:
            key = text_key(self.view)
            out += [i for i in TEXT[self.kind] if i not in self.frames or self.keys.get(i) != key]
        return sorted(out)

    def frame(self, i, view=None):
        """The bytes of frame `i` for `view`, or None: draw it live.

        None when it is not built, the holder was cancelled, or the frame draws text or the progress bar and no
        `view` was given, or a text frame was built for other text than the view's. The bar is patched to the
        view's progress.
        """
        if self.cancelled:
            return None
        data, bar = self.frames.get(i), self._bars.get(i)
        if data is None or bar is None:
            return data
        if view is None or (i in TEXT[self.kind] and self.keys.get(i) != text_key(view)):
            return None
        if screens._unit(view.frac) <= 0:  # the frames are built with the bar empty
            return data
        acc = screens.band(self.collection)[1]
        if bar[0] == "text":
            rows = _text_rows(acc, view.frac, bar[1])
        else:
            rows = _scene_rows(acc, view.frac, bar[1], bar[2])
        return _splice(data, self.rotation, rows)

    def cancel(self):
        """The show changed: drop the bytes and build no more."""
        self._cancelled.set()
        self.frames.clear()

    def build(self, i, ctx):
        """Make frame `i` and keep its bytes. `ctx` holds what the frames of one job share (turns, the scene, the view)."""
        from timemachine.ui import anim

        show = screens.ShowView(self.collection, self.date)
        index = self.angle_index
        if self.kind == "Opening" and "turns" not in ctx:
            ctx["turns"] = _opening_turns()
        if i in TEXT[self.kind]:
            show = dataclasses.replace(ctx["view"], frac=0.0)  # the bar is patched in when the frame is asked for
        if self.kind == "Landing":
            picture = screens.landing(show, i, (i + 1) * anim.STEP, None)
        elif self.kind == "Closing":
            picture = screens.closing(show, i, i * anim.STEP, None)
        elif i < 14:
            picture = screens.opening(show, i, index * anim.STEP + ctx["turns"][i], 0.0, None)
        else:
            picture = self._scene_picture(i, show, index * anim.STEP + ctx["turns"][i], ctx)
        data = display.pack_panel(picture, self.rotation)
        # The renderer thread reads these while this one writes: the bytes go in before the key that vouches for
        # them, so a read in between finds the old key and draws live, never old bytes under the new text's key
        if i in TEXT[self.kind]:
            self._bars[i] = ("text", TEXT_UI[self.kind](i))
        self.frames[i] = data
        if i in TEXT[self.kind]:
            self.keys[i] = text_key(ctx["view"])

    def _scene_picture(self, i, show, rot, ctx):
        """Opening 14-21: the zoomed record blended into the ambient scene at t=0, as `screens.opening` blends them."""
        from timemachine.ui import anim

        if "scene" not in ctx:
            ctx["scene"] = anim.warmed_scene(show, 0)
        acc = screens.band(self.collection)[1]
        record = screens.zoomed_record(screens.art(self.collection, self.date), rot, 1.0, acc)
        alpha = (i - 13) / 8
        self._bars[i] = ("scene", record.crop((0, BAR_TOP, screens.W, screens.H)).copy(), alpha)
        return Image.blend(record, screens.ambient(show, 0.0, ctx["scene"]), alpha)


class SceneWarm:
    """An ambient scene made and warmed on the builder thread, to be taken once by the renderer.

    The builder thread owns the new scene until `finished` is set; from then on only the thread that calls `take`
    touches it, and it gets it once. The scene lives only in `frames[0]`, so the `Builder`'s own clearing of
    `frames` after a cancelled build drops it, and `cancel` at any other time does the same.
    """

    kind = "Ambient scene"  # what the builder logs if the build fails
    view = None  # no text frames

    def __init__(self, show, step, name):
        self.show, self.step, self.name = show, step, name
        self.frames = {}
        self.finished = threading.Event()  # set when the builder is done with it, made or not
        self._cancelled = threading.Event()

    @property
    def cancelled(self):
        return self._cancelled.is_set()

    @property
    def ready(self):
        """True when the build is over, was not cancelled, and a scene is there to take."""
        return self.finished.is_set() and not self.cancelled and 0 in self.frames

    def missing(self):
        return [] if self.cancelled or 0 in self.frames else [0]

    def build(self, i, ctx):
        """Make the scene and its first frame, and keep it unless the holder was cancelled meanwhile."""
        from timemachine.ui import anim, overlay

        scene = anim.warmed_scene(self.show, self.step, self.name or None)
        if not self.cancelled:
            self.frames[0] = scene
        try:
            overlay.warm(self.show.collection)
        except Exception as e:  # the scene is made already: it runs with no art rather than not at all
            LOG.warning("art pack warm-up for %s stopped: %s", self.show.collection, type(e).__name__)

    def cancel(self):
        """The step is not wanted: build no more and keep no scene. The flag goes first, so a build that ends later sees it."""
        self._cancelled.set()
        self.frames.clear()

    def take(self):
        """The scene, once; None before the build is over, after a cancel, on a failed build, and on later calls."""
        if not self.finished.is_set() or self.cancelled:
            return None
        return self.frames.pop(0, None)


class ArtWarm:
    """A band's art pack read and its fade tables made on the builder thread, so the render thread only looks them up.

    Holds no frames of its own: `frames[0]` is a flag that the work is done.
    """

    kind = "Art pack"  # what the builder logs if the build fails
    view = None  # no text frames

    def __init__(self, collection):
        self.collection = collection
        self.frames = {}
        self.finished = threading.Event()
        self._cancelled = threading.Event()

    @property
    def cancelled(self):
        """True once the pack is no longer wanted."""
        return self._cancelled.is_set()

    def missing(self):
        """The one frame number still to build, or none when it is done or cancelled."""
        return [] if self.cancelled or 0 in self.frames else [0]

    def build(self, i, ctx):
        """Read the band's pack and make its fade tables; runs on `ui-prebuild`, never on the render thread."""
        from timemachine.ui import overlay

        overlay.warm(self.collection)
        self.frames[0] = True

    def cancel(self):
        """The pack is not wanted: build no more and keep nothing."""
        self._cancelled.set()
        self.frames.clear()


class Builder:
    """Builds `Prebuilt` holders one frame at a time, in the order they were queued."""

    def __init__(self, rotation):
        self.rotation = rotation
        self._jobs = queue.Queue()
        self._job = None  # (holder, frame numbers left, what the job's frames share)
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()  # for starting the thread once

    def queue(self, prebuilt, view=None):
        """Build `prebuilt`, on the builder's thread (started on the first call). With a `view`, its text frames too.

        Queued again with another view, only the text frames that view needs are built, and the rest are kept.
        """
        if view is not None:
            prebuilt.want_text(view)
        prebuilt.finished.clear()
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
            left = [] if p.cancelled else p.missing()
            if not left:
                p.finished.set()
                continue
            self._job = (p, left, {"view": p.view})
        p, left, ctx = self._job
        try:
            if p.cancelled:
                left.clear()
            else:
                p.build(left.pop(0), ctx)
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
