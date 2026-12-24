# paper-stage discovery: made-ahead work, tests, checks, tools, docs

Every path below is under `/Users/drayensor/dev/gizzstream/`. Nothing was run or changed. "Verified" means read in the file; assumptions are marked. Short names: PE = `test/test_paper_engine.py`, VAL = `plans/paper-engine/validation/`.

## Brief claims checked

| Claim (`plans/paper-stage/BRIEF.md`) | Found | Where |
|---|---|---|
| `PaperRenderer` (30 a second, `ui-push`), `Frame.packed`, `core.to565`, `ui_look.py`, `ui_demo.py --look paper` (l.86-88) | holds | PE:2139-2142; `papermoon/core.py:178`; `tools/ui_demo.py:91,295-300` |
| REPORT.md answer 3 shows the pattern (l.88) | holds (code block seen, not re-read) | `plans/paper-engine/REPORT.md:35` |
| `papermoon/` equals the delivered code but for one listed line; same files, same line count (l.98-99) | holds | PE:182-210 |
| Today's renderer equals a frozen copy (`test_r2_...`) (l.99) | **differs in kind**: it compares the tour's output (boxes, bytes, light), not the source. The blob hash pins only the fixture | PE:35-38, 157-172 |
| `ShowView` (`screens.py:49`) has `sbd`, `mtx`, no class, no card flag; `states.Tape` the same (l.114-115) | holds | `ui/screens.py:48-67`; `ui/states.py:89-108` |
| `Builder` on `ui-prebuild`; `SceneWarm`; `App.warm_scene`, `App._warm`, `pre_for`, `pre_ahead` ask (l.116-117) | holds | `ui/prebuild.py:219-387`; `ui/app.py:311-357` |
| Reuse `suite.py`, V1, V2; starting point from git; no commit id (l.32-34) | holds for V2 (merge-base). V1 has a hard-coded count measured at 23cd9d8 (`BASE_TESTS=8016`), to be re-measured | VAL/v2-only-allowed-files-change.py:75-81; VAL/v1-paper-engine-tests-pass.py:29 |
| "The two test files of build 1 run with the late files" (l.35) | **differs from today's script**: only `test_paper_engine_edges.py` runs late; `test_paper_engine.py` is `NEW` and runs alone in a third stage. The copy gets this by renaming `NEW` and keeping PE out of `SECONDS` | VAL/suite.py:28, 36-45, 74-90 |
| The two full-suite commands (l.36-39) | consistent: `test_archivary.py` is skipped by conftest; python path matches the suite's | `test/conftest.py:254-273`; VAL/suite.py:25 |
| Add no file under `test/reference/`: older tests pin the list (l.47) | holds (exact 111 + 12 files; no other png anywhere) | PE:380-385; `test/test_artists_fixes.py:270-296` |
| `ALLOWED_LINES` allows one-for-one line replacement (l.48) | holds; each replaced line must occur exactly once | PE:182-210 |
| `tools/` is releasable (l.181) | holds, but `tools/papermoon/` is pinned file for file (see item 2) | PE:388-402 |
| Known leak of `test_ui_polish.py` (implied by the split at l.36-39) | holds: its `app.main` test stubs `apply` and `load` but not `theme.set_listed` | `test/test_ui_polish.py:210-245`; REPORT.md:24 |
| After-merge H1-H4, no `owner-step:` (l.20-27) | brief text; differs from build 1's `plan.json`, which has `kind: human` H1-H3 | VAL/plan.json |

## 1. Made-ahead work (`timemachine/ui/prebuild.py`)

**Builder (l.309-387).** A `queue.Queue`, strictly FIFO, one job at a time (`self._job`). No priority and no removal.
- `queue(prebuilt, view=None)` (l.321): calls `want_text` if a view is given, clears `finished`, puts, and starts the daemon thread `ui-prebuild` once.
- `step()` (l.336): a cancelled job or one with nothing missing is marked finished and skipped. One frame per step, with `ctx={"view": p.view}`. Cancelled during a build: its frames are cleared. An exception logs the type only and abandons the job. `finished` is set when no frames are left.
- `_run` (l.375): nice +10 on Linux only, `YIELD`=0.005 s between frames (l.36-37). `stop(timeout=2.0)` (l.364) marks only the current job finished.

