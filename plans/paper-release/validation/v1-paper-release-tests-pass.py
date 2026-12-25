"""V1: the whole test suite passes offline, and the new test file has a passing test for each requirement.

Runs pytest over every test file but test_archivary.py (it runs sudo and needs the network; conftest.py keeps it out
too): the long files side by side, then the files with tight real-time limits, those of builds 1 to 4 among them, then
test/test_paper_release.py alone, so that R22 (at most 60 s) gets an honest time. The results come from JUnit XML.
suite.py says how each process is kept off the network and off the owner's files.

It holds only if
- the new file ran, and a `test_r<n>_` test in it passed for each of R1 to R20. R21 is V2's and R22 is this check;
- no test failed or errored, none was skipped or is an expected failure, none tried to use the network, every pytest
  exited 0;
- every test that pytest collected is reported, and the older files report at least as many as before the build. The
  spec (4.8) lets the tests in MAY_CHANGE be edited, so their cases are left out of that count, and FUNCTIONS says how
  many passing test functions each of those files must still have, whatever their names. That only the tests of 4.8
  changed is V2's. An exact count is not asked: more cases of an older test are no loss.

Default: run the suite. --keep-cases FILE: also save the results of the older files, for the planted pass.
--cases FILE --add FILE: the planted pass: judge saved results plus the listed passing tests, without running pytest.
Exit 0 = holds, 1 = does not hold, 2 = could not be evaluated.
"""
import os
import sys
import time

sys.dont_write_bytecode = True  # nothing new may appear in the pinned folder

import suite  # noqa: E402
from suite import NEW, path_of, unevaluable  # noqa: E402

BASE_TESTS = 9668  # reported from the older files before the build
FUNCTIONS = {  # passing test functions in these files before the build
    "test_paper_engine": 135,
    "test_ui_app": 214,
    "test_show_end": 86,
    "test_paper_stage": 175,
    "test_paper_lists": 178,
    "test_wifi_web": 44,
    "test_ui_menus": 161,
    "test_fix_pack": 157,
}
MAY_CHANGE = {  # the tests of spec 4.8 by file, and the cases of each before the build
    "test_paper_engine": {
        "test_r17_the_look_is_paper_only_for_that_exact_text": 7,
        "test_r24_paper_and_back_keeps_every_other_key_in_its_order": 1,
        "test_r24_with_no_file_paper_makes_one_and_now_does_not": 1,
        "test_r24_a_linked_file_stays_a_link": 1,
        "test_r24_a_refused_restart_exits_1_with_the_file_written": 2,
    },
    "test_ui_app": {
        "test_settings__defaults_for_a_missing_file": 1,
        "test_settings__a_broken_file_gives_the_defaults_and_one_log_line": 5,
        "test_settings__a_wrong_typed_key_gets_its_default_and_the_rest_is_kept": 1,
        "test_settings__a_file_that_cannot_be_read_gives_the_defaults_and_one_log_line_by_type": 1,
        "test_flow__20_s_with_no_audio_shows_couldnt_play_and_select_tries_again": 1,
        "test_notices__couldnt_play_is_never_timed_select_retries_stop_and_month_leave_a_knob_opens_the_dial_others_do_nothing": 1,
    },
    "test_show_end": {
        "test_a_load_that_never_starts_gives_couldnt_play_at_20_seconds_and_the_queue_runs": 1,
        "test_a_tour_show_that_never_starts_gives_couldnt_play_and_a_stale_minus_one_does_not_end_it": 1,
    },
    "test_paper_stage": {
        "test_r12_with_no_sound_the_controller_gives_up_after_twenty_seconds_and_select_tries_again": 1,
    },
    "test_paper_lists": {
        "test_r14_boot_and_cant_play_reach_the_panel_as_messages_from_the_controller": 1,
    },
    "test_wifi_web": {
        "test_layout__the_colours_equal_the_screens_colours": 1,
    },
    "test_ui_menus": {
        "test_speaker__jack_to_a_room_and_back_keeps_the_tape_the_track_and_the_place_and_saves_each_output": 1,
        "test_speaker__a_room_that_cannot_be_reached_says_so_saves_nothing_and_the_old_one_plays_on": 1,
        "test_speaker__a_room_that_fails_to_load_the_show_is_closed_and_the_old_one_plays_on": 1,
    },
    "test_fix_pack": {
        "test_r8_a_switch_from_a_room_to_the_jack_keeps_the_song": 1,
    },
}
REQUIREMENTS = {NEW: tuple(range(1, 21))}
NAMED = {
    "test_paper_engine": ("test_r20_each_module_is_the_delivered_one", "test_r22_the_reference_pictures_are_the_delivered_ones"),
    "test_artists_fixes": ("test_r14_the_pin_holds_the_73_base_pictures_without_s18", "test_r14_no_other_picture_appears"),
}
NEW_FILE_SECONDS = {NEW: 60}  # R22
LIMIT_S = 1200  # at least 3 times the slower measured run of the older files
NEW_LIMIT_S = 300  # for the new file: a file over its R22 time must still end, so that V1 can say by how much


def run_suite(keep):
    groups, late = suite.split_files()
    began = time.monotonic()
    result = suite.run([groups, [late]] if late else [groups], LIMIT_S)
    print(f"older files: {time.monotonic() - began:.0f} s of {LIMIT_S} s")
    if keep:
        suite.save(keep, result)
    if os.path.exists(path_of(NEW)):  # not before the build
        began = time.monotonic()
        new = suite.run([[[path_of(NEW)]]], NEW_LIMIT_S)
        print(f"{path_of(NEW)} alone: {time.monotonic() - began:.0f} s of {NEW_LIMIT_S} s, with the start of pytest")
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
    counted = sum(function_of(r[1]) not in MAY_CHANGE.get(r[0], ()) for r in old)
    least = BASE_TESTS - sum(sum(cases.values()) for cases in MAY_CHANGE.values())
    if counted < least:
        problems.append(f"cut short: {counted} tests reported from the older files without those of spec 4.8, at least {least} expected")
    for file, before in FUNCTIONS.items():
        functions = len({function_of(n) for n in passed.get(file, ())})
        if functions < before:
            problems.append(f"{path_of(file)} has {functions} passing test functions, {before} before the build")
    problems += [f"cut short: {c}" for c in result["cut"]]
    took = {file: sum(r[4] for r in rows if r[0] == file) for file in REQUIREMENTS}
    for file, limit in NEW_FILE_SECONDS.items():
        if took[file] > limit:
            problems.append(f"{path_of(file)} took {took[file]:.0f} s, over the {limit} s of R22")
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
        unevaluable("usage: v1-paper-release-tests-pass.py [--keep-cases FILE | --cases FILE --add FILE]")
    sys.exit(judge(run_suite(args[1] if args else None)))
