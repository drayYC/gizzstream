## Brief claims checked

Mason prep: the bootstrap was not injected, so I ran adhoc load-context. I read docs/ARCHITECTURE.md in full, agents/MEMORY.md, the change log of agents/IMPLEMENTATION.md, and the brief. docs/CONTEXT.md I did not re-read.

| Claim | Evidence | Verdict |
| --- | --- | --- |
| Decisions end at GZ-D-026 | GZ-D-026 appears only at docs/UI.md:750. The GZ-D series is defined at plans/ui-engine/BRIEF.md:168-176 (D-021 to D-025) and plans/ui-engine/design/SPEC.md:665-683 (D-006 to D-020). | holds. There is no decisions file. GZ-D-026 lives only in prose. |
| "Continue from GZ-D-026 and the wifi-setup AMENDMENTS" | There are two numbering schemes. GZ-D-xxx is the UI-design series. The build D-numbers are one global series: plans/wifi-setup/AMENDMENTS.md:3 says it continues from sonos-length (last D-266), and wifi-setup's last numbered line is D-296 (:40). wifi-setup also lists D-355 and D-357 in plans/wifi-setup/REPORT.md:12, so its highest number may be D-357 or higher. Check the tail of AMENDMENTS.md before numbering. Amendments there are named A1, A2, A3. | differs (best-tape's own D-numbers should continue from the highest D in plans/wifi-setup/AMENDMENTS.md and REPORT.md, not restart at 027). |
| Suite ran over 190 s at wifi-setup, 3046 tests | plans/wifi-setup/REPORT.md:7 says "suite 3046 passed". plans/wifi-setup/validation/v1-wifi-setup-tests-pass.py:35-37 says 166 s and 203 s at 2726 tests (base 2d7dfa5), with PYTEST_LIMIT_S = 610 and plan.json timeout_s 640. The wifi-setup BRIEF:256 says "about 190 s at ui-polish". | holds. Over 190 s is true. Timings were 166 to 203 s under load at 2726 tests, and 3046 is the final count. |
| Prior art is MIT | RelistenApi LICENSE is MIT (copyright Alec Gorge, 2016-2018). relisten-web is **AGPL-3.0**, per its README. | differs. Only the API repo is MIT. The brief's "take the idea, not the code" is right, and it matters more for the AGPL repo. In docs/UI.md credit the API repo as MIT and relisten-web as AGPL-3.0, or credit neither by licence. |
| Relisten's order is "soundboard, favoured tapers (Charlie Miller), newer etree ID, weighted rating" | CatalogSourceRanking.cs and sortSources.ts both do exactly this. See item 5. | holds. The favoured tapers are Charlie Miller and Peter Costello. |
| "docs/ARCHITECTURE.md `best_tape` takes the first" | ARCHITECTURE.md:128 says "`best_tape` takes the first." | holds. This line will go stale. |

## 1. Test harness and validation layout

**test/conftest.py** (382 lines)
- `install_fakes()` (:232-248) always replaces board, digitalio, adafruit_rgb_display, gpiozero and mpv. `FakeMPV.command` (:208) raises `NotImplementedError` for anything but `loadfile`. The pattern from MEMORY.md is "make fakes raise on anything they do not implement".
- Autouse fixture `shell_calls` (:306-322) monkeypatches `os.system` to record and return 0. It is skipped for test_archivary.py.
- Autouse `_screenshot_of_last_image` (:296) clears `FakeST7735R.instances` and saves screenshots only if `GIZZ_SCREENSHOTS` is set.
- `FakeClock` (:43) has `__call__` and `advance(s)`. The fixture is `fake_clock` (:325). `make_panel` (:330) builds the block-pushing fake panel. `screen`, `encoders`, and `archive` (a `FakeArchive` with `.dates` and `.tape_dates`, :362-381) are also here.
- There is no network guard in conftest. It is not pinned in tox.ini or pytest settings. The guard lives only in the validation plan as `no_network.py`. Tests must be offline by themselves, and best-tape's refresh test needs an injected downloader.
- Opt-in rule (:254-273): test_archivary.py needs `GIZZ_ARCHIVE_TESTS=1`. It is ignored at collection and raises `UsageError` if named directly.

