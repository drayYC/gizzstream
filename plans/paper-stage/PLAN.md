# Plan: paper-stage

Companion of `plans/paper-stage/spec.md`: the spec says what, this file says in which order and how it is checked.
Decisions are in `plans/paper-stage/AMENDMENTS.md`.

## Gates and assumptions

- No code before the owner's recorded approval of the spec (C2). The defaults B1 to B12 are built as written unless the owner
  changes one on the approval card.
- The build runs overnight with nobody to answer. At a fork: the table "At a fork, don't ask" in the brief, then the spec. Only the
  brief's list "Only these stop the build" stops it: commit first, then one paragraph on what is missing.
- Branch `build/paper-stage` from `main`. Python is `/Users/drayensor/.venvs/gizzstream/bin/python`. No network, no box, no ssh, no push.
- One checkout: engineers work one after another, and test runs go one at a time.

## Rules for every task (each engineer starts fresh: put these in the dispatch)

- Read the spec sections the task names, then the code. `plans/paper-engine/design/tools/hands.py` shows how each move should look;
  the rules of what a control does are those of `states.py`.
- Files are changed with Edit and Write only. Nothing under `ui/papermoon/`, `tools/papermoon/`, `test/reference/`, `plans/paper-engine/` changes.
- Tests run as a command of their own, in the foreground, under 9 minutes, with
  `HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 /Users/drayensor/.venvs/gizzstream/bin/python -m pytest <files> -q -p no:cacheprovider`.
- "Older tests" below means the files named; none of them is edited. If one fails, look whether it fails at the merge base too.
- Each implementation task checks itself with a small script in the scratch directory (not in the repo) and says in its report what it
  saw. It may add tests to `test/test_paper_stage.py` for what it built; the test tasks complete the file.
- Each task ends with one commit on the branch, without pushing. A task that must stop commits first.

## Tasks, implementation

All owners are `mason:engineer`. T1 to T9 in this order.

| # | Task | Files | Serves | Pred. |
| --- | --- | --- | --- | --- |
| T1 | The facts: `ShowView.kind`, `.saved`; `Tape` the same; filled in `_load_show` and `_view`; `on_switched(saved=)`; `Static.about` and the save notice | `screens.py`, `states.py`, `app.py`, `anim.py` | R18, part of R19, R1 | none |
| T2 | The hold bar's seam in the renderer, with today's path as it was; tried with a stand-in request | `render.py` (`push.py` only if needed) | R21 | none |
| T3 | `Front`, `Message`, `Screen`, the empty `Scene` (queue, drop mark, wake, failure, `take`), `Job`, the minute line (4.10); the choice in `App.__init__`; no `_warm`. Until T4 to T8 are in, a part that is missing raises `NotImplementedError` | `paper.py`, `app.py` | R1 to R4, R23, R25, R30, part of R22 | T1, T2 |
| T4 | The Dial | `paper.py` | R5 to R10 | T3 |
| T5 | Playing: states, clocks, still, stage, new stage; `Screen.hold_bar` | `paper.py` | R15 to R17, R21 | T4 |
| T6 | Flight and landing, with the stage job and the hand-over to Playing | `paper.py` | R11 to R14 | T5 |
| T7 | Saving, on Playing and on the Dial, with the postmark job | `paper.py` | R19 | T5 |
| T8 | The rose: jobs for the Dial and the rose, opening, closing, names, guard | `paper.py` | R20, R22 | T6, T7 |
| T9 | Docs (R27), change log, decision GZ-D-057 (`Front` and the message queue). Mac timings for item 4 of the brief's list | `docs/`, `agents/IMPLEMENTATION.md` | R24, R27 | T8 |

## Tasks, tests (after the review of the code)

All in `test/test_paper_stage.py`, each test named `test_r<n>_...`, one engineer after another.

| # | Task | Serves | Pred. |
| --- | --- | --- | --- |
| E1 | The rig: the Controller or App of `test_ui_app.make_app`, `Front`, `Stepped(push.PaperRenderer, 90)`, a Builder the test steps by hand, helpers for "picture on the panel" and "equals reference". R1 to R4, R23, R25 | those | T9 |
| E2 | Dial and flight: R5 to R14 | those | E1 |
| E3 | Playing, facts, saving, hold bar: R15 to R19, R21 | those | E1 |
| E4 | The rose, made ahead, memory, docs, the minute line: R20, R22, R26, R27, R30 | those | E1 |
| E5 | The two long commands of the brief, once each (below); fix what fails | all | E2, E3, E4 |
| V | The validator runs the pinned plan (V1, V2). The plan itself is written by the second architect dispatch, before the approval card | Brief, Validation | E5 |
| Close | `plans/paper-stage/REPORT.md`: the brief's list, items 1 to 8, in order | all | V |

