# PLAN: paper-release

What is built: `spec.md`. This file says in which order, by whom, and what each step leaves green.

## Gates and assumptions

- No code before the owner's recorded approval of `spec.md` (C2). The defaults of spec section 8 are built as written.
- After the approval the build runs to its end without questions. At a fork: the brief's table, then the spec. Only the brief's "Only these stop the build" stops it; then commit first
  and say in one paragraph what is missing.
- Branch `build/paper-release` from `main` (3b40aad). Python is `/Users/drayensor/.venvs/gizzstream/bin/python`. No network, no box, no ssh, no deploy, no push.
- One checkout: engineers one after another, test runs one at a time.

## Rules for every task (each engineer starts fresh: put these in the dispatch)

- Read the spec sections the task names, then the code.
- Files are changed with Edit and Write only: no script, `sed` or heredoc. Nothing changes under `ui/papermoon/`, `test/reference/`, `plans/paper-engine/`, `timemachine/bin/`, nor in
  `GD.py`, `updater.py`, `sonos.py`, the service files, and in `timemachine/wifi/` nothing but `web/layout.py`.
- `states.py`, `settings.py`, `anim.py` and `adapters.py` import nothing of `paper*`, `push` or `papermoon`. The text `papermoon` does not occur in `settings.py`.
- Tests run as a command of their own, in the foreground, under 9 minutes, with
  `HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 /Users/drayensor/.venvs/gizzstream/bin/python -m pytest <files> -q -p no:cacheprovider`.
- An older test that fails: see whether it fails at the merge base too. Only the tests of spec 4.8 may be edited, by the task that names them, and only the lines that became false. Note
  the old and the new claim in the commit message, for REPORT.md. Loosen no limit. A test outside that list that needs today's look or a clock gets it only in one of the four forms at the end of
  spec 4.8, noted in `AMENDMENTS.md`; V2 fails on any other form (an assignment to `.look`, a monkeypatch, a new helper).
- **Each task writes the tests of what it builds** in `test/test_paper_release.py`, named `test_r<n>_...` with the requirement number of the spec. After T8 every requirement R1 to R20 has at
  least one; V2 and V1 prove R21 and R22. The deep cases are left to the E tasks.
- No test is marked xfail or skip. New tests use the fake clock and jump it (`clock.advance`) instead of walking a flight; HOME in a folder of its own; no network. The new file takes at most 60 s
  in all: starts in a fresh interpreter are shared by a module fixture.
- Rigs are imported, not copied: `Box` (`test_paper_stage.py`), `slow_rig`, `TimedJack`, `GdJack` (`test_show_end.py`), `Stepped`, `MainRun`, `look_tool`, `ui_json`, `process_state`, `START_PROBE`
  (`test_paper_engine.py`). The guard `no_ui_thread_left` is brought along by name. Where the real loader runs, `push.freeze_memory` is patched.
- Comments of the code say what the code does; no plan, ruling, requirement or task number stands in them.
- Each task ends with one commit on the branch, without pushing. A task that must stop commits first.

**Core set** = `test/test_paper_release.py test/test_paper_engine.py test/test_ui_app.py test/test_ui_menus.py test/test_show_end.py test/test_ui_engine.py`.

## Tasks, implementation

All owners are `mason:engineer`. T1 to T8 in this order.

| # | Task | Files | Serves (test names begin with) | Pred. |
| --- | --- | --- | --- | --- |
| T1 | The trial: `paper.trial`, `_paper_starts`, `main` | `paper.py`, `app.py`, new test file | 4.3: `test_r6_`, `test_r7_`, `test_r8_` | none |
| T2 | Paper as the default of `load`; its older tests | `settings.py`, `test_paper_engine.py`, `test_ui_app.py`, `test_ui_menus.py` (rig) | 4.1: `test_r1_` to `test_r4_` | T1 |
| T3 | `ui_look.py`; its older tests | `tools/ui_look.py`, `test_paper_engine.py` | 4.2: `test_r5_` | T2 |
| T4 | 60 s, the Dial's return; the older tests with 20 s | `states.py`, `test_ui_app.py`, `test_show_end.py`, `test_paper_stage.py`, `test_paper_lists.py`, `test_this_day.py` | 4.4: `test_r9_`, `test_r10_` | T3 |
| T5 | "Still loading" | `paper.py` | 4.4: `test_r11_`, `test_r12_` | T4 |
| T6 | The place on the jack; fakes and the claims on the switch | `adapters.py`, `app.py`, `test_ui_menus.py`, `test_fix_pack.py`, rigs of 4.8 | 4.5: `test_r13_` to `test_r16_` | T5 |
| T7 | The phone page's colors | `wifi/web/layout.py`, `test_wifi_web.py` | 4.6: `test_r17_`, `test_r18_` | T6 |
| T8 | Docs, README, decisions, code map, change log | `docs/`, `README.md`, `agents/IMPLEMENTATION.md` | 4.7: `test_r19_`, `test_r20_` | T7 |

## Tasks, tests (after the review of the code)

In `test/test_paper_release.py`, one engineer after another. A test that fails on the code is a fault of the code: the same task fixes it.