**Validation layout to copy** (the wifi-setup folder is the model: `plans/wifi-setup/validation/`)
- `plan.json` has `"contract": "mason-validation/1"` and `"feature"`. The V1 check is `kind: "script"`, `run: ["python3", "plans/<f>/validation/v1-...-pass.py"]`, `target_free: true`, `before: {expect: "fail", signature: "V1: no test passed from <first file>"}`, `after: {expect: "pass"}`, and `timeout_s: 640`. The `pass_control` block is `{"run": [..., "--xml", ".../v1-planted-pass.xml"], "from": "base-output"}`. H-checks are `kind: "human"` with a `human: {look_at, pass_when}` block. The wifi-setup H1-H7 entries are the template for best-tape's H1-H5. The brief's H table is the source of truth for commands, and the `look_at` text should repeat the deploy command from the brief.
- `v1-wifi-setup-tests-pass.py` (copy as `v1-best-tape-tests-pass.py`):
  - The default mode runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=...`.
  - It sets HOME and TMPDIR to a temp folder. `KEPT_ENV` is PATH, LANG, LC_ALL, LC_CTYPE. It sets `PYTHONPATH=VALIDATION_DIR` and `V1_NETWORK_LOG`. It also sets `GIT_ALLOW_PROTOCOL=file`, which best-tape can drop if no test uses git.
  - `judge()` parses the XML with ElementTree, collects `testcase` nodes, and matches a file via `case.get("classname")` split on ".". `REQUIRED` is the tuple of test module names. Failure rules: any failure, error or skip fails the check; any required file with 0 passes fails; any recorded network attempt fails; a non-zero pytest exit fails. Exit codes are 0 pass, 1 does not hold, 2 cannot be evaluated.
  - Modes are `--xml FILE` (planted pass, which needs no git or venv) and `--copy-xml FILE` (run once at the base to capture the XML).
  - For best-tape set `REQUIRED = ("test_best_tape",)`. `need_git()` can go unless a test needs git. The timing limit should be new; see item 3.
- `no_network.py` is a pytest plugin loaded with `-p no_network`. It uses `sys.addaudithook` on socket.connect/sendto/sendmsg/getaddrinfo/gethostbyname, allows localhost, 127.* and paths, logs to `$V1_NETWORK_LOG`, and raises OSError. It can be copied byte for byte.
- `v1-planted-pass.xml` is a captured JUnit XML (about 330 KB, too large to read whole). It is made once at the base with `--copy-xml` and then edited so that it contains passing `test_best_tape` testcases (the planted pass). A JUnit XML from a base without the new file would fail the check, which is the purpose of the planted pass. The planted pass must carry at least one passing testcase whose classname is `test.test_best_tape`.
- `validation.listing` lists `sha256  filename` for the four files (no_network.py, plan.json, planted xml, v1 script). The spec's front matter has `validationSha256:` (wifi-setup/spec.md:4) and `brief:`/`briefSha256:`. The pin is made by `validate.sh pin <feature>`, per plans/ui-render/PLAN.md:29. I did not read how `validate.sh` is run.
- The spec carries `test-file: test/test_best_tape.py` (as wifi-setup/spec.md:28-31) and `Close limit: expected to exceed; Close cites the validator's run (R5).` (:33). The adapter is in `.mason/validation/adapter` (CODEMAP:167).
- Results land in `plans/<f>/validation/results/<stamp>-dry|run-<id>/`: `report.json`, `report.md`, `checks/<phase>/V1.stdout.txt`, `human/H*.json`. The `dry` run has `forward`, `reverse` and `pass_control` phases. A `run` has `run`.
- plans/sonos-length/validation/ is the same layout with one check (V1 and H1).
- Trap: the new test file must still be a normal pytest module. `no_network.py` reads `V1_NETWORK_LOG` at import, so it fails if the plugin is loaded outside the validator.

## 2. Existing tests touching scoring, tape order, venue

- No existing test covers `compute_score`, `best_tape` scoring, venue, or `GDTape` fields offline. The only matches are:
  - test/test_archivary.py (opt-in, network, `sudo`, uses `tape_dates[...][0]` at :17-190). It will not run in validation.
  - test/test_ui_app.py:400-406, :817-860 (`best_tape(self, date, resort=False)`), :1192-1209 (adapter venue reads `best_calls == [("1977-05-08", False)]`). The venue wrapper in `ui/adapters.py` is tested through these fakes, so changing how venue is read there touches this.
