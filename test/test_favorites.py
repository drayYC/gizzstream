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
import ast
import dataclasses
import datetime
import errno
import hashlib
import http.client
import http.server
import inspect
import ipaddress
import json
import logging
import os
import queue
import random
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
from PIL import Image, ImageDraw

import timemachine
from timemachine import Archivary, GD, config, favorites, showdata, sonos
from timemachine.ui import app as app_mod
from timemachine.ui import adapters, menus, prebuild, screens, theme
from timemachine.ui import states as ui_states
from timemachine.ui.anim import RandomTrip, Travel
from timemachine.ui.input import InputEvent, InputModel

from . import ui_samples
from .test_sonos import Headers, Speaker, World, poll
from .test_ui_app import FakeWifi, RecordingRenderer, drain, make_app
from .ui_fakes import AppClock, MenuRig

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
    assert saved.wait(5)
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
    assert saving.wait(5)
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
    assert asked.wait(5)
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
    monkeypatch.setattr(favorites, "READ_TIMEOUT", 0.5)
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


# --- the check of archive.org ----------------------------------------------------------


@pytest.mark.parametrize("status, answered", [(200, True), (302, True), (404, True), (500, False), (503, False)])
def test_r30_any_status_under_500_is_an_answer_to_one_head(fake_archive, status, answered):
    fake_archive.file("gd.one", "a b.mp3", b"x", status=status)
    if status == 302:
        fake_archive.file("gd.one", "a b.mp3", location=fake_archive.url("gd.one"))
    assert favorites.answers(fake_archive.url("gd.one", "a b.mp3")) is answered
    assert [(method, path) for method, path, _ in fake_archive.requests] == [("HEAD", "/download/gd.one/a%20b.mp3")]


def test_r30_a_refused_connection_is_no_answer():
    with socket.socket() as taken:  # bound but not listening: a connection is refused
        taken.bind(("127.0.0.1", 0))
        assert favorites.answers(f"http://127.0.0.1:{taken.getsockname()[1]}/x") is False


def test_r30_a_hung_look_up_is_left_behind_and_does_nothing_late(monkeypatch, caplog):
    release, probes = threading.Event(), []

    def hung(*args, **kwargs):
        probes.append(threading.current_thread())
        release.wait(SLOW_LIMIT_S)
        raise socket.gaierror("released")

    monkeypatch.setattr(socket, "getaddrinfo", hung)
    caplog.set_level(logging.DEBUG, logger="timemachine")
    began = time.monotonic()
    try:
        assert favorites.answers("http://archive.test/x", limit=0.05) is False
        assert time.monotonic() - began < 5
        assert [(t.name, t.daemon, t.is_alive()) for t in probes] == [("fav-probe", True, True)]
        caplog.clear()
    finally:
        release.set()
        for thread in probes:
            thread.join(1)
    assert not probes[0].is_alive() and not [r for r in caplog.records if r.name.startswith("timemachine")]


def test_r30_the_check_waits_five_seconds_at_most_unless_told_otherwise():
    assert inspect.signature(favorites.answers).parameters["limit"].default == 5


# --- the file server -------------------------------------------------------------------

LOCALHOST = "127.0.0.1"
ROOM = "192.0.2.7"  # never connected to: the route is injected
BIG = 4_000_000  # bytes; more than the sockets buffer for a reader that does not read


@pytest.fixture
def make_server():
    made = []

    def make(store, **how):
        how.setdefault("route", lambda room: LOCALHOST)
        made.append(favorites.FileServer(store, **how))
        return made[-1]

    yield make
    for server in made:
        server.stop()
    assert not server_threads()


def server_threads():
    return [t for t in threading.enumerate() if t.name.startswith("fav-server")]


def request_threads():
    return [t for t in server_threads() if t.name != "fav-server"]


def joined(threads):
    for thread in threads:
        thread.join(2)
    return not any(t.is_alive() for t in threads)


def content(size=SIZE):
    return (bytes(range(256)) * (size // 256 + 1))[:size]


def carded(store, cache, identifier="gd.one", date=ISO, page=None, files=4, size=SIZE):
    """A favorite whose first `files` files are on the card, with bytes that tell their places apart."""
    tape = cached_tape(cache, identifier, date)
    if page is not None:
        write_page(tape.meta_path, page)
    entry = plan_of(store, store.save(tape, "Test Hall"))
    for f in entry.files[:files]:
        part = Path(store.part_path(entry, f.card))
        part.write_bytes(content(size))
        assert store.commit_file(entry, f.card, size)
    return store.find(BAND, date)


@pytest.fixture
def served(open_store, cache, make_server):
    """A server with one whole show on it: (server, {track address: BoxFile}, the addresses in track order)."""
    store = open_store()
    server = make_server(store)
    box = server.box_files(carded(store, cache), ROOM)
    return server, box, [f.url for f in box.values()]


def path_of(address):
    return "/" + address.split("/", 3)[3]


def port_of(address):
    return urllib.parse.urlsplit(address).port


def connect(address):
    return socket.create_connection((LOCALHOST, port_of(address)), timeout=2)


def read_all(conn):
    data = bytearray()
    while True:
        piece = conn.recv(65536)
        if not piece:
            return bytes(data)
        data += piece


def parsed(reply):
    head, _, body = reply.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    return int(lines[0].split()[1]), dict(line.split(": ", 1) for line in lines[1:]), body


def ask(address, path=None, method="GET", **headers):
    """(status, headers, body); `path` is sent exactly as given."""
    lines = [f"{method} {path_of(address) if path is None else path} HTTP/1.1", "Host: box"]
    lines += [f"{name}: {value}" for name, value in headers.items()]
    with connect(address) as conn:
        conn.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
        return parsed(read_all(conn))


def test_r35_the_server_starts_at_the_first_need_on_the_address_towards_the_room(open_store, cache, make_server):
    store = open_store()
    rooms = []
    server = make_server(store, route=lambda room: rooms.append(room) or LOCALHOST)
    assert not server_threads()
    entry = carded(store, cache)
    box = server.box_files(entry, ROOM)
    assert rooms == [ROOM] and [t.name for t in server_threads()] == ["fav-server"]
    tracks = [f.url for f in favorites.copy_plan(store.tape_for(entry))]
    assert list(box) == tracks and len(tracks) == 4
    port = port_of(box[tracks[0]].url)
    assert server._listener.server_address == (LOCALHOST, port) and port not in (80, 9090)
    token = box[tracks[0]].url.split("/")[3]
    assert len(token) >= 16
    assert [f.url for f in box.values()] == [
        f"http://{LOCALHOST}:{port}/{token}/00{n}/flac-t0{n}.mp3" for n in (1, 2, 3, 4)
    ]
    assert {f.mime for f in box.values()} == {"audio/mpeg"}


def test_r35_an_ogg_file_is_declared_as_application_ogg(open_store, cache, make_server):
    page = page_of("flac")
    page["files"] = [f for f in page["files"] if f["name"] != "flac-t01.mp3"]
    store = open_store()
    box = make_server(store).box_files(carded(store, cache, page=page), ROOM)
    assert [(f.url.rsplit("/", 2)[1:], f.mime) for f in box.values()][:2] == [
        (["001", "flac-t01.ogg"], "application/ogg"), (["002", "flac-t02.mp3"], "audio/mpeg")
    ]


def test_r35_with_nothing_on_the_card_there_is_no_server(open_store, cache, make_server):
    store = open_store()
    entry = carded(store, cache, files=0)
    assert make_server(store).box_files(entry, ROOM) == {} and not server_threads()


def test_r35_the_route_is_the_address_of_this_box_and_no_name_is_looked_up():
    assert favorites.address_towards(LOCALHOST) == LOCALHOST
    with pytest.raises(ValueError):
        favorites.address_towards("speaker.local")


def no_route(room):
    raise OSError(errno.ENETUNREACH, f"no route to {room}")


@pytest.mark.parametrize("route", [no_route, lambda room: "192.0.2.1", lambda room: "0.0.0.0", lambda room: ""])
def test_r35_a_server_that_cannot_start_fails_the_load(open_store, cache, make_server, route):
    store = open_store()
    server = make_server(store, route=route)
    with pytest.raises(RuntimeError, match="file server") as failed:
        server.box_files(carded(store, cache), ROOM)
    assert "192.0.2" not in str(failed.value) and not server_threads()


def test_r35_a_new_address_towards_a_room_starts_the_server_again(open_store, cache, make_server):
    store = open_store()
    address = [LOCALHOST]
    server = make_server(store, route=lambda room: address[0])
    entry = carded(store, cache)
    first = server.box_files(entry, ROOM)
    listener = server._listener
    assert server.box_files(entry, ROOM) == first and server._listener is listener
    address[0] = "localhost"  # another spelling stands for another address: only 127.0.0.1 can be bound everywhere
    again = server.box_files(entry, ROOM)
    assert server._listener is not listener and listener.socket.fileno() == -1
    assert [t.name for t in server_threads()] == ["fav-server"]
    old, new = [next(iter(box.values())).url for box in (first, again)]
    assert old.split("/")[3] != new.split("/")[3] and ask(new)[0] == 200
    assert ask(new, path=path_of(old))[0] == 404


def test_r35_stop_ends_every_server_thread_and_nothing_starts_after_it(open_store, cache, make_server):
    store = open_store()
    server = make_server(store)
    entry = carded(store, cache, size=BIG)
    address = next(iter(server.box_files(entry, ROOM).values())).url
    server._listener.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    with connect(address) as silent, connect(address) as stalled:
        stalled.sendall(f"GET {path_of(address)} HTTP/1.1\r\n\r\n".encode())
        assert stalled.recv(12) == b"HTTP/1.1 200"
        began = time.monotonic()
        server.stop()
        assert time.monotonic() - began < 1 and not server_threads()
        assert silent.recv(1) == b""
    server.stop()
    with pytest.raises(RuntimeError):
        server.box_files(entry, ROOM)
    assert not server_threads()


def test_r36_get_and_head_give_the_file_with_its_length_and_type(served):
    server, box, urls = served
    for method, body in (("GET", content()), ("HEAD", b"")):
        status, headers, got = ask(urls[1], method=method)
        assert (status, got) == (200, body)
        assert headers == {"Content-Length": str(SIZE), "Content-Type": "audio/mpeg", "Accept-Ranges": "bytes",
                           "Connection": "close"}


@pytest.mark.parametrize("wanted, first, last", [
    ("bytes=0-9", 0, 9), ("bytes=100-100", 100, 100), ("bytes=1990-", 1990, 1999), ("bytes=-5", 1995, 1999),
    ("bytes=10-999999", 10, 1999), ("bytes=-999999", 0, 1999), ("bytes=0-", 0, 1999),
])
def test_r36_a_single_range_gives_those_bytes(served, wanted, first, last):
    server, box, urls = served
    for method, body in (("GET", content()[first:last + 1]), ("HEAD", b"")):
        status, headers, got = ask(urls[0], method=method, Range=wanted)
        assert (status, got) == (206, body)
        assert headers["Content-Range"] == f"bytes {first}-{last}/{SIZE}"
        assert headers["Content-Length"] == str(last - first + 1) and headers["Content-Type"] == "audio/mpeg"


@pytest.mark.parametrize("wanted", ["bytes=2000-", "bytes=2000-3000", "bytes=-0"])
def test_r36_a_range_past_the_end_gives_416(served, wanted):
    server, box, urls = served
    status, headers, body = ask(urls[0], Range=wanted)
    assert (status, body, headers["Content-Range"]) == (416, b"", f"bytes */{SIZE}")


@pytest.mark.parametrize("wanted", [
    "bytes=a-b", "bytes=5-2", "bytes=0-1,4-5", "items=0-1", "bytes=-", "bytes=", "bytes=+1-", "bytes=1-2-3",
    "bytes=" + "9" * 5000 + "-",
])
def test_r36_a_range_that_is_malformed_or_multiple_gives_the_whole_file(served, wanted):
    server, box, urls = served
    status, headers, body = ask(urls[0], Range=wanted)
    assert (status, body) == (200, content()) and "Content-Range" not in headers


def test_r36_two_range_headers_give_the_whole_file(served):
    server, box, urls = served
    status, headers, body = ask(urls[0], Range="bytes=0-1", range="bytes=4-5")
    assert (status, body) == (200, content())


WRONG_PATHS = [
    "{path}/", "/{path}", "{path}?a=1", "{path}#t", "{path}x", "{short}", "/{token}/002/flac-t01.mp3",
    "/{token}/001/../001/flac-t01.mp3", "/{token}/001/%2e%2e/001/flac-t01.mp3", "/{token}//001/flac-t01.mp3",
    "/{token}/001/flac%2Dt01.mp3", "/x{token}/001/flac-t01.mp3", "/001/flac-t01.mp3", "/", "/{token}/",
    "/{token}/001/", "/index.json", "/{token}/001/001.mp3.part", "/../../index.json",
    "/{token}/..%2F..%2Findex.json", "http://box{path}", "*",
]


@pytest.mark.parametrize("wrong", WRONG_PATHS)
def test_r36_only_the_exact_address_of_a_file_is_served(served, wrong):
    server, box, urls = served
    path = path_of(urls[0])
    sent = wrong.format(path=path, short=path[:-1], token=path.split("/")[1])
    status, headers, body = ask(urls[0], path=sent)
    assert (status, body) == (404, b"")
    assert headers == {"Content-Length": "0", "Connection": "close"}


@pytest.mark.parametrize("request_line", [b"nonsense\r\n\r\n", b"GET /a b HTTP/1.1\r\n\r\n", b"\r\n\r\n"])
def test_r36_a_request_that_cannot_be_read_gets_404(served, request_line):
    server, box, urls = served
    with connect(urls[0]) as conn:
        conn.sendall(request_line)
        assert parsed(read_all(conn))[0] == 404


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "OPTIONS", "get"])
def test_r36_other_methods_get_501(served, method):
    server, box, urls = served
    status, headers, body = ask(urls[0], method=method)
    assert (status, body) == (501, b"") and headers == {"Content-Length": "0", "Connection": "close"}


def test_r36_nothing_is_logged_or_printed_for_any_request(served, caplog, capfd):
    server, box, urls = served
    caplog.set_level(logging.DEBUG)
    for how in (dict(), dict(method="HEAD"), dict(method="POST"), dict(path="/nothing"), dict(Range="bytes=9999-")):
        ask(urls[0], **how)
    assert joined(request_threads())
    assert not caplog.records and capfd.readouterr() == ("", "")


def test_r36_a_name_is_percent_encoded_as_the_end_of_its_address(open_store, cache, make_server):
    named = ["a b#1.mp3", "what? 100%.mp3", "Señor.mp3", "disc1/t04.mp3"]
    page = page_of("flac")
    for f in page["files"]:
        if f["format"] == "VBR MP3":
            f["name"] = named[int(f["name"][-5]) - 1]
    store = open_store()
    box = make_server(store).box_files(carded(store, cache, page=page), ROOM)
    ends = [f.url.split("/", 5)[5] for f in box.values()]
    assert ends == ["a%20b%231.mp3", "what%3F%20100%25.mp3", "Se%C3%B1or.mp3", "disc1%2Ft04.mp3"]
    assert [sonos._queued_name(f.url) for f in box.values()] == named
    assert all(ask(f.url)[0] == 200 for f in box.values())


def test_r36_a_phish_file_is_named_after_the_end_of_its_address(open_store, cache, make_server):
    store = open_store()
    page = page_of("phish")
    tape = favorites.build_tape("phishin", PHISH_RECORD, "Phish", "", str(cache))
    write_page(tape.meta_path, page)
    entry = plan_of(store, store.save(tape, "Hampton, VA"))
    for f in entry.files:
        assert copy_file(store, entry, f.card)
    box = make_server(store).box_files(store.find("Phish", entry.iso), ROOM)
    assert list(box) == [t["mp3"] for t in page["data"]["tracks"]]
    assert [f.url.split("/", 4)[4] for f in box.values()][:3] == ["001/1.mp3", "002/2.mp3", "003/3.mp3"]


def test_r36_only_finished_files_are_served(open_store, cache, make_server):
    store = open_store()
    server = make_server(store)
    entry = carded(store, cache, files=2)
    Path(store.part_path(entry, "003.mp3")).write_bytes(content())
    box = server.box_files(entry, ROOM)
    assert [f.url.rsplit("/", 2)[1] for f in box.values()] == ["001", "002"]
    address = next(iter(box.values())).url
    assert ask(address, path=path_of(address).replace("001/flac-t01", "003/flac-t03"))[0] == 404


def test_r36_a_file_that_has_gone_from_the_card_gets_404(open_store, cache, store_root, make_server):
    store = open_store()
    box = make_server(store).box_files(carded(store, cache), ROOM)
    (folder_of(store_root) / "001.mp3").unlink()
    assert ask(next(iter(box.values())).url)[0] == 404


def test_r36_the_token_differs_for_each_show_and_each_start(open_store, cache, make_server):
    store = open_store()
    one, two = carded(store, cache), carded(store, cache, "gd.two", OTHER)
    tokens = []
    for server in (make_server(store), make_server(store)):
        for entry in (one, two):
            tokens.append(next(iter(server.box_files(entry, ROOM).values())).url.split("/")[3])
    assert len(set(tokens)) == 4


