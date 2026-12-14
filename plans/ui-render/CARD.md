1. Changes (ui-render, Standard, feature): the new UI gets its panel driver (`display.py`), one drawing thread (`render.py`), every animation (`anim.py`) and `tools/ui_demo.py`, which plays a tour on the real panel and prints a block to paste back. The program still shows the classic screen.
- **Sudo rule, the sensitive part:** the installer lets the box's user run exactly five commands without a password: the update's three, power off and restart. Each box needs the installer run once after the release.
- The updater looks for the rule before it changes any file, never waits for a password, and logs why a start failed. The three test gaps from ui-screens are closed. Docs updated.
2. release: `timemachine/ui/` (`display.py`, `render.py`, `anim.py`, `__init__.py`), `timemachine/controls.py`, `timemachine/updater.py`, `timemachine/bin/trixie/install_service.sh`, `tools/ui_demo.py`, `tools/pi_bench.py`, `docs/` (five named files only), `agents/IMPLEMENTATION.md`, `test/`
ungated: none
3. Validation: 1 agent-run check (the whole suite, with 74 required tests) and 5 human checks on the box, H1 to H5. dry run: run by the session
```
VALIDATION dry-run ui-render
verdict: CLEAN
run: 20261214T140631Z-dry-aa4d5d ended 2026-12-14T14:10:19.890Z
pin: d0b68a6cc8666ac34f36752745a964761fd7caa41d0c8ee002a5eb6f9c23815b
code: head 0de2b44f42ed clean false
counts: AS-EXPECTED 1, HUMAN 5
not passing: [HUMAN] H1 The demo tour on the panel: colours, smooth motion, text spacing, a clean start and the backlight fades
not passing: [HUMAN] H2 No visible tearing in the record spin and the ambient scenes
not passing: [HUMAN] H3 Back on stable, the classic screen works as before
not passing: [HUMAN] H4 After the release and one run of the installer, Update code works after a cold start without SSH
not passing: [HUMAN] H5 Restart and Shutdown in the menu work after a cold start without SSH
planted passes: 1 (1 synthetic)
```
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
4. Memo decisions: 1a Shutdown and Restart join the sudo rule; 2a animations speed up again after about 5 s of keeping up.
5. Open: the fixes for the review's findings (no blockers; one of five rejected) had no second review. Approval accepts that, the risks in spec section 8, and these defaults (section 6): B1 if the very first picture cannot be drawn, a `Screen trouble` notice shows; B2 the installer refuses `root` and unusual user names; B3 `docs/CONTEXT.md` is updated too.
6. spec sha256: c430b268b4fd2fb471a4b39d61fa1a556aadad040f01193c0d6c7492b564b857, 399 lines
tokens: 18652206 prompt tokens so far (planning); budget 60000000 (31%)
7. `approve ui-render c430b268`
Send these, one message each, waiting for each reply:
1. `approve ui-render c430b268`
2. `/clear`
3. `build ui-render`
