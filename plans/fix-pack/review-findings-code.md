# Code review findings (Phase 6), checkpoint 41bac8c

Reviewer (read-only): no finding at 70 confidence or more. R1-R9 and R11 met by reading; R10 and R12 need a run.
Not read by the reviewer: the bodies of test_fix_pack.py, the PNGs, scenes.py beyond the diff.

## Found by the orchestrator while checking the reviewer's residual risks

1. **Major, reproduced. The startup hold can strand the box on Loading.** R2. `Controller.on_loaded` holds in any
   state. With "Joined ..." on screen (state `setup`, boot setup) and the archive loaded within `JOINED_SECONDS`,
   `_step_setup` then calls `_start_loading`, which drops the hold; the archive is already loaded, so nothing opens
   the Dial. Scratch probe, same sequence: main opens the Dial at once; 41bac8c is still `loading` 60 s later, facts
   read or not. Fix: hold only in `loading` or `collecting`, as R2 says. Status: fixed; four tests failed before and pass after; the probe opens the Dial.

## Below the bar, not changed

- Rewind held to below 0:00 and then FFwd inside the same 4 s after a skip: the first steps stay at 0:00.
- H1 must confirm that the real player keeps its pause when `playlist-pos` is set.
