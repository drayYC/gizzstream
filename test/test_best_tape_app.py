"""Tests of the best-tape wiring in the gizz app: the player wait and tries, the refresh thread and its swap gate,
the Tapes rows, the chips and the Sonos queue titles.

Threads are driven by events the fakes set, never by a sleep, and every thread a test starts is joined.
"""
import logging
import threading
import time
import types

import pytest

from timemachine import config  # noqa: F401  (config before utils)
from timemachine import showdata, sonos
from timemachine.ui import adapters
from timemachine.ui import app as app_mod
from timemachine.ui.states import Tape

from .test_sonos import World, make_tape, set_data, track_files  # noqa: F401  (make_tape, set_data: fixtures)
from .test_ui_app import R1Archive, R1Board, R1Input, make_app
from .ui_fakes import AppClock, RecordingRenderer

LIMIT = 10  # seconds a test waits for another thread
ISO = "1977-05-08"


def new_app(**over):
    return make_app(RecordingRenderer(), AppClock(), **over)


class WaitLog(threading.Event):
    """An Event that records each `wait(timeout)`, tells the test it was entered, and answers at once with
    `answer`, or (when `answer` is None) waits as a real Event does. The first `misses` waits answer False
    whatever the event holds; `polled` is set when they are used up."""

    def __init__(self, answer=None, misses=0):
        super().__init__()
        self.waits, self.entered, self.answer = [], threading.Event(), answer
        self.misses, self.polled = misses, threading.Event()

    def wait(self, timeout=None):
        self.waits.append(timeout)
        self.entered.set()
        if self.misses:
            self.misses -= 1
            if not self.misses:
                self.polled.set()
            return False
        return super().wait(timeout) if self.answer is None else self.answer


class FakeJack:
    """What `wire_player` needs of a jack player."""

    def __init__(self):
        self.observers = []

    def property_observer(self, name):
        def register(callback):
            self.observers.append((name, callback))

        return register

    def set_audio_device(self, device):
        pass


class Calls:
    """A callable that records its calls (and, in `order`, the other events of the test) and answers from `replies`."""

    def __init__(self, order, name, replies=()):
        self.order, self.name, self.replies, self.calls = order, name, list(replies), []

    def __call__(self, *args):
        self.calls.append(args)
        self.order.append(self.name)
        reply = self.replies.pop(0) if self.replies else None
        if isinstance(reply, Exception):
            raise reply
        return reply


def never(*args):
    raise AssertionError("called, and it must not be")


def joined(thread):
    thread.join(LIMIT)
    assert not thread.is_alive()


# --- the first player: the wait for the network and the tries ------------------------------------------------------


def test_player_wait__no_search_before_the_network_is_up_and_then_one():
    found = types.SimpleNamespace(name="room")
    order = []
    find = Calls(order, "find", [found])
    app = new_app(saved_room=lambda: "Kitchen", find_player=find, make_player=never, make_jack=never)
    app._net = WaitLog(misses=3)
    result = []
    thread = threading.Thread(target=lambda: result.append(app._first_player()), name="ui-player")
    thread.start()
    assert app._net.polled.wait(LIMIT)
    assert find.calls == []  # three polls came back empty and nothing has searched
    app._net.set()
    joined(thread)
    assert result == [(found, None)]
    assert [name for (name, _post) in find.calls] == ["Kitchen"]


def test_player_wait__three_misses_pad_each_try_and_build_the_jack_once_after_the_last(caplog):
    order, jack = [], FakeJack()
    find = Calls(order, "find", [None, RuntimeError("http://secret-host/key=abc"), None])
    make_jack = Calls(order, "jack", [jack])
    app = new_app(saved_room=lambda: "Kitchen", find_player=find, make_player=never, make_jack=make_jack)
    app._stop = WaitLog(answer=False)
    app._net.set()
    with caplog.at_level(logging.WARNING):
        player, missing = app._first_player()
    assert (player, missing) == (jack, "Kitchen")
    assert order == ["find", "find", "find", "jack"]  # the jack only after the third miss
    assert len(app._stop.waits) == 3 and all(0 < w <= app_mod.PLAYER_TRY_SECONDS for w in app._stop.waits)
    assert jack.observers and jack.observers[0][0] == "playlist-pos"  # wired as every first player is
    assert "RuntimeError" in caplog.text and "secret-host" not in caplog.text  # a failed search logs its type only


