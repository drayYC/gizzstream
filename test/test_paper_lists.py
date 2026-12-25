"""Tests of the paper look's lists, questions and messages: what their requests say, the two menus and the way back.

A test is named `test_r<n>_...`. The clock is made up, and the controller is driven by hand through `MenuRig`: no
thread and no sleep. A rig is in today's look unless it is made by `paper_rig`.
"""
import collections
import dataclasses
import datetime
import gc
import importlib
import json
import logging
import pathlib
import pkgutil
import random
import re
import subprocess
import sys
import tracemalloc
from types import SimpleNamespace

import numpy as np
import pytest

from timemachine import favorites
from timemachine import showdata
from timemachine import updater as release
from timemachine.ui import anim, menus, paper, paper_lists, papermoon, screens, states, theme
from timemachine.ui import render as render_mod
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import (Ambient, Boot, Closing, Landing, ListData, ListMenu, Opening, RandomTrip, Row, Said,
                                 ShutDown, Spin, Static, Travel)
from timemachine.ui.app import FINAL_TEXTS
from timemachine.ui.papermoon import adapter, core, lists, places
from timemachine.ui.papermoon import favorites as moon_favorites
from timemachine.wifi import qr as wifi_qr
from timemachine.wifi.nm import hotspot_ssid

from . import ui_samples
from .test_favorites import EMPTY_ISO, ROW_GD, ROW_HERE, ROW_KG, fav_rig
from .test_paper_engine import (BAR_ROWS, BAR_TEXT, ROOT, Stepped, dithered, levels, load_file,
                                no_ui_thread_left)  # noqa: F401  the guard runs for every test here
from .test_paper_stage import (BAND, DESIGN, FAR, FIRST, Box, Desk, Paper, ScenesReady, asked, box_on_dial, boxes_of,
                               give, landed_box, look, made, on_panel, open_rose, pick, playing_desk, posted, recorded,
                               right_show, rose_on, same, shows, unslept)  # noqa: F401  `unslept` is a fixture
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


def walk(paper, every=None):
    """Every level, list, notice, setup view, update text and power message once, as what reached the renderer.

    With `every`, a list, the screens that hold no list and no message are walked too, and each update text there is,
    and the rigs are added to it: their calls are all the renderer was asked for, in order."""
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

    if every is not None:
        every += rigs + rest_of_walk(paper)
    return data_carriers(rigs)


def data_carriers(rigs):
    """The requests of these rigs that can say what they show, in order."""
    return [request for rig in rigs for _, request in rig.renderer.calls
            if isinstance(request, (Static, ListMenu, Boot))]


def rest_of_walk(paper):
    """The part of `walk` whose screens are not a list or a message, and what its exact rows do not hold."""
    rigs = [on_origin("paused", paper)]

    rig = on_origin("ambient", paper)
    rigs.append(rig)
    rig.press("play_pause")  # the art closes

    rig = MenuRig({"paper": paper}).dial()
    rigs.append(rig)
    rig.hold("play_pause")  # a random show

    rig = on_origin("playing", paper)
    rigs.append(rig)
    rig.hold("day")
    assert rig.ctl.state == "sleep"

    rig = MenuRig({"paper": paper})
    rigs.append(rig)
    for collections in ((), ("GratefulDead",)):
        rig.ctl.on_collecting(collections, 0)

    rig = MenuRig({"paper": paper})
    rigs.append(rig)
    rig.ctl.on_wifi("setup", "Box-Setup", MATRIX, "boot")

    rig = fav_rig("playing", rows=(ROW_HERE,), extra={"paper": paper})
    rigs.append(rig)
    rig.hold("year")  # the show is kept already, so this asks before removing it
    assert rig.ctl.state == "confirm"

    for text in filter(None, release.STATUS_TEXTS.values()):
        rig = on_origin("playing", paper)
        rigs.append(rig)
        open_row(rig, "update")
        rig.ctl.on_update(text, text in FINAL_TEXTS)
    return rigs


def test_r1_todays_requests_carry_no_data():
    every = []
    walk(paper=False, every=every)
    seen = data_carriers(every)
    assert {type(r) for r in seen} >= {Static, ListMenu, Boot}
    assert [r for r in seen if r.data is not None] == []


# A process of its own: today's modules, then the walk of today's look with every paper module forgotten. The walk's
# rigs come from a test file that loads the paper look for its other tests, hence the forgetting.
TODAYS_WALK = """
import sys
import test.conftest
import timemachine.ui
from timemachine.ui import adapters, anim, app, menus, render, screens, states

def paper_modules():
    return sorted(n for n in sys.modules if n.startswith(("timemachine.ui.paper", "timemachine.ui.papermoon")))

assert paper_modules() == [], paper_modules()
import test.test_paper_lists as walks
for name in paper_modules():
    del sys.modules[name]
for name in [n for n in vars(timemachine.ui) if n.startswith("paper")]:
    delattr(timemachine.ui, name)  # else a late `from timemachine.ui import paper` would not load it again
every = []
walks.walk(paper=False, every=every)
seen = walks.data_carriers(every)
for request in seen:
    request.start({}).frame(0)
assert len(seen) > 50 and paper_modules() == [], (len(seen), paper_modules())
"""


