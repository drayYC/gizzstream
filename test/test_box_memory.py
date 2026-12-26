"""Tests of the box's use of memory and of how a show starts on it.

A test is named `test_r<n>_...`. What the program does as it starts is seen in a fresh interpreter only, because a
module once loaded stays; those starts are made once, side by side, and shared.
"""
import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

from timemachine import memory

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
