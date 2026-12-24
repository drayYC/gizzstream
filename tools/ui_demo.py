#!/usr/bin/env python3
"""Play a tour of the new screen on the Time Machine's panel and time every animation.

    python tools/ui_demo.py                   the tour, on the panel (stop the timemachine service first)
    python tools/ui_demo.py --no-panel        the same without any hardware: the timings of this machine

Flags: --flip if the picture is upside down, --rgb or --bgr if red and blue look swapped, --stock to send
whole pictures with the stock driver's image() only, --brightness B (0.1 to 1.0, default 0.65) for the backlight,
--look paper to play the tour with the paper look's two threads, --live to draw every frame as it is shown, --in-order to build the frames ahead at the moments the app does
(the default finishes them before the tour starts, which hides what the builder costs the animations).

Per animation it prints fps and the mean and worst ms of draw, push and wait (the idle from one push to the next
frame's start), the frames skipped, and `built N/M`: M frames drawn, N of them pushed from bytes made ahead.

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

    from timemachine.ui import anim, prebuild, render, screens
    from timemachine.ui.display import Display

    return SimpleNamespace(anim=anim, render=render, screens=screens, samples=ui_samples, Display=Display,
                           prebuild=prebuild, ahead=None)


def parse_args(argv):
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Play the timemachine.ui demo tour and time it.")
    parser.add_argument("--flip", action="store_true", help="turn the picture upside down (rotation 270)")
    colors = parser.add_mutually_exclusive_group()
    colors.add_argument("--rgb", action="store_true", help="force red-green-blue color order")
    colors.add_argument("--bgr", action="store_true", help="force blue-green-red color order")
    parser.add_argument("--stock", action="store_true", help="send whole pictures with the stock driver's image()")
    parser.add_argument("--brightness", type=float, default=0.65, help="backlight, 0.1 to 1.0 (default 0.65)")
    parser.add_argument("--no-panel", action="store_true", help="run without a panel or any hardware library")
    parser.add_argument("--look", choices=("now", "paper"), default="now",
                        help="which way of sending: today's (default) or the paper look's two threads")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--live", action="store_true",
                       help="draw landing, opening and closing frame by frame, as without the pre-built bytes")
    modes.add_argument("--in-order", action="store_true", dest="in_order",
                       help="build the frames during the tour, at the moments the app queues them")
    return parser.parse_args(argv)


class Ahead:
    """The landing, opening and closing frames built as the app builds them in its idle time.

    By default every holder is queued before the tour starts and the tour waits for the builder. With `in_order`
    a holder is queued by `start(kind)` at the beat where the app would queue it, so the builder runs while the
    animations before it are drawn.
    """

    WAIT = 60.0  # seconds to wait for the builder at most

    def __init__(self, eng, rotation, in_order=False):
        self.eng, self.rotation, self.in_order = eng, rotation, in_order
        self.builder = eng.prebuild.Builder(rotation)
        self.made = {}  # kind -> holder
        self.views = {}  # kind -> the view its text frames are built for
        self.seconds = 0.0

    def hold(self, kind, show, align=None):
        """Make the holder of `kind` for `show`, which the request carries, and queue it unless the tour does."""
        holder = self.eng.prebuild.Prebuilt(kind, show.collection, show.date, self.rotation, align)
        self.made[kind], self.views[kind] = holder, show
        if not self.in_order:
            self.builder.queue(holder, show)
        return holder

    def start(self, kind):
        """Queue the holder of `kind` now, at the app's moment. Does nothing unless the tour is in order."""
        if self.in_order and kind in self.made:
            self.builder.queue(self.made[kind], self.views[kind])

    def wait(self):
        """Wait until every queued holder is done; the time it took is kept."""
        started = time.monotonic()
        for holder in self.made.values():
            holder.finished.wait(max(0.0, self.WAIT - (time.monotonic() - started)))
        self.seconds = time.monotonic() - started

    def lines(self):
        """What was built: frames and bytes held per transition, and how long it took."""
        out = [f"pre-built {kind}, {len(h.frames)} frames, {sum(len(b) for b in h.frames.values())} bytes held"
               for kind, h in self.made.items()]
        if out and not self.in_order:
            out.append(f"pre-built in {self.seconds * 1000:.0f} ms")
        return out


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
    ahead = eng.ahead  # None with --live: every frame drawn as it is shown
    pre = (lambda kind, **kw: ahead.hold(kind, show, **kw)) if ahead is not None else (lambda kind, **kw: None)
    # With --in-order the app's moments: Landing when the date settles, Opening at Playing start, Closing when Ambient opens
    queue = (lambda kind: ahead.start(kind)) if ahead is not None else (lambda kind: None)
    landing, opening, closing = pre("Landing"), pre("Opening", align=0), pre("Closing")
    add("dial: settled", lambda r: (queue("Landing"), r.post(dial(day(8))))[1], 0.5, "Dial")
    add("travel through the years", lambda r: r.post(a.Travel(show, 2026)), 1.5, "Travel")
    add("landing, then the playing spin", lambda r: r.post(a.Landing(show, landing)), 0.9, "Landing")
    add("playing spin", lambda r: queue("Opening"), 2.0)
    add("hold bar fills", lambda r: r.hold(HOLD_TEXT), 1.0)
    add("hold bar released", lambda r: r.release(), 0.3, "Spin")
    add("speaker menu, the dots search",
        lambda r: r.post(a.ListMenu("Speaker", searching, 1, smp.GD_ACC, current="This box")), 1.5, "ListMenu")
    for i in range(5):
        add(f"main menu, row {i}",
            lambda r, i=i: r.post(a.Static("Menu", lambda: s.main_menu(smp.MAIN_ROWS, i, smp.GD_ACC))), 0.3,
            *(("Menu",) if i == 4 else ()))
    add("back to the music", lambda r: r.post(a.Spin(show)), 0.5, "Spin")
    add("opening into the ambient scene",
        lambda r: r.post(a.Opening(show, opening, 0 if opening is not None else None)), 1.2)
    add("ambient scene", lambda r: queue("Closing"), 2.0)
    # The Opening waits up to 36 frames for its angle, then runs 22: it is read here, 6.4 s after its post, because
    # at its own beat (1.2 s) the run is not over and the numbers would be partial
    add("the scene melts into the next, with a caption",
        lambda r: r.post(a.Ambient(replace(show, n=13, track="Morning Dew", frac=0.0), step=1, caption=True)),
        3.2, "Opening", "Ambient")
    add("closing back to the record", lambda r: r.post(a.Closing(show, closing)), 0.8, "Closing")
    add("playing spin again", lambda r: None, 1.0)
    add("pause", lambda r: r.post(a.Spin(show, "pause")), 1.0, "Spin")
    add("sleep: the light fades out", lambda r: r.sleep(), 1.0)
    add("wake: the light fades in", lambda r: r.wake(), 1.2, "Spin")
    return beats


