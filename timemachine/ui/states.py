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
import logging
import random
from collections import namedtuple
from dataclasses import dataclass, field, replace

from . import menus, scenes, screens, theme, viz
from .anim import (Ambient, Boot, Closing, Collecting, Dial, Landing, ListMenu, Opening, RandomTrip, Said, ShutDown,
                   Spin, Static, Travel)
from .screens import ShowView

logger = logging.getLogger(__name__)

# Seconds.
WIFI_SLOW = 60.0  # S01: the Wi-Fi text changes
VENUE_DELAY = 0.25  # the Dial shows the venue this long after the last detent
TODAY_SHOWN = 3.0  # TODAY IN HISTORY stays this long
IDLE_RESET = 30.0  # a Dial with a show playing goes back to it
NO_AUDIO = 60.0  # a show that has not started playing by now cannot be played
STALL = 3.0  # no movement of the position for this long while playing is OFFLINE
CHIP_SHOWN = 1.5  # the seek chip stays this long after the last seek
COALESCE = 0.6  # skips are sent this long after the last tap
JUMP_WINDOW = 4.0  # after the newest jump returns, only presses move the track; equals sonos.SKIP_TRUST_SECONDS
SAVE_EVERY = 5.0
FLASH = 0.15  # the Dial's "no show" blink
SEEK_AHEAD, SEEK_BACK = 30.0, -15.0
EPSILON = 1e-6
SLEEP_AFTER = 3600.0  # nothing playing and no input for this long: screen off and the jack muted
OPEN_AHEAD = 3.0  # seconds before the Ambient delay ends that the Opening's frames start building
CLOSE_WAIT = 0.6 # a paused or stopped Spin waits this long for Closing, which a Spin would cut short
AMBIENT_STEP = 180.0  # a new ambient scene this often when no track change brought one
MELT_GAP = 1.0  # a melt is 20 frames at 20 a second: the next one is posted no sooner after it, so none is cut
CAPTION_SHOWN = 7.0  # the track name stays on ambient for this long
PLAYED_SLACK = 5.0  # a position that moved as far as the clock did, within this, was played to and not sought to
DIAL_WAIT = 3.0  # Loading or Collecting waits this long for the saved date's facts before the Dial opens without them
TAPES_IDLE = 30.0  # the tape list closes after this long without input
MENU_IDLE = 30.0  # so do the menu levels that wait for a choice
INFO_SHOWN = 60.0  # Info closes after this long, to the menu
SHUTDOWN_SECONDS = 2.6  # ShutDown's 40 frames at 20 a second, then the light's 0.6 s fade; the power-off waits for it
RESTART_SECONDS = 1.0  # the reboot waits this long after Restart is confirmed, so "BE RIGHT BACK" can be read
RESTART_LATEST = 5.0  # the reboot goes this long after the confirm even if the panel never reported the screen
REFUSED_SECONDS = 4.0  # "Couldn't restart" stays this long, then the menu
SWITCHED_SECONDS = 2.0  # "Speaker changed" stays this long, then the screen the menu came from
SWITCH_FAILED_SECONDS = 4.0  # "Couldn't switch" stays this long, then the speaker list
UPDATE_FIRST = "Checking..."  # the updater's own first text, shown before its worker has said anything
UPDATE_WORKING, UPDATE_DONE = "One moment", "Press any button"  # the line under the status while it works, and after
SETUP_SWAP = 6.0  # Wi-Fi setup: the code and its words take turns this often
JOINED_SECONDS = 3.0  # "Joined ..." stays this long, then the Dial or Loading
RETRY_EVERY = 10.0  # S19: the load is tried again this often
TRIP_YEARS = 20  # the years RANDOM SHOW runs through before it settles
CONTROLS = ("select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year")

# kind -> (seconds shown or None, title, message, hint)
NOTICES = {
    "sonos": (4.0, "SONOS", "Can't find {room}", "Playing on this box instead."),
    "rollback": (5.0, "UPDATE", "Rolled back", "The last update was undone."),
    "nowifi": (None, "NO WI-FI", "Can't reach the archive", "Music resumes on its own"),
}
SAID_NOTICES = {"sonos": "no-speaker", "rollback": "rolled-back", "nowifi": "no-wifi"}

FLASH_STEPS = (0.0, FLASH, 2 * FLASH, 3 * FLASH)  # flash_off on, off, on, off
HOT = {"month": 0, "day": 1, "year": 2}
PART = {"month": "m", "day": "d", "year": "y"}
COUNTED = ("play", "stop", "pause", "resume", "jump_to", "seek", "switch")  # commands whose return the player reports
# Screens over which a show that ends loads the next one with the screen kept (TOUR MODE); Playing, Paused and
# Ambient tour with Travel instead. Boot, Loading, Collecting, Travel, Can't play, Update, Power, Switching and
# Wi-Fi setup are left out on purpose: a load is already running there, or the box is stopping or not ready.
TOUR_QUIET = ("dial", "tapes", "bandpick", "notice", "sleep", "menu", "settings", "artist", "speaker", "confirm",
              "info", "thisday", "volume", "favorites")
LIST_EVERY = 1.0  # seconds between two redraws of the Favorites list for new rows
SAVED_SECONDS = 2.0  # "Favorite added" stays this long
# the hint the app sends with a saved favorite -> the line that says how its copy will go
SAVED_HINTS = {"copy": "Copying it to this box.", "audience": "Copying an audience tape for offline.",
               "another": "Copying another tape for offline.", "streams": "This one streams only."}
PLAYING_SCREENS = ("playing", "paused", "ambient")  # the screens about the loaded show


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
    # The tape's row among the date's tapes, -1 when it is not one of them; `shownum` is the artist's number.
    index: int = 0
    mtx: bool = False
    # A favorite of a band that was not chosen when it was loaded: `shownum` and `index` then name nothing on the
    # Dial. Set for the length of the load, so a later change of bands does not move it.
    foreign: bool = False
    # The number of the play that made this report, so that one of a replaced play can be told apart; 0: none
    load: int = field(default=0, compare=False)
    savable: bool = True  # False: the tape has no record to make a copy from
    # Out of comparisons, as in `ShowView`
    kind: str = field(default="", compare=False)
    saved: bool = field(default=False, compare=False)


@dataclass
class _Burst:
    """Skip taps since the last one was sent: where the track was and the net move."""

    start: int
    net: int = 0
    last: float = 0.0


# `tape` is the row picked from the tape list, or None when the artist number (`shownum`) is the whole key.
# `quiet` is a TOUR MODE load that keeps the screen it started on (no Travel). `band` is set for a pick from the
# Favorites list: the band then names the show, since `shownum` means nothing for a band that is not chosen.
Loading = namedtuple("Loading", "iso shownum started tape quiet band", defaults=(None, False, ""))
AmbientWant = namedtuple("AmbientWant", "step name caption warm")  # the ambient scene being made, not yet shown
Notice = namedtuple("Notice", "kind left until")  # the screen it came from, and when it ends (None: never)
TapeList = namedtuple("TapeList", "iso ids sel left playing rows", defaults=(None,))
BandPick = namedtuple("BandPick", "iso artists counts sel")  # the bands of a date, their tape counts, the row
SETUP_TITLE = ("WI-FI", "SETUP")  # the title of the Wi-Fi setup screens that turn the record


@dataclass
class _Setup:
    """What the Wi-Fi setup screens show: where it started ("boot" or "menu"), the hotspot and its code, the view
    (starting, qr, phone, joining, joined, trying, leaving), which of the code and its words shows, and the timers."""

    origin: str
    ssid: str = ""
    matrix: tuple = ()
    view: str = "starting"
    text: bool = False
    swap_at: float = 0.0
    network: str = ""
    until: float = 0.0
    ip_ready: bool = False
    left: bool = False


