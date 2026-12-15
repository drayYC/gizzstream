## Brief claims checked

| Claim | Result | Correct reference |
|---|---|---|
| Harness: pytest over `test/`, JUnit XML read as in `plans/sonos/validation/` | holds, with a newer pattern | `plans/sonos/validation/v1-sonos-tests-pass.py` (limit 75 s, `plan.json` timeout 90) is the older form. The newer one is `plans/ui-render/validation/v1-ui-render-tests-pass.py` (`PYTEST_LIMIT_S = 245`, `plan.json` `timeout_s` 260). Both run `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=...` (ui-render `:172`). |
| The check fails before the build and carries a planted pass | holds | ui-render `plan.json:11` (`before.expect fail`, signature "V1: no test from test/test_ui_render.py passed") and `:13-16` (`pass_control` runs the script with `--xml v1-planted-pass.xml`, `from: synthetic`). |
| Sonos fake speaker at `test/test_sonos.py:173` | differs | `:173` is `FakeSpeaker`, a name-only stub for room discovery. The fake speaker that jumps tracks is `class Speaker` at `test/test_sonos.py:981`. It is driven by `class World` (`:1140`) with `FakeClock` (`:966`) and a `world` fixture (`:1174`). |
| `seek` at `:1103` changes the reported track at once | holds | `Speaker.seek(position=None, track=None)` at `:1103-1113` sets `self.track = track` and `position = 0`. `get_current_track_info` (`:1115`) reads `self.track`. |
| Fake speaker lags 3 s after a seek | not found | No lag exists. `Speaker` has `latency` (per request), `hold`/`held` (block a named call), `reported` (rewrites the uri), `takeover()` (`:1040`), `unreachable` and `fail`. A "reports the old track for 3 s" fake needs a new attribute. |
| `controls.py`/`input.py`: `GpioInput` sets `when_pressed`/`when_released` on 8 buttons and `when_rotated_clockwise`/`_counter_clockwise` on 3 knobs | holds | `test/test_ui_input.py:1061-1066` (attribute maps); `Gpio.handlers()` `:1147` counts the 22 callbacks. |
| Existing "screens import nothing else" tests | holds | `test/test_ui_screens.py:197` (`ALLOWED_IMPORTS`), `:248`, `:263`, `:796`. See item 4. |
| `main.py:76-86` picks the module from `config.optd["MODULE"]` | moved | `timemachine/main.py:76-88` (`exit()` ends it at `:88`). The branches are `:79` livemusic, `:81` 78rpm, `:83` else logs and `exit()`. |
| `livemusic.py` cannot be imported by tests | holds | `test/test_sonos.py:2816` comment, `lift()` at `:2821`; `docs/ARCHITECTURE.md:147`. |
| `docs/UI.md` "Rendering" and "Input model" exist | holds | `docs/UI.md:353` and `:165`. |
| Display default brightness is 0.8, the demo "matches" | holds, with a test trap | `timemachine/ui/display.py:106` (`brightness=0.8`), `tools/ui_demo.py:8`, `:83` (`default=0.8`). Docs say 0.8 at `docs/UI.md:484` and `:527`. A test pins it: `test/test_ui_render.py:3658` (`brightness 0.8` in the demo header). See Risks. |
| "Mason's prep" facts: `docs/DEPENDENCIES.md` lacks `ui/display.py` as a gpiozero user | holds | `docs/DEPENDENCIES.md:17` lists `controls.py`, `livemusic.py`, `m78rpm.py`, `testcontrols.py`. |

## 1. conftest and the fakes (`test/conftest.py`)

All fakes are installed unconditionally by `install_fakes()` (`:232-248`, `sys.modules.update` at `:244`).