def test_r37_a_removed_show_is_served_while_held_and_then_its_addresses_are_404(open_store, cache, make_server):
    store = open_store()
    server = make_server(store)
    one = server.box_files(carded(store, cache), ROOM)
    two = server.box_files(carded(store, cache, "gd.two", OTHER), ROOM)
    first, second = (next(iter(box.values())).url for box in (one, two))
    store.remove(BAND, ISO)
    for holder in (store, server):
        holder.held([(BAND, ISO), (BAND, OTHER)])
    assert ask(first)[0] == ask(second)[0] == 200
    for holder in (store, server):
        holder.held([(BAND, OTHER)])
    assert ask(first)[0] == 404 and ask(second)[0] == 200
    server.held([])  # the files stay on the card, as this show is not removed
    assert ask(second)[0] == 404


class Room:
    """A connection to one room on a fake clock. As with a real socket, the time-out of one `sendall`
    covers the whole of that call. `send_rate` is in bytes a second; the request comes `chunk` bytes
    a `recv`, each after `recv_s` seconds."""

    def __init__(self, clock, request, send_rate=10 ** 9, chunk=4096, recv_s=0.0):
        self.clock, self.request, self.send_rate = clock, request, send_rate
        self.chunk, self.recv_s = chunk, recv_s
        self.timeout = None
        self.timeouts, self.pieces = [], []
        self.sent = bytearray()

    def settimeout(self, seconds):
        self.timeout = seconds

    def recv(self, size):
        self.timeouts.append(self.timeout)
        if self.recv_s > self.timeout:
            self.clock.sleep(self.timeout)
            raise socket.timeout()
        self.clock.sleep(self.recv_s)
        piece, self.request = self.request[: self.chunk], self.request[self.chunk:]
        return piece

    def sendall(self, data):
        seconds = len(data) / self.send_rate
        if seconds > self.timeout:
            raise socket.timeout()
        self.clock.sleep(seconds)
        self.pieces.append(len(data))
        self.sent += data


@pytest.fixture
def slow(open_store, cache, make_server, clock):
    """A server on the fake clock with a show of five pieces a file: (server, the request for the first)."""
    store = open_store()
    server = make_server(store, clock=clock)
    box = server.box_files(carded(store, cache, size=5 * favorites.CHUNK), ROOM)
    return server, f"GET {path_of(next(iter(box.values())).url)} HTTP/1.1\r\n\r\n".encode()


def test_r37_each_piece_has_its_own_time_out_not_the_whole_body(slow, clock):
    server, request = slow
    room = Room(clock, request, send_rate=favorites.CHUNK / 100)  # 100 s a piece, 500 s in all
    server._answer(room)
    assert parsed(bytes(room.sent))[2] == content(5 * favorites.CHUNK)
    assert room.pieces[1:] == [favorites.CHUNK] * 5 and room.timeout == 120


def test_r37_a_reader_too_slow_for_one_piece_is_dropped(slow, clock):
    server, request = slow
    room = Room(clock, request, send_rate=favorites.CHUNK / 121)
    began = clock()
    with pytest.raises(socket.timeout):
        server._answer(room)
    assert len(room.pieces) == 1 and clock() - began < 1  # the headers only


def test_r37_the_request_has_ten_seconds_in_all(slow, clock):
    server, request = slow
    room = Room(clock, request, chunk=1, recv_s=1.0)
    began = clock()
    server._answer(room)
    assert not room.sent and clock() - began == 10
    assert room.timeouts == [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]


def test_r37_a_request_that_never_ends_is_cut_off_by_size(slow, clock):
    server, request = slow
    room = Room(clock, b"GET /" + b"a" * 100_000)
    server._answer(room)
    assert not room.sent and len(room.request) > 100_000 - 2 * favorites.MAX_REQUEST


def test_r37_a_silent_and_a_stalled_reader_end_their_threads(open_store, cache, make_server, caplog):
    store = open_store()
    server = make_server(store, request_timeout=0.2, piece_timeout=0.2)
    address = next(iter(server.box_files(carded(store, cache, size=BIG), ROOM).values())).url
    server._listener.socket.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
    with connect(address) as silent:
        assert silent.recv(1) == b""
    with connect(address) as stalled:
        stalled.sendall(f"GET {path_of(address)} HTTP/1.1\r\n\r\n".encode())
        assert stalled.recv(12) == b"HTTP/1.1 200"
        assert joined(request_threads())
    assert not caplog.records


def test_r37_a_reader_that_goes_away_ends_its_thread_quietly(open_store, cache, make_server, caplog, capfd):
    store = open_store()
    server = make_server(store)
    address = next(iter(server.box_files(carded(store, cache, size=BIG), ROOM).values())).url
    conn = connect(address)
    conn.sendall(f"GET {path_of(address)} HTTP/1.1\r\n\r\n".encode())
    assert conn.recv(12) == b"HTTP/1.1 200"
    threads = request_threads()
    conn.close()  # with data unread, so the server's next send fails
    assert threads and joined(threads)
    assert not caplog.records and capfd.readouterr() == ("", "")


def test_r37_at_most_sixteen_requests_run_at_once(served):
    server, box, urls = served
    waiting = [connect(urls[0]) for _ in range(16)]
    try:
        with connect(urls[0]) as refused:
            status, headers, body = parsed(read_all(refused))
        assert (status, body) == (503, b"") and headers == {"Content-Length": "0", "Connection": "close"}
        assert len(request_threads()) == 16
        waiting[0].sendall(f"GET {path_of(urls[0])} HTTP/1.1\r\n\r\n".encode())
        assert parsed(read_all(waiting[0]))[0] == 200
        assert ask(urls[1])[0] == 200  # its place is free again
    finally:
        for conn in waiting:
            conn.close()


def test_r37_a_server_that_breaks_on_a_request_logs_the_type_only(served, monkeypatch, caplog):
    server, box, urls = served

    def broken(conn):
        raise KeyError(urls[0])

    monkeypatch.setattr(server._listener, "_answer", broken)
    with connect(urls[0]) as conn:
        assert read_all(conn) == b""
    assert joined(request_threads())
    assert [r.getMessage() for r in caplog.records] == ["favorites: serving a file: KeyError"]


# --- the players: card paths on the jack, the box's addresses in a room -------------------


def jack_loads(tape):
    """The `loadfile` calls the player's own create_playlist makes for `tape`."""
    calls = []
    player = types.SimpleNamespace(tape=tape, playlist=[], playlist_clear=lambda: None, pause=lambda: None,
                                   command=lambda *args: calls.append(args),
                                   extract_urls=lambda t: GD.GDPlayer.extract_urls(None, t))
    GD.GDPlayer.create_playlist(player)
    return calls


def loads_of(urls):
    return [("loadfile", urls[0]), *(("loadfile", url, "append") for url in urls[1:])]


def ogg_only_second():
    page = page_of("flac")
    page["files"] = [f for f in page["files"] if f["name"] != "flac-t02.mp3"]
    return page


def favorite(store, cache, page=None, files=4):
    """The tape a favorite loads as, its first `files` files on the card, and its store entry."""
    entry = carded(store, cache, page=page, files=files)
    return store.tape_for(entry), entry


def streamed(tape):
    return GD.extract_urls(tape)


@pytest.mark.parametrize("files", [0, 2, 4])
def test_r29_the_jack_plays_the_saved_tracks_from_the_card_and_streams_the_rest(open_store, cache, files):
    store = open_store()
    tape, entry = favorite(store, cache, page=ogg_only_second(), files=files)
    stream = streamed(tape)
    card = [path for _, path in store.card_files(entry)]
    assert jack_loads(tape) == loads_of(card + stream[files:])
    assert all(url.endswith(".ogg") for url in stream) and len(stream) == 4  # what the jack streams is not the copy
    if files == 4:
        assert [os.path.splitext(path)[1] for path in card] == [".mp3", ".ogg", ".mp3", ".mp3"]
        assert all(os.path.isabs(path) for path in card)


def test_r29_set_breaks_stay_in_their_places(open_store, cache):
    store = open_store()
    tape, entry = favorite(store, cache)
    tape.tracks()
    tape.insert_breaks({"long": [2]}, force=True)
    stream = streamed(tape)
    cards = [path for _, path in store.card_files(entry)]
    assert len(stream) == 5 and stream[2].startswith("file://")
    assert jack_loads(tape) == loads_of(cards[:2] + [stream[2]] + cards[2:])


def test_r29_a_saved_file_that_has_gone_missing_streams(open_store, cache):
    store = open_store()
    tape, entry = favorite(store, cache)
    cards = [path for _, path in store.card_files(entry)]
    os.remove(cards[1])  # inside the test's own HOME
    assert jack_loads(tape) == loads_of([cards[0], streamed(tape)[1], cards[2], cards[3]])


@pytest.mark.parametrize("marked", [False, True])
def test_r29_a_plain_tape_loads_with_the_same_calls_as_before(marked):
    calls = []
    tape = types.SimpleNamespace(
        _playable_formats=["MP3"], get_metadata=lambda: calls.append("metadata"),
        tracks=lambda: calls.append("tracks") or [types.SimpleNamespace(files=[{"format": "MP3", "url": "u1"}])])
    if marked:
        tape.saved = None
    assert jack_loads(tape) == [("loadfile", "u1")]
    assert calls == ["metadata", "tracks"]


def queued(world):
    """(address, MIME type, duration) of each item in the room's queue."""
    resources = [item["item"].resources[0] for item in world.speaker.queue]
    return [(r.uri, r.protocol_info.split(":")[2], r.duration) for r in resources]


@pytest.fixture
def boxed(open_store, cache, make_server):
    """A mixed MP3 and Ogg favorite in a room, set to play from the box."""
    store = open_store()
    tape, entry = favorite(store, cache, page=ogg_only_second())
    tape.box = make_server(store).box_files(entry, ROOM)
    return World(tape)


def test_r31_the_room_gets_the_boxs_addresses_with_no_header_check(boxed):
    boxed.load()
    assert boxed.player.playlist == [f.url for f in boxed.tape.box.values()]
    assert boxed.player._fetch.calls == []
    assert [t.title for t in boxed.player.tape.tracks()] == [t.title for t in boxed.tape.tracks()]


def test_r31_the_room_gets_only_the_tracks_that_have_a_file_on_the_box(boxed):
    urls = list(boxed.tape.box)
    boxed.tape.box = {url: boxed.tape.box[url] for url in (urls[0], urls[2])}
    boxed.load()
    assert boxed.player.playlist == [f.url for f in boxed.tape.box.values()]
    assert boxed.player.tape.tracks() == [boxed.tape.tracks()[0], boxed.tape.tracks()[2]]


def test_r31_a_box_with_no_file_of_this_tape_cannot_play(boxed):
    boxed.tape.box = {"https://archive.org/download/other/x.mp3": favorites.BoxFile("http://127.0.0.1:1/x.mp3",
                                                                                      "audio/mpeg")}
    with pytest.raises(sonos.NothingToPlay):
        boxed.load()


@pytest.mark.parametrize("cached", [None, b'{"files": [', b""], ids=["missing", "cut", "empty"])
def test_r31_online_the_lossless_files_and_lengths_come_from_the_tapes_own_page(open_store, cache, cached):
    store = open_store()
    tape, _ = favorite(store, cache)
    if cached is None:
        os.remove(tape.meta_path)  # inside tmp_path
    else:
        Path(tape.meta_path).write_bytes(cached)
    world = World(tape)
    world.load()
    base = "https://archive.org/download/gd.one/"
    assert queued(world) == [(f"{base}flac-t0{n}.flac", "audio/flac", "0:00:03") for n in (1, 2, 3, 4)]
    assert len(world.player._fetch.calls) == 1


def test_r31_a_plain_tape_loads_from_its_cached_page_as_before(cache):
    world = World(cached_tape(cache))
    world.load()
    base = "https://archive.org/download/gd.one/"
    assert queued(world) == [(f"{base}flac-t0{n}.flac", "audio/flac", "0:00:03") for n in (1, 2, 3, 4)]
    assert world.speaker.sent() == ["stop", "clear_queue", *["add_to_queue"] * 4, "play_from_queue", "play_mode"]
    assert world.player._fetch.calls == [(f"{base}flac-t01.flac", 6.0)]


def test_r32_each_box_address_has_the_type_of_its_format_and_the_pages_length(boxed):
    boxed.load()
    sent = queued(boxed)
    assert [mime for _, mime, _ in sent] == ["audio/mpeg", "application/ogg", "audio/mpeg", "audio/mpeg"]
    assert [duration for _, _, duration in sent] == ["0:00:03"] * 4
    assert sonos._lengths_of(boxed.player._show)[sent[1][0]] == "3.0"


def test_r32_an_ogg_file_of_archive_org_is_still_declared_as_audio_ogg(cache):
    page = page_of("flac")
    page["files"] = [f for f in page["files"] if f["name"].endswith(".ogg")]
    tape = cached_tape(cache)
    write_page(tape.meta_path, page)
    world = World(tape)
    world.load()
    assert [mime for _, mime, _ in queued(world)] == ["audio/ogg"] * 4


def test_r32_the_place_is_found_by_the_file_name_with_two_equal_names(boxed):
    urls = list(boxed.tape.box)
    names = ["Jam%20%231.mp3", "Space.mp3", "Jam%20%231.mp3", "Drums.mp3"]
    boxed.tape.box = {url: favorites.BoxFile(f"http://127.0.0.1:1/t/00{n}/{name}", "audio/mpeg")
                      for n, (url, name) in enumerate(zip(urls, names), 1)}
    boxed.load()
    assert boxed.player._show.names == ["Jam #1.mp3", "Space.mp3", "Jam #1.mp3", "Drums.mp3"]
    boxed.press(boxed.player.play)
    for track in (2, 3, 1, 0):
        poll(boxed, "PLAYING", track=track)
        assert boxed.player.get_prop("playlist-pos") == track


def test_r32_a_reload_after_a_lost_queue_sends_the_same_addresses(boxed):
    boxed.load()
    first = queued(boxed)
    boxed.press(boxed.player.play)
    boxed.tape.box = None  # the next load's choice must not reach this one
    boxed.speaker.takeover()
    boxed.speaker.queue = []
    boxed.press(boxed.player.play)
    assert queued(boxed) == first and boxed.speaker.state == "PLAYING"


def test_r32_the_next_load_decides_the_source_again(boxed):
    boxed.load()
    boxed.tape.box = None
    boxed.load()
    assert all(uri.startswith("https://archive.org/download/gd.one/") for uri, _, _ in queued(boxed))


def test_r32_the_coordinators_address_is_the_one_that_can_be_read(boxed):
    boxed.speaker.ip_address = "192.0.2.7"
    assert boxed.player.coordinator_address() == "192.0.2.7"
    leader = Speaker(boxed.clock, name="Den")
    leader.ip_address = "192.0.2.8"
    boxed.speaker.leader = leader
    assert boxed.player.coordinator_address() == "192.0.2.8"


# --- drawing: the heart and the Favorites rows -----------------------------------------

HEART = (".##.##.", "#######", "#######", "#######", ".#####.", "..###..", "...#...")
STATUSES = ("Waiting to save", "Saving 99%", "Card is full", "Streams only")
S25 = ("S25a-playing-heart", "S25b-dial-heart", "S25c-dial-heart-tapes", "S25d-favorites", "S25e-favorites-status",
       "S25f-favorites-empty", "S25g-favorite-added", "S25h-favorite-remove")


def drawn_name_end(name, room):
    """The x where the name stops, for the text `fit` leaves of it in `room` px."""
    d = ImageDraw.Draw(Image.new("RGB", (screens.W, screens.H)))
    font = theme.LABEL()
    return 5 + int(d.textlength(screens.fit(d, name, font, room), font=font))


def assert_heart(picture, x, colour):
    for j, line in enumerate(HEART):
        for i, c in enumerate(line):
            assert (picture.getpixel((x + i, 5 + j)) == colour) == (c == "#"), (i, j)


def dial_picture(view, **kw):
    return screens.dial(view, kw.pop("days", ui_samples.MAY77), ui_samples.GD_YEARS, **kw)


@pytest.mark.parametrize("state", ["play", "pause", "stop", "ended"])
def test_r5_playing_draws_the_heart_3_px_right_of_the_name_on_black(state):
    view = dataclasses.replace(ui_samples.GD, fav=True)
    picture = screens.playing(view, 0.4, state=state)
    x = drawn_name_end("GRATEFUL DEAD", screens.W - 20) + 3
    assert_heart(picture, x, theme.band(view.collection)[1])
    # black reaches 3 px past the heart, over the record
    assert {picture.getpixel((c, r)) for c in (x + 7, x + 8, x + 9) for r in range(0, 14)} == {screens.BLACK}


def test_r5_the_dial_draws_the_heart_and_the_count_keeps_its_place():
    plain = dial_picture(ui_samples.GD)
    fav = dial_picture(dataclasses.replace(ui_samples.GD, fav=True))
    d = ImageDraw.Draw(Image.new("RGB", (screens.W, screens.H)))
    count_left = screens.W - 5 - int(d.textlength("9 TAPES", font=theme.LABEL()))
    x = drawn_name_end("GRATEFUL DEAD", count_left - 5 - 6 - 10) + 3
    assert_heart(fav, x, theme.band("GratefulDead")[1])
    assert x + 7 + 6 <= count_left + 1
    box = (count_left - 2, 0, screens.W, 16)
    assert fav.crop(box).tobytes() == plain.crop(box).tobytes()


