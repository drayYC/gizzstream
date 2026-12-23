"""
Play Grateful Dead Time Machine shows on a Sonos room instead of the headphone jack.
"""
import collections
import json
import logging
import math
import re
import threading
import time
import urllib.parse

import requests

from timemachine import Archivary, GD, showdata

logger = logging.getLogger(__name__)

# SoCo's own default is 20 s, which would freeze the buttons on an unreachable room.
REQUEST_TIMEOUT = 5.0
SEARCH_TRY_SECONDS = 5.0
PLAYER_SEARCH_SECONDS = 10.0
# Adding a track is the one request with its own limit: a long show needs a little more room.
ADD_TIMEOUT = 10

# Shorten is left out on purpose: Sonos cannot play it.
LOSSY_FORMATS = ["VBR MP3", "MP3", "Ogg Vorbis"]
LOSSLESS_FORMATS = ["Flac", "24bit Flac"]
HEADER_BYTES = 512
HEADER_SECONDS = 6.0
DOWNLOAD_PREFIX = "https://archive.org/download/"
# Sonos plays FLAC up to 48 kHz and 24 bit.
FLAC_MAX_RATE = 48000
FLAC_MAX_BITS = 24
# The room keeps reporting the old track for about 3 s after a skip, so for this long a skip
# trusts what this player sent, not what the room says.
SKIP_TRUST_SECONDS = 4.0
# A hold of FFwd waits this long after a skip before it seeks a room that still reports the old track: the
# room has taken the skip by then, and waiting out its whole lag would leave a hold with no effect for seconds.
FSEEK_TRUST_SECONDS = 2.0


def soco_discover(timeout):
    """Ask the network for speakers. Returns a set, empty when none answer."""
    import soco

    soco.config.REQUEST_TIMEOUT = REQUEST_TIMEOUT
    return soco.discover(timeout=timeout) or set()


def _named_rooms(speakers, on_read=None):
    """One (name, speaker) per room name, sorted without regard to case.

    `on_read(name, speaker)` is called as each new name is read, so a caller can show rooms
    before a slow speaker has answered.
    """
    rooms = {}
    for speaker in speakers or ():
        try:
            name = speaker.player_name
        except Exception as e:
            logger.warning(f"Skipping a speaker whose name could not be read: {_describe(e)}")
            continue
        if isinstance(name, str) and name not in rooms:
            rooms[name] = speaker
            if on_read is not None:
                on_read(name, speaker)
    return sorted(rooms.items(), key=lambda room: (room[0].lower(), room[0]))


def _match_room(rooms, want):
    """The room called `want`: an exact name first, then ignoring case and outer spaces."""
    for name, speaker in rooms:
        if name == want:
            return name, speaker
    loose = want.strip().casefold()
    for name, speaker in rooms:
        if name.strip().casefold() == loose:
            return name, speaker
    return None


def find_rooms(discover=soco_discover, want=None, deadline=10.0, pause=1.0, on_found=None):
    """Sorted [(name, speaker)], found within `deadline` seconds whatever `discover` does.

    The search runs in a daemon thread because a speaker can hang while its name is read.
    It repeats until a room (the `want` room, when given) is found, since the network may
    not be up yet at power-on.

    `on_found(rooms)` is called on the search thread each time a new name is read, with every
    room read so far as [(name, speaker)] in the order read. Nothing is called once the search
    is over, and a callback that raises is logged by type and does not end the search. The
    result is the same with or without it.
    """
    end = time.monotonic() + deadline
    over = threading.Event()
    seen = []
    known = []

    def read(name, speaker):
        if on_found is None or over.is_set():
            return
        if any(name == old for old, _ in known):  # a retry reads the same rooms again
            return
        known.append((name, speaker))
        try:
            on_found(list(known))
        except Exception as e:
            logger.warning(f"A Sonos search callback failed: {_describe(e)}")

    def search():
        while not over.is_set():
            left = end - time.monotonic()
            if left <= 0:
                return
            try:
                rooms = _named_rooms(discover(min(SEARCH_TRY_SECONDS, left)), read)
            except ImportError:
                logger.info("soco is not installed, so no Sonos rooms are offered")
                return
            except Exception as e:
                logger.warning(f"Sonos search failed: {_describe(e)}")
                rooms = []
            if over.is_set():
                return
            if rooms:
                seen[:] = [rooms]
                if want is None or _match_room(rooms, want):
                    return
            over.wait(max(0.0, min(pause, end - time.monotonic())))

    thread = threading.Thread(target=search, daemon=True, name="sonos-search")
    thread.start()
    thread.join(deadline)
    over.set()
    return list(seen[0]) if seen else []


def saved_speaker(optd):
    """The saved room name, or "" for the headphone jack."""
    name = optd.get("SONOS_SPEAKER", "")
    return name.strip() if isinstance(name, str) else ""


def speaker_labels(rooms):
    return ["Cancel", "This box"] + [name for name, _ in rooms]


def choose_speaker(select, searching, saved, running, discover=soco_discover):
    """Ask which speaker to use. None: nothing to do. "": the jack. Else a room name."""
    searching()
    labels = speaker_labels(find_rooms(discover))
    choice = select("Speaker", labels)
    if choice is None or choice == "Cancel":
        return None
    target = "" if choice == "This box" else choice
    if target == saved and target == running:
        return None
    return target


class NothingToPlay(Exception):
    """The room can play nothing from this show."""


