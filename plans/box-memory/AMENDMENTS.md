# Amendments: box-memory

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and, for a new path, its `release:` line for the owner to approve. None below adds a path.

1. **Delta, `_arriving` and play numbers.** The play counter is `_cancelled` itself: one number for "cancelled" and "replaced", and the older tests that read it still hold. A report with number 0 is accepted, as older tests post reports by hand.
2. **D2, wider.** Choosing the show that is already loading, and the retry of the No Wi-Fi notice, replace the first try too: the same rule as a retry.
3. **D6, narrower in practice.** Past 60 s a load on the Dial is given up at the first step (D4), so a date knob on the message gives the show up at once. Late sound reaches the Dial only when its report was already waiting as the knob turned. `docs/UI.md` says so and a test holds it.
4. **Delta, `_do_switch`.** "switched" passes no `saved` while the screen has another show than the player: else the earlier show would get the new one's "saved" badge.
5. **R11, Stop and Pause.** After a speaker change, a Stop, Pause or seek no longer shows a show that is still silent as playing (finding code-1.2). Without a speaker change it is as before this build: the older test `test_a_failing_command_after_a_late_load_still_counts_once` holds that, and the brief's fork table keeps it.
6. **Modified docs.** `docs/ARCHITECTURE.md` said that `main.py` cannot be imported in a test. The new test imports it in a child process, so the sentence was corrected.
