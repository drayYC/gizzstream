"""The screens of the app and the rules that move between them, as one pure `Controller`.

Nothing here starts a thread, sleeps, reads a clock of its own or touches the archive, a player or the
hardware. The app thread calls `handle(event)` for each input event and `step()` on every tick; results of
the worker threads arrive through the `on_*` and `call_done` methods; what the player must do leaves through
`take_commands()`. A test drives all of it with a fake clock and a fake renderer.

A screen is a state name plus a number that grows on every screen change (not on a progress post). Events
carry the token of the screen they were made on, and an event whose token is stale is dropped.

Every state has a row in the tables of `Controller` (`PRESS`, `HOLD`, `TURN`): a screen that learns a control
adds a row, and the hold labels of `_labels_for` follow the same states.
"""
import datetime
import random
from collections import namedtuple
from dataclasses import dataclass, replace

from . import screens, theme
from .anim import Ambient, Boot, Closing, Collecting, Dial, Landing, Opening, RandomTrip, Spin, Static, Travel
from .screens import ShowView

# Seconds.
WIFI_SLOW = 60.0  # S01: the Wi-Fi text changes
VENUE_DELAY = 0.25  # the Dial shows the venue this long after the last detent
TODAY_SHOWN = 3.0  # TODAY IN HISTORY stays this long
IDLE_RESET = 30.0  # a Dial with a show playing goes back to it
NO_AUDIO = 20.0  # a show that has not started playing by now cannot be played
STALL = 3.0  # no movement of the position for this long while playing is OFFLINE
CHIP_SHOWN = 1.5  # the seek chip stays this long after the last seek
COALESCE = 0.25  # skips are sent this long after the last tap
DISAGREE = 3.0  # the player's track is shown if it still differs this long after a jump
SAVE_EVERY = 5.0
FLASH = 0.15  # the Dial's "no show" blink
SEEK_AHEAD, SEEK_BACK = 30.0, -15.0
EPSILON = 1e-6
SLEEP_AFTER = 3600.0  # nothing playing and no input for this long: screen off and the jack muted
OPEN_AHEAD = 3.0  # seconds before the Ambient delay ends that the Opening's frames start building
CLOSE_WAIT = 0.6 # a paused or stopped Spin waits this long for Closing, which a Spin would cut short
AMBIENT_STEP = 180.0  # a new ambient scene this often when no track change brought one
CAPTION_SHOWN = 7.0  # the track name stays on ambient for this long
TAPES_IDLE = 30.0  # the tape list closes after this long without input
RETRY_EVERY = 10.0  # S19: the load is tried again this often
TRIP_YEARS = 20  # the years RANDOM SHOW runs through before it settles
CONTROLS = ("select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year")

# kind -> (seconds shown or None, title, message, hint)
NOTICES = {
    "sonos": (4.0, "SONOS", "Can't find {room}", "Playing on this box instead."),
    "rollback": (5.0, "UPDATE", "Rolled back", "The last update was undone."),
    "month": (4.0, "MENU", "Menus arrive in the next update", "Classic screen: tools/ui_switch.py classic"),
    "nowifi": (None, "NO WI-FI", "Can't reach the archive", "Music resumes on its own"),
}

FLASH_STEPS = (0.0, FLASH, 2 * FLASH, 3 * FLASH)  # flash_off on, off, on, off
HOT = {"month": 0, "day": 1, "year": 2}
PART = {"month": "m", "day": "d", "year": "y"}
COUNTED = ("play", "stop", "pause", "resume", "jump_to", "seek")  # commands whose return the player reports


@dataclass(frozen=True)
class Tape:
    """What the loader worker reports of the show that started: all the controller knows of the audio."""

    collection: str
    date: datetime.date
    shownum: int = 0
    venue: str = ""
    titles: tuple = ()
    sbd: bool = False
    flac: bool = False
    room: str = ""
    tapes: int = 1
    index: int = 0  # the tape's row among the date's tapes; `shownum` is the artist's number


@dataclass
class _Burst:
    """Skip taps since the last one was sent: where the track was and the net move."""

    start: int
    net: int = 0
    last: float = 0.0


# `tape` is the row picked from the tape list, or None when the artist number (`shownum`) is the whole key.
Loading = namedtuple("Loading", "iso shownum started tape", defaults=(None,))
Notice = namedtuple("Notice", "kind left until")  # the screen it came from, and when it ends (None: never)
TapeList = namedtuple("TapeList", "iso ids sel left playing")


