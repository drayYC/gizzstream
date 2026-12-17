# Test review findings: best-tape (Phase 10)

Reviewer: mason:reviewer, static read of test_showdata.py, test_best_tape.py, test_best_tape_app.py and the changed test hunks. Evidence: full suite 3343 passed; V1 PASS (run 20261217T021042Z-run-fb67c8).
Verdict: PASS (no blockers; 1 MAJOR, 4 MINOR, smaller points).

## Findings

1. MAJOR · high · `test/test_best_tape.py:321-325` `test_refresh__a_leftover_refresh_folder_is_cleared_first` is vacuous: its download is incomplete (no `ids_1980.json`), so `refresh_id_dir` fails and removes `.refresh` anyway; the assertion holds with the "clear leftover first" step deleted. Fix: a complete download that succeeds, then assert the stale file is not in the kept `.refresh`, or record that the folder was empty when `download` ran. [fixed: complete download; asserts stale file absent from kept .refresh; proven to fail with the clear step removed]
2. MINOR · medium · `test/test_best_tape.py:304,316-318` the "97/98 of 100" count cases really test 98/101 and 99/101; the exact `MIN_KEEP` boundary (98 of 100) is never hit, so `>=` vs `>` would slip. Fix: old folder 100 records total; new 98 passes, 97 fails. [fixed: own 100-tape old folder; 98 passes, 97 fails]
3. MINOR · medium · `test/test_best_tape_app.py:88-102` "no search before the network is up" checks `find.calls == []` only at the first wait. Fix: `WaitLog` answers False for the first N waits; assert no `find` calls after N polls; then set the event. [fixed: WaitLog misses=3, no find calls after 3 polls]
4. MINOR · medium · `test/test_showdata.py:561-566` adversarial time bound is a single wall-clock run against 1.0 s (flaky under load); take best of 3. Also `test/test_best_tape_app.py:116` `9.0 < w` lower bound can fail on a stall; use `0 < w <= PLAYER_TRY_SECONDS`. [fixed: best of 3; 0 < w <= PLAYER_TRY_SECONDS]
5. MINOR · medium · `test/test_sonos.py:1239`, `test/test_sonos_length.py:68` now pin literal `Track 1..3`; pass-through intent kept elsewhere (`test_ui_polish` `with_songs`, `test_best_tape_app`). Optional: real song titles in the `test_sonos.py:1239` fixture. [fixed: real song titles in test_load_queues_one_url_per_track]

## Smaller points
- `test/test_showdata.py:52` stale comment (says 4-tuple rows; they are 3-tuples). [fixed]
- `test/test_best_tape_app.py:596-597` `test_the_builder_fake_is_unused_here` exists only to use the `NoBuilder` import; drop both. [fixed]
- `test/test_showdata.py:273-280` repeats the winner check on synthetic data (adds little). [rejected: below the bar; left as is]
- `test/test_showdata.py:494-495` reaches into private `sd._BARE_CODE`. [rejected: below the bar; left as is]
- `test/test_best_tape.py:210-213` could also assert `place` is unused when set data wins. [rejected: below the bar; left as is]
- `test/test_ui_screens.py` first-source-token row changed to MATRIX per the spec; the new row id says so. [rejected: below the bar; left as is]

## Re-review

Fix diff `plans/best-tape/test-fix-diff.patch`, one pass, static. Verdict: PASS, no findings above the bar.
- Finding 1 resolved: with the clear step removed, `makedirs` raises `FileExistsError`, `refresh_id_dir` returns False and the test fails; the end assertions also fail if the stale file survives.
- Finding 2 exact: old 100 tapes; 98 passes, 97 fails; a `<=` slip fails the 98 case.
- Finding 3 resolved; residual below the bar: `polled` is set inside the third miss, so a search only after the third miss could run after the assertion (can miss a bug, never flakes on correct code).
- Findings 4, 5 and the smaller points resolved. No new sleeps, network, unjoined threads, plan references or "Relisten".
