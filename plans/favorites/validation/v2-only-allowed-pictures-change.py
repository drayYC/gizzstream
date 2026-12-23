"""V2: of the old reference pictures only S10a, S10b and S10c may change, the eight S25 pictures are added
and no other, and the files the spec leaves alone did not change.

R39 and ruling 13: every file under test/reference/ at the base but the three in MAY_CHANGE is byte for
byte as it was, the eight in ADDED exist, and nothing else is new there. test_ui_screens.py cannot say
this: it allows small differences, so a picture redrawn by mistake could still pass there. A picture of
MAY_CHANGE that did not change is only noted: the rule says they may.

Spec section 7: the out-of-scope files that can be named by path (OUT_OF_SCOPE, files and whole folders)
are byte for byte as at the base, none is gone and none is new. timemachine/bin/update.sh is one of them;
it is only hashed. No file's contents are ever printed, only paths.

The base is commit BASE. Its files are read from git (`git ls-tree`, blob ids); the files now are listed
by `git ls-files` (tracked, and new ones that are not ignored), read from the working tree under the
current directory (the repo root) and hashed the way git hashes a blob. In the TRACKED_ONLY folders only
tracked files count, so a run's results there cannot fail the check. No network.

It does not see an out-of-scope change inside a file that the build does edit (Archivary.py and so on):
that is for the code review. plans/favorites/ is not in git at the base, so BRIEF.md, MEMO.md and the
discovery notes cannot be compared here; the spec's front-matter pins BRIEF.md.

Default: judge the working tree.
--planted FILE: judge the base's files with FILE's entries put over them (the planted pass): a JSON
  object of path -> blob id, the intended change only.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import hashlib
import json
import os
import subprocess
import sys

BASE = "fc826bd818b0912fe86515f9e7baa9b2459d3259"
PICTURES = "test/reference"
SCREENS = "test/reference/ui/screens/"
MAY_CHANGE = tuple(f"{SCREENS}{name}.png" for name in ("S10a-menu", "S10b-menu-scrolled", "S10c-menu-end"))
ADDED = tuple(f"{SCREENS}{name}.png" for name in (
    "S25a-playing-heart", "S25b-dial-heart", "S25c-dial-heart-tapes", "S25d-favorites",
    "S25e-favorites-status", "S25f-favorites-empty", "S25g-favorite-added", "S25h-favorite-remove",
))
OUT_OF_SCOPE = (
    # the boot, the installer and the Wi-Fi setup
    "timemachine/bin",
    "timemachine/connect_network.py",
    "timemachine/wifi",
    # the classic screen
    "timemachine/controls.py",
    "timemachine/livemusic.py",
    "timemachine/m78rpm.py",
    "timemachine/main.py",
    # options, the options page, packaging and tools
    "setup.py",
    "timemachine/config.py",
    "timemachine/serve_options.py",
    "tools",
    # an earlier build's folder
    "plans/artists-fixes",
)
TRACKED_ONLY = ("plans/artists-fixes",)  # untracked files here (its results/, a state file) are not judged


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def git(*args):
    try:
        done = subprocess.run(["git", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        unevaluable(f"git {' '.join(args)}: {error}")
    if done.returncode:
        unevaluable(f"git {' '.join(args)} exited {done.returncode}: {done.stderr.strip()[:300]}")
    return [entry for entry in done.stdout.split("\0") if entry]


def base_files():
    """path -> blob id at BASE, for every file under PICTURES and OUT_OF_SCOPE."""
    found = {}
    for entry in git("ls-tree", "-r", "-z", "--full-tree", BASE, "--", PICTURES, *OUT_OF_SCOPE):
        meta, path = entry.split("\t", 1)
        found[path] = meta.split()[2]
    lost = [p for p in (*OUT_OF_SCOPE, *MAY_CHANGE) if not any(f == p or f.startswith(p + "/") for f in found)]
    if lost:
        unevaluable(f"not in {BASE[:7]}: {', '.join(lost)}")
    return found


def files_now(base):
    """path -> git blob id of the file in the working tree, None when it is not there."""
    whole = [p for p in (PICTURES, *OUT_OF_SCOPE) if p not in TRACKED_ONLY]
    listed = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *whole)
    listed += git("ls-files", "-z", "--cached", "--", *TRACKED_ONLY)
    found = {}
    for path in {*base, *ADDED, *listed}:
        if os.path.basename(path) == ".DS_Store":
            continue
        try:
            with open(path, "rb") as f:
                data = f.read()
        except FileNotFoundError:
            found[path] = None
            continue
        except OSError as error:
            unevaluable(f"unreadable {path}: {error.strerror}")
        found[path] = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    return found


def judge(base, now):
    fixed = [p for p in sorted(base) if p not in MAY_CHANGE]
    missing = [p for p in ADDED if now.get(p) is None]
    gone = [p for p in MAY_CHANGE if now.get(p) is None]
    touched = [p for p in fixed if now.get(p) != base[p]]
    extra = [p for p in sorted(now) if now[p] is not None and p not in base and p not in ADDED]
    for path in (*missing, *gone):
        print(f"MISSING {path}")
    for path in touched:
        print(f"{'MISSING' if now.get(path) is None else 'CHANGED'} {path}")
    for path in extra:
        print(f"NEW {path}")
    problems = []
    if missing:
        problems.append(f"{len(missing)} of {len(ADDED)} new S25 pictures are missing")
    if gone:
        problems.append(f"{len(gone)} of the S10 pictures are gone")
    if touched:
        problems.append(f"changed but must stay as at the base: {len(touched)} of {len(fixed)} files")
    if extra:
        problems.append(f"{len(extra)} new files where none is allowed")
    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    for path in MAY_CHANGE:
        if now[path] == base[path]:
            print(f"NOTE unchanged, which is allowed: {path}")
    print(f"ok: {len(ADDED)} S25 pictures added, {len(fixed)} other files as at {BASE[:7]}, nothing else new")
    return 0


if __name__ == "__main__":
    base = base_files()
    if len(sys.argv) == 3 and sys.argv[1] == "--planted":
        try:
            with open(sys.argv[2], encoding="utf-8") as f:
                planted = json.load(f)
        except (OSError, ValueError) as error:
            unevaluable(f"unreadable {sys.argv[2]}: {error}")
        sys.exit(judge(base, {**base, **planted}))
    if len(sys.argv) != 1:
        unevaluable("usage: v2-only-allowed-pictures-change.py [--planted FILE]")
    sys.exit(judge(base, files_now(base)))
