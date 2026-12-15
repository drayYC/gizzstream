CHANGES-REQUESTED (round 1, ui-render plan review; static inspection only).

Findings are ordered by severity. I found no blocker that invalidates V1. V1 is hermetic, its counts of 60 keys and at least 92 tests reconcile with the spec, and the planted pass is correctly synthetic because the base has no test_ui_render.

1. MAJOR, medium. spec.md (S23 "Its limit" paragraph) and plans/ui-render/validation/plan.json H4 step 5. The early check `sudo -n -l systemctl restart timemachine.service` is weaker than the spec says. [fixed: wording made plain in S23 and section 9; sudo -l output is not parsed, the limit was already stated]
   - sudo's `listpw` default is `any`. The check can therefore succeed on any NOPASSWD entry for the user, such as a stale partial file or another rule, or on an unrelated `%sudo` rule that allows the command with a password.
   - So a pass does not prove the exact five-line rule is installed, and the first update can still reach `restart` and block.
   - Fix: have the updater run `sudo -n -l` (no command), parse it, and require the exact NOPASSWD lines for the commands it will send. Or reword the "limit" paragraph so it does not claim the check proves the rule, and let H4 on the device be the proof.

2. MAJOR, medium. The spec is silent on three points. These are behaviour-level, so each belongs on the approval card. [fixed]
   - S20 A8: `RandomTrip(show, years)` does not say who supplies the 12 eased years or where the ease starts. The design says 20 flicker frames then 12 ease. Whether the ease runs from the last flicker year to the show year via `travel_years(..., frames=12)` is not stated.
   - A9: `ShutDown()` is specified with no arguments, but `boot` needs title and status text. It is also not cached, so each frame redraws the full `boot` screen with text. That cost is missing from the risk table.
   - Two engineers would build different things for each of these.
   - Fix: state the ease source and the `ShutDown` text. Add the per-frame draw cost to the risks, or require a cached base picture.

3. MINOR, high. The S5 A5 box formula, `(3+done*step,103,22,22)` with `step=min(19,150//n)`. [fixed: as cases of collecting_box, no new key]
   - It divides by zero when `collections` is empty.
   - It does not clamp `done`, whereas `screens.collecting` clamps it, at timemachine/ui/screens.py.
   - Fix: state `n>=1` and `done` clamped to `0..n` in the spec, and add a test key for each.

4. MINOR, high. Drift between spec.md section 5 and plan.json. [fixed]
   - Spec section 5's H4 omits the first-update-over-SSH step that plan.json and AMENDMENTS D-52 include.
   - Fix: make the spec's H4 text match plan.json, which is authoritative.

5. MINOR, medium. Spec memo fact 5 calls the old Month hold's sudo command unreachable because "no button connected". [rejected: no button is connected to month_button_longpress (livemusic.py:1262-1281); spec section 7 lists it as out of scope]
   - `month_button_longpress` exists at timemachine/livemusic.py:539 and is decorated `@button_handler`.
   - Its command at line 548 is `sudo service timemachine restart`, which is not one of the five rule lines. The memo cites a different command.
   - If the handler can fire, it still needs a password and fails on the device. The spec's "takes commands from source" test must also cover the string forms used with `os.system`, such as lines 1091 and 1097, which have no `-n`.
   - Fix: state explicitly that line 548 is out of scope, and why. Or move it to `systemctl restart timemachine.service` and add it to the test.

Checked and found correct:
- The S2 panel mapping, re-derived by hand for rotation 90 and rotation 270 (the spin box gives (0,0,65,75) and (62,84,127,159)).
- The psychedelic offset `_block(-1,-1,127,159)`, which maps to (0,0,128,160).
- The A16 timing (0.7 − 0.25 = 0.45 s).
- The installer order: name regex, then `tee`, `chmod 0440`, `visudo -cf`, `mv -f`.
- The last-match-wins ordering of `gizzstream` after `010_*`.
- `""` forbidding arguments.
- H1 to H5: no comments or placeholders, and they are pasteable.
- V1: no secrets, no network, no reads outside the repo apart from the interpreter, and no git-state fixture.
- The release lines, apart from the path-with-a-space point, which the spec resolves by releasing `docs/`.

