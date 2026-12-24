"""The paper look: what the app posts, drawn by `papermoon`.

`Front` stands between the app and the renderer, on `ui-app`. It turns the posts the paper look draws into
`Screen` requests and queues a `Message` for each; every other request goes on as it is. `Scene` is what is on
screen. It lives on `ui-renderer`, where a Screen's run takes the messages and draws. The renderer keeps the
newest request only, so the queue is what makes sure that no knob turn and no landing is lost. It is all the
two threads share, apart from the one reference `scene.night`.
"""
import collections
import dataclasses
import logging
import math
import threading

from timemachine.ui import anim
from timemachine.ui.papermoon import adapter, core, motion
from timemachine.ui.text import KIND_NAMES, clean_track
from timemachine.ui.theme import band

LOG = logging.getLogger(__name__)

RATE = 30  # pictures a second; the renderer's own steps lower it on a slow box
MINUTE = 60.0  # seconds between two lines in the log about how fast the pictures come

# What each request is to the scene. A Static is a saving notice only in some places: see `Front._kind`.
KINDS = {anim.Dial: "dial", anim.Travel: "flight", anim.RandomTrip: "flight", anim.Landing: "landing",
         anim.Spin: "playing", anim.Opening: "art", anim.Ambient: "art", anim.Closing: "closing"}
# The requests whose picture ends in a move, and the name of what the renderer starts when it is over
AFTER = {anim.Landing: "Spin", anim.Opening: "Ambient", anim.Closing: "Spin"}
SHOWS = ("landing", "playing", "art", "closing")  # the kinds whose show is the one to come back to

HINT = ("Turn MONTH, DAY and YEAR", "Press SELECT to play")  # on the Dial until a knob has been turned once
# The app says SELECT found nothing to play by posting the Dial four times, the lamp off in the first and third,
# within this many seconds. The lamp's two tries are one move of the drawing, so only the first post starts it.
BLINK_SPAN = 0.45

_DROP = object()  # in the queue: forget what is on before taking what follows


def view_of(show):
    """A ShowView as `papermoon` draws it."""
    view = adapter.view(show, band(show.collection)[0], clean=clean_track, kind=KIND_NAMES.get(show.kind))
    return dataclasses.replace(view, saved=show.saved, kept=show.fav)


def _dial_view(show, venue, combined):
    """The show of a Dial as `papermoon` draws it. `combined`: the years of all bands, when several are loaded."""
    if combined is None:
        name = band(show.collection)[0]
    else:
        name = "All bands"
        show = dataclasses.replace(show, collection=show.collection or "TimeMachine")  # a date that no band has
    return adapter.view(dataclasses.replace(show, venue=venue), name)


def _days_and_counts(request):
    """The days with a show in the Dial's month, and the shows of each year that its hills are made of."""
    combined = request.options.get("combined")
    return request.show_days, request.year_counts if combined is None else combined


def _new_dialer(view, days, counts):
    return motion.Dialer(adapter.Posted(view, days, counts), view.date)


class Job:
    """One slow call for `ui-prebuild`, in the form `prebuild.Builder.queue` takes.

    The scene looks at `finished` and never waits for it; then `result` is what `make` returned, unless `failed`.
    """

    view = None  # no text frames are wanted from it

    def __init__(self, kind, make):
        self.kind, self._make = kind, make
        self.finished = threading.Event()
        self.cancelled = self.failed = False
        self.result = None
        self.frames = {}
        self._made = False

    def missing(self):
        return [] if self.cancelled or self._made else [0]

    def build(self, i, ctx):
        self._made = True
        try:
            self.result = self._make()
        except Exception:
            self.failed = True
            raise  # the builder logs the type

    def cancel(self):
        self.cancelled = True


@dataclasses.dataclass(frozen=True, eq=False)
class Message:
    """One post of the app, as the scene gets it."""

    kind: str
    request: object
    name: str
    at: float  # when it was posted, on the app's clock
    venue: str = ""  # a Dial's: the venue, known at once


