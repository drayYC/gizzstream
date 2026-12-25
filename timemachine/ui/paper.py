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
from timemachine.ui.paper_lists import (CodePart, CollectingPart, home, InfoPart, ListPart, MessagePart, Part,
                                        PlainPart, said, SAYS, VolumePart)
from timemachine.ui.papermoon import adapter, core, favorites, messages, motion, program, record, trip
from timemachine.ui.papermoon.night import layer, Night
from timemachine.ui.papermoon.playing import playing
from timemachine.ui.papermoon.rose import Rose  # noqa: F401  (still looked up here, as `paper.Rose`)
from timemachine.ui.screens import ShowView
from timemachine.ui.text import KIND_NAMES, clean_track
from timemachine.ui.theme import band

LOG = logging.getLogger(__name__)

RATE = 30  # pictures a second; the renderer's own steps lower it on a slow box
MINUTE = 60.0  # seconds between two lines in the log about how fast the pictures come

# What each request is to the scene. A Static is a saving notice only in some places: see `Front._kind`.
KINDS = {anim.Dial: "dial", anim.Travel: "flight", anim.RandomTrip: "flight", anim.Landing: "landing",
         anim.Spin: "playing", anim.Opening: "art", anim.Ambient: "art", anim.Closing: "closing", anim.ListMenu: "list",
         anim.Boot: "message", anim.Collecting: "collecting", anim.ShutDown: "message"}
# the kinds laid over a screen, which is kept under them and comes back
COVERS = ("list", "message", "volume", "info", "code", "collecting")
# The pictures the renderer must not fade into from another one: a phone has to read the code, and Collecting has
# its own way in
CUT_TO = ("code", "collecting")
# The messages before the box goes off or starts again: the moon sets, and then the renderer puts the light out
GOOD_NIGHT = ("see-you", "right-back")
# The messages after which the screen under them can not come back. "didnt-load" is one because its flight has
# failed: SELECT asks for the same show again, and a kept flight would pass for that journey and start none
LETS_GO = ("starting", "looking", "loading", "switching", "didnt-load")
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
STILL_AFTER = 15.0  # seconds of flight without sound before the band line says so
STILL_LOADING = "Still loading"
# Seconds of Playing before the Dial and the art are made ahead: a box that is being worked leaves Playing again before
AHEAD = 1.2
ART_FROM = 6.0  # a scene's own time when it comes on: at 0 the art has hardly begun
SLOW_LIMIT = 3  # scenes left out as too slow that turn the full-screen art off until the next start
FROM_MOON = record.MX, record.MY, record.MR  # where the record opens the art from Playing: its middle and size
FROM_MIDDLE = core.W / 2, core.H / 2, 8.0  # and where it opens one scene onto the next
NO_CHOICE = anim.Art(0, (0, 0), ("rose",))  # for a show that no request has said a choice of scenes for

_DROP = object()  # in the queue: forget what is on before taking what follows


def _said(data):
    """The kind of a request by what it says, or None: the renderer gets one that says nothing as it is."""
    if not isinstance(data, anim.Said):
        return None
    if data.kind in ("volume", "info", "code"):
        return data.kind
    return "message" if data.kind in SAYS else None


def _told(kind, request):
    """The fields of the `Screen` for `request` that differ from its own: what the renderer is told of the picture."""
    if kind == "message" and said(request).kind in GOOD_NIGHT:
        return {"crossfades": False, "moves_tier": False, "dark_after": True}
    return {"crossfades": False} if kind in CUT_TO else {}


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


def _first_dial(make):
    """A Dialer with its first picture drawn, so that the first turn of a knob finds what that picture needs."""
    dialer = make()
    dialer.frame(0.0)
    return dialer


def trial():
    """Draw one Dial of a fixed show down to the bytes the panel takes, and return them.

    For the start of the program: a module, a font, a drawing or a packing that is broken raises here, while the box
    can still come up in today's look. It takes the same calls as the app's first Dial, on the caller's thread.
    """
    venue = "Barton Hall, Cornell University"
    view = _dial_view(ShowView("GratefulDead", (5, 8, 1977), venue), venue, None)
    dialer = _new_dialer(view, (7, 8, 9), {1976: 41, 1977: 60, 1978: 81})
    return core.to565(dialer.frame(0.0)).astype(">u2").tobytes()


