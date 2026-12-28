"""Tests of the end of a show on the jack: mpv goes idle and reports track -1. Every case goes through the app's
message path (`App._receive`, `App.execute`) with a fake jack; none calls `on_ended()` itself."""
import concurrent.futures
import datetime
import json
import logging
import time
import types

import pytest
from PIL import Image, ImageDraw

from timemachine import config  # noqa: F401  (config before utils)
from timemachine import GD, sonos
from timemachine.ui import adapters, menus, screens, text, theme
from timemachine.ui import settings as ui_settings
from timemachine.ui.input import InputEvent

from .test_ui_app import FLOW_DATES, SAVED_CURRENT, load_with_state, make_app, open_dial, played
from .ui_fakes import AppClock, RecordingRenderer

FIRST, SECOND = FLOW_DATES[0], FLOW_DATES[1]


class Jack:
    """A jack player that records its calls. `pos` is the playlist position mpv reports: -1 once it is idle."""

    def __init__(self):
        self.calls, self.play_kwargs, self.pos, self.core = [], [], 0, False  # `core` is core-idle: an Exception in it is raised on a read
        self.playlist = [None] * 3  # the adapter clamps a jump to its length; Rig sizes it to the show

    def insert_tape(self, tape):
        self.calls.append(("insert_tape", tape.identifier))

    def play(self, *args, **kwargs):
        self.calls.append(("play",))
        self.play_kwargs.append(kwargs)

    def pause(self):
        self.calls.append(("pause",))

    def stop(self):
        self.calls.append(("stop",))

    def jump_to(self, index):
        self.calls.append(("jump_to", index))

    def fseek(self, delta, flag):
        self.calls.append(("fseek", delta))

    def _set_property(self, name, value):
        self.calls.append(("_set_property", name, value))
        if name == "playlist-pos":
            self.pos = value

    def _core_idle(self):
        if isinstance(self.core, Exception):
            raise self.core
        return self.core

    def get_prop(self, name):
        if name == "core-idle":
            return self._core_idle()
        return {"playlist-pos": self.pos, "volume": 100.0, "audio-device": "pulse"}.get(name)

    def progress(self):
        return 1.0, 200.0, time.monotonic()

    def named(self, name):
        return [c for c in self.calls if c[0] == name]


class TimedJack(Jack):
    """A jack that is silent until `start_after` seconds after a play (None: never). Its waits take no time of their
    own: they move the app's clock, and one with no limit fails the test."""

    def __init__(self, clock, start_after=0.0):
        super().__init__()
        self.clock, self.start_after, self.sound_at, self.waits = clock, start_after, None, []

    def play(self, *args, **kwargs):
        super().play(*args, **kwargs)
        self.sound_at = None if self.start_after is None else self.clock() + self.start_after

    def _core_idle(self):
        return self.sound_at is None or self.clock() < self.sound_at

    def wait_for_property(self, name, cond=lambda value: value, level_sensitive=True, timeout=None):
        assert timeout is not None, f"a wait for {name} with no limit"
        self.waits.append((name, timeout))
        if cond(self.get_prop(name)):
            return
        if self.sound_at is not None and self.sound_at - self.clock() <= timeout:
            self.clock.advance(self.sound_at - self.clock())
            return
        self.clock.advance(timeout)
        raise TimeoutError(name)


class Tape:
    artist = "Grateful Dead"

    def __init__(self, iso, count):
        self.identifier, self.count = f"gd{iso}", count

    def tracks(self):
        return [type("Track", (), {"title": f"Song {i + 1}"})() for i in range(self.count)]

    def venue(self, tracknum=0):
        return "Barton Hall"

    def stream_only(self):
        return False


class Archive:
    collection_list = ["GratefulDead"]

    def __init__(self, count):
        self.tape_dates = {d: [Tape(d, count)] for d in FLOW_DATES}
        self.dates = list(FLOW_DATES)


class Rig:
    """An App on a fake jack with a show of `tracks` tracks playing, driven only through its message path."""

    def __init__(self, tmp_path, tracks=3, tour=False, start=True, make_jack=None, **settings):
        clock = AppClock()
        self.jack = make_jack(clock) if make_jack else Jack()
        self.app = make_app(RecordingRenderer(), clock,
                            settings=ui_settings.Settings(tour=tour, seen_dial_hint=True, **settings),
                            state_path=str(tmp_path / "etree_state.json"))
        self.app._archive = Archive(tracks)
        self.app._adapter = adapters.PlayerAdapter(self.jack)
        self.jack.playlist = [None] * tracks
        self.ctl = self.app.controller
        self.seen = []  # every message the app took, by kind and first argument
        receive = self.app._receive
        self.app._receive = lambda message: (self.seen.append(message[:2]), receive(message))[1]
        open_dial(self.app)
        if start:
            self.select(FIRST)

    def event(self, kind, control, **kw):
        return InputEvent(kind, control, self.app.clock(), self.ctl.screen, **kw)

    def press(self, control):
        self.app.handle(self.event("press", control))

    def hold(self, control):
        self.app.handle(self.event("hold", control, label="HOLD"))

    def select(self, iso):
        """Pick the date on the Dial (from Playing a knob turn goes there first) and let the show start."""
        if self.ctl.state != "dial":
            self.app.handle(self.event("turn", "year", direction=1, steps=1))
        self.ctl.model.set_date(datetime.date.fromisoformat(iso))
        self.press("select")
        self.pump()

    def pump(self):
        """Run what is queued for ui-player, then let the app read what came back."""
        for _ in range(10):
            while not self.app.work.empty():
                self.app.execute(self.app.work.get_nowait())
            self.app.tick()
            if self.app.work.empty() and self.app.inbox.empty():
                return

    def read(self):
        """One idle read of ui-player, then what it posted."""
        self.app._idle()
        self.pump()

    def count(self, *message):
        return sum(1 for seen in self.seen if seen[:len(message)] == message)

    def recv(self, *message):
        with self.app._ctl:
            self.app._receive(message)
            self.app._dispatch()

    def position(self, track, pos=1.0):
        self.recv("position", pos, 200.0, self.app.clock(), track)

    def idle(self):
        """What mpv reports once it has nothing left to play."""
        self.jack.pos = -1
        self.recv("track", -1)

    def skip_to_last(self, last):
        """Taps FFwd until the burst aims at track `last`, lets it go out, and leaves the jump unrun."""
        for _ in range(last):
            self.press("ffwd")
        self.app.clock.advance(1.0)
        self.app.tick()

    @property
    def ended(self):
        return self.ctl.state == "paused" and self.ctl.play_state == "ended"

    def plays(self):
        return [i for i in list(self.app.work.queue) if i[0] == "play"]


