"""The paper engine: today's look must send what it sent before, and the paper look must end in the same pictures.

The harness steps a renderer on a fake clock, with no thread and no sleep, over the real Display and the fake
panel of conftest.py. So a run is the same every time, and two renderers can be compared call by call.
"""
import ast
import functools
import hashlib
import importlib.util
import json
import logging
import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from timemachine.ui import anim, screens, viz
from timemachine.ui import display as display_mod
from timemachine.ui import push
from timemachine.ui import render as render_mod
from timemachine.ui import settings as settings_mod
from timemachine.ui import theme

from . import test_artists_fixes, ui_samples
from .conftest import FakeBlockST7735R, FakeClock, FakePWMLED
from .test_wifi_packaging import _setup_kwargs

ROOT = Path(__file__).resolve().parent.parent
FROZEN = ROOT / "test" / "fixtures" / "paper_engine" / "render_23cd9d8.py"
# git's id of timemachine/ui/render.py at 23cd9d8, written out so that the test needs no git and no history
FROZEN_BLOB = "fe5fb5bbac28a7847870e6b92e725f8a3b87af42"
T0 = 1000.0
MIN_ADVANCE = 1e-6  # a delay of 0 must still move the clock, or a stepped run could stand still


# --- harness ----------------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def no_ui_thread_left():
    """A thread of the UI that outlives its test would draw or send into the next one."""
    before = set(threading.enumerate())
    yield
    left = [t for t in threading.enumerate() if t not in before and t.name.startswith("ui-")]
    for thread in left:
        thread.join(2.0)
    assert not [t.name for t in left if t.is_alive()]


def load_file(path, name):
    """A module loaded from its file; sys.path is put back, as ui_demo.py edits it."""
    before = list(sys.path)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = before
    return module


class TracedLight(FakePWMLED):
    """A light that notes, for each value it is given, the time and how many blocks had reached the panel."""

    def __init__(self, clock, panel):
        self.trace = []
        self._when = lambda: (round(clock() - T0, 6), len(panel.blocks))
        super().__init__(19)

    @property
    def value(self):
        return super().value

    @value.setter
    def value(self, new):
        FakePWMLED.value.fset(self, new)
        self.trace.append((*self._when(), new))


class Stepped:
    """A renderer that is never started: the test calls its rounds and moves the clock between them."""

    def __init__(self, renderer_class, rotation):
        self.clock = FakeClock(T0)
        self.panel = FakeBlockST7735R("fake-spi", rotation=rotation, x_offset=0, y_offset=0, clock=self.clock)
        self.light = TracedLight(self.clock, self.panel)
        self.display = display_mod.Display(
            panel=self.panel, clock=self.clock, light=self.light, upside_down=rotation == 270,
            psychedelic_row=False, bgr=False, brightness=0.8,
        )
        self.problems = []
        self.renderer = renderer_class(
            self.display, clock=self.clock,
            on_slow_scene=lambda *args: self.problems.append(args),
            on_error=lambda *args: self.problems.append(args),
        )

    def run(self, seconds):
        """Every round that falls due in the next `seconds`; the clock ends exactly there."""
        end = self.clock.now + seconds
        while True:
            delay = self.renderer.step()
            if delay is None or self.clock.now + delay >= end:
                break
            self.clock.advance(max(delay, MIN_ADVANCE))
        self.clock.now = end

    def play(self, beats):
        for beat in beats:
            beat.do(self.renderer)
            self.run(beat.seconds)


def tour_beats(rotation):
    """The tour of tools/ui_demo.py with its made-ahead frames all built, so that no builder runs during a run."""
    demo = load_file(ROOT / "tools" / "ui_demo.py", "paper_engine_ui_demo")
    before = list(sys.path)
    try:
        eng = demo.load_engine()
    finally:
        sys.path[:] = before
    eng.ahead = demo.Ahead(eng, rotation)
    try:
        beats = demo.build_tour(eng)
        eng.ahead.wait()
        assert all(holder.finished.is_set() for holder in eng.ahead.made.values())
    finally:
        eng.ahead.builder.stop()
    return beats


def first_difference(old, new):
    """Where two lists of (box, bytes) part, in words; None when they are the same. Keeps bytes out of the report."""
    for i, ((old_box, old_data), (new_box, new_data)) in enumerate(zip(old, new)):
        if old_box != new_box:
            return f"call {i}: box {old_box} became {new_box}"
        if old_data != new_data:
            return f"call {i}: other bytes in box {old_box}"
    return None if len(old) == len(new) else f"{len(old)} calls became {len(new)}"


# --- today's look: the same bytes and boxes -----------------------------------------------------------


@pytest.fixture(scope="module")
def frozen_render():
    return load_file(FROZEN, "render_23cd9d8")


def test_r2_the_frozen_renderer_is_the_one_of_23cd9d8():
    data = FROZEN.read_bytes()
    assert hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == FROZEN_BLOB


@pytest.mark.parametrize("rotation", (90, 270))
def test_r2_the_tour_sends_the_same_blocks_and_light(rotation, frozen_render):
    beats = tour_beats(rotation)
    old, new = (Stepped(module.Renderer, rotation) for module in (frozen_render, render_mod))
    old.play(beats)
    new.play(beats)
    assert not old.problems and not new.problems
    assert len(old.panel.blocks) > 400 and set(old.panel.calls) == {"block"}
    assert first_difference(old.panel.blocks, new.panel.blocks) is None
    assert new.panel.calls == old.panel.calls
    assert old.light.trace and new.light.trace == old.light.trace


# --- the drawing code and fonts, as delivered ---------------------------------------------------------

DESIGN = ROOT / "plans" / "paper-engine" / "design"
PAPERMOON = ROOT / "timemachine" / "ui" / "papermoon"
FONTS = ROOT / "timemachine" / "fonts"
# Every line that may differ from the delivered code: module -> {delivered line: line in the app}. A line is added
# here only with a test that shows the delivered one to be wrong.
ALLOWED_LINES = {
    # from timemachine/ui/papermoon the fonts folder is one level further up than from the design folder
    "core.py": {
        b'FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")':
        b'FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fonts")',
    },
}
# what the drawing code may import besides itself; named one by one, so that a new need is seen
OUTSIDE_IMPORTS = {"collections", "dataclasses", "functools", "hashlib", "math", "os", "re", "time", "unicodedata",
                   "numpy", "PIL"}


def names_in(folder, pattern="*"):
    """The files of a folder; the byte code that an import leaves behind is a folder, so it is not among them."""
    return sorted(path.name for path in folder.glob(pattern) if path.is_file())


def test_r20_each_module_is_the_delivered_one():
    delivered = DESIGN / "papermoon"
    assert names_in(PAPERMOON) == names_in(delivered) and len(names_in(PAPERMOON)) == 29
    assert set(ALLOWED_LINES) <= set(names_in(delivered))
    for name in names_in(delivered):
        lines = (delivered / name).read_bytes().split(b"\n")
        for old, new in ALLOWED_LINES.get(name, {}).items():
            assert lines.count(old) == 1, name
            lines[lines.index(old)] = new
        got = (PAPERMOON / name).read_bytes().split(b"\n")
        differs = [i + 1 for i, pair in enumerate(zip(lines, got)) if pair[0] != pair[1]]
        assert not differs and len(got) == len(lines), f"{name}: lines {differs}, {len(lines)} became {len(got)}"


def test_r20_the_fonts_are_looked_for_where_the_app_keeps_them():
    from timemachine.ui.papermoon import core

    assert core.FONTS == theme.FONTS_DIR == str(FONTS)


def foreign_imports(path):
    """The imports of a module that reach neither a sibling nor one of OUTSIDE_IMPORTS."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    siblings = {module.stem for module in PAPERMOON.glob("*.py")}
    in_functions = {id(node) for function in ast.walk(tree)
                    if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(function)}
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            bad += [alias.name for alias in node.names if alias.name.split(".")[0] not in OUTSIDE_IMPORTS]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                wanted = [node.module.split(".")[0]] if node.module else [alias.name for alias in node.names]
                if node.level > 1 or not siblings.issuperset(wanted):
                    bad.append("." * node.level + (node.module or ", ".join(wanted)))
            elif node.module.split(".")[0] not in OUTSIDE_IMPORTS:
                artpack = (path.name == "gallery.py" and id(node) in in_functions and node.module == "timemachine.ui"
                           and [alias.name for alias in node.names] == ["artpack"])
                if not artpack:
                    bad.append(node.module)
    return bad


def test_r20_the_drawing_code_imports_only_what_it_may():
    modules = sorted(PAPERMOON.glob("*.py"))
    assert modules
    assert {path.name: bad for path in modules if (bad := foreign_imports(path))} == {}


def test_r21_setup_lists_the_package():
    kwargs = _setup_kwargs()
    assert "timemachine.ui.papermoon" in kwargs["packages"]
    assert kwargs["package_dir"]["timemachine.ui.papermoon"] == "timemachine/ui/papermoon"


def test_r21_setup_lists_every_font_and_license():
    listed = [entry for entry in _setup_kwargs()["package_data"]["timemachine"] if entry.startswith("fonts/")]
    present = [f"fonts/{name}" for pattern in ("*.ttf", "*.otf") for name in names_in(FONTS, pattern)]
    present += [f"fonts/licenses/{name}" for name in names_in(FONTS / "licenses")]
    assert sorted(listed) == sorted(present)


@pytest.mark.parametrize("folder, count", (("", 6), ("licenses", 4)))
def test_r21_the_fonts_and_licenses_are_the_delivered_ones(folder, count):
    delivered = DESIGN / "fonts" / folder
    assert len(names_in(delivered)) == count
    for name in names_in(delivered):
        assert (FONTS / folder / name).read_bytes() == (delivered / name).read_bytes(), name


# --- the reference pictures and the tools ---------------------------------------------------------------

TOOLS = ROOT / "tools" / "papermoon"
PICTURES = ROOT / "test" / "reference" / "papermoon"
TOOL_NAMES = ["bench.py", "check.py", "panel.py", "render.py", "samples.py", "soak.py", "strips.py"]
# The only edits of the delivered tools: tool -> [(delivered text, text in the app)], each delivered text once.
REPO_ROOT_PATH = ("(os.path.dirname(HERE), HERE)", "(os.path.dirname(os.path.dirname(HERE)), HERE)")


def moved_imports(*lines):
    """Each delivered line with the drawing code's new name."""
    return [(f"{line}\n", f"{line.replace('from papermoon', 'from timemachine.ui.papermoon')}\n") for line in lines]


ALLOWED_TOOL_EDITS = {
    "bench.py": [
        ("    bash play.sh bench                  on", "    python3 tools/papermoon/bench.py    on"),
        ("    bash play.sh bench --soak 20        the", "    python3 tools/papermoon/bench.py --soak 20   the"),
        ("    python3 tools/bench.py --no-panel   anywhere", "    python3 tools/papermoon/bench.py --no-panel   anywhere"),
        REPO_ROOT_PATH,
        *moved_imports("from papermoon.core import FPS, H, W, to565  # noqa: E402", "    from papermoon import program"),
    ],
    "check.py": [
        ("    python3 tools/check.py states ", "    python3 tools/papermoon/check.py states "),
        ("    python3 tools/check.py bands          ", "    python3 tools/papermoon/check.py bands          "),
        ("    python3 tools/check.py shows [file] ", "    python3 tools/papermoon/check.py shows [file] "),
        ("    python3 tools/check.py bands 0 2 ", "    python3 tools/papermoon/check.py bands 0 2 "),
        REPO_ROOT_PATH,
        *moved_imports(
            "from papermoon import letters, messages, places  # noqa: E402",
            "from papermoon.core import H, W, window  # noqa: E402",
            "from papermoon.dial import dial  # noqa: E402",
            "from papermoon.letters import BOLD, line_box, MON, SONG, TEXT  # noqa: E402",
            "from papermoon.night import Night, View  # noqa: E402",
            "from papermoon.playing import playing  # noqa: E402",
            "from papermoon.record import MR, MX  # noqa: E402",
            "from papermoon.standing import pressed  # noqa: E402",
            "from papermoon.words import fit_place, fit_sign, fit_song, tidy  # noqa: E402",
        ),
    ],
    "panel.py": moved_imports("from papermoon.core import H, W"),
    "render.py": [
        ("    python3 tools/render.py                    writes reference/screens and reference/anim",
         "    python3 tools/papermoon/render.py                    writes test/reference/papermoon/screens and .../anim"),
        ("    python3 tools/render.py --out DIR ", "    python3 tools/papermoon/render.py --out DIR "),
        ("    python3 tools/render.py --compare ", "    python3 tools/papermoon/render.py --compare "),
        ("    python3 tools/render.py --sheet DIR ", "    python3 tools/papermoon/render.py --sheet DIR "),
        ("import argparse\nimport os\nimport sys\n", "import argparse\nimport atexit\nimport os\nimport shutil\nimport sys\n"),
        REPO_ROOT_PATH,
        ("belongs in them\n", "belongs in them\natexit.register(shutil.rmtree, os.environ[\"HOME\"], ignore_errors=True)\n"),
        *moved_imports("from papermoon.core import H, W, panel  # noqa: E402", "from papermoon.letters import font  # noqa: E402"),
        ('REFERENCE = os.path.join(os.path.dirname(HERE), "reference")',
         'REFERENCE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "test", "reference", "papermoon")'),
        ('    bad, n, cells = [], 0, {"screens": [], "anim": []}\n',
         '    bad, n, skipped, cells = [], 0, 0, {"screens": [], "anim": []}\n'),
        ('        im, path, n = stacked(draw()), os.path.join(a.out, folder, name + ".png"), n + 1\n',
         '        path = os.path.join(a.out, folder, name + ".png")\n'
         '        if a.compare and folder == "anim" and not os.path.exists(path):  # only some strips have a reference\n'
         '            skipped += 1\n'
         '            continue\n'
         '        im, n = stacked(draw()), n + 1\n'),
        ("differ' if a.compare else 'drawn'}\")\n",
         "differ' if a.compare else 'drawn'}\")\n"
         "    if a.compare:\n"
         "        print(f\"{skipped} strips without a reference skipped\")\n"),
    ],
    "samples.py": moved_imports(
        "from papermoon import favorites, program",
        "from papermoon.adapter import face",
        "from papermoon.core import FPS",
        "from papermoon.dial import dial",
        "from papermoon.lists import rows",
        "from papermoon.messages import caption, collecting, info, message, qr, volume",
        "from papermoon.motion import Dialer",
        "from papermoon.night import gel_for, Night, View",
        "from papermoon.playing import playing",
        "from papermoon.record import MR, MX, MY, through",
        "from papermoon.trip import hold, travel, Trip",
    ),
    "soak.py": [
        ("    python3 tools/soak.py scenes 60            every", "    python3 tools/papermoon/soak.py scenes 60            every"),
        ("    python3 tools/soak.py scenes 60 liquid,sea ", "    python3 tools/papermoon/soak.py scenes 60 liquid,sea "),
        ("    python3 tools/soak.py hands 60             random",
         "    python3 plans/paper-engine/design/tools/soak.py hands 60   random"),
        ("run: python3 tools/soak.py hands 60 7", "run: python3 tools/papermoon/soak.py scenes 60 liquid 7"),
        ("sys.path[:0] = [os.path.dirname(HERE), HERE]", "sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), HERE]"),
        *moved_imports("from papermoon import program  # noqa: E402", "from papermoon.night import Night, View  # noqa: E402",
                       "from papermoon.record import MR, MX, MY, through  # noqa: E402"),
        ("    import hands as X\n",
         "    try:\n"
         "        import hands as X\n"
         "    except ModuleNotFoundError:  # it drives the whole design and is not part of the app\n"
         '        sys.exit("soak.py hands needs hands.py, which stays in the design folder: "\n'
         '                 "python3 plans/paper-engine/design/tools/soak.py hands 60")\n'),
    ],
    "strips.py": [
        REPO_ROOT_PATH,
        *moved_imports(
            "from papermoon import favorites, gallery, motion, program  # noqa: E402",
            "from papermoon.core import FPS  # noqa: E402",
            "from papermoon.lists import rows  # noqa: E402",
            "from papermoon.messages import caption, collecting, message, volume  # noqa: E402",
            "from papermoon.motion import Dialer  # noqa: E402",
            "from papermoon.playing import playing  # noqa: E402",
            "from papermoon.record import MR, MX, MY, through  # noqa: E402",
            "from papermoon.trip import Trip, hold  # noqa: E402",
        ),
    ],
}


