"""Tests of the paper look's stage: what reaches the screen's requests, and what draws them.

A test is named `test_r<n>_...`. The clock is made up and the app tests drive `App._do_play`, `execute` and `tick`
by hand. A thread is started only where the threads themselves are what is tested.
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
import re
import subprocess
import sys
import threading
import types
import weakref

import numpy as np
import pytest
from PIL import Image

from timemachine.ui import adapters, anim, papermoon, paper, prebuild, push, screens, states, theme, viz
from timemachine.ui import render as render_mod
from timemachine.ui import settings as ui_settings
from timemachine.ui.anim import Ambient, Closing, Dial, Landing, Opening, RandomTrip, Spin, Static, Travel
from timemachine.ui.papermoon import core, favorites
from timemachine.ui.papermoon import night as night_mod
from timemachine.ui.papermoon.dial import dial as paper_dial
from timemachine.ui.papermoon.night import KIND
from timemachine.ui.papermoon.playing import playing
from timemachine.ui.papermoon.words import fit_sign
from timemachine.ui.screens import ShowView

from . import ui_samples
from .test_paper_engine import (BAR_TEXT, Packed, Stepped, dithered, levels, load_file, noise, panel_takes_nothing,
                                plain, shows, under_bar)
from .test_ui_app import FLOW_TITLES, FlowRig, NoBuilder, flow_tape, make_app, open_dial, select
from .test_ui_menus import TH_HOME, sp_go, sp_open, sp_world, th_press
from .ui_fakes import AppClock, InputEvent, MenuRig, RecordingRenderer

# --- `kind` and `saved` --------------------------------------------------------------------------------------------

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


# --- what the save notice says -------------------------------------------------------------------------------------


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
        self.front = paper.Front(self.g.renderer, HandBuilder(), self.g.clock, lambda iso: f"Venue of {iso}",
                                 datetime.date.today, lambda: True)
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
    front = paper.Front(renderer, HandBuilder(), clock, lambda iso: f"Venue of {iso}", datetime.date.today,
                        lambda: True)
    return front, renderer


def give(app, kind, control, **more):
    """One input of a knob or a button, as the input layer hands it to the app."""
    app.handle(InputEvent(kind, control, app.clock(), app.controller.screen, **more))


class Box(Paper):
    """The whole box in the paper look: the App on a made-up clock, a paper renderer and a panel that the test
    steps, and a builder that makes a job when `run` gets to it. Inputs go in, and `panel` is what came of them;
    `shows` and `on_panel` compare it."""

    def __init__(self, **settings):
        self.g = Stepped(push.PaperRenderer, 90)
        self.builder, self.shown = HandBuilder(), []  # `shown`: what the renderer reported as on the panel
        self.app = make_app(self.g.renderer, self.g.clock, self.builder,
                            ui_settings.Settings(look="paper", **settings))
        self.g.renderer._pusher._on_shown = self._on_shown
        self.front = self.app._poster._renderer
        self.scene = self.front.scene

    def _on_shown(self, request):
        self.shown.append(request)
        self.app.on_shown(request)

    def run(self, seconds=0.2, made=True):
        """The app, the renderer and, with `made`, the builder take turns for `seconds`."""
        end = self.g.clock() + seconds
        self.app.tick()
        while end - self.g.clock() > 1e-9:
            self.g.run(min(0.1, end - self.g.clock()))
            if made:
                self.builder.step()
            self.app.tick()

    def turn(self, control, direction=1):
        give(self.app, "turn", control, direction=direction, steps=1)

    def press(self, control):
        give(self.app, "press", control)

    def hold(self, control):
        give(self.app, "hold", control, label="HOLD")

    def play(self, iso):
        """What ui-player says once the sound of `iso` has come."""
        self.app.inbox.put(("playing", flow_tape(iso)))
        self.app.tick()

    @property
    def panel(self):
        return self.g.panel.picture


def test_r2_every_screen_of_the_paper_look_is_shown_and_counted_under_todays_name(unslept):
    box = Box(ambient_delay_s=6)  # later than the landing is long, so Playing is seen in between
    box.front.post(anim.Boot(status="Loading shows", data=anim.Said("loading")))
    box.run()
    assert type(box.shown[-1]) is paper.Screen and box.shown[-1].name == "Boot"  # the Loading message
    del box.shown[:]
    open_dial(box.app)
    box.app.inbox.put(("favorites", ()))  # without it nothing can be saved
    box.run()
    box.app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    box.press("select")
    box.run(1.0)
    box.play(FIRST)
    box.run(5.0)  # the landing, and Playing after it
    box.run(3.0)  # untouched: the art opens
    box.press("play_pause")
    box.run(2.0)
    box.hold("year")
    box.app.controller.on_fav_saved(BAND, FIRST, "copy")
    box.run(3.0)
    box.hold("play_pause")
    box.run()
    names = [screen.name for screen in box.shown]
    names = [name for i, name in enumerate(names) if i == 0 or names[i - 1] != name]
    assert names == ["Dial", "Travel", "Landing", "Spin", "Opening", "Ambient", "Closing", "Spin", "Notice", "Spin",
                     "RandomTrip"]
    counted = box.g.renderer.stats()["animations"]
    assert all(counted[name]["frames"] > 0 for name in names)
    assert not box.g.problems
    shows(box.g, core.to565(box.scene.picture))


@pytest.mark.parametrize("screen", ("dial", "playing"))
def test_r2_the_healthy_start_mark_waits_for_a_picture_of_the_dial_or_playing(screen, unslept):
    box = Box()

    def marks():
        return list(box.app.work.queue).count(("health",))

    open_dial(box.app)
    if screen == "playing":  # the Dial is left before it is drawn
        box.app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
        box.press("select")
        box.play(FIRST)
    box.app.tick()
    assert box.app.controller.state == screen and marks() == 0
    if screen == "playing":
        box.run(0.5)
        assert box.g.renderer.stats()["animations"]["Landing"]["frames"] > 0 and marks() == 0
        box.run(4.0)
    box.run()
    assert marks() == 1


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


def test_r7_a_dial_has_its_venue_at_once():
    front, renderer = recorded()
    front.post(dial(5))
    front.post(dial(5, venue="The Barn"))
    front.post(Dial(show_of(5), frozenset({6}), {}))  # no show on that date
    assert [screen.message.venue for screen in renderer.requests()] == ["Venue of 1969-03-05", "The Barn", ""]


def test_r18_the_sign_has_a_line_for_the_kind_and_for_a_saved_show_and_none_for_what_is_not_known():
    def said(kind, saved):
        show = dataclasses.replace(ui_samples.GD, sbd=False, kind=kind, saved=saved)
        return paper.adapter.stage(paper.view_of(show)).turns

    bare = said("", False)
    assert said("unknown", False) == bare and "SAVED ON THIS BOX" not in [text for text, _ in bare]
    assert not {text for text, _ in bare} & set(KIND.values())
    assert said("aud", False) == [*bare, *fit_sign(KIND["aud"])]
    assert said("", True) == [*bare, *fit_sign("Saved on this box")]


def test_r18_a_kind_of_source_and_a_saved_show_reach_the_drawing():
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


def test_r3_with_the_panel_held_up_every_turn_is_applied_and_the_last_is_shown(applied):
    held, entered, last = threading.Event(), threading.Event(), threading.Event()
    g = Stepped(push.PaperRenderer, 90)
    want = np.unique(core.to565(colour(30 * 8)))

    def on_block(rect, data):
        entered.set()
        held.wait(5)
        if np.array_equal(np.unique(np.frombuffer(data, ">u2")), want):
            last.set()

    g.panel.on_block = on_block
    renderer = push.PaperRenderer(g.display, g.clock)
    front = paper.Front(renderer, None, g.clock, lambda iso: "", datetime.date.today, lambda: True)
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
    shows(g, core.to565(colour(30 * 8)))


def test_r3_thirty_dials_posted_before_one_round_are_thirty_turns(monkeypatch):
    turns, real = [], paper.motion.Dialer.turn
    monkeypatch.setattr(paper.motion.Dialer, "turn",
                        lambda dialer, date, hot: (turns.append(date), real(dialer, date, hot))[1])
    stage = Paper()
    stage.front.post(dial(1))
    stage.run(0.1)
    for day in range(2, 32):
        stage.front.post(dial(day))
    stage.run(0.1)
    assert [date[1] for date in turns] == list(range(2, 32)) and not stage.g.problems
    assert stage.scene.part.dialer.now["st"].v.date == (3, 31, 1969)


def test_r4_drawing_on_another_thread_than_the_posts_gives_the_same_picture():
    alone, shared = Paper(), Paper()
    for day in range(1, 21):
        alone.front.post(dial(day))
    stepped, done = threading.Event(), threading.Event()

    def draw():
        while not done.is_set():
            shared.g.renderer.step()
            stepped.set()

    drawing = threading.Thread(target=draw)
    drawing.start()
    try:
        for day in range(1, 21):
            shared.front.post(dial(day))
            if day % 5 == 0:  # two ends of a round: one whole round has run beside these posts
                for _ in range(2):
                    stepped.clear()
                    assert stepped.wait(5)
    finally:
        done.set()
        drawing.join(5)
    for stage in (alone, shared):
        stage.run(3.0)
        assert not stage.g.problems
    shows(shared.g, alone.g.panel.picture)


def test_r4_of_the_scene_the_front_uses_the_queue_the_builder_and_the_night_alone():
    class Narrow:
        __slots__ = ("put", "night", "builder")

    front, renderer = recorded()
    narrow = Narrow()
    narrow.put, narrow.night, narrow.builder = front.scene.put, object(), HandBuilder()
    front.scene = narrow  # anything else that is asked of it raises
    for request in (dial(), Travel(show_of(), 1968), Landing(show_of()), Spin(show_of()), Opening(show_of()),
                    Ambient(show_of()), Closing(show_of()), Static("Notice", lambda: None, about="saved"), plain()):
        front.post(request)
    front.post(Spin(show_of()))
    front.hold(SAVE_HOLD)
    front.release()
    front.sleep()
    front.wake(dial(2))
    assert len(narrow.builder.jobs) == 1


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


@pytest.mark.parametrize("knob", (False, True), ids=("press", "knob"))
def test_r23_from_the_paper_look_to_a_menu_there_is_a_crossfade_unless_a_knob_turned(stage, knob):
    stage.front.post(dial(1))
    stage.run(1.0)
    stage.front.post(plain(), knob=knob)
    stage.g.renderer.step()
    assert (stage.g.renderer._fade is None) == knob
    stage.run(1.0)
    shows(stage.g, dithered(plain().draw()))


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


def no_flight(scene, message):
    raise OSError("no flight")


def test_r25_a_message_that_fails_in_a_round_leaves_the_later_ones(stage, applied, monkeypatch, caplog):
    stage.front.post(dial(1))
    stage.run()
    before = stage.scene.part
    monkeypatch.setattr(paper.Scene, "_to_flight", no_flight)
    for request in (dial(2), Travel(show_of(3), 1968), Landing(show_of(4)), Spin(show_of(5))):
        stage.front.post(request)
    stage.run()
    assert [message.kind for message in applied] == ["dial", "dial", "landing", "playing"]
    assert before.cancelled and stage.scene.show == show_of(5) and not stage.g.problems
    stage.shows(5)
    errors = [record for record in caplog.records if record.name == "timemachine.ui.paper" and record.exc_info]
    assert [(record.levelno, record.exc_info[0]) for record in errors] == [(logging.ERROR, OSError)]


def test_r25_the_last_message_of_a_round_that_fails_goes_up(stage, applied, monkeypatch, caplog):
    stage.front.post(dial(1))
    stage.run()
    before = stage.scene.part
    monkeypatch.setattr(paper.Scene, "_to_flight", no_flight)
    stage.front.post(dial(2))
    stage.front.post(Travel(show_of(3), 1968))
    stage.run()
    assert [name for name, _ in stage.g.problems] == ["Travel"]
    assert stage.scene.part is None and before.cancelled and minute_lines(caplog) == []
    stage.front.post(dial(4))
    stage.run()
    stage.shows(4)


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


def test_r3_the_move_ends_its_run_and_what_follows_takes_nothing(stage, applied, monkeypatch):
    monkeypatch.setattr(Stand, "moving", True)
    stage.front.post(Landing(show_of(4)))
    stage.run()
    assert stage.g.renderer._request.message is not None
    stage.scene.part.moving = False
    stage.run()
    assert stage.g.renderer._request.name == "Spin" and stage.g.renderer._request.message is None
    assert [message.kind for message in applied] == ["landing"] and not stage.g.problems


def test_r25_a_part_that_raises_is_a_drawing_error(monkeypatch):
    monkeypatch.setattr(paper.ArtPart, "picture", lambda self, now: 1 / 0)
    stage = Paper()
    stage.front.post(Ambient(show_of(1)))
    stage.run()
    assert [(name, type(error)) for name, error in stage.g.problems] == [("Ambient", ZeroDivisionError)]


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
            "from test.test_ui_app import flow_tape, make_app, open_dial, select\n"
            "from test.ui_fakes import AppClock, RecordingRenderer\n"
            "app = make_app(RecordingRenderer(), AppClock())\n"
            "open_dial(app)\n"
            "import datetime\n"
            "app.controller.model.set_date(datetime.date(1969, 3, 5))\n"
            "select(app)\n"
            "app.inbox.put(('playing', flow_tape(app.controller.model.date.isoformat())))\n"
            "app.tick()\n"
            "assert app.controller.state == 'playing', app.controller.state\n"
            "print(sorted(m for m in sys.modules if m.startswith(\n"
            "    ('timemachine.ui.paper', 'timemachine.ui.push'))))\n")
    root = pathlib.Path(__file__).resolve().parent.parent
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60,
                          env={"HOME": str(pathlib.Path.home()), "PYTHONDONTWRITEBYTECODE": "1"})
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "[]"


class ScenesReady(NoBuilder):
    """Today's look holds the art's next scene back until it is made; here it is made as soon as it is asked for."""

    def queue(self, prebuilt, view=None):
        super().queue(prebuilt, view)
        if isinstance(prebuilt, prebuild.SceneWarm):
            prebuilt.frames[0] = None
            prebuilt.finished.set()


def looks_app(look, **settings):
    renderer = RecordingRenderer()
    app = make_app(renderer, AppClock(), ScenesReady(), ui_settings.Settings(look=look, **settings))
    return app, renderer


def one_evening(app):
    """One script of inputs: the Dial, the flight, the landing, Playing, the art, pause, seek, a save and a menu."""

    def run(seconds):
        for _ in range(round(seconds * 10)):
            app.clock.advance(0.1)
            app.tick()

    open_dial(app)
    app.inbox.put(("favorites", ()))
    give(app, "turn", "day", direction=1, steps=1)
    run(1.0)
    app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    select(app)
    run(2.0)
    app.inbox.put(("playing", flow_tape(FIRST)))
    app.controller.on_position(2.0, 200.0, app.clock())
    run(8.0)  # the landing, Playing and, untouched, the art
    app.controller.on_position(1.0, 200.0, app.clock(), track=1)  # a new song brings the art a new post
    run(8.0)
    give(app, "press", "play_pause")
    run(2.0)
    give(app, "press", "play_pause")
    app.controller.on_position(20.0, 200.0, app.clock())
    give(app, "hold", "ffwd", label="HOLD")
    run(2.0)
    give(app, "hold", "year", label="HOLD")
    app.controller.on_fav_saved(BAND, FIRST, "copy")
    run(3.0)
    give(app, "press", "month")
    run(0.5)


def test_r1_both_looks_post_the_same_requests():
    posted = {}
    for look in ("now", "paper"):
        app, renderer = looks_app(look, ambient_delay_s=3)
        one_evening(app)
        posted[look] = [r.message.request if isinstance(r, paper.Screen) else r
                        for r in renderer.requests() if not (isinstance(r, paper.Screen) and r.message is None)]

    def said(request):
        names = getattr(request, "__slots__", None) or [field.name for field in dataclasses.fields(request)]
        # `pre` and `warm` are what was made ahead for today's look; a Static's function is new each time; `data`
        # is what only the paper look is told; and the paper look has its own menu, so that picture is its own
        menu = getattr(request, "name", None) == "Menu"
        return type(request), [(name, request.draw().tobytes() if name == "draw" else getattr(request, name))
                               for name in names if name not in ("pre", "warm", "data") and not (menu and name == "draw")]

    assert [said(r) for r in posted["paper"]] == [said(r) for r in posted["now"]]
    now = posted["now"]
    assert {type(r) for r in now} >= {Dial, Travel, Landing, Spin, Opening, Ambient, Closing, Static}
    assert any(isinstance(r, Spin) and r.state == "pause" for r in now)
    assert any(isinstance(r, Spin) and r.seek for r in now)
    assert {r.about for r in now if isinstance(r, Static)} >= {None, states.SAVED_HINTS["copy"]}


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


# --- the Dial ------------------------------------------------------------------------------------------------------

ROOT = pathlib.Path(__file__).resolve().parent.parent
DESIGN = load_file(ROOT / "tools" / "papermoon" / "samples.py", "paper_samples")  # what the references were drawn from
MAY77, YEARS = frozenset(DESIGN.MAY77), DESIGN.YEARS
BARTON = dataclasses.replace(ui_samples.GD, sbd=False)


def on(date, venue=BARTON.venue, **over):
    return dataclasses.replace(BARTON, date=date, venue=venue, **over)


def posted(show=BARTON, days=MAY77, years=YEARS, hot=None, direction=-1, **options):  # the drawn bus looks left
    return Dial(show, days, years, hot=hot, direction=direction, **options)


class Desk:
    """The scene alone: each post is applied at once, and a picture is taken when the test asks for one."""

    def __init__(self):
        self.now = 1000.0
        self.scene = paper.Scene(HandBuilder(), lambda: self.now, datetime.date.today)

    def post(self, request, venue=None):
        kind = paper.KINDS[type(request)]
        venue = request.show.venue if venue is None else venue
        message = paper.Message(kind, request, kind, self.now, venue)
        self.scene.put(message)
        self.scene.take(message)

    def picture(self, frames=1):
        """The last of `frames` pictures, 30 a second."""
        for _ in range(frames):
            self.now += 1 / 30
            self.scene.draw()
        return self.scene.picture

    @property
    def dialer(self):
        return self.scene.part.dialer


def same(a, b):
    assert np.array_equal(a, b), f"{int((a != b).any(axis=2).sum())} pixels differ"


def samples():
    """S04a to S04h and a heart, as the app would post them."""
    bands = dict(combined=DESIGN.ALL_YEARS, days=frozenset(range(1, 32)), hot=1)
    stadium = dict(venue="Rich Stadium, Orchard Park, NY", collection="TimeMachine", tapes=1)
    days_78 = frozenset({2, 12, 15, 16, 17, 19, 21, 22, 27, 28, 29, 30, 31})
    days_70 = frozenset({5, 12, 21, 22, 23, 26, 27, 28, 31})
    panic = dataclasses.replace(ui_samples.WSP_DIAL, tapes=9)
    panic_years = {1990: 4, 1992: 9, 1993: 11, 1994: 12, 1995: 8, 1998: 12, 2001: 6, 2006: 4, 2015: 3}
    return {
        "S04a-dial-first-run": posted(hint=True),
        "S04b-dial": posted(hot=1),
        "S04c-dial-noshow": posted(on((5, 6, 1977), "", tapes=1), hot=1),
        "S04d-dial-noyear": posted(on((6, 6, 2001), "", collection="TheOtherOnes", tapes=1), frozenset(),
                                   {1998: 24, 2000: 24, 2002: 21}, hot=2),
        "S04e-dial-while-playing": posted(on((12, 31, 1978), "Winterland, San Francisco, CA", tapes=6), days_78,
                                          hot=0, now_playing=BARTON),
        "S04f-dial-today": posted(on((12, 23, 1970), "Winterland, San Francisco, CA", tapes=4), days_70, hot=2,
                                  top_left="TODAY IN HISTORY"),
        "S04g-dial-all-bands": posted(on((7, 4, 1986), **stadium), **bands),
        "S04h-dial-two-bands": posted(on((7, 4, 1989), bands=2, **stadium), **bands),
        "S25c-dial-heart-tapes": posted(panic, {3, 4, 17, 18, 19}, panic_years, hot=1),
    }


@pytest.mark.parametrize("name", samples())
def test_r6_a_posted_dial_is_its_reference_on_the_panel(name):
    stage = Paper()
    stage.front.post(samples()[name])
    stage.run(0.01)
    assert not stage.g.problems
    reference = Image.open(pathlib.Path(__file__).parent / "reference" / "papermoon" / "screens" / f"{name}.png")
    difference = ui_samples.compare(reference.convert("RGB"), levels(stage.g.panel.picture))
    assert difference.ok, difference


@pytest.mark.parametrize("frames", (0, 2, 5, 8, 13, 30))
@pytest.mark.parametrize("late", ({"venue": BARTON.venue}, {"fav": True}, {"tapes": 9}),
                         ids=("venue", "heart", "tapes"))
def test_r7_what_is_learned_after_a_turn_looks_as_if_it_had_been_known(late, frames):
    unknown = {"venue": "", "fav": False, "tapes": 1}
    desks = []
    for first in ({**unknown, **late}, unknown):
        desk = Desk()
        desk.post(posted(on((5, 7, 1977)), hot=1))
        desk.picture(3)
        desk.post(posted(on((5, 8, 1977), **first), hot=1, settled=False))
        desk.picture(frames + 1)
        desks.append(desk)
    knew, learned = desks
    moving = learned.dialer.at
    learned.post(posted(on((5, 8, 1977), **{**unknown, **late}), hot=1))
    assert learned.dialer.at == moving  # no turn
    for _ in range(3):
        same(knew.picture(), learned.picture())
    same(knew.picture(30), learned.picture(30))


def test_r5_thirty_clicks_are_thirty_turns_and_the_moon_turns_over_once(monkeypatch):
    turns = []
    real = paper.motion.Dialer.turn
    monkeypatch.setattr(paper.motion.Dialer, "turn",
                        lambda dialer, date, hot: (turns.append(date), real(dialer, date, hot))[1])
    desk = Desk()
    desk.post(posted(on((5, 1, 1977)), hot=1))
    desk.picture()
    first = desk.dialer.face
    for day in range(2, 32):
        desk.post(posted(on((5, day, 1977), ""), hot=1, settled=False))
        desk.picture()
        assert desk.dialer.face is first  # the knob has not rested
    desk.picture(30)
    assert [date[1] for date in turns] == list(range(2, 32)) and desk.dialer.face is desk.dialer.now["st"]


def test_r5_a_second_post_of_the_date_moves_nothing():
    once, twice = Desk(), Desk()
    for desk in (once, twice):
        desk.post(posted(on((5, 7, 1977)), hot=1))
        desk.picture()
        desk.post(posted(hot=1))
        desk.picture(3)
    twice.post(posted(hot=1))
    twice.post(posted())  # without a hot part, as after Today in history: the one that is stays
    for _ in range(20):
        same(once.picture(), twice.picture())


@pytest.mark.parametrize("before", (True, False), ids=("after a Dial", "no Dial before"))
def test_r5_a_knob_opens_the_dial_at_the_show_that_plays(before):
    desk = Desk()
    if before:
        desk.post(posted(on((5, 7, 1977)), hot=1))
        desk.scene.drop()
    desk.scene.show, desk.scene.part = BARTON, Stand("playing")
    stand = desk.scene.part
    days = frozenset({9, 10})
    desk.post(posted(on((5, 9, 1977)), days, {1977: 2}, hot=1, direction=1, settled=False))
    dialer = desk.dialer
    assert stand.cancelled and dialer.old["st"].v.date == (5, 8, 1977) and dialer.now["st"].v.date == (5, 9, 1977)
    assert (dialer.s.lit, dialer.s.counts, dialer.hot, dialer.at) == (days, {1977: 2}, 1, 0)
    assert dialer.old["on"] == before  # lit by the days of the Dial before, when there was one
    desk.picture(10)


@pytest.mark.parametrize("what", ("nothing", "flight", "dropped"))
def test_r25_a_dial_that_comes_on_otherwise_does_not_turn_or_blink(what):
    desk = Desk()
    if what == "flight":
        desk.scene.part = Stand("flight")
    elif what == "dropped":
        desk.post(posted(on((5, 7, 1977)), hot=1))
        desk.scene.drop()
    flight = desk.scene.part
    desk.post(posted(on((5, 6, 1977), ""), hot=2, direction=-1, flash_off=True))
    dialer = desk.dialer
    assert (dialer.at, dialer.tried, dialer.hot, dialer.dir) == (-99, -99, 2, -1)
    assert dialer.now["st"].v.date == (5, 6, 1977) and (what != "flight" or flight.cancelled)


def test_r8_select_on_an_empty_date_blinks_once_for_its_four_posts(monkeypatch):
    blinks = []
    monkeypatch.setattr(paper.motion.Dialer, "blink", lambda dialer: blinks.append(desk.now))
    desk = Desk()
    empty = on((5, 6, 1977), "")
    desk.post(posted(empty, hot=1))
    for _ in range(2):  # a second press blinks again
        for flash_off in (True, False, True, False):
            desk.post(posted(empty, hot=1, flash_off=flash_off))
            desk.picture(4)
            desk.now += 0.15 - 4 / 30
        desk.now += 1.0
    assert len(blinks) == 2 and blinks[1] - blinks[0] > 1.0


def test_r9_the_words_and_the_all_bands_line():
    desk = Desk()
    desk.post(posted(hint=True, top_left="TODAY IN HISTORY"))
    assert desk.scene.part._words == {"label": "Today in history", "say_over": paper.HINT}
    desk.post(posted(on((5, 6, 1977), "", collection=""), combined=DESIGN.ALL_YEARS))
    assert desk.scene.part._words == {"label": None, "say_over": None}
    view = desk.dialer.s.v
    assert (view.band, view.code, desk.dialer.s.counts) == ("All bands", "TimeMachine", DESIGN.ALL_YEARS)
    assert desk.picture(12) is not None


def test_r9_the_small_moon_is_there_only_for_another_show_and_follows_its_song():
    def moon(track, n, playing=BARTON):
        return posted(on((5, 7, 1977)), hot=1, now_playing=dataclasses.replace(playing, track=track, n=n))

    followed, fresh, without = Desk(), Desk(), Desk()
    followed.post(moon("Scarlet Begonias", 3))
    without.post(posted(on((5, 7, 1977)), hot=1))
    assert (followed.picture() != without.picture()).any()
    night = followed.scene.part._moon
    followed.post(moon("Fire on the Mountain", 4))
    assert followed.scene.part._moon is night  # one show, one Night
    fresh.post(moon("Fire on the Mountain", 4))
    fresh.picture()
    without.picture()
    same(followed.picture(), fresh.picture())
    for desk in (followed, without):
        desk.post(posted(on((5, 7, 1977)), hot=1, now_playing=on((5, 7, 1977))))  # the Dial's own show
    assert followed.scene.part._moon is None
    same(followed.picture(), without.picture())


def test_r7_a_venue_that_is_known_is_there_on_the_first_picture():
    at_once, settled = Paper(), Paper()
    at_once.front.post(posted(on((3, 5, 1969), ""), {5}, settled=False))
    settled.front.post(posted(on((3, 5, 1969), "Venue of 1969-03-05"), {5}))
    for stage in (at_once, settled):
        stage.run(0.01)
    assert at_once.scene.part.dialer.s.v.venue == "Venue of 1969-03-05"
    shows(at_once.g, settled.g.panel.picture)


# --- Playing -------------------------------------------------------------------------------------------------------


class HandBuilder:
    """`ui-prebuild` as the test steps it: a job is made when the test says so."""

    def __init__(self):
        self.jobs = []

    def queue(self, job):
        self.jobs.append(job)

    def step(self):
        for job in self.jobs:
            if job.missing():
                try:
                    job.build(0, {})
                except Exception:
                    pass  # the builder logs it and goes on
                job.finished.set()


def playing_desk():
    desk = Desk()
    desk.scene.builder = HandBuilder()
    return desk


def look(desk, after=0.0):
    """The picture `after` seconds from the one before."""
    desk.now += after
    desk.scene.draw()
    return desk.scene.picture


def made(monkeypatch):
    """The views a Night is made for, from now on."""
    nights, real = [], paper.adapter.Night
    monkeypatch.setattr(paper.adapter, "Night", lambda view: (nights.append(view), real(view))[1])
    return nights


def on_panel(packed, name):
    reference = Image.open(pathlib.Path(__file__).parent / "reference" / "papermoon" / "screens" / f"{name}.png")
    difference = ui_samples.compare(reference.convert("RGB"), levels(packed))
    assert difference.ok, f"{name}: {difference}"


GIZZ = dataclasses.replace(ui_samples.KG, date=(8, 16, 2024), flac=False)
PHISH = dataclasses.replace(ui_samples.PH, flac=False)
HEART = dataclasses.replace(GIZZ, date=(9, 14, 2024), fav=True)
ONE_FILE = dataclasses.replace(
    ui_samples.GD, date=(5, 10, 2024), venue="Northside Tavern, Atlanta, GA", n=1, N=1, sbd=False, kind="aud", tapes=1,
    track="Tribute: A Celebration of The Allman Brothers Band Live at Northside Tavern / Atlanta, GA on 2024-05-10")


def references():
    """name -> (the Spin, the seconds the record has turned, the seconds Playing has been up; None: until the
    sign's last line)."""
    gd = ui_samples.GD
    offline = dataclasses.replace(ui_samples.WSP, offline=True)
    return {
        "S06a-playing": (Spin(gd), 4, 0),
        "S06b-playing-sonos": (Spin(GIZZ), 4, None),
        "S06c-playing-generic": (Spin(PHISH), 4, 0),
        "S06d-playing-noband": (Spin(ui_samples.OSEES), 4, 0),
        "S06e-seek": (Spin(GIZZ, seek=(30.0, 761.0, 1082.0)), 4, 0),  # the strip at .70 of the song
        "S06f-offline": (Spin(offline), 4, 0),
        "S07a-paused": (Spin(GIZZ, state="pause"), 4, 0),
        "S07b-stopped": (Spin(gd, state="stop"), 4, 0),
        "S07c-ended": (Spin(PHISH, state="ended"), 4, 0),
        "S25a-playing-heart": (Spin(HEART), 4, 0),
        "M20-playing-flac": (Spin(dataclasses.replace(GIZZ, room="Living Room", flac=True)), 4, None),
        "M21-playing-saved": (Spin(dataclasses.replace(gd, saved=True, fav=True)), 4, None),
        "M22-playing-sixty": (Spin(dataclasses.replace(gd, n=31, N=62)), 4, 0),
        "M23-playing-one-file": (Spin(ONE_FILE), 5, 0),  # the sign's first line over the name's second page
    }


def stand_at(desk, turned, up):
    """Set the two clocks of what is on to `turned` and `up` seconds ago."""
    scene = desk.scene
    at = desk.now if scene.part.stood is None else scene.part.stood
    if up is None:
        lines = len(scene.part.night.turns)
        up = paper.motion.FIRST + (lines - 2) * paper.motion.NEXT + 1 if lines > 1 else 0
    scene.t0, scene.up = at - turned, at - up


@pytest.mark.parametrize("name, show, text", [
    ("S06g-hold", ui_samples.GD, "Random show"),
    ("S25j-hold-remove", HEART, "Remove show"),
    ("M18-hold-screen-off", GIZZ, "Screen off"),
])
def test_r21_the_hold_bar_over_playing_is_its_reference(name, show, text):
    desk = playing_desk()
    desk.post(Spin(show))
    stand_at(desk, 4, 0)
    before = look(desk).copy()
    screen = paper.Screen(desk.scene, None, "Spin")
    barred = screen.hold_bar(None, text, 0.6)
    on_panel(barred, name)
    assert screen.bar_rows == 24 and (barred.shape, barred.dtype) == ((128, 160), np.uint16)
    same(desk.scene.picture, before)  # the next picture may be made from it
    assert np.array_equal(barred[24:], core.to565(before)[24:])
    blend = Image.new("RGB", (160, 128), (40, 90, 10))
    under = screen.hold_bar(blend, text, 0.6)
    assert np.array_equal(under[24:], core.to565(np.array(blend, np.float32))[24:])


@pytest.mark.parametrize("state", ("pause", "play"), ids=("still", "moving"))
def test_r21_playing_gets_the_24_row_bar_from_the_renderer(state):
    stage = Paper()
    stage.front.post(Spin(ui_samples.GD, state=state))
    stage.run(1.0)
    stage.g.renderer.hold("Random show")
    stage.run(0.7)
    shows(stage.g, stage.scene.held(None, "Random show", 1.0))
    assert (stage.g.panel.picture[17:24] != core.to565(stage.scene.picture)[17:24]).any()
    stage.g.renderer.release()
    stage.run(0.1)
    shows(stage.g, core.to565(stage.scene.picture))
    assert not stage.g.problems


def test_r21_over_a_menu_in_the_paper_look_the_bar_is_todays():
    stage = Paper()
    stage.front.post(Spin(ui_samples.GD))
    stage.run(0.5)
    stage.front.post(plain())
    stage.run(1.0)
    sent = boxes_of(stage.g)
    stage.front.hold("Random show")
    stage.run(1.0)
    shows(stage.g, dithered(screens.hold_bar(plain().draw(), "Random show", 1.0)))
    stage.front.release()
    stage.run(0.1)
    shows(stage.g, dithered(plain().draw()))
    assert {height for _, _, _, height in sent} == {17} and not stage.g.problems


def test_r21_a_hold_with_nothing_on_is_still_drawn():
    desk = playing_desk()
    assert desk.scene.held(None, "Screen off", 0.5).shape == (128, 160)  # nothing was ever drawn
    desk.post(Spin(ui_samples.GD))
    look(desk)
    desk.scene.drop()
    assert np.array_equal(desk.scene.held(None, "Screen off", 0.5)[24:], core.to565(desk.scene.picture)[24:])


@pytest.mark.parametrize("state", ("pause", "stop", "ended"))
def test_r16_a_playing_that_stands_comes_to_rest_and_nothing_is_drawn_or_sent_after(state):
    stage = Paper()
    stage.front.post(Spin(ui_samples.GD))
    stage.run(1.0)
    stage.front.post(Spin(ui_samples.GD, state=state))
    stage.run(1.0)
    assert stage.scene.part.still and stage.g.renderer.step() is None
    pushed = stage.g.panel.picture.copy()
    frames = stage.g.renderer.stats()["animations"]["Spin"]["frames"]
    sent = boxes_of(stage.g)
    stage.run(60.0)
    assert stage.g.renderer.stats()["animations"]["Spin"]["frames"] == frames and not sent
    shows(stage.g, pushed)


@pytest.mark.parametrize("state", ("pause", "stop", "ended"))
def test_r16_play_goes_on_from_where_the_record_stood(state):
    desk = playing_desk()
    desk.post(Spin(ui_samples.GD))
    look(desk, 2.0)
    desk.post(Spin(ui_samples.GD, state=state))
    part = desk.scene.part
    lamps, pictures = [], []
    for _ in range(12):
        pictures.append(look(desk, 0.05))
        lamps.append(part._lit(desk.now))
    assert lamps[0] > lamps[4] and lamps[-1] == paper.LAMPS[state] and max(lamps) == lamps[0] and part.still
    assert look(desk, 100.0) is pictures[-1]  # not drawn again
    desk.post(Spin(ui_samples.GD))
    assert desk.now - desk.scene.t0 == pytest.approx(2.0)
    lamps = [(look(desk, 0.05), part._lit(desk.now))[1] for _ in range(12)]
    assert lamps == sorted(lamps) and lamps[0] < lamps[4] and lamps[-1] == 1.0 and not part.still
    # the record is at the angle of the seconds it has turned, not of the seconds gone by
    up = desk.now - desk.scene.up
    turn, flip = paper.motion.sign(up, len(part.night.turns))
    same(desk.scene.picture, playing(part.night, desk.now - desk.scene.t0, turn, flip, page=paper.motion.page(up)))


SAVES = {"S25g-favorite-added": "copy", "M15-favorite-audience": "audience", "S25g3-favorite-failed": "failed"}


@pytest.mark.parametrize("name", [*references(), *SAVES])
def test_r15_every_playing_state_is_its_reference_on_the_panel(name):
    request, turned, up = (Spin(ui_samples.GD), 4, 0) if name in SAVES else references()[name]
    stage = Paper()
    stage.scene.builder = HandBuilder()
    stage.front.post(request)
    stage.run(0.01)
    ago = 0.8 if name in SAVES else 0.0  # how far into the saving notice the reference was drawn
    stand_at(types.SimpleNamespace(scene=stage.scene, now=stage.g.clock() + ago), turned, up)
    if name in SAVES:
        about = "failed" if SAVES[name] == "failed" else states.SAVED_HINTS[SAVES[name]]
        if about != "failed":  # the hold on YEAR that asked for the save: its job cuts the postmark
            stage.front.hold(SAVE_HOLD)
            stage.scene.builder.step()
            stage.front.release()
        stage.front.post(Static("Notice", lambda: None, about=about))
        stage.g.clock.advance(ago)
    else:
        if name == "M23-playing-one-file":  # its song has been on longer than Playing: no post says that
            stage.scene.part._song_after = -paper.motion.PAGE
        stage.front.post(request)  # a picture that stands is drawn again only for a post
    stage.g.renderer.step()
    assert not stage.g.problems
    on_panel(stage.g.panel.picture, name)


@pytest.mark.parametrize("request_, sign, song, lamp", [
    (Spin(GIZZ, state="pause", seek=(30.0, 761.0, 1082.0)), "+30 sec", "12:41 of 18:02", 0.38),
    (Spin(dataclasses.replace(GIZZ, offline=True), seek=(30.0, 761.0, 1082.0)), "+30 sec", "12:41 of 18:02", 1.0),
    (Spin(dataclasses.replace(GIZZ, offline=True), state="pause"), "Paused", None, 0.38),
], ids=("seek before paused", "seek before offline", "paused before offline"))
def test_r15_of_two_states_at_once_the_first_of_the_table_is_drawn(request_, sign, song, lamp):
    desk = playing_desk()
    desk.post(request_)
    stand_at(desk, 4, 0)
    _, picture = drawn(desk)
    frac = 761.0 / 1082.0 if song else None
    same(picture, playing(night_on(desk), 4.0, notice=sign, foot=song, lamp=lamp, frac=frac))
    loser = "Offline. Waiting." if request_.show.offline else "Paused"
    assert (picture != playing(night_on(desk), 4.0, notice=loser, lamp=lamp)).any()


def test_r15_every_state_is_reached_by_what_the_controller_posts():
    rig = FlowRig().start_show()
    desk = playing_desk()

    def heard():
        assert isinstance(rig.last, Spin)
        desk.now = rig.clock()
        desk.post(rig.last)
        part = desk.scene.part
        look(desk)
        return paper._row(part.night.v, part.state, part.seek)

    rig.clock.advance(2)
    rig.ctl.on_position(2.0, 200.0, rig.clock())
    rig.ctl.step()  # the landing is over: Playing is posted
    assert heard() == (1.0, None, None, None, None) and not desk.scene.part.still
    rig.clock.advance(8)
    rig.ctl.on_position(20.0, 200.0, rig.clock())
    rig.hold("ffwd")
    assert heard() == (1.0, "+30 sec", "0:50 of 3:20", None, 0.25)
    rig.ctl.call_done("seek")  # the player is free again, so a standing position counts
    rig.after(2)
    rig.ctl.on_position(52.0, 200.0, rig.clock())
    assert heard()[1:3] == (None, None)
    rig.after(5)  # the position has not moved
    assert rig.last.show.offline and heard()[1] == "Offline. Waiting." and not desk.scene.part.still
    rig.ctl.on_position(53.0, 200.0, rig.clock())
    rig.after(2)
    assert heard()[1] is None
    rig.press("play_pause")
    assert heard() == (0.38, "Paused", None, None, None)
    rig.press("stop")
    assert heard() == (0.0, "Stopped", "PLAY starts over", 1, 0.0)
    rig.press("play_pause")
    assert heard()[:2] == (1.0, None)
    rig.ctl.on_ended()
    assert heard() == (0.0, "The end", "PLAY to hear it again", len(FLOW_TITLES), 1.0)
    look(desk, 1.0)
    assert desk.scene.part.still


def test_r15_a_seek_with_no_length_known_says_the_place_alone():
    assert paper._row(paper.view_of(ui_samples.GD), "play", (-15.0, 65.4, None)) == (1.0, "-15 sec", "1:05", None, None)


def test_r17_progress_and_skips_make_no_night(monkeypatch):
    desk = playing_desk()
    desk.post(Spin(ui_samples.GD))
    look(desk)
    night, nights = desk.scene.part.night, made(monkeypatch)
    for i in range(1000):
        desk.post(Spin(dataclasses.replace(ui_samples.GD, frac=i / 1000)))
    for n in range(1, 23):
        desk.post(Spin(dataclasses.replace(ui_samples.GD, n=n, track=f"Song {n}", frac=0, fav=n % 2 == 0)))
    look(desk, 1 / 30)
    assert not nights and not desk.scene.builder.jobs and desk.scene.part.night is night
    assert (night.v.n, night.v.track, night.v.kept) == (22, "Song 22", True)


def stage_alone(picture):
    """A picture of Playing without the song at the lower left and the strip at the foot, which do follow the player:
    what is left holds the record, the sign and the weather."""
    left = picture[:105].copy()
    left[86:, :100] = 0
    return left


def test_r17_through_the_controller_skips_and_progress_move_neither_record_sign_nor_weather(monkeypatch):
    """One Controller posts; the disturbed screen gets every post, the calm one only the first. Both are drawn at
    the same moments of the same clock.

    1. A show starts and the landing is over: both screens get the same Playing.
    2. Six skips forward and six back, as fast as a thumb goes, so the player is asked once for where it ended.
    3. A thousand readings of the player's place, each a post for the strip.

    rig (Controller) -> disturbed desk: every Spin
    rig (Controller) -> calm desk: the first Spin only
    """
    rig = FlowRig(ui_settings.Settings(visuals=False)).start_show()
    rig.after(2.0)  # the landing is over: Playing is posted
    disturbed, calm = playing_desk(), playing_desk()
    disturbed.now = calm.now = rig.clock()
    for desk in (disturbed, calm):
        desk.post(rig.last)
        look(desk)
    clocks = disturbed.scene.t0, disturbed.scene.up, disturbed.scene.part.night
    nights, taken = made(monkeypatch), len(rig.renderer.posts)

    def feed():
        nonlocal taken
        new = rig.renderer.requests()[taken:]
        taken += len(new)
        for request in new:
            assert isinstance(request, Spin)
            disturbed.post(request)
            assert (disturbed.scene.t0, disturbed.scene.up, disturbed.scene.part.night) == clocks
        return len(new)

    def compare():
        disturbed.now = calm.now = rig.clock()
        a, b = drawn(disturbed)[1], drawn(calm)[1]
        same(stage_alone(a), stage_alone(b))
        return (a != b).any()

    songs, moved = [], []
    for control in ["ffwd"] * 6 + ["rewind"] * 6:
        rig.clock.advance(0.1)
        rig.press(control)
        feed()
        songs.append(disturbed.scene.part.night.v.n)
        moved.append(compare())
    assert max(songs) == len(FLOW_TITLES) and songs[-1] < max(songs) and any(moved)  # the skips did reach the screen
    rig.after(1.0)
    rig.ctl.call_done("jump_to")
    posts = 0
    for i in range(1000):
        rig.clock.advance(1.05)
        rig.ctl.on_position(1.0 + i, 2000.0, rig.clock())
        rig.ctl.step()
        posts += feed()
        if i % 50 == 0:
            compare()
    assert posts >= 1000 and compare()  # the strip has gone on
    assert not nights and not [job for job in disturbed.scene.builder.jobs if job.kind == "stage"]


def test_r15_a_new_song_starts_at_its_first_page():
    desk = playing_desk()
    desk.post(Spin(ONE_FILE))
    look(desk, 7.0)
    assert paper.motion.page(desk.now - desk.scene.up - desk.scene.part._song_after) == 1
    desk.post(Spin(dataclasses.replace(ONE_FILE, track="Another")))
    assert paper.motion.page(desk.now - desk.scene.up - desk.scene.part._song_after) == 0


def test_r17_another_show_takes_over_when_its_stage_is_made():
    desk = playing_desk()
    desk.post(Spin(ui_samples.GD))
    old = look(desk, 1.0).copy()
    night, up = desk.scene.part.night, desk.scene.up
    desk.post(Spin(PHISH))
    assert [job.kind for job in desk.scene.builder.jobs] == ["stage"]
    assert look(desk).shape == old.shape and desk.scene.part.night is night and desk.scene.up == up
    desk.scene.builder.step()
    look(desk, 0.1)
    assert desk.scene.part.night is desk.scene.builder.jobs[0].result is desk.scene.kept_night
    assert desk.scene.t0 == desk.scene.up == desk.now


@pytest.mark.parametrize("fails", (False, True), ids=("late", "failed"))
def test_r17_a_stage_that_is_late_or_fails_is_made_on_the_spot(monkeypatch, fails):
    desk = playing_desk()
    desk.post(Spin(ui_samples.GD))
    look(desk)
    if fails:
        monkeypatch.setattr(paper, "_made_stage", lambda view: 1 / 0)
    desk.post(Spin(PHISH))
    nights = made(monkeypatch)
    if fails:
        desk.scene.builder.step()
        look(desk, 0.05)
    else:
        look(desk, 0.99)
        assert not nights
        desk.post(Spin(ui_samples.OSEES))  # a newer one does not start the second over
        look(desk, 0.02)
        assert [job.cancelled for job in desk.scene.builder.jobs] == [True, True]
    want = "Phish" if fails else "Osees"
    assert [view.code for view in nights] == [want] and desk.scene.part.night.v.code == want
    assert desk.scene.up == desk.now


def test_r17_another_speaker_keeps_the_show_where_it_is():
    desk = playing_desk()
    desk.post(Spin(GIZZ))
    look(desk, 2.0)
    night, clocks = desk.scene.part.night, (desk.scene.t0, desk.scene.up)
    desk.post(Spin(dataclasses.replace(GIZZ, room="Office", n=4)))
    assert desk.scene.part.night is night and (night.v.n, night.v.room) == (4, GIZZ.room)
    desk.scene.builder.step()
    look(desk, 0.1)
    assert desk.scene.part.night is not night and desk.scene.part.night.v.room == "Office"
    assert (desk.scene.t0, desk.scene.up) == clocks


def test_r22_a_stage_no_longer_wanted_is_not_made():
    desk = playing_desk()
    desk.post(Spin(ui_samples.GD))
    desk.post(Spin(PHISH))
    desk.post(Spin(ui_samples.GD))
    desk.post(Spin(PHISH))
    desk.scene.drop()
    assert [job.cancelled for job in desk.scene.builder.jobs] == [True, True]


def test_r25_playing_comes_back_on_the_night_it_had(monkeypatch):
    desk = playing_desk()
    desk.post(Spin(ui_samples.GD))
    look(desk)
    night = desk.scene.part.night
    desk.scene.drop()
    nights = made(monkeypatch)
    desk.post(Spin(dataclasses.replace(ui_samples.GD, n=13)))
    assert not nights and desk.scene.part.night is night and night.v.n == 13
    desk.scene.drop()
    desk.post(Spin(PHISH))  # with nothing on there is nothing to show while a job runs
    assert [view.code for view in nights] == ["Phish"] and not desk.scene.builder.jobs


# --- The flight and the landing ------------------------------------------------------------------------------------

# the show flown to, at its start as it is when the sound has just come
FAR = on((8, 16, 1981), "The Other Hall, Boston, MA", frac=0.0)
OFFICE = dataclasses.replace(FAR, room="Office")  # the same show on another stage


@pytest.fixture
def unslept(monkeypatch):
    """`Trip.prepare` rests between its pieces; the test waits for nothing."""
    monkeypatch.setattr(paper.trip, "time", types.SimpleNamespace(sleep=lambda seconds: None))


def asked(show=FAR):
    """What a flight's post says of the show it is to."""
    return ShowView(show.collection, show.date, venue=show.venue)


def flying(desk=None, show=FAR):
    desk = desk or playing_desk()
    desk.post(Travel(asked(show), 1977))
    look(desk)
    return desk, desk.scene.part


def passes(desk, seconds, step=0.1, made=True):
    """Pictures for `seconds`, one every `step`; with `made`, ui-prebuild gets to its jobs after each."""
    end = desk.now + seconds
    while desk.now < end - 1e-6:
        look(desk, min(step, end - desk.now))
        if made:
            desk.scene.builder.step()


def comes_down(desk, part, made=True):
    """Pictures until the flight has decided when it lands: the frame."""
    for _ in range(100):
        passes(desk, 0.1, made=made)
        if part.land is not None:
            return part.land
    pytest.fail("never came down")


def trip_of(show, part, days=(), counts=None, label=None):
    """A fresh Trip to `show`, to say what `part` should have drawn."""
    night = paper.adapter.stage(paper.view_of(show))
    paper._lay_far_town(night)  # as the part has it; the hand-over test holds it against Playing
    return paper.trip.Trip(night, datetime.date.today().year, days, counts, label)


@pytest.mark.parametrize("load", [0.2, 1.3, 5, 60])
def test_r11_the_flight_lasts_as_long_as_the_load(load, unslept, monkeypatch):
    trips, real = [], paper.trip.Trip
    monkeypatch.setattr(paper.trip, "Trip", type("Counted", (real,), {
        "__init__": lambda self, st, *args: (trips.append(st.v.date), real.__init__(self, st, *args))[1]}))
    desk = playing_desk()
    desk.post(Spin(BARTON))
    look(desk)
    start = desk.now
    desk.post(Travel(asked(), 1977))
    part = desk.scene.part
    passes(desk, load, step=min(0.5, load))
    assert desk.scene.part is part and part.moving and not part.still and part.land is None
    assert desk.scene.night is part.trip.st and not part.trip.counts  # from Playing there is no street
    desk.post(Landing(FAR))
    land = comes_down(desk, part)
    assert land == pytest.approx(max(24, (desk.now - start) * 20))  # frames are the clock's, however many were drawn
    assert paper.trip.Trip.length(land) == land + 41 >= 24 + 41  # twentieths of a second
    end = start + (land + 41) / 20
    passes(desk, end - desk.now - 0.05)
    while desk.scene.part is part:
        before, last = desk.now, desk.scene.picture.copy()
        passes(desk, 1 / 30)
    assert before < end <= desk.now + 1e-6
    scene = desk.scene
    built = sum(1 for job in scene.builder.jobs if job.kind == "stage")
    assert len(trips) == 1 + built  # the flight's one, and the one the job draws the pieces with

    # no cut: no more between the two than between Playing's own two pictures of these moments
    def step(a, b):
        return float(np.abs(a - b).sum())

    own = step(playing(part.trip.st, before - start), playing(part.trip.st, desk.now - start))
    assert step(last, scene.picture) <= own + 1
    assert scene.part.kind == "playing" and scene.night is part.trip.st and scene.night.v == paper.view_of(FAR)
    assert (scene.t0, scene.up) == (start, desk.now) and scene.kept_night is scene.night


@pytest.mark.parametrize("trip_asked, label", [(Travel(asked(), 1968), None),
                                               (RandomTrip(asked(), (1968, 1969)), "Random show")])
def test_r11_the_street_of_the_dial_that_was_on_falls_away(trip_asked, label, unslept):
    desk = playing_desk()
    desk.post(posted())
    look(desk)
    desk.post(trip_asked)
    start, part = desk.now, desk.scene.part
    for i in (3, 8, 30):
        desk.now = start + i / 20
        picture = look(desk)
        same(picture, trip_of(asked(), part, MAY77, YEARS, label).frame((desk.now - start) * 20))
    desk.now = start + 3 / 20
    assert (look(desk) != trip_of(asked(), part, label=label).frame((desk.now - start) * 20)).any()


def test_r13_a_second_post_of_the_flight_changes_nothing_and_another_show_starts_again(unslept):
    desk = playing_desk()
    desk.post(posted())
    look(desk)
    desk, part = flying(desk)
    passes(desk, 0.6, made=False)
    desk.post(Travel(asked(), 1977))
    assert desk.scene.part is part and part.trip.counts
    other = on((2, 3, 1978))
    desk.post(Travel(asked(other), 1981))
    assert desk.scene.part is not part and not desk.scene.part.trip.counts
    assert [job.cancelled for job in desk.scene.builder.jobs] == [True]
    assert desk.scene.part.trip.st.v.date == other.date


def test_r22_the_stage_is_asked_for_a_moment_into_the_flight(unslept):
    desk, part = flying()
    passes(desk, 0.4, made=False)
    assert not desk.scene.builder.jobs
    passes(desk, 0.1, made=False)
    assert len(desk.scene.builder.jobs) == 1
    desk.post(Landing(FAR))  # the same stage: the job that is out will do
    assert len(desk.scene.builder.jobs) == 1 and not desk.scene.builder.jobs[0].cancelled

    desk, part = flying()
    desk.post(Landing(FAR))
    assert len(desk.scene.builder.jobs) == 1  # the sound was sooner


def test_r14_a_landing_on_another_stage_gets_it_when_it_comes_down(unslept):
    desk, part = flying()
    passes(desk, 2.0, made=False)
    old = part.trip.st
    desk.post(Landing(OFFICE))
    first, second = desk.scene.builder.jobs
    assert first.cancelled and not second.cancelled and part.trip.st is old
    comes_down(desk, part)
    assert part.trip.st is second.result and desk.scene.night is second.result is not old
    assert second.result.v == paper.view_of(OFFICE)


@pytest.mark.parametrize("show", [FAR, OFFICE], ids=["same stage", "another stage"])
@pytest.mark.parametrize("how", ["made", "late", "failed"])
def test_r14_a_stage_that_is_late_or_failed_is_drawn_live(show, how, unslept, monkeypatch):
    if how == "failed":
        monkeypatch.setattr(paper.trip.Trip, "prepare", lambda self: 1 / 0)
    desk, part = flying()
    start = desk.now
    passes(desk, 2.0, made=how != "late")
    posted_at = desk.now
    desk.post(Landing(show))
    if how == "late":
        passes(desk, 4.9, made=False)
        assert part.land is None
    comes_down(desk, part, made=how != "late")
    if how == "late":
        assert 5 <= desk.now - posted_at < 5.2
    else:
        assert desk.now - posted_at < 0.3
    land = part.land
    desk.now = start + (land + 33) / 20  # the record is down, the words and the strip are on
    picture = look(desk)
    monkeypatch.undo()
    same(picture, trip_of(show, part).frame((desk.now - start) * 20, land))
    desk.now = start + paper.trip.Trip.length(land) / 20
    look(desk, 0.1)
    assert desk.scene.part.kind == "playing" and desk.scene.night.v == paper.view_of(show)


def test_r25_a_landing_with_no_flight_on_flies_without_a_street(unslept):
    desk = playing_desk()
    desk.post(posted())
    look(desk)
    desk, part = flying(desk)
    passes(desk, 0.6, made=False)
    desk.scene.drop()  # in the middle of the flight
    assert desk.scene.builder.jobs[0].cancelled
    desk.post(Landing(FAR))
    landing = desk.scene.part
    assert landing is not part and landing.kind == "flight" and not landing.trip.counts
    assert len(desk.scene.builder.jobs) == 2
    assert comes_down(desk, landing) == 24


def test_r13_the_same_landing_again_goes_on_and_another_show_s_starts_again(unslept):
    desk, part = flying()
    desk.post(Landing(FAR))
    landed = part.landed
    passes(desk, 1.0, made=False)
    desk.post(Landing(FAR))
    assert desk.scene.part is part and part.landed == landed and len(desk.scene.builder.jobs) == 1
    other = on((2, 3, 1978))
    desk.post(Landing(other))
    assert desk.scene.part is not part and desk.scene.part.of == (other.collection, other.date)
    assert desk.scene.builder.jobs[0].cancelled


@pytest.mark.parametrize("before", [0.6, 2.0], ids=["before the stage", "on the stage"])
def test_r13_a_song_that_plays_on_leaves_the_landing_be(before, unslept):
    desk, part = flying()
    start = desk.now
    desk.post(Landing(FAR))
    passes(desk, before)
    said = dataclasses.replace(FAR, n=13, track="Fire on the Mountain")
    desk.post(Spin(said))
    assert desk.scene.part is part
    passes(desk, 2.8 - before)
    assert desk.scene.part is part and part.trip.st.v == paper.view_of(said)
    same(desk.scene.picture, trip_of(said, part).frame((desk.now - start) * 20, part.land))


@pytest.mark.parametrize("state, seek", [("pause", None), ("stop", None), ("ended", None), ("play", (30, 40, 200))])
def test_r13_anything_but_playing_on_cuts_to_playing(state, seek, unslept):
    desk, part = flying()
    desk.post(Landing(FAR))
    passes(desk, 0.6, made=False)
    desk.post(Spin(FAR, state, seek))
    playing_part = desk.scene.part
    assert (playing_part.kind, playing_part.state, playing_part.seek) == ("playing", state, seek)
    assert playing_part.night.v == paper.view_of(FAR) and (desk.scene.t0, desk.scene.up) == (desk.now, desk.now)
    assert desk.scene.builder.jobs[0].cancelled


def test_r13_what_ends_a_flight_cancels_its_stage(unslept):
    for ends, kind in ((Spin(FAR), "playing"), (Spin(PHISH), "playing"), (posted(), "dial")):
        desk, part = flying()  # the sound is not ready yet, so playing of this show cuts too
        passes(desk, 0.6, made=False)
        desk.post(ends)
        assert desk.scene.part.kind == kind and desk.scene.builder.jobs[0].cancelled
        look(desk, 0.1)


@pytest.mark.parametrize("show", [FAR, dataclasses.replace(FAR, date=(1, 7, 1978), n=13, N=20, fav=True)],
                         ids=["summer", "winter"])
@pytest.mark.parametrize("how", ["made", "late", "failed"])
def test_r11_playing_takes_over_from_the_landing_without_a_cut(show, how, unslept, monkeypatch):
    if how == "failed":
        monkeypatch.setattr(paper.trip.Trip, "prepare", lambda self: 1 / 0)
    # The fullest shelf there is: the street, the label and every piece of the landing
    desk = playing_desk()
    desk.post(posted())
    look(desk)
    desk.post(RandomTrip(asked(show), (1968, 1969)))
    part, start = desk.scene.part, desk.now
    passes(desk, 0.4, made=how != "late")
    desk.post(Landing(show))
    comes_down(desk, part, made=how != "late")
    passes(desk, 1.5, made=how != "late")
    assert ("rise", "far", 0.0) in part.trip.st.shelf.have and len(part.trip.st.shelf.have) < 32  # none went
    before = after = None
    while after is None:
        picture = look(desk, 1 / 30).copy()
        if desk.scene.part is part:
            before, at = picture, desk.now - start
        else:
            after = picture

    def step(a, b):
        return float(np.abs(a - b).sum())

    # No more than between Playing's own two pictures of these moments. Other neighbours of it differ by more or less
    # as the record turns, too widely to tell a jump from a turn.
    own = step(playing(part.trip.st, at), playing(part.trip.st, desk.now - start))
    assert step(before, after) <= own + 1


def test_r3_a_landing_and_playing_taken_in_one_round_still_lands(unslept):
    stage = Paper()
    stage.scene.builder = HandBuilder()
    stage.front.post(Travel(asked(), 1977))
    stage.run(1.0)
    stage.front.post(Landing(FAR))
    stage.front.post(Spin(FAR))
    stage.run(0.2)
    assert stage.scene.part.kind == "flight" and stage.scene.part.landed is not None
    stage.scene.builder.step()
    stage.run(4.0)  # past the hand-over, where the landing's `after` takes no message
    assert stage.scene.part.kind == "playing" and not stage.g.problems
    last = stage.g.panel.picture.copy()
    stage.run(1.0)
    assert (stage.g.panel.picture != last).any() and not stage.g.problems


# --- saving a show -------------------------------------------------------------------------------------------------

COPY, STREAMS = (states.SAVED_HINTS[hint] for hint in ("copy", "streams"))
SAVE_HOLD = "HOLD: SAVE SHOW"


def save(desk, about, ago=0.0):
    """Post the saving notice, `ago` seconds before now."""
    message = paper.Message("saving", Static("Notice", lambda: None, about=about), "Notice", desk.now - ago)
    desk.scene.put(message)
    desk.scene.take(message)


def drawn(desk, turned=None):
    """The picture at this very moment. `turned`: how long Playing's record has turned, with Playing just up."""
    if turned is not None:
        stand_at(desk, turned, 0)
    packed, _ = desk.scene.draw()
    return packed, desk.scene.picture.copy()


def night_on(desk):
    part = desk.scene.part
    return part.dialer.now["st"] if part.kind == "dial" else part.night


def on_screen(kind, show=ui_samples.GD, mark=True, **state):
    """A desk with Playing or the Dial drawn once, and, with `mark`, the postmark on its shelf as after a hold."""
    desk = playing_desk()
    desk.post(Spin(show, **state) if kind == "playing" else posted(hot=1))
    look(desk, 1 / 30)
    if mark:
        favorites.prepare(night_on(desk))
    return desk


@pytest.fixture
def cuts(monkeypatch):
    """The names of the threads that cut a postmark, from now on."""
    threads, real = [], favorites.postmark_mask

    def cut(st):
        threads.append(threading.current_thread().name)
        return real(st)

    monkeypatch.setattr(favorites, "postmark_mask", cut)
    return threads


@pytest.mark.parametrize("hint", states.SAVED_HINTS.values())
def test_r19_each_hint_is_the_song_line_on_both_screens(hint):
    desk = on_screen("playing")
    save(desk, hint, ago=0.8)
    packed, _ = drawn(desk, turned=4)
    assert np.array_equal(packed, core.to565(favorites.saving_playing(night_on(desk), 0.8, 4.0, hint)))
    desk = on_screen("dial")
    save(desk, hint, ago=0.8)
    packed, _ = drawn(desk)
    want = favorites.saving_dial(night_on(desk), 0.8, MAY77, YEARS, hint, hot=1)
    assert ui_samples.compare(levels(core.to565(want)), levels(packed)).ok


def test_r19_with_no_hint_the_song_line_stays():
    desk = on_screen("playing")
    save(desk, "", ago=0.8)
    _, picture = drawn(desk, turned=4)
    same(picture, favorites.saving(night_on(desk), 0.8, lambda **kw: playing(night_on(desk), 4.0,
                                                                             notice=favorites.ADDED, **kw)))


def test_r22_holding_year_cuts_the_postmark_on_ui_prebuild(cuts):
    stage = Paper()
    stage.scene.builder = prebuild.Builder(90)
    try:
        stage.front.post(Spin(ui_samples.GD))
        stage.run(0.5)
        stage.front.hold(SAVE_HOLD)
        job = stage.front._mark[0]
        assert job.finished.wait(20) and not job.failed
        stage.run(0.45)
        stage.front.release()
        stage.front.post(Static("Notice", lambda: None, about=COPY))
        for _ in range(8):  # down, landed, flying and a heart
            stage.run(0.25)
        assert cuts == ["ui-prebuild"] and not stage.g.problems
    finally:
        stage.scene.builder.stop()


@pytest.mark.parametrize("held, cancelled", [(0.0, True), (0.2, True), (0.45, False)])
def test_r19_a_hold_let_go_early_lets_the_job_go(held, cancelled):
    front, renderer = recorded()
    front.scene.builder, front.scene.night = HandBuilder(), object()
    clock = front._clock
    front.post(Spin(ui_samples.GD))
    front.hold(SAVE_HOLD)
    clock.now += held
    front.release()
    assert [job.cancelled for job in front.scene.builder.jobs] == [cancelled]
    assert [name for name, _ in renderer.calls][-2:] == ["hold", "release"]


@pytest.mark.parametrize("before, text", [(Spin(ui_samples.GD), "Random show"), (plain(), SAVE_HOLD),
                                          (None, SAVE_HOLD)], ids=("other-hold", "menu", "asleep"))
def test_r22_no_postmark_is_asked_for_without_a_save_hold_on_a_paper_screen(before, text):
    front, renderer = recorded()
    front.scene.builder, front.scene.night = HandBuilder(), object()
    front.post(before or Spin(ui_samples.GD))
    if before is None:
        front.sleep()
    front.hold(text)
    front.release()
    assert not front.scene.builder.jobs and ("hold", text) in renderer.calls


def underneath(desk, s, hint=COPY):
    """The notice over Playing without a postmark, as it is to look `s` seconds in."""
    flip = min(1.0, (s + 0.034) / 0.23, max(0.0, (2.0 - s) / 0.23))
    return playing(night_on(desk), 4.0, notice=favorites.ADDED, foot=hint, date=True, kept=s >= favorites.HOME,
                   heart_r=5.2, flip=flip)


@pytest.mark.parametrize("kind", ["playing", "dial"])
def test_r19_without_a_postmark_the_heart_comes_on_and_nothing_is_cut(kind, cuts):
    for s in (0.05, 0.8, 1.4, 1.8):
        desk = on_screen(kind, mark=False)
        save(desk, COPY, ago=s)
        # the Dial's record turns with its count of pictures, which the drawing itself moves on
        turned = desk.dialer.t if kind == "dial" else None
        _, picture = drawn(desk, turned=4 if kind == "playing" else None)
        if kind == "playing":
            same(picture, underneath(desk, s))
        else:
            desk.dialer.t = turned
            same(picture, desk.dialer.frame(0.0, say_over=(favorites.ADDED, COPY), date=True, kept=s >= favorites.HOME,
                                            heart_r=5.2))
    assert not cuts


@pytest.mark.parametrize("comes, used", [(0.8, True), (1.3, False)])
def test_r19_a_postmark_that_comes_before_it_would_fly_is_used(comes, used, cuts):
    desk = on_screen("playing", mark=False)
    save(desk, COPY, ago=0.5)
    drawn(desk, turned=4)
    desk.now += comes - 0.5
    favorites.prepare(night_on(desk))
    _, picture = drawn(desk, turned=4)
    assert np.array_equal(picture, underneath(desk, comes)) is not used
    if used:
        same(picture, favorites.saving_playing(night_on(desk), comes, 4.0, COPY))
    assert len(cuts) == 1  # the one the test asked for


@pytest.mark.parametrize("kind", ["playing", "dial"])
def test_r19_a_shelf_emptied_in_the_notice_does_not_cut_again(kind, cuts):
    desk = on_screen(kind)
    save(desk, COPY, ago=0.5)
    drawn(desk)
    for _ in range(14):  # through the flight and the heart
        night_on(desk).shelf = core.Shelf(32)
        look(desk, 0.1)
    assert len(cuts) == 1


def test_r19_a_new_song_count_and_a_new_small_moon_keep_the_postmark(cuts):
    desk = on_screen("playing")
    night = night_on(desk)
    desk.post(Spin(dataclasses.replace(ui_samples.GD, N=23)))
    assert desk.scene.part.night is night and "postmark" in night.shelf.have
    desk = on_screen("dial")
    night = night_on(desk)
    desk.post(posted(hot=1, now_playing=ui_samples.WSP))
    assert "postmark" in night.shelf.have and len(cuts) == 2


@pytest.mark.parametrize("request_", [Travel(asked(), 1977), Landing(FAR)], ids=("flight", "landing"))
def test_r19_a_saving_notice_cuts_a_flight_to_playing_of_its_show(request_, unslept):
    desk, part = flying()
    if isinstance(request_, Landing):
        desk.post(request_)
    passes(desk, 0.6, made=False)  # its stage has been asked for
    save(desk, COPY, ago=0.8)
    playing_part = desk.scene.part
    assert playing_part.kind == "playing" and part is not playing_part and desk.scene.builder.jobs[0].cancelled
    assert (desk.scene.show.date, desk.scene.state) == (FAR.date, "play")
    _, picture = drawn(desk, turned=4)
    same(picture, underneath(desk, 0.8))


@pytest.mark.parametrize("before, kind", [(Spin(ui_samples.GD), "playing"), (posted(hot=1), "dial"),
                                          (Travel(asked(), 1977), "playing")], ids=("playing", "dial", "flight"))
def test_r25_with_nothing_on_the_last_screen_comes_first(before, kind, unslept):
    desk = playing_desk()
    desk.post(before)
    look(desk)
    desk.scene.drop()
    save(desk, "failed", ago=0.8)
    assert desk.scene.part.kind == kind
    drawn(desk)


def test_r19_the_heart_stays_and_the_next_notice_starts_clean():
    desk = on_screen("playing")
    save(desk, COPY)
    stand_at(desk, 4, 0)
    before = look(desk, 2.0).copy()
    desk.post(Spin(dataclasses.replace(ui_samples.GD, fav=True)))
    after = look(desk)
    same(before[:26, :34], after[:26, :34])
    save(desk, "failed", ago=0.8)
    _, picture = drawn(desk, turned=4)
    same(picture, playing(night_on(desk), 4.0, notice="Couldn't add it"))
    save(desk, COPY, ago=0.8)
    _, picture = drawn(desk, turned=4)
    same(picture, favorites.saving_playing(night_on(desk), 0.8, 4.0, COPY))


@pytest.mark.parametrize("about", [COPY, "failed"], ids=("added", "failed"))
def test_r19_a_paused_show_moves_for_the_notice_and_is_still_again_after(about):
    stage = Paper()
    stage.scene.builder = HandBuilder()
    stage.front.post(Spin(ui_samples.GD, state="pause"))
    stage.run(1.0)
    rested = stage.g.panel.picture.copy()
    lamp = stage.scene.part._lit(stage.g.clock())
    stage.front.post(Static("Notice", lambda: None, about=about))
    stage.run(0.3)
    assert (stage.g.panel.picture != rested).any() and stage.scene.part._lit(stage.g.clock()) == lamp == 0.38
    stage.run(2.0)
    assert stage.scene.part.still and stage.g.renderer.step() is None
    stage.front.post(Spin(dataclasses.replace(ui_samples.GD, fav=True), state="pause"))
    stage.run(1.0)
    assert stage.scene.part.still and stage.g.renderer.step() is None and not stage.g.problems


def test_r19_the_dials_two_drawings_of_one_picture_pass_the_time_once(monkeypatch):
    desk = on_screen("dial")
    save(desk, COPY, ago=0.5)
    look(desk)  # the mark is seen on the shelf before it flies
    steps, real = [], desk.dialer.frame
    monkeypatch.setattr(desk.dialer, "frame", lambda dt, **kw: (steps.append(dt), real(dt, **kw))[1])
    desk.now += 0.8
    look(desk, 0.1)
    steps[0] -= 16.0  # the twentieths that passed without a picture
    assert steps == [pytest.approx(2.0), 0.0]
    del steps[:]
    desk.post(posted(hot=1))
    look(desk, 0.1)
    assert len(steps) == 1 and steps[0] > 0


# --- the art and what is made ahead for it -------------------------------------------------------------------------

GD = ui_samples.GD


def kinds_of(desk):
    return [job.kind for job in desk.scene.builder.jobs]


def resting(show=GD, seconds=2.0, made=True):
    """A desk whose Playing has been up long enough to ask for what is wanted next; with `made`, that is made."""
    desk = playing_desk()
    desk.post(Spin(show))
    look(desk)
    look(desk, seconds)
    if made:
        desk.scene.builder.step()
    return desk


def turned_on(show=GD):
    """A desk with the rose on and open, and the time of its own that it shows."""
    desk = resting(show)
    desk.post(Opening(show))
    look(desk)
    look(desk, 1.0)
    return desk


def open_rose(part, seconds):
    """The scene that `part` shows, `seconds` after it has opened, as a scene made here for the show's night draws
    it: not the one on screen, which may be of another show."""
    # Poured paint depends on the pictures drawn before, which a scene made here has not drawn: it cannot be
    # compared this way, and no caller shows it
    assert part.shown != "liquid"
    return paper.program.make(part.shown, night_mod.Night(part.under.night.v)).draw(6.0 + seconds)


def test_r22_the_dial_and_then_the_rose_are_asked_for_a_moment_into_playing():
    desk = playing_desk()
    desk.post(Spin(GD))
    look(desk)
    look(desk, 1.1)
    assert kinds_of(desk) == []
    look(desk, 0.2)
    look(desk, 1.0)
    assert kinds_of(desk) == ["dial", "rose"]
    paused = playing_desk()
    paused.post(Spin(GD, state="pause"))
    look(paused)
    look(paused, 5.0)
    assert kinds_of(paused) == []


@pytest.mark.parametrize("leaves", ("another show", "a drop"))
def test_r22_what_is_not_made_yet_is_cancelled_when_its_show_is_left(leaves):
    desk = resting(made=False)
    if leaves == "a drop":
        desk.scene.drop()
    else:
        desk.post(Spin(PHISH))
    assert [job.cancelled for job in desk.scene.builder.jobs[:2]] == [True, True]


def test_r20_a_made_rose_stays_over_a_drop_and_a_pause_and_is_not_made_again():
    desk = resting()
    desk.post(Spin(GD, state="pause"))
    look(desk, 0.1)
    desk.scene.drop()
    desk.post(Ambient(GD))
    picture = look(desk, 0.1)
    assert kinds_of(desk) == ["dial", "rose"]
    same(picture, desk.scene.part.rose.draw(6.0))  # after a menu it is a cut: no record


def test_r22_a_dial_over_playing_is_the_one_made_ahead_and_is_used_once():
    desk = resting()
    ahead = desk.scene.builder.jobs[0].result
    desk.post(posted(hot=1))
    assert desk.dialer is ahead
    desk.post(Spin(GD))
    look(desk, 0.1)
    look(desk, 2.0)
    assert kinds_of(desk) == ["dial", "rose", "dial"]


def test_r20_a_rose_that_fails_leaves_playing_and_is_not_asked_for_again(monkeypatch):
    monkeypatch.setattr(paper, "_bloom", lambda look_: 1 / 0)
    desk = resting()
    desk.post(Opening(GD))
    look(desk, 0.1)
    part = desk.scene.part
    assert part.rose is None and not part.moving and part.watch is None
    same(desk.scene.picture, part.under.picture(desk.now))
    desk.post(Ambient(GD))
    look(desk, 3.0)
    assert kinds_of(desk) == ["dial", "rose"]


def test_r20_the_record_opens_onto_the_rose(monkeypatch):
    desk = resting()
    desk.post(Opening(GD))
    first = look(desk).copy()
    part, since = desk.scene.part, desk.now
    shown = open_rose(part, 0.0)
    half = look(desk, 0.3)
    p, turn = paper.motion.opening(desk.now - since)
    same(half, paper.record.through(part.night, part._old, shown, p, paper.record.MX, paper.record.MY,
                                    paper.record.MR, turn))
    assert 0 < p < 1 and part.moving and part.watch is None and (first != half).any()
    look(desk, 0.6)
    same(desk.scene.picture, open_rose(part, desk.now - since - paper.motion.OPEN))
    assert not part.moving and part.watch is part.rose


def test_r20_playing_goes_on_until_the_rose_is_made_and_the_record_opens_then():
    desk = resting(made=False)
    desk.post(Opening(GD))
    look(desk, 0.1)
    part = desk.scene.part
    assert part.rose is None and part.moving
    same(desk.scene.picture, part.under.picture(desk.now))
    desk.scene.builder.step()
    look(desk, 0.1)
    since = desk.now
    look(desk, 0.3)
    assert part.moving and part.since == since


def test_r20_without_an_opening_the_rose_comes_as_a_cut_when_it_is_made():
    desk = resting(made=False)
    desk.post(Ambient(GD))
    look(desk, 0.1)
    part = desk.scene.part
    assert part.rose is None and not part.moving
    desk.scene.builder.step()
    same(look(desk, 0.1), open_rose(part, 0.0))


def test_r20_the_songs_name_rises_over_the_rose_and_sinks_again():
    desk = turned_on()
    part, since = desk.scene.part, desk.scene.part.since
    desk.post(Ambient(dataclasses.replace(GD, n=13, track="Deal")))
    assert desk.scene.part is part
    look(desk, 0.1)
    named = desk.now
    plain_rose = lambda: open_rose(part, desk.now - since - paper.motion.OPEN)
    picture = look(desk, 0.5)
    up = paper.motion.named(desk.now - named)
    same(picture, paper.messages.caption(plain_rose().copy(), part.night, up))
    assert up == 1 and (picture != plain_rose()).any()
    same(look(desk, 6.0), plain_rose())


def closing_frame(part, shown, p, turn):
    return paper.record.through(part.night, playing(part.night, 0.0), shown, p, paper.record.MX, paper.record.MY,
                                paper.record.MR, turn)


def test_r20_the_record_runs_back_to_playing_and_the_paused_show_follows():
    desk = turned_on()
    part, shown = desk.scene.part, desk.scene.picture.copy()
    desk.post(Closing(GD))
    posted_at = desk.now
    picture = look(desk, 0.2)
    p, turn = paper.motion.closing(desk.now - posted_at)
    same(picture, closing_frame(part, shown, p, turn))
    assert part.moving and part.watch is None
    look(desk, 0.3)
    assert desk.scene.part.kind == "playing" and desk.scene.part.night is part.under.night
    desk.post(Spin(GD, state="pause"))
    look(desk, 0.1)
    assert desk.scene.part.state == "pause"


def test_r20_the_record_runs_back_to_the_song_that_the_closing_names():
    desk = turned_on()
    part, shown = desk.scene.part, desk.scene.picture.copy()
    desk.post(Closing(dataclasses.replace(GD, n=13, track="Deal")))
    posted_at = desk.now
    picture = look(desk, 0.2)
    assert part.night.v.track == "Deal"
    same(picture, closing_frame(part, shown, *paper.motion.closing(desk.now - posted_at)))


def test_r20_closing_while_opening_runs_back_from_where_it_had_got_to():
    desk = resting()
    desk.post(Opening(GD))
    look(desk)
    reached = paper.motion.opening(0.2)[0]
    shown = look(desk, 0.2).copy()
    part = desk.scene.part
    desk.post(Closing(GD))
    posted_at = desk.now
    picture = look(desk, 0.01)
    p, turn = paper.motion.closing(desk.now - posted_at)
    assert p > reached
    same(picture, closing_frame(part, shown, reached, turn))


def test_r20_closing_before_the_rose_is_there_is_playing_at_once():
    desk = resting(made=False)
    desk.post(Opening(GD))
    desk.post(Closing(GD))
    assert desk.scene.part.kind == "playing"


def test_r20_closing_for_another_show_keeps_the_rose_until_that_stage_is_made():
    desk = turned_on()
    part, since = desk.scene.part, desk.scene.part.since
    desk.post(Closing(PHISH))
    desk.post(Spin(PHISH))
    picture = look(desk, 0.1)
    assert desk.scene.part is part and part.moving
    same(picture, paper.Rose(part.night).draw(6.0 + desk.now - since - paper.motion.OPEN))
    desk.scene.builder.step()
    look(desk, 0.1)
    assert desk.scene.part.kind == "playing" and desk.scene.part.night.v.code == "Phish"


def test_r19_a_saving_notice_while_another_show_is_awaited_leaves_it_awaited():
    desk = turned_on()
    desk.post(Closing(PHISH))
    save(desk, "failed")
    look(desk, 0.1)
    desk.scene.builder.step()
    look(desk, 0.1)
    assert desk.scene.part.kind == "playing" and desk.scene.part.night.v.code == "Phish"


@pytest.mark.parametrize("request_, kind", [(Spin(GD, state="pause"), "playing"), (Spin(GD), "playing"),
                                            (posted(hot=1), "dial")], ids=("pause", "playing", "dial"))
def test_r20_any_other_message_cuts_the_rose(request_, kind):
    desk = turned_on()
    desk.post(request_)
    look(desk, 0.1)
    assert desk.scene.part.kind == kind


def test_r13_a_closing_and_a_flight_in_one_round_are_the_flight(unslept):
    desk = turned_on()
    desk.post(Closing(GD))
    desk.post(Travel(asked(), 1977))
    look(desk, 0.1)
    assert desk.scene.part.kind == "flight"


def test_r20_the_guard_is_given_the_rose_under_the_name_ambient():
    desk = turned_on()
    message = paper.Message("art", Ambient(GD), "Ambient", desk.now)
    desk.scene.put(message)
    screen = paper.Screen(desk.scene, message, "Ambient")
    run = screen.start({})
    assert run.watch is None
    desk.now += 0.1
    run.frame(0)
    assert run.watch is desk.scene.part.rose and screen.name == "Ambient"


@pytest.mark.parametrize("visuals", (True, False))
def test_r20_with_the_art_off_nothing_asks_for_a_rose(visuals):
    renderer = RecordingRenderer()
    app = make_app(renderer, AppClock(), settings=ui_settings.Settings(look="paper", visuals=visuals))
    scene = app._poster._renderer.scene
    assert scene.visuals() is visuals
    scene.builder, scene.clock = HandBuilder(), lambda: 1000.0
    scene.rose_for(paper.adapter.stage(paper.view_of(GD)))
    assert [job.kind for job in scene.builder.jobs] == (["rose"] if visuals else [])


def test_r20_the_art_switched_on_while_the_box_runs_gets_its_rose(tmp_path):
    renderer = RecordingRenderer()
    app = make_app(renderer, AppClock(), settings=ui_settings.Settings(look="paper", visuals=False),
                   settings_path=tmp_path / "ui.json")
    scene, now = app._poster._renderer.scene, [1000.0]
    scene.builder, scene.clock = HandBuilder(), lambda: now[0]
    app._poster.post(Spin(GD))
    renderer.requests()[-1].start({})  # the scene takes the message

    def playing_for(seconds):
        now[0] += seconds
        scene.draw()
        return [job.kind for job in scene.builder.jobs]

    assert playing_for(2.0) == ["dial"]
    app._do_visuals(True)  # what ui-menu runs for the VISUALS row
    assert playing_for(0.1) == ["dial", "rose"]


# --- sleep, and a frame that fails -----------------------------------------------------------------------------------

# For each part the light can go out on: the posts that put it on, and what the app posts for the screen it left
ASLEEP_ON = {
    "dial": ((posted(on((5, 7, 1977))),), posted(on((5, 8, 1977)))),
    "flight": ((Travel(asked(), 1977),), Travel(asked(), 1977)),
    "landing": ((Travel(asked(), 1977), Landing(FAR)), Landing(FAR)),
    "playing": ((Spin(FAR),), Spin(dataclasses.replace(FAR, n=13, track="Deal"))),
    "opening": ((Spin(FAR), Opening(FAR)), Ambient(FAR)),
    "rose": ((Spin(FAR), Ambient(FAR)), Ambient(FAR)),
    "closing": ((Spin(FAR), Ambient(FAR), Closing(FAR)), Spin(FAR)),
}


def put_on(stage, requests):
    """Post `requests` one after another. The first has long enough to have the rose asked for, and it is made."""
    for i, request in enumerate(requests):
        stage.front.post(request)
        stage.run(1.5 if i == 0 else 0.1)
        if i == 0:
            stage.scene.builder.step()
            stage.run(0.1)


@pytest.mark.parametrize("wake", ("bare", "posted in the dark", "with a request"))
@pytest.mark.parametrize("part", ASLEEP_ON)
def test_r25_sleep_in_each_part_and_a_wake_draw_the_right_screen_afresh(part, wake, unslept, monkeypatch):
    requests, again = ASLEEP_ON[part]
    stage = Paper()
    put_on(stage, requests)
    before, scene = stage.scene.part, stage.scene
    assert before.kind == {"landing": "flight", "opening": "art", "rose": "art", "closing": "art"}.get(part, part)
    if part in ("opening", "closing"):
        assert before.moving
    turns = []
    monkeypatch.setattr(paper.motion.Dialer, "turn", lambda *args: turns.append(args))
    monkeypatch.setattr(paper.motion.Dialer, "blink", lambda *args: turns.append(args))
    stage.front.sleep()
    stage.run(1.0)
    if wake == "posted in the dark":
        stage.front.post(again)
        stage.run(1.0)
    woken = stage.g.clock()
    stage.front.wake(again if wake == "with a request" else None)
    stage.g.renderer.step()
    assert stage.g.renderer._fade is None
    stage.run(0.1)
    now = scene.part
    told = wake != "bare"  # else the screen it left is drawn again
    assert now is not before and not stage.g.problems and not turns
    if part == "dial":
        assert now.kind == "dial" and now.dialer.at == -99
        assert now.dialer.now["st"].v.date == ((5, 8, 1977) if told else (5, 7, 1977))
    elif part in ("flight", "landing"):
        assert now.kind == "flight" and not now.trip.counts and (now.landed is None) == (part == "flight")
    elif part in ("playing", "closing"):
        assert now.kind == "playing" and scene.t0 == scene.up and scene.up >= woken
        assert now.night.v.track == (again.show.track if told else FAR.track)
    else:
        assert now.kind == "art" and now.closing is None
        if part == "rose" or told:  # a cut; a bare wake of an Opening draws that Opening again
            assert not now.moving and not now.opens and now.since >= woken
    shows(stage.g, core.to565(scene.picture))
    if now.kind == "art" and not now.opens:  # the rose itself, with no record around it
        scene.draw()
        same(scene.picture, open_rose(now, stage.g.clock() - now.since))


@pytest.mark.parametrize("move, part", [("landing", paper.FlightPart), ("opening", paper.ArtPart),
                                        ("closing", paper.ArtPart)])
def test_r25_a_frame_that_raises_in_a_move_leaves_playing_of_its_show(move, part, unslept, monkeypatch):
    requests, _ = ASLEEP_ON[move]
    stage = Paper()
    put_on(stage, requests[:-1])
    monkeypatch.setattr(part, "picture", lambda self, now: 1 / 0)
    stage.front.post(requests[-1])
    stage.run(0.3)
    assert [(name.lower(), type(error)) for name, error in stage.g.problems] == [(move, ZeroDivisionError)]
    assert stage.scene.part.kind == "playing" and stage.scene.part.night.v.date == FAR.date
    first = stage.g.panel.picture.copy()
    shows(stage.g, core.to565(stage.scene.picture))
    stage.run(1.0)
    assert (stage.g.panel.picture != first).any()


# --- the whole box: what reaches the panel after the inputs and the answers of the app's threads --------------------

LAST = "1977-05-08"


def box_on_dial(snap=None, **settings):
    """A box on the Dial. Its snapshot names the band as the tapes do, or a tour finds no next show."""
    box = Box(**settings)
    box.app._snap = snap or dataclasses.replace(box.app._snap, artists={d: (BAND,) for d in box.app._snap.dates})
    open_dial(box.app)
    box.run(0.1)
    return box


def pick(box, iso, seconds=0.5):
    """SELECT on `iso`, and `seconds` of the flight to it."""
    box.app.controller.model.set_date(datetime.date.fromisoformat(iso))
    box.press("select")
    box.run(seconds)


def land(box, iso, seconds=4.5):
    """The sound of `iso` comes, and the landing runs out."""
    box.play(iso)
    box.run(seconds)
    assert (box.app.controller.state, box.scene.part.kind) == ("playing", "playing")


def playing_box(iso=FIRST, **settings):
    box = box_on_dial(**settings)
    pick(box, iso)
    land(box, iso)
    return box


def names_of(box):
    return [screen.name for screen in box.shown if isinstance(screen, paper.Screen)]


def requests_of(box, name):
    return [screen.message.request for screen in box.shown
            if isinstance(screen, paper.Screen) and screen.message is not None and screen.name == name]


def drawn_lots(iso):
    """A random source that picks `iso`, and the first of any years."""
    return types.SimpleNamespace(choice=lambda dates: iso, randint=lambda first, last: first)


def right_show(box, iso, collection=BAND):
    """The panel holds Playing of `iso`: it looks as a fresh scene draws that show at the same two clocks."""
    show = box.app.controller._view(box.g.clock())
    month, day, year = show.date
    assert (show.collection, f"{year:04}-{month:02}-{day:02}") == (collection, iso)
    assert box.scene.part.kind == "playing"
    shows(box.g, core.to565(box.scene.picture))
    packed, _ = box.scene.draw()
    desk = playing_desk()
    desk.post(Spin(show))
    stand_at(desk, box.g.clock() - box.scene.t0, box.g.clock() - box.scene.up)
    difference = ui_samples.compare(levels(desk.scene.draw()[0]), levels(packed))
    assert difference.ok, difference


def differs(a, b, rows=slice(None)):
    return not ui_samples.compare(levels(a).crop((0, rows.start or 0, 160, rows.stop or 128)),
                                  levels(b).crop((0, rows.start or 0, 160, rows.stop or 128))).ok


def as_posted(box, request, days=None, counts=None):
    """What `papermoon` draws at this moment for the date of `request`, with its days and counts or those given."""
    box.scene.draw()
    packed, _ = box.scene.draw()  # no time between the two, so this one is drawn where the Dialer now stands
    part = box.scene.part
    view = paper._dial_view(request.show, request.show.venue, request.options.get("combined"))
    posted_days, posted_counts = paper._days_and_counts(request)
    want = paper.motion.Dialer(paper.adapter.Posted(view, posted_days if days is None else days,
                                                    posted_counts if counts is None else counts), view.date)
    want.t, want.hot, want.dir = part.dialer.t, part.dialer.hot, part.dialer.dir
    return core.to565(want.frame(0.0, now=part._moon)), packed


def test_r5_after_a_random_show_with_no_dial_before_it_a_knob_draws_the_posted_days_and_counts(unslept):
    box = box_on_dial()
    box.press("month")
    # the scene has drawn the Dial by now, so the Dial it remembers is cleared by hand, as if it never had
    box.app._poster._renderer.scene.dial = None
    box.scene.put(drop=True)
    box.app.controller.rng = drawn_lots(LAST)
    box.app.controller._row_random(None, box.g.clock())
    box.run(0.5)
    assert box.scene.dial is None and not box.scene.part.trip.counts
    land(box, LAST)
    assert box.scene.dial is None
    box.turn("year", -1)
    box.run(1.5)
    request = requests_of(box, "Dial")[-1]
    assert box.scene.part.kind == "dial" and request.show.date != (5, 8, 1977)
    want, packed = as_posted(box, request)
    assert np.array_equal(packed, want), f"{int((packed != want).sum())} pixels differ"
    assert differs(as_posted(box, request, days={1, 2, 28}, counts={1969: 90, 1977: 1})[0], packed)


def listed_name(collection):
    entries = json.loads((ROOT / "timemachine" / "metadata" / "artists.json").read_text())
    entry = next(entry for entry in entries if entry["id"] == collection)
    return entry["name"], tuple(entry["years"])


def panel_of(dial_post, about=None, hold=None, frac=0.0):
    """The panel after a posted Dial and, with `about` or `hold`, the notice or the hold bar over it."""
    stage = Paper()
    stage.front.post(dial_post)
    stage.run(0.01)
    if about is not None:
        if about != "failed":  # the hold on YEAR that asked for the save: its job cuts the postmark
            stage.front.hold(SAVE_HOLD)
            stage.scene.builder.step()
            stage.front.release()
        stage.front.post(Static("Notice", lambda: None, about=about))
        stage.g.clock.advance(0.8)
        stage.g.renderer.step()
    if hold is not None:
        stage.front.hold(hold)
        stage.g.clock.advance(frac * render_mod.HOLD_FILL)
        stage.g.renderer.step()
    assert not stage.g.problems
    return stage.g.panel.picture


def test_r6_a_favorite_on_the_dial_is_its_reference_with_the_listed_band_name(monkeypatch):
    monkeypatch.setattr(theme, "_listed", None)  # put back afterwards
    theme.set_listed({"KarlDensonsTinyUniverse": listed_name("KarlDensonsTinyUniverse")})  # as `main` does
    karl = on((5, 8, 2009), "Belly Up, Solana Beach, CA", collection="KarlDensonsTinyUniverse", tapes=1, fav=True)
    days = frozenset({1, 3, 4, 5, 7, 8, 9, 12, 14, 16, 17, 18, 20, 21, 24, 25, 27})
    years = {2000: 3, 2003: 6, 2006: 10, 2009: 8, 2012: 8, 2016: 5, 2019: 7, 2023: 4}
    kept = panel_of(posted(karl, days, years, hot=1))
    on_panel(kept, "S25b-dial-heart")
    assert differs(panel_of(posted(dataclasses.replace(karl, fav=False), days, years, hot=1)), kept, slice(0, 20))


@pytest.mark.parametrize("name, hot, more", [
    ("S25g2-favorite-added-dial", 1, {"about": COPY}),
    ("M16-favorite-streams", 1, {"about": STREAMS}),
    ("M17-favorite-failed-dial", 1, {"about": "failed"}),
    ("S25i-hold-save", 2, {"hold": SAVE_HOLD, "frac": 0.6}),
    ("M19-hold-tape", 1, {"hold": "HOLD: PICK A TAPE", "frac": 0.3}),
])
def test_r6_a_notice_or_a_hold_over_a_posted_dial_is_its_reference_on_the_panel(name, hot, more):
    on_panel(panel_of(posted(hot=hot), **more), name)


def test_r7_the_venue_is_looked_up_without_asking_and_two_seconds_late_it_comes_in_place(monkeypatch):
    turns, real = [], paper.motion.Dialer.turn
    monkeypatch.setattr(paper.motion.Dialer, "turn",
                        lambda dialer, date, hot: (turns.append(date), real(dialer, date, hot))[1])
    facts_of = ("The Hall, Boston, MA", ("tape1",))
    boxes = []
    for known in (True, False):
        box = box_on_dial()
        app = box.app
        before = list(app.work.queue), set(app._asked), list(box.builder.jobs)
        assert app._venue_of(NEXT) == ""
        assert (list(app.work.queue), set(app._asked), list(box.builder.jobs)) == before
        if known:
            app._facts[NEXT] = facts_of
        app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
        box.turn("day")
        box.run(2.0)
        if not known:
            assert box.scene.part.dialer.s.v.venue == ""
            del turns[:]
            app._facts[NEXT] = facts_of
        app.inbox.put(("facts", NEXT))
        box.run(1.0)
        boxes.append(box)
    knew, learned = boxes
    assert not turns and learned.scene.part.dialer.s.v.venue == facts_of[0]
    shows(learned.g, knew.panel)


def words_of(box, say=None, label=None, now=None):
    """The Dial the box holds, drawn again by its own Dialer where it stands, with these words and no others."""
    return core.to565(box.scene.part.dialer.frame(0.0, now=now, say_over=say, label=label))


BOTTOM, TOP = slice(107, 128), slice(0, 18)


@pytest.mark.parametrize("iso, years, say", [
    ("1969-03-06", (1969, 1977), ("No show this date", "Press DAY for the next")),
    ("2001-06-06", (1969, 2002), ("No shows in 2001", "Turn YEAR for more")),
], ids=("date", "year"))
def test_r8_select_on_an_empty_date_blinks_the_panel_and_says_why(iso, years, say, monkeypatch):
    dates = (FIRST, f"{years[1]}-05-08")
    box = box_on_dial(adapters.Snapshot(dates, {d: (BAND,) for d in dates}, {d: 1 for d in dates}, years),
                      seen_dial_hint=True)  # on a first run the hint stands where the reason goes, until a knob turns
    blinks, real = [], paper.motion.Dialer.blink
    monkeypatch.setattr(paper.motion.Dialer, "blink", lambda dialer: (blinks.append(box.g.clock()), real(dialer))[1])
    box.app.controller.model.set_date(datetime.date.fromisoformat(iso))

    def light():
        return float(core.from565(box.panel).mean())

    def select_and_watch():
        box.press("select")
        seen = []
        for _ in range(16):
            box.run(0.05)
            seen.append(light())
        return seen

    first = select_and_watch()
    box.run(1.0)
    other = ("No shows in 2001", "Turn YEAR for more") if say[0].endswith("date") else ("No show this date",
                                                                                      "Press DAY for the next")
    assert not differs(box.panel, words_of(box), BOTTOM) and len(blinks) == 1  # its own words, with none put over
    assert not differs(box.panel, words_of(box, say), BOTTOM) and differs(box.panel, words_of(box, other), BOTTOM)
    rest = light()
    second = select_and_watch()
    assert len(blinks) == 2 and max(first) > rest + 4 and max(second) > rest + 4
    assert abs(second[-1] - rest) < 2 and box.app.controller.state == "dial"


def test_r9_the_hint_and_today_in_history_show_and_go_on_the_panel():
    box = box_on_dial()
    box.app.controller.today = lambda: datetime.date(2026, 3, 5)
    box.run(1.0)
    hint = words_of(box, paper.HINT)
    assert not differs(box.panel, hint, BOTTOM)
    box.turn("day")
    box.run(2.0)
    assert differs(box.panel, words_of(box, paper.HINT), BOTTOM) and not differs(box.panel, words_of(box), BOTTOM)
    box.press("year")
    box.run(1.0)
    assert not differs(box.panel, words_of(box, label="Today in history"), TOP)
    assert differs(box.panel, words_of(box), TOP)
    box.run(states.TODAY_SHOWN)
    assert not differs(box.panel, words_of(box), TOP)


def test_r9_with_two_bands_the_dial_says_all_bands_over_the_hills_of_all_their_shows():
    artists = {FIRST: (BAND, "Phish"), NEXT: (BAND,), LAST: ("Phish",)}
    snap = adapters.Snapshot(tuple(artists), artists, {d: len(a) for d, a in artists.items()}, (1969, 1977))
    box = box_on_dial(snap)
    box.app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    box.turn("day")
    box.run(2.0)
    request = requests_of(box, "Dial")[-1]
    assert box.scene.part.dialer.s.v.band == "All bands" and snap.show_counts() != snap.year_counts()
    want, packed = as_posted(box, request, counts=snap.show_counts())
    assert np.array_equal(packed, want), f"{int((packed != want).sum())} pixels differ"
    assert differs(as_posted(box, request, counts=snap.year_counts())[0], packed)


def test_r9_the_small_moon_stays_while_the_show_is_paused_and_goes_when_it_is_stopped():
    box = playing_box()
    box.turn("day")
    box.run(2.0)

    def moon():
        return box.scene.part._moon

    assert moon().v.date == (3, 5, 1969) and not differs(box.panel, words_of(box, now=moon()), BOTTOM)
    box.press("play_pause")
    box.run(1.0)
    assert box.app.controller.play_state == "pause"
    assert moon() is not None and not differs(box.panel, words_of(box, now=moon()), BOTTOM)
    box.press("stop")
    box.run(1.0)
    assert box.app.controller.state == "dial" and moon() is None
    assert not differs(box.panel, words_of(box), BOTTOM)


def test_r10_thirty_seconds_after_the_last_touch_playing_is_back_with_no_flight_and_no_new_night(monkeypatch):
    box = playing_box()
    night = box.scene.night
    box.turn("day")
    box.run(1.0)
    nights = made(monkeypatch)
    del box.shown[:]
    box.g.clock.advance(28.5)
    box.run(0.2)
    assert box.app.controller.state == "dial" and box.scene.part.kind == "dial"
    box.run(1.0)
    assert box.scene.night is night and not nights and "Travel" not in names_of(box)
    right_show(box, FIRST)


def test_r12_a_landing_after_sixty_seconds_lands_the_same_trip(unslept):
    stage = Paper()
    stage.front.post(Travel(asked(), 1977))
    stage.run(1.0)
    part = stage.scene.part
    flight = part.trip
    stage.g.clock.advance(60.0)
    stage.run(0.2)
    assert stage.scene.part is part and part.land is None and part.moving
    stage.front.post(Landing(FAR))
    stage.run(0.1)
    stage.scene.builder.step()
    stage.run(4.0)
    assert stage.scene.part.kind == "playing" and part.trip is flight and stage.scene.night is flight.st
    assert flight.st.v == paper.view_of(FAR) and not stage.g.problems


def test_r12_with_no_sound_the_controller_gives_up_after_twenty_seconds_and_select_tries_again(unslept):
    box = box_on_dial()
    pick(box, NEXT)
    job = next(job for job in box.builder.jobs if job.kind == "stage")
    box.g.clock.advance(19.0)
    box.run(0.2)
    assert box.app.controller.state == "travel" and box.scene.part.kind == "flight"
    box.run(1.0)
    assert box.app.controller.state == "cantplay"
    box.run(1.0)
    assert box.shown[-1].name == "CantPlay" and box.scene.part.kind == "message" and box.scene.under is None
    shows(box.g, core.to565(box.scene.picture))  # the paper message
    box.press("select")
    box.run(0.5)
    assert box.scene.part.kind == "flight" and job.cancelled  # the old flight ended with the message
    land(box, NEXT)
    right_show(box, NEXT)


@pytest.mark.parametrize("control", ("stop", "day"))
def test_r13_stop_or_a_knob_in_flight_is_the_dial_in_the_next_picture(control, unslept):
    box = box_on_dial()
    box.app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    box.press("select")
    box.run(1.0, made=False)
    job = box.builder.jobs[-1]
    flying_picture = box.panel.copy()
    if control == "stop":
        box.press("stop")
    else:
        box.turn("day")
    box.run(0.05, made=False)
    assert box.scene.part.kind == "dial" and job.kind == "stage" and job.cancelled
    assert differs(box.panel, flying_picture)
    shows(box.g, core.to565(box.scene.picture))
    assert box.scene.night.v.date == ((3, 5, 1969) if control == "stop" else (3, 12, 1969))


def test_r13_no_wifi_over_a_flight_and_back_lands_on_the_show(unslept):
    box = box_on_dial()
    pick(box, NEXT)
    box.app.inbox.put(("no_wifi",))
    box.run(2.0)
    assert box.scene.part.kind == "message" and box.scene.under.kind == "flight"
    shows(box.g, core.to565(box.scene.picture))  # the paper message, and no flight over it
    land(box, NEXT)
    right_show(box, NEXT)


def test_r13_a_random_show_from_playing_lands_on_that_show(unslept):
    box = playing_box()
    box.app.controller.rng = drawn_lots(LAST)
    box.hold("play_pause")
    box.run(0.5)
    assert box.scene.part.kind == "flight" and not box.scene.part.trip.counts
    land(box, LAST)
    right_show(box, LAST)


def test_r13_a_favorite_of_another_band_lands_on_that_show(unslept):
    box = playing_box()
    box.app.controller._start_travel("1995-12-31", 0, box.g.clock(), band="Phish")
    box.run(0.5)
    assert box.scene.part.kind == "flight"
    tape = states.Tape("Phish", datetime.date(1995, 12, 31), titles=FLOW_TITLES, foreign=True)
    box.app.inbox.put(("playing", tape))
    box.run(4.5)
    right_show(box, "1995-12-31", "Phish")


@pytest.mark.parametrize("where", ("playing", "art"))
def test_r13_on_a_tour_the_end_of_a_show_is_a_flight_without_a_street_to_the_next(where, unslept):
    box = playing_box(ambient_delay_s=6)
    box.app.controller.tour = True
    if where == "art":
        box.run(5.0)
        assert box.scene.part.kind == "art" and box.scene.part.rose is not None
    del box.shown[:]
    box.app.inbox.put(("track", None))  # the player has reached the end
    box.run(0.3)
    part = box.scene.part
    assert part.kind == "flight" and not part.trip.counts and names_of(box) == ["Travel"]  # no closing before it
    box.scene.draw()
    travelled = requests_of(box, "Travel")[-1].show
    same(box.scene.picture, trip_of(travelled, part).frame((box.g.clock() - part.start) * 20))
    land(box, NEXT)
    right_show(box, NEXT)


@pytest.mark.parametrize("over", ("dial", "menu"))
def test_r13_a_quiet_tour_load_has_no_flight_and_the_new_show_comes_after(over, unslept):
    box = playing_box()
    box.app.controller.tour = True
    if over == "dial":
        box.turn("year")  # to a date that is not the next show's, so its small moon is told apart
    else:
        box.press("month")
    box.run(1.0)
    del box.shown[:]
    box.app.inbox.put(("track", None))
    box.run(0.5)
    assert box.app.controller.loading.quiet
    box.play(NEXT)
    box.run(0.5)
    assert box.app.controller.state == over and "Travel" not in names_of(box) and "Landing" not in names_of(box)
    if over == "dial":
        moon = box.scene.part._moon
        assert moon.v.date == (3, 12, 1969) and not differs(box.panel, words_of(box, now=moon), BOTTOM)
        box.g.clock.advance(31.0)  # untouched: back to the show
    else:
        box.press("stop")
    box.run(2.0)
    assert "Travel" not in names_of(box)
    right_show(box, NEXT)


def test_r14_a_stage_that_is_slow_fails_or_never_comes_ends_on_the_same_picture(unslept, monkeypatch):
    pictures = {}
    for how in ("made", "slow", "raises", "never"):
        with monkeypatch.context() as patch:
            if how == "raises":
                patch.setattr(paper.trip.Trip, "prepare", lambda self: 1 / 0)
            desk, part = flying()
            passes(desk, 1.0, made=False)
            desk.post(Landing(FAR))
            sound = desk.now
            if how == "slow":
                seen = []
                for _ in range(20):
                    passes(desk, 0.1, made=False)
                    seen.append(desk.scene.picture.copy())
                assert part.land is None and all((a != b).any() for a, b in zip(seen, seen[1:]))
                desk.scene.builder.step()
            comes_down(desk, part, made=how in ("made", "raises"))
            waited = desk.now - sound
            assert waited == pytest.approx({"made": 0.2, "slow": 2.1, "raises": 0.2, "never": 5.1}[how], abs=0.11)
            desk.now = part.start + paper.trip.Trip.length(part.land) / 20
            look(desk, 0.1)
        assert desk.scene.part.kind == "playing"
        stand_at(desk, 10.0, 1.0)
        pictures[how] = drawn(desk)[0]
    for how in ("slow", "raises", "never"):
        assert np.array_equal(pictures[how], pictures["made"]), how


def hold_year(box, seconds=0.45):
    """YEAR held on the screen that is on: the bar comes up, and after `seconds` the hold fires."""
    give(box.app, "hold_progress", "year", label=SAVE_HOLD)
    box.run(seconds)
    give(box.app, "hold", "year", label=SAVE_HOLD)
    box.run(0.1)


def saves_asked(box):
    return [command for command in box.app.work.queue if command[0] == "fav_save"]


def after_the_notice(box, seconds):
    """The panel `seconds` after the notice that was just posted, and on the Dial the count of pictures it had when
    that panel was drawn: its record turns with the count, which the drawing itself moves on."""
    box.app.tick()
    box.g.clock.advance(seconds)
    turned = getattr(getattr(box.scene.part, "dialer", None), "t", None)
    box.g.renderer.step()
    return box.panel, turned


@pytest.mark.parametrize("screen", ("playing", "dial"))
def test_r19_a_held_year_ends_in_the_postmark_and_the_heart_for_every_hint(screen, unslept):
    box = playing_box() if screen == "playing" else box_on_dial()
    if screen == "dial":
        box.app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    box.app.inbox.put(("favorites", ()))  # without it nothing can be saved
    box.run(1.0)
    for hint in (*states.SAVED_HINTS, "failed"):
        hold_year(box)
        assert len(saves_asked(box)) == 1, hint
        box.app.work.queue.clear()
        night = night_on(box)
        # cut while YEAR was held: looked for here, before the expected pictures below could cut it themselves
        assert "postmark" in night.shelf.have, hint
        box.app.controller.on_fav_saved(BAND, FIRST, hint)
        say = (paper.NOT_ADDED, "") if hint == "failed" else (favorites.ADDED, states.SAVED_HINTS[hint])
        past = 0.0
        for s in (0.8, favorites.LENGTH):  # the postmark is down, then the heart is where it stays
            panel, turned = after_the_notice(box, s - past)
            past = s
            if screen == "playing":
                t = box.g.clock() - box.scene.t0

                def draw(**date):
                    return playing(night, t, notice=say[0], foot=say[1] or None, **date)
            else:

                def draw(flip=None, **date):  # the Dial's notice has no sign to turn
                    dialer = box.scene.part.dialer
                    dialer.t = turned
                    return dialer.frame(0.0, say_over=say, **date)

            want = draw() if hint == "failed" else favorites.saving(night, s, draw)
            assert not differs(panel, core.to565(want)), (hint, s)
        if hint != "failed":
            assert differs(panel, core.to565(draw(date=True, kept=False)), slice(0, 20))  # the heart, top left
        box.run(states.SAVED_SECONDS)
        assert box.app.controller.state == screen and box.scene.part._saving is None, hint


def test_r19_a_hold_let_go_early_asks_for_no_save_and_shows_no_notice(unslept):
    box = playing_box()
    box.app.inbox.put(("favorites", ()))
    box.run(0.5)
    give(box.app, "hold_progress", "year", label=SAVE_HOLD)
    box.run(0.1, made=False)
    job = next(job for job in box.builder.jobs if job.kind == "postmark")
    give(box.app, "hold_cancel", "year")
    box.run(1.0)
    assert job.cancelled and not saves_asked(box) and "Notice" not in names_of(box)
    right_show(box, FIRST)


@pytest.mark.parametrize("then", ("a menu", "left"))
def test_r19_a_save_asked_from_a_menu_is_the_paper_message_and_from_a_screen_left_is_none(then, unslept):
    box = playing_box()
    box.app.inbox.put(("favorites", ()))
    box.run(0.5)
    if then == "left":
        hold_year(box)
        box.press("month")
    else:
        box.press("month")
        box.app.controller._emit_save(BAND, FIRST, box.app.controller.state)  # as a row of a menu does
    box.run(1.0)
    menu = box.panel.copy()
    del box.shown[:]
    box.app.controller.on_fav_saved(BAND, FIRST, "copy")
    box.run(1.0)
    if then == "left":
        assert not box.shown
        shows(box.g, menu)
    else:
        assert box.shown[-1].name == "Notice" and box.scene.part.kind == "message"
        assert box.scene.part._words[1] == states.SAVED_HINTS["copy"]
        shows(box.g, core.to565(box.scene.picture))


def test_r27_the_docs_say_what_draws_the_paper_look():
    text = (ROOT / "docs" / "UI.md").read_text()
    assert "ui/paper.py" in text
    assert "No request calls it yet" not in text


def test_r27_the_docs_table_of_requests_is_the_code_s():
    section = (ROOT / "docs" / "UI.md").read_text().split("\n## The paper look\n")[1].split("\n## ")[0]
    kinds, after = {}, {}
    for line in section.split("| Request | Message |")[1].split("\n\n")[0].splitlines()[2:]:
        requests, message, follows = (cell.strip() for cell in line.strip("|").split("|"))
        names = re.findall(r"`(\w+)`", requests)
        if names and names[0] != "Static":  # a Static is a message only in some places, so the code lists it apart
            kinds.update(dict.fromkeys(names, message.split()[0]))
            followers = re.findall(r"`(\w+)`", follows)
            if followers:  # "`Ambient` after `Opening`" names the one request of the row that it follows
                after[followers[1] if len(followers) > 1 else names[0]] = followers[0]
    assert kinds == {request.__name__: kind for request, kind in paper.KINDS.items()}
    assert after == {request.__name__: name for request, name in paper.AFTER.items()}


# --- a control never waits ----------------------------------------------------------------------------------------


def one_round(box, kind, control, rows=slice(None), direction=1):
    """One input while the clock stands still, then one round of the renderer: whether the panel changed. No time
    passes, so no record, moon or lamp can have moved by itself."""
    box.g.renderer.step()
    before = box.panel.copy()
    more = {"turn": {"direction": direction, "steps": 1}, "press": {}}.get(kind, {"label": "HOLD"})
    give(box.app, kind, control, **more)
    box.app.tick()
    box.g.renderer.step()
    return differs(box.panel, before, rows)


BAR_ROWS = slice(0, 17)  # where the hold bar is laid


def bar_comes(box, control):
    changed = one_round(box, "hold_progress", control, BAR_ROWS)
    box.g.clock.advance(0.5)
    box.g.renderer.step()
    full = box.panel.copy()
    give(box.app, "hold_cancel", control)
    box.run(0.3, made=False)
    return changed and differs(box.panel, full, BAR_ROWS)


def played_with_nothing_made(box):
    """The first show picked, flown to and heard, with a builder that makes nothing."""
    box.app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    box.press("select")
    box.run(0.6, made=False)
    box.play(FIRST)
    box.run(0.2, made=False)
    box.g.clock.advance(6.0)  # the landing gives up waiting and comes down drawn live
    box.run(0.3, made=False)


def test_r22_with_nothing_ever_made_every_control_of_the_dial_and_the_flight_changes_the_next_picture(unslept):
    box = box_on_dial()
    box.app.controller.today = lambda: datetime.date(2026, 3, 5)  # a day with shows, so YEAR has somewhere to go
    played_with_nothing_made(box)
    box.turn("day")
    box.run(1.0, made=False)
    model = box.app.controller.model

    def dial_date():
        return box.scene.part.dialer.now["st"].v.date

    for kind, control, way in [("turn", "day", -1), ("turn", "month", 1), ("turn", "year", 1), ("press", "day", 1),
                               ("press", "year", 1)]:  # DAY goes down first: the later of this month's two shows is on
        was = dial_date()
        assert one_round(box, kind, control, direction=way), (kind, control)
        date = model.date
        assert dial_date() == (date.month, date.day, date.year) != was, (kind, control)
        box.run(0.5, made=False)
    for control in ("year", "play_pause"):
        assert bar_comes(box, control), control
    if box.scene.part._moon is None:  # the Dial stands on the show that plays: turn off it, and its moon comes
        box.turn("day", -1 if model.date.day > 5 else 1)
        box.run(0.5, made=False)
    assert box.scene.part._moon is not None and one_round(box, "press", "stop") and box.scene.part._moon is None
    assert one_round(box, "press", "month") and box.app.controller.state == "menu"
    box.press("month")
    box.run(0.5, made=False)

    def fly():
        box.app.controller.model.set_date(datetime.date.fromisoformat(NEXT))
        assert one_round(box, "press", "select") and box.scene.part.kind == "flight"
        box.run(1.0, made=False)

    for kind, control in [("turn", "month"), ("turn", "day"), ("turn", "year"), ("press", "stop")]:
        fly()
        assert one_round(box, kind, control) and box.scene.part.kind == "dial", (kind, control)
        box.run(0.5, made=False)
    fly()
    assert bar_comes(box, "year")
    assert box.builder.jobs and not any(job.finished.is_set() for job in box.builder.jobs)
    assert not box.g.problems


def test_r22_with_nothing_ever_made_every_control_of_playing_changes_the_next_picture(unslept):
    box = box_on_dial()
    played_with_nothing_made(box)
    box.app.inbox.put(("favorites", ()))  # without it YEAR has nothing to save
    box.run(2.0, made=False)

    def part():
        return box.scene.part

    assert part().kind == "playing"
    for control, n in (("ffwd", 2), ("rewind", 1)):
        assert one_round(box, "press", control) and part().night.v.n == n, control
        box.run(2.0, made=False)
    for control in ("year", "ffwd"):
        assert bar_comes(box, control), control
    assert one_round(box, "hold", "ffwd") and part().seek is not None
    box.run(3.0, made=False)
    for control, state in (("play_pause", "pause"), ("play_pause", "play"), ("stop", "stop")):
        assert one_round(box, "press", control) and part().state == state, (control, state)
        box.run(2.0, made=False)
    assert one_round(box, "press", "month") and box.app.controller.state == "menu"
    box.press("month")
    box.run(0.5, made=False)
    box.press("play_pause")
    box.run(2.0, made=False)
    for control in ("month", "day", "year"):
        assert one_round(box, "turn", control) and part().kind == "dial", control
        box.g.clock.advance(31.0)  # untouched: back to the show
        box.run(1.0, made=False)
        assert part().kind == "playing"
    assert one_round(box, "hold", "play_pause") and part().kind == "flight"
    assert box.builder.jobs and not any(job.finished.is_set() for job in box.builder.jobs)
    assert not box.g.problems


# control -> (the input, the controller's state after it, the player's command, the part a second later)
ON_THE_ART = [
    ("press", "select", "playing", None, "playing"),
    ("press", "day", "playing", None, "playing"),
    ("press", "year", "playing", None, "playing"),
    ("press", "play_pause", "paused", "pause", "playing"),
    ("press", "stop", "paused", "stop", "playing"),
    ("press", "ffwd", "playing", "jump_to", "playing"),
    ("press", "rewind", "playing", "jump_to", "playing"),
    ("press", "month", "menu", None, None),
    ("turn", "month", "dial", None, "dial"),
    ("turn", "day", "dial", None, "dial"),
    ("turn", "year", "dial", None, "dial"),
]


def test_r20_each_control_closes_the_rose_in_the_next_round_and_does_its_work(unslept):
    """With the builder stopped for good once the rose is made. For each control:

    1. Playing is left alone until the rose is on.
    2. The control is used while the clock stands still: the panel changes in that round.
    3. The controller is where Playing's own control would have left it, and the player has been told.
    4. A second later the rose is gone.

    control -> Controller -> Front -> Scene -> panel
                          -> ui-player (the command)
    """
    box = landed_box(ambient_delay_s=6)
    controller = box.app.controller
    for kind, control, state, command, part in ON_THE_ART:
        if controller.state == "menu":
            box.press("month")  # the rose comes back
        else:
            box.g.clock.advance(31.0)  # a Dial goes back to the show by itself
            box.run(0.3, made=False)
            if controller.state == "paused":
                box.press("play_pause")
            box.g.clock.advance(6.5)
        box.run(1.5, made=False)
        if box.scene.part.kind != "art" or box.scene.part.rose is None:
            box.builder.step()  # the first time only: the scene it opens with is kept from then on
            box.run(1.5, made=False)
        assert box.scene.part.kind == "art" and box.scene.part.rose is not None, control
        controller._pending.clear()  # the rig's player never answers, and a skip waits for the command before it
        box.app.work.queue.clear()
        del box.shown[:]
        assert one_round(box, kind, control), control
        assert controller.state == state, control
        box.run(1.0, made=False)
        sent = [entry[0] for entry in box.app.work.queue]
        assert command is None or command in sent, (control, sent)
        if part is None:
            assert box.shown[-1].name != "Ambient" and "Closing" not in names_of(box), control  # a cut to the menu
        else:
            assert box.scene.part.kind == part, control
    assert not box.g.problems


def test_r22_every_job_of_the_scene_runs_on_ui_prebuild(monkeypatch):
    threads, jobs = [], []

    def noted(name, real):
        def run(*args):
            threads.append((name, threading.current_thread().name))
            return real(*args)

        return run

    for module, name in ((paper, "_prepared"), (paper, "_made_stage"), (paper, "_first_dial"), (paper, "_bloom"),
                         (paper.favorites, "prepare")):
        monkeypatch.setattr(module, name, noted(name, getattr(module, name)))
    builder, stage = prebuild.Builder(90), Paper()
    stage.scene.builder = types.SimpleNamespace(queue=lambda job: (jobs.append(job), builder.queue(job)))

    def then(request, seconds):
        stage.front.post(request)
        stage.run(seconds)
        for job in jobs:
            assert job.finished.wait(20) and not job.failed, job.kind

    try:
        then(Travel(asked(), 1977), 0.6)  # the stage, a moment into the flight
        then(Landing(FAR), 4.0)
        then(Spin(FAR), 1.5)  # the Dial and the rose
        then(Spin(PHISH), 0.1)  # another show: a new stage
        stage.run(0.3)
        stage.front.hold(SAVE_HOLD)
        assert stage.front._mark[0].finished.wait(20)
    finally:
        builder.stop()
    assert sorted(threads) == [(name, "ui-prebuild") for name in
                               ("_bloom", "_first_dial", "_made_stage", "_prepared", "prepare")]
    assert not stage.g.problems


# --- the art through the controller -------------------------------------------------------------------------------


def rose_on_panel(box):
    """The panel holds the rose alone, as it is at this moment."""
    box.g.clock.advance(0.05)
    box.g.renderer.step()
    part = box.scene.part
    since = box.g.clock() - part.since - (paper.motion.OPEN if part.opens else 0.0)
    same(box.scene.picture, open_rose(part, since))
    shows(box.g, core.to565(box.scene.picture))


def landed_box(**settings):
    """A box that has just landed on the first show, as `playing_box`, with the landing passed at a jump."""
    box = box_on_dial(**settings)
    pick(box, FIRST, 0.1)
    box.play(FIRST)
    box.run(0.2)
    box.g.clock.advance(4.5)
    box.run(0.2)
    assert (box.app.controller.state, box.scene.part.kind) == ("playing", "playing")
    return box


def rose_on(box):
    """A box that has just landed, left alone until the rose stands where it will. The delay passes at a jump."""
    box.g.clock.advance(1.5)
    box.run(1.3)
    assert box.scene.part.kind == "art" and box.scene.part.rose is not None


@pytest.mark.parametrize("visuals", (True, False), ids=("visuals on", "visuals off"))
def test_r20_the_rose_opens_after_the_delay_and_not_before_and_never_with_visuals_off(visuals, unslept):
    box = box_on_dial(ambient_delay_s=6, visuals=visuals)
    pick(box, FIRST)
    box.play(FIRST)  # Playing is entered now: the delay counts from here
    box.run(5.8)
    assert box.scene.part.kind == "playing" and "Opening" not in names_of(box)
    box.run(0.3)
    assert ("Opening" in names_of(box)) == visuals
    box.g.clock.advance(60.0)
    box.run(1.5)
    if visuals:
        rose_on_panel(box)
    else:
        assert box.scene.part.kind == "playing" and not {"Opening", "Ambient"} & set(names_of(box))
        assert not [job.kind for job in box.builder.jobs if job.kind in paper.program.SCENES]


def test_r20_closed_while_it_opens_the_record_runs_back_from_there(unslept, monkeypatch):
    openings, through = [], paper.record.through

    def noted(night, old, new, p, *args):
        openings.append(p)
        return through(night, old, new, p, *args)

    monkeypatch.setattr(paper.record, "through", noted)
    box = landed_box(ambient_delay_s=6)
    box.g.clock.advance(1.0)
    while box.app.controller.state != "ambient":
        box.run(0.05)
    assert box.app.controller.state == "ambient"
    box.run(0.1)
    part = box.scene.part
    reached = part._reached
    assert part.moving and part.opens and 0 < reached < 1
    del openings[:]
    box.press("select")
    box.run(0.8)
    assert openings and max(openings) <= reached and part._reached == reached  # no further open than it had got
    right_show(box, FIRST)


@pytest.mark.parametrize("how", ("not ready", "failed"))
def test_r20_with_no_rose_to_show_playing_goes_on_on_the_panel(how, unslept, monkeypatch):
    if how == "failed":
        monkeypatch.setattr(paper, "_bloom", lambda look_: 1 / 0)
    made = how == "failed"
    box = box_on_dial(ambient_delay_s=6)
    pick(box, FIRST)
    box.play(FIRST)
    box.run(7.5, made=made)  # the landing, then the delay
    assert box.app.controller.state == "ambient" and box.scene.part.rose is None
    tried = [job.finished.is_set() for job in box.builder.jobs if job.kind in paper.program.SCENES]
    assert tried == ([True] * len(tried) if made else [False]) and tried  # every failure is followed by the next
    pictures = []
    for _ in range(3):
        box.run(1.0, made=made)
        shows(box.g, core.to565(box.scene.picture))
        pictures.append(box.panel.copy())
    assert differs(pictures[0], pictures[-1])  # the record turns on
    assert not box.g.problems


def test_r20_a_menu_opened_over_the_rose_and_closed_brings_it_back_at_once_with_no_record(unslept):
    box = landed_box(ambient_delay_s=6)
    rose_on(box)
    box.press("month")
    box.run(1.0, made=False)
    assert box.app.controller.state == "menu"
    del box.shown[:]
    box.press("month")
    box.g.renderer.step()
    part = box.scene.part
    assert part.kind == "art" and part.rose is not None and not part.opens and not part.moving
    same(box.scene.picture, open_rose(part, 0.0))
    box.run(0.5, made=False)
    assert "Opening" not in names_of(box)
    rose_on_panel(box)


def test_r20_the_end_of_the_show_closes_the_rose(unslept):
    box = landed_box(ambient_delay_s=6)
    rose_on(box)
    del box.shown[:]
    box.app.inbox.put(("track", None))  # the player has reached the end
    box.run(2.0)
    assert names_of(box)[0] == "Closing" and box.app.controller.state == "paused"
    assert box.scene.part.kind == "playing" and box.scene.part.state == "ended"
    shows(box.g, core.to565(box.scene.picture))


def test_r20_a_rose_too_slow_is_turned_off_by_the_guard_and_playing_stays(unslept, monkeypatch):
    box = landed_box(ambient_delay_s=6)
    box.g.renderer._on_slow_scene = box.app.on_slow_scene  # as `app.main` wires it; the rig only notes it
    real = paper.ArtPart.picture

    def slow(part, now):
        image = real(part, now)
        if part.watch is not None:
            box.g.clock.advance(0.2)  # five pictures a second, of whichever scene is settled
        return image

    rose_on(box)
    assert not box.app.controller._ambient_off
    monkeypatch.setattr(paper.ArtPart, "picture", slow)
    started = box.g.clock()
    while not box.app.controller._ambient_off and box.g.clock() - started < 90.0:
        box.g.renderer.step()  # not `run`: it would set the clock back over the time a picture took
        box.builder.step()  # the scene that takes a slow one's place
        box.g.clock.advance(0.01)
        box.app.tick()
    assert box.app.controller._ambient_off and len(box.scene._out) == paper.SLOW_LIMIT
    box.press("select")  # as today, the art on show goes with the next control
    box.run(2.0)
    del box.shown[:]
    box.g.clock.advance(60.0)
    box.run(2.0)
    assert box.app.controller.state == "playing" and box.scene.part.kind == "playing"
    assert not {"Opening", "Ambient"} & set(names_of(box))
    right_show(box, FIRST)


def test_r20_none_of_todays_scenes_is_made(unslept, monkeypatch):
    scenes_made, real = [], viz.Scene.__init__

    def noted(scene, *args, **kwargs):
        scenes_made.append(type(scene).__name__)
        real(scene, *args, **kwargs)

    monkeypatch.setattr(viz.Scene, "__init__", noted)
    box = landed_box(ambient_delay_s=6)
    rose_on(box)
    for track in (1, 2):
        box.app.controller.on_position(1.0, 200.0, box.g.clock(), track=track)
        box.run(0.5)
    box.g.clock.advance(states.AMBIENT_STEP + 1)
    box.run(0.5)
    assert box.scene.part.kind == "art" and box.scene.part.rose is not None
    box.press("select")
    box.run(2.0)
    assert not scenes_made


# --- memory -------------------------------------------------------------------------------------------------------


class PoppingBuilder:
    """A builder that holds a job no longer than until it is made, as `ui-prebuild` does: what it made is then
    held by whoever wanted it, or by nobody."""

    def __init__(self):
        self.jobs = []

    def queue(self, job):
        self.jobs.append(job)

    def step(self):
        jobs, self.jobs = self.jobs, []
        for job in jobs:
            if job.missing():
                job.build(0, {})
                job.finished.set()


def papermoon_caches():
    """Every `lru_cache` and every shelf that a module of `papermoon` has, on itself or on one of its classes."""
    caches, shelves = {}, {}
    for info in pkgutil.iter_modules(papermoon.__path__):
        module = importlib.import_module(f"{papermoon.__name__}.{info.name}")
        for name, value in vars(module).items():
            inside = vars(value).items() if isinstance(value, type) else ()
            for where, thing in [(name, value), *((f"{name}.{key}", item) for key, item in inside)]:
                if hasattr(thing, "cache_info"):
                    caches[id(thing)] = f"{info.name}.{where}", thing
                elif isinstance(thing, core.Shelf):
                    shelves[id(thing)] = f"{info.name}.{where}", thing
    return list(caches.values()), list(shelves.values())


def test_r26_five_hundred_shows_keep_no_stage_and_fill_no_cache_over_its_size(unslept, monkeypatch):
    """500 shows, each dialed, flown to and played; every 50th also with a fast spin, a whole landing, what is made
    ahead and a new stage while it plays. After every request and picture the living Nights are counted.

    test -> Scene: Dial, Travel, (Landing), Spin
    Scene -> PoppingBuilder: stage, dial, rose
    """
    alive, real = weakref.WeakSet(), night_mod.Night.__init__

    def counted(night, *args, **kwargs):
        real(night, *args, **kwargs)
        alive.add(night)

    monkeypatch.setattr(night_mod.Night, "__init__", counted)
    desk = playing_desk()
    desk.scene.builder = builder = PoppingBuilder()
    most = collections.Counter()
    month = frozenset(range(1, 32))

    def show(i):
        date = datetime.date(1966, 1, 1) + datetime.timedelta(days=7 * i)
        return on((date.month, date.day, date.year), venue=f"Hall {i}", track=f"Song {i}")

    def count():
        where = desk.scene.part.kind
        if len(alive) > most[where]:
            gc.collect()  # only then: a Night that nothing holds is not one of the scene's
            most[where] = max(most[where], len(alive))

    def picture(after):
        look(desk, after)
        count()

    def post(request, drawn):
        desk.post(request)
        count()
        if drawn:
            picture(0.05)

    before = None
    for i in range(500):
        full = i % 50 == 0
        # every show goes through all three; to keep this short, only one of them is drawn, in turn
        post(posted(show(i), month, now_playing=before, hot=1), full or i % 3 == 0)
        if full:
            for turned in (i + 1, i + 2, i + 3, i):  # faster than the moon turns over
                post(posted(show(turned), month, now_playing=before, hot=1), True)
        post(Travel(asked(show(i)), 1977), full or i % 3 == 1)
        if full:
            picture(0.5)
            desk.post(Landing(show(i)))
            builder.step()
            picture(0.1)
            picture(3.0)
            picture(3.0)
            desk.post(Spin(show(i)))
            picture(1.3)  # the Dial and the rose are asked for
            builder.step()
            desk.post(Spin(show(i + 1)))  # another show: its stage is made beside the one on show
            builder.step()
            picture(0.1)
            desk.post(Spin(show(i)))
            picture(0.1)
            builder.step()
            picture(0.1)
        else:
            post(Spin(show(i), state="pause"), i % 3 == 2)  # cuts the flight: Playing at once
            builder.jobs.clear()
        assert desk.scene.part.kind == "playing"
        before = show(i)
    assert most["dial"] <= 5 and most["flight"] <= 4 and most["playing"] <= 4, most
    gc.collect()
    assert len(alive) <= 4, len(alive)
    caches, named = papermoon_caches()
    shelves = [thing for thing in gc.get_objects() if type(thing) is core.Shelf]
    assert caches and named and len(shelves) > len(named)  # the Nights' and faces' shelves are among them
    for name, cache in caches:
        size = cache.cache_info()
        assert size.maxsize is not None and size.currsize <= size.maxsize, (name, size)
    assert not [(len(shelf.have), shelf.most) for shelf in shelves if len(shelf.have) > shelf.most]


# --- the line in the log, on the whole box ------------------------------------------------------------------------


def every_second(box, seconds):
    """One round of the renderer and of the app a second: every picture it draws is one second after the last."""
    for _ in range(seconds):
        box.g.clock.advance(1.0)
        box.app.tick()
        box.g.renderer.step()


def test_r30_three_minutes_of_the_rose_log_three_lines_and_a_picture_that_stands_logs_none(unslept, caplog):
    box = landed_box(ambient_delay_s=6)
    rose_on(box)
    caplog.set_level(logging.INFO)
    every_second(box, 3 * 60 + 2)
    lines = minute_lines(caplog)
    assert len(lines) == 3, lines
    assert all(re.fullmatch(r"paper: Ambient \d+\.\d a second, \d+ late, slowest \d+ ms", line) for line in lines)
    every_second(box, 30)  # half a minute of a fourth
    box.press("play_pause")
    box.run(3.0)
    caplog.clear()
    every_second(box, 3 * 60)
    assert box.scene.part.still and minute_lines(caplog) == []
    box.press("play_pause")
    box.run(2.0)
    assert minute_lines(caplog) == []  # the minute begins again, it does not run on over the pause


def test_r30_asleep_logs_nothing_and_the_minute_begins_again_after(unslept, caplog):
    box = landed_box(ambient_delay_s=6)
    rose_on(box)
    caplog.set_level(logging.INFO)
    every_second(box, 40)
    box.press("select")  # the art has no hold of its own
    box.run(1.0)
    box.hold("day")
    box.run(1.0)
    assert box.app.controller.state == "sleep"
    caplog.clear()
    every_second(box, 3 * 60)
    box.press("day")
    every_second(box, 5)
    assert box.app.controller.state != "sleep" and minute_lines(caplog) == []


def test_r30_todays_look_logs_no_such_line(caplog):
    g = Stepped(render_mod.Renderer, 90)
    app = make_app(g.renderer, g.clock, settings=ui_settings.Settings(seen_dial_hint=True))
    caplog.set_level(logging.DEBUG)
    open_dial(app)
    app.controller.model.set_date(datetime.date.fromisoformat(FIRST))
    select(app)
    app.inbox.put(("playing", flow_tape(FIRST)))
    for _ in range(3 * 60):
        app.tick()
        g.renderer.step()
        g.clock.advance(1.0)
    assert g.renderer.stats()["animations"]["Ambient"]["frames"] > 100
    assert not [record for record in caplog.records if record.getMessage().startswith("paper:")]
