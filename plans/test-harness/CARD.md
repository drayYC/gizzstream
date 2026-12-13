# Approval card: test-harness (Small, feature)

1. Changes
- Add `test/conftest.py`: fakes for the Pi's hardware and player libraries, fixtures, screenshot hook, archive-test opt-in.
- Add `test/test_harness.py`: about ten tests for imports, screen drawing, knob date skipping, and the player.
- Add one section to `DEVELOP.md`: "Running the tests on a Mac (gizzstream)". No file under `timemachine/` changes.
2. release: `test/`, `DEVELOP.md`
ungated: none
3. Validation: 1 check, agent-run; no human check. dry run: run by the session
```
VALIDATION dry-run test-harness
verdict: CLEAN
run: 20261213T050503Z-dry-a64054 ended 2026-12-13T05:05:12.664Z
pin: ac17637b244fb1abe3a4fba3184ac1cd19f8655a8f24961ec410c479d656ea6c
code: head 7648eef91cc1 clean false
counts: AS-EXPECTED 1
not passing: none
planted passes: 1 (0 synthetic)
```
4. Memo decisions: none (no memo). The architect's nine detail decisions are in `AMENDMENTS.md`.
5. Open: B1, with `GIZZ_ARCHIVE_TESTS=1` the old archive tests run real `sudo` and delete cached tracks; default: leave unchanged, and document the `sudo` and network use. B2 (adapter) is done: 7648eef.
6. spec sha256: 1dd22239815e8c07566ce93e5b003a8fac1873356d78366c63a45e8a661c364c, 50 lines
tokens: 3324445 prompt tokens so far (planning); budget 15000000 (22%)
7. `approve test-harness 1dd22239`

Send these, one message each, waiting for each reply:
1. `approve test-harness 1dd22239`
2. `/clear`
3. `build test-harness`
