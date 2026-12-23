"""
Favorites: the store on the card, the tapes built from a saved page, the thread that copies them,
and the check of archive.org and the file server that stands in for it in a room.

Importing this module starts no thread and makes no folder.
"""
import contextlib
import copy
import errno
import functools
import hashlib
import http.client
import ipaddress
import json
import logging
import math
import os
import re
import secrets
import shutil
import socket
import socketserver
import ssl
import stat
import sys
import threading
import time
import urllib.parse
from typing import NamedTuple, Optional

import requests

from timemachine import Archivary, showdata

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
    return page if _good_page(kind, page) else None


def _good_page(kind, page):
    if not isinstance(page, dict):
        return False
    if kind == "gd":
        return isinstance(page.get("files"), list)
    data = page.get("data")
    return "total_pages" in page and isinstance(data, dict) and isinstance(data.get("tracks"), list)


def list_venue(tape):
    """`tape.venue()` for a save, which must not wait for the network."""
    # With no set data and no `place`, venue() of an archive.org tape reads the cached page, and fetches it
    # with no time-out when that page is corrupt.
    if (isinstance(tape, Archivary.GDTape) and not tape.meta_loaded and tape.set_data.n_sets == 0
            and read_page("gd", tape.meta_path) is None):
        return tape.place
    return tape.venue()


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
    try:
        path = urllib.parse.urlsplit(url).path
    except ValueError:  # one bad address must not cost the show its plan; the copier refuses the file
        path = url
    name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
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
    def copied(self):
        """The identifier of the tape that is copied: the offline tape once one is chosen, else the saved tape."""
        return self.identifier if self.offline is None else str(self.candidates[self.offline]["identifier"])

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

    def card_files(self, entry):
        """((StoredFile, absolute path), ...) of the files of this favorite that are on the card now, in track order.

        An older snapshot of the entry does; what the store holds now is what counts.
        """
        with self._lock:
            entry = self._latest(entry)
            folder = self._show_dir(entry.folder)
            if folder is None:
                return ()
            return tuple(
                (f, os.path.join(folder, f.card)) for f in entry.files or () if f.done and self._on_card(folder, f)
            )

    def saved_files(self, entry):
        """{track address: absolute path} of `card_files`."""
        return {f.url: path for f, path in self.card_files(entry)}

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

# --- the copier ------------------------------------------------------------------------

CHUNK = 64 * 1024
CARD_RESERVE = 2_000_000_000  # bytes of the card that copying leaves free
FIRST_WAIT, LONGEST_WAIT = 5, 600  # seconds between tries, doubling
CONNECT_TIMEOUT, READ_TIMEOUT = 10, 30  # seconds; the second is per read, not for a whole file
MAX_REDIRECTS = 5
MAX_PAGE = 32 * 1024 * 1024  # bytes of an item page, which is held in memory
WRONG_LENGTHS = 3  # of one file, before it is left alone
REPORT_EVERY = 1.0  # seconds between messages that only move a percentage
NICE = 10
REDIRECTS = (301, 302, 303, 307, 308)
TRY_LATER = (408, 425, 429)  # and any 5xx


class _Stopped(Exception):
    pass


class _Lost(Exception):
    """No answer for now: the same request is worth making again."""


class _Refused(Exception):
    """An answer, or an address, that will be no better until the next start."""


class _WrongLength(Exception):
    pass


class _Full(Exception):
    pass


def _lower_priority():
    """Of the calling thread only. Linux keeps a nice value per thread; elsewhere it is the whole program's."""
    if sys.platform.startswith("linux"):
        try:
            os.nice(NICE)
        except OSError as error:
            _log("lowering the priority", error)


def _content_length(response):
    """The length the server declared, in bytes, or None. A chunked body has none."""
    value = response.getheader("Content-Length", "")
    return int(value) if not response.chunked and value.isascii() and value.isdigit() else None


