# Review findings: artists-fixes

## Round one (spec blob 379adcfb)

VERDICT: PASS (no blockers). Seven minor or major findings below; none blocks approval.

Validation plan (coding-flow Phase 3 item 5): no findings. V1 and V2 are target_free .py scripts with .json data files only.
- No secret-store CLI call, no network except V1's local audit hook (`no_network.py`), and no read of update.sh.
- Reads outside the repo are limited to the venv interpreter path and MASON_SESSION_STATE. Nothing copies or prints session state.
- V1 sets HOME and TMPDIR inside a folder named with MASON_VALIDATION_RUN_ID. It uses a whitelisted env, a JUnit XML reporter, and prints the first error line.
- V2 reads git blobs at BASE 07a810b with `git ls-tree`. It uses no fixture repo, so the fixture-remote rule does not apply.
- Planted passes are `from: base-output`, built from the real base capture (5313 collected, none failed or skipped).
- `timeout_s` 1020 and PYTEST_LIMIT_S 960 are both at least 3 times the slower base run of 307 s (so 921). The base time excludes the new tests, so the margin is thin (finding 8).
- The spec has `release:` lines. V1's named tests exist in the repo (test_artists.py:1917, test_harness.py:107, test_showdata.py:561, test_ui_screens.py:1901 and :589, test_ui_app.py:3537). Both checks match the requirements they prove.

Findings:

1. MAJOR, medium. Spec 2.3, `IATapeDownloader` page size. The spec says the downloader "takes the page size as a parameter, default 10,000".
   - The waiting load (`load_current_tapes`, timemachine/Archivary.py:2044) and the refresh (`download_ids`, :1983) share one `self.downloader`. A constructor parameter would also push the refresh to 1,000, which breaks R13 ("refresh asks 10,000").
   - Fix: make the page size a per-call argument to `get_all_tapes` (the paging loop is at :971-990). Name the plumbing:
     - the page callback goes from `load_current_tapes` to `load_tapes`'s progress (:2097, :2115);
     - `started` goes through `Archivary.__init__` (:296-382), `GDArchive.__init__`, `load_archive` and `load_tapes`;
     - Phish as band 1 is set in `Archivary.__init__`, where `PhishinArchive` is built before `GDArchive` and gets no progress today. [fixed: page size and on_page per call to get_all_tapes/_get_piece; refresh keeps 10,000; started plumbed through Archivary/GDArchive/load_archive (2.3)]

2. MINOR, medium. Spec 2.3 and 2.9, progress and `Collecting`.
   - The progress lambda at timemachine/ui/app.py:520 takes exactly 3 arguments (`done, total, count`). The 4-argument handler (`loading=`) and the new `started` callback need that lambda and `App._receive` (:369-370) updated.
   - The `Collecting` field change breaks the equality at test/test_ui_app.py:380. The pinned `[(1,3,2),(2,3,2),(3,3,4)]` at :3525-3541 and the `on_collecting(("GratefulDead",),1,3)` calls at test_fix_pack.py:838 and :2042 need an explicit note.
   - Fix: list these pinned tests as updated or kept, and state the lambda change. [fixed: lambda takes loading=None, order=() field, pinned tests listed as kept (2.9, 2.10)]

3. MINOR, medium. Spec 2.4, MP3-only admission in `append_track` (Archivary.py:2375-2395).
   - `GDTrack.__init__` (:2538-2539) already sets `self.original` for source "original". Setting `original` on the shared dict would be written back into the cache by `write_metadata(page_meta)` (:2359).
   - `append_track` returns early at :2376 when a file has no `original` key, and its signature is `(tdict, orig_titles, orig_tracks)`. The spec does not say how the pre-pass lossless flag reaches it.
   - Fix: use a copy of the dict, not `page_meta`. State how the flag is passed (an extra argument or an attribute). Say how tests that call `append_track` directly are kept working. [fixed: append_track admit_original=False from the pre-pass; no key written to the cached dict (2.4)]

4. MINOR, medium. Spec 2.1, year knob.
   - Spec 2.1 says "nothing changes: same date, same show" at the ends. But `turn` (timemachine/ui/adapters.py:127) resets `shownum = 0` at :138 on every turn.
   - The spec says the show-year step is in the "year branch only (:196-201)", but the clamp at :133-134 runs before it.
   - Fix: say whether `shownum` is kept or reset at the ends, and which line does the show-year step (before :134 or inside :196). [fixed: year step replaces the clamp at :134; ends return before the shownum reset (2.1)]