@pytest.fixture
def rig(tmp_path):
    return Rig(tmp_path)


# ---------------------------------------------------------------- the end rule


def test_minus_one_after_the_last_track_gives_ended(rig):
    rig.position(2)
    rig.idle()
    assert rig.ended


def test_ended_also_with_a_seek_still_in_flight(rig):
    rig.position(2)
    rig.hold("ffwd")  # a held FFwd: its seek has not returned when mpv goes idle
    assert rig.ctl._pending["seek"] == 1
    rig.idle()
    assert rig.ended


def test_a_one_track_show_ends_at_its_only_track(tmp_path):
    rig = Rig(tmp_path, tracks=1)
    rig.idle()
    assert rig.ended


def test_a_paused_show_ends_too(rig):
    rig.position(2)
    rig.press("play_pause")
    rig.pump()
    assert rig.ctl.play_state == "pause"
    rig.idle()
    assert rig.ended


def test_the_end_with_tour_on_travels_to_the_next_show(tmp_path):
    rig = Rig(tmp_path, tour=True)
    rig.position(2)
    rig.idle()
    assert rig.ctl.state == "travel"
    assert [p[:2] for p in rig.plays()] == [("play", SECOND)]


def test_a_repeated_minus_one_starts_one_tour_load(tmp_path):
    rig = Rig(tmp_path, tour=True)
    rig.position(2)
    rig.idle()
    rig.recv("track", -1)
    rig.recv("track", -1)
    assert len(rig.plays()) == 1


def test_minus_one_then_none_starts_one_tour_load(tmp_path):
    rig = Rig(tmp_path, tour=True)
    rig.position(2)
    rig.idle()
    rig.recv("track", None)
    assert len(rig.plays()) == 1


def test_a_repeated_minus_one_keeps_the_ended_screen(rig):
    rig.position(2)
    rig.idle()
    posts = len(rig.app.renderer.posts)
    rig.recv("track", -1)
    rig.position(-1, pos=None)
    assert rig.ended and len(rig.app.renderer.posts) == posts


def test_minus_one_with_nothing_loaded_is_ignored(tmp_path):
    rig = Rig(tmp_path, start=False)
    rig.recv("track", -1)  # mpv's first report, before any show
    rig.position(-1, pos=None)
    assert rig.ctl.state == "dial" and rig.ctl.tape is None
    rig.ctl.play_state = "play"  # a state that should not occur: still no show to end
    rig.recv("track", -1)
    assert rig.ctl.state == "dial" and not rig.ctl._end_told


def test_minus_one_during_a_load_is_ignored(rig):
    rig.position(2)
    rig.app.handle(rig.event("turn", "year", direction=1, steps=1))
    rig.ctl.model.set_date(datetime.date.fromisoformat(SECOND))
    rig.press("select")  # the load is in flight: its play has not run
    assert rig.ctl.loading is not None
    before = (rig.ctl.track, rig.ctl._player_track)
    rig.recv("track", -1)
    assert rig.ctl.state == "travel" and rig.ctl.play_state == "play"
    assert (rig.ctl.track, rig.ctl._player_track) == before


def test_minus_one_while_a_load_waits_for_its_report_is_ignored_even_with_no_play_counted(rig):
    rig.position(2)
    rig.app.handle(rig.event("turn", "year", direction=1, steps=1))
    rig.ctl.model.set_date(datetime.date.fromisoformat(SECOND))
    rig.press("select")
    rig.ctl._pending["play"] = 0  # the play's count is closed, its `playing` is not here yet
    rig.recv("track", -1)
    assert rig.ctl.state == "travel" and rig.ctl.play_state == "play" and not rig.ctl._end_told


def test_minus_one_between_a_plays_report_and_its_count_is_ignored(tmp_path):
    rig = Rig(tmp_path, tracks=1)  # one track: the new show's own track is also its last
    rig.app.handle(rig.event("turn", "year", direction=1, steps=1))
    rig.ctl.model.set_date(datetime.date.fromisoformat(SECOND))
    rig.press("select")
    while True:  # commands ahead of the play (the show's facts) run first
        item = rig.app.work.get_nowait()
        rig.app.execute(item)
        if item[0] == "play":
            break
    while True:  # what came before the report is taken first
        message = rig.app.inbox.get_nowait()
        with rig.app._ctl:
            rig.app._receive(message)
        if message[0] == "playing":
            break  # the `done` of the play is still queued
    assert rig.ctl.loading is None and rig.ctl._pending["play"] == 1
    rig.recv("track", -1)
    assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"


def test_minus_one_during_a_switch_is_ignored(rig):
    rig.position(2)
    rig.ctl._pending["switch"] = 1  # the switch command is on ui-player
    rig.idle()
    assert rig.ctl.play_state == "play" and rig.ctl.state == "playing"
    rig.ctl._pending["switch"] = 0
    rig.ctl.state, rig.ctl._switch = "switching", "Kitchen"  # the menu waiting for the room
    rig.recv("track", -1)
    assert rig.ctl.play_state == "play" and rig.ctl.state == "switching"


@pytest.mark.parametrize("state", ["switching", "power", "setup"])
def test_minus_one_while_the_box_stops_the_player_is_ignored(rig, state):
    rig.position(2)
    rig.ctl.state, rig.ctl._switch = state, None  # a band change, a restart or Wi-Fi setup
    rig.recv("track", -1)
    assert rig.ctl.play_state == "play" and rig.ctl.state == state and not rig.ctl._end_told


def test_minus_one_after_stop_is_ignored(rig):
    rig.position(2)
    rig.press("stop")
    rig.pump()
    rig.idle()
    assert rig.ctl.play_state == "stop"
    assert rig.ctl._player_track == 2 and rig.ctl.track == 2