**What a new job must offer** (from how `step` uses it): `cancelled`, `finished` (a `threading.Event`), `missing() -> list[int]`, `build(i, ctx)`, `frames` (has `.clear()`), `view` (may be None), `kind` (for the log). `cancel()` and `take()` are for the owner, not the Builder.

**Existing jobs.** `Prebuilt` (l.98-216; unknown kind raises `ValueError`, l.106-108). `SceneWarm(show, step, name)` (l.219-269): `ready`; `take()` gives the result once, None before finished, after cancel or on failure; `cancel` sets the flag first, then clears. `ArtWarm(collection)` (l.272-306).

**Dropping.** `job.cancel()` sets a flag; the Builder skips it when reached. A single long `build` cannot be interrupted.

**Who submits, and when (`ui/app.py`).**
- `_holder` (l.320-335): one holder per kind; another show's holder of that kind is cancelled.
- `pre_for` / `pre_ahead` (l.311-318): called from `states.py:1269,1274`.
- `_warm` (l.343-357, from the inbox at l.465): cancels other shows' holders, queues the Landing holder, then `ArtWarm`.
- `warm_scene` (l.337-341): passed as `warm_for` (l.262-263); the holder travels in `Ambient.warm` (`anim.py:694`, `compare=False`) and is taken at `anim.py:581`; the controller cancels unwanted ones (`states.py:1310`).
- `app.main` builds `Builder(display.rotation)` (l.1380); `App.stop` stops it (l.1265).

## 2. Tests that pin what this build may touch

**May `render.py` / `push.py` change? Yes.** I found no source-text pin on either. The pins are behavioural:

| Pin | Breaks if | Where |
|---|---|---|
| `test_r2_the_tour_sends_the_same_blocks_and_light` | today's `Renderer` sends one different box, byte or light value on the demo tour, at rotation 90 or 270. The frozen copy imports the live `anim`, `screens`, `viz`, `display` (fixture l.20-21), so changes there move both sides and are judged by the other tests | PE:162-172 |
| `test_r15` defaults | `render`'s `TIERS`, limits, `STEPS`, `_Tiers` move; `PaperRenderer` steps (30,20,15,10), fastest 30 | PE:1038-1096, 2139-2142 |
| `test_r3` | a paper push is not the whole panel | PE:1812-1829 |
| `test_r14` hold bar | `PaperRenderer` draws anything but `screens.hold_bar` (17 rows) over the tests' `Packed` requests, or rows below 17 change | PE:815-823, 862-942; edges:51-61 |
| demo-tour equality | `PaperRenderer` ends a tour beat on another picture than today's | `test/test_paper_engine_edges.py:35-48` |
| `test_r1_todays_look_never_loads_the_second_way_of_sending` | in look `now`, any `timemachine.ui.push` or `ui.papermoon*` module gets imported | PE:2614-2703 |
| `test_r19_the_paper_look_starts...` | threads after start plus `_load` are not exactly `ui-push`, `ui-renderer` (a job queued at load starts `ui-prebuild`) | PE:2706-2712 |
| `test_r1_main_makes_the_renderer` | `app.main` passes the renderer other kwargs than `on_error`, `on_shown`, `on_slow_scene`, or other positionals | PE:2559-2564 |
| `test_r19_load_freezes_memory` | `_load` posts anything besides ip, input, loaded (plus the freeze) | PE:2578-2592 |
| `test_restart__main...` | `main` in look `now` needs more of the Display, board or Builder than the stub gives (`rotation`, `start`, `stop`) | `test/test_ui_polish.py:210-245` |
| `test_wifi__main_builds_the_real_setup_factory` | `main` no longer calls `App(..., make_wifi=wifi_setup.make)` by that name (AST) | `test/test_ui_app.py:3800-3806` |
| `import_bound` | a ui file other than `app.py`/`adapters.py` imports, at module level, anything outside ui, stdlib, numpy, PIL (`showdata` only in `text.py`); any import of `livemusic` | `test/test_ui_app.py:3571-3677` |
| menus bound | `menus.py`/`optionsfile.py` leave their bound; `states.py`, `menus.py`, `screens.py` import `timemachine.wifi` | `test/test_ui_menus.py:18-75, 3309-3317` |
| `test_r13_every_place_that_sets_the_dials_date_is_known` | the count of `.set_date` references per function in `states.py` changes (AST) | `test/test_favorites.py:3996-4010` |
| `test_r5_..._the_flag_is_the_last_field` | `fav` is no longer the **last** field of `ShowView` | `test/test_favorites.py:2960-2962` |
| screens wiring | a file outside `timemachine/ui` imports `screens` or `text` | `test/test_ui_screens.py:796-819` |
| `papermoon/` | any added or removed file (29 pinned), any line outside `ALLOWED_LINES`, a new outside import | PE:182-245 |
| `tools/papermoon/` | any new or edited file (7 `.py` with listed edits, 5 data files) | PE:388-402 |
| `settings.py` | it contains the text `papermoon` | PE:586-604 |
| docs | `docs/UI.md` loses a `GZ-D-047`..`051` line or the `look`/`paper_fps` settings rows | PE:2718-2725 |
| `ui_demo.py` | `--look` output lines, class names or `renderer._drawn` change | PE:2731-2758 |