class Controller:
    """The state machine. `clock` returns seconds; `lookup(iso, shownum)` returns `(collection, venue)` for a
    date without taking the archive lock; `settings` has `seen_dial_hint`, `visuals`, `ambient_delay_s` and
    `bands`; `today()` is the day for TODAY IN HISTORY. `tapes_of(iso)` gives the identifiers of the tapes of a
    date in archive order, and `rng` picks the RANDOM SHOW; both are seams for the app and the tests.
    `pre_for(kind, view)` gives the pre-built frames ("landing", "opening", "closing") or None.

    The hold bar belongs to the controller: it calls `renderer.hold`, and `renderer.release` when the bar ends
    with nothing newer to show, so the app must not."""

    PRESS = {}  # state -> {control: method name}; filled below the class
    HOLD = {}
    TURN = {}

    def __init__(self, renderer, clock, lookup, settings=None, today=datetime.date.today, tapes_of=None, rng=None,
                 pre_for=None):
        self.renderer, self.clock, self.lookup, self.today = renderer, clock, lookup, today
        self.pre_for = pre_for
        self.hint = bool(settings is not None and not settings.seen_dial_hint)
        self.visuals = getattr(settings, "visuals", True)
        self.ambient_delay = getattr(settings, "ambient_delay_s", 45.0)
        self.bands = getattr(settings, "bands", None)
        self.tapes_of, self.rng = tapes_of, rng or random.Random()
        self._bar, self._held, self._release, self._sink = None, None, False, None
        self.state, self._n, self.screen = "", 0, ""
        self._labels = {}
        self._commands = []
        self._pending = {}
        self.model = None
        self._year_counts = {}
        self._enter("boot")
        self._boot_at = self.clock()
        self._slow = False
        self._reset_dial_bits()
        self._reset_play()
        self.loading = None
        self._next_save = None
        self._ambient_off, self._amb_step, self._amb_track, self._amb_last = False, 0, 0, 0.0
        self._caption_until = 0.0
        self._warmed = None  # the idle spell whose Opening frames were asked for
        self._spin_at = None
        self._notice, self._queued, self._retry_at = None, [], None
        self._tapes, self._sleeping_from = None, None
        self._post(Boot())

    # ------------------------------------------------------------------ what the app reads

    def label_for(self, control):
        """The hold label of `control` on this screen, or None. A plain read, safe from the input thread."""
        return self._labels.get(control)

    def take_commands(self):
        """The commands for the player since the last call, oldest first, each `(name, *arguments)`."""
        out, self._commands = self._commands, []
        return out

    @property
    def busy(self):
        return any(self._pending.values())

    def _post(self, request, knob=False):
        """Post `request`, or keep it for when the hold bar ends: a post would end the bar early."""
        if self._sink is not None:
            self._sink.append(request)
        elif self._bar is not None:
            self._held = (request, knob)
        else:
            self._held, self._release = None, False
            self.renderer.post(request, knob=knob)

    def _bar_ended(self):
        """The newest request kept while the bar was up goes out; with none, the bar is only taken down."""
        held, self._held = self._held, None
        if held is not None:
            self._release = False
            self.renderer.post(held[0], knob=held[1])
        elif self._release:
            self._release = False
            self.renderer.release()

    def on_slow_scene(self, name, fps):
        """The renderer found a scene too slow. Only the ambient scene turns itself off, until the next start."""
        if name == "Ambient":
            self._ambient_off = True

    def on_sonos_missing(self, room):
        """The saved Sonos room was not found: S17, shown on the first screen that can take it."""
        self._queued.append(("sonos", room))

    def on_rolled_back(self):
        self._queued.append(("rollback", ""))

    def on_no_wifi(self):
        """A load found no network: S19 over the load, which is tried again every 10 s."""
        if self.state == "travel" and self.loading:
            self._show_notice("nowifi", self.clock(), left="dial")
            self._retry_at = self.clock() + RETRY_EVERY

    # ------------------------------------------------------------------ results of the workers

    def on_ip(self, ip):
        if self.state == "boot" and ip:
            self._enter("loading")
            self._post(Boot(status="Loading shows", sub="Almost there"))

    def on_collecting(self, collections, done, count=None):
        if self.state in ("boot", "loading", "collecting"):
            if self.state != "collecting":
                self._enter("collecting")
            self._post(Collecting(tuple(collections), done, count))

    def on_loaded(self, model, saved_date=None):
        """The archive is ready. The Dial opens on the saved show's date, and nothing plays."""
        self.model = model
        self._year_counts = model.snap.year_counts()
        if saved_date is not None:
            model.set_date(saved_date)
        self._enter("dial")
        self._post_dial(settled=True)

    def on_snapshot(self, snap):
        """The archive changed under an update: the Dial's dates, year range and counts follow it."""
        if self.model is None:
            return
        self.model.replace_snapshot(snap)
        self._year_counts = snap.year_counts()
        if self.state == "dial":
            self._post_dial(hot=self._hot, direction=self._direction, settled=self._settled)

    def _is_current_load(self, tape):
        """A report of a play counts only for the load that is waited for: an older one's report is not ours."""
        want = self.loading
        if want is None or tape.date.isoformat() != want.iso:
            return False
        return tape.index == want.tape if want.tape is not None else tape.shownum == want.shownum

    def on_playing(self, tape, track=0):
        """The show started playing. Dropped when it was cancelled or replaced in the meantime."""
        if not self._is_current_load(tape):
            return
        now = self.clock()
        self.loading = None
        self.tape, self.play_state = tape, "play"
        self.track, self._pos, self._dur, self._read_at = track, 0.0, None, now
        self._reset_stall(now)
        self._next_save = now + SAVE_EVERY
        if self._arriving():
            self._retry_at, self._notice = None, None
            self.model.set_date(tape.date, tape.shownum)  # a tape picked from the list may be another artist's
            self._enter("playing")
            self._post(Landing(self._view(now), self._pre("landing", self._view(now))))
            self._last_view = self._view(now)
            self._last_post = now
        elif self.state == "dial":
            self._post_dial(settled=self._settled, hot=self._hot)

    def on_position(self, pos, dur, read_at, track=None):
        """A reading of the player; `pos` None when it could not be read."""
        now = self.clock()
        self._known = pos is not None
        if pos is None:
            self._reset_stall(now)
            return
        if self._last_pos is None or pos != self._last_pos:
            self._last_move = now
            if self.offline:
                self.offline = False
        self._last_pos = pos
        self._pos, self._dur, self._read_at = pos, dur, read_at
        self._player_track = track
        if (track is not None and track != self.track and self._burst is None and self._verify_at is None
                and not self.busy):
            self.track, self._pos = track, pos

    def on_track(self, index):
        """The player moved to track `index` on its own."""
        self._player_track = index

    def on_ended(self):
        if self.tape and self.state in ("playing", "paused", "ambient"):
            self._close_ambient(self.clock())
            self.play_state = "ended"
            self._enter("paused")
            self._post_play(self.clock(), bump=True)

    def on_external_pause(self, paused):
        """The room was paused or resumed from outside (the Sonos app)."""
        want = "pause" if paused else "play"
        if self.tape and self.play_state in ("play", "pause") and self.play_state != want:
            self.play_state = want
            if self.state in ("playing", "paused", "ambient"):
                self._close_ambient(self.clock())
                self._enter("playing" if want == "play" else "paused")
                self._post_play(self.clock(), bump=True)

    def on_player_error(self):
        if self.state == "travel":
            self._cant_play(self.clock())

    def call_done(self, name):
        """A counted command returned. A stall is counted again from here."""
        now = self.clock()
        if self._pending.get(name):
            self._pending[name] -= 1
        self._reset_stall(now)
        if name == "jump_to":
            self._verify_at = now + DISAGREE

    # ------------------------------------------------------------------ input

    def handle(self, event):
        # The bar's own end counts even from a screen that has gone by, or the bar would stay up.
        ends = self._bar is not None and event.control == self._bar and event.kind in ("hold", "tap", "hold_cancel")
        if ends:
            self._bar, self._release = None, True
        try:
            self._handle(event)
        finally:
            if ends:
                self._bar_ended()

    def _handle(self, event):
        if event.screen != self.screen:
            return
        now = self.clock()
        self._touched = now
        if event.kind == "hold_progress":
            if self._bar is None:  # the label goes up once; a second control's bar is not drawn
                self._bar = event.control
                self.renderer.hold(event.label or "")
            return
        if event.kind in ("press", "tap"):
            table = self.PRESS
        elif event.kind in ("hold", "repeat"):
            table = self.HOLD
        elif event.kind == "turn":
            method = self.TURN.get(self.state)
            if method:
                getattr(self, method)(event, now)
            return
        else:
            return  # hold_cancel only ends the bar, above
        method = table.get(self.state, {}).get(event.control)
        if method:
            getattr(self, method)(event, now)

    def step(self, now=None):
        """Runs every timer that is due at `now` (the clock when not given)."""
        now = self.clock() if now is None else now
        if self.state == "boot" and not self._slow and now - self._boot_at >= WIFI_SLOW:
            self._slow = True
            self._post(Boot(status="Still looking for Wi-Fi", sub="Check that the router is on"))
        self._step_dial(now)
        self._step_play(now)
        self._step_screens(now)
        if self.loading and self.state in ("travel", "dial") and now - self.loading.started >= NO_AUDIO:
            if self.state == "travel":
                self._cant_play(now)
            else:
                self._cancel_load()
        if self._next_save is not None and now >= self._next_save:
            self._next_save = now + SAVE_EVERY
            self._emit("save", counted=False)

    # ------------------------------------------------------------------ screens

    def _enter(self, state):
        self._n += 1
        self.state = state
        self.screen = f"{state}:{self._n}"
        self._labels = self._labels_for(state)
        self._entered = self.clock()

    def _labels_for(self, state):
        """The hold policy: labels only on the Dial and the two Playing screens."""
        if state not in ("dial", "playing", "paused"):
            return {}
        labels = {"play_pause": "HOLD: RANDOM SHOW", "day": "HOLD: SCREEN OFF"}
        if getattr(self, "tape", None):
            labels["ffwd"], labels["rewind"] = "HOLD: SKIP AHEAD", "HOLD: SKIP BACK"
        if len(self._tapes_here(state)) >= 2:
            labels["select"] = "HOLD: PICK A TAPE"
        return labels

    def _tapes_here(self, state):
        """The tape identifiers of the date this screen is about: the playing show's, or the Dial's."""
        iso = self._focus_iso(state)
        if iso is None:
            return ()
        if self.tapes_of is not None:
            return tuple(self.tapes_of(iso))
        return tuple(f"tape{i + 1}" for i in range(self.model.snap.tapes.get(iso, 0)))

    def _focus_iso(self, state):
        if state in ("playing", "paused") and self.tape:
            return self.tape.date.isoformat()
        return self.model.fmtdate() if self.model is not None else None

    def _reset_dial_bits(self):
        self._hot, self._direction = None, 1
        self._settled, self._settle_at = True, None
        self._top_left, self._today_until = None, None
        self._flash_off, self._flash = False, []
        self._touched = self.clock()

    def _reset_play(self):
        self.tape = None
        self.play_state = "stop"
        self.track, self._pos, self._dur, self._read_at = 0, 0.0, None, 0.0
        self._player_track = None
        self._burst, self._verify_at = None, None
        self._chip, self._chip_until, self._seek_total = None, None, 0.0
        self.offline, self._known, self._last_pos, self._last_move = False, False, None, 0.0
        self._last_view, self._last_post, self._last_seek = None, 0.0, None

    def _emit(self, name, *args, counted=True):
        self._commands.append((name, *args))
        if counted and name in COUNTED:
            self._pending[name] = self._pending.get(name, 0) + 1

    def _reset_stall(self, now):
        self._last_move = now

    # ---- Dial

    def _post_dial(self, hot=None, direction=1, settled=True, knob=False):
        m = self.model
        iso = m.fmtdate()
        if self.state == "dial":
            self._labels = self._labels_for("dial")  # the date may have changed to one with two tapes
        has = iso in m.snap.artists
        collection, venue = self.lookup(iso, m.shownum)
        show = ShowView(collection, (m.m, m.d, m.y + m.first_year), venue if settled and has else "",
                        tapes=m.snap.tapes.get(iso, 1))
        now_playing = self._view(self.clock()) if self._playing() else None
        self._hot, self._direction, self._settled = hot, direction, settled
        self._post(
            Dial(show, m.snap.show_days(m.y + m.first_year, m.m), self._year_counts, hot=hot, direction=direction,
                 settled=settled, now_playing=now_playing, top_left=self._top_left, hint=self.hint,
                 flash_off=self._flash_off),
            knob=knob,
        )

    def _playing(self):
        return bool(self.tape) and self.play_state in ("play", "pause")

    def _step_dial(self, now):
        if self.state != "dial":
            return
        if self._flash and now - self._flash[0][0] >= -EPSILON:  # sums of 0.15 land a hair under their sum
            self._flash_off = self._flash.pop(0)[1]
            self._post_dial(hot=self._hot, direction=self._direction, settled=True)
        if self._settle_at is not None and now >= self._settle_at:
            self._settle_at = None
            self._post_dial(hot=self._hot, direction=self._direction, settled=True)
        if self._today_until is not None and now >= self._today_until:
            self._today_until, self._top_left = None, None
            self._post_dial(settled=True)
        if self._playing() and now - self._touched >= IDLE_RESET:
            self._back_to_playing(now)

    def _dial_turn(self, e, now):
        self._top_left, self._today_until, self._flash, self._flash_off = None, None, [], False
        self.model.turn(PART[e.control], e.direction * max(1, e.steps))
        if self.hint:
            self.hint = False
            self._emit("seen_dial_hint", counted=False)
        self._settle_at = now + VENUE_DELAY
        self._post_dial(hot=HOT[e.control], direction=e.direction, settled=False, knob=True)

    def _dial_select(self, e, now):
        m = self.model
        if not m.tape_available():
            self._flash = [(now + t, bool(i % 2 == 0)) for i, t in enumerate(FLASH_STEPS)]
            self._flash_off = self._flash.pop(0)[1]
            self._post_dial(hot=self._hot, settled=True)
            return
        if self.tape and (m.date, m.shownum) == (self.tape.date, self.tape.shownum) and self._playing():
            self._back_to_playing(now)
            return
        self._start_travel(m.fmtdate(), m.shownum, now)

    def _dial_day(self, e, now):
        date, shownum = self.model.next_show()
        self.model.set_date(date, shownum)
        self._top_left, self._today_until = None, None
        self._post_dial(hot=1, settled=True)

    def _dial_year(self, e, now):
        today = self.today()
        m = self.model
        years = sorted({int(d[:4]) for d in m.dates if d[5:] == f"{today.month:02d}-{today.day:02d}"})
        if not years:
            return
        on_today = (m.m, m.d) == (today.month, today.day)
        later = [y for y in years if y > m.y + m.first_year]
        year = (later or years)[0] if on_today else years[0]
        m.set_date(datetime.date(year, today.month, today.day))
        self._top_left, self._today_until = "TODAY IN HISTORY", now + TODAY_SHOWN
        self._post_dial(settled=True)

    def _dial_stop(self, e, now):
        if self.tape:
            self._emit("stop")
            self.play_state = "stop"
            self._labels = self._labels_for("dial")
            self._post_dial(hot=self._hot, settled=self._settled)

    def _back_to_playing(self, now):
        """Show the playing show again, with the Dial set to it."""
        self.model.set_date(self.tape.date, self.tape.shownum)
        self._enter("playing" if self.play_state == "play" else "paused")
        self._post_play(now, bump=True)

    # ---- Travel

    def _start_travel(self, iso, shownum, now, years=None, tape=None):
        """Start loading a show; `years` (RANDOM SHOW) runs through them first and then settles as Travel.
        `tape` is the row of the tape list, which then names the tape; `shownum` names the artist otherwise."""
        m = self.model
        collection, venue = self.lookup(iso, shownum)
        date = datetime.date.fromisoformat(iso)
        show = ShowView(collection, (date.month, date.day, date.year), venue, tapes=m.snap.tapes.get(iso, 1))
        from_year = self.tape.date.year if self.tape else m.first_year
        trip = Travel(show, from_year) if years is None else RandomTrip(show, years)
        old, self.loading = self.loading, Loading(iso, shownum, now, tape)
        if old is not None and (old.iso, old.shownum, old.tape) != (iso, shownum, tape):
            self._emit("cancel_play", counted=False)  # the old show must not start behind the new one
        self._enter("travel")
        self._emit_play()
        self._post(trip)

    def _emit_play(self):
        want = self.loading
        self._emit("play", want.iso, want.shownum, *(() if want.tape is None else (want.tape,)))

    def _travel_stop(self, e, now):
        self._cancel_load()
        self._enter("dial")
        self._post_dial(settled=True)

    def _cancel_load(self):
        """Give up the load. The player is stopped only if the play may have reached it (still in flight): one that
        failed before it started has nothing to stop, and a stop would end audio that is not this load's."""
        reached = bool(self._pending.get("play"))
        self.loading = None
        if reached or not self.tape:  # else an earlier show still plays: its state and now-playing info stand
            self.play_state = "stop"
        self._emit("cancel_play", counted=False)
        if reached:
            self._emit("stop")
        if self.state == "dial":
            self._labels = self._labels_for("dial")
            self._post_dial(hot=self._hot, settled=self._settled)

    def _to_dial_turn(self, e, now):
        """A date knob on any other screen opens the Dial (a load in progress goes on) and turns it."""
        if self.state in ("playing", "paused", "ambient") and self.tape:
            self.model.set_date(self.tape.date, self.tape.shownum)
        self._reset_dial_bits()
        self._enter("dial")
        self._dial_turn(e, now)

    def _cant_play(self, now):
        iso = self.loading.iso if self.loading else self.model.fmtdate()
        d = datetime.date.fromisoformat(iso)
        text = f"{screens.MON[d.month - 1]} {d.day}, {d.year}"
        self._enter("cantplay")
        self._post(Static("CantPlay", lambda: screens.notice("COULDN'T PLAY", text, "Press SELECT to try again")))

    def _retry(self, e, now):
        if self.loading:
            self._start_travel(self.loading.iso, self.loading.shownum, now, tape=self.loading.tape)

    # ---- Playing

    def _view(self, now):
        t = self.tape
        frac = None
        pos = self._shown_pos(now)
        if self._dur:
            frac = max(0.0, min(1.0, pos / self._dur))
        title = t.titles[self.track] if 0 <= self.track < len(t.titles) else ""
        return ShowView(t.collection, (t.date.month, t.date.day, t.date.year), t.venue, title, self.track + 1,
                        max(1, len(t.titles)), frac if frac is not None else 0.0, t.sbd, t.flac, t.room,
                        self.offline, t.tapes)

    def _shown_pos(self, now):
        if self.play_state == "play" and not self.offline and self._known:
            return self._pos + max(0.0, now - self._read_at)
        return self._pos

    def _post_play(self, now, bump=False):
        if self._spin_at is not None:
            if self.play_state != "play" and now < self._spin_at:
                return  # Closing is still running; a paused Spin now would cut it
            self._spin_at, bump = None, True
        view = self._view(now)
        seek = None
        if self._chip is not None:
            seek = (self._seek_total, self._chip[0], self._chip[1])
        last = self._last_view
        if not bump and last is not None and seek == self._last_seek:
            if view == last:
                return
            # Only the bar moved: once a second is enough for a bar.
            if now - self._last_post < 1.0 and replace(view, frac=0) == replace(last, frac=0):
                return
        self._last_view, self._last_post, self._last_seek = view, now, seek
        if self.state == "ambient":
            self._post(Ambient(view, self._amb_step, now < self._caption_until))
        else:
            self._post(Spin(view, state=self.play_state, seek=seek))

    def _step_play(self, now):
        if not self.tape:
            return
        if self._burst is not None:
            self._flush_skip(now)
        if self._verify_at is not None and now >= self._verify_at:
            self._verify_at = None
            if self._burst is None and self._player_track is not None and self._player_track != self.track:
                self.track = self._player_track
                self._pos, self._read_at = 0.0, now
        judged = self.play_state == "play" and self._known and not self.busy
        if judged and not self.offline and now - self._last_move > STALL:
            self.offline = True
        if self._chip is not None and now >= self._chip_until:
            self._chip, self._seek_total = None, 0.0
        if self.state == "ambient":
            self._step_ambient(now)
        if self.state in ("playing", "paused", "ambient"):
            self._post_play(now)

    def _toggle(self, e, now):
        if not self.tape:
            return
        if self.play_state == "play":
            self._emit("pause")
            self.play_state = "pause"
        else:
            self._emit("resume")
            self.play_state = "play"
            self._reset_stall(now)
        if self.state == "dial":
            self._labels = self._labels_for("dial")
            self._post_dial(hot=self._hot, settled=self._settled)
            return
        self._enter("playing" if self.play_state == "play" else "paused")
        self._post_play(now, bump=True)

    def _stop(self, e, now):
        if not self.tape:
            return
        self._emit("stop")
        self.play_state = "stop"
        self._burst = None
        self._enter("paused")
        self._post_play(now, bump=True)

    def _tap_skip(self, e, now):
        if not self.tape:
            return
        b = self._burst
        if b is None:
            b = self._burst = _Burst(start=self.track)
        b.net += 1 if e.control == "ffwd" else -1
        b.last = now
        if self._sends(b):
            self.track = self._target(b)
            self._pos, self._read_at, self.offline = 0.0, now, False
            self._post_play(now)
        self._flush_skip(now)

    def _target(self, b):
        return max(0, min(len(self.tape.titles) - 1, b.start + b.net)) if self.tape.titles else 0

    def _sends(self, b):
        """False for a burst that only pushes forward on the last track: nothing to do, nothing to show."""
        return not (b.net > 0 and self._target(b) == b.start)

    def _flush_skip(self, now):
        b = self._burst
        if b is None or now - b.last < COALESCE or self.busy:
            return
        self._burst = None
        if self._sends(b):
            self._emit("jump_to", self._target(b))

    def _seek(self, e, now):
        if not self.tape or self._pending.get("seek"):
            return
        delta = SEEK_AHEAD if e.control == "ffwd" else SEEK_BACK
        self._emit("seek", delta)
        if self.state in ("playing", "paused"):
            self._seek_total += delta
            pos = max(0.0, self._shown_pos(now) + delta)
            if self._dur:
                pos = min(pos, self._dur)
            self._pos, self._read_at = pos, now
            self._chip, self._chip_until = (pos, self._dur), now + CHIP_SHOWN
            self._post_play(now)

    # ---- Holds: tapes (S08), random show (S09), screen off (S14)

    def _show_state(self, state, now):
        """Draw again the screen that a menu, a notice or sleep came from."""
        if state in ("playing", "paused") and self.tape:
            self._enter("playing" if self.play_state == "play" else "paused")
            self._post_play(now, bump=True)
        else:
            self._enter("dial")
            self._post_dial(settled=True)

    def _hold_select(self, e, now):
        iso, ids = self._focus_iso(self.state), self._tapes_here(self.state)
        if len(ids) < 2:
            return
        playing = self.tape.index if self.tape and self.tape.date.isoformat() == iso else None
        sel = playing if playing is not None and playing < len(ids) else 0
        self._tapes = TapeList(iso, ids, sel, self.state, playing)
        self._enter("tapes")
        self._post_tapes()

    def _post_tapes(self, knob=False):
        t = self._tapes
        acc = theme.band(self.lookup(t.iso, min(t.sel, len(t.ids) - 1))[0], self.bands)[1]
        self._post(Static("Tapes", lambda: screens.tape_list(t.ids, t.sel, acc, t.playing)), knob=knob)

    def _tapes_turn(self, e, now):
        t = self._tapes
        sel = max(0, min(len(t.ids), t.sel + e.direction * max(1, e.steps)))  # the row after the tapes is BACK
        if sel != t.sel:
            self._tapes = t._replace(sel=sel)
            self._post_tapes(knob=True)

    def _tapes_choose(self, e, now):
        t = self._tapes
        if t.sel >= len(t.ids):
            self._tapes_close(e, now)
        elif t.sel == t.playing and self._playing():
            self._back_to_playing(now)
        else:
            self.model.set_date(datetime.date.fromisoformat(t.iso))
            self._start_travel(t.iso, 0, now, tape=t.sel)

    def _tapes_close(self, e, now):
        self._show_state(self._tapes.left, now)

    def _hold_play(self, e, now):
        dates = self.model.dates
        if not dates:
            return
        iso = self.rng.choice(dates)
        collection = self.lookup(iso, 0)[0]
        first, last = theme.year_range(collection, self.bands) or (self.model.first_year, self.today().year)
        years = tuple(self.rng.randint(first, last) for _ in range(TRIP_YEARS))
        self.model.set_date(datetime.date.fromisoformat(iso), 0)
        self._start_travel(iso, 0, now, years)

    def _hold_day(self, e, now):
        self._sleep()

    def _sleep(self):
        self._sleeping_from = self.state
        self._enter("sleep")
        self.renderer.sleep()

    def _wake(self, e, now):
        """Any control wakes the screen it left, and does nothing else."""
        left, self._sleeping_from = self._sleeping_from, None
        self._sink = []
        try:
            self._show_state(left, now)
        finally:
            shown, self._sink = self._sink, None
        self.renderer.wake(shown[-1] if shown else None)

    # ---- Ambient (S20)

    def _pre(self, kind, view):
        return self.pre_for(kind, view) if self.pre_for is not None else None

    def _ambient_due(self, now):
        return (self.state == "playing" and self.visuals and not self._ambient_off and self.tape
                and self._bar is None and now - max(self._touched, self._entered) >= self.ambient_delay)

    def _warm_opening(self, now):
        """Playing and idle for the delay less OPEN_AHEAD: asking for the Opening's frames starts building them, once
        for each idle spell."""
        start = max(self._touched, self._entered)
        if (self.state == "playing" and self.visuals and not self._ambient_off and self.tape and self._bar is None
                and start != self._warmed and now - start >= self.ambient_delay - OPEN_AHEAD):
            self._warmed = start
            self._pre("opening", self._view(now))

    def _open_ambient(self, now):
        view = self._view(now)
        self._pre("closing", view)  # the way out is built while the screen is open
        self._enter("ambient")
        self._amb_step, self._amb_track, self._amb_last, self._caption_until = 0, self.track, now, 0.0
        self._last_view, self._last_post = view, now
        self._post(Opening(view, self._pre("opening", view)))
        self._post(Ambient(view, 0))

    def _post_ambient(self, now, caption):
        view = self._view(now)
        self._last_view, self._last_post = view, now
        self._caption_until = now + CAPTION_SHOWN if caption else 0.0
        self._post(Ambient(view, self._amb_step, caption))

    def _step_ambient(self, now):
        if self.track != self._amb_track:
            self._amb_track, self._amb_last, self._amb_step = self.track, now, self._amb_step + 1
            self._post_ambient(now, True)
        elif now - self._amb_last >= AMBIENT_STEP:
            self._amb_last, self._amb_step = now, self._amb_step + 1
            self._post_ambient(now, False)

    def _close_ambient(self, now):
        """Closing runs, and a playing Spin posted at once is what it hands over to; a paused one waits."""
        if self.state == "ambient":
            view = self._view(now)
            self._post(Closing(view, self._pre("closing", view)))
            self._spin_at = now + CLOSE_WAIT

    def _ambient_press(self, e, now):
        """Any control closes the ambient screen and does what it does on Playing; Month only closes."""
        method = None if e.control == "month" else self.PRESS["playing"].get(e.control)
        self._close_ambient(now)
        self._enter("playing")
        if method:
            getattr(self, method)(e, now)

    # ---- Notices (S17, S19, Rolled back, Month)

    def _arriving(self):
        """A load is on its way to Playing: Travel, or the No Wi-Fi notice over it."""
        return self.state == "travel" or (self.state == "notice" and self._notice.kind == "nowifi")

    def _show_notice(self, kind, now, room="", left=None):
        seconds, title, message, hint = NOTICES[kind]
        self._notice = Notice(kind, left or self.state, None if seconds is None else now + seconds)
        self._enter("notice")
        message = message.format(room=room)
        self._post(Static("Notice", lambda: screens.notice(title, message, hint)))

    def _month(self, e, now):
        self._show_notice("month", now)

    def _notice_close(self, e, now):
        n, self._notice = self._notice, None
        if n.kind == "nowifi":
            self._retry_at = None
            self._cancel_load()
        self._show_state(n.left, now)

    def _step_screens(self, now):
        """Timers of the screens above: notices, the tape list, sleep, the notices waiting, ambient."""
        n = self._notice
        if self.state == "notice":
            if n.until is not None and now >= n.until:
                self._notice_close(None, now)
            elif n.kind == "nowifi" and now >= self._retry_at:
                self._retry_at = now + RETRY_EVERY
                if self.loading and not self._pending.get("play"):
                    self._emit_play()
        elif self.state == "tapes":
            if now - self._touched >= TAPES_IDLE:
                self._tapes_close(None, now)
        elif (self.state in ("dial", "paused") and self.play_state != "play"
              and now - max(self._touched, self._entered) >= SLEEP_AFTER):
            self._sleep()
            self._emit("audio_device", "null", counted=False)
        elif self._queued and self.state in ("dial", "playing", "paused") and self._bar is None:
            kind, room = self._queued.pop(0)
            self._show_notice(kind, now, room)
        elif self._ambient_due(now):
            self._open_ambient(now)
        self._warm_opening(now)