Not checked:
- The Adafruit driver source and the real `_block` offset behaviour. The spec admits it was read from source and not run.
- Real sudo 1.9 behaviour on Trixie: `secure_path`, `listpw`, and symlink matching of /usr/sbin/poweroff.
- test/conftest.py pins beyond what I grepped, and the existing test_updater pins.
- docs/UI.md and docs/Trixie Setup.md.
- The discovery notes.
- The coding-flow.md Phase 3 text.
- Scene warm-up timings.
- Anything that needs running code, which is the validator's job.

# Phase 6: code review, part 1

Verdict: changes requested. "Reproduced" means the orchestrator ran it.

| # | Finding | Weight | Ruling |
|---|---|---|---|
| F1 | render.py: the first picture fails to reach the panel and the next frame is box-only: the text stays missing for good. Reproduced: 5031 wrong pixels after 3 s, light on; after a later picture 0 | must fix | fix, with a test |
| F2 | render.py: `_bar_fill` is set before the push is known to have worked | optional | fix |
| F3 | render.py: a picture callable that raises inside a post loses the sleep or wake of the same round | optional | fix, with a test |
| F4 | render.py: `stop()` between the two halves of `start()` raises | optional | fix |
| F5 | ui_demo.py: the tour is built outside the try, and a second Ctrl-C can skip `close()`: pins not released | optional | fix |
| F6 | anim.py, render.py: a posted Opening or melt starts its clock before its scene is warmed, so the box loses its first frames | optional | fix: the clock of a post starts after `start()` |
| F7 | D-118 and D-100 are choices the owner could notice | note | goes into the report |
| F8 | the tier test holds only one slow value | optional | fix: 36 and 54 ms as well |

Not reached by part 1: the tests and the code from Dial on, the demo against ruling 6, the bench, the updater's failure paths, the docs. Part 2 covers these.

# Phase 6: code review, part 2

No defect in the code or tests it covered.

| # | Finding | Weight | Ruling |
|---|---|---|---|
| G1 | CODEMAP.md: counts not updated | must fix | planned: last writes before the final validation (T14) |
| G2 | IMPLEMENTATION.md: no log entry | note | planned: same step |
| G3 | ARCHITECTURE.md: says that the Stop hold runs sudo | optional | check against the code, then fix |
| G4 | updater.py: a check that timed out or could not run gives the message about the password | optional | left: the message says "may not", names the right remedy for the usual cause, and the log has the cause |
| G5 | the test that compares the rule with the code reads only literal commands | optional | left: it covers all commands there are, and a second test covers `-n` |
| G6 | UI.md: `flip` is the demo's flag, the argument is `upside_down` | optional | fix |
| G7 | pi_bench.py: docstring on the offset; no test that the light waits for the first push | optional | fix both |

# Phase 10: review of the tests

Verdict: pass, no blocker. Read only; nothing was run.

| # | Finding | Weight | Ruling |
|---|---|---|---|
| T1 | sleep and wake in the middle of a melt or an Opening: the test compares the panel only with the renderer's own picture | should fix | fix: the request and an independent picture |
| T2 | the start and stop race tests depend on timing and can miss the race | should fix | fix: a fixed order by events |
| T3 | ARCHITECTURE.md says that every sudo call uses `-n`; the menu's Shutdown and Restart in livemusic.py do not | optional | fix the sentence; livemusic.py is out of scope and works with the rule |
| T4 | the cache of `panel_matches` has no size or mode in its key | optional | fix |
| T5 | the fake visudo does not parse the rule | note | stays with the owner's checks H4 and H5 |
