"""Tests of the paper look's lists, questions and messages: what their requests say, the two menus and the way back.

A test is named `test_r<n>_...`. The clock is made up, and the controller is driven by hand through `MenuRig`: no
thread and no sleep. A rig is in today's look unless it is made by `paper_rig`.
"""
import dataclasses
import datetime
import random
from types import SimpleNamespace

import pytest

from timemachine import favorites
from timemachine.ui import anim, menus, screens, states, theme
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Boot, ListData, ListMenu, RandomTrip, Row, Said, Static
from timemachine.ui.papermoon import favorites as moon_favorites
from timemachine.ui.papermoon import places

from .test_favorites import ROW_GD, ROW_HERE, ROW_KG, fav_rig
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


MATRIX = (b"\x01\x00", b"\x00\x01")  # a code of two squares by two, as the Wi-Fi worker sends its rows


def confirmed(rig, action):
    """The question of `action` answered with its second row."""
    open_row(rig, action)
    rig.ctl.menus.sel["confirm"] = 1
    rig.press("select")


def walk(paper):
    """Every level, list, notice, setup view, update text and power message once, as what reached the renderer."""
    rigs = []

    def rig_on(origin="playing"):
        rigs.append(on_origin(origin, paper))
        return rigs[-1]

    rigs += [at_level(name, paper) for name in LEVELS if name != "settings"]
    rigs.append(bandpick_rig(paper))
    if paper:
        rigs.append(at_level("settings"))

    rig = rig_on()
    open_row(rig, "info")
    rig.ctl.on_info("wifi", "Home")
    for text in ("Up to date", "No network", "Rolled back"):
        rig = rig_on()
        open_row(rig, "update")
        rig.ctl.on_update("Updating...", False)
        rig.ctl.on_update(text, True)

    for ok in (True, False):
        rig = rig_on()
        open_row(rig, "speaker")
        rig.ctl.on_rooms(rig.ctl._search, ("Den",), True)
        rig.ctl.menus.sel["speaker"] = 1
        rig.press("select")
        assert rig.ctl.state == "switching"
        rig.ctl.on_switched(ok, "Den", "")

    for row in (0, 2):  # all bands, then one of the two
        rig = MenuRig({"paper": paper}).dial()
        rigs.append(rig)
        rig.ctl.installed, rig.ctl.chosen = ("GratefulDead", "Phish"), ("GratefulDead",)
        open_row(rig, "artist")
        rig.ctl.menus.sel["artist"] = row
        rig.press("select")
        assert rig.ctl.state == "switching"

    for action, step in (("restart", "reboot"), ("shutdown", "poweroff")):
        rig = rig_on()
        confirmed(rig, action)
        rig.ctl.on_power(False, step)

    rig = rig_on()
    confirmed(rig, "wifi")
    rig.ctl.on_wifi("setup", "Box-Setup", MATRIX, "menu")
    rig.after(states.SETUP_SWAP)
    rig.ctl.on_wifi("phone")
    rig.ctl.on_wifi("joining", "Home")
    rig.ctl.on_wifi("failed", "Home")
    rig.after(states.REFUSED_SECONDS)
    rig.ctl.on_wifi("trying")
    rig.ctl.on_wifi("joined", "Home")
    rig = rig_on()
    confirmed(rig, "wifi")
    rig.ctl.on_wifi("setup", "Box-Setup", MATRIX, "menu")
    rig.press("stop")
    for reason in ("cable", "other"):
        rig = rig_on()
        confirmed(rig, "wifi")
        rig.ctl.on_wifi("refused", "menu", reason)

    for hint in ("audience", "failed"):
        rig = fav_rig(extra={"paper": paper})
        rigs.append(rig)
        rig.hold("year")
        rig.ctl.on_fav_saved("GratefulDead", "1969-03-05", hint)
        assert rig.ctl.state == "notice"

    for report in (lambda c: c.on_sonos_missing("Den"), lambda c: c.on_rolled_back()):
        rig = rig_on()
        report(rig.ctl)
        rig.ctl.step()
        assert rig.ctl.state == "notice"
    for trouble in ("on_no_wifi", "on_player_error"):
        rig = MenuRig({"paper": paper}).dial()
        rigs.append(rig)
        rig.go_to(MENU_TWO)
        rig.press("select")
        assert rig.ctl.state == "travel"
        getattr(rig.ctl, trouble)()

    rig = MenuRig({"paper": paper})
    rigs.append(rig)
    rig.after(states.WIFI_SLOW)
    rig.ctl.on_ip("192.168.1.9")

    return [request for rig in rigs for name, request in rig.renderer.calls
            if isinstance(request, (Static, ListMenu, Boot))]


