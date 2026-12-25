# Discovery: area "tests" (mason:discoverer, read-only; no test or check was run)

Paths are relative to /Users/drayensor/dev/gizzstream. Tree = main at 3b40aad. "Would fail" means predicted from reading the code.

## Brief claims checked
- `look` is `paper` only for that exact text; `load` returns plain `Settings()` early: confirmed (timemachine/ui/settings.py:185-197, 209-212). Class default "now": confirmed (:52). `save` never writes `look`/`paper_fps`: confirmed (:264-267).
- `settings.look` asked at `app.main` (timemachine/ui/app.py:1411), `App.__init__` (:262), loader (:588): confirmed.
- `ui_look.py` imports nothing of the package; `now` takes `look` and `paper_fps` out: confirmed (tools/ui_look.py:98-100).
- Many older tests make `Settings()` and expect today's look: confirmed (`make_app`, test/test_ui_app.py:610-617).
- Six colors repeated by hand, held equal to ui/theme.py at test_wifi_web.py:417: confirmed (timemachine/wifi/web/layout.py:9-14).
- `_restore` calls `seek_to` at once for the jack: confirmed (app.py:1036-1039). `NO_AUDIO = 20.0`: confirmed (ui/states.py:32; used :656, :658).
- "Older tests pin that list" (test/reference): confirmed (test/test_artists_fixes.py:289-296).
- "They find their starting point from git": differs. Only V2 does (merge base, v2 script :89-95). V1 has a hand-written `BASE_TESTS` and uses no git. Neither holds a commit id.
- Base count 9,668: consistent with build 4's final run at f4ca3c8 ("9668 tests passed"); not checkable at 3b40aad without running.
- "Test files of builds 1 to 4 run with the late files": holds for builds 1-3 (absent from `SECONDS`, suite.py:32-38). Build 4's two files are run apart by name today (`NEW`, `LONG`); they fall to "late" once those names change.

## 1. Older tests whose claim becomes false

**Missing/unknown `look` is today's look**
- test/test_paper_engine.py:507-515 `test_r17_the_look_is_paper_only_for_that_exact_text`: `assert loaded.look == look and len(logged) == lines and all("look" in line ...)`. Rows `{}`, `"Paper"`, `"paper "`, `True`, `None` expect `"now"`.
- test/test_ui_app.py:2604-2611 `test_settings__defaults_for_a_missing_file`: `assert got == ui_settings.Settings(visuals=True, ..., bands={})` (bare class says "now").
- test_ui_app.py:2614-2620 `test_settings__a_broken_file_gives_the_defaults_and_one_log_line`: `got == ui_settings.Settings()`.
- test_ui_app.py:2623-2630 (wrong types): `got == ui_settings.Settings(seen_dial_hint=True, brightness=0.5)`.
- test_ui_app.py:2773-2789 (unreadable file): `assert loaded == ui_settings.Settings()  # the defaults`, plus an exact log list.
- The last four assert it through whole-object equality, not by name. A missing or broken file must still log exactly the lines it logs today (no extra look line).

**`ui_look.py now` takes the key out (and the mirror rule for `paper`)**
- test_paper_engine.py:631-649 `test_r24_paper_and_back_keeps_every_other_key_in_its_order`: `assert list(json.loads(path.read_text())) == ["visuals", "zz", "brightness"]` (:645). Printed lines at :638/:646 ("look: now -> paper" / "paper -> now"); the start value "Paper" counts as old "now" today (tools/ui_look.py:93).
- :652-659 `test_r24_with_no_file_paper_makes_one_and_now_does_not`: `main(["now",...])` then `assert not path.parent.exists()`; `json.loads == {"look": "paper", "paper_fps": 1}`; printed `"look: now -> paper"`.
- :662-668 `test_r24_a_linked_file_stays_a_link`: `json.loads(real.read_text()) == {"look": "paper"}`.
- :707-711 `test_r24_a_refused_restart_exits_1_with_the_file_written`: `json.loads(...) == {"look": "paper"}`.
- :691-704 (cannot read or write, file "{}") should survive only if `paper` still writes; check.
- The brief's fork table names only the `now` half. The `paper`-removes-key assertions follow from ruling 2 but are not in its list.

