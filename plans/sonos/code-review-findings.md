# Code review findings: sonos (Phase 6, round one)

Verdict: no blockers. The docs section was not in this review (waiting for D-63).

1. MAJOR, high. `sonos.py` `_apply`, `_verified`: Stop during a takeover sets must-reload; when the room comes back to this show and polls report it playing, nothing clears the mark, so Pause, Stop, skip and seek send nothing while the room plays. R16, R24, R26. [fixed]
2. MINOR, high. `sonos.py` `_named_rooms`, `find_rooms`, `choose_player`: log lines carry the error's own text, which can hold an address. R21. [fixed]
3. MINOR, medium. `sonos.py` `_stop`: when the stop cannot be sent, the player is not armed at 0, so the next Play resumes instead of starting track 1. R16. [fixed]
4. MINOR, medium. `test_sonos.py`: not proved by a test: the sequence in finding 1, the not-found text and its 4 s, the menu pausing a playing room (R31); weak tests for close, play without waiting, and next keeping a pause. [fixed]

Round two (the fixes and the docs section): PASS. All four fixes confirmed, no new findings.

# Test review findings (Phase 10, round one)

Verdict: one MAJOR, five MINOR, no blockers. The reviewer did not read lines 700-930 of `test_sonos.py`; the orchestrator read them and found them sound.

1. MAJOR, high. `test_sonos.py` `test_follow_player__observer_sends_nothing_to_the_room` cannot fail: its fake records nothing and no show is loaded. R27. [fixed: new test in `test_sonos_extra.py`; the old one stays]
2. MINOR, medium. `test_sonos_buttons.py`: the held-button test does not show the handler reached its held check. R18. [fixed]
3. MINOR, medium. `sonos.py` `_settle`: the command-counter check may not be proved by a test. R25. [rejected: without the check, `test_poll__held_open_while_a_command_runs_never_delays_it_and_is_thrown_away` fails]
4. MINOR, medium. No test has a second command wait for the first. R22. [fixed]
5. MINOR, medium. `test_volume__a_start_that_did_not_find_its_room_keeps_the_jacks_number` does not go through a not-found start. R28. [fixed: new test in `test_sonos_extra.py`]
6. MINOR, medium. The fake speaker's `seek` does not check the position's format. R19.

Round two (changed tests only): PASS. The reviewer, reading only, disputed the rejection of finding 3. The orchestrator ran it: with the check removed in a temporary copy the named test fails (`[2] == []`), and with it in place the test passes. `_settle` compares with the time remembered when the poll began, not the latest one. The rejection stands.
