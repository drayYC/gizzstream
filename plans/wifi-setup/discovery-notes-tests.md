DISCOVERY: test harness and code conventions for wifi-setup (read-only; nothing run, so no timings or collected count)

## Brief claims checked
- "2726 tests at 2d7dfa5": not verifiable read-only. Grep finds 1429 top-level `def test_` across 16 files and 694 `parametrize` hits in 20 files. Parametrized screen and render tests probably account for the gap to 2726, so the number is plausible. This is an estimate, not a collection.
- "about 190 s": not verifiable. No timing is recorded in the repo docs.
- Pytest config: differs from what the brief implies. There is no pytest.ini, pyproject.toml, markers or JUnit setup. The only config is `tox.ini` (`deps = pytest`, `commands = pytest`, 8 lines). The brief's "read from JUnit XML" needs `--junitxml=<path>` passed on the command line. Nothing in the repo does that.
- Build 6's `_wait_ip` "No network" test: holds.
  - `test/test_ui_menus.py:2026` `test_update__no_network_for_10_seconds_says_no_network_and_never_runs_the_update`.
  - `:2038` covers an address arriving within the 10 s.
  - `:2046` covers the unit saying `offline`.
  - Also `test/test_updater.py:2178` and `test/test_updater_texts.py:63`.
  - It uses `get_ip=lambda: ""` and the app clock's `sleep`. Production code is `ui/app.py:885-899`, with `IP_WAIT, IP_POLL = 10.0, 1.0` at `:49`.
- `_load` at `app.py:454-469`: holds. `IP_RETRY = 2.0` is at `:41`, `self._get_ip()` at `:460`, `self._stop.wait(IP_RETRY)` at `:466`. `adapters.get_ip` is at `ui/adapters.py:295-298`. The path is `timemachine/ui/adapters.py`, not `timemachine/adapters.py`.
- Sudo rule: five exact lines, written as `$RULE.new`, then `chmod 0440`, `visudo -cf`, `mv -f` (`install_service.sh:58-67`, `set -e` at `:16`). Holds. `test_updater.py:2544-2549` has `RULE_LINES` (the five rule lines).
- `docs/ARCHITECTURE.md:185` says Restart runs reboot "at once": holds. The Testing section is at `:188-201`.

## 1. conftest.py and ui_fakes.py

Global fakes (`test/conftest.py`):
- `install_fakes()` (`:232-245`) writes to `sys.modules` unconditionally for `board`, `digitalio`, `adafruit_rgb_display(.st7735)`, `gpiozero` and `mpv`.
- `FakeMPV` (`:190-219`) raises `NotImplementedError` on any command except `loadfile`. This is the MEMORY.md rule "fakes raise on anything unimplemented".
- Autouse `shell_calls` (`:306-322`) monkeypatches `os.system` to append to a list and return 0. It is skipped only for `test_archivary.py`.
- Autouse `_screenshot_of_last_image` (`:296`) clears `FakeST7735R.instances` and saves the PNG if `GIZZ_SCREENSHOTS` is set.
- `test_archivary.py` is ignored unless `GIZZ_ARCHIVE_TESTS=1` (`pytest_ignore_collect` `:262`; `pytest_pycollect_makemodule` `:268` raises `UsageError` if the file is named directly).
- Fixtures: `fake_clock` (`FakeClock`, `:43`), `make_panel`, `screen`, `encoders`, `archive`.

`test/ui_fakes.py`, helper only, not a test file:
- `AppClock` (`:129`): a callable returning seconds, with `advance(s)` and `sleep(s)`. `sleep` advances the clock and never waits.
- `RecordingRenderer` (`:147`): `.posts`, `.calls`, `.requests()`. Its `__getattr__` raises `NotImplementedError`.
- `BlockingPlayer` (`:186`): blocks on an `Event`, never a sleep.
- `MenuRig` (`:247`):
  - Builds `states.Controller(renderer, clock, lookup, SimpleNamespace(**settings), today=..., tapes_of=..., **extra)`.
  - `extra` is the place to inject new seams.
  - Methods: `press`, `turn`, `hold`, `after(seconds)` (advances the clock, then `ctl.step()`), `dial()` (`on_ip` then `on_loaded`), `start_show`, `run`, `commands()` (`ctl.take_commands()`), `.last`.
  - The `InputEvent` is built with `self.ctl.screen` as its token.
