# Review findings: ui-input

## Phase 3, round one (spec blob 8c886fddaa05d5a63d90d6e9885f82c623f501b5)


VERDICT: PASS (no blockers). The spec has its `release:` lines. The validation files do nothing unsafe. There is one MAJOR wording fix, which needs a re-pin, and several MINOR items. I ran no code; this is static inspection only.

1. MAJOR, high. spec.md:270 (also the brief's H3 bullet at BRIEF.md:179). Both say "holding Month for 6 s does nothing", but spec.md:270 also says "A quick press of Month still opens the menu". That contradicts the Month wording in plan.json H3 and AMENDMENTS D-25, which are correct. The approval card shows this section, so the owner would approve text that is false. Fix: reword spec.md:270 to "holding Month for 6 s: the menu opens at press-down as it always has; no 78 RPM message, no mode change, no restart". Then re-pin validationSha256 (PLAN T0). Say in REPORT that the brief's literal wording could not be met and why. [fixed]

   Task 8, answered. Confirmed, and the shortcut is weaker than the brief assumes.
   - `month_button` (livemusic.py:504) sets `MENU_ACTIVE = True` at press-down.
   - `m_button` has the default gpiozero hold_time of 1 s, so `month_button_longpress` fires about 1 s after press-down.
   - `button_handler.inner` (livemusic.py:113-116) returns early while `MENU_ACTIVE` is true. So the Month hold is already ignored in normal use. It can only fire if `free_event` is held by another handler at press-down (for example a blocking `player.play()`). Then `month_button`'s thread is still waiting and `MENU_ACTIVE` is still False at 1 s.
   - So H3 step 8 passes on the old code too. Only `test_month_hold_removed` proves the removal.
   - The doc rewrites (CONTEXT.md:18 and ARCHITECTURE.md:123) are accurate. "Can no longer start from a button" is true, and the old "can still start" was nearly never true.

2. MINOR, medium. spec.md:139 and 156 (S12, last table row) against BRIEF.md ruling 8. The brief says a reverse step within 60 ms of "the previous step" is dropped. The spec measures from the last accepted step. So the jitter `+0, -40, +50` gives two forward turns, where the brief's literal wording would drop the final `+`. Both readings satisfy the brief's validation bullet, and the spec choice is sensible. But it is a behaviour-level choice that is not in section 9. Fix: add it as B6 on the approval card. [fixed]

3. MINOR, medium. spec.md:167-172 (S16). Two gaps. [fixed: only a press and close() notify; a press also may not shorten the 50 ms wait, or a second button would bring a tick early; tick errors are logged and the loop goes on]
   - It never says that a press must notify the Condition. The `tick_thread_*` tests cannot catch a missing notify, because they would hang or flake. Add "a press, and thread creation, notify the condition".
   - It says nothing about an exception inside the tick loop. An uncaught error from the model would kill the thread silently, and holds and repeats would stop for good. Add "the tick loop logs with `logger.exception` and keeps going".
   - Related: `Condition.wait(0.05)` returns early on any notify. If callbacks call `notify_all` on every event, ticks and duplicate `hold_progress` events come faster than 20 Hz. Either notify only on press and close, or accept this and say so.

4. MINOR, medium. spec.md:263 and section 7 test keys. The `current_screen` call counts are not defined. [fixed: S3 lists every call; the test rule is in section 7]
   - S3 says each callback is called once at press-down. S6 also calls `current_screen()` at release, and S2/S18 imply a call per `turn`.
   - `policy_read_at_press_down` and `app_callback_raises` count calls, so two correct implementations can disagree. State when `current_screen` is called: press-down, release, and each accepted step. Say whether an ignored step makes a call.
   - `gpio_posts` and `tick_thread_restarts` use a fake clock that stays still. Once it is at 0.25 s or later, every real tick emits another identical `hold_progress`. Add to the test rules: "tests filter events by kind, or keep the clock below 250 ms until the step they check".

5. MINOR, medium. spec.md:121-131 (S7, S8). One case is undefined: an ignored press arrives while the accepted press of that button is still held, with no release between. Read literally ("its release does nothing"), the model would swallow the next release and leave the accepted press stuck. A held ffwd or rewind would then `repeat` for ever, and nothing stops it. gpiozero with lgpio debounce alternates edges, so this is mostly a model hole, but a test could hit it. Fix: add one S8 sentence: "an ignored press while the accepted one is held leaves it in place; the next release ends it." [fixed]

6. MINOR, medium. plans/ui-input/validation/v1-ui-input-tests-pass.py:127-160. V1 matches test names and results only. Thirty-two empty `def test_<key>(): pass` functions would pass it. The script's own docstring says so, and the ui-engine build had the same limit. The spec's mitigation, "break each rule once on purpose", is not checked by anything. Fix: require T8 and REPORT to list, per key, the mutation tried and the failing test. No change to V1 itself is needed. [fixed: in PLAN.md, for T3, T4, T5, T7, T8 and REPORT]

7. MINOR, medium. PLAN.md:25 (T10) edits `agents/IMPLEMENTATION.md:14`. It is not in the spec's `release:` lines, and section 10 puts other files out of scope. If the edit is gated, Close fails. Fix: add the file to the release lines, or say in T10 that Mason's own close step owns it. [fixed: released, limited to line 14 and one change log entry; part of B2]

8. MINOR, high. PLAN.md:18 (T3) says "the 18 keys from `model_is_pure` to `reverse_filter` and `import_is_light`". That range holds 18 keys, so with `import_is_light` it is 19. Fix: say 19. Also PLAN.md:21 (T6) runs after T3 only, but the docs it writes describe `GpioInput` and `PressGuard`, which T4 builds. Fix: make T6 follow T4, or have T7 re-check the docs against the final API. [fixed: 19 keys, and T6 follows T4]

9. MINOR, medium. plan.json H3 (look_at, steps 7 and 8) and H2. "Choose Cancel" is never explained in H3. Only H1 step 4 says "Year knob moves, Select chooses". Add "(Year knob to Cancel, Select)" to H3 steps 7 and 8. In H1 step 5, how does the owner know a show has at least 12 tracks? Add "check the track count on the screen". The commands are exact and safe, and the order is right. Each pass rule is decidable, except that H3's "jumps again and again" has no count (it is a judgement). H3's return to `main` is the last step, and also runs after a fail. [fixed: except "check the track count on the screen", because the classic screen shows no count; H1 step 5 says how to pick a long show instead]

10. MINOR, low-medium. spec.md:250 and 253. `gpio_never_blocks` ("callbacks return while the tick thread is waiting") gives no measure. A time threshold would be flaky on a Mac, where a 50 ms wait took about 195 ms. The `ast` check for `sleep` misses `Event.wait` or `time.sleep` through an alias. Fix: have the test run the callback in a thread and join with a 10 s limit, and scan `ast` for any `sleep` attribute or name. In `gpio_close`, "the thread ends" after a 1 s join can fail on a loaded machine. Have the test wait up to 10 s on `thread.is_alive()`. [fixed]

Per-task results (what I checked and found clean):

1. Requirement gaps.
   - Rulings 1-11, every Validation bullet and every Work path are each covered by an S rule with a test key.
   - The 32 keys in REQUIRED match the 32 in section 7, and the planted XML covers all 32.
   - The only differences from the brief are the three additions the spec declares: the import line, `ui/__init__.py` (B2) and `docs/` (B1).
   - There is no contradiction with SPEC.md R1-R8 or R11. Findings 1 and 2 are the only wording problems.
2. Model tables. I hand-checked every row of the S7 table, the S12/S10/S11 table (12 rows), the S4 and S5 tables and the S17 sequence. All agree with S1-S12 and with the boundaries. The only holes are findings 4 and 5.
3. Concurrency. I found no deadlock, queue-order or tick-after-release problem.
   - Clock, model and `put` all sit under one lock, so queue order matches time order.
   - The check and the tick are under the same lock hold.
   - `close()` joins without the lock, and a call from inside a callback is bounded by the 1 s join.
   - The remaining issues are findings 3 and 10.
4. Classic UI. S19-S21 change nothing the brief does not name. The B3 effect on `m78rpm.py`, `calibrate.py` and `connect_network.py` is declared.
   - The line numbers are right: 1244, 1247, 1250, 1253, 1256, 1259, 1260, 1261 for the eight `when_pressed` lines, 1264 for the Month `when_held` line, and `controls.py:423-431` for the eight buttons.
   - "1 added, 8 changed, 1 deleted" is right.
   - `PressGuard(...).pressed` is a bound method that takes one argument, so gpiozero accepts it, as the scratchpad run on 2.0.1 showed.
   - The docs line numbers are right (UI.md 8-11, 20, 29, 41-43; ARCHITECTURE.md 13, 97, 99, 123; CONTEXT.md 18, 53; CODEMAP.md 37).
   - `test_init_is_docstring_only` still passes with the S22 edit.
5. Tests. No key can pass on wrong code except through the points in findings 4, 6 and 10, and none should fail on right code except through the timing points in finding 10. All real waits have a 10 s limit.
6. Validation files. There is no secret-store CLI and no network, apart from the audit-hook plugin, which blocks it.
   - V1 reads only the repo, `~/.venvs/gizzstream/bin/python` and its own temp folder. It does not touch session state.
   - There is no git dependence, and `target_free` reaches no server.
   - `timeout_s` 150 is at least 1.5 times the slower of the two base runs (76 s).
   - The planted pass is `synthetic`, with the reason given in section 12.
   - V1 asserts only what the spec requires: no failure, no skip, no network, and the 32 keys.
   - The `V1: no test from test/test_ui_input.py passed` signature matches the pre-build run. Only finding 6 applies.
7. Plan. Task order and file overlap are right: T3, T4 and T5 write `test/test_ui_input.py` one after another, and T6 touches only docs. Each task is one dispatch, and each Done-when is checkable. Only findings 7 and 8 apply.
8. Month hold. Answered under finding 1.

Any change under finding 1 means validationSha256 and `validation.listing` need re-pinning.
