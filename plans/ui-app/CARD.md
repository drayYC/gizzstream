1. Changes (ui-app, Standard, feature): `"UI": "gizz"` starts the new controller (`ui/app.py`, `states.py`, `adapters.py`, `settings.py`, `prebuild.py`); classic stays the default; `tools/ui_switch.py gizz|classic` flips the key and restarts the service.
- Players: `jump_to` on both; the Sonos 4 s skip trust window (classic next/prev too), and a network-free Sonos `progress()` for the bar, seek display and `OFFLINE`.
- Renderer: art-only frames of Landing/Opening/Closing pre-built, a frame-rate tier per animation, a cheaper `viz.to_panel`, brightness 0.65. Updater and health hooks, docs.
- **Sensitive part:** `ui_switch.py` rewrites the options file (holds Plex login details; prints only the `UI` value) and runs `sudo -n systemctl restart` inside the existing sudo rule.
2. release: `timemachine/ui/`, `timemachine/main.py`, `timemachine/config.py`, `timemachine/controls.py`, `timemachine/sonos.py`, `timemachine/GD.py`, `timemachine/Archivary.py`, `tools/ui_switch.py`, `tools/ui_demo.py`, `docs/`, `agents/IMPLEMENTATION.md`, `test/`
ungated: none
3. Validation: 1 agent-run check (the whole suite, with 101 required tests in `test/test_ui_app.py`) and 6 human checks on unit 1, H1 to H6. dry run: run by the session
```
VALIDATION dry-run ui-app
verdict: CLEAN
run: 20261215T020339Z-dry-a63b61 ended 2026-12-15T02:08:32.920Z
pin: bfcbf5655608d782782172e8233640911071e114f703267dbd68e772a2210782
code: head b15ca54ee0e4 clean false
counts: AS-EXPECTED 1, HUMAN 6
planted passes: 1 (1 synthetic)
```
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
4. Memo decisions: 1a one build; 2a quiet only while a hold bar fills; 3a Sonos ignores only old-side reports; 4a band overrides wired; 5a Day press moves the Dial only; 6a notice durations; M7 FFwd on the last track does nothing.
5. Open: (a) the edits after review round 2 (M7, D-53 to D-56: `pack_panel` rotation, `OwnedLock`, docstring) had no third review; (b) round-2 minors 9 and 10 stay open (wording only); (c) the 14 behaviours in `card-items.md` (e.g. 60 min sleep mutes the jack, taps sent as one jump 250 ms after the last, commands wait during the 5-hourly archive update).
- Route-back B1: Stop on the Dial while a show plays stops the player and stays on the Dial.
- Route-back B2: no holds on Ambient, Travel, notices or sleep; FFwd/Rew held during Ambient skip once.
- Route-backs B3, B4: controls do nothing before the Dial (S01 to S03); notice texts not in the design (S18, S19, Rolled back) as in spec R10.
- Route-back (ruling 10): only art-only transition frames are pre-built; text and blend frames stay live.
6. spec sha256: a0ef98f500abe217052a5e016dea48096e09978f4d74aaaad6d701a618655762, 400 lines
tokens: 40715370 prompt tokens so far (planning); budget 85000000 (48%)
7. `approve ui-app a0ef98f5`
Send these, one message each, waiting for each reply:
1. `approve ui-app a0ef98f5`
2. `/clear`
3. `build ui-app`
