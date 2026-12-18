DISCOVERY NOTES: art-packs, area settings / tools / tests / docs (main = 4949735, read only). I did not run anything, so the test count and runtime are taken from recorded files.

## Brief claims checked
- settings.py `SETTING_KEYS` :28: holds. It is a 7-tuple: visuals, ambient_delay_s, fps_cap, seen_dial_hint, brightness, tour, bands.
- `Settings` :32: holds.
- `load` :157: holds.
- `apply` :191: holds. It is one line, `theme.set_overrides(settings.bands or None)`.
- `save` :220: holds. It writes only a key that is new or changed since load.
- app.py :1210-1211: holds. `ui_settings.load(known=collections)` then `ui_settings.apply(settings)`.
- pi_bench `run_math` :66, `math_lines` :100, `main` :173: all hold.
- setup.py `package_data` :61: holds. `ui/art/` is listed file by file (:76-102), with no glob. A new art file needs its own entry; `overlay.py` needs none (see setup.py below).
- `tools/` not packaged: holds. `packages=[` is at :24 and I did not read it, so I did not confirm `overlay.py` is covered, but `timemachine.ui` is already a package.
- Updater never touches `~/.gizzstream/art` or `ui.json`: holds, with one correction. The code is `timemachine/updater.py`. `default_data_dir()` is `~/.gizzstream` (:145). It uses only `update.json` (:243), `healthy` (:245) and `rolled-back` (:252). Its git steps are `checkout --no-overwrite-ignore --detach` (:368) and `checkout -f --detach` (:569), and `git clean` is never run (:560). The updater does not touch the art folder, but `~/.gizzstream/` also holds `wifi-backup.json` (`timemachine/wifi/backup.py:17`), so `push` must never sync `.gizzstream/` itself.
- `scenes.SCENES` has 28 names: holds (`scenes.py:1510-1517`, nine general plus 19 new).
- Test count and timing: holds. `plans/viz-scenes/validation/results/20261217T191223Z-run-dfb176/checks/run/V1.stdout.txt` says `ok: 4613 tests passed (871 from test_viz_scenes.py)`. The planted-pass XML is an older run (3639 tests, 168.9 s), so ">190 s" is not recorded there and I could not confirm it.
- GZ-D-042 and D-625: hold (see item 5).

**One real conflict in ruling 9 (`push`).** The brief says `ssh <user@host> sudo -n systemctl restart timemachine`. The box's sudo rule (`timemachine/bin/trixie/install_service.sh:52-53`) allows only these two commands, matched exactly:
- `/usr/bin/systemctl restart timemachine.service`
- `/usr/bin/systemctl restart --no-block timemachine.service`

The name `timemachine` without `.service` does not match, so `sudo -n` would be refused on a correctly installed box. `tools/ui_switch.py:21` already uses `["sudo","-n","systemctl","restart","--no-block","timemachine.service"]`. The brief's own H-check deploy line uses the short name, but that one is typed with a password. The architect should settle which restart command `push` runs, and the test must pin it.

## 1. settings.py
- `SETTING_KEYS` :28, `Settings` dataclass :32-45. Fields are plain defaults (`visuals: bool = True` :35). `file` and `loaded` are non-compared fields (:44-45). A new `art: bool = True` goes in the tuple and the dataclass.
- `load` :157-188.
  - A missing file gives defaults with `logger.info("No ui.json; using the defaults")`. A bad or unreadable file gives defaults with a warning.
  - Typed keys are checked in the dict at :174-176, e.g. `"visuals": lambda v: isinstance(v, bool)`. The loop at :177-183 sets the value if it is OK. Otherwise it logs `logger.warning("ui.json: %s has the wrong type; using the default", key)` (:183).
  - So `art` is one more line in that dict, and a non-bool takes the existing log line.
  - After the loop, `result.file = data` and `result.loaded = deepcopy({key: getattr(result, key) for key in SETTING_KEYS})` (:186-187).