def test_minus_one_with_a_stop_in_flight_is_ignored(rig):
    rig.position(2)
    rig.press("stop")  # the stop is queued, not run
    rig.ctl.play_state = "play"
    assert rig.ctl._pending["stop"] == 1
    rig.idle()
    assert rig.ctl.play_state == "play"


def test_minus_one_with_a_jump_pending_is_ignored(tmp_path):
    rig = Rig(tmp_path, tracks=10)
    rig.skip_to_last(9)
    assert rig.ctl._pending["jump_to"] == 1
    rig.position(9)
    rig.idle()
    assert rig.ctl.play_state == "play" and rig.ctl._player_track == 9 and rig.ctl.state == "playing"


def test_minus_one_with_a_skip_burst_open_is_ignored(tmp_path):
    rig = Rig(tmp_path, tracks=10)
    rig.position(9)
    rig.press("ffwd")  # the burst stays open until it has been quiet for a moment
    rig.press("rewind")
    rig.press("ffwd")
    assert rig.ctl._burst is not None
    track = rig.ctl.track
    rig.idle()
    assert rig.ctl.play_state == "play" and rig.ctl._player_track == 9 and rig.ctl.track == track


def test_a_stalled_show_that_ends_is_no_longer_offline(rig):
    rig.position(2)
    rig.ctl.offline = True  # the stall flag was up when mpv ran out
    rig.idle()
    assert rig.ended and rig.ctl.offline is False


def test_minus_one_after_a_track_the_show_has_no_title_for_is_ignored(rig):
    rig.position(3)  # mpv's list is longer than the titles: the last title is not the last file
    rig.idle()
    assert rig.ctl.play_state == "play" and rig.ctl.state == "playing"


def test_minus_one_on_track_4_of_10_is_ignored(tmp_path):
    rig = Rig(tmp_path, tracks=10)
    rig.position(3)
    rig.idle()
    assert rig.ctl.play_state == "play" and rig.ctl.state == "playing"
    assert rig.ctl.track == 3 and rig.ctl._player_track == 3


# ---------------------------------------------------------------- the message path


def test_a_minus_one_ignored_during_a_jump_to_the_last_track_ends_the_show_at_the_next_position(tmp_path):
    rig = Rig(tmp_path, tracks=10)
    rig.skip_to_last(9)
    plays = len(rig.jack.named("play"))  # the show's own start
    rig.position(9)
    rig.recv("track", -1)  # the one -1 of this end comes while the jump is in flight
    assert not rig.ended
    rig.pump()  # the jump returns
    assert rig.jack.named("_set_property") == [("_set_property", "playlist-pos", 9)] and not rig.ended
    assert rig.jack.named("jump_to") == [] and len(rig.jack.named("play")) == plays
    rig.jack.pos = -1
    rig.position(-1, pos=None)  # mpv has nothing to read: no time, track -1
    assert rig.ended
    assert rig.ctl._player_track == 9  # the -1 was never stored


def test_a_position_with_track_minus_one_is_not_stored_or_adopted(rig):
    rig.position(1)
    rig.position(-1, pos=7.5)
    assert rig.ctl._player_track == 1 and rig.ctl.track == 1 and rig.ctl.play_state == "play"


def test_an_old_shows_last_index_and_a_stale_minus_one_do_not_end_a_new_show(rig):
    rig.position(2)  # the old show is on its last track
    rig.select(SECOND)
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == SECOND
    rig.idle()  # mpv's -1 from the old show reaches the new one
    assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"


def test_a_stale_minus_one_position_after_a_play_press_does_not_bring_ended_back(rig):
    rig.position(2)
    rig.idle()
    assert rig.ended
    rig.press("play_pause")  # Play after the end
    assert rig.ctl.play_state == "play" and rig.ctl.state == "playing"
    rig.position(-1, pos=None)  # a reading taken before the press, delivered after it
    rig.recv("track", -1)
    assert rig.ctl.play_state == "play" and rig.ctl.state == "playing"


def test_a_stale_position_of_the_last_track_does_not_let_a_stale_minus_one_end_the_restart(rig):
    rig.position(2)
    rig.idle()
    rig.press("play_pause")
    rig.position(2, pos=190.0)  # a reading taken before the press, delivered after it
    rig.recv("track", -1)
    assert rig.ctl.play_state == "play" and rig.ctl.state == "playing"


def test_a_track_of_zero_or_more_lets_the_next_end_through(rig):
    rig.position(2)
    rig.idle()
    rig.press("play_pause")
    rig.recv("track", 0)  # the restart reports track 1
    rig.position(2)
    rig.idle()
    assert rig.ended


def test_the_latch_is_cleared_by_a_switch_and_by_a_new_show(rig):
    rig.position(2)
    rig.idle()
    assert rig.ctl._end_told
    rig.ctl.state, rig.ctl._switch = "switching", "Kitchen"
    rig.ctl.on_switched(True, "Kitchen", "")
    assert not rig.ctl._end_told
    rig.ctl._end_told = True
    rig.ctl._reset_play()
    assert not rig.ctl._end_told


def test_a_sonos_none_still_gives_ended(rig):
    rig.recv("track", None)
    assert rig.ended


# ---------------------------------------------------------------- skip, hold-skip and save after the end


def test_at_end_is_true_only_for_a_jack_whose_position_is_below_zero():
    jack = Jack()
    adapter = adapters.PlayerAdapter(jack)
    jack.pos = -1
    assert adapter.at_end() is True
    for pos in (0, 5, None):
        jack.pos = pos
        assert adapter.at_end() is False


def test_at_end_is_false_on_sonos():
    class Room(sonos.SonosPlayer):
        def __init__(self):
            pass

        def get_prop(self, name):
            return -1

    assert adapters.PlayerAdapter(Room()).at_end() is False


def test_skip_and_hold_skip_after_the_end_never_reach_the_jack(rig):
    rig.position(2)
    rig.idle()
    rig.press("rewind")
    rig.app.clock.advance(1.0)
    rig.pump()
    rig.hold("ffwd")
    rig.hold("rewind")
    rig.pump()
    assert rig.jack.named("jump_to") == [] and rig.jack.named("fseek") == []


