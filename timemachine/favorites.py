"""
Favorites: the store on the card, the tapes built from a saved page, and what of a tape is copied.

Importing this module starts no thread and makes no folder.
"""
import copy
import functools
import hashlib
import json
import logging
import math
import os
import re
import shutil
import stat
import threading
import time
import urllib.parse
from typing import NamedTuple, Optional

from timemachine import Archivary

logger = logging.getLogger(__name__)

# A card holds one file per track: the first of these a track has.
COPY_FORMATS = (("VBR MP3", ".mp3"), ("MP3", ".mp3"), ("Ogg Vorbis", ".ogg"))
MAX_CANDIDATES = 5


class CopyFile(NamedTuple):
    """One file of a tape to put on the card."""

    url: str  # as on the tape's track, not percent-encoded; a phish.in page can give any scheme
    name: str  # the file's name at the source, untrusted: never part of a card path
    card: str  # its name in the show's folder
    size: Optional[int]  # bytes; None until the server says
    length: Optional[int]  # seconds; None when the page does not say


@functools.lru_cache(maxsize=None)
def _set_data():
    return Archivary.GDSetBreaks([])  # it holds every artist's rows, whatever list it is given


def read_page(kind, path):
    """The item page saved at `path` if tracks can be made from it, else None. `kind` is "gd" or "phishin"."""
    try:
        with open(path, "rb") as stream:
            page = json.load(stream)
    except (OSError, ValueError):
        return None
    if not isinstance(page, dict):
        return None
    if kind == "gd":
        return page if isinstance(page.get("files"), list) else None
    data = page.get("data")
    good = "total_pages" in page and isinstance(data, dict) and isinstance(data.get("tracks"), list)
    return page if good else None


def build_tape(kind, record, band, venue, dbpath, page_path=None):
    """A new tape of its own for a favorite, from what was saved; it makes no network call and reads no tracks.

    `kind` is "gd" or "phishin", `record` the id record (`tape.raw`), `dbpath` the root of the item cache.
    The page is taken from `page_path`, else from the item cache, and the tape then never writes that cache.
    With neither, `page` stays None and reading the tracks fetches and caches it like any tape's.
    """
    if kind == "gd":
        tape = Archivary.GDTape(dbpath, record, _set_data(), [band])
        tape.place = venue  # the line the list showed; a tape built alone has none
    elif kind == "phishin":
        tape = Archivary.PhishinTape(dbpath, record, None)
    else:
        raise ValueError(f"unknown tape kind: {kind}")
    for path in (page_path, tape.meta_path):
        if path is not None:
            tape.page = read_page(kind, path)
            if tape.page is not None:
                break
    return tape


def _seconds(value):
    """A file length from a page (seconds, or M:SS / H:MM:SS text) in whole seconds; None when unreadable."""
    parts = str(value).split(":")
    if len(parts) > 3:
        return None
    total = 0.0
    try:
        for part in parts:
            total = total * 60 + float(part)
    except ValueError:
        return None
    return int(total) if math.isfinite(total) and total >= 1 else None


def _source_name(url):
    name = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rsplit("/", 1)[-1])
    return name if os.path.splitext(name)[1] else name + ".mp3"


def _web_file(track):
    """`(file, extension)` of the copy of a track to keep, or None when it has none.

    A set break's file is inside the program's folder and is the only kind with a `path`.
    """
    for wanted, extension in COPY_FORMATS:
        for f in track.files:
            if f.get("format") == wanted and isinstance(f.get("url"), str) and f["url"] and not f.get("path"):
                return f, extension
    return None


