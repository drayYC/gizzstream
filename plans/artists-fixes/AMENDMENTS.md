# Amendments: artists-fixes

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and,
for a new path, its `release:` line for the owner to approve.

1. 2.1, R1 (architect decision, D-641). The Year knob uses `sorted(snap.years)` and bisect. A turn with too few
   show-years left stops at the last one. From an empty year, the next show-year in the direction turned counts as one
   step. At either end, nothing moves. No release line.
2. 2.2, R2 (memo 4a). On an empty date with one band, the band comes from `snap.artists.values()` and is passed as
   `ShowView.collection`. `_year_span` keeps its signature (pinned at test_artists.py:1688-1742). No release line.
3. 2.3, 2.5, R4, R5 (architect decision, D-642). Titles apply to every archive.org artist, per date, only when no tape
   of that artist and date has set data or scraped text. The first tape in date order whose title gives a line wins.
   Classic and Sonos get the line through the shared `venue()`. No release line.
4. 2.5, R4 (architect decision). Round brackets are dropped only for recording notes, so `(Reading, PA)` stays.
   `Unknown Venue` and `Unknown` give no venue. Month words within edit distance 2 count as dates (`Ocobter`). No
   release line.
5. 2.3 (architect decision). `title` is not added to `REQUIRED_KEYS`, so a folder downloaded before the refresh still
   loads. No release line.
6. 2.4, R8 (architect decision, D-643). An original with no `original` key is admitted only in `VBR MP3`, `MP3` or
   `Ogg Vorbis`, and only when the item has no lossless original. FLAC and Shorten tapes then stay identical with or
   without `PLAY_LOSSLESS`. `64Kbps MP3` and `320Kbps MP3` stay unplayable. No release line.
7. 2.11, R8 (architect decision). "Phish-shaped" means an etree item with FLAC originals, derived MP3 and Ogg, and
   several sets, because phish.in tapes never call `append_track`. The three FLAC-shaped pages are fetched once,
   read-only, in T6. `golden-tracks.json` is made by the base code in a scratch worktree. No release line.
8. 2.3, 2.9, R13 (architect decision, D-644). The start of a band is reported through a new `started` keyword. The
   pinned `progress(done, total, count)` shape stays (test_ui_app.py:3537), and the fake loaders are unchanged. Phish
   is reported as band 1, so 26 bands count to 26. No release line.
9. 2.3, R13 (memo 1a, D-644). The page size is a downloader parameter. Only the download the Collecting screen waits
   for uses 1,000; the refresh and the tool keep 10,000. No release line.
10. 2.9, R12, R13 (architect decision, D-644):
    - The renderer owns the 0.15 s stepping and keeps the record's angle in a `shared` key outside `anim.SCENES`.
    - Steps not yet shown are dropped when the Dial opens.
    - The whole panel is pushed when anything other than the angle changes.
    
    No release line.
11. 2.9, R13 (memo 2a, 3a). The window applies from 9 bands. `first = clamp(s - 3, 0, n - 7)`. The `+N` labels sit on
    the "First time only" line, which is centred for n ≥ 9 only. No release line.
12. 2.7, R9 (architect decision, D-645). Stop and Month set the model to the failed date and clear `loading` before
    they enter the Dial. Month then opens the menu with origin `dial`. A show already playing keeps playing. No
    release line.
13. 2.8, R10 (architect decision, D-646). `map_track` falls back to today's clamped index rule when the new list holds
    fewer occurrences. No release line.
14. 2.10, R14, PLAN T1 (architect decision). The reference tests compare tolerantly, so an exact SHA-256 list of the
    68 base pictures is pinned in `test/fixtures/artists_fixes/reference-sha256.json` before any change. No release
    line: `test/` is released.

Spec-review round one (`review-findings.md`), architect fixes:

15. 2.3, R13 (finding 1; replaces entry 9's "downloader parameter"). The page size is set per call, not on the
    downloader, because the waiting load and the refresh share one `self.downloader`. `get_all_tapes` and `_get_piece`
    gain `page_size=10000` and `on_page=None`. `load_current_tapes` forwards them only when given. `load_tapes` passes
    1,000 and a page callback only when `progress` is given, so classic and the refresh keep 10,000. No release line.
16. 2.3, 2.9, R13 (finding 2). `started(index, total, count, collection)` carries the count so the start post keeps it.
    `Archivary.__init__` reports Phish as band 1 itself and wraps the `GDArchive` callbacks (index + 1, Phish's count
    added, chosen total). The :520 lambda takes `loading=None` and posts a load-order list. `Collecting` and
    `screens.collecting` gain a last `order=()` that names band i, so the 3-field pins (test_ui_app.py:380,
    test_fix_pack.py:838, :2042) hold. Only the helper fake at test_ui_app.py:3532 gains `**kw`. No release line.
17. 2.4, R8 (finding 3). `append_track` gains `admit_original=False`, passed from `get_metadata`'s pre-pass. No
    `original` key is written to the file's dict (`GDTrack.__init__` sets `.original` from the name), so the cached
    page gains no new key. No release line.
18. 2.1, 2.7, R1, R9 (findings 4, 5). At the last show-year, `turn` returns before the `shownum` reset, so the date
    and show are kept. Stop and Month with `loading` None keep the model's date and show. No release line.
19. R14, PLAN T1 (finding 6; corrects entry 14's "68"). `reference-sha256.json` holds the 73 base PNGs under
    `test/reference/` other than S18: 67 screens and the 6 anim strips. This matches V2's "other 73". No release line.
20. R11, section 6, PLAN T2, T9 (finding 8). R11's bound stays the brief's 0.5 s, read as the best of 3 runs. The
    fix aims at 0.25 s. T9 records the suite's time against V1's `timeout_s`. No release line.
21. Section 3 human checks, section 6, PLAN T6, T7, T9 (finding 7). T6 finds H4's date (at most one scrape query and
    one item page, read-only) and proves the route with a `test_r9_` case. T6 and T7 produce the Brief's list 5 and 4
    numbers from `live/mp3-only.json` and `live/summary.txt`. T9 writes and checks H5's move-aside command. No
    release line.

Build decisions (Phase 5):

22. R12 (T1 engineer). R12 runs on a fake clock: "held" means no `step()` between the Spin blend and the Collecting post. Three tests, one per assertion. Reason: deterministic, fails for the stated reason. No release line.
23. R11 (T1 engineer). R11 asserts `len(tapes) >= 18000`; the second band's one record is dropped by the loader filter. The harness fake downloader takes `on_page=None, **kw`. Reason: stays valid when T2 adds per-call paging. No release line.
24. R14 (T1 engineer). The R14 SHA-256 tests (73 pins, per-file hashes, no stray PNG but S18, S03b, S03c) live in test_artists_fixes.py from T1. Before/after freeze numbers are written by hand to freeze-measure.txt. No release line.
25. 2.3, R11 (T2 engineer). Freeze fix: `short_holds()` lowers `sys.setswitchinterval` to 0.5 ms around `GDArchive.load_archive` and `reload_from_disk`, then restores it. Reason: naps in the loops made runs 16-50 s; the switch interval gave R11 best-of-3 0.21-0.26 s with the fastest load. No release line.
26. 2.3 (T2 engineer). `store_metadata` keeps `new_ids` as a set. Reason: the list scan was most of each page's store time; files written are identical. No release line.
27. 2.9 (T2 engineer). `timemachine/ui/screens.py` changed in T2 (not in PLAN's T2 file list) for `screens.collecting(..., order=())`, as amendment 16 places it. Already under the released `timemachine/ui/`. No release line.
28. 2.9, R12 (T3 engineer). The record angle is carried by the continued Collecting run's clock (`_TurningRun` convention); the walk state (`shown`, `moved`, `drawn`) sits in `shared["collecting"]`, outside `SCENES`. Reason: existing convention and exact; behaviour as entry 10. No release line.
29. 2.9 (T3 engineer). `screens.collecting_row(n, done)` gives first, step and count in view to both the drawing and the pushed box. Reason: they cannot disagree. No release line.
30. R14 (T3 engineer). Samples use `MANY`, the 26 ids of artists.json. test_fix_pack.py:1830 count pin 68 -> 70 (outside PLAN's T3 list, under released test/). `test_references_complete__the_names_are_the_61_and_6` keeps its name, because V1's base-cases file lists it. No release line.
31. 2.1, 2.10, R1 (T4 engineer). The parity helper `parity_turn` turns the model first and sets the reader's year knob to the model's landing year; month, day and show landing still come from the reader. Reason: spec 2.10 says year steps compare with the show-year rule; the year rule itself is checked by the `test_r1_` tests. No release line.
32. 2.2, R2 (T4 engineer). The empty-date band is `artists.values()[0][0]` inside `_post_dial`, only when `bands() == 1`. Reason: the same string `lookup` returns on show dates. No release line.
33. 2.7, R9 (T5 engineer). Stop and Month share `_leave_cant_play` (model to `loading.iso`/`shownum` when loading exists, `_cancel_load`, enter the Dial); `_cancel_load` keeps its rule, so a show already playing keeps playing. Reason: one path, spec 2.7. No release line.
34. 2.8, R10 (T5 engineer). `map_track` takes the k-th match in the new list, k counting the title in `old[:track]`, else the clamped index. No release line.
35. 2.10 (T5 engineer). test_ui_app.py :2520 renamed to `..._select_retries_stop_and_month_leave_a_knob_opens_the_dial_others_do_nothing`, since Stop and Month are no longer dead. V1's real run checks counts and its NAMED list only, so the rename is safe. No release line.
36. 2.4, R8 (T6 engineer). Third FLAC-shaped fixture is `gd1977-05-08.sbd.cube.87486.flac16` (one set, 10 tracks), not a multi-set page: none was among `live/` and the fetch limit was three. The lossless check reads originals with `source == "original"` only. No release line.
37. Section 3 H4, PLAN T6 (orchestrator). No date whose only tape has no audio was found within the one-query limit (the six Dead dates checked have 4-29 tapes). The plan's network limit is kept. H4's route in REPORT 6: 1984-10-18 (Grateful Dead), hold Select for the Tapes list, choose the AUDIENCE row naming `nak701-beach` (`gd84-10-18.nak701-beach.21131.sbeok.shnf`, only 64Kbps MP3 `.shn` files), which gives no track and reaches Couldn't play. H4's pass_when allows any route on purpose ("e.g."). `test_r9_a_tape_with_no_playable_audio_reaches_couldnt_play` proves it from the tape. No release line.
38. 2.5, R4 (T7 engineer). `title_place` names: the id, the id split at capitals, the entry name, the performers; a name ending in "band" also matches without it. A title equal to the identifier, or a single token holding a digit, gives no venue. Date form `2023 08 05` added (source: titles-GovtMule). Fuzzy month match is lazy and cached per word (adversarial bound). No release line.
39. 2.6 (T7 engineer). The `check` venue column is not truncated; `showdata` is loaded by path as `_gizzstream_showdata` and popped from `sys.modules` in `finally`. No release line.
40. 2.3 (T7 engineer). `GDTape.scraped_title` is capped at 200 characters; test_artists_fixes.py has an autouse fixture resetting the cached artist list. No release line.
41. 2.12, R15 (T8 engineer). CODEMAP counts assume the plans folder is committed (plans/ 539); T9 re-checks after the final commit. ARCHITECTURE.md does not name `fields-v2` outside history. One CODEMAP edit was made by a Python replace script, not Edit (flow rule); the diff is checkable. No release line.
42. 2.3, 2.5, R5, D-642 (orchestrator, code-review finding 2). Title precedence stays date-wide first: a scraped venue on any tape of a date beats every title on that date, and the per-artist title applies only when the date-wide line is empty. Reason: spec 2.3 step 2 says "as today" and R5 says a scraped venue on one tape beats a title on another; it is no change from base. Entry 3's "that artist" is read within that rule. A mixed-artist test pins it. No release line.
43. 2.4, R8 (Phase 6 engineer, code-review finding 7). A derived file listed before its original starts the track with no title (the BELL and PARK fixtures' derived files carry none). `append_track` is unchanged from base, so this is not a regression and stays out of this build; `..._either_listing_order` pins the title in original-first order only. Listed under Open findings. No release line.
44. 2.3 (Phase 6 engineer, finding 1). `short_holds` is re-entrant: a module lock and use counter; the first one in saves and sets 0.5 ms, the last one out restores. Reason: process-global setting, safe under any overlap. No release line.
45. R4 (Phase 6 engineer, finding 6). The live-titles test checks shape, not row counts; `expected` may be "" (a valid answer for some titles). No release line.
46. 2.4, R8 (Phase 9 engineer). The multi-set FLAC admission case is built in-test from the cube item (tracks 6-10 renamed to a second set, derived MP3 and Ogg kept); no new fixture and no network. Titles and numbers are pinned in original-first order only (finding 7 stays out). No release line.
47. R5 (Phase 9 engineer). No JGB set-break test: `set_breaks.csv` has no JGB rows, and a fixture would be invented data; the Dead-date test covers the rule. No release line.
48. R2, R4, R9, R13 (Phase 10 fix round). The re-hash test for S04c and S04d is deleted (the parity tests already draw and compare them); R13 gains the done=1 and short-order cases; the middle-dot test asserts a drawn box of at most 4 px (the font draws nothing for a missing character, so the orchestrator dropped the comparison with U+FFFE); the 1698 live titles are labelled a regression snapshot. golden-tracks.json was regenerated from 07a810b and is equal. No release line.
49. 2.12 (orchestrator). CODEMAP counts corrected to the files Close commits, REPORT.md included: root 818, plans/ 526, artists-fixes/ 46. Replaces entry 41's 539, which counted git-ignored files. No release line.