@pytest.mark.parametrize("tapes", [1, 9])
def test_r5_the_longest_name_ends_in_an_ellipsis_and_the_heart_stays_inside(tapes, monkeypatch):
    name = "King Gizzard & The Lizard Wizard"
    monkeypatch.setattr(theme, "_overrides", {"KingGizzardAndTheLizardWizard": {"name": name}})
    view = dataclasses.replace(ui_samples.KG, fav=True, tapes=tapes)
    d = ImageDraw.Draw(Image.new("RGB", (screens.W, screens.H)))
    taken = int(d.textlength("9 TAPES", font=theme.LABEL())) + 6 if tapes > 1 else 0
    for picture, room in ((screens.playing(view), screens.W - 20), (dial_picture(view, days={14}), screens.W - 20 - taken)):
        assert screens.fit(d, name.upper(), theme.LABEL(), room).endswith("\u2026")
        x = drawn_name_end(name.upper(), room) + 3
        assert x + 6 <= screens.W - 6
        assert_heart(picture, x, theme.band(view.collection)[1])


@pytest.mark.parametrize("change, kw", [({}, {"settled": False}), ({"date": (5, 6, 1977)}, {}),
                                        ({}, {"top_left": "TODAY IN HISTORY"})])
def test_r5_the_dial_draws_no_heart_off_rest_on_an_empty_date_or_under_today_in_history(change, kw):
    view = dataclasses.replace(ui_samples.GD, **change)
    fav = dataclasses.replace(view, fav=True)
    assert dial_picture(fav, **kw).tobytes() == dial_picture(view, **kw).tobytes()


def test_r5_travel_and_ambient_draw_no_heart():
    fav = dataclasses.replace(ui_samples.GD, fav=True)
    for draw in (lambda s: screens.travel(s, 0.9, 1991), lambda s: screens.ambient(s, 6.0, title=1.0)):
        assert draw(fav).tobytes() == draw(ui_samples.GD).tobytes()


def test_r5_a_view_has_no_heart_unless_asked_for_and_the_flag_is_the_last_field():
    assert screens.ShowView("Phish", (1, 1, 1995)).fav is False
    assert dataclasses.fields(screens.ShowView)[-1].name == "fav"


@pytest.mark.parametrize("kind", ["Landing", "Opening", "Closing"])
def test_r5_a_heart_appears_and_goes_in_the_prebuilt_text_frames_with_no_change_of_track(kind):
    plain = ui_samples.GD
    fav = dataclasses.replace(plain, fav=True)
    assert prebuild.text_key(fav) != prebuild.text_key(plain)
    holder = prebuild.Prebuilt(kind, plain.collection, plain.date, 90)
    i = prebuild.TEXT[kind][-1] if kind != "Opening" else prebuild.TEXT[kind][0]
    for before, after in ((plain, fav), (fav, plain)):
        holder.want_text(before)
        holder.build(i, {"view": before, "turns": prebuild._opening_turns()})
        old = holder.frame(i, before)
        assert old is not None and holder.frame(i, after) is None  # a stale frame is drawn live instead
        holder.want_text(after)
        assert i in holder.missing()
        holder.build(i, {"view": after, "turns": prebuild._opening_turns()})
        assert holder.frame(i, after) not in (None, old)


def value_drawn(monkeypatch, row):
    """(text, font size) of the second line `main_menu` draws for `row`, the highlighted one."""
    seen, real = [], ImageDraw.ImageDraw.text

    def spy(self, xy, t, *args, **kw):
        seen.append((xy, t, kw["font"].size))
        return real(self, xy, t, *args, **kw)

    with monkeypatch.context() as patch:
        patch.setattr(ImageDraw.ImageDraw, "text", spy)
        screens.main_menu([row], 0, theme.band("GratefulDead")[1])
    (found,) = [(t, size) for xy, t, size in seen if xy == (8, 38)]
    return found


def test_r8_no_date_from_1966_to_2026_cuts_a_status_word(monkeypatch):
    d = ImageDraw.Draw(Image.new("RGB", (screens.W, screens.H)))
    # the widest date of each year stands for the year
    dates = [max((f"{m}/{day}/{y}" for m in range(1, 13) for day in range(1, 32)),
                 key=lambda t: d.textlength(t, font=theme.TEXT(10, "Medium"))) for y in range(1966, 2027)]
    for date in dates:
        for status in STATUSES:
            value = f"{date} \u00b7 {status}"
            assert value_drawn(monkeypatch, screens.RowView("Phish", value, "favorite"))[0] == value


def test_r8_a_favorite_value_is_11_px_when_it_fits_else_10_else_cut_at_11(monkeypatch):
    def drawn(value, kind="favorite"):
        return value_drawn(monkeypatch, screens.RowView("Phish", value, kind))

    fits = "5/8/1977 \u00b7 Card is full"
    tight = "10/30/2004 \u00b7 Waiting to save"
    long = "5/8/1977 \u00b7 Barton Hall, Cornell University, Ithaca, NY"
    assert drawn(fits) == (fits, 11)
    assert drawn(tight) == (tight, 10)
    cut, size = drawn(long)
    assert cut.endswith("\u2026") and size == 11
    other, size = drawn(tight, "item")
    assert other.endswith("\u2026") and size == 11


@pytest.mark.parametrize("name", S25)
def test_r39_each_new_picture_has_a_sample_a_reference_and_a_docstring(name):
    assert ui_samples.raqm_problem() is None, ui_samples.RAQM_MESSAGE
    with Image.open(ui_samples.REFERENCES / "screens" / f"{name}.png") as found:
        reference = found.convert("RGB")
    result = ui_samples.compare(reference, ui_samples.render_screen(name))
    assert result.ok, f"{name}: {result!r}"
    assert any(name in (f.__doc__ or "") for f in vars(screens).values() if inspect.isfunction(f))


# --- the menu: the FAVORITES row, the list and the remove question -----------------------

GD_BAND, PHISH = "GratefulDead", "Phish"
MENU_ISO, OTHER_ISO, EMPTY_ISO = "1969-03-05", "1977-05-08", "1970-01-01"
ROW_GD = favorites.FavRow(GD_BAND, "1977-05-08", "Barton Hall, Ithaca, NY", "saved", 0)
ROW_PHISH = favorites.FavRow(PHISH, "1995-12-31", "Madison Square Garden", "saved", 0)
ROW_KG = favorites.FavRow("KingGizzardAndTheLizardWizard", "2024-09-14", "The Gorge", "waiting", 0)
ROW_HERE = favorites.FavRow(GD_BAND, MENU_ISO, "Fillmore West", "saved", 0)


def fav_snapshot(**kw):
    dates = (MENU_ISO, OTHER_ISO)
    return adapters.Snapshot(dates, {d: (GD_BAND,) for d in dates}, {d: 1 for d in dates}, (1969, 1977), **kw)


def fav_rig(origin="dial", rows=(), snapshot=None, **kw):
    """A rig on `origin` whose favorites are `rows` (None: the app gave none). The show is that of MENU_ISO."""
    rig = MenuRig(favorites=rows, **kw).dial(snapshot=snapshot or fav_snapshot())
    rig.go_to(MENU_ISO)
    if origin != "dial":
        rig.start_show(MENU_ISO)
    if origin == "paused":
        rig.press("play_pause")
    if origin == "ambient":
        rig.run(50)
    assert rig.ctl.state == origin
    rig.commands()
    return rig


def open_list(rig):
    rig.press("month")
    to_row(rig, "menu", "FAVORITES")
    rig.press("select")
    assert rig.ctl.state == "favorites"
    return rig


def list_rows(rig):
    return rig.ctl._level_rows("favorites")


def to_row(rig, level, text):
    """Turn until the highlight of `level` is on the first row named `text`."""
    names = [r.text for r in rig.ctl._level_rows(level)]
    for _ in range(len(names)):
        at = rig.ctl.menus.at(level)
        if at == names.index(text):
            return
        rig.turn("month", 1 if at < names.index(text) else -1)
    assert rig.ctl.menus.at(level) == names.index(text)


def lit(rig):
    return list_rows(rig)[rig.ctl.menus.at("favorites")]


def shown_as(rows):
    """The rows as the screen writes them: a name is drawn in capitals."""
    return [(r.text.upper(), r.value, r.kind) for r in rows]


def drawn_like(rig, rows, sel):
    want = screens.main_menu(rows, sel, theme.band(GD_BAND)[1], "Favorites")
    return rig.last.draw().tobytes() == want.tobytes()


@pytest.mark.parametrize("count, value", [(0, "Hold YEAR to save a show"), (1, "1 show"), (12, "12 shows")])
def test_r6_the_favorites_row_follows_random_show_and_is_never_muted(count, value):
    rig = fav_rig(rows=(ROW_GD,) * count)
    rig.press("month")
    rows = rig.ctl._level_rows("menu")
    assert [r.text for r in rows][2:4] == ["RANDOM SHOW", "FAVORITES"]
    assert (rows[3].value, rows[3].kind) == (value, "item")


def test_r6_with_favorites_off_there_is_no_row_and_no_list():
    rig = fav_rig(rows=None)
    rig.press("month")
    assert "FAVORITES" not in [r.text for r in rig.ctl._level_rows("menu")]
    assert len(rig.ctl._level_rows("menu")) == 14


def test_r39_the_menu_pictures_are_drawn_from_the_rows_of_the_menu():
    facts = dict(today=(12, 17), today_count=6, tour=False, jack=True, level=80, favorites=12)
    rows = menus.main_rows("Grateful Dead", "This box", 9, "1977-05-08", True, **facts)
    assert [r.text.upper() for r in ui_samples.MAIN_ROWS] == [r.text for r in rows]
    assert ui_samples.MAIN_ROWS[3].value == rows[3].value


def test_r7_three_favorites_from_the_dial_in_order_with_the_first_one_lit():
    rig = open_list(fav_rig(rows=(ROW_GD, ROW_PHISH, ROW_HERE)))
    assert shown_as(list_rows(rig)) == [
        ("RANDOM FAVORITE", "Surprise me", "item"), ("REMOVE THIS SHOW", "3/5/1969 \u00b7 Grateful Dead", "item"),
        ("GRATEFUL DEAD", "5/8/1977 \u00b7 Barton Hall, Ithaca, NY", "favorite"),
        ("PHISH", "12/31/1995 \u00b7 Madison Square Garden", "favorite"),
        ("GRATEFUL DEAD", "3/5/1969 \u00b7 Fillmore West", "favorite"), ("BACK", "", "back")]
    assert rig.ctl.menus.at("favorites") == 2
    assert drawn_like(rig, list_rows(rig), 2)


@pytest.mark.parametrize("iso, rows, names, at", [
    (MENU_ISO, (), ["SAVE THIS SHOW", "BACK"], 0),
    (EMPTY_ISO, (), ["BACK"], 0),
    (MENU_ISO, (ROW_GD,), ["SAVE THIS SHOW", "GRATEFUL DEAD", "BACK"], 1),
    (EMPTY_ISO, (ROW_GD,), ["GRATEFUL DEAD", "BACK"], 0),
    (EMPTY_ISO, (ROW_GD, ROW_PHISH), ["RANDOM FAVORITE", "GRATEFUL DEAD", "PHISH", "BACK"], 1),
])
def test_r7_the_rows_depend_on_the_count_and_the_date(iso, rows, names, at):
    rig = fav_rig(rows=rows)
    rig.go_to(iso)
    open_list(rig)
    assert [r.text.upper() for r in list_rows(rig)] == names
    assert rig.ctl.menus.at("favorites") == at


@pytest.mark.parametrize("state, pct, venue, value", [
    ("saved", 0, "Winterland", "3/5/1969 \u00b7 Winterland"), ("saved", 0, "", "3/5/1969"),
    ("waiting", 0, "Winterland", "3/5/1969 \u00b7 Waiting to save"),
    ("saving", 40, "Winterland", "3/5/1969 \u00b7 Saving 40%"),
    ("full", 0, "Winterland", "3/5/1969 \u00b7 Card is full"),
    ("streams", 0, "Winterland", "3/5/1969 \u00b7 Streams only")])
def test_r7_the_second_line_says_the_venue_or_how_the_copy_stands(state, pct, venue, value):
    rig = fav_rig(rows=(favorites.FavRow(GD_BAND, MENU_ISO, venue, state, pct),))
    open_list(rig)
    assert list_rows(rig)[1].value == value


def test_r7_the_rows_match_the_sample_the_picture_was_approved_from():
    rows = menus.favorites_items((PHISH, "1995-12-31"), (ROW_GD, ROW_PHISH), {})
    assert shown_as(i.row for i in rows) == shown_as(ui_samples.FAV_ROWS)


@pytest.mark.parametrize("origin", ["dial", "playing", "paused", "ambient"])
def test_r7_the_this_show_row_is_about_the_screen_the_menu_opened_from(origin):
    rig = open_list(fav_rig(origin, rows=(ROW_HERE,)))
    assert (list_rows(rig)[0].text, list_rows(rig)[0].value) == ("REMOVE THIS SHOW", "3/5/1969 \u00b7 Grateful Dead")


def test_r7_from_the_dial_over_another_date_the_row_is_about_that_date():
    rig = fav_rig("playing", rows=(ROW_HERE,))
    rig.turn("day", 1)  # the Dial over the show
    rig.go_to(OTHER_ISO)
    open_list(rig)
    assert (list_rows(rig)[0].text, list_rows(rig)[0].value) == ("SAVE THIS SHOW", "5/8/1977 \u00b7 Grateful Dead")


@pytest.mark.parametrize("origin", ["playing", "paused"])
def test_r2_a_tape_that_cannot_be_saved_has_no_this_show_row(origin):
    rig = fav_rig(origin)
    rig.ctl.tape = dataclasses.replace(rig.ctl.tape, savable=False)
    open_list(rig)
    assert [r.text for r in list_rows(rig)] == ["BACK"]


def test_r2_a_date_whose_tape_cannot_be_saved_has_no_this_show_row_on_the_dial():
    rig = fav_rig(snapshot=fav_snapshot(unsavable=frozenset({(MENU_ISO, GD_BAND)})))
    open_list(rig)
    assert [r.text for r in list_rows(rig)] == ["BACK"]


def test_r2_while_a_load_runs_the_playing_screen_has_no_this_show_row():
    rig = fav_rig("playing")
    rig.ctl.loading = ui_states.Loading(OTHER_ISO, 0, rig.clock(), None, True)
    open_list(rig)
    assert [r.text for r in list_rows(rig)] == ["BACK"]


def test_r2_the_snapshot_names_the_shows_whose_first_tape_has_no_record():
    def tape(artist, raw):
        return types.SimpleNamespace(artist=artist, raw=raw)

    archive = types.SimpleNamespace(
        dates=[MENU_ISO], year_list=lambda: [1969],
        tape_dates={MENU_ISO: [tape("Plexed", None), tape(GD_BAND, {}), tape("Plexed", {}), tape(GD_BAND, None)]})
    assert adapters.Snapshot.of(archive).unsavable == {(MENU_ISO, "Plexed")}


@pytest.mark.parametrize("control, state", [("month", "menu"), ("stop", "playing")])
def test_r7_month_goes_to_the_menu_and_stop_to_the_screen_under_it(control, state):
    rig = open_list(fav_rig("playing", rows=(ROW_GD,)))
    rig.press(control)
    assert rig.ctl.state == state and rig.commands() == []


def test_r7_back_returns_to_the_menu_on_its_favorites_row_and_30_s_close_the_list():
    rig = open_list(fav_rig(rows=(ROW_GD,)))
    to_row(rig, "favorites", "BACK")
    rig.press("select")
    assert rig.ctl.state == "menu"
    assert rig.ctl._level_rows("menu")[rig.ctl.menus.at("menu")].text == "FAVORITES"
    rig.press("select")
    rig.after(29)
    assert rig.ctl.state == "favorites"
    rig.after(2)
    assert rig.ctl.state == "dial"


def test_r7_the_music_buttons_work_under_the_list_and_a_show_that_ends_there_is_drawn_ended():
    rig = open_list(fav_rig("playing"))
    rig.press("play_pause")
    assert rig.ctl.state == "favorites" and rig.commands() == [("pause",)]
    rig.press("play_pause")
    rig.ctl.on_ended()
    rig.press("stop")
    assert rig.ctl.state == "paused" and rig.ctl.play_state == "ended"


def test_r9_fifty_messages_in_a_second_redraw_once_and_then_the_last_one():
    rig = open_list(fav_rig(rows=(ROW_GD,)))
    before = len(rig.renderer.posts)
    for pct in range(50):
        rig.ctl.on_favorites((ROW_GD._replace(state="saving", pct=pct),))
        rig.after(0.019)
    assert len(rig.renderer.posts) - before <= 1
    rig.after(1.0)
    assert len(rig.renderer.posts) - before == 2
    assert list_rows(rig)[1].value == "5/8/1977 \u00b7 Saving 49%"
    assert drawn_like(rig, list_rows(rig), rig.ctl.menus.at("favorites"))
    rig.after(5.0)
    assert len(rig.renderer.posts) - before == 2


def test_r9_rows_that_change_nothing_draw_nothing():
    rig = open_list(fav_rig(rows=(ROW_GD,)))
    before = len(rig.renderer.posts)
    rig.ctl.on_favorites((ROW_GD,))
    rig.after(2.0)
    assert len(rig.renderer.posts) == before