`test_wifi_packaging.py:32` requires every package folder in `setup.py`; a new module `ui/paper.py` adds none.

**Two more fields with defaults: yes, with placement.**
- `ShowView`: they go **before `fav`**. `states._view` passes 12 positionals up to `tapes`, then `mtx=`, `fav=` (`states.py:936-938`), so inserting after `bands` is safe.
- `Tape`: append after `savable` (`states.py:108`); `app.py:773-776` builds it with 13 positionals.
- Assumption, not checked: no older test compares a loader-built `Tape` or a posted `ShowView` for equality in a way that a filled `kind`/`saved` would upset.

## 3. Test rig

**The join already exists.** `test/test_ui_app.py:629-647` drives `App` through a real renderer on the fake clock and fake panel. It goes through `app._Poster` (`app.py:66`, `260`):

```
make_app(renderer, clock, builder=None, settings=None, **over)   # test_ui_app.py:610, never started
open_dial(app); select(app)                                      # :620, :625
app.handle(InputEvent("press", "select", app.clock(), app.controller.screen))
```

For the paper look, `PE.Stepped(push.PaperRenderer, 90)` (PE:87-118) gives `.clock` (conftest `FakeClock(1000.0)`, seconds), `.panel` (`FakeBlockST7735R`), `.display`, `.light`, `.problems`, `.renderer`, `.run(seconds)`, `.play(beats)`. It is never started, so `ui-push` does not run and sends are synchronous. Then `make_app(stepped.renderer, stepped.clock, builder=..., settings=...)`.

- **Read the panel:** `stepped.panel.picture` is (128,160) big-endian RGB565 (`conftest.py:125-131`). `core.from565(picture)` (`core.py:185-189`) gives the RGB that `core.panel` makes, so a reference PNG compares directly.
- **Builder:** `NoBuilder` (`test_ui_app.py:591-607`) records holders and never builds; a test can call `job.build(i, ctx)` itself. The real `Builder.queue` always starts the thread.
- **Controller alone:** `MenuRig` (`test/ui_fakes.py:247-315`; `event`, `press`, `turn`, `hold`, `after`, `go_to`, `start_show`, `run`) makes its own `RecordingRenderer` and bypasses `_Poster`, so it cannot test ruling 13. It suits "today's posted requests are the same".
- **Two clocks:** `ui_fakes.FakeClock.advance` takes milliseconds (l.45); `conftest.FakeClock` (l.43-57) and `ui_fakes.AppClock` (l.129-144) take seconds.
- **Timers:** `Stepped.run` steps only the renderer. Controller timers (venue 0.25 s, idle 30 s) need app ticks or `ctl.step` interleaved.
- **Real threads or time:** the `live` fixture (PE:2178-2262) and tests using it, `test_r16_thirty_a_second` (PE:2481-2492, needs 27 or more), `edges:133-147` (under 1.45 s). The new file must use the fake clock. The `no_ui_thread_left` autouse fixture (PE:46-54) applies only to the two paper-engine files.
- **Sample data:** load `tools/papermoon/samples.py` through `PE.load_file` (PE:57-66); it has `screens()`, `more()`, `gd()`, `YEARS`, `MAY77`.

