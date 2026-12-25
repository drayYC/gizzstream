"""Tests of the release of the paper look.

A test is named `test_r<n>_...`. The clock is made up. What an import or a font does at the start of the program is
seen in a fresh interpreter only, because a module once loaded stays; those starts are shared.
"""
import dataclasses
import json
import logging
import subprocess
import sys
import threading

import pytest

from timemachine.ui import app as app_mod
from timemachine.ui import paper, scenes
from timemachine.ui import settings as ui_settings
from timemachine.ui.papermoon import core, motion

from .test_paper_engine import (ROOT, START_PROBE, FakeRestart, MainRun, loaded_with_log, look_tool,  # noqa: F401
                                no_ui_thread_left, process_state, ui_json)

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


@pytest.mark.parametrize("state", NO_OBJECT)
def test_r1_a_file_that_is_missing_or_no_object_gives_paper(tmp_path, caplog, state):
    text, line = NO_OBJECT[state]
    path = ui_json(tmp_path, text)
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


@pytest.mark.parametrize("state", ("no file", "not json", "a list", "null"))
def test_r2_a_save_with_no_object_on_disk_writes_no_look_line(tmp_path, state):
    path = ui_json(tmp_path, NO_OBJECT[state][0])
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

NOW_FILE = '{"look": "now",\n "fps_cap": 17}'
# A file of a box from before the paper look: no `look`, today's scene names and today's frame rate
OLD_FILE = json.dumps({"fps_cap": 20, "bands": {"GratefulDead": {"scenes": list(scenes.SCENES)[:2]}}})


@pytest.fixture(scope="module")
def starts(tmp_path_factory):
    """Real starts of the program side by side: with `"look": "paper"` on disk a good one and one per fault, one
    with `"look": "now"` and one with a file from before the paper look."""
    paper_file = '{"look": "paper",\n "fps_cap": 17}'
    codes = {"good": (ORDER + START_PROBE + "print(json.dumps(order))\n", paper_file)}
    codes.update({name: (fault + START_PROBE, paper_file) for name, (fault, _) in FAULTS.items()})
    codes.update({name: (KEPT + START_PROBE + MENU, text) for name, text in (("now", NOW_FILE), ("old", OLD_FILE))})
    started, seen = {}, {}
    for name, (code, text) in codes.items():
        home = tmp_path_factory.mktemp(name)
        path = ui_json(home, text)
        started[name] = fresh(code, home), path, path.read_bytes()
    for name, (process, path, before) in started.items():
        lines, err = finished(process)
        seen[name] = lines, err, path.read_bytes() == before
    return seen


def test_r6_the_trial_comes_after_the_board_and_before_the_display(starts):
    (result, order), err, _ = starts["good"]
    assert order == ["board", "prepare", "trial", "display", "renderer", "app"]
    assert result["renderer"] == "PaperRenderer" and result["loaded"] and REFUSED not in err


@pytest.mark.parametrize("fault", FAULTS)
def test_r7_a_module_or_a_font_that_is_broken_gives_todays_look(starts, fault):
    (result,), err, untouched = starts[fault]
    line, = [line for line in err.splitlines() if "paper:" in line]  # after the time and the logger's name
    assert line.endswith(" ERROR: timemachine.ui.app " + REFUSED + FAULTS[fault][1])
    assert "Traceback" not in err and "nonexistent" not in err
    assert result["renderer"] == "Renderer" and result["loaded"] and result["threads"] == ["ui-renderer"]
    assert result["interval"] == result["interval_at_start"] == pytest.approx(0.005)
    assert result["frozen"] == 0 and result["frozen_on"] == []
    assert untouched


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