- `clean_track` tests are in test/test_ui_screens.py:339-448. `test_clean_track` (:345-380) has about 29 pinned before/after cases. `:368` pins `("gd1977-05-08.mp3", "gd1977-05-08")` ("date-without-track-token-stays"). Ruling 8 changes this to `Track 7`, so this row must be changed in the same build, or the build fails an existing test.
  - Also affected: `"03.mp3" -> "03"` (:375) and the `.sbd` / `Awww.yeah` rows, which are fine.
  - `test_clean_track__time_bound` (:438) feeds 32 adversarial 50,000-character titles (`ADVERSARIAL_TITLES`, :402-435) and asserts each takes under 1.0 s. New patterns in `showdata` must pass this. This is the best prior art for ReDoS safety. A pattern with nested quantifiers will time out here.
- `test_tape_row__the_table_of_sources` (:454-461) pins `text.SOURCES == {sbd, aud, mtx, matrix, fm}` with `"fm": "FM BROADCAST"`. `test_tape_row` (:464-483) pins 13 rows including `("RECORDING", ...)`. The ruling's kind names are `SOUNDBOARD, MATRIX, AUDIENCE, FM, WEBCAST, RECORDING`. So `FM BROADCAST` becomes `FM`, and these tests need replacing or `tape_row` kept.
- `tape_list` reference: `S08-tape-list` in test/ui_samples.py:159 (`screens.tape_list(TAPES, 2, GD_ACC, playing_index=0)`; `TAPES` at :113). PNG at test/reference/ui/screens/S08-tape-list.png. Its name list is `SCREEN_NAMES` (test_ui_screens.py:488-499). The new `S08b-tape-list-stars` must be added to ui_samples.py and to `SCREEN_NAMES`. `docs/CODEMAP.md:127` says "(64)" PNGs, with 58 screens and 6 strips, and will go stale. The new reference PNGs are made by `tools/render_screens.py --update-references S08b-tape-list-stars`. Note the tool "refuses with raqm off" (UI.md:330).
- Fixtures folder: `test/fixtures/` holds only `make_ui_engine_golden.py` and `ui_engine_golden.npz.xz`. There is no archive.org fixture JSON and no fixtures subfolder. `test/fixtures/best_tape/` (titles.json and the table data) is a new subfolder. Mark any generator the way the golden one does (byte-identical outputs, per MEMORY.md "Make generated fixtures byte-identical").
- **Fake-clock conventions:** `FakeClock` in conftest (`fake_clock` fixture, `advance`). The app has `AppClock` in test/ui_fakes.py. `Setup` and `sonos` take injected clocks. wifi-setup used an injected `wait(event, seconds)` (D-287) so tests run without sleep. The Sonos wait/retry test should reuse the `th_*`/`make_app` rig in test/ui_fakes.py and test_ui_app.py (`make_app(...)` at test_ui_app.py:1314).
- **Timing tests**: there is no 20,000-item test. Existing wall-clock bounds are `time.perf_counter()`: test_ui_screens.py:441-447 (1.0 s per 50,000-char title), test_ui_menus.py:1904-1908 (a loose 0.25 s "never blocks" bound with a comment explaining the slack), and test_ui_app.py:1329. The convention is a loose bound with a comment saying how it was chosen. A hard 2 s limit on a Pi-class box does not apply here, because it runs on the Mac. A 2 s bound could flake under the load seen during validation (load 6 to 14). I suggest also asserting the cost is per tape (about 100 us) or timing the best of 3 runs.

## 3. Suite runtime, pytest command, settings

- Command: `~/.venvs/gizzstream/bin/python -m pytest test/` (docs/ARCHITECTURE.md:205, DEVELOP.md:53). Setup is DEVELOP.md:47, with `segno==1.6.6` and "setuptools<81".
- Config: only tox.ini (`[testenv] deps = pytest, commands = pytest`). There is no pytest.ini, pyproject.toml or setup.cfg, so there are no markers or timeouts. Every test file is collected by default except test_archivary.py (the conftest rule).
- `raqm` must be present or the reference tests fail on purpose, with no skip (UI.md:332-341). The validator treats a skip as a failure, so the validator also needs raqm.
- "Close limit": the line `Close limit: expected to exceed; Close cites the validator's run (R5).` is in spec.md of sonos-length (:48), ui-app (:398), ui-menus (:234), ui-polish (:53), ui-render (:397), ui-screens (:396) and wifi-setup (:33). It is also in each CARD.md, where the card adds "Without a covering run, Close parks before it commits and starts no run." plans/ui-render/AMENDMENTS.md:67 (D-49) explains: no `close.json`, because Close's default limit is 180 s and `close.json` would change it for every feature.
- Limit sizing precedent: wifi-setup used `PYTEST_LIMIT_S = 610 = 3 x the slower run (203 s)` and `timeout_s: 640`. For best-tape, time the base twice and apply the same rule. At 3046 tests plus new ones, 610 is probably still enough, but this is a measurement for whoever pins validation. I did not run anything.

