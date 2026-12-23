## Brief claims checked

| Claim (test/docs area) | Result |
|---|---|
| Decisions end at GZ-D-044 and D-646 | holds (grep found nothing higher; next free are GZ-D-045 and D-647) |
| Suite is over 7,300 tests | holds by record: `ok: 7307 tests passed (1957 from test_artists_fixes.py)` in /Users/drayensor/dev/gizzstream/plans/artists-fixes/validation/results/20261221T220651Z-run-4c1b8f/checks/run/V1.stdout.txt. Not re-run |
| Suite runs past 240 s | holds by record: 307 s and 290 s measured at 07a810b (comment at v1-artists-fixes-tests-pass.py:51-53). Not re-run |
| Pytest over `test/` with the existing harness, read from JUnit XML, with a planted pass | holds as a model: the v1 check of artists-fixes does this |
| `test/test_favorites.py` is the test file | not found (does not exist yet; expected) |
| Main menu pictures are S10a, S10b, S10c; menu has 14 rows | holds: `S10a-menu`, `S10b-menu-scrolled`, `S10c-menu-end` (test/ui_samples.py:185-187, sel 0, 3, 12); rows pinned at test/test_this_day.py:327-331 |
| "All others stay byte-equal" is possible with the current tests | differs: a test also refuses any NEW picture (test/test_artists_fixes.py:288-290), see item 2 |
| Item pages in test fixtures give sizes (brief list item 6) | holds for 8 pages in test/fixtures/artists_fixes/; 6 are usable full shows (item 3). best_tape/ fixtures have no sizes |
| `UPDATE_BRANCH` key in `~/.timemachine_options.txt` (deploy command) | holds: timemachine/config.py:85, timemachine/updater.py:149-153, docs/ARCHITECTURE.md:98,124. The deploy command has the same form as plans/artists-fixes/BRIEF.md:246. `ui.json` is not part of it |
| "No outside network" harness | differs: test/ has no network block of its own. Only the validation plugin (no_network.py) blocks it |

Not checked here: the product-code facts (other discoverers) and "open finding 43 of artists-fixes".

All paths below are under /Users/drayensor/dev/gizzstream.

## 1. Test rigs

**/Users/drayensor/dev/gizzstream/test/conftest.py**
- Board and display fakes: FakeST7735R :23-41, FakeBlockST7735R :60-131, FakePWMLED :134, FakePin/LED/Button/RotaryEncoder :160-187. FakeClock (`.advance`) :43-57.
- FakeMPV :190-219. It accepts only `loadfile` (and `playlist_clear`); other commands raise.
- `install_fakes` at import replaces board, digitalio, adafruit, gpiozero and mpv (:232-248).
- Autouse: screenshots :296-300; `shell_calls` replaces `os.system` :306-322. `fake_clock` :325, `make_panel` :331, `screen` :344, `encoders` :357, FakeTape/FakeArchive/`archive` :362-381.
- test_archivary.py is collected only with GIZZ_ARCHIVE_TESTS=1 (:259-273).
- There is **no global HOME isolation and no network block**.

**/Users/drayensor/dev/gizzstream/test/ui_fakes.py**
- `make_board` :36, FakeClock (ms) :45, `Gpio` (real GpioInput on fakes) :61-126, `HOLDS` without "year" :22.
- AppClock (sleep advances) :129-144, RecordingRenderer :147-183 (unknown calls raise), BlockingPlayer :186-223 (play, pause, stop, next, prev, jump_to; no seek).
- Menu data :228-244. `MenuRig(extra=, today=, **settings)` :247-312 builds a `states.Controller` with no thread; `press/turn/hold/after/dial/go_to/start_show/run/commands`. `extra` passes new constructor seams.
- FakeDiscovery :315, FakeInfoReaders :343, FakeSudo :383, FakeRestart :412.

