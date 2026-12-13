# Discovery notes: ui-engine, area REPO (main = 3b872b0)

Read-only. Nothing was run. Everything below comes from reading files, so "would break" statements are inferences from reading, not test results.

## Brief claims checked

| Claim | Result | Evidence |
|---|---|---|
| No `timemachine/ui/` exists | holds | The glob of the repo has no `timemachine/ui`. |
| `setup.py` lists packages `timemachine`, `timemachine.fonts`, `timemachine.metadata` | holds | `/Users/drayensor/dev/gizzstream/setup.py:16-21` |
| `setup.py` names each font in `package_data` | holds, but it names only three | `setup.py:51-53` lists `fonts/ariallgt.ttf`, `fonts/DejaVuSansMono-Bold.ttf`, `fonts/FreeMono.ttf`. All of `package_data` hangs off the key `"timemachine"` (`setup.py:49-61`). |
| Fonts dir holds `ariallgt.ttf`, `DejaVuSansMono-Bold.ttf`, `FreeMono.ttf`, `__init__.py` | holds | `__init__.py` is empty (grep for any character found nothing). |
| Fonts are loaded with `pkg_resources.resource_filename("timemachine.fonts", ...)` at `controls.py:814-819` | differs slightly | The calls run at `controls.py:813-823`. The line range 814-819 covers only the first three loads, and there are five fonts. `pkg_resources` is imported at `controls.py:30`. |
| numpy is not in `requirements.txt` or `setup.py` | holds | `requirements.txt:1-18` and `setup.py:28-48` have no numpy. It is also absent from `requirements.lock.txt`. |
| The Pi gets `python3-numpy` from apt at `docs/Trixie Setup.md:48` | holds | Line 48 is the end of the `apt install` block; `python3-numpy` is the last word. |
| `~/tm-env` uses system site packages | holds | `docs/Trixie Setup.md:53` runs `python3 -m venv --system-site-packages ~/tm-env`. |
| The harness fakes `board`, `digitalio`, `adafruit_rgb_display`, `gpiozero`, `mpv` before any `timemachine` import | holds | `test/conftest.py:115-131` fakes those five, plus the `adafruit_rgb_display.st7735` submodule. `install_fakes()` runs at import of the conftest (line 131). |
| Tests run with `~/.venvs/gizzstream/bin/python -m pytest` from the repo root | holds | `DEVELOP.md:53` gives `~/.venvs/gizzstream/bin/python -m pytest test/`. |
| Screen is 160x128 after rotation 90 (270 when `upside_down`) | holds | `controls.py:790` sets 90, or 270 if `upside_down`. `controls.py:807-811` swaps width and height when `rotation % 180 == 90`. |
| Display is `st7735.ST7735R(..., width=128, height=160)` | differs slightly | `controls.py:798-799` is `width=128 + x_offset`, `height=160 + y_offset`. The offsets are set above line 780. |
| Repo is GPL-3.0 (`LICENSE`) | holds | `LICENSE` exists. `setup.py:25,83-84` says GPLv3, with `license_files=("LICENSE",)`. |

One further brief claim is not in my area but is checkable. Brief section 9 allows `requirements.txt` and `setup.py` edits only. See risk R3 below about `DEVELOP.md:47`.

## 1. Packaging

**What setup.py has now** (`setup.py:16-21, 49-61`)
- `package_dir` maps the three packages to their directories. Each key maps to the same path as its name.
- `packages` is a hand-written list of three names. There is no `find_packages`, so `timemachine.ui` will NOT be picked up unless it is added.
- `package_data` has the single key `"timemachine"`, with paths relative to the `timemachine/` directory.

**What must be added**
- `package_dir`: `"timemachine.ui": "timemachine/ui"`, to match the existing style.
- `packages`: `"timemachine.ui"`.
- `package_data["timemachine"]`: add `fonts/LeagueGothic-Regular.ttf`, `fonts/Inter-Bold.otf`, `fonts/Inter-SemiBold.otf`, `fonts/Inter-Medium.otf`, `fonts/licenses/LeagueGothic-OFL.txt` and `fonts/licenses/Inter-OFL.txt`.
  - The licence file names come from `plans/ui-engine/design/assets/licenses/`, which are `Inter-OFL.txt` and `LeagueGothic-OFL.txt`.
  - The font file names are in the design tree: `LeagueGothic-Regular.ttf`, `Inter-Bold.otf`, `Inter-Medium.otf`, `Inter-SemiBold.otf`.

