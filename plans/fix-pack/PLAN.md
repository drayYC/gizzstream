# Plan: fix-pack

Spec: `plans/fix-pack/spec.md` (R1-R12, delta 3.1-3.10, D-635..D-637). Memo: `MEMO.md`. Amendments: `AMENDMENTS.md`.
This plan says only order, files and ownership; every behaviour is in the spec.

## Assumptions

- The spec is approved (C2) before T1 starts; the approval covers `timemachine/ui/`, `timemachine/sonos.py`,
  `docs/`, `agents/IMPLEMENTATION.md`, `test/`.
- One shared checkout: test runs go one at a time (`pytest` of the files named, not the full suite, until T10).
- `test/test_fix_pack.py` is shared by T1-T8, and `states.py`/`app.py` by T4-T7, so all tasks run serially in
  the order below. Each task adds its own `test_r<n>_` section to `test/test_fix_pack.py`.
- Every task runs its new tests against the unchanged code first where the requirement is a bug (R1, R2, R3, R7,
  R8, R9), records which fail, then fixes.

## Tasks

| # | Task | Files | Serves | Predecessors | Owner |
| --- | --- | --- | --- | --- | --- |
| T1 | Jack jump in `PlayerAdapter.jump_to` | `timemachine/ui/adapters.py`, `test/test_fix_pack.py` (new: R1) | 3.1, R1 | approval | mason:engineer |
| T2 | Wallpaper dots through the wrap loop; `test_r1` design shim | `timemachine/ui/scenes.py`, `test/test_viz_scenes.py`, `test/test_fix_pack.py` (R7) | 3.6, R7 | T1 | mason:engineer |
| T3 | Sonos hold FFwd: reproduce, then `_fseek` 2 s rule and outcome logs | `timemachine/sonos.py`, `test/test_ui_app.py` (:1881, :1891), `test/test_fix_pack.py` (R9) | 3.7, R9 | T2 | mason:engineer |
| T4 | Sonos titles from the player: `_do_play`, `_do_switch`, `on_switched` | `timemachine/ui/app.py`, `timemachine/ui/states.py`, `test/test_fix_pack.py` (R8) | 3.2, 3.3, R8 | T3 | mason:engineer |
| T5 | Startup hold and late-facts redraw | `timemachine/ui/states.py`, `timemachine/ui/app.py`, `test/test_ui_app.py` (:622), `test/test_best_tape_app.py` (:457), `test/test_fix_pack.py` (R2, R3) | 3.2, 3.3, R2, R3 | T4 | mason:engineer |
| T6 | Combined footer and `N BANDS`: `Snapshot` fields, `ShowView.bands`, `screens.dial`, `_post_dial` | `timemachine/ui/adapters.py`, `screens.py`, `states.py`, (`anim.py` only if needed), `test/test_fix_pack.py` (R4, R5) | 3.1, 3.2, 3.4, 3.5, R4, R5 | T5 | mason:engineer |
| T7 | S24 band pick state | `timemachine/ui/states.py`, `test/test_fix_pack.py` (R6) | 3.2, R6 | T6 | mason:engineer |
| T8 | References S04g, S04h, S24a; screen count 68 (test_ui_screens.py :543-545, :1911, :1915, :1922); docstrings | `test/ui_samples.py`, `test/reference/ui/screens/` (3 new PNGs), `test/test_ui_screens.py`, `timemachine/ui/screens.py` (docstrings), `test/test_fix_pack.py` (R10) | 3.4, 3.8, R10 | T7 | mason:engineer (on the Mac, raqm) |
| T9 | Docs and change log | `docs/ARCHITECTURE.md`, `docs/UI.md`, `docs/CODEMAP.md`, `agents/IMPLEMENTATION.md` | 3.9, R11 | T8 | mason:engineer |
| T10 | Full suite once; git checkpoint on `build/fix-pack` (no push) | none new | R12 | T9 | mason:executor, then orchestrator |
| Close | `REPORT.md` answers the Brief's list 1-8 (cause(s) from T3, strip numbers from T2, two-band dates, H4 command) | `plans/fix-pack/REPORT.md` | all | V1 | orchestrator |

## Acceptance and risk per task

- **T1.** Acceptance: R1 tests pass; the different-track test failed before the change (record the `moves` and
  `sleeps` seen on `main`). `test_ui_app.py` r9 GD jump tests unchanged. Risk: `FakeJack` lacks `jump_to`;
  the Sonos branch must still delegate.
- **T2.** Acceptance: R7 tests pass; `test_viz_scenes.py` passes in full with `test_r1` still `np.array_equal`;
  record `test_r2` strip means and the `SHEET_LIMIT` sheet means before and after. Risk: the shim leaking past
  the test or touching the r2 strip renders (`ref` is module-scoped: the shim replaces `ref.v2._Wallpaper.setup`
  with function-scoped `monkeypatch` only, and a test checks the original is back). If any strip or sheet test cannot pass at its
  limit: stop and report (ruling 5).
- **T3.** Acceptance: the ruling-7 reproduction tests run first on unchanged `sonos.py` (report which fail and
  the cause found); then R9 passes; all `_step`/`_jump`/window tests in `test_sonos.py`, `test_ui_app.py`,
  `test_ui_menus.py` pass unchanged except the two named. Risk: changing `_sent_at` or `_open_window` would break the 4 s skip rule
  (the lagging state keys on `_sent_at` instead); a `track=` seek on every lagging step restarting the track;
  log volume.
- **T4.** Acceptance: R8 passes; `test_ui_menus.py` speaker-switch tests and `test_sonos.py` pass. Risk: fakes
  without `.tape` (fallback to archive titles); the controller's track index after a switch; titles skipped by
  the `on_switched` early return (applied before it).
- **T5.** Acceptance: R2, R3 pass; every rig with `facts_known=None` still opens the Dial at once; the two real-App
  tests adapted (seed `_facts` or advance the clock), the choice reported. Risk: no facts ask queued while held.
- **T6.** Acceptance: R4, R5 pass; `test_ui_screens.py` and `python tools/render_screens.py` show S04b-S04f and S15
  unchanged. Risk: `Snapshot` positional construction in tests (new field last, defaulted).
- **T7.** Acceptance: R6 passes (including `_dial_home` in `bandpick` and `on_snapshot` in `bandpick`); tape list
  S08, Day press, THIS DAY tests unchanged. Risk: a quiet tour load moving the Dial left under S24.
- **T8.** Acceptance: R10; `git diff --stat test/reference/` lists only the three new PNGs; the render tool
  reports all samples within limits. Risk: raqm missing (stop and report; do not write references without it).
- **T9.** Acceptance: R11 items in 3.9 present; counts recounted from the tree. Risk: docs claiming behaviour
  the code lacks.
- **T10.** Acceptance: full suite green once, in the foreground with the longest timeout; one commit on
  `build/fix-pack`. Risk: suite time (~200 s+).

## HITL

Memo answered. Gates left: spec approval (before T1), Phase 8 (after T10). H1-H6 (brief) are owner steps on
unit 1 on the build branch before merge.