def test_player_wait__three_misses_post_the_output_and_one_sonos_missing():
    jack = FakeJack()
    app = new_app(saved_room=lambda: "Kitchen", find_player=lambda name, post: None, make_player=never,
                  make_jack=lambda: jack)
    app._stop = WaitLog(answer=False)
    app._net.set()
    app.work.put(None)  # the loop ends once the player is made
    app._player_loop()
    assert [app.inbox.get_nowait() for _ in range(2)] == [("output", ""), ("sonos_missing", "Kitchen")]
    assert app.inbox.empty() and app._jack is jack


def test_player_wait__found_on_the_second_try_posts_no_sonos_missing_and_builds_no_jack(make_tape):
    world = World(make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2, 3)], [])))
    order = []
    find = Calls(order, "find", [None, world.player])
    app = new_app(saved_room=lambda: world.player.room_name, find_player=find, make_player=never, make_jack=never)
    app._stop = WaitLog(answer=False)
    app._net.set()
    app.work.put(None)
    app._player_loop()
    assert order == ["find", "find"] and len(app._stop.waits) == 1
    assert app.inbox.get_nowait() == ("output", world.player.room_name)
    assert app.inbox.empty()  # no sonos_missing


def test_player_wait__a_play_queued_during_the_wait_runs_on_the_found_room():
    played = []

    class Found:
        def insert_tape(self, tape):
            played.append(("insert", tape.identifier))

        def play(self, wait=True):
            played.append(("play",))

        def get_prop(self, name):
            raise NotImplementedError(name)

    class OneTape:
        artist, identifier, format = "Grateful Dead", "gd1977-05-08.sbd", []

        def tracks(self):
            return [types.SimpleNamespace(title="Scarlet")]

        def venue(self, tracknum=0):
            return "Barton Hall"

        def stream_only(self):
            return False

    app = new_app(saved_room=lambda: "Kitchen", find_player=lambda name, post: Found(), make_player=never)
    app._net = WaitLog()
    app._archive = types.SimpleNamespace(tape_dates={ISO: [OneTape()]})
    thread = threading.Thread(target=app._player_loop, name="ui-player")
    thread.start()
    assert app._net.entered.wait(LIMIT)
    app.work.put(("play", ISO, 0, 0))  # pressed while the box still looks for the room
    app.work.put(None)
    assert played == []
    app._net.set()
    joined(thread)
    assert played == [("insert", "gd1977-05-08.sbd"), ("play",)]


def test_player_wait__no_saved_room_makes_the_player_at_once():
    player = FakeJack()
    app = new_app(make_player=lambda post: (player, ""), find_player=never, make_jack=never)
    assert not app._net.is_set()
    assert app._first_player() == (player, "")


def test_player_wait__stop_during_the_wait_for_the_network_ends_ui_player():
    app = new_app(saved_room=lambda: "Kitchen", find_player=never, make_player=never, make_jack=never)
    thread = threading.Thread(target=app._player_loop, name="ui-player")
    thread.start()
    start = time.perf_counter()
    app.stop(timeout=2.0)
    joined(thread)
    assert time.perf_counter() - start < 2.0
    assert app.inbox.empty()  # no output, no sonos_missing: the program is ending


def test_player_wait__stop_between_tries_ends_ui_player_and_builds_no_jack():
    searching = threading.Event()

    def find(name, post):
        searching.set()

    app = new_app(saved_room=lambda: "Kitchen", find_player=find, make_player=never, make_jack=never)
    app._net.set()
    thread = threading.Thread(target=app._player_loop, name="ui-player")
    thread.start()
    assert searching.wait(LIMIT)
    start = time.perf_counter()
    app.stop(timeout=2.0)
    joined(thread)
    assert time.perf_counter() - start < 2.0