**How a key of `"timemachine"` interacts with the separate package `timemachine.fonts`**
- The existing entries already prove the pattern works. `fonts/ariallgt.ttf` is listed under `"timemachine"` while `timemachine.fonts` is its own package. setuptools resolves a `package_data` pattern against the named package's source dir, with the `fonts/` prefix reaching into the subdirectory.
- Because the fonts are listed under `"timemachine"`, they land in `site-packages/timemachine/fonts/` in a wheel. The loader finds them by `resource_filename("timemachine.fonts", ...)` or by a path relative to `__file__`.
- A `fonts/licenses/` directory has no `__init__.py`. That is fine, because it is data only. An explicit path under the `"timemachine"` key covers it. Do not add a `timemachine.fonts.licenses` package.
- Keep the explicit-path style. Do not use a glob such as `fonts/*.otf`. Globs would work in modern setuptools but would break the repo's convention of naming each file.

**README.md and licences**
- `timemachine/fonts/README.md` need not be in the wheel. The brief does not require it, and the existing fonts have no README. List it only if the owner wants it shipped. It would be `fonts/README.md` under `"timemachine"`.
- The two OFL texts must ship with the fonts, since the OFL requires the licence to travel with the font files. The brief already puts them in `package_data`.
- `license_files=("LICENSE",)` (`setup.py:83`) covers only the repo licence. Do not touch it. A pip-built wheel will not list the OFL texts as licence metadata, only as package data. That is acceptable.

**sdist**
- There is no `MANIFEST.in`. The glob for `MANIFEST.in`, `pyproject.toml`, `setup.cfg` and `pytest.ini` found none of them.
- With no MANIFEST.in, the sdist includes files named in `package_data` and `packages`, so the six new files ship in the sdist as well. The sdist will also pick up `README.md` automatically. `plans/`, `tools/` and `test/` are not in the sdist, and that is fine.
- `tools/pi_bench.py` is deliberately not packaged. It runs from the repo root.

**requirements.lock.txt and tox.ini**
- `requirements.lock.txt` is a pinned pip freeze. It has Pillow 10.1.0 (line 36) and no numpy. The last line is `timemachine@git+https://github.com/eichblatt/deadstream.git@main`, which is upstream, not this fork.
- It is used only by `timemachine/bin/update.sh:19,128` (the old upstream update flow, `pip3 install -r $PIN_FILE`, then `pip3 install --no-deps ... git+https://github.com/eichblatt/deadstream.git@...` at `update.sh:136`).
- `docs/Trixie Setup.md:100-101` says that update flow is not adapted for Trixie. So the lock file is irrelevant to the Pi in use.
- If an old-style update env were ever built from the lock file, the lock has no numpy. Because `--no-deps` is used, numpy would be missing there, and `timemachine.ui` would fail to import. This does not affect the current box. Mention it as a latent issue only. The brief forbids editing the lock file. I would not edit it.
- `tox.ini:1-8` is `deps = pytest`, `commands = pytest`, and tox builds the package via `setup.py`. It would pull numpy from `install_requires` into the tox env. That is fine on a Mac. It needs no change.
- `DEVELOP.md:28-37` already says to run `tox --recreate` when `install_requires` changes.

**.gitignore** (`/Users/drayensor/dev/gizzstream/.gitignore`)
- It does not ignore `*.npz`, `tools/`, `test/fixtures/`, `.otf`, `.ttf` or `.txt`.
- It does ignore these, which matter for names the build might choose:
  - `*mp3`, `*ogg`, `*wav` and `*_ids` (lines 1-4), which are suffix patterns with no leading dot. A fixture or file whose name ends in `ogg`, `wav`, `mp3` or `_ids` would be silently ignored.
  - `dist` (line 37), which matches any path component named `dist`.
  - `*.egg-info`, `/build/`, `__pycache__/`, `.pytest_cache/`.
  - `plans/*/.approved`, `plans/*/coding-flow-state.md`, `plans/*/validation/results/` (lines 41-43).
- So `plans/ui-engine/design/` is not ignored, with one catch to check. The design tree has `reference/anim/*-strip.png`, which is fine. `render_all.py` might write to a path named `dist` or `build`. If it does, those paths would be ignored. I did not read that file.
- The design package names to be committed include `assets/fonts/*.otf`, `assets/licenses/*.txt` and `reference/screens/*.png`. None match an ignore pattern.
- `timemachine/metadata/.gitignore` exists, which is a nested file for the metadata dir. It is not relevant to the new paths.