- `apply` :191-193 hands only `bands` to `theme`. There is no other module-level state in `settings.py`. Overrides live in `theme.set_overrides`, reset by the test fixture `overrides_reset` (`test_ui_app.py` ~:2785).
- The "art on/off" switch has no existing home. Options are a module-level flag in `overlay.py` set from `apply` (`settings.py` imports only `scenes`, `theme` and the stdlib per its docstring :7, so importing `overlay` there needs the docstring and import bound reviewed), or a `theme`-style setter. Either way it must be reset by tests, as `overrides_reset` does.
- `save` :220-249. `out = dict(settings.file)`, then for each key in `SETTING_KEYS` it writes only if `key not in settings.loaded or value != settings.loaded[key]` (:231-234).
  - Careful: `loaded` is built from `SETTING_KEYS` at load time. A file without `art` still has `loaded["art"] = True` (the default), so `save` does not add it, which is what ruling 8 wants.
  - A `Settings()` made by hand (not loaded) has `loaded == {}`, so every key is written. That is existing behaviour (`test_settings__a_missing_file_makes_no_broken_copy` saves `Settings()`).
- Tests of settings are all in `test/test_ui_app.py`, a section starting ~:2570 with imports `ui_settings`, `settings_scenes`, `settings_theme` and `settings_viz` (:2570-2573). Names are `test_settings__<sentence>`.
  - Defaults, :2597, equality against `ui_settings.Settings(visuals=True, ambient_delay_s=45, ...)` :2601. Adding `art` to the dataclass keeps that equal only if the default is `True`.
  - Wrong-typed key, :2616.
  - Save keeps owner keys, :2662.
  - Broken-file handling, :2695-2777.
  - Overrides reach theme, :2785.
  - Pattern: `tmp_path` file, `caplog`, `monkeypatch.setenv("HOME", ...)`.
  - Other users of `settings`: `test_show_end.py:16`, `test_this_day.py:11`, `test_ui_menus.py:1782`, `test_ui_polish.py:213`, `test_viz_scenes.py:38`.

## 2. tools/pi_bench.py
- Imports the repo through `sys.path.insert(0, ROOT)` (:22-24). Engine modules are imported inside `load_engine()` (:34-43) into a `SimpleNamespace(np, Image, records, scenes, theme, viz)`. New imports (`artpack`, `overlay`, `screens`) must go inside `load_engine` too. A test checks that loading the file imports no `timemachine` and no hardware modules (`BENCH_IMPORT_PROBE`, `test_ui_engine.py:1509-1520`).
- Constants :26-31: `COLLECTION="GratefulDead"`, `DATE=(5,8,1977)`, `FRAMES=60`, `FRAME_TIME=0.05`.
- `ms(fn, n=FRAMES)` :57, with one untimed warm-up call.
- `run_math(eng, rotation)` :66-97 loops over `eng.scenes.SCENES`, builds the scene with `viz.make_scene(name, COLLECTION, DATE, colors)`, and times `to_panel_bytes(scene, scene.frame(3 + i/20), rotation)`. It then times the record spin and the "new show" record art, and returns `(draw, record_ms, art_ms)`.
- `math_lines(draw, record_ms, art_ms)` :100-105 returns exactly 2 lines: `scenes ms: a=1.2 ...` and `record ms: X   new-show art ms: N`.
- `main(argv=None, scene_seconds=6.0)` :173-184 does `parse_args`, `rotation = 270 if flip else 90`, `eng = load_engine()`, `run_math`, `math_lines`, and `run_screen` if `--screen` (:180-181). It prints `--- paste this back ---` and the lines, then returns 0.
- `--screen` flag :49. `run_screen` :152-170 opens the display, times the push, plays each scene via `play_scene` :136, and returns `push ms:` and per-scene `name: X fps, worst N ms` lines. Color flags are `--rgb`/`--bgr` (mutually exclusive) and `--flip`.
- Reference lines to port from `plans/viz-scenes/design/bench_viz2.py`:
  - First frame, :50-57. Per scene, `t0 = perf_counter(); sc.frame(0.0)`, printed as `first-frame ms: name=N ...` (:69).
  - Overlay, :59-74. Uses `pack = pack_for("GratefulDead", ...)`, a swirl scene, `idx = sc.frame(1.0)`, and `im = Image.new("RGB",(viz.W,viz.H))`. It prints `overlay ms: stencil=%.2f sprites=%.2f` from `ov.index(idx, 20+i/20)` and `ov.paint(im, 55+i/20)`, then `ambient picture ms: plain= stencil= sprites=` from `ms(lambda i: whole(t, ov))`. Its local `ms` uses n=100, while the repo's `ms` uses FRAMES=60.
  - The reference `whole()` is `viz.to_panel(gizz_art.ambient_picture(sc, overlay, t))`. In the port, use `screens.ambient` or `scene_frame` (with the new `overlay` argument) plus `to_panel`.
  - The reference is gated by `if ov:`, and the existing math-only test requires exactly 2 lines. The new lines must always print, or the test's `len(lines)==2` changes.