class Copier:
    """Copies the favorites of `store` to the card, one file at a time, on one thread.

    `post` takes `("favorites", rows)` and is called from that thread. Only addresses with `scheme`, and
    with `host` when one is given, are requested. `archive` and `phish` are the origins of the two sites.
    `clock` is in seconds, `free()` is the card's free bytes, and `wait(seconds)` returns after that time
    (None: no limit) or as soon as `wake` or `stop` is called.
    """

    def __init__(self, store, post, *, scheme="https", host=None, archive="https://archive.org",
                 phish="https://phish.in", clock=time.monotonic, wait=None, free=None):
        self.store = store
        self._post = post
        self._scheme, self._host = scheme, host
        self._archive, self._phish = archive, phish
        self._clock = clock
        self._wake = threading.Event()
        self._wait = self._wake.wait if wait is None else wait
        self._free = (lambda: shutil.disk_usage(store.root).free) if free is None else free
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()  # covers _socket, which `stop` shuts from another thread
        self._socket = None
        self._tls = None
        self._delay = FIRST_WAIT
        self._wrong = {}  # (folder, card): wrong lengths seen
        self._rows, self._states, self._reported = (), [], -math.inf

    # --- the thread ---

    def start(self):
        if self._thread is None and not self._stop.is_set():
            self._thread = threading.Thread(target=self._main, name="fav-copier", daemon=True)
            self._thread.start()

    def _main(self):
        _lower_priority()
        self.run()

    def wake(self):
        """Look at the store again now: call it after a save, a remove and `Store.held`."""
        self._wake.set()

    def stop(self, timeout=2.0):
        """End the thread, waiting at most `timeout` seconds. A connection still being made is not cut short."""
        self._stop.set()
        with self._lock:
            if self._socket is not None:
                # Closing does not wake a thread blocked in a read; shutting down does. The plain socket's
                # method, as an SSL socket's own also drops the state that the reading thread is using.
                with contextlib.suppress(OSError):
                    socket.socket.shutdown(self._socket, socket.SHUT_RDWR)
        self._wake.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout)

    def run(self):
        """The thread's loop; returns after `stop`."""
        while not self._stop.is_set():
            self._wake.clear()
            entry = None
            try:
                self._report()
                entry = self.store.next_show()
                if entry is None:
                    self._pause(None)
                elif entry.files is None or (entry.stream_only and entry.offline is None):
                    self._plan(entry)
                else:
                    self._copy(entry, next(f for f in entry.files if not f.done and not f.refused))
            except _Stopped:
                break
            except _Lost as error:
                _log("no answer, trying again", error.__cause__ or error)
                self._back_off()
            except _Full:
                if self.store.current(entry) is not None:
                    self.store.set_full(entry)
            except Exception as error:
                if self._stop.is_set():
                    break
                try:
                    current = entry is not None and self.store.current(entry) is not None
                    if isinstance(error, OSError) and error.errno == errno.ENOSPC and current:
                        self.store.set_full(entry)
                        continue
                    _log("copying a show", error)
                    if current:
                        self.store.skip(entry)
                except Exception as second:
                    _log("passing a show over", second)
                self._pause(FIRST_WAIT)  # whatever failed must not spin

    def _pause(self, seconds):
        if not self._stop.is_set():
            self._wait(seconds)

    def _back_off(self):
        self._pause(self._delay)
        self._delay = min(self._delay * 2, LONGEST_WAIT)

    def _check_stop(self):
        if self._stop.is_set():
            raise _Stopped()

    def _report(self):
        rows = self.store.rows()
        if rows == self._rows:
            return
        now = self._clock()
        states = [(r.band, r.iso, r.state) for r in rows]
        if states == self._states and now - self._reported < REPORT_EVERY:
            return
        self._rows, self._states, self._reported = rows, states, now
        self._post(("favorites", rows))

    # --- what to copy ---

    def _tape(self, entry, record, offline=False):
        """A tape of the copier's own with its page at hand, so that reading its tracks uses no network."""
        saved_page = None if offline else self.store.page_path(entry)
        tape = build_tape(
            entry.kind, copy.deepcopy(record), entry.band, entry.venue, self.store.dbpath, saved_page
        )
        if tape.page is None:
            tape.page = self._fetch_page(entry.kind, tape)
        return tape

    def _keep_saved_page(self, entry):
        """The saved tape, its page now in the show's folder."""
        tape = self._tape(entry, entry.record)
        if read_page(entry.kind, self.store.page_path(entry)) is None:
            self.store.put_page(entry, tape.page)  # before the tracks are read, which changes the page
        return tape

    def _plan(self, entry):
        if not entry.stream_only:
            try:
                tape = self._keep_saved_page(entry)
            except _Refused as error:
                _log("a page was refused", error)
                if self.store.current(entry) is not None:  # or saving it again would find it passed over
                    self.store.skip(entry)
                return
            self.store.set_plan(entry, copy_plan(tape))
            return
        with contextlib.suppress(_Refused):  # the offline tape can be copied without it
            self._keep_saved_page(entry)
        for index, record in enumerate(entry.candidates):
            try:
                tape = self._tape(entry, record, offline=True)
                page = copy.deepcopy(tape.page)
                plan = copy_plan(tape)
            except (_Lost, _Stopped):
                raise
            except Exception as error:
                _log("passing over an offline tape", error)
                continue
            if plan:
                # The page goes first: a chosen tape must never sit beside another tape's page.
                self.store.put_page(entry, page, offline=True)
                if self.store.set_offline(entry, index) is not None:
                    self.store.set_plan(entry, plan)
                return
        if self.store.current(entry) is not None:
            self.store.skip(entry, streams=True)

    # --- one file ---

    def _copy(self, entry, f):
        self._room(entry.files)
        url = f.url
        if entry.kind == "gd":
            item, name = urllib.parse.quote(entry.copied, safe=""), urllib.parse.quote(f.name)
            url = f"{self._archive}/download/{item}/{name}"
        key = (entry.folder, f.card)
        try:
            size = self._download(entry, f, url)
        except _Refused as error:
            _log("a file was refused", error)
            self.store.refuse_file(entry, f.card)
            return
        except _WrongLength as error:
            self._wrong[key] = self._wrong.get(key, 0) + 1
            _log("a file came at the wrong length", error)
            if self._wrong[key] < WRONG_LENGTHS:
                self._back_off()
            else:
                del self._wrong[key]
                self.store.refuse_file(entry, f.card)
            return
        if size is not None and self.store.commit_file(entry, f.card, size):
            self._delay = FIRST_WAIT
            self._wrong.pop(key, None)

    def _room(self, files, card=None, size=None):
        """Raise _Full unless what is still to come of `files` leaves the reserve; `size` is that of `card`."""
        to_come = sum((size if f.card == card else f.size) or 0 for f in files if not f.done and not f.refused)
        if self._free() - to_come < CARD_RESERVE:
            raise _Full()

    def _download(self, entry, f, url):
        """Write `url` to the part file of `f`, whole and synced; its size, or None once the show is removed."""
        with self._get(url, {}) as response:
            declared = _content_length(response)
            if not declared:
                raise _WrongLength()
            self._room(entry.files, f.card, declared)
            path = self.store.part_path(entry, f.card)
            if path is None:
                if self.store.current(entry) is not None:
                    raise OSError("no folder for the show")
                return None
            written = 0
            with open(path, "wb") as out:
                while written <= declared:
                    piece = self._read(response)
                    if not piece:
                        break
                    if self.store.current(entry) is None:
                        return None
                    out.write(piece)
                    written += len(piece)
                    self.store.progress(entry, written)
                    # The first piece turns "waiting" into "saving".
                    if written == len(piece) or self._clock() - self._reported >= REPORT_EVERY:
                        self._report()
                if written != declared:
                    raise _WrongLength()
                out.flush()
                os.fsync(out.fileno())
        return declared

    # --- requests ---

    def _fetch_page(self, kind, tape):
        if kind == "gd":
            url, headers = f"{self._archive}/metadata/{urllib.parse.quote(tape.identifier, safe='')}", {}
        else:
            url, headers = f"{self._phish}/api/v1/shows/{urllib.parse.quote(tape.date, safe='')}", tape.headers
        body = bytearray()
        with self._get(url, headers) as response:
            declared = _content_length(response)
            while True:
                piece = self._read(response)
                if not piece:
                    break
                body += piece
                if len(body) > MAX_PAGE:
                    raise _Refused()
        if declared is not None and len(body) < declared:
            raise _Lost()
        try:
            page = json.loads(body)
        except ValueError:
            raise _Refused() from None
        if not _good_page(kind, page):
            raise _Refused()
        self._delay = FIRST_WAIT
        return page

    @contextlib.contextmanager
    def _get(self, url, headers):
        """The 200 response for `url`. Every address is checked before it is opened, redirects included.

        `headers` can hold a key, so they go only to the server of the first address.
        """
        first = None
        for _ in range(MAX_REDIRECTS + 1):
            parts = self._parts(url)
            first = first or parts.netloc
            connection, response = self._connection(parts), None
            try:
                response = self._send(connection, parts, headers if parts.netloc == first else {})
                if response.status == 200:
                    yield response
                    return
                if response.status in TRY_LATER or response.status >= 500:
                    raise _Lost()
                location = response.getheader("Location")
                if response.status not in REDIRECTS or not location:
                    raise _Refused()
                url = urllib.parse.urljoin(url, location)
            finally:
                with self._lock:
                    self._socket = None
                if response is not None:
                    response.close()
                connection.close()
        raise _Refused()

    def _parts(self, url):
        try:
            parts = urllib.parse.urlsplit(url)
            parts.port  # raises on a port that is not a number
        except ValueError:
            raise _Refused() from None
        if parts.scheme != self._scheme or not parts.hostname or self._host not in (None, parts.hostname):
            raise _Refused()
        return parts

    def _connection(self, parts):
        if parts.scheme != "https":
            return http.client.HTTPConnection(parts.hostname, parts.port or 80, timeout=CONNECT_TIMEOUT)
        if self._tls is None:
            self._tls = ssl.create_default_context(cafile=requests.certs.where())
        return http.client.HTTPSConnection(
            parts.hostname, parts.port or 443, timeout=CONNECT_TIMEOUT, context=self._tls
        )

    def _send(self, connection, parts, headers):
        target = requests.utils.requote_uri((parts.path or "/") + ("?" + parts.query if parts.query else ""))
        headers = {**headers, "Accept-Encoding": "identity", "User-Agent": requests.utils.default_user_agent()}
        try:
            connection.connect()
            with self._lock:
                self._check_stop()
                self._socket = connection.sock
            connection.sock.settimeout(READ_TIMEOUT)
            connection.request("GET", target, headers=headers)
            return connection.getresponse()
        except http.client.InvalidURL:
            raise _Refused() from None
        except (OSError, http.client.HTTPException) as error:
            # Ahead of ValueError: a certificate error is both, and may pass.
            self._check_stop()
            raise _Lost() from error
        except ValueError:  # a header value that cannot be sent
            raise _Refused() from None

    def _read(self, response):
        try:
            piece = response.read(CHUNK)
        except (OSError, http.client.HTTPException) as error:
            self._check_stop()
            raise _Lost() from error
        self._check_stop()  # a shut socket reads as the end of the file
        return piece