def test_r1_no_list_or_message_of_todays_look_loads_a_paper_module():
    done = subprocess.run([sys.executable, "-c", TODAYS_WALK], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr[-2000:]


def test_r1_todays_random_trip_prints_without_the_favorite_mark():
    show = screens.ShowView("GratefulDead", (3, 5, 1969), "The Hall")
    assert "favorite" not in repr(RandomTrip(show, (1970,), favorite=True))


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


def at_boot():
    return paper_rig()


def still_looking():
    rig = at_boot()
    rig.after(states.WIFI_SLOW)
    return rig


def with_an_address():
    rig = at_boot()
    rig.ctl.on_ip("192.168.1.9")
    return rig


def no_network_on_the_way():
    rig = paper_rig().dial()
    rig.go_to(MENU_TWO)
    rig.press("select")
    rig.ctl.on_no_wifi()
    return rig


def after_a_rollback():
    rig = on_origin("playing")
    rig.ctl.on_rolled_back()
    rig.ctl.step()
    return rig


def answered(action):
    rig = on_origin("playing")
    confirmed(rig, action)
    return rig


def refused(action, step):
    rig = answered(action)
    rig.ctl.on_power(False, step)
    return rig


def in_setup(*events):
    rig = answered("wifi")
    for event in events:
        rig.ctl.on_wifi(*event)
    return rig


def left_setup():
    rig = in_setup(("setup", "Box-Setup", MATRIX, "menu"))
    rig.press("stop")
    return rig


def favorite_not_added():
    rig = fav_rig(extra={"paper": True})
    rig.hold("year")
    rig.ctl.on_fav_saved("GratefulDead", "1969-03-05", "failed")
    return rig


CODE_UP = ("setup", "Box-Setup", MATRIX, "menu")
# Each kind that says no name, and the event that says it
NAMELESS = {
    "starting": at_boot, "looking": still_looking, "loading": with_an_address, "no-wifi": no_network_on_the_way,
    "rolled-back": after_a_rollback, "right-back": lambda: answered("restart"),
    "refused-restart": lambda: refused("restart", "reboot"),
    "refused-shutdown": lambda: refused("shutdown", "poweroff"), "setup-starting": in_setup,
    "setup-phone": lambda: in_setup(CODE_UP, ("phone",)), "setup-trying": lambda: in_setup(CODE_UP, ("trying",)),
    "setup-leaving": left_setup, "fav-failed": favorite_not_added}


@pytest.mark.parametrize("kind", NAMELESS)
def test_r2_each_event_says_its_own_kind(kind):
    rig = NAMELESS[kind]()
    assert data_carriers([rig])[-1].data == Said(kind)  # a refusal is woken with its notice, not posted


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
    assert texts(data) == [("Grateful Dead", "1969"), ("Grateful Dead", "1971  Venue not known"),
                           ("Grateful Dead", "1977  ..."), ("Back", "")]
    assert [r.venue for r in data.rows] == ["Fillmore West, San Francisco, CA", None, None, None]
    assert data.rows[0].key == ("show", "GratefulDead", "1969-03-05")
    assert data.rows[0].look == ("GratefulDead", "Grateful Dead", (3, 5, 1969), (1965, 1995))
    assert data.rows[-1].look is None


def test_r13_the_list_of_today_tells_an_unread_venue_from_an_empty_one():
    rig = MenuRig({"paper": True}, today=datetime.date(2026, 3, 5)).dial()
    for read, line in ((None, "..."), (lambda iso: False, "..."), (lambda iso: True, "Venue not known")):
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


# --- the lists on the panel ----------------------------------------------------------------------------------------

G = ui_samples.GD
CODES = tuple(code for code, _, _ in DESIGN.BANDS)
TAPE_IDS = ("gd1977.1.sbd", "gd1977.2.mtx", "gd1977.3.aud", "gd1977.137684.sirmick", "gd1977.5.fm")
TAPE_FACTS = ((showdata.SBD, 5.0, 12), (showdata.MATRIX, 3.5, 4), (showdata.AUD, 0.0, 2), (showdata.UNKNOWN, None, 0),
              (showdata.FM, 4.0, 7))


def on_stage(request=None, under=G):
    """A paper stage whose screen is Playing of `under`, or nothing, with `request` over it."""
    stage = Paper()
    if under is not None:
        stage.front.post(Spin(under))
        stage.run(0.5)
    if request is not None:
        stage.front.post(request)
        stage.run(0.2)
    return stage


def turn_to(rig, sel):
    """Turn until the highlight of the list on show is on row `sel`; the request that says so."""
    for _ in range(80):
        at = rig.last.data.sel
        if at == sel:
            break
        rig.turn("day", 1 if sel > at else -1)
    assert rig.last.data.sel == sel
    return rig.last


def a_list(*names, sel=0, level="menu", **over):
    """A request that says a list of `names`, or of rows."""
    rows = tuple(n if isinstance(n, Row) else Row((n,), n) for n in names)
    return Static("Menu", lambda: None, data=ListData(level, rows, sel, **over))


def nights(data, under):
    """The Night each row of `data` wears, made here from what the row says."""
    out = []
    for row in data.rows:
        if row.look is None:
            out.append(under)
            continue
        code, name, date, years = row.look
        out.append(paper.adapter.Night(paper.adapter.View(name, code, date) if date
                                       else paper.adapter.face(name, code, years)))
    return out


def the_apps_own(data, under=G, at=None):
    """What `papermoon` draws for the facts that `data` holds, over the Night of `under`: at rest, or with the
    highlight at `at`."""
    st = paper.adapter.Night(paper.view_of(under))
    looks = nights(data, st) if any(row.look for row in data.rows) else None
    full = [row.part for row in data.rows]
    head = {"head": (data.title, data.small), "top_room": 46} if data.level == "confirm" else {}
    items = [(row.name, drawn(row), row.flags) for row in data.rows]
    return core.to565(lists.rows(st, items, data.sel if at is None else at, looks,
                                 full=full if any(p is not None for p in full) else None, **head))


def menu_at(sel, speaker=None):
    rig = on_origin("playing")
    if speaker:
        rig.ctl.speaker = speaker
    rig.press("month")
    return turn_to(rig, sel)


def settings_at(sel):
    rig = on_origin("playing")
    open_settings(rig)
    return turn_to(rig, sel)


def question(action, sel):
    rig = on_origin("playing")
    open_row(rig, action)
    return turn_to(rig, sel)


def speakers(rooms, done, sel, speaker="This box"):
    rig = on_origin("playing")
    rig.ctl.speaker = speaker
    open_row(rig, "speaker")
    rig.ctl.on_rooms(rig.ctl._search, rooms, done)
    return turn_to(rig, sel)


def artists_at(name):
    rig = on_origin("playing")
    rig.ctl.installed, rig.ctl.chosen = CODES, ("GratefulDead",)
    rig.ctl.bands = {code: {"name": screen, "years": years} for code, screen, years in DESIGN.BANDS}  # the design's
    open_row(rig, "artist")
    return turn_to(rig, [row.name for row in rig.last.data.rows].index(name))


def tapes_at(sel, ids=None, facts=None):
    ids, facts = ids or TAPE_IDS, facts or TAPE_FACTS
    rig = on_origin("playing")
    rig.ctl.tapes_of, rig.ctl.tape_rows = lambda iso: ids, lambda iso: facts
    open_row(rig, "tapes")
    return turn_to(rig, sel)


def ten_tapes():
    sbd, aud, mtx = showdata.SBD, showdata.AUD, showdata.MATRIX
    kinds = (sbd, sbd, aud, mtx, aud, aud, mtx, showdata.UNKNOWN, sbd, showdata.FM)
    ids = tuple(f"gd1977.{value}" for _, value, _ in DESIGN.TEN[:10])
    return tapes_at(7, ids, tuple((kind, None, 0) for kind in kinds))  # a row whose line fits whole


def kept(iso, venue, state="saved", pct=0, band="GratefulDead"):
    return favorites.FavRow(band, iso, venue, state, pct)


KEPT = (kept("1977-05-08", "Barton Hall, Cornell University, Ithaca, NY"),
        kept("1995-12-31", "Madison Square Garden, New York, NY", band="Phish"),
        kept("2024-08-16", "Forest Hills Stadium, Queens, NY", band="KingGizzardAndTheLizardWizard"))
COPYING = (KEPT[0]._replace(state="saving", pct=40), KEPT[1]._replace(state="full"),
           KEPT[2]._replace(state="streams"))


def favorites_at(sel, rows, playing=None):
    """The Favorites list from Playing of `playing`, a (band, date), or else from the Dial on a date with no show and
    with nothing playing, so the list has no row for a show of its own."""
    rig = fav_rig("dial" if playing is None else "playing", rows=rows, extra={"paper": True})
    if playing is None:
        rig.go_to(EMPTY_ISO)
    else:
        rig.ctl.tape = dataclasses.replace(rig.ctl.tape, collection=playing[0],
                                           date=datetime.date.fromisoformat(playing[1]))
    open_row(rig, "favorites")
    return turn_to(rig, sel)


def remove_asked():
    rig = fav_rig("playing", rows=(ROW_HERE,), extra={"paper": True})
    open_row(rig, "favorites")
    turn_to(rig, [row.name for row in rig.last.data.rows].index("Remove this show"))
    rig.press("select")
    assert rig.ctl.state == "confirm"
    return rig.last


# name -> (how the Controller comes to say it, the show under it)
REFERENCES = {
    "S08b-tape-list-stars": (lambda: tapes_at(1), G),
    "S08c-tape-list-stars-5sel": (lambda: tapes_at(0), G),
    "S08d-tape-list-stars-0sel": (lambda: tapes_at(2), G),
    "S08e-tape-list-unrated": (lambda: tapes_at(3), G),
    "S10a-menu": (lambda: menu_at(0), G),
    "S10c-menu-end": (lambda: menu_at(9), G),
    "S10d-settings": (lambda: settings_at(1), G),
    "S11a-artist": (lambda: artists_at("Grateful Dead"), G),
    "S11b-artist-scrolled": (lambda: artists_at("Karl Denson's Tiny Universe"), G),
    "S13a-confirm-shutdown": (lambda: question("shutdown", 0), G),
    "S13b-confirm-restart": (lambda: question("restart", 1), G),
    "S13e-confirm-wifi": (lambda: question("wifi", 0), G),
    "S16a-speaker-searching": (lambda: speakers(("Living Room",), False, 1), G),
    "S16b-speaker": (lambda: speakers(("Living Room", "Master Bedroom", "Living Room + Kitchen"), True, 3,
                                      "Living Room"), G),
    "S16c-speaker-none": (lambda: speakers((), True, 2), G),
    "S25d-favorites": (lambda: favorites_at(2, KEPT, ("Phish", "1995-12-31")), ui_samples.PH),
    "S25f-favorites-empty": (lambda: favorites_at(0, (), ("GratefulDead", "1977-05-08")), G),
    "S25h-favorite-remove": (remove_asked, G),
}
# Samples whose facts the app does not have: a tape there is named by its identifier alone, where the app says first
# that it is not rated; a row of a show there wears the face of its band, where the app's wears its date; and the menu
# there has a room in use beside a Volume row that is not dim, and Favorites a show that plays without a row of its
# own.
OWN_FACTS = {
    "S10b-menu-scrolled": lambda: menu_at(5, "Living Room + Kitchen"),
    "S25e-favorites-status": lambda: favorites_at(1, COPYING),
    "S25e2-favorites-full": lambda: favorites_at(2, COPYING),
    "S08-tape-list": ten_tapes,
    "S22a-this-day": lambda: this_day_at(0),
    "S22b-this-day-scrolled": lambda: this_day_at(1),
    "S24a-band-pick": lambda: bandpick_rig().last,
}


def this_day_at(sel):
    rig = on_origin("playing", today=datetime.date(2026, 3, 5))
    open_row(rig, "thisday")
    assert len(rig.last.data.rows) > 1
    return turn_to(rig, sel)


@pytest.mark.parametrize("name", REFERENCES)
def test_r8_a_list_matches_its_reference_from_the_controller_to_the_panel(name):
    make, under = REFERENCES[name]
    stage = on_stage(make(), under)
    on_panel(stage.g.panel.picture, name)
    assert not stage.g.problems


@pytest.mark.parametrize("name", OWN_FACTS)
def test_r8_a_list_of_the_apps_own_facts_is_what_the_package_draws(name):
    request = OWN_FACTS[name]()
    stage = on_stage(request)
    difference = ui_samples.compare(levels(the_apps_own(request.data)), levels(stage.g.panel.picture))
    assert difference.ok, difference
    assert not stage.g.problems


# --- the highlight and the rows ------------------------------------------------------------------------------------


def test_r9_the_first_picture_is_complete():
    stage = on_stage()
    stage.front.post(a_list("One", "Two", "Three", sel=2))
    stage.g.renderer.step()
    assert stage.scene.part.at == 2.0 and stage.scene.part.still
    shows(stage.g, the_apps_own(a_list("One", "Two", "Three", sel=2).data))


def test_r9_one_row_moves_in_the_next_picture_arrives_in_time_and_then_nothing_is_pushed():
    names = [f"Row {i}" for i in range(9)]
    stage = on_stage(a_list(*names, sel=3))
    before = stage.g.panel.picture.copy()
    stage.front.post(a_list(*names, sel=4), knob=True)
    stage.g.renderer.step()
    assert 3.0 < stage.scene.part.at < 4.0 and (stage.g.panel.picture != before).any()
    stage.run(0.3)
    assert stage.scene.part.at == 4.0 and stage.scene.part.still
    pushed = boxes_of(stage.g)
    stage.run(1.0)
    assert pushed == []
    shows(stage.g, the_apps_own(a_list(*names, sel=4).data))


def test_r9_a_turn_on_the_way_goes_on_from_where_the_highlight_is():
    names = [f"Row {i}" for i in range(9)]
    stage = on_stage(a_list(*names))
    seen = [0.0]
    for sel in (1, 2, 3, 4, 3, 2, 6):
        stage.front.post(a_list(*names, sel=sel), knob=True)
        for _ in range(2):
            stage.run(0.04)
            seen.append(stage.scene.part.at)
    stage.run(0.5)
    assert max(abs(b - a) for a, b in zip(seen, seen[1:])) < 3 and seen[-1] > 0
    assert max(b - a for a, b in zip(seen, seen[1:8])) < 1.0
    assert stage.scene.part.at == 6.0


def test_r10_the_highlight_stays_on_its_row_when_rows_come_and_go():
    stage = on_stage(a_list("This box", "Looking...", "Back", sel=2, level="speaker"))
    part = stage.scene.part
    stage.front.post(a_list("This box", "Den", "Office", "Search again", "Back", sel=4, level="speaker"))
    stage.g.renderer.step()
    assert stage.scene.part is part and part.at == 4.0 and part.still
    # a room that is added while the knob turns moves the row it is on, and the roll goes on
    stage.front.post(a_list("This box", "Den", "Office", "Search again", "Back", sel=3, level="speaker"))
    stage.run(0.04)
    at = part.at
    stage.front.post(a_list("This box", "Attic", "Den", "Office", "Search again", "Back", sel=4, level="speaker"))
    stage.g.renderer.step()
    assert 4.0 < part.at < at + 1.0  # the same place among the rows, one row further on, and a step nearer
    stage.run(0.5)
    assert part.at == 4.0


def test_r10_a_row_that_is_gone_leaves_the_highlight_inside_the_list():
    stage = on_stage(a_list("One", "Two", "Three", "Four", sel=3))
    stage.front.post(a_list("One", "Two", sel=1))
    stage.run(0.5)
    assert stage.scene.part.at == 1.0 and not stage.g.problems


def test_r10_a_room_called_back_is_a_room():
    stage = on_stage(speakers(("Back", "THIS BOX"), True, 1))
    data = stage.scene.part._data
    assert [row.name for row in data.rows] == ["This box", "Back", "THIS BOX", "Search again", "Back"]
    shows(stage.g, the_apps_own(data))


# --- the looks of the rows -----------------------------------------------------------------------------------------


def test_r11_a_look_is_made_when_its_row_is_first_reached_and_once_only(monkeypatch):
    stage = on_stage()
    views = made(monkeypatch)
    rig = on_origin("playing")
    rig.ctl.installed, rig.ctl.chosen = CODES, ("GratefulDead",)
    open_row(rig, "artist")
    turn_to(rig, 3)  # the list comes on further down, so the row above has no look yet
    stage.front.post(rig.last)
    stage.run(0.3)
    assert len(rig.last.data.rows) == len(CODES) + 2 and len(views) <= 2
    first = list(views)
    stage.front.post(rig.last)
    stage.run(0.3)
    assert views == first
    rig.turn("day", -1)
    stage.front.post(rig.last, knob=True)
    stage.g.renderer.step()
    part, data = stage.scene.part, rig.last.data
    assert data.sel < part.at < data.sel + 1  # still on the way
    target = data.rows[data.sel].look
    made_by_then = list(views)
    assert len(made_by_then) == len(first) + 1 and (made_by_then[-1].code, made_by_then[-1].band) == target[:2]
    # the row it rolls to wears its look in that same picture: the panel shows what the looks of the rows give
    shows(stage.g, the_apps_own(data, at=part.at))
    del views[len(made_by_then):]  # those the check above made
    stage.run(0.3)
    rig.turn("day")
    stage.front.post(rig.last, knob=True)
    stage.run(0.3)
    assert len(views) == len({repr(view) for view in views})
    assert all(view.date[2] > 1960 and view.band != "Time Machine" for view in views)


def test_r11_the_nights_are_made_on_the_thread_that_draws(monkeypatch):
    stage = on_stage()
    views = made(monkeypatch)
    stage.front.post(artists_at("Grateful Dead"))
    assert views == []
    stage.run(0.3)
    assert views


def test_r11_a_band_wears_the_face_of_its_years():
    data = artists_at("Grateful Dead").data
    designed = {code: (screen, tuple(years)) for code, screen, years in DESIGN.BANDS}
    for row in data.rows[1:-1]:
        code, name, date, years = row.look
        assert date is None and (name, years) == designed[code]


# --- the screen under a list ---------------------------------------------------------------------------------------


def menu_over(box, seconds=0.5):
    """The menu is opened over what is on, and `seconds` pass."""
    box.press("month")
    box.run(seconds)
    assert box.scene.part.kind == "list"


def close_menu(box):
    """The menu is closed; the very next picture."""
    box.press("month")
    box.g.renderer.step()


def test_r24_playing_comes_back_as_the_same_part_at_once_with_no_new_night(unslept, monkeypatch):
    box = landed_box(visuals=False)
    box.run(paper.AHEAD + 1.0)  # what Playing makes ahead has been asked for
    part = box.scene.part
    menu_over(box, 2.0)
    assert box.scene.under is part
    views, jobs = made(monkeypatch), len(box.builder.jobs)
    close_menu(box)
    assert box.scene.part is part and box.scene.under is None
    assert views == [] and len(box.builder.jobs) == jobs  # before the check below, which makes a Night of its own
    right_show(box, FIRST)


def test_r24_through_menu_settings_and_a_question_the_same_part_is_under(unslept):
    box = landed_box(visuals=False)
    part = box.scene.part
    menu_over(box)
    open_settings_of(box)
    assert box.scene.under is part and box.scene.part.kind == "list"
    box.press("stop")
    box.g.renderer.step()
    assert box.scene.part is part


def open_settings_of(box):
    """From the menu, Settings, and in it the question before shutting down."""
    for action in ("settings", "shutdown"):
        sel = [row.key for row in box.scene.part._data.rows].index((action,))
        for _ in range(20):
            at = box.scene.part._data.sel
            if at == sel:
                break
            box.turn("day", 1 if sel > at else -1)
            box.run(1.0)  # a turn soon after another moves more than one row
        assert box.scene.part._data.sel == sel
        box.press("select")
        box.run(0.3)
    assert box.app.controller.state == "confirm"


def test_r24_the_dial_comes_back_complete_and_the_time_away_is_no_step(unslept, monkeypatch):
    box = box_on_dial(visuals=False)
    box.run(1.0)
    part, date = box.scene.part, box.scene.part.dialer.now["st"].v.date
    menu_over(box, 20.0)
    assert box.scene.under is part
    steps, frame = [], part.dialer.frame
    monkeypatch.setattr(part.dialer, "frame", lambda dt, **words: (steps.append(dt), frame(dt, **words))[1])
    close_menu(box)
    assert box.scene.part is part and part.dialer.now["st"].v.date == date
    assert steps[0] == 0.0, steps
    shows(box.g, core.to565(box.scene.picture))


def cover(box, seconds=0.5):
    """A list reaches the screen with no knob: the Controller opens none over a flight."""
    box.front.post(a_list("One", "Back"))
    box.run(seconds)
    assert box.scene.part.kind == "list"


def posts_of(box, monkeypatch):
    """The requests the app posts from here on."""
    seen, post = [], box.front.post
    monkeypatch.setattr(box.front, "post", lambda request, **kw: (seen.append(request), post(request, **kw))[1])
    return seen


def test_r24_a_flight_goes_on_and_one_whose_sound_came_under_a_list_lands(unslept, monkeypatch):
    box = box_on_dial(visuals=False)
    seen = posts_of(box, monkeypatch)
    pick(box, FIRST)
    part = box.scene.part
    flight = [request for request in seen if paper.KINDS.get(type(request)) == "flight"][-1]
    cover(box)
    assert box.scene.under is part
    box.front.post(flight)
    box.g.renderer.step()
    assert box.scene.part is part
    cover(box)
    box.play(FIRST)
    box.run(0.3)
    assert box.scene.part is part and part.landed is not None
    box.run(6.0)
    assert box.scene.part.kind == "playing"
    right_show(box, FIRST)


def test_r24_a_landing_under_a_list_ends_in_playing(unslept, monkeypatch):
    box = box_on_dial(visuals=False)
    seen = posts_of(box, monkeypatch)
    pick(box, FIRST)
    box.play(FIRST)
    box.run(0.5)
    part = box.scene.part
    assert part.kind == "flight" and part.landed is not None
    sound = seen[-1]
    cover(box, 10.0)
    box.front.post(sound)
    box.g.renderer.step()
    assert box.scene.part.kind == "playing"
    right_show(box, FIRST)


def test_r24_another_show_under_the_list_comes_at_once():
    other = dataclasses.replace(G, date=(5, 9, 1977))
    stage = on_stage(a_list("One", "Back"))
    part = stage.scene.under
    stage.front.post(Spin(other))
    stage.g.renderer.step()
    assert stage.scene.part is not part and stage.scene.part.night.v.date == (5, 9, 1977)
    shows(stage.g, core.to565(stage.scene.picture))


def test_r24_a_dial_over_a_list_over_playing_starts_at_its_own_date():
    stage = on_stage(a_list("One", "Back"))
    stage.front.post(posted())
    stage.g.renderer.step()
    part = stage.scene.part
    assert part.kind == "dial" and part.dialer.now["st"].v.date == posted().show.date


def test_r24_a_foreign_request_and_sleep_let_the_screen_under_go():
    for act in (lambda front: front.post(Boot()), lambda front: front.sleep()):
        stage = on_stage(a_list("One", "Back"))
        assert stage.scene.under is not None
        act(stage.front)
        stage.run(1.0)
        stage.front.wake(Spin(G))
        stage.run(0.5)
        assert stage.scene.under is None and stage.scene.part.kind == "playing"


def test_r24_a_wake_without_a_request_draws_the_list_again_on_its_row():
    request = a_list("One", "Two", "Three", sel=2)
    stage = on_stage(request)
    stage.front.sleep()
    stage.run(2.0)
    stage.front.wake()
    stage.run(0.5)
    part = stage.scene.part
    assert part.kind == "list" and part.at == 2.0 and stage.scene.under is None
    fresh = on_stage(None)
    fresh.front.post(request)
    fresh.run(0.7)
    np.testing.assert_array_equal(stage.g.panel.picture, fresh.g.panel.picture)


def assert_rose_is_back(box, part, rose, closed=False):
    close_menu(box)
    assert box.scene.part is part and part.rose is rose and not part.opens and not part.moving
    same(box.scene.picture, open_rose(part, 0.0))
    shows(box.g, core.to565(box.scene.picture))


@pytest.mark.parametrize("seconds", (0.0, 8.0), ids=("still opening", "open"))
def test_r24_the_rose_comes_back_open_with_no_record(seconds, unslept):
    box = landed_box(ambient_delay_s=6)
    box.g.clock.advance(1.3)
    box.run(0.4)
    part = box.scene.part
    assert part.kind == "art" and part.opens and part.rose is not None
    box.run(seconds)
    rose = part.rose
    menu_over(box)
    assert_rose_is_back(box, part, rose)


def test_r24_a_rose_not_made_yet_comes_as_a_cut(unslept):
    desk = playing_desk()
    desk.post(Spin(G))
    look(desk)
    desk.post(Opening(G))
    look(desk)
    part = desk.scene.part
    assert part.kind == "art" and part.rose is None
    say(desk, a_list("One", "Back"))
    look(desk)
    desk.post(Ambient(G))
    look(desk)
    assert desk.scene.part is part and not part.opens and not part.moving
    desk.scene.builder.step()
    look(desk)
    assert part.rose is not None
    same(desk.scene.picture, open_rose(part, 0.0))


def rose_of(desk):
    """The made rose of the show that plays on `desk`."""
    desk.post(Ambient(G))
    look(desk)
    desk.scene.builder.step()
    look(desk)
    assert desk.scene.part.rose is not None
    return desk.scene.part


def say(desk, request):
    """A list given to a scene alone."""
    message = paper.Message("list", request, request.name, desk.now)
    desk.scene.put(message)
    desk.scene.take(message)


@pytest.mark.parametrize("at", ("opening", "closing"))
def test_r24_a_rose_left_in_a_move_is_open_or_gone(at, unslept):
    desk = playing_desk()
    desk.post(Spin(G))
    look(desk)
    look(desk, paper.AHEAD + 1.0)
    desk.scene.builder.step()
    desk.post(Opening(G))
    look(desk)
    part = desk.scene.part
    assert part.opens and part.rose is not None
    if at == "closing":
        look(desk, 8.0)
        desk.post(Closing(G))
        look(desk, 0.1)
        assert part.closing is not None
    say(desk, a_list("One", "Back"))
    look(desk, 3.0)
    desk.post(Ambient(G) if at == "opening" else Spin(G))
    look(desk)
    if at == "opening":
        assert desk.scene.part is part and not part.opens
        same(desk.scene.picture, open_rose(part, 0.0))
    else:
        assert desk.scene.part is part.under


def test_r24_a_song_that_changed_under_the_list_raises_no_name(unslept):
    desk = playing_desk()
    desk.post(Spin(G))
    look(desk)
    part = rose_of(desk)
    say(desk, a_list("One", "Back"))
    next_song = dataclasses.replace(G, track="Sugaree", n=13)
    desk.post(Ambient(next_song))
    look(desk)
    assert desk.scene.part is part
    look(desk, 1.0)
    same(desk.scene.picture, open_rose(part, 1.0))


def test_r24_an_ambient_of_another_show_cuts_to_that_show(unslept):
    desk = playing_desk()
    desk.post(Spin(G))
    look(desk)
    part = rose_of(desk)
    say(desk, a_list("One", "Back"))
    other = dataclasses.replace(G, date=(5, 9, 1977))
    desk.post(Ambient(other))
    look(desk)
    assert desk.scene.part is not part and desk.scene.part.under.night.v.date == (5, 9, 1977)
    assert not desk.scene.part.opens


# --- a list that fails ---------------------------------------------------------------------------------------------

FAILED = "paper: list {} failed, today's picture is shown"


def broken(*args, **kwargs):
    raise RuntimeError("papermoon")


def break_rows(monkeypatch, when=lambda items, at: True):
    """`lists.rows` raises where `when` says so: by the rows it draws and by where the highlight is."""
    real = lists.rows

    def rows(st, items, at, *args, **kwargs):
        if when(items, at):
            broken()
        return real(st, items, at, *args, **kwargs)

    monkeypatch.setattr(lists, "rows", rows)


def is_menu(items, at):
    return items[0][0] == TOP[0]


def failures(caplog):
    """The lines about a list that failed, each with its traceback."""
    found = [r for r in caplog.records if r.name == paper.LOG.name and r.levelno >= logging.ERROR]
    assert all(r.exc_info for r in found)
    return [r.getMessage() for r in found]


def today(request):
    """The panel with today's picture of `request`."""
    return dithered(request.start({}).frame(0).image)


def drawing(*names, sel=0, level="menu", **over):
    """`a_list` whose request has a picture of its own, a different one for each list and highlight."""
    data = a_list(*names, sel=sel, level=level, **over).data
    return Static("Menu", lambda: screens.notice(level, data.title or names[0], names[sel]), data=data)


def lists_of(seen):
    return [request for request in seen if isinstance(getattr(request, "data", None), ListData)]


def turn_box_to(box, seen, key):
    """Turn until the highlight is on the row of `key`; the request that says so."""
    for _ in range(40):
        data = lists_of(seen)[-1].data
        sel = [row.key for row in data.rows].index(key)
        if data.sel == sel:
            return lists_of(seen)[-1]
        box.turn("day", 1 if sel > data.sel else -1)
        box.run(1.0)  # a turn soon after another moves more than one row
    raise AssertionError(f"no way to {key}")


@pytest.mark.parametrize("where", ("first picture", "middle of a roll", "applied"))
def test_r28_a_menu_that_fails_is_todays_picture_and_can_still_be_used(where, unslept, monkeypatch, caplog):
    box = landed_box(visuals=False)
    seen = posts_of(box, monkeypatch)
    under = box.scene.part
    if where == "first picture":
        break_rows(monkeypatch, is_menu)
    elif where == "middle of a roll":
        break_rows(monkeypatch, lambda items, at: is_menu(items, at) and at != int(at))
    else:
        real = paper_lists._item
        monkeypatch.setattr(paper_lists, "_item",
                            lambda level, row: broken() if level == "menu" else real(level, row))
    menu_over(box)
    if where == "middle of a roll":
        assert failures(caplog) == []
        shows(box.g, core.to565(box.scene.picture))
    names = [row.name for row in lists_of(seen)[-1].data.rows]
    for direction in (1, 1, -1):  # the menu's own rows in today's drawing, and each turn shows
        before = box.panel.copy()
        box.turn("day", direction)
        box.run(1.0)
        assert [row.name for row in lists_of(seen)[-1].data.rows] == names
        shows(box.g, today(lists_of(seen)[-1]))
        assert (box.panel != before).any()
    assert failures(caplog) == [FAILED.format("menu")]  # one line, not one for each turn

    turn_box_to(box, seen, ("settings",))
    box.press("select")  # choosing works, and the next level is paper again
    box.run(1.0)
    assert box.app.controller.state == "settings" and isinstance(box.scene.part, paper_lists.ListPart)
    shows(box.g, core.to565(box.scene.picture))
    assert box.scene.under is under and failures(caplog) == [FAILED.format("menu")]

    box.press("month")  # the menu is opened again: it tries paper, and says so once more
    box.run(1.0)
    turn_box_to(box, seen, ("tour",))
    assert isinstance(box.scene.part, paper_lists.PlainPart)
    assert failures(caplog) == [FAILED.format("menu")] * 2

    close_menu(box)
    assert box.scene.part is under and box.scene.under is None
    right_show(box, FIRST)
    assert not box.g.problems


def test_r28_every_row_of_settings_in_todays_picture(unslept, monkeypatch, caplog):
    box = landed_box(visuals=False)
    seen = posts_of(box, monkeypatch)
    menu_over(box)
    turn_box_to(box, seen, ("settings",))
    break_rows(monkeypatch)
    box.press("select")
    box.run(1.0)
    assert len(lists_of(seen)[-1].data.rows) == len(SETTINGS)
    shows(box.g, today(lists_of(seen)[-1]))
    assert failures(caplog) == [FAILED.format("settings")] and not box.g.problems


@pytest.mark.parametrize("make, level, rows", (
    (lambda: menu_at(0), "menu", len(TOP)),
    (lambda: artists_at("Grateful Dead"), "artist", len(CODES) + 2),
    (lambda: tapes_at(1), "tapes", len(TAPE_IDS) + 1),
    (lambda: question("restart", 1), "confirm", 2),
    (lambda: bandpick_rig().last, "bands", 3),
), ids=("menu", "artists", "tapes", "a question", "bands"))
def test_r28_each_kind_of_list_falls_back_to_its_own_rows(make, level, rows, monkeypatch, caplog):
    request = make()
    assert len(request.data.rows) == rows
    break_rows(monkeypatch)
    stage = on_stage(request)
    shows(stage.g, today(request))
    assert failures(caplog) == [FAILED.format(level)]
    assert isinstance(stage.scene.under, paper.PlayingPart) and not stage.g.problems


@pytest.mark.parametrize("what", ((paper.adapter, "face"), (paper_lists.ListPart, "_dress")), ids=("face", "dress"))
def test_r28_a_row_whose_look_fails_falls_back(what, unslept, monkeypatch, caplog):
    request = artists_at("Grateful Dead")
    stage = on_stage()
    monkeypatch.setattr(*what, broken)
    stage.front.post(request)
    stage.run(0.3)
    shows(stage.g, today(request))
    assert failures(caplog) == [FAILED.format("artist")] and not stage.g.problems


def test_r28_a_post_that_fails_on_a_list_that_was_up_falls_back(monkeypatch, caplog):
    stage = on_stage(drawing("One", "Two"))
    under = stage.scene.under
    monkeypatch.setattr(paper_lists, "_item", broken)
    request = drawing("One", "Two", sel=1)
    stage.front.post(request)
    stage.run(0.3)
    assert isinstance(stage.scene.part, paper_lists.PlainPart) and stage.scene.under is under
    shows(stage.g, today(request))
    assert failures(caplog) == [FAILED.format("menu")]


def test_r28_another_question_tries_paper_again(monkeypatch, caplog):
    break_rows(monkeypatch, lambda items, at: items[1][0] == "Yes")
    ask = [drawing("Cancel", yes, level="confirm", title=title) for title, yes in (("One?", "Yes"), ("Two?", "Sure"))]
    stage = on_stage(ask[0])
    assert isinstance(stage.scene.part, paper_lists.PlainPart)
    stage.front.post(ask[1])
    stage.run(0.3)
    assert isinstance(stage.scene.part, paper_lists.ListPart)
    shows(stage.g, core.to565(stage.scene.picture))


def test_r28_the_hold_bar_and_the_next_paper_list_are_right_after_todays_picture(monkeypatch, caplog):
    break_rows(monkeypatch, is_menu)
    request = drawing(*TOP)
    stage = on_stage(request)
    shows(stage.g, today(request))
    stage.g.renderer.hold(BAR_TEXT)
    stage.g.run(1.0)
    assert (stage.g.panel.picture[:BAR_ROWS] != today(request)[:BAR_ROWS]).any()
    assert np.array_equal(stage.g.panel.picture[24:], today(request)[24:])
    stage.g.renderer.release()
    stage.g.run(0.3)
    shows(stage.g, today(request))
    after = a_list("One", "Back", level="settings")
    stage.front.post(after)
    stage.run(0.3)
    shows(stage.g, the_apps_own(after.data))
    assert not stage.g.problems


def test_r28_when_todays_picture_fails_too_the_renderer_has_it(monkeypatch, caplog):
    stage = on_stage(a_list("One", "Back"))
    before = stage.g.panel.picture.copy()
    break_rows(monkeypatch)
    stage.front.post(Static("Menu", broken, data=a_list(*TOP, level="settings").data))
    stage.run(0.3)
    assert [p[0] for p in stage.g.problems] == ["Menu"]
    assert np.array_equal(stage.g.panel.picture, before)
    monkeypatch.undo()
    stage.front.post(a_list("One", "Back", sel=1))
    stage.run(0.5)
    shows(stage.g, core.to565(stage.scene.picture))


# --- Screen trouble ------------------------------------------------------------------------------------------------

TROUBLE = ("Screen trouble", "Could not draw this screen", "Turn the box off and on.")


def break_papermoon(monkeypatch):
    """Every function and class of the drawing package raises from here on, also under the names `paper` holds."""
    for info in pkgutil.iter_modules(papermoon.__path__):
        module = importlib.import_module(f"{papermoon.__name__}.{info.name}")
        for name, value in list(vars(module).items()):
            if callable(value) and getattr(value, "__module__", None) == module.__name__:
                monkeypatch.setattr(module, name, broken)
    for name in ("layer", "playing", "Rose"):
        monkeypatch.setattr(paper, name, broken)


@pytest.mark.parametrize("first", (lambda: Spin(G), posted), ids=("playing", "dial"))
def test_r29_with_papermoon_broken_the_plain_notice_is_on_the_panel(first, monkeypatch):
    break_papermoon(monkeypatch)
    stage = Paper()
    stage.front.post(first())
    stage.run(1.0)
    shows(stage.g, dithered(screens.notice(*TROUBLE)))
    assert stage.g.light.value == pytest.approx(0.8)


def test_r29_with_papermoon_broken_a_menu_is_todays_picture(monkeypatch):
    break_papermoon(monkeypatch)
    request = drawing(*TOP)
    stage = on_stage(request, under=None)
    shows(stage.g, today(request))
    assert not stage.g.problems


def test_r29_todays_look_shows_the_same_notice_without_papermoon():
    # a process of its own, in which the package can not be imported at all
    code = """
import sys
sys.modules["timemachine.ui.papermoon"] = None
import numpy as np
from timemachine.ui import display, screens, viz
from timemachine.ui.render import Renderer
from test.conftest import FakeBlockST7735R, FakeClock, FakePWMLED

class Fails:
    name, after = "Fails", None
    def start(self, shared):
        raise OSError("no picture")

clock = FakeClock(1000.0)
panel = FakeBlockST7735R("fake-spi", rotation=90, x_offset=0, y_offset=0, clock=clock)
renderer = Renderer(display.Display(panel=panel, clock=clock, light=FakePWMLED(19), upside_down=False,
                                    psychedelic_row=False, bgr=False, brightness=0.8), clock=clock)
renderer.post(Fails())
renderer.step()
want = display.pack565(viz.to_panel(screens.notice(%r, %r, %r)))
assert np.array_equal(panel.picture, want)
assert not [name for name in sys.modules if name.startswith("timemachine.ui.papermoon.")]
""" % TROUBLE
    root = pathlib.Path(__file__).parents[1]
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr


# --- a tape without a rating ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("identifier, line", (
    ("gd1977.miller.97065.sbeok.shnf", "Not rated  miller.97065…"),
    ("gd1977.miller.97065", "Not rated  miller.97065"),
    # the first part alone is too wide: it is the package's cut by the letter that shortens it
    ("gd1977." + "w" * 30 + ".shnf", "Not rated  " + "w" * 30 + ".shnf"),
), ids=("cut at a dot", "whole", "one part too wide"))
def test_r30_a_tape_without_a_rating_keeps_the_parts_of_its_identifier_that_fit(identifier, line):
    ids, facts = (identifier, "gd1977.2.aud"), ((showdata.UNKNOWN, None, 0), (showdata.AUD, None, 0))
    request = tapes_at(0, ids, facts)
    stage = on_stage(request)
    first, *others = request.data.rows
    wanted = dataclasses.replace(request.data, rows=(dataclasses.replace(first, value=line), *others))
    assert paper_lists._item("tapes", first)[1] == line
    difference = ui_samples.compare(levels(the_apps_own(wanted)), levels(stage.g.panel.picture))
    assert difference.ok, difference
    assert not stage.g.problems