def test_r22_the_reference_pictures_are_the_delivered_ones():
    for folder, count in (("screens", 111), ("anim", 12)):
        delivered = DESIGN / "reference" / folder
        assert names_in(PICTURES / folder) == names_in(delivered) and len(names_in(delivered)) == count
        for name in names_in(delivered):
            assert (PICTURES / folder / name).read_bytes() == (delivered / name).read_bytes(), name


def test_r23_the_tools_differ_from_the_delivered_ones_only_as_listed():
    assert names_in(TOOLS) == TOOL_NAMES and sorted(ALLOWED_TOOL_EDITS) == TOOL_NAMES
    for name, edits in ALLOWED_TOOL_EDITS.items():
        wanted = (DESIGN / "tools" / name).read_text(encoding="utf-8")
        for old, new in edits:
            assert wanted.count(old) == 1, f"{name}: {old!r}"
            wanted = wanted.replace(old, new)
        assert (TOOLS / name).read_text(encoding="utf-8").split("\n") == wanted.split("\n"), name


def test_r23_the_data_is_the_delivered_data():
    delivered = DESIGN / "tools" / "data"
    assert names_in(TOOLS / "data") == names_in(delivered) and len(names_in(delivered)) == 5
    for name in names_in(delivered):
        assert (TOOLS / "data" / name).read_bytes() == (delivered / name).read_bytes(), name


def left_behind():
    """What a tool could leave in the repo: every file and folder where it lies or writes, without byte code."""
    places = [ROOT, *(p for folder in (TOOLS, PICTURES) for p in (folder, *folder.rglob("*")) if p.is_dir())]
    return sorted(str(p) for folder in places for p in folder.iterdir() if p.name != "__pycache__")