**A load is given up after 20 s** (literal or implied)
- test_ui_app.py:475-485 `test_flow__20_s_with_no_audio_...`: `rig.after(19)` travel, `rig.after(1.5)` cantplay (the name says 20 s).
- test_ui_app.py:2520-2527 `test_notices__couldnt_play_is_never_timed_...`: `rig.after(20.5); assert rig.ctl.state == "cantplay"`.
- test/test_show_end.py:831-837 `..._gives_couldnt_play_at_20_seconds_...`: `advance(10.0)` then cantplay. The other 10 s is the fake jack's `PLAY_WAIT` moving the app clock (:88-97).
- test_show_end.py:1160-1168 `test_a_tour_show_that_never_starts_gives_couldnt_play_...`: same shape, `StuckJack`.
- test/test_paper_stage.py:3110-3118 `..._gives_up_after_twenty_seconds_...`: `advance(19.0)` travel, `run(1.0)` cantplay.
- test/test_paper_lists.py:2013-2024 `test_r14_boot_and_cant_play_reach_the_panel_...`: `box.run(21.0); assert ... == "cantplay"`.
- test/test_this_day.py:920, 938 use `states.NO_AUDIO` and adapt by themselves (comments at :922/:940 say "20 s").
- Every other "cantplay" test found gets there by `on_player_error`, not by time.

**Page colors equal ui/theme.py**
- test/test_wifi_web.py:417-422: `assert getattr(layout, name) == getattr(theme, name)` for all six, and `layout.hexcolor(getattr(theme, name)) in page`. Nothing else in test_wifi*.py pins a color.

**A switch to the jack is one `seek_to` and a `play`**
- test/test_ui_menus.py:1457 `assert sp_calls(w, "jack") == [("insert", w.source), ("seek_to", 2, 42.0), ("play",)]`.
- :1496 `== [("stop",), ("seek_to", 2, 42.0), ("play",)]` (room cannot be reached).
- :1509 `sp_calls(w, "jack")[-2:] == [("seek_to", 1, 7.0), ("play",)]` (room fails to load).
- test/test_fix_pack.py:730 `("seek_to", 4, 42.0) in sp_calls(w, "jack")` (membership only, same rig).

**Rigs that the new restore may break without any claim being false**
- `SpJack` (test_ui_menus.py:1155-1190) has no `get_prop`/`_set_property` and raises `SpMissing` for anything else. It serves the four tests above and `sp_world` users (test_paper_stage.py:231-270, test_fix_pack.py:702).
- favorites `Jack` (test/test_favorites.py:4516-4551): props have no `"duration"`, so `get_prop` raises KeyError; switch tests at :4589, :5215, :5242, :5285.
- If a fake never reports a duration, the wait runs out and by ruling 8 there is no seek, so the `seek_to` asserts fail. Fixing the fake is a rig change.
- test_show_end.py:735-752 (`GdJack`, duration 200, same track) asserts `clock()-1000 <= PLAY_WAIT*len(waits)` (:710-713). A restore that advances the app clock when duration is already known would break it.

## 2. Tests that need today's look and do not ask for it

- test_ui_menus.py:1815-1824 `test_visuals__the_choice_is_saved_and_the_other_keys_of_the_file_stay`: writes `{"visuals": True, "brightness": 0.5, "keep_me": [1,2]}`, then `th_make_app(..., settings=settings.load(...))`. It would build a paper app. Fix in rig: add `"look": "now"` to that file. This is the only App built from `load` found without a `look`.
- test/test_artists.py:1501-1537: two tests run real `app.main` with an empty HOME and a board that raises. Unaffected if the trial runs after the board is made; if it runs earlier, they load the paper code in-process (`push.prepare` sets the switch interval to 0.0005 process-wide).
- test_favorites.py:4455-4479 and test/test_ui_polish.py:210-251 replace `load` with `lambda known: Settings()`: unaffected while the class default stays "now".
- `make_app` (test_ui_app.py:610; `th_make_app` test_ui_menus.py:113-120 wraps it) passes `settings or Settings()`: unaffected. There is no conftest fixture for HOME or ui.json.
- Other `load` callers read only bands, art, tour or other keys (test_art_packs, test_this_day, test_viz_scenes, test_paper_scenes): unaffected.
- tools/ui_demo.py does not read ui.json; `--look` defaults to "now" (:91-92): unaffected.
- tools/art_pack.py `sheet` already defaults to paper; older today's-look tests pass `--look now` (test_art_packs.py:1394, 1419).
- `MainRun` (test_paper_engine.py:2511-2556) gives `main` a `Display` stand-in with only `rotation = 90` and stubs `push.prepare`. A trial that uses the Display object would raise there, fall back to "now", and fail `test_r1_main_makes_the_renderer...` and `test_r19_main_prepares...` (:2559-2575, which also wants `prepare` called exactly once).

