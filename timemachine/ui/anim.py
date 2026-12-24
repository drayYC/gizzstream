"""What the renderer is asked to show, and how each request steps through time.

A request is frozen and cheap: any thread may build one, and nothing is drawn until the renderer takes it.
The renderer calls `request.start(shared)` on its own thread and gets a run, which it steps by time.

A request has
    name      the label of its numbers and of its error lines
    after     the request that takes over when this one ends or fails, or None
    start(shared) -> run

A run has
    rate      frames a second on its own grid (the frame number is floor(elapsed * rate))
    length    how many frames it has; None runs on until something else is posted
    frame(i) -> Frame
    continues (optional)   True when the run takes up the one that was going: the renderer then keeps that run's
                           clock, so that frame numbers go on as if nothing had been posted. A request says so
                           by looking at `shared[SHOWN]`, the request whose run was going (None if none was):
                           it starts its run with `continues=True` when that is one it carries on, and
                           the run reads `shared[BASE]`, the angle its predecessor started its turn from.

A request may also declare how it meets what is running (the renderer asks; a request that says nothing takes over at once):
    replaces_follow_up(base) -> bool   True when this request, posted while `base` is running (or waiting to take
                                       over), is what `base` hands over to: it does not cut `base` short
    waits_for(current) -> int | None   the frame of `current`'s run at which this request takes over, if it must
                                       wait for them; None when it takes over at once
    keeps                              the names in `SCENES` that this request carries on from the one before
    crossfades                         False when the request has its own way in and is never crossfaded
    moves_tier                         False for a short transition: its frames run at the frame rate in force and
                                       are not counted towards changing it

A run may have `finish()`, which the renderer calls at the planned hand-over to `after`, before it starts.

A run with a length ends after its last frame: `after` is shown next, or the screen sleeps. A run that is
late skips frames and never queues them. `shared` is a dict the renderer keeps for the runs it starts, so a
cache can outlive one request; only the renderer thread touches it.
"""
import math
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from timemachine.ui import overlay, screens, viz
from timemachine.ui.display import pack565
from timemachine.ui.records import REC_C, REC_R, art, record
from timemachine.ui.records import neutral_art
from timemachine.ui.text import fit, one_line
from timemachine.ui.theme import AMBER, BLACK, DISPLAY, INK, MON, band

WHOLE = None  # push the whole screen
ROWS = "rows"  # push the rows that changed since the panel's picture

SPIN_BOX = screens.SPIN_BOX  # (x, y, w, h): what changes from one frame of a turning record to the next
STEP = screens.SPIN / 20  # the record's turn per frame at 20 frames a second: 2 pi / 36
TURN = 36  # frames of one full turn
ANGLE = "angle"  # key in `shared`: the angle (radians) of the record on show; the next spin goes on from it
BASE = "base"  # key in `shared`: the angle of frame 0 of the turn that is running, which a request that continues keeps
SHOWN = "shown"  # key in `shared`, set by the renderer for `start`: the request whose run was going, else None
LAST = "last"  # key in `shared`, set for `start`: the request that was on show, its run going or ended; None at first
POSTED = "posted"  # key in `shared`, set for `start`: when `post()` was called for this request; None for a hand-over
PICTURE = "picture"  # key in `shared`, set for `start`: a function with no arguments, the last picture shown (or None)
TUNNEL = "tunnel"  # key in `shared`: (show key, scene) of the tunnel that Travel and RandomTrip keep
HOME = "home"  # key in `shared`: (scene key, _Live) of the ambient scene that Opening and Ambient keep
OLD = "old"  # key in `shared`: the _Live that a melt fades out of, until the melt is over
RUN_ON = "run_on"  # key in `shared`: the angle a Landing or Closing ended on, for the spin that takes over from it
SCENES = (TUNNEL, HOME, OLD)  # the keys of `shared` that hold a live scene: kept only by a request that names them in `keeps`
COLLECTING = "collecting"  # key in `shared`, not a scene: the walk of the Collecting screen that is on show
COLLECT_STEP = 0.15  # seconds between two records of the walk
DIAL_AT = "dial_at"  # key in `shared`: when `post()` was called for the last Dial that started
LANDING_FRAMES = 16  # frames of the landing
TRAVEL_WAIT = 24  # frames Travel must have run (1.2 s) before a Landing may take over
DETENT_GAP = 0.1  # seconds between two posts of a Dial under which the second shows the end of its roll at once
ROLL_FRAMES = 3
TRIP_CHIP = "RANDOM SHOW"
OPENING_FRAMES = 22
COAST_FRAMES = 14  # the record's turn dies away over this many frames as the screen opens
CLOSING_FRAMES = 12
MELT_FRAMES = 20  # one second of two scenes blended
CAPTION_IN = 6  # frames the caption takes to fade in, and to fade out
CAPTION_HOLD = 120  # frames (6 s) it stays full
SCENE_LEAP = 1.0  # seconds: a scene's clock never goes on by more than this in one frame, however late the frame is
SHUTDOWN_FRAMES = 40
SLOWING = 0.92  # the record's speed in each frame of the shutdown, of the one before
SHUTDOWN_TEXT = (("SEE YOU", "SOON"), "Shutting down", "Unplug when it goes dark")