def _bloom(name, view, stops=None):
    """The scene `name` of the song of `view`, and its first picture, which the record opens onto. It has a Night
    of its own: the one on stage changes while it plays, and some scenes keep reading theirs. `stops(view)` gives
    the stops of the drive, read now; without it the drive has this show alone."""
    scene = program.make(name, Night(view), stops(view) if name == "drive" and stops else None)
    return scene, scene.draw(ART_FROM)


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
    A job `put_off` before it began makes nothing and ends like any other; on one that has begun it has no effect.
    So does a job whose `off` says, as it is about to begin, that what it makes may not be made.
    """

    view = None  # no text frames are wanted from it
    off = None

    def __init__(self, kind, make):
        self.kind, self._make = kind, make
        self.finished = threading.Event()
        self.cancelled = self.failed = self.begun = self.put_off = False
        self.result = None
        self.frames = {}
        self._made = False

    def missing(self):
        return [] if self.cancelled or self._made else [0]

    def build(self, i, ctx):
        self._made = True
        # Read here only: from here on the job runs to its end and keeps its result
        if self.put_off or (self.off is not None and self.off()):
            return
        # In this order: the scene cancels and then looks at `begun`, so neither can miss the other
        self.begun = True
        if self.cancelled:
            return
        try:
            result = self._make()
        except Exception:
            self.failed = True
            raise  # the builder logs the type
        if not self.cancelled:
            self.result = result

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
    crossfades: bool = True  # the renderer may fade into it from a picture that is not one of these
    moves_tier: bool = True  # its pictures say how fast the box is; a short move says nothing of that
    dark_after: bool = False  # when its run is over the light goes out

    @property
    def request(self):
        """The app's own request, which is what the app waits to hear of; None for an `after`."""
        return None if self.message is None else self.message.request

    def start(self, shared):
        self.scene.take(self.message)
        return _Run(self, isinstance(shared.get(anim.SHOWN), Screen))

    bar_rows = 24  # the hold bar is a strip of paper, higher than today's bar

    def hold_bar(self, blend, text, frac):
        if self.message is not None and self.message.kind == "code":
            return self.scene.bare(blend)  # no strip ever lies over the Wi-Fi code
        return self.scene.held(blend, text, frac)


class _Run:
    rate = RATE
    length = None
    watch = None

    def __init__(self, screen, continues):
        self._screen, self.continues = screen, continues

    def frame(self, i):
        screen = self._screen
        packed, part = screen.scene.draw()
        self.watch = part.watch
        # A run with a length hands over to `after`, or ends and leaves its last picture on the panel
        if part.still or (screen.after is not None and not part.moving):
            self.length = i + 1
        screen.scene.count(self, screen.name, i, part.still)
        # with no packed picture it is today's, which the renderer dithers as it does in today's look
        return anim.Frame(part.image if packed is None else None, packed=packed)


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

    def back(self, message):
        self._drawn = None  # the time under the cover is no step
        return self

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
        scene.put_off_scene()  # none begins in the flight, also before its stage is asked for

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

    def back(self, message):
        """The sound may have come under the cover, where no landing was posted: Playing of this show says so, and
        the flight lands on it."""
        if message.kind == "playing" and message.request.state == "play" and not message.request.seek:
            view = view_of(message.request.show)
            if self.of == (view.code, view.date):
                self.landing(view, message.at)
        return super().back(message)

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
        self.scene.put_off_scene()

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
        # By the flight's own clock, which a second post of the show and a cover over it leave alone
        if self.landed is None and now - self.start >= STILL_AFTER:
            self.trip.label = STILL_LOADING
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
            self.scene.put_off_scene()
        self._wanted = job, view, state, seek, asked

    def cancel(self):
        self._drop_wanted()

    def back(self, message):
        """Back from under a cover: it goes on for its own show. Another one comes on at once, as on a fresh screen."""
        self.follow(self.scene.clock())
        if message.kind in SHOWS:
            view = view_of(message.request.show)
            if (view.code, view.date) != (self.night.v.code, self.night.v.date):
                return None
        return super().back(message)

    @property
    def waiting(self):
        """Another stage is wanted and is not on yet."""
        return self._wanted is not None

    def follow(self, now):
        """Let the stage that is wanted take over, also while this picture is not the one on show."""
        if self._wanted is not None:
            self._take_over(now)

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
        self.follow(now)
        if self.state == "play" and not self.waiting and now - self.scene.up >= AHEAD:
            self.scene.make_ahead(self.night)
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


