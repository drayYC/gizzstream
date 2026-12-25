# PLAN: paper-scenes

What is built: `plans/paper-scenes/spec.md`. This file says in which order, by whom, and what each step leaves green.

## Gates and assumptions

- No code before the owner's recorded approval of the spec (C2). The defaults B1 to B13 are built as written unless the owner changes one on the approval card.
- After the approval the build runs to its end without questions. At a fork: the table "At a fork, don't ask" in the brief, then the spec.
  Only the brief's list "Only these stop the build" stops it: commit first, then one paragraph on what is missing.
- Branch `build/paper-scenes` from `main` (e8965d5). Python is `/Users/drayensor/.venvs/gizzstream/bin/python`. No network, no box, no ssh, no push.
- One checkout: engineers work one after another, and test runs go one at a time.

## Rules for every task (each engineer starts fresh: put these in the dispatch)

- Read the spec sections the task names, then the code. `plans/paper-engine/design/tools/hands.py`, class `Art`, shows how the art should move; what a
  control does is what `states.py` does today.
- Files are changed with Edit and Write only: no script, `sed` or heredoc. Nothing changes under `ui/papermoon/`, `ui/art/`, `test/reference/`,
  `plans/paper-engine/`, nor in `ui/overlay.py`, `ui/viz.py`, `ui/render.py`, `ui/prebuild.py`.
- `anim.py`, `states.py`, `scenes.py` and `settings.py` import nothing of `paper*` or `papermoon`. The text `papermoon` does not occur in `settings.py`.
- Tests run as a command of their own, in the foreground, under 9 minutes, with
  `HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 /Users/drayensor/.venvs/gizzstream/bin/python -m pytest <files> -q -p no:cacheprovider`.
- An older test that fails: see whether it fails at the merge base too. Only the tests of spec 4.10 may be edited, by the task that names them, and only the
  lines that became false. Note the old and the new claim in the commit message, for REPORT.md.
- **Each task writes the tests of what it builds**, named `test_r<n>_...` with the requirement number of the spec: V1 counts by that name. After T9 every
  requirement R1 to R31 has at least one, except R30 and the time limits of R31, which V1 and V2 prove. The deep cases are left to the E tasks.
- No test is marked xfail or skip. Tests use the fake clock. The rigs of `test_paper_stage.py` (`Box`, `stage`, `recorded`, `Desk`, `on_panel`, `one_round`)
  are imported, not copied; the guard `no_ui_thread_left` is brought along by name. A new picture is drawn in the test from `papermoon`.
- Comments of the code say what the code does; no plan, ruling, requirement or task number stands in them.
- Each task ends with one commit on the branch, without pushing. A task that must stop commits first.

**Core set** = `test_paper_scenes.py test_paper_lists.py test_paper_stage.py test_paper_engine.py test_ui_app.py test_ui_menus.py test_ui_engine.py`.

## Tasks, implementation

All owners are `mason:engineer`. T1 to T9 in this order.

