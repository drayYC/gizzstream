# Code and test review findings: ui-input

Phase 6 (code and docs, verdict PASS) and Phase 10 (tests, changes requested). One round, two reviewers. No blockers.

## Code and docs (Phase 6)

1. MINOR, medium. `controls.py:426`: a blank line inside `setup_buttons` shows as changed in the plain diff. [rejected: an artifact of git's default diff; `git diff --patience --numstat` gives 8 lines changed, all `Button` lines]
2. MINOR, medium. `docs/UI.md`, "What the app gives the model": says the model holds the lock and catches a failing app function. `GpioInput` does both; `InputModel` does neither. [fixed]
3. MINOR, medium. `input.py:4` and `:97`: "R2 to R8" includes R5, which is a rule for the app, not the model. [fixed]

## Tests (Phase 10)

4. MAJOR, medium. `boundaries`: from a start of 1000.0 the "at n" windows (bar, hold, repeat) never fall just short, so the 1 microsecond allowance on them is untested. [fixed]
5. MINOR, medium. `unknown_name_raises` accepts only `KeyError`; the spec allows `KeyError` or `ValueError`. [fixed]
6. MINOR, medium. `sets_22_callbacks_and_nothing_else` does not check that the knobs' other attributes are unchanged. [fixed]
7. MINOR, medium. `the_default_clock_is_the_monotonic_clock` can fail on a busy machine and does not prove which clock is used. [fixed]
8. MINOR, medium. `old_steps_are_forgotten_to_keep_the_list_short` reads a private field. [fixed]
9. MINOR, medium. If the lock is held for good, `gpio_never_blocks` fails but its teardown then hangs in `close()`, so validation cannot give a verdict. It also does not show that the tick thread is in its wait. [fixed]
10. MINOR, medium. `deliberate-breaks.md`: `boundaries`, `model_is_pure`, `unmatched_release` and `docs_input_model` break less than the key covers, or make several breaks together. [fixed]

## Fix round (a third reviewer, the fix diff only, verdict PASS)

11. MINOR, medium. No test covers the line in `InputModel.step` that keeps the step history short; results are the same without it. [open: accepted, as the reviewer recommends; a test would have to read a private field]
12. MINOR, medium. `docs/UI.md`, "Connecting it to the board", does not say that the classic knob `when_rotated` lines must also stay unconnected beside `GpioInput`, or a turn would be handled twice. [open: nothing uses `GpioInput` until the `ui-app` build; passed on in REPORT.md and agents/IMPLEMENTATION.md]
