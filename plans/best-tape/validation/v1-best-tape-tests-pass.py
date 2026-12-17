"""V1: the whole test/ suite passes offline, and each of the spec's new test files ran.

The spec (`test-file:` lines) names five test files. Three are new in this build:
test/test_best_tape.py, test/test_showdata.py and test/test_best_tape_app.py. Each must have
at least one passing test, and no test anywhere may fail, error or be skipped. The other two
(test/test_ui_screens.py, test/test_ui_app.py) exist at the base and are covered by "no test
anywhere may fail". Test names are free.

This check reads names and results only. Whether the tests prove what spec.md R1-R16 ask is
for the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
--copy-xml FILE: run as by default, and also copy pytest's JUnit XML to FILE (used once, at the
base, to capture the output the planted pass is made from).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot touch
the owner's real files (the options file, ~/.gizzstream/, the archive's id folders), and with
no_network.py loaded, which blocks and records any connection that leaves this machine
(127.0.0.1 is allowed). A recorded attempt fails the check: the tests use fixtures and fake
downloaders, never archive.org or a speaker. Of this process's environment, pytest is given
only the variables in KEPT_ENV. The folder's name holds MASON_VALIDATION_RUN_ID, so a retry
overwrites nothing, and it is removed at the end.

Programs the tests start inherit that environment. no_network.py watches the pytest process
only, not them, so git is held back in another way: GIT_ALLOW_PROTOCOL=file makes every git
started from a test refuse any remote that is not a folder on this machine.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# Timed twice at this build's base (811c629, 2026-12-16) through this script: 191 s and 169 s
# wall at a load of 10 to 12 (3046 tests). 3 x 191 = 573; kept at 610 (wifi-setup's limit) to
# leave room for the tests this build adds. plan.json's timeout_s is 640.
PYTEST_LIMIT_S = 610
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The spec's new test files, none of which exists before the build. Order is the message order.
REQUIRED = ("test_best_tape", "test_showdata", "test_best_tape_app")


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge(copy_to=None):
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-best-tape-v1-{run_id}-")
    try:
        xml_path, code, attempts = run_pytest(folder)
        if copy_to:
            shutil.copyfile(xml_path, copy_to)
        return judge(xml_path, code, attempts)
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


def run_pytest(folder):
    """Returns (xml path, pytest's exit code, network attempts)."""
    python = os.path.expanduser("~/.venvs/gizzstream/bin/python")
    if not os.path.exists(python):
        unevaluable(f"no venv interpreter at {python}")
    xml_path = os.path.join(folder, "junit.xml")
    network_log = os.path.join(folder, "network.log")
    output = os.path.join(folder, "pytest.txt")
    home, tmp = os.path.join(folder, "home"), os.path.join(folder, "tmp")
    os.mkdir(home)
    os.mkdir(tmp)
    env = {k: os.environ[k] for k in KEPT_ENV if k in os.environ}
    env.update(HOME=home, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=VALIDATION_DIR, V1_NETWORK_LOG=network_log)
    env["GIT_ALLOW_PROTOCOL"] = "file"
    argv = [python, "-m", "pytest", "test/", "-p", "no:cacheprovider", "-p", "no_network", f"--junitxml={xml_path}"]
    try:
        # stdin closed so that nothing under test can wait for a typed answer. Output goes to a
        # file, not a pipe: a program started by a test could hold a pipe open past the limit.
        with open(output, "w", encoding="utf-8") as out:
            done = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=out, timeout=PYTEST_LIMIT_S)
    except subprocess.TimeoutExpired:
        unevaluable(f"pytest did not finish in {PYTEST_LIMIT_S} s")
    if not os.path.exists(xml_path):
        with open(output, encoding="utf-8", errors="replace") as f:
            print(f.read()[-2000:])
        unevaluable(f"pytest exited {done.returncode} and wrote no XML")
    attempts = []
    if os.path.exists(network_log):
        with open(network_log, encoding="utf-8") as f:
            attempts = f.read().splitlines()
    return xml_path, done.returncode, attempts


def first_line(node):
    text = (node.get("message") or "").strip() or (node.text or "").strip()
    lines = text.splitlines()
    # A collection error's message is only "collection failure"; the reason is the last "E" line.
    reasons = [line[1:].strip() for line in (node.text or "").splitlines() if line.startswith("E ")]
    if node.tag == "error" and reasons:
        return reasons[-1]
    return lines[0] if lines else "(no message)"


def judge(xml_path, exit_code, attempts):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran = [], [], 0
    passed = {file: 0 for file in REQUIRED}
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
            passed[file] += file in module

    missing = [f"test/{file}.py" for file in REQUIRED if passed[file] == 0]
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
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    counts = ", ".join(f"{passed[file]} from {file}.py" for file in REQUIRED)
    print(f"ok: {ran} tests passed ({counts}), none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2], 0, []))
    if len(sys.argv) == 3 and sys.argv[1] == "--copy-xml":
        sys.exit(run_and_judge(sys.argv[2]))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-best-tape-tests-pass.py [--xml FILE | --copy-xml FILE]")
    sys.exit(run_and_judge())