def encode_url(url):
    """Percent-encode an archive.org download address once, keeping its slashes.

    Sonos does not accept spaces or '#' in an address. Apply it to a raw address only:
    a second pass would turn each '%' into '%25'.
    """
    if not url.startswith(DOWNLOAD_PREFIX):
        return url
    return DOWNLOAD_PREFIX + urllib.parse.quote(url[len(DOWNLOAD_PREFIX) :], safe="/")


def fetch_header(url, timeout):
    """The first bytes of the file at `url`, or raises.

    Errors are re-raised without requests' own text, which holds the address.
    """
    try:
        response = requests.get(url, headers={"Range": f"bytes=0-{HEADER_BYTES - 1}"}, stream=True, timeout=timeout)
    except requests.RequestException as e:
        raise RuntimeError(f"header request failed: {type(e).__name__}") from None
    try:
        if response.status_code not in (200, 206):
            raise RuntimeError(f"header request answered {response.status_code}")
        data = b""
        try:
            for chunk in response.iter_content(HEADER_BYTES):
                data += chunk
                if len(data) >= HEADER_BYTES:
                    break
        except requests.RequestException as e:
            raise RuntimeError(f"header read failed: {type(e).__name__}") from None
        return data[:HEADER_BYTES]
    finally:
        response.close()


def flac_ok(data):
    """True when `data` starts a FLAC stream that Sonos can play."""
    # "fLaC", a 4 byte block header, then the 34 byte STREAMINFO block.
    if len(data) < 42 or data[:4] != b"fLaC" or data[4] & 0x7F != 0:
        return False
    rate = int.from_bytes(data[18:21], "big") >> 4
    bits = (((data[20] & 1) << 4) | (data[21] >> 4)) + 1
    return 1 <= rate <= FLAC_MAX_RATE and bits <= FLAC_MAX_BITS


def _is_web(url):
    return isinstance(url, str) and url.startswith(("http://", "https://"))


def _file_name(url):
    return str(url).rsplit("/", 1)[-1]


def _saved_files(tape):
    """The file list archive.org gave for the show, from the tape's `page`, else as saved at `meta_path`;
    [] when unreadable."""
    page = getattr(tape, "page", None)
    try:
        if page is None:
            with open(tape.meta_path, encoding="utf-8") as saved:
                page = json.load(saved)
        files = page["files"]
    except Exception:
        return []
    return [x for x in files if isinstance(x, dict)] if isinstance(files, list) else []


def _lossless_files_of(tape, labels):
    """A `files_of` for GD.extract_urls that offers only lossless files, from the track and the saved list.

    `labels` is filled with url -> label, so the caller knows which label each url carries.
    """
    saved = _saved_files(tape)

    def files_of(track):
        own = getattr(track, "original", None)
        found = [f for f in track.files if f.get("format") in LOSSLESS_FORMATS]
        for f in saved:
            is_original = f.get("source") == "original" and f.get("name") == own
            mine = own is not None and (is_original or f.get("original") == own)
            if mine and f.get("format") in LOSSLESS_FORMATS and f.get("name"):
                found.append({"format": f["format"], "url": f"{DOWNLOAD_PREFIX}{tape.identifier}/{f['name']}"})
        found = [f for f in found if _is_web(f.get("url"))]
        for f in found:
            labels[f["url"]] = f["format"]
        return found

    return files_of


def _headers_pass(probes, fetch, limit):
    """True when the header of every url in `probes` passes flac_ok, all read within `limit` seconds."""
    results = {}

    def read(url):
        try:
            results[url] = flac_ok(fetch(encode_url(url), limit))
        except Exception as e:
            # The error text can hold the address, so only its type is logged.
            logger.warning(f"Could not check the header of {_file_name(url)}: {type(e).__name__}")
            results[url] = False

    # Daemon threads: a fetch that hangs must not hold up the caller or the program's exit.
    threads = [threading.Thread(target=read, args=(url,), daemon=True, name="sonos-header") for url in probes]
    end = time.monotonic() + limit
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(max(0.0, end - time.monotonic()))
    return all(results.get(url) is True for url in probes)


def _box_urls(tape, box):
    """(tracks, urls) of the tracks of `tape` that have a file in `box`, a {track file url: favorites.BoxFile}."""
    found = [(track, next((box[f["url"]].url for f in track.files if f.get("url") in box), None))
             for track in tape.tracks()]
    found = [(track, url) for track, url in found if url]
    if not found:
        raise NothingToPlay("no file in this show can be played on Sonos")
    return [track for track, _ in found], [url for _, url in found]


def show_urls(tape, fetch=fetch_header, limit=HEADER_SECONDS):
    """(tracks, urls) of what Sonos can play from `tape`, equal in length.

    With `tape.box` set, the addresses are the box's own, with no header check. Otherwise
    a show goes out lossless only when every playable track has a lossless file and the
    files pass flac_ok; otherwise all of it goes as MP3 or Ogg. Never a mix.
    """
    # A Plex address holds an access key. Decide before any track, and so any address, is read.
    if isinstance(tape, Archivary.PlexTape):
        raise NothingToPlay("Plex shows do not play on Sonos")
    box = getattr(tape, "box", None)
    if box:
        return _box_urls(tape, box)
    tracks = tape.tracks()
    web_files = lambda track: [f for f in track.files if _is_web(f.get("url"))]
    lossy = GD.extract_urls(tape, formats=LOSSY_FORMATS, files_of=web_files)
    labels = {}
    lossless = GD.extract_urls(tape, formats=LOSSLESS_FORMATS, files_of=_lossless_files_of(tape, labels))
    playable = [i for i in range(len(tracks)) if lossy[i] or lossless[i]]
    if not playable:
        raise NothingToPlay("no file in this show can be played on Sonos")
    use_lossless = not tape.stream_only() and all(lossless[i] for i in playable)
    if use_lossless:
        probes = {}
        for i in playable:
            probes.setdefault(labels[lossless[i]], lossless[i])
        use_lossless = _headers_pass(list(probes.values()), fetch, limit)
        if not use_lossless:
            logger.info(f"Sending {tape.identifier} as MP3: a lossless file did not pass the check")
    chosen = lossless if use_lossless else lossy
    playable = [i for i in playable if chosen[i]]
    if not playable:
        raise NothingToPlay("no file in this show can be played on Sonos")
    return [tracks[i] for i in playable], [encode_url(chosen[i]) for i in playable]