@dataclass(frozen=True)
class Frame:
    """One picture, 160x128 and not dithered, and what of it to push after a request's first frame.

    `image` is the picture, or a function with no arguments that makes it: a frame whose pushes are `ready`
    is composed only if something needs the whole picture (the first frame, the hold bar, a failed push).
    `push` is WHOLE, ROWS, or a tuple of landscape boxes (x, y, w, h) pushed in that order. The first frame
    of every request is pushed as ROWS whatever it says, so that a picture that looks the same costs nothing.
    `ready`, with boxes, is one bytes per box in the same order: dithered and packed RGB565 rows of that box,
    as `Display.push` takes them. Without it the renderer crops, dithers and packs the boxes of `image`.
    `panel`, for a whole frame, is that picture already dithered and in the panel's own order (`Display.push_rotated`
    sends it as it is). `image` is then a function and stays the picture of the frame, for a hold bar, a resend or
    a fade: the renderer sends `panel` only when none of those is in play.
    `packed` is a finished picture: a (128, 160) array of unsigned 16-bit RGB565 in landscape rows, in any byte
    order. It goes to the panel bit for bit, so nothing else here is looked at (`image` may be None): a hold bar
    or a fade makes its picture from the array. The renderer keeps a copy, so a run may draw into it again.
    """

    image: object
    push: object = WHOLE
    ready: object = None
    panel: object = None
    packed: object = None


def _built(pre, i, show):
    """The pre-built bytes of frame `i` for `show` (its progress bar patched in), or None: the frame is drawn live."""
    return None if pre is None else pre.frame(i, show)


def _frame(make, panel):
    """A frame that is `make()` drawn now, or, when `panel` bytes are at hand, drawn only if something asks for the picture."""
    return Frame(make, panel=panel) if panel is not None else Frame(make())


@dataclass(frozen=True)
class Row:
    """One row of a list, as what it says: plain values only, so a request carries no drawing code."""

    key: tuple  # which row it is while the list is rebuilt: ("back",), ("room", name, n), ("fav", band, iso)
    name: str
    value: object = ""  # a text, or (stars, text)
    flags: str = ""  # "", "on" (in use) or "dim" (cannot be chosen)
    look: object = None  # (collection, screen name, (month, day, year) or None, (first, last) or None)
    part: object = None  # how much of a favorite's copy is here, 0.0 to 1.0; None: whole, or not a favorite
    venue: object = None  # the raw venue line of a dated row, or None when it has none or it is not read
    code: str = ""  # the band that stands for a value the fonts can not write, where the value is one band's name


@dataclass(frozen=True)
class Art:
    """Which scenes of the full-screen art may be shown at one moment of a show, by name."""

    step: int  # rises with every step and every opening; the scene changes only when it does
    part: tuple  # (song number, part of the song) it was made for
    names: tuple  # names to try, best first
    spare: tuple = ()  # names to try when all of `names` are out or failed
    then: tuple = ()  # `names` for the next song at second 0; () on the last song


@dataclass(frozen=True)
class ListData:
    """What a list or a question says: `level` is the level's name, "tapes" or "bands"."""

    level: str
    rows: tuple
    sel: int
    title: str = ""  # the question and its note
    small: str = ""


@dataclass(frozen=True)
class Said:
    """What a message, Volume, Info or the Wi-Fi code says: its kind and the names that kind needs."""

    kind: str
    names: tuple = ()
    look: object = None


class _StaticRun:
    rate = 20.0
    length = 1

    def __init__(self, request):
        self._request = request

    def frame(self, i):
        return Frame(self._request.draw())


@dataclass(frozen=True)
class Static:
    """A picture drawn once by `draw()`, then nothing: menus, notices, info, confirm, the tape list."""

    name: str
    draw: object
    # What a save notice says, for a look that draws it itself: the words inside `draw` cannot be read back
    about: object = field(default=None, compare=False, repr=False)
    # What the picture says (`ListData`, `Said`), for a look that draws it itself; None in today's look
    data: object = field(default=None, compare=False, repr=False)
    after = None

    def start(self, shared):
        return _StaticRun(self)


# ---------------------------------------------------------------------- a record that turns


def _rect():
    x, y, w, h = SPIN_BOX
    return x, y, x + w, y + h


