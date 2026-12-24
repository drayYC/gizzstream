"""V1: the whole test suite passes offline, and test/test_paper_lists.py has a passing test for each requirement.

Runs pytest over every test file but test_archivary.py (it runs sudo and needs the network; conftest.py keeps it out
too): the long files side by side, then the files with tight real-time limits, those of builds 1 and 2 among them, then
test/test_paper_lists.py alone, so that R35 (at most 60 s) gets an honest time. The results come from JUnit XML.
suite.py says how each process is kept off the network and off the owner's files.

It holds only if
- test/test_paper_lists.py ran, and a `test_r<n>_` test in it passed for each requirement in REQUIREMENTS: all but
  two, which are proven another way. R34 is V2's and the older tests' in NAMED, R35 is the seconds of the new file's
  tests;
- no test failed or errored, none was skipped, none tried to use the network, every pytest exited 0;
- every test that pytest collected is reported, and the older files report at least as many as before the build. The
  spec (4.12) lets the five tests in MAY_CHANGE be edited or renamed, so their cases are left out of that count, and
  test/test_paper_stage.py must instead still have as many passing test functions as before, whatever their names. That
  only those five changed is V2's. An exact count is not asked: a renamed test adds its cases to the count.

Default: run the suite. --keep-cases FILE: also save the results of the older files, for the planted pass.
--cases FILE --add FILE: the planted pass: judge saved results plus the listed passing tests, without running pytest.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import sys
import time

sys.dont_write_bytecode = True  # nothing new may appear in the pinned folder

import suite  # noqa: E402
from suite import NEW, NEW_PATH, unevaluable  # noqa: E402

BASE_TESTS = 8668  # reported from the older files before the build
STAGE = "test_paper_stage"
STAGE_FUNCTIONS = 175  # test functions in test/test_paper_stage.py before the build
MAY_CHANGE = {  # the tests of spec 4.12, all in STAGE, and the cases of each before the build
    "test_r2_every_screen_of_the_paper_look_is_shown_and_counted_under_todays_name": 1,
    "test_r1_both_looks_post_the_same_requests": 1,
    "test_r12_with_no_sound_the_controller_gives_up_after_twenty_seconds_and_select_tries_again": 1,
    "test_r13_no_wifi_over_a_flight_and_back_lands_on_the_show": 1,
    "test_r19_a_save_asked_from_a_menu_is_todays_notice_and_from_a_screen_left_is_none": 2,
}
REQUIREMENTS = tuple(range(1, 34))
NAMED = {
    "test_paper_engine": ("test_r20_each_module_is_the_delivered_one", "test_r22_the_reference_pictures_are_the_delivered_ones"),
    "test_artists_fixes": ("test_r14_the_pin_holds_the_73_base_pictures_without_s18", "test_r14_no_other_picture_appears"),
}
NEW_FILE_SECONDS = 60  # R35
LIMIT_S = 600  # at least 3 times the slower measured run of the older files (188 s and 182 s at the base)


def run_suite(keep):
    groups, late = suite.split_files()
    began = time.monotonic()
    result = suite.run([groups, [late]] if late else [groups], LIMIT_S)
    print(f"older files: {time.monotonic() - began:.0f} s of {LIMIT_S} s")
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


def function_of(name):
    """The test function of a case: `test_x[a]` gives `test_x`."""
    return name.split("[", 1)[0]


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
    old = [r for r in rows if r[0] != NEW]
    counted = sum(not (r[0] == STAGE and function_of(r[1]) in MAY_CHANGE) for r in old)
    least = BASE_TESTS - sum(MAY_CHANGE.values())
    if counted < least:
        problems.append(f"cut short: {counted} tests reported from the older files without the five of spec 4.12, at least {least} expected")
    functions = len({function_of(n) for n in passed.get(STAGE, ())})
    if functions < STAGE_FUNCTIONS:
        problems.append(f"test/{STAGE}.py has {functions} passing test functions, {STAGE_FUNCTIONS} before the build")
    problems += [f"cut short: {c}" for c in result["cut"]]
    seconds = sum(r[4] for r in rows if r[0] == NEW)
    if seconds > NEW_FILE_SECONDS:
        problems.append(f"{NEW_PATH} took {seconds:.0f} s, over the {NEW_FILE_SECONDS} s of R35")
    if result["attempts"]:
        problems.append(f"{len(result['attempts'])} attempts to use the network")
    if result["exit_code"]:
        problems.append(f"pytest exited {result['exit_code']}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    print(f"ok: {len(rows)} tests passed, {len(old)} reported from the older files; {NEW_PATH}: "
          f"{len(rows) - len(old)} tests in {seconds:.1f} s")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "--cases" and args[2] == "--add":
        sys.exit(judge(suite.load(args[1], args[3])))
    if args and not (len(args) == 2 and args[0] == "--keep-cases"):
        unevaluable("usage: v1-paper-lists-tests-pass.py [--keep-cases FILE | --cases FILE --add FILE]")
    sys.exit(judge(run_suite(args[1] if args else None)))
