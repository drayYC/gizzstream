"""V1: the whole test/ suite passes, and test/test_ui_app.py holds every test that spec.md section 4 requires.

NAMING RULE for whoever writes those tests. REQUIRED below lists the keys and the least number
of passing tests for each. A test counts for a key only in test/test_ui_app.py, and only if it
is named exactly `test_<key>` or `test_<key>__<detail>` (two underscores before the detail).
For example, `test_r9[five-taps]` and `test_r9__five_taps` both count for `r9`, but
`test_r9_five_taps` does not. Parameters and test classes are fine. Each parameter case counts
as one test; a loop inside one test counts as one. All other tests may have any name.

This check reads names and results only. Whether a test proves what its name says is for the
code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot
touch the owner's real files (the options file, ~/.gizzstream/ui.json), and with
no_network.py loaded, which blocks and records any connection that leaves this machine.
A recorded attempt fails the check. Of this process's environment, pytest is given only
the variables in KEPT_ENV. The folder is removed at the end.

Pillow still finds the fribidi library in that environment, so `raqm` is on where it is
installed. Where it is not, the parity tests fail and say what to install, and so does V1.

Programs the tests start inherit that environment. no_network.py watches the pytest process
only, not them, so git is held back in another way: GIT_ALLOW_PROTOCOL=file makes every git
started from a test refuse any remote that is not a folder on this machine. Such a refusal
is an ordinary git failure, not a recorded attempt.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

# The last build's check took 82 to 147 s. At this build's base it took 181 s at a load of
# 13 to 24. This build adds test_ui_app.py (at most 20 s on a quiet Mac, by spec section 4).
PYTEST_LIMIT_S = 300
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The file that does not exist before the build.
FEATURE = "test_ui_app"

# test file: {key: (least number of passing tests, what they must show)}
REQUIRED = {
    "test_ui_app": {
        "switch": (9, "pick_ui for missing, classic, gizz, junk and another MODULE; ui_switch keeps keys, handles a missing file, runs the exact argv, --no-restart, a failed restart, a bad argument (R1)"),
        "no_clash": (4, "no classic screen or LED with with_screen=False; True unchanged; no when_held or when_rotated; one step one detent (R2)"),
        "flow": (13, "boot to Dial, Travel and Landing to Spin, Stop and knob in Travel, the 20 s and 30 s timers, R12, Day press, OFFLINE and none while a call is in flight, record_health once (R3)"),
        "r1": (4, "a handler returns in under 5 ms while play blocks; a loop error calls os._exit(1); archive reads hold archive_lock and the handler stays fast while it is held; OwnedLock's release after a timed-out acquire leaves another thread's hold intact (R4)"),
        "r9": (9, "the screen moves at once; five taps send one jump_to(+5); the player's track wins after 3 s; Rew on track 1 sends jump_to(0); FFwd on the last track sends nothing and changes nothing on screen; GD and Sonos jump_to restart the current track; a repeat dropped while seeking (R5)"),
        "sonos_window": (10, "with a speaker that lags 3 s: three next() reach +1, +2, +3; no read in the window; stale and far-side polls; a reversal; takeover; early close; _fseek in the window; jump_to armed, ended and takeover; progress() makes no call (R6)"),
        "d106": (4, "no post reaches the renderer while a hold bar is up; the newest is posted at the end; release when nothing changed; seek posts after hold (R7)"),
        "holds": (6, "Select hold to Tapes; one tape is a tap; Play hold to Random; Day hold to sleep; wake does nothing else; 60 min to sleep with null audio (R8)"),
        "ambient": (7, "opens after the delay, not with visuals off; melt with caption; 3 min melt; a control acts and closes; pause posts Closing then Spin; the slow guard (R9)"),
        "notices": (6, "S17, S18, S19, Rolled back, Month, and a control that only closes (R10)"),
        "settings": (7, "defaults, broken file, wrong type, atomic write, seen_dial_hint, overrides reach theme.band, a bad override dropped (R11)"),
        "prebuilt": (10, "Landing, Opening and Closing bytes equal live; built off the renderer thread; cancelled on show change; a missing frame and an angle mismatch draw live; Landing and Opening hit in the app flow; the lazy image under a bar (R12)"),
        "tiers": (3, "Spin at 20 fps from its first frame after a slow Landing; short transitions add no samples; a kind gets back its own tier (R13)"),
        "push_cost": (3, "to_panel byte-identical; push_rotated(pack_panel) equals push_image in four setups; the Bayer cache keyed by phase (R14)"),
        "date_parity": (4, "the same dates as date_knob_reader for turns, next_show and the empty-day skip; clamp with no wrap (R15)"),
        "import_bound": (2, "only app.py and adapters.py reach outside timemachine.ui; __init__ is one docstring (R16)"),
    },
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-ui-app-v1-{run_id}-")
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
    """The key a test name stands for: `r9` for `test_r9__five_taps[x]`. None if it is not a test."""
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
    if len(sys.argv) != 1:
        unevaluable("usage: v1-ui-app-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
