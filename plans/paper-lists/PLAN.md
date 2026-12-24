# PLAN: paper-lists

What is built: `plans/paper-lists/spec.md`. This file says in which order, by whom, and what each step leaves green.

## Gates and assumptions

- No code before the owner's recorded approval of the spec (C2). The defaults B1 to B18 are built as written unless the owner
  changes one on the approval card.
- After the approval the build runs to its end without questions. At a fork: the table "At a fork, don't ask" in the brief, then the spec.
  Only the brief's list "Only these stop the build" stops it: commit first, then one paragraph on what is missing.
- Branch `build/paper-lists` from `main` (945c356). Python is `/Users/drayensor/.venvs/gizzstream/bin/python`. No network, no box, no ssh, no push.
- One checkout: engineers work one after another, and test runs go one at a time.

## Rules for every task (each engineer starts fresh: put these in the dispatch)

- Read the spec sections the task names, then the code. `plans/paper-engine/design/tools/hands.py` shows how a list should look and move;
  what a control does is what `states.py` does today.
- Files are changed with Edit and Write only: no script, `sed` or heredoc. Nothing under `ui/papermoon/`, `tools/`, `test/reference/`, `plans/paper-engine/` changes.
  If `papermoon/` seems to need a line after all, the build stops for an amendment (B17).
- A task that adds an entry to `KINDS` adds its row to the table in `docs/UI.md`, "The paper look", in the same commit:
  `test_r27_the_docs_table_of_requests_is_the_code_s` compares the two. In the first column only the names of requests stand in backticks, and the second begins with the kind.
- `anim.py`, `menus.py`, `states.py` and `app.py` import nothing from `paper*` or `papermoon` at module level.
- Tests run as a command of their own, in the foreground, under 9 minutes, with
  `HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 /Users/drayensor/.venvs/gizzstream/bin/python -m pytest <files> -q -p no:cacheprovider`.
- An older test that fails: see whether it fails at the merge base too. Only the tests of spec 4.12 may be edited, by the task that names them, and only the lines that became false.
- Each task writes the tests of what it builds in `test/test_paper_lists.py`, named `test_r<n>_...` with the requirement number of the spec: V1 counts by that name.
  The number stands in the name only, not in comments of the code. Edge cases marked in the E tasks are left to them.
- Tests use the fake clock. The rigs of `test_paper_stage.py` (`Box`, `stage`, `recorded`, `Desk`, `on_panel`, `one_round`) are imported, not copied;
  the guard `no_ui_thread_left` must be brought along by name. No file is added under `test/reference/`.
- Each task ends with one commit on the branch, without pushing. A task that must stop commits first.

**Core set** = `test_paper_lists.py test_paper_stage.py test_paper_engine.py test_ui_app.py test_ui_menus.py test_ui_engine.py`.
**Menu set** = `test_favorites.py test_this_day.py test_artists.py test_artists_fixes.py test_ui_input.py test_ui_screens.py test_fix_pack.py`.

## Tasks, implementation

All owners are `mason:engineer`. T1 to T9 in this order.

| # | Task | Files | Serves (test names begin with) | Pred. |
| --- | --- | --- | --- | --- |
| T1 | Data classes and the field `data`; `RandomTrip.favorite`; the keyword `paper` and `_data`; the paper menu's tables, `parent`, `level_actions`; the Settings level and every way back. `app.py` passes the look | `anim.py`, `menus.py`, `states.py`, `app.py` | 4.1, 4.2: R1 to R7 (`test_r1_` to `test_r7_`) | none |
| T2 | `ListData` for every list and question, with the texts of 4.5; `Said` for every notice, `Boot`, setup view, update text, Volume, Info, code, Can't play | `menus.py`, `states.py` | 4.1, 4.5, 4.6: R2, R13 (`test_r2_`, `test_r13_`) | T1 |
| T3 | `paper_lists.py` with `ListPart` (motion, keys, looks) and `fitted`; `KINDS` and `Front._kind` for lists; `Scene.under` and the rules of 4.4 | `paper_lists.py`, `paper.py`, `docs/UI.md` (row `ListMenu`) | 4.3 to 4.5: R8 to R11, R24 (`test_r8_` to `test_r11_`, `test_r24_`) | T2 |
| T4 | Today's picture when a list or a question fails | `paper.py`, `paper_lists.py` | 4.9: R28, R29 (`test_r28_`, `test_r29_`) | T3 |
| T5 | `SAYS`, the message part, Volume, Info; saving notice or message; Can't play | `paper_lists.py`, `paper.py`, `docs/UI.md` (row `Boot`) | 4.3, 4.6: R14, R16, R19, R26 (`test_r14_`, `test_r16_`, `test_r19_`, `test_r26_`) | T4 |
| T6 | The Wi-Fi code and its words; Collecting | `paper_lists.py`, `paper.py`, `docs/UI.md` (row `Collecting`) | 4.7, 4.11: R17, R18, R20 (`test_r17_`, `test_r18_`, `test_r20_`) | T5 |
| T7 | Shut down, Restart, refused: the fields of `Screen`, `on_shown`; the flight's label | `paper.py`, `paper_lists.py`, `app.py`, `docs/UI.md` (row `ShutDown`) | 4.8, 4.11: R21 to R23 (`test_r21_` to `test_r23_`) | T6 |
| T8 | The walk through all states; names, tiers, minute line | `test/`, fixes where it finds a hole | R15, R31 (`test_r15_`, `test_r31_`) | T7 |
| T9 | Docs and decisions of 4.12 (the rows of `KINDS` are there already), change log; Mac timings of first picture, turn, artists, messages | `docs/`, `agents/IMPLEMENTATION.md` | R33 (`test_r33_`) | T8 |