- **gpiozero** (`:241`): `LED=FakeLED` (`:166`), `PWMLED=FakePWMLED` (`:134`, `values` list, rejects values outside 0..1), `Button=FakeButton` (`:178`), `RotaryEncoder=FakeRotaryEncoder` (`:182`).
  - `FakeButton` is only `FakePin` (`:160`): it stores `args`/`kwargs` and nothing more. It has no `when_pressed` logic. A test assigns `button.when_pressed = fn`, which is a plain attribute, then calls `button.when_pressed()` itself.
  - `FakeRotaryEncoder` has `steps = 0`, a plain attribute. A test turns a knob by assigning `steps`.
  - There is no `when_held`, `when_rotated_clockwise` or `is_pressed` support. Nothing is simulated except attribute storage.
  - The fakes do not run gpiozero's callback-signature check. `test_ui_input.py:1086` `gpiozero_check` re-implements it.
- **Display**: `FakeST7735R` (`:23`, `instances` list, `images` of every `.image()`). `FakeBlockST7735R` (`:60`) adds `_block` and panel memory, `picture`, `blocks`, `calls`, `block_seconds` and `image_seconds` (move the clock), `block_error`, `image_error` and `on_block` (hold a push on an event). The `make_panel(rotation=90, offset=0)` fixture (`:331`) builds it on `fake_clock`. The `screen` fixture (`:344`) builds a classic `controls.screen`.
- **Clock**: `conftest.FakeClock` (`:43`, callable, `.advance(s)`) and the `fake_clock` fixture (`:326`). Other fakes of the same shape:
  - `test_ui_input.py:1104` (`now`, `.set(ms)`, `.advance(ms)`, `T0`)
  - `test_sonos.py:966` (`now`, `sleep()` records and advances; passed as `clock=` and `sleep=` to `SonosPlayer`).
- **mpv**: `FakeMPV` (`:190`) keeps `properties` and `playlist`. It raises `NotImplementedError` for any command but `loadfile` (MEMORY.md "Make fakes raise on anything they do not implement"). There is no `seek`, `playlist-pos` observer or `property_observer`. `GD.GDPlayer` has its own observer plumbing. `test_sonos.py:2846` `JackPlayer` and `:2927` `UntouchablePlayer` stand in for it.
- **`os.system`**: the autouse `shell_calls` fixture (`:306`) monkeypatches `os.system` to append the command and return 0. It is skipped for `test_archivary.py`.
- Other fixtures: `encoders` (`:357`), `archive` (`:379`, `FakeArchive` at `:367` with `tape_dates`, `year_list`, no `tapes()`), and the autouse `_screenshot_of_last_image` (`:296`).

**Missing for the new tests:**
- **Fake board.** `test_ui_input.py:1069` `make_board()` builds one: `controls.Time_Machine_Board.setup_buttons(SimpleNamespace)` plus three `RotaryEncoder()`. It is local to that file.
  - `Gpio` (`:1120`) wraps it: `press(control)`, `release(control)`, `turn(knob, dir)`, `taken()`, `wait_for(kind)`, `handlers()`. It has the `make_gpio` fixture (`:1232`) that closes every input. Constants: `BUTTON_ATTRS`, `KNOB_ATTRS`, `LIMIT = 10`.
  - It is not importable cleanly from `test_ui_app.py`. `from .test_ui_input import Gpio, make_board` works, like `test_sonos_buttons.py:25` does with `test_sonos`. Better to move the board and `Gpio` into `conftest.py` or `test/ui_samples.py`. `GpioInput` also starts a thread named `ui-input-tick` (`TICK_THREAD`).
  - A board for `with_screen=False` has no `scr` or `screen`, so the "no clash" test can assert that no `scr` attribute exists. Nothing today builds `controls.Time_Machine_Board` in tests (grep found no `Time_Machine_Board(` call). The test must run `__init__` against the fakes for the first time.