def copy_plan(tape):
    """The files to copy, in track order, as a tuple of CopyFile. Empty for a stream-only tape.

    Reads the tape's tracks, so a tape with no page at hand fetches it.
    """
    if tape.stream_only():
        return ()
    phish = isinstance(tape, Archivary.PhishinTape)
    plan = []
    for track in tape.tracks():
        found = _web_file(track)
        if found is None:
            continue
        f, extension = found
        url = f["url"]
        plan.append(CopyFile(
            url,
            _source_name(url) if phish else f["name"],  # phish.in names a file after the song
            f"{len(plan) + 1:03d}{extension}",
            None if phish else f["size"],  # phish.in's "size" is a duration
            None if phish else _seconds(f.get("length")),
        ))
    return tuple(plan)


def offline_candidates(tape, date_tapes):
    """The tapes that could be copied in place of a stream-only `tape`, best first, at most MAX_CANDIDATES.

    `date_tapes` are the tapes of its date in the box's order. Empty when `tape` itself may be copied.
    """
    if not tape.stream_only():
        return ()
    found = {
        t.identifier: t  # a tape can be listed twice
        for t in date_tapes
        if t.artist == tape.artist and not t.stream_only() and t.raw is not None
    }
    return tuple(found.values())[:MAX_CANDIDATES]


# --- the store on the card -------------------------------------------------------------

INDEX = "index.json"
VERSION = 1
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}-[0-9a-f]{8}", re.ASCII)
_CARD = re.compile(r"\d{3,}\.(mp3|ogg)", re.ASCII)


def _log(doing, error):
    # The type only: the text of an error can hold a path, an address or a key.
    logger.warning("favorites: %s: %s", doing, type(error).__name__)


def delete_show_folder(shows, name):
    """Delete the show folder `name` of `shows`. True when nothing is left there.

    The only code that deletes a folder. It takes a folder name as the store makes them, never a path,
    and refuses a link or anything that does not resolve to a direct child of `shows`. Links inside
    the folder are removed, not followed. The caller must know that an index entry names the folder.
    """
    if not isinstance(name, str) or not _FOLDER.fullmatch(name):
        logger.warning("favorites: refused to delete a folder by a name the store does not make")
        return False
    path = os.path.join(shows, name)
    try:
        found = os.lstat(path)
        # Compared part by part: joining an absolute `name` to `shows` gives back the name itself.
        direct = os.path.split(os.path.realpath(path)) == (os.path.realpath(shows), name)
        if not stat.S_ISDIR(found.st_mode) or not direct:
            logger.warning("favorites: refused to delete a link or a file in the place of a show folder")
            return False
        shutil.rmtree(path)
    except FileNotFoundError:
        return not os.path.lexists(path)
    except OSError as error:
        _log("deleting a show folder", error)
        return False
    return True


def _write_atomic(path, value):
    """Write `value` as JSON so that `path` always holds a whole file, old or new."""
    part = path + ".part"
    try:
        with open(part, "w", encoding="utf-8") as stream:
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(part, path)
    finally:
        if os.path.lexists(part):
            os.remove(part)
    try:
        folder = os.open(os.path.dirname(path), os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)
    except OSError as error:  # the new file is already in place
        _log("syncing a folder", error)


class StoredFile(NamedTuple):
    """One file of a favorite's copy plan, as the index holds it."""

    url: str  # not percent-encoded; keys `tape.saved`
    name: str  # untrusted: never part of a card path
    card: str
    size: Optional[int]  # bytes; after the copy, the size the server gave
    length: Optional[int]  # seconds
    refused: bool = False  # not tried again until the next start
    done: bool = False  # copied whole; a file of this name alone proves nothing


class Entry(NamedTuple):
    """One favorite. A snapshot: the store replaces entries and never changes one.

    `files`, `offline` and `removed` stay as they were when it was handed out; `Store.current` gives the new ones.
    """

    band: str
    iso: str
    kind: str  # "gd" or "phishin"
    identifier: str  # of the saved tape
    folder: str  # its name in shows/
    record: dict  # id record of the saved tape; do not change it
    venue: str
    saved_at: float  # seconds since the epoch
    candidates: tuple = ()  # id records of the offline tapes, best first
    offline: Optional[int] = None  # which candidate is copied; None until the copier chooses
    files: Optional[tuple] = None  # StoredFile per planned file; None until planned, () when there is nothing to copy
    removed: bool = False

    @property
    def key(self):
        return (self.band, self.iso)

    @property
    def stream_only(self):
        return self.kind == "gd" and "stream_only" in (self.record.get("collection") or ())