## Tasks, tests (after the review of the code)

All in `test/test_paper_lists.py`, one engineer after another. A test that fails on the code is a fault of the code: the same task fixes it.

| # | Task | Serves | Pred. |
| --- | --- | --- | --- |
| E1 | Menu edges: each row of both levels from each origin against today's menu; idle on every level; music controls; looks "now" and "paper" side by side | R1, R4 to R7 | T9 |
| E2 | Long lists: 26, 40, 1, 60, none; 40 clicks at once and one by one; rooms while turning, copies while open, a room called "Back"; 500 openings | R10 to R12, R32 | E1 |
| E3 | Long and unreadable names with `look_at` of `tools/papermoon/check.py`; every text of 4.5 and 4.6 | R13, R30 | E2 |
| E4 | Ways back: each line of the table in 4.4, sleep, wake, drop, turns in the same round; refusals asleep and awake; failures in the middle of a roll | R21, R22, R24, R25, R27, R28 | E3 |
| E5 | The two long commands of the brief, once each (below); fix what fails | all | E4 |
| V | The validator runs the pinned plan (V1, V2). The plan itself is written by the second architect dispatch, before the approval card | R34, R35 | E5 |
| Close | `plans/paper-lists/REPORT.md`: the brief's list, items 1 to 8, in order | all | V |

## Acceptance and risk per task

Each task leaves the new file and the sets it names green.

- **T1.** Core set and menu set. The App in the paper look still shows today's drawing of the ten and seven rows: a `Static` with or without data is foreign until T3.
  Edits `test_r1_both_looks_post_the_same_requests`. Risk: the keyword must be stored before the first `_post` at the end of `__init__`; `main_rows`, `MAIN`, `_row_random(None, now)`
  and `_emit_save(band, iso, state)` keep their form; `on_power` changes the origin to "paused" and posts through `_sink`.
- **T2.** Core set and menu set. Risk: a room or band is never matched by its text; the Controller's own rows stay today's `RowView`s, because `on_rooms` and `_speaker_switch` compare them;
  the room, SSID and date must reach `show_notice` by themselves.
- **T3.** Core set. Accept: S08, S10, S11, S13, S16, S22, S24, S25d to h; a menu over Playing and back gives the same part object;
  `test_r20_a_menu_opened_over_the_rose_and_closed_brings_it_back_at_once_with_no_record` passes unedited, and new `test_r24_` cases cover a rose that was opening, closing or not made yet when the menu came. Risk:
  an `Ambient` for an `ArtPart` that is on only updates Playing under it, so the way back must itself set `opens` False and a new `since`; `_run.length` ends a run when the part is still, so `still` must be read after the
  picture that arrived; `DialPart._drawn` must be None on the way back; `rows()` cannot draw an empty list, and none is ever empty because Back is there; a cover must not set `Scene.night`.
- **T4.** Core set. Risk: today's picture comes as `Frame(image)`, not packed, so `_Run.frame` needs a second way out; one log line a level, not a turn.
- **T5.** Core set. Edits `test_r12_...`, `test_r13_...`, `test_r19_...` of 4.12, and `test_r2_...` (Loading); in `test_r12_...` the claim `job.cancelled` stays as it is ("didnt-load" lets `under` go). Accept: M and S references at the `t` of `samples.py`. Risk: `keys` of `messages.message` are pairs;
  the references are caught in the middle of a move, so the same `t` is needed.
- **T6.** Core set. Risk: the matrix is a tuple of `bytes`, and `messages.qr` raises on it unless each row is made a list; `collecting` raises on a `count` of None and keeps a layer by (done, n) on the Night, so each part uses a Night of its own.
- **T7.** Core set. Risk: "set" is still only if `t` is held at 2.0; `on_shown` gets the `Screen`, and today's Boot test there must see the Controller's own object; the renderer goes dark by itself, so `Front._asleep` is not set.
- **T8.** Core set and `test_ui_render.py`. Accept: the walk fails when a level, a state or a kind is added without a screen (shown once by hand, in scratch).
- **T9.** `test_paper_engine.py test_paper_stage.py test_favorites.py test_artists.py test_artists_fixes.py`: they read the docs. `docs/UI.md`'s table must equal `KINDS` and `AFTER`.
- **E1 to E4.** The file passes alone, twice, in at most 60 s; leaves no thread named `ui-` and no changed module value. If it nears 60 s, share a rig between the cases of a walk before leaving out a case.
- **E5.** The two commands, each of its own:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

  Risk: the first took about 356 s in build 2 and gets up to 60 s more; over 9 minutes it is split by files, not cut short.
- **V.** Only the five tests of 4.12 may differ in `test_paper_stage.py`; V2's lists of parts must be made from the paths of spec section 3. The files of builds 1 and 2 run with the late files.

## REPORT.md (items of the brief's list)

1 the requests with data and how today's pictures are proven the same (4.1, R1, V1); 2 the two menus and each way back (4.2); 3 the texts the table lacked (4.5, 4.6, B3 to B6, B13);
4 how a list keeps your row (4.5); 5 what happens when a paper screen fails (4.9); 6 changes to `papermoon/` (none expected); 7 the commands for H1 to H4 and the way back to `stable`;
8 every older test that changed, old and new claim, and every fork, with B1 to B18. Also: samples compared with `papermoon` instead of a reference (S16b and any other).

## Docs and git

Commits per task on the branch, without pushing. After a clean Close the owner merges into `main` with a merge commit. `stable` moves only after H1 to H4.

## Rollback

`python tools/ui_look.py now` puts a box back on today's look without a new version. The build is undone by reverting its merge commit; it stores nothing new.