# --- the check of archive.org ----------------------------------------------------------

PROBE_SECONDS = 5.0


def answers(url, limit=PROBE_SECONDS):
    """True when the server of `url` answers one HEAD with a status under 500 within `limit` seconds.

    `url` is requested as given and redirects are not followed, so a redirect or a 404 is an answer too.
    The request runs on a daemon thread, as nothing can cut a name look-up short; a thread that is
    still busy at the limit is left behind and its result is never read.
    """
    result = []

    def probe():
        try:
            with requests.head(url, allow_redirects=False, timeout=limit) as response:
                result.append(response.status_code)
        except Exception as error:
            result.append(error)

    thread = threading.Thread(target=probe, name="fav-probe", daemon=True)
    thread.start()
    thread.join(limit)
    if not result:
        logger.warning("favorites: the check got no answer in time")
        return False
    if isinstance(result[0], Exception):
        _log("the check got no answer", result[0])
        return False
    return result[0] < 500


# --- the file server -------------------------------------------------------------------

PIECE_TIMEOUT = 120  # seconds for each piece of CHUNK bytes; a room reads slowly once its buffer is full
REQUEST_TIMEOUT = 10  # seconds for a whole request to arrive
MAX_REQUEST = 16 * 1024  # bytes
MAX_READERS = 16
REFUSAL_WAIT = 0.2  # seconds the accept loop gives a request it is about to turn away
STOP_WAIT = 2.0  # seconds
_RANGE = re.compile(r"bytes=(\d{0,18})-(\d{0,18})", re.ASCII)


