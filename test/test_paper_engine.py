"""The paper engine: today's look must send what it sent before, and the paper look must end in the same pictures.

The harness steps a renderer on a fake clock, with no thread and no sleep, over the real Display and the fake
panel of conftest.py. So a run is the same every time, and two renderers can be compared call by call.
"""
import ast
import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

from timemachine.ui import display as display_mod
from timemachine.ui import render as render_mod
from timemachine.ui import theme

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