# --- the messages --------------------------------------------------------------------------------------------------

KING = menus.band_look("KingGizzardAndTheLizardWizard")
BUTTONS = (("SELECT", "tries again"), ("STOP", "goes back"))
# kind -> the row of the design's table of texts that says it
DESIGN_ROWS = {
    "starting": "Starting", "looking": "Starting, after 60 s", "loading": "Loading", "switching": "Changing band",
    "didnt-load": "Show didn't load", "no-speaker": "Speaker not found", "no-wifi": "Wi-Fi lost",
    "rolled-back": "Update undone at start", "speaker-changed": "Speaker changed",
    "speaker-kept": "Speaker didn't change", "update": "Update", "update-ok": "Update, results",
    "update-failed": "Update, results, fallen", "see-you": "Shutting down", "right-back": "Restarting",
    "refused-shutdown": "Refused", "refused-restart": "Refused", "setup-starting": "Wi-Fi setup begins",
    "setup-by-hand": "Or by hand", "setup-phone": "Phone connected", "setup-joining": "Joining",
    "setup-joined": "Joined", "setup-failed": "Not joined", "setup-trying": "Going back, trying the saved one",
    "setup-leaving": "Going back, trying the saved one", "setup-refused": "Setup refused",
    "fav-added": "Favorite", "fav-failed": "Favorite failed",
}
NAMES = {
    "switching": "All bands", "didnt-load": "May 8 1977", "no-speaker": "Living Room", "speaker-changed": "Den",
    "speaker-kept": "This box", "update": "Checking", "update-ok": "Up to date", "update-failed": "No network",
    "setup-by-hand": "Box-Setup", "setup-joining": "Home", "setup-joined": "Home", "setup-failed": "Home",
    "setup-refused": "Run install_service.sh once", "fav-added": "Copying it to this box.",
}


def design_texts():
    """The design's table of texts: row -> (what the moon does, the words)."""
    text = (pathlib.Path(__file__).parents[1] / "plans" / "paper-engine" / "design" / "SPEC-OVERHAUL.md").read_text()
    table = text.split("**Every text on the box.**")[1].split("Second lines of the menu")[0]
    rows, before = {}, ""
    for line in table.splitlines():
        if line.startswith("|") and "---" not in line:
            when, moon, words = (cell.strip() for cell in line.split("|")[1:4])
            if when != "When":
                rows[when or f"{before}, fallen"] = (moon, words)
                before = when
    return rows


def told(kind, *names, look=None):
    """A request that says a message, with a picture of its own for today's look."""
    return Static("Notice", lambda: screens.notice("", kind, ""), data=Said(kind, names, look))


def drawn_message(night, title, keys=(), moon="fallen", t=9.0, small=""):
    """The panel's picture of what `papermoon` draws for these words."""
    return core.to565(papermoon.messages.message(night, title, small, keys, moon, t))


def lines(*words):
    return tuple((None, line) for line in words)


def after(seconds, request, under=G):
    """The stage with `request` posted over Playing of `under`, or nothing, at `seconds` from its first picture."""
    stage = on_stage(under=under)
    stage.front.post(request)
    stage.g.renderer.step()
    stage.g.clock.advance(seconds)
    stage.g.renderer.step()
    return stage


@pytest.mark.parametrize("kind", paper_lists.SAYS)
def test_r14_each_message_says_the_words_of_the_design(kind):
    assert set(DESIGN_ROWS) == set(paper_lists.SAYS)
    moon, cell = design_texts()[DESIGN_ROWS[kind]]
    name = NAMES.get(kind, "")
    title, small, keys, does = paper_lists._words(Said(kind, (name,) if name else ()))
    said = [title, small] + [" ".join(filter(None, key)) for key in keys]
    said = [words for words in said if words]
    wanted = cell.split(" / ")
    assert len(said) == len(wanted), (said, wanted)
    for words, place in zip(said, wanted):
        assert words == name or words == place or words in re.split(r", or | - or | or |, ", place), (words, place)
    if moon not in ("postmark", "sign"):  # a favorite is a message only away from Playing and the Dial
        assert does == moon


# sample -> (kind, its names, its look, the show under it or None for the box's own night, the time of the sample)
MESSAGES = {
    "S01-boot-wifi": ("starting", (), None, None, 0.5),
    "S01b-boot-wifi-slow": ("looking", (), None, None, 1.4),
    "S02-loading": ("loading", (), None, None, 2.2),
    "S11c-switching": ("switching", (KING[1],), KING, G, 0.35),
    "S13c-shutting-down": ("see-you", (), None, G, 1.1),
    "S13d-restarting": ("right-back", (), None, G, 0.7),
    "S16d-speaker-set": ("speaker-changed", ("Living Room + Kitchen",), None, G, 2.0),
    "S17-sonos-missing": ("no-speaker", ("Living Room",), None, G, 9.0),
    "S18-fetch-failed": ("didnt-load", ("May 8 1977",), None, G, 9.0),
    "S19-no-wifi": ("no-wifi", (), None, G, 9.0),
    "S21b-setup-text": ("setup-by-hand", ("TimeMachine-AB12",), None, None, 1.0),
    "S21d-setup-phone": ("setup-phone", (), None, None, 1.0),
    "S21e-setup-joining": ("setup-joining", ("HomeNet",), None, None, 0.6),
    "S21f-setup-joined": ("setup-joined", ("HomeNet",), None, None, 1.0),
    "S21g-setup-failed": ("setup-failed", ("HomeNet",), None, None, 9.0),
    "S21h-setup-refused": ("setup-refused", ("Run install_service.sh once",), None, None, 9.0),
    "S21i-setup-leaving": ("setup-leaving", (), None, None, 0.3),
    "S21j-setup-trying": ("setup-trying", (), None, None, 2.4),
    "S21k-setup-cable": ("setup-refused", ("Unplug the network cable first",), None, None, 9.0),
    "M01-update-checking": ("update", ("Checking",), None, G, 0.5),
    "M02-update-loading": ("update", ("Updating",), None, G, 1.4),
    "M03-update-restarting": ("update", ("Restarting",), None, G, 2.2),
    "M04-update-none": ("update-ok", ("Up to date",), None, G, 1.0),
    "M05-update-no-network": ("update-failed", ("No network",), None, G, 9.0),
    "M06-update-failed": ("update-failed", ("Update failed",), None, G, 9.0),
    "M07-update-undone": ("rolled-back", (), None, G, 9.0),
    "M08-speaker-failed": ("speaker-kept", ("Living Room + Kitchen",), None, G, 9.0),
    "M09-restart-failed": ("refused-restart", (), None, G, 9.0),
    "M10-shutdown-failed": ("refused-shutdown", (), None, G, 9.0),
    "M11-switching-all": ("switching", ("All bands",), None, None, 0.35),
    "M12-setup-starting": ("setup-starting", (), None, None, 0.5),
    "M13-setup-long-name": ("setup-joining", ("Blue House Guest Network 5G Barn",), None, None, 0.6),
    "M14-sonos-long-name": ("no-speaker", ("Living Room + Kitchen + Patio",), None, G, 9.0),
}


@pytest.mark.parametrize("name", MESSAGES)
def test_r14_a_message_matches_its_sample(name, monkeypatch):
    kind, names, wears, under, t = MESSAGES[name]
    stage = after(t, told(kind, *names, look=wears), under)
    assert not stage.g.problems
    if under is not None and wears is None:
        on_panel(stage.g.panel.picture, name)
        return
    # The reference wears a made-up night: the box's own with another date, or a show of the band. The app's has
    # no show to wear, so the design's own words are drawn again on the app's night.
    night = paper_lists._dressed(wears) if wears else paper_lists.home()
    monkeypatch.setattr(DESIGN, "home", lambda: night)
    monkeypatch.setattr(DESIGN, "kg", lambda: night)
    shows(stage.g, core.to565({**DESIGN.screens(), **DESIGN.more()}[name][1]()))


def test_r14_boot_and_cant_play_reach_the_panel_as_messages_from_the_controller(unslept):
    rig = paper_rig()
    stage = after(2.0, rig.last, under=None)
    shows(stage.g, drawn_message(paper_lists.home(), "Time Machine",
                                 lines("Connecting to Wi-Fi", "This can take a minute"), "work", 2.0))
    box = box_on_dial(visuals=False)
    pick(box, FIRST)
    box.g.clock.advance(60.0)
    box.run(1.0)
    assert box.app.controller.state == "cantplay" and box.scene.part.kind == "message"
    box.run(7.0)
    assert box.scene.part.still
    shows(box.g, drawn_message(box.scene.part.night, "This show didn't load", BUTTONS, small="Mar 5 1969"))


def test_r14_names_that_do_not_fit_or_can_not_be_written_are_stood_in_for():
    long = "The Very Long Room Name That Goes On And On Upstairs"
    title, _, keys, _ = paper_lists._words(Said("no-speaker", (long,)))
    assert keys[0][1].endswith("…") and long.startswith(keys[0][1][:-1])
    assert paper_lists.letters.TEXT.width(keys[0][1], 6.6) <= 148
    assert paper_lists._words(Said("no-speaker", ("Гостиная",)))[2][0][1] == "Speaker"
    assert paper_lists._words(Said("setup-joined", ("ホーム",)))[2][0][1] == "Your network"
    look = ("Akvarium", "Аквариум", None, None)
    assert paper_lists._words(Said("switching", ("Аквариум",), look))[0] == "Akvarium"
    ssid = "Abcdefgh Ijklmnop Qrstuvwx Yzabc"  # 32 letters, the longest a network can have
    for kind in ("no-speaker", "setup-failed"):
        assert any(ssid in key for key in paper_lists._words(Said(kind, (ssid,)))[2])
    assert paper_lists._words(Said("fav-added", ("",)))[1] == ""  # no name is missing, so none is stood in for


# --- time and rest -------------------------------------------------------------------------------------------------


def counted(monkeypatch):
    """The times of the message pictures drawn from here on."""
    times, real = [], paper_lists.messages.message
    monkeypatch.setattr(paper_lists.messages, "message",
                        lambda *args: (times.append(args[-1]), real(*args))[1])
    return times


def test_r16_a_fallen_moon_is_drawn_until_it_lies_still_and_then_no_more(monkeypatch):
    times = counted(monkeypatch)
    stage = on_stage()
    stage.front.post(told("no-wifi"))
    stage.run(6.2)
    assert len(times) > 150 and not stage.scene.part.still
    stage.run(0.2)
    assert stage.scene.part.still and times[-1] == 6.25 and stage.g.renderer.step() is None
    drawn, pushed = len(times), boxes_of(stage.g)
    stage.run(10.0)
    assert len(times) == drawn and pushed == []


@pytest.mark.parametrize("kind, names", (("loading", ()), ("speaker-changed", ("Den",))), ids=("work", "up"))
def test_r16_a_moon_at_work_or_up_runs_on(kind, names, monkeypatch):
    stage = on_stage()
    stage.front.post(told(kind, *names))
    stage.run(60.0)
    times = counted(monkeypatch)
    stage.run(1.0)
    assert 29 <= len(times) <= 31 and not stage.scene.part.still


def test_r16_a_new_status_goes_on_and_another_title_starts(monkeypatch):
    stage = on_stage(under=None)
    stage.front.post(told("starting"))
    stage.run(3.0)
    part = stage.scene.part
    stage.front.post(told("looking"))
    stage.g.renderer.step()
    stage.g.clock.advance(1.0)
    stage.g.renderer.step()
    assert stage.scene.part is part
    home = paper_lists.home()
    shows(stage.g, drawn_message(home, "Time Machine", lines("Still looking for Wi-Fi", "Check that the router is on"),
                                 "work", 4.0))
    stage.front.post(told("setup-leaving"))
    stage.g.renderer.step()
    stage.g.clock.advance(1.0)
    stage.g.renderer.step()
    assert stage.scene.part is not part
    shows(stage.g, drawn_message(home, "Reconnecting", lines("About 30 seconds"), "work", 1.0))


def test_r16_a_fallen_moon_keeps_its_rest_under_the_same_title(monkeypatch):
    stage = on_stage()
    stage.front.post(told("no-wifi"))
    stage.run(8.0)
    rest = stage.g.panel.picture.copy()
    times = counted(monkeypatch)
    stage.front.post(told("no-wifi"))
    stage.run(1.0)
    assert times == [6.25] and np.array_equal(stage.g.panel.picture, rest)


