#!/usr/bin/env python3
"""Show what an entry of the artist list finds on archive.org. Writes nothing.

    python tools/artists.py list          one line per entry: id, name, how it is found, years (no network)
    python tools/artists.py check <id>    the query, one line per item with kept (and the venue line the box shows) or
                                          the reason it is left out, totals

Exit codes: 0 done, 1 the list is broken or archive.org failed, 2 wrong usage or an id not in the list.

The reader (timemachine/artists.py) and the venue rules (timemachine/showdata.py) are loaded by file path, as
tools/ui_switch.py does with its helper, so this file needs no package import and works where the box's player
libraries are missing. Each is registered in sys.modules under a name of its own: the reader's dataclass needs the
entry to load, and the plain name `artists` would be this script (or the package module) in the interpreter.
"""
import importlib.util
import logging
import os
import sys

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
READER_FILE = os.path.join(HERE, os.pardir, "timemachine", "artists.py")
READER_NAME = "_gizzstream_artist_reader"
SHOWDATA_FILE = os.path.join(HERE, os.pardir, "timemachine", "showdata.py")
SHOWDATA_NAME = "_gizzstream_showdata"
API = "https://archive.org/services/search/v1/scrape"
FIELDS = "identifier,title,date,addeddate,collection,venue,coverage"
TIMEOUT = 60
COUNT = 10000
MAX_PAGES = 500  # a cursor that never ends must not hold the tool for ever
TITLE_WIDTH = 80
USAGE = "usage: artists.py list | artists.py check <id>"


class Failure(Exception):
    """A failure whose text is safe to print: no address, no body, no traceback."""


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def load_reader():
    return load_module(READER_NAME, READER_FILE)


def clean(value, width=None):
    """Untrusted archive.org text as one printable line: whitespace collapsed, other control characters removed."""
    if isinstance(value, list):
        value = value[0] if value else ""
    if value is None:
        value = ""
    text = " ".join(str(value).split())
    text = "".join(c for c in text if c.isprintable())
    return text[:width] if width else text


def years_text(years):
    if years is None:
        return "-"
    first, last = years
    return f"{first}-{'now' if last is None else last}"


def how_found(entry):
    if entry.kind == "collection":
        return f"collection {entry.id}"
    if entry.kind == "phishin":
        return "phish.in"
    text = f"performer {', '.join(entry.performers)}; {', '.join(entry.media)}"
    return f"{text}; identifier {entry.identifier}" if entry.identifier else text


def fetch_pages(get, query):
    """Every item of `query`, following the cursor to the end. Raises Failure."""
    items, seen, cursor = [], set(), None
    for _ in range(MAX_PAGES):
        params = {"q": query, "fields": FIELDS, "count": str(COUNT), "sorts": "date asc"}
        if cursor is not None:
            params["cursor"] = cursor
        try:
            response = get(API, params=params, timeout=TIMEOUT)
        except Exception as e:
            raise Failure(f"archive.org did not answer ({type(e).__name__})") from None
        if response.status_code != 200:
            raise Failure(f"archive.org answered {clean(response.status_code, 10)}")
        try:
            body = response.json()
            page = body["items"]
            cursor = body.get("cursor")
        except Exception:
            raise Failure("archive.org did not answer (ValueError)") from None
        if not isinstance(page, list) or not (cursor is None or isinstance(cursor, str) and cursor):
            raise Failure("archive.org did not answer (ValueError)")
        items.extend(i if isinstance(i, dict) else {} for i in page)
        if cursor is None:
            return items
        if cursor in seen:
            raise Failure("archive.org did not answer (endless paging)")
        seen.add(cursor)
    raise Failure("archive.org did not answer (endless paging)")


def command_list(entries):
    for e in entries:
        print("\t".join([e.id, e.name or "-", how_found(e), years_text(e.years)]))
    return 0


def venue_line(showdata, names, item, date, identifier):
    """The venue line the box shows for one item: its scraped venue and city, else the one its title carries.

    The line is taken from the whole title, uncapped, unlike the box's 200-character cap on the title it keeps.
    """
    line = showdata.place([(clean(item.get("venue")), clean(item.get("coverage")))])
    return line or showdata.title_place(clean(item.get("title")), names, date, identifier)


def command_check(reader, showdata, entry, get):
    query = reader.find_clause(entry.id)
    print(f"query: {query}")
    if entry.kind == "phishin":
        print("The shows of Phish come from phish.in; there is nothing to check on archive.org.")
        return 0
    try:
        items = fetch_pages(get, query)
    except Failure as e:
        print(e, file=sys.stderr)
        return 1
    names = showdata.title_names(entry.id, entry.name, entry.performers)
    rows = []
    for item in items:
        date = reader.usable_date(item)
        why = reader.reason(entry, item)
        identifier = clean(item.get("identifier"))
        venue = "" if why else venue_line(showdata, names, item, date, identifier)
        rows.append((date is None, date or "", identifier, clean(item.get("title"), TITLE_WIDTH), why, date, venue))
    rows.sort(key=lambda r: r[:3])
    years = []
    for _, _, identifier, title, why, date, venue in rows:
        verdict = f"skipped: {clean(why)}" if why else f"kept\t{venue or '-'}"
        print("\t".join([date or "-", identifier, title, verdict]))
        if not why:
            years.append(int(date[:4]))
    first, last = (min(years), max(years)) if years else ("-", "-")
    print(f"found {len(rows)}, kept {len(years)}, first year {first}, last year {last}")
    return 0


def main(argv=None, get=None, list_path=None):
    """Returns the exit code. `get` is the HTTP getter (tests inject one); `list_path` points the reader elsewhere."""
    argv = sys.argv[1:] if argv is None else list(argv)
    get = requests.get if get is None else get
    if not (argv == ["list"] or (len(argv) == 2 and argv[0] == "check" and argv[1])):
        print(USAGE, file=sys.stderr)
        return 2
    try:
        reader = load_reader()
        showdata = load_module(SHOWDATA_NAME, SHOWDATA_FILE)
    except Exception as e:
        sys.modules.pop(READER_NAME, None)
        print(f"the artist reader could not be loaded ({type(e).__name__})", file=sys.stderr)
        return 1
    try:
        # The reader logs its warning itself; this tool prints the same problems on stderr instead.
        logging.getLogger(READER_NAME).addHandler(logging.NullHandler())
        logging.getLogger(READER_NAME).propagate = False
        if list_path is not None:
            reader.PATH = list_path
        entries, problems = reader.load(reader.PATH)
        for problem in problems:
            print(f"artist list: {clean(problem)}", file=sys.stderr)
        if not entries:
            return 1
        if argv[0] == "list":
            return command_list(entries)
        entry = next((e for e in entries if e.id == argv[1]), None)
        if entry is None:
            print(f"no artist with the id {clean(argv[1], 60)} in the list", file=sys.stderr)
            return 2
        return command_check(reader, showdata, entry, get)
    finally:
        sys.modules.pop(READER_NAME, None)
        sys.modules.pop(SHOWDATA_NAME, None)


if __name__ == "__main__":
    sys.exit(main())
