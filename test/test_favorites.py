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
import hashlib
import http.server
import ipaddress
import json
import socketserver
import subprocess
import sys
import threading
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
