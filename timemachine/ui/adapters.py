"""Glue between the gizz UI app and the classic pieces it reuses: the archive, the players, the saved state.

This is one of the two `ui` modules allowed to import outside `timemachine.ui` (the other is `app.py`). It never
imports `controls` or `livemusic`: both build hardware at import. `DateModel` therefore repeats the date logic of
`controls.date_knob_reader`, and a parity test keeps the two in step.
"""

import bisect
import concurrent.futures
import datetime
import json
import logging
import os
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field

from timemachine import config  # noqa: F401  (config before utils, as everywhere)
from timemachine import sonos

logger = logging.getLogger(__name__)

MAX_DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]  # February has 29, as on the classic knobs


# ---------------------------------------------------------------- archive snapshot and date logic


@dataclass(frozen=True)
class Snapshot:
    """What the Dial needs from the archive, copied out under `archive_lock` so no later read needs the lock."""

    dates: tuple = ()  # sorted ISO dates that have a show
    artists: dict = field(default_factory=dict)  # date -> its artists, de-duplicated, in tape order
    tapes: dict = field(default_factory=dict)  # date -> number of tapes
    years: tuple = ()  # years that have a show
    band_tapes: dict = field(default_factory=dict)  # date -> {artist: tapes of that artist}
    # (date, artist) whose first tape, the one Select starts, has no record to save it from (Plex and local
    # tapes). Last, so older callers fit.
    unsavable: frozenset = frozenset()

    @classmethod
    def of(cls, archive):
        dates = tuple(archive.dates)
        artists = {d: tuple(dict.fromkeys(t.artist for t in archive.tape_dates[d])) for d in dates}
        tapes = {d: len(archive.tape_dates[d]) for d in dates}
        band_tapes, unsavable = {}, set()
        for d in dates:
            per_band = band_tapes[d] = {}
            for t in archive.tape_dates[d]:
                if t.artist not in per_band and getattr(t, "raw", t) is None:
                    unsavable.add((d, t.artist))
                per_band[t.artist] = per_band.get(t.artist, 0) + 1
        return cls(dates, artists, tapes, tuple(archive.year_list()), band_tapes, frozenset(unsavable))

    def show_days(self, year, month):
        """Days of this month that have a show, for the Dial's dots."""
        prefix = f"{year:04d}-{month:02d}-"
        return {int(d[8:10]) for d in self.dates if d.startswith(prefix)}

    def year_counts(self):
        counts = {}
        for d in self.dates:
            counts[int(d[:4])] = counts.get(int(d[:4]), 0) + 1
        return counts

    def show_counts(self):
        """`{year: shows}`: a date with two bands is two shows, which `year_counts` (dates) does not say."""
        counts = {}
        for d in self.dates:
            counts[int(d[:4])] = counts.get(int(d[:4]), 0) + len(self.artists[d])
        return counts

    def bands(self):
        """How many different bands the snapshot holds."""
        return len({a for names in self.artists.values() for a in names})

    def shows_on(self, month, day):
        """`(iso, shownum, artist)` for every show on this month and day of any year, oldest first. `shownum` is the
        artist's index on its date, the number `DateModel.set_date` takes. A 29 February exists only in leap years."""
        suffix = f"-{month:02d}-{day:02d}"
        return tuple((d, i, a) for d in self.dates if d.endswith(suffix) for i, a in enumerate(self.artists[d]))

    def next_show(self, artist, iso):
        """`(iso, shownum)` of the first date after `iso` that has `artist`, or None past the last (no wrap)."""
        for d in self.dates[bisect.bisect_right(self.dates, iso):]:
            if artist in self.artists[d]:
                return d, self.artists[d].index(artist)
        return None


