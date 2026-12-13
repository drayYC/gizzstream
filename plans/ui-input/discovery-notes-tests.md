# Discovery: tests and validation harness for ui-input (read-only, repo at e663b6e)

Nothing was run. Everything below is from reading files.

## Brief claims checked

| Brief claim | Result | Evidence |
|---|---|---|
| `test/conftest.py` `FakeButton` and `FakeRotaryEncoder` record their constructor arguments | holds (with a caveat) | `test/conftest.py:43-70`. `FakePin.__init__(*args, **kwargs)` stores `self.args` and `self.kwargs`. `FakeButton(FakePin)` is just `pass` (`:61-62`). `FakeRotaryEncoder` adds `self.steps = 0` (`:65-70`). |
| `livemusic.py` cannot be imported by tests | holds | `test/test_sonos.py:2816` ("livemusic.py runs the whole program when imported"). `docs/ARCHITECTURE.md:110` says the same. |
| Tests lift single functions with `ast` (`docs/ARCHITECTURE.md:110`) | holds | The helper is `lift` at `test/test_sonos.py:2821-2828`. |
| `setup_buttons` is at `controls.py:422-431` with no `bounce_time`; Day `hold_time=0.3`, Year `0.5`, Select `hold_time=2, hold_repeat=True` | holds | `controls.py:422-431`. Month `:423`, Day `:424` (`hold_time=0.3, hold_repeat=False`), Year `:425` (`hold_time=0.5`), rewind, ffwd, play_pause, Select `:430`, stop `:431`. |
| `setup_knobs` is at `controls.py:396-420` | holds | `controls.py:396-420`. |
| Pin factory is lgpio (`docs/Trixie Setup.md:13`) | holds, loosely | Line 13 reads "nothing imports it (gpiozero uses lgpio)". Line 48 installs `python3-lgpio`. |
| `livemusic.py:94-118` `button_handler` | differs slightly | The function is at `livemusic.py:95-120` (docstring at 96-101, `run` at 103-111, `inner` at 113-117). The behaviour matches: `run` does `free_event.wait()` then `clear()`, and `inner` starts a daemon thread. `inner` also returns early when `MENU_ACTIVE` is set (`:114`). |
| `ffwd_button` / `rewind_button` at `livemusic.py:461-500` sleep `button._hold_time` | holds | `rewind_button` is at `:461` and sleeps at `:464`. `ffwd_button` is at `:482` and sleeps at `:485`. The longpress handlers are at `:475` and `:497`. |
| Wiring at `livemusic.py:1240-1265`, `when_pressed` lines at `1244-1265` | holds | `:1244-1265`. The `when_pressed` lines are `:1244, 1247, 1250, 1253, 1256, 1259, 1260, 1261`. The Month `when_held` line is `:1264`. |
| `timemachine/ui/` has `theme.py, viz.py, scenes.py, records.py`; `__init__.py` imports nothing | holds | `timemachine/ui/__init__.py` is a docstring only (lines 1-9, ending "Nothing in the box uses this package yet."). |
| `docs/CONTEXT.md:18`, `:53` | holds | `:18` is "The box can still start 78 rpm mode ... from long button presses". `:53` is "the app does not use it". |
| `docs/ARCHITECTURE.md:123` | holds | "Two long presses still reach unmaintained parts. Holding Month about 5 s ...". |
| `docs/CODEMAP.md:37` | holds | `docs/CODEMAP.md:37` reads "### timemachine/ui/ (5) ... not used by the app yet". Line 18 gives the `timemachine/` count as 55. |
| `docs/Trixie Setup.md:60` says `git checkout trixie` | holds | `docs/Trixie Setup.md:60`. |
| The pattern to copy is `plans/ui-engine/validation/` (V1 script reading JUnit XML, planted-pass XML, `no_network.py`) | holds | All three files exist. See item 3. |
| The sonos pattern has JUnit XML reading | holds | `plans/sonos/validation/v1-sonos-tests-pass.py`. |
| The brief says the new tests are in `test/test_ui_input.py` | not found yet | The file does not exist. `plans/ui-input/` holds only `BRIEF.md`. This is the expected "before" state. |

The brief says "livemusic.py" lines other than the wiring do not change. Nothing found contradicts that.

## Item 1. The fakes in `test/conftest.py`

