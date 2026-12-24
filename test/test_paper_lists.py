"""Tests of the paper look's lists, questions and messages: what their requests say, the two menus and the way back.

A test is named `test_r<n>_...`. The clock is made up, and the controller is driven by hand through `MenuRig`: no
thread and no sleep. A rig is in today's look unless it is made by `paper_rig`.
"""
import dataclasses
import datetime
import random

import pytest

from timemachine.ui import anim, menus, screens, states
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Boot, ListData, ListMenu, RandomTrip, Row, Said, Static

from .test_favorites import ROW_GD, ROW_HERE, fav_rig
from .test_paper_engine import no_ui_thread_left  # noqa: F401  the guard runs for every test here
from .test_paper_stage import ScenesReady, give, recorded
from .test_ui_app import make_app, open_dial
from .ui_fakes import MENU_TWO, AppClock, MenuRig, RecordingRenderer, menu_snapshot

ORIGINS = ("dial", "playing", "paused", "ambient")
BANDS_OF_TWO = ("Grateful Dead", "Phish")
TOP = ("Random show", "This day", "Favorites", "Artist", "Tapes", "Speaker", "Volume", "Tour mode", "Settings", "Back")
SETTINGS = ("Visuals", "Wi-Fi", "Info", "Update", "Restart", "Shut down", "Back")


def paper_rig(**kw):
    extra = {"paper": True, **kw.pop("extra", {})}
    return MenuRig(extra, **kw)


def on_origin(origin, paper=True, **kw):
    """A rig on `origin`, on the date with two tapes, with nothing left in the command list."""
    extra = {"paper": paper, "rng": random.Random(3), **kw.pop("extra", {})}
    rig = MenuRig(extra, **kw).dial()
    rig.go_to(MENU_TWO)
    if origin != "dial":
        rig.start_show(MENU_TWO)
    if origin == "paused":
        rig.press("play_pause")
        rig.ctl.call_done("pause")
    if origin == "ambient":
        rig.run(50)
    assert rig.ctl.state == origin
    rig.commands()
    return rig


def choose(rig, action):
    """Press SELECT on the row of `action` in the menu level that is up."""
    level = rig.ctl.state
    actions = menus.level_actions(level, rig.ctl._paper, rig.ctl.favorites is not None)
    rig.ctl.menus.sel[level] = [held for _, held in actions].index(action)
    rig.press("select")


def open_row(rig, action):
    """From a screen: the menu, Settings where the row is there, and SELECT on the row."""
    rig.press("month")
    assert rig.ctl.state == "menu"
    if menus.parent(action, rig.ctl._paper) == "settings":
        choose(rig, "settings")
    choose(rig, action)


def open_settings(rig):
    rig.press("month")
    choose(rig, "settings")
    assert rig.ctl.state == "settings"
    rig.commands()


def row_under_cursor(rig):
    level = rig.ctl.state
    return rig.ctl._level_rows(level)[rig.ctl.menus.at(level)].text


def bandpick_rig(paper=True):
    snap = menu_snapshot()
    snap = dataclasses.replace(snap, artists={**snap.artists, MENU_TWO: BANDS_OF_TWO})  # two bands played that day
    rig = MenuRig({"paper": paper}).dial(snapshot=snap)
    rig.go_to(MENU_TWO)
    rig.press("select")
    assert rig.ctl.state == "bandpick"
    return rig


# Each level and list by name, and how it is reached from Playing
LEVELS = {"menu": lambda rig: rig.press("month"), "settings": open_settings,
          "artist": lambda rig: open_row(rig, "artist"), "speaker": lambda rig: open_row(rig, "speaker"),
          "thisday": lambda rig: open_row(rig, "thisday"), "favorites": lambda rig: open_row(rig, "favorites"),
          "confirm": lambda rig: open_row(rig, "restart"), "volume": lambda rig: open_row(rig, "volume"),
          "tapes": lambda rig: open_row(rig, "tapes")}


def at_level(name, paper=True):
    rig = on_origin("playing", paper)
    LEVELS[name](rig)
    assert rig.ctl.state == name
    rig.commands()
    return rig


# --- today's look and the data -------------------------------------------------------------------------------------