## 2. How the box is deployed and updated

- `docs/Trixie Setup.md:53`: venv is `~/tm-env`, created with `--system-site-packages`.
- `docs/Trixie Setup.md:57-62`: the repo is cloned to `~/gizzstream`, and `pip install -e .` is run there. The doc says explicitly "so `git pull` takes effect without reinstalling".
- `docs/Trixie Setup.md:76-86` and `timemachine/bin/trixie/install_service.sh:24`: the service is `timemachine.service`, written to `/etc/systemd/system/` with `ExecStart=__VENV__/bin/timemachine` (`timemachine/bin/trixie/timemachine.service:25`) and `WorkingDirectory=__HOME__`. So the service runs the editable install from the venv.
- `docs/Trixie Setup.md:128` also shows the usual `~/tm-env/bin/pip install ...` form and `sudo systemctl restart timemachine`.

**Is `git checkout build/ui-engine` alone enough for `~/tm-env/bin/python tools/pi_bench.py --screen` to import `timemachine.ui`?**
- Very probably yes, by inference. I cannot confirm it without the Pi.
  - The command runs from the repo root, so `tools/pi_bench.py` is found by path.
  - The editable install maps `timemachine` to `~/gizzstream/timemachine`. A new subpackage `timemachine/ui/` with an `__init__.py` is then found by the normal package `__path__` search, with no reinstall.
  - A reinstall would only be needed if the editable install were a "strict" PEP 660 one that lists files. With a plain `pip install -e .` and setuptools<81 this is the default "lenient" mode. Treat it as an unknown (see U2).
- Safer for the script: `tools/pi_bench.py` could insert the repo root onto `sys.path` itself. That makes it work without an editable install, and also from a fresh checkout on the Mac. The brief does not say; the script is allowed to do this.
- The fonts are read from the repo's `timemachine/fonts/` directory, because the editable install points at the checkout. So a checkout alone also brings the four font files.
- The checkout also brings `setup.py` changes. These are inert until someone runs `pip install -e .` again.

**Side effects of importing `timemachine`**
- `timemachine/__init__.py` is empty (the glob listing shows it, and the brief says it is empty). Importing `timemachine.ui.*` therefore runs nothing from `controls.py`, `config.py` or the hardware libraries. This is the key point for `pi_bench`: it must NOT import `timemachine.controls`, or `board`, `digitalio` and `gpiozero` would be loaded for real.
- `controls.py:508, 850, 867` read `$HOME/.knob_sense` and `$HOME/.screen_desc`. Nothing in `timemachine.ui` should touch `controls`. A `--screen` bench has to drive the ST7735 itself, or through `adafruit_rgb_display` and `board` directly, with the service stopped. The brief says the service is stopped for the same reason.

**Would pip try to build numpy on the Pi when `install_requires` gains it?**
- No, by inference. With `--system-site-packages`, pip counts `python3-numpy` from apt as already satisfying an unpinned `numpy` requirement. It would not download or compile anything. That is why the brief wants numpy unpinned, and a version pin would break this.
- Only if a pin or a lower bound exceeded the apt version would pip try to build or fetch. The Pi runs Python 3.13 on 64-bit, so a wheel exists on PyPI anyway.
- On the Mac test venv, numpy must be installed by the owner first (owner setup step 2).
- Any other Pi or old-style install built with `update.sh` and the lock file would lack numpy (see section 1).

## 3. Test harness

**conftest.py, in full** (`/Users/drayensor/dev/gizzstream/test/conftest.py`, 247 lines)
- Fakes: `FakeST7735R` (keeps `.images` copies; class list `instances`), `FakePin`, `FakeLED`, `FakeButton`, `FakeRotaryEncoder` (`steps` attribute), `FakeMPV` (only `loadfile` understood). `install_fakes()` builds modules for `board`, `digitalio`, `adafruit_rgb_display` (with `st7735` submodule and `color565`), `gpiozero`, `mpv`, and force-installs them in `sys.modules` (`conftest.py:115-131`), "unconditional" even on the Pi.
- Env vars: `GIZZ_SCREENSHOTS` (folder for last image per test) and `GIZZ_ARCHIVE_TESTS` (`"1"` opts in to `test_archivary.py`, which is otherwise not collected, `conftest.py:137-156`).
- Autouse fixtures:
  - `_screenshot_of_last_image` (`conftest.py:179-183`) clears `FakeST7735R.instances` and saves a PNG only if `GIZZ_SCREENSHOTS` is set.
  - `shell_calls` (`conftest.py:189-205`) monkeypatches `os.system` to record and return 0, except for the archive tests.