class DateModel:
    """The date the three knobs dial, with the classic rules: clamp at the ends (no wrap) and land only on shows.

    `turn` moves one part by detents, as `TMB.twist_knob` does with its thresholds and then `update()`.
    """

    def __init__(self, snapshot):
        self.snap = snapshot
        self.dates = snapshot.dates
        self.first_year, self.last_year = self._year_range(snapshot)
        self.shownum = 0
        self.date = None
        self.m, self.d, self.y = 1, 1, 0  # y counts from first_year
        self._update()

    @staticmethod
    def _year_range(snapshot):
        first = min(snapshot.years) if snapshot.years else 1965
        return first, max(snapshot.years) if snapshot.years else first

    def replace_snapshot(self, snapshot):
        """Follow a rebuilt snapshot: `y` counts from `first_year`, so it moves with the year range to keep the date."""
        year = self.date.year
        self.snap, self.dates = snapshot, snapshot.dates
        self.first_year, self.last_year = self._year_range(snapshot)
        self.y = min(max(year - self.first_year, 0), self.last_year - self.first_year)
        self._update()
        self.shownum = min(self.shownum, max(0, len(self.shows_available()) - 1))

    def fmtdate(self):
        return self.date.strftime("%Y-%m-%d")

    def shows_available(self):
        return list(self.snap.artists.get(self.fmtdate(), ()))

    def tape_available(self):
        return bool(self.shows_available())

    def turn(self, part, steps):
        """`part` is "y", "m" or "d". Month and day clamp to 1..12 and 1..31; the year steps over show-years. Then the
        date is settled."""
        if part == "m":
            self.m = min(max(self.m + steps, 1), 12)
        elif part == "d":
            self.d = min(max(self.d + steps, 1), 31)
        elif part == "y":
            year = self._show_year(steps)
            if year is None:
                return  # no show-year left that way: the date and the show stay
            self.y = year - self.first_year
        else:
            raise ValueError(part)
        previous = self.date
        self.shownum = 0
        self._update()
        self._skip_empty_dates(previous)

    def _show_year(self, steps):
        """The show-year `steps` detents away, or the last one that way when fewer are left; None when none is.
        An empty current year counts as between show-years, so the next one in the direction turned is one step."""
        years = sorted(self.snap.years)
        here = self.date.year
        if steps > 0:
            first = bisect.bisect_right(years, here)
            return years[min(first + steps - 1, len(years) - 1)] if first < len(years) else None
        last = bisect.bisect_left(years, here) - 1
        return years[max(last + steps + 1, 0)] if last >= 0 else None

    def set_date(self, date, shownum=0):
        self.m, self.d, self.y = date.month, date.day, date.year - self.first_year
        self._update()
        self.shownum = divmod(shownum, max(1, len(self.shows_available())))[1]

    def next_date(self):
        """The next show date after this one; past the last it wraps to the first."""
        i = bisect.bisect(self.dates, self.fmtdate())
        for d in self.dates[i:] + self.dates[:i]:
            return datetime.date.fromisoformat(d)
        return self.date

    def next_show(self):
        """(date, shownum): the next artist on this date, else the next show date."""
        if self.shownum < len(self.shows_available()) - 1:
            return (self.date, self.shownum + 1)
        return (self.next_date(), 0)

    def _update(self):
        if self.d > MAX_DAYS[self.m - 1]:
            self.d = MAX_DAYS[self.m - 1]
        year = self.y + self.first_year
        try:
            self.date = datetime.date(year, self.m, self.d)
        except ValueError:  # 29 February in a common year
            self.d -= 1
            self.date = datetime.date(year, self.m, self.d)

    def _skip_empty_dates(self, previous):
        """Land only on dates that have a show; the part turned is told from what changed."""
        if previous is None or self.date == previous or self.fmtdate() in self.snap.artists:
            return
        dates = self.dates
        current = self.fmtdate()
        forward = self.date > previous
        y, m = self.date.year, self.date.month

        def between(lo, hi):
            return dates[bisect.bisect_left(dates, lo) : bisect.bisect(dates, hi)]

        stay = previous.strftime("%Y-%m-%d")
        target = None
        if (previous.year, previous.month) == (y, m):  # day knob
            month = between(f"{y}-{m:02d}-01", f"{y}-{m:02d}-31")
            later = [d for d in month if d > current]
            earlier = [d for d in month if d < current]
            target = ((later[:1] if forward else earlier[-1:]) or [stay])[0]
        elif previous.year == y:  # month knob
            if forward:
                later = between(f"{y}-{m:02d}-01", f"{y}-12-31")
                target = later[0] if later else stay
            else:
                earlier = between(f"{y}-01-01", f"{y}-{m:02d}-31")
                target = earlier[-1] if earlier else stay
        else:  # year knob
            year = between(f"{y}-01-01", f"{y}-12-31")
            if year:
                later = [d for d in year if d >= f"{y}-{m:02d}-01"]
                target = later[0] if later else year[-1]
        if target is None:
            return
        self.m, self.d = int(target[5:7]), int(target[8:10])
        self._update()