def test_r1_todays_requests_carry_no_data():
    seen = []
    for name in LEVELS:
        if name != "settings":
            seen += at_level(name, paper=False).renderer.requests()
    seen += bandpick_rig(paper=False).renderer.requests()
    for action in ("info", "update"):
        rig = on_origin("playing", paper=False)
        open_row(rig, action)
        assert rig.ctl.state == action
        seen += rig.renderer.requests()
    rig = on_origin("playing", paper=False)
    open_row(rig, "restart")
    rig.ctl.menus.sel["confirm"] = 1
    rig.press("select")
    rig.ctl.on_power(False, "reboot")
    seen += rig.renderer.requests() + [request for name, request in rig.renderer.calls if name == "wake"]
    assert {type(r) for r in seen} >= {Static, ListMenu, Boot}
    assert [r for r in seen if getattr(r, "data", None) is not None] == []


def test_r1_todays_menu_keeps_its_fifteen_rows():
    rig = on_origin("playing", paper=False)
    rig.press("month")
    assert [r.text for r in rig.ctl._level_rows("menu")] == [name for name, _ in menus.MAIN]
    assert len(menus.MAIN) == 15
    assert rig.last.draw().tobytes() == screens.main_menu(
        rig.ctl._menu_facts(), 0, rig.ctl._level_accent()).tobytes()


def test_r2_requests_that_differ_only_in_data_are_equal():
    def draw():
        return None

    said = Said("volume", ("Den",))
    pairs = ((Static("Menu", draw), Static("Menu", draw, data=said)),
             (ListMenu("Artist", (), 0, (1, 2, 3)), ListMenu("Artist", (), 0, (1, 2, 3), data=said)),
             (Boot(("UPDATE",), "Checking..."), Boot(("UPDATE",), "Checking...", data=said)))
    for bare, told in pairs:
        assert bare == told and repr(bare) == repr(told)
        assert bare.data is None and told.data is said


def test_r2_the_data_is_frozen_plain_values():
    look = ("GratefulDead", "Grateful Dead", (3, 5, 1969), (1965, 1995))
    row = Row(("fav", "GratefulDead", "1969-03-05"), "3/5/69", (4, "The Hall"), "on", look, 0.5, "The Hall, Town")
    data = ListData("favorites", (row,), 0, "Remove?", "It will go.")
    for value in (row, data, Said("saved", ("3/5/69",), look)):
        hash(value)
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(value, dataclasses.fields(value)[0].name, None)
    assert Row(("back",), "Back") == Row(("back",), "Back", "", "", None, None, None)


def test_r2_a_request_without_data_stays_foreign():
    front, renderer = recorded()
    for request in (Static("Menu", lambda: None), ListMenu("Artist", (), 0, (1, 2, 3)), Boot()):
        front.post(request)
        assert renderer.requests()[-1] is request


# --- the look is given once ----------------------------------------------------------------------------------------


def test_r3_a_controller_is_in_todays_look_unless_told():
    for extra, rows, data in (({}, 15, None), ({"paper": True}, 10, "told")):
        rig = MenuRig(extra).dial()
        rig.press("month")
        assert len(rig.ctl._level_rows("menu")) == rows
        assert rig.ctl._data(lambda: "told") == data


@pytest.mark.parametrize("look, rows", [("now", 15), ("paper", 10)])
def test_r3_the_app_passes_the_look_it_read_at_the_start(look, rows):
    settings = ui_settings.Settings(look=look)
    app = make_app(RecordingRenderer(), AppClock(), ScenesReady(), settings)
    settings.look = "now" if look == "paper" else "paper"
    open_dial(app)
    app.inbox.put(("favorites", ()))  # a box with favorites, so the menu has its row
    app.tick()
    give(app, "press", "month")
    assert app.controller.state == "menu"
    assert len(app.controller._level_rows("menu")) == rows


def test_r3_a_random_trip_is_the_same_trip_with_or_without_the_favorite_mark():
    show = screens.ShowView("GratefulDead", (3, 5, 1969), "The Hall")
    assert RandomTrip(show, (1970,)) == RandomTrip(show, (1970,), favorite=True)
    assert RandomTrip(show, (1970,)).favorite is False