- Other injectable fakes in the same style (shared `log` list to keep call order across fakes, `__getattr__` raising): `FakeDiscovery` (`:314`), `FakeInfoReaders` (`:342`), `FakeSudo` (`:382`), `FakeRestart` (`:411`).

How the app and menu tests drive things:
- `test_ui_menus.py` builds a whole `App` with `th_menu_app(get_ip=..., run=...)`, `app.tick()`, `app.clock.advance(n)`, `th_press(app, control)` and `pw_drain(app)`. The last drains the queued `ui-menu` work on the test thread.
- `test_ui_app.py` and `test_ui_menus.py` hold the app-level and menu tests (128 and 135 `parametrize`/`def` hits per the grep counts).
- Naming is `test_<key>__<detail>`, with section banners like `# --- update: ... ---`. Examples: `test_update__no_network_for_10_seconds_...`, `test_install_service__refuses_...`, `test_switch__ui_switch_...`.
- A new `test/test_wifi_setup.py` should use keys such as `health`, `timing`, `backup`, `secrets`, `page`, `join`, `menu`, `screens`, `update`, `install_service`.
- Hooks to extend for `_load`: tests inject `get_ip`, `run`, `_follow` and `_sleep` on the app (`test_ui_menus.py:2002-2007`). Build 7 needs a similar injectable for the Wi-Fi runner, the setup state machine and the clock.

## 2. Injectable runners and their fakes (pattern for a fake nmcli)
- `adapters.get_ip(run=subprocess.check_output)` (`ui/adapters.py:295`). `InfoReaders.__init__(get_ip, run=subprocess.run, package=None, mac_path=...)` (`:312`).
- `app.py:84` `run_argv`, injected as `run=run_argv` at `:178` (argv list, `stdin/stdout/stderr=DEVNULL`).
- `tools/ui_switch.py:56` `main(argv=None, run=subprocess.run)`.
- `updater.py:70` `run_command` (own process group, kills the group on timeout). It is the default `run=` at `:227` and `:765` (`follow_update(show, data_dir, run=run_command, clock=time.monotonic, sleep=time.sleep)`).
- The fake to copy is `FakeSudo` (`test/ui_fakes.py:382-408`):
  - Takes an argv list and raises `TypeError` for a string or `shell=True`.
  - Records `(argv, kwargs)` in `.calls` and to the shared `log`.
  - Returns `SimpleNamespace(returncode=code)`, or raises `error`.
  - `__getattr__` raises `NotImplementedError`.
  - A nmcli fake should additionally map argv to canned stdout and fail on an unscripted argv. That is MEMORY.md "make fakes raise on anything they do not implement" (D-17).
- `UpSudo` (`test_ui_menus.py:1986`) is a second example. It has the `(args, timeout, **popen)` signature of `run_command`, and `__getattr__` raises.
- The `bash`-level fake for the installer is `Install.FAKE_SUDO` (see item 5).
- Real `nmcli` returns text, not just a code. The runner signature for `nm.py` should therefore return stdout and returncode (`subprocess.CompletedProcess`-like), matching the `run=subprocess.run` convention.

