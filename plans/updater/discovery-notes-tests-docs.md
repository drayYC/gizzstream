# Discovery: tests, validation, docs

DISCOVERY NOTES, area: tests, validation plans, workspace docs (feature `updater`, main = becbbae). Read-only. Nothing was run, so every claim below comes from reading files.

## Brief claims checked (my area only)

- TRUE: `docs/Trixie Setup.md:57-61` has the clone and `pip install -e .` (the clone is at :59, `cd ~/gizzstream && git checkout main` at :60, `pip install -e .` at :61). The venv `~/tm-env` is at :53.
- TRUE: `docs/ARCHITECTURE.md:110` says tests lift single functions with `ast`. The brief cites :110 for this, but the line is **:111** ("`livemusic.py` cannot be imported in a test. Tests lift single functions out of its source with `ast`."). Small line error, content holds.
- TRUE: `docs/ARCHITECTURE.md:118` is the KeyError trap, and it already mentions the dead screen with a live process.
- TRUE: `:123-124` are the update.sh trap and the Stop-hold trap. `:125` is the phish.in key trap, which stays.
- TRUE: `docs/CONTEXT.md:18` ("Update code" script, still startable from a long press), `:44` (menu list incl. Update code), `:52` ("Update code" does nothing on Trixie yet).
- TRUE: `docs/CODEMAP.md:18-35` is the timemachine list. The header is at :18, entries run to :35 (`__init__.py`).
- TRUE: `docs/CODEMAP.md:46-55`, bin and trixie folders. Trixie's header is at :55, and its entries are :57-58, which sit just past the range.
- TRUE: `docs/CODEMAP.md:77-82` is the test list. The test section header is :74. The list runs :76-83, so the range misses :76 (conftest) and :83 (fixtures).
- TRUE: `docs/Trixie Setup.md` exists, with a space in the name. The brief's `release: docs/Trixie Setup.md` line is **the known gate trap** (item 5).
- TRUE: the existing harness is `test/conftest.py`, and `plans/sonos/validation/` has `plan.json`, a check script, `no_network.py` and `v1-planted-pass.xml`.
- DIFFERS: the brief says the CODEMAP counts need "2 to 3" for trixie "and fix file counts". Exact arithmetic is in item 4.
- NOT IN BRIEF but needed: the brief's release list has no `docs/` form that the gate can read. `plans/sonos/AMENDMENTS.md:81` (D-63) used `release: docs/`.

## 1. The harness: `test/conftest.py`

- **Fakes** (`conftest.py:23-131`). `install_fakes` (:115-128) replaces `board`, `digitalio`, `adafruit_rgb_display(.st7735)`, `gpiozero` and `mpv` in `sys.modules` with fakes, unconditionally and on the Pi too.
  - `FakeMPV` (:73-102) raises `NotImplementedError` on any command except `loadfile`.
- **`os.system` recording**: autouse fixture `shell_calls` (:189-205). It monkeypatches `os.system` to append the command to a list and return 0. The list is the fixture's value. Only the module `test_archivary` is exempt (:197).
- **Other autouse fixture**: `_screenshot_of_last_image` (:179-183) clears the fake displays and optionally saves a PNG when `GIZZ_SCREENSHOTS` is set. It is harmless to a git test.
- **Left alone**: `subprocess` (no patch anywhere in conftest), `time`/`sleep`, `HOME`, `~/.timemachine_options.txt`, environment variables, `socket`. Nothing about git.
  - Consequence: if `updater.py` calls `subprocess.run(["sudo","systemctl",...])`, a test runs it for real unless it fakes it. `shell_calls` only catches `os.system`. A `sudo` prompt or a real restart of `timemachine.service` on a Pi is the hazard.
  - The brief says to fake `pip`, `systemctl` and the health mark. The updater needs an injectable runner or paths, as `sonos.py` takes `discover` and clocks as arguments (`ARCHITECTURE.md:112`).