## 4. Validation pattern

**`suite.py`** (VAL): `LEFT_OUT=test_archivary.py`, `GROUPS=3`, `PYTHON=~/.venvs/gizzstream/bin/python` (l.22-35). It checks tools (l.53; unevaluable is exit 2), splits all test files except `LEFT_OUT` and `NEW` (l.74-90): files with a time in `SECONDS` go to 3 parallel groups; the others, and unknown ones, run later in one process (comment l.43-45: showdata, artists_fixes, art_packs, ui_app, ui_menus, sonos). Each pytest gets its own HOME and TMPDIR, `no_network`, `count_collected`, `--junitxml` (l.93-107); a cut group is detected (l.132-157); `save`/`load` serve the planted pass (l.203-215); `requirement(name)` reads `test_r(\d+)_` (l.231). `test_ui_polish.py` is in `SECONDS`, so it shares a group although it leaks.

**V1:** `REQUIREMENTS`=1..25,27, `NAMED`, `NEW_FILE_SECONDS=30`, `LIMIT_S=540` (l.29-36). Runs groups, late, then `NEW` alone. Fails if no test passed from `NEW`, a numbered or named test is absent, anything fails or is skipped, older tests number under `BASE_TESTS`, a run is cut, the new file takes too long, the network is tried, or an exit code is bad (l.58-107).
CLI: `[--keep-cases FILE | --cases FILE --add FILE]`.

**V2:** base = merge-base of HEAD with `origin/main`, then `main` (l.75-81). Files come from `git ls-files` cached plus untracked. Checks: 123 new pictures present and equal to the design; older `test/` files equal to base except `test_artists_fixes.py`; design folder as listed in `v2-design-files.json`; frozen render fixture; `OUT_OF_SCOPE` (states, menus, screens, scenes, records, overlay, prebuild, classic files, wifi, bin) and other plans' folders unchanged; in `app.py` only `main` and `App._load` differ; `display.py` and `ui/__init__.py` docstring only. `--planted FILE` overlays blob ids.

