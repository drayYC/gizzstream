"""Tests of favorites.

The harness, for every test here:
- `home` (autouse): HOME is a tmp folder, proxies are off, and any connection or name look-up that leaves this
  machine is refused and fails the test, even when the code under test swallows the error.
- `store_root`: the favorites folder under that HOME. It is not created.
- `fake_archive`: a `FakeArchive` on 127.0.0.1. Point the code under test at `fake_archive.url(...)`.
- `clock`: `ui_fakes.AppClock`, in seconds; `sleep` moves it and never waits.
- `page_of(name)`: a fresh copy of fixtures/favorites/meta-<name>.json.
- `make_tape(page, identifier)`: a real, unloaded GDTape. With `page` it is in the item cache; with None
  the tape fetches it from `tape.url_metadata` (set that to the fake's address).
"""
import errno
import hashlib
import http.client
import http.server
import ipaddress
import json
import logging
import os
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import types
import urllib.parse
from pathlib import Path

import pytest
import requests

from timemachine import Archivary, config, favorites, showdata

from .ui_fakes import AppClock

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PAGES = FIXTURES / "favorites"


# --- network guard ---------------------------------------------------------------------

# event: position of the address or host in its arguments
NET_EVENTS = {"socket.connect": 1, "socket.sendto": 1, "socket.sendmsg": 1, "socket.getaddrinfo": 0,
              "socket.gethostbyname": 0}
NET = {"on": False, "refused": []}


def is_local(host):
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host is None or host in ("", "localhost") or host.startswith("/"):  # a path is a Unix socket
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:  # a name: looking it up would leave the machine
        return False


def refuse_network(event, args):
    if not NET["on"] or event not in NET_EVENTS:
        return
    address = args[NET_EVENTS[event]]
    host = address[0] if isinstance(address, tuple) else address
    if not is_local(host):
        NET["refused"].append(f"{event} {host!r}")
        raise OSError(f"the tests block the network: {event} {host!r}")


sys.addaudithook(refuse_network)  # a hook cannot be removed, so NET["on"] limits it to this file's tests


# --- fake archive.org ------------------------------------------------------------------

SLOW_LIMIT_S = 5  # a held reply goes on by itself after this, so a failing test cannot hang