| # | Task | Serves | Pred. |
| --- | --- | --- | --- |
| E1 | Looks and tool: every state of the file against `load`, `save`, the tool there and back, printed line; the old box file through `main` to the first Dial | R1 to R5 | review |
| E2 | The trial failing in each of the four ways, through to today's Dial on the panel, the menu, the healthy mark and the file; a second start; the cost | R6 to R8 | E1 |
| E3 | Slow shows: 14, 15, 16, 25, 59, 61 s for each kind of load in both looks; every control and both errors in a 30 s flight; covers over the label; the Dial during a load, both ends at 60 s, and the other ways of the table in 4.4 | R9 to R12 | E2 |
| E4 | The jack: 0, 3, 12 and 40 s, three tracks, each play state, both call sites, a stale length of the tape and of the track before, the refused seek, the frozen clock, the stop of the app | R13 to R16 | E3 |
| E5 | The page's pairs from the CSS, the docs; then the long commands below, once each; fix what fails; time of the new file | R17 to R20, R22 | E4 |
| V | The validator runs the pinned plan (V1, V2). The plan itself is written by the second architect dispatch, before the approval card | R21, R22 | E5 |
| Close | `plans/paper-release/REPORT.md`: the brief's list, items 1 to 6, in order | all | V |

**The long commands (E5).** Each its own foreground command. The brief has two; the first would come to about 507 s of its 540 s with the new file, so the long scene test runs apart, as in build 4.
Each begins with `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python;` and then:

1. `$P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py --ignore=test/test_paper_scenes_long.py`
2. `$P -m pytest test/test_paper_scenes_long.py -q -p no:cacheprovider`
3. `$P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

If the first passes 500 s, `--ignore=test/test_paper_release.py` is added to it and that file runs as a fourth command. The four together are all of `test/`.

## Acceptance and risk per task

Each task leaves the new file and the sets it names green.

- **T1.** Core set, `test/test_paper_stage.py`, `test/test_paper_lists.py`, `test/test_artists.py`. Before T2, so that paper is never the default without the trial. Accept: `push.prepare` runs once; the trial comes before `Display`.
  Risk: the list of `Job` makers in `test_paper_stage.py` is exact, so `trial` is none; a failed import in a test leaves modules in `sys.modules`: run import and font failures in a fresh
  interpreter, drawing and packing failures in process with `process_state`.
- **T2.** Core set, `test/test_fix_pack.py`, `test/test_paper_scenes.py`, and each file of `test/` that `grep` finds calling `settings.load` or `app.main`. Risk: a test that reads a file without `look` and expects
  today's look gets it in one of the forms of spec 4.8, noted in `AMENDMENTS.md` when the test is not listed there.
- **T3.** `test/test_paper_release.py test/test_paper_engine.py`. Accept: what the tool prints is what `load` gives, for every state.
- **T4.** Core set, `test/test_paper_stage.py`, `test/test_paper_lists.py`, `test/test_this_day.py`, `test/test_favorites.py`, `test/test_fix_pack.py`, and each file that `grep` finds using `NO_AUDIO`. Accept: `_cancel_load` is unchanged, and both ends at 60 s on the Dial (play pending, play failed before) are as in spec 4.4. Risk: the return of the Dial must stay as it is
  with a quiet load and without a load; an older test that waits 20 s in many steps gets slower: jump.
- **T5.** Core set, `test/test_paper_stage.py`, `test/test_paper_lists.py`. Accept: outside the band line, pixels equal the flight without the label. Risk: the picture before 15 s stays the reference's.
- **T6.** Core set, `test/test_fix_pack.py`, `test/test_favorites.py`. Accept: order of the two reads, checked by a fake that changes between them; the fake binds `GDPlayer`'s real `seek_to` (R13), and the R13 tests are seen to fail on
  the old `_restore` before it is changed; a stopped or ended show keeps its place. Risk: a fake that lacks
  `playlist-playing-pos` lets the wait run out: add it to the rig, not a rule to the product; `make_app` needs a `sleep` that moves the fake clock, or a test sleeps for real.
- **T7.** `test/test_paper_release.py` and every `test/test_wifi*.py`. Risk: a color written in upper case or a rule in another style than `STYLE`'s.
- **T8.** Core set, `test/test_paper_stage.py`, `test/test_paper_lists.py`, `test/test_paper_scenes.py`, and each file of `test/` that `grep` finds reading `docs/`, `README.md` or `agents/`. Risk: tests cut `UI.md` by heading; add the frame, move no section.

Riskiest are T6 (mpv is a fake here; H4 is its proof) and T1 (it stands between every box and its first picture).

## REPORT.md (items of the brief's list)

1. What a box shows for every possible `look`. 2. Step by step, what happens when paper cannot start. 3. What the trial costs on the Mac. 4. Five plain sentences for the owner of unit 2.
5. The commands for H1 to H4 and the way back. 6. Every older test that changed, with old and new claim, and every fork taken.

## Docs and git

- T8 brings the docs to what is built; later tasks correct them where a fix changes a sentence.
- No lesson is written to `agents/MEMORY.md` in this build: V2 allows only `agents/IMPLEMENTATION.md` there. Lessons go in REPORT.md.
- Commits on the branch without pushing. The owner merges with a merge commit. `stable` moves only after H1 to H4 are recorded and unit 1 has run on it for two days.

## Rollback

One box: `python tools/ui_look.py now`. All: revert the merge commit; a `"look": "now"` line left in a file does no harm there.