**To change for paper-stage** (brief l.32-35; assumptions where the brief is silent):
- suite: `NEW="test_paper_stage"`, tmp prefix `gizz-paper-engine-`, PE stays out of `SECONDS`.
- V1: names, requirement numbers, `NAMED`, `NEW_FILE_SECONDS` 60, `BASE_TESTS` (needs a run at base; must include build 1's tests), `v1-base-cases.json` (regenerate at base with `v1-...py --keep-cases <file>`), `v1-planted-additions.json` (hand-written `{"passed": {file: {name: seconds}}}`), the before signature.
- V2: no new pictures, so `NEW_PICTURES` and the before signature `"123 of 123 new pictures are missing"` must be replaced; `states`, `prebuild`, `screens` (two fields) leave `OUT_OF_SCOPE`; the `app.py` and `CHANGED_TEST` rules change; `v2-planted-pass.json` is redone. V2 only reads `v2-design-files.json`; I found no generator for it.
- `plan.json`: no `kind: human` checks; H1-H4 become `after-merge:` lines in the spec.

`VAL/plan.json` in full: the report quoted it word for word; it is not repeated here. Read `plans/paper-engine/validation/plan.json` (V1 timeout 720 s, V2 timeout 30 s, H1 to H3 `kind: human` with `look_at` and `pass_when`).

## 5. Reference pictures and docs

**Comparison today.**
- `test_r22_every_picture_redraws` (PE:450-454) runs `tools/papermoon/render.py --compare` and expects exactly `123 compared, 0 differ` and `44 strips without a reference skipped`. It requires raqm (`ui_samples.raqm_problem()`, `ui_samples.py:19-37`).
- `render.difference` (l.52-56): RGB, per 128-row slice; fails if a channel mean is 2 or more, or 10 or more pixels differ by over 24 (l.94). `ui_samples.compare` (l.54-61) has the same limits.
- References are RGB PNGs of `core.panel(...)`, that is, RGB565 expanded back to RGB (`core.py:192-194`).
- A state's name is the file name: `test/reference/papermoon/screens/<name>.png`, from `samples.screens()` and `samples.more()` (`render.py:37-42`). Strips are in `anim/`.
- Dial states: `S04a`-`S04h`, `S15`, `S25b`, `S25c`, `M17` (also `S25g2`, `M16`, `S25i`, `M19` over a Dial). Playing states: `S06a`-`S06f`, `S07a`-`c`, `S25a`, `S25g3`, `M20`-`M23` (`S06g`, `S25j`, `M18` holds).

**Stale docs.**
- `docs/UI.md`: 17-18 ("is being built beside this one"); 30-55 file table has no paper module (44-45, 51); 68 load rule; 589-600 two ways of sending, 627-641 `Ambient`/melt, 688-699 tiers and pushing (check wording); 973-1005 threads and pre-built work; **1064-1071 "What exists so far... No request calls it yet" is stale**; 1099-1112 add GZ-D-052 and any new ones (from 057).
- `docs/ARCHITECTURE.md`: **225 "Its screens are not wired to any request yet" is stale**; 31, 66, 73, 221, 227-229 need the paper runs and jobs.
- `docs/CODEMAP.md`: **69 "no request calls it yet" is stale**; 41 `ui/ (21)` count and its file list, 62 (`prebuild.py`), 125 and 142-147 (`test/ (270)`, add `test_paper_stage.py`), 194-199 plans list, 6 root count.
- `docs/CONTEXT.md`: **64 "with the switch on it still shows today's screens" is stale**; 76 "The points above describe today's look" (check).

## Traps (for the architect to settle)

1. **Today's look must not load `papermoon` or `push`.** `app.py`, `states.py`, `anim.py`, `render.py`, `prebuild.py`, `screens.py` must not reach them, directly or through `ui/paper.py`, at module level (PE:2698-2703).
2. **Builder is FIFO.** In the paper look today's Landing/Opening/Closing holders, `ArtWarm` and `SceneWarm` are still queued (`app.py:311-357`, `states.py:1269-1310`) unless the look stops them, and would sit ahead of the stage job due at 0.45 s of flight.
3. **A long job cannot be interrupted**, and `stop()` marks only the current one finished. A consumer must not wait on `finished`.
4. **Which hold bar** must be chosen by a property of the paper run, not by "renderer is paper" or "frame is packed": the older tests use packed test requests on `PaperRenderer` and expect the 17-row bar (PE:862-942).
5. **`fav` stays the last `ShowView` field.**
6. **New `set_date` calls in `states.py` break an older test** (`test_favorites.py:3998-4010`).
7. **Matching a reference through the controller needs exact time and data.** Samples fix `t` (`playing(G, 4.0)`), mid-motion values (`roll=("8",0.5,1)`, `lamp=0.38`), invented years and day sets, `tapes=9`, `kind="sbd"` and odd bands (`samples.py:154-595`). The rig must set the clock and snapshot to these, or list the state in REPORT.md (brief l.46).
8. **Process-wide state.** Names, gels and artists leak (`theme.set_listed`, overrides, `looks.OWN`; PE:2498-2508 restores some). `main` sets the switch interval and `_load` calls `gc.freeze`. The new tests must reset what they read and restore what they set; the brief's first command runs everything in one process.
9. **Reference checks need raqm**, and HOME should be isolated as `render.py:24` does.
10. **`tools/papermoon/` and `ui/papermoon/` take no new file**, so helpers go in `ui/paper.py` or the new test.
11. **60 s and no real time** for `test_paper_stage.py`: PaperRenderer drawing on the Mac costs real seconds, so sweeps over 500 shows, 1,000 posts and 60 s loads need care. Cost not measured.
12. **`BASE_TESTS` and `v1-base-cases.json` need a run at the base** (executor or validator); I could not measure them.
13. Not verified here: the renderer and controller line references in the brief (other discoverers' areas), and `prebuild.text_key`'s handling of new `ShowView` fields.
