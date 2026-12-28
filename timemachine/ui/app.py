"""The gizz UI program: the threads that join the `Controller` to the board, the archive, the player and the panel.

This is one of the two `ui` modules allowed to import outside `timemachine.ui` (the other is `adapters.py`). It
never imports `livemusic`, which builds the classic screen at import.

Who does what (all daemons):
  ui-app       reads the input queue, runs `Controller.handle` and `step`, posts to the renderer. It reads only the
               Dial snapshot, so it never waits for the network, the player, a file or `archive_lock`.
  ui-player    makes every player call, in order, and every archive read (under `archive_lock`). It also runs the
               sudo step of Restart and Shut down, queued behind the state save.
  ui-menu      the slow work of the menus (Info reads, discovery, the update, the Visuals save), in its own queue so a
               ten-second search never holds up a skip.
  ui-loader    waits for an address, loads the archive, wires the knobs and the input, starts the updater and the
               refresh, ends.
  ui-refresh   downloads the show lists again in the background and swaps them in when nothing is playing, ends.
  ui-renderer  and ui-prebuild belong to `Renderer` and `Builder`; `on_slow_scene` queues a message here, in the
               paper look only after it has told the scene, which is that thread's.
"""
import contextlib
import dataclasses
import datetime
import json
import logging
import os
import queue
import socket
import subprocess
import sys
import threading
import time

from timemachine import artists
from timemachine import config  # noqa: F401  (config before utils, as everywhere)
from timemachine import favorites
from timemachine import showdata
from timemachine import updater as release
from timemachine.ui import adapters, menus, theme
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Ambient, Boot, Opening
from timemachine.ui.input import GpioInput
from timemachine.ui.prebuild import ArtWarm, Builder, Prebuilt, SceneWarm
from timemachine.ui.states import COUNTED, NO_AUDIO, Controller, Tape
from timemachine.wifi import setup as wifi_setup

logger = logging.getLogger(__name__)

POLL = 0.05  # seconds ui-app waits for an input event
IDLE_READ = 1.0  # seconds between two reads of the player's position
IP_RETRY = 2.0  # seconds between two tries for an address
HEALTH_SCENES = ("Dial", "Spin")  # a frame of one of these is a screen the box can be used from
FACTS_KEPT = 2000  # dates whose venue and tape names are kept
INBOX_ROUND = 200  # messages one round of ui-app takes at most
OFFLINE_REQUESTS = ("ConnectionError", "Timeout", "ConnectTimeout", "ReadTimeout")
# the controller's commands that run on ui-menu
MENU_COMMANDS = ("visuals", "discover", "info", "update", "wifi", "volume", "volume_save", "tour")
UNKNOWN = "unknown"  # an Info value that could not be read
INFO_LIMIT = 5.0  # seconds one Info reader has before its value reads "unknown"
IP_WAIT, IP_POLL = 10.0, 1.0  # Update waits this long for an address, trying this often
PLACE_WAIT, PLACE_STEP = 30.0, 0.25  # a show that moves to the jack waits this long for its track, looking this often
FINAL_TEXTS = frozenset(release.STATUS_TEXTS[s] for s in release.FINAL_STATES if release.STATUS_TEXTS[s])
PLAYER_TRIES = 3  # searches for the saved room before the box falls back to the jack
PLAYER_TRY_SECONDS = 10.0  # each search is padded to this long, so a quick miss does not use up the tries
NET_POLL = 0.5  # seconds ui-player waits for the network before it looks at stop again
STREAM_LIMITS = (("demuxer-max-bytes", 64 * 1024 * 1024), ("demuxer-max-back-bytes", 16 * 1024 * 1024))  # mpv's names
SWAP_POLL = 30.0  # seconds the refresh waits for a show to stop playing before it looks again
POWER_ARGV = {"reboot": ("sudo", "-n", "reboot"), "poweroff": ("sudo", "-n", "poweroff")}  # exactly the sudo rules


class _Poster:
    """The renderer as the controller sees it. An Opening whose bytes are built carries the angle they were built
    for, which makes the renderer start it when the record is there; every other call goes through."""

    def __init__(self, renderer):
        self._renderer = renderer
        self._after = None  # what the Opening just posted hands over to by itself

    def post(self, request, knob=False):
        pre = getattr(request, "pre", None)
        if isinstance(request, Opening) and request.align is None and pre is not None and pre.ready:
            request = dataclasses.replace(request, align=pre.angle_index)
        if isinstance(request, Ambient) and request == self._after:
            self._after = None  # the renderer keeps one post per round: this one would hide the Opening it follows
            return
        self._after = request.after if isinstance(request, Opening) else None
        self._renderer.post(request, knob=knob)

    def __getattr__(self, name):
        return getattr(self._renderer, name)


def exec_self():
    """Start the program again in this process, as the classic screen does after an options change."""
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable] + sys.argv)


def run_argv(argv):
    """Run `argv` with no shell and no input, and return the finished process."""
    return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          check=False)


def _code(error):
    """The HTTP status of a network error when it has one, else its errno, else None."""
    status = getattr(getattr(error, "response", None), "status_code", None)
    return status if status is not None else getattr(error, "errno", None)


def _offline(error):
    """True for an error that means there is no network, as opposed to a show that cannot be played."""
    if isinstance(error, (ConnectionError, TimeoutError, socket.gaierror)):
        return True
    return type(error).__module__.split(".")[0] == "requests" and type(error).__name__ in OFFLINE_REQUESTS


class _PlayerPost:
    """What `make_player` gets as `post`: the app's `_post`, plus `is_current(player)`, which the observers a player
    is wired with use to drop what a player says when it is not the one in use (the old room, or any player while
    a switch is in the middle of swapping)."""

    def __init__(self, app):
        self._app = app

    def __call__(self, message):
        self._app._post(message)

    def is_current(self, player):
        app = self._app
        return not app._swapping and (app._adapter is None or app._adapter.player is player)


def limit_stream(player):
    """Hold the jack's stream cache to a size the 1 GB box can spare (GZ-D-072): mpv's own limits let one long song
    take 200 MB. A value the player refuses is logged and the player keeps mpv's limit for it."""
    for name, size in STREAM_LIMITS:
        try:
            player._set_property(name, size)
        except Exception as e:
            logger.warning("stream cache: %s not set: %s", name, type(e).__name__)


def wire_player(player, post, is_room):
    """The setup of a player that starts being used, for the program's first player and for each one a switch
    makes: a room reports a pause from outside; the jack gets its stream cache limited, before it has a file, and
    the `pulse` device when the options ask for it. Both report their track. `post` may offer `is_current`; a report
    from a player that is not current is dropped."""
    current = getattr(post, "is_current", None)

    def send(message):
        if current is None or current(player):
            post(message)

    if is_room:
        player.play_state_observer(lambda playing: send(("external_pause", not playing)))
    else:
        limit_stream(player)
        if config.optd.get("PULSEAUDIO_ENABLE"):
            player.set_audio_device("pulse")
    player.property_observer("playlist-pos")(lambda _name, value: send(("track", value)))


def installed_collections():
    """The collections that have a downloaded show list, plus those configured, by screen name (as the Artist
    list shows them). With an artist list, the list's ids alone: a folder outside it is neither shown nor touched,
    and a chosen name outside it still loads but gets no row."""
    listed = artists.entries()
    if listed:
        return menus.installed_names([e.id for e in listed])
    try:
        names = [d[: -len("_ids")] for d in os.listdir(config.DB_PATH) if d.endswith("_ids")]
    except OSError:
        names = []
    names += [c for c in config.optd.get("COLLECTIONS", []) if c not in names]
    return menus.installed_names(names)


def titles_of(player):
    """The track titles the player has loaded, or () when it has none or cannot say."""
    try:
        return tuple(t.title for t in player.tape.tracks())
    except Exception:
        return ()


def map_track(old, new, track):
    """The index in the `new` title list of the track at `track` of the `old` one: by title when the lists differ
    (a room drops tracks it cannot play), else the same index; always inside the list. A title that repeats keeps
    its place among its repeats: the second "Jam" maps to the second "Jam", when the new list has one."""
    last = max(len(new) - 1, 0)
    if old != new and 0 <= track < len(old) and old[track] in new:
        nth = old[:track].count(old[track])
        found = [i for i, title in enumerate(new) if title == old[track]]
        if nth < len(found):
            return found[nth]
    return min(max(track, 0), last)