def test_r1_todays_requests_carry_no_data():
    seen = walk(paper=False)
    assert {type(r) for r in seen} >= {Static, ListMenu, Boot}
    assert [r for r in seen if r.data is not None] == []


def plain(value):
    """Whether `value` is made of tuples, texts, numbers and None only."""
    if dataclasses.is_dataclass(value):
        value = tuple(getattr(value, f.name) for f in dataclasses.fields(value))
    if isinstance(value, tuple):
        return all(plain(v) for v in value)
    return value is None or type(value) in (str, int, float)


def test_r2_every_list_and_message_of_the_paper_look_says_what_it_shows():
    seen = walk(paper=True)
    assert [r for r in seen if not isinstance(r.data, (ListData, Said))] == []
    assert [r.data for r in seen if not plain(r.data)] == []
    assert {r.data.level for r in seen if isinstance(r.data, ListData)} == {
        "menu", "settings", "artist", "speaker", "thisday", "favorites", "confirm", "tapes", "bands"}
    assert {r.data.kind for r in seen if isinstance(r.data, Said)} == {
        "starting", "looking", "loading", "switching", "didnt-load", "no-speaker", "no-wifi", "rolled-back",
        "speaker-changed", "speaker-kept", "update", "update-ok", "update-failed", "right-back", "refused-restart",
        "refused-shutdown", "setup-starting", "setup-by-hand", "setup-phone", "setup-joining", "setup-joined",
        "setup-failed", "setup-trying", "setup-leaving", "setup-refused", "fav-added", "fav-failed", "volume", "info",
        "code"}
    for request in seen:
        if isinstance(request.data, ListData):
            assert 0 <= request.data.sel < len(request.data.rows)
            keys = [row.key for row in request.data.rows]
            assert len(set(keys)) == len(keys)


def test_r2_the_messages_hold_the_names_their_words_need():
    said = [r.data for r in walk(paper=True) if isinstance(r.data, Said)]
    names = {}
    for s in said:
        names.setdefault(s.kind, set()).add(s.names)
    assert names["switching"] == {("All bands",), ("Phish",)}
    assert names["didnt-load"] == {("Mar 5 1969",)}
    assert names["no-speaker"] == {("Den",)}
    assert names["speaker-changed"] == {("Den",)} and names["speaker-kept"] == {("This box",)}
    assert names["update"] == {("Checking",), ("Updating",)}
    assert names["update-ok"] == {("Up to date",)}
    assert names["update-failed"] == {("No network",), ("Rolled back",)}
    assert names["setup-by-hand"] == {("Box-Setup",)}
    assert names["setup-joining"] == names["setup-joined"] == names["setup-failed"] == {("Home",)}
    assert names["setup-refused"] == {("Unplug the network cable first",), ("Run install_service.sh once",)}
    assert names["fav-added"] == {("Copying an audience tape for offline.",)}
    for kind in ("starting", "looking", "loading", "no-wifi", "rolled-back", "right-back", "refused-restart",
                 "refused-shutdown", "setup-starting", "setup-phone", "setup-trying", "setup-leaving", "fav-failed"):
        assert names[kind] == {()}, kind
    assert names["code"] == {(((1, 0), (0, 1)), "Press STOP to go back")}
    assert ("Home", "...", "...", "...") in names["info"]
    looks = {s.names[0]: s.look for s in said if s.kind == "switching"}
    assert looks["All bands"] is None
    assert looks["Phish"][:3] == ("Phish", "Phish", None)


def test_r2_the_code_at_boot_asks_for_a_scan():
    rig = paper_rig()
    rig.ctl.on_wifi("setup", "Box-Setup", MATRIX, "boot")
    assert rig.last.data.names[1] == "Scan with your phone"


# --- the texts of the rows -----------------------------------------------------------------------------------------


def texts(data):
    return [(row.name, row.value) for row in data.rows]


def test_r13_the_menus_say_the_rows_the_controller_holds():
    for name in ("menu", "settings"):
        rig = at_level(name)
        rig.turn("day")
        data = rig.last.data
        views = rig.ctl._level_rows(name)
        assert texts(data) == [(v.text, v.value) for v in views]
        assert [r.key for r in data.rows] == [(action,) for _, action in menus.PAPER_MENU[name]]
        assert [r.flags for r in data.rows] == ["dim" if v.kind == "muted" else "" for v in views]
        assert (data.level, data.sel, data.title, data.small) == (name, 1, "", "")
        assert {(r.look, r.part, r.venue) for r in data.rows} == {(None, None, None)}


