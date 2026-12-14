# Review findings: ui-screens, test review (PLAN T10 b)

Reviewer's verdict: no blockers. The fixes made after the code review are correct and weaken no check. All 26 keys are covered, three with a minor gap. The reviewer ran no code.

The three gaps stay open: PLAN says `test/test_ui_screens.py` does not change after T9. The orchestrator checked each case directly with a scratch script outside the repo; the code is right in all three. They can be closed in `ui-app`, which works on the same screens.

1. MINOR, 70. `text_stays_in_picture` and `one_line_text` do not feed a long text to the `ambient` caption or to the track in the Dial's "now playing" footer. [open; checked: 200 characters, one 200-character word and line breaks all stay inside the picture, on one line each]
2. MINOR, 62. `edge_inputs` compares two pictures but does not say what they show: the year bars with no counts ("at their lowest"), and the seek bar at length 0 ("empty"). [open; checked: the bars are 2 pixels high, the seek bar holds only its background color]
3. MINOR, 60. `import_light` would not see `from timemachine.ui import input` (or `setup`) in `screens.py`. [open; checked: the only such import is `viz`]

Also noted, not a finding: an absurdly large seek jump draws a lone "…" past x 155 (D-64; jumps are fixed small numbers).