class FavRow(NamedTuple):
    """One line of the Favorites list."""

    band: str
    iso: str
    venue: str
    state: str  # "saved", "waiting", "saving", "full" or "streams"
    pct: int  # 0 to 99 while saving, else 0


def _is_count(value):
    return value is None or (type(value) is int and value >= 0)


def _stored_file(data):
    f = StoredFile(**data)
    good = (
        isinstance(f.url, str)
        and isinstance(f.name, str)
        and isinstance(f.card, str)
        and _CARD.fullmatch(f.card)
        and _is_count(f.size)
        and _is_count(f.length)
        and type(f.refused) is bool
        and type(f.done) is bool
    )
    if not good:
        raise ValueError("file")
    return f


def _entry(data):
    """The Entry of one index object; raises ValueError or TypeError when it is not one."""
    entry = Entry(**data)
    files = None if entry.files is None else tuple(_stored_file(f) for f in entry.files)
    good = (
        isinstance(entry.band, str)
        and entry.band
        and isinstance(entry.iso, str)
        and _ISO.fullmatch(entry.iso)
        and entry.kind in ("gd", "phishin")
        and isinstance(entry.identifier, str)
        and entry.identifier
        and isinstance(entry.folder, str)
        and _FOLDER.fullmatch(entry.folder)
        and isinstance(entry.record, dict)
        and isinstance(entry.venue, str)
        and type(entry.saved_at) in (int, float)
        and isinstance(entry.candidates, list)
        and len(entry.candidates) <= MAX_CANDIDATES
        and all(isinstance(r, dict) for r in entry.candidates)
        and (entry.offline is None or (type(entry.offline) is int and 0 <= entry.offline < len(entry.candidates)))
        and type(entry.removed) is bool
    )
    if not good:
        raise ValueError("entry")
    return entry._replace(candidates=tuple(entry.candidates), files=files)


def _plain(item):
    """An item of the store as the index holds it; a bad entry is kept as it was read."""
    if not isinstance(item, Entry):
        return item
    files = None if item.files is None else [f._asdict() for f in item.files]
    return {**item._asdict(), "files": files}


