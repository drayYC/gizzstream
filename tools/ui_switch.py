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
import importlib.util
import json
import os
import subprocess
import sys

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


def write_options(path, changes):
    """Sets the keys of `changes` with the app's own helper, loaded by file path: the tool still imports nothing
    from the package, which may be the thing that is broken."""
    helper = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "timemachine", "ui", "optionsfile.py")
    spec = importlib.util.spec_from_file_location("optionsfile", helper)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.update_options(path, changes)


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
    write_options(path, {"UI": args.ui})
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
