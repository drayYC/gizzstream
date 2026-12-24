"""Tests of the paper look's stage: what reaches the screen's requests, and what draws them.

A test is named `test_r<n>_...`. The clock is made up and the app tests drive `App._do_play`, `execute` and `tick`
by hand. A thread is started only where the threads themselves are what is tested.
"""
import dataclasses
import datetime
import logging
import pathlib
import subprocess
import sys
import threading
import types

import numpy as np
import pytest
from PIL import Image

from timemachine.ui import anim, paper, prebuild, push, screens, states
from timemachine.ui import render as render_mod
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Ambient, Closing, Dial, Landing, Opening, RandomTrip, Spin, Static, Travel
from timemachine.ui.papermoon import core
from timemachine.ui.screens import ShowView

from .test_paper_engine import (BAR_TEXT, Packed, Stepped, dithered, levels, noise, panel_takes_nothing, plain, shows,
                                under_bar)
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


# --- a request's own hold bar --------------------------------------------------------------------------------------

OWN_ROWS = 24


def painted(under, frac):
    """`under` with the stand-in's bar over it: its rows are one value that tells the fill."""
    out = np.array(under, ">u2")
    out[:OWN_ROWS] = 0x1200 + int(159 * frac)
    return out


class Barred(Packed):
    """The stand-in for a paper screen: finished frames, and a hold bar of its own that is 24 rows high.

    `length` None runs for ever through `pictures`; `broken` counts the frames drawn before one raises.
    """

    bar_rows = OWN_ROWS

    def __init__(self, *pictures, length=1, after=None, broken=None):
        super().__init__(*pictures)
        self.name, self.length, self.after, self.broken = "Barred", length, after, broken
        self.calls, self.drawn = [], 0

    def start(self, shared):
        request = self

        class Run:
            rate, length = 20.0, request.length

            def frame(self, i):
                if request.drawn == request.broken:
                    raise OSError("no frame")
                request.drawn += 1
                request.buffer[...] = request.pictures[i % len(request.pictures)]
                return anim.Frame(None, packed=request.buffer)

        return Run()

    def hold_bar(self, blend, text, frac):
        self.calls.append((blend, text, frac))
        return painted(self.buffer if blend is None else dithered(blend), frac)


@pytest.fixture(params=(render_mod.Renderer, push.PaperRenderer), ids=lambda cls: cls.__name__)
def stepped(request):
    return Stepped(request.param, 90)


def boxes_of(stepped):
    """The boxes (x, y, w, h) that are composed from here on: on the panel, or on the canvas of the paper look."""
    target, seen = stepped.renderer._display, []
    real = target.push

    def spy(data, x, y, w, h):
        seen.append((x, y, w, h))
        return real(data, x, y, w, h)

    target.push = spy
    return seen


def bar_up(stepped, request):
    stepped.renderer.post(request)
    stepped.run(0.01)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(1.0)


def test_r21_a_still_picture_gets_the_requests_bar_and_is_not_drawn_again(stepped):
    request = Barred(noise(1))
    bar_up(stepped, request)
    shows(stepped, painted(noise(1), 1.0))
    fracs = [frac for _, _, frac in request.calls]
    assert fracs[0] == 0.0 and fracs[-1] == 1.0 and fracs == sorted(fracs) and len(fracs) > 3
    assert all(blend is None and text == BAR_TEXT for blend, text, _ in request.calls) and request.drawn == 1
    composed = boxes_of(stepped)
    stepped.renderer.release()
    stepped.run(0.1)
    shows(stepped, noise(1))
    assert composed == [(0, 0, 160, OWN_ROWS)] and not stepped.problems


def test_r21_the_bar_fills_in_the_same_time(stepped):
    request = Barred(noise(1))
    stepped.renderer.post(request)
    stepped.run(0.01)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(0.4)
    assert request.calls[-1][2] < 1.0
    stepped.run(0.1)
    assert request.calls[-1][2] == 1.0


def test_r21_a_running_picture_keeps_the_bar_and_release_leaves_none_of_it(stepped):
    request = Barred(noise(1), noise(2), length=None)
    bar_up(stepped, request)
    shows(stepped, painted(request.buffer, 1.0))
    stepped.renderer.release()
    stepped.run(0.2)
    shows(stepped, request.buffer)
    assert not stepped.problems