## Acceptance and risk per task

- **T1.** Accept: `test_ui_app.py`, `test_ui_input.py`, `test_ui_menus.py`, `test_ui_screens.py` and `test_fix_pack.py` pass. Risk: `fav` must stay the last field of
  `ShowView`; the "switched" message keeps its six parts; `.set_date` is counted per function in `states.py`.
- **T2.** Accept: `test_ui_render.py` and `test_paper_engine.py` pass, above all `test_r2_...` and `test_r14_...`. Risk: `test_paper_engine.py`
  expects 17 rows over its own packed frames on `PaperRenderer`, so 24 rows come only from a request that has `hold_bar`. That request gets `(blend, text, frac)` and gives the whole
  picture: `_over` must not run on it, or the 17-row bar is laid over it.
- **T3.** Accept: 30 messages in one round are applied in order; a drop mark between two Dials gives a new Dialer, also after 10,000 posts asleep (the mark stays
  first); an `after` Screen with nothing on draws Playing from the last show's view (T5 completes it); the minute line has the form of 4.10; a subprocess in today's look has no
  `paper`, `push` or `papermoon` loaded. A trial of this form on `PaperRenderer` on 2026-12-23 gave 30 turns for 30 posts in one round, one landing for Landing and Spin
  in one round, and no picture after a pause had settled. Risk: append before `renderer.post`, never after. Do not build on `SHOWN` to know
  whether the scene lives: it is None after a still picture. The scene knows by itself.
- **T4.** Accept: S04a to S04h equal their references; an update of the same date equals a Dialer that knew the fact from the start, at
  0, 2, 5, 8, 13 and 30 frames after a turn. Risk: S04b needs `direction=-1` (the bus looks left), else 166 pixels differ.
- **T5.** Accept: all Playing references; after a pause `step()` has nothing due. Risk: S06b, M20, M21 and M23 need `scene.up` set back, because their
  signs have turned; without that the first line shows.
- **T6.** Accept: loads of 0.2, 1.3, 5 and 60 s with a fake clock; a tour's next show from Playing flies without a street (from the art: T8). Risk: `Trip.prepare` took 25 to 50 ms of work on the Mac but 0.47 to 0.66 s
  by the wall, because its short sleeps last longer on a Mac at rest. Measure both. In tests use a Builder that is stepped, not real time.
- **T7.** Accept: `postmark_mask` is seen on `ui-prebuild` only; a saving message in a flight or a landing cuts to Playing with the notice. Risk: `favorites.saving` cuts the mask itself if it is not on the shelf: look first.
- **T8.** Accept: opening, closing, and closing while opening; back from a menu over the art, a cut to the rose without the record; Closing and Travel in one
  round (tour), a flight; Closing for another show, Playing of that show. Risk: `_Poster` drops the Ambient that follows an Opening, so the scene must
  open from the Opening message alone. The Controller posts a paused Spin only 0.6 s after Closing.
- **T9.** Accept: `test_paper_engine.py` still passes (it reads `docs/UI.md`). "The paper look" there has the command of spec section 6 and how to read the minute line. Timings: Dial (first picture, turn, next), flight, landing, Playing, rose, hold bar,
  `to565`, and each job as work and as wall time, with and without the App's other threads. Write them for REPORT.md; tune nothing.
- **E1 to E4.** Accept: the file passes alone, twice, in at most 60 s, and leaves no thread named `ui-` and no changed module value
  (`theme.set_listed`, `looks.OWN`). Risk: older fixtures need raqm; skip nothing.
- **E5.** The two commands, each of its own:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

  Risk: a run over 9 minutes is split by files, not cut short.

## REPORT.md (items of the brief's list)

1 where the look is chosen and how today's is proven unchanged (R1, V1); 2 how a Dial post becomes a turn, an update or nothing (4.4); 3 how the
landing learns that sound and stage are ready, and what happens when one is late (4.5); 4 what is made ahead, when, how long on the Mac (4.9, T9);
5 where `kind` and `saved` come from per load (4.8); 6 every change to `papermoon/` (none expected); 7 the commands for H1 to H4, the one
command that shows late pictures, frames a second, temperature and memory (word for word from spec section 6), and the way back to `stable`; 8 every fork taken, with B1 to B12.
Also: Dial and Playing states compared with `papermoon` instead of a reference (R6, R15), and anything left out.

## Docs and git

Commits per task on the branch, without pushing. After a clean Close a script runs the tests again and merges into `main`. `stable` moves only
after H1 to H4.

## Rollback

`python tools/ui_look.py now` puts a box back on today's look without a new version. The build is undone by reverting its merge commit; it stores
nothing new.