@pytest.fixture(scope="module")
def tool_runs(tmp_path_factory):
    """Every tool in its shortest form, all side by side, each with a home and a temporary folder of its own.

    Only subprocesses: render.py changes HOME when imported and soak.py numpy's error settings.
    """
    blocked = tmp_path_factory.mktemp("blocked") / "a_file"
    blocked.write_text("in the way of a folder")
    commands = {
        "compare": ("render.py", "--compare"),
        "render error": ("render.py", "S04b-dial", "--sheet", str(blocked)),
        "states": ("check.py", "states"),
        "scenes": ("soak.py", "scenes", "0.01", "tiedye"),
        "hands": ("soak.py", "hands", "1"),
        "strips": ("strips.py",),
        "bench": ("bench.py", "--help"),  # imports panel.py
    }
    before = left_behind()
    started, runs = {}, {}
    try:
        for key, (tool, *arguments) in commands.items():
            home, tmp = tmp_path_factory.mktemp("home"), tmp_path_factory.mktemp("tmp")
            env = dict(os.environ, HOME=str(home), TMPDIR=str(tmp), PYTHONDONTWRITEBYTECODE="1")
            env.pop("PYTHONPATH", None)  # the tool finds the app by itself
            process = subprocess.Popen([sys.executable, str(TOOLS / tool), *arguments], cwd=home, env=env,
                                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            started[key] = process, home, tmp
        for key, (process, home, tmp) in started.items():
            out = process.communicate(timeout=60)[0]
            runs[key] = process.returncode, out, sorted(p.name for folder in (home, tmp) for p in folder.iterdir())
    finally:
        for process, _, _ in started.values():
            if process.poll() is None:
                process.kill()
                process.wait()
    runs["repo"] = before, left_behind()
    return runs


def test_r22_every_picture_redraws(tool_runs):
    assert ui_samples.raqm_problem() is None, ui_samples.RAQM_MESSAGE
    code, out, _ = tool_runs["compare"]
    assert code == 0, out
    assert out.splitlines() == ["123 compared, 0 differ", "44 strips without a reference skipped"]


def test_r22_every_state_can_be_read(tool_runs):
    assert ui_samples.raqm_problem() is None, ui_samples.RAQM_MESSAGE
    code, out, _ = tool_runs["states"]
    assert code == 0 and " 0 problems" in out, out


@pytest.mark.parametrize("run, says", (("scenes", "0 kinds of problem"), ("strips", ""), ("bench", "--no-panel")))
def test_r23_each_tool_runs_from_its_new_place(tool_runs, run, says):
    code, out, _ = tool_runs[run]
    assert code == 0 and says in out, out


def test_r23_soak_hands_names_the_design_folder(tool_runs):
    code, out, _ = tool_runs["hands"]
    assert code == 1 and "plans/paper-engine/design/tools/soak.py hands" in out and "Traceback" not in out, out


def test_r23_no_tool_leaves_anything_behind(tool_runs):
    code, out, _ = tool_runs["render error"]
    assert code == 1 and "FileExistsError" in out, out
    before, after = tool_runs["repo"]
    assert after == before
    assert {key: run[2] for key, run in tool_runs.items() if key != "repo" and run[2]} == {}


def test_r26_the_old_pin_allows_exactly_the_new_pictures():
    delivered = {f"papermoon/{p.relative_to(DESIGN / 'reference').as_posix()}" for p in (DESIGN / "reference").rglob("*.png")}
    assert len(delivered) == 123
    assert {name for name in test_artists_fixes.REDRAWN if name.startswith("papermoon/")} == delivered


# --- the settings of the paper look ---------------------------------------------------------------------


def ui_json(tmp_path, data=None):
    """The path of a ui.json under tmp_path as HOME would have it; written when `data` is given."""
    path = tmp_path / ".gizzstream" / "ui.json"
    path.parent.mkdir(exist_ok=True)
    if data is not None:
        path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def loaded_with_log(path, caplog):
    caplog.clear()
    with caplog.at_level(logging.INFO, logger=settings_mod.logger.name):
        loaded = settings_mod.load(path)
    return loaded, [record.getMessage() for record in caplog.records]


@pytest.mark.parametrize("data, look, lines", (
    ({"look": "paper"}, "paper", 0), ({"look": "now"}, "now", 0), ({}, "paper", 0),
    ({"look": "Paper"}, "paper", 1), ({"look": "paper "}, "paper", 1), ({"look": True}, "paper", 1),
    ({"look": None}, "paper", 1),
))
def test_r17_the_look_is_now_only_for_that_exact_text(tmp_path, caplog, data, look, lines):
    loaded, logged = loaded_with_log(ui_json(tmp_path, data), caplog)
    assert loaded.look == look
    assert len(logged) == lines and all("look" in line for line in logged)


@pytest.mark.parametrize("data, fps, lines", (
    ({}, 30, 0), ({"paper_fps": 1}, 1, 0), ({"paper_fps": 30}, 30, 0), ({"paper_fps": 12}, 12, 0),
    ({"paper_fps": 0}, 30, 1), ({"paper_fps": 31}, 30, 1), ({"paper_fps": 20.5}, 30, 1), ({"paper_fps": True}, 30, 1),
    ({"paper_fps": "20"}, 30, 1), ({"paper_fps": None}, 30, 1),
))
def test_r17_paper_fps_is_a_whole_number_from_1_to_30(tmp_path, caplog, data, fps, lines):
    loaded, logged = loaded_with_log(ui_json(tmp_path, data), caplog)
    assert loaded.paper_fps == fps and loaded.fps_cap == 20
    assert len(logged) == lines and all("paper_fps" in line for line in logged)


def saved(settings, path):
    assert settings_mod.save(settings, path) is True
    return json.loads(path.read_text())


def paper_lines(data):
    return {key: data[key] for key in ("look", "paper_fps") if key in data}


def test_r17_a_save_with_no_file_writes_neither_line(tmp_path):
    path = ui_json(tmp_path)
    assert paper_lines(saved(settings_mod.Settings(look="paper", paper_fps=12), path)) == {}
    assert "look" not in settings_mod.SETTING_KEYS and "paper_fps" not in settings_mod.SETTING_KEYS


@pytest.mark.parametrize("lines", ({"look": "paper", "paper_fps": 24}, {"look": "Paper", "paper_fps": 99},
                                   {"look": "now"}, {"paper_fps": None}))
def test_r17_a_save_keeps_the_lines_as_written_also_after_a_toggle(tmp_path, lines):
    path = ui_json(tmp_path, {**lines, "mine": 1})
    loaded = settings_mod.load(path)
    assert saved(loaded, path) == {**lines, "mine": 1}
    loaded.visuals = False
    assert saved(loaded, path) == {**lines, "mine": 1, "visuals": False}


def test_r17_a_toggle_while_the_app_runs_does_not_undo_what_changed_on_disk(tmp_path):
    path = ui_json(tmp_path, {"visuals": True})
    running = settings_mod.load(path)
    path.write_text(json.dumps({"visuals": True, "look": "paper", "paper_fps": 15}))  # added under the app
    running.visuals = False
    assert saved(running, path) == {"visuals": False, "look": "paper", "paper_fps": 15}
    running = settings_mod.load(path)
    path.write_text(json.dumps({"visuals": False}))  # and taken away again
    running.tour = True
    assert saved(running, path) == {"visuals": False, "tour": True}


def test_r17_a_save_after_the_file_is_gone_keeps_the_lines_it_was_loaded_with(tmp_path):
    path = ui_json(tmp_path, {"look": "paper", "paper_fps": 15})
    loaded = settings_mod.load(path)
    path.unlink()
    assert saved(loaded, path) == {"look": "paper", "paper_fps": 15}


def test_r17_a_file_broken_while_the_app_runs_is_set_aside_first(tmp_path):
    path = ui_json(tmp_path, {"look": "paper"})
    loaded = settings_mod.load(path)
    path.write_text('{"look": "now",')
    assert saved(loaded, path) == {"look": "paper"}
    assert (path.parent / "ui.json.broken").read_text() == '{"look": "now",'


# --- a band's gel -----------------------------------------------------------------------------------------

GEL = [[255, 255, 255], [0, 0, 0], [1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12], [13, 14, 15]]


def test_r18_a_good_gel_is_kept_and_changes_nothing_in_todays_look(tmp_path, caplog):
    before = theme.band("Phish", {})
    loaded, logged = loaded_with_log(ui_json(tmp_path, {"bands": {"Phish": {"gel": GEL}}}), caplog)
    assert loaded.bands == {"Phish": {"gel": GEL}} and logged == []
    assert theme.band("Phish", loaded.bands) == before


@pytest.mark.parametrize("gel", (
    GEL[:6], GEL + [GEL[0]], GEL[:6] + [[0, 0, 256]], GEL[:6] + [[0, -1, 0]], GEL[:6] + [[0, 1.0, 0]],
    GEL[:6] + [[True, 0, 0]], GEL[:6] + [[0, 0]], "gel", None,
))
def test_r18_a_bad_gel_is_dropped_whole_and_the_other_fields_stay(tmp_path, caplog, gel):
    loaded, logged = loaded_with_log(ui_json(tmp_path, {"bands": {"Phish": {"gel": gel, "name": "Osees"}}}), caplog)
    assert loaded.bands == {"Phish": {"name": "Osees"}}
    assert logged == ["ui.json: bands field Phish.gel is not valid; dropped"]


def test_r18_the_settings_do_not_import_the_drawing_code():
    assert "papermoon" not in Path(settings_mod.__file__).read_text(encoding="utf-8")


# --- tools/ui_look.py -------------------------------------------------------------------------------------

LOOK_TOOL = ROOT / "tools" / "ui_look.py"


class FakeRestart:
    """In place of subprocess.run: a test never restarts anything."""

    def __init__(self, code=0, error=None):
        self.code, self.error, self.calls = code, error, []

    def __call__(self, command, check):
        self.calls.append(command)
        if self.error:
            raise self.error
        return subprocess.CompletedProcess(command, self.code)


@pytest.fixture
def look_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    return load_file(LOOK_TOOL, "ui_look_under_test")


def test_r24_paper_and_back_keeps_every_other_key_in_its_order(tmp_path, look_tool, capsys):
    other = {"visuals": False, "zz": [1, {"a": "b"}], "look": "Paper", "brightness": "x"}
    path = ui_json(tmp_path, other)
    path.chmod(0o640)
    run = FakeRestart()
    assert look_tool.main(["paper"], run=run) == 0
    assert list(json.loads(path.read_text()).items()) == [kept for kept in other.items() if kept[0] != "look"]
    assert capsys.readouterr().out == "look: paper -> paper\nrestarted\n"
    assert look_tool.main(["paper", "--fps", "24"], run=run) == 0
    assert json.loads(path.read_text()) == {"visuals": False, "zz": [1, {"a": "b"}], "brightness": "x", "paper_fps": 24}
    assert look_tool.main(["paper"], run=run) == 0  # without --fps the rate that is there stays
    assert json.loads(path.read_text())["paper_fps"] == 24
    capsys.readouterr()
    assert look_tool.main(["now"], run=run) == 0
    assert list(json.loads(path.read_text())) == ["visuals", "zz", "brightness", "look"]
    assert capsys.readouterr().out == "look: paper -> now\nrestarted\n"
    assert run.calls == [look_tool.RESTART] * 4
    assert path.stat().st_mode & 0o777 == 0o640
    assert [p.name for p in path.parent.iterdir()] == ["ui.json"]


def test_r24_with_no_file_now_makes_one_and_paper_does_not(tmp_path, look_tool, capsys):
    path = tmp_path / ".gizzstream" / "ui.json"
    assert look_tool.main(["paper", "--no-restart"], run=FakeRestart()) == 0
    assert not path.parent.exists()
    assert look_tool.main(["now", "--no-restart"], run=FakeRestart()) == 0
    assert json.loads(path.read_text()) == {"look": "now"}
    assert look_tool.main(["paper", "--fps", "1", "--no-restart"], run=FakeRestart()) == 0
    assert json.loads(path.read_text()) == {"paper_fps": 1}
    assert capsys.readouterr().out.splitlines()[-2:] == [
        "look: now -> paper", "not restarted; the new look starts at the next restart"]


def test_r24_a_linked_file_stays_a_link(tmp_path, look_tool):
    real = tmp_path / "mine.json"
    real.write_text("{}")
    path = ui_json(tmp_path)
    path.symlink_to(real)
    assert look_tool.main(["paper", "--no-restart"]) == 0
    assert path.is_symlink() and json.loads(real.read_text()) == {}


@pytest.mark.parametrize("text", ("{not json", "[1, 2]", "", "null", b"\xff\xfe\x00"))
def test_r24_a_broken_file_is_left_as_it_is(tmp_path, look_tool, capsys, text):
    path = ui_json(tmp_path)
    data = text if isinstance(text, bytes) else text.encode()
    path.write_bytes(data)
    run = FakeRestart()
    assert look_tool.main(["paper"], run=run) == 2
    assert path.read_bytes() == data and run.calls == []
    assert "nothing was changed" in capsys.readouterr().err


@pytest.mark.parametrize("argv", ([], ["gizz"], ["paper", "--fps", "0"], ["paper", "--fps", "31"],
                                  ["paper", "--fps", "20.5"], ["paper", "--fps"], ["now", "--fps", "20"]))
def test_r24_bad_arguments_write_nothing(tmp_path, look_tool, argv):
    path = ui_json(tmp_path, '{"look": "paper"}')
    run = FakeRestart()
    assert look_tool.main(argv, run=run) == 2
    assert path.read_text() == '{"look": "paper"}' and run.calls == []


@pytest.mark.parametrize("fails", ("open", "replace"))
def test_r24_a_file_it_cannot_read_or_write_is_left_as_it_is(tmp_path, monkeypatch, look_tool, capsys, fails):
    path = ui_json(tmp_path, "{}")
    run = FakeRestart()

    def deny(*args, **kwargs):
        raise PermissionError(13, "no")

    with monkeypatch.context() as patch:
        patch.setattr(*(("builtins.open",) if fails == "open" else (os, "replace")), deny)
        assert look_tool.main(["paper"], run=run) == 2
    assert path.read_text() == "{}" and run.calls == []
    assert [p.name for p in path.parent.iterdir()] == ["ui.json"]
    assert "nothing was changed" in capsys.readouterr().err


@pytest.mark.parametrize("run", (FakeRestart(code=1), FakeRestart(error=FileNotFoundError())))
def test_r24_a_refused_restart_exits_1_with_the_file_written(tmp_path, look_tool, capsys, run):
    ui_json(tmp_path, {"look": "paper"})  # `paper` makes no file, so one is there for it to write
    assert look_tool.main(["paper"], run=run) == 1
    assert json.loads(ui_json(tmp_path).read_text()) == {}
    assert "install_service.sh" in capsys.readouterr().err


def test_r24_the_restart_is_the_one_of_ui_switch(look_tool):
    assert look_tool.RESTART == load_file(ROOT / "tools" / "ui_switch.py", "ui_switch_for_ui_look").RESTART


def test_r24_the_tool_imports_the_standard_library_only():
    names = set()
    for node in ast.walk(ast.parse(LOOK_TOOL.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            names.add(node.module.split(".")[0])
    assert names <= set(sys.stdlib_module_names)


# --- finished RGB565 pictures (`Frame.packed`) --------------------------------------------------------------

# every way of sending; a second renderer class is added here and runs the same cases
RENDERERS = (render_mod.Renderer, push.PaperRenderer)
BOXES = ((10, 20, 30, 40), (100, 90, 20, 10))
BAR_TEXT = "Hold to sleep"
BAR_ROWS = 17


@pytest.fixture(params=RENDERERS, ids=lambda cls: cls.__name__)
def stepped(request):
    return Stepped(request.param, 90)


def noise(seed):
    return np.random.default_rng(seed).integers(0, 1 << 16, (128, 160), dtype=np.uint16)


def dithered_picture(seed):
    """A smooth picture as the paper look's drawing code finishes it."""
    from timemachine.ui.papermoon import core

    y, x = np.mgrid[0:128, 0:160]
    return core.to565(np.dstack([x + seed * 40, y * 2 - seed * 20, (x + y) / 2 + seed * 10]) % 256)


KINDS = pytest.mark.parametrize("make", (noise, dithered_picture), ids=("noise", "to565"))


class Packed:
    """A request whose frames are finished pictures, all of them drawn into one array as a run may do."""

    after = None

    def __init__(self, *pictures, push=anim.WHOLE, order=">u2"):
        self.name = "Packed"
        self.pictures, self.push = pictures, push
        self.buffer = np.zeros(pictures[0].shape, np.asarray(pictures[0]).dtype.newbyteorder(order))

    def start(self, shared):
        request = self

        class Run:
            rate, length = 20.0, len(request.pictures)

            def frame(self, i):
                request.buffer[...] = request.pictures[i]
                return anim.Frame(None, request.push, packed=request.buffer)

        return Run()


class Broken(Packed):
    """A packed frame that is no 128 x 160 array of unsigned 16-bit values."""

    def __init__(self, bad):
        self.name, self.bad = "Broken", bad

    def start(self, shared):
        bad = self.bad

        class Run:
            rate, length = 20.0, 1

            def frame(self, i):
                return anim.Frame(None, packed=bad)

        return Run()


def plain(rgb=(200, 90, 30)):
    image = Image.new("RGB", (160, 128), rgb)
    return anim.Static("Plain", lambda: image)


def levels(packed):
    """The picture a panel shows for these values."""
    from timemachine.ui.papermoon import core

    return Image.fromarray(core.from565(packed), "RGB")


def dithered(image):
    return display_mod.pack565(viz.to_panel(image))


def under_bar(packed, frac=1.0):
    """`packed` with a hold bar over it: what the bar changed is dithered, everything else is as given."""
    base = levels(packed)
    barred = screens.hold_bar(base, BAR_TEXT, frac)
    changed = (np.asarray(barred) != np.asarray(base)).any(axis=2)
    want = np.array(packed, ">u2")
    want[changed] = dithered(barred)[changed]
    assert changed.any() and not changed[BAR_ROWS:].any()
    return want


def shows(stepped, want):
    got = stepped.panel.picture
    assert np.array_equal(got, want), f"{int((got != want).sum())} pixels differ"


def panel_takes_nothing(stepped, broken=True):
    stepped.panel.block_error = stepped.panel.image_error = OSError("spi") if broken else None


@KINDS
@pytest.mark.parametrize("order", ("<u2", ">u2"))
@pytest.mark.parametrize("push", (anim.WHOLE, anim.ROWS, BOXES), ids=("whole", "rows", "boxes"))
def test_r14_the_panel_gets_the_array_whatever_push_says(stepped, make, order, push):
    request = Packed(make(1), make(2), push=push, order=order)
    stepped.renderer.post(request)
    stepped.run(0.01)
    shows(stepped, make(1))
    stepped.run(0.2)
    shows(stepped, make(2))
    assert not stepped.problems


def test_r14_a_picture_given_beside_the_array_is_not_used(stepped):
    given = noise(1)

    class Both(Packed):
        def start(self, shared):
            class Run:
                rate, length = 20.0, 1

                def frame(self, i):
                    return anim.Frame(Image.new("RGB", (160, 128), "red"), packed=given)

            return Run()

    stepped.renderer.post(Both(given))
    stepped.run(0.1)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(1.0)
    shows(stepped, under_bar(given))


@KINDS
@pytest.mark.parametrize("order", ("<u2", ">u2"))
def test_r14_a_hold_bar_dithers_only_what_it_changed_and_release_brings_the_rows_back(stepped, make, order):
    picture = make(1)
    request = Packed(picture, order=order)
    stepped.renderer.post(request)
    stepped.run(0.1)
    request.buffer[...] = 0  # the run draws on: the renderer has its own copy
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(1.0)
    shows(stepped, under_bar(picture))
    stepped.renderer.release()
    stepped.run(0.1)
    shows(stepped, picture)
    assert not stepped.problems


@KINDS
def test_r14_frames_drawn_under_the_hold_bar_keep_their_pixels(stepped, make):
    # posted with a hold in the same round: the first frame is drawn with the bar already filling
    stepped.renderer.post(Packed(make(1), make(2), make(3), push=BOXES))
    stepped.renderer.hold(BAR_TEXT)
    stepped.clock.advance(0.001)
    stepped.run(0.01)
    assert np.array_equal(stepped.panel.picture[BAR_ROWS:], make(1)[BAR_ROWS:])
    stepped.run(1.0)
    shows(stepped, under_bar(make(3)))
    assert not stepped.problems


@KINDS
@pytest.mark.parametrize("held", (False, True), ids=("plain", "held"))
def test_r14_a_failed_push_is_sent_again_exactly(stepped, make, held):
    picture = make(2)
    request = Packed(picture)
    stepped.renderer.post(plain())
    stepped.run(0.5)
    if held:
        stepped.renderer.hold(BAR_TEXT)
        stepped.run(1.0)
    panel_takes_nothing(stepped)
    stepped.renderer.post(request)
    if held:
        stepped.renderer.hold(BAR_TEXT)
    stepped.run(0.5)
    request.buffer[...] = 0
    panel_takes_nothing(stepped, False)
    stepped.run(1.5)
    shows(stepped, under_bar(picture) if held else picture)


@KINDS
def test_r14_a_bar_the_panel_refused_is_sent_again_over_the_exact_picture(stepped, make):
    stepped.renderer.post(Packed(make(1)))
    stepped.run(0.5)
    panel_takes_nothing(stepped)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(0.6)
    panel_takes_nothing(stepped, False)
    stepped.run(1.5)
    shows(stepped, under_bar(make(1)))


@KINDS
def test_r14_release_while_the_panel_takes_nothing_owes_the_exact_picture(stepped, make):
    stepped.renderer.post(Packed(make(1)))
    stepped.run(0.5)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(1.0)
    panel_takes_nothing(stepped)
    stepped.renderer.release()
    stepped.run(0.1)
    panel_takes_nothing(stepped, False)
    stepped.run(1.5)
    shows(stepped, make(1))


def blends(stepped, old, new):
    """The three pictures of a crossfade, as they come to the panel from a post made now."""
    for n, seconds in enumerate((0.01, 0.05, 0.05)):
        stepped.run(seconds)
        shows(stepped, dithered(Image.blend(old, new, (n + 1) / 4)))


@KINDS
def test_r14_a_crossfade_in_blends_the_levels_and_then_shows_the_exact_frame(stepped, make):
    picture = make(1)
    request = Packed(picture, make(2))
    stepped.renderer.post(plain())
    stepped.run(0.5)
    stepped.renderer.post(request)
    old = plain().draw()
    stepped.renderer.step()
    request.buffer[...] = 0  # frame 0 is made before the blends, and drawn after them
    blends(stepped, old, levels(picture))
    stepped.run(0.05)
    shows(stepped, picture)
    stepped.run(0.1)
    shows(stepped, make(2))
    assert not stepped.problems


@KINDS
def test_r14_a_crossfade_out_blends_from_the_levels(stepped, make):
    picture = make(1)
    stepped.renderer.post(Packed(picture))
    stepped.run(0.5)
    new = plain()
    stepped.renderer.post(new)
    blends(stepped, levels(picture), new.draw())
    stepped.run(0.1)
    shows(stepped, dithered(new.draw()))
    assert not stepped.problems


BAD_ARRAYS = {
    "short": np.zeros((127, 160), np.uint16),
    "portrait": np.zeros((160, 128), np.uint16),
    "flat": np.zeros(128 * 160, np.uint16),
    "signed": np.zeros((128, 160), np.int16),
    "bytes": np.zeros((128, 160), np.uint8),
    "wide": np.zeros((128, 160), np.uint32),
}


@pytest.mark.parametrize("bad", BAD_ARRAYS.values(), ids=BAD_ARRAYS)
@pytest.mark.parametrize("fading", (False, True), ids=("plain", "fading"))
def test_r14_a_wrong_array_is_a_drawing_error(stepped, bad, fading):
    good = plain() if fading else Packed(noise(1))  # another kind of request crossfades
    stepped.renderer.post(good)
    stepped.run(0.5)
    before = stepped.panel.picture.copy()
    stepped.renderer.post(Broken(bad))
    stepped.run(1.5)
    assert [(name, type(error)) for name, error in stepped.problems] == [("Broken", ValueError)]
    shows(stepped, before)
    stepped.renderer.hold(BAR_TEXT)  # the last good picture is still the one under the bar
    stepped.run(1.0)
    assert np.array_equal(stepped.panel.picture[BAR_ROWS:], before[BAR_ROWS:])


def test_r14_a_wrong_first_array_shows_the_trouble_notice(stepped):
    stepped.renderer.post(Broken(BAD_ARRAYS["short"]))
    stepped.run(0.5)
    notice = screens.notice("Screen trouble", "Could not draw this screen", "Turn the box off and on.")
    shows(stepped, dithered(notice))


# --- the speeds: any number of steps ------------------------------------------------------------------

# name -> (limits for going down, limits for going up), seconds: today's three steps and the paper look's four
LIMITS = {
    "today": ((None, 0.035, 0.055), (None, 0.030, 0.050)),
    "paper": ((None, 0.031, 0.045, 0.060), (None, 0.026, 0.038, 0.052)),
}
STEP_LIMITS = [pytest.param(*LIMITS[name], i, id=f"{name}-{i}") for name in LIMITS for i in range(1, len(LIMITS[name][0]))]
EITHER = pytest.mark.parametrize("down, up", LIMITS.values(), ids=LIMITS)
NEAR = 1e-6  # seconds, to either side of a limit


def fed(tiers, cost, seconds, start=0.0, spent=0.01):
    """Frames ten a second, each `spent` seconds from start to end and of the given cost; the steps moved to."""
    moves = []
    for n in range(int(seconds * 10)):
        moved = tiers.add(start + n / 10, start + n / 10 + spent, cost)
        if moved is not None:
            moves.append(moved[0])
    return moves


def test_r15_todays_values_are_the_defaults():
    renderer = render_mod.Renderer
    assert (renderer.STEPS, renderer.DOWN, renderer.UP, renderer.FASTEST) == ((20, 15, 10), *LIMITS["today"], 20)
    assert (render_mod.TIERS, render_mod.SLOW_DOWN, render_mod.SPEED_UP) == (renderer.STEPS, renderer.DOWN, renderer.UP)


@pytest.mark.parametrize("down, up, i", STEP_LIMITS)
def test_r15_over_a_limit_goes_down_and_under_it_does_not(down, up, i):
    for cost, step in ((down[i] + NEAR, i), (down[i] - NEAR, i - 1)):
        tiers = render_mod._Tiers(down, up)
        assert fed(tiers, cost, 4.0) == ([step] if step else [])
        assert tiers.index == step


@pytest.mark.parametrize("down, up, i", STEP_LIMITS)
def test_r15_under_a_limit_goes_up_and_over_it_does_not(down, up, i):
    for cost, moves in ((up[i] - NEAR, [i - 1]), (up[i] + NEAR, [])):
        tiers = render_mod._Tiers(down, up)
        tiers.index = i
        assert fed(tiers, cost, 4.9) == []  # not before it has kept up for long enough
        tiers.reset()
        assert fed(tiers, cost, 7.0) == moves


@EITHER
def test_r15_goes_down_several_steps_at_once_and_up_one_at_a_time(down, up):
    tiers = render_mod._Tiers(down, up)
    lowest = len(down) - 1
    assert fed(tiers, down[-1] + NEAR, 3.0) == [lowest]
    assert fed(tiers, 0.001, 6.0 * lowest, start=3.0) == list(range(lowest - 1, -1, -1))


def test_r15_a_given_cost_stands_for_the_time_the_frame_took():
    down, up = LIMITS["paper"]
    measured, given = (render_mod._Tiers(down, up) for _ in range(2))
    assert fed(measured, None, 4.0, spent=0.036) == [1]  # no cost given: from start to end
    assert fed(given, 0.025, 4.0, spent=0.036) == []  # 25 ms to draw beside 11 ms to send


def test_r15_todays_three_steps_move_as_before(frozen_render):
    rng = np.random.default_rng(15)
    old, new = frozen_render._Tiers(), render_mod._Tiers()
    now, seen = 0.0, set()
    for stretch in range(300):
        name, moves_tier = f"animation {rng.integers(3)}", bool(rng.integers(8))
        old.enter(name, moves_tier)
        new.enter(name, moves_tier)
        cost = rng.uniform(0.02, 0.07)
        for _ in range(int(rng.integers(5, 150))):
            started = now + (0.6 if rng.integers(100) == 0 else 0.01)  # now and then a pause
            now = started + max(0.0, cost + rng.uniform(-0.004, 0.004))
            moved = new.add(started, now)
            assert moved == old.add(started, now) and new.index == old.index
            if moved is not None:
                seen.add(moved[0])
    assert seen == {0, 1, 2}


def test_r15_a_renderer_with_other_steps_runs_at_them():
    class Faster(render_mod.Renderer):
        STEPS, FASTEST = (30, 20, 15, 10), 30
        DOWN, UP = LIMITS["paper"]

    display = Stepped(render_mod.Renderer, 90).display
    assert Faster(display, fps_cap=30).stats()["tier"] == 30
    assert Faster(display, fps_cap=12).stats()["tier"] == 12
    assert render_mod.Renderer(display, fps_cap=30).stats()["tier"] == 20
    renderer = Faster(display, fps_cap=30)
    fed(renderer._tiers, 0.061, 3.0)
    assert renderer._fps() == 10


# --- the sending thread -------------------------------------------------------------------------------------

LIMIT = 5.0  # seconds a test waits at most for what another thread does; it ends as soon as that happens


def picture(number):
    """A whole picture that can be told apart from the others by its number."""
    return np.full((128, 160), number, ">u2")


def wait_until(done):
    end = time.monotonic() + LIMIT
    while not done():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.002)


def run_rounds(clock, round_, seconds):
    """Every round of a Pusher that falls due in the next `seconds` of the fake clock."""
    end = clock.now + seconds
    while True:
        delay = round_()
        if delay is None or clock.now + delay >= end:
            break
        clock.advance(max(delay, MIN_ADVANCE))
    clock.now = end


class SendDisplay:
    """The calls `ui-push` makes, in order, with pictures by their number.

    `refused` holds the numbers the panel does not take. `faults[name]` holds the errors the next calls of that
    name raise, one each. `check` is run inside every call.
    """

    def __init__(self):
        self.log, self.threads = [], set()
        self.refused, self.faults, self.gates = set(), {}, {}
        self.check = lambda: None

    def _call(self, name, *args):
        self.check()
        self.threads.add(threading.current_thread().name)
        if name != "tick":
            self.log.append((name, *args))
        if self.faults.get(name):
            raise self.faults[name].pop(0)

    def push(self, data, x, y, w, h):
        assert (x, y, w, h) == (0, 0, 160, 128)
        number = int(data[0, 0])
        gate = self.gates.pop(number, None)
        if gate is not None:
            entered, release = gate
            entered.set()
            assert release.wait(LIMIT)
        self._call("push", number)
        return number not in self.refused

    def fade(self, to, seconds):
        self._call("fade", to)

    def tick(self):
        self._call("tick")
        return None

    @property
    def pushes(self):
        return [entry[1] for entry in self.log if entry[0] == "push"]

    @property
    def fades(self):
        return [entry[1] for entry in self.log if entry[0] == "fade"]

    @contextmanager
    def holding(self, number):
        """The panel keeps picture `number` in its push until the event is set, at the latest at the end."""
        entered, release = self.gates[number] = threading.Event(), threading.Event()
        try:
            yield entered, release
        finally:
            release.set()


class Sending:
    """A Pusher that is not started, on a fake clock unless another is given: `send` sends at once."""

    def __init__(self, clock=None):
        self.clock = clock or FakeClock(T0)
        self.display = SendDisplay()
        self.results, self.shown = [], []
        self.pusher = push.Pusher(self.display, self.clock, lambda *result: self.results.append(result), self.shown.append)

    def run(self, seconds):
        run_rounds(self.clock, self.pusher.round, seconds)


@pytest.fixture
def started(monkeypatch):
    """A started Pusher on the real clock. A wait in `send` that has to run out is short."""
    monkeypatch.setattr(push, "SEND_WAIT", 0.01)
    sending = Sending(clock=time.monotonic)
    sending.pusher.start()
    try:
        yield sending
    finally:
        for _, release in sending.display.gates.values():
            release.set()
        sending.pusher.finish()
        assert sending.pusher.join(LIMIT)


def on_a_thread(call):
    """(thread, results): `call` running on a thread of its own, its result appended when it returns."""
    results = []
    thread = threading.Thread(target=lambda: results.append(call()), daemon=True)
    thread.start()
    return thread, results


def marks(*requests):
    return [push.Mark(request) for request in requests]


def test_r4_send_waits_at_most_a_second():
    assert push.SEND_WAIT == 1.0


def test_r4_not_started_send_sends_at_once_on_the_calling_thread():
    s = Sending()
    s.pusher.send(picture(1))
    s.pusher.send(picture(2))
    assert s.display.pushes == [1, 2]
    assert s.display.threads == {threading.current_thread().name}


def test_r4_send_waits_while_a_picture_is_in_hand(started, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", LIMIT)
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))  # the place is free: it returns at once
        assert entered.wait(LIMIT)
        thread, returned = on_a_thread(lambda: started.pusher.send(picture(2)))
        thread.join(0.05)
        assert thread.is_alive()
        release.set()
        thread.join(LIMIT)
        assert returned
    wait_until(lambda: started.display.pushes == [1, 2])


def test_r4_after_the_wait_the_newest_picture_takes_the_place(started):
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        for number in (2, 3, 4):
            started.pusher.send(picture(number))
        release.set()
        wait_until(lambda: 4 in started.display.pushes)
    started.pusher.finish()
    assert started.pusher.join(LIMIT)
    assert started.display.pushes == [1, 4]


@pytest.mark.parametrize("second, told", (
    ("same, not its own frame", ["A"]), ("other request", []), ("no request", []),
))
def test_r4_a_replaced_pictures_mark_passes_on_only_to_the_same_request(started, second, told):
    a, b = marks("A", "B")
    show = {"same, not its own frame": (a, False), "other request": (b, False), "no request": None}[second]
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        started.pusher.send(picture(2), show=(a, True))
        started.pusher.send(picture(3), show=show)
        release.set()
        wait_until(lambda: started.display.pushes == [1, 3])
    started.pusher.finish()
    assert started.pusher.join(LIMIT)
    assert started.shown == told


def test_r5_only_ui_push_calls_the_display_once_started(started, monkeypatch):
    monkeypatch.setattr(push, "RESEND_EVERY", 0.02)
    started.display.refused = {2}
    started.pusher.send(picture(1), light=0.4)
    started.pusher.send(picture(2))
    wait_until(lambda: started.display.pushes.count(2) >= 2)
    started.pusher.fade(0.0, 0.6)
    started.pusher.drop_resend()
    started.pusher.send(picture(3))
    started.pusher.finish()
    assert started.pusher.join(LIMIT)
    assert started.display.threads == {"ui-push"} and started.display.fades == [1.0, 0.0]


def test_r5_the_thread_sleeps_until_there_is_work():
    s = Sending(clock=time.monotonic)
    rounds, real_round = [], s.pusher.round
    s.pusher.round = lambda: rounds.append(1) or real_round()
    s.pusher.start()
    try:
        s.pusher.send(picture(1))
        wait_until(lambda: s.display.pushes == [1])
        time.sleep(0.02)
        seen = len(rounds)
        time.sleep(0.05)
        assert len(rounds) == seen
    finally:
        s.pusher.finish()
        assert s.pusher.join(LIMIT)


def test_r6_a_result_carries_the_data_and_the_times_of_the_push():
    s = Sending()
    s.display.check = lambda: s.clock.advance(0.011)
    s.pusher.send(picture(1), meta="first")
    s.pusher.send(picture(2))  # nothing was handed over with it: nothing is reported
    (meta, ok, begun, ended), = s.results
    assert (meta, ok) == ("first", True) and ended - begun == pytest.approx(0.011)


def test_r7_a_failed_push_is_sent_again_a_second_later_until_it_goes_through():
    s = Sending()
    s.display.refused = {1}
    s.pusher.send(picture(1), meta="m")
    s.run(0.99)
    assert s.display.pushes == [1]
    s.display.refused = set()
    s.run(5.0)
    assert s.display.pushes == [1, 1]
    assert [result[:2] for result in s.results] == [("m", False)]  # a resend is not a frame of its own


def test_r7_while_the_panel_takes_nothing_it_is_tried_once_a_second():
    s = Sending()
    s.display.refused = {1}
    s.pusher.send(picture(1))
    s.run(5.0)
    assert len(s.display.pushes) in (5, 6)


def test_r7_a_newer_picture_goes_at_once_and_the_older_is_not_sent_again():
    s = Sending()
    s.display.refused = {1}
    s.pusher.send(picture(1))
    s.run(0.5)
    s.pusher.send(picture(2))
    s.run(5.0)
    assert s.display.pushes == [1, 2]


def test_r7_the_success_of_an_older_picture_does_not_cancel_the_failure_of_a_newer_one(started, monkeypatch):
    monkeypatch.setattr(push, "RESEND_EVERY", 0.02)
    started.display.refused = {2}
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        started.pusher.send(picture(2))
        release.set()
        wait_until(lambda: started.display.pushes.count(2) >= 3)
    assert started.display.pushes[0] == 1 and set(started.display.pushes[1:]) == {2}


def test_r7_after_drop_resend_nothing_handed_over_before_is_tried_again():
    s = Sending()
    s.display.refused = {1, 2}
    s.pusher.send(picture(1))
    s.pusher.drop_resend()
    s.run(3.0)
    assert s.display.pushes == [1]
    s.pusher.send(picture(2))  # handed over afterwards: sent again like any other
    s.run(1.5)
    assert s.display.pushes == [1, 2, 2]


def test_r7_drop_resend_with_a_push_in_hand(started, monkeypatch):
    monkeypatch.setattr(push, "RESEND_EVERY", 0.01)
    started.display.refused = {1}
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        started.pusher.drop_resend()
        release.set()
        wait_until(lambda: started.display.pushes == [1])
    time.sleep(0.03)  # several times the pause before a resend
    assert started.display.pushes == [1]


def test_r8_the_light_comes_up_after_the_picture():
    s = Sending()
    s.pusher.send(picture(1), light=0.4)
    assert s.display.log == [("push", 1), ("fade", 1.0)]


def test_r8_a_wake_whose_picture_fails_twice_lights_up_when_it_is_there():
    s = Sending()
    s.pusher.fade(0.0, 0.6)
    s.run(1.0)
    s.display.refused = {1}
    s.pusher.send(picture(1), light=0.3)
    s.run(1.5)
    assert s.display.fades == [0.0] and s.display.pushes == [1, 1]
    s.display.refused = set()
    s.run(2.0)
    assert s.display.log[-2:] == [("push", 1), ("fade", 1.0)]


def test_r8_a_fade_out_waits_for_the_pictures_before_it_to_be_tried(started):
    started.display.refused = {2}  # tried is enough: it need not get there
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        started.pusher.send(picture(2))  # waits in the place while picture 1 is in hand
        started.pusher.fade(0.0, 0.6)
        release.set()
        wait_until(lambda: started.display.fades)
    assert started.display.log[:3] == [("push", 1), ("push", 2), ("fade", 0.0)]


def test_r8_a_fade_out_asked_before_a_picture_goes_before_it():
    s = Sending()
    s.pusher.fade(0.0, 0.6)
    s.pusher.send(picture(1))
    assert s.display.log == [("fade", 0.0), ("push", 1)]


def test_r8_a_sleep_during_the_wakes_push_cancels_its_fade_up(started):
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1), light=0.3)
        assert entered.wait(LIMIT)
        started.pusher.fade(0.0, 0.6)
        release.set()
        wait_until(lambda: started.display.fades)
    started.pusher.finish()
    assert started.pusher.join(LIMIT)
    assert started.display.fades == [0.0]


