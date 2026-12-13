1. Changes (ui-engine, Standard, feature):
- New package `timemachine/ui/`: colors, bands, fonts, nine art scenes, record art and panel dithering, matching the design package pixel for pixel. Nothing in the program uses it yet, so the box looks and works as before.
- Four fonts with their two licence texts, and `numpy` as a requirement.
- `tools/pi_bench.py`, which times the art on the Pi and can play every scene on its screen.
- `docs/UI.md`, two small edits to `DEVELOP.md`, and tests that compare the package with stored results from the design code.
- `plans/ui-engine/design/` is committed unedited.
2. release: `timemachine/ui/`, `timemachine/fonts/`, `tools/pi_bench.py`, `docs/UI.md`, `DEVELOP.md`, `setup.py`, `requirements.txt`, `test/`
ungated: none
3. Validation: 1 agent-run check and 2 human checks (H1 and H2, yours, on the Pi after Close and before the merge). dry run: run by the session
```
VALIDATION dry-run ui-engine
verdict: CLEAN
run: 20261213T152047Z-dry-45e12b ended 2026-12-13T15:21:06.033Z
pin: f0decb3486e9d133e43ce934a532889021b96515cae731a458a76bb0d18d8459
code: head 3b872b045013 clean false
counts: AS-EXPECTED 1, HUMAN 2
not passing: [HUMAN] H1 pi_bench finishes on unit 1 and every scene plays on the screen with the right colors
not passing: [HUMAN] H2 Back on main, the box starts and plays a show with the classic screen as before
planted passes: 1 (1 synthetic)
```
4. Memo decisions: none; the brief settles every choice you would notice.
5. Open (approval accepts this default): `DEVELOP.md` gets two edits, not the one line the brief names. The second adds `numpy` to the test setup command, because the new tests need it.
6. spec sha256: 44f5dcccd49929599e1cee89b051dbc43ffa738702e86a44a323f738f0a40ff6, 254 lines
tokens: 10829754 prompt tokens so far (planning); budget 50000000 (22%)
7. `approve ui-engine 44f5dccc`

Send these, one message each, waiting for each reply:
1. `approve ui-engine 44f5dccc`
2. `/clear`
3. `build ui-engine`
