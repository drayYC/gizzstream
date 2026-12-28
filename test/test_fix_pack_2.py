"""Tests of how the box shows what it plays: after a speaker change, and while a show is on its way.

A test is named `test_r<n>_...`. Every case goes through the app's message path on a made-up clock: A is the show the
screen has, B the one chosen after it. No test sleeps or reaches the network.
"""
import dataclasses
import datetime

import pytest

from timemachine import config  # noqa: F401  (config before utils)
from timemachine import favorites
from timemachine.ui import adapters
from timemachine.ui.states import CONTROLS

from . import test_box_memory as box_memory
from .test_box_memory import A_AT, A_ID, B_ID, LOOKS, Move, b_fails, stop_while_loading
from .test_paper_stage import Box
from .test_show_end import FIRST, Archive, Rig, Tape, slow_rig
from .test_ui_app import open_dial


@pytest.fixture(autouse=True)
def own_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))


# --- the box: either look, the jack and two rooms ---------------------------------------------------------

class PaperRig(Rig):
    """`Rig` for the paper look: the same message path, its App drawing for a paper renderer."""

    def __init__(self, tmp_path, tracks=3, tour=False, start=True, make_jack=None):
        box = Box(tour=tour, seen_dial_hint=True)
        self.app, clock = box.app, box.g.clock
        clock.sleep = clock.advance
        self.jack = make_jack(clock)
        self.app._state_path = str(tmp_path / "etree_state.json")
        self.app._archive, self.app._adapter = Archive(tracks), adapters.PlayerAdapter(self.jack)
        self.jack.playlist = [None] * tracks
        self.ctl, self.seen = self.app.controller, []
        receive = self.app._receive
        self.app._receive = lambda message: (self.seen.append(message[:2]), receive(message))[1]
        open_dial(self.app)
        if start:
            self.select(box_memory.FIRST)


class Placed:
    """A player whose place moves with the made-up clock while it has sound. `stall` holds it where it is."""

    stalled_at = None
    clock = staticmethod(lambda: 0.0)  # a room is read before `Desk` can give it the box's clock

    def stall(self):
        self.stalled_at = self.clock()

    def go_on(self):
        self.stalled_at = None

    def placed(self, since):
        now = self.clock() if self.stalled_at is None else self.stalled_at
        return A_AT + max(0.0, now - since), 200.0, self.clock()


class PlacedJack(Placed, box_memory.SwitchJack):
    """A jack that, like mpv, has no sound while paused, after a stop or for a file just given to it."""

    paused = False

    def insert_tape(self, tape):
        self.sound_at = None
        super().insert_tape(tape)

    def play(self, *args, **kwargs):
        self.paused = False
        super().play(*args, **kwargs)

    def pause(self):
        self.paused = True
        super().pause()

    def stop(self):
        self.sound_at = None
        super().stop()

    def _core_idle(self):
        return self.paused or super()._core_idle()

    def progress(self):
        return self.placed(self.clock() if self.sound_at is None else self.sound_at)


class FlacRoom(Placed, box_memory.SwitchRoom):
    since = 0.0

    def progress(self):
        return self.placed(self.since)


class Mp3Room(Placed, box_memory.Den):
    since = 0.0

    def insert_tape(self, tape):
        super().insert_tape(tape)
        self._show.urls = ("song.mp3",)

    def progress(self):
        return self.placed(self.since)


class Desk(Move):
    """`Move` in either look, with places that move: the Kitchen is given FLAC, the Den MP3."""

    def __init__(self, tmp_path, monkeypatch, look="now", old="", a="playing"):
        monkeypatch.setattr(box_memory, "SwitchJack", PlacedJack)
        monkeypatch.setattr(box_memory, "SwitchRoom", FlacRoom)
        monkeypatch.setattr(box_memory, "Den", Mp3Room)
        if look == "paper":
            monkeypatch.setattr(box_memory, "Rig", PaperRig)
        super().__init__(tmp_path, monkeypatch, old, a)
        for room in (self.players["Kitchen"], self.players["Den"]):
            room.clock, room.since = self.clock, self.clock()
        if look == "paper":  # the paper list knows its own row by where it stands, which `ask` does not set
            switch = self.ctl._speaker_switch

            def picked(row):
                self.ctl.menus.sel["speaker"] = 0 if row.text == "THIS BOX" else 1
                switch(row)

            self.ctl._speaker_switch = picked

    def change(self, target):
        """A speaker change, run to its end: on a silent jack it has already waited for the sound."""
        self.ask(target)
        self.rig.pump()

    def press(self, control):
        self.rig.press(control)
        self.rig.pump()

    def hold(self, control):
        self.rig.hold(control)
        self.rig.pump()

    def listen(self, seconds):
        """The box runs for `seconds` with one read of the player in each: was it offline, second by second."""
        seen = []
        for _ in range(seconds):
            self.clock.advance(1)
            self.app.tick()
            self.rig.read()
            seen.append(self.ctl.offline)
        return seen

    def stall_is_told(self, player):
        """A place that stands still says offline after its 3 s, and no more once it moves."""
        player.stall()
        assert self.listen(2) == [False, False]
        assert any(self.listen(3))
        player.go_on()
        assert self.listen(2) == [False, False]


AFTER = pytest.mark.parametrize("after", (0, 5, 20))
A_WAS = pytest.mark.parametrize("a", ("playing", "paused"))


# --- the wait for the jack's first sound after a speaker change -------------------------------------------

@LOOKS
@AFTER
@A_WAS
def test_r1_the_jack_is_not_offline_before_its_first_sound(tmp_path, monkeypatch, look, a, after):
    desk = Desk(tmp_path, monkeypatch, look, "Kitchen", a)
    desk.change("")
    assert not any(desk.listen(after))
    if a == "paused":  # its sound comes with the Play, which the "Speaker changed" notice takes first
        assert not any(desk.listen(3))
        desk.jack.instant = True
        desk.press("play_pause")
    else:
        desk.jack.sound()
    assert desk.ctl.play_state == "play" and not any(desk.listen(10))
    desk.stall_is_told(desk.jack)  # a loss of the network during play still says so


@pytest.mark.parametrize("after", (5, 20))
def test_r1_a_play_pressed_at_once_waits_for_a_late_sound_too(tmp_path, monkeypatch, after):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen", a="paused")
    desk.change("")
    seen = desk.listen(3)  # the notice goes by
    desk.press("play_pause")
    assert desk.ctl.play_state == "play" and not any(seen + desk.listen(after))
    desk.jack.sound()
    assert not any(desk.listen(10))


def test_r1_a_change_that_fails_and_brings_the_jack_back_waits_the_same_way(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch)
    desk.players["Kitchen"].broken.add(A_ID)
    desk.change("Kitchen")
    assert desk.rig.count("switched", False) == 1 and not any(desk.listen(20))
    desk.jack.sound()
    assert not any(desk.listen(10))
    desk.stall_is_told(desk.jack)


@LOOKS
def test_r2_after_60_seconds_without_sound_it_says_offline_until_the_sound(tmp_path, monkeypatch, look):
    desk = Desk(tmp_path, monkeypatch, look, "Kitchen")
    desk.change("")
    assert not any(desk.listen(62))  # 60 s of waiting, then not yet the 3 s of a stall
    assert any(desk.listen(3))
    desk.jack.sound()
    assert desk.listen(3)[-1] is False