@pytest.mark.parametrize("state", ["dial", "playing", "paused", "menu", "confirm"])
def test_r9_rows_draw_nothing_on_any_screen_but_the_list(state):
    if state in ("dial", "playing", "paused"):
        rig = fav_rig(state, rows=(ROW_GD,))
    else:
        rig = fav_rig(rows=(ROW_HERE,))
        if state == "menu":
            rig.press("month")
        else:
            open_list(rig)
            to_row(rig, "favorites", "REMOVE THIS SHOW")
            rig.press("select")
    assert rig.ctl.state == state
    before = len(rig.renderer.posts)
    rig.ctl.on_favorites((ROW_PHISH,))
    assert len(rig.renderer.posts) == before


def test_r9_the_highlight_stays_on_its_show_while_the_rows_around_it_change():
    rig = open_list(fav_rig(rows=(ROW_GD, ROW_PHISH)))
    to_row(rig, "favorites", "Phish")
    rig.ctl.on_favorites((ROW_KG, ROW_GD, ROW_PHISH))
    assert lit(rig).value.startswith("12/31/1995")
    rig.after(2.0)
    rig.ctl.on_favorites((ROW_PHISH,))  # the random row goes too, so the place in the list moves by two
    assert lit(rig).value.startswith("12/31/1995")
    assert drawn_like(rig, list_rows(rig), rig.ctl.menus.at("favorites"))


@pytest.mark.parametrize("gone, at_first, then", [
    ("Phish", "PHISH", "KING GIZZARD"),  # the row that moved up into its place
    ("Grateful Dead", "GRATEFUL DEAD", "PHISH"),
])
def test_r9_a_favorite_that_is_gone_leaves_the_highlight_in_its_place(gone, at_first, then):
    names = {GD_BAND: "Grateful Dead", PHISH: "Phish"}
    rows = (ROW_GD, ROW_PHISH, ROW_KG)
    rig = open_list(fav_rig(rows=rows))
    to_row(rig, "favorites", gone)
    assert lit(rig).text.upper() == at_first
    rig.ctl.on_favorites(tuple(r for r in rows if names.get(r.band) != gone))
    assert lit(rig).text.upper().startswith(then)


def test_r9_a_turn_moves_from_the_row_the_screen_shows_while_new_rows_wait():
    rig = open_list(fav_rig(rows=(ROW_GD, ROW_PHISH)))
    rig.ctl.on_favorites((ROW_GD, ROW_PHISH._replace(state="waiting")))  # drawn at once
    rig.ctl.on_favorites((ROW_KG, ROW_GD, ROW_PHISH))  # held back
    rig.turn("month", 1)
    assert lit(rig).text == "Phish"


def test_r9_a_show_that_lands_under_the_list_takes_over_the_this_show_row():
    rig = open_list(fav_rig("playing", rows=(ROW_HERE,)))
    rig.ctl.loading = ui_states.Loading(OTHER_ISO, 0, rig.clock(), None, True)
    rig.ctl.on_playing(ui_states.Tape(GD_BAND, datetime.date(1977, 5, 8), titles=("One",)))
    assert rig.ctl.state == "favorites"
    assert (list_rows(rig)[0].text, list_rows(rig)[0].value) == ("SAVE THIS SHOW", "5/8/1977 \u00b7 Grateful Dead")
    assert drawn_like(rig, list_rows(rig), rig.ctl.menus.at("favorites"))


def ask_remove(origin="playing", rows=(ROW_HERE, ROW_GD), **kw):
    rig = open_list(fav_rig(origin, rows=rows, **kw))
    to_row(rig, "favorites", "REMOVE THIS SHOW")
    rig.press("select")
    assert rig.ctl.state == "confirm"
    return rig


def test_r11_remove_this_show_asks_with_cancel_first():
    rig = ask_remove()
    assert [r.text for r in rig.ctl._level_rows("confirm")] == ["CANCEL", "REMOVE"]
    want = screens.confirm("Favorites", "Remove it?", "Deletes the copy on this box.", "Remove", 0,
                           theme.band(GD_BAND)[1])
    assert rig.last.draw().tobytes() == want.tobytes()
    assert rig.commands() == []


@pytest.mark.parametrize("control, sel, commands", [
    ("select", 0, []), ("month", 0, []), ("month", 1, []), ("select", 1, [("fav_remove", GD_BAND, MENU_ISO)]),
    ("day", 1, [("fav_remove", GD_BAND, MENU_ISO)]),
])
def test_r11_cancel_month_and_remove_return_to_the_list_and_only_remove_removes(control, sel, commands):
    rig = ask_remove(tour=True)
    if sel:
        rig.turn("month", 1)
    rig.press(control)
    assert rig.ctl.state == "favorites" and rig.commands() == commands
    assert rig.ctl.tour is True and rig.ctl.play_state == "play"
    assert lit(rig).text == "REMOVE THIS SHOW"


@pytest.mark.parametrize("how", ["stop", "idle"])
def test_r11_stop_and_the_time_out_leave_the_menu_and_remove_nothing(how):
    rig = ask_remove("dial")
    if how == "stop":
        rig.press("stop")
    else:
        rig.after(31)
    assert rig.ctl.state == "dial" and rig.commands() == []


def test_r11_the_question_keeps_its_show_while_rows_and_the_playing_show_change():
    rig = ask_remove()
    rig.ctl.loading = ui_states.Loading(OTHER_ISO, 0, rig.clock(), None, True)
    rig.ctl.on_playing(ui_states.Tape(GD_BAND, datetime.date(1977, 5, 8), titles=("One",)))
    rig.ctl.on_favorites((ROW_PHISH, ROW_GD))
    assert rig.ctl.state == "confirm"
    rig.commands()
    rig.turn("month", 1)
    rig.press("select")
    assert rig.commands() == [("fav_remove", GD_BAND, MENU_ISO)]


def test_r11_after_the_rows_arrive_the_removed_show_is_gone_from_the_list():
    rig = ask_remove()
    rig.turn("month", 1)
    rig.press("select")
    rig.ctl.on_favorites((ROW_GD,))
    assert [r.text for r in list_rows(rig)] == ["SAVE THIS SHOW", "Grateful Dead", "BACK"]
    assert lit(rig).text == "SAVE THIS SHOW"


def test_r11_another_question_still_returns_to_the_menu():
    rig = ask_remove()
    rig.press("month")
    rig.press("month")
    to_row(rig, "menu", "RESTART")
    rig.press("select")
    rig.press("month")
    assert rig.ctl.state == "menu"


# --- the controller: YEAR, the notice, the list's picks and a band that is not chosen --------

PLAYING_ORIGINS = ("playing", "paused", "stopped", "ended")
ROW_SAME = favorites.FavRow(PHISH, MENU_ISO, "The Phish Hall", "saved", 0)  # a band not chosen, on the Dial's date
SAVE_LABEL, REMOVE_LABEL = "HOLD: SAVE SHOW", "HOLD: REMOVE SHOW"


def two_bands():
    dates = (MENU_ISO, OTHER_ISO)
    return adapters.Snapshot(dates, {MENU_ISO: (GD_BAND, PHISH), OTHER_ISO: (GD_BAND,)}, {MENU_ISO: 2, OTHER_ISO: 1},
                             (1969, 1977))


def a_tape(band=GD_BAND, iso=MENU_ISO, **kw):
    kw.setdefault("titles", ("One", "Two", "Three"))
    return ui_states.Tape(band, datetime.date.fromisoformat(iso), venue="The Hall", **kw)


def screen_rig(origin, rows=(), **kw):
    """`fav_rig`, with the two other shapes of the Paused screen."""
    rig = fav_rig("playing" if origin in ("stopped", "ended") else origin, rows=rows, **kw)
    if origin == "stopped":
        rig.press("stop")
    if origin == "ended":
        rig.ctl.on_ended()
    if origin == "dial":
        rig.ctl._post_dial()  # `go_to` moves the date without drawing it
    rig.commands()
    return rig


def to_show(rig, row):
    """Turn the list's highlight onto the favorite `row`."""
    keys = [item.key for item in rig.ctl._listed]
    want = keys.index(("fav", row.band, row.iso))
    for _ in range(len(keys)):
        at = rig.ctl.menus.at("favorites")
        if at != want:
            rig.turn("month", 1 if at < want else -1)
    assert rig.ctl.menus.at("favorites") == want


def pick(rig, row):
    """Menu > Favorites > `row`, Select."""
    if rig.ctl.state != "favorites":
        open_list(rig)
    to_show(rig, row)
    rig.press("select")


def land(rig, tape):
    rig.ctl.on_playing(tape)
    rig.ctl.call_done("play")


def foreign_rig(dial=OTHER_ISO, rows=(ROW_SAME,), **kw):
    """Playing a band that is not chosen, picked from the list while the Dial is on `dial`."""
    rig = fav_rig(rows=rows, **kw)
    rig.go_to(dial)
    pick(rig, ROW_SAME)
    land(rig, a_tape(PHISH, foreign=True, index=-1))
    rig.ctl.on_position(0.0, 200.0, rig.clock())
    assert rig.ctl.state == "playing"
    rig.commands()
    return rig


def dial_date(rig):
    return rig.ctl.model.fmtdate()


def to_the_dial(rig, iso=MENU_ISO):
    rig.turn("day", 1)
    rig.go_to(iso)
    rig.ctl._post_dial()


def hold_year(rig):
    rig.hold("year")


@pytest.mark.parametrize("origin", PLAYING_ORIGINS)
def test_r1_the_hold_on_a_playing_screen_saves_the_loaded_tape(origin):
    rig = screen_rig(origin)
    hold_year(rig)
    assert rig.commands() == [("fav_save", GD_BAND, MENU_ISO, 0, True)]


@pytest.mark.parametrize("origin", PLAYING_ORIGINS + ("ambient",))
def test_r1_save_this_show_on_a_playing_screen_saves_the_loaded_tape(origin):
    rig = open_list(screen_rig(origin))
    to_row(rig, "favorites", "SAVE THIS SHOW")
    rig.press("select")
    assert rig.commands() == [("fav_save", GD_BAND, MENU_ISO, 0, True)]
    assert rig.ctl.state == "favorites"


def save_from_the_dial(rig, how):
    if how == "hold":
        hold_year(rig)
    else:
        open_list(rig)
        to_row(rig, "favorites", "SAVE THIS SHOW")
        rig.press("select")


@pytest.mark.parametrize("how", ["hold", "row"])
@pytest.mark.parametrize("after, loaded", [("playing", True), ("paused", True), ("stopped", False), ("ended", False)])
def test_r1_from_the_dial_the_loaded_tape_is_saved_only_while_it_plays_or_is_paused(how, after, loaded):
    rig = screen_rig(after)
    to_the_dial(rig)
    rig.commands()
    save_from_the_dial(rig, how)
    assert rig.commands() == [("fav_save", GD_BAND, MENU_ISO, 0, loaded)]


@pytest.mark.parametrize("how", ["hold", "row"])
def test_r1_another_date_on_the_dial_saves_what_select_would_start(how):
    rig = screen_rig("playing")
    to_the_dial(rig, OTHER_ISO)
    rig.commands()
    save_from_the_dial(rig, how)
    assert rig.commands() == [("fav_save", GD_BAND, OTHER_ISO, 0, False)]


@pytest.mark.parametrize("how", ["hold", "row"])
def test_r1_band_2_of_2_is_saved_while_band_1_of_that_date_plays(how):
    rig = screen_rig("playing")
    rig.ctl.on_snapshot(two_bands())  # the second band of the date arrives while the first plays
    to_the_dial(rig)
    rig.press("day")  # the other band of the date
    rig.commands()
    save_from_the_dial(rig, how)
    assert rig.commands() == [("fav_save", PHISH, MENU_ISO, 1, False)]


def test_r1_a_foreign_show_is_saved_under_its_own_band():
    rig = foreign_rig(rows=(ROW_SAME,))
    rig.ctl.on_favorites(())
    hold_year(rig)
    assert rig.commands() == [("fav_save", PHISH, MENU_ISO, 0, True)]
    to_the_dial(rig)  # the Dial on that date is about the chosen band, not about the show that plays
    rig.commands()
    hold_year(rig)
    assert rig.commands() == [("fav_save", GD_BAND, MENU_ISO, 0, False)]


def test_r1_a_drawn_row_whose_show_is_no_longer_loaded_saves_what_select_would_start():
    rig = open_list(screen_rig("playing", rows=(ROW_GD,)))
    to_row(rig, "favorites", "SAVE THIS SHOW")
    rig.ctl.tape = a_tape(GD_BAND, OTHER_ISO)  # the list is not redrawn yet
    rig.press("select")
    assert rig.commands() == [("fav_save", GD_BAND, MENU_ISO, 0, False)]


@pytest.mark.parametrize("state", ["dial"] + list(PLAYING_ORIGINS))
@pytest.mark.parametrize("rows, label", [((), SAVE_LABEL), ((ROW_HERE,), REMOVE_LABEL), ((ROW_SAME,), SAVE_LABEL)])
def test_r2_the_year_label_on_every_screen_that_has_one(state, rows, label):
    assert screen_rig(state, rows=rows).ctl.label_for("year") == label


def test_r2_the_label_follows_the_band_the_dial_shows():
    rig = fav_rig(rows=(ROW_SAME,), snapshot=two_bands())
    rig.ctl._post_dial()
    assert rig.ctl.label_for("year") == SAVE_LABEL
    rig.press("day")
    assert rig.ctl.label_for("year") == REMOVE_LABEL


@pytest.mark.parametrize("state", ["dial", "playing", "paused"])
def test_r2_no_label_and_no_action_without_favorites(state):
    rig = screen_rig(state, rows=None)
    assert rig.ctl.label_for("year") is None
    hold_year(rig)
    assert rig.commands() == [] and rig.ctl.state == state


def test_r2_no_label_and_no_action_on_an_empty_date():
    rig = fav_rig()
    rig.go_to(EMPTY_ISO)
    rig.ctl._post_dial()
    assert rig.ctl.label_for("year") is None
    hold_year(rig)
    assert rig.commands() == [] and rig.ctl.state == "dial"


def test_r2_no_label_for_a_plex_or_local_tape():
    rig = fav_rig(snapshot=fav_snapshot(unsavable=frozenset({(MENU_ISO, GD_BAND)})))
    rig.ctl._post_dial()
    assert rig.ctl.label_for("year") is None
    hold_year(rig)
    assert rig.commands() == []
    rig = screen_rig("playing")
    rig.ctl.tape = dataclasses.replace(rig.ctl.tape, savable=False)
    rig.press("play_pause")
    assert rig.ctl.label_for("year") is None
    rig.commands()
    hold_year(rig)
    assert rig.commands() == []


def test_r2_no_label_while_a_load_runs_and_it_comes_back_when_the_load_is_given_up():
    rig = screen_rig("playing", tour=True)
    rig.press("month")
    rig.ctl.on_ended()  # tour mode: the next show loads under the menu
    assert rig.ctl.loading is not None
    rig.press("stop")
    assert rig.ctl.state == "paused" and rig.ctl.label_for("year") is None
    rig.commands()
    hold_year(rig)
    assert rig.commands() == []
    rig.ctl.on_player_error()
    assert rig.ctl.label_for("year") == SAVE_LABEL


@pytest.mark.parametrize("control", ["month", "tapes"])
def test_r2_no_label_on_any_other_screen(control):
    rig = screen_rig("playing")
    if control == "month":
        rig.press("month")
    else:
        rig.hold("day")  # screen off
    assert rig.ctl.label_for("year") is None


def test_r2_new_rows_change_the_label_with_no_screen_change():
    rig = screen_rig("playing")
    rig.ctl.on_favorites((ROW_HERE,))
    assert rig.ctl.label_for("year") == REMOVE_LABEL


def test_r2_the_hold_reads_the_favorite_state_again_when_it_fires():
    rig = screen_rig("playing")
    rig.ctl.favorites = (ROW_HERE,)  # saved since the label was made
    assert rig.ctl.label_for("year") == SAVE_LABEL
    hold_year(rig)
    assert rig.ctl.state == "confirm" and rig.commands() == []


def test_r2_no_other_hold_changes():
    assert screen_rig("playing", rows=None).ctl._labels == {
        k: v for k, v in screen_rig("playing").ctl._labels.items() if k != "year"}


def year_events(rig, seconds):
    """YEAR held for `seconds` through the input model, with the controller taking each event as it comes."""
    model = InputModel(rig.ctl.label_for, lambda: rig.ctl.screen)
    seen = []

    def feed(events):
        for event in events:
            seen.append(event.kind)
            rig.ctl.handle(event)

    start = rig.clock()
    feed(model.press("year", start))
    step = 0.05
    while rig.clock() - start < seconds - 1e-9:
        rig.clock.advance(step)
        feed(model.tick(rig.clock()))
    feed(model.release("year", rig.clock()))
    return seen


def on_this_day_rig(rows):
    rig = fav_rig(rows=rows, today=datetime.date(2026, 5, 8))
    rig.go_to(MENU_ISO)
    rig.ctl._post_dial()
    return rig


def test_r3_a_short_press_of_year_acts_on_release_and_does_what_it_did():
    rig = on_this_day_rig(())
    assert year_events(rig, 0.2) == ["tap"]
    assert dial_date(rig) == OTHER_ISO and rig.commands() == []


