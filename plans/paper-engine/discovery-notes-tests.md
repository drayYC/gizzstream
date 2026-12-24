# paper-engine discovery: tests, demo tool, packaging, docs

All paths are under `/Users/drayensor/dev/gizzstream/`; they are written relative to that root below. Source is Read/Grep/Glob only. Nothing was run, so claims that need execution are unverified. `D/` means `plans/paper-engine/design/`.

## Brief claims checked

| Claim (BRIEF "Facts about the repo") | Verdict | Where |
|---|---|---|
| Fonts: `theme.FONTS_DIR` is `timemachine/fonts` | holds | `test/test_ui_engine.py:431` |
| `setup.py` lists packages and every data file by name | holds | `setup.py:24-31`, `:61-107` |
| `test_ui_engine.py` checks the font and license lists | holds, but only as subset checks (`wanted in data`, and listed font entries exist), not equality | `test/test_ui_engine.py:33-39`, `:59-72` |
| Import rule | holds. The scan is `glob("*.py")`, not recursive | `test/test_ui_app.py:3601`, `:3615`, `:3624-3629`, `:3639` |
| Reference pictures: folder and limits | holds: mean < 2, fewer than 10 pixels over delta 24 | `test/ui_samples.py:24`, `:27-29` |
| Reference pictures: what happens without raqm ("skipped or failed") | it fails, it never skips ("Fail, never skip") | `test/test_ui_screens.py:31-35`; also `test_artists.py:1864`, `test_favorites.py:3026`, `test_fix_pack.py:1782` |
| Tools | holds | `tools/` |
| Suite size and time | about 8000: 8,003 on main per `plans/steady-tests/BRIEF.md:70`; over 240 s: 229-315 s grouped, 381-583 s serial | `plans/favorites/validation/v1-favorites-tests-pass.py` |
| Decision numbers end at GZ-D-046 and D-651 | holds; nothing higher in docs, agents, code, tests or tools | `docs/ARCHITECTURE.md:156`, `:250` |

The brief's lines 26-27 (design references redraw with no difference; `check.py states|bands|shows` finds 0 problems) were not verified.

## 0. Must-knows: existing tests this build would break