def test_execute_of_a_jump_and_a_seek_after_the_end_does_nothing(rig):
    rig.jack.pos = -1
    rig.app.execute(("jump_to", 1))
    rig.app.execute(("seek", 30))
    assert rig.jack.named("jump_to") == [] and rig.jack.named("fseek") == []
    assert rig.jack.named("_set_property") == [] and rig.jack.named("seek") == []  # the jump now goes out as these


def test_a_jump_and_a_seek_on_a_playing_jack_still_reach_it(rig):
    rig.jack.pos = 1
    plays = len(rig.jack.named("play"))  # the show's own start
    rig.app.execute(("jump_to", 2))
    rig.app.execute(("seek", 30))
    assert rig.jack.named("_set_property") == [("_set_property", "playlist-pos", 2)]
    assert rig.jack.named("jump_to") == [] and len(rig.jack.named("play")) == plays
    assert rig.jack.named("fseek") == [("fseek", 30)]


def saved(rig):
    with open(rig.app._state_path) as f:
        return json.load(f)


def test_the_save_after_the_jacks_end_writes_null(rig):
    rig.position(2)
    rig.idle()
    rig.app.execute(("save",))
    assert saved(rig)["TRACK_NUM"] is None


def test_the_save_after_the_sonos_end_writes_null(tmp_path):
    class Room(sonos.SonosPlayer):
        def __init__(self):
            self._show, self._ended, self._volume = object(), True, 50

    rig = Rig(tmp_path)
    rig.app._adapter = adapters.PlayerAdapter(Room())
    rig.app.execute(("save",))
    assert saved(rig)["TRACK_NUM"] is None


def test_the_save_of_a_normal_track_is_unchanged(rig):
    rig.jack.pos = 3
    rig.app.execute(("save",))
    assert saved(rig)["TRACK_NUM"] == 3


@pytest.mark.parametrize("value", [-1, None])
def test_a_saved_minus_one_or_null_still_boots_to_the_dial(tmp_path, value):
    app = load_with_state(tmp_path, json.dumps(dict(SAVED_CURRENT, TRACK_NUM=value)))
    assert app.controller.state == "dial" and played(app) == []


# ---------------------------------------------------------------- play on the jack


def slow_rig(tmp_path, start_after, **kw):
    """A Rig on a jack that is silent for `start_after` seconds after each play; nothing is selected yet."""
    return Rig(tmp_path, start=False, make_jack=lambda clock: TimedJack(clock, start_after), **kw)


def test_the_wait_for_sound_is_10_seconds():
    assert adapters.PLAY_WAIT == 10.0


def test_play_after_the_end_sets_the_position_to_0_before_it_plays(rig):
    rig.position(2)
    rig.idle()
    rig.press("play_pause")
    rig.pump()
    names = [c for c in rig.jack.calls if c[0] in ("_set_property", "play")]
    assert names[-2:] == [("_set_property", "playlist-pos", 0), ("play",)]
    assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"
    rig.recv("track", 0)
    rig.position(0)
    assert rig.ctl.track == 0 and rig.ctl.state == "playing"


def test_the_play_of_the_jack_does_not_wait_inside_the_player(rig):
    rig.jack.play_kwargs.clear()
    adapters.PlayerAdapter(rig.jack).play()
    assert rig.jack.play_kwargs == [{"wait": False}]


def test_a_plain_resume_does_not_touch_the_position(rig):
    rig.position(1)
    rig.press("play_pause")
    rig.pump()
    rig.press("play_pause")
    rig.pump()
    assert rig.jack.named("play") and rig.jack.named("_set_property") == []


def test_a_jack_that_starts_returns_true_after_a_wait_for_core_idle():
    clock = AppClock()
    jack = TimedJack(clock, start_after=4.0)
    assert adapters.PlayerAdapter(jack).play() is True
    assert jack.waits == [("core-idle", adapters.PLAY_WAIT)] and clock() == 1000.0 + 4.0


def test_a_jack_that_never_starts_returns_false_after_10_seconds_and_says_so(caplog):
    clock = AppClock()
    jack = TimedJack(clock, start_after=None)
    with caplog.at_level(logging.WARNING, logger=adapters.logger.name):
        assert adapters.PlayerAdapter(jack).play() is False
    assert clock() == 1000.0 + 10.0
    assert logging.WARNING in {r.levelno for r in caplog.records} and not {r.levelno for r in caplog.records} - {logging.WARNING}


def test_a_jack_without_a_wait_counts_as_started():
    assert adapters.PlayerAdapter(Jack()).play() is True


def test_a_sonos_room_plays_as_before():
    class Room(sonos.SonosPlayer):
        def __init__(self):
            self.plays = []

        def play(self, *args, **kwargs):
            self.plays.append((args, kwargs))

    room = Room()
    assert adapters.PlayerAdapter(room).play() is True
    assert room.plays == [((), {})]


# ---------------------------------------------------------------- no endless wait inside GD.py


class GdJack:
    """GDPlayer's own play, seek_to, jump_to, fseek and reset_audio_device on a fake mpv, as the real class has
    wait_for_property. Its sound never starts; a wait with no limit fails the test and a wait moves the clock."""

    play, seek_to, jump_to, fseek = GD.GDPlayer.play, GD.GDPlayer.seek_to, GD.GDPlayer.jump_to, GD.GDPlayer.fseek
    reset_audio_device = GD.GDPlayer.reset_audio_device

    def __init__(self, clock, device="pulse"):
        self.clock, self.waits, self.moves = clock, [], []
        self.playlist = [{"filename": f"t{n}"} for n in range(5)]
        self.props = {"pause": False, "playlist-pos": 2, "duration": 200.0, "time-pos": 0.0, "audio-device": device,
                      "core-idle": True}
        self.default_audio_device = "auto"

    def wait_for_property(self, name, cond=lambda value: value, level_sensitive=True, timeout=None):
        assert timeout is not None, f"a wait for {name} with no limit"
        self.waits.append((name, timeout))
        if cond(self.get_prop(name)):
            return
        self.clock.advance(timeout)
        raise TimeoutError(name)

    def wait_until_playing(self):
        self.wait_for_property("core-idle", lambda idle: not idle)

    def get_prop(self, name):
        return self.props.get("playlist-pos" if name == "playlist-playing-pos" else name)  # mpv acts at once

    def _set_property(self, name, value):
        self.props[name] = value
        self.moves.append((name, value))

    def insert_tape(self, tape):
        pass

    def status(self):
        pass

    def seek(self, destination, reference):
        self.moves.append(("seek", destination, reference))

    def stop_pulse_audio(self):
        pass

    def restart_pulse_audio(self):
        pass