@pytest.mark.parametrize("paper", [False, True])
def test_r3_only_a_trip_drawn_from_the_favorites_is_marked(paper):
    rig = fav_rig(rows=(ROW_HERE, ROW_GD), extra={"paper": paper, "rng": random.Random(1)})
    open_row(rig, "favorites")
    names = [r.text for r in rig.ctl._level_rows("favorites")]
    rig.ctl.menus.sel["favorites"] = names.index("RANDOM FAVORITE")
    rig.press("select")
    assert isinstance(rig.last, RandomTrip) and rig.last.favorite is True

    rig = on_origin("dial", paper)
    open_row(rig, "random")
    assert isinstance(rig.last, RandomTrip) and rig.last.favorite is False


# --- the two menus -------------------------------------------------------------------------------------------------


def test_r4_the_two_menus_in_order_with_their_second_lines():
    rig = paper_rig().dial()
    rig.go_to(MENU_TWO)
    rig.press("month")
    today = MenuRig().dial()
    today.go_to(MENU_TWO)
    today.press("month")
    shared = {r.text: r.value for r in today.ctl._level_rows("menu")}

    rows = rig.ctl._level_rows("menu")
    assert tuple(r.text for r in rows) == TOP
    assert [r.value for r in rows] == [
        "Surprise me", shared["THIS DAY"], shared["FAVORITES"], shared["ARTIST"], shared["TAPES"], shared["SPEAKER"],
        shared["VOLUME"], "Off: stop at the end", "Wi-Fi, update, power", "Back to the music"]
    assert [r.kind for r in rows] == ["item"] * 9 + ["back"]
    assert rig.last.draw().tobytes() == screens.main_menu(rows, 0, rig.ctl._level_accent()).tobytes()

    choose(rig, "tour")
    assert rig.ctl._level_rows("menu")[TOP.index("Tour mode")].value == "On: play the next show"
    choose(rig, "settings")
    rows = rig.ctl._level_rows("settings")
    assert tuple(r.text for r in rows) == SETTINGS
    assert [r.value for r in rows] == ["Full-screen art: on", "Set up a network", "Address and version",
                                       "Get the latest version", "Back in about a minute", "Turn off safely", ""]
    assert [r.kind for r in rows] == ["item"] * 6 + ["back"]
    assert (rig.last.name, rig.ctl.menus.at("settings")) == ("Menu", 0)
    assert rig.last.draw().tobytes() == screens.main_menu(rows, 0, rig.ctl._level_accent(), "Settings").tobytes()
    choose(rig, "visuals")
    assert rig.ctl._level_rows("settings")[0].value == "Full-screen art: off"


def test_r4_a_box_without_favorites_has_no_row_for_them():
    rig = paper_rig(favorites=None).dial()
    rig.press("month")
    assert tuple(r.text for r in rig.ctl._level_rows("menu")) == tuple(n for n in TOP if n != "Favorites")
    choose(rig, "artist")  # the rows after the missing one still run their own action
    assert rig.ctl.state == "artist"


def test_r4_muted_rows_are_stepped_over_and_do_nothing():
    rig = paper_rig(today=datetime.date(2026, 12, 23)).dial()
    rig.go_to("1969-03-12")  # one tape
    rig.ctl.on_output("Kitchen")
    rig.press("month")
    rows = rig.ctl._level_rows("menu")
    muted = [i for i, r in enumerate(rows) if r.kind == "muted"]
    assert [rows[i].text for i in muted] == ["This day", "Tapes", "Volume"]
    reached = set()
    for direction in (1, -1):
        for _ in rows:
            rig.turn("day", direction=direction)
            reached.add(rig.ctl.menus.at("menu"))
    assert reached == set(range(len(rows))) - set(muted)
    rig.commands()
    posts = len(rig.renderer.requests())
    for at in muted:
        rig.ctl.menus.sel["menu"] = at
        rig.press("select")
        assert (rig.ctl.state, rig.commands(), len(rig.renderer.requests())) == ("menu", [], posts)


def test_r4_tapes_is_muted_for_a_favorite_of_a_band_not_chosen():
    rig = on_origin("playing")
    rig.ctl.tape = dataclasses.replace(rig.ctl.tape, foreign=True)
    rig.press("month")
    row = rig.ctl._level_rows("menu")[TOP.index("Tapes")]
    assert (row.value, row.kind) == ("Not for this favorite", "muted")


