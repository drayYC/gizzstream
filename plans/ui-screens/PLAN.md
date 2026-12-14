# Plan: ui-screens

Order of work for `plans/ui-screens/spec.md`. The spec says what; this says who, where and in what order. Each build task is one engineer dispatch.

**Check** below means, from the repo root: `~/.venvs/gizzstream/bin/python -m pytest test/ -q`, with no failure and no skip.

**One test run at a time.** There is one checkout. T3 to T7 all write `test/test_ui_screens.py`, so they run one after the other. T8 touches only docs and may run beside T7, but does not run **Check** while another agent does.

**The suite's time is limited.** It took about 95 s before this build. While working, run only `test/test_ui_screens.py`; run **Check** once at the end of the task and report both times. `test_ui_screens.py` run alone takes **at most 15 s**: a hard limit, checked in T9 (the estimate is 8 to 10 s). If it takes longer, make the slow tests cheaper (one full tool run shared by its tests, no repeated strips) and never drop a key or a case.

**Test names** are fixed by the keys in spec section 4. `test_screen_parity`, `test_strip_parity` and `test_clean_track` must be parametrized as spec section 4 shows: 46, 6 and 29 cases. The validation check reads only names, counts and results, so empty tests would pass it. Therefore each engineer's report lists, **per key**, the deliberate break made in the code and the test that failed, then that the break was undone. The code review checks the list, and `REPORT.md` includes it. `test/test_ui_screens.py` does not change after T9.

**Every engineer reads** the spec in full, `AMENDMENTS.md`, the brief, the memo, `docs/ARCHITECTURE.md`, `docs/UI.md` and `agents/MEMORY.md`. Code comments say why, and carry no spec, memo or amendment numbers (`GZ-D-###` is allowed). No engineer opens `update.sh`: it holds an API key. `plans/ui-engine/design/render_all.py` writes files when imported, so never import or run it; copy from it.