class Turning:
    """A picture of which only the spin box changes with the angle of the record.

    `full(angle)` is the whole 160x128 picture at that angle, RGB: the picture the screen's own function would
    draw there, so a caller may turn the record by any amount (a slowing record, a coast) and get its picture
    from `image(angle)`, made when asked for and not kept. `ready(angle)` is the spin box of it dithered and
    packed, as `Display.push` takes it. `kept` is a dict that keeps the 36 of whole steps, each made when first
    asked for, so that a frame of the second turn costs no drawing, dithering or packing; None keeps nothing.
    """

    def __init__(self, full, kept=None):
        self._full, self._kept = full, kept
        self._last = None  # (angle, picture): the box and the image of one frame are made from one drawing

    def _picture(self, angle):
        if self._last is None or abs(self._last[0] - angle) > 1e-6:
            self._last = (angle, self._full(angle))
        return self._last[1]

    def image(self, angle):
        return self._picture(angle).copy()

    def ready(self, angle):
        k = angle / STEP
        whole = round(k)
        if self._kept is None or abs(k - whole) > 1e-6:
            return self._convert(angle)
        i = whole % TURN
        if i not in self._kept:
            self._kept[i] = self._convert(i * STEP)  # one loop of 36, however far the record has turned
        return self._kept[i]

    def _convert(self, angle):
        x, y = SPIN_BOX[:2]  # a multiple of 4 on both sides: the dither of the crop is that of the whole picture
        return pack565(viz.to_panel(self._picture(angle).crop(_rect()), x, y)).tobytes()


def same_show(a, b):
    return (a.collection, tuple(a.date)) == (b.collection, tuple(b.date))


def _held(shared):
    return shared.get(ANGLE, 0.0)


class _TurningRun:
    """Frame i is the picture at the start angle plus i steps; the angle on show is kept for what comes next.

    A run that `continues` the one before takes its start angle from it and tells the renderer to keep that
    run's clock: its frame numbers go on as if nothing had been posted. Any other run starts at the held angle.
    """

    rate = 20.0

    def __init__(self, turning, shared, length, continues=False, ahead=0.0):
        self._turning, self._shared, self.length = turning, shared, length
        self.continues = continues and BASE in shared
        self._start = shared[BASE] if self.continues else _held(shared) + ahead
        shared[BASE] = self._start

    def angle_at(self, i):
        """The angle of frame i, drawn or not: the renderer plans a hand-over by the clock, which skips frames."""
        return (self._start + i * STEP) % (2 * math.pi)

    def frame(self, i):
        angle = self.angle_at(i)
        self._shared[ANGLE] = angle
        turning = self._turning
        return Frame(lambda: turning.image(angle), (SPIN_BOX,), (turning.ready(angle),))


def _cache_for(shared, name, key):
    """The dict of ready boxes kept under `name` while `key` stays the same; one key only, a new one empties it."""
    kept = shared.get(name)
    if kept is None or kept[0] != key:
        kept = shared[name] = (key, {})
    return kept[1]


@dataclass(frozen=True)
class Spin:
    """A1: the record turning under the text of Playing, 20 frames a second. Any state but "play" is a still picture.

    A playing spin of the show that a playing spin is already showing continues it: the record does not stop
    for the new text, however often the app posts one. A pause and a resume start from the held angle.
    """

    show: object
    state: str = "play"
    seek: object = None
    data: object = field(default=None, compare=False, repr=False)  # as `Static.data`
    name = "Spin"
    after = None

    def continues(self, shown):
        """True when `shown`, the request whose run was going, is a playing spin of the same show as this one."""
        return self.state == "play" and isinstance(shown, Spin) and shown.state == "play" and same_show(shown.show, self.show)

    def replaces_follow_up(self, base):
        """A playing spin of the show a landing or closing is bringing to the screen is where that ends: no cut."""
        return (
            self.state == "play" and self.seek is None
            and getattr(base, "name", None) in ("Landing", "Closing") and same_show(base.show, self.show)
        )

    def start(self, shared):
        s = self.show
        overlay = screens.playing_ui(s, self.state, self.seek)  # the text over the record, drawn once
        dim = self.state in ("stop", "ended")
        ring = band(s.collection)[1]
        tex = art(s.collection, s.date)
        x0, y0, x1, y1 = _rect()
        over = overlay.crop((x0, y0, x1, y1))
        # The boxes depend on the show and on the text over them; the track, the time and the seek sit below the box
        kept = _cache_for(shared, "spin", (s.collection, tuple(s.date), dim, over.tobytes()))

        def make(angle):
            rc = record(tex, REC_R, angle, ring=ring)
            if dim:
                rc = Image.merge("RGBA", [*[c.point(lambda v: int(v * 0.45)) for c in rc.split()[:3]], rc.getchannel("A")])
            box = Image.new("RGB", (x1 - x0, y1 - y0), BLACK)
            box.paste(rc, (REC_C[0] - REC_R - x0, REC_C[1] - REC_R - y0), rc)
            box.paste(over, (0, 0), over)
            return box

        still = Image.new("RGB", (screens.W, screens.H), BLACK)
        still.paste(overlay, (0, 0), overlay)

        def full(angle):
            im = still.copy()
            im.paste(make(angle), SPIN_BOX[:2])
            return im

        playing = self.state == "play"
        # The spin that a landing or a closing hands over to takes the next step: the record never stands still
        ahead = STEP if self._handed_over(shared) else 0.0
        return _TurningRun(
            Turning(full, kept), shared, None if playing else 1, continues=self.continues(shared.get(SHOWN)), ahead=ahead
        )

    @staticmethod
    def _handed_over(shared):
        """True when this spin takes over at the planned end of a Landing or Closing, on the angle it ended on."""
        ended = shared.pop(RUN_ON, None)
        return (
            ended is not None and ended == _held(shared) and shared.get(POSTED) is None
            and getattr(shared.get(LAST), "name", None) in ("Landing", "Closing")
        )