def test_r8_a_wake_during_the_fade_out_fades_up_after_its_picture():
    s = Sending()
    s.pusher.send(picture(1))
    s.pusher.fade(0.0, 0.6)
    s.run(0.2)
    s.pusher.send(picture(2), light=0.3)
    s.run(2.0)
    assert s.display.log == [("push", 1), ("fade", 0.0), ("push", 2), ("fade", 1.0)]


def test_r8_a_fade_up_by_itself_waits_only_for_a_picture_that_is_still_coming():
    s = Sending()
    s.pusher.send(picture(1))
    s.pusher.fade(1.0, 0.3)
    s.run(0.1)
    assert s.display.fades == [1.0]
    s.display.refused = {2}
    s.pusher.send(picture(2))
    s.pusher.fade(1.0, 0.3)
    s.run(0.5)
    assert s.display.fades == [1.0]
    s.pusher.drop_resend()  # what it waits for is not sent again: the panel keeps picture 1
    s.run(0.1)
    assert s.display.fades == [1.0, 1.0]


def test_r8_the_fade_up_of_a_picture_still_waits_when_its_resend_is_dropped():
    s = Sending()
    s.display.refused = {1}
    s.pusher.send(picture(1), light=0.3)
    s.pusher.drop_resend()
    s.run(5.0)
    assert s.display.fades == []
    s.pusher.send(picture(2))
    assert s.display.fades == [1.0]


