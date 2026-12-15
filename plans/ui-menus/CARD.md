1. Changes (ui-menus, Standard, feature): a pure `ui/menus.py` gives the new screen its menus (S10 Menu, Artist, Speaker, Tapes, Random show, Visuals, Info, Update, Restart, Shut down); gizz becomes the default UI; the month notice goes.
- Speaker switches in process on `ui-player` (one jack player, track/position/play state restored, "Couldn't switch" on failure); `find_rooms(on_found)`; skip fix (no adoption while a jump runs or within 4 s; coalesce 0.6 s).
- Every Landing/Opening/Closing frame pre-built except Landing 0-3 and Closing 0-2; `ui_demo` gains wait, skipped and built counts and `--in-order`.
- Classic: no pause at menu open, guarded `stop()` with INFO logging on Speaker/Artist. Docs updated.
- **Sensitive part:** options file written via temp, fsync, rename (Plex login details inside; never logged); `sudo -n reboot`/`poweroff` and `execv` through injected hooks.
2. release: `timemachine/ui/`, `timemachine/config.py`, `timemachine/sonos.py`, `timemachine/updater.py` (unchanged), `timemachine/livemusic.py`, `tools/ui_demo.py`, `tools/ui_switch.py`, `docs/`, `README.md`, `agents/IMPLEMENTATION.md`, `test/`
ungated: none
3. Validation: 1 agent-run check (the whole suite, with 109 required tests in `test/test_ui_menus.py`) and 7 human checks on unit 1, H1 to H7. dry run: run by the session
```
VALIDATION dry-run ui-menus
verdict: CLEAN
run: 20261215T062613Z-dry-7fa9a0 ended 2026-12-15T06:31:30.458Z
pin: 7de456f4dad37b4e85721eafbf4ac327ee23dd9c09f49dfcb245c266be2e6fd2
code: head e9ee9433f254 clean false
counts: AS-EXPECTED 1, HUMAN 7
planted passes: 1 (1 synthetic)
```
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
4. Memo decisions: 1a stdlib `ui/optionsfile.py` shared by config and ui_switch; 2a Landing 0-3 live, text frames built when known; 3a Update uses the boot layout; 4a Month opens the menu on Dial, Playing, Paused, Ambient, tape list; 5a unknown `UI` runs classic.
5. Open: none. Route-backs: B1 after SPEAKER CHANGED (2 s) back to the origin; B2 "Couldn't switch" 4 s or any control, then S16; B3 a final Update status stays until any control.
- B4 Month on a tape list from TAPES goes back to S10; B5 every control dead during the update check; B6 a failed Visuals save is logged only; B7 a room with nothing loaded still switches and saves.
- B8 controls dead while a speaker switch, S11c, Restart or Shut down runs; B9 ALL BANDS saves every installed band, neutral record.
- B10 classic Shutdown/Restart stop the player first (beyond ruling 14's text); B11 an update with no final status after 200 s shows "Update failed".
6. spec sha256: 497c6fd6464f36eb5f648ad6b54d12d5837b89b7ea5df528812e033d8cfa3f3c, 236 lines
tokens: 30015574 prompt tokens so far (planning); budget 120000000 (25%)
7. `approve ui-menus 497c6fd6`
Send these, one message each, waiting for each reply:
1. `approve ui-menus 497c6fd6`
2. `/clear`
3. `build ui-menus`
