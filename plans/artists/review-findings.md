CHANGES-REQUESTED

The review is static. I did not run anything, and the checks below that need a run are marked as such.

Nothing is a blocker under the validation-file rules. The change request is for two majors. One is a missing existing-test listing. The other is an interpreter path that sits outside the repo.

1. MAJOR, high. /Users/drayensor/dev/gizzstream/plans/artists/spec.md:268 (§3.7, the list of existing tests to change). [fixed]
   - The list omits `test/test_fix_pack.py::test_r4_a_footer_whose_shows_are_all_in_one_year_is_one_bar` (:2048-2053). It asserts `124-19` is a bar pixel and `124-20` is BLACK, for both the neutral and own-band bars.
   - Under the 15-row design the bar pixel at `124-19` is BLACK, so the test fails.
   - Other tests also break and are only covered by the vague "about :1290-1352" range:
     - `test_r4_the_footer_does_not_move...` (:1307-1318) asserts a colour set of {AMBER, FP_NEUTRAL, OFF, BLACK}. The dimmed neutral (109,109,106) breaks it.
     - The heights test (:1323-1335) uses `19 + 1` and `round(19*v/4)+1`.
     - `test_r4_with_one_band_the_footer_is_the_one_of_today` (:1344-1349) asserts the pixel at the 5th of 31 bars equals the full band accent. It breaks with the dimmed accent.
     - `test_r10_the_all_bands_footer_has_bars_of_mixed_height...` (:1801-1816) asserts that the bar colours are within {FP_NEUTRAL, AMBER, OFF}. The dimmed neutral breaks it. The comparison on :1786-1790 also needs checking.
   - In `test/test_ui_screens.py`, `test_year_footer_range__an_unknown_band_takes_the_range_of_its_counts` (:977-986) asserts `row[5] == acc`, which is the full accent. `test_empty_year_bars` (:2192-2202) is listed. :964-994 is covered only by "about".
   - Concrete failure: the engineer follows the §3.7 list, runs only the named tests, and finds the rest red at T6 or in V1.
   - Fix: list each test by name with its new expected values. Have T6 run `test_fix_pack.py` and `test_ui_screens.py` whole.

