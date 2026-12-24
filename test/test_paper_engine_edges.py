"""Edges of the paper engine that test_paper_engine.py, whose harness this uses, does not reach."""
import sys
import threading
import time

import numpy as np
import pytest
from PIL import Image

from timemachine.ui import anim, push, screens

from .test_paper_engine import (  # noqa: F401  (the fixtures are used by their names)
    BAD_ARRAYS, BAR_ROWS, BAR_TEXT,LIMIT, NOTICE, PAPER_AT_20, ROOT, Broken, Last, Packed, Sending, Stepped, busy,
    dithered, live, load_file, marks, no_ui_thread_left, noise, on_a_thread, panel_takes_nothing, paper, picture,
    render_mod, shows, started, still, stepped, under_bar, wait_until,
)


class SlowToDraw(Packed):
    """A still picture number 7 whose `frame()` calls `draw` first, to keep the drawing thread in it."""

    crossfades = False  # or the post itself would wait for the picture before it

    def __init__(self, draw):
        super().__init__(picture(7))
        self.draw = draw

    def start(self, shared):
        run = super().start(shared)
        frame = run.frame
        run.frame = lambda i: self.draw() or frame(i)
        return run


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


def test_a_stop_while_a_frame_is_being_drawn_still_puts_it_on_the_panel(live):
    # The sender must not be told to finish before the drawing side has handed over what it is working on
    entered, release = threading.Event(), threading.Event()
    live.renderer.post(SlowToDraw(lambda: entered.set() or release.wait(LIMIT) and None))
    try:
        assert entered.wait(LIMIT)
        thread, returned = on_a_thread(lambda: live.renderer.stop(LIMIT))
        wait_until(lambda: live.renderer._stopped)
        thread.join(0.05)
        assert thread.is_alive()
    finally:
        release.set()
    thread.join(LIMIT)
    assert returned == [True] and np.array_equal(live.panel.picture, picture(7))


def test_one_timeout_covers_the_wait_for_both_threads(live, monkeypatch):
    # The drawing thread takes 0.7 s of the 1 s, so the sender, stuck for good, may only be given the rest.
    # Given the whole second again, the call would take 1.7 s
    monkeypatch.setattr(push, "SEND_WAIT", 0.02)
    entered = threading.Event()
    live.display.hold()
    live.renderer.post(still(1))
    assert live.display.entered.wait(LIMIT)
    live.renderer.post(SlowToDraw(lambda: entered.set() or busy(0.7)))
    assert entered.wait(LIMIT)
    began = time.monotonic()
    assert not live.renderer.stop(1.0)
    took = time.monotonic() - began
    assert not live.renderer._thread.is_alive()  # or the sender was never waited for
    assert took < 1.45


@pytest.mark.parametrize("refused", (False, True), ids=("taken", "refused"))
def test_a_shutdown_tries_its_own_last_frame_before_the_light_fades_out(paper, refused):
    paper.renderer.post(still(1))
    paper.run(1.0)
    events, real_push, real_fade = [], paper.display.push, paper.display.fade
    paper.display.push = lambda data, *box: events.append(int(data[0, 0])) or real_push(data, *box)
    paper.display.fade = lambda to, seconds: events.append(("fade", to)) or real_fade(to, seconds)
    if refused:
        panel_takes_nothing(paper)
    paper.renderer.post(Last(picture(2), picture(3)))
    paper.run(3.0)
    assert ("fade", 0.0) in events
    assert events[events.index(("fade", 0.0)) - 1] == 3


def test_the_numbers_of_the_paper_look_keep_draw_and_push_apart(paper):
    draws = [0.010, 0.250, None, None, 0.010, 0.010]  # the second is so slow that the grid passes the next two
    pushes = [0.025, 0.025, 0.025, 0.045]
    image = Image.new("RGB", (160, 128))
    ahead = np.zeros((160, 128), ">u2")  # bytes made ahead: every such frame but the first is sent as they are
    real_push = paper.display.push
    real_rotated = paper.display.push_rotated

    def slow(send):
        def sent(*args):
            paper.clock.advance(pushes.pop(0))
            return send(*args)

        return sent

    class Run:
        rate, length = 10.0, len(draws)

        def frame(self, i):
            paper.clock.advance(draws[i])
            return anim.Frame(lambda: image, panel=ahead)

    class Timed:
        name, after = "Timed", None

        def start(self, shared):
            return Run()

    paper.display.push, paper.display.push_rotated = slow(real_push), slow(real_rotated)
    paper.renderer.post(Timed())
    paper.run(2.0)
    got = paper.renderer.stats()["animations"]["Timed"]
    assert (got["frames"], got["skipped"], got["built"]) == (4, 2, 3)
    assert (got["draw_avg_ms"], got["draw_worst_ms"]) == pytest.approx((70.0, 250.0))
    assert (got["push_avg_ms"], got["push_worst_ms"]) == pytest.approx((30.0, 45.0))