class App:
    """Everything the program is made of, with every outside thing passed in so a test can use fakes.

    `load_archive(progress)` returns the archive; `make_player(post)` returns `(player, missing_room)` and may use
    `post(message)` for the player's own callbacks; `make_updater(state, lock)` returns an updater or None;
    `make_input(board, hold_label, current_screen)` returns what has an `events` queue and `close()`; `restart()`
    starts the program again (Artist); `run(argv)` runs the sudo command of Restart and Shut down and returns an
    object with `returncode`; `info_readers` has `wifi()`, `ip()`, `version()` and `mac()` (each limited to
    `info_limit` seconds); `follow(show, clock=, sleep=)` is `updater.follow_update` and `sleep` waits for an address;
    `find_rooms(on_found=)` is `sonos.find_rooms`, `make_room(speaker)` builds the player of a found room and
    `make_jack()` the one jack player (made at most once, and only when the program did not start on it);
    `make_wifi(post, clock)` returns the Wi-Fi setup (or None, which keeps the plain wait for an address);
    `saved_room()` is the saved Sonos room's name ("" when there is none: `make_player` is then called at once) and
    `find_player(name, post)` searches once and returns the room's player or None; `refresh_ids(archive, lock, ready,
    wait)` downloads the show lists again and returns the folders it swapped in (None: no refresh).
    `favorites` is a `timemachine.favorites.Favorites`; None turns favorites off, with no thread and no folder.
    """

    def __init__(self, renderer, clock, settings, *, board, builder, get_ip, load_archive, make_player,
                 make_updater=None, make_input=GpioInput, collections=(), settings_path=None, state_path=None,
                 update_now=False, record_health=release.record_health,
                 rollback_notice=release.take_rollback_notice, restart=exec_self, run=run_argv,
                 info_readers=None, info_limit=INFO_LIMIT, follow=release.follow_update, sleep=time.sleep,
                 find_rooms=None, make_room=None, make_jack=None, make_wifi=None, saved_room=None, find_player=None,
                 refresh_ids=None, favorites=None):
        self.renderer, self.clock, self.settings = renderer, clock, settings
        self.board, self.builder = board, builder
        self._get_ip, self._load_archive, self._make_player = get_ip, load_archive, make_player
        self._make_updater, self._make_input = make_updater, make_input
        self.collections = list(collections)
        self._settings_path, self._state_path, self._update_now = settings_path, state_path, update_now
        self._record_health, self._rollback_notice = record_health, rollback_notice
        self._restart, self._run = restart, run
        self._info_readers = info_readers or adapters.InfoReaders(get_ip)
        self._info_limit, self._follow, self._sleep = info_limit, follow, sleep
        self._find_rooms, self._make_room, self._make_jack = (find_rooms or default_find_rooms,
                                                              make_room or default_room, make_jack or default_jack)
        self._saved_room, self._find_player = saved_room or (lambda: ""), find_player or default_find_player
        self._refresh_ids = refresh_ids
        self._wifi = make_wifi(self._post, clock) if make_wifi else None
        self.installed = ()  # the installed collections; read by ui-loader before the archive is shown
        self.archive_lock = threading.Lock()  # for the archive's readers and the updater; ui-app never takes it
        self.inbox = queue.Queue()  # what the workers report to ui-app
        self.work = queue.Queue()  # what ui-player must do, oldest first; None ends it
        self.menu_work = queue.Queue()  # what ui-menu must do (MENU_COMMANDS), oldest first; None ends it
        self.input = None  # wired once the archive is loaded, so the controls are dead on S01 to S03
        self.ready = threading.Event()  # set when ui-app has opened the Dial
        self._ctl = threading.Lock()  # the controller belongs to one caller at a time
        self._stop, self._wake = threading.Event(), threading.Event()
        self._net = threading.Event()  # set by ui-loader once the box has an address: ui-player may search for the room
        self._threads = []
        self._snap = adapters.Snapshot()  # replaced whole, never changed
        self._facts = {}  # date -> (venue, tape names), filled by ui-player
        self._artists = {}  # date -> the artist of each tape, in the order of the names; filled with `_facts`
        self._rows = {}  # date -> (kind, stars, reviews) of each tape, in the order of the names; filled with `_facts`
        self._asked = set()
        self._holders = {}  # (kind, collection, date) -> Prebuilt
        # The number of the newest play or cancel: a play with a lower one has been replaced
        self._cancelled = 0
        self._health_sent = False
        self._health_base = None
        # ui-player's
        self._archive = None
        self._saved = adapters.SavedState()
        self._updater, self._seen_update = None, None
        self._refreshed, self._seen_refresh = 0, 0  # refreshes that swapped files in (written by ui-refresh), and seen
        self._refresh_thread = None
        self._playing = None  # what is loaded in the player: (tape id, venue, date), or None
        self._late = None  # a load not reported as playing yet: (play number, shown tape); ui-player's alone
        # While a switch is on its way: the number of the play whose show the screen had when it was asked for (0:
        # no show). ui-app writes it, ui-player takes it. The queued command cannot carry it, as its form is fixed
        self._screen_load = None
        self._moved = 0  # the number of the last late load that went through a switch; ui-player's alone
        # ui-player's alone. `_unheard` is set while the jack has given no sound since a speaker change: the time at
        # which a show that stands still is judged again (GZ-D-073). `_flac` is the badge of the output in use, read
        # here because a room's answer comes from its player; ui-app takes it with "switched" (GZ-D-077)
        self._unheard = None
        self._flac = False
        self._volume_set = False
        self._volume_want = None  # the newest level the controller asked for; written by ui-app, read by ui-menu
        self._volume_done = None  # the level ui-menu last put on the player; None until the first set
        self._adapter = None
        self._tape = None  # the tape object that is loaded, which a switch loads again in the new player
        self._tape_load = 0  # the number of the play that loaded it
        # ui-player's: the number of the last play that touched the player. When it is not `_tape_load`, a load that
        # failed may have taken the show on the screen out of the player
        self._inserted = 0
        self._jack = None  # the one jack player of the process; never closed
        self._speaker_name = ""  # the output in use: a room's name, or "" for the jack
        self._rooms = {}  # name -> speaker of the latest search, for a switch to a room
        self._swapping = False  # true while a switch moves the show: no report of a player is taken
        self._players_post = _PlayerPost(self)
        # The one choice of the look. The paper look draws live: it takes no frames or scenes made ahead
        self._paper = getattr(settings, "look", "now") == "paper"
        art_for = self._front = None
        # ui-player's: the dates of the drive as the chooser last published them, and those not yet asked about
        self._tour, self._to_ask = (), []
        if self._paper:
            # inside: today's look never loads them or the drawing code behind them
            from timemachine.ui import paper, paper_art
            art_for = paper_art.Chooser(settings, lambda: self._snap.artists, self._venue_of)
            renderer = self._front = paper.Front(
                renderer, builder, clock, self._venue_of, datetime.date.today,
                lambda: self.settings.visuals,  # asked each time: the menu changes it as we run
                art_for.stops)
        self._chooser = art_for
        self._poster = _Poster(renderer)
        self.controller = Controller(self._poster, clock, self.lookup, settings, tapes_of=self.tapes_of,
                                     pre_for=None if self._paper else self.pre_for, artists_of=self.artists_of,
                                     pre_ahead=None if self._paper else self.pre_ahead, tape_rows=self.tape_rows,
                                     warm_for=None if self._paper else self.warm_scene, art_for=art_for,
                                     facts_known=lambda iso: iso in self._facts, paper=self._paper)
        self.favorites = favorites
        if favorites is not None:
            favorites.attach(self._post)
        # ui-player's: shows of loads that have not succeeded, held until one does; the favorite of the loaded show
        # if it was removed, whose files that tape still reads; what the log last said the files come from
        self._unsettled = set()
        self._removed = None
        self._source = "archive.org"

    # ------------------------------------------------------------------ what the controller reads (any thread, no lock)

    def lookup(self, iso, shownum):
        """`(collection, venue)` of a date from the Dial snapshot and what ui-player has read; empty where unknown."""
        artists = self._snap.artists.get(iso)
        if not artists:
            return "", ""
        facts = self._facts.get(iso)
        if facts is None:
            self._ask(iso)
        return artists[shownum % len(artists)], facts[0] if facts else ""

    def _venue_of(self, iso):
        """The venue of a date when it has been read, else ""; unlike `lookup` it never asks for it."""
        facts = self._facts.get(iso)
        return facts[0] if facts else ""

    def tapes_of(self, iso):
        """The tape names of a date; numbered by the snapshot's count until ui-player has read them."""
        facts = self._facts.get(iso)
        if facts is None:
            self._ask(iso)
        if facts and facts[1]:
            return facts[1]
        return tuple(f"tape{i + 1}" for i in range(self._snap.tapes.get(iso, 0)))

    def artists_of(self, iso):
        """The artist of each tape of a date, in tape-list order; empty until ui-player has read the date."""
        artists = self._artists.get(iso)
        if artists is None:
            self._ask(iso)
        return artists or ()

    def tape_rows(self, iso):
        """`(kind, stars, reviews)` of each tape of a date, in tape-list order; None until ui-player has read the date."""
        return self._rows.get(iso)

    def _ask(self, iso):
        if iso not in self._asked:
            self._asked.add(iso)
            self.work.put(("facts", iso))

    def pre_for(self, kind, view):
        """The pre-built frames of a transition of this show, built on `ui-prebuild` from here on, the text frames
        for this view too."""
        return self._holder(kind.capitalize(), view.collection, tuple(view.date), view)

    def pre_ahead(self, kind, view):
        """Start a transition's frames that need no text (the record, the scene): its track is not known yet."""
        self._holder(kind.capitalize(), view.collection, tuple(view.date))

    def _holder(self, kind, collection, date, view=None):
        """The holder of a transition of a show. One holder per kind: a holder of another show of the same kind is
        dropped (a new settled date drops its Landing). A `view` also asks for the text frames of that view; asked
        again with a view the text of which changed, only those frames are built again."""
        key = (kind, collection, date)
        held = self._holders.get(key)
        if held is None or held.cancelled:
            for old in [k for k in self._holders if k[0] == kind and k != key]:
                self._holders.pop(old).cancel()
            held = self._holders[key] = Prebuilt(kind, collection, date, self.builder.rotation)
            self.builder.queue(held, view)
        elif view is not None:
            held.want_text(view)
            if held.missing():
                self.builder.queue(held)
        return held

    def warm_scene(self, view, step, name):
        """Start making the ambient scene `name` of this show on `ui-prebuild`; the holder says when it is ready."""
        held = SceneWarm(view, step, name)
        self.builder.queue(held)
        return held

    def _warm(self, iso, shownum, row=None, band=""):
        """A show is about to play: its Landing is built now, and the holders of any other show are dropped. The
        Opening and the Closing are asked for by the controller when their time comes (`pre_for`). A tape picked
        from the list may be another band's: `row` names it. So does `band`, for a favorite, whose band `lookup`
        may not know."""
        collection = band or self.lookup(iso, shownum)[0]
        bands = self._artists.get(iso, ())
        if row is not None and 0 <= row < len(bands):
            collection = bands[row]
        day = datetime.date.fromisoformat(iso)
        date = (day.month, day.day, day.year)
        for key in [k for k in self._holders if k[1:] != (collection, date)]:
            self._holders.pop(key).cancel()
        self._holder("Landing", collection, date)
        self.builder.queue(ArtWarm(collection))

    # ------------------------------------------------------------------ ui-app

    def handle(self, event):
        """One input event, from the input queue. Quick whatever the player, the archive or the network does."""
        with self._ctl:
            self.controller.handle(event)
            self._dispatch()

    def tick(self):
        """One round without an event: what the workers reported, the controller's timers, the health mark."""
        with self._ctl:
            for _ in range(INBOX_ROUND):
                try:
                    message = self.inbox.get_nowait()
                except queue.Empty:
                    break
                self._receive(message)
            self.controller.step()
            self._dispatch()
        self._check_health()

    def _receive(self, message):
        kind, *a = message
        c = self.controller
        if kind == "ip":
            c.on_ip(*a)
        elif kind == "collecting":
            c.on_collecting(self.collections, *a)
        elif kind == "loaded":
            model, date, snap, source = a
            self._snap = snap
            c.installed, c.chosen = tuple(self.installed), tuple(self.collections)
            saved = self._saved
            # jack_volume is the saved number made safe (a hand-edited NaN or Infinity becomes 100), so round() holds.
            c.on_loaded(model, date, volume=saved.jack_volume)
            self.input = source
            self.ready.set()
        elif kind == "snapshot":
            (snap,) = a
            self._snap = snap
            self._facts.clear()
            self._artists.clear()
            self._rows.clear()
            self._asked.clear()
            # The years and counts follow the snapshot. The knobs keep the bounds set at boot: setup_knobs makes
            # new GPIO devices, which cannot be done from here while the old ones hold the pins; the model clamps.
            c.on_snapshot(snap)
        elif kind == "playing":
            # The sound of a replaced play, also one that was already waiting here when it was replaced, changes
            # nothing: a retry asks for the same show, so the controller could not tell the two apart
            if not 0 < a[0].load < self._cancelled:
                c.on_playing(*a)
        elif kind == "favorites":
            c.on_favorites(*a)
        elif kind == "fav_saved":
            c.on_fav_saved(*a)
        elif kind == "player_error":
            c.on_player_error(reached=self._inserted != self._tape_load)
        elif kind == "no_wifi":
            c.on_no_wifi(reached=self._inserted != self._tape_load)
        elif kind == "done":
            c.call_done(*a)
        elif kind == "position":
            c.on_position(*a)
        elif kind == "track":
            (index,) = a
            if index is None:
                c.on_ended()  # Sonos: sent only at a real end
            elif index < 0:
                c.on_player_idle()  # the jack: sent at every idle
            else:
                c.on_track(index)
        elif kind == "external_pause":
            if not c.busy:  # the room reports our own pause a moment late
                c.on_external_pause(*a)
        elif kind == "sonos_missing":
            c.on_sonos_missing(*a)
        elif kind == "power":
            c.on_power(*a)
        elif kind == "info":
            c.on_info(*a)
        elif kind == "update":
            c.on_update(*a)
        elif kind == "rooms":
            c.on_rooms(*a)
        elif kind == "switched":
            # Read here, not sent: the message has a fixed shape. ui-player sets `_source` before it posts.
            # `_source` is that of the player's show, which says nothing of another one that is still on the screen
            other = c.tape is not None and c.tape.load != self._tape_load
            # A room's badge is that of the show it was given, so it says nothing of another one. The jack's is none
            c.on_switched(*a, saved=None if other else self._source == "the card",
                          flac=None if other and a[1] else self._flac)
        elif kind == "output":
            c.on_output(*a)
        elif kind == "rolled_back":
            c.on_rolled_back()
        elif kind == "slow":
            c.on_slow_scene(*a)
        elif kind == "shown":
            c.on_shown(*a)
        elif kind == "wifi":
            c.on_wifi(*a)
        elif kind == "facts":
            c.on_facts(*a)

    def _dispatch(self):
        """The controller's commands go to ui-player, or to ui-menu for the slow work of the menus. A play also
        starts building the show's transitions."""
        for command in self.controller.take_commands():
            name, *args = command
            if name == "cancel_play":
                self._cancelled += 1  # plays still waiting in the queue are skipped
                continue
            if name == "play":
                if not self._paper:
                    self._warm(*args[:4])
                self._cancelled += 1  # a new number: this play replaces every earlier one
                args = [args[0], args[1], self._cancelled, *args[2:]]
            elif name == "switch":
                shown = self.controller.tape
                self._screen_load = 0 if shown is None else shown.load
            elif name == "volume":
                self._volume_want = args[0]
                args = []
            (self.menu_work if name in MENU_COMMANDS else self.work).put((name, *args))

    def on_slow_scene(self, name, fps):
        """Called on the renderer's thread: only queues. The paper look first leaves the scene out, and the
        Controller hears of it only when that ends the art."""
        if self._front is None or self._front.slow(fps):
            self._post(("slow", name, fps))

    def on_shown(self, request):
        """Called on the thread that pushes (`ui-renderer`, or `ui-push` in the paper look): only queues.
        Only a Boot is waited on; a Dial turn posts many a second."""
        request = getattr(request, "request", request)  # a Screen of the paper look carries the Controller's own
        if isinstance(request, Boot):
            self._post(("shown", request))

    def _post(self, message):
        self.inbox.put(message)
        self._wake.set()

    def _check_health(self):
        """The mark of a healthy start is written once, after the first picture of a screen the box can be used from."""
        if self._health_sent or self.controller.state not in ("dial", "playing", "paused"):
            return
        if self._frames() > 0:
            self._health_sent = True
            self.work.put(("health",))

    def _frames(self):
        stats = self.renderer.stats()
        if isinstance(stats, dict):
            return sum(a.get("frames", 0) for name, a in stats["animations"].items() if name in HEALTH_SCENES)
        return stats.frames

    def _read_event(self):
        source = self.input
        if source is None:
            self._wake.wait(POLL)
            self._wake.clear()
            return None
        try:
            return source.events.get(timeout=POLL)
        except queue.Empty:
            return None

    def _app_loop(self):
        try:
            while not self._stop.is_set():
                event = self._read_event()
                if event is not None:
                    self.handle(event)
                self.tick()
        except Exception as e:
            self._die("ui-app", e)

    @staticmethod
    def _die(thread, error):
        """An error that cannot be gone on from ends the process at once, so that systemd starts it again.
        The log has the type and code only: the text and the traceback of a network error can hold an address."""
        logger.error("%s stopped on %s (code %s); exiting so that the program is started again", thread,
                     type(error).__name__, _code(error))
        logging.shutdown()  # flushes the log, which os._exit would not
        os._exit(1)

    # ------------------------------------------------------------------ ui-loader

    def _load(self):
        try:
            if self._rollback_notice():
                self._post(("rolled_back",))
            ip = self._wifi.boot(self._stop) if self._wifi else self._wait_boot_ip()
            if not ip:
                return
            self._post(("ip", ip))
            self._net.set()
            order = []  # the names of the bands, in the order the loader reaches them

            def progress(done, total, count, loading=None):
                if loading and loading not in order:
                    order.append(loading)
                self._post(("collecting", done, count, tuple(order)))

            archive = self._load_archive(progress)
            self._archive = archive
            with self.archive_lock:
                snap = adapters.Snapshot.of(archive)
                self.collections = list(archive.collection_list)
            self.installed = installed_collections()
            self._saved = adapters.load_saved_state(self._state_path)
            model = adapters.DateModel(snap)
            date = self._first_date(model)
            years = snap.years or (0,)
            self.board.setup_knobs([(1, 12), (1, 31), (0, max(years) - min(years))])
            source = self._make_input(self.board, self.controller.label_for, lambda: self.controller.screen)
            if self.favorites is not None:
                self._post(("favorites", self.favorites.start()))  # before "loaded": the Dial opens with its hearts
            if self.settings.look == "paper":
                from timemachine.ui import push
                push.freeze_memory()  # here, while Collecting is still up, so that no first turn of a knob is late
            self._post(("loaded", model, date, snap, source))
            if self.favorites is not None:
                self.favorites.start_copying()  # before the updater, whose first run can take minutes
            self._start_updater(archive)
            self._start_refresh(archive)
        except Exception as e:
            self._die("ui-loader", e)

    def _wait_boot_ip(self):
        """The box's address, tried every IP_RETRY seconds until there is one; "" when the program stops first."""
        while not self._stop.is_set():
            try:
                ip = self._get_ip()
            except Exception as e:
                logger.info("no address yet: %s", type(e).__name__)
                ip = ""
            if ip:
                return ip
            self._stop.wait(IP_RETRY)
        return ""

    def _first_date(self, model):
        """The saved show's date, else 8/13/1975 for a Grateful Dead archive, else the first show."""
        if self._saved.date is not None:
            model.set_date(self._saved.date)
        elif "GratefulDead" in self.collections:
            model.set_date(datetime.date(1975, 8, 13))
        if model.fmtdate() not in model.snap.artists:
            model.set_date(*model.next_show())
        return model.date

    def _start_updater(self, archive):
        if self._make_updater is None:
            return
        state = adapters.UpdaterState(archive, self._play_state)
        found = self._make_updater(state, adapters.OwnedLock(self.archive_lock))
        if found is None:
            return
        self._updater = found
        self._seen_update = found.last_update_time
        found.start()
        if self._update_now:
            try:
                with self.archive_lock:
                    found.update()
            except Exception as e:  # offline, or a bad reply: the box goes on with the archive it has
                logger.warning("update at start failed: %s (code %s)", type(e).__name__, _code(e))

    def _start_refresh(self, archive):
        """Download the show lists again on ui-refresh, so the boot never waits for it. Runs whether or not there is an
        updater."""
        if self._refresh_ids is None or self._stop.is_set():
            return
        self._refresh_thread = threading.Thread(target=self._refresh, args=(archive,), name="ui-refresh", daemon=True)
        self._refresh_thread.start()

    def _refresh(self, archive):
        try:
            if self._refresh_ids(archive, self.archive_lock, self._swap_ready, self._swap_wait):
                self._refreshed += 1  # ui-player sees the new count at its next idle read and rebuilds the snapshot
        except Exception as e:  # the box goes on with the lists it has
            logger.warning("id refresh failed: %s (code %s)", type(e).__name__, _code(e))

    def _swap_ready(self):
        """The swap may go in unless a show is playing; paused and stopped are ready, as for the updater."""
        return self._play_state() != config.PLAYING

    def _swap_wait(self):
        """Wait before the next look at `_swap_ready`; False when the program is stopping."""
        return not self._stop.wait(SWAP_POLL)

    def _play_state(self):
        return config.PLAYING if self.controller.play_state == "play" else config.PAUSED

    # ------------------------------------------------------------------ ui-player

    def _first_player(self):
        """`(player, missing_room)` for the program's first output. With no saved room the player is made at once. With
        one, the search waits for the network (it cannot find a room before then) and tries `PLAYER_TRIES` times; the
        jack is made once, after the last miss. `(None, None)` when the program stops first."""
        post = self._players_post
        name = self._saved_room()
        if not name:
            return self._make_player(post)
        while not self._net.wait(NET_POLL):
            if self._stop.is_set():
                return None, None
        for _ in range(PLAYER_TRIES):
            if self._stop.is_set():
                return None, None
            started = time.monotonic()
            try:
                found = self._find_player(name, post)
            except Exception as e:  # a failed search is a miss, not the end of ui-player
                logger.warning("room search failed: %s (code %s)", type(e).__name__, _code(e))
                found = None
            if found is not None:
                return found, None
            if self._stop.wait(max(0.0, PLAYER_TRY_SECONDS - (time.monotonic() - started))):
                return None, None
        jack = self._make_jack()
        wire_player(jack, post, False)
        return jack, name

    def _player_loop(self):
        try:
            player, missing = self._first_player()
            if player is None:
                return
            self._adapter = adapters.PlayerAdapter(player)
            if self._adapter.is_sonos:
                self._speaker_name = player.room_name
            else:
                self._jack = player  # the one jack player of the process, kept for a later switch back
            self._post(("output", self._speaker_name))
            if missing:
                self._post(("sonos_missing", missing))
            next_read = time.monotonic() + IDLE_READ
            while True:
                try:
                    item = self.work.get(timeout=max(0.0, next_read - time.monotonic()))
                except queue.Empty:
                    item = False
                if item is None:
                    return
                if item is not False:
                    self.execute(item)
                if time.monotonic() >= next_read:
                    self._idle()
                    next_read = time.monotonic() + IDLE_READ
        except Exception as e:
            self._die("ui-player", e)

    def execute(self, item):
        """One item of the work queue, as ui-player runs it. A counted command is reported when it returns."""
        name, *args = item
        # A newer play replaces the late one: only its count is closed. With a switch on its way the late load is
        # that switch's to report, as it has to be heard on the new speaker first
        if name in COUNTED and (name == "play" or (self._screen_load is None and not self._silent_after_switch())):
            self._settle(show=name != "play")
        try:
            getattr(self, "_do_" + name)(*args)
        except Exception as e:
            logger.warning("%s failed: %s (code %s)", name, type(e).__name__, _code(e))
            if name == "play":
                self._post(("no_wifi",) if _offline(e) else ("player_error",))
        finally:
            if name in COUNTED and not (name == "play" and self._late):  # a late play reports when it settles
                self._post(("done", name))

    def _jack_sounds(self):
        """True when the jack has sound. A property that cannot be read counts as silent."""
        return not self._adapter.is_sonos and self._adapter._prop("core-idle") is False

    def _silent_after_switch(self):
        """True when the late load went through a speaker change, is still wanted and has no sound. A Stop or a
        Pause must not settle it: it would be on the screen as playing, in silence (GZ-D-071). `_idle`, a newer play
        or the give-up closes it."""
        late = self._late
        return late is not None and late[0] == self._moved and late[0] >= self._cancelled and not self._jack_sounds()

    def _settle(self, show=True):
        """End the wait of a late load: it shows as playing unless a cancel came after it, and its count is closed."""
        late, self._late = self._late, None
        if late is None:
            return
        made, shown = late
        if show and made >= self._cancelled:
            self._post(("playing", shown, 0))
        self._post(("done", "play"))

    def _do_play(self, iso, shownum, made, row=None, band=""):
        if made < self._cancelled:
            return
        try:
            self._load_show(iso, shownum, made, row, band)
        finally:  # a load that failed may have left the player reading the new tape
            self._check_held()

    def _load_show(self, iso, shownum, made, row, band):
        """Load the show in the player and start it. A favorite plays its own tape, from the card where that is
        called for; `band` names one picked from the Favorites list, which the date's tapes may not have."""
        adapter = self._adapter
        with self.archive_lock:
            tapes = list(self._archive.tape_dates.get(iso, ()))
            artists = list(dict.fromkeys(t.artist for t in tapes))
            foreign = bool(band) and band not in artists
            picked = None
            if not foreign:
                if band:
                    shownum = artists.index(band)
                picked = self._pick(iso, shownum, tapes, row)
        show = band or picked.artist
        entry = None if self.favorites is None else self.favorites.store.find(show, iso)
        if entry is not None and row is not None and str(picked.identifier) != entry.copied:
            entry = None  # a row of the tape list is that tape and no other
        self._unsettled.add((show, iso))
        tape, down = (None, False) if entry is None else self.favorites.tape_to_play(entry, row is not None)
        if tape is None:
            if picked is None:
                raise LookupError("no tape of this show")
            entry, tape = None, picked
        # A favorite's tape is our own, built from the card: reading it needs no archive_lock and may use the network
        with self.archive_lock if entry is None else contextlib.nullcontext():
            titles = tuple(t.title for t in tape.tracks())
            kind = getattr(tape, "kind", None) or showdata.classify(tape.identifier, "", bool(tape.stream_only()))
            venue = tape.venue()
        if self.favorites is not None:
            self.favorites.set_source(tape, entry, self._room_address(adapter), down)
        try:
            adapter.insert_tape(tape)
        except Exception:
            # The jack has cleared its list by now. A room has only if it no longer knows what its queue holds
            if not adapter.is_sonos or getattr(adapter.player, "_must_reload", False):
                self._inserted = made
            raise
        self._inserted = made
        # A room queues fewer tracks than the archive lists (set breaks): the screen counts the player's own
        titles = titles_of(getattr(adapter, "player", None)) or titles
        flac = adapter.is_sonos and adapter.lossless()  # only after the load: it is what the room was given
        self._set_saved_volume()
        started = adapter.play()
        self._playing = (tape.identifier, venue, iso)
        self._tape, self._removed = tape, None
        self._tape_load = made
        self._unheard = None  # a new show is judged by its own load, not by the change before it
        self._unsettled.clear()
        self._source = self._source_of(tape, adapter)
        self._log_source(tape)
        room = self._room_name(adapter)
        index = next((i for i, t in enumerate(tapes) if t.identifier == tape.identifier), -1)
        shown = Tape(tape.artist, datetime.date.fromisoformat(iso),
                     shownum if foreign else artists.index(tape.artist), venue, titles, kind == showdata.SBD, flac, room,
                     1 if foreign else max(1, len(tapes)), -1 if foreign else index, kind == showdata.MATRIX, foreign,
                     made, getattr(tape, "raw", 0) is not None, kind, self._source == "the card")
        # only False: a player that returns nothing has started. A switch that waits reports the show itself
        if started is False or self._screen_load is not None:
            self._late = (made, shown)
            return
        self._post(("playing", shown, 0))

    def _pick(self, iso, shownum, tapes, row=None):
        """The tape to play: the row picked from the tape list, else the artist `shownum` of the date (its best tape)."""
        if row is not None:
            return tapes[row % len(tapes)]
        artists = list(dict.fromkeys(t.artist for t in tapes))
        if len(artists) > 1:
            return next(t for t in tapes if t.artist == artists[shownum % len(artists)])
        return tapes[shownum % len(tapes)]

    def _do_fav_save(self, band, iso, shownum, loaded):
        """Save the loaded tape when `loaded` and it is still this show's, else the one Select would start.
        ("fav_saved", ...) is posted however this ends, as the screen waits for it."""
        hint = "failed"
        try:
            with self.archive_lock:  # not held for the write: that is the card's time, not the archive's
                tapes = list(self._archive.tape_dates.get(iso, ()))
                tape = self._tape if loaded else None
                if tape is not None and (tape.artist, tape.date) == (band, iso):
                    venue = self._playing[1]
                else:
                    if loaded:  # another show was loaded since, and `shownum` is 0 for a band that is not chosen
                        shownum = list(dict.fromkeys(t.artist for t in tapes)).index(band)
                    tape = self._pick(iso, shownum, tapes)
                    venue = favorites.list_venue(tape)
            hint = self.favorites.save(tape, venue, tapes)
            self._post(("favorites", self.favorites.rows()))
        finally:
            self._post(("fav_saved", band, iso, hint))

    def _do_fav_remove(self, band, iso):
        if self._tape is not None and (self._tape.artist, self._tape.date) == (band, iso):
            self._removed = self.favorites.store.find(band, iso) or self._removed
        self.favorites.remove(band, iso)
        self._check_held()
        # Posted here: the copier posts only what differs from its own last post
        self._post(("favorites", self.favorites.rows()))

    def _held_shows(self):
        """(band, date) of every tape a player may still read; its files must stay on the card."""
        loaded = set() if self._tape is None else {(self._tape.artist, self._tape.date)}
        return tuple(loaded | self._unsettled)

    def _check_held(self):
        """Delete what no player reads any more and stop serving it."""
        if self.favorites is not None:
            self.favorites.held(self._held_shows())

    @staticmethod
    def _room_address(adapter):
        """A call that gives the address of the room, or None for the jack."""
        return adapter.player.coordinator_address if adapter.is_sonos else None

    @staticmethod
    def _source_of(tape, adapter):
        return "the card" if favorites.from_card(tape, adapter.is_sonos) else "archive.org"

    def _log_source(self, tape):
        # A local tape's identifier is its folder: only the last part is logged
        # A player may hold a tape that has no identifier: the line must never fail a switch
        name = str(getattr(tape, "identifier", "")).rstrip("/").rsplit("/", 1)[-1]
        logger.info("favorites: playing %s from %s", name, self._source)

    def _set_saved_volume(self):
        volume = self._saved.volume
        if self._volume_set or volume is None or self._adapter.is_sonos:
            return
        self._volume_set = True
        try:
            self._adapter.player._set_property("volume", volume)
        except Exception as e:
            logger.warning("saved volume not set: %s", type(e).__name__)

    def _do_stop(self):
        self._adapter.stop()

    def _do_pause(self):
        self._adapter.pause()

    def _do_resume(self):
        self._adapter.play()

    def _do_jump_to(self, index):
        self._adapter.jump_to(index)

    def _do_seek(self, delta):
        if self._adapter.at_end():
            return
        self._adapter.player.fseek(delta, 0)

    def _do_audio_device(self, device):
        """The jack is muted while the box sleeps; the next play puts the sound back. Sonos has no jack, and a
        device that is already "null" or "pulse" is left, as the classic screen does (the next play would restart
        pulseaudio)."""
        if self._adapter.is_sonos or self._adapter.audio_device() in ("null", "pulse"):
            return
        self._adapter.player._set_property("audio-device", device)

    def _do_seen_dial_hint(self):
        self.settings.seen_dial_hint = True
        ui_settings.save(self.settings, self._settings_path)

    def _do_halt(self):
        """Stop the player at Restart and Shut down, so a Sonos room does not play on while this box goes down. A
        `stop()` that raises is logged by `execute`, and the next item (the sudo step) still runs."""
        self._adapter.stop()

    def _do_power(self, what):
        """The sudo step: the literal argv of `what` (a key of POWER_ARGV), no shell, and the result to ui-app. A
        non-zero exit or an error is a refusal; only the type or the exit code is logged."""
        ok = False
        try:
            code = self._run(list(POWER_ARGV[what])).returncode
            ok = code == 0
            if not ok:
                logger.warning("%s refused (code %s)", what, code)
        except Exception as e:
            logger.warning("%s not run: %s (code %s)", what, type(e).__name__, _code(e))
        self._post(("power", ok, what))

    def _do_artist(self, collections):
        """Another band (or all of them): the state was saved by the item before this one. Save the bands, stop the
        player so that a Sonos room does not play on, then start the program again. A save or a stop that fails is
        logged by type and the restart still goes, so the box never stays on the switching screen."""
        try:
            config.update_options(config.OPTIONS_PATH, {"COLLECTIONS": ",".join(collections)})
            config.optd["COLLECTIONS"] = list(collections)
        except Exception as e:
            logger.warning("collections not saved: %s (code %s)", type(e).__name__, _code(e))
        try:
            self._adapter.stop()
        except Exception as e:
            logger.warning("stop before the restart failed: %s (code %s)", type(e).__name__, _code(e))
        self._restart()

    def _do_switch(self, target, track, pos, play_state):
        """Move the show to `target` ("" is the jack, else a room found by the latest search). The old player is
        stopped first (a stop that raises is logged and the switch goes on) and it loses its place, so the place
        comes with the command. The same tape is loaded in the new player at the same track (found by title when the
        two lists differ) and the old position and play state are restored. If the new player cannot be made or
        loaded, the old one is restored the same way, nothing is saved and the screen is told. With nothing
        loaded the output changes and is saved.

        A show in the player that the screen does not have yet moves to the start of its first track instead, and
        plays unless it was cancelled; on the new speaker, or on the old one after a failure, it is reported as
        playing only once it has sound there (GZ-D-071)."""
        screen_load, self._screen_load = self._screen_load, None
        # the place that came with the command is then that of the show on the screen
        other = screen_load is not None and screen_load != self._tape_load
        if other:
            track, pos, play_state = 0, 0.0, "stop" if self._tape_load < self._cancelled else "play"
        old, previous = self._adapter, self._speaker_name
        tape, old_titles = self._tape, titles_of(self._adapter.player)
        self._swapping = True
        player, ok, started = None, False, False
        titles, mapped = (), None
        try:
            try:
                old.stop()
            except Exception as e:
                logger.warning("stop of the old player failed: %s (code %s)", type(e).__name__, _code(e))
            try:
                player = self._output(target)
                new = adapters.PlayerAdapter(player)
                if tape is not None:
                    loaded = getattr(tape, "source", tape)
                    if self.favorites is not None:  # the tape stays; only where its files come from is decided again
                        entry = self.favorites.store.find(tape.artist, tape.date)
                        if entry is None and self._removed is not None and self._removed.key == (tape.artist, tape.date):
                            entry = self._removed
                        self.favorites.set_source(loaded, entry, self._room_address(new))
                    new.insert_tape(loaded)
                    self._adapter = new
                    self._set_saved_volume()
                    titles = titles_of(player)
                    mapped = 0 if other else map_track(old_titles, titles, track)
                    started = self._restore(new, mapped, pos, play_state)
                self._adapter = new
            except Exception as e:
                logger.warning("switch failed: %s (code %s)", type(e).__name__, _code(e))
                self._adapter = old
                # Nothing below may keep `switched` from being posted: the screen would stay on the switching
                # state with every control dead
                try:
                    if player is not None and player is not self._jack:
                        player.close()
                except Exception as e2:
                    logger.warning("close of the new player failed: %s (code %s)", type(e2).__name__, _code(e2))
                try:
                    if tape is not None:
                        started = self._restore(old, track, pos, play_state)
                except Exception as e2:
                    logger.warning("old player not restored: %s (code %s)", type(e2).__name__, _code(e2))
                if tape is not None:
                    self._log_source(tape)  # the old output plays on, from what it had
                return
            try:
                if old.is_sonos:
                    old.player.close()  # a late report of the room must post nothing
            except Exception as e:
                logger.warning("close of the old player failed: %s (code %s)", type(e).__name__, _code(e))
            self._speaker_name = target
            ok = True
            self._unsettled.clear()
            if tape is not None:
                self._source = self._source_of(loaded, new)
                self._log_source(tape)
            self._save_speaker(target)
        finally:
            # The screen's list and place are the new player's, or it keeps its own when the switch failed or the
            # player's show is not the screen's. A report that went out just before the switch was asked for is read
            # ahead of this one: the screen has that show then, and takes its new list and place from here
            keeps = not ok or (other and (self._late is not None or self._tape_load < self._cancelled))
            used = self._adapter  # the new player, or the old one after a failure
            self._flac = used.is_sonos and used.lossless()
            # The jack can take far longer than `_restore` waited for its first sound, and a late load has its own wait
            silent = (not used.is_sonos and tape is not None and self._late is None and started is False
                      and play_state in ("play", "pause"))
            self._unheard = self.clock() + NO_AUDIO if silent else None
            self._post(("switched", ok, target if ok else previous, previous, () if keeps else titles,
                        None if keeps else mapped))
            self._swapping = False
            self._report_moved(started)  # after "switched": the screen takes the new speaker first
            self._check_held()

    def _report_moved(self, started):
        """The late load after a switch: what it says of the output is read again from the player in use. It is
        reported now when it has sound there, else it stays late; a cancelled one only has its count closed."""
        if self._late is None:
            return
        made, shown = self._late
        self._moved = made
        adapter = self._adapter
        self._late = (made, dataclasses.replace(
            shown, titles=titles_of(adapter.player) or shown.titles, room=self._room_name(adapter),
            flac=adapter.is_sonos and adapter.lossless(), saved=self._source == "the card"))
        if started or made < self._cancelled:
            self._settle()

    @staticmethod
    def _room_name(adapter):
        return adapter.player.room_name if adapter.is_sonos else ""

    def _output(self, target):
        """The player of `target`: the jack (made once, when the program did not start on it) or a new room player."""
        if not target:
            if self._jack is None:
                self._jack = self._make_jack()
                wire_player(self._jack, self._players_post, False)
            return self._jack
        player = self._make_room(self._rooms[target])
        wire_player(player, self._players_post, True)
        return player

    def _restore(self, adapter, track, pos, play_state):
        """Where the show was. A room: the track, play, then a seek by the position it has after playing starts, and a
        pause when it was paused. The jack, which the load left paused: the track, a wait until mpv has it open, the
        seek, then play. The seek is best effort, and there is none to 0:00. True when a play brought sound."""
        playing = play_state in ("play", "pause")
        started = False
        if adapter.is_sonos:
            adapter.jump_to(track)
            if playing:
                started = adapter.play()
                if pos:
                    self._try_seek(lambda: adapter.player.fseek(pos, 0))
                if play_state == "pause":
                    adapter.pause()
        elif self._find_place(adapter, track, pos) and play_state == "play":
            started = adapter.play()
        return started

    def _find_place(self, adapter, track, pos):
        """Put the jack at `pos` seconds of `track`, or leave it at the start of the track and log that once. False
        when the app stopped during the wait: nothing more is to be done. `GDPlayer.seek_to` is not used: it seeks
        before mpv has the file open, and the place is lost."""
        end = self.clock() + PLACE_WAIT  # the step after a write of the track counts too
        try:
            if adapter.set_track(track):
                self._sleep(PLACE_STEP)  # until mpv has acted, the file it is closing can be the wanted one
            if pos is None or pos <= 0:
                return True
            for _ in range(int(PLACE_WAIT / PLACE_STEP) + 1):  # the count bounds the loop whatever the clock does
                if self._stop.is_set():
                    return False
                length = adapter.open_length(track)
                if length is not None or self.clock() >= end:
                    break
                self._sleep(PLACE_STEP)
            if length is None:
                raise TimeoutError
            if pos > length:
                raise ValueError
            try:
                adapter.player.seek(pos, reference="absolute")
            except Exception:
                self._sleep(PLACE_STEP)  # mpv refuses a seek between "file open" and "playback set up"
                adapter.player.seek(pos, reference="absolute")
        except Exception as e:
            logger.warning("position not restored: %s (code %s)", type(e).__name__, _code(e))
        return True

    @staticmethod
    def _try_seek(seek):
        try:
            seek()
        except Exception as e:
            logger.warning("position not restored: %s (code %s)", type(e).__name__, _code(e))

    def _save_speaker(self, target):
        """`SONOS_SPEAKER` goes to the options file with every other key kept. A save that fails is logged; the output
        has changed all the same."""
        try:
            config.update_options(config.OPTIONS_PATH, {"SONOS_SPEAKER": target})
            config.optd["SONOS_SPEAKER"] = target
        except Exception as e:
            logger.warning("speaker not saved: %s (code %s)", type(e).__name__, _code(e))

    def _do_visuals(self, on):
        """Keep the full-screen art toggle across restarts; a save that fails is logged by `ui_settings.save`."""
        self.settings.visuals = bool(on)
        ui_settings.save(self.settings, self._settings_path)

    def _do_tour(self, on):
        """Keep the tour toggle across restarts; a save that fails is logged by `ui_settings.save`."""
        self.settings.tour = bool(on)
        ui_settings.save(self.settings, self._settings_path)

    def _do_volume(self):
        """Put the newest wanted level on the jack player, on ui-menu so a play that blocks ui-player cannot hold it
        back (libmpv's client API is thread-safe: client.h, "Multithreading"). Turns that queued up behind this one
        find their level already set. Never a Sonos call (GZ-D-004)."""
        n = self._volume_want
        if n is None or n == self._volume_done:
            return
        adapter = self._adapter
        if adapter is not None and not adapter.is_sonos and not self._swapping:
            try:
                adapter.player._set_property("volume", n)
            except Exception as e:
                logger.warning("volume not set: %s", type(e).__name__)
        self._volume_done = n
        self._saved = dataclasses.replace(self._saved, volume=float(n), jack_volume=float(n))

    def _do_volume_save(self, level):
        try:
            adapters.save_volume(level, self._state_path)
        except Exception as e:
            logger.warning("volume not saved: %s (code %s)", type(e).__name__, _code(e))

    def _do_save(self):
        if self._playing is None:
            return
        tape_id, venue, iso = self._playing
        adapter = self._adapter
        track = adapter.track_index()
        if isinstance(track, int) and track < 0:
            track = None  # the jack's end reads -1; Sonos saves null after its own
        current = {
            "PLAY_STATE": self._play_state(), "DATE": iso, "DATE_READER": iso, "STAGED_DATE": iso, "VENUE": venue,
            "TAPE_ID": tape_id, "TRACK_NUM": track, "VOLUME": adapter.volume(),
        }
        adapters.save_state(current, adapter.player, self._saved.jack_volume, self._state_path)

    def _do_facts(self, iso):
        with self.archive_lock:
            archive = adapters.ArchiveAdapter(self._archive)
            tapes, venue = archive.tapes(iso), archive.venue(iso)
            names = tuple(t.identifier for t in tapes)
            artists = tuple(t.artist for t in tapes)
            rows = tuple(self._row_of(t) for t in tapes)
        if len(self._facts) >= FACTS_KEPT:
            self._facts.clear()
            self._artists.clear()
            self._rows.clear()
        self._facts[iso] = (venue, names)
        self._artists[iso] = artists
        self._rows[iso] = rows
        self._post(("facts", iso))

    @staticmethod
    def _row_of(tape):
        """`(kind, stars, reviews)` of one tape for the Tapes list; a tape of an archive without ratings has none."""
        avg, votes = getattr(tape, "avg_rating", 0), getattr(tape, "num_reviews", 0)
        return getattr(tape, "kind", None), showdata.stars(avg, votes), showdata.starred(avg, votes)

    def _do_health(self):
        self._record_health()

    def _idle(self):
        """Between commands: the position of the show that is loaded, and a rebuilt snapshot after an update or a
        refresh."""
        try:
            if self._late is not None:
                adapter = self._adapter
                # A room has no load left to wait for. A switch that waits takes the late load itself
                if self._screen_load is None and (adapter.is_sonos or self._jack_sounds()):
                    self._settle(show=not adapter.is_sonos)
            elif self._playing is not None:
                adapter = self._adapter
                position, duration, read_at = adapter.progress()
                if self._unheard is not None:
                    if self.clock() >= self._unheard or self._jack_sounds():
                        self._unheard = None
                    else:  # no place to judge yet: a stall is counted from the sound on
                        position = duration = None
                self._post(("position", position, duration, read_at, adapter.track_index()))
                self._ask_venue()
            found, changed = self._updater, False
            if found is not None and found.last_update_time != self._seen_update:
                self._seen_update = found.last_update_time
                changed = True
            if self._refreshed != self._seen_refresh:
                self._seen_refresh = self._refreshed
                changed = True
            if changed:
                with self.archive_lock:
                    snap = adapters.Snapshot.of(self._archive)
                self._post(("snapshot", snap))
        except Exception as e:
            logger.warning("idle read failed: %s", type(e).__name__)

    def _ask_venue(self):
        """The venues of the drive's dates, for a show that plays: one date in a round, only with nothing else to
        do, and none twice for a show whatever came of it."""
        if self._chooser is None:
            return
        tour = self._chooser.tour
        if tour is not self._tour:
            self._tour, self._to_ask = tour, list(tour)
        if self._to_ask and self.work.empty() and self.controller.play_state == "play":
            self._ask(self._to_ask.pop(0))

    # ------------------------------------------------------------------ ui-menu

    def _menu_loop(self):
        """The slow work of the menus, one item at a time. `execute` logs a failure and goes on."""
        try:
            while True:
                item = self.menu_work.get()
                if item is None:
                    return
                self.execute(item)
        except Exception as e:
            self._die("ui-menu", e)

    def _do_discover(self, search):
        """Look for Sonos rooms for search number `search`: each room is posted as its name is read (the whole list
        so far, in the order read), then the end. The controller drops the numbers it has left behind. A search
        that fails is logged by type and ends with the rooms it had."""
        order = []

        def on_found(pairs):
            self._rooms.update(pairs)
            order[:] = [name for name, _ in pairs]
            self._post(("rooms", search, tuple(order), False))

        try:
            found = self._find_rooms(on_found=on_found)
        except Exception as e:
            logger.warning("room search failed: %s (code %s)", type(e).__name__, _code(e))
            found = []
        self._rooms.update(found)
        names = order + [name for name, _ in found if name not in order]
        self._post(("rooms", search, tuple(names), True))

    def _do_wifi(self, action):
        """The Wi-Fi row: "menu" starts setup (its own thread does the work), "stop" ends it. With no setup built the
        box says it cannot, as a refused install."""
        if self._wifi is None:
            self._post(("wifi", "refused", "menu", "install"))
        elif action == "menu":
            self._wifi.start_from_menu()
        elif action == "stop":
            self._wifi.leave()

    def _do_info(self):
        """Read the four Info values, each on a thread of its own so that one slow reader holds up no other. A value is
        posted as it arrives; one that raises, is empty or is still missing after `info_limit` reads "unknown". Only
        the type of an error is logged, never a value."""
        answers = queue.Queue()

        def read(field):
            try:
                value = getattr(self._info_readers, field)()
            except Exception as e:
                logger.info("info %s not read: %s (code %s)", field, type(e).__name__, _code(e))
                value = None
            answers.put((field, value))

        for field in menus.INFO_FIELDS:
            threading.Thread(target=read, args=(field,), name="ui-info", daemon=True).start()
        waiting, end = set(menus.INFO_FIELDS), time.monotonic() + self._info_limit
        while waiting:
            try:
                field, value = answers.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                break
            waiting.discard(field)
            self._post(("info", field, value or UNKNOWN))
        for field in menus.INFO_FIELDS:  # a reader that is still blocked: its thread is left to end by itself
            if field in waiting:
                self._post(("info", field, UNKNOWN))

    def _do_update(self):
        """The Update row: wait up to 10 s for an address (the box may just have started), then follow the update unit.
        Every text goes to ui-app as it is shown; a final one (and the end of a follow that had none) tells it that
        any control may now go back. `follow_update` returning None means the 200 s ran out: "Update failed"."""
        if not self._wait_ip():
            self._post(("update", release.STATUS_TEXTS["offline"], True))
            return
        last = []

        def show(text):
            last.append(text)
            self._post(("update", text, text in FINAL_TEXTS))

        try:
            result = self._follow(show, clock=self.clock, sleep=self._sleep)
        except Exception as e:
            logger.warning("update follow failed: %s (code %s)", type(e).__name__, _code(e))
            result = None
        if result is None or not (last and last[-1] in FINAL_TEXTS):
            text = release.STATUS_TEXTS["failed"] if result is None else (last[-1] if last else "")
            self._post(("update", text or release.STATUS_TEXTS["failed"], True))

    def _wait_ip(self):
        """The box's address, polled each second on the injected clock for up to 10 s; an error counts as none."""
        end = self.clock() + IP_WAIT
        for _ in range(int(IP_WAIT / IP_POLL) + 1):  # the count bounds the loop whatever the clock does
            try:
                found = ((self._wifi.address() if self._wifi else self._get_ip()) or "").strip()
            except Exception as e:
                logger.info("no address yet: %s", type(e).__name__)
                found = ""
            if found:
                return found
            if self.clock() >= end:
                break
            self._sleep(IP_POLL)
        return ""

    # ------------------------------------------------------------------ running

    def start(self):
        """Start ui-app, ui-player, ui-loader and ui-menu."""
        for name, target in (("ui-app", self._app_loop), ("ui-player", self._player_loop), ("ui-loader", self._load),
                             ("ui-menu", self._menu_loop)):
            thread = threading.Thread(target=target, name=name, daemon=True)
            self._threads.append(thread)
            thread.start()

    def join(self):
        """Wait for ui-app, which runs until the program ends."""
        self._threads[0].join()

    def stop(self, timeout=2.0):
        """End the threads and let the input and the builder go."""
        self._stop.set()
        self._wake.set()
        if self._wifi is not None:
            self._wifi.close()  # first: its hotspot comes down before the joins
        self.work.put(None)
        self.menu_work.put(None)
        for thread in self._threads + [self._refresh_thread]:
            if thread is not None:
                thread.join(timeout)
        if self.favorites is not None:
            self.favorites.stop(timeout)  # after the joins, so that no save or start of copying follows it
        if self.input is not None:
            self.input.close()
        self.builder.stop(timeout)


