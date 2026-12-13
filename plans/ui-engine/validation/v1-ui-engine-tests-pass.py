"""V1: the whole test/ suite passes, and test/test_ui_engine.py has every required test.

NAMING RULE for whoever writes test/test_ui_engine.py (spec.md, section 7). Every key in
REQUIRED below needs at least one passing test in that file, named exactly `test_<key>` or
`test_<key>__<detail>` (two underscores before the detail). For example, the key
`art_cache` is covered by `test_art_cache` or `test_art_cache__clear_empties_it`, but not by
`test_art_cache_clear_empties_it`. Parameters and test classes are fine. All other tests in
the file may have any name. This check reads names and results only. Whether a test proves
what its name says is for the code review.

Default: run pytest from the current directory (the repo root), then judge its JUnit XML.
--xml FILE: judge a saved JUnit XML instead (the planted pass).
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.

pytest runs with HOME and TMPDIR inside this run's temporary folder, so a test cannot
touch the owner's real files, and with no_network.py loaded, which blocks and records any
connection that leaves this machine. A recorded attempt fails the check. Of this process's
environment, pytest is given only the variables in KEPT_ENV. The folder is removed at the end.

Programs the tests start (pi_bench, the import-order test) inherit that environment and the
repo root as current directory. no_network.py watches the pytest process only, not them.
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
    "parity_frames": "the 54 index frames equal the reference's (R8)",
    "parity_trails_sequences": "trails matches over both call sequences (R12, R13)",
    "parity_luts": "lut565 and lut888 match for every palette style (R8)",
    "parity_texture": "texture() matches, within the tolerance rule (R8)",
    "parity_record": "record() and mini_record() match, within the tolerance rule (R8)",
    "parity_to_panel": "to_panel() matches with and without an offset (R8, R15)",
    "parity_band": "band() matches for known and unknown names (R3, R8)",
    "parity_show_scenes": "show_scenes() matches for known and unknown names (R3, R8)",
    "parity_digests": "the SHA-256 cases match (R8, R17)",
    "fixture_size": "the golden fixture is under 500,000 bytes (R29)",
    "rand_known_values": "Rand gives its known first values (R9)",
    "deterministic": "show_scenes() and make_scene() repeat exactly (R9)",
    "scene_shapes": "every scene returns uint8 of the right shape for each Geom (R10)",
    "no_float_allocation": "frame() creates no float array in any scene (R11)",
    "float_spy_catches": "the float check catches scenes that do create one (R11)",
    "panel_bytes": "to_panel_bytes() is 40960 bytes of rotated big-endian RGB565 (R14)",
    "overrides_win": "override fields win over the table (R5, R6)",
    "unknown_hue_avoids_amber": "no unknown band gets an amber accent (R4)",
    "known_names_from_table": "known bands keep their table screen names (R3, R5)",
    "fonts_load": "each new font loads through the theme loader (R7, R20)",
    "packaging": "setup.py and requirements.txt list the package, fonts and numpy (R21, R22)",
    "import_order": "each module can be imported first in a fresh interpreter (R2)",
    "art_cache": "art() is cached and clear_art() empties the cache (R16)",
    "pi_bench_imports": "importing pi_bench prints nothing and touches no hardware (R23)",
    "pi_bench_math_only": "the math-only run prints the paste-back block in under 60 s (R24, R25)",
    "pi_bench_screen_on_fakes": "the --screen path runs on the fake display (R26)",
    "docs_example_scene": "the example scene in docs/UI.md works (R27)",
}


def unevaluable(message):
    print(f"cannot evaluate: {message}")
    sys.exit(2)


def run_and_judge():
    run_id = os.environ.get("MASON_VALIDATION_RUN_ID", "manual")
    folder = tempfile.mkdtemp(prefix=f"gizz-ui-engine-v1-{run_id}-")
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
    failing, skipped, ran, engine, covered = [], [], 0, 0, set()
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
        if "test_ui_engine" in module:
            engine += 1
            covered.add(key_of(test))

    missing = [key for key in REQUIRED if key not in covered]
    for key in missing:
        print(f"MISSING test_{key}: {REQUIRED[key]}")
    for attempt in attempts:
        print(f"NETWORK {attempt}")

    problems = []
    if engine == 0:
        problems.append("no test from test/test_ui_engine.py passed")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    if missing and engine:
        problems.append(f"no passing test for {len(missing)} of {len(REQUIRED)} required keys: {', '.join(missing)}")
    if attempts:
        problems.append(f"{len(attempts)} attempts to use the network")
    if exit_code:
        problems.append(f"pytest exited {exit_code}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {ran} tests passed, {engine} from test_ui_engine.py, all {len(REQUIRED)} required keys covered, none failed or skipped")
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--xml":
        sys.exit(judge(sys.argv[2], 0, []))
    if len(sys.argv) != 1:
        unevaluable("usage: v1-ui-engine-tests-pass.py [--xml FILE]")
    sys.exit(run_and_judge())
