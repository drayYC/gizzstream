"""Running pytest and reading its results, for V1. Not a check by itself.

Each pytest process gets a HOME, a TMPDIR and logs of its own inside one temporary folder, so a test cannot touch
the owner's real files (the options file, ~/.gizzstream/), and loads two plugins that lie beside this file:
no_network.py refuses and records any connection or name look-up that leaves this machine, and
count_collected.py records how many tests pytest set out to run. The network block covers pytest's own process, not a
program that a test starts. Of the check's environment, pytest gets only KEPT_ENV. GIT_ALLOW_PROTOCOL=file makes a git
that a test starts refuse any remote that is not a folder on this machine. The folder's name holds
MASON_VALIDATION_RUN_ID, so a retry overwrites nothing, and the folder is removed at the end.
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

LEFT_OUT = "test_archivary.py"  # conftest.py keeps it out: it runs sudo and needs the network
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
HERE = os.path.dirname(os.path.abspath(__file__))
PYTHON = os.path.expanduser("~/.venvs/gizzstream/bin/python")

# The spec's test file, which does not exist before the build.
NEW = "test_paper_engine"
NEW_PATH = f"test/{NEW}.py"

# The files that run side by side, in GROUPS processes, and the seconds each took at the base (its tests' times in the
# JUnit XML), used only to balance the groups. Measured at 23cd9d8 with test_favorites in the groups: 122 s in all with
# 3 groups, 114 s with 4, the same 8,016 passes each time; most of the difference is in the late files, which do not
# depend on the number, and test_favorites alone takes 70 s. So 3, with less load on the machine.
GROUPS = 3
SECONDS = {
    "test_favorites": 70, "test_updater": 57, "test_ui_engine": 29, "test_viz_scenes": 17, "test_ui_render": 10,
    "test_ui_screens": 9, "test_artists": 3, "test_ui_polish": 4, "test_wifi_web": 4, "test_best_tape": 2, "test_harness_hooks": 2,
    "test_show_end": 2, "test_ui_input": 2, "test_best_tape_app": 1, "test_fix_pack": 1, "test_harness": 1,
    "test_sonos_buttons": 1, "test_sonos_extra": 1, "test_sonos_length": 1, "test_this_day": 1,
    "test_updater_texts": 1, "test_wifi_nm": 1, "test_wifi_packaging": 1, "test_wifi_setup": 1,
}
# Every other file runs after those, in one more process, on a quieter machine: test_showdata, test_artists_fixes,
# test_art_packs, test_ui_app, test_ui_menus and test_sonos have real-time limits with little room, and
# a file this table does not know may have them too. The new file is not among them: V1 runs it last, alone.


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def need_tools():
    """The venv and a git that works. Without them the tests would fail one by one and hide the reason."""
    if not os.path.exists(PYTHON):
        unevaluable(f"no venv interpreter at {PYTHON}")
    try:
        # Run it: on a Mac without the developer tools, /usr/bin/git exists but does not work.
        works = subprocess.run(["git", "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        works = False
    if not works:
        unevaluable("git is not on PATH or does not run, and the updater's tests need the real git")


def read(path):
    """A file's text, or "" if it was never written."""
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def split_files():
    """(groups that run side by side, the files that run after them), sorted lists of paths, without the new file."""
    # pytest's two default patterns; a set, because a name such as test_x_test.py matches both.
    found = {p for name in ("test_*.py", "*_test.py") for p in glob.glob(f"test/**/{name}", recursive=True)}
    files = sorted(p for p in found if os.path.basename(p) not in (LEFT_OUT, f"{NEW}.py"))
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


def start_pytest(folder, files):
    """Start one pytest process, with everything it writes in `folder`."""
    for name in ("home", "tmp"):
        os.makedirs(os.path.join(folder, name))
    env = {k: os.environ[k] for k in KEPT_ENV if k in os.environ}
    env.update(HOME=os.path.join(folder, "home"), TMPDIR=os.path.join(folder, "tmp"), PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=HERE, SUITE_NETWORK_LOG=os.path.join(folder, "network.log"),
               SUITE_COLLECTED_LOG=os.path.join(folder, "collected.txt"), GIT_ALLOW_PROTOCOL="file")
    argv = [PYTHON, "-m", "pytest", *files, "-p", "no:cacheprovider", "-p", "no_network",
            "-p", "count_collected", f"--junitxml={os.path.join(folder, 'junit.xml')}"]
    # stdin closed so that nothing under test can wait for a typed answer. Output goes to a file, not a pipe: a
    # program started by a test could hold a pipe open past the limit. No new process group: the runner's own time-out
    # ends this check's whole process group.
    with open(os.path.join(folder, "pytest.txt"), "w", encoding="utf-8") as out:
        return subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out)