@pytest.mark.parametrize("seconds", [1.0, 5.0])
def test_r3_a_hold_of_year_gives_one_action_and_its_release_nothing(seconds):
    rig = on_this_day_rig(())
    kinds = year_events(rig, seconds)
    assert kinds.count("hold") == 1 and "tap" not in kinds and "press" not in kinds
    assert dial_date(rig) == MENU_ISO and rig.commands() == [("fav_save", GD_BAND, MENU_ISO, 0, False)]


def test_r3_a_long_hold_over_a_favorite_asks_once_and_the_release_does_not_answer():
    rig = on_this_day_rig((ROW_HERE,))
    year_events(rig, 3.0)
    assert rig.ctl.state == "confirm" and rig.commands() == []


def test_r3_without_a_label_year_acts_on_the_press():
    rig = on_this_day_rig(None)
    assert year_events(rig, 1.0) == ["press"]
    assert dial_date(rig) == OTHER_ISO


@pytest.mark.parametrize("state", ["playing", "paused"])
def test_r3_a_short_press_of_year_on_a_playing_screen_does_nothing(state):
    rig = screen_rig(state)
    assert year_events(rig, 0.2) == ["tap"]
    assert rig.ctl.state == state and rig.commands() == []


HINTS = [("copy", "Copying it to this box."), ("audience", "Copying an audience tape for offline."),
         ("another", "Copying another tape for offline."), ("streams", "This one streams only.")]


def saved_from(origin):
    """A rig on `origin` with a save just asked for, its answer not in yet."""
    if origin == "favorites":
        rig = open_list(screen_rig("playing"))
        to_row(rig, "favorites", "SAVE THIS SHOW")
        rig.press("select")
    else:
        rig = screen_rig(origin)
        hold_year(rig)
    rig.commands()
    return rig


def notice_drawn(rig, message, hint):
    want = screens.notice("Favorites", message, hint, theme.band(GD_BAND)[1])
    return rig.ctl.state == "notice" and rig.last.draw().tobytes() == want.tobytes()


@pytest.mark.parametrize("origin", ["dial", "playing", "paused", "stopped", "favorites"])
@pytest.mark.parametrize("kind, hint", HINTS)
def test_r4_the_notice_names_how_the_copy_will_go_and_returns_after_2_s(origin, kind, hint):
    rig = saved_from(origin)
    before = rig.ctl.state
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, kind)
    assert notice_drawn(rig, "Favorite added", hint)
    rig.after(1.9)
    assert rig.ctl.state == "notice"
    rig.after(0.2)
    assert rig.ctl.state == before and rig.commands() == []


def test_r4_a_save_that_failed_says_so():
    rig = saved_from("playing")
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, "failed")
    assert notice_drawn(rig, "Couldn't add it", None)


@pytest.mark.parametrize("control", ["select", "play_pause", "stop", "ffwd", "rewind", "month", "day", "year", "turn"])
def test_r4_any_control_closes_the_notice_and_does_nothing_else(control):
    rig = saved_from("playing")
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, "copy")
    rig.turn("day", 1) if control == "turn" else rig.press(control)
    assert rig.ctl.state == "playing" and rig.commands() == [] and dial_date(rig) == MENU_ISO


@pytest.mark.parametrize("origin", ["playing", "favorites"])
def test_r4_a_show_that_ends_under_the_notice_is_drawn_ended(origin):
    rig = saved_from(origin)
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, "copy")
    rig.ctl.on_ended()
    rig.after(2.1)
    if origin == "favorites":
        assert rig.ctl.state == "favorites"
        rig.press("stop")
    assert rig.ctl.state == "paused" and rig.ctl.play_state == "ended"


def test_r4_tour_mode_goes_on_under_the_notice():
    rig = screen_rig("playing", tour=True)
    hold_year(rig)
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, "copy")
    rig.commands()
    rig.ctl.on_ended()
    assert rig.ctl.state == "notice" and rig.commands() == [("play", OTHER_ISO, 0)]


@pytest.mark.parametrize("leave", ["month", "play_pause", None])
def test_r4_no_notice_once_the_screen_is_another_one_or_none_was_asked_for(leave):
    rig = saved_from("playing") if leave else screen_rig("playing")
    if leave:
        rig.press(leave)
    state = rig.ctl.state
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, "copy")
    assert rig.ctl.state == state


def test_r4_one_save_gets_one_notice():
    rig = saved_from("playing")
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, "copy")
    rig.after(2.1)
    rig.ctl.on_fav_saved(GD_BAND, MENU_ISO, "copy")
    assert rig.ctl.state == "playing"


def drawn_view(rig):
    request = rig.last
    return getattr(request, "show", None) or request.view


@pytest.mark.parametrize("state", ["dial", "playing", "paused", "stopped"])
def test_r9_the_heart_comes_and_goes_with_the_rows_in_one_picture(state):
    rig = screen_rig(state)
    before = len(rig.renderer.posts)
    rig.ctl.on_favorites((ROW_HERE,))
    assert len(rig.renderer.posts) == before + 1 and drawn_view(rig).fav is True
    rig.ctl.on_favorites((ROW_HERE, ROW_PHISH))  # the heart of this screen does not change
    assert len(rig.renderer.posts) == before + 1
    rig.ctl.on_favorites(())
    assert len(rig.renderer.posts) == before + 2 and drawn_view(rig).fav is False


@pytest.mark.parametrize("state", ["menu", "tapes", "notice", "travel", "ambient", "sleep"])
def test_r9_a_screen_with_no_heart_gets_no_picture_for_new_rows(state):
    rig = screen_rig("playing")
    if state == "menu":
        rig.press("month")
    elif state == "tapes":
        rig.ctl.tapes_of = lambda iso: ("a", "b")
        rig.ctl._enter("playing")
        rig.hold("select")
    elif state == "notice":
        rig.ctl.show_notice("T", "m", None, 10.0)
    elif state == "travel":
        to_the_dial(rig, OTHER_ISO)
        rig.press("select")
    elif state == "ambient":
        rig.run(50)
    else:
        rig.hold("day")
    assert rig.ctl.state == state
    before = len(rig.renderer.posts)
    rig.ctl.on_favorites((ROW_HERE,))
    assert len(rig.renderer.posts) == before


def lit_dot(rig):
    """The row of the list that the last picture marks."""
    rows, sel = list_rows(rig), rig.ctl.menus.at("favorites")
    acc = theme.band(GD_BAND)[1]
    want = rig.last.draw().tobytes()
    return [i for i in [None, *range(len(rows))]
            if screens.main_menu(rows, sel, acc, "Favorites", current=i).tobytes() == want]


@pytest.mark.parametrize("origin", PLAYING_ORIGINS)
def test_r7_the_dot_is_on_the_loaded_show(origin):
    rig = open_list(screen_rig(origin, rows=(ROW_GD, ROW_HERE)))
    assert lit_dot(rig) == [3]


def test_r7_no_dot_with_nothing_loaded_and_it_follows_a_show_that_lands_under_the_list():
    rig = open_list(fav_rig(rows=(ROW_GD, ROW_HERE)))
    assert rig.ctl._dot is None and None in lit_dot(rig) and 3 not in lit_dot(rig)
    # the loaded show's row is under the highlight at first, where no dot can be seen: the new one is below it
    rig = open_list(screen_rig("playing", rows=(ROW_HERE, ROW_GD)))
    rig.after(2.0)
    rig.ctl.loading = ui_states.Loading(OTHER_ISO, 0, rig.clock(), None, True)
    rig.ctl.on_playing(a_tape(GD_BAND, OTHER_ISO))
    assert lit_dot(rig) == [next(i for i, item in enumerate(rig.ctl._listed)
                                 if item.key == ("fav", GD_BAND, OTHER_ISO))]


def test_r10_select_on_a_favorite_of_the_chosen_band_dials_it_and_loads_it_with_its_band():
    rig = fav_rig(rows=(ROW_GD,))
    pick(rig, ROW_GD)
    assert rig.ctl.state == "travel" and dial_date(rig) == OTHER_ISO
    assert rig.commands() == [("play", OTHER_ISO, 0, None, GD_BAND)]
    assert isinstance(rig.last, Travel) and rig.ctl.loading.band == GD_BAND


def test_r10_a_favorite_of_the_second_band_of_a_date_dials_that_band():
    rig = fav_rig(rows=(ROW_SAME,), snapshot=two_bands())
    pick(rig, ROW_SAME)
    assert rig.commands() == [("play", MENU_ISO, 1, None, PHISH)] and rig.ctl.model.shownum == 1
    land(rig, a_tape(PHISH, shownum=1))
    assert rig.ctl.state == "playing"


@pytest.mark.parametrize("origin", ["playing", "paused"])
def test_r10_select_on_the_loaded_show_returns_to_it(origin):
    rig = open_list(screen_rig(origin, rows=(ROW_HERE,)))
    to_show(rig, ROW_HERE)
    rig.press("select")
    assert rig.ctl.state == origin and rig.commands() == []


@pytest.mark.parametrize("origin", ["stopped", "ended"])
def test_r10_select_on_a_stopped_favorite_loads_it_again(origin):
    rig = open_list(screen_rig(origin, rows=(ROW_HERE,)))
    to_show(rig, ROW_HERE)
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.commands() == [("play", MENU_ISO, 0, None, GD_BAND)]


@pytest.mark.parametrize("state", ["playing", "stopped"])
def test_r10_random_favorite_takes_the_trip_and_never_picks_the_loaded_one(state):
    for seed in range(12):
        rig = open_list(screen_rig(state, rows=(ROW_HERE, ROW_GD), extra={"rng": random.Random(seed)}))
        to_row(rig, "favorites", "RANDOM FAVORITE")
        rig.press("select")
        assert isinstance(rig.last, RandomTrip) and rig.ctl.state == "travel"
        assert rig.commands() == [("play", OTHER_ISO, 0, None, GD_BAND)]


def test_r10_random_favorite_of_a_band_not_chosen_leaves_the_dial():
    rig = open_list(fav_rig(rows=(ROW_PHISH, ROW_SAME), extra={"rng": random.Random(1)}))
    to_row(rig, "favorites", "RANDOM FAVORITE")
    rig.press("select")
    (command,) = rig.commands()
    assert command[0] == "play" and command[4] == PHISH and dial_date(rig) == MENU_ISO


@pytest.mark.parametrize("state", ["dial", "playing", "paused", "stopped", "ended"])
def test_r11_the_hold_on_a_favorite_asks_about_it(state):
    rig = screen_rig(state, rows=(ROW_HERE,))
    hold_year(rig)
    assert rig.ctl.state == "confirm" and rig.commands() == []
    want = screens.confirm("Favorites", "Remove it?", "Deletes the copy on this box.", "Remove", 0,
                           theme.band(GD_BAND)[1])
    assert rig.last.draw().tobytes() == want.tobytes()


@pytest.mark.parametrize("state", ["dial", "playing", "paused", "ended"])
@pytest.mark.parametrize("control, sel, commands", [
    ("select", 0, []), ("month", 0, []), ("month", 1, []), ("select", 1, [("fav_remove", GD_BAND, MENU_ISO)]),
    ("year", 1, [("fav_remove", GD_BAND, MENU_ISO)]), ("stop", 1, []), ("idle", 1, []),
])
def test_r11_every_exit_of_the_question_from_the_hold_returns_to_its_screen(state, control, sel, commands):
    rig = screen_rig(state, rows=(ROW_HERE,))
    rig.ctl.tour = True  # set after the show ended: tour mode would have gone on to the next one
    play_state = rig.ctl.play_state
    hold_year(rig)
    if sel:
        rig.turn("month", 1)
    rig.after(31) if control == "idle" else rig.press(control)
    assert rig.ctl.state == {"ended": "paused"}.get(state, state)
    assert [c for c in rig.commands() if c[0] != "save"] == commands  # the 30 s wait passes the periodic save
    assert (rig.ctl.play_state, rig.ctl.tour) == (play_state, True)


def test_r11_the_question_from_the_hold_keeps_its_show():
    rig = screen_rig("playing", rows=(ROW_HERE, ROW_GD))
    hold_year(rig)
    rig.ctl.loading = ui_states.Loading(OTHER_ISO, 0, rig.clock(), None, True)
    rig.ctl.on_playing(a_tape(GD_BAND, OTHER_ISO))
    rig.ctl.on_favorites((ROW_GD,))
    rig.commands()
    rig.turn("month", 1)
    rig.press("select")
    assert rig.commands() == [("fav_remove", GD_BAND, MENU_ISO)]


def arriving_report(rig, row_of_load):
    """The reports of the two shows of one date: the chosen band's and the other one's."""
    return {"foreign": a_tape(PHISH, foreign=True, index=-1), "chosen": a_tape(GD_BAND)}[row_of_load]


@pytest.mark.parametrize("first", ["foreign", "chosen"])
def test_r12_a_late_report_of_one_show_never_lands_on_the_other_of_its_date(first):
    rig = fav_rig(rows=(ROW_SAME,))
    start = {"foreign": lambda: pick(rig, ROW_SAME), "chosen": lambda: rig.press("select")}
    second = "chosen" if first == "foreign" else "foreign"
    start[first]()
    rig.press("stop")  # cancel
    start[second]()
    rig.ctl.on_playing(arriving_report(rig, first))
    assert rig.ctl.state == "travel" and rig.ctl.tape is None
    rig.ctl.on_playing(arriving_report(rig, second))
    assert rig.ctl.state == "playing" and rig.ctl.tape.collection == (PHISH if second == "foreign" else GD_BAND)


def test_r12_a_second_pick_of_the_loading_show_is_told_apart_by_its_band():
    rig = fav_rig(rows=(ROW_SAME,))
    rig.ctl.loading = ui_states.Loading(MENU_ISO, 0, rig.clock(), None, True)  # tour mode loads the chosen band
    rig.ctl._start_travel(MENU_ISO, 0, rig.clock(), band=PHISH)
    assert rig.commands() == [("cancel_play",), ("play", MENU_ISO, 0, None, PHISH)]
    rig.ctl.loading = ui_states.Loading(MENU_ISO, 0, rig.clock(), None, True)
    rig.ctl._start_travel(MENU_ISO, 0, rig.clock(), band=GD_BAND)  # the same show, so that play is the one
    assert rig.commands() == []


def test_r12_retry_keeps_the_band():
    rig = fav_rig(rows=(ROW_SAME,))
    pick(rig, ROW_SAME)
    rig.ctl.on_player_error()
    rig.commands()
    rig.press("select")
    assert rig.commands() == [("play", MENU_ISO, 0, None, PHISH)] and rig.ctl.loading.band == PHISH


def test_r12_no_wifi_retries_keep_the_band():
    rig = fav_rig(rows=(ROW_SAME,))
    pick(rig, ROW_SAME)
    rig.ctl.on_no_wifi()
    rig.ctl.call_done("play")
    rig.commands()
    rig.after(11)
    assert rig.commands() == [("play", MENU_ISO, 0, None, PHISH)]


# The functions of states.py that set the Dial's date, and how often: a new call needs a rule about a show of a
# band that is not chosen, and a test below. `_dial_to_show` holds that rule for the calls that follow the loaded
# show; `_leave_cant_play` and `_play_favorite` for a load. The rest dial what the owner picked on the Dial's side.
SET_DATE_CALLS = {"on_loaded": 1, "_dial_to_show": 1, "_tour_next": 1, "_tapes_choose": 1, "_bandpick_choose": 1,
                  "_hold_play": 1, "_thisday_choose": 1, "_leave_cant_play": 1, "_dial_day": 1, "_dial_year": 1,
                  "_play_favorite": 1}


def test_r13_every_place_that_sets_the_dials_date_is_known():
    found = {}
    for node in ast.walk(ast.parse(inspect.getsource(ui_states))):
        if isinstance(node, ast.FunctionDef):
            calls = [n for n in ast.walk(node) if isinstance(n, ast.Attribute) and n.attr == "set_date"]
            if calls:
                found[node.name] = len(calls)
    assert found == SET_DATE_CALLS


def test_r13_the_landing_of_a_show_not_chosen_leaves_the_dial():
    assert dial_date(foreign_rig()) == OTHER_ISO


def test_r13_a_quiet_landing_leaves_the_dial():
    rig = fav_rig(rows=(ROW_SAME,))
    rig.go_to(OTHER_ISO)
    rig.press("month")
    rig.ctl.menus.origin = "paused"  # the Dial is not the screen under this menu
    rig.ctl.loading = ui_states.Loading(MENU_ISO, 0, rig.clock(), None, True, PHISH)
    rig.ctl.on_playing(a_tape(PHISH, foreign=True))
    assert rig.ctl.tape.foreign and dial_date(rig) == OTHER_ISO


@pytest.mark.parametrize("how", ["row", "idle"])
def test_r13_back_to_playing_leaves_the_dial(how):
    rig = foreign_rig(dial=MENU_ISO)
    to_the_dial(rig, OTHER_ISO)
    if how == "idle":
        rig.after(31)
    else:
        open_list(rig)
        to_show(rig, ROW_SAME)
        rig.press("select")
    assert rig.ctl.state == "playing" and dial_date(rig) == OTHER_ISO


@pytest.mark.parametrize("state", ["playing", "paused", "ambient"])
def test_r13_a_date_knob_opens_the_dial_where_it_was(state):
    rig = foreign_rig()
    if state == "paused":
        rig.press("play_pause")
    if state == "ambient":
        rig.run(50)
    assert rig.ctl.state == state
    rig.turn("day", -1)  # no day before it has a show: the date stays
    want = adapters.DateModel(fav_snapshot())
    want.set_date(datetime.date.fromisoformat(OTHER_ISO))
    want.turn("d", -1)
    assert rig.ctl.state == "dial" and dial_date(rig) == want.fmtdate() != MENU_ISO