- Non-autouse fixtures: `screen` (builds `controls.screen` with a complete descriptor dict so `~/.screen_desc` is not read, `conftest.py:208-218`), `encoders`, `archive`.
- Options file handling: conftest itself does nothing about `~/.timemachine_options.txt`. The sonos plan isolates it by giving pytest a temporary `HOME`. See section 4.

**Layout**
- `test/__init__.py` exists, so test files are package modules (`test.test_harness`). `test/test_harness.py:12` uses `from . import conftest`. Files present: `test_archivary.py` (not collected by default), `test_harness.py`, `test_harness_hooks.py`, `test_sonos.py`, `test_sonos_buttons.py`, `test_sonos_extra.py`. Plain function tests plus some classes (the sonos planted XML shows `test.test_sonos.TestPause`).
- There is no `pytest.ini`, `pyproject.toml` or `setup.cfg`, so pytest uses defaults (rootdir is the repo root). `test/fixtures/` does not exist yet.
- New test file: `test/test_ui_engine.py`, a module in `test.` The fixture directory `test/fixtures/` has no `__init__.py` need. Load the fixture with a path built from `Path(__file__).parent / "fixtures" / ...`, not from the working directory.

**Network and HOME**
- New tests need neither. `timemachine.ui` has no network or HOME use. The harness itself only touches HOME through `controls.screen` (which the `screen` fixture shields). A ui-engine test that does not import `controls` is unaffected.
- Under the sonos validation script, HOME and TMPDIR point to a temp dir and a socket audit hook refuses non-local network use. numpy and Pillow import fine under that, because they do no network. If the theme loader or `pi_bench` call `os.path.expanduser("~")`, they would see the temp HOME.

**numpy and Pillow versus the fakes**
- The fakes cover only the five Pi modules and the one submodule. `PIL` and `numpy` are real in the test run, and `test_harness.py:8` already imports `PIL.Image`. So the fakes do not affect numpy or Pillow.
- One interaction to know: `adafruit_rgb_display.color565` is faked. If `timemachine.ui` imported `adafruit_rgb_display` for RGB565 packing, it would get the fake. `viz.py` computes its own RGB565 (`quantize565`, `rgb_to_panel`), so there is no conflict. Keep `timemachine.ui` free of any Pi library.

**Exact test command** (`DEVELOP.md:53`): from the repo root, `~/.venvs/gizzstream/bin/python -m pytest test/`. The V1 checks use `-p no:cacheprovider` and `--junitxml=<path>` as well.

## 4. Validation pattern

**plans/sonos/validation/plan.json** (contract `mason-validation/1`)
- `V1`: `kind: "script"`, `run: ["python3", "plans/sonos/validation/v1-sonos-tests-pass.py"]`, `target_free: true`, `timeout_s: 90`.
  - `before`: `expect: "fail"`, `signature: "V1: no test from test/test_sonos.py passed"`.
  - `after`: `expect: "pass"`.
  - `pass_control`: the same script with `--xml plans/sonos/validation/v1-planted-pass.xml`, `from: "synthetic"`.
- Human checks `H1` to `H6`, `kind: "human"`, each with `look_at` and `pass_when` text. The look_at text for H1 holds the Pi deploy commands.

**v1-sonos-tests-pass.py** (`/Users/drayensor/dev/gizzstream/plans/sonos/validation/v1-sonos-tests-pass.py`)
- How it runs pytest (`:70-95`): interpreter `~/.venvs/gizzstream/bin/python`. If that file is missing the check exits 2 ("cannot evaluate"). Command: `python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=<tmp>/junit.xml`.
- Environment (`:28, :80-81`): only `PATH`, `LANG`, `LC_ALL`, `LC_CTYPE` from the caller. `HOME` and `TMPDIR` are set to new dirs inside a `tempfile.mkdtemp`. `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<validation dir>` (so `-p no_network` loads), `V1_NETWORK_LOG=<tmp>/network.log`.
  - A consequence for ui-engine: `PYTHONPATH` is set to the validation dir. `import timemachine` still works only because pytest runs from the repo root and `test/__init__.py` makes rootdir-based import work. numpy must be in `~/.venvs/gizzstream`, or the whole suite collects with an error.
