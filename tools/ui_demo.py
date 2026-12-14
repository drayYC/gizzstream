#!/usr/bin/env python3
"""Play a tour of the new screen on the Time Machine's panel and time every animation.

    python tools/ui_demo.py                   the tour, on the panel (stop the timemachine service first)
    python tools/ui_demo.py --no-panel        the same without any hardware: the timings of this machine

Flags: --flip if the picture is upside down, --rgb or --bgr if red and blue look swapped, --stock to send
whole pictures with the stock driver's image() only, --brightness B (0.1 to 1.0, default 0.8) for the backlight.

The tour runs through the real renderer thread with the sample data of test/ui_samples.py and takes about
half a minute. The last block it prints, after `--- paste this back ---`, is the part to paste back.

Run it from the repo root with no install: the root is put on sys.path below. Importing this file prints
nothing and loads nothing but the standard library; the engine and the hardware load in main().
"""
import argparse
import os
import sys
import time
from dataclasses import replace
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The repo root goes first so that "python tools/ui_demo.py" finds the package in a plain clone.
sys.path.insert(0, ROOT)

FADE_OUT = 0.3  # seconds, at the end of the tour
STOP_COMMAND = "sudo systemctl stop timemachine"
HOLD_TEXT = "HOLD: RANDOM SHOW"
SAME_NAME_NOTE = "(a number in brackets marks a later run of the same animation)"


class Beat:
    """One move of the tour: `do(renderer)`, then `seconds` of looking. `names` are the animations whose numbers
    are taken when the beat is over."""

    def __init__(self, text, do, seconds, *names):
        self.text, self.do, self.seconds, self.names = text, do, seconds, names


class NullPanel:
    """The panel of --no-panel: takes every picture and shows none."""

    def _block(self, x0, y0, x1, y1, data):
        pass

    def image(self, picture):
        pass


class NoLight:
    """Given to the display of --no-panel so that it does not go looking for the pin."""

    def on(self):
        pass

    def off(self):
        pass

    def close(self):
        pass


def load_engine():
    """Import the engine, the samples and the display, and return them as one namespace."""
    # Imported here, not at the top of the file, as in pi_bench.py: the root is only on sys.path after the line above.
    from test import ui_samples

    from timemachine.ui import anim, render, screens
    from timemachine.ui.display import Display

    return SimpleNamespace(anim=anim, render=render, screens=screens, samples=ui_samples, Display=Display)


def parse_args(argv):
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Play the timemachine.ui demo tour and time it.")
    parser.add_argument("--flip", action="store_true", help="turn the picture upside down (rotation 270)")
    colors = parser.add_mutually_exclusive_group()
    colors.add_argument("--rgb", action="store_true", help="force red-green-blue color order")
    colors.add_argument("--bgr", action="store_true", help="force blue-green-red color order")
    parser.add_argument("--stock", action="store_true", help="send whole pictures with the stock driver's image()")
    parser.add_argument("--brightness", type=float, default=0.8, help="backlight, 0.1 to 1.0 (default 0.8)")
    parser.add_argument("--no-panel", action="store_true", help="run without a panel or any hardware library")
    return parser.parse_args(argv)


def build_tour(eng):
    """The beats of the tour, in the order of the brief: every kind of picture the renderer is asked for."""
    a, s, smp = eng.anim, eng.screens, eng.samples
    show = smp.GD
    day = lambda d: replace(show, date=(5, d, 1977))
    dial = lambda shown, hot=None, **options: a.Dial(shown, smp.MAY77, smp.GD_YEARS, hot=hot, **options)
    searching = tuple(smp.SPEAKERS_SEARCH)
    beats = []

    def add(text, do, seconds, *names):
        beats.append(Beat(text, do, seconds, *names))

    add("boot spin, the light fades in", lambda r: r.post(a.Boot()), 2.0)
    add("boot text changes under the turning record",
        lambda r: r.post(a.Boot(status="Loading shows", sub="Almost there")), 1.0, "Boot")
    add("dial", lambda r: r.post(dial(day(8), hint=True)), 1.0)
    add("dial: the day reel rolls", lambda r: r.post(dial(day(9), hot=1), knob=True), 0.5)
    add("dial: the day reel rolls again", lambda r: r.post(dial(day(11), hot=1), knob=True), 0.5)
    add("dial: two quick detents", lambda r: r.post(dial(day(12), hot=1), knob=True), 0.05)
    add("dial: the second one", lambda r: r.post(dial(day(13), hot=1), knob=True), 0.5)
    add("dial: back to the show", lambda r: r.post(dial(day(8), hot=1), knob=True), 0.5)
    add("dial: settled", lambda r: r.post(dial(day(8))), 0.5, "Dial")
    add("travel through the years", lambda r: r.post(a.Travel(show, 2026)), 1.5, "Travel")
    add("landing, then the playing spin", lambda r: r.post(a.Landing(show)), 0.9, "Landing")
    add("playing spin", lambda r: None, 2.0)
    add("hold bar fills", lambda r: r.hold(HOLD_TEXT), 1.0)
    add("hold bar released", lambda r: r.release(), 0.3, "Spin")
    add("speaker menu, the dots search",
        lambda r: r.post(a.ListMenu("Speaker", searching, 1, smp.GD_ACC, current="This box")), 1.5, "ListMenu")
    for i in range(5):
        add(f"main menu, row {i}",
            lambda r, i=i: r.post(a.Static("Menu", lambda: s.main_menu(smp.MAIN_ROWS, i, smp.GD_ACC))), 0.3,
            *(("Menu",) if i == 4 else ()))
    add("back to the music", lambda r: r.post(a.Spin(show)), 0.5, "Spin")
    add("opening into the ambient scene", lambda r: r.post(a.Opening(show)), 1.2, "Opening")
    add("ambient scene", lambda r: None, 2.0)
    add("the scene melts into the next, with a caption",
        lambda r: r.post(a.Ambient(replace(show, n=13, track="Morning Dew", frac=0.0), step=1, caption=True)),
        3.2, "Ambient")
    add("closing back to the record", lambda r: r.post(a.Closing(show)), 0.8, "Closing")
    add("playing spin again", lambda r: None, 1.0)
    add("pause", lambda r: r.post(a.Spin(show, "pause")), 1.0, "Spin")
    add("sleep: the light fades out", lambda r: r.sleep(), 1.0)
    add("wake: the light fades in", lambda r: r.wake(), 1.2, "Spin")
    return beats


