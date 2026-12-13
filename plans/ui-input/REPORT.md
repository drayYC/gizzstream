# Report: ui-input

## Built

- `timemachine/ui/input.py`: the input model, the adapter that connects it to the board, and the press guard. Only the press guard is used today; the rest waits for `ui-app`.
- On the box now: every button has a 30 ms debounce, and a second press of the same button within 120 ms is ignored. Holding Month no longer starts 78 rpm mode. Nothing else in the classic screen changes.
- `test/test_ui_input.py`, a new "Input model" section in `docs/UI.md`, and corrections in four other docs and `agents/IMPLEMENTATION.md`.
- Verdicts: V1 passes (the last full suite run had 937 tests, none skipped). Code, tests and the fix round were each reviewed: no blockers. H1, H2 and H3 are waiting for the owner, on the Pi, before the merge. Until then it is not shown that this cures the double skip.

## Decisions made

D-1 to D-36 were made before approval and are in `AMENDMENTS.md`. Made during the build:
- D-37: names are checked first, and a direction other than 1 or -1 raises `ValueError`, so a refused call leaves no trace.
- D-38: at a press, `current_screen` is called before `hold_label`, the order the spec lists.
- D-39: steps older than 150 ms are dropped from the history, so it cannot grow without limit.
- D-40: a `hold` carries the time of the call that produced it, and `repeat` is timed from there.
- D-41: the tick thread waits by the real clock, so a test clock that stands still cannot make it wait for ever.
- D-42: a second `close()` returns at once, because gpiozero warns about unsetting a handler twice.
- D-43: `PressGuard` has no lock, because gpiozero calls one button's callbacks one at a time.
- D-44: a press wakes the tick thread only if it leaves a control down; an ignored press needs no wake-up.
- D-45: the "Input model" section stands before "Fonts and licences" and uses tables, so artists can scan it.
- D-46: extra tests check for plan IDs in `input.py`, for use of anything but the guard, and for a clock or thread in the model. A later edit could break these unseen.
- D-47: rounding tests start at 10.0 and 15.9, because from 1000.0 the bar, hold and repeat limits never fall just short.
- D-48: tests close each `GpioInput` with a 10 s limit, so a stuck lock fails a test and does not hang the run.
- D-49: no separate test phase; the fix round completed the tests.
- D-50: the change log entry and file counts were written before the last validation, so the validated files are the committed ones.

## Open findings

- Finding 11: no test covers the line that keeps the step history short. Left because results are the same without it, and a test would have to read a private field.
- Finding 12: `docs/UI.md` does not say that the classic knob `when_rotated` lines must stay unconnected beside `GpioInput`, or a turn counts twice. Left because nothing uses `GpioInput` until `ui-app`; that build should add it. Noted in `agents/IMPLEMENTATION.md`.

## Brief's list

1. **Public API of `input.py`.**
   - `InputEvent`: `kind control t screen label progress direction steps undo`. Kinds: `press tap hold repeat hold_progress hold_cancel turn`. `steps` is new: the number of clicks an undo takes back.
   - `InputModel(hold_label, current_screen)`: `.press(control, t)`, `.release(control, t)`, `.step(knob, direction, t)`, `.tick(t)`, each returning a list of events; `.any_down`.
   - `GpioInput(board, hold_label, current_screen, clock=time.monotonic)`: `.events`, a queue; `.close()`.
   - `PressGuard(handler, clock=time.monotonic)`: assign its method `.pressed`, not the guard itself, which gpiozero refuses.
   - Also the timing constants, `BUTTONS`, `KNOBS` and `REPEATING`.
2. **Did lgpio accept `bounce_time`?** Pending until H1. The source of gpiozero 2.0.1 with lgpio 0.2.2 refuses only a negative value. H1 shows it on the box: a refused value would stop the program at start-up. If that happens, remove the argument from `controls.py`; `PressGuard` still works alone, but does not cover a bounce at release.
3. **Timings not met exactly.** Times count from the reported press, about 30 ms after the finger. `hold`, the hold bar and `repeat` come on the first tick after their time, so up to about 50 ms late. The 150 ms before a knob press therefore covers about 120 ms before the finger.
4. **Lines changed.**
   - `controls.py`, eight: 423, 424, 425 and 427 to 431, `bounce_time=0.03` on each `Button`.
   - `livemusic.py`: 38 added (the import); 1245, 1248, 1251, 1254, 1257, 1260, 1261 and 1262 changed (`when_pressed` through `PressGuard`); old line 1264 deleted (the Month hold).
5. **Pi commands.** Log in with `ssh drayensor@timemachine1.local`.
   - Deploy: `cd ~/gizzstream && git fetch && git checkout build/ui-input && sudo systemctl restart timemachine`
   - Return: `cd ~/gizzstream && git checkout main && git pull && sudo systemctl restart timemachine`

**Not met word for word:** "holding Month for 6 s does nothing". The menu still opens when Month goes down, as it always has; only the switch to 78 rpm mode is gone.

**Deliberate breaks:** all 32 test keys, each with the test that failed, are in `deliberate-breaks.md`.
