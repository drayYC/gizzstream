# Discovery notes: ui-screens, area TESTS / TOOLS / VALIDATION / DOCS

Read-only. Nothing was run. "Verified" means I read it in the repo. "Assumption" means I inferred it.

## Brief claims checked

Brief: /Users/drayensor/dev/gizzstream/plans/ui-screens/BRIEF.md

- docs/UI.md:31-32 (`text.py`, `screens.py` marked "not yet"): TRUE. L31 is `` `text.py` | Text drawing helpers. | not yet ``. L32 is `` `screens.py` | The screens. | not yet ``.
- docs/CODEMAP.md:38-44 (`timemachine/ui/` list): TRUE, but the range is 38-45. The header is L38 and the list is L40-45, six entries including `__init__.py`. Its count is `(6)`, and 6+2 = 8 matches the brief.
- docs/CODEMAP.md:75-85 (test list and `fixtures/`): DIFFERS. The `test/ (14)` header is L76, the list is L78-87, and `fixtures/` is L87.
- docs/CODEMAP.md:87-89 (tools list): DIFFERS. The `## tools/ (1)` header is L89 and the `pi_bench.py` entry is L91. The content claim holds and only the line numbers moved.
- docs/CONTEXT.md:54: TRUE. It says "Planned builds after `ui-input`: `ui-screens`, `ui-render`, `ui-app`, `ui-menus`." and "Only its art engine and input model exist."
- docs/ARCHITECTURE.md:117-125: TRUE. The `## New UI engine (timemachine/ui/)` section runs exactly L117-125.
- `test/conftest.py` saves each test's final screen when `GIZZ_SCREENSHOTS` is set: TRUE, at conftest.py:179-183 (autouse `_screenshot_of_last_image`). It saves only images that went through `FakeST7735R`. A pure drawing test that never touches the fake display saves nothing.
- Build 1 golden `test/fixtures/ui_engine_golden.npz.xz` made by `make_ui_engine_golden.py`: TRUE.
- The 46 reference screens: PARTLY CHECKED. I counted the S01 to S20c PNG names in `plans/ui-engine/design/reference/screens/`, and six strips are in `reference/anim/` (A1, A2, A3, A12, A13, A14). I did not count to exactly 46.
- Pillow 13.0.0 / numpy 2.5.3 on Linux, the ~0.4 s render time, and `to_panel(im, x0=0, y0=0)` / `W, H = 160, 128`: NOT CHECKABLE from my area (other areas, or a run is needed).
- Counts from `git ls-files`: NOT CHECKABLE, because I cannot run git.

## Item 1: test/conftest.py, test/test_ui_engine.py, make_ui_engine_golden.py

### test/conftest.py (247 lines)
- `install_fakes()` runs unconditionally at L131 (board, digitalio, adafruit_rgb_display, gpiozero, mpv).
- Autouse fixtures are `_screenshot_of_last_image` (L179-183, clears `FakeST7735R.instances`) and `shell_calls` (monkeypatches `os.system`). Fixtures `screen`, `encoders` and `archive` also exist.
- `pytest_ignore_collect` skips `test_archivary.py` unless `GIZZ_ARCHIVE_TESTS=1`.
- Nothing in it is Pillow-specific. Pure drawing tests only meet the autouse fixtures.