## 4. Docs to update

- **docs/UI.md**
  - There is no credits or acknowledgements section. The closest is "## Fonts and licences" (:343-358), which is a font table with OFL and `timemachine/fonts/licenses/`. The best place for the Relisten credit is a new `## Credits` section after "Fonts and licences", or a short paragraph there. Do not name the credit line "licence" for relisten-web (AGPL).
  - Screens table: `Tapes of a date | tape_list | S08-tape-list` at :253. Add `S08b-tape-list-stars`. States table: `Tapes | Static tape list` at :619. "Text in screens" (:288-296) describes `clean_track` and needs the new rules. "Look at the screens" (:298) and the S-name list sit just before it. Any chip list is in the Playing screen description, which I did not locate. `grep` for `SBD`/`FLAC` in docs/UI.md before editing.
  - UI.md mentions GZ-D-014/015/021-026 only as plain references.
- **docs/CODEMAP.md**: timemachine/ list at :18-25 (`Archivary.py`, `sonos.py`) needs `showdata.py`. test/ list (:104-127) needs `test_best_tape.py`, `fixtures/best_tape/`, new reference PNG count (:127 says 64). Counts in the headers ("test/ (77)", "plans/ (207)") are already stale: plans/ lists only up to ui-app at :153, and wifi-setup, ui-menus, ui-polish and sonos-length are missing from it.
- **docs/ARCHITECTURE.md**: "Archives and tapes" (:125-131) says "`best_tape` takes the first" and says nothing of scoring or id-file fields. Add: the pure `showdata` module, the picking rules, the `fields-v2` marker and background refresh, and `<collection>_ids/` in the "Files on disk" table (:93). "Threads and locks" (:46-77) should mention the id-file refresh if it uses a thread. "Players" (:133-149) says `choose_player` returns the box player "if the room is not found in 10 s"; update it for the wait and 3 tries. "Module dependencies" (:34-44) needs `showdata` as stdlib-only. The Testing section (:203-216) needs no change.
- **README.md** is 20-odd lines (upstream intro, archive.org and `a.best_tape('1979-11-02')` at :21). No tape ordering is described, and nothing needs updating beyond an optional line.
- **agents/IMPLEMENTATION.md**: the change log format is `### YYYY-MM-DD <feature>` newest first (:18 wifi-setup, :22 ui-menus). The text is a paragraph of one to several sentences, then `Report: plans/<f>/REPORT.md` (:25, :30, :35 have it; wifi-setup at :20 has "Details: `plans/wifi-setup/`"). The entry must say what the owner must do (e.g. the one-time id refresh, with no installer re-run). `release: agents/IMPLEMENTATION.md` is in the brief's Work list.
- **agents/MEMORY.md**: entries are `### title [ACTIVE]` with a one-line body and a parenthetical `(feature D-n)`. Add only a short generalised lesson if one arises.
- **Decisions**: there is no DECISIONS file. A build's decisions go in `plans/<feature>/AMENDMENTS.md`, with sections "Decisions made (Phase 2, architect)", "Decisions made (Phase 3 review fix, architect)", "## Amendments" (A1...), "Decisions made (Phase 5, engineers)", "Route-backs", "Accepted residuals", and "Denials" (ruling 12). The line format is `- D-267. <what>. Reason: <why>.` See plans/wifi-setup/AMENDMENTS.md:5-40. Ruling 11 ("Mason friction") has the equivalent "Denials" section in wifi-setup.

## 5. Prior art (web, read only)