def test_r21_a_new_post_ends_the_bar(stepped):
    old = Barred(noise(1))
    bar_up(stepped, old)
    stepped.renderer.post(Barred(noise(2)))
    stepped.run(0.5)
    shows(stepped, noise(2))
    stepped.renderer.post(Packed(noise(3)))  # and the next bar, of a request without its own, is 17 rows again
    stepped.run(0.5)
    composed = boxes_of(stepped)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(1.0)
    stepped.renderer.release()
    stepped.run(0.1)
    shows(stepped, noise(3))
    assert composed[-1] == (0, 0, 160, 17) and (0, 0, 160, OWN_ROWS) not in composed


@pytest.mark.parametrize("finished", (True, False), ids=("packed", "drawn"))
def test_r21_a_17_row_bar_that_takes_over_from_a_24_row_one_leaves_none_of_it(stepped, finished):
    follow = Packed(noise(2)) if finished else plain()
    first = Barred(noise(1), length=30, after=follow)  # 1.5 s: the bar is full before the hand-over
    bar_up(stepped, first)
    shows(stepped, painted(noise(1), 1.0))
    stepped.run(1.0)
    under = noise(2) if finished else dithered(plain().draw())
    want = under_bar(noise(2)) if finished else dithered(screens.hold_bar(plain().draw(), BAR_TEXT, 1.0))
    shows(stepped, want)
    stepped.renderer.release()
    stepped.run(0.1)
    shows(stepped, under)
    assert not stepped.problems


def test_r21_a_24_row_bar_takes_over_from_a_17_row_one(stepped):
    first = Packed(*[noise(1)] * 30)  # 1.5 s at 20 a second
    first.after = Barred(noise(2))
    bar_up(stepped, first)
    shows(stepped, under_bar(noise(1)))
    stepped.run(1.0)
    shows(stepped, painted(noise(2), 1.0))
    stepped.renderer.release()
    stepped.run(0.1)
    shows(stepped, noise(2))


def test_r21_a_run_that_fails_under_the_bar_leaves_none_of_the_higher_one(stepped):
    request = Barred(noise(1), length=None, broken=4)  # the fifth frame, halfway through the fill
    bar_up(stepped, request)
    assert len(stepped.problems) == 1 and request.drawn == 4
    shows(stepped, under_bar(noise(1)))  # nothing is on show, so the bar is today's, over the last picture


def test_r21_in_a_crossfade_the_request_gets_the_blend(stepped):
    request = Barred(noise(1))
    stepped.renderer.post(plain())
    stepped.run(0.5)
    stepped.renderer.post(request)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(0.01)
    blend = Image.blend(plain().draw(), levels(noise(1)), 0.25)
    assert request.calls[0][0].tobytes() == blend.tobytes()
    shows(stepped, painted(dithered(blend), 0.0))
    stepped.run(1.0)
    assert request.calls[-1][0] is None
    shows(stepped, painted(noise(1), 1.0))
    assert not stepped.problems


def test_r21_sleep_ends_the_bar_and_a_wake_draws_without_it(stepped):
    request = Barred(noise(1))
    bar_up(stepped, request)
    stepped.renderer.sleep()
    stepped.run(1.0)
    stepped.renderer.wake()
    stepped.run(0.5)
    shows(stepped, noise(1))
    composed, calls = boxes_of(stepped), len(request.calls)
    stepped.renderer.release()
    stepped.run(0.5)
    assert not composed and len(request.calls) == calls


def test_r21_release_and_a_new_hold_in_one_round_fill_again(stepped):
    request = Barred(noise(1))
    bar_up(stepped, request)
    stepped.renderer.release()
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(0.01)
    shows(stepped, painted(noise(1), 0.0))
    stepped.renderer.release()
    stepped.run(0.1)
    shows(stepped, noise(1))


def test_r21_a_push_that_failed_sends_the_requests_bar_again(stepped):
    stepped.renderer.post(plain())
    stepped.run(0.5)
    panel_takes_nothing(stepped)
    bar_up(stepped, Barred(noise(1)))
    panel_takes_nothing(stepped, False)
    stepped.run(1.5)
    shows(stepped, painted(noise(1), 1.0))


