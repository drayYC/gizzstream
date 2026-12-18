#!/usr/bin/env python3
"""Time the gizzstream visualizer engine (timemachine.ui) on the machine it runs on.

    python tools/pi_bench.py            math only: how long each scene takes to draw on this CPU
    python tools/pi_bench.py --screen   also push to the Time Machine's screen and play every scene
                                        for a few seconds each (stop the timemachine service first)

It changes nothing on the device. The screen runs go through the new display, so the offset of a psychedelic
panel is honoured (it comes from ~/.screen_desc, as for the classic screen) and the light stays off until the
first picture has reached the panel. Add --flip if the picture is upside down, --rgb or --bgr if
red and blue look swapped. The last block it prints is the part to paste back.

Run it from the repo root with no install: the root is put on sys.path below. Importing this file
prints nothing and touches no hardware; everything happens in main().
"""
import argparse
import os
import sys
import time
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The repo root goes first so that "python tools/pi_bench.py" finds the package in a plain clone.
sys.path.insert(0, ROOT)

COLLECTION = "GratefulDead"
DATE = (5, 8, 1977)
FRAMES = 60
SPIN_FRAMES = 30
SPIN_STEP = 0.1745  # radians per spin frame
FRAME_TIME = 0.05  # 20 fps target while playing on the screen


def load_engine():
    """Import numpy, Pillow and the timemachine.ui modules, and return them as one namespace."""
    # Imported inside this function, not at the top of the file: the pre-commit autopep8 pass may move
    # module-level imports above the sys.path line, and then a plain clone would not find timemachine.ui.
    import numpy as np
    from PIL import Image

    from timemachine.ui import artpack, overlay, records, scenes, screens, theme, viz

    return SimpleNamespace(
        np=np, Image=Image, artpack=artpack, overlay=overlay, records=records, scenes=scenes, screens=screens,
        theme=theme, viz=viz,
    )


def parse_args(argv):
    """Read the command line."""
    parser = argparse.ArgumentParser(description="Time the timemachine.ui engine.")
    parser.add_argument("--screen", action="store_true", help="also push to the real screen and play every scene")
    parser.add_argument("--flip", action="store_true", help="turn the picture upside down (rotation 270)")
    colors = parser.add_mutually_exclusive_group()
    colors.add_argument("--rgb", action="store_true", help="force red-green-blue color order")
    colors.add_argument("--bgr", action="store_true", help="force blue-green-red color order")
    return parser.parse_args(argv)


def ms(fn, n=FRAMES):
    """Average milliseconds of fn(i) over n calls, after one untimed warm-up call."""
    fn(0)
    start = time.perf_counter()
    for i in range(n):
        fn(i)
    return 1000 * (time.perf_counter() - start) / n


def run_math(eng, rotation):
    """Time the scenes, the record spin and the first drawing of a show; print them and return the numbers."""
    colors = eng.theme.band(COLLECTION)[2]
    accent = eng.theme.band(COLLECTION)[1]
    print("Drawing cost on this CPU (ms per frame, draw + convert to panel bytes):")
    draw = {}
    for name in eng.scenes.SCENES:
        scene = eng.viz.make_scene(name, COLLECTION, DATE, colors)

        def one_frame(i, scene=scene):
            return eng.viz.to_panel_bytes(scene, scene.frame(3 + i / 20), rotation)

        draw[name] = ms(one_frame)
        print(f"  {name:9s} {draw[name]:6.2f}")

    tex = eng.records.art(COLLECTION, DATE)

    def spin_frame(i):
        # The part of the Playing screen that turns: the record on a black box, dithered at the box's place.
        disc = eng.records.record(tex, 50, i * SPIN_STEP, ring=accent)
        box = eng.Image.new("RGB", (76, 66), (0, 0, 0))
        box.paste(disc, (2, -16), disc)
        return eng.np.asarray(eng.viz.to_panel(box, 84, 0))

    record_ms = ms(spin_frame, SPIN_FRAMES)
    print(f"  record    {record_ms:6.2f}   (one spin frame: rotate, light, dither; cached after the first turn)")
    eng.records.clear_art()
    start = time.perf_counter()
    eng.records.art(COLLECTION, DATE)
    art_ms = 1000 * (time.perf_counter() - start)
    print(f"  new show  {art_ms:6.0f}   (one-time record art when a show loads)")
    return draw, record_ms, art_ms


def math_lines(draw, record_ms, art_ms):
    """The first lines of the paste-back block."""
    return [
        "scenes ms: " + " ".join(f"{name}={value:.1f}" for name, value in draw.items()),
        f"record ms: {record_ms:.1f}   new-show art ms: {art_ms:.0f}",
    ]


def resident_mb():
    """This process's memory in MB. Linux: the current resident set. Elsewhere only the peak is known (macOS
    reports it in bytes, other systems in KB), so growth measured with it shows the peak's growth."""
    try:
        with open("/proc/self/status") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except OSError:
        pass
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024 if sys.platform == "darwin" else 1024)


def run_packs(eng):
    """Convert every band's art pack from scratch and return the `art packs:` line.

    Must run before anything else that draws a scene: roses, flash and dvd convert packs too, and a pack that is
    already in the cache would be counted as free.
    """
    bands = sorted(
        name for name in os.listdir(eng.artpack.BUILTIN_ROOT)
        if os.path.isdir(os.path.join(eng.artpack.BUILTIN_ROOT, name))
    )
    eng.artpack.clear()
    before = resident_mb()
    start = time.perf_counter()
    for band in bands:
        eng.artpack.pack_for(band)  # default roots, so a box's own packs are counted too
    spent = 1000 * (time.perf_counter() - start)
    grown = max(0.0, resident_mb() - before)  # a dip from the allocator's give-backs is not a negative cost
    return f"art packs: {len(bands)} bands converted in {spent:.0f} ms, +{grown:.1f} MB"