1. **Adding any PNG under `test/reference/papermoon/` fails an existing test.** `test/test_artists_fixes.py:270-293`: `REFERENCE = test/reference`, `found` = every `REFERENCE.rglob("*.png")`, then `assert found - set(PINNED) <= REDRAWN` (`:292`). `PINNED` is `test/fixtures/reference-sha256.json`; `REDRAWN` names only `ui/screens` pictures. See also the pin test at `:278`.
2. **A `timemachine/ui/papermoon/__init__.py` fails `test/test_wifi_packaging.py:32-40`** (rglob of `__init__.py`) until it is in `packages` and `package_dir["timemachine.ui.papermoon"] == "timemachine/ui/papermoon"`.
3. **`docs/UI.md` must hold exactly one python block** (`test/test_ui_engine.py:142`, `:1713-1790`). A second ```` ```python ```` block (for example the build-2 example) fails.

## 1. Test rig for the renderer

**Fakes**
- `test/conftest.py`: `FakeST7735R` 23-40; `FakeClock` 43-57; `FakeBlockST7735R` 60-131 (takes `clock`, `block_seconds`, `image_seconds`, `block_error`, `image_error`, `on_block(rect, data)`; records `blocks` as (rect, bytes) and `calls` as "block"/"image"; keeps `memory` and a `picture` property); `FakePWMLED` 134-157; `install_fakes` 232-245 replaces `board`, `digitalio`, `adafruit_rgb_display`, `gpiozero`, `mpv`. Fixtures `fake_clock` 325, `make_panel` 330-340 (rotation 90, offset 0).
- There is no fake Display. Renderer tests use the real `display.Display` over `FakeBlockST7735R`: `test/test_ui_render.py:69-74` passes `panel=, clock=, psychedelic_row=False, bgr=False, brightness=0.8, light=PWMLED(19)`.
- Display entry points (`timemachine/ui/display.py`): `__init__` 119, `push` 193, `push_rotated` 199, `_send_block` 250 (uses `panel._block`), `fade` 284, `tick` 309, `close` 348.
- `test/ui_fakes.py`: `T0=1000.0`; `FakeClock` 45-58; `AppClock` 129-144; `RecordingRenderer` 147-183 (`post(request, knob=False)`, `hold`, `release`, `sleep`, `wake`, `stats()` with `.frames`, `requests()`). Its `__getattr__` raises `NotImplementedError`, so any new renderer method the app calls breaks app tests until added there.

**How it is driven** (`test/test_ui_render.py`)
- `Scene` 728-749; `spy_pushes` 752-762 wraps `disp.push` and records (x, y, w, h); `rig()` 765-775; `run_until_idle` 778-784; `wait_until` 787-791 (real time, 5 s); `threads` fixture 794-800; `play()` 1079-1084; `slow_panel` 1087.
- Most tests call `step()` with the fake clock and start no thread (`render.py` `step` 372-381 calls `display.tick()`).

**Thread tests**
- post never blocks 824; newest wins 844; draw errors 875-935; `callback_error` 938 (exactly 2 ERROR records); thread survives 957; `start_and_stop` 981 (one `ui-renderer`; `stop()` True twice); stop from callback 999.
- Stop between the halves of start, 1810: replaces `render_mod.threading` with a `SimpleNamespace(Thread, Lock, Event, current_thread)` and uses `r._lock`, `r._thread`. A new `threading.X` (for example `Condition`) used at construction or start in `render.py` fails it. `stop_before_start` 1872.
- Thread-name checks use `startswith("ui-")` (3446, 3565), so `ui-push` is matched.

**Assertions that must keep passing for today's look**
- Constructor: `Renderer(display, clock=time.monotonic, fps_cap=20, on_slow_scene=None, on_error=None, on_shown=None)` (`timemachine/ui/render.py:227`; cap clamped `min(20, max(1, fps_cap))` at 230). `start` 276 (daemon `ui-renderer`), `stop` 285 (2.0 s), `stats` 351.
- Test call sites (keywords): `test_ui_render.py:765-775`, 946, 1002, 1812, 1874, 1879; `test_art_packs.py:801`; `test_artists_fixes.py:111`; `test_ui_polish.py:158`; `test_viz_scenes.py:3601`.
- App: `timemachine/ui/app.py:1368` calls `Renderer(display, time.monotonic, settings.fps_cap, ...)` positionally. The `test_ui_app.py:3800-3806` main test checks only `App`'s `make_wifi`, not Renderer args.
- `TIERS=(20,15,10)` (`render.py:38`): tier tests `test_ui_render.py:1181-1269` (INFO line holding "10" and "60 ms", about 1217-1226; format at `render.py:755` "Frame rate now %d a second (frames took %.0f ms on average)"); fps cap 1278-1300 (cap 100 gives 20); ambient guard 1307, 1326.
- `stats()`: `test_ui_render.py:1334-1370` asserts `stats() == {"tier": 20, "animations": {}}` exactly (empty state), and the DEBUG line "wave: 40 frames ... worst 4.0" (format `render.py:770-773`). `stats()["tier"]` also in `test_ui_render.py:1188-1362`, 3481, `test_ui_app.py:3265-3316`, `test_ui_menus.py` about 2811-2910.
- Private state poked by tests: `_image`, `_bar`, `_bar_fill`, `_asleep` (1770, 1791), `_lock`, `_thread`.
- Behaviour tests: changed rows 1020, boxes 1042, failed push resent 1052, sleep and wake 1095-1178 (`seen[0]=="push"`, `seen[-1]==("fade",1.0,0.3)`), angle 2907-3017, bar fill 3617.

**Settings tests** (`test_ui_app.py:2604-2780`)
- Defaults are compared to `Settings(visuals=True, ambient_delay_s=45, fps_cap=20, seen_dial_hint=False, brightness=0.65, bands={})`; new fields with defaults are fine. The missing-file case expects 1 log record.
- Wrong-typed keys (2623-2630) expect exactly 4 records, so absent new keys must not log.
- Save keeps the owner's lines (2669-2683): the file must equal `{**written, "seen_dial_hint": True}`, so `look`/`paper_fps` must not be written by save. Save of defaults writes `fps_cap` 20 (2751).

## 2. `test/ui_samples.py`

- `RAQM_MESSAGE` 19-22: "raqm text layout is off, so text spacing cannot match the references. On a Mac: brew install fribidi. See DEVELOP.md." `raqm_problem` 32-37 checks `features.check("raqm")` at call time; callers assert on it (no skip).
- Path: `REFERENCES = Path(__file__).resolve().parent / "reference" / "ui"` (24). A papermoon folder would be the same pattern with `"reference"/"papermoon"`.
- `Difference` 40-51 (`ok` = mean < 2 and pixels < 10); `compare` 54-61 (size mismatch fails); `compare_strip` 64-76 (frames stacked vertically); limits 27-29.
- Reusable for papermoon: `raqm_problem`, `RAQM_MESSAGE`, `compare`, `Difference`, the limits, and `compare_strip` (design `render.py` `stacked()` stacks frames 128 px high, the same layout). Not reusable: `SCREENS` 165+, `STRIPS` 312, `render_screen` 325, `render_strip` 348 (today's look). The module imports numpy, PIL and timemachine at module level.
- `D/tools/render.py:49-53` `difference()` differs: per-channel mean maximum and worst 128-row block, against the same 2 and 10 thresholds.

**Design tool facts that affect reference tests**
- `D/tools/render.py:22` sets `os.environ["HOME"]` to a temp folder at import (side effect if pytest imports it); lines 16-31 insert the design and tools folders into `sys.path`.
- `render.py:31` `REFERENCE = dirname(HERE)/reference`. From `tools/papermoon/render.py` that is `tools/reference`, not `test/reference/papermoon`.
- `--compare` reports a missing reference as bad and returns 1. There are 56 strips per the brief's ruling 11 context and 12 anim references, so an unfiltered run would report 44 missing; ruling 11 requires comparing only those present.
- The 12 anim references: dial-day, dial-year, travel-off, travel-land, playing-pause, hold, favorite-playing, menu-roll, message-fallen, art-open, art-next, art-close. The 111 screens were not counted by me.
- `--sheet` uses `SofiaSansCondensed-Bold.ttf`.
- `D/tools/samples.py:32` `DATA = <its folder>/data`; it imports only papermoon. `check.py`: `states()` 199-243, `bands()` 246, `shows()` 281, main 308-316 (`check.py [states|bands|shows]`, exit 0/1).

**Moving tools** (ruling 10)
- `bench.py`, `soak.py`, `panel.py`, `check.py`, `strips.py`, `render.py` rely on `sys.path` inserts and `from papermoon...` imports, which become `timemachine.ui.papermoon`.
- **`D/tools/soak.py:82` does `import hands as X`**, but `soak.py` moves to `tools/papermoon/` and `hands.py` stays in design.
- `D/tools/panel.py`: `Sender` 20-50 (thread `ui-push`, `Condition`, send waits up to 1.0 s), `NullPanel` 53-60, `open_display` 90-107 imports `timemachine.ui.display.Display` with a fallback insert of `args.repo` (default `~/gizzstream`).
- `D/papermoon/core.py:14` `FONTS = join(dirname(dirname(abspath(__file__))), "fonts")`. From `timemachine/ui/papermoon/core.py` that is `timemachine/ui/fonts`, so it needs the allowed change to reach `timemachine/fonts`. `letters.py:19` loads from it.
- `D/papermoon/gallery.py:641-647` lazily imports `timemachine.ui.artpack`; `:676` reads `~/.gizzstream/art`; `looks.py:115` reads an owner colors section.
- `fonts.py` uses fontTools, which is no dependency of the repo (it stays in design).

## 3. Packaging

**`setup.py`** (132 lines)
- Version from `.latest_tag` (4-5). `package_dir` 16-23 and `packages` 24-31: `timemachine`, `timemachine.fonts`, `timemachine.metadata`, `timemachine.ui`, `timemachine.wifi`, `timemachine.wifi.web`.
- `package_data` 61-107 has one key, `"timemachine"`: `fonts/` ariallgt.ttf, DejaVuSansMono-Bold.ttf, FreeMono.ttf, LeagueGothic-Regular.ttf, Inter-Bold.otf, Inter-SemiBold.otf, Inter-Medium.otf; `fonts/licenses/` Inter-OFL.txt, LeagueGothic-OFL.txt (63-71); `metadata/` artists.json, set_breaks.csv, silence600.ogg, silence120.ogg, silence30.ogg; explicit `ui/art/...` lines (77-103); options.txt; `.latest_tag`.
- `python_requires >=3.6`; Pillow and numpy in `install_requires` (46, 48).

**New font files** (no name collisions with current ones)
- Fonts: SofiaSansCondensed-Bold.ttf, SofiaSansCondensed-850.ttf, PaperMoonCut-Regular.ttf, PaperMoonCut-Black.ttf, SpecialGothicExpandedOne.ttf, SpecialGothicCondensedOne.ttf.
- Licenses: SofiaSansCondensed-OFL.txt, PaperMoonCut-OFL.txt, SpecialGothicExpandedOne-OFL.txt, SpecialGothicCondensedOne-OFL.txt.

**Which tests fail on additions**

| Test | Effect |
|---|---|
| `test_wifi_packaging.py:32-40` | FAILS for the papermoon package until listed in `packages` and `package_dir` |
| `test_viz_scenes.py:2798-2801` | requires `list(package_data) == ["timemachine"]`, all strings. A separate key for papermoon fails; new fonts go under `"timemachine"` |
| `test_artists_fixes.py:292` | FAILS on new reference PNGs (section 0) |
| `test_ui_engine.py:59-72` | does not fail on new fonts |
| `test_art_packs.py:1726-1734` | only `ui/art`; unaffected |
| `test_artists.py:201`, `test_sonos.py:163`, `test_updater.py:3004-3018` | unaffected |
| `test_ui_screens.py:802-819` | rglob skips top-level `ui`, so papermoon is not scanned |

No existing test requires every font file to be listed in `setup.py`, and none reads the fonts README.

**Lint, format and ignore**
- `.gitignore`: `*mp3 *ogg *wav *_ids __pycache__/ *.pyc *.egg-info /build/ /env/ .vscode .tox .pytest_cache /prof/ dist .claude/settings.json plans/*/.approved plans/*/coding-flow-state.md plans/*/validation/results/ /ui-renders/ agents/TEMP/`. No PNG or TTF rule, so design files and pictures are not ignored. `plans/paper-engine/` is currently untracked.
- `.pre-commit-config.yaml`: trailing-whitespace, end-of-file-fixer, check-yaml, check-added-large-files (default limit), autopep8 `--in-place --max-line-length=180`; no excludes.
- The hook is not installed here: `.git/hooks/` holds only `*.sample` files, and `.git/config` sets no `hooksPath` (global git config unchecked). `.githooks/pre-commit` is a tracked pre-commit script, active only if `hooksPath` points to it.
- If hooks ran on a commit of the design folder: `licenses/PaperMoonCut-OFL.txt` has one trailing-whitespace line; `papermoon/dial.py`, `places.py`, `words.py` and `tools/boxcheck.py` have 17 lines over 180 characters; autopep8 could rewrite other things in any `.py`. `D/README.md:104` says no file is over 512 KB except in `overview/` (I found no such folder's files); actual sizes unmeasured. `D/BUILD-ORDER.md:28` says pictures 2.2 MB, strips 12 MB.
- `.style.yapf` column limit 128 (yapf hook commented out); `tox.ini` only runs pytest; no `.gitattributes`, `setup.cfg`, `pyproject.toml`, `MANIFEST.in`, `pytest.ini`, `.editorconfig` or `.flake8`.

## 4. `tools/ui_demo.py` (326 lines)

- Flags (81-96): `--flip`, `--rgb|--bgr`, `--stock`, `--brightness` (default 0.65), `--no-panel`, `--live|--in-order`. No `--look`.
- `ROOT` on `sys.path` 28-30. `load_engine` 69-78 imports `test.ui_samples`, anim, prebuild, render, screens and `Display` (the tool depends on `test/`).
- `NullPanel` 46-53, `NoLight` 56-66, `Ahead` 99-142 (`prebuild.Builder` thread, `WAIT=60`), `build_tour` 145-197, `stat_line` 200-207, `header_line` 210-216.
- `make_display` 219-229: `eng.Display(upside_down, bgr, brightness, stock)`; with `--no-panel` adds `panel=NullPanel(), light=NoLight()`.
- `main(argv=None, pace=1.0, sleep=time.sleep, tour=None)` 274-322: `Renderer(display, on_slow_scene=, on_error=)` (292-296), so real `time.monotonic`, cap 20, no settings, no `on_shown`. `--no-panel` does not replace the clock.
- `play` 255-271 (sleeps `beat.seconds * pace`, reads `stats()["animations"]`). `finish` 242-252: `renderer.stop()` (prints "The renderer thread did not stop in time." on False), `fade_out(0.3*pace)`, returns 0, or 130 on a second Ctrl-C.
- Printed block (315-321): "The tour took N s.", "--- paste this back ---", header line, one stat line per animation, problems, `ahead.lines()` or "no pre-built frames (--live)", `SAME_NAME_NOTE` if a name repeats.

**Tests** (`test/test_ui_render.py:3366-3694`; also loaded by `test_ui_menus.py` and `test_ui_polish.py`)
- `STAT_LINE` 3370-3374 matches tier `(20|15|10) fps tier` only (30 would not match).
- `HEADER_LINE` 3375-3378 is a full match ending `light (pwm|on/off|none)`, so extra header text for today's look fails. Flag tests compare exact header strings (3490-3516).
- `TOUR_CALLS` 3381-3387; `run_demo` 3418-3447 spies `Renderer.post/hold/release/sleep/wake` and requires no `ui-*` thread afterwards (3446); `test_demo_tour` 3450; panel cannot open 3519; rgb/bgr 3533; Ctrl-C 3540-3610 (3582 monkeypatches `render_mod.Renderer`).
- `DEMO_PROBE` 3664-3694: loading the file imports nothing of timemachine, test, numpy or PIL; `--no-panel` header is "rotation 90, offset 0, colour order rgb, push path block, brightness 0.65, light none".

**Pinning the tour's byte stream**
- Through `main()` it is **not deterministic**: real renderer thread, real `time.monotonic`, `time.sleep` pacing. Frame index is elapsed time times rate, so skipped frames, tier changes, request replacement, resends, `Ahead` builder timing (prebuilt or live frame) all vary. `main` takes no clock.
- Route that could be deterministic (not tried): drive the `build_tour(eng)` beats on a `Renderer(display, clock=FakeClock)` without `start()`, using `step()`/`play()`, after `ahead.wait()`, recording bytes on `FakeBlockST7735R.blocks`. `FakeClock` does not advance during draws, so tiers do not move.
- A grep of `timemachine/ui` for `time.`, `random` and `datetime.now` found no direct clock or random use in anim, viz, scenes, screens, overlay, records or prebuild (seen in `adapters.py`, `app.py`, `display.py`, `input.py`, `render.py:227`, `states.py:164`/`:190`). This is a pattern search, not a proof.
- Text pixels depend on Pillow, raqm and FreeType versions, so a committed hash is machine-specific. Comparing against base code (`23cd9d8`) on the same machine avoids that.

## 5. Pinned validation plan (`plans/favorites/validation/`)

**`plan.json`:** `{"contract":"mason-validation/1","feature":"favorites","checks":[...]}`.
- Script check fields: `id`, `title`, `kind:"script"`, `run` (argv), `target_free:true`, `before:{expect:"fail", signature:"V1: no test passed from test/test_favorites.py"}`, `after:{expect:"pass"}`, `pass_control:{run:[... --cases v1-base-cases.json --add v1-planted-additions.json], from:"base-output"}`, `timeout_s` (V1 1200, V2 30).
- Human checks: ids H1..H5, `kind:"human"`, `human:{look_at, pass_when}`.

**`v1-favorites-tests-pass.py`**
- Runs `~/.venvs/gizzstream/bin/python -m pytest` over `test/**/test_*.py` and `*_test.py` except `test_archivary.py`, with isolated HOME/TMPDIR, only PATH/LANG/LC_ALL/LC_CTYPE kept, `PYTHONDONTWRITEBYTECODE`, plugins `no_network` and `count_collected`, `GIT_ALLOW_PROTOCOL=file`, `--junitxml`, `-p no:cacheprovider`.
- Parallel groups: `GROUPS=3` processes balanced by a `SECONDS` table (68-74: test_updater 73, ui_engine 30, viz_scenes 19, ui_render 11, ui_screens 10, ...). Files not in the table (those with real time limits, and new files) run in one later process (57-79). `PYTEST_LIMIT_S=1140`.
- Fails on any failure, skip or xfail, a missing named test, fewer than `max(BASE_TESTS=7307 at fc826bd, collected)`, a network attempt or nonzero exit. Exit 0/1/2. `--keep-cases FILE`, `--cases FILE [--add FILE]` (planted pass). Requires `test_r<n>_` names per requirement and named older tests.
- Timings seen: 229, 223, 147, 224, 141, 315 s grouped; 381-583 s serial.

**`v2-only-allowed-pictures-change.py`:** `BASE="fc826bd818b0912fe86515f9e7baa9b2459d3259"` hard-coded, `PICTURES="test/reference"`, lists `MAY_CHANGE/ADDED/OUT_OF_SCOPE/TRACKED_ONLY`; compares `git ls-tree` at base with `git ls-files` plus working-tree blob sha1; `--planted FILE` overlays path to blob id; exit 0/1/2.

Also present: `no_network.py`, `count_collected.py`, `v1-base-cases.json`, `v1-planted-additions.json`, `v2-planted-pass.json`, `results/` (gitignored), and `plans/favorites/guard/`. `plans/favorites/spec.md:21` reads `test-file: test/test_favorites.py`.

**Newer guidance, `plans/steady-tests/BRIEF.md` (untracked)**
- 82-90: checks take the base from `git merge-base HEAD origin/main`, no check file holds a commit or compares with a saved copy of today's files, and tests run only through `python3 plans/favorites/guard/run_tests.py`. These are that build's rules (written for unattended runs), not paper-engine's.
- **Flaky timing tests:** `test/test_showdata.py:569` case `title_place` (1.0 s limit; 1.12 s seen), `test/test_ui_app.py:1337`/`:1348` (5 ms), `test/test_updater.py:418` (and 430, never seen to fail); `test/test_artists_fixes.py:166` fails at a quarter speed and stays. That build also releases `test/`, `docs/`, `agents/IMPLEMENTATION.md` and may merge before or during this one.

## Docs that go stale

- **`docs/UI.md`:** What it is 3; Layout 25; Screens 390; Look at the screens 469 (raqm 503-512); Fonts and licences 514-529 (table of 4 fonts; "Both families are under the SIL Open Font License 1.1" 526-529); Rendering 531; One thread draws 536-562 (methods table 544-554; callbacks on renderer thread 559); requests 564-597; Sleep and wake 607; Frame rate 620-640; What is pushed 642-661; The panel 663; Shutting down 689; Trying it on the box 698-706 (ui_demo); Threads 905; Pre-built transitions 927 (demo flags 948); Settings 959.
- **`docs/ARCHITECTURE.md`:** Shape 6 (tools bullets 12-14); Startup 19 (line 29 builds Display and Renderer); Module dependencies 37 (44, 47); Threads and locks 52 (table 54-75; line 63 `ui-renderer` "the only thread that draws and pushes"; 78; switch interval 80; 88 "only the renderer thread may call [Display] after start()"); Files on disk 99 (ui.json keys 110); New UI engine 192 (Settings 218, One renderer 220, Push only what changed 221, Frame rate 222, Light 223, Errors 225); Testing 264-280 (271 step() with fakes; 275 import_bound).
- **`docs/CONTEXT.md`:** Domain terms 27; Live now 44; Not live 60; New screen: design intent 65-74 (black background, one accent per band; "Full design: plans/ui-engine/design/").
- **`docs/CODEMAP.md`** (counts in headings): `.` 6, `timemachine/` 18, `ui/` 41, `ui/art` 64, `fonts/` 99, `test/` 114, `reference/ui` 144, `tools/` 146 (151-153 render_screens, ui_demo, ui_switch), docs 155, plans 170.
- **`docs/DEPENDENCIES.md`:** device table 6-32. Little goes stale: no new runtime dependency.
- **`agents/IMPLEMENTATION.md`:** `## Change log` 16, newest entry `### 2026-12-23 favorites` 18. `agents/MEMORY.md:18` "Make fakes raise on anything they do not implement"; `:60` Mason's approval gate cannot read a release path with a space.
- **Related:** `DEVELOP.md:60-68` and `docs/Trixie Setup.md:50-57` (raqm setup). `tools/ui_switch.py:21` `RESTART = ["sudo","-n","systemctl","restart","--no-block","timemachine.service"]`, `main(argv=None, run=subprocess.run)` returns 0/1/2, and it loads `optionsfile.py` by file path (46-53), a precedent for `tools/ui_look.py`.