def test_r3_a_pause_and_a_play_do_not_end_the_wait(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen")
    desk.change("")
    seen = desk.listen(5)
    desk.press("play_pause")
    assert desk.ctl.play_state == "pause"
    seen += desk.listen(5)
    desk.press("play_pause")
    seen += desk.listen(20)
    assert desk.ctl.play_state == "play" and not any(seen)
    desk.jack.sound()
    assert not any(desk.listen(5))


def test_r3_a_skip_and_a_seek_do_not_end_the_wait(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen")
    desk.change("")
    seen = desk.listen(5)
    desk.press("ffwd")
    seen += desk.listen(10)
    assert ("_set_property", "playlist-pos", 3) in desk.jack.calls
    desk.hold("ffwd")
    seen += desk.listen(10)
    assert desk.jack.named("fseek") and not any(seen)
    desk.jack.sound()
    assert not any(desk.listen(5))


@LOOKS
def test_r3_a_second_change_leaves_no_old_deadline(tmp_path, monkeypatch, look):
    desk = Desk(tmp_path, monkeypatch, look, "Kitchen")
    desk.change("")
    assert not any(desk.listen(30))
    desk.change("Kitchen")
    desk.listen(3)
    desk.stall_is_told(desk.players["Kitchen"])  # a room has no wait, and none is left over from the jack
    desk.change("")
    # the first change's 60 s run out in here: the second change has its own
    assert not any(desk.listen(62))
    assert any(desk.listen(4))


def test_r3_a_skip_on_a_jack_that_never_sounds_leaves_the_60_s_as_they_are(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen")
    desk.change("")
    seen = desk.listen(5)
    desk.press("ffwd")
    assert not any(seen + desk.listen(57)) and ("_set_property", "playlist-pos", 3) in desk.jack.calls
    assert any(desk.listen(4))


def test_r3_a_change_that_fails_during_the_wait_starts_the_60_s_anew(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen")
    desk.change("")
    assert not any(desk.listen(30))
    desk.players["Kitchen"].broken.add(A_ID)
    desk.change("Kitchen")
    assert desk.rig.count("switched", False) == 1
    # the first change's 60 s run out in here, with no room in between to end them
    assert not any(desk.listen(62))
    assert any(desk.listen(4))


def test_r3_an_offline_that_stands_goes_with_a_change_to_the_jack(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen")
    desk.players["Kitchen"].stall()
    assert desk.listen(5)[-1]
    desk.change("")
    assert not desk.ctl.offline and not any(desk.listen(30))


def test_r3_a_show_loaded_during_the_wait_is_judged_by_its_own_sound(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen")
    desk.change("")
    desk.listen(3)
    desk.choose_b()
    desk.rig.pump()
    desk.sound(desk.jack)
    assert desk.on_screen() == box_memory.SECOND and not any(desk.listen(5))
    desk.stall_is_told(desk.jack)


# --- the FLAC badge ----------------------------------------------------------------------------------------

def badge(desk):
    """The badge the screen has, and the one a Playing screen would be drawn with."""
    flac = desk.ctl.tape.flac
    assert desk.ctl._view(desk.clock()).flac == flac
    return flac


FLAC_OF = {"": False, "Kitchen": True, "Den": False}
CHANGES = pytest.mark.parametrize("old, target", [("", "Kitchen"), ("", "Den"), ("Kitchen", ""), ("Kitchen", "Den"),
                                                  ("Den", "Kitchen")],
                                  ids=["jack to FLAC", "jack to MP3", "FLAC to jack", "FLAC to MP3", "MP3 to FLAC"])


@LOOKS
@CHANGES
def test_r11_the_badge_is_that_of_the_new_output(tmp_path, monkeypatch, look, old, target):
    desk = Desk(tmp_path, monkeypatch, look, old)
    assert badge(desk) is FLAC_OF[old]
    desk.change(target)
    assert badge(desk) is FLAC_OF[target]


@pytest.mark.parametrize("old, target", [("", "Kitchen"), ("Kitchen", ""), ("Kitchen", "Den"), ("Den", "Kitchen")],
                         ids=["jack to FLAC", "FLAC to jack", "FLAC to MP3", "MP3 to FLAC"])
def test_r11_after_a_change_that_fails_the_badge_stays(tmp_path, monkeypatch, old, target):
    desk = Desk(tmp_path, monkeypatch, old=old)
    desk.players[target].broken.add(A_ID)
    desk.change(target)
    assert desk.rig.count("switched", False) == 1 and badge(desk) is FLAC_OF[old]


def test_r11_the_badge_is_read_by_the_player_s_thread_alone(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch)
    desk.ask("Kitchen")
    while not desk.app.work.empty():
        desk.app.execute(desk.app.work.get_nowait())

    def read_late(adapter):
        raise AssertionError("the screen's thread asked the player")

    monkeypatch.setattr(adapters.PlayerAdapter, "lossless", read_late)
    desk.app.tick()
    assert badge(desk) is True


def test_r11_with_another_show_in_the_player_a_room_keeps_the_badge_and_the_jack_has_none(tmp_path, monkeypatch):
    desk = Desk(tmp_path, monkeypatch, old="Kitchen")
    desk.choose_b()
    stop_while_loading(desk)  # B is in the player and will not be shown
    desk.rig.pump()
    desk.change("Den")
    assert desk.on_screen() == box_memory.FIRST and desk.players["Den"].calls[0] == ("insert_tape", B_ID)
    assert badge(desk) is True  # the Den's MP3 is B's: A has not been given to it
    desk.wait(3)
    desk.change("")
    assert desk.on_screen() == box_memory.FIRST and badge(desk) is False


# --- the show on the screen chosen again while another one is on its way ------------------------------------

def held(tmp_path, monkeypatch, look="now", output="", changed=False, a="playing"):
    """A on `output`. `changed` True: the box starts on the other output and is changed to this one before B is in the
    player. "failed": a change away from `output` is asked for while B loads, and does not work."""
    old = {"": "Kitchen", "Kitchen": ""}[output] if changed is True else output
    desk = Desk(tmp_path, monkeypatch, look, old, a)
    desk.output, desk.changed, desk.player, desk.a = output, changed, desk.players[output], a
    return desk


def lead(desk):
    """B is chosen and its play runs; the box has not heard of its sound. The jack gives none until told to. A room
    has started as soon as it was told, so there the report is what has not been read."""
    if desk.changed is True:  # a change that works moves B to where it starts and is reported, so it comes first
        desk.change(desk.output)
        desk.sound(desk.player)
        desk.wait(3)  # the notice goes by
    desk.choose_b()
    desk.run_play()
    if not desk.output:
        desk.rig.pump()
    if desk.changed == "failed":
        desk.players["Kitchen"].broken.add(B_ID)
        desk.change("Kitchen")
        desk.wait(5)  # "couldn't switch" goes by, and leaves the speaker list
        desk.press("stop")  # which closes it
        assert desk.ctl.state == "dial"
    assert desk.ctl.loading.iso == box_memory.SECOND and desk.on_screen() == (FIRST if desk.a else None)


def b_fails_first(desk):
    """B is chosen and fails before it reaches the player."""
    desk.choose_b()
    b_fails(desk)


def to_dial(desk):
    """The Dial on A's date. Like every step up to the last press, it reads nothing the player has to say."""
    if desk.ctl.state != "dial":
        desk.app.handle(desk.rig.event("turn", "year", direction=1, steps=1))
    desk.ctl.model.set_date(datetime.date.fromisoformat(FIRST))


def on_the_dial(desk):
    to_dial(desk)


def in_the_tape_list(desk):
    to_dial(desk)
    desk.rig.hold("select")
    assert desk.ctl.state == "tapes"


def in_the_band_list(desk):
    to_dial(desk)
    desk.rig.press("select")
    assert desk.ctl.state == "bandpick"


def in_favorites(desk):
    desk.ctl.on_favorites((favorites.FavRow("Grateful Dead", FIRST, "Barton Hall", "streams", None),))
    to_dial(desk)
    desk.rig.press("month")
    desk.ctl._row_favorites(None, desk.clock())
    desk.ctl.menus.sel["favorites"] = [item.key[0] for item in desk.ctl._listed].index("fav")


def in_this_day(desk):
    desk.ctl.today = lambda: datetime.date(2000, 3, 5)  # FIRST's month and day
    to_dial(desk)
    desk.rig.press("month")
    desk.ctl._row_thisday(None, desk.clock())


def offer(desk, way):
    """A date with more than one choice where the way needs one, so that its list exists."""
    snap, tapes = desk.ctl.model.snap, desk.app._archive.tape_dates[FIRST]
    if way in (in_the_tape_list, in_the_band_list):
        other = Tape(FIRST, 5)
        other.identifier += ".other"
        snap.tapes[FIRST] = 2
        if way is in_the_band_list:
            other.artist = "Phish"
            snap.artists[FIRST] = (Tape.artist, other.artist)
        tapes.append(other)
    desk.app.execute(("facts", FIRST))
    desk.rig.pump()


def choose_a(desk, way, sounding=False):
    """A is picked in `way`. `sounding`: B's sound has come at that moment and its report is not read yet."""
    way(desk)
    if sounding:
        if desk.player is desk.jack:
            desk.jack.sound()
        desk.app._idle()
        assert any(message[0] == "playing" for message in list(desk.app.inbox.queue))
    desk.mark = len(desk.player.calls)
    desk.rig.press("select")


def since(desk):
    return desk.player.calls[desk.mark:]


def skips_work(desk):
    at = desk.ctl.track
    for control, track in (("ffwd", at + 1), ("rewind", at)):
        desk.press(control)
        desk.wait(1)
        jump = ("_set_property", "playlist-pos", track) if desk.player is desk.jack else ("jump_to", track)
        assert desk.ctl.track == track and desk.player.calls[-1] == jump


def all_counted(desk, plays):
    """Nothing is left under way, and each play and switch was closed exactly once."""
    desk.plays = plays
    desk.counted(1 if desk.changed else 0)
    assert not desk.ctl.busy


def a_loads_again(desk, way, sounding):
    offer(desk, way)
    lead(desk)
    earlier = desk.ctl.loading.started
    desk.clock.advance(20)
    choose_a(desk, way, sounding)
    assert desk.ctl.state == "travel" and desk.ctl.loading.iso == FIRST
    started = desk.ctl.loading.started
    desk.rig.pump()
    if desk.player is desk.jack:  # a room has reported A by now
        desk.wait(started + 42 - desk.clock())  # over 60 s since B was chosen: A's load has its own (the art: 45 s)
        assert desk.clock() - earlier > 60 and desk.ctl.state == "travel" and desk.on_screen() == FIRST
        desk.sound(desk.jack)
    assert [c for c in since(desk) if c[0] == "insert_tape"] == [("insert_tape", A_ID)]
    assert not [c for c in since(desk) if c[0] in ("seek", "fseek")]
    assert desk.ctl.state == "playing" and desk.on_screen() == FIRST and desk.ctl.loading is None
    assert desk.ctl.track == 0 and desk.ctl.play_state == "play"
    skips_work(desk)
    all_counted(desk, 3)


def a_plays_on(desk, way):
    offer(desk, way)
    b_fails_first(desk)
    if desk.changed:
        to_dial(desk)  # Month on "didn't load" would give the load up
        desk.change(desk.output)
        desk.wait(3)
    desk.sound(desk.player)
    track = desk.ctl.track
    choose_a(desk, way)
    assert desk.ctl.state == "playing" and desk.ctl.loading is None and desk.ctl.play_state == "play"
    desk.rig.pump()
    desk.wait(61)
    assert since(desk) == [] and desk.on_screen() == FIRST and desk.ctl.track == track
    skips_work(desk)
    all_counted(desk, 2)


# look, output, after a speaker change, B with sound at that moment
RIGS = [("now", "", False, False), ("paper", "", False, True), ("now", "Kitchen", False, True),
        ("paper", "Kitchen", False, False), ("now", "", True, True), ("paper", "", "failed", False),
        ("now", "", "failed", True), ("now", "Kitchen", True, False), ("paper", "Kitchen", True, True)]
LISTS = pytest.mark.parametrize("way", (on_the_dial, in_the_tape_list, in_the_band_list))
MENUS = pytest.mark.parametrize("way", (in_favorites, in_this_day))


@LISTS
@pytest.mark.parametrize("look, output, changed, sounding", RIGS)
def test_r4_the_show_on_the_screen_chosen_again_is_loaded_again(tmp_path, monkeypatch, way, look, output, changed,
                                                                 sounding):
    a_loads_again(held(tmp_path, monkeypatch, look, output, changed), way, sounding)


@pytest.mark.parametrize("output, touched", [("", True), ("Kitchen", True), ("Kitchen", False)],
                         ids=["jack", "room, queue touched", "room, queue as it was"])
def test_r4_a_show_that_failed_in_the_player_leaves_nothing_to_play_on(tmp_path, monkeypatch, output, touched):
    desk = held(tmp_path, monkeypatch, output=output)
    desk.player.broken.add(B_ID)
    desk.player._must_reload = touched
    desk.choose_b()
    desk.rig.pump()
    assert desk.ctl.state == "cantplay"
    choose_a(desk, on_the_dial)
    assert desk.ctl.state == ("travel" if touched else "playing")
    desk.rig.pump()
    desk.sound(desk.player)
    assert [c for c in since(desk) if c[0] == "insert_tape"] == ([("insert_tape", A_ID)] if touched else [])
    assert desk.ctl.state == "playing" and desk.on_screen() == FIRST
    all_counted(desk, 3 if touched else 2)


@LISTS
@pytest.mark.parametrize("look, output, changed", [("now", "", False), ("paper", "Kitchen", False), ("paper", "", True),
                                                   ("now", "Kitchen", True)])
def test_r5_after_a_show_that_never_reached_the_player_the_earlier_one_plays_on(tmp_path, monkeypatch, way, look,
                                                                                output, changed):
    a_plays_on(held(tmp_path, monkeypatch, look, output, changed), way)


@MENUS
@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("changed", (False, True), ids=["no change", "after a change"])
def test_r18_favorites_and_this_day_load_the_show_on_the_screen_again(tmp_path, monkeypatch, way, look, output,
                                                                      changed):
    desk = held(tmp_path, monkeypatch, look, output, changed)
    a_loads_again(desk, way, sounding=(look == "paper") != changed)


@MENUS
@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("changed", (False, True), ids=["no change", "after a change"])
def test_r18_favorites_and_this_day_go_back_to_a_show_that_plays_on(tmp_path, monkeypatch, way, look, output, changed):
    a_plays_on(held(tmp_path, monkeypatch, look, output, changed), way)


@pytest.mark.parametrize("screen", ("playing", "paused", "ambient"))
@pytest.mark.parametrize("reached", (True, False), ids=["B in the player", "B failed before it"])
def test_r6_a_load_left_behind_on_a_screen_of_the_show_is_given_up_at_60_s(tmp_path, monkeypatch, screen, reached):
    desk = held(tmp_path, monkeypatch, a="paused" if screen == "paused" else "playing")
    offer(desk, on_the_dial)
    if reached:
        lead(desk)
    else:
        b_fails_first(desk)
    to_dial(desk)
    with desk.app._ctl:
        # no control leads here with the load still open, which is why the limit is only a net
        desk.ctl._back_to_playing(desk.clock())
        if screen == "ambient":
            desk.ctl._open_ambient(desk.clock())
        desk.app._dispatch()
    desk.rig.pump()
    assert desk.ctl.state == screen
    desk.wait(desk.ctl.loading.started + 59 - desk.clock())
    assert desk.ctl.loading is not None and desk.ctl.state in (screen, "ambient")  # the art opens at 45 s
    mark = len(desk.player.calls)
    desk.wait(2)
    silent = reached or screen == "paused"
    assert desk.ctl.loading is None and desk.ctl.state == ("paused" if silent else "playing")
    assert desk.ctl.play_state == ("stop" if reached else "pause" if silent else "play")
    assert desk.player.calls[mark:] == ([("stop",)] if reached else []) and desk.on_screen() == FIRST
    all_counted(desk, 2)


# --- Stop on the Dial while a show loads, and Play/Pause meanwhile -------------------------------------------

THIRD = box_memory.THIRD
MENU_SCREENS = ("menu", "settings", "artist", "speaker", "confirm", "thisday", "volume", "favorites")


def other_output(desk):
    return "" if desk.output else "Kitchen"


def starts(calls):
    """The calls that would make a player sound."""
    return [c for c in calls if c[0] in ("play", "resume")]


def resumed(desk, mark):
    """Since `mark` the show was only resumed: these jacks and rooms record a resume as a play."""
    return desk.player.calls[mark:] == [("play",)]


def facts(desk):
    c = desk.ctl
    return c.state, c.play_state, c.tape, c.loading, c.track


# B loads: with no change, after one, while one brings it to the jack, or with one that fails
STOPS = [("", False), ("Kitchen", False), ("", True), ("Kitchen", True), ("", "during"), ("", "failed")]
STOP_IDS = ["jack", "room", "jack after a change", "room after a change", "brought to the jack", "failed change"]


@LOOKS
@pytest.mark.parametrize("a", ("playing", "paused", None), ids=["A playing", "A paused", "no A"])
@pytest.mark.parametrize("output, changed", STOPS, ids=STOP_IDS)
def test_r7_stop_on_the_dial_cancels_the_load_and_ends_the_show(tmp_path, monkeypatch, look, output, changed, a):
    if changed == "during":
        desk = held(tmp_path, monkeypatch, look, "Kitchen", a=a)
        desk.choose_b()
        desk.ask("")
        desk.rig.pump()
        desk.wait(3)  # the notice goes by
        desk.output, desk.changed, desk.player = "", True, desk.jack
        assert desk.app._late is not None
    else:
        desk = held(tmp_path, monkeypatch, look, output, changed, a)
        lead(desk)
    to_dial(desk)
    shown, playing = desk.ctl.tape, desk.rig.count("playing")
    mark = len(desk.player.calls)
    desk.press("stop")
    assert ("stop",) in desk.player.calls[mark:] and starts(desk.player.calls[mark:]) == []
    assert desk.ctl.state == "dial" and desk.ctl.loading is None and desk.ctl.tape == shown
    if a:
        assert desk.ctl.play_state == "stop"
    desk.sound(desk.player)
    desk.wait(61)
    assert desk.ctl.loading is None and desk.ctl.tape == shown and desk.ctl.state in ("dial", "sleep")
    assert desk.rig.count("playing") <= playing + 1  # a room's report was on its way, and it is not taken
    all_counted(desk, 2 if a else 1)


@LOOKS
@pytest.mark.parametrize("a", ("playing", "paused", None), ids=["A playing", "A paused", "no A"])
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r7_stop_after_a_load_that_failed_before_the_player_stops_only_the_show(tmp_path, monkeypatch, look, output,
                                                                                a):
    desk = held(tmp_path, monkeypatch, look, output, a=a)
    b_fails_first(desk)
    to_dial(desk)
    post, drawn = desk.app.renderer.post, []
    desk.app.renderer.post = lambda *view, **kw: (drawn.append(view), post(*view, **kw))[1]
    mark = len(desk.player.calls)
    desk.press("stop")
    assert desk.player.calls[mark:] == ([("stop",)] if a else []) and desk.ctl.loading is None
    assert desk.ctl.state == "dial" and drawn
    desk.sound(desk.player)
    assert desk.on_screen() == (FIRST if a else None)
    if a:  # the player still has A
        mark = len(desk.player.calls)
        desk.press("play_pause")
        assert desk.ctl.play_state == "play" and resumed(desk, mark)
    all_counted(desk, 2 if a else 1)


@pytest.mark.parametrize("screen", ("playing", "paused"))
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r7_stop_on_a_screen_of_the_show_cancels_the_load_too(tmp_path, monkeypatch, output, screen):
    desk = held(tmp_path, monkeypatch, output=output)
    lead(desk)
    to_dial(desk)
    with desk.app._ctl:  # no control leads here with the load still open
        desk.ctl._back_to_playing(desk.clock())
        if screen == "playing":
            desk.ctl._enter("playing")
    mark = len(desk.player.calls)
    desk.press("stop")
    assert ("stop",) in desk.player.calls[mark:] and starts(desk.player.calls[mark:]) == []
    assert desk.ctl.loading is None and desk.ctl.state == "paused" and desk.ctl.play_state == "stop"
    one_play_loads_a(desk)


@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("a", ("playing", "paused", None), ids=["A playing", "A paused", "no A"])
@pytest.mark.parametrize("screen", ("dial", "menu"))
def test_r8_play_pause_sends_nothing_while_a_load_is_on_its_way(tmp_path, monkeypatch, look, output, a, screen):
    desk = held(tmp_path, monkeypatch, look, output, a=a)
    lead(desk)
    to_dial(desk)
    if screen == "menu":
        desk.rig.press("month")
    before, queued = facts(desk), list(desk.app.work.queue)
    for _ in range(2):  # handled only: a room's report stays unread
        desk.rig.press("play_pause")
        assert list(desk.app.work.queue) == queued and facts(desk) == before
    desk.rig.pump()
    desk.sound(desk.player)
    assert desk.on_screen() == box_memory.SECOND and desk.ctl.play_state == "play" and desk.ctl.loading is None
    all_counted(desk, 2 if a else 1)


@pytest.mark.parametrize("screen", ("dial", "menu"))
def test_r8_play_pause_sends_nothing_while_tour_mode_loads_quietly(tmp_path, monkeypatch, screen):
    desk = held(tmp_path, monkeypatch)
    quiet_load(desk)
    if screen == "dial":
        desk.press("stop")  # closes the menu, which leaves the screen of the ended show
        desk.app.handle(desk.rig.event("turn", "year", direction=1, steps=1))
    assert desk.ctl.state == screen and desk.ctl.loading.quiet
    before, queued = facts(desk), list(desk.app.work.queue)
    for _ in range(2):
        desk.rig.press("play_pause")
        assert list(desk.app.work.queue) == queued and facts(desk) == before
    desk.sound(desk.jack)
    assert desk.on_screen() == box_memory.SECOND and desk.ctl.play_state == "play" and desk.ctl.loading is None
    all_counted(desk, 2)


def quiet_load(desk):
    """A ends under the menu with tour mode on: the next show loads with no word of it."""
    desk.ctl.tour = True
    desk.rig.position(4)
    desk.press("month")
    desk.jack.pos = -1
    desk.rig.recv("track", -1)
    desk.plays += 1
    desk.run_play()
    desk.rig.pump()
    assert desk.ctl.loading.quiet and desk.ctl.loading.iso == box_memory.SECOND and desk.ctl.state == "menu"


# --- no command shows a silent show as playing ----------------------------------------------------------------

def replaced(rig):
    rig.jack.start_after = 0.0
    rig.select(box_memory.SECOND)
    return 1, 2


def given_up(rig):
    rig.app.handle(rig.event("turn", "year", direction=1, steps=1))  # on the Dial the limit gives the load up
    rig.app.clock.advance(61)
    rig.app.tick()
    rig.pump()
    return 0, 1


def sounded(rig):
    rig.jack.sound_at = rig.app.clock()
    rig.read()
    return 1, 1


def cancelled(rig):
    rig.press("stop")  # in Travel
    rig.pump()
    return 0, 1


@pytest.mark.parametrize("end", (replaced, given_up, sounded, cancelled))
def test_r9_no_command_shows_a_silent_load_as_playing_and_it_is_counted_once(tmp_path, end):
    rig = slow_rig(tmp_path, None)
    rig.select(FIRST)
    for command in (("pause",), ("resume",), ("jump_to", 1), ("seek", 30), ("stop",)):
        rig.app.execute(command)
        rig.pump()
        assert rig.count("playing") == 0 and rig.count("done", "play") == 0 and rig.ctl.state == "travel"
    shown, plays = end(rig)
    assert rig.count("playing") == shown and rig.count("done", "play") == plays
    assert not rig.ctl.busy and rig.app._late is None


def test_r9_the_command_after_a_cancel_closes_the_late_load_without_showing_it(tmp_path):
    rig = slow_rig(tmp_path, None)
    rig.select(FIRST)
    rig.press("stop")
    assert rig.app.work.get_nowait() == ("stop",)
    assert rig.count("done", "play") == 0
    rig.app.execute(("stop",))
    rig.pump()
    assert rig.count("done", "play") == 1 and rig.count("playing") == 0 and not rig.ctl.busy


@pytest.mark.parametrize("where", ("before the player", "in the player"))
def test_r9_a_load_that_fails_is_counted_once(tmp_path, where):
    rig = slow_rig(tmp_path, None)

    def fail(*args):
        raise ValueError("planted: a show that cannot be loaded")

    if where == "in the player":
        rig.jack.insert_tape = fail
    else:
        rig.app._archive.tape_dates[FIRST][0].tracks = fail
    rig.select(FIRST)
    for command in (("pause",), ("stop",)):
        rig.app.execute(command)
        rig.pump()
    assert rig.count("done", "play") == 1 and rig.count("playing") == 0
    assert not rig.ctl.busy and rig.app._late is None


def test_r9_after_a_speaker_change_a_skip_and_a_seek_leave_the_silent_load_unshown(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch, output="Kitchen")
    desk.choose_b()
    desk.ask("")
    desk.rig.pump()
    desk.wait(3)
    to_dial(desk)
    desk.hold("ffwd")
    desk.press("month")
    desk.press("ffwd")
    desk.wait(1)
    assert desk.jack.named("fseek")  # the skip waits for the load
    assert desk.on_screen() == FIRST and desk.ctl.loading.iso == box_memory.SECOND
    desk.sound(desk.jack)
    assert desk.on_screen() == box_memory.SECOND and desk.ctl.loading is None
    desk.counted(1)
    assert not desk.ctl.busy


@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("a", ("playing", "paused", None), ids=["A playing", "A paused", "no A"])
def test_r10_after_the_stop_a_speaker_change_stays_silent(tmp_path, monkeypatch, look, output, a):
    desk = held(tmp_path, monkeypatch, look, output, a=a)
    lead(desk)
    to_dial(desk)
    desk.press("stop")
    for target in (other_output(desk), desk.output):
        desk.wait(3)
        desk.change(target)
        assert starts(desk.to_new()) == [] and starts(desk.to_old()) == []
        desk.old = desk.new
    assert desk.on_screen() == (FIRST if a else None) and desk.ctl.loading is None
    desk.counted(2)
    assert not desk.ctl.busy


def test_r10_a_change_to_the_jack_while_a_room_has_the_new_show_unread_brings_it_along(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch, output="Kitchen")
    lead(desk)
    desk.change("")
    desk.sound(desk.jack)
    desk.shows_b("")
    desk.counted(1)
    assert not desk.ctl.busy


# --- the player has the show on the screen no more ------------------------------------------------------------

def stop_on_the_dial(desk):
    to_dial(desk)
    desk.rig.press("stop")


def stop_in_travel(desk):
    assert desk.ctl.state == "travel"
    desk.rig.press("stop")


def the_limit_on_the_dial(desk):
    to_dial(desk)
    desk.clock.advance(61)
    desk.app.tick()


def did_not_load(desk):
    if desk.ctl.state != "cantplay":
        desk.clock.advance(61)
        desk.app.tick()
    assert desk.ctl.state == "cantplay"


def stop_on_did_not_load(desk):
    did_not_load(desk)
    desk.rig.press("stop")


def month_on_did_not_load(desk):
    did_not_load(desk)
    desk.rig.press("month")


def tried_again_and_stopped(desk):
    did_not_load(desk)
    desk.rig.press("select")
    stop_in_travel(desk)


WAYS = (stop_on_the_dial, stop_in_travel, the_limit_on_the_dial, stop_on_did_not_load, month_on_did_not_load)
BY_THE_LIMIT = (the_limit_on_the_dial, stop_on_did_not_load, month_on_did_not_load, tried_again_and_stopped)


def given_up_in(desk, way):
    """B is chosen, gets to the player, and is given up in `way`. A jack's play has returned with no sound. A room
    reports with the return of its play, so there the limit runs out while the play still runs."""
    desk.choose_b()
    if way in BY_THE_LIMIT and desk.player is not desk.jack:
        def during():
            desk.player.on_play = None
            way(desk)

        desk.player.on_play = during
        desk.run_play()
    else:
        desk.run_play()
        way(desk)
    desk.rig.pump()
    assert ("insert_tape", B_ID) in desk.player.calls
    assert desk.ctl.loading is None and desk.on_screen() == FIRST


def speaker_change(desk, change):
    """"none", one that works, or one that fails, asked for on the box with the given up load. Silent either way."""
    if change == "none":
        return
    target = other_output(desk)
    if change == "fails":  # what is moved is what the player has, and that is B
        desk.players[target].broken.add(B_ID)
    if desk.ctl.state in MENU_SCREENS:
        desk.press("stop")
    desk.change(target)
    assert starts(desk.to_new()) == [] and starts(desk.to_old()) == []
    assert desk.rig.count("switched", change == "works") == 1
    desk.wait(5)
    if desk.ctl.state != "dial":
        desk.press("stop")  # closes the speaker list
    assert desk.ctl.state == "dial"
    if change == "works":
        desk.player = desk.players[target]
    desk.changed = change


def nothing_is_skipped(desk):
    """Taps from a menu, holds on the Dial."""
    if desk.ctl.state != "dial":
        desk.press("stop")
    mark = len(desk.player.calls)
    desk.hold("ffwd")
    desk.hold("rewind")
    desk.press("month")
    desk.press("ffwd")
    desk.press("rewind")
    desk.wait(2)
    desk.press("stop")
    assert desk.player.calls[mark:] == [] and desk.ctl.state == "dial"


def one_play_loads_a(desk, plays=3):
    """Play/Pause on the screen there is: Travel to A from its first song."""
    desk.mark = len(desk.player.calls)
    desk.rig.press("play_pause")
    assert desk.ctl.state == "travel" and desk.ctl.loading.iso == FIRST
    desk.rig.pump()
    desk.sound(desk.player)
    assert [c for c in since(desk) if c[0] == "insert_tape"] == [("insert_tape", A_ID)]
    assert not [c for c in since(desk) if c[0] in ("seek", "fseek")]
    assert desk.ctl.state == "playing" and desk.on_screen() == FIRST and desk.ctl.loading is None
    assert desk.ctl.track == 0 and desk.ctl.play_state == "play"
    skips_work(desk)
    all_counted(desk, plays)


@LOOKS
@A_WAS
@pytest.mark.parametrize("change", ("none", "works", "fails"))
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("way", WAYS)
def test_r17_after_a_given_up_load_play_loads_the_show_on_the_screen(tmp_path, monkeypatch, way, output, change, a,
                                                                     look):
    desk = held(tmp_path, monkeypatch, look, output, a=a)
    given_up_in(desk, way)
    speaker_change(desk, change)
    menu = desk.ctl.state == "menu"  # Month on "didn't load": the first Play is the menu's
    if not menu:
        nothing_is_skipped(desk)
    one_play_loads_a(desk)


@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r17_a_load_tried_again_and_stopped_leaves_the_show_to_be_loaded_again(tmp_path, monkeypatch, output, look):
    desk = held(tmp_path, monkeypatch, look, output)
    given_up_in(desk, tried_again_and_stopped)
    one_play_loads_a(desk, plays=4)  # the second try was cancelled before it ran and is counted all the same


@pytest.mark.parametrize("control", (*CONTROLS, "turn"))
def test_r17_after_no_wifi_each_way_out_of_the_notice_leaves_the_show_to_be_loaded_again(tmp_path, monkeypatch,
                                                                                         control):
    desk = held(tmp_path, monkeypatch)

    def no_network(tape):
        if tape.identifier == B_ID:
            raise ConnectionError("planted: no network")

    desk.jack.on_insert = no_network  # by then the jack's list is cleared
    desk.choose_b()
    desk.rig.pump()
    assert desk.ctl.state == "notice" and desk.ctl._notice.kind == "nowifi"
    if control == "turn":
        desk.app.handle(desk.rig.event("turn", "year", direction=1, steps=1))
        desk.rig.pump()
    else:
        desk.press(control)
    assert desk.ctl.state == "dial" and desk.ctl.loading is None and desk.on_screen() == FIRST
    assert desk.jack.calls[-1] == ("stop",)
    one_play_loads_a(desk)


@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r17_after_a_speaker_change_the_show_chosen_on_the_dial_takes_skips_again(tmp_path, monkeypatch, output):
    desk = held(tmp_path, monkeypatch, output=output)
    given_up_in(desk, stop_on_the_dial)
    speaker_change(desk, "works")
    choose_a(desk, on_the_dial)
    assert desk.ctl.state == "travel" and desk.ctl.loading.iso == FIRST
    desk.rig.pump()
    desk.sound(desk.player)
    assert (desk.ctl.state, desk.ctl.play_state) == ("playing", "play") and not desk.ctl._lost
    skips_work(desk)
    all_counted(desk, 3)


@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r8_a_cancelled_load_whose_play_still_runs_does_not_hold_back_play(tmp_path, monkeypatch, output):
    desk = held(tmp_path, monkeypatch, output=output)
    lead(desk)
    to_dial(desk)
    desk.rig.press("stop")
    assert desk.ctl._pending["play"] == 1
    one_play_loads_a(desk)


def on_the_playing_screen(desk):
    """No control leads here while the player has another show: the screen is entered as the timers would."""
    with desk.app._ctl:
        desk.ctl._enter("playing")


def on_the_paused_screen(desk):
    with desk.app._ctl:
        desk.ctl._back_to_playing(desk.clock())
    assert desk.ctl.state == "paused"


def on_the_ambient_screen(desk):
    on_the_playing_screen(desk)
    with desk.app._ctl:
        desk.ctl._open_ambient(desk.clock())
    assert desk.ctl.state == "ambient"


def on_info(desk):
    desk.press("month")
    with desk.app._ctl:
        desk.ctl._row_info(None, desk.clock())
        desk.app._dispatch()
    desk.rig.pump()
    assert desk.ctl.state == "info"


def in_the_menu(desk):
    desk.press("month")


@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("screen", (on_the_playing_screen, on_the_paused_screen, on_the_ambient_screen,
                                    in_the_tape_list, in_the_menu, on_info))
def test_r17_play_loads_the_show_from_every_screen_that_takes_it(tmp_path, monkeypatch, screen, output, look):
    desk = held(tmp_path, monkeypatch, look, output)
    offer(desk, in_the_tape_list)
    given_up_in(desk, stop_on_the_dial)
    screen(desk)
    if screen in (on_the_playing_screen, on_the_paused_screen):
        mark = len(desk.player.calls)
        for control in ("ffwd", "rewind"):
            desk.press(control)
            desk.hold(control)
        desk.wait(2)
        assert desk.player.calls[mark:] == []
    one_play_loads_a(desk)


@LOOKS
@A_WAS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("way", (stop_on_the_dial, the_limit_on_the_dial, stop_on_did_not_load,
                                 month_on_did_not_load))
def test_r17_a_load_that_never_got_to_the_player_leaves_the_show_as_it_is(tmp_path, monkeypatch, way, output, a, look):
    desk = held(tmp_path, monkeypatch, look, output, a=a)
    b_fails_first(desk)
    mark = len(desk.player.calls)
    way(desk)
    desk.rig.pump()
    stopped = way is stop_on_the_dial  # that Stop is the show's own
    assert desk.player.calls[mark:] == ([("stop",)] if stopped else [])
    assert desk.on_screen() == FIRST and desk.ctl.play_state == ("stop" if stopped else {"playing": "play",
                                                                                         "paused": "pause"}[a])
    if desk.ctl.state == "menu":
        desk.press("stop")
    mark = len(desk.player.calls)
    desk.press("play_pause")
    assert desk.player.calls[mark:] == [("pause",)] if desk.ctl.play_state == "pause" else resumed(desk, mark)
    all_counted(desk, 2)


@LOOKS
def test_r17_with_the_show_in_the_player_play_pause_does_on_a_list_and_on_info_what_it_did(tmp_path, monkeypatch,
                                                                                          look):
    desk = held(tmp_path, monkeypatch, look)
    offer(desk, in_the_tape_list)
    in_the_tape_list(desk)
    mark = len(desk.player.calls)
    desk.press("play_pause")
    assert desk.ctl.state == "tapes" and desk.player.calls[mark:] == []
    desk.press("stop")
    on_info(desk)
    desk.press("play_pause")
    assert desk.ctl.state != "info" and desk.player.calls[mark:] == [] and desk.ctl.loading is None


def a_third_show_fails(desk):
    def tracks():
        raise ValueError("planted: a show that cannot be read")

    desk.app._archive.tape_dates[THIRD][0].tracks = tracks
    desk.rig.pump()
    stop_on_did_not_load(desk)


def a_third_show_is_cancelled(desk):
    stop_in_travel(desk)


@pytest.mark.parametrize("fate", (a_third_show_fails, a_third_show_is_cancelled))
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r17_a_load_that_replaced_one_in_the_player_leaves_the_show_to_be_loaded_again(tmp_path, monkeypatch, output,
                                                                                       fate):
    desk = held(tmp_path, monkeypatch, output=output)
    lead(desk)
    to_dial(desk)
    desk.ctl.model.set_date(datetime.date.fromisoformat(THIRD))
    desk.rig.press("select")
    fate(desk)
    desk.rig.pump()
    assert desk.ctl.loading is None and desk.on_screen() == FIRST
    desk.ctl.model.set_date(datetime.date.fromisoformat(FIRST))
    one_play_loads_a(desk, plays=4)


def test_r17_a_quiet_load_that_was_given_up_leaves_the_ended_show_to_be_loaded_again(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch)
    quiet_load(desk)
    desk.wait(61)
    assert desk.ctl.loading is None and desk.on_screen() == FIRST
    desk.changed = False
    one_play_loads_a(desk)


@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r17_a_load_that_failed_after_it_touched_the_player_leaves_the_show_to_be_loaded_again(tmp_path, monkeypatch,
                                                                                               output):
    desk = held(tmp_path, monkeypatch, output=output)
    desk.player.broken.add(B_ID)
    desk.player._must_reload = True
    desk.choose_b()
    desk.rig.pump()
    stop_on_did_not_load(desk)
    desk.rig.pump()
    one_play_loads_a(desk)


def b_fails_in_the_player(desk, read):
    """B is chosen, a knob goes to the Dial and B fails there with the player already touched: the jack's list is
    cleared, a room's queue was touched. `read` False: the box has not heard of the error yet."""
    desk.jack.broken.add(B_ID)
    if desk.player is not desk.jack:
        desk.player.broken.add(B_ID)
        desk.player._must_reload = True
    desk.choose_b()
    to_dial(desk)
    if read:
        desk.rig.pump()


@pytest.mark.parametrize("look, a", [("now", "playing"), ("paper", "paused")])
@pytest.mark.parametrize("read", (True, False), ids=["error read first", "change asked first"])
@pytest.mark.parametrize("change", ("works", "fails"))
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r17_a_change_after_a_load_that_failed_in_the_player_stays_silent(tmp_path, monkeypatch, output, change, read,
                                                                          look, a):
    desk = held(tmp_path, monkeypatch, look, output, a=a)
    b_fails_in_the_player(desk, read)
    target = other_output(desk)
    if change == "fails":
        desk.players[target].broken.add(A_ID)
    drawn = posted(desk)
    desk.change(target)
    assert desk.rig.count("switched", change == "works") == 1
    assert starts(desk.to_new()) == [] and starts(desk.to_old()) == []
    desk.wait(5)  # the notice goes by
    if desk.ctl.state != "dial":
        desk.press("stop")  # closes the speaker list
    assert desk.ctl.state == "dial" and desk.ctl.play_state == "stop" and desk.on_screen() == FIRST
    assert named(drawn, "Dial")[-1].options["now_playing"] is None
    mark = len(desk.player.calls), len(desk.players[target].calls)
    desk.wait(61)  # B's limit: nothing left to hear
    assert starts(desk.player.calls[mark[0]:]) == [] and starts(desk.players[target].calls[mark[1]:]) == []
    assert desk.ctl.loading is None and desk.ctl.state == "dial"
    desk.changed = change
    if change == "works":
        desk.player = desk.players[target]
    one_play_loads_a(desk)


@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
def test_r17_a_load_that_failed_in_the_player_leaves_nothing_shown_as_playing(tmp_path, monkeypatch, output):
    """A room may go on with what it had, so a stop goes out, and Play need not wait for the 60 s of the load."""
    desk = held(tmp_path, monkeypatch, output=output)
    drawn, mark = posted(desk), len(desk.player.calls)
    b_fails_in_the_player(desk, read=True)
    assert desk.ctl.state == "dial" and desk.ctl.play_state == "stop" and ("stop",) in desk.player.calls[mark:]
    assert named(drawn, "Dial")[-1].options["now_playing"] is None
    one_play_loads_a(desk)


def test_r17_no_network_after_the_player_was_touched_leaves_nothing_shown_as_playing(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch)

    def no_network(tape):
        if tape.identifier == B_ID:
            raise ConnectionError("planted: no network")

    desk.jack.on_insert = no_network
    desk.choose_b()
    to_dial(desk)
    desk.rig.pump()
    assert desk.ctl.play_state == "stop"
    desk.change("Kitchen")
    assert starts(desk.to_new()) == [] and starts(desk.to_old()) == []


def test_r17_the_failure_of_a_replaced_load_sends_no_stop_behind_the_next_one(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch)

    def third_is_chosen(tape):
        if tape.identifier == B_ID:
            desk.jack.on_insert = None
            to_dial(desk)
            desk.ctl.model.set_date(datetime.date.fromisoformat(THIRD))
            desk.rig.press("select")

    desk.jack.on_insert, mark = third_is_chosen, len(desk.jack.calls)
    desk.jack.broken.add(B_ID)
    desk.choose_b()
    desk.rig.pump()
    desk.sound(desk.jack)
    assert desk.on_screen() == THIRD and desk.ctl.play_state == "play" and ("stop",) not in desk.jack.calls[mark:]


def test_r17_a_show_that_has_ended_stays_ended_when_the_quiet_load_fails_in_the_player(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch)
    desk.jack.broken.add(B_ID)
    mark = len(desk.jack.calls)
    desk.ctl.tour = True
    desk.rig.position(4)
    desk.press("month")  # under the menu the next show loads with no word of it
    desk.jack.pos = -1
    desk.rig.recv("track", -1)
    desk.rig.pump()
    assert ("insert_tape", B_ID) in desk.jack.calls[mark:] and desk.ctl.loading is None
    assert desk.ctl.state == "menu" and desk.ctl.play_state == "ended"


def c_replaces_b(desk, error, knob=False, b_error=None):
    """While B's play runs, C is chosen; `knob` then turns to the Dial. C fails with `error` before it reaches the
    player, and so does B with `b_error`; else B's play succeeds, too late for the screen."""
    def fails(kind):
        def tracks():
            raise kind("planted")

        return tracks

    def choose_c():
        to_dial(desk)
        desk.ctl.model.set_date(datetime.date.fromisoformat(THIRD))
        desk.rig.press("select")
        if knob:
            to_dial(desk)

    desk.app._archive.tape_dates[THIRD][0].tracks = fails(error)
    if b_error:
        def tracks():
            choose_c()
            raise b_error("planted")

        desk.app._archive.tape_dates[box_memory.SECOND][0].tracks = tracks
    else:
        def on_insert(tape):
            if tape.identifier == B_ID:
                desk.player.on_insert = None
                choose_c()

        desk.player.on_insert = on_insert
    desk.choose_b()


def silenced(desk, mark):
    """True when a stop went out after `mark` and nothing was started behind it."""
    calls = desk.player.calls[mark:]
    return ("stop",) in calls and starts(calls[len(calls) - calls[::-1].index(("stop",)):]) == []


@pytest.mark.parametrize("knob", (True, False), ids=["Dial", "Travel"])
@pytest.mark.parametrize("output, sounds", [("", True), ("", False), ("Kitchen", True)],
                         ids=["jack sounding", "jack about to", "room"])
def test_r17_a_late_replaced_load_is_silenced_when_the_next_one_fails(tmp_path, monkeypatch, output, sounds, knob):
    desk = held(tmp_path, monkeypatch, output=output)
    desk.jack.instant = sounds
    drawn, mark = posted(desk), len(desk.player.calls)
    c_replaces_b(desk, ValueError, knob)
    desk.rig.pump()
    assert ("insert_tape", B_ID) in desk.player.calls[mark:] and silenced(desk, mark)
    assert desk.ctl.state == ("dial" if knob else "cantplay") and desk.ctl.play_state == "stop"
    if knob:
        assert named(drawn, "Dial")[-1].options["now_playing"] is None
    else:
        desk.press("stop")  # leaves "didn't load", which takes no Play
    one_play_loads_a(desk, plays=4)


def test_r17_no_network_for_the_next_load_silences_a_late_replaced_one_once(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch)
    mark = len(desk.jack.calls)
    c_replaces_b(desk, ConnectionError)
    desk.rig.pump()
    assert desk.ctl.state == "notice" and desk.ctl.play_state == "stop" and silenced(desk, mark)
    stops, errors = desk.jack.calls.count(("stop",)), desk.rig.count("no_wifi")
    desk.wait(11)  # the retry
    assert desk.rig.count("no_wifi") == errors + 1 and desk.jack.calls.count(("stop",)) == stops
    assert desk.ctl.state == "notice" and desk.ctl.loading.iso == THIRD


@pytest.mark.parametrize("knob", (True, False), ids=["Dial", "Travel"])
def test_r17_two_loads_that_fail_before_the_player_leave_nothing_playing_unseen(tmp_path, monkeypatch, knob):
    """A sounds on while the replaced load's failure is read, so it is not called stopped until a stop can go out."""
    desk = held(tmp_path, monkeypatch)
    mark = len(desk.jack.calls)
    c_replaces_b(desk, ValueError, knob, b_error=ValueError)
    desk.rig.pump()
    assert desk.ctl.play_state == "stop" and silenced(desk, mark)


# --- a show that the date's number alone does not name --------------------------------------------------------

def row_one(tmp_path, monkeypatch, look, output, changed, way):
    """A is the second tape of its date, picked from the tape list, so not the one the date alone would name."""
    desk = held(tmp_path, monkeypatch, look, output, changed)
    offer(desk, in_the_band_list if way is in_the_band_list else in_the_tape_list)
    if way is in_favorites or way is in_this_day:
        offer(desk, way)
    player = desk.players["Kitchen" if desk.old is desk.players["Kitchen"] else ""]
    desk.ctl.model.set_date(datetime.date.fromisoformat(box_memory.SECOND))  # so that the Dial is elsewhere
    to_dial(desk)
    desk.ctl._start_travel(FIRST, 0, desk.clock(), tape=1)
    with desk.app._ctl:
        desk.app._dispatch()
    desk.plays += 1
    desk.rig.pump()
    desk.sound(player)
    assert desk.ctl.state == "playing" and desk.ctl.tape.index == 1
    return desk


def the_play_names(desk, row, band):
    (play,) = desk.rig.plays()
    assert play[1] == FIRST and tuple(play[4:6]) == ((row,) if band == "" else (row, band))


def chosen_through(desk, way):
    """B is given up and Play is pressed, or `way` picks A while B loads."""
    if way is None:
        lead(desk)
        to_dial(desk)
        desk.press("stop")
        if desk.changed:
            desk.wait(3)
            desk.change(other_output(desk))
            desk.wait(5)
            if desk.ctl.state != "dial":
                desk.press("stop")
        return "play_pause"
    lead(desk)
    way(desk)
    return "select"


CHOICES = (None, on_the_dial, in_the_tape_list, in_the_band_list, in_favorites, in_this_day)


@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("changed", (False, True), ids=["no change", "after a change"])
@pytest.mark.parametrize("way", CHOICES)
def test_r19_a_show_that_is_not_the_date_s_best_tape_is_loaded_again_by_its_row(tmp_path, monkeypatch, way, changed,
                                                                                output, look):
    desk = row_one(tmp_path, monkeypatch, look, output, changed, way)
    control = chosen_through(desk, way)
    if way is in_the_band_list:  # the row is Phish's here, and the list opens on the first band
        desk.ctl._bandpick = desk.ctl._bandpick._replace(sel=desk.ctl.tape.shownum)
    desk.rig.press(control)
    the_play_names(desk, 1, "")


@LOOKS
@pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])
@pytest.mark.parametrize("changed", (False, True), ids=["no change", "after a change"])
@pytest.mark.parametrize("way", (None, in_favorites))
def test_r19_a_show_of_a_band_that_is_not_chosen_is_loaded_again_by_its_band(tmp_path, monkeypatch, way, changed,
                                                                             output, look):
    desk = held(tmp_path, monkeypatch, look, output, changed)
    # A is Phish's, and only the Dead are chosen on this date
    desk.ctl.tape = dataclasses.replace(desk.ctl.tape, collection="Phish", foreign=True, index=-1)
    if way is in_favorites:
        desk.ctl.on_favorites((favorites.FavRow("Phish", FIRST, "Barton Hall", "streams", None),))
        lead(desk)
        to_dial(desk)
        desk.rig.press("month")
        desk.ctl._row_favorites(None, desk.clock())
        desk.ctl.menus.sel["favorites"] = [item.key[0] for item in desk.ctl._listed].index("fav")
        control = "select"
    else:
        control = chosen_through(desk, None)
    desk.ctl.model.set_date(datetime.date.fromisoformat(THIRD))
    desk.rig.press(control)
    the_play_names(desk, None, "Phish")
    assert desk.ctl.model.fmtdate() == THIRD


# --- the show ends by itself ----------------------------------------------------------------------------------

OUTPUTS = pytest.mark.parametrize("output", ("", "Kitchen"), ids=["jack", "room"])


def ends(desk):
    """The show ends by itself: after its last song mpv goes idle, or the room reports the end."""
    if desk.player is desk.jack:
        desk.rig.position(len(desk.ctl.tape.titles) - 1)
        desk.jack.pos = -1
        desk.rig.recv("track", -1)
    else:
        desk.rig.recv("track", None)


def posted(desk):
    """What the screen is given to draw from here on."""
    requests, post, wake = [], desk.ctl.renderer.post, desk.ctl.renderer.wake
    desk.ctl.renderer.post = lambda request, **kw: (requests.append(request), post(request, **kw))[1]
    desk.ctl.renderer.wake = lambda request=None: (requests.append(request), wake(request))[1]  # sleep draws this way
    return requests


def named(requests, name):
    return [r for r in requests if r.name == name]


def one_play_restarts(desk):
    mark = len(desk.player.calls)
    desk.press("play_pause")
    assert desk.ctl.play_state == "play" and desk.ctl.loading is None
    rewind = [("_set_property", "playlist-pos", 0)] if desk.player is desk.jack else []
    assert [c for c in desk.player.calls[mark:] if c[0] != "wait_for_property"] == [*rewind, ("play",)]


def row(name):
    def open_it(desk):
        desk.press("month")
        with desk.app._ctl:
            getattr(desk.ctl, f"_row_{name}")(None, desk.clock())
            desk.app._dispatch()
        desk.rig.pump()

    return open_it


def the_confirm_question(desk):
    desk.press("month")
    with desk.app._ctl:
        desk.ctl._confirm_open("restart")


def a_notice(desk):
    with desk.app._ctl:
        desk.ctl.show_notice("SPEAKER CHANGED", "This box", None, 5)


def sleeping(desk):
    desk.rig.hold("day")


def the_tapes(desk):
    desk.rig.hold("select")


UNDER_THE_END = (in_the_menu, row("settings"), row("favorites"), row("thisday"), row("speaker"), row("artist"),
                 the_confirm_question, on_info, a_notice, sleeping, the_tapes)
UNDER_IDS = ["menu", "settings", "favorites", "this day", "speaker", "artist", "confirm", "info", "notice", "sleep",
             "tape list"]


def ready(tmp_path, monkeypatch, look, output, a="playing"):
    """A on its screen, with a second tape so that its date has a list."""
    desk = held(tmp_path, monkeypatch, look, output, a=a)
    offer(desk, in_the_tape_list)
    desk.ctl.on_favorites((favorites.FavRow("Grateful Dead", FIRST, "Barton Hall", "streams", None),))
    return desk


@LOOKS
@OUTPUTS
@pytest.mark.parametrize("origin", ("playing", "dial"))
@pytest.mark.parametrize("screen", UNDER_THE_END, ids=UNDER_IDS)
def test_r12_a_show_that_ends_under_a_screen_is_marked_and_the_way_back_shows_it(tmp_path, monkeypatch, look, output,
                                                                                origin, screen):
    desk = ready(tmp_path, monkeypatch, look, output)
    if origin == "dial":
        to_dial(desk)
    screen(desk)
    was, mark, queued = desk.ctl.state, len(desk.player.calls), list(desk.app.work.queue)
    assert was != origin
    seen = posted(desk)
    ends(desk)
    assert desk.ctl.play_state == "ended" and desk.ctl.state == was
    assert desk.player.calls[mark:] == [] and list(desk.app.work.queue) == queued
    for _ in range(3):
        if desk.ctl.state not in ("playing", "paused", "dial"):
            desk.press("stop")
    assert desk.ctl.play_state == "ended"
    if origin == "dial":
        assert desk.ctl.state == "dial" and named(seen, "Dial")[-1].options["now_playing"] is None
    else:
        assert desk.ctl.state == "paused" and named(seen, "Spin")[-1].state == "ended"
    one_play_restarts(desk)


@LOOKS
@OUTPUTS
@pytest.mark.parametrize("a, screen", [("playing", "playing"), ("paused", "paused"), ("playing", "ambient")])
def test_r12_a_show_that_ends_on_its_own_screen_is_drawn_ended(tmp_path, monkeypatch, look, output, a, screen):
    desk = ready(tmp_path, monkeypatch, look, output, a)
    assert desk.ctl.state == a
    if screen == "ambient":  # the art does not open over a paused show
        with desk.app._ctl:
            desk.ctl._open_ambient(desk.clock())
    seen = posted(desk)
    ends(desk)
    assert (desk.ctl.state, desk.ctl.play_state) == ("paused", "ended")
    desk.wait(1)  # over the art, the still picture waits for Closing
    assert named(seen, "Spin")[-1].state == "ended"
    one_play_restarts(desk)


@LOOKS
@OUTPUTS
@A_WAS
@pytest.mark.parametrize("settled", (False, True), ids=["just turned", "settled"])
def test_r12_the_dial_keeps_its_picture_and_loses_now_playing(tmp_path, monkeypatch, look, output, a, settled):
    desk = ready(tmp_path, monkeypatch, look, output, a)
    seen = posted(desk)
    # away from the date of the show, and the last turn downwards
    for control, direction in (("year", 1), ("day", -1)):
        desk.app.handle(desk.rig.event("turn", control, direction=direction, steps=1))
    if settled:
        desk.wait(1)
    before = named(seen, "Dial")[-1]
    assert before.options["now_playing"] is not None and before.options["settled"] is settled
    count = len(named(seen, "Dial"))
    ends(desk)
    after = named(seen, "Dial")[count]
    assert after.options["now_playing"] is None and desk.ctl.state == "dial" and desk.ctl.play_state == "ended"
    assert after.show.date != (3, 5, 1969)  # the date turned to, not that of the show that ended
    assert (after.show, after.hot, after.direction) == (before.show, before.hot, before.direction)
    assert after.options["settled"] is settled and before.hot is not None and before.direction == -1
    one_play_restarts(desk)
    assert named(seen, "Dial")[-1].options["now_playing"] is not None and desk.ctl.state == "dial"


@LOOKS
@OUTPUTS
@A_WAS
def test_r12_the_tape_list_loses_its_mark_and_keeps_the_highlight(tmp_path, monkeypatch, look, output, a):
    desk = ready(tmp_path, monkeypatch, look, output, a)
    desk.rig.hold("select")
    desk.app.handle(desk.rig.event("turn", "year", direction=1, steps=1))
    assert (desk.ctl._tapes.playing, desk.ctl._tapes.sel) == (0, 1)
    seen = posted(desk)
    ends(desk)
    assert (desk.ctl._tapes.playing, desk.ctl._tapes.sel, desk.ctl.state) == (None, 1, "tapes")
    assert len(named(seen, "Tapes")) == 1
    desk.press("stop")
    assert (desk.ctl.state, desk.ctl.play_state) == ("paused", "ended")


@LOOKS
@OUTPUTS
def test_r12_a_tape_list_opened_after_the_end_marks_no_tape_and_starts_on_the_show(tmp_path, monkeypatch, look,
                                                                                  output):
    desk = ready(tmp_path, monkeypatch, look, output)
    desk.ctl.tape = dataclasses.replace(desk.ctl.tape, index=1)  # the second row, so that a highlight of 0 would show
    ends(desk)
    desk.rig.hold("select")
    assert (desk.ctl.state, desk.ctl._tapes.playing, desk.ctl._tapes.sel) == ("tapes", None, 1)


@LOOKS
@OUTPUTS
def test_r12_the_band_list_open_at_the_end_leads_to_a_dial_with_nothing_playing(tmp_path, monkeypatch, look, output):
    desk = held(tmp_path, monkeypatch, look, output)
    offer(desk, in_the_band_list)
    in_the_band_list(desk)
    mark = len(desk.player.calls)
    ends(desk)
    assert (desk.ctl.state, desk.ctl.play_state) == ("bandpick", "ended") and desk.player.calls[mark:] == []
    seen = posted(desk)
    desk.press("stop")
    assert desk.ctl.state == "dial" and named(seen, "Dial")[-1].options["now_playing"] is None
    one_play_restarts(desk)


@LOOKS
@OUTPUTS
@pytest.mark.parametrize("way", CHOICES[1:])
def test_r12_the_ended_show_chosen_again_is_loaded_and_plays(tmp_path, monkeypatch, way, output, look):
    desk = held(tmp_path, monkeypatch, look, output)
    offer(desk, way)
    ends(desk)
    choose_a(desk, way)
    assert desk.ctl.state == "travel" and desk.ctl.loading.iso == FIRST
    desk.rig.pump()
    desk.sound(desk.player)
    assert [c for c in since(desk) if c[0] == "insert_tape"] == [("insert_tape", A_ID)]
    assert (desk.ctl.state, desk.ctl.play_state, desk.ctl.track) == ("playing", "play", 0)
    all_counted(desk, 2)


@LOOKS
def test_r12_a_room_s_end_while_the_next_show_loads_marks_the_show_and_the_load_goes_on(tmp_path, monkeypatch, look):
    desk = held(tmp_path, monkeypatch, look, "Kitchen")
    desk.choose_b()
    to_dial(desk)
    seen = posted(desk)
    ends(desk)
    assert desk.ctl.play_state == "ended" and desk.ctl.loading.iso == box_memory.SECOND
    assert named(seen, "Dial")[-1].options["now_playing"] is None
    queued = list(desk.app.work.queue)
    desk.rig.press("play_pause")  # not swallowed by the end: nothing is sent while the other show is on its way
    assert list(desk.app.work.queue) == queued and desk.ctl.play_state == "ended"
    desk.rig.pump()
    assert desk.on_screen() == box_memory.SECOND and desk.ctl.play_state == "play"
    all_counted(desk, 2)


def test_r12_the_ended_show_chosen_while_the_next_one_may_be_in_the_room_is_loaded_again(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch, output="Kitchen")
    desk.choose_b()
    ends(desk)
    choose_a(desk, on_the_dial)
    assert desk.ctl.state == "travel" and desk.ctl.loading.iso == FIRST
    desk.rig.pump()
    assert [c for c in since(desk) if c[0] == "insert_tape"] == [("insert_tape", A_ID)]
    assert desk.on_screen() == FIRST and desk.ctl.play_state == "play"


@LOOKS
@OUTPUTS
def test_r12_an_end_around_a_load_that_failed_before_the_player_is_marked(tmp_path, monkeypatch, look, output):
    desk = held(tmp_path, monkeypatch, look, output)
    b_fails_first(desk)
    ends(desk)
    # the jack's idle says nothing while the failed load is still there; mpv goes on saying it with every read
    assert (desk.ctl.state, desk.ctl.play_state) == ("cantplay", "play" if not output else "ended")
    desk.press("stop")
    if not output:
        desk.rig.recv("track", -1)
    assert (desk.ctl.state, desk.ctl.play_state) == ("dial", "ended")
    one_play_restarts(desk)


@LOOKS
@OUTPUTS
def test_r12_an_end_after_the_show_left_the_player_changes_nothing(tmp_path, monkeypatch, look, output):
    desk = held(tmp_path, monkeypatch, look, output)
    lead(desk)
    to_dial(desk)
    desk.press("stop")
    ends(desk)
    assert (desk.ctl.state, desk.ctl.play_state) == ("dial", "stop")
    one_play_loads_a(desk)


def test_r12_wifi_setup_keeps_a_room_s_end_unmarked(tmp_path, monkeypatch):
    desk = held(tmp_path, monkeypatch, output="Kitchen")
    with desk.app._ctl:
        desk.ctl._enter("setup")
    ends(desk)
    assert desk.ctl.play_state == "play"


# with tour mode on nothing changes: the next show loads quietly, or the end stays unmarked where it did

def on_the_dial_screen(desk):
    to_dial(desk)


def in_the_bands(desk):
    in_the_band_list(desk)


QUIET_UNDER = (on_the_dial_screen, the_tapes, in_the_bands, in_the_menu, row("favorites"), on_info, a_notice, sleeping)
QUIET_IDS = ["dial", "tape list", "band list", "menu", "favorites", "info", "notice", "sleep"]


def touring(tmp_path, monkeypatch, look, output, screen):
    desk = held(tmp_path, monkeypatch, look, output)
    offer(desk, in_the_band_list if screen is in_the_bands else in_the_tape_list)
    desk.ctl.on_favorites(())
    desk.ctl.tour = True
    screen(desk)
    return desk


@LOOKS
@OUTPUTS
@pytest.mark.parametrize("screen", QUIET_UNDER, ids=QUIET_IDS)
def test_r13_with_tour_on_the_end_loads_the_next_show_and_redraws_nothing(tmp_path, monkeypatch, look, output, screen):
    desk = touring(tmp_path, monkeypatch, look, output, screen)
    was, seen = desk.ctl.state, posted(desk)
    ends(desk)
    assert desk.ctl.state == was and desk.ctl.loading.quiet and desk.ctl.loading.iso == box_memory.SECOND
    assert not named(seen, "Dial") and not named(seen, "Tapes")
    if screen is the_tapes:
        assert desk.ctl._tapes.playing == 0
    desk.rig.pump()
    desk.sound(desk.player)
    assert desk.on_screen() == box_memory.SECOND and desk.ctl.play_state == "play"
    assert desk.ctl.state == was or screen is a_notice  # its few seconds are up while the jack's sound is awaited


@LOOKS
@OUTPUTS
@pytest.mark.parametrize("screen", (on_the_dial_screen, the_tapes, in_the_bands, a_notice, sleeping),
                         ids=["dial", "tape list", "band list", "notice", "sleep"])
def test_r13_with_tour_on_and_no_next_show_the_end_stays_unmarked(tmp_path, monkeypatch, look, output, screen):
    desk = touring(tmp_path, monkeypatch, look, output, screen)
    monkeypatch.setattr(type(desk.ctl.model.snap), "next_show", lambda *a: None)
    was, seen = desk.ctl.state, posted(desk)
    ends(desk)
    assert (desk.ctl.state, desk.ctl.play_state, desk.ctl.loading) == (was, "play", None)
    assert not named(seen, "Dial") and not named(seen, "Tapes")
    if screen is the_tapes:
        assert desk.ctl._tapes.playing == 0


@LOOKS
@OUTPUTS
def test_r13_with_tour_on_a_tape_list_opened_on_an_ended_show_still_marks_it(tmp_path, monkeypatch, look, output):
    desk = touring(tmp_path, monkeypatch, look, output, on_the_dial_screen)
    ends(desk)
    assert desk.ctl.play_state == "ended"
    desk.ctl.model.set_date(datetime.date.fromisoformat(FIRST))
    desk.rig.hold("select")
    assert (desk.ctl.state, desk.ctl._tapes.playing) == ("tapes", 0)


# --- the docs ---------------------------------------------------------------------------------------------

# Each decision of this change, with words its entry in docs/UI.md has to hold.
DECISIONS = {
    "GZ-D-073": ("speaker change", "jack counts as loading until its first sound", "60 s"),
    "GZ-D-074": ("Choosing the show on the screen again", "same tape"),
    "GZ-D-075": ("Stop cancels a show that loads", "Play/Pause does nothing"),
    "GZ-D-076": ("speaker change after that Stop", "silent"),
    "GZ-D-077": ("FLAC badge follows the speaker",),
    "GZ-D-078": ("marked ended on every screen", "replaces RB3 of show-end"),
}


@pytest.mark.parametrize("ruling", DECISIONS)
def test_r14_each_decision_stands_in_the_ui_decisions_and_the_architecture(ruling):
    text = (box_memory.ROOT / "docs/UI.md").read_text(encoding="utf-8")
    decided = text.split("\n### What was decided\n")[1].split("\n## ")[0]
    assert decided.count(f"\n- **{ruling}.** ") == 1
    entry = " ".join(decided.split(f"\n- **{ruling}.** ")[1].split("\n- **")[0].split())
    for words in DECISIONS[ruling]:
        assert words in entry, words
    assert ruling in box_memory.doc("docs/ARCHITECTURE.md")


def test_r14_the_architecture_names_the_new_fields_and_no_removed_one():
    built = box_memory.doc("docs/ARCHITECTURE.md")
    for name in ("_unheard", "_flac", "_inserted", "_lost"):
        assert f"`{name}`" in built or f"`App.{name}`" in built, name
    for name in ("_moved", "_silent_after_switch"):
        assert name not in built, name


def test_r14_the_change_log_and_the_code_map_tell_of_the_build():
    log = (box_memory.ROOT / "agents/IMPLEMENTATION.md").read_text(encoding="utf-8").split("\n## Change log\n")[1]
    entries = [" ".join(e.split()) for e in log.split("\n### ")[1:]]
    told = [e for e in entries if e.startswith("2026-12-28 fix-pack-2 ")]
    assert len(told) == 1 and "GZ-D-073 to GZ-D-078" in told[0]
    listed = (box_memory.ROOT / "docs/CODEMAP.md").read_text(encoding="utf-8")
    assert listed.count("\n- `test_fix_pack_2.py`: ") == 1
