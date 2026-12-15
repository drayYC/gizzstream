# Decision memo: ui-menus (choices the brief leaves open; its Rulings stand)
1. **Where the shared options helper lives.** Brief gap: ruling 5 puts it in `config.py`, but `tools/ui_switch.py` must run when the package cannot load (a test pins that it imports nothing from `timemachine`).
   - a) One stdlib-only file, `timemachine/ui/optionsfile.py` (inside the releases); `config.py` re-exports it, the app uses it, and `ui_switch.py` loads it by file path.
   - b) The same file at `timemachine/optionsfile.py`, a path outside the `release:` list (a scope change).
   - c) The helper in `config.py`; `ui_switch.py` keeps its own copy (gaining `fsync`), with a test that both write the same bytes.
   - Recommendation: a. One copy, no scope change, and the import test stays as it is.
2. **Transition frames that cannot be built at the ruled moments.** Brief gap: ruling 13 excepts only Closing 0-2, but Landing 0-3 also blend the last live picture, and the text frames (Landing 12-15, Opening 0-3, Closing 9-11) need the track, n/N, room and progress, known at Playing start or later.
   - a) Landing 0-3 become a second live exception. Record and scene frames build at the ruled moments. Text frames build as soon as their facts are known (Landing's when the tape is picked, during Travel; Opening's 3 s before Ambient; Closing's when Ambient opens and again on a track change), and the progress-bar rows are patched at push. A built frame whose facts changed is drawn live, so pixels always equal live.
   - b) The same exceptions, but text frames are never pre-built; only record and scene frames are.
   - Recommendation: a. The text frames are the ones that skip today; with b, Landing stays about where it is.
3. **The Update status screen.** Brief gap: ruling 9 asks for "a notice-style screen with the record spinning"; no such view exists (`notice` has no record).
   - a) The boot layout already used by Restart and S11c: two big title lines, the updater's text as the status line, a sub-line, record spinning. No new drawing.
   - b) A new view: the notice layout plus a small spinning record, with a new reference image.
   - Recommendation: a. It matches Restart and Shut down, the rows next to Update.
4. **Screens where Month opens the menu.** Brief gap: ruling 2 says "any screen except notices and confirms", which takes in boot, loading and Travel, where most rows have nothing to act on and Travel is waiting to land.
   - a) Dial, Playing, Paused, Ambient and the tape list (S08). On boot screens and during Travel, Month does nothing.
   - b) Also during Travel: the menu covers it, and the show lands when the menu closes.
   - Recommendation: a. The brief's tests name the same screens.
5. **An unknown `UI` value** (a typo such as `"Gizz"`). Brief gap: ruling 11 changes only the missing-key fallback.
   - a) Runs classic with a warning, as today.
   - b) Runs gizz, the new default, with a warning.
   - Recommendation: a. Classic is the fallback the brief keeps for the gift box.
## Facts from the brief check
- Ruling 12: jumps never queue (`_flush_skip` waits while busy). The hole is the 3 s check, anchored to an earlier jump's return and blind to a running jump. 1.5 s jumps may pass on today's code, so the tests add a slow-jump case.
- The new UI has no restart or `execv`; `app.py` gains an injectable hook. SoCo returns a whole household at its first answer (no per-room callback), so rooms arrive as their names are read. Sonos has no absolute seek, so the switch restores by jump, play, then a relative seek. The jack's player runs `sudo service pulseaudio stop`.
- Classic "This box": the log cannot name a cause (the missing knob lines are DEBUG). The build ships the `stop()` guard plus INFO logging, and REPORT says the cause is unconfirmed.
- `test_ui_app.py:86-90` also pins the old default. `ARCHITECTURE.md:86` is already stale. Moved lines: Speaker branch `livemusic.py:1071-1080`, `pick_ui` `config.py:89-99`, `STATUS_TEXTS` `updater.py:730-741`, `MenuRun` `test_sonos.py:3124`.
Reply with the numbers you want changed, or 'as recommended'.

Owner answer: as recommended