def test_r21_release_while_the_panel_takes_nothing_owes_the_picture_without_the_bar(stepped):
    bar_up(stepped, Barred(noise(1)))
    panel_takes_nothing(stepped)
    stepped.renderer.release()
    stepped.run(0.1)
    panel_takes_nothing(stepped, False)
    stepped.run(1.5)
    shows(stepped, noise(1))


@pytest.mark.parametrize("length", (1, None), ids=("still", "running"))
@pytest.mark.parametrize("bad", (OSError("no bar"), None), ids=("raises", "not a picture"))
def test_r21_a_bar_that_cannot_be_drawn_is_a_drawing_error(stepped, length, bad):
    class Unbarred(Barred):
        def hold_bar(self, blend, text, frac):
            if bad is not None:
                raise bad

    bar_up(stepped, Unbarred(noise(1), length=length))
    assert [name for name, _ in stepped.problems] == ["Barred"]
    shows(stepped, noise(1))
    stepped.renderer.post(Barred(noise(2)))
    stepped.run(0.5)
    shows(stepped, noise(2))


# --- the stage: `Front`, the queue and the scene ------------------------------------------------------------------


def show_of(day=1, venue="", **facts):
    return ShowView(BAND, (3, day, 1969), venue, **facts)


def dial(day=1, **facts):
    return Dial(show_of(day, **facts), frozenset(range(1, 31)), {})


def colour(value):
    return np.full((128, 160, 3), float(value), np.float32)


class Stand(paper.Part):
    """A part until the real one is there: one colour, which says the day of the last message."""

    def __init__(self, kind):
        self.kind, self.day, self.cancelled, self.broken = kind, 0, False, False

    def picture(self, now):
        if self.broken:
            raise OSError("no picture")
        return colour(self.day * 8)

    def cancel(self):
        self.cancelled = True


@pytest.fixture
def applied(monkeypatch):
    """Stand-ins for the parts. Returns the messages the scene applied, in order."""
    seen = []

    def seam(scene, message):
        seen.append(message)
        if scene.part is None or scene.part.kind != message.kind:
            scene.part = Stand(message.kind)
        show = getattr(message.request, "show", None)
        if show is not None:
            scene.part.day = show.date[1]
        scene.part.still = message.kind == "playing" and message.request.state != "play"

    for kind in ("dial", "flight", "landing", "playing", "saving", "art", "closing"):
        monkeypatch.setattr(paper.Scene, "_to_" + kind, seam)
    return seen


class Paper:
    """A `Front` over a paper renderer that is never started."""

    def __init__(self):
        self.g = Stepped(push.PaperRenderer, 90)
        self.front = paper.Front(self.g.renderer, None, self.g.clock, lambda iso: f"Venue of {iso}",
                                 datetime.date.today)
        self.scene = self.front.scene

    def run(self, seconds=0.2):
        self.g.run(seconds)

    def shows(self, day):
        shows(self.g, core.to565(colour(day * 8)))


@pytest.fixture
def stage(applied):
    return Paper()


def recorded(renderer=None):
    renderer = renderer or RecordingRenderer()
    clock = AppClock()
    return paper.Front(renderer, None, clock, lambda iso: f"Venue of {iso}", datetime.date.today), renderer


def test_r2_a_paper_post_goes_on_as_a_screen_under_todays_name():
    front, renderer = recorded()
    requests = [dial(), Travel(show_of(), 1968), RandomTrip(show_of(), (1968, 1969)), Landing(show_of()),
                Spin(show_of()), Opening(show_of()), Ambient(show_of()), Closing(show_of())]
    for request in requests:
        front.post(request)
    screens_posted = renderer.requests()
    assert [type(screen) for screen in screens_posted] == [paper.Screen] * len(requests)
    assert [screen.name for screen in screens_posted] == [request.name for request in requests]
    assert [screen.message.request for screen in screens_posted] == requests
    assert [screen.message.kind for screen in screens_posted] == [
        "dial", "flight", "flight", "landing", "playing", "art", "art", "closing"]
    after = {screen.name: screen.after.name for screen in screens_posted if screen.after is not None}
    assert after == {"Landing": "Spin", "Opening": "Ambient", "Closing": "Spin"}
    assert all(screen.after.message is None and screen.after.after is None
               for screen in screens_posted if screen.after is not None)