Verified facts:
- `install_fakes()` (`conftest.py:115-128`) puts these into `sys.modules` unconditionally: `board`, `digitalio`, `adafruit_rgb_display(.st7735)`, `mpv`, and `gpiozero` with `LED=FakeLED, Button=FakeButton, RotaryEncoder=FakeRotaryEncoder` (`:124`). It runs at conftest import (`FAKES = install_fakes()`, `:131`), before any `timemachine` import.
- `FakePin` (`:43-46`) stores `args` and `kwargs`. It has no `bounce_time` parameter, because it takes `**kwargs`. So `bounce_time=0.03` is accepted silently and lands in `.kwargs["bounce_time"]`. `hold_time` and `hold_repeat` likewise land in `.kwargs`.
- `FakeButton` has no attributes beyond `args` and `kwargs`. It has no `when_pressed`, `when_released`, `when_held`, `is_pressed`, `_hold_time` or `is_held`. There is no firing method.
- Callbacks are not declared on the fakes. They are plain instance attributes, because `FakePin` defines no `__slots__` (that is how `TMB.x.when_pressed = ...` works on a fake).
  - A test can set `fake.when_pressed = f` and fire it with `fake.when_pressed(fake)`.
  - Nothing fires callbacks for you.
  - `when_rotated_clockwise` and `when_rotated_counter_clockwise` do not exist. They would be set the same way, as plain attributes.
- `FakeRotaryEncoder` (`:65-70`) is a `FakePin` plus `steps`. The docstring says "a test turns a knob by assigning to it". It has no `value`, `threshold_steps` or `is_active`. `controls.py` passes `max_steps=0, threshold_steps=...` as kwargs, which land in `.kwargs`.
- `encoders` fixture (`:221-224`) returns three bare `FakeRotaryEncoder()` objects. There is no fixture for buttons and none that builds a `Time_Machine_Board`.
- `FakeLED`, `FakeST7735R`, `FakeMPV`, `FakeTape` and `FakeArchive` are the other fakes. `FakeMPV.command` raises `NotImplementedError` for anything except `loadfile` (MEMORY.md "Make fakes raise on anything they do not implement").
- The autouse fixtures are `_screenshot_of_last_image` and `shell_calls`. `shell_calls` patches `os.system`, so a test that builds a board or player does not run `sudo`.

How a test can get a `Time_Machine_Board` from the fakes (no existing test does):
- `Time_Machine_Board.__init__` (`controls.py:388-394`) calls `setup_events`, `clear_events`, `setup_knobs(mdy_bounds)`, `setup_buttons()` and `setup_screen(screen_desc)`.
- `setup_knobs` returns early if `mdy_bounds is None` (`:397`), so no knobs are built.
- It also calls `self.get_knob_sense()` first (`:399`). I did not read that function. Check whether it touches hardware or files before calling `Time_Machine_Board()` in a test.
- `setup_screen` calls `controls.screen(screen_desc)`. The `screen` fixture builds it with a full dict, because a missing `psychedelic_row` or `bgr` makes `controls.screen` read `~/.screen_desc` (`conftest.py:208-218`). The `Time_Machine_Board()` default `screen_desc={"upside_down": False}` is therefore not safe as is. A test needs `screen_desc={"upside_down": False, "psychedelic_row": False, "bgr": False}`.
- `retry_call` in `controls.py:57-59` is a plain call, so the fake classes are used directly.
- Cheaper alternative, assumption: `Time_Machine_Board.setup_buttons(obj)` can be called on a bare `types.SimpleNamespace` or `object.__new__(Time_Machine_Board)`. `setup_buttons` uses only `config.*_pin` and `Button`. The pins come from `config`, which I did not read. An import-config-before-utils trap exists (item 5).
- To check "bounce_time passed to every Button", read `.kwargs["bounce_time"]` from each fake. There are 8 buttons: `m_button`, `d_button`, `y_button`, `rewind`, `ffwd`, `play_pause`, `select`, `stop`.

## Item 2. Lifting functions out of `livemusic.py`, and what could break

The helper:
- `lift(names, **fakes)` is defined in `test/test_sonos.py:2821-2828`. It parses `LIVEMUSIC = ROOT / "timemachine" / "livemusic.py"` (`:2818`), keeps only top-level `ast.FunctionDef` nodes whose name is in `names`, asserts that all names were found, then `exec`s them into a dict initially holding only `fakes`.
- Globals are supplied as keyword arguments: for example `button_handler=lambda func: func`, `config=...`, `TMB=SimpleNamespace(...)`, `sleep=...`, `logger=...`.
- `test/test_sonos_buttons.py:25` imports it as `from . import test_sonos as ts`.
- Module-level statements are not liftable with `lift` (it takes only `FunctionDef` nodes).
- Module-level `if` and `Assign` nodes are read with `module_level_nodes()` (`test_sonos.py:3029-3030`, `return ast.parse(LIVEMUSIC.read_text()).body`). A precedent for exec'ing a module-level block exists at `test_sonos.py:3063-3074` (an `ast.If` found by `getattr(n.test, "id", "")`, wrapped in `ast.Module(body=block, type_ignores=[])`, executed against a hand-made namespace).

