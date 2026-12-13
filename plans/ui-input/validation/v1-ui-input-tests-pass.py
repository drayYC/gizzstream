"""V1: the whole test/ suite passes, and test/test_ui_input.py has every required test.

NAMING RULE for whoever writes test/test_ui_input.py (spec.md, section 7). Every key in
REQUIRED below needs at least one passing test in that file, named exactly `test_<key>` or
`test_<key>__<detail>` (two underscores before the detail). For example, the key
`repeat` is covered by `test_repeat` or `test_repeat__stops_at_release`, but not by
`test_repeat_stops_at_release`. Parameters and test classes are fine. All other tests in
the file may have any name. This check reads names and results only. Whether a test proves
what its name says is for the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot
touch the owner's real files, and with no_network.py loaded, which blocks and records any
connection that leaves this machine. A recorded attempt fails the check. Of this process's
environment, pytest is given only the variables in KEPT_ENV. The folder is removed at the end.

Programs the tests start (the import tests) inherit that environment. no_network.py watches
the pytest process only, not them.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

PYTEST_LIMIT_S = 120
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# key: what the test must show (requirement in spec.md)
REQUIRED = {
    "model_is_pure": "made-up times give the results, no thread starts, an unknown name raises (S1)",
    "boundaries": "250, 700, 120, 150 and 60 ms hold on both sides from a large start time (S2)",
    "press_without_hold": "a control with no hold gives press at once and nothing more (S3)",
    "policy_read_at_press_down": "each callback is called once at press-down, and otherwise only when S3 says (S3)",
    "tap_and_hold": "0.69 s gives a tap, 0.71 s a hold (S4)",
    "hold_fires_once": "many ticks give one hold, and the release gives nothing (S4)",
    "hold_progress": "0.0 at 0.25 s, 1.0 at 0.7 s, with the label, then hold last (S4)",
    "hold_cancel": "hold_cancel then tap from 0.25 s, only tap before (S4)",
    "late_tick": "a late tick or a late release gives one hold and no tap (S4)",
    "repeat": "FFwd and Rewind repeat every 0.5 s after hold, no burst, until release (S5)",
    "screen_change": "a screen change gives no tap and no hold_cancel (S6)",
    "one_press_one_skip": "a bounced press gives one tap, and one call through PressGuard (S7, S17)",
    "repeat_guard": "a second press within 120 ms is ignored, for that button only (S7)",
    "unmatched_release": "a release with no press, and a press whose release was lost (S8)",
    "two_controls": "two overlapping holds each keep their own times and label (S9)",
    "knob_press_undo": "steps in the 150 ms before a knob press are undone in one turn (S10)",
    "knob_press_ignores_steps": "steps while a knob is down and 150 ms after are ignored (S11)",
    "reverse_filter": "a lone reverse step within 60 ms is dropped, both directions (S12)",
    "gpio_attaches": "all 22 callbacks are set, and a board with no knobs is left unchanged (S13)",
    "handler_signatures": "every assigned handler passes gpiozero's own check (S14)",
    "gpio_posts": "a press and release put the right events on the queue, in order (S15)",
    "gpio_never_blocks": "callbacks return at once, and input.py never calls sleep (S15)",
    "tick_thread_runs_only_while_down": "no thread before a press, no tick after release (S16)",
    "tick_thread_restarts": "a hold still fires after many quick presses, in one thread (S16)",
    "gpio_close": "close() ends the thread and detaches the callbacks, twice safely (S16)",
    "press_guard": "PressGuard passes presses at 0, 121 and 242 ms of the sequence (S17)",
    "app_callback_raises": "an app callback that raises is logged and replaced by None (S18)",
    "import_is_light": "importing the module loads no numpy, gpiozero or other repo module (S18)",
    "bounce_time_on_every_button": "all eight Buttons get bounce_time=0.03 (S19)",
    "classic_wiring": "each classic when_pressed goes through its own PressGuard (S20)",
    "month_hold_removed": "no m_button.when_held, and the other seven remain (S21)",
    "docs_input_model": "docs/UI.md describes the input model (S23)",
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-ui-input-v1-{run_id}-")
    try:
        return judge(*run_pytest(folder))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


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
        if "test_ui_input" in module:
            feature += 1
            covered.add(key_of(test))

    missing = [key for key in REQUIRED if key not in covered]
    for key in missing:
        print(f"MISSING test_{key}: {REQUIRED[key]}")
    for attempt in attempts:
        print(f"NETWORK {attempt}")

    problems = []
    if feature == 0:
        problems.append("no test from test/test_ui_input.py passed")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    if missing and feature:
        problems.append(f"no passing test for {len(missing)} of {len(REQUIRED)} required keys: {', '.join(missing)}")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {ran} tests passed, {feature} from test_ui_input.py, all {len(REQUIRED)} required keys covered, none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2], 0, []))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-ui-input-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
