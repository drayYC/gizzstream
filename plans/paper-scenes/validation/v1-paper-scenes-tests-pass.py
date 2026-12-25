"""V1: the whole test suite passes offline, and the two new test files have a passing test for each requirement.

Runs pytest over every test file but test_archivary.py (it runs sudo and needs the network; conftest.py keeps it out
too): the long files side by side, then the files with tight real-time limits, those of builds 1 to 3 among them, then
test/test_paper_scenes.py alone, then test/test_paper_scenes_long.py alone, so that R31 (at most 60 s and 90 s) gets
honest times. The results come from JUnit XML. suite.py says how each process is kept off the network and off the
owner's files.

It holds only if
- both new files ran, and a `test_r<n>_` test passed for each requirement in REQUIREMENTS, in the file that the spec
  names for it: R24 in the long one, the others in the first. R30 is V2's and R31 is the seconds of the new files' tests;
- no test failed or errored, none was skipped or is an expected failure, none tried to use the network, every pytest
  exited 0;
- every test that pytest collected is reported, and the older files report at least as many as before the build. The
  spec (4.10) lets the six tests in MAY_CHANGE be edited, so their cases are left out of that count, and FUNCTIONS says
  how many passing test functions two older files must still have, whatever their names. The two tests of
  test_art_packs.py in 4.10 are counted as they are. That only the tests of 4.10 changed is V2's. An exact count is not
  asked: more cases of an older test are no loss.

Default: run the suite. --keep-cases FILE: also save the results of the older files, for the planted pass.
--cases FILE --add FILE: the planted pass: judge saved results plus the listed passing tests, without running pytest.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import os
import sys
import time

sys.dont_write_bytecode = True  # nothing new may appear in the pinned folder

import suite  # noqa: E402
from suite import LONG, NEW, path_of, unevaluable  # noqa: E402

BASE_TESTS = 9368  # reported from the older files before the build
STAGE = "test_paper_stage"
FUNCTIONS = {STAGE: 175, "test_paper_lists": 178}  # test functions in these files before the build
MAY_CHANGE = {  # the tests of spec 4.10 in STAGE, and the cases of each before the build
    "test_r20_closing_for_another_show_keeps_the_rose_until_that_stage_is_made": 1,
    "test_r20_each_control_closes_the_rose_in_the_next_round_and_does_its_work": 1,
    "test_r20_the_rose_opens_after_the_delay_and_not_before_and_never_with_visuals_off": 2,
    "test_r20_with_no_rose_to_show_playing_goes_on_on_the_panel": 2,
    "test_r20_a_rose_too_slow_is_turned_off_by_the_guard_and_playing_stays": 1,
    "test_r20_none_of_todays_scenes_is_made": 1,
}
REQUIREMENTS = {NEW: tuple(n for n in range(1, 30) if n != 24), LONG: (24,)}
NAMED = {
    "test_paper_engine": ("test_r20_each_module_is_the_delivered_one", "test_r22_the_reference_pictures_are_the_delivered_ones"),
    "test_artists_fixes": ("test_r14_the_pin_holds_the_73_base_pictures_without_s18", "test_r14_no_other_picture_appears"),
}
NEW_FILE_SECONDS = {NEW: 60, LONG: 90}  # R31
LIMIT_S = 750  # at least 3 times the slower measured run of the older files
NEW_LIMIT_S = 300  # for one new file: a file over its R31 time must still end, so that V1 can say by how much


def run_suite(keep):
    groups, late = suite.split_files()
    began = time.monotonic()
    result = suite.run([groups, [late]] if late else [groups], LIMIT_S)
    print(f"older files: {time.monotonic() - began:.0f} s of {LIMIT_S} s")
    if keep:
        suite.save(keep, result)
    for file in (NEW, LONG):
        if not os.path.exists(path_of(file)):
            continue  # before the build
        began = time.monotonic()
        new = suite.run([[[path_of(file)]]], NEW_LIMIT_S)
        print(f"{path_of(file)} alone: {time.monotonic() - began:.0f} s of {NEW_LIMIT_S} s, with the start of pytest")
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

    # The missing files come first: before the build the message must begin with the reason.
    problems += [f"no test passed from {path_of(file)}" for file in REQUIREMENTS if not passed.get(file)]
    for file, numbers in REQUIREMENTS.items():
        shown = {suite.requirement(n) for n in passed.get(file, ())}
        absent = [f"R{n}" for n in numbers if n not in shown]
        if absent:
            problems.append(f"{path_of(file)} has no passing test named for {', '.join(absent)}")
    for file, names in NAMED.items():
        gone = [n for n in names if n not in passed.get(file, ())]
        if gone:
            problems.append(f"{path_of(file)} has no passing {', '.join(gone)}")
    if failing:
        problems.append(f"{len(failing)} failed or errored")
    if skipped:
        problems.append(f"{len(skipped)} skipped")
    old = [r for r in rows if r[0] not in REQUIREMENTS]
    counted = sum(not (r[0] == STAGE and function_of(r[1]) in MAY_CHANGE) for r in old)
    least = BASE_TESTS - sum(MAY_CHANGE.values())
    if counted < least:
        problems.append(f"cut short: {counted} tests reported from the older files without the six of spec 4.10, at least {least} expected")
    for file, before in FUNCTIONS.items():
        functions = len({function_of(n) for n in passed.get(file, ())})
        if functions < before:
            problems.append(f"{path_of(file)} has {functions} passing test functions, {before} before the build")
    problems += [f"cut short: {c}" for c in result["cut"]]
    took = {file: sum(r[4] for r in rows if r[0] == file) for file in REQUIREMENTS}
    for file, limit in NEW_FILE_SECONDS.items():
        if took[file] > limit:
            problems.append(f"{path_of(file)} took {took[file]:.0f} s, over the {limit} s of R31")
    if result["attempts"]:
        problems.append(f"{len(result['attempts'])} attempts to use the network")
    if result["exit_code"]:
        problems.append(f"pytest exited {result['exit_code']}")
    if problems:
        print("V1: " + "; ".join(problems))
        return 1
    new = ", ".join(f"{path_of(f)} {sum(r[0] == f for r in rows)} tests in {took[f]:.1f} s" for f in REQUIREMENTS)
    print(f"ok: {len(rows)} tests passed, {len(old)} reported from the older files; {new}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "--cases" and args[2] == "--add":
        sys.exit(judge(suite.load(args[1], args[3])))
    if args and not (len(args) == 2 and args[0] == "--keep-cases"):
        unevaluable("usage: v1-paper-scenes-tests-pass.py [--keep-cases FILE | --cases FILE --add FILE]")
    sys.exit(judge(run_suite(args[1] if args else None)))