| # | Task | Files | Serves (test names begin with) | Pred. |
| --- | --- | --- | --- | --- |
| T1 | Scene names in both looks: `PAPER_ONLY`, `settings`, `band_scenes`, `cue_for` | `scenes.py`, `settings.py` | 4.8: `test_r25_` | none |
| T2 | `anim.Art`, the field `data`; `paper_art.Chooser` without the stops | `anim.py`, `paper_art.py` | 4.1, 4.2: `test_r3_`, `test_r4_`, `test_r27_` | T1 |
| T3 | The Controller: `art_for`, the tracker of song, part and position, `data` on the four requests; `app.py` hands the chooser over | `states.py`, `app.py` | 4.3: `test_r1_`, `test_r2_`, `test_r5_`, `test_r6_`, `test_r7_` | T2 |
| T4 | `_bloom` for all scenes, `Job`, pick, the kept scenes, what is asked for; the opening with any scene; failures | `paper.py` | 4.4, 4.5: `test_r8_`, `test_r9_`, `test_r10_`, `test_r11_`, `test_r13_`, `test_r14_`, `test_r15_`, `test_r20_`, `test_r21_`, `test_r26_` | T3 |
| T5 | The change from the middle; name, closing, covers | `paper.py` | 4.5: `test_r16_` to `test_r19_` | T4 |
| T6 | Controls first: the put-off mark; stage and postmark before a scene; nothing begun in a flight | `paper.py` | 4.4: `test_r12_` | T5 |
| T7 | The guard; the drive's stops and venues | `paper.py`, `paper_art.py`, `app.py` | 4.6, 4.7: `test_r22_`, `test_r23_` | T6 |
| T8 | The sheet in both looks | `tools/art_pack.py` | 4.9: `test_r28_` | T7 |
| T9 | The memory test; docs with `docs/CODEMAP.md`, decisions, change log; Mac timings | `test/test_paper_scenes_long.py`, `docs/`, `agents/IMPLEMENTATION.md` | 4.10: `test_r24_`, `test_r29_` | T8 |

## Tasks, tests (after the review of the code)

In `test/test_paper_scenes.py`, one engineer after another. A test that fails on the code is a fault of the code: the same task fixes it.

| # | Task | Serves | Pred. |
| --- | --- | --- | --- |
| E1 | Which scene: every row of `CUES`, owner's rows, deep lists of each band, one song, unnamed songs, seeks over several boundaries, a position that comes and goes, songs changed under each cover | R3 to R8 | review |
| E2 | Jobs: ten skips with the art closed, open and changing; a begun job that ends late; a hold in the same round as a step; a hold just before, in and just after the beginning of a scene job; a flight asked for with a slow scene waiting and with one begun, also under a cover; a drop with a scene waiting and with one begun; each scene failing at each point | R9 to R14 | E1 |
| E3 | Moves: each control at three moments of an opening and of a change; menu, message and volume over each; a step during a change; name against scene | R15 to R20 | E2 |
| E4 | Guard, drive and packs: one, two and three slow scenes over two shows; the owner's list of one; `_ask` that fails, a cleared cache of facts; broken packs; the switch turned in the middle | R21 to R23, R26 to R28 | E3 |
| E5 | The two long commands of the brief, once each (below); fix what fails | all | E4 |
| V | The validator runs the pinned plan (V1, V2). The plan itself is written by the second architect dispatch, before the approval card | R30, R31 | E5 |
| Close | `plans/paper-scenes/REPORT.md`: the brief's list, items 1 to 8, in order | all | V |

## Acceptance and risk per task

Each task leaves the new files and the sets it names green.

- **T1.** Core set, `test_art_packs.py`, `test_fix_pack.py` and each file of `test/` that `grep` finds using `band_scenes`, `cue_for` or `_checked_cues`. Risk: an unknown
  name must still pass `band_scenes` unchecked, because an older test relies on it; `records.py` and `tools/art_pack.py` call `band_scenes` too.
- **T2.** Core set. Accept: `names` against `scene_for` over every shown scene, not a few. Risk: `scene_for` counts songs from 1; `order` takes the band's list
  when `own` is empty; `Chooser` must read `settings` on each show, not at import.
- **T3.** Core set. `test_r1_both_looks_post_the_same_requests` passes unedited: today's stepping is left running. The Scene ignores `data` until T4, so the panel does not change.
  Risk: `_elapsed` gives 0 both for "unknown" and for "just begun": the tracker needs to tell them apart; `_show_state` resets `_amb_track` on the way back from a
  menu, which must not make a choice; the position read in the round of a song change may be the old song's.
