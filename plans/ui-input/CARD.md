1. Changes (ui-input, Standard, feature):
- Classic UI, now: every button gets the 30 ms debounce, and a second press of the same button within 120 ms is dropped. This is the double-skip fix. The Month hold for 78 rpm mode is disconnected. Presses register about 30 ms later; a touch under 30 ms is ignored.
- New module `timemachine/ui/input.py`: the tested input model for the new UI. Nothing uses it until build 5, except its press guard. Also its tests, an "Input model" section in `docs/UI.md`, and doc lines this build makes wrong.
2. release: `timemachine/ui/input.py`, `timemachine/ui/__init__.py`, `timemachine/controls.py`, `timemachine/livemusic.py`, `docs/`, `agents/IMPLEMENTATION.md`, `test/`
ungated: none
3. Validation: 1 agent-run check and 3 human checks (H1 to H3, yours, on the box after Close and before the merge). dry run: run by the session
```
VALIDATION dry-run ui-input
verdict: CLEAN
run: 20261213T193206Z-dry-a3295e ended 2026-12-13T19:32:58.128Z
pin: f77c596b456f89004af50866e675438af0479698f5c95b73f594005767c07dea
code: head e663b6e28700 clean false
counts: AS-EXPECTED 1, HUMAN 3
not passing: [HUMAN] H1 The box starts on the new code, and on the headphone jack ten FFwd presses move ten tracks and five Rewind presses move back five
not passing: [HUMAN] H2 On a Sonos room the counts are the same, and one Play press after a restart starts the show and it keeps playing
not passing: [HUMAN] H3 Holds still seek, every other button and knob works as before, a long Month hold only opens the menu, and the box is back on main
planted passes: 1 (1 synthetic)
```
4. Memo decisions: none. Your brief settles every change you would notice in this build.
5. Open: holding Month for 6 s will open the menu, not "do nothing" as the brief says, because the menu opens at press-down. Approval accepts that and these defaults:
- B1, B2 (paths): `docs/` is released whole because Mason cannot read a path with a space; only your five files may change. Two files outside your list get a small text fix: the `timemachine/ui/__init__.py` docstring, and line 14 plus one log entry in `agents/IMPLEMENTATION.md`.
- B3, B5 (debounce): it also reaches the 78 rpm app, calibration and Wi-Fi setup, which share the button setup. There is no fallback code if the box refuses it, because the library source shows it is accepted; H1 would show a refusal as a box that does not start.
- B4, B6 (new model, unseen until build 5): if the screen changes during a hold, the hold is still sent, marked with the old screen. When a knob jitters forward, back, forward within 60 ms, only the false step back is lost.
6. spec sha256: 3295f34bebf7de19204330278d3a5db19ded27e0510bb0315d152bde04fc7a03, 333 lines
tokens: 14179612 prompt tokens so far (planning); budget 50000000 (28%)
7. `approve ui-input 3295f34b`

Send these, one message each, waiting for each reply:
1. `approve ui-input 3295f34b`
2. `/clear`
3. `build ui-input`
