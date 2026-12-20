"""The shipped artist list (`metadata/artists.json`) and the rules that decide which archive.org items belong to an entry.

Standard library only, and nothing from `timemachine`: `config.py` imports the box's player libraries, which the Mac
tool (`tools/artists.py`) cannot load, so the list is read here (D-638). Nothing is read at import.
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import re
import threading
from dataclasses import dataclass

logger = logging.getLogger(__name__)

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "metadata", "artists.json")

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_KEYS = {"id", "find", "name", "years", "skip"}
_MEDIA = ("etree", "audio")
_YEAR_MIN, _YEAR_MAX = 1900, 2100


@dataclass(frozen=True)
class Entry:
    id: str
    kind: str  # "collection", "phishin" or "performer"
    name: str | None
    years: tuple | None  # (first, last); last None = still playing
    performers: tuple
    media: tuple
    identifier: str | None
    skip: frozenset


_lock = threading.Lock()
_cache = None


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_text(value):
    return isinstance(value, str) and value != ""


def _text_list(value):
    return isinstance(value, list) and len(value) > 0 and all(_is_text(v) for v in value)


def _years(value):
    if not (isinstance(value, list) and len(value) == 2):
        return None, "years is not [first, last]"
    first, last = value
    if not _is_int(first) or not (_is_int(last) or last is None):
        return None, "years holds a non-integer"
    for year in (first, last):
        if year is not None and not _YEAR_MIN <= year <= _YEAR_MAX:
            return None, f"year outside {_YEAR_MIN}-{_YEAR_MAX}"
    if last is not None and first > last:
        return None, "first year is after the last"
    return (first, last), None


def _find(entry_id, find):
    """(kind, performers, media, identifier), or an error text."""
    if not isinstance(find, dict):
        return "find is not an object"
    keys = set(find)
    if keys == {"collection"}:
        if find["collection"] != entry_id:
            return "collection differs from the id"
        return "collection", (), (), None
    if keys == {"phishin"}:
        if find["phishin"] is not True or entry_id != "Phish":
            return "phishin needs true and the id Phish"
        return "phishin", (), (), None
    if keys in ({"performer", "media"}, {"performer", "media", "identifier"}):
        performers, media = find["performer"], find["media"]
        if not _text_list(performers) or any('"' in p or "\\" in p for p in performers):
            return "performer is not a list of names without quotes or backslashes"
        if not _text_list(media) or any(m not in _MEDIA for m in media):
            return "media is not a list of etree or audio"
        identifier = find.get("identifier")
        if "identifier" in find and not _is_text(identifier):
            return "identifier is not a non-empty string"
        return "performer", tuple(performers), tuple(media), identifier
    return "find has no valid shape"


def _build(raw, seen):
    """(Entry, None) for a valid entry, else (None, text naming the problem). `seen` holds lowercase ids so far."""
    if not isinstance(raw, dict):
        return None, "not an object"
    entry_id = raw.get("id")
    if not isinstance(entry_id, str) or not _ID.fullmatch(entry_id):  # `$` alone would accept a trailing newline
        return None, "bad id"
    if entry_id.startswith(("Local_", "Plex_")) or entry_id.endswith("_ids"):
        return None, "id is reserved"
    if entry_id.lower() in seen:
        return None, "duplicate id"
    unknown = set(raw) - _KEYS
    if unknown:
        return None, f"unknown key {sorted(unknown)[0]}"
    if "find" not in raw:
        return None, "no find"
    found = _find(entry_id, raw["find"])
    if isinstance(found, str):
        return None, found
    kind, performers, media, identifier = found
    name = raw.get("name")
    if "name" in raw and not _is_text(name):
        return None, "name is not a non-empty string"
    years = None
    if "years" in raw:
        years, error = _years(raw["years"])
        if error:
            return None, error
    skip = frozenset()
    if "skip" in raw:
        if kind != "performer":
            return None, "skip is for performer entries"
        if not isinstance(raw["skip"], list) or not all(_is_text(s) for s in raw["skip"]):
            return None, "skip is not a list of non-empty strings"
        skip = frozenset(raw["skip"])
    return Entry(entry_id, kind, name, years, performers, media, identifier, skip), None


def load(path):
    """(entries, problems) of the list file at `path`. Never raises, never logs; problems never name the path."""
    try:
        with open(path, "rb") as f:
            raw = json.loads(f.read().decode("utf-8"))
    except (OSError, ValueError) as e:
        return (), [f"the list could not be read ({type(e).__name__})"]
    if not isinstance(raw, list):
        return (), ["the list is not an array"]
    entries, problems, seen = [], [], set()
    for index, item in enumerate(raw):
        entry, error = _build(item, seen)
        if entry is None:
            label = item["id"] if isinstance(item, dict) and isinstance(item.get("id"), str) else f"#{index + 1}"
            problems.append(f"{label}: {error}")
            continue
        seen.add(entry.id.lower())
        entries.append(entry)
    if not entries:
        problems.append("no valid entry left")
    return tuple(entries), problems


def entries():
    """The list at `PATH`, loaded once per process. A problem is logged once, in one warning."""
    global _cache
    with _lock:
        if _cache is None:
            loaded, problems = load(PATH)
            if problems:
                logger.warning("artist list: %s", "; ".join(problems))
            _cache = loaded
        return _cache


def entry(id):
    for e in entries():
        if e.id == id:
            return e
    return None


def reset():
    """Forget the cached list, so the next call reads `PATH` again."""
    global _cache
    with _lock:
        _cache = None


def performer_entry(name):
    """The performer entry that `name` (an id, or a list holding just that id) names, else None."""
    if isinstance(name, list) and len(name) == 1:
        name = name[0]
    if not isinstance(name, str):
        return None
    e = entry(name)
    return e if e is not None and e.kind == "performer" else None


def find_clause(collection):
    """The archive.org query term that finds `collection`: by performer for a performer entry, else as before."""
    e = performer_entry(collection)
    if e is None:
        return f"collection:{collection}"
    creators = " OR ".join(f'"{p}"' for p in e.performers)
    return f"creator:({creators}) AND mediatype:({' OR '.join(e.media)})"


def usable_date(item):
    """The item's `date` as a string of ten characters in the ISO form, or None."""
    date = item.get("date")
    if isinstance(date, list):
        date = date[0] if date else None
    if not isinstance(date, str):
        return None
    date = date[:10]
    m = _ISO_DATE.match(date)
    if not m:
        return None
    try:
        datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return date


