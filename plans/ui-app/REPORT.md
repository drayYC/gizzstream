# REPORT: ui-app (build 5 of 6)

## Built
- New screen app behind `UI: "gizz"` (classic stays the default): `timemachine/ui/states.py` (pure `Controller`), `app.py` (threads), `adapters.py`, `settings.py` (`~/.gizzstream/ui.json`), `prebuild.py`; `tools/ui_switch.py`; lazy entry in `main.py`, `"UI": "classic"` in `config.py`.
- Sonos 4 s skip trust window and `jump_to` (classic gets it too); `Archivary` progress callback; renderer frame-rate tiers per animation, pre-built panel pushes, brightness default 0.65.
- Tests: `test/test_ui_app.py` 268 tests over all 16 spec keys, `test/ui_fakes.py`; full suite 2426 passed. Docs: `docs/UI.md`, ARCHITECTURE, CONTEXT, CODEMAP, DEPENDENCIES, `docs/Trixie Setup.md` "Trying the new screen".
- Validation: run 20261215T041346Z-run-2c6134, V1 PASS; H1-H6 wait for the owner on unit 1. `test/test_sonos.py` unchanged.

## Decisions made
Full list: `plans/ui-app/AMENDMENTS.md` D-57 to D-126. The ones you would notice:
- D-93: a load still running when its 20 s timer fires, after you turned back to the Dial, is cancelled quietly (no "no audio" notice).
- D-116: an Ambient request equal to the Opening's hand-over is dropped, so the Opening is never skipped.
- D-117/D-118: errors are logged by type and code only; a failed archive update at start is logged and the box carries on; the 60 min idle mute is skipped on Sonos, PulseAudio and muted output.
- D-119, D-122 (your answer), D-125: a save keeps keys it does not know; a broken `ui.json` is kept once as `ui.json.broken`; an unreadable one is never overwritten.
- D-124: a failed load that never reached the player leaves an earlier show playing or paused, as it was.
- D-120: Landing frames are built at Select, Opening 3 s before ambient, Closing when ambient opens.

## Open findings
- D-115: a tape picked from another band's row in Tapes shows the first band's details on Travel until playback starts; playback is right.
- `save_state` writes the saved-state file in place, as classic does; a power cut mid-write loads as an empty state (tested).
- If renaming a broken `ui.json` fails, the save still writes the defaults (logged).
- V1's title in the pinned plan says "101 tests" (the minimum); 268 exist.
- Process: token budget 85M passed (now about 120M, you said continue); two 60-turn cap hits; three engineers used shell edits against the Edit/Write rule; two recursive-delete denials, not retried.

## Brief's list
1. **States.** As spec 2.1, checked against `states.py`: S01 Boot → S02 Loading → S03 Collecting → S04 Dial; Dial → S05 Travel (Select) → S06 Playing (Landing done) ⇄ S07 Paused/Stopped/Ended; S06 → S20 Ambient after 45 s idle, back on any control; Dial → S08 Tapes (Select hold), S09 Random (Play hold), S14 Sleep (Day hold or 60 min idle); S17-S19 notices; S05 → S18 after 20 s with no audio or an error. Hold labels only on S04, S06, S07.
2. **Threads** (all named daemons, as spec 2.2, checked against `app.py`): `ui-app` blocks only on the input and inbox queues, never the archive lock, player, network or a file; `ui-player` runs player calls in order and may block on the player, network and archive lock; `ui-loader` on network, disk and archive lock, then ends; `ui-prebuild` CPU only, cancel checked between frames; `ui-renderer` on SPI.
3. **Date logic.** Reimplemented in `adapters.DateModel`, with parity tests against `controls.date_knob_reader` (D-1): classic keeps its state in the encoders' steps, so moving it would need a write-back shim on every classic path.
4. **Pre-built.** `prebuild.Builder` packs each frame to panel bytes (`display.pack_panel`) on `ui-prebuild`, dropped on show change; pushed with `push_rotated`. Bytes held: Landing 8 frames 327,680 B; Opening 10 409,600 B; Closing 6 245,760 B. Mac draw ms mean/worst, pre-built vs live: Landing 27.8/117.6 vs 37.5/86.5; Opening 17.7/20.4 vs 16.3/22.4; Closing 67.6/191.3 vs 67.6/150.3. Build took 538 ms. Unit 1 numbers come from H5.
5. **Push cost.** The renderer converts every frame (dither to panel, pack 565, `rot90`) before the SPI write; `pi_bench` pushes bytes made ahead. Changed: a cached Bayer table and fewer float64 temporaries (byte-identical): Mac `to_panel` 0.261 → 0.189 ms, convert+pack+rot90 0.315 → 0.248 ms; pre-built frames skip it all (`push_rotated` of ready bytes 0.016 ms). Whether that closes the 15-17 ms vs 10.1 ms gap on unit 1 is H5.
6. **Pi commands** (unit 1):
   - Deploy and switch: `ssh drayensor@timemachine1.local`, then `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/ui-app && ~/tm-env/bin/python tools/ui_switch.py gizz`
   - Demo: `sudo systemctl stop timemachine && ~/tm-env/bin/python tools/ui_demo.py` (add `--live` once to compare), then `sudo systemctl start timemachine`
   - Back to classic and stable: `~/tm-env/bin/python tools/ui_switch.py classic && git checkout --detach origin/stable && sudo systemctl restart timemachine`
