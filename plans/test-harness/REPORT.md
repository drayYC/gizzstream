# Report: test-harness

## Built

gizzstream's logic and screen drawing can now be tested on the Mac, with no Pi attached. No program file changed.

- `test/conftest.py`: fakes for the Pi's hardware and player libraries, the test fixtures, the screenshot option and the archive-test opt-in.
- `test/test_harness.py`: 23 tests for imports, screen drawing, knob date skipping, the player and the harness rules.
- `test/test_harness_hooks.py`: 6 tests that the environment variables and safety rules really take effect.
- `DEVELOP.md`: a new section at the end, "Running the tests on a Mac (gizzstream)".

All 29 tests pass. The review found no blockers or major issues, and a second review of the fixes passed. Nothing was run on a Pi, and the real archive tests were not run.

## Decisions made

The planning decisions, D-1 to D-9, are in `AMENDMENTS.md`. Made during the build:

- D-10: added a third test file, inside the approved `test/` folder. Breaking the harness on purpose showed the first file missed six failures.
- D-11: those tests run pytest in a throwaway folder with a harmless stand-in, so the real archive tests never load.
- D-12: no test covers a missing `psychedelic_row` or `bgr` setting, because the result would depend on a file in the home folder.
- D-13: the fake display keeps width, height and rotation as given, because the program does the swap itself.
- D-14: the fake player's `loadfile` replaces the playlist unless told to append, as mpv does.
- D-15: the screenshot is the last image on the newest display that drew one, because a test may build several.
- D-16: naming `test_archivary.py` on the command line without the opt-in now gives an error. Before this fix it would have run `sudo`.
- D-17: the fake player raises an error on commands it does not know, so a later test cannot pass on a command that did nothing.
- D-18: the fake archive's year list leaves out years with no shows, as the real one does.
- D-19: `DEVELOP.md` also warns that the archive tests delete cached tape metadata.

## Open findings

None need action. Three minor review findings were rejected:

- Importing the program runs `cat /etc/os-release` and `board_version.sh`. Both only read text files.
- The empty-year test would pass even without the date-skipping code. It checks what the spec asks for, and the day and month tests do fail without that code.
- No test names the archive file by its full path. The rule looks only at the file name.

## Brief's list

1. **Which `timemachine` modules import cleanly under the fakes, and which do not and why.** `controls`, `GD`, `config` and `Archivary` do. `utils` fails if imported first, because it and `config` import each other; it works after `config`. `serve_options` needs `cherrypy` and `bluetoothctl` needs `pexpect`, which the venv lacks. `livemusic` was not tried, because importing it starts the program. Other modules were not checked.
2. **The exact commands to run the tests on the Mac and on the Pi.** The same on both, from the repo root; not yet run on a Pi. Create the venv once: `python3.13 -m venv ~/.venvs/gizzstream && ~/.venvs/gizzstream/bin/pip install pytest Pillow tenacity requests psutil "setuptools<81"`. Then: `~/.venvs/gizzstream/bin/python -m pytest test/`.
3. **How to produce screen PNGs, and the path of one example produced during the build.** Put `GIZZ_SCREENSHOTS=<folder>` before the test command. Example, in a temporary folder that may be cleared: `/private/tmp/claude-501/s/264938230609/scratchpad/screens/test_screen_shows_text.png`.
4. **Anything in the code that made faking hard, as input for the Sonos and display-redesign briefs.**
   - `controls.py:27-33` and `GD.py:24` import the hardware and player libraries at load time, so fakes must be in place first.
   - `controls.screen` builds the display, pins and LED itself, changes the settings it is given, and can read `~/.screen_desc`.
   - `GDPlayer` is a subclass of `MPV` and runs `sudo service pulseaudio stop` when created (`GD.py:168-170`). A Sonos player would need a seam here.
   - `controls.py:51-52` creates shared semaphores at load time, and the OS version is cached globally, so state carries between tests.
   - `livemusic.py:1079` onward runs the whole program on import, so nothing in that file can be tested yet.
5. **Wall time of the full test run on the Mac.** 1.7 seconds for 29 tests.