| # | Task | Files | Requirements | Done when | Risk and watch-for | Owner | After |
|---|---|---|---|---|---|---|---|
| T0 | Validation plan and pin | `plans/ui-screens/validation/`, the pin line in `spec.md` | spec section 10 | `validate.sh pin ui-screens` succeeds | Take the 26 keys from spec section 4. Check that Pillow finds `fribidi` in the check's environment | architect | - |
| T1 | Review the spec and this plan | none | all | Findings settled, or answered in `AMENDMENTS.md` | Read 2.2, S8, S9 and S13 most closely | reviewer | T0 |
| T2 | **Owner approves** the spec | none | all | Approval recorded by the owner | Card: B1 to B4 and the risks in spec section 8. No code before this | owner | T1 |
| T3 | (The orchestrator first creates branch `build/ui-screens`.) Classic line-break fix | `timemachine/controls.py`, `test/test_ui_screens.py` (new), `test/ui_samples.py` (new, with only the `raqm` function and its message) | S15, S5 | Check passes **with `raqm` on**; `classic_multiline_text`, `classic_text_unchanged`, `raqm_message` pass; `git diff timemachine/controls.py` shows `_getfontsize` and `import re` only | First, because without it **Check** fails on this Mac. Do not touch the font loads or `show_text`, and do not edit `test_updater.py`. The memo's "basic text layout" is no longer the method (D-2) | engineer | T2 |
| T4 | Text helpers | `timemachine/ui/text.py`, `test/test_ui_screens.py` | S7 (the helper), S11 (`tape_row`), spec 2.1, 2.2 | Check; `clean_track`, `tape_row` pass; `import_light` for `text`; `one_line_text` for the helpers | The order of the steps matters. Compile patterns at module level | engineer | T3 |
| T5 | Screens, references, samples | `timemachine/ui/screens.py`, `timemachine/ui/records.py`, `timemachine/ui/__init__.py`, `test/ui_samples.py`, `test/reference/ui/`, `test/test_ui_screens.py` | S1-S6, S10-S12, spec 2.3-2.5 | Check; `screen_parity`, `strip_parity`, `references_complete`, `parity_can_fail`, `pure_functions`, `import_light`, `not_wired`, `tape_list_back`, `seek_chip`, `stopped_has_no_progress`, `year_footer_range`, `travel_years`, `scene_is_given` pass | Copy the PNGs with `cp`, so `diff -r` with the design folder is empty. Get parity first, then tidy. Samples must look functions up when called, so a deliberate break is seen. `A14` uses `i * STEP`, `A3` uses `(i + 1) * STEP`. If any reference fails, stop and report: it is not expected | engineer | T4 |
| T6 | Overflow, one-line text, edge inputs | `timemachine/ui/screens.py`, `test/test_ui_screens.py` | S7-S9 | Check; `one_line_text`, `overflow_venue`, `overflow_room`, `text_stays_in_picture`, `edge_inputs` pass; parity unchanged | One reference line is 152 px wide, so the 155 px limit is exact for a reason. Go through every direct `d.text` in `screens.py`. Fit top-row titles to the free room, and leave chips out in the order S8 gives | engineer | T5 |
| T7 | Render tool | `tools/render_screens.py`, `.gitignore`, `test/test_ui_screens.py` | S13 | Check; the three `tool_*` keys pass; a run by hand from another folder works, and the contact sheet has been looked at | Never run `--update-references` on the real references. Tests call `main(argv, references=<temporary copy>)`. The refusal of `--out` does not follow `references`: it always uses the repo's real `test/`. Resolve paths before comparing them | engineer | T6 |
| T8 | Docs | the five docs files in S14, `DEVELOP.md` | S14 | Each listed place is changed and no other; `test_ui_engine.py` and `test_ui_input.py` pass | One python block in `docs/UI.md`. The `libfribidi0` line always carries its warning. Say that the box looks the same **and** that one classic file changed. Counts are final only in T10 | engineer | T6 |
| T9 | Code review, then fixes | the diff | all; spec section 7 | No open finding; only released paths changed; every key has its break listed; `pytest test/test_ui_screens.py -q` run alone takes at most 15 s | Look hardest at: text drawn without `one_line` or `fit`; tests that read their expected value from the code; the tool's write paths; anything else changed in `controls.py` | reviewer, engineer | T7, T8 |
| T10 | In this order: (a) run the validation plan (Phase 7), then **Phase 8**; (b) Phases 9 and 10; (c) the last writes outside `plans/`; (d) the **final validation run** (Phase 11) | (c) only: counts in `docs/CODEMAP.md`, `agents/IMPLEMENTATION.md` | S14; spec section 10 | (a) A verdict per check. With no FAIL and no open behaviour question, say so in one line and go on; otherwise stop for the owner. (d) A full run with verdict PASS, made after (c) | Each run once, in the foreground. (c) The `plans/` counts include `REPORT.md` and every other file of this build that Close will commit, written or not yet; the log entry names no pull request number, which is not known yet. **After (d), only files under `plans/` are written, and none under `plans/ui-screens/validation/`. If any other file changes, validate again before Close** | validator; orchestrator for (c) | T9 |
| T11 | `REPORT.md`, then **Close**: commit, push `build/ui-screens`, open the pull request | `plans/ui-screens/REPORT.md` | The brief's five questions | All five answered in order; the pull request is open, not merged, and says what B1 says: the classic screen on the box keeps its pixels, and nothing has to be installed there | Close does not run the plan again: it cites the final run of T10 (spec section 10, D-45). **After that run, only files under `plans/` are written, and none under `plans/ui-screens/validation/`. If any other file changes, validate again before Close**; otherwise Close stops, because no run covers the commit. `plans/classic-fixes/` is not committed with this build | orchestrator | T10 |

Engineers leave their changes uncommitted. Close makes the commit.

**Where REPORT.md's answers come from**

| Brief's question | Source |
| --- | --- |
| 1. Functions and views as built | Spec 2.1 to 2.5, checked against the code |
| 2. Largest difference per screen and strip; regenerated references | The table `tools/render_screens.py` prints (T7, repeated after T9) |
| 3. Differences from `gizz_ui.py` | `AMENDMENTS.md` D-3 to D-14, plus any later entry |
| 4. Wall time of `test_ui_screens.py` | `pytest test/test_ui_screens.py -q` in T9, run alone |
| 5. The command to update references | Spec S13 and `docs/UI.md` |

**Assumptions**: `fribidi` stays installed on the Mac; `main` does not move in the files above before Close.
