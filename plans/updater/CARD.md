1. Changes (updater, Standard, feature): new `gizzstream-update` and its service: the box moves to the tip of `stable`, restarts, and goes back by itself if the new version does not start and stay up for 30 s.
- Recovery after a power cut: `gizzstream-update --recover` runs before every program start, and does nothing unless an update was cut off. Update code in the menu and the Stop hold use it and show its progress. Any main-loop error now restarts the program. Docs updated, with the extra stale lines.
2. release: `timemachine/updater.py`, `timemachine/livemusic.py`, `timemachine/config.py`, `timemachine/bin/trixie/`, `setup.py`, `docs/` (five named files only; Mason cannot read a path with a space), `agents/IMPLEMENTATION.md`, `test/`
ungated: none
3. Validation: 1 agent-run check (58 required tests) and 5 human checks (yours, on unit 1, before the merge, in the order H5, H1, H2, H3, H4). dry run: run by the session
```
VALIDATION dry-run updater
verdict: CLEAN
run: 20261213T233355Z-dry-6de560 ended 2026-12-13T23:35:18.294Z
pin: 4e74031ef01629fd96e626fc6d3e659177d70fef8933eba71e5b49b1ec1dfd47
code: head becbbae4156b clean false
counts: AS-EXPECTED 1, HUMAN 5
not passing: [HUMAN] H5 An update that is cut off part way is undone at the next start, and the box says Rolled back once
not passing: [HUMAN] H1 Update code in the menu moves the box to the new version, with status on the screen, and the box comes back ready to play
not passing: [HUMAN] H2 A second Update code says Up to date, and the music resumes
not passing: [HUMAN] H3 A new version that cannot start is undone by the box itself
not passing: [HUMAN] H4 With no network, Update code says No network and changes nothing
planted passes: 1 (1 synthetic)
```
4. Memo decisions: 1 restart on any error; 2 stay up 30 s; 3 undo a cut-off update, as your `--recover` step; 4 show `Rolled back` once; 5 missing branch says `Update failed`; 6 music resumes if nothing restarted.
5. Open: the fixes for 12 review findings, and your failed-download change, came after the one review round, so they had no second independent review. Approval accepts that, these defaults (spec section 8) and these risks (section 10):
- B1: after a cut-off update, the first Update code only goes back; press again to update. B2: recovery stops after three failed tries. B3: final texts stay 5 s. B4: H5 is added; it kills the updater, so you need not pull the power. B6: buttons and knobs are ignored during a Stop hold update. B7: if the updater's own note is unreadable, it records `failed` and changes no files.
- B5, settled by you: a failed download says `Update failed`, with no restart, and the music resumes. The same when the checkout itself fails: its files are put back first. If that takes over 200 s in all, the music waits for Play/Pause. Needs you over Pi Connect: power lost as `updater.py` or the box's commands are being replaced, or leaving git's `HEAD` empty; or a release with a mistake in `updater.py` itself, so try those on your unit first. A good update is undone if start-up takes over 180 s.
6. spec sha256: e93c42fc4faa44e0e4243dd655fccd3aad0cc2e276126efd03e309862db84e4d, 400 lines
tokens: 16656753 prompt tokens so far (planning); budget 50000000 (33%)
7. `approve updater e93c42fc`
Send these, one message each, waiting for each reply:
1. `approve updater e93c42fc`
2. `/clear`
3. `build updater`