- stdin is `DEVNULL`. Time limit `PYTEST_LIMIT_S = 75` (`:27`). If exceeded, exit 2. The plan's `timeout_s` is 90. If a pytest run writes no XML, exit 2.
- XML reading (`:117-167`): every `testcase` is classified.
  - A child `failure` or `error` means failing.
  - A child `skipped` counts as skipped, unless the module name contains `test_archivary`.
  - Otherwise the test "ran". Tests in a module whose dotted classname contains `test_sonos` count toward the file.
- Behaviour mapping (`:32-53, :108-114`): a dict `BEHAVIOURS` of 20 keys. A test covers a key when its function name is `test_<key>` or `test_<key>__<detail>`, with parameter brackets and classes allowed.
- Failure signature (`:164`): the line `V1: ` followed by the problems joined with `; `. The "before" signature is `V1: no test from test/test_sonos.py passed`, printed when no test of the target file passed. Other problems print as `V1: 2 failed or errored; 1 skipped; no passing test for N of 20 behaviours: ...; M attempts to use the network; pytest exited 1`. Lines before that are `FAILED name: reason`, `SKIPPED ...`, `MISSING test_<key>: ...`, `NETWORK ...`.
- Exit codes: 0 holds, 1 does not hold, 2 could not be evaluated. The sonos script exits 1 if pytest exits non-zero, even when the target tests pass.
- Planted pass: `v1-planted-pass.xml` is a hand-built JUnit XML of 51 tests. It looks like a genuine pytest run (classname `test.test_harness`, `test.test_sonos`, one class `TestPause`) with all 20 behaviours present. The judge accepts it with `--xml`, which makes the "before" run fail and the "pass_control" run pass without needing the build.

**no_network.py**: a pytest plugin that adds `sys.addaudithook`. It refuses and logs `socket.connect`, `sendto`, `sendmsg`, `getaddrinfo` and `gethostbyname` to anywhere but `localhost`, `::1`, `""`, `127.*` or a Unix-socket path. A logged attempt fails V1 even if the code under test swallowed the error.

