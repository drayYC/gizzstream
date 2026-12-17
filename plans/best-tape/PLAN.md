# PLAN: best-tape

Spec: `plans/best-tape/spec.md` (owns WHAT; requirements R1-R16). This file owns HOW and order only.
Size: Standard. Gates: spec approval (C2), Phase 8 owner checks (H1-H5 in the brief). No memo.

## Tasks

| Id | Title | Files (exclusive) | Pred. | Acceptance | Risk |
|---|---|---|---|---|---|
| T1 | `showdata` module and its tests; fetch title fixture | `timemachine/showdata.py`, `test/test_showdata.py`, `test/fixtures/best_tape/titles.json` | spec approved | R1, R2, R3, R6 (pure part), R9 (showdata part) pass offline; ≥ 20 pinned title pairs; no import outside the 4 stdlib modules | Med: regex catastrophic backtracking (time-bound tests); `Audacity`/position-word false matches |
| T2 | `Archivary.py`: fields, facts, ranking, venue line, refresh (pre-swap checks, swap gate, rollback); fetch the Gizz table and 1977-05-08 record fixtures | `timemachine/Archivary.py`, `test/test_best_tape.py`, `test/fixtures/best_tape/gizz-table.json`, `test/fixtures/best_tape/gd1977-05-08.json` | T1 | R4, R5, R6 (tape part), R7 pass; expected winners first on the real records (else stop and route back, no fudge term); refresh never alters old files on failure, before or after the swap (byte compare) | High: `get_all_tapes` recursion drops kwargs; swap under lock must not race the updater; rollback after a failed reload; classic path shares this code |
| T3 | Gizz UI text/screens/states/prebuild, S08b/S08c/S08d references, pinned-test updates, import bounds | `timemachine/ui/text.py`, `timemachine/ui/screens.py`, `timemachine/ui/states.py`, `timemachine/ui/prebuild.py`, `test/ui_samples.py`, `tools/render_screens.py`, `test/test_ui_screens.py`, `test/reference/ui/screens/*.png` | T1 | R9 (screens table), R11 (screens part), R12 (`_tags`, `text_key`), R14 (text allowlist); 61 names / 67 lines; the 3 names in the `tape_list` docstring; only S08b/c/d added, any re-rendered reference listed in the report | Med: reference PNG drift needs raqm build (render on the Mac, as before) |
| T4 | App wiring: player wait/tries, refresh thread and swap gate (`_swap_ready`/`_swap_wait`), rows, chips; adapters; Sonos DIDL titles | `timemachine/ui/app.py`, `timemachine/ui/adapters.py`, `timemachine/sonos.py`, `test/test_best_tape_app.py`, `test/test_ui_app.py`, `test/test_sonos.py` (only if a pinned DIDL title breaks) | T2, T3 | R8, R10, R11 (app part), R12 (app part), R13, R14 (app bound); existing `test_ui_app` tests pass unchanged except the import-bound table | High: threads (`_net`, `_stop`, `ui-refresh`) deadlock or leak; tests must use events, not sleeps |
| T5 | Docs | `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `README.md` (only if it describes the pick), `agents/IMPLEMENTATION.md` | T4 | R16: each Modified doc item present; GZ-D-027 added after GZ-D-026; no "Relisten" in the diff of the release paths (R16 command) | Low |
| T6 | Full offline suite + scope check (executor) | none (reads only) | T5 | R15: `pytest -p no_network` all pass with JUnit XML; `test_best_tape*` and `test_showdata` ran; `git diff --name-only` inside the `release:` list; R16's grep (release paths only, not `plans/`) gives 0 | Low |

Waves (no shared files inside a wave): W1 T1 -> W2 T2 ∥ T3 -> W3 T4 -> W4 T5 -> W5 T6.

## Phase steps
1. Phase 3: reviewer reads spec + PLAN. Then the second architect dispatch writes `plans/best-tape/validation/`
   and the `validationSha256:` pin (spec unchanged otherwise).
2. C2 approval by the owner. Phase 4: build branch `build/best-tape` from main.
3. Phase 5: engineers per wave above; each engineer runs only its own tests, one run at a time in the checkout;
   T2 and T3 in W2 run their tests one after the other (shared checkout).
4. Phase 6 review; Phase 7 validator runs the pinned plan; Phase 8 owner checks H1-H5 on the box and Sonos.
5. Phase 9 fixes (engineer) only for findings; Phase 10/11 re-review/re-validate; Close.

## Assumptions
- A1. The three fixture files (`titles.json` by T1; `gizz-table.json`, `gd1977-05-08.json` by T2) are fetched
  once on the Mac with a throwaway scrape API command (no script committed), keeping only the spec's fields;
  tests never reach the network (`-p no_network`).
- A2. The real records of every expected-winner date (the five Gizz dates and 1977-05-08) rank the expected
  winner first under the spec's rules (fixed prior 3.5; 2016-05-23 is decided by rating, ccm4 ≈ 3.83 vs 3.5,
  and 2024-09-01 accepts either of two tied tier-3 tapes). If any date does not, T2 stops and routes back
  (no tuning term, no edited record).
- A3. Reference PNGs render on the Mac with raqm as in earlier builds; the Pi is not needed for them.
- A4. `cloud_server/app.py` keeps working through `compute_score` (number only; not tested here, unchanged file).
- A5. Old `<Collection>_ids` folders on boxes have no marker; the first gizz boot after the update refreshes
  them in the background, and classic boxes keep old files until a gizz boot (RB2).
