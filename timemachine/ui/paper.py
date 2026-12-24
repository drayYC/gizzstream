"""The paper look: what the app posts, drawn by `papermoon`.

`Front` stands between the app and the renderer, on `ui-app`. It turns the posts the paper look draws into
`Screen` requests and queues a `Message` for each; every other request goes on as it is. `Scene` is what is on
screen. It lives on `ui-renderer`, where a Screen's run takes the messages and draws. The renderer keeps the
newest request only, so the queue is what makes sure that no knob turn and no landing is lost. It is all the
two threads share, apart from the one reference `scene.night`.
"""
import collections
import dataclasses
import functools
import logging
import math
import threading

import numpy as np

from timemachine.ui import anim
from timemachine.ui.papermoon import adapter, core, favorites, motion, trip
from timemachine.ui.papermoon.night import layer
from timemachine.ui.papermoon.playing import playing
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

SAVE_HOLD = "HOLD: SAVE SHOW"  # the bar's words for the hold that ends in a saving notice
# The app takes the bar down after a hold that fired too, about 0.45 s after it came up: only a release well before
# that says the hold was let go
LET_GO = 0.3
NOT_ADDED = "Couldn't add it"

LAMPS = {"pause": 0.38, "stop": 0.0, "ended": 0.0}  # how bright the lamp of Playing is; in any other state, 1
# The sign and the words in place of the song, while the music stands
STANDING = {"pause": ("Paused", None), "stop": ("Stopped", "PLAY starts over"),
            "ended": ("The end", "PLAY to hear it again")}
STAGE = ("code", "band", "date", "venue", "kind", "room", "flac", "saved", "part")  # what `adapter.same_stage` compares
STAGE_LATE = 1.0  # seconds the stage on show stays at most while the next one is made aside
SETTLED = -math.inf  # since when a lamp or a sign that did not have to move has been as it is
# Seconds of flight before the stage of the show is made: the street falls away in them, a move that gets the box to itself
FLIGHT_ALONE = 0.45
LANDING_LATE = 5.0  # seconds the flight waits at most for that stage, once the sound is ready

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


def _empty_shelf(night):
    """Forget what `papermoon` kept for `night`, but for the postmark: that one is never cut on `ui-renderer`."""
    mask = night.shelf.have.get("postmark")
    night.shelf = core.Shelf(32)
    if mask is not None:
        night.shelf.have["postmark"] = mask


def _on_stage(view, night):
    """The Night for `view`: `night` itself when its stage can stay, else one made now."""
    if night is not None and night.v.N != view.N:
        _empty_shelf(night)  # what `papermoon` kept of the strip is not keyed by the number of songs
    return adapter.stage(view, night)


def _made_stage(view):
    night = adapter.stage(view)
    playing(night, 0.0)  # its town, its sign and its words are drawn with it, off the renderer's thread
    return night


def _lay_far_town(night):
    """Put the far town where `trip.Trip` looks for that piece of the landing: Playing draws lit windows in it and
    the landing's own far piece does not, so they would all come on at once when Playing takes over."""

    def draw(img):
        far, _, _, _, dots = night.town()
        far.lay(img)
        if dots is not None:
            core.over(img, night.c(0.12), dots * 0.8)

    night.keep(("rise", "far", 0.0), lambda: layer(draw))


def _prepared(view, night):
    """The Night of a landing with every piece of it drawn, off the renderer's thread. `night` None: a new one."""
    night = night or adapter.stage(view)
    _lay_far_town(night)  # before `prepare`, which would make its own
    trip.Trip(night).prepare()  # it draws on the Night's own shelf, where the flight's Trip finds the pieces
    return night