@pytest.fixture
def gd(monkeypatch):
    monkeypatch.setattr(GD, "time", types.SimpleNamespace(sleep=lambda seconds: None))
    clock = AppClock()
    jack = GdJack(clock)
    return types.SimpleNamespace(jack=jack, clock=clock, adapter=adapters.PlayerAdapter(jack))


def waited_within_the_limit(world):
    assert world.jack.waits
    assert all(timeout <= adapters.PLAY_WAIT for _, timeout in world.jack.waits)
    assert world.clock() - 1000.0 <= adapters.PLAY_WAIT * len(world.jack.waits)


def test_a_jump_to_does_not_wait_for_the_sound(gd):
    gd.adapter.jump_to(4)
    assert gd.jack.moves == [("playlist-pos", 4)]
    assert gd.jack.waits == [] and gd.clock() == 1000.0


def test_a_seek_returns_when_the_sound_never_starts(gd):
    gd.adapter.player.fseek(30, 0)
    assert ("seek", 30.0, "absolute") in gd.jack.moves
    waited_within_the_limit(gd)


def test_a_play_from_the_null_device_returns_after_at_most_two_waits(gd):
    gd.jack.props["audio-device"] = "null"
    assert gd.adapter.play() is False
    assert [name for name, _ in gd.jack.waits] == ["audio-device", "core-idle"]
    waited_within_the_limit(gd)


def test_a_switch_back_to_the_jack_returns_when_the_sound_never_starts(gd, tmp_path):
    class Room(sonos.SonosPlayer):
        def __init__(self):
            pass

        def stop(self):
            pass

        def close(self):
            pass

    rig = Rig(tmp_path)
    rig.app._adapter, rig.app._jack, rig.app._speaker_name = adapters.PlayerAdapter(Room()), gd.jack, "Kitchen"
    rig.app._save_speaker = lambda target: None
    rig.app.execute(("switch", "", 2, 5.0, "play"))
    rig.pump()
    assert rig.count("switched") == 1 and rig.app._adapter.player is gd.jack
    waited_within_the_limit(gd)


def test_a_wait_that_is_given_a_limit_keeps_it(gd):
    assert gd.jack.wait_for_property("core-idle", lambda idle: not idle, timeout=3) is False
    assert gd.jack.waits[-1] == ("core-idle", 3)


def test_a_wait_that_is_given_no_limit_by_name_gets_the_limit(gd):
    assert gd.jack.wait_for_property("core-idle", lambda idle: not idle, timeout=None) is False
    assert gd.jack.waits[-1] == ("core-idle", adapters.PLAY_WAIT)


def test_a_wait_given_its_limit_by_position_keeps_it_and_a_positional_none_gets_the_limit(gd):
    assert gd.jack.wait_for_property("core-idle", lambda idle: not idle, True, 3) is False
    assert gd.jack.waits[-1] == ("core-idle", 3)
    assert gd.jack.wait_for_property("core-idle", lambda idle: not idle, True, None) is False
    assert gd.jack.waits[-1] == ("core-idle", adapters.PLAY_WAIT)


def test_a_wait_that_times_out_in_futures_is_a_false_too(gd, monkeypatch):
    def late(self, name, cond=lambda value: value, level_sensitive=True, timeout=None):
        raise concurrent.futures.TimeoutError()

    monkeypatch.setattr(GdJack, "wait_for_property", late)
    assert gd.jack.wait_for_property("core-idle") is False


def test_a_wait_that_comes_true_returns_true(gd):
    gd.jack.props["core-idle"] = False
    assert gd.jack.wait_for_property("core-idle", lambda idle: not idle) is True


def test_two_adapters_on_one_jack_wrap_it_once(gd):
    wrapped = vars(gd.jack)["wait_for_property"]
    adapters.PlayerAdapter(gd.jack)
    assert vars(gd.jack)["wait_for_property"] is wrapped
    gd.jack.wait_for_property("core-idle", lambda idle: not idle)
    assert len(gd.jack.waits) == 1


def test_a_sonos_room_and_a_class_without_a_wait_are_left_alone():
    class Room(sonos.SonosPlayer):
        def __init__(self):
            pass

        def wait_for_property(self, *args, **kwargs):
            pass

    jack = Jack()
    adapters.PlayerAdapter(jack)
    adapters.PlayerAdapter(Room())
    assert "wait_for_property" not in vars(jack) and "wait_for_property" not in vars(Room())


# ---------------------------------------------------------------- a load that is slow to start


def test_a_load_that_starts_at_12_seconds_gives_playing(tmp_path):
    rig = slow_rig(tmp_path, 12.0)
    rig.select(FIRST)
    assert rig.ctl.state == "travel" and rig.count("playing") == 0 and rig.ctl._pending["play"] == 1
    rig.app.clock.advance(2.0)
    rig.read()
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == FIRST
    assert rig.ctl._pending["play"] == 0 and rig.count("done", "play") == 1 and rig.count("playing") == 1


def test_a_load_that_is_slow_posts_no_position(tmp_path):
    rig = slow_rig(tmp_path, 12.0)
    rig.select(FIRST)
    rig.read()
    assert rig.count("position") == 0
    rig.app.clock.advance(2.0)
    rig.read()
    rig.read()
    assert rig.count("position") == 1


def test_a_load_that_never_starts_gives_couldnt_play_at_60_seconds_and_the_queue_runs(tmp_path):
    rig = slow_rig(tmp_path, None)
    rig.select(FIRST)
    assert rig.ctl.state == "travel"
    rig.app.clock.advance(50.0)
    rig.read()
    assert rig.ctl.state == "cantplay" and rig.count("playing") == 0
    rig.press("select")  # try again: its play runs although the first never reported
    rig.pump()
    assert len(rig.jack.named("play")) == 2 and len(rig.jack.named("insert_tape")) == 2
    assert rig.count("done", "play") == 1 and rig.count("playing") == 0  # the first one is settled, not shown
    assert rig.ctl._pending["play"] == 1  # the second waits for its sound