@dataclasses.dataclass(frozen=True, eq=False)
class Screen:
    """The renderer's request for every picture of the paper look: one class, so that no two of them crossfade.

    With no `message` it is the `after` of another one.
    """

    scene: object
    message: object
    name: str
    after: object = None

    def start(self, shared):
        self.scene.take(self.message)
        return _Run(self, isinstance(shared.get(anim.SHOWN), Screen))


class _Run:
    rate = RATE
    length = None

    def __init__(self, screen, continues):
        self._screen, self.continues = screen, continues

    def frame(self, i):
        screen = self._screen
        packed, part = screen.scene.draw()
        # A run with a length hands over to `after`, or ends and leaves its last picture on the panel
        if part.still or (screen.after is not None and not part.moving):
            self.length = i + 1
        screen.scene.count(self, screen.name, i, part.still)
        return anim.Frame(None, packed=packed)


class Part:
    """What is on screen: a subclass for each kind of screen.

    `picture(now)` returns the float RGB picture at `now` and leaves the three facts below as they are in it.
    """

    kind = ""  # the screen it is, for what a later message makes of it
    night = None  # the Night on show
    moving = False  # a move is under way, which `after` waits for
    still = False  # the picture will not change any more

    def picture(self, now):
        raise NotImplementedError

    def cancel(self):
        """The part goes: cancel the jobs it asked for."""


class DialPart(Part):
    """The Dial. The app posts one date at a time; the Dialer turns from each to the next and keeps the time."""

    kind = "dial"

    def __init__(self, dialer):
        self.dialer = dialer
        self._drawn = None  # the time of the last picture
        self._blinked = -math.inf  # the time of the post that last began a blink
        self._words = {}
        self._song = self._moon = None  # the song that plays on elsewhere, and the Night its small moon comes from

    def post(self, message, fresh):
        """Bring the Dial to what `message` says. `fresh`: the Dial was not on, so there is nothing to blink."""
        request = message.request
        view = _dial_view(request.show, message.venue, request.options.get("combined"))
        days, counts = _days_and_counts(request)
        dialer = self.dialer
        if view.date != dialer.now["st"].v.date:
            dialer.s.take(view, days, counts)
            dialer.turn(view.date, request.hot)
        else:
            self._correct(view, days, counts)
            if request.hot is not None:
                dialer.hot = request.hot
        if request.options.get("flash_off") and message.at - self._blinked > BLINK_SPAN:
            self._blinked = message.at
            if not fresh:
                dialer.blink()
        self._words = {"label": "Today in history" if request.options.get("top_left") else None,
                       "say_over": HINT if request.options.get("hint") else None}
        self._set_moon(request.show, request.options.get("now_playing"))

    def _correct(self, view, days, counts):
        """Take in what was learned about the date on show. A turn would roll the reels and drive the bus for a
        date that did not change, so the Dialer's state is replaced where it stands."""
        dialer = self.dialer
        shows, now = dialer.s, dialer.now
        facts = (view, frozenset(days), dict(counts))
        if facts == (shows.v, shows.lit, shows.counts):
            return
        heart_only = facts == (dataclasses.replace(shows.v, kept=view.kept), shows.lit, shows.counts)
        shows.take(view, days, counts)
        if heart_only:  # a heart changes nothing of the stage
            now["st"].v = dataclasses.replace(now["st"].v, kept=view.kept)
            return
        dialer.now = new = dialer._state(view.date)
        if dialer.old is now:
            dialer.old = new
        if dialer.face is now["st"]:
            dialer.face = new["st"]

    def _set_moon(self, show, playing):
        song = None
        if playing is not None and (playing.collection, tuple(playing.date)) != (show.collection, tuple(show.date)):
            view = view_of(playing)
            song = (view.code, view.date, view.track, view.n)
        if song == self._song:
            return
        self._song = song
        self._moon = adapter.stage(view, self._moon) if song else None
        # `papermoon` keeps the words by the identity of the small moon's Night, which stays the same for the next
        # song of a show and may be reused for a new one: what it kept has to go.
        self.dialer.now["st"].shelf = core.Shelf(32)

    def picture(self, now):
        dt = 0.0 if self._drawn is None else (now - self._drawn) * 20  # the Dialer counts twentieths of a second
        self._drawn = now
        image = self.dialer.frame(dt, now=self._moon, **self._words)
        self.night = self.dialer.now["st"]
        return image