def test_player_wait__the_loader_sets_the_network_event_after_the_ip_post(tmp_path):
    app = loaded_app(tmp_path, refresh_ids=None)
    assert not app._net.is_set()
    app._load()
    assert app._net.is_set()
    assert app.inbox.get_nowait() == ("ip", "10.0.0.2")


# --- the loader rig: _load on the calling thread --------------------------------------------------------------------


def loaded_app(tmp_path, **over):
    archive = R1Archive()
    archive.bind(None)

    def load(progress):
        progress(1, 1, 2)
        return archive

    app = new_app(board=R1Board(), load_archive=load, make_updater=lambda state, lock: None,
                  make_input=lambda *args: R1Input(), state_path=str(tmp_path / "state.json"),
                  settings_path=str(tmp_path / "ui.json"), **over)
    app._snap = adapters.Snapshot()
    return app


def drain(app):
    messages = []
    while not app.inbox.empty():
        messages.append(app.inbox.get_nowait())
    return messages


# --- the refresh thread and the swap gate -------------------------------------------------------------------------


class BlockingRefresh:
    """A `refresh_ids` that is inside the call until the test lets it go."""

    def __init__(self, result=("GratefulDead_ids",)):
        self.entered, self.release, self.calls, self.result = threading.Event(), threading.Event(), [], list(result)

    def __call__(self, archive, lock, ready, wait):
        self.calls.append((archive, lock, ready, wait))
        self.entered.set()
        assert self.release.wait(LIMIT)
        return self.result


def test_refresh__loaded_is_posted_while_the_refresh_still_runs_and_the_snapshot_follows_it(tmp_path):
    refresh = BlockingRefresh()
    app = loaded_app(tmp_path, refresh_ids=refresh)  # make_updater returns None: the refresh runs all the same
    app._load()
    assert refresh.entered.wait(LIMIT) and not refresh.release.is_set()
    assert app._refresh_thread.name == "ui-refresh" and app._refresh_thread.daemon
    assert "loaded" in [m[0] for m in drain(app)]  # the boot did not wait for the refresh
    (archive, lock, ready, wait), = refresh.calls
    assert archive is app._archive and lock is app.archive_lock
    assert ready == app._swap_ready and wait == app._swap_wait
    assert app._refreshed == 0
    app._idle()
    assert app.inbox.empty()  # nothing has changed yet
    refresh.release.set()
    joined(app._refresh_thread)
    assert app._refreshed == 1
    app._facts["1977-05-08"] = ("Barton Hall", ("a",))
    app._rows["1977-05-08"] = ((None, None, 0),)
    app._idle()
    messages = drain(app)
    assert [m[0] for m in messages] == ["snapshot"]
    app.inbox.put(messages[0])
    app.tick()
    assert app._facts == {} and app._rows == {}
    app._idle()
    assert app.inbox.empty()  # one rebuild per change
    app.stop()


def test_refresh__an_empty_result_changes_nothing(tmp_path):
    refresh = BlockingRefresh(result=())
    app = loaded_app(tmp_path, refresh_ids=refresh)
    app._load()
    refresh.release.set()
    joined(app._refresh_thread)
    drain(app)
    app._idle()
    assert app._refreshed == 0 and app.inbox.empty()


def test_refresh__a_raising_refresh_is_logged_by_type_and_the_app_goes_on(tmp_path, caplog):
    def refresh(archive, lock, ready, wait):
        raise RuntimeError("http://secret-host/key=abc")

    app = loaded_app(tmp_path, refresh_ids=refresh)
    with caplog.at_level(logging.WARNING):
        app._load()
        joined(app._refresh_thread)
    assert "RuntimeError" in caplog.text and "secret-host" not in caplog.text
    assert app._refreshed == 0
    assert "loaded" in [m[0] for m in drain(app)]
    app._idle()
    assert app.inbox.empty()


def test_refresh__no_refresh_function_starts_no_thread(tmp_path):
    app = loaded_app(tmp_path, refresh_ids=None)
    app._load()
    assert app._refresh_thread is None


def test_refresh__nothing_starts_once_the_program_is_stopping(tmp_path):
    app = loaded_app(tmp_path, refresh_ids=never)
    app.stop()
    app._start_refresh(app._archive)
    assert app._refresh_thread is None


