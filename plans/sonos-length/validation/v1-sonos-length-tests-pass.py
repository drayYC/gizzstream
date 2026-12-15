"""V1: the whole test/ suite passes, and test/test_sonos_length.py holds every test that spec.md R5 requires.

NAMING RULE for whoever writes those tests. REQUIRED below lists the keys and the least number
of passing tests for each. A test counts for a key only in test/test_sonos_length.py, and only if
it is named exactly `test_<key>` or `test_<key>__<detail>` (two underscores before the detail).
For example, `test_known_length["312.45"]` and `test_known_length__seconds_text` both count for
`known_length`, but `test_known_length_seconds` does not. Parameters and test classes are fine.
Each parameter case counts as one test; a loop inside one test counts as one. All other tests may
have any name.

This check reads names and results only. Whether a test proves what its name says is for the
code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
--copy-xml FILE: run as by default, and also copy pytest's JUnit XML to FILE (used once, at the
base, to capture the output the planted pass is made from).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot
touch the owner's real files (the options file, ~/.gizzstream/ui.json), and with
no_network.py loaded, which blocks and records any connection that leaves this machine.
A recorded attempt fails the check. Of this process's environment, pytest is given only
the variables in KEPT_ENV. The folder's name holds MASON_VALIDATION_RUN_ID, so a retry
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

# Timed twice at this build's base (01d9b42, 2026-12-15): 122 s and 188 s at a load of 11 to 13
# (2666 tests). 1.5 x 188 = 282 + a few seconds for test_sonos_length.py, rounded up.
PYTEST_LIMIT_S = 300
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The file that does not exist before the build.
FEATURE = "test_sonos_length"

# test file: {key: (least number of passing tests, what they must show)}
REQUIRED = {
    "test_sonos_length": {
        "known_length": (5, "a track file's length 312.45 (number), \"312.45\", \"5:12\", \"05:12\" and \"1:05:12\" reaches the queued DIDL item as <res duration=\"0:05:12\"> or \"1:05:12\" (R2, R3)"),
        "no_length": (4, "a length that is missing, \"\", \"abc\" or \"0\"/\"-3\" still queues the track with add_to_queue, title and MIME as today, and no duration attribute (R2)"),
        "add_file": (2, "GDTrack.add_file keeps length when the entry has it, and adds no length key when it has none (R1)"),
        "mixed_formats": (1, "a track whose MP3 and Ogg files carry different lengths gets the length of the file actually queued (R3)"),
        "lossless": (1, "a FLAC show whose originals carry length only in the saved file list queues each FLAC item with that length (R4)"),
        "no_url_logged": (1, "loading a show with unreadable lengths logs no download address at any level (R6)"),
    },
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge(copy_to=None):
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-sonos-length-v1-{run_id}-")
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


def key_of(test_name):
    """The key a test name stands for: `lossless` for `test_lossless__flac_show[x]`. None if it is not a test."""
    function = test_name.split("[", 1)[0]
    if not function.startswith("test_"):
        return None
    return function[len("test_"):].split("__", 1)[0]


def judge(xml_path, exit_code, attempts):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran, feature = [], [], 0, 0
    # Names, not a number: the same test reported twice counts once.
    passed = {(file, key): set() for file, keys in REQUIRED.items() for key in keys}
    for case in cases:
        test = case.get("name") or ""
        # A file that cannot be collected has no classname; its name is the module.
        module = (case.get("classname") or test).split(".")
        name = f"{case.get('classname') or ''}::{test}"
        bad = [n for n in case if n.tag in ("failure", "error")]
        skip = case.find("skipped")  # pytest writes an expected failure (xfail) this way too
        if bad:
            failing.append(name)
            print(f"FAILED {name}: {first_line(bad[0])}")
            continue
        if skip is not None:
            skipped.append(name)
            print(f"SKIPPED {name}: {first_line(skip)}")
            continue
        ran += 1
        feature += FEATURE in module
        for file in REQUIRED:
            if file in module and (file, key_of(test)) in passed:
                passed[file, key_of(test)].add(name)

    short = []
    for (file, key), names in passed.items():
        least, shows = REQUIRED[file][key]
        if len(names) < least:
            short.append(f"{file}.py {key} {len(names)} of {least}")
            print(f"MISSING test/{file}.py test_{key}: {len(names)} of {least} passed: {shows}")
    for attempt in attempts:
        print(f"NETWORK {attempt}")

    # The missing file comes first: before the build other tests may fail too, and the message
    # must still begin with the reason.
    problems = []
    if feature == 0:
        problems.append(f"no test from test/{FEATURE}.py passed")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    if short and feature:
        problems.append(f"too few passing tests for {len(short)} of {len(passed)} required keys: {', '.join(short)}")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {ran} tests passed, {feature} from {FEATURE}.py, all {len(passed)} required keys covered, none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2], 0, []))
    if len(sys.argv) == 3 and sys.argv[1] == "--copy-xml":
        sys.exit(run_and_judge(sys.argv[2]))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-sonos-length-tests-pass.py [--xml FILE | --copy-xml FILE]")
    sys.exit(run_and_judge())
