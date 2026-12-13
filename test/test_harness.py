"""Tests that the fakes in conftest.py work, and that logic and drawing run on top of them."""
import datetime
import importlib
import sys
from pathlib import Path

import pytest
from PIL import Image

from timemachine import GD, controls

from . import conftest


def make_reader(encoders, archive, year, month, day):
    y, m, d = encoders
    y.steps, m.steps, d.steps = year - min(archive.year_list()), month, day
    return controls.date_knob_reader(y, m, d, archive)


def test_fakes_replace_real_modules():
    for name, fake in conftest.FAKES.items():
        assert sys.modules[name] is fake


@pytest.mark.parametrize("name", ["controls", "GD", "config", "Archivary"])
def test_modules_import_under_fakes(name):
    assert importlib.import_module(f"timemachine.{name}") is not None


def test_display_reports_constructor_values():
    disp = conftest.FakeST7735R(None, rotation=90, width=128, height=160)
    assert (disp.width, disp.height, disp.rotation) == (128, 160, 90)


def test_recorded_images_are_copies(screen):
    screen.show_text("Time Machine", force=True)
    disp = screen.disp
    first = disp.images[-1]
    before = first.tobytes()
    screen.show_text("Again", loc=(0, 60), force=True)
    assert first.tobytes() == before
    assert disp.images[-1].tobytes() != before


def test_screen_shows_text(screen):
    screen.show_text("Time Machine", force=True)
    image = conftest.last_recorded_image()
    assert image.size == (160, 128)
    assert image.getbbox() is not None


def test_screen_shows_staged_date(screen):
    screen.show_staged_date(datetime.date(1977, 5, 8), force=True)
    image = conftest.last_recorded_image()
    assert image.size == (160, 128)
    assert image.getbbox() is not None


def test_screenshot_is_saved_in_new_folder(tmp_path):
    target = tmp_path / "not" / "yet"
    path = conftest.save_screenshot(target, "test_x[a/b]", Image.new("RGB", (160, 128), (9, 9, 9)))
    assert path == target / "test_x_a_b_.png"
    with Image.open(path) as saved:
        assert saved.format == "PNG"
        assert saved.size == (160, 128)


@pytest.mark.parametrize("folder", [None, ""])
def test_screenshot_not_saved_without_folder(folder, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert conftest.save_screenshot(folder, "test_x", Image.new("RGB", (160, 128))) is None
    assert list(tmp_path.iterdir()) == []


def test_screenshot_not_saved_without_image(tmp_path):
    assert conftest.save_screenshot(tmp_path / "out", "test_x", None) is None
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "value, ignored", [(None, True), ("0", True), ("", True), ("true", True), ("1", False)]
)
def test_archive_tests_collected_only_when_opted_in(value, ignored):
    path = Path("test") / "test_archivary.py"
    assert conftest.should_ignore_archive_tests(path, value) is ignored


def test_other_test_files_are_always_collected():
    assert conftest.should_ignore_archive_tests(Path("test") / "test_harness.py", None) is False


def test_day_knob_forward_lands_on_next_show_in_month(encoders, archive):
    reader = make_reader(encoders, archive, 1969, 3, 5)
    encoders[2].steps = 6
    reader.update()
    assert reader.fmtdate() == "1969-03-12"


def test_month_knob_forward_skips_empty_month(encoders, archive):
    reader = make_reader(encoders, archive, 1969, 3, 12)
    encoders[1].steps = 4
    reader.update()
    assert reader.fmtdate() == "1969-05-20"


def test_year_knob_into_empty_year_keeps_month_and_day(encoders, archive):
    reader = make_reader(encoders, archive, 1969, 5, 20)
    encoders[0].steps = 1
    reader.update()
    assert reader.fmtdate() == "1970-05-20"


def test_player_constructs_and_records(shell_calls):
    player = GD.GDPlayer()
    assert player._get_property("audio-buffer") == 10.0
    assert player._get_property("audio-device") == "auto"
    assert shell_calls == ["sudo service pulseaudio stop"]

    player.command("loadfile", "a.mp3")
    player.command("loadfile", "b.mp3", "append")
    assert [e["filename"] for e in player.playlist] == ["a.mp3", "b.mp3"]
    player.playlist_clear()
    assert player.playlist == []