def test_stop_during_a_slow_load_stops_the_jack_and_shows_no_late_playing(tmp_path):
    rig = slow_rig(tmp_path, 12.0)
    rig.select(FIRST)
    rig.press("stop")
    rig.pump()
    assert rig.jack.named("stop") and rig.ctl.state == "dial"
    rig.app.clock.advance(5.0)
    rig.read()
    assert rig.count("playing") == 0 and rig.ctl.state == "dial"
    assert rig.ctl._pending["play"] == 0 and rig.ctl._pending["stop"] == 0
    assert rig.count("done", "play") == 1 and rig.count("done", "stop") == 1


def test_a_failing_command_leaves_a_silent_late_load_which_still_counts_once(tmp_path):
    rig = slow_rig(tmp_path, None)
    rig.select(FIRST)
    rig.jack.pause = lambda: 1 / 0
    rig.app.execute(("pause",))
    rig.pump()
    assert rig.count("done", "play") == 0 and rig.count("done", "pause") == 1  # no sound: the load stays late
    rig.jack.sound_at = rig.jack.clock()  # the sound comes late
    rig.app._idle()
    rig.pump()
    assert rig.count("done", "play") == 1 and rig.count("done", "pause") == 1


def test_a_core_idle_that_raises_or_is_none_keeps_the_load_waiting(tmp_path):
    for value in (RuntimeError("no property"), None):
        rig = slow_rig(tmp_path, 12.0)
        rig.select(FIRST)
        rig.jack.sound_at = None

        def broken(value=value):
            if isinstance(value, Exception):
                raise value
            return value

        rig.jack._core_idle = broken
        rig.read()
        assert rig.ctl.state == "travel" and rig.count("playing") == 0 and rig.app._late is not None


def test_a_player_swapped_for_a_room_drops_the_late_load_without_a_playing(tmp_path):
    class Room(sonos.SonosPlayer):
        def __init__(self):
            pass

        def get_prop(self, name):
            return None

    rig = slow_rig(tmp_path, None)
    rig.select(FIRST)
    rig.app._adapter = adapters.PlayerAdapter(Room())
    rig.read()
    assert rig.app._late is None and rig.count("playing") == 0 and rig.count("done", "play") == 1


def test_closing_with_a_load_that_never_starts_ends_the_worker_loop(tmp_path):
    rig = slow_rig(tmp_path, None)
    rig.select(FIRST)
    rig.app.stop()
    assert rig.app.work.get_nowait() is None
    rig.read()  # an idle read after the stop raises nothing and posts nothing


def test_a_fake_whose_play_returns_none_counts_as_started(rig):
    assert rig.ctl.state == "playing" and rig.app._late is None and rig.ctl._pending["play"] == 0


SHOWS_ON_THE_DAY = (("1977-12-17", 0, "GD"), ("2019-12-17", 0, "Osees"))


def test_a_this_day_row_reads_the_band_over_the_year_dot_and_venue():
    rows = menus.thisday_rows(SHOWS_ON_THE_DAY, ["Grateful Dead", "Osees"], ["Winterland", "Levitation"])
    assert [(r.text, r.value) for r in rows[:2]] == [
        ("Grateful Dead", "1977 \u00b7 Winterland"), ("Osees", "2019 \u00b7 Levitation")]


@pytest.mark.parametrize("venue", [None, ""])
def test_a_this_day_row_without_a_venue_reads_the_year_and_dots(venue):
    row = menus.thisday_rows(SHOWS_ON_THE_DAY[:1], ["Grateful Dead"], [venue])[0]
    assert (row.text, row.value) == ("Grateful Dead", "1977 \u00b7 ...")


def big_line_fits(name):
    """True when the Menu screen's own cut leaves the name whole."""
    draw = ImageDraw.Draw(Image.new("RGB", (screens.W, screens.H)))
    return text.fit(draw, name.upper(), theme.DISPLAY(24), screens.W - 30) == name.upper()


def test_every_band_name_fits_the_big_line_of_a_this_day_row_uncut():
    cut = [short for short, *_ in theme.BANDS.values() if not big_line_fits(short)]
    assert cut == []


def test_the_big_line_check_fails_for_a_name_that_is_too_long():
    assert not big_line_fits("The King Gizzard and the Lizard Wizard Tribute Band")



# ---------------------------------------------------------------- the whole sequence, tour off and on


def test_the_owners_sequence_with_tour_off(tmp_path):
    """Scenario: the last track ends under a held FFwd, Ended shows, Play restarts at track 1 on the Playing screen,
    a new date is picked and plays, and its own end is seen later.

    Owner        App/Controller        ui-player (fake jack)
      hold FFwd --> seek queued
                    mpv idle, -1 -----> Ended (no show follows)
                    seek runs ---------> nothing sent (the show is over)
      Play -------> resume ------------> playlist-pos 0, play
                    track 0, position 0 -> Playing at track 1
      Select -----> play SECOND -------> insert_tape, play
                    end again ---------> Ended
    """
    rig = Rig(tmp_path, tracks=3)
    rig.position(2)
    rig.hold("ffwd")
    rig.idle()
    assert rig.ended and rig.ctl._pending["seek"] == 1
    rig.pump()
    assert rig.jack.named("fseek") == [] and rig.ended and rig.ctl._pending["seek"] == 0
    rig.press("play_pause")
    rig.pump()
    assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"
    assert rig.jack.named("_set_property") == [("_set_property", "playlist-pos", 0)]
    rig.recv("track", 0)
    rig.position(0)
    assert rig.ctl.track == 0 and rig.ctl.state == "playing"
    rig.select(SECOND)
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == SECOND and rig.ctl.track == 0
    assert [c[1] for c in rig.jack.named("insert_tape")] == [f"gd{FIRST}", f"gd{SECOND}"]
    rig.position(2)
    rig.idle()
    assert rig.ended and rig.ctl.tape.date.isoformat() == SECOND


