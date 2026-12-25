"""Tests of the art scenes of the paper look: which scene is shown, when it is made and what the screen does.

A test is named `test_r<n>_...`. No network and no real clock; what is written goes into the test's own folder.
"""
import dataclasses
import datetime
import gc
import json
import pathlib
import re
import shutil
import sys
import threading
import weakref
from io import BytesIO

import pytest
from PIL import Image, ImageDraw

import timemachine.ui
from timemachine.ui import anim, artpack, overlay, paper, paper_art, prebuild, scenes, screens, theme, viz
from timemachine.ui import app as app_mod
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Ambient, Closing, Landing, Opening, RandomTrip, Spin, Travel
from timemachine.ui.input import InputModel
from timemachine.ui.papermoon import core, favorites, gallery, program
from timemachine.ui.papermoon.night import Night, View
from timemachine.ui.papermoon.playing import playing as playing_picture
from timemachine.ui.text import clean_track

from .test_art_packs import png_bytes, put_pack, tool  # noqa: F401  `tool` is a fixture
from .test_paper_lists import a_list, open_row, say
from .test_paper_scenes_long import empty_home  # noqa: F401  for every test here: HOME is its own empty folder
from . import ui_samples
from .test_paper_engine import levels, no_ui_thread_left  # noqa: F401  the guard runs for every test here
from .test_paper_stage import (BAND, DESIGN, Desk, FIRST, GD, ON_THE_ART, PHISH, box_on_dial, closing_frame,
                               differs, give, kinds_of, landed_box, look, looks_app, names_of, one_evening, pick,
                               playing_desk, rose_on, same, shows, unslept)  # noqa: F401  `unslept` is a fixture
from .test_paper_stage import test_r27_the_docs_table_of_requests_is_the_code_s as the_table_is_the_code_s
from .test_ui_app import (FLOW_DATES, SavedArchive, SavedPlayer, SavedTape, fl_adapters, flow_tape, make_app,
                          saved_archive)
from .ui_fakes import AppClock, MENU_TITLES, MenuRig, RecordingRenderer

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


def asked(chooser, title, seconds=0, code=CODE, N=2):
    """The first name chosen for the first of N songs of the show, when that song is called `title`."""
    return chooser(a_view(code, n=1, N=N), (title,), seconds, 1).names[0]


def test_r4_every_word_of_every_cue_row_asks_whole_and_only_whole():
    chooser, plain = chooser_for(), dealt(a_view())[0]
    for words, scene in program.CUES:
        for word in words:
            assert asked(chooser, f"{word.title()} Jam") == scene, word
            inside = (f"Q{word}q",) if " " in word else (f"Q{word}", f"{word.title()}q")
            for title in inside:
                assert asked(chooser, title) == plain, title


def test_r4_the_owners_rows_are_asked_first_in_their_order_and_for_their_band_alone(tmp_path):
    rows = [[["Harry Hood"], "scope"], [["hood", "SEA"], "scales"]]
    chooser = chooser_for(bands={CODE: loaded(tmp_path, {"cues": rows})})
    plain = dealt(a_view())[0]
    for title, scene in (("Harry Hood", "scope"), ("harry - HOOD!", "scope"), ("Hood", "scales"),
                         ("Sea", "scales"), ("Ocean", "sea"), ("Harry Hoodoo", plain)):
        assert asked(chooser, title) == scene, title
    assert asked(chooser, "Hood", code="GratefulDead") == dealt(a_view("GratefulDead"))[0]


@pytest.mark.parametrize("code", [*program.BANDS_DEEP, "DeadAndCompany", "SomeOtherBand"])
def test_r4_from_nine_minutes_the_bands_deep_list_takes_over(code):
    chooser, order = chooser_for(), dealt(a_view(code))
    deep = program.BANDS_DEEP.get(code, program.DEEP)
    assert asked(chooser, "Sea", 539.9, code) == order[2 % len(order)]
    for step in range(3, 3 + len(deep) + 1):  # round the list and once more
        choice = chooser(a_view(code, n=1, N=2), ("Sea",), step * 180.0, 1)
        assert choice.names[0] == deep[step % len(deep)], step
        assert set(order) <= set(choice.names)


def test_r4_a_show_of_one_song_has_no_last_song_and_nothing_ahead():
    chooser, order = chooser_for(), dealt(a_view())
    one = chooser(a_view(n=1, N=1), ("Ocean",), 0, 1)
    assert (one.names[0], one.then) == ("sea", ())
    # of two songs the last comes home, whatever it is called
    assert chooser(a_view(n=2, N=2), ("", "Ocean"), 0, 1).names[0] == order[0] != "sea"
    assert asked(chooser, "Ocean", 180, N=1) == order[1]
    assert asked(chooser, "Ocean", 540, N=1) == program.BANDS_DEEP[CODE][3 % len(program.BANDS_DEEP[CODE])]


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


# ---------------------------------------------------------------- when the choice is made
CARRIES = (Spin, Landing, Opening, Ambient)


