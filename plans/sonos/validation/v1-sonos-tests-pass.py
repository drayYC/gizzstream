"""V1: the whole test/ suite passes, and test/test_sonos.py covers the brief's behaviours.

NAMING RULE for whoever writes test/test_sonos.py. Every key in BEHAVIOURS below needs at
least one passing test in that file, named exactly `test_<key>` or `test_<key>__<detail>`
(two underscores before the detail). For example, the key `pause` is covered by
`test_pause` or `test_pause__sends_one_pause`, but not by `test_pause_sends_one_pause`.
Parameters and test classes are fine. All other tests in the file may have any name.
This check reads names and results only. Whether a test proves what its name says is for
the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot
touch the real options file, and with no_network.py loaded, which blocks and records any
connection that leaves this machine. A recorded attempt fails the check. Of this process's
environment, pytest is given only the variables in KEPT_ENV. The folder is removed at the end.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

PYTEST_LIMIT_S = 75
KEPT_ENV = ("PATH", "LANG", "LC_ALL", "LC_CTYPE")
VALIDATION_DIR = os.path.dirname(os.path.abspath(__file__))

# key: what the test must show (requirement in spec.md)
BEHAVIOURS = {
    "room_list_is_sorted_after_this_box": "menu list is Cancel, This box, then the rooms sorted by name (R3, R4)",
    "saved_room_found": "the saved room is found and gets a SonosPlayer (R7)",
    "saved_room_missing_uses_jack": "the saved room is not found: the jack player, and the name is reported (R7)",
    "load_clears_queue": "insert_tape clears the room's queue before adding (R13)",
    "load_queues_one_url_per_track": "insert_tape queues one URL per playable track, in order (R9, R13)",
    "flac_16_44_accepted": "a show with 16-bit/44.1 kHz FLAC headers is sent as FLAC (R11, R12)",
    "flac_24_48_accepted": "a show with 24-bit/48 kHz FLAC headers is sent as FLAC (R11, R12)",
    "flac_24_96_rejected": "a show with 24-bit/96 kHz FLAC headers is sent as MP3 (R10-R12)",
    "failed_header_falls_back_to_mp3": "a header read that fails or times out means MP3 (R11)",
    "shorten_never_sent": "Shorten files are never queued (R10)",
    "play": "play starts or resumes the room (R15)",
    "pause": "pause pauses the room (R16)",
    "stop_then_play_starts_at_track_1": "stop, then play, starts at track 1 (R15, R16)",
    "next": "next moves to the following track (R17)",
    "prev": "prev moves to the track before (R17)",
    "seek_back_stops_at_track_start": "a seek back never goes below 0 (R19)",
    "seek_past_end_goes_to_next_track": "a seek past the end goes to the next track (R19)",
    "poll_reports_index_from_0": "a poll reports a track change with a 0-based index (R25, R26)",
    "poll_reports_none_at_end": "the end of the last track is reported as None (R26)",
    "volume_write_not_sent": "writing the volume sends nothing to the speaker (R20)",
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-sonos-v1-{run_id}-")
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
    home, tmp = os.path.join(folder, "home"), os.path.join(folder, "tmp")
    os.mkdir(home)
    os.mkdir(tmp)
    env = {k: os.environ[k] for k in KEPT_ENV if k in os.environ}
    env.update(HOME=home, TMPDIR=tmp, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=VALIDATION_DIR, V1_NETWORK_LOG=network_log)
    argv = [python, "-m", "pytest", "test/", "-p", "no:cacheprovider", "-p", "no_network", f"--junitxml={xml_path}"]
    try:
        # stdin closed so that nothing under test can wait for a typed answer.
        done = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=PYTEST_LIMIT_S)
    except subprocess.TimeoutExpired:
        unevaluable(f"pytest did not finish in {PYTEST_LIMIT_S} s")
    if not os.path.exists(xml_path):
        print((done.stdout + done.stderr)[-2000:])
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


def behaviour_of(test_name):
    """The BEHAVIOURS key a test name covers, or None."""
    function = test_name.split("[", 1)[0]
    if not function.startswith("test_"):
        return None
    key = function[len("test_"):].split("__", 1)[0]
    return key if key in BEHAVIOURS else None


def judge(xml_path, exit_code, attempts):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran, sonos, covered = [], [], 0, 0, set()
    for case in cases:
        test = case.get("name") or ""
        # A file that cannot be collected has no classname; its name is the module.
        module = (case.get("classname") or test).split(".")
        name = f"{case.get('classname') or ''}::{test}"
        bad = [n for n in case if n.tag in ("failure", "error")]
        skip = case.find("skipped")
        if bad:
            failing.append(name)
            print(f"FAILED {name}: {first_line(bad[0])}")
            continue
        if skip is not None:
            if "test_archivary" not in module:
                skipped.append(name)
                print(f"SKIPPED {name}: {first_line(skip)}")
            continue
        ran += 1
        if "test_sonos" in module:
            sonos += 1
            covered.add(behaviour_of(test))

    missing = [key for key in BEHAVIOURS if key not in covered]
    for key in missing:
        print(f"MISSING test_{key}: {BEHAVIOURS[key]}")
    for attempt in attempts:
        print(f"NETWORK {attempt}")

    problems = []
    if sonos == 0:
        problems.append("no test from test/test_sonos.py passed")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    if missing and sonos:
        problems.append(f"no passing test for {len(missing)} of {len(BEHAVIOURS)} behaviours: {', '.join(missing)}")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {ran} tests passed, {sonos} from test_sonos.py, all {len(BEHAVIOURS)} behaviours covered, none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2], 0, []))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-sonos-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