- **How the suite runs**: `~/.venvs/gizzstream/bin/python -m pytest test/` from the repo root (`DEVELOP.md:50-54`, `ARCHITECTURE.md:108`). `tox.ini:1-7` is just `deps = pytest`, `commands = pytest`, with no `[pytest]` section. There is no pytest.ini, setup.cfg or pyproject. `test/__init__.py` exists, so JUnit classnames are `test.test_<name>`.
- **What the repo already does for isolation**:
  - Options-file tests use a fixture: `test_sonos.py:132-139` monkeypatches `config.OPTIONS_PATH`, `config.os_version` and `config.utils.get_os_name`.
  - Subprocess tests use a short env: `test_ui_input.py:1027` and `test_ui_engine.py:1403,1436` pass `{"PYTHONPATH", "PATH": "/usr/bin:/bin", "HOME": tmp_path, "PYTHONDONTWRITEBYTECODE": "1"}`.
  - `test_ui_engine.py:1502` does `monkeypatch.setenv("HOME", str(tmp_path))`, noted as "never the real ~/.screen_desc".
  - Pattern for the new test: monkeypatch `HOME` to `tmp_path` and use a short `PATH`.
- **Real `git` in `tmp_path`: what a new `test/test_updater.py` must know**
  - Conftest does not interfere (no subprocess, HOME or env patch). It does reset `FakeST7735R.instances` per test, which is harmless.
  - Git identity is needed for any commit. Under the V1 check, HOME is an empty temp folder, so there is no `~/.gitconfig`, and only PATH/LANG/LC_* survive (`KEPT_ENV`). `GIT_*` variables are NOT passed. The test must set identity itself (`git -c user.name=... -c user.email=...`, or `GIT_AUTHOR_*`/`GIT_COMMITTER_*` in the child env, or `git config` in each repo). Do not rely on host config.
  - Under a plain `pytest test/` run on the owner's Mac, the user's global git config applies and is a hazard: `init.defaultBranch`, `commit.gpgsign`, `core.hooksPath`, `user.useConfigOnly`, `url.<x>.insteadOf` rewrites, `safe.directory`. Under V1 the empty HOME hides all of these.
  - Default branch name is not stable. With no config, git (2.28 and later) gives `master` (plus a hint on stderr), and the owner's config may give `main`. Make tests name the branch explicitly (`git init -b stable`, or `git checkout -b`, or `git symbolic-ref`), never assume it. `UPDATE_BRANCH` defaults to `"stable"`.
  - To isolate from config, pass `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_SYSTEM=/dev/null` (git 2.32 and later) or `GIT_CONFIG_NOSYSTEM=1`. I did not verify the git version on the Mac or the Pi (Trixie ships 2.47 per my memory, unchecked).
  - Local bare repo as `origin` (`git clone --bare`, or `git init --bare`, then `git push`) needs no network. `git ls-remote origin <branch>` on a filesystem path opens no socket. The `file://` form is fine too.
  - Time: the existing suite took 22-51 s (`plans/ui-input/AMENDMENTS.md:29`, D-22). Many git subprocesses per test add up. D-22 says pytest limit 120 s, check `timeout_s` 150.

## 2. Lifting functions out of `livemusic.py` with `ast`

- **`lift(names, **fakes)`**: `test/test_sonos.py:2821-2828`. It parses `LIVEMUSIC` (`:2818`), keeps top-level `FunctionDef`s with those names, asserts all were found (:2825), execs them into a namespace holding only `fakes`, and returns the namespace. Decorators on lifted functions run at exec time, so a decorated function such as `@button_handler` needs `button_handler` in `fakes` or the namespace.
- **Related helpers in the same file**:
  - `module_level_nodes()` (:3029-3030) returns the module body.
  - Module-level `if missing_speaker:` block exec'd by `test_startup__a_missing_room...` (:3063-3073).
  - `FakeScreen` (:2831-2843) records `show_text`/`show_venue`/`refresh`, and `image.tobytes`/`frombytes` as `("restore",)`.
  - `JackPlayer` (:2846-2857).
  - `startup_space` (:2860-2870).
  - `select_tape_space` (:3077+).
  - `MenuRun` (:3124-3189) lifts `run_month_menu` plus the restart helpers with fakes for `os.execv`, `sys`, `sleep`, `config`, `TMB`, `_select_with_year_knob`, etc. Note `os` is replaced by a SimpleNamespace holding only `execv` (:3174), so a lifted `run_month_menu` that now calls `subprocess` or `os.system` for the update entry must get that name in the namespace or the lifted function raises NameError.
