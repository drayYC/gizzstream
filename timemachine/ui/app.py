"""The gizz UI program: the threads that join the `Controller` to the board, the archive, the player and the panel.

This is one of the two `ui` modules allowed to import outside `timemachine.ui` (the other is `adapters.py`). It
never imports `livemusic`, which builds the classic screen at import.

Who does what (all daemons):
  ui-app       reads the input queue, runs `Controller.handle` and `step`, posts to the renderer. It reads only the
               Dial snapshot, so it never waits for the network, the player, a file or `archive_lock`.
  ui-player    makes every player call, in order, and every archive read (under `archive_lock`).
  ui-loader    waits for an address, loads the archive, wires the knobs and the input, starts the updater, ends.
  ui-renderer  and ui-prebuild belong to `Renderer` and `Builder`; `on_slow_scene` only queues a message here.
"""
import dataclasses
import datetime
import json
import logging
import os
import queue
import socket
import threading
import time

from timemachine import config  # noqa: F401  (config before utils, as everywhere)
from timemachine import updater as release
from timemachine.ui import adapters
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Ambient, Opening
from timemachine.ui.input import GpioInput
from timemachine.ui.prebuild import Builder, Prebuilt
from timemachine.ui.states import COUNTED, Controller, Tape

logger = logging.getLogger(__name__)

POLL = 0.05  # seconds ui-app waits for an input event
IDLE_READ = 1.0  # seconds between two reads of the player's position
IP_RETRY = 2.0  # seconds between two tries for an address
HEALTH_SCENES = ("Dial", "Spin")  # a frame of one of these is a screen the box can be used from
FACTS_KEPT = 2000  # dates whose venue and tape names are kept
INBOX_ROUND = 200  # messages one round of ui-app takes at most
OFFLINE_REQUESTS = ("ConnectionError", "Timeout", "ConnectTimeout", "ReadTimeout")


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


def _code(error):
    """The HTTP status of a network error when it has one, else its errno, else None."""
    status = getattr(getattr(error, "response", None), "status_code", None)
    return status if status is not None else getattr(error, "errno", None)


def _offline(error):
    """True for an error that means there is no network, as opposed to a show that cannot be played."""
    if isinstance(error, (ConnectionError, TimeoutError, socket.gaierror)):
        return True
    return type(error).__module__.split(".")[0] == "requests" and type(error).__name__ in OFFLINE_REQUESTS


