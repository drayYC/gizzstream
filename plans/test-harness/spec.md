---
brief: plans/test-harness/BRIEF.md
briefSha256: 3a399d6cc0b0d4273fa47285e7b12abb8159323c722cf63b38de250cf3666aa7
validationSha256: ac17637b244fb1abe3a4fba3184ac1cd19f8655a8f24961ec410c479d656ea6c
feature: test-harness
---
# Spec: test-harness

size: small
build-type: feature
release: test/
release: DEVELOP.md
Ungated: none
test-file: test/test_harness.py

**TLDR.** Tests can run on the Mac because `test/conftest.py` puts fakes in place of the Pi's hardware and player libraries. Ten or so tests prove the fakes work. `DEVELOP.md` says how to run them. No program file changes. The brief's rulings 1-7 apply as written. There is no memo: the brief leaves no behaviour choice open that the build needs answered first.

## Delta
- **Added** `test/conftest.py`: the fakes, the fixtures, the screenshot hook and the collection rule (R1-R7).
- **Added** `test/test_harness.py`: the tests (R1-R10).
- **Modified** `DEVELOP.md`: one new section at the end, existing text unchanged (R11).
- **Removed**: nothing.

## Requirements
Each is tested in `test/test_harness.py` unless it says otherwise.
- **R1 Fakes always win.** `conftest.py` assigns `board`, `digitalio`, `adafruit_rgb_display` (and `.st7735`), `gpiozero` and `mpv` in `sys.modules` when it loads, without trying the real ones first. Test: each of those names in `sys.modules` is the harness's fake.
- **R2 Imports.** `timemachine.controls`, `.GD`, `.config` and `.Archivary` each import under the fakes. One parametrized test, four cases.
- **R3 Screen recording.** The fake `ST7735R` reports the `width`, `height` and `rotation` it was given and keeps a copy of each image passed to `image()`. Test: drawing again after a `show_text` leaves the earlier recorded image unchanged.
- **R4 `screen` fixture.** It passes `controls.screen` a fresh dict holding `upside_down`, `psychedelic_row` and `bgr`, all False. Without the last two keys the code reads `~/.screen_desc`, so the result would depend on the machine. Tests: after `show_text("Time Machine")`, and after `show_staged_date(<a date>)`, the last recorded image is 160x128 and not all black.
- **R5 Screenshots.** With `GIZZ_SCREENSHOTS=<folder>`, the last image each test recorded is saved there as `<test name>.png`, creating the folder if needed; characters unsafe in a file name become `_`. A test that recorded nothing saves nothing. Unset or empty, nothing is written. Tests: the saving function, given a temporary folder, writes a 160x128 PNG; given no folder, it writes nothing.
- **R6 Archive tests are opt-in.** `test_archivary.py` is not collected unless `GIZZ_ARCHIVE_TESTS` is exactly `1`. Test: the rule function ignores the file when the variable is unset or `0`, and not when it is `1`. The test never collects the real file, because importing that file runs `sudo`.
- **R7 No shell commands.** While a harness test runs, `os.system` is replaced by a recorder that returns 0. `GDPlayer()` otherwise runs `sudo service pulseaudio stop` (`GD.py:168-170`), which asks for a password on the Mac and stops live audio on the Pi. Tests in `test_archivary.py` keep the real `os.system`. Test: in R10.
- **R8 Knob fixtures.** Three fake `RotaryEncoder`s with settable `steps`, and a fake archive with sorted ISO `dates`, matching `tape_dates`, and `year_list()`. It holds at least two shows in one month, a later month with a show after a gap, and a year inside the range with none.
- **R9 Skip-empty dates.** Tests on `date_knob_reader.update()`: (a) the day knob one step forward lands on the next show in that month; (b) the month knob one step forward into an empty month lands on the first show of the next month that has one; (c) the year knob into the empty year keeps that year, with month and day unchanged, as `_skip_empty_dates` documents.
- **R10 Player.** `GD.GDPlayer()` constructs on the fake `MPV`; a property it set reads back through `_get_property`; the R7 recorder holds exactly the one pulseaudio stop command. The fake also records `loadfile` entries in `playlist`, and `playlist_clear()` empties it; one test covers both.
- **R11 Docs.** `DEVELOP.md` gains the section "Running the tests on a Mac (gizzstream)": the venv command from ruling 1, the test command, `GIZZ_SCREENSHOTS`, `GIZZ_ARCHIVE_TESTS`, and one line saying the archive tests use the network and run `sudo`. Checked by reading the diff, which shows added lines only.

## Validation
- **V1** (agent-run, no server): `validation/v1-harness-passes.py` runs the brief's command with the XML in a temporary folder named with the run id. It holds only if 6 or more tests ran, at least one from `test_harness.py`, none failed or errored, and none were skipped apart from `test_archivary.py`.
- It clears `GIZZ_*` and `PYTEST_*` variables first, so a local setting cannot change the result.
- Before the build it fails with `V1: no test from test/test_harness.py ran`. Measured: about 2 s before the build and under 5 s on a prototype; the limit is 90 s.
- Planted pass, `from: base-output`: `validation/v1-planted-pass.xml` is the XML of a real 10-test run of a throwaway harness on a copy of cc038d4. One edit: `hostname` is `localhost`, to keep the machine's name out of the repo.
- V1 counts tests; it does not see which requirement each covers. The review of `test_harness.py` against R1-R10 does that.

## Out of scope (each absent from the diff)
Any file under `timemachine/`; `test/test_archivary.py`; an import of `livemusic`; `tox.ini`, `setup.py` or a pytest config file; CI; fakes for `cherrypy`, `pulsectl` or `pexpect`.

## Decisions beyond the brief
- **B1 (owner): archive tests run real `sudo` and `rm`.** With `GIZZ_ARCHIVE_TESTS=1`, the unedited `test_archivary.py` runs `sudo` commands for the Pi's LED when it loads, and deletes cached track files. Recommendation and default: leave it and document it (R11), since it is opt-in. Alternative: stub those commands too, which would change what the tests check.
- **B2 (owner): the validation runner needs a setup file this repo lacks.** Mason's runner refuses a dry run or a run without `.mason/validation/adapter` and `adapter.json`. Neither this build's release list nor the brief covers them. Recommendation and default: add a stub modelled on Mason's own as a separate change before the dry run, outside this build's diff.
