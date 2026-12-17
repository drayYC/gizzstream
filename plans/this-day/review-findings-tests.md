# Review findings: this-day (Phase 10, tests)

Verdict: PASS (no blocker; 3 major, 5 minor). Static review; suite not re-run by the reviewer.

1. MAJOR, medium. `test/test_this_day.py:1083-1086` `TestAppVolume.test_the_set_lands_while_ui_player_is_blocked_in_a_play`: asserts `_volume_done == 55` right after `volume_set.wait`, racing ui-menu's next statement (`app.py:874-877`). Fix: wait for `_volume_done` with a bound, or drop that assertion (pinned elsewhere). [fixed]
2. MAJOR, high. Controller `_level_rows("thisday")` and `on_facts` lack behavioural tests: rows (`<year> <name>`, venue or `...`, BACK last) never read; venue appearing after facts never checked; Select on BACK untested; "lookup once per date" checked only by set containment. Fix: assert rows before/after facts, the posted rows after `on_facts`, a BACK select to `menu`. [fixed]
3. MAJOR, medium. TOUR_QUIET and R10 gates largely unpinned: `tapes`, `notice`, `sleep`, `artist`, `speaker`, `confirm`, `info` quiet starts untested; `_dial_home` has no `tapes` case; `update` missing from never-states; `_player_stopping()` never forced; tape-list pick touring by its artist untested. Fix: parametrise those. [fixed]
4. MINOR, medium. R6 `TestAppTour` (`:1063-1071`): only the queued `("tour", True)` checked; no state, S10 value, second toggle or not-muted check. Fix: controller-level toggle test. [fixed]
5. MINOR, medium. R11 `TestVolumeLevel`: no music-key test on `volume`; turns only on `month`; single -5 detent not tested. Fix: parametrise. [fixed]
6. MINOR, medium. R9/R18 give-up variants: in-flight `stop` asserted only for `on_player_error`; timeout/no_wifi and done cases unpinned; `in` check does not exclude extra `stop`; Dial give-up untested; Stop-on-Playing does not assert a late `playing` is dropped. Fix: exact `==` lists; Dial give-up test. [fixed]
7. MINOR, medium. R5: a two-band THIS DAY row's `shownum` never emitted at the controller. Fix: select the second row of a two-band date, assert `("play", iso, 1)`. [fixed]
8. MINOR, low-medium. `test_the_count_is_made_once_per_day_and_snapshot` (`:514`) calls `_today_count` directly; repeated S10 draws calling `shows_on` once not exercised. Fix: counting wrapper, several turns, one call. [fixed]
Lint: `queue` and `time` imported at `:954-955` look unused. [fixed]

Checked, no finding: Phase 6 gaps 1-2 covered; R18 Stop and same-key Select; R9 NO_AUDIO; R13 `save_volume` branches and lock test; R14 Sonos fakes faithful; R12 threading otherwise sound; fakes and isolation; old tests not weakened; R1, R7, R6 settings, `thisday_rows`, S23 clamp.

## Re-review (fix round, test/test_this_day.py whole)
PASS: findings 1-8 and the lint note resolved; removed test's coverage present in the `inflight=True` cases; no real-time sleeps; bounded waits only.
1. MINOR, medium. `test/test_this_day.py:665-666` two blank lines inside `TestThisDayLevel` (pycodestyle E303). [open: style only; an edit would re-enter review]
Note: `TestStateLock.test_two_threads_never_lose_a_key` (50 writes, `join(10)`) is a theoretical slow-test risk only.