def test_r2_any_other_request_goes_on_as_it_is_and_forgets_what_is_on():
    front, renderer = recorded()
    notice = Static("Notice", lambda: None, about="saved")
    front.post(notice)  # nothing of the paper look before it: today's notice
    front.post(dial())
    front.post(notice)
    front.post(Static("Menu", lambda: None))
    posted = renderer.requests()
    assert posted[0] is notice and posted[2].message.kind == "saving" and posted[2].name == "Notice"
    assert posted[3].name == "Menu" and type(posted[3]) is Static
    assert list(front.scene._queue) == [paper._DROP]


def test_r2_a_dial_has_its_venue_at_once():
    front, renderer = recorded()
    front.post(dial(5))
    front.post(dial(5, venue="The Barn"))
    front.post(Dial(show_of(5), frozenset({6}), {}))  # no show on that date
    assert [screen.message.venue for screen in renderer.requests()] == ["Venue of 1969-03-05", "The Barn", ""]


def test_r2_a_kind_of_source_and_a_saved_show_reach_the_drawing():
    view = paper.view_of(show_of(kind="matrix", saved=True, fav=True))
    assert (view.kind, view.saved, view.kept, view.band) == ("matrix", True, True, "Grateful Dead")
    assert paper.view_of(show_of(sbd=True)).kind == "sbd"
    assert paper.view_of(show_of(kind="unknown")).kind == ""


def test_r3_thirty_turns_in_one_round_are_applied_in_order(stage, applied):
    for day in range(1, 31):
        stage.front.post(dial(day))
    stage.run()
    assert [message.request.show.date[1] for message in applied] == list(range(1, 31))
    stage.shows(30)


def test_r3_a_landing_and_its_spin_in_one_round_are_both_applied(stage, applied):
    stage.front.post(Landing(show_of(4)))
    stage.front.post(Spin(show_of(4)))
    stage.run()
    assert [message.kind for message in applied] == ["landing", "playing"]


def test_r3_a_dial_after_a_menu_is_a_new_one(stage):
    stage.front.post(dial(2))
    stage.run()
    before = stage.scene.part
    stage.front.post(plain())
    stage.front.post(dial(3))
    stage.run(1.0)
    assert before.cancelled and stage.scene.part is not before
    stage.shows(3)


def test_r3_asleep_only_the_newest_post_is_kept_behind_the_drop(stage, applied):
    stage.front.post(dial(1))
    stage.run()
    before = stage.scene.part
    stage.front.sleep()
    stage.run(1.0)
    for turn in range(10_000):
        stage.front.post(dial(1 + turn % 30))
    assert len(stage.scene._queue) == 2 and stage.scene._queue[0] is paper._DROP
    stage.front.wake()
    stage.run(1.0)
    assert before.cancelled and len(applied) == 2
    stage.shows(1 + 9999 % 30)


def test_r3_with_the_drawing_held_up_every_turn_is_applied_and_the_last_is_shown(applied, monkeypatch):
    held, entered, last = threading.Event(), threading.Event(), threading.Event()
    g = Stepped(render_mod.Renderer, 90)
    drawn = Stand.picture

    def picture(part, now):
        entered.set()
        held.wait(5)
        if part.day == 30:
            last.set()
        return drawn(part, now)

    monkeypatch.setattr(Stand, "picture", picture)
    renderer = render_mod.Renderer(g.display)
    front = paper.Front(renderer, None, g.clock, lambda iso: "", datetime.date.today)
    renderer.start()
    try:
        front.post(dial(1))
        assert entered.wait(5)
        for day in range(2, 31):
            front.post(dial(day))
        held.set()
        assert last.wait(5)
    finally:
        held.set()
        renderer.stop()
    assert [message.request.show.date[1] for message in applied] == list(range(1, 31))


def test_r4_posting_leaves_the_scene_alone_and_drawing_adds_nothing_to_the_renderers_store(stage):
    keys = set(stage.g.renderer._shared)
    stage.front.post(dial(1))
    assert stage.scene.part is None and stage.scene.picture is None
    stage.run()
    assert set(stage.g.renderer._shared) == keys and not stage.g.problems