**Tests that check docs**
- `test_artists.py:1891-1926` (docs naming the artist list; no "19 px" or "two-pixel"; counts; change-log entry).
- `test_favorites.py:5016-5073` (UI.md `## Favorites` content; ARCHITECTURE, CODEMAP, CONTEXT names; change-log entry).
- `test_artists_fixes.py:1575-1588` (ARCHITECTURE has fields-v3 and no fields-v2; no "19 px").
- `test_wifi_packaging.py:61-87` (ARCHITECTURE restart and wifi names; UI.md `## The phone page: adding a page`; Trixie doc).
- `test_ui_engine.py:142`, `:1713-1790` (the single python block in UI.md).
- `test_ui_input.py:1694-1710` (UI.md "Input model").
- I found no test of CODEMAP counts.

## Open unknowns

1. Whether the design references redraw identically on this Mac's Pillow, and whether `check.py` reports 0 problems (needs a run).
2. Actual sizes of design and reference files against the large-file limit and repo growth (needs a run).
3. Whether a global `core.hooksPath` activates the pre-commit hooks (needs `git config --get core.hooksPath`).
4. Whether a `step()`-driven tour really gives a stable byte stream (needs a run, twice).
5. How `test_artists_fixes.py:292` is to be changed, and whether the brief intends that; it is inside the released `test/` path but the brief does not mention it.
6. How `soak.py` gets `hands` once the two are in different folders; rulings 9-10 do not say.

Confidence: high on the file:line facts read; the determinism analysis and the "would fail" predictions come from reading the assertions, not from running them.
