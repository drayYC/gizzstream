"""Tests of the art scenes of the paper look: which scene is shown, when it is made and what the screen does.

A test is named `test_r<n>_...`. No network and no real clock; what is written goes into the test's own folder.
"""
import json

import pytest

from timemachine.ui import paper, paper_art, scenes, screens, theme, viz
from timemachine.ui import settings as ui_settings
from timemachine.ui.papermoon import program
from timemachine.ui.papermoon.night import Night
from timemachine.ui.text import clean_track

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


# ---------------------------------------------------------------- who chooses
DATE = (12, 31, 1995)
GIZZ = "KingGizzardAndTheLizardWizard"
# One song for each row of the package's cues, in its own words; then titles that ask for nothing by the whole word,
# one that only its cleaning takes a cue from, and one that the owner's rows of `OWNERS` answer first.
CUE_TITLES = tuple(words[0].title() for words, _ in program.CUES)
TITLES = (*CUE_TITLES, "Rosebud", "", "01 Bertha www.rain.com", "Ocean Billy", "Bertha")
SECONDS = (0, 90, 179.9, 180, 360, 539, 540, 720, 1200, 3600)
OWNERS = {"scenes": ["roses", "drive", "tunnel"], "cues": [[["ocean"], "bounce"], [["rosebud"], "donuts"]]}


def a_view(code=CODE, date=DATE, venue="", n=1, N=9):
    """What the app knows of the show that plays."""
    return screens.ShowView(code, date, venue, n=n, N=N)


def chooser_for(art=True, bands=None):
    """A Chooser over settings made here. It reads no date and no venue for anything tested here."""
    return paper_art.Chooser(ui_settings.Settings(art=art, bands=bands or {}), lambda: {}, lambda date: "")


def dealt(view, own=None, art=True):
    """The order the package gives the show, with the seed of the show's Night."""
    return tuple(program.order(view.collection, Night(paper.view_of(view)).seed, own, art=art))


def whole_order(chooser, view):
    """The order the chooser holds for the show: the last of several songs, unnamed, is given the first of it."""
    return chooser(screens.ShowView(view.collection, view.date, view.venue, n=view.N, N=view.N), (), 0, 1).names


@pytest.mark.parametrize("code", [CODE, "GratefulDead", GIZZ, "SomeOtherBand"])
def test_r3_the_order_is_the_packages_with_the_seed_of_the_shows_night(code):
    for date in (DATE, (5, 8, 1977), (6, 1, 2001)):
        view = a_view(code, date, "Barton Hall, Ithaca, NY")
        choice = chooser_for()(a_view(code, date, view.venue, n=9), (), 0, 1)
        assert choice.names == dealt(view)
        assert choice.spare == ()


def test_r3_the_owners_list_has_its_own_order_and_the_bands_is_the_spare(tmp_path):
    own = loaded(tmp_path, {"scenes": OWNERS["scenes"]})
    view = a_view(n=9)
    choice = chooser_for(bands={CODE: own})(view, (), 0, 1)
    assert choice.names == dealt(view, OWNERS["scenes"])
    assert choice.spare == dealt(view)


@pytest.mark.parametrize("first, later", [
    ("", "Civic Center, Augusta, ME"),
    ("Civic Center, Augusta, ME", ""),
], ids=["snow-on", "snow-off"])
def test_r3_a_venue_that_comes_later_deals_nothing_again(first, later):
    """The venue changes the weather of this show, with it the seed of its Night, and so what a new deal would give.

    1. The show's first choice deals the order.
    2. The venue changes: the choice is the same.
    3. Another show is chosen for, then the first again: still the same.
    """
    view, other = a_view(date=(1, 1, 1979), venue=first, n=9), a_view(date=(1, 1, 1979), venue=later, n=9)
    assert Night(paper.view_of(view)).seed != Night(paper.view_of(other)).seed
    assert dealt(view) != dealt(other)
    chooser = chooser_for()
    assert chooser(view, (), 0, 1).names == dealt(view)
    assert chooser(other, (), 0, 2).names == dealt(view)
    chooser(a_view("GratefulDead"), (), 0, 3)
    assert chooser(other, (), 0, 4).names == dealt(view)


def test_r3_the_settings_are_read_at_each_new_show():
    settings = ui_settings.Settings()
    chooser = paper_art.Chooser(settings, lambda: {}, lambda date: "")
    before, after = a_view(n=9), a_view(date=(7, 4, 2000), n=9)
    assert whole_order(chooser, before) == dealt(before)
    settings.bands = {CODE: {"scenes": ["sea", "drive"]}}
    assert whole_order(chooser, after) == dealt(after, ["sea", "drive"])
    assert whole_order(chooser, before) == dealt(before)  # this one was dealt already


def the_first_not(names, shown):
    return next((q for q in names if q != shown), None)