- RelistenApi `RelistenApi/Services/Catalog/CatalogSourceRanking.cs`
  (https://github.com/RelistenNet/RelistenApi/blob/master/RelistenApi/Services/Catalog/CatalogSourceRanking.cs), the `ORDER BY`:
  1. `is_soundboard DESC`.
  2. A case-insensitive regex match on taper, transferrer or source for `(charlie miller)|(peter costello)`, matches first.
  3. The last all-digit dot segment of `upstream_identifier` (the etree ID), descending, `NULLS LAST`.
  4. `COALESCE(avg_rating_weighted, 0) DESC`, so an unrated source counts as 0.
  5. `uuid`, as the final tiebreak.
  Relisten-mobile differs: it ranks favourited or downloaded sources first and skips the etree step.
- relisten-web `src/lib/sortSources.ts`
  (https://github.com/RelistenNet/relisten-web/blob/master/src/lib/sortSources.ts): the same four steps in the same order (soundboard, special taper, etree ID, `avg_rating_weighted ?? 0`). It reads a precomputed value.
- **Weighted-rating formula: not found.** `avg_rating_weighted` is only read, never defined, in `CatalogSourceRanking.cs`, `sortSources.ts`, `SourceService.cs` (`ORDER BY s.avg_rating_weighted DESC`, not written by `Save()`) and `ShowService.cs`. DeepWiki's page says only "Rating Calculation - Computes weighted averages for show ratings" and "Calculate weighted ratings" in the import flow, with no formula. The formula is probably in the importer or a database function that I did not find, so I could not confirm it. The brief's `(n*avg + 2*show_avg)/(n+2)` is therefore the owner's design (a Bayesian average, with a prior weight of 2). The brief says "Relisten-style". Docs should say "inspired by" and must not claim it is Relisten's formula, unless someone reads the importer source.
- Licences: RelistenApi is MIT, copyright Alec Gorge 2016-2018 (https://raw.githubusercontent.com/RelistenNet/RelistenApi/master/LICENSE). relisten-web is AGPL-3.0 (https://github.com/relistenNet/relisten-web, README "License: AGPL3"). The credit is for an idea, which licences do not cover, but it should say "idea only, no code copied".
- DeepWiki: https://deepwiki.com/RelistenNet/RelistenApi (the structure lists Importer Framework, Core Data Services, Database Schema pages).

## Traps and open questions

1. test_ui_screens.py:368 and `SOURCES` tests (:454-483) will fail unless updated. The brief does not name them in its "Work" list beyond `test/`, which covers them.
2. `ADVERSARIAL_TITLES` time-bound test (:438) is an existing safeguard that the new regexes must pass.
3. The 20,000-tape 2 s test is the first of its kind. Write it with perf_counter, a loose bound or best-of-3, a comment, and a fixed random seed. `compute_score` caches kind and score parts on the tape, so measure the first (uncached) scoring.
4. The planted pass requires a passing `test_best_tape` testcase in the planted XML. `judge()` matches on `classname` containing the module name. With pytest's default `rootdir`/package layout the classname is `test.test_best_tape` (a dotted split containing `test_best_tape`). I did not check whether test/ has `__init__.py`. wifi-setup's REQUIRED check worked, so the same match works.
5. The D-number series: see the "Brief claims checked" table. The highest wifi-setup D (D-357 or more) was not verified. Read the tail of plans/wifi-setup/AMENDMENTS.md.
6. The `Read` of v1-planted-pass.xml failed on size; I did not inspect it. Build it with `--copy-xml` as the wifi-setup validator describes.
7. Brief says `Close limit` is "expected to exceed". Every earlier build wrote exactly that line, so no new decision is needed.
8. Nothing was run, so test counts and timings come from earlier reports and comments only.

Key paths: /Users/drayensor/dev/gizzstream/test/conftest.py, /Users/drayensor/dev/gizzstream/plans/wifi-setup/validation/ (plan.json, v1-wifi-setup-tests-pass.py, no_network.py, v1-planted-pass.xml), /Users/drayensor/dev/gizzstream/plans/wifi-setup/spec.md, /Users/drayensor/dev/gizzstream/plans/wifi-setup/AMENDMENTS.md, /Users/drayensor/dev/gizzstream/test/test_ui_screens.py, /Users/drayensor/dev/gizzstream/test/ui_samples.py, /Users/drayensor/dev/gizzstream/docs/UI.md, /Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md, /Users/drayensor/dev/gizzstream/docs/CODEMAP.md, /Users/drayensor/dev/gizzstream/agents/IMPLEMENTATION.md.