def reason(entry, item, this_year=None):
    """Why `item` is left out of `entry`'s list, or "" when it is kept. The first rule that matches wins."""
    if not isinstance(item, dict):
        return "no usable date"
    if entry.kind == "performer":
        identifier = item.get("identifier")
        if isinstance(identifier, str) and identifier in entry.skip:
            return "in skip"
    date = usable_date(item)
    if date is None:
        return "no usable date"
    if entry.kind != "performer":
        return ""
    added = item.get("addeddate")
    if not isinstance(added, str) or added == "":
        return "no added date"
    if entry.years is not None:
        first, last = entry.years
        if last is None:
            last = this_year if this_year is not None else datetime.date.today().year
        year = int(date[:4])
        if not first <= year <= last:
            return f"year {year} outside {first}-{last}"
    if entry.identifier is not None:
        identifier = item.get("identifier")
        if not isinstance(identifier, str) or entry.identifier.lower() not in identifier.lower():
            return f'no "{entry.identifier}" in the identifier'
    return ""


def kept(entry, items):
    """New dicts for the items `entry` keeps: `date` a string, `collection` a list holding the entry's id."""
    result = []
    for item in items:
        if reason(entry, item):
            continue
        copy = dict(item)
        if isinstance(item["date"], list):
            copy["date"] = item["date"][0]
        collection = item.get("collection")
        if isinstance(collection, str):
            collection = [collection]
        copy["collection"] = list(collection) if isinstance(collection, (list, tuple)) else []
        if entry.id not in copy["collection"]:
            copy["collection"].append(entry.id)
        result.append(copy)
    return result