@pytest.mark.parametrize("kind", paper_lists.SAYS)
def test_r16_only_these_messages_let_the_screen_under_go(kind):
    stage = on_stage()
    stage.front.post(told(kind, *((NAMES[kind],) if kind in NAMES else ())))
    stage.run(0.1)
    gone = kind in ("starting", "looking", "loading", "switching", "didnt-load")
    assert (stage.scene.under is None) is gone


# --- Volume and Info -----------------------------------------------------------------------------------------------


INFO = tuple(value for _, value in ui_samples.INFO_PAIRS)  # what the reference of Info was drawn from


@pytest.mark.parametrize("name, data", (
    ("S23a-volume", Said("volume", (80,))),
    ("S23b-volume-zero", Said("volume", (0,))),
    ("S12-info", Said("info", INFO)),
), ids=("volume", "muted", "info"))
def test_r19_volume_and_info_match_their_samples(name, data):
    stage = on_stage(Static("Volume", lambda: screens.volume(0, (255, 255, 255)), data=data))
    on_panel(stage.g.panel.picture, name)
    assert stage.scene.part.still and stage.g.renderer.step() is None and not stage.g.problems


def choose_in(box, action):
    """From a screen of the box: the menu, Settings where the row is there, and SELECT on the row."""
    box.press("month")
    box.run(0.3)
    path = ("settings", action) if menus.parent(action, True) == "settings" else (action,)
    for step in path:
        sel = [row.key for row in box.scene.part._data.rows].index((step,))
        for _ in range(20):
            at = box.scene.part._data.sel
            if at == sel:
                break
            box.turn("day", 1 if sel > at else -1)
            box.run(1.0)  # a turn soon after another moves more than one row
        box.press("select")
        box.run(0.3)


def test_r19_a_turn_of_the_volume_shows_in_the_next_picture(unslept):
    box = landed_box(visuals=False)
    under = box.scene.part
    choose_in(box, "volume")
    assert box.scene.part.kind == "volume" and box.scene.under is under
    for direction in (-1, -1, 1):
        box.turn("day", direction)
        box.g.renderer.step()
        level = box.app.controller.volume
        shows(box.g, core.to565(papermoon.messages.volume(box.scene.part.night, level)))


def test_r19_info_fills_in_one_value_after_another(unslept):
    box = landed_box(visuals=False)
    choose_in(box, "info")
    part = box.scene.part
    assert part.kind == "info"
    pairs = [[label, "..."] for label in ("Wi-Fi", "Address", "Version", "Hardware")]
    for i, (field, value) in enumerate(zip(menus.INFO_FIELDS, INFO)):
        box.app.controller.on_info(field, value)
        box.g.renderer.step()
        pairs[i][1] = value
        assert box.scene.part is part
        shows(box.g, core.to565(papermoon.messages.info(part.night, pairs)))


# --- favorites -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("screen", ("playing", "dial"))
def test_r26_from_playing_and_the_dial_a_save_is_the_postmark(screen, unslept):
    box = landed_box(visuals=False) if screen == "playing" else box_on_dial(visuals=False)
    box.app.inbox.put(("favorites", ()))
    box.run(0.5)
    part = box.scene.part
    box.app.controller._emit_save(BAND, FIRST, box.app.controller.state)
    box.app.controller.on_fav_saved(BAND, FIRST, "copy")
    box.run(0.5)
    assert box.scene.part is part and part.kind == screen and box.scene.under is None
    assert part._saving is not None and not part._saving.failed


@pytest.mark.parametrize("origin", ("menu", "favorites"))
def test_r26_from_a_list_a_save_is_a_message_and_then_the_list_again(origin, unslept):
    box = landed_box(visuals=False)
    box.app.inbox.put(("favorites", ()))
    box.run(0.5)
    under = box.scene.part
    box.press("month")
    box.run(0.3)
    if origin == "favorites":
        box.press("month")
        choose_in(box, "favorites")
    assert box.app.controller.state == origin
    box.app.controller._emit_save(BAND, FIRST, origin)
    box.app.controller.on_fav_saved(BAND, FIRST, "copy")
    box.run(1.0)
    assert box.scene.part.kind == "message" and box.scene.under is under
    assert box.scene.part._words[:2] == ("Favorite added", states.SAVED_HINTS["copy"])
    shows(box.g, core.to565(box.scene.picture))
    box.run(states.SAVED_SECONDS)
    assert box.app.controller.state == origin and box.scene.part.kind == "list" and box.scene.under is under


def test_r26_over_another_notice_it_is_a_message_and_couldnt_add_it_falls():
    stage = on_stage()
    under = stage.scene.part
    stage.front.post(told("no-wifi"))
    stage.run(1.0)
    failed = Static("Notice", lambda: screens.notice("", "Couldn't add it", ""), about="failed",
                    data=Said("fav-failed"))
    stage.front.post(failed)
    stage.run(8.0)
    assert stage.scene.part.kind == "message" and stage.scene.under is under
    shows(stage.g, drawn_message(stage.scene.part.night, "Couldn't add it"))


# --- a message that fails ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("where", ("_words", "messages"))
def test_r28_a_message_that_fails_logs_one_line_and_the_next_post_draws(where, monkeypatch, caplog):
    stage = on_stage()
    before = stage.g.panel.picture.copy()
    if where == "_words":
        monkeypatch.setattr(paper_lists, "_words", broken)
    else:
        monkeypatch.setattr(paper_lists.messages, "message", broken)
    stage.front.post(told("no-wifi"))
    stage.run(1.0)
    assert len([r for r in caplog.records if r.levelno >= logging.ERROR]) == 1
    assert [p[0] for p in stage.g.problems] == ["Notice"]
    assert np.array_equal(stage.g.panel.picture, before)
    assert stage.scene.part is None and stage.scene.under is None
    monkeypatch.undo()
    stage.front.post(told("no-wifi"))
    stage.run(8.0)
    shows(stage.g, drawn_message(stage.scene.part.night, "Lost the Wi-Fi",
                                 small="Trying again. The music comes back on its own."))


# --- the Wi-Fi code ------------------------------------------------------------------------------------------------


SSIDS = ("TimeMachine-AB12", "TimeMachine-AB12-Back-Room-12345")  # 16 letters and 32
BY_PHONE, BY_STOP = "Scan with your phone", "Press STOP to go back"


def joining(ssid):
    """The code of `ssid` as the Wi-Fi worker sends it."""
    return wifi_qr.matrix(wifi_qr.join_text(ssid))


def code_request(matrix, foot=BY_PHONE):
    said = Said("code", (tuple(tuple(row) for row in matrix), foot))
    return Static("Setup", lambda: screens.setup_qr(matrix), data=said)


def drawn_code(matrix, foot=BY_PHONE):
    """The panel's picture of the code, as `papermoon` draws it on the box's own night."""
    return core.to565(papermoon.messages.qr(paper_lists.home(), [list(row) for row in matrix], foot))


def words_from(monkeypatch):
    """The title and the time of every picture of a message from now on."""
    seen, real = [], paper_lists.messages.message

    def message(night, title, small, keys, moon, t):
        seen.append((title, t))
        return real(night, title, small, keys, moon, t)

    monkeypatch.setattr(paper_lists.messages, "message", message)
    return seen


def setup_shows(box, title):
    """The message titled `title` is on the panel."""
    assert box.scene.part.kind == "message" and box.scene.part._words[0] == title
    shows(box.g, core.to565(box.scene.picture))


@pytest.mark.parametrize("origin", ("boot", "menu"))
def test_r17_every_setup_view_is_drawn_and_the_code_and_its_words_take_turns(origin, monkeypatch, unslept):
    if origin == "menu":
        box = box_on_dial()
        rig = SimpleNamespace(ctl=box.app.controller, press=box.press)
        confirmed(rig, "wifi")
        box.run()
        setup_shows(box, "Wi-Fi setup")  # "Starting"
    else:
        box = Box()
        box.run()
    ctl, rows, foot = box.app.controller, joining(SSIDS[0]), BY_STOP if origin == "menu" else BY_PHONE
    seen = words_from(monkeypatch)

    def report(*event, seconds=0.3):
        ctl.on_wifi(*event)
        box.run(seconds)

    report("setup", SSIDS[0], rows, origin)
    assert box.scene.part.kind == "code"
    shows(box.g, drawn_code(rows, foot))
    for _ in range(2):
        del seen[:]
        box.run(states.SETUP_SWAP)
        setup_shows(box, "Join this Wi-Fi")
        assert seen[0] == ("Join this Wi-Fi", 0.0)
        box.run(states.SETUP_SWAP)
        assert box.scene.part.kind == "code"
        shows(box.g, drawn_code(rows, foot))
    report("phone")
    setup_shows(box, "Pick your Wi-Fi")
    report("joining", "Home")
    setup_shows(box, "Joining your Wi-Fi")
    report("failed", "Home")
    setup_shows(box, "Couldn't join the Wi-Fi")
    box.run(states.REFUSED_SECONDS)
    shows(box.g, drawn_code(rows, foot))  # a failed join leads back to the code
    report("trying")
    setup_shows(box, "Trying saved Wi-Fi")
    report("joined", "Home")
    setup_shows(box, "Joined your Wi-Fi")
    assert not box.g.problems


def test_r17_stop_on_the_code_and_a_refusal_are_drawn(unslept):
    box = box_on_dial()
    ctl = box.app.controller
    confirmed(SimpleNamespace(ctl=ctl, press=box.press), "wifi")
    ctl.on_wifi("setup", SSIDS[0], joining(SSIDS[0]), "menu")
    box.run()
    box.press("stop")
    box.run()
    setup_shows(box, "Reconnecting")
    ctl.on_wifi("refused", "menu", "cable")
    box.run()
    setup_shows(box, "Couldn't start Wi-Fi setup")
    assert not box.g.problems


def test_r17_a_post_while_the_code_is_up_loses_nothing():
    first, second = joining(SSIDS[0]), joining("TimeMachine-CD34")
    stage = on_stage(code_request(first))
    under = stage.scene.under
    assert under.kind == "playing"
    stage.front.post(code_request(second, BY_STOP))
    stage.run(0.3)
    shows(stage.g, drawn_code(second, BY_STOP))
    assert stage.scene.under is under
    stage.front.post(Spin(G))
    stage.run(0.3)
    assert stage.scene.part is under and stage.scene.under is None
    assert not stage.g.problems


@pytest.mark.parametrize("ssid", SSIDS, ids=("16", "32"))
def test_r18_every_square_of_the_code_is_exact_on_the_panel_from_the_first_picture_to_the_last(ssid):
    assert len(ssid) in (16, 32)
    matrix = joining(ssid)
    n = len(matrix)
    assert n == 29
    stage = on_stage()
    stage.front.post(Static("Before", lambda: screens.notice("", "Before", "")))  # one of today's pictures
    stage.run(0.3)
    stage.front.post(code_request(matrix))
    stage.g.renderer.step()
    first = stage.g.panel.picture.copy()

    side = n * 3 + 24
    x0, y0 = 6, (128 - 14 - side) // 2 + 1
    want = np.full((side, side), 0xFFFF)  # the card: four white squares on each side of the code
    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            if dark:
                want[12 + 3 * r:15 + 3 * r, 12 + 3 * c:15 + 3 * c] = 0x0000
    assert np.array_equal(first[y0:y0 + side, x0:x0 + side], want)
    shows(stage.g, drawn_code(matrix))
    stage.run(states.SETUP_SWAP - 0.1)
    assert np.array_equal(stage.g.panel.picture, first)
    stage.g.renderer.hold(BAR_TEXT)
    stage.g.run(1.0)
    assert np.array_equal(stage.g.panel.picture, first)  # no strip over the code
    stage.g.renderer.release()
    stage.g.run(0.3)
    assert np.array_equal(stage.g.panel.picture, first) and not stage.g.problems


@pytest.mark.parametrize("name, foot", (("S21a-setup-qr", BY_PHONE), ("S21c-setup-qr-menu", BY_STOP)))
def test_r18_the_code_equals_the_design(name, foot, monkeypatch):
    monkeypatch.setattr(paper_lists, "home", DESIGN.home)  # the design's box says a date, the app's none
    stage = on_stage(code_request(json.loads((DESIGN.DATA / "qr.json").read_text()), foot), under=None)
    on_panel(stage.g.panel.picture, name)


# --- Collecting shows ----------------------------------------------------------------------------------------------


def collecting_drawn(monkeypatch, clock):
    """(time, lit moons, count, band named, number of moons) of every picture of Collecting from now on."""
    seen, real = [], paper_lists.messages.collecting

    def collecting(night, count, band, looks, done, t=0.0):
        seen.append((clock(), done, count, band, len(looks)))
        return real(night, count, band, looks, done, t)

    monkeypatch.setattr(paper_lists.messages, "collecting", collecting)
    return seen


def test_r20_a_moon_more_every_015_s_and_never_past_the_loader(monkeypatch):
    stage = on_stage()
    seen = collecting_drawn(monkeypatch, stage.g.clock)
    stage.front.post(anim.Collecting(CODES, 0, None))
    stage.run(0.2)
    assert stage.scene.under is None  # the screen before is of no use to it
    assert (seen[0][1], seen[0][2]) == (0, 0)  # no count yet reads 0
    stage.front.post(anim.Collecting(CODES, 5, 100))
    stage.run(0.4)
    half = seen[-1][1]
    assert 0 < half < 5
    stage.front.post(anim.Collecting(CODES, 7, 200))  # in the middle of the walk
    stage.run(2.0)
    lit = [s[1] for s in seen]
    steps = [(t, done) for (t, done, *_), before in zip(seen[1:], lit) if done != before]
    assert [done for _, done in steps] == [1, 2, 3, 4, 5, 6, 7]
    assert min(b - a for (a, _), (b, _) in zip(steps, steps[1:])) >= anim.COLLECT_STEP - 1e-6
    assert seen[-1][1:] == (7, 200, theme.band(CODES[7])[0], len(CODES))
    assert stage.scene.part.moving and not stage.g.problems


@pytest.mark.parametrize("order", ((), ("Phish",), ("Phish", "Ween", "GratefulDead", "Osees", "Goose")),
                         ids=("none", "shorter", "longer"))
def test_r20_the_order_of_the_loader_names_the_moons(order, monkeypatch):
    collections = ("GratefulDead", "Phish", "Ween")
    stage = on_stage()
    seen = collecting_drawn(monkeypatch, stage.g.clock)
    stage.front.post(anim.Collecting(collections, 9, 3, order))
    stage.run(0.3)
    bands = order[:3] + collections[len(order[:3]):]
    assert seen[-1][1:] == (2, 3, theme.band(bands[2])[0], 3)
    assert stage.scene.part._bands == bands and not stage.g.problems


def test_r20_an_order_that_grows_changes_the_moons_that_are_drawn():
    stage = on_stage()
    stage.front.post(anim.Collecting(CODES[:4], 2, 1, (CODES[0],)))
    stage.run(0.3)
    night = stage.scene.part.night
    looks = dict(stage.scene.part._looks)
    stage.front.post(anim.Collecting(CODES[:4], 2, 1, (CODES[0], CODES[1])))  # the same bands
    stage.run(0.3)
    assert stage.scene.part.night is night
    stage.front.post(anim.Collecting(CODES[:4], 2, 1, (CODES[0], CODES[5])))
    stage.run(0.3)
    assert stage.scene.part.night is not night
    assert all(stage.scene.part._looks[code] is look for code, look in looks.items())


def test_r20_the_box_collects_in_the_paper_look_under_todays_name(unslept):
    box = Box()
    box.run()
    box.app.controller.on_collecting(CODES[:3], 1, 40)
    box.run(0.5)
    assert box.scene.part.kind == "collecting" and box.shown[-1].name == "Collecting"
    assert not box.shown[-1].crossfades
    shows(box.g, core.to565(box.scene.picture))
    assert not box.g.problems


@pytest.mark.parametrize("name, count, done", (("S03b-collecting-many", 48210, 12),
                                               ("S03c-collecting-many-start", 1203, 0)))
def test_r20_collecting_equals_the_design(name, count, done, monkeypatch):
    nights = {code: night for (code, _, _), night in zip(DESIGN.BANDS, DESIGN.band_nights())}
    monkeypatch.setattr(paper_lists, "home", DESIGN.home)  # the design says names and years of its own
    monkeypatch.setattr(paper_lists, "_dressed", lambda look: nights[look[0]])
    part = paper_lists.CollectingPart(None, SimpleNamespace(request=anim.Collecting(CODES, done, count)))
    part.picture(0.0)
    on_panel(core.to565(part.picture(0.5)), name)


def test_r20_the_eight_bands_of_the_design_as_the_app_has_them():
    # the design's S03 names a band the loader is not at, so this is the package's picture of what the app says
    eight = ("GratefulDead", "Phish", "KingGizzardAndTheLizardWizard", "BillyStrings", "Ween", "JerryGarciaBand",
             "WidespreadPanic", "Osees")
    part = paper_lists.CollectingPart(None, SimpleNamespace(request=anim.Collecting(eight, 6, 23412)))
    looks = [adapter.stage(adapter.face(theme.band(c)[0], c, theme.year_range(c))) for c in eight]
    part.picture(0.0)
    want = papermoon.messages.collecting(paper_lists.home(), 23412, theme.band(eight[6])[0], looks, 6, 0.5)
    assert np.array_equal(core.to565(part.picture(0.5)), core.to565(want))


# --- shutting down, restarting and the random favorite -------------------------------------------------------------


POWER = {"shutdown": "poweroff", "restart": "reboot"}


class Power:
    """A box whose question before `action` has just been answered with yes, the clock standing at that moment.
    `watch` runs it in steps of 10 ms and the app's own power command, on a `sudo` that runs nothing."""

    def __init__(self, action, monkeypatch, code=0, box=None):
        self.box = box or landed_box(visuals=False)
        self.under = self.box.scene.part
        self.ran, self.moons, self.dark, self.pushed = [], [], None, None  # times are seconds from the confirm
        self.box.app._run = lambda argv: self.ran.append((self.now(), argv)) or SimpleNamespace(returncode=code)
        real = paper_lists.messages.message

        def message(night, title, small="", keys=(), moon="fallen", t=9.0):
            self.moons.append((self.now(), title, moon, t))
            return real(night, title, small, keys, moon, t)

        monkeypatch.setattr(paper_lists.messages, "message", message)
        choose_in(self.box, action)
        self.box.turn("day", 1)
        self.box.run(1.0)
        self.start = self.box.g.clock()
        self.box.press("select")
        assert self.box.app.controller.state == "power"

    def now(self):
        return self.box.g.clock() - getattr(self, "start", 0.0)

    def watch(self, until, commands=True):
        app, g = self.box.app, self.box.g
        while self.now() < until - 1e-6:
            app.tick()
            for work in (app.work, app.menu_work) if commands else ():
                while not work.empty():
                    item = work.get_nowait()
                    if item and item[0] == "power":
                        app.execute(item)
            g.run(0.01)
            if self.dark is None and g.renderer._asleep:
                self.dark, self.pushed = self.now(), len(g.panel.blocks)

    def ran_once(self, action, at):
        [(when, argv)] = self.ran
        assert argv == ["sudo", "-n", POWER[action]] and at - 1e-6 <= when <= at + 0.02

    def assert_dark_after_the_moon(self):
        """The moon is down at 2.0 s, the light goes next, and nothing is drawn after that."""
        down = [when for when, _, _, t in self.moons if t == 2.0]
        assert len(down) == 1 and 2.0 - 1e-6 <= down[0] <= 2.05 and self.moons[-1][3] == 2.0
        assert down[0] <= self.dark <= down[0] + 0.05
        assert len(self.box.g.panel.blocks) == self.pushed and self.box.g.light.value == 0