# ---------------------------------------------------------------- archive


class ArchiveAdapter:
    """Reads of the archive the app needs. Callers hold `archive_lock` around each call (the loader and ui-player)."""

    def __init__(self, archive):
        self.archive = archive

    def tapes(self, date):
        """The tapes of this date, best first."""
        return list(self.archive.tape_dates.get(date, ()))

    def venue(self, date):
        try:
            tape = self.archive.best_tape(date, resort=False)
            return tape.venue() if tape else ""
        except Exception as e:
            logger.debug("venue read failed: %s", type(e).__name__)
            return ""


# ---------------------------------------------------------------- players


PLAY_WAIT = 10.0  # seconds the jack gets for each wait on mpv; a play from the `null` device waits twice


class PlayerAdapter:
    """One face for the jack player and the Sonos player. Calls can block (the jack's waits are cut at `PLAY_WAIT`
    each), so only `ui-player` makes them."""

    def __init__(self, player):
        self.player = player
        if not self.is_sonos:
            self._limit_waits(player)

    @staticmethod
    def _limit_waits(player):
        """GDPlayer's `seek_to` and `reset_audio_device` wait on mpv with no limit. They call `self.wait_for_property`,
        so a bounded one on the instance (never a plain assignment: python-mpv would set an mpv property) cuts every
        wait without a change to GD.py. A wait that runs out is logged and reads False."""
        if not hasattr(type(player), "wait_for_property") or "wait_for_property" in vars(player):
            return  # nothing to cut, or a first adapter already did

        def bounded(*args, **kwargs):
            # name, cond, level_sensitive, timeout: the limit may come by position or by name
            args = list(args)
            by_position = len(args) > 3
            limit = args[3] if by_position else kwargs.get("timeout")
            if limit is None:
                limit = PLAY_WAIT
            if by_position:
                args[3] = limit
            else:
                kwargs["timeout"] = limit
            try:
                type(player).wait_for_property(player, *args, **kwargs)
            except (TimeoutError, concurrent.futures.TimeoutError):
                logger.warning("wait for %s ran out after %ss", args[0] if args else "a property", limit)
                return False
            return True

        object.__setattr__(player, "wait_for_property", bounded)

    @property
    def is_sonos(self):
        return isinstance(self.player, sonos.SonosPlayer)

    def insert_tape(self, tape):
        self.player.insert_tape(tape)

    def lossless(self):
        """True when the room was given FLAC for every track of the show it has loaded. The jack never counts: it plays
        what the options allow, which says nothing of the files it got."""
        if not self.is_sonos:
            return False
        urls = getattr(getattr(self.player, "_show", None), "urls", None) or ()
        return bool(urls) and all(sonos._mime_type(u) == sonos.MIME_TYPES[".flac"] for u in urls)

    def play(self):
        """True when the sound plays; False when the jack was not playing after `PLAY_WAIT`. After the end mpv is idle
        and ignores an unpause, so the jack goes back to track 1 first."""
        if self.is_sonos:
            self.player.play()
            return True
        if self.at_end():
            self.player._set_property("playlist-pos", 0)
        self.player.play(wait=False)
        if not hasattr(type(self.player), "wait_for_property"):
            return True
        if self.player.wait_for_property("core-idle", lambda idle: not idle):
            return True
        logger.warning("the jack was not playing after %ss", PLAY_WAIT)
        return False

    def pause(self):
        self.player.pause()

    def stop(self):
        self.player.stop()

    def jump_to(self, index):
        """Track `index` (clamped) from 0:00. Nothing after the end: mpv would start the show over. On the jack a new
        track needs only `playlist-pos`: mpv starts it at 0:00 and keeps `pause`, so GDPlayer's 5 s wait, seek and
        play (which hold `ui-player` per skip) are left out."""
        if self.at_end():
            return
        if self.is_sonos:
            self.player.jump_to(index)
            return
        last = len(self.player.playlist) - 1
        if last < 0:
            return
        index = max(0, min(index, last))
        if index == self._prop("playlist-pos"):
            self.player.seek(0.0, reference="absolute")
        else:
            self.player._set_property("playlist-pos", index)

    def set_track(self, index):
        """The jack: make `index` the entry of the playlist; True when that had to be written. mpv keeps `pause`."""
        if self._prop("playlist-pos") == index:
            return False
        self.player._set_property("playlist-pos", index)
        return True

    def open_length(self, index):
        """The jack: the length of track `index` once mpv has it open, else None. `playlist-pos` names a new entry
        while the file before is still open, and `duration` is that of the open file: so `playlist-playing-pos` is
        read first and the length after it, never the other way round."""
        if self._prop("playlist-playing-pos") != index:
            return None
        duration = self._prop("duration")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            return None
        return duration

    def volume(self):
        return self._prop("volume")

    def track_index(self):
        return self._prop("playlist-pos")

    def at_end(self):
        """True when the jack's show has ended: mpv is idle and reports a position below 0. A Sonos room never is."""
        if self.is_sonos:
            return False
        index = self.track_index()
        return isinstance(index, int) and index < 0

    def audio_device(self):
        return self._prop("audio-device")

    def progress(self):
        """(position_s, duration_s, read_at), each number None when unknown. `read_at` is a monotonic time."""
        own = getattr(self.player, "progress", None)
        if own is not None:
            return own()
        return self._prop("time-pos"), self._prop("duration"), time.monotonic()

    def _prop(self, name):
        try:
            return self.player.get_prop(name)
        except Exception as e:
            logger.debug("player property %s unread: %s", name, type(e).__name__)
            return None


