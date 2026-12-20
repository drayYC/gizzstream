"""V2: of the reference pictures only the nine year-bar ones changed, and the files the spec leaves alone did not.

R16: all nine year-bar references in test/reference/ui/screens/ differ from the base, and the other
65 reference pictures (59 screens, 6 strips) are byte for byte as at the base. The comparison in
test_ui_screens.py cannot say this: it allows small differences, so a picture redrawn by mistake
could still pass there.

Spec section 5: the out-of-scope files that can be named one by one (config.py, the classic screen
code and options page, the players, Sonos, scenes, art packs, set_breaks.csv, test/conftest.py,
installer and service files) are byte for byte as at the base.

v2-base-files.json holds the SHA-256 of each of these files at the base (7a55bf8). The check reads
the files only: no git, no network, so branches, remotes and results folders do not matter.

It does not see a new file, or an out-of-scope change inside a file that the build does edit
(Archivary.py, theme.py and so on). Those are for the code review.

Default: hash the files under the current directory (the repo root).
--files FILE: judge a saved JSON object of path -> SHA-256 instead (the planted pass).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import hashlib
import json
import os
import sys

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "v2-base-files.json")


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as error:
        unevaluable(f"unreadable {path}: {error}")


def hashes(paths):
    """path -> SHA-256 under the current directory, None for a file that is not there."""
    found = {}
    for path in paths:
        try:
            with open(path, "rb") as f:
                found[path] = hashlib.sha256(f.read()).hexdigest()
        except FileNotFoundError:
            found[path] = None
    return found


def judge(base, now):
    redrawn, same = base["redrawn"], base["unchanged"]
    missing = [p for p in redrawn if now.get(p) is None]
    old = [p for p in redrawn if now.get(p) == redrawn[p]]
    touched = [p for p in same if now.get(p) != same[p]]
    for path in old:
        print(f"NOT REDRAWN {path}")
    for path in missing:
        print(f"MISSING {path}")
    for path in touched:
        print(f"{'MISSING' if now.get(path) is None else 'CHANGED'} {path}")
    problems = []
    if old:
        problems.append(f"{len(old)} of {len(redrawn)} year-bar references are still the base's")
    if missing:
        problems.append(f"{len(missing)} year-bar references are missing")
    if touched:
        problems.append(f"changed but must stay as at the base: {len(touched)} of {len(same)} files")
    if problems:
        print("V2: " + "; ".join(problems))
        return 1
    print(f"ok: {len(redrawn)} year-bar references redrawn, {len(same)} other files unchanged")
    return 0


if __name__ == "__main__":
    base_files = load(BASE)
    if len(sys.argv) == 3 and sys.argv[1] == "--files":
        sys.exit(judge(base_files, load(sys.argv[2])))
    if len(sys.argv) != 1:
        unevaluable("usage: v2-only-nine-pictures-change.py [--files FILE]")
    sys.exit(judge(base_files, hashes([*base_files["redrawn"], *base_files["unchanged"]])))
