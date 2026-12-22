# Code review findings: artists-fixes (Phase 6)

Reviewer: mason:reviewer, static read of `build/artists-fixes` against spec.md, PLAN.md, AMENDMENTS.md 22-41. Verdict: PASS (no blockers).

## Findings

1. MINOR (medium) `timemachine/Archivary.py:129-140` `short_holds`: not re-entrant; overlapping uses restore the process-global switch interval out of order (can leave 0.5 ms for good). Current wiring cannot overlap (archive_lock), but nothing enforces it. Fix: module lock + use counter (first in saves and sets, last out restores); two-thread interleaved-exit test; one line in ARCHITECTURE.md.
2. MINOR (medium) `timemachine/Archivary.py:2019-2026` `date_order`: title precedence is date-wide first, not per artist as amendment 3 words it. Spec 2.3 step 2 ("as today") and R5 support date-wide; no regression from base. No mixed-artist test. Fix: record the choice as an amendment; add a mixed-artist test.
3. MINOR (high) `test/test_artists_fixes.py` lines 3, 31, 178, 228, 253, 447, 580, 690, 750, 851, 880, 999, 1034, 1099, 1122, 1213, 1297, 1335: requirement IDs in comments/docstring. Fix: describe behaviour, drop R-tags.
4. MINOR (medium) `test/test_ui_app.py:3489`, `parity_turn` :3459: year parity no longer independent (spec 2.10, amendment 31; R1 covers the rule). The kept name contradicts the assertion. Fix: keep the name (V1 base case), comment that it now pins the show-year skip; add a backward multi-detent from an empty year to R1.
5. MINOR (medium) `tools/artists.py:119-122` `venue_line`: the tool does not cap the title at 200 as the box does (amendment 39 chose uncapped). Fix: say so in the tool's docstring.
6. MINOR (medium) weak tests: `test_r2_all_bands_and_the_empty_date_samples_are_unchanged` only re-hashes references (no code-level ALL BANDS empty-date test); `test_r4_the_live_titles_cover_the_four_artists_and_every_kept_item` pins fixture row counts; title_place adversarial set lacks a unique-words case. Fix: code-level R2 test; drop the count pin in favour of a shape check; add a unique-words adversarial case.
7. NIT (medium) `append_track`: a derived file listed before its original may start with no title; `..._either_listing_order` does not check the title. Fix: check the BELL fixture's derived titles; assert the title.

## Outcome (fix round)

1. [fixed] module lock, use counter and saved interval; overlapping-loads test; ARCHITECTURE line 75.
2. [fixed: kept date-wide (amendment 42); two mixed-artist tests added]
3. [fixed] R-tags removed from comments and docstring; test names unchanged.
4. [fixed] name kept, comment reworded; backward multi-detent test_r1_ added.
5. [fixed] venue_line docstring says uncapped.
6. [fixed] code-level R2 ALL BANDS test; R4 shape check; unique-words adversarial case.
7. [fixed: test pins title in original-first order only] The BELL and PARK derived files carry no title, so a derived-first listing starts a track with no title. append_track is unchanged from base, so this is not a regression; left open in REPORT (amendment 43).

Also noted (no action): amendment 36's single-set third FLAC fixture is weaker than the spec's multi-set shape.