class App:
    """Everything the program is made of, with every outside thing passed in so a test can use fakes.

    `load_archive(progress)` returns the archive; `make_player(post)` returns `(player, missing_room)` and may use
    `post(message)` for the player's own callbacks; `make_updater(state, lock)` returns an updater or None;
    `make_input(board, hold_label, current_screen)` returns what has an `events` queue and `close()`.
    """

    def __init__(self, renderer, clock, settings, *, board, builder, get_ip, load_archive, make_player,
                 make_updater=None, make_input=GpioInput, collections=(), settings_path=None, state_path=None,
                 update_now=False, record_health=release.record_health,
                 rollback_notice=release.take_rollback_notice):
        self.renderer, self.clock, self.settings = renderer, clock, settings
        self.board, self.builder = board, builder
        self._get_ip, self._load_archive, self._make_player = get_ip, load_archive, make_player
        self._make_updater, self._make_input = make_updater, make_input
        self.collections = list(collections)
        self._settings_path, self._state_path, self._update_now = settings_path, state_path, update_now
        self._record_health, self._rollback_notice = record_health, rollback_notice
        self.archive_lock = threading.Lock()  # for the archive's readers and the updater; ui-app never takes it
        self.inbox = queue.Queue()  # what the workers report to ui-app
        self.work = queue.Queue()  # what ui-player must do, oldest first; None ends it
        self.input = None  # wired once the archive is loaded, so the controls are dead on S01 to S03
        self.ready = threading.Event()  # set when ui-app has opened the Dial
        self._ctl = threading.Lock()  # the controller belongs to one caller at a time
        self._stop, self._wake = threading.Event(), threading.Event()
        self._threads = []
        self._snap = adapters.Snapshot()  # replaced whole, never changed
        self._facts = {}  # date -> (venue, tape names), filled by ui-player
        self._asked = set()
        self._holders = {}  # (kind, collection, date) -> Prebuilt
        self._cancelled = 0  # play commands made before this count are not run
        self._health_sent = False
        self._health_base = None
        # ui-player's
        self._archive = None
        self._saved = adapters.SavedState()
        self._updater, self._seen_update = None, None
        self._playing = None  # what is loaded in the player: (tape id, venue, date), or None
        self._volume_set = False
        self._adapter = None
        self._poster = _Poster(renderer)
        self.controller = Controller(self._poster, clock, self.lookup, settings, tapes_of=self.tapes_of,
                                     pre_for=self.pre_for)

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

    def tapes_of(self, iso):
        """The tape names of a date; numbered by the snapshot's count until ui-player has read them."""
        facts = self._facts.get(iso)
        if facts is None:
            self._ask(iso)
        if facts and facts[1]:
            return facts[1]
        return tuple(f"tape{i + 1}" for i in range(self._snap.tapes.get(iso, 0)))

    def _ask(self, iso):
        if iso not in self._asked:
            self._asked.add(iso)
            self.work.put(("facts", iso))

    def pre_for(self, kind, view):
        """The pre-built frames of a transition of this show, built on `ui-prebuild` from here on."""
        return self._holder(kind.capitalize(), view.collection, tuple(view.date))

    def _holder(self, kind, collection, date):
        key = (kind, collection, date)
        held = self._holders.get(key)
        if held is None or held.cancelled:
            held = self._holders[key] = Prebuilt(kind, collection, date, self.builder.rotation)
            self.builder.queue(held)
        return held

    def _warm(self, iso, shownum):
        """A show is about to play: its Landing is built now, and the holders of any other show are dropped. The
        Opening and the Closing are asked for by the controller when their time comes (`pre_for`)."""
        collection, _ = self.lookup(iso, shownum)
        day = datetime.date.fromisoformat(iso)
        date = (day.month, day.day, day.year)
        for key in [k for k in self._holders if k[1:] != (collection, date)]:
            self._holders.pop(key).cancel()
        self._holder("Landing", collection, date)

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
            c.on_loaded(model, date)
            self.input = source
            self.ready.set()
        elif kind == "snapshot":
            (snap,) = a
            self._snap = snap
            self._facts.clear()
            self._asked.clear()
            # The years and counts follow the snapshot. The knobs keep the bounds set at boot: setup_knobs makes
            # new GPIO devices, which cannot be done from here while the old ones hold the pins; the model clamps.
            c.on_snapshot(snap)
        elif kind == "playing":
            c.on_playing(*a)
        elif kind == "player_error":
            c.on_player_error()
        elif kind == "no_wifi":
            c.on_no_wifi()
        elif kind == "done":
            c.call_done(*a)
        elif kind == "position":
            c.on_position(*a)
        elif kind == "track":
            (index,) = a
            c.on_ended() if index is None else c.on_track(index)
        elif kind == "external_pause":
            if not c.busy:  # the room reports our own pause a moment late
                c.on_external_pause(*a)
        elif kind == "sonos_missing":
            c.on_sonos_missing(*a)
        elif kind == "rolled_back":
            c.on_rolled_back()
        elif kind == "slow":
            c.on_slow_scene(*a)

    def _dispatch(self):
        """The controller's commands go to ui-player. A play also starts building the show's transitions."""
        for command in self.controller.take_commands():
            name, *args = command
            if name == "cancel_play":
                self._cancelled += 1  # plays still waiting in the queue are skipped
                continue
            if name == "play":
                self._warm(*args[:2])
                args = [args[0], args[1], self._cancelled, *args[2:]]
            self.work.put((name, *args))

    def on_slow_scene(self, name, fps):
        """Called on the renderer's thread: only queues."""
        self._post(("slow", name, fps))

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
            while not self._stop.is_set():
                try:
                    ip = self._get_ip()
                except Exception as e:
                    logger.info("no address yet: %s", type(e).__name__)
                    ip = ""
                if ip:
                    break
                self._stop.wait(IP_RETRY)
            else:
                return
            self._post(("ip", ip))
            archive = self._load_archive(lambda done, total, count: self._post(("collecting", done, count)))
            self._archive = archive
            with self.archive_lock:
                snap = adapters.Snapshot.of(archive)
                self.collections = list(archive.collection_list)
            self._saved = adapters.load_saved_state(self._state_path)
            model = adapters.DateModel(snap)
            date = self._first_date(model)
            years = snap.years or (0,)
            self.board.setup_knobs([(1, 12), (1, 31), (0, max(years) - min(years))])
            source = self._make_input(self.board, self.controller.label_for, lambda: self.controller.screen)
            self._post(("loaded", model, date, snap, source))
            self._start_updater(archive)
        except Exception as e:
            self._die("ui-loader", e)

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

    def _play_state(self):
        return config.PLAYING if self.controller.play_state == "play" else config.PAUSED

    # ------------------------------------------------------------------ ui-player

    def _player_loop(self):
        try:
            player, missing = self._make_player(self._post)
            self._adapter = adapters.PlayerAdapter(player)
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
        try:
            getattr(self, "_do_" + name)(*args)
        except Exception as e:
            logger.warning("%s failed: %s (code %s)", name, type(e).__name__, _code(e))
            if name == "play":
                self._post(("no_wifi",) if _offline(e) else ("player_error",))
        finally:
            if name in COUNTED:
                self._post(("done", name))

    def _do_play(self, iso, shownum, made, row=None):
        if made < self._cancelled:
            return
        adapter = self._adapter
        with self.archive_lock:
            tapes = list(self._archive.tape_dates.get(iso, ()))
            tape = self._pick(iso, shownum, tapes, row)
            artists = list(dict.fromkeys(t.artist for t in tapes))
            titles = tuple(t.title for t in tape.tracks())
            venue, sbd = tape.venue(), bool(tape.stream_only())
            flac = "Flac" in (getattr(tape, "format", None) or ())
        adapter.insert_tape(tape)
        self._set_saved_volume()
        adapter.play()
        self._playing = (tape.identifier, venue, iso)
        room = adapter.player.room_name if adapter.is_sonos else ""
        shown = Tape(tape.artist, datetime.date.fromisoformat(iso), artists.index(tape.artist), venue, titles, sbd,
                     flac, room, max(1, len(tapes)), tapes.index(tape))
        self._post(("playing", shown, 0))

    def _pick(self, iso, shownum, tapes, row=None):
        """The tape to play: the row picked from the tape list, else the artist `shownum` of the date (its best tape)."""
        if row is not None:
            return tapes[row % len(tapes)]
        artists = list(dict.fromkeys(t.artist for t in tapes))
        if len(artists) > 1:
            return next(t for t in tapes if t.artist == artists[shownum % len(artists)])
        return tapes[shownum % len(tapes)]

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

    def _do_save(self):
        if self._playing is None:
            return
        tape_id, venue, iso = self._playing
        adapter = self._adapter
        current = {
            "PLAY_STATE": self._play_state(), "DATE": iso, "DATE_READER": iso, "STAGED_DATE": iso, "VENUE": venue,
            "TAPE_ID": tape_id, "TRACK_NUM": adapter.track_index(), "VOLUME": adapter.volume(),
        }
        adapters.save_state(current, adapter.player, self._saved.jack_volume, self._state_path)

    def _do_facts(self, iso):
        with self.archive_lock:
            archive = adapters.ArchiveAdapter(self._archive)
            tapes, venue = archive.tapes(iso), archive.venue(iso)
            names = tuple(t.identifier for t in tapes)
        if len(self._facts) >= FACTS_KEPT:
            self._facts.clear()
        self._facts[iso] = (venue, names)

    def _do_health(self):
        self._record_health()

    def _idle(self):
        """Between commands: the position of the show that is loaded, and a rebuilt snapshot after an update."""
        try:
            if self._playing is not None:
                adapter = self._adapter
                position, duration, read_at = adapter.progress()
                self._post(("position", position, duration, read_at, adapter.track_index()))
            found = self._updater
            if found is not None and found.last_update_time != self._seen_update:
                self._seen_update = found.last_update_time
                with self.archive_lock:
                    snap = adapters.Snapshot.of(self._archive)
                self._post(("snapshot", snap))
        except Exception as e:
            logger.warning("idle read failed: %s", type(e).__name__)

    # ------------------------------------------------------------------ running

    def start(self):
        """Start ui-app, ui-player and ui-loader."""
        for name, target in (("ui-app", self._app_loop), ("ui-player", self._player_loop), ("ui-loader", self._load)):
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
        self.work.put(None)
        for thread in self._threads:
            thread.join(timeout)
        if self.input is not None:
            self.input.close()
        self.builder.stop(timeout)


