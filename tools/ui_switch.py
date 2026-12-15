#!/usr/bin/env python3
"""Choose the screen of the Time Machine: the new one (gizz) or the classic one.

    python tools/ui_switch.py gizz              set UI to gizz in ~/.timemachine_options.txt, restart the service
    python tools/ui_switch.py classic           and back
    python tools/ui_switch.py --no-restart gizz only write the key; the screen changes at the next start

Every other key of the options file is kept. The file holds Plex logins, so the tool prints the old and new
value of UI and nothing else from it. The restart is the one command the sudo rule of install_service.sh allows.

This file does not import the timemachine package: it must work when the package cannot load.
"""
import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile

OPTIONS_NAME = ".timemachine_options.txt"
RESTART = ["sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]
INSTALLER_HINT = (
    "The restart was refused. Run timemachine/bin/trixie/install_service.sh once to allow it, "
    "or restart the service by hand. The UI key is already written."
)


def options_path():
    return os.path.join(os.path.expanduser("~"), OPTIONS_NAME)


def read_options(path):
    """The options as a dict: {} when the file is missing. Anything but a JSON object is an error."""
    try:
        with open(path) as f:
            options = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        raise ValueError("the options file is not JSON") from None
    if not isinstance(options, dict):
        raise ValueError("the options file is not a JSON object")
    return options


def write_options(path, options):
    """Writes through a temp file in the folder of the real file (a symlink keeps its link), with the old file
    mode, so the service never reads half a file."""
    target = os.path.realpath(path)
    try:
        mode = stat.S_IMODE(os.stat(target).st_mode)
    except FileNotFoundError:
        mode = 0o600
    fd, temp = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".options-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(options, f, indent=1)
        os.chmod(temp, mode)
        os.replace(temp, target)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def main(argv=None, run=subprocess.run):
    """Returns the exit code: 0 done, 1 the key is written but the restart failed, 2 bad input and nothing written."""
    parser = argparse.ArgumentParser(description="Choose the gizz or the classic screen.")
    parser.add_argument("ui", choices=["gizz", "classic"])
    parser.add_argument("--no-restart", action="store_true", help="only write the key")
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return stop.code
    path = options_path()
    try:
        options = read_options(path)
    except ValueError as err:
        print(f"{err}; nothing was changed", file=sys.stderr)
        return 2
    old = options.get("UI", "(not set)")
    options["UI"] = args.ui
    write_options(path, options)
    print(f"UI: {old} -> {args.ui}")
    if args.no_restart:
        print("not restarted; the new screen starts at the next restart")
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
