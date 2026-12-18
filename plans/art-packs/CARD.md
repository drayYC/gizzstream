# Approval card: art-packs
1. Changes: new `ui/overlay.py` (stencil + parade on the 80 s clock, fade tables warmed on ui-prebuild, never on the render thread); `screens`/`anim` draw it only in Ambient, never under the caption; `art` key in `ui.json` (default true, never written unless yours has it); new `tools/art_pack.py` (`add`, `check`, `sheet`, `push`; restart via `sudo -n systemctl restart --no-block timemachine.service`); `pi_bench.py` gains first-frame, overlay, ambient-picture and `art packs` lines; docs.
2. Release: timemachine/ui/, tools/art_pack.py, tools/pi_bench.py, docs/, README.md, agents/IMPLEMENTATION.md, test/
   ungated: none
3. Validation: 5 checks: V1 (full suite, test_art_packs.py required, fake failing ssh/rsync) and human checks H1-H4 on unit 1 and the Mac.
   VALIDATION dry-run art-packs
   verdict: CLEAN
   run: 20261218T000922Z-dry-628392 ended 2026-12-18T00:17:47.658Z
   pin: fcf58cee84de08e95527c63e4332eaea0abe8f161189267f7d5a68ebec0e9947
   code: head 49497354a109 clean false
   counts: AS-EXPECTED 1, HUMAN 4
   planted passes: 1 (1 synthetic)
   dry run: run by the session
   Close limit: expected to exceed; Close cites the validator's run (R5).
   Without a covering run, Close parks before it commits and starts no run.
4. Memo: push restarts with `sudo -n systemctl restart --no-block timemachine.service` (1a). Sheet reads `<root>` then the built-in art, never ~/.gizzstream/art.
5. Open items:
   - The R8/R16 measured-number lines may not reach V1's echo (re-review 1-2); fixed in Phase 5 by the tests printing on their own line, as an amendment with no release line and no re-pin.
   - Spec wording: `for_scene` returns `(overlay, pending)`; the R2 after-clear test asserts a new Art for a new Pack (re-review 3-4); amendment in Phase 5.
   - The planted pass is synthetic and V1 was not timed before the pin (timeout 1560 s, from viz-scenes); the MAJOR fixes were re-reviewed.
   - Route-back: a root that is itself one pack is not read by check/sheet/push (no-band-folder line, exit 1).
   - Route-back: on the Mac the `art packs` line shows peak-memory growth; on the Pi, VmRSS growth.
   - Route-back: `first-frame ms` covers all 28 scenes.
6. spec sha256: e0b58d8b80970e393519a60ac008f28d765134892432a197e449c2dbc61ed6f0 (400 lines)
   tokens: 22470839 prompt tokens so far (planning); budget 100000000 (22%)
7. approve art-packs e0b58d8b
Send these, one message each, waiting for each reply:
1. approve art-packs e0b58d8b
2. /clear
3. build art-packs