def test_r13_leaving_couldnt_play_leaves_the_dial():
    for control in ("stop", "month"):
        rig = fav_rig(rows=(ROW_SAME,))
        rig.go_to(OTHER_ISO)
        pick(rig, ROW_SAME)
        rig.ctl.on_player_error()
        rig.press(control)
        assert dial_date(rig) == OTHER_ISO


def test_r13_the_footer_shows_the_show_that_plays():
    rig = foreign_rig()
    to_the_dial(rig, OTHER_ISO)
    assert rig.last.options["now_playing"].collection == PHISH


def test_r13_select_on_the_same_date_starts_the_chosen_bands_show():
    rig = foreign_rig(dial=MENU_ISO)
    to_the_dial(rig)
    rig.commands()
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.commands() == [("play", MENU_ISO, 0)]


def test_r13_the_band_pick_on_the_same_date_starts_the_chosen_bands_show():
    rig = foreign_rig(dial=MENU_ISO, snapshot=fav_snapshot())
    rig.ctl.on_snapshot(dataclasses.replace(fav_snapshot(), artists={MENU_ISO: (GD_BAND, "Third"), OTHER_ISO: (GD_BAND,)}))
    to_the_dial(rig)
    rig.press("select")
    assert rig.ctl.state == "bandpick"
    rig.commands()
    rig.press("select")
    assert rig.ctl.state == "travel" and rig.commands() == [("play", MENU_ISO, 0)]


@pytest.mark.parametrize("pause", [False, True])
def test_r14_tapes_is_not_offered_for_a_show_not_chosen(pause):
    rig = foreign_rig(dial=MENU_ISO)
    rig.ctl.tapes_of = lambda iso: ("a", "b")
    rig.press("play_pause")
    if not pause:
        rig.press("play_pause")
    assert rig.ctl.label_for("select") is None
    rig.hold("select")
    assert rig.ctl.state in ("playing", "paused")
    rig.press("month")
    row = next(r for r in rig.ctl._level_rows("menu") if r.text == "TAPES")
    assert (row.value, row.kind) == ("Not for this favorite", "muted")


def test_r14_the_dials_tapes_stay_when_the_menu_opens_from_the_dial():
    rig = foreign_rig(dial=MENU_ISO)
    rig.ctl.tapes_of = lambda iso: ("a", "b")
    rig.ctl.model.snap = dataclasses.replace(fav_snapshot(), tapes={MENU_ISO: 2, OTHER_ISO: 1})
    to_the_dial(rig)
    rig.press("month")
    row = next(r for r in rig.ctl._level_rows("menu") if r.text == "TAPES")
    assert row.kind == "item"


def test_r14_tour_mode_ends_a_show_not_chosen():
    rig = foreign_rig(tour=True)
    rig.ctl.on_ended()
    assert rig.ctl.state == "paused" and rig.ctl.play_state == "ended" and rig.commands() == []
    rig = fav_rig(rows=(ROW_SAME,), tour=True, snapshot=two_bands())
    pick(rig, ROW_SAME)
    land(rig, a_tape(PHISH, foreign=True))  # left the lists, though the Dial still knows the band
    rig.commands()
    rig.ctl.on_ended()
    assert rig.ctl.play_state == "ended" and rig.commands() == []


def test_r14_travel_shows_the_favorites_own_band_and_venue():
    rig = fav_rig(rows=(ROW_SAME,))
    pick(rig, ROW_SAME)
    show = rig.last.show
    assert (show.collection, show.venue, show.tapes) == (PHISH, "The Phish Hall", 1)


@pytest.mark.parametrize("control", ["ffwd", "rewind"])
def test_r14_seek_and_pause_work_on_a_show_not_chosen(control):
    rig = foreign_rig()
    rig.hold(control)
    rig.press("play_pause")
    assert [c[0] for c in rig.commands()] == ["seek", "pause"]


def test_r15_a_favorite_of_a_chosen_band_keeps_tapes_and_tour():
    rig = fav_rig(rows=(ROW_HERE,), tour=True)
    rig.ctl.tapes_of = lambda iso: ("a", "b")
    pick(rig, ROW_HERE)
    land(rig, a_tape())
    rig.commands()
    assert rig.ctl.label_for("select") == "HOLD: PICK A TAPE"
    rig.ctl.on_ended()
    assert rig.commands() == [("play", OTHER_ISO, 0)]


@pytest.mark.parametrize("stopped", [False, True])
@pytest.mark.parametrize("tape", ["gone from the lists", "another band"])
def test_r15_the_tape_list_has_no_playing_row_for_a_tape_that_is_not_in_it(tape, stopped):
    rig = screen_rig("playing")
    rig.ctl.tapes_of = lambda iso: ("a", "b")
    rig.ctl.tape = (a_tape(index=-1) if tape == "gone from the lists" else a_tape(PHISH, foreign=True, index=1))
    if stopped:
        rig.press("stop")
    if tape == "another band":  # its own screens offer no list: the Dial on that date does
        to_the_dial(rig)
    else:
        rig.ctl._enter(rig.ctl.state)
    rig.commands()
    rig.hold("select")
    assert rig.ctl.state == "tapes" and (rig.ctl._tapes.sel, rig.ctl._tapes.playing) == (0, None)
    rig.turn("month", 1)
    assert rig.ctl._tapes.sel == 1
    rig.turn("month", -1)
    rig.press("select")
    assert rig.ctl.state == "travel" and ("play", MENU_ISO, 0, 0) in rig.commands()


# --- the app's half: save, remove, boot and stop ---------------------------------------

SECOND_BAND = "BillyStrings"


class AppArchive:
    """What the app reads of the archive: the tapes of each date."""

    def __init__(self, *tapes):
        self.tape_dates = {}
        for tape in tapes:
            self.tape_dates.setdefault(tape.date, []).append(tape)
        self.dates = sorted(self.tape_dates)
        self.collection_list = list(dict.fromkeys(t.artist for t in tapes))

    def year_list(self):
        return sorted({int(d[:4]) for d in self.dates})


def fav_app(store_root, cache, fake, tapes=(), made=None, **over):
    """An App on fakes whose favorites copy from the fake archive only. `made` collects its copiers."""

    def copier(store, post):
        one = favorites.Copier(store, post, scheme="http", host="127.0.0.1", archive=fake.base, phish=fake.base,
                               free=lambda: RESERVE + 10 ** 9)
        if made is not None:
            made.append(one)
        return one

    archive = AppArchive(*tapes)
    over.setdefault("favorites", favorites.Favorites(str(store_root), str(cache), copier=copier))
    over.setdefault("load_archive", lambda progress: archive)
    over.setdefault("board", types.SimpleNamespace(setup_knobs=lambda bounds: None))
    over.setdefault("make_input", lambda *args: types.SimpleNamespace(events=queue.Queue(), close=lambda: None))
    app = make_app(RecordingRenderer(), time.monotonic, **over)
    app._archive = archive
    return app


@pytest.fixture
def box(store_root, cache, fake_archive):
    """`box(*tapes)` is a fav_app, its store read; the copiers never start. Stopped after the test."""
    apps = []

    def make(*tapes, **over):
        app = fav_app(store_root, cache, fake_archive, tapes, **over)
        app.favorites.start()
        apps.append(app)
        return app

    yield make
    for app in apps:
        app.stop(timeout=2.0)


def saves(app, *command):
    """Run one command as ui-player does; the messages it posted."""
    drain(app)
    app.execute(command)
    return drain(app)


def saved_entry(app, band=BAND, iso=ISO):
    return app.favorites.store.find(band, iso)


def loaded_show(app, tape, venue="Loaded Hall"):
    app._tape, app._playing = tape, (tape.identifier, venue, tape.date)


def two_tapes(cache):
    return cached_tape(cache, "gd.one"), cached_tape(cache, "gd.two")


def test_r1__the_loaded_tape_is_saved_not_the_one_the_date_starts(box, cache):
    first, second = two_tapes(cache)
    app = box(first, second)
    loaded_show(app, second)
    posted = saves(app, "fav_save", BAND, ISO, 0, True)
    entry = saved_entry(app)
    assert (entry.identifier, entry.venue) == ("gd.two", "Loaded Hall")
    assert [m[0] for m in posted] == ["favorites", "fav_saved"]  # the heart is right before the notice
    assert posted[0][1] == app.favorites.rows() and posted[1] == ("fav_saved", BAND, ISO, "copy")


def test_r1__a_show_that_is_not_marked_loaded_saves_what_select_starts(box, cache):
    first, second = two_tapes(cache)
    app = box(first, second)
    loaded_show(app, second)  # stopped or ended: the Dial says it is not the loaded one
    saves(app, "fav_save", BAND, ISO, 0, False)
    assert saved_entry(app).identifier == "gd.one"


def test_r1__the_second_band_of_a_date_is_saved_from_the_dial(box, cache):
    other = cached_tape(cache, "billy.one", band=SECOND_BAND)
    app = box(cached_tape(cache), other)
    saves(app, "fav_save", SECOND_BAND, ISO, 1, False)
    assert [r.band for r in app.favorites.rows()] == [SECOND_BAND]


@pytest.mark.parametrize("now_loaded", ["another date", "the other band", "nothing"])
def test_r1__a_show_loaded_by_then_leaves_the_band_the_screen_showed(box, cache, now_loaded):
    mine = cached_tape(cache, "gd.one")
    other = cached_tape(cache, "billy.one", band=SECOND_BAND)
    later = cached_tape(cache, "gd.later", "2001-02-04")
    app = box(other, mine, later)  # the date's first band is not the one asked for
    if now_loaded != "nothing":
        loaded_show(app, later if now_loaded == "another date" else other)
    posted = saves(app, "fav_save", BAND, ISO, 0, True)
    assert saved_entry(app).identifier == "gd.one" and posted[-1] == ("fav_saved", BAND, ISO, "copy")
    assert len(app.favorites.rows()) == 1


def test_r1__two_quick_saves_give_one_entry_and_a_remove_after_a_save_wins(box, cache, store_root):
    app = box(cached_tape(cache))
    for _ in range(2):
        assert saves(app, "fav_save", BAND, ISO, 0, False)[-1] == ("fav_saved", BAND, ISO, "copy")
    assert len(index_of(store_root)["entries"]) == 1
    app.execute(("fav_save", BAND, ISO, 0, False))
    posted = saves(app, "fav_remove", BAND, ISO)
    assert posted == [("favorites", ())] and saved_entry(app) is None
    assert index_of(store_root)["entries"] == [] and not folder_of(store_root).exists()


def test_r1__removing_the_loaded_show_keeps_its_folder(box, cache, store_root):
    tape = cached_tape(cache)
    app = box(tape)
    loaded_show(app, tape)
    app.execute(("fav_save", BAND, ISO, 0, True))
    assert saves(app, "fav_remove", BAND, ISO) == [("favorites", ())]
    assert folder_of(store_root).is_dir() and [e["removed"] for e in index_of(store_root)["entries"]] == [True]


def stream_case(cache, *candidates):
    """A stream-only tape first on its date, then tapes by these identifiers."""
    stream = cached_tape(cache, "gd.sbd.stream", stream_only=True)
    return [stream] + [cached_tape(cache, name) for name in candidates]


@pytest.mark.parametrize("candidates,hint", [
    ((), "streams"),
    (("gd77.aud.miller", "gd77.sbd.miller"), "audience"),
    (("gd77.mtx.miller", "gd77.aud.miller"), "another"),
], ids=["no-copy-at-all", "audience-first", "matrix-first"])
def test_r4__the_hint_of_a_stream_only_show(box, cache, candidates, hint):
    app = box(*stream_case(cache, *candidates))
    assert saves(app, "fav_save", BAND, ISO, 0, False)[-1] == ("fav_saved", BAND, ISO, hint)
    entry = saved_entry(app)
    assert entry.identifier == "gd.sbd.stream" and len(entry.candidates) == len(candidates)


@pytest.mark.parametrize("why", ["no tape on the date", "the card cannot be written", "the band is gone"])
def test_r4__a_save_that_cannot_be_made_still_answers(box, cache, monkeypatch, why, caplog):
    app = box(cached_tape(cache))
    band, iso, loaded = BAND, ISO, False
    if why == "no tape on the date":
        iso = "1999-09-09"
    elif why == "the band is gone":
        band, loaded = SECOND_BAND, True
    else:
        def full(*args):
            raise OSError(errno.ENOSPC, "no room")

        monkeypatch.setattr(favorites.os, "replace", full)
    posted = saves(app, "fav_save", band, iso, 0, loaded)
    assert posted[-1] == ("fav_saved", band, iso, "failed") and app.favorites.rows() == ()


@pytest.mark.parametrize("card", ["empty", "one saved"])
def test_r41__the_rows_are_posted_before_loaded(store_root, cache, fake_archive, card):
    tape = cached_tape(cache)
    if card == "one saved":
        before = favorites.Store(str(store_root), str(cache))
        before.start()
        assert before.save(tape, "Test Hall")
    order, made = [], []
    app = fav_app(store_root, cache, fake_archive, [tape], made=made)
    post = app._post
    app._post = lambda message: (order.append((message[0], made[0]._thread is not None)), post(message))
    try:
        app._load()
        posted = drain(app)
        kinds = [m[0] for m in posted]
        assert kinds.index("favorites") < kinds.index("loaded")
        assert len(posted[kinds.index("favorites")][1]) == (card == "one saved")
        assert ("loaded", False) in order  # the copier starts only after the Dial has what it needs
        assert made[0]._thread.name == "fav-copier"
    finally:
        app.stop(timeout=2.0)


@pytest.mark.parametrize("broken", ["the folder is inside a file", "the index is a folder"])
def test_r41__a_store_that_cannot_be_read_leaves_the_box_working(store_root, cache, fake_archive, broken, caplog):
    if broken == "the folder is inside a file":
        write_page(store_root.parent / "plain", "x")
        store_root = store_root.parent / "plain" / "favorites"
    else:
        (store_root / "index.json").mkdir(parents=True)
    app = fav_app(store_root, cache, fake_archive, [cached_tape(cache)])
    try:
        with caplog.at_level(logging.INFO, logger=favorites.logger.name):
            app._load()
        posted = drain(app)
        assert [m for m in posted if m[0] == "favorites"] == [("favorites", ())]
        assert "loaded" in [m[0] for m in posted]
        lines = [r.getMessage() for r in caplog.records if r.name == favorites.logger.name]
        assert len(lines) == 1 and str(store_root) not in lines[0] and "http" not in lines[0]
        assert saves(app, "fav_save", BAND, ISO, 0, False)[-1] == ("fav_saved", BAND, ISO, "failed")
    finally:
        app.stop(timeout=2.0)


def until(check, seconds=5.0):
    """True once `check()` is; for what another thread does."""
    end = time.monotonic() + seconds
    pause = threading.Event()
    while not check():
        if time.monotonic() > end:
            return False
        pause.wait(0.005)
    return True


def box_threads():
    return sorted(t.name for t in threading.enumerate() if t.name.startswith(("ui-", "fav-copier", "fav-server")))


def test_r41__a_started_app_saves_copies_and_removes(store_root, cache, fake_archive):
    fake_archive.serve_item("gd.one", page_of("flac"))
    app = fav_app(store_root, cache, fake_archive, [cached_tape(cache)],
                  make_player=lambda post: (types.SimpleNamespace(), ""))
    try:
        app.start()
        assert app.ready.wait(10) and until(lambda: app.controller.favorites == ())
        app.work.put(("fav_save", BAND, ISO, 0, False))
        assert until(lambda: [r.state for r in app.controller.favorites] == ["saved"])
        app.work.put(("fav_remove", BAND, ISO))
        assert until(lambda: app.controller.favorites == ())
        assert until(lambda: not folder_of(store_root).exists())
    finally:
        app.stop(timeout=2.0)


def test_r21__no_copier_server_or_ui_thread_is_left_after_stop(store_root, cache, fake_archive):
    for name in mp3s():
        fake_archive.file(*name.split("/", 1), b"x" * SIZE)
    hold = threading.Event()
    fake_archive.file("gd.one", "flac-t02.mp3", b"x" * SIZE, hold=hold)  # the copy is waiting on the network
    app = fav_app(store_root, cache, fake_archive, [cached_tape(cache)],
                  make_player=lambda post: (types.SimpleNamespace(), ""))
    try:
        app.start()
        assert app.ready.wait(10)
        app.work.put(("fav_save", BAND, ISO, 0, False))
        second = "/download/gd.one/flac-t02.mp3"
        assert until(lambda: second in [path for _, path, _ in fake_archive.requests])
        assert app.favorites.server.box_files(saved_entry(app), "127.0.0.1")
        assert {"fav-copier", "fav-server"} <= set(box_threads())
        app.stop(timeout=2.0)
        assert until(lambda: box_threads() == [], 2.0), box_threads()
    finally:
        hold.set()
        app.stop(timeout=2.0)


def test_r42__without_favorites_the_boot_adds_no_message_and_no_thread(store_root, cache, fake_archive):
    app = fav_app(store_root, cache, fake_archive, [cached_tape(cache)], favorites=None)
    before = box_threads()
    app._load()
    assert "favorites" not in [m[0] for m in drain(app)] and box_threads() == before
    app.stop(timeout=2.0)
    assert app.controller.favorites is None and not store_root.exists()


