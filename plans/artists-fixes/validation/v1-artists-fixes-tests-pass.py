"""V1: the whole test/ suite passes offline, to its end, and the spec's new test file ran.

The spec (`test-file:` line) names test/test_artists_fixes.py, new in this build. No test anywhere
may fail or error, and none may be skipped (or xfail): a test that did not run proves nothing. At
the base no test was skipped. test/test_archivary.py is not collected (conftest.py keeps it out
unless GIZZ_ARCHIVE_TESTS=1: it runs sudo and needs the network), so this check says nothing
about it, and it never sets that variable.

Spec section 3 names the new file's tests test_r<n>_... for requirement n. This check needs a
passing one in test_artists_fixes.py for each of R1 to R15. R16 is this whole run. It also needs,
among the passing tests of older files (NAMED, NAMED_PATTERNS):
- test_ui_screens.py: test_screen_parity for S03-collecting, the two new Collecting pictures and
  S18-fetch-failed, and the render-tool comparison (R13, R14);
- test_ui_app.py: the pinned progress call shape (R13, test_ui_app.py:3537);
- test_harness.py: the classic reader's empty-year test, unchanged (ruling 1);
- test_artists.py: the docs pin that forbids `19 px` (R15);
- test_showdata.py: the adversarial-text test run on title_place (R4).
That the pictures changed, or did not, byte for byte, is V2's question.

The suite must not be cut short: the XML holds at least BASE_TESTS tests (the spec removes no
test) and as many as pytest collected (count_collected.py).

This check reads names and results only. Whether the tests prove what the requirements ask is for
the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--keep-cases FILE: run as default and also save the results as JSON to FILE (used once, at the
  base, to capture the planted pass's input).
--cases FILE [--add FILE]: judge saved results instead (the planted pass): the base's results with
  the intended change's added passing tests. It needs no git and no venv.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot touch the
owner's real files (the options file, ~/.gizzstream/), and with no_network.py loaded, which blocks
and records any connection that leaves this machine (127.0.0.1 is allowed). A recorded attempt
fails the check: archive.org's answers are fixtures (spec section 3). The block covers pytest's own
process, not a program that a test starts. Of this process's environment, pytest is given only the
variables in KEPT_ENV. The folder's name holds MASON_VALIDATION_RUN_ID, so a retry overwrites
nothing, and it is removed at the end. GIT_ALLOW_PROTOCOL=file makes every git a test starts
refuse any remote that is not a folder on this machine (the updater tests use file remotes).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# Timed at the base (07a810b, 2026-12-20, this script, the Mac): 307 s and 290 s, wall clock, both
# exit 1 with this check's own message. The limit is above 3 times the slower run (921 s), with room
# for the build's added tests; plan.json's timeout_s is this plus 60.
PYTEST_LIMIT_S = 960
# Tests collected at this build's base (07a810b, 2026-12-20).
BASE_TESTS = 5313
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The spec's new test file, which does not exist before the build, and its requirements.
REQUIRED = "test_artists_fixes"
REQUIREMENTS = tuple(range(1, 16))
# Older files: tests that must be among the passing ones, by exact name.
NAMED = {
    "test_ui_screens": (
        "test_screen_parity[S03-collecting]",
        "test_screen_parity[S03b-collecting-many]",
        "test_screen_parity[S03c-collecting-many-start]",
        "test_screen_parity[S18-fetch-failed]",
        "test_tool_renders__the_pictures_are_the_panel_converted_references",
    ),
    "test_ui_app": ("test_date_parity__progress_is_called_after_each_collection",),
    "test_harness": ("test_year_knob_into_empty_year_keeps_month_and_day",),
    "test_artists": ("test_r17_no_doc_still_describes_the_old_footer_or_start_year",),
}
# Older files: tests that must be among the passing ones, by pattern (the spec does not fix the id).
NAMED_PATTERNS = {
    "test_showdata": (r"test_adversarial_text__each_set_finishes_in_a_second\[[^\]]*title.?place[^\]]*\]",),
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge(keep=None):
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-artists-fixes-v1-{run_id}-")
    try:
        xml_path, exit_code, attempts, collected = run_pytest(folder)
        rows = read_xml(xml_path)
        if keep:
            save(keep, rows, collected)
        return judge(rows, exit_code, attempts, collected)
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


def run_pytest(folder):
    """Returns (xml path, pytest's exit code, network attempts, number of tests collected)."""
    python = os.path.expanduser("~/.venvs/gizzstream/bin/python")
    if not os.path.exists(python):
        unevaluable(f"no venv interpreter at {python}")
    xml_path = os.path.join(folder, "junit.xml")
    network_log = os.path.join(folder, "network.log")
    collected_log = os.path.join(folder, "collected.txt")
    output = os.path.join(folder, "pytest.txt")
    home, tmp = os.path.join(folder, "home"), os.path.join(folder, "tmp")
    os.mkdir(home)
    os.mkdir(tmp)
    env = {k: os.environ[k] for k in KEPT_ENV if k in os.environ}
    env.update(HOME=home, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=VALIDATION_DIR,
               V1_NETWORK_LOG=network_log, V1_COLLECTED_LOG=collected_log, GIT_ALLOW_PROTOCOL="file")
    argv = [python, "-m", "pytest", "test/", "-p", "no:cacheprovider", "-p", "no_network",
            "-p", "count_collected", f"--junitxml={xml_path}"]
    try:
        # stdin closed so that nothing under test can wait for a typed answer. Output goes to a
        # file, not a pipe: a program started by a test could hold a pipe open past the limit.
        with open(output, "w", encoding="utf-8") as out:
            done = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out, timeout=PYTEST_LIMIT_S)
    except subprocess.TimeoutExpired:
        print(read(output)[-2000:])
        unevaluable(f"pytest did not finish in {PYTEST_LIMIT_S} s")
    if not os.path.exists(xml_path):
        print(read(output)[-2000:])
        unevaluable(f"pytest exited {done.returncode} and wrote no XML")
    return xml_path, done.returncode, read(network_log).splitlines(), int(read(collected_log) or 0)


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
    """What the spec's naming rule, NAMED and NAMED_PATTERNS ask that the passing tests lack."""
    problems = []
    numbers = {int(m[1]) for m in (re.match(r"test_r(\d+)_", n) for n in passed.get(REQUIRED, ())) if m}
    absent = [f"R{n}" for n in REQUIREMENTS if n not in numbers]
    if absent:
        problems.append(f"test/{REQUIRED}.py has no passing test named for {', '.join(absent)}")
    for file, tests in NAMED.items():
        gone = [t for t in tests if t not in passed.get(file, ())]
        if gone:
            problems.append(f"test/{file}.py has no passing {', '.join(gone)}")
    for file, patterns in NAMED_PATTERNS.items():
        gone = [p for p in patterns if not any(re.fullmatch(p, t) for t in passed.get(file, ()))]
        if gone:
            problems.append(f"test/{file}.py has no passing test matching {', '.join(gone)}")
    return problems


def judge(rows, exit_code=0, attempts=(), collected=0):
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
        unevaluable("usage: v1-artists-fixes-tests-pass.py [--keep-cases FILE | --cases FILE [--add FILE]]")
    sys.exit(run_and_judge())
