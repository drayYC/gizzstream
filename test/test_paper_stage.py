"""Tests of the paper look's stage: what reaches the screen's requests, and what draws them.

A test is named `test_r<n>_...`. No thread is started and no clock is read: the app tests drive `App._do_play`,
`execute` and `tick` by hand on the made-up clock.
"""
import dataclasses
import datetime
import types

import pytest

from timemachine.ui import screens, states
from timemachine.ui.anim import Dial, RandomTrip, Static, Travel
from timemachine.ui.screens import ShowView

from .test_ui_app import make_app, open_dial, select
from .test_ui_menus import TH_HOME, sp_go, sp_open, sp_world, th_press
from .ui_fakes import AppClock, MenuRig, RecordingRenderer

# --- R18: `kind` and `saved` --------------------------------------------------------------------------------------

BAND = "GratefulDead"
FIRST, NEXT = "1969-03-05", "1969-03-12"  # the first two dates of the snapshot `make_app` installs
CARD_URL = "http://archive.invalid/track1.mp3"


class FakeTape:
    """A tape as `_load_show` reads it. `kind` None is a tape class that names no kind of its own."""

    def __init__(self, iso, identifier="gd.test", kind=None, card=False):
        self.artist, self.date, self.identifier = BAND, iso, identifier
        self.saved = {CARD_URL} if card else None
        if kind is not None:
            self.kind = kind

    def tracks(self):
        return [types.SimpleNamespace(title="Song", files=[{"url": CARD_URL}])]

    def venue(self):
        return "The Hall"

    def stream_only(self):
        return False


class FakeJack:
    """The player adapter of the jack. `started` is what `play` returns: False is a sound that comes late."""

    is_sonos = False

    def __init__(self, started=True):
        self.started = started
        self.player = types.SimpleNamespace(tape=None, room_name="")

    def insert_tape(self, tape):
        self.player.tape = tape

    def play(self):
        return self.started


class FakeFavorites:
    """Every show is a favorite whose copy is the given tape; `on_card` says whether the jack reads it from there."""

    def __init__(self, tape, on_card):
        self.tape, self.on_card = tape, on_card
        self.store = types.SimpleNamespace(find=self.find)
        self.removed = False

    def find(self, band, iso):
        return None if self.removed else types.SimpleNamespace(copied=self.tape.identifier, key=(band, iso))

    def attach(self, post):
        pass

    def tape_to_play(self, entry, from_list):
        return self.tape, False

    def set_source(self, tape, entry, room_address=None, down=False):
        tape.saved = {CARD_URL} if entry is not None and self.on_card else None

    def held(self, keys):
        pass

    def remove(self, band, iso):
        self.removed = True

    def rows(self):
        return ()


def stage_app(tapes, jack=None, **over):
    """An App on the Dial whose archive has `tapes` and whose player is the fake jack."""
    app = make_app(RecordingRenderer(), AppClock(), **over)
    # the snapshot names its band as the tapes do, or a tour finds no next show
    app._snap = dataclasses.replace(app._snap, artists={d: (BAND,) for d in app._snap.dates})
    open_dial(app)
    dates = {}
    for tape in tapes:
        dates.setdefault(tape.date, []).append(tape)
    app._archive = types.SimpleNamespace(tape_dates=dates)
    app._adapter = jack or FakeJack()
    return app


def run_plays(app):
    """What ui-app asked of ui-player: run the plays, then let ui-app take the answers."""
    app.tick()
    while not app.work.empty():
        command = app.work.get_nowait()
        if command[0] == "play":
            app.execute(command)
    app.tick()


def load(app, iso=FIRST):
    app.controller.model.set_date(datetime.date.fromisoformat(iso))
    select(app)
    run_plays(app)
    assert app.controller.state == "playing"


def facts(app):
    """(kind, saved) as the controller keeps them and as it hands them to the screen."""
    c = app.controller
    view = c._view(app.clock())
    assert (view.kind, view.saved) == (c.tape.kind, c.tape.saved)
    return view.kind, view.saved


@pytest.mark.parametrize("identifier, own, want", [
    ("gd.test", "aud", "aud"),  # the tape's own goes before what its name says
    ("gd69-03-05.sbd.test", None, "sbd"),
    ("gd69-03-05.test", None, "unknown"),
])
@pytest.mark.parametrize("card", [False, True])
def test_r18_a_show_from_the_archive_or_the_card_brings_its_kind_and_its_source(identifier, own, want, card):
    app = stage_app([FakeTape(FIRST, identifier, own, card)])
    load(app)
    assert facts(app) == (want, card)


@pytest.mark.parametrize("card", [False, True])
def test_r18_a_show_whose_sound_starts_late_brings_both(card):
    app = stage_app([FakeTape(FIRST, kind="fm", card=card)], FakeJack(started=False))
    app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    select(app)
    run_plays(app)
    assert app.controller.tape is None
    app._settle()
    app.tick()
    assert facts(app) == ("fm", card)


@pytest.mark.parametrize("row, want", [(0, ("sbd", False)), (1, ("aud", True))])
def test_r18_a_picked_tape_brings_its_own(row, want):
    app = stage_app([FakeTape(FIRST, "one", "sbd"), FakeTape(FIRST, "two", "aud", card=True)])
    app.execute(("play", FIRST, 0, 0, row))
    shown = [m for m in (app.inbox.get_nowait() for _ in range(app.inbox.qsize())) if m[0] == "playing"]
    assert [(m[1].kind, m[1].saved) for m in shown] == [want]


