# Brief: test-harness

size: small
build-type: feature
prompt-token-budget: 15M

## Why

gizzstream runs on a Raspberry Pi 4 (Raspberry Pi OS Trixie, Python 3.13), but Mason
builds run on the owner's Mac. On the Mac the hardware and player libraries
(`board`, `digitalio`, `adafruit_rgb_display`, `gpiozero`, `mpv`) cannot be imported, so
today no test can run there and later builds (Sonos, display redesign) would have no
agent-run checks. This build adds a pytest harness that replaces those libraries with
fakes, so the code's logic and the screen's drawing can be tested on the Mac.
It changes no program behaviour.

## Facts about the repo (read at `main` = cc038d4)

- `timemachine/controls.py:27-33` imports `adafruit_rgb_display.st7735`, `board`,
  `digitalio`, `adafruit_rgb_display.color565`, and `gpiozero` (`LED`, `Button`,
  `RotaryEncoder`) at module level.
- `timemachine/GD.py:24` does `from mpv import MPV`; `GDPlayer(MPV)` at `GD.py:90` calls
  `self._set_property(...)` in `__init__`.
- `controls.screen` (`controls.py:772`) draws into a PIL image `self.image` and sends it
  with `self.disp.image(self.image)` in `refresh` (`controls.py:878`). The display is
  `st7735.ST7735R(...)`, 160x128 after rotation 90. It also creates `LED(config.screen_led_pin)`.
- `controls.date_knob_reader` (`controls.py:208`) reads `.steps` from three
  `RotaryEncoder`s and, with an archive, skips dates without shows
  (`_skip_empty_dates`, `controls.py:236`) using `archive.dates`, `archive.tape_dates`
  and `archive.year_list()`.
- `timemachine/livemusic.py` runs the whole program at module level (`livemusic.py:1079`
  onward: waits for an IP, builds the board, downloads archives). Importing it starts
  the program.
- `test/test_archivary.py` is the only existing test file. Its tests need local
  archives (`Local_BobDylan`, `Local_DeadAndCompany`) or archive.org network access.
- Fonts are loaded with `pkg_resources.resource_filename("timemachine.fonts", ...)`.
- `tox.ini` runs plain `pytest`. There is no pytest config file.
- Unread: whether `pip install -e .` succeeds on macOS. This build does not rely on it.

## Rulings (settled; not memo choices)

1. Test environment: a Python 3.13 venv at `~/.venvs/gizzstream`, created by the owner
   before the build with
   `python3.13 -m venv ~/.venvs/gizzstream && ~/.venvs/gizzstream/bin/pip install pytest Pillow tenacity requests psutil "setuptools<81"`.
   Tests run from the repo root with `~/.venvs/gizzstream/bin/python -m pytest`, with no
   editable install. (GZ-D-003)
2. The fakes are installed in `sys.modules` by `test/conftest.py` before any
   `timemachine` import, always, on the Mac and on the Pi alike. Tests never touch real
   hardware or play audio.
3. The fake display records every image passed to `image()` (a copy), so a test can
   inspect what the 160x128 screen would show.
4. Screenshots: when the environment variable `GIZZ_SCREENSHOTS` names a folder, the
   harness saves each test's final screen image there as a PNG named after the test.
   When it is unset, nothing is written.
5. `test/test_archivary.py` is not run by default (it needs local archives or the
   network). `conftest.py` skips its collection unless `GIZZ_ARCHIVE_TESTS=1`. Its
   tests are not edited.
6. `livemusic.py` is not imported by any test and is not restructured in this build.
7. No file under `timemachine/` changes. No other behaviour changes.

## Work

- `test/conftest.py`: the fakes (`board`, `digitalio`, `adafruit_rgb_display` with
  `st7735.ST7735R` and `color565`, `gpiozero` with `LED`, `Button`, `RotaryEncoder` whose
  `steps` can be set, `mpv.MPV` with `_set_property`/`_get_property` and a recorded
  playlist), the collection skip for `test_archivary.py`, the screenshot hook, and
  fixtures: a `screen` built from `controls.screen`, three fake encoders, and a small fake
  archive object exposing `dates`, `tape_dates` and `year_list()`.
- `test/test_harness.py`: tests that
  - import `timemachine.controls`, `timemachine.GD`, `timemachine.config` and
    `timemachine.Archivary` under the fakes;
  - build `controls.screen`, call `show_text("Time Machine")` and `show_staged_date`, and
    assert the recorded image is 160x128 and is not all black;
  - check `date_knob_reader` skip-empty behaviour against the fake archive: the day knob
    moves to the next show in the month, the month knob forward lands on the first show of
    the next month that has one, and a year with no shows leaves the date as is;
  - construct `GD.GDPlayer()` against the fake `MPV` without error.
- `DEVELOP.md`: a new section "Running the tests on a Mac (gizzstream)" with the venv
  command from ruling 1, the test command, `GIZZ_SCREENSHOTS`, and `GIZZ_ARCHIVE_TESTS`.
  Keep the existing upstream text.

release: test/
release: DEVELOP.md
Ungated: none
test-file: test/test_harness.py

## Validation

One agent-run check: run
`$HOME/.venvs/gizzstream/bin/python -m pytest test/ --junitxml=<path holding MASON_VALIDATION_RUN_ID>`
from the repo root, read the JUnit XML (not terminal text), and pass only if at least
6 tests ran, none failed or errored, and none were skipped other than the
`test_archivary.py` collection. Print each failing test's name and first error line.
Before this build the command fails because `test_harness.py` does not exist, so the check
should carry a planted pass. The run should take well under the Close limit.

No owner-run or human checks.

## Brief's list (answer each in REPORT.md, in this order)

1. Which `timemachine` modules import cleanly under the fakes, and which do not and why.
2. The exact commands to run the tests on the Mac and on the Pi.
3. How to produce screen PNGs, and the path of one example produced during the build.
4. Anything in the code that made faking hard (module-level hardware use, globals,
   threads), as input for the Sonos and display-redesign briefs.
5. Wall time of the full test run on the Mac.