def _minutes(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _row(view, state, seek):
    """What Playing shows in `state`: (the lamp, the notice on the sign, words in place of the song, the song's
    number and the place in it for the strip). None: what the show itself says."""
    lamp = LAMPS.get(state, 1.0)
    if seek:
        delta, place, length = seek
        words = f"{_minutes(place)} of {_minutes(length)}" if length else _minutes(place)
        return lamp, f"{delta:+.0f} sec", words, None, place / length if length else None
    if state in STANDING:
        n, frac = {"stop": (1, 0.0), "ended": (view.N, 1.0)}.get(state, (None, None))
        return (lamp, *STANDING[state], n, frac)
    return lamp, "Offline. Waiting." if view.offline else None, None, None, None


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

    bar_rows = 24  # the hold bar is a strip of paper, higher than today's bar

    def hold_bar(self, blend, text, frac):
        return self.scene.held(blend, text, frac)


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


class Saving:
    """A saving notice over Playing or the Dial, until the app posts that screen again."""

    def __init__(self, message):
        self.at = message.at
        about = message.request.about
        self.failed = about == "failed"
        self.hint = "" if self.failed else about  # how the copy will go
        self._mask = self._of = None  # the postmark, and the show it is of

    def picture(self, night, now, draw):
        """The notice of a show that was kept, at `now`. `draw(date, kept, heart_r, flip)`: the screen under it.

        With no postmark at hand the date stays and the heart comes on when the mark would have landed there.
        """
        s = now - self.at
        if self._marked(night, s):
            return favorites.saving(night, s, draw)
        flip = min(1.0, (s + 0.034) / 0.23, max(0.0, (favorites.LENGTH - s) / 0.23))  # as `favorites.saving` turns it
        return draw(date=True, kept=s >= favorites.HOME, heart_r=5.2, flip=flip)

    def _marked(self, night, s):
        """Whether the postmark is on `night`'s shelf. `favorites.saving` cuts it when it is not, which takes far
        longer than a picture may; the shelf also loses things, so what was seen there once is held here."""
        of = night.v.code, night.v.date
        if s < favorites.FLY and (self._mask is None or self._of != of):
            mask = night.shelf.have.get("postmark")  # once it has flown, a mark that comes is too late
            if mask is not None:
                self._mask, self._of = mask, of
        if self._mask is None or self._of != of:
            return False
        night.keep("postmark", lambda: self._mask)
        return True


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

    def current(self, now):
        """The part that draws at `now`: one that has run out puts the next one on."""
        return self

    def leave(self):
        """A saving notice is coming, and it goes over Playing or the Dial only: a part that is neither puts
        Playing on at once."""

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
        self._saving = None

    def save(self, saving):
        self._saving = saving

    def post(self, message, fresh):
        """Bring the Dial to what `message` says. `fresh`: the Dial was not on, so there is nothing to blink."""
        self._saving = None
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
        _empty_shelf(self.dialer.now["st"])

    def picture(self, now):
        dt = 0.0 if self._drawn is None else (now - self._drawn) * 20  # the Dialer counts twentieths of a second
        self._drawn = now
        saving = self._saving
        words = self._words
        if saving is not None:
            say = (NOT_ADDED, "") if saving.failed else (favorites.ADDED, saving.hint)
            words = {**words, "say_over": say}

        def draw(flip=None, **date):  # the Dial's notice has no sign to turn
            nonlocal dt
            image = self.dialer.frame(dt, now=self._moon, **words, **date)
            dt = 0.0  # the mark in flight takes two drawings of one picture, and the time passes once
            return image

        self.night = self.dialer.now["st"]
        if saving is None or saving.failed:
            return draw()
        return saving.picture(self.night, now, draw)


class FlightPart(Part):
    """The way to a show, as one `trip.Trip`: the flight while the show is loaded, then the landing on its stage.
    Its frames are twentieths of a second by the clock, so it is as long on a slow box as on a fast one."""

    kind = "flight"
    moving = True

    def __init__(self, scene, view, days=(), counts=None, label=None):
        self.scene, self.start = scene, scene.clock()
        self.of = view.code, view.date  # the show the flight is to
        self.view = view  # what the flight was started with, then what the landing says
        self.latest = view  # the last thing said of the show
        self.trip = trip.Trip(adapter.stage(view), scene.today().year, days, counts, label)
        self.night = self.trip.st
        self.landed = None  # when the sound was ready: the time of the first landing post
        self.land = None  # the frame the landing starts at
        self._down = False  # the stage of the landing is on
        self._job = self._asked = None  # the stage being made aside, and the view it is for

    def landing(self, view, at):
        """The sound is ready and the whole view of the show is known."""
        if self.landed is None:
            self.landed = at
        self.view = view
        self.say(view)
        if self.land is None:  # later, a stage made aside would come too late for the landing
            self._ask()

    def say(self, view):
        """`view` says more of the show: what needs no other stage goes on at once, the rest with Playing."""
        self.latest = view
        if self._down:
            self._put_words()

    def cut(self, view, state="play", seek=None):
        """Playing comes on at once, without the landing."""
        job = self._job
        ready = job is not None and job.finished.is_set() and not job.failed and adapter.same_stage(self._asked, view)
        self.scene.play(_on_stage(view, job.result if ready else self.trip.st), state, seek)

    def leave(self):
        self.cut(self.latest)

    def cancel(self):
        if self._job is not None:
            self._job.cancel()

    def _ask(self):
        """Have the stage of `view` made aside, unless the job that is out is for it."""
        if self._job is not None:
            if adapter.same_stage(self._asked, self.view):
                return
            self._job.cancel()
        night = self.trip.st if adapter.same_stage(self.trip.st.v, self.view) else None
        self._job, self._asked = Job("stage", functools.partial(_prepared, self.view, night)), self.view
        self.scene.builder.queue(self._job)

    def _come_down(self):
        """The landing's stage takes over from the flight's. When the job for it is late or has failed, it is made
        here, and its pieces are drawn as the landing comes to them."""
        job = self._job
        ready = job.finished.is_set() and not job.failed
        night = job.result if ready else self.trip.st
        if not adapter.same_stage(night.v, self.view):
            night = adapter.stage(self.view)
        _lay_far_town(night)  # it is there already when the job got that far
        self.trip.st = self.night = night
        self._down = True
        self._put_words()

    def _put_words(self):
        night = self.trip.st
        view = self.latest if adapter.same_stage(night.v, self.latest) else self.view
        if view == night.v or not adapter.same_stage(night.v, view):
            return
        night.v = view
        # What is kept under a key that does not name all of the view. Only these: the pieces of the landing stay.
        for key in [key for key in list(night.shelf.have) if key[0] in ("words", "name")]:
            night.shelf.have.pop(key, None)

    def _frames(self, now):
        return (now - self.start) * 20

    def current(self, now):
        if self.land is None or self._frames(now) < trip.Trip.length(self.land):
            return self
        if not self._down:
            self._come_down()
        # The record and the weather go on from where the landing has them: they have turned since the flight began
        self.scene.play(self.trip.st, t0=self.start)
        self.scene.part.update(self.latest, "play", None)
        return self.scene.part

    def picture(self, now):
        i = self._frames(now)
        if self._job is None and now - self.start >= FLIGHT_ALONE:
            self._ask()
        if self.land is None and self.landed is not None:
            if self._job.finished.is_set() or now - self.landed >= LANDING_LATE:
                self.land = max(trip.SHORT, i)
        if not self._down and self.land is not None and i >= self.land:
            self._come_down()
        return self.trip.frame(i, self.land)


class PlayingPart(Part):
    """Playing, in all its states. Its two clocks are on the scene: `t0`, since when the record has turned, and
    `up`, since when Playing has been up."""

    kind = "playing"

    def __init__(self, scene, night, state, seek):
        self.scene, self.night = scene, night
        self.state, self.seek = state, seek
        self.stood = None if state == "play" else scene.clock()  # when the record and the weather stopped
        lamp, notice = _row(night.v, state, seek)[:2]
        self._lamp = lamp, lamp, SETTLED  # from, to, since when
        self._notice = notice, SETTLED  # the words, since when
        self._song, self._song_after = (night.v.n, night.v.track), 0.0  # the seconds of Playing before the song
        self._wanted = None  # (job, view, state, seek, when first asked): the stage that is to take over
        self._kept = None  # the last picture, and what it shows
        self._saving = None

    def save(self, saving):
        """The lamp, the clocks and the strip stay as they are under the notice."""
        self._saving, self._kept = saving, None

    def update(self, view, state, seek):
        """A post of the app. A new song, place, progress or heart goes onto the stage that is on; anything else
        takes a new stage, which is made aside."""
        now = self.scene.clock()
        if self._saving is not None:  # the state's own words turn in again, from the show's line
            self._saving, self._notice = None, (self._notice[0], now)
        on = self.night.v
        if adapter.same_stage(on, view):
            self._drop_wanted()
        else:
            self._want(view, state, seek, now)
            if (view.code, view.date) != (on.code, on.date):
                return  # another show: what is on is drawn on as it was
            view = dataclasses.replace(view, **{name: getattr(on, name) for name in STAGE})
        self.night = _on_stage(view, self.night)
        self._set(state, seek, now)

    def _want(self, view, state, seek, now):
        asked = now
        if self._wanted is not None:
            job, wanted, _, _, asked = self._wanted
            if not adapter.same_stage(wanted, view):
                self._drop_wanted()
        if self._wanted is None:
            job = Job("stage", functools.partial(_made_stage, view))
            self.scene.builder.queue(job)
        self._wanted = job, view, state, seek, asked

    def cancel(self):
        self._drop_wanted()

    def _drop_wanted(self):
        """The stage that was to take over is not wanted any more."""
        if self._wanted is not None:
            self._wanted[0].cancel()
            self._wanted = None

    def _take_over(self, now):
        """The new stage comes on when it is made; when it is late or has failed, it is made here."""
        job, view, state, seek, asked = self._wanted
        ready = job.finished.is_set() and not job.failed
        if not ready and not job.failed and now - asked < STAGE_LATE:
            return
        another = (view.code, view.date) != (self.night.v.code, self.night.v.date)
        night = _on_stage(view, job.result if ready else None)
        self._drop_wanted()
        self.night = self.scene.kept_night = night
        if another:  # its record, its sign and its song start here
            self.scene.t0 = self.scene.up = now
            self.stood = None
            self._song, self._song_after = (view.n, view.track), 0.0
        self._set(state, seek, now)

    def _set(self, state, seek, now):
        """Take in the state of the stage on show: what stands, what moves and what turns from now on."""
        self.state, self.seek = state, seek
        if state != "play":
            if self.stood is None:
                self.stood = now
        elif self.stood is not None:
            self.scene.t0 += now - self.stood
            self.stood = None
        song = self.night.v.n, self.night.v.track
        if song != self._song:
            self._song, self._song_after = song, self._at(now) - self.scene.up
        lamp, notice = _row(self.night.v, state, seek)[:2]
        if lamp != self._lamp[1]:
            self._lamp = self._lit(now), lamp, now
        if notice != self._notice[0]:
            self._notice = notice, now

    def _at(self, now):
        return now if self.stood is None else self.stood

    def _lit(self, now):
        was, want, since = self._lamp
        return want if was == want else motion.lamp(was, want, now - since)

    def picture(self, now):
        if self._wanted is not None:
            self._take_over(now)
        st, at = self.night, self._at(now)
        _, notice, words, n, frac = _row(st.v, self.state, self.seek)
        turn, flip = motion.sign(at - self.scene.up, len(st.turns))
        if notice:
            flip = motion.notice(now - self._notice[1])
        lamp = self._lit(now)
        page = motion.page(at - self.scene.up - self._song_after)
        saving = self._saving
        if saving is not None and saving.failed:
            notice, flip = NOT_ADDED, motion.notice(now - saving.at)
        added = saving is not None and not saving.failed
        self.still = (self.stood is not None and self._wanted is None and now - self._lamp[2] >= motion.LAMP
                      and (now - saving.at >= favorites.LENGTH if added else flip >= 1))
        if added:
            draw = functools.partial(playing, st, at - self.scene.t0, turn, page=page, notice=favorites.ADDED,
                                     foot=saving.hint or words, lamp=lamp, frac=frac, n=n)
            return saving.picture(st, now, draw)
        shown = st, st.v, at - self.scene.t0, turn, flip, page, notice, lamp, words, n, frac
        # A still picture that a post did not change is the one already drawn
        if not self.still or self._kept is None or self._kept[0] != shown:
            image = playing(st, at - self.scene.t0, turn, flip, page=page, notice=notice, lamp=lamp, foot=words,
                            frac=frac, n=n)
            self._kept = shown, image
        return self._kept[1]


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
        view = view_of(message.request.show)
        part = self.part
        if part is not None and part.kind == "flight" and part.of == (view.code, view.date):
            return
        days, counts = (), None  # the street is the Dial's that is on
        if part is not None and part.kind == "dial":
            days, counts = part.dialer.s.lit, part.dialer.s.counts
        label = "Random show" if isinstance(message.request, anim.RandomTrip) else None
        self._bring(FlightPart(self, view, days, counts, label))

    def _to_landing(self, message):
        """The flight comes down on its show. With no flight to it on, one starts that has no street."""
        view = view_of(message.request.show)
        part = self.part
        if part is None or part.kind != "flight" or part.of != (view.code, view.date):
            part = FlightPart(self, view)
            self._bring(part)
        part.landing(view, message.at)

    def _to_playing(self, message):
        """Playing, in any of its states."""
        request = message.request
        view = view_of(request.show)
        part = self.part
        if part is not None and part.kind == "flight" and part.of == (view.code, view.date):
            if part.landed is not None and request.state == "play" and not request.seek:
                part.say(view)  # the landing goes on
            else:
                part.cut(view, request.state, request.seek)
        elif part is None or part.kind != "playing":
            self.play(_on_stage(view, self.kept_night), request.state, request.seek)
        else:
            self.part.update(view, request.state, request.seek)

    def play(self, night, state="play", seek=None, t0=None):
        """Playing comes on, on `night`. With `t0` the record and the weather go on from then; the sign and the
        song's pages start now."""
        now = self.clock()
        self.t0 = now if t0 is None else t0
        self.up = now
        self.kept_night = night
        self._bring(PlayingPart(self, night, state, seek))

    def _to_saving(self, message):
        """A saving notice, over Playing or the Dial."""
        if self.part is None:  # nothing is on: the screen it was posted over comes first
            self._apply(self.last)
        if self.last.kind == "flight":  # cut short, so its show is the one that is up from here on
            self.show, self.state = self.last.request.show, "play"
        self.part.leave()
        self.part.save(Saving(message))

    def _to_art(self, message):
        """The rose: opening on an Opening, then open."""
        raise NotImplementedError("the paper look's rose")

    def _to_closing(self, message):
        """The rose closes, back to Playing."""
        raise NotImplementedError("the paper look's closing")

    # ---- drawing

    def held(self, blend, text, frac):
        """The picture on show under the hold bar, as the panel takes it. `blend`: what the renderer shows when
        that is not the scene's own last picture, as between two looks. A hold may come right after a drop or a
        failure, so the picture and the Night may be old, or not there at all."""
        if blend is not None:
            under = np.array(blend, np.float32)
        elif self.picture is not None:
            under = self.picture.copy()  # the next picture may be made from it, so the bar is drawn on a copy
        else:
            under = np.zeros((core.H, core.W, 3), np.float32)
        night = self.night or adapter.stage(adapter.face("", "TimeMachine"))
        return core.to565(trip.hold(under, night, text, frac))

    def draw(self):
        """One picture of what is on, as the panel takes it, and the part it is of."""
        try:
            now = self.clock()
            part = self.part.current(now)
            self.picture = part.picture(now)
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
        self._mark = None  # the job that cuts a postmark, and when the hold bar it is for came up

    def __getattr__(self, name):
        return getattr(self._renderer, name)

    def hold(self, text):
        """The postmark takes a quarter of a second to cut on the box, so it is asked for while YEAR is held."""
        if text == SAVE_HOLD and self._paper and not self._asleep:
            night = self.scene.night  # one read: the scene replaces it on its own thread
            if night is not None:
                job = Job("postmark", functools.partial(favorites.prepare, night))
                self.scene.builder.queue(job)
                self._mark = job, self._clock()
        self._renderer.hold(text)

    def release(self):
        if self._mark is not None:
            job, since = self._mark
            if self._clock() - since < LET_GO:
                job.cancel()
            self._mark = None
        self._renderer.release()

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
