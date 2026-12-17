# Review findings: best-tape spec and plan

## Round one

best-tape spec and plan review, Phase 3 round one. I did static reading only and ran nothing. The plain `git diff` was not needed. This is a spec/plan review with no diff.

1. MAJOR, high. spec.md:199-202 and R5 (spec.md:258). The 2016-05-23 expected winner (`.ccm4.flac16`) does not follow from the formula on the brief's table data. [fixed: real-record fixture gizz-table.json, route-back if winners differ (D-386)]
   - Computed: the only starred tape is ccm4 (4 stars, 4 reviews), so show_avg = 4.0. ccm4 weighted = (4*4 + 2*4)/6 = 4.0 exactly, and the unrated `kglw2016-05-23` gets show_avg = 4.0. That is an exact tie.
   - The tie-breaks (favourites, lossless, downloads) use fields the brief's table does not give. If they are equal, the last key is identifier ascending, and the bare `kglw2016-05-23` sorts before `...ccm4.flac16`, so the expected winner loses.
   - The spec says the fixtures come "from the brief's table", which has no format, downloads or favourites. It lists no fixture file for the Gizz table; only `titles.json` and `gd1977-05-08.json` are listed. The engineer would have to invent values or fetch real ones.
   - Fix: state the Gizz table fixtures (file and fields) in "Added". Either fetch the real records once, as for 1977-05-08, or pin the format, downloads and favourites values that make ccm4 win. Add the "stop and route back, no fudge term" rule that 1977-05-08 already has.
   - Winners I checked from the formula:
     - 2022-10-10: SBD wins; bootlegger has 2 starred reviews, under the 3 needed.
     - 2022-10-02: `kglw2022-10-02` 4.67 vs MC59 4.33 vs R07/schoeps 4.22, as the spec says.
     - 2024-08-30: bandcampbootlegger beats the WEBCAST.
     - 2024-09-01: SBD and MX tie at 3.5; `.SBD` wins on identifier.
     - 1977-05-08: cannot be computed until the fixture exists. The spec's route-back covers it.

2. MAJOR, medium. spec.md:185-193 (Rank contract, point 4, "same input in any order gives the same output"). `show_average` is a float mean over facts in input order. [fixed: fsum in identifier order, RANK_DIGITS 9, shuffle test (D-387)]
   - Input order comes from `os.listdir`, so the sum order can differ per box and the last bit of `show_avg` can differ.
   - Exact algebraic ties are common (several tapes with the same star rating). An unrated tape gets w = show_avg, while a rated tape with the same avg gets (n*avg + 2*sa)/(n+2). Those can differ by one ulp depending on order, which flips the order.
   - The 1.0-star override comparison has the same risk.
   - Fix: use `math.fsum` over values sorted by identifier, and compare `round(w, 9)` in the key and the override. Add a shuffled-input test with equal-rated tapes.

3. MAJOR, medium. spec.md:107-109 (`refresh_ids` swap and reload under `lock`). Failure after the swap is unspecified. [fixed: count_id_dir before swap, keep .old until reload succeeds, unswap on failure (D-388, D-390)]
   - `reload_from_disk()` first empties `self.tapes`, then calls `load_archive`. If that raises (a malformed record; `load_current_tapes` reads `addeddate` and `collection` by direct key), the archive is left empty under the lock. The folder is already replaced, so the old files are gone and the box has no shows until restart.
   - A failing `swap_id_dir` (second rename) in the same process also leaves `id_dir` missing, with no `recover_id_dir` call.
   - Fix: before the swap, have `refresh_id_dir` parse the new folder (JSON loads, required keys present). Wrap swap and reload in try/except. On failure, call `recover_id_dir`, keep the old tape objects, and log `id refresh failed`. Build the new tapes first and assign them only on success. Add an R7 test for this.

4. MINOR, medium. spec.md:107-109. A weak completeness check. [fixed: 98% of old count, MIN_KEEP (D-389)]
   - Completeness is only "has every period file the old folder has, and holds a tape". A period file that is truncated (the paging loop ends early on `n_tapes_added == 0`) passes.
   - Fix: also require the new tape count to be at least about 95% of the old count, or equal to the scrape `total`.

