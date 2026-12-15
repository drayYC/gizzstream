"""V1: the whole test/ suite passes, and test/test_ui_menus.py holds every test that spec.md section 4 requires.

NAMING RULE for whoever writes those tests. REQUIRED below lists the keys and the least number
of passing tests for each. A test counts for a key only in test/test_ui_menus.py, and only if it
is named exactly `test_<key>` or `test_<key>__<detail>` (two underscores before the detail).
For example, `test_nav[dial]` and `test_nav__from_dial` both count for `nav`, but
`test_nav_from_dial` does not. Parameters and test classes are fine. Each parameter case counts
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
the variables in KEPT_ENV. The folder's name holds MASON_VALIDATION_RUN_ID, so a retry
overwrites nothing, and it is removed at the end.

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

# Timed twice at this build's base (e9ee943, 2026-12-15): 169 s at a load of 26 and 108 s at 20.
# The last build saw 181 s at its base. This build adds test_ui_menus.py (at most 25 s alone,
# by spec section 4). 1.5 x 181 + 25 = 297, rounded up.
PYTEST_LIMIT_S = 330
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The file that does not exist before the build.
FEATURE = "test_ui_menus"

# test file: {key: (least number of passing tests, what they must show)}
REQUIRED = {
    "test_ui_menus": {
        "import_bound": (2, "menus.py and optionsfile.py inside the bound; optionsfile.py stdlib only and ui_switch.py still imports no timemachine (R1)"),
        "threads": (3, "each menu command lands on its worker; a handler under 5 ms while a worker blocks; nothing posted under a hold bar (R1)"),
        "nav": (14, "Month from dial, playing, paused, ambient (cut), tapes; nothing on notice, confirm, boot, Travel; sleep only wakes; one row per detent with steps=3; hard stops; muted and searching skipped; Select/Day/Year choose; Month back and close; Stop from S11, S16, S13; 30 s; origin redrawn as now; holds do nothing; BACK last (R2)"),
        "music": (5, "no player command on open, move, back, close (shown to fail); Play/Pause in S10 and S16; FFwd/Rew in S10 keep the row; a track that ends in a menu (R3)"),
        "rows": (4, "order and values; TAPES date from Dial vs playing; TAPES muted at 0 and 1 tape; UPDATE value (R4)"),
        "options": (8, "keeps every key and type; temp, fsync, replace order; mode and symlink; missing file; non-object writes nothing; temp removed on error; COLLECTIONS as a string; save_state temp, fsync, replace and a missing folder raises (R5)"),
        "default": (4, "no UI key runs gizz; classic; an unknown value runs classic with a warning; default_options (R11)"),
        "artist": (7, "rows; opens on current; current closes; another: S11c, save state, COLLECTIONS saved, stop, restart hook, in that order; other keys kept; ALL BANDS current, saves every installed collection, neutral S11c; a raising stop still restarts (R6)"),
        "speaker": (12, "rows; LOOKING with SEARCH AGAIN hidden; NO SONOS FOUND; highlight holds as rows arrive; superseded search dropped; jack to room to jack same tape and track, saved, other keys kept; old stop raises still switches; unreachable room: Couldn't switch, nothing saved, old plays on; one jack player; current output closes; old player's late report posts nothing; S16d 2 s then origin; nothing loaded (R7)"),
        "discovery": (3, "on_found fires as names are read; no callback gives today's result; an error is logged by type (R7)"),
        "random_tapes": (3, "Random closes and starts S09; TAPES opens S08 with the S10 date; another band's tape shows that band on Travel (R8)"),
        "visuals": (4, "off: no Opening after the delay; saved, other keys kept; on again works; a failed save logs only (R8)"),
        "info": (4, "... then values; a reader blocked 10 s never blocks ui-app; failures read Not connected/unknown; any control or 60 s closes (R8)"),
        "update": (7, "no IP for 10 s: No network, no run; offline: No network; sudo refusal: Update failed; nothing on ui-app; controls dead during the check; final status until a control, then S10; follow_update returns None: Update failed, then a control goes to S10 (R9)"),
        "power": (7, "CANCEL default; cancel by Month, Stop, 30 s; restart exact argv after save; shut down ShutDown then exact argv after save; refusal notice and S10; no shell; stop after the save and before the argv, a raising stop still runs it (R10)"),
        "skips": (7, "1.5 s jumps; 3.5 s jumps; never decreases and ends +10; a failed jump shows the player's track after 4 s; 0.6 s coalesce; five Rew; ten FFwd 0.7 s apart with 3.5 s jumps (R12)"),
        "transitions": (8, "each kind's built frames equal live; a stale text key draws live; rows 125-127 patch exact; Opening scene equal; Landing queued at Dial settle and at Select at the latest; a date change drops the old Landing; Opening queued at Playing start; one holder per kind (R13)"),
        "demo": (2, "stat_line has wait, skipped, built N/M; the built count from the renderer (R14)"),
        "classic": (5, "no pause/play over exits and play states; Speaker saves and restarts when stop raises (jack and SonosPlayer); Artist the same; lines logged inside run_month_menu hold no room name; Shutdown and Restart stop the player first (R15)"),
    },
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-ui-menus-v1-{run_id}-")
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
    """The key a test name stands for: `nav` for `test_nav__from_dial[x]`. None if it is not a test."""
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
        unevaluable("usage: v1-ui-menus-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
