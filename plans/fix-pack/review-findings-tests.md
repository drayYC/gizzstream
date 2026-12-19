# Test review findings (Phase 10), head 657ba0a

Reviewer (read-only): PASS. No blocker, no major. R1, R2, R4-R8, R10 proved; R3 and R9 partly proved (1, 2).
The two fixes made after the code review (startup wait, hold after the window) were read and found correct.

1. Minor, 80. `test_r9_a_hold_past_the_window_...`: `track >= 1` passes one track too far; lags 1 and 2 do not reach
   the rule. [fixed: ends on exactly the sent track; lags 1, 3, 4 and 4.5]
2. Minor, 75. `test_r3_a_date_with_no_venue_...`: checks the input field, not the drawn "Venue unknown". [fixed]
3. Minor, 75. `test_r7_the_design_setup_is_back_...`: tests pytest's own undo. [fixed: runs the real patched case for roses and flash]

## Doubts under the bar (40-70), no change

- After a long hold on a slow room, a poll can show the previous song for about 2 s until the room catches up.
- The listener going back to the old track in the Sonos app within 4 s of a hold is taken for a slow room.
- A room more than 4 s behind (the trust ends 6.2 s after the skip) is followed from its old position again.
- The fake room's position does not run with the clock, so drift between estimate and room is not tested.

## Re-review

Test fixes only (head b3cca82): findings 1-3 settled, nothing weakened.

1. Minor, 70. `test/test_fix_pack.py:1934`: the comment says the 1 s room lands at 3.2 s; it lands at 1.0 s. [rejected: comment only, the test is right; left so the validated code stays unchanged, listed in REPORT.md]