**App without threads**
- `make_app(renderer, clock, builder, settings, **over)` at test/test_ui_app.py:610-617. It is never started; the test calls `handle`, `tick`, `execute(item)`, puts on `app.inbox` and reads `app.work` (example :650-666).
- R1Archive :1251, R1Player :1270, R1Input :1286, R1Board :1294 (the few real-thread tests). `make_wifi` seam fake at :3692.
- Threaded pieces are run one at a time in test/test_ui_menus.py:168-185 (`ui-player` and `ui-menu` only, with `app._die` replaced).
- test/test_best_tape_app.py: `new_app` :27, WaitLog :31, FakeJack :52, `loaded_app(tmp_path)` :239, `facts_app` :427. It uses `app._net`, `app._stop`, `app._player_loop`, `app._first_player`.

**Archive, tapes, Sonos room**
- `make_tape` fixture, test/test_sonos.py:617-638: a real GDTape whose `meta_path` under tmp_path holds `{"files": ..., "created": 0}`, so nothing goes online. It takes `files`, `lossless_on`, `stream_only`, `own_meta_path`, `identifier`. `set_data` :612-615; `track_files` :605 and `derived` :600 build file entries (sizes are dummy "100"/"1000").
- `Headers` stands in for `fetch_header` :641. `FakeSpeaker` :173, `Speaker` :981, `World(tape, latency)` :1146-1173 (SonosPlayer on a fake speaker and clock, `start_poller=False`), `MenuRun` :3134.
- Jack: `jack_app(tmp_path, player=None)` test/test_this_day.py:1185; `jack_with_real_seek_to` imported from test_ui_app.

**HOME isolation** is per file. The pattern is the autouse fixture at test/test_ui_menus.py:101-110 (`HOME=tmp_path`), with `th_make_app` :113-120 passing `settings_path` and `state_path`. A test_favorites.py without this writes to the developer's real `~/.gizzstream`.

**Network block** exists only under validation: plans/artists-fixes/validation/no_network.py, a `sys.addaudithook` on `socket.connect`, `sendto`, `sendmsg`, `getaddrinfo`, `gethostbyname`.
- Allowed: localhost, `::1`, `""`, `127.*`, unix paths. Everything else is logged and raises OSError.
- `bind` is not audited. It covers the pytest process only, not subprocesses.

**Local HTTP server model**: test/test_wifi_web.py runs the real server on `127.0.0.1` port 0 (:1, :19) and uses `http.client.HTTPConnection(..., timeout=2)` (:56). Its thread check is around :380-392.
- Both the fake archive.org and the box's file server can be tested this way.
- Inference: ruling 10 binds "the address by which the box reaches that room". A test that lets that resolve to a LAN address, or finds it by a UDP `connect` to a non-127 room IP, would be refused. The address lookup needs a seam that a test sets to 127.0.0.1.

## 2. Existing tests that will or may break

**Certain (pictures)**
- test/test_artists_fixes.py:270-290. `reference-sha256.json` pins 73 pictures by sha256 (:284-285), and `found - PINNED <= REDRAWN` (:288-290).
  - Redrawing S10a/b/c fails :284.
  - **Every new favorites picture fails :288.**
  - Both this test and/or test/fixtures/artists_fixes/reference-sha256.json must change. :275-280 pins the counts (73 = 6 anim + 67 screens).
- test/test_ui_screens.py:
  - `SCREEN_NAMES` :504-517 and `len == 70` :545-546.
  - The reference folder must hold exactly those files :550-553.
  - `ui_samples.SCREENS` must equal the names :556-560.
  - **Every name must appear in a function docstring of ui/screens.py** :575-583.
- test/test_fix_pack.py:1828-1833: `len(SCREEN_NAMES) == 70`, plus docstring lists for `screens.dial` and `screens.main_menu`.

**Certain (menu rows)**
- test/test_this_day.py:327-331, hard list of 14 rows. Also check :357-361 (TAPES muted count), :379-392, and the `ROWS` tuple :420.
- test/test_ui_menus.py:
  - `TH_ROWS` :122-123, `NAV_ROWS` :286.
  - `ROWS_TWO` :642-649.
  - Row indices shift after RANDOM SHOW: :409-426, :652-664 (:662 `[6] == VISUALS`), :667-677 (`[5] == TAPES`), :680-698 (`sel["menu"] = 5`).

