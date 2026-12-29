"""Tests of the box's use of memory and of how a show starts on it.

A test is named `test_r<n>_...`. What the program does as it starts is seen in a fresh interpreter only, because a
module once loaded stays; those starts are made once, side by side, and shared.
"""
import ast
import datetime
import json
import logging
import subprocess
import sys
import types
from pathlib import Path

import pytest

from timemachine import config  # noqa: F401  (config before utils)
from timemachine import GD, favorites, memory, sonos
from timemachine.ui import adapters
from timemachine.ui import app as th_app

from .test_favorites import to_row
from .test_paper_release import PlaceJack
from .test_paper_stage import Box, give, unslept  # noqa: F401
from .test_show_end import FIRST, SECOND, Archive, Rig, Room, Tape, TimedJack
from .test_ui_app import FLOW_DATES, open_dial

ROOT = Path(__file__).resolve().parents[1]


# --- the start of the program: the memory pools ----------------------------------------------------------

# Imports main.py as the console script does. The C library is a stand-in that notes, at the moment of each
# call, which of the heavy modules are already loaded. Arguments: the stand-in's kind, a folder with `mpv.py`.
START = """
import ctypes
import json
import os
import subprocess
import sys

kind, fakes = sys.argv[1:]
sys.path.insert(0, fakes)  # a stand-in for mpv that is, unlike one put in sys.modules, not loaded yet
os.system = lambda command: 0  # loading the options sets the Pi's LED with sudo
# The program reads the system's name and version with `cat`. Off the Pi that fails and the options do not load;
# "Ubuntu" is its own name for a machine without the box's LED and buttons.
subprocess.check_output = lambda command, **kwargs: {"cat /etc/os-release": b'NAME="Ubuntu"\\nVERSION_ID="11"\\n'}[command]

WATCHED = ["timemachine.config", "timemachine.GD", "numpy", "mpv"]
calls, opened = [], []


class Library:
    pass


def mallopt(param, value):
    calls.append([param, value, [name for name in WATCHED if name in sys.modules]])
    if kind == "raises":
        raise OSError("planted")
    return 0 if kind == "refuses" else 1


real_cdll = ctypes.CDLL


def cdll(name, *args, **kwargs):
    if name is not None:
        return real_cdll(name, *args, **kwargs)
    opened.append(name)
    library = Library()
    if kind != "missing":
        library.mallopt = mallopt
    return library


ctypes.CDLL = cdll
import timemachine.main

print(json.dumps({"calls": calls, "opened": len(opened), "loaded": [n for n in WATCHED if n in sys.modules]}))
"""

# name -> (the stand-in's kind, MALLOC_ARENA_MAX or None for not set, what the log says)
STARTS = {
    "works": ("works", None, "limited to 2"),
    "set": ("works", "4", "left as the environment sets them"),
    "set empty": ("works", "", "limited to 2"),
    "no mallopt": ("missing", None, "not limited: no mallopt here"),
    "refused": ("refuses", None, "not limited: refused"),
    "raises": ("raises", None, "not limited: OSError"),
}


@pytest.fixture(scope="module")
def starts(tmp_path_factory):
    """name -> (what the start printed, what it logged)."""
    fakes = tmp_path_factory.mktemp("fakes")
    (fakes / "mpv.py").write_text("class MPV:\n    pass\n")
    started, seen = {}, {}
    try:
        for name, (kind, setting, _) in STARTS.items():
            env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path_factory.mktemp("home")),
                   "PYTHONDONTWRITEBYTECODE": "1"}
            if setting is not None:
                env["MALLOC_ARENA_MAX"] = setting
            started[name] = subprocess.Popen([sys.executable, "-c", START, kind, str(fakes)], cwd=ROOT, env=env,
                                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE, text=True)
        for name, process in started.items():
            out, err = process.communicate(timeout=30)
            assert process.returncode == 0, err[-1500:]
            seen[name] = json.loads(out.splitlines()[-1]), err
    finally:
        for process in started.values():
            if process.poll() is None:
                process.kill()
                process.wait()
    return seen


def test_r1_the_limit_is_set_once_before_anything_heavy_is_loaded(starts):
    seen, _ = starts["works"]
    assert seen["calls"] == [[-8, 2, []]] and seen["opened"] == 1
    # the watch looks for the right names: the start does load these, only later
    assert {"timemachine.config", "timemachine.GD", "mpv"} <= set(seen["loaded"])