def test_r21_shut_down_sets_the_moon_goes_dark_and_then_powers_off(monkeypatch, unslept):
    power = Power("shutdown", monkeypatch)
    power.watch(1.0)
    screen = power.box.shown[-1]
    assert type(screen) is paper.Screen and isinstance(screen.request, anim.ShutDown) and screen.name == "ShutDown"
    assert (screen.crossfades, screen.moves_tier, screen.dark_after) == (False, False, True)
    assert power.moons[-1][1:3] == ("See you soon", "set") and power.box.g.light.value > 0 and power.dark is None
    shows(power.box.g, core.to565(power.box.scene.picture))
    power.watch(2.55)
    assert power.dark is not None and power.ran == []  # the light is on its way out
    power.watch(4.0)
    power.assert_dark_after_the_moon()
    power.ran_once("shutdown", states.SHUTDOWN_SECONDS)
    assert len(power.box.g.panel.blocks) == power.pushed and power.box.scene.under is power.under
    assert not power.box.g.problems


def test_r21_restart_reboots_after_its_own_picture_and_not_before_a_second(monkeypatch, unslept):
    power = Power("restart", monkeypatch)
    power.watch(0.99)
    screen = power.box.shown[-1]
    assert type(screen) is paper.Screen and screen.request.data.kind == "right-back" and power.ran == []
    assert (screen.crossfades, screen.moves_tier, screen.dark_after) == (False, False, True)
    power.watch(1.02)
    power.ran_once("restart", states.RESTART_SECONDS)
    # the reboot cuts the moon half way: what is on the panel then is a whole picture of it
    assert power.moons[-1][1:3] == ("Be right back", "set") and 0.9 < power.moons[-1][3] < 1.05
    shows(power.box.g, core.to565(power.box.scene.picture))
    assert power.box.panel.any()
    power.watch(3.0)
    power.assert_dark_after_the_moon()
    assert len(power.ran) == 1 and not power.box.g.problems


def test_r21_the_reboot_waits_for_the_report_of_the_restart_picture(monkeypatch, unslept):
    power = Power("restart", monkeypatch)
    held = []
    power.box.g.renderer._pusher._on_shown = held.append
    power.watch(1.7)
    assert power.ran == [] and [screen.request.data.kind for screen in held] == ["right-back"]
    power.box.app.on_shown(held[0])
    power.watch(2.0)
    power.ran_once("restart", 1.7)


def test_r21_without_a_report_the_reboot_goes_at_five_seconds(monkeypatch, unslept, caplog):
    power = Power("restart", monkeypatch)
    power.box.g.renderer._pusher._on_shown = lambda screen: None
    power.watch(states.RESTART_LATEST - 0.02)
    assert power.ran == []
    power.watch(5.1)
    power.ran_once("restart", states.RESTART_LATEST)
    assert "not reported on the panel" in caplog.text


@pytest.mark.parametrize("action, at", (("shutdown", states.SHUTDOWN_SECONDS), ("restart", states.RESTART_LATEST)))
def test_r21_a_power_message_that_fails_still_goes_dark_and_the_wait_still_ends(action, at, monkeypatch, unslept,
                                                                              caplog):
    power = Power(action, monkeypatch)
    monkeypatch.setattr(paper_lists.messages, "message", broken)
    power.watch(at + 0.7)
    power.ran_once(action, at)
    assert power.dark is not None and power.dark < 0.1 and power.box.g.light.value == 0
    assert f"Drawing {'ShutDown' if action == 'shutdown' else 'Boot'} failed; the request is dropped" in caplog.text


def refused_then_back(power, action, origin):
    """The message with the light, Settings on the row that asked, and on STOP the screen the menu came from."""
    box = power.box
    title = "Couldn't shut down" if action == "shutdown" else "Couldn't restart"
    assert power.moons[-1][1:3] == (title, "fallen")
    assert not box.g.renderer._asleep and box.g.light.value > 0
    assert box.scene.part.kind == "message" and box.scene.under is power.under
    shows(box.g, core.to565(box.scene.picture))
    box.run(states.REFUSED_SECONDS)
    assert box.app.controller.state == "settings"
    data = box.scene.part._data
    assert data.rows[data.sel].key == (action,) and box.scene.under is power.under
    box.press("stop")
    box.run(0.5)
    assert box.app.controller.state == origin and box.scene.part is power.under
    shows(box.g, core.to565(box.scene.picture))


@pytest.mark.parametrize("when", ("command", 0.8, 3.5), ids=("sudo", "moon setting", "dark"))
@pytest.mark.parametrize("action", POWER)
def test_r22_a_refusal_brings_the_light_back_and_leads_to_the_row_that_asked(action, when, monkeypatch, unslept):
    power = Power(action, monkeypatch, code=1)
    if when == "command":  # the app's own order: a reboot comes while the moon sets, a power-off when it is down
        power.watch((states.RESTART_SECONDS if action == "restart" else states.SHUTDOWN_SECONDS) + 0.5)
        assert len(power.ran) == 1
    else:
        power.watch(when, commands=False)
        assert (power.dark is None) == (when < 2.0)
        power.box.app.inbox.put(("power", False, POWER[action]))
        power.watch(when + 0.5, commands=False)
    refused_then_back(power, action, "paused")
    assert not power.box.g.problems


def test_r22_from_the_dial_a_refusal_leads_back_to_the_dial(monkeypatch, unslept):
    box = box_on_dial(visuals=False)
    box.run(1.0)
    power = Power("shutdown", monkeypatch, code=1, box=box)
    power.watch(states.SHUTDOWN_SECONDS + 0.5)
    refused_then_back(power, "shutdown", "dial")


def flight_band_lines(box, monkeypatch, start):
    """The words the flight that `start` begins puts on its band line."""
    said, real = [], paper.trip.band_line

    def band_line(img, st, text=None):
        said.append(text)
        return real(img, st, text=text)

    monkeypatch.setattr(paper.trip, "band_line", band_line)
    start()
    box.run(0.6)
    assert box.scene.part.kind == "flight"
    shows(box.g, core.to565(box.scene.picture))
    return [text for text in said if text]


@pytest.mark.parametrize("way, words", (("favorite", "Random favorite"), ("row", "Random show"),
                                        ("hold", "Random show")))
def test_r23_the_band_line_of_a_random_flight(way, words, monkeypatch, unslept):
    box = box_on_dial(visuals=False)
    box.app.inbox.put(("favorites", tuple(favorites.FavRow(BAND, iso, "Barton Hall", "saved", 0)
                                          for iso in (FIRST, "1969-03-01"))))  # two, or there is no random favorite
    box.run()

    def start():
        if way == "hold":
            box.hold("play_pause")
        elif way == "row":
            choose_in(box, "random")
        else:
            choose_in(box, "favorites")
            for _ in range(5):
                data = box.scene.part._data
                at = [row.key for row in data.rows].index(("random",))
                if data.sel == at:
                    break
                box.turn("day", 1 if at > data.sel else -1)
                box.run(1.0)
            assert box.scene.part._data.rows[box.scene.part._data.sel].key == ("random",)
            box.press("select")

    assert set(flight_band_lines(box, monkeypatch, start)) == {words}  # drawn again for the landing's stage


def test_r23_two_random_trips_that_differ_only_in_favorite_are_equal():
    assert RandomTrip(G, (1970,), favorite=True) == RandomTrip(G, (1970,))


# --- every state has its paper screen ------------------------------------------------------------------------------


def arrived(rig):
    """What `rig`'s Controller asked of its renderer, asked again of one behind a `Front`, in the same order: each
    request with what reached the renderer for it."""
    front, renderer = recorded()
    sent = []
    for name, value in rig.renderer.calls:
        if name != "stats":
            getattr(front, name)(*(() if value is None else (value,)))
        if name in ("post", "wake") and value is not None:
            sent.append(value)
    reached = [value for name, value in renderer.calls if name in ("post", "wake") and value is not None]
    assert len(sent) == len(reached)
    return list(zip(sent, reached))


def every_request():
    """The whole walk of the paper look, as `arrived` pairs."""
    rigs = []
    walk(True, rigs)
    return [pair for rig in rigs for pair in arrived(rig)]


def message_of(request):
    """The kind of message `request` says, or None."""
    if type(request) in (Static, Boot, ShutDown):
        data = paper_lists.said(request)
        if isinstance(data, Said):
            return data.kind
    return None


def test_r15_every_request_of_every_state_reaches_the_renderer_as_a_screen(monkeypatch):
    entered, posted_in = set(), set()
    enter, post, wake = states.Controller._enter, states.Controller._post, states.Controller._wake

    def seen_enter(ctl, state):
        entered.add(state)
        enter(ctl, state)

    def seen_post(ctl, *args, **kwargs):
        posted_in.add(ctl.state)
        post(ctl, *args, **kwargs)

    def seen_wake(ctl, *args, **kwargs):
        posted_in.add(ctl.state)
        wake(ctl, *args, **kwargs)

    monkeypatch.setattr(states.Controller, "_enter", seen_enter)
    monkeypatch.setattr(states.Controller, "_post", seen_post)
    monkeypatch.setattr(states.Controller, "_wake", seen_wake)
    pairs = every_request()
    requests = [request for request, _ in pairs]

    assert [request for request, screen in pairs if type(screen) is not paper.Screen] == []
    # a state that takes input has a screen, but sleep, which is dark
    assert set(states.Controller.PRESS) - {"sleep"} - posted_in == set()
    assert "sleep" in entered
    assert set(menus.LEVELS) - entered == set()
    said = {message_of(request) for request in requests} - {None, "volume", "info", "code"}
    assert said == set(paper_lists.SAYS)
    assert set(paper.KINDS) - {type(request) for request in requests} == set()


def test_r15_every_screen_of_the_walk_is_drawn_by_the_paper_look(caplog):
    """A `Screen` can still be one the paper look has no picture for: a part that fails leaves today's in its place."""
    drawn = set()
    for request, _ in every_request():
        data = getattr(request, "data", None)
        if data is not None:  # the paper look draws a list or a message from its data alone: once each is enough
            key = (type(request), data, getattr(request, "about", None), request.name)
            if key in drawn:
                continue
            drawn.add(key)
        for under in (G, None):  # over the record, and with nothing under it: a save notice is told apart by that
            stage = on_stage(request, under=under)
            assert not stage.g.problems, request
            assert stage.scene.part is not None and not isinstance(stage.scene.part, paper_lists.PlainPart), request
            assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == [], request


def test_r31_each_request_keeps_todays_name_and_only_the_power_messages_leave_the_tiers():
    today, paper_look = [], []
    walk(False, today)
    pairs = every_request()
    power = 0
    for request, screen in pairs:
        dark = type(request) is ShutDown or message_of(request) == "right-back"
        power += dark
        assert (screen.name, screen.moves_tier, screen.dark_after) == (request.name, not dark, dark), request
        if screen.after is not None:
            assert screen.after.name == paper.AFTER[type(request)]
        paper_look.append(screen.name)
    assert power > 1
    assert set(paper_look) == {request.name for rig in today for name, request in rig.renderer.calls
                               if name in ("post", "wake") and request is not None}


@pytest.mark.parametrize("request_", (ShutDown(), Boot(data=Said("right-back"))), ids=("see-you", "right-back"))
def test_r31_a_power_message_changes_no_tier(request_, monkeypatch):
    stage = on_stage()
    tiers = stage.g.renderer._tiers
    counted = []
    add = tiers.add
    monkeypatch.setattr(tiers, "add", lambda *args: counted.append(args) or add(*args))
    stage.run(0.5)
    assert counted and tiers._kind == "Spin"  # the record under it does say how fast the box is
    del counted[:]
    stage.front.post(request_)
    stage.run(3.0)
    assert stage.scene.part.kind == "message" and not stage.g.problems
    assert counted == [] and tiers._kind == "Spin"


def behaviour(request):
    """What kind of cover `request` is as the minute line sees it, and whether it moves for as long as it is up."""
    if type(request) is anim.Collecting:
        return ("collecting", bool(request.collections)), bool(request.collections)
    kind = message_of(request)
    if kind in (None, "volume", "info", "code"):
        searching = type(request) is ListMenu and any(row.kind == "searching" for row in request.rows)
        return (kind or type(request).__name__, searching), False
    moon = paper_lists._words(paper_lists.said(request))[3]
    return ("message", moon), moon in ("up", "work")


def test_r31_one_line_a_minute_under_a_busy_message_and_none_under_a_still_one(caplog):
    covers = {}
    for request, screen in every_request():
        if screen.message.kind in paper.COVERS:
            covers.setdefault(behaviour(request), request)
    assert {moves for _, moves in covers} == {True, False}
    caplog.set_level(logging.INFO)
    for (what, moves), request in covers.items():
        stage = on_stage(request)
        caplog.clear()
        for _ in range(130):  # seconds: two minutes and a bit, one picture in each
            stage.g.clock.advance(1.0)
            stage.g.renderer.step()
        lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("paper: ")]
        assert len(lines) == (2 if moves else 0), (what, lines)
        assert all(line.startswith(f"paper: {request.name} ") for line in lines), (what, lines)
        assert not stage.g.problems, what


# ---- the docs

UI_DOC = (pathlib.Path(__file__).parents[1] / "docs" / "UI.md").read_text()


def ui_section(title):
    return UI_DOC.split(f"\n## {title}\n", 1)[1].split("\n## ", 1)[0]


def test_r33_the_table_of_requests_in_the_docs_is_the_codes():
    table = ui_section("The paper look").split("| Request | Message |", 1)[1].split("\n\n", 1)[0]
    kinds, after = {}, {}
    for line in table.splitlines()[2:]:  # past the header and its rule
        requests, message, follows = (cell.strip() for cell in line.strip().strip("|").split("|"))
        names = re.findall(r"`(\w+)`", requests)
        if not names or names[0] == "Static":
            continue  # "any other", and `Static`, which is told apart by its `data` and not by its class
        kinds.update({name: message.split(",")[0] for name in names})
        followers = re.findall(r"`(\w+)`", follows)
        if followers:  # "`Ambient` after `Opening`" names both; else the row's own request is followed
            after[followers[1] if len(followers) == 2 else names[0]] = followers[0]
    assert kinds == {cls.__name__: kind for cls, kind in paper.KINDS.items()}
    assert after == {cls.__name__: name for cls, name in paper.AFTER.items()}


def test_r33_the_docs_list_both_menu_orders():
    menu = ui_section("The menus")
    today = re.search(r"\| `menu` \| S10 main menu: ([^|]+?) \|", menu).group(1)
    assert today.split(", ") == [name for name, _ in menus.MAIN]
    paper_order = dict(re.findall(r"^- `(menu|settings)`: (.+)$", menu, re.MULTILINE))
    assert paper_order.keys() == menus.PAPER_MENU.keys()
    for level, rows in menus.PAPER_MENU.items():
        assert paper_order[level].split(", ") == [name for name, _ in rows], level


def test_r33_the_docs_record_the_decisions():
    for number in (53, 58, 59, 60, 61):
        assert f"\n- **GZ-D-{number:03d}.** " in UI_DOC, number
    assert "GZ-D-053, GZ-D-058 to GZ-D-061" in (
        pathlib.Path(__file__).parents[1] / "agents" / "IMPLEMENTATION.md").read_text()


# --- menu edges: the two looks side by side --------------------------------------------------------------------------


SHOW_DAY = datetime.date(2026, 3, 5)  # the shows of the rig's first date are those of this day


def twin(origin, paper, rows=(ROW_HERE, ROW_KG), **kw):
    """A rig with favorites, two bands and a show of today, so that every list has something to choose."""
    kw.setdefault("today", SHOW_DAY)
    rig = fav_rig(origin, rows, extra={"paper": paper, "rng": random.Random(7)}, **kw)
    rig.ctl.installed, rig.ctl.chosen = ("GratefulDead", "Phish"), ("GratefulDead",)
    return rig


def seen(rig):
    """What a step left behind. The menu and Settings are one here, as they differ by the places of their rows."""
    state = "menu" if rig.ctl.state == "settings" else rig.ctl.state
    at, held = None, None
    if state in menus.LEVELS and state not in ("menu", "info", "update", "switching", "power"):
        at = rig.ctl.menus.at(state)
        held = None if state == "volume" else [(r.text, r.value, r.kind) for r in rig.ctl._level_rows(state)]
    elif state == "tapes":
        at = rig.ctl._tapes.sel
    last = rig.last
    return (state, rig.commands(), at, held, type(last).__name__, getattr(last, "name", None), rig.ctl.play_state,
            rig.ctl.visuals, rig.ctl.tour, rig.ctl.volume)


def run_steps(rig, steps):
    """`steps` on a rig that has the menu closed: a row is named by its action, so each look finds its own place."""
    rig.press("month")
    trace = []
    for kind, *what in steps:
        if kind == "row":
            if rig.ctl.state == "menu" and menus.parent(what[0], rig.ctl._paper) == "settings":
                choose(rig, "settings")
            choose(rig, what[0])
        elif kind == "press":
            rig.press(*what)
        elif kind == "turn":
            for _ in range(abs(what[0])):
                rig.turn("day", direction=1 if what[0] > 0 else -1)
        elif kind == "after":
            rig.after(*what)
        else:
            what[0](rig.ctl)
        trace.append(seen(rig))
    return trace


OK, UP, DOWN, END = ("press", "select"), ("turn", -1), ("turn", 1), ("turn", 30)


def rooms_found(ctl):
    ctl.on_rooms(ctl._search, ("Den", "Office"), True)