class Store:
    """The favorites on the card, under `root`; `dbpath` is the root of the item cache.

    Every method is safe from any thread. One lock covers the entries and the files under `root`; no
    method uses the network or calls out while holding it. Nothing is read before `start`, and no folder
    is made before a save. A favorite's copy is its folder, so what is recorded about it applies to
    every entry that names the folder for the same tape.

    Files are deleted in two cases only: part files at `start`, and the folder of an entry marked
    removed, by `start` and `held`, once the mark is on the card.
    """

    def __init__(self, root, dbpath, clock=time.time):
        self.root = os.path.abspath(root)
        self.shows = os.path.join(self.root, "shows")
        self.dbpath = dbpath
        self._clock = clock
        self._lock = threading.Lock()
        self._items = []  # in the order saved: Entry, or a bad entry exactly as read
        self._writable = False  # False until start, and for a run whose index could not be read or set aside
        self._started = False
        self._unwritten = False  # the card's index is behind _items
        self._held = frozenset()
        self._full = set()  # folders that did not fit on the card
        self._skipped = {}  # folder: True when it can only stream; not tried again in this run
        self._partial = {}  # folder: bytes of the file being copied

    # --- start ---

    def start(self):
        """Read the index, delete part files and removed shows, and count the folders no entry names.

        Refusals of an earlier run are forgotten. Never raises.
        """
        with self._lock:
            if self._started:
                return
            self._started = True
            try:
                self._writable = self._read_index()
                if self._writable:
                    self._delete_parts()
                    self._purge()
                    self._log_unlisted()
            except Exception as error:
                _log("starting the store", error)

    def _read_index(self):
        """Fill _items; False when the index on the card must not be written in this run."""
        path = os.path.join(self.root, INDEX)
        try:
            with open(path, "rb") as stream:
                text = stream.read()
        except FileNotFoundError:
            return True
        except OSError as error:
            _log("reading the index", error)
            return False
        try:
            data = json.loads(text)
            if type(data["version"]) is not int or data["version"] != VERSION or not isinstance(data["entries"], list):
                raise ValueError("version")
        except Exception as error:
            _log("the index is broken", error)
            return self._set_aside(path)
        keys = set()
        for raw in data["entries"]:
            try:
                entry = _entry(raw)
                if not entry.removed:
                    if entry.key in keys:
                        raise ValueError("a second entry for one show")
                    keys.add(entry.key)
                files = None if entry.files is None else tuple(f._replace(refused=False) for f in entry.files)
                self._items.append(self._checked(entry._replace(files=files)))
            except Exception as error:
                _log("skipping an entry", error)
                self._items.append(raw)
        return True

    def _set_aside(self, path):
        number = 1
        while os.path.lexists(f"{path}.broken-{number}"):
            number += 1
        try:
            os.rename(path, f"{path}.broken-{number}")
        except OSError as error:
            _log("setting the index aside", error)
            return False
        return True

    def _folders(self):
        """The folders of shows/ that are not links."""
        try:
            with os.scandir(self.shows) as found:
                return [f.path for f in found if f.is_dir(follow_symlinks=False)]
        except FileNotFoundError:
            return []
        except OSError as error:
            _log("listing the shows", error)
            return []

    def _delete_parts(self):
        for folder in [self.root] + self._folders():
            try:
                with os.scandir(folder) as found:
                    parts = [f.path for f in found if f.name.endswith(".part") and not f.is_dir(follow_symlinks=False)]
                for part in parts:
                    os.remove(part)
            except FileNotFoundError:
                pass
            except OSError as error:
                _log("deleting a part file", error)

    def _named(self, but=None):
        """Every folder name an item other than `but` holds, bad entries included."""
        names = set()
        for item in self._items:
            if item is but:
                continue
            name = item.folder if isinstance(item, Entry) else item.get("folder") if isinstance(item, dict) else None
            if isinstance(name, str):
                names.add(name)
        return names

    def _log_unlisted(self):
        named = self._named()
        unlisted = sum(os.path.basename(f) not in named for f in self._folders())
        if unlisted:
            logger.info("favorites: %d folder%s on the card not in the list, kept", unlisted, "s" * (unlisted > 1))

    # --- reading ---

    def _live(self, band, iso):
        for item in self._items:
            if isinstance(item, Entry) and not item.removed and item.key == (band, iso):
                return item
        return None

    def _current(self, entry):
        live = self._live(entry.band, entry.iso)
        return live if live is not None and live.folder == entry.folder else None

    def find(self, band, iso):
        """The favorite of this show, or None."""
        with self._lock:
            return self._live(band, iso)

    def current(self, entry):
        """`entry` as it is now, or None once it was removed: a copy of it then stops."""
        with self._lock:
            return self._current(entry)

    def rows(self):
        """A tuple of FavRow, newest saved first. Reads no file."""
        with self._lock:
            live = [e for e in self._items if isinstance(e, Entry) and not e.removed]
            return tuple(self._row(e) for e in reversed(live))

    def _row(self, entry):
        files, pct = entry.files, 0
        if self._skipped.get(entry.folder) or files == () or (entry.stream_only and not entry.candidates):
            state = "streams"
        elif files and all(f.done for f in files):
            state = "saved"
        elif entry.folder in self._full:
            state = "full"
        else:
            done = [f for f in files or () if f.done]
            partial = self._partial.get(entry.folder, 0)
            if not done and not partial:
                state = "waiting"
            else:
                state = "saving"
                if all(f.size is not None for f in files):
                    share, total = sum(f.size for f in done) + partial, sum(f.size for f in files)
                else:
                    share, total = len(done), len(files)
                pct = min(99, share * 100 // max(1, total))
        return FavRow(entry.band, entry.iso, entry.venue, state, pct)

    def next_show(self):
        """The first favorite, in the order saved, that has something left to copy, or None."""
        with self._lock:
            for e in self._items:
                if not isinstance(e, Entry) or e.removed or e.folder in self._full or e.folder in self._skipped:
                    continue
                if e.stream_only and not e.candidates:
                    continue
                if e.files is None or any(not f.done and not f.refused for f in e.files):
                    return e
            return None

    # --- the card's files ---

    def _show_dir(self, name, make=False):
        """The path of a show's folder; None when a link or a file is in its place, or it cannot be made."""
        path = os.path.join(self.shows, name)
        try:
            if make:
                os.makedirs(self.shows, exist_ok=True)
                if not os.path.lexists(path):
                    os.mkdir(path)
            if os.path.lexists(path) and not stat.S_ISDIR(os.lstat(path).st_mode):
                logger.warning("favorites: a show folder is a link or a file, and is not used")
                return None
        except OSError as error:
            _log("making a show folder", error)
            return None
        return path

    def _on_card(self, folder, f):
        try:
            found = os.lstat(os.path.join(folder, f.card))
        except OSError:
            return False
        return stat.S_ISREG(found.st_mode) and found.st_size == f.size

    def _checked(self, entry):
        """`entry` with `done` only for the files that are on the card at their size."""
        if not entry.files:
            return entry
        folder = self._show_dir(entry.folder)
        files = tuple(f._replace(done=f.done and folder is not None and self._on_card(folder, f)) for f in entry.files)
        return entry._replace(files=files)

    def _latest(self, entry):
        """What the store holds now for the snapshot `entry`, removed or not; `entry` itself once dropped.

        Unlike `_current` it finds a removed show, which a player may still be reading.
        """
        for item in self._items:
            if (isinstance(item, Entry) and item.key == entry.key and item.folder == entry.folder
                    and item.identifier == entry.identifier):
                return item
        return entry

    def saved_files(self, entry):
        """{track address: absolute path} of the files of this favorite that are on the card now.

        An older snapshot of the entry does; what the store holds now is what counts.
        """
        with self._lock:
            entry = self._latest(entry)
            folder = self._show_dir(entry.folder)
            if folder is None:
                return {}
            return {
                f.url: os.path.join(folder, f.card) for f in entry.files or () if f.done and self._on_card(folder, f)
            }

    def fully_saved(self, entry):
        """True when every file of the plan is on the card now; an older snapshot of the entry does."""
        with self._lock:
            files = self._latest(entry).files
        return bool(files) and len(self.saved_files(entry)) == len({f.url for f in files})

    def page_path(self, entry, offline=False):
        """Where the page of the saved tape, or of the offline tape, is kept."""
        return os.path.join(self.shows, entry.folder, "offline.json" if offline else "page.json")

    def put_page(self, entry, page, offline=False):
        """Keep the item page of a favorite. False when it is removed or the card refuses."""
        with self._lock:
            return self._current(entry) is not None and self._put_page(entry, page, offline)

    def _put_page(self, entry, page, offline=False):
        if self._show_dir(entry.folder, make=True) is None:
            return False
        try:
            _write_atomic(self.page_path(entry, offline), page)
        except (OSError, TypeError, ValueError) as error:
            _log("writing a page", error)
            return False
        return True

    def tape_for(self, entry, offline=False):
        """A new tape of the favorite, saved or offline, built with no network call; None when it cannot be.

        `saved` is set on it when it is the tape that is copied and at least one of its files is on the card.
        An older snapshot of the entry does.
        """
        with self._lock:
            entry = self._latest(entry)
        if offline and entry.offline is None:
            return None
        record = entry.candidates[entry.offline] if offline else entry.record
        try:
            tape = build_tape(
                entry.kind, copy.deepcopy(record), entry.band, entry.venue, self.dbpath, self.page_path(entry, offline)
            )
        except Exception as error:
            _log("building a tape", error)
            return None
        if offline == (entry.offline is not None):
            tape.saved = self.saved_files(entry) or None
        return tape

    # --- the index ---

    def _write(self):
        """Put the index on the card; False when it could not be."""
        self._unwritten = True
        if not self._writable:
            return False
        try:
            os.makedirs(self.root, exist_ok=True)
            data = {"version": VERSION, "entries": [_plain(item) for item in self._items]}
            _write_atomic(os.path.join(self.root, INDEX), data)
        except (OSError, TypeError, ValueError) as error:
            _log("writing the index", error)
            return False
        self._unwritten = False
        return True

    # --- save and remove ---

    def save(self, tape, venue, candidates=()):
        """Make `tape` the favorite of its band and date; `venue` is the line the list shows.

        `candidates` are the tapes that can be copied for a stream-only tape (`offline_candidates`).
        Returns the entry: the one that is there already, unchanged, when the show is a favorite.
        Returns None, with nothing saved, when the tape cannot be saved or the index cannot be written.
        The item's cached page is copied when it is good; there is no network call.
        """
        try:
            kind = "phishin" if isinstance(tape, Archivary.PhishinTape) else "gd"
            if tape.raw is None or not _ISO.fullmatch(tape.date):
                return None
            band, iso, identifier = tape.artist, tape.date, str(tape.identifier)
            folder = f"{iso}-{hashlib.sha256(identifier.encode()).hexdigest()[:8]}"
            record = json.loads(json.dumps(tape.raw))
            others = tuple(json.loads(json.dumps(t.raw)) for t in candidates[:MAX_CANDIDATES])
            page = tape.page if tape.page is not None else read_page(kind, tape.meta_path)
            with self._lock:
                if not self._writable:
                    return None
                entry = self._live(band, iso)
                if entry is not None:
                    return entry
                before, unwritten = list(self._items), self._unwritten
                entry = Entry(band, iso, kind, identifier, folder, record, venue, self._clock(), others)
                entry = self._added(entry)
                if not self._write():
                    self._items, self._unwritten = before, unwritten
                    return None
                if page is not None:
                    self._put_page(entry, page)
                return entry
        except Exception as error:
            _log("saving a favorite", error)
            return None

    def _added(self, entry):
        """Append `entry`, taking over the copy the store already holds for that tape."""
        same = [
            e for e in self._items
            if isinstance(e, Entry) and e.folder == entry.folder and e.identifier == entry.identifier
        ]
        back = next((e for e in same if e.removed and e.key == entry.key), None)
        if back is not None:
            self._items.remove(back)
            entry = back._replace(removed=False, saved_at=entry.saved_at, venue=entry.venue,
                                  candidates=back.candidates if back.files else entry.candidates,
                                  offline=back.offline if back.files else None)
        elif same:
            entry = entry._replace(candidates=same[0].candidates, offline=same[0].offline, files=same[0].files)
        entry = self._checked(entry)
        self._items.append(entry)
        return entry

    def remove(self, band, iso):
        """Mark the favorite removed; False when there is none. Deletes nothing: call `held` after it."""
        with self._lock:
            entry = self._live(band, iso)
            if entry is None:
                return False
            self._items[self._items.index(entry)] = entry._replace(removed=True)
            self._write()
            return True

    def held(self, keys):
        """`keys` are the (band, iso) of every tape a player may still read, favorite or not.

        Deletes the removed shows that are not among them. Never raises.
        """
        with self._lock:
            try:
                self._held = frozenset(keys)
                if self._writable:
                    self._purge()
            except Exception as error:
                _log("deleting removed shows", error)

    def _purge(self):
        gone = [e for e in self._items if isinstance(e, Entry) and e.removed and e.key not in self._held]
        if not gone or (self._unwritten and not self._write()):
            return
        changed = False
        for entry in gone:
            if entry.folder not in self._named(but=entry):
                if not delete_show_folder(self.shows, entry.folder):
                    continue
                self._full.clear()  # there may be room again
                self._skipped.pop(entry.folder, None)
                self._partial.pop(entry.folder, None)
            self._items = [item for item in self._items if item is not entry]
            changed = True
        if changed:
            self._write()

    # --- what the copier records ---

    def _record(self, entry, change):
        """Give every entry of this copy the fields `change(the entry as it is now)`; None once removed."""
        live = self._current(entry)
        if live is None:
            return None
        fields = change(live)
        for i, item in enumerate(self._items):
            if isinstance(item, Entry) and item.folder == live.folder and item.identifier == live.identifier:
                self._items[i] = item._replace(**fields)
        self._write()
        return self._current(entry)

    def set_offline(self, entry, index):
        """Choose candidate `index` as the offline tape, which drops the plan of any other."""
        with self._lock:
            live = self._current(entry)
            if live is None or live.offline == index:
                return live
            if not 0 <= index < len(live.candidates):  # written as it is, the entry would read as bad
                raise IndexError("no such candidate")
            self._partial.pop(live.folder, None)
            # The candidates go along, as the index is only good for the list it was chosen from.
            return self._record(entry, lambda e: {"candidates": e.candidates, "offline": index, "files": None})

    def set_plan(self, entry, plan):
        """Record the files to copy (`copy_plan`). Empty: the show can only stream. None once removed."""
        files = tuple(_stored_file(dict(f._asdict())) for f in plan)
        with self._lock:
            return self._record(entry, lambda e: {"files": files})

    def part_path(self, entry, card):
        """Where to write the file `card` before `commit_file`; makes the folder. None once removed."""
        with self._lock:
            live = self._current(entry)
            if live is None or card not in [f.card for f in live.files or ()]:
                return None
            folder = self._show_dir(live.folder, make=True)
            return None if folder is None else os.path.join(folder, card + ".part")

    def progress(self, entry, copied):
        """`copied` is the bytes written so far of the file in progress."""
        with self._lock:
            self._partial[entry.folder] = copied

    def commit_file(self, entry, card, size):
        """Rename the whole, synced part file of `card`, of `size` bytes, into place and record it.

        False, with the part file left, once the show was removed. Raises OSError when the rename fails.
        """
        with self._lock:
            live = self._current(entry)
            folder = None if live is None else self._show_dir(live.folder)
            if folder is None or card not in [f.card for f in live.files or ()]:
                return False
            path = os.path.join(folder, card)
            os.replace(path + ".part", path)
            self._partial.pop(live.folder, None)
            self._record(entry, lambda e: {"files": tuple(
                f._replace(size=size, done=True) if f.card == card else f for f in e.files)})
            return True

    def refuse_file(self, entry, card):
        """Leave the file `card` alone until the next start."""
        with self._lock:
            self._partial.pop(entry.folder, None)
            self._record(entry, lambda e: {"files": tuple(
                f._replace(refused=True) if f.card == card else f for f in e.files)})

    def set_full(self, entry):
        """The show does not fit: passed over until a removed show's files go, or the next start."""
        with self._lock:
            self._partial.pop(entry.folder, None)
            self._full.add(entry.folder)

    def skip(self, entry, streams=False):
        """Pass the show over until the next start; `streams`: there is no tape of it that can be copied."""
        with self._lock:
            self._partial.pop(entry.folder, None)
            self._skipped[entry.folder] = streams