def test_r1_the_module_needs_the_standard_library_only():
    tree = ast.parse(Path(memory.__file__).read_text())
    names = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
    names += [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
    assert names and {name.split(".")[0] for name in names} <= sys.stdlib_module_names


def test_r2_a_setting_in_the_environment_is_left_alone(starts):
    seen, _ = starts["set"]
    assert seen["calls"] == [] and seen["opened"] == 0


def test_r2_an_empty_setting_counts_as_not_set(starts):
    seen, _ = starts["set empty"]
    assert seen["calls"] == [[-8, 2, []]]


@pytest.mark.parametrize("name", ["no mallopt", "refused", "raises"])
def test_r3_the_program_goes_on_without_the_limit(starts, name):
    seen, _ = starts[name]  # the fixture has already held that the start ended well
    assert len(seen["calls"]) == (0 if name == "no mallopt" else 1)
    assert "timemachine.GD" in seen["loaded"]


@pytest.mark.parametrize("name", STARTS)
def test_r3_one_line_says_what_was_done(starts, name):
    _, logged = starts[name]
    lines = [line for line in logged.splitlines() if "memory pools:" in line]
    assert len(lines) == 1
    assert lines[0].endswith(f" INFO: timemachine.main memory pools: {STARTS[name][2]}")


# --- mpv's stream cache on the jack ----------------------------------------------------------------------

BACK, AHEAD = "demuxer-max-back-bytes", "demuxer-max-bytes"
LIMITS = [(AHEAD, 67108864), (BACK, 16777216)]


class CacheJack(PlaceJack):
    """The jack as the program meets it. `log` holds, in order, the cache sizes the player was asked to take and the
    files it was given; a property named in `refused` is refused, as mpv does."""

    def __init__(self, clock, refused=()):
        super().__init__(clock)
        self.refused, self.log = refused, []

    def _set_property(self, name, value):
        if name.startswith("demuxer-"):
            self.log.append((name, value))
        if name in self.refused:
            raise AttributeError(f"planted: no property {name}")
        super()._set_property(name, value)

    def insert_tape(self, tape):
        self.log.append("file")
        super().insert_tape(tape)

    def property_observer(self, name):
        return lambda callback: callback

    def set_audio_device(self, device):
        pass


class CacheRoom(Room):
    """A room that would show a size it was asked to take."""

    room_name, tape = "Kitchen", None

    def _set_property(self, name, value):
        self.calls.append(("_set_property", name, value))


def sizes(calls):
    return [c for c in calls if "demuxer" in str(c)]


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def timed(monkeypatch, clock):
    monkeypatch.setattr(GD, "time", types.SimpleNamespace(sleep=clock.sleep))  # GDPlayer's own waits take no time


def started_on_the_jack(tmp_path, monkeypatch, refused=()):
    """A rig whose player `default_player` made, with no saved room, and which then got a show."""
    monkeypatch.setattr(sonos, "saved_speaker", lambda options: "")

    def make(clock):
        timed(monkeypatch, clock)
        monkeypatch.setattr(GD, "GDPlayer", lambda: CacheJack(clock, refused))
        player, missing = th_app.default_player(lambda message: None)
        assert missing is None and player.log == LIMITS  # there before the player has any file
        return player

    return Rig(tmp_path, tracks=5, make_jack=make)


def started_on_a_room(tmp_path, monkeypatch, refused=()):
    """A rig that plays a show in a room and has no jack player yet; `(rig, room, made)`, `made` holding the jacks
    the program makes."""
    rig, room, made = Rig(tmp_path, tracks=5, start=False), CacheRoom(), []
    clock = rig.app.clock
    timed(monkeypatch, clock)

    def make_jack():
        made.append(CacheJack(clock, refused))
        return made[-1]

    rig.app._make_jack, rig.app._make_room, rig.app._rooms = make_jack, lambda found: room, {"Kitchen": "spk"}
    rig.app._sleep, rig.app._save_speaker = clock.sleep, lambda target: None
    rig.app._adapter = adapters.PlayerAdapter(room)
    rig.select(FIRST)
    return rig, room, made


def switch(rig, target):
    rig.app.execute(("switch", target, 0, 0.0, "play"))
    rig.pump()


def test_r7_the_default_player_on_the_jack_gets_each_limit_once_before_its_first_file(home, monkeypatch):
    rig = started_on_the_jack(home, monkeypatch)
    assert rig.jack.log == LIMITS + ["file"]
    rig.select(SECOND)
    assert rig.jack.log == LIMITS + ["file", "file"]


def test_r7_a_jack_made_by_a_speaker_change_gets_each_limit_once_and_a_room_never(home, monkeypatch):
    rig, room, made = started_on_a_room(home, monkeypatch)
    assert made == [] and "insert_tape" in room.calls
    switch(rig, "")
    assert made[0].log == LIMITS + ["file"] and rig.app._adapter.player is made[0]
    switch(rig, "Kitchen")
    switch(rig, "")
    assert len(made) == 1 and made[0].log == LIMITS + ["file", "file"]  # the same player, not limited again
    assert sizes(room.calls) == []


def test_r7_the_jack_that_stands_in_for_a_missing_room_gets_the_limits(home):
    rig = Rig(home, start=False)
    jack = CacheJack(rig.app.clock)
    rig.app._saved_room, rig.app._make_jack = lambda: "Kitchen", lambda: jack
    rig.app._find_player = lambda name, post: None
    rig.app._stop = types.SimpleNamespace(is_set=lambda: False, wait=lambda timeout: False)  # no wait between tries
    rig.app._net.set()
    assert rig.app._first_player() == (jack, "Kitchen") and jack.log == LIMITS


@pytest.mark.parametrize("make", [th_app.default_player, lambda post: th_app.default_find_player("Kitchen", post)],
                         ids=["default player", "found room"])
def test_r7_a_room_the_program_starts_on_gets_no_limit(home, monkeypatch, make):
    room = CacheRoom()
    monkeypatch.setattr(sonos, "choose_player", lambda *args, **kwargs: (room, None))
    make(lambda message: None)
    assert sizes(room.calls) == []


REFUSALS = pytest.mark.parametrize("refused", [(AHEAD,), (BACK,), (AHEAD, BACK)], ids=["ahead", "back", "both"])


def warnings(caplog):
    return [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]


def said(refused):
    return [f"stream cache: {name} not set: AttributeError" for name in refused]


@REFUSALS
def test_r8_a_default_player_that_refuses_a_limit_still_plays(home, monkeypatch, caplog, refused):
    rig = started_on_the_jack(home, monkeypatch, refused)
    assert rig.jack.log == LIMITS + ["file"]  # the other one was still asked for
    assert rig.ctl.state == "playing" and ("pause", False) in rig.jack.events
    assert warnings(caplog) == said(refused)


@REFUSALS
def test_r8_a_jack_that_refuses_a_limit_still_takes_the_show_from_a_room(home, monkeypatch, caplog, refused):
    rig, _, made = started_on_a_room(home, monkeypatch, refused)
    switch(rig, "")
    assert made[0].log == LIMITS + ["file"] and ("pause", False) in made[0].events
    assert rig.app._adapter.player is made[0] and rig.ctl.state == "playing"
    assert warnings(caplog) == said(refused)


# --- sound that comes after "This show didn't load" ------------------------------------------------------

THIRD = FLOW_DATES[2]
LOOKS = pytest.mark.parametrize("look", ("now", "paper"))


class SilentJack(TimedJack):
    """A jack that is silent after each play until `sound` is called."""

    def __init__(self, clock):
        super().__init__(clock, None)

    def play(self, *args, **kwargs):
        self.pos = 0
        super().play(*args, **kwargs)

    def sound(self):
        self.sound_at = self.clock()


class Late:
    """The App of either look on a silent jack, with FIRST on the Dial and two tapes on that date. In the paper look
    its Front and Scene draw on a paper renderer, so what is on the screen is what was drawn."""

    def __init__(self, tmp_path, look, tour=False):
        if look == "paper":
            self.box, self.rig = Box(tour=tour, seen_dial_hint=True), None
            self.app, self.jack = self.box.app, SilentJack(self.box.g.clock)
            self.app._state_path = str(tmp_path / "etree_state.json")
            self.app._archive, self.app._adapter = Archive(3), adapters.PlayerAdapter(self.jack)
            open_dial(self.app)
        else:
            self.box, self.rig = None, Rig(tmp_path, tour=tour, start=False, make_jack=SilentJack)
            self.app, self.jack = self.rig.app, self.rig.jack
        self.ctl, self.clock = self.app.controller, self.app.clock
        self.app._snap.tapes[FIRST] = 2
        other = Tape(FIRST, 3)
        other.identifier += ".other"
        self.app._archive.tape_dates[FIRST].append(other)
        self.ctl.model.set_date(datetime.date.fromisoformat(FIRST))

    def press(self, control):
        give(self.app, "press", control)
        self.pump()

    def hold(self, control):
        give(self.app, "hold", control, label="HOLD")
        self.pump()

    def turn(self, control, direction=1):
        give(self.app, "turn", control, direction=direction, steps=1)
        self.pump()

    def pump(self):
        for _ in range(10):
            while not self.app.work.empty():
                self.app.execute(self.app.work.get_nowait())
            self.app.tick()
            if self.app.work.empty() and self.app.inbox.empty():
                return

    def advance(self, seconds):
        self.clock.advance(seconds)
        self.app.tick()
        self.pump()

    def read(self):
        """One idle read of ui-player, then what it posted."""
        self.app._idle()
        self.pump()

    def sound(self):
        self.jack.sound()
        self.read()

    def waiting_sound(self):
        """The sound has come and its report is in the inbox, not yet read."""
        self.jack.sound()
        self.app._idle()
        assert any(message[0] == "playing" for message in list(self.app.inbox.queue))

    def give_up(self):
        """The 60 s of the load that is on its way run out."""
        self.advance(61)
        assert self.ctl.state == "cantplay"

    def shows_message(self, up):
        if self.box is None:
            posts = [request.name for request, _ in self.app.renderer.posts]
            assert (posts[-1] == "CantPlay") == up, posts[-3:]
            return
        self.box.run(0.3)
        assert (self.box.scene.part.kind == "message") == up, self.box.scene.part.kind
        assert not self.box.g.problems

    def shows_playing(self):
        """The message is gone, and Playing is what is on once the landing is over."""
        assert self.ctl.state == "playing" and self.ctl.play_state == "play"
        if self.box is None:
            names = [request.name for request, _ in self.app.renderer.posts]
            after_message = len(names) - 1 - names[::-1].index("CantPlay") if "CantPlay" in names else 0
            assert "Landing" in names[after_message:] and names[-1] in ("Landing", "Spin"), names[-4:]
            return
        self.box.run(0.3)
        self.box.g.clock.advance(10)  # the landing is timed by the clock
        self.box.run(0.3)
        assert self.box.scene.part.kind == "playing" and self.box.scene.under is None
        assert self.box.shown[-1].name in ("Landing", "Spin") and not self.box.g.problems


def chosen_show(late):
    late.press("select")


def random_show(late):
    late.hold("play_pause")


def listed_tape(late):
    late.hold("select")
    late.turn("day")
    late.press("select")


def favorite_show(late):
    late.ctl.on_favorites((favorites.FavRow("Grateful Dead", SECOND, "Barton Hall", "streams", None),))
    late.press("month")
    to_row(late, "menu", next(r.text for r in late.ctl._level_rows("menu") if r.text.upper() == "FAVORITES"))
    late.press("select")
    late.press("select")


PICKS = pytest.mark.parametrize("pick", (chosen_show, random_show, listed_tape, favorite_show))


def every_control_works(late):
    ctl, jack = late.ctl, late.jack
    late.press("play_pause")
    assert ctl.state == "paused" and jack.named("pause")
    late.press("play_pause")
    assert ctl.state == "playing"
    late.press("ffwd")
    late.advance(1)
    assert ("_set_property", "playlist-pos", 1) in jack.calls
    late.press("rewind")
    late.advance(1)
    assert ctl.track == 0
    late.hold("ffwd")
    late.advance(1)
    seeks = len(jack.named("fseek"))
    assert seeks
    late.hold("rewind")
    late.advance(1)
    assert len(jack.named("fseek")) > seeks
    calls = list(jack.calls)
    for control in ("select", "day", "year"):  # these presses do nothing on Playing
        late.press(control)
        assert ctl.state == "playing"
    assert jack.calls == calls
    for control in ("day", "month", "year"):  # each knob's turn opens the Dial, which goes back on its own
        late.turn(control)
        assert ctl.state == "dial"
        late.advance(31)
        assert ctl.state == "playing"
    if ctl.favorites is None:
        ctl.on_favorites(())  # without the list nothing can be saved
    give(late.app, "hold", "year", label="HOLD")  # no round: what it asks of ui-player is looked at first
    if ctl.state == "confirm":  # a saved show: the hold asks before it removes it
        late.press("stop")
    else:
        assert [item[0] for item in late.app.work.queue] == ["fav_save"]
        late.app.work.get_nowait()
    assert ctl.state == "playing"
    late.press("month")
    assert ctl.state == "menu"
    late.press("month")
    assert ctl.state == "playing"
    late.hold("day")
    assert ctl.state == "sleep"
    late.press("play_pause")
    assert ctl.state == "playing" and ctl.play_state == "play"
    late.advance(ctl.ambient_delay + 1)
    assert ctl.state == "ambient"
    late.press("select")
    assert ctl.state == "playing"
    if ctl.tape.date.isoformat() == FIRST:  # the one date with a second tape
        late.hold("select")
        assert ctl.state == "tapes"
        late.press("stop")
    assert ctl.state == "playing"
    stops = len(jack.named("stop"))
    late.press("stop")
    assert ctl.play_state == "stop" and len(jack.named("stop")) > stops
    late.turn("year")
    assert ctl.state == "dial"
    late.hold("play_pause")
    assert ctl.state == "travel" and ctl.loading is not None


@LOOKS
@PICKS
@pytest.mark.parametrize("after", (1, 60))
def test_r4_sound_after_the_message_brings_playing(tmp_path, unslept, look, pick, after):
    late = Late(tmp_path, look)
    pick(late)
    want = late.ctl.loading
    late.give_up()
    late.shows_message(True)
    late.advance(after)
    late.sound()
    late.shows_playing()
    assert late.ctl.tape.date.isoformat() == want.iso and late.ctl.loading is None
    if after == 1:
        every_control_works(late)


def press_stop(late):
    late.press("stop")
    assert late.ctl.state == "dial"


def press_month(late):
    late.press("month")
    assert late.ctl.state == "menu"


def press_retry(late):
    late.press("select")
    assert late.ctl.state == "travel"


def choose_another(late):
    give(late.app, "turn", "year", direction=1, steps=1)  # no round yet: a report that is waiting stays waiting
    late.ctl.model.set_date(datetime.date.fromisoformat(THIRD))
    late.press("select")
    assert late.ctl.state == "travel" and late.ctl.loading.iso == THIRD


THEN = pytest.mark.parametrize("then", (press_stop, press_month, press_retry, choose_another))


@LOOKS
@THEN
@pytest.mark.parametrize("waiting", (False, True), ids=["comes later", "already waiting"])
def test_r5_the_old_sound_changes_nothing_after_the_message_was_left(tmp_path, unslept, look, then, waiting):
    late = Late(tmp_path, look)
    chosen_show(late)
    late.give_up()
    if waiting:
        late.waiting_sound()
    then(late)
    before = late.ctl.state, late.ctl.loading, late.ctl.tape
    if not waiting:
        # A new play takes the jack over, so after one the first load's sound can only be a report already made
        if then in (press_stop, press_month):
            late.sound()
        else:
            late.read()
    assert (late.ctl.state, late.ctl.loading, late.ctl.tape) == before
    assert late.ctl.tape is None
    if then in (press_retry, choose_another):
        late.shows_message(False)
        late.sound()  # its own sound
        late.shows_playing()
        assert late.ctl.tape.date.isoformat() == before[1].iso


@LOOKS
@pytest.mark.parametrize("waiting", (False, True), ids=["comes later", "already waiting"])
def test_r5_a_date_knob_on_the_message_gives_the_show_up_at_once(tmp_path, unslept, look, waiting):
    late = Late(tmp_path, look)
    chosen_show(late)
    late.give_up()
    if waiting:
        late.waiting_sound()
    give(late.app, "turn", "day", direction=1, steps=1)
    late.app.tick()  # the program's round: the input, what was reported, then the timers; ui-player comes after
    assert late.ctl.state == "dial" and late.ctl.loading is None
    if waiting:  # read in that round, ahead of the timers: the show plays, and the Dial goes back to it
        assert late.ctl.tape.date.isoformat() == FIRST and late.ctl.play_state == "play"
        late.pump()
        late.advance(31)
        assert late.ctl.state == "playing"
        return
    assert "stop" in [item[0] for item in late.app.work.queue]  # the load is cancelled and the player stopped
    late.pump()
    late.sound()
    late.advance(31)
    assert late.ctl.state == "dial" and late.ctl.tape is None


@LOOKS
def test_r5_a_report_of_the_first_try_is_dropped_after_the_retry_also_when_it_is_read_last(tmp_path, unslept, look):
    late = Late(tmp_path, look)
    chosen_show(late)
    late.give_up()
    late.waiting_sound()
    give(late.app, "press", "select")  # the retry is queued, and the old report is read before ui-player takes it
    late.app.tick()
    assert late.ctl.state == "travel" and late.ctl.tape is None
    late.pump()
    assert late.ctl.state == "travel" and late.ctl.loading is not None
    late.sound()
    late.shows_playing()


# --- and tour mode ----------------------------------------------------------------------------------------


def tour_playing(tmp_path, look):
    late = Late(tmp_path, look, tour=True)
    chosen_show(late)
    late.sound()
    assert late.ctl.state == "playing"
    return late


def show_ends(late):
    """What mpv reports at the end of a show: its last track, then that it has nothing left to play."""
    for index in (2, -1):
        late.jack.pos = index
        late.app.inbox.put(("track", index))
        late.pump()


@LOOKS
def test_r6_a_quiet_load_that_was_given_up_stays_given_up(tmp_path, unslept, look):
    late = tour_playing(tmp_path, look)
    late.press("month")
    show_ends(late)
    assert late.ctl.loading.quiet and late.ctl.loading.iso == SECOND
    late.advance(61)
    assert late.ctl.loading is None
    before = late.ctl.state  # the menu closed itself in that time
    late.sound()
    assert late.ctl.state == before and late.ctl.tape.date.isoformat() == FIRST and late.ctl.play_state == "ended"


@LOOKS
@pytest.mark.parametrize("screen", ("playing", "ambient"))
def test_r6_a_tour_show_that_is_late_plays_and_the_next_one_follows(tmp_path, unslept, look, screen):
    late = tour_playing(tmp_path, look)
    if screen == "ambient":
        late.advance(late.ctl.ambient_delay + 1)
    assert late.ctl.state == screen
    show_ends(late)
    assert late.ctl.state == "travel" and late.ctl.loading.iso == SECOND
    late.give_up()
    late.shows_message(True)
    late.sound()
    late.shows_playing()
    assert late.ctl.tape.date.isoformat() == SECOND
    show_ends(late)
    assert late.ctl.state == "travel" and late.ctl.loading.iso == THIRD
    late.sound()
    assert late.ctl.state == "playing" and late.ctl.tape.date.isoformat() == THIRD


# --- a speaker change while a show loads -----------------------------------------------------------------
#
# A is the show on the screen before, B the one that loads. Which of them moves depends on what is in the player:
#
#   owner        ui-app (screen)         ui-player                 the players
#   Select B --> loading B, A on screen --> play B -------------------> old: insert B, play (silent)
#   Speaker  --> notes the number of A  --> switch ------------------> old: stop; new: insert B, track 1, play
#                "Speaker changed"      <-- switched (no list, no track)
#                Playing shows B        <-- playing B ................ new: B has sound

A_ID, B_ID = f"gd{FIRST}", f"gd{SECOND}"
A_AT = 40.0  # where A is, in its third track, when B is chosen


class SwitchJack(SilentJack):
    """The jack as a switch meets it. `instant`: it has sound as soon as it is told to play. `on_insert` is called as
    a show is loaded, and a show named in `broken` cannot be. A property it does not have is an error."""

    def __init__(self, clock):
        super().__init__(clock)
        self.instant, self.on_insert, self.on_play, self.broken, self.tape = False, None, None, set(), None

    def insert_tape(self, tape):
        super().insert_tape(tape)
        if self.on_insert:
            self.on_insert(tape)
        if tape.identifier in self.broken:
            raise OSError("planted: cannot load")
        self.tape = tape

    def play(self, *args, **kwargs):
        super().play(*args, **kwargs)
        if self.instant:
            self.sound()
        if self.on_play:
            self.on_play()

    def get_prop(self, name):
        if name == "core-idle":
            return self._core_idle()
        return {"playlist-pos": self.pos, "playlist-playing-pos": self.pos, "duration": 300.0}[name]

    def seek(self, destination, reference):
        assert reference == "absolute"
        self.calls.append(("seek", destination))

    def property_observer(self, name):
        return lambda callback: callback


class SwitchRoom(Room):
    """A room that records each call with what it was given. Its list is one track shorter than the archive's, and
    its files are FLAC. It has sound as soon as it is told to play."""

    room_name = "Kitchen"

    def __init__(self):
        super().__init__()
        self._show, self.on_insert, self.on_play, self.broken, self.slot = None, None, None, set(), 0

    def insert_tape(self, tape):
        self.calls.append(("insert_tape", tape.identifier))
        if self.on_insert:
            self.on_insert(tape)
        if tape.identifier in self.broken:
            raise OSError("planted: cannot load")
        view = types.SimpleNamespace(tracks=lambda: tape.tracks()[:-1])
        self._show = types.SimpleNamespace(view=view, urls=("song.flac",))
        self.slot = 0

    def jump_to(self, index):
        self.slot = index
        self.calls.append(("jump_to", index))

    def play(self, *args, **kwargs):
        self.calls.append(("play",))
        if self.on_play:
            self.on_play()

    def pause(self):
        self.calls.append(("pause",))

    def stop(self):
        self.calls.append(("stop",))

    def fseek(self, delta, sleeptime):
        self.calls.append(("fseek", delta))

    def close(self):
        pass

    def progress(self):
        return 0.0, 200.0, 0.0

    def get_prop(self, name):
        return {"playlist-pos": self.slot}[name]


class Den(SwitchRoom):
    room_name = "Den"


class Move:
    """A rig on the output `old` ("" is the jack) with A playing, paused or not there, and two rooms to move to."""

    def __init__(self, tmp_path, monkeypatch, old="", a="playing"):
        monkeypatch.setenv("HOME", str(tmp_path))
        self.rig = Rig(tmp_path, tracks=5, start=False, make_jack=SwitchJack)
        self.app, self.ctl, self.clock, self.jack = self.rig.app, self.rig.ctl, self.rig.app.clock, self.rig.jack
        self.players = {"": self.jack, "Kitchen": SwitchRoom(), "Den": Den()}
        self.saved = []
        self.app._jack, self.app._sleep, self.app._save_speaker = self.jack, self.clock.sleep, self.saved.append
        self.app._make_room, self.app._rooms = self.players.get, {"Kitchen": "Kitchen", "Den": "Den"}
        self.old = self.players[old]
        if old:
            self.app._adapter, self.app._speaker_name = adapters.PlayerAdapter(self.old), old
            self.rig.recv("output", old)
        if a:
            self.rig.select(FIRST)
            self.sound(self.jack)
            assert self.ctl.state == "playing" and self.ctl.tape.date.isoformat() == FIRST
            self.rig.position(2, A_AT)
            if a == "paused":
                self.rig.press("play_pause")
                self.rig.pump()
        self.plays = 1 if a else 0

    def sound(self, player):
        """The jack's sound comes; a room has had its own since it was told to play."""
        if player is self.jack:
            self.jack.sound()
        self.rig.read()

    def choose_b(self):
        """B is chosen on the Dial; its play waits for ui-player."""
        if self.ctl.state != "dial":
            self.app.handle(self.rig.event("turn", "year", direction=1, steps=1))
        self.ctl.model.set_date(datetime.date.fromisoformat(SECOND))
        self.rig.press("select")
        self.plays += 1
        assert self.ctl.state == "travel" and self.ctl.loading.iso == SECOND

    def run_play(self):
        """ui-player runs what waits for it up to and including B's play, and ui-app reads nothing of it yet."""
        name = None
        while name != "play":
            item = self.app.work.get_nowait()
            name = item[0]
            self.app.execute(item)

    def ask(self, target):
        """The speaker list from the menu, and `target` picked on it; the switch waits for ui-player."""
        if self.ctl.state == "travel":
            self.app.handle(self.rig.event("turn", "year", direction=1, steps=1))
        self.rig.press("month")
        assert self.ctl.state == "menu"
        self.ctl._row_speaker(None, self.clock())
        self.ctl._speaker_switch(types.SimpleNamespace(text=target or "THIS BOX"))
        with self.app._ctl:
            self.app._dispatch()
        self.new = self.players[target]
        self.mark_new, self.mark_old = len(self.new.calls), len(self.old.calls)

    def to_new(self):
        return self.new.calls[self.mark_new:]

    def to_old(self):
        return self.old.calls[self.mark_old:]

    def wait(self, seconds):
        self.clock.advance(seconds)
        self.app.tick()
        self.rig.pump()

    def on_screen(self):
        """The date the screen has as the show that plays or is paused, else None."""
        return None if self.ctl.tape is None else self.ctl.tape.date.isoformat()

    def counted(self, switches=1):
        """Nothing is left under way, and each counted command was closed exactly once."""
        assert not any(self.ctl._pending.values()) and self.app._late is None
        assert self.rig.count("done", "play") == self.plays and self.rig.count("done", "switch") == switches

    def shows_b(self, output):
        """B is the show on the screen, from its first track, with the list and the badges of the output."""
        room = output != ""
        assert self.on_screen() == SECOND and self.ctl.loading is None and self.ctl.play_state == "play"
        t = self.ctl.tape
        assert (self.ctl.track, t.room, t.flac, len(t.titles)) == (0, output, room, 4 if room else 5)
        for seconds in (3, 31):  # the notice goes by, then the Dial, each on its own
            self.wait(seconds)
        assert self.ctl.state == "playing"
        view = self.app.renderer.requests()[-1].show
        day = datetime.date.fromisoformat(SECOND)
        assert (view.track, view.n, view.room, view.date) == ("Song 1", 1, output, (day.month, day.day, day.year))


def calls_to_start(player, show):
    """What a player gets for a show that starts at the beginning: nothing that says where another one was."""
    jump = [] if isinstance(player, SwitchJack) else [("jump_to", 0)]
    return [("insert_tape", show), *jump, ("play",)]


WAS = pytest.mark.parametrize("a", ("playing", "paused", None), ids=["A playing", "A paused", "no A"])


@WAS
@pytest.mark.parametrize("when", ("sound before the change", "sound after it"))
def test_r9_to_a_room_the_new_show_starts_at_its_first_track(tmp_path, monkeypatch, a, when):
    move = Move(tmp_path, monkeypatch, "", a)
    was = move.on_screen()
    move.choose_b()
    if when == "sound before the change":
        move.jack.instant = True  # it sounds on the jack while the switch already waits
        move.ask("Kitchen")
    else:
        move.run_play()
        move.ask("Kitchen")
    move.mark_new = len(move.new.calls)
    if when == "sound before the change":
        move.run_play()
        assert move.on_screen() == was and move.ctl.loading.iso == SECOND
    move.rig.pump()
    assert move.to_new() == calls_to_start(move.new, B_ID)
    move.shows_b("Kitchen")
    move.counted()


@WAS
@pytest.mark.parametrize("sound", ("at once", "later", "never"))
def test_r9_to_the_jack_the_new_show_starts_at_its_first_track(tmp_path, monkeypatch, a, sound):
    move = Move(tmp_path, monkeypatch, "Kitchen", a)
    was = move.on_screen()
    place = (move.ctl.track, move.ctl.tape.titles) if a else None
    move.choose_b()
    started = move.ctl.loading.started
    move.clock.advance(5)
    move.jack.instant = sound == "at once"
    move.ask("")  # asked while the room is still loading B
    move.rig.pump()
    assert move.to_new() == calls_to_start(move.new, B_ID)
    if sound == "at once":
        move.shows_b("")
        move.counted()
        return
    assert move.on_screen() == was and move.ctl.loading.iso == SECOND and move.ctl.speaker == "This box"
    assert move.ctl._pending["play"] == 1 and move.rig.count("playing") == (1 if a else 0)
    assert place == ((move.ctl.track, move.ctl.tape.titles) if a else None)  # the screen's list and track are A's
    if sound == "later":
        move.wait(3)
        move.sound(move.jack)
        move.shows_b("")
        move.counted()
        return
    move.wait(started + 59 - move.clock())
    assert move.ctl.loading is not None
    move.wait(2)  # 60 s after the load began, not after the change
    assert move.ctl.loading is None and move.ctl.state != "switching" and move.on_screen() == was
    assert move.to_new() == calls_to_start(move.new, B_ID) + [("stop",)]
    move.counted()


def b_fails(move):
    def tracks():
        raise ValueError("planted: a show that cannot be read")

    move.app._archive.tape_dates[SECOND][0].tracks = tracks
    move.run_play()
    move.rig.pump()
    assert move.ctl.state == "cantplay"


def b_is_stopped_before_it_runs(move):
    move.rig.press("stop")


@pytest.mark.parametrize("fate", (b_fails, b_is_stopped_before_it_runs))
@WAS
@pytest.mark.parametrize("old", ("", "Kitchen"), ids=["to a room", "to the jack"])
def test_r10_a_show_that_never_reached_the_player_leaves_the_earlier_one_to_move(tmp_path, monkeypatch, fate, a, old):
    move = Move(tmp_path, monkeypatch, old, a)
    move.choose_b()
    fate(move)
    move.ask("" if old else "Kitchen")
    move.rig.pump()
    # A Stop that came while B was on its way also stopped A, as it does without a switch
    plays = a == "playing" and fate is b_fails
    paused = a == "paused" and fate is b_fails
    if a is None:
        expected = []
    elif old:  # the jack
        expected = [("insert_tape", A_ID), ("_set_property", "playlist-pos", 2), ("seek", A_AT)]
        expected += [("play",)] if plays else []
    else:
        expected = [("insert_tape", A_ID), ("jump_to", 2)]
        expected += [("play",), ("fseek", A_AT)] if plays or paused else []
        expected += [("pause",)] if paused else []
    assert move.to_new() == expected
    assert move.on_screen() == (FIRST if a else None) and move.ctl.speaker == (move.new.room_name if old == "" else
                                                                              "This box")
    move.counted()


def stop_while_loading(move):
    def press(tape):
        if tape.identifier == B_ID:
            move.old.on_insert = None
            move.rig.press("stop")

    move.old.on_insert = press


@WAS
@pytest.mark.parametrize("old", ("", "Kitchen"), ids=["to a room", "to the jack"])
def test_r10_a_show_cancelled_after_it_reached_the_player_moves_silent_at_its_start(tmp_path, monkeypatch, a, old):
    move = Move(tmp_path, monkeypatch, old, a)
    move.choose_b()
    stop_while_loading(move)
    move.rig.pump()
    move.ask("" if old else "Kitchen")
    move.rig.pump()
    assert move.to_new() == ([("insert_tape", B_ID)] + ([] if old else [("jump_to", 0)]))
    assert move.on_screen() == (FIRST if a else None) and move.ctl.loading is None and move.ctl.track == (2 if a else 0)
    move.counted()


def test_r11_a_cancelled_load_still_held_when_the_switch_runs_is_only_closed(tmp_path, monkeypatch):
    move = Move(tmp_path, monkeypatch)
    move.choose_b()
    move.run_play()
    assert move.app._late is not None
    move.app.handle(move.rig.event("press", "stop"))  # the Stop waits ahead of the switch
    move.ask("Kitchen")
    move.rig.pump()
    assert move.to_new() == [("insert_tape", B_ID), ("jump_to", 0)] and move.on_screen() == FIRST
    move.counted()


@pytest.mark.parametrize("old", ("", "Kitchen"), ids=["to a room", "to the jack"])
def test_r11_a_show_replaced_while_the_switch_runs_is_never_shown(tmp_path, monkeypatch, old):
    move = Move(tmp_path, monkeypatch, old)
    move.choose_b()
    if not old:
        move.run_play()
    move.ask("" if old else "Kitchen")

    def replaced():
        move.app._cancelled += 1  # what a cancel or a newer play does, from ui-app's thread

    move.new.on_play = replaced
    move.rig.pump()
    assert move.on_screen() == FIRST and move.rig.count("playing") == 1  # A's own, at the start
    move.counted()


def test_r11_two_switches_in_a_row_each_start_the_new_show_at_its_first_track(tmp_path, monkeypatch):
    move = Move(tmp_path, monkeypatch, "Kitchen")
    move.choose_b()
    move.ask("")
    move.rig.pump()  # silent on the jack
    move.wait(3)
    move.ask("Den")
    move.rig.pump()
    assert move.to_new() == calls_to_start(move.new, B_ID)
    move.shows_b("Den")
    move.counted(switches=2)
    assert move.saved == ["", "Den"]


def test_r11_a_report_that_left_before_the_switch_was_asked_for_brings_the_new_list_along(tmp_path, monkeypatch):
    move = Move(tmp_path, monkeypatch)
    move.jack.instant = True
    move.choose_b()
    move.run_play()  # B sounds and says so; ui-app has not read it yet
    assert move.on_screen() == FIRST
    move.ask("Kitchen")
    move.rig.pump()
    assert move.on_screen() == SECOND and move.ctl.track == 0 and move.ctl.tape.room == "Kitchen"
    assert len(move.ctl.tape.titles) == 4
    move.counted()


def test_r11_the_earlier_show_is_not_given_the_new_show_s_saved_badge(tmp_path, monkeypatch):
    monkeypatch.setattr(th_app.favorites, "from_card", lambda tape, sonos: tape.identifier == B_ID)
    move = Move(tmp_path, monkeypatch, "Kitchen")
    move.choose_b()
    move.ask("")
    move.rig.pump()
    assert move.on_screen() == FIRST and not move.ctl.tape.saved
    move.sound(move.jack)
    assert move.on_screen() == SECOND and move.ctl.tape.saved


@pytest.mark.parametrize("control, then", [("stop", "nothing"), ("play_pause", "play"), ("play_pause", "nothing")],
                         ids=["stop", "pause then play", "pause"])
def test_r11_after_a_speaker_change_stop_cancels_a_silent_load_and_play_pause_sends_nothing(tmp_path, monkeypatch,
                                                                                            control, then):
    move = Move(tmp_path, monkeypatch, "Kitchen")
    move.choose_b()
    move.ask("")
    move.rig.pump()
    move.wait(3)  # the notice goes by
    assert move.ctl.state == "dial" and move.app._late is not None
    mark = len(move.jack.calls)
    move.rig.press(control)
    move.rig.pump()
    assert move.on_screen() == FIRST and move.rig.count("playing") == 1  # only A's, at the start
    if control == "stop":
        assert ("stop",) in move.jack.calls[mark:] and move.app._late is None
        assert move.ctl.play_state == "stop" and move.ctl.loading is None
        move.sound(move.jack)
        assert move.on_screen() == FIRST and move.rig.count("playing") == 1
    else:
        if then == "play":
            move.rig.press("play_pause")
            move.rig.pump()
        assert move.jack.calls[mark:] == [] and move.ctl.loading.iso == SECOND
        if then == "play":
            move.sound(move.jack)
            assert move.on_screen() == SECOND and move.ctl.play_state == "play" and move.ctl.loading is None
        else:
            move.wait(60)
            assert move.on_screen() == FIRST and move.ctl.play_state == "stop" and move.ctl.loading is None
            move.sound(move.jack)
            assert move.on_screen() == FIRST and move.rig.count("playing") == 1
    move.counted()


CHANGES = pytest.mark.parametrize("old, target", [("", "Kitchen"), ("Kitchen", ""), ("Kitchen", "Den")],
                                  ids=["jack to room", "room to jack", "room to room"])


@WAS
@CHANGES
def test_r12_a_change_that_fails_starts_the_new_show_again_where_it_was_loading(tmp_path, monkeypatch, a, old, target):
    move = Move(tmp_path, monkeypatch, old, a)
    was = move.on_screen()
    move.players[target].broken.add(B_ID)
    move.choose_b()
    if not old:
        move.run_play()
    move.ask(target)
    move.rig.pump()
    used = old or "This box"
    assert move.saved == [] and move.ctl.speaker == used and move.app._adapter.player is move.old
    assert move.rig.count("switched", False) == 1 and move.ctl.state == "notice"
    calls = move.to_old()
    if old:  # a room: B was still on its way when the change was asked for, so its own play came first
        assert calls == calls_to_start(move.old, B_ID)[:1] + [("play",), ("stop",), ("jump_to", 0), ("play",)]
    else:
        assert calls == [("stop",), ("play",)]
        assert move.on_screen() == was and move.ctl.loading.iso == SECOND  # silent on the jack again
        move.sound(move.jack)
    assert move.on_screen() == SECOND and move.ctl.tape.room == old and move.ctl.track == 0
    move.counted()


@pytest.mark.parametrize("old, target", [("", "Kitchen"), ("Kitchen", "")], ids=["jack to room", "room to jack"])
def test_r12_a_change_that_fails_without_the_new_show_in_the_player_leaves_the_earlier_one(tmp_path, monkeypatch, old,
                                                                                          target):
    move = Move(tmp_path, monkeypatch, old)
    move.players[target].broken.add(A_ID)
    move.choose_b()
    b_fails(move)
    move.ask(target)
    move.rig.pump()
    if old:
        expected = [("stop",), ("jump_to", 2), ("play",), ("fseek", A_AT)]
    else:
        expected = [("stop",), ("_set_property", "playlist-pos", 2), ("seek", A_AT), ("play",)]
    assert move.to_old() == expected and move.saved == [] and move.on_screen() == FIRST
    move.counted()


@pytest.mark.parametrize("a", ("playing", None), ids=["A playing", "no A"])
@CHANGES
def test_r12_a_new_player_that_cannot_be_made_closes_each_count_once(tmp_path, monkeypatch, a, old, target):
    move = Move(tmp_path, monkeypatch, old, a)
    was = move.on_screen()

    def unmade(_target):
        raise OSError("planted: no such player")

    move.app._output = unmade  # the change raises before anything is loaded
    move.choose_b()
    if not old:
        move.run_play()
    move.ask(target)
    move.rig.pump()
    assert move.saved == [] and move.app._adapter.player is move.old and move.rig.count("switched", False) == 1
    if not old:  # silent on the jack again
        assert move.on_screen() == was and move.ctl.loading.iso == SECOND
        move.sound(move.jack)
    assert move.on_screen() == SECOND and move.ctl.track == 0 and move.ctl.tape.room == old
    move.counted()


# --- the docs ---------------------------------------------------------------------------------------------

RULINGS = ["GZ-D-069", "GZ-D-070", "GZ-D-071", "GZ-D-072"]
WORDS = {2: "two"}  # the docs write the number of pools as a word where no code is quoted


def doc(name):
    """A doc as one line."""
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def sizes_in_mib():
    return {name: size // (1024 * 1024) for name, size in th_app.STREAM_LIMITS}


def newest_entry():
    log = (ROOT / "agents/IMPLEMENTATION.md").read_text(encoding="utf-8").split("\n## Change log\n")[1]
    return " ".join(log.split("\n### ")[1].split())


@pytest.mark.parametrize("ruling", RULINGS)
def test_r13_each_ruling_stands_in_the_ui_decisions_and_the_architecture(ruling):
    text = (ROOT / "docs/UI.md").read_text(encoding="utf-8")
    decided = text.split("\n### What was decided\n")[1].split("\n## ")[0]
    assert decided.count(f"\n- **{ruling}.** ") == 1
    assert ruling in doc("docs/ARCHITECTURE.md")


def test_r13_the_change_log_and_the_code_map_tell_of_the_build():
    entry = newest_entry()
    assert entry.startswith("2026-12-26 box-memory ") and "GZ-D-069 to GZ-D-072" in entry
    listed = (ROOT / "docs/CODEMAP.md").read_text(encoding="utf-8")
    for name in ("memory.py", "test_box_memory.py"):
        assert listed.count(f"\n- `{name}`: ") == 1, name


def test_r13_no_doc_names_the_environment_setting():
    files = [p for p in (ROOT / "docs").rglob("*") if p.is_file()] + [ROOT / "agents/IMPLEMENTATION.md"]
    assert [p.name for p in files if b"MALLOC_ARENA_MAX" in p.read_bytes()] == []


def test_r13_the_docs_give_the_number_of_pools_and_the_cache_sizes_the_code_has():
    built, about, entry = doc("docs/ARCHITECTURE.md"), doc("docs/UI.md"), newest_entry()
    pools = WORDS[memory.POOLS]
    assert f"`mallopt(M_ARENA_MAX, {memory.POOLS})`" in built
    assert f"pools are limited to {pools}" in about and f"pools to {pools}" in entry
    assert f"pools to {pools}" in doc("docs/CODEMAP.md")
    for name, mib in sizes_in_mib().items():
        assert f"`{name}` to {mib} MiB" in built, name
    ahead, back = sizes_in_mib().values()
    for text in (about, entry):
        assert f"{ahead} MiB ahead and {back}" in text and f"{back} MiB behind" in text


def test_r13_the_log_lines_are_quoted_as_they_are_logged(monkeypatch, caplog):
    built = doc("docs/ARCHITECTURE.md")

    class Refusing:
        def _set_property(self, name, value):
            raise AttributeError("planted")

    th_app.limit_stream(Refusing())
    (first, _), _ = th_app.STREAM_LIMITS
    assert f"`{warnings(caplog)[0].replace(first, '<name>').replace('AttributeError', '<error type>')}`" in built

    def said_with(mallopt, setting=""):
        monkeypatch.setenv("MALLOC_ARENA_MAX", setting)
        library = types.SimpleNamespace() if mallopt is None else types.SimpleNamespace(mallopt=mallopt)
        monkeypatch.setattr(memory, "ctypes", types.SimpleNamespace(CDLL=lambda name: library))
        return memory.limit_pools()

    def raises(param, value):
        raise OSError("planted")

    texts = [said_with(lambda *a: 1), said_with(lambda *a: 1, "4"), said_with(None), said_with(lambda *a: 0),
             said_with(raises).replace("OSError", "<exception type>")]
    assert len(set(texts)) == 5
    for text in texts:
        assert f"`{text}`" in built, text
    assert "`memory pools: <text>`" in built