FLOWS = {
    "this day": [("row", "thisday"), END, UP, OK],
    "a favorite": [("row", "favorites"), DOWN, UP, OK],
    "random favorite": [("row", "favorites"), ("turn", -30), OK],
    "remove, no then yes": [("row", "favorites"), ("turn", -30), DOWN, OK, OK, OK, DOWN, OK],
    "artist": [("row", "artist"), END, UP, UP, OK],
    "speaker": [("row", "speaker"), ("call", rooms_found), DOWN, OK, ("call", lambda c: c.on_switched(True, "Den", "")),
                ("after", states.SWITCHED_SECONDS)],
    "speaker kept": [("row", "speaker"), ("call", rooms_found), END, UP, OK, ("press", "select"),
                     ("call", rooms_found), DOWN, OK, ("call", lambda c: c.on_switched(False, "", "")),
                     ("after", states.SWITCH_FAILED_SECONDS), ("press", "month")],
    "tapes": [("row", "tapes"), DOWN, OK],
    "tapes back": [("row", "tapes"), END, OK],
    "volume": [("row", "volume"), ("turn", -3), END, UP, OK, ("row", "volume"), DOWN, ("press", "stop")],
    "wifi": [("row", "wifi"), DOWN, OK, ("call", lambda c: c.on_wifi("setup", "Box", MATRIX, "menu")),
             ("press", "stop"), ("call", lambda c: c.on_wifi("left"))],
    "restart": [("row", "restart"), DOWN, OK, ("after", states.RESTART_LATEST)],
    "shut down": [("row", "shutdown"), DOWN, OK, ("after", states.SHUTDOWN_SECONDS)],
    "restart refused": [("row", "restart"), DOWN, OK, ("call", lambda c: c.on_power(False, "reboot")),
                        ("after", states.REFUSED_SECONDS), ("press", "stop")],
    "update": [("row", "update"), OK, ("call", lambda c: c.on_update("Up to date", True)), OK, ("press", "stop")],
    "info": [("row", "info"), ("press", "play_pause"), ("press", "stop")],
}


@pytest.mark.parametrize("origin", ORIGINS)
@pytest.mark.parametrize("flow", list(FLOWS))
def test_r5_the_same_knobs_do_the_same_in_both_looks(origin, flow):
    assert run_steps(twin(origin, True), FLOWS[flow]) == run_steps(twin(origin, False), FLOWS[flow])


@pytest.mark.parametrize("origin", ORIGINS)
def test_r5_back_closes_the_menu_as_in_todays_look(origin):
    took = []
    for paper in (False, True):
        rig = twin(origin, paper)
        rig.press("month")
        choose(rig, "back")
        took.append((rig.ctl.state, rig.commands()))
    assert took[0] == took[1] == (origin, [])


@pytest.mark.parametrize("action", [a for a in ROWS if a != "favorites"])
def test_r5_without_favorites_every_row_still_runs_its_own_action(action):
    """A missing row moves every place after it."""
    took = []
    for paper in (False, True):
        rig = twin("playing", paper, rows=None)
        trace = run_steps(rig, [("row", action)])
        took.append((rig.ctl.state.replace("settings", "menu"), trace[0][1]))
    assert took[0] == took[1]


# --- menu edges: the way out from every depth ------------------------------------------------------------------------


def on_remove_row(rig):
    open_row(rig, "favorites")
    rig.ctl.menus.sel["favorites"] = [r.text for r in rig.ctl._level_rows("favorites")].index("REMOVE THIS SHOW")
    rig.press("select")


# a list or a question by name -> how it is opened, the level above it, the row it was opened from, has a Back row
DEPTHS = {
    "artist": (lambda rig: open_row(rig, "artist"), "menu", "Artist", True),
    "speaker": (lambda rig: open_row(rig, "speaker"), "menu", "Speaker", True),
    "thisday": (lambda rig: open_row(rig, "thisday"), "menu", "This day", True),
    "favorites": (lambda rig: open_row(rig, "favorites"), "menu", "Favorites", True),
    "tapes": (lambda rig: open_row(rig, "tapes"), "menu", "Tapes", True),
    "volume": (lambda rig: open_row(rig, "volume"), "menu", "Volume", False),
    "confirm": (on_remove_row, "favorites", "REMOVE THIS SHOW", False),
}


def back_row(rig):
    for _ in range(12):
        rig.turn("day")
    rig.press("select")


@pytest.mark.parametrize("origin", ORIGINS)
@pytest.mark.parametrize("name", list(DEPTHS))
def test_r6_month_stop_back_and_idle_from_every_depth(origin, name):
    opened, above, row, has_back = DEPTHS[name]
    ways = {"month": lambda rig: rig.press("month"), "stop": lambda rig: rig.press("stop"),
            "idle": lambda rig: rig.after(states.MENU_IDLE)}
    if has_back:
        ways["back"] = back_row
    for way, go in ways.items():
        rig = twin(origin, True)
        opened(rig)
        assert rig.ctl.state == name, way
        go(rig)
        # Tapes is its own list, so Stop and the idle time go up one level there; so does the idle time of Volume
        up = way in ("month", "back") or (name == "tapes") or (name, way) == ("volume", "idle")
        if up:
            assert (rig.ctl.state, row_under_cursor(rig)) == (above, row), way
            rig.press("stop")
        assert rig.ctl.state == origin, way


# --- menu edges: a question asked by a hold --------------------------------------------------------------------------


@pytest.mark.parametrize("origin", ["dial", "playing", "paused"])
def test_r6_a_question_asked_by_a_hold_leads_back_to_its_screen(origin):
    ways = {"cancel": lambda rig: rig.press("select"), "month": lambda rig: rig.press("month"),
            "stop": lambda rig: rig.press("stop"), "idle": lambda rig: rig.after(states.MENU_IDLE),
            "yes": lambda rig: (rig.turn("day"), rig.press("select"))}
    for way, go in ways.items():
        rig = twin(origin, True, rows=(ROW_HERE,))
        rig.hold("year")
        assert (rig.ctl.state, rig.last.data.level) == ("confirm", "confirm"), way
        rig.commands()
        go(rig)
        removed = [("fav_remove", "GratefulDead", ROW_HERE.iso)] if way == "yes" else []
        # the save of the place, which a playing box does every few seconds, is not the question's
        assert (rig.ctl.state, [c for c in rig.commands() if c != ("save",)]) == (origin, removed), way
        assert not isinstance(rig.last, Static), way  # the screen itself, and no list on the way


def test_r6_a_show_that_ends_under_a_question_asked_by_a_hold_is_not_shown_as_playing():
    rig = twin("playing", True, rows=(ROW_HERE,))
    rig.hold("year")
    rig.ctl.on_ended()
    rig.press("month")
    assert (rig.ctl.state, rig.ctl.play_state) == ("paused", "ended")


# --- menu edges: idle, the music and a track that ends ----------------------------------------------------------------


@pytest.mark.parametrize("paper", [False, True])
def test_r7_no_idle_time_runs_while_the_box_works(paper):
    """Update, a change of speaker or band, a power step and the Wi-Fi setup are waited out, however long."""
    steps = {"update": [("row", "update")],
             "update done": [("row", "update"), ("call", lambda c: c.on_update("Up to date", True))],
             "switching": [("row", "speaker"), ("call", rooms_found), DOWN, OK],
             "switching band": [("row", "artist"), END, UP, OK],
             "power": [("row", "shutdown"), DOWN, OK],
             "setup": [("row", "wifi"), DOWN, OK]}
    for name, flow in steps.items():
        rig = twin("playing", paper)
        run_steps(rig, flow)
        state = rig.ctl.state
        assert state == {"update done": "update", "switching band": "switching"}.get(name, name)
        rig.after(4 * states.INFO_SHOWN)
        assert rig.ctl.state == state, name


OPENERS = {**LEVELS, "info": lambda rig: open_row(rig, "info")}


@pytest.mark.parametrize("tour", [False, True])
@pytest.mark.parametrize("name", [n for n in OPENERS if n != "tapes"])
def test_r7_a_track_or_the_show_that_ends_under_a_level_leaves_it_open(name, tour):
    rig = twin("playing", True, tour=tour)
    OPENERS[name](rig)
    rig.commands()
    posts = len(rig.renderer.requests())
    rig.ctl.on_track(1)
    rig.ctl.on_position(1.0, 200.0, rig.clock(), 1)
    rig.after(1.0)
    assert (rig.ctl.state, rig.ctl.track, len(rig.renderer.requests())) == (name, 1, posts)
    rig.ctl.on_ended()
    assert rig.ctl.state == name
    commands = rig.commands()
    if tour:
        assert [c[0] for c in commands] == ["play"]  # the next show loads and the level stays
    else:
        assert (commands, rig.ctl.play_state) == ([], "ended")
    rig.press("stop")
    if name == "info":  # any control closes it, to Settings
        rig.press("stop")
    assert rig.ctl.state == ("playing" if tour and rig.ctl.loading is None else "paused")


@pytest.mark.parametrize("control", ["play_pause", "ffwd", "rewind"])
def test_r7_tapes_and_info_give_the_music_controls_nothing(control):
    for name in ("tapes", "info"):
        took = []
        for paper in (False, True):
            rig = twin("playing", paper)
            OPENERS[name](rig)
            rig.commands()
            took.append((music(rig, control), rig.ctl.play_state))
        assert took[0] == took[1] == (([], []), "play"), name


@pytest.mark.parametrize("name", [n for n in OPENERS if n not in ("tapes", "info")])
def test_r7_with_no_show_the_music_controls_do_nothing_on_a_level(name):
    rig = twin("dial", True)
    OPENERS[name](rig)
    rig.commands()
    for control in ("play_pause", "ffwd", "rewind"):
        assert music(rig, control) == ([], []), control
        assert rig.ctl.state == name


# --- menu edges: the ends of the lists and rows that are muted -------------------------------------------------------


@pytest.mark.parametrize("name", list(LEVELS))
def test_r4_both_ends_of_every_level_stop_the_knob(name):
    """One end and the other, with a fast knob; nothing is posted past an end."""
    rig = twin("playing", True)
    LEVELS[name](rig)
    ends = []
    for direction in (-1, 1):
        for _ in range(20):
            rig.turn("day", direction=direction, steps=3)
        rig.commands()
        posts, shown = len(rig.renderer.requests()), seen(rig)
        rig.turn("day", direction=direction, steps=3)
        assert (len(rig.renderer.requests()), seen(rig)) == (posts, shown), direction
        ends.append(rig.ctl.volume if name == "volume" else rig.last.data.sel)
    last = 100 if name == "volume" else len(rig.last.data.rows) - 1
    assert ends == [0, last]


def test_r4_favorites_with_nothing_to_list_is_only_back():
    rig = twin("dial", True, rows=())
    rig.go_to(EMPTY_ISO)
    open_row(rig, "favorites")
    assert [r.name for r in rig.last.data.rows] == ["Back"]
    rig.turn("day")
    rig.turn("day", direction=-1)
    rig.press("select")
    assert (rig.ctl.state, row_under_cursor(rig)) == ("menu", "Favorites")


@pytest.mark.parametrize("row", ["Tapes", "This day"])
def test_r4_a_row_that_becomes_muted_under_the_cursor_does_nothing_and_is_left_by_the_knob(row):
    today = [SHOW_DAY]
    rig = twin("playing", True, today=lambda: today[0])
    rig.press("month")
    at = TOP.index(row)
    for _ in range(at):
        rig.turn("day")
    assert (rig.ctl.menus.at("menu"), row_under_cursor(rig)) == (at, row)
    if row == "Tapes":
        rig.ctl.tape = dataclasses.replace(rig.ctl.tape, foreign=True)  # a tour went on to a band not chosen
    else:
        today[0] = datetime.date(2026, 12, 23)  # midnight: a day without a show
    assert rig.ctl._level_rows("menu")[at].kind == "muted"
    rig.commands()
    rig.press("select")
    assert (rig.ctl.state, rig.commands()) == ("menu", [])
    for direction, to in ((1, at + 1), (-1, at - 1)):
        rig.ctl.menus.sel["menu"] = at
        rig.turn("day", direction=direction)
        assert (rig.ctl.menus.at("menu"), rig.last.data.sel) == (to, to)


# --- the Speaker list: a room is told from the box's own rows by its place --------------------------------------------


def speaker_list(speaker="This box"):
    """The Speaker list on a box that plays on `speaker`, the search for rooms still running."""
    rig = on_origin("playing")
    rig.ctl.speaker = speaker
    open_row(rig, "speaker")
    return rig


def found(rig, *rooms, done=False):
    rig.ctl.on_rooms(rig.ctl._search, rooms, done)


def lit(rig):
    """The key of the highlighted row."""
    data = rig.last.data
    return data.rows[data.sel].key


@pytest.mark.parametrize("key, before, after", [
    (("room", "THIS BOX", 1), ("THIS BOX",), ("THIS BOX", "Office")),
    (("room", "Den", 2), ("Den", "Den"), ("Den", "Den", "Office")),
    (("back",), (), ("BACK",)),
])
def test_r10_rooms_that_arrive_leave_the_highlight_on_its_row_whatever_the_rooms_are_called(key, before, after):
    rig = speaker_list()
    found(rig, *before)
    turn_to(rig, [row.key for row in rig.last.data.rows].index(key))
    found(rig, *after)
    assert lit(rig) == key
    found(rig, *after, done=True)
    assert lit(rig) == key


@pytest.mark.parametrize("speaker, room, key, target", [
    ("This box", "THIS BOX", ("room", "THIS BOX", 1), "THIS BOX"),
    ("Den", "THIS BOX", ("room", "THIS BOX", 1), "THIS BOX"),
    ("This box", "SEARCH AGAIN", ("room", "SEARCH AGAIN", 1), "SEARCH AGAIN"),
    ("THIS BOX", "THIS BOX", ("box",), ""),
])
def test_r10_select_takes_the_row_at_its_place_whatever_the_rooms_are_called(speaker, room, key, target):
    rig = speaker_list(speaker)
    found(rig, room)
    turn_to(rig, [row.key for row in rig.last.data.rows].index(key))
    rig.commands()
    rig.press("select")
    assert rig.ctl.state == "switching"
    assert [c[:2] for c in rig.commands()] == [("switch", target)]
    assert lit(rig) == key and rig.last.data.rows[rig.last.data.sel].name == "Looking..."


def test_r10_the_room_in_use_closes_the_list_and_the_own_search_again_searches():
    rig = speaker_list("BACK")
    found(rig, "BACK", done=True)
    turn_to(rig, 1)
    rig.press("select")
    assert rig.ctl.state == "playing"
    rig = speaker_list()
    found(rig, "SEARCH AGAIN", done=True)
    turn_to(rig, 2)
    rig.commands()
    rig.press("select")
    assert [c[0] for c in rig.commands()] == ["discover"] and rig.ctl.state == "speaker"


@pytest.mark.parametrize("speaker", ["Back", "Looking", "This box", "Den"])
def test_r10_the_speaker_list_opens_on_no_row_of_the_boxs_own_for_a_room_of_that_name(speaker):
    """No room is found yet: the highlight is at the top, and not on a row that shares the room's name."""
    assert lit(speaker_list(speaker)) == ("box",)


# --- long lists ------------------------------------------------------------------------------------------------------


class Band:
    """The part of one list, given each request and drawn 30 times a second, with no renderer around it."""

    def __init__(self, request):
        self.now = 1000.0
        self.part = paper_lists.ListPart(paper_lists.home(), SimpleNamespace(kind="list", request=request))

    def post(self, request):
        self.part.post(SimpleNamespace(kind="list", request=request))

    def picture(self):
        self.now += 1 / 30
        image = self.part.picture(self.now)
        assert image.shape == (128, 160, 3) and image.std() > 0
        return self.part.at

    def settle(self):
        """Where the highlight was at each picture until it lay still."""
        seen = [self.picture()]
        while not self.part.still:
            assert len(seen) < 60
            seen.append(self.picture())
        return seen


def many_artists():
    rig = on_origin("playing")
    rig.ctl.installed, rig.ctl.chosen = CODES, ("GratefulDead",)
    open_row(rig, "artist")
    return rig


def favorites_rig(rows):
    """The Favorites list from the Dial on a date with no show: no row for a show of its own."""
    rig = fav_rig("dial", rows=rows, extra={"paper": True})
    rig.go_to(EMPTY_ISO)
    open_row(rig, "favorites")
    return rig


def many_favorites():
    return favorites_rig(tuple(kept(f"19{60 + i}-05-08", "Barton Hall, Ithaca, NY") for i in range(40)))


def many_tapes():
    rig = on_origin("playing")
    ids = tuple(f"gd1977.{i}.sbd" for i in range(60))
    rig.ctl.tapes_of, rig.ctl.tape_rows = lambda iso: ids, lambda iso: ((showdata.SBD, 4.0, 3),) * 60
    open_row(rig, "tapes")
    return rig


# name -> (the list, its rows)
LONG = {"26 artists": (many_artists, 28), "40 favorites": (many_favorites, 42), "60 tapes": (many_tapes, 61)}


@pytest.mark.parametrize("name", LONG)
def test_r12_clicks_past_both_ends_one_by_one_and_at_once_end_on_the_controllers_row(name):
    make, rows = LONG[name]
    rig = make()
    turn_to(rig, 0)
    assert len(rig.last.data.rows) == rows
    band, seen = Band(rig.last), [0.0]
    for click in range(1, rows + 4):
        rig.turn("day")
        assert rig.last.data.sel == min(click, rows - 1)
        band.post(rig.last)
        seen.append(band.picture())
        assert seen[-1] <= rig.last.data.sel
    end = rig.last.data.sel
    seen += band.settle()
    assert seen == sorted(seen) and seen[-1] == end
    assert end == rows - 1
    for click in range(rows + 3):  # all of them before the next picture
        rig.turn("day", direction=-1)
        band.post(rig.last)
    home = rig.last.data.sel
    assert home == 0
    back = band.settle()
    assert home < back[0] < end  # it rolls there and does not jump
    assert back == sorted(back, reverse=True) and back[-1] == home


def test_r12_forty_turns_in_one_round_put_the_last_row_on_the_panel():
    rig = many_tapes()
    stage = on_stage(rig.last)
    for _ in range(40):
        rig.turn("day")
        stage.front.post(rig.last, knob=True)
    stage.run(1.0)
    assert rig.last.data.sel == stage.scene.part.at == 40
    shows(stage.g, the_apps_own(rig.last.data))
    assert not stage.g.problems


def test_r12_a_date_of_one_tape_has_no_list_to_open_and_its_list_would_draw():
    rig = on_origin("playing")
    rig.ctl.tapes_of = lambda iso: ("gd1977.1.sbd",)
    open_row(rig, "tapes")
    assert rig.ctl.state == "menu"
    data = menus.tapes_data(("gd1977.1.sbd",), None, 0, 0)
    assert [row.name for row in data.rows][1:] == ["Back"]
    band = Band(Static("Tapes", lambda: None, data=data))
    band.picture()
    band.post(Static("Tapes", lambda: None, data=dataclasses.replace(data, sel=1)))
    assert band.settle()[-1] == 1.0


# --- lists that change while they are open, and lists with nothing in them --------------------------------------------


