"""The paper engine: today's look must send what it sent before, and the paper look must end in the same pictures.

The harness steps a renderer on a fake clock, with no thread and no sleep, over the real Display and the fake
panel of conftest.py. So a run is the same every time, and two renderers can be compared call by call.
"""
import ast
import hashlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod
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