class BoxFile(NamedTuple):
    """One file as the box serves it to a room."""

    url: str  # ends in the original file name, percent-encoded
    mime: str


def address_towards(host):
    """This box's IPv4 address on the way to `host`, an address and never a name. Nothing is sent."""
    ipaddress.ip_address(host)  # a name would be looked up by connect
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect((host, 1400))
        return probe.getsockname()[0]


def _byte_range(value, size):
    """(first, last) of a single range of a file of `size` bytes, () when it lies past the end,
    None when the header is absent or is not one range."""
    found = _RANGE.fullmatch(value or "")
    if found is None:
        return None
    first, last = found.groups()
    if not first:
        if not last:
            return None
        count = min(int(last), size)
        return (size - count, size - 1) if count else ()
    first = int(first)
    if last and int(last) < first:
        return None
    if first >= size:
        return ()
    return first, min(int(last), size - 1) if last else size - 1


def _reply(conn, status, length=0, headers=()):
    lines = [f"HTTP/1.1 {status}", *headers, f"Content-Length: {length}", "Connection: close", "", ""]
    conn.sendall("\r\n".join(lines).encode("latin-1"))


class _Listener(socketserver.TCPServer):
    """Accepts for a FileServer, each connection on a thread of its own, at most `limit` of them.

    TCPServer and not HTTPServer, which looks the host name up when it binds.
    """

    request_queue_size = 2 * MAX_READERS

    def __init__(self, address, answer, limit):
        super().__init__((address, 0), None)
        self._answer = answer
        self._limit = limit
        self._open = {}  # connection: its thread
        self._open_lock = threading.Lock()
        self.thread = threading.Thread(target=self.serve_forever, args=(0.2,), name="fav-server", daemon=True)
        self.thread.start()

    def process_request(self, request, client_address):
        with self._open_lock:
            if len(self._open) < self._limit:
                thread = threading.Thread(target=self._serve, args=(request,), name="fav-server-request", daemon=True)
                thread.start()
                self._open[request] = thread  # not before: a thread that cannot start must not hold a place
                return
        with contextlib.suppress(OSError):
            request.settimeout(REFUSAL_WAIT)
            with contextlib.suppress(socket.timeout):
                request.recv(MAX_REQUEST)  # closing on unread data resets the connection, and the answer is lost
            _reply(request, "503 Service Unavailable")
        self.shutdown_request(request)

    def _serve(self, request):
        try:
            self._answer(request)
        except OSError:
            pass  # the reader went away or stopped reading
        except Exception as error:
            _log("serving a file", error)
        finally:
            with self._open_lock:
                del self._open[request]  # before the close, so a reader that saw the end finds its place free
            self.shutdown_request(request)

    def handle_error(self, request, client_address):
        _log("taking a connection", sys.exc_info()[1])  # the base class prints the address

    def close(self):
        """Stop accepting, cut every connection and end the threads."""
        self.shutdown()
        self.server_close()
        with self._open_lock:
            threads = [self.thread, *self._open.values()]
            for request in self._open:
                with contextlib.suppress(OSError):
                    request.shutdown(socket.SHUT_RDWR)  # wakes a thread blocked on it, which closing does not
        end = time.monotonic() + STOP_WAIT
        for thread in threads:
            thread.join(max(0.0, end - time.monotonic()))


