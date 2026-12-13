# AMENDMENTS: ui-input

Details the architect decided where the brief leaves them open. S numbers refer to `spec.md`; Q numbers to `discovery-notes-design.md`. There is no memo: ruling 9 settles every change to the classic UI, and no user reaches the new model before build 5.

- D-1 (S2; Q1, Q2, Q10): "within n ms" includes exactly n, "at n" means n or more, and each comparison allows 1 microsecond. Reason: one rule for all five windows, and floating point must not decide a boundary.
- D-2 (S4; Q3, Q4): `hold_progress` 1.0 comes before `hold`, and `hold_cancel` before `tap`, each pair in one list. Reason: the app can finish or remove the bar before it acts.
- D-3 (S4; Q5): a release at or after 0.7 s with no tick in between gives `hold`, not `tap`. Reason: a late thread must not turn a hold into a different action.
- D-4 (S5; Q6): each `repeat` is timed from the previous one, at most one per tick. Reason: R2 says no faster than every 0.5 s, and a late tick must not send a burst of seeks.
- D-5 (S6; Q13, Q20): the screen token is compared only at release; there is no cancel method. Reason: every event carries the press-down token, so the app can ignore a swallowed press itself.
- D-6 (S7, S11; Q11, Q14): an ignored press gives no event and does not restart the 120 ms, but for R6 the knob still counts as down. Reason: R6 is about the knob being pushed, which is true whether or not the press was accepted.
- D-7 (S8; Q11): an unmatched release gives nothing; a new press replaces one whose release was lost. Reason: a lost edge must not leave a button stuck.
- D-8 (S9; Q9): controls are independent. Reason: it is the simplest rule, and the app can apply a "one bar" rule because events name their control.
- D-9 (S10; Q15): an undo is one `turn` with `direction` plus or minus 1 and a new field `steps` for the total; a total of zero gives no event. Reason: it satisfies both ruling 4 (direction is plus or minus 1) and ruling 7 (one event, opposite total).
- D-10 (S10, S12; Q16, Q17): only steps that were sent are undone, and an undo clears R7's memory. Reason: the app can only reverse what it received.
- D-11 (S7; Q12): the model has no software filter for a release bounce. Reason: waiting to confirm a release would delay every tap; the 30 ms hardware debounce covers it.
- D-12 (S15, S16): one lock for both threads, one long-lived tick thread waiting on a `Condition`. Reason: starting a thread per press can leave two running or none; a condition checked under the lock cannot miss a press.
- D-13 (S16; see D-30): the thread waits 50 ms after each tick and does not catch up. Reason: the model works from elapsed time, so extra ticks add nothing.
- D-14 (S14, S20): the wiring assigns the bound method `PressGuard(...).pressed`. Reason: gpiozero 2.0.1 refuses an object with `__call__`, as a test in the scratchpad showed, and the fakes would not have caught it.
- D-15 (S13): `GpioInput` raises on a board with no knobs. Reason: a half-connected board is harder to notice than an error.
- D-16 (S18): an app callback that raises is logged and replaced by `None`. Reason: a failing `hold_label` still leaves the press its short action, and gpiozero's thread stays clean. If `current_screen` fails at only one end of a press, the tokens differ and there is no `tap`.
- D-17 (S19): `controls.py` writes `bounce_time=0.03` as a number. Reason: the brief gives that form, and `controls.py` needs no new import.
- D-18 (section 2): events from a press also carry its `label`. Reason: the app can tell which action was offered at press-down without asking again.
- D-19 (section 7): H1 gains one read-only command. Reason: it is the cheapest way to answer REPORT item 2 on the box.
- D-20 (S24): `docs/ARCHITECTURE.md:13`, `:97` and `:99`, and more `docs/CODEMAP.md` and `docs/UI.md` lines than the brief names, are corrected. Reason: this build makes them wrong, which is the brief's own test.

Decided while writing the validation plan:

- D-21 (V1): the check fails on any failure or skip anywhere in `test/`, not only in `test_ui_input.py`. Reason: the same rule as the `ui-engine` build, and the repo has no skipped test today.
- D-22 (V1): pytest's own limit is 120 s and the check's `timeout_s` is 150. Reason: two runs at the base commit took 50.7 s and 22.3 s on a busy Mac; 1.5 times the slower is 76 s, and the new thread and child-process tests need room.
- D-23 (H1, H2): the owner counts tracks from the log line `in track event callback playlist-pos, N`, and waits for it after each press. Reason: a number is exact, and the classic handler acts about a second after the press, so fast presses would test something else.
- D-24 (H1, H2): the show needs at least 12 tracks and the count starts at the first. Reason: FFwd on the last track ends the show.
- D-25 (H3): the 6 second Month hold passes when only the menu appears, with no 78 RPM message and no mode change. Reason: the classic menu opens at press-down, before any hold, so the brief's "does nothing" cannot be literally true.
- D-26 (H3): the return to `main` is the last step of H3, done also after a fail. Reason: the owner does the three checks in one sitting; H1 carries its own way back for a box that does not start.
- D-27 (H3): the owner is told not to hold Stop. Reason: that hold starts "Update code", which is out of scope.
- D-28 (H2): after the restart, the show is the one the box restores. Reason: `get_current()` takes the tape from the player, which is empty after a restart, so one Play press loads and plays it.

Decided while settling the round-one review (`review-findings.md`):

- D-29 (S16): only a press and `close()` notify the tick thread's condition. Reason: nothing else can end its open-ended wait, and a release needs no wake-up because the thread checks again before each tick.
- D-30 (S16): the 50 ms wait between ticks ends early only for `close()`. Reason: notifying on presses alone is not enough; a second button pressed during a hold would wake the thread and bring a tick early.
- D-31 (S16): an unexpected error in a tick is logged, that tick's events are lost, and the loop goes on. Reason: a dead tick thread would end every hold until a restart, without a sign.
- D-32 (S3): `hold_label` is called only at an accepted press. `current_screen` is called at an accepted press, at an accepted step, and at a release that can still give a `tap`. Reason: those are the only moments the result is used, and tests that count calls need one answer.
- D-33 (S7, S8, S11): an ignored press while the accepted one is still held changes nothing, and the next release ends the accepted press. Reason: otherwise a held FFwd could repeat for ever.
- D-34 (section 7): a test may check the shortest gap between two ticks (45 ms by the real clock), never the longest or the number. Reason: a busy machine makes ticks late, never early.
- D-35 (H1): the step does not say "check the track count on the screen", as the review proposed. It says how to pick a long show and what to do if it was too short. Reason: the classic screen shows only the titles of this track and the next, not a count.
- D-36 (S24): the new line 14 of `agents/IMPLEMENTATION.md` names `ui-screens`, and it is written at Close. Reason: that is the next build in `docs/CONTEXT.md`, and the change log entry needs the pull request.

Decided during the build (session 2):

- D-37 (S1): names are checked before anything else, and a direction other than 1 or -1 raises `ValueError`. Reason: a refused call must leave no trace.
- D-38 (S3): at a press, `current_screen` is called before `hold_label`. Reason: S3 lists them in that order.
- D-39 (S10): each accepted step drops steps older than 150 ms from the history. Reason: it would grow without limit otherwise.
- D-40 (S4, S5): a `hold` carries the time of the call that produced it, and `repeat` is timed from there. Reason: S5 counts from the `hold`.
- D-41 (S16): the tick thread waits by the real clock, while events use the `clock` given to `GpioInput`. Reason: a test clock that stands still would make the wait endless.
- D-42 (S16): a second `close()` returns at once. Reason: gpiozero warns when `None` is assigned to a handler that is already unset.
- D-43 (S17): `PressGuard` has no lock. Reason: gpiozero calls the callbacks of one button one at a time.
- D-44 (S16): a press notifies the tick thread only if it leaves a control down. Reason: an ignored press needs no wake-up.
- D-45 (S23): the "Input model" section stands before "Fonts and licences" and uses tables. Reason: it reads after the scene material, and artists can scan it.
- D-46 (section 7): extra tests check that `input.py` cites no plan IDs, that the app uses nothing but the guard, and that the model reads no clock and starts no thread. Reason: each is a rule a later edit could break unseen.
- D-47 (section 7): tests of rounding start at 10.0 and 15.9, and assert that the raw difference falls short. Reason: from 1000.0 the "at n" limits do not fall short, so the 1 microsecond was untested.
- D-48 (section 7): the teardown closes each `GpioInput` with a 10 s limit. Reason: a lock held for good must fail a test, not hang the run.
- D-49: no separate Phase 9 dispatch; the fix round completed the tests. Phases 6 and 10 ran side by side, and a third reviewer read the fix round.
- D-50 (S24): the change log entry and file counts were written before the last validation, not at Close. Reason: the validated files are then the committed ones. The pull request number is the expected one and is checked after Close.