def test_r10_venues_read_while_this_day_is_open_leave_the_highlight_where_it_is():
    rig = on_origin("playing", today=SHOW_DAY)
    rig.ctl.lookup, rig.ctl.facts_known = lambda iso, shownum: ("GratefulDead", ""), lambda iso: False
    days = tuple((f"{year}-03-05", 1, "GratefulDead") for year in range(1966, 1972))
    open_row(rig, "thisday")
    rig.ctl._this_day = days  # enough shows that the highlight is not on Back
    stage = on_stage(turn_to(rig, 3))
    part = stage.scene.part
    unread = the_apps_own(rig.last.data)
    rig.ctl.lookup = lambda iso, shownum: ("GratefulDead", "Fillmore West, San Francisco, CA")
    rig.ctl.on_facts(MENU_TWO)
    assert [row.venue for row in rig.last.data.rows[:-1]] == ["Fillmore West, San Francisco, CA"] * len(days)
    stage.front.post(rig.last, knob=True)
    stage.g.renderer.step()
    assert stage.scene.part is part and part.at == 3.0 and part.still
    shows(stage.g, the_apps_own(rig.last.data))
    assert (the_apps_own(rig.last.data) != unread).any()


def test_r10_rooms_that_arrive_while_the_knob_turns_keep_the_row_and_the_roll_goes_on():
    rig = speaker_list()
    band = Band(rig.last)
    turn_to(rig, len(rig.last.data.rows) - 1)  # Back, under Looking
    band.post(rig.last)
    left = rig.last.data.sel - band.picture()
    assert left > 0
    for rooms in (("Den",), ("Den", "Office", "Attic")):
        found(rig, *rooms)
        band.post(rig.last)
        sel = rig.last.data.sel
        assert lit(rig) == ("back",) and sel == len(rooms) + 2
        now_left = sel - band.picture()
        assert 0 <= now_left < left  # the rows moved under it, and it goes on from the same place among them
        left = now_left
    rig.turn("day", direction=-1)
    band.post(rig.last)
    found(rig, "Den", "Office", "Attic", done=True)  # Looking gives way to Search again, the row it turned to
    band.post(rig.last)
    assert band.settle()[-1] == rig.last.data.sel and lit(rig) != ("looking",)


SHOWS = tuple(kept(f"19{70 + i}-05-08", "Barton Hall, Ithaca, NY", "saving" if i == 2 else "saved", 40 if i == 2 else 0)
              for i in range(4))
NEWER = kept("1989-07-04", "Rich Stadium, Orchard Park, NY")
DONE = tuple(f._replace(state="saved", pct=0) for f in SHOWS)


@pytest.mark.parametrize("new, on", [
    (DONE, SHOWS[2]),  # its copy finishes
    ((NEWER, *SHOWS), SHOWS[2]),  # one is added above it
    (SHOWS[1:], SHOWS[2]),  # one above it goes
    (SHOWS[:2] + SHOWS[3:], SHOWS[3]),  # it goes: the one that moves into its place
    (SHOWS[:2], None),  # it goes with all after it: Back
    ((), None),
])
def test_r10_favorites_that_change_while_the_list_is_open_keep_the_row_or_its_neighbour(new, on):
    rig = favorites_rig(SHOWS)
    turn_to(rig, [row.key for row in rig.last.data.rows].index(("fav", SHOWS[2].band, SHOWS[2].iso)))
    band = Band(rig.last)
    band.picture()
    rig.clock.advance(states.LIST_EVERY)
    rig.ctl.on_favorites(new)
    assert lit(rig) == (("back",) if on is None else ("fav", on.band, on.iso))
    band.post(rig.last)
    seen = band.settle()
    assert seen[-1] == rig.last.data.sel
    assert all(0 <= at <= len(rig.last.data.rows) - 1 for at in seen)
    if on == SHOWS[2]:
        assert seen == [float(rig.last.data.sel)]  # the same entry: nothing is seen to move
    if not new:
        assert [row.name for row in rig.last.data.rows] == ["Back"]
        rig.press("select")
        assert rig.ctl.state == "menu"


def test_r11_a_this_day_whose_shows_are_gone_is_only_back_and_can_be_left():
    rig = on_origin("playing", today=SHOW_DAY)
    open_row(rig, "thisday")
    rig.ctl._this_day = ()
    rig.ctl.on_facts(MENU_TWO)
    assert [row.name for row in rig.last.data.rows] == ["Back"]
    Band(rig.last).picture()
    posts = len(rig.renderer.requests())
    rig.turn("day")
    rig.turn("day", direction=-1)
    assert len(rig.renderer.requests()) == posts
    rig.press("select")
    assert (rig.ctl.state, row_under_cursor(rig)) == ("menu", "This day")


def test_r11_a_speaker_list_with_no_sonos_says_so_and_can_be_left():
    rig = speaker_list()
    found(rig, done=True)
    assert [row.name for row in rig.last.data.rows] == ["This box", "No Sonos found", "Search again", "Back"]
    Band(rig.last).picture()
    rig.turn("day")
    assert lit(rig) == ("search",)  # the row that only says so is stepped over
    rig.turn("day")
    rig.press("select")
    assert (rig.ctl.state, row_under_cursor(rig)) == ("menu", "Speaker")


# --- memory ----------------------------------------------------------------------------------------------------------


def held():
    """How many of the app's own objects are alive, by their class."""
    gc.collect()
    return collections.Counter(type(o).__name__ for o in gc.get_objects()
                               if str(type(o).__module__).startswith("timemachine.ui"))


def allocated():
    """The bytes that lines of `timemachine/ui` hold, of what was allocated since tracing began."""
    gc.collect()
    ours = tracemalloc.Filter(True, str(ROOT / "timemachine" / "ui" / "*"))
    return sum(stat.size for stat in tracemalloc.take_snapshot().filter_traces([ours]).statistics("filename"))


def test_r32_500_openings_of_menus_over_a_screen_leave_nothing_more_behind():
    day = on_origin("playing", today=SHOW_DAY)
    open_row(day, "thisday")
    lists_ = [at_level("menu").last, many_artists().last, day.last, favorites_at(1, KEPT)]
    desk, screen = Desk(), Spin(G)
    desk.post(screen)
    desk.picture()

    def open_and_close(times):
        for i in range(times):
            message = paper.Message("list", lists_[i % len(lists_)], "list", desk.now, "")
            desk.scene.put(message)
            desk.scene.take(message)
            desk.picture()
            assert desk.scene.part.kind == "list"
            desk.post(screen)
            assert desk.scene.under is None

    tracemalloc.start()  # before the first openings, so that what they fill and later replace is counted on both sides
    try:
        open_and_close(len(lists_) * 2)
        before, size = held(), allocated()
        open_and_close(100)  # tracing is slow, so the bytes are measured over the first of them only
        grown = allocated() - size
    finally:
        tracemalloc.stop()
    open_and_close(400)
    after = held()
    assert before["Night"] > 0
    assert after == before, (after - before, before - after)
    # a list or a dict of pictures is no object of the app's; one picture an opening, as the panel takes it, is 4 MB
    assert grown < 100 * (160 * 128 * 2) // 4, grown


# --- long and unreadable names, on the finished picture ------------------------------------------------------------

CHECK = load_file(ROOT / "tools" / "papermoon" / "check.py", "paper_check")  # the design's own check of a picture
ROOM32, SSID32 = "Upstairs Front Bedroom and Study", "Blue House Guest Network 5G Barn"
WILD = "Karl Densons Tiny Universe"  # what the box makes of the collection's name
UNWRITABLE = ("Гостиная", "リビングルーム", "🎸🔥", "שלום", "\x00\x07\r\n\x1b", "     ", "")


def first_look(part_class, data):
    """What draws the first picture of a cover of `data`, on a part and a night of its own."""
    request = Static("Menu", lambda: None, data=data)

    def draw():
        kind = "message" if part_class is paper_lists.MessagePart else "list"
        part = part_class(paper_lists.home(), SimpleNamespace(kind=kind, request=request))
        if kind == "message":
            part.picture(0.0)
            return part.picture(10.0)  # a moon that falls or sets lies still by now
        return part.picture(0.0)

    return draw


def written(draw, rows=False):
    """The lines of text in the finished picture, none of which may be off the panel, faint or on another. With
    `rows` a list's lines are not judged where they fade out, as it goes on there."""
    _, drawn = CHECK.look_at(draw)
    lines = [line for line in drawn if line[2][1] > 8 and line[2][3] < 116] if rows else drawn
    for i, (text, _, box, contrast, ink) in enumerate(lines):
        assert contrast >= 4.5 and box[0] >= 0 and box[1] >= 0 and box[2] <= 160 and box[3] <= 128, (text, box)
        for other, _, b, _, mask in lines[i + 1:]:
            meet = min(box[2], b[2]) > max(box[0], b[0]) and min(box[3], b[3]) > max(box[1], b[1])
            # a name over two lines is one name: its tails may reach the line below
            assert not (meet and CHECK._meet(ink, mask)) or text + other in "".join(line[0] for line in lines), (
                text, other)
    return [line[0] for line in drawn]


def whole(lines, *wanted):
    """Every word of `wanted` stands in `lines`, in this order and unbroken, and no line was cut."""
    words = iter(" ".join(lines).split())
    assert not [line for line in lines if "…" in line], lines
    for word in " ".join(wanted).split():
        assert word in words, (word, lines)


NAMED = {"switching": WILD, "didnt-load": "Sep 28 1977", "no-speaker": ROOM32, "speaker-changed": ROOM32,
         "speaker-kept": ROOM32, "update": "Restarting", "update-ok": "Up to date", "update-failed": "Update failed",
         "setup-by-hand": "Blue House Guest Network", "setup-joining": SSID32, "setup-joined": SSID32, "setup-failed": SSID32,
         "setup-refused": "Unplug the network cable first", "fav-added": "Copying an audience tape for offline."}


def test_r30_every_message_is_drawn_whole_with_the_longest_names():
    for kind in paper_lists.SAYS:
        said = Said(kind, (NAMED[kind],) if kind in NAMED else ())
        title, small, keys, _ = paper_lists._words(said)
        lines = written(first_look(paper_lists.MessagePart, said))
        wanted = " ".join([title, small, *(part for key in keys for part in key if part)])
        assert " ".join(lines).split() == wanted.split(), (kind, lines)
        whole(lines, NAMED.get(kind, ""))


def test_r30_volume_info_the_code_and_collecting_say_the_specs_words():
    for level, foot in ((0, "Muted. Turn a knob."), (100, "Turn a knob. SELECT when done.")):
        assert written(first_look(paper_lists.VolumePart, Said("volume", (level,)))) == ["Volume", str(level), foot]
    for values in (("...",) * 4, ("Not connected", "192.168.100.200", "unknown", "02:00:00:00:00:01")):
        lines = written(first_look(paper_lists.InfoPart, Said("info", values)))
        assert lines == [t for pair in zip(("Wi-Fi", "Address", "Version", "Hardware"), values) for t in pair]
    matrix = tuple(tuple(row) for row in joining(SSIDS[1]))
    for foot in (BY_PHONE, BY_STOP):
        assert written(first_look(paper_lists.CodePart, Said("code", (matrix, foot)))) == [foot]
    bands = ("KarlDensonsTinyUniverse",)
    for count, shown in ((None, "0"), (0, "0"), (1, "1"), (1234567, "1,234,567")):
        request = SimpleNamespace(collections=bands, order=(), done=0, count=count)
        part = lambda: paper_lists.CollectingPart(None, SimpleNamespace(request=request)).picture(0.0)
        whole(written(part), "Collecting shows", "First time only", shown, WILD)


def menu_rows(level, **facts):
    facts = dict(dict(band="Grateful Dead", speaker="Living Room + Kitchen", count=9, iso="1977-09-28",
                      visuals=True, today=(12, 23), today_count=6, tour=True, jack=True, level=100,
                      favorites=12), **facts)
    band, speaker, count, iso, visuals = (facts.pop(k) for k in ("band", "speaker", "count", "iso", "visuals"))
    rows = menus.paper_rows(level, band, speaker, count, iso, visuals, **facts)
    return menus.menu_data(level, [menus.row_view(row) for row in rows], 0, True)


def every_list():
    """(list, row, words) for every second line of the table of texts, with the words it must show."""
    out = []
    for level, facts, lines in (
            ("menu", {}, ("Surprise me", "Dec 23: 6 shows", "12 shows", "Grateful Dead", "9 for Sep 28 1977",
                          "Living Room + Kitchen", "Headphone jack: 100", "On: play the next show",
                          "Wi-Fi, update, power", "Back to the music")),
            ("menu", dict(count=1, today_count=1, favorites=1, tour=False, jack=False),
             (None, "Dec 23: 1 show", "1 show", None, "Only one for this date", None, "Set in the Sonos app",
              "Off: stop at the end")),
            ("menu", dict(count=0, today_count=0, favorites=0, band="2 bands"),
             (None, "No shows on Dec 23", "Hold YEAR to save a show", "2 bands", "No show on this date")),
            ("menu", dict(foreign=True, count=999, favorites=1234567),
             (None, None, "1234567 shows", None, "Not for this favorite")),
            ("settings", {}, ("Full-screen art: on", "Set up a network", "Address and version",
                              "Get the latest version", "Back in about a minute", "Turn off safely", "")),
            ("settings", dict(visuals=False), ("Full-screen art: off",))):
        data = menu_rows(level, **facts)
        out += [(data, i, (data.rows[i].name, line)) for i, line in enumerate(lines) if line is not None]
    items = menus.favorites_items(("GratefulDead", "1977-05-08"), SAVED, {})
    data = menus.favorites_data(items, SAVED, None, 0, {})
    out += [(data, i, words) for i, words in enumerate((
        ("Random favorite", f"One of your {len(SAVED)}"), ("Remove this show", "5/8/1977  Grateful Dead"),
        ("Grateful Dead", "5/8/1977  Barton Hall, Ithaca"), ("Phish", "12/31/1995  On the road"),
        ("Phish", "11/17/1997  Waiting to save"), ("Phish", "4/2/1998  Saving 40%"),
        ("Phish", "4/3/1998  Waiting to save"), ("Grateful Dead", "5/8/1972  Card is full"),
        ("Grateful Dead", "6/1/1971  Streams only"), ("Back",)))]
    unsaved = menus.favorites_items(("Phish", "2003-07-09"), (ROW_HERE,), {})
    out.append((menus.favorites_data(unsaved, (ROW_HERE,), None, 0, {}), 0, ("Save this show", "7/9/2003  Phish")))
    ids = ("gd77.sbd.hicks.4982", "gd77.aud.wise.12", "gd77.mtx.seamons.9")
    data = menus.tapes_data(ids, (("sbd", 5.0, 1234567), ("aud", None, 0), ("matrix", 0.5, 1)), 0, 0)
    out += [(data, 0, ("Soundboard", "1,234,567 reviews")), (data, 1, ("Audience", "Not rated  aud.wise.12")),
            (data, 2, ("Matrix", "1 review")), (data, 3, ("Back", "Keep the current tape"))]
    codes = ("KarlDensonsTinyUniverse", "KingGizzardAndTheLizardWizard")
    data = menus.bands_data(codes, (1, 1234), "1977-09-28", 0, {})
    out += [(data, 0, (WILD, "1 tape")), (data, 1, ("King Gizzard", "1234 tapes"))]
    out.append((menus.thisday_data((("1977-09-28", 0, codes[0]),), ("",), (False,), 0, {}), 0, (WILD, "1977  ...")))
    data = menus.artist_data(codes, codes, 0, {})
    out += [(data, 0, ("All bands",)), (data, 2, ("King Gizzard",)), (data, 3, ("Back",))]
    data = menus.speaker_data((ROOM32,), False, ROOM32, 0)
    out += [(data, 0, ("This box", "Headphone jack")), (data, 1, (ROOM32,)), (data, 2, ("Search again",))]
    out.append((menus.speaker_data((), True, "This box", 0), 1, ("Looking...",)))
    out.append((menus.speaker_data((), False, "This box", 0), 1, ("No Sonos found",)))
    for what, question, note, yes in (
            ("restart", "Restart?", "Back in about a minute.", "Restart"),
            ("shutdown", "Shut down?", "The music will stop.", "Shut down"),
            ("wifi", "Set up Wi-Fi?", "The music stops while you do.", "Set up"),
            ("remove", "Remove it?", "Deletes the copy on this box.", "Remove")):
        data = menus.confirm_data(what, 0)
        out += [(data, 0, (question, note, "Cancel")), (data, 1, (question, note, yes))]
    return out


def test_r30_every_row_of_every_list_is_drawn_whole_and_says_the_specs_words():
    for data, at, words in every_list():
        lines = written(first_look(paper_lists.ListPart, dataclasses.replace(data, sel=at)), rows=True)
        for text in words:
            # a second line is one line with exactly these words; a name may take two
            assert text in lines or " ".join(text.split()) in " ".join(" ".join(lines).split()) or not text, (
                text, lines)


def shown(draw):
    """The lines of a picture as the panel writes them: without the letters the fonts lack."""
    return [paper_lists.letters.plain(line[0]) for line in CHECK.look_at(draw)[1]]


@pytest.mark.parametrize("name", UNWRITABLE, ids=("cyrillic", "japanese", "emoji", "right to left", "controls",
                                                   "spaces", "empty"))
def test_r30_a_name_the_fonts_cannot_write_leaves_no_line_empty(name):
    for kind, stood_in in (("no-speaker", "Speaker"), ("speaker-changed", "Speaker"), ("setup-joined", "Your network")):
        assert stood_in in shown(first_look(paper_lists.MessagePart, Said(kind, (name,)))), kind
    assert shown(first_look(paper_lists.InfoPart, Said("info", (name, "a", "b", "c"))))[1] == "Your network"
    assert paper_lists._item("speaker", menus.speaker_data((name,), False, "This box", 0).rows[1])[0] == "Speaker"
    assert paper_lists._item("menu", menu_rows("menu", speaker=name).rows[5])[1] == "Speaker"


@pytest.mark.parametrize("name, seen", (
    ("Кухня Kitchen", "Kitchen"),
    ("Кухня " + "W" * 40, "WWWW"),
    ("Žluťoučký Café Ñandú", "Zlutoucký Café Ñandú"),
    ("Den\x00\x07\r\nTwo", "Den Two"),
    ("Den‮Two", "DenTwo"),
    ("Al", "Al"),
), ids=("mixed", "mixed with one long word", "accents", "controls", "override mark", "two letters"))
def test_r30_what_can_be_written_of_a_name_is_on_the_panel(name, seen):
    data = menus.speaker_data((name,), False, "This box", 1)
    for draw in (first_look(paper_lists.ListPart, data), first_look(paper_lists.MessagePart, Said("no-speaker", (name,)))):
        assert seen in " ".join(shown(draw))


@pytest.mark.parametrize("name", ("Аквариум", "🎸"), ids=("cyrillic", "emoji"))
def test_r30_a_band_the_fonts_cannot_write_is_its_code_on_the_artist_row(name):
    rig = on_origin("playing")
    rig.ctl.installed, rig.ctl.chosen = ("GratefulDead", "Phish"), ("Phish",)
    rig.ctl.bands = {"Phish": {"name": name}}
    rig.press("month")
    assert paper_lists._item("menu", rig.last.data.rows[3])[:2] == ("Artist", "Phish")


