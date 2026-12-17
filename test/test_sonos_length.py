"""The song length archive.org gives for a file reaches the queued Sonos item, so the progress bar has a length."""
import json
import logging
from pathlib import Path

import pytest
from soco.data_structures import to_didl_string

from timemachine import sonos

from . import test_sonos as ts
from .test_sonos import World, make_tape, set_data, track_files  # noqa: F401  (make_tape, set_data: fixtures)


def mp3_show(make_tape, length, **kwargs):
    """Three MP3 tracks; `length` is given to every track's MP3 file, and left out when it is `...`."""
    files = []
    for n in (1, 2, 3):
        for entry in track_files(f"t{n}", label=None):
            if length is not ...:
                entry["length"] = length
            files.append(entry)
    return make_tape(files, **kwargs)


def queued_items(world):
    return [args[0] for name, args, _ in world.speaker.calls if name == "add_to_queue"]


def load(tape):
    world = World(tape)
    world.load()
    return world


def durations(world):
    return [to_didl_string(item).split('duration="')[1].split('"')[0] for item in queued_items(world)]


@pytest.mark.parametrize("entry, expected", [({"length": "312.45"}, True), ({}, False)])
def test_add_file__keeps_length_only_when_the_entry_has_it(make_tape, entry, expected):
    files = track_files("t1", label=None)
    files[0].update(entry)
    tape = make_tape(files)
    kept = tape.tracks()[0].files[0]
    assert ("length" in kept) is expected
    if expected:
        assert kept["length"] == "312.45"


@pytest.mark.parametrize("length, shown", [
    (312.45, "0:05:12"),
    ("312.45", "0:05:12"),
    ("5:12", "0:05:12"),
    ("05:12", "0:05:12"),
    ("1:05:12", "1:05:12"),
])
def test_known_length(make_tape, length, shown):
    world = load(mp3_show(make_tape, length))
    assert durations(world) == [shown] * 3
    assert world.speaker.sent().count("add_uri_to_queue") == 0


@pytest.mark.parametrize("length", [..., "", "abc", "0", "-3", "1:75", "0:00", "nan"])
def test_no_length(make_tape, length):
    world = load(mp3_show(make_tape, length))
    items = queued_items(world)
    assert [item.title for item in items] == ["Track 1", "Track 2", "Track 3"]  # file stems clean to numbered titles
    assert len(items) == 3 and world.speaker.sent().count("add_uri_to_queue") == 0
    for item in items:
        assert item.resources[0].protocol_info == "http-get:*:audio/mpeg:*"
        assert "duration" not in to_didl_string(item)


def test_mixed_formats__the_queued_file_gives_the_length(make_tape):
    files = []
    for n in (1, 2, 3):
        entries = track_files(f"t{n}", label=None, lossy=("VBR MP3", "Ogg Vorbis"))
        entries[0]["length"], entries[1]["length"] = "100", "200"
        files += entries
    world = load(make_tape(files))
    by_extension = {"mp3": "0:01:40", "ogg": "0:03:20"}
    uris = [item.resources[0].uri for item in queued_items(world)]
    assert len(uris) == 3
    assert durations(world) == [by_extension[uri.rsplit(".", 1)[1]] for uri in uris]


def test_lossless__a_flac_show_takes_each_length_from_the_saved_file_list(make_tape):
    files = []
    for n in (1, 2, 3):
        entries = track_files(f"t{n}")
        entries[0]["length"] = f"{n}:00"
        entries[1]["length"] = "9:59"  # the MP3 of the same song must not be the one used
        files += entries
    world = load(make_tape(files, lossless_on=True))
    uris = [item.resources[0].uri for item in queued_items(world)]
    assert uris == [f"{ts.BASE}t{n}.flac" for n in (1, 2, 3)]
    assert durations(world) == ["0:01:00", "0:02:00", "0:03:00"]


