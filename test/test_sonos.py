"""Tests for playing on a Sonos room: options, shared url choice and packaging."""
import ast
import json
import logging
import sys
import threading
import time
import types
import urllib.parse
from pathlib import Path

import pytest
import requests

from timemachine import Archivary, GD, config

ROOT = Path(__file__).resolve().parent.parent


def legacy_extract_urls(tape):
    """A copy of GDPlayer.extract_urls as it was before the body moved to a module function."""
    tape.get_metadata()
    urls = []
    playable_formats = tape._playable_formats
    preferred_format = playable_formats[0]
    for track_files in [x.files for x in tape.tracks()]:
        best_track = None
        candidates = []
        for f in track_files:
            if f["format"] == preferred_format:
                best_track = f["url"]
            elif f["format"] in playable_formats:
                candidates.append(f["url"])
        if best_track is None and len(candidates) > 0:
            best_track = candidates[0]
        urls.append(best_track)
    return urls


class FakeTrack:
    def __init__(self, files):
        self.files = files


class FakeTape:
    def __init__(self, tracks, playable_formats=("VBR MP3", "MP3", "Ogg Vorbis")):
        self._tracks = tracks
        self._playable_formats = list(playable_formats)
        self.metadata_reads = 0

    def get_metadata(self):
        self.metadata_reads += 1

    def tracks(self):
        return self._tracks


def f(fmt, name):
    return {"format": fmt, "url": f"https://archive.org/download/show/{name}"}


MIXED_TAPES = {
    "all_preferred": FakeTape([FakeTrack([f("VBR MP3", "a.mp3")]), FakeTrack([f("VBR MP3", "b.mp3")])]),
    "fallback_in_list_order": FakeTape(
        [FakeTrack([f("Ogg Vorbis", "a.ogg"), f("MP3", "a.mp3")]), FakeTrack([f("MP3", "b.mp3")])]
    ),
    "no_playable_file": FakeTape([FakeTrack([f("Flac", "a.flac")]), FakeTrack([f("VBR MP3", "b.mp3")])]),
    "no_files": FakeTape([FakeTrack([]), FakeTrack([f("MP3", "b.mp3")])]),
    "two_of_preferred": FakeTape([FakeTrack([f("VBR MP3", "a1.mp3"), f("VBR MP3", "a2.mp3"), f("MP3", "a3.mp3")])]),
    "other_preferred": FakeTape(
        [FakeTrack([f("MP3", "a.mp3"), f("VBR MP3", "a.vbr.mp3")]), FakeTrack([f("Flac", "b.flac")])],
        playable_formats=("MP3", "VBR MP3", "Flac"),
    ),
    "no_tracks": FakeTape([]),
}


@pytest.mark.parametrize("name", MIXED_TAPES)
def test_extract_urls__matches_old_method(name):
    tape = MIXED_TAPES[name]
    assert GD.extract_urls(tape) == legacy_extract_urls(tape)


@pytest.mark.parametrize("name", MIXED_TAPES)
def test_extract_urls__method_delegates(name):
    tape = MIXED_TAPES[name]
    player = GD.GDPlayer.__new__(GD.GDPlayer)
    assert GD.GDPlayer.extract_urls(player, tape) == legacy_extract_urls(tape)


def test_extract_urls__none_for_track_without_playable_file():
    urls = GD.extract_urls(MIXED_TAPES["no_playable_file"])
    assert urls[0] is None and urls[1] is not None


def test_extract_urls__formats_pick_earliest_listed():
    tape = FakeTape(
        [
            FakeTrack([f("Ogg Vorbis", "a.ogg"), f("MP3", "a.mp3"), f("VBR MP3", "a.vbr.mp3")]),
            FakeTrack([f("Ogg Vorbis", "b.ogg"), f("MP3", "b.mp3")]),
            FakeTrack([f("Flac", "c.flac")]),
        ]
    )
    urls = GD.extract_urls(tape, formats=["VBR MP3", "MP3", "Ogg Vorbis"])
    assert [u and u.rsplit("/", 1)[1] for u in urls] == ["a.vbr.mp3", "b.mp3", None]


def test_extract_urls__formats_take_first_file_of_format():
    tape = FakeTape([FakeTrack([f("MP3", "first.mp3"), f("MP3", "second.mp3")])])
    assert GD.extract_urls(tape, formats=["MP3"]) == [f("MP3", "first.mp3")["url"]]


def test_extract_urls__files_of_replaces_track_files():
    tape = FakeTape([FakeTrack([f("MP3", "own.mp3")])])
    other = {"x": [f("Flac", "saved.flac")]}
    urls = GD.extract_urls(tape, formats=["Flac"], files_of=lambda track: other["x"])
    assert urls == [f("Flac", "saved.flac")["url"]]


def test_extract_urls__files_of_applies_without_formats():
    tape = FakeTape([FakeTrack([f("MP3", "own.mp3")])])
    urls = GD.extract_urls(tape, files_of=lambda track: [f("VBR MP3", "other.mp3")])
    assert urls == [f("VBR MP3", "other.mp3")["url"]]


def test_extract_urls__reads_metadata_first():
    tape = FakeTape([])
    GD.extract_urls(tape)
    assert tape.metadata_reads == 1


@pytest.fixture
def options_file(tmp_path, monkeypatch):
    path = tmp_path / "options.txt"
    monkeypatch.setattr(config, "OPTIONS_PATH", str(path))
    monkeypatch.setattr(config, "os_version", 11)
    # Any name but Ubuntu would make load_options run led shell commands.
    monkeypatch.setattr(config.utils, "get_os_name", lambda: "Ubuntu")
    return path


def test_default_options__speaker_is_this_box(monkeypatch):
    monkeypatch.setattr(config, "os_version", 11)
    assert config.default_options()["SONOS_SPEAKER"] == ""


@pytest.mark.parametrize("name", ["Kitchen", "Wohnzimmer Küche", "Salón 北"])
def test_options__speaker_survives_save_and_load(options_file, monkeypatch, name):
    optd = config.default_options()
    optd["SONOS_SPEAKER"] = name
    config.save_options(optd)
    config.load_options()
    assert config.optd["SONOS_SPEAKER"] == name


def test_options__speaker_empty_when_not_in_file(options_file):
    options_file.write_text('{"MODULE": "livemusic"}')
    config.load_options()
    assert config.optd["SONOS_SPEAKER"] == ""


def test_packaging__soco_pinned_in_setup():
    assert '"soco==0.33.0",' in (ROOT / "setup.py").read_text()


def test_packaging__soco_pinned_in_requirements():
    assert "soco==0.33.0" in (ROOT / "requirements.txt").read_text().splitlines()


from timemachine import sonos


class FakeSpeaker:
    def __init__(self, name):
        self._name = name

    @property
    def player_name(self):
        if isinstance(self._name, Exception):
            raise self._name
        return self._name


def never_discover(timeout):
    raise AssertionError("the real network search must not run in tests")


def rooms_of(*names):
    return {FakeSpeaker(n) for n in names}


def test_saved_speaker__strips_name():
    assert sonos.saved_speaker({"SONOS_SPEAKER": "  Kitchen "}) == "Kitchen"


@pytest.mark.parametrize("optd", [{}, {"SONOS_SPEAKER": None}, {"SONOS_SPEAKER": 3}, {"SONOS_SPEAKER": ["x"]}, {"SONOS_SPEAKER": ""}])
def test_saved_speaker__empty_when_missing_or_not_text(optd):
    assert sonos.saved_speaker(optd) == ""


def test_saved_speaker__keeps_non_ascii_name(options_file):
    optd = config.default_options()
    optd["SONOS_SPEAKER"] = "Küche 北"
    config.save_options(optd)
    config.load_options()
    assert sonos.saved_speaker(config.optd) == "Küche 北"


def test_room_list_is_sorted_after_this_box():
    rooms = sonos.find_rooms(lambda timeout: rooms_of("living room", "Bedroom", "kitchen"), deadline=1)
    assert [name for name, _ in rooms] == ["Bedroom", "kitchen", "living room"]
    assert sonos.speaker_labels(rooms) == ["Cancel", "This box", "Bedroom", "kitchen", "living room"]


def test_speaker_labels__without_rooms():
    assert sonos.speaker_labels([]) == ["Cancel", "This box"]


def test_find_rooms__one_entry_per_name():
    rooms = sonos.find_rooms(lambda timeout: rooms_of("Kitchen", "Kitchen", "Den"), deadline=1)
    assert [name for name, _ in rooms] == ["Den", "Kitchen"]


def test_find_rooms__unreadable_name_skips_that_speaker():
    found = {FakeSpeaker("Den"), FakeSpeaker(RuntimeError("down")), FakeSpeaker(None)}
    rooms = sonos.find_rooms(lambda timeout: found, deadline=1)
    assert [name for name, _ in rooms] == ["Den"]


def test_find_rooms__a_failing_name_read_is_logged_without_its_text(caplog):
    found = {FakeSpeaker("Den"), FakeSpeaker(RuntimeError(f"no answer from {ADDRESS}"))}
    with caplog.at_level(logging.DEBUG, logger="timemachine.sonos"):
        sonos.find_rooms(lambda timeout: found, deadline=1)
    assert "RuntimeError" in caplog.text and "192.168" not in caplog.text


def test_find_rooms__a_failing_search_is_logged_without_its_text(caplog):
    def discover(timeout):
        raise OSError(f"cannot reach {ADDRESS}")

    with caplog.at_level(logging.DEBUG, logger="timemachine.sonos"):
        sonos.find_rooms(discover, deadline=0.1, pause=0.01)
    assert "OSError" in caplog.text and "192.168" not in caplog.text


@pytest.mark.parametrize("answer", [None, set()])
def test_find_rooms__nothing_answering_returns_empty_after_deadline(answer):
    calls = []

    def discover(timeout):
        calls.append(timeout)
        return answer

    assert sonos.find_rooms(discover, deadline=0.4, pause=0.01) == []
    assert len(calls) > 1


