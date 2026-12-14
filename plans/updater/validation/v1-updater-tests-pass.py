"""V1: the whole test/ suite passes, and test/test_updater.py has every required test.

NAMING RULE for whoever writes test/test_updater.py (spec.md, section 6). Every key in
REQUIRED below needs at least one passing test in that file, named exactly `test_<key>` or
`test_<key>__<detail>` (two underscores before the detail). For example, the key `lock` is
covered by `test_lock` or `test_lock__killed_holder`, but not by `test_lock_killed_holder`.
Parameters and test classes are fine. All other tests in the file may have any name. This
check reads names and results only. Whether a test proves what its name says is for the
code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass). It needs no git and no venv.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot
touch the owner's real files, and with no_network.py loaded, which blocks and records any
connection that leaves this machine. A recorded attempt fails the check. Of this process's
environment, pytest is given only the variables in KEPT_ENV. The folder is removed at the end.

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

PYTEST_LIMIT_S = 150
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# key: what the test must show (requirement in spec.md)
REQUIRED = {
    "branch_option": "default, another branch, a missing, empty or broken file, a bad name (S1)",
    "import_is_light": "only the standard library, no thread; --recover works without the rest of the package (S2)",
    "time_limit_ends_children": "a timed-out command leaves no grandchild; one that refuses signals is not waited for (S2)",
    "check_up_to_date": "state, short ids, exit code, update.json not written (S3)",
    "check_available": "state, short ids, exit code, update.json not written (S3)",
    "check_offline": "state, exit code, update.json not written (S3)",
    "check_branch_missing": "failed, and the message names the branch (S3)",
    "check_exact_branch": "x/stable alone is not stable (S3)",
    "apply_happy_path": "HEAD at the tip and detached, done, journal gone, one restart (S4)",
    "apply_up_to_date": "final state, nothing changed, no restart (S4)",
    "apply_offline": "final state, nothing changed, no restart (S4)",
    "state_sequence": "the exact order of states with and without pip, five fields each time (S4)",
    "state_file_atomic": "a write that fails half way leaves the old record readable (S4)",
    "pip_only_when_needed": "setup.py, requirements.txt, neither (S4)",
    "fetch_fails": "failed, nothing changed, no restart, no notice, the message names the step (S6)",
    "checkout_fails": "files back at the old version, failed, no restart, no notice, no journal (S6)",
    "rollback_on_pip": "back at the old version, pip runs again, restarted, rolled_back, notice, no journal (S6)",
    "rollback_on_health_timeout": "as rollback_on_pip, and pip again only if it had run (S6)",
    "rollback_fails": "failed, journal kept, lock released before the restart, whose --recover repairs it (S6)",
    "rollback_on_early_crash": "not active, a changed value within 30 s, failed reads (S7)",
    "artist_restart_is_not_a_crash": "the mark rewritten in the same process still ends in done (S7)",
    "refuses_local_edits": "failed, nothing changed, no restart (S5)",
    "refuses_git_lock": "failed, nothing changed, no restart (S5)",
    "refuses_non_descendant": "failed, nothing changed, no restart (S5)",
    "refuses_file_in_the_way": "an untracked file, an ignored file, a file where a folder is needed (S5)",
    "user_data_kept": "show lists, a stray file and the options file byte-identical (S8)",
    "lock": "a second apply() changes nothing, and a killed holder leaves no lock (S4)",
    "recover_nothing_to_do": "no command run and nothing written (S9)",
    "recover_while_update_runs": "does nothing and does not wait during a live restart (S9)",
    "recover_each_step": "every row of the power-cut table (S9)",
    "recover_during_rollback": "cut after each step of going back, then repaired (S9)",
    "recover_git_locks": "leftover index.lock and HEAD.lock (S9)",
    "recover_removes_new_files": "the new version's files are gone, and the same update then works (S8)",
    "recover_keeps_user_data": "as user_data_kept (S9)",
    "apply_after_a_cut": "goes back, restarts once, rolled_back, does not update (S4)",
    "recover_leaves_a_hand_repair": "HEAD elsewhere, or an unreadable journal: files unchanged, journal removed (S9)",
    "recover_pip": "only if pip had started, with the exact command (S10)",
    "recover_gives_up": "after three failures the journal is gone and the next start does nothing (S9)",
    "recover_time_limit": "the commands' limits never add up to more than 240 s (S11)",
    "log_has_no_git_text": "git's error text is in neither the log nor update.json (S12)",
    "main_modes": "each mode, none or two is an error, an unexpected error ends in a final state (S13)",
    "health_mark": "the running commit (S14)",
    "health_mark_unknown": "unknown, and a log line (S14)",
    "health_mark_before_loop": "the order in main() (S19)",
    "rollback_notice_once": "true once, then false, shown 5 s before the mark (S19)",
    "status_texts": "every state gives its text, show is called only on a change (S15)",
    "status_ignores_old_result": "an old final record is ignored, one that is not final is followed (S15)",
    "status_unit_never_starts": "non-zero exit, OSError, time-out, no new record in 30 s (S15)",
    "status_time_limit": "None at 200 s (S15)",
    "status_text_fits": "the width of each line show_update_status draws, with the real font (S16)",
    "menu_update": "command, texts, screen restored, music for each result (S17, S21)",
    "stop_hold": "held and released, no 25 s wait, screen restored, music stays stopped, presses dropped (S18, S21)",
    "loop_error_exits": "a main-loop error is logged and ends the process with code 1 (S20)",
    "loop_exit_does_not_wait": "a live non-daemon thread does not hold the exit back (S20)",
    "loop_other_exits_unchanged": "a normal return, KeyboardInterrupt and SystemExit as today (S20)",
    "units": "both unit files (S11, S22, S23)",
    "install_service": "both units installed, only timemachine enabled, with a fake sudo (S24)",
    "entry_point": "gizzstream-update in console_scripts (S25)",
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-updater-v1-{run_id}-")
    try:
        return judge(*run_pytest(folder))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def need_git():
    """The tests use the real git. Without it they would fail one by one and hide the reason."""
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
        if "test_updater" in module:
            feature += 1
            covered.add(key_of(test))

    missing = [key for key in REQUIRED if key not in covered]
    for key in missing:
        print(f"MISSING test_{key}: {REQUIRED[key]}")
    for attempt in attempts:
        print(f"NETWORK {attempt}")

    problems = []
    if feature == 0:
        problems.append("no test from test/test_updater.py passed")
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
    print(f"ok: {ran} tests passed, {feature} from test_updater.py, all {len(REQUIRED)} required keys covered, none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2], 0, []))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-updater-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