def test_the_owners_sequence_with_tour_on(tmp_path):
    """Scenario: the last track ends under a held FFwd with tour on. The next show plays by itself, mpv's -1 that
    comes while it loads changes nothing, and the end of that show is seen later, as the first one was.

    Owner        App/Controller        ui-player (fake jack)
      hold FFwd --> seek queued
                    mpv idle, -1 -----> Travel to the next show
                    -1 again ----------> ignored (loading)
                    play SECOND -------> playing
                    seek runs ---------> nothing sent
                    track 0, position -> Playing SECOND
                    end of SECOND -----> Travel to the third show
    """
    rig = Rig(tmp_path, tour=True)
    rig.position(2)
    rig.hold("ffwd")
    rig.idle()
    assert rig.ctl.state == "travel" and rig.ctl.play_state == "ended"
    rig.recv("track", -1)
    assert len(rig.plays()) == 1 and rig.ctl.state == "travel"
    rig.pump()
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == SECOND and rig.ctl.play_state == "play"
    assert rig.jack.named("fseek") == [] and rig.ctl._pending["seek"] == 0
    rig.jack.pos = 0
    rig.recv("track", 0)
    rig.position(0)
    assert rig.ctl.track == 0 and rig.ctl.state == "playing"
    rig.position(2)
    rig.idle()
    assert rig.ctl.state == "travel" and [p[:2] for p in rig.plays()] == [("play", FLOW_DATES[2])]
    rig.pump()
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == FLOW_DATES[2]


# ---------------------------------------------------------------- the -1 around a tour's new show


def test_the_minus_one_between_the_end_and_the_new_shows_play_is_ignored_each_time(tmp_path):
    rig = Rig(tmp_path, tour=True)
    rig.position(2)
    rig.idle()
    rig.recv("track", -1)  # the room mpv clears for the new show
    rig.app.execute(rig.app.work.get_nowait())  # the play ran; its `playing` waits in the inbox
    rig.recv("track", -1)
    assert rig.ctl.state == "travel" and rig.ctl.loading is not None
    rig.pump()
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == SECOND and rig.plays() == []


def test_a_stale_minus_one_after_the_new_show_started_does_not_skip_it(tmp_path):
    rig = Rig(tmp_path, tour=True)
    rig.position(2)
    rig.idle()
    rig.pump()
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == SECOND
    rig.recv("track", -1)
    rig.position(-1, pos=None)
    assert rig.ctl.state == "playing" and rig.ctl.play_state == "play" and rig.plays() == []


def test_a_tour_with_no_next_show_ends_on_the_ended_screen(tmp_path):
    rig = Rig(tmp_path, tour=True)
    rig.select(FLOW_DATES[-1])
    rig.position(2)
    rig.idle()
    assert rig.ended and rig.plays() == []


# ---------------------------------------------------------------- the end during a slow load


def test_an_end_during_a_slow_tour_load_is_ignored_and_the_load_still_plays(tmp_path):
    rig = slow_rig(tmp_path, 12.0, tour=True)
    rig.select(FIRST)
    rig.app.clock.advance(2.0)
    rig.read()
    assert rig.ctl.state == "playing"
    rig.position(2)
    rig.idle()
    rig.pump()  # the next show's play runs and waits 10 s for sound
    assert rig.ctl.state == "travel" and rig.app._late is not None
    rig.recv("track", -1)
    rig.position(-1, pos=None)
    assert rig.ctl.state == "travel" and rig.ctl.loading is not None and len(rig.jack.named("insert_tape")) == 2
    rig.app.clock.advance(2.0)
    rig.read()
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == SECOND and rig.app._late is None
    rig.position(2)
    rig.idle()
    assert rig.ctl.state == "travel" and [p[:2] for p in rig.plays()] == [("play", FLOW_DATES[2])]


def test_a_slow_start_after_the_end_still_plays_and_a_later_end_is_seen(tmp_path):
    rig = slow_rig(tmp_path, 12.0)
    rig.select(FIRST)
    rig.app.clock.advance(2.0)
    rig.read()
    rig.position(2)
    rig.idle()
    assert rig.ended
    rig.press("play_pause")
    rig.pump()  # the wait for sound runs out at 10 s: the screen is Playing, the sound comes at 12 s
    assert rig.ctl.state == "playing" and rig.jack.named("_set_property") == [("_set_property", "playlist-pos", 0)]
    rig.app.clock.advance(2.0)
    rig.recv("track", 0)
    rig.read()
    assert rig.ctl.state == "playing" and rig.ctl.track == 0
    rig.position(2)
    rig.idle()
    assert rig.ended


# ---------------------------------------------------------------- Play after the end when the jack never starts


class StuckJack(TimedJack):
    """A jack that, while `stuck`, ignores a set of the position and makes no sound after a play."""

    def __init__(self, clock):
        super().__init__(clock, 0.0)
        self.stuck = False

    def play(self, *args, **kwargs):
        super().play(*args, **kwargs)
        if self.stuck:
            self.sound_at = None

    def _set_property(self, name, value):
        if self.stuck and name == "playlist-pos":
            self.calls.append(("_set_property", name, value))
            return
        super()._set_property(name, value)


def stuck_after_the_end(tmp_path, **kw):
    rig = Rig(tmp_path, make_jack=StuckJack, **kw)
    rig.position(2)
    rig.idle()
    assert rig.ended
    rig.jack.stuck = True
    return rig


def test_play_after_the_end_with_a_jack_that_never_starts_shows_playing_and_a_stale_minus_one_does_not_end_it(tmp_path):
    rig = stuck_after_the_end(tmp_path)
    rig.press("play_pause")
    rig.pump()
    assert rig.jack.named("play") and rig.jack.named("_set_property")[-1] == ("_set_property", "playlist-pos", 0)
    assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"
    rig.recv("track", -1)
    rig.position(-1, pos=None)
    assert rig.ctl.state == "playing" and rig.ctl.play_state == "play"


def test_a_later_play_after_a_jack_that_never_started_tries_again_and_works(tmp_path):
    rig = stuck_after_the_end(tmp_path)
    rig.press("play_pause")
    rig.pump()
    rig.press("play_pause")  # Pause: the screen said Playing
    rig.pump()
    rig.jack.stuck = False
    rig.press("play_pause")
    rig.pump()
    assert rig.jack.pos == 0 and rig.ctl.state == "playing" and rig.ctl.play_state == "play"
    assert len([c for c in rig.jack.named("_set_property") if c[2] == 0]) == 2  # the first Play and this one
    rig.recv("track", 0)
    rig.position(2)
    rig.idle()
    assert rig.ended


