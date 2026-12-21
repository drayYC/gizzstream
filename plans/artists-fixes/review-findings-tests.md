# Test review findings: artists-fixes (Phase 10)

Reviewer: mason:reviewer, static read against spec.md and AMENDMENTS.md 1-47. Verdict: PASS (no blockers, no majors).

## Findings

1. MINOR (medium) `test/test_artists_fixes.py:1351-1355` `test_r4_the_live_titles_give_the_checked_line`: 1698 snapshot rows; the comment "read by eye against the title" overstates how they were checked. Fix: call them a regression snapshot; the hand-written table is the specification.
2. MINOR (medium) `test/test_artists_fixes.py:474-484` `test_r13_the_controller_posts_collecting_with_the_order...`: proves `order[0]` only. Fix: add done=1, and an order shorter than done falling back to `collections[i]`.
3. MINOR (medium) `test/test_artists_fixes.py:807-814` `test_r2_all_bands_and_the_empty_date_samples_are_unchanged`: only re-hashes pictures R14 already pins. Fix: compare the drawn sample with the picture, or delete.
4. NIT (medium) `test/test_artists_fixes.py:773-778`, `:800`: a needless `on_ip` call before `_post_dial`. Fix: drop it.
5. NIT (low-medium) `test/test_artists_fixes.py:865`: the middle-dot glyph check could pass for a boxed dot. Fix: also assert a small bounding box.
6. NIT (high) `test/test_ui_app.py:3489`: old test name now pins a skip. No action: name kept on purpose (code-review finding 4).

## Outcome (fix round)

1. [fixed] comment says regression snapshot.
2. [fixed] three order cases, including the fallback to `collections[i]`.
3. [fixed: deleted] `test_screen_parity` already draws and compares S04c and S04d.
4. [fixed] both `on_ip` calls removed.
5. [fixed] box of at most 4 px; the U+FFFE comparison dropped, as the font draws nothing for it.
6. [rejected: name kept on purpose, code-review finding 4]

golden-tracks.json: regenerated from 07a810b, equal.

Notes for the validator: the freeze test uses real clocks (spec R11) and has a `took < 30` bound; confirm it on the full run. golden-tracks.json must come from 07a810b.