def _describe(error):
    """What to log about an error: its type and any UPnP code, never its text, which can hold an address."""
    code = getattr(error, "error_code", None)
    return f"{type(error).__name__} {code}" if code else type(error).__name__


def _unreachable(error):
    """True for a time-out or a lost connection, as opposed to an answer from the speaker."""
    return isinstance(error, requests.RequestException)


def _queued_name(uri):
    """The decoded file name at the end of an address, so a host or an encoding does not matter."""
    return urllib.parse.unquote(str(uri).split("?", 1)[0].rsplit("/", 1)[-1])


# The file types show_urls can choose (FLAC, MP3, Ogg Vorbis), by the extension of the queued address.
MIME_TYPES = {".flac": "audio/flac", ".mp3": "audio/mpeg", ".ogg": "audio/ogg"}


def _mime_type(url):
    """The MIME type of a queued address from its file name, or None for any other extension."""
    name = _queued_name(url).lower()
    return MIME_TYPES.get(name[name.rfind("."):]) if "." in name else None


def _numbers_of(show):
    """{id(track): 1-based place in the whole tape} for the tracks of `show`. The room may hold fewer tracks than the
    tape has, and `Track n` must name the number the screen shows. Empty when the tape cannot list its tracks."""
    try:
        return {id(track): n for n, track in enumerate(show.source.tracks(), 1)}
    except Exception:
        return {}


def _album_of(tape):
    """"<date> <venue>" for the Sonos app, the date alone when the venue is unknown. Empty when neither is known."""
    date = str(getattr(tape, "date", None) or "")[:10]
    try:
        venue = str(tape.venue() or "").strip()
    except Exception:
        venue = ""
    if venue == getattr(tape, "identifier", None):
        venue = ""  # a tape without a venue name reports its archive.org identifier instead
    return f"{date} {venue}".strip()


def _seconds(text):
    """Seconds in a "0:01:23" time, or None when it is not one."""
    try:
        hours, minutes, seconds = (int(part) for part in str(text).split(":"))
    except ValueError:
        return None
    return hours * 3600 + minutes * 60 + seconds


def _time_text(seconds):
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


_PLAIN_SECONDS = re.compile(r"\d+(?:\.\d+)?", re.ASCII)
_CLOCK_TEXT = re.compile(r"(?:(\d+):)?(\d+):(\d+)(?:\.\d+)?", re.ASCII)


