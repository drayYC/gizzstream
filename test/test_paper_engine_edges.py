"""Edges of the paper engine that test_paper_engine.py, whose harness this uses, does not reach."""
import sys

import numpy as np
import pytest

from timemachine.ui import push, screens

from .test_paper_engine import (  # noqa: F401  (the fixtures are used by their names)
    BAD_ARRAYS, BAR_ROWS, BAR_TEXT,LIMIT, NOTICE, PAPER_AT_20, ROOT, Broken, Packed, Sending, Stepped, dithered, live,
    load_file, marks, no_ui_thread_left, noise, panel_takes_nothing, picture, render_mod, shows, started, still,
    stepped, under_bar, wait_until,
)


def test_the_screens_of_the_tour_end_in_todays_picture_beat_by_beat(monkeypatch):
    # Made-up frames cannot show what the real screens do with boxes, rows and hand-overs. Every frame is drawn
    # as shown, because building them ahead takes longer than the whole tour
    monkeypatch.setattr(sys, "path", list(sys.path))  # the tool's engine adds to it
    demo = load_file(ROOT / "tools" / "ui_demo.py", "paper_engine_edges_ui_demo")
    beats = demo.build_tour(demo.load_engine())
    old, new = Stepped(render_mod.Renderer, 90), Stepped(PAPER_AT_20, 90)
    differs = {}
    for i, beat in enumerate(beats):
        for side in (old, new):
            side.play([beat])
        if not np.array_equal(new.panel.picture, old.panel.picture):
            differs[i] = beat.name
    assert not differs and not old.problems and not new.problems


def test_a_bar_over_a_picture_that_never_arrived_brings_the_whole_of_it(stepped):
    panel_takes_nothing(stepped)
    stepped.renderer.post(Packed(noise(1)))
    stepped.run(0.5)
    stepped.renderer.hold(BAR_TEXT)
    stepped.run(0.1)
    panel_takes_nothing(stepped, False)
    stepped.run(0.15)  # the bar is still filling and no resend is due: its next step is what gets there
    assert np.array_equal(stepped.panel.picture[BAR_ROWS:], noise(1)[BAR_ROWS:])
    stepped.run(1.5)
    shows(stepped, under_bar(noise(1)))


def test_the_notice_follows_a_first_picture_that_is_stuck_longer_than_the_wait(live, monkeypatch):
    # Nothing has reached the panel when the wait ends, so the fault has to be said, also if the picture gets
    # there after all
    monkeypatch.setattr(push, "SEND_WAIT", 0.02)
    live.display.hold()
    live.renderer.post(still(1))
    assert live.display.entered.wait(LIMIT)
    broken = Broken(BAD_ARRAYS["short"])
    broken.crossfades = False  # a crossfade would ask for the panel's picture before anything is drawn
    live.renderer.post(broken)
    wait_until(lambda: live.renderer._pusher._place is not None)
    live.display.let_go()
    assert live.renderer.stop(LIMIT)
    assert len(live.pushed()) == 2
    assert np.array_equal(live.panel.picture, dithered(screens.notice(*NOTICE)))


def test_a_frame_that_arrives_after_sleep_is_counted_and_not_judged_for_speed(live):
    judged = []
    live.renderer._judge = lambda run, request, *times: judged.append(request)
    live.display.hold()
    live.renderer.post(still(1, "A"))
    assert live.display.entered.wait(LIMIT)
    live.renderer.sleep()
    wait_until(lambda: live.renderer._asleep)
    live.display.let_go()
    wait_until(lambda: "A" in live.renderer.stats()["animations"])
    assert live.renderer.stop(LIMIT)
    assert judged == []


def test_the_light_of_a_replaced_picture_comes_up_after_the_one_in_its_place(started):
    with started.display.holding(1) as (entered, release):
        started.pusher.send(picture(1))
        assert entered.wait(LIMIT)
        (a,) = marks("A")
        started.pusher.send(picture(2), light=0.3, show=(a, True))
        started.pusher.send(picture(3), show=(a, False))
        release.set()
        wait_until(lambda: started.display.fades)
    assert started.display.log == [("push", 1), ("push", 3), ("fade", 1.0)]


def test_a_wish_made_while_the_light_is_failing_is_not_overwritten_by_the_failed_one():
    s = Sending()
    asked = []
    s.display.check = lambda: asked or asked.append(s.pusher.fade(0.0, 0.6))  # during the first call: the fade up
    s.display.faults["fade"] = [RuntimeError("fade")]
    s.pusher.fade(1.0, 0.3)
    s.run(3.0)
    assert s.display.fades == [1.0, 0.0]