**Certain if the sample rows gain the 15th row (needed for S10 to show it)**
- test/ui_samples.py:105 `MAIN_ROWS`. test/test_ui_screens.py:1332-1334 asserts counter `"4/14"`.
- `MAIN_ROWS` is also used at test_ui_screens.py:777-786, :896-900, :1763-1764 and test_ui_render.py:2174-2180.
- S10c uses sel 12, so the "menu end" sample may need a new index.

**Likely (Year hold)**
- test/test_ui_app.py:2299-2307 holds Year on a Dial date that has shows and asserts no post and no command. Its name and assertion contradict ruling 2. It would still pass only if the rig's Controller, built without a favorites dependency, gives no Year label.
- The Year press tests (:429-438, :2567) use `rig.press("year")`, which sends a `press`. With a label, real input sends `tap`. I did not verify that the rig and `_dial_year` treat both alike.
- test/ui_fakes.py:22 `HOLDS` omits "year", so real-GPIO tests on that rig do not cover a Year hold.
- :2237 and :2331 assert no labels when asleep or in ambient. These should stay true.

**Signature and level tests**
- `menus.main_rows(...)` is called by keyword at test_this_day.py:295-298, and :363-372 asserts required keywords. A new favorites argument with no default breaks these.
- :374-376 only checks membership of `menus.LEVELS`.
- test_ui_menus.py:462-479 parametrizes the 30 s idle close over menu, artist, speaker, confirm, and :500-509 the no-hold check over select, play_pause, ffwd, rewind, day. A `favorites` level is not covered automatically.

**Imports (`import_bound`)**
- test/test_ui_app.py:3570-3686. In `timemachine/ui/`, module-level imports may only be stdlib, numpy, PIL and `timemachine.ui.*`. `app.py` and `adapters.py` are exempt; `text.py` may import `showdata`.
  - If the store lives at `timemachine/favorites.py`, `states.py` and `menus.py` cannot import it at module level. `app.py` can.
  - The same applies to a `requests` or `Archivary` import in a new `ui/` module: the file is not in `WIRING_FILES`.
- test_ui_menus.py:21-80 has the same bound for menus.py and optionsfile.py. `__init__.py` must stay one docstring (:3679).
- test/test_ui_input.py:1042-1048: `ui/input.py` may cite only GZ-D-017 and GZ-D-018 and no plan or requirement references. This matters only if input.py changes.

**Threads**
- test/test_ui_render.py:3446 asserts no thread named `ui-*` is left alive; see also :989-1007, :1869, :3565. test_ui_input.py:134-141, :1016 count threads. A copier or server thread named `ui-...` that is not stopped would trip these.

**Files under ~/.gizzstream**
- test/test_art_packs.py:1103 asserts `.gizzstream` does not exist in its empty HOME. A store that creates the folder on import or start could break it.
- Also test_viz_scenes.py:1605 and test_updater.py:225, :1996.

**Docs tests**
- docs/UI.md must hold **exactly one** python block: test_ui_engine.py:1713-1785 (:1721), test_ui_input.py:1726. The Favorites section must add none.
- test_artists.py:1891-1925 and test_artists_fixes.py:1556-1584 check docs content (names, markers, no `19 px`).
- test_wifi_packaging.py:61-80 checks strings in ARCHITECTURE.md and UI.md.

## 3. Item-page fixtures and show sizes

All in /Users/drayensor/dev/gizzstream/test/fixtures/artists_fixes/. Files have `"files":[{name, source, format, size (bytes, string)}]`. All 8 have sizes (745 size entries). best_tape/ JSONs have none.

The jack takes Ogg before MP3 when lossless is off (order `["Ogg Vorbis","VBR MP3","MP3"]`, timemachine/Archivary.py:2670, sort :2697). "Jack size" below is Ogg if present, else MP3. Sums are mine, from the size line after each `.mp3`/`.ogg` name.

