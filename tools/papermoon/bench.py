"""How fast this machine draws and sends the design.

    python3 tools/papermoon/bench.py    on the box: the panel, every effect, the memory. About two minutes
    python3 tools/papermoon/bench.py --soak 20   the same, then 20 minutes of full-screen art with the box's temperature
    python3 tools/papermoon/bench.py --no-panel   anywhere, without a screen

Prints a block to paste back.
"""

import argparse
import gc
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [p for p in (os.path.dirname(os.path.dirname(HERE)), HERE) if p not in sys.path]
import panel  # noqa: E402
from timemachine.ui.papermoon.core import FPS, H, W, to565  # noqa: E402

CLASSES = ((5, "light"), (15, "normal"), (30, "heavy"), (1e9, "TOO SLOW"))


def memory():
    try:
        with open("/proc/self/statm") as f:
            return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6
    except OSError:
        return 0.0


def heat():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return f"{int(f.read()) / 1000:.0f} C"
    except (OSError, ValueError):
        return "temperature not known"


def pace(display, fps, seconds=4.0):
    """Send pictures at `fps` and see whether the panel keeps up."""
    import numpy as np

    pictures = [np.full((H, W), k * 0x0841, ">u2") for k in range(2, 6)]
    push, late, start, i, shown = [], 0, time.monotonic(), 0, 0
    while i < seconds * fps:
        a = time.monotonic()
        display.push(pictures[i % 4], 0, 0, W, H)
        push.append((time.monotonic() - a) * 1000)
        shown += 1
        due = int((time.monotonic() - start) * fps) + 1
        late += max(0, due - i - 1)
        i = max(i + 1, due)
        time.sleep(max(0.0, start + i / fps - time.monotonic()))
    took = time.monotonic() - start
    return f"asked for {fps} a second: got {shown / took:.1f}, sending one takes {statistics.mean(push):.1f} ms (worst {max(push):.1f}), left out {late}"


def drawing(display, n=90):
    """Every effect: middle, slowest in 20 and worst of n pictures, with the time it takes to turn each into what the panel wants."""
    import samples

    out = []
    for name, draw in samples.jobs():
        try:
            for i in range(3):
                draw(i)
            ms = []
            for i in range(3, n + 3):
                a = time.perf_counter()
                data = to565(draw(i)).astype(">u2")
                ms.append((time.perf_counter() - a) * 1000)
                if i % 3 == 0:
                    display.push(data, 0, 0, W, H)
                    display.tick()
            ms.sort()
            mid = ms[n // 2]
            out.append((name, mid, ms[int(n * 0.95)], ms[-1], next(c for most, c in CLASSES if mid < most)))
            print(f"  {name:32s}{mid:6.1f} /{ms[int(n * .95)]:6.1f} /{ms[-1]:6.1f}  {out[-1][-1]}")
        except Exception as e:
            out.append((name, 0, 0, 0, f"failed: {e!r}"[:80]))
            print(" ", *out[-1])
    return out


def ahead():
    import samples

    out = []
    for name, job in samples.ahead():
        ms = []
        for _ in range(3):
            a = time.perf_counter()
            job()
            ms.append((time.perf_counter() - a) * 1000)
        out.append((name, statistics.median(ms)))
        print(f"  {name:42s}{out[-1][1]:7.0f}")
    return out


def soak(display, minutes):
    """Full-screen art, drawn here and sent on another thread, as the app will do it."""
    import samples
    from timemachine.ui.papermoon import program

    G, kinds, out = samples.gd(), list(program.SCENES), []
    sender, start, shown, minute = panel.Sender(display), time.monotonic(), 0, 0
    scene, at = program.make(kinds[0], G), 0.0
    while (now := time.monotonic() - start) < minutes * 60:
        if now - at > 30:
            at, scene = now, program.make(kinds[int(now // 30) % len(kinds)], G)
        sender.send(to565(scene.draw(6 + now - at)).astype(">u2"))
        shown += 1
        if now // 60 > minute:
            minute = int(now // 60)
            out.append(f"after {minute} min: {shown / now:.1f} a second, {heat()}, {memory():.0f} MB")
            print("  " + out[-1])
        time.sleep(max(0.0, start + shown / FPS - time.monotonic()))
        if time.monotonic() - start > shown / FPS + 0.1:
            shown = int((time.monotonic() - start) * FPS)
    sender.close()
    return out


def run(display, args):
    out = [panel.about(), f"brightness {display.brightness:g}, push path {display.path}, {heat()}, {memory():.0f} MB before drawing"]
    print("The panel first.")
    display.fade(1.0, 0.4)
    for fps in (20, 30):
        out.append(pace(display, fps))
        print("  " + out[-1])
    print("Now the drawing: middle / slowest in 20 / worst, in ms.")
    out.append("drawing, ms (middle / slowest in 20 / worst of 90):")
    out += [f"  {n:32s}{a:6.1f} /{b:6.1f} /{c:6.1f}  {k}" for n, a, b, c, k in drawing(display)]
    print("What is made ahead, in ms.")
    out.append("made ahead, on another thread, ms:")
    out += [f"  {n:42s}{ms:7.0f}" for n, ms in ahead()]
    gc.collect()
    out.append(f"{memory():.0f} MB after all of it, {heat()}")
    print("  " + out[-1])
    if args.soak:
        print(f"Full-screen art for {args.soak:g} minutes.")
        out += ["soak:"] + ["  " + x for x in soak(display, args.soak)]
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--soak", type=float, default=0, help="minutes of full-screen art afterwards")
    panel.main(p, run)