## 3. Rigs for test/test_paper_release.py

Sharing is by plain import between test modules.
- **Stepped renderer**: `Stepped(push.PaperRenderer, 90)` (test_paper_engine.py:87-118): FakeClock, fake panel, no threads, `.run(seconds)`, `.problems`.
- **Whole box**: `Box(**settings)` (test_paper_stage.py:618-662): App + paper renderer + `HandBuilder`; `run`, `turn`, `press`, `hold`, `play(iso)`, `panel`, `shown`. Around it: `box_on_dial` :2809, `pick` :2818, `unslept` :1899, `Paper` :584, `Desk` :1243, `looks_app(look)` :1152.
- **App only**: `make_app(RecordingRenderer(), AppClock(), ...)`; `AppClock.sleep` advances without waiting (test/ui_fakes.py:129-144).
- **Slow sound**: `TimedJack(clock, start_after)`, `Rig`, `slow_rig(tmp_path, seconds, tour=...)` (test_show_end.py:73-97, 124-175, 581-583).
- **Real `seek_to`**: `jack_with_real_seek_to(monkeypatch)` (test_ui_app.py:1538-1543; records `GD.time.sleep`) and `GdJack` (test_show_end.py:654-684; a wait with no limit fails). Both report duration 200; a None-for-N-seconds duration needs a new fake. conftest's `FakeMPV` accepts only `loadfile`. GD.py:310-332: `seek_to` sleeps 5 s when the track differs, and compares with `duration` without a None check.
- **ui.json and tool**: `ui_json`, `loaded_with_log`, `look_tool` (test_paper_engine.py:491-504, 625-628).
- **app.main**: `MainRun` (:2511); fresh-interpreter `START_PROBE` + `starts` fixture (:2612-2712), which reports `sys.modules`, threads, switch interval, `gc.get_freeze_count`, renderer class.
- **papermoon never loaded**: that subprocess, or test_paper_lists.py:298-321, or `test_r1_todays_look_never_loads_the_chooser` (test_paper_scenes.py:463). In-process `sys.modules` checks are useless once any earlier test loaded it.
- **Today's references**: `ui_samples.SCREENS`/`STRIPS`, `REFERENCES`, `compare`/`compare_strip` (test/ui_samples.py:24-70; mean < 2, < 10 clearly different pixels; needs raqm). test_ui_screens compares draw functions directly, with no settings involved.
- **Leaks and clean-ups**: `no_ui_thread_left` (test_paper_engine.py:46-54, import to get it); `process_state` :2498-2508 (switch interval, `looks.OWN`); `empty_home` (test_paper_scenes_long.py:25-31: HOME + `artpack.clear()`); `overrides_reset` (test_ui_app.py:2589-2594); `theme.set_listed(None)` (test_artists.py:87-93); conftest autouse covers only screenshots and `os.system`. `gc.freeze` leaks if the real loader runs in paper: patch `push.freeze_memory` (test_paper_engine.py:2578-2592).

## 4. Build 4's checks (plans/paper-scenes/validation/)

| File | What it does |
|---|---|
| plan.json | contract mason-validation/1. V1 (timeout 1380), V2 (30), H1-H4. Each V has `before` (expect fail + signature) and `pass_control` (planted pass) |
| suite.py | three parallel pytest groups (`SECONDS` table), then all other files in one process; reads JUnit XML; own HOME/TMPDIR; a group with fewer results than collected is "cut" |
| v1-paper-scenes-tests-pass.py | runs suite, then `NEW` alone, then `LONG` alone; a passing `test_r<n>_` per requirement; no fail/skip/xfail/network; older count >= base; time limits |
| v2-only-allowed-files-change.py | git merge base of HEAD with origin/main else main; only listed files change; AST comparison of older tests; today's numbers and texts kept |
| no_network.py, count_collected.py | pytest plugins: refuse and log non-local sockets; write the collected count. Nothing build-specific |
| v1-base-cases.json | `{"collected": 9368, "other": [], "passed": {file: [names]}}`, produced by V1 `--keep-cases FILE` run at the base (before new files exist) |
| v1-planted-additions.json | fake passing `test_rN_planted` for the two new files |
| v2-planted-pass.json | `files`: new file texts plus `[old, new]` replacements laid over the base; each `old` must occur exactly once |
| ../validation.listing | sha256 of the nine files |