class OwnedLock:
    """Wraps a lock so `release()` only counts for the thread whose `acquire()` succeeded.

    The updater releases in a `finally` even after its timed-out acquire; on a plain lock that would free another
    thread's hold.
    """

    def __init__(self, lock):
        self._lock = lock
        self._mine = threading.local()

    def acquire(self, blocking=True, timeout=-1):
        got = self._lock.acquire(blocking, timeout)
        self._mine.held = got
        return got

    def release(self):
        if getattr(self._mine, "held", False):
            self._mine.held = False
            self._lock.release()

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *exc):
        self.release()


class UpdaterState:
    """The two things `Archivary_Updater` reads from `controls.state`, without its writes to `config`."""

    def __init__(self, archive, play_state):
        self.date_reader = type("DateReader", (), {"archive": archive})()
        self._play_state = play_state  # a callable returning a config.PLAY_STATE number

    def get_current(self):
        return {"PLAY_STATE": self._play_state()}


# ---------------------------------------------------------------- network and saved state


def get_ip(run=subprocess.check_output):
    """The box's first address, as the classic `hostname -I`; raises when there is none."""
    out = run("hostname -I", shell=True)
    return out.decode().split(" ")[0]


NO_WIFI = "Not connected"
READ_LIMIT = 5  # seconds a child process of an Info reader may run