def test_refresh__stop_joins_the_refresh_thread(tmp_path):
    refresh = BlockingRefresh()
    app = loaded_app(tmp_path, refresh_ids=refresh)
    app._load()
    assert refresh.entered.wait(LIMIT)
    refresh.release.set()
    app.stop(timeout=LIMIT)
    assert not app._refresh_thread.is_alive()


@pytest.mark.parametrize("state, ready", [("play", False), ("pause", True), ("stop", True), ("ended", True)])
def test_refresh__ready_only_while_a_show_plays(state, ready):
    app = new_app()
    app.controller.play_state = state
    assert app._swap_ready() is ready


def test_refresh__wait_polls_on_stop_and_gives_up_when_stop_is_set():
    app = new_app()
    app._stop = WaitLog(answer=False)  # the 30 s passed with no stop
    assert app._swap_wait() is True
    assert app._stop.waits == [app_mod.SWAP_POLL]
    app = new_app()
    app.stop()
    assert app._swap_wait() is False  # returns at once: stop is set


def test_refresh__default_refresh_asks_the_archive_when_it_can():
    asked = []
    archive = types.SimpleNamespace(refresh_ids=lambda lock, ready, wait: asked.append((lock, ready, wait)) or ["x"])
    assert app_mod.default_refresh(archive, "L", "R", "W") == ["x"] and asked == [("L", "R", "W")]
    assert app_mod.default_refresh(object(), "L", "R", "W") == []  # an archive of another kind has nothing to refresh


def test_refresh__idle_rebuilds_the_snapshot_for_an_update_as_before(tmp_path):
    app = loaded_app(tmp_path)
    app._load()
    drain(app)
    app._updater = types.SimpleNamespace(last_update_time=1)
    app._seen_update = 0
    app._idle()
    assert [m[0] for m in drain(app)] == ["snapshot"]
    app._idle()
    assert app.inbox.empty()


# --- the default room search -------------------------------------------------------------------------------------


def test_default_find_player__one_search_without_a_jack_and_a_found_room_is_wired(monkeypatch):
    seen = []
    room = types.SimpleNamespace()
    room.play_state_observer = lambda callback: seen.append("state")
    room.property_observer = lambda name: lambda callback: seen.append(name)

    def choose(name, make_jack, discover):
        seen.append(("choose", name, make_jack()))  # the jack maker it is given builds nothing
        return (room, None) if name == "Here" else (make_jack(), name)

    monkeypatch.setattr(sonos, "choose_player", choose)
    assert app_mod.default_find_player("Here", None) is room
    assert seen == [("choose", "Here", None), "state", "playlist-pos"]
    assert app_mod.default_find_player("Gone", None) is None


def test_default_saved_room__reads_the_option(monkeypatch):
    monkeypatch.setattr(config, "optd", {"SONOS_SPEAKER": "  Kitchen "})
    assert app_mod.default_saved_room() == "Kitchen"


# --- Tapes rows --------------------------------------------------------------------------------------------------


class RowTape:
    def __init__(self, ident, artist="A", **fields):
        self.identifier, self.artist = ident, artist
        self.__dict__.update(fields)

    def venue(self, tracknum=0):
        return "Hall"


def facts_app(tapes):
    app = new_app()
    app._archive = types.SimpleNamespace(tape_dates={ISO: tapes}, best_tape=lambda date, resort=False: tapes[0])
    return app


def test_rows__do_facts_fills_rows_beside_the_names():
    app = facts_app([RowTape("a1", kind="SBD", avg_rating=4.67, num_reviews=4),
                     RowTape("a2", kind="AUD", avg_rating=0.0, num_reviews=3),
                     RowTape("a3", kind="FM", avg_rating=0.2, num_reviews=3),
                     RowTape("a4")])  # a tape of an archive that has no ratings
    app._do_facts(ISO)
    assert app._facts[ISO][1] == ("a1", "a2", "a3", "a4")
    assert app.tape_rows(ISO) == (("SBD", 4.5, 4), ("AUD", None, 0), ("FM", 0.0, 3), (None, None, 0))
    assert app.tape_rows("2000-01-01") is None  # a date nobody has read yet


