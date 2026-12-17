# Code review findings: best-tape (Phase 6)

Reviewer: mason:reviewer, static read of plans/best-tape/code-diff-w.patch, showdata.py, test_best_tape.py, Archivary/app/sonos changes. Evidence from the orchestrator: full offline suite 3342 passed.
Verdict: PASS (no blockers; 2 MINOR, 1 NIT).

## Findings

1. MINOR · high · `timemachine/Archivary.py` (`_swap_and_reload` undo, `recover_id_dir`). Double fault: the reload fails, then the undo's `os.rename(id_dir, failed)` fails (or the process dies first). The marked new folder stays with `.old` beside it; the next boot's `recover_id_dir` drops `.old`, so a folder that failed reload stays. Clearing the marker first fixes only half (an unmarked folder + `.old` is then left alone forever, and the skip rule stops refreshes). Reviewer ruling: accept as a documented residual (two independent faults; old files kept until `.old` is dropped); add a line to the ARCHITECTURE Traps; if fixing, do both halves and change `test_recover__old_beside_an_unmarked_folder_is_left_alone`. [rejected: accepted residual (two independent faults, the full fix changes pinned recovery behaviour); Traps line added in Phase 9]
2. MINOR · medium · `timemachine/Archivary.py` (`Archivary._swap_and_reload`). Reload and re-rank run under `archive_lock`; a Play during a swap waits for the reload (seconds on a Pi). Spec-accepted; no deadlock (no nested acquisition, `finally` releases). Recommendation: say so in the ARCHITECTURE Traps; no code change. [fixed: Traps line, Phase 9]
3. NIT · medium · `timemachine/Archivary.py` (`download_ids`). Yearly collection names `("etree", "georgeblood")` duplicated from `load_current_tapes` / `get_all_tapes`; one module constant. Optional. [fixed: Phase 9]

## Checked and found correct
Rank contract (prior 3.5, RANK_DIGITS, override bar, ties, unplayable last, order-independence); classify order incl. `sbd` substring; stars rounding/clamp; swap/unswap/recover crash safety per rename; one lock shared with the updater, ready() re-checked under the lock, released in `finally`, no state mutated before reload succeeds; `_first_player` stop-aware wait, jack once, exception = miss; `ui-refresh` daemon joined in `stop()`; classic path unaffected; Sonos DIDL and plain-URI titles via `clean_track`; FLAC chip; test_best_tape has no sleeps/network, meaningful asserts on real fixtures (Dan matrix wins 1977-05-08 per A1); no Relisten, no plan references; scope inside release paths.

## Unverified (handed on)
CODEMAP counts vs `git ls-files` (stale before this build; noted in T5); README needs no line (it does not describe the pick: T5 checked); tools/render_screens.py unchanged (T3: no change needed); ARCHITECTURE Traps/Threads text vs new behaviour; plain diff for whitespace (full suite passes).