What a test needs to read `TMB.<button>.when_pressed = ...`:
- These are `ast.Assign` nodes. Each has a single `ast.Attribute` target: `value` is an `ast.Attribute` (`TMB.<name>`) and `attr` is `when_pressed`. The value is an `ast.Lambda` whose body is a call, `play_pause_button(button, state)`.
- The names are `TMB`, `play_pause_button`, `state`, `button`.
- No existing test walks `ast.Assign` targets on attributes of `TMB`. The nearest precedent is `test_sonos.py:3044-3055`, which matches `ast.Assign` with `getattr(node.targets[0], "id", "")` (a `Name` target). A `TMB.x.when_pressed` target is an `Attribute` chain with no `.id`, so that style would need adapting.

Existing tests that touch buttons, button handlers, `setup_buttons` or livemusic wiring:
- No test calls `setup_buttons` or `Time_Machine_Board`. A grep of `test/` for `when_pressed`, `when_held`, `setup_buttons`, `bounce_time` and `Time_Machine_Board` found nothing. Only the fakes' own definitions match `FakeButton` and `FakeRotaryEncoder`.
- `test/test_sonos_buttons.py` lifts `play_pause_button`, `rewind_button` and `ffwd_button` (`HANDLERS`, `:28`). `button_handler` is replaced with an identity function (`:53`). It passes a `SimpleNamespace(_hold_time=0.2, is_pressed=False, is_held=False)` as the button (`:62`) and a fake `sleep` that records calls (`:59`). It asserts `box.sleeps == [box.button._hold_time]` (`:113, :120`).
  - It would break if the `ffwd_button` or `rewind_button` function bodies change. The brief says they do not change.
  - A guard that wraps `when_pressed` at the wiring level leaves these tests untouched, because they never see the lambdas.
- `test_sonos.py:2816-3300` lifts other functions: `start_player`, `show_searching`, `select_tape`, and others in the `3176-3308` range. None touches buttons.
- `test_sonos.py:3033-3055` walks module-level nodes:
  - `test_startup__only_the_observers_use_the_player_at_import_outside_the_two_functions` (`:3033`) collects every `player.<attr>` used in module-level nodes and asserts `used == {"property_observer", "event_callback"}`. A guard that mentions `player` at module level would break it. The brief's `PressGuard` should not.
  - `test_startup__the_player_exists_before_both_observers_and_before_the_state` (`:3044`) orders line numbers for `player`, `follow_player`, `on_track_event`, `my_handler` and `state`. It compares relative order only. Changing the wiring lines (after `state`) does not affect it.
  - `test_startup__the_not_found_message_comes_after_the_powered_by_screen` (`:3058`) compares `source.index("Powered by") < source.index("if missing_speaker:")`. It depends on text order only.
  - `test_startup__a_missing_room...` (`:3063`) expects exactly one `ast.If` node whose test is the name `missing_speaker`. A new top-level `if` of that name would break it.
  - If `from timemachine.ui.input import PressGuard` is added at the top of `livemusic.py`, line-number comparisons shift but the relative order tests still pass.
- `test_sonos.py:1749` (`test_interface__members_livemusic_calls_exist_with_compatible_arguments`) checks the calls `livemusic.py` makes on the player. I did not read it. A guard that does not touch the player is unlikely to affect it.
- `test_harness.py:23` (`test_modules_import_under_fakes[controls]`) imports `controls` under the fakes. Adding `bounce_time` does not affect this. If `controls.py` imported `timemachine.ui.input`, it would also load that module. The brief says `controls.py` only passes `bounce_time` to `Button`.
- The `.when_held` assertion in the brief ("no `m_button.when_held` assignment remains") is new. No existing test checks `when_held`.

## Item 3. `plans/ui-engine/validation/` and where it differs from sonos