class Scene:
    """What is on screen, and the queue of what was posted. `put` is for `ui-app`, all else for `ui-renderer`."""

    def __init__(self, builder, clock, today):
        self.builder, self.clock, self.today = builder, clock, today
        self._queue = collections.deque()
        self._lock = threading.Lock()  # for the queue only; nothing is drawn under it
        self.part = None
        # What is known when nothing is on any more: kept over a drop
        self.last = None  # the newest message that was not a saving notice
        self.dial = None  # the newest Dial message
        self.show, self.state = None, "play"  # the show last shown, and its state
        self.kept_night = None  # the Night of the last Playing
        self.picture, self.night = None, None  # the last float picture, and the Night on it
        self.t0 = self.up = 0.0  # since when the record has turned, and since when Playing has been up
        self._minute = None  # the pictures counted for the next line in the log

    # ---- the queue

    def put(self, message=None, drop=False):
        """Queue `message`. With `drop`, everything queued goes first, and the scene is to forget what is on."""
        with self._lock:
            if drop:
                self._queue.clear()
                self._queue.append(_DROP)
            if message is not None:
                self._queue.append(message)

    def take(self, message):
        """Apply what was queued up to `message`, which is None for an `after`: that one takes no message."""
        with self._lock:
            marked = bool(self._queue) and self._queue[0] is _DROP
            if marked:
                self._queue.popleft()
            batch = []
            if message in self._queue:
                while not batch or batch[-1] is not message:
                    batch.append(self._queue.popleft())
        try:
            if marked:
                self.drop()
            if not batch and self.part is None:  # applied before, and gone since (a wake, a failure)
                if message is not None:
                    batch = [message]
                elif self.show is not None:  # an `after` with nothing on goes back to the show
                    batch = [Message("playing", anim.Spin(self.show, self.state), "Spin", self.clock())]
            for each in batch:
                self._apply(each)
        except Exception:
            self.drop()
            raise

    def drop(self):
        """Nothing is on: what comes next is drawn as on a fresh screen."""
        part, self.part, self._minute = self.part, None, None
        if part is not None:
            part.cancel()

    def _apply(self, message):
        kind = message.kind
        if kind != "saving":
            self.last = message
        if kind in SHOWS:  # noted before the part is made: an `after` needs it when that fails
            self.show, self.state = message.request.show, getattr(message.request, "state", "play")
        getattr(self, "_to_" + kind)(message)

    def _bring(self, part):
        """`part` comes on in place of what was there."""
        if self.part is not None:
            self.part.cancel()
        self.part = part

    # ---- one method for each kind of message: it sets `part`, or tells the part that is on

    def _to_dial(self, message):
        """The Dial comes on, or turns to the message's date."""
        last, self.dial = self.dial, message
        fresh = self.part is None or self.part.kind != "dial"
        if fresh:
            if self.part is not None and self.part.kind in ("playing", "art"):  # only a knob opens it from these
                dialer = self._dialer_ahead() or self._playing_dialer(last)
            else:
                request = message.request
                view = _dial_view(request.show, message.venue, request.options.get("combined"))
                dialer = _new_dialer(view, *_days_and_counts(request))
                dialer.hot, dialer.dir = request.hot, request.direction
            self._bring(DialPart(dialer))
        self.part.post(message, fresh)

    def _dialer_ahead(self):
        """The Dialer of the show that plays, made before a knob asks for it, or None."""
        return None  # nothing is made ahead yet

    def _playing_dialer(self, last):
        """A Dialer at the show that plays, for the turn away from it. `last`: the Dial message before, if any."""
        combined, days, counts = None, (), {}
        if last is not None:
            combined = last.request.options.get("combined")
            days, counts = _days_and_counts(last.request)
        return _new_dialer(_dial_view(self.show, self.show.venue, combined), days, counts)

    def _to_flight(self, message):
        """The flight to another date: a Travel, or a RandomTrip."""
        raise NotImplementedError("the paper look's flight")

    def _to_landing(self, message):
        """The flight comes down on its show."""
        raise NotImplementedError("the paper look's landing")

    def _to_playing(self, message):
        """Playing, in any of its states."""
        raise NotImplementedError("the paper look's Playing")

    def _to_saving(self, message):
        """A saving notice, over Playing or the Dial."""
        raise NotImplementedError("the paper look's saving")

    def _to_art(self, message):
        """The rose: opening on an Opening, then open."""
        raise NotImplementedError("the paper look's rose")

    def _to_closing(self, message):
        """The rose closes, back to Playing."""
        raise NotImplementedError("the paper look's closing")

    # ---- drawing

    def draw(self):
        """One picture of what is on, as the panel takes it, and the part it is of."""
        try:
            part = self.part
            self.picture = part.picture(self.clock())
            self.night = part.night
            return core.to565(self.picture), part
        except Exception:
            self.drop()
            raise

    def count(self, run, name, i, still):
        """Count picture `i` of `run` and log a line once a minute. A still picture ends the count with no line."""
        if still:
            self._minute = None
            return
        now = self.clock()
        if self._minute is None:
            self._minute = _Minute(run, i, now)
        elif self._minute.add(run, i, now):
            LOG.info("paper: %s %s", name, self._minute.line(now))
            self._minute = _Minute(run, i, now)


