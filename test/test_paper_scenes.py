"""Tests of the art scenes of the paper look: which scene is shown, when it is made and what the screen does.

A test is named `test_r<n>_...`. No network and no real clock; what is written goes into the test's own folder.
"""
import json

import pytest

from timemachine.ui import scenes, theme, viz
from timemachine.ui import settings as ui_settings
from timemachine.ui.papermoon import program

# ---------------------------------------------------------------- shared helpers
CODE = "Phish"


def written(tmp_path, entry):
    """A `ui.json` that holds `entry` as the overrides of one band."""
    path = tmp_path / "ui.json"
    path.write_text(json.dumps({"bands": {CODE: entry}}), encoding="utf-8")
    return path


def loaded(tmp_path, entry):
    """The checked overrides of the band, as the app reads them from a file that holds `entry`."""
    return ui_settings.load(str(written(tmp_path, entry))).bands.get(CODE, {})


# ---------------------------------------------------------------- scene names
TABLE = scenes.BAND_SCENES[CODE]
ONLY_TODAY = tuple(n for n in scenes.SCENES if n not in program.SCENES)
BOTH = tuple(n for n in scenes.SCENES if n in program.SCENES)


def test_r25_paper_only_is_what_the_package_has_and_todays_look_lacks():
    assert sorted(scenes.PAPER_ONLY) == sorted(set(program.SCENES) - set(scenes.SCENES))
    assert len(set(scenes.PAPER_ONLY)) == len(scenes.PAPER_ONLY)
    assert len(BOTH) == 6
    # Every name of today's look that the paper look lacks has a scene that stands in for it.
    assert set(ONLY_TODAY) == set(program.OLD)


@pytest.mark.parametrize("names, today, paper", [
    (["swirl", "plasma", "roses"], ["swirl", "plasma", "roses"], ["tiedye", "dish", "art"]),
    (list(BOTH), list(BOTH), list(BOTH)),
    (["drive", "sea"], TABLE, ["drive", "sea"]),
    (list(scenes.PAPER_ONLY), TABLE, list(scenes.PAPER_ONLY)),
    (["roses", "drive", "tunnel"], ["roses", "tunnel"], ["art", "drive", "tunnel"]),
], ids=["old", "both", "new", "all-new", "mixed"])
def test_r25_a_list_of_scenes_is_read_by_each_look(tmp_path, names, today, paper):
    band = {CODE: loaded(tmp_path, {"scenes": names})}
    assert band[CODE]["scenes"] == names
    assert scenes.band_scenes(CODE, band) == today
    home_first = viz.show_scenes(CODE, (12, 31, 1995), band)
    assert sorted(home_first) == sorted(today)
    for name in home_first:
        viz.make_scene(name, CODE, (12, 31, 1995), theme.band(CODE)[2])
    assert program.known(band[CODE]["scenes"]) == paper
    assert sorted(program.order(CODE, 7, band[CODE]["scenes"])) == sorted(paper)


def test_r25_every_name_of_either_look_is_accepted(tmp_path):
    names = [*scenes.SCENES, *scenes.PAPER_ONLY]
    for name in names:
        entry = loaded(tmp_path, {"scenes": [name], "cues": [[["harry"], name]]})
        assert entry == {"scenes": [name], "cues": [[["harry"], name]]}, name


def test_r25_a_list_left_empty_is_a_copy_of_the_bands_table():
    result = scenes.band_scenes(CODE, {CODE: {"scenes": ["sea"]}})
    result.append("swirl")
    assert scenes.band_scenes(CODE, {CODE: {"scenes": ["sea"]}}) == TABLE == scenes.BAND_SCENES[CODE]
    assert scenes.band_scenes("Nobody", {"Nobody": {"scenes": ["sea"]}}) == scenes.GENERAL


@pytest.mark.parametrize("field, value", [
    ("scenes", ["swirl", "nonesuch"]),
    ("scenes", ["drive", "Sea"]),
    ("scenes", ["sea", 3]),
    ("scenes", [["sea"]]),
    ("cues", [[["harry"], "sea"], [["hood"], "nonesuch"]]),
    ("cues", [[["harry"], ["sea"]]]),
])
def test_r25_a_name_of_neither_look_drops_the_field(tmp_path, caplog, field, value):
    assert loaded(tmp_path, {field: value, "name": "Phish"}) == {"name": "Phish"}
    assert [r.getMessage() for r in caplog.records] == [f"ui.json: bands field {CODE}.{field} is not valid; dropped"]


@pytest.mark.parametrize("rows, today, paper", [
    ([[["harry"], "swirl"]], "swirl", "tiedye"),
    ([[["harry"], "tunnel"]], "tunnel", "tunnel"),
    ([[["harry"], "drive"]], None, "drive"),
    ([[["harry"], "drive"], [["harry"], "roses"]], "roses", "drive"),
    ([[["harry"], "roses"], [["harry"], "drive"]], "roses", "art"),
], ids=["old", "both", "new", "new-then-old", "old-then-new"])
def test_r25_a_cue_row_is_read_by_each_look(tmp_path, rows, today, paper):
    cues = loaded(tmp_path, {"cues": rows})["cues"]
    assert cues == rows
    assert scenes.cue_for("Harry Hood", cues) == today
    assert program.cue("Harry Hood", cues) == paper


def test_r25_a_new_cue_row_does_not_hide_the_built_in_one(tmp_path):
    cues = loaded(tmp_path, {"cues": [[["ocean"], "sea"]]})["cues"]
    assert scenes.cue_for("Ocean Billy", cues) == "ripple"
    assert program.cue("Ocean Billy", cues) == "sea"
    names = scenes.band_scenes(CODE, {})
    assert scenes.next_scene(names, 1, 2, 9, "Ocean Billy", 0, CODE, cues) == "ripple"


@pytest.mark.parametrize("entry", [
    {"scenes": ["roses", "drive", "tunnel"], "cues": [[["harry"], "sea"], [["hood"], "swirl"]]},
    {"scenes": ["drive", "nonesuch"], "cues": [[["harry"], "nonesuch"]]},
], ids=["mixed", "unknown"])
def test_r25_the_file_keeps_the_owners_names_after_a_save(tmp_path, entry):
    path = written(tmp_path, entry)
    settings = ui_settings.load(str(path))
    settings.visuals = False  # a change, so the file is written
    assert ui_settings.save(settings, str(path))
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored == {"bands": {CODE: entry}, "visuals": False}