def run_side_by_side(folder, groups, limit_s):
    """Run one pytest process per group to its end; returns [(folder, exit code)]. Ends what it started."""
    started, deadline = [], time.monotonic() + limit_s
    try:
        for files in groups:
            place = tempfile.mkdtemp(prefix="group-", dir=folder)
            started.append((place, start_pytest(place, files)))
        for _, process in started:
            process.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        for place, process in started:
            if process.poll() is None:
                print(read(os.path.join(place, "pytest.txt"))[-2000:])
        unevaluable(f"pytest did not finish in {limit_s:.0f} s")
    finally:
        for _, process in started:
            if process.poll() is None:
                process.kill()
                process.wait()
    return [(place, process.returncode) for place, process in started]


def run(stages, limit_s):
    """Run the stages one after another, each a list of groups that run side by side. Returns a dict:
    rows, exit_code (the first that is not 0), attempts (to use the network), collected, cut (groups cut short)."""
    need_tools()
    folder = tempfile.mkdtemp(prefix=f"gizz-paper-engine-{os.environ.get('MASON_VALIDATION_RUN_ID', 'manual')}-")
    try:
        deadline, done = time.monotonic() + limit_s, []
        for groups in stages:
            done += zip(run_side_by_side(folder, groups, max(1, deadline - time.monotonic())), groups)
        rows, attempts, collected, cut = [], [], 0, []
        for (place, code), files in done:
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
        return {"rows": rows, "exit_code": next((code for (_, code), _ in done if code), 0), "attempts": attempts,
                "collected": collected, "cut": cut}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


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
    """One row per test case: [file, name, outcome, first line of the reason, seconds]."""
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    rows = []
    for case in cases:
        name = case.get("name") or ""
        bad = [n for n in case if n.tag in ("failure", "error")]
        skip = case.find("skipped")  # pytest writes an expected failure (xfail) this way too
        outcome = "failed" if bad else "passed" if skip is None else "skipped"
        reason = first_line(bad[0]) if bad else "" if skip is None else first_line(skip)
        rows.append([file_of(case.get("classname"), name), name, outcome, reason, float(case.get("time") or 0)])
    return rows


def seconds_by_file(rows):
    total = {}
    for file, _, _, _, seconds in rows:
        total[file] = total.get(file, 0) + seconds
    return dict(sorted(total.items(), key=lambda item: -item[1]))


def save(path, result):
    """Passing tests by file (one name a line), the others with their reason."""
    passed = {}
    for file, name, outcome, _, _ in result["rows"]:
        if outcome == "passed":
            passed.setdefault(file, []).append(name)
    data = {"collected": result["collected"], "passed": passed, "other": [r[:4] for r in result["rows"] if r[2] != "passed"]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=0, ensure_ascii=False, sort_keys=True)
        f.write("\n")


def load(path, added):
    """Saved results plus the passing tests of `added` (file -> {name: seconds}), in the form `run` returns."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        with open(added, encoding="utf-8") as f:
            extra = json.load(f)["passed"]
    except (OSError, ValueError, KeyError) as error:
        unevaluable(f"unreadable saved results: {error}")
    rows = [[file, name, "passed", "", 0.0] for file, names in data["passed"].items() for name in names]
    rows += [[file, name, "passed", "", seconds] for file, names in extra.items() for name, seconds in names.items()]
    rows += [[*r, 0.0] for r in data["other"]]
    return {"rows": rows, "exit_code": 0, "attempts": [], "cut": [],
            "collected": data["collected"] + sum(len(v) for v in extra.values())}


def requirement(name):
    """7 for test_r7_x, None for a name of another form."""
    match = re.match(r"test_r(\d+)_", name)
    return int(match[1]) if match else None
