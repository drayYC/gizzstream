"""V1: the whole test/ suite passes offline, to its end, and the spec's new test file ran.

The spec (`test-file:` line) names one test file, new in this build: test/test_viz_scenes.py.
No test anywhere may fail, error or be skipped. Old tests the build changes (spec, "Existing
tests and pictures that change by design") are covered by that.

The new file's tests follow the spec's naming rule ("Requirements"): a test for requirement n is
a function named test_r<n>_..., so one trivial test does not satisfy this check. It needs a
passing test for each of R1 to R26 (the requirements whose Tests line names the new file), a
passing case for each of the 19 new scenes in R1 and in R2, and one for each of the nine shipped
scenes in R3. A case's scene is a whole dash-separated part of its id: test_r1_parity[liquid-full].

The suite must not be cut short. Two counts say so: the XML holds at least BASE_TESTS tests (the
build removes none, spec R27), and as many as pytest collected (count_collected.py).

This check reads names and results only. Whether the tests prove what spec.md's requirements
ask is for the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot touch
the owner's real files (the options file, ~/.gizzstream/ and its art, the archive's id folders),
and with no_network.py loaded, which blocks and records any connection that leaves this machine
(127.0.0.1 is allowed). A recorded attempt fails the check: the tests use fixtures and fakes,
never archive.org or a speaker. Of this process's environment, pytest is given only the
variables in KEPT_ENV. The folder's name holds MASON_VALIDATION_RUN_ID, so a retry overwrites
nothing, and it is removed at the end.

The new tests import the reference scenes from plans/viz-scenes/design/, found from the repo root
like any other file. No compiled Python is written there (PYTHONDONTWRITEBYTECODE). At the base
that folder may be missing; nothing in test/ needs it then.

Programs the tests start inherit that environment. no_network.py watches the pytest process
only, not them, so git is held back in another way: GIT_ALLOW_PROTOCOL=file makes every git
started from a test refuse any remote that is not a folder on this machine.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# Seven runs of nearly this suite through the same kind of script (validation results of best-tape
# and this-day, 2026-12-16 and 17) took 214 to 271 s; a fresh run at 0ded49c, all 3569 tests, took
# 173 s (2026-12-17; the planted pass is made from its XML). This build adds many pixel, timing
# and pack tests, so the limit is 3 times a guessed 500 s, not 3 x 271 = 813. plan.json's
# timeout_s is 1560.
PYTEST_LIMIT_S = 1500
# Tests collected at this build's base (0ded49c).
BASE_TESTS = 3569
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The spec's new test file, which does not exist before the build.
REQUIRED = ("test_viz_scenes",)
# The requirements the spec gives that file, and the scenes R1, R2 and R3 need a case for.
REQUIREMENTS = range(1, 27)
NEW_SCENES = ("liquid", "milk", "scope", "stars", "fire", "drip", "storm", "aurora", "dvd", "lino", "rings", "scales",
              "fuzz", "tiedye", "roses", "flash", "strings", "infinity", "fuse")
SHIPPED_SCENES = ("swirl", "sunburst", "plasma", "oil", "kaleido", "nonagon", "ripple", "tunnel", "trails")
CASES = {1: NEW_SCENES, 2: NEW_SCENES, 3: SHIPPED_SCENES}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-viz-scenes-v1-{run_id}-")
    try:
        return judge(*run_pytest(folder))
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


def not_covered(names):
    """What the spec's naming rule asks for and the passing tests of the new file (`names`) lack."""
    parts_of = {}  # requirement number -> the id parts of its passing cases
    for name in names:
        match = re.match(r"test_r(\d+)_\w*(?:\[(.*)\])?$", name)
        if match:
            parts_of.setdefault(int(match[1]), set()).update((match[2] or "").split("-"))
    lacking = []
    absent = [f"R{n}" for n in REQUIREMENTS if n not in parts_of]
    if absent:
        lacking.append(f"no passing test named for {', '.join(absent)}")
    for n, scenes in CASES.items():
        absent = [scene for scene in scenes if scene not in parts_of.get(n, scenes)]
        if absent:
            lacking.append(f"R{n} has no passing case for {', '.join(absent)}")
    return lacking


def judge(xml_path, exit_code=0, attempts=(), collected=0):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran = [], [], 0
    passed = {file: [] for file in REQUIRED}
    no_segno = no_raqm = False
    for case in cases:
        test = case.get("name") or ""
        # A file that cannot be collected has no classname; its name is the module.
        module = (case.get("classname") or test).split(".")
        name = f"{case.get('classname') or ''}::{test}"
        bad = [n for n in case if n.tag in ("failure", "error")]
        skip = case.find("skipped")  # pytest writes an expected failure (xfail) this way too
        if bad:
            failing.append(name)
            reason = first_line(bad[0])
            no_segno = no_segno or "No module named 'segno'" in reason
            no_raqm = no_raqm or "raqm" in reason.lower()
            print(f"FAILED {name}: {reason}")
            continue
        if skip is not None:
            skipped.append(name)
            print(f"SKIPPED {name}: {first_line(skip)}")
            continue
        ran += 1
        for file in REQUIRED:
            if file in module:
                passed[file].append(test)

    missing = [f"test/{file}.py" for file in REQUIRED if not passed[file]]
    for attempt in attempts:
        print(f"NETWORK {attempt}")
    if no_segno:
        print("HINT: segno is not in ~/.venvs/gizzstream; install segno==1.6.6 there (DEVELOP.md venv line)")
    if no_raqm:
        print("HINT: the reference screen tests need Pillow with raqm in ~/.venvs/gizzstream (docs/UI.md)")

    # The missing files come first: before the build other tests may fail too, and the message
    # must still begin with the reason.
    problems = []
    if missing:
        problems.append(f"no test passed from {', '.join(missing)}")
    else:
        problems += not_covered(passed["test_viz_scenes"])
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    expected = max(BASE_TESTS, collected)
    if len(cases) < expected:
        problems.append(f"cut short: {len(cases)} tests reported, at least {expected} expected")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    counts = ", ".join(f"{len(passed[file])} from {file}.py" for file in REQUIRED)
    print(f"ok: {ran} tests passed ({counts}), none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2]))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-viz-scenes-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