# One row per state; a later screen adds its own rows and entries here.
Controller.PRESS = {
    "dial": {"select": "_dial_select", "day": "_dial_day", "year": "_dial_year", "stop": "_dial_stop",
             "play_pause": "_toggle", "month": "_month"},
    "travel": {"stop": "_travel_stop"},
    "playing": {"play_pause": "_toggle", "stop": "_stop", "ffwd": "_tap_skip", "rewind": "_tap_skip",
                "month": "_month"},
    "paused": {"play_pause": "_toggle", "stop": "_stop", "ffwd": "_tap_skip", "rewind": "_tap_skip",
               "month": "_month"},
    "cantplay": {"select": "_retry"},
    "ambient": {c: "_ambient_press" for c in CONTROLS},
    "notice": {c: "_notice_close" for c in CONTROLS},
    "sleep": {c: "_wake" for c in CONTROLS},
    "tapes": {"select": "_tapes_choose", "day": "_tapes_choose", "year": "_tapes_choose", "stop": "_tapes_close",
              "month": "_tapes_close"},
}
_HOLDS = {"ffwd": "_seek", "rewind": "_seek", "select": "_hold_select", "play_pause": "_hold_play",
          "day": "_hold_day"}
Controller.HOLD = {"dial": dict(_HOLDS), "playing": dict(_HOLDS), "paused": dict(_HOLDS)}
Controller.TURN = {"dial": "_dial_turn", "travel": "_to_dial_turn", "playing": "_to_dial_turn",
                   "paused": "_to_dial_turn", "cantplay": "_to_dial_turn", "ambient": "_to_dial_turn",
                   "notice": "_notice_close", "sleep": "_wake", "tapes": "_tapes_turn"}