@dataclass(frozen=True)
class Boot:
    """A4: the turning record and two lines of text (Starting up, Loading, Shutting down, Restarting).

    With `collection` it is the switching screen of that band, which has its own words: the other arguments
    are not used. The status and the line under it are below the spin box, so a new text keeps the 36 boxes.
    A boot that follows a boot continues it, whatever the words: the record goes on turning under the new text.
    """

    title: tuple = ("TIME", "MACHINE")
    status: str = "Connecting to Wi-Fi"
    sub: str = "This can take a minute"
    collection: object = None
    data: object = field(default=None, compare=False, repr=False)  # as `Static.data`
    name = "Boot"
    after = None

    def continues(self, shown):
        return isinstance(shown, Boot)

    def start(self, shared):
        c = self.collection

        def drawn(angle):
            if c is not None:
                return screens.switching(c, angle)
            return screens.boot(angle, self.title, self.status, self.sub)

        kept = _cache_for(shared, "boot", ("switching", c) if c is not None else ("boot", tuple(self.title)))
        return _TurningRun(Turning(drawn, kept), shared, None, continues=self.continues(shared.get(SHOWN)))


# ---------------------------------------------------------------------- the date dial, the trip, the landing


def _parts(show):
    """The month, the day and the year (or the range text) of a show as the three reels show them."""
    m, d, y = show.date
    return [MON[m - 1], str(d), one_line(show.year_text) or str(y)]


def _fits_reel(text):
    """True when the year is short enough for its reel; a year range is one line of text and does not roll."""
    return ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(text, font=DISPLAY(42)) <= screens.SLOTS[2][1]


class _PicturesRun:
    rate = 20.0

    def __init__(self, make, length, boxes):
        self._make, self.length, self._boxes = make, length, boxes

    def frame(self, i):
        return Frame(self._make(i), self._boxes if i else WHOLE)


class Dial:
    """A12: the date reels. When the hot part changed from the Dial before it, it rolls over 3 frames.

    The first frame of the roll is pushed like that of any request (what changed); the other two push only the
    hot reel. A roll ends in the unsettled picture: the text under the reels waits for the Dial that settles.
    A detent that comes under 100 ms after the one before, by the time of `post()`, shows the end of its roll at
    once; the roll before it is snapped, as the first frame pushes everything that differs. A year range is
    shown as one line of text and does not roll. `dial_options` are the other arguments of `screens.dial`.
    """

    name = "Dial"
    after = None
    __slots__ = ("show", "show_days", "year_counts", "hot", "direction", "options")

    def __init__(self, show, show_days, year_counts, hot=None, direction=1, **dial_options):
        for key, value in (
            ("show", show), ("show_days", show_days), ("year_counts", year_counts), ("hot", hot),
            ("direction", direction), ("options", dial_options),
        ):
            object.__setattr__(self, key, value)

    def __setattr__(self, key, value):
        raise AttributeError("a Dial is frozen")

    def __delattr__(self, key):
        raise AttributeError("a Dial is frozen")

    def __repr__(self):
        return f"Dial({self.show!r}, hot={self.hot!r}, direction={self.direction!r})"

    def start(self, shared):
        last, posted = shared.get(LAST), shared.get(POSTED)
        before = shared.get(DIAL_AT) if isinstance(last, Dial) else None
        shared[DIAL_AT] = posted
        hot, args = self.hot, (self.show, self.show_days, self.year_counts)
        old = None
        if hot is not None and isinstance(last, Dial) and _fits_reel(_parts(self.show)[2]):
            old = _parts(last.show)[hot]
            if old == _parts(self.show)[hot]:
                old = None
        if old is None:
            return _PicturesRun(lambda i: screens.dial(*args, hot=hot, **self.options), 1, ())
        quick = posted is not None and before is not None and posted - before < DETENT_GAP
        ends = [1.0] if quick else [(i + 1) / ROLL_FRAMES for i in range(ROLL_FRAMES)]
        x, w = screens.SLOTS[hot]
        options = {k: v for k, v in self.options.items() if k not in ("settled", "roll")}

        def make(i):
            return screens.dial(*args, hot=hot, settled=False, roll=(old, ends[i], self.direction), **options)

        return _PicturesRun(make, len(ends), ((x, screens.REEL_Y, w, screens.REEL_H),))


