"""V1: the whole test/ suite passes offline, to its end, and the spec's new test file ran.

The spec (`test-file:` lines) names test/test_art_packs.py, new in this build, and
test/test_ui_engine.py, whose pi_bench tests change (R15). No test anywhere may fail, error or
be skipped.

The new file's tests follow the spec's naming rule (section 1): a test for requirement n is a
function named test_r<n>_..., and a parametrized id uses scene, band or kind names as whole
dash-separated parts. So one trivial test does not satisfy this check. It needs a passing test
in test_art_packs.py for each of R1 to R14, R16 and R17 (R15's tests are in test_ui_engine.py,
R18 is docs), a passing R1 case for each SHIFT and GLOW scene and for roses and drip, an R3 case
for each of the five bands, an R10 case for each of the four drawn images and an R16 case for
each of the four kinds. test_ui_engine.py's three pi_bench tests (R15) must be there and pass.

The suite must not be cut short. Two counts say so: the XML holds at least BASE_TESTS tests (the
build removes none), and as many as pytest collected (count_collected.py).

This check reads names and results only. Whether the tests prove what spec.md's requirements
ask is for the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot touch
the owner's real files (the options file, ~/.gizzstream/ and its art, ui.json), and with
no_network.py loaded, which blocks and records any connection that leaves this machine
(127.0.0.1 is allowed). A recorded attempt fails the check: the tests use fixtures and fakes,
never archive.org, a speaker or the box; `push` is tested with an injected runner, never a real
rsync or ssh. Of this process's environment, pytest is given only the variables in KEPT_ENV.
The folder's name holds MASON_VALIDATION_RUN_ID, so a retry overwrites nothing, and it is
removed at the end.

The new tests import the reference from plans/viz-scenes/design/, found from the repo root like
any other file. No compiled Python is written there (PYTHONDONTWRITEBYTECODE).

Programs the tests start inherit that environment. no_network.py watches the pytest process
only, not them, so git is held back in another way: GIT_ALLOW_PROTOCOL=file makes every git
started from a test refuse any remote that is not a folder on this machine. ssh and rsync are
held back by shims put first on PATH, in this run's folder: each writes its call to a log and
exits 97, and any logged call fails the check (`push` must use its injected runner).

The R8 and R16 tests print their measured numbers (lines starting "R8: " and "R16 "). This
check echoes those lines from pytest's output, so the validator's run keeps them for REPORT.md.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# viz-scenes' V1 ran this suite (4613 tests then) in 169, 173 and 241 s (2026-12-17). This build
# adds pixel-parity, timing (R16: best of 5 x 200 frames, four kinds) and a 500 ms slow-pack test
# (R8), so the limit is 3 times a guessed 500 s, as viz-scenes. plan.json's timeout_s is 1560.
PYTEST_LIMIT_S = 1500
# Tests collected at this build's base (4949735, 2026-12-17: viz-scenes' 4613 plus show-end's 93).
BASE_TESTS = 4706
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))
# Programs no test may run for real: a shim of each goes first on PATH.
SHIMMED = ("ssh", "rsync")
SHIM = '#!/bin/sh\necho "$(basename "$0") during ${PYTEST_CURRENT_TEST:-outside a test}" >> "$V1_SHIM_LOG"\n' \
       'echo "V1 blocks a real $(basename "$0")" >&2\nexit 97\n'
# Lines the R8 and R16 tests print with their measured numbers.
MEASURED = re.compile(r"^(R8: |R16 )")

# The spec's new test file, which does not exist before the build.
REQUIRED = ("test_art_packs",)
# The requirements the spec gives that file (R15 is test_ui_engine.py's, R18 is docs).
REQUIREMENTS = [n for n in range(1, 18) if n != 15]
# R1: every SHIFT and GLOW scene of the reference, roses (BARE) and drip (no stencil).
R1_SCENES = ("swirl", "sunburst", "plasma", "oil", "kaleido", "nonagon", "ripple", "tunnel", "liquid", "rings",
             "scales", "tiedye", "fuzz", "lino", "trails", "scope", "infinity", "strings", "milk", "fire", "aurora",
             "storm", "roses", "drip")
BANDS = ("BillyStrings", "GratefulDead", "KingGizzardAndTheLizardWizard", "Phish", "WidespreadPanic")
CASES = {1: R1_SCENES, 3: BANDS, 10: ("plain", "clear", "checker", "dark"), 16: ("shift", "hard", "glow", "sprites")}
# R15: tests of test_ui_engine.py that must be present and pass.
NAMED = {"test_ui_engine": ("test_pi_bench_math_only", "test_pi_bench_screen_on_fakes", "test_pi_bench_imports")}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-art-packs-v1-{run_id}-")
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


def make_shims(folder):
    """A folder of failing ssh and rsync scripts, to go first on PATH."""
    shims = os.path.join(folder, "shims")
    os.mkdir(shims)
    for name in SHIMMED:
        path = os.path.join(shims, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(SHIM)
        os.chmod(path, 0o755)
    return shims


def run_pytest(folder):
    """Returns (xml path, pytest's exit code, network and ssh/rsync attempts, number of tests collected)."""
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
    shim_log = os.path.join(folder, "shims.log")
    env = {k: os.environ[k] for k in KEPT_ENV if k in os.environ}
    env.update(HOME=home, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=VALIDATION_DIR,
               V1_NETWORK_LOG=network_log, V1_COLLECTED_LOG=collected_log, GIT_ALLOW_PROTOCOL="file",
               V1_SHIM_LOG=shim_log, PATH=os.pathsep.join(filter(None, (make_shims(folder), env.get("PATH")))))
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
    for line in read(output).splitlines():
        if MEASURED.match(line):
            print(line)
    attempts = read(network_log).splitlines() + [f"real {call}" for call in read(shim_log).splitlines()]
    return xml_path, done.returncode, attempts, int(read(collected_log) or 0)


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
    for n, ids in CASES.items():
        absent = [part for part in ids if part not in parts_of.get(n, ids)]
        if absent:
            lacking.append(f"R{n} has no passing case for {', '.join(absent)}")
    return lacking


def judge(xml_path, exit_code=0, attempts=(), collected=0):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran = [], [], 0
    passed = {file: [] for file in (*REQUIRED, *NAMED)}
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
        for file in passed:
            if file in module:
                passed[file].append(test)

    missing = [f"test/{file}.py" for file in REQUIRED if not passed[file]]
    for attempt in attempts:
        print(f"NETWORK {attempt}")
    if no_segno:
        print("HINT: segno is not in ~/.venvs/gizzstream; install segno==1.6.6 there (DEVELOP.md venv line)")
    if no_raqm:
        print("HINT: the reference screen tests need Pillow with raqm in ~/.venvs/gizzstream (docs/UI.md)")

    # The missing file comes first: before the build other tests may fail too, and the message
    # must still begin with the reason.
    problems = []
    if missing:
        problems.append(f"no test passed from {', '.join(missing)}")
    else:
        problems += not_covered(passed["test_art_packs"])
    for file, names in NAMED.items():
        absent = [n for n in names if n not in passed[file]]
        if absent:
            problems.append(f"R15: no passing {', '.join(absent)} in test/{file}.py")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    expected = max(BASE_TESTS, collected)
    if len(cases) < expected:
        problems.append(f"cut short: {len(cases)} tests reported, at least {expected} expected")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network, ssh or rsync")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {ran} tests passed ({len(passed['test_art_packs'])} from test_art_packs.py), none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2]))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-art-packs-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