### test/test_ui_engine.py (1652 lines)
- Header docstring: "nothing here reads plans/".
- `ROOT` is at L28. The `Golden` class (L78-99) is cached with `lru_cache`. `parity_message` (L113-118) is shaped for the golden's stored-versions text.
- The Pillow tolerance rule is exact on the same Pillow version and 1 level per channel on another (L643-645, L1195-1202). The brief's 2/255 mean-difference rule for reference PNGs is different, and I found no existing helper for it.
- `test_packaging` (L59-72) reads `setup()` through `ast`. It checks `timemachine.ui` is in `packages`, `package_dir["timemachine.ui"]`, numpy in `install_requires` and `requirements.txt`, and the font and licence entries. There is no exact file list for `timemachine/ui/`.
- `test_init_is_docstring_only` (L137-143) needs the `__init__.py` docstring to contain "viz.py", "theme.py", "scenes.py", "records.py" and "docs/UI.md". It also asserts `len(tree.body) == 1`. Extra words are allowed.
- `test_import_order` (L1401-1413) is parametrized over only `["viz", "theme", "scenes", "records"]`.
  - It runs in a child process with env `{PYTHONPATH: ROOT, PATH: "/usr/bin:/bin", HOME: tmp, PYTHONDONTWRITEBYTECODE: "1"}` and `timeout=60`.
  - The probe forbids at import: `ImageFont.truetype/load/load_default`, `ImageDraw.Draw`, `Image.new/fromarray/open`. It also asserts no hardware modules, no fonts loaded, no art made and no other `timemachine.*` modules.
  - `text.py` and `screens.py` are not covered by it. That is a fact. Whether they must stay import-light is for the architect.
- `test_pi_bench_*` (L1416-1571) loads `tools/pi_bench.py` with `spec_from_file_location`. It runs it in a subprocess with `cwd=tmp_path`, a short `bench_env` and `timeout=60`. This is the existing pattern for testing a tool script.
- `test_docs_example_scene*` (L1574-1651): `docs_example_source()` (L1581) uses the regex ```` ^```python\n(.*?)^```$ ```` and asserts exactly one match in `docs/UI.md` (L1582). `test_docs_example_scene__one_python_block` proves it.
  - Hazard: a new "Screens" section in `docs/UI.md` must not add a ```` ```python ```` fence. Use ```` ```text ```` or a bare fence.
  - The only python block now is the Checker scene at UI.md L117-140.

### test/test_ui_input.py reads docs/UI.md too (extra finding)
- L1798-1831: it reads the section `^## Input model\n(.*?)(?=^## |\Z)` (L1807-1808) and requires it to exist.
- It also requires a table row starting `| `input.py` |` (L1819).
- It asserts exactly one ```` ^```python$ ```` block (L1831).
- So the UI.md edit must keep the "## Input model" section and the `input.py` table row. The table rows for `text.py` and `screens.py` may change, but not that one.

### test/fixtures/make_ui_engine_golden.py (252 lines)
- Run with `~/.venvs/gizzstream/bin/python test/fixtures/make_ui_engine_golden.py`.
- It sets `sys.dont_write_bytecode = True` before its imports.
- It puts `plans/ui-engine/design` on `sys.path` and imports `gizz_ui` and `gizz_viz`. It never imports `render_all`, which writes pictures on import. It imports nothing from `timemachine`.
- It writes the `.npz.xz` byte-identically: zip dates fixed at 1980-01-01, sorted keys, LZMA `FORMAT_XZ` with preset `9|PRESET_EXTREME`.
- Its docstring documents the file layout.
- `PLAYING_SHOWS` holds gd and osees sample dicts with `collection`, `date`, `venue`, `track`, `n`, `N`, `frac`, `sbd`, `tapes`.
- This is the style model for any new regenerate script or `test/ui_samples.py`.

## Item 2: tools/pi_bench.py, .gitignore, tox.ini, setup.py

### tools/pi_bench.py (201 lines)
- It starts with `#!/usr/bin/env python3` and a docstring that says "Importing this file prints nothing and touches no hardware; everything happens in main()."
- `ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))` and `sys.path.insert(0, ROOT)` are at module level.
- `load_engine()` imports numpy, PIL and `timemachine.ui` inside a function. The comment says the pre-commit autopep8 pass may hoist module-level imports above the `sys.path` line. It returns a `SimpleNamespace`.
- `parse_args(argv)` uses argparse, with a mutually exclusive `--rgb`/`--bgr` group.
- `main(argv=None, scene_seconds=6.0)` returns 0, and `sys.exit(main())` sits under a `__main__` guard.
- The last output is a "--- paste this back ---" block.
- `test_pi_bench_imports` asserts `sys.path[0] == ROOT` and that `timemachine` is not in `sys.modules` after the file is loaded.