**plans/test-harness/validation/**
- `plan.json`: the same shape, but `pass_control.from` is `"base-output"` and the before signature is `V1: no test from test/test_harness.py ran`.
- `v1-harness-passes.py`: simpler. It drops env vars beginning `GIZZ_` or `PYTEST_`, does not isolate HOME, has no network hook, requires `MIN_RAN = 6`, and `PYTEST_LIMIT_S = 75`. Same exit codes. It counts a test as belonging to the target if "test_harness" appears in `classname::name`.

**How a ui-engine plan would mirror it** (inference)
- Copy the sonos script, not the harness one. Change `BEHAVIOURS` to ui-engine behaviours: parity, determinism, every scene, panel bytes, bands, fonts, pi_bench. Count tests from a module whose name contains `test_ui_engine`.
- Failure signature for the before run: `V1: no test from test/test_ui_engine.py passed`.
- Keep the temp HOME and `no_network` plugin. Both are harmless for this build and keep it consistent.
- The brief says the check passes "only if the new `test/test_ui_engine.py` tests ran and nothing failed". Use the naming rule so the check can say which areas have no test.
- Time budget: `PYTEST_LIMIT_S = 75` covers the whole `test/` directory. The sonos run is about 2 s for 51 tests. The parity test renders 9 scenes at three times for two shows, plus the pi_bench math-only path ("under 60 s on the Mac" per the brief). The pi_bench test alone could take up to 60 s, which sits close to the 75 s pytest limit and the 90 s plan `timeout_s`. Either raise both limits or keep pi_bench's math path well under 30 s in the test (for example by running it with a fewer-frames flag). This is a real scheduling risk.
- The planted-pass XML needs a new file for ui-engine with the keys listed in its BEHAVIOURS.

**Repo adapter** (`/Users/drayensor/dev/gizzstream/.mason/validation/adapter`, `adapter.json`)
- The adapter is a small Node script (CommonJS). `describe` prints `adapter.json`, `target` prints the one dev target, `session` and `reset` exit 3 with "this adapter declares no persona and no baseline".
- `adapter.json`: contract `mason-validation/1`, `adapter_version` "0.1.0", target `{env: "dev", identity: "gizzstream-local", base_url: "http://127.0.0.1:9"}`, empty personas and baselines. The comment at the top of the script says "Mason's own validation adapter", so it was copied from the Mason repo. Fine, but node must be on the PATH of whoever runs it. It was added on main in 7648eef after the test-harness dry run refused for lack of one.
- The only constraint for ui-engine: `plan.json` must declare no persona and no baseline.

**Friction recorded, to avoid** (both `coding-flow-state.md` files are gitignored by `.gitignore:42` but exist on disk)
1. A `release:` line whose path holds a space is dropped without a word (sonos, Phase 5). The brief's release list has `docs/UI.md`, `DEVELOP.md`, `timemachine/fonts/` and so on, with no spaces, so this is avoided. Do NOT add `docs/Trixie Setup.md` to the release list. If the build wants to update that file, the owner has to approve a rename or a different path.
2. The `rm -rf` recursive rule blocked an architect's and engineers' cleanup of their own temp or scratch folders (sonos Phase 2 and 10, test-harness Phase 2 and 9). Avoid recursive deletes. Use a new empty folder instead. The V1 script uses `shutil.rmtree` in Python, which worked.
3. A search in an installed package was denied by the secrets read rule (sonos Phase 5). Do not read site-packages of things like numpy. Use Context7 or DeepWiki instead.
4. A scripted edit of a test file by an engineer was denied by the auto-mode check. Use the Edit tool.
5. The brief file in sonos held a stray chat line and stopped the build twice. Not applicable here.
6. Test-harness Phase 4: the dry run was refused because the repo had no validation adapter. The adapter now exists, so this does not recur.
7. Late docs: in sonos the docs write needed an extra owner approval (D-63). Here `docs/UI.md` and `DEVELOP.md` are released in the brief, so check that the spec carries them from the start.
8. The sonos phase log shows 20261213T131257Z run V1 passed, with H1-H6 left to the owner. The build only ends after the owner marks the human checks.

## 5. Style and docs

**.pre-commit-config.yaml** (`/Users/drayensor/dev/gizzstream/.pre-commit-config.yaml:1-21`)
- `pre-commit-hooks v4.0.1`: `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-added-large-files` (default limit 500 KB).
- `mirrors-autopep8 v1.5.7`: `--in-place --max-line-length=180`.
- yapf is present but commented out (lines 17-21).
- `.style.yapf` has `column_limit=128` and the usual options, but it is not used by the hooks. Brief says "aim for 120", and 120 sits inside both 128 and 180.

**.githooks/** has only `pre-commit` plus `.sample` files. `pre-commit` is the generated pre-commit launcher script. `.git/config` has no `hooksPath` (grep found only `[core]`, the remote and `[branch "main"]`), so the hooks are not wired in this clone. Whether they run on the owner's Mac is unknown. If they do:
- `check-added-large-files` blocks any file over 500 KB. The brief caps design files at 490 KB (fine), but the parity fixture limit is "under 512 KB". 512 KB is more than 500 KB, so a fixture of 501 to 511 KB would be blocked. Aim for under 500 KB, say under 480 KB.
- `trailing-whitespace` and `end-of-file-fixer` would rewrite the committed design files, for example `SPEC.md` and `gizz_viz.py`, if they have trailing whitespace. The brief says the design is committed "as is". Likewise the `controls.py` file already has trailing spaces (lines 587, 605 and others end with a space), which suggests the hooks are not enforced.
- autopep8 at 180 would reformat new code only if the hooks are active.

**DEVELOP.md** (`/Users/drayensor/dev/gizzstream/DEVELOP.md`, 59 lines)
- Shape: top-level `#` headings with short prose and fenced code blocks: "Set up a development environment" (lines 1-7), "MPV (libmpv) on Fedora" (9-26), "Tox complaining about missing modules" (28-37), "Running the tests on a Mac (gizzstream)" (39-59).
- The last section ends with two bullet lines about `GIZZ_SCREENSHOTS` and `GIZZ_ARCHIVE_TESTS`.
- A pointer line fits best either at the end of the "Running the tests on a Mac" section as another bullet, or as a new short last `#` section such as `# The new screen UI` with one line: "See `docs/UI.md`...". Because the brief asks for exactly one line, an extra bullet or one new two-line section both work. I would put it as a final short heading, since the new UI is not a test option.
- Update needed (see R3): `DEVELOP.md:47` lists the Mac venv install as `pip install pytest Pillow tenacity requests psutil "setuptools<81"`, with no numpy. After this build the tests need numpy there. The brief's "one line" for DEVELOP.md could be that fix, plus the pointer, or the owner may count the pointer only. It is a behaviour-level question (Q3).

**docs/ conventions**
- Files in `docs/`: `AddingArchives.md`, `Building Pi Image.md`, `Trixie Setup.md` (spaces in two names), plus `front_panel.eps` and `front_panel.fig`. There is no docs index and no `CONTEXT.md` or `ARCHITECTURE.md`.
- `docs/AddingArchives.md` is a title heading `#` then `##` and `###` sections. Not table-heavy.
- `docs/Trixie Setup.md` is the best model for UI.md. Its pattern is: a `#` title; a lead paragraph; `##` sections; tables with a pipe format (lines 9-17, 21-29 the problem/fix and pin map tables); numbered steps in fenced code blocks with a one-line description; a ✅ marker for tested steps; short bullet lists under bold labels ("What to expect:"); and a section with feature notes ("gizzstream additions", "Playing on Sonos").
- Style notes for UI.md: plain prose, first-person plural absent, no heading numbering except in setup steps, commands in triple-backtick fences with no language tag, relative references by file path in backticks. A filename for `docs/UI.md` has no space, which is good for the release list.

## Risks and unknowns

### Behaviour-level (the owner would notice)
- **B1. Pi deploy.** After `git checkout build/ui-engine` with the service stopped, `tools/pi_bench.py --screen` is the only new visible thing. It draws to the real panel, so `tools/pi_bench.py` has to build its own display object with the same pin setup as `controls.py:784-803` (D24, D25, BAUDRATE 40000000, `cs=None`, rotation 90/270 by `upside_down`, `bgr` from `~/.screen_desc`, offsets). Neither the brief nor the design says how it should read the screen descriptor, and `--flip`/`--rgb`/`--bgr` flags overlap with it. Wrong handling would show swapped colours or an upside-down image on H1.
- **B2. H2 return to main.** Nothing in this build changes what the classic screen does, and no existing module imports `timemachine.ui`. After `git checkout main`, any leftover untracked files do not matter. This is low risk, but only if the service really runs from the editable checkout. If the owner's Pi runs a non-editable copy, the checkout changes nothing and H1 fails with "No module named timemachine.ui". The notes at `docs/Trixie Setup.md:57-62` say editable, but the real box was not inspected (see U1).
- **B3. Fonts on the box.** The new fonts are loaded in a new loader, so there is no visible change to the classic screen. If the loader fell back to a default font on a missing file, the bench would show wrong text with no error. Make a missing font raise an error.
- **B4. numpy on the Mac.** The owner must install numpy into `~/.venvs/gizzstream` before the V1 run (owner setup step 2). Without it the whole `test/` run fails at collection of the new file and, because pytest exits non-zero, the check fails for every test. `DEVELOP.md:47` does not yet say so (Q3).
- **B5. Large commit.** The design package adds 46 screen PNGs and 6 strips plus fonts, about a few MB in total. It is committed as is, so the repository grows. This is the owner's decision (GZ-D-025) and only noted.

### Implementation details
- **R1. No `MANIFEST.in`, hand-written package list.** `timemachine.ui` must be in `packages` or it ships in neither wheel nor sdist. A test can assert this by parsing `setup.py` (it runs `open("timemachine/.latest_tag")` at import and prints, so run it with `exec` in a temp cwd or read the text). Reading the file text is simpler.
- **R2. `pkg_resources` is deprecated**, and the repo pins `setuptools<81` only for that (`setup.py:44`). The brief says the loader loads "from `timemachine/fonts/`". The simplest and most robust choice is a path built from `Path(__file__).resolve().parent.parent / "fonts"`, with no `pkg_resources`. This also avoids a warning on every import. `controls.py:48` already uses `ROOT_DIR = os.path.dirname(os.path.abspath(__file__))`, and `FONTS_DIR = os.path.join(ROOT_DIR, "fonts")` exists at `controls.py:49`. That is the closest precedent. It would work from a source checkout, an editable install and a wheel alike.
- **R3. Mac venv list.** `DEVELOP.md:47` omits numpy (see B4).
- **R4. `.gitignore` suffix patterns** `*ogg`, `*wav`, `*mp3`, `*_ids` (lines 1-4) and `dist`. A fixture name such as `parity_ids.npz` would be ignored. `test/fixtures/parity.npz` is safe. Check the names after writing. `git status` would not show an ignored file, so a missing fixture would only appear in CI or on another machine.
- **R5. Fixture size** (see section 5): target under 500 KB if the pre-commit hook is active.
- **R6. Test time.** The whole suite has a 75 s pytest limit in the copied scripts (section 4). The parity and pi_bench tests need a budget. Set the new plan's limits with margin.
- **R7. `from . import conftest`** in `test_harness.py:12` shows tests can import the conftest as a package module. A new test file does not need it.
- **R8. Python versions.** `setup.py:22` says `python_requires=">=3.6"`, but the Mac venv is 3.13 and the Pi runs 3.13. Type hints and f-strings in the new package should keep working on 3.13. If the brief's "typed" means modern syntax such as `X | None` or `list[int]`, it would break the stated minimum of 3.6, but nothing in the repo runs below 3.13 now. Say so in the notes if the code uses it.
- **R9. `tools/` does not exist.** `tools/pi_bench.py` creates the directory. It is not a package and has no `__init__.py`. It has to add the repo root to `sys.path` itself (see section 2), or be run with `python -m`.
- **R10. Two copies of pi_bench.** The design package also holds `plans/ui-engine/design/tools/pi_bench.py` (visible in the listing as `tools/pi_bench.py` under the design dir). The new `tools/pi_bench.py` at repo root is a port of that one. Keep the design copy unedited.

### Unknowns (not verified)
- U1. Whether the real Pi's `~/tm-env` has an editable install from `~/gizzstream` (the doc says so, the box was not inspected). A one-line check for the owner: `~/tm-env/bin/pip show -f timemachine | head`, or `~/tm-env/bin/python -c "import timemachine; print(timemachine.__file__)"`.
- U2. Whether the editable install is the lenient or the strict kind. With strict mode, a new subpackage may need `pip install -e .` again.
- U3. Whether the pre-commit hooks run on the owner's machine. `.git/config` has no `hooksPath`, but `pre-commit install` would put a file in `.git/hooks/`, and the `.git/hooks` listing shows only `.sample` files. So they are probably not active. This was read from a file listing, not confirmed.
- U4. I did not read `SPEC.md`, `gizz_viz.py`, `gizz_ui.py` or `render_all.py`, by instruction. I did not check whether `render_all.py` writes to ignored paths such as `dist` or `build`.
- U5. numpy and Pillow versions on the Pi (apt) and in the Mac venv. The parity check of `texture()` and `record()` allows 1 level per channel for "different Pillow versions", so a resampling difference between Pillow in the Mac venv and the one used to make the golden fixture is already allowed for. numpy behaviour that could change index frames (float rounding, `astype`, random generator algorithm) is for the other two discoverers.
- U6. Did not confirm the exact test count in the current suite. The sonos build log says 443 tests passed at Phase 10, so the new file adds to roughly that.

Files most relevant (absolute paths):
- `/Users/drayensor/dev/gizzstream/setup.py`
- `/Users/drayensor/dev/gizzstream/requirements.txt`
- `/Users/drayensor/dev/gizzstream/requirements.lock.txt`
- `/Users/drayensor/dev/gizzstream/tox.ini`
- `/Users/drayensor/dev/gizzstream/.gitignore`
- `/Users/drayensor/dev/gizzstream/test/conftest.py`
- `/Users/drayensor/dev/gizzstream/timemachine/controls.py` (lines 48-49, 780-823)
- `/Users/drayensor/dev/gizzstream/docs/Trixie Setup.md`
- `/Users/drayensor/dev/gizzstream/timemachine/bin/trixie/install_service.sh`
- `/Users/drayensor/dev/gizzstream/timemachine/bin/trixie/timemachine.service`
- `/Users/drayensor/dev/gizzstream/timemachine/bin/update.sh`
- `/Users/drayensor/dev/gizzstream/DEVELOP.md`
- `/Users/drayensor/dev/gizzstream/.pre-commit-config.yaml`
- `/Users/drayensor/dev/gizzstream/.style.yapf`
- `/Users/drayensor/dev/gizzstream/plans/sonos/validation/plan.json`
- `/Users/drayensor/dev/gizzstream/plans/sonos/validation/v1-sonos-tests-pass.py`
- `/Users/drayensor/dev/gizzstream/plans/sonos/validation/no_network.py`
- `/Users/drayensor/dev/gizzstream/plans/sonos/validation/v1-planted-pass.xml`
- `/Users/drayensor/dev/gizzstream/plans/test-harness/validation/plan.json`
- `/Users/drayensor/dev/gizzstream/plans/test-harness/validation/v1-harness-passes.py`
- `/Users/drayensor/dev/gizzstream/.mason/validation/adapter`
- `/Users/drayensor/dev/gizzstream/.mason/validation/adapter.json`
- `/Users/drayensor/dev/gizzstream/plans/sonos/coding-flow-state.md`
- `/Users/drayensor/dev/gizzstream/plans/test-harness/coding-flow-state.md`
