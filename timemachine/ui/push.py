"""The thread `ui-push`: it sends whole pictures while the next one is drawn (the paper look).

`Pusher` alone calls the `Display` once it runs: the pushes, the light and the resend. There is one place for a
picture, so nothing queues up. One `Condition` guards what the two threads share; it is never held during a
`Display` call or a callback, and `ui-push` never waits for the thread that draws.
"""
import logging
import threading

from timemachine.ui.display import HEIGHT, WIDTH
from timemachine.ui.render import ERROR_PAUSE, RESEND_EVERY

logger = logging.getLogger(__name__)

SEND_WAIT = 1.0  # seconds `send` and `reached` wait at most: far above a push, below the 2 s of `stop()`


class Mark:
    """One posting of a request. Its pictures carry it, so that `on_shown` is called once for that posting."""

    __slots__ = ("request",)

    def __init__(self, request):
        self.request = request


class _Picture:
    def __init__(self, pixels, instead, show, meta, number):
        self.pixels, self.instead, self.show, self.meta = pixels, instead, show, meta
        self.number = number  # of all pictures handed over, so that "before" and "after" can be told
        self.tried = False


class _Wish:
    def __init__(self, to, seconds, number, with_picture):
        self.to, self.seconds = to, seconds
        self.number = number  # of the newest picture handed over when the wish was made
        self.with_picture = with_picture  # it came with that picture, so it is that picture it waits for