5. MINOR, medium. spec.md:96. `recover_id_dir` only handles "id_dir missing and .old present". A crash after `tmp -> id_dir` and before `.old` is removed leaves `.old` on the card forever, and nothing cleans it (`refresh_id_dir` removes only `.refresh`). Fix: `recover_id_dir` also removes `.old` when `id_dir` exists and carries the marker. [fixed: recover removes .old when marker present (D-391)]

6. MINOR, medium. spec.md:107-109, 239-243. The refresh swaps and reloads about 17,000 tapes twice under `archive_lock`, with no "not playing" gate. [fixed: swap waits only while playing, as check_for_updates does (D-392)]
   - The updater is gated by `check_for_updates` (not playing). `_do_play` and `_do_facts` take the same lock, so a Play pressed during the reload on a Pi stalls for the whole reload.
   - Fix: defer the swap while `_play_state` is playing or paused (retry later, the folder stays stale). Otherwise record it as an accepted residual and measure the lock time on the box.

7. MINOR, medium. spec.md:73-74 vs Ruling 2.2. Contradiction. The spec says words match on word boundaries and identifier tokens split on `.`, `-`, `_`. Ruling 2 needs `matrix`/`mtx` together with `sbd` "in a token", as in `ck950sbd.matrix` (the table row `kglw2016-05-06.ck950sbd.matrix.tds.flac24`). `ck950sbd` has no word boundary before `sbd`, so strict boundaries miss MATRIX there. Fix: say that the identifier-token check for a board word is a substring test inside a token, while source-text words use boundaries (so `Audacity` stays non-AUD). Name `ck950sbd` in the edge rows. [fixed: sbd substring inside identifier token; edge rows (D-393)]

8. MINOR, high. spec.md:292-293 (R16) and PLAN T6. "`git diff` has no Relisten" will always fail. The build branch diff contains `plans/best-tape/BRIEF.md` and `spec.md`, which say "Relisten" many times. A search of timemachine/, docs/, test/ and tools/ today finds none. Fix: scope the grep to the `release:` paths (`timemachine/ docs/ README.md agents/IMPLEMENTATION.md test/ tools/`), excluding `plans/`. [fixed: grep scoped to release paths (D-395)]

9. MINOR, medium. spec.md:168 (test_ui_screens edits). `test_ui_screens` requires every screen name to appear in a docstring in `screens.py` (discovery-ui:562-565, about `:562-565`). The spec does not say to add `S08b-tape-list-stars` to the `tape_list` or `main_menu` docstring. Fix: add it to the Modified item for `screens.py`. [fixed]

10. MINOR, medium. spec.md:123 and 280 (R11). The brief asks for S08b with selected and unselected rows at 0, 3.5 and 5 stars. The spec selects only the 3.5 row, with 5 and 0 unselected, so there is no selected 5-star or 0-star drawing. The "none" row relies on the existing S08. Fix: add a second reference (S08c), or make the S08b rows cover selected 0 and 5, or say that the colour rule is the same and the single selected case is enough. [fixed: S08c and S08d references added (D-394)]

11. MINOR, high. spec.md:33-34. The text says "Decisions D-359..D-380", but AMENDMENTS runs to D-385 plus GZ-D-027. Fix the range. [fixed]

12. Items for the approval card (owner-level choices, not for the architect to settle). [rejected: owner-level route-backs stay on the card with defaults]
    - RB4: the brief says "dropping the city when the venue already contains it", and the spec reads this as whole-word. The pinned `ExploreAsheville.com Arena, Asheville, NC` follows from that reading, but a literal reading would drop the city.
    - RB5: stars round to the nearest half, so 4.67 shows 4.5.
    - RB1: the lossless tie-break is output-independent.
    - Ruling 3 stays literal: the override applies only against the top tier (RB3).

Traced with no gap:
- Rulings 1-11 and every Validation bullet map to R1-R16 and a named test file.
- Classification: all 25 table rows are covered (R2 says 25, parametrised).
- Venue: the pinned samples all follow from the specified `clean_place` and `place` rules. I computed Asheville, Brown's Island, Bonnaroo, Indy and the Greek trio.
- Traps handled:
  - Import rules: `ALLOWED_IMPORTS` widened, R14.
  - Prebuild cache key: `text_key` adds `mtx`.
  - `_facts` shape kept: a parallel `_rows` dict.
  - `_ids` suffix: `.refresh` and `.old` do not end in `_ids`.
  - `collection=` and `period_func` passed for the renamed folder.
  - Download outside the lock, swap inside it.
  - Snapshot rebuild via the `_refreshed` counter in `_idle`.
  - Refresh runs without an updater.
  - 60 s request timeout.
  - Attribute names `source_text`, `scraped_venue`, `scraped_city`, `place` (no shadowing).
  - Jack built once.
  - Saved-room check via `default_saved_room`.
  - Stop-aware wait.
  - ReDoS bound extended to `clean_place` and `classify`; stored source text is capped at 200 characters.
  - Counts: SCREEN_NAMES 59, lines 65.
  - Pinned rows that change: the `gd1977-05-08.mp3` row and the `SOURCES` tests.
