"""Tests of how the box shows what it plays: after a speaker change, and while a show is on its way.

A test is named `test_r<n>_...`. Every case goes through the app's message path on a made-up clock: A is the show the
screen has, B the one chosen after it. No test sleeps or reaches the network.
"""
import pytest

from timemachine import config  # noqa: F401  (config before utils)
from timemachine.ui import adapters

from . import test_box_memory as box_memory
from .test_box_memory import A_AT, A_ID, B_ID, LOOKS, Move, stop_while_loading
from .test_paper_stage import Box
from .test_show_end import Archive, Rig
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