def test_select_after_a_jack_that_never_started_loads_a_new_show(tmp_path):
    rig = stuck_after_the_end(tmp_path)
    rig.press("play_pause")
    rig.pump()
    rig.jack.stuck = False
    rig.select(SECOND)
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == SECOND
    assert rig.jack.named("insert_tape")[-1] == ("insert_tape", f"gd{SECOND}")


def test_a_tour_show_that_never_starts_gives_couldnt_play_and_a_stale_minus_one_does_not_end_it(tmp_path):
    rig = Rig(tmp_path, tour=True, make_jack=StuckJack)
    rig.position(2)
    rig.jack.stuck = True
    rig.idle()
    rig.pump()
    rig.app.clock.advance(50.0)
    rig.read()
    assert rig.ctl.state == "cantplay"
    rig.recv("track", -1)
    rig.position(-1, pos=None)
    assert rig.ctl.state == "cantplay" and rig.plays() == []


# ---------------------------------------------------------------- the end under a menu, the Dial and Ambient


def open_menu(rig):
    rig.press("month")
    assert rig.ctl.state == "menu"


def open_dial_over(rig):
    rig.app.handle(rig.event("turn", "year", direction=1, steps=1))
    assert rig.ctl.state == "dial"


def open_ambient(rig):
    for _ in range(8):
        rig.app.clock.advance(1.0)
        rig.app.tick()
    assert rig.ctl.state == "ambient"


UNDER = {"menu": open_menu, "dial": open_dial_over, "ambient": open_ambient}


@pytest.mark.parametrize("screen", ["menu", "ambient"])
def test_the_end_under_a_menu_or_ambient_with_tour_off_marks_the_show_ended(tmp_path, screen):
    rig = Rig(tmp_path, visuals=True, ambient_delay_s=5)
    rig.position(2)
    UNDER[screen](rig)
    rig.idle()
    assert rig.ctl.play_state == "ended" and rig.plays() == []
    if screen == "ambient":
        assert rig.ctl.state == "paused"


def test_the_end_under_the_dial_with_tour_off_is_marked_and_play_once_restarts_the_show(tmp_path):
    rig = Rig(tmp_path)
    rig.position(2)
    open_dial_over(rig)
    rig.idle()
    assert rig.ctl.state == "dial" and rig.ctl.play_state == "ended" and rig.plays() == []
    rig.press("play_pause")  # resumes: the adapter sees the end
    rig.pump()
    assert rig.ctl.play_state == "play"
    assert rig.jack.named("_set_property") == [("_set_property", "playlist-pos", 0)]
    assert not rig.jack.named("pause") and len(rig.jack.named("play")) == 2


@pytest.mark.parametrize("screen", ["menu", "dial", "ambient"])
def test_the_end_under_a_menu_the_dial_or_ambient_with_tour_on_loads_the_next_show(tmp_path, screen):
    rig = Rig(tmp_path, tour=True, visuals=True, ambient_delay_s=5)
    rig.position(2)
    UNDER[screen](rig)
    rig.idle()
    assert [p[:2] for p in rig.plays()] == [("play", SECOND)]
    rig.recv("track", -1)
    assert len(rig.plays()) == 1
    rig.pump()
    assert rig.ctl.tape.date.isoformat() == SECOND and rig.ctl.play_state == "play" and rig.ctl.loading is None
    if screen != "ambient":
        assert rig.ctl.state == screen  # a quiet load: the screen the owner is on stays
    rig.jack.pos = 0
    rig.recv("track", 0)
    rig.position(2)
    rig.idle()
    assert [p[:2] for p in rig.plays()] == [("play", FLOW_DATES[2])]


# ---------------------------------------------------------------- a speaker or band switch after the end


class Room(sonos.SonosPlayer):
    """A room that records what it is asked."""

    def __init__(self):
        self.calls = []

    def play_state_observer(self, callback):
        pass

    def property_observer(self, name):
        return lambda callback: callback

    def insert_tape(self, tape):
        self.calls.append("insert_tape")

    def jump_to(self, index):
        self.calls.append(("jump_to", index))

    def play(self, *args, **kwargs):
        self.calls.append("play")

    def pause(self):
        self.calls.append("pause")

    def stop(self):
        self.calls.append("stop")

    def close(self):
        self.calls.append("close")

    def fseek(self, *args):
        self.calls.append("fseek")


def test_a_speaker_switch_after_the_end_moves_the_show_without_playing_it_and_a_stale_minus_one_changes_nothing(tmp_path):
    rig = Rig(tmp_path)
    room = Room()
    rig.app._rooms, rig.app._make_room, rig.app._save_speaker = {"Kitchen": object()}, lambda found: room, lambda t: None
    rig.position(2)
    rig.idle()
    open_menu(rig)
    rig.ctl._row_speaker(None, rig.app.clock())
    rig.ctl._speaker_switch(types.SimpleNamespace(text="Kitchen"))
    with rig.app._ctl:
        rig.app._dispatch()
    assert [c for c in list(rig.app.work.queue) if c[0] == "switch"] == [("switch", "Kitchen", 2, 1.0, "ended")]
    rig.pump()
    assert rig.count("switched") == 1 and rig.app._adapter.player is room
    assert "play" not in room.calls and rig.jack.named("stop")
    rig.recv("track", -1)
    assert rig.ctl.play_state == "ended" and not rig.ctl._end_told
    rig.recv("track", None)  # the room's own end
    assert rig.ctl.play_state == "ended"


def test_a_band_switch_after_the_end_saves_null_and_ignores_the_minus_one(tmp_path):
    rig = Rig(tmp_path)
    rig.position(2)
    rig.idle()
    rig.ctl._artist_switch(types.SimpleNamespace(text="Other", collection="Other"))
    with rig.app._ctl:
        rig.app._dispatch()
    assert [c[0] for c in list(rig.app.work.queue)] == ["save", "artist"]
    rig.app.execute(rig.app.work.get())
    assert saved(rig)["TRACK_NUM"] is None
    rig.recv("track", -1)
    assert rig.ctl.state == "switching" and rig.ctl.play_state == "ended"