class FileServer:
    """A read-only HTTP server of the favorites' finished files, for a room that cannot reach archive.org.

    It starts at the first `box_files`, on a port the system gives, bound to the address `route(room)`
    names. An address is `/<token>/<NNN>/<file name>`, the token random for each show and start. Only
    the exact addresses it handed out are served, so no part of a request reaches the file system.
    There is no log-in, as a room cannot log in. `clock` is in seconds and times a request only.
    """

    def __init__(self, store, *, route=address_towards, clock=time.monotonic, piece_timeout=PIECE_TIMEOUT,
                 request_timeout=REQUEST_TIMEOUT, limit=MAX_READERS):
        self.store = store
        self._route = route
        self._clock = clock
        self._piece_timeout = piece_timeout
        self._request_timeout = request_timeout
        self._limit = limit
        self._lock = threading.Lock()  # covers all below; requests read _table without it, as it is replaced whole
        self._listener = None
        self._address = None
        self._stopped = False
        self._shows = {}  # (band, iso, folder): (token, {path: (file on the card, MIME type)})
        self._table = {}

    def box_files(self, entry, room):
        """{track address: BoxFile}, in track order, of the files of this favorite that are on the card.

        `room` is the IP address of the room's coordinator. The keys are the `url` of the copied tape's
        track files, so the result can be set as `tape.box`. {} with nothing on the card. Raises
        RuntimeError when the server cannot start.
        """
        files = self.store.card_files(entry)
        if not files:
            return {}
        with self._lock:
            self._listen(room)
            key = (entry.band, entry.iso, entry.folder)
            token = self._shows[key][0] if key in self._shows else secrets.token_urlsafe(16)
            base = f"http://{self._address}:{self._listener.server_address[1]}"
            paths, box = {}, {}
            for f, path in files:
                extension = os.path.splitext(f.card)[1]
                mime = "application/ogg" if extension == ".ogg" else "audio/mpeg"
                name = urllib.parse.quote(f.name, safe="", errors="replace")
                address = f"/{token}/{f.card[:-len(extension)]}/{name}"
                paths[address] = (path, mime)
                box[f.url] = BoxFile(base + address, mime)
            self._shows[key] = (token, paths)
            self._publish()
        return box

    def held(self, keys):
        """`keys` as for `Store.held`: the addresses of every other show stop being served."""
        keys = frozenset(keys)
        with self._lock:
            self._shows = {key: show for key, show in self._shows.items() if key[:2] in keys}
            self._publish()

    def stop(self):
        """End the server and its threads; it does not start again."""
        with self._lock:
            self._stopped = True
            self._shows = {}
            self._publish()
            if self._listener is not None:
                self._listener.close()
                self._listener = None

    def _publish(self):
        self._table = {path: found for _, paths in self._shows.values() for path, found in paths.items()}

    def _listen(self, room):
        """Serve on the address towards `room`, starting again when it is not the one in use."""
        try:
            if self._stopped:
                raise ValueError("stopped")
            address = self._route(room)
            if address == self._address and self._listener is not None:
                return
            if address in ("", "0.0.0.0"):
                raise ValueError("every address")
            listener = _Listener(address, self._answer, self._limit)
        except (OSError, ValueError, RuntimeError) as error:  # RuntimeError: no thread could be started
            raise RuntimeError(f"the box's file server could not start ({type(error).__name__})") from None
        if self._listener is not None:
            self._listener.close()
        self._listener, self._address = listener, address
        self._shows = {}

    # --- one request ---

    def _read_request(self, conn):
        """(method, path, range header or None), or None when no whole request came in time."""
        end = self._clock() + self._request_timeout
        data = bytearray()
        while b"\r\n\r\n" not in data:
            left = end - self._clock()  # one time-out over all of it: a byte at a time must not stretch it
            if left <= 0 or len(data) > MAX_REQUEST:
                return None
            conn.settimeout(left)
            piece = conn.recv(4096)
            if not piece:
                return None
            data += piece
        lines = data.partition(b"\r\n\r\n")[0].decode("latin-1").split("\r\n")
        words = lines[0].split(" ")
        method, path = words[:2] if len(words) == 3 else ("GET", None)
        headers = (line.partition(":") for line in lines[1:])
        ranges = [value.strip() for name, _, value in headers if name.lower() == "range"]
        return method, path, ranges[0] if len(ranges) == 1 else None

    def _answer(self, conn):
        """Read one request from `conn` and answer it; raises OSError when the reader is lost or too slow."""
        request = self._read_request(conn)
        if request is None:
            return
        method, path, wanted = request
        conn.settimeout(self._piece_timeout)
        if method not in ("GET", "HEAD"):
            _reply(conn, "501 Not Implemented")
            return
        found = self._table.get(path)
        try:
            stream = None if found is None else open(found[0], "rb")
        except OSError:
            stream = None
        if stream is None:
            _reply(conn, "404 Not Found")
            return
        with stream:
            size = os.fstat(stream.fileno()).st_size
            span = _byte_range(wanted, size)
            if span == ():
                _reply(conn, "416 Range Not Satisfiable", headers=[f"Content-Range: bytes */{size}"])
                return
            first, last = span or (0, size - 1)
            headers = [f"Content-Type: {found[1]}", "Accept-Ranges: bytes"]
            if span:
                headers.append(f"Content-Range: bytes {first}-{last}/{size}")
            left = last - first + 1
            _reply(conn, "206 Partial Content" if span else "200 OK", left, headers)
            if method == "HEAD":
                return
            stream.seek(first)
            while left > 0:
                piece = stream.read(min(CHUNK, left))
                if not piece:
                    break
                conn.sendall(piece)  # a call for each piece: a socket's time-out covers a whole sendall
                left -= len(piece)