def test_rows__are_dropped_with_the_facts_when_the_cache_is_full(monkeypatch):
    monkeypatch.setattr(app_mod, "FACTS_KEPT", 1)
    app = facts_app([RowTape("a1")])
    app._do_facts(ISO)
    app._archive.tape_dates["1977-05-09"] = [RowTape("b1")]
    app._do_facts("1977-05-09")
    assert set(app._rows) == {"1977-05-09"} == set(app._facts)


def test_rows__reach_the_controllers_tape_list():
    app = facts_app([RowTape("a1", kind="SBD", avg_rating=5.0, num_reviews=2), RowTape("a2", kind="AUD")])
    app._snap = adapters.Snapshot((ISO,), {ISO: ("Grateful Dead",)}, {ISO: 2}, (1977,))
    app.controller.on_ip("10.0.0.2")
    app.controller.on_loaded(adapters.DateModel(app._snap), None)
    app._do_facts(ISO)
    app.controller._focus_iso = lambda state: ISO  # the dial opens on today, which this archive does not have
    app.controller._open_tapes(app.controller.state, app.controller.state)
    assert app.controller._tapes.rows == (("SBD", 5.0, 2), ("AUD", None, 0))


# --- chips ---------------------------------------------------------------------------------------------------------


class ChipAdapter:
    """A player adapter whose `lossless` answer depends on what was loaded before it was asked."""

    def __init__(self, is_sonos, lossless_after_load=True):
        self.is_sonos, self.loaded, self._after = is_sonos, False, lossless_after_load
        self.player = types.SimpleNamespace(room_name="Kitchen")

    def insert_tape(self, tape):
        self.loaded = True

    def lossless(self):
        return self.loaded and self._after

    def play(self, wait=True):
        pass


def play_once(tape, adapter):
    app = new_app()
    app._archive, app._adapter = types.SimpleNamespace(tape_dates={ISO: [tape]}), adapter
    app.execute(("play", ISO, 0, 0))
    (shown,) = [m for m in drain(app) if m[0] == "playing"]
    return shown[1]


@pytest.mark.parametrize("kind, sbd, mtx", [(showdata.SBD, True, False), (showdata.MATRIX, False, True),
                                             (showdata.AUD, False, False), (showdata.FM, False, False),
                                             (showdata.UNKNOWN, False, False)])
def test_chips__sbd_and_mtx_follow_the_kind(kind, sbd, mtx):
    shown = play_once(RowTape("gd1977-05-08.x", kind=kind, format=[], tracks=lambda: [], stream_only=lambda: False),
                      ChipAdapter(False))
    assert isinstance(shown, Tape) and (shown.sbd, shown.mtx) == (sbd, mtx)


def test_chips__a_tape_without_a_kind_is_read_from_its_identifier_and_stream_only():
    plain = RowTape("gd1977-05-08.sbd.x", tracks=lambda: [], stream_only=lambda: False)
    streamed = RowTape("gd1977-05-08.x", tracks=lambda: [], stream_only=lambda: True)
    assert play_once(plain, ChipAdapter(False)).sbd
    assert play_once(streamed, ChipAdapter(False)).sbd


def test_chips__flac_is_what_the_room_was_given_asked_after_the_load():
    tape = RowTape("t", kind=showdata.SBD, tracks=lambda: [], stream_only=lambda: False)
    assert play_once(tape, ChipAdapter(True)).flac  # False before insert_tape, True after
    assert not play_once(tape, ChipAdapter(True, lossless_after_load=False)).flac
    assert not play_once(tape, ChipAdapter(False)).flac  # the jack never shows it, whatever it was given


def test_chips__lossless_is_true_only_when_every_queued_url_is_flac(make_tape):
    flac = World(make_tape(sum([track_files(f"t{n}") for n in (1, 2, 3)], []), lossless_on=True))
    adapter = adapters.PlayerAdapter(flac.player)
    assert adapter.lossless() is False  # nothing loaded yet
    flac.load()
    assert adapter.lossless() is True
    urls = list(flac.player._show.urls)
    flac.player._show.urls = urls[:2] + [urls[2][:-len(".flac")] + ".mp3"]
    assert adapter.lossless() is False  # one lossy file spoils it
    flac.player._show.urls = []
    assert adapter.lossless() is False