# ---------------------------------------------------------------------- the program


def default_player(post):
    """The Sonos room saved in the options when it is found, else the jack, as the classic screen starts it."""
    from timemachine import GD, sonos  # inside: they load mpv

    player, missing = sonos.choose_player(sonos.saved_speaker(config.optd), GD.GDPlayer, discover=sonos.soco_discover)
    wire_player(player, post, isinstance(player, sonos.SonosPlayer))
    return player, missing


def default_saved_room():
    from timemachine import sonos  # inside: it loads mpv

    return sonos.saved_speaker(config.optd)


def default_find_player(name, post):
    """One search for the room `name`: its player, wired, or None. The jack is not made on a miss."""
    from timemachine import sonos

    player, _ = sonos.choose_player(name, lambda: None, discover=sonos.soco_discover)
    if player is not None:
        wire_player(player, post, True)
    return player


def default_refresh(archive, lock, ready, wait):
    """The folders `archive` swapped in; none when the archive cannot refresh (it is not the gizz archive)."""
    return archive.refresh_ids(lock, ready, wait) if hasattr(archive, "refresh_ids") else []


def default_find_rooms(**kwargs):
    from timemachine import sonos  # inside: it loads mpv

    return sonos.find_rooms(**kwargs)


def default_room(speaker):
    from timemachine import sonos

    return sonos.SonosPlayer(speaker)


