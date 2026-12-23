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
import sys
import threading
import types
import urllib.parse
from pathlib import Path

import pytest
import requests

from timemachine import Archivary, config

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
