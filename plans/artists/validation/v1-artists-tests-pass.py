"""V1: the whole test/ suite passes offline, to its end, and the spec's new test file ran.

The spec (`test-file:` line) names test/test_artists.py, new in this build. No test anywhere may
fail or error.

A skipped test (or an expected failure, xfail) fails the check too: a test that did not run proves
nothing. This holds at the base: 5097 tests passed and none were skipped, and no test file there
uses skip, importorskip or xfail. Without raqm the picture tests fail; they do not skip.
test/test_archivary.py is not collected at all (conftest.py keeps it out unless
GIZZ_ARCHIVE_TESTS=1: it runs sudo and needs the network), so this check says nothing about it.

Section 4 of the spec names the new file's tests test_r<n>_... for requirement n. This check needs
a passing one in test_artists.py for each of R1 to R15 and R17. R16 is judged in
test_ui_screens.py: `test_screen_parity` passes for each of the nine year-bar references, and
`test_tool_renders__the_pictures_are_the_panel_converted_references` passes (tools/render_screens.py
draws the same pictures). R18 is this whole run. That those nine pictures changed, and no other, is
V2's question.

The suite must not be cut short. Two counts say so: the XML holds at least BASE_TESTS tests (the
spec removes nothing and adds a file), and as many as pytest collected (count_collected.py).

This check reads names and results only. Whether the tests prove what spec.md's requirements
ask is for the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
--keep-xml FILE: run as default and also copy the JUnit XML to FILE (for use at the base, to
capture a planted pass's input).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot touch the
owner's real files (the options file, ~/.gizzstream/), and with no_network.py loaded, which blocks
and records any connection that leaves this machine (127.0.0.1 is allowed). A recorded attempt
fails the check: archive.org's answers are fixtures (spec section 4). The block covers pytest's own
process, not a program that a test starts. Of this process's environment, pytest is given only the
variables in KEPT_ENV. The folder's name holds MASON_VALIDATION_RUN_ID, so a retry overwrites
nothing, and it is removed at the end. GIT_ALLOW_PROTOCOL=file makes every git a test starts
refuse any remote that is not a folder on this machine (the updater tests use file remotes).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# The base suite (7a55bf8, 5097 tests) ran in this check's fix-pack form in 279 s and 312 s, wall
# clock (2026-12-19, the same code); the slowest recorded run of an earlier state took 328 s. The
# build adds test_artists.py on fixtures, so the limit is 3 times a guessed 400 s (above 3 x 328).
# plan.json's timeout_s is 1260.
PYTEST_LIMIT_S = 1200
# Tests collected at this build's base (7a55bf8, 2026-12-20).
BASE_TESTS = 5097
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The spec's new test file, which does not exist before the build.
REQUIRED = ("test_artists",)
# The requirements the spec gives that file (R16 is test_ui_screens.py, R18 is the whole suite).
REQUIREMENTS = (*range(1, 16), 17)
# Older file: the tests that must be among the passing ones (R16).
REDRAWN = ("S04a-dial-first-run", "S04b-dial", "S04b2-dial-rolling", "S04c-dial-noshow", "S04d-dial-noyear",
           "S04f-dial-today", "S04g-dial-all-bands", "S04h-dial-two-bands", "S15-dial-year-range")
NAMED = {
    "test_ui_screens": (*(f"test_screen_parity[{name}]" for name in REDRAWN),
                        "test_tool_renders__the_pictures_are_the_panel_converted_references"),
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge(keep=None):
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-artists-v1-{run_id}-")
    try:
        found = run_pytest(folder)
        if keep:
            shutil.copyfile(found[0], keep)
        return judge(*found)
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
    """Requirements of the spec's naming rule that the passing tests of the new file (`names`) lack."""
    numbers = {int(m[1]) for m in (re.match(r"test_r(\d+)_", n) for n in names) if m}
    absent = [f"R{n}" for n in REQUIREMENTS if n not in numbers]
    return [f"no passing test named for {', '.join(absent)}"] if absent else []


def named_lacking(passed_in):
    """What NAMED asks of the older file that its passing tests (`passed_in[file]`) lack."""
    lacking = []
    for file, tests in NAMED.items():
        absent = [t for t in tests if t not in passed_in[file]]
        if absent:
            lacking.append(f"test/{file}.py has no passing {', '.join(absent)}")
    return lacking


def judge(xml_path, exit_code=0, attempts=(), collected=0):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran = [], [], 0
    passed = {file: [] for file in (*REQUIRED, *NAMED)}
    no_raqm = False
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
            no_raqm = no_raqm or "raqm" in reason.lower()
            print(f"FAILED {name}: {reason}")
            continue
        if skip is not None:
            skipped.append(name)
            print(f"SKIPPED {name}: {first_line(skip)}")
            continue
        ran += 1
        for file in passed:
            if file in module:
                passed[file].append(test)

    missing = [f"test/{file}.py" for file in REQUIRED if not passed[file]]
    for attempt in attempts:
        print(f"NETWORK {attempt}")
    if no_raqm:
        print("HINT: the reference screen tests need Pillow with raqm in ~/.venvs/gizzstream (docs/UI.md)")

    # The missing file comes first: before the build other tests may fail too, and the message
    # must still begin with the reason.
    problems = []
    if missing:
        problems.append(f"no test passed from {', '.join(missing)}")
    else:
        problems += not_covered(passed["test_artists"])
    problems += named_lacking(passed)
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
    print(f"ok: {ran} tests passed ({len(passed['test_artists'])} from test_artists.py), none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == "--keep-xml":
        sys.exit(run_and_judge(sys.argv[2]))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-artists-tests-pass.py [--xml FILE | --keep-xml FILE]")
    sys.exit(run_and_judge())