def test_r42__main_gives_the_app_the_favorites_of_this_box(monkeypatch, store_root):
    seen = {}

    class Made(Exception):
        pass

    def build(*args, **kwargs):
        seen.update(kwargs)
        raise Made

    class Handle:
        def __init__(self, *args, **kwargs):
            self.rotation = 90

    board = type("Controls", (), {"Time_Machine_Board": lambda **kw: None})
    monkeypatch.setitem(sys.modules, "timemachine.controls", board)
    monkeypatch.setattr(timemachine, "controls", board, raising=False)
    monkeypatch.setattr("timemachine.ui.display.Display", Handle)
    monkeypatch.setattr("timemachine.ui.render.Renderer", Handle)
    monkeypatch.setitem(config.optd, "COLLECTIONS", ["GratefulDead"])
    monkeypatch.setattr(config, "UPDATE_COLLECTIONS", False, raising=False)
    monkeypatch.setattr(app_mod.ui_settings, "apply", lambda settings: None)
    monkeypatch.setattr(app_mod.ui_settings, "load", lambda known: app_mod.ui_settings.Settings())
    monkeypatch.setattr(app_mod.theme, "set_listed", lambda listed: None)
    monkeypatch.setattr(app_mod, "Builder", lambda rotation: Handle())
    monkeypatch.setattr(app_mod, "App", build)
    with pytest.raises(Made):
        app_mod.main(types.SimpleNamespace())
    real = seen["favorites"]
    assert isinstance(real, favorites.Favorites)
    assert (real.store.root, real.store.dbpath) == (str(store_root), config.DB_PATH) and not store_root.exists()


# --- the app's half: which tape plays, where its files come from, what is held ------------

ROOM_NAME = "Kitchen"
SAVED_HALL = "Fav Hall"


class Probe:
    """Stands in for `favorites.answers`: `up` is what archive.org says, `calls` what it was asked."""

    def __init__(self, lock):
        self.up, self.calls, self.lock = True, [], lock

    def __call__(self, url):
        self.lock.note("probe")
        self.calls.append(url)
        return self.up


class LockSpy:
    """An `archive_lock` that says which network steps were taken while it was held."""

    def __init__(self):
        self.held, self.seen = False, []

    def __enter__(self):
        self.held = True

    def __exit__(self, *exc):
        self.held = False

    def note(self, step):
        self.seen.append((step, self.held))


class Jack:
    """The jack's player: it loads what GDPlayer would, and keeps the addresses."""

    def __init__(self):
        self.tape, self.playlist, self.loads = None, [], 0
        self.props = {"pause": True, "playlist-pos": 0, "volume": 50, "audio-device": "alsa"}
        self.during_load = None  # called in the middle of a load

    def insert_tape(self, tape):
        self.tape, self.loads = tape, self.loads + 1
        self.playlist = [{"filename": call[1]} for call in jack_loads(tape)]
        if self.during_load is not None:
            self.during_load()

    @property
    def urls(self):
        return [item["filename"] for item in self.playlist]

    def get_prop(self, name):
        return self.props[name]

    def _set_property(self, name, value):
        self.props[name] = value

    def seek_to(self, track, pos):
        self.props["playlist-pos"] = track

    def play(self, wait=True):
        self.props["pause"] = False

    def pause(self):
        self.props["pause"] = True

    def stop(self):
        self.props["pause"] = True


class Listening:
    """An app with real favorites, on the jack, that can be moved to a room and back."""

    def __init__(self, app, lock):
        self.app, self.lock, self.store = app, lock, app.favorites.store
        self.jack, self.worlds, self.refuses = Jack(), [], False
        app.archive_lock = lock
        app._jack, app._adapter = self.jack, adapters.PlayerAdapter(self.jack)
        app._rooms = {ROOM_NAME: ROOM_NAME}
        app._make_room = self.make_room
        app._save_speaker = lambda target: None

    def make_room(self, name):
        world = World(None)
        world.speaker.ip_address = ROOM
        if self.refuses:
            world.speaker.fail["add_to_queue"] = requests.ReadTimeout("refused")
        address = world.player.coordinator_address

        def asked():
            self.lock.note("room")
            return address()

        world.player.coordinator_address = asked
        self.worlds.append(world)
        return world.player

    def play(self, shownum=0, row=None, band="", iso=ISO):
        """What a `play` command does on ui-player; the report of it, or None when it failed."""
        drain(self.app)
        self.app.execute(("play", iso, shownum, self.app._cancelled, row, band))
        return next((m[1] for m in drain(self.app) if m[0] == "playing"), None)

    def switch(self, target):
        """True when the switch to `target` went through."""
        drain(self.app)
        self.app.execute(("switch", target, 0, 0.0, "play"))
        return next(m[1] for m in drain(self.app) if m[0] == "switched")

    def room(self):
        """The addresses in the room's queue."""
        return [uri for uri, _, _ in queued(self.worlds[-1])]

    def urls(self):
        return self.room() if self.app._adapter.is_sonos else self.jack.urls

    def source(self):
        """"card" when every address is the card's or the box's, "archive" when every one is archive.org's."""
        urls = self.urls()
        if all(u.startswith("https://archive.org/") for u in urls):
            return "archive"
        local = f"http://{LOCALHOST}:" if self.app._adapter.is_sonos else os.sep
        assert urls and all(u.startswith(local) for u in urls), urls
        return "card"


@pytest.fixture
def lock():
    return LockSpy()


@pytest.fixture
def probe(monkeypatch, lock):
    fake = Probe(lock)
    monkeypatch.setattr(favorites, "answers", fake)
    return fake


@pytest.fixture
def listening(box, store_root, cache, probe, lock):
    """`listening(*tapes)`: a Listening on an archive of these tapes, best first."""

    def make(*tapes, **over):
        fav = favorites.Favorites(str(store_root), str(cache), server=lambda store: favorites.FileServer(
            store, route=lambda room: LOCALHOST))
        return Listening(box(*tapes, favorites=fav, **over), lock)

    return make


def keep(store, tape, files=4):
    """`tape` as a favorite with `files` of its files on the card."""
    entry = plan_of(store, store.save(tape, SAVED_HALL))
    for f in entry.files[:files]:
        assert copy_file(store, entry, f.card)
    return store.find(tape.artist, tape.date)


def short_page():
    """A page with one track fewer than the others."""
    page = page_of("flac")
    page["files"] = [f for f in page["files"] if not f["name"].startswith("flac-t04")]
    return page


def stream_tapes(cache):
    """A stream-only tape first on its date, then the audience tape that can be copied, with three tracks."""
    stream = cached_tape(cache, "gd.sbd", stream_only=True)
    other = cached_tape(cache, "gd.aud")
    write_page(other.meta_path, short_page())
    return stream, other


def keep_stream(store, stream, other, files=3):
    entry = store.set_offline(store.save(stream, SAVED_HALL, [other]), 0)
    assert store.put_page(entry, short_page(), offline=True)
    entry = plan_of(store, entry)
    for f in entry.files[:files]:
        assert copy_file(store, entry, f.card)
    return store.find(stream.artist, stream.date)


def identifier(on):
    return on.app._tape.identifier


@pytest.mark.parametrize("shownum", [0, 3])
def test_r16_a_favorite_plays_the_saved_tape_and_not_the_best_one(listening, cache, shownum):
    best, saved = two_tapes(cache)
    on = listening(best, saved)
    keep(on.store, saved)
    report = on.play(shownum)
    assert identifier(on) == "gd.two" and on.source() == "card"
    assert (report.index, report.tapes, report.venue, report.foreign) == (1, 2, SAVED_HALL, False)


def test_r16_another_row_of_the_tape_list_plays_that_tape_with_no_card_file_and_no_check(listening, cache, probe):
    best, saved = two_tapes(cache)
    on = listening(best, saved)
    keep(on.store, saved)
    probe.up = False
    assert on.switch(ROOM_NAME)
    for _ in range(2):  # Retry is the same command again
        report = on.play(row=0)
        assert identifier(on) == "gd.one" and on.source() == "archive" and report.index == 0
    assert probe.calls == [] and on.app._tape is best


def test_r16_the_row_of_the_copied_tape_plays_from_the_card_and_is_checked(listening, cache, probe):
    stream, other = stream_tapes(cache)
    on = listening(stream, other)
    keep_stream(on.store, stream, other)
    assert on.play(row=1).index == 1 and on.source() == "card" and probe.calls == []
    assert on.switch(ROOM_NAME)
    probe.calls.clear()
    probe.up = False
    on.play(row=1)
    assert identifier(on) == "gd.aud" and on.source() == "card" and len(probe.calls) == 1


def test_r16_the_saved_stream_only_tape_picked_from_the_tape_list_is_never_swapped(listening, cache, probe):
    stream, other = stream_tapes(cache)
    on = listening(stream, other)
    keep_stream(on.store, stream, other)
    probe.up = False
    report = on.play(row=0)
    assert identifier(on) == "gd.sbd" and len(report.titles) == 4 and on.source() == "archive" and probe.calls == []


class Calls:
    """Records, in order, the methods a load takes from a tape."""

    def __init__(self, tape, log):
        object.__setattr__(self, "_seen", (tape, log))

    def __getattr__(self, name):
        tape, log = self._seen
        value = getattr(tape, name)
        if callable(value):
            log.append(name)
        return value

    def __setattr__(self, name, value):
        setattr(self._seen[0], name, value)


@pytest.mark.parametrize("output", ["", ROOM_NAME])
def test_r16_a_show_that_is_no_favorite_loads_with_the_calls_it_had_without_favorites(listening, cache, probe, output):
    logs = []
    for favorites_on in (True, False):
        log = []
        on = listening(Calls(cached_tape(cache), log))
        if output:
            assert on.switch(output)
        if not favorites_on:
            on.app.favorites = None
        assert on.play() is not None
        logs.append(log)
        assert on.source() == "archive"
    assert logs[0] == logs[1] and probe.calls == []


@pytest.mark.parametrize("lost", [False, True], ids=["cached", "nothing-cached"])
def test_r28_a_favorite_of_a_band_that_is_not_chosen_loads_from_the_card(listening, cache, probe, lost):
    theirs = cached_tape(cache, "billy.one", band=SECOND_BAND)
    on = listening(cached_tape(cache))  # the date's only chosen band is another
    keep(on.store, theirs)
    if lost:
        os.remove(theirs.meta_path)  # inside tmp_path
    report = on.play(band=SECOND_BAND)
    assert (report.collection, report.venue, report.index, report.tapes, report.foreign) == (
        SECOND_BAND, SAVED_HALL, -1, 1, True)
    assert report.titles == tuple(TITLES) and on.source() == "card" and on.app._playing[2] == ISO


def test_r14_the_warm_up_takes_the_favorites_own_band():
    app = make_app(RecordingRenderer(), time.monotonic)
    asked, queued_art = [], []
    app.lookup = lambda iso, shownum: asked.append(iso) or ("GratefulDead", "")
    app.builder = types.SimpleNamespace(rotation=90, queue=lambda *args: queued_art.append(args[0]))
    app._warm(ISO, 0, None, SECOND_BAND)
    assert asked == [] and [key[1] for key in app._holders] == [SECOND_BAND]


def test_r28_archive_lock_is_never_held_over_the_network(listening, cache, probe, lock, monkeypatch):
    stream, other = stream_tapes(cache)
    on = listening(stream, other)
    keep_stream(on.store, stream, other)
    read = Archivary.GDTape.get_metadata

    def noted(tape, *args, **kwargs):
        lock.note("page")
        return read(tape, *args, **kwargs)

    monkeypatch.setattr(Archivary.GDTape, "get_metadata", noted)
    probe.up = False
    assert on.switch(ROOM_NAME) and on.play() is not None and on.switch("") and on.switch(ROOM_NAME)
    assert {step for step, _ in lock.seen} == {"probe", "page", "room"}
    assert [step for step, held in lock.seen if held] == []


@pytest.mark.parametrize("files,asked", [(4, 1), (2, 0), (0, 0)], ids=["whole", "partly", "none"])
def test_r30_the_check_is_made_only_for_a_whole_copy_in_a_room(listening, cache, probe, files, asked):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape, files)
    on.play()
    assert probe.calls == []  # the jack reads the card whatever archive.org says
    assert on.switch(ROOM_NAME) and len(probe.calls) == asked
    probe.calls.clear()
    on.play()
    assert len(probe.calls) == asked
    probe.calls.clear()
    assert on.switch("") and probe.calls == []


@pytest.mark.parametrize("answered,source", [(True, "archive"), (False, "card")])
def test_r31_the_room_gets_the_boxs_addresses_only_when_archive_org_does_not_answer(listening, cache, probe,
                                                                                    answered, source):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    probe.up = answered
    assert on.switch(ROOM_NAME)
    report = on.play()
    assert on.source() == source and len(on.room()) == 4 and report.flac is answered
    assert probe.calls == ["https://archive.org/download/gd.one/flac-t01.mp3"]


@pytest.mark.parametrize("output", ["", ROOM_NAME])
def test_r33_a_stream_only_favorite_plays_its_offline_tape_while_archive_org_is_down(listening, cache, probe, output):
    stream, other = stream_tapes(cache)
    on = listening(stream, other)
    keep_stream(on.store, stream, other)
    if output:
        assert on.switch(output)
    probe.up = False
    report = on.play()
    assert identifier(on) == "gd.aud" and on.source() == "card"
    assert probe.calls == ["https://archive.org/download/gd.aud/flac-t01.mp3"]
    assert report.titles == tuple(TITLES[:3]) and (report.sbd, report.index) == (False, 1)
    assert on.app.favorites.rows()[0].band == report.collection  # still the favorite
    probe.up = True
    report = on.play()
    assert identifier(on) == "gd.sbd" and on.source() == "archive" and len(report.titles) == 4


def test_r33_with_the_offline_tape_not_whole_the_saved_one_plays_unchecked(listening, cache, probe):
    stream, other = stream_tapes(cache)
    on = listening(stream, other)
    keep_stream(on.store, stream, other, files=1)
    probe.up = False
    on.play()
    assert identifier(on) == "gd.sbd" and probe.calls == []


@pytest.mark.parametrize("saved_up,then_up", [(True, False), (False, True), (False, False), (True, True)])
def test_r34_a_switch_keeps_the_tape_and_decides_only_where_its_files_come_from(listening, cache, probe, saved_up,
                                                                                then_up):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    probe.up = saved_up
    assert on.switch(ROOM_NAME)
    first = on.play()
    loaded = on.app._tape
    assert on.switch("") and on.source() == "card" and len(on.urls()) == 4
    probe.up = then_up
    assert on.switch(ROOM_NAME)
    assert on.app._tape is loaded and on.source() == ("archive" if then_up else "card")
    assert len(on.urls()) == len(first.titles) == 4


@pytest.mark.parametrize("refuses", [False, True], ids=["room-takes-it", "room-refuses"])
def test_r34_a_stream_only_tape_stays_through_a_switch_and_the_offline_one_comes_after(listening, cache, probe,
                                                                                       refuses):
    stream, other = stream_tapes(cache)
    on = listening(stream, other)
    keep_stream(on.store, stream, other)
    on.play()
    probe.up, on.refuses = False, refuses
    probe.calls.clear()
    assert on.switch(ROOM_NAME) is not refuses
    assert identifier(on) == "gd.sbd" and probe.calls == [] and on.source() == "archive"
    if not refuses:
        assert on.switch("")
    assert identifier(on) == "gd.sbd" and on.source() == "archive" and len(on.urls()) == 4
    on.app.execute(("stop",))
    on.play()
    assert identifier(on) == "gd.aud" and on.source() == "card"


def test_r34_a_refused_switch_leaves_the_room_as_the_old_output(listening, cache, probe):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    probe.up = False
    assert on.switch(ROOM_NAME) and on.play() is not None
    on.app._rooms["Den"] = "Den"
    room, sent = on.worlds[-1], on.room()
    on.refuses = True
    assert not on.switch("Den")
    assert on.app._adapter.player is room.player and [u for u, _, _ in queued(room)] == sent
    assert on.app._held_shows() == ((BAND, ISO),)


@pytest.mark.parametrize("saved,up,first,then", [
    (True, True, "the card", "archive.org"), (True, False, "the card", "the card"),
    (False, True, "archive.org", "archive.org")], ids=["online", "offline", "no-favorite"])
def test_r34_each_load_and_switch_says_once_where_the_show_plays_from(listening, cache, probe, caplog, saved, up,
                                                                      first, then):
    tape = cached_tape(cache)
    on = listening(tape)
    if saved:
        keep(on.store, tape)
    probe.up = up
    for step, said in ((on.play, first), (lambda: on.switch(ROOM_NAME), then), (on.play, then),
                       (lambda: on.switch(""), first)):
        caplog.clear()
        with caplog.at_level(logging.INFO, logger=app_mod.__name__):
            step()
        assert [r.getMessage() for r in caplog.records if r.getMessage().startswith("favorites: playing")] == [
            f"favorites: playing gd.one from {said}"]


def test_r34_a_refused_switch_says_what_the_old_output_still_plays_from(listening, cache, probe, caplog):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    on.play()
    probe.up, on.refuses = False, True
    with caplog.at_level(logging.INFO, logger=app_mod.__name__):
        assert not on.switch(ROOM_NAME)
    assert [r.getMessage() for r in caplog.records if r.getMessage().startswith("favorites: playing")] == [
        "favorites: playing gd.one from the card"]