def test_r13_a_show_of_today_says_its_year_and_keeps_the_raw_venue():
    venues = {"1969-03-05": "Fillmore West, San Francisco, CA", "1971-06-01": "", "1977-05-08": ""}
    shows = tuple((iso, 0, "GratefulDead") for iso in venues)
    data = menus.thisday_data(shows, list(venues.values()), (True, True, False), 0)
    assert texts(data) == [("Grateful Dead", "1969"), ("Grateful Dead", "1971  The tape doesn't say where"),
                           ("Grateful Dead", "1977  ..."), ("Back", "")]
    assert [r.venue for r in data.rows] == ["Fillmore West, San Francisco, CA", None, None, None]
    assert data.rows[0].key == ("show", "GratefulDead", "1969-03-05")
    assert data.rows[0].look == ("GratefulDead", "Grateful Dead", (3, 5, 1969), (1965, 1995))
    assert data.rows[-1].look is None


def test_r13_the_list_of_today_tells_an_unread_venue_from_an_empty_one():
    rig = MenuRig({"paper": True}, today=datetime.date(2026, 3, 5)).dial()
    for read, line in ((None, "..."), (lambda iso: False, "..."), (lambda iso: True, "The tape doesn't say where")):
        rig.ctl.lookup, rig.ctl.facts_known = lambda iso, shownum: ("GratefulDead", ""), read
        open_row(rig, "thisday")
        assert rig.last.data.rows[0].value == f"1969  {line}"
        rig.press("stop")


SAVED = (ROW_GD, favorites.FavRow("Phish", "1995-12-31", "", "saved", 0),
         favorites.FavRow("Phish", "1997-11-17", "McNichols Arena, Denver, CO", "waiting", 0),
         favorites.FavRow("Phish", "1998-04-02", "", "saving", 40),
         favorites.FavRow("Phish", "1998-04-03", "", "saving", 0),
         favorites.FavRow("GratefulDead", "1972-05-08", "", "full", 0),
         favorites.FavRow("GratefulDead", "1971-06-01", "", "streams", 0))
# The state of each of those copies as the design's list takes it
STATES = (None, None, 0.0, 0.4, 0.0, "Card is full", "Streams only")


def night(band, iso, venue):
    date = (int(iso[5:7]), int(iso[8:10]), int(iso[:4]))
    return SimpleNamespace(v=SimpleNamespace(date=date, band=theme.band(band, {})[0]), p=places.read(venue))


def drawn(row):
    """The second line of a row as the drawing writes it: the hall and town follow a row with a venue."""
    if row.venue is None:
        return row.value
    place = places.read(row.venue)
    return f"{row.value}  " + (", ".join(q for q in (place["hall"], places.place_name(place)) if q) or "On the road")


@pytest.mark.parametrize("here", ["kept", "not kept"])
def test_r13_the_favorites_equal_the_design_list(here):
    saved = SAVED + ((ROW_HERE,) if here == "kept" else ())
    rig = fav_rig(rows=saved, extra={"paper": True})
    open_row(rig, "favorites")
    data = rig.last.data
    kept = [(night(f.band, f.iso, f.venue), state) for f, state in
            zip(saved, STATES + ((None,) if here == "kept" else ()))]
    this = (night("GratefulDead", "1969-03-05", "Fillmore West"), here == "kept")
    items, _, parts = moon_favorites.items(kept, this)
    assert [(r.name, drawn(r), r.flags) for r in data.rows] == items
    assert [r.part for r in data.rows] == parts
    assert [r.key for r in data.rows][:3] == [("random",), ("this",), ("fav", "GratefulDead", "1977-05-08")]
    assert data.rows[1].look[2] == (3, 5, 1969) and data.rows[0].look == data.rows[1].look == data.rows[-1].look


def test_r13_the_playing_favorite_is_the_one_in_use():
    rig = fav_rig("playing", rows=(ROW_GD, ROW_HERE), extra={"paper": True})
    open_row(rig, "favorites")
    assert [r.key[-1] for r in rig.last.data.rows if r.flags == "on"] == ["1969-03-05"]


def test_r13_a_redraw_between_two_lists_says_the_facts_of_the_one_drawn():
    rig = fav_rig(rows=(ROW_GD, ROW_KG), extra={"paper": True})
    open_row(rig, "favorites")
    rig.ctl.on_favorites((ROW_GD,))
    rig.ctl.on_favorites(())  # the second comes too soon to be drawn: the list still holds the first
    rig.turn("day")
    assert [r.key[0] for r in rig.last.data.rows] == [r.key[0] for r in rig.ctl._listed]


