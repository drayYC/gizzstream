# Phase 6 code review findings: ui-menus (round 1)

Reviewer verdict: CHANGES-REQUESTED. Static review, nothing run.

- A. BLOCKER. `render.py:445-456` `_align_wait` uses `shared[ANGLE]` from the last drawn Spin frame and plans hand-over at `_last + frames + 1` as if no frame is skipped; with skipped Spin frames the record is off the built angle (0.349 rad = 2 steps) and `_OpeningRun` (`anim.py:577-585`) drops the pre-built Opening. Defeats R13 on slow tiers. Fix: extrapolate the index from `_frame_now(now)`, settle the angle at hand-over; renderer test with skipped Spin frames. [fixed: `_align_wait` plans from `_frame_now`; `_hand_over` settles ANGLE; test at 15/10 fps]
- B. SHOULD-FIX. `app.py` `_do_switch`: the restore after a failed switch is not guarded; a raise (or a raise from `old.player.close()`) means `switched` is never posted and the controller stays in `switching` with every control dead. Fix: guard the restore, post `switched` from a finally; test both rooms failing. [fixed: restore and closes guarded; `switched` posted from finally]
- C. SHOULD-FIX. `states.py:374-376` periodic save keeps ticking in `power`/`switching`; a save queued after `halt` writes track 0 paused over the good save. Fix: stop periodic saves once halt is emitted (power, artist switching); test. [fixed: no periodic save while `_player_stopping`]
- D. SHOULD-FIX. `menus.py` `band_label`, `states._artist_current`/`_artist_choose`: ALL BANDS is current whenever `len(chosen) != 1`, not only when `set(COLLECTIONS) == set(installed)` (R6, D-159); with a partial set ALL BANDS can never be chosen. Fix: compare sets; partial set has no current row. [fixed: `current_band` compares sets; partial set label "N bands"]
- E. NIT. `prebuild.py` `build`: key and bar set before `frames[i]`; a renderer read in between gets old bytes with a new key. Fix: frame first, key last. [fixed: bytes before key; a keyless text frame draws live]
- F. NIT. `prebuild.py` uses `display._turns`, `screens._progress`, `screens._unit`; `_splice` duplicates the inverse of `pack_panel`. Fix: public helpers. [rejected: left open; no behaviour change; the fix dispatch hit its turn cap]
## Round 2 (fixes only): no blockers, no should-fix
- N1. NIT. `prebuild.py:195-202` `frame()` reads bytes before the key; a microsecond window can still pair old bytes with a new key. Fix: read the key first. [rejected: left open; microsecond window; would need a code edit after the final review]
- N2. NIT. `menus.py:59` partial-set ARTIST value "N bands" is an implementer-chosen string (D-242). [rejected: stated in the final report as an effect]
- N3. NIT. No test pins that a speaker switch keeps the periodic save. [passed to Phase 9 (tests)]

## Round 1 process note
- Process: R13's "at push" wording vs D-224 (spec text correction in AMENDMENTS); spec section 1 "Modified" omits `test/test_updater.py` (covered by `release: test/`). [fixed: corrections recorded in AMENDMENTS]