### Assumptions about reusing `test/ui_samples.py` from a tool (not run)
- `test/__init__.py` exists, so `test` is a package.
- `from test import ui_samples` would need ROOT first on `sys.path` to beat the stdlib `test` package. `pi_bench.py` already puts ROOT at `sys.path[0]`.
- pytest's JUnit classname would be `test.test_ui_screens`. The V1 script matches `"test_ui_screens" in module`.

### .gitignore (47 lines)
- It ignores `__pycache__/`, `*.pyc`, `*mp3`, `*ogg`, `*wav`, `*_ids`, `plans/*/validation/results/`, `plans/*/coding-flow-state.md`, `plans/*/.approved` and `agents/TEMP/`.
- Nothing matches `ui-renders/` or PNGs. A default output folder `./ui-renders/` from `tools/render_screens.py` would show as untracked. `.gitignore` is not in the brief's release list (L97-105). Whether to add a line is a decision for the architect.
- `test/reference/ui/*.png` (if reference PNGs are copied into `test/`) would be tracked.

### tox.ini (8 lines)
- `deps = pytest` and `commands = pytest`. It does not list numpy or Pillow.

### setup.py
- `timemachine.ui` is in `packages`/`package_dir` (L16-22), so new `text.py` and `screens.py` are packaged automatically. There is no `py_modules`.
- `package_data["timemachine"]` (L51-69) holds fonts, metadata, `options.txt` and `.latest_tag`.
- `test/` and `tools/` are not packaged. `install_requires` has numpy and Pillow (L38-39).
- Console script: `gizzstream-update=timemachine.updater:main`.
- No setup.py change appears to be needed unless fonts or data files are added. I did not check whether the new screens need extra fonts.

## Item 3: the pinned validation plan pattern

### Files to create, using ui-input as the latest template
- `plans/ui-screens/validation/plan.json`
- `plans/ui-screens/validation/v1-ui-screens-tests-pass.py`
- `plans/ui-screens/validation/no_network.py`, a copy of the same plugin
- `plans/ui-screens/validation/v1-planted-pass.xml`
- `plans/ui-screens/validation.listing`, the sha256 hashes of those four files

### plan.json, check V1
- `"kind": "script"`
- `"run": ["python3", "plans/ui-screens/validation/v1-ui-screens-tests-pass.py"]`
- `"target_free": true`
- `"before": {"expect": "fail", "signature": "V1: no test from test/test_ui_screens.py passed"}`
- `"after": {"expect": "pass"}`
- `"pass_control": {"run": [..., "--xml", "plans/ui-screens/validation/v1-planted-pass.xml"], "from": "synthetic"}`
- `"timeout_s"`: 150 in ui-engine and ui-input, 90 in sonos, 170 in updater.
- The title pattern is "pytest over test/ passes offline: test_X.py has a passing test for each of the spec's N required keys, none fail, none are skipped". N must match the REQUIRED dict, the planted pass and the pin together (updater D-49).