class ArtPart(Part):
    """The full-screen art: one scene at a time, the one on screen held in `rose`. It is Playing until the first is
    made; then the record opens onto it from the moon, or it comes as a cut. The record opens from the middle onto
    the next one. Closing runs the record back to Playing."""

    kind = "art"

    def __init__(self, scene, under, opens):
        self.scene = scene
        self.under = under  # the Playing that the art is over: it keeps the stage, the song and the clocks
        self.opens = opens  # the record opens onto the scene, and its time starts after that; else it comes as a cut
        self.rose = None  # the scene on screen, set with the first picture that has it
        self.since = None  # when it came on; None after a cover, until the next picture
        self.closing = None  # when the record began to run back
        self.away = False  # it closes for another show: the scene stays until that stage is made
        self.then = None  # (view, state, seek): what Playing shows after the closing
        self._of = None  # the show the scene is of
        self._key = None  # (its name, the song number it was made for)
        self._first = self._old = None  # the two pictures the record opens between
        self._at = FROM_MOON  # where it opens
        self._plain = None  # the last picture of the art, without a song's name
        self._awaited = None  # after a cover: the key of the scene that was waited for when it came
        self._from = self._back = None  # the two it closes between
        self._reached = 1.0  # how far the record has opened
        self._song = under.night.v.n, under.night.v.track
        self._named = -math.inf  # when the song's name came up

    def close(self, view):
        """Run the record back, from wherever the opening had got to. For another show there is no move."""
        then = view, "play", None
        st = self.under.night
        if self.closing is not None:
            self.then = then
        elif (view.code, view.date) != (st.v.code, st.v.date):
            self.away = self.moving = True
            self.under.update(*then)
        else:
            self.closing, self.then, self.moving = self.scene.clock(), then, True
            self.under.update(*then)  # the picture it closes to says what Playing will say
            self._from, self._back = self.scene.picture, playing(st, 0.0)

    def leave(self):
        if self.rose is None or self.away:
            # Playing is what shows, or it waits for another show's stage, which a new part would not: it goes on
            self.scene.part = self.under
            return
        self.scene.play(self.under.night)
        if self.then is not None:
            self.scene.part.update(*self.then)

    def cancel(self):
        self.under.cancel()

    @property
    def shown(self):
        """The name of the scene on screen, or None."""
        return None if self.rose is None else self._key[0]

    def back(self, message):
        """Back from under a cover: a scene that was on its show, or coming, is there again, open and with no record.
        Its clock starts with the first picture, and a song that changed meanwhile raises no name. One that was
        waited for and is made by now is there too, as a cut. Anything else, also a scene that was closing, is for
        the Playing under it."""
        if message.kind != "art" or self.closing is not None or self.away:
            return self.under.back(message)
        self.under.follow(self.scene.clock())
        view = view_of(message.request.show)
        if (view.code, view.date) != (self.under.night.v.code, self.under.night.v.date):
            return None
        self.opens, self.since, self._song, self._named = False, None, None, -math.inf
        self._awaited = self.scene.awaited(self._key)
        return self

    def current(self, now):
        if self.away:
            self.under.follow(now)
            if self.under.waiting:
                return self
            self.scene.part = self.under
        elif self.closing is not None and motion.closing(now - self.closing)[0] <= 0:
            self.scene.play(self.under.night)
            self.scene.part.update(*self.then)
        return self.scene.part

    def picture(self, now):
        self.watch = None
        if self.closing is not None:
            self.night = self.under.night
            p, turn = motion.closing(now - self.closing)
            return record.through(self.night, self._back, self._from, min(p, self._reached), record.MX, record.MY,
                                  record.MR, turn)
        if not self.away:
            self.under.follow(now)
            v = self.under.night.v
            if self.rose is not None and self._of != (v.code, v.date):
                self.rose, self.opens = None, False
            if self.rose is None and not self._come_on(now):
                self.moving = self.opens and not self.scene.rose_failed
                image = self.under.picture(now)
                self.night = self.under.night
                self._song = self.night.v.n, self.night.v.track  # a name rises over the art only
                return image
        self.night = st = self.under.night
        returned = self.since is None  # back from under a cover: the scene that was on is drawn first
        if returned:
            self.since = now
        s = now - self.since
        opening = self.opens and s < motion.OPEN  # also while one scene opens onto the next
        if not self.away and not self.under.waiting:
            # asked for while the record opens too, and shown after that
            made = self.scene.next_for(st, self._key, opening and self._at == FROM_MIDDLE)
            awaited, self._awaited = self._awaited, None
            if made and not opening:
                if made[0] == awaited:
                    self._key, (self.rose, self._first) = made
                    self.since, self.opens, s = now, False, 0.0
                elif not returned:  # the record opens from the middle onto it
                    self._old, self._at = self._plain, FROM_MIDDLE
                    self._key, (self.rose, self._first) = made
                    self.since, self.opens, s, opening = now, True, 0.0, True
        if opening:
            p, turn = motion.opening(s)
            cx, cy, r0 = self._at
            image = record.through(st, self._old, self._first, p, cx, cy, r0, turn)
            # a change that is closed runs back from the picture on screen, all of which the closing takes
            self._reached = p if self._at == FROM_MOON else 1.0
        else:
            try:
                image = self.rose.draw(ART_FROM + s - (motion.OPEN if self.opens else 0.0))
            except Exception:
                self.scene.fail(self._key[0])
                raise
            self._reached = 1.0
            # one that is left out as too slow is not timed again while it waits for the next
            self.watch = None if self.scene.left_out(self._key[0]) else self.rose
        self.moving = opening or self.away
        self._plain = image
        song = st.v.n, st.v.track
        if self._song is None:
            self._song = song
        elif song != self._song:
            self._song, self._named = song, now
        up = motion.named(now - self._named)
        # a copy: the picture may be one the record opens between, and the next change starts without the name
        return messages.caption(image.copy(), st, up) if up > 0 else image

    def _come_on(self, now):
        """Put the first scene on, if it is made. False: Playing goes on."""
        if self.under.waiting:
            return False
        v = self.under.night.v
        made = self.scene.rose_for(self.under.night)
        if made is None:
            return False
        if self.opens:
            self._old = self.under.picture(now)
        self.rose, self._first = made
        self._key = self.scene.put_on()
        self._of, self.since = (v.code, v.date), now
        return True