def test_find_rooms__retries_after_failures_until_found():
    answers = [RuntimeError("no network"), None, rooms_of("Den")]

    def discover(timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    rooms = sonos.find_rooms(discover, deadline=2, pause=0.01)
    assert [name for name, _ in rooms] == ["Den"]
    assert answers == []


def test_find_rooms__keeps_looking_for_the_wanted_room():
    answers = [rooms_of("Den"), rooms_of("Den", "Kitchen")]

    def discover(timeout):
        return answers.pop(0)

    rooms = sonos.find_rooms(discover, want="Kitchen", deadline=2, pause=0.01)
    assert [name for name, _ in rooms] == ["Den", "Kitchen"]


def test_find_rooms__try_never_longer_than_5s_or_time_left():
    timeouts = []

    def discover(timeout):
        timeouts.append(timeout)
        return None

    sonos.find_rooms(discover, deadline=0.2, pause=0.01)
    assert max(timeouts) <= 0.2
    timeouts.clear()
    sonos.find_rooms(lambda t: timeouts.append(t) or rooms_of("Den"), deadline=60)
    assert timeouts == [5.0]


def test_find_rooms__hanging_discover_returns_at_deadline():
    release = threading.Event()
    calls = []

    def discover(timeout):
        calls.append(timeout)
        release.wait(5)

    started = time.monotonic()
    try:
        assert sonos.find_rooms(discover, deadline=0.2) == []
        assert time.monotonic() - started < 1
    finally:
        release.set()


def test_find_rooms__hanging_name_returns_at_deadline():
    release = threading.Event()

    class Hanging:
        @property
        def player_name(self):
            release.wait(5)
            return "Late"

    started = time.monotonic()
    try:
        assert sonos.find_rooms(lambda t: {Hanging()}, deadline=0.2) == []
        assert time.monotonic() - started < 1
    finally:
        release.set()


def test_find_rooms__no_new_try_after_deadline():
    release = threading.Event()
    calls = []

    def discover(timeout):
        calls.append(timeout)
        release.wait(5)
        return None

    sonos.find_rooms(discover, deadline=0.1, pause=0.0)
    release.set()
    time.sleep(0.1)
    assert len(calls) == 1


def test_find_rooms__soco_missing_gives_empty_at_once(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "soco", None)
    started = time.monotonic()
    with caplog.at_level(logging.INFO, logger="timemachine.sonos"):
        assert sonos.find_rooms(deadline=5) == []
    assert time.monotonic() - started < 1
    assert len([r for r in caplog.records if r.name == "timemachine.sonos"]) == 1


def test_soco_discover__sets_request_timeout_and_returns_set(monkeypatch):
    fake = types.ModuleType("soco")
    fake.config = types.SimpleNamespace(REQUEST_TIMEOUT=20.0)
    seen = {}

    def discover(timeout):
        seen["timeout"] = timeout
        return None

    fake.discover = discover
    monkeypatch.setitem(sys.modules, "soco", fake)
    assert sonos.soco_discover(3.0) == set()
    assert fake.config.REQUEST_TIMEOUT == 5.0
    assert seen["timeout"] == 3.0


def run_choose_speaker(choice, saved="", running="", rooms=("Den", "Kitchen")):
    events = []

    def select(title, labels):
        events.append(("select", title, labels))
        return choice

    result = sonos.choose_speaker(
        select, lambda: events.append("searching"), saved, running, lambda timeout: rooms_of(*rooms)
    )
    return result, events


def test_choose_speaker__searches_before_the_menu():
    _, events = run_choose_speaker("Cancel")
    assert events == ["searching", ("select", "Speaker", ["Cancel", "This box", "Den", "Kitchen"])]


@pytest.mark.parametrize("choice", ["Cancel", None])
def test_choose_speaker__cancel_or_no_choice_does_nothing(choice):
    assert run_choose_speaker(choice)[0] is None


def test_choose_speaker__room_is_returned():
    assert run_choose_speaker("Kitchen")[0] == "Kitchen"


def test_choose_speaker__this_box_is_empty_name():
    assert run_choose_speaker("This box", saved="Kitchen", running="Kitchen")[0] == ""


def test_choose_speaker__same_as_saved_and_running_does_nothing():
    assert run_choose_speaker("Kitchen", saved="Kitchen", running="Kitchen")[0] is None
    assert run_choose_speaker("This box", saved="", running="")[0] is None


def test_choose_speaker__saved_room_not_running_restarts():
    assert run_choose_speaker("Kitchen", saved="Kitchen", running="")[0] == "Kitchen"


def test_saved_room_found():
    made = []
    kitchen = FakeSpeaker("Kitchen")
    player, missing = sonos.choose_player("Kitchen", lambda: made.append("jack"), lambda t: {kitchen})
    assert isinstance(player, sonos.SonosPlayer)
    assert player.room_name == "Kitchen"
    assert missing is None
    assert made == []


@pytest.mark.parametrize("saved", ["kitchen", " KITCHEN  "])
def test_choose_player__matches_ignoring_case_and_outer_spaces(saved):
    player, missing = sonos.choose_player(saved, lambda: "jack", lambda t: rooms_of("Kitchen"))
    assert isinstance(player, sonos.SonosPlayer) and missing is None


def test_choose_player__exact_name_wins_over_loose_match():
    player, _ = sonos.choose_player("Den", lambda: "jack", lambda t: rooms_of("den", "Den"))
    assert player.room_name == "Den"


def test_saved_room_missing_uses_jack(monkeypatch):
    monkeypatch.setattr(sonos, "PLAYER_SEARCH_SECONDS", 0.1)
    player, missing = sonos.choose_player("Attic", lambda: "jack", lambda t: rooms_of("Kitchen"))
    assert (player, missing) == ("jack", "Attic")


def test_choose_player__this_box_never_searches():
    assert sonos.choose_player("", lambda: "jack", never_discover) == ("jack", None)


def test_choose_player__player_that_cannot_be_built_uses_jack(monkeypatch):
    def broken(room, **options):
        raise RuntimeError("no group")

    monkeypatch.setattr(sonos, "SonosPlayer", broken)
    assert sonos.choose_player("Kitchen", lambda: "jack", lambda t: rooms_of("Kitchen")) == ("jack", "Kitchen")


def test_choose_player__a_player_that_cannot_be_built_is_logged_without_its_text(monkeypatch, caplog):
    def broken(room, **options):
        raise RuntimeError(f"no group at {ADDRESS}")

    monkeypatch.setattr(sonos, "SonosPlayer", broken)
    with caplog.at_level(logging.DEBUG, logger="timemachine.sonos"):
        sonos.choose_player("Kitchen", lambda: "jack", lambda t: rooms_of("Kitchen"))
    assert "RuntimeError" in caplog.text and "192.168" not in caplog.text


def test_choose_player__passes_player_arguments_and_skips_jack(monkeypatch):
    made = []
    monkeypatch.setattr(sonos, "SonosPlayer", lambda room, **options: (room.player_name, options))

    def make_jack():
        made.append("jack")

    player, _ = sonos.choose_player("Kitchen", make_jack, lambda t: rooms_of("Kitchen"), poll_interval=2)
    assert player == ("Kitchen", {"poll_interval": 2})
    assert made == []


def flac_header(rate=44100, bits=16):
    """The first bytes of a FLAC file: marker, block header and a STREAMINFO block."""
    info = bytearray(34)
    info[10:18] = ((rate << 44) | (1 << 41) | ((bits - 1) << 36)).to_bytes(8, "big")
    return b"fLaC" + bytes([0x80, 0, 0, 34]) + bytes(info) + bytes(100)


def test_flac_16_44_accepted():
    assert sonos.flac_ok(flac_header(44100, 16))


def test_flac_24_48_accepted():
    assert sonos.flac_ok(flac_header(48000, 24))


def test_flac_24_96_rejected():
    assert not sonos.flac_ok(flac_header(96000, 24))


def test_flac_ok__24_44_accepted():
    assert sonos.flac_ok(flac_header(44100, 24))


@pytest.mark.parametrize("rate, bits", [(88200, 16), (48000, 32), (0, 16), (48001, 16)])
def test_flac_ok__beyond_the_limits_rejected(rate, bits):
    assert not sonos.flac_ok(flac_header(rate, bits))


@pytest.mark.parametrize(
    "data",
    [
        b"ID3" + bytes(200),
        b"",
        flac_header()[:20],
        b"fLaD" + flac_header()[4:],
        flac_header()[:4] + bytes([0x81]) + flac_header()[5:],
    ],
    ids=["id3_tag", "empty", "twenty_bytes", "wrong_marker", "not_streaminfo"],
)
def test_flac_ok__other_data_rejected(data):
    assert not sonos.flac_ok(data)


class FakeResponse:
    def __init__(self, status=206, payload=b""):
        self.status_code = status
        self.payload = payload
        self.closed = False

    def iter_content(self, size):
        for start in range(0, len(self.payload), 100):
            yield self.payload[start : start + 100]

    def close(self):
        self.closed = True


def fake_get(monkeypatch, response):
    seen = {}

    def get(url, **kwargs):
        seen["url"] = url
        seen["kwargs"] = kwargs
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(sonos.requests, "get", get)
    return seen


@pytest.mark.parametrize("status", [206, 200])
def test_fetch_header__asks_for_first_512_bytes_and_closes(monkeypatch, status):
    response = FakeResponse(status, bytes(range(256)) * 4)
    seen = fake_get(monkeypatch, response)
    data = sonos.fetch_header("https://archive.org/download/x/a.flac", 3.0)
    assert data == (bytes(range(256)) * 4)[:512]
    assert seen["kwargs"]["headers"] == {"Range": "bytes=0-511"}
    assert seen["kwargs"]["timeout"] == 3.0
    assert response.closed


def test_fetch_header__short_file_returns_what_there_is(monkeypatch):
    fake_get(monkeypatch, FakeResponse(200, b"fLaC12345"))
    assert sonos.fetch_header("https://archive.org/download/x/a.flac", 3.0) == b"fLaC12345"


def test_fetch_header__http_error_raises_and_closes(monkeypatch):
    response = FakeResponse(404)
    fake_get(monkeypatch, response)
    with pytest.raises(RuntimeError, match="404") as caught:
        sonos.fetch_header("https://archive.org/download/x/a.flac", 3.0)
    assert "archive.org" not in str(caught.value)
    assert response.closed


@pytest.mark.parametrize("error", [requests.Timeout, requests.ConnectionError])
def test_fetch_header__network_error_hides_the_address(monkeypatch, error):
    fake_get(monkeypatch, error("failed for https://archive.org/download/x/a.flac"))
    with pytest.raises(RuntimeError) as caught:
        sonos.fetch_header("https://archive.org/download/x/a.flac", 3.0)
    assert "archive.org" not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


@pytest.mark.parametrize(
    "raw, encoded",
    [
        ("a b.mp3", "a%20b.mp3"),
        ("a#1.mp3", "a%231.mp3"),
        ("100%.mp3", "100%25.mp3"),
        ("Café 北.mp3", "Caf%C3%A9%20%E5%8C%97.mp3"),
        ("disc 1/t 01.mp3", "disc%201/t%2001.mp3"),
    ],
)
def test_encode_url__encodes_the_file_part_once(raw, encoded):
    prefix = "https://archive.org/download/"
    assert sonos.encode_url(f"{prefix}id/{raw}") == f"{prefix}id/{encoded}"


@pytest.mark.parametrize("url", ["https://example.com/a b.mp3", "http://archive.org/download/a b.mp3", "file:///a b.ogg"])
def test_encode_url__other_addresses_unchanged(url):
    assert sonos.encode_url(url) == url


ID = "gd2001-02-03.test"
BASE = f"https://archive.org/download/{ID}/"
LOSSY_EXT = {"VBR MP3": "mp3", "MP3": "64kb.mp3", "Ogg Vorbis": "ogg"}


def derived(stem, fmt, original):
    ext = LOSSY_EXT.get(fmt, "shn" if fmt == "Shorten" else "flac")
    return {"name": f"{stem}.{ext}", "source": "derivative", "format": fmt, "original": original, "size": "100", "title": stem}


def track_files(stem, label="Flac", lossy=("VBR MP3",)):
    """The archive's file entries for one track: the original, then a derivative per lossy format."""
    original = f"{stem}.flac"
    files = [{"name": original, "source": "original", "format": label, "size": "1000", "title": stem}] if label else []
    return files + [derived(stem, fmt, original) for fmt in lossy]


@pytest.fixture(scope="module")
def set_data():
    return Archivary.GDSetBreaks(["GratefulDead"])


@pytest.fixture
def make_tape(tmp_path, monkeypatch, set_data):
    """Builds a real GDTape that reads its file list from a file in tmp_path, so nothing goes online."""

    def make(files, lossless_on=False, stream_only=False, own_meta_path=True, identifier=ID):
        monkeypatch.setattr(config, "optd", {"PLAY_LOSSLESS": lossless_on, "FAVORED_TAPER": []})
        raw = {
            "date": "2001-02-03",
            "identifier": identifier,
            "collection": ["GratefulDead"] + (["stream_only"] if stream_only else []),
            "format": [],
            "addeddate": "2020-01-01T00:00:00Z",
        }
        tape = Archivary.GDTape(str(tmp_path), raw, set_data, ["GratefulDead"])
        Path(tape.meta_path).parent.mkdir(parents=True, exist_ok=True)
        Path(tape.meta_path).write_text(json.dumps({"files": files, "created": 0}))
        tape.get_metadata()
        if not own_meta_path:
            tape.meta_path = None
        return tape

    return make


class Headers:
    """Stands in for fetch_header: records each call and answers with `reply(url)`."""

    def __init__(self, reply=lambda url: flac_header()):
        self.reply = reply
        self.calls = []

    def __call__(self, url, timeout):
        self.calls.append((url, timeout))
        answer = self.reply(url)
        if isinstance(answer, Exception):
            raise answer
        return answer


def names(urls):
    return [u.rsplit("/", 1)[1] for u in urls]


def test_show_urls__all_flac_goes_lossless_with_one_header_read(make_tape):
    tape = make_tape(sum([track_files(f"t{n}") for n in (1, 2, 3)], []))
    headers = Headers()
    tracks, urls = sonos.show_urls(tape, headers)
    assert urls == [f"{BASE}t{n}.flac" for n in (1, 2, 3)]
    assert tracks == tape.tracks()
    assert headers.calls == [(f"{BASE}t1.flac", 6.0)]


def test_show_urls__all_24bit_flac_goes_lossless(make_tape):
    tape = make_tape(sum([track_files(f"t{n}", "24bit Flac") for n in (1, 2)], []))
    headers = Headers(lambda url: flac_header(48000, 24))
    assert sonos.show_urls(tape, headers)[1] == [f"{BASE}t1.flac", f"{BASE}t2.flac"]
    assert len(headers.calls) == 1


def mixed_tape(make_tape):
    return make_tape(track_files("t1") + track_files("t2", "24bit Flac") + track_files("t3"))


def test_show_urls__mixed_labels_read_one_header_each_and_pass(make_tape):
    headers = Headers(lambda url: flac_header(48000, 24) if "t2" in url else flac_header())
    _, urls = sonos.show_urls(mixed_tape(make_tape), headers)
    assert names(urls) == ["t1.flac", "t2.flac", "t3.flac"]
    assert sorted(url for url, _ in headers.calls) == [f"{BASE}t1.flac", f"{BASE}t2.flac"]


def test_show_urls__mixed_labels_second_failing_sends_the_whole_show_as_mp3(make_tape):
    headers = Headers(lambda url: flac_header(96000, 24) if "t2" in url else flac_header())
    tracks, urls = sonos.show_urls(mixed_tape(make_tape), headers)
    assert names(urls) == ["t1.mp3", "t2.mp3", "t3.mp3"]
    assert len(tracks) == 3


def test_show_urls__one_track_lacking_lossless_sends_mp3_and_reads_no_header(make_tape):
    tape = make_tape(track_files("t1") + track_files("t2", label=None) + track_files("t3"))
    headers = Headers()
    _, urls = sonos.show_urls(tape, headers)
    assert names(urls) == ["t1.mp3", "t2.mp3", "t3.mp3"]
    assert headers.calls == []


def test_show_urls__stream_only_uses_mp3_though_the_saved_list_has_lossless(make_tape):
    tape = make_tape(track_files("t1") + track_files("t2"), stream_only=True)
    headers = Headers()
    _, urls = sonos.show_urls(tape, headers)
    assert names(urls) == ["t1.mp3", "t2.mp3"]
    assert headers.calls == []


def test_show_urls__meta_path_none_uses_mp3(make_tape):
    tape = make_tape(track_files("t1") + track_files("t2"), own_meta_path=False)
    assert names(sonos.show_urls(tape, Headers())[1]) == ["t1.mp3", "t2.mp3"]


@pytest.mark.parametrize("content", ["not json", '{"files": 3}', "[]", '{"nofiles": 1}'])
def test_show_urls__unreadable_saved_list_is_not_an_error(make_tape, content):
    tape = make_tape(track_files("t1"))
    Path(tape.meta_path).write_text(content)
    assert names(sonos.show_urls(tape, Headers())[1]) == ["t1.mp3"]


def test_show_urls__missing_saved_file_is_not_an_error(make_tape):
    tape = make_tape(track_files("t1"))
    Path(tape.meta_path).unlink()
    assert names(sonos.show_urls(tape, Headers())[1]) == ["t1.mp3"]


def test_show_urls__lossless_from_the_track_files_when_play_lossless_is_on(make_tape):
    files = []
    for stem in ("t1", "t2"):
        files += [
            {"name": f"{stem}.shn", "source": "original", "format": "Shorten", "size": "9", "title": stem},
            derived(stem, "Flac", f"{stem}.shn"),
            derived(stem, "VBR MP3", f"{stem}.shn"),
        ]
    tape = make_tape(files, lossless_on=True, own_meta_path=False)
    _, urls = sonos.show_urls(tape, Headers())
    assert names(urls) == ["t1.flac", "t2.flac"]


def test_show_urls__lossless_only_track_is_left_out_of_an_mp3_show(make_tape):
    files = track_files("t1", label=None)
    files += [derived("t2", "Flac", "t2.shn"), {"name": "t2.shn", "source": "original", "format": "Shorten", "size": "9"}]
    tape = make_tape(files, lossless_on=True, own_meta_path=False)
    tracks, urls = sonos.show_urls(tape, Headers(lambda url: flac_header(96000, 24)))
    assert names(urls) == ["t1.mp3"]
    assert [t.original for t in tracks] == ["t1.flac"]


def test_show_urls__playlist_order_follows_the_tracks(make_tape):
    tape = make_tape(track_files("b") + track_files("a"))
    tracks, urls = sonos.show_urls(tape, Headers())
    assert [t.original for t in tracks] == ["b.flac", "a.flac"]
    assert names(urls) == ["b.flac", "a.flac"]


def test_shorten_never_sent(make_tape):
    files = track_files("t1", label=None) + [derived("t2", "Shorten", "t2.shn")]
    files += [derived("t1", "Shorten", "t1.flac")]
    tape = make_tape(files, lossless_on=True, own_meta_path=False)
    assert "Shorten" in [f["format"] for t in tape.tracks() for f in t.files]
    tracks, urls = sonos.show_urls(tape, Headers())
    assert names(urls) == ["t1.mp3"]
    assert len(tracks) == 1


def test_show_urls__only_shorten_has_nothing_to_play(make_tape):
    tape = make_tape([derived("t1", "Shorten", "t1.shn")], lossless_on=True, own_meta_path=False)
    assert len(tape.tracks()) == 1
    with pytest.raises(sonos.NothingToPlay):
        sonos.show_urls(tape, Headers())


def test_show_urls__mp3_beats_ogg_and_vbr_beats_mp3(make_tape):
    files = track_files("t1", label=None, lossy=("Ogg Vorbis", "MP3", "VBR MP3"))
    files += track_files("t2", label=None, lossy=("Ogg Vorbis", "MP3"))
    files += track_files("t3", label=None, lossy=("Ogg Vorbis",))
    _, urls = sonos.show_urls(make_tape(files), Headers())
    assert names(urls) == ["t1.mp3", "t2.64kb.mp3", "t3.ogg"]


def test_show_urls__set_break_is_not_sent_or_listed(make_tape):
    tape = make_tape(sum([track_files(f"t{n}") for n in (1, 2, 3)], []))
    tape.insert_breaks({"long": [2]}, force=True)
    assert [t.title for t in tape.tracks()][2] == "Set Break"
    tracks, urls = sonos.show_urls(tape, Headers())
    assert names(urls) == ["t1.flac", "t2.flac", "t3.flac"]
    assert [t.original for t in tracks] == ["t1.flac", "t2.flac", "t3.flac"]
    assert len(tracks) == len(urls)


def test_show_urls__break_is_skipped_on_the_mp3_path_too(make_tape):
    tape = make_tape(track_files("t1", label=None) + track_files("t2", label=None))
    tape.insert_breaks({"long": [1]}, force=True)
    tracks, urls = sonos.show_urls(tape, Headers())
    assert names(urls) == ["t1.mp3", "t2.mp3"]
    assert all(t.original != "setbreak" for t in tracks)


def test_show_urls__every_track_a_file_address_has_nothing_to_play(make_tape):
    tape = make_tape(track_files("t1") + track_files("t2"), own_meta_path=False)
    for track in tape.tracks():
        for f in track.files:
            f["url"] = "file:///home/pi/" + f["name"]
    headers = Headers()
    with pytest.raises(sonos.NothingToPlay):
        sonos.show_urls(tape, headers)
    assert headers.calls == []


def test_show_urls__no_tracks_has_nothing_to_play(make_tape):
    with pytest.raises(sonos.NothingToPlay):
        sonos.show_urls(make_tape([]), Headers())


def test_show_urls__strange_names_are_encoded_once_for_the_header_and_the_queue(make_tape):
    stems = ["d1 t01 #1", "d1 t02 100%", "Café 北 t03"]
    tape = make_tape(sum([track_files(s) for s in stems], []))
    headers = Headers()
    _, urls = sonos.show_urls(tape, headers)
    assert names(urls) == ["d1%20t01%20%231.flac", "d1%20t02%20100%25.flac", "Caf%C3%A9%20%E5%8C%97%20t03.flac"]
    assert headers.calls[0][0] == urls[0]
    assert "%2520" not in "".join(urls) and "%2523" not in "".join(urls)


def test_show_urls__strange_names_are_encoded_once_on_the_mp3_path(make_tape):
    tape = make_tape(track_files("d1 t01 #1 100%", label=None))
    assert names(sonos.show_urls(tape, Headers())[1]) == ["d1%20t01%20%231%20100%25.mp3"]


@pytest.mark.parametrize(
    "answer",
    [
        requests.Timeout("timed out"),
        RuntimeError("header request answered 404"),
        b"",
        b"ID3" + bytes(200),
        flac_header()[:20],
        flac_header(96000, 24),
    ],
    ids=["time_out", "http_error", "empty", "id3", "twenty_bytes", "too_fast"],
)
def test_failed_header_falls_back_to_mp3(make_tape, answer):
    tape = make_tape(track_files("t1") + track_files("t2"))
    tracks, urls = sonos.show_urls(tape, Headers(lambda url: answer))
    assert names(urls) == ["t1.mp3", "t2.mp3"]
    assert len(tracks) == 2


def test_show_urls__header_errors_are_logged_without_the_address(make_tape, caplog):
    tape = make_tape(track_files("t1"))
    secret = RuntimeError(f"failed for {BASE}t1.flac")
    with caplog.at_level(logging.DEBUG, logger="timemachine.sonos"):
        sonos.show_urls(tape, Headers(lambda url: secret))
    assert "t1.flac" in caplog.text
    assert "archive.org" not in caplog.text and "https://" not in caplog.text


def test_show_urls__hanging_header_does_not_hold_up_the_show(make_tape):
    release = threading.Event()
    tape = make_tape(track_files("t1") + track_files("t2"))

    def hang(url, timeout):
        release.wait(5)
        return flac_header()

    started = time.monotonic()
    try:
        _, urls = sonos.show_urls(tape, hang, limit=0.2)
        assert time.monotonic() - started < 1
        assert names(urls) == ["t1.mp3", "t2.mp3"]
    finally:
        release.set()


def test_show_urls__headers_share_one_limit(make_tape):
    release = threading.Event()
    tape = mixed_tape(make_tape)

    def hang(url, timeout):
        release.wait(5)
        return flac_header()

    started = time.monotonic()
    try:
        sonos.show_urls(tape, hang, limit=0.3)
        assert time.monotonic() - started < 0.55
    finally:
        release.set()


def test_show_urls__header_threads_do_not_keep_the_program_alive(make_tape):
    release = threading.Event()
    tape = make_tape(track_files("t1"))
    try:
        sonos.show_urls(tape, lambda url, timeout: release.wait(5), limit=0.1)
        probes = [t for t in threading.enumerate() if t.name == "sonos-header"]
        assert probes and all(t.daemon for t in probes)
    finally:
        release.set()


def test_show_urls__header_reads_pass_the_limit_as_timeout(make_tape):
    headers = Headers()
    sonos.show_urls(make_tape(track_files("t1")), headers, limit=2.5)
    assert headers.calls[0][1] == 2.5


class FakeAlbum:
    title = "1977-05-08 Barton Hall"
    ratingKey = 7
    parentTitle = "Grateful Dead"

    def __init__(self):
        self.track_reads = 0

    def tracks(self):
        self.track_reads += 1
        part = types.SimpleNamespace(key="/library/parts/1/file.mp3")
        media = types.SimpleNamespace(parts=[part], container="mp3")
        return [types.SimpleNamespace(title="Song", media=[media])]


class FakePlex:
    KEY = "MADE-UP-PLEX-KEY"

    def url(self, key, includeToken=False):
        return f"http://plex.local:32400{key}?X-Plex-Token={self.KEY}"


def test_show_urls__plex_tape_is_refused_before_its_tracks_are_read(caplog):
    album = FakeAlbum()
    tape = Archivary.PlexTape("db", album, FakePlex(), "Plex_Dead")
    headers = Headers()
    with caplog.at_level(logging.DEBUG):
        with pytest.raises(sonos.NothingToPlay) as caught:
            sonos.show_urls(tape, headers)
    assert album.track_reads == 0
    assert headers.calls == []
    assert FakePlex.KEY not in str(caught.value) and FakePlex.KEY not in caplog.text
    # With the tracks read, the key is there: the refusal is what keeps it out.
    assert FakePlex.KEY in tape.tracks()[0].files[0]["url"]


def test_nothing_to_play__is_an_exception():
    assert issubclass(sonos.NothingToPlay, Exception)


from soco.exceptions import SoCoSlaveException, SoCoUPnPException

from timemachine import controls

ADDRESS = "http://192.168.1.50:1400"
GROUP_CACHE_SECONDS = 5.0
COORDINATOR_ONLY = {"play", "pause", "stop", "seek", "clear_queue", "add_to_queue", "play_from_queue"}


def upnp_error(code="701"):
    return SoCoUPnPException(f"UPnP Error {code} received from {ADDRESS}", code, "<error/>")


def clock_text(seconds):
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


class FakeClock:
    """Time that only moves when the speaker answers or the code under test sleeps."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class Speaker:
    """A Sonos speaker with the members the player uses and SoCo's behaviour for them.

    Every network request is counted in `requests`, and takes `latency` fake seconds. The
    group lookup, like SoCo's, only makes a request when its 5 s cache has run out. Play and
    pause need the coordinator; `play_from_queue` is three requests; `playlist_position` is a
    1-based string; times are "0:01:23"; speaker errors are SoCoUPnPException; an unreachable
    speaker raises a requests time-out.
    """

    def __init__(self, clock, name="Kitchen", latency=0.0):
        self.clock = clock
        self.player_name = name
        self.latency = latency
        self.leader = self
        self.group_gone = False
        self.unreachable = False
        self.fail = {}
        self.hold = {}
        self.held = threading.Event()
        self.reported = lambda uri: uri
        self.no_uri = False
        self.foreign = None
        self.requests = 0
        self.calls = []
        self.queue = []
        self.state = "STOPPED"
        self.track = 0
        self.position = 0
        self.duration = 240
        self.volume_level = 35
        self.volume_writes = []
        self.play_mode_writes = []
        self._group_read = float("-inf")

    def forget(self):
        self.calls.clear()
        self.requests = 0
        self.play_mode_writes.clear()

    def sent(self):
        """The names of the commands received, without the reads."""
        reads = ("group", "volume", "get_current_track_info", "get_current_transport_info")
        return [name for name, _, _ in self.calls if name not in reads]

    def _request(self, name, *args, cost=1, **kwargs):
        self.calls.append((name, args, kwargs))
        self.requests += cost
        self.clock.now += self.latency * cost
        if name in self.hold:
            self.held.set()
            self.hold[name].wait(2)
        if self.unreachable:
            raise requests.ConnectTimeout(f"HTTPConnectionPool(host='192.168.1.50', port=1400): timed out ({ADDRESS})")
        if name in self.fail:
            raise self.fail[name]
        if name in COORDINATOR_ONLY and self.leader is not self:
            raise SoCoSlaveException(f"{ADDRESS} is not the coordinator")

    def takeover(self, uri="x-sonosapi-stream:s1234?sid=254"):
        self.foreign = uri
        self.state = "PLAYING"

    @property
    def group(self):
        if self.group_gone:
            return None
        if self.clock.now - self._group_read >= GROUP_CACHE_SECONDS:
            self._request("group")
            self._group_read = self.clock.now
        return types.SimpleNamespace(coordinator=self.leader)

    @property
    def volume(self):
        self._request("volume")
        return self.volume_level

    @volume.setter
    def volume(self, level):
        self.volume_writes.append(level)

    @property
    def play_mode(self):
        return "SHUFFLE"

    @play_mode.setter
    def play_mode(self, mode):
        self._request("play_mode", mode)
        self.play_mode_writes.append(mode)

    def stop(self):
        self._request("stop")
        self.state = "STOPPED"

    def pause(self):
        self._request("pause")
        self.state = "PAUSED_PLAYBACK"

    def play(self):
        self._request("play")
        if not self.queue and not self.foreign:
            raise upnp_error("701")
        self.state = "PLAYING"

    def clear_queue(self):
        self._request("clear_queue")
        self.queue = []

    def add_uri_to_queue(self, uri, position=0, as_next=False, title="", mime_type=None, **kwargs):
        self._request("add_uri_to_queue", uri, title=title, **kwargs)
        self.queue.append({"uri": uri, "title": title})
        return len(self.queue)

    def add_to_queue(self, queueable_item, **kwargs):
        assert set(kwargs) <= {"timeout"}, f"add_to_queue is not faked for {sorted(kwargs)}"  # position, as_next
        self._request("add_to_queue", queueable_item, **kwargs)
        self.queue.append({"uri": queueable_item.resources[0].uri, "title": queueable_item.title, "item": queueable_item})
        return len(self.queue)

    def play_from_queue(self, index, start=True):
        self._request("play_from_queue", index, cost=3, start=start)
        if not 0 <= index < len(self.queue):
            raise upnp_error("402")
        self.foreign = None
        self.track = index
        self.position = 0
        self.state = "PLAYING" if start else "STOPPED"

    def seek(self, position=None, track=None):
        self._request("seek", position=position, track=track)
        if position is None and track is None:
            raise ValueError("Either a position or a track must be given")
        if track is not None:
            if not 0 <= track < len(self.queue):
                raise upnp_error("711")
            self.track = track
            self.position = 0
        if position is not None:
            self.position = _seconds_of(position)

    def get_current_track_info(self):
        self._request("get_current_track_info")
        if self.foreign:
            return {"uri": self.foreign, "playlist_position": "1", "position": "0:00:05", "duration": "0:00:00"}
        if not self.queue:
            return {"uri": "", "playlist_position": "0", "position": "NOT_IMPLEMENTED", "duration": "NOT_IMPLEMENTED"}
        item = self.queue[self.track]
        return {
            "uri": "" if self.no_uri else self.reported(item["uri"]),
            "playlist_position": str(self.track + 1),
            "position": clock_text(self.position),
            "duration": clock_text(self.duration),
            "title": item["title"],
        }

    def get_current_transport_info(self):
        self._request("get_current_transport_info")
        return {"current_transport_state": self.state, "current_transport_status": "OK", "current_transport_speed": "1"}


def _seconds_of(text):
    hours, minutes, seconds = (int(part) for part in text.split(":"))
    return hours * 3600 + minutes * 60 + seconds


class World:
    """A player on a fake speaker, with a fake clock and a record of the indexes reported."""

    def __init__(self, tape, latency=0.0):
        self.clock = FakeClock()
        self.speaker = Speaker(self.clock, latency=latency)
        self.positions = []
        self.tape = tape
        self.player = sonos.SonosPlayer(
            self.speaker, fetch=Headers(), clock=self.clock, sleep=self.clock.sleep, start_poller=False
        )
        self.player.property_observer("playlist-pos")(lambda name, value: self.positions.append(value))
        self.plays = []
        self.player.play_state_observer(self.plays.append)
        self.speaker.forget()

    def load(self):
        self.player.insert_tape(self.tape)

    def press(self, command, *args, **kwargs):
        """One button press, a while after the last one. Returns the requests it made."""
        self.clock.now += GROUP_CACHE_SECONDS
        before = self.speaker.requests
        command(*args, **kwargs)
        return self.speaker.requests - before

    def urls(self):
        return [f"{BASE}t{n}.mp3" for n in (1, 2, 3)]


def three_tracks(make_tape, **kwargs):
    return make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2, 3)], []), **kwargs)


@pytest.fixture
def world(make_tape):
    return World(three_tracks(make_tape))


@pytest.fixture
def loaded(world):
    world.load()
    world.speaker.forget()
    world.positions.clear()
    return world


@pytest.fixture
def playing(loaded):
    loaded.press(loaded.player.play)
    loaded.speaker.forget()
    loaded.positions.clear()
    return loaded


def poll(world, state=None, track=None, times=1):
    """Polls as the poller thread would, each two seconds after the last, with the room as given."""
    for _ in range(times):
        world.clock.now += 2
        if state is not None:
            world.speaker.state = state
        if track is not None:
            world.speaker.track = track
        world.player.poll_once()


def reach_end(world):
    """From a playing show: the last track plays, then the room reads STOPPED in two polls."""
    poll(world, "PLAYING", track=2)
    poll(world, "STOPPED", times=2)
    assert world.player.get_prop("playlist-pos") is None


def clear_reports(world):
    world.speaker.forget()
    world.positions.clear()
    world.plays.clear()


def test_load_clears_queue(world):
    world.speaker.queue = [{"uri": "x-file-cifs://old/a.mp3", "title": "old"}]
    world.speaker.state = "PLAYING"
    world.load()
    assert [item["uri"] for item in world.speaker.queue] == world.urls()
    assert world.speaker.sent()[:2] == ["stop", "clear_queue"]
    assert world.speaker.state == "STOPPED"


def test_load_queues_one_url_per_track(world):
    songs = ["Dark Star", "St. Stephen", "The Eleven"]
    for track, song in zip(world.tape.tracks(), songs):
        track.title = song
    world.load()
    sent = [call for call in world.speaker.calls if call[0] in ("add_to_queue", "play_from_queue")]
    assert [name for name, _, _ in sent] == ["add_to_queue"] * 3 + ["play_from_queue"]
    assert [args[0].resources[0].uri for name, args, _ in sent[:3]] == world.urls()
    assert [args[0].title for _, args, _ in sent[:3]] == songs  # real song titles pass through
    assert all(kw["timeout"] == 10 for _, _, kw in sent[:3])
    assert sent[3][1:] == ((0,), {"start": False})
    assert world.speaker.play_mode_writes == ["NORMAL"]


def test_load__ends_armed_at_track_1_and_reports_index_0_each_time(world):
    world.load()
    world.load()
    assert world.positions == [0, 0]
    assert world.player.get_prop("playlist-pos") == 0
    assert world.speaker.state == "STOPPED"


def test_load__does_not_start_playing(world):
    world.load()
    assert "play" not in world.speaker.sent()
    assert world.speaker.state == "STOPPED"


def test_load__tape_and_playlist_before_and_after(world):
    assert world.player.tape is None and world.player.playlist == []
    world.load()
    assert world.player.playlist == world.urls()
    assert world.player.tape.identifier == ID
    assert world.player.tape.venue() == world.tape.venue()


def test_load__break_is_not_queued_or_listed(make_tape):
    tape = three_tracks(make_tape)
    tape.insert_breaks({"long": [2]}, force=True)
    assert [t.title for t in tape.tracks()][2] == "Set Break"
    world = World(tape)
    world.load()
    listed = world.player.tape.tracks()
    assert len(listed) == len(world.player.playlist) == 3
    assert "Set Break" not in [t.title for t in listed]
    # The third song is track 4 of the tape (the break is 3), the number the screen shows for it
    assert [item["title"] for item in world.speaker.queue] == ["Track 1", "Track 2", "Track 4"]


def test_load__a_view_loads_the_tape_behind_it(loaded):
    loaded.player.insert_tape(loaded.player.tape)
    assert [item["uri"] for item in loaded.speaker.queue] == loaded.urls()
    assert loaded.player.tape.tracks() == loaded.tape.tracks()


def test_load__shuffle_error_is_only_logged(world, caplog):
    world.speaker.fail["play_mode"] = upnp_error("800")
    with caplog.at_level(logging.WARNING, logger="timemachine.sonos"):
        world.load()
    assert world.player.playlist == world.urls()
    assert "shuffle" in caplog.text and "192.168" not in caplog.text


def test_load__stop_error_is_ignored(world):
    world.speaker.fail["stop"] = upnp_error("701")
    world.load()
    assert world.player.playlist == world.urls()


def test_load__nothing_to_play_sends_nothing_and_keeps_the_show(loaded, make_tape):
    files = [derived("t1", "VBR MP3", "t1.flac")]
    other = make_tape(files, identifier="other.show")
    for track in other.tracks():
        for entry in track.files:
            entry["url"] = "file:///home/pi/" + entry["name"]
    with pytest.raises(sonos.NothingToPlay):
        loaded.player.insert_tape(other)
    assert loaded.speaker.calls == []
    assert loaded.player.playlist == loaded.urls()
    assert loaded.positions == []


def test_load__failure_working_out_urls_sends_nothing_and_keeps_the_show(loaded):
    class Broken:
        identifier = "broken"

        def tracks(self):
            raise RuntimeError(f"cannot read {ADDRESS}/x")

        def get_metadata(self):
            pass

    with pytest.raises(RuntimeError) as caught:
        loaded.player.insert_tape(Broken())
    assert "192.168" not in str(caught.value)
    assert loaded.speaker.calls == []
    assert loaded.player.tape.identifier == ID
    assert loaded.positions == []


def second_show(make_tape):
    return make_tape(sum([track_files(f"u{n}", label=None) for n in (1, 2)], []), identifier="second.show")


def test_load__failed_send_keeps_the_old_show_armed_at_0(playing, make_tape):
    playing.player.next()
    playing.positions.clear()
    playing.speaker.fail["add_to_queue"] = requests.ReadTimeout(f"read timed out {ADDRESS}")
    with pytest.raises(RuntimeError) as caught:
        playing.player.insert_tape(second_show(make_tape))
    assert "192.168" not in str(caught.value)
    assert playing.player.playlist == playing.urls()
    assert playing.player.get_prop("playlist-pos") == 0
    assert playing.positions == [0]


def test_load__failed_first_load_leaves_no_show(world, make_tape):
    world.speaker.fail["clear_queue"] = upnp_error("800")
    with pytest.raises(RuntimeError):
        world.load()
    assert world.player.tape is None and world.player.playlist == []
    assert world.player.get_prop("playlist-pos") is None
    assert world.positions == []


def test_load__failure_midway_then_play_loads_the_old_show_again(playing, make_tape):
    playing.speaker.fail["add_to_queue"] = upnp_error("800")
    with pytest.raises(RuntimeError):
        playing.player.insert_tape(second_show(make_tape))
    del playing.speaker.fail["add_to_queue"]
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert [item["uri"] for item in playing.speaker.queue] == playing.urls()
    assert playing.speaker.state == "PLAYING" and playing.speaker.track == 0


def test_load__retry_after_failure_works(world, make_tape):
    world.speaker.fail["clear_queue"] = upnp_error("800")
    with pytest.raises(RuntimeError):
        world.load()
    del world.speaker.fail["clear_queue"]
    world.load()
    assert world.player.playlist == world.urls()


def test_play(loaded):
    assert loaded.press(loaded.player.play) is not None
    assert loaded.speaker.state == "PLAYING" and loaded.speaker.track == 0
    name, args, _ = [call for call in loaded.speaker.calls if call[0] == "play_from_queue"][0]
    assert args == (0,)


def test_play__after_a_pause_resumes_without_reloading(playing):
    playing.player.pause()
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert playing.speaker.sent() == ["play"]
    assert playing.speaker.state == "PLAYING"


def test_play__with_no_show_does_nothing(world):
    world.player.play()
    assert world.speaker.sent() == []


def test_play__returns_without_waiting_for_sound(loaded):
    before = loaded.clock.now
    loaded.press(loaded.player.play, wait=True)
    assert loaded.clock.sleeps == []
    assert loaded.clock.now == before + GROUP_CACHE_SECONDS
    assert [name for name, _, _ in loaded.speaker.calls] == ["group", "get_current_track_info", "play_from_queue"]


def test_play__speaker_error_loads_the_show_again_once_at_the_current_slot(playing):
    playing.press(playing.player.next)
    playing.player.pause()
    playing.speaker.forget()
    playing.speaker.fail["play"] = upnp_error("701")
    playing.press(playing.player.play)
    sent = playing.speaker.sent()
    assert sent.count("clear_queue") == 1
    assert [item["uri"] for item in playing.speaker.queue] == playing.urls()
    assert playing.speaker.track == 1 and playing.speaker.state == "PLAYING"


def test_play__reload_is_tried_once_even_when_it_fails_too(playing):
    playing.player.pause()
    playing.speaker.forget()
    playing.speaker.fail["play"] = upnp_error("701")
    playing.speaker.fail["clear_queue"] = upnp_error("800")
    playing.press(playing.player.play)
    assert playing.speaker.sent().count("clear_queue") == 1


def test_play__armed_play_error_loads_again(loaded):
    loaded.speaker.fail["play_from_queue"] = upnp_error("402")
    loaded.press(loaded.player.play)
    assert loaded.speaker.sent().count("clear_queue") == 1


def test_pause(playing):
    playing.press(playing.player.pause)
    assert playing.speaker.sent() == ["pause"]
    assert playing.speaker.state == "PAUSED_PLAYBACK"


def test_pause__with_no_show_does_nothing(world):
    world.player.pause(wait=True)
    assert world.speaker.sent() == []


def test_stop_then_play_starts_at_track_1(playing):
    playing.press(playing.player.next)
    playing.press(playing.player.next)
    assert playing.speaker.track == 2
    playing.positions.clear()
    playing.press(playing.player.stop)
    assert playing.speaker.state == "STOPPED"
    assert playing.positions == [0]
    assert playing.player.get_prop("playlist-pos") == 0
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert playing.speaker.track == 0 and playing.speaker.state == "PLAYING"
    assert [(name, args) for name, args, _ in playing.speaker.calls if name == "play_from_queue"] == [("play_from_queue", (0,))]


def test_stop__with_no_show_does_nothing(world):
    world.player.stop()
    assert world.speaker.sent() == [] and world.positions == []


@pytest.mark.parametrize(
    "error",
    [requests.ReadTimeout(f"read timed out {ADDRESS}"), upnp_error("701")],
    ids=["time-out", "speaker error"],
)
def test_stop__a_failed_stop_still_arms_at_0_and_the_next_play_starts_track_1(playing, caplog, error):
    playing.press(playing.player.next)
    playing.speaker.forget()
    playing.positions.clear()
    playing.speaker.fail["stop"] = error
    with caplog.at_level(logging.ERROR, logger="timemachine.sonos"):
        playing.press(playing.player.stop)
    assert playing.speaker.sent() == ["stop"]
    assert playing.positions == [0]
    assert playing.player.get_prop("playlist-pos") == 0
    assert "Sonos stop failed" in caplog.text and "192.168" not in caplog.text
    del playing.speaker.fail["stop"]
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert playing.speaker.sent() == ["play_from_queue"]
    assert playing.speaker.calls[-1][1] == (0,)
    assert playing.speaker.track == 0 and playing.speaker.state == "PLAYING"


def test_stop__an_unreachable_room_still_arms_at_0_with_one_request(playing):
    playing.press(playing.player.next)
    playing.speaker.forget()
    playing.positions.clear()
    playing.speaker.unreachable = True
    playing.press(playing.player.stop)
    assert playing.speaker.requests == 1
    assert playing.positions == [0]
    playing.speaker.unreachable = False
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert playing.speaker.sent() == ["play_from_queue"]
    assert playing.speaker.calls[-1][1] == (0,)


def test_stop__reports_index_0_even_when_already_there(loaded):
    loaded.press(loaded.player.stop)
    assert loaded.positions == [0]


def test_next(playing):
    playing.press(playing.player.next)
    assert playing.speaker.sent() == ["seek"]
    assert playing.speaker.calls[-1][2] == {"position": None, "track": 1}
    assert playing.positions == [1]
    assert playing.player.get_prop("playlist-pos") == 1
    assert playing.speaker.state == "PLAYING"


def test_next__keeps_a_pause(playing):
    playing.player.pause()
    playing.speaker.forget()
    playing.press(playing.player.next)
    assert playing.speaker.sent() == ["seek"]
    assert playing.speaker.state == "PAUSED_PLAYBACK" and playing.speaker.track == 1


def test_next__on_the_last_track_does_nothing(playing):
    playing.press(playing.player.next)
    playing.press(playing.player.next)
    playing.speaker.forget()
    playing.positions.clear()
    playing.press(playing.player.next)
    assert playing.speaker.sent() == [] and playing.positions == []
    assert playing.player.get_prop("playlist-pos") == 2


def test_next__armed_only_moves_the_armed_slot(loaded):
    assert loaded.press(loaded.player.next) == 0
    assert loaded.speaker.calls == []
    assert loaded.positions == [1]
    loaded.press(loaded.player.play)
    assert loaded.speaker.track == 1


def test_next__blocking_argument_is_accepted(playing):
    playing.press(playing.player.next, blocking=True)
    assert playing.speaker.track == 1


def test_next__with_no_show_does_nothing(world):
    world.player.next()
    assert world.speaker.calls == []


def test_prev(playing):
    playing.press(playing.player.next)
    playing.positions.clear()
    playing.press(playing.player.prev)
    assert playing.speaker.calls[-1][2] == {"position": None, "track": 0}
    assert playing.positions == [0]
    assert playing.speaker.track == 0


def test_prev__on_the_first_track_does_nothing(playing):
    playing.press(playing.player.prev)
    assert playing.speaker.sent() == [] and playing.positions == []


def test_prev__armed_only_moves_the_armed_slot(loaded):
    loaded.player.next()
    loaded.speaker.forget()
    assert loaded.press(loaded.player.prev) == 0
    assert loaded.player.get_prop("playlist-pos") == 0


def test_prev__with_no_show_does_nothing(world):
    world.player.prev()
    assert world.speaker.calls == []


@pytest.mark.parametrize("command", ["next", "prev", "fseek"])
def test_buttons__after_the_end_do_nothing(playing, command):
    reach_end(playing)
    clear_reports(playing)
    playing.press(getattr(playing.player, command))
    assert playing.speaker.calls == []


def test_seek_back_stops_at_track_start(playing):
    playing.speaker.position = 10
    playing.press(playing.player.fseek, -15)
    assert playing.speaker.calls[-1][2] == {"position": "0:00:00", "track": None}
    assert playing.speaker.track == 0 and playing.player.get_prop("playlist-pos") == 0


def test_seek_past_end_goes_to_next_track(playing):
    playing.speaker.position = 230
    playing.press(playing.player.fseek, 30)
    assert playing.speaker.calls[-1][2] == {"position": None, "track": 1}
    assert playing.positions == [1]


def test_seek_past_end__on_the_last_track_does_nothing(playing):
    playing.press(playing.player.next)
    playing.press(playing.player.next)
    playing.speaker.position = 235
    playing.speaker.forget()
    playing.positions.clear()
    playing.press(playing.player.fseek, 30)
    assert playing.speaker.sent() == [] and playing.positions == []


def test_seek__forward_within_the_track_sets_the_position(playing):
    playing.speaker.position = 83
    playing.press(playing.player.fseek, 30)
    assert playing.speaker.calls[-1][2] == {"position": "0:01:53", "track": None}


def test_seek__position_over_an_hour_is_written_in_full(playing):
    playing.speaker.duration = 7200
    playing.speaker.position = 3590
    playing.press(playing.player.fseek, 30)
    assert playing.speaker.calls[-1][2]["position"] == "1:00:20"


def test_seek__unreadable_position_sends_no_seek(playing):
    playing.speaker.position = 5
    playing.speaker.get_current_track_info = lambda: {"uri": playing.urls()[0], "playlist_position": "1", "position": "NOT_IMPLEMENTED", "duration": "0:04:00"}
    playing.press(playing.player.fseek, 30)
    assert playing.speaker.sent() == []


def test_seek__unreadable_length_means_no_upper_limit(playing):
    playing.speaker.get_current_track_info = lambda: {"uri": playing.urls()[0], "playlist_position": "1", "position": "0:03:55", "duration": "NOT_IMPLEMENTED"}
    playing.press(playing.player.fseek, 30)
    assert playing.speaker.calls[-1][2] == {"position": "0:04:25", "track": None}


@pytest.mark.parametrize("setup", ["no_show", "armed"])
def test_seek__sends_nothing_with_no_show_or_when_armed(world, setup):
    if setup == "armed":
        world.load()
        world.speaker.forget()
    world.press(world.player.fseek, 30)
    assert world.speaker.calls == []


def test_seek__lasts_at_least_sleeptime_including_network_time(playing):
    playing.speaker.latency = 0.5
    playing.clock.now += GROUP_CACHE_SECONDS
    start = playing.clock.now
    playing.player.fseek(30)
    assert playing.clock.now - start >= 2.0
    assert playing.clock.sleeps == [pytest.approx(0.5)]


def test_seek__no_extra_sleep_when_the_network_took_longer(playing):
    playing.speaker.latency = 1.5
    playing.press(playing.player.fseek, 30)
    assert playing.clock.sleeps == []


@pytest.mark.parametrize("setup", ["no_show", "armed"])
def test_seek__sleeps_the_full_time_when_it_sends_nothing(world, setup):
    if setup == "armed":
        world.load()
    world.player.fseek(30)
    assert world.clock.sleeps == [2]


def test_seek__sleeptime_is_adjustable(playing):
    playing.press(playing.player.fseek, 30, sleeptime=0.5)
    assert playing.clock.sleeps == [0.5]


def test_volume_write_not_sent(loaded):
    loaded.player._set_property("volume", 80)
    loaded.player._set_property("volume", 0)
    loaded.player.set_audio_device("pulse")
    loaded.player.set_audio_device()
    assert loaded.speaker.calls == [] and loaded.speaker.volume_writes == []
    assert loaded.player.get_prop("volume") == 35


def test_volume__is_read_from_the_room_not_its_group(make_tape):
    clock = FakeClock()
    leader = Speaker(clock, "Living room")
    leader.volume_level = 90
    room = Speaker(clock, "Kitchen")
    room.leader = leader
    player = sonos.SonosPlayer(room, clock=clock, sleep=clock.sleep, start_poller=False)
    assert player.get_prop("volume") == 35
    assert leader.calls == []


def test_volume__is_100_when_it_cannot_be_read():
    clock = FakeClock()
    speaker = Speaker(clock)
    speaker.unreachable = True
    player = sonos.SonosPlayer(speaker, clock=clock, sleep=clock.sleep, start_poller=False)
    assert player.get_prop("volume") == 100.0


def test_volume__a_failed_read_keeps_the_last_value():
    clock = FakeClock()
    speaker = Speaker(clock)
    player = sonos.SonosPlayer(speaker, clock=clock, sleep=clock.sleep, start_poller=False)
    speaker.volume_level = 60
    player._read_volume()
    speaker.fail["volume"] = RuntimeError("down")
    player._read_volume()
    assert player.get_prop("volume") == 60


def test_interface__properties_without_network(loaded):
    player = loaded.player
    assert player.get_prop("audio-device") == "null"
    assert player._get_property("audio-device") == "null"
    assert player.get_prop("pause") is None and player.get_prop("anything") is None
    assert player._get_property("playlist-pos") == 0
    assert loaded.speaker.calls == []


def test_interface__before_a_load(world):
    assert world.player.get_prop("playlist-pos") is None
    assert world.player.get_prop("volume") == 35
    assert world.player.room_name == "Kitchen"


def test_interface__do_nothing_members_return_none_at_once(loaded):
    player = loaded.player
    assert player.wait_for_property("audio-device", lambda value: value == "null") is None
    assert player.wait_for_property("volume") is None
    assert player._set_property("pause", True) is None
    assert player.set_audio_device("pulse") is None
    assert loaded.speaker.calls == []


def test_interface__decorators_return_the_function_and_do_not_call_it(world):
    seen = []

    def f(name, value):
        seen.append((name, value))

    assert world.player.property_observer("playlist-pos")(f) is f
    assert world.player.property_observer("volume")(f) is f
    assert world.player.event_callback("file-loaded", "end-file")(f) is f
    assert world.player.play_state_observer(f) is f
    assert seen == []


def test_interface__only_playlist_pos_is_reported(world):
    seen = []
    world.player.property_observer("volume")(lambda name, value: seen.append(("volume", value)))
    world.player.property_observer("playlist-pos")(lambda name, value: seen.append((name, value)))
    world.load()
    assert seen == [("playlist-pos", 0)]


def test_interface__members_livemusic_calls_exist_with_compatible_arguments(loaded):
    player = loaded.player
    player.play(wait=False)
    player.pause(wait=True)
    player.next(blocking=False)
    player.prev()
    player.stop()
    player.fseek(-15)
    player.fseek(jumpsize=30, sleeptime=2)
    player.insert_tape(player.tape)
    assert player.tape is not None and isinstance(player.playlist, list)


def test_close__sends_nothing(loaded):
    loaded.player.close()
    assert loaded.speaker.calls == []


def test_close__sends_nothing_with_the_poller_running(make_tape):
    speaker = Speaker(FakeClock())
    player = sonos.SonosPlayer(speaker, fetch=Headers(), poll_interval=30)
    player.insert_tape(three_tracks(make_tape))
    thread = player._poller
    speaker.forget()
    player.close()
    thread.join(1)
    assert not thread.is_alive()
    assert speaker.calls == []


def test_request_budget__each_press_costs_the_documented_requests(playing):
    p = playing.player
    assert playing.press(p.pause) == 3
    assert playing.press(p.play) == 3
    assert playing.press(p.next) == 3
    assert playing.press(p.prev) == 3
    assert playing.press(p.fseek, 5) == 3
    assert playing.press(p.stop) == 3
    assert playing.press(p.play) == 5


def test_request_budget__a_reload_costs_a_load_on_top(playing):
    playing.speaker.takeover()
    cost = playing.press(playing.player.play)
    # group, track read, the load (stop, clear, three adds, choose the queue, play mode), then start.
    assert cost == 1 + 1 + (1 + 1 + 3 + 3 + 1) + 3


def test_request_budget__a_command_just_after_another_skips_the_read(loaded):
    loaded.player.play()
    loaded.speaker.forget()
    loaded.player.pause()
    assert loaded.speaker.requests == 1
    assert loaded.speaker.sent() == ["pause"]


def test_timeout__unreachable_room_press_makes_one_request_and_gives_up(playing, caplog):
    playing.clock.now += 2
    playing.speaker.unreachable = True
    with caplog.at_level(logging.DEBUG, logger="timemachine.sonos"):
        playing.player.pause()
    assert playing.speaker.requests == 1
    assert playing.speaker.sent() == []
    assert "192.168" not in caplog.text


@pytest.mark.parametrize("command", ["play", "pause", "stop", "next", "prev", "fseek"])
def test_timeout__no_press_on_an_unreachable_room_reloads_or_retries(playing, command):
    playing.clock.now += 2
    playing.speaker.unreachable = True
    getattr(playing.player, command)()
    assert playing.speaker.requests == 1
    assert "clear_queue" not in playing.speaker.sent()


def test_timeout__group_lookup_timing_out_is_one_request(playing):
    playing.clock.now += 10
    playing.speaker.unreachable = True
    playing.player.pause()
    assert playing.speaker.requests == 1
    assert playing.speaker.calls[0][0] == "group"


def test_timeout__loading_gives_up_after_two_requests(world):
    world.load()
    world.speaker.forget()
    world.clock.now += 2
    world.speaker.fail["stop"] = requests.ReadTimeout(f"read timed out {ADDRESS}")
    world.speaker.fail["clear_queue"] = requests.ReadTimeout(f"read timed out {ADDRESS}")
    with pytest.raises(RuntimeError) as caught:
        world.load()
    assert world.speaker.requests == 2
    assert "add_to_queue" not in world.speaker.sent()
    assert "192.168" not in str(caught.value)


def test_timeout__is_not_a_speaker_error_so_play_does_not_reload(playing):
    playing.player.pause()
    playing.clock.now += 2
    playing.speaker.forget()
    playing.speaker.fail["play"] = requests.ReadTimeout("read timed out")
    playing.player.play()
    assert playing.speaker.sent() == ["play"]


def test_timeout__a_press_after_a_failed_load_reloads_with_two_requests_when_unreachable(playing, make_tape):
    playing.speaker.fail["clear_queue"] = requests.ReadTimeout("read timed out")
    with pytest.raises(RuntimeError):
        playing.player.insert_tape(second_show(make_tape))
    playing.speaker.forget()
    playing.clock.now += 2
    playing.speaker.fail["stop"] = requests.ReadTimeout("read timed out")
    playing.player.play()
    assert playing.speaker.requests == 2


def test_takeover__pause_next_prev_and_fseek_send_nothing(playing):
    playing.speaker.takeover()
    playing.positions.clear()
    for command, args in [("pause", ()), ("next", ()), ("prev", ()), ("fseek", (30,))]:
        playing.press(getattr(playing.player, command), *args)
    assert playing.speaker.sent() == []
    assert playing.positions == []
    assert playing.speaker.foreign is not None


def test_takeover__stop_sends_nothing_arms_at_0_and_marks_reload(playing):
    playing.press(playing.player.next)
    playing.speaker.takeover()
    playing.speaker.forget()
    playing.positions.clear()
    playing.press(playing.player.stop)
    assert playing.speaker.sent() == []
    assert playing.positions == [0]
    assert playing.player.get_prop("playlist-pos") == 0
    playing.press(playing.player.play)
    assert [item["uri"] for item in playing.speaker.queue] == playing.urls()
    assert playing.speaker.track == 0 and playing.speaker.state == "PLAYING"


def test_takeover__play_loads_the_show_again_at_its_last_slot(playing):
    playing.press(playing.player.next)
    playing.speaker.takeover()
    playing.press(playing.player.play)
    assert [item["uri"] for item in playing.speaker.queue] == playing.urls()
    assert playing.speaker.track == 1 and playing.speaker.state == "PLAYING"
    assert playing.speaker.foreign is None


def test_takeover__play_without_waiting_sends_nothing(playing):
    playing.speaker.takeover()
    playing.press(playing.player.play, wait=False)
    assert playing.speaker.sent() == []


def test_takeover__play_without_waiting_does_not_reload_a_failed_show(playing, make_tape):
    playing.speaker.fail["add_to_queue"] = upnp_error("800")
    with pytest.raises(RuntimeError):
        playing.player.insert_tape(second_show(make_tape))
    del playing.speaker.fail["add_to_queue"]
    playing.speaker.forget()
    playing.press(playing.player.play, wait=False)
    assert playing.speaker.sent() == []


def test_takeover__the_room_coming_back_to_the_show_works_again(playing):
    playing.speaker.takeover()
    playing.press(playing.player.pause)
    assert playing.speaker.sent() == []
    playing.speaker.foreign = None
    playing.press(playing.player.pause)
    assert playing.speaker.sent() == ["pause"]


def stop_during_takeover_then_return(world):
    """Stop while another source plays, then the room is back on this show at its second track."""
    world.speaker.takeover()
    world.press(world.player.stop)
    world.speaker.foreign = None
    world.speaker.track = 1
    world.speaker.forget()


# Scenario: the Sonos app takes the room, Stop is pressed on the box (nothing is sent, the queue is
# marked as not this show's), then the app returns to this show and two polls see it playing.
#
#   Button        Player          Poller          Speaker
#   Stop    ----> arm at 0, mark reload
#                                 poll PLAYING -> track 2 (once)
#                                 poll PLAYING -> track 2 (twice) -> un-armed, mark cleared
#   Button  ----> command sent to the speaker
@pytest.mark.parametrize(
    "command, args, sent",
    [("pause", (), ["pause"]), ("next", (), ["seek"]), ("prev", (), ["seek"]), ("fseek", (30,), ["seek"])],
)
def test_takeover__after_stop_and_a_return_two_playing_polls_let_the_buttons_work(playing, command, args, sent):
    stop_during_takeover_then_return(playing)
    poll(playing, "PLAYING", times=2)
    assert playing.player.get_prop("playlist-pos") == 1
    playing.speaker.forget()
    playing.press(getattr(playing.player, command), *args)
    assert playing.speaker.sent() == sent


def test_takeover__after_stop_and_a_return_play_after_a_pause_resumes_without_reloading(playing):
    stop_during_takeover_then_return(playing)
    poll(playing, "PLAYING", times=2)
    playing.press(playing.player.pause)
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert playing.speaker.sent() == ["play"]


def test_takeover__after_stop_and_a_return_one_playing_poll_is_not_enough(playing):
    stop_during_takeover_then_return(playing)
    poll(playing, "PLAYING")
    playing.press(playing.player.pause)
    assert playing.speaker.sent() == []


def test_takeover__after_stop_and_a_return_paused_polls_leave_play_to_reload(playing):
    stop_during_takeover_then_return(playing)
    playing.speaker.state = "PAUSED_PLAYBACK"
    poll(playing, times=2)
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert "clear_queue" in playing.speaker.sent()
    assert playing.speaker.track == 0 and playing.speaker.state == "PLAYING"


def test_takeover__armed_play_loads_again_when_the_room_plays_something_else(loaded):
    loaded.speaker.takeover()
    loaded.press(loaded.player.play)
    assert loaded.speaker.track == 0 and loaded.speaker.foreign is None
    assert "clear_queue" in loaded.speaker.sent()


def test_takeover__no_address_counts_as_this_show(playing):
    playing.speaker.no_uri = True
    playing.press(playing.player.pause)
    assert playing.speaker.sent() == ["pause"]


def test_takeover__host_and_encoding_do_not_matter(make_tape):
    tape = make_tape(sum([track_files(f"t {n}", label=None) for n in (1, 2)], []))
    world = World(tape)
    world.speaker.reported = lambda uri: urllib.parse.unquote(uri).replace("https://archive.org", "http://10.0.0.9:8080")
    world.load()
    world.press(world.player.play)
    world.speaker.forget()
    world.press(world.player.pause)
    assert world.speaker.sent() == ["pause"]


def test_takeover__slot_follows_the_reported_queue_number(playing):
    playing.speaker.track = 1
    playing.press(playing.player.next)
    assert playing.speaker.calls[-1][2]["track"] == 2


def test_takeover__slot_is_found_by_name_when_the_number_does_not_match(playing):
    playing.speaker.reported = lambda uri: playing.urls()[1]
    playing.press(playing.player.next)
    assert playing.speaker.calls[-1][2]["track"] == 2


def test_coordinator__commands_go_to_the_coordinator_of_the_group(world):
    leader = Speaker(world.clock, "Living room")
    world.speaker.leader = leader
    world.load()
    assert [item["uri"] for item in leader.queue] == world.urls()
    assert world.speaker.queue == []
    assert world.speaker.sent() == []


def test_coordinator__is_looked_up_for_every_press(playing):
    leader = Speaker(playing.clock, "Living room")
    leader.queue = list(playing.speaker.queue)
    playing.speaker.leader = leader
    playing.press(playing.player.pause)
    assert leader.sent() == ["pause"]
    playing.speaker.leader = playing.speaker
    playing.speaker.forget()
    playing.press(playing.player.pause)
    assert playing.speaker.sent() == ["pause"]


def test_coordinator__a_room_with_no_group_is_its_own_coordinator(playing):
    playing.speaker.group_gone = True
    playing.press(playing.player.pause)
    assert playing.speaker.sent() == ["pause"]


def test_coordinator__a_failed_lookup_uses_the_last_known_one(world):
    leader = Speaker(world.clock, "Living room")
    world.speaker.leader = leader
    world.load()
    world.clock.now += 10
    world.speaker.fail["group"] = RuntimeError("zone topology unreadable")
    world.press(world.player.play)
    assert "play_from_queue" in leader.sent()
    assert world.speaker.sent() == []


@pytest.mark.parametrize("command", ["play", "pause", "stop", "next", "prev", "fseek"])
def test_commands__never_raise_whatever_the_speaker_does(playing, command):
    for name in ("stop", "pause", "play", "seek", "clear_queue", "add_to_queue", "play_from_queue", "get_current_track_info"):
        playing.speaker.fail[name] = upnp_error("800")
    getattr(playing.player, command)()
    playing.speaker.unreachable = True
    getattr(playing.player, command)()


def test_logs__commands_name_files_and_codes_only(playing, caplog):
    for name in ("pause", "play", "get_current_track_info"):
        playing.speaker.fail[name] = upnp_error("800")
    with caplog.at_level(logging.DEBUG):
        playing.press(playing.player.pause)
        playing.press(playing.player.play)
    assert "800" in caplog.text
    assert "192.168" not in caplog.text and "archive.org" not in caplog.text


def test_locking__a_command_holds_the_lock_and_the_bookkeeping_shows_it(loaded):
    speaker = loaded.speaker
    release = threading.Event()
    speaker.hold["pause"] = release
    loaded.clock.now += 5
    worker = threading.Thread(target=loaded.player.pause)
    worker.start()
    try:
        assert speaker.held.wait(2)
        assert loaded.player._commands_seen()[0] == 1
        assert not loaded.player._lock.acquire(blocking=False)
    finally:
        release.set()
        worker.join(2)
    assert loaded.player._lock.acquire(blocking=False)
    loaded.player._lock.release()
    running, started, last_end = loaded.player._commands_seen()
    assert running == 0 and started == 2 and last_end == loaded.clock.now


def test_locking__observers_run_with_no_lock_held(world):
    owned = []
    world.player.property_observer("playlist-pos")(lambda name, value: owned.append(world.player._lock._is_owned()))
    world.load()
    world.player.next()
    world.press(world.player.stop)
    world.press(world.player.play)
    world.press(world.player.next)
    world.speaker.takeover()
    world.press(world.player.play)
    assert len(owned) >= 4 and not any(owned)


def test_locking__a_failing_observer_does_not_break_the_command(world, caplog):
    def broken(name, value):
        raise ValueError("observer bug")

    world.player.property_observer("playlist-pos")(broken)
    with caplog.at_level(logging.ERROR):
        world.load()
    assert world.player.playlist == world.urls()
    assert "observer failed" in caplog.text


@pytest.fixture
def screen_state(world, archive, encoders):
    y, m, d = encoders
    y.steps = 1969 - min(archive.year_list())
    m.steps, d.steps = 3, 5
    reader = controls.date_knob_reader(y, m, d, archive)
    return controls.state(reader, world.player)


def test_state_get_current__before_a_load(screen_state):
    current = screen_state.get_current()
    assert current["TAPE_ID"] == "" and current["TRACK_TITLE"] == ""
    assert current["VOLUME"] == 35


def test_state_get_current__break_does_not_shift_the_titles(make_tape, archive, encoders):
    tape = three_tracks(make_tape)
    tape.insert_breaks({"long": [2]}, force=True)
    world = World(tape)
    y, m, d = encoders
    y.steps = 1969 - min(archive.year_list())
    m.steps, d.steps = 3, 5
    state = controls.state(controls.date_knob_reader(y, m, d, archive), world.player)
    titles = [t.title for t in tape.tracks() if t.title != "Set Break"]
    assert len(titles) == 3
    world.load()
    first = state.get_current()
    assert (first["TRACK_NUM"], first["TRACK_TITLE"], first["NEXT_TRACK_TITLE"]) == (0, titles[0], titles[1])
    assert first["TAPE_ID"] == ID
    world.press(world.player.play)
    world.press(world.player.next)
    second = state.get_current()
    assert (second["TRACK_NUM"], second["TRACK_TITLE"], second["NEXT_TRACK_TITLE"]) == (1, titles[1], titles[2])
    world.press(world.player.next)
    last = state.get_current()
    assert (last["TRACK_NUM"], last["TRACK_TITLE"], last["NEXT_TRACK_TITLE"]) == (2, titles[2], "")


def test_state_get_current__after_the_end(screen_state, world):
    world.load()
    world.press(world.player.play)
    reach_end(world)
    current = screen_state.get_current()
    assert current["TRACK_NUM"] is None
    assert current["TAPE_ID"] == ID and current["TRACK_TITLE"] == ""


# The poller. Each test drives poll_once() directly; the room is set up as it would answer.


@pytest.fixture
def armed(loaded):
    return loaded


@pytest.fixture
def ended(playing):
    reach_end(playing)
    clear_reports(playing)
    return playing


@pytest.fixture(params=["playing", "armed", "ended"])
def column(request):
    """The same table row, tried before playing, before a load or stop, and after the end."""
    return request.getfixturevalue(request.param)


def place(world):
    player = world.player
    return player._slot, player._armed, player._ended, player.get_prop("playlist-pos")


def test_poll_reports_index_from_0(playing):
    poll(playing, "PLAYING", track=1)
    assert playing.positions == [1]
    poll(playing, "PLAYING", track=0)
    assert playing.positions == [1, 0]
    assert playing.player.get_prop("playlist-pos") == 0


def test_poll__reports_each_change_once(playing):
    poll(playing, "PLAYING", track=1, times=4)
    assert playing.positions == [1]


def test_poll_reports_none_at_end(playing):
    poll(playing, "PLAYING", track=2)
    playing.positions.clear()
    poll(playing, "STOPPED", times=2)
    assert playing.positions == [None]
    assert playing.plays == []
    assert playing.player.get_prop("playlist-pos") is None
    poll(playing, "STOPPED", times=3)
    assert playing.positions == [None]


def test_poll__after_the_end_the_player_is_armed_at_track_1(playing):
    reach_end(playing)
    assert (playing.player._slot, playing.player._armed, playing.player._ended) == (0, True, True)
    playing.speaker.forget()
    playing.press(playing.player.play)
    assert playing.speaker.sent() == ["play_from_queue"]
    assert playing.speaker.calls[-1][1] == (0,)
    assert playing.player.get_prop("playlist-pos") == 0


def test_poll__reads_the_transport_state_and_the_current_track(playing):
    poll(playing)
    names = [name for name, _, _ in playing.speaker.calls]
    assert "get_current_transport_info" in names and "get_current_track_info" in names
    assert playing.speaker.sent() == []


def test_poll__with_no_show_asks_the_room_nothing(world):
    world.player.poll_once()
    assert world.speaker.calls == []


def test_poll__goes_to_the_coordinator_of_the_group(playing):
    den = Speaker(playing.clock, name="Den")
    den.state = "PAUSED_PLAYBACK"
    playing.speaker.leader = den
    playing.clock.now += 6
    poll(playing, times=2)
    assert "get_current_transport_info" in [name for name, _, _ in den.calls]
    assert "get_current_transport_info" not in [name for name, _, _ in playing.speaker.calls]
    assert playing.plays == [False]


# Row 1 of the table: another source in the room.


@pytest.mark.parametrize("kind", ["takeover playing", "takeover starting", "takeover paused", "playing without address"])
def test_poll__row_other_source_changes_and_reports_nothing(column, kind):
    before = place(column)
    if kind == "playing without address":
        column.speaker.no_uri = True
        column.speaker.state = "PLAYING"
    else:
        column.speaker.takeover()
        column.speaker.state = {
            "takeover playing": "PLAYING",
            "takeover starting": "TRANSITIONING",
            "takeover paused": "PAUSED_PLAYBACK",
        }[kind]
    poll(column, times=4)
    assert place(column) == before
    assert column.positions == [] and column.plays == []


# Row 2: TRANSITIONING.


def test_poll__row_starting_takes_the_slot_when_playing(playing):
    poll(playing, "TRANSITIONING", track=1)
    assert playing.positions == [1] and playing.plays == []


@pytest.mark.parametrize("world_name", ["armed", "ended"])
def test_poll__row_starting_does_nothing_when_armed_or_ended(request, world_name):
    world = request.getfixturevalue(world_name)
    before = place(world)
    poll(world, "TRANSITIONING", track=1, times=3)
    assert place(world) == before
    assert world.positions == [] and world.plays == []


# Row 3: PLAYING.


def test_poll__row_playing_takes_the_slot_now_and_reports_playing_the_second_time(playing):
    poll(playing, "PLAYING", track=1)
    assert playing.positions == [1] and playing.plays == []
    poll(playing, "PLAYING")
    assert playing.plays == [True]
    poll(playing, "PLAYING", times=2)
    assert playing.plays == [True, True, True]
    assert playing.positions == [1]


def test_poll__row_playing_when_armed_waits_for_a_second_poll_then_unarms(armed):
    poll(armed, "PLAYING", track=1)
    assert (armed.player._armed, armed.player._slot) == (True, 0)
    assert armed.positions == [] and armed.plays == []
    poll(armed, "PLAYING")
    assert (armed.player._armed, armed.player._slot) == (False, 1)
    assert armed.positions == [1] and armed.plays == [True]
    poll(armed, "PLAYING")
    assert armed.plays == [True, True]


def test_poll__row_playing_after_the_end_resumes_where_the_room_is(ended):
    poll(ended, "PLAYING", track=1)
    assert ended.player.get_prop("playlist-pos") is None
    assert ended.positions == [] and ended.plays == []
    poll(ended, "PLAYING")
    assert (ended.player._armed, ended.player._ended, ended.player._slot) == (False, False, 1)
    assert ended.positions == [1] and ended.plays == [True]
    assert ended.player.get_prop("playlist-pos") == 1


# Row 4: PAUSED_PLAYBACK.


def test_poll__row_paused_takes_the_slot_now_and_reports_not_playing_the_second_time(playing):
    poll(playing, "PAUSED_PLAYBACK", track=1)
    assert playing.positions == [1] and playing.plays == []
    poll(playing, "PAUSED_PLAYBACK")
    assert playing.plays == [False]
    poll(playing, "PAUSED_PLAYBACK")
    assert playing.plays == [False, False]
    assert playing.positions == [1]


@pytest.mark.parametrize("world_name", ["armed", "ended"])
def test_poll__row_paused_when_armed_or_ended_reports_not_playing_the_second_time(request, world_name):
    world = request.getfixturevalue(world_name)
    before = place(world)
    poll(world, "PAUSED_PLAYBACK", track=1)
    assert world.plays == []
    poll(world, "PAUSED_PLAYBACK")
    assert world.plays == [False]
    poll(world, "PAUSED_PLAYBACK")
    assert world.plays == [False, False]
    assert place(world) == before and world.positions == []


# Row 5: STOPPED or anything else, once.


@pytest.mark.parametrize("state", ["STOPPED", "NO_MEDIA_PRESENT", "", None])
def test_poll__row_stopped_once_does_nothing(column, state):
    before = place(column)
    column.speaker.state = state
    column.speaker.track = 1
    poll(column)
    assert place(column) == before
    assert column.positions == [] and column.plays == []


def test_poll__a_one_poll_stop_between_tracks_is_not_the_end(playing):
    poll(playing, "PLAYING", track=1, times=2)
    poll(playing, "STOPPED")
    poll(playing, "PLAYING", track=2, times=2)
    assert playing.positions == [1, 2]
    assert playing.plays == [True, True]
    poll(playing, "STOPPED")
    poll(playing, "PLAYING", times=2)
    assert playing.player.get_prop("playlist-pos") == 2
    assert playing.positions == [1, 2]


def test_poll__a_one_poll_stop_with_a_starting_poll_between_is_not_the_end(playing):
    poll(playing, "PLAYING", track=2)
    poll(playing, "STOPPED")
    poll(playing, "TRANSITIONING")
    poll(playing, "STOPPED")
    assert playing.player.get_prop("playlist-pos") == 2 and playing.plays == []


# Row 6: the same, twice.


def test_poll__row_stopped_twice_on_the_last_track_after_playing_is_the_end(playing):
    poll(playing, "PLAYING", track=2)
    poll(playing, "STOPPED")
    assert playing.positions == [2]
    poll(playing, "STOPPED")
    assert playing.positions == [2, None]
    assert playing.plays == []
    assert playing.player._armed and playing.player._ended


def test_poll__row_stopped_twice_on_the_last_track_after_starting_is_the_end(playing):
    poll(playing, "TRANSITIONING", track=2)
    poll(playing, "STOPPED", times=2)
    assert playing.positions == [2, None]
    assert playing.plays == []


def test_poll__row_stopped_twice_before_the_last_track_reports_not_playing(playing):
    poll(playing, "PLAYING", track=1, times=2)
    playing.plays.clear()
    poll(playing, "STOPPED", times=2)
    assert playing.plays == [False]
    assert playing.player.get_prop("playlist-pos") == 1
    poll(playing, "STOPPED")
    assert playing.plays == [False, False]


def test_poll__stopped_never_moves_the_slot(playing):
    poll(playing, "PLAYING", track=1)
    poll(playing, "STOPPED", track=0, times=3)
    assert playing.player._slot == 1 and playing.positions == [1]


def test_poll__a_show_paused_on_its_last_track_that_later_reads_stopped_has_not_ended(playing):
    poll(playing, "PAUSED_PLAYBACK", track=2, times=3)
    assert playing.plays == [False, False]
    poll(playing, "STOPPED", times=2)
    assert playing.player.get_prop("playlist-pos") == 2
    assert playing.plays == [False, False, False]
    assert not playing.player._ended and playing.positions == [2]


def test_poll__paused_once_before_the_stops_is_not_playing_either(playing):
    poll(playing, "PAUSED_PLAYBACK", track=2)
    poll(playing, "STOPPED", times=2)
    assert playing.player.get_prop("playlist-pos") == 2
    assert playing.plays == [False]


def test_poll__stops_after_a_takeover_are_not_the_end(playing):
    poll(playing, "PLAYING", track=2)
    playing.speaker.takeover()
    poll(playing)
    playing.speaker.foreign = None
    poll(playing, "STOPPED", times=2)
    assert playing.player.get_prop("playlist-pos") == 2
    assert playing.plays == [False]


def test_poll__a_stop_is_the_end_only_while_the_show_has_a_last_track_in_the_queue(make_tape):
    world = World(make_tape(track_files("only", label=None)))
    world.load()
    world.press(world.player.play)
    poll(world, "PLAYING", track=0)
    poll(world, "STOPPED", times=2)
    assert world.positions[-1] is None


@pytest.mark.parametrize("world_name", ["armed", "ended"])
def test_poll__row_stopped_twice_when_armed_or_ended_reports_not_playing(request, world_name):
    world = request.getfixturevalue(world_name)
    before = place(world)
    poll(world, "STOPPED", times=2)
    assert world.plays == [False]
    poll(world, "STOPPED")
    assert world.plays == [False, False]
    assert place(world) == before and world.positions == []


# What wipes the memory of agreeing polls.


@pytest.mark.parametrize("breaker", ["command", "takeover", "starting", "failed poll", "just after a command"])
def test_poll__memory_of_agreeing_polls_is_wiped(playing, breaker):
    speaker = playing.speaker
    poll(playing, "PAUSED_PLAYBACK")
    if breaker == "command":
        playing.press(playing.player.pause)
    elif breaker == "takeover":
        speaker.takeover()
        speaker.state = "PAUSED_PLAYBACK"
        poll(playing)
        speaker.foreign = None
    elif breaker == "starting":
        poll(playing, "TRANSITIONING")
    elif breaker == "failed poll":
        speaker.unreachable = True
        poll(playing)
        speaker.unreachable = False
    else:
        playing.press(playing.player.pause)
        playing.clock.now += 0.5
        playing.player.poll_once()
    poll(playing, "PAUSED_PLAYBACK")
    assert playing.plays == []
    poll(playing, "PAUSED_PLAYBACK")
    assert playing.plays == [False]


def test_poll__the_end_needs_the_poll_before_the_two_after_a_command(playing):
    poll(playing, "PLAYING", track=2)
    playing.press(playing.player.pause)
    playing.speaker.state = "PLAYING"
    poll(playing, "STOPPED", times=2)
    assert playing.player.get_prop("playlist-pos") == 2
    assert playing.plays == [False]


# Polls that are thrown away.


def test_poll__just_after_a_command_is_thrown_away(playing):
    playing.press(playing.player.next)
    playing.positions.clear()
    playing.speaker.track = 2
    playing.clock.now += 0.9
    playing.player.poll_once()
    assert playing.positions == [] and playing.player._slot == 1
    playing.clock.now += 1.0
    playing.player.poll_once()
    assert playing.positions == [2]


def test_poll__during_a_command_is_thrown_away(playing):
    release = threading.Event()
    playing.speaker.hold["pause"] = release
    worker = threading.Thread(target=playing.player.pause)
    playing.clock.now += 5
    worker.start()
    try:
        assert playing.speaker.held.wait(2)
        playing.speaker.track = 2
        playing.clock.now += 5
        playing.player.poll_once()
        assert playing.positions == [] and playing.player._slot == 0
    finally:
        release.set()
        worker.join(2)
    assert not worker.is_alive()


def test_poll__held_open_while_a_command_runs_never_delays_it_and_is_thrown_away(playing):
    release = threading.Event()
    playing.speaker.hold["get_current_transport_info"] = release
    playing.speaker.track = 2
    playing.clock.now += 5
    poller = threading.Thread(target=playing.player.poll_once)
    poller.start()
    try:
        assert playing.speaker.held.wait(2)
        finished = threading.Event()

        def press():
            playing.player.pause()
            finished.set()

        threading.Thread(target=press, daemon=True).start()
        assert finished.wait(1)
    finally:
        release.set()
        poller.join(2)
    assert not poller.is_alive()
    assert playing.positions == [] and playing.plays == []
    assert playing.player._slot == 0


def test_poll__a_command_starting_after_the_check_waits_for_the_write(playing):
    player = playing.player
    playing.speaker.track = 1
    command = threading.Thread(target=player.stop)
    real_apply = player._apply
    seen = {}

    def apply(*args):
        command.start()
        command.join(0.2)
        seen["waiting"] = command.is_alive()
        return real_apply(*args)

    player._apply = apply
    poll(playing)
    command.join(2)
    assert seen["waiting"] and not command.is_alive()
    # The poll wrote first, the command second, and the command's state is the one that stays.
    assert playing.positions == [1, 0]
    assert (player._slot, player._armed) == (0, True)


def test_poll__events_reach_observers_in_the_order_the_state_changed(playing):
    entered, release = threading.Event(), threading.Event()
    seen = []

    def watcher(name, value):
        seen.append(value)
        if len(seen) == 1:
            entered.set()
            release.wait(2)

    playing.player.property_observer("playlist-pos")(watcher)
    playing.speaker.track = 1
    playing.clock.now += 5
    poller = threading.Thread(target=playing.player.poll_once)
    poller.start()
    try:
        assert entered.wait(2)
        # The poller is inside an observer; the command neither waits for it nor is lost.
        assert playing.player._lock.acquire(blocking=False)
        playing.player._lock.release()
        playing.clock.now += 5
        playing.player.next()
        assert playing.player._slot == 2
    finally:
        release.set()
        poller.join(2)
    assert seen == [1, 2]
    assert playing.positions == [1, 2]


def test_poll__observers_run_with_no_lock_held(playing):
    held = []
    playing.player.property_observer("playlist-pos")(
        lambda name, value: held.append((playing.player._lock._is_owned(), playing.player._book.locked()))
    )
    playing.player.play_state_observer(
        lambda is_playing: held.append((playing.player._lock._is_owned(), playing.player._book.locked()))
    )
    poll(playing, "PLAYING", track=1, times=2)
    assert len(held) == 2 and not any(any(pair) for pair in held)


def test_poll__a_failing_observer_does_not_stop_the_poll(playing, caplog):
    def broken(name, value):
        raise ValueError("observer bug")

    playing.player.property_observer("playlist-pos")(broken)
    with caplog.at_level(logging.ERROR):
        poll(playing, "PLAYING", track=1, times=2)
    assert playing.plays == [True]
    assert "observer failed" in caplog.text


# Errors and logs.


def test_poll__an_unreachable_room_never_raises_and_logs_one_line_per_run(playing, caplog):
    playing.speaker.unreachable = True
    with caplog.at_level(logging.INFO):
        poll(playing, times=4)
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "192.168" not in caplog.text and "1400" not in caplog.text
    playing.speaker.unreachable = False
    with caplog.at_level(logging.INFO):
        poll(playing, times=2)
        playing.speaker.unreachable = True
        poll(playing, times=2)
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 2
    assert "answers again" in caplog.text


@pytest.mark.parametrize("answer", [ValueError("boom"), AttributeError("no dict")])
def test_poll__any_error_is_caught(playing, answer):
    playing.speaker.fail["get_current_track_info"] = answer
    poll(playing, times=3)
    assert playing.positions == [] and playing.plays == []


def test_poll__a_speaker_error_in_the_state_read_is_caught(playing):
    playing.speaker.fail["get_current_transport_info"] = upnp_error("500")
    poll(playing, times=2)
    assert playing.plays == []


def test_poll__volume_is_read_from_the_room_on_every_fifth_poll(playing):
    playing.speaker.volume_level = 20
    poll(playing, times=4)
    assert [name for name, _, _ in playing.speaker.calls].count("volume") == 0
    assert playing.player.get_prop("volume") == 35
    poll(playing)
    assert [name for name, _, _ in playing.speaker.calls].count("volume") == 1
    assert playing.player.get_prop("volume") == 20
    poll(playing, times=5)
    assert [name for name, _, _ in playing.speaker.calls].count("volume") == 2


def test_poll__a_failed_volume_read_keeps_the_last_value(playing):
    playing.speaker.fail["volume"] = ValueError("boom")
    playing.speaker.volume_level = 20
    poll(playing, times=5)
    assert playing.player.get_prop("volume") == 35
    assert [name for name, _, _ in playing.speaker.calls].count("volume") == 1
    assert playing.plays == [True] * 4


# The thread.


def _poller_threads():
    return [t for t in threading.enumerate() if t.name == "sonos-poller"]


def test_poller__the_first_load_starts_one_daemon_thread_and_close_ends_it_promptly(make_tape):
    speaker = Speaker(FakeClock())
    player = sonos.SonosPlayer(speaker, fetch=Headers(), poll_interval=30)
    assert player._poller is None
    tape = three_tracks(make_tape)
    try:
        for _ in range(3):
            player.insert_tape(tape)
        thread = player._poller
        assert thread.is_alive() and thread.daemon
        assert _poller_threads() == [thread]
    finally:
        started = time.monotonic()
        player.close()
        thread.join(1)
    assert not thread.is_alive()
    assert time.monotonic() - started < 1


def test_poller__a_failed_first_load_starts_none(world, make_tape):
    world.speaker.fail["clear_queue"] = upnp_error("500")
    with pytest.raises(RuntimeError):
        world.load()
    assert world.player._poller is None


def test_poller__start_poller_false_starts_no_thread(world):
    world.load()
    assert world.player._poller is None


def test_poller__a_closed_player_starts_none(make_tape):
    player = sonos.SonosPlayer(Speaker(FakeClock()), fetch=Headers(), poll_interval=30)
    player.close()
    player.insert_tape(three_tracks(make_tape))
    assert player._poller is None


def test_poller__the_real_thread_polls_the_room_and_keeps_going_through_errors(make_tape):
    speaker = Speaker(FakeClock())
    speaker.fail["get_current_transport_info"] = ValueError("boom")
    player = sonos.SonosPlayer(speaker, fetch=Headers(), poll_interval=0.01)
    try:
        player.insert_tape(three_tracks(make_tape))
        thread = player._poller
        for _ in range(300):
            if [name for name, _, _ in speaker.calls].count("get_current_transport_info") >= 3:
                break
            time.sleep(0.01)
        assert [name for name, _, _ in speaker.calls].count("get_current_transport_info") >= 3
        assert thread.is_alive()
    finally:
        player.close()
        thread.join(1)
    assert not thread.is_alive()


# Following the room's play state, and the jack's volume.


def play_cfg(state, paused_at=None):
    names = ("INIT", "READY", "PAUSED", "STOPPED", "PLAYING", "ENDED")
    return types.SimpleNamespace(PLAY_STATE=state, PAUSED_AT=paused_at, **{n: getattr(config, n) for n in names})


@pytest.mark.parametrize("playing", [True, False])
@pytest.mark.parametrize("name", ["INIT", "READY", "PAUSED", "STOPPED", "PLAYING", "ENDED"])
def test_follow_play_state__busy_changes_nothing(name, playing):
    cfg = play_cfg(getattr(config, name))
    assert sonos.follow_play_state(cfg, playing, True, "now") is False
    assert cfg.PLAY_STATE == getattr(config, name) and cfg.PAUSED_AT is None


def test_follow_play_state__not_playing_pauses_a_playing_box_and_notes_when():
    cfg = play_cfg(config.PLAYING)
    assert sonos.follow_play_state(cfg, False, False, "noon") is True
    assert cfg.PLAY_STATE == config.PAUSED and cfg.PAUSED_AT == "noon"


@pytest.mark.parametrize("name", ["INIT", "READY", "PAUSED", "STOPPED", "ENDED"])
def test_follow_play_state__not_playing_leaves_every_other_state(name):
    cfg = play_cfg(getattr(config, name))
    assert sonos.follow_play_state(cfg, False, False, "noon") is False
    assert cfg.PLAY_STATE == getattr(config, name) and cfg.PAUSED_AT is None


@pytest.mark.parametrize("name", ["INIT", "READY", "PAUSED", "STOPPED", "ENDED"])
def test_follow_play_state__playing_changes_every_other_state_to_playing(name):
    cfg = play_cfg(getattr(config, name))
    assert sonos.follow_play_state(cfg, True, False, "noon") is True
    assert cfg.PLAY_STATE == config.PLAYING and cfg.PAUSED_AT is None


def test_follow_play_state__playing_box_stays_playing():
    cfg = play_cfg(config.PLAYING)
    assert sonos.follow_play_state(cfg, True, False, "noon") is False
    assert cfg.PLAY_STATE == config.PLAYING


@pytest.mark.parametrize("volume", [35, 0, 100.0, 12.5, 100])
def test_jack_volume__keeps_a_number(volume):
    assert sonos.jack_volume({"VOLUME": volume}) == volume
    assert type(sonos.jack_volume({"VOLUME": volume})) is type(volume)


@pytest.mark.parametrize(
    "loaded_state",
    [{}, {"VOLUME": None}, {"VOLUME": "35"}, {"VOLUME": True}, {"VOLUME": [3]}, {"VOLUME": float("nan")}, {"VOLUME": float("inf")}, None, [], "x"],
)
def test_jack_volume__is_100_when_missing_or_not_a_number(loaded_state):
    assert sonos.jack_volume(loaded_state) == 100.0


def test_state_to_save__on_sonos_the_volume_is_the_jacks(world):
    current = {"VOLUME": 80.0, "DATE": "1969-03-05"}
    saved = sonos.state_to_save(current, world.player, 35)
    assert saved == {"VOLUME": 35, "DATE": "1969-03-05"}
    assert current["VOLUME"] == 80.0


def test_state_to_save__on_the_jack_nothing_changes():
    current = {"VOLUME": 80.0, "DATE": "1969-03-05"}
    assert sonos.state_to_save(current, object(), 35) == {"VOLUME": 80.0, "DATE": "1969-03-05"}


# livemusic.py runs the whole program when imported, so these tests take the functions they
# need out of its source and run them against fake globals.
LIVEMUSIC = ROOT / "timemachine" / "livemusic.py"


def lift(names, **fakes):
    """The named top-level functions of livemusic.py, defined in a namespace holding only `fakes`."""
    tree = ast.parse(LIVEMUSIC.read_text())
    wanted = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in wanted} == set(names)
    space = dict(fakes)
    exec(compile(ast.Module(body=wanted, type_ignores=[]), str(LIVEMUSIC), "exec"), space)
    return space


class FakeScreen:
    def __init__(self, calls):
        self.calls = calls
        self.image = types.SimpleNamespace(tobytes=lambda: b"screen", frombytes=lambda data: calls.append(("restore",)))

    def show_text(self, text, **kwargs):
        self.calls.append(("show_text", text, kwargs))

    def show_venue(self, text, **kwargs):
        self.calls.append(("show_venue", text, kwargs))

    def refresh(self, **kwargs):
        self.calls.append(("refresh",))


class JackPlayer:
    """Stands for GDPlayer: building it is recorded, and so is every call."""

    def __init__(self, calls):
        self.calls = calls
        calls.append(("jack built",))

    def set_audio_device(self, device):
        self.calls.append(("set_audio_device", device))

    def stop(self):
        self.calls.append(("stop",))


def startup_space(calls, optd, discover=never_discover):
    scr = FakeScreen(calls)
    space = lift(
        ["start_player", "show_searching"],
        sonos=sonos,
        config=types.SimpleNamespace(optd=optd),
        GD=types.SimpleNamespace(GDPlayer=lambda: JackPlayer(calls)),
        TMB=types.SimpleNamespace(scr=scr),
        logger=logging.getLogger("livemusic-test"),
    )
    return lambda: space["start_player"](discover)


def test_start_player__default_options_give_the_jack_without_a_search_or_a_message():
    calls = []
    player, missing = startup_space(calls, {"SONOS_SPEAKER": "", "PULSEAUDIO_ENABLE": True})()
    assert isinstance(player, JackPlayer) and missing is None
    assert calls == [("jack built",), ("set_audio_device", "pulse")]


def test_start_player__an_options_file_without_the_speaker_gives_the_jack():
    calls = []
    player, missing = startup_space(calls, {"PULSEAUDIO_ENABLE": False})()
    assert isinstance(player, JackPlayer) and missing is None
    assert calls == [("jack built",)]


def test_start_player__the_jack_keeps_its_pulse_step_only_when_enabled():
    calls = []
    startup_space(calls, {"SONOS_SPEAKER": "", "PULSEAUDIO_ENABLE": False})()
    assert ("set_audio_device", "pulse") not in calls


def test_start_player__a_found_room_gives_a_sonos_player_and_leaves_the_jack_alone():
    calls = []

    def discover(timeout):
        calls.append(("discover",))
        return rooms_of("Kitchen")

    player, missing = startup_space(calls, {"SONOS_SPEAKER": " kitchen ", "PULSEAUDIO_ENABLE": True}, discover)()
    assert isinstance(player, sonos.SonosPlayer) and player.room_name == "Kitchen"
    assert missing is None
    assert [call[0] for call in calls] == ["show_text", "discover"]
    assert calls[0][1:] == ("Searching...", {"clear": True, "force": True})


def test_start_player__a_missing_room_gives_the_jack_and_the_name(monkeypatch):
    monkeypatch.setattr(sonos, "PLAYER_SEARCH_SECONDS", 0.1)
    calls = []
    optd = {"SONOS_SPEAKER": "Attic", "PULSEAUDIO_ENABLE": True}
    player, missing = startup_space(calls, optd, lambda timeout: rooms_of("Kitchen"))()
    assert isinstance(player, JackPlayer) and missing == "Attic"
    assert calls == [
        ("show_text", "Searching...", {"clear": True, "force": True}),
        ("jack built",),
        ("set_audio_device", "pulse"),
    ]
    assert optd["SONOS_SPEAKER"] == "Attic"


def test_show_searching__clears_the_screen():
    calls = []
    lift(["show_searching"], TMB=types.SimpleNamespace(scr=FakeScreen(calls)))["show_searching"]()
    assert calls == [("show_text", "Searching...", {"clear": True, "force": True})]


class UntouchablePlayer:
    """Stands for the jack player in follow_player: any use at all fails."""

    def __getattribute__(self, name):
        if name == "__class__":
            return object.__getattribute__(self, name)
        raise AssertionError(f"follow_player used {name} on the jack player")


def follow_space(state=None):
    """follow_player with fake globals. There is no `state` in them, as at start-up."""
    free_event, playstate_event = threading.Event(), threading.Event()
    cfg = types.SimpleNamespace(PLAYING=2, PAUSED=3, PLAY_STATE=state, PAUSED_AT=None)
    space = lift(
        ["follow_player"],
        sonos=sonos,
        config=cfg,
        datetime=types.SimpleNamespace(datetime=types.SimpleNamespace(now=lambda: "now")),
        free_event=free_event,
        playstate_event=playstate_event,
    )
    return space["follow_player"], cfg, free_event, playstate_event


def sonos_player_with_observer_spy():
    player = sonos.SonosPlayer(FakeSpeaker("Den"), start_poller=False)
    seen = []
    player.play_state_observer = lambda f: seen.append(f) or f
    return player, seen


def test_follow_player__the_jack_player_is_not_touched():
    follow, _, _, _ = follow_space()
    assert follow(UntouchablePlayer()) is None
    assert follow(object()) is None


def test_follow_player__registers_one_observer_on_a_sonos_player():
    follow, _, _, _ = follow_space()
    player, seen = sonos_player_with_observer_spy()
    follow(player)
    assert len(seen) == 1


def test_follow_player__observer_does_nothing_while_a_button_or_the_menu_is_in_use():
    follow, cfg, free_event, playstate_event = follow_space(state=3)
    player, seen = sonos_player_with_observer_spy()
    follow(player)
    seen[0](True)
    assert cfg.PLAY_STATE == 3 and not playstate_event.is_set()


def test_follow_player__observer_marks_a_paused_box_as_playing_and_asks_for_a_redraw():
    follow, cfg, free_event, playstate_event = follow_space(state=3)
    free_event.set()
    player, seen = sonos_player_with_observer_spy()
    follow(player)
    seen[0](True)
    assert cfg.PLAY_STATE == 2 and playstate_event.is_set()


def test_follow_player__observer_marks_a_playing_box_as_paused_and_notes_when():
    follow, cfg, free_event, playstate_event = follow_space(state=2)
    free_event.set()
    player, seen = sonos_player_with_observer_spy()
    follow(player)
    seen[0](False)
    assert cfg.PLAY_STATE == 3 and cfg.PAUSED_AT == "now" and playstate_event.is_set()


def test_follow_player__observer_with_nothing_to_change_asks_for_no_redraw():
    follow, cfg, free_event, playstate_event = follow_space(state=2)
    free_event.set()
    player, seen = sonos_player_with_observer_spy()
    follow(player)
    seen[0](True)
    assert not playstate_event.is_set()


def test_follow_player__observer_sends_nothing_to_the_room():
    follow, _, free_event, _ = follow_space(state=3)
    free_event.set()
    speaker = FakeSpeaker("Den")
    player = sonos.SonosPlayer(speaker, start_poller=False)
    seen = []
    player.play_state_observer = lambda f: seen.append(f) or f
    follow(player)
    seen[0](True)
    seen[0](False)
    assert vars(speaker) == {"_name": "Den"}


def test_follow_player__a_real_report_from_the_player_reaches_the_observer(world):
    follow, cfg, free_event, playstate_event = follow_space(state=3)
    free_event.set()
    follow(world.player)
    world.load()
    world.press(world.player.play)
    poll(world, "PLAYING", times=2)
    assert cfg.PLAY_STATE == 2 and playstate_event.is_set()


def module_level_nodes():
    return ast.parse(LIVEMUSIC.read_text()).body


def test_startup__only_the_observers_use_the_player_at_import_outside_the_two_functions():
    used = set()
    for node in module_level_nodes():
        parts = node.decorator_list if isinstance(node, ast.FunctionDef) else [] if isinstance(node, ast.ClassDef) else [node]
        for part in parts:
            for found in ast.walk(part):
                if isinstance(found, ast.Attribute) and isinstance(found.value, ast.Name) and found.value.id == "player":
                    used.add(found.attr)
    assert used == {"property_observer", "event_callback"}


def test_startup__the_player_exists_before_both_observers_and_before_the_state():
    lines = {}
    for node in module_level_nodes():
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", "") == "start_player":
            lines["player"] = node.lineno
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and getattr(node.value.func, "id", "") == "follow_player":
            lines["follow"] = node.lineno
        elif isinstance(node, ast.FunctionDef) and node.name in ("on_track_event", "my_handler"):
            lines[node.name] = node.decorator_list[0].lineno
        elif isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "state":
            lines["state"] = node.lineno
    assert lines["player"] < lines["follow"] < lines["on_track_event"] < lines["my_handler"] < lines["state"]


def test_startup__the_not_found_message_comes_after_the_powered_by_screen():
    source = LIVEMUSIC.read_text()
    assert source.index("Powered by") < source.index("if missing_speaker:")


def test_startup__a_missing_room_is_shown_for_4_seconds_and_no_room_shows_nothing():
    block = [n for n in module_level_nodes() if isinstance(n, ast.If) and getattr(n.test, "id", "") == "missing_speaker"]
    assert len(block) == 1

    def run(missing):
        calls = []
        space = {"missing_speaker": missing, "TMB": types.SimpleNamespace(scr=FakeScreen(calls)), "sleep": lambda s: calls.append(("sleep", s))}
        exec(compile(ast.Module(body=block, type_ignores=[]), str(LIVEMUSIC), "exec"), space)
        return calls

    assert run("Attic") == [("show_text", "Sonos\nAttic\nnot found", {"clear": True, "force": True}), ("sleep", 4)]
    assert run(None) == []


def select_tape_space(error, calls):
    state_calls = []

    def insert_tape(tape):
        raise error

    player = types.SimpleNamespace(insert_tape=insert_tape)
    state = types.SimpleNamespace(
        get_current=lambda: {"TAPE_ID": "old", "VOLUME": 100},
        date_reader=types.SimpleNamespace(date=None),
        player=player,
        set=lambda current: state_calls.append(current),
    )
    tape = types.SimpleNamespace(_remove_from_archive=False, identifier="new", venue=lambda: "Venue", artist="Artist")
    space = lift(
        ["select_tape"],
        sonos=sonos,
        config=config,
        TMB=types.SimpleNamespace(scr=FakeScreen(calls)),
        sleep=lambda seconds: calls.append(("sleep", seconds)),
        logger=logging.getLogger("livemusic-test"),
        venue_counter=(0, 0),
    )
    return lambda: space["select_tape"](tape, state), state, state_calls


def test_select_tape__nothing_to_play_shows_no_audio_for_two_seconds_and_leaves_the_state_alone(caplog):
    calls = []
    run, state, state_calls = select_tape_space(sonos.NothingToPlay("no file"), calls)
    with caplog.at_level(logging.ERROR, logger="livemusic-test"):
        assert run() is state
    assert calls == [("show_venue", "No Audio", {"color": (255, 255, 255), "force": True}), ("sleep", 2)]
    assert state_calls == []
    assert "no file" in caplog.text


@pytest.mark.parametrize("error", [RuntimeError("boom"), OSError("gone"), Exception("plain")])
def test_select_tape__another_error_shows_nothing_new(error, caplog):
    calls = []
    run, state, state_calls = select_tape_space(error, calls)
    with caplog.at_level(logging.ERROR, logger="livemusic-test"):
        assert run() is state
    assert calls == []
    assert state_calls == []
    assert str(error) in caplog.text


class MenuRun:
    """run_month_menu with fake globals; `calls` is the one record of everything it did."""

    def __init__(self, selections, player, optd=None, new_speaker=None, new_collections=None, play_state=0):
        self.calls = []
        calls = self.calls
        self.menus = []
        self.speaker_asked = []
        picks = iter(selections)

        def select(title, options):
            self.menus.append((title, list(options)))
            return next(picks)

        def choose_speaker(chooser, searching, saved, running):
            self.speaker_asked.append((chooser is select, searching.__name__, saved, running))
            return new_speaker

        self.optd = {"COLLECTIONS": ["Old"], "SONOS_SPEAKER": ""} if optd is None else optd
        self.player = player
        cfg = types.SimpleNamespace(
            optd=self.optd,
            PLAYING=1,
            PAUSED=2,
            save_options=lambda options: calls.append(("save", dict(options))),
        )
        self.state = types.SimpleNamespace(
            player=player,
            date_reader=types.SimpleNamespace(date=None, set_date=lambda date: None),
            get_current=lambda: {"PLAY_STATE": play_state},
            set=lambda current: None,
        )
        self.space = lift(
            [
                "run_month_menu",
                "restart_with_options",
                "restart_with_collections",
                "restart_with_speaker",
                "show_searching",
                "artist_display_name",
            ],
            sonos=types.SimpleNamespace(
                choose_speaker=choose_speaker, saved_speaker=sonos.saved_speaker, SonosPlayer=sonos.SonosPlayer
            ),
            config=cfg,
            TMB=types.SimpleNamespace(scr=FakeScreen(calls), y=types.SimpleNamespace(steps=0)),
            free_event=_set_event(),
            playstate_event=threading.Event(),
            _select_with_year_knob=select,
            choose_artist=lambda: new_collections,
            os=types.SimpleNamespace(execv=lambda exe, args: calls.append(("execv", exe, args))),
            sys=types.SimpleNamespace(
                executable="/py", argv=["livemusic.py", "-v"], stdout=types.SimpleNamespace(flush=lambda: calls.append(("flush",)))
            ),
            datetime=__import__("datetime"),
            logger=logging.getLogger("livemusic-test"),
            sleep=lambda seconds: None,
            ARTIST_NICKNAMES={"GratefulDead": "Grateful Dead"},
            re=__import__("re"),
            MENU_ACTIVE=True,
            MENU_SUPPRESS_UNTIL=None,
        )

    def run(self):
        self.space["run_month_menu"](self.state)
        return self.calls


def _set_event():
    event = threading.Event()
    event.set()
    return event


def test_menu__entries_and_their_order():
    run = MenuRun(["Cancel"], JackPlayer([]))
    run.run()
    assert run.menus == [("Menu", ["Cancel", "Artist", "Speaker", "Update code", "Shutdown", "Restart", "Info"])]


def test_menu__speaker_on_the_jack_restarts_in_order_and_keeps_the_screen_as_loading():
    run = MenuRun(["Speaker"], JackPlayer([]), new_speaker="Kitchen")
    run.player.calls = run.calls
    calls = run.run()
    assert run.speaker_asked == [(True, "show_searching", "", "")]
    assert calls == [
        ("stop",),
        ("save", {"COLLECTIONS": ["Old"], "SONOS_SPEAKER": "Kitchen"}),
        ("show_text", "Loading\nKitchen", {"clear": True, "force": True}),
        ("flush",),
        ("execv", "/py", ["/py", "livemusic.py", "-v"]),
    ]
    assert ("restore",) not in calls


def test_menu__speaker_on_sonos_tells_the_choice_what_is_running(monkeypatch):
    player = sonos.SonosPlayer(FakeSpeaker("Den"), start_poller=False)
    run = MenuRun(["Speaker"], player, optd={"COLLECTIONS": ["Old"], "SONOS_SPEAKER": " Den"}, new_speaker="")
    monkeypatch.setattr(player, "stop", lambda: run.calls.append(("stop",)))
    calls = run.run()
    assert run.speaker_asked == [(True, "show_searching", "Den", "Den")]
    assert [call[0] for call in calls] == ["stop", "save", "show_text", "flush", "execv"]
    assert calls[1] == ("save", {"COLLECTIONS": ["Old"], "SONOS_SPEAKER": ""})
    assert calls[2][1] == "Loading\nThis box"


def test_menu__speaker_with_nothing_to_do_goes_back_to_the_menu_and_changes_nothing():
    run = MenuRun(["Speaker", "Cancel"], JackPlayer([]), new_speaker=None)
    run.player.calls = run.calls
    calls = run.run()
    assert [title for title, _ in run.menus] == ["Menu", "Menu"]
    assert calls == [("restore",), ("refresh",)]


def test_menu__artist_restarts_as_it_did_before():
    run = MenuRun(["Artist"], JackPlayer([]), new_collections=["GratefulDead"])
    run.player.calls = run.calls
    calls = run.run()
    assert calls == [
        ("stop",),
        ("save", {"COLLECTIONS": ["GratefulDead"], "SONOS_SPEAKER": ""}),
        ("show_text", "Loading\nGrateful Dead", {"clear": True, "force": True}),
        ("flush",),
        ("execv", "/py", ["/py", "livemusic.py", "-v"]),
    ]


def test_menu__artist_cancel_goes_back_to_the_menu_without_a_restart():
    run = MenuRun(["Artist", "Cancel"], JackPlayer([]), new_collections=None)
    run.player.calls = run.calls
    assert ("execv", "/py", ["/py", "livemusic.py", "-v"]) not in run.run()


def test_menu__a_room_with_no_show_is_sent_nothing_on_a_speaker_change(world):
    run = MenuRun(["Speaker"], world.player, new_speaker="Kitchen")
    run.run()
    assert world.speaker.requests == 0


def test_menu__opening_it_sends_nothing_to_a_playing_room(playing):
    playing.clock.now += GROUP_CACHE_SECONDS
    playing.speaker.forget()
    MenuRun(["Cancel"], playing.player, play_state=1).run()
    assert playing.speaker.sent() == []
    assert playing.speaker.state == "PLAYING"


@pytest.mark.parametrize("world_name", ["loaded", "playing"])
def test_menu__opening_it_sends_nothing_to_a_room_that_is_not_playing(request, world_name):
    world = request.getfixturevalue(world_name)
    world.clock.now += GROUP_CACHE_SECONDS
    world.speaker.forget()
    MenuRun(["Cancel"], world.player, play_state=0).run()
    assert world.speaker.sent() == []


class NoDate:
    """A date reader that is saved as no date."""

    def __str__(self):
        return ""


class SavedFile:
    """load_saved_state and save_state with fake globals, on a state file in `folder`."""

    def __init__(self, folder, player):
        self.path = folder / "etree_state.json"
        self.player = player
        self.current = {}
        self.sets = []
        date_reader = NoDate()
        self.state = types.SimpleNamespace(
            player=player,
            date_reader=date_reader,
            get_current=lambda: self.current,
            set=lambda current: self.sets.append(dict(current)),
        )
        self.space = lift(
            ["sequential", "to_date", "load_saved_state", "save_state"],
            sonos=sonos,
            json=json,
            os=__import__("os"),
            config=types.SimpleNamespace(DB_PATH=str(folder), INIT=0),
            logger=logging.getLogger("livemusic-test"),
            free_event=_set_event(),
            stagedate_event=threading.Event(),
            JACK_VOLUME=100.0,
        )

    def write(self, volume):
        fields = dict.fromkeys(
            ["DATE", "STAGED_DATE", "DATE_READER", "VENUE", "EXPERIENCE", "TRACK_TITLE", "NEXT_TRACK_TITLE", "TRACK_ID"], None
        )
        self.path.write_text(json.dumps(dict(fields, TRACK_NUM=1, TAPE_ID="gd69", VOLUME=volume)))

    def start(self):
        self.space["load_saved_state"](self.state)

    def save(self):
        self.space["save_state"](self.state)
        return json.loads(self.path.read_text())["VOLUME"]


def test_volume__the_jack_saves_what_it_has(tmp_path):
    saved = SavedFile(tmp_path, JackPlayer([]))
    saved.write(70)
    saved.start()
    assert saved.current["VOLUME"] == 70
    saved.current["VOLUME"] = 55
    assert saved.save() == 55


def test_volume__a_sonos_session_leaves_the_jacks_volume_in_the_file(world, tmp_path):
    saved = SavedFile(tmp_path, world.player)
    saved.write(70)
    saved.start()
    saved.current["VOLUME"] = 35
    assert saved.save() == 70
    saved.current["VOLUME"] = 20
    assert saved.save() == 70
    assert saved.current["VOLUME"] == 20


def test_volume__the_jack_gets_its_number_back_after_a_sonos_session(world, tmp_path):
    sonos_run = SavedFile(tmp_path, world.player)
    sonos_run.write(70)
    sonos_run.start()
    sonos_run.current["VOLUME"] = 35
    sonos_run.save()
    jack_run = SavedFile(tmp_path, JackPlayer([]))
    jack_run.start()
    assert jack_run.current["VOLUME"] == 70


def test_volume__a_start_that_did_not_find_its_room_keeps_the_jacks_number(tmp_path):
    saved = SavedFile(tmp_path, JackPlayer([]))
    saved.write(70)
    saved.start()
    assert saved.save() == 70


@pytest.mark.parametrize("content", ["", "not json {", "[1, 2]"])
def test_volume__an_unreadable_state_file_means_100_for_the_jack(world, tmp_path, content):
    saved = SavedFile(tmp_path, world.player)
    saved.path.write_text(content)
    saved.start()
    saved.current["VOLUME"] = 35
    assert saved.space["JACK_VOLUME"] == 100.0
    assert saved.save() == 100.0


def test_volume__a_missing_state_file_is_created_and_the_jack_starts_at_100(world, tmp_path):
    saved = SavedFile(tmp_path, world.player)
    saved.start()
    assert saved.path.exists() and saved.space["JACK_VOLUME"] == 100.0