def _tunnel(shared, show):
    """The tunnel scene of this show, made once and kept while Travel and RandomTrip follow each other."""
    key = (show.collection, tuple(show.date))
    kept = shared.get(TUNNEL)
    if kept is None or kept[0] != key:
        kept = shared[TUNNEL] = (key, screens.scene_for(show, name="tunnel"))
    return kept[1]


class _TunnelRun:
    rate = 20.0

    def __init__(self, show, scene, years, chip_frames, length, watch, continues=False):
        self._show, self._scene, self._years, self._chip = show, scene, years, chip_frames
        self.length, self.continues = length, continues
        self.watch = scene if watch else None  # the slow-scene guard counts the frames of one scene

    def frame(self, i):
        year = self._years[min(i, len(self._years) - 1)]
        chip = TRIP_CHIP if i < self._chip else None
        return Frame(screens.travel(self._show, i / self.rate, year, chip, self._scene))


@dataclass(frozen=True)
class Travel:
    """A2: the tunnel in the show's colors, the year counting from `from_year` to the show's over 20 frames.

    Posted while a RandomTrip of the show runs, it is what the trip hands over to, and the year stays: the trip
    has counted already, whatever `from_year` says.
    """

    show: object
    from_year: int
    name = "Travel"
    after = None
    keeps = (TUNNEL,)

    def replaces_follow_up(self, base):
        return isinstance(base, RandomTrip) and same_show(base.show, self.show)

    def start(self, shared):
        scene = _tunnel(shared, self.show)
        year = self.show.date[2]
        last = shared.get(LAST)
        if isinstance(last, RandomTrip) and same_show(last.show, self.show):
            return _TunnelRun(self.show, scene, [year], 0, None, watch=True, continues=True)
        return _TunnelRun(self.show, scene, screens.travel_years(self.from_year, year, 20), 0, None, watch=True)


@dataclass(frozen=True)
class RandomTrip:
    """A8: the given years (20), one a frame, then 12 eased to the show's year; then Travel holds that year.

    The chip says RANDOM SHOW for these frames. The easing starts from the last given year.
    """

    show: object
    years: tuple
    # A favorite was drawn: the paper look says so in flight. The same trip either way, so out of comparisons
    favorite: bool = field(default=False, compare=False, repr=False)
    name = "RandomTrip"
    keeps = (TUNNEL,)

    @property
    def after(self):
        return Travel(self.show, self.show.date[2])

    def start(self, shared):
        year = self.show.date[2]
        given = list(self.years) or [year]
        years = given + screens.travel_years(given[-1], year, 12)
        return _TunnelRun(self.show, _tunnel(shared, self.show), years, len(years), len(years), watch=False)


class _LandingRun:
    rate = 20.0
    length = LANDING_FRAMES

    def __init__(self, show, shared, last, pre=None):
        self._show, self._shared, self._last, self._pre = show, shared, last, pre

    def frame(self, i):
        rot = (i + 1) * STEP  # whole steps, so the spin that follows goes on from where the record is
        self._shared[ANGLE] = rot % (2 * math.pi)
        return _frame(lambda: screens.landing(self._show, i, rot, self._last), _built(self._pre, i, self._show))

    def finish(self):
        """The planned end: the record is where the last frame puts it, drawn or skipped (a slow tier skips it)."""
        self._shared[ANGLE] = self._shared[RUN_ON] = (self.length * STEP) % (2 * math.pi)


@dataclass(frozen=True)
class Landing:
    """A3: the travel dissolves into the record, which shrinks to its corner; then the text. Then it spins.

    Posted while Travel has run less than 24 frames, it waits for them. `pre` holds the frames of the record
    alone built ahead (`prebuild.Prebuilt`): a frame it has is pushed as bytes. It is not part of the request's
    identity, so two posts of the same show are the same request.
    """

    show: object
    pre: object = field(default=None, compare=False)
    data: object = field(default=None, compare=False, repr=False)  # as `Static.data`
    name = "Landing"
    crossfades = False
    moves_tier = False

    @property
    def after(self):
        return Spin(self.show)

    def waits_for(self, current):
        return TRAVEL_WAIT if getattr(current, "name", None) == "Travel" else None

    def start(self, shared):
        picture = shared.get(PICTURE)
        last = picture() if picture is not None else None
        last = last.convert("RGB") if last is not None else Image.new("RGB", (screens.W, screens.H), BLACK)
        return _LandingRun(self.show, shared, last, self.pre)