def test_r4_the_rows_as_what_they_say():
    rows = menus.paper_rows("menu", "Grateful Dead", "Kitchen", 1, "1969-03-12", True, today=(12, 23),
                            today_count=0, tour=False, jack=False, level=50, favorites=None)
    assert [r.key for r in rows] == [(a,) for _, a in menus.PAPER_MENU["menu"] if a != "favorites"]
    assert [r.name for r in rows if r.flags == "dim"] == ["This day", "Tapes", "Volume"]
    assert all(type(r) is anim.Row and r.flags in ("", "dim") for r in rows)


# --- each row does what it did -------------------------------------------------------------------------------------

ROWS = [action for level, rows in menus.PAPER_MENU.items() for _, action in rows
        if action != "settings" and (level, action) != ("settings", "back")]


@pytest.mark.parametrize("origin", ORIGINS)
@pytest.mark.parametrize("action", ROWS)
def test_r5_each_row_does_what_it_did(origin, action):
    took = []
    for paper in (False, True):
        rig = on_origin(origin, paper)
        rig.press("month")
        if menus.parent(action, paper) == "settings":
            choose(rig, "settings")
        assert rig.commands() == []
        choose(rig, action)
        took.append((rig.ctl.state, rig.commands(), rig.ctl.visuals, rig.ctl.tour))
    (today_state, *today), (state, *paper_took) = took
    if today_state == "menu":  # the row stays where it is
        today_state = menus.parent(action, True)
    assert (state, paper_took) == (today_state, today)


# --- ways back -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("origin", ORIGINS)
def test_r6_settings_leads_up_to_the_menu_and_out_to_the_screen(origin):
    for way in ("back row", "month"):
        rig = on_origin(origin)
        open_settings(rig)
        choose(rig, "back") if way == "back row" else rig.press("month")
        assert (rig.ctl.state, row_under_cursor(rig)) == ("menu", "Settings")
    for way in ("stop", "idle"):
        rig = on_origin(origin)
        open_settings(rig)
        rig.press("stop") if way == "stop" else rig.after(states.MENU_IDLE)
        assert rig.ctl.state == origin


@pytest.mark.parametrize("origin", ORIGINS)
def test_r6_visuals_stays_in_settings(origin):
    rig = on_origin(origin)
    open_row(rig, "visuals")
    assert (rig.ctl.state, row_under_cursor(rig)) == ("settings", "Visuals")


@pytest.mark.parametrize("origin", ORIGINS)
def test_r6_info_leads_back_to_its_row(origin):
    ways = [lambda rig, c=control: rig.press(c) for control in states.CONTROLS]
    ways += [lambda rig: rig.turn("day"), lambda rig: rig.after(states.INFO_SHOWN)]
    for way in ways:
        rig = on_origin(origin)
        open_row(rig, "info")
        way(rig)
        assert (rig.ctl.state, row_under_cursor(rig)) == ("settings", "Info")


@pytest.mark.parametrize("origin", ORIGINS)
def test_r6_update_leads_back_to_its_row_after_its_last_text(origin):
    for control in states.CONTROLS:
        rig = on_origin(origin)
        open_row(rig, "update")
        rig.press(control)
        assert rig.ctl.state == "update"  # nothing before the last text
        rig.ctl.on_update("Done", True)
        rig.press(control)
        assert (rig.ctl.state, row_under_cursor(rig)) == ("settings", "Update")


@pytest.mark.parametrize("origin", ORIGINS)
@pytest.mark.parametrize("action", ["wifi", "restart", "shutdown"])
def test_r6_a_question_of_settings_leads_back_to_its_row(origin, action):
    name = dict((held, name) for name, held in menus.PAPER_MENU["settings"])[action]
    for way in (lambda rig: rig.press("select"), lambda rig: rig.press("month")):  # SELECT is on Cancel
        rig = on_origin(origin)
        open_row(rig, action)
        assert rig.ctl.state == "confirm"
        way(rig)
        assert (rig.ctl.state, row_under_cursor(rig)) == ("settings", name)
    for way in (lambda rig: rig.press("stop"), lambda rig: rig.after(states.MENU_IDLE)):
        rig = on_origin(origin)
        open_row(rig, action)
        way(rig)
        assert rig.ctl.state == origin