@pytest.mark.parametrize("on_card", [False, True])
def test_r18_a_favorite_is_saved_only_when_it_is_read_from_the_card_and_stays_so_when_removed(on_card):
    tape = FakeTape(FIRST, kind="matrix")
    app = stage_app([tape], favorites=FakeFavorites(tape, on_card))
    load(app)
    assert facts(app) == ("matrix", on_card)
    app.execute(("fav_remove", BAND, FIRST))  # the copy is still being read
    app.tick()
    assert facts(app) == ("matrix", on_card)


def test_r18_the_next_show_of_a_tour_and_a_random_show_bring_their_own():
    app = stage_app([FakeTape(FIRST, kind="sbd", card=True), FakeTape(NEXT, kind="aud")])
    load(app)
    app.controller.tour = True
    app.controller.on_ended()
    run_plays(app)
    assert app.controller.tape.date.isoformat() == NEXT and facts(app) == ("aud", False)
    app.controller._start_travel(FIRST, 0, app.clock(), years=(1969, 1977))
    trip = app.renderer.requests()[-1]
    assert isinstance(trip, RandomTrip) and (trip.show.kind, trip.show.saved) == ("", False)
    run_plays(app)
    assert facts(app) == ("sbd", True)


def test_r18_the_dial_and_the_flight_know_neither():
    rig = MenuRig().dial()
    rig.go_to(FIRST)
    rig.press("select")
    posted = [r for r in rig.renderer.requests() if isinstance(r, (Dial, Travel))]
    assert {type(r) for r in posted} == {Dial, Travel}
    assert all((r.show.kind, r.show.saved) == ("", False) for r in posted)


def test_r18_an_unknown_show_is_empty_and_the_favorite_stays_the_last_field():
    view = ShowView(BAND, (3, 5, 1969))
    tape = states.Tape(BAND, datetime.date(1969, 3, 5))
    assert (view.kind, view.saved, tape.kind, tape.saved) == ("", False, "", False)
    assert [f.name for f in dataclasses.fields(ShowView)][-6:] == ["year_text", "kind", "saved", "mtx", "bands", "fav"]
    assert [f.name for f in dataclasses.fields(states.Tape)][-3:] == ["savable", "kind", "saved"]
    assert dataclasses.replace(view, kind="sbd", saved=True) == view  # today's look posts nothing for them


def switch_world(tmp_path, monkeypatch, **kw):
    """A playing show of kind "aud" on the jack, S16 open, its tape's copy whole for a room to read."""
    monkeypatch.setitem(TH_HOME, "path", tmp_path)
    w = sp_world(tmp_path, monkeypatch, play=("play", 1, 42.0), **kw)
    w.app.controller.tape = dataclasses.replace(w.app.controller.tape, kind="aud")
    w.source.box = {"track1": "http://box.invalid/track1"}
    sp_open(w)
    return w


def test_r18_a_switch_says_whether_the_new_output_reads_the_card(tmp_path, monkeypatch):
    w = switch_world(tmp_path, monkeypatch)
    assert facts(w.app) == ("aud", False)
    sp_go(w, "Kitchen")  # a room given `box` reads the card
    assert facts(w.app) == ("aud", True)
    w.app.clock.advance(10.0)
    w.app.tick()
    th_press(w.app, "month")
    sp_open(w)
    sp_go(w, "THIS BOX")
    assert facts(w.app) == ("aud", False)


def test_r18_a_refused_switch_changes_neither(tmp_path, monkeypatch):
    w = switch_world(tmp_path, monkeypatch, insert_error=RuntimeError("no queue"))
    w.app.controller.tape = dataclasses.replace(w.app.controller.tape, saved=True)
    sp_go(w, "Kitchen")
    assert facts(w.app) == ("aud", True)


@pytest.mark.parametrize("ok, saved, want", [(True, True, True), (True, None, False), (False, True, False)])
def test_r18_a_switch_report_that_finds_its_screen_left_still_takes_the_source(ok, saved, want):
    rig = MenuRig().start_show()
    assert rig.ctl.state == "playing"
    rig.ctl.on_switched(ok, "Kitchen", "", saved=saved)
    assert rig.ctl.state == "playing" and rig.ctl.tape.saved is want and rig.ctl.tape.room == ""


# --- R19, R1: what the save notice says ----------------------------------------------------------------------------


def saved_notice(hint):
    """A rig on Playing where Year was held and the app answered `hint`; (rig, the request posted for it)."""
    rig = MenuRig().start_show()
    rig.hold("year")
    rig.ctl.on_fav_saved(BAND, FIRST, hint)
    return rig, rig.last


@pytest.mark.parametrize("hint, about", [*states.SAVED_HINTS.items(), ("failed", "failed"), ("other", "")])
def test_r19_the_save_notice_says_what_it_is_about(hint, about):
    rig, request = saved_notice(hint)
    assert rig.ctl.state == "notice" and isinstance(request, Static) and request.about == about
    assert request == Static(request.name, request.draw)  # `about` takes no part in comparing requests


def test_r19_a_notice_that_is_not_about_a_save_says_nothing():
    rig = MenuRig().dial()
    rig.ctl.show_notice("SPEAKER", "No speaker", None, 2.0)
    assert rig.ctl.state == "notice" and rig.last.about is None


def test_r1_todays_look_draws_the_save_notice_as_before():
    rig, request = saved_notice("copy")
    want = screens.notice("Favorites", "Favorite added", states.SAVED_HINTS["copy"],
                          states.theme.band(BAND, rig.ctl.bands)[1])
    assert request.draw().tobytes() == want.tobytes()