| Fixture (meta-...) | Tracks | MP3 bytes | Ogg bytes | Jack size |
|---|---|---|---|---|
| gd1977-05-08.sbd.cantor... | 25 | 281,544,192 | 133,495,746 | 133.5 MB |
| 2017-10-29-ParkTheatre... | 24 | 293,178,539 | 108,686,671 | 108.7 MB |
| Live_at_The_Bell_House... (short set) | 11 | 69,780,460 | 22,279,776 | 22.3 MB |
| kglw2024-09-01.SBD | 28 | 275,288,284 | none | 275.3 MB |
| kglw2025-08-01.Soundboard | 18 | 194,623,215 | none | 194.6 MB |
| wsp2014-10-05...mp3v0 | 22 | 304,454,494 | none | 304.5 MB |
| gd1977-05-08.sbd.cube... (Set 1 only, excluded) | 10 | 85,976,064 | 40,751,480 | partial |
| gd84-10-18... (excluded) | - | none | none | only `.shn` files (labeled format "64Kbps MP3") and PNGs |

Arithmetic:
- Six-show sum is 133,495,746 + 108,686,671 + 22,279,776 + 275,288,284 + 194,623,215 + 304,454,494 = 1,038,828,186.
- Mean 173.1 MB; median (133.5 + 194.6) / 2 = 164.1 MB.
- **20 GB (20e9) / 173.1 MB = about 115 shows** (20 GiB gives about 124).
- Without the short Bell House set, mean is 203.3 MB, about 98 shows.
- At the largest (304.5 MB), 65 shows.

Caveats: the sample is small. Three of the six are MP3-only, which roughly doubles the size against Ogg. The gd84 page shows that a `format` label can disagree with the file extension.

plans/artists-fixes/live/ holds 12 more item pages with sizes. They are not test fixtures and I did not sum them.

## 4. The last build's pinned validation plan

/Users/drayensor/dev/gizzstream/plans/artists-fixes/validation/
- **Files**: `plan.json`, `validation.listing` (sha256 and file name for: count_collected.py, no_network.py, plan.json, v1 script, v1-base-cases.json, v1-planted-additions.json, v2 script, v2-planted-pass.json).
- **plan.json**: `{"contract":"mason-validation/1","feature":"artists-fixes","checks":[...]}`.
  - Script checks V1, V2: `id`, `title`, `kind:"script"`, `run` argv, `target_free:true`, `before {expect:fail, signature}`, `after {expect:pass}`, `pass_control {run argv, from:"base-output"}`, `timeout_s` (1020 and 30).
  - Human checks H1-H5: `kind:"human"`, `human {look_at, pass_when}`. Needs are written inside `look_at`; H1's also carries the deploy command and the record phrase.