5. MINOR, medium. Spec 2.7, Stop handler.
   - It uses `loading.iso` and `loading.shownum` unguarded. `_cant_play` (states.py:834-839) guards `self.loading` being None.
   - Fix: state the None fallback (use the model's date).
   - The pinned test at test_ui_app.py:2520-2539 asserts the old hint text and a dead-button loop that includes stop and month. The spec names it for update; keep that. [fixed: loading None keeps the model's date and show (2.7, D-645)]

6. MINOR, medium. R14 and `reference-sha256.json` say "68 PNGs" and "every reference PNG". test/reference holds 74 PNGs (68 screens plus 6 anim strips: A1, A2, A3, A12, A13, A14), and the spec's "73 base references" in V2 is 74 minus S18.
   - Fix: say whether the 6 anim strips are in the SHA list. V2 covers them either way. [fixed: SHA list is 73 entries, all base PNGs but S18 (R14, T1)]

7. MINOR, medium. Brief list 4 (refresh time for 26 folders, or an estimate from the request count) and list 5 (how many MP3-only recordings are now playable) are listed as served in T7 and T6. No acceptance step produces them, and R6's test covers only the one-time refresh.
   - H4's route (a date whose only tape has no playable audio) has no plan task to confirm it exists before the owner run. The H5 move-aside command is only a Close item.
   - Fix: add both numbers to T6 and T7 acceptance. Add a find-and-verify step for H4's date. [fixed: T6 produces list 5 and proves H4's date; T7 produces list 4; T9 H5 commands]

8. MINOR, low. R11's 0.5 s stall bound is timing-based and "on the Mac" only. It may flake under V1's full-suite load, and V1's timeout margin is thin because the base time excludes the new tests.
   - Fix: use best-of-N as PLAN T1 does, and allow a generous margin. [fixed: best of 3 runs, aim 0.25 s; T9 stops for re-pin if suite > 340 s (R11, T2, T9)]

9. MINOR, low. Spec 2.10 does not list test/ui_samples.py:197 (sample S18). Its hint text ends with a period ("Press SELECT to try again.") and differs from states.py. Redrawing S18 needs the sample text aligned with the new hint. PLAN T5 covers the redraw, but 2.10 should name the samples file. [fixed: ui_samples.py S18 named in 2.10; T5 checks it]

Confirmed OK:
- Line refs checked against source: adapters :127/:196-201, states :674/:834-839/:1907/:1436, app :167-173/:821/:1184-1202, Archivary :114/:120/:842-859/:1958/:2171-2173/:2213-2215/:2397-2423.
- test_ui_app :380/:2520-2533/:3476/:3483/:3517 and docs/UI.md:850 match.
- The FIELDS pin (test_artists.py:1201), the `check` pins (:1163-1191) and test_showdata :556-568 are real and listed.
- The marker tests use `A.FIELDS_MARKER`, so the `fields-v3` rename does not break them. test_best_tape.py:45-48 pins "venue" and "coverage" in the scrape fields, and adding `title` keeps it passing.
- The out-of-scope checks match spec section 4.

Not read: discovery-notes*.md, the live/ folder, architect-memo-report.md.


## Re-review (fix diff 379adcfb..a63e271d)

Re-review of the spec-review fix (artists-fixes). I had no shell, so I could not run `git diff`. I read the fixed `plans/artists-fixes/spec.md`, `PLAN.md` and `AMENDMENTS.md` 15-21 whole and checked them against the real source and tests. I did not open `update.sh` or any secret file.

Verdict: PASS. Finding 1 (the MAJOR) is resolved, and I found no new blocker or major.

Per finding:
- **Finding 1 (MAJOR): resolved.**
  - `self.downloader` is shared by `load_current_tapes` (timemachine/Archivary.py:2044, :2053) and `download_ids` (:1983-1990).
  - The page size is hard-coded as `"count": "10000"` in `IATapeDownloader.parms` (:865).
  - Making it a per-call argument to `get_all_tapes` (:918) and `_get_piece` (:1047) is the right shape.
  - `download_ids` and `with_latest` (:2106) pass no value, so the refresh keeps 10,000.
  - `load_tapes` passes 1,000 only when `progress` is given. That matches memo 1a ("only for the downloads the Collecting screen waits for") and R13.
  - The year split at :945 does not break `test_best_tape.py:226`, whose fake takes `*a, **kw`.
  - The fake at `test_best_tape.py:662` is untouched, because the arguments are forwarded only when given.
  - The only test fake that needs `**kw` is the helper at `test_ui_app.py:3532`, and the spec says so.
- **Finding 2: resolved.**
  - The lambda at `app.py:520` takes `loading=None`, and `_receive` (:369-370) passes the extra field on.
  - `Collecting` is a frozen dataclass with `order=()` last, so the equality at `test_ui_app.py:380` and the calls at `test_fix_pack.py:838` and `:2042` hold.
  - `test_artists.py:1603` calls `default_archive(None)` with a fake `Archivary` that takes `**kw`. Adding a `started=` keyword does not break it.
- **Finding 3: resolved.** `append_track` is only called from `get_metadata` (:2343), and no test calls it directly. `admit_original=False` keeps the old behaviour. `GDTrack.__init__` (:2538-2539) already sets `.original` from the name, so no key is written to the cached dict. The join works whichever file is listed first, because `append_track` matches on `orig == t.original` and `add_file` re-sorts.
- **Finding 4: resolved in substance.** The year step replaces the clamp at :134, and the end case returns before the `shownum` reset. The line numbers are off (see 1).
- **Finding 5: resolved.** `_enter("dial")` runs before `_menu_open`, so the menu's origin is the Dial (`_menu_open` reads `self.state`). With `loading` None the model's date is kept, matching `_cant_play` at :835. `_cancel_load` after `set_date` mirrors `_travel_stop`.
- **Finding 6: resolved.** `test/reference/` holds 74 PNGs (68 screens, 6 strips). 74 minus S18 is 73, which is 67 screens plus 6 strips, and this agrees across R14, T1, amendment 19 and V2.
- **Finding 7: resolved.** T6, T7 and T9 now produce the list 4 and list 5 numbers, H4's date and H5's commands.
- **Finding 8: resolved.** R11 is best of 3, and T9 has a re-pin trigger at 340 s.
- **Finding 9: resolved.** `test/ui_samples.py:197` is named in 2.10, and T5 checks its hint.

Checks for new problems:
- **Pinned validation plan:** no conflict.
  - The `validationSha256` (9860863b…) and `briefSha256` (e9d53104…) match `coding-flow-state.md`.
  - The `release:`, `Ungated:`, `test-file:`, `size:` and `build-type:` control lines are intact. No new column-0 control line was added.
  - V1's named tests all still exist and are kept: `test_date_parity__progress_is_called_after_each_collection` and `test_year_knob_into_empty_year_keeps_month_and_day`.
  - `timeout_s` and the V2 numbers (73 other references) agree with the spec.
- **BRIEF and MEMO:** memo 1a (1,000-record pages for the waiting load only), 2a, 3a and 4a are all honoured. Nothing contradicts "As recommended".
- **Pinned tests:** none broken that the spec does not list.

Findings:

1. MINOR, high. `plans/artists-fixes/spec.md:60-61` (section 2.1). The line references `:136-138` are wrong in `adapters.py`. :136 is the `raise ValueError(part)`. The statements to run or skip are :137-140 (`previous`, `shownum = 0`, `_update`, `_skip_empty_dates`). Fix: write "returns before :137" and "otherwise :137-140 run as today". Round one's finding 4 cited :138 for the `shownum` reset, and the fix kept the range one line off.

2. MINOR, medium. `spec.md:101-102` (section 2.3). `_get_piece` is said to gain `on_page` too. The callback runs after a page is stored, which happens in `get_all_tapes` (:967 and :988). `_get_piece` only needs `page_size`, which it uses in `parms["count"]` (:865 and :1051). Fix: say `_get_piece` gains `page_size` only. Otherwise an engineer adds a dead parameter.

3. MINOR, medium. `spec.md:113-117` (section 2.3). The Phish wrapper "uses the chosen total". The spec does not say what happens in these cases:
   - `PhishinArchive` construction fails (`Archivary.py:326-329`, swallowed);
   - `local_mode >= 3`, which skips Phish and IA;
   - `Local_` or `Plex_` collections are chosen, which are never reported.
   
   `done` would then never reach `total`, so the x/N counter would stop short of N. Fix: define the total as the number of bands that actually report (Phish only if it was built, plus `len(idpath)`). A note that the counter is cosmetic would also do.

No other findings above the bar.