def default_jack():
    from timemachine import GD

    return GD.GDPlayer()


def default_archive(progress):
    from timemachine import Archivary

    start = 1880
    listed = {e.id.lower() for e in artists.entries()}
    unlisted = [x for x in config.optd["COLLECTIONS"] if x.lower() not in listed]
    if not unlisted:
        start = 1960  # every chosen name is in the artist list: no names file to read
    else:
        try:
            with open(os.path.join(os.getenv("HOME"), ".etree_collection_names.json")) as f:
                known = [x["identifier"].lower() for x in json.load(f)["items"]]
            if {x.lower() for x in unlisted} <= set(known):
                start = 1960
        except Exception as e:
            logger.warning("collection names not read (%s); the date range starts in 1880", type(e).__name__)
    return Archivary.Archivary(
        config.DB_PATH, reload_ids=config.RELOAD_COLLECTIONS, with_latest=False,
        collection_list=config.optd["COLLECTIONS"], date_range=(start, datetime.datetime.now().year), progress=progress,
        started=lambda index, total, count, name: progress(index - 1, total, count, loading=name))


def default_updater(state, lock):
    """The updater the classic program starts, on the app's lock and with no classic screen to draw on."""
    from timemachine import Archivary

    if not (config.optd["AUTO_UPDATE_ARCHIVE"] or config.UPDATE_COLLECTIONS):
        return None
    found = Archivary.Archivary_Updater(state, 3600, threading.Event(), scr=None, lock=lock)
    found.daemon = True  # a thread that is not would keep the process alive after an error
    return found