def _length_text(value):
    """A song length from archive.org (seconds, or M:SS / H:MM:SS text) as "H:MM:SS"; None when unreadable."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        try:
            seconds = int(value) if math.isfinite(value) else 0
        except OverflowError:
            return None
    elif isinstance(value, str):
        text = value.strip()
        clock = _CLOCK_TEXT.fullmatch(text)
        if _PLAIN_SECONDS.fullmatch(text):
            try:
                seconds = int(float(text))
            except OverflowError:
                return None
        elif clock:
            hours, minutes, secs = (int(part or 0) for part in clock.groups())
            if secs >= 60 or (clock.group(1) is not None and minutes >= 60):
                return None
            seconds = hours * 3600 + minutes * 60 + secs
        else:
            return None
    else:
        return None
    return _time_text(seconds) if seconds > 0 else None


def _lengths_of(show):
    """Maps each queueable url of the show to the length archive.org gave for that file.

    Lossless originals are not on the tracks, so their lengths come from the saved file list.
    """
    lengths = {}
    box = getattr(show, "box", None) or {}
    for track in show.tracks:
        for f in getattr(track, "files", None) or []:
            url = f.get("url")
            if isinstance(url, str) and url and f.get("length") is not None:
                lengths[box[url].url if url in box else encode_url(url)] = f["length"]
    identifier = getattr(show.source, "identifier", None)
    for f in _saved_files(show.source):
        if f.get("name") and f.get("length") is not None:
            lengths.setdefault(encode_url(f"{DOWNLOAD_PREFIX}{identifier}/{f['name']}"), f["length"])
    return lengths


class _TapeView:
    """The real tape, except that tracks() lists only what is in the room's queue.

    That keeps a track's place in the list equal to its place in the queue, which is how
    the screen code finds its title.
    """

    def __init__(self, source, tracks):
        self.source = source
        self._listed = tracks

    def tracks(self):
        return self._listed

    def __getattr__(self, name):
        # Only reached for names not set above; the guard stops a loop before __init__ has run.
        if name in ("source", "_listed"):
            raise AttributeError(name)
        return getattr(self.source, name)


class _Show:
    """A show as loaded: its tape, the tracks sent, their queued addresses and the file name of each."""

    def __init__(self, source, tracks, urls):
        self.source = source
        self.tracks = tracks
        self.urls = urls
        self.names = [_queued_name(url) for url in urls]
        # A copy: the tape's source is chosen anew at each load, and a reload must send what this one did.
        self.box = dict(getattr(source, "box", None) or {})
        self.view = _TapeView(source, tracks)


class SonosPlayer:
    """The calls livemusic.py and controls.py make on a GDPlayer, sent to a Sonos room instead of mpv.

    Threads: buttons and menus send commands one at a time under `_lock`. The screen loop only
    reads remembered values and takes no lock. Observers are called after the lock is let go.
    """

    def __init__(
        self,
        room,
        fetch=fetch_header,
        clock=time.monotonic,
        sleep=time.sleep,
        poll_interval=1.0,
        start_poller=True,
    ):
        self._room = room
        self._fetch = fetch
        self._clock = clock
        self._sleep = sleep
        self.poll_interval = poll_interval
        self._start_poller = start_poller
        self.room_name = room.player_name
        self._coordinator_seen = room
        self._volume = 100.0
        self._read_volume()

        self._lock = threading.RLock()
        # Command bookkeeping, kept under its own lock so a poll can read it while a command is
        # waiting on the network.
        self._book = threading.Lock()
        self._running = 0
        self._started = 0
        self._last_end = float("-inf")

        # Where the player is in the show. `_slot` is the 0-based place in the room's queue.
        # `_armed`: nothing is playing and the next Play starts at `_slot`. `_ended`: the show
        # ran out (armed at 0). `_must_reload`: the queue is not known to be this show's.
        self._show = None
        self._slot = 0
        self._armed = True
        self._ended = False
        self._must_reload = False
        self._reported = None

        # The skip trust window, set after each track seek and read under `_book`. `_sent_slot` is
        # None when no window is open. `_origin` and `_passed` remember where a run of skips began
        # and every slot it sent, because on a reversal the room can still report any of them.
        self._sent_slot = None
        self._sent_at = float("-inf")
        self._sent_dir = 1
        self._origin = None
        self._passed = set()
        # (position, duration, read_at) of the last kept poll, for `progress`.
        self._read = (None, None, None)
        # What a hold of FFwd has done to a room that lags behind a skip, for the window that opened at
        # `_hold["at"]`; a `_hold` of an older window is stale. `_pauses` are the [start, end] times this
        # player paused the show (end None while paused), so the estimate does not count them as played.
        self._hold = None
        self._pauses = collections.deque(maxlen=8)

        self._pos_observers = []
        self._play_observers = []
        self._closed = threading.Event()

        # Events wait here, in the order the state changed, until one thread at a time hands them
        # on. Without that, a poll's report could overtake a command's and leave a stale index.
        self._outbox = []
        self._delivering = False

        # What kept polls have said, newest last: "play", "start", "pause" or "stop". Two in a
        # row that agree are needed before a report. `_memo_started` is the command count when
        # it was last used, so a command in between wipes it.
        self._memory = collections.deque(maxlen=3)
        self._memo_started = 0
        self._polls = 0
        self._poll_failing = False
        self._poller = None

    # What the screen loop reads: remembered values only, no network and no lock.

    @property
    def tape(self):
        show = self._show
        return show.view if show else None

    @property
    def playlist(self):
        show = self._show
        return show.urls if show else []

    def _pos(self):
        if self._show is None or self._ended:
            return None
        return self._slot

    def get_prop(self, name):
        if name == "volume":
            return self._volume
        if name == "playlist-pos":
            return self._pos()
        if name == "audio-device":
            # Makes event_loop skip its hour-paused workaround, which is for mpv's alsa player.
            return "null"
        return None

    def progress(self):
        """(position_s, duration_s, read_at) as the last kept poll read them. Remembered values only.

        Inside the skip window the numbers are None: they would be the old track's.
        """
        position, duration, read_at = self._read
        if self._window_open():
            return None, None, read_at
        return position, duration, read_at

    def _get_property(self, name):
        return self.get_prop(name)

    def _set_property(self, name, value):
        """Volume is set in the Sonos app, so nothing is sent."""

    def set_audio_device(self, audio_device=None):
        """There is no sound card to choose."""

    def wait_for_property(self, name, cond=None, **kw):
        """There is nothing to wait for."""

    def property_observer(self, name):
        def register(f):
            if name == "playlist-pos":
                self._pos_observers.append(f)
            return f

        return register

    def event_callback(self, *names):
        def register(f):
            return f

        return register

    def play_state_observer(self, f):
        self._play_observers.append(f)
        return f

    def close(self):
        """Stop the poller and make this player silent: a report still in flight must not reach
        whatever replaced it."""
        self._closed.set()
        self._pos_observers.clear()
        self._play_observers.clear()

    # Bookkeeping and lookups shared by every command.

    def _begin(self):
        with self._book:
            self._running += 1
            self._started += 1

    def _finish(self, events):
        """Ends a command and queues its events in the same step, so a poll can never slip in between."""
        with self._book:
            self._running -= 1
            self._last_end = self._clock()
            self._outbox.extend(events)

    def _commands_seen(self):
        """(commands running, commands started so far, when the last one ended)."""
        with self._book:
            return self._running, self._started, self._last_end

    # The skip trust window.

    def _window_open(self):
        """True for SKIP_TRUST_SECONDS after a track seek; strict, so a press 4.0 s later reads the room."""
        return self._sent_slot is not None and self._clock() - self._sent_at < SKIP_TRUST_SECONDS

    def _open_window(self, base, target):
        """Starts or restarts the window after a seek from `base` to `target`."""
        with self._book:
            if not self._window_open():
                self._origin, self._passed = base, set()
            self._passed.add(target)
            self._sent_slot, self._sent_at = target, self._clock()
            self._sent_dir = 1 if target >= base else -1
            self._read = (None, None, self._read[2])

    def _clear_window(self):
        """Caller holds `_book`, or is the only thread that can reach these fields."""
        self._sent_slot, self._origin, self._passed = None, None, set()

    def _close_window(self):
        with self._book:
            self._clear_window()
            self._read = (None, None, self._read[2])

    def _stale(self, slot):
        """True when a read of `slot` can only be the room lagging behind the skips sent.

        Stale is the old side of the sent slot, where the run began, and every slot it passed, less
        the sent slot itself. On a reversal those last two are what catch a lagging read.
        """
        if self._sent_slot is None or not self._window_open() or slot == self._sent_slot:
            return False
        behind = slot < self._sent_slot if self._sent_dir > 0 else slot > self._sent_slot
        return behind or slot == self._origin or slot in self._passed

    def _skip_base(self):
        """(coordinator, slot) a skip may act from, or None when it must not. `slot` None means `_slot`.

        Inside the window the room is not read, as `_look` does within a second of a command.
        """
        if self._window_open():
            if self._show is None or self._must_reload:
                return None
            return self._coordinator(), None
        found = self._verified()
        return (found[1], found[2]) if found else None

    def _read_volume(self):
        try:
            self._volume = self._room.volume
        except Exception as e:
            logger.debug(f"Could not read the volume of {self.room_name}: {_describe(e)}")

    def _coordinator(self):
        """The speaker that takes commands, looked up each time because rooms can be regrouped."""
        try:
            group = self._room.group
            target = group.coordinator if group is not None else self._room
        except Exception as e:
            if _unreachable(e):
                raise
            logger.warning(f"Could not find the coordinator of {self.room_name}: {_describe(e)}")
            return self._coordinator_seen
        self._coordinator_seen = target
        return target

    def _publish(self, events):
        for kind, value in events:
            for f in list(self._pos_observers if kind == "pos" else self._play_observers):
                try:
                    f("playlist-pos", value) if kind == "pos" else f(value)
                except Exception:
                    logger.exception("A Sonos observer failed")

    def _deliver(self):
        """Calls the observers with what is queued, in order, holding no lock while it does.

        Only one thread delivers at a time; one that finds another busy leaves its events to it.
        """
        with self._book:
            if self._delivering:
                return
            self._delivering = True
        while True:
            with self._book:
                batch, self._outbox = self._outbox, []
                if not batch or self._closed.is_set():
                    self._outbox = []
                    self._delivering = False
                    return
            self._publish(batch)

    def _report(self, events, force=False):
        pos = self._pos()
        if force or pos != self._reported:
            self._reported = pos
            events.append(("pos", pos))

    def _command(self, name, action):
        """Runs `action(events)` alone, logs any error instead of raising it, then tells the observers."""
        events = []
        with self._lock:
            self._begin()
            try:
                action(events)
            except Exception as e:
                logger.error(f"Sonos {name} failed: {_describe(e)}")
            finally:
                self._finish(events)
        self._deliver()

    def _look(self, coordinator, show, need_info=False):
        """(taken, slot, info): whether the room has been taken over, and where it is in this show.

        The read is skipped within a second of this player's own last command, because the room
        can still report the old track then. `slot` is None when unknown, which counts as this show.
        """
        recent = self._clock() - self._commands_seen()[2] < 1.0
        if recent and not need_info:
            return False, None, None
        info = coordinator.get_current_track_info()
        if recent:
            return False, None, info
        taken, slot = self._judge(show, info)
        return taken, slot, info

    @staticmethod
    def _judge(show, info):
        """(taken, slot) from what the room reports as its current track."""
        uri = info.get("uri")
        if not uri:
            return False, None
        name = _queued_name(uri)
        if name not in show.names:
            return True, None
        try:
            reported = int(info.get("playlist_position")) - 1
        except (TypeError, ValueError):
            reported = -1
        if 0 <= reported < len(show.names) and show.names[reported] == name:
            return False, reported
        return False, show.names.index(name)

    def _send_load(self, show):
        """Replaces the room's queue with `show`, stopped at track 1. Returns the coordinator used."""
        coordinator = self._coordinator()
        try:
            coordinator.stop()
        except Exception as e:
            logger.debug(f"Stop before loading failed, going on: {_describe(e)}")
        coordinator.clear_queue()
        # Sonos shows "No content" for a track whose item is not a music track with a MIME type
        from soco.data_structures import DidlMusicTrack, DidlResource

        band = str(getattr(show.source, "artist", None) or "")
        album = _album_of(show.source)
        extra = {key: value for key, value in (("creator", band), ("artist", band), ("album", album)) if value}
        lengths = _lengths_of(show)
        numbers = _numbers_of(show)
        box_mimes = {f.url: f.mime for f in (getattr(show, "box", None) or {}).values()}
        for place, (track, url) in enumerate(zip(show.tracks, show.urls), 1):
            title = showdata.clean_track(track.title, numbers.get(id(track), place))
            mime = box_mimes.get(url) or _mime_type(url)
            if mime is None:
                coordinator.add_uri_to_queue(url, title=title, timeout=ADD_TIMEOUT)
                continue
            # Sonos takes the song length from the item, so without one it shows 0:00:00 and no progress bar
            duration = _length_text(lengths.get(url))
            more = {"duration": duration} if duration else {}
            item = DidlMusicTrack(title=title, parent_id="0", item_id="1",
                                  resources=[DidlResource(uri=url, protocol_info=f"http-get:*:{mime}:*", **more)], **extra)
            coordinator.add_to_queue(item, timeout=ADD_TIMEOUT)
        coordinator.play_from_queue(0, start=False)
        try:
            coordinator.play_mode = "NORMAL"
        except Exception as e:
            logger.warning(f"Could not turn shuffle and repeat off on {self.room_name}: {_describe(e)}")
        return coordinator

    def _reload_and_start(self, show, slot, events):
        self._must_reload = True
        coordinator = self._send_load(show)
        self._must_reload = False
        self._slot, self._armed, self._ended = slot, True, False
        self._close_window()
        coordinator.play_from_queue(slot)
        self._armed = False
        self._mark_paused(False)
        self._report(events)

    def _arm(self, slot, events):
        self._slot, self._armed, self._ended = slot, True, False
        self._mark_paused(False)
        self._close_window()
        self._report(events, force=True)

    def coordinator_address(self):
        """The IP address of the speaker that takes the queue. Raises when the room cannot be asked."""
        with self._lock:
            return self._coordinator().ip_address

    # Loading.

    def insert_tape(self, tape):
        """Queues the show in the room, stopped at track 1. Raises when it cannot."""
        source = tape.source if isinstance(tape, _TapeView) else tape
        try:
            tracks, urls = show_urls(source, self._fetch)
        except NothingToPlay:
            raise
        except Exception as e:
            logger.error(f"Could not work out the files to play: {_describe(e)}")
            raise RuntimeError(f"could not work out the files to play ({type(e).__name__})") from None
        show = _Show(source, tracks, urls)
        events = []
        failure = None
        with self._lock:
            self._begin()
            try:
                self._send_load(show)
            except Exception as e:
                failure = e
                if self._show is not None:
                    self._arm(0, events)
                self._must_reload = True
            else:
                self._show = show
                self._must_reload = False
                self._arm(0, events)
            finally:
                self._finish(events)
        self._deliver()
        if failure is not None:
            logger.error(f"Could not load the show on {self.room_name}: {_describe(failure)}")
            raise RuntimeError(f"could not load the show on {self.room_name} ({_describe(failure)})") from None
        self._ensure_poller()

    # The poller.

    def _ensure_poller(self):
        """Starts the poller thread on the first successful load; later loads find it running."""
        if not self._start_poller or self._closed.is_set():
            return
        with self._book:
            if self._poller is not None:
                return
            self._poller = threading.Thread(target=self._poll_loop, daemon=True, name="sonos-poller")
            thread = self._poller
        thread.start()

    def _poll_loop(self):
        # The wait doubles as the sleep, so close() ends the thread without waiting out an interval.
        while not self._closed.wait(self.poll_interval):
            self.poll_once()

    def poll_once(self):
        """One look at the room. Never raises, and holds no lock while it waits for the network.

        The answer is used only if no command ran meanwhile or just before; see `_settle`.
        """
        show = self._show
        if show is None:
            return
        seen = self._commands_seen()
        begun = self._clock()
        try:
            state, info = self._read_room()
            if self._poll_failing:
                logger.info(f"Sonos room {self.room_name} answers again")
                self._poll_failing = False
            self._settle(show, seen, begun, state, info)
        except Exception as e:
            self._poll_failed(e)

    def _read_room(self):
        coordinator = self._coordinator()
        state = coordinator.get_current_transport_info().get("current_transport_state")
        info = coordinator.get_current_track_info()
        self._polls += 1
        if self._polls % 5 == 0:
            self._read_volume()
        return state, info

    def _poll_failed(self, error):
        # A run of failures is one log line, not one a second.
        if not self._poll_failing:
            logger.warning(f"Could not poll Sonos room {self.room_name}: {_describe(error)}")
            self._poll_failing = True
        with self._book:
            self._memory.clear()

    def _settle(self, show, seen, begun, state, info):
        """Uses a poll's answer if nothing else touched the room meanwhile, else drops it.

        Checking and writing happen under one lock that a command also takes to start, so a
        command can neither start between the two nor have its state overwritten. The events go
        into the same queue as the commands', and are delivered after the lock is let go.
        """
        running, started, last_end = seen
        taken, slot = self._judge(show, info)
        with self._book:
            crossed = running or self._running or self._started != started or begun - last_end < 1.0
            if crossed:
                self._memory.clear()
                return
            if self._memo_started != started:
                self._memory.clear()
                self._memo_started = started
            # A takeover, or a read of the slot sent, ends the window; a read behind it is the room lagging.
            stale = slot is not None and self._stale(slot)
            if taken or (slot is not None and slot == self._sent_slot):
                self._clear_window()
            self._read = (None, None, begun) if taken or stale else (
                _seconds(info.get("position")), _seconds(info.get("duration")) or None, begun)
            events = self._apply(show, state, taken, slot)
            self._outbox.extend(events)
        self._deliver()

    def _apply(self, show, state, taken, slot):
        """What a kept poll changes. Runs under `_book`, with no command running. Returns the events."""
        events = []
        kind = {"PLAYING": "play", "TRANSITIONING": "start", "PAUSED_PLAYBACK": "pause"}.get(state, "stop")
        # A takeover that is playing, starting or paused, or playing with no address, is left alone.
        if kind != "stop" and (taken or (kind == "play" and slot is None)):
            self._memory.clear()
            return events
        before = list(self._memory)
        self._memory.append(kind)
        twice = bool(before) and before[-1] == kind
        live = not self._armed
        if live and slot is not None and kind != "stop" and slot != self._slot and not self._stale(slot):
            self._slot = slot
            self._report(events)
        if kind == "play" and twice:
            if not live:
                # The room is back on this show's queue, so a mark left by a Stop during a takeover is stale.
                self._must_reload = False
                self._armed = self._ended = False
                self._slot = slot
                self._report(events)
            events.append(("play", True))
        elif kind == "pause" and twice:
            events.append(("play", False))
        elif kind == "stop" and twice:
            # Only a stop after playing counts as the end: a show paused on its last track that
            # later reads STOPPED was stopped from outside.
            was_playing = len(before) >= 2 and before[-2] in ("play", "start")
            if live and was_playing and self._slot == len(show.urls) - 1:
                self._ended, self._armed, self._slot = True, True, 0
                self._clear_window()
                self._memory.clear()
                self._report(events)
            else:
                events.append(("play", False))
        return events

    # Commands.

    def play(self, wait=True):
        """Starts or resumes. With wait=False (the menu closing) it never replaces the room's queue."""
        self._command("play", lambda events: self._play(wait, events))

    def _play(self, may_reload, events):
        show = self._show
        if show is None:
            return
        if self._must_reload:
            if may_reload:
                self._reload_and_start(show, self._slot, events)
            return
        coordinator = self._coordinator()
        taken, _, _ = self._look(coordinator, show)
        if taken:
            if may_reload:
                self._reload_and_start(show, self._slot, events)
            return
        try:
            if self._armed:
                coordinator.play_from_queue(self._slot)
            else:
                coordinator.play()
        except Exception as e:
            if _unreachable(e) or not may_reload:
                raise
            logger.warning(f"Sonos play was refused ({_describe(e)}); loading the show again")
            self._reload_and_start(show, self._slot, events)
            return
        self._armed = False
        self._ended = False
        self._mark_paused(False)
        self._report(events)

    def _verified(self):
        """(show, coordinator, slot) when a button may act on the room, else None."""
        show = self._show
        if show is None or self._must_reload:
            return None
        coordinator = self._coordinator()
        taken, slot, _ = self._look(coordinator, show)
        if taken:
            return None
        return show, coordinator, slot

    def pause(self, wait=True):
        self._command("pause", self._pause)

    def _pause(self, events):
        found = self._verified()
        if found:
            found[1].pause()
            self._mark_paused(True)

    def _mark_paused(self, paused):
        """Notes when the show was paused or resumed from here: the room reports no pause time of its own."""
        now = self._clock()
        if paused and (not self._pauses or self._pauses[-1][1] is not None):
            self._pauses.append([now, None])
        elif not paused and self._pauses and self._pauses[-1][1] is None:
            self._pauses[-1][1] = now

    def _played_since(self, since):
        """Whole seconds from `since` to now that the show was not paused."""
        now = self._clock()
        paused = sum(max(0.0, min(now, end if end is not None else now) - max(since, start))
                     for start, end in self._pauses)
        return int(max(0.0, now - since - paused))

    def stop(self):
        self._command("stop", self._stop)

    def _stop(self, events):
        if self._show is None:
            return
        # Armed at 0 whatever happens, so the next Play starts track 1 even when the stop never arrived.
        try:
            found = self._verified()
            if found:
                found[1].stop()
            else:
                self._must_reload = True
        finally:
            self._arm(0, events)

    def next(self, blocking=False):
        self._command("next", lambda events: self._step(1, events))

    def prev(self):
        self._command("prev", lambda events: self._step(-1, events))

    def _step(self, delta, events):
        show = self._show
        if show is None or self._ended:
            return
        if self._armed:
            if 0 <= self._slot + delta < len(show.urls):
                self._slot += delta
                self._report(events)
            return
        found = self._skip_base()
        if not found:
            return
        coordinator, slot = found
        base = self._slot if slot is None else slot
        target = base + delta
        if not 0 <= target < len(show.urls):
            return
        self._seek_track(coordinator, base, target, events)

    def _seek_track(self, coordinator, base, target, events):
        """Sends the seek to track `target`, then opens or restarts the trust window. A failed seek opens none."""
        coordinator.seek(track=target)
        self._open_window(base, target)
        self._slot = target
        self._report(events)

    def jump_to(self, index):
        """Plays track `index` (0-based, clamped to the show) from 0:00 with one seek, as `next` and `prev` would."""
        self._command("jump", lambda events: self._jump(index, events))

    def _jump(self, index, events):
        show = self._show
        if show is None or self._ended:
            return
        target = min(max(index, 0), len(show.urls) - 1)
        if self._armed:
            self._slot = target
            self._report(events)
            return
        found = self._skip_base()
        if not found:
            return
        coordinator, slot = found
        self._seek_track(coordinator, self._slot if slot is None else slot, target, events)

    def fseek(self, jumpsize=30, sleeptime=2):
        """Moves within the track. Lasts at least `sleeptime`, so a held button steps at a steady pace."""
        started = self._clock()
        self._command("fseek", lambda events: self._fseek(jumpsize, events))
        left = sleeptime - (self._clock() - started)
        if left > 0:
            self._sleep(left)

    def _fseek(self, jump, events):
        # The screen sends float seconds, and the room's time text only takes whole ones.
        jump = int(jump)
        show = self._show
        if show is None or self._ended or self._armed or self._must_reload:
            return self._fseek_said("skipped, no show")
        coordinator = self._coordinator()
        taken, slot, info = self._look(coordinator, show, need_info=True)
        if taken:
            return self._fseek_said("skipped, taken")
        if self._window_open():
            # The one read in the window: only the slot sent says the room has caught up.
            taken, slot = self._judge(show, info)
            if taken:
                self._close_window()
                return self._fseek_said("skipped, taken")
            if slot is None:
                return self._fseek_said("skipped, position unknown")
            if slot != self._sent_slot:
                return self._fseek_behind(show, coordinator, jump, events, slot)
            self._close_window()
        elif self._named_lately():
            # The window has run out but the room, told the track by name, still reports the old one: its position
            # is not the sent track's, so the step goes on by the lagging rule.
            taken, slot = self._judge(show, info)
            if taken:
                self._close_window()
                return self._fseek_said("skipped, taken")
            if slot is not None and slot == self._hold["old"]:
                return self._fseek_behind(show, coordinator, jump, events, slot)
        position = _seconds(info.get("position"))
        if position is None:
            return self._fseek_said("skipped, position unknown")
        length = _seconds(info.get("duration")) or None
        target = max(0, position + jump)
        if length is not None and target >= length:
            base = self._slot if slot is None else slot
            return self._fseek_on(coordinator, show, base, events)
        self._fseek_send(coordinator, "moved", position=_time_text(target))

    def _named_lately(self):
        """True for SKIP_TRUST_SECONDS after this window's hold named the sent track to the room."""
        hold = self._hold
        return (hold is not None and self._sent_slot is not None and hold["at"] == self._sent_at
                and hold["named_at"] is not None and self._clock() - hold["named_at"] < SKIP_TRUST_SECONDS)

    def _fseek_behind(self, show, coordinator, jump, events, slot):
        """A hold step while the room still reports the track before the skip: its position and length are the
        old track's, so the step is placed from what this player knows of the sent track instead."""
        sent = self._sent_slot
        hold = self._hold
        if hold is None or hold["at"] != self._sent_at:
            # Read once per window: a saved file list is a file read, and a hold steps twice a second.
            length = _seconds(_length_text(_lengths_of(show).get(show.urls[sent])))
            hold = self._hold = {"at": self._sent_at, "steps": 0, "named": False, "named_at": None, "old": None,
                                     "length": length}
        hold["old"] = slot
        if self._clock() - self._sent_at < FSEEK_TRUST_SECONDS:
            hold["steps"] += jump
            return self._fseek_said("deferred, room behind")
        target = max(0, max(0, self._played_since(self._sent_at) + hold["steps"]) + jump)
        if hold["length"] is not None and target >= hold["length"]:
            return self._fseek_on(coordinator, show, sent, events)
        # The track is named once: naming it again would restart the track just sent.
        named = {} if hold["named"] else {"track": sent}
        self._fseek_send(coordinator, "ahead of room", position=_time_text(target), **named)
        if not hold["named"]:
            hold["named"], hold["named_at"] = True, self._clock()
        hold["steps"] += jump

    def _fseek_on(self, coordinator, show, base, events):
        """The hold ran past the end of track `base`: on to the next one, or nothing on the last."""
        following = base + 1
        if following >= len(show.urls):
            return self._fseek_said("skipped, last track")
        try:
            self._seek_track(coordinator, base, following, events)
        except Exception:
            self._fseek_said("failed")
            raise
        logger.debug("sonos fseek: moved")

    def _fseek_send(self, coordinator, outcome, **seek):
        try:
            coordinator.seek(**seek)
        except Exception:
            self._fseek_said("failed")
            raise
        logger.debug(f"sonos fseek: {outcome}")

    @staticmethod
    def _fseek_said(outcome):
        """A hold step that sent no seek says why, once; the journal is how a stuck hold gets found."""
        logger.info(f"sonos fseek: {outcome}")