- **Blocking fake player.** None exists. `Speaker.hold[name]` plus `held` Event (`test_sonos.py:999-1000`, `:1030-1032`) blocks a Sonos call, but with `wait(2)`, so it cannot block for 10 s. `JackPlayer` (`:2846`) records calls and never blocks. A new `BlockingPlayer` needs a `threading.Event` that the test releases, because no real sleeps over a few ms are allowed. It also needs `jump_to`, `next`, `prev`, `pause`, `play`, `get_current_track`, and observers.
- **Recording renderer.** None. Existing tests use a real `Renderer` with `Renderer.step()` on a fake clock (`test_ui_render.py`, `ARCHITECTURE.md:149`). A fake needs `post(request, knob=False)`, `hold(text)`, `release()`, `sleep()`, `wake(request=None)` and `stats()`. It should record `(request, knob)` in order for the D-106 test.
- **Fake archive for the Dial.** `FakeArchive` (`conftest.py:367`) has `dates`, `tape_dates` (with `.artist`) and `year_list()`, enough for `date_knob_reader`. The app also needs collection loading and progress, `tapes` and a best tape, which do not exist.
- **Fake clock for the app thread.** Both `FakeClock`s have no `sleep`/wait. The app's idle timers (45 s, 30 s, 60 min, 250 ms coalescing) need a driveable `tick(now)` or an injected clock plus a `step()` method. Without one, the tests would need real waits.

## 2. Lifting `livemusic.py` and testing module selection

- Lift helper: `test/test_sonos.py:2818-2828`. It runs `ast.parse(LIVEMUSIC.read_text())`, keeps the `FunctionDef` nodes whose names are wanted (asserted exactly), and execs them in a namespace holding only the fakes. `test_updater.py:2857-2867` has two more (`LIVEMUSIC`, `next(... FunctionDef ...)`).
- Module-level blocks are lifted the same way (`test_sonos.py:3029`, `:3063-3071`: find an `ast.If`, exec it with fake globals).
- Source-only assertions with `ast`: `test_ui_input.py:1715-1795` (`tmb_assignments`, `dump_of`).
- Child-process import-order tests (MEMORY.md): `test_ui_input.py:1005-1031` (`IMPORT_PROBE`, `subprocess.run([sys.executable, "-c", PROBE], env={PYTHONPATH, PATH:"/usr/bin:/bin", HOME:tmp, PYTHONDONTWRITEBYTECODE:1}, timeout=60)`). `test_ui_render.py:289-306` copies only `display.py` into a temp tree and runs with `-I`. `test_ui_screens.py:206-260` is parametrised. The fakes in `conftest` do not reach the child, so a child process can stub `gpiozero` and friends itself.
- `main.py` is not imported by any test. Importing it runs argument parsing, `config.load_options` and `config.save_options` (it rewrites the options file), so a test cannot `import timemachine.main`.
- Ways to test selection without importing `livemusic`:
  - **(a) Preferred.** Move the choice into a small pure function in `main.py` or `config.py`, such as `pick_module(optd) -> (name, warning)`. Test it with a lift or a copy like `test_ui_render.py:289`.
  - **(b)** Lift `main()` with `lift(["main"], config=..., logger=..., parms=...)`. The `from timemachine import livemusic as tm` import runs inside the function body, so a fake `timemachine.livemusic` placed in `sys.modules` by `monkeypatch.setitem` records which module was chosen without executing livemusic.
  - **(c)** Child process with `HOME` in a tmp dir, a `~/.timemachine_options.txt`, and `sys.modules["timemachine.livemusic"]` pre-seeded with a stub. It asserts that the real `livemusic` is never in `sys.modules` for `UI=gizzstream`/junk values. This also proves "gizz mode builds no classic screen".

## 3. The validation plan form

