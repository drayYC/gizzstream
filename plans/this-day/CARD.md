# Approval card: this-day
1. Changes: S10 gets THIS DAY, TOUR MODE, VOLUME (14 rows, Ruling 1). THIS DAY list (S22) plays a show of today's date via Travel; venues fill in without moving the highlight. TOUR MODE (`ui.json` `tour`, default off) plays the band's next show at a natural end; Travel from Playing/Paused/Ambient, a quiet load elsewhere that gives up silently. VOLUME (S23, jack only): newest level set on ui-menu, saved to `etree_state.json` `VOLUME` keeping other keys. Pinned menu/screen tests updated; S22a/b, S23a/b new; S10a/b/c regenerated.
2. Release: timemachine/ui/, tools/render_screens.py, docs/, agents/IMPLEMENTATION.md, test/
   ungated: none
3. Validation: 5 checks: V1 (agent-run pytest, JUnit, planted pass) and human checks H1-H4 (owner, on unit 1).
   VALIDATION dry-run this-day | verdict: CLEAN | run: 20261217T044545Z-dry-9d7ba2 ended 2026-12-17T04:54:04.629Z
   pin: 632e4449ffd95c315d589c6af866a5de65dfd3f9655b8151e8c83d4f32da80b1 | code: head d34bd056e287 clean false
   counts: AS-EXPECTED 1, HUMAN 4 | not passing: H1, H2, H3, H4 (human, run at the review sitting) | planted passes: 1 (0 synthetic)
   dry run: run by the session
   Close limit: expected to exceed; Close cites the validator's run (R5).
   Without a covering run, Close parks before it commits and starts no run.
4. Memo decisions: none (no memo; Rulings 1-6 settle every behaviour-level choice; D-442..D-477 in AMENDMENTS.md).
5. Open items:
   - D-442: S10a is regenerated too (its counter reads /14), beyond Ruling 5's "S10b, S10c".
   - `adapters.save_state` gets `STATE_LOCK` (one change to an existing adapters function, beyond the literal limit); AR2: a save in flight may write a stale VOLUME for up to 5 s.
   - Re-review minors not fixed (no rounds left): PLAN.md says R1-R17 (R18 exists); `_dial_home` follows one hop (likely unreachable). AR1: "ended on Paused" unreachable by a control, tested by forged state.
   - RB1: a Sonos-app stop on the last track reads as the end, so tour starts the next show (accept).
   - RB2: an end during sleep loads quietly; wake shows the screen sleep left (Playing of the new show, or the Dial).
   - RB3: a saved VOLUME above 100 shows as 100; the first play still applies the saved number until a knob turn.
   - RB4: Play/Pause during a quiet tour load resumes as today; the load goes on.
   - RB5: Stop during a quiet tour load gives it up, then stops as today.
   - RB6: THIS DAY counts date x band (a two-band date counts 2).
6. spec sha256: 95c51310ba88692f7580166f7fe4c3ea81700a8960fa484007ed0054fa16d4d5 (347L)
   tokens: 23606112 prompt tokens so far (planning); budget 90000000 (26%)
7. approve this-day 95c51310
Send these, one message each, waiting for each reply:
1. approve this-day 95c51310
2. /clear
3. build this-day
