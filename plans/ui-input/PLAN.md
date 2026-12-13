# Plan: ui-input

Order of work for `plans/ui-input/spec.md`. The spec says what; this says who, where and in what order. Each build task is one engineer dispatch.

**Check** below means, from the repo root: `~/.venvs/gizzstream/bin/python -m pytest test/ -q`, with no failure and no new skip.

**One test run at a time.** There is one checkout. T4 and T5 both write `test/test_ui_input.py`, so they run one after the other. T6 touches only docs. It starts after T4, because it describes `GpioInput` and `PressGuard`, and may run beside T5, but it does not run **Check** while another agent does.

**Test names** are fixed by the key table in spec section 7. The validation check reads only names and results, so an empty test would pass it. Therefore the report of each engineer who writes tests (T3, T4, T5, T7) lists, **per key**, the deliberate break made in the code and the test that failed. The code review (T8) checks that all 32 keys are listed, and `REPORT.md` includes the list.

**Every engineer reads** the spec in full, the brief, `docs/ARCHITECTURE.md`, `agents/MEMORY.md`, and section 3 of `plans/ui-engine/design/SPEC.md`.

| # | Task | Files | Requirements | Done when | Risk and watch-for | Owner | After |
|---|---|---|---|---|---|---|---|
| T0 | Validation plan and pin | `plans/ui-input/validation/`, the pin line in `spec.md` | spec section 12 | `validate.sh pin ui-input` succeeds | Take the keys from spec section 7. Pin again after review changes | architect | - |
| T1 | Review the spec and this plan | none | all | Findings settled, or answered in `AMENDMENTS.md` | Read the tables in section 4 and S16 most closely | reviewer | T0 |
| T2 | **Owner approves** the spec | none | all | Approval recorded by the owner | Show B1 to B6 and the Month hold fact from spec section 9 on the card. No code before this | owner | T1 |
| T3 | (The orchestrator first creates branch `build/ui-input`.) The model | `timemachine/ui/input.py` (new: constants, `InputEvent`, `InputModel`), `test/test_ui_input.py` (new) | S1-S12, S18 (imports, docstrings) | Check; 19 keys pass: the 18 from `model_is_pure` to `reverse_filter`, and `import_is_light`, except the `PressGuard` half of `one_press_one_skip` | Type every table row in as a test case. Use a start time such as 1000.0, so rounding shows | engineer | T2 |
| T4 | `PressGuard` and `GpioInput` | `timemachine/ui/input.py`, `test/test_ui_input.py` | S13-S18 | Check, run three times; keys `gpio_*`, `handler_signatures`, `tick_thread_*`, `press_guard`, `app_callback_raises` and all of `one_press_one_skip` pass | Assign functions or bound methods, never an object with `__call__`. Fake clock, waits with a limit, no tick counts. Close every `GpioInput` | engineer | T3 |
| T5 | Classic debounce and wiring | `timemachine/controls.py`, `timemachine/livemusic.py`, `timemachine/ui/__init__.py`, `test/test_ui_input.py` | S19-S22 | Check; keys `bounce_time_on_every_button`, `classic_wiring`, `month_hold_removed` pass; `git diff` shows 8 changed lines in `controls.py`, and in `livemusic.py` 1 added, 8 changed and 1 deleted | `.pressed` must end each wiring line. `livemusic.py` cannot be imported, so a typo shows only in the `ast` test. Report the exact lines for REPORT item 4 | engineer | T4 |
| T6 | Docs | `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `docs/CODEMAP.md`, `docs/Trixie Setup.md` | S23, S24 | Each listed line is changed and no other; `docs/UI.md` has one `python` block | Plain words. No plan IDs, and no branch name except `main`. Count files with `git ls-files` plus the new files. The `plans/` and total counts are final only in T10. The `agents/IMPLEMENTATION.md` row of S24 is T10's | engineer | T4 |
| T7 | Test the docs section | `test/test_ui_input.py` | S23 (`docs_input_model`) | Check; every key in spec section 7 has a passing test | Dispatch it as the end of whichever of T5 and T6 finishes last | engineer | T5, T6 |
| T8 | Code review, then fixes | the diff | all; spec section 10 | No open finding; only the released paths changed, and under `docs/` only the five files; every key has its break and failing test in an engineer's report | Look hardest at the lock and the tick thread, at tests that could pass on wrong code, and at any classic behaviour change | reviewer, engineer | T7 |
| T9 | Run the validation plan, then **Phase 8** | none | spec section 12 | A verdict per check. With no FAIL and no open behaviour question, say so in one line and go on; otherwise stop for the owner | Run once, in the foreground. H1 to H3 are still pending and do not stop the build | validator, then orchestrator | T8 |
| T10 | `REPORT.md`, then **Close (Phase 12)**: commit, push `build/ui-input`, open the pull request | `plans/ui-input/REPORT.md`, the counts in `docs/CODEMAP.md`, `agents/IMPLEMENTATION.md` (line 14 and one change log entry) | S24, last row; the brief's five questions | All five answered in order; the branch is on the remote; the pull request is open, not merged, and lists H1 to H3 | First run `find plans/ui-input -name .DS_Store` | orchestrator | T9 |
| T11 | **H1, H2 and H3 on the box**, then the owner merges | none | spec section 7, owner checks | The owner has typed `record ui-input H1 pass` or `fail`, and the same for H2 and H3 | If the program does not start, see B5. A failed check is fixed on the branch; validation runs again, then the check is repeated | owner | T10 |

Engineers leave their changes uncommitted. Close makes the commit.

**Where `REPORT.md`'s answers come from**: 1 public API, T3 and T4; 2 `bounce_time`, spec section 8 now and H1's added command later (say it is pending until then); 3 timings, spec section 8; 4 changed lines, T5; 5 Pi commands, the brief's Validation section, and to return: `cd ~/gizzstream && git checkout main && git pull && sudo systemctl restart timemachine`. After the five answers: that "holding Month for 6 s does nothing" could not be met word for word, and why (spec section 9), and the list of deliberate breaks.

**Assumptions the plan rests on**
- The boxes have gpiozero 2.0.1 and python3-lgpio 0.2.2 from apt. H1 shows it.
- The double skip is contact bounce. If H1 still counts extra tracks, the cause is elsewhere: diagnose before changing any timing.

**Unknown left for the owner checks**: how long this unit's contacts bounce.