def test_r8_the_real_light_goes_up_and_out_by_the_ticks():
    stepped = Stepped(render_mod.Renderer, 90)  # for its Display, panel and light only
    pusher = push.Pusher(stepped.display, stepped.clock, None, None)
    pusher.send(picture(1), light=0.4)
    run_rounds(stepped.clock, pusher.round, 1.0)
    assert stepped.light.value == pytest.approx(0.8)
    assert all(blocks == 1 for _, blocks, value in stepped.light.trace if value)
    pusher.fade(0.0, 0.6)
    run_rounds(stepped.clock, pusher.round, 1.0)
    assert stepped.light.value == 0


def test_r9_on_shown_comes_after_the_push(started):
    (a,) = marks("A")
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1), show=(a, True))
        assert entered.wait(LIMIT)
        assert started.shown == []
        release.set()
        wait_until(lambda: started.shown == ["A"])


def test_r9_once_for_each_posting_and_only_for_its_own_frames():
    s = Sending()
    request = object()
    first, second = marks(request, request)
    s.pusher.send(picture(1))  # a blend
    s.pusher.send(picture(2), show=(first, False))  # a hold bar, or a frame drawn asleep
    assert s.shown == []
    s.pusher.send(picture(3), show=(first, True))
    s.pusher.send(picture(4), show=(first, True))
    s.pusher.send(picture(5), show=(second, True))
    assert s.shown == [request, request]


def test_r9_a_resend_is_not_reported_but_the_next_frame_is():
    s = Sending()
    (a,) = marks("A")
    s.display.refused = {1}
    s.pusher.send(picture(1), show=(a, True))
    s.display.refused = set()
    s.run(2.0)
    assert s.display.pushes == [1, 1] and s.shown == []
    s.pusher.send(picture(2), show=(a, True))
    assert s.shown == ["A"]


@pytest.mark.parametrize("which", ("on_shown", "on_result"))
def test_r9_a_callback_that_raises_is_logged_and_the_thread_goes_on(started, caplog, which):
    def broken(*args):
        raise RuntimeError("callback")

    setattr(started.pusher, f"_{which}", broken)
    (a,) = marks("A")
    started.pusher.send(picture(1), show=(a, True), meta="m")
    started.pusher.send(picture(2))
    wait_until(lambda: started.display.pushes == [1, 2])
    assert [r.exc_info[0] for r in caplog.records] == [RuntimeError]


def test_r9_no_lock_is_held_during_a_display_call_or_a_callback(started):
    held = []

    def look(*args):
        held.append(started.pusher._cond._is_owned())

    started.display.check = started.pusher._on_shown = started.pusher._on_result = look
    (a,) = marks("A")
    started.pusher.send(picture(1), light=0.4, show=(a, True), meta="m")
    started.pusher.finish()
    assert started.pusher.join(LIMIT)
    assert len(held) >= 5 and not any(held)