Folder `plans/ui-render/validation/` (newer; `plans/sonos/validation/` is the same shape):
- `plan.json`: `"contract": "mason-validation/1"`, `feature`, and `checks[]`. V1 is `kind: script` with `run`, `target_free: true`, `before` (`expect: fail`, `signature`), `after` (`expect: pass`), `pass_control` (a run with `--xml`), `timeout_s`. H1 to H5 are `kind: human`, each with `human.look_at` and `human.pass_when`.
- `v1-ui-render-tests-pass.py`: runs pytest, then `judge()` parses the JUnit XML (`ET.parse(...).iter("testcase")`, `:211`). The rules:
  - A case counts for a file when the file's module name is in `classname.split(".")`.
  - A case counts for a key when its name matches `test_<key>` or `test_<key>__<detail>` (`key_of`, `:201`); parameter ids in `[...]` are cut off.
  - `REQUIRED = {file: {key: (least passing tests, what it shows)}}` (`:45`).
  - Failing, erroring and skipped tests (including xfail) fail the check. The "feature file ran" counter is `feature += FEATURE in module` (`:233`). The message starts with the missing file reason.
  - Network attempts recorded by `no_network.py` also fail the check. Exit codes: 0 holds, 1 fails, 2 cannot evaluate.
  - Environment: only `KEPT_ENV = PATH LANG LC_ALL LC_CTYPE`, with `HOME` and `TMPDIR` in a temp folder and `GIT_ALLOW_PROTOCOL=file`.
  - It needs the interpreter `~/.venvs/gizzstream/bin/python` (`:160`) and `git` (`need_git`, `:144`).
- `v1-planted-pass.xml`: a hand-written JUnit file (122 `testcase` lines, `tests="122"`, hostname "localhost") that lists exactly the required tests as passed, with a few from other files. "Planted pass" means that file: `pass_control` runs the same script with `--xml` on this synthetic XML, to prove the check can say "pass". The real run before the build must fail, and the planted run must pass. For ui-app the planted XML must name every key and the minimum count per key in the new `REQUIRED` for `test_ui_app`, and `FEATURE = "test_ui_app"`.
- `no_network.py`: the `-p no_network` plugin; a `sys.addaudithook` refuses and logs any non-local `socket.connect/sendto/sendmsg/getaddrinfo/gethostbyname` into `V1_NETWORK_LOG`.
- `plans/ui-render/validation.listing`: 4 lines of `sha256  filename` for `no_network.py`, `plan.json`, `v1-planted-pass.xml`, `v1-ui-render-tests-pass.py`. It is a hash manifest of the validation files, and it must be regenerated after any edit.
- Key point: the brief's own "Validation" bullets (Switch, No clash, Flow, R1, R9, Sonos window, D-106, Holds, Ambient, Settings, Pre-built, Tiers) need test names of the form `test_<key>` or `test_<key>__<detail>`, with a minimum count per key. The validator author will want the brief's bullet names as keys. Tell the engineer the naming rule in the spec.
- Run times (`plans/ui-render/coding-flow-state.md`): `test_ui_render.py` 208 passed in 6.0 s (5.2 s CPU) on a quiet Mac, up to 15.3 s at load 7 to 8 and 30 s on a loaded Mac (lines 60-65). The full suite is 2158 passed in 87 to 104 s. The validator's `PYTEST_LIMIT_S` of 245 and its `timeout_s` of 260 leave room. Brief: "Quit Docker and other heavy apps before validation."

## 4. Existing tests that must keep passing

- **"Screens import nothing else"** (`test/test_ui_screens.py`):
  - `:197-204` `ALLOWED_IMPORTS` (`text`, `screens`).
  - `:249` `test_import_light__importing_draws_nothing_and_loads_no_hardware[text|screens]` (child process).
  - `:264` `test_import_light__the_source_imports_only_the_allowed_modules[text|screens]` (exact set compare).
  - `:796` `test_not_wired__nothing_outside_ui_imports_screens_or_text`. **This one will change in meaning.** It scans `timemachine/` outside `ui/` (`:781`) for any import of `timemachine.ui.screens` or `.text`. Only `app.py`/`adapters.py` inside `ui/` may import `screens` (they are skipped because they are in `ui/`). `main.py` must therefore import only `timemachine.ui.app`. It would be a break if `main.py` or `controls.py` imported `ui.screens`.
  - Planted-import tests `:815`, `:828`, `:835`.
