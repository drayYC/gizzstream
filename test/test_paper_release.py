"""Tests of the release of the paper look.

A test is named `test_r<n>_...`. The clock is made up. What an import or a font does at the start of the program is
seen in a fresh interpreter only, because a module once loaded stays; those starts are shared.
"""
import dataclasses
import datetime
import json
import logging
import re
import subprocess
import sys
import threading
import types
from html.parser import HTMLParser

import pytest

from timemachine import GD, sonos
from timemachine.ui import adapters, anim, paper, scenes, states
from timemachine.ui import app as app_mod
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Landing, RandomTrip, Spin, Static, Travel
from timemachine.ui.papermoon import core, letters, looks, motion
from timemachine.wifi.web import layout

from .test_paper_engine import (ROOT, START_PROBE, FakeRestart, MainRun, loaded_with_log, look_tool,  # noqa: F401
                                no_ui_thread_left, process_state, ui_json)
from .test_paper_stage import FAR, asked, look, on, playing_desk, same, trip_of, unslept  # noqa: F401
from .test_show_end import FIRST, SECOND, GdJack, Rig, Room, open_menu, slow_rig
from .test_this_day import rig_playing, to_dial_running
from .test_wifi_web import NETWORKS, ask, bound, served  # noqa: F401
from .ui_fakes import MENU_TWO, AppClock, MenuRig
from .wifi_fakes import FakeMachine

REFUSED = "paper: cannot start, today's look instead: "
PICTURE_BYTES = 160 * 128 * 2


