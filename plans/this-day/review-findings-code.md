# Review findings: this-day (Phase 6, code)

Verdict: PASS (no blocker; 1 major test gap, 7 minor). Static review of `git diff main` (PNGs viewed); suite not run by the reviewer (T6: 3510 passed).

1. MAJOR, high. `test/test_this_day.py` `TestStopAndSwitchesGiveUp`: give-up before band switch, Restart, Shut down, Wi-Fi setup and Update untested; the speaker-switch test does not assert `switch` carries `"ended"`. Fix: one parametrised test over those rows, asserting `cancel_play`, `stop` when in flight, then the row's commands; add the `"ended"` assertion. (Phase 9) [fixed: Phase 9 tests]
2. MINOR, medium. `test/test_this_day.py` `TestThisDayLevel`: no Play/Pause, FFwd, Rewind test in THIS DAY (R3). Fix: one parametrised test. (Phase 9) [fixed: Phase 9 tests]
3. MINOR, medium. `timemachine/ui/app.py` `loaded` branch: `saved.volume` may be NaN/Infinity from a hand-edited file; `round()` raises inside `_receive` and kills ui-app. Fix: pass `saved.jack_volume` (already rejects non-finite). [fixed: app.py passes saved.jack_volume; NaN/Infinity test added]
4. MINOR, high. Docs made false by the build: `docs/UI.md:781` (one row per detent), `:783-784` (idle list), `:786` (no player command); `docs/ARCHITECTURE.md:192-193` same three; `docs/Trixie Setup.md:439` lists the 10-row menu. Fix: qualify each in one clause; add the three rows to the Trixie list. [fixed]
5. MINOR, high. `agents/IMPLEMENTATION.md:~21` cites D-442 to D-500; AMENDMENTS runs to D-505. [fixed]
6. MINOR, medium. S22a/b: the year prefix truncates the band name ("1977 GRATEFUL DE..."), venue cut too. Correct to spec (`"<year> <name>"`, no new font). Take to the owner's H-checks; no code change. [rejected: correct to spec; owner H-check]
7. MINOR, medium. `menus.py:549` (MAIN) and `settings.py:681` (`checks`) lines are 150+ characters, inconsistent with D-500. Fix: wrap. [fixed]
8. MINOR, low-medium. `app._do_volume` shares the ui-menu FIFO with slow work (discovery, Info, Update); turns wait behind a search. By design (spec/brief chose ui-menu). Fix: a one-line note in the ARCHITECTURE ui-menu row, or accept. [fixed: ARCHITECTURE ui-menu note]

Checked, no finding: give-up callers and NO_AUDIO path; late `playing` dropped; same-key Travel; `_tour_pick` gates; `_dial_home` chain; `on_playing` quiet handling; `_today_count`; volume close paths; app threading and coalescing; never a Sonos set; `_write_state`/`save_state` bytes; `save_volume` read/write rules; no deadlock; menus/screens/settings/references; R17 docs items; comment standard; scope within the brief's limits.
