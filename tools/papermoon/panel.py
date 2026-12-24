"""The panel, opened the way the app opens it, and the thread that sends the pictures. Shared by the tools that run on the box."""

import json
import os
import sys
import threading
import time

from timemachine.ui.papermoon.core import H, W


class Sender:
    """Sends pictures on a thread of its own, so that the next one can be drawn meanwhile. This is what makes 30 pictures a second possible:
    sending takes about 11 ms on the Pi 4, and numpy, Pillow and the SPI driver all let another thread run while they work.

    There is one place for a picture. `send` waits only while the last one is still on its way, so nothing queues up and what is shown is
    never older than one picture."""

    def __init__(self, display, on_shown=None):
        self.display, self.on_shown = display, on_shown
        self.box, self.lock, self.open = None, threading.Condition(), True
        self.thread = threading.Thread(target=self._run, name="ui-push", daemon=True)
        self.thread.start()

    def send(self, data, note=None):
        with self.lock:
            self.lock.wait_for(lambda: self.box is None or not self.open, 1.0)
            self.box = data, note
            self.lock.notify_all()

    def _run(self):
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.box is not None or not self.open)
                if self.box is None:
                    return
                data, note = self.box
            self.display.push(data, 0, 0, W, H)
            self.display.tick()
            if self.on_shown:
                self.on_shown(note, time.monotonic())
            with self.lock:
                self.box = None
                self.lock.notify_all()

    def close(self):
        with self.lock:
            self.open = False
            self.lock.notify_all()
        self.thread.join(2.0)


class NullPanel:
    """The panel of --no-panel: takes every picture and shows none."""

    def _block(self, x0, y0, x1, y1, data):
        pass

    def image(self, picture):
        pass


class NullDisplay:
    """For a machine without the app: --no-panel where timemachine can't be imported."""

    brightness, path = 1.0, "none"

    def push(self, *a, **k):
        return True

    def fade(self, *a, **k):
        pass

    def tick(self):
        return None

    def close(self):
        pass


def saved_brightness():
    """The brightness this box is set to, or the usual 0.65. Only reads."""
    try:
        with open(os.path.expanduser("~/.gizzstream/ui.json")) as f:
            return float(json.load(f)["brightness"])
    except Exception:
        return 0.65


def open_display(args):
    try:
        from timemachine.ui.display import Display
    except ImportError:
        sys.path.insert(0, os.path.expanduser(args.repo))
        try:
            from timemachine.ui.display import Display
        except ImportError:
            if args.no_panel:
                return NullDisplay()
            raise
    options = dict(
        upside_down=args.flip, bgr=True if args.bgr else False if args.rgb else None, brightness=args.brightness or saved_brightness()
    )
    if args.no_panel:
        light = type("NoLight", (), {"on": lambda s: None, "off": lambda s: None, "close": lambda s: None})()
        return Display(panel=NullPanel(), light=light, psychedelic_row=False, **options)
    return Display(**options)


def fade_out(display):
    display.fade(0.0, 0.3)
    while True:
        wait = display.tick()
        if wait is None:
            return
        time.sleep(wait)


def about():
    import numpy
    import PIL
    from PIL import features

    try:
        with open("/proc/device-tree/model") as f:
            box = f.read().strip("\0 \n")
    except OSError:
        box = "not a Raspberry Pi"
    return f"{box}, Python {sys.version.split()[0]}, numpy {numpy.__version__}, Pillow {PIL.__version__}, raqm {'on' if features.check('raqm') else 'off'}"


def main(parser, run):
    """Open the panel, run(display, args) -> lines to paste back, close it again, whatever happens."""
    parser.add_argument("--flip", action="store_true", help="turn the picture upside down")
    colors = parser.add_mutually_exclusive_group()
    colors.add_argument("--rgb", action="store_true", help="if red and blue look swapped")
    colors.add_argument("--bgr", action="store_true")
    parser.add_argument("--brightness", type=float, default=0.0, help="0.1 to 1.0; default: the one saved on this box")
    parser.add_argument("--repo", default="~/gizzstream")
    parser.add_argument("--no-panel", action="store_true", help="run without a screen")
    args = parser.parse_args()
    try:
        display = open_display(args)
    except Exception as e:
        print(f"Could not open the screen: {type(e).__name__}: {e}")
        print("If the app is running it holds the screen. bash play.sh stops it first and starts it again afterwards.")
        return sys.exit(1)
    out, status = [], 0
    try:
        out = run(display, args) or []
    except KeyboardInterrupt:
        status = 130
    finally:
        try:
            fade_out(display)
        except KeyboardInterrupt:
            pass
        display.close()
    if out:
        print("\n--- paste this back ---\n" + "\n".join(out) + "\n--- to here ---")
    sys.exit(status)