- **V1** (v1-artists-fixes-tests-pass.py):
  - Runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network -p count_collected --junitxml`, with temp HOME and TMPDIR and a reduced environment.
  - `PYTEST_LIMIT_S=960` (:54), `BASE_TESTS=5313` (:56), `REQUIRED="test_artists_fixes"`, tests named `test_r<n>_` per requirement plus named older tests.
  - Fails on any failed, errored or skipped test, a short run (fewer rows than `max(BASE_TESTS, collected)`), a network attempt, or non-zero pytest exit. Exit 0 holds, 1 does not, 2 cannot be judged.
  - `--keep-cases FILE` was captured once at base. **Planted pass** is `--cases FILE --add FILE`: base results plus planted additions, with no git or venv.
- **V2** (v2-only-allowed-pictures-change.py): compares git blob ids of everything under test/reference and the out-of-scope paths with BASE. `REDRAWN` and `ADDED` are tuples (:32-34). Its planted pass is v2-planted-pass.json, mapping path to blob sha.
- **Human results**: `results/<run>/human/Hn.json` with `checkId, verdict, recordedAt, validationSha256, entrySha256, runCode, recordCode, route:"phrase", prompt:"record artists-fixes H1 pass"`. The last run was PASS and took about 6.4 min.
- **What differs for favorites**
  - The required module is `test_favorites`. The brief asks only "it ran and nothing failed"; it names no per-requirement tests.
  - The base count is now about 7307 (inference: taken from the last build's run), so `BASE_TESTS` and probably the time limits need new values.
  - A V2-style picture check, if wanted, allows S10a/b/c to change plus named new files. The brief's Validation section does not itself ask for a second check.
  - The H table gives five needs columns.
  - H2 and H3 add `/etc/hosts` block and unblock commands.

## 5. Docs that go stale

**/Users/drayensor/dev/gizzstream/docs/UI.md**
- :25-65 Layout, module table (new ui modules, if any).
- :361-366 hold policy and labels in "Input model".
- :392-488 screens table and pictures.
- :836-841 holds. "Stop, Year and Month holds do nothing (GZ-D-014)" becomes false for Year.
- :903-918 Threads table.
- :1001-1013 menu state table. The :1003 row list has 14 rows and needs a `favorites` level.
- :1015-1019 the idle-close list and "Holds do nothing".
- :1023-1026 Rows. :1063 "11 to 14 rows" is history.
- New "Favorites" section per ruling 14.
- :956-983 Settings changes only if a ui.json key is added.

**docs/ARCHITECTURE.md**
- :50-70 Threads table and :73 daemons (copier and file server).
- :94-118 Files on disk (`~/.gizzstream/favorites/`).
- :137-149 Archives and tapes (title fix).
- :151-175 Players. :175 "Sonos gets FLAC ... else MP3" needs the box-served fallback.
- :220-230 Menus (:228 confirm behavior).
- :242-258 Testing (add test_favorites).

**docs/CODEMAP.md**
- Counts at :6 (818), :18 (112), :40 ui/ (20), :113 test/ (129), :142 `reference/ui/ (76)` with 70 screens, :170 plans.
- Test file list :115-141 and the module lists under timemachine/.

**docs/CONTEXT.md**
- :27-41 Domain terms (no "Favorite").
- :47 menu row list; :43-54 Live now.
- :58-61 Not live: :61 lists "favourites" (British spelling).

**agents/IMPLEMENTATION.md**
- Change log at :16, newest first. Each entry is `### YYYY-MM-DD <feature>` and one paragraph ending "Details: `plans/<feature>/` (decisions D-... to D-...)." plus "The owner's checks on a real box are still to do." (entries :18, :22).
- :3-4 state the style (one or two lines, then a pointer). Baseline :6, next planned build :14.

**Decision numbers**: highest are GZ-D-044 and D-646.

## Risks and open questions

**Verified**
1. The picture pin (test_artists_fixes.py:284-290) conflicts with adding reference pictures, so that older test or its fixture must be edited. The build's `release: test/` covers it. A validation check that requires older tests untouched would conflict.
2. There is no network block or HOME isolation in the harness. test_favorites.py has to set its own, or it can reach the real network and `~/.gizzstream` when run outside validation.
3. Ruling 13's "All others stay byte-equal" is enforced only for existing pictures by the pin. The pictures' names must also be added to `SCREEN_NAMES`, `ui_samples.SCREENS` and screens.py docstrings.
4. The cube fixture holds Set 1 only, and gd84 has no lossy files. Neither fits a size estimate or a full-show copy test unchanged.

**Inferred, not run**
5. The exact break list in item 2 comes from reading the tests. I ran nothing, and there may be more index-based assertions in the menu tests.
6. The server's address choice needs an injectable seam to be testable on 127.0.0.1 under no_network.
7. Stopped appears to be drawn under the paused state: docs/UI.md:840 lists labels on "Paused or Stopped" while the brief says "Paused". The product discoverer should confirm.

**Open for the orchestrator**
8. Should validation also pin the pictures (as V2 did), given that only S10a/b/c may change?
9. Brief list item 6: should the estimate state Ogg-preferred "jack size" (used here) or worst-case MP3?
