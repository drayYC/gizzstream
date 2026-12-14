# Test review findings: updater (Phase 10)

Reviewer: `mason:reviewer`, read-only, one dispatch. Verdict: changes requested: one MAJOR, four MINOR. All other "Must show" cells are proven.

1. MAJOR (80) `test/test_updater.py:2161-2168`, `2204-2223`: no test shows that `available` gives `Updating...`. With `"available": "Checking..."` or `None` every test still passes; lines 2210 and 2220 compare with the code's own table. [fixed: new file test/test_updater_texts.py; with either wrong text it fails]
2. MINOR (85) `test/test_updater.py:1030`: the docstring holds a spec number, "(S8)". [open: the file is locked, see REPORT.md]
3. MINOR (60) `test/test_updater.py:413-448`: two tests start real processes inside a 1 s or 2 s limit; a stalled machine could make them fail. `< 3.5` would prove the same as `< 2.5` with more slack. [open: the file is locked, see REPORT.md]
4. MINOR (60) `test/test_updater.py:192-210`: `os.fsync` is real in most tests and costs time on a loaded disk. Not measured. [open: the file is locked, see REPORT.md]
5. MINOR (60) `test/test_updater.py:2034`: `test_health_mark_unknown` fails if pytest's temporary folder is inside a git repository. [open: the file is locked, see REPORT.md]

Suspected and ruled out by the reviewer: real sudo, systemctl, pip, home folder or network; processes left by the lock tests; passes that only look at a spy; the order of `systemctl show` lines; `snapshot()`; the cut points in `recover_during_rollback`; order dependence.
