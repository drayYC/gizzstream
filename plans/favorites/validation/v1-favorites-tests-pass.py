"""V1: the whole test/ suite passes offline, to its end, and the spec's new test file ran.

The spec (`test-file:` line) names test/test_favorites.py, new in this build. No test anywhere may
fail or error, and none may be skipped (or xfail): a test that did not run proves nothing. At the
base no test was skipped. test/test_archivary.py is not collected (conftest.py keeps it out unless
GIZZ_ARCHIVE_TESTS=1: it runs sudo and needs the network), so this check says nothing about it,
and it never sets that variable.

Spec section 5 names the new file's tests test_r<n>_... for requirement n. This check needs a
passing one in test_favorites.py for each requirement whose tests are in that file: R1 to R38, R40
and R41. R39's tests are in older files, R42 is the older suites themselves (this whole run), and
R43 has no test. It also needs, among the passing tests of older files (NAMED):
- test_ui_screens.py: test_screen_parity for the eight S25 pictures and S10a, S10b and S10c, and
  the render-tool comparison (R39);
- test_ui_app.py: the test that Stop, Year and Month holds do nothing with favorites off (R3, R42);
- test_artists_fixes.py: the golden track lists, every fixture, both settings (R38);
- test_art_packs.py: no ~/.gizzstream is made (R17).
That the pictures changed, or did not, byte for byte, is V2's question.

The suite must not be cut short: the XML holds at least BASE_TESTS tests (the spec removes no
test) and as many as pytest collected (count_collected.py).

This check reads names and results only. Whether the tests prove what the requirements ask is for
the code review.

Default: run every test_*.py and *_test.py under test/ with pytest from the current directory (the repo
root), then judge the JUnit XML. The files run in groups, each in a pytest process of its own: GROUPS of them side by
side, then one more with the files that need a quieter machine (see SECONDS). Every file is in exactly
one group; the results are put together and judged as one run.
--keep-cases FILE: run as default and also save the results as JSON to FILE (used once, at the
  base, to capture the planted pass's input).
--cases FILE [--add FILE]: judge saved results instead (the planted pass): the base's results with
  the intended change's added passing tests. It needs no git and no venv.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

Each group runs with a HOME, a TMPDIR and logs of its own inside this run's temporary folder, so a test
cannot touch the owner's real files (the options file, ~/.gizzstream/), and with no_network.py loaded,
which blocks and records any connection or name look-up that leaves this machine (127.0.0.1 and
localhost are allowed: the fake archive.org and the box's file server run there). A recorded attempt fails the
check. The block covers pytest's own process, not a program that a test starts. Of this process's
environment, pytest is given only the variables in KEPT_ENV. The folder's name holds
MASON_VALIDATION_RUN_ID, so a retry overwrites nothing, and it is removed at the end.
GIT_ALLOW_PROTOCOL=file makes every git a test starts refuse any remote that is not a folder on
this machine (the updater tests use file remotes).
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

# For all the groups together. Timed at the base (fc826bd, 2026-12-23, these groups, the Mac at a load of
# 9 to 15): 229 s, 223 s, 147 s, 224 s, 141 s and 315 s, wall clock, each with the results of the serial
# run (381 s to 583 s). The limit is above 3 times the slowest run (945 s); plan.json's timeout_s is this
# plus 60. In one serial run an old test with a 1 s limit failed under load (test_showdata.py,
# test_adversarial_text, 1.12 s); if that happens again, the check fails and is not loosened.
PYTEST_LIMIT_S = 1140
LEFT_OUT = "test_archivary.py"  # conftest.py refuses it when it is named on the command line
# The files that run side by side, in GROUPS pytest processes, and the seconds each took at the base (its
# tests' times in the JUnit XML), used only to balance the groups. test_updater.py is longer than any
# group of the others, so a fourth process would save nothing.
GROUPS = 3
SECONDS = {
    "test_updater": 73, "test_ui_engine": 30, "test_viz_scenes": 19, "test_ui_render": 11, "test_ui_screens": 10,
    "test_artists": 4, "test_ui_polish": 4, "test_wifi_web": 4, "test_best_tape": 2, "test_harness_hooks": 2,
    "test_show_end": 2, "test_ui_input": 2, "test_best_tape_app": 1, "test_fix_pack": 1, "test_harness": 1,
    "test_sonos_buttons": 1, "test_sonos_extra": 1, "test_sonos_length": 1, "test_this_day": 1,
    "test_updater_texts": 1, "test_wifi_nm": 1, "test_wifi_packaging": 1, "test_wifi_setup": 1,
}
# Every other file runs after those, in one more process. Six have real-time limits with little room:
# test_showdata (1 s), test_artists_fixes (a 0.5 s stall), test_art_packs (0.05 s, 0.25 s and a speed
# ratio), test_ui_app (5 ms), test_ui_menus (0.25 s) and test_sonos (0.55 s with a 0.3 s wait in it). A
# file this table does not know, such as the new test_favorites.py, may have such limits too.

# Tests collected at this build's base (fc826bd, 2026-12-22).
BASE_TESTS = 7307
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The spec's new test file, which does not exist before the build, and the requirements tested in it.
REQUIRED = "test_favorites"
REQUIREMENTS = (*range(1, 39), 40, 41)
PICTURES = (
    "S10a-menu", "S10b-menu-scrolled", "S10c-menu-end",
    "S25a-playing-heart", "S25b-dial-heart", "S25c-dial-heart-tapes", "S25d-favorites",
    "S25e-favorites-status", "S25f-favorites-empty", "S25g-favorite-added", "S25h-favorite-remove",
)
# test_artists_fixes.py's GOLDEN_IDS: the tapes whose track lists must stay as they are.
GOLDEN = tuple(
    f"test_r8_a_flac_or_shorten_tape_has_the_tracks_the_base_code_gave[{page}-{lossless}]"
    for page in ("gd1977-05-08.sbd.cantor.sacks.266.shnf", "kglw2024-09-01.SBD", "gd1977-05-08.sbd.cube.87486.flac16")
    for lossless in (False, True)
)
# Older files: tests that must be among the passing ones, by exact name.
NAMED = {
    "test_ui_screens": (
        *(f"test_screen_parity[{name}]" for name in PICTURES),
        "test_tool_renders__the_pictures_are_the_panel_converted_references",
    ),
    "test_ui_app": (
        "test_holds__the_select_label_follows_the_dialled_date_and_stop_year_and_month_holds_do_nothing",
    ),
    "test_artists_fixes": GOLDEN,
    "test_art_packs": ("test_r10_add_expands_the_root_and_never_defaults_it",),
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge(keep=None):
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-favorites-v1-{run_id}-")
    try:
        rows, exit_code, attempts, collected, cut = run_pytest(folder)
        if keep:
            save(keep, rows, collected)
        return judge(rows, exit_code, attempts, collected, cut)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def need_git():
    """The updater's tests use the real git. Without it they would fail one by one and hide the reason."""
    git = shutil.which("git")
    if git is None:
        unevaluable("git is not on PATH, and the tests need the real git")
    try:
        # Run it too: on a Mac without the developer tools, /usr/bin/git exists but does not work.
        works = subprocess.run([git, "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        works = False
    if not works:
        unevaluable(f"{git} is on PATH but does not run")


def read(path):
    """A file's text, or "" if it was never written."""
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def split_files():
    """(groups that run side by side, the group that runs after them), each a sorted list of paths."""
    # pytest's two default patterns; a set, because a name such as test_x_test.py matches both.
    found = {p for name in ("test_*.py", "*_test.py") for p in glob.glob(f"test/**/{name}", recursive=True)}
    files = sorted(p for p in found if os.path.basename(p) != LEFT_OUT)
    if not files:
        unevaluable("no test files under test/ in the current directory")
    seconds = {p: SECONDS.get(os.path.basename(p)[:-3]) for p in files}
    groups, loads = [[] for _ in range(GROUPS)], [0] * GROUPS
    for path in sorted((p for p in files if seconds[p] is not None), key=lambda p: -seconds[p]):
        least = loads.index(min(loads))
        groups[least].append(path)
        loads[least] += seconds[path]
    groups, late = [sorted(g) for g in groups if g], [p for p in files if seconds[p] is None]
    if sorted(sum(groups, late)) != files:
        unevaluable("a test file is in no group or in two")
    return groups, late


def start_pytest(python, folder, files):
    """Start one group's pytest, with everything it writes in `folder`."""
    for name in ("home", "tmp"):
        os.makedirs(os.path.join(folder, name))
    env = {k: os.environ[k] for k in KEPT_ENV if k in os.environ}
    env.update(HOME=os.path.join(folder, "home"), TMPDIR=os.path.join(folder, "tmp"), PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=VALIDATION_DIR, V1_NETWORK_LOG=os.path.join(folder, "network.log"),
               V1_COLLECTED_LOG=os.path.join(folder, "collected.txt"), GIT_ALLOW_PROTOCOL="file")
    argv = [python, "-m", "pytest", *files, "-p", "no:cacheprovider", "-p", "no_network",
            "-p", "count_collected", f"--junitxml={os.path.join(folder, 'junit.xml')}"]
    # stdin closed so that nothing under test can wait for a typed answer. Output goes to a file, not
    # a pipe: a program started by a test could hold a pipe open past the limit. No new process group:
    # the runner's own time-out ends this check's whole process group.
    with open(os.path.join(folder, "pytest.txt"), "w", encoding="utf-8") as out:
        return subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out)


def run_groups(python, folder, groups, deadline):
    """Run the groups side by side to their end; returns [(folder, exit code)]. Ends what it started."""
    started = []
    try:
        for files in groups:
            place = tempfile.mkdtemp(prefix="group-", dir=folder)
            started.append((place, start_pytest(python, place, files)))
        for _, process in started:
            process.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        for place, process in started:
            if process.poll() is None:
                print(read(os.path.join(place, "pytest.txt"))[-2000:])
        unevaluable(f"pytest did not finish in {PYTEST_LIMIT_S} s")
    finally:
        for _, process in started:
            if process.poll() is None:
                process.kill()
                process.wait()
    return [(place, process.returncode) for place, process in started]


def run_pytest(folder):
    """Returns (rows, first non-zero exit code or 0, network attempts, tests collected, groups cut short)."""
    python = os.path.expanduser("~/.venvs/gizzstream/bin/python")
    if not os.path.exists(python):
        unevaluable(f"no venv interpreter at {python}")
    deadline = time.monotonic() + PYTEST_LIMIT_S
    groups, late = split_files()
    done = run_groups(python, folder, groups, deadline)
    if late:
        done += run_groups(python, folder, [late], deadline)
    rows, attempts, collected, cut = [], [], 0, []
    for (place, code), files in zip(done, [*groups, late]):
        xml_path = os.path.join(place, "junit.xml")
        if not os.path.exists(xml_path):
            print(read(os.path.join(place, "pytest.txt"))[-2000:])
            unevaluable(f"pytest exited {code} and wrote no XML for {' '.join(files)}")
        found, expected = read_xml(xml_path), int(read(os.path.join(place, "collected.txt")) or 0)
        # Judged group by group, so that one group's surplus cannot hide another's loss.
        if not expected or len(found) < expected:
            cut.append(f"{len(found)} of {expected} tests reported by the group of {files[0]}")
        rows += found
        collected += expected
        attempts += read(os.path.join(place, "network.log")).splitlines()
    return rows, next((code for _, code in done if code), 0), attempts, collected, cut


def first_line(node):
    text = (node.get("message") or "").strip() or (node.text or "").strip()
    lines = text.splitlines()
    # A collection error's message is only "collection failure"; the reason is the last "E" line.
    reasons = [line[1:].strip() for line in (node.text or "").splitlines() if line.startswith("E ")]
    if node.tag == "error" and reasons:
        return reasons[-1]
    return lines[0] if lines else "(no message)"


def file_of(classname, name):
    """The test file's stem: `test.test_ui_app.TestX` gives `test_ui_app`."""
    parts = (classname or name).split(".")
    for part in parts:
        if part.startswith("test_"):
            return part
    return parts[-1]


def read_xml(xml_path):
    """One row per test case: [file, name, outcome, first line of the reason]."""
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    rows = []
    for case in cases:
        name = case.get("name") or ""
        bad = [n for n in case if n.tag in ("failure", "error")]
        skip = case.find("skipped")  # pytest writes an expected failure (xfail) this way too
        if bad:
            rows.append([file_of(case.get("classname"), name), name, "failed", first_line(bad[0])])
        elif skip is not None:
            rows.append([file_of(case.get("classname"), name), name, "skipped", first_line(skip)])
        else:
            rows.append([file_of(case.get("classname"), name), name, "passed", ""])
    return rows


def save(path, rows, collected):
    """Passing tests by file (one name a line), the others with their reason."""
    passed = {}
    for file, name, outcome, _ in rows:
        if outcome == "passed":
            passed.setdefault(file, []).append(name)
    data = {"collected": collected, "passed": passed, "other": [r for r in rows if r[2] != "passed"]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=0, ensure_ascii=False, sort_keys=True)
        f.write("\n")


def load_cases(path, added=None):
    """Saved results as rows, and the count collected; `added` lists passing tests to add."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        extra = {}
        if added:
            with open(added, encoding="utf-8") as f:
                extra = json.load(f)["passed"]
    except (OSError, ValueError, KeyError) as error:
        unevaluable(f"unreadable saved results: {error}")
    rows = [[file, name, "passed", ""] for file, names in data["passed"].items() for name in names]
    rows += [list(r) for r in data["other"]]
    rows += [[file, name, "passed", ""] for file, names in extra.items() for name in names]
    return rows, data["collected"] + sum(len(v) for v in extra.values())


def lacking(passed):
    """What the spec's naming rule and NAMED ask that the passing tests lack."""
    problems = []
    numbers = {int(m[1]) for m in (re.match(r"test_r(\d+)_", n) for n in passed.get(REQUIRED, ())) if m}
    absent = [f"R{n}" for n in REQUIREMENTS if n not in numbers]
    if absent:
        problems.append(f"test/{REQUIRED}.py has no passing test named for {', '.join(absent)}")
    for file, tests in NAMED.items():
        gone = [t for t in tests if t not in passed.get(file, ())]
        if gone:
            problems.append(f"test/{file}.py has no passing {', '.join(gone)}")
    return problems


def judge(rows, exit_code=0, attempts=(), collected=0, cut=()):
    passed, failing, skipped = {}, [], []
    no_raqm = False
    for file, name, outcome, reason in rows:
        if outcome == "failed":
            failing.append(f"{file}::{name}")
            no_raqm = no_raqm or "raqm" in reason.lower()
            print(f"FAILED {file}::{name}: {reason}")
        elif outcome == "skipped":
            skipped.append(f"{file}::{name}")
            print(f"SKIPPED {file}::{name}: {reason}")
        else:
            passed.setdefault(file, []).append(name)
    for attempt in attempts:
        print(f"NETWORK {attempt}")
    if no_raqm:
        print("HINT: the reference screen tests need Pillow with raqm in ~/.venvs/gizzstream (docs/UI.md)")

    # The missing file comes first: before the build other tests may fail too, and the message
    # must still begin with the reason.
    problems = []
    if not passed.get(REQUIRED):
        problems.append(f"no test passed from test/{REQUIRED}.py")
    problems += lacking(passed)
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    expected = max(BASE_TESTS, collected)
    if len(rows) < expected:
        problems.append(f"cut short: {len(rows)} tests reported, at least {expected} expected")
    problems += [f"cut short: {c}" for c in cut]
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    ran = sum(len(v) for v in passed.values())
    print(f"ok: {ran} tests passed ({len(passed[REQUIRED])} from {REQUIRED}.py), none failed or skipped")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "--keep-cases":
        sys.exit(run_and_judge(args[1]))
    if len(args) in (2, 4) and args[0] == "--cases" and (len(args) == 2 or args[2] == "--add"):
        saved_rows, saved_collected = load_cases(args[1], args[3] if len(args) == 4 else None)
        sys.exit(judge(saved_rows, collected=saved_collected))
    if args:
        unevaluable("usage: v1-favorites-tests-pass.py [--keep-cases FILE | --cases FILE [--add FILE]]")
    sys.exit(run_and_judge())
