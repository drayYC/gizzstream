# Plan: paper-engine

Companion of `plans/paper-engine/spec.md`: the spec says what, this file says in which order, by whom and how it is checked.
Decisions are in `plans/paper-engine/AMENDMENTS.md`.

## Gates and assumptions

- No code before the owner's recorded approval of the spec (C2). Route-backs B1 and B2 are built at their defaults unless
  the owner changes them on the approval card.
- Branch `build/paper-engine` from `main` at 23cd9d8. Python is `~/.venvs/gizzstream/bin/python`. No network, no hardware.
- One checkout: test runs go one at a time. "Focused run" means `test/test_paper_engine.py` and the files the task names.
  Each task ends with one. The full suite runs once, in T10.
- The design folder is read, never edited. A denied call is reported, not routed around.

## Tasks

All owners are `mason:engineer` but where said. Every task writes its own tests in `test/test_paper_engine.py`, first.

| # | Task | Files | Serves | Pred. |
| --- | --- | --- | --- | --- |
| T1 | Commit the design folder as delivered. Freeze `render.py` of 23cd9d8 as a fixture; the test file, its harness, and the tour comparison, seen to pass before `render.py` changes and to fail on a planted change of one byte | `plans/paper-engine/design/`, `test/fixtures/paper_engine/`, `test/test_paper_engine.py` | R2 | none |
| T2 | Drawing code, fonts, licenses, `setup.py`, the `core.FONTS` line | `timemachine/ui/papermoon/`, `timemachine/fonts/`, `setup.py` | R20, R21 | T1 |
| T3 | Tools with their forced edits; reference pictures; the allowed names in the old test | `tools/papermoon/`, `test/reference/papermoon/`, `test/test_artists_fixes.py` | R22, R23, R26 | T2 |
| T4 | Settings: `look`, `paper_fps`, `gel`, `save`. Then `ui_look.py` | `timemachine/ui/settings.py`, `tools/ui_look.py` | R17, R18 (check), R24 | T1 |
| T5 | `Frame.packed` in today's renderer: exact push, hold bar, release, resend, crossfade | `timemachine/ui/anim.py`, `timemachine/ui/render.py` | R14 (today's half) | T1 |
| T6 | The seams of spec 4.4 and amendment 16 with today's values; `_Tiers` for any number of steps | `timemachine/ui/render.py` | R2, R15 (tiers) | T5 |
| T7 | `Pusher`: place, wait, light, resend, results, errors, finish; tested alone, stepped and threaded | `timemachine/ui/push.py` | R4, R5, R7, R8, R9, R13 | T6 |
| T8 | `PaperRenderer` and its canvas: every case of the spec, stepped first, then with real threads | `timemachine/ui/push.py`, `timemachine/ui/display.py` (docstring) | R3 to R16 | T7 |
| T9 | Wiring: `main`, `_load`, `prepare`, `freeze_memory`, `ui_demo.py --look` | `timemachine/ui/app.py`, `timemachine/ui/push.py`, `timemachine/ui/__init__.py`, `tools/ui_demo.py` | R1, R18 (set_own), R19, R25 | T2, T4, T8 |
| T10 | Docs and change log (GZ-D-047 to GZ-D-051). Then the full suite once (`mason:executor`), the diff against the release list and spec section 7, the time and size of R28 | `docs/`, `agents/IMPLEMENTATION.md`, `test/test_paper_engine.py` | R26, R27, R28 | T3, T9 |
| V | Validation plan and pin (second architect dispatch, before the approval card), then the validator's run after T10 | `plans/paper-engine/validation/` | Brief, Validation | spec review |
| Close | `REPORT.md` answers the brief's list 1 to 6 in order | `plans/paper-engine/REPORT.md` | all | review |

**Order.** T1 to T10 as numbered, one after another. T2 and T3, T4, and T5 to T8 touch disjoint source files, but share
`test/test_paper_engine.py` and the one checkout, so running them at the same time saves nothing unless each gets its own
worktree and the test file is merged afterwards. The default is one at a time.

## Acceptance and risk per task

- **T1.** Accept: over 400 calls in both rotations, equal. A trial on 2026-12-23 gave 420 calls, the same in 4 runs, about
  2 s a run. Risk: frames built ahead must be done before the tour starts, or the run is not the same twice.
- **T2.** Accept: `diff -r` against the design shows one changed line. Risk: a formatter on save; use none.
- **T3.** Accept: 123 compared, 0 differ; the 5 files of `data/` equal the design's. Risk: `render.py` sets `HOME` at import and `soak.py` changes numpy's error
  settings, so tests run the tools only in subprocesses.
- **T4.** Accept: old settings tests pass unchanged, among them the one that counts log records. Risk: `save` on a broken
  file; the set-aside stays first.
- **T5, T6.** Accept: the tour comparison and `test/test_ui_render.py` pass unchanged after each step. Risk: `_start_fade`
  rebuilds the `Frame` and would drop `packed`.
- **T7.** Accept: each threaded test holds the panel with an event, never with a sleep, and lets it go in a `finally`.
  Risk: a test that leaves `ui-push` alive; a fixture checks for threads named `ui-` after each test.
- **T8.** Accept: the equality tests of R3 for all frame kinds. A trial of the canvas idea on the tour gave today's picture at
  the end of 27 of 29 beats; the other two are a running scene, and the trial stepped the clock differently. The tests must use the same
  frame times for both. Risk: the canvas must replace its array, never change it, because `ui-push` still reads the last.
  R16 waits without timers, as the spec says. A trial on 2026-12-23 with today's `Renderer` and a small second thread gave 30.0
  a second (28.8 with every core busy); today's one thread gave 17.4 and 15.0.
- **T9.** Accept: the old tests that replace `Renderer` with a stand-in pass unchanged. Risk: `gc.freeze` or the switch
  interval leaking into the test process.
- **T10.** Accept: full suite green. Risk: `docs/UI.md` must keep exactly one python block.

## Docs and git

Commits per task on the branch, by the orchestrator. Merge with a merge commit after H1 to H3, as the brief says.

## Rollback

`python tools/ui_look.py now` puts a box back on today's one thread without a new version. The whole build is reverted by
reverting its merge commit; `ui.json` keys it leaves behind are unknown to older code and ignored.