def test_r9_calls_from_on_shown_neither_wait_for_the_thread_nor_lose_a_picture(started, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", 3 * LIMIT)  # a call that waited for its own thread would time the test out
    answers = []

    def shown(request):
        pusher = started.pusher
        answers.append((pusher.join(LIMIT), pusher.reached()))
        pusher.send(picture(2))
        pusher.fade(0.0, 0.6)
        pusher.drop_resend()
        pusher.finish()

    started.pusher._on_shown = shown
    (a,) = marks("A")
    started.pusher.send(picture(1), show=(a, True))
    wait_until(lambda: answers)
    assert started.pusher.join(LIMIT)
    assert answers == [(False, True)] and started.display.pushes == [1, 2] and started.display.fades == [0.0]


def test_r9_not_started_a_send_from_on_shown_follows_its_picture():
    s = Sending()
    s.pusher._on_shown = lambda request: s.pusher.send(picture(2)) or s.shown.append(request)
    (a,) = marks("A")
    s.pusher.send(picture(1), show=(a, True))
    assert s.display.pushes == [1, 2] and s.shown == ["A"]


def test_r10_a_refused_picture_is_replaced_by_instead_at_once():
    s = Sending()
    s.display.refused = {1}
    assert not s.pusher.reached()
    s.pusher.send(picture(1), light=0.4, instead=picture(2))
    assert s.display.log == [("push", 1), ("push", 2), ("fade", 1.0)]
    assert s.pusher.reached()
    s.run(5.0)
    assert s.display.pushes == [1, 2]


def test_r10_instead_is_tried_also_when_the_push_raises():
    s = Sending()
    s.display.faults["push"] = [RuntimeError("push")]
    s.pusher.send(picture(1), instead=picture(2))
    s.run(5.0)
    assert s.display.pushes == [1, 2] and s.pusher.reached()


def test_r10_both_refused_are_both_tried_each_second_the_first_one_first():
    s = Sending()
    s.display.refused = {1, 2}
    s.pusher.send(picture(1), light=0.4, instead=picture(2))
    s.run(1.5)
    assert s.display.pushes == [1, 2, 1, 2] and s.display.fades == [] and not s.pusher.reached()
    s.display.refused = {2}
    s.run(5.0)
    assert s.display.pushes == [1, 2, 1, 2, 1] and s.display.fades == [1.0]


@pytest.mark.parametrize("taken", (True, False), ids=("taken", "refused"))
def test_r10_reached_waits_for_the_picture_in_hand(started, monkeypatch, taken):
    monkeypatch.setattr(push, "SEND_WAIT", 3 * LIMIT)  # it must end with the push, not with its own limit
    started.display.refused = set() if taken else {1}
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        thread, answer = on_a_thread(started.pusher.reached)
        thread.join(0.05)
        assert thread.is_alive()
        release.set()
        thread.join(LIMIT)
        assert answer == [taken]


def test_r12_finish_sends_what_is_in_the_place_and_ends(started):
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        started.pusher.send(picture(2))
        started.pusher.finish()
        release.set()
        assert started.pusher.join(LIMIT)
    started.pusher.send(picture(3))
    assert started.display.pushes == [1, 2]


def test_r12_finish_does_not_wait_to_send_a_refused_picture_again(started, monkeypatch):
    monkeypatch.setattr(push, "RESEND_EVERY", 3 * LIMIT)
    started.display.refused = {1}
    started.pusher.send(picture(1))
    wait_until(lambda: started.display.pushes == [1])
    started.pusher.finish()
    assert started.pusher.join(LIMIT)
    assert started.display.pushes == [1]


def test_r12_finish_before_start_and_twice():
    s = Sending()
    assert s.pusher.join(0)
    s.pusher.finish()
    s.pusher.finish()
    s.pusher.start()
    s.pusher.send(picture(1))
    assert s.pusher.join(0) and s.display.log == []
    assert not [t for t in threading.enumerate() if t.name == "ui-push"]


def test_r12_start_twice_makes_one_thread(started):
    started.pusher.start()
    assert [t.name for t in threading.enumerate()].count("ui-push") == 1


def test_r13_a_stuck_panel_holds_nobody(started):
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        started.pusher.send(picture(2))  # returns when its wait is over
        started.pusher.fade(0.0, 0.6)
        assert not started.pusher.reached()
        started.pusher.finish()
        begun = time.monotonic()
        assert not started.pusher.join(0.1)
        assert time.monotonic() - begun < 0.1 + 0.2
        release.set()
        assert started.pusher.join(LIMIT)
    assert started.display.pushes == [1, 2]


@pytest.mark.parametrize("call", ("push", "fade", "tick"))
def test_r13_an_error_from_the_display_is_logged_and_the_thread_goes_on(started, caplog, monkeypatch, call):
    monkeypatch.setattr(push, "RESEND_EVERY", 0.02)
    monkeypatch.setattr(push, "ERROR_PAUSE", 0.02)
    started.display.faults[call] = [RuntimeError(call)]
    started.pusher.send(picture(1), light=0.4)
    fades = 2 if call == "fade" else 1
    wait_until(lambda: started.pusher.reached() and started.display.fades.count(1.0) == fades)
    started.pusher.send(picture(2))
    wait_until(lambda: started.display.pushes[-1] == 2)
    assert [r.exc_info[0] for r in caplog.records] == [RuntimeError]


@pytest.mark.parametrize("call", ("fade", "tick"))
def test_r13_an_error_from_the_light_pauses_the_light_for_a_second(call):
    s = Sending()
    s.display.faults[call] = [RuntimeError(call)]
    calls = []
    s.display.check = lambda: calls.append(s.clock.now)
    s.pusher.fade(0.0, 0.6)
    assert s.pusher.round() == pytest.approx(1.0)
    before = len(calls)
    s.clock.advance(0.9)
    s.pusher.send(picture(1))  # pictures go on while the light rests
    assert s.display.pushes == [1] and len(calls) == before + 1
    s.clock.advance(0.2)
    assert s.pusher.round() is None
    assert len(calls) > before + 1
    assert s.display.fades == ([0.0, 0.0] if call == "fade" else [0.0])


def test_r13_a_newer_wish_replaces_the_one_that_failed():
    s = Sending()
    s.display.faults["fade"] = [RuntimeError("fade")]
    s.pusher.fade(1.0, 0.3)
    s.pusher.round()
    s.pusher.fade(0.0, 0.6)
    s.run(3.0)
    assert s.display.fades == [1.0, 0.0]


def test_r13_an_unexpected_error_in_a_round_does_not_end_the_thread(caplog, monkeypatch):
    monkeypatch.setattr(push, "ERROR_PAUSE", 0.02)
    s = Sending(clock=time.monotonic)
    errors, real_round = [RuntimeError("round")], s.pusher.round

    def breaking():
        if errors:
            raise errors.pop()
        return real_round()

    s.pusher.round = breaking
    s.pusher.start()
    try:
        s.pusher.send(picture(1))
        wait_until(lambda: s.display.pushes == [1])
    finally:
        s.pusher.finish()
        assert s.pusher.join(LIMIT)
    assert [r.exc_info[0] for r in caplog.records] == [RuntimeError]


# --- the paper renderer: the same pictures as today's -------------------------------------------------------

# at today's fastest speed both renderers draw at the same moments, so their pictures can be compared at every step
PAPER_AT_20 = functools.partial(push.PaperRenderer, fps_cap=20)
STEP = 0.01


class Lockstep:
    """Today's renderer and the paper one, stepped at the same moments of two clocks that read the same."""

    def __init__(self, rotation=90):
        self.old, self.new = Stepped(render_mod.Renderer, rotation), Stepped(PAPER_AT_20, rotation)
        self.both = (self.old, self.new)

    def do(self, call, *args):
        for side in self.both:
            getattr(side.renderer, call)(*args)

    def run(self, seconds):
        for _ in range(round(seconds / STEP)):
            for side in self.both:
                side.renderer.step()
            now = round(self.old.clock.now - T0, 3)
            assert np.array_equal(self.new.panel.picture, self.old.panel.picture), f"the pictures differ at {now} s"
            for side in self.both:
                side.clock.advance(STEP)


def gradient(n):
    y, x = np.mgrid[0:128, 0:160]
    return Image.fromarray((np.dstack([x + 37 * n, y * 2 + 11 * n, x + y + 53 * n]) % 256).astype(np.uint8), "RGB")


class EveryKind:
    """One frame of each way today's screens hand a picture over."""

    name, after = "EveryKind", None

    def __init__(self, rotation):
        ready = [display_mod.pack565(viz.to_panel(gradient(5).crop((x, y, x + w, y + h)), x, y)) for x, y, w, h in BOXES]
        self.frames = [
            anim.Frame(gradient(1)),
            anim.Frame(gradient(2), anim.ROWS),
            anim.Frame(gradient(3), BOXES),
            anim.Frame(lambda: gradient(4)),
            anim.Frame(gradient(5), BOXES, ready=ready),
            anim.Frame(gradient(6), panel=display_mod.pack_panel(gradient(6), rotation)),
            anim.Frame(None, packed=noise(7)),
            anim.Frame(gradient(8), anim.ROWS),
            anim.Frame(gradient(9), BOXES),
        ]

    def start(self, shared):
        frames = self.frames

        class Run:
            rate, length = 20.0, len(frames)

            def frame(self, i):
                return frames[i]

        return Run()


@pytest.mark.parametrize("rotation", (90, 270))
@pytest.mark.parametrize("held", (False, True), ids=("plain", "held"))
def test_r3_every_kind_of_frame_ends_as_todays_picture(rotation, held):
    pair = Lockstep(rotation)
    kinds = EveryKind(rotation)
    pair.do("post", kinds)
    pair.run(0.12)
    if held:
        pair.do("hold", BAR_TEXT)
    pair.run(0.8)
    pair.do("release")
    pair.run(0.1)
    pair.do("post", plain())  # another kind of request: blends, then its own frame
    pair.run(0.3)
    pair.do("post", kinds)
    pair.run(0.8)
    assert not pair.old.problems and not pair.new.problems
    assert {box for box, _ in pair.new.panel.blocks} == {(0, 0, 127, 159)}  # always the whole panel


# --- the paper renderer: resend, light, trouble and shutdown, stepped ---------------------------------------


@pytest.fixture
def paper():
    stepped = Stepped(push.PaperRenderer, 90)
    stepped.shown = []
    stepped.renderer._pusher._on_shown = stepped.shown.append
    return stepped


def tries(stepped):
    """The list to which every push to the Display adds (time, whether it was taken)."""
    made, real = [], stepped.display.push

    def noted(data, *box):
        ok = real(data, *box)
        made.append((round(stepped.clock.now - T0, 3), ok))
        return ok

    stepped.display.push = noted
    return made


class Counted:
    """A running picture whose frame `i` is filled with the number i + 1; `drawn` lists the frames made."""

    name, after = "Counted", None

    def __init__(self, rate=20.0, watch=None, take=None):
        self.rate, self.watch, self.take = rate, watch, take or (lambda: None)
        self.drawn = []

    def start(self, shared):
        request = self

        class Run:
            rate, length, watch = request.rate, None, request.watch

            def frame(self, i):
                request.take()
                request.drawn.append(i)
                return anim.Frame(None, packed=picture(i + 1))

        return Run()


class Last(Packed):
    """A shutdown: its frames, then dark."""

    dark_after, moves_tier = True, False


class LastBroken(Broken):
    dark_after, moves_tier = True, False


def still(number, name="Packed"):
    request = Packed(picture(number))
    request.name = name
    return request


def test_r7_a_push_that_fails_once_is_sent_again_a_second_later(paper):
    paper.renderer.post(still(1))
    paper.run(0.5)
    made = tries(paper)
    panel_takes_nothing(paper)
    paper.renderer.post(still(2))
    paper.run(0.1)
    panel_takes_nothing(paper, False)
    paper.run(2.0)
    shows(paper, picture(2))
    assert [ok for _, ok in made] == [False, True] and made[1][0] - made[0][0] == pytest.approx(1.0)


def test_r7_five_seconds_of_failure_with_a_still_and_with_a_running_picture(paper):
    paper.renderer.post(still(1))
    paper.run(0.5)
    made = tries(paper)
    panel_takes_nothing(paper)
    paper.renderer.post(still(2))
    paper.run(5.0)
    assert len(made) in (5, 6) and not any(ok for _, ok in made)
    panel_takes_nothing(paper, False)
    paper.run(1.1)
    shows(paper, picture(2))

    running = Counted()
    paper.renderer.post(running)
    paper.run(0.5)
    panel_takes_nothing(paper)
    made.clear()
    paper.run(5.0)
    assert len(made) >= 90  # every newer frame is tried: the older one is not sent again
    panel_takes_nothing(paper, False)
    paper.run(0.1)
    shows(paper, picture(running.drawn[-1] + 1))


def test_r7_a_new_request_during_the_failure_is_what_arrives_and_dark_ends_the_tries(paper):
    paper.renderer.post(still(1))
    paper.run(0.5)
    made = tries(paper)
    panel_takes_nothing(paper)
    paper.renderer.post(still(2))
    paper.run(0.5)
    paper.renderer.post(still(3))
    paper.run(0.5)
    panel_takes_nothing(paper, False)
    paper.run(1.5)
    shows(paper, picture(3))
    panel_takes_nothing(paper)
    paper.renderer.post(still(4))
    paper.run(0.1)
    paper.renderer.sleep()
    paper.run(1.0)
    count = len(made)
    panel_takes_nothing(paper, False)
    paper.run(3.0)
    assert len(made) == count and paper.light.value == 0
    shows(paper, picture(3))


def test_r6_neither_a_failed_push_nor_a_frame_drawn_asleep_is_counted(paper):
    panel_takes_nothing(paper)
    paper.renderer.post(still(1))
    paper.run(0.5)
    panel_takes_nothing(paper, False)
    paper.run(1.5)
    shows(paper, picture(1))
    assert paper.renderer.stats()["animations"] == {}  # the resend reports nothing either
    running = Counted()
    paper.renderer.post(running)
    paper.run(1.0)
    awake = len(running.drawn)
    paper.renderer.sleep()
    paper.run(1.0)
    assert len(running.drawn) > awake
    assert paper.renderer.stats()["animations"]["Counted"]["frames"] == awake


@pytest.mark.parametrize("plan", (
    (("post", 1.0), ("sleep", 1.0), ("wake", 1.0)),
    (("post", 1.0), ("sleep", 0.2), ("wake", 1.0)),  # woken during the fade out
), ids=("first-sleep-wake", "wake-in-the-fade"))
def test_r8_the_light_does_what_it_does_today(plan):
    pair = Lockstep()
    for call, seconds in plan:
        pair.do(call, *((still(1),) if call == "post" else ()))
        pair.run(seconds)
    assert [(t, v) for t, _, v in pair.new.light.trace] == [(t, v) for t, _, v in pair.old.light.trace]
    assert pair.new.light.trace[0][1] >= 1 and pair.new.light.value == pytest.approx(0.8)


def test_r8_a_wake_whose_picture_fails_twice_lights_up_only_with_it(paper):
    paper.renderer.post(still(1))
    paper.run(1.0)
    paper.renderer.sleep()
    paper.run(1.0)
    made = tries(paper)
    panel_takes_nothing(paper)
    paper.renderer.wake(still(2))
    paper.run(1.5)
    assert [ok for _, ok in made] == [False, False] and paper.light.value == 0
    panel_takes_nothing(paper, False)
    paper.run(1.5)
    assert made[-1][1] and paper.light.value == pytest.approx(0.8)
    shows(paper, picture(2))


def test_r9_once_for_each_posting_and_not_for_a_blend_or_a_frame_drawn_asleep(paper):
    first, running = still(1), Counted()
    paper.renderer.post(first)
    paper.run(0.2)
    paper.renderer.post(first)
    paper.run(0.2)
    assert paper.shown == [first, first]
    other = plain()
    paper.renderer.post(other)
    paper.renderer.step()  # the first blend
    assert paper.shown == [first, first]
    paper.run(0.5)
    assert paper.shown == [first, first, other]
    panel_takes_nothing(paper)
    paper.renderer.post(running)
    paper.run(0.3)
    paper.renderer.sleep()
    paper.renderer.step()
    panel_takes_nothing(paper, False)
    before = len(running.drawn)
    paper.run(1.0)
    assert len(running.drawn) > before and paper.shown == [first, first, other]


NOTICE = ("Screen trouble", "Could not draw this screen", "Turn the box off and on.")


def sorted_pushes(stepped, refused):
    """A list to which every picture that reaches `Display` adds (time, kind, taken); kinds in `refused` are not."""
    notice, grey = dithered(screens.notice(*NOTICE)), np.full((128, 160), render_mod.GREY, ">u2")
    made, real = [], stepped.display._send

    def send(pixels, box, rect, wire):
        kind = "notice" if np.array_equal(pixels, notice) else "grey" if np.array_equal(pixels, grey) else "other"
        ok = kind not in refused and real(pixels, box, rect, wire)
        made.append((round(stepped.clock.now - T0, 3), kind, ok))
        return ok

    stepped.display._send = send
    return made


@pytest.mark.parametrize("first, later, drawable", (
    (("notice",), ("notice",), True),
    (("notice", "grey"), (), True),
    (("grey",), (), False),
), ids=("notice-refused", "both-then-the-notice", "no-notice"))
def test_r10_screen_trouble_goes_as_today(monkeypatch, first, later, drawable):
    pair = Lockstep()
    refused = [set(first), set(first)]
    made = [sorted_pushes(side, what) for side, what in zip(pair.both, refused)]
    if not drawable:
        def broken(*args):
            raise RuntimeError("no font")

        monkeypatch.setattr(screens, "notice", broken)
    pair.do("post", Broken(BAD_ARRAYS["short"]))
    pair.run(1.5)
    for what in refused:
        what.intersection_update(later)
    pair.run(2.0)
    assert made[1] == made[0] and made[0]
    assert [(t, v) for t, _, v in pair.new.light.trace] == [(t, v) for t, _, v in pair.old.light.trace]
    assert pair.new.light.value == pytest.approx(0.8)


@pytest.mark.parametrize("refused", ((), ("grey",)), ids=("taken", "grey-refused-once"))
def test_r10_a_notice_that_cannot_be_dithered_gives_the_grey_as_today(monkeypatch, caplog, refused):
    pair = Lockstep()
    what = [set(refused), set(refused)]
    made = [sorted_pushes(side, kinds) for side, kinds in zip(pair.both, what)]

    def broken(*args, **kwargs):
        raise RuntimeError("no dither")

    monkeypatch.setattr(viz, "to_panel", broken)
    pair.do("post", Broken(BAD_ARRAYS["short"]))
    pair.run(0.5)
    for kinds in what:
        kinds.clear()
    pair.run(2.0)
    assert made[1] == made[0]
    assert made[1][-1][1:] == ("grey", True)
    assert [(t, v) for t, _, v in pair.new.light.trace] == [(t, v) for t, _, v in pair.old.light.trace]
    assert pair.new.light.value == pytest.approx(0.8)
    assert "no dither" in caplog.text


@pytest.mark.parametrize("case", ("taken", "refused", "undrawable"))
def test_r11_a_shutdown_ends_dark_after_its_last_push(paper, case):
    paper.renderer.post(still(1))
    paper.run(1.0)
    order, real_fade = [], paper.display.fade
    made = tries(paper)
    paper.display.fade = lambda to, seconds: order.append((len(made), to)) or real_fade(to, seconds)
    if case == "refused":
        panel_takes_nothing(paper)
    paper.renderer.post(LastBroken(BAD_ARRAYS["short"]) if case == "undrawable" else Last(picture(2), picture(3)))
    paper.run(3.0)
    assert paper.light.value == 0 and order[-1][1] == 0.0
    if case == "undrawable":
        assert order == [(0, 0.0)]  # nothing to send: the last good picture stays lit until the fade out
        shows(paper, picture(1))
    else:
        assert len(made) >= 2 and order == [(order[0][0], 0.0)] and order[0][0] >= 2


def test_r11_a_fade_up_that_was_still_waiting_does_not_come_back(paper):
    panel_takes_nothing(paper)
    paper.renderer.post(still(1))
    paper.run(0.5)
    paper.renderer.post(Last(picture(2)))
    paper.run(2.0)
    panel_takes_nothing(paper, False)
    paper.run(3.0)
    assert paper.light.value == 0 and paper.light.trace == []


def test_r13_a_push_that_raises_is_logged_and_sent_again(paper, caplog):
    real, errors = paper.display.push, [RuntimeError("spi")]

    def raising(data, *box):
        if errors:
            raise errors.pop()
        return real(data, *box)

    paper.display.push = raising
    paper.renderer.post(still(1))
    paper.run(2.0)
    shows(paper, picture(1))
    assert [r.exc_info[0] for r in caplog.records] == [RuntimeError] and not paper.problems


# --- the paper renderer: speeds -----------------------------------------------------------------------------


def test_r15_the_steps_and_limits_of_the_paper_look():
    cls = push.PaperRenderer
    assert cls.STEPS == (30, 20, 15, 10) and cls.FASTEST == 30
    assert (cls.DOWN, cls.UP) == LIMITS["paper"]


@pytest.mark.parametrize("paper_fps, run_rate, a_second", ((1, 30, 1), (12, 30, 12), (30, 30, 30), (30, 20, 20)))
def test_r15_neither_paper_fps_nor_the_rate_of_a_run_is_passed(paper_fps, run_rate, a_second):
    stepped = Stepped(functools.partial(push.PaperRenderer, fps_cap=paper_fps), 90)
    running = Counted(rate=float(run_rate))
    stepped.renderer.post(running)
    stepped.run(1.99)
    assert len(running.drawn) == 2 * a_second
    assert stepped.renderer.stats()["tier"] == paper_fps


@pytest.mark.parametrize("draw, sending, fps", (
    (0.025, 0.011, 30), (0.030, 0.030, 30), (0.032, 0.005, 20), (0.005, 0.032, 20), (0.050, 0.005, 15),
    (0.005, 0.070, 10),
))
def test_r15_the_cost_of_a_frame_is_the_larger_of_draw_and_push(paper, draw, sending, fps):
    paper.panel.block_seconds = sending
    paper.renderer.post(Counted(rate=30.0, take=lambda: paper.clock.advance(draw)))
    paper.run(3.0)
    assert paper.renderer.stats()["tier"] == fps


@pytest.mark.parametrize("renderer_class", RENDERERS, ids=lambda cls: cls.__name__)
def test_r15_a_slow_watched_scene_is_called_slow_once(renderer_class):
    stepped = Stepped(renderer_class, 90)
    scene = object()
    stepped.renderer.post(Counted(watch=scene, take=lambda: stepped.clock.advance(0.1)))
    stepped.run(12.0)
    assert [name for name, _ in stepped.problems] == ["Counted"]


# --- the paper renderer: two threads ------------------------------------------------------------------------


class HeldDisplay(display_mod.Display):
    """The real Display: a test can hold its pushes or refuse pictures, and it notes the thread of every use.

    `seen` lists the pictures pushed, read after a hold ends; `fades` the values the light was asked for.
    """

    def __init__(self, **kwargs):
        self.threads, self.seen, self.fades = set(), [], []
        self.gate = None
        self.entered = threading.Event()
        self.refuse = lambda pixels: False
        super().__init__(**kwargs)
        self.threads.clear()

    def _note(self):
        self.threads.add(threading.current_thread().name)

    @property
    def shown(self):
        self._note()
        return self._shown

    @shown.setter
    def shown(self, value):
        self._shown = value

    def push(self, data, x, y, w, h):
        self._note()
        gate = self.gate
        if gate is not None:
            self.entered.set()
            assert gate.wait(LIMIT)
        self.seen.append(np.array(data, ">u2"))
        return not self.refuse(self.seen[-1]) and super().push(data, x, y, w, h)

    def push_image(self, im, x=0, y=0):
        self._note()
        return super().push_image(im, x, y)

    def push_rotated(self, data, x, y, w, h):
        self._note()
        return super().push_rotated(data, x, y, w, h)

    def fade(self, to, seconds):
        self._note()
        self.fades.append(to)
        super().fade(to, seconds)

    def tick(self):
        self._note()
        return super().tick()

    def hold(self):
        self.entered.clear()
        self.gate = threading.Event()

    def let_go(self):
        gate, self.gate = self.gate, None
        if gate is not None:
            gate.set()


class Live:
    """A PaperRenderer over a HeldDisplay, on the real clock."""

    def __init__(self):
        self.panel = FakeBlockST7735R("fake-spi", rotation=90, x_offset=0, y_offset=0)
        self.display = HeldDisplay(panel=self.panel, light=FakePWMLED(19), psychedelic_row=False, bgr=False)
        self.shown, self.errors = [], []
        self.on_shown = self.shown.append
        self.on_error = lambda name, error: self.errors.append(name)
        self.renderer = push.PaperRenderer(
            self.display, on_shown=lambda request: self.on_shown(request),
            on_error=lambda *args: self.on_error(*args))

    def placed(self, number):
        """True once the picture filled with `number` waits for its turn."""
        place = self.renderer._pusher._place
        return place is not None and place.pixels[0, 0] == number

    def pushed(self):
        return [int(pixels[0, 0]) for pixels in self.display.seen]


@pytest.fixture
def live():
    it = Live()
    it.renderer.start()
    try:
        yield it
    finally:
        it.display.let_go()
        assert it.renderer.stop(LIMIT)


def test_r4_the_next_frame_is_drawn_while_one_is_in_hand_and_no_further(live, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", LIMIT)
    running = Counted()
    live.display.hold()
    live.renderer.post(running)
    assert live.display.entered.wait(LIMIT)
    wait_until(lambda: len(running.drawn) == 2)
    time.sleep(0.12)  # two more frames would be due
    assert len(running.drawn) == 2
    live.display.let_go()
    wait_until(lambda: len(live.pushed()) >= 2)
    assert live.pushed()[:2] == [1, running.drawn[1] + 1]  # the first is still what it was when handed over


def test_r4_after_the_wait_only_the_newest_picture_follows_the_one_in_hand(live, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", 0.01)
    requests = [still(n) for n in (1, 2, 3, 4)]
    live.display.hold()
    live.renderer.post(requests[0])
    assert live.display.entered.wait(LIMIT)
    for number, request in enumerate(requests[1:], 2):
        live.renderer.post(request)
        wait_until(lambda: live.placed(number))
    live.display.let_go()
    wait_until(lambda: len(live.shown) == 2)
    assert live.renderer.stop(LIMIT)
    assert live.pushed() == [1, 4] and live.shown == [requests[0], requests[3]]


def test_r5_only_ui_push_uses_the_display_once_started(live, monkeypatch):
    monkeypatch.setattr(push, "RESEND_EVERY", 0.02)
    live.renderer.post(still(1))
    wait_until(lambda: live.shown)
    live.renderer.hold(BAR_TEXT)
    wait_until(lambda: len(live.pushed()) >= 3)
    live.renderer.release()
    live.renderer.sleep()
    wait_until(lambda: live.display.fades[-1] == 0.0)
    live.renderer.wake(still(2))
    wait_until(lambda: len(live.shown) == 2)
    live.display.refuse = lambda pixels: True
    before = len(live.pushed())
    live.renderer.post(still(3))
    wait_until(lambda: len(live.pushed()) >= before + 2)
    live.renderer.post(Broken(BAD_ARRAYS["short"]))
    wait_until(lambda: live.errors)
    assert live.renderer.stop(LIMIT)
    assert live.display.threads == {"ui-push"}


def test_r9_on_shown_and_the_numbers_come_after_the_push(live, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", 0.01)
    first, second = still(1, "A"), still(2, "B")
    live.display.hold()
    live.renderer.post(first)
    assert live.display.entered.wait(LIMIT)
    live.renderer.post(second)
    wait_until(lambda: live.placed(2))  # the renderer is done with the first frame
    assert live.shown == [] and live.renderer.stats()["animations"] == {}
    live.display.let_go()
    wait_until(lambda: len(live.renderer.stats()["animations"]) == 2)
    assert live.shown == [first, second]


def test_r6_a_late_result_counts_for_its_name_and_not_for_the_new_speed(live, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", 0.01)
    judged, real = [], live.renderer._judge
    live.renderer._judge = lambda run, request, *times: judged.append(request) or real(run, request, *times)
    first, second = still(1, "A"), still(2, "B")
    live.display.hold()
    live.renderer.post(first)
    assert live.display.entered.wait(LIMIT)
    live.renderer.post(second)  # A has no result yet when B takes over
    wait_until(lambda: live.placed(2))
    live.display.let_go()
    wait_until(lambda: len(live.renderer.stats()["animations"]) == 2)
    animations = live.renderer.stats()["animations"]
    assert [animations[name]["frames"] for name in ("A", "B")] == [1, 1]
    assert judged == [second]


@pytest.mark.parametrize("taken", (True, False), ids=("taken", "refused"))
def test_r10_an_error_while_the_first_picture_is_in_hand(live, monkeypatch, taken):
    monkeypatch.setattr(push, "SEND_WAIT", LIMIT)
    if not taken:
        live.display.refuse = lambda pixels: pixels[0, 0] == 1
    live.display.hold()
    live.renderer.post(still(1))
    assert live.display.entered.wait(LIMIT)
    broken = Broken(BAD_ARRAYS["short"])
    broken.crossfades = False  # or the post itself would wait for the first picture, before anything is drawn
    live.renderer.post(broken)
    wait_until(lambda: live.errors)
    live.display.let_go()
    assert live.renderer.stop(LIMIT)
    assert np.array_equal(live.panel.picture, picture(1) if taken else dithered(screens.notice(*NOTICE)))
    assert len(live.pushed()) == (1 if taken else 2)


def test_r8_a_sleep_during_the_wakes_push_keeps_it_dark(live, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", 0.01)
    live.renderer.post(still(1))
    wait_until(lambda: live.shown)
    live.renderer.sleep()
    wait_until(lambda: live.display.fades == [1.0, 0.0])
    live.display.hold()
    live.renderer.wake(still(2))
    assert live.display.entered.wait(LIMIT)
    live.renderer.sleep()
    wait_until(lambda: getattr(live.renderer._pusher._wish, "to", None) == 0.0)
    live.display.let_go()
    wait_until(lambda: len(live.display.fades) == 3)
    assert live.renderer.stop(LIMIT)
    assert live.display.fades == [1.0, 0.0, 0.0]


def test_r12_stop_sends_the_frame_in_hand_before_it_says_yes(live, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", 0.01)
    live.display.hold()
    live.renderer.post(still(1))
    assert live.display.entered.wait(LIMIT)
    live.renderer.post(still(2))
    wait_until(lambda: live.placed(2))
    thread, returned = on_a_thread(lambda: live.renderer.stop(LIMIT))
    thread.join(0.05)
    assert thread.is_alive()
    live.display.let_go()
    thread.join(LIMIT)
    assert returned == [True] and np.array_equal(live.panel.picture, picture(2))
    assert not [t for t in threading.enumerate() if t.name.startswith("ui-")]
    assert live.renderer.stop(LIMIT)  # a second stop


@pytest.mark.parametrize("callback", ("on_shown", "on_error"), ids=("on-ui-push", "on-ui-renderer"))
def test_r12_stop_on_either_thread_says_no_and_both_end(live, callback):
    said = []
    setattr(live, callback, lambda *args: said.append((threading.current_thread().name, live.renderer.stop(LIMIT))))
    live.renderer.post(still(1) if callback == "on_shown" else Broken(BAD_ARRAYS["short"]))
    wait_until(lambda: said)
    assert said == [("ui-push" if callback == "on_shown" else "ui-renderer", False)]
    wait_until(lambda: not [t for t in threading.enumerate() if t.name.startswith("ui-")])


@pytest.mark.parametrize("when", ("before", "during"))
def test_r12_stop_before_or_during_start_leaves_no_thread(when):
    it = Live()
    if when == "before":
        assert it.renderer.stop()
    else:
        real = it.renderer._pusher.start
        it.renderer._pusher.start = lambda: it.renderer.stop() and real()
    it.renderer.start()
    assert it.renderer.stop(LIMIT) and it.renderer.stop(LIMIT)
    assert not [t for t in threading.enumerate() if t.name.startswith("ui-")]


def test_r13_a_panel_that_never_answers_holds_nobody(live, monkeypatch):
    monkeypatch.setattr(push, "SEND_WAIT", 0.02)
    running = Counted()
    live.display.hold()
    live.renderer.post(running)
    assert live.display.entered.wait(LIMIT)
    started = time.monotonic()
    live.renderer.post(running)
    assert time.monotonic() - started < 0.1
    wait_until(lambda: len(running.drawn) >= 4)
    started = time.monotonic()
    assert not live.renderer.stop(0.2)
    assert time.monotonic() - started < 0.4


# --- the paper renderer: 30 a second ------------------------------------------------------------------------


def busy(seconds):
    """Take this long without a timer: timers run late in some sessions."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(0)


class BusyEvent(threading.Event):
    def wait(self, timeout=None):
        if timeout is None:
            return super().wait()
        end = time.monotonic() + timeout
        while not self.is_set() and time.monotonic() < end:
            time.sleep(0)
        return self.is_set()


def frames_a_second(draw, sending, seconds=3.0):
    it = Live()
    arrived = []
    it.panel.on_block = lambda rect, data: busy(sending) or arrived.append(time.monotonic())
    it.renderer._wake = BusyEvent()
    it.renderer.start()
    try:
        it.renderer.post(Counted(rate=30.0, take=lambda: busy(draw)))
        wait_until(lambda: arrived)
        end = arrived[0] + seconds
        time.sleep(seconds)  # a late end does no harm: only what arrived within the window counts
        wait_until(lambda: time.monotonic() > end)
    finally:
        assert it.renderer.stop(LIMIT)
    return sum(1 for when in arrived[1:] if when <= end) / seconds


@pytest.mark.parametrize("draw, sending", ((0.025, 0.011), (0.025, 0.025)), ids=("25+11ms", "25+25ms"))
def test_r16_thirty_a_second_reach_the_panel(draw, sending):
    interval = sys.getswitchinterval()
    sys.setswitchinterval(0.0005)
    try:
        rates = []
        while len(rates) < 3 and max(rates, default=0) < 27:
            rates.append(frames_a_second(draw, sending))
    finally:
        sys.setswitchinterval(interval)
    print(f"{1000 * draw:.0f} + {1000 * sending:.0f} ms: {[round(rate, 1) for rate in rates]} a second")
    assert max(rates) >= 27


# --- the choice of renderer, and what the paper look sets up in the process ---------------------------------


@pytest.fixture
def process_state():
    """The switch interval and the owner's gels belong to the whole process: put them back."""
    from timemachine.ui.papermoon import looks

    interval, own = sys.getswitchinterval(), dict(looks.OWN)
    try:
        yield looks
    finally:
        sys.setswitchinterval(interval)
        looks.set_own(own)


class MainRun:
    """What `app.main` did with every outside thing stood in for: the calls in order, and what it gave each."""

    def __init__(self, monkeypatch, tmp_path, settings):
        import timemachine
        from timemachine import config
        from timemachine.ui import app as app_mod

        run = self
        self.events, self.made = [], {}
        monkeypatch.setenv("HOME", str(tmp_path))

        def stand_in(kind):
            class StandIn:
                rotation = 90

                def __init__(self, *args, **kwargs):
                    run.events.append(kind)
                    run.made[kind] = args, kwargs

                def start(self):
                    run.events.append(f"{kind}.start")

                def join(self):
                    pass

                def stop(self):
                    pass

            return StandIn

        board = type("Controls", (), {"Time_Machine_Board": lambda **kwargs: None})
        monkeypatch.setitem(sys.modules, "timemachine.controls", board)
        monkeypatch.setattr(timemachine, "controls", board, raising=False)
        monkeypatch.setattr(display_mod, "Display", stand_in("display"))
        monkeypatch.setattr(render_mod, "Renderer", stand_in("Renderer"))
        monkeypatch.setattr(push, "PaperRenderer", stand_in("PaperRenderer"))
        monkeypatch.setattr(push, "prepare", lambda given: run.events.append("prepare") or run.made.update(prepare=given))
        monkeypatch.setattr(app_mod, "Builder", stand_in("builder"))
        monkeypatch.setattr(app_mod, "App", stand_in("app"))
        monkeypatch.setattr(theme, "set_listed", lambda listed: None)
        monkeypatch.setattr(settings_mod, "load", lambda known: settings)
        monkeypatch.setattr(settings_mod, "apply", lambda given: None)
        monkeypatch.setitem(config.optd, "COLLECTIONS", ["GratefulDead"])
        monkeypatch.setattr(config, "UPDATE_COLLECTIONS", False, raising=False)  # set by the start of the program
        app_mod.main(type("Parms", (), {})())


@pytest.mark.parametrize("look, kind, rate", (("now", "Renderer", 17), ("paper", "PaperRenderer", 24)))
def test_r1_main_makes_the_renderer_the_look_asks_for(monkeypatch, tmp_path, look, kind, rate):
    run = MainRun(monkeypatch, tmp_path, settings_mod.Settings(look=look, fps_cap=17, paper_fps=24))
    args, kwargs = run.made[kind]
    assert args[1:] == (time.monotonic, rate) and sorted(kwargs) == ["on_error", "on_shown", "on_slow_scene"]
    assert {"Renderer", "PaperRenderer"} & set(run.made) == {kind}


@pytest.mark.parametrize("look", ("now", "paper"))
def test_r19_main_prepares_the_paper_look_before_the_app_starts(monkeypatch, tmp_path, look):
    settings = settings_mod.Settings(look=look)
    run = MainRun(monkeypatch, tmp_path, settings)
    if look == "now":
        assert "prepare" not in run.events
    else:
        assert run.events.count("prepare") == 1 and run.made["prepare"] is settings
        assert run.events.index("prepare") < run.events.index("app.start")


@pytest.mark.parametrize("look", ("now", "paper"))
def test_r19_load_freezes_memory_just_before_loaded_is_posted(monkeypatch, tmp_path, look):
    from . import test_ui_app as ui_app

    events = []
    monkeypatch.setattr(push, "freeze_memory", lambda: events.append("freeze"))
    app = ui_app.make_app(
        ui_app.RecordingRenderer(), FakeClock(T0), settings=settings_mod.Settings(look=look), board=ui_app.SavedBoard(),
        state_path=str(tmp_path / "state.json"), load_archive=lambda progress: ui_app.saved_archive(),
        make_input=lambda *args: events.append("input"),
    )
    app._post = lambda message: events.append(message[0])
    app._load()
    wanted = ["ip", "input", "loaded"] if look == "now" else ["ip", "input", "freeze", "loaded"]
    assert events == wanted


def test_r18_prepare_hands_the_checked_bands_to_the_drawing_code(process_state):
    push.prepare(settings_mod.Settings(bands={"Phish": {"gel": GEL}}))
    assert process_state.OWN == {"Phish": {"gel": GEL}}
    assert sys.getswitchinterval() == pytest.approx(0.0005)


def test_r19_the_interval_of_prepare_is_still_there_after_a_load(process_state):
    from timemachine import Archivary

    sys.setswitchinterval(0.005)
    push.prepare(settings_mod.Settings())
    assert push.SWITCH_INTERVAL == Archivary.SWITCH_INTERVAL
    with Archivary.short_holds():
        pass
    assert sys.getswitchinterval() == pytest.approx(0.0005)


# `app.main` and the real `_load` in a fresh interpreter, so that nothing imported or frozen here hides anything.
# Only the board, the archive and the input are stand-ins; the loader runs on a thread with its real name.
START_PROBE = """
import gc
import json
import queue
import sys
import threading
import types

from test import conftest  # the fake hardware libraries

import timemachine
from timemachine import config
from timemachine.ui import app as app_mod
from test import test_ui_app as ui_app

frozen_on, seen = [], {}
real_freeze = gc.freeze
gc.freeze = lambda: (frozen_on.append(threading.current_thread().name), real_freeze())
board = types.SimpleNamespace(Time_Machine_Board=lambda **kwargs: ui_app.SavedBoard())
sys.modules["timemachine.controls"] = timemachine.controls = board
config.optd["COLLECTIONS"] = ["GratefulDead"]
config.UPDATE_COLLECTIONS = False


class Probe(app_mod.App):
    def __init__(self, *args, **kwargs):
        source = types.SimpleNamespace(events=queue.Queue(), close=lambda: None)
        kwargs.update(get_ip=lambda: "10.0.0.2", load_archive=lambda progress: ui_app.saved_archive(),
                      make_input=lambda *a: source, make_updater=None, make_wifi=None, refresh_ids=None,
                      favorites=None, rollback_notice=lambda: False)
        super().__init__(*args, **kwargs)

    def start(self):
        seen["interval_at_start"] = sys.getswitchinterval()

    def join(self):
        loader = threading.Thread(target=self._load, name="ui-loader")
        loader.start()
        loader.join()
        seen["loaded"] = "loaded" in [message[0] for message in list(self.inbox.queue)]
        seen["threads"] = sorted(t.name for t in threading.enumerate() if t.name.startswith("ui-"))
        seen["renderer"] = type(self.renderer).__name__

    def stop(self):
        pass


sys.setswitchinterval(0.005)
app_mod.App = Probe
app_mod.main(types.SimpleNamespace(verbose=0, debug=0))
looks = sys.modules.get("timemachine.ui.papermoon.looks")
seen.update(
    modules=sorted(n for n in sys.modules if n == "timemachine.ui.push" or n.startswith("timemachine.ui.papermoon")),
    interval=sys.getswitchinterval(), frozen_on=frozen_on, frozen=gc.get_freeze_count(),
    own=looks.OWN if looks else None,
)
print(json.dumps(seen))
"""


@pytest.fixture(scope="module")
def starts(tmp_path_factory):
    """One start of the program for each look, side by side: look -> what the probe saw."""
    started, seen = {}, {}
    try:
        for look in ("now", "paper"):
            home = tmp_path_factory.mktemp("start")
            ui_json(home, {"look": look, "bands": {"GratefulDead": {"gel": GEL, "name": 7}}})
            env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1"}
            started[look] = subprocess.Popen([sys.executable, "-c", START_PROBE], cwd=ROOT, env=env,
                                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                             text=True)
        for look, process in started.items():
            out, err = process.communicate(timeout=60)
            assert process.returncode == 0, err[-1500:]
            seen[look] = json.loads(out.splitlines()[-1])
    finally:
        for process in started.values():
            if process.poll() is None:
                process.kill()
                process.wait()
    return seen


def test_r1_todays_look_never_loads_the_second_way_of_sending(starts):
    seen = starts["now"]
    assert seen["renderer"] == "Renderer" and seen["loaded"]
    assert seen["modules"] == [] and seen["threads"] == ["ui-renderer"]
    assert seen["interval"] == seen["interval_at_start"] == pytest.approx(0.005)
    assert seen["frozen"] == 0 and seen["frozen_on"] == []


def test_r19_the_paper_look_starts_with_two_threads_and_freezes_once(starts):
    seen = starts["paper"]
    assert seen["renderer"] == "PaperRenderer" and seen["loaded"]
    assert seen["threads"] == ["ui-push", "ui-renderer"]
    assert seen["interval_at_start"] == seen["interval"] == pytest.approx(0.0005)
    assert seen["frozen_on"] == ["ui-loader"] and seen["frozen"] > 0
    assert seen["own"] == {"GratefulDead": {"gel": GEL}}  # as checked: the wrong name is gone


# --- the docs -------------------------------------------------------------------------------------------


def test_r27_the_docs_record_the_decisions_and_the_new_keys():
    ui = (ROOT / "docs" / "UI.md").read_text(encoding="utf-8")
    for number in range(47, 52):
        assert f"- **GZ-D-0{number}.**" in ui, number
    table = ui.partition("\n### Settings\n")[2].partition("\n### ")[0]
    for key in ("look", "paper_fps"):
        assert f"\n| `{key}` |" in table, key
    assert "`gel`" in table


# --- tools/ui_demo.py with either look ------------------------------------------------------------------


@pytest.mark.parametrize("argv, more", (
    ([], []), (["--look", "now"], []), (["--look", "paper"], ["sending: two threads (ui-push)"]),
), ids=("no-option", "now", "paper"))
def test_r25_the_demo_plays_the_tour_the_way_the_look_says(monkeypatch, tmp_path, capsys, process_state, argv, more):
    monkeypatch.setenv("HOME", str(tmp_path))
    demo = load_file(ROOT / "tools" / "ui_demo.py", "paper_engine_ui_demo_look")
    monkeypatch.setattr(sys, "path", list(sys.path))  # the tool's engine adds to it
    sys.setswitchinterval(0.004)
    seen = {}

    def post(renderer):
        seen["renderer"] = type(renderer).__name__
        seen["interval"] = sys.getswitchinterval()
        renderer.post(plain())
        wait_until(lambda: renderer._drawn)
        seen["threads"] = sorted(t.name for t in threading.enumerate() if t.name.startswith("ui-"))

    tour = [demo.Beat("one picture", post, 0.0)]
    assert demo.main(["--no-panel", "--live", *argv], pace=0.01, sleep=lambda s: None, tour=tour) == 0
    block = capsys.readouterr().out.partition("--- paste this back ---\n")[2].splitlines()
    assert block[0].startswith("rotation 90, offset 0, ")
    assert block[1:] == more + ["no pre-built frames (--live)"]
    paper = bool(more)
    assert seen["renderer"] == ("PaperRenderer" if paper else "Renderer")
    assert seen["threads"] == (["ui-push", "ui-renderer"] if paper else ["ui-renderer"])
    assert seen["interval"] == pytest.approx(0.0005 if paper else 0.004)
    assert sys.getswitchinterval() == pytest.approx(0.004)
    assert not [t for t in threading.enumerate() if t.name.startswith("ui-")]
