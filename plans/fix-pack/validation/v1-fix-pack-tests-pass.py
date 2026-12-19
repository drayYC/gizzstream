"""V1: the whole test/ suite passes offline, to its end, and the spec's new test file ran.

The spec (`test-file:` line) names test/test_fix_pack.py, new in this build. No test anywhere may
fail, error or be skipped.

The new file's tests follow the spec's naming rule (section 1): a test for requirement n is a
function named test_r<n>_... So one trivial test does not satisfy this check. It needs a passing
test in test_fix_pack.py for each of R1 to R10 (R11 is docs, R12 is this whole run). Two older
files must also show the build's work:
- test_ui_screens.py: a passing `test_references_complete__a_screen_is_160_by_128` case for each
  of the three new references (R10), and a passing
  `test_tool_renders__the_pictures_are_the_panel_converted_references` (the references match what
  tools/render_screens.py draws).
- test_viz_scenes.py: all 8 roses and flash cases of `test_r1_parity_with_reference` pass (R7,
  memo 1a: parity kept, every pixel).

The suite must not be cut short. Two counts say so: the XML holds at least BASE_TESTS tests (the
build removes none), and as many as pytest collected (count_collected.py).

This check reads names and results only. Whether the tests prove what spec.md's requirements
ask is for the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
--keep-xml FILE: run as default and also copy the JUnit XML to FILE (used once, at the base, to
capture the planted pass's input).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot touch the
owner's real files (the options file, ~/.gizzstream/), and with no_network.py loaded, which blocks
and records any connection that leaves this machine (127.0.0.1 is allowed). A recorded attempt
fails the check: the tests use fakes (fake mpv, the fake Sonos room, fake clocks), never
archive.org, a speaker or the box. Of this process's environment, pytest is given only the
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

# The base suite (0e3a267, 4903 tests collected) ran in this check in 308 s and 286 s, wall clock
# (2026-12-18). The build adds test_fix_pack.py on fake clocks (no real waits), so the limit is 3
# times a guessed 400 s (above 3 x 308). plan.json's timeout_s is 1260.
PYTEST_LIMIT_S = 1200
# Tests collected at this build's base (0e3a267, 2026-12-18).
BASE_TESTS = 4903
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The spec's new test file, which does not exist before the build.
REQUIRED = ("test_fix_pack",)
# The requirements the spec gives that file (R11 is docs, R12 is the whole suite).
REQUIREMENTS = range(1, 11)
# Older files: test function -> id parts that must each have a passing case, and the least number
# of passing cases.
NEW_REFERENCES = ("S04g-dial-all-bands", "S04h-dial-two-bands", "S24a-band-pick")
NAMED = {
    "test_ui_screens": {
        "test_references_complete__a_screen_is_160_by_128": (NEW_REFERENCES, 3),
        "test_tool_renders__the_pictures_are_the_panel_converted_references": ((), 1),
    },
    "test_viz_scenes": {
        "test_r1_parity_with_reference": (("roses", "flash"), 8),
    },
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge(keep=None):
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-fix-pack-v1-{run_id}-")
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
    """What NAMED asks of the older files that their passing tests (`passed_in[file]`) lack."""
    lacking = []
    for file, functions in NAMED.items():
        for function, (parts, least) in functions.items():
            ids, counted = set(), 0
            for case in passed_in[file]:
                if case != function and not case.startswith(function + "["):
                    continue
                inner = case[len(function) + 1:-1] if case.startswith(function + "[") else ""
                own = {inner, *inner.split("-")}
                ids |= own
                # With parts named, only the cases that hold one of them count.
                counted += 1 if not parts or own & set(parts) else 0
            absent = [p for p in parts if p not in ids]
            if absent:
                lacking.append(f"test/{file}.py {function} has no passing case for {', '.join(absent)}")
            elif counted < least:
                lacking.append(f"test/{file}.py {function}: {counted} passing cases, at least {least} expected")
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
        problems += not_covered(passed["test_fix_pack"])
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
    print(f"ok: {ran} tests passed ({len(passed['test_fix_pack'])} from test_fix_pack.py), none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == "--keep-xml":
        sys.exit(run_and_judge(sys.argv[2]))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-fix-pack-tests-pass.py [--xml FILE | --keep-xml FILE]")
    sys.exit(run_and_judge())