def _offline_hint(entry):
    """What the notice of a save says of the copy: "copy", "audience", "another" or "streams"."""
    if not entry.stream_only:
        return "copy"
    if not entry.candidates:
        return "streams"
    first = entry.candidates[0]
    kind = showdata.classify(str(first.get("identifier", "")), str(first.get("source") or ""))
    return "audience" if kind == showdata.AUD else "another"


def from_card(tape, sonos):
    """True when every track the loaded `tape` can play is read from the card, by the jack or else by a room."""
    if sonos:  # a room given `box` gets only those addresses
        return bool(getattr(tape, "box", None))
    saved = getattr(tape, "saved", None)
    if not saved:
        return False
    web = [t for t in tape.tracks() if any(str(f.get("url", "")).startswith("http") for f in t.files)]
    return bool(web) and all(any(f.get("url") in saved for f in t.files) for t in web)


class Favorites:
    """The one object the app holds: the store on the card, its copier and the box's file server.

    `copier(store, post)` and `server(store)` make the last two; neither starts a thread when it is made.
    `attach` must come before any other call but `stop`. `start` is for the thread that loads, the other
    calls for the thread that drives the players: they read and write the card. Only `tape_to_play` and
    `set_source` use the network, to check archive.org, so their caller holds no lock that others wait on.
    """

    def __init__(self, root, dbpath, *, clock=time.time, copier=Copier, server=FileServer):
        self.store = Store(root, dbpath, clock=clock)
        self.server = server(self.store)
        self._make_copier = copier
        self._copier = None

    def attach(self, post):
        """`post` takes the copier's ("favorites", rows), from its thread."""
        self._copier = self._make_copier(self.store, post)

    def start(self):
        """Read the card; the rows to show first. Never raises."""
        self.store.start()
        return self.store.rows()

    def start_copying(self):
        """Start the copier's thread; nothing after `stop`."""
        self._copier.start()

    def rows(self):
        return self.store.rows()

    def save(self, tape, venue, date_tapes):
        """`Store.save` with the candidates among `date_tapes`; the hint for the notice, "failed" when unsaved."""
        entry = self.store.save(tape, venue, offline_candidates(tape, date_tapes))
        if entry is None:
            return "failed"
        self._copier.wake()
        return _offline_hint(entry)

    def remove(self, band, iso):
        """Mark the favorite removed. Deletes nothing: call `held` after it."""
        self.store.remove(band, iso)

    def tape_to_play(self, entry, from_list):
        """(tape, down) for a load of the favorite `entry`; the tape is None when it cannot be built.

        `from_list`: the tape was picked from the list of a date's tapes, so it is the copied tape and no other
        is given for it. Otherwise it is the saved tape, or the offline tape of a stream-only one when archive.org
        did not answer, which `down` says.
        """
        if from_list:
            return self.store.tape_for(entry, offline=entry.offline is not None), False
        if entry.offline is not None and self._down(entry):
            offline = self.store.tape_for(entry, offline=True)
            if offline is not None:
                return offline, True
        return self.store.tape_for(entry), False

    def set_source(self, tape, entry, room_address=None, down=False):
        """Set where a player takes the files of `tape` from, before it loads it: `saved` for the jack, `box`
        for a room, both None for archive.org.

        `entry` is the favorite of the show, or None; only its copied tape has files here. `room_address` is None
        for the jack, else a call that gives the room's IP address. `down` says that archive.org was checked for
        this load and did not answer. A room gets the box's addresses only when the copy is whole.
        """
        tape.saved = tape.box = None
        if entry is None or str(tape.identifier) != entry.copied:
            return
        if room_address is None:
            tape.saved = self.store.saved_files(entry) or None
        elif down or self._down(entry):
            tape.box = self.server.box_files(entry, room_address()) or None

    def _down(self, entry):
        """True when the copy of `entry` is whole and archive.org does not answer for one of its files. With no
        whole copy there is nothing to use instead, and nothing is asked."""
        if not self.store.fully_saved(entry):
            return False
        files = self.store.card_files(entry)
        return bool(files) and not answers(files[0][0].url)

    def held(self, keys):
        """`keys` are the (band, iso) of every tape a player may still read, favorite or not."""
        self.store.held(keys)
        self.server.held(keys)
        self._copier.wake()

    def stop(self, timeout=2.0):
        """End the copier and the server, waiting at most `timeout` seconds for the copier."""
        if self._copier is not None:
            self._copier.stop(timeout)
        self.server.stop()