- Scope: the delta stays inside the `release:` lines and per-file limits.
  - `sonos.py` changes only the `_send_load` title.
  - `Archivary.py` changes only the score, fields, refresh and venue. The Phish/local/Plex classes and `BaseArchive` are untouched. `GDArchive.get_tape_dates` is an override.
  - Classic gets the pick and venue through `Archivary.py` only (`resort_tape_date`, `best_tape`).
  - A search for "Relisten" in the shipped trees returns nothing.
- PLAN: waves are valid. T2 and T3 share no files, and T4 depends on both. Every task has an acceptance check. RB1-RB5 defaults match the rulings.
- Human checks H1-H5 match the brief's text and table.
  - H1 uses `sudo journalctl` (D-384). `-b` works because Menu > Restart reboots the Pi.
  - Ethernet columns match.
  - The pass_when lines match the brief.

Validation plan (`plans/best-tape/validation/`):
- No secret-store CLI calls. No network beyond the plugin's refusal hook. The check is `target_free`, and `no_network.py` is a byte copy of wifi-setup's (same sha256 `a806a86d...` in the listing).
- Reads: the repo plus the venv interpreter at `~/.venvs/gizzstream/bin/python` (an exec and existence check; wifi-setup precedent). It runs pytest with HOME and TMPDIR set to a temp folder named with `MASON_VALIDATION_RUN_ID`, and nothing reads or copies session state. Check files are .py/.json/.xml.
- The planted pass is a base-output capture with 3076 tests (3046 plus 30), 0 failures, 0 skipped, and `test.test_showdata`, `test.test_best_tape` and `test.test_best_tape_app` classnames present.
- The timing follows the 3x rule: base runs of 191 s and 169 s give 573, and the pytest limit is 610 with `timeout_s` 640.
- V1 checks only names and results ("tests free", as the brief mandates), so the behaviour is proved by the test review, not V1. That is not a blocker.
- No git-dependent fixture of its own. The existing updater tests are held to `GIT_ALLOW_PROTOCOL=file`.
- The `release:` check is not in V1, so no pinned copy of `MASON_RELEASES` exists.
- I could not verify the `validationSha256` front-matter pin without a shell. The orchestrator should confirm it.

Verdict: PASS (no blockers). Findings 1-3 should be fixed in the spec before the owner approves.

## Re-review

Phase 3 re-review of the fix diff (spec blob 47d6f0e8 to 0d6ad3a5). This was static reading only and I ran nothing. I also read the current spec.md, PLAN.md, AMENDMENTS.md D-386..D-395 and the validation folder.

MAJOR 1 (fixtures and the 2016-05-23 tie): resolved. The fix adds gizz-table.json with the real records of each expected-winner date. The tie is stated on the brief's numbers. A route-back rule with no fudge term applies. R5 and PLAN T2 match.

MAJOR 2 (float determinism): resolved. The fix uses fsum in identifier order, `RANK_DIGITS = 9` on every compared float, and the override threshold rounded. R3 adds the shuffle test.

MAJOR 3 (failure after the swap): the design is right (check before the swap, keep `.old`, `unswap_id_dir`, `drop_old_id_dir`, `recover_id_dir`). The `reload_from_disk` description does not hold against the real code, so finding 1 below is a blocker.

Findings:

1. BLOCKER, high. spec.md:124-127 (`GDArchive.reload_from_disk`), with D-390 and R7's "same objects as before". [fixed: reload_from_disk builds from id files via date_order, assigns last (D-396); not re-reviewed]
   - The spec says `reload_from_disk` builds the tapes with `load_tapes(False, False)` "into a local list" and then assigns `tapes`/`tape_dates`/`dates` together. The real code does not allow that.
   - `IA load_tapes` (Archivary.py:1832-1835) returns the existing `self.tapes` unchanged when `all_tapes_count == 0` and `self.tapes` is non-empty. A reload with `with_latest=False` always has a count of 0. If `self.tapes` is not emptied first, the reload returns the old tapes and the refresh does nothing.
   - If it is emptied first, as in round one, the box is left with no shows when a later step fails.
   - Even on the path that does build new tapes, `load_tapes` assigns `self.tapes` itself at line 1834.
   - `get_tape_dates` (Archivary.py:454-474, and the spec's GDArchive override) reads `self.tapes` and assigns `self.tape_dates`.
   - So "an exception leaves all three the same objects" cannot be met with those two calls. An R7 test of it would fail, or it would pass only because `load_tapes` is faked.
   - Fix: say how it is built. Either construct the new list directly (`load_current_tapes` per `idpath` entry, then `GDTape(...)`), or save the three objects, set `self.tapes = []`, call, and restore them in a `finally` on any exception. Give the ranking step a `tapes` parameter, or have it return the dict without assigning. Name the real `load_tapes` early return in the spec so the engineer cannot miss it.

2. MINOR, medium. spec.md:276-279 (swap gate). [fixed: ready() re-checked under the lock (D-397)]
   - `ready()` is checked before `lock` is taken. A Play pressed between the check and the swap runs `_do_play` behind the lock, so it stalls for the whole reload. That is the stall the gate was meant to prevent.
   - D-392 matches the brief's "the way a found update does today", because `check_for_updates` also gates on `PLAYING` only. The remaining gap is the check being outside the lock.
   - Fix: re-check `ready()` once after taking `lock` and before swapping. If it is False, release the lock and go back to waiting. Or record the race as accepted.

3. MINOR, medium. spec.md:281-283 (step 4) and spec.md:110-111 (`unswap_id_dir`). [fixed: unswap every downloaded folder in reverse, always drop .refresh (D-398)]
   - "`unswap_id_dir` each swapped folder" is ambiguous when the failure is the second rename. That folder is half-swapped, with `id_dir` missing and `.old` present.
   - Fix: say that step 4 calls `unswap_id_dir` on every folder step 3 attempted, including the one that raised. It is a no-op when there is no `.old`. Also say that removing a leftover `.refresh` runs even when there is no `.old`.

4. MINOR, medium. spec.md:113-115 (`recover_id_dir`). [fixed: crash-safe unswap via .failed aside (D-399, D-400)]
   - If the process crashes during `unswap_id_dir` after the new folder has been renamed to `id_dir` and before `.old` is restored, the folder is marked and `.old` exists. `recover_id_dir` then deletes `.old` and keeps the new folder that failed the reload.
   - The next boot would load that folder. The `count_id_dir` check makes this unlikely to be unsafe, but it is a path where the "rolled back" claim fails.
   - Fix: accept it and say so, or have `unswap` first rename `id_dir` aside and delete it only after the restore.

Checks that came out clean:
- **S08c/S08d counts:** 58 to 61 names and 64 to 67 lines agree across the TLDR, Added, Modified, docs (CODEMAP 67), R11 and PLAN T3 (61 names / 67 lines). Nothing still says 59 or 65.
- **Decision range:** the spec line 34-35 range (D-359..D-385, GZ-D-027, D-386..D-395) matches AMENDMENTS.
- **Rulings and release lines:** nothing in the fix touches Rulings 1-11 or the `release:` lines. The new files are under `test/`. No Relisten mention was added, and R16's grep is scoped to the release paths.
- **Validation plan:** no file in `plans/best-tape/validation/` changed. V1 `REQUIRED` is still `test_best_tape`, `test_showdata`, `test_best_tape_app`. The pytest limit is 610 and `timeout_s` is 640.
- **Crash points:**
  - Crash between the two renames: `recover_id_dir` restores `.old`, and the next boot's `refresh_id_dir` removes the `.refresh` folder.
  - Crash after the swap: `.old` is removed once the marked folder is present.
  - Unmarked folder with `.old` beside it: left alone with a warning.
  - These are covered apart from finding 4.
- **D-387 rounding:** a tie that falls exactly on a 9-digit rounding boundary is theoretically possible, but I rate it low and did not report it.

Verdict: CHANGES-REQUESTED (1 blocker: finding 1, `reload_from_disk` cannot be built as specified, so the failure-after-swap fix does not yet hold).