- **`screens.py` also must not import `app.py`, `settings.py` or `adapters.py`** (the set compare at `:265`).
- **Other import-light tests:** `test_ui_input.py:1026` and `:1034` (`input.py`, standard library only), `test_ui_render.py:289` (`display.py` only).
- **`test_ui_render.py:258` `test_classic_screen_unchanged__controls_imports_only_screen_flags`.** controls may import only `screen_flags` from `timemachine.ui.display`. Do not add `ui` imports to `controls.py` for `with_screen`.
- **`test_ui_input.py:1772` `test_classic_wiring__nothing_else_is_connected_to_the_new_module`.** `livemusic.py` must not name `InputModel`, `GpioInput` or `InputEvent`; `controls.py` and `ui/__init__.py` must not contain "ui.input". **A new `controls.py` line with "ui.input" breaks this.** Also `:1752` and `:1761` (classic `PressGuard` wiring), `:1783`/`:1790` (`when_held` on seven buttons, none on month) pin classic handler wiring. `with_screen` must keep `setup_buttons` (`:1744`, 0.03 bounce time) unchanged.
- **Build 3 strips (Landing/Opening/Closing):**
  - `test_ui_render.py:2326` `test_strips__A3_landing`, `:2792` `test_strips__A13_opening`, `:2810` `test_strips__A14_closing`. Also `:1473` A1, `:2311` A2, `:2346` A12. The V1 key `strips` requires at least 6.
  - `test_ui_screens.py:549` `test_references_complete__a_strip_has_its_frames_stacked`, `:577` `test_strip_parity[name]`, and the "parity can fail" planted tests at `:639`, `:651`, `:705`.
  - References live in `test/reference/ui/anim/A1/A2/A3/A12/A13/A14-*-strip.png`.
