1. Changes (ui-polish, Small, fix):
- Restart: the "BE RIGHT BACK" screen is posted with no crossfade (`knob=True`); `sudo -n reboot` runs only after the renderer reports that screen pushed (new `on_shown` callback) and at least 1 s has passed (D-244..D-246). Shut down and the refusal path unchanged.
- Opening: the renderer and the app already push all 22 frames (`DIAGNOSIS.md`); only `tools/ui_demo.py` read its numbers too early. The demo now reads the Opening after its longest run (D-249).
- Sonos: each track is queued as a `DidlMusicTrack` with its real MIME type (flac/mpeg/ogg from the URL), title, band as artist and creator, album "<date> <venue>" (D-247, D-248).
- Tests: new `test/test_ui_polish.py` (restart 5, refusal 1, sonos 3, opening 3); the fake speaker in `test/test_sonos.py` gains `add_to_queue` (D-250).
2. release: `timemachine/ui/`, `timemachine/sonos.py`, `tools/ui_demo.py`, `docs/UI.md`, `test/`
ungated: none
3. Validation: 1 agent-run check (whole suite, 12 required tests in `test/test_ui_polish.py`) and 3 human checks on unit 1, H1 to H3. dry run: run by the session
```
VALIDATION dry-run ui-polish
verdict: CLEAN
run: 20261215T152823Z-dry-19f2e2 ended 2026-12-15T15:34:38.589Z
pin: 00120be058e1d09b982548a8f1ae8decb8af531a2fe507cb663509bfcd9b0f4b
code: head 63df2f0e6cd6 clean false
counts: AS-EXPECTED 1, HUMAN 3
planted passes: 1 (0 synthetic)
```
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
4. Memo decisions: none (no memo; the brief left no behaviour choice open).
5. Open: none. Route-backs:
- B1 if the panel never reports the Restart screen shown, the box reboots anyway 5 s after confirm, with a WARNING (beyond ruling 1's text in that one case).
- B2 `docs/ARCHITECTURE.md` (Restart reboots "at once") is outside the release list and stays stale in this build; correcting it needs `release: docs/ARCHITECTURE.md`.
6. spec sha256: cb5eca87b60e7d24035d5c3ffff292231f0304f227b99359bb99f86cc03b7a3e, 55 lines
tokens: 9054798 prompt tokens so far (planning); budget 35000000 (26%)
7. `approve ui-polish cb5eca87`
Send these, one message each, waiting for each reply:
1. `approve ui-polish cb5eca87`
2. `/clear`
3. `build ui-polish`
