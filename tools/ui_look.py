#!/usr/bin/env python3
"""Choose the look of the screen. A box shows the paper look by itself; `now` brings the earlier look back.

    python tools/ui_look.py now                set "look": "now" in ~/.gizzstream/ui.json, take out "paper_fps",
                                               restart the service
    python tools/ui_look.py paper              take "look" out again, restart the service
    python tools/ui_look.py paper --fps 24     also set "paper_fps", the most pictures a second (1 to 30)
    python tools/ui_look.py --no-restart now   only write the file; the look changes at the next start

Every other key of the file is kept, in its order. A file that is not a JSON object is left as it is. The restart
is the one command the sudo rule of install_service.sh allows.

This file does not import the timemachine package: it must work when the package cannot load.
"""
import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile

RESTART = ["sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]
INSTALLER_HINT = (
    "The restart was refused. Run timemachine/bin/trixie/install_service.sh once to allow it, "
    "or restart the service by hand. ui.json is already written."
)
MAX_FPS = 30


def settings_path():
    return os.path.join(os.path.expanduser("~"), ".gizzstream", "ui.json")


def read_settings(path):
    """The file as a dict, or None when it is missing. Anything but a JSON object is a ValueError."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return None
    except ValueError:
        raise ValueError("ui.json is not JSON") from None
    if not isinstance(data, dict):
        raise ValueError("ui.json is not a JSON object")
    return data


def write_settings(path, data):
    """Write a temporary file beside `path` and `os.replace` it, so the app never reads half a file. The file keeps
    its mode, and a symlink stays a symlink."""
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        mode = None
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=os.path.basename(path) + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
            f.write("\n")
        if mode is not None:
            os.chmod(temp, mode)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def fps(text):
    value = int(text)
    if not 1 <= value <= MAX_FPS:
        raise argparse.ArgumentTypeError(f"a whole number from 1 to {MAX_FPS}")
    return value


def main(argv=None, run=subprocess.run):
    """Returns the exit code: 0 done, 1 the file is written but the restart failed, 2 nothing was written."""
    parser = argparse.ArgumentParser(description="Choose the paper look or the earlier look (now).")
    parser.add_argument("look", choices=["paper", "now"],
                        help='paper: what a box shows by itself, takes the "look" line out; now: writes "look": "now"')
    parser.add_argument("--fps", type=fps, help=f"with paper: the most pictures a second, 1 to {MAX_FPS}")
    parser.add_argument("--no-restart", action="store_true", help="only write the file")
    try:
        args = parser.parse_args(argv)
        if args.look == "now" and args.fps is not None:
            parser.error("--fps goes with paper only")
    except SystemExit as stop:
        return stop.code
    path = settings_path()
    try:
        found = read_settings(path)
        data = dict(found or {})
        old = "now" if data.get("look") == "now" else "paper"  # as `load` reads it: only that text is now
        if args.look == "paper":
            data.pop("look", None)
            if args.fps is not None:
                data["paper_fps"] = args.fps
        else:
            data["look"] = "now"
            data.pop("paper_fps", None)
        if found is not None or data:  # no file is made to say paper: without one the box shows it already
            write_settings(path, data)
    except ValueError as err:
        print(f"{err}; nothing was changed", file=sys.stderr)
        return 2
    except OSError as err:
        print(f"ui.json could not be read or written ({type(err).__name__}); nothing was changed", file=sys.stderr)
        return 2
    print(f"look: {old} -> {args.look}")
    if args.no_restart:
        print("not restarted; the new look starts at the next restart")
        return 0
    try:
        code = run(RESTART, check=False).returncode
    except OSError:
        code = 1
    if code:
        print(INSTALLER_HINT, file=sys.stderr)
        return 1
    print("restarted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