- Existing pi_bench tests:
  - `test_ui_engine.py:1505-1660`: `test_pi_bench_imports` (fresh interpreter), `..._flags_are_checked`, `test_pi_bench_math_only` (subprocess, 60 s timeout).
  - `test_pi_bench_math_only` asserts `len(lines)==2`, `re.fullmatch(f"scenes ms:{pairs}", lines[0])`, `re.fullmatch(r"record ms: \d+\.\d   new-show art ms: \d+", lines[1])`, and that the block is last. The port has to update this test.
  - `test_pi_bench_screen_on_fakes` (:1589-1653) monkeypatches `bench.run_math = lambda eng, rotation: ({"swirl":1.0}, 2.0, 3.0)` and asserts `block_lines[:2] == ["scenes ms: swirl=1.0", "record ms: 2.0   new-show art ms: 3"]`, then `block_lines[2]` is the push line and `[3:]` the fps lines (:1645-1651). Adding lines or changing the `run_math` return shape breaks this test, so it needs an edit.
  - More pi_bench tests are at `test_ui_render.py:3354-3700` (`load_tool`, `pi_bench_light`, `pi_bench_via_display`).
- Resident memory with stdlib only:
  - `resource.getrusage(RUSAGE_SELF).ru_maxrss` is a peak, not current. It is bytes on macOS and KB on Linux, so use `sys.platform == "darwin"`. A peak cannot show a before/after "+MB" unless the peak rises.
  - Linux current RSS: parse `VmRSS:` (kB) from `/proc/self/status`. This is the better "before and after" source on the Pi.
  - macOS has no `/proc`, so fall back to `ru_maxrss/1e6 MB` (peak).
  - A pure-stdlib way to read current RSS on macOS is not available without `ctypes` or `ps -o rss= -p <pid>` (a subprocess). I did not verify either on this machine. The architect should decide whether peak is acceptable on the Mac, with the Pi (Linux `VmRSS`) as the real check.
  - The line `art packs: <bands> converted in <ms> ms, +<MB> MB` has no model in `bench_viz2.py`; it is new.

## 3. Other tools and their test patterns
- Tools: `render_screens.py`, `ui_demo.py`, `ui_switch.py`, `pi_bench.py`. Nothing else, and no `tools/__init__.py`.
- Import style: `ROOT = dirname(dirname(abspath(__file__)))` then `sys.path.insert(0, ROOT)` (`pi_bench.py:22-24`, `ui_demo.py:30`). `render_screens.py:116` inserts ROOT inside `main`. `ui_switch.py` imports no package at all and loads `optionsfile.py` by file path.
- Argparse: `argparse.ArgumentParser(description=...)` in a `parse_args(argv)` or inside `main(argv=None)`, with `main` returning an int and `sys.exit(main())` under `__main__`. `ui_switch.main` catches `SystemExit` and returns `stop.code` (:61-64), with exit codes 0, 1 and 2 documented in its docstring.
- The `ssh`/`rsync` fake is an injected runner. `ui_switch.main(argv=None, run=subprocess.run)` (:56) takes `run`. `test_ui_app.py:45-53` is `RunRecorder`, which records `(argv, kwargs)` and returns `SimpleNamespace(returncode=code)`. Tests load the tool from its file, `load_switch` (:37-42):
  - `importlib.util.spec_from_file_location` with `monkeypatch.setattr(sys, "path", list(sys.path))`.
  - They assert the exact argv (`RESTART_ARGV` :25) and `"shell" not in kwargs` (:129-136).
  - They test a refused restart by `RunRecorder(code=1)` (:146-156) and a missing binary by a `run` that raises `FileNotFoundError`.
  - Reuse this shape for `push`. There is no fake-on-PATH example in the tests (a grep for `setenv("PATH"` and `fake_bin` found nothing).
- `conftest.py` also has an autouse `shell_calls` fixture (`test/conftest.py:306-322`) that replaces `os.system`. It does not cover `subprocess`.