class FakeArchive:
    """An archive.org on 127.0.0.1: item pages at /metadata/<identifier>, files at /download/<identifier>/<name>.

    `page` and `file` set what one address answers; anything not set is a 404. `file` takes at most one of:
    status=<code>; location=<address> (a 302); cut=True (the full Content-Length, half the body);
    short=True (half the body, with a Content-Length that matches it); length=False (no Content-Length);
    hold=<Event> (half the body, then the rest once the event is set). HEAD gets the headers only.
    `requests` lists (method, path as sent, headers) in order of arrival.
    """

    def __init__(self):
        self.replies = {}
        self.requests = []
        self._holds = []
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                fake._answer(self)

            do_HEAD = do_GET

            def log_message(self, *args):
                pass

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def server_bind(self):  # the base class also looks the host name up
                socketserver.TCPServer.server_bind(self)

            def handle_error(self, request, client_address):
                pass  # a client that hangs up mid-reply is part of the tests

        self._server = Server(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, args=(0.01,), name="fake-archive")
        self._thread.start()

    def url(self, identifier, name=None):
        if name is None:
            return f"{self.base}/metadata/{identifier}"
        return f"{self.base}/download/{identifier}/{urllib.parse.quote(name)}"

    def page(self, identifier, page, status=200):
        self.replies[f"/metadata/{identifier}"] = dict(body=json.dumps(page).encode(), status=status)

    def file(self, identifier, name, body=b"", **how):
        self.replies[f"/download/{identifier}/{name}"] = dict(body=body, **how)

    def serve_item(self, identifier, page):
        """The page and every file it lists, each `size` bytes long."""
        self.page(identifier, page)
        for f in page["files"]:
            self.file(identifier, f["name"], b"x" * int(f["size"]))

    def close(self):
        for hold in self._holds:
            hold.set()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()

    def _answer(self, handler):
        self.requests.append((handler.command, handler.path, dict(handler.headers)))
        how = self.replies.get(urllib.parse.unquote(urllib.parse.urlsplit(handler.path).path), {"status": 404})
        body = how.get("body", b"")
        status = how.get("status", 200)
        if "location" in how:
            status, body = 302, b""
        elif status != 200:
            body = b""
        if how.get("short"):
            body = body[: len(body) // 2]
        handler.send_response(status)
        if "location" in how:
            handler.send_header("Location", how["location"])
        if how.get("length", True):
            handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        if handler.command == "HEAD":
            return
        if how.get("cut"):
            body = body[: len(body) // 2]  # the connection closes after this (HTTP/1.0)
        hold = how.get("hold")
        if hold is not None:
            self._holds.append(hold)
            handler.wfile.write(body[: len(body) // 2])
            hold.wait(SLOW_LIMIT_S)
            body = body[len(body) // 2 :]
        handler.wfile.write(body)


# --- fixtures --------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):  # a proxy on localhost would pass the guard
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")  # also stops the look-up of the system's proxies
    monkeypatch.setattr(config, "optd", {"PLAY_LOSSLESS": False, "FAVORED_TAPER": []})
    NET["refused"].clear()
    NET["on"] = True
    yield path
    NET["on"] = False
    assert not NET["refused"], f"the test reached for the network: {NET['refused']}"


@pytest.fixture
def store_root(home):
    return home / ".gizzstream" / "favorites"


@pytest.fixture
def fake_archive():
    fake = FakeArchive()
    yield fake
    fake.close()


@pytest.fixture
def clock():
    return AppClock()


def page_of(name):
    return json.loads((PAGES / f"meta-{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def set_data():
    return Archivary.GDSetBreaks(["GratefulDead"])


@pytest.fixture
def make_tape(tmp_path, set_data):
    def make(page=None, identifier="gd2001-02-03.test", stream_only=False):
        record = {
            "date": "2001-02-03",
            "identifier": identifier,
            "collection": ["GratefulDead"] + (["stream_only"] if stream_only else []),
            "format": [],
            "addeddate": "2020-01-01T00:00:00Z",
        }
        tape = Archivary.GDTape(str(tmp_path / "metadata"), record, set_data, ["GratefulDead"])
        if page is not None:
            cached = Path(tape.meta_path)
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps(page))
        return tape

    return make


# --- the harness itself ----------------------------------------------------------------


def test_r38_harness_guard_refuses_every_address_but_this_machine():
    for host in ("127.0.0.1", "127.8.8.8", "::1", "localhost", "", None, "/tmp/socket"):
        refuse_network("socket.connect", (None, (host, 80) if host else host))
    # The function is called directly: a real attempt would also be recorded by the validation's own guard.
    for event, args in (("socket.connect", (None, ("192.0.2.1", 80))), ("socket.getaddrinfo", ("archive.org", 443))):
        with pytest.raises(OSError):
            refuse_network(event, args)
    assert len(NET["refused"]) == 2
    NET["refused"].clear()


def test_r38_harness_fake_archive_answers_as_it_is_told(fake_archive):
    body = b"0123456789"
    hold = threading.Event()
    for name, how in (("ok", {}), ("a b#%é.mp3", {}), ("gone", {"status": 404}), ("busy", {"status": 503}),
                      ("moved", {"location": "/download/item/ok"}), ("short", {"short": True}),
                      ("cut", {"cut": True}), ("unsized", {"length": False}), ("slow", {"hold": hold})):
        fake_archive.file("item", name, body, **how)

    def get(name, **kwargs):
        return requests.get(fake_archive.url("item", name), timeout=2, **kwargs)

    assert get("ok").content == get("a b#%é.mp3").content == body
    assert get("gone").status_code == get("never set").status_code == 404
    assert get("busy").status_code == 503
    assert get("moved", allow_redirects=False).status_code == 302 and get("moved").content == body
    assert get("short").content == body[:5] and get("short").headers["Content-Length"] == "5"
    with pytest.raises(requests.exceptions.ChunkedEncodingError):  # requests' name for any body cut short
        get("cut")
    unsized = get("unsized")
    assert "Content-Length" not in unsized.headers and unsized.content == body
    with get("slow", stream=True) as reply:
        assert reply.raw.read(5) == body[:5]
        hold.set()
        assert reply.raw.read(5) == body[5:]
    head = requests.head(fake_archive.url("item", "ok"), timeout=2)
    assert head.headers["Content-Length"] == "10" and head.content == b""
    assert fake_archive.requests[0][:2] == ("GET", "/download/item/ok")


def test_r38_a_page_not_in_the_cache_is_fetched_titled_and_cached(fake_archive, make_tape):
    fake_archive.serve_item("item", page_of("flac"))
    tape = make_tape(identifier="item")
    tape.url_metadata = fake_archive.url("item")
    assert [t.title for t in tape.tracks()] == TITLES
    assert [f["name"] for f in json.loads(Path(tape.meta_path).read_text())["files"]] == [
        f["name"] for f in page_of("flac")["files"]]


# --- missing titles --------------------------------------------------------------------

TITLES = ["Bertha", "Loser", "Jack Straw", "Deal"]


def original_first(files):
    """The listing with every original ahead of the copies made from it."""
    return sorted(files, key=lambda f: f["source"] != "original")


def copy_first(files):
    return sorted(files, key=lambda f: f["source"] == "original")


def listed(page, files):
    return {**page, "files": files}


def shown(tape):
    return [(t.title, t.track, t.original, [f["name"] for f in t.files]) for t in tape.tracks()]


def order_of(tape):
    return [t.original.rsplit(".", 1)[0][-2:] for t in tape.tracks()]


@pytest.mark.parametrize("lossless", [False, True])
@pytest.mark.parametrize("name", ["flac", "mp3"])
def test_r38_a_copy_first_tape_has_the_titles_numbers_and_order_of_its_original_first_twin(make_tape, name, lossless):
    config.optd["PLAY_LOSSLESS"] = lossless
    page = page_of(name)
    twin = make_tape(listed(page, original_first(page["files"])), identifier="original-first")
    tape = make_tape(listed(page, copy_first(page["files"])), identifier="copy-first")
    assert shown(tape) == shown(twin)
    assert [(t.title, t.track) for t in tape.tracks()] == list(zip(TITLES, [1, 2, 3, 4]))


def test_r38_copy_first_with_an_unnumbered_original_keeps_every_track_in_listed_order(make_tape):
    tape = make_tape(page_of("copy-first-unnumbered"))
    assert [(t.title, t.track) for t in tape.tracks()] == list(zip(TITLES, [1, 2, None, 4]))


def test_r38_copy_first_with_a_vbr_stem_keeps_every_track_in_listed_order(make_tape):
    tape = make_tape(page_of("copy-first-vbr"))
    assert [(t.title, t.track) for t in tape.tracks()] == [("Loser", 2), ("Bertha", 1), ("Jack Straw", 3), ("Deal", 4)]


def test_r38_copy_first_out_of_order_is_put_in_order_like_its_original_first_twin(make_tape):
    page = page_of("copy-first-out-of-order")
    tape = make_tape(page)
    twin = make_tape(listed(page, original_first(page["files"])), identifier="twin")
    assert shown(tape) == shown(twin)
    assert order_of(tape) == ["01", "02", "03", "04"] and [t.title for t in tape.tracks()] == TITLES


def test_r38_a_tape_the_base_reorders_keeps_the_base_result(make_tape):
    """Original-first with one unnumbered original: the base reorders it and leaves that track out."""
    page = page_of("copy-first-unnumbered")
    tape = make_tape(listed(page, original_first(page["files"])))
    assert [(t.title, t.track) for t in tape.tracks()] == [("Bertha", 1), ("Loser", 2), ("Deal", 4)]


def test_r38_the_base_decision_to_reorder_uses_the_numbers_known_when_a_track_was_first_listed(make_tape):
    """Track 2 is a `_vbr` copy listed before its original, so it had no number then and the base reordered the
    tape, losing it. Its number is known now, which must not bring it back: no list gains a track."""
    page = page_of("flac")
    files = [f for f in page["files"] if not f["name"].startswith("flac-t02")]
    second = next(f for f in page["files"] if f["name"] == "flac-t02.flac")
    vbr = {"name": "flac-t02_vbr.mp3", "source": "derivative", "format": "VBR MP3", "original": second["name"], "size": "2000"}
    at = next(i for i, f in enumerate(files) if f["name"] == "flac-t03.flac")
    tape = make_tape(listed(page, files[:at] + [vbr, second] + files[at:]))
    assert order_of(tape) == ["01", "03", "04"]


def test_r38_a_page_cached_with_null_titles_gets_the_right_ones(make_tape):
    """The base wrote `"title": null` into the copies it had listed first."""
    page = page_of("flac")
    files = copy_first(page["files"])
    for f in files:
        if f["source"] != "original":
            f.update(title=None, track=None)
    tape = make_tape(listed(page, files))
    assert [t.title for t in tape.tracks()] == TITLES
    cached = json.loads(Path(tape.meta_path).read_text())["files"]
    assert [f["title"] for f in cached if f["format"] == "VBR MP3"] == TITLES


def test_r38_an_original_with_a_null_title_is_called_by_its_name(make_tape):
    page = page_of("flac")
    page["files"][0]["title"] = None
    tape = make_tape(page)
    assert tape.tracks()[0].title == "flac-t01"


def test_r38_a_file_with_no_format_still_raises_and_a_78_extra_is_still_skipped(make_tape):
    page = page_of("mp3")
    extra = {"name": "_78_extra.mp3", "source": "original", "format": "VBR MP3", "size": "1"}
    assert len(make_tape(listed(page, page["files"] + [extra]), identifier="extra").tracks()) == 4
    broken = make_tape(listed(page, page["files"] + [{"name": "x", "source": "original"}]), identifier="broken")
    with pytest.raises(KeyError):
        broken.tracks()


def cut_dump(page, stream, **kwargs):
    stream.write('{"files": [')
    raise OSError("the card went away")


def cut_replace(source, target):
    raise OSError("the card went away")


@pytest.mark.parametrize("cut", ["during the write", "before the rename"])
def test_r38_a_cut_write_leaves_the_old_page(make_tape, monkeypatch, cut):
    page = page_of("flac")
    tape = make_tape(page)
    cached = Path(tape.meta_path)
    old = cached.read_bytes()
    if cut == "during the write":
        monkeypatch.setattr(Archivary, "json", types.SimpleNamespace(load=json.load, dump=cut_dump))
    else:
        monkeypatch.setattr(Archivary.os, "replace", cut_replace)
    with pytest.raises(OSError, match="card went away"):
        tape.tracks()
    assert cached.read_bytes() == old and list(cached.parent.iterdir()) == [cached]
    assert not tape.meta_loaded


def test_r38_a_written_page_replaces_the_old_one_and_leaves_nothing_else(make_tape):
    tape = make_tape(page_of("flac"))
    tape.get_metadata()
    cached = Path(tape.meta_path)
    assert json.loads(cached.read_text())["files"] and list(cached.parent.iterdir()) == [cached]


# SHA-256 of the golden file from before copy-first tapes had track numbers.
GOLDEN_DIGEST = "4c414c397eec1a0cfc5560706ac1d92d1ae6b1b202955f10a18cb77bedd6ccca"


def test_r38_only_the_copy_first_tapes_track_numbers_changed_in_the_golden_lists():
    data = json.loads((FIXTURES / "artists_fixes" / "golden-tracks.json").read_text(encoding="utf-8"))
    for setting in ("default", "lossless"):
        tracks = data["gd1977-05-08.sbd.cantor.sacks.266.shnf"][setting]
        assert [t["track"] for t in tracks] == list(range(1, 26))
        for t in tracks:
            t["track"] = None
    text = json.dumps(data, sort_keys=True, separators=(",", ":"))
    assert hashlib.sha256(text.encode()).hexdigest() == GOLDEN_DIGEST


# --- building a tape from a saved page -------------------------------------------------

PAGE_PATHS = sorted(PAGES.glob("meta-*.json")) + sorted((FIXTURES / "artists_fixes").glob("meta-*.json"))
GD_PAGES = [p for p in PAGE_PATHS if p.stem != "meta-phish"]
PHISH_RECORD = {
    "id": 42, "identifier": 42, "date": "1997-11-22", "duration": 2400000, "incomplete": False, "sbd": True,
    "venue_name": "Hampton Coliseum", "venue_location": "Hampton, VA",
}


def gd_record(identifier="gd2001-02-03.test", date="2001-02-03", collection=("GratefulDead",), **more):
    return {"date": date, "identifier": identifier, "collection": list(collection), "format": [],
            "addeddate": "2020-01-01T00:00:00Z", **more}


def write_page(path, page):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page if isinstance(page, str) else json.dumps(page))
    return path


def everything(tape):
    return [(t.title, t.track, getattr(t, "original", None), t.files) for t in tape.tracks()]


def archive_tape(cache, record, page, band="GratefulDead"):
    """A tape as the archive makes it: venue line set from its date's records, page in the item cache."""
    tape = Archivary.GDTape(str(cache), dict(record), Archivary.GDSetBreaks([band]), [band])
    Archivary.GDArchive.date_order(None, [tape], sort_within=False)
    write_page(tape.meta_path, page)
    return tape


@pytest.mark.parametrize("lossless", [False, True])
@pytest.mark.parametrize("path", GD_PAGES, ids=lambda p: p.stem[5:])
def test_r28_a_built_tape_has_the_tracks_and_venue_of_the_archives_own(tmp_path, path, lossless):
    config.optd["PLAY_LOSSLESS"] = lossless
    page = json.loads(path.read_text(encoding="utf-8"))
    date = "1977-05-08" if "gd1977-05-08" in path.stem else "2001-02-03"  # the first has set data, so set breaks
    record = gd_record(path.stem[5:], date, venue=page["metadata"].get("venue", ""))
    theirs = archive_tape(tmp_path / "theirs", record, page)
    saved = write_page(tmp_path / "saved" / "page.json", page)
    before = saved.read_bytes()

    tape = favorites.build_tape("gd", record, "GratefulDead", theirs.venue(), str(tmp_path / "ours"), str(saved))
    assert tape.page == page and tape.raw == record and tape.saved is None and tape.box is None
    assert tape.venue() == theirs.venue()  # read before any track, as the loader of a favorite may
    assert (tape.identifier, tape.artist, tape.kind) == (theirs.identifier, theirs.artist, theirs.kind)
    assert everything(tape) == everything(theirs)
    assert tape.venue(len(tape.tracks())) == theirs.venue(len(theirs.tracks()))
    assert saved.read_bytes() == before and not (tmp_path / "ours").exists()


@pytest.mark.parametrize("cached", [None, "", '{"files": [{"na'], ids=["missing", "empty", "cut"])
def test_r28_a_good_saved_page_needs_neither_the_item_cache_nor_the_network(tmp_path, cached):
    record = gd_record()
    saved = write_page(tmp_path / "page.json", page_of("flac"))
    tape = favorites.build_tape("gd", record, "GratefulDead", "Test Hall", str(tmp_path / "cache"), str(saved))
    if cached is not None:
        write_page(tape.meta_path, cached)
    assert [t.title for t in tape.tracks()] == TITLES and tape.venue() == "Test Hall"
    if cached is None:
        assert not Path(tape.meta_path).exists()
    else:
        assert Path(tape.meta_path).read_text() == cached


BAD_PAGES = {"missing": None, "empty": "", "cut": '{"files": [{"na', "not-a-page": "[]", "no-files": "{}",
             "not-text": b"\xff\xfe\x00"}


@pytest.mark.parametrize("bad", BAD_PAGES)
def test_r28_a_bad_saved_page_gives_way_to_the_item_cache(tmp_path, bad):
    saved = tmp_path / "page.json"
    if isinstance(BAD_PAGES[bad], bytes):
        saved.write_bytes(BAD_PAGES[bad])
    elif BAD_PAGES[bad] is not None:
        saved.write_text(BAD_PAGES[bad])
    theirs = archive_tape(tmp_path / "cache", gd_record(), page_of("flac"))
    before = Path(theirs.meta_path).read_bytes()
    tape = favorites.build_tape("gd", gd_record(), "GratefulDead", "", str(tmp_path / "cache"), str(saved))
    assert tape.page == page_of("flac")
    assert [t.title for t in tape.tracks()] == TITLES
    assert Path(theirs.meta_path).read_bytes() == before


def test_r28_with_no_page_anywhere_the_tracks_come_from_the_network(tmp_path, fake_archive):
    fake_archive.serve_item("gd2001-02-03.test", page_of("flac"))
    tape = favorites.build_tape("gd", gd_record(), "GratefulDead", "", str(tmp_path / "cache"))
    assert tape.page is None and fake_archive.requests == []  # building asks for nothing
    tape.url_metadata = fake_archive.url("gd2001-02-03.test")
    assert [t.title for t in tape.tracks()] == TITLES
    assert len(fake_archive.requests) == 1 and Path(tape.meta_path).exists()


def test_r28_with_no_venue_line_the_saved_page_gives_it_before_any_track_is_read(tmp_path):
    saved = write_page(tmp_path / "page.json", page_of("flac"))
    tape = favorites.build_tape("gd", gd_record(), "GratefulDead", "", str(tmp_path / "cache"), str(saved))
    assert tape.venue() == "Test Hall, Ithaca, NY" and not (tmp_path / "cache").exists()


def test_r28_a_band_that_is_not_chosen_builds_as_itself(tmp_path):
    record = gd_record("kg2001-02-03", collection=("KingGizzard", "stream_only"))
    saved = write_page(tmp_path / "page.json", page_of("flac"))
    tape = favorites.build_tape("gd", record, "KingGizzard", "The Hall", str(tmp_path / "cache"), str(saved))
    assert tape.artist == "KingGizzard" and tape.stream_only() and tape.venue() == "The Hall"
    assert [t.title for t in tape.tracks()] == TITLES


def test_r28_a_phish_tape_is_built_from_its_saved_page(tmp_path):
    page = page_of("phish")
    theirs = Archivary.PhishinTape(str(tmp_path / "theirs"), dict(PHISH_RECORD), None)
    write_page(theirs.meta_path, page)
    saved = write_page(tmp_path / "page.json", page)
    tape = favorites.build_tape("phishin", PHISH_RECORD, "Phish", theirs.venue(), str(tmp_path / "ours"), str(saved))
    assert tape.raw == theirs.raw == PHISH_RECORD and tape.saved is None and tape.box is None
    assert theirs.page is None and tape.page == page
    assert (tape.identifier, tape.artist, tape.venue()) == ("phishin_42", "Phish", theirs.venue())
    assert everything(tape) == everything(theirs) and tape.meta_loaded
    assert not (tmp_path / "ours").exists()


@pytest.mark.parametrize("bad", ['{"total_pages": 1, "data": {', '{"data": {"tracks": []}}', '{"total_pages": 1}'])
def test_r28_a_bad_saved_phish_page_gives_way_to_the_item_cache(tmp_path, bad):
    saved = write_page(tmp_path / "page.json", bad)
    theirs = Archivary.PhishinTape(str(tmp_path / "cache"), dict(PHISH_RECORD), None)
    write_page(theirs.meta_path, page_of("phish"))
    tape = favorites.build_tape("phishin", PHISH_RECORD, "Phish", "", str(tmp_path / "cache"), str(saved))
    assert tape.page == page_of("phish") and len(tape.tracks()) == 6


def test_r28_a_record_of_an_unknown_kind_is_refused(tmp_path):
    with pytest.raises(ValueError):
        favorites.build_tape("plex", gd_record(), "GratefulDead", "", str(tmp_path))


def test_r28_importing_favorites_starts_no_thread_and_makes_no_folder(home):
    code = "import threading, timemachine.favorites; print(threading.active_count())"
    root = Path(__file__).resolve().parent.parent
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "1" and list(home.iterdir()) == []


# --- what is copied --------------------------------------------------------------------


def planned(tmp_path, page, identifier="item", collection=("GratefulDead",)):
    record = gd_record(identifier, collection=collection)
    saved = write_page(tmp_path / identifier / "page.json", page)
    tape = favorites.build_tape("gd", record, "GratefulDead", "", str(tmp_path / "cache"), str(saved))
    return tape, favorites.copy_plan(tape)


def without(page, *names):
    return listed(page, [f for f in page["files"] if f["name"] not in names])


@pytest.mark.parametrize("lossless", [False, True])
def test_r20_the_mp3_is_copied_when_a_track_has_mp3_and_ogg(tmp_path, lossless):
    config.optd["PLAY_LOSSLESS"] = lossless
    _, plan = planned(tmp_path, page_of("flac"))
    assert [(f.name, f.card, f.size, f.length) for f in plan] == [
        (f"flac-t0{n}.mp3", f"00{n}.mp3", 2000, 3) for n in range(1, 5)]
    assert plan[0].url == "https://archive.org/download/item/flac-t01.mp3"


@pytest.mark.parametrize("length, seconds", [("06:01", 361), ("1:02:03", 3723), ("361.93", 361), (None, None),
                                             ("", None), ("abc", None), ("nan", None), ("1:2:3:4", None)])
def test_r20_a_length_is_kept_in_whole_seconds(tmp_path, length, seconds):
    page = page_of("mp3")
    for f in page["files"]:
        if length is None:
            f.pop("length", None)
        else:
            f["length"] = length
    assert planned(tmp_path, page)[1][0].length == seconds


def test_r20_a_track_with_ogg_only_is_copied_as_ogg(tmp_path):
    _, plan = planned(tmp_path, without(page_of("flac"), "flac-t02.mp3"))
    assert [f.card for f in plan] == ["001.mp3", "002.ogg", "003.mp3", "004.mp3"]
    assert plan[1].name == "flac-t02.ogg"


def derived_flac(f):
    """A FLAC copy made from a FLAC original: the track it is in can play it, and it is no card copy."""
    return {**f, "name": f["name"].replace(".flac", "_24.flac"), "source": "derivative", "original": f["name"]}


def flac_files(page):
    return [f for f in page["files"] if f["format"] == "Flac"]


def test_r20_a_tape_with_flac_only_has_nothing_to_copy(tmp_path):
    config.optd["PLAY_LOSSLESS"] = True
    page = page_of("flac")
    tape, plan = planned(tmp_path, listed(page, flac_files(page) + [derived_flac(f) for f in flac_files(page)]))
    assert len(tape.tracks()) == 4 and plan == ()


def test_r20_a_mixed_show_leaves_out_the_track_with_no_web_copy_and_numbers_the_rest_by_place(tmp_path):
    config.optd["PLAY_LOSSLESS"] = True
    page = without(page_of("flac"), "flac-t02.mp3", "flac-t02.ogg", "flac-t03.mp3")
    second = flac_files(page)[1]  # a copy of it, listed beside it, gives the track that has FLAC only
    page["files"].insert(page["files"].index(second) + 1, derived_flac(second))
    tape, plan = planned(tmp_path, page)
    assert len(tape.tracks()) == 4
    assert [(f.name, f.card) for f in plan] == [
        ("flac-t01.mp3", "001.mp3"), ("flac-t03.ogg", "002.ogg"), ("flac-t04.mp3", "003.mp3")]


def test_r20_a_set_break_gives_no_file(tmp_path):
    name = "meta-gd1977-05-08.sbd.cantor.sacks.266.shnf.json"
    page = json.loads((FIXTURES / "artists_fixes" / name).read_text(encoding="utf-8"))
    saved = write_page(tmp_path / "page.json", page)
    record = gd_record("gd77", "1977-05-08")
    tape = favorites.build_tape("gd", record, "GratefulDead", "", str(tmp_path / "cache"), str(saved))
    breaks = [t for t in tape.tracks() if t.title.endswith("Break")]
    plan = favorites.copy_plan(tape)
    assert breaks and len(plan) == len(tape.tracks()) - len(breaks) == 25
    assert all(f.url.startswith("https://archive.org/download/gd77/") for f in plan)


def phish_plan(tmp_path, page):
    saved = write_page(tmp_path / "page.json", page)
    tape = favorites.build_tape("phishin", PHISH_RECORD, "Phish", "", str(tmp_path / "cache"), str(saved))
    return favorites.copy_plan(tape)


def test_r20_a_phish_show_copies_the_pages_mp3_addresses(tmp_path):
    plan = phish_plan(tmp_path, page_of("phish"))
    assert [f.url for f in plan] == [t["mp3"] for t in page_of("phish")["data"]["tracks"]]
    assert [f.name for f in plan] == ["1.mp3", "2.mp3", "3.mp3", "four a.mp3"]
    assert [f.card for f in plan] == ["001.mp3", "002.mp3", "003.mp3", "004.mp3"]
    assert {(f.size, f.length) for f in plan} == {(None, None)}  # the page's `size` is a duration


def test_r20_a_phish_address_that_is_not_https_stays_in_the_plan_to_be_refused(tmp_path):
    page = page_of("phish")
    for track, address in zip(page["data"]["tracks"], ["file:///etc/passwd", "http://phish.in/a.mp3", None, 7]):
        track["mp3"] = address
    assert [f.url for f in phish_plan(tmp_path, page)] == ["file:///etc/passwd", "http://phish.in/a.mp3"]


# --- stream-only: the tapes that can be copied instead ----------------------------------


def shelf(set_data, *specs):
    """Tapes of one date in the box's order, from (identifier, band, stream_only) triples."""
    return [Archivary.GDTape("unused", gd_record(i, collection=(band,) + (("stream_only",) if only else ())),
                             set_data, [band]) for i, band, only in specs]


def test_r27_a_stream_only_tape_is_never_copied_and_its_page_is_not_read(tmp_path):
    record = gd_record("sbd", collection=("GratefulDead", "stream_only"))
    tape = favorites.build_tape("gd", record, "GratefulDead", "", str(tmp_path / "cache"))
    assert favorites.copy_plan(tape) == () and not tape.meta_loaded


@pytest.mark.parametrize("others", [0, 1, 2])
def test_r27_the_candidates_are_the_bands_other_tapes_that_may_be_downloaded(set_data, others):
    specs = [("gd.sbd", "GratefulDead", True), ("gd.sbd2", "GratefulDead", True), ("kg.aud", "KingGizzard", False)]
    specs += [(f"gd.aud{n}", "GratefulDead", False) for n in range(others)]
    tapes = shelf(set_data, *specs)
    found = favorites.offline_candidates(tapes[0], tapes)
    assert [t.identifier for t in found] == [f"gd.aud{n}" for n in range(others)]


def test_r27_candidates_keep_the_boxs_order_once_each_up_to_five(set_data):
    specs = [(f"gd{n}.aud", "GratefulDead", False) for n in (7, 1, 5, 2, 9, 3)]
    tapes = shelf(set_data, ("gd.sbd", "GratefulDead", True), *specs)
    listed_twice = tapes[:2] + tapes[1:]
    found = favorites.offline_candidates(tapes[0], listed_twice)
    assert [t.identifier for t in found] == ["gd7.aud", "gd1.aud", "gd5.aud", "gd2.aud", "gd9.aud"]
    assert favorites.MAX_CANDIDATES == 5


def test_r27_a_candidate_says_whether_it_is_an_audience_or_a_matrix_tape(set_data):
    tapes = shelf(set_data, ("gd.sbd", "GratefulDead", True), ("gd1977.aud.x", "GratefulDead", False),
                  ("gd1977.mtx.x", "GratefulDead", False))
    assert [t.kind for t in favorites.offline_candidates(tapes[0], tapes)] == [showdata.AUD, showdata.MATRIX]


def test_r27_a_tape_that_may_be_downloaded_needs_no_candidate(set_data):
    tapes = shelf(set_data, ("gd.aud", "GratefulDead", False), ("gd.aud2", "GratefulDead", False))
    assert favorites.offline_candidates(tapes[0], tapes) == ()


# --- the store on the card -------------------------------------------------------------

BAND, ISO = "GratefulDead", "2001-02-03"
SIZE = 2000  # bytes of every MP3 in the fixture pages


@pytest.fixture
def cache(tmp_path):
    return tmp_path / "cache"


@pytest.fixture
def open_store(store_root, cache, clock):
    """A started store; each call is a new run of the program on the same card."""

    def make():
        store = favorites.Store(str(store_root), str(cache), clock=clock)
        store.start()
        return store

    return make


def cached_tape(cache, identifier="gd.one", date=ISO, band=BAND, stream_only=False, page="flac"):
    """A tape as the archive makes it, with its page in the item cache (`page=None`: not cached)."""
    collection = (band,) + (("stream_only",) if stream_only else ())
    record = gd_record(identifier, date, collection)
    tape = Archivary.GDTape(str(cache), dict(record), Archivary.GDSetBreaks([band]), [band])
    if page is not None:
        write_page(tape.meta_path, page_of(page))
    return tape


def folder_of(store_root, identifier="gd.one", iso=ISO):
    return store_root / "shows" / f"{iso}-{hashlib.sha256(identifier.encode()).hexdigest()[:8]}"


def index_of(store_root):
    return json.loads((store_root / "index.json").read_text(encoding="utf-8"))


def names(folder):
    return sorted(p.name for p in folder.iterdir())


def plan_of(store, entry):
    plan = favorites.copy_plan(store.tape_for(entry, offline=entry.offline is not None))
    return store.set_plan(entry, plan)


def copy_file(store, entry, card, size=SIZE):
    """What the copier does for one file."""
    part = store.part_path(entry, card)
    Path(part).write_bytes(b"x" * size)
    return store.commit_file(entry, card, size)


def copied(store, tape, files=4):
    """A favorite with its plan and its first `files` files on the card."""
    entry = plan_of(store, store.save(tape, "Test Hall"))
    for f in entry.files[:files]:
        assert copy_file(store, entry, f.card)
    return store.find(tape.artist, tape.date)


def states(store):
    return [(r.state, r.pct) for r in store.rows()]


# --- deleting a show's folder ---


def tree(root):
    return sorted(str(p.relative_to(root)) for p in root.rglob("*"))


def test_r18_a_direct_child_of_shows_is_deleted_and_a_link_inside_it_is_not_followed(tmp_path):
    shows = tmp_path / "shows"
    outside = write_page(tmp_path / "outside" / "keep.txt", "keep")
    folder = shows / "2001-02-03-0123abcd"
    write_page(folder / "001.mp3", "x")
    (folder / "linked-folder").symlink_to(outside.parent, target_is_directory=True)
    (folder / "linked-file").symlink_to(outside)
    other = write_page(shows / "2001-02-03-ffffffff" / "001.mp3", "x")
    assert favorites.delete_show_folder(str(shows), folder.name)
    assert not folder.exists() and other.read_text() == "x" and outside.read_text() == "keep"


@pytest.mark.parametrize("name", [
    "", ".", "..", "../outside", "2001-02-03-0123abcd/..", "2001-02-03-0123abcd/inner", "/", "\0",
    "2001-02-03-0123abcd\0", "notes", "2001-02-03-0123ABCD", "2001-02-03-0123abcd\n", None, 7,
])
def test_r18_only_the_name_of_a_show_folder_can_be_deleted(tmp_path, name):
    shows = tmp_path / "shows"
    write_page(shows / "2001-02-03-0123abcd" / "inner" / "001.mp3", "x")
    write_page(shows / "notes" / "mine.txt", "x")
    write_page(shows / "2001-02-03-0123ABCD" / "mine.txt", "x")
    write_page(tmp_path / "outside" / "keep.txt", "keep")
    before = tree(tmp_path)
    assert not favorites.delete_show_folder(str(shows), name)
    assert tree(tmp_path) == before


def test_r18_a_full_path_is_refused_even_to_a_real_show_folder(tmp_path):
    folder = tmp_path / "elsewhere" / "2001-02-03-0123abcd"
    write_page(folder / "001.mp3", "x")
    (tmp_path / "shows").mkdir()
    assert not favorites.delete_show_folder(str(tmp_path / "shows"), str(folder))
    assert (folder / "001.mp3").exists()


@pytest.mark.parametrize("target", ["outside", "shows/2001-02-03-ffffffff"])
def test_r18_a_link_in_shows_is_never_deleted_or_followed(tmp_path, target):
    write_page(tmp_path / target / "keep.txt", "keep")
    (tmp_path / "shows").mkdir(exist_ok=True)
    link = tmp_path / "shows" / "2001-02-03-0123abcd"
    link.symlink_to(tmp_path / target, target_is_directory=True)
    assert not favorites.delete_show_folder(str(tmp_path / "shows"), link.name)
    assert link.is_symlink() and (tmp_path / target / "keep.txt").read_text() == "keep"


def test_r18_a_file_is_not_a_show_folder_and_one_that_is_gone_is_done(tmp_path):
    shows = tmp_path / "shows"
    assert favorites.delete_show_folder(str(shows), "2001-02-03-0123abcd")
    plain = write_page(shows / "2001-02-03-0123abcd", "x")
    assert not favorites.delete_show_folder(str(shows), plain.name)
    assert plain.read_text() == "x"


# --- layout and index ---


def test_r17_no_folder_is_made_before_a_save(open_store, home):
    store = open_store()
    store.held([(BAND, ISO)])
    assert store.rows() == () and store.find(BAND, ISO) is None and not store.remove(BAND, ISO)
    assert store.next_show() is None and list(home.iterdir()) == []


def test_r17_a_store_that_was_not_started_saves_nothing(store_root, cache):
    store = favorites.Store(str(store_root), str(cache))
    assert store.save(cached_tape(cache), "Test Hall") is None
    store.held([])
    assert store.rows() == () and not store_root.exists()


def test_r17_a_save_writes_the_entry_and_the_page(open_store, cache, store_root, clock):
    tape = cached_tape(cache)
    store = open_store()
    entry = store.save(tape, "Test Hall")
    assert entry.folder == folder_of(store_root).name and store.find(BAND, ISO) == entry
    assert index_of(store_root) == {"version": 1, "entries": [{
        "band": BAND, "iso": ISO, "kind": "gd", "identifier": "gd.one", "folder": entry.folder, "record": tape.raw,
        "venue": "Test Hall", "saved_at": clock(), "candidates": [], "offline": None, "files": None, "removed": False,
    }]}
    assert names(folder_of(store_root)) == ["page.json"]
    assert json.loads((folder_of(store_root) / "page.json").read_text()) == page_of("flac")
    assert open_store().find(BAND, ISO) == entry


def test_r17_the_plan_and_the_files_on_the_card_are_still_there_after_a_restart(open_store, cache, store_root):
    store = open_store()
    entry = copied(store, cached_tape(cache), files=2)
    assert [(f.card, f.size, f.done) for f in entry.files] == [
        ("001.mp3", SIZE, True), ("002.mp3", SIZE, True), ("003.mp3", SIZE, False), ("004.mp3", SIZE, False)]
    assert index_of(store_root)["entries"][0]["files"][0] == {
        "url": "https://archive.org/download/gd.one/flac-t01.mp3", "name": "flac-t01.mp3", "card": "001.mp3",
        "size": SIZE, "length": 3, "refused": False, "done": True}
    again = open_store()
    assert again.find(BAND, ISO) == entry and again.next_show() == entry
    assert not again.fully_saved(entry) and sorted(again.saved_files(entry).values()) == [
        str(folder_of(store_root) / "001.mp3"), str(folder_of(store_root) / "002.mp3")]


def test_r17_a_save_with_no_cached_page_leaves_the_page_to_the_copier(open_store, cache, store_root):
    store = open_store()
    entry = store.save(cached_tape(cache, page=None), "Test Hall")
    assert entry and not Path(store.page_path(entry)).exists()
    assert store.put_page(entry, page_of("flac"))
    assert json.loads((folder_of(store_root) / "page.json").read_text()) == page_of("flac")


def test_r17_the_entry_is_written_before_its_folder_is_made(open_store, cache, store_root, monkeypatch):
    store = open_store()
    listed_when_made = []
    real = os.mkdir

    def mkdir(path, *args, **kwargs):
        if os.path.dirname(path).endswith("shows"):
            listed_when_made.append([e["folder"] for e in index_of(store_root)["entries"]])
        real(path, *args, **kwargs)

    monkeypatch.setattr(favorites.os, "mkdir", mkdir)
    entry = store.save(cached_tape(cache), "Test Hall")
    assert listed_when_made == [[entry.folder]]


def test_r17_index_and_pages_are_synced_renamed_and_the_folder_synced(open_store, cache, monkeypatch):
    store = open_store()
    tape = cached_tape(cache)
    calls = []
    real_sync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(favorites.os, "fsync", lambda fd: (calls.append("sync"), real_sync(fd)))
    monkeypatch.setattr(favorites.os, "replace", lambda a, b: (calls.append(os.path.basename(b)), real_replace(a, b)))
    store.save(tape, "Test Hall")
    assert calls == ["sync", "index.json", "sync", "sync", "page.json", "sync"]


@pytest.mark.parametrize("call", ["fsync", "replace"])
def test_r17_a_save_that_cannot_be_written_saves_nothing(open_store, cache, store_root, monkeypatch, call):
    store = open_store()
    store.save(cached_tape(cache), "Test Hall")
    old = (store_root / "index.json").read_bytes()

    def fail(*args):
        raise OSError("the card went away")

    with monkeypatch.context() as patch:
        patch.setattr(favorites.os, call, fail)
        assert store.save(cached_tape(cache, "gd.two", "2001-02-04"), "Hall") is None
    assert store.find(BAND, "2001-02-04") is None and len(store.rows()) == 1
    assert (store_root / "index.json").read_bytes() == old
    assert names(store_root) == ["index.json", "shows"] and len(names(store_root / "shows")) == 1


def test_r17_part_files_are_deleted_at_start_and_nothing_else(open_store, cache, store_root, tmp_path):
    entry = copied(open_store(), cached_tape(cache), files=1)
    folder = folder_of(store_root)
    unlisted = write_page(store_root / "shows" / "2001-02-09-0123abcd" / "001.mp3", "x").parent
    outside = write_page(tmp_path / "outside" / "keep.part", "keep")
    (store_root / "shows" / "2001-02-08-0123abcd").symlink_to(outside.parent, target_is_directory=True)
    for path in (store_root / "index.json.part", folder / "002.mp3.part", unlisted / "001.mp3.part"):
        path.write_text("half")
    store = open_store()
    assert names(store_root) == ["index.json", "shows"] and names(folder) == ["001.mp3", "page.json"]
    assert names(unlisted) == ["001.mp3"] and outside.read_text() == "keep"
    assert store.find(BAND, ISO) == entry


def card_with_a_copy(open_store, cache, store_root):
    copied(open_store(), cached_tape(cache))
    return {p.name: p.read_bytes() for p in folder_of(store_root).iterdir()}


@pytest.mark.parametrize("broken", [
    None, "", '{"version": 1, "entr', "[]", '{"version": 2, "entries": []}', '{"entries": []}',
    '{"version": true, "entries": []}', '{"version": 1, "entries": {}}', b"\xff\xfe\x00",
], ids=["missing", "empty", "cut", "wrong-type", "newer", "no-version", "bool-version", "entries-type", "not-text"])
def test_r17_a_broken_or_missing_index_never_loses_a_copy(open_store, cache, store_root, broken, caplog):
    copy = card_with_a_copy(open_store, cache, store_root)
    index = store_root / "index.json"
    if broken is None:
        index.unlink()
    elif isinstance(broken, bytes):
        index.write_bytes(broken)
    else:
        index.write_text(broken)
    old = None if broken is None else index.read_bytes()

    def all_there():
        return {p.name: p.read_bytes() for p in folder_of(store_root).iterdir()} == copy

    with caplog.at_level(logging.INFO, logger=favorites.logger.name):
        store = open_store()
    assert store.rows() == () and all_there() and not index.exists()
    assert "1 folder" in caplog.text
    if old is not None:
        assert (store_root / "index.json.broken-1").read_bytes() == old
    assert store.save(cached_tape(cache, "gd.two", "2001-02-04"), "Hall") and all_there()
    store = open_store()
    store.held([])
    assert len(store.rows()) == 1 and all_there()


def test_r17_a_second_broken_index_does_not_replace_the_first(open_store, store_root):
    store_root.mkdir(parents=True)
    for text in ("one", "two"):
        (store_root / "index.json").write_text(text)
        open_store()
    assert [(store_root / f"index.json.broken-{n}").read_text() for n in (1, 2)] == ["one", "two"]


@pytest.mark.parametrize("failing", ["rename", "read"])
def test_r17_an_index_that_cannot_be_set_aside_or_read_is_left_alone(open_store, cache, store_root, monkeypatch,
                                                                     failing):
    copy = card_with_a_copy(open_store, cache, store_root)
    index = store_root / "index.json"
    if failing == "rename":
        index.write_text("broken")

        def fail(*args):
            raise OSError("read-only")

        monkeypatch.setattr(favorites.os, "rename", fail)
    else:
        index.unlink()
        index.mkdir()  # reading it fails, whoever runs the test
    before = tree(store_root)
    store = open_store()
    assert store.rows() == () and store.save(cached_tape(cache, "gd.two", "2001-02-04"), "Hall") is None
    store.held([])
    assert tree(store_root) == before and copy.keys() == {p.name for p in folder_of(store_root).iterdir()}


@pytest.mark.parametrize("change", [
    {"folder": "../../outside"}, {"kind": "plex"}, {"iso": "soon"}, {"record": None}, {"removed": "yes"},
    {"files": [{"card": "../x"}]}, {"offline": 3}, {"venue": None}, {"band": ""}, {"saved_at": "now"},
])
def test_r17_a_bad_entry_is_skipped_and_written_back_as_it_was(open_store, cache, store_root, change):
    copy = card_with_a_copy(open_store, cache, store_root)
    data = index_of(store_root)
    bad = {**data["entries"][0], "removed": True, **change}  # even marked removed, nothing of it is deleted
    (store_root / "index.json").write_text(json.dumps({"version": 1, "entries": [bad, "junk"]}))
    store = open_store()
    assert store.rows() == ()
    assert store.save(cached_tape(cache, "gd.two", "2001-02-04"), "Hall")
    for _ in range(2):
        store = open_store()
        store.held([])
    assert index_of(store_root)["entries"][:2] == [bad, "junk"] and len(store.rows()) == 1
    assert {p.name: p.read_bytes() for p in folder_of(store_root).iterdir()} == copy


def test_r17_a_second_entry_for_a_key_is_treated_as_bad(open_store, cache, store_root):
    open_store().save(cached_tape(cache), "Test Hall")
    data = index_of(store_root)
    second = {**data["entries"][0], "venue": "Other"}
    (store_root / "index.json").write_text(json.dumps({"version": 1, "entries": data["entries"] + [second]}))
    store = open_store()
    assert [r.venue for r in store.rows()] == ["Test Hall"]


def test_r17_a_folder_no_entry_names_is_kept_and_counted(open_store, store_root, caplog):
    for name in ("2001-02-09-0123abcd", "2001-02-09-ffffffff", "my own notes"):
        write_page(store_root / "shows" / name / "001.mp3", "x")
    with caplog.at_level(logging.INFO, logger=favorites.logger.name):
        for _ in range(2):
            open_store().held([])
    assert caplog.text.count("3 folders") == 2 and "2001-02-09" not in caplog.text
    assert len(names(store_root / "shows")) == 3


@pytest.mark.parametrize("damage", ["short", "long", "gone", "linked"])
def test_r17_a_file_of_the_wrong_size_is_copied_again(open_store, cache, store_root, tmp_path, damage):
    copied(open_store(), cached_tape(cache))
    path = folder_of(store_root) / "002.mp3"
    if damage == "gone":
        path.unlink()
    elif damage == "linked":
        path.unlink()
        path.symlink_to(write_page(tmp_path / "elsewhere", "x" * SIZE))
    else:
        path.write_bytes(b"x" * (SIZE - 1 if damage == "short" else SIZE + 1))
    store = open_store()
    entry = store.find(BAND, ISO)
    assert [f.done for f in entry.files] == [True, False, True, True]
    assert states(store) == [("saving", 75)] and store.next_show() == entry
    assert str(path) not in store.saved_files(entry).values()


def test_r17_saving_a_show_with_an_unlisted_copy_copies_its_files_anew(open_store, cache, store_root):
    card_with_a_copy(open_store, cache, store_root)
    (store_root / "index.json").unlink()
    store = open_store()
    entry = plan_of(store, store.save(cached_tape(cache), "Test Hall"))
    assert entry.folder == folder_of(store_root).name and not any(f.done for f in entry.files)
    assert states(store) == [("waiting", 0)] and store.saved_files(entry) == {}


# --- one per key ---


def test_r1_a_second_save_of_a_key_changes_nothing(open_store, cache, store_root, clock):
    store = open_store()
    first = store.save(cached_tape(cache), "Test Hall")
    before = (store_root / "index.json").read_bytes()
    clock.advance(60)
    for tape in (cached_tape(cache), cached_tape(cache, "gd.other")):
        assert store.save(tape, "Another Hall") == first
    assert (store_root / "index.json").read_bytes() == before and len(store.rows()) == 1
    assert names(store_root / "shows") == [first.folder]


def test_r1_two_bands_on_one_date_are_two_favorites_newest_first(open_store, cache):
    store = open_store()
    store.save(cached_tape(cache, "gd.one"), "Test Hall")
    store.save(cached_tape(cache, "kg.one", band="KingGizzard"), "The Hall")
    assert [(r.band, r.iso, r.venue) for r in store.rows()] == [
        ("KingGizzard", ISO, "The Hall"), (BAND, ISO, "Test Hall")]
    assert store.find(BAND, ISO).identifier == "gd.one" and store.find("KingGizzard", ISO).identifier == "kg.one"


def test_r1_a_tape_with_no_record_or_no_date_cannot_be_saved(open_store, cache, store_root):
    store = open_store()
    local = types.SimpleNamespace(raw=None, artist=BAND, date=ISO, identifier="x")
    odd = cached_tape(cache)
    odd.date = "2001"
    assert store.save(local, "Hall") is None and store.save(odd, "Hall") is None
    assert store.rows() == () and not store_root.exists()


def test_r1_a_phish_tape_is_saved_with_its_page(open_store, cache, store_root):
    tape = Archivary.PhishinTape(str(cache), dict(PHISH_RECORD), None)
    write_page(tape.meta_path, page_of("phish"))
    store = open_store()
    entry = store.save(tape, tape.venue())
    assert (entry.kind, entry.band, entry.iso, entry.identifier) == ("phishin", "Phish", "1997-11-22", "phishin_42")
    assert len(plan_of(store, entry).files) == 4
    assert str(tape.apikey) not in (store_root / "index.json").read_text()


# --- when files go ---


def test_r19_remove_takes_the_row_away_and_the_files_stay_while_held(open_store, cache, store_root):
    store = open_store()
    copied(store, cached_tape(cache))
    store.held([(BAND, ISO)])
    assert store.remove(BAND, ISO) and not store.remove(BAND, ISO)
    assert store.rows() == () and store.find(BAND, ISO) is None
    assert index_of(store_root)["entries"][0]["removed"]
    assert len(names(folder_of(store_root))) == 5  # remove alone deletes nothing
    store.held([(BAND, ISO), (BAND, "2001-02-04")])
    assert folder_of(store_root).exists()
    store.held([(BAND, "2001-02-04")])
    assert not folder_of(store_root).exists() and index_of(store_root)["entries"] == []


def test_r19_a_removed_show_goes_at_the_next_start(open_store, cache, store_root):
    store = open_store()
    copied(store, cached_tape(cache))
    store.held([(BAND, ISO)])
    store.remove(BAND, ISO)
    open_store()
    assert not folder_of(store_root).exists() and index_of(store_root)["entries"] == []


def test_r19_saving_the_same_tape_again_brings_it_back_with_its_files(open_store, cache, clock):
    store = open_store()
    first = copied(store, cached_tape(cache))
    store.save(cached_tape(cache, "gd.two", "2001-02-04"), "Hall")
    store.held([(BAND, ISO)])
    store.remove(BAND, ISO)
    clock.advance(60)
    again = store.save(cached_tape(cache), "Test Hall")
    assert again.files == first.files and not again.removed and again.saved_at == clock()
    assert [r.iso for r in store.rows()] == [ISO, "2001-02-04"] and states(store)[0] == ("saved", 0)
    store.held([])
    assert len(store.saved_files(again)) == 4


def test_r19_another_tape_of_a_removed_show_gets_a_new_entry(open_store, cache, store_root):
    store = open_store()
    copied(store, cached_tape(cache))
    store.held([(BAND, ISO)])
    store.remove(BAND, ISO)
    entry = store.save(cached_tape(cache, "gd.other"), "Test Hall")
    assert entry.identifier == "gd.other" and entry.files is None
    assert [e["removed"] for e in index_of(store_root)["entries"]] == [True, False]
    store.held([])
    assert not folder_of(store_root).exists() and folder_of(store_root, "gd.other").exists()
    assert [e["identifier"] for e in index_of(store_root)["entries"]] == ["gd.other"]


def test_r19_a_folder_is_kept_while_another_entry_names_it(open_store, cache, store_root):
    store = open_store()
    copied(store, cached_tape(cache, "shared"))
    second = store.save(cached_tape(cache, "shared", band="DeadAndCompany"), "Test Hall")
    assert second.folder == folder_of(store_root, "shared").name and len(store.saved_files(second)) == 4
    store.remove(BAND, ISO)
    store.held([])
    assert len(names(folder_of(store_root, "shared"))) == 5
    assert [e["band"] for e in index_of(store_root)["entries"]] == ["DeadAndCompany"]
    store.remove("DeadAndCompany", ISO)
    store.held([])
    assert not folder_of(store_root, "shared").exists()


def test_r19_nothing_is_deleted_until_the_removal_is_on_the_card(open_store, cache, store_root, monkeypatch):
    store = open_store()
    copied(store, cached_tape(cache))

    def fail(*args):
        raise OSError("read-only")

    with monkeypatch.context() as patch:
        patch.setattr(favorites.os, "replace", fail)
        assert store.remove(BAND, ISO) and store.rows() == ()
        store.held([])
        assert len(names(folder_of(store_root))) == 5
    store.held([])
    assert not folder_of(store_root).exists()


def test_r19_a_folder_that_cannot_be_deleted_keeps_its_entry(open_store, cache, store_root, monkeypatch, caplog):
    store = open_store()
    copied(store, cached_tape(cache))
    store.remove(BAND, ISO)

    def fail(path, *args, **kwargs):
        raise PermissionError(f"no: {path}")

    with monkeypatch.context() as patch:
        patch.setattr(favorites.shutil, "rmtree", fail)
        store.held([])
    assert index_of(store_root)["entries"][0]["removed"] and folder_of(store_root).exists()
    assert "PermissionError" in caplog.text and str(store_root) not in caplog.text
    store.held([])
    assert not folder_of(store_root).exists() and index_of(store_root)["entries"] == []


def test_r18_a_link_where_a_shows_folder_goes_is_not_written_through_or_deleted(open_store, cache, store_root,
                                                                                tmp_path):
    outside = write_page(tmp_path / "outside" / "keep.txt", "keep").parent
    (store_root / "shows").mkdir(parents=True)
    folder_of(store_root).symlink_to(outside, target_is_directory=True)
    store = open_store()
    entry = store.save(cached_tape(cache), "Test Hall")
    assert entry and not store.put_page(entry, page_of("flac"))
    entry = store.set_plan(entry, favorites.copy_plan(cached_tape(cache)))
    assert store.part_path(entry, "001.mp3") is None and store.saved_files(entry) == {}
    assert names(outside) == ["keep.txt"]
    store.remove(BAND, ISO)
    store.held([])
    open_store()
    assert folder_of(store_root).is_symlink() and (outside / "keep.txt").read_text() == "keep"


def test_r19_a_copy_in_progress_of_a_removed_show_stops(open_store, cache, store_root):
    store = open_store()
    entry = plan_of(store, store.save(cached_tape(cache), "Test Hall"))
    part = Path(store.part_path(entry, "001.mp3"))
    part.write_bytes(b"x" * SIZE)
    store.held([(BAND, ISO)])
    store.remove(BAND, ISO)
    assert store.current(entry) is None and store.next_show() is None
    assert not store.commit_file(entry, "001.mp3", SIZE) and not (part.parent / "001.mp3").exists()
    store.held([])
    assert store.part_path(entry, "001.mp3") is None and not store.put_page(entry, page_of("flac"))
    assert store.set_plan(entry, ()) is None and not folder_of(store_root).exists()


# --- card names ---


HOSTILE = ["a/b.mp3", "../../escape.mp3", "/etc/passwd.mp3", "nul\0.mp3", "x" * 300 + ".mp3", "dup.mp3", "dup.mp3",
           "no-extension", ".."]


def test_r18_no_name_from_a_server_is_part_of_a_card_path(open_store, cache, store_root, tmp_path):
    identifier = "../../up/and.away"
    tape = favorites.build_tape("gd", gd_record(identifier), BAND, "", str(cache))
    plan = tuple(favorites.CopyFile(f"https://archive.org/download/x/{n}", name, f"{n:03d}.mp3", SIZE, 3)
                 for n, name in enumerate(HOSTILE, 1))
    store = open_store()
    entry = store.set_plan(store.save(tape, "Hall"), plan)
    for f in entry.files:
        assert copy_file(store, entry, f.card)
    folder = folder_of(store_root, identifier)
    assert names(folder) == [f"{n:03d}.mp3" for n in range(1, len(HOSTILE) + 1)]
    assert sorted(store.saved_files(entry).values()) == [str(folder / n) for n in names(folder)]
    assert [f.name for f in open_store().find(BAND, ISO).files] == HOSTILE
    assert names(tmp_path) == ["home"]


@pytest.mark.parametrize("card", ["../001.mp3", "001.mp3/x", "1.mp3", "001.flac", "name.mp3", "001.mp3\n", ""])
def test_r18_a_card_name_that_is_not_a_number_is_refused(open_store, cache, card):
    store = open_store()
    entry = store.save(cached_tape(cache), "Hall")
    with pytest.raises(ValueError):
        store.set_plan(entry, [favorites.CopyFile("https://x/a", "a", card, 1, 1)])
    assert store.part_path(entry, card) is None


# --- row states ---


def test_r26_a_show_goes_from_waiting_through_saving_to_saved(open_store, cache):
    store = open_store()
    entry = store.save(cached_tape(cache), "Test Hall")
    assert store.rows() == (favorites.FavRow(BAND, ISO, "Test Hall", "waiting", 0),)
    entry = plan_of(store, entry)
    assert states(store) == [("waiting", 0)]
    store.progress(entry, 1)
    assert states(store) == [("saving", 0)]
    store.progress(entry, SIZE - 1)
    assert states(store) == [("saving", 24)]
    assert copy_file(store, entry, "001.mp3")
    assert states(store) == [("saving", 25)]
    for card in ("002.mp3", "003.mp3"):
        copy_file(store, entry, card)
    store.progress(entry, SIZE)  # the whole last file is there but not yet renamed
    assert states(store) == [("saving", 99)]
    copy_file(store, entry, "004.mp3")
    assert states(store) == [("saved", 0)] and store.next_show() is None
    assert store.fully_saved(store.current(entry))


def test_r26_with_a_size_unknown_the_share_is_files_of_files(open_store, cache):
    tape = Archivary.PhishinTape(str(cache), dict(PHISH_RECORD), None)
    write_page(tape.meta_path, page_of("phish"))
    store = open_store()
    entry = plan_of(store, store.save(tape, "Hampton"))
    assert states(store) == [("waiting", 0)]
    store.progress(entry, 10)
    assert states(store) == [("saving", 0)]
    copy_file(store, entry, "001.mp3", size=123)
    assert states(store) == [("saving", 25)]


def test_r26_a_refused_file_keeps_the_show_short_of_saved_until_the_next_start(open_store, cache):
    store = open_store()
    entry = copied(store, cached_tape(cache), files=3)
    store.refuse_file(entry, "004.mp3")
    assert states(store) == [("saving", 75)] and store.next_show() is None
    assert store.current(entry).files[3].refused and not store.fully_saved(store.current(entry))
    assert open_store().next_show().files[3].refused is False


def test_r26_a_full_card_lasts_until_a_removal_or_the_next_start(open_store, cache):
    store = open_store()
    first = plan_of(store, store.save(cached_tape(cache), "Test Hall"))
    store.save(cached_tape(cache, "gd.two", "2001-02-04"), "Hall")
    store.set_full(first)
    assert states(store) == [("waiting", 0), ("full", 0)] and store.next_show().identifier == "gd.two"
    store.remove(BAND, "2001-02-04")
    assert states(store) == [("full", 0)]
    store.held([])  # its files are gone, so there may be room again
    assert states(store) == [("waiting", 0)] and store.next_show() == first
    store.set_full(first)
    assert states(open_store()) == [("waiting", 0)]


def test_r26_a_show_with_nothing_to_copy_streams_only(open_store, cache):
    store = open_store()
    store.set_plan(store.save(cached_tape(cache), "Test Hall"), ())
    store.save(cached_tape(cache, "gd.sbd", "2001-02-04", stream_only=True), "Hall")
    assert states(store) == [("streams", 0), ("streams", 0)] and store.next_show() is None
    assert not store.fully_saved(store.find(BAND, ISO))


def test_r26_a_show_set_aside_waits_or_streams_until_the_next_start(open_store, cache):
    store = open_store()
    audience = cached_tape(cache, "gd.aud")
    store.save(cached_tape(cache), "Test Hall")
    stream = store.save(cached_tape(cache, "gd.sbd", "2001-02-04", stream_only=True), "Hall", [audience])
    store.skip(store.find(BAND, ISO))
    store.skip(stream, streams=True)
    assert states(store) == [("streams", 0), ("waiting", 0)] and store.next_show() is None
    again = open_store()
    assert states(again) == [("waiting", 0), ("waiting", 0)] and again.next_show().iso == ISO


def test_r26_the_offline_tape_is_the_one_copied_for_a_stream_only_favorite(open_store, cache, store_root):
    store = open_store()
    saved = cached_tape(cache, "gd.sbd", stream_only=True)
    candidates = [cached_tape(cache, f"gd.aud{n}") for n in range(7)]
    entry = store.save(saved, "Test Hall", candidates)
    assert [r["identifier"] for r in entry.candidates] == [f"gd.aud{n}" for n in range(5)]
    assert entry.stream_only and entry.offline is None and store.tape_for(entry, offline=True) is None
    assert states(store) == [("waiting", 0)]
    entry = store.set_offline(entry, 1)
    assert store.put_page(entry, page_of("flac"), offline=True)
    entry = plan_of(store, entry)
    for f in entry.files:
        copy_file(store, entry, f.card)
    assert states(store) == [("saved", 0)]
    assert names(folder_of(store_root, "gd.sbd")) == [
        "001.mp3", "002.mp3", "003.mp3", "004.mp3", "offline.json", "page.json"]
    entry = open_store().find(BAND, ISO)
    offline, original = store.tape_for(entry, offline=True), store.tape_for(entry)
    assert (offline.identifier, offline.stream_only(), original.identifier) == ("gd.aud1", False, "gd.sbd")
    assert original.saved is None and offline.saved == store.saved_files(entry)
    assert set(offline.saved) == {t.files[0]["url"].replace(".ogg", ".mp3") for t in offline.tracks()}


def test_r26_the_next_candidate_starts_with_nothing_copied(open_store, cache):
    store = open_store()
    saved = cached_tape(cache, "gd.sbd", stream_only=True)
    entry = store.save(saved, "Hall", [cached_tape(cache, "gd.aud0"), cached_tape(cache, "gd.aud1")])
    entry = store.set_offline(entry, 0)
    assert store.put_page(entry, page_of("flac"), offline=True)
    entry = plan_of(store, entry)
    copy_file(store, entry, "001.mp3")
    moved = store.set_offline(store.current(entry), 1)
    assert moved.files is None and moved.offline == 1 and states(store) == [("waiting", 0)]


# --- the tape of a favorite ---


def test_r17_a_favorite_loads_from_the_card_with_the_item_cache_gone(open_store, cache, store_root):
    store = open_store()
    entry = copied(store, cached_tape(cache), files=2)
    shutil.rmtree(cache)
    tape = store.tape_for(entry)
    assert [t.title for t in tape.tracks()] == TITLES and tape.venue() == "Test Hall" and not cache.exists()
    urls = [f["url"] for t in tape.tracks() for f in t.files if f["url"] in tape.saved]
    assert [tape.saved[u] for u in urls] == [str(folder_of(store_root) / f"00{n}.mp3") for n in (1, 2)]


def test_r17_a_record_that_makes_no_tape_gives_none(open_store, cache, store_root, caplog):
    open_store().save(cached_tape(cache), "Test Hall")
    index = index_of(store_root)
    index["entries"][0]["record"] = {"identifier": "gd.one"}
    (store_root / "index.json").write_text(json.dumps(index), encoding="utf-8")
    store = open_store()
    assert store.tape_for(store.find(BAND, ISO)) is None
    assert "building a tape" in caplog.text


def test_r17_a_snapshot_taken_before_the_copy_still_gives_the_saved_files(open_store, cache):
    store = open_store()
    early = store.save(cached_tape(cache), "Test Hall")
    for f in plan_of(store, early).files:
        copy_file(store, early, f.card)
    assert early.files is None and store.fully_saved(early)
    assert len(store.saved_files(early)) == 4 and store.tape_for(early).saved == store.saved_files(early)
    store.held([(BAND, ISO)])
    store.remove(BAND, ISO)
    assert len(store.saved_files(early)) == 4  # a player still reads them
    store.held([])
    assert store.saved_files(early) == {} and not store.fully_saved(early)


# --- two threads ---


def test_r19_saving_and_removing_beside_a_copy_keeps_the_index_whole(open_store, cache, store_root):
    store = open_store()
    entry = plan_of(store, store.save(cached_tape(cache), "Test Hall"))
    other = cached_tape(cache, "gd.two", "2001-02-04")
    failures = []

    def copier():
        try:
            for _ in range(10):
                for f in entry.files:
                    copy_file(store, entry, f.card)
        except Exception as error:  # an assert in a thread would be lost
            failures.append(error)

    thread = threading.Thread(target=copier)
    thread.start()
    for _ in range(10):
        store.save(other, "Hall")
        store.rows()
        store.remove(BAND, "2001-02-04")
        store.held([])
    thread.join(10)
    assert not thread.is_alive() and not failures
    assert open_store().fully_saved(store.find(BAND, ISO)) and len(index_of(store_root)["entries"]) == 1


# --- the copier ---

RESERVE = 2_000_000_000
SHOW_BYTES = 4 * SIZE  # the four MP3s of a fixture page
OTHER = "2001-02-04"


class Rig:
    """A store and copiers on the fake archive. `run` copies on the test's own thread until there is
    nothing left to do; no wait is real, each one is listed in `waits` and moves the fake clock."""

    def __init__(self, store, fake, clock):
        self.store, self.fake, self.clock = store, fake, clock
        self.posts = []  # (time, rows)
        self.waits = []
        self.free = RESERVE + 10 ** 9
        self.on_wait = lambda: None
        self.limit = 30  # waits, after which a copier that would go on for ever is stopped
        self.running = None

    def copier(self, **changes):
        args = dict(scheme="http", host="127.0.0.1", archive=self.fake.base, phish=self.fake.base, clock=self.clock,
                    wait=self._wait, free=lambda: self.free)
        args.update(changes)
        self.running = favorites.Copier(self.store, self._post, **args)
        return self.running

    def run(self, **changes):
        self.copier(**changes).run()

    def _post(self, message):
        assert message[0] == "favorites"
        self.posts.append((self.clock(), message[1]))

    def _wait(self, seconds):
        if seconds is None:
            self.running.stop()
            return
        self.waits.append(seconds)
        self.clock.sleep(seconds)
        self.on_wait()
        if len(self.waits) >= self.limit:
            self.running.stop()

    def save(self, identifier="gd.one", date=ISO, page="flac", serve=True, **how):
        cache = Path(self.store.dbpath)
        entry = self.store.save(cached_tape(cache, identifier, date, **how, page=page), "Test Hall")
        if serve:
            self.fake.serve_item(identifier, page_of("flac"))
        return entry

    def asked(self, prefix="/download/"):
        return [path[len(prefix):] for _, path, _ in self.fake.requests if path.startswith(prefix)]


@pytest.fixture
def rig(open_store, fake_archive, clock):
    return Rig(open_store(), fake_archive, clock)


def mp3s(identifier="gd.one"):
    return [f"{identifier}/flac-t0{n}.mp3" for n in (1, 2, 3, 4)]


def reply(rig, n, identifier="gd.one", body=b"x" * SIZE, **how):
    """Change what the n-th MP3 of a show answers."""
    rig.fake.file(identifier, f"flac-t0{n}.mp3", body, **how)


def https_to_fake(monkeypatch, fake):
    """Connect every https address to the fake, so the copier runs with the scheme it has on the box."""
    port = int(fake.base.rsplit(":", 1)[1])
    monkeypatch.setattr(favorites.Copier, "_connection",
                        lambda self, parts: http.client.HTTPConnection("127.0.0.1", port, timeout=2))


def save_phish(rig, addresses=None):
    """The phish favorite, its page in the item cache; by default its four files are on the fake."""
    page = page_of("phish")
    if addresses is None:
        addresses = [f"{rig.fake.base}/audio/{n}.mp3" for n in range(4)]
        for n in range(4):
            rig.fake.replies[f"/audio/{n}.mp3"] = dict(body=b"x" * SIZE)
    for track, address in zip(page["data"]["tracks"], addresses):
        track["mp3"] = address
    tape = favorites.build_tape("phishin", PHISH_RECORD, "Phish", "", rig.store.dbpath)
    write_page(tape.meta_path, page)
    return rig.store.save(tape, "Hampton, VA"), page


def test_r21_shows_are_copied_one_file_at_a_time_in_the_order_saved(rig, store_root):
    rig.save("gd.two", OTHER)
    rig.save("gd.one")
    rig.run()
    assert rig.asked() == mp3s("gd.two") + mp3s("gd.one") and rig.waits == []
    assert states(rig.store) == [("saved", 0), ("saved", 0)]
    assert names(folder_of(store_root)) == ["001.mp3", "002.mp3", "003.mp3", "004.mp3", "page.json"]
    assert (folder_of(store_root) / "001.mp3").read_bytes() == b"x" * SIZE


def test_r21_a_save_asks_for_nothing_and_the_copier_fetches_a_page_the_cache_lacks(rig, store_root):
    entry = rig.save(page=None)
    assert rig.fake.requests == [] and not (folder_of(store_root) / "page.json").exists()
    rig.run()
    assert rig.asked("/metadata/") == ["gd.one"] and rig.store.fully_saved(entry)
    assert json.loads((folder_of(store_root) / "page.json").read_text()) == page_of("flac")


def test_r21_no_request_and_no_read_holds_the_stores_lock(rig, monkeypatch):
    rig.save(page=None)
    held = []
    answer, read = rig.fake._answer, favorites.Copier._read

    def spy_answer(handler):
        held.append(rig.store._lock.locked())
        answer(handler)

    def spy_read(copier, response):
        held.append(rig.store._lock.locked())
        return read(copier, response)

    rig.fake._answer = spy_answer
    monkeypatch.setattr(favorites.Copier, "_read", spy_read)
    rig.run()
    assert len(held) > 10 and not any(held)


def test_r21_the_thread_is_a_daemon_named_fav_copier_woken_by_wake_and_ended_by_stop(rig):
    saved = threading.Event()

    def post(message):
        if message[1][0].state == "saved":
            saved.set()

    copier = favorites.Copier(rig.store, post, scheme="http", host="127.0.0.1", archive=rig.fake.base,
                              free=lambda: rig.free)
    copier.start()
    thread = copier._thread
    assert (thread.name, thread.daemon) == ("fav-copier", True)
    rig.save()
    copier.wake()
    assert saved.wait(1)
    copier.stop()
    assert not thread.is_alive() and "fav-copier" not in [t.name for t in threading.enumerate()]


def test_r21_stop_ends_a_copy_that_is_waiting_in_a_read(rig, store_root):
    rig.save()
    reply(rig, 1, body=b"x" * 200_000, hold=threading.Event())  # half is sent, then nothing
    saving = threading.Event()

    def post(message):
        if message[1][0].state == "saving":  # the first piece is in, so the next read waits for the server
            saving.set()

    copier = favorites.Copier(rig.store, post, scheme="http", host="127.0.0.1", archive=rig.fake.base,
                              free=lambda: rig.free)
    copier.start()
    assert saving.wait(1)
    began = time.monotonic()
    copier.stop()
    assert time.monotonic() - began < 1 and not copier._thread.is_alive()
    assert "001.mp3" not in names(folder_of(store_root))


def test_r21_stop_ends_a_wait_between_tries(rig):
    rig.save()
    reply(rig, 1, status=503)
    asked = threading.Event()
    answer = rig.fake._answer

    def spy(handler):
        answer(handler)
        asked.set()

    rig.fake._answer = spy
    copier = favorites.Copier(rig.store, lambda message: None, scheme="http", host="127.0.0.1",
                              archive=rig.fake.base, free=lambda: rig.free)
    copier.start()
    assert asked.wait(1)
    copier.stop()
    assert not copier._thread.is_alive()


def test_r21_a_stopped_copier_does_not_start(rig):
    copier = rig.copier()
    copier.stop()
    copier.start()
    assert copier._thread is None


@pytest.mark.parametrize("platform, calls", [("linux", [10]), ("darwin", [])])
def test_r21_the_thread_lowers_its_own_priority_where_that_is_per_thread(rig, monkeypatch, platform, calls):
    niced = []
    monkeypatch.setattr(favorites.sys, "platform", platform)
    monkeypatch.setattr(favorites.os, "nice", niced.append)
    favorites._lower_priority()
    assert niced == calls


def test_r22_names_are_percent_encoded_and_no_compression_is_asked_for(rig):
    page = page_of("flac")
    mp3 = [f for f in page["files"] if f["format"] == "VBR MP3"]
    for f, name in zip(mp3, ["a b.mp3", "c#d?.mp3", "100%.mp3", "caf\u00e9.mp3"]):
        f["name"] = name
        rig.fake.file("gd.one", name, b"x" * SIZE)
    write_page(cached_tape(Path(rig.store.dbpath), page=None).meta_path, page)
    entry = rig.save(page=None, serve=False)
    rig.run()
    assert rig.asked() == ["gd.one/a%20b.mp3", "gd.one/c%23d%3F.mp3", "gd.one/100%25.mp3", "gd.one/caf%C3%A9.mp3"]
    assert rig.store.fully_saved(entry)
    assert {headers["Accept-Encoding"] for _, _, headers in rig.fake.requests} == {"identity"}


def test_r22_an_address_that_is_not_https_is_refused_with_no_request(rig):
    entry, _ = save_phish(rig, ["file:///etc/passwd", "http://phish.in/a.mp3", "ftp://phish.in/b", "https://[bad"])
    rig.run(scheme="https", host=None)
    assert rig.fake.requests == [] and rig.waits == []  # the harness also refuses any look-up
    assert [f.refused for f in rig.store.current(entry).files] == [True] * 4


def test_r22_the_connection_for_https_checks_the_certificate(rig):
    copier = rig.copier(scheme="https", host=None)
    connection = copier._connection(copier._parts("https://archive.org/x"))
    assert isinstance(connection, http.client.HTTPSConnection) and (connection.host, connection.port) == (
        "archive.org", 443)
    assert connection._context.check_hostname and connection._context.verify_mode == favorites.ssl.CERT_REQUIRED
    assert connection.timeout == favorites.CONNECT_TIMEOUT


@pytest.mark.parametrize("target", [
    "http://archive.org/download/gd.one/elsewhere", "file:///etc/passwd", "ftp://archive.org/x"])
def test_r22_a_redirect_away_from_https_is_refused(rig, monkeypatch, target):
    https_to_fake(monkeypatch, rig.fake)
    entry = rig.save()
    rig.fake.file("gd.one", "elsewhere", b"x" * SIZE)
    reply(rig, 1, location=target)
    rig.run(scheme="https", host=None, archive="https://archive.org")
    assert rig.asked() == mp3s()  # the target was never asked for
    assert [f.refused for f in rig.store.current(entry).files] == [True, False, False, False]


def test_r22_a_redirect_to_another_host_than_the_allowed_one_is_refused(rig):
    entry = rig.save()
    rig.fake.file("gd.one", "elsewhere", b"x" * SIZE)
    reply(rig, 1, location=rig.fake.url("gd.one", "elsewhere").replace("127.0.0.1", "localhost"))
    rig.run()
    assert rig.asked() == mp3s() and rig.store.current(entry).files[0].refused


@pytest.mark.parametrize("hops, copied_file", [(5, True), (6, False)])
def test_r22_at_most_five_redirects_are_followed(rig, hops, copied_file):
    entry = rig.save()
    reply(rig, 1, location="hop1")
    for n in range(1, hops):
        rig.fake.file("gd.one", f"hop{n}", location=f"/download/gd.one/hop{n + 1}")
    rig.fake.file("gd.one", f"hop{hops}", b"x" * SIZE)
    rig.run()
    first = rig.store.current(entry).files[0]
    assert (first.done, first.refused) == (copied_file, not copied_file)
    assert len([p for p in rig.asked() if "/hop" in p]) == min(hops, 5)


@pytest.mark.parametrize("how", [dict(cut=True), dict(length=False), dict(body=b"")])
def test_r22_a_file_of_the_wrong_length_is_tried_three_times_then_left(rig, store_root, how):
    entry = rig.save()
    reply(rig, 2, **how)
    rig.run()
    assert rig.asked().count("gd.one/flac-t02.mp3") == 3 and rig.waits == [5, 10]
    assert [f.done for f in rig.store.current(entry).files] == [True, False, True, True]
    assert rig.store.current(entry).files[1].refused and "002.mp3" not in names(folder_of(store_root))
    assert states(rig.store) == [("saving", 75)]


def test_r22_a_file_cut_once_is_copied_whole_on_the_next_try(rig, store_root):
    entry = rig.save()
    reply(rig, 1, cut=True)
    rig.on_wait = lambda: reply(rig, 1)
    rig.run()
    assert rig.store.fully_saved(entry) and (folder_of(store_root) / "001.mp3").stat().st_size == SIZE


def test_r22_the_servers_length_is_the_size_that_counts(rig):
    entry = rig.save()
    reply(rig, 1, short=True)  # half of the page's size, and the server says so
    rig.run()
    assert rig.store.current(entry).files[0].size == SIZE // 2 and rig.store.fully_saved(entry)


def test_r22_a_file_is_synced_before_it_is_renamed_into_place(rig, monkeypatch):
    rig.save()
    events = []
    real_sync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(favorites.os, "fsync", lambda fd: (events.append("sync"), real_sync(fd))[1])

    def replace(source, target):
        events.append(os.path.basename(target))
        real_replace(source, target)

    monkeypatch.setattr(favorites.os, "replace", replace)
    rig.run()
    assert events[events.index("001.mp3") - 1] == "sync"


def test_r23_the_waits_double_to_ten_minutes_and_the_same_file_is_asked_again(rig):
    rig.save()
    reply(rig, 1, status=503)
    rig.limit = 10
    rig.run()
    assert rig.waits == [5, 10, 20, 40, 80, 160, 320, 600, 600, 600]
    assert set(rig.asked()) == {"gd.one/flac-t01.mp3"}
    assert states(rig.store) == [("waiting", 0)]


@pytest.mark.parametrize("status", [408, 425, 429, 500, 502])
def test_r23_a_server_that_is_busy_is_waited_for_and_a_success_starts_the_waits_again(rig, status):
    entry = rig.save()
    reply(rig, 1, status=status)
    reply(rig, 3, status=status)

    def mend():
        if len(rig.waits) == 2:
            reply(rig, 1)
        if len(rig.waits) == 3:
            reply(rig, 3)

    rig.on_wait = mend
    rig.run()
    assert rig.waits == [5, 10, 5] and rig.store.fully_saved(entry)


def test_r23_a_lost_network_is_waited_out(rig, caplog):
    rig.save()
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{closed.getsockname()[1]}"
    rig.limit = 3
    rig.run(archive=address)
    assert rig.waits == [5, 10, 20] and "ConnectionRefusedError" in caplog.text
    assert "127.0.0.1" not in caplog.text and "http:" not in caplog.text


def test_r23_a_read_that_times_out_is_tried_again(rig, monkeypatch):
    monkeypatch.setattr(favorites, "READ_TIMEOUT", 0.05)
    entry = rig.save()
    reply(rig, 1, hold=threading.Event())
    rig.on_wait = lambda: reply(rig, 1)
    rig.run()
    assert rig.waits == [5] and rig.store.fully_saved(entry)


@pytest.mark.parametrize("status", [403, 404, 410])
def test_r23_a_file_the_server_will_not_give_is_left_and_the_rest_copied(rig, status):
    entry = rig.save()
    rig.save("gd.two", OTHER)
    reply(rig, 2, status=status)
    rig.run()
    assert rig.asked() == mp3s() + mp3s("gd.two") and rig.waits == []
    assert states(rig.store) == [("saved", 0), ("saving", 75)] and not rig.store.fully_saved(entry)


def test_r23_a_refused_page_leaves_the_show_until_the_next_start(rig, open_store):
    rig.save(page=None, serve=False)  # the fake answers 404
    rig.save("gd.two", OTHER)
    rig.run()
    assert rig.asked("/metadata/") == ["gd.one"] and rig.waits == []
    assert states(rig.store) == [("saved", 0), ("waiting", 0)]
    rig.fake.serve_item("gd.one", page_of("flac"))
    rig.store = open_store()
    rig.run()
    assert states(rig.store) == [("saved", 0), ("saved", 0)]


@pytest.mark.parametrize("body", [b"{}", b"<html>", b'{"files": 1}'])
def test_r23_an_answer_that_is_no_page_is_refused(rig, body):
    rig.save(page=None, serve=False)
    rig.fake.replies["/metadata/gd.one"] = dict(body=body)
    rig.run()
    assert len(rig.fake.requests) == 1 and states(rig.store) == [("waiting", 0)]


def test_r23_a_page_cut_short_or_too_large(rig, monkeypatch):
    rig.save(page=None)
    rig.fake.replies["/metadata/gd.one"]["cut"] = True
    rig.on_wait = lambda: rig.fake.serve_item("gd.one", page_of("flac"))
    rig.run()
    assert rig.waits == [5] and states(rig.store) == [("saved", 0)]
    monkeypatch.setattr(favorites, "MAX_PAGE", 100)
    rig.save("gd.two", OTHER, page=None)
    rig.run()
    assert rig.waits == [5] and states(rig.store)[0] == ("waiting", 0)


def test_r23_an_unexpected_error_is_logged_by_type_and_the_thread_goes_on(rig, monkeypatch, caplog):
    rig.save()
    rig.save("gd.two", OTHER)
    real = favorites.copy_plan

    def broken(tape):
        if tape.identifier == "gd.one":
            raise RuntimeError("https://secret.example/path")
        return real(tape)

    monkeypatch.setattr(favorites, "copy_plan", broken)
    rig.run()
    assert states(rig.store) == [("saved", 0), ("waiting", 0)] and rig.waits == [5]
    assert "RuntimeError" in caplog.text and "secret" not in caplog.text


def test_r23_a_store_that_keeps_failing_does_not_spin_or_end_the_thread(rig, monkeypatch):
    def broken():
        raise KeyError("x")

    monkeypatch.setattr(rig.store, "next_show", broken)
    rig.limit = 3
    rig.run()
    assert rig.waits == [5, 5, 5]


def test_r23_the_phish_key_goes_to_the_page_only_and_is_never_written_or_logged(rig, home, store_root, caplog):
    (home / ".phishinkey").write_text("s3cret-key-value\n")
    caplog.set_level(logging.DEBUG)
    entry, page = save_phish(rig)
    shutil.rmtree(Path(rig.store.dbpath))  # so that the copier has to fetch the page
    shutil.rmtree(folder_of(store_root, "phishin_42", "1997-11-22"))
    elsewhere = FakeArchive()  # another port, so another server
    try:
        elsewhere.replies["/page"] = dict(body=json.dumps(page).encode())
        rig.fake.replies["/api/v1/shows/1997-11-22"] = dict(location=f"{elsewhere.base}/page")
        rig.run()
    finally:
        elsewhere.close()
    sent = [(path, headers.get("Authorization")) for _, path, headers in rig.fake.requests]
    assert sent[0] == ("/api/v1/shows/1997-11-22", "Bearer s3cret-key-value")
    assert [key for _, key in sent[1:]] == [None] * 4
    assert "Authorization" not in elsewhere.requests[0][2] and rig.store.fully_saved(entry)
    assert "s3cret" not in caplog.text
    assert not any(b"s3cret" in p.read_bytes() for p in store_root.rglob("*") if p.is_file())


def test_r24_after_a_kill_whole_files_are_kept_and_the_missing_one_starts_again(rig, open_store, store_root,
                                                                                monkeypatch):
    class Kill(BaseException):
        pass

    rig.save()
    progress = rig.store.progress

    def die(entry, copied_bytes):
        if len(rig.asked()) == 3:
            raise Kill()
        progress(entry, copied_bytes)

    monkeypatch.setattr(rig.store, "progress", die)
    with pytest.raises(Kill):
        rig.run()
    assert "003.mp3.part" in names(folder_of(store_root))
    rig.store = open_store()
    rig.run()
    assert [rig.asked().count(name) for name in mp3s()] == [1, 1, 2, 1]
    assert names(folder_of(store_root)) == ["001.mp3", "002.mp3", "003.mp3", "004.mp3", "page.json"]


def test_r25_a_show_that_leaves_exactly_the_reserve_is_copied(rig):
    entry = rig.save()
    rig.free = RESERVE + SHOW_BYTES
    rig.run()
    assert rig.store.fully_saved(entry)


def test_r25_one_byte_less_and_nothing_of_the_show_is_asked_for(rig):
    rig.save()
    rig.free = RESERVE + SHOW_BYTES - 1
    rig.run()
    assert rig.asked() == [] and states(rig.store) == [("full", 0)] and rig.waits == []


def test_r25_the_card_is_checked_again_before_each_file(rig, store_root):
    rig.save()
    rig.free = RESERVE + SHOW_BYTES
    commit = rig.store.commit_file

    def other_program_writes(entry, card, size):
        rig.free = RESERVE
        return commit(entry, card, size)

    rig.store.commit_file = other_program_writes
    rig.run()
    assert rig.asked() == mp3s()[:1] and states(rig.store) == [("full", 0)]
    assert "001.mp3" in names(folder_of(store_root))


def test_r25_a_smaller_show_that_still_fits_is_copied(rig):
    small = page_of("flac")
    small["files"] = [f for f in small["files"] if f["name"].startswith(("flac-t01", "flac-t02"))]
    rig.save()
    write_page(cached_tape(Path(rig.store.dbpath), "gd.two", OTHER, page=None).meta_path, small)
    rig.save("gd.two", OTHER, page=None, serve=False)
    rig.fake.serve_item("gd.two", small)
    rig.free = RESERVE + 2 * SIZE
    rig.run()
    assert states(rig.store) == [("saved", 0), ("full", 0)] and rig.asked() == mp3s("gd.two")[:2]


def test_r25_a_card_with_no_space_left_mid_file_keeps_the_whole_files(rig, store_root, monkeypatch):
    entry = rig.save()
    rig.save("gd.two", OTHER)
    progress = rig.store.progress

    def no_space(of, copied_bytes):
        if of.identifier == "gd.one" and len(rig.asked()) == 2:
            raise OSError(errno.ENOSPC, "no space")
        progress(of, copied_bytes)

    monkeypatch.setattr(rig.store, "progress", no_space)
    rig.run()
    assert states(rig.store) == [("saved", 0), ("full", 0)] and rig.waits == []
    assert [f.done for f in rig.store.current(entry).files] == [True, False, False, False]
    assert "001.mp3" in names(folder_of(store_root))


def test_r25_a_full_show_is_tried_again_once_a_removed_shows_files_go(rig):
    other = rig.save("gd.two", OTHER)
    rig.run()
    entry = rig.save()
    rig.free = RESERVE
    rig.run()
    assert states(rig.store)[0] == ("full", 0)
    rig.store.remove(other.band, other.iso)
    rig.store.held([])
    rig.free = RESERVE + SHOW_BYTES
    rig.run()
    assert rig.store.fully_saved(entry)


def test_r25_a_size_the_page_does_not_give_is_checked_when_the_server_does(rig, store_root):
    save_phish(rig)
    rig.free = RESERVE + SIZE - 1
    rig.run()
    assert len(rig.fake.requests) == 1 and states(rig.store) == [("full", 0)]
    assert names(folder_of(store_root, "phishin_42", "1997-11-22")) == ["page.json"]


def test_r26_messages_come_at_most_once_a_second_but_at_once_on_a_change_of_state(rig, monkeypatch):
    page = page_of("flac")
    for f in page["files"]:
        f["size"] = str(10 * favorites.CHUNK)  # the percentage is of the page's sizes
    write_page(cached_tape(Path(rig.store.dbpath), page=None).meta_path, page)
    rig.save(page=None, serve=False)
    rig.fake.serve_item("gd.one", page)
    progress = rig.store.progress

    def quarter_second(entry, copied_bytes):
        rig.clock.advance(0.25)
        progress(entry, copied_bytes)

    monkeypatch.setattr(rig.store, "progress", quarter_second)
    rig.run()
    seen = [(at, rows[0].state, rows[0].pct) for at, rows in rig.posts]
    assert [s for _, s, _ in seen][:2] == ["waiting", "saving"] and seen[-1][1:] == ("saved", 0)
    percents = [pct for _, state, pct in seen if state == "saving"]
    assert len(percents) > 5 and percents == sorted(percents) and 0 < percents[0] and percents[-1] < 100
    gaps = [b[0] - a[0] for a, b in zip(seen, seen[1:]) if a[1] == b[1]]
    assert gaps and min(gaps) >= 1


def test_r26_with_the_clock_still_only_changes_of_state_are_posted(rig):
    rig.save()
    for n in (1, 2, 3, 4):
        reply(rig, n, body=b"x" * (3 * favorites.CHUNK))
    rig.run()
    assert [rows[0].state for _, rows in rig.posts] == ["waiting", "saving", "saved"]


def test_r27_the_offline_tape_is_copied_and_the_stream_only_items_files_are_never_asked_for(rig, store_root):
    cache = Path(rig.store.dbpath)
    entry = rig.store.save(cached_tape(cache, "gd.sbd", stream_only=True, page=None), "Test Hall",
                           (cached_tape(cache, "gd.aud", page=None),))
    rig.fake.serve_item("gd.sbd", page_of("flac"))
    rig.fake.serve_item("gd.aud", page_of("flac"))
    rig.run()
    assert rig.asked("/metadata/") == ["gd.sbd", "gd.aud"] and rig.asked() == mp3s("gd.aud")
    assert states(rig.store) == [("saved", 0)] and rig.store.current(entry).offline == 0
    assert names(folder_of(store_root, "gd.sbd")) == [
        "001.mp3", "002.mp3", "003.mp3", "004.mp3", "offline.json", "page.json"]
    assert rig.store.tape_for(rig.store.current(entry), offline=True).saved


def stream_only_with_two(rig, first_page="flac"):
    cache = Path(rig.store.dbpath)
    others = (cached_tape(cache, "gd.aud", page=None), cached_tape(cache, "gd.mtx", page=None))
    entry = rig.store.save(cached_tape(cache, "gd.sbd", stream_only=True), "Test Hall", others)
    if first_page is not None:
        rig.fake.serve_item("gd.aud", page_of("flac"))
    rig.fake.serve_item("gd.mtx", page_of("flac"))
    return entry


def flac_only_page():
    page = page_of("flac")
    page["files"] = [f for f in page["files"] if f["format"] == "Flac"]
    return page


@pytest.mark.parametrize("fault", ["refused", "nothing to copy", "unreadable"])
def test_r27_the_next_candidate_is_used_when_one_cannot_be(rig, fault):
    entry = stream_only_with_two(rig, first_page=None)
    if fault == "nothing to copy":
        rig.fake.page("gd.aud", flac_only_page())
    if fault == "unreadable":
        rig.fake.page("gd.aud", {"files": [{}]})
    rig.run()
    assert rig.asked("/metadata/") == ["gd.aud", "gd.mtx"] and rig.asked() == mp3s("gd.mtx")
    assert rig.store.current(entry).offline == 1 and states(rig.store) == [("saved", 0)]


def test_r27_a_lost_network_does_not_move_on_to_the_next_candidate(rig):
    entry = stream_only_with_two(rig)
    rig.fake.replies["/metadata/gd.aud"]["status"] = 503
    rig.on_wait = lambda: rig.fake.serve_item("gd.aud", page_of("flac"))
    rig.run()
    assert rig.asked("/metadata/") == ["gd.aud", "gd.aud"] and rig.store.current(entry).offline == 0


def test_r27_with_no_candidate_that_can_be_copied_the_show_streams_only(rig):
    stream_only_with_two(rig, first_page=None)
    rig.fake.page("gd.mtx", flac_only_page())
    rig.run()
    assert states(rig.store) == [("streams", 0)] and rig.asked() == [] and rig.waits == []


def test_r27_with_no_candidate_at_all_nothing_is_asked_for(rig):
    rig.save(stream_only=True)
    rig.run()
    assert rig.fake.requests == [] and states(rig.store) == [("streams", 0)]


def test_r27_a_show_with_no_web_copy_streams_only(rig):
    write_page(cached_tape(Path(rig.store.dbpath), page=None).meta_path, flac_only_page())
    rig.save(page=None, serve=False)
    rig.run()
    assert rig.fake.requests == [] and states(rig.store) == [("streams", 0)]


def test_r21_the_copy_of_a_removed_show_stops_and_the_next_show_is_copied(rig, store_root):
    rig.save()
    rig.save("gd.two", OTHER)
    reply(rig, 1, body=b"x" * (3 * favorites.CHUNK))
    progress = rig.store.progress
    pieces = []

    def removed_meanwhile(entry, copied_bytes):
        progress(entry, copied_bytes)
        if entry.identifier == "gd.one":
            pieces.append(copied_bytes)
            rig.store.remove(BAND, ISO)

    rig.store.progress = removed_meanwhile
    rig.run()
    assert len(pieces) == 1 and rig.asked() == mp3s()[:1] + mp3s("gd.two")
    assert "001.mp3" not in names(folder_of(store_root))