def test_r23_no_paper_picture_is_crossfaded_with_another(stage):
    stage.front.post(dial(1))
    stage.run(1.0)
    for request in (Spin(show_of(2)), Travel(show_of(3), 1968), dial(4)):
        stage.front.post(request)
        stage.g.renderer.step()
        assert stage.g.renderer._fade is None


@pytest.mark.parametrize("knob", (False, True), ids=("press", "knob"))
def test_r23_between_a_menu_and_the_paper_look_there_is_a_crossfade_unless_a_knob_turned(stage, knob):
    stage.front.post(plain())
    stage.run(1.0)
    stage.front.post(dial(1), knob=knob)
    stage.g.renderer.step()
    assert (stage.g.renderer._fade is None) == knob
    stage.run(1.0)
    stage.shows(1)


@pytest.mark.parametrize("with_request", (False, True), ids=("bare", "with a request"))
def test_r25_after_sleep_the_picture_is_drawn_on_a_fresh_screen(stage, applied, with_request):
    stage.front.post(dial(1))
    stage.run()
    before = stage.scene.part
    stage.front.sleep()
    stage.run(1.0)
    stage.front.wake(dial(2) if with_request else None)
    stage.run(1.0)
    assert before.cancelled and stage.scene.part is not before
    assert len(applied) == 2
    stage.shows(2 if with_request else 1)


def test_r25_a_picture_that_fails_drops_the_scene_and_the_next_post_draws_again(stage):
    stage.front.post(dial(1))
    stage.run()
    before = stage.scene.part
    before.broken = True
    stage.run()
    assert [name for name, _ in stage.g.problems] == ["Dial"]
    assert stage.scene.part is None and before.cancelled
    stage.front.post(dial(2))
    stage.run()
    stage.shows(2)


@pytest.mark.parametrize("request_", (Landing(show_of(7)), Opening(show_of(7)), Closing(show_of(7))),
                         ids=("landing", "opening", "closing"))
def test_r25_a_move_that_fails_goes_on_to_playing_of_its_show(stage, applied, monkeypatch, request_):
    def fails(scene, message):
        raise OSError("no part")

    for kind in ("landing", "art", "closing"):
        monkeypatch.setattr(paper.Scene, "_to_" + kind, fails)
    stage.front.post(request_)
    stage.run()
    assert [(message.kind, message.request.show) for message in applied] == [("playing", request_.show)]
    stage.shows(7)


def test_r25_the_move_ends_its_run_and_what_follows_takes_nothing(stage, applied, monkeypatch):
    monkeypatch.setattr(Stand, "moving", True)
    stage.front.post(Landing(show_of(4)))
    stage.run()
    assert stage.g.renderer._request.message is not None
    stage.scene.part.moving = False
    stage.run()
    assert stage.g.renderer._request.name == "Spin" and stage.g.renderer._request.message is None
    assert [message.kind for message in applied] == ["landing"] and not stage.g.problems


def test_r25_a_part_that_is_not_there_yet_is_a_drawing_error():
    stage = Paper()
    stage.front.post(dial(1))
    stage.run()
    assert [(name, type(error)) for name, error in stage.g.problems] == [("Dial", NotImplementedError)]


def minute_lines(caplog):
    return [record.getMessage() for record in caplog.records if record.name == "timemachine.ui.paper"]


def drive(run, clock, numbers, start=0):
    """Draw the pictures `numbers` of `run`, each at its own time on a grid of 30 a second."""
    at = start
    for i in numbers:
        clock.advance((i - at) / paper.RATE)
        run.frame(i)
        at = i


@pytest.fixture
def running(applied):
    """A Screen's run, started as the renderer does, on the made-up clock."""
    front, renderer = recorded()
    front.post(Ambient(show_of(1)))
    return renderer.requests()[-1].start({}), front.scene


def test_r30_three_minutes_log_three_lines(running, caplog):
    run, scene = running
    caplog.set_level(logging.INFO)
    drive(run, scene.clock, range(3 * 60 * paper.RATE + 10))  # a few over: a sum of steps may land a hair short
    assert minute_lines(caplog) == ["paper: Ambient 30.0 a second, 0 late, slowest 33 ms"] * 3