## 4. Test harness and the viz-scenes validation shape
- Pytest config: `tox.ini` (`[testenv] deps = pytest; commands = pytest`) has no `[pytest]` section. There are no markers, no `pytest.ini`, and no `pyproject.toml`. The venv is `~/.venvs/gizzstream/bin/python`.
- `test/conftest.py`:
  - Fakes for board, digitalio, adafruit_rgb_display (`FakeST7735R`, `FakeBlockST7735R`), gpiozero and mpv are installed unconditionally (:232-248).
  - `FakeClock` :43 (`now`, `__call__`, `advance`), fixture `fake_clock` :326, `make_panel` :331, `screen` :344.
  - Autouse `_screenshot_of_last_image` and `shell_calls`.
  - `test_archivary.py` is ignored unless `GIZZ_ARCHIVE_TESTS=1`.
  - No network guard in conftest. The network ban comes from the validator's `no_network.py` plugin.
- `plans/viz-scenes/validation/` layout (copy for `plans/art-packs/validation/`):
  - `plan.json`: `"contract": "mason-validation/1"`, `"feature"`, and `checks[]`.
    - The `V1` script check has `"kind":"script"`, `"run":["python3","plans/viz-scenes/validation/v1-viz-scenes-tests-pass.py"]`, `"target_free":true`, `"before":{"expect":"fail","signature":"V1: no test passed from test/test_viz_scenes.py"}`, `"after":{"expect":"pass"}`, `"timeout_s":1560`.
    - Its `pass_control` runs the same script with `--xml plans/.../v1-planted-pass.xml`, `"from":"base-output"`.
    - `H1` to `H4` are `"kind":"human"` with `human.look_at` (numbered steps, the commands, where they run) and `human.pass_when`.
  - `v1-viz-scenes-tests-pass.py`. The `--xml FILE` mode judges a saved JUnit XML, with no git or venv needed.
    - Exit codes: 0 holds, 1 fails, 2 cannot evaluate.
    - Default mode: `need_git()`; then pytest runs through `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network -p count_collected --junitxml=...`.
    - Environment is cut to `KEPT_ENV` plus a temp `HOME` and `TMPDIR`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<validation dir>`, `GIT_ALLOW_PROTOCOL=file`; `PYTEST_LIMIT_S = 1500`.
    - `judge()` parses testcases. A failure or error is a problem, and a skip is a problem (`skipped`). It requires a passing test from each `REQUIRED` module (here `("test_viz_scenes",)`). It also needs `len(cases) >= max(BASE_TESTS, collected)`, `BASE_TESTS = 3569`, which is how a short run is caught.
    - `not_covered()` matches `test_r(\d+)_\w*(?:\[(.*)\])?$`, so tests must be named `test_r<n>_...` with scene names as whole dash-separated id parts. For art-packs the architect picks the naming rule (the brief gives none). `BASE_TESTS` should become 4613.
  - `no_network.py`: a pytest plugin with a `sys.addaudithook` that logs and refuses non-local `socket.connect`, `sendto`, `sendmsg`, `getaddrinfo` and `gethostbyname`. It writes to `V1_NETWORK_LOG`.
  - `count_collected.py`: a pytest plugin that writes `len(session.items)` to `V1_COLLECTED_LOG` at `pytest_collection_finish`.
  - `v1-planted-pass.xml` (440 KB; use `Read` with offset/limit or `grep`): a JUnit XML from a real run (the root attributes are `tests="3639" time="168.897"`). For art-packs it needs a fresh one with at least one passing `test_art_packs` case.
  - `results/<timestamp>-dry-<id>/` and `results/<timestamp>-run-<id>/` hold the validator's output: `report.json`, `report.md`, `checks/{forward,reverse,pass_control,run}/V1.stdout.txt`, and `human/H1..H4.json`. These are generated and not for the architect to copy.
  - The brief's "Close limit" wording matches the 1560 s `timeout_s`. The validator's pytest runs about 169 to 270 s on the Mac.
- `test/test_viz_scenes.py` (the previous build's test file) already has a packaging test that reads `package_data` as a literal without running `setup.py` (`pk_package_data()` :2708, tests :2734-2764, D-623). It is the model for any packaging test.
- `plans/viz-scenes/design/gizz_art.py` is imported by tests ("found from the repo root like any other file", per the V1 docstring).

## 5. Docs and decision ids
- `docs/UI.md` headings (line numbers):
  - `## The app` :749; `### Pre-built transitions` :883.
  - `### Settings` :912, with a key table :917-925 (`visuals`, `tour`, `ambient_delay_s`, `fps_cap`, `seen_dial_hint`, `brightness`, `bands`). Add an `art` row. The prose at :930-935 names `seen_dial_hint` and `visuals` as the app-written keys. :937 says "The app reads the file once at start, so restart after an edit." Also `### Updating a gizz box over SSH` :939 and `## The menus` :946.
  - `## Timing the engine with tools/pi_bench.py` :1065, to :1099 (paste-back paragraph :1098-1099), then `## The parity fixture` :1101.
  - There is no "Art packs" heading yet.
  - Best fit: a new `### Art packs` after `### Settings` (:912-937) and before `### Updating a gizz box over SSH` (:939). This is inside "The app", next to the `art` key. Alternatively a new `##` between :1099 and :1101.
  - Other existing art mentions: "### The scenes" :93, "### Overrides" :183.