# ---------------------------------------------------------------------- ambient, and the way in and out of it


class _Live:
    """An ambient scene and its clock. The scene is made once, warmed once, and goes on from where it was.

    The clock follows the frame numbers of the run that shows it, but never back and never by more than
    SCENE_LEAP seconds in one frame: a stall must not make `trails` build its history again in view.

    `overlay` is the band's art for this scene and goes with it, on the same clock. `pending` is True while it
    was withheld only because the pack was not ready yet, so a later visit asks again.
    """

    overlay = None
    pending = False

    def __init__(self, show, scene):
        self.show, self.scene = show, scene
        self.t, self.i = 0.0, None  # no frame yet: the first one shows the scene where it stands

    def at(self, i, rate):
        step = 0.0 if self.i is None else min(SCENE_LEAP, max(0.0, (i - self.i) / rate))
        self.t += step
        self.i = i
        return self.t


def warmed_scene(show, step, name=None):
    """A new scene of this show and step with its first frame made, so that `trails` has built its history.

    Opening's live run and the pre-build make their scene here, so the scene at t=0 is the same in both.
    `name` picks the scene by name instead of by step.
    """
    scene = screens.scene_for(show, step=step, name=name)
    scene.frame(0.0)
    return scene


def _live(shared, show, step, scene="", warm=None):
    """(the live scene of this show and step, the one it replaces or None); made and warmed once, kept in `shared`.

    A new scene comes from `warm` (a ready holder, made on the builder thread) when it gives one; otherwise it is
    made here, by `scene` name if there is one.

    The first `frame()` call of a scene is the slow one (`trails` builds its history), so it is made here, when
    the request starts, and not in the first frame of the run, where the renderer would count it as drawing.
    """
    key = (show.collection, tuple(show.date), step)
    kept = shared.get(HOME)
    if kept is not None and kept[0] == key:
        kept[1].show = show
        if kept[1].pending:
            kept[1].overlay, kept[1].pending = overlay.for_scene(kept[1].scene, show, step)
        return kept[1], None
    made = warm.take() if warm is not None else None
    if made is None:
        made = warmed_scene(show, step, scene or None)
    live = _Live(show, made)
    live.overlay, live.pending = overlay.for_scene(made, show, step)
    shared[HOME] = (key, live)
    return live, kept[1] if kept is not None else None


class _OpeningRun:
    rate = 20.0
    length = OPENING_FRAMES

    def __init__(self, show, live, shared, pre=None):
        self._show, self._live, self._shared = show, live, shared
        turns, total = [], 0.0
        for k in range(OPENING_FRAMES):
            total += STEP * max(0.0, 1 - k / COAST_FRAMES)
            turns.append(total)
        start = _held(shared)
        if pre is not None:
            built = pre.angle_index * STEP
            gap = (start - built) % (2 * math.pi)
            if min(gap, 2 * math.pi - gap) < 1e-6:
                start = built  # the same angle, to the last bit: the bytes and a live frame are one picture
            else:
                pre = None  # the record is not where the bytes were built for: every frame live, from where it is
        self._start, self._turns, self._pre = start, turns, pre

    def frame(self, i):
        angle = self._start + self._turns[i]
        self._shared[ANGLE] = angle % (2 * math.pi)
        return _frame(lambda: screens.opening(self._show, i, angle, 0.0, self._live.scene),
                      _built(self._pre, i, self._show))


@dataclass(frozen=True)
class Opening:
    """A13: the record coasts to a stop as the screen opens to the ambient scene, in 22 frames; then Ambient.

    The scene stands at t=0 until Ambient runs it on. It has its own way in: no crossfade.

    `pre` is as in Landing. `align` is the angle index (0 to 35) its bytes were built for, set once they are
    ready: posted over a playing spin, the renderer holds it until the record is at that angle, then it starts
    from there and pushes the bytes. Without `align` it starts at once, and draws live unless the angle fits.
    """

    show: object
    pre: object = field(default=None, compare=False)
    align: object = None
    data: object = field(default=None, compare=False, repr=False)  # as `Static.data`
    name = "Opening"
    crossfades = False
    moves_tier = False
    keeps = (HOME,)

    @property
    def after(self):
        return Ambient(self.show)

    def start(self, shared):
        live, _ = _live(shared, self.show, 0)
        live.i = None
        pre = self.pre
        if pre is not None and self.align is not None and pre.angle_index != self.align:
            pre = None  # built for another angle than the one it waited for
        return _OpeningRun(self.show, live, shared, pre)