class Pusher:
    """Sends the newest picture, keeps the light in step with it, and sends it again while the panel takes nothing.

    A picture handed to `send` is kept, not copied: it must not be drawn into again. `on_result(meta, ok, started,
    ended)` and `on_shown(request)` are called on `ui-push`. While it has not been started, `send` does the work
    at once on the calling thread, and the caller calls `round()` for the light and the resend.
    """

    def __init__(self, display, clock, on_result, on_shown):
        self._display = display
        self._clock = clock
        self._on_result = on_result
        self._on_shown = on_shown
        self._cond = threading.Condition()
        # Under the condition
        self._thread = None
        self._finished = self._ended = False
        self._woken = False  # something was asked for since the last round began
        self._place = None  # the picture that waits for its turn
        self._hand = None  # the picture being sent, up to the end of its callbacks
        self._again = None  # the picture the panel refused, to be sent again
        self._again_at = 0.0
        self._wish = None  # the newest thing asked of the light and not yet done
        self._handed = 0  # the number of the newest picture handed over
        self._tried = 0  # of the newest one that was sent to the panel
        self._reached = 0  # of the newest one that got there; 0: none has
        self._dropped = 0  # pictures up to this number are not sent again
        # The sending thread only
        self._told = None  # the mark `on_shown` was last called for
        self._light_rests = 0.0  # after an error from the light, it is left alone until then

    # ------------------------------------------------------------------ any thread

    def start(self):
        with self._cond:
            if self._thread is not None or self._finished:
                return
            # Started under the condition, and kept only once it runs: join() never finds a thread it cannot join
            thread = threading.Thread(target=self._loop, name="ui-push", daemon=True)
            thread.start()
            self._thread = thread

    def finish(self):
        """Send what is in the place, then end. Nothing handed over afterwards is taken."""
        with self._cond:
            self._finished = True
            self._poke()

    def join(self, timeout):
        """True when the thread has ended, or never ran. On the thread itself it says False and does not wait."""
        thread = self._thread
        if thread is None:
            return True
        if thread is threading.current_thread():
            return False
        thread.join(timeout)
        return not thread.is_alive()

    def send(self, pixels, light=None, show=None, meta=None, instead=None):
        """Hand over one whole picture, waiting SEND_WAIT at most for the one before it to be gone.

        `light`: seconds of the fade up that follows this picture onto the panel. `show`: (mark, own); `own` is
        True for a frame of the request itself, whose arrival `on_shown` reports. `meta`: handed to `on_result`.
        `instead`: tried at once when the panel refuses `pixels`.
        """
        with self._cond:
            if self._finished:
                return
            if self._may_wait():
                self._cond.wait_for(self._idle, SEND_WAIT)
            if self._ended:
                return
            old = self._place
            if old is not None and old.show is not None and old.show[1] and show is not None and show[0] is old.show[0]:
                show = (show[0], True)  # the picture that takes its place shows the same request
            self._handed += 1
            self._place = _Picture(pixels, instead, show, meta, self._handed)
            if light is not None:
                self._wish = _Wish(1.0, light, self._handed, with_picture=True)
            self._poke()
        if self._thread is None and self._hand is None:  # from a callback, the round in progress is followed by this
            while self._place is not None:
                self.round()

    def fade(self, to, seconds):
        """Fade to `to` once the pictures handed over so far allow it; this replaces an older wish.

        A fade out waits until they have been tried, a fade up until the newest of them is on the panel.
        """
        with self._cond:
            self._wish = _Wish(to, seconds, self._handed, with_picture=False)
            self._poke()

    def drop_resend(self):
        """What has been handed over so far is not sent again, whether the panel took it or not."""
        with self._cond:
            self._dropped = self._handed
            self._again = None
            self._poke()

    def reached(self):
        """Has a picture reached the panel? Until one has, this waits for what is on its way, SEND_WAIT at most."""
        with self._cond:
            if self._may_wait():
                self._cond.wait_for(lambda: self._reached or self._idle(), SEND_WAIT)
            return self._reached > 0

    def round(self):
        """One round: the light, then the picture that is due, then the step of a fade. Seconds until the next
        round is due, or None when only a new call can bring work.
        """
        with self._cond:
            self._woken = False
        self._light()  # a wish that waits for no picture still to come goes before the next one
        picture = self._take()
        if picture is not None:
            self._push(picture)
            self._light()
        return self._due(self._tick())

    # ------------------------------------------------------------------ under the condition

    def _poke(self):
        self._woken = True
        self._cond.notify_all()

    def _idle(self):
        return self._place is None and self._hand is None

    def _may_wait(self):
        # Without the thread nobody would end the wait, and the thread cannot wait for itself
        return self._thread is not None and self._thread is not threading.current_thread()

    def _ready(self, wish):
        if wish.to <= 0:
            return self._tried >= wish.number
        if self._reached >= wish.number:
            return True
        # No picture is coming that it could wait for: one from before the dark is not sent again
        return not wish.with_picture and self._idle() and self._again is None

    # ------------------------------------------------------------------ the sending thread

    def _loop(self):
        while True:
            try:
                delay = self.round()
            except Exception:
                logger.exception("A round of sending failed; going on in %s s", ERROR_PAUSE)
                delay = ERROR_PAUSE
            with self._cond:
                if self._finished and not self._woken:
                    self._ended = True
                    return
                self._cond.wait_for(lambda: self._woken, delay)

    def _take(self):
        with self._cond:
            if self._hand is not None:
                return None
            if self._place is not None:
                self._hand, self._place = self._place, None
                self._again = None  # a newer picture goes instead
            elif self._again is not None and not self._finished and self._clock() >= self._again_at:
                self._hand, self._again = self._again, None
            return self._hand

    def _push(self, picture):
        first = not picture.tried
        picture.tried = True
        try:
            started = self._clock()
            ok = self._try(picture.pixels) or (picture.instead is not None and self._try(picture.instead))
            ended = self._clock()
            with self._cond:
                self._tried = picture.number
                if ok:
                    self._reached = picture.number
                elif picture.number > self._dropped:
                    self._again, self._again_at = picture, ended + RESEND_EVERY
                self._cond.notify_all()  # `reached` does not wait for the callbacks
            self._light()
            if first:  # a resend reports nothing
                if ok and picture.show is not None:
                    mark, own = picture.show
                    if own and mark is not self._told:
                        self._told = mark
                        self._call(self._on_shown, mark.request)
                if picture.meta is not None:
                    self._call(self._on_result, picture.meta, ok, started, ended)
        finally:
            with self._cond:
                self._hand = None
                self._cond.notify_all()

    def _try(self, pixels):
        try:
            return bool(self._display.push(pixels, 0, 0, WIDTH, HEIGHT))
        except Exception:
            logger.exception("Sending a picture failed")
            return False

    def _light(self):
        with self._cond:
            wish = self._wish
            if wish is None or self._clock() < self._light_rests or not self._ready(wish):
                return
            self._wish = None
        try:
            self._display.fade(wish.to, wish.seconds)
        except Exception:
            self._rest_the_light()
            with self._cond:
                if self._wish is None:
                    self._wish = wish  # asked again after the rest, unless something newer is asked

    def _tick(self):
        rest = self._light_rests - self._clock()
        if rest > 0:
            return rest
        try:
            return self._display.tick()
        except Exception:
            self._rest_the_light()
            return ERROR_PAUSE

    def _rest_the_light(self):
        logger.exception("The light failed; leaving it for %s s", ERROR_PAUSE)
        self._light_rests = self._clock() + ERROR_PAUSE

    def _due(self, light):
        with self._cond:
            if self._place is not None:
                return 0.0
            if self._again is None or self._finished:
                return light
            resend = max(0.0, self._again_at - self._clock())
        return resend if light is None else min(resend, light)

    def _call(self, callback, *args):
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:
            logger.exception("A renderer callback failed")