class Controller:
    """The state machine. `clock` returns seconds; `lookup(iso, shownum)` returns `(collection, venue)` for a
    date without taking the archive lock; `settings` has `seen_dial_hint`, `visuals`, `ambient_delay_s` and
    `bands`; `today()` is the day for TODAY IN HISTORY. `tapes_of(iso)` gives the identifiers of the tapes of a
    date in archive order, and `rng` picks the RANDOM SHOW; both are seams for the app and the tests.
    `pre_for(kind, view)` gives the pre-built frames ("landing", "opening", "closing") or None, and starts
    building the text frames for that view. `pre_ahead(kind, view)` only starts the frames that need no
    text (the record and the scene), for a moment when the track is not known yet.

    `paper` is True for the paper look: it has its own menu, and its requests say in `data` what they show.

    `art_for(view, titles, elapsed, step)` gives the `anim.Art` for a moment of a show: which scenes the
    full-screen art may show. With it, `Spin`, `Landing`, `Opening` and `Ambient` carry the newest one in `data`.
    It is asked again for a new song and for a new 3-minute part of one; while the art is on, only a part
    that was reached by playing counts, not one that was sought to.

    The hold bar belongs to the controller: it calls `renderer.hold`, and `renderer.release` when the bar ends
    with nothing newer to show, so the app must not."""

    PRESS = {}  # state -> {control: method name}; filled below the class
    HOLD = {}
    TURN = {}

    def __init__(self, renderer, clock, lookup, settings=None, today=datetime.date.today, tapes_of=None, rng=None,
                 pre_for=None, artists_of=None, pre_ahead=None, tape_rows=None, warm_for=None, facts_known=None,
                 paper=False, art_for=None):
        self.renderer, self.clock, self.lookup, self.today = renderer, clock, lookup, today
        self.art_for = art_for
        # The newest choice, and the show and track it was made for. `_art_open`: the art is on, or under a cover.
        self._art_last, self._art_show, self._art_track, self._art_open = None, None, 0, False
        self._art_count = 0  # the step of the newest choice; it only rises
        # While the art is on: the last reading of the position (None when unknown) and the part it was in
        self._art_mark, self._art_part = None, 0
        self._art_after = float("-inf")  # a reading taken no later than this may still be the previous song's
        self._paper = paper  # before the first post below: the look is told once, and every request follows it
        self.pre_for, self.pre_ahead, self.warm_for = pre_for, pre_ahead, warm_for
        # iso -> True once the facts of that date are read; None opens the Dial at once, as a rig with no facts does
        self.facts_known = facts_known
        self._dial_wait = None  # (iso, deadline) while Loading or Collecting waits for the saved date's facts
        self._facts_warned = False
        # The ambient fields come first: `_enter` cancels the pending scene, so it reads them.
        self._amb_step, self._amb_scene, self._amb_warm = 0, "", None  # on screen: its number, name ("" is home), holder
        self._amb_want = None  # the scene being made for the next melt, or None
        self._amb_count, self._amb_melt = 0, 0.0  # steps asked for since Opening; when the last melt was posted
        self._amb_track, self._amb_last = 0, 0.0
        self.artists_of = artists_of  # iso -> the artist of each tape row, so a tape of another band shows its band
        self.tape_rows = tape_rows  # iso -> (kind, stars, reviews) per tape row, or None until the date is read
        self._power_at = None  # when ShutDown has run its course and the power-off may go; Restart: the earliest reboot
        self._restart = None  # (Restart screen posted at the confirm, when to reboot without it) until the reboot goes
        self._restart_shown = False  # the renderer reported that screen on the panel
        self.hint = bool(settings is not None and not settings.seen_dial_hint)
        self.visuals = getattr(settings, "visuals", True)
        self.tour = bool(getattr(settings, "tour", False))
        self.volume = 100  # the jack's level; `on_loaded` brings the saved one
        self._this_day = ()  # the THIS DAY list as it was when the level opened
        self._count_key, self._count = None, 0  # `_today_count`'s memo: (snapshot, month, day) and its count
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
        self._combined = None  # {year: shows} over every band while the snapshot holds more than one
        self._enter("boot")
        self._boot_at = self.clock()
        self._slow = False
        self._reset_dial_bits()
        self._reset_play()
        self.loading = None
        self._next_save = None
        self._ambient_off = False
        self._caption_until = 0.0
        self._warmed = None  # the idle spell whose Opening frames were asked for
        self._spin_at = None
        self._notice, self._queued, self._retry_at = None, [], None
        self._tapes, self._bandpick, self._sleeping_from = None, None, None
        # What the app tells the menus: the installed and the chosen collections, the output, the rooms found.
        self.menus, self._confirm = menus.Menus(), None
        self.installed, self.chosen, self.speaker, self.rooms = (), (), "This box", ()
        self._search, self._searching, self._switch = 0, False, None  # the newest search, whether it runs, the output asked for
        self._info, self._update_final = {}, False  # the Info values read so far; whether Update has its last text
        self._setup = None  # the Wi-Fi setup in progress, or None
        self.favorites = None  # the saved shows as the app last posted them; None: a box without favorites
        self._listed = ()  # the Favorites list as drawn: a turn and a press act on what is on the screen
        self._list_drawn = self._list_due = None  # when new rows last redrew the list, and when held ones may
        # the screen or level a question returns to; the (band, iso) REMOVE is about
        self._confirm_back, self._removing = "menu", None
        self._save_from = {}  # (band, iso) -> the screen a save was asked on, until the app answers
        self._dot = None  # the row of the drawn Favorites list that is the loaded show
        self._listed_facts = ()  # the saved shows that list was made from: a redraw between two lists says those
        self._dial_fav = False  # whether the Dial last posted has the heart
        self._post(Boot(data=self._data(lambda: Said("starting"))))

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

    def _data(self, make):
        """What `make()` says of a request, for the paper look; None keeps today's requests equal in every field."""
        return make() if self._paper else None

    def _post_still_looking(self):
        self._post(Boot(status="Still looking for Wi-Fi", sub="Check that the router is on",
                        data=self._data(lambda: Said("looking"))))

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

    def on_shown(self, request):
        """The renderer put the first frame of `request` on the panel. Only the Restart screen is waited on."""
        if self._restart is not None and request is self._restart[0]:
            self._restart_shown = True

    def on_sonos_missing(self, room):
        """The saved Sonos room was not found: S17, shown on the first screen that can take it."""
        self._queued.append(("sonos", room))

    def on_rolled_back(self):
        self._queued.append(("rollback", ""))

    def on_no_wifi(self, reached=False):
        """A load found no network: S19 over the load, which is tried again every 10 s. `reached`: it failed with the
        player already touched."""
        if reached or (self._lost and self._pending.get("play", 0) <= 1):
            self._lose_to_failure()
        if self.loading and self.loading.quiet:
            self._give_up_tour(failed=True)
        elif self.state == "travel" and self.loading:
            self._show_notice("nowifi", self.clock(), left="dial")
            self._retry_at = self.clock() + RETRY_EVERY

    # ------------------------------------------------------------------ results of the workers

    def on_ip(self, ip):
        """The box has an address. At boot it goes to Loading, except while Wi-Fi setup shows its notice or
        "Joined ...": that is waited out first (see `_step_setup`, `_setup_notice_end`)."""
        if not ip:
            return
        s = self._setup
        if self.state == "boot":
            self._start_loading()
        elif s is not None and s.origin == "boot":
            if self.state == "notice" and self._notice.kind == "setup":
                s.ip_ready = True
            elif self.state == "setup":
                if s.view == "joined" and self.clock() < s.until:
                    s.ip_ready = True
                else:
                    self._start_loading()

    def _start_loading(self):
        self._setup = None
        self._dial_wait = None  # a load that starts again has nothing to hold the Dial for yet
        self._enter("loading")
        self._post(Boot(status="Loading shows", sub="Almost there", data=self._data(lambda: Said("loading"))))

    def on_collecting(self, collections, done, count=None, order=()):
        if self.state in ("boot", "loading", "collecting"):
            if self.state != "collecting":
                self._enter("collecting")
            self._post(Collecting(tuple(collections), done, count, tuple(order)))

    def on_loaded(self, model, saved_date=None, volume=None):
        """The archive is ready. The Dial opens on the saved show's date, and nothing plays. `volume` is the saved
        jack level, shown on VOLUME."""
        self.model = model
        if volume is not None:
            self.volume = _clamp_volume(round(volume))
        self._year_counts = model.snap.year_counts()
        self._combined = self._combined_of(model.snap)  # before the hold below: every Dial it opens carries it
        self._dial_wait = None
        if saved_date is not None:
            model.set_date(saved_date)
            iso = model.fmtdate()
            # Only Loading or Collecting waits: a screen that holds the box (Wi-Fi setup, a notice) is left as before
            if (self.state in ("loading", "collecting") and self.facts_known is not None and model.tape_available()
                    and not self._facts_read(iso)):
                # Nothing else asks for the facts while no Dial is drawn, so the hold asks, or it would always run out
                self.lookup(iso, model.shownum)
                self._dial_wait = (iso, self.clock() + DIAL_WAIT)
                return
        self._open_dial()

    @staticmethod
    def _combined_of(snap):
        """The shows per year of all bands when there is more than one band, else None. Made once per snapshot: a
        post only passes it on."""
        return snap.show_counts() if snap.bands() > 1 else None

    def _facts_read(self, iso):
        """Whether the facts of `iso` are read. A reader that fails must not keep the box on Loading."""
        try:
            return bool(self.facts_known(iso))
        except Exception:
            if not self._facts_warned:
                self._facts_warned = True
                logger.warning("facts_known failed; the Dial opens without waiting for facts", exc_info=True)
            return True

    def _open_dial(self):
        self._dial_wait = None
        self._enter("dial")
        self._post_dial(settled=True)

    def _step_hold(self, now):
        """The wait for the saved date's facts is over: the Dial opens with what is known, a venue later redraws it."""
        if self._dial_wait is not None and now >= self._dial_wait[1]:
            self._open_dial()

    def on_snapshot(self, snap):
        """The archive changed under an update: the Dial's dates, year range and counts follow it."""
        if self.model is None:
            return
        self.model.replace_snapshot(snap)
        self._year_counts = snap.year_counts()
        self._combined = self._combined_of(snap)
        if self.state == "dial":
            self._post_dial(hot=self._hot, direction=self._direction, settled=self._settled)
        elif self.state == "bandpick":
            b = self._bandpick
            if len(snap.artists.get(b.iso, ())) >= 2:
                self._bandpick = self._bandpick_of(snap, b.iso, b.sel)
                self._post_bandpick()
            else:  # the date lost a band: there is nothing left to choose between
                self._return("dial", self.clock())

    def _is_current_load(self, tape):
        """A report of a play counts only for the load that is waited for: an older one's report is not ours."""
        want = self.loading
        if want is None or tape.date.isoformat() != want.iso:
            return False
        if want.band:
            return tape.collection == want.band
        if tape.foreign:  # two shows of one date can share a number: only a load that names its band takes this one
            return False
        return tape.index == want.tape if want.tape is not None else tape.shownum == want.shownum

    def on_playing(self, tape, track=0):
        """The show started playing. Dropped when it was cancelled or replaced in the meantime."""
        if not self._is_current_load(tape):
            return
        now = self.clock()
        quiet = self.loading.quiet
        self.loading, self._lost = None, False
        self.tape, self.play_state = tape, "play"
        self.track, self._pos, self._dur, self._read_at = track, 0.0, None, now
        self._player_track, self._end_told = track, False  # a track of the old show must not count for this one
        self._reset_stall(now)
        self._next_save = now + SAVE_EVERY
        if quiet and not self._dial_home():
            self._dial_to_show()  # the Dial the owner left stays where it is
        if self._arriving():
            self._retry_at, self._notice = None, None
            self._dial_to_show()  # a tape picked from the list may be another artist's
            self._enter("playing")
            view = self._view(now)
            self._last_art = self._art(now)
            # the track is known now: its text frames build
            self._post(Landing(view, self._pre("landing", view), data=self._last_art))
            if self.visuals and not self._ambient_off:
                self._ahead("opening", view)  # the record and the scene are built while the show plays
            self._last_view = view
            self._last_post = now
        elif self.state == "dial":
            self._post_dial(settled=self._settled, hot=self._hot)
        elif self.state == "favorites":
            self._refresh_list(now)  # the show the box is on is another one now
        elif quiet and self.state in ("playing", "paused", "ambient"):  # the menu closed before the load arrived
            self._close_ambient(now)
            self._enter("playing")
            self._post_play(now, bump=True)

    def on_position(self, pos, dur, read_at, track=None):
        """A reading of the player; `pos` None when it could not be read."""
        now = self.clock()
        self._known = pos is not None
        idle = track is not None and track < 0  # mpv has nothing loaded: the track says nothing of the show
        if idle:
            self.on_player_idle()
        if pos is None:
            self._reset_stall(now)
            return
        if self._last_pos is None or pos != self._last_pos:
            self._last_move = now
            if self.offline:
                self.offline = False
        self._last_pos = pos
        self._pos, self._dur, self._read_at = pos, dur, read_at
        if idle:
            return
        self._player_track = track
        if (track is not None and track != self.track and self._burst is None and self._verify_at is None
                and not self.busy):
            self.track, self._pos = track, pos

    def on_track(self, index):
        """The player moved to track `index` on its own."""
        self._player_track, self._end_told = index, False

    def on_player_idle(self):
        """The jack's mpv went idle (track -1), which it also does for a load, a jump or a stop. The show ended only
        when none of those explains it and the last track it reported was the show's last. A pending seek, pause
        or resume does not count: a held FFwd is still in flight when the end comes. Told once: a second -1, or a
        position read before a Play press, must not end the show again."""
        if self._end_told or not self.tape or self.play_state not in ("play", "pause"):
            return
        if self.loading is not None or self._burst is not None:
            return
        if any(self._pending.get(name) for name in ("play", "jump_to", "switch", "stop")):
            return
        if self.state == "switching" or self._player_stopping():
            return
        if not self.tape.titles or self._player_track != len(self.tape.titles) - 1:
            return
        self._end_told, self.offline = True, False
        self.on_ended()

    def on_ended(self):
        now = self.clock()
        nxt = self._tour_pick()
        if nxt is not None:
            iso, shownum = nxt
            logger.info("tour: next show %s %s", iso, self.tape.collection)
            if self.state in TOUR_QUIET:
                self._tour_quiet(iso, shownum, now)
                if self.state == "favorites":
                    self._refresh_list(now)  # no show to save while the next one loads
            else:
                self._tour_next(iso, shownum, now)
        elif self.tape and self.state in ("playing", "paused", "ambient"):
            self._close_ambient(self.clock())
            self.play_state = "ended"
            self._enter("paused")
            self._post_play(self.clock(), bump=True)
        elif self.tape and (self.state in menus.LEVELS or (self.state == "notice" and self._notice.kind == "fav")):
            self.play_state = "ended"  # the origin is drawn from this when the menu or the notice closes
        elif not self.tour and self._playing() and not self._player_stopping():
            # The screen stays. Every way back to the show is drawn from this fact (GZ-D-078).
            self.play_state = "ended"
            if self.state == "dial":
                self._post_dial(hot=self._hot, direction=self._direction, settled=self._settled)
            elif self.state == "tapes":
                self._tapes = self._tapes._replace(playing=None)
                self._post_tapes()

    def _tour_pick(self):
        """`(iso, shownum)` of the show TOUR MODE plays now that the show ended, or None. Only a show that ended by
        itself counts (not Stop or a pause), with no load running and the box not stopping."""
        if not (self.tour and self.tape and self.play_state == "play" and self.loading is None
                and not self._player_stopping()):
            return None
        if self.state not in TOUR_QUIET + ("playing", "paused", "ambient"):
            return None
        if self.state == "notice" and self._notice.kind == "setup":
            return None
        if self.tape.foreign:  # its band's dates are not on the Dial: there is no next one to go to
            return None
        return self.model.snap.next_show(self.tape.collection, self.tape.date.isoformat())

    def _tour_next(self, iso, shownum, now):
        """From Playing, Paused or Ambient: Travel to the next show, as a Select on the Dial would."""
        self._close_ambient(now)
        self.play_state = "ended"
        self.model.set_date(datetime.date.fromisoformat(iso), shownum)
        self._start_travel(iso, shownum, now)

    def _tour_quiet(self, iso, shownum, now):
        """From any other screen: the load runs and no screen changes. `on_playing` or `_give_up_tour` ends it."""
        self.play_state = "ended"
        self.loading = Loading(iso, shownum, now, None, True)
        self._emit_play()

    def _dial_home(self):
        """True when the Dial is shown or is the screen this one returns to: a quiet load must not move its date."""
        s = self.state
        if s == "sleep":
            s = self._sleeping_from
        elif s == "notice":
            s = self._notice.left
        elif s == "tapes":
            s = self._tapes.left
        if s == "bandpick":
            s = "dial"  # the band list always closes to the Dial, also when a notice or sleep is stacked over it
        if s in menus.LEVELS:
            s = self.menus.origin
        return s == "dial"

    def _give_up_tour(self, stop=True, failed=False):
        """Drop a quiet load without a word: the box stays Ended. `cancel_play` skips plays still queued; one already
        on ui-player (`_pending`) still runs, so `stop` follows it on the same FIFO. A caller that stops anyway
        passes `stop=False`, and `failed` is that of `_drop_load`. A no-op when no quiet load runs."""
        if self.loading is None or not self.loading.quiet:
            return
        if self._drop_load(failed) and stop:
            self._emit("stop")
        self._labels = self._labels_for(self.state)  # with no load running the show can be saved again
        if self.state == "dial":
            self._post_dial(hot=self._hot, settled=self._settled)

    def on_external_pause(self, paused):
        """The room was paused or resumed from outside (the Sonos app)."""
        want = "pause" if paused else "play"
        if self.tape and self.play_state in ("play", "pause") and self.play_state != want:
            self.play_state = want
            if self.state in ("playing", "paused", "ambient"):
                self._close_ambient(self.clock())
                self._enter("playing" if want == "play" else "paused")
                self._post_play(self.clock(), bump=True)

    def on_player_error(self, reached=False):
        """A load failed. `reached`: with the player already touched."""
        if reached or (self._lost and self._pending.get("play", 0) <= 1):
            self._lose_to_failure()
        if self.loading and self.loading.quiet:
            self._give_up_tour(failed=True)
        elif self.state == "travel":
            self._cant_play(self.clock())

    def call_done(self, name):
        """A counted command returned. A stall is counted again from here."""
        now = self.clock()
        if self._pending.get(name):
            self._pending[name] -= 1
        self._reset_stall(now)
        if name == "jump_to":
            self._verify_at = now + JUMP_WINDOW  # the newest return moves the window on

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
            self._post_still_looking()
        self._step_hold(now)
        self._step_dial(now)
        self._step_play(now)
        self._step_screens(now)
        if self.state == "favorites" and self._list_due is not None and now >= self._list_due:
            self._refresh_list(now)
        if self.loading and self.loading.quiet and now - self.loading.started >= NO_AUDIO:
            self._give_up_tour()
        elif self.loading and self.state in ("travel", "dial") and now - self.loading.started >= NO_AUDIO:
            if self.state == "travel":
                self._cant_play(now)
            else:
                self._cancel_load()
        elif self.loading and self.state in PLAYING_SCREENS and now - self.loading.started >= NO_AUDIO:
            # A load chosen and then left for the show on the screen has no other limit here
            self._close_ambient(now)
            self._cancel_load()
            self._enter("playing" if self.play_state == "play" else "paused")
            self._post_play(now, bump=True)
        if self._next_save is not None and now >= self._next_save and not self._player_stopping():
            self._next_save = now + SAVE_EVERY
            self._emit("save", counted=False)

    def _player_stopping(self):
        """Restart, Shut down, Wi-Fi setup and a change of band stop the player: a save queued after that stop would
        write track 0 paused over the good save. A change of speaker goes on saving: its player plays on."""
        return self.state in ("power", "setup") or (self.state == "switching" and self._switch is None)

    # ------------------------------------------------------------------ screens

    def _enter(self, state):
        if state not in ("loading", "collecting"):
            self._dial_wait = None  # a notice, Wi-Fi setup or sleep that took the screen is not given the Dial back
        self._drop_want()  # every way out of ambient passes here
        if state == "ambient":
            self._art_open = True
        elif state in ("playing", "paused", "dial", "travel"):  # every other screen is a cover: the art stays open
            self._art_open = False
        self._n += 1
        self.state = state
        self.screen = f"{state}:{self._n}"
        self._labels = self._labels_for(state)
        self._entered = self.clock()

    def _labels_for(self, state):
        """The hold policy: labels only on the Dial and the two Playing screens. A control with a label acts on
        release, so YEAR has one only where its hold does something."""
        if state not in ("dial", "playing", "paused"):
            return {}
        labels = {"play_pause": "HOLD: RANDOM SHOW", "day": "HOLD: SCREEN OFF"}
        if getattr(self, "tape", None):
            labels["ffwd"], labels["rewind"] = "HOLD: SKIP AHEAD", "HOLD: SKIP BACK"
        if len(self._tapes_here(state)) >= 2:
            labels["select"] = "HOLD: PICK A TAPE"
        show = self._show_of(state)
        if show is not None:
            labels["year"] = "HOLD: REMOVE SHOW" if self._is_favorite(*show) else "HOLD: SAVE SHOW"
        return labels

    def _tapes_here(self, state):
        """The tape identifiers of the date this screen is about: the playing show's, or the Dial's."""
        if state in PLAYING_SCREENS and self.tape and self.tape.foreign:
            return ()  # the date's tapes are those of the chosen bands, not of the show that plays
        return self._tapes_at(self._focus_iso(state))

    def _tapes_at(self, iso):
        if iso is None:
            return ()
        if self.tapes_of is not None:
            return tuple(self.tapes_of(iso))
        return tuple(f"tape{i + 1}" for i in range(self.model.snap.tapes.get(iso, 0)))

    def _focus_iso(self, state):
        if state in ("playing", "paused", "ambient") and self.tape:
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
        self._player_track, self._end_told = None, False
        self._burst, self._verify_at = None, None
        self._chip, self._chip_until, self._seek_total = None, None, 0.0
        self.offline, self._known, self._last_pos, self._last_move = False, False, None, 0.0
        self._last_view, self._last_post, self._last_seek = None, 0.0, None
        self._last_art = None
        # True when the player may no longer have the show on the screen: it is loaded again, never resumed
        self._lost = False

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
        if not has and m.snap.bands() == 1:  # an empty date of a one-band Dial keeps that band's bars, name and dots
            collection = next(iter(m.snap.artists.values()))[0]
        show = ShowView(collection, (m.m, m.d, m.y + m.first_year), venue if settled and has else "",
                        tapes=m.snap.tapes.get(iso, 1), bands=len(m.snap.artists.get(iso, ())))
        now_playing = self._view(self.clock()) if self._playing() else None
        fav = bool(settled and has) and self._is_favorite(m.snap.artists[iso][m.shownum], iso)
        show = replace(show, fav=fav)
        self._hot, self._direction, self._settled, self._dial_fav = hot, direction, settled, fav
        self._post(
            Dial(show, m.snap.show_days(m.y + m.first_year, m.m), self._year_counts, hot=hot, direction=direction,
                 settled=settled, now_playing=now_playing, top_left=self._top_left, hint=self.hint,
                 flash_off=self._flash_off, combined=self._combined),
            knob=knob,
        )
        if settled and has and self.state == "dial":  # a date that rests may be picked next: its Landing starts building
            self._ahead("landing", show)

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
        # Not while a chosen show loads: the return would bring up the earlier one and leave the load unseen, with
        # nothing to give it up. The next show of tour mode is nobody's wait.
        chosen = self.loading is not None and not self.loading.quiet
        if self._playing() and not chosen and now - self._touched >= IDLE_RESET:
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
        if len(m.snap.artists[m.fmtdate()]) >= 2:
            self._open_bandpick()
            return
        if (self.tape and not self.tape.foreign and (m.date, m.shownum) == (self.tape.date, self.tape.shownum)
                and self._chosen_again(now)):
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
        """Stop ends the show and any load (GZ-D-075). With no show the player is stopped only for a play that may
        reach it."""
        self._give_up_tour(stop=False)  # the stop below follows the in-flight play on ui-player
        loading = self.loading is not None
        pending = loading and self._drop_load()
        if self.tape or pending:
            self._emit("stop")
        if self.tape:
            self.play_state = "stop"
        if self.tape or loading:
            self._labels = self._labels_for("dial")
            self._post_dial(hot=self._hot, settled=self._settled)

    def _back_to_playing(self, now):
        """Show the playing show again, with the Dial set to it."""
        self._dial_to_show()
        self._enter("playing" if self.play_state == "play" else "paused")
        self._post_play(now, bump=True)

    def _chosen_again(self, now):
        """The show on the screen was chosen (GZ-D-074). False: it is loaded as any other choice. This acts, so a
        caller asks it only after it knows that the choice is that show."""
        chosen = self.loading is not None and not self.loading.quiet
        if self._lost or (chosen and self._pending.get("play")):
            self._load_again(now)  # the player has, or may be taking, another show
            return True
        if not self._playing():
            return False
        if chosen:
            self._cancel_load()  # it failed before it reached the player, so this show plays on
        self._back_to_playing(now)
        return True

    def _load_again(self, now):
        """Load the show on the screen once more, from its first song: the same tape, by its row when the date has
        more than one, else by its band when that names what the date's list does not. The Dial is not moved to a
        show of a band that is not chosen."""
        t = self.tape
        self._dial_to_show()
        iso = t.date.isoformat()
        rows = self.model.snap.tapes.get(iso, 1)
        there = not t.foreign and 0 <= t.index < rows
        self._start_travel(iso, t.shownum, now, tape=t.index if there and rows > 1 else None,
                           band="" if there else t.collection)

    def _dial_to_show(self):
        """Set the Dial to the loaded show. A show of a band that is not chosen has no place there: the Dial stays."""
        if not self.tape.foreign:
            self.model.set_date(self.tape.date, self.tape.shownum)

    def _foreign(self, iso, band):
        """True when `band` is named and is not among the chosen bands that played `iso`."""
        return bool(band) and band not in self.model.snap.artists.get(iso, ())

    # ---- Travel

    def _start_travel(self, iso, shownum, now, years=None, tape=None, band=""):
        """Start loading a show; `years` (RANDOM SHOW) runs through them first and then settles as Travel.
        `tape` is the row of the tape list, which then names the tape; `shownum` names the artist otherwise, and
        `band` does for a pick from the Favorites list."""
        m = self.model
        date = datetime.date.fromisoformat(iso)
        foreign = self._foreign(iso, band)
        if foreign:  # the archive's lookup knows only the chosen bands: the favorite has its own venue
            collection, tapes = band, 1
            venue = next((f.venue for f in self.favorites or () if (f.band, f.iso) == (band, iso)), "")
        else:
            collection, venue = self.lookup(iso, shownum)
            collection, tapes = self._row_collection(iso, tape, collection), m.snap.tapes.get(iso, 1)
        show = ShowView(collection, (date.month, date.day, date.year), venue, tapes=tapes)
        # Two loads of one date and number are two shows when one is a band that is not chosen
        load = (iso, shownum, tape, band if foreign else "")
        from_year = self.tape.date.year if self.tape else m.first_year
        # a random trip that names its band was drawn from the favorites
        trip = Travel(show, from_year) if years is None else RandomTrip(show, years, favorite=bool(band))
        old = self.loading
        same = old is not None and load == (old.iso, old.shownum, old.tape,
                                            old.band if self._foreign(old.iso, old.band) else "")
        if same and old.quiet:
            # The owner chose the show a tour is already loading: that play is the one Travel waits for. A second
            # `play` would start the show twice.
            self.loading = old._replace(quiet=False, started=now, band=band)
            self._enter("travel")
            self._post(trip)
            return
        self.loading = Loading(iso, shownum, now, tape, False, band)
        if old is not None:
            if not same:
                self._emit("cancel_play", counted=False)  # the old show must not start behind the new one
            if self._pending.get("play"):
                self._lose()  # the replaced play, or the first try of this one, may be in the player
        self._enter("travel")
        self._emit_play()
        self._post(trip)

    def _row_collection(self, iso, row, default):
        """The band of tape row `row` of a date; `default` when no row is named or the app does not know it yet."""
        if row is None or self.artists_of is None:
            return default
        bands = self.artists_of(iso)
        return bands[row] if 0 <= row < len(bands) and bands[row] else default

    def _emit_play(self):
        want = self.loading
        if want.band:
            self._emit("play", want.iso, want.shownum, want.tape, want.band)
        else:
            self._emit("play", want.iso, want.shownum, *(() if want.tape is None else (want.tape,)))

    def _travel_stop(self, e, now):
        self._cancel_load()
        self._enter("dial")
        self._post_dial(settled=True)

    def _lose(self):
        """The player may no longer have the show on the screen. A skip and its check were meant for that show."""
        self._lost = True
        self._burst, self._verify_at = None, None

    def _lose_to_failure(self):
        """A load failed with the player already touched, or after an earlier one may have taken the show out of it, so
        the show on the screen is not known to play any more. A room may go on with what it had, and a replaced load may
        have reached the player late, so a stop goes out, but not behind a later play, which it would silence."""
        self._lose()
        if self.play_state not in ("play", "pause"):
            return
        if self._pending.get("play", 0) <= 1:  # the failed one is counted until its "done" is read
            self._emit("stop")
        self.play_state = "stop"
        if self.state == "dial":
            self._post_dial(hot=self._hot, direction=self._direction, settled=self._settled)

    def _drop_load(self, failed=False):
        """Take the load away. True when its play may still be on its way. `failed`: the play has reported an error,
        which has already said whether the player was touched."""
        pending = bool(self._pending.get("play"))
        self.loading = None
        self._emit("cancel_play", counted=False)
        if pending and not failed:
            self._lose()
        return pending

    def _cancel_load(self):
        """Give up the load. The player is stopped only if the play may have reached it: one that failed before it
        did has nothing to stop, and a stop would end audio that is not this load's."""
        self._drop_load()
        if self._lost or not self.tape:  # else an earlier show still plays: its state and now-playing info stand
            self.play_state = "stop"
        if self._lost:
            self._emit("stop")
        if self.state == "dial":
            self._labels = self._labels_for("dial")
            self._post_dial(hot=self._hot, settled=self._settled)

    def _to_dial_turn(self, e, now):
        """A date knob on any other screen opens the Dial (a load in progress goes on) and turns it."""
        if self.state in ("playing", "paused", "ambient") and self.tape:
            self._dial_to_show()
        self._reset_dial_bits()
        self._enter("dial")
        self._dial_turn(e, now)

    def _cant_play(self, now):
        iso = self.loading.iso if self.loading else self.model.fmtdate()
        d = datetime.date.fromisoformat(iso)
        text = f"{screens.MON[d.month - 1]} {d.day}, {d.year}"
        self._enter("cantplay")
        data = self._data(lambda: Said("didnt-load", (f"{theme.MON[d.month - 1].title()} {d.day} {d.year}",)))
        hint = "SELECT tries again \u00b7 STOP goes back"
        self._post(Static("CantPlay", lambda: screens.notice("COULDN'T PLAY", text, hint), data=data))

    def _leave_cant_play(self):
        """Stop and Month: the Dial is left on the date that failed. `_cancel_load` clears `loading`, and with it the
        date the failed load named, so the model is set first. A show that was playing before keeps playing only if the
        failed load never reached the player and replaced none on its way; else it is stopped."""
        if self.loading and not self._foreign(self.loading.iso, self.loading.band):
            self.model.set_date(datetime.date.fromisoformat(self.loading.iso), self.loading.shownum)
        self._cancel_load()
        self._enter("dial")

    def _cant_play_stop(self, e, now):
        self._leave_cant_play()
        self._post_dial(settled=True)

    def _cant_play_month(self, e, now):
        self._leave_cant_play()
        self._menu_open(e, now)

    def _retry(self, e, now):
        if self.loading:
            self._start_travel(self.loading.iso, self.loading.shownum, now, tape=self.loading.tape,
                               band=self.loading.band)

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
                        self.offline, t.tapes, mtx=t.mtx, kind=t.kind, saved=t.saved,
                        fav=self._is_favorite(t.collection, t.date.isoformat()))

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
        last, art = self._last_view, self._art(now)
        if not bump and last is not None and seek == self._last_seek:
            if view == last and art == self._last_art:
                return
            # Only the bar or the choice of the art moved: once a second is enough for either.
            if now - self._last_post < 1.0 and replace(view, frac=0) == replace(last, frac=0):
                return
        self._last_view, self._last_post, self._last_seek, self._last_art = view, now, seek, art
        if self.state == "ambient":
            self._post(Ambient(view, self._amb_step, now < self._caption_until, self._amb_scene, self._amb_warm,
                               data=art))
        else:
            self._post(Spin(view, state=self.play_state, seek=seek, data=art))

    def _step_play(self, now):
        if not self.tape:
            return
        if self._burst is not None:
            self._flush_skip(now)
        # A jump still running (or a burst still open) holds the check: its own return sets a later one.
        if (self._verify_at is not None and now >= self._verify_at and self._burst is None
                and not self._pending.get("jump_to")):
            self._verify_at = None
            if self._player_track is not None and self._player_track != self.track:
                self.track = self._player_track
                self._pos, self._read_at = 0.0, now
        judged = self.play_state == "play" and self._known and not self.busy
        if judged and not self.offline and now - self._last_move > STALL:
            self.offline = True
        if self._chip is not None and now >= self._chip_until:
            self._chip, self._seek_total = None, 0.0
        self._art(now)  # on every screen, so a song or a part that passes under a cover is followed
        if self.state == "ambient":
            self._step_ambient(now)
        if self.state in ("playing", "paused", "ambient"):
            self._post_play(now)

    def _coming(self):
        """True while a load may be on its way to the player. A cancelled one is not, even while its play still runs."""
        return self.loading is not None and bool(self._pending.get("play"))

    def _toggle(self, e, now, show=True):
        """Play or pause. `show` False is a menu's: the command goes out and the facts change, the screen stays.
        Nothing is sent while a load is on its way (GZ-D-075). When the player may not have the show on the screen
        any more, that show is loaded again, from a menu too."""
        if not self.tape or self._coming():
            return
        if self._lost:
            self._load_again(now)
            return
        if self.play_state == "play":
            self._emit("pause")
            self.play_state = "pause"
        else:
            self._emit("resume")
            self.play_state = "play"
            self._reset_stall(now)
        if not show:
            return
        if self.state == "dial":
            self._labels = self._labels_for("dial")
            self._post_dial(hot=self._hot, settled=self._settled)
            return
        self._enter("playing" if self.play_state == "play" else "paused")
        self._post_play(now, bump=True)

    def _stop(self, e, now):
        if not self.tape:
            return
        self._give_up_tour(stop=False)  # the stop below follows the in-flight play on ui-player
        if self.loading is not None:
            self._drop_load()
        self._emit("stop")
        self.play_state = "stop"
        self._burst = None
        self._enter("paused")
        self._post_play(now, bump=True)

    def _tap_skip(self, e, now, show=True):
        if not self.tape or self._lost:  # the player may have another show: a skip would move that one
            return
        b = self._burst
        if b is None:
            b = self._burst = _Burst(start=self.track)
        b.net += 1 if e.control == "ffwd" else -1
        b.last = now
        if self._sends(b):
            self.track = self._target(b)
            self._pos, self._read_at, self.offline = 0.0, now, False
            if show:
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
        if not self.tape or self._lost or self._pending.get("seek"):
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
        if state == "ambient" and self.tape and self.visuals and not self._ambient_off and self.play_state == "play":
            self._enter("ambient")  # the scene comes back as a cut: the menu opened over it with no Closing
            self._amb_track, self._amb_last, self._amb_melt = self.track, now, now  # the cut is a melt for the gap rule
            self._post_ambient(now, False, knob=True)
        elif state in ("playing", "paused", "ambient") and self.tape:
            self._enter("playing" if self.play_state == "play" else "paused")
            self._post_play(now, bump=True)
        else:
            self._enter("dial")
            self._post_dial(settled=True)

    def _hold_select(self, e, now):
        self._open_tapes(self.state, self.state)

    def _open_tapes(self, state, left):
        """The tape list of the date `state` is about, closing to `left`."""
        iso, ids = self._focus_iso(state), self._tapes_here(state)
        if len(ids) < 2:
            return
        t = self.tape
        # A tape that left the date's list, or one of a band that is not chosen, is none of these rows
        playing = (t.index if t and not t.foreign and t.date.isoformat() == iso and 0 <= t.index < len(ids)
                   else None)
        sel = 0 if playing is None else playing
        if self.play_state == "ended" and not self.tour:
            playing = None  # a show that is over is not marked, and the highlight still starts on it
        rows = self.tape_rows(iso) if self.tape_rows is not None else None
        rows = rows if rows is not None and len(rows) == len(ids) else None
        self._tapes = TapeList(iso, ids, sel, left, playing, rows)
        self._enter("tapes")
        self._post_tapes()

    def _post_tapes(self, knob=False):
        t = self._tapes
        row = min(t.sel, len(t.ids) - 1)
        acc = theme.band(self._row_collection(t.iso, row, self.lookup(t.iso, row)[0]), self.bands)[1]
        data = self._data(lambda: menus.tapes_data(t.ids, t.rows, t.playing, t.sel))
        self._post(Static("Tapes", lambda: screens.tape_list(t.ids, t.sel, acc, t.playing, rows=t.rows), data=data),
                   knob=knob)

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
        elif not (t.sel == t.playing and self._chosen_again(now)):
            self.model.set_date(datetime.date.fromisoformat(t.iso))
            self._start_travel(t.iso, 0, now, tape=t.sel)

    def _tapes_close(self, e, now):
        self._return(self._tapes.left, now)

    def _load_lost(self, e, now):
        """Play/Pause on a screen where it has nothing to pause: it loads the show on the screen again when the player
        may not have it. False: nothing was done."""
        if e is None or e.control != "play_pause" or not (self.tape and self._lost) or self._coming():
            return False
        self._load_again(now)
        return True

    # ---- Bands (S24): the choice among the bands that played a date

    def _bandpick_of(self, snap, iso, sel):
        """The list for `iso` from `snap`; a snapshot that does not know the tape counts counts one tape a band."""
        artists = snap.artists[iso]
        counts = snap.band_tapes.get(iso, {})
        return BandPick(iso, artists, tuple(counts.get(a, 1) for a in artists), min(sel, len(artists)))

    def _open_bandpick(self):
        m = self.model
        self._bandpick = self._bandpick_of(m.snap, m.fmtdate(), m.shownum)
        self._enter("bandpick")
        self._post_bandpick()

    def _post_bandpick(self, knob=False):
        b = self._bandpick
        rows = tuple(screens.RowView(theme.band(a, self.bands)[0], f"{n} TAPES" if n != 1 else "1 TAPE")
                     for a, n in zip(b.artists, b.counts))
        rows += (screens.RowView("BACK", "", "back"),)
        sel, acc = b.sel, theme.band(b.artists[min(b.sel, len(b.artists) - 1)], self.bands)[1]
        data = self._data(lambda: menus.bands_data(b.artists, b.counts, b.iso, sel, self.bands))
        self._post(Static("Bands", lambda: screens.main_menu(rows, sel, acc, "Bands"), data=data), knob=knob)

    def _bandpick_turn(self, e, now):
        b = self._bandpick
        sel = max(0, min(len(b.artists), b.sel + e.direction * max(1, e.steps)))  # the row after the bands is BACK
        if sel != b.sel:
            self._bandpick = b._replace(sel=sel)
            self._post_bandpick(knob=True)

    def _bandpick_choose(self, e, now):
        b = self._bandpick
        date = datetime.date.fromisoformat(b.iso)
        if b.sel >= len(b.artists):
            self._bandpick_close(e, now)
        elif not (self.tape and not self.tape.foreign and (date, b.sel) == (self.tape.date, self.tape.shownum)
                  and self._chosen_again(now)):
            self.model.set_date(date, b.sel)
            self._start_travel(b.iso, b.sel, now)

    def _bandpick_close(self, e, now):
        self._return("dial", now)

    def _hold_play(self, e, now):
        dates = self.model.dates
        if not dates:
            return
        iso = self.rng.choice(dates)
        collection = self.lookup(iso, 0)[0]
        years = self._trip_years(collection)
        self.model.set_date(datetime.date.fromisoformat(iso), 0)
        self._start_travel(iso, 0, now, years)

    def _trip_years(self, collection):
        """The years a random trip runs through, from the years the band played."""
        first, last = theme.year_range(collection, self.bands) or (self.model.first_year, self.today().year)
        if last is None:  # a listed band still playing: its years end where the recordings do
            last = max(first, self.model.last_year)
        return tuple(self.rng.randint(first, last) for _ in range(TRIP_YEARS))

    # ---- Favorites: the hold on YEAR, the save and its notice, and a pick from the list

    def _is_favorite(self, band, iso):
        return any((f.band, f.iso) == (band, iso) for f in self.favorites or ())

    def _loaded_show(self):
        """(band, iso) of the loaded show, playing or not, or None."""
        return (self.tape.collection, self.tape.date.isoformat()) if self.tape else None

    def _show_of(self, screen):
        """(band, iso) of the show `screen` is about: the loaded one on a playing screen, else the Dial's. None
        with no favorites, no show there, while another one loads, or when it cannot be saved."""
        if self.favorites is None:
            return None
        if screen in PLAYING_SCREENS and self.tape:
            if self.loading or not self.tape.savable:
                return None
            return self._loaded_show()
        if self.model is None or not self.model.tape_available():
            return None
        iso = self.model.fmtdate()
        band = self.model.snap.artists[iso][self.model.shownum]
        return None if (iso, band) in self.model.snap.unsavable else (band, iso)

    def _emit_save(self, band, iso, screen):
        """Ask the app to save a show, from `screen`. `loaded` tells it to take the tape that is loaded: always
        for that show on its own screen, on the Dial only while it plays or is paused."""
        loaded = self._loaded_show() == (band, iso) and (screen in PLAYING_SCREENS or self._playing())
        artists = self.model.snap.artists.get(iso, ())
        shownum = self.tape.shownum if loaded else (artists.index(band) if band in artists else 0)
        self._save_from[(band, iso)] = self.state
        self._emit("fav_save", band, iso, shownum, loaded, counted=False)

    def _hold_year(self, e, now):
        """Save the show of this screen, or ask before removing it. Both are read now, not when the label was made."""
        show = self._show_of(self.state)
        if show is None:
            return
        if self._is_favorite(*show):
            self.menus.open(self.state)  # Stop and the time-out of the question come back here
            self._removing = show
            self._confirm_open("remove", back=self.state)
        else:
            self._emit_save(*show, self.state)

    def on_fav_saved(self, band, iso, hint):
        """The app saved the show, or could not (`hint` "failed"). The notice shows only if the screen the save
        was asked on is still up; it sends nothing to the player."""
        if self._save_from.pop((band, iso), None) != self.state:
            return
        if hint == "failed":
            message, line, about = "Couldn't add it", None, "failed"
        else:
            message, line = "Favorite added", SAVED_HINTS.get(hint)
            about = line or ""
        data = self._data(lambda: Said("fav-failed") if hint == "failed" else Said("fav-added", (about,)))
        self.show_notice("Favorites", message, line, SAVED_SECONDS, color=theme.band(band, self.bands)[1], kind="fav",
                         about=about, data=data)

    def _play_favorite(self, band, iso, now, years=None):
        """Travel to a favorite. The Dial goes to its date when its band is chosen."""
        artists = self.model.snap.artists.get(iso, ())
        shownum = artists.index(band) if band in artists else 0
        if band in artists:
            self.model.set_date(datetime.date.fromisoformat(iso), shownum)
        self._start_travel(iso, shownum, now, years, band=band)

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

    def _ahead(self, kind, view):
        """Start building what a transition needs of a show before its text is known."""
        if self.pre_ahead is not None:
            self.pre_ahead(kind, view)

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
        # The Opening hands over to the home scene, which counts as a melt: no step comes in its first second.
        self._amb_scene, self._amb_warm, self._amb_count, self._amb_melt = "", None, 0, now
        self._last_view, self._last_post = view, now
        self._last_art = art = self._art(now, opening=True)
        self._post(Opening(view, self._pre("opening", view), data=art))
        self._post(Ambient(view, 0, data=art))

    def _post_ambient(self, now, caption, knob=False):
        view = self._view(now)
        self._last_view, self._last_post, self._last_art = view, now, self._art(now)
        self._caption_until = now + CAPTION_SHOWN if caption else 0.0
        self._post(Ambient(view, self._amb_step, caption, self._amb_scene, self._amb_warm, data=self._last_art),
                   knob=knob)

    # ---- The choice of the full-screen art: which song, part and position it was made for

    def _art(self, now, opening=False):
        """The `anim.Art` for what plays now, chosen again when it is due. None without `art_for`, and while the
        art is off. A call costs nothing and changes nothing when no song, part or reading is new."""
        if self.art_for is None or self.tape is None or not self.visuals or self._ambient_off:
            return None
        show = (self.tape.collection, self.tape.date)
        reading = self._art_reading()
        if opening or self._art_last is None or show != self._art_show:
            self._choose(now, show, reading)
        elif self._art_open:
            if self.track != self._art_track:
                self._choose_new_song(now, show)
            elif reading is None:
                self._art_mark = None  # when it is known again, that counts as a seek
            else:
                pos, read_at = reading
                part = int(pos // AMBIENT_STEP)
                mark = self._art_mark
                played = mark is not None and abs((pos - mark[0]) - (read_at - mark[1])) <= PLAYED_SLACK
                higher = part > self._art_part
                self._art_mark, self._art_part = reading, part
                if played and higher:
                    self._choose(now, show, reading)
        elif self.play_state == "play":  # paused or stopped keeps the last choice
            if self.track != self._art_track:
                self._choose_new_song(now, show)
            elif reading is not None and int(reading[0] // AMBIENT_STEP) != self._art_last.part[1]:
                self._choose(now, show, reading)
        return self._art_last

    def _art_reading(self):
        """`(position, when it was read)`, or None while the position is not known to be this track's: paused,
        stalled, unread, with a command or a skip still under way, or read before the track came."""
        if (self.play_state != "play" or not self._known or self.offline or self.busy or self._burst is not None
                or self._player_track not in (None, self.track) or self._read_at <= self._art_after):
            return None
        return self._pos, self._read_at

    def _choose_new_song(self, now, show):
        """A new song starts at second 0: a position read by now may still be the old song's."""
        self._art_after = now
        self._choose(now, show, None)

    def _choose(self, now, show, reading):
        """Ask for a choice at the position of `reading`, at second 0 when there is none."""
        elapsed = 0.0 if reading is None else max(0.0, reading[0])
        self._art_count += 1
        self._art_last = self.art_for(self._view(now), self.tape.titles, elapsed, self._art_count)
        self._art_show, self._art_track = show, self.track
        self._art_mark, self._art_part = reading, int(elapsed // AMBIENT_STEP)

    def _drop_want(self):
        """Forget the scene being made. Its holder is cancelled: nothing has posted it, so no renderer can hold it."""
        want, self._amb_want = self._amb_want, None
        if want is not None and want.warm is not None:
            want.warm.cancel()

    def _elapsed(self, now):
        """Seconds into the track for a 3-minute step: the position read, carried to now, while it can be trusted.
        `_shown_pos` is not used: with the position unknown it gives the last one, and that must not pick a scene."""
        if self.play_state == "play" and self._known and not self.offline:
            return max(0.0, self._pos + (now - self._read_at))
        return 0.0

    def _pick_scene(self, now, timer):
        """The name of the next ambient scene, or None when a timed step has no other scene to go to.

        A track change starts at 0.0 seconds: the position read in the same tick may still be the old track's."""
        view = self._view(now)
        step = self._amb_count + 1
        names = viz.show_scenes(view.collection, view.date, self.bands)
        owner = (self.bands or {}).get(view.collection)
        cues = owner.get("cues") if isinstance(owner, dict) else None
        titles = len(self.tape.titles)
        title = screens.clean_track(view.track, view.n) if 0 <= self.track < titles else ""
        name = scenes.next_scene(names, step, view.n, view.N, title, self._elapsed(now) if timer else 0.0,
                                 view.collection, cues)
        if not timer:
            return name
        # A melt to the scene on screen would restart it with the same seed. At step 0 that scene is the home one.
        shown = self._amb_scene or names[0]
        return scenes.other_scene(names, shown, step) if name == shown else name

    def _ask_step(self, now, name, caption):
        """Want the scene `name` as the next step. An older one still being made is dropped: only the newest is posted."""
        self._drop_want()
        self._amb_count += 1
        holder = self.warm_for(self._view(now), self._amb_count, name) if self.warm_for is not None else None
        self._amb_want = AmbientWant(self._amb_count, name, caption, holder)

    def _melt(self, now):
        """The wanted scene becomes the shown one, and its melt is posted with the track's name if it is a new track's."""
        want, self._amb_want = self._amb_want, None
        self._amb_step, self._amb_scene, self._amb_warm, self._amb_melt = want.step, want.name, want.warm, now
        self._post_ambient(now, want.caption)

    def _poll_want(self, now):
        """Look at the holder of the wanted scene, never wait for it. A holder that has not finished is left alone:
        the scene on screen runs on and `_enter` or the next step drops it. With no holder (no `warm_for`) the melt
        goes at once and the renderer makes the scene."""
        want = self._amb_want
        if want is None:
            return
        if want.warm is None:
            self._melt(now)
        elif not want.warm.finished.is_set():
            return
        elif not want.warm.ready:
            self._amb_want = None  # the warm failed (the builder logged it): the scene on screen stays until the next step
        elif now - self._amb_melt >= MELT_GAP:
            self._melt(now)

    def _step_ambient(self, now):
        if self.track != self._amb_track:
            self._amb_track, self._amb_last = self.track, now
            self._ask_step(now, self._pick_scene(now, False), True)
            self._pre("closing", self._view(now))  # the way out names the new track
        elif now - self._amb_last >= AMBIENT_STEP:
            self._amb_last = now
            name = self._pick_scene(now, True)
            if name is not None:
                self._ask_step(now, name, False)
        self._poll_want(now)

    def _close_ambient(self, now):
        """Closing runs, and a playing Spin posted at once is what it hands over to; a paused one waits."""
        if self.state == "ambient":
            view = self._view(now)
            self._post(Closing(view, self._pre("closing", view)))
            self._spin_at = now + CLOSE_WAIT

    def _ambient_press(self, e, now):
        """Any control closes the ambient screen and does what it does on Playing; Month opens the menu over it."""
        if e.control == "month":
            self._menu_open(e, now)  # a cut: Closing does not run, so no Spin waits for it
            return
        method = self.PRESS["playing"].get(e.control)
        self._close_ambient(now)
        self._enter("playing")
        if method:
            getattr(self, method)(e, now)

    # ---- Notices (S17, S19, Rolled back, and the menus' own)

    def _arriving(self):
        """A load is on its way to Playing: Travel, the No Wi-Fi notice over it, or "didn't load", which a sound that
        comes late takes back (GZ-D-070)."""
        return self.state in ("travel", "cantplay") or (self.state == "notice" and self._notice.kind == "nowifi")

    def _show_notice(self, kind, now, room="", left=None):
        seconds, title, message, hint = NOTICES[kind]
        data = self._data(lambda: Said(SAID_NOTICES[kind], (room,) if kind == "sonos" else ()))
        self.show_notice(title, message.format(room=room), hint, seconds, left, kind=kind, data=data)

    def show_notice(self, title, message, hint, seconds, left=None, color=None, kind="text", about=None, data=None):
        """A notice with its own text, for `seconds` (None: until a control), then back to `left`: a screen
        name or a menu level. Any control closes it."""
        now = self.clock()
        self._notice = Notice(kind, left or self.state, None if seconds is None else now + seconds)
        self._enter("notice")
        args = (title, message, hint) if color is None else (title, message, hint, color)
        self._post(Static("Notice", lambda: screens.notice(*args), about=about, data=data))

    def _return(self, left, now):
        """Back to what a notice, the tape list or a menu level came from: a menu level, or a screen."""
        if left in menus.LEVELS:
            self._enter(left)
            self._post_level(left)
        elif left == "boot":
            self._enter("boot")  # the 60 s of "Connecting to Wi-Fi" are over: the box says it is still looking
            self._slow, self._boot_at = True, now
            self._post_still_looking()
        elif left == "setup":
            self._enter("setup")
            self._setup_code(now)
        else:
            self._show_state(left, now)

    def _notice_close(self, e, now):
        n, self._notice = self._notice, None
        if n.kind == "nowifi":
            self._retry_at = None
            self._cancel_load()
        if n.kind == "setup":
            self._setup_notice_end(n, now)
            return
        self._return(n.left, now)

    # ---- Wi-Fi setup (S21)

    def on_wifi(self, event, *args):
        """A message of the Wi-Fi setup worker: `setup`, `phone`, `joining`, `joined`, `failed`, `trying`, `refused`
        or `left`. One that does not fit the state the box is in is dropped."""
        method = getattr(self, "_wifi_" + event, None)
        if method is not None:
            method(*args)

    def _wifi_in(self, *views):
        """True while the Wi-Fi setup screen is up and shows one of `views`."""
        return self.state == "setup" and self._setup is not None and self._setup.view in views

    def _wifi_setup(self, ssid, matrix, origin):
        """The hotspot is up: its name and code. At boot this opens the screen; after a failed join or a retry
        it brings the code back; over a notice it is only remembered for when the notice ends."""
        now = self.clock()
        if self.state == "boot" and origin == "boot":
            self._setup = _Setup("boot")
            self._enter("setup")
        elif self.state == "notice" and self._notice.kind == "setup" and self._setup is not None:
            self._setup.ssid, self._setup.matrix = ssid, tuple(matrix)
            return
        elif not self._wifi_in("starting", "qr", "phone", "trying"):
            return
        s = self._setup
        s.ssid, s.matrix = ssid, tuple(matrix)
        self._setup_code(now)

    def _setup_code(self, now):
        """The code, first of its two screens."""
        s = self._setup
        s.view, s.text, s.swap_at = "qr", False, now
        self._post_setup()

    def _post_setup(self):
        s = self._setup
        hint = "Press Stop to go back" if s.origin == "menu" else None
        if s.view == "qr":
            ssid, matrix, text = s.ssid, s.matrix, s.text
            draw = (lambda: screens.setup_text(ssid, hint)) if text else (lambda: screens.setup_qr(matrix, hint))

            def said():
                if text:
                    return Said("setup-by-hand", (ssid,))
                foot = "Press STOP to go back" if s.origin == "menu" else "Scan with your phone"
                return Said("code", (tuple(tuple(row) for row in matrix), foot))

            self._post(Static("Setup", draw, data=self._data(said)))
            return
        status, sub = {
            "starting": ("Starting setup", "One moment"),
            "phone": ("Pick your Wi-Fi", "on the phone"),
            "joining": (f"Joining {s.network}", "About 30 seconds"),
            "joined": (f"Joined {s.network}", ""),
            "trying": ("Trying saved Wi-Fi", "About 30 seconds"),
            "leaving": ("Reconnecting", "About 30 seconds"),
        }[s.view]
        names = (s.network,) if s.view in ("joining", "joined") else ()
        self._post(Boot(SETUP_TITLE, status, sub, data=self._data(lambda: Said(f"setup-{s.view}", names))))

    def _setup_view(self, view, network=None):
        s = self._setup
        s.view = view
        if network is not None:
            s.network = network
        self._post_setup()

    def _wifi_phone(self):
        if self._wifi_in("qr"):
            self._setup_view("phone")

    def _wifi_joining(self, network):
        if self._wifi_in("starting", "qr", "phone"):
            self._setup_view("joining", network)

    def _wifi_joined(self, network):
        if self._wifi_in("starting", "qr", "phone", "joining", "trying"):
            self._setup.until = self.clock() + JOINED_SECONDS
            self._setup_view("joined", network)

    def _wifi_failed(self, network):
        if self._wifi_in("joining"):
            self.show_notice("WI-FI", f"Couldn't join {network}", "Check the password on your phone", REFUSED_SECONDS,
                             "setup", kind="setup", data=self._data(lambda: Said("setup-failed", (network,))))

    def _wifi_trying(self):
        if self._wifi_in("qr", "phone"):
            self._setup_view("trying")

    def _wifi_refused(self, origin, reason):
        """Setup could not start: a notice for `REFUSED_SECONDS`, then the screen it started from."""
        held = self.state == "notice" and self._notice.kind == "setup"
        if not (self.state == "setup" or held or (self.state == "boot" and origin == "boot")):
            return
        if self._setup is None:
            self._setup = _Setup(origin)
        message, hint = (("Couldn't start Wi-Fi setup", "Unplug the network cable first") if reason == "cable"
                         else ("Couldn't start Wi-Fi setup", "Run install_service.sh once"))
        self.show_notice("WI-FI", message, hint, REFUSED_SECONDS, "dial" if origin == "menu" else "boot", kind="setup",
                         data=self._data(lambda: Said("setup-refused", (hint,))))

    def _wifi_left(self):
        """The saved network was tried again after Stop, a retry or a refusal: the Dial, for a setup started from the
        menu. During a notice, or "Joined ...", it waits for the end of that screen."""
        s = self._setup
        if s is None or s.origin != "menu":
            return
        if self.state == "setup" and s.view != "joined":
            self._setup = None
            self._show_state("dial", self.clock())
        elif self.state == "notice" and self._notice.kind == "setup":
            s.left = True

    def _setup_stop(self, e, now):
        """Stop on the code or on "Pick your Wi-Fi": leave setup. Only a setup started from the menu has an input."""
        if self._setup.origin == "menu" and self._wifi_in("qr", "phone"):
            self._emit("wifi", "stop", counted=False)
            self._setup_view("leaving")

    def _setup_begin(self, now):
        """The WI-FI confirm: the music stops as Stop stops it, then the setup worker starts."""
        self.play_state, self.track, self._pos = "stop", 0, 0.0
        self._burst, self._verify_at = None, None
        self._emit("wifi", "menu", counted=False)
        self._setup = _Setup("menu")
        self._enter("setup")
        self._post_setup()

    def _setup_notice_end(self, n, now):
        """A refusal or a failure has been shown for its time. A Loading waited for at boot comes first; a `left`
        that came during the notice, or a refusal, leads to the Dial; a failed join leads back to the code."""
        s, left = self._setup, n.left
        if s is not None and s.origin == "boot" and s.ip_ready:
            self._start_loading()
            return
        if s is not None and s.left:
            left = "dial"
        if left != "setup":
            self._setup = None
        self._return(left, now)

    def _step_setup(self, now):
        s = self._setup
        if s is None:
            return
        if s.view == "qr" and now - s.swap_at >= SETUP_SWAP:
            s.text, s.swap_at = not s.text, now
            self._post_setup()
        elif s.view == "joined" and now >= s.until:
            if s.origin == "menu":
                self._setup = None
                self._show_state("dial", now)
            elif s.ip_ready:
                self._start_loading()

    # ---- The menu (S10) and the levels under it

    def _menu_open(self, e, now):
        """Month on the Dial, a Playing screen or Ambient: S10, on its first row. Nothing is sent to the player."""
        origin = self.state
        self.menus.open(origin)
        self._enter("menu")
        self._post_level("menu", knob=origin == "ambient")

    def _menu_iso(self):
        """The date TAPES is about: the Dial's when the menu opened from the Dial, else the playing show's."""
        return self._focus_iso(self.menus.origin)

    def _menu_facts(self, level="menu"):
        """The rows of S10, or of Settings in the paper look, from the facts as they are now."""
        iso = self._menu_iso()
        foreign = bool(self.menus.origin in PLAYING_SCREENS and self.tape and self.tape.foreign)
        count = len(self._tapes_at(iso)) if iso in self.model.snap.tapes and not foreign else 0
        band = menus.band_label(self.installed, self.chosen, self.bands)
        today = self.today()
        month_day = (today.month, today.day)
        facts = dict(today=month_day, today_count=self._today_count(*month_day), tour=self.tour,
                     jack=self.speaker == "This box", level=self.volume,
                     favorites=None if self.favorites is None else len(self.favorites), foreign=foreign)
        if not self._paper:
            return menus.main_rows(band, self.speaker, count, iso, self.visuals, **facts)
        rows = menus.paper_rows(level, band, self.speaker, count, iso, self.visuals, **facts)
        return tuple(menus.row_view(row) for row in rows)

    def _today_count(self, month, day):
        """How many shows (date x band) THIS DAY lists. Remembered per snapshot and day: S10 is drawn on every knob
        turn, and counting scans every date of the archive."""
        snap, key = self.model.snap, self._count_key
        if key is None or key[0] is not snap or key[1:] != (month, day):
            self._count_key, self._count = (snap, month, day), len(snap.shows_on(month, day))
        return self._count

    def _level_rows(self, level):
        if level in ("menu", "settings"):
            return self._menu_facts(level)
        if level == "thisday":
            names = [theme.band(artist, self.bands)[0] for _, _, artist in self._this_day]
            venues = [self.lookup(iso, shownum)[1] for iso, shownum, _ in self._this_day]
            return menus.thisday_rows(self._this_day, names, venues)
        if level == "artist":
            return menus.artist_rows(self.installed, self.bands)
        if level == "speaker":
            return menus.speaker_rows(self.rooms, self._searching)
        if level == "favorites":
            return tuple(item.row for item in self._listed)
        return menus.confirm_rows(menus.CONFIRMS[self._confirm][3])

    def _level_accent(self):
        origin = self.menus.origin
        if self.tape and origin in ("playing", "paused", "ambient"):
            collection = self.tape.collection
        else:
            collection = self.lookup(self.model.fmtdate(), self.model.shownum)[0]
        return theme.band(collection, self.bands)[1]

    def _post_level(self, level, knob=False):
        """Draw `level` with the row it had. Info, Update and the screens after them are drawn by their own."""
        if level in ("info", "update", "switching", "power"):
            return
        if level == "volume":
            shown, acc = self.volume, self._level_accent()
            data = self._data(lambda: Said("volume", (shown,)))
            self._post(Static("Volume", lambda: screens.volume(shown, acc), data=data), knob=knob)
            return
        if level == "favorites" and not knob:
            self._relist()  # entered or come back to: the rows are those of now
            self._list_due = None
        rows, sel, acc = self._level_rows(level), self.menus.at(level), self._level_accent()
        data = self._data(lambda: self._level_data(level, rows, sel))
        if level == "menu":
            request = Static("Menu", lambda: screens.main_menu(rows, sel, acc), data=data)
        elif level == "settings":
            request = Static("Menu", lambda: screens.main_menu(rows, sel, acc, "Settings"), data=data)
        elif level == "thisday":
            request = Static("Menu", lambda: screens.main_menu(rows, sel, acc, "This day"), data=data)
        elif level == "favorites":
            dot = self._dot
            request = Static("Menu", lambda: screens.main_menu(rows, sel, acc, "Favorites", current=dot), data=data)
        elif level == "confirm":
            title, question, note, yes = menus.CONFIRMS[self._confirm]
            if self._confirm == "remove":  # asked from a hold too, where no menu names the band
                acc = theme.band(self._removing[0], self.bands)[1]
            request = Static("Confirm", lambda: screens.confirm(title, question, note, yes, sel, acc), data=data)
        else:
            current = self._artist_current() if level == "artist" else self._speaker_current(rows)
            request = ListMenu(level.title(), rows, sel, acc, current, data=data)
        self._post(request, knob=knob)

    def _level_data(self, level, rows, sel):
        """What `_post_level` says of a list or a question in the paper look; `rows` are the ones it draws."""
        if level in ("menu", "settings"):
            return menus.menu_data(level, rows, sel, self.favorites is not None, self.chosen)
        if level == "thisday":
            venues = [self.lookup(iso, shownum)[1] for iso, shownum, _ in self._this_day]
            read = [self.facts_known is not None and self._facts_read(iso) for iso, _, _ in self._this_day]
            return menus.thisday_data(self._this_day, venues, read, sel, self.bands)
        if level == "favorites":
            return menus.favorites_data(self._listed, self._listed_facts, self._dot, sel, self.bands)
        if level == "artist":
            return menus.artist_data(self.installed, self.chosen, sel, self.bands)
        if level == "speaker":
            return menus.speaker_data(self.rooms, self._searching, self.speaker, sel)
        return menus.confirm_data(self._confirm, sel)

    def on_favorites(self, rows):
        """The saved shows, newest first. The first call, an empty one too, is what gives the box favorites.
        Outside the list a picture is posted only when the heart of the show on the screen changes."""
        self.favorites = tuple(rows)
        self._labels = self._labels_for(self.state)
        now = self.clock()
        if self.state == "favorites":
            self._refresh_list(now)
        elif self.state == "dial" and self._settled and not self._top_left:
            iso = self.model.fmtdate()
            heart = iso in self.model.snap.artists and self._is_favorite(
                self.model.snap.artists[iso][self.model.shownum], iso)
            if heart != self._dial_fav:
                self._post_dial(hot=self._hot, direction=self._direction, settled=True)
        elif self.state in ("playing", "paused") and self._last_view and self._view(now).fav != self._last_view.fav:
            self._post_play(now)

    def _box_show(self):
        """(band, iso) of the show the menu is about: the playing show when it was opened over one, else the
        Dial's. None with no show there, while another one loads, or when it cannot be saved."""
        return self._show_of(self.menus.origin)

    def _relist(self):
        """Rebuilds the Favorites list and keeps the highlight on its row; True when a row or the dot changed."""
        items = menus.favorites_items(self._box_show(), self.favorites, self.bands)
        self._listed_facts = self.favorites
        loaded = self._loaded_show()
        dot = next((i for i, item in enumerate(items) if item.key[0] == "fav" and item.show == loaded), None)
        if (items, dot) == (self._listed, self._dot):
            return False
        self.menus.sel["favorites"] = menus.follow(self._listed, items, self.menus.at("favorites"))
        self._listed, self._dot = items, dot
        return True

    def _refresh_list(self, now):
        """Redraws the list for new facts, at most once in LIST_EVERY; what comes sooner is drawn when it is up."""
        if self._list_drawn is not None and now < self._list_drawn + LIST_EVERY:
            self._list_due = self._list_drawn + LIST_EVERY
            return
        self._list_due = None
        if self._relist():
            self._list_drawn = now
            self._post_level("favorites", knob=True)  # a knob post is never crossfaded

    def _row_favorites(self, e, now):
        self._listed = menus.favorites_items(self._box_show(), self.favorites, self.bands)
        self._listed_facts = self.favorites
        self.menus.sel["favorites"] = menus.first_favorite(self._listed)
        self._list_drawn = None
        self._enter("favorites")
        self._post_level("favorites")

    def _favorites_choose(self, e, now):
        item = self._listed[self.menus.at("favorites")]
        if item.row.kind == "back":
            self._menu_back(e, now)
        elif item.row.text == "REMOVE THIS SHOW":
            self._removing = item.show  # the question is about this show, whatever changes under it
            self._confirm_open("remove", back="favorites")
        elif item.key[0] == "this":
            self._emit_save(*item.show, self.menus.origin)
        elif item.key[0] == "fav":
            if not (item.show == self._loaded_show() and self._chosen_again(now)):
                self._play_favorite(*item.show, now)
        elif item.key[0] == "random":
            pool = [i.show for i in self._listed if i.key[0] == "fav" and i.show != self._loaded_show()]
            if pool:
                band, iso = self.rng.choice(pool)
                self._play_favorite(band, iso, now, self._trip_years(band))

    def _speaker_current(self, rows):
        """The text of the row of the output now in use, as that row is written (THIS BOX is upper case)."""
        return next((r.text for r in rows if r.kind == "item" and r.text.upper() == self.speaker.upper()), None)

    def _menu_turn(self, e, now):
        """One row per detent, whatever `steps` says."""
        if self.menus.move(self.state, self._level_rows(self.state), e.direction):
            self._post_level(self.state, knob=True)

    def _menu_close(self, e, now):
        """Month on S10, Stop anywhere: the screen the menu came from, drawn from the facts as they are now."""
        self._show_state(self.menus.origin, now)

    def _menu_back(self, e, now):
        """Month one level down goes up one level: a question to where it was asked, the rest, Settings too, to S10."""
        self._return(self._confirm_back if self.state == "confirm" else "menu", now)

    def _menu_toggle(self, e, now):
        self._toggle(e, now, show=False)

    def _menu_skip(self, e, now):
        self._tap_skip(e, now, show=False)

    def _menu_choose(self, e, now):
        level = self.state
        at = self.menus.at(level)
        if self._level_rows(level)[at].kind in menus.SKIPPED_KINDS:
            return
        actions = menus.level_actions(level, self._paper, self.favorites is not None)
        getattr(self, "_row_" + actions[at][1])(e, now)

    def _row_settings(self, e, now):
        self.menus.sel["settings"] = 0
        self._enter("settings")
        self._post_level("settings")

    def _artist_current(self):
        return menus.current_band(self.installed, self.chosen, self.bands)

    def _row_artist(self, e, now):
        rows = self._level_rows("artist")
        self.menus.sel["artist"] = next((i for i, r in enumerate(rows) if r.text == self._artist_current()), 0)
        self._enter("artist")
        self._post_level("artist")

    def _row_speaker(self, e, now):
        """S16 opens on the output in use and starts a search for rooms; the rooms of an earlier search are dropped."""
        self._search_start()
        rows = self._level_rows("speaker")
        self.menus.sel["speaker"] = next((i for i, r in enumerate(rows) if r.text.upper() == self.speaker.upper()), 0)
        if self._paper:
            self.menus.sel["speaker"] = 0  # no room is found yet: a row whose text is the output's is one of the box's
        self._enter("speaker")
        self._post_level("speaker")

    def _speaker_keys(self):
        """What each row of the Speaker list stands for, in the order of its views: a room may be called like a row
        of the box's own, and two rooms may share a name."""
        return [row.key for row in menus.speaker_data(self.rooms, self._searching, self.speaker, 0).rows]

    def _search_start(self):
        """A new search: its number is the only one whose rooms are taken. The search runs on ui-menu."""
        self._search += 1
        self.rooms, self._searching = (), True
        self._emit("discover", self._search, counted=False)

    def on_rooms(self, search, names, done):
        """Rooms of search number `search`, every one found so far in the order found. A superseded search is dropped.
        On S16 the highlight stays on the row it was on while the rows around it change."""
        if search != self._search:
            return
        keep = None
        if self.state == "speaker":
            rows = self._level_rows("speaker")
            keep = rows[min(self.menus.at("speaker"), len(rows) - 1)].text
            key = self._speaker_keys()[min(self.menus.at("speaker"), len(rows) - 1)] if self._paper else None
        self.rooms, self._searching = tuple(names), not done
        if self.state != "speaker":
            return
        rows = self._level_rows("speaker")
        at = next((i for i, r in enumerate(rows) if r.text == keep and r.kind not in menus.SKIPPED_KINDS), None)
        if self._paper:
            at = next((i for i, held in enumerate(self._speaker_keys())
                       if held == key and rows[i].kind not in menus.SKIPPED_KINDS), None)
        if at is None:
            at = menus.next_row(rows, min(self.menus.at("speaker"), len(rows) - 1), -1)
        self.menus.sel["speaker"] = at
        self._post_level("speaker", knob=True)

    def _row_random(self, e, now):
        self._hold_play(e, now)

    def _row_tapes(self, e, now):
        self._open_tapes(self.menus.origin, "menu")

    def _row_visuals(self, e, now):
        self.visuals = not self.visuals
        self._emit("visuals", self.visuals, counted=False)
        self._post_level(menus.parent("visuals", self._paper), knob=True)

    def _row_tour(self, e, now):
        self.tour = not self.tour
        self._emit("tour", self.tour, counted=False)
        self._post_level(menus.parent("tour", self._paper), knob=True)

    def _row_thisday(self, e, now):
        """The shows on today's month and day. Each date's facts are asked for by the rows (`lookup`) and arrive
        through `on_facts`."""
        today = self.today()
        self._this_day = self.model.snap.shows_on(today.month, today.day)
        self.menus.sel["thisday"] = 0
        self._enter("thisday")
        self._post_level("thisday")

    def on_facts(self, iso):
        """The facts of a date were read. They end the startup wait for that date, and a settled Dial of that date
        draws its venue; THIS DAY redraws with the highlight where it was."""
        if self._dial_wait is not None:
            if self._dial_wait[0] == iso and self.state in ("loading", "collecting"):
                self._open_dial()
            return
        if self.state == "thisday":
            self._post_level("thisday", knob=True)
        elif self.state == "dial" and self._settled and self.model is not None and iso == self.model.fmtdate():
            # Same hot part and direction: the Dial rolls only when the hot part changes
            self._post_dial(hot=self._hot, direction=self._direction, settled=True)

    def _thisday_choose(self, e, now):
        if self.menus.at("thisday") >= len(self._this_day):
            self._menu_back(e, now)
            return
        iso, shownum, artist = self._this_day[self.menus.at("thisday")]
        t = self.tape
        if t and (t.date.isoformat(), t.collection) == (iso, artist) and self._chosen_again(now):
            return
        self.model.set_date(datetime.date.fromisoformat(iso), shownum)
        self._start_travel(iso, shownum, now)

    def _row_volume(self, e, now):
        if self.speaker != "This box":  # the Sonos volume is never changed from here
            return
        self._enter("volume")
        self._post_level("volume")

    def _volume_turn(self, e, now):
        level = _clamp_volume(self.volume + menus.VOLUME_STEP * e.direction * max(1, e.steps))
        if level != self.volume:
            self.volume = level
            self._emit("volume", level, counted=False)
            self._post_level("volume", knob=True)

    def _volume_ok(self, e, now):
        """Select, Day, Year and Month: the level is saved and S10 is back."""
        self._emit("volume_save", self.volume, counted=False)
        self._menu_back(e, now)

    def _volume_stop(self, e, now):
        self._emit("volume_save", self.volume, counted=False)
        self._menu_close(e, now)

    def _row_info(self, e, now):
        self._info = {}
        self._enter("info")
        self._emit("info", counted=False)
        self._post_info()

    def _post_info(self, knob=False):
        values = dict(self._info)
        data = self._data(lambda: Said("info", tuple(values.get(field, "...") for field in menus.INFO_FIELDS)))
        self._post(Static("Info", lambda: screens.info(menus.info_pairs(values)), data=data), knob=knob)

    def on_info(self, field, value):
        """One Info value is known (or has failed: the reader's worker sends the words for that). Only Info shows it."""
        if self.state == "info" and field in menus.INFO_FIELDS:
            self._info[field] = value
            self._post_info(knob=True)

    def _row_update(self, e, now):
        self._give_up_tour()
        self._update_final = False
        self._enter("update")
        self._emit("update", counted=False)
        self._post(Boot(("UPDATE",), UPDATE_FIRST, UPDATE_WORKING,
                        data=self._data(lambda: Said("update", (UPDATE_FIRST.rstrip("."),)))))

    def on_update(self, text, final):
        """The update's worker reports a status. The record keeps turning (a Boot follows a Boot); once a final text
        shows, the controls take the box back to S10 (a late report after that is dropped)."""
        if self.state != "update" or self._update_final:
            return
        self._update_final = bool(final)
        kind = "update" if not final else "update-ok" if text == "Up to date" else "update-failed"
        self._post(Boot(("UPDATE",), text, UPDATE_DONE if final else UPDATE_WORKING,
                        data=self._data(lambda: Said(kind, (text.rstrip("."),)))))

    def _update_control(self, e, now):
        """No control does anything while the update is checked; after its last text, any control goes to the level
        of the Update row."""
        if self._update_final:
            self._return(menus.parent("update", self._paper), now)

    def _row_restart(self, e, now):
        self._confirm_open("restart")

    def _row_shutdown(self, e, now):
        self._confirm_open("shutdown")

    def _row_wifi(self, e, now):
        self._confirm_open("wifi")

    def _row_back(self, e, now):
        """Back on S10 closes the menu; in Settings it goes up to S10."""
        (self._menu_back if self.state == "settings" else self._menu_close)(e, now)

    def _confirm_open(self, what, back=None):
        self._confirm, self._confirm_back = what, back or menus.parent(what, self._paper)
        self.menus.sel["confirm"] = 0  # CANCEL is the default
        self._enter("confirm")
        self._post_level("confirm")

    def _artist_choose(self, e, now):
        rows = self._level_rows("artist")
        row = rows[self.menus.at("artist")]
        if row.kind == "back":
            self._menu_back(e, now)
        elif row.text == self._artist_current():
            self._menu_close(e, now)
        else:
            self._artist_switch(row)

    def _artist_switch(self, row):
        """Another band: the state is saved first (queued ahead of the restart), then the band is saved and the box
        starts again. S11c takes no control. ALL BANDS saves every installed collection and shows the neutral record."""
        self._give_up_tour()
        if row.text == menus.ALL_BANDS:
            chosen = tuple(menus.installed_names(self.installed, self.bands))
            request = Boot(("ALL", "BANDS"), "Switching bands", "Back in a few seconds",
                           data=self._data(lambda: Said("switching", (menus.ALL_BANDS,))))
        else:
            chosen = (row.collection,)

            def said():
                look = menus.band_look(row.collection, self.bands)
                return Said("switching", (look[1],), look)

            request = Boot(collection=row.collection, data=self._data(said))
        self._emit("save", counted=False)
        self._emit("artist", chosen, counted=False)
        self._enter("switching")
        self._post(request)

    def _speaker_choose(self, e, now):
        rows = self._level_rows("speaker")
        row = rows[self.menus.at("speaker")]
        if row.kind == "back":
            self._menu_back(e, now)
        elif row.kind in menus.SKIPPED_KINDS:
            return
        elif self._paper:
            self._paper_speaker_choose(row, e, now)
        elif row.text == "SEARCH AGAIN":
            self._search_start()
            self.menus.sel["speaker"] = 0
            self._post_level("speaker")
        elif row.text.upper() == self.speaker.upper():
            self._menu_close(e, now)
        else:
            self._speaker_switch(row)

    def _paper_speaker_choose(self, row, e, now):
        """SELECT on `row` by what it stands for. The jack is "", and no room's name is."""
        key = self._speaker_keys()[self.menus.at("speaker")]
        used = "" if self.speaker == "This box" else self.speaker
        if key == ("search",):
            self._search_start()
            self.menus.sel["speaker"] = 0
            self._post_level("speaker")
        elif (key[1] if key[0] == "room" else "").upper() == used.upper():
            self._menu_close(e, now)
        else:
            self._speaker_switch(row)

    def _speaker_switch(self, row):
        """Another output: S16 stays, the row shows LOOKING and no control does anything until `on_switched`. The
        player gets where the show is now, because the old player is stopped first and loses it."""
        self._give_up_tour()
        target = "" if row.text == "THIS BOX" else row.text
        if self._paper:
            target = "" if self.menus.at("speaker") == 0 else row.text  # the box's own row is the first
        self._switch = target
        self._emit("switch", target, self.track, self._pos, self.play_state)
        sel = self.menus.at("speaker")
        shown = tuple(screens.RowView("Looking", "", "searching") if i == sel else r
                      for i, r in enumerate(self._level_rows("speaker")))
        acc = self._level_accent()
        data = self._data(lambda: menus.speaker_data(self.rooms, self._searching, self.speaker, sel, switching=True))
        self._enter("switching")
        self._post(ListMenu("Speaker", shown, sel, acc, self._speaker_current(shown), data=data))

    def on_switched(self, ok, output, previous, titles=(), track=None, saved=None, flac=None):
        """The switch came back. Done: the notice names the room (or this box), then the screen the menu came from.
        Failed: the old output plays on, and the notice leads back to S16 so another row can be tried.
        `titles` is the new player's own track list and `track` the place in it; they replace the screen's even when
        the screen has moved on, because the player has changed whichever screen this report finds. The same goes
        for `saved`, whether the new player reads the card, and for `flac`, the badge of the new output; None when
        the caller does not say."""
        self._end_told = False  # the player restarted, whichever screen this report finds
        if ok and not output:
            self.offline = False  # the jack counts as loading from here on (GZ-D-073)
        if ok and self.tape and flac is not None:
            self.tape = replace(self.tape, flac=flac)
        if ok and self.tape and saved is not None:
            self.tape = replace(self.tape, saved=saved)
        if ok and self.tape and titles:
            self.tape = replace(self.tape, titles=titles)
            if track is not None:
                # `_player_track` too: the old list's index would pull the track back at the next check
                self.track = self._player_track = track
        if self.state != "switching" or self._switch is None:
            return
        self._switch = None
        if ok:
            self.speaker = output or "This box"
            if self.tape:
                self.tape = replace(self.tape, room=output)
            self.show_notice("SPEAKER CHANGED", self.speaker, None, SWITCHED_SECONDS, self.menus.origin,
                             self._level_accent(), data=self._data(lambda: Said("speaker-changed", (self.speaker,))))
        else:
            self.show_notice("SPEAKER", "Couldn't switch", f"Still playing on {previous or 'This box'}", SWITCH_FAILED_SECONDS,
                             "speaker", data=self._data(lambda: Said("speaker-kept", (previous or "This box",))))

    def on_output(self, name):
        """The output the player started on: the room's name, or "" for the jack."""
        self.speaker = name or "This box"

    def _confirm_choose(self, e, now):
        if self.menus.at("confirm") == 0:
            self._menu_back(e, now)
            return
        what = self._confirm
        if what == "remove":
            self._emit("fav_remove", *self._removing, counted=False)
            self._menu_back(e, now)
            return
        if what not in ("restart", "shutdown", "wifi"):
            return
        self._give_up_tour()
        self._confirm = None
        self._emit("save", counted=False)
        self._emit("halt", counted=False)
        if what == "wifi":
            self._setup_begin(now)
            return
        self._enter("power")
        if what == "restart":
            # Not crossfaded from the menu, and the reboot waits until the screen is on the panel (see _step_screens)
            screen = Boot(("BE RIGHT", "BACK"), "Restarting", "Back in about a minute",
                          data=self._data(lambda: Said("right-back")))
            self._restart, self._restart_shown = (screen, now + RESTART_LATEST), False
            self._power_at = now + RESTART_SECONDS
            self._post(screen, knob=True)
        else:
            self._restart = None  # a Restart that was refused must not turn this power-off into a reboot
            self._power_at = now + SHUTDOWN_SECONDS  # the power-off is a step of its own, when the animation is over
            self._post(ShutDown())

    def on_power(self, ok, what):
        """The sudo step of Restart or Shut down came back. Only a refusal matters: the box is still up, the music
        is stopped at its first track (what Stop does), the backlight comes on and the notice leads back to the
        level of the row that asked."""
        if ok or self.state != "power":
            return
        self._power_at = None
        self.play_state, self.track, self._pos = "stop", 0, 0.0
        self._burst, self._verify_at = None, None
        if self.menus.origin in ("playing", "ambient"):
            self.menus.origin = "paused"
        title, message = ("RESTART", "Couldn't restart") if what == "reboot" else ("SHUT DOWN", "Couldn't shut down")
        self._sink = []  # the panel may be dark after ShutDown: the notice is drawn by the wake, not posted
        try:
            back = menus.parent("restart" if what == "reboot" else "shutdown", self._paper)
            said = "refused-restart" if what == "reboot" else "refused-shutdown"
            self.show_notice(title, message, "Run install_service.sh once", REFUSED_SECONDS, back,
                             data=self._data(lambda: Said(said)))
        finally:
            shown, self._sink = self._sink, None
        if self._bar is not None:  # a post would end the hold bar early: it goes out when the bar does
            self._held = (shown[-1], False)
        else:
            self.renderer.wake(shown[-1])

    def _info_close(self, e, now):
        if not self._load_lost(e, now):
            self._return(menus.parent("info", self._paper), now)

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
        elif self.state == "bandpick":
            if now - self._touched >= TAPES_IDLE:
                self._bandpick_close(None, now)
        elif self.state in ("menu", "settings", "artist", "speaker", "confirm", "thisday", "volume", "favorites"):
            if now - max(self._touched, self._entered) >= MENU_IDLE:
                if self.state == "volume":
                    self._volume_ok(None, now)  # the level is saved, and S10 is back
                else:
                    self._menu_close(None, now)
        elif self.state == "info" and now - max(self._touched, self._entered) >= INFO_SHOWN:
            self._info_close(None, now)
        elif self.state == "setup":
            self._step_setup(now)
        elif self.state == "power" and self._power_at is not None and now >= self._power_at:
            if self._restart is None:
                self._power_at = None
                self._emit("power", "poweroff", counted=False)
            elif self._restart_shown or now >= self._restart[1]:
                if not self._restart_shown:
                    logger.warning("The Restart screen was not reported on the panel; rebooting anyway")
                self._power_at = self._restart = None
                self._emit("power", "reboot", counted=False)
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


def _clamp_volume(level):
    return max(0, min(100, level))


_MUSIC = {"play_pause": "_menu_toggle", "ffwd": "_menu_skip", "rewind": "_menu_skip"}  # as on Playing, no redraw


def _choosing(method):
    """Select, and a press of the Day or Year knob, choose a row."""
    return {"select": method, "day": method, "year": method}


# One row per state; a later screen adds its own rows and entries here.
Controller.PRESS = {
    "dial": {"select": "_dial_select", "day": "_dial_day", "year": "_dial_year", "stop": "_dial_stop",
             "play_pause": "_toggle", "month": "_menu_open"},
    "travel": {"stop": "_travel_stop"},
    "playing": {"play_pause": "_toggle", "stop": "_stop", "ffwd": "_tap_skip", "rewind": "_tap_skip",
                "month": "_menu_open"},
    "paused": {"play_pause": "_toggle", "stop": "_stop", "ffwd": "_tap_skip", "rewind": "_tap_skip",
               "month": "_menu_open"},
    "cantplay": {"select": "_retry", "stop": "_cant_play_stop", "month": "_cant_play_month"},
    "ambient": {c: "_ambient_press" for c in CONTROLS},
    "notice": {c: "_notice_close" for c in CONTROLS},
    "sleep": {c: "_wake" for c in CONTROLS},
    "tapes": {"select": "_tapes_choose", "day": "_tapes_choose", "year": "_tapes_choose", "stop": "_tapes_close",
              "month": "_tapes_close", "play_pause": "_load_lost"},
    "bandpick": {"select": "_bandpick_choose", "day": "_bandpick_choose", "year": "_bandpick_choose",
                 "stop": "_bandpick_close", "month": "_bandpick_close"},
    # The levels of the menu. Update takes a control only once its last text shows; Switching and Power take none.
    "menu": {**_MUSIC, **_choosing("_menu_choose"), "month": "_menu_close", "stop": "_menu_close"},
    "settings": {**_MUSIC, **_choosing("_menu_choose"), "month": "_menu_back", "stop": "_menu_close"},
    "artist": {**_MUSIC, **_choosing("_artist_choose"), "month": "_menu_back", "stop": "_menu_close"},
    "speaker": {**_MUSIC, **_choosing("_speaker_choose"), "month": "_menu_back", "stop": "_menu_close"},
    "confirm": {**_MUSIC, **_choosing("_confirm_choose"), "month": "_menu_back", "stop": "_menu_close"},
    "thisday": {**_MUSIC, **_choosing("_thisday_choose"), "month": "_menu_back", "stop": "_menu_close"},
    "volume": {**_MUSIC, **_choosing("_volume_ok"), "month": "_volume_ok", "stop": "_volume_stop"},
    "favorites": {**_MUSIC, **_choosing("_favorites_choose"), "month": "_menu_back", "stop": "_menu_close"},
    "info": {c: "_info_close" for c in CONTROLS},
    "update": {c: "_update_control" for c in CONTROLS}, "switching": {}, "power": {},
    "setup": {"stop": "_setup_stop"},  # no input exists at boot; from the menu only Stop leaves, and only on the code
}
_HOLDS = {"ffwd": "_seek", "rewind": "_seek", "select": "_hold_select", "play_pause": "_hold_play",
          "day": "_hold_day", "year": "_hold_year"}
Controller.HOLD = {"dial": dict(_HOLDS), "playing": dict(_HOLDS), "paused": dict(_HOLDS)}
Controller.TURN = {"dial": "_dial_turn", "travel": "_to_dial_turn", "playing": "_to_dial_turn",
                   "paused": "_to_dial_turn", "cantplay": "_to_dial_turn", "ambient": "_to_dial_turn",
                   "notice": "_notice_close", "sleep": "_wake", "tapes": "_tapes_turn", "bandpick": "_bandpick_turn", "menu": "_menu_turn",
                   "settings": "_menu_turn", "artist": "_menu_turn", "speaker": "_menu_turn", "confirm": "_menu_turn", "info": "_info_close",
                   "update": "_update_control", "thisday": "_menu_turn", "volume": "_volume_turn",
                   "favorites": "_menu_turn"}