class _AmbientRun:
    rate = 20.0
    length = None

    def __init__(self, request, shared, live, old, continues):
        self._request, self._shared, self._live, self._old = request, shared, live, old
        self.continues = continues
        self.watch = live.scene  # the slow-scene guard counts the frames of one scene

    def _caption(self, i):
        if not self._request.caption:
            return 0.0
        if i < CAPTION_IN:
            return i / CAPTION_IN
        out = i - (CAPTION_IN + CAPTION_HOLD)
        return 1.0 if out < 0 else max(0.0, 1 - out / CAPTION_IN)

    def frame(self, i):
        show, live, old = self._request.show, self._live, self._old
        t = live.at(i, self.rate)
        image = screens.ambient(show, t, sc=live.scene, title=self._caption(i), overlay=live.overlay)
        if old is not None:
            if i >= MELT_FRAMES:
                self._old = None
                self._shared.pop(OLD, None)  # the melt is over: the old scene goes
            else:
                before = screens.ambient(old.show, old.at(i, self.rate), sc=old.scene, overlay=old.overlay)
                image = Image.blend(before.convert("RGB"), image.convert("RGB"), (i + 1) / MELT_FRAMES)
        return Frame(image)


@dataclass(frozen=True)
class Ambient:
    """A15: the scene of the show fills the screen, with the progress line, and runs on until something else is posted.

    The scene is kept from Opening, and from an Ambient of the same step (a new `show` is the app's update: the
    scene goes on). With another `step`, the scene before it melts into the new one, from t=0, over 20 frames;
    both live scenes are kept for that second. `caption=True` brings the track's name in over 6 frames, holds it
    for 6 s and takes it out over 6; without it there is none. Posted during Opening, it is what Opening hands over to.
    """

    show: object
    step: int = 0
    caption: bool = False
    scene: str = ""  # the scene's name; "" at step 0, so the request equals Opening's hand-over
    warm: object = field(default=None, compare=False)  # a `prebuild.SceneWarm` holding the new scene, if one is warming
    data: object = field(default=None, compare=False, repr=False)  # as `Static.data`
    name = "Ambient"
    after = None
    keeps = (HOME, OLD)

    def replaces_follow_up(self, base):
        return getattr(base, "name", None) == "Opening"

    def start(self, shared):
        live, replaced = _live(shared, self.show, self.step, self.scene, self.warm)
        continues = isinstance(shared.get(SHOWN), Ambient) and replaced is None
        if replaced is not None:
            replaced.i = -1  # its clock steps one frame at the first frame of the melt
            shared[OLD] = replaced
        elif not continues:
            live.i = None  # a hand-over starts the frame count again, with the clock where the scene stands
        old = shared.get(OLD) if replaced is not None or continues else None
        if old is None:
            shared.pop(OLD, None)
        return _AmbientRun(self, shared, live, old, continues)


class _ClosingRun:
    rate = 20.0
    length = CLOSING_FRAMES

    def __init__(self, show, shared, last, pre=None):
        self._show, self._shared, self._last, self._pre = show, shared, last, pre

    def frame(self, i):
        rot = i * STEP  # whole steps, so the spin that follows goes on from where the record is
        self._shared[ANGLE] = rot % (2 * math.pi)
        return _frame(lambda: screens.closing(self._show, i, rot, self._last), _built(self._pre, i, self._show))

    def finish(self):
        """The planned end: the record is where the last frame puts it, drawn or skipped."""
        self._shared[ANGLE] = self._shared[RUN_ON] = ((self.length - 1) * STEP) % (2 * math.pi)


@dataclass(frozen=True)
class Closing:
    """A14: the ambient picture dissolves into the record, which shrinks to its corner; then the text. Then Spin.

    Own way in: no crossfade. A playing Spin of the show posted meanwhile is what it hands over to. `pre` is as in Landing.
    """

    show: object
    pre: object = field(default=None, compare=False)
    name = "Closing"
    crossfades = False
    moves_tier = False

    @property
    def after(self):
        return Spin(self.show)

    def start(self, shared):
        picture = shared.get(PICTURE)
        last = picture() if picture is not None else None
        last = last.convert("RGB") if last is not None else Image.new("RGB", (screens.W, screens.H), BLACK)
        return _ClosingRun(self.show, shared, last, self.pre)


class _SlowingRun(_TurningRun):
    """The record of the shutdown: it starts from rest at the first frame and slows by SLOWING a frame."""

    def __init__(self, turning, shared):
        super().__init__(turning, shared, SHUTDOWN_FRAMES)

    def angle_at(self, i):
        return STEP * (1 - SLOWING ** (i + 1)) / (1 - SLOWING)  # the sum of the steps so far, in closed form


