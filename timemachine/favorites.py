"""
Favorites: the tapes built from a saved page, and what of a tape is copied to the card.

Importing this module starts no thread and makes no folder.
"""
import functools
import json
import math
import os
import urllib.parse
from typing import NamedTuple, Optional

from timemachine import Archivary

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
