# Review findings: ui-screens, code review (PLAN T9)

Reviewer's verdict: changes requested, no blockers. The reviewer ran no code. The orchestrator ran about 30 odd inputs: no error and nothing outside the picture for realistic values.

1. MAJOR, 65. `screens.py` `playing_ui`: the counter `n/N` is never fitted, so with 99999999 tracks the `OFFLINE` chip is drawn past the edge. Real shows have under 1000 tracks; `999/999` fits. [fixed]
2. MAJOR, 60. `screens.py` `playing_ui`, seek: the time text is never fitted, so a length of 10^12 seconds runs off the picture (3 h 20 min fits). A `delta` of `None` raises. [fixed]
3. MINOR, 60. `test_ui_screens.py`: the case-spelling test of `tool_refuses_test_folder` passes without checking anything on a case-sensitive disk. The reviewer suggests a skip. [fixed: the case variants exist only where the disk ignores case; no skip, because the pinned check fails on one]
4. MINOR, 60. `test_ui_screens.py`: `text_stays_in_picture` does not check the bottom edge. [fixed: rolling reels are the one exception, inside their own tile]
5. (BREAKS.md) `tool_refuses_test_folder` with the parent folders left out was not shown to fail. [fixed: shown to fail with `below-plain`]