Files, `ui-engine`: `plan.json`, `v1-ui-engine-tests-pass.py`, `v1-planted-pass.xml`, `no_network.py`, and a `results/` folder holding four run folders from the runner: `...-dry-45e12b`, `...-run-04209f`, `...-run-931c63`, `...-run-27e6f1`.
- Each run folder has `report.json`, `report.md`, `adapter/001-target.stderr.txt` and `checks/<pass>/V1.stdout.txt` and `V1.stderr.txt`. The dry run has `forward`, `reverse` and `pass_control` subfolders. The last run also has `human/H1.json` and `human/H2.json` (the owner's recorded verdicts, written by the consent hook).
- There is no separate "listing file" in `validation/`. See "How `validationSha256:` is produced" below.
- Sonos has the same four top-level files (`plan.json`, `v1-sonos-tests-pass.py`, `v1-planted-pass.xml`, `no_network.py`), plus `results/` with 4 run folders and `human/H1..H6.json` in the last.

`plan.json` for ui-engine (key points quoted):
- `"contract": "mason-validation/1"`, `"feature": "ui-engine"`.
- V1: `"kind": "script"`, `"run": ["python3", "plans/ui-engine/validation/v1-ui-engine-tests-pass.py"]`, `"target_free": true`.
- `"before": { "expect": "fail", "signature": "V1: no test from test/test_ui_engine.py passed" }`, `"after": { "expect": "pass" }`.
- `"pass_control": { "run": ["python3", ".../v1-ui-engine-tests-pass.py", "--xml", "plans/ui-engine/validation/v1-planted-pass.xml"], "from": "synthetic" }`.
- `"timeout_s": 150`.
- Title: "pytest over test/ passes offline: test_ui_engine.py has a passing test for each of the spec's 27 required keys, none fail, none are skipped".
- H1 and H2 are the human checks (below).
- The sonos `plan.json` differs only in: feature and file names; `"timeout_s": 90`; the `before` signature `"V1: no test from test/test_sonos.py passed"`; 20 behaviours in the title; and six human checks H1..H6.

How the V1 script works (`v1-ui-engine-tests-pass.py`):
- It runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=<tmp>/junit.xml` (`:82-93`). It exits 2 ("cannot evaluate") if that interpreter is missing.
- Environment: only `KEPT_ENV = ("PATH","LANG","LC_ALL","LC_CTYPE")` is copied from the caller. It adds `HOME` and `TMPDIR` inside a fresh `tempfile.mkdtemp(prefix="gizz-ui-engine-v1-<run id>-")`, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<validation dir>` (so `-p no_network` resolves) and `V1_NETWORK_LOG`. The folder is removed in `finally`.
- Limit: `PYTEST_LIMIT_S = 120` (`:30`). On timeout it exits 2. `stdin=subprocess.DEVNULL`. Output goes to a file, not a pipe (comment at `:95-96`: a program started by a test could hold a pipe past the limit). Sonos used `capture_output=True`, with `PYTEST_LIMIT_S = 75`.
- It parses the XML with `xml.etree.ElementTree` and iterates `testcase` elements.
  - `failure` or `error` children count as failing.
  - `skipped` counts as skipped. In ui-engine every skip fails the check (`:148-151`). In sonos a skip is ignored when the module is `test_archivary` (`:135`).
  - A module counts as the feature's when `"test_ui_engine" in (classname or name).split(".")` (`:153`). This is a list membership test against the dotted parts, so the classname must contain the part `test_ui_engine`. Test classes appear as `test.test_ui_engine.TestArt`, which also splits to include it.
- Required names: `REQUIRED` is a dict of 27 keys (`:35-63`). `key_of(name)` strips the `[param]` suffix, requires the `test_` prefix, takes the text before the first `__`, and checks membership. The naming rule is `test_<key>` or `test_<key>__<detail>`. `test_<key>_detail` with a single underscore does not count.
  - Parameters and classes are fine. A key is covered if at least one passing test carries it.
- Verdict: exit 1 prints a `V1: ` line joining the problems: no feature tests passed, N failed or errored, N skipped, no passing test for M of 27 keys (listed), N network attempts, `pytest exited <code>`. Exit 0 prints `ok: <ran> tests passed, <n> from test_ui_engine.py, all 27 required keys covered, none failed or skipped`. Real last run: `ok: 714 tests passed, 271 from test_ui_engine.py ...` in 22.7 s (`durationMs: 22739`).
- Note the pass condition also requires `pytest` exit code 0 and no network attempts. The planted-pass path uses `judge(xml, 0, [])`.
- A new `v1-ui-input-...py` copy would change: `REQUIRED` keys, the module name string (`test_ui_input`), the prefix, the messages and the limit. Nothing in the file is feature-specific beyond those.

`no_network.py` (identical in both features; compared by reading):
- A pytest plugin loaded with `-p no_network`. It reads `V1_NETWORK_LOG` at import. It registers `sys.addaudithook(refuse_network)`. It watches `socket.connect`, `socket.sendto`, `socket.sendmsg`, `socket.getaddrinfo` and `socket.gethostbyname`. Local hosts (`localhost`, `::1`, `""`, `127.*`, paths starting with `/`) are allowed.
- Any other host is appended to the log as `<event> <host!r> during <PYTEST_CURRENT_TEST>` and then refused with `OSError`. The script fails the check on any recorded attempt.
- It watches only the pytest process, not the child processes tests start (docstring `:20-21` of the V1 script). This matters for the import-isolation child (item 4).

Planted-pass XML:
- `v1-planted-pass.xml` (ui-engine) is a one-line JUnit file: `testsuite ... tests="59"`, with the existing `test.test_harness` and `test.test_harness_hooks` cases and one case per required key under `test.test_ui_engine` (59 cases, `skipped="0"`). It includes `test.test_ui_engine.TestArt` for `test_art_cache__clear_empties_it` and `test_import_order[numpy]`-style parameterised names. The timestamp is 2026-12-13T10:09:03-05:00.
- It has no `test_archivary` cases.
- `plan.json` marks `"from": "synthetic"`, so it was hand-built or derived from a real pytest XML, not captured. The brief says the XML is "planted". How it was made is not recorded in these files. The sonos version is the same shape (51 cases, one case named `test_a_test_with_a_free_name` to show that any other name is fine).
- Assumption: it was derived from a real junit file with test names edited. I did not verify that. `spec.md` or `AMENDMENTS.md` might say. I did not read `plans/ui-engine/AMENDMENTS.md` or the rest of `spec.md`.
- A ui-input planted pass would list the existing 3 classes of files plus `test.test_ui_input` cases (one per key, with at least one `[param]` and one class case).

How human checks are declared (`plan.json`):
- Each is `{ "id": "H1", "title": ..., "kind": "human", "human": { "look_at": "<numbered steps for the owner>", "pass_when": "<what must be seen>" } }`. They have no `run`, `before` or `pass_control`.
- ui-engine H1 is the `pi_bench --screen` run (git checkout `build/ui-engine`, stop the service, run the bench, paste back the block). H2 is "Back on main, the box starts and plays a show with the classic screen as before" (checkout `main`, `sudo systemctl start timemachine`).
- The pattern worth copying for ui-input:
  - `look_at` contains the exact ssh and git commands, a "write down the current branch" step, and what to do if git refuses.
  - `pass_when` is plain prose.
  - H2 of ui-engine is the "return to main" check.
- Verdicts are recorded by the owner through the consent hook ("record ui-engine H1 pass" prompt, `human/H1.json`, `"route": "phrase"`). They are not in `plan.json`.

How `validationSha256:` and the listing are produced:
- `~/dev/mason/plugin/scripts/validate.sh` is a 13-line bash wrapper. It `exec`s `node lib/validate-cli.mjs "$@"` and needs `node` (exit 5 if missing). I did not read `validate-cli.mjs`.
- `plugin/agents/architect.md:42` says to run `bash ~/dev/mason/plugin/scripts/validate.sh pin <feature>`, then write `validationSha256:` into the spec's front-matter. Refresh it after any edit under `validation/`.
- The ui-engine spec's front-matter has `brief:`, `briefSha256:` and `validationSha256: f0decb34...` (`spec.md:2-4`). The runner's `report.json` records `"pin": {"validationSha256": "f0decb34...", "verified": true}`.
- I did not find a separate "listing" file. `CARD.md:23` ("spec sha256 ... 254 lines") is the nearest. A hash over a file listing is plausible, but I did not confirm what `pin` hashes. Treat this as unverified. Reading `plugin/lib/validate-cli.mjs` would settle it.
- Rules from `architect.md:26-32`:
  - A check expected to fail before the build carries a planted pass (`pass_control` with `run` and `from`).
  - `timeout_s` is at least 1.5 times the slower of two timed runs.
  - A pass control from `base-output` is preferred over `synthetic`.
  - Brief: "Time each check twice before the pin".

## Item 4. Import-isolation test pattern

Existing pattern in `test/test_ui_engine.py`:
- `HARDWARE_MODULES = ("board", "digitalio", "adafruit_rgb_display", "gpiozero", "mpv", "spidev", "RPi")` (`:1173`).
- `IMPORT_PROBE` (`:1371-1398`) is a string run with `python -c`. It imports `sys.argv[1]` with `importlib.import_module`, then asserts on `sys.modules`:
  - no hardware module is loaded (`sys.argv[2]` is the comma list);
  - no font was loaded;
  - no art was made;
  - no `timemachine.*` module outside `timemachine.ui` is loaded (`:1395-1396`);
  - it prints `ok`.
- `test_import_order(module, tmp_path)` (`:1401-1413`), parametrised over `["viz","theme","scenes","records"]`:
  - It builds `env = {"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}`.
  - It calls `subprocess.run([sys.executable, "-c", IMPORT_PROBE, f"timemachine.ui.{module}", ",".join(HARDWARE_MODULES)], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)`.
  - It asserts `returncode == 0` with `result.stderr[-800:]` in the message, and `stdout.strip() == "ok"`.
- `bench_env(home)` (`:1434-1436`) is the same short environment as a helper. `test_pi_bench_imports` (`:1450-1461`) is a second use with `timeout=60`.
- MEMORY.md D-43: "Run import-order tests in a child process with a short environment and a time limit. The result then does not depend on the owner's shell, and a hang cannot stop the suite."
- `sys.executable` is the venv python. The child gets no `conftest`, so no fakes. It uses the real interpreter, with real numpy installed, so "numpy not loaded" is a meaningful check there.

Conditions the new test must handle:
- The child sees real `numpy`. A probe for the brief's rule would assert `"numpy" not in sys.modules` and no `timemachine.ui.*` module other than `timemachine.ui` and `timemachine.ui.input` in `sys.modules`.
- Note that in the existing probe `timemachine.ui` itself would match the `startswith("timemachine.ui")` filter, so a new probe must exclude `timemachine.ui` and `timemachine.ui.input` explicitly.
- `gpiozero` is not installed in the child (and not faked there), so a stray `import gpiozero` in `input.py` would raise `ImportError` in the child, which also fails the test. The hardware-module assertion catches the case where a real install exists.
- In the child, `PIL` and `numpy` come from the same venv through `sys.executable`. `PYTHONPATH=ROOT` is how `timemachine` is found (no editable install, per `DEVELOP.md:50`).

What `import timemachine.ui.input` runs first:
1. `timemachine/__init__.py`: empty (zero non-empty lines in a regex count; also the `ui-engine` discovery notes say it is empty). It imports nothing.
2. `timemachine/ui/__init__.py`: a docstring only (`:1-9`, per the grep; no import statements). It loads nothing.
3. Then `timemachine/ui/input.py`.
- So neither package `__init__` loads numpy or any other `timemachine.ui` module. The other `ui` modules do import numpy and PIL (`viz.py:16-17`, `scenes.py:9-10`, `records.py:7-8`, `theme.py:9`), which is why `input.py` must not import them.
- Caveat: `timemachine.ui` would be in `sys.modules` after the import. Any "no other timemachine.ui module" assertion has to allow `timemachine.ui` (the parent package) and `timemachine.ui.input`. Also note that `queue`, `threading` and `time` are stdlib. Their imports are allowed by the brief.

## Item 5. Test conventions, traps, size and timing

Verified conventions:
- Files are `test/test_<area>.py`. Tests are `test_<subject>` or `test_<subject>__<detail>`, with a double underscore before the detail (`test_pause`, `test_next__does_nothing_on_the_last_track`, `test_rewind_button__on_track_1_restarts_it`). The V1 naming rule relies on this. Classes are used occasionally (`TestPause`, `TestArt`).
- Parametrisation: `@pytest.mark.parametrize` is used widely (`test_sonos.py:78, 84, 147, 196, 246`; `test_ui_engine.py:1401`). The IDs show up in the XML as `name[param]`.
- Docstrings: `test_sonos_buttons.py:1-16` has a module docstring with the requirement ID (R18) and a sequence diagram. `test_ui_engine.py:1-3` has a docstring that names its fixtures.
- Time: the sonos tests use a fake clock (`world.clock.now += ts.GROUP_CACHE_SECONDS`, `test_sonos_buttons.py:66`) and a recording fake `sleep` (`sleep=self.sleeps.append`). No test sleeps for real. Passing a time as an argument fits the brief's pure model.
- Threads: MEMORY.md "Test button handlers without threads. Run the press directly so results do not depend on timing. Use real threads only to prove a lock holds" (sonos D-82, D-84). `test_sonos_buttons.py:53` swaps `button_handler` for an identity function. `threading` and `.join(` and `timeout` appear in `test_sonos.py` (105 matches for a combined pattern across the three sonos files). I did not read which ones are thread tests. Where tests use `threading.Event`, they use fakes (`test_sonos_buttons.py:50, 57`).
- Subprocess tests use `timeout=60` (item 4).
- Shell calls are recorded, never run (`shell_calls` autouse fixture).
- Fixtures live in `conftest.py` or are imported across test files (`from .test_sonos import make_tape, set_data, world  # noqa: F401`, `test_sonos_buttons.py:26`).
- Test counts by file (counting `def test_` lines): `test_archivary.py` 23 (not collected by default), `test_harness.py` 15, `test_harness_hooks.py` 7, `test_sonos.py` 276, `test_sonos_buttons.py` 6, `test_sonos_extra.py` 3, `test_ui_engine.py` 95 (271 cases after parametrisation).
- Suite size and time: the last full V1 run was `714 tests passed, 271 from test_ui_engine.py`, with the script taking 22.7 s of wall time (`durationMs: 22739`) on 2026-12-13. The planted XML records `time="2.017"` for 59 of those tests. `PYTEST_LIMIT_S` is 120 s and `timeout_s` 150 s in ui-engine. Sonos used 75 s and 90 s, when the suite had 51 planted-example tests. The new tests would add to 22.7 s. Per `architect.md:32`, `timeout_s` must be at least 1.5 times the slower of two timed runs, so it needs timing again after the build.

Traps in `agents/MEMORY.md` that apply:
- "Make fakes raise on anything they do not implement" (D-17). If the new tests extend `FakeButton` with `when_pressed` firing helpers, unknown calls should fail loudly.
- "Run import-order tests in a child process with a short environment and a time limit" (D-43). Applies directly.
- "Test button handlers without threads... Use real threads only to prove a lock holds" (D-82, D-84). The `GpioInput` tick thread is a real thread. The brief wants a test that "callbacks return without blocking". A test that starts the real daemon thread needs a bounded wait.
- "A 'nothing was sent' test that cannot fail" is an existing failure example. The brief's "controls without a hold fire `press` ... with no bar" and "steps ignored" tests are of that kind. Each needs a version that fails when the guard is removed. MEMORY.md "Break the code on purpose to test the tests" (D-10, D-49: "three kinds of port error out of 35 planted") says to plant mistakes and see the tests fail.
- "Import `config` before `utils`" (D-6): a test that imports `controls` or `config` may hit this. `test_harness.py:23` already imports `controls` under the fakes.
- "Guard an opt-in test against being named directly" (D-16): not relevant unless a test file is opt-in.
- "Mason's approval gate cannot read a release path with a space ... Release the folder instead, such as `docs/` for `docs/Trixie Setup.md`" (sonos D-63). The brief lists `release: docs/Trixie Setup.md` (a path with a space). Per this entry the line is dropped by the approval gate. The brief also lists the other docs individually, which are fine, but `docs/Trixie Setup.md` is a likely problem. Flag it to the architect: release `docs/` instead (this would also cover the four named docs).
- "Make generated fixtures byte-identical" (D-33): applies only if a fixture file is generated. Not expected here.
- "Keep branch names out of docs" (ui-engine D-44): the new docs sections must not name `build/ui-input`. The brief's Owner-run steps put the branch in `plan.json` text, which is fine (plans are not docs). The brief's REPORT item 5 (deploy commands) goes into `REPORT.md`, not docs.

## Risks and open questions

Risks (verified unless marked):
1. `docs/Trixie Setup.md` is on the release list, and MEMORY.md says the approval gate drops paths with a space. The brief lists it as `release: docs/Trixie Setup.md`. Release the `docs/` folder instead (the brief already lists the other four docs by name, so `docs/` would cover all).
2. The brief says the model "must stay as fast to start as today" and that `input.py` imports only the standard library. The existing `no numpy` assertion needs a probe that excludes `timemachine.ui` and `timemachine.ui.input` from the "no other ui module" list. The `test_import_order` probe's `startswith("timemachine.ui")` filter would flag the parent package.
3. `FakeButton` has no `is_pressed`, `_hold_time` or `when_released`. The brief's `GpioInput` tests ("attaches callbacks to fake buttons and encoders") need the test to set attributes by hand. If `GpioInput` reads `button.is_pressed` or `button._hold_time`, the fake will raise `AttributeError`. Whether the tests extend `conftest.py` or use local fakes is a choice for the design. `test/` is on the release list, so `conftest.py` can change.
4. `GpioInput` and the classic `livemusic.py` both depend on the exact gpiozero attribute names. The fake has no `when_rotated_clockwise`, but assignment works. A test that asserts "attached" must read back the attribute.
5. The brief's classic-wiring test must find `when_pressed` assignments by walking `ast.Assign` with `Attribute` targets. The existing helpers handle only `Name` targets (`test_sonos.py:3053`). It needs new code but follows `module_level_nodes()`.
6. Existing test `test_startup__only_the_observers_use_the_player_at_import_outside_the_two_functions` (`test_sonos.py:3033`): any new module-level line in `livemusic.py` that names `player` as an attribute base would break it. A `PressGuard` wrapper that closes over `state` and handler names is fine.
7. `test_startup__a_missing_room...` (`test_sonos.py:3063`) asserts exactly one `ast.If` with test name `missing_speaker`. Do not add another.
8. The brief says `setup_buttons` passes `bounce_time=0.03` to "every Button". The fakes accept any kwargs, so the test passes regardless of whether the real lgpio factory accepts it. The brief's item 2 (REPORT: did lgpio accept it, and how was it checked) cannot be answered by a Mac test. It needs the owner's box or the gpiozero source. I did not look it up. I cannot run code, so that check goes back to the orchestrator.
9. A V1 script that fails the "none skipped" rule counts every skip. In ui-engine, any skipped test anywhere in `test/` fails V1. In sonos, `test_archivary` skips were allowed, but `test_archivary` is not collected by default anyway. The ui-engine rule would apply to the ui-input script if it is copied from ui-engine (the brief says to copy ui-engine).
10. The tick thread: the brief wants the model's tick thread to run only while a control is down, as a daemon thread. A test that starts it needs a bounded wait (use `threading.Event.wait(timeout=...)` or join with a timeout), because a hung thread under `pytest` would only be stopped by the V1 120 s limit. This is an assumption, not an existing pattern. No existing test starts a real `daemon=True` thread that sleeps.

Open questions:
- Does `controls.get_knob_sense()` touch hardware or files? (Not read.) Needed before a test builds a full `Time_Machine_Board`.
- What do `config.month_pins`, `day_pins` and the other pin values look like on a Mac? (Not read; needed if a test calls `setup_buttons` directly.)
- How was `v1-planted-pass.xml` made, and what does `validate.sh pin` hash? (Not in the files read. `plugin/lib/validate-cli.mjs` and `plans/ui-engine/AMENDMENTS.md` were not read.)
- Is there a `plans/ui-input/spec.md` plan for the number of required V1 keys? Only `BRIEF.md` exists. The brief's "Cover at least" list has 14 bullets. The key names for `REQUIRED` still have to be fixed by the spec.

## Confidence

High on file contents, line numbers, and the V1 and `plan.json` structure (all read directly). Medium on the claim that `timemachine/__init__.py` is empty (a regex count found no non-empty lines, and the ui-engine discovery notes agree). Not verified: the lgpio `bounce_time` behaviour, the `pin` hashing, `get_knob_sense`, and the contents of `test_sonos_extra.py` and `test_harness*.py` beyond their test names in the planted XML.

Files referenced (absolute):
- /Users/drayensor/dev/gizzstream/plans/ui-input/BRIEF.md
- /Users/drayensor/dev/gizzstream/test/conftest.py
- /Users/drayensor/dev/gizzstream/test/test_sonos.py
- /Users/drayensor/dev/gizzstream/test/test_sonos_buttons.py
- /Users/drayensor/dev/gizzstream/test/test_ui_engine.py
- /Users/drayensor/dev/gizzstream/timemachine/controls.py
- /Users/drayensor/dev/gizzstream/timemachine/livemusic.py
- /Users/drayensor/dev/gizzstream/plans/ui-engine/validation/plan.json
- /Users/drayensor/dev/gizzstream/plans/ui-engine/validation/v1-ui-engine-tests-pass.py
- /Users/drayensor/dev/gizzstream/plans/ui-engine/validation/v1-planted-pass.xml
- /Users/drayensor/dev/gizzstream/plans/ui-engine/validation/no_network.py
- /Users/drayensor/dev/gizzstream/plans/sonos/validation/plan.json
- /Users/drayensor/dev/gizzstream/plans/sonos/validation/v1-sonos-tests-pass.py
- /Users/drayensor/dev/gizzstream/plans/ui-engine/spec.md
- /Users/drayensor/dev/mason/plugin/scripts/validate.sh
- /Users/drayensor/dev/mason/plugin/agents/architect.md
- /Users/drayensor/dev/gizzstream/agents/MEMORY.md