def stat_line(label, v):
    """One line of the output: fps, average and worst draw, push and wait ms, frames skipped, frames built, the tier."""
    return (
        f"{label}: {v['fps']:.1f} fps, draw {v['draw_avg_ms']:.1f} ms (worst {v['draw_worst_ms']:.1f}), "
        f"push {v['push_avg_ms']:.1f} ms (worst {v['push_worst_ms']:.1f}), "
        f"wait {v['wait_avg_ms']:.1f} ms (worst {v['wait_worst_ms']:.1f}), skipped {v['skipped']}, "
        f"built {v['built']}/{v['frames']}, {v['tier']} fps tier, {v['frames']} frames"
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
    problems, out, status, ahead = [], [], 0, None
    interval = sys.getswitchinterval()
    try:
        # Whatever goes wrong from here on, the light goes off and the pins are released: the display closes last
        if not args.live:
            ahead = eng.ahead = Ahead(eng, display.rotation, args.in_order)
        renderer_class = eng.render.Renderer
        if args.look == "paper":
            from timemachine.ui import push

            sys.setswitchinterval(push.SWITCH_INTERVAL)  # or its numbers would not be the app's
            renderer_class = push.PaperRenderer
        renderer = renderer_class(
            display,
            on_slow_scene=lambda name, fps: problems.append(f"{name} was slow: {fps:.1f} fps"),
            on_error=lambda name, error: problems.append(f"{name} could not be drawn: {error}"),
        )
        beats = build_tour(eng) if tour is None else tour
        if ahead is not None and not args.in_order:
            print("Building the landing, opening and closing frames ahead.")
            ahead.wait()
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
        if ahead is not None:
            ahead.builder.stop()
        display.close()
        sys.setswitchinterval(interval)
    lines = [header_line(display)]
    if args.look == "paper":
        lines.append("sending: two threads (ui-push)")
    lines += [stat_line(label, v) for label, v in out] + problems
    lines += ahead.lines() if ahead is not None else ["no pre-built frames (--live)"]
    if any("(" in label for label, _ in out):
        lines.append(SAME_NAME_NOTE)
    print(f"\nThe tour took {time.monotonic() - started:.1f} s.")
    print("\n--- paste this back ---")
    print("\n".join(lines))
    return status


if __name__ == "__main__":
    sys.exit(main())