- **Other ast users**:
  - `test_ui_input.py:1715-1795`: `livemusic_tree()`, `tmb_assignments(handler)` (finds `TMB.<button>.<handler> = value`), `dump_of`.
  - `test_ui_input.py:13,1035-1040,1427-1432`: source scans of `input.py`.
  - `test_ui_engine.py:44-61`: reads `setup.py`'s `setup()` kwargs with `ast.literal_eval` (`packages`, `install_requires`). A new `entry_points` kwarg that is a literal dict is fine; a non-literal would raise in `literal_eval`. Check that `setup.py` stays literal-evaluable (:52).
- **For the new tests** (Stop hold, menu entry, KeyError exit):
  - Stop hold: `lift(["stop_button_longpress", ...], TMB=..., os=..., sleep=..., logger=..., button_handler=<passthrough>)`. `stop_button_longpress` is at `livemusic.py:440-458`. It reads `button.is_held` and calls `sleep(5)`, `os.system("sudo service update start")` (:447-448), then `sleep(25)` and "Code is\nup to Date" (:452-455).
  - Menu: reuse `MenuRun`. The `Update code` handler is at `livemusic.py:1065-1069`, and the menu list is at `:1041`.
  - KeyError: `event_loop` is `livemusic.py:751`. `key_error_count` is at :753, :870-872 (`> 100`). `main()` is :1282-1297 (`eloop.run()`, `sys.exit()`). `event_loop` is a big function. A lifted run needs a lot of fakes, or the KeyError block extracted into a small function that a test can lift. That is a design choice for the planner.
