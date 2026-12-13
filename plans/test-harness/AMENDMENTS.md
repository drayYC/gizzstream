# AMENDMENTS: test-harness

Implementation decisions made by the architect where the brief leaves the detail open. Requirement ids refer to `plans/test-harness/spec.md`. The two questions for the owner are B1 and B2 there, not here.

- D-1 (R7): `os.system` is replaced during harness tests and the calls recorded. Reason: `GDPlayer()` runs `sudo service pulseaudio stop`, and ruling 2 says tests never touch hardware or audio.
- D-2 (R4): the `screen` fixture sets `psychedelic_row` and `bgr` explicitly, in a fresh dict each time. Reason: `controls.screen` changes the dict it is given and otherwise reads `~/.screen_desc`.
- D-3 (R5, R6): the screenshot and collection rules are plain functions that tests call directly. Reason: starting a second pytest with `GIZZ_ARCHIVE_TESTS=1` would import `test_archivary.py`, which runs `sudo`.
- D-4 (R6): the archive tests are ignored at collection, not marked skipped. Reason: ruling 5 says "skips its collection"; this leaves no skip entry in the XML.
- D-5 (R9c): "leaves the date as is" for an empty year means the new year stays, with month and day unchanged. Reason: that is what `_skip_empty_dates` does and documents.
- D-6 (R1): `utils`, `serve_options` and `bluetoothctl` are not in the import tests. Reason: the brief names four modules; importing `utils` first fails on its import loop with `config`, and the other two need packages the venv lacks.
- D-7 (V1): the check is Python using only the standard library, run by the system `python3`. Reason: XML parsing is built in, and the judge does not depend on the venv it is judging.
- D-8 (V1): the XML goes to a temporary folder named with the run id, and pytest runs without its cache or bytecode files. Reason: the check leaves the repo clean.
- D-9 (V1): the check also requires a test from `test_harness.py` and a zero pytest exit code. Reason: six passing tests from elsewhere would not prove this build.

Decided during the build (implementation details; the approved spec is unchanged):

- D-10 (R1, R5, R6, R7): a third test file, `test/test_harness_hooks.py`, is added beyond the spec's delta, inside the approved `test/` release. Reason: breaking the harness on purpose showed that `test_harness.py` did not notice when the collection hook, the screenshot fixture, the archive tests' real `os.system` or the fakes' priority stopped working, and that file is not changed after Phase 5.
- D-11 (refines D-3): those wiring tests start a child pytest in a throwaway folder with a harmless stand-in named `test_archivary.py`. Reason: it checks the environment variables end to end and the real file is never collected, which was D-3's concern.
- D-12 (R4): no test covers leaving `psychedelic_row` or `bgr` out of the `screen` fixture. Reason: the code would then read `~/.screen_desc`, so the result would depend on the machine.
- D-13 (R3): the fake display keeps `width`, `height` and `rotation` as given and the other arguments in `options`. Reason: the real driver does not swap width and height itself.
- D-14 (R10): the fake `loadfile` replaces the playlist unless told `append`; entries are dicts with `filename`. Reason: that is how real mpv behaves.
- D-15 (R5): the screenshot is the last image on the newest display that recorded one. Reason: a test may build more than one display.
- D-16 (R6): a second hook stops `test_archivary.py` being imported when it is named on the command line without the opt-in, and reports a usage error. Reason: pytest skips the collection rule for named files, so `pytest test/test_archivary.py` would have run `sudo`.
- D-17 (R10): the fake player raises on any command but `loadfile`. Reason: a later test cannot then pass on a command that silently did nothing.
- D-18 (R8): the fake archive's `year_list()` leaves out the empty year, as the real one does. Reason: later tests should see the same list the program would.
- D-19 (R11): `DEVELOP.md` also says the archive tests delete cached tape metadata. Reason: `test_archivary.py` does so, and a reader should know before opting in.
