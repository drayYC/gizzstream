# Amendments: best-tape

Memo: none (the brief's Rulings 1-11 settle every behaviour-level choice; the rest are spec route-backs RB1-RB5). Decisions continue the global series (last D-358). Next durable UI decision: GZ-D-027 (last GZ-D-026, `docs/UI.md`).

## Owner rulings
- No Relisten credit (owner, typed Dec 16, relayed by the orchestrator during Phase 2). The brief's "credits it in `docs/UI.md`" is dropped: no credit section and no Relisten mention in `docs/UI.md` or anywhere else in the shipped docs. The idea (soundboard first, weighted rating) stays as the brief's Rulings 2-3 specify. Carried in the spec as a deviation from the brief; R16 checks it.
- Ruling 3 correction (owner, typed Dec 16, relayed by the orchestrator before approval): the weighted rating uses a fixed prior of 3.5, not the show average: `weighted = (n*avg + 2*3.5) / (n + 2)`, `n = 0` for a tape without starred reviews. So 2016-05-23 picks `kglw2016-05-23.ccm4.flac16` with no tie (23/6 ≈ 3.83 vs 3.5); the other expected winners stay as in the brief. Spec: `PRIOR_STARS = 3.5`, `PRIOR_WEIGHT = 2`, `weighted(f)` per tape, `show_average` removed; carried under the spec's deviation paragraph. Supersedes D-387's show-average part.

## Decisions made (Phase 2, architect)
- D-359. One new stdlib-only module `timemachine/showdata.py` holds the classifier, ranking, stars, venue chooser and title cleaner; callers pass plain values. Reason: one rule set for classic, gizz and Sonos, testable without tapes, network or config.
- D-360. `one_line` moves to `showdata`; `ui/text.py` keeps the name as an alias. Reason: `clean_track` needs it and `showdata` must not import `ui`.
- D-361. A tape's kind is worked out in `GDTape.__init__` from the stored fields, not stored as a new file field; score facts are cached per tape and per metadata state. Reason: old files keep loading (Ruling 1); scoring runs twice per tape per load today (discovery 4).
- D-362. `compute_score` stays, returning `showdata.solo_score`. Reason: `cloud_server/app.py:124` and `__repr__` call it; it is out of scope.
- D-363. A record without `avg_rating`/`num_reviews` reads as 0 / 0 (unrated), replacing 2 / 1. Reason: Ruling 3 "a tape with no stars"; the old default posed as a 2-star review.
- D-364. Ranking is a `GDArchive.get_tape_dates` override; `BaseArchive` is unchanged. Reason: other archives (Phish.in, local, Plex) are out of scope.
- D-365. The date's venue line is computed once per date at ranking time and stored on each tape as `place`. Reason: `venue()` is called per screen and must stay cheap; one line per date (Ruling 7).
- D-366. Refresh helpers are module functions (`ids_current`, `refresh_id_dir`, `swap_id_dir`, `recover_id_dir`), temp folder `<C>_ids.refresh`, marker file `fields-v2`; fresh full downloads also write the marker. Reason: testable on tmp folders without an archive; a crash mid-swap is recoverable at the next load.
- D-367. `get_all_tapes` gains `period_func=None, timeout=None`, and its date-range recursion passes `collection`, `period_func`, `timeout` through. Reason: discovery trap: the recursion drops `collection`, and the temp folder name would give the wrong collection and period rule.
- D-368. Refresh HTTP pieces time out after 60 s; other callers unchanged. Reason: a background job must not hang forever on a dead socket.
- D-369. Downloads run outside `archive_lock`; the swap and reload run under it. Reason: the box stays usable for the minutes a download takes; readers never see half a folder.
- D-370. The refresh runs on a daemon thread `ui-refresh`; a failure is logged and never ends the app; `_idle` rebuilds the snapshot when a counter changes, as after an update. Reason: Ruling 9 "boot never waits"; same rebuild path as the updater.
- D-371. `ui-player` waits on a `_net` event set by `ui-loader` after the IP post, with no upper bound, in slices that end on stop. Reason: the loader needs the network too, so a bound adds nothing; stop must stay prompt.
- D-372. `App` gets `saved_room`, `find_player`, `refresh_ids` kwargs; with `make_player` injected and no `saved_room`, the room reads as "" so today's path runs. Reason: existing `make_app` tests stay unchanged; `main()` passes the real functions.
- D-373. Each of the 3 tries is padded to 10 s with `_stop.wait`; the jack is built once, after the last miss. Reason: Ruling 6; discovery found the jack was built on every miss.
- D-374. The FLAC chip reads `PlayerAdapter.lossless()`: Sonos only, every queued URL typed `audio/flac` by `sonos.MIME_TYPES`. Reason: Ruling 5 "FLAC actually queued"; no change to format selection.
- D-375. Stars are 5 polygons drawn in `main_menu` from `RowView.stars`/`reviews`; rows come from `App._rows`, filled in `_do_facts` beside `_facts`. Reason: the font has no reliable star glyph; facts are already gathered there off the controller thread.
- D-376. `ui/text.py` may import `timemachine.showdata`; the two import-bound tests are widened for that one pair. Reason: discovery 1; `clean_track` and the kind names live in `showdata`.
- D-377. Sonos queue titles use the 1-based track index from `source.tracks()` by identity, else the show position. Reason: "Track n" must name the same number the screen shows.
- D-378. Fixture data (`titles.json`, `gd1977-05-08.json`) is fetched once on the Mac by the engineer; no fetch script is committed. Reason: tests stay offline; one-time data needs no tool.
- D-379. The owner ruling's "no Relisten mention" is applied to code and comments too, not only docs. Reason: one plain check (`git diff` grep) and no half-credit left in source.
- D-380. Title rules run in a fixed order: bare file code or identifier -> `Track n`; edge codes, durations, websites; bracket notes and trailing source words; empty -> `Track n`. Musical brackets and `>`/`->` stay. Reason: Ruling 8; a fixed order makes the pinned pairs stable.
- D-381. V1's REQUIRED is the three new test modules (`test_best_tape`, `test_showdata`, `test_best_tape_app`); `test_ui_screens`/`test_ui_app` exist at the base and are covered by "nothing failed". Reason: a required module must be absent at the base for the before side to fail on it.
- D-382. Pytest limit stays 610 s (`timeout_s` 640): base timed twice through the V1 script at 811c629, 191 s and 169 s (3 x 191 = 573), rounded up to wifi-setup's 610 for the tests this build adds. Reason: the 3x rule with headroom.
- D-383. The planted pass is the base capture (`--copy-xml`, 3046 passing) with 30 passing testcases added for the three REQUIRED modules, `tests=` updated and the hostname set to `localhost`. Reason: wifi-setup's method; no machine name in a committed file.
- D-384. H1's log command runs `sudo journalctl ...` where the brief writes `journalctl ...`. Reason: the brief's H table marks H1 "sudo over SSH: yes (log)". H1's pass_when reads the spec's log lines (`id refresh finished` / `id refresh failed`).
- D-385. V1 adds a raqm hint line when a failure mentions raqm (reference screen tests need it, no skip). Reason: S08b is a new reference PNG; the hint names the cause, the verdict is unchanged.
- GZ-D-027 (durable, to `docs/UI.md` in T5). Tapes rows name the recording kind and show 5 drawn stars with the review count; chips are SBD / MTX by kind and FLAC only when Sonos queued FLAC. Reason: brief Rulings 4-5.

## Decisions made (Phase 3 review fix, architect)
- D-386. New fixture `test/fixtures/best_tape/gizz-table.json`: the real scrape records of the brief's table identifiers plus every other Gizz tape of the five expected-winner dates, fields limited to `IATapeDownloader`'s plus `venue`/`coverage`; R5 ranks each whole date as fetched; a date whose real records miss the expected winner routes back (no fudge term), as 1977-05-08 already did. Reason: review F1; 2016-05-23 is an exact rating tie on the brief's numbers, so only real favourites/format/downloads can decide it honestly.
- D-387. (Show-average part superseded by the owner's Ruling 3 correction, Dec 16: no `show_average`, no `fsum`; the `RANK_DIGITS = 9` rounding stays.) `show_average` is `math.fsum` in identifier order; every float compared in `rank` (weighted, key parts, override threshold) is rounded to `RANK_DIGITS = 9`. Reason: review F2; algebraic ties must stay ties across boxes and `os.listdir` orders; 9 digits is far below a displayed half-star and far above float noise.
- D-388. Before any swap, `count_id_dir` parses every period file and requires `identifier`, `date`, `addeddate`, `collection` on each record. Reason: review F3; those are the keys `load_current_tapes` reads directly.
- D-389. Completeness = every old period file present and new count ≥ 1 and ≥ 98% (`MIN_KEEP`) of the old folder's count; not the scrape `total`. Reason: review F4; the old folder is a known-good bound already on the card, `get_all_tapes` does not return `total` and stores deduplicated records, and 2% leaves room for items archive.org has taken down without letting a truncated page through.
- D-390. `swap_id_dir` keeps `.old` until `reload_from_disk` succeeds; `reload_from_disk` builds tapes, dates and order before assigning any; any failure under the lock runs `unswap_id_dir` and logs `id refresh failed`. Reason: review F3; the box never ends up with no shows or a half-swapped folder.
- D-391. `recover_id_dir` also removes `.old` when `id_dir` exists with the marker; with no marker it leaves `.old` and warns. Reason: review F5; the marked folder passed the checks, an unmarked one with `.old` beside it is an unknown state not worth deleting data over.
- D-392. The swap waits only while a show is playing (`_play_state() == config.PLAYING`), polling every 30 s on `_stop`; paused and stopped are ready; stop gives up and the next boot retries. Reason: review F6 and the brief's "the way a found update does today": `check_for_updates` gates on `playstate == PLAYING` only, so paused is not deferred.
- D-393. In identifier tokens `sbd` matches as a substring inside a token (`ck950sbd`); other identifier words must equal a whole token; source-text words use word boundaries. Reason: review F7; Ruling 2.2 names `ck950sbd.matrix`, while `aud`/`fm` as substrings would hit `audio`/`fmt`-like tokens.
- D-394. Two more references, `S08c-tape-list-stars-5sel` and `S08d-tape-list-stars-0sel` (same rows as S08b, selection on 5 and 0); `SCREEN_NAMES` 61, lines 67; all three names in the `tape_list` docstring. Reason: review F9/F10; the brief asks for selected and unselected rows at 0, 3.5 and 5.
- D-395. R16's Relisten check greps `git diff main...HEAD` of the release paths only (`timemachine docs README.md agents/IMPLEMENTATION.md test tools`). Reason: review F8; `plans/` holds the brief and spec, which name it.
- D-396. `reload_from_disk` builds from the id files directly (`load_current_tapes` per `idpath`, `GDTape(...)`), ranks through a new non-assigning `GDArchive.date_order(tapes, sort_within)` (which the `get_tape_dates` override now wraps), and assigns the three attributes last; it never calls `load_tapes` or `get_tape_dates`. R7 runs it on a real `GDArchive` over fixture folders, with the failure planted by patching `Archivary.GDTape` (3rd call) or `os.rename`. Reason: re-review F1; `IA load_tapes` returns the old `self.tapes` when nothing was added (Archivary.py:1832-1833) and assigns `self.tapes` otherwise, and the save/restore-in-`finally` route still mutates shared state mid-reload, so it is the weaker choice.
- D-397. The swap gate re-checks `ready()` after taking `lock`; if False it releases `lock` and goes back to waiting. Reason: re-review F2; a Play pressed between the check and the lock would otherwise stall behind the whole reload.
- D-398. On a failure under the lock, `unswap_id_dir` runs on every succeeded folder in reverse order, so each attempted folder (the one whose rename raised included) gets `.old` back if it has one; `unswap_id_dir` removes a leftover `.refresh` with or without `.old`. Reason: re-review F3; no half-swapped or leftover folder in any failure order.
- D-399. `unswap_id_dir` is crash-safe: the failed `id_dir` is renamed to `id_dir.failed` first, `.old` restored, then `.failed` removed; `recover_id_dir` removes a leftover `.failed` after its existing rules. Reason: re-review F4; it costs one rename and one suffix, and a crash at any point then ends with the old folder in place (accepting it would let a folder that failed the reload be loaded at the next boot).
- D-400. A stale folder that still has `.old` beside it at refresh time (left by `recover_id_dir`'s unmarked-folder warning case) is skipped with a warning, not refreshed. Reason: follows from D-398/D-399: `swap_id_dir` and `unswap_id_dir` treat `.old` as this run's backup, so an older `.old` must never be restored over the folder or block the rename; the case needs a crash in an unusual state and only delays that folder's refresh.

## Amendments
- A1. 1977-05-08 expected winner (owner ruling, typed "a" on 2026-12-16 during Phase 5, after T2's route-back). The spec's "1977-05-08 a `stream_only` SBD (tier 3; no stars on the table: 3.5)" is replaced by: 1977-05-08 `gd1977-05-08.mtx.dan.29511.flac16` (MATRIX, tier 3, 4.93/29: weighted 149.97/31 ≈ 4.838), ahead of `gd1977-05-08.111493.mtx.seamons.sbeok.flac16` (≈ 4.834) and `gd77-05-08.sbd.hicks.4982.sbeok.shnf` (SBD, 4.78/300 ≈ 4.772). The Rank contract and tiers are unchanged (MTX and SBD stay tier 3). Reason: the real records are rated; the rule as approved puts the higher-rated matrix first, with no fudge term. No `release:` line added.
- A2. Fixture privacy (owner ruling, typed "yes, strip the fav- usernames from both fixture files" on 2026-12-16 before Close). `fav-<username>` entries are removed from the `collection` lists of `test/fixtures/best_tape/gd1977-05-08.json` (4435) and `test/fixtures/best_tape/gizz-table.json` (141); every other field and entry is kept. No code reads `fav-` entries (ranking uses `num_favorites`). No `release:` line added.

## Decisions made (Phase 5, engineers)
T1 (showdata):
- D-401. Source text "matrix"/"mtx" alone (no board part, no mic) falls through to identifier tokens, else UNKNOWN. Reason: the ruling covers matrix only with a board part or with mics only.
- D-402. Position phrases that stop a board word counting: behind, in front of, front of, near, at, beside, next to, close to, left of, right of (optional "the"); "from", "on", "by" left out. Reason: "from the board" is a real board feed.
- D-403. AUD taper-position test is the spec's literal `fob|dfc|pas|taped from`; "Taped behind the board" is UNKNOWN. Reason: literal spec wording.
- D-404. Recorder names (zoom, tascam, roland, sony, olympus, marantz, edirol, fostex) decide AUD only in the first `>`/`+` chain segment; mic words count anywhere. Reason: later segments describe transfer gear.
- D-405. Identifier MATRIX also fires for an `sbd` token plus an `aud` token. Reason: that pair names a matrix.
- D-406. `clean_place`: control chars -> space, zero-width dropped; edge punctuation stripped (space , ; : | / \ - – — _ and a leading "."); a trailing "." is kept. Reason: "Mt." survives.
- D-407. `place` city drop uses a hand-written whole-word search, no regex built from archive text. Reason: backtracking risk.
- D-408. `clean_track` removes leading codes/durations only when another word remains; trailing websites match a fixed TLD set on the last word only. Reason: keeps titles like `Awww.yeah`.
- D-409. `clean_track` bracket notes: groups whose words are all source words, or start `taper:`/`source:`/`recorded by`, or are a duration or track code; a trailing " - <source word>" needs the dash. Reason: musical brackets stay.
- D-410. `clean_track` gives `Track n` when nothing with a letter or digit is left. Reason: no blank or punctuation-only titles.
- D-411. `solo_score`/`rank` use `TIER[kind]`; an unknown kind raises KeyError. Reason: callers pass `classify` output.
- D-412. Rank promotion applies from any lower tier against the top tier. Reason: the Rank contract.
- D-413. titles.json: 44 identifiers (34 Gizz, 10 Dead) fetched via advancedsearch + metadata API (the scrape API returned unrelated results at fetch time); a file title falls back to its name only for `original` files. Reason: matches what GDTape shows.
T3 (UI screens):
- D-414. The ui import probe allows `timemachine.showdata` as the one non-ui module `ui/text.py` may load. Reason: the pair the spec widens.
- D-415. Stars: outer radius 4.5 px, inner 1.9 px, pitch 10 px, centre y+29 of the row; filled = value colour, empty = outline, half = outline plus left half filled; value text follows the stars. Reason: fits the row at 320 px.
- D-416. A bad stars value (nan, string, negative) reads as 0; the count text is cut to the width left of the chevron. Reason: a row never breaks on odd data.
- D-417. Chip drop order when OFFLINE needs room: FLAC, then MTX, then SBD. Reason: least to most informative.
- D-418. `tape_list`/controller ignore a rows list whose length differs from the identifiers and draw plain rows. Reason: a stale rows list must not mislabel tapes.
- D-419. The Tapes list reads the rows when it opens; facts that arrive later show on the next open. Reason: no redraw churn while browsing.
- D-420. Pinned `test_ui_screens` rows updated: `gd1977-05-08.mp3` -> `Track 7`; the fm row reads `FM`; `gd77.sbd.aud.x` -> MATRIX (sbd+aud rule, row id renamed). No existing reference PNG changed (0 different pixels). Reason: showdata's rules.
T2 (Archivary):
- D-421. `get_all_tapes` recursion passes the year as `[x]`. Reason: a bare int hit `len(int)`.
- D-422. `taper_points` is the normalized FAVORED_TAPER dict; `facts` caches on (meta_loaded, removed, points). Reason: scoring ran twice per tape per load.
- D-423. `stale_id_dirs` counts only folders that have period files. Reason: an empty folder has nothing to refresh.
- D-424. `venue()` with no set data returns `self.place`, then cached metadata, then "". Reason: never the identifier, never "None".
- D-425. Scraped text is capped at 200 characters; a list value takes its first item. Reason: odd archive records.
- D-426. `refresh_ids` rolls back every folder in reverse order, including ones never swapped, so each `.refresh` is removed. Reason: no leftover temp folders.
- D-427. If `unswap_id_dir` itself fails, `refresh_ids` logs `id refresh could not undo <folder>: <ExcType>`, carries on with the other folders and still restores the attributes. Reason: one bad folder must not leave the others swapped.
- D-428. Tests use a `FakeArchive` subclass of `GDArchive` that skips disk and network. Reason: offline tests.
T4 (app, adapters, sonos):
- D-429. FLAC chip = `adapter.is_sonos and adapter.lossless()`. Reason: existing fakes have no `lossless`.
- D-430. The refresh thread is its own `_refresh_thread`, joined in `stop()`, not in `_threads`. Reason: started later than the others.
- D-431. `find_player(name, post)` returns the player or None; the default wraps `choose_player(name, lambda: None, discover=...)` and wires the room when found. Reason: one seam for tests.
- D-432. A `find_player` exception counts as a miss, logged by type and code only. Reason: no network text in logs.
- D-433. All three tries, the last included, are padded to 10 s. Reason: the same rhythm for each try.
- D-434. `_start_refresh` does nothing once the app is stopping. Reason: no thread started during shutdown.
- D-435. `_row_of` uses getattr defaults; a tape without ratings gives `(None, None, 0)`. Reason: old tapes and other archives.
- D-436. A tape with no `kind` falls back to `showdata.classify(identifier, "", stream_only)`. Reason: non-GD archives.
- D-437. `PAIRS_ALLOWED` in the import-bound test is keyed by file name, with a test that other pairs stay refused. Reason: the widening covers one pair only.
- D-438. Two pinned DIDL titles in `test_sonos` updated: file stems `t1..t3` now clean to `Track n`. Reason: the title rules.
- D-439. `test_sonos_length::test_no_length` expects `Track 1..3` (titles incidental there); `test_ui_polish`'s three Sonos tests give the tracks real song titles via a `with_songs` helper so they still prove pass-through. Reason: the full suite's 11 stale expectations, intent kept.
Phase 9 (engineer):
- D-440. `YEARLY_COLLECTIONS = ("etree", "georgeblood")` module constant (a tuple) replaces the repeated values in `download_ids`, `load_current_tapes` and `get_all_tapes`. Reason: code review nit; behaviour unchanged.
- D-441. The double-fault residual and the Play-waits-during-swap fact are documented in the ARCHITECTURE Traps; the existing `test_recover__old_beside_a_marked_folder_is_dropped` already pins the recover behaviour. Reason: code review findings 1-2, accepted.

## Route-backs (spec "Decisions beyond the brief")
RB1-RB5 in `spec.md`; defaults apply unless the owner changes them.

## Accepted residuals (review)

## Denials
none