### The script
- It runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=...`. If that interpreter is missing it exits 2 (unevaluable).
- Its environment keeps only `PATH`, `LANG`, `LC_ALL` and `LC_CTYPE` (`KEPT_ENV`). `HOME` and `TMPDIR` point to a temp folder. It also sets `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=VALIDATION_DIR` and `V1_NETWORK_LOG`. stdin is DEVNULL.
- `PYTEST_LIMIT_S` is 120 in ui-engine and ui-input, 75 in sonos and 150 in updater.
- The `REQUIRED` dict maps key to description (sonos calls it `BEHAVIOURS`). The docstring has a "NAMING RULE" paragraph.
- `judge()` counts `testcase` elements:
  - A `failure` or `error` counts as failing.
  - A `skipped` counts as a skip and fails the check.
  - `feature` counts passes whose classname contains `test_ui_screens`.
  - `covered` is the set of keys.
- `key_of` splits on `[` and then on `__`. A test named `test_<key>` or `test_<key>__<detail>` counts for the key, and parametrize ids are fine.
- The check fails if no feature test passed, any failure or error occurred, any skip occurred, a key is missing, a network attempt was logged, or pytest exited nonzero.
- Exit codes: 0 holds, 1 does not hold, 2 could not be evaluated.
- `no_network.py` is an audit-hook plugin. It logs and refuses non-local `connect`, `sendto`, `sendmsg`, `getaddrinfo` and `gethostbyname`. It watches only the pytest process, not child processes.
- The planted-pass XML (ui-input: 37 testcases) holds:
  - a few `test.test_harness` and `test.test_ui_engine` cases
  - one case per key under classname `test.test_ui_input`, including one parametrized `[...]` id and one class-based case
  - one free-name test, `test_a_test_with_a_free_name`

### Per-build differences
| Build | Keys | `PYTEST_LIMIT_S` | `timeout_s` | Human checks |
|---|---|---|---|---|
| sonos | (its own list) | 75 | 90 | 6 |
| ui-engine | 27 | 120 | 150 | 2 |
| ui-input | 32 | 120 | 150 | 3 |
| updater | 58 | 150 | 170 | 5 |

- sonos also uses `capture_output` and ignores skips from `test_archivary`.
- updater adds `need_git()` and `GIT_ALLOW_PROTOCOL=file`.
- ui-screens has no owner-run checks (BRIEF.md L138), so it is V1 only.

### Pin rule
The pinned test file `test/test_ui_screens.py` may not change after Phase 5.
- The updater build closed a review MAJOR with a new file, `test/test_updater_texts.py` (`plans/updater/coding-flow-state.md:34`).
- test-harness D-10 did the same with a third test file.

### Timing
- The updater's full suite was 1218 tests (272 from `test_updater.py`). Its first V1 run on a busy Mac hit "cannot evaluate: pytest did not finish in 150 s", and the retry passed (`plans/updater/validation/results/20261214T011204Z-run-7b0185/`).
- Updater flow-state timings: a 95 s wall run, 48.9 s CPU, and baselines of 52.9 s and 22.1 s.
- Any ui-screens limit sits on top of that suite. If the brief's ~0.4 s per render holds, 46 renders add about 18 s. That is an assumption.

## Item 4: docs to change, stale lines and style headers

### docs/UI.md (289 lines)
- Style header: none beyond `# The new UI (`timemachine/ui/`)` and `## What it is`.
- Stale or needing change:
  - L31-32: the "not yet" rows (named by the brief).
  - L8-12, L14-15: scope text, "The new UI lands as six builds (GZ-D-021); this page is kept up to date as each one arrives", and the list "colors, bands, fonts, nine art scenes, record art, ... and the input model".
  - L21: "Later builds add modules next to the first five."
  - L23-38: the module table.
  - L40: "The option `UI` ... does not exist yet."
  - L42: "Each of the five modules that exist can be imported on its own..." This was already off, since the table lists `input.py` as well.
  - L161-162: "The screens will read those events."
  - L274-288: "The parity fixture" section. It says tests "read only that file, never `plans/`". After this build, screens are checked against reference PNGs, and that section does not cover them.
- L239-272 `## Timing the engine with tools/pi_bench.py` is the format model for a new render-tool section.
- Test constraints on this page are in Item 1: one python fence, the "## Input model" section and the `| `input.py` |` row.

### docs/CODEMAP.md (126 lines)
- Style header (L3-4): "Purpose: where every folder and file is, with a few words on each." and "Style: one header per folder: path, number of tracked files below it, description. Subfolders are one header level deeper. Immediate files only. Rebuild it from `git ls-files` when files move."
- Lines the brief names: L38-45, the test list (actually L76-87), and the tools list (actually L89-91).
- Count lines the brief does not name, which change when files are added:
  - L6: `## . (265) root`
  - L18: `## timemachine/ (58)` (+2 for `text.py` and `screens.py`)
  - L38: `### timemachine/ui/ (6)` becomes 8
  - L76: `## test/ (14)` (new test file, and a fixtures or reference folder)
  - L89: `## tools/ (1)` (`render_screens.py` makes 2)
  - L93: `## docs/ (12)` and L97, the UI.md entry
  - L107: `## plans/ (147)` and the per-folder counts at L109-111 (`ui-engine/design/` is 63 at L111; `ui-screens/` is not yet listed)
- `plans/classic-fixes/` is untracked and not part of this build. It affects the plans count only if it gets committed.
- Exact new counts need `git ls-files` after the change, which I cannot run.

### docs/CONTEXT.md (66 lines)
- Style header (L3-4): "Purpose: what this product is, who it is for, and what its words mean." and "Style: business and domain only, short sentences. How it works is in `docs/ARCHITECTURE.md`. Update it when the product changes, not when the code does."
- L54 is the line the brief names. It lists `ui-screens` as planned.
- L16 ("It is building a new screen design.") and L49 ("The owner has checked Sonos playback and the new art engine on a real box.") need no change as far as I can see.
- Because of the style header, a code-level change such as "screens are drawing functions" belongs in ARCHITECTURE, not here.

### docs/ARCHITECTURE.md (148 lines)
- Style header (L3-4): "Purpose: how the device program works and what breaks if you change it carelessly." and "Style: technical only, short bullets, function names over line numbers. Files are listed in `docs/CODEMAP.md`, versions in `docs/TECHSTACK.md`, words in `docs/CONTEXT.md`. Source wins over this file."
- L117-125 is the "New UI engine" section.
  - L119 says "Built and tested. The app uses only the press guard in `input.py`; the rest is not used."
  - L121 says "Pillow and numpy only, except `input.py`".
  - L122 says "It is a pixel-exact port of `plans/ui-engine/design/`. A changed pixel fails the golden test." This is only partly true once screens are checked against PNGs instead of the golden file.
  - L125 says "Planned rules for later builds: one renderer, push only changed rectangles, and never let drawing block input."
- L29 says "`ui` modules import nothing from the rest of the package." A `screens.py` that imports `theme`, `viz` and `records` inside `ui` is consistent with it.
- The L127-135 "Testing" section is unaffected unless the render tool or the reference PNGs are mentioned.

### NOT CHECKED
`docs/ASSUMPTIONS.md`, `DEVELOP.md`, `docs/TECHSTACK.md`, `docs/DEPENDENCIES.md`, and the "Next planned build" and change-log entries in `agents/IMPLEMENTATION.md`. The brief does not name them. They may carry stale lines.

## Item 5: lessons from agents/MEMORY.md and earlier build records

### From agents/MEMORY.md (read in full)
- Guard an opt-in test against being named directly (test-harness D-16).
- Make fakes raise on anything they do not implement (D-17).
- Log network errors by type and code, never their text (sonos).
- Do not let one bad device hide the others (sonos).
- Keep branch names out of docs (ui-engine D-44).
- What worked:
  - Break the code on purpose to test the tests (test-harness D-10; ui-engine D-49, three kinds of port error out of 35 planted).
  - Run import-order tests in a child process with a short environment and a time limit (ui-engine D-43).
  - Make generated fixtures byte-identical, with fixed zip dates and sorted keys (ui-engine D-33).
- What failed: a "nothing was sent" test that cannot fail. Check that such a test fails when the call is made.
- Discoveries:
  - Mason's approval gate cannot read a release path with a space (sonos D-63). A `release:` line with a space is dropped silently, so release the folder.
  - Import `config` before `utils`.
  - archive.org download addresses redirect.

### From earlier review and break records
- ui-input, `code-review-findings.md`:
  - MAJOR 4: a `boundaries` start time of 1000.0 never fell short, so the allowance was untested. It was fixed.
  - Open MINORs: a weak accept-only-`KeyError` test, a test that reads a private field, a teardown that can hang if a lock is held, and a test that can fail on a busy machine and does not prove which clock is used.
  - `deliberate-breaks.md` is a Key / Deliberate break / Test-seen-failing table plus a "Fix round" table. One break (`model_is_pure`, thread started) was not caught at first, and the test was strengthened.
- updater, `test-review-findings.md`:
  - MAJOR 1: tests compared against the code's own text table, so none could fail. It was fixed with `test/test_updater_texts.py`.
  - MINOR 3: 1 s and 2 s real-process limits can fail on a stalled machine.
  - MINOR 4: real `fsync` is slow on a loaded disk.
  - MINOR 5: a test fails if pytest's tmp folder is inside a git repo.
- updater, `code-review-findings.md`: one break per key is not enough. Each case or cut point needs its own break (`breaks.md` has the format).
- `plans/updater/REPORT.md`: V1 "can hit its 150 s limit; that happened once". It also says the test file is locked once the approved check has run on it.
- ui-input `REPORT.md` has a numbered "Brief's list" answer format and an "Open findings" section.
- Process lessons from the flow-state files:
  - A scripted edit of a test file by an engineer was denied by auto mode, so use the Edit tool.
  - A hook blocked a heredoc whose table cell named a forced git cleanup, so use Write.
  - Stopping a hung pytest by name was denied, so use the PID.
  - A site-packages search was denied by the secrets rule, so use Context7 or DeepWiki.

### NOT READ
`plans/ui-engine/REPORT.md`, `plans/ui-engine/review-findings.md`, `plans/sonos/*findings.md`.

## Gaps and risks

1. V1 judges test names only.
   - A parity test over 46 screens only counts toward the required keys if each key has a test named `test_<key>` or `test_<key>__<detail>`.
   - A parametrized id like `test_<key>[S01]` works because `key_of` splits on `[`. Choosing the keys is the architect's job.
   - The planted pass needs one passing case per key plus a free-name test.
2. After Phase 5, a review MAJOR cannot go into `test/test_ui_screens.py`. It needs a new test file, as the updater did.
3. Run time.
   - The updater's V1 already hit its 150 s limit once.
   - V1 for ui-screens runs the whole suite, so its `PYTEST_LIMIT_S` and `timeout_s` should be set above 150/170. That is an assumption based on the updater numbers.
4. A second ```` ```python ```` fence in `docs/UI.md` breaks `test_docs_example_scene` and `test_ui_input.py:1831`. The "## Input model" section and the `| `input.py` |` row must stay.
5. `test_import_order` does not cover `text.py` and `screens.py`, and nothing else tests that they are import-light.
6. `conftest.py` screenshots only cover images shown on the fake display, so a pure drawing test saves none.
7. `ui-renders/` is not in `.gitignore`, and `.gitignore` is not in the brief's release list.
8. Brief line numbers for CODEMAP are off (75-85 should be 76-87, 87-89 should be 89-91). The CODEMAP count lines at L6, L18, L76, L89, L93 and L107-111 are not named in the brief and will also go stale.
9. ARCHITECTURE L122 ("A changed pixel fails the golden test") becomes only partly true, and UI.md L274-288 does not cover the reference PNGs.
10. Tests must not read their expected values from the code under test (updater MAJOR 1) or from private fields (ui-input MINOR). A "nothing drawn" or "unchanged" check needs a proof that it can fail.
11. Deliberate breaks should be one per distinct behaviour, written to `breaks.md` or `deliberate-breaks.md` in the existing table format.
12. Not run: the claim that `from test import ui_samples` works from `tools/`. Not run: Pillow and numpy versions, render time, and the PNG count of 46. A run by the executor is needed for those.
13. `docs/ASSUMPTIONS.md`, `DEVELOP.md`, `docs/TECHSTACK.md`, `docs/DEPENDENCIES.md` and the "Next planned build" entry in `agents/IMPLEMENTATION.md` were not read. I do not know whether they are stale.