The dry run runs each V's `before` (V1: "V1: no test passed from test/test_paper_scenes.py"; V2: "V2: 3 of 3 new files are missing") and its planted pass (V1 `--cases base-cases --add planted`; V2 `--planted file`). V2 reads release lines from env `MASON_RELEASES`.

**To change for paper-release**
- plan.json: `feature`; both titles (R numbers, file name, 9368, "4.10"); script paths and V1 file name; before signatures (file name; "N of N" = length of `NEW_FILES`); pass-control args; timeouts; H1-H4 texts.
- suite.py: `NEW = "test_paper_release"`, drop `LONG` (also :28, :39-42, :79); temp prefix `gizz-paper-scenes-` (:138). Add nothing of builds 1-4 to `SECONDS`.
- V1: docstring and messages; `BASE_TESTS` (:33, re-measure); `STAGE`/`FUNCTIONS` (:34-35, 175 and 178; re-count); `MAY_CHANGE` (:36-43: every case of each test in item 1, with case counts; it is keyed to one file, `STAGE`, at :114, so it needs a per-file form, and renamed tests must be covered); `REQUIREMENTS` (:44); `NEW_FILE_SECONDS` 60 (:49); `run_suite`'s `(NEW, LONG)` loop (:61); `LIMIT_S` (:50). `NAMED` entries still exist.
- V2: docstring; `NEW_FILES` (:44, `test/test_paper_release.py` plus any new ui module the spec names); `MODIFIED` (:45-46: layout.py, settings.py, app.py, states.py, paper/trip files, tools/ui_look.py, README.md, docs, each changed older test); `OWN_PLAN` (:47); `STAGE_HELPERS`/`STAGE_TESTS`/`SHEET_TESTS` and `test_faults`/`without_look` (:49-61, :206-241, :268-314: per-file lists for all changed tests and rigs, including `SpJack` and favorites `Jack`); `SCENES_FREE`.
- **Trap**: V2 `NUMBERS` (:63, :323-328) requires every top-level number of states.py, anim.py, app.py, settings.py to keep its value, so `NO_AUDIO` 20 -> 60 fails unless exempted. `TEXTS` (:329-331) fails if today's wording in states/anim is reworded.
- **Trap**: every anchor in the planted-pass file must occur exactly once at the new base; `MODIFIED` paths must exist at the base.

**Traps recorded by build 4**: AMENDMENTS.md records none about these checks. REPORT.md:23 says the first long command had to be split, the memory test run third, to stay under 9 minutes. coding-flow-state.md:15/18: the base count was measured by the second architect dispatch; dry run 7.5 min.

## 5. Suite split, timing, pins

**Split**
- Brief's two commands: all of test/ but test_ui_polish.py in one process, then test_ui_polish.py. Build 4 needed three: 447 s, 4 s, 66 s (test_paper_scenes_long.py third). The 447 s first part plus up to 60 s of the new file is about 507 s of the 540 s limit. Plan on three commands at least.
- V1's final run: older files 224 s (3 groups + late), scenes 39 s, long 62 s. In paper-release both paper_scenes files join the late process, so "older files" is about 325 s (estimate) against `LIMIT_S` 750.
- Slowest, seconds: test_favorites 68, test_paper_scenes_long 62, test_updater 55, test_paper_lists 40, test_paper_stage 40, test_paper_scenes 37, test_ui_engine 27, test_paper_engine 22, test_viz_scenes 16, test_artists_fixes 13.
- Timing-sensitive (plans/steady-tests/BRIEF.md, untracked): test_showdata.py:569, test_updater.py:418/:430, test_ui_app.py:1337/:1348, test_artists_fixes.py:166; also real limits in art_packs, best_tape_app, favorites, sonos, ui_menus, ui_screens, viz_scenes, wifi_setup, wifi_web.