def test_no_url_logged__unreadable_lengths_leave_no_download_address_in_the_log(make_tape, caplog):
    caplog.set_level(logging.DEBUG)
    load(mp3_show(make_tape, "abc"))
    assert "archive.org/download" not in caplog.text


@pytest.mark.parametrize("value, shown", [
    (312, "0:05:12"),
    (312.99, "0:05:12"),
    ("312", "0:05:12"),
    ("5:12.5", "0:05:12"),
    (" 5:12 ", "0:05:12"),
    ("0:05:12", "0:05:12"),
    ("1:00:00", "1:00:00"),
    ("0:01", "0:00:01"),
    (3600, "1:00:00"),
])
def test_known_length__text_forms_read_as_seconds_or_clock(value, shown):
    assert sonos._length_text(value) == shown


@pytest.mark.parametrize("value", [
    True, False, None, [], {}, float("nan"), float("inf"), float("-inf"), 0.5, 0, -3,
    "", " ", "abc", "1e3", "5:", ":12", "5:12:", "1:2:3:4", "5:60", "1:60:00", "1:05:60", "-1:30", "5:12.5.5", "5:1.5:3",
    "9" * 400, 10 ** 400,
])
def test_no_length__unreadable_values_give_none(value):
    assert sonos._length_text(value) is None


def saved_list_show(make_tape, own_length, saved_length, **kwargs):
    """A show whose one track carries `own_length` on its MP3, and whose saved file list carries `saved_length` for it."""
    files = track_files("t1", label=None)
    files[0]["length"] = saved_length
    tape = make_tape(files, **kwargs)
    url = f"{ts.BASE}t1.mp3"
    track = ts.types.SimpleNamespace(title="t1", files=[{"url": url, "length": own_length}])
    return ts.types.SimpleNamespace(source=tape, tracks=[track], urls=[url]), url


def test_lengths_of__a_tracks_own_file_wins_over_the_saved_list(make_tape):
    show, url = saved_list_show(make_tape, "100", "200")
    assert sonos._lengths_of(show) == {url: "100"}


def test_lengths_of__the_saved_list_fills_in_what_the_tracks_lack(make_tape):
    show, url = saved_list_show(make_tape, None, "200")
    assert sonos._lengths_of(show) == {url: "200"}


def test_lengths_of__the_saved_list_is_read_once_per_load(make_tape, monkeypatch):
    world = load(mp3_show(make_tape, "5:12"))
    calls = []
    real = sonos._saved_files
    monkeypatch.setattr(sonos, "_saved_files", lambda tape: calls.append(tape) or real(tape))
    world.player._send_load(ts.types.SimpleNamespace(source=world.tape, tracks=world.tape.tracks(), urls=world.urls()))
    assert len(calls) == 1


def test_lengths_of__an_unreadable_saved_list_leaves_the_tracks_lengths(make_tape):
    show, url = saved_list_show(make_tape, "100", "200", own_meta_path=False)
    assert sonos._lengths_of(show) == {url: "100"}


def test_lengths_of__entries_without_a_name_or_a_length_are_skipped(make_tape):
    tape = make_tape(track_files("t1", label=None))
    extra = [{"name": "", "length": "5"}, {"length": "5"}, {"name": "t9.mp3"}, "junk"]
    Path(tape.meta_path).write_text(json.dumps({"files": extra, "created": 0}))
    assert sonos._lengths_of(ts.types.SimpleNamespace(source=tape, tracks=[])) == {}


def test_other_extension__is_queued_by_address(make_tape):
    tape = mp3_show(make_tape, "5:12")
    world = World(tape)
    show = ts.types.SimpleNamespace(source=tape, tracks=tape.tracks()[:1], urls=[f"{ts.BASE}t1.wav"])
    world.speaker.forget()
    world.player._send_load(show)
    assert world.speaker.sent().count("add_uri_to_queue") == 1 and queued_items(world) == []