class InfoReaders:
    """The four values of the Info screen. Each method blocks, returns text and may raise: the app runs them on
    `ui-menu`, each with a time limit, and shows "unknown" for one that raises or never answers. The values are
    returned and never logged (they are the room's Wi-Fi name, its address and its MAC).

    `package` is the folder with `.latest_tag`; `mac_path` is the card's address file."""

    def __init__(self, get_ip, run=subprocess.run, package=None, mac_path="/sys/class/net/wlan0/address"):
        self._get_ip, self._run, self._mac_path = get_ip, run, mac_path
        self._package = package or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def wifi(self):
        """The name of the network from `iwgetid -r`; "Not connected" when it prints nothing, fails or is missing."""
        try:
            done = self._run(["iwgetid", "-r"], capture_output=True, text=True, timeout=READ_LIMIT, check=False)
        except OSError:
            return NO_WIFI
        return (done.stdout or "").strip() or NO_WIFI if done.returncode == 0 else NO_WIFI

    def ip(self):
        found = (self._get_ip() or "").strip()
        if not found:
            raise ValueError("no address")
        return found

    def version(self):
        """`gizzstream <.latest_tag> (<short SHA>)`. The tag file is read as it is; a SHA that cannot be read is
        "unknown" inside the brackets, a tag that cannot be read fails the whole read."""
        with open(os.path.join(self._package, ".latest_tag"), encoding="utf-8") as f:
            tag = f.readline().strip()
        if not tag:
            raise ValueError("no tag")
        try:
            done = self._run(["git", "rev-parse", "--short", "HEAD"], cwd=self._package, capture_output=True,
                             text=True, timeout=READ_LIMIT, check=False)
            sha = (done.stdout or "").strip() if done.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            sha = ""
        return f"gizzstream {tag} ({sha or 'unknown'})"

    def mac(self):
        with open(self._mac_path, encoding="utf-8") as f:
            found = f.read().strip()
        if not found:
            raise ValueError("no address")
        return found


def _state_path():
    return os.path.join(config.DB_PATH, "etree_state.json")


def _to_date(value):
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


@dataclass(frozen=True)
class SavedState:
    date: datetime.date | None = None  # the show the box was on
    volume: float | None = None
    jack_volume: float = 100.0
    track_num: int | None = None
    tape_id: str = ""


def load_saved_state(path=None):
    """What the classic `etree_state.json` holds, or an empty `SavedState` when it is missing or unreadable.

    Nothing starts playing from it.
    """
    path = path or _state_path()
    try:
        with open(path) as f:
            loaded = json.load(f)
        if not isinstance(loaded, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as e:
        logger.warning("saved state not read: %s", type(e).__name__)
        return SavedState()
    volume = loaded.get("VOLUME")
    track = loaded.get("TRACK_NUM")
    return SavedState(
        date=_to_date(loaded.get("DATE")) or _to_date(loaded.get("DATE_READER")),
        volume=volume if isinstance(volume, (int, float)) and not isinstance(volume, bool) else None,
        jack_volume=sonos.jack_volume(loaded),
        track_num=track if isinstance(track, int) and not isinstance(track, bool) else None,
        tape_id=str(loaded.get("TAPE_ID") or ""),
    )


# ui-player (`save_state`) and ui-menu (`save_volume`) both write the state file; this keeps one read-modify-write
# from landing between the other's read and replace.
STATE_LOCK = threading.Lock()


def _write_state(text, path):
    """Temp file in the same folder, flushed to disk before the rename, so a power cut keeps the last content
    instead of an empty file. A missing folder raises. The caller holds `STATE_LOCK`."""
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".state-")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def save_state(current, player, jack_volume, path=None):
    """Writes `current` in the classic format; on Sonos VOLUME is the jack's, not the room's.

    A missing folder still raises."""
    path = path or _state_path()
    text = json.dumps(sonos.state_to_save(current, player, jack_volume), indent=1, default=str)
    with STATE_LOCK:
        _write_state(text, path)


def save_volume(level, path=None):
    """Sets `VOLUME` in the state file and keeps every other key, also when no show has been played.

    A missing file or one that is not a JSON object starts from `{}`; any other read error writes nothing, since
    the file may be good. A failed write raises; the caller logs."""
    path = path or _state_path()
    with STATE_LOCK:
        try:
            with open(path) as f:
                state = json.load(f)
            if not isinstance(state, dict):
                state = {}
        except (FileNotFoundError, ValueError):
            state = {}
        except OSError as e:
            logger.warning("volume not saved, state file unreadable: %s", type(e).__name__)
            return
        state["VOLUME"] = level
        _write_state(json.dumps(state, indent=1, default=str), path)