def fresh(code, home, timeout=60):
    """A fresh interpreter that runs `code` with the stand-ins for the Pi's libraries, not yet waited for."""
    env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.Popen([sys.executable, "-c", "from test import conftest\n" + code], cwd=ROOT, env=env,
                            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finished(process):
    try:
        out, err = process.communicate(timeout=60)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    assert process.returncode == 0, err[-1500:]
    return [json.loads(line) for line in out.splitlines()], err


# --- which look a file gives ----------------------------------------------------------------------------

WRONG_LOOK = "ui.json: look is not \"paper\" or \"now\"; using the paper look"
UNREADABLE = "ui.json could not be read (%s); using the defaults"
NOT_AN_OBJECT = "ui.json is not a JSON object; using the defaults"
# The states that are no JSON object: state -> (what is written, the one line that is logged)
NO_OBJECT = {
    "no file": (None, "No ui.json; using the defaults"),
    "a folder": (None, UNREADABLE % "IsADirectoryError"),
    "not json": ("{not json", UNREADABLE % "JSONDecodeError"),
    "a list": ("[1]", NOT_AN_OBJECT),
    "null": ("null", NOT_AN_OBJECT),
    "the word alone": ('"now"', NOT_AN_OBJECT),
    "empty": ("", UNREADABLE % "JSONDecodeError"),  # what a cut of the power can leave
    # saved by an editor in another character set: not even its "now" can be trusted
    "not utf-8": (b'{"look": "now", "note": "caf\xe9"}', UNREADABLE % "UnicodeDecodeError"),
}
# The states that are one: state -> (the object, the look, the lines that are logged)
OBJECTS = {
    "no key": ({}, "paper", []),
    "paper": ({"look": "paper"}, "paper", []),
    "now": ({"look": "now"}, "now", []),
    "Now": ({"look": "Now", "paper_fps": 12}, "paper", [WRONG_LOOK]),
    "now and a space": ({"look": "now "}, "paper", [WRONG_LOOK]),
    "a number": ({"look": 5, "paper_fps": 30}, "paper", [WRONG_LOOK]),
    "look null": ({"look": None}, "paper", [WRONG_LOOK]),
    "true": ({"look": True}, "paper", [WRONG_LOOK]),
    "a list in it": ({"look": ["now"]}, "paper", [WRONG_LOOK]),
    "a word": ({"look": "Zanzibar"}, "paper", [WRONG_LOOK]),
}


def no_object_file(tmp_path, state):
    """The path of a ui.json as NO_OBJECT has it; nothing is there for no file and for the folder."""
    content = NO_OBJECT[state][0]
    path = ui_json(tmp_path)
    if content is not None:
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
    return path


@pytest.mark.parametrize("state", NO_OBJECT)
def test_r1_a_file_that_is_missing_or_no_object_gives_paper(tmp_path, caplog, state):
    line = NO_OBJECT[state][1]
    path = no_object_file(tmp_path, state)
    if state == "a folder":
        path.mkdir()
    loaded, logged = loaded_with_log(path, caplog)
    assert loaded.look == "paper" and logged == [line]


@pytest.mark.parametrize("state", OBJECTS)
def test_r1_the_look_is_now_for_that_exact_text_only(tmp_path, caplog, state):
    data, look, lines = OBJECTS[state]
    loaded, logged = loaded_with_log(ui_json(tmp_path, data), caplog)
    assert loaded.look == look and logged == lines  # the lines are fixed texts: the value is in none
    assert ui_settings.Settings().look == "now"  # the class is not the file


@pytest.mark.parametrize("state", OBJECTS)
def test_r2_a_save_leaves_the_look_lines_as_they_are_on_disk(tmp_path, state):
    path = ui_json(tmp_path, OBJECTS[state][0])
    before = {key: value for key, value in json.loads(path.read_text()).items() if key in ui_settings.LOOK_KEYS}
    loaded = ui_settings.load(path)
    loaded.visuals = False
    assert ui_settings.save(loaded, path)
    after = json.loads(path.read_text())
    assert after["visuals"] is False
    assert {key: value for key, value in after.items() if key in ui_settings.LOOK_KEYS} == before


@pytest.mark.parametrize("state", [state for state in NO_OBJECT if state != "a folder"])
def test_r2_a_save_with_no_object_on_disk_writes_no_look_line(tmp_path, state):
    path = no_object_file(tmp_path, state)
    loaded = ui_settings.load(path)
    assert ui_settings.save(loaded, path)
    assert not set(ui_settings.LOOK_KEYS) & set(json.loads(path.read_text()))


def test_r3_a_file_with_now_is_todays_look_in_full(starts):
    (_, seen), err, untouched = starts["now"]
    assert seen == {"renderer": "Renderer", "rate": 17, "trials": 0, "menu": ["menu", 15],
                    "todays": [True, True, True, True], "paper": []}
    assert "ui.json" not in err and untouched


def test_r4_a_file_from_before_the_paper_look_comes_up_in_paper(starts, tmp_path, caplog):
    (_, seen), err, untouched = starts["old"]
    assert seen["renderer"] == "PaperRenderer" and seen["rate"] == 30 and seen["trials"] == 1
    assert seen["menu"] == ["menu", 10] and seen["todays"] == [False, False, False, False]
    assert "ui.json" not in err and REFUSED not in err and untouched
    loaded, logged = loaded_with_log(ui_json(tmp_path, OLD_FILE), caplog)
    assert (loaded.look, loaded.fps_cap, loaded.paper_fps, logged) == ("paper", 20, 30, [])
    assert loaded.bands == {"GratefulDead": {"scenes": list(scenes.SCENES)[:2]}}


def test_r4_a_file_from_before_the_paper_look_gets_the_paper_dial_onto_the_panel(starts):
    (shown, _), err, untouched = starts["old dial"]
    assert shown == [["timemachine.ui.paper", "Dial"]]
    assert "the renderer failed" not in err and "Traceback" not in err and untouched


# --- tools/ui_look.py ------------------------------------------------------------------------------------


def with_look(look, **more):
    """A file with `look` between two other keys, so that its place is seen."""
    return {"visuals": False, "look": look, **more, "brightness": 0.5}


# state -> (the file, or None for none; the look a box in that state shows)
TOOL_STATES = {
    "no file": (None, "paper"),
    "empty": ({}, "paper"),
    "empty, a rate": ({"paper_fps": 12}, "paper"),
    "no look": ({"visuals": False, "brightness": 0.5}, "paper"),
    "paper": (with_look("paper"), "paper"),
    "paper, a rate": (with_look("paper", paper_fps=12), "paper"),
    "now": (with_look("now"), "now"),
    "now, a rate": (with_look("now", paper_fps=12), "now"),
    "Now": (with_look("Now"), "paper"),
    "Now, a rate": (with_look("Now", paper_fps=12), "paper"),
}
TOOL_CALLS = {"now": ["now"], "paper": ["paper"], "paper --fps": ["paper", "--fps", "24"]}


def after_call(data, call):
    """What the file holds after the call, or None for no file."""
    left = dict(data or {})
    if call == "now":
        left["look"] = "now"  # in its old place, else last
        left.pop("paper_fps", None)
        return left
    left.pop("look", None)
    if call == "paper --fps":
        left["paper_fps"] = 24
    return None if data is None and not left else left


@pytest.mark.parametrize("call", TOOL_CALLS)
@pytest.mark.parametrize("state", TOOL_STATES)
def test_r5_each_call_writes_prints_and_loads_the_same_look(tmp_path, look_tool, capsys, state, call):
    data, old = TOOL_STATES[state]
    path = ui_json(tmp_path, data)
    run = FakeRestart()
    new = TOOL_CALLS[call][0]
    assert look_tool.main(TOOL_CALLS[call], run=run) == 0
    assert capsys.readouterr().out == f"look: {old} -> {new}\nrestarted\n"
    assert run.calls == [look_tool.RESTART]
    left = after_call(data, call)
    if left is None:
        assert not path.exists()
    else:
        assert list(json.loads(path.read_text()).items()) == list(left.items())
    assert ui_settings.load(path).look == new


# Values of `look` that an owner could take for "now" or that are no text at all
ODD_VALUES = [state for state, (data, _, lines) in OBJECTS.items() if lines]


@pytest.mark.parametrize("state", ODD_VALUES)
def test_r5_the_look_printed_as_old_is_the_one_load_gave(tmp_path, look_tool, capsys, caplog, state):
    path = ui_json(tmp_path, OBJECTS[state][0])
    before = ui_settings.load(path).look
    assert look_tool.main(["now", "--no-restart"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == f"look: {before} -> now"
    loaded, logged = loaded_with_log(path, caplog)
    assert loaded.look == "now" and logged == []  # the odd value is gone, and its warning with it


@pytest.mark.parametrize("state", TOOL_STATES)
def test_r5_there_and_back_loads_as_at_first(tmp_path, look_tool, state):
    data, old = TOOL_STATES[state]
    path = ui_json(tmp_path, data)
    first = ui_settings.load(path)
    for look in ("now" if old == "paper" else "paper", old):
        assert look_tool.main([look, "--no-restart"]) == 0
        assert ui_settings.load(path).look == look
    # the way over `now` takes the rate out
    assert ui_settings.load(path) == dataclasses.replace(first, paper_fps=ui_settings.MAX_PAPER_FPS)


@pytest.mark.parametrize("call", TOOL_CALLS)
def test_r5_a_linked_file_is_written_through_the_link(tmp_path, look_tool, capsys, call):
    data = with_look("Now", paper_fps=12)
    real = tmp_path / "mine.json"
    real.write_text(json.dumps(data))
    path = ui_json(tmp_path)
    path.symlink_to(real)
    new = TOOL_CALLS[call][0]
    assert look_tool.main(TOOL_CALLS[call] + ["--no-restart"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == f"look: paper -> {new}"
    assert path.is_symlink() and path.resolve() == real.resolve()
    assert list(json.loads(real.read_text()).items()) == list(after_call(data, call).items())
    assert ui_settings.load(path).look == new


@pytest.mark.parametrize("call", TOOL_CALLS)
def test_r5_a_broken_file_stays_and_no_look_is_printed(tmp_path, look_tool, capsys, call):
    path = ui_json(tmp_path, '{"look": "now",')
    run = FakeRestart()
    assert look_tool.main(TOOL_CALLS[call], run=run) == 2
    out, err = capsys.readouterr()
    assert out == "" and err == "ui.json is not JSON; nothing was changed\n" and run.calls == []
    assert path.read_text() == '{"look": "now",'
    assert ui_settings.load(path).look == "paper"


# --- the trial: its place in the start ------------------------------------------------------------------


# Notes the steps of a real `app.main` in the order they begin, then lets START_PROBE run it.
ORDER = """
import sys
from test import test_ui_app as ui_app
from timemachine.ui import app, display, paper, push

order = []


def noted(owner, name, word):
    real = getattr(owner, name)

    def step(*args, **kwargs):
        order.append(word)
        return real(*args, **kwargs)

    setattr(owner, name, step)


noted(ui_app.SavedBoard, "__init__", "board")
noted(push, "prepare", "prepare")
noted(paper, "trial", "trial")
noted(display.Display, "__init__", "display")
noted(push.PaperRenderer, "__init__", "renderer")
noted(app.App, "__init__", "app")
"""

# The faults that only a fresh interpreter shows: kind -> (what breaks it, the kind of error that is logged)
FAULTS = {
    "import": ("import sys\nsys.modules['timemachine.ui.paper_art'] = None\n", "ModuleNotFoundError"),
    "font": ("from timemachine.ui.papermoon import core\ncore.FONTS = '/nonexistent'\n", "OSError"),
    "drawing": ("from timemachine.ui.papermoon import motion\n"
                "def broken(*args):\n    raise ValueError('/home/pi/secret')\n"
                "motion.Dialer.frame = broken\n", "ValueError"),
    # what a box short of memory gives: no error of the drawing code's own
    "packing": ("from timemachine.ui.papermoon import core\n"
                "def broken(*args):\n    raise MemoryError('/home/pi/secret')\n"
                "core.to565 = broken\n", "MemoryError"),
}


# Keeps the App that a real `app.main` makes, and notes a call of the trial, without loading anything of its own
KEPT = """
from test import test_ui_app as ui_app
from timemachine.ui import app

kept, asked = [], []
real_init, real_trial = app.App.__init__, app._paper_starts
app.App.__init__ = lambda self, *args, **kwargs: kept.append(self) or real_init(self, *args, **kwargs)
app._paper_starts = lambda settings: asked.append(True) or real_trial(settings)
"""

# Then takes what the loader posted, presses Month and says what stands there
MENU = """
from timemachine.ui.input import InputEvent

running, = kept
controller = running.controller
running.tick()  # what the loader posted: the address, the archive
ui_app.open_dial(running)  # with no saved date, so it does not wait for the player's thread, which never started
running.inbox.put(("favorites", ()))  # a box with favorites, so the menu has its row
running.tick()
running.handle(InputEvent("press", "month", running.clock(), controller.screen))
print(json.dumps(dict(
    renderer=seen["renderer"], rate=running.renderer._fps_cap, trials=len(asked),
    menu=[controller.state, len(controller._level_rows("menu"))],
    todays=[controller.art_for is None, controller.pre_for is not None, controller.warm_for is not None,
            running._front is None],
    paper=sorted(n for n in sys.modules
                 if n == "timemachine.ui.push" or n.startswith(("timemachine.ui.paper", "timemachine.ui.papermoon"))),
)))
"""

# Looks at the first Dial while the program is still up: `main` stops the renderer last, so the Dial is asked for
# there, and what the renderer reports as on the panel is waited for
FIRST_SHOWN = """
import json
import threading
from timemachine.ui import push

real_stop = push.PaperRenderer.stop


def stop(renderer, *args):
    running, = kept
    shown, there = [], threading.Event()
    report = running.on_shown

    def on_shown(request):
        report(request)
        if request.name == "Dial":
            shown.append([type(request).__module__, request.name])
            there.set()

    running.on_shown = on_shown
    running.tick()  # what the loader posted
    ui_app.open_dial(running)
    running.tick()
    there.wait(10)
    print(json.dumps(shown[:1]))
    return real_stop(renderer, *args)


push.PaperRenderer.stop = stop
"""

# A start whose trial failed, then used as a box is. `main` stops today's renderer last, so all of it happens there,
# with the renderer still up. The player's and the menu's threads never started: what they would run is run here.
CARRIED_ON = """
import datetime
import json
import os
import threading
from timemachine.ui import render
from timemachine.ui.input import InputEvent

real_stop = render.Renderer.stop


def stop(renderer, *args):
    running, = kept
    controller = running.controller
    shown, there = [], threading.Event()
    report = running.on_shown

    def on_shown(request):
        report(request)
        if request.name == "Dial":
            shown.append([type(request).__module__, request.name])
            there.set()

    def act(kind, control, **more):
        running.handle(InputEvent(kind, control, running.clock(), controller.screen, **more))

    def choose(row):
        for _ in range(20):  # the knob steps over muted rows, so turns are not counted; bounded, to fail and not hang
            if controller.menus.at("menu") < row:
                act("turn", "month", direction=1, steps=1)
        assert controller.menus.at("menu") == row
        act("press", "select")

    def read(*path):
        with open(os.path.join(os.path.expanduser("~"), ".gizzstream", *path)) as f:
            return f.read()

    running.on_shown = on_shown
    running.tick()  # what the loader posted
    ui_app.open_dial(running)
    running.inbox.put(("favorites", ()))  # a box with favorites, so the menu has its row
    running.tick()
    there.wait(10)
    running.tick()  # the healthy mark is asked for once a Dial is on the panel
    for item in [item for item in running.work.queue if item == ("health",)]:
        running.execute(item)
    seen_then = dict(dial=shown[:1], rate=renderer._fps_cap, trials=len(asked), file_before=read("ui.json"),
                     todays=[controller.art_for is None, controller.pre_for is not None, running._front is None])

    act("press", "month")
    menu = [controller.state, len(controller._level_rows("menu"))]
    choose(7)  # VISUALS
    for item in [item for item in running.menu_work.queue if item[0] == "visuals"]:
        running.execute(item)
    choose(14)  # BACK
    controller.model.set_date(datetime.date(1971, 6, 1))
    act("turn", "year", direction=1, steps=1)
    dialled = [controller.state, controller.model.fmtdate()]
    act("press", "select")
    print(json.dumps(dict(seen_then, menu=menu, dialled=dialled, selected=controller.state,
                          file_after=read("ui.json"), healthy=read("healthy"))))
    return real_stop(renderer, *args)


render.Renderer.stop = stop
"""

NOW_FILE = '{"look": "now",\n "fps_cap": 17}'
PAPER_FILE = '{"look": "paper",\n "fps_cap": 17}'
# A file of a box from before the paper look: no `look`, today's scene names and today's frame rate
OLD_FILE = json.dumps({"fps_cap": 20, "bands": {"GratefulDead": {"scenes": list(scenes.SCENES)[:2]}}})
# What is on disk when a trial fails: with the look written out, and without it
FAULT_FILES = {"import": PAPER_FILE, "font": OLD_FILE, "drawing": PAPER_FILE, "packing": OLD_FILE}


@pytest.fixture(scope="module")
def starts(tmp_path_factory):
    """Real starts of the program side by side: a good one with `"look": "paper"` on disk, one per fault (used on as a
    box is), one with `"look": "now"` and two with a file from before the paper look. Then one more where a start had
    failed, with the fault gone."""
    codes = {"good": (ORDER + START_PROBE + "print(json.dumps(order))\n", PAPER_FILE)}
    codes.update({name: (fault + KEPT + CARRIED_ON + START_PROBE, FAULT_FILES[name])
                  for name, (fault, _) in FAULTS.items()})
    codes.update({name: (KEPT + START_PROBE + MENU, text) for name, text in (("now", NOW_FILE), ("old", OLD_FILE))})
    codes["old dial"] = KEPT + FIRST_SHOWN + START_PROBE, OLD_FILE
    started, seen = {}, {}
    for name, (code, text) in codes.items():
        home = tmp_path_factory.mktemp(name)
        path = ui_json(home, text)
        started[name] = fresh(code, home), path, path.read_bytes()
    for name, (process, path, before) in started.items():
        lines, err = finished(process)
        seen[name] = lines, err, path.read_bytes() == before
    # the home whose file has no `look` line and has since been saved from the menu
    _, path, _ = started["font"]
    lines, err = finished(fresh(START_PROBE, path.parent.parent))
    seen["second"] = lines, err, None
    return seen


def test_r6_the_trial_comes_after_the_board_and_before_the_display(starts):
    (result, order), err, _ = starts["good"]
    assert order == ["board", "prepare", "trial", "display", "renderer", "app"]
    assert result["renderer"] == "PaperRenderer" and result["loaded"] and REFUSED not in err


@pytest.mark.parametrize("fault", FAULTS)
def test_r7_a_trial_that_fails_in_any_way_gives_todays_look(starts, fault):
    (_, result), err, _ = starts[fault]
    line, = [line for line in err.splitlines() if "paper:" in line]  # after the time and the logger's name
    assert line.endswith(" ERROR: timemachine.ui.app " + REFUSED + FAULTS[fault][1])
    assert "Traceback" not in err and "nonexistent" not in err and "secret" not in err
    assert result["renderer"] == "Renderer" and result["loaded"] and result["threads"] == ["ui-renderer"]
    assert result["interval"] == result["interval_at_start"] == pytest.approx(0.005)
    assert result["frozen"] == 0 and result["frozen_on"] == []


@pytest.mark.parametrize("fault", FAULTS)
def test_r7_after_a_failed_trial_the_box_is_todays_to_its_controls(starts, fault):
    (box, _), _, _ = starts[fault]
    on_disk = json.loads(FAULT_FILES[fault])
    assert box["dial"] == [["timemachine.ui.anim", "Dial"]]  # on the panel
    assert box["todays"] == [True, True, True] and box["trials"] == 1 and box["rate"] == on_disk["fps_cap"]
    assert box["menu"] == ["menu", 15]
    assert box["dialled"] == ["dial", "1972-05-08"] and box["selected"] == "travel"
    assert re.fullmatch("[0-9a-f]{40}|unknown", box["healthy"])
    assert box["file_before"] == FAULT_FILES[fault]
    # the save from the menu keeps the look line as it was, or keeps it out
    assert json.loads(box["file_after"]) == {**on_disk, "visuals": False}


def test_r7_the_next_start_without_the_fault_is_paper_again(starts):
    (result,), err, _ = starts["second"]
    assert result["renderer"] == "PaperRenderer" and result["loaded"] and REFUSED not in err


# --- the trial: what it draws and leaves -----------------------------------------------------------------


def test_r6_the_trial_gives_the_bytes_of_its_dial_and_starts_nothing(monkeypatch):
    drawn = []
    real = paper._new_dialer
    monkeypatch.setattr(paper, "_new_dialer", lambda *args: drawn.append(args) or real(*args))
    monkeypatch.setattr(paper.Job, "__init__", lambda *args: pytest.fail("a job"))
    monkeypatch.setattr(threading.Thread, "start", lambda thread: pytest.fail("a thread"))
    bytes_ = paper.trial()
    (view, days, counts), = drawn
    assert view.band == "Grateful Dead" and view.date == (5, 8, 1977) and view.date[1] in days
    assert len(bytes_) == PICTURE_BYTES
    assert bytes_ == core.to565(real(view, days, counts).frame(0.0)).astype(">u2").tobytes()


FIRST_DIAL = """
import json
import sys
from timemachine.ui import app, settings

assert app._paper_starts(settings.Settings(look="paper"))
from PIL import ImageFont
from test.test_paper_stage import Box
from test.test_ui_app import fl_adapters

box = Box()
before = set(sys.modules)
box.app.controller.on_ip("10.0.0.2")
box.run(1.0)  # the message of the start: it has fonts of its own
opened, real = [], ImageFont.truetype
ImageFont.truetype = lambda *args, **kwargs: opened.append(args) or real(*args, **kwargs)
box.app.controller.on_loaded(fl_adapters.DateModel(box.app._snap))
box.run(1.0)
print(json.dumps([box.shown[-1].name, len(opened), sorted(set(sys.modules) - before)]))
"""


def test_r6_after_the_trial_the_first_dial_loads_nothing_more(tmp_path):
    (seen,), _ = finished(fresh(FIRST_DIAL, tmp_path))
    assert seen == ["Dial", 0, []]


# --- the trial: a fault in drawing or packing -------------------------------------------------------------


def broken(*args, **kwargs):
    raise ValueError("/home/pi/secret")


@pytest.mark.parametrize("owner, name", ((motion.Dialer, "frame"), (core, "to565")), ids=("drawing", "packing"))
def test_r7_a_dial_that_cannot_be_drawn_or_packed_gives_todays_look(monkeypatch, tmp_path, caplog, process_state,
                                                                     owner, name):
    path = ui_json(tmp_path, '{"look": "paper",\n "fps_cap": 17}')
    on_disk = path.read_bytes()
    settings = ui_settings.load(path)
    monkeypatch.setattr(owner, name, broken)
    sys.setswitchinterval(0.005)
    caplog.clear()
    assert app_mod._paper_starts(settings) is False
    assert [(r.getMessage(), r.levelno, r.exc_info) for r in caplog.records] == [
        (REFUSED + "ValueError", logging.ERROR, None)]
    assert settings.look == "now" and sys.getswitchinterval() == pytest.approx(0.005)
    assert path.read_bytes() == on_disk
    ui_settings.save(settings, path)
    assert json.loads(path.read_text())["look"] == "paper"  # the next start tries again

    run = MainRun(monkeypatch, tmp_path, ui_settings.Settings(look="paper", fps_cap=17, paper_fps=24))
    assert run.made["Renderer"][0][2] == 17 and "PaperRenderer" not in run.made


# --- the trial: its cost --------------------------------------------------------------------------------


COST = """
import json
import time
from timemachine.ui import app, display, render, settings  # what `main` has loaded before the trial

since = time.perf_counter()
started = app._paper_starts(settings.Settings(look="paper"))
print(json.dumps([started, time.perf_counter() - since]))
"""


def test_r8_the_trial_adds_at_most_half_a_second(tmp_path):
    took = []
    for _ in range(3):  # one after the other: side by side they would time each other
        ((started, seconds),), _ = finished(fresh(COST, tmp_path))
        assert started
        took.append(seconds)
    assert min(took) <= 0.5, took


# --- a slow show: 60 s -----------------------------------------------------------------------------------

LOOKS = pytest.mark.parametrize("in_paper", (False, True), ids=("now", "paper"))
OTHER = "1969-03-12"  # a date of the rig with one tape


def screen_on(in_paper, playing=False):
    """A controller on the Dial at the date with two tapes, or on Playing its first tape."""
    rig = MenuRig({"paper": in_paper}).dial()
    rig.go_to(MENU_TWO)
    if playing:
        rig.start_show(MENU_TWO)
    rig.commands()
    return rig


def sound(rig, want):
    """The player's answer to the load `want`: its sound has come, and the call returns."""
    rig.ctl.on_playing(states.Tape("GratefulDead", datetime.date.fromisoformat(want.iso), shownum=want.shownum,
                                   index=want.tape or 0, titles=("One", "Two")))
    rig.ctl.call_done("play")


def message_up(rig):
    return "CantPlay" in [request.name for request in rig.renderer.requests()]


def pick_show(rig):
    rig.press("select")


def pick_random(rig):
    rig.hold("play_pause")


def pick_tape(rig):
    rig.hold("select")
    rig.turn("day", 1)
    rig.press("select")


@LOOKS
@pytest.mark.parametrize("pick", (pick_show, pick_random, pick_tape))
def test_r9_a_chosen_show_has_60_s_and_sound_after_the_message_still_plays(in_paper, pick):
    for seconds in (14, 15, 16, 25, 59, 61):
        rig = screen_on(in_paper)
        pick(rig)
        want = rig.ctl.loading
        assert rig.ctl.state == "travel" and not want.quiet
        rig.after(min(seconds, 59.9))
        assert rig.ctl.state == "travel" and not message_up(rig)
        if seconds > 60:
            rig.after(60 - 59.9)
            assert rig.ctl.state == "cantplay" and message_up(rig)
            rig.after(seconds - 60)
        sound(rig, want)
        assert rig.ctl.play_state == "play" and rig.ctl.tape.date.isoformat() == want.iso
        assert rig.ctl.state == "playing" and rig.renderer.requests()[-1].name == "Landing"  # the message is gone
        assert message_up(rig) == (seconds > 60)


@LOOKS
def test_r9_the_next_show_of_tour_mode_has_60_s_too(in_paper):
    for seconds in (14, 15, 16, 25, 59, 61):
        rig = rig_playing(extra={"paper": in_paper})
        rig.press("month")  # a menu is up when the show ends: the next one loads quietly
        rig.ctl.on_ended()
        want = rig.ctl.loading
        assert want.quiet
        rig.commands()
        rig.after(seconds)
        given_up = seconds > 60
        assert (rig.ctl.loading is None) == given_up
        assert (("stop",) in rig.commands()) == given_up
        sound(rig, want)
        assert (rig.ctl.tape.date.isoformat() == want.iso) == (not given_up) and not message_up(rig)


@pytest.mark.parametrize("look", ("now", "paper"))
def test_r9_through_the_app_sound_that_is_59_or_61_s_late_still_plays(tmp_path, look):
    for seconds in (59, 61):
        folder = tmp_path / str(seconds)
        folder.mkdir()
        rig = slow_rig(folder, float(seconds), look=look)
        start = rig.app.clock()
        rig.select(FIRST)
        rig.app.clock.advance(min(seconds, 60) - (rig.app.clock() - start))
        rig.app.tick()
        assert rig.ctl.state == ("cantplay" if seconds > 60 else "travel")
        rig.app.clock.advance(start + seconds - rig.app.clock())
        rig.read()
        assert rig.ctl.state == "playing" and rig.app.renderer.requests()[-1].name == "Landing"  # the message is gone
        assert rig.ctl.play_state == "play" and rig.ctl.tape.date.isoformat() == FIRST


# --- a slow show: the Dial during the load ----------------------------------------------------------------


def dial_during_a_load(in_paper):
    """An earlier show plays, another is chosen, and a knob is turned 5 s into its load."""
    rig = screen_on(in_paper, playing=True)
    rig.turn("day", 1)
    rig.go_to(OTHER)
    rig.press("select")
    assert rig.ctl.state == "travel"
    rig.after(5)
    rig.turn("day", 1)
    rig.commands()
    return rig


def stays_on_the_dial(rig, *seconds):
    """The Dial is still up at each of these times after the show was chosen, counted from the knob turn at 5 s."""
    passed = 5.0
    for at in seconds:
        rig.after(at - passed)
        passed = at
        assert rig.ctl.state == "dial" and rig.ctl.loading is not None, at


def sent(rig):
    return [command for command in rig.commands() if command != ("save",)]


@LOOKS
def test_r10_the_dial_stays_while_the_show_loads_and_its_sound_brings_it(in_paper):
    rig = dial_during_a_load(in_paper)
    want = rig.ctl.loading
    stays_on_the_dial(rig, 36, 50)
    sound(rig, want)
    rig.after(0.25)
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == OTHER and not message_up(rig)


@LOOKS
def test_r10_at_60_s_a_play_still_pending_is_stopped_and_the_dial_stays(in_paper):
    rig = dial_during_a_load(in_paper)
    stays_on_the_dial(rig, 36, 59)
    rig.after(1)
    assert rig.ctl.loading is None and rig.ctl.play_state == "stop" and sent(rig) == [("cancel_play",), ("stop",)]
    rig.after(40)
    assert rig.ctl.state == "dial" and rig.ctl.play_state == "stop"


@LOOKS
def test_r10_at_60_s_after_a_play_that_failed_the_earlier_show_comes_back(in_paper):
    rig = dial_during_a_load(in_paper)
    rig.after(5)
    rig.ctl.on_player_error()  # the Dial shows nothing of it
    rig.ctl.call_done("play")
    stays_on_the_dial(rig, 36 - 5, 59 - 5)  # this rig is 5 s further on than `stays_on_the_dial` counts from
    rig.after(1)
    assert rig.ctl.loading is None and rig.ctl.play_state == "play" and sent(rig) == [("cancel_play",)]
    rig.after(0.25)
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == MENU_TWO


@LOOKS
@pytest.mark.parametrize("opened", ("menu", "tapes"))
def test_r10_a_menu_and_the_tape_list_close_to_the_dial_and_the_load_ends_as_on_it(in_paper, opened):
    rig = dial_during_a_load(in_paper)
    rig.go_to(MENU_TWO)  # the date that has a tape list
    if opened == "menu":
        rig.press("month")
    else:
        rig.hold("select")
    assert rig.ctl.state == opened
    rig.after(30)
    assert rig.ctl.state == "dial" and rig.ctl.loading is not None
    rig.after(24)  # 59 s
    assert rig.ctl.state == "dial" and rig.ctl.loading is not None
    rig.commands()
    rig.after(1)
    assert rig.ctl.state == "dial" and rig.ctl.loading is None and sent(rig) == [("cancel_play",), ("stop",)]


@LOOKS
def test_r10_without_a_chosen_load_the_dial_returns_after_30_s(in_paper):
    rig = screen_on(in_paper, playing=True)
    rig.turn("day", 1)
    rig.after(29.9)
    assert rig.ctl.state == "dial"
    rig.after(0.2)
    assert rig.ctl.state == "playing"


def test_r10_with_a_quiet_load_the_dial_returns_after_30_s():
    rig = to_dial_running(rig_playing())
    rig.ctl.on_ended()
    rig.ctl.play_state = "play"  # as `to_dial_running` forges it: an ended show has nothing to return to
    assert rig.ctl.loading.quiet
    rig.after(30)
    assert rig.ctl.state == "playing" and rig.ctl.loading is not None


# --- a slow show: the other ways it outlives 30 s ---------------------------------------------------------

TWO_BANDS = "1971-06-01"  # given a second band, so that SELECT on it opens the band list


def pick_back(rig):
    """The last row of a list, which leaves it."""
    rig.turn("day", 1, steps=9)
    rig.press("select")


def open_band_list(rig):
    dates = rig.ctl.model.dates
    artists = {iso: ("Grateful Dead", "Phish") if iso == TWO_BANDS else ("Grateful Dead",) for iso in dates}
    tapes = {iso: 2 if iso == MENU_TWO else 1 for iso in dates}
    rig.ctl.on_snapshot(adapters.Snapshot(dates, artists, tapes, tuple(sorted({int(iso[:4]) for iso in dates}))))
    rig.go_to(TWO_BANDS)
    rig.press("select")


def open_tape_list(rig):
    rig.go_to(MENU_TWO)
    rig.hold("select")


def show_a_timed_notice(rig):
    rig.ctl.on_rolled_back()
    rig.after(0)


# screen over the Dial -> how it comes up, how it is closed, and when: both sides of the 60 s
OVER_THE_DIAL = {
    "menu": (lambda rig: rig.press("month"), lambda rig: rig.press("month"), 55, 65),
    "tapes": (open_tape_list, pick_back, 55, 65),
    "bandpick": (open_band_list, pick_back, 55, 65),
    "notice": (show_a_timed_notice, lambda rig: rig.press("select"), 58, 62),  # it lasts 5 s by itself
    "sleep": (lambda rig: rig.hold("day"), lambda rig: rig.press("select"), 55, 65),
}


@LOOKS
@pytest.mark.parametrize("over", OVER_THE_DIAL)
def test_r10_a_screen_left_up_past_60_s_drops_the_load_at_once_when_it_closes(in_paper, over):
    come_up, close, opened, closed = OVER_THE_DIAL[over]
    rig = dial_during_a_load(in_paper)
    want = rig.ctl.loading
    rig.after(opened - 5)
    come_up(rig)
    assert rig.ctl.state == over
    rig.commands()
    rig.after(closed - opened)
    assert rig.ctl.state == over and rig.ctl.loading == want and sent(rig) == []
    close(rig)
    rig.after(0)
    assert rig.ctl.state == "dial" and rig.ctl.loading is None and rig.ctl.play_state == "stop"
    assert sent(rig) == [("cancel_play",), ("stop",)]
    sound(rig, want)
    rig.after(40)
    assert rig.ctl.state == "dial" and rig.ctl.play_state == "stop" and rig.ctl.tape.date.isoformat() == MENU_TWO
    assert sent(rig) == []


@LOOKS
@pytest.mark.parametrize("way", ("dial", "tapes"))
def test_r10_select_on_the_show_playing_loads_it_again_with_its_own_60_s(in_paper, way):
    for end in ("its sound", "its limit"):
        rig = dial_during_a_load(in_paper)
        other = rig.ctl.loading
        rig.after(35)  # 40 s
        rig.go_to(MENU_TWO)
        if way == "tapes":
            rig.hold("select")
        rig.commands()
        rig.press("select")
        want = rig.ctl.loading
        assert rig.ctl.state == "travel" and (want.iso, want.tape, want.quiet) == (MENU_TWO, 0, False)
        assert [command[:2] for command in sent(rig)] == [("cancel_play",), ("play", MENU_TWO)]
        sound(rig, other)  # the other show's sound changes nothing
        rig.after(59)
        assert rig.ctl.state == "travel" and rig.ctl.loading == want and not message_up(rig)
        if end == "its sound":
            sound(rig, want)
            rig.after(0.25)
            assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == MENU_TWO
            assert rig.ctl.loading is None and rig.ctl.play_state == "play"
        else:
            rig.after(1)
            assert rig.ctl.state == "cantplay" and message_up(rig)


def choose_another(rig):
    rig.turn("day", 1)
    rig.go_to(OTHER)
    rig.press("select")


def choose_the_same(rig):
    rig.turn("day", 1)
    rig.go_to(MENU_TWO)
    rig.press("select")


@LOOKS
@pytest.mark.parametrize("choose", (choose_another, choose_the_same))
def test_r9_a_show_chosen_during_a_slow_load_has_its_own_60_s(in_paper, choose):
    rig = screen_on(in_paper)
    pick_show(rig)
    rig.after(40)
    choose(rig)
    rig.after(59)
    assert rig.ctl.state == "travel" and not message_up(rig)
    rig.after(1)
    assert rig.ctl.state == "cantplay" and message_up(rig)


@LOOKS
def test_r9_the_show_tour_mode_is_loading_has_60_s_from_when_it_is_chosen(in_paper):
    rig = rig_playing(extra={"paper": in_paper})
    rig.press("month")
    rig.ctl.on_ended()
    want = rig.ctl.loading
    rig.after(40)
    rig.turn("day", 1)  # the menu has closed by itself: the knob opens the Dial
    rig.ctl.model.set_date(datetime.date.fromisoformat(want.iso), want.shownum)
    rig.press("select")
    assert rig.ctl.state == "travel" and not rig.ctl.loading.quiet
    rig.after(59)
    assert rig.ctl.state == "travel" and not message_up(rig)
    rig.after(1)
    assert rig.ctl.state == "cantplay"


@LOOKS
def test_r9_the_no_wifi_notice_outlasts_the_60_s_and_the_late_sound_plays(in_paper):
    rig = screen_on(in_paper)
    pick_show(rig)
    want = rig.ctl.loading
    rig.after(5)
    rig.ctl.on_no_wifi()
    rig.ctl.call_done("play")
    rig.commands()
    for _ in range(9):  # to 95 s
        rig.after(10)
        assert rig.ctl.state == "notice" and rig.ctl.loading == want
        assert [command[0] for command in sent(rig)] == ["play"]
        rig.ctl.call_done("play")
    sound(rig, want)
    assert rig.ctl.state == "playing" and rig.ctl.tape.date.isoformat() == want.iso


# --- a slow show: the flight says so ----------------------------------------------------------------------

BAND_ROWS = 22  # the rows the band line and its paper strip are drawn in
TRIPS = {  # what is posted for a flight -> the words its band line has until the 15th second
    "a chosen show": (lambda: Travel(asked(), 1977), None),  # None: the band's name
    "a random show": (lambda: RandomTrip(asked(), (1968, 1969)), "Random show"),
    "a random favorite": (lambda: RandomTrip(asked(), (1968, 1969), favorite=True), "Random favorite"),
}
STILL = "Still loading"


def in_flight(request=None):
    """A paper scene with the flight of `request` just begun: (the desk, the flight, when it began)."""
    desk = playing_desk()
    desk.post(request or Travel(asked(), 1977))
    look(desk)
    return desk, desk.scene.part, desk.now


def said_at(desk, part, start, seconds, label):
    """The picture `seconds` into the flight is that of a flight whose band line says `label`."""
    desk.now = start + seconds
    picture = look(desk)
    assert desk.scene.part is part
    same(picture, trip_of(asked(), part, label=label).frame((desk.now - start) * 20))
    return picture.copy()


@pytest.mark.parametrize("trip_name", TRIPS)
def test_r11_from_its_15th_second_a_flight_says_still_loading(trip_name, unslept):
    request, label = TRIPS[trip_name]
    desk, part, start = in_flight(request())
    said_at(desk, part, start, 14.9, label)
    for seconds in (15.0, 40.0):
        picture = said_at(desk, part, start, seconds, STILL)
        without = trip_of(asked(), part, label=label).frame((desk.now - start) * 20)
        rows = (picture != without).any(axis=2).nonzero()[0]
        assert rows.size and rows.max() < BAND_ROWS


def test_r11_it_is_said_until_the_landing_begins(unslept):
    desk, part, start = in_flight()
    said_at(desk, part, start, 16.0, STILL)
    desk.post(Landing(FAR))
    said_at(desk, part, start, 18.0, STILL)  # the sound is ready, the stage is not: still in flight
    assert part.land is None
    desk.scene.builder.step()
    look(desk, 0.1)
    for later in (0, 33):  # the first frame of the landing, and one with its words on
        desk.now = start + (part.land + later) / 20
        picture = look(desk)
        same(picture, trip_of(FAR, part).frame((desk.now - start) * 20, part.land))


def test_r11_a_stage_ready_only_after_15_s_leaves_the_words_to_the_sound(unslept):
    desk, part, start = in_flight()
    said_at(desk, part, start, 14.9, None)
    desk.now = start + 15.5
    desk.scene.builder.step()  # the stage is ready, the sound is not
    said_at(desk, part, start, 16.0, STILL)
    said_at(desk, part, start, 30.0, STILL)
    desk.post(Landing(FAR))
    desk.scene.builder.step()
    look(desk, 0.1)
    assert part.land is not None
    for later in (0, 33):
        desk.now = start + (part.land + later) / 20
        picture = look(desk)
        same(picture, trip_of(FAR, part).frame((desk.now - start) * 20, part.land))


def test_r11_it_is_not_said_when_the_sound_came_before_15_s(unslept):
    desk, part, start = in_flight()
    desk.now = start + 14.0
    desk.post(Landing(FAR))
    said_at(desk, part, start, 16.0, None)  # past 15 s and waiting for the stage
    assert part.land is None


COVERING = {
    "a notice": ("message", anim.Said("no-wifi")),
    "a volume bar": ("volume", anim.Said("volume", (80,))),
    "a menu": ("list", anim.ListData("menu", (anim.Row(("back",), "Back"),), 0)),
}


def cover(desk, name):
    kind, data = COVERING[name]
    message = paper.Message(kind, Static(kind, lambda: None, data=data), kind, desk.now)
    desk.scene.put(message)
    desk.scene.take(message)


def test_r11_a_second_post_of_the_show_does_not_start_the_15_s_again(unslept):
    desk, part, start = in_flight()
    desk.now = start + 10.0
    desk.post(Travel(asked(), 1977))
    said_at(desk, part, start, 14.9, None)
    said_at(desk, part, start, 15.0, STILL)


@pytest.mark.parametrize("name", COVERING)
def test_r11_a_cover_over_the_flight_does_not_stop_its_15_s(name, unslept):
    desk, part, start = in_flight()
    desk.now = start + 10.0
    cover(desk, name)
    look(desk, 0.1)
    assert desk.scene.part.covers and desk.scene.under is part
    desk.now = start + 16.0
    look(desk)
    desk.post(Travel(asked(), 1977))  # the cover is gone
    said_at(desk, part, start, 16.1, STILL)
    cover(desk, name)
    look(desk, 1.0)
    desk.post(Travel(asked(), 1977))
    said_at(desk, part, start, 18.0, STILL)


@pytest.mark.parametrize("how", ("to another show", "to the same after it was left"))
def test_r11_a_new_flight_starts_its_15_s_at_0(how, unslept):
    desk, first, start = in_flight()
    said_at(desk, first, start, 20.0, STILL)
    show = on((2, 3, 1978)) if how == "to another show" else FAR
    if how != "to another show":
        desk.post(Spin(FAR))
        look(desk, 0.1)
    desk.now = 2000.0  # a whole number, so that 15 s after it is not a hair short of 15
    desk.post(Travel(asked(show), 1977))
    part, start = desk.scene.part, desk.now
    assert part is not first
    for seconds, label in ((14.9, None), (15.0, STILL)):
        desk.now = start + seconds
        picture = look(desk)
        same(picture, trip_of(asked(show), part, label=label).frame((desk.now - start) * 20))


def test_r11_todays_look_says_nothing_new():
    rig = screen_on(False)
    pick_show(rig)
    posted = list(rig.renderer.requests())
    for _ in range(120):  # 30 s
        rig.after(0.25)
    assert rig.ctl.state == "travel" and rig.last.name == "Travel" and rig.renderer.requests() == posted


# --- a slow show: controls and errors late in the flight ----------------------------------------------------

ACTS = [("press", control) for control in states.CONTROLS]
ACTS += [("hold", control) for control in states.CONTROLS]
ACTS += [("turn", control) for control in ("month", "day", "year")]


def outcome(in_paper, seconds, act):
    """What `act` does and shows `seconds` into a flight."""
    rig = screen_on(in_paper)
    pick_show(rig)
    rig.after(seconds)
    rig.commands()
    before = len(rig.renderer.requests())
    act(rig)
    shown = [(r.name, getattr(r, "show", None), getattr(r, "data", None)) for r in rig.renderer.requests()[before:]]
    return rig.ctl.state, rig.ctl.loading is None, rig.ctl.play_state, sent(rig), shown


@LOOKS
@pytest.mark.parametrize("kind, control", ACTS)
def test_r12_a_control_does_at_30_s_what_it_does_at_5_s(in_paper, kind, control):
    def act(rig):
        getattr(rig, kind)(control)

    late = outcome(in_paper, 30, act)
    assert late == outcome(in_paper, 5, act)
    assert late[0] == ("dial" if kind == "turn" or (kind, control) == ("press", "stop") else "travel")


@LOOKS
@pytest.mark.parametrize("fault, state", (("on_player_error", "cantplay"), ("on_no_wifi", "notice")))
def test_r12_an_error_at_30_s_is_shown_at_once_as_at_5_s(in_paper, fault, state):
    def act(rig):
        getattr(rig.ctl, fault)()

    late = outcome(in_paper, 30, act)
    assert late == outcome(in_paper, 5, act)
    assert late[0] == state and late[-1]


# --- the place of a show that moves to the jack ----------------------------------------------------------

LAG = 0.1  # how long the file before stays open, with its length, after a write of `playlist-pos`
STALE = 999.0  # the length of what was open before a load
ASKED = 42.0  # the position that comes with the switch
NOT_RESTORED = "position not restored"
OPENS_IN_THE_SECOND_STEP = 0.25  # after the write's step of 0.25 s no length yet, after the wait's first one


def length_of(index):
    return 300.0 + 10 * index


class PlaceJack(GdJack):
    """mpv as a restore meets it, with GDPlayer's own play, seek_to, jump_to and fseek on it. A new entry is open
    `LAG` after the write and has its length `opens_after` later; until `LAG` the old file answers. `refusals`
    seeks are refused. `events` are the writes, seeks and plays of the app, not those of a load or a stop."""

    closes_after = LAG  # a test may hold the file before open for longer

    def __init__(self, clock, opens_after=0.0, refusals=0, track=0):
        super().__init__(clock)
        self.opens_after, self.refusals = opens_after, refusals
        self.events, self.seeks, self.reads, self.tape = [], [], 0, None
        self.props.update({"pause": True, "playlist-pos": track, "time-pos": 0.0})
        self.before, self.since = (-1, None), clock() - 1000.0  # open long ago

    def _age(self):
        return self.clock() - self.since

    def _playing(self):
        return self.before[0] if self._age() < self.closes_after else self.props["playlist-pos"]

    def _length(self):
        if self._age() < self.closes_after:
            return self.before[1]
        opening = self._age() < self.closes_after + self.opens_after
        return None if opening else self._length_of(self.props["playlist-pos"])

    def _length_of(self, index):
        return length_of(index)

    def _open(self, index, before=None):
        self.before, self.since = before or (self._playing(), self._length()), self.clock()
        self.props.update({"playlist-pos": index, "time-pos": 0.0})

    def get_prop(self, name):
        if name == "playlist-playing-pos":
            self.reads += 1
            return self._playing()
        if name == "duration":
            return self._length()
        if name == "core-idle":
            return self.props["pause"]
        return self.props.get(name)

    def _set_property(self, name, value):
        if name in ("playlist-pos", "pause"):
            self.events.append((name, value))
        if name != "playlist-pos":
            self.props[name] = value
        elif value != self.props[name]:  # mpv does nothing for the current value
            self._open(value)

    def insert_tape(self, tape):
        self.tape = tape
        self._open(0, before=(-1, STALE))
        self.props["pause"] = True

    def stop(self):
        if self.props["playlist-pos"] != 0:
            self._open(0)
        self.props["pause"] = True

    def open_length_now(self):
        """The length the app would read now, without counting as a read of it."""
        return self._length()

    def seek(self, destination, reference):
        assert reference == "absolute"
        if self.refusals:
            self.refusals -= 1
            raise SystemError("refused")
        self.events.append(("seek", destination))
        on_wanted = self._age() >= self.closes_after + self.opens_after
        self.seeks.append((destination, on_wanted))
        self.props["time-pos"] = destination


class Kitchen(sonos.SonosPlayer):
    """The room a show comes from. It lists no titles, so the track keeps its number."""

    tape = None

    def __init__(self):
        pass

    def stop(self):
        pass

    def close(self):
        pass


SITES = pytest.mark.parametrize("site", ("new player", "old player"))


def place_rig(tmp_path, monkeypatch, site="new player", track=2, look="now", **jack):
    """A show of 5 tracks, ready for the switch that ends in a restore on the jack. "new player": from a room to
    the jack. "old player": from the jack to a room that cannot be made, so the jack is restored."""
    monkeypatch.setenv("HOME", str(tmp_path))
    rig = Rig(tmp_path, tracks=5, look=look)
    clock = rig.app.clock
    monkeypatch.setattr(GD, "time", types.SimpleNamespace(sleep=clock.sleep))  # GDPlayer's own waits take no time
    player = PlaceJack(clock, track=track if site == "old player" else 0, **jack)
    player.tape = rig.app._tape
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        clock.sleep(seconds)

    def no_room(speaker):
        raise ConnectionError("no route")

    rig.app._sleep, rig.app._save_speaker, rig.app._jack = sleep, lambda target: None, player
    rig.app._make_room, rig.app._rooms = no_room, {"Kitchen": "spk"}
    if site == "new player":
        rig.app._adapter, rig.app._speaker_name = adapters.PlayerAdapter(Kitchen()), "Kitchen"
    else:
        rig.app._adapter, rig.app._speaker_name = adapters.PlayerAdapter(player), ""

    def switch(pos=ASKED, state="play"):
        """Run the switch; the seconds of the clock it took."""
        started = clock()
        rig.app.execute(("switch", "" if site == "new player" else "Kitchen", track, pos, state))
        took = clock() - started
        rig.pump()
        return took

    return types.SimpleNamespace(rig=rig, jack=player, sleeps=sleeps, switch=switch, clock=clock, track=track)


def not_restored(caplog):
    return [r.getMessage() for r in caplog.records if r.getMessage().startswith(NOT_RESTORED)]


def wrote(track, written):
    """The write of the track, which a jack that is on it already does not get."""
    return [("playlist-pos", track)] if written else []


@SITES
@pytest.mark.parametrize("track", (0, 2, 4))
@pytest.mark.parametrize("opens_after", (0.0, 3.0, 12.0))
def test_r13_the_show_waits_for_the_open_track_then_seeks_then_plays(tmp_path, monkeypatch, caplog, site, track,
                                                                     opens_after):
    w = place_rig(tmp_path, monkeypatch, site, track, opens_after=opens_after)
    old_way, seek_to = [], w.jack.seek_to

    def spy(*args):
        old_way.append(args)
        seek_to(*args)

    w.jack.seek_to = spy
    took = w.switch()
    assert w.jack.seeks == [(ASKED, True)]  # once, and on the wanted file
    # A stop before a failed switch leaves track 0, so every other track is written again
    assert w.jack.events == wrote(track, track != 0) + [("seek", ASKED), ("pause", False)]
    assert (w.jack.props["playlist-pos"], w.jack.props["time-pos"]) == (track, ASKED)
    assert old_way == [] and not_restored(caplog) == [] and took <= opens_after + 2 * app_mod.PLACE_STEP


def test_r13_no_step_when_the_length_is_there_at_the_first_read(tmp_path, monkeypatch):
    w = place_rig(tmp_path, monkeypatch, "old player")
    w.rig.app._restore(w.rig.app._adapter, 2, ASKED, "play")
    assert w.sleeps == [] and w.jack.events == [("seek", ASKED), ("pause", False)]


def test_r13_the_entry_that_is_open_is_read_before_its_length():
    class Changing:
        """mpv moves to the new entry right after the first read, of whichever name."""

        props = {"playlist-playing-pos": 0, "duration": STALE}

        def get_prop(self, name):
            value = self.props[name]
            self.props = {"playlist-playing-pos": 2, "duration": None}
            return value

    assert adapters.PlayerAdapter(Changing()).open_length(2) is None


@pytest.mark.parametrize("length, expected", ((200.0, 200.0), (200, 200), (True, None), ("200", None), (None, None)))
def test_r13_a_length_is_a_number_of_the_open_entry(length, expected):
    player = types.SimpleNamespace(get_prop={"playlist-playing-pos": 2, "duration": length}.get)
    adapter = adapters.PlayerAdapter(player)
    assert adapter.open_length(2) == expected and adapter.open_length(1) is None


def test_r13_the_seek_of_gdplayer_loses_the_place_of_a_track_with_no_length_yet(monkeypatch, caplog):
    monkeypatch.setattr(GD, "time", types.SimpleNamespace(sleep=lambda seconds: None))
    jack = PlaceJack(AppClock(), opens_after=40.0)
    jack.insert_tape(None)
    jack.clock.advance(LAG)
    jack.seek_to(0, ASKED)
    assert jack.seeks == [] and jack.props["time-pos"] == 0.0


# (the jack, the position asked for, the kind of error)
LOST = {
    "no length for 40 s": (dict(opens_after=40.0), ASKED, "TimeoutError"),
    "a place past the end": ({}, 1000.0, "ValueError"),
    "a seek refused twice": (dict(refusals=2), ASKED, "SystemError"),
}


@SITES
@pytest.mark.parametrize("case", LOST)
def test_r14_a_place_that_cannot_be_found_plays_the_track_from_its_start(tmp_path, monkeypatch, caplog, site, case):
    jack, pos, kind = LOST[case]
    w = place_rig(tmp_path, monkeypatch, site, **jack)
    took = w.switch(pos)
    assert w.jack.events == wrote(2, True) + [("pause", False)] and w.jack.seeks == []
    assert (w.jack.props["playlist-pos"], w.jack.props["time-pos"]) == (2, 0.0)
    assert not_restored(caplog) == [f"{NOT_RESTORED}: {kind} (code None)"]
    assert took <= app_mod.PLACE_WAIT and w.rig.count("switched") == 1


@SITES
def test_r14_a_seek_refused_once_is_tried_again_and_says_nothing(tmp_path, monkeypatch, caplog, site):
    w = place_rig(tmp_path, monkeypatch, site, refusals=1)
    w.switch()
    assert w.jack.seeks == [(ASKED, True)] and w.jack.events[-1] == ("pause", False)
    assert w.sleeps == [app_mod.PLACE_STEP] * 2 and not_restored(caplog) == []


@SITES
def test_r14_a_track_that_cannot_be_set_says_so_once_and_plays(tmp_path, monkeypatch, caplog, site):
    w = place_rig(tmp_path, monkeypatch, site)

    def refuse(self, index):
        raise OSError(5, "10.0.0.9")

    monkeypatch.setattr(adapters.PlayerAdapter, "set_track", refuse)
    w.switch()
    assert w.jack.events == [("pause", False)] and w.sleeps == []
    assert not_restored(caplog) == [f"{NOT_RESTORED}: OSError (code 5)"]


@SITES
@pytest.mark.parametrize("look", ("now", "paper"))
@pytest.mark.parametrize("state", ("pause", "stop", "ended"))
@pytest.mark.parametrize("opens_after", (3.0, 40.0), ids=("found", "lost"))
def test_r15_a_show_that_was_not_playing_is_put_in_its_place_and_stays_silent(tmp_path, monkeypatch, site, look,
                                                                              state, opens_after):
    w = place_rig(tmp_path, monkeypatch, site, look=look, opens_after=opens_after)
    w.switch(state=state)
    at = ASKED if opens_after == 3.0 else 0.0
    assert (w.jack.props["playlist-pos"], w.jack.props["time-pos"], w.jack.props["pause"]) == (2, at, True)
    assert ("pause", False) not in w.jack.events
    done = list(w.jack.events)
    w.rig.app._adapter.play()
    assert w.jack.events == done + [("pause", False)] and w.jack.props["time-pos"] == at


@SITES
@pytest.mark.parametrize("look", ("now", "paper"))
@pytest.mark.parametrize("state", ("play", "pause", "stop", "ended"))
@pytest.mark.parametrize("pos", (0.0, None))
def test_r15_a_show_at_the_start_of_a_track_gets_the_track_and_no_wait(tmp_path, monkeypatch, caplog, site, look, state,
                                                                       pos):
    w = place_rig(tmp_path, monkeypatch, site, look=look, opens_after=40.0)
    took = w.switch(pos, state)
    assert w.jack.events == wrote(2, True) + ([("pause", False)] if state == "play" else [])
    assert w.sleeps == [app_mod.PLACE_STEP] and w.jack.seeks == [] and not_restored(caplog) == []
    assert took == app_mod.PLACE_STEP


@SITES
@pytest.mark.parametrize("look", ("now", "paper"))
@pytest.mark.parametrize("opens_after", (3.0, 40.0), ids=("found", "lost"))
def test_r15_the_screen_is_told_of_the_switch_once(tmp_path, monkeypatch, site, look, opens_after):
    w = place_rig(tmp_path, monkeypatch, site, look=look, opens_after=opens_after)
    w.switch()
    assert w.rig.count("switched") == 1 and w.rig.count("switched", site == "new player") == 1


def test_r16_a_clock_that_stands_still_ends_the_wait_after_a_bounded_number_of_reads(tmp_path, monkeypatch, caplog):
    assert (app_mod.PLACE_WAIT, app_mod.PLACE_STEP) == (30.0, 0.25)
    w = place_rig(tmp_path, monkeypatch, "new player", opens_after=40.0)
    steps = []

    def stands(seconds):
        steps.append(seconds)
        assert len(steps) < 500, "a wait with no end"

    w.rig.app._sleep = stands
    w.switch()
    assert w.jack.reads == int(app_mod.PLACE_WAIT / app_mod.PLACE_STEP) + 1
    assert not_restored(caplog) == [f"{NOT_RESTORED}: TimeoutError (code None)"]
    assert w.jack.events[-1] == ("pause", False)


@SITES
def test_r16_a_stop_of_the_app_ends_the_wait_at_the_next_read(tmp_path, monkeypatch, caplog, site):
    w = place_rig(tmp_path, monkeypatch, site, opens_after=40.0)

    def sleep(seconds):
        w.sleeps.append(seconds)
        w.clock.sleep(seconds)
        if len(w.sleeps) == 3:
            w.rig.app._stop.set()

    w.rig.app._sleep = sleep
    w.switch()
    assert len(w.sleeps) == 3 and w.jack.seeks == [] and ("pause", False) not in w.jack.events
    assert not_restored(caplog) == []


@SITES
def test_r16_a_stop_in_the_step_in_which_the_file_opens_is_not_followed_by_a_seek(tmp_path, monkeypatch, caplog, site):
    w = place_rig(tmp_path, monkeypatch, site, opens_after=OPENS_IN_THE_SECOND_STEP)

    def sleep(seconds):
        w.sleeps.append(seconds)
        w.clock.sleep(seconds)
        if len(w.sleeps) == 2:
            w.rig.app._stop.set()

    w.rig.app._sleep = sleep
    w.switch()
    assert w.jack.open_length_now() == length_of(2)  # the next read would have had it
    assert len(w.sleeps) == 2 and w.jack.seeks == [] and ("pause", False) not in w.jack.events
    assert not_restored(caplog) == []


class TwoShows(PlaceJack):
    """The one jack of the program over two shows, each with its own length for every track. The show before stays
    open, with its length, for some seconds after the next one is loaded, and `playlist-playing-pos` is -1 then:
    its entry is no longer in the playlist."""

    closes_after = 2.0

    def __init__(self, clock, lengths):
        super().__init__(clock)
        self.lengths = lengths

    def _length_of(self, index):
        return self.lengths[self.tape.identifier]

    def insert_tape(self, tape):
        closing = None if self.tape is None else self._length()
        self.tape = tape
        self._open(0, before=(-1, closing))
        self.props["pause"] = True


class Upstairs(Room):
    room_name, tape = "Kitchen", None


def jack_and_room(tmp_path, monkeypatch, make_jack):
    """A rig that plays the first show on a jack of `make_jack(clock)`, with a room it can move to."""
    monkeypatch.setenv("HOME", str(tmp_path))

    def make(clock):
        monkeypatch.setattr(GD, "time", types.SimpleNamespace(sleep=clock.sleep))
        return make_jack(clock)

    rig = Rig(tmp_path, tracks=5, make_jack=make)
    room = Upstairs()
    rig.app._sleep, rig.app._save_speaker, rig.app._jack = rig.app.clock.sleep, lambda target: None, rig.jack
    rig.app._make_room, rig.app._rooms = lambda found: room, {"Kitchen": "spk"}
    return rig


@pytest.mark.parametrize("track", (0, 2))
@pytest.mark.parametrize("before, chosen", ((20.0, 300.0), (999.0, 30.0)), ids=("shorter before", "longer before"))
def test_r13_the_length_of_the_show_the_jack_had_before_is_not_taken_for_the_next(tmp_path, monkeypatch, caplog, track,
                                                                                  before, chosen):
    lengths = {f"gd{FIRST}": before, f"gd{SECOND}": chosen}
    rig = jack_and_room(tmp_path, monkeypatch, lambda clock: TwoShows(clock, lengths))
    rig.app.clock.advance(10.0)  # the first show is open
    rig.app.execute(("switch", "Kitchen", 0, 5.0, "play"))
    rig.pump()
    rig.select(SECOND)
    rig.jack.events.clear()
    rig.app.execute(("switch", "", track, ASKED, "play"))
    rig.pump()
    assert rig.jack.tape.identifier == f"gd{SECOND}" and rig.jack.props["playlist-pos"] == track
    played = [("pause", False)]
    if ASKED <= chosen:  # past the end of the show before, inside this one
        assert rig.jack.seeks == [(ASKED, True)] and not_restored(caplog) == []
        assert rig.jack.events == wrote(track, track != 0) + [("seek", ASKED)] + played
    else:  # inside the show before, past the end of this one
        assert rig.jack.seeks == [] and not_restored(caplog) == [f"{NOT_RESTORED}: ValueError (code None)"]
        assert rig.jack.events == wrote(track, track != 0) + played


def move_to(rig, output):
    """Pick `output` on the speaker list, as the owner does, and wait for the screen to come back."""
    open_menu(rig)
    rig.ctl._row_speaker(None, rig.app.clock())
    rig.ctl._speaker_switch(types.SimpleNamespace(text=output))
    with rig.app._ctl:
        rig.app._dispatch()
    rig.pump()
    rig.app.clock.advance(states.SWITCHED_SECONDS)
    rig.app.tick()


@pytest.mark.parametrize("past", (-0.5, 0.5), ids=("just inside", "just past"))
def test_r15_play_after_an_ended_show_came_from_a_room_stays_on_its_last_track(tmp_path, monkeypatch, caplog, past):
    rig = jack_and_room(tmp_path, monkeypatch, PlaceJack)
    rig.position(4, 1.0)
    rig.jack.props["playlist-pos"] = -1
    rig.idle()
    assert rig.ended
    move_to(rig, "Kitchen")
    pos = length_of(4) + past  # what the room last read; its file may be a little longer than the jack's
    rig.position(4, pos)
    rig.jack.events.clear()
    move_to(rig, "THIS BOX")
    at = pos if past < 0 else 0.0
    assert rig.jack.events == wrote(4, True) + ([("seek", pos)] if past < 0 else [])
    assert rig.ended and len(not_restored(caplog)) == (past > 0)
    rig.press("play_pause")
    rig.pump()
    assert rig.jack.events[-1] == ("pause", False)  # and no write of the track: not the show from its start
    assert (rig.jack.props["playlist-pos"], rig.jack.props["time-pos"]) == (4, at)
    assert rig.ctl.play_state == "play"


# --- the phone page -------------------------------------------------------------------------------------

# One part of a selector the page may use: a tag, classes and [attribute=value], and ::placeholder.
SELECTOR_PART = re.compile(r"([a-z0-9]*)((?:\.[\w-]+|\[[\w-]+=[\w-]+\])*)(::placeholder)?")
VOID = ("meta", "input", "br")
PAGE_COLORS = ("BLACK", "INK", "MUTE", "FAINT", "OFF", "AMBER")
# A browser gives these a text color and a ground of its own, so the page's do not reach them by themselves.
OWN_COLORS = ("input", "button")


def page_rules(style):
    """[(parts, weight, declarations)] of a style sheet; a selector this cannot read fails the test."""
    assert "@" not in style and "/*" not in style
    rules = []
    for block in style.split("}"):
        if not block.strip():
            continue
        selectors, body = block.split("{")
        declared = dict((name.strip(), value.strip()) for name, value in
                        (line.split(":", 1) for line in body.split(";") if line.strip()))
        for selector in selectors.split(","):
            parts = [SELECTOR_PART.fullmatch(word) for word in selector.split()]
            assert parts and all(parts), selector
            narrow = sum(p[2].count(".") + p[2].count("[") for p in parts)
            tags = sum(bool(p[1]) + bool(p[3]) for p in parts)
            rules.append((parts, (narrow, tags), declared))
    return rules


def part_fits(part, element):
    tag, attributes = element
    classes = (attributes.get("class") or "").split()
    if part[1] and part[1] != tag:
        return False
    if any(name not in classes for name in re.findall(r"\.([\w-]+)", part[2])):
        return False
    return all(attributes.get(name) == value for name, value in re.findall(r"\[([\w-]+)=([\w-]+)\]", part[2]))


def declared_for(rules, chain, placeholder=False):
    """What the rules say of the last element of `chain`, or of its placeholder, and which of them said a color."""
    found = []
    for number, (parts, weight, declared) in enumerate(rules):
        if bool(parts[-1][3]) != placeholder or not part_fits(parts[-1], chain[-1]):
            continue
        above = iter(reversed(chain[:-1]))
        if all(any(part_fits(part, element) for element in above) for part in reversed(parts[:-1])):
            found.append((weight, number, declared))
    said, by = {}, {}
    for _, number, declared in sorted(found, key=lambda f: f[:2]):
        said.update(declared)
        by.update({name: number for name in declared})
    return said, by.get("color")


class Texts(HTMLParser):
    """Every text of a served page with the color and the ground the page's own style sheet gives it."""

    def __init__(self, document):
        super().__init__()
        self.rules = page_rules(document.split("<style>")[1].split("</style>")[0])
        self.stack = []  # (element, color, ground)
        self.pairs = []  # (what it is, color, ground)
        self.used = set()  # the rules whose color some text took
        self.feed(document)

    def handle_starttag(self, tag, attributes):
        element = (tag, dict(attributes))
        chain = [e for e, _, _ in self.stack] + [element]
        said, rule = declared_for(self.rules, chain)
        _, color, ground = self.stack[-1] if self.stack else (None, None, None)
        if tag in OWN_COLORS:
            color, ground = None, None
        color = (said["color"], rule) if "color" in said else color
        ground = said.get("background", ground)
        kind = element[1].get("type")
        if tag == "input" and kind in ("text", "password"):
            self.add("typed " + kind, color, ground)
            if "placeholder" in element[1]:
                hint, hint_rule = declared_for(self.rules, chain, placeholder=True)
                # Without a color the browser picks a grey; without the opacity some browsers fade the color.
                assert hint.get("opacity") == "1", "placeholder"
                self.add("placeholder", (hint["color"], hint_rule), ground)
        if tag not in VOID:
            self.stack.append((element, color, ground))

    def handle_endtag(self, tag):
        assert self.stack.pop()[0][0] == tag

    def handle_data(self, data):
        element, color, ground = self.stack[-1] if self.stack else (("",), None, None)
        if data.strip() and element[0] not in ("title", "style", "script"):
            self.add(f"{element[0]}: {data.strip()[:30]}", color, ground)

    def add(self, what, color, ground):
        assert color is not None and ground is not None, what
        self.used.add(color[1])
        self.pairs.append((what, color[0], ground))


def contrast(one, other):
    """The WCAG 2 contrast of two `#rrggbb` colors."""
    def luminance(color):
        assert re.fullmatch("#[0-9a-f]{6}", color), color
        channels = [int(color[at:at + 2], 16) / 255 for at in (1, 3, 5)]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    low, high = sorted((luminance(one), luminance(other)))
    return (high + 0.05) / (low + 0.05)


def phone_pages(served):
    """name -> (server, headers, document) of every kind of page the setup serves."""
    pages = {}

    def keep(name, method="GET", path="/", networks=NETWORKS, form=None, **machine):
        server = served(FakeMachine(networks, **machine))[1]
        status, headers, text = ask(server, method, path, form=form)
        assert status == 200, name
        pages[name] = (server, headers, text)

    keep("list")
    keep("no networks", networks=())
    keep("failed", state="failed", network="Home")
    keep("joining", state="joining", network="Home")
    keep("short password", "POST", "/join", form={"ssid": "Home", "password": "x"})
    keep("joined", "POST", "/join", form={"ssid": "Home", "password": "long enough"})
    return pages


def test_r17_the_six_colors_are_those_of_the_paper_look():
    canyon = looks.POOL["canyon"]
    theirs = {"BLACK": canyon[6], "INK": tuple(int(v) for v in letters.INK), "MUTE": canyon[1], "FAINT": canyon[3],
              "OFF": canyon[5], "AMBER": letters.AMBER}
    assert {name: getattr(layout, name) for name in theirs} == theirs


def test_r17_every_text_of_the_served_pages_stands_out_from_its_ground(served):
    used, kinds = set(), set()
    for name, (_, _, document) in phone_pages(served).items():
        page = Texts(document)
        for what, color, ground in page.pairs:
            assert contrast(color, ground) >= 4.5, (name, what, color, ground)
        used |= page.used
        kinds |= {what for what, _, _ in page.pairs}
        rules = page.rules
    assert "placeholder" in kinds
    # No rule that colors text is left unmeasured: each one reached a text of some page.
    assert used == {number for number, (_, _, declared) in enumerate(rules) if "color" in declared}


def test_r17_the_pages_pair_the_colors_as_decided_and_the_style_uses_no_other(served):
    black, ink, mute, faint, off, amber = (layout.hexcolor(getattr(layout, name)) for name in PAGE_COLORS)
    pairs = set()
    for _, _, document in phone_pages(served).values():
        page = Texts(document)
        pairs |= {(color, ground) for _, color, ground in page.pairs}
    assert pairs == {(ink, black), (ink, off), (mute, black), (mute, off), (amber, black), (black, amber)}
    # A border carries no text, so no pair above would show a color that is not one of the six.
    words = {black, ink, mute, faint, off, amber, "0", "1px", "2px", "solid"}
    for _, _, declared in page.rules:
        for name, value in declared.items():
            if name.endswith(("color", "background", "border", "outline", "shadow")):
                assert set(value.split()) <= words, (name, value)


HEAD =('<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Wi-Fi setup</title><style>')
TOP = "</style></head><body><main><h1>Wi-Fi setup</h1>"
END = "</main></body></html>"
LOCK = '<span class="lock" title="Needs a password">&#128274;</span>'
ROWS = (f'<label class="row"><input type="radio" name="ssid" value="Cafe">Cafe{LOCK}</label>'
        '<label class="row"><input type="radio" name="ssid" value="Library">Library</label>'
        f'<label class="row"><input type="radio" name="ssid" value="Home">Home{LOCK}</label>')
NONE_FOUND = '<p class="note">No networks were found.</p>'
FORM = ('<form method="post" action="http://{bound}/join"><h2>Networks found when setup began</h2>'
        '<p class="note">This list is from when setup began.</p>{rows}<h2>My network isn\'t listed</h2>'
        '<input type="text" name="typed" maxlength="32" placeholder="Network name" autocapitalize="off" '
        'autocorrect="off" spellcheck="false"><h2>Password</h2>'
        '<input type="password" id="password" name="password" maxlength="63" autocomplete="off">'
        '<label class="row"><input type="checkbox" id="show">Show password</label>'
        '<button type="submit">Join</button></form><script>\n'
        'var box = document.getElementById("show");\n'
        'var field = document.getElementById("password");\n'
        'box.onchange = function () {{\n'
        '  field.type = box.checked ? "text" : "password";\n'
        '}};\n'
        '</script>')
JOINING = ('<p class="notice">The box is joining Home. Your phone will leave this Wi-Fi. '
           'Look at the box&#x27;s screen.</p>')
# What follows the heading on each page: the notice, and the networks of the form, None for no form
BODIES = {
    "list": ("", ROWS),
    "no networks": ("", NONE_FOUND),
    "failed": ('<p class="notice">Couldn&#x27;t join Home. Check the password.</p>', ROWS),
    "joining": (JOINING, None),
    "short password": ('<p class="notice">The password must be 8 to 63 characters</p>', ROWS),
    "joined": (JOINING, None),
}


def test_r18_each_page_has_the_same_words_fields_addresses_and_headers(served):
    pages = phone_pages(served)
    assert set(pages) == set(BODIES)
    for name, (server, headers, document) in pages.items():
        notice, rows = BODIES[name]
        form = "" if rows is None else FORM.format(bound=bound(server), rows=rows)
        head, rest = document.split("<style>")
        assert head + "<style>" == HEAD, name
        assert rest[rest.index("</style>"):] == TOP + notice + form + END, name
        assert set(headers) == {"Server", "Date", "Cache-Control", "Content-Length", "Content-Type"}, name
        assert headers["Cache-Control"] == "no-store", name
        assert headers["Content-Type"] == "text/html; charset=utf-8", name
        assert int(headers["Content-Length"]) == len(document.encode("utf-8")), name


def test_r18_the_style_fetches_no_address_font_file_or_script(served):
    for name, (_, _, document) in phone_pages(served).items():
        style = document.split("<style>")[1].split("</style>")[0]
        for fetch in ("@", "url(", "//", "src", "<", "expression("):
            assert fetch not in style, (name, fetch)
        assert re.findall(r"font(?:-family)?:[^;}]*sans-serif", style) == [
            "font:18px/1.4 -apple-system,Helvetica,Arial,sans-serif"], name
        assert "font-family" not in style, name


# --- the docs --------------------------------------------------------------------------------------------

UI_DOC = "docs/UI.md"
PICTURES = [f"test/reference/papermoon/screens/{name}.png" for name in ("S04b-dial", "S06a-playing", "S10a-menu")]
# What a doc would say if it were still the one of before: today's look as the default
OLD_DEFAULT = (r"today's look (?:stays|is|remains) the default", r"`now` \(the default\)", r"`now`, the default",
               r"default (?:stays |is )?`now`", r"\| `look` \| `\"now\"`", r"off by default",
               r"only when its owner switches it on")
# or a load that ends at 20 s. A sentence or a table cell is the reach: the classic screen keeps its own 20 s.
OLD_BOUND = (r"(?:gives? up|given up|couldn't play|no audio|\bload\w*)[^.|]{0,60}\b20 ?s(?:econds)?\b",
             r"\b20 ?s(?:econds)?\b[^.|]{0,40}(?:no audio|\bload|\bgive)")


def doc(name):
    return (ROOT / name).read_text(encoding="utf-8")


def said_now(name):
    """A doc as one line, without what tells of an earlier time or of a tool's own option.

    Left out: the entries of the change log in agents/IMPLEMENTATION.md below the top one, the decisions numbered
    before GZ-D-055, and a line about a `--look` option, whose own default is not the box's.
    """
    text = doc(name)
    if name == "agents/IMPLEMENTATION.md":
        before, log = text.split("\n## Change log\n")
        text = before + "\n" + log.split("\n### ")[1]
    kept, old = [], False
    for line in text.splitlines():
        number = re.match(r"- \*\*GZ-D-(\d+)", line)
        if number:
            old = int(number[1]) < 55
        elif not line.startswith("  "):
            old = False
        if not old and "`--look" not in line:
            kept.append(line)
    return " ".join(" ".join(kept).split())


def headings(text):
    """The anchors of a Markdown text's headings, as GitHub makes them."""
    plain = re.sub(r"^```.*?^```", "", text, flags=re.M | re.S)
    return {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            for title in re.findall(r"^#{1,6} +(.+?) *$", plain, flags=re.M)}


def test_r19_the_settings_table_says_the_paper_look_is_the_default():
    table = doc(UI_DOC).split("\n### Settings\n")[1].split("\n### ")[0]
    rows = [line.split("|") for line in table.splitlines() if line.startswith("| `look` |")]
    assert [row[2].strip() for row in rows] == ['`"paper"`']


def test_r19_the_earlier_look_is_a_frame_of_links_to_headings_that_exist():
    text = doc(UI_DOC)
    assert text.count("\n## The earlier look\n") == 1
    frame = text.split("\n## The earlier look\n")[1].split("\n## ")[0]
    links = re.findall(r"\]\(([^)]*)\)", frame)
    assert len(links) >= 5
    assert [link for link in links if not (link.startswith("#") and link[1:] in headings(text))] == []


def test_r19_the_five_decisions_stand_in_the_ui_doc():
    decided = doc(UI_DOC).split("\n### What was decided\n")[1].split("\n## ")[0]
    for number in (55, 65, 66, 67, 68):
        assert decided.count(f"\n- **GZ-D-{number:03d}.** ") == 1, number


def test_r19_the_ui_doc_gives_each_color_of_the_phone_page_its_value():
    section = doc(UI_DOC).split("\n## The phone page: adding a page\n")[1].split("\n## ")[0]
    given = re.findall(r"`([A-Z]+)` \((\d+), (\d+), (\d+)\)", " ".join(section.split()))
    assert sorted((name, tuple(map(int, rgb))) for name, *rgb in given) == sorted(
        (name, getattr(layout, name)) for name in PAGE_COLORS)


def test_r19_the_ui_doc_quotes_the_log_lines_of_the_look_as_they_are_logged():
    # The owner searches the box's log for these words.
    text = " ".join(doc(UI_DOC).split())
    assert f"`{WRONG_LOOK}`" in text
    assert f"`{REFUSED}<error type>`" in text


def test_r19_no_doc_still_has_the_old_default_or_the_old_bound():
    names = ["README.md", "agents/IMPLEMENTATION.md"] + sorted(f"docs/{p.name}" for p in (ROOT / "docs").glob("*.md"))
    found = [(name, hit[0]) for name in names for pattern in OLD_DEFAULT + OLD_BOUND
             for hit in re.finditer(pattern, said_now(name), flags=re.I)]
    assert found == []


def test_r19_no_file_of_the_program_the_services_or_the_docs_names_the_malloc_setting():
    files = [ROOT / "setup.py", ROOT / "README.md", ROOT / "agents/IMPLEMENTATION.md"]
    for folder in ("timemachine", "tools", "docs"):
        files += [p for p in (ROOT / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    assert ROOT / "timemachine/bin/trixie/timemachine.service" in files
    named = [str(p.relative_to(ROOT)) for p in files if b"MALLOC_ARENA_MAX" in p.read_bytes()]
    assert named == ["timemachine/memory.py"]  # it only reads it, to leave the owner's own setting alone


def test_r20_the_readme_shows_the_three_pictures_and_no_other():
    text = doc("README.md")
    images = re.findall(r"!\[([^\]]*)\]\(([^)]*)\)", text)
    assert [path for _, path in images] == PICTURES
    assert all(alt.strip() for alt, _ in images)
    assert all((ROOT / path).is_file() for path in PICTURES)
    assert "<img" not in text
    assert "S12-info" not in text
