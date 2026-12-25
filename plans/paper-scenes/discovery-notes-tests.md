# paper-scenes: discovery notes, TESTS

Paths are under `/Users/drayensor/dev/gizzstream/`. Nothing was run. "Verified" means read in the source or a report.

## Brief claims checked

- "Reuse the two checks of build 3 (`suite.py`, V1, V2)": holds. Files are in `plans/paper-lists/validation/`.
- "They find their starting point from git": differs for V1. V2 does (`v2-only-allowed-files-change.py:78-84`, merge base with origin/main, else main). `v1-paper-lists-tests-pass.py:30,32` hard-codes `BASE_TESTS` and `STAGE_FUNCTIONS`; `suite.py` uses no git. None holds a commit id.
- "Base count 9,368 expected": holds as recorded (`plans/paper-lists/coding-flow-state.md:38`, `REPORT.md:7`); not re-measured. It includes the 700 tests of `test_paper_lists.py` (the previous base was 8,668).
- "The test files of builds 1 to 3 run with the late files": holds by construction. Files absent from `suite.py:33-39` `SECONDS` run late (`suite.py:40-43`); `test_paper_engine`, `_engine_edges`, `_stage` and `_lists` are all absent.
- "`test/reference/papermoon/` has S20a, b, c, art-open, art-next, art-close": holds (glob).
- "Add no file under `test/reference/`: older tests pin that list": holds (`test/test_artists_fixes.py:294-296`, `test/test_ui_screens.py:552-555`, `test/test_paper_engine.py:380-385`).
- `test/test_paper_scenes.py` is new: holds (not present).
- Brief lines 91-92, a paper-only field "as in GZ-D-058": holds (`timemachine/ui/anim.py:173-175`, `docs/UI.md:1270`). `Ambient` has no such field today (`anim.py:731-735`). See risk 2.
- Ruling 12 (sheet) together with "No other older test changes": **differs, they conflict**. See below.

## STOP: ruling 12 against older tests in test_art_packs.py

- Ruling 12 (BRIEF.md:155-157): `art_pack.py sheet` draws "in the paper look"; "`--look now` gives today's sheet". So the default changes.
- Older tests call the default, `tool.main(["sheet", root, out])`, with no `--look`, and pin today's sheet:
  - `test/test_art_packs.py:1389-1411`: tile 0 of row 0 equals today's `viz` scene with today's stencil, byte for byte.
  - `:1414-1425`: a band with no pack gives exactly `2*len(bare)*(viz.W+GAP)` by `2*(viz.H+GAP)`, `bare` taken from today's `overlay.BARE`.
  - `:1377-1386`: two band rows of that height. `:1473-1485`: patches `tool._sheet_row` and expects it to be called.
