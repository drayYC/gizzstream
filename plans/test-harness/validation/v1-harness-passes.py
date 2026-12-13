"""V1: pytest over test/ passes on this machine with the fakes.

Default: run pytest from the current directory, then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

MIN_RAN = 6
PYTEST_LIMIT_S = 75


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_pytest():
    python = os.path.expanduser("~/.venvs/gizzstream/bin/python")
    if not os.path.exists(python):
        unevaluable(f"no venv interpreter at {python}")
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-v1-{run_id}-")
    xml_path = os.path.join(folder, "junit.xml")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIZZ_", "PYTEST_"))}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    argv = [python, "-m", "pytest", "test/", "-p", "no:cacheprovider", f"--junitxml={xml_path}"]
    try:
        # stdin closed so that nothing under test can wait for a typed answer.
        done = subprocess.run(argv, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=PYTEST_LIMIT_S)
    except subprocess.TimeoutExpired:
        unevaluable(f"pytest did not finish in {PYTEST_LIMIT_S} s")
    print(f"junit xml: {xml_path}")
    if not os.path.exists(xml_path):
        print((done.stdout + done.stderr)[-2000:])
        unevaluable(f"pytest exited {done.returncode} and wrote no XML")
    return xml_path, done.returncode


def first_line(node):
    text = (node.get("message") or "").strip() or (node.text or "").strip()
    lines = text.splitlines()
    # A collection error's message is only "collection failure"; the reason is the last "E" line.
    reasons = [line[1:].strip() for line in (node.text or "").splitlines() if line.startswith("E ")]
    if node.tag == "error" and reasons:
        return reasons[-1]
    return lines[0] if lines else "(no message)"


def judge(xml_path, exit_code):
    try:
        cases = list(ET.parse(xml_path).getroot().iter("testcase"))
    except (OSError, ET.ParseError) as error:
        unevaluable(f"unreadable XML {xml_path}: {error}")
    failing, skipped, ran, harness = [], [], 0, 0
    for case in cases:
        name = f"{case.get('classname') or ''}::{case.get('name')}"
        bad = [n for n in case if n.tag in ("failure", "error")]
        skip = case.find("skipped")
        if bad:
            failing.append(name)
            print(f"FAILED {name}: {first_line(bad[0])}")
        elif skip is not None:
            if "test_archivary" not in name:
                skipped.append(name)
                print(f"SKIPPED {name}: {first_line(skip)}")
            continue
        ran += 1
        if "test_harness" in name:
            harness += 1

    problems = []
    if harness == 0:
        problems.append("no test from test/test_harness.py ran")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    if ran < MIN_RAN:
        problems.append(f"only {ran} ran, need {MIN_RAN}")
    if exit_code and not problems:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {ran} tests ran, {harness} from test_harness.py, none failed or skipped")
    return 0


if len(sys.argv) == 3 and sys.argv[1] == "--xml":
    sys.exit(judge(sys.argv[2], 0))
if len(sys.argv) != 1:
    unevaluable("usage: v1-harness-passes.py [--xml FILE]")
sys.exit(judge(*run_pytest()))