class Scene:
    """What is on screen, and the queue of what was posted. `put` is for `ui-app`, all else for `ui-renderer`."""

    def __init__(self, builder, clock, today, visuals=lambda: True, stops=None):
        self.builder, self.clock, self.today = builder, clock, today
        self.visuals = visuals  # whether the full-screen art is on: with it off no scene is made
        self._stops = stops  # for the drive, see `_bloom`
        self._out = set()  # the names of the scenes that were too slow, for every show until the next start
        # Made ahead for one show: the Dial that a knob would open, and the scenes of the art
        self._of = None
        self._dial_job = None
        self._job = None  # of the one scene that is being made
        self._reset_art()
        self._queue = collections.deque()
        self._lock = threading.Lock()  # for the queue only; nothing is drawn under it
        self.part = None
        self.under = None  # the part of the screen that a cover is over, kept to come back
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
                try:
                    self._apply(each)
                except Exception:
                    if each is batch[-1]:
                        raise
                    # the queue has let the later ones go, so they are applied now or never, on a fresh screen
                    self.drop()
                    LOG.exception("paper: %s failed; the rest of the round is applied", each.name)
        except Exception:
            self.drop()
            raise

    def drop(self):
        """Nothing is on: what comes next is drawn as on a fresh screen."""
        part, self.part, self._minute = self.part, None, None
        if part is not None:
            part.cancel()
        self._let_go()
        self._drop_dial()
        self._drop_job()  # the scenes that are made stay, and those that failed stay failed

    def _apply(self, message):
        kind = message.kind
        if kind in COVERS:  # a cover says nothing of the show or of the screen it is over
            getattr(self, "_to_" + kind)(message)
            return
        if kind != "saving":
            self.last = message
        if kind in SHOWS:  # noted before the part is made: an `after` needs it when that fails
            self.show, self.state = message.request.show, getattr(message.request, "state", "play")
        if kind in SHOWS or kind == "flight":
            show = message.request.show
            self._belong((show.collection, tuple(show.date)))
            choice = getattr(message.request, "data", None)
            if isinstance(choice, anim.Art):
                self._choice = choice
        if self.part is not None and self.part.covers:
            self._uncover(message)
        getattr(self, "_to_" + kind)(message)

    # ---- covers, and what is under them

    def _cover(self, message, make):
        """Lay a cover over what is on: `make(night, message)` is the part of it. A cover that is on and takes the
        message is told instead. The screen under it is neither cancelled nor told to leave."""
        part = self.part
        if part is not None and part.covers:
            if part.takes(message):
                part.post(message)
                return
        else:
            self.under, self.part = part, None
        self._bring(make(self._backdrop(), message))

    def _uncover(self, message):
        """A screen is coming: the cover goes, and the part under it is on again if it can take `message`. Then the
        message is applied as if there had been no cover."""
        self.part.cancel()
        self.part = None
        if self.under is None:
            return
        self.part = self.under.back(message)  # one that fails here is still under, so the drop cancels its job
        below, self.under = self.under, None
        if self.part is None:
            below.cancel()

    def _let_go(self):
        """The screen under a cover can not come back."""
        under, self.under = self.under, None
        if under is not None:
            under.cancel()

    def _backdrop(self):
        """The Night of the last screen drawn, or home when there was none."""
        return self.night or home()

    # ---- what is made ahead

    def make_ahead(self, night):
        """For the show on `night`, which plays: the Dial, asked for once, and then the scene that the art would
        open with now."""
        if self._dial_job is None:
            self._dial_job = self._ask("dial", functools.partial(_first_dial, self._playing_dialer(self.dial)))
        self._harvest()
        self._wish_for(self._opening(), night.v, at_once=False)

    def rose_for(self, night):
        """(the scene, its first picture) that the art opens with for the show on `night`, when they are made, else
        None. Asks for them if nothing has."""
        self._harvest()
        key = self._opening()
        self._wish_for(key, night.v, at_once=True)
        return self._kept.get(key)

    @property
    def rose_failed(self):
        """No scene of the choice is left to try."""
        return self._first_of(self._choice.names + self._choice.spare) is None

    def put_on(self):
        """The scene that `rose_for` gave is on screen. Its (name, song number)."""
        self._step = self._choice.step
        return self._target

    def awaited(self, shown):
        """The key of the scene that is to take the place of `shown` as far as it was picked, or None."""
        return None if self._target == shown else self._target

    def next_for(self, night, shown, changing=False):
        """With the art on and `shown` on screen: ((name, song number), (scene, its first picture)) of the scene
        that is to take its place, once that is made. It is asked for until then; with none to come, the next
        song's is, but not while the record is `changing` one scene for the other. With the art off, None: the
        scene on screen stays."""
        self._harvest()
        if self._art_off():
            return None
        choice, name = self._choice, shown[0]
        names = choice.names + choice.spare
        if choice.step != self._step:  # a step of the show: pick anew, never the scene that is on
            self._step, self._pick_part = choice.step, choice.part
            self._pick = self._first_of(names, name) or name
        elif self._barred(self._pick):
            self._pick = self._first_of(names, name) or name
        if self._pick != name:
            self._target = self._pick, self._pick_part[0]
            made = self._kept.get(self._target)
            if made is not None:
                return self._target, made
            self._wish_for(self._target, night.v, at_once=True)
        else:
            self._target = shown
            if changing:
                return None
            ahead = self._first_of(choice.then + choice.spare, name) if choice.then else None
            self._next = None if ahead is None else (ahead, choice.part[0] + 1)
            self._wish_for(self._next, night.v, at_once=True)
        return None

    def fail(self, name):
        """The scene `name` could not be made or drawn: it is not tried again for this show."""
        self._failed.add(name)
        self._forget(name)

    def slow(self, fps):
        """The scene on screen is drawn too slowly: it is left out for every show until the next start, and stays
        on until another is made. True when so many are out that the art is over."""
        part = self.part
        name = part.shown if isinstance(part, ArtPart) else None
        if name is not None and name not in self._out:
            self._out.add(name)
            self._forget(name)
            LOG.info("paper: %s left out, %.1f a second", name, fps)
        return len(self._out) >= SLOW_LIMIT

    def left_out(self, name):
        """The scene `name` was too slow."""
        return name in self._out

    def _art_off(self):
        """No scene is to be asked for or made. Also called on `ui-prebuild`: it only reads."""
        return not self.visuals() or len(self._out) >= SLOW_LIMIT

    def _forget(self, name):
        for key in [key for key in self._kept if key[0] == name]:
            del self._kept[key]

    def _barred(self, name):
        return name in self._failed or name in self._out

    def _first_of(self, names, shown=None):
        return next((name for name in names if name != shown and not self._barred(name)), None)

    def _opening(self):
        """(name, song number) of the scene an opening shows now, or None. A part of a song keeps its pick."""
        choice = self._choice
        if self._pick is None or self._pick_part != choice.part or self._barred(self._pick):
            self._pick, self._pick_part = self._first_of(choice.names + choice.spare), choice.part
        self._target = None if self._pick is None else (self._pick, choice.part[0])
        return self._target

    def _wish_for(self, key, view, at_once):
        """`key` is the scene wanted now, or None; `view`: a view of its show. Only one is made at a time. Without
        `at_once`, a wish that takes the place of another has to stand before it is asked for."""
        now = self.clock()
        if key != self._wish:
            self._wish, self._wished_at = key, now
        for other in [k for k in self._kept if k not in (self._target, self._next)]:
            del self._kept[other]  # with the one on screen, which its part holds, three scenes at most
        job = self._job
        if job is not None:
            if job.key == key and not job.cancelled:
                return
            self._drop_job()
            if self._job is not None:  # it has begun: the next one waits until it has ended
                return
        if key is None or key in self._kept or self._art_off():
            return
        if not at_once and self._asked and now - self._wished_at < AHEAD:
            return
        name, n = key
        if n and n != view.n:  # the next song's: its name is not known here, and no scene draws it
            view = dataclasses.replace(view, n=n, track="", frac=0.0)
        job = Job(name, lambda: _bloom(name, view, self._stops))
        job.key, job.of, job.off = key, self._kept, self._art_off  # `_kept` is a new one for every show
        self._job, self._asked = job, True
        self.builder.queue(job)

    def _harvest(self):
        """Take in the scene job that has ended."""
        job = self._job
        if job is None or not job.finished.is_set():
            return
        self._job = None
        if job.of is not self._kept:  # made for a show that was left
            return
        if not job.begun and job.key == self._wish:  # put off: asked for again, with no new wait
            self._wished_at = -math.inf
        if job.failed:
            self.fail(job.key[0])
        elif job.result is not None and not job.cancelled:
            self._kept[job.key] = job.result

    def put_off_scene(self):
        """What a control needs has been queued, or is about to be: the scene job that is out does not begin ahead
        of it. Also called on `ui-app`, so it is one read and one write, with no lock."""
        job = self._job
        if job is not None:
            job.put_off = True

    def _drop_job(self):
        """Cancel the scene job that has not ended. One that has begun is held until it has."""
        job = self._job
        if job is not None and not job.finished.is_set():
            job.cancel()
            if not job.begun:
                self._job = None

    def _reset_art(self):
        """Nothing is known of the art of a show."""
        self._choice = NO_CHOICE  # the last one a request said
        self._pick = self._pick_part = self._step = None  # the name picked, for which part, at which step
        self._failed = set()  # names
        self._kept = {}  # (name, song number) -> (scene, its first picture)
        self._target = self._next = None  # the keys kept: the scene picked, and the next song's
        self._wish, self._wished_at = None, 0.0  # the key wanted now, and since when
        self._asked = False  # a scene has been asked for

    def _ask(self, kind, make):
        job = Job(kind, make)
        self.builder.queue(job)
        return job

    def _belong(self, of):
        """What was made ahead is for one show: another one lets it go."""
        if of != self._of:
            self._of = of
            self._drop_dial()
            self._drop_job()
            self._reset_art()

    def _drop_dial(self):
        if self._dial_job is not None:
            self._dial_job.cancel()
            self._dial_job = None

    def _bring(self, part):
        """`part` comes on in place of what was there."""
        if self.part is not None:
            self.part.cancel()
        self.part = part

    # ---- one method for each kind of message: it sets `part`, or tells the part that is on

    def _to_list(self, message):
        """A list or a question, over whatever is on. When its paper picture can not be made, today's is shown."""
        part = self.part
        if isinstance(part, PlainPart) and part.takes(message):
            part.post(message)  # a failure here is one of today's picture, which the renderer deals with
            return
        try:
            self._cover(message, ListPart)
        except Exception:
            self._go_plain(message)

    def _to_message(self, message):
        self._cover(message, MessagePart)
        if said(message.request).kind in LETS_GO:
            self._let_go()

    def _to_volume(self, message):
        self._cover(message, VolumePart)

    def _to_info(self, message):
        self._cover(message, InfoPart)

    def _to_code(self, message):
        self._cover(message, CodePart)

    def _to_collecting(self, message):
        self._cover(message, CollectingPart)
        self._let_go()  # the shows are still being loaded: there is no screen to come back to

    def _go_plain(self, message):
        """Today's picture takes the place of a list that failed; what is under stays. Called while the fault is
        being handled, so that the line in the log has its traceback."""
        LOG.exception("paper: list %s failed, today's picture is shown", message.request.data.level)
        self._bring(PlainPart(message))
        return self.part

    def _to_dial(self, message):
        """The Dial comes on, or turns to the message's date."""
        last, self.dial = self.dial, message
        fresh = self.part is None or self.part.kind != "dial"
        if fresh:
            ahead = self._dialer_ahead()  # also taken when it is of no use: what a knob has turned cannot be used again
            if self.part is not None and self.part.kind in ("playing", "art"):  # only a knob opens it from these
                dialer = ahead or self._playing_dialer(last)()
            else:
                request = message.request
                view = _dial_view(request.show, message.venue, request.options.get("combined"))
                dialer = _new_dialer(view, *_days_and_counts(request))
                dialer.hot, dialer.dir = request.hot, request.direction
            self._bring(DialPart(dialer))
        self.part.post(message, fresh)

    def _dialer_ahead(self):
        """The Dialer of the show that plays, made before a knob asks for it, or None."""
        job = self._dial_job
        if job is None:
            return None
        self._drop_dial()
        return job.result if job.finished.is_set() and not job.failed else None

    def _playing_dialer(self, last):
        """The call that makes a Dialer at the show that plays, for the turn away from it. `last`: the Dial message
        before, if any."""
        combined, days, counts = None, (), {}
        if last is not None:
            combined = last.request.options.get("combined")
            days, counts = _days_and_counts(last.request)
        return functools.partial(_new_dialer, _dial_view(self.show, self.show.venue, combined), days, counts)

    def _to_flight(self, message):
        """The flight to another date: a Travel, or a RandomTrip."""
        view = view_of(message.request.show)
        part = self.part
        if part is not None and part.kind == "flight" and part.of == (view.code, view.date):
            return
        days, counts = (), None  # the street is the Dial's that is on
        if part is not None and part.kind == "dial":
            days, counts = part.dialer.s.lit, part.dialer.s.counts
        label = None
        if isinstance(message.request, anim.RandomTrip):
            label = "Random favorite" if message.request.favorite else "Random show"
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
        self._show_playing(view_of(request.show), request.state, request.seek)

    def _show_playing(self, view, state, seek):
        part = self.part
        if part is not None and part.kind == "art":
            if part.closing is not None:
                part.then = view, state, seek
                return
            if part.away:
                part.under.update(view, state, seek)
                return
            if part.rose is None:
                part = self.part = part.under  # Playing is what shows: it goes on
        if part is not None and part.kind == "flight" and part.of == (view.code, view.date):
            if part.landed is not None and state == "play" and not seek:
                part.say(view)  # the landing goes on
            else:
                part.cut(view, state, seek)
        elif part is None or part.kind != "playing":
            self.play(_on_stage(view, self.kept_night), state, seek)
        else:
            part.update(view, state, seek)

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
        """The art: opening on an Opening, else a cut. While it is on, the app's posts change the view only."""
        view = view_of(message.request.show)
        part = self.part
        if part is not None and part.kind == "art" and part.closing is None and not part.away:
            part.under.update(view, "play", None)
            return
        if part is not None and part.kind == "art":
            under = part.under
        else:
            if part is None or part.kind != "playing":
                self.play(_on_stage(view, self.kept_night))
            under = self.part
        under.update(view, "play", None)
        self.part = ArtPart(self, under, isinstance(message.request, anim.Opening))  # not `_bring`: `under` stays

    def _to_closing(self, message):
        """The art closes, back to Playing."""
        view = view_of(message.request.show)
        part = self.part
        # with no `since`, the scene has not been drawn since a cover: there is no picture of it to close from
        if part is not None and part.kind == "art" and part.rose is not None and part.since is not None:
            part.close(view)
        else:
            self._show_playing(view, "play", None)

    # ---- drawing

    def held(self, blend, text, frac):
        """The picture on show under the hold bar, as the panel takes it. `blend`: what the renderer shows when
        that is not the scene's own last picture, as between two looks. A hold may come right after a drop or a
        failure, so the picture and the Night may be old, or not there at all."""
        return core.to565(trip.hold(self._on_show(blend), self._backdrop(), text, frac))

    def bare(self, blend):
        """The picture on show under a hold that draws no bar, as the panel takes it."""
        return core.to565(self._on_show(blend))

    def _on_show(self, blend):
        """A float picture to draw on: `blend` if there is one, else the scene's last."""
        if blend is not None:
            return np.array(blend, np.float32)
        if self.picture is not None:
            return self.picture.copy()  # the next picture may be made from it, so nothing is drawn on it itself
        return np.zeros((core.H, core.W, 3), np.float32)

    def draw(self):
        """One picture of what is on, as the panel takes it, and the part it is of. None for the picture: the part's
        `image` is what the panel takes."""
        try:
            now = self.clock()
            part = self.part.current(now)
            try:
                packed = self._paint(part, now)
            except Exception:
                if not isinstance(part, ListPart):
                    raise
                part = self._go_plain(part.message)
                packed = self._paint(part, now)
            if not part.covers:  # the next cover, and the hold bar, wear the night of the screen
                self.night = part.night
            return packed, part
        except Exception:
            self.drop()
            raise

    def _paint(self, part, now):
        self.picture = part.picture(now)
        return core.to565(self.picture) if part.image is None else None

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
    """The renderer as the app sees it in the paper look. All on `ui-app` but `slow`; what it does not name is the
    renderer's."""

    def __init__(self, renderer, builder, clock, venue_of, today, visuals, stops=None):
        self._renderer, self._clock, self._venue_of = renderer, clock, venue_of
        self.scene = Scene(builder, clock, today, visuals, stops)
        self._put_off_scene = self.scene.put_off_scene  # all `hold` needs of the scene beyond its night and builder
        self._before = None  # what the request before this one was: a "screen", a "cover", or None for a foreign one
        self._asleep = False
        self._mark = None  # the job that cuts a postmark, and when the hold bar it is for came up

    def __getattr__(self, name):
        return getattr(self._renderer, name)

    def hold(self, text):
        """The postmark takes a quarter of a second to cut on the box, so it is asked for while YEAR is held."""
        if text == SAVE_HOLD and self._before == "screen" and not self._asleep:
            night = self.scene.night  # one read: the scene replaces it on its own thread
            if night is not None:
                job = Job("postmark", functools.partial(favorites.prepare, night))
                self.scene.builder.queue(job)
                self._put_off_scene()  # after the postmark is queued, so that a new scene job is behind it
                self._mark = job, self._clock()
        self._renderer.hold(text)

    def release(self):
        if self._mark is not None:
            job, since = self._mark
            if self._clock() - since < LET_GO:
                job.cancel()
            self._mark = None
        self._renderer.release()

    def slow(self, fps):
        """On `ui-renderer`: see `Scene.slow`."""
        return self.scene.slow(fps)

    def post(self, request, knob=False):
        self._renderer.post(self._queued(request), knob)

    def wake(self, request=None):
        if request is not None:
            request = self._queued(request)  # still as asleep: what was posted in the dark is not drawn first
        elif self._asleep:
            # A move that ended while the light went down has had its `after` take the mark of `sleep` already
            self.scene.put(drop=True)
        self._asleep = False
        self._renderer.wake(request)

    def sleep(self):
        self.scene.put(drop=True)
        self._asleep = True
        self._renderer.sleep()

    def _queued(self, request):
        """The request to give to the renderer for `request`. Its message is queued before the renderer has it."""
        kind = self._kind(request)
        self._before = None if kind is None else "cover" if kind in COVERS else "screen"
        if kind is None:
            self.scene.put(drop=True)
            return request
        name = getattr(request, "name", type(request).__name__)
        venue = self._venue(request) if kind == "dial" else ""
        message = Message(kind, request, name, self._clock(), venue)
        self.scene.put(message, drop=self._asleep)  # asleep, nothing takes: only the newest is kept
        after = AFTER.get(type(request))
        return Screen(self.scene, message, name, after and Screen(self.scene, None, after), **_told(kind, request))

    def _kind(self, request):
        if type(request) is anim.Static:  # one class for many screens: told apart by what it says
            if request.about is not None and self._before == "screen":
                return "saving"  # over a menu or a notice it is no notice on a screen
            return "list" if isinstance(request.data, anim.ListData) else _said(request.data)
        if type(request) is anim.ListMenu and request.data is None:
            return None
        if type(request) is anim.Boot:
            return _said(request.data)
        return KINDS.get(type(request))

    def _venue(self, request):
        """A Dial that has not come to rest carries no venue; the paper one shows it at once when it is known."""
        show = request.show
        month, day, year = show.date
        if show.venue or day not in request.show_days:
            return show.venue or ""
        return self._venue_of(f"{year:04}-{month:02}-{day:02}")