def run_art(eng):
    """Time the first frame of every scene, the band art over a swirl, and the whole ambient picture.

    Returns the three paste-back lines. A band with no pack prints `-` for the values that need one.
    """
    colors = eng.theme.band(COLLECTION)[2]
    firsts = []
    for name in eng.scenes.SCENES:
        scene = eng.viz.make_scene(name, COLLECTION, DATE, colors)
        start = time.perf_counter()
        scene.frame(0.0)
        firsts.append(f"{name}={1000 * (time.perf_counter() - start):.0f}")

    swirl = eng.viz.make_scene("swirl", COLLECTION, DATE, colors)
    art = eng.overlay.prepare(eng.artpack.pack_for(COLLECTION))

    def whole(t, overlay):
        return eng.viz.to_panel(eng.screens.scene_frame(swirl, t, overlay))

    plain = f"{ms(lambda i: whole(55 + i / 20, None)):.1f}"
    stencil = sprites = stencil_whole = sprites_whole = "-"
    if art is not None:
        ov = eng.overlay.Overlay(art, "swirl", COLLECTION, DATE)
        idx = swirl.frame(1.0)
        im = eng.Image.new("RGB", (eng.viz.W, eng.viz.H))
        stencil = f"{ms(lambda i: ov.index(idx, 20 + i / 20)):.2f}"
        sprites = f"{ms(lambda i: ov.paint(im, 55 + i / 20)):.2f}"
        stencil_whole = f"{ms(lambda i: whole(20 + i / 20, ov)):.1f}"
        sprites_whole = f"{ms(lambda i: whole(55 + i / 20, ov)):.1f}"
    return [
        "first-frame ms: " + " ".join(firsts),
        f"overlay ms: stencil={stencil} sprites={sprites}",
        f"ambient picture ms: plain={plain} stencil={stencil_whole} sprites={sprites_whole}",
    ]


def screen_wants_bgr(args):
    """Color order: the flags win, then a bgr line set to true in ~/.screen_desc, as the classic screen reads it."""
    if args.bgr:
        return True
    if args.rgb:
        return False
    from timemachine.ui.display import screen_flags  # the one reader the classic screen uses too

    return screen_flags()["bgr"]


def open_display(flip, bgr):
    """The panel and its backlight through timemachine.ui.display, as the new UI opens them, at full light.

    The hardware libraries load here and nowhere else. The offset of a psychedelic panel comes from ~/.screen_desc.
    """
    from timemachine.ui.display import Display

    disp = Display(upside_down=flip, bgr=bgr, brightness=1.0)
    disp.fade(1.0, 0)  # full light, which comes on with the first picture
    return disp


def push_frame(disp, data):
    """One whole frame, already in the panel's own byte order, through the display."""
    return disp.push_rotated(data, 0, 0, 160, 128)


def play_scene(eng, disp, name, colors, rotation, seconds):
    """Push one scene for `seconds` at the 20 fps target; return (frames per second, slowest frame in seconds)."""
    scene = eng.viz.make_scene(name, COLLECTION, DATE, colors)
    start = time.perf_counter()
    frames = 0
    worst = 0.0
    while frames == 0 or time.perf_counter() - start < seconds:
        began = time.perf_counter()
        push_frame(disp, eng.viz.to_panel_bytes(scene, scene.frame(began - start), rotation))
        spent = time.perf_counter() - began
        worst = max(worst, spent)
        frames += 1
        time.sleep(max(0, FRAME_TIME - spent))
    return frames / (time.perf_counter() - start), worst


def run_screen(eng, args, rotation, scene_seconds):
    """Time a full push both ways, play every scene, and return the paste-back lines."""
    colors = eng.theme.band(COLLECTION)[2]
    disp = open_display(args.flip, screen_wants_bgr(args))
    swirl = eng.viz.make_scene("swirl", COLLECTION, DATE, colors)
    data = eng.viz.to_panel_bytes(swirl, swirl.frame(1.0), rotation)
    still = eng.Image.fromarray(eng.viz.to_rgb(swirl, swirl.frame(1.0)))
    direct = ms(lambda i: push_frame(disp, data), 40)
    stock = ms(lambda i: disp.panel.image(still), 20)
    print(f"\nPushing a full frame: direct {direct:.1f} ms, stock driver {stock:.1f} ms")
    lines = [f"push ms: direct={direct:.1f} stock={stock:.1f}"]

    print(f"Playing each scene for {scene_seconds:g} s at a 20 fps target. Watch the screen.")
    for name in eng.scenes.SCENES:
        fps, worst = play_scene(eng, disp, name, colors, rotation, scene_seconds)
        print(f"  {name:9s} {fps:5.1f} fps, slowest frame {1000 * worst:5.1f} ms")
        lines.append(f"{name}: {fps:.1f} fps, worst {1000 * worst:.0f} ms")
    disp.panel.image(still)  # leave a frame of the swirl scene on the panel
    return lines


def main(argv=None, scene_seconds=6.0):
    """Run the bench. Returns 0; the paste-back block is the last thing printed."""
    args = parse_args(argv)
    rotation = 270 if args.flip else 90
    eng = load_engine()
    packs = run_packs(eng)  # first: the scenes timed next would convert the packs and hide the cost
    draw, record_ms, art_ms = run_math(eng, rotation)
    lines = math_lines(draw, record_ms, art_ms) + run_art(eng) + [packs]
    if args.screen:
        lines += run_screen(eng, args, rotation, scene_seconds)
    print("\n--- paste this back ---")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
