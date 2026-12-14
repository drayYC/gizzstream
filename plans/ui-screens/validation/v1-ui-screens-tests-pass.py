"""V1: the whole test/ suite passes, and test/test_ui_screens.py has every required test.

NAMING RULE for whoever writes test/test_ui_screens.py (spec.md, section 4). Every key in
REQUIRED below needs at least one passing test in that file, named exactly `test_<key>` or
`test_<key>__<detail>` (two underscores before the detail). For example, the key
`edge_inputs` is covered by `test_edge_inputs` or `test_edge_inputs__empty_rows`, but not by
`test_edge_inputs_empty_rows`. Parameters and test classes are fine. All other tests in the
file may have any name.

Three keys must also be parametrized, one case per screen, strip or title: CASES below says how
many passing `test_<key>[<id>]` cases each needs. A loop inside one test counts as one case,
and `test_<key>__<detail>` does not count towards the number.

This check reads names and results only. Whether a test proves what its name says is for the
code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot
touch the owner's real files, and with no_network.py loaded, which blocks and records any
connection that leaves this machine. A recorded attempt fails the check. Of this process's
environment, pytest is given only the variables in KEPT_ENV. The folder is removed at the end.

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

PYTEST_LIMIT_S = 210
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# key: how many passing cases named test_<key>[<id>] it needs (spec.md, section 4)
CASES = {"screen_parity": 46, "strip_parity": 6, "clean_track": 29}

# key: what the test must show (requirement in spec.md)
REQUIRED = {
    "screen_parity": "each of the 46 screens matches its reference within both limits (S3)",
    "strip_parity": "every frame of the 6 strips matches its reference within both limits (S4)",
    "references_complete": "46 + 6 names, PNG files, sample entries and docstrings agree, with sizes and frame counts (S3, S4, 2.5)",
    "parity_can_fail": "a wrong icon colour, a moved counter, a font one size off, one bad frame and a wrong size all fail; the limits are 2, 24 and 10 (S3, S6)",
    "raqm_message": "without raqm the guard fails, not skips, and names the install command (S5)",
    "pure_functions": "equal calls give equal pictures, and no argument is changed (S1)",
    "import_light": "importing text or screens draws nothing and loads only the allowed modules (S1, S2)",
    "not_wired": "nothing outside timemachine/ui/ imports screens or text (S2)",
    "clean_track": "every row of the title table, a number equal to the position, the time bound (S11, 2.2)",
    "tape_row": "each source token, upper case, RECORDING, nothing left over (S11)",
    "tape_list_back": "the last row is Back, the counter includes it, and the playing tape is marked (S11)",
    "one_line_text": "each line-break character in each text is drawn as a space; two spaces are kept (S7)",
    "overflow_venue": "the venue literals on Playing and the Dial, and an empty venue (S8)",
    "overflow_room": "the room literals with their font sizes (S8)",
    "text_stays_in_picture": "200-character input in every text field stays between x 0 and 160, and no two top-row texts overlap (S8)",
    "edge_inputs": "every row of the edge table gives its stated result (S9)",
    "seek_chip": "+30s, and -15s with an en dash that has ink in the label font (S10)",
    "stopped_has_no_progress": "no progress bar when stopped or ended, one when playing (S11)",
    "year_footer_range": "a known band, an unknown band with counts and one without (S11)",
    "travel_years": "the 20 literal years, the same year twice, and counting up (S11)",
    "scene_is_given": "scene_for makes a new scene each time, and a given sc is used (S12)",
    "tool_renders": "a full run from another folder: 46 + 6 files, the sheet, test/ unchanged (S13)",
    "tool_refuses_test_folder": "test, a folder below it, a .. path and a link: exit 2, nothing written (S13)",
    "tool_updates_references": "only failing references are rewritten, or named ones that differ, on a temporary copy (S13)",
    "classic_multiline_text": "the three-line startup text draws three lines with raqm on (S15)",
    "classic_text_unchanged": "classic text without a line break is laid out and drawn exactly as before (S15)",
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-ui-screens-v1-{run_id}-")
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
    """The REQUIRED key a test name covers, or None."""
    function = test_name.split("[", 1)[0]
    if not function.startswith("test_"):
        return None
    key = function[len("test_"):].split("__", 1)[0]
    return key if key in REQUIRED else None


def judge(xml_path, exit_code, attempts):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran, feature, covered = [], [], 0, 0, set()
    counted = {key: set() for key in CASES}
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
        if "test_ui_screens" in module:
            feature += 1
            covered.add(key_of(test))
            function, bracket, _ = test.partition("[")
            if bracket and function[len("test_"):] in CASES:
                counted[function[len("test_"):]].add(name)

    missing = [key for key in REQUIRED if key not in covered]
    few = [f"{key} {len(counted[key])} of {n}" for key, n in CASES.items() if len(counted[key]) < n]
    for key in missing:
        print(f"MISSING test_{key}: {REQUIRED[key]}")
    for attempt in attempts:
        print(f"NETWORK {attempt}")

    # The missing tests come first: before the build, other tests may fail too (a classic text
    # with a line break, where raqm is on), and the message must still begin with the reason.
    problems = []
    if feature == 0:
        problems.append("no test from test/test_ui_screens.py passed")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    if missing and feature:
        problems.append(f"no passing test for {len(missing)} of {len(REQUIRED)} required keys: {', '.join(missing)}")
    if few and feature:
        problems.append(f"too few passing cases named test_<key>[<id>]: {', '.join(few)}")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {ran} tests passed, {feature} from test_ui_screens.py, all {len(REQUIRED)} required keys covered, none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2], 0, []))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-ui-screens-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