## 3. How the suite runs
- Command (`DEVELOP.md:47-53`, `ARCHITECTURE.md:190`): `~/.venvs/gizzstream/bin/python -m pytest test/`. The venv is made with `python3.13 -m venv ~/.venvs/gizzstream && pip install pytest Pillow numpy tenacity requests psutil "setuptools<81"`.
- A new dependency, `segno`, must be added to that pip line in `DEVELOP.md:47`. Otherwise the suite fails on import. It must also go in `setup.py`, `requirements.txt` and `requirements.lock.txt`.
- Env guards: `GIZZ_SCREENSHOTS=<dir>` and `GIZZ_ARCHIVE_TESTS=1` (`DEVELOP.md:56-59`).
- Screen tests need Pillow `raqm` (`brew install fribidi`). Without it they fail rather than skip (`DEVELOP.md:60-69`; `need_raqm()` in `test_ui_screens.py:30`).
- No markers, no JUnit config. Use `--junitxml`, which is the brief's own validation wording.
- Real threads and servers today:
  - `threading.Thread` and related hits are in 9 test files. Nothing binds a socket. Grep found no `socket.`, `.bind(` (other than an unrelated `archive.bind`), `HTTPServer` or `127.0.0.1` in `test/`.
  - So a real HTTP server on a free port is new to this suite. Use `("127.0.0.1", 0)`, read the assigned port back, and shut down and join in a fixture finalizer. Real threads are used only to prove a lock holds (MEMORY.md "Test button handlers without threads").
  - Binding 10.42.0.1 is not testable on a Mac, so the server's bind address must be a parameter.
- The conftest `os.system` fake means `os.sync` is not covered. `os.sync` is used for real in `updater.py:381,442,503`. Tests monkeypatch it (assumed; I did not check how). Do the same, and assert the call order.

## 4. Logging and atomic writes
- Loggers: `logger = logging.getLogger(__name__)` (`ui/app.py:37`, `ui/states.py:25`, `ui/adapters.py`). Use that in `timemachine/wifi/*`.
- Error style (`app.py:448,462,512,552,641,652,656,674,685`; `adapters.py:194,248,385`): `logger.warning("%s failed: %s (code %s)", name, type(e).__name__, _code(e))`. `_code` is in `app.py`. Never log `str(e)`. That is MEMORY.md "Log network errors by type and code, never their text" (sonos D-55, D-68). It matches ruling 1: log the step and exit code.
- Tests assert on logs with `caplog` (225 hits for `caplog` or the import-bound terms across 8 files). The secrets test (`S3cret-pass!` in no log record) fits that pattern.
- Atomic write helpers to copy, all with `mkstemp` in the same folder, then `fsync`, then `os.replace`, then unlink the temp on `BaseException`:
  - `updater.py:165-179` `write_file` / `write_json` (prefix `.tmp-`), and `updater.py:182` `sync_folder(folder)`. This is the folder fsync that ruling 3 needs, so reuse it or its pattern. Check that `updater.py` is allowed as an import from `wifi/` (the AST import-bound test below).
  - `ui/optionsfile.py:26-55` `update_options`. It handles mode: it keeps the old mode, or creates at 0o600 when the file is missing, with `os.chmod(temp, mode)` before `os.replace`. This is the 0600 precedent. `mkstemp` itself creates at 0600.
  - `ui/adapters.py:398-415` `save_state`.
  - `updater.py:198` uses `os.open(..., 0o600)` for a lock file.
- Test precedent for modes: `test_ui_app.py:175` `test_switch__ui_switch_keeps_the_file_mode_and_a_symlink`.
- Import bound (`ARCHITECTURE.md:199`, `test_ui_menus.py:21,62,67`): an AST test fails if a `ui` file imports outside an allowed set at module level. It covers `ui/` only, not `timemachine/wifi/`, so a new `wifi` package is not bound by it. But `ui/app.py` importing `timemachine.wifi` at module level must fit the allowed set, so check that list before wiring the setup hook in `_load`. I did not read the allowed set.

