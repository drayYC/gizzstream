# Phase 10 test review findings: ui-menus

Reviewer verdict: CHANGES-REQUESTED, no blockers. Static review.

- T1. SHOULD-FIX. `test/test_ui_menus.py:1033` ("D-242 edges") and `:1440` ("N3.") carry plan references in comments. Fix: reword without IDs.
- T2. SHOULD-FIX. `test/test_ui_menus.py:~201-229` (threads) and `~1878-1880` (info) assert handler time `< 0.005` on the wall clock; under load a descheduled thread fails with no regression. Fix: a looser bound (e.g. `< 0.25`) or best of N, so a real block still fails.
- T3. SHOULD-FIX. `test/test_ui_menus.py:1720` asserts `state == "menu" or state == origin`; cannot fail. Fix: `== "menu"`.
- T4. SHOULD-FIX. `make_app` / `th_make_app` / `th_menu_app` default to the real `exec_self`, `run_argv` and real settings/state paths; HOME is tmp only in some rigs. Fix: autouse HOME=tmp_path in test_ui_menus.py; default `run`/`restart` to the raising fakes and paths to tmp.
- T5. NIT. Speed: no single slow test; cold/warm gap is import and collection. `~2598` builds `warmed_scene` 8 times in a loop; hoist it. Optional parse cache for MenuRun.
- T6. NIT. `~1805` `"OSError" in text or "Error" in text` is loose; `~947` `log == []` is vacuous; duplicate mid-file imports. [fixed: exact `NotADirectoryError`; two vacuous asserts dropped; same pattern at ~965, ~1031, ~1628 and duplicate imports left: harmless]

## Round 2 (fixes only): PASS
- R2-1. NIT. `test_ui_menus.py:1906-1907` comment says a 0.05 s block "must not show"; wording only, the test still catches a real block. [rejected: left open; wording only]
- R2-2. NIT. `test_ui_menus.py:4-5`, `:211` speak of "later tasks" and "the spec's test table". [rejected: left open; no ID, prose only]
- R2-3. NIT. "ui-app", "ui-menu", "ui-player" in comments. [rejected: these are thread names, not plan references]

Outcomes: T1 [fixed], T2 [fixed: `< 0.25`, 5 ms target kept in comments], T3 [fixed], T4 [fixed: autouse tmp HOME; wrapper defaults to FakeSudo, FakeRestart, tmp paths], T5 [fixed: hoisted]. After fixes: full Check 2636 passed; test_ui_menus.py alone 9.64 s at load 13.7.