**Pins a change could trip**
- test/reference: sha256 of 73 pictures and "no other picture appears" (test_artists_fixes.py:270-296); delivered papermoon names (:277-278; test_paper_engine.py:380-385, 482-485); exact `ui` screen and strip names (test_ui_screens.py:546-560).
- test_paper_engine.py: 29 papermoon modules :194-211; setup.py packages/fonts :248-266; tools/papermoon file names and contents :388-395; `ui_look.py` imports stdlib only :718; settings do not import the drawing code :603.
- New module directly in timemachine/ui/: `import_bound` (test_ui_app.py:3571-3641) allows module-level imports of stdlib, numpy, PIL, timemachine.ui only (app.py, adapters.py exempt; text.py may load showdata). No test found pins the list of ui modules or of test files.
- docs/UI.md: sections are cut by heading. `## The paper look` with its Request table and the `data` sentence (test_paper_stage.py:3362; test_paper_lists.py:2868-2872; test_paper_scenes.py:2923); `### Settings` rows `look`, `paper_fps`, `gel` (test_paper_engine.py:2718-2725); `## Adding a scene`, `### Overrides`, `## Art packs`, `### The full-screen art` (test_paper_scenes.py:2926-2934); `## Favorites` (test_favorites.py:5031); "Input model" (test_ui_input.py:1704); exactly one python block (test_ui_engine.py:1718-1722); GZ-D bullets (test_paper_scenes.py:2937; test_paper_lists.py:2899); `ui/paper.py` named (test_paper_stage.py:3355). Ruling 6's reorganization must keep these headings, levels and section contents.
- ARCHITECTURE/CONTEXT must keep "sixteen ..." phrases and not say "rose" (test_paper_scenes.py:2951-2956). README must keep naming tools/artists.py (test_artists.py:1891-1902).

## Risks and traps
1. The first all-in-one command is close to 9 minutes.
2. `Box.run` steps 0.1 s at a time and draws at the paper rate; walking 30-61 s flights for every case and control may break the 60 s file limit. `clock.advance` jumps (as test_paper_stage.py:3085, 3114) are much cheaper.
3. V2 as copied fails on `NO_AUDIO`, and its single-file test comparison does not fit the many files this build changes.
4. A new restore that uses `get_prop`/`_set_property`/`duration` hits `SpMissing` or KeyError in older jack fakes. The fix belongs in the rig.
5. The new restore also needs `GD.time.sleep` patched in any test where the track differs, unless the track is set first.
6. A paper trial inside `main` runs under `MainRun`'s stubs (item 2) and can leak the switch interval or loaded modules into later tests.
7. Untracked plans/{steady-tests, stuck-favorite, quiet-wifi-log, favorite-retry-text}/ hold unbuilt briefs. If any merges before this build, base count, line numbers and planted anchors move.
8. V2 also fails if a tracked file of another plan changes (e.g. recording build 4's human checks, if that writes under plans/paper-scenes/; not verified).

## Open choices (first option changes less of today's code)
1. Where paper becomes the default: in `load`, keeping the class default "now" (allowed by ruling 1). `make_app` and the stubbed-`load` main tests then stay as they are; only the four equality asserts in test_ui_app.py gain a `look`.
2. tools/ui_demo.py `--look`: leave the default "now" (the brief asks nothing).
3. Trial placement: after the board and settings, just before `Display`/renderer, without using the Display object; test_artists' and `MainRun`'s claims stay.
4. `ui_look.py paper` with no file: keep today's write rule (`if found is not None or data`, tools/ui_look.py:101) or create an empty file; the former changes less code, and either way the claims at :652-668 and :707-711 change.
5. Older claims not literally in the fork table (the `paper`-removes-key asserts, the whole-object Settings equalities): treat as consequences of rulings 1 and 2, name them in the spec and V1/V2 lists, list them in REPORT.md.
6. The restore when `duration` is already known: no wait and no app-clock advance, which keeps test_show_end.py:735 as it is.

Confidence: high for quoted asserts and check-script contents; medium for "would fail" predictions and the time estimates, since nothing was run.