class Choices:
    """Stands in for the Chooser: a choice that says the song and part it was made for, and a list of all of them."""

    def __init__(self):
        self.made = []

    def __call__(self, view, titles, elapsed, step):
        part = (view.n, int(elapsed // 180))
        self.made.append(anim.Art(step, part, (f"song{part[0]}-part{part[1]}",)))
        return self.made[-1]

    @property
    def parts(self):
        return [art.part for art in self.made]


def playing(**settings):
    """A MenuRig on Playing whose Controller has `Choices`."""
    choices = Choices()
    rig = MenuRig(extra={"art_for": choices, "paper": True}, **settings).start_show()
    rig.choices = choices
    return rig


def art_on(**settings):
    """The same with the art open, about 46 s into the first song."""
    rig = playing(**settings)
    rig.run(46)
    assert rig.ctl.state == "ambient"
    return rig


def sent(rig):
    """The choice on the newest request that carries one."""
    return [r for r in rig.renderer.requests() if isinstance(r, CARRIES)][-1].data


def seek(rig, to):
    """The position is `to` at the next reading."""
    rig.pos = to - 1.0
    rig.run(1)


def silent(rig, seconds, pos=None):
    """Time goes by with every reading `pos`; None is a position that cannot be read."""
    for _ in range(int(seconds)):
        rig.clock.advance(1.0)
        rig.ctl.on_position(pos, 200.0, rig.clock())
        rig.ctl.step()


def test_r1_without_art_for_no_request_has_data_and_the_requests_are_the_same_with_it():
    posted = {}
    for name, extra in (("without", {}), ("with", {"art_for": Choices(), "paper": True})):
        rig = MenuRig(extra=extra).start_show()
        rig.run(190)  # into the second part, with the bar still moving: a post a second either way
        rig.press("play_pause")
        rig.run(2)
        posted[name] = [r for r in rig.renderer.requests() if isinstance(r, CARRIES)]
    assert {type(r) for r in posted["without"]} == set(CARRIES)
    assert all(r.data is None for r in posted["without"])
    assert all(isinstance(r.data, anim.Art) for r in posted["with"])
    assert posted["with"] == posted["without"]


def test_r1_todays_look_never_loads_the_chooser(monkeypatch):
    monkeypatch.delattr(timemachine.ui, "paper_art")
    monkeypatch.setitem(sys.modules, "timemachine.ui.paper_art", None)  # an import of it would now raise
    app, _ = looks_app("now")
    assert app.controller.art_for is None
    with pytest.raises(ImportError):
        looks_app("paper")


def test_r2_the_app_sends_the_choosers_answer_on_all_four_requests():
    app, renderer = looks_app("paper", ambient_delay_s=3)
    assert isinstance(app.controller.art_for, paper_art.Chooser)
    one_evening(app)
    requests = [r.message.request for r in renderer.requests() if isinstance(r, paper.Screen) and r.message]
    carried = [r for r in requests if isinstance(r, CARRIES)]
    assert {type(r) for r in carried} >= {Spin, Landing, Opening}
    for request in carried:
        assert isinstance(request.data, anim.Art) and request.data.names
        assert "Art(" not in repr(request)
    # the Opening brings the scene itself: the Ambient that follows it is not sent
    opening = next(r for r in carried if isinstance(r, Opening))
    view = opening.show
    assert opening.data.part[0] == view.n
    assert opening.data.names[0] == app.controller.art_for(view, (), 0.0, 0).names[0]
    steps = [r.data.step for r in carried]
    assert steps == sorted(steps) and len(set(steps)) > 1
    assert app.controller.art_for._venue_of(FIRST) == app._venue_of(FIRST)
    assert app.controller.art_for._artists() is app._snap.artists


def test_r2_a_new_opening_is_a_new_choice_with_a_higher_step():
    rig = playing()
    rig.run(46)
    first = next(r for r in rig.renderer.requests() if isinstance(r, Opening)).data
    rig.press("select")  # any control closes the art
    rig.run(46)
    second = [r for r in rig.renderer.requests() if isinstance(r, Opening)][-1].data
    assert second.part == first.part and second.step > first.step


def test_r2_with_the_art_closed_a_new_song_or_part_chooses_and_a_pause_keeps_the_last():
    rig = playing(visuals=True, ambient_delay_s=10_000)
    assert rig.choices.parts == [(1, 0)]  # the Landing
    rig.run(100)
    assert rig.choices.parts == [(1, 0)]
    seek(rig, 400.0)  # nothing is on to keep: the newest moment counts
    assert sent(rig).part == (1, 2)
    rig.ctl.on_position(410.0, 900.0, rig.clock(), track=2)
    rig.ctl.step()
    assert sent(rig).part == (3, 0)  # second 0: what was read may be the old song's
    rig.run(1)
    made = len(rig.choices.made)
    rig.press("play_pause")
    rig.ctl.call_done("pause")
    rig.ctl.on_position(rig.pos, 200.0, rig.clock(), track=4)
    rig.run(5)
    assert rig.ctl.state == "paused" and len(rig.choices.made) == made
    assert sent(rig) == rig.choices.made[-1]


@pytest.mark.parametrize("off", ["switch", "guard"])
def test_r2_with_the_art_off_there_is_no_choice(off):
    rig = playing(visuals=off != "switch")
    if off == "guard":
        rig.ctl.on_slow_scene("Ambient", 5.0)
    made = len(rig.choices.made)
    rig.run(200)
    rig.press("play_pause")
    assert sent(rig) is None
    assert len(rig.choices.made) == made


def test_r5_three_minutes_of_playing_is_a_step():
    rig = art_on()
    opened = sent(rig)
    rig.run(179 - rig.pos)
    assert sent(rig) == opened
    rig.run(2)
    assert sent(rig).part == (1, 1) and sent(rig).step == opened.step + 1
    rig.run(361 - rig.pos)
    assert sent(rig).part == (1, 2) and sent(rig).step == opened.step + 2
    assert rig.choices.parts[-2:] == [(1, 1), (1, 2)]


def test_r5_the_clock_alone_is_no_step():
    rig = art_on()
    silent(rig, 1, pos=178.0)  # a jump, so the next boundary is near
    made = len(rig.choices.made)
    silent(rig, 400, pos=178.0)  # the position stands still
    assert rig.ctl.offline and len(rig.choices.made) == made


def test_r5_a_new_song_is_a_step_at_second_0():
    rig = art_on()
    opened = sent(rig)
    rig.pos = 200.0
    rig.run(1, track=1)  # the reading that brings the song still has the old song's position
    assert sent(rig).part == (2, 0) and sent(rig).step == opened.step + 1
    rig.pos = 0.0
    rig.run(5, track=1)
    assert len(rig.choices.made) == 3  # landing, opening, song
    rig.run(181 - rig.pos, track=1)
    assert sent(rig).part == (2, 1)


def test_r5_a_choice_that_changes_alone_goes_out_within_a_second():
    rig = art_on()
    rig.run(170 - rig.pos)
    rig.ctl.on_position(170.0, 0.0, rig.clock())  # no duration: the bar stands still from here
    rig.ctl.step()
    posted = []
    for second in range(171, 200):
        count = len(rig.renderer.posts)
        rig.clock.advance(1.0)
        rig.ctl.on_position(float(second), 0.0, rig.clock())
        rig.ctl.step()
        if len(rig.renderer.posts) > count:
            posted.append((second, sent(rig).part))
    assert posted[-1] == (180, (1, 1))
    assert [second for second, _ in posted] in ([180], [171, 180])  # 171: the bar going to 0


@pytest.mark.parametrize("to", [200.0, 800.0], ids=["one-boundary", "four"])
def test_r6_a_seek_forward_keeps_the_scene_until_the_next_boundary_is_played_through(to):
    rig = art_on()
    opened = sent(rig)
    seek(rig, to)
    rig.run(5)
    assert sent(rig) == opened
    boundary = (to // 180 + 1) * 180
    rig.run(boundary - rig.pos - 1)
    assert sent(rig) == opened
    rig.run(2)
    assert sent(rig).part == (1, int(boundary // 180)) and sent(rig).step == opened.step + 1


@pytest.mark.parametrize("back_to", [170.0, 5.0], ids=["one-boundary", "three"])
def test_r6_a_seek_back_keeps_the_scene_and_playing_through_again_changes_it(back_to):
    rig = art_on()
    seek(rig, 560.0)
    rig.run(160)  # through 720
    opened = sent(rig)
    assert opened.part == (1, 4)
    seek(rig, back_to)
    rig.run(5)
    assert sent(rig) == opened
    boundary = (back_to // 180 + 1) * 180
    rig.run(boundary - rig.pos + 1)
    assert sent(rig).part == (1, int(boundary // 180)) and sent(rig).step == opened.step + 1


def test_r6_the_menu_over_the_art_follows_the_part_and_coming_back_chooses_nothing():
    rig = art_on()
    rig.press("month")
    assert rig.ctl.state == "menu"
    seek(rig, 170.0)
    made = len(rig.choices.made)
    rig.run(20)  # through 180 under the menu
    assert rig.choices.parts[made:] == [(1, 1)]
    rig.press("month")
    while rig.ctl.state != "ambient":
        rig.press("stop")
    assert sent(rig) == rig.choices.made[-1] and len(rig.choices.made) == made + 1


def test_r6_a_song_that_changes_under_a_menu_is_chosen_for_and_there_on_the_way_back():
    rig = art_on()
    rig.press("month")
    rig.run(3, track=1)
    made = rig.choices.made[-1]
    assert made.part == (2, 0)
    while rig.ctl.state != "ambient":
        rig.press("stop")
    assert sent(rig) == made == rig.choices.made[-1]


def test_r7_an_unknown_position_makes_no_step_and_its_return_is_a_seek():
    rig = art_on()
    opened = sent(rig)
    silent(rig, 400)  # nothing can be read
    assert sent(rig) == opened and len(rig.choices.made) == 2
    rig.pos = 600.0
    rig.run(1)
    assert sent(rig) == opened  # no step, and no deep list, from the return
    rig.run(721 - rig.pos)
    assert sent(rig).part == (1, 4)


def test_r7_a_stream_that_drops_out_and_comes_back_raises_no_step():
    rig = art_on()
    silent(rig, 1, pos=170.0)
    made = len(rig.choices.made)
    silent(rig, 30, pos=170.0)
    assert rig.ctl.offline
    rig.pos = 182.0
    rig.run(1)
    rig.run(5)
    assert not rig.ctl.offline and len(rig.choices.made) == made


def test_r7_with_the_art_closed_an_unknown_position_is_not_second_0():
    rig = playing(ambient_delay_s=10_000)
    seek(rig, 400.0)
    last, made = sent(rig), len(rig.choices.made)
    assert last.part == (1, 2)
    silent(rig, 30)
    assert sent(rig) == last and len(rig.choices.made) == made


def test_r7_an_opening_with_no_position_chooses_for_second_0():
    rig = playing()
    silent(rig, 46)
    assert rig.ctl.state == "ambient"
    assert next(r for r in rig.renderer.requests() if isinstance(r, Opening)).data.part == (1, 0)
    rig.pos = 600.0
    rig.run(3)
    assert sent(rig).part == (1, 0)  # just become known, which is not the same as just begun


def test_r7_the_old_songs_position_after_a_skip_raises_no_step():
    """A skip from the menu over the art: the room goes on naming the old track, then cannot say, then the new one.

    1. The art is on, near a boundary; the menu opens over it and skips.
    2. The room reports the old track, playing across the boundary.
    3. It reports nothing, then the new track from its start: only the skip itself has chosen.
    """
    rig = art_on()
    silent(rig, 1, pos=178.0)
    rig.press("month")
    rig.press("ffwd")
    rig.clock.advance(1.0)
    rig.ctl.step()
    assert ("jump_to", 1) in rig.commands()
    assert rig.choices.made[-1].part == (2, 0)
    made = len(rig.choices.made)
    rig.ctl.call_done("jump_to")
    for pos in (179.0, 180.0, 181.0):  # all inside the time the Controller gives a jump to land
        rig.clock.advance(0.5)
        rig.ctl.on_position(pos, 200.0, rig.clock(), 0)
        rig.ctl.step()
    silent(rig, 1)
    rig.pos = 0.0
    rig.run(10, track=1)
    assert rig.ctl.track == 1 and len(rig.choices.made) == made
    assert len(rig.ctl.tape.titles) == len(MENU_TITLES)


def test_r7_a_new_show_is_chosen_for_afresh():
    rig = art_on()
    seek(rig, 500.0)
    made = len(rig.choices.made)
    rig.turn("day")  # to the Dial
    rig.start_show("1977-05-08")
    assert rig.choices.parts[made:] == [(1, 0)]
    assert sent(rig) == rig.choices.made[-1]


def read(rig, after, pos):
    """One reading, `pos`, `after` seconds from the last."""
    rig.clock.advance(after)
    rig.ctl.on_position(pos, 200.0, rig.clock())
    rig.ctl.step()


@pytest.mark.parametrize("start, after, to, played", [
    (170.0, 1, 201.0, False),
    (178.0, 1, 183.9, True),
    (178.0, 1, 184.1, False),
    (178.0, 10, 183.1, True),
    (178.0, 10, 182.9, False),
], ids=["30-ahead", "ahead-inside", "ahead-outside", "behind-inside", "behind-outside"])
def test_r6_a_position_is_played_to_only_within_5_seconds_of_the_clock(start, after, to, played):
    rig = art_on()
    seek(rig, start)
    made = len(rig.choices.made)
    read(rig, after, to)
    assert rig.choices.parts[made:] == ([(1, 1)] if played else [])


def over_the_menu(rig):
    rig.press("month")


def over_a_message(rig):
    rig.ctl.show_notice("Title", "A message", "", None)


def over_the_volume(rig):
    open_row(rig, "volume")


@pytest.mark.parametrize("cover, state, control", [
    (over_the_menu, "menu", "stop"),
    (over_a_message, "notice", "select"),
    (over_the_volume, "volume", "stop"),
], ids=["menu", "message", "volume"])
def test_r6_under_a_cover_a_seek_is_no_step_and_playing_and_a_new_song_are(cover, state, control):
    rig = art_on()
    cover(rig)
    assert rig.ctl.state == state
    made = len(rig.choices.made)
    seek(rig, 400.0)  # over two boundaries: with the art closed this would choose
    seek(rig, 530.0)
    assert len(rig.choices.made) == made
    rig.run(12)  # played through 540
    assert rig.choices.parts[made:] == [(1, 3)]
    rig.run(3, track=1)
    assert rig.choices.parts[made:] == [(1, 3), (2, 0)]
    assert rig.ctl.state == state
    rig.press(control)
    assert rig.ctl.state == "ambient" and len(rig.choices.made) == made + 2
    assert sent(rig) == rig.choices.made[-1]


def test_r2_an_opening_chooses_for_the_seconds_of_now_and_after_a_closing_the_art_is_closed_again():
    def opened(rig):
        return [r for r in rig.renderer.requests() if isinstance(r, Opening)][-1].data.part

    rig = playing()
    seek(rig, 400.0)
    rig.run(50)
    assert rig.ctl.state == "ambient" and opened(rig) == (1, 2)
    rig.press("select")  # any control closes the art
    seek(rig, 900.0)  # nothing is on to keep
    assert rig.ctl.state == "playing" and rig.choices.parts[-1] == (1, 5)
    rig.run(50)
    assert rig.ctl.state == "ambient" and opened(rig) == (1, 5)


def test_r7_a_position_lost_and_back_in_step_with_the_clock_is_a_seek():
    rig = art_on()
    seek(rig, 170.0)
    made = len(rig.choices.made)
    for lost in (12, 200):  # back past 180, then past 360, just where the clock says
        silent(rig, lost)
        rig.pos += lost
        rig.run(1)
    assert len(rig.choices.made) == made
    rig.run(541 - rig.pos)
    assert rig.choices.parts[made:] == [(1, 3)]


def test_r7_a_stalled_stream_that_returns_in_step_with_the_clock_raises_no_step():
    rig = art_on()
    seek(rig, 179.0)
    made = len(rig.choices.made)
    silent(rig, 10, pos=179.0)
    assert rig.ctl.offline
    rig.run(1)  # 180, one second after the last reading of the stall
    assert not rig.ctl.offline and len(rig.choices.made) == made
    rig.run(361 - rig.pos)
    assert rig.choices.parts[made:] == [(1, 2)]


def test_r7_while_a_command_is_under_way_the_position_is_unknown():
    rig = playing(ambient_delay_s=10_000)
    seek(rig, 170.0)
    made = len(rig.choices.made)
    rig.hold("ffwd")  # the box shows 200 at once; the player has not answered
    assert ("seek", 30) in rig.commands()
    assert len(rig.choices.made) == made
    rig.ctl.call_done("seek")
    rig.pos = 200.0
    rig.run(1)
    assert rig.choices.parts[made:] == [(1, 1)]


def test_r7_while_a_skip_is_being_gathered_the_position_is_unknown():
    rig = playing(ambient_delay_s=10_000)
    seek(rig, 400.0)
    made = len(rig.choices.made)
    rig.press("rewind")  # on the first song: the same song from its start, sent a moment later
    rig.ctl.step()
    assert rig.ctl.track == 0 and len(rig.choices.made) == made
    read(rig, 1, 402.0)  # sent, and not answered
    assert ("jump_to", 0) in rig.commands() and len(rig.choices.made) == made
    rig.ctl.call_done("jump_to")
    rig.pos = 0.0
    rig.run(1)
    assert rig.choices.parts[made:] == [(1, 0)]


# ---------------------------------------------------------------- the scenes on the screen


def chosen(step, *names, song=1, part=0, then=()):
    return anim.Art(step=step, part=(song, part), names=names, then=then)


def scene_jobs(desk):
    return [job for job in desk.scene.builder.jobs if job.kind in program.SCENES]


def asked_for(desk):
    """The names of the scenes asked for so far, in order."""
    return [job.kind for job in scene_jobs(desk)]


def make_all(desk):
    desk.scene.builder.step()


def playing_with(data, show=GD):
    """A desk whose Playing has asked for what `data` names, and that is made."""
    desk = playing_desk()
    desk.post(Spin(show, data=data))
    look(desk)
    look(desk, 2.0)
    make_all(desk)
    return desk


def open_art(desk, data, show=GD):
    """The art opens and is left until the record has let go of it."""
    desk.post(Opening(show, data=data))
    look(desk)
    look(desk, 1.0)
    return desk.scene.part


def tell(desk, data, show=GD, after=0.1):
    """The app says `data` while the art is on; the picture after it."""
    desk.post(Ambient(show, data=data))
    return look(desk, after)


def is_a(scene, name):
    return type(scene) is (program.road.Drive if name == "drive" else program.SCENES[name])


def test_r8_closing_and_opening_in_one_part_gives_the_same_scene():
    desk = playing_with(chosen(1, "sea", "tunnel"))
    first = open_art(desk, chosen(2, "sea", "tunnel")).rose
    assert is_a(first, "sea")
    desk.post(Closing(GD))
    desk.post(Spin(GD, data=chosen(2, "sea", "tunnel")))
    look(desk, 1.0)
    assert open_art(desk, chosen(3, "sea", "tunnel")).rose is first
    assert asked_for(desk) == ["sea"]


def test_r8_a_scene_moved_on_from_the_one_before_is_kept_also_when_the_venue_comes():
    bare = dataclasses.replace(GD, venue="")
    desk = playing_with(chosen(1, "sea", "tunnel"), bare)
    part = open_art(desk, chosen(2, "sea", "tunnel"), bare)
    tell(desk, chosen(3, "sea", "tunnel", part=1), bare)  # the step would give the sea again, so it moves on
    make_all(desk)
    look(desk, 0.1)
    moved = part.rose
    assert is_a(moved, "tunnel")
    desk.post(Closing(bare))
    desk.post(Spin(GD, data=chosen(3, "sea", "tunnel", part=1)))  # with the venue: another stage
    look(desk, 1.0)
    make_all(desk)
    look(desk, 0.1)
    assert open_art(desk, chosen(4, "sea", "tunnel", part=1)).rose is moved
    assert asked_for(desk) == ["sea", "tunnel"]


def test_r9_the_scene_behind_the_dial_opens_and_the_next_songs_is_made_ahead():
    desk = playing_with(chosen(1, "sea", then=("kaleido", "sea")))
    assert kinds_of(desk) == ["dial", "sea"]
    ahead = scene_jobs(desk)[0].result[0]
    part = open_art(desk, chosen(2, "sea", then=("kaleido", "sea")))
    assert part.rose is ahead
    assert asked_for(desk) == ["sea", "kaleido"]  # nothing is missing: the next song's
    make_all(desk)
    coming = scene_jobs(desk)[1].result[0]
    tell(desk, chosen(3, "kaleido", "sea", song=2))  # the last song: nothing to make ahead
    assert part.rose is coming  # at once, on the first picture of the new song
    look(desk, 1.0)
    assert asked_for(desk) == ["sea", "kaleido"]
    tell(desk, chosen(4, "tunnel", song=2, part=1))  # a step to a scene that is not made
    assert part.rose is coming and asked_for(desk)[-1] == "tunnel"
    look(desk, 0.5)
    assert part.rose is coming
    make_all(desk)
    look(desk, 0.1)
    assert is_a(part.rose, "tunnel")


SKIPPED = ("sea", "tunnel", "kaleido", "rays", "scales", "donuts", "dish", "works", "scope", "tiedye")


def test_r10_songs_skipped_in_playing_begin_two_scenes_at_most_and_the_last_is_shown():
    desk = playing_with(chosen(1, SKIPPED[0]))
    for song, name in enumerate(SKIPPED[1:], 2):
        desk.post(Spin(GD, data=chosen(song, name, song=song)))
        look(desk, 0.5)
        make_all(desk)
    assert asked_for(desk) == ["sea"]  # none of them stood long enough
    look(desk, paper.AHEAD + 0.1)
    make_all(desk)
    assert asked_for(desk) == ["sea", "tiedye"]
    part = open_art(desk, chosen(11, "tiedye", song=10))
    assert is_a(part.rose, "tiedye") and len(asked_for(desk)) == 2


def test_r10_with_the_art_on_one_scene_is_made_at_a_time_and_a_cancelled_one_leaves_nothing(monkeypatch):
    begun, gate, real = threading.Event(), threading.Event(), paper._bloom
    made = []

    def held(name, view, stops):
        made.append(name)
        if name == "tunnel":
            begun.set()
            assert gate.wait(10)
        return real(name, view, stops)

    monkeypatch.setattr(paper, "_bloom", held)
    desk = playing_with(chosen(1, "sea"))
    part = open_art(desk, chosen(2, "sea"))
    builder = prebuild.Builder(90)
    jobs = []
    desk.scene.builder = type("Real", (), {"queue": lambda self, job: (jobs.append(job), builder.queue(job))})()
    try:
        tell(desk, chosen(3, "tunnel", part=1))
        assert begun.wait(10)
        for step, name in ((4, "kaleido"), (5, "rays")):
            tell(desk, chosen(step, name, part=step))
        assert [job.kind for job in jobs] == ["tunnel"] and jobs[0].cancelled
        gate.set()
        assert jobs[0].finished.wait(10)
        look(desk, 0.1)
        assert jobs[0].result is None and [job.kind for job in jobs] == ["tunnel", "rays"]
        assert jobs[1].finished.wait(10)
        look(desk, 0.1)
    finally:
        gate.set()
        builder.stop()
    assert is_a(part.rose, "rays") and made == ["sea", "tunnel", "rays"]


def test_r10_a_job_cancelled_while_it_is_made_drops_its_result():
    job = paper.Job("sea", lambda: (job.cancel(), "made")[1])
    job.build(0, {})
    assert job.begun and job.result is None
    finished = paper.Job("sea", lambda: "made")
    finished.build(0, {})
    finished.cancel()
    assert finished.result == "made"  # the Dial made ahead is read after it is cancelled


@pytest.fixture
def scenes_made(monkeypatch):
    """A weak reference to every scene made from now on."""
    made, real = [], paper.program.make

    def noted(kind, st, stops=None):
        scene = real(kind, st, stops)
        made.append(weakref.ref(scene))
        return scene

    monkeypatch.setattr(paper.program, "make", noted)
    return made


def alive(desk, made):
    desk.scene.builder.jobs.clear()  # the real builder lets a job go when it has ended
    gc.collect()
    return sum(1 for ref in made if ref() is not None)


CHEAP = ("rose", "kaleido", "rays", "scales", "tunnel")


def test_r11_the_scene_on_screen_and_two_more_at_most_are_kept(scenes_made):
    desk = playing_with(chosen(1, CHEAP[0]))
    step, most = 1, 0
    for song in range(1, 31):
        step += 1
        name, coming = CHEAP[song % 5], CHEAP[(song + 1) % 5]
        data = chosen(step, name, coming, song=song, then=(coming, CHEAP[(song + 2) % 5]))
        if song % 7 == 0:  # closed for this song
            desk.post(Closing(GD))
            desk.post(Spin(GD, data=data))
        elif desk.scene.part.kind == "art":
            tell(desk, data)
        else:
            open_art(desk, data)
        for _ in range(3):
            make_all(desk)
            look(desk, 0.7)
            most = max(most, alive(desk, scenes_made))
        if song % 11 == 0:  # a menu over it, and back
            say(desk, a_list("One", "Back"))
            look(desk, 0.1)
            tell(desk, data)
    assert 2 <= most <= 3 and len(scenes_made) > 10  # five names, so scenes were let go and made again


def test_r11_a_drop_and_a_pause_keep_what_is_made_and_another_show_keeps_nothing(scenes_made):
    desk = playing_with(chosen(1, "sea", then=("tunnel",)))
    part = open_art(desk, chosen(2, "sea", then=("tunnel",)))
    make_all(desk)
    look(desk, 0.1)
    del part
    desk.post(Spin(GD, state="pause"))
    look(desk, 0.1)
    desk.scene.drop()
    assert alive(desk, scenes_made) == 2
    desk.post(Ambient(GD, data=chosen(3, "sea", then=("tunnel",))))
    look(desk, 0.1)
    assert len(scenes_made) == 2  # the same two are used again
    desk.post(Spin(PHISH, data=chosen(4, "rays")))
    look(desk, 2.0)
    assert alive(desk, scenes_made) == 0


def test_r11_a_drop_cancels_an_unmade_scene_and_the_next_screen_asks_again():
    desk = playing_desk()
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk)
    look(desk, 2.0)
    job = scene_jobs(desk)[0]
    desk.scene.drop()
    assert job.cancelled
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk)
    look(desk, 2.0)
    assert asked_for(desk) == ["sea", "sea"] and not scene_jobs(desk)[1].cancelled


def test_r13_scenes_and_packs_are_made_on_ui_prebuild_alone(monkeypatch):
    calls = []

    def noted(what, real):
        def run(*args, **kwargs):
            calls.append((what, threading.current_thread().name))
            return real(*args, **kwargs)

        return run

    class Lock:
        def __init__(self, real):
            self.real = real

        def __enter__(self):
            calls.append(("lock", threading.current_thread().name))
            return self.real.__enter__()

        def __exit__(self, *args):
            return self.real.__exit__(*args)

        def acquire(self, *args, **kwargs):
            return self.real.acquire(*args, **kwargs)

        def release(self):
            self.real.release()

    artpack.clear()
    monkeypatch.setattr(artpack, "_lock", Lock(artpack._lock))
    monkeypatch.setattr(artpack, "_build", noted("pack", artpack._build))
    monkeypatch.setattr(gallery, "_fitted", noted("fit", gallery._fitted))
    monkeypatch.setattr(paper.program, "make", noted("scene", paper.program.make))
    desk, builder, jobs = Desk(), prebuild.Builder(90), []
    desk.scene.builder = type("Real", (), {"queue": lambda self, job: (jobs.append(job), builder.queue(job))})()

    def wait():
        for job in jobs:
            assert job.finished.wait(20) and not job.failed, job.kind

    try:
        desk.post(Spin(GD, data=chosen(1, "art", then=("bounce",))))
        look(desk)
        look(desk, 2.0)
        wait()
        open_art(desk, chosen(2, "art", then=("bounce",)))
        wait()
        tell(desk, chosen(3, "bounce", song=2))
        look(desk, 2.0)
        seen = list(calls)  # what the looks did; emptying the packs below takes the lock too
    finally:
        builder.stop()
        artpack.clear()
    assert is_a(desk.scene.part.rose, "bounce")
    assert {what for what, _ in seen} == {"scene", "pack", "fit", "lock"}
    assert {thread for _, thread in seen} == {"ui-prebuild"}


def broken(name, where):
    """The scene `name`, failing when it is made, at its first picture or at a later one."""
    real = program.SCENES[name]

    class Broken(real):
        def __init__(self, st):
            if where == "made":
                raise OSError("no card")
            super().__init__(st)

        def draw(self, t):
            if where == "first picture" or (where == "later picture" and t > 6.0):
                raise OSError("no card")
            return super().draw(t)

    return Broken


@pytest.mark.parametrize("where", ("made", "first picture"))
def test_r14_a_scene_that_fails_is_passed_over_and_tried_again_for_the_next_show(monkeypatch, where):
    monkeypatch.setitem(program.SCENES, "sea", broken("sea", where))
    desk = playing_with(chosen(1, "sea", "tunnel"))
    for _ in range(2):
        look(desk, 1.5)
        make_all(desk)
    part = open_art(desk, chosen(2, "sea", "tunnel"))
    assert is_a(part.rose, "tunnel")
    tell(desk, chosen(3, "sea", "tunnel", part=1))  # no second try in this show
    look(desk, 2.0)
    assert asked_for(desk) == ["sea", "tunnel"] and is_a(part.rose, "tunnel")
    desk.post(Spin(PHISH, data=chosen(4, "sea", "tunnel")))
    look(desk)
    desk.scene.builder.step()  # the other show's stage
    look(desk, 0.1)
    look(desk, 2.0)
    assert asked_for(desk)[-1] == "sea"


def test_r14_a_later_picture_that_fails_is_not_drawn_again_before_the_next_show(monkeypatch):
    monkeypatch.setitem(program.SCENES, "sea", broken("sea", "later picture"))
    desk = playing_with(chosen(1, "sea", "tunnel"))
    with pytest.raises(OSError):
        open_art(desk, chosen(2, "sea", "tunnel"))
    part = open_art(desk, chosen(3, "sea", "tunnel"))
    make_all(desk)
    look(desk, 0.1)
    look(desk, 1.0)
    assert is_a(desk.scene.part.rose, "tunnel") and asked_for(desk) == ["sea", "tunnel"]
    assert part is desk.scene.part
    next_show(desk, chosen(4, "sea", "tunnel"), PHISH)
    assert asked_for(desk) == ["sea", "tunnel", "sea"]
    with pytest.raises(OSError):  # it is drawn again, as far as the picture that fails
        open_art(desk, chosen(5, "sea", "tunnel"), show=PHISH)


def test_r14_with_every_scene_failing_the_screen_stays_and_each_is_tried_once(monkeypatch):
    for name in ("sea", "tunnel"):
        monkeypatch.setitem(program.SCENES, name, broken(name, "made"))
    desk = playing_with(chosen(1, "sea", "tunnel"))
    part = open_art(desk, chosen(2, "sea", "tunnel"))
    for step in range(3, 9):
        tell(desk, chosen(step, "sea", "tunnel", part=step), after=1.5)
        make_all(desk)
    assert asked_for(desk) == ["sea", "tunnel"]
    assert part.rose is None and not part.moving and desk.scene.rose_failed
    same(desk.scene.picture, part.under.picture(desk.now))
    next_show(desk, chosen(9, "sea", "tunnel"), PHISH)  # each has a try again, one at a time
    assert asked_for(desk) == ["sea", "tunnel", "sea"]
    look(desk)
    look(desk, paper.AHEAD + 0.1)
    assert asked_for(desk) == ["sea", "tunnel", "sea", "tunnel"]
    # one scene that is left stays when the others fail
    for name in ("sea", "tunnel"):
        monkeypatch.setitem(program.SCENES, name, broken(name, "made"))
    desk = playing_with(chosen(1, "rays"))
    part = open_art(desk, chosen(2, "rays"))
    shown = part.rose
    tell(desk, chosen(3, "sea", "tunnel", part=1))
    for _ in range(3):
        make_all(desk)
        look(desk, 1.5)
    assert part.rose is shown and not part.moving and asked_for(desk) == ["rays", "sea", "tunnel"]


def through_the_app(name, monkeypatch, opened=0.8, **settings):
    """A box whose owner lists the scene `name` alone, left alone until the art opens, and then for `opened`
    seconds. Also the scenes made, each with the times of the pictures drawn of it."""
    made, real = [], program.make

    def noted(kind, st, stops=None):
        scene, times = real(kind, st, stops), []
        draw = scene.draw
        scene.draw = lambda t: (times.append(t), draw(t))[1]
        made.append((scene, times))
        return scene

    monkeypatch.setattr(paper.program, "make", noted)
    box = landed_box(ambient_delay_s=6, bands={BAND: {"scenes": [name]}}, **settings)
    box.g.clock.advance(1.5)
    box.run(opened)
    assert box.app.controller.state == "ambient" and box.scene.part.rose is not None
    monkeypatch.setattr(paper.program, "make", real)
    return box, made


def one_picture(box):
    box.g.clock.advance(0.05)
    box.g.renderer.step()


def as_papermoon(box, name, times):
    """The picture on screen as `papermoon` draws it: the same show, song and second, after the same pictures."""
    part = box.scene.part
    reference = program.make(name, Night(part.under.night.v))
    for t in times:
        picture = reference.draw(t)
    return picture


def playing_at(night, box, at):
    """Playing of the song that plays on `box`, as `papermoon` draws it on `night` at the time `at`."""
    up = at - box.scene.up
    turn, flip = paper.motion.sign(up, len(night.turns))
    return playing_picture(night, at - box.scene.t0, turn, flip, page=paper.motion.page(up))


@pytest.mark.parametrize("name", sorted(program.SCENES))
def test_r15_each_scene_reaches_the_panel_as_papermoon_draws_it(name, monkeypatch, unslept):  # noqa: F811
    box, made = through_the_app(name, monkeypatch, opened=0.2)
    part = box.scene.part
    [(scene, times)] = [each for each in made if each[0] is part.rose]
    assert is_a(scene, name) and times == [6.0]
    one_picture(box)
    since = box.g.clock() - part.since
    assert part.opens and 0 < since < paper.motion.OPEN / 2  # the record is small: both pictures are seen
    # From the moon, by the record: from Playing as it was when the art came on, onto the scene's first picture
    night = Night(part.under.night.v)
    played = datetime.date.fromisoformat(FIRST)
    assert night.v.date == (played.month, played.day, played.year)
    old = playing_at(night, box, part.since)
    first = program.make(name, Night(part.under.night.v)).draw(6.0)
    p, turn = paper.motion.opening(since)
    opening = paper.record.through(night, old, first, p, paper.record.MX, paper.record.MY, paper.record.MR, turn)
    assert (opening != old).any() and (opening != first).any()
    same(box.scene.picture, opening)
    shows(box.g, core.to565(opening))
    for later in (1.0, 20.0):
        box.g.clock.advance(later)
        one_picture(box)
        same(box.scene.picture, as_papermoon(box, name, times))
        shows(box.g, core.to565(box.scene.picture))


@pytest.mark.parametrize("name", sorted(set(program.SCENES) - {"liquid"}))
def test_r20_a_scene_gives_the_same_picture_whatever_it_drew_before(name):
    view = paper.view_of(GD)
    fresh, used = paper._bloom(name, view)[0], paper._bloom(name, view)[0]
    for t in (31.0, 7.5):
        used.draw(t)
    same(used.draw(12.0), fresh.draw(12.0))


def test_r21_with_the_art_switched_off_no_scene_is_made():
    on = [False]
    desk = Desk()
    desk.scene = paper.Scene(playing_desk().scene.builder, lambda: desk.now, desk.scene.today, lambda: on[0])
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk)
    look(desk, 3.0)
    desk.post(Opening(GD, data=chosen(2, "sea")))
    look(desk, 3.0)
    assert asked_for(desk) == [] and desk.scene.part.rose is None
    on[0] = True
    look(desk, 0.1)
    assert asked_for(desk) == ["sea"]
    make_all(desk)
    look(desk, 0.1)
    look(desk, 1.0)
    on[0] = False  # during the show
    tell(desk, chosen(3, "tunnel", part=1), after=2.0)
    assert asked_for(desk) == ["sea"]
    on[0] = True
    look(desk, 0.1)
    assert asked_for(desk) == ["sea", "tunnel"]


OWN = (10, 10, 10, 255)  # dark on light: a shape


def put_art(home, manifest, files):
    put_pack(home / ".gizzstream" / "art", BAND, manifest, files)


def band_art_shown(tmp_path, monkeypatch, home, manifest=None, files=None, name="art", **settings):
    """The scene `name`, made of the band's pictures, and its picture a second after the opening on a box whose owner
    has the pack `manifest`."""
    folder = tmp_path / home
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    if manifest is not None:
        put_art(folder, manifest, files)
    artpack.clear()
    box, made = through_the_app(name, monkeypatch, **settings)
    box.g.clock.advance(1.0)
    one_picture(box)
    [(_, times)] = [each for each in made if each[0] is box.scene.part.rose]
    same(box.scene.picture, as_papermoon(box, name, times))
    shows(box.g, core.to565(box.scene.picture))
    return box.scene.part.rose, box.scene.picture.copy()


def test_r26_the_owners_pack_reaches_the_panel_and_a_bad_one_does_not(tmp_path, monkeypatch, unslept):  # noqa: F811
    stencil = {"pack": 1, "stencils": [{"file": "s.png"}]}
    files = {"s.png": png_bytes((60, 40), OWN)}
    try:
        built_in, without = band_art_shown(tmp_path, monkeypatch, "none")
        assert not built_in.own
        mine, shown = band_art_shown(tmp_path, monkeypatch, "mine", stencil, files)
        assert mine.own and (shown != without).any()
        # "replace" with nothing of the owner's own: the built-in drawings stay out, and the record's shape is left
        bare, replaced = band_art_shown(tmp_path, monkeypatch, "replace", {"pack": 1, "replace": True}, {})
        assert not bare.own and bare.art[0][0] is None and (replaced != without).any()
        too_large = {"s.png": files["s.png"] + bytes(artpack.MAX_FILE)}
        for home, manifest, content in (("broken", "{not json", {}), ("large", stencil, too_large)):
            scene, picture = band_art_shown(tmp_path, monkeypatch, home, manifest, content)
            assert not scene.own
            same(picture, without)
    finally:
        artpack.clear()


def test_r27_with_art_off_the_bouncing_icon_is_still_the_owners(tmp_path, monkeypatch, unslept):  # noqa: F811
    off = ui_settings.Settings(art=False)
    ui_settings.apply(off)  # as `app.main` does with what `ui.json` gave
    try:
        theirs, without = band_art_shown(tmp_path, monkeypatch, "none", name="bounce", art=False)
        mine, shown = band_art_shown(tmp_path, monkeypatch, "mine", {"pack": 1, "icon": "i.png"},
                                     {"i.png": png_bytes((12, 40), OWN)}, name="bounce", art=False)
        assert not mine.disc and mine.m.shape != theirs.m.shape and (shown != without).any()
    finally:
        ui_settings.apply(ui_settings.Settings())
        artpack.clear()


GOOD = png_bytes((60, 40), OWN)
# A pack of one stencil, one sprite and an icon, and what stands where its picture files should be
PICTURES = {"pack": 1, "stencils": [{"file": "s.png"}], "sprites": [{"file": "a.png"}], "icon": "i.png"}
BROKEN = {
    "pack.json is a folder": (None, {}),
    "pack.json is not text": (b"\xff\xfe\x00", {}),
    "pack.json is of another kind": (b'{"pack": 2, "icon": "i.png"}', {"i.png": GOOD}),
    "no picture files": (PICTURES, {}),
    "not pictures": (PICTURES, dict.fromkeys(("s.png", "a.png", "i.png"), b"not a picture")),
    "pictures cut off": (PICTURES, dict.fromkeys(("s.png", "a.png", "i.png"), GOOD[:len(GOOD) // 2])),
    "clear stencil and icon": ({**PICTURES, "sprites": []},
                               dict.fromkeys(("s.png", "i.png"), png_bytes((60, 40), (0, 0, 0, 0)))),
}


def scenes_of_the_pack(tmp_path, monkeypatch, home, manifest=None, files=None):
    """Band art and the icon, made as a box makes them with this pack in the home folder, each with some of the
    pictures the renderer would draw of it."""
    folder = tmp_path / home
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    if files is not None:
        pack = put_pack(folder / ".gizzstream" / "art", GD.collection, {}, files)
        if manifest is None:
            (pack / "pack.json").unlink()
            (pack / "pack.json").mkdir()
        elif isinstance(manifest, bytes):
            (pack / "pack.json").write_bytes(manifest)
        else:
            (pack / "pack.json").write_text(json.dumps(manifest), encoding="utf-8")
    artpack.clear()
    out = []
    for name in ("art", "bounce"):
        scene = paper._bloom(name, paper.view_of(GD))[0]
        out.append((scene, [scene.draw(t) for t in (paper.ART_FROM, 11.5, 28.0)]))
    return out


@pytest.mark.parametrize("broken_as", BROKEN)
def test_r26_a_broken_pack_leaves_the_built_in_art_and_icon(tmp_path, monkeypatch, broken_as):
    try:
        without = scenes_of_the_pack(tmp_path, monkeypatch, "none")
        with_it = scenes_of_the_pack(tmp_path, monkeypatch, "broken", *BROKEN[broken_as])
        assert not with_it[0][0].own
        for (_, expected), (_, drawn) in zip(without, with_it):
            for a, b in zip(expected, drawn):
                same(b, a)
    finally:
        artpack.clear()


def test_r26_broken_pictures_are_passed_over_for_the_good_one_beside_them(tmp_path, monkeypatch):
    manifest = {"pack": 1, "stencils": [{"file": "gone.png"}, {"file": "bad.png"}, {"file": "s.png"}],
                "sprites": [{"file": "bad.png"}], "icon": "bad.png"}
    try:
        without = scenes_of_the_pack(tmp_path, monkeypatch, "none")
        (art, _), (icon, drawn) = scenes_of_the_pack(tmp_path, monkeypatch, "one", manifest,
                                                    {"bad.png": GOOD[:40], "s.png": GOOD})
        assert art.own and len(art.art) == 1 and not icon.disc
        assert icon.m.shape != without[1][0].m.shape  # the good stencil, not the built-in icon
    finally:
        artpack.clear()


def test_r26_a_broken_pack_that_replaces_leaves_the_record_and_its_disc(tmp_path, monkeypatch):
    try:
        (art, _), (icon, _) = scenes_of_the_pack(tmp_path, monkeypatch, "replace", {**PICTURES, "replace": True}, {})
        assert not art.own and art.count == 0 and art.art[0][0] is None
        assert icon.disc
    finally:
        artpack.clear()


# ---------------------------------------------------------------- from one scene to the next

MIDDLE = (80, 64, 8)
DEAL = dataclasses.replace(GD, n=13, track="Deal")  # the song after the one `GD` says
NEW_SONG = chosen(3, "tunnel", song=2)


def fresh(name, night, seconds=paper.ART_FROM):
    """The picture of the scene `name` at `seconds` of its own time, drawn by a scene that has drawn nothing else."""
    scene = program.make(name, Night(night.v))
    first = scene.draw(paper.ART_FROM)
    return first if seconds == paper.ART_FROM else scene.draw(seconds)


def through_the_middle(night, old, new, since):
    p, turn = paper.motion.opening(since)
    return paper.record.through(night, old, new, p, *MIDDLE, turn)


def art_on_with(name, coming=None):
    """The art open on the scene `name`, with the next song's scene `coming` made."""
    then = (coming,) if coming else ()
    desk = playing_with(chosen(1, name, then=then))
    part = open_art(desk, chosen(2, name, then=then))
    make_all(desk)
    look(desk, 0.1)
    return desk, part


def test_r15_the_opening_is_the_record_from_the_moon_onto_the_scene():
    desk = playing_with(chosen(1, "sea"))
    desk.post(Opening(GD, data=chosen(2, "sea")))
    picture, start = look(desk).copy(), desk.now
    part = desk.scene.part
    old, first = part.under.picture(start), fresh("sea", part.night)
    moon = paper.record.MX, paper.record.MY, paper.record.MR
    for step in (0.0, 0.2, 0.2, 0.2):
        if step:
            picture = look(desk, step)
        p, turn = paper.motion.opening(desk.now - start)
        same(picture, paper.record.through(part.night, old, first, p, *moon, turn))
        assert part.moving and part.watch is None


def test_r16_a_change_opens_from_the_middle_between_two_still_pictures():
    desk, part = art_on_with("kaleido", "tunnel")
    old = desk.scene.picture.copy()
    picture, start = tell(desk, NEW_SONG), desk.now
    first = fresh("tunnel", part.night)
    assert is_a(part.rose, "tunnel") and part.since == start
    for step in (0.0, 0.2, 0.2, 0.2):
        if step:
            picture = look(desk, step)
        same(picture, through_the_middle(part.night, old, first, desk.now - start))
        assert part.moving and part.watch is None
    picture = look(desk, 0.3)
    same(picture, fresh("tunnel", part.night, paper.ART_FROM + desk.now - start - paper.motion.OPEN))
    assert not part.moving and part.watch is part.rose


def test_r16_a_step_during_a_change_is_picked_at_once_and_shown_after_it():
    desk, part = art_on_with("kaleido", "tunnel")
    tell(desk, chosen(3, "tunnel", song=2, then=("scales",)))
    tunnel, since = part.rose, part.since
    look(desk, 0.2)
    assert asked_for(desk) == ["kaleido", "tunnel"]  # nothing for the next song while the record is under way
    tell(desk, chosen(4, "rays", song=2, part=1, then=("scales",)))
    assert asked_for(desk)[-1] == "rays"
    make_all(desk)
    last = look(desk, 0.2).copy()
    assert part.rose is tunnel and part.since == since and part.moving
    picture = look(desk, 0.4)  # the first change is over
    assert is_a(part.rose, "rays") and part.since == desk.now and part.moving
    same(picture, through_the_middle(part.night, last, fresh("rays", part.night), 0.0))
    look(desk, 1.0)
    assert asked_for(desk)[-1] == "scales" and not part.moving


def test_r16_a_step_during_the_opening_is_shown_from_the_middle_after_it():
    desk = playing_with(chosen(1, "kaleido"))
    desk.post(Opening(GD, data=chosen(2, "kaleido")))
    look(desk)
    part, since = desk.scene.part, desk.now
    tell(desk, chosen(3, "tunnel", part=1))
    make_all(desk)
    last = look(desk, 0.6).copy()
    assert is_a(part.rose, "kaleido") and part.since == since
    picture = look(desk, 0.2)
    assert is_a(part.rose, "tunnel") and part.moving
    same(picture, through_the_middle(part.night, last, fresh("tunnel", part.night), 0.0))


# the moments of the reference strips of `tools/papermoon/strips.py`
OPENING_MOMENTS = (0.0333, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.7667, 0.8)
CLOSING_MOMENTS = (0, 0.0667, 0.1333, 0.2, 0.2667, 0.3333, 0.4, 0.45)


@pytest.fixture
def strip_show(monkeypatch):
    """The show the strips are drawn of, its Playing held at the moment they take it."""
    view, playing = DESIGN.gd().v, paper.playing
    monkeypatch.setattr(paper, "view_of", lambda show: view)
    monkeypatch.setattr(paper, "playing", lambda night, t, *args, **kwargs: playing(night, 5.0, *args, **kwargs))


def holds(name, pictures):
    reference = Image.open(pathlib.Path(__file__).parent / "reference" / "papermoon" / "anim" / f"{name}.png")
    difference = ui_samples.compare_strip(reference.convert("RGB"), [levels(core.to565(each)) for each in pictures])
    assert difference.ok, f"{name}: {difference}"


def test_r16_the_art_open_strip_holds_with_its_scene(strip_show):
    desk = playing_with(chosen(1, "tiedye", song=GD.n))  # the dye is that of the song's number
    desk.post(Opening(GD, data=chosen(2, "tiedye", song=GD.n)))
    start = desk.now
    pictures = []
    for moment in OPENING_MOMENTS:
        pictures.append(look(desk, start + max(0.0, moment - 1 / 30) - desk.now).copy())
    holds("art-open", pictures)


def test_r16_the_art_next_strip_holds_with_its_scenes(strip_show):
    desk = playing_desk()
    desk.post(Ambient(GD, data=chosen(1, "sea", song=GD.n, then=("rose",))))
    look(desk)
    make_all(desk)
    look(desk)  # a cut: the sea at the second the strip takes it
    make_all(desk)
    pictures = [tell(desk, chosen(2, "rose", song=GD.n + 1), after=0.0).copy()]
    start = desk.now
    for moment in OPENING_MOMENTS[1:]:
        pictures.append(look(desk, start + moment - 1 / 30 - desk.now).copy())
    holds("art-next", pictures)


def test_r16_the_art_close_strip_holds_with_its_scene(strip_show):
    desk = playing_desk()
    desk.post(Ambient(GD, data=chosen(1, "tiedye", song=GD.n)))
    look(desk)
    make_all(desk)
    look(desk)
    desk.post(Closing(GD))
    start = desk.now
    holds("art-close", [look(desk, start + moment - desk.now).copy() for moment in CLOSING_MOMENTS])


def test_r17_a_new_song_raises_its_name_at_once_and_the_change_starts_without_it():
    desk, part = art_on_with("kaleido")
    opened = part.since
    up = lambda since: paper.motion.named(desk.now - since)
    kaleido = lambda: fresh("kaleido", part.night, paper.ART_FROM + desk.now - opened - paper.motion.OPEN)
    named = tell(desk, NEW_SONG, DEAL, after=0.0)  # its scene is not made
    since, plain = desk.now, kaleido()
    same(named, plain)  # the name has not risen at all yet
    picture = look(desk, 0.5).copy()
    plain = kaleido()
    same(picture, paper.messages.caption(plain.copy(), part.night, up(since)))
    assert up(since) == 1 and (picture != plain).any()
    make_all(desk)
    picture = look(desk, 0.1)
    start, first = desk.now, fresh("tunnel", part.night)
    assert is_a(part.rose, "tunnel")
    for step in (0.0, 0.3):
        if step:
            picture = look(desk, step)
        expected = through_the_middle(part.night, plain, first, desk.now - start)
        same(picture, paper.messages.caption(expected, part.night, up(since)))


def test_r17_a_song_that_changes_during_a_change_raises_its_name_over_it():
    desk, part = art_on_with("kaleido")
    tell(desk, chosen(3, "tunnel", part=1))
    old = desk.scene.picture.copy()  # the scene on screen runs on until the next one is made
    make_all(desk)
    look(desk, 0.1)
    start = desk.now
    tell(desk, chosen(4, "tunnel", song=2), DEAL, after=0.1)
    since = desk.now
    picture = look(desk, 0.3)
    expected = through_the_middle(part.night, old, fresh("tunnel", part.night), desk.now - start)
    same(picture, paper.messages.caption(expected, part.night, paper.motion.named(desk.now - since)))


def test_r17_a_three_minute_step_raises_no_name():
    desk, part = art_on_with("kaleido")
    tell(desk, chosen(3, "tunnel", part=1))
    old = desk.scene.picture.copy()
    make_all(desk)
    picture = look(desk, 0.1).copy()
    start, first = desk.now, fresh("tunnel", part.night)
    same(picture, through_the_middle(part.night, old, first, 0.0))
    for step in (0.3, 1.0):
        picture = look(desk, step)
        since = desk.now - start
        if since < paper.motion.OPEN:
            same(picture, through_the_middle(part.night, old, first, since))
        else:
            same(picture, fresh("tunnel", part.night, paper.ART_FROM + since - paper.motion.OPEN))


@pytest.mark.parametrize("name_up", (False, True), ids=("no name", "name up"))
@pytest.mark.parametrize("at", (0.05, 0.6), ids=("early", "late"))
def test_r18_closing_during_a_change_starts_from_the_picture_on_screen(at, name_up):
    desk, part = art_on_with("kaleido", "tunnel")
    show = DEAL if name_up else GD
    tell(desk, NEW_SONG, show)
    shown = look(desk, at).copy()
    desk.post(Closing(show))
    posted_at = desk.now
    picture = look(desk, 0.01)
    p, turn = paper.motion.closing(desk.now - posted_at)
    same(picture, closing_frame(part, shown, p, turn))  # all of it, however little the record had opened
    assert part.moving and part.watch is None
    look(desk, 0.5)
    assert desk.scene.part.kind == "playing"


def over_a_menu(desk):
    say(desk, a_list("One", "Back"))
    look(desk, 0.1)


def open_and_unnamed(desk, part, name):
    """The scene `name` is there, open: its first picture, with no record around it and no name over it."""
    assert desk.scene.part is part and is_a(part.rose, name) and not part.moving and not part.opens
    same(desk.scene.picture, fresh(name, part.night))


def test_r19_a_menu_over_a_change_ends_it():
    desk, part = art_on_with("kaleido", "tunnel")
    tell(desk, NEW_SONG, DEAL)
    look(desk, 0.2)
    over_a_menu(desk)
    tell(desk, NEW_SONG, DEAL)
    open_and_unnamed(desk, part, "tunnel")
    look(desk, 1.0)
    same(desk.scene.picture, fresh("tunnel", part.night, paper.ART_FROM + 1.0))


def test_r19_a_scene_that_became_ready_under_a_menu_is_there_open():
    desk, part = art_on_with("kaleido")
    tell(desk, chosen(3, "tunnel", part=1))  # asked for, and not made yet
    over_a_menu(desk)
    make_all(desk)
    tell(desk, chosen(3, "tunnel", part=1))
    open_and_unnamed(desk, part, "tunnel")


def test_r19_a_scene_still_being_made_after_a_menu_comes_from_the_middle():
    desk, part = art_on_with("kaleido")
    tell(desk, NEW_SONG, DEAL)
    over_a_menu(desk)
    tell(desk, NEW_SONG, DEAL)
    open_and_unnamed(desk, part, "kaleido")
    old = desk.scene.picture.copy()
    make_all(desk)
    picture = look(desk, 0.1)
    assert is_a(part.rose, "tunnel") and part.moving
    same(picture, through_the_middle(part.night, old, fresh("tunnel", part.night), 0.0))


def test_r19_after_a_song_changed_under_a_menu_the_scene_is_back_and_the_new_one_comes_from_the_middle():
    desk, part = art_on_with("kaleido", "tunnel")  # the new song's scene is made already
    over_a_menu(desk)
    tell(desk, NEW_SONG, DEAL)
    open_and_unnamed(desk, part, "kaleido")
    old = desk.scene.picture.copy()
    picture = look(desk, 0.1)
    start, first = desk.now, fresh("tunnel", part.night)
    assert is_a(part.rose, "tunnel") and part.moving
    same(picture, through_the_middle(part.night, old, first, 0.0))
    picture = look(desk, 0.3)
    same(picture, through_the_middle(part.night, old, first, desk.now - start))


# ---------------------------------------------------------------- controls first


class ByHand(prebuild.Builder):
    """The real builder with no thread of its own: the test steps it, one job a step, in the order queued."""

    def __init__(self):
        super().__init__(90)
        self.stop()  # stopped before it was used, so that `queue` starts nothing
        self.jobs = []
        self.queued = lambda job: None

    def queue(self, job):
        self.jobs.append(job)
        super().queue(job)
        self.queued(job)

    def run(self):
        while self.step():
            pass


class Held(Desk):
    """A `Desk` whose posts go through a `Front`, so that YEAR can be held over the screen it posted."""

    def __init__(self):
        self.now = 1000.0
        self.renderer = RecordingRenderer()
        self.front = paper.Front(self.renderer, ByHand(), lambda: self.now, str, datetime.date.today, lambda: True)
        self.scene = self.front.scene

    def post(self, request):
        self.front.post(request)
        self.scene.take(self.renderer.requests()[-1].message)

    def hold(self):
        self.front.hold(paper.SAVE_HOLD)

    def build(self):
        self.scene.builder.run()


class Hooked(paper.Job):
    """A scene job that calls out between the read of its mark and the note that it has begun, and when it has
    just been marked."""

    before_begun = after_mark = staticmethod(lambda: None)

    def __setattr__(self, name, value):
        if name == "begun" and value:
            self.before_begun()
        super().__setattr__(name, value)
        if name == "put_off" and value:
            self.after_mark()


@pytest.fixture
def order(monkeypatch):
    """What is made from now on, in the order made: the name of a scene, else what a control needed."""
    made = []

    def noted(owner, maker, what):
        real = getattr(owner, maker)

        def run(*args):
            made.append(what(args))
            return real(*args)

        monkeypatch.setattr(owner, maker, run)

    noted(paper, "_bloom", lambda args: args[0])
    noted(paper, "_prepared", lambda args: "landing")
    noted(paper, "_made_stage", lambda args: "stage")
    noted(favorites, "prepare", lambda args: "postmark")
    return made


def with_a_scene_waiting(order, show=GD):
    """Playing, the Dial made ahead, and the job of the sea in the builder, not begun."""
    desk = Held()
    desk.post(Spin(show, data=chosen(1, "sea")))
    look(desk)
    look(desk, 2.0)
    desk.scene.builder.step()  # the Dial
    assert asked_for(desk) == ["sea"] and not scene_jobs(desk)[0].finished.is_set() and order == []
    return desk


def to_playing(desk):
    """The flight that is on is drawn to its end."""
    for _ in range(200):
        if desk.scene.part.kind != "flight":
            break
        look(desk, 0.1)
        desk.build()
        assert asked_for(desk) == ["sea"] or desk.scene.part.kind == "playing"
    assert desk.scene.part.kind == "playing"


def test_r12_a_postmark_is_cut_before_a_waiting_scene_which_is_then_asked_for_at_once(order):
    desk = with_a_scene_waiting(order)
    first = scene_jobs(desk)[0]
    desk.hold()
    assert first.put_off and not first.cancelled
    look(desk, 0.1)
    assert asked_for(desk) == ["sea"]  # the job has not ended: it is not asked for again yet
    desk.build()
    assert order == ["postmark"] and first.finished.is_set() and not first.begun
    look(desk, 0.1)  # well within the wait that a new wish has
    assert asked_for(desk) == ["sea", "sea"]
    for _ in range(3):
        desk.build()
        look(desk, 1.5)
    assert order == ["postmark", "sea"] and asked_for(desk) == ["sea", "sea"]


@pytest.mark.parametrize("moment", ("just before", "in the middle", "just after"))
def test_r12_a_hold_around_the_beginning_of_a_scene_job_loses_neither_the_scene_nor_the_wish(order, monkeypatch,
                                                                                            moment):
    desk = with_a_scene_waiting(order)
    job = scene_jobs(desk)[0]
    if moment == "just before":
        desk.hold()
    elif moment == "in the middle":
        job.__class__ = Hooked
        job.before_begun = desk.hold
    else:  # the job has begun, and is making
        real = paper._bloom
        monkeypatch.setattr(paper, "_bloom", lambda *args: (desk.hold(), real(*args))[1])
    for _ in range(3):
        desk.build()
        look(desk, 0.1)
    assert sorted(order) == ["postmark", "sea"]
    assert job.put_off and not job.cancelled and job.begun == (moment != "just before")
    assert len(asked_for(desk)) == (2 if moment == "just before" else 1)
    assert is_a(open_art(desk, chosen(2, "sea")).rose, "sea") and order.count("sea") == 1


def test_r12_the_postmark_is_queued_before_the_scene_job_is_marked(order):
    desk = with_a_scene_waiting(order)
    job = scene_jobs(desk)[0]

    def others_take_their_turn():  # the builder ends the job, and the renderer asks again
        desk.scene.builder.step()
        look(desk, 0.1)

    job.__class__ = Hooked
    job.after_mark = others_take_their_turn
    desk.hold()
    desk.build()
    assert order == ["postmark", "sea"]


def test_r12_a_hold_sees_a_scene_job_as_soon_as_it_is_queued(order):
    desk = Held()
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk)
    desk.scene.builder.queued = lambda job: job.kind == "sea" and desk.hold()
    look(desk, 2.0)
    assert scene_jobs(desk)[0].put_off


@pytest.mark.parametrize("trip", (Travel(GD, 1968), RandomTrip(GD, (1968, 1969))), ids=("travel", "random"))
@pytest.mark.parametrize("covered", (False, True), ids=("open", "under a menu"))
def test_r12_a_flight_to_the_show_that_plays_asks_for_and_begins_no_scene(order, trip, covered):
    desk = with_a_scene_waiting(order)
    job = scene_jobs(desk)[0]
    desk.post(trip)
    desk.build()  # before the first 0.45 s are over: the flight has not asked for its stage
    assert order == [] and desk.scene.part._job is None
    assert job.finished.is_set() and not job.begun and not job.cancelled
    if covered:
        say(desk, a_list("One", "Back"))
    for _ in range(30):
        look(desk, 0.1)
        desk.build()
    assert asked_for(desk) == ["sea"]
    desk.post(Landing(GD))
    to_playing(desk)
    look(desk, paper.AHEAD + 0.1)
    desk.build()
    assert order == ["landing", "sea"] and asked_for(desk) == ["sea", "sea"]


def test_r12_a_landings_stage_is_built_before_a_waiting_scene_which_comes_once_after_it(order):
    desk = with_a_scene_waiting(order)
    job = scene_jobs(desk)[0]
    desk.post(Landing(GD))  # no Travel before it
    desk.build()
    assert order == ["landing"] and job.finished.is_set() and not job.begun
    to_playing(desk)
    for _ in range(3):
        look(desk, paper.AHEAD + 0.1)
        desk.build()
    assert order == ["landing", "sea"] and asked_for(desk) == ["sea", "sea"]


def test_r12_a_landings_stage_asked_for_late_goes_before_a_scene_that_was_queued_under_the_flight(order):
    desk = with_a_scene_waiting(order)
    desk.post(Travel(GD, 1968))
    scene_jobs(desk)[0].put_off = False  # undo the flight's mark, so that the stage's own request is seen to set it
    look(desk, paper.FLIGHT_ALONE + 0.1)
    desk.build()
    assert order == ["landing"]


def test_r12_a_new_stage_of_the_show_that_plays_is_made_before_a_waiting_scene(order):
    desk = with_a_scene_waiting(order, dataclasses.replace(GD, venue=""))
    desk.post(Spin(GD, data=chosen(1, "sea")))  # the venue has come: another stage
    desk.build()
    assert order == ["stage"] and asked_for(desk) == ["sea"]
    look(desk, 0.1)
    desk.build()
    assert order == ["stage", "sea"] and asked_for(desk) == ["sea", "sea"]


def test_r12_nothing_is_asked_for_while_another_shows_stage_is_awaited(order):
    desk = with_a_scene_waiting(order)
    desk.post(Spin(PHISH, data=chosen(2, "rays")))
    look(desk, 0.5)
    assert asked_for(desk) == ["sea"] and scene_jobs(desk)[0].cancelled
    desk.build()
    look(desk, 0.1)
    look(desk, paper.AHEAD + 1.0)
    desk.build()
    assert order == ["stage", "rays"]


def test_r12_a_put_off_job_ends_also_where_the_builder_ends_only_a_job_it_has_built():
    desk = playing_desk()
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk)
    look(desk, 2.0)
    desk.scene.put_off_scene()
    make_all(desk)
    look(desk, 0.1)
    assert asked_for(desk) == ["sea", "sea"]
    make_all(desk)
    assert is_a(open_art(desk, chosen(2, "sea")).rose, "sea")


@pytest.mark.parametrize("show", (GD, PHISH), ids=("another scene", "another show"))
@pytest.mark.parametrize("ended", (False, True), ids=("waiting", "ended"))
def test_r10_a_put_off_job_that_is_not_wanted_any_more_is_not_made(order, show, ended):
    desk = with_a_scene_waiting(order)
    first = scene_jobs(desk)[0]
    desk.hold()
    if ended:
        desk.build()
    desk.post(Spin(show, data=chosen(2, "tunnel", song=2)))
    look(desk, 0.1)
    assert asked_for(desk) == ["sea"]  # the new wish has its own wait
    assert first.cancelled != ended
    for _ in range(3):
        desk.build()
        look(desk, paper.AHEAD + 0.1)
    assert "sea" not in order and order.count("tunnel") == 1 and asked_for(desk) == ["sea", "tunnel"]


def test_r11_a_postmark_and_a_flight_keep_the_scene_that_is_made(order):
    desk = with_a_scene_waiting(order)
    desk.build()
    look(desk, 0.1)
    desk.hold()
    desk.post(Travel(GD, 1968))
    look(desk, 0.1)
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk, paper.AHEAD + 0.1)
    desk.build()
    assert is_a(open_art(desk, chosen(2, "sea")).rose, "sea")
    assert order.count("sea") == 1 and asked_for(desk) == ["sea"]


def test_r13_a_hold_over_a_waiting_scene_queues_and_marks_and_does_nothing_more(order):
    desk = with_a_scene_waiting(order)
    desk.scene._lock = None  # a hold that waited for it would fail
    desk.hold()
    assert order == [] and [job.kind for job in desk.scene.builder.jobs[-2:]] == ["sea", "postmark"]
    assert desk.scene.builder.jobs[-2].put_off


# ---------------------------------------------------------------- the jobs: skips, late ends, failures
TEN = ("rays", "scales", "donuts", "dish", "works", "scope", "tiedye", "rose", "bounce", "sea")


def during_the_first_scene(monkeypatch, act):
    """`act()` is called while the first scene from now on is being made, so its job has begun and has not ended.
    No thread: whoever steps the builder is inside that job, and `act` is all that happens meanwhile."""
    real, waiting = paper._bloom, [act]

    def making(*args):
        if waiting:
            waiting.pop()()
        return real(*args)

    monkeypatch.setattr(paper, "_bloom", making)


@pytest.mark.parametrize("each_made", (False, True), ids=("only the last is made", "each is made"))
@pytest.mark.parametrize("apart", (0.5, 0.05), ids=("art open", "art changing"))
def test_r10_ten_skips_with_the_art_on_end_on_the_last_and_keep_three_scenes_at_most(scenes_made, apart, each_made):
    """1. The art is on one scene; 0.05 s apart, all ten skips also fall into one change of scene.
    2. Ten songs are skipped to. `each_made`: the builder gets its turn after every one, else only after the last.
    3. As many scenes are made as the builder had turns with a new wish; no more than three are alive at any time.
    4. The scene of the last song is the one that stays."""
    changing = apart < 0.1
    desk, part = art_on_with("kaleido", "tunnel" if changing else None)
    if changing:
        tell(desk, NEW_SONG)
        assert part.moving and is_a(part.rose, "tunnel")
    before, most = len(scenes_made), 0
    for song, name in enumerate(TEN, 3):
        tell(desk, chosen(song + 1, name, song=song), after=apart)
        if each_made:
            make_all(desk)
            most = max(most, alive(desk, scenes_made))
    for _ in range(3):
        make_all(desk)
        look(desk, paper.motion.OPEN + 0.1)
    assert len(scenes_made) - before == (len(TEN) if each_made else 1)
    assert is_a(part.rose, TEN[-1]) and not part.moving
    assert max(most, alive(desk, scenes_made)) <= 3


@pytest.mark.parametrize("outcome", ("a scene", "a failure"))
@pytest.mark.parametrize("moment", ("made and not taken in", "still being made"))
def test_r11_what_a_scene_job_of_a_show_that_was_left_ends_with_is_not_taken(monkeypatch, moment, outcome):
    """1. A show's sea is asked for.
    2. Another show comes, either while the sea is being made, or after it has ended under a menu, where nothing
       has looked at the job.
    3. The other show asks for a sea of its own and gets that one: not the old show's picture, and not its failure."""
    real = paper._bloom
    desk = playing_desk()
    other = Spin(PHISH, data=chosen(2, "sea", "tunnel"))
    results = []

    def first(*args):
        monkeypatch.setattr(paper, "_bloom", real)
        if moment == "still being made":
            desk.post(other)
            look(desk)
        if outcome == "a failure":
            raise OSError("no card")
        results.append(real(*args))
        return results[0]

    monkeypatch.setattr(paper, "_bloom", first)
    desk.post(Spin(GD, data=chosen(1, "sea", "tunnel")))
    look(desk)
    look(desk, 2.0)
    if moment == "made and not taken in":
        say(desk, a_list("One", "Back"))
        look(desk, 0.1)
    make_all(desk)
    if moment == "made and not taken in":
        assert scene_jobs(desk)[0].finished.is_set()
        desk.post(other)
    for _ in range(3):
        look(desk, paper.AHEAD + 0.1)
        make_all(desk)
    part = open_art(desk, chosen(3, "sea", "tunnel"), PHISH)
    assert asked_for(desk) == ["sea", "sea"]
    assert is_a(part.rose, "sea") and all(part.rose is not scene for scene, _ in results)


def test_r11_a_drop_while_a_scene_is_made_drops_its_result_and_asks_again_only_once_it_has_ended(monkeypatch):
    desk = playing_desk()
    meanwhile = []

    def drop_and_come_back():
        desk.scene.drop()
        desk.post(Spin(GD, data=chosen(1, "sea")))
        look(desk)
        look(desk, 2.0)
        meanwhile.append(asked_for(desk))

    during_the_first_scene(monkeypatch, drop_and_come_back)
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk)
    look(desk, 2.0)
    make_all(desk)  # the Dial and the first sea, during which all of the above happens
    job = scene_jobs(desk)[0]
    assert meanwhile == [["sea"]] and job.cancelled and job.result is None
    look(desk, paper.AHEAD + 0.1)
    assert asked_for(desk) == ["sea", "sea"]
    make_all(desk)
    assert is_a(open_art(desk, chosen(2, "sea")).rose, "sea")


@pytest.mark.parametrize("covered", (False, True), ids=("open", "under a menu"))
def test_r12_a_flight_while_a_scene_is_made_keeps_it_and_asks_for_none(order, monkeypatch, covered):
    desk = with_a_scene_waiting(order)
    job = scene_jobs(desk)[0]

    def fly():
        desk.post(Travel(GD, 1968))
        if covered:
            say(desk, a_list("One", "Back"))
        look(desk, paper.FLIGHT_ALONE + 0.1)

    during_the_first_scene(monkeypatch, fly)
    desk.build()
    assert job.begun and not job.cancelled and job.result is not None
    for _ in range(20):
        look(desk, 0.1)
        desk.build()
    assert asked_for(desk) == ["sea"]
    desk.post(Landing(GD))
    to_playing(desk)
    look(desk, paper.AHEAD + 0.1)
    desk.build()
    assert open_art(desk, chosen(2, "sea")).rose is job.result[0]
    assert order == ["sea", "landing"] and asked_for(desk) == ["sea"]


@pytest.mark.parametrize("held_first", (True, False), ids=("hold before the step is drawn", "hold after it"))
def test_r12_a_hold_in_the_round_of_a_step_has_the_postmark_cut_first(order, held_first):
    """With the art on, the next song's scene is waiting. The step wants another one, at once: whichever of the
    hold and the step's picture comes first, the postmark is cut before it, and the one not wanted is not made."""
    desk = with_a_scene_waiting(order)
    desk.build()
    desk.post(Opening(GD, data=chosen(2, "sea", then=("rays",))))
    look(desk)
    look(desk, 1.0)
    assert asked_for(desk) == ["sea", "rays"] and order == ["sea"]
    desk.post(Ambient(GD, data=chosen(3, "tunnel", part=1)))
    if held_first:
        desk.hold()
    look(desk, 0.1)
    if not held_first:
        desk.hold()
    for _ in range(3):
        desk.build()
        look(desk, 0.1)
    assert order == ["sea", "postmark", "tunnel"]
    assert is_a(desk.scene.part.rose, "tunnel")


def test_r9_the_first_scene_of_each_show_is_asked_for_without_a_wait():
    desk = playing_desk()
    desk.post(Spin(GD, data=chosen(1, "sea")))
    look(desk)
    look(desk, paper.AHEAD + 0.01)  # the first picture that may make anything ahead
    assert asked_for(desk) == ["sea"]
    desk.post(Spin(PHISH, data=chosen(2, "rays")))
    look(desk)
    make_all(desk)  # the other show's stage
    look(desk)
    look(desk, paper.AHEAD + 0.01)
    assert asked_for(desk) == ["sea", "rays"]


ALL_SCENES = tuple(sorted(program.SCENES))


def breaking_every_scene(monkeypatch, where):
    """Stands in for every scene, one that fails at `where`; returns the names it was made with, in order. The
    scenes themselves are not drawn: what happens after a failure does not depend on their pictures."""
    tries = []

    def make(kind, st, stops=None):
        tries.append(kind)

        class Broken:
            def draw(self, t):
                if where == "first picture" or (where == "later picture" and t > paper.ART_FROM):
                    raise OSError("no card")
                return Night(st.v).g.lamp.copy()  # the gel's own array is shared by every Night

        if where == "made":
            raise OSError("no card")
        return Broken()

    monkeypatch.setattr(paper.program, "make", make)
    return tries


@pytest.mark.parametrize("where", ("made", "first picture"))
def test_r14_every_scene_that_cannot_be_made_is_tried_once_and_one_at_a_time(monkeypatch, where):
    tries = breaking_every_scene(monkeypatch, where)
    data = chosen(1, *ALL_SCENES)
    desk = playing_with(data)
    for done in range(1, len(ALL_SCENES) + 3):
        for _ in range(3):  # pictures with no turn for the builder ask for nothing more
            look(desk, paper.AHEAD + 0.1)
        assert asked_for(desk) == list(ALL_SCENES[:done + 1])
        make_all(desk)
    assert tries == list(ALL_SCENES)
    part = open_art(desk, chosen(2, *ALL_SCENES))
    for _ in range(3):
        make_all(desk)
        look(desk, 1.5)
    assert tries == list(ALL_SCENES) and part.rose is None and not part.moving and desk.scene.rose_failed


def test_r14_every_scene_that_fails_at_a_later_picture_is_drawn_that_far_once(monkeypatch):
    tries = breaking_every_scene(monkeypatch, "later picture")
    data = chosen(2, *ALL_SCENES)
    desk = playing_desk()
    for name in ALL_SCENES:
        desk.post(Opening(GD, data=data))
        look(desk)
        make_all(desk)
        look(desk, 0.1)
        assert desk.scene.part.shown == name
        with pytest.raises(OSError):
            look(desk, 1.0)  # past the record, where the scene runs on
    desk.post(Opening(GD, data=data))
    for _ in range(3):
        look(desk, 1.5)
        make_all(desk)
    assert tries == list(ALL_SCENES) == asked_for(desk)
    assert desk.scene.part.rose is None and not desk.scene.part.moving


def test_r13_the_chooser_draws_nothing_and_reads_no_file(monkeypatch):
    """A first choice of a show with everything that could tempt it: the owner's list and cues, the drive with its
    later dates, and a later step."""
    touched = []
    bands = {CODE: {"scenes": ["drive", "art"], "cues": [[["harry"], "sea"]]}}
    chooser = paper_art.Chooser(ui_settings.Settings(bands=bands), lambda: {"1996-01-01": (CODE,)},
                                lambda iso: touched.append("venue") or "")
    view = a_view(venue="Barton Hall, Ithaca, NY")
    with monkeypatch.context() as patch:
        for owner, name in (("builtins", "open"), ("io", "open"), ("os", "open"), ("os", "stat"), ("os", "scandir"),
                            ("os", "listdir"), ("PIL.Image", "new"), ("PIL.Image", "open"), ("PIL.ImageDraw", "Draw"),
                            ("timemachine.ui.papermoon.core", "shape"),
                            ("timemachine.ui.papermoon.program", "make")):
            real = getattr(sys.modules[owner], name)
            patch.setattr(sys.modules[owner], name,
                          lambda *a, _what=f"{owner}.{name}", _real=real, **k: (touched.append(_what), _real(*a, **k))[1])
        chooser(view, ("Harry Hood", "Bertha"), 0, 1)
        choice = chooser(view, ("Harry Hood", "Bertha"), 200, 2)
    assert touched == []
    assert choice.names and chooser.tour == ("1996-01-01",)


# ---------------------------------------------------------------- a scene that is drawn too slowly
def left_out_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == paper.__name__ and r.getMessage().startswith("paper: ")]


def settled(desk):
    """The art once the scene it now wants is made and the record has let go of it."""
    look(desk, 0.1)  # asked for
    make_all(desk)
    look(desk, 0.1)
    look(desk, paper.motion.OPEN + 0.1)
    return desk.scene.part


def test_r22_a_slow_scene_is_left_out_and_the_next_comes_from_the_middle(caplog):
    caplog.set_level("INFO", logger=paper.__name__)
    names = ("sea", "tunnel", "rays", "kaleido")
    desk = playing_with(chosen(1, *names))
    part = open_art(desk, chosen(2, *names))
    first = part.rose
    assert is_a(first, "sea") and part.watch is first

    assert desk.scene.slow(9.8) is False
    assert desk.scene.slow(9.8) is False  # the same scene again counts nothing
    assert left_out_lines(caplog) == ["paper: sea left out, 9.8 a second"]
    assert " late, " not in left_out_lines(caplog)[0]
    assert not [key for key in desk.scene._kept if key[0] == "sea"]
    look(desk, 0.1)
    assert part.rose is first and part.watch is None  # it stays on until the next one is made

    make_all(desk)
    look(desk, 0.1)
    assert is_a(part.rose, "tunnel") and part.opens and part._at == paper.FROM_MIDDLE
    assert part.watch is None  # none during a change
    part = settled(desk)
    assert part.watch is part.rose

    assert desk.scene.slow(8.0) is False  # the second
    part = settled(desk)
    assert is_a(part.rose, "rays")
    assert desk.scene.slow(7.0) is True  # the third ends the art
    assert [line.split()[1] for line in left_out_lines(caplog)] == ["sea", "tunnel", "rays"]
    assert desk.scene.visuals()  # the owner's switch is as it was
    asked = asked_for(desk)
    shown = part.rose
    tell(desk, chosen(3, *names, part=1), after=paper.AHEAD + 1.0)
    make_all(desk)
    look(desk, 0.1)
    assert asked_for(desk) == asked and part.rose is shown and part.watch is None


@pytest.mark.parametrize("data", (chosen(3, "sea", "tunnel"),
                                  anim.Art(step=3, part=(1, 0), names=("sea",), spare=("tunnel",))),
                         ids=("the list has another", "the spare"))
def test_r22_a_scene_that_was_too_slow_is_not_picked_again_in_any_show(data):
    desk = playing_with(data)
    open_art(desk, data)
    desk.scene.slow(9.0)
    desk.post(Closing(GD))  # the opening after it, in the same show
    desk.post(Spin(GD, data=data))
    for _ in range(3):
        look(desk, paper.AHEAD + 0.1)
        make_all(desk)
    assert is_a(open_art(desk, data).rose, "tunnel")
    desk.post(Spin(PHISH, data=data))  # and in another show
    look(desk)
    desk.scene.builder.step()
    look(desk, 0.1)
    look(desk, paper.AHEAD + 0.1)
    make_all(desk)
    assert asked_for(desk)[0] == "sea" and set(asked_for(desk)[1:]) == {"tunnel"}


def test_r22_the_app_tells_the_controller_of_the_third_scene_alone(monkeypatch, unslept, caplog):  # noqa: F811
    caplog.set_level("INFO", logger=paper.__name__)
    box = landed_box(ambient_delay_s=6)
    heard, called, real_heard = [], [], box.app.controller.on_slow_scene

    def on_slow(name, fps):
        called.append(box.scene.part.shown)
        box.app.on_slow_scene(name, fps)

    box.app.controller.on_slow_scene = lambda name, fps: (heard.append(name), real_heard(name, fps))
    box.g.renderer._on_slow_scene = on_slow  # as `app.main` wires it
    rose_on(box)
    real = paper.ArtPart.picture

    def slow(part, now):
        image = real(part, now)
        if part.watch is not None:
            box.g.clock.advance(0.2)  # five pictures a second, of a scene that is settled
        return image

    monkeypatch.setattr(paper.ArtPart, "picture", slow)
    started = box.g.clock()
    while not box.app.controller._ambient_off and box.g.clock() - started < 90.0:
        box.g.renderer.step()  # not `run`: it would set the clock back over the time a picture took
        box.builder.step()
        box.g.clock.advance(0.01)
        box.app.tick()
    assert box.app.controller._ambient_off and heard == ["Ambient"]
    assert len(called) == len(set(called)) == 3  # one call for each scene, none during a change
    assert [line.split()[1] for line in left_out_lines(caplog)] == called
    box.press("select")
    box.run(2.0)
    jobs = len(box.builder.jobs)
    del box.shown[:]
    box.g.clock.advance(60.0)
    box.run(3.0)
    assert box.app.controller.state == "playing" and not {"Opening", "Ambient"} & set(names_of(box))
    assert not [job for job in box.builder.jobs[jobs:] if job.kind in program.SCENES]


def test_r22_todays_look_hears_of_every_slow_scene():
    app = make_app(RecordingRenderer(), AppClock())
    app.on_slow_scene("Ambient", 9.0)
    app.on_slow_scene("Ambient", 9.0)
    assert [app.inbox.get_nowait() for _ in range(app.inbox.qsize())] == [("slow", "Ambient", 9.0)] * 2


@pytest.mark.parametrize("off", ("switch", "three slow"))
def test_r21_a_scene_that_waits_when_the_art_goes_off_is_not_made(scenes_made, off):
    on = [True]
    desk = Desk()
    desk.scene = paper.Scene(playing_desk().scene.builder, lambda: desk.now, desk.scene.today, lambda: on[0])
    desk.post(Spin(GD, data=chosen(1, "sea", then=("rays",))))
    look(desk)
    look(desk, 2.0)
    make_all(desk)
    look(desk, 0.1)
    part = open_art(desk, chosen(2, "sea", then=("rays",)))
    assert asked_for(desk) == ["sea", "rays"]  # the next song's waits
    waiting = scene_jobs(desk)[-1]
    if off == "switch":
        on[0] = False
    else:
        desk.scene._out.update(("bounce", "dish"))
        assert desk.scene.slow(9.0) is True
    make_all(desk)
    assert waiting.finished.is_set() and not waiting.begun and waiting.result is None and not waiting.failed
    assert len(scenes_made) == 1
    look(desk, 0.1)
    look(desk, paper.AHEAD + 0.1)
    assert asked_for(desk) == ["sea", "rays"] and is_a(part.rose, "sea")


def next_show(desk, data, show):
    """Another show plays: its stage is made, and then the scene its art would open with."""
    desk.post(Spin(show, data=data))
    look(desk)
    desk.scene.builder.step()
    look(desk, 0.1)
    look(desk, paper.AHEAD + 0.1)
    make_all(desk)


def test_r22_slow_scenes_are_counted_over_the_shows_and_each_is_left_out_with_one_line(caplog):
    caplog.set_level("INFO", logger=paper.__name__)
    desk = playing_with(chosen(1, *CHEAP))
    open_art(desk, chosen(2, *CHEAP))
    assert desk.scene.slow(9.8) is False
    assert desk.scene.slow(9.1) is False  # the same scene a second time counts once
    assert left_out_lines(caplog) == ["paper: rose left out, 9.8 a second"]

    next_show(desk, chosen(3, *CHEAP), PHISH)
    part = open_art(desk, chosen(4, *CHEAP), PHISH)
    assert is_a(part.rose, "kaleido")
    assert desk.scene.slow(8.0) is False
    part = settled(desk)
    assert is_a(part.rose, "rays")
    assert desk.scene.slow(7.0) is True
    assert left_out_lines(caplog) == ["paper: rose left out, 9.8 a second", "paper: kaleido left out, 8.0 a second",
                                      "paper: rays left out, 7.0 a second"]

    asked = asked_for(desk)
    next_show(desk, chosen(5, *CHEAP), GD)
    part = open_art(desk, chosen(6, *CHEAP))
    assert part.rose is None and asked_for(desk) == asked


def test_r22_the_owners_list_of_one_scene_goes_on_with_the_bands_when_that_one_is_slow():
    chooser = chooser_for(bands={GD.collection: {"scenes": ["rays"]}})
    data = chooser(screens.ShowView(GD.collection, GD.date, "", n=GD.n, N=GD.N), (), 0, 1)
    assert data.names == ("rays",)
    desk = playing_with(data)
    part = open_art(desk, dataclasses.replace(data, step=2))
    assert is_a(part.rose, "rays")
    desk.scene.slow(9.0)
    look(desk, 0.1)
    make_all(desk)
    look(desk, 0.1)
    assert is_a(part.rose, next(name for name in data.spare if name != "rays"))
    assert part.opens and part._at == paper.FROM_MIDDLE


def switched_desk():
    """A desk whose scene reads the owner's switch from the list that is returned with it."""
    on, desk = [True], Desk()
    desk.scene = paper.Scene(playing_desk().scene.builder, lambda: desk.now, desk.scene.today, lambda: on[0])
    return desk, on


@pytest.mark.parametrize("back_on", ("within the move", "after it"))
@pytest.mark.parametrize("move", ("opening", "change"))
def test_r21_the_switch_turned_in_the_middle_of_a_move_leaves_the_move_to_end(move, back_on):
    """Two desks, one of them with its switch turned. The move looks the same on both; with the switch off no scene
    is asked for, and turned on again the desk asks for what the other one has."""
    (calm, _), (desk, on) = switched_desk(), switched_desk()
    desks = calm, desk
    first, second = chosen(1, "rays", then=("tunnel",)), chosen(3, "tunnel", song=2, then=("kaleido",))
    for each in desks:
        each.post(Spin(GD, data=first))
        look(each)
        look(each, 2.0)
        make_all(each)
        each.post(Opening(GD, data=chosen(2, "rays", then=("tunnel",))))
        look(each)
    if move == "change":
        for each in desks:
            look(each, 1.0)
            tell(each, second)
            make_all(each)
            look(each, 0.1)
    for each in desks:
        look(each, 0.2)
    part = desk.scene.part
    assert part.moving and part.opens
    asked = asked_for(desk)
    assert asked == asked_for(calm)
    on[0] = False
    for _ in range(2):
        same(look(desk, 0.1), look(calm, 0.1))
    if back_on == "within the move":
        on[0] = True
        assert part.moving
    for _ in range(8):
        same(look(desk, 0.1), look(calm, 0.1))
    assert not part.moving and is_a(part.rose, "rays" if move == "opening" else "tunnel")
    if back_on == "after it":
        assert asked_for(desk) == asked
        later = chosen(4, "kaleido", song=3)
        shown = part.rose
        tell(desk, later, after=paper.AHEAD + 0.1)
        look(desk, paper.AHEAD + 0.1)
        assert asked_for(desk) == asked and part.rose is shown and not part.moving
        on[0] = True
        look(desk, 0.1)
        assert asked_for(desk)[-1] == "kaleido"
        make_all(desk)
        look(desk, 0.1)
        assert is_a(part.rose, "kaleido") and part._at == paper.FROM_MIDDLE
    else:
        assert asked_for(desk) == asked_for(calm)


# ---------------------------------------------------------------- the stops of the drive
LATER = tuple(f"1996-01-{day:02}" for day in range(1, 10))
HALLS = {iso: f"Hall {n}, Town {n}, NY" for n, iso in enumerate(LATER, 1)}
THIS = "Barton Hall, Ithaca, NY"
DRIVES = {CODE: {"scenes": ["drive"]}}


def drive_view(venue=THIS):
    return Night(paper.view_of(a_view(venue=venue))).v


def stops_for(artists, venues):
    return paper_art.Chooser(ui_settings.Settings(), lambda: artists, lambda iso: venues.get(iso, "")).stops(
        drive_view())


def stop(iso, venue):
    year, month, day = map(int, iso.split("-"))
    return (month, day, year), venue


def test_r23_the_stops_are_this_show_and_the_known_ones_of_the_next_seven_dates():
    artists = {"1995-12-30": (CODE,), "1995-12-31": (CODE,), **{iso: (CODE,) for iso in LATER},
               "1996-01-03": ("Other", CODE),  # the venue known for this date is the other band's
               "1995-12-31x": ("Other",), "1996-01-015": ("Other",)}
    venues = {**HALLS, "1995-12-30": "Before, Ithaca, NY"}
    del venues["1996-01-02"]
    expected = [(DATE, THIS), *(stop(iso, HALLS[iso]) for iso in (LATER[0], *LATER[3:7]))]
    assert stops_for(artists, venues) == expected  # 8 and 9 January are past the seven


@pytest.mark.parametrize("artists", ({"1995-12-30": (CODE,), "1995-12-31": (CODE,), "1996-01-01": ("Other",)},
                                     {"1995-12-31": (CODE,)}),
                         ids=("the bands last show", "a band with one show"))
def test_r23_with_no_later_show_the_drive_has_this_one_alone(artists):
    assert stops_for(artists, HALLS) == [(DATE, THIS)]


def test_r23_the_venues_are_read_when_the_drive_is_made_and_for_no_other_scene():
    venues, reads = {}, []
    chooser = paper_art.Chooser(ui_settings.Settings(), lambda: {iso: (CODE,) for iso in LATER},
                                lambda iso: (reads.append(iso), venues.get(iso, ""))[1])
    view = paper.view_of(a_view(venue=THIS))
    paper._bloom("sea", view, chooser.stops)
    assert reads == []
    job = paper.Job("drive", lambda: paper._bloom("drive", view, chooser.stops))
    venues[LATER[0]] = HALLS[LATER[0]]  # read after the drive was asked for
    job.build(0, {})
    assert [date for date, _ in job.result[0].stops] == [DATE, (1, 1, 1996)]
    assert len(paper._bloom("drive", view)[0].stops) == 1  # without the call: this show alone


def test_r23_two_nights_in_one_hall_are_one_stop():
    venues = {LATER[0]: "Hall 1, Town 1, NY", LATER[1]: "Hall 1, Town 1, NY", LATER[2]: "Hall 3, Town 3, NY"}
    stops = stops_for({iso: (CODE,) for iso in LATER[:3]}, venues)
    assert len(program.make("drive", Night(paper.view_of(a_view(venue=THIS))), stops).stops) == 3


@pytest.mark.parametrize("bands, titles, asked", [
    (DRIVES, (), True),
    ({CODE: {"scenes": ["sea"]}}, ("Zzz",), False),
    ({CODE: {"scenes": ["sea"], "cues": [[["zzz"], "drive"]]}}, ("", "01 Zzz"), True),
], ids=("in the order", "no drive", "a title asks"))
def test_r23_venues_are_wanted_only_when_the_drive_can_come(bands, titles, asked):
    artists = {iso: (CODE,) for iso in ("1995-12-31", *LATER)}
    chooser = paper_art.Chooser(ui_settings.Settings(bands=bands), lambda: artists, lambda iso: "")
    assert chooser.tour == ()
    chooser(a_view(), titles, 0, 1)
    assert chooser.tour == (LATER[:7] if asked else ())
    held = chooser.tour
    chooser(a_view(n=2), titles, 0, 2)
    assert chooser.tour is held  # the same show: nothing to ask again
    chooser(a_view(date=(1, 2, 1996)), titles, 0, 3)
    assert chooser.tour == (LATER[2:9] if asked else ())


def test_r23_one_venue_is_asked_for_at_a_time_and_none_twice(monkeypatch):
    app = make_app(RecordingRenderer(), AppClock(), settings=ui_settings.Settings(look="paper"))
    app._archive = saved_archive()
    app._adapter = fl_adapters.PlayerAdapter(SavedPlayer(progress=lambda: (1.0, 200.0, 1.0)))
    app._chooser.tour = ("1969-03-12", "1969-05-20", "1971-06-01")

    def rounds(times=1):
        for _ in range(times):
            app._idle()
        return [item for item in app.work.queue]

    def run_one():
        app.execute(app.work.get_nowait())

    assert rounds() == []  # no show
    app._playing = ("gd", "Hall", "1969-03-05")
    app.controller.play_state = "pause"
    assert rounds() == []
    app.controller.play_state = "play"
    app.work.put(("health",))
    assert rounds() == [("health",)]  # not beside other work
    app.work.get_nowait()
    assert rounds(2) == [("facts", "1969-03-12")]
    run_one()
    assert rounds(2) == [("facts", "1969-05-20")]

    def failing(iso):
        raise OSError("no network")

    monkeypatch.setattr(app, "_do_facts", failing)
    run_one()
    assert rounds() == [("facts", "1971-06-01")]  # a failed read holds nothing up
    run_one()
    app._asked.clear()  # as a new snapshot does
    assert rounds(3) == []
    app._chooser.tour = ("1972-05-08",)  # another show
    assert rounds(2) == [("facts", "1972-05-08")]


def test_r23_reads_that_fail_and_a_cleared_cache_leave_the_known_stops_and_nothing_asked_again(monkeypatch):
    monkeypatch.setattr(app_mod, "FACTS_KEPT", 3)
    later = LATER[:6]
    app = make_app(RecordingRenderer(), AppClock(), settings=ui_settings.Settings(look="paper", bands=DRIVES))
    app._archive = SavedArchive({
        iso: [SavedTape(CODE, f"ph{iso}", HALLS[iso], OSError("no card") if iso == later[3] else None)]
        for iso in later})
    app._snap = dataclasses.replace(app._snap, artists={iso: (CODE,) for iso in ("1995-12-31", *later)})
    app._adapter = fl_adapters.PlayerAdapter(SavedPlayer(progress=lambda: (1.0, 200.0, 1.0)))
    app._playing, app.controller.play_state = ("ph", THIS, "1995-12-31"), "play"
    app._chooser(a_view(venue=THIS), (), 0, 1)

    asked = []

    def rounds(times):
        for _ in range(times):
            app._idle()
            while not app.work.empty():
                item = app.work.get_nowait()
                if item[0] == "facts":
                    asked.append(item[1])
                    app.execute(item)

    rounds(20)
    assert asked == list(later)  # each once, the one that failed too

    # The fourth read failed, and the third good one after it emptied the cache: two dates are known.
    job = paper.Job("drive", lambda: paper._bloom("drive", paper.view_of(a_view(venue=THIS)), app._chooser.stops))
    job.build(0, {})
    drive, picture = job.result
    assert [(date, venue["hall"]) for date, venue in drive.stops] == [
        stop(iso, hall) for iso, hall in (("1995-12-31", "Barton Hall"),
                                          *((iso, HALLS[iso].split(",")[0]) for iso in later[4:]))]
    assert picture is not None
    drive.draw(20.0)
    rounds(5)
    assert asked == list(later)


def test_r23_the_venues_go_from_the_app_to_the_drive_on_the_panel(monkeypatch, unslept):  # noqa: F811
    made, real = [], program.make

    def noted(kind, st, stops=None):
        scene, times = real(kind, st, stops), []
        draw = scene.draw
        scene.draw = lambda t: (times.append(t), draw(t))[1]
        made.append((scene, times, stops))
        return scene

    monkeypatch.setattr(paper.program, "make", noted)
    box = box_on_dial(ambient_delay_s=6, bands={BAND: {"scenes": ["drive"]}})
    later = FLOW_DATES[1:]
    halls = {iso: f"Hall {n}, Town {n}, NY" for n, iso in enumerate(later, 1)}
    box.app._archive = SavedArchive({iso: [SavedTape(BAND, f"gd{iso}", halls[iso])] for iso in later})
    box.app._adapter = fl_adapters.PlayerAdapter(SavedPlayer(progress=lambda: (1.0, 200.0, box.g.clock())))
    pick(box, FIRST, 0.1)
    box.app.inbox.put(("playing", flow_tape(FIRST, venue=THIS)))
    box.app._playing = ("gd", THIS, FIRST)
    box.run(0.2, made=False)
    while not box.app.work.empty():  # what the app had asked for itself
        box.app.work.get_nowait()
    for _ in range(len(later) + 2):
        box.app._idle()
        while not box.app.work.empty():
            item = box.app.work.get_nowait()
            if item[0] == "facts":
                box.app.execute(item)
        box.app.tick()
    box.run(0.2)
    box.g.clock.advance(4.5)
    box.run(0.2)
    box.g.clock.advance(1.5)
    box.run(0.8)
    part = box.scene.part
    assert box.app.controller.state == "ambient" and part.rose is not None
    [(times, stops)] = [(times, stops) for scene, times, stops in made if scene is part.rose]
    expected = [stop(FIRST, THIS), *(stop(iso, halls[iso]) for iso in later)]
    assert stops == expected and len(part.rose.stops) >= 2
    box.g.clock.advance(20.0)
    one_picture(box)
    reference = real("drive", Night(part.under.night.v), expected)
    for t in times:
        picture = reference.draw(t)
    same(box.scene.picture, picture)
    shows(box.g, core.to565(box.scene.picture))


# ---------------------------------------------------------------- the art tool's sheet
SHEET_BANDS = ("GratefulDead", CODE)  # sorted, as the sheet's rows are


def art_folder(folder, color, box):
    """An art folder with a pack for each band: a stencil of the shape `box`, a color sprite and an icon."""
    shape = Image.new("RGBA", (60, 60), (0, 0, 0, 0))
    ImageDraw.Draw(shape).rectangle(box, fill=(255, 255, 255, 255))
    out = BytesIO()
    shape.save(out, "PNG")
    manifest = {"pack": 1, "stencils": [{"file": "s.png"}], "sprites": [{"file": "a.png"}], "icon": "s.png"}
    for band in SHEET_BANDS:
        put_pack(folder, band, manifest, {"s.png": out.getvalue(), "a.png": png_bytes((40, 24), color)})
    return folder


def home_with(tmp_path, name, color, box):
    """A home folder whose art folder holds `art_folder`, and a ui.json with colors of its own."""
    home = tmp_path / name
    art_folder(home / ".gizzstream" / "art", color, box)
    (home / ".gizzstream" / "ui.json").write_text(json.dumps(
        {"bands": {CODE: {"palette": ["#ff00ff", "#00ffff", "#ffff00", "#000000"]}}}), encoding="utf-8")
    return home


def sheet_png(tool, rows, path):
    """The file the sheet makes of these rows of tiles: the grid, enlarged twice."""
    step_x, step_y = viz.W + tool.GAP, viz.H + tool.GAP
    im = Image.new("RGB", (max(map(len, rows)) * step_x, len(rows) * step_y), (24, 24, 28))
    for j, row in enumerate(rows):
        for i, tile in enumerate(row):
            im.paste(tile, (i * step_x + tool.GAP // 2, j * step_y + tool.GAP // 2))
    im.resize((im.width * 2, im.height * 2), Image.NEAREST).save(path)
    return path.read_bytes()


def paper_rows(tool):
    """Band art and the icon of each band at second 6, drawn by the package as it draws them on a box: from the
    art folder of the home folder that is set."""
    artpack.clear()
    rows = []
    for band in SHEET_BANDS:
        date = tool.SHEET_DATES.get(band, tool.SHEET_DATE)
        stage = Night(View(band=theme.band(band)[0], code=band, date=date))
        rows.append([core.panel(program.make(kind, stage).draw(6.0)) for kind in ("art", "bounce")])
    artpack.clear()
    return rows


def test_r28_the_sheet_draws_each_look_from_its_folder_and_no_other_art(tool, tmp_path, monkeypatch, capsys):
    root = art_folder(tmp_path / "mine", (30, 200, 60, 255), (20, 5, 40, 55))
    out = tmp_path / "sheet.png"

    # What each sheet has to be: the paper one drawn with the folder's packs as a home folder's, today's one
    # by today's code.
    oracle = tmp_path / "oracle"
    shutil.copytree(root, oracle / ".gizzstream" / "art")
    monkeypatch.setenv("HOME", str(oracle))
    paper_sheet = sheet_png(tool, paper_rows(tool), tmp_path / "paper.png")
    with artpack.preview(str(root)):
        now_sheet = sheet_png(tool, [tool._sheet_row(band) for band in SHEET_BANDS], tmp_path / "now.png")
    assert paper_sheet != now_sheet

    # Other art where the sheet is run, already read and fitted by this process.
    monkeypatch.setenv("HOME", str(home_with(tmp_path, "home", (220, 30, 30, 255), (5, 20, 55, 40))))
    assert sheet_png(tool, paper_rows(tool), tmp_path / "other.png") != paper_sheet
    real = artpack.pack_for
    theirs = [gallery.band_art(band) for band in SHEET_BANDS]

    for words, expected in (([], paper_sheet), (["--look", "paper"], paper_sheet), (["--look", "now"], now_sheet)):
        assert tool.main(["sheet", str(root), str(out), *words]) == 0
        assert capsys.readouterr().out.strip() == f"wrote {out}"
        assert out.read_bytes() == expected, words
        assert artpack.pack_for is real and artpack.PREVIEW_ROOTS is None
    assert tool.sheet(str(root), str(out)) == 0 and out.read_bytes() == paper_sheet
    assert tool.sheet(str(root), str(out), look="now") == 0 and out.read_bytes() == now_sheet

    # Nothing of the sheet stays behind: who asks afterwards gets the home folder's art again.
    for before, band in zip(theirs, SHEET_BANDS):
        own, art = gallery.band_art(band)
        assert own and len(art) == len(before[1])
        assert all((a[0] == b[0]).all() for a, b in zip(art, before[1]))


# Today's sheet of the pack below, tile by tile: (scene, which stencil, which sprite), from today's rules. A stencil
# goes over the first two of the band's scenes that take one and that it names, a sprite over the first it names,
# six tiles at most; then the scenes drawn from the band's art alone.
TODAY_STENCILS = (None, ("aurora", "storm"), ("liquid", "plasma"))  # the scenes each stencil names
TODAY_SPRITES = (None, ("stars", "drip"))
TODAY_TILES = {
    "GratefulDead": ((5, 8, 1977), (("tiedye", 0, None), ("storm", 0, None), ("storm", 1, None), ("liquid", 2, None),
                                    ("tiedye", None, 0), ("drip", None, 1)), ("roses", "dvd")),
    CODE: ((10, 10, 2022), (("rings", 0, None), ("lino", 0, None), ("aurora", 1, None), ("liquid", 2, None),
                            ("plasma", 2, None), ("rings", None, 0)), ("dvd",)),  # a seventh tile is left off
}


def todays_row(band):
    date, over_scenes, bare = TODAY_TILES[band]
    colors = theme.show_colors(band, date)
    art = overlay.prepare(artpack.pack_for(band))

    def tile(name, over, t):
        return viz.to_panel(screens.scene_frame(viz.make_scene(name, band, date, colors), t, over))

    row = []
    for name, stencil, sprite in over_scenes:
        over = overlay.Overlay(art, name, band, date)
        if sprite is None:
            over.stencils = [art.stencils[stencil]]
        else:
            over.sprites = [art.sprites[sprite]]
        row.append(tile(name, over, 24.0 if sprite is None else 62.0))
    for name in bare:
        at = viz.make_scene(name, band, date, colors).hits[0][0] + 0.45 if name == "dvd" else 5.0
        row.append(tile(name, None, at))
    return row


def test_r28_todays_sheet_is_the_tiles_of_todays_drawing(tool, tmp_path):
    named = [{"file": f"s{i}.png", **({"scenes": list(names)} if names else {})}
             for i, names in enumerate(TODAY_STENCILS)]
    sprites = [{"file": f"a{i}.png", **({"scenes": list(names)} if names else {})}
               for i, names in enumerate(TODAY_SPRITES)]
    files = {f"a{i}.png": png_bytes((40, 24), (40 + 180 * i, 200, 60, 255)) for i in range(len(TODAY_SPRITES))}
    for i in range(len(TODAY_STENCILS)):
        shape = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
        ImageDraw.Draw(shape).ellipse((5, 5 + 12 * i, 75, 75 - 8 * i), fill=(0, 0, 0, 255))
        out = BytesIO()
        shape.save(out, "PNG")
        files[f"s{i}.png"] = out.getvalue()
    root = tmp_path / "mine"
    for band in SHEET_BANDS:
        put_pack(root, band, {"pack": 1, "replace": True, "stencils": named, "sprites": sprites}, files)
    with artpack.preview(str(root)):
        expected = sheet_png(tool, [todays_row(band) for band in SHEET_BANDS], tmp_path / "expected.png")
    assert tool.sheet(str(root), str(tmp_path / "sheet.png"), look="now") == 0
    assert (tmp_path / "sheet.png").read_bytes() == expected


def test_r28_another_folder_drawn_before_does_not_show(tool, tmp_path):
    first = art_folder(tmp_path / "first", (30, 200, 60, 255), (20, 5, 40, 55))
    out = tmp_path / "sheet.png"
    assert tool.sheet(str(first), str(out)) == 0
    before = out.read_bytes()
    shutil.rmtree(first)
    art_folder(first, (220, 30, 30, 255), (5, 20, 55, 40))  # the same path, other pictures
    assert tool.sheet(str(first), str(out)) == 0
    assert out.read_bytes() != before


def test_r28_after_an_error_pack_for_and_the_preview_are_as_before(tool, tmp_path, monkeypatch):
    root = art_folder(tmp_path / "mine", (30, 200, 60, 255), (20, 5, 40, 55))
    out = tmp_path / "sheet.png"
    real, seen = artpack.pack_for, []

    def failing(kind, stage, stops=None):
        seen.append((artpack.pack_for is real, artpack.PREVIEW_ROOTS))
        raise RuntimeError("drawing failed")

    monkeypatch.setattr(program, "make", failing)
    with pytest.raises(RuntimeError):
        tool.main(["sheet", str(root), str(out)])
    assert seen == [(False, (str(root), artpack.BUILTIN_ROOT))]
    assert artpack.pack_for is real and artpack.PREVIEW_ROOTS is None and not out.exists()
    # A later call draws today's row, not the paper one that failed.
    with artpack.preview(str(root)):
        assert len(tool._sheet_row(CODE)) > 2


def test_r28_a_look_of_neither_name_is_a_bad_command_line(tool, tmp_path, capsys):
    assert tool.main(["sheet", str(tmp_path), str(tmp_path / "s.png"), "--look", "old"]) == 2
    assert "--look" in capsys.readouterr().err


# ---------------------------------------------------------------- the docs
ROOT = pathlib.Path(__file__).parents[1]


def doc(name, heading=None):
    """A file of the repo as one line, or the part of it under `heading`, up to the next heading of its level."""
    text = (ROOT / name).read_text(encoding="utf-8")
    if heading:
        level = len(heading) - len(heading.lstrip("#"))
        text = re.split(r"\n#{2,%d} " % level, text.split("\n" + heading + "\n")[1])[0]
    return " ".join(text.split())


def test_r29_the_docs_table_of_requests_is_the_code_s():
    the_table_is_the_code_s()
    fields = [request for request in (Spin, Landing, Opening, Ambient)
              if "data" in {f.name for f in dataclasses.fields(request)}]
    assert len(fields) == 4
    said = "`Spin`, `Landing`, `Opening` and `Ambient` carry a field `data` too"
    assert said in doc("docs/UI.md", "## The paper look")


@pytest.mark.parametrize("heading, words", [
    ("## Adding a scene", ["program.SCENES", "program.NAMES", "scenes.PAPER_ONLY", "poured paint"]),
    ("### Overrides", ["`%s`" % name for name in scenes.PAPER_ONLY + BOTH]),
    ("## Art packs", ["sheet <root> <out.png> [--look now|paper]"]),
    ("### The full-screen art", list(program.NAMES.values()) + ["`paper_art.Chooser`", "left out"]),
], ids=["adding", "overrides", "packs", "art"])
def test_r29_the_docs_have_the_sections(heading, words):
    section = doc("docs/UI.md", heading).lower()
    assert [word for word in words if word.lower() not in section] == []


def test_r29_the_docs_keep_the_decisions_and_the_change():
    decided = (ROOT / "docs" / "UI.md").read_text(encoding="utf-8")
    for number in (54, 62, 63, 64):
        assert "\n- **GZ-D-%03d.** " % number in decided
    assert "### 2026-12-24 paper-scenes" in (ROOT / "agents" / "IMPLEMENTATION.md").read_text(encoding="utf-8")


def test_r29_the_code_map_names_the_new_files():
    assert "| `paper_art.py` |" in doc("docs/UI.md")
    listed = (ROOT / "docs" / "CODEMAP.md").read_text(encoding="utf-8")
    for name in ("paper_art.py", "test_paper_scenes.py", "test_paper_scenes_long.py"):
        assert "\n- `%s`: " % name in listed


def test_r29_the_architecture_and_the_context_tell_of_the_sixteen_scenes():
    built, about = doc("docs/ARCHITECTURE.md"), doc("docs/CONTEXT.md")
    assert "sixteen full-screen art scenes with `papermoon/`" in built and "the third turning the art off" in built
    assert "sixteen art scenes of its own" in about and "the third such scene turns the art off" in about
    for text in (built, about):
        assert not re.search(r"one full-screen|\b(a|the) rose\b|first (such|slow) scene", text)


# ---------------------------------------------------------------- the moves


def art_box():
    """A box on Playing whose art has cheap scenes, so that a walk over many moves stays quick."""
    box = landed_box(ambient_delay_s=6, bands={BAND: {"scenes": list(CHEAP)}})
    box.ctl = box.app.controller  # the covers' helpers take a rig that has `press` and `ctl`
    return box


def answered(box):
    """The rig's player never answers, and a skip would wait for the command before it."""
    box.app.controller._pending.clear()
    box.app.work.queue.clear()


def draw_after(box, seconds=1 / 30):
    box.g.clock.advance(seconds)
    box.g.renderer.step()


def draw_until(box, moment):
    """The move that is on, drawn until `moment` seconds after its first picture."""
    since = box.scene.part.since
    while box.g.clock() - since < moment - 1e-6:
        draw_after(box)
    assert box.scene.part.since == since


def back_to_playing(box):
    """From wherever a control left the box, by the controls, to a Playing that plays."""
    controller = box.app.controller
    answered(box)
    if controller.state == "menu":
        box.press("month")
        box.run(0.1)
    if controller.state == "ambient":
        box.press("select")
    elif controller.state == "dial":
        box.g.clock.advance(31.0)  # untouched: back to the show
    box.run(0.2)
    answered(box)
    if controller.state == "paused":
        box.press("play_pause")
    box.run(0.6)
    answered(box)
    assert (controller.state, box.scene.part.kind) == ("playing", "playing")


def open_to(box, moment):
    """From Playing, left alone until the art opens; `moment` seconds into the opening."""
    assert box.app.controller.state == "playing"
    give(box.app, "hold_cancel", "day")  # a button let go: the box is left alone from here
    box.run(0.3)  # the scene it opens with is asked for in Playing, and made
    box.g.clock.advance(5.5)
    for _ in range(20):
        if box.app.controller.state == "ambient":
            break
        box.run(0.05)
    box.g.renderer.step()
    part = box.scene.part
    assert part.kind == "art" and part.rose is not None and part.opens
    draw_until(box, moment)


def new_song(box):
    """The player reports the other of the first two tracks."""
    controller = box.app.controller
    controller.on_position(1.0, 200.0, box.g.clock(), track=0 if controller.track else 1)
    box.app.tick()


def change_to(box, moment):
    """The art opens, rests, and a new song brings a change; `moment` seconds into it."""
    open_to(box, 0.0)
    draw_after(box, 1.0)  # past the opening
    part = box.scene.part
    opened = part.since
    assert not part.moving
    answered(box)
    new_song(box)
    for _ in range(60):
        if part.since != opened:
            break
        box.builder.step()
        box.app.tick()
        draw_after(box)
    assert part.since != opened and part.moving
    draw_until(box, moment)


def turn_the_switch(box):
    """Settings, the art scenes row, and the command it leaves for the menu's own thread; then out of the menu."""
    open_row(box, "visuals")
    while not box.app.menu_work.empty():
        box.app.execute(box.app.menu_work.get_nowait())
    for _ in range(2):
        if box.app.controller.state not in ("menu", "settings"):
            break
        box.press("month")
        box.run(0.1)
    answered(box)
    assert box.app.controller.state in ("playing", "ambient")


def left_alone(box, seconds):
    """A button let go, then nothing: the states and the screens of the box meanwhile."""
    give(box.app, "hold_cancel", "day")
    seen = []
    for _ in range(int(seconds / 0.5)):
        box.g.clock.advance(0.45)
        box.run(0.05)
        seen.append((box.app.controller.state, box.scene.part.kind))
    return set(seen)


def test_r21_the_switch_turned_in_the_menu_over_the_art_ends_it_until_it_is_on_again(unslept):  # noqa: F811
    """The menu is opened over an opening, a change and the art at rest, and the switch is turned off there: the art
    does not come back. Turned on again it opens as it did."""
    box = art_box()
    for move in (lambda box: open_to(box, 0.4), lambda box: change_to(box, 0.4), lambda box: open_to(box, 3.0)):
        back_to_playing(box)
        move(box)
        turn_the_switch(box)
        assert not box.app.settings.visuals
        assert left_alone(box, 15.0) == {("playing", "playing")}
        turn_the_switch(box)
        assert box.app.settings.visuals
        back_to_playing(box)
        open_to(box, 0.4)  # asserts the art is there, with a scene
    assert not box.g.problems


def used(box, kind, control):
    """What the input layer makes of `control` used over the art: a turn, or of a button held down for a second and
    a half a press and nothing more, for the art has no holds."""
    controller, t = box.app.controller, box.g.clock()
    model = InputModel(controller.label_for, lambda: controller.screen)
    if kind == "turn":
        return model.step(control, 1, t)
    events = model.press(control, t)
    assert [event.kind for event in events] == ["press"]
    assert model.tick(t + 0.4) + model.tick(t + 1.5) + model.release(control, t + 1.6) == []
    return events


@pytest.mark.parametrize("moment", (0.0, 0.4, 0.7), ids=("start", "middle", "end"))
@pytest.mark.parametrize("move", (open_to, change_to), ids=("opening", "change"))
def test_r18_each_control_at_each_moment_of_a_move_closes_the_art_and_does_its_work(move, moment, unslept):  # noqa: F811
    """For each control:

    1. The art is brought to `moment` of an opening, or of a change.
    2. The control is used while the clock stands still. In that round the closing starts from the picture on
       screen; a knob has the Dial there and MONTH the menu.
    3. A second later the controller and the player are where the same control leaves them from the art at rest,
       and the art is gone.
    4. By the controls the box comes back to Playing, where the next case opens the art again.
    """
    box = art_box()
    controller = box.app.controller
    for kind, control, state, command, part_after in ON_THE_ART:
        back_to_playing(box)
        move(box, moment)
        draw_after(box)  # so that the picture on screen is the one of now
        part, shown = box.scene.part, box.scene.picture.copy()
        assert part.moving, control
        # an opening is closed from as far as it got; a change from the whole picture, whatever it had reached
        reached = paper.motion.opening(box.g.clock() - part.since)[0] if move is open_to else 1.0
        answered(box)
        before = box.panel.copy()
        for event in used(box, kind, control):
            box.app.handle(event)
        box.app.tick()
        box.g.renderer.step()
        assert differs(box.panel, before), control
        if part_after is None:
            assert box.scene.part.covers, control
        elif kind == "turn":
            assert box.scene.part.kind == "dial", control
        else:
            back, turn = paper.motion.closing(0.0)
            same(box.scene.picture, closing_frame(part, shown, min(back, reached), turn))
            shows(box.g, core.to565(box.scene.picture))
        box.run(1.0)  # past the closing, and past the wait for a second press of a skip
        assert controller.state == state, control
        assert command is None or command in [entry[0] for entry in box.app.work.queue], control
        if part_after is None:
            assert box.scene.part.covers, control
        else:
            assert box.scene.part.kind == part_after, control
    back_to_playing(box)
    assert not box.g.problems


def over_the_box_s_own_message(box):
    """A message the box raises itself: it says what it is, which is what has the paper look keep the screen under."""
    box.ctl._show_notice("sonos", box.g.clock(), room="Den")
    box.app.tick()


COVERS_OF_THE_ART = pytest.mark.parametrize(
    "cover, control", [(over_the_menu, "stop"), (over_the_box_s_own_message, "select"), (over_the_volume, "stop")],
    ids=("menu", "message", "volume"))


def unnamed_and_open(box, part, name):
    """The art is back on the scene `name`: open, at rest, and with no song's name over it."""
    assert box.scene.part is part and part.shown == name and is_a(part.rose, name)
    assert not part.moving and not part.opens
    draw_after(box, 0.1)  # longer than the wait between two pictures of any scene, so this one is of now
    same(box.scene.picture, fresh(name, part.night, paper.ART_FROM + box.g.clock() - part.since))


@COVERS_OF_THE_ART
@pytest.mark.parametrize("move", ("opening", "change", "rest"))
def test_r19_a_cover_over_a_move_or_the_art_at_rest_gives_the_same_scene_back(move, cover, control, unslept):  # noqa: F811
    """A cover ends the move under it: the scene that was coming on is there open, with no record and no name, and
    stays so with no change of its own."""
    box = art_box()
    if move == "opening":
        open_to(box, 0.3)
    else:  # in a change the new song's name is up; at rest its change and its name are both over
        change_to(box, 0.3 if move == "change" else 7.0)
    part = box.scene.part
    name = part.shown
    assert part.moving == (move != "rest")
    cover(box)
    box.run(1.0)
    assert box.app.controller.state != "ambient"
    del box.shown[:]
    box.press(control)
    box.g.renderer.step()
    assert box.app.controller.state == "ambient"
    unnamed_and_open(box, part, name)
    since = part.since
    for _ in range(3):
        box.run(0.4)
        unnamed_and_open(box, part, name)
    assert part.since == since and not {"Opening", "Closing"} & set(names_of(box))


@COVERS_OF_THE_ART
@pytest.mark.parametrize("when", ("changed under it", "ready under it", "made later"))
def test_r19_a_new_songs_scene_after_a_cover_is_the_right_one_and_raises_no_name(when, cover, control,
                                                                                unslept):  # noqa: F811
    """A scene picked before the cover and made by its end is there open; one made later, or picked only under the
    cover, comes from the middle over the one that was on. None of the three raises the song's name."""
    box = art_box()
    open_to(box, 0.0)
    made = when == "changed under it"  # else the next song's scene is still to be made when the song comes
    box.run(1.2, made=made)
    part = box.scene.part
    old = part.shown
    answered(box)
    if not made:
        new_song(box)
        draw_after(box)
        assert part.shown == old and not part.moving
    cover(box)
    if made:
        box.run(0.1)
        new_song(box)
    box.run(1.0, made=when != "made later")
    box.press(control)
    box.g.renderer.step()
    choice = box.scene._choice
    new = next(name for name in choice.names + choice.spare if name != old)
    assert part.night.v.track == box.app.controller.tape.titles[box.app.controller.track]
    if when == "ready under it":
        unnamed_and_open(box, part, new)
        return
    if when == "made later":
        unnamed_and_open(box, part, old)
        box.run(0.5, made=False)
        unnamed_and_open(box, part, old)
        box.builder.step()
    else:  # it was picked only under the cover, so the one that was on is there first, for one picture
        assert part.shown == old and not part.moving
        same(box.scene.picture, fresh(old, part.night))
    last = box.scene.picture.copy()
    draw_after(box, 0.1)
    assert part.shown == new and part.moving
    same(box.scene.picture, through_the_middle(part.night, last, fresh(new, part.night), 0.0))


@pytest.mark.parametrize("wish", ("another", "the one on screen"))
@pytest.mark.parametrize("move", ("opening", "change"))
def test_r16_of_the_steps_during_a_move_only_the_last_is_reached_after_it(move, wish):
    """Two steps during one move: the move runs on, then one change goes to the later wish, or none when that wish
    is the scene already coming on."""
    song = 1 if move == "opening" else 2
    if move == "opening":
        desk = playing_with(chosen(1, "kaleido"))
        desk.post(Opening(GD, data=chosen(2, "kaleido")))
        look(desk)
    else:
        desk = art_on_with("kaleido", "tunnel")[0]
        tell(desk, NEW_SONG)
    part, shown, since = desk.scene.part, desk.scene.part.shown, desk.scene.part.since
    last_wish = "scales" if wish == "another" else shown
    for step, name in enumerate(("rays", last_wish), 4):
        tell(desk, chosen(step, name, song=song, part=step - 3))
        make_all(desk)
        picture = look(desk, 0.1).copy()
        assert part.shown == shown and part.since == since and part.moving
    picture, before = look(desk, 0.6).copy(), picture
    assert part.shown == last_wish
    if wish == "another":
        assert part.moving and part.since == desk.now
        same(picture, through_the_middle(part.night, before, fresh("scales", part.night), 0.0))
        since = part.since
    for _ in range(3):
        look(desk, 1.0)
        assert part.shown == last_wish and part.since == since and not part.moving


THIRD = dataclasses.replace(GD, n=14, track="Stella Blue")


@pytest.mark.parametrize("why", ("it keeps its scene", "its scene cannot be made"))
def test_r17_a_new_song_with_no_change_of_scene_still_raises_its_name(monkeypatch, why):
    """1. The art is at rest on `kaleido`, and a new song comes that brings no other scene.
    2. Its name rises over the scene, which runs on.
    3. Another such song comes while the name is up: the name is now that one's, and rises again.
    """
    if why == "its scene cannot be made":
        monkeypatch.setitem(program.SCENES, "tunnel", broken("tunnel", "made"))
    name = "kaleido" if why == "it keeps its scene" else "tunnel"
    desk, part = art_on_with("kaleido")
    opened = part.since
    plain = lambda: fresh("kaleido", part.night, paper.ART_FROM + desk.now - opened - paper.motion.OPEN)
    for song, show in ((2, DEAL), (3, THIRD)):
        tell(desk, chosen(song + 1, name, song=song), show, after=0.0)
        since = desk.now
        make_all(desk)
        picture = look(desk, 0.5).copy()
        up = paper.motion.named(desk.now - since)
        assert part.night.v.track == show.track and part.shown == "kaleido" and part.since == opened
        assert not part.moving and up == 1 and (picture != plain()).any()
        same(picture, paper.messages.caption(plain().copy(), part.night, up))
    same(look(desk, paper.motion.NAME), plain())


def test_r17_after_two_songs_the_name_and_the_scene_are_those_of_the_one_that_plays():
    """Two songs come before either scene is made: one change, to the later song's scene, under its name."""
    desk, part = art_on_with("kaleido")
    opened = part.since
    tell(desk, chosen(3, "tunnel", song=2), DEAL)
    tell(desk, chosen(4, "rays", song=3), THIRD)
    since = desk.now
    old = fresh("kaleido", part.night, paper.ART_FROM + desk.now - opened - paper.motion.OPEN)
    make_all(desk)
    picture = look(desk, 0.1)
    assert part.shown == "rays" and part.night.v.track == THIRD.track and asked_for(desk)[-1] == "rays"
    expected = through_the_middle(part.night, old, fresh("rays", part.night), 0.0)
    same(picture, paper.messages.caption(expected, part.night, paper.motion.named(desk.now - since)))
