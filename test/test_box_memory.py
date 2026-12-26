"""Tests of the box's use of memory and of how a show starts on it.

A test is named `test_r<n>_...`. What the program does as it starts is seen in a fresh interpreter only, because a
module once loaded stays; those starts are made once, side by side, and shared.
"""
import ast
import json
import logging
import subprocess
import sys
import types
from pathlib import Path

import pytest

from timemachine import config  # noqa: F401  (config before utils)
from timemachine import GD, memory, sonos
from timemachine.ui import adapters
from timemachine.ui import app as th_app

from .test_paper_release import PlaceJack
from .test_show_end import FIRST, SECOND, Rig, Room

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