def test_r13_the_tapes_by_kind_numbered_when_a_kind_repeats():
    ids = ("gd77.sbd.hicks.4982", "gd77.aud.wise.12", "gd77.sbd.miller.9", "tape1")
    facts = (("sbd", 5.0, 1204), ("aud", None, 0), ("sbd", 4.0, 1), (None, 3.0, 0))
    data = menus.tapes_data(ids, facts, 2, 1)
    assert texts(data) == [("Soundboard 1", (5.0, "1,204 reviews")), ("Audience", "Not rated  aud.wise.12"),
                           ("Soundboard 2", (4.0, "1 review")), ("Recording", "Not rated  tape1"),
                           ("Back", "Keep the current tape")]
    assert [r.flags for r in data.rows] == ["", "", "on", "", ""]
    assert [r.key for r in data.rows] == [("tape", i) for i in ids] + [("back",)]
    assert (data.level, data.sel) == ("tapes", 1)
    assert [r.name for r in menus.tapes_data(ids[:2], None, None, 0).rows] == ["Soundboard", "Audience", "Back"]


def test_r13_the_bands_of_a_date():
    rig = bandpick_rig()
    data = rig.last.data
    assert texts(data) == [(theme.band(band, {})[0], "1 tape") for band in BANDS_OF_TWO] + [("Back", "")]
    assert data.rows[1].key == ("band", "Phish") and data.rows[1].look[2] == (3, 5, 1969)
    assert menus.bands_data(("Phish",), (3,), "1997-11-17", 0).rows[0].value == "3 tapes"


def test_r13_the_artists_as_they_are_written_and_the_one_in_use_by_its_place():
    bands = {"NRBQ": {"name": "NRBQ"}, "Back": {"name": "Back"}}
    data = menus.artist_data(("NRBQ", "Back"), ("Back",), 0, bands)
    assert texts(data) == [("All bands", ""), ("Back", ""), ("NRBQ", ""), ("Back", "")]
    assert [r.flags for r in data.rows] == ["", "on", "", ""]
    assert [r.key for r in data.rows] == [("all",), ("band", "Back"), ("band", "NRBQ"), ("back",)]
    assert data.rows[0].look is None and data.rows[2].look == ("NRBQ", "NRBQ", None, None)
    assert [r.flags for r in menus.artist_data(("NRBQ", "Back"), ("Back", "NRBQ"), 0, bands).rows][0] == "on"


def test_r13_the_rooms_as_they_are_written_and_told_apart_by_place():
    rooms = ("KITCHEN", "Back", "This box", "Back")
    data = menus.speaker_data(rooms, False, "Back", 0)
    assert texts(data) == [("This box", "Headphone jack"), ("KITCHEN", ""), ("Back", ""), ("This box", ""),
                           ("Back", ""), ("Search again", ""), ("Back", "")]
    assert [r.key for r in data.rows] == [("box",), ("room", "KITCHEN", 1), ("room", "Back", 1),
                                          ("room", "This box", 1), ("room", "Back", 2), ("search",), ("back",)]
    assert [i for i, r in enumerate(data.rows) if r.flags == "on"] == [2]
    assert [i for i, r in enumerate(menus.speaker_data(rooms, False, "This box", 0).rows) if r.flags] == [0]
    assert texts(menus.speaker_data((), True, "This box", 0))[1:] == [("Looking...", ""), ("Back", "")]
    none = menus.speaker_data((), False, "This box", 0).rows
    assert [(r.name, r.flags) for r in none[1:]] == [("No Sonos found", "dim"), ("Search again", ""), ("Back", "")]
    switching = menus.speaker_data(rooms, False, "This box", 1, switching=True).rows[1]
    assert (switching.key, switching.name, switching.flags) == (("room", "KITCHEN", 1), "Looking...", "dim")


@pytest.mark.parametrize("what, title, small, yes", [
    ("restart", "Restart?", "Back in about a minute.", "Restart"),
    ("shutdown", "Shut down?", "The music will stop.", "Shut down"),
    ("wifi", "Set up Wi-Fi?", "The music stops while you do.", "Set up"),
    ("remove", "Remove it?", "Deletes the copy on this box.", "Remove")])
def test_r13_the_questions(what, title, small, yes):
    data = menus.confirm_data(what, 1)
    assert (data.level, data.sel, data.title, data.small) == ("confirm", 1, title, small)
    assert texts(data) == [("Cancel", ""), (yes, "")]


def test_r13_volume_and_info():
    rig = at_level("volume")
    assert rig.last.data == Said("volume", (rig.ctl.volume,))
    rig = on_origin("playing")
    open_row(rig, "info")
    for field, value in (("wifi", "Home"), ("ip", "10.0.0.2"), ("version", "v1"), ("mac", "unknown")):
        rig.ctl.on_info(field, value)
    assert rig.last.data == Said("info", ("Home", "10.0.0.2", "v1", "unknown"))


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