def test_r34_a_saved_file_that_has_gone_is_not_counted_as_the_card(listening, cache, caplog):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape, files=2)
    with caplog.at_level(logging.INFO, logger=app_mod.__name__):
        on.play()
    assert "from archive.org" in caplog.text and "from the card" not in caplog.text


def kept_folder(store_root, tape):
    return folder_of(store_root, tape.identifier, tape.date)


def test_r19_both_shows_are_held_while_a_load_runs_and_after_it_fails(listening, cache, store_root):
    old = cached_tape(cache)
    new = cached_tape(cache, "gd.new", date=OTHER)
    on = listening(old, new)
    keep(on.store, old)
    keep(on.store, new)
    on.play()
    held = []
    on.jack.during_load = lambda: held.append(set(on.app._held_shows()))
    on.play(iso=OTHER)
    assert held == [{(BAND, ISO), (BAND, OTHER)}] and on.app._held_shows() == ((BAND, OTHER),)

    def fail():
        raise RuntimeError("no sound")

    on.jack.during_load = fail
    assert on.play() is None
    assert set(on.app._held_shows()) == {(BAND, ISO), (BAND, OTHER)}
    for iso in (ISO, OTHER):
        on.app.execute(("fav_remove", BAND, iso))
    assert kept_folder(store_root, old).is_dir() and kept_folder(store_root, new).is_dir()
    on.jack.during_load = None
    assert on.play(iso=OTHER) is not None
    assert not kept_folder(store_root, old).exists() and kept_folder(store_root, new).is_dir()


@pytest.mark.parametrize("output", ["", ROOM_NAME])
def test_r19_a_removed_show_goes_at_the_next_load(listening, cache, store_root, probe, output):
    old = cached_tape(cache)
    new = cached_tape(cache, "gd.new", date=OTHER)
    on = listening(old, new)
    keep(on.store, old)
    probe.up = False
    if output:
        assert on.switch(output)
    on.play()
    address = on.urls()[0]
    on.app.execute(("fav_remove", BAND, ISO))
    on.app.execute(("stop",))
    assert kept_folder(store_root, old).is_dir() and os.path.exists(kept_folder(store_root, old) / "001.mp3")
    if output:
        assert ask(address)[0] == 200
    on.play(iso=OTHER)
    assert not kept_folder(store_root, old).exists()
    if output:
        assert ask(address)[0] == 404


def test_r19_a_switch_of_a_removed_show_still_reads_its_files(listening, cache, store_root, probe):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    probe.up = False
    on.play()
    on.app.execute(("fav_remove", BAND, ISO))
    for target in (ROOM_NAME, "", ROOM_NAME):
        assert on.switch(target) and on.source() == "card" and kept_folder(store_root, tape).is_dir()


def test_r19_a_show_removed_and_loaded_again_streams(listening, cache, probe):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    probe.up = False
    assert on.switch(ROOM_NAME) and on.play() is not None and on.source() == "card"
    on.app.execute(("fav_remove", BAND, ISO))
    on.play()
    assert on.source() == "archive" and on.switch("") and on.source() == "archive"


def test_r2_a_loaded_tape_with_no_record_cannot_be_saved(listening, cache):
    tape = cached_tape(cache)
    on = listening(tape)
    assert on.play().savable
    tape.raw = None
    assert not on.play().savable


# --- the docs ------------------------------------------------------------------------------

REPO = Path(__file__).resolve().parents[1]


def doc_section(name, heading):
    """The text under the `## <heading>` of a doc, up to the next heading of that level."""
    text = (REPO / name).read_text(encoding="utf-8")
    assert f"\n## {heading}\n" in text, f"{name} has no {heading} section"
    return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0]


def shell_line(section, needle):
    lines = [line for block in section.split("```sh\n")[1:] for line in block.split("```", 1)[0].splitlines()]
    found = [line for line in lines if needle in line]
    assert len(found) == 1, (needle, found)
    return found[0]


def test_r40_ui_doc_says_how_to_save_list_remove_and_clear():
    text = doc_section("docs/UI.md", "Favorites")
    for needle in ("HOLD: SAVE SHOW", "HOLD: REMOVE SHOW", "FAVORITES", "~/.gizzstream/favorites/", "2 GB",
                   "Streams only", "Plex", "sudo systemctl stop timemachine.service"):
        assert needle in text, needle
    assert shell_line(text, "rm -r ~/.gizzstream") == "rm -r ~/.gizzstream/favorites"
    whole = (REPO / "docs/UI.md").read_text(encoding="utf-8")
    assert "Year and Month holds do nothing" not in whole


def test_r40_the_documented_listing_names_only_the_copies_the_list_does_not(open_store, cache, store_root, home):
    store = open_store()
    keep(store, cached_tape(cache))
    listed = [p.name for p in (store_root / "shows").iterdir()]
    unlisted = store_root / "shows" / "1999-01-01-0badcafe"
    unlisted.mkdir()
    (unlisted / "001.mp3").write_bytes(b"x" * 5000)
    text = doc_section("docs/UI.md", "Favorites")
    listing, deleting = shell_line(text, "du -sh"), shell_line(text, 'rm -r "$d"')
    assert deleting == listing.replace("du -sh", "rm -r")  # what is listed is what is deleted
    env = {"HOME": str(home), "PATH": os.environ["PATH"]}
    done = subprocess.run(["bash", "-c", listing], env=env, capture_output=True, text=True, timeout=30)
    assert done.stdout.split()[1:] == ["shows/1999-01-01-0badcafe"], done.stderr
    assert listed and not any(name in done.stdout for name in listed)
    (store_root / "index.json").unlink()  # with no list, every copy would look unlisted
    done = subprocess.run(["bash", "-c", listing], env=env, capture_output=True, text=True, timeout=30)
    assert done.stdout == ""


def test_r40_the_other_docs_name_the_module_the_threads_and_the_closed_finding():
    def read(name):
        return (REPO / name).read_text(encoding="utf-8")

    arch = read("docs/ARCHITECTURE.md")
    for needle in ("favorites.py", "`fav-copier`", "`fav-probe`", "`fav-server`", "~/.gizzstream/favorites/"):
        assert needle in arch, needle
    assert "tape list opens the main menu" not in arch  # Month closes the tape list
    for needle in ("`favorites.py`", "`test_favorites.py`"):
        assert needle in read("docs/CODEMAP.md"), needle
    assert "and favourites" not in read("docs/CONTEXT.md") and "Favorites" in read("docs/CONTEXT.md")
    log = read("agents/IMPLEMENTATION.md").split("## Change log", 1)[1]
    entry = next(e for e in log.split("\n### ")[1:] if e.split("\n", 1)[0].endswith(" favorites"))
    for needle in ("finding 43", "artists-fixes", "GZ-D-045", "GZ-D-046", "D-647", "D-651"):
        assert needle in entry, needle


@pytest.mark.parametrize("kind", ["gd", "phish", "stream-only"])
def test_r21__a_save_with_a_corrupt_cached_page_never_asks_the_network(box, cache, store_root, kind):
    """The home fixture fails the test on any look-up or connection, even one the save swallows."""
    if kind == "phish":
        tapes = [Archivary.PhishinTape(str(cache), dict(PHISH_RECORD), None)]
        band, iso, hint = "Phish", "1997-11-22", "copy"
    else:
        tapes = [cached_tape(cache, "gd.one", stream_only=kind == "stream-only")]
        if kind == "stream-only":
            tapes.append(cached_tape(cache, "gd77.aud.miller"))
        band, iso, hint = BAND, ISO, "audience" if kind == "stream-only" else "copy"
        # no set data and no venue line: the tape's own venue() would read the page
        assert tapes[0].set_data.n_sets == 0 and not tapes[0].place
    for tape in tapes:
        write_page(tape.meta_path, '{"files": [')
    app = box(*tapes)
    assert saves(app, "fav_save", band, iso, 0, False)[-1] == ("fav_saved", band, iso, hint)
    assert saved_entry(app, band, iso).identifier == tapes[0].identifier
    assert not list(store_root.glob("shows/*/page.json"))  # left to the copier


# --- the joins: the controller's commands, the app's workers and the players' reports -----

TODAY = datetime.date(2026, 2, 3)  # the month and day of ISO, for THIS DAY
BEFORE = "2001-02-02"


class Driven:
    """An app moved by buttons and knobs as ui-app moves it; `settle` stands in for its workers. It serves as the
    `rig` of the menu helpers above."""

    def __init__(self, app):
        self.app, self.ctl = app, app.controller
        self.clock = AppClock(time.monotonic())
        app.clock = self.ctl.clock = self.clock
        self.ctl.today = lambda: TODAY
        app._snap = adapters.Snapshot.of(app._archive)
        self.ctl.on_ip("10.0.0.2")
        self.ctl.on_loaded(adapters.DateModel(app._snap))
        app._post(("favorites", app.favorites.rows()))
        self.settle()

    def settle(self):
        """Runs what is queued and hands the reports to the controller, until both are quiet."""
        for _ in range(20):
            self.app.tick()
            queues = (self.app.work, self.app.menu_work)
            if self.app.inbox.empty() and all(q.empty() for q in queues):
                return
            for q in queues:
                while not q.empty():
                    self.app.execute(q.get_nowait())
        raise AssertionError("the app never went quiet")

    def queued(self, name):
        return [c for c in self.app.work.queue if c[0] == name]

    def _input(self, kind, control, **kw):
        self.app.handle(InputEvent(kind, control, self.clock(), self.ctl.screen, **kw))

    def press(self, control):
        self._input("press", control)

    def turn(self, control, direction=1, steps=1):
        self._input("turn", control, direction=direction, steps=steps)

    def hold(self, control):
        self._input("hold", control, label="HOLD")

    def after(self, seconds):
        self.clock.advance(seconds)
        self.settle()

    @property
    def last(self):
        return self.app.renderer.requests()[-1]

    def dial(self, iso=ISO):
        """Select on the date `iso`, and the show it starts."""
        self.ctl.model.set_date(datetime.date.fromisoformat(iso))
        self.press("select")
        self.settle()
        assert self.ctl.state == "playing"

    def menu(self, row):
        self.press("month")
        to_row(self, "menu", row)
        self.press("select")

    def report(self, track):
        """What the jack's player reports: its track, -1 once idle."""
        self.app._post(("track", track))
        self.settle()


def test_r1__year_saves_through_the_app_and_a_pick_of_a_band_not_chosen_carries_its_band(listening, cache):
    theirs = cached_tape(cache, "billy.one", band=SECOND_BAND)
    on = listening(cached_tape(cache))
    keep(on.store, theirs)
    rig = Driven(on.app)
    rig.ctl.model.set_date(datetime.date.fromisoformat(ISO))
    rig.hold("year")
    assert rig.queued("fav_save") == [("fav_save", BAND, ISO, 0, False)]
    rig.settle()
    assert notice_drawn(rig, "Favorite added", dict(HINTS)["copy"])
    assert saved_entry(on.app).identifier == "gd.one"

    rig.after(3)
    open_list(rig)
    to_show(rig, next(r for r in on.app.favorites.rows() if r.band == SECOND_BAND))
    rig.press("select")
    assert rig.queued("play") == [("play", ISO, 0, on.app._cancelled, None, SECOND_BAND)]
    assert {key[1:] for key in on.app._holders} == {(SECOND_BAND, (2, 3, 2001))}
    rig.settle()
    assert identifier(on) == "billy.one" and on.source() == "card"


def test_r14_a_show_not_chosen_is_saved_as_itself_through_a_skip_and_a_switch(listening, cache, home):
    theirs = cached_tape(cache, "billy.one", band=SECOND_BAND)
    state_file = home / "etree_state.json"
    on = listening(cached_tape(cache), state_path=str(state_file))
    keep(on.store, theirs)
    home.mkdir(exist_ok=True)
    rig = Driven(on.app)
    pick(rig, on.app.favorites.rows()[0])
    rig.settle()
    assert rig.ctl.tape.foreign

    def saved_after():
        state_file.write_text("{}")  # only a save made from here on counts
        rig.after(ui_states.SAVE_EVERY)
        state = json.loads(state_file.read_text())
        assert (state["DATE"], state["TAPE_ID"], state["VENUE"]) == (ISO, "billy.one", SAVED_HALL)
        return state["TRACK_NUM"]

    assert saved_after() == 0
    rig.press("ffwd")
    rig.after(1)
    assert saved_after() == 1
    on.app.work.put(("switch", ROOM_NAME, 1, 0.0, "play"))
    rig.settle()
    assert on.app._adapter.is_sonos and saved_after() == 1


@pytest.mark.parametrize("files,source", [(4, "card"), (2, "mixed")])
def test_r34_the_end_of_a_show_from_the_card_on_the_jack_is_reported_once(listening, cache, files, source):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape, files)
    rig = Driven(on.app)
    rig.dial()
    on_card = [url.startswith(os.sep) for url in on.jack.urls]
    assert on_card == [True] * files + [False] * (4 - files), source
    ended, end = [], rig.ctl.on_ended
    rig.ctl.on_ended = lambda: ended.append(end())
    for track in (1, 2, 3, -1, -1):
        rig.report(track)
    assert len(ended) == 1 and rig.ctl.play_state == "ended"


def test_r34_the_end_of_a_show_from_the_box_in_a_room_is_reported_once(listening, cache, probe):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    probe.up = False
    rig = Driven(on.app)
    on.app.work.put(("switch", ROOM_NAME, 0, 0.0, "play"))
    rig.settle()
    rig.dial()
    assert on.source() == "card" and len(on.room()) == 4
    ended, end = [], rig.ctl.on_ended
    rig.ctl.on_ended = lambda: ended.append(end())
    world = on.worlds[-1]
    for state, track, times in (("PLAYING", 3, 1), ("STOPPED", None, 4)):
        for _ in range(times):
            poll(world, state, track=track)
            rig.settle()
    assert len(ended) == 1 and rig.ctl.play_state == "ended"


@pytest.mark.parametrize("how", ["this day", "random show", "tour mode"])
def test_r16_every_way_to_start_a_favorite_loads_its_saved_tape(listening, cache, how):
    best, saved = two_tapes(cache)
    earlier = [cached_tape(cache, "gd.before", date=BEFORE)] if how == "tour mode" else []
    on = listening(*earlier, best, saved)
    keep(on.store, saved)
    rig = Driven(on.app)
    if how == "this day":
        rig.menu("THIS DAY")
        rig.press("select")
        rig.settle()
    elif how == "random show":
        rig.hold("play_pause")
        rig.settle()
    else:
        rig.ctl.tour = True
        rig.dial(BEFORE)
        rig.report(3)
        rig.report(-1)
    assert identifier(on) == "gd.two" and on.source() == "card"


@pytest.mark.parametrize("output", ["", ROOM_NAME])
def test_r34_this_day_on_the_stream_only_show_that_plays_loads_nothing(listening, cache, probe, output):
    stream, other = stream_tapes(cache)
    on = listening(stream, other)
    keep_stream(on.store, stream, other)
    rig = Driven(on.app)
    if output:
        on.app.work.put(("switch", output, 0, 0.0, "play"))
        rig.settle()
    rig.dial()
    probe.up = False  # a load from here would swap in the offline tape
    rig.menu("THIS DAY")
    rig.press("select")
    assert rig.ctl.state == "playing" and rig.queued("play") == []
    rig.settle()
    assert identifier(on) == "gd.sbd" and on.source() == "archive"


@pytest.mark.parametrize("output", ["", ROOM_NAME])
def test_r35_the_file_server_is_not_started_for_the_jack_or_an_online_room(listening, cache, probe, output):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape)
    if output:
        assert on.switch(output)
    assert on.play() is not None
    assert on.source() == ("archive" if output else "card")
    assert server_threads() == []


def test_r31_a_partly_saved_show_fails_offline_in_a_room_as_today(listening, cache, probe):
    tape = cached_tape(cache)
    on = listening(tape)
    keep(on.store, tape, files=2)
    assert on.switch(ROOM_NAME)
    speaker = on.worlds[-1].speaker
    add, offered = speaker.add_to_queue, []

    def without_internet(item, **kwargs):
        offered.append(item.resources[0].uri)
        if offered[-1].startswith("https://archive.org/"):
            raise requests.ReadTimeout("no internet")  # the box's own addresses would be taken
        return add(item, **kwargs)

    speaker.add_to_queue = without_internet
    probe.up = False
    assert on.play() is None
    assert offered and all(uri.startswith("https://archive.org/") for uri in offered)
    assert server_threads() == []


def test_r41__with_no_network_at_boot_wifi_setup_opens_and_favorites_wait(store_root, cache, fake_archive):
    class NoNetwork(FakeWifi):
        def boot(self, stop):
            self.post(("wifi", "setup", "Box-Setup", (), "boot"))
            return ""

    made = []
    app = fav_app(store_root, cache, fake_archive, [cached_tape(cache)], made=made,
                  make_wifi=lambda post, clock: NoNetwork(post, clock))
    try:
        before = box_threads()
        app._load()
        posted = drain(app)
        assert [m[0] for m in posted] == ["wifi"]
        assert box_threads() == before and all(copier._thread is None for copier in made)
        for message in posted:
            app._post(message)
        app.tick()
        assert app.controller.state == "setup"
    finally:
        app.stop(timeout=2.0)
