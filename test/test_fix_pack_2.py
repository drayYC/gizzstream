"""Tests of how the box shows what it plays: after a speaker change, and while a show is on its way.

A test is named `test_r<n>_...`. Every case goes through the app's message path on a made-up clock: A is the show the
screen has, B the one chosen after it. No test sleeps or reaches the network.
"""
import datetime

import pytest

from timemachine import config  # noqa: F401  (config before utils)
from timemachine import favorites
from timemachine.ui import adapters

from . import test_box_memory as box_memory
from .test_box_memory import A_AT, A_ID, B_ID, LOOKS, Move, b_fails, stop_while_loading
from .test_paper_stage import Box
from .test_show_end import FIRST, Archive, Rig, Tape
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


# --- the show on the screen chosen again while another one is on its way ------------------------------------

def held(tmp_path, monkeypatch, look="now", output="", changed=False, a="playing"):
    """A on `output`. `changed` True: the box starts on the other output and is changed to this one before B is in the
    player. "failed": a change away from `output` is asked for while B loads, and does not work."""
    old = {"": "Kitchen", "Kitchen": ""}[output] if changed is True else output
    desk = Desk(tmp_path, monkeypatch, look, old, a)
    desk.output, desk.changed, desk.player = output, changed, desk.players[output]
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
    assert desk.ctl.loading.iso == box_memory.SECOND and desk.on_screen() == FIRST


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