- `docs/CODEMAP.md`:
  - `### timemachine/ui/ (19)` header at :39. Entries are at :41-59. `artpack.py` is :45 (reads band art, read only), `settings.py` is :57, `prebuild.py` :58. `overlay.py` goes after :45, and the count becomes 20.
  - `#### timemachine/ui/art/ (27)` :61-63.
  - `## tools/ (4)` :138-143 (`pi_bench.py` :140, `ui_switch.py` :143). `tools/art_pack.py` goes here, and the count becomes 5.
  - The test list (:112-136) has no `test_viz_scenes.py` entry. `test_art_packs.py` would go there; I did not check for a missing viz-scenes entry.
  - :44 says `scenes.py` has 28 scenes.
- `docs/ARCHITECTURE.md`:
  - :12: `tools/ui_switch.py` sets `UI` and does not import the package.
  - :41: the import-bound lines (menus, optionsfile).
  - :189: the "Art packs" paragraph (artpack.py read only, `roses`/`flash` wallpaper, `dvd` icon, untrusted art).
  - :191: the "Settings" paragraph.
  - :199: the tools line. :232: `ui_switch` testing note (injectable `run`).
  - Add `overlay.py` near :189, and add `tools/art_pack.py` and its `push` near :12 and :232. It does not say where the updater and `~/.gizzstream` are described; :94 has the options-file table row.
- `README.md` has no mention of art, packs, stencil or visualizer (my search found none). Its first line in CODEMAP says it is "upstream readme, partly stale". So no README change is needed unless the architect wants one (the brief lists it as releasable).
- `agents/IMPLEMENTATION.md`:
  - `## Change log` :16, newest first. `### 2026-12-17 viz-scenes` is at :22 and `### 2026-12-17 show-end` at :18. A new `### 2026-12-17 art-packs` entry (one or two lines, then a pointer) goes above :18.
  - The existing entries end with a "decisions" pointer, e.g. `(decisions GZ-D-030 to GZ-D-042)` at :24.
- Decision ids:
  - They live in `plans/viz-scenes/AMENDMENTS.md`, not in a global log. The GZ-D range is at :9 ("GZ-D-030 to GZ-D-042 are the owner's VZ-1 to VZ-13, in order") and the table at :23-25 shows GZ-D-040 `art` "in build 2". The D-n series is at :153-158, last D-625 (:158).
  - `plans/viz-scenes/BRIEF.md:102-103` maps VZ-8 = GZ-D-037, VZ-9 = GZ-D-038, VZ-11 = GZ-D-040.
  - Series hold: GZ-D-042 and D-625 are the latest. Continue from D-626, and for GZ-D from GZ-D-043 if new owner decisions arise. The brief says the new GZ-D-043 or later is not needed.
  - The latest GZ-D-029 is show-end per IMPLEMENTATION.md:20. Per the brief, GZ-D numbers are the owner's.

## Other facts for the architect
- The existing math-only and `--screen` pi_bench tests (`test_ui_engine.py:1574-1577`, `:1645-1646`) pin the paste-back block to exactly 2 lines. Ruling 10's new lines force edits there, and the build must not break the import bound (no `timemachine` import at load).
- `settings.py` is "imports only `scenes`, `theme` and the standard library"; an `art` flag applied from `apply` must live where `overlay`/`anim` can read it without a cycle (`anim` already imports `screens`/`prebuild`).
- `tools/art_pack.py` will `import timemachine.ui.artpack` etc., like `pi_bench.py`, so put `sys.path.insert(0, ROOT)` first and keep package imports inside functions (the same load-time rule).
- Not verified: whether Pillow and numpy versions on the Mac venv match `requirements.lock.txt` (`requirements.txt` has `Pillow` and `numpy` unpinned), and the real macOS RSS method above.