def _shutting_down():
    """A Turning of S13 Shutting down: the same picture as `screens.boot` at any angle, with all that stands still made once.

    Of the title only what reaches over the record is drawn again: the black behind a line that runs into the
    spin box, and the line on it. Everything else is `screens.boot`'s own picture, made once.
    """
    title, status, sub = SHUTDOWN_TEXT
    still = screens.boot(0.0, title, status, sub)
    x0, y0, x1, y1 = _rect()
    ink = Image.new("RGB", (screens.W, screens.H), BLACK)
    cover = Image.new("L", (screens.W, screens.H), 0)
    d, dm = ImageDraw.Draw(ink), ImageDraw.Draw(cover)
    for i, line in enumerate(title):
        f = DISPLAY(30)
        line = fit(d, line, f, 152)
        b = d.textbbox((4, 30 + 32 * i), line, font=f, anchor="ls")
        if b[2] > 84:
            d.rectangle((0, b[1] - 2, b[2] + 4, b[3] + 2), fill=BLACK)
            dm.rectangle((0, b[1] - 2, b[2] + 4, b[3] + 2), fill=255)
        d.text((4, 30 + 32 * i), line, font=f, fill=INK, anchor="ls")
    ink, cover = ink.crop((x0, y0, x1, y1)), cover.crop((x0, y0, x1, y1))
    tex = neutral_art()

    def full(angle):
        rc = record(tex, REC_R, angle, ring=AMBER)
        box = Image.new("RGB", (x1 - x0, y1 - y0), BLACK)
        box.paste(rc, (REC_C[0] - REC_R - x0, REC_C[1] - REC_R - y0), rc)
        box.paste(ink, (0, 0), cover)
        im = still.copy()
        im.paste(box, (x0, y0))
        return im

    return Turning(full, None)


@dataclass(frozen=True)
class ShutDown:
    """A9: the record slows by 0.92 a frame for 40 frames under SEE YOU SOON; then the light fades out and it is dark.

    Own way in: no crossfade. A post meanwhile takes over, like any; a post once it is dark is kept for `wake()`.
    """

    name = "ShutDown"
    after = None
    crossfades = False
    moves_tier = False
    dark_after = True

    def start(self, shared):
        return _SlowingRun(_shutting_down(), shared)


# ---------------------------------------------------------------------- the rest


class _CollectingRun:
    """The renderer owns the steps: a post names the band the loader has reached, and the record on show walks to it
    one band every COLLECT_STEP seconds, never past it. A run that continues the one before takes over its walk
    and its clock, so the record keeps its angle.
    """

    rate = 20.0

    def __init__(self, request, shared, continues):
        self._request = request
        n = len(request.collections or ())
        self.length = None if n else 1  # with no bands nothing moves: one picture
        self.continues = continues and COLLECTING in shared
        if not self.continues:
            shared[COLLECTING] = {"shown": self._target(), "moved": -COLLECT_STEP, "drawn": None}
        self._walk = shared[COLLECTING]

    def _target(self):
        n = len(self._request.collections or ())
        return max(0, min(self._request.done, n - 1)) if n else 0

    def frame(self, i):
        r, walk = self._request, self._walk
        n = len(r.collections or ())
        if not n:
            return Frame(screens.collecting((), 0, 0.0, r.count, r.order), ROWS)
        target, now = self._target(), i / self.rate
        shown = min(walk["shown"], target)  # never ahead of the loader
        if shown < target and now - walk["moved"] >= COLLECT_STEP - 1e-9:
            shown, walk["moved"] = shown + 1, now
        walk["shown"] = shown
        image = screens.collecting(r.collections, shown, (i % TURN) * STEP, r.count, r.order)
        first, step, _ = screens.collecting_row(n, shown)
        what = (shown, first, r.count, r.collections, r.order)
        # Only the turning record moves between two frames of the same picture; anything else changes the whole panel.
        push = ((3 + (shown - first) * step, 103, 22, 22),) if what == walk["drawn"] else WHOLE
        walk["drawn"] = what
        return Frame(image, push)


@dataclass(frozen=True)
class Collecting:
    """A5: the first-run screen, with the mini record of the band now loading turning.

    Own way in: no crossfade. A post meanwhile goes on from the record on show.
    """

    collections: tuple
    done: int
    count: object = None
    order: tuple = ()  # the bands in the order the loader reaches them; names band i when it has an i-th entry
    name = "Collecting"
    after = None
    crossfades = False

    def start(self, shared):
        return _CollectingRun(self, shared, isinstance(shared.get(SHOWN), Collecting))


class _MenuRun:
    rate = 2.5  # the dots of a searching row take a step every 0.4 s

    def __init__(self, request, searching):
        self._request = request
        self.length = None if searching else 1

    def frame(self, i):
        r = self._request
        return Frame(screens.list_menu(r.title, r.rows, r.sel, r.acc, r.current, i), ROWS)


@dataclass(frozen=True)
class ListMenu:
    """A17, and A6 while a row is `searching`: the dots turn and only the rows that changed are pushed."""

    title: str
    rows: tuple
    sel: int
    acc: tuple
    current: object = None
    data: object = field(default=None, compare=False, repr=False)  # as `Static.data`
    name = "ListMenu"
    after = None

    def start(self, shared):
        return _MenuRun(self, any(row.kind == "searching" for row in self.rows))