def _renderer_error(name, error):
    logger.error("the renderer failed on %s: %s", name, type(error).__name__)


def _paper_starts(settings):
    """Load the paper look and draw one Dial with it, before anything stands on it; True when that worked.

    Otherwise this run is today's look: the process is put back as it was and only `settings.look` is changed, not
    ui.json, so the next start tries again.
    """
    interval = sys.getswitchinterval()
    try:
        # inside: today's look never loads these. All three: what only one of them imports would fail later otherwise
        from timemachine.ui import paper, paper_art, push  # noqa: F401
        push.prepare(settings)
        paper.trial()
        return True
    except Exception as e:
        # The kind only: the text of the error could carry a path or a value of the file
        logger.error("paper: cannot start, today's look instead: %s", type(e).__name__)
        sys.setswitchinterval(interval)
        settings.look = "now"
        return False


def main(parms):
    """Run the gizz screen until the process ends."""
    from timemachine import controls  # inside: it builds the board's devices
    from timemachine.ui.display import Display
    from timemachine.ui.render import Renderer

    if getattr(parms, "verbose", 0) or getattr(parms, "debug", 0):
        logging.getLogger("timemachine").setLevel(logging.DEBUG)
    collections = list(config.optd["COLLECTIONS"])
    settings = ui_settings.load(known=collections)
    ui_settings.apply(settings)
    theme.set_listed({e.id: (e.name, e.years) for e in artists.entries()} or None)
    board = controls.Time_Machine_Board(mdy_bounds=None, with_screen=False)
    if settings.look == "paper":
        _paper_starts(settings)  # before the panel is touched; on failure it sets the look to "now"
    display = Display(brightness=settings.brightness)
    made = []
    renderer_class, rate = Renderer, settings.fps_cap
    if settings.look == "paper":
        from timemachine.ui import push  # inside: today's look never loads it or the drawing code behind it
        renderer_class, rate = push.PaperRenderer, settings.paper_fps
    renderer = renderer_class(display, time.monotonic, rate,
                              on_slow_scene=lambda name, fps: made[0].on_slow_scene(name, fps) if made else None,
                              on_error=_renderer_error,
                              on_shown=lambda request: made[0].on_shown(request) if made else None)
    app = App(renderer, time.monotonic, settings, board=board, builder=Builder(display.rotation),
              get_ip=adapters.get_ip, load_archive=default_archive, make_player=default_player,
              make_updater=default_updater, collections=collections, update_now=bool(config.UPDATE_COLLECTIONS),
              make_wifi=wifi_setup.make, saved_room=default_saved_room, find_player=default_find_player,
              refresh_ids=default_refresh,
              favorites=favorites.Favorites(os.path.join(os.path.expanduser("~"), ".gizzstream", "favorites"),
                                            config.DB_PATH))
    made.append(app)
    renderer.start()
    app.start()
    try:
        app.join()
    finally:
        app.stop()
        renderer.stop()
