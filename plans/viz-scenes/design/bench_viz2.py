#!/usr/bin/env python3
"""Time the pass-2 (revision B) scenes and the band-art overlay on the machine this runs on, before anything is built.

On the box (stop the service first if you use --screen):

    sudo systemctl stop timemachine
    cd ~/viz2                       # this folder, copied to the box
    ~/tm-env/bin/python bench_viz2.py --repo ~/gizzstream --screen
    sudo systemctl start timemachine

Without --screen it only does the math. It runs the repo's own tools/pi_bench.py with the new scenes added to
the scene table, so the numbers are measured exactly the way the first nine were. Paste back the last block.
"""
import argparse
import importlib.util
import os
import sys
import time


def main():
    parser = argparse.ArgumentParser(description="Bench the pass-2 scenes with tools/pi_bench.py.")
    parser.add_argument("--repo", default="~/gizzstream", help="the gizzstream checkout (default ~/gizzstream)")
    parser.add_argument("--screen", action="store_true", help="also play every scene on the panel")
    parser.add_argument("--flip", action="store_true")
    args = parser.parse_args()
    repo = os.path.abspath(os.path.expanduser(args.repo))
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:0] = [repo, here]

    import gizz_art
    import gizz_viz2 as v2
    from PIL import Image
    from timemachine.ui import scenes, theme, viz

    v2.register()

    spec = importlib.util.spec_from_file_location("pi_bench", os.path.join(repo, "tools", "pi_bench.py"))
    pi_bench = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pi_bench)
    pi_bench.main((["--screen"] if args.screen else []) + (["--flip"] if args.flip else []))

    def ms(fn, n=100):
        fn(0)
        start = time.perf_counter()
        for i in range(n):
            fn(i)
        return 1000 * (time.perf_counter() - start) / n

    # The first frame of each new scene (history scenes build theirs here; the app does this before the clock starts).
    colors = theme.band("GratefulDead")[2]
    firsts = []
    for cls in v2.NEW:
        sc = v2.make_scene2(cls.name, "GratefulDead", (5, 8, 1977), colors)
        start = time.perf_counter()
        sc.frame(0.0)
        firsts.append(f"{cls.name}={1000 * (time.perf_counter() - start):.0f}")

    # The overlay, and the ambient picture the way the app draws it (index -> RGB -> paste -> dither -> bytes).
    pack = gizz_art.pack_for("GratefulDead", colors, theme.band("GratefulDead")[1])
    sc = viz.make_scene("swirl", "GratefulDead", (5, 8, 1977), colors)
    ov = gizz_art.Overlay(pack, "swirl", "GratefulDead", (5, 8, 1977)) if pack else None
    idx = sc.frame(1.0)
    im = Image.new("RGB", (viz.W, viz.H))

    def whole(t, overlay):
        return viz.to_panel(gizz_art.ambient_picture(sc, overlay, t))

    print("first-frame ms: " + " ".join(firsts))
    if ov:
        print(f"overlay ms: stencil={ms(lambda i: ov.index(idx, 20 + i / 20)):.2f} "
              f"sprites={ms(lambda i: ov.paint(im, 55 + i / 20)):.2f}")
        print(f"ambient picture ms: plain={ms(lambda i: whole(55 + i / 20, None)):.1f} "
              f"stencil={ms(lambda i: whole(20 + i / 20, ov)):.1f} sprites={ms(lambda i: whole(55 + i / 20, ov)):.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
