#!/usr/bin/env python3
"""Time the gizzstream visualizer engine on the real hardware.

    python tools/pi_bench.py            math only: how long each scene takes to draw on this CPU
    python tools/pi_bench.py --screen   also push to the Time Machine's screen and play every scene
                                        for a few seconds each (stop the timemachine program first)

It changes nothing on the device. Add --flip if the picture is upside down, --rgb or --bgr if
red and blue look swapped. The last block it prints is the part to paste back.
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
import gizz_viz as viz
import gizz_ui as ui

SHOW = dict(collection="GratefulDead", date=(5, 8, 1977), venue="Barton Hall, Cornell University, Ithaca, NY",
            track="Morning Dew", n=12, N=22, frac=0.3, sbd=True)
ROT = 270 if "--flip" in sys.argv else 90
COLORS = ui.band(SHOW["collection"])[2]

def ms(fn, n=60):
    fn(); t = time.perf_counter()
    for i in range(n): fn(i)
    return 1000 * (time.perf_counter() - t) / n

def frame_bytes(sc, t):
    return viz.to_panel_bytes(sc, sc.frame(t), ROT)

print("Drawing cost on this CPU (ms per frame, draw + convert to panel bytes):")
draw = {}
for name in viz.SCENES:
    sc = viz.make_scene(name, SHOW["collection"], SHOW["date"], COLORS)
    draw[name] = ms(lambda i=0, sc=sc: frame_bytes(sc, 3 + i / 20))
    print(f"  {name:9s} {draw[name]:6.2f}")
tex = ui.art(SHOW["collection"], SHOW["date"])
rec = ms(lambda i=0: np.asarray(ui.to_panel(ui.playing(SHOW, i * 0.1745).crop((84, 0, 160, 66)), 84, 0)), 30)
print(f"  record    {rec:6.2f}   (one spin frame: rotate, light, dither; cached after the first turn)")
t0 = time.perf_counter(); ui._art.clear(); ui.art(SHOW["collection"], SHOW["date"]); art_ms = 1000 * (time.perf_counter() - t0)
print(f"  new show  {art_ms:6.0f}   (one-time record art when a show loads)")

lines = [f"scenes ms: " + " ".join(f"{k}={v:.1f}" for k, v in draw.items()), f"record ms: {rec:.1f}   new-show art ms: {art_ms:.0f}"]

if "--screen" in sys.argv:
    import board, digitalio
    import adafruit_rgb_display.st7735 as st7735
    from PIL import Image

    def bgr():
        if "--bgr" in sys.argv: return True
        if "--rgb" in sys.argv: return False
        try:
            return any(l.lower().startswith("bgr") and "true" in l.lower() for l in open(os.path.expanduser("~/.screen_desc")))
        except OSError:
            return False
    disp = st7735.ST7735R(board.SPI(), rotation=ROT, cs=None, dc=digitalio.DigitalInOut(board.D24),
                          rst=digitalio.DigitalInOut(board.D25), baudrate=40000000, width=128, height=160, bgr=bgr())
    try:
        from gpiozero import LED
        backlight = LED(19, initial_value=True)
    except Exception as e:
        print("backlight not set (", e, ")")

    def push(data):                       # whole screen, bytes already in the panel's own order
        disp._block(0, 0, 127, 159, data)

    sc = viz.make_scene("swirl", SHOW["collection"], SHOW["date"], COLORS)
    data = frame_bytes(sc, 1.0)
    direct = ms(lambda i=0: push(data), 40)
    still = Image.fromarray(viz.to_rgb(sc, sc.frame(1.0)))
    stock = ms(lambda i=0: disp.image(still), 20)
    print(f"\nPushing a full frame: direct {direct:.1f} ms, stock driver {stock:.1f} ms")
    lines.append(f"push ms: direct={direct:.1f} stock={stock:.1f}")

    print("Playing each scene for 6 s at a 20 fps target. Watch the screen.")
    for name in viz.SCENES:
        sc = viz.make_scene(name, SHOW["collection"], SHOW["date"], COLORS)
        start = time.perf_counter(); n = 0; worst = 0.0
        while time.perf_counter() - start < 6:
            t = time.perf_counter(); push(frame_bytes(sc, t - start)); dt = time.perf_counter() - t
            worst = max(worst, dt); n += 1
            time.sleep(max(0, 0.05 - dt))
        fps = n / (time.perf_counter() - start)
        print(f"  {name:9s} {fps:5.1f} fps, slowest frame {1000 * worst:5.1f} ms")
        lines.append(f"{name}: {fps:.1f} fps, worst {1000 * worst:.0f} ms")
    disp.image(ui.to_panel(ui.playing(SHOW, 0.4)))

print("\n--- paste this back ---")
print("\n".join(lines))