- `test_art_packs.py` is not in fork row 5 (BRIEF.md:49), and row 4 says change the new code, not the test. A default paper sheet cannot satisfy `:1389` and `:1414`.
- Needs a ruling before the spec (default stays today's, or these tests may change). Confidence: high from reading; not run. `:1452-1470` and help text `:1369-1371` may well survive.

## 1. Validation files (`plans/paper-lists/validation/`)

| File | What it does |
|---|---|
| `plan.json` | contract `mason-validation/1`; V1 (timeout 780, `:32`), V2 (timeout 30), H1-H4 (`:61-96`); each V has a "before" signature and a planted pass |
| `suite.py` | runs pytest in 3 groups, then the late files, then `NEW` alone; reads JUnit XML; own HOME/TMPDIR per group; a group is "cut" if fewer results than collected |
| `v1-paper-lists-tests-pass.py` | judges: new file passed something; every R has a `test_r<N>_` test; NAMED present; none failing or skipped; older count >= `BASE_TESTS - sum(MAY_CHANGE)`; STAGE function count; nothing cut; new file <= 60 s; no network; exit code. `--keep-cases FILE` writes the older files' results |
| `v2-...py` | git merge base; only allowed files change; older test functions compared by AST; today's numbers and texts kept (`:313-321`) |
| `v1-base-cases.json` | 8,668 older passing names, used by the planted pass |
| `v1-planted-additions.json` | 33 fake passing `test_r1..r33` in `test_paper_lists` |
| `v2-planted-pass.json` | two new files plus text replacements against the old base |
| `count_collected.py`, `no_network.py` | write the collected count; refuse and log non-local sockets (pytest process only). Nothing build-specific |
| `../validation.listing` | sha256 of the 9 files |

Counting: an xfail is written as skipped and fails V1 (`suite.py:187`). Requirement regex `test_r(\d+)_` (`suite.py:231`).

Lines to change for `paper-scenes`:
- Named after the build: the V1 script file name (and `plan.json` commands, `:9-12`), `suite.py:28` `NEW`, temp prefix `gizz-paper-lists-` at `suite.py:134`, V2 `NEW_FILES`/`OWN_PLAN`.
- `plan.json`: `feature` `:3`; V1 title `:7`; before signature `:16` (names the new test file); pass-control args `:22-31`; V2 title `:36`; before signature `:45` ("2 of 2 new files" depends on the length of `NEW_FILES`); `:50-58`; H1-H4 `look_at` texts `:61-96`.
- `suite.py`: comment `:27`, `NEW` `:28`, comment `:40-43`, prefix `:134`.
- V1: docstring and messages (`:12`, `:14`, `:33`, `:112`, `:119`, usage `:137`); `BASE_TESTS` `:30`; `STAGE`/`STAGE_FUNCTIONS` `:31-32`; `MAY_CHANGE` `:33-39`; `REQUIREMENTS` `:40`; `LIMIT_S` `:46` (600 s; its comment's timings predate the 700 list tests). `NAMED` `:41-44` and 60 s `:45` can stay.
- V1 covers one older test file that may change. This build may change two: today there are 175 `def test_` in `test_paper_stage.py` and 178 in `test_paper_lists.py`.
- V2: docstring `:3-27`; `NEW_FILES` `:40` (do not require `ui/paper_art.py`, fork row 3 makes it optional); `MODIFIED` `:41`; docs `:42-43`; `OWN_PLAN` `:44`; `MAY_CHANGE` `:46-52`. `stage_faults` and `:261-267` compare `STAGE` only; extend to `test_paper_lists.py`, and allow no change in `test_art_packs.py` unless ruled.
- Release lines reach V2 through env `MASON_RELEASES`, not the script.
- Both planted-pass files must be rewritten: new names and R numbers; every V2 replacement anchor must occur exactly once at the new base. Regenerate `v1-base-cases.json` with `--keep-cases` at the base.

## 2. Harness a new test file can reuse

Sharing is by plain import between test modules (`test_paper_stage.py:38-43`, `test_paper_lists.py:39-47`); there is no shared paper fixture module.

- `test/ui_fakes.py`: `AppClock`, `InputEvent`, `MenuRig`, `RecordingRenderer`, `menu_snapshot`.
- `test_paper_engine.py`: `Stepped` (never-started renderer, fake clock and panel, `:87`), autouse `no_ui_thread_left` (`:46-54`, import it to get it), `load_file` `:57`, `levels` `:804`, `dithered` `:811`, `shows` `:826`.
- `test_paper_stage.py`:
  - Scene alone: `Desk` `:1243` (post, picture), `HandBuilder` `:1452` (a job runs on `step()`, exceptions swallowed), `playing_desk` `:1471`, `look` `:1477`, `resting`/`turned_on` `:2439-2456`, `passes` `:1917`.
  - Fixtures and data: `unslept` `:1899` (patches `Trip.prepare`'s sleep), `recorded`, `give`, `posted` `:1239`, `FAR` `:1895`, `GD` `:2432`, `PHISH` `:1498`, `DESIGN` (tools/papermoon/samples.py) `:1230`.
  - Panel: `Paper` `:584` (Stepped + `paper.Front` + HandBuilder), `on_panel` `:1491` (against a papermoon screen reference).
  - Controller to panel: `Box(Paper)` `:618` (`make_app` with `look="paper"`; `run(seconds, made=True)` steps renderer, builder, app; turn/press/hold/play/panel), `box_on_dial` `:2805`, `pick` `:2814`, `playing_box` `:2828`, `landed_box` `:3597`.
  - Today against paper: `ScenesReady` `:1142`, `looks_app` `:1152`, `one_evening` `:1158`.
  - Threads and memory: real `prebuild.Builder` use `:3547-3581`, `PoppingBuilder` `:3758`, `papermoon_caches` `:3776`.
- `test_paper_lists.py` imports `open_rose`, `rose_on`, `landed_box` and others from stage, so changing a stage helper changes list tests too.

## 3. Tests that hold the rose, keep-the-scene or guard behaviour

Whether each really fails depends on the design. `Desk` posts carry no choice data; if the paper side shows the rose when none is given, and `part.rose`, `_bloom` and job kind `rose` keep their names, most desk tests would pass unchanged (assumption). Through the Controller (`Box`), the scene will usually not be the rose.

**Row 5, expected to need the change**

| Test (`test_paper_stage.py` unless said) | Claim today |
|---|---|
| `test_r20_a_rose_too_slow_is_turned_off_by_the_guard_and_playing_stays` `:3706-3731` | patches `paper.Rose.draw`; `_ambient_off` after the first slow scene; no art afterwards |
| `test_r20_none_of_todays_scenes_is_made` `:3734-3752` | two new songs and `AMBIENT_STEP`+1, still `part.rose`. Keep its "no `viz.Scene` made" claim |
| helpers `open_rose` `:2459`, `rose_on` `:3609` | the art is `paper.Rose(...)`; used through `Box` by tests near `:3617-3705` and `:3884-3905` |

**Row 5 only if names, job order or choice-less behaviour change**

| Lines | Holds |
|---|---|
| `test_paper_stage.py:2464, 2490, 2501, 2512` | job kinds exactly `["dial","rose"]`/`["dial","rose","dial"]`; `_bloom` patched; "a rose that fails is not asked for again" |
| `:2525, 2541, 2555, 2633` | opening and closing picture is the rose (`open_rose`, `:2640`) |
| `:2565` (`..songs_name_rises_over_the_rose..`); `test_paper_lists.py:1566` | a new song keeps the same part and rose |
| `:2673-2682` | guard is given `part.rose` as `watch`, name `Ambient` |
| `:2685-2712` | `scene.rose_for`; kinds `["rose"]`, `[]`, `["dial","rose"]` |
| `:2724, 2741, 2785` | sleep/raise table has a `"rose"` part; `open_rose` `:2780` |
| `:3177, 3505` (reads `scene._rose_job` `:3528`), `:3617-3695` | `part.rose`, job kind `"rose"`, `_bloom` |
| `test_paper_lists.py:1483-1584, 3877, 3930, 4095` | `part.rose`, `open_rose`, `rose_of` `:1522`, `rose_failed` `:3938`, `_bloom` `:3931` |

**Older claims that must stay (not under row 5)**

| Test | Why it matters here |
|---|---|
| `test_paper_stage.py:1191` `test_r1_both_looks_post_the_same_requests` | risk 2 |
| `:1215` `test_r22_the_paper_look_makes_nothing_ahead` | `pre_for`, `pre_ahead`, `warm_for` stay None; `app._warm` never called |
| `:1120` today's look loads no `timemachine.ui.paper*`/`push` | a new `ui/paper_art.py` must not load in today's look |
| `:3547-3581` every scene job on `ui-prebuild` | the sorted job list is exactly `_bloom, _first_dial, _made_stage, _prepared, prepare`; another maker called in that run, or a rename, breaks it, and it is not clearly under row 5 |
| `:3791` `test_r26_five_hundred_shows...` | caps on living `Night`s (at most 4, 5 on the dial); scenes made ahead that hold Nights count |
| `:3357-3369` | `docs/UI.md` request table equals `paper.KINDS`/`AFTER` |
| `test_ui_app.py:1363-1366, 2426-2430` | today's look: first slow scene turns art off |

## 4. References and pins

**Reference comparisons**
- `test/reference/ui/`: `test_ui_screens.py` draws `ui_samples.SCREENS` (S20a-c at `ui_samples.py:196-199`). Limits `ui_samples.py:27-29`: channel mean under 2, under 10 pixels differing by more than 24. List pinned at `test_ui_screens.py:546-563` (78 screens, 6 strips). Bytes pinned by sha256 at `test_artists_fixes.py:289-291`.
- `test/reference/papermoon/`: byte-equal to the design folder (`test_paper_engine.py:380-385`, 111 screens and 12 strips); redrawn by `render.py --compare`, which must print `123 compared, 0 differ` (`:450-454`).
- No app test compares with S20a-c or the art strips (grep over `test/*.py`). They come from `papermoon` itself (`tools/papermoon/samples.py:502-510`, `strips.py:241-244`: art-open and art-close are tie-dye, art-next is the rose).

**Scene names**
- `len(scenes.SCENES) == 28`: `test_viz_scenes.py:453`, `test_ui_app.py:2838-2843`. `test_ui_engine.py:1575-1669` loops over it. So paper-only names must not go into `scenes.SCENES`.
- `scenes.py` tables must stay literals (`test_viz_scenes.py:679-686`).

**Settings checks**: `test_ui_app.py:2813-2835` (`no_such_scene`, `nope` are dropped) and `:2838-2843` (`Swirl`, `"swirl "`, `""`, None, 3 rejected) stay valid when paper names are also accepted.

**Sheet**: `test_art_packs.py:1377-1485`, see STOP above.

**Imports and files**
- `test_ui_app.py:3574-3641`: module-level imports of every `ui/*.py` (but `app.py`, `adapters.py`): standard library, numpy, PIL, `timemachine.ui*`; `text.py` also `showdata`.
- `test_ui_screens.py:198-205, 266-268`: the imports of `screens.py` and `text.py` are exact sets.
- `test_paper_engine.py:199-245`: `papermoon/` is the delivered code and its imports are limited. `:388-402`: `tools/papermoon/` is pinned too.
- Docs: `test_ui_engine.py:1719-1721` allows exactly one python block in `docs/UI.md`; `test_paper_engine.py:2718-2725`.

## 5. Time and recorded traps

Verified times:
- `test_paper_stage.py`: 343 tests, 38.9 s (`plans/paper-stage/REPORT.md:6`).
- `test_paper_lists.py`: 700 tests, 40-41 s (`plans/paper-lists/coding-flow-state.md:37-38`).
- Build 3 E5: without `test_ui_polish.py` 9,321 passed in 385.61 s; polish 30 passed in 4.91 s (`:36`). The first run is about 6.4 min of the 9 min limit.

Recorded traps, and what to do here:
- V1 failed at Phase 7 because four requirements had no test until later tasks (`coding-flow-state.md:31`, `AMENDMENTS.md:41`). Plan a `test_r<N>_` test for every R in the tasks before Phase 7.
- xfail counts as skipped (`coding-flow-state.md:34`). Use no xfail or skip.
- The new file's 60 s budget had to be watched across tasks (`:28`). Set a share per task.
- Each new `KINDS` entry needs its `docs/UI.md` row in the same commit (`plans/paper-lists/AMENDMENTS.md:3`).
- A new test once forbade a behaviour the brief needed; the new code gave way (AMENDMENTS 7).
- An engineer edited a test file by script, against Edit/Write only (`REPORT.md:28`). Say so in dispatches.
- Docker was running on the build Mac (`coding-flow-state.md:20`); the brief says to quit it.
- Neither build needed the leak or real-time forks (`paper-stage/REPORT.md:47`, `paper-lists/REPORT.md:51`).

## Risks and traps

1. **Sheet conflict** (STOP above). It needs a ruling.
2. **Paper-only field name.** `test_paper_stage.py:1204-1205` compares every dataclass field of posted requests and excludes only `pre`, `warm`, `data`; `compare=False` does not exempt a field. A field filled only in the paper look must be named `data` (excluded), or this older test fails, and it is not under row 5. The same test also needs both looks to post the same sequence of requests, so an extra paper-only post in `one_evening` would fail it.
3. **60 s against 16 scenes x 2,000 pictures** (32,000 pictures, plus the other listed cases). At an assumed 3 ms a picture that is about 96 s. Per-picture times on the Mac are not known. `plans/paper-engine/design/COSTS.md:82-101` gives make-plus-first-picture guesses up to 1.4 s (no machine comparison checked). Measure early; this may decide how the memory test is built.
4. **Total run time.** The new file (up to 60 s) on top of 386 s leaves little margin under 9 min on a loaded Mac, and V1's `LIMIT_S = 600` and `timeout_s = 780` should be re-checked.
5. **Shared helpers.** Changing `open_rose`/`rose_on` for row 5 also changes `test_paper_lists.py`. V2's AST comparison must cover both files and any changed helpers, and REPORT.md lists each.
6. **Art packs and HOME.** `gallery` reads home art first (BRIEF.md:100-102): every scene test needs an empty HOME, as the brief's HOME rule says.
7. **Owner's lists in today's look.** Once new names are accepted, a list such as `["drive"]` must not reach `viz.make_scene` (BRIEF.md:99). No existing test covers it; "both looks" needs one.

Not verified: anything that needs a run (which of the row-5 candidates fail, per-picture times, the 9,368 count), and `render.py`'s own comparison limits.