## 5. install_service.sh tests and the screen golden test
- All installer tests are in `test/test_updater.py:2323-2540`, plus the sudo-rule section from `:2542`.
- `class Install` (`:2412`) runs the real script with `/bin/bash`:
  - PATH holds a single folder with symlinks to `sed`, `dirname` and `cat`, plus a fake `sudo` bash script (`FAKE_SUDO`, `:2423-2440`).
  - The fake logs `"$*"` to `$FAKE_LOG`, honours `$FAKE_FAIL`, writes into tmp `etc/` and `sudoers.d/`, and exits 97 for any unexpected sudo call ("unexpected: ...").
  - Note: any new sudo calls the script makes (polkit tee/mv, dnsmasq tee, `dpkg -s`, `apt-get`, `iw reg get`, `systemctl`) hit that `*) exit 97` branch. The fake and `RULE_STEPS` (`:2404`) must be extended for them. The exact-order assertions at `:2489-2494` will change. The tools list (`sed`, `dirname`, `cat`) will also need `dpkg`, `iw` or `apt-get` stand-ins if the script calls them without sudo.
  - `dpkg -s dnsmasq-base` and `iw reg get` would need fakes on that PATH, otherwise the script fails with "command not found" under `set -e`.
- No test runs `bash -n`. Grep found none. The brief's "`bash -n` passes" is a new test. Use `subprocess.run(["/bin/bash", "-n", path])`.
- "Five sudo lines unchanged" is already covered by `RULE_LINES` (`:2544`) and the tests after it. Reuse them, and add a dotted-temp-name assertion (`.new` or leading `.`) for the polkit and dnsmasq files in the logged sudo calls.
- `test_units__the_installer_script_stays_executable` is at `:2399`. Unit placeholder tests (`__USER__`, `__HOME__`, `__VENV__` only) are at `:2394`. A new `AmbientCapabilities=CAP_NET_BIND_SERVICE` line goes in `bin/trixie/timemachine.service`. The tests that compare the full unit `[Service]` list will fail until updated (the update unit's list at `:2381` is a model, and the program unit has a similar test above `:2380`, which I did not read).
- Screen golden test, `test/test_ui_screens.py`:
  - References live in `test/reference/ui/screens/<name>.png`. `ui_samples.REFERENCES` is `test/ui_samples.py:22`. Each is 160x128.
  - `SCREEN_NAMES` (`:488-497`) is a hard-coded list of 46 names (S01 to S20c). `test_references_complete__the_names_are_the_46_and_6` (`:524`) asserts `len == 46`, and `...files_are_exactly_these` (`:530`) asserts the folder holds exactly those files.
  - Adding new screens means all of these change together, or the tests fail:
    - `SCREEN_NAMES` and the count `46`.
    - `ui_samples.SCREENS` (dict at `test/ui_samples.py:124`).
    - New PNGs.
    - Every new name must appear in a docstring of a `screens.py` function (`:560`, an AST check). Name each new screen in its docstring.
  - `test_screen_parity` (`:569`) compares pixel-wise through `ui_samples.compare`. It needs raqm.
  - `tools/render_screens.py`:
    - `--update-references` rewrites the failing ones.
    - `--update-references NAME ...` rewrites the named ones that differ.
    - It imports its screen set from `ui_samples` (I did not confirm the import). So the brief's "add reference PNGs to the render_screens.py set" really means editing `test/ui_samples.py`. `test/` is in the brief's release list.
    - The QR screen must render byte-identically across runs. See MEMORY.md "Make generated fixtures byte-identical".
  - `test_ui_screens.py` also tests the tool through `importlib.util.spec_from_file_location("render_screens_under_test", TOOL)` (`:1728-1745`).

## Open points for the spec
- `segno` must also be added to the venv install line in `DEVELOP.md`.
- A free-port server test is new to the suite. Plan for the shutdown and join.
- `test/ui_fakes.py` is not in the brief's `test-file:` line. It sits under the `release: test/` folder, so editing it (for a fake nmcli or a rig extension) is allowed. A new `test_wifi_setup.py` can also define its own fake.
- Not checked: the allowed-imports set for the AST test; the program unit's `[Service]` test; whether tests already monkeypatch `os.sync`.
