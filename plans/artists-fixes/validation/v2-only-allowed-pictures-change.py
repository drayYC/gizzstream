"""V2: of the reference pictures only S18-fetch-failed changed and the two new Collecting ones were added,
and the files the spec leaves alone did not change.

R14 and ruling 12: S18-fetch-failed differs from the base, S03b-collecting-many and
S03c-collecting-many-start exist, and every other file under test/reference/ at the base (S03-collecting
among them) is byte for byte as it was. test_ui_screens.py cannot say this: it allows small
differences, so a picture redrawn by mistake could still pass there.

Spec section 4: the out-of-scope files that can be named one by one (OUT_OF_SCOPE) are byte for byte
as at the base. timemachine/bin/update.sh is out of scope too but is not read: it holds a key.
test/test_harness.py holds the classic reader's tests, which spec 2.10 keeps unchanged.

The base is commit BASE. The base's files are read from git (`git ls-tree`, blob ids); the files
now are read from the working tree under the current directory (the repo root) and hashed the way
git hashes a blob. No network.

It does not see an out-of-scope change inside a file that the build does edit (Archivary.py and so
on), or a new picture with another name (test_ui_screens.py's SCREEN_NAMES test sees that). Those
are for the code review.

Default: judge the working tree.
--planted FILE: judge the base's files with FILE's entries put over them (the planted pass): a JSON
  object of path -> blob id, the intended change only.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import hashlib
import json
import subprocess
import sys

BASE = "07a810b0a045c30c30a8a21917ff59bfbcba92e3"
REDRAWN = ("test/reference/ui/screens/S18-fetch-failed.png",)
ADDED = ("test/reference/ui/screens/S03b-collecting-many.png",
         "test/reference/ui/screens/S03c-collecting-many-start.png")
OUT_OF_SCOPE = (
    "README.md",
    "setup.py",
    "test/conftest.py",
    "test/test_harness.py",
    "timemachine/GD.py",
    "timemachine/config.py",
    "timemachine/controls.py",
    "timemachine/main.py",
    "timemachine/metadata/artists.json",
    "timemachine/metadata/set_breaks.csv",
    "timemachine/serve_options.py",
    "timemachine/sonos.py",
    "timemachine/bin/board_version.sh",
    "timemachine/bin/calibrate.service",
    "timemachine/bin/calibrate.sh",
    "timemachine/bin/connect_network.service",
    "timemachine/bin/make_image.sh",
    "timemachine/bin/pulseaudio.service",
    "timemachine/bin/serve_options.service",
    "timemachine/bin/services.sh",
    "timemachine/bin/timemachine.service",
    "timemachine/bin/trixie/gizzstream-update.service",
    "timemachine/bin/trixie/install_service.sh",
    "timemachine/bin/trixie/timemachine.service",
    "timemachine/bin/update.service",
)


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
    return done.stdout


def base_files():
    """path -> blob id at BASE, for every file under test/reference/ and every OUT_OF_SCOPE path."""
    found = {}
    for line in git("ls-tree", "-r", "--full-tree", BASE, "--", "test/reference", *OUT_OF_SCOPE).splitlines():
        meta, path = line.split("\t", 1)
        found[path] = meta.split()[2]
    lost = [p for p in (*OUT_OF_SCOPE, *REDRAWN) if p not in found]
    if lost:
        unevaluable(f"not in {BASE[:7]}: {', '.join(lost)}")
    return found


def blob_ids(paths):
    """path -> git blob id of the file under the current directory, None when it is not there."""
    found = {}
    for path in paths:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except FileNotFoundError:
            found[path] = None
            continue
        found[path] = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    return found


def judge(base, now):
    same = {p: b for p, b in base.items() if p not in REDRAWN}
    old = [p for p in REDRAWN if now.get(p) in (None, base[p])]
    missing = [p for p in ADDED if now.get(p) is None]
    touched = [p for p in sorted(same) if now.get(p) != same[p]]
    for path in old:
        print(f"{'MISSING' if now.get(path) is None else 'NOT REDRAWN'} {path}")
    for path in missing:
        print(f"MISSING {path}")
    for path in touched:
        print(f"{'MISSING' if now.get(path) is None else 'CHANGED'} {path}")
    problems = []
    if old:
        problems.append("S18-fetch-failed is still the base's picture")
    if missing:
        problems.append(f"{len(missing)} of {len(ADDED)} new Collecting references are missing")
    if touched:
        problems.append(f"changed but must stay as at the base: {len(touched)} of {len(same)} files")
    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    print(f"ok: S18 redrawn, {len(ADDED)} Collecting references added, {len(same)} other files as at {BASE[:7]}")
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
    sys.exit(judge(base, blob_ids([*base, *ADDED])))