2. MAJOR, medium. /Users/drayensor/dev/gizzstream/plans/artists/validation/v1-artists-tests-pass.py (the interpreter path `~/.venvs/gizzstream/bin/python`). [rejected: the venv is the repo's documented test interpreter, run and not read]
   - The check reads and executes a path outside the repo. Read literally, the rule "no reads outside the repo apart from MASON_SESSION_STATE" is breached.
   - Mitigation: it is the project's own venv, it is only run (nothing is copied, printed or sent), and fix-pack used the same pattern.
   - I rate it MAJOR, not BLOCKER, only because the interpreter is a run target and not a data read. The orchestrator must decide. If strict, resolve the interpreter from `sys.executable` or the repo's documented venv, and fail clearly if it is absent.

3. MINOR, medium. spec.md §3.2 and `timemachine/Archivary.py` `get_all_tapes`. [fixed]
   - The next-page date is taken as `tapes[-1]["date"][:10]` from the raw page.
   - A performer-scrape item whose `date` is a list (archive.org returns lists for some fields) would be sliced as a list. The next query would then use a garbage date, or the loop would stop early (`n_tapes_added == 0`).
   - `artists.kept` handles list-valued fields, but the paging path does not.
   - Fix: say in §3.2 that the paging date takes the first element of a list. Add a test for it.

4. MINOR, medium. spec.md §3.5 heading ("one band and ALL BANDS"). [fixed]
   - The `combined` footer is used whenever the snapshot has more than one band (`states._combined_of`), for example the two-band S04h. It is not used only for ALL BANDS.
   - The behaviour is covered implicitly, because S04h is among the nine redrawn pictures. State it in the text so the neutral-dim rule is not applied only to ALL BANDS.

5. MINOR, medium. spec.md and the triangle clamp 3..156. [fixed]
   - Bar centres run 5..155, so the clamp cannot bind for real bars. "Clamped at both ends" is only testable through the helper.
   - Fix: say so, or drop the clamp wording from the requirement.

6. MINOR, low. spec.md, empty-year bars. [fixed: stated in the spec and on the card]
   - Empty years are 2 rows high today (h=1 draws rows 123-124, per `test_empty_year_bars`). The spec makes them 1 row.
   - A box owner may notice this. The memo says "1 px dark grey mark" but not that it shrinks.
   - Add a line to the approval card.

7. MINOR, medium. validation/plan.json and v1-artists-tests-pass.py. [rejected: not a defect; the code and test reviews carry the reminder]
   - V1 pins test names only: `test_r<n>_` for R1-R15 and R17, plus the screen-parity names. It does not prove that a named test asserts the requirement.
   - The planted pass is `synthetic` with a stated reason, which is allowed.
   - R16 (the diff names) rests on V2's hashes, not on a named test. This is acceptable, but code review must cover behaviour.
   - Reminder for the code and test reviews: confirm each `test_r<n>_` fails when its behaviour is removed.

Items I did not check, which the orchestrator or a later phase must cover:
- The `entries()` cache's thread and lock details.
- Whether `tools/artists.py` loads by file path like `tools/ui_switch.py`.
- Whether `MIN_KEEP` 0.98 in `refresh_id_dir` shrinks a performer folder after `years` or `skip` edits.
- Whether the marker is written when a performer download keeps nothing.
- Whether `docs/UI.md` and other docs need updating.
- `test_ui_engine.py` 338 and 375-423, and `test_ui_app.py` and `test_ui_menus.py` footer interactions.
- The `validation.listing` hashes were not re-verified.

Checked and found sound:
- Spec and plan structure:
  - The spec has `release:` lines and a `test-file:` line (test/test_artists.py).
  - R1-R18 map to PLAN tasks T1-T8 plus Close, and the order is workable (T5 depends on T4).
  - The release list includes `timemachine/artists.py`. `setup.py` packages `timemachine`, so the new module ships. `package_data` is an explicit list, and the spec adds no data file that needs a new entry.
  - Brief rulings 1-12 are carried through. The memo answers A, a, a, a are reflected: JGB `identifier "jgb"` with two performers, `years` last `null`, four Osees `skip` identifiers, and set-break space-stripping.
  - GZ-D-044 (the footer span grows only to recorded years, never an empty year, and the Year knob stays bounded) matches what the owner agreed after the memo. `DateModel` and the knob bounds use `snapshot.years`, so `y` is always inside the span.
- Code facts:
  - The set-break claim holds. Only "Jerry Garcia Band" has spaces in `artist`, in 1468 CSV rows.
  - The Archivary facts hold: `get_all_tapes` and its `1.25 * total` loop, `download_ids` and the `.refresh` folder, the `refresh_id_dir` `MIN_KEEP` 0.98, and `store_metadata` writing only for new ids.
  - `load_current_tapes` filters on collection at about 2032 and 2037, so untagged performer items would be dropped. The spec's tagging with the artist id appended to `collection` fixes that.
  - `GDTape.artist` uses the colls index with a 100 fallback.
  - Theme precedence is override, then BANDS, then listed, then derived. There is no `set_listed` today, and the spec adds one.
  - `_hold_play` uses `theme.year_range(collection, self.bands) or (first_year, today.year)`.
  - Python 3.13 per docs/TECHSTACK.md, though `setup.py` still says `>=3.6`, so the annotations are no risk on the box.
- Bar arithmetic:
  - W=160, with bars at `x0 = 5 + int(i*150/n)`.
  - With a gap when `150//n >= 4` (n <= 37), the bar is at least 3 px wide.
  - Bottom row 124 and top row `125-h` gives h drawn rows. h=15 gives top row 110.
  - Triangle rows 105-107 (widths 7/5/3) leave rows 108-109 clear.
  - The dimmed colours `int(c*0.45)` are right: Dead (114,28,37) and neutral (109,109,106).
  - The chosen year is drawn as `max(3, h)` rows in AMBER.
- The nine redrawn pictures (S04a, S04b, S04b2, S04c, S04d, S04f, S04g, S04h, S15) are plausible. The six strips only crop reel regions, so they are unaffected. 68 screens plus 6 strips on disk equals 9 + 59 + 6.
- Validation rules:
  - No secret-store CLI.
  - No network. The no_network.py audit hook refuses non-local sockets, and V1 sets `GIT_ALLOW_PROTOCOL=file`.
  - No read of MASON_SESSION_STATE or secrets. Nothing copies, prints or sends session state.
  - V1 and V2 are `target_free` and reach no server.
  - All check files are .py (plus .json and .xml data), with no .mjs or .sh violation.
  - V2 is hash-only, with no git and no network. V1's git use is only `git --version` plus the tests' own file-remote fixtures.
  - The spec has a `release:` line.
  - Planted passes: V1 is `synthetic` with a one-line reason (no base output exists for new tests). The XML has 5113 testcases, which is 5097 base names plus 16 `test_rN_planted`. V2 is `base-output`.
  - Reporter and timing:
    - JUnit XML is judged, and the run id from `MASON_VALIDATION_RUN_ID` names the temp folder.
    - V1's `timeout_s` of 1260 with inner `PYTEST_LIMIT_S` 1200 is at least 3x the slower of the two timed runs (312 s gives 936, 328 s gives 984).
    - V2's 30 s limit is generous for hashing.
  - V1 requires no failures and no skips, a collected count of at least max(5097, collected), and no network attempts.
  - `MASON_RELEASES` is read, not pinned.
  - No fixture depends on git state without a remote or an ignored results folder.

Files: /Users/drayensor/dev/gizzstream/plans/artists/spec.md, /Users/drayensor/dev/gizzstream/plans/artists/PLAN.md, /Users/drayensor/dev/gizzstream/plans/artists/validation/plan.json, /Users/drayensor/dev/gizzstream/plans/artists/validation/v1-artists-tests-pass.py, /Users/drayensor/dev/gizzstream/test/test_fix_pack.py, /Users/drayensor/dev/gizzstream/test/test_ui_screens.py.


## Re-review

Re-review of plans/artists/fix-round-one.diff (static; I ran nothing).

There is nothing to raise. The diff resolves findings 1 and 3 to 6, and I found no new defect at medium confidence or higher.

Checks made:

- **Finding 1 (nine tests).** The count is right: six in `test/test_fix_pack.py` and three in `test/test_ui_screens.py`. I worked each new expectation against the geometry of spec 3.5 (W=160, bars at `x0 = 5 + int(i*150/n)`, `x1 = next-2` with a gap).
  - `test_year_footer_range__a_known_band_takes_its_table_range` (:964): a count in 1999 gives n=35. The last bar then runs x 150-153 with 154 black, and 1965 stays at x 5-7. This matches the new expectation.
  - `test_year_footer_range__an_unknown_band_takes_the_range_of_its_counts` (:977): the bars sit at x 5-33 and 125-153, so the dimmed accent at 5, 33, 125 and 153 is right.
  - `test_empty_year_bars` (:2192): 1977 is x 63-65, drawn 3 rows high. Every other year is 1 row high on row 124 only, so rows 122-123 are black.
  - `test_r4_the_bars_are_neutral_off_or_amber_and_their_heights_follow_the_shows` (:1323): with mx=4, `round(15*1/4)=4` and `round(15*2/4)=8`. The tallest bar is 15 rows.
  - `test_r4_a_footer_whose_shows_are_all_in_one_year_is_one_bar` (:2048): n=1 gives a bar over x 5-153 with its top at row 110 and row 109 black. In the `other` case y=1990 is outside the span, so there is no triangle and no amber. In the `own` case the triangle is on rows 105-107, so row 109 stays clear.
  - `test_r4_the_footer_does_not_move_when_the_dial_turns_to_a_date_of_another_band` (:1307): restricting `shape` to rows 110-124 is sound. Every shown year has h>=3, so the chosen-year height rule `max(3, h)` changes nothing between 1969 and 1970.
  - `test_r10_the_all_bands_footer_has_bars_of_mixed_height_and_the_current_year_amber` (:1801): reading columns on rows 110-124 keeps the triangle out.
  - The other two are `test_r4_the_bar_colour_is_the_neutral_one_whatever_the_shown_band` (:1338) and `test_r4_with_one_band_the_footer_is_the_one_of_today` (:1344). Both expectations are consistent with the dimmed colours.
  - The dimmed colours are exact. `int(c*0.45)` of (255,64,84) is (114,28,37), and of (244,244,236) is (109,109,106).
  - I grepped the test folder for other row 100-128 pixel reads. The playing-screen tests at `test/test_ui_screens.py` :927 and :936 do not touch the Dial footer. `test/test_fix_pack.py` :1300 has y outside the span, so no amber and equal footers still hold. :1786-1790 uses the same date for both samples, so its comparison still holds.
  - I could not confirm by static reading that the nine redrawn references leave `len({heights}) > 5` true in the S04g test. The build's T6 whole-file run covers that.

- **Finding 3 and the paging rule (3.2).** The rule is workable.
  - **It ends.** Continuing needs a raw identifier not seen before, and the set of identifiers is finite. A page with `count` 0 adds none. The `current_rows < 1.25 * total` bound stays. No usable date also stops it.
  - **It skips nothing kept.** The next date is the last usable raw date. The window is inclusive and already overlaps on equal dates, as the current code does. Items without a usable date are never kept (rule 2), so skipping them loses nothing.
  - **It is no worse than today** on a page full of one date: no new identifiers, so it stops.
  - It rests on the raw page being sorted by date, as the current loop does.
  - The spec's wording "seen in this call" does not say that identifiers filtered out count as seen. The test for R6 should include that case: a first page that is all filtered, then a new page. R6 already lists it.

- **The two accepted limits in 3.2 are described truthfully.**
  - **Nothing kept on a first download.** `store_metadata` writes only for stored items, so `n_tapes` is 0 and no marker is written (`timemachine/Archivary.py:2006-2009`). With no period file, `load_current_tapes` searches again at each start, as an empty collection does today.
  - **Known limit.** `stale_id_dirs` (:1942) returns only folders with period files and no `fields-v2` marker. `refresh_id_dir` (:153-173) compares `count_id_dir(old)` with the new count and applies `MIN_KEEP` 0.98. A finished first download writes the marker when `fresh`, so a later `skip` or `years` edit never starts a refresh. A hand-copied or cut-short folder with a narrowed entry can fail at every start. The old files stay and `load_current_tapes` filters them through `kept`, and moving the folder away cures it. The text is accurate. "Raw count" for the old folder is right in exactly that hand-copied case.

- **Findings 4 to 6.**
  - The spec now says the combined footer is used for any box with more than one band loaded (the two-band S04h and ALL BANDS). It carries that into R14.
  - The clamp is stated as a guard, tested only through the helper, in 3.5 and R15. Real centres run about 5..154, so a clamp of 3..156 cannot bind. This satisfies the brief's "clamped at both ends" through the helper.
  - The 2-to-1 row change for a year without shows is stated in the summary line and in 3.5. The memo's "1 px dark grey mark" already describes the new state.

- **Consistency.**
  - The diff matches PLAN T6 acceptance (nine tests, whole files run) and AMENDMENTS 16-20.
  - It does not contradict the brief (rulings at BRIEF.md:137-144 and :201-202).
  - It does not contradict the 3.3 `sys.modules` line or the 3.6 doc line.

Out of scope, noted only: MEMO.md:31 still holds the old "stretch the footer to include y" detail and the owner's question about it. 3.5 settles it as never widened to fit `y`, which fits GZ-D-044. The approval card should state that plainly. I did not open the card, so I did not check finding 6's "and on the card".

Files: /Users/drayensor/dev/gizzstream/plans/artists/fix-round-one.diff, /Users/drayensor/dev/gizzstream/plans/artists/spec.md, /Users/drayensor/dev/gizzstream/timemachine/Archivary.py, /Users/drayensor/dev/gizzstream/test/test_fix_pack.py, /Users/drayensor/dev/gizzstream/test/test_ui_screens.py.