def test_chips__lossless_is_false_for_lossy_files_and_for_the_jack(make_tape):
    lossy = World(make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2, 3)], []), lossless_on=False))
    lossy.load()
    assert adapters.PlayerAdapter(lossy.player).lossless() is False
    jack = types.SimpleNamespace(_show=types.SimpleNamespace(urls=["http://h/a.flac"]))
    assert adapters.PlayerAdapter(jack).lossless() is False


# --- Sonos queue titles --------------------------------------------------------------------------------------------


def queue_of(world, show):
    world.speaker.forget()
    world.player._send_load(show)
    return [item["title"] for item in world.speaker.queue]


def retitled(tape, titles):
    for track, title in zip(tape.tracks(), titles):
        track.title = title
    return tape


def test_titles__the_didl_branch_sends_clean_titles(make_tape):
    tape = retitled(make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2, 3)], [])),
                    ["Rattlesnake (sbd)", "[aud] Robot Stop", "gd1977-05-08.mp3"])
    world = World(tape)
    urls = [f"http://h/a/t{n}.mp3" for n in (1, 2, 3)]
    assert queue_of(world, sonos._Show(tape, tape.tracks(), urls)) == ["Rattlesnake", "Robot Stop", "Track 3"]


def test_titles__the_plain_uri_branch_sends_clean_titles_too(make_tape):
    tape = retitled(make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2, 3)], [])),
                    ["Hot Water [04:32]", "Gamma Knife - AUD", "gd1977-05-08.mp3"])
    world = World(tape)
    urls = [f"http://h/a/t{n}.wav" for n in (1, 2, 3)]  # a type with no MIME entry goes in as a plain address
    assert queue_of(world, sonos._Show(tape, tape.tracks(), urls)) == ["Hot Water", "Gamma Knife", "Track 3"]
    assert {call[0] for call in world.speaker.calls} >= {"add_uri_to_queue"}
    assert "add_to_queue" not in {call[0] for call in world.speaker.calls}


def test_titles__track_n_is_the_place_in_the_whole_tape_not_in_the_room(make_tape):
    tape = retitled(make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2, 3, 4)], [])),
                    ["kglw2022-10-02d1t01", "kglw2022-10-02d1t02", "kglw2022-10-02d1t03", "kglw2022-10-02d1t04"])
    tracks = tape.tracks()
    world = World(tape)
    kept = [tracks[1], tracks[3]]  # the room kept the 2nd and the 4th
    urls = [f"http://h/a/t{n}.mp3" for n in (2, 4)]
    assert queue_of(world, sonos._Show(tape, kept, urls)) == ["Track 2", "Track 4"]


def test_titles__a_track_the_tape_does_not_list_takes_its_place_in_the_queue(make_tape):
    tape = make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2)], []))
    other = [types.SimpleNamespace(title="gd1977-05-08.mp3"), types.SimpleNamespace(title="gd1977-05-09.mp3")]
    world = World(tape)
    urls = [f"http://h/a/t{n}.mp3" for n in (1, 2)]
    assert queue_of(world, sonos._Show(tape, other, urls)) == ["Track 1", "Track 2"]

    class NoListing:
        def __getattr__(self, name):
            return getattr(tape, name)

        def tracks(self):
            raise RuntimeError("no listing")

    assert queue_of(world, sonos._Show(NoListing(), other, urls)) == ["Track 1", "Track 2"]


def test_titles__a_nameless_title_is_never_blank(make_tape):
    tape = retitled(make_tape(sum([track_files(f"t{n}", label=None) for n in (1, 2)], [])), [None, "  "])
    world = World(tape)
    urls = [f"http://h/a/t{n}.mp3" for n in (1, 2)]
    assert queue_of(world, sonos._Show(tape, tape.tracks(), urls)) == ["Track 1", "Track 2"]