@pytest.mark.parametrize("origin", ORIGINS)
@pytest.mark.parametrize("action, what, name", [("restart", "reboot", "Restart"),
                                                ("shutdown", "poweroff", "Shut down")])
def test_r6_a_refused_power_step_leads_back_to_its_row(origin, action, what, name):
    for way in (lambda rig: rig.after(states.REFUSED_SECONDS), lambda rig: rig.press("select")):
        rig = on_origin(origin)
        open_row(rig, action)
        rig.ctl.menus.sel["confirm"] = 1
        rig.press("select")
        rig.ctl.on_power(False, what)
        assert rig.ctl.state == "notice"
        way(rig)
        assert (rig.ctl.state, row_under_cursor(rig)) == ("settings", name)
        rig.press("stop")  # the music was stopped, so a show that played comes back paused
        assert rig.ctl.state == {"dial": "dial"}.get(origin, "paused")


@pytest.mark.parametrize("report", [("refused", "menu", "cable"), ("left",)])
def test_r6_wifi_setup_ended_or_refused_leads_to_the_dial(report):
    rig = on_origin("playing")
    open_row(rig, "wifi")
    rig.ctl.menus.sel["confirm"] = 1
    rig.press("select")
    rig.ctl.on_wifi(*report)
    if report[0] == "refused":
        rig.after(states.REFUSED_SECONDS)
    assert rig.ctl.state == "dial"


@pytest.mark.parametrize("control", ["day", "year"])
def test_r6_day_and_year_choose_in_settings_as_in_the_menu(control):
    rig = on_origin("playing")
    open_settings(rig)
    rig.press(control)  # the cursor is on Visuals
    assert rig.commands() == [("visuals", False)] and rig.ctl.state == "settings"


@pytest.mark.parametrize("level", ["menu", "settings"])
@pytest.mark.parametrize("control", ["select", "play_pause", "day", "year", "ffwd", "rewind"])
def test_r6_a_hold_does_nothing_in_either_menu(level, control):
    rig = at_level(level)
    posts = len(rig.renderer.requests())
    rig.hold(control)
    assert (rig.ctl.state, rig.commands(), len(rig.renderer.requests())) == (level, [], posts)


# --- idle and the music controls -----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(LEVELS))
def test_r7_a_level_closes_when_idle_and_a_turn_starts_the_time_anew(name):
    after = {"volume": "menu", "tapes": "menu"}.get(name, "playing")
    rig = at_level(name)
    rig.after(states.MENU_IDLE - 1)
    assert rig.ctl.state == name
    rig.turn("day")
    rig.after(states.MENU_IDLE - 1)
    assert rig.ctl.state == name
    rig.after(1)
    assert rig.ctl.state == after


def test_r7_bands_closes_when_idle_to_the_dial():
    rig = bandpick_rig()
    rig.after(states.TAPES_IDLE - 1)
    rig.turn("day")
    rig.after(states.TAPES_IDLE - 1)
    assert rig.ctl.state == "bandpick"
    rig.after(1)
    assert rig.ctl.state == "dial"


def test_r7_info_closes_when_idle_to_settings():
    rig = on_origin("playing")
    open_row(rig, "info")
    rig.after(states.INFO_SHOWN - 1)
    assert rig.ctl.state == "info"
    rig.after(1)
    assert rig.ctl.state == "settings"


def music(rig, control):
    """What a music control asks for, at once and a second later."""
    rig.press(control)
    now = rig.commands()
    rig.after(1.0)
    return now, rig.commands()


@pytest.mark.parametrize("control", ["play_pause", "ffwd", "rewind"])
@pytest.mark.parametrize("name", [n for n in LEVELS if n != "tapes"])  # the tape list takes no music control
def test_r7_the_music_controls_work_on_every_level_as_in_todays_menu(name, control):
    today = music(at_level("menu", paper=False), control)
    assert today != ([], [])
    rig = at_level(name)
    posts = len(rig.renderer.requests())
    assert music(rig, control) == today
    assert (rig.ctl.state, len(rig.renderer.requests())) == (name, posts)