- **T4.** Core set. Edits the helpers and tests of 4.10 in `test_paper_stage.py` that hold the rose, but not the one on the guard. Risk: the test of the makers lists
  `_bloom`, `_first_dial`, `_made_stage`, `_prepared`, `prepare` exactly, so no maker gets another name; the limit on living Nights holds with `then` empty; `run.watch is part.rose` in
  an older test, so `rose` stays the attribute of the shown scene; until T5 a change comes as a cut. The names in the table at the end of spec 4.4 stay, with the meaning given
  there: older tests that may not be edited use them.
- **T5.** Core set. Risk: the picture the change starts from must be without the name; `messages.caption` draws into what it is given; `_reached` is 1.0 during a change, so that a closing
  starts from the whole picture; `back` after a cover starts a new clock.
- **T6.** Core set. Risk: `Front.hold` is on `ui-app`, so it reads the Scene's job once and sets the put-off mark, nothing more, after the postmark is queued. The mark is
  not `cancelled`: a job that begins just before the mark comes keeps its result. It is read in `Job.build`, not in `Job.missing`, because `HandBuilder` and `PoppingBuilder` never end a
  job that misses nothing. A put-off job is asked for again only once it is `finished`.
- **T7.** Core set. Edits `test_r20_a_rose_too_slow_is_turned_off_by_the_guard_and_playing_stays`. Risk: `on_slow_scene` runs on `ui-renderer` and the Controller must only hear of the third;
  the log line starts with `paper: `, or H4 does not find it;
  `_ask` marks a date as asked even if the read fails, so the loop goes by its own list; `_idle` must stay quick, one date in a round.
- **T8.** `test_art_packs.py`. Edits the two calls of 4.10. Accept: `test_r12_sheet_writes_png`, `test_r12_reads_root_then_builtin_only` and
  `test_r12_sheet_resets_preview_after_error` pass unedited. Risk: `_sheet_row(band)` keeps its one argument, because a test replaces it.
- **T9.** `test_paper_engine.py test_paper_stage.py test_paper_lists.py test_favorites.py test_artists.py test_artists_fixes.py`: they read the docs. `docs/UI.md` keeps exactly one block
  marked `python`. `docs/CODEMAP.md` names the three new files, with its counts right. The long file takes at most 90 s. Timings go into the commit message: make, first picture and mean picture of each scene.
- **E1 to E4.** `test_paper_scenes.py` passes alone, twice, in at most 60 s; it leaves no thread named `ui-` and no changed module value. If it nears 60 s, share a rig between
  the cases of a walk before leaving out a case.
- **E5.** The two commands, each of its own:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

  Risk: the first took about 386 s in build 3 and gets about 110 s more, so about 500 s of the 540 s allowed. If it would go over, `test_paper_scenes_long.py` is ignored there and
  run as a third command. Nothing is cut.
- **V.** Quiet machine, Docker closed. The files of builds 1 to 3 run with the late files. V2's lists are made from spec section 3 and 4.10.

## REPORT.md (items of the brief's list)

1 from a new song to the scene, by thread (4.1 to 4.5); 2 the order of jobs and the longest wait of a job that a control needs: the longest begun scene, measured on the Mac and
estimated for the box (4.4, T9); 3 old and new names (4.8); 4 make and draw of each scene on the Mac (T9; first numbers of the design: liquid 149 ms, drive 128, sea 91,
Band art 77, works 40, the rest under 32, every picture under 3 ms); 5 a slow scene and one that cannot be made (4.5, 4.6); 6 changes to `papermoon/` (none expected);
7 the commands for H1 to H4 and the way back to `stable`, with a song and a show for Band art and for the icon, for a Dead and a Gizz show, read from `Chooser`;
8 every older test that changed, old and new claim, and every fork, with B1 to B13.

## Docs and git

Commits per task on the branch, without pushing. After a clean Close the owner merges into `main` with a merge commit. `stable` moves only after H1 to H4.

## Rollback

`python tools/ui_look.py now` puts a box back on today's look without a new version. The build is undone by reverting its merge commit. An owner who has written new names into
`ui.json` by then loses that one field in the older version, as any unknown name does; the file itself stays.
