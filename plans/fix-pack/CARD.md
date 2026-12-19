# Approval card: fix-pack
1. Changes: jack skip sets `playlist-pos` only (no 5 s sleep, no seek; same track seeks 0:00; pause kept) in `PlayerAdapter.jump_to`; the Dial waits for the saved date's facts or 3 s, and redraws on late facts; ALL BANDS combined year footer and `N BANDS` with new pick list S24; wallpaper dots drawn through the wrap loop (roses, flash); Sonos screen titles from the player's own list (load and switch); Sonos hold FFwd acts within 2 s of a skip and logs every non-seek as `sonos fseek: <outcome>`.
2. Release: timemachine/ui/, timemachine/sonos.py, docs/, agents/IMPLEMENTATION.md, test/
   size-ok: plans/fix-pack/validation/v1-planted-pass.xml
   ungated: none
3. Validation: 7 checks: V1 (full suite offline, test_fix_pack.py R1-R10, new references S04g/S04h/S24a, 8 roses/flash parity cases) and human checks H1-H6 on unit 1.
   VALIDATION dry-run fix-pack
   verdict: CLEAN
   run: 20261218T060030Z-dry-8a1e09 ended 2026-12-18T06:11:10.554Z
   pin: ffdbfda51e82cefcc0595a99550a89e4e9779d991228cd2e05a5a5d369c85a69
   code: head 0e3a26788f2e clean false
   counts: AS-EXPECTED 1, HUMAN 6
   planted passes: 1 (0 synthetic)
   dry run: run by the session
   Close limit: expected to exceed; Close cites the validator's run (R5).
   Without a covering run, Close parks before it commits and starts no run.
4. Memo: roses/flash keep exact parity through a test-side dot shim, design untouched (1a). ALL BANDS bars are NEUTRAL[1] (244,244,236), current year AMBER (2a).
5. Open items:
   - R9 "0 while paused": SonosPlayer keeps no pause state (re-review 1); Phase 5 amendment records pause/resume times in the hold state or drops the clause, with a paused-hold test; no release line.
   - R9 unknown slot in the window logs INFO `skipped, position unknown` (re-review 2); track length read once per window (re-review 3); Phase 5 amendment. The MAJOR fixes were re-reviewed.
   - Route-back: S24's title line reads `Bands` (D-635).
   - Route-back: hold steps deferred while the room lags count into the 2 s seek (D-636).
   - Route-back: successful hold seeks log at DEBUG only (D-637).
6. spec sha256: f111ad16c33e6a0f8ce644e5da31fe05cd25332284bf4eb1ef1d26911e6fecc5 (313 lines)
   tokens: 28268740 prompt tokens so far (planning); budget 100000000 (28%)
7. approve fix-pack f111ad16
Send these, one message each, waiting for each reply:
1. approve fix-pack f111ad16
2. /clear
3. build fix-pack