# ---------------------------------------------------------------------- the program


def default_player(post):
    """The Sonos room saved in the options when it is found, else the jack, as the classic screen starts it."""
    from timemachine import GD, sonos  # inside: they load mpv

    player, missing = sonos.choose_player(sonos.saved_speaker(config.optd), GD.GDPlayer, discover=sonos.soco_discover)
    if isinstance(player, sonos.SonosPlayer):
        player.play_state_observer(lambda playing: post(("external_pause", not playing)))
    elif config.optd["PULSEAUDIO_ENABLE"]:
        player.set_audio_device("pulse")
    player.property_observer("playlist-pos")(lambda _name, value: post(("track", value)))
    return player, missing


def default_archive(progress):
    from timemachine import Archivary

    start = 1880
    try:
        with open(os.path.join(os.getenv("HOME"), ".etree_collection_names.json")) as f:
            known = [x["identifier"].lower() for x in json.load(f)["items"]]
        if {x.lower() for x in config.optd["COLLECTIONS"]} <= set(known):
            start = 1960
    except Exception as e:
        logger.warning("collection names not read (%s); the date range starts in 1880", type(e).__name__)
    return Archivary.Archivary(
        config.DB_PATH, reload_ids=config.RELOAD_COLLECTIONS, with_latest=False,
        collection_list=config.optd["COLLECTIONS"], date_range=(start, datetime.datetime.now().year), progress=progress)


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
    board = controls.Time_Machine_Board(mdy_bounds=None, with_screen=False)
    display = Display(brightness=settings.brightness)
    made = []
    renderer = Renderer(display, time.monotonic, settings.fps_cap,
                        on_slow_scene=lambda name, fps: made[0].on_slow_scene(name, fps) if made else None,
                        on_error=_renderer_error)
    app = App(renderer, time.monotonic, settings, board=board, builder=Builder(display.rotation),
              get_ip=adapters.get_ip, load_archive=default_archive, make_player=default_player,
              make_updater=default_updater, collections=collections, update_now=bool(config.UPDATE_COLLECTIONS))
    made.append(app)
    renderer.start()
    app.start()
    try:
        app.join()
    finally:
        app.stop()
        renderer.stop()
