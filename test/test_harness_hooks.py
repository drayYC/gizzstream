"""Checks that the conftest.py hooks are wired to their environment variables.

Each case runs pytest in a child process on a throwaway folder, so nothing here collects
or imports the real test_archivary.py (which runs sudo).
"""
import sys
from pathlib import Path

import pytest
from PIL import Image

from . import conftest

pytest_plugins = ["pytester"]

DRAW = """
from PIL import Image
from conftest import FakeST7735R

def test_draw():
    FakeST7735R(None).image(Image.new("RGB", (160, 128), (9, 9, 9)))
"""


@pytest.fixture
def child(pytester, monkeypatch):
    """Runs a child pytest with the harness conftest in place and GIZZ_* and PYTEST_ADDOPTS cleared."""
    for name in (conftest.SCREENSHOTS_ENV, conftest.ARCHIVE_TESTS_ENV, "PYTEST_ADDOPTS"):
        monkeypatch.delenv(name, raising=False)
    pytester.makeconftest(Path(conftest.__file__).read_text())
    return pytester


def test_install_fakes_replaces_modules_already_loaded(monkeypatch):
    for name in conftest.FAKES:
        monkeypatch.setitem(sys.modules, name, object())
    fakes = conftest.install_fakes()
    assert all(sys.modules[name] is fake for name, fake in fakes.items())


def test_screenshot_saved_when_folder_is_set(child, monkeypatch):
    child.makepyfile(test_draw=DRAW)
    monkeypatch.setenv(conftest.SCREENSHOTS_ENV, str(child.path / "shots"))
    child.runpytest_subprocess("-p", "no:cacheprovider").assert_outcomes(passed=1)
    with Image.open(child.path / "shots" / "test_draw.png") as saved:
        assert saved.size == (160, 128)


def test_screenshot_not_saved_when_folder_is_unset(child):
    child.makepyfile(test_draw=DRAW)
    child.runpytest_subprocess("-p", "no:cacheprovider").assert_outcomes(passed=1)
    assert list(child.path.glob("**/*.png")) == []


def test_archive_file_is_not_collected_by_default(child):
    child.makepyfile(test_archivary="def test_a():\n    raise SystemExit('collected')\n")
    assert child.runpytest_subprocess("-p", "no:cacheprovider").ret == pytest.ExitCode.NO_TESTS_COLLECTED


def test_archive_file_named_on_command_line_is_not_imported_by_default(child):
    child.makepyfile(
        test_archivary="from pathlib import Path\nPath('imported').write_text('x')\n\ndef test_a():\n    pass\n"
    )
    for target in ("test_archivary.py", "test_archivary.py::test_a"):
        result = child.runpytest_subprocess(target, "-p", "no:cacheprovider")
        assert result.ret != 0
        assert not (child.path / "imported").exists()


def test_archive_file_is_collected_and_keeps_real_shell_when_opted_in(child, monkeypatch):
    child.makepyfile(
        test_archivary="import os\n\ndef test_a():\n    assert os.system.__name__ == 'system'\n"
    )
    monkeypatch.setenv(conftest.ARCHIVE_TESTS_ENV, "1")
    child.runpytest_subprocess("-p", "no:cacheprovider").assert_outcomes(passed=1)