def test_r30_pictures_passed_over_are_counted_late(running, caplog):
    run, scene = running
    caplog.set_level(logging.INFO)
    drive(run, scene.clock, [i for i in range(60 * paper.RATE + 2) if not 100 <= i < 160])
    assert minute_lines(caplog) == ["paper: Ambient 29.0 a second, 60 late, slowest 2033 ms"]


@pytest.mark.parametrize("end", ("still", "drop"))
def test_r30_a_still_picture_and_a_drop_end_the_count_with_no_line(running, caplog, end):
    run, scene = running
    caplog.set_level(logging.INFO)
    drive(run, scene.clock, range(59 * paper.RATE))
    if end == "still":
        scene.part.still = True
        run.frame(59 * paper.RATE)
        scene.part.still = False
    else:
        scene.drop()
        scene.part = Stand("art")
    drive(run, scene.clock, range(59 * paper.RATE, 90 * paper.RATE), start=59 * paper.RATE)
    assert minute_lines(caplog) == []


@pytest.mark.parametrize("fails", (False, True), ids=("made", "fails"))
def test_r22_a_job_is_made_on_the_builders_thread(fails):
    def make():
        if fails:
            raise OSError("no card")
        return threading.current_thread().name

    builder, job = prebuild.Builder(90), paper.Job("stage", make)
    try:
        builder.queue(job)
        assert job.finished.wait(10)
    finally:
        builder.stop()
    assert job.failed == fails and job.result == (None if fails else "ui-prebuild")


def test_r22_a_cancelled_job_is_not_made():
    builder, job = prebuild.Builder(90), paper.Job("stage", lambda: pytest.fail("made"))
    job.cancel()
    try:
        builder.queue(job)
        assert job.finished.wait(10)
    finally:
        builder.stop()
    assert job.result is None and not job.failed


def test_r1_todays_look_loads_none_of_the_paper_looks_code():
    code = ("import sys\n"
            "import test.conftest\n"  # the stand-ins for the Pi's libraries
            "from test.test_ui_app import make_app\n"
            "from test.ui_fakes import AppClock, RecordingRenderer\n"
            "make_app(RecordingRenderer(), AppClock())\n"
            "print(sorted(m for m in sys.modules if m.startswith(\n"
            "    ('timemachine.ui.paper', 'timemachine.ui.push'))))\n")
    root = pathlib.Path(__file__).resolve().parent.parent
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60,
                          env={"HOME": str(pathlib.Path.home()), "PYTHONDONTWRITEBYTECODE": "1"})
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "[]"


def looks_app(look):
    renderer = RecordingRenderer()
    return make_app(renderer, AppClock(), settings=ui_settings.Settings(look=look)), renderer


def test_r1_both_looks_post_the_same_requests():
    posted = {}
    for look in ("now", "paper"):
        app, renderer = looks_app(look)
        open_dial(app)
        app.controller.model.set_date(datetime.date(1969, 3, 5))
        select(app)
        for _ in range(100):
            app.clock.advance(0.1)
            app.controller.step(app.clock())
        posted[look] = [r.message.request if isinstance(r, paper.Screen) else r
                        for r in renderer.requests() if not (isinstance(r, paper.Screen) and r.message is None)]

    def facts(request):
        names = getattr(request, "__slots__", None) or [field.name for field in dataclasses.fields(request)]
        return type(request), {name: getattr(request, name) for name in names if name not in ("pre", "warm", "draw")}

    assert [facts(r) for r in posted["paper"]] == [facts(r) for r in posted["now"]]
    assert any(isinstance(r, Dial) for r in posted["now"]) and any(isinstance(r, Travel) for r in posted["now"])


def test_r22_the_paper_look_makes_nothing_ahead(monkeypatch):
    app, renderer = looks_app("paper")
    monkeypatch.setattr(app, "_warm", lambda *args: pytest.fail("warmed"))
    controller = app.controller
    assert (controller.pre_for, controller.pre_ahead, controller.warm_for) == (None, None, None)
    assert app.renderer is renderer
    open_dial(app)
    app.controller.model.set_date(datetime.date(1969, 3, 5))
    select(app)
    assert any(name == "play" for name, *_ in app.work.queue)