- **All of `test/test_sonos.py`** (about 3300 lines; also `test_sonos_buttons.py` and `test_sonos_extra.py`). Tests that use `_step`, `next` and `prev`: 14 matches in `test_sonos.py` and 5 in `test_sonos_buttons.py` (`ffwd`/`rewind`, `:103-167`). Existing skip tests that press `next`/`prev` twice quickly could be affected by the trust window. The brief says "every existing Sonos test passes unchanged", so the window must not change results for a clock that jumps by `GROUP_CACHE_SECONDS` (`World.press`, `test_sonos.py:1159-1164`, which advances the clock between presses).
- **`test_ui_render.py` tier tests:** `test_tiers_down` (`[40-15]`, `[60-10]`), `test_tiers_up`, `test_tiers_ignore_short_bursts`, `test_fps_cap`, `test_ambient_guard` (keys in `plan.json` V1 `REQUIRED`, `:71-75`). The ruling 11 "tier per animation" change risks `tiers_down`, `tiers_up`, `tiers_ignore_short_bursts` and `late_frames_are_skipped`. Also `test_retarget`, `test_updates_do_not_cut`, `test_travel_runs_24_frames` (Travel at least 24 frames), `test_crossfade*`, `test_spin_cache`, `test_scene_made_once`.
- **Docs-reading tests (these break on doc edits):**
  - `docs/UI.md` must hold exactly **one** python code block: `test_ui_engine.py:1581-1582`, `test_ui_input.py:1831`. The new "The app" section must not add a fenced block marked python (use ```` ``` ```` plain or ```` ```bash ````/```` ```json ````).
  - The `## Input model` section needs the seven `| \`kind\` |` rows and seven timings (`test_ui_input.py:1807-1827`). It must contain no fenced block (`:1832`). The layout table row `| \`input.py\` | ... | exists |` (`:1819`) must stay exactly one.
  - `UI.md:40` row `| \`app.py\` | The app that ties it together. | not yet |` should change to `exists`. Any test on the `app.py` row? Not found, so it is safe.

## 5. Docs to update (ruling 14)

- **`docs/UI.md`**: headings `What it is :3`, `Layout :23`, `Bands :52`, `Adding a scene :103`, `Input model :165`, `Screens :228`, `Fonts and licences :336`, `Rendering :353` (sub: `Trying it on the box :510`, `Checks on the box :545`), `Timing the engine with tools/pi_bench.py :558`, `The parity fixture :594`.
  - Put the new `## The app` after `## Rendering` and before `## Timing the engine` (`:558`).
  - Change the layout row `:40` (`app.py ... not yet`). Add rows for `settings.py` and `adapters.py` (and `states.py` if split) to the table at `:34-40`.
  - Brightness default: `:484` and `:527` (and `tools/ui_demo.py:8`, `:83`).
  - How to update a `gizz` box over SSH goes in "The app".
- **`docs/Trixie Setup.md`**: `What changed vs. the original instructions :7`, `Pin map :19`, `Setup :35`, `Updates :118`, `gizzstream additions :308`, `Playing on Sonos :327` (the last section; the file ends at `:355`). Add `## Trying the new screen` after `## Playing on Sonos` (end of file), or as a `###`-level entry in `## gizzstream additions` (`:308-325`). It is a top-level feature section like Sonos, so a new `##` at the end fits best.
- **`docs/CODEMAP.md`**: headers carry file counts:
  - `timemachine/ui/ (11)` at `:38`, whose description says "the app uses only the press guard in `input.py` and `screen_flags` in `display.py`" (stale after this build). Add `app.py`, `settings.py`, `adapters.py` (and `states.py` if split).
  - `timemachine/ (63)` `:18`, `test/ (69)` `:81` (add `test_ui_app.py`), `tools/ (3)` `:98` (add `ui_switch.py`), `plans/ (186)` `:119` (add `ui-app/`), and the root `. (366)` `:6`. These counts are "tracked files below", so rebuild them from `git ls-files` at close.
  - The `main.py` line `:20` ("picks the app module") and the `docs/ (12)` header (counts only change if a doc is added).
- **`docs/DEPENDENCIES.md`**: table row `:17` `gpiozero` "Used in" gains `ui/display.py` and `ui/app.py`. Also `numpy | ui/` and `Pillow | controls.py, ui/` (`:18`, `:20`) already cover `ui/`.
- **`docs/CONTEXT.md`**: headers `What it is :6`, `Relation to upstream :13`, `Who it is for :21`, `Domain terms :27`, `Live now :40`, `Not live :51`, `New screen: design intent :56`. Update `Not live :51-54` (it says "nothing in the app uses it yet", "The app and the menus are next") and `Live now :40` (the `UI` switch to try the new screen). `:64` says classic stays the default until the last build, which still holds.
- **`docs/ARCHITECTURE.md`**: headers `Shape :6`, `Startup :15`, `Module dependencies :25`, `Threads and locks :34`, `State :56`, `Files on disk :64`, `Updates :83`, `Archives and tapes :100`, `Players :108`, `Screen :118`, `New UI engine :125`, `Testing :142`, `Traps :153`.
  - `Startup :15` (steps 1-5; `main.py` selects by `UI`, `MODULE` stays). `Shape :9` also says `main.py` picks the app by `MODULE`.
  - `Threads and locks :34-54`: the table `:36-45` already has a `ui-renderer` row ("Not started by the app yet", stale); add the app thread, player worker, input tick (`ui-input-tick`) and pre-build rows.
  - `Players :108-116`: add the skip trust window and `jump_to`.
  - `Module dependencies :29` says "`ui` modules import nothing from the rest of the package", which needs an exception for `app.py` and `adapters.py`.
  - `Files on disk :64-79`: add `~/.gizzstream/ui.json`. `New UI engine :127`, `:133` (stale "No `UI` option exists yet", "The app does not import them yet"). `Testing :142-151`: add the new fakes.
- **`agents/IMPLEMENTATION.md`**: change log form is under `## Change log` (`:16`), newest first. An entry is `### YYYY-MM-DD <feature>` (or `(PR #n)`), then one or two lines (what was added, what the owner must do, one "For `<next build>`:" note), then `Report: \`plans/<feature>/REPORT.md\``. See `:18-21` (ui-render). Add `### <date> ui-app` above `### 2026-12-14 ui-render`. The baseline line `:14` says "Next planned build: `ui-app` (order in `docs/CONTEXT.md`)", which is stale.

## Risks and open questions

1. **Brightness default vs a test.** Changing `Display` and `ui_demo.py` to 0.65 breaks `test/test_ui_render.py:3658` (`brightness 0.8` in the paste-back header). `test_demo_flags` (`:3459-3483`) passes an explicit value, and `:693` uses explicit `0.8`, so only `:3658` needs its expected text changed. The brief says ruling 4 changes the default; the test file is released (`test/`), so update `:3658` to 0.65. Docs `UI.md:484`, `:527` and `tools/ui_demo.py:8`, `:83`.
2. **Test names must follow the `test_<key>__<detail>` rule** for the V1 check to count them. No such list exists yet (the validation-plan author must write the `REQUIRED` map for `test_ui_app`, and the spec must give the keys). Hand the brief's twelve validation bullets over as keys.
3. **`FakeButton` and `FakeRotaryEncoder` do not simulate gpiozero.** Direct callback calls are the established pattern (`Gpio.press` etc., `test_ui_input.py:1152-1160`), and MEMORY.md says to test handlers without threads. To satisfy "one knob step moves the Dial one detent" (no double turns), the test must build a board with the new wiring and assert that `when_rotated` and `when_held` were never set on any device. The fake devices make no `when_held` attribute unless assigned, so `hasattr`/`vars` checks work. A "set raises" fake (MEMORY.md: make fakes raise on anything not implemented) would catch accidental use.
4. **No fake clock drives the app's threads.** The brief wants no real sleeps over a few ms, while the app has real waiting (250 ms coalescing, 3 s reconcile, 20 s Travel timeout, 45 s ambient, 30 s Dial idle, 60 min sleep, 60 s Wi-Fi). The design needs an injected clock plus an explicit `step()`/`tick(now)` on the app, as `Renderer.step()` does (`ARCHITECTURE.md:149`). The R1 test (a handler returns in under 5 ms while the player blocks 10 s) needs a real thread and a real, released `Event`. This is the "real threads only to prove a lock holds" case (MEMORY.md).
5. **Sonos window test needs a lagging fake speaker.** `Speaker` has none (see claim table). Extend it with a `lag_s` and a "reports the old track until `clock.now >= t`" property. That edits `test_sonos.py`, which is allowed in `test/` but means "existing tests pass unchanged" must be checked with the default `lag_s = 0`. Alternatively write the lagging subclass in `test_ui_app.py` so existing tests cannot change. `World.press()` advances the clock by `GROUP_CACHE_SECONDS` per press (`:1161`), so the "three `next()` 0.5 s apart" test must not use `press`.
6. **`main.py` is untestable as it is** (item 2): the module-selection test needs a refactor to a pure function or an `ast` lift/child process. Decide in the spec; I recommend a pure function.
7. **First test of `Time_Machine_Board.__init__`.** No test constructs it today (`grep Time_Machine_Board(` is empty in `test/`). The `with_screen=False` test builds it on the conftest fakes. `controls.screen(desc)` reads `~/.screen_desc` when keys are missing (`conftest.py:347-349` comment), so set `HOME` to `tmp_path`.
8. **Doc tests constrain the doc edits** (see item 4): one python block in `UI.md`, none inside "Input model", exactly one `| \`input.py\` |` row ending `| exists |`.
9. **`docs/Trixie Setup.md` has a space in its name.** MEMORY.md ("approval gate cannot read a release path with a space"): the brief releases `docs/` as a folder, which is the right form. Do not list the file by name.
10. **Run time.** The full suite takes 87 to 104 s, and `test_ui_render.py` took 6 to 30 s depending on load. The new `test_ui_app.py` adds to the V1 budget (`PYTEST_LIMIT_S` 245 in the last plan). Pre-built transition tests that compare frames against the strips cost seconds each (the render tests share a module-level record cache, `test_ui_render.py:84-111`); reusing that fixture avoids a large rise.
11. **Not verifiable here (no run tool):** the actual counts and times above come from `coding-flow-state.md`, not from a run today. If a baseline run is needed before the build, the orchestrator must run `~/.venvs/gizzstream/bin/python -m pytest test/ -q` through one executor dispatch.