class _Minute:
    """The pictures since the one that began the count."""

    def __init__(self, run, i, now):
        self.since = self.at = now
        self.run, self.i = run, i
        self.pictures = self.late = 0
        self.slowest = 0.0

    def add(self, run, i, now):
        """Count one picture; True when the minute is full."""
        if run is self.run or run.continues:  # only then do the numbers go on, and one passed over was late
            self.late += max(0, i - self.i - 1)
        self.slowest = max(self.slowest, now - self.at)
        self.run, self.i, self.at = run, i, now
        self.pictures += 1
        return now - self.since >= MINUTE

    def line(self, now):
        rate = self.pictures / (now - self.since)
        return f"{rate:.1f} a second, {self.late} late, slowest {self.slowest * 1000:.0f} ms"


class Front:
    """The renderer as the app sees it in the paper look. All on `ui-app`; what it does not name is the renderer's."""

    def __init__(self, renderer, builder, clock, venue_of, today):
        self._renderer, self._clock, self._venue_of = renderer, clock, venue_of
        self.scene = Scene(builder, clock, today)
        self._paper = False  # the request before this one was a paper one
        self._asleep = False

    def __getattr__(self, name):
        return getattr(self._renderer, name)

    def post(self, request, knob=False):
        self._renderer.post(self._queued(request), knob)

    def wake(self, request=None):
        if request is not None:
            request = self._queued(request)  # still as asleep: what was posted in the dark is not drawn first
        self._asleep = False
        self._renderer.wake(request)

    def sleep(self):
        self.scene.put(drop=True)
        self._asleep = True
        self._renderer.sleep()

    def _queued(self, request):
        """The request to give to the renderer for `request`. Its message is queued before the renderer has it."""
        kind = self._kind(request)
        self._paper = kind is not None
        if kind is None:
            self.scene.put(drop=True)
            return request
        name = getattr(request, "name", type(request).__name__)
        venue = self._venue(request) if kind == "dial" else ""
        message = Message(kind, request, name, self._clock(), venue)
        self.scene.put(message, drop=self._asleep)  # asleep, nothing takes: only the newest is kept
        after = AFTER.get(type(request))
        return Screen(self.scene, message, name, after and Screen(self.scene, None, after))

    def _kind(self, request):
        if type(request) is anim.Static and request.about is not None and self._paper:
            return "saving"  # over a menu or a notice it stays a screen of today's
        return KINDS.get(type(request))

    def _venue(self, request):
        """A Dial that has not come to rest carries no venue; the paper one shows it at once when it is known."""
        show = request.show
        month, day, year = show.date
        if show.venue or day not in request.show_days:
            return show.venue or ""
        return self._venue_of(f"{year:04}-{month:02}-{day:02}")