def test_r30_a_blank_band_name_is_its_code_only_where_the_name_stands():
    bands = {"Phish": {"name": "  "}}
    items = menus.favorites_items(("Phish", "1997-11-17"), (), bands)
    assert paper_lists._item("favorites", menus.favorites_data(items, (), None, 0, bands).rows[0])[1] == \
        "11/17/1997  Phish"
    day = menus.thisday_data((("1997-11-17", 0, "Phish"),), ("",), (False,), 0, bands)
    assert paper_lists._item("thisday", day.rows[0])[:2] == ("Phish", "1997  ...")


@pytest.mark.parametrize("venue", ("   ", ", , ,", "日本武道館", "🎸"), ids=("spaces", "commas", "japanese", "emoji"))
def test_r30_a_venue_that_says_nothing_reads_as_an_empty_one_and_no_word_is_halved(venue):
    def second(venue):
        data = menus.thisday_data((("1977-09-28", 0, "Phish"),), (venue,), (True,), 0, {})
        return paper_lists._item("thisday", data.rows[0])[1]

    assert second(venue) == second("")


def second_line(venue):
    """The lines of a day of one show at `venue`, as they are on the panel."""
    day = menus.thisday_data((("1977-09-28", 0, "Phish"),), (venue,), (True,), 0, {})
    lines = written(first_look(paper_lists.ListPart, day), rows=True)
    assert lines[0] == "Phish", lines
    return lines


@pytest.mark.parametrize("venue, line", (
    ("The Grand Old Municipal Auditorium and Convention Hall, North Little Rock, AR", "1977  North Little Rock, AR"),
    ("Municipal Auditorium, Llanfairpwllgwyngyllgogerychwyrndrobwll", "1977  Municipal Auditorium"),
), ids=("the hall gives way to the town", "the last part gives way to the hall"))
def test_r30_a_long_venue_gives_up_whole_parts_and_keeps_the_town(venue, line):
    assert second_line(venue)[1] == line


@pytest.mark.parametrize("venue", (
    "The Grand Old Municipal Auditorium and Convention Hall",
    "Municipal Auditorium and Convention Hall, Llanfairpwllgwyngyllgogerychwyrndrobwll",
), ids=("a hall and no town", "a long hall before a long part"))
def test_r30_a_hall_too_long_by_itself_ends_at_a_word(venue):
    cut_at_a_word(second_line(venue), "1977  " + venue.split(",")[0])


def test_r30_a_venue_of_one_word_too_long_is_cut_by_the_letter():
    line = second_line("W" * 60)[1]
    assert line.startswith("1977  W") and line.endswith("w…"), line


def test_r30_a_show_of_the_day_without_a_venue_says_so_whole():
    for venue in ("", "   "):
        day = menus.thisday_data((("1977-09-28", 0, "Phish"),), (venue,), (True,), 0, {})
        assert "1977  Venue not known" in shown(first_look(paper_lists.ListPart, day))


def cut_at_a_word(lines, name):
    """One line ends with the mark of a cut, and what is before it is the first words of `name`, not all of them."""
    [cut] = [line for line in lines if line.endswith("…")]
    kept, words = cut[:-1].split(), name.split()
    assert 0 < len(kept) < len(words) and kept == words[:len(kept)], (cut, name)


def test_r30_the_longest_names_end_at_a_word_on_the_menu_and_info_and_are_whole_elsewhere():
    menu = dataclasses.replace(menu_rows("menu", speaker=ROOM32), sel=5)
    cut_at_a_word(shown(first_look(paper_lists.ListPart, menu)), ROOM32)
    cut_at_a_word(shown(first_look(paper_lists.InfoPart, Said("info", (SSID32, "a", "b", "c")))), SSID32)

    rooms = menus.speaker_data((ROOM32,), False, ROOM32, 1)
    whole(written(first_look(paper_lists.ListPart, rooms), rows=True), ROOM32)
    for kind, name in (("speaker-changed", ROOM32), ("no-speaker", ROOM32), ("setup-joined", SSID32)):
        whole(written(first_look(paper_lists.MessagePart, Said(kind, (name,)))), name)


def test_r30_the_name_of_the_boxs_own_network_is_whole_where_it_is_to_be_joined():
    for digit in "0123456789ABCDEF":  # the last four of the Wi-Fi address, the widest of which is not obvious
        name = hotspot_ssid("02:00:00:00:" + digit * 2 + ":" + digit * 2)
        assert name == "TimeMachine-" + digit * 4
        whole(written(first_look(paper_lists.MessagePart, Said("setup-by-hand", (name,)))), name)


# --- the ways back -------------------------------------------------------------------------------------------------


def send(desk, *requests):
    """The requests of one round, as `Front` queues them: only the last is taken, and one picture is drawn."""
    posted_screens = []
    front = paper.Front(SimpleNamespace(post=lambda screen, knob=False: posted_screens.append(screen)),
                        desk.scene.builder, lambda: desk.now, lambda iso: "", datetime.date.today, lambda: True)
    front.scene = desk.scene
    for request in requests:
        front.post(request)
    desk.now += 0.05
    desk.scene.take(posted_screens[-1].message)
    desk.scene.draw()


def all_covers():
    """One request of every cover, the last being a list that is shown in today's picture where `break_plain` is on."""
    return [a_list("One", "Back"),
            a_list("No", "Yes", level="confirm", title="Restart", small="Now?"),
            told("no-wifi"),
            Static("Volume", lambda: None, data=Said("volume", (50,))),
            Static("Info", lambda: None, data=Said("info", INFO)),
            code_request(joining(SSIDS[0])),
            drawing("Plain", "Back", level="artists")]


def break_plain(monkeypatch):
    break_rows(monkeypatch, lambda items, at: items[0][0] == "Plain")


SCREENS = ("dial", "playing", "paused", "flight", "landing", "rose", "nothing")


def a_screen(name):
    """A scene alone on the screen `name`, with the requests that come back to its show and go to another one."""
    desk = playing_desk()
    if name == "dial":
        send(desk, posted())
        return desk, posted(), Spin(G)
    if name in ("playing", "paused"):
        state = "play" if name == "playing" else "pause"
        send(desk, Spin(G, state))
        return desk, Spin(G, state), Spin(FAR)
    if name in ("flight", "landing"):
        send(desk, Travel(asked(FAR), 1977))
        if name == "landing":
            send(desk, Landing(FAR))
        return desk, Spin(FAR), Spin(G)
    if name == "rose":
        rose_of(desk)
        return desk, Ambient(G), Ambient(FAR)
    return desk, Spin(G), Spin(G)


@pytest.mark.parametrize("back", ("the same show", "another show"))
@pytest.mark.parametrize("name", SCREENS)
def test_r24_every_screen_through_every_cover_and_back(name, back, unslept, monkeypatch):
    break_plain(monkeypatch)
    desk, same_show, other = a_screen(name)
    kept, cancelled = desk.scene.part, []
    if kept is not None:
        real = kept.cancel
        kept.cancel = lambda: (cancelled.append(True), real())
    covers = all_covers()
    first = SCREENS.index(name)  # so that each cover is once the one that is left
    for request in covers[first:] + covers[:first]:
        send(desk, request)  # one over the other
        assert desk.scene.part.covers and desk.scene.under is kept and not cancelled
    request = same_show if back == "the same show" else other
    send(desk, request)
    part = desk.scene.part
    assert desk.scene.under is None and not part.covers and desk.scene.picture.any()
    if back == "the same show" and kept is not None:
        assert part is kept and not cancelled
        if name in ("flight", "landing"):
            assert part.landed is not None  # the sound came under the cover: it lands from there
    else:
        assert part is not kept
        # the Dial is left by its own way, which has nothing to cancel
        assert kept is None or name == "dial" or cancelled
        assert part.kind == ("art" if isinstance(request, Ambient) else "playing")
        assert desk.scene.show == request.show


@pytest.mark.parametrize("end", ("no sound", "collecting", "a knob", "another date"))
def test_r24_a_flight_that_fails_or_is_called_off_under_a_cover(end):
    desk = playing_desk()
    send(desk, Travel(asked(FAR), 1977))
    send(desk, Landing(FAR))  # the stage of the landing is asked for
    flight = desk.scene.part
    job = flight._job
    send(desk, a_list("One", "Back"))
    assert desk.scene.under is flight and not job.cancelled
    if end == "no sound":
        send(desk, told("didnt-load", "Aug 16 1981"))
        assert desk.scene.under is None and desk.scene.part.kind == "message"
    elif end == "collecting":
        send(desk, anim.Collecting(CODES, 0, None))
        assert desk.scene.under is None and desk.scene.part.kind == "collecting"
    elif end == "a knob":
        send(desk, posted())
        assert desk.scene.part.kind == "dial"
        assert desk.scene.part.dialer.now["st"].v.date == posted().show.date
    else:
        send(desk, Travel(asked(G), 1981))
        assert desk.scene.part.kind == "flight" and desk.scene.part is not flight
    assert job.cancelled and desk.scene.under is None


def test_r24_a_rose_that_failed_under_a_cover_leaves_playing(monkeypatch):
    monkeypatch.setattr(paper, "_bloom", broken)
    desk = playing_desk()
    send(desk, Ambient(G))
    part = desk.scene.part
    send(desk, a_list("One", "Back"))
    desk.scene.builder.step()
    send(desk, Ambient(G))
    assert desk.scene.part is part and part.rose is None and desk.scene.rose_failed and not part.moving
    same(desk.scene.picture, part.under.picture(desk.now))


def whole_screen(stage):
    """The panel holds the scene's own picture, and it is not black."""
    assert stage.g.panel.picture.any() and not stage.g.problems
    shows(stage.g, core.to565(stage.scene.picture))


@pytest.mark.parametrize("rounds", ("a round each", "one round"))
@pytest.mark.parametrize("cover", range(8))
def test_r25_sleep_and_wake_with_each_cover_on(cover, rounds, monkeypatch):
    break_plain(monkeypatch)
    request = (all_covers() + [anim.Collecting(CODES, 5, 100)])[cover]  # the last has no screen to keep
    step = (lambda stage: stage.run(1.0)) if rounds == "a round each" else (lambda stage: None)
    for woken_with in (None, Spin(G)):
        stage = on_stage(request)
        asleep = stage.scene.part.kind
        stage.front.sleep()
        step(stage)
        stage.front.wake(woken_with)
        stage.run(1.0)
        part = stage.scene.part
        assert stage.g.panel.picture.any()
        if woken_with is not None:
            assert part.kind == "playing" and stage.scene.under is None
            shows(stage.g, core.to565(stage.scene.picture))
        else:
            assert part.covers and part.kind == asleep
            # with no round between them the light never went off, and the cover is let be as it was
            assert (stage.scene.under is None) == (rounds == "a round each" or cover == 7)
            fresh = on_stage(None)  # the same request, over the same screen, on for as long
            fresh.front.post(request)
            fresh.run(1.0 if rounds == "a round each" else 1.2)
            np.testing.assert_array_equal(stage.g.panel.picture, fresh.g.panel.picture)
        stage.front.post(Spin(G))  # and on from there: the show, whole
        stage.run(1.0)
        assert stage.scene.part.kind == "playing" and stage.scene.under is None
        assert stage.g.panel.picture.any()
        shows(stage.g, core.to565(stage.scene.picture))


def test_r25_a_drop_leaves_nothing_under_and_the_next_screen_whole():
    desk = playing_desk()
    send(desk, Spin(G))
    send(desk, a_list("One", "Back"))
    desk.scene.drop()
    assert desk.scene.part is None and desk.scene.under is None
    desk.scene.take(None)  # an `after` with nothing on
    desk.scene.draw()
    assert desk.scene.part.kind == "playing" and desk.scene.part.night.v.date == G.date and desk.scene.picture.any()

    send(desk, a_list("One", "Back"))
    desk.scene.drop()
    send(desk, told("no-wifi"))  # a cover with no screen before it wears a night all the same
    assert desk.scene.under is None and desk.scene.picture.any()
    send(desk, Spin(FAR))
    assert desk.scene.part.night.v.date == FAR.date and desk.scene.picture.any()


def standing(desk):
    """What is on and under it, and of which show."""
    scene = desk.scene
    return (scene.part.kind, scene.under and scene.under.kind, scene.show and scene.show.date)


@pytest.mark.parametrize("first", ("a list", "a message", "the Dial", "a flight", "another show"))
def test_r25_a_post_in_the_same_round_as_another(first, unslept):
    posts = {"a list": a_list("One", "Back"), "a message": told("no-wifi"), "the Dial": posted(),
             "a flight": Travel(asked(FAR), 1977), "another show": Spin(FAR)}
    for second in (a_list("Two", "Back"), Spin(G), posted()):
        got = []
        for together in (True, False):
            desk = playing_desk()
            send(desk, Spin(G))
            if together:
                send(desk, posts[first], second)
            else:
                send(desk, posts[first])
                send(desk, second)
            assert desk.scene.picture.any()
            got.append(standing(desk))
        assert got[0] == got[1], (first, second)


def turned(box, inputs, each_drawn):
    """The inputs while the clock stands, each drawn or all in one round, and then what is on."""
    for kind, control, direction in inputs:
        give(box.app, kind, control, **({"direction": direction, "steps": 1} if kind == "turn" else {}))
        box.app.tick()
        if each_drawn:
            box.g.renderer.step()
    box.run(1.5)
    ctl, part = box.app.controller, box.scene.part
    if ctl.state == "menu":
        drawn_on, meant = part._data.sel, ctl.menus.at("menu")
    elif ctl.state == "playing":
        assert part.kind == "playing", part.kind
        drawn_on, meant = part.night.v.date, ctl._view(box.g.clock()).date
    else:
        assert ctl.state == "dial" and part.kind == "dial", (ctl.state, part.kind)
        date = ctl.model.date
        drawn_on, meant = part.dialer.now["st"].v.date, (date.month, date.day, date.year)
    assert drawn_on == meant and not box.g.problems
    shows(box.g, core.to565(box.scene.picture))
    return ctl.state, meant


MENU_BUTTON, KNOB, BACK = ("press", "month", 0), ("turn", "day", 1), ("turn", "day", -1)


@pytest.mark.parametrize("opened, inputs, ends", [
    (False, (MENU_BUTTON, KNOB, KNOB), "menu"),
    (False, (KNOB, MENU_BUTTON), "menu"),
    (False, (KNOB, MENU_BUTTON, KNOB, MENU_BUTTON, KNOB), "dial"),
    (True, (KNOB, MENU_BUTTON), "where it was"),
    (True, (MENU_BUTTON, KNOB), "dial"),
    (True, (KNOB, KNOB, MENU_BUTTON, KNOB, BACK, BACK), "dial"),
    (True, (MENU_BUTTON, MENU_BUTTON, KNOB), "menu"),
], ids=("open turn turn", "turn open", "turn open turn close turn", "turn close", "close turn", "turn close turns",
        "close open turn"))
@pytest.mark.parametrize("screen", ("dial", "playing"))
def test_r27_turns_in_the_round_of_an_opening_or_closing_are_not_lost(screen, opened, inputs, ends, unslept):
    got = []
    for each_drawn in (True, False):
        box = box_on_dial(visuals=False) if screen == "dial" else landed_box(visuals=False)
        if opened:
            menu_over(box, 1.0)
        got.append(turned(box, inputs, each_drawn))
    assert got[0] == got[1] and got[0][0] == (screen if ends == "where it was" else ends)


@pytest.mark.parametrize("level", ("artists", "tapes", "favorites", "confirm"))
def test_r28_a_failure_in_the_middle_of_a_roll_of_any_list(level, monkeypatch, caplog):
    over = {"title": "Restart", "small": "Now?"} if level == "confirm" else {}
    rows = ("One", "Two", "Three", "Back")
    stage = on_stage(drawing(*rows, level=level, **over))
    under = stage.scene.under
    break_rows(monkeypatch, lambda items, at: at != int(at))
    rolled = drawing(*rows, sel=2, level=level, **over)
    stage.front.post(rolled, knob=True)
    stage.run(1.0)
    assert failures(caplog) == [FAILED.format(level)] and stage.scene.under is under
    shows(stage.g, today(rolled))
    other = drawing("Five", "Back", level="menu")
    stage.front.post(other)
    stage.run(1.0)
    assert isinstance(stage.scene.part, paper_lists.ListPart) and stage.scene.under is under
    whole_screen(stage)
    stage.front.post(Spin(G))
    stage.run(0.5)
    assert stage.scene.part is under
    whole_screen(stage)


@pytest.mark.parametrize("name", ("playing", "dial", "rose"))
def test_r28_a_screen_that_fails_as_it_comes_back_is_fresh_the_next_time(name, caplog):
    again = {"playing": Spin(G), "dial": posted(), "rose": Ambient(G)}[name]
    stage = Paper()
    stage.front.post(again)
    stage.run(0.5)
    stage.front.post(a_list("One", "Back"))
    stage.run(0.5)
    before = stage.g.panel.picture.copy()
    stage.scene.under.picture = broken
    stage.front.post(again)
    stage.run(0.5)
    assert stage.g.problems and len([r for r in caplog.records if r.levelno >= logging.ERROR]) == 1
    assert stage.scene.part is None and stage.scene.under is None
    assert np.array_equal(stage.g.panel.picture, before)
    del stage.g.problems[:]
    stage.front.post(again)
    stage.run(1.0)
    assert stage.scene.part.kind == {"playing": "playing", "dial": "dial", "rose": "art"}[name]
    whole_screen(stage)


def test_r28_a_screen_that_fails_to_take_the_post_lets_its_job_go(monkeypatch):
    desk = playing_desk()
    send(desk, Spin(G))
    send(desk, Spin(dataclasses.replace(G, venue="Elsewhere")))  # a new stage is asked for and not yet made
    kept = desk.scene.part
    job = kept._wanted[0]
    send(desk, a_list("One", "Back"))
    desk.now += paper.STAGE_LATE
    monkeypatch.setattr(paper, "_on_stage", broken)  # late, it is made on the way back, and that fails
    with pytest.raises(RuntimeError):
        send(desk, Spin(G))
    assert desk.scene.part is None and desk.scene.under is None and job.cancelled


def test_r22_a_refusal_after_the_sleep_dropped_the_screen_gets_a_fresh_one(monkeypatch, unslept):
    power = Power("shutdown", monkeypatch, code=1)
    box = power.box
    power.watch(3.5, commands=False)
    assert power.dark is not None
    box.front.sleep()
    box.run(0.5)
    box.app.inbox.put(("power", False, "poweroff"))
    box.run(0.5)
    assert box.scene.part.kind == "message" and box.scene.under is None and box.g.light.value > 0
    shows(box.g, core.to565(box.scene.picture))
    box.run(states.REFUSED_SECONDS)
    box.press("stop")
    box.run(1.0)
    assert box.app.controller.state == "paused" and box.scene.part.kind == "playing"
    assert box.scene.part is not power.under and box.scene.under is None and box.panel.any()
    assert box.scene.part.night.v.date == power.under.night.v.date and box.scene.part.state != "play"
    shows(box.g, core.to565(box.scene.picture))
    assert not box.g.problems
