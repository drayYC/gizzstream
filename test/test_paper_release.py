"""Tests of the release of the paper look.

A test is named `test_r<n>_...`. The clock is made up. What an import or a font does at the start of the program is
seen in a fresh interpreter only, because a module once loaded stays; those starts are shared.
"""
import json
import logging
import subprocess
import sys
import threading

import pytest

from timemachine.ui import app as app_mod
from timemachine.ui import paper
from timemachine.ui import settings as ui_settings
from timemachine.ui.papermoon import core, motion

from .test_paper_engine import (ROOT, START_PROBE, MainRun, no_ui_thread_left, process_state,  # noqa: F401
                                ui_json)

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


@pytest.fixture(scope="module")
def starts(tmp_path_factory):
    """Real starts of the program with `"look": "paper"` on disk, side by side: a good one and one per fault."""
    codes = {"good": ORDER + START_PROBE + "print(json.dumps(order))\n"}
    codes.update({name: fault + START_PROBE for name, (fault, _) in FAULTS.items()})
    started, seen = {}, {}
    for name, code in codes.items():
        home = tmp_path_factory.mktemp(name)
        path = ui_json(home, '{"look": "paper",\n "fps_cap": 17}')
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
