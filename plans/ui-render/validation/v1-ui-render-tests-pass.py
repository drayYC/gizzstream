"""V1: the whole test/ suite passes, and three test files hold every test that spec.md section 4 requires.

NAMING RULE for whoever writes those tests. REQUIRED below lists, for each file, its keys and
the least number of passing tests for each. A test counts for a key only in that key's own
file, and only if it is named exactly `test_<key>` or `test_<key>__<detail>` (two underscores
before the detail). For example, `test_strips[A1]` and `test_strips__a1` both count for
`strips`, but `test_strips_a1` does not. Parameters and test classes are fine. Each parameter
case counts as one test; a loop inside one test counts as one. All other tests may have any name.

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

PYTEST_LIMIT_S = 245
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# The file that does not exist before the build.
FEATURE = "test_ui_render"

# test file: {key: (least number of passing tests, what they must show)}
REQUIRED = {
    "test_ui_render": {
        "panel_arguments": (4, "the driver gets the classic arguments: both rotations, with and without the offset (S1)"),
        "screen_flags": (8, "~/.screen_desc is read as today, in all eight cases (S1)"),
        "classic_screen_unchanged": (1, "controls.py keeps its early return, log lines and results (S1)"),
        "display_imports_light": (1, "importing display loads only the standard library (S1)"),
        "panel_rect": (6, "three boxes in both rotations (S2)"),
        "partial_push_bytes": (4, "a region sends the bytes a full frame would: both rotations, with and without the offset (S2, S3)"),
        "full_push_bytes": (4, "a full frame equals viz.to_panel_bytes: both rotations, with and without the offset (S2, S3)"),
        "panel_matches": (1, "after a push the panel holds the frame that was meant, all 20480 pixels (S3, S16)"),
        "first_push_is_whole": (1, "a smaller first region goes out inside a black frame (S4)"),
        "psychedelic_edge_is_black": (1, "one black push covers the extra row and column, on that panel only (S4)"),
        "fallback": (3, "_block missing, raising, and stock: whole pictures through image(), logged once (S5)"),
        "fallback_fails_too": (1, "push returns False, one log line, a retry at most once a second (S5)"),
        "light_waits_for_picture": (1, "the light stays off until a picture is there (S6)"),
        "fade_steps": (1, "12 steps by elapsed time, and an exact last value (S6)"),
        "light_without_pwm": (1, "any PWMLED error leads to a plain LED, then to no light (S6)"),
        "brightness_limits": (1, "0.1 to 1.0, and no fade goes above it (S6)"),
        "sleep_and_wake": (1, "0.6 s out, the picture first, then 0.3 s in (S6)"),
        "idle": (1, "a still picture is pushed once, then nothing (S7)"),
        "post_never_blocks": (1, "post returns while a push is held (S8)"),
        "newest_wins": (1, "of several posts only the last is drawn (S8)"),
        "retarget": (1, "a new request takes over on the next round (S9)"),
        "updates_do_not_cut": (1, "an ordinary update for the same show does not cut a transition (S9)"),
        "travel_runs_24_frames": (1, "Landing waits until Travel has run 24 frames (S9)"),
        "late_frames_are_skipped": (1, "the frame number follows elapsed time, nothing is queued (S10)"),
        "tiers_down": (2, "40 ms goes to 15, 60 ms goes to 10, and it is logged (S11)"),
        "tiers_up": (1, "up one tier after 5 s of keeping up (S11)"),
        "tiers_ignore_short_bursts": (1, "one slow frame or short transition changes nothing (S11)"),
        "fps_cap": (1, "the cap holds at every tier (S11)"),
        "ambient_guard": (1, "5 s under 12 frames a second calls back once (S12)"),
        "draw_error_keeps_picture": (1, "the last good picture and the light stay (S13)"),
        "draw_error_first": (1, "a notice when nothing was ever drawn, then a grey frame (S13)"),
        "draw_error_moves_on": (1, "the request is dropped, and what follows it is shown (S13)"),
        "callback_error": (1, "an error in a callback is logged and goes no further (S13)"),
        "thread_survives": (1, "an error elsewhere is logged and the thread goes on (S13)"),
        "start_and_stop": (1, "a post before start, a second start, stop twice and from a callback (S14)"),
        "stats": (1, "frames, fps, average and worst times, tier (S15)"),
        "changed_rows": (1, "runs of changed rows, joined and narrowed (S16)"),
        "spin_box_only": (1, "a spin frame pushes (84,0,76,66) only (S16)"),
        "reel_box_only": (3, "a roll pushes its own reel's box only: month, day, year (S16)"),
        "collecting_box": (1, "22x22 at the band's place (S16)"),
        "search_dots": (1, "only rows of the searching row, 2.5 times a second (S16)"),
        "hold_bar": (2, "over a still picture; over a spinning record, then released (S16, S20)"),
        "menu_scroll": (1, "one round of changed rows with the scrollbar and the counter (S16)"),
        "strips": (6, "A1, A2, A3, A12, A13 and A14 match the reference strips frame by frame (S17)"),
        "angle_runs_on": (1, "the record's angle runs on through hand-overs (S17)"),
        "spin_cache": (1, "36 frames, made once per show, dropped when the show changes (S18)"),
        "pause_holds_angle": (1, "a pause holds the angle (S18)"),
        "boot_cache": (1, "one cache for the boot record, kept with new status text (S18)"),
        "scene_made_once": (1, "one scene from Opening into Ambient, and from RandomTrip into Travel (S19)"),
        "scene_warmed_first": (1, "the first frame() call is made before any frame of it is due (S19)"),
        "melt_and_caption": (1, "both scenes live in the melt, and a caption only when asked for (S19)"),
        "random_trip": (1, "RANDOM SHOW for 32 frames, then the date (S20)"),
        "shutdown_slows": (1, "40 frames, the angle by the closed-form sum (S20)"),
        "crossfade": (1, "blends at 1/4, 2/4 and 3/4 (S20)"),
        "crossfade_skipped": (1, "none after a knob, for the named requests, or after wake (S20)"),
        "fast_detents": (1, "detents under 100 ms apart draw the end at once (S20)"),
        "demo_tour": (1, "ruling 6's tour in its order (S24)"),
        "demo_flags": (1, "each flag reaches the display (S24)"),
        "demo_without_panel": (1, "--no-panel needs no hardware and ends with the paste-back block (S24)"),
        "bench_uses_display": (1, "pi_bench pushes through display.py (S24)"),
    },
    "test_ui_screens": {
        "long_title_ambient": (2, "200 characters, as words and as one word, cut inside the caption (S25)"),
        "long_title_now_playing": (2, "200 characters, as words and as one word, cut on the Dial's line (S25)"),
        "empty_year_bars": (1, "rows 123 and 124 in OFF, the dialled year in AMBER (S25)"),
        "empty_seek_bar": (1, "rows 123 to 127 all OFF (S25)"),
        "imports_from_package_are_seen": (1, "a planted `from timemachine.ui import input` is found (S25)"),
    },
    "test_updater": {
        "sudo_rule_text": (1, "the whole file: five literal commands and nothing else (S21)"),
        "sudo_rule_matches_the_code": (1, "the rule and the program's own commands agree (S21)"),
        "sudo_rule_install_order": (1, "tee, chmod, visudo -cf, mv, then the units (S22)"),
        "sudo_rule_refused": (3, "tee, visudo and mv fail: nothing after it, no temporary file left (S22)"),
        "sudo_rule_user_names": (5, "two names pass, three are refused before any sudo (S22)"),
        "sudo_never_asks": (1, "-n in all five calls (S23)"),
        "missing_rule_stops_early": (1, "failed before any change, with its message (S23)"),
        "early_check_only_when_needed": (2, "not when up to date, not while an update is being undone (S23)"),
        "start_failure_is_logged": (3, "the last line of the error, timed out, could not be run (S23)"),
    },
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    need_git()
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-ui-render-v1-{run_id}-")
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
    """The key a test name stands for: `strips` for `test_strips__a1[x]`. None if it is not a test."""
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
        unevaluable("usage: v1-ui-render-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