- **Existing tests that pin today's behaviour**
  - `test_sonos.py:3198-3201`, `test_menu__entries_and_their_order`: asserts the exact list `["Cancel","Artist","Speaker","Update code","Shutdown","Restart","Info"]`. It fails if the entry is renamed or moved.
  - `test_ui_input.py:1704-1712` (`HOLD_HANDLERS`, stop -> `stop_button_longpress`) and `:1790-1795`: assert the wiring `lambda button: stop_button_longpress(button, state)` is unchanged. These pass if the handler is only edited inside, but not if the handler is renamed.
  - `test_ui_input.py:1783-1787`: `month_button_longpress` must still be defined.
  - `test_ui_input.py:1752-1758`: `PressGuard(lambda button: <handler>(button, state)).pressed` for each press.
  - `test_sonos.py:3033-3055` pin module-level order and use of `player` in `livemusic.py`. A health-mark call before `event_loop` starts is at module/`main` level, so check it does not break `test_startup__the_player_exists_before_both_observers_and_before_the_state` (:3044). It finds `state` by `ast.Assign` to the name `state`, so adding a new top-level `state`-named assignment would break it.
  - `test_sonos.py:3058-3060`: `source.index("Powered by") < source.index("if missing_speaker:")` (string-position test; it still holds if no one adds those strings earlier in the file).
  - Options defaults: `test_sonos.py:142-159` check `default_options()["SONOS_SPEAKER"]` and round-trip. There is no test that pins the whole default dict or the list of saved keys (grep found none). `AUTO_UPDATE_ARCHIVE` is at `config.py:72` and :165, `UPDATE_ARCHIVE_ON_STARTUP` at :73 and :170. A new `UPDATE_BRANCH` option needs checking against the save-options key list near `config.py:156-175` (the other discoverer's area) and gets its own test in the style of `test_options__speaker_survives_save_and_load` (:147-153).
  - No test pins `event_loop` itself, `sys.exit`, or `update.sh` text.
  - `test_sonos.py:162-163`: `'"soco==0.33.0",' in setup.py` text. Editing `setup.py` must keep that exact string.
  - No test reads the CODEMAP/ARCHITECTURE/CONTEXT docs (grep found none). Only `docs/UI.md` is tested (`test_ui_input.py:1798+`).

## 3. The pinned validation pattern

- **plan.json (both)**: fields `contract: "mason-validation/1"`, `feature`, `checks[]`. The V1 check has `id`, `title`, `kind: "script"`, `run` (an argv list: `python3 plans/<f>/validation/v1-...-pass.py`), `target_free: true`, `before: {expect: "fail", signature: "V1: no test from test/test_<f>.py passed"}`, `after: {expect: "pass"}`, `pass_control: {run: [... "--xml", "<planted>.xml"], from: "synthetic"}` and `timeout_s`. H-checks are `kind: "human"` with `human: {look_at, pass_when}`. Both are in `plans/sonos/validation/plan.json` and `plans/ui-input/validation/plan.json`.
- **The check script** (`v1-sonos-tests-pass.py`, `v1-ui-input-tests-pass.py`):
  - Makes a temp folder.
  - Sets `HOME` and `TMPDIR` to subfolders of it.
  - Env = only `PATH LANG LC_ALL LC_CTYPE` (`KEPT_ENV`) + `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<validation dir>`, `V1_NETWORK_LOG`.
  - Runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=...` with stdin closed. It exits 2 ("cannot evaluate") if the venv python is missing, pytest times out, or no XML is written.
  - Parses JUnit XML. A test is a failure if it has `failure` or `error`. It is skipped if it has `skipped`. Else it counts as ran.
  - Each REQUIRED/BEHAVIOURS key must be covered by a passing test named `test_<key>` or `test_<key>__<detail>` in the feature's module (`key_of` splits at the first `__`, strips parametrization).
  - Fails if: no feature test passed (the `before` signature), any failure, any skip, a missing key, any recorded network attempt, or a non-zero pytest exit. `--xml FILE` judges a saved XML (planted pass).
- **Differences between the two**
  - Key list: sonos has 20 `BEHAVIOURS` (`v1-sonos-tests-pass.py:32-53`); ui-input has 32 `REQUIRED` keys (`:35-68`).
  - Time limits: sonos pytest 75 s and plan `timeout_s` 90; ui-input 120 s and 150 s (D-22).
  - Output: sonos uses `capture_output`; ui-input writes to a file because "a program started by a test could hold a pipe open past the limit" (`v1-ui-input...:100-103`). This matters for a test that spawns git processes.
  - Skips: sonos ignores skips from `test_archivary` (`:135`); ui-input counts any skip as a failure (D-21, `AMENDMENTS.md:28`). Do not `pytest.skip` when git is missing.
  - ui-input adds a docstring on the naming rule and a note that child programs inherit the environment but `no_network.py` watches only the pytest process.
- **`no_network.py`** (identical in both): a pytest plugin, `sys.addaudithook`, that watches `socket.connect`, `sendto`, `sendmsg`, `getaddrinfo`, `gethostbyname` (`:14-20`) in the pytest process only. Hosts `localhost`, `::1`, `""`, `127.*` and Unix paths pass; anything else is logged to `V1_NETWORK_LOG` and raises `OSError`.
- **Planted pass**: `v1-planted-pass.xml` is a synthetic JUnit XML (`<testsuites name="pytest tests">...`, `classname="test.test_harness"` etc.) with real names of the existing tests plus empty-named tests for every key. It is labelled `synthetic` (sonos D-42, `AMENDMENTS.md:54`). Both plans point `pass_control` at it.
- **What changes for `test/test_updater.py`**
  - Copy the ui-input pair (file-based output, 120/150 s limits, any-skip fails).
  - New `REQUIRED` keys, one per bullet of the brief's Validation list. Roughly: check up-to-date, check available, check unreachable, apply happy path, update.json sequence, pip only when `setup.py`/`requirements.txt` changed, rollback on pip failure, rollback on health timeout, rollback on fetch failure, refuses local edits, refuses non-descendant, user data byte-identical after update and after rollback, lock stops a second apply.
  - `before.signature` becomes `"V1: no test from test/test_updater.py passed"`. The module match is `"test_updater" in module`.
  - Planted XML: new names under `classname="test.test_updater"`.
  - Rename `no_network.py` per feature folder (copy).
- **What could block real git subprocesses on local paths**
  - `no_network.py`: not a blocker. It watches the pytest process only, and git on local paths opens no INET socket. If the updater (or a test) were to call `socket.getaddrinfo` for a non-local host in the pytest process it is logged and fails the check. An `https://github.com` remote must not be reached in any test.
  - HOME is an empty temp folder: no `.gitconfig`, so no identity (see item 1). `git` is found via `PATH` only (kept). If PATH lacks git, tests error. The script does not check.
  - `TMPDIR` is set to the run's own folder, so `tmp_path` lands there. Fine.
  - Not blocked: sandbox/permissions. I cannot tell whether the executor sandbox allows `git` or filesystem writes under the temp dir. The brief says tests are agent-run, so the orchestrator confirms with one run.
  - `PYTHONPATH` is set to the validation folder, so a child `python` inherits it. Irrelevant unless tests spawn `python`.
  - Environment variables such as `GIT_DIR` set by an outer hook would be stripped (only 4 survive), which helps.

## 4. Docs to change: exact current text

**docs/ARCHITECTURE.md** (Style line :4 "technical only, short bullets, function names over line numbers")
- :9-13 mention nothing to change. :13 "Boxes run the `main` branch." goes stale: the boxes follow `stable` after this build (the brief's own premise: "boxes run `main` today"). Brief does NOT list it.
- :21 "`event_loop` runs on the main thread until the program ends." Probably still true, but "until the program ends" now also includes the new non-zero exit.
- :41 table row `Archivary_Updater | hourly check for new shows, when enabled`. No change. Add a note, so nobody confuses it with the new updater.
- :59-69 "Files on disk" table: needs new rows `~/.gizzstream/update.json`, `~/.gizzstream/healthy` and the update lock file. Brief does not list this. `~/.gizzstream/` is not currently in the table.
- :118 "**A `KeyError` in `event_loop` ends the program.** It leaves with exit code 0, so systemd (`Restart=on-failure`) does not start it again. With the updater running, which is the default (`AUTO_UPDATE_ARCHIVE`), the process stays alive with a dead screen instead." (here "the updater" is Archivary_Updater, a name clash to keep in mind when rewriting).
- :123 "**`update.sh` installs upstream's code and the stale lock file**, replacing this fork. It is not maintained. Do not run it or enable `update.service` on a fork box." (stays true).
- :124 "**One long press still reaches an unmaintained part.** Holding Stop about 5 s starts the update service (`stop_button_longpress`). The Month hold is no longer connected; `month_button_longpress` stays in `livemusic.py`, unused." (the first sentence goes stale; keep the Month-hold sentence).
- :125 phish.in key warning: keep.
- :108-114 Testing section: add `test_updater.py` runs real `git` in temp folders. Optional, not in the brief.
- Add the "Updates" part (the brief asks). A natural place is after "Files on disk".

**docs/CONTEXT.md** (Style line :4 "business and domain only, short sentences")
- :18 "Inherited and not maintained: 78 rpm mode, the cloud server, the SD card image and the "Update code" script. The box can still start "Update code" from a long button press. 78 rpm mode can no longer start from a button."
- :44 "The menu (press the Month knob): Artist, Speaker, Update code, Shutdown, Restart, Info." (the entry stays and becomes true. Not stale unless renamed.)
- :52 "- "Update code" does nothing on Trixie yet. The Wi-Fi setup, calibration and options-page services are not adapted either." (move the first sentence to "Live now" at :40-46, keep the second as Not live.)
- :48 "'Live' means merged. The owner has checked Sonos playback and the new art engine on a real box." (may need updating at the next owner check, not in the brief.)
- :16 "The fork runs on current Raspberry Pi OS (Trixie)... " could gain a line about updates. Optional.

**docs/CODEMAP.md** (Style line :4: "path, number of tracked files below it ... Rebuild it from `git ls-files`")
- Counts as written: root (241) :6, timemachine (56) :18, ui (6) :37, bin (13) :46, trixie (2) :55, fonts (11) :60, metadata (8) :67, test (12) :74, tools (1) :85, docs (12) :89, agents (2) :98, plans (127) :103, cloud_server (3), .githooks (12), .mason/validation (2).
- My arithmetic (counts are "below it", including subfolders; timemachine 56 = 18 immediate + ui 6 + bin 13 + fonts 11 + metadata 8). Expected after this build, if only the brief's files are added:
  - timemachine 56 -> 58 (`updater.py`, `gizzstream-update.service`).
  - bin 13 -> 14 (the brief only says the trixie count goes 2 -> 3; bin's own count also rises, and so does timemachine's).
  - trixie 2 -> 3.
  - test 12 -> 13 (`test_updater.py`).
  - plans 127 -> 127 plus whatever the `plans/updater/` folder tracks at merge (BRIEF.md, DIAGNOSIS/etc.). Add a new bullet in the plans list at :105.
  - root 241 -> 241 + 3 (+ plans/updater files). It also changes if `docs/` or `setup.py` gain files; `setup.py` is edited, not added. Recompute from `git ls-files` at the end. I could not run it.
- :18-35 timemachine list: add `updater.py`: update check, apply and rollback. Note :34 `.latest_tag`.
- :46-55 bin: :48 lists `update.service`, :50 `update.sh: updates a device from upstream`. They stay, but consider marking both "unused: not maintained". The brief rules them untouched, but the doc line can say unused.
- :55-58 trixie: add `gizzstream-update.service`. :57 `install_service.sh: fills in user and venv, installs the unit`: now installs both units.
- :76-83 test list: add `test_updater.py`.
- :8 `setup.py: package, dependencies, console commands`: no change needed.
- :103-105 plans count, add `updater/`.

**Other statements this build makes wrong, not in the brief**
- `docs/Trixie Setup.md:100-101`: "Not yet adapted for Trixie: `connect_network`, `serve_options`, `update` and `calibrate` services, so the menu's **Update code** does nothing yet." Wrong after this build. The brief gives this file an "Updates" section but does not mention this paragraph. Also :76-86 step 7 says the install script "writes `/etc/systemd/system/timemachine.service`..." and will now write two units. :60 `git checkout main` stays right only for first-time installs (a box on `stable`).
- `docs/Trixie Setup.md:92` "`sudo systemctl restart timemachine      # restart after a git pull`" (still fine).
- `docs/ASSUMPTIONS.md:42`: "The `KeyError` exit ... read in the source, not reproduced." Once fixed, this item should drop the KeyError, and the brief itself says "not reproduced". Style line says delete an item once settled. :8-11 (phish.in key in `update.sh`) stays valid (the file stays).
- `docs/DEPENDENCIES.md:55`: "`timemachine/bin/update.sh` reads it when updating a device." Stays true (the file is untouched, only unused). :47-53 unchanged.
- `README.md:86-112` (Upgrading / `### update.service`: "pressing and holding the 'stop' button ... put the new virtual environment in place, and retain the previous 8 virtual environments for rollback"). Describes upstream. Not in release scope (`README.md` is not on the brief's release list) and it is flagged stale in CODEMAP:12. Decide to leave it. The scope question is a risk below.
- `docs/Building Pi Image.md:91-95` ("## Update the code ... run the update.sh script"): upstream image doc, already marked stale. Leave.
- `DEVELOP.md`: nothing about updating. A line is optional: tests use real git now (`DEVELOP.md:39-60`). `DEVELOP.md` is not on the release list.
- `docs/ARCHITECTURE.md:13` "Boxes run the `main` branch." (above).
- `docs/CONTEXT.md:24` "a small number of boxes: the first unit, a second one, and one as a gift": unchanged.
- File counts at `ARCHITECTURE`/`CONTEXT`: none.
- Tests: no test text-checks any of the above docs (grep for `CODEMAP|ARCHITECTURE|CONTEXT.md|Trixie Setup` in `test/` returns nothing).

## 5. Lessons that apply

From `agents/MEMORY.md`:
- :60-61 "Mason's approval gate cannot read a release path with a space [ACTIVE]... Release the folder instead, such as `docs/`" (sonos D-63). The updater brief lists `release: docs/Trixie Setup.md` at BRIEF.md:129, the same trap. `plans/sonos/AMENDMENTS.md:81-83` shows the earlier fix: `release: docs/` added, with the note "Only `docs/Trixie Setup.md` is to be changed". `plans/sonos/REPORT.md:17` records it. `plans/ui-input/BRIEF.md:119` also has `release: docs/Trixie Setup.md`. I did not look at how ui-input resolved it; the other docs it had to edit (ARCHITECTURE etc.) have no spaces. Expect the same dropped line unless the plan adds `release: docs/` (the brief already lists `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `docs/CODEMAP.md` individually, which would then be covered).
- :18-19 "Make fakes raise on anything they do not implement": the pip/systemctl/health fakes should raise on unexpected arguments, like `FakeMPV`.
- :15-16 "Guard an opt-in test against being named directly": not needed unless the git tests become opt-in (they should not, since V1 counts skips as failure).
- :35-36 "Break the code on purpose to test the tests" (ui-input did this: `plans/ui-input/deliberate-breaks.md`). Rollback and "user data byte-identical" tests are prime candidates for planted breaks.
- :38-39 "Test button handlers without threads": run the Stop hold directly; use real threads only to prove the lock holds. That fits "the lock stops a second concurrent apply()". But a lock test needs a real file lock or a second apply while one is held.
- :52-53 "A 'nothing was sent' test that cannot fail": applies to "refuses with no change" tests. Make them assert HEAD, the tree and the files, and show them failing under a planted change.
- :21-22 "Log network errors by type and code, never their text": a remote URL can hold a token. For the updater, log git failures by exit code, not the stderr text or remote URL. The remote here is a public GitHub URL, but the lesson is cheap.
- :27-28 "Keep branch names out of docs": the brief's docs must say `stable` as a channel name (an option default), which is not a build branch. Avoid `build/updater` and the throwaway branch names in docs.
- :63 "Import `config` before `utils`".
- From `plans/ui-input/AMENDMENTS.md`: D-21 (any failure or skip in `test/` fails V1), D-22 (limits sized from measured run times: two runs took 50.7 s and 22.3 s), D-34 (a test may check the shortest gap between ticks, never the longest: busy machines make events late, never early. Apply to the 180 s health wait: test with a shortened wait and assert only an upper bound on early exit), D-46 (extra tests guard rules a later edit could break unseen, e.g. "input.py cites no plan IDs"), D-48 (teardown with a 10 s limit so a stuck lock fails a test and does not hang the run; use for the lock test), D-14 (a real library's check caught what the fakes would not), D-20 (docs are corrected wherever the build makes them wrong, the brief's own test; the ui-input build fixed more doc lines than its brief named). `IMPLEMENTATION.md:6-37` change log: add a 2026-12-13/14 `updater` entry (the IMPLEMENTATION.md style is "one header per change with its date; one or two lines, then a pointer to the report"). `agents/IMPLEMENTATION.md` is not on the release list. The orchestrator should check that.
- Comment standard: "comments that say why, durable IDs only" (brief item 8). `input.py` is tested to cite no plan IDs (D-46). I found no comment-standard text in the code-review files (grep returned nothing), so I cannot quote the rule. Model it on `test_ui_input.py` and `plans/ui-input/AMENDMENTS.md:59`.

## Risks and traps

1. **Release path with a space** (behaviour-level, gate): the `release: docs/Trixie Setup.md` line is probably dropped. Use `docs/` as in sonos D-63.
2. **Uncontrolled git environment**: identity, default branch, global config. Pass explicit `-c` options or env in every git call and name branches explicitly. Under V1 it runs with an empty HOME, so tests pass in V1 and could fail on the owner's Mac (or the reverse). Run both ways. (implementation detail)
3. **Real `subprocess` is not faked by conftest**: a `sudo systemctl` or `pip` call in `updater.py` would run for real. Inject the runner. Fakes that raise on unexpected commands. (implementation detail)
4. **Any skip fails V1** (ui-input form): do not skip when git is absent. Existing suite has no skipped test (D-21).
5. **Time**: real git in many tests, plus a lock test with threads, against the 120 s pytest limit and the 150 s check limit. Measure and maybe raise (D-22). (implementation detail)
6. **`setup.py` literal parse**: `test_ui_engine.py:44-61` evaluates `setup()` kwargs with `ast.literal_eval`, and `test_sonos.py:163` greps for `"soco==0.33.0",`. An `entry_points` value must stay a literal.
7. **Menu test**: `test_sonos.py:3201` pins the menu list. The `MenuRun` namespace has no `subprocess`, and `os` is a SimpleNamespace with only `execv`; a lifted `run_month_menu` that calls anything new fails with NameError until the fakes grow.
8. **`test_sonos.py:3033-3060` module-order tests** read `livemusic.py` as source: new module-level names (`state`, `player`) or the string positions of "Powered by"/"if missing_speaker:" can break them.
9. **Name clash**: "the updater" in `ARCHITECTURE.md:47` and :118 means `Archivary_Updater`. Rewrite with care so the doc does not conflate the two.
10. **CODEMAP counts**: bin also goes 13 -> 14 and timemachine 56 -> 58, not only trixie 2 -> 3. Recompute from `git ls-files` at the end (I could not run it).
11. **`ARCHITECTURE.md:13` "Boxes run the `main` branch."** and **`Trixie Setup.md:100-101`** go stale and are not in the brief's list (item 4).
12. **KeyError exit test**: `event_loop` (`livemusic.py:751-872`) is huge and hard to lift. Without extracting the "give up" step, the test either reads source with `ast` (weak) or needs many fakes. `os._exit(1)` also cannot be called in a test, so the exit call must be injectable.
13. **Cannot verify in this pass**: executor sandbox rules, git version on the Mac and the Pi, and whether the existing suite currently passes with no skips.

## Open questions

- (behaviour-level) Does the planner want `docs/Trixie Setup.md:100-101` rewritten, and `README.md`/`docs/Building Pi Image.md` left as upstream? The brief's release list leaves out README.md and DEVELOP.md.
- (behaviour-level) Should `ARCHITECTURE.md:13` ("Boxes run the `main` branch") change to say they follow `stable`?
- (behaviour-level) Should the new Update-code screen texts be tested for the lifted `run_month_menu` and Stop hold (the brief's Validation list covers `updater.py` only, not the livemusic changes)? The existing precedent is yes: `MenuRun`, `lift`.
- (implementation detail) Does `agents/IMPLEMENTATION.md` get an entry? It is not on the release list.
- (implementation detail) Is `test_updater` a REQUIRED-key list of about 13 names, with the exact keys decided in the spec?
- (implementation detail) How do the tests isolate git: `GIT_CONFIG_GLOBAL`/`GIT_CONFIG_SYSTEM` variables or `-c` flags? That needs git 2.32 or later. Unverified on the Mac.