def stat_line(label, v):
    """One line of the output: fps, average and worst draw and push ms, the tier."""
    return (
        f"{label}: {v['fps']:.1f} fps, draw {v['draw_avg_ms']:.1f} ms (worst {v['draw_worst_ms']:.1f}), "
        f"push {v['push_avg_ms']:.1f} ms (worst {v['push_worst_ms']:.1f}), {v['tier']} fps tier, {v['frames']} frames"
    )


def header_line(display):
    """What the display was set to: the first line of the block."""
    return (
        f"rotation {display.rotation}, offset {1 if display.psychedelic_row else 0}, "
        f"colour order {'bgr' if display.bgr else 'rgb'}, push path {display.path}, "
        f"brightness {display.brightness:g}, light {display.light_kind}"
    )


def make_display(eng, args):
    """The display of this run: the panel, or with --no-panel one that shows nothing and has no light."""
    options = dict(
        upside_down=args.flip, bgr=True if args.bgr else False if args.rgb else None,
        brightness=args.brightness, stock=args.stock,
    )
    if not args.no_panel:
        return eng.Display(**options)
    display = eng.Display(panel=NullPanel(), light=NoLight(), **options)
    display.light, display.light_kind = None, "none"  # nothing was claimed; say so
    return display


def fade_out(display, seconds, sleep):
    """Fade the light to nothing; the renderer thread has stopped, so this thread drives the display."""
    display.fade(0.0, seconds)
    for _ in range(1000):
        delay = display.tick()
        if delay is None:
            return
        sleep(delay)


def finish(renderer, display, pace, sleep):
    """Stop the thread and fade the light out. 0, or 130 when Ctrl-C comes again: the fade is cut short, and the
    caller closes the display."""
    try:
        if not renderer.stop():
            print("The renderer thread did not stop in time.")
        fade_out(display, FADE_OUT * pace, sleep)
    except KeyboardInterrupt:
        print("\nInterrupted again; closing the panel.")
        return 130
    return 0


def play(renderer, beats, pace, sleep, taken, out):
    """Play the beats. Appends (label, numbers) to `out` for each animation, once its beat is over."""
    for beat in beats:
        print(f"  {beat.text}")
        beat.do(renderer)
        sleep(beat.seconds * pace)
        if beat.names:
            animations = renderer.stats()["animations"]
            for name in beat.names:
                values = animations.get(name)
                if values is None or values == taken.get(name):
                    continue  # it did not run, or not since the last time it was taken
                taken[name] = values
                count = sum(1 for label, _ in out if label.split(" (")[0] == name) + 1
                label = name if count == 1 else f"{name} ({count})"
                out.append((label, values))
                print("    " + stat_line(label, values))


def main(argv=None, pace=1.0, sleep=time.sleep, tour=None):
    """Run the tour. Returns 0, 1 when the panel cannot be opened, 130 after Ctrl-C.

    `pace` scales the time of every beat, `sleep` waits, `tour` replaces the beats: the tests use all three.
    """
    args = parse_args(argv)
    eng = load_engine()
    try:
        display = make_display(eng, args)
    except Exception as error:
        print(f"Could not open the panel: {error}")
        print(f"If the Time Machine program is running it holds the panel. Stop it first with: {STOP_COMMAND}")
        return 1
    problems, out, status = [], [], 0
    try:
        # Whatever goes wrong from here on, the light goes off and the pins are released: the display closes last
        renderer = eng.render.Renderer(
            display,
            on_slow_scene=lambda name, fps: problems.append(f"{name} was slow: {fps:.1f} fps"),
            on_error=lambda name, error: problems.append(f"{name} could not be drawn: {error}"),
        )
        beats = build_tour(eng) if tour is None else tour
        print(f"Playing the tour on {'no panel' if args.no_panel else 'the panel'}. Watch the screen.")
        started = time.monotonic()
        renderer.start()
        try:
            play(renderer, beats, pace, sleep, {}, out)
        except KeyboardInterrupt:
            print("\nInterrupted.")
            status = 130
        finally:
            status = finish(renderer, display, pace, sleep) or status
    finally:
        display.close()
    lines = [header_line(display)] + [stat_line(label, v) for label, v in out] + problems
    if any("(" in label for label, _ in out):
        lines.append(SAME_NAME_NOTE)
    print(f"\nThe tour took {time.monotonic() - started:.1f} s.")
    print("\n--- paste this back ---")
    print("\n".join(lines))
    return status


if __name__ == "__main__":
    sys.exit(main())