def choose_player(name, make_jack, discover=soco_discover, **player_args):
    """(player, missing): a SonosPlayer for room `name`, else the jack player.

    `missing` is the room name that was not found, else None. The jack player is built
    only when needed, because building it stops pulseaudio.
    """
    if not name:
        return make_jack(), None
    found = _match_room(find_rooms(discover, want=name, deadline=PLAYER_SEARCH_SECONDS), name)
    if found:
        try:
            return SonosPlayer(found[1], **player_args), None
        except Exception as e:
            logger.error(f"Could not use Sonos room {found[0]}: {_describe(e)}")
    return make_jack(), name


def follow_play_state(cfg, playing, busy, now):
    """Bring the box's play state in line with what the room reports. True when it changed.

    Nothing is sent to the room. While a button or the menu is in use the box is left alone.
    """
    if busy:
        return False
    if playing:
        if cfg.PLAY_STATE == cfg.PLAYING:
            return False
        cfg.PLAY_STATE = cfg.PLAYING
        return True
    # Only a playing box becomes paused: ready, stopped and ended boxes are already not playing.
    if cfg.PLAY_STATE != cfg.PLAYING:
        return False
    cfg.PLAY_STATE = cfg.PAUSED
    cfg.PAUSED_AT = now
    return True


def jack_volume(loaded_state):
    """The volume to keep for the headphone jack: the saved number, else 100.0."""
    try:
        volume = loaded_state.get("VOLUME")
    except AttributeError:
        return 100.0
    if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(volume):
        return 100.0
    return volume


def state_to_save(current, player, volume):
    """`current` as it should be saved: on Sonos its VOLUME is the jack's, not the room's."""
    if isinstance(player, SonosPlayer):
        return dict(current, VOLUME=volume)
    return current
