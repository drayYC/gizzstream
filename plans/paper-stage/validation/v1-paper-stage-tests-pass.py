"""V1: the whole test suite passes offline, and test/test_paper_stage.py has a passing test for each requirement.

Runs pytest over every test file but test_archivary.py (it runs sudo and needs the network; conftest.py keeps it out
too): the long files side by side, then the files with tight real-time limits, build 1's two among them, then
test/test_paper_stage.py alone, so that R28 (at most 60 s) gets an honest time. The results come from JUnit XML.
suite.py says how each process is kept off the network and off the owner's files.

It holds only if
- test/test_paper_stage.py ran, and a `test_r<n>_` test in it passed for each requirement in REQUIREMENTS: all but
  three, which the spec proves another way. R24 is H2's, R28 is the seconds of the new file's tests, R29 is V2's and
  the older tests' in NAMED;
- no test failed or errored, none was skipped, none tried to use the network, every pytest exited 0;
- every test that pytest collected is reported, and the older files report at least BASE_TESTS, the number measured
  before the build, build 1's tests included. An exact count is not asked: other work may add tests.

Default: run the suite. --keep-cases FILE: also save the results of the older files, for the planted pass.
--cases FILE --add FILE: the planted pass: judge saved results plus the listed passing tests, without running pytest.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import sys
import time

sys.dont_write_bytecode = True  # nothing new may appear in the pinned folder

import suite  # noqa: E402
from suite import NEW, NEW_PATH, unevaluable  # noqa: E402

BASE_TESTS = 8325
REQUIREMENTS = (*range(1, 24), 25, 26, 27, 30)
NAMED = {
    "test_paper_engine": ("test_r20_each_module_is_the_delivered_one", "test_r22_the_reference_pictures_are_the_delivered_ones"),
    "test_artists_fixes": ("test_r14_the_pin_holds_the_73_base_pictures_without_s18", "test_r14_no_other_picture_appears"),
}
NEW_FILE_SECONDS = 60  # R28
LIMIT_S = 540  # at least 3 times the slower measured run of the older files


def run_suite(keep):
    groups, late = suite.split_files()
    began = time.monotonic()
    result = suite.run([groups, [late]] if late else [groups], LIMIT_S)
    if keep:
        suite.save(keep, result)
    try:
        open(NEW_PATH, encoding="utf-8").close()
    except OSError:
        return result  # before the build
    left = LIMIT_S - (time.monotonic() - began)
    new = suite.run([[[NEW_PATH]]], max(180, left))
    for key in ("rows", "attempts", "collected", "cut"):
        result[key] += new[key]
    result["exit_code"] = result["exit_code"] or new["exit_code"]
    return result


def judge(result):
    rows = result["rows"]
    problems = []
    failing = [r for r in rows if r[2] == "failed"]
    skipped = [r for r in rows if r[2] == "skipped"]
    passed = {}
    for file, name, outcome, _, _ in rows:
        if outcome == "passed":
            passed.setdefault(file, set()).add(name)
    times = [f"{file} {seconds:.0f}" for file, seconds in suite.seconds_by_file(rows).items() if seconds >= 1]
    print(f"seconds by file: {', '.join(times)}")
    for file, name, _, reason, _ in failing:
        print(f"FAILED {file}::{name}: {reason}")
    for file, name, _, reason, _ in skipped:
        print(f"SKIPPED {file}::{name}: {reason}")
    for attempt in result["attempts"]:
        print(f"NETWORK {attempt}")
    if any("raqm" in r[3].lower() for r in failing):
        print("HINT: the reference picture tests need Pillow with raqm in ~/.venvs/gizzstream (docs/UI.md)")

    # The missing file comes first: before the build the message must begin with the reason.
    if not passed.get(NEW):
        problems.append(f"no test passed from {NEW_PATH}")
    shown = {suite.requirement(n) for n in passed.get(NEW, ())}
    absent = [f"R{n}" for n in REQUIREMENTS if n not in shown]
    if absent:
        problems.append(f"{NEW_PATH} has no passing test named for {', '.join(absent)}")
    for file, names in NAMED.items():
        gone = [n for n in names if n not in passed.get(file, ())]
        if gone:
            problems.append(f"test/{file}.py has no passing {', '.join(gone)}")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    old = sum(r[0] != NEW for r in rows)
    if old < BASE_TESTS:
        problems.append(f"cut short: {old} tests reported from the older files, at least {BASE_TESTS} expected")
    problems += [f"cut short: {c}" for c in result["cut"]]
    seconds = sum(r[4] for r in rows if r[0] == NEW)
    if seconds > NEW_FILE_SECONDS:
        problems.append(f"{NEW_PATH} took {seconds:.0f} s, over the {NEW_FILE_SECONDS} s of R28")
    if result["attempts"]:
        problems.append(f"{len(result['attempts'])} attempts to use the network")
    if result["exit_code"]:
        problems.append(f"pytest exited {result['exit_code']}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {len(rows)} tests passed, {old} reported from the older files; {NEW_PATH}: "
          f"{sum(r[0] == NEW for r in rows)} tests in {seconds:.1f} s")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "--cases" and args[2] == "--add":
        sys.exit(judge(suite.load(args[1], args[3])))
    if args and not (len(args) == 2 and args[0] == "--keep-cases"):
        unevaluable("usage: v1-paper-stage-tests-pass.py [--keep-cases FILE | --cases FILE --add FILE]")
    sys.exit(judge(run_suite(args[1] if args else None)))
