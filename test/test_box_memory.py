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
    late.hold("ffwd")
    late.advance(1)
    assert jack.named("fseek")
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