@pytest.mark.parametrize("code, date, entry, art", [
    (CODE, DATE, {}, True),
    ("GratefulDead", (5, 8, 1977), {}, True),
    (GIZZ, (11, 4, 2024), {}, False),
    ("SomeOtherBand", (6, 1, 2001), {}, True),
    (CODE, (7, 4, 2000), OWNERS, True),
], ids=["phish", "dead", "gizz-no-art", "unlisted", "owners"])
def test_r4_the_first_name_not_shown_is_what_the_package_picks(tmp_path, code, date, entry, art):
    entry = loaded(tmp_path, entry) if entry else {}
    chooser = chooser_for(art=art, bands={code: entry} if entry else {})
    order = dealt(a_view(code, date), entry.get("scenes"), art)
    cues = entry.get("cues", ())
    for titles in (TITLES, TITLES[:1], TITLES[:2]):
        N = len(titles)

        def picked(n, seconds, shown):
            title = clean_track(titles[n - 1], n) if titles[n - 1] else ""
            return program.scene_for(order, n, N, title, seconds, code, shown, cues)

        for n in range(1, N + 1):
            for seconds in SECONDS:
                choice = chooser(a_view(code, date, n=n, N=N), titles, seconds, 1)
                assert len(set(choice.names)) == len(choice.names)
                assert set(order) <= set(choice.names)
                assert bool(choice.then) == (n < N)
                for shown in (None, *program.SCENES):
                    assert the_first_not(choice.names, shown) == picked(n, seconds, shown), (n, N, seconds, shown)
                    if n < N:
                        assert the_first_not(choice.then, shown) == picked(n + 1, 0, shown), (n, N, shown)


def test_r4_every_cue_row_the_owners_rows_and_the_deep_list_reach_the_choice(tmp_path):
    N = len(TITLES)

    def wanted(chooser, title, seconds=0):
        n = TITLES.index(title) + 1
        return chooser(a_view(n=n, N=N), TITLES, seconds, 1).names[0]

    plain = chooser_for()
    assert [wanted(plain, t) for t in CUE_TITLES] == [scene for _, scene in program.CUES]
    order = dealt(a_view())
    assert wanted(plain, "Rosebud") == order[TITLES.index("Rosebud") % len(order)]  # whole words only
    owners = chooser_for(bands={CODE: loaded(tmp_path, OWNERS)})
    assert (wanted(plain, "Ocean Billy"), wanted(owners, "Ocean Billy")) == ("sea", "bounce")
    assert wanted(plain, "Ocean Billy", 540) == program.BANDS_DEEP[CODE][3 % len(program.BANDS_DEEP[CODE])]


def test_r4_a_song_without_a_title_asks_for_nothing(tmp_path):
    band = loaded(tmp_path, {"scenes": ["rose", "dish"], "cues": [[["track"], "sea"]]})
    chooser = chooser_for(bands={CODE: band})
    order = dealt(a_view(), ["rose", "dish"])
    for n in (1, 2, 3):  # an empty title, none at all, and no entry in the list
        assert chooser(a_view(n=n), ("", None), 0, 1).names[0] == order[(n - 1) % 2]


def test_r4_an_owners_word_the_package_cannot_read_is_left_out(tmp_path):
    band = loaded(tmp_path, {"scenes": ["rose", "dish"], "cues": [[["кот", "harry"], "drive"]]})
    assert program.cue("Jam!", band["cues"]) == "drive"  # what the row as written would do
    chooser = chooser_for(bands={CODE: band})
    order = dealt(a_view(), ["rose", "dish"])
    for title in ("Jam!", "", "Кот"):
        assert chooser(a_view(), (title,), 0, 1).names[0] == order[0], title
    assert chooser(a_view(), ("Harry Hood",), 0, 1).names[0] == "drive"


@pytest.mark.parametrize("seconds, part", [(0, 0), (179.9, 0), (180, 1), (725, 4)])
def test_r4_a_choice_says_the_song_and_part_it_was_made_for(seconds, part):
    choice = chooser_for()(a_view(n=4), (), seconds, 7)
    assert (choice.step, choice.part) == (7, (4, part))


# ---------------------------------------------------------------- `art: false`
@pytest.mark.parametrize("code, entry", [
    (CODE, {}),
    ("GratefulDead", {}),
    (GIZZ, {}),
    ("BillyStrings", {}),
    ("WidespreadPanic", {}),
    (CODE, {"scenes": ["art"]}),
    (CODE, {"scenes": ["roses", "drive"]}),
    (CODE, {"scenes": ["flash", "tunnel"]}),
    (CODE, {"cues": [[["harry"], "art"]]}),
    (CODE, {"cues": [[["harry"], "roses"]]}),
    (CODE, {"cues": [[["harry"], "flash"]]}),
    (CODE, {"scenes": ["art", "sea"], "cues": [[["harry"], "flash"], [["hood"], "art"]]}),
])
def test_r27_with_art_off_no_choice_names_band_art(tmp_path, code, entry):
    bands = {code: loaded(tmp_path, entry)} if entry else {}
    titles = ("Harry Hood", "Scarlet Begonias", "Hood", *("" for _ in range(12)))

    def named(art):
        chooser = chooser_for(art=art, bands=bands)
        found = set()
        for n in range(1, len(titles) + 1):
            for seconds in SECONDS:
                choice = chooser(a_view(code, n=n, N=len(titles)), titles, seconds, 1)
                found.update(choice.names, choice.spare, choice.then)
        return found

    assert "art" in named(True)  # the same show has it with art on
    assert "art" not in named(False)


def test_r27_an_owners_band_art_row_leaves_the_packages_own_rows_to_answer(tmp_path):
    band = loaded(tmp_path, {"cues": [[["scarlet"], "roses"]]})
    view, titles = a_view(), ("Scarlet Begonias",)
    assert chooser_for(bands={CODE: band})(view, titles, 0, 1).names[0] == "art"
    assert chooser_for(art=False, bands={CODE: band})(view, titles, 0, 1).names[0] == "rose"
