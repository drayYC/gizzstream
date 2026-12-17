---
brief: plans/best-tape/BRIEF.md
briefSha256: f7917d2fd975522b7c1f9960dbd2873e684196e8619cc6684209e999a1d3eab7
validationSha256: 938f0bba6fcbe0dc326ee7296a6fc41510fa775b2cef098cdec5f2dcd913e587
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: best-tape

size: standard
build-type: feature

release: timemachine/showdata.py
release: timemachine/Archivary.py
release: timemachine/sonos.py
release: timemachine/ui/
release: tools/render_screens.py
release: docs/
release: README.md
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_best_tape.py
test-file: test/test_showdata.py
test-file: test/test_best_tape_app.py
test-file: test/test_ui_screens.py
test-file: test/test_ui_app.py

Close limit: expected to exceed; Close cites the validator's run (R5).

No memo: Rulings 1-11 settle every behaviour-level choice; what they leave open is RB1-RB5 (defaults apply).
Decisions D-359..D-385, GZ-D-027 (Phase 2) and D-386..D-400 (Phase 3 review fixes) are in `AMENDMENTS.md`.

**Deviation from the brief (owner ruling, Dec 16, relayed by the orchestrator):** no Relisten credit. The brief's
"credits it in `docs/UI.md`" is dropped: no credit section and no Relisten mention in any shipped file (docs, code,
comments, README). The idea (soundboard first, weighted rating) stays as Rulings 2-3 specify, except the
Ruling 3 correction (owner, typed Dec 16, before approval): fixed prior 3.5, not the show average, so
`weighted = (n*avg + 2*3.5) / (n + 2)` (`n = 0` unstarred); 2016-05-23 picks `.ccm4.flac16`, no tie (`AMENDMENTS.md`).

## TLDR
- New stdlib-only `timemachine/showdata.py`: source classifier, ranking, star rounding, venue/city chooser, track
  title cleaner. `Archivary.py`, `sonos.py` and `ui/text.py` call it.
- `Archivary.py`: `GDTape` keeps `source`/`venue`/`coverage`/`num_favorites` (scrape API asks for `venue`,
  `coverage`); dates are ranked with `showdata.rank` (tier, weighted stars, override, tie by identifier); each
  date gets one cleaned venue line; a one-time, background, swap-on-success refresh of `<Collection>_ids` folders
  (checked before the swap, swapped only while not playing, rolled back on any failure after it).
- Gizz UI: Tapes rows show the kind and 5 drawn stars + review count (new references `S08b`/`S08c`/`S08d`);
  chips `SBD`/`MTX` by kind, `FLAC` only when Sonos queued FLAC; titles cleaned on screen and in the Sonos queue.
- Sonos fix: with a saved room `ui-player` waits for the loader's network, tries 3 times (~10 s each), then the
  jack and S17; jack built once.
- Classic UI gets the pick and venue through `Archivary.py` only.

## Architecture
```
ui/app.py ──> showdata (via Archivary facts only)      ui/text.py ──> showdata (clean_track, KIND_NAMES, one_line)
Archivary.py ──> showdata (classify, rank, place)      sonos.py ──> showdata (clean_track, DIDL title)
```
`showdata` imports only `math`, `re`, `unicodedata`, `collections`. It knows nothing of tapes, config or files:
callers pass plain values. Kind and score facts are computed once per `GDTape` and cached (Ruling 1).

Threads: `ui-loader` sets a new `threading.Event` `_net` right after `self._post(("ip", ip))`. `ui-player` waits
on it (in `NET_POLL` slices, ending on `_stop`) only when a room is saved. A new daemon thread `ui-refresh`
(started by `ui-loader` after `_start_updater`) runs `refresh_ids(archive, archive_lock, ready, wait)`: it
downloads and checks outside the lock, waits while a show is playing, then swaps and reloads under the lock;
`ui-player`'s `_idle` sees its counter change and rebuilds the snapshot, as it does after an update.

## Delta

### Added
- `timemachine/showdata.py` (pure, stdlib):
  - `SBD, MATRIX, AUD, FM, WEBCAST, UNKNOWN` (str constants); `KIND_NAMES = {SBD: "SOUNDBOARD", MATRIX: "MATRIX",
    AUD: "AUDIENCE", FM: "FM", WEBCAST: "WEBCAST", UNKNOWN: "RECORDING"}`; `TIER = {SBD: 3, MATRIX: 3, FM: 2,
    AUD: 1, UNKNOWN: 1, WEBCAST: 0}`; `PRIOR_WEIGHT = 2`, `PRIOR_STARS = 3.5`, `OVERRIDE_STARS = 1.0`,
    `OVERRIDE_REVIEWS = 3`.
  - `one_line(text) -> str` (moved from `ui/text.py`, same behaviour).
  - `classify(identifier, source="", stream_only=False) -> str`: Ruling 2's checks in order, first match wins.
    Source-text words match on word boundaries (`Audacity` is not `aud`). Identifier tokens split on `.`, `-`,
    `_` (case-folded). In identifier tokens the board word `sbd` matches as a substring inside a token
    (`ck950sbd`); every other identifier word (`mtx`, `matrix`, `aud`, `fm`, `yt`, `webcast`, ...) must equal a
    whole token. So `ck950sbd.matrix` is MATRIX by the identifier check (Ruling 2.2), `x.ck950sbd.flac` with no
    source is SBD (2.6), and `x.audio.flac` is not AUD.
  - `Facts = namedtuple("Facts", "identifier kind avg_rating num_reviews num_favorites downloads lossless points
    playable")`; `points` = FAVORED_TAPER points + metadata term, worked out by the caller.
  - `starred(avg_rating, num_reviews) -> int`: `num_reviews` when `avg_rating > 0`, else 0.
  - `weighted(f) -> float`: `(n*avg + PRIOR_WEIGHT*PRIOR_STARS) / (n + PRIOR_WEIGHT)`, `n = starred(...)`; the
    tape's own fields only (unrated = 3.5). `RANK_DIGITS = 9`: ratings compared in `rank` are `round(x, 9)` (Data).
  - `rank(facts) -> list[Facts]` best first (contract under Data).
  - `solo_score(f) -> float`: `10*TIER + weighted(f) + points`, `-1` when not playable (keeps
    `compute_score`'s number for `cloud_server/app.py` and `GDTape.__repr__`).
  - `stars(avg_rating, num_reviews) -> float | None`: avg rounded to the nearest 0.5, clamped 0-5; None when
    `starred(...) == 0`.
  - `clean_place(text) -> str`, `place(pairs) -> str` (Ruling 7; contract under Data).
  - `clean_track(title, n) -> str` (Ruling 8; today's `text.clean_track` rules plus the new ones under Data).
- `timemachine/Archivary.py`:
  - `FIELDS_MARKER = "fields-v2"`, `REFRESH_SUFFIX = ".refresh"`, `OLD_SUFFIX = ".old"`, `PIECE_TIMEOUT = 60`,
    `MIN_KEEP = 0.98`, `REQUIRED_KEYS = ("identifier", "date", "addeddate", "collection")`.
  - `ids_current(id_dir) -> bool` (marker file present).
  - `count_id_dir(path) -> int`: loads every `ids_*.json`; raises `ValueError` when a file does not parse as a
    JSON list, or a record is not a dict holding every `REQUIRED_KEYS` key; returns the record count.
  - `refresh_id_dir(id_dir, download) -> bool`: removes a leftover `id_dir + REFRESH_SUFFIX`, makes it, calls
    `download(tmp)`, then checks `tmp`: every period file the old folder has is present, `count_id_dir(tmp)`
    raises nothing, and the new count is ≥ 1 and ≥ `MIN_KEEP` × the old count (an old folder that fails to count
    gives 0). On any exception or failed check it removes `tmp` and returns False; else writes the marker into
    `tmp` and returns True. Never touches `id_dir`.
  - `swap_id_dir(id_dir)`: `id_dir -> id_dir+OLD_SUFFIX`, then `tmp -> id_dir`; `.old` stays until the reload
    succeeds (`drop_old_id_dir`) or fails (`unswap_id_dir`).
  - `unswap_id_dir(id_dir)`, crash-safe: when `.old` exists, `id_dir` (if present) -> `id_dir+FAILED_SUFFIX`
    (`".failed"`), `.old` -> `id_dir`, then removes `.failed`. With or without `.old`, removes a leftover `.refresh`.
  - `drop_old_id_dir(id_dir)`: removes `id_dir + OLD_SUFFIX` if present.
  - `recover_id_dir(id_dir)`: `id_dir` missing and `.old` present: renames it back (crash mid-swap or mid-unswap);
    `id_dir` marked and `.old` present: removes `.old` (crash after the swap); `id_dir` unmarked: leaves `.old`,
    logs a warning. Then removes a leftover `.failed` (a failed download is never kept).
  - `gd_facts(tape, taper_points) -> showdata.Facts`, `rank_gd_tapes(tapes) -> list` (reads FAVORED_TAPER from
    `config.optd` once per call, as `compute_score` reads it today), `place_of(tapes_best_first) -> str`.
  - `GDTape`: attributes `source_text`, `scraped_venue`, `scraped_city` (str, at most 200 chars; a list value
    takes its first item), `num_favorites` (int, 0 when absent), `kind` (`showdata.classify`, set in `__init__`),
    `place` (date venue line, set by `GDArchive`, default `""`); method `facts(taper_points) -> showdata.Facts`
    (cached per `meta_loaded` state).
  - `GDArchive.date_order(tapes, sort_within=True) -> dict`: groups `tapes` by date, ranks with `rank_gd_tapes` (a
    failure logs and keeps that date's order, as today), sets `place` on each tape, returns the dict, assigns
    nothing on `self`. The `get_tape_dates` override sets `self.tape_dates = self.date_order(self.tapes, ...)`.
  - `GDArchive.stale_id_dirs() -> list`, `download_ids(id_dir, into)`, `reload_from_disk()` ("Reload from disk").
  - `Archivary.refresh_ids(lock, ready=None, wait=None) -> list[str]`: (contract under "Refresh in the archive").
- `timemachine/ui/app.py`: constants `PLAYER_TRIES = 3`, `PLAYER_TRY_SECONDS = 10.0`, `NET_POLL = 0.5`,
  `SWAP_POLL = 30.0`; App kwargs `saved_room=None`, `find_player=None`, `refresh_ids=None`; attributes `_net`
  (Event), `_rows` (dict, beside `_facts`), `_refreshed`/`_seen_refresh` (ints); methods `tape_rows(iso)`,
  `_first_player()`, `_start_refresh(archive)`, `_swap_ready()`, `_swap_wait()`; module functions
  `default_saved_room()`, `default_find_player(name, post)`, `default_refresh(archive, lock, ready, wait)`.
- `timemachine/ui/adapters.py`: `PlayerAdapter.lossless() -> bool`: True only for a Sonos player whose queued
  show (`player._show`) is non-empty and every URL's `sonos.MIME_TYPES` type is `audio/flac`.
- `test/test_showdata.py`, `test/test_best_tape.py`, `test/test_best_tape_app.py`;
  `test/fixtures/best_tape/titles.json` (`{identifier: [title, ...]}`, ~40 Gizz 2012-2025 + 10 Dead tapes, titles
  only). Two record fixtures, each a JSON list of scrape records keeping only the `IATapeDownloader` fields plus
  `venue` and `coverage` (identifier date avg_rating num_reviews num_favorites stars downloads files_count format
  collection source subject type addeddate venue coverage; absent fields stay absent, nothing invented or edited):
  - `test/fixtures/best_tape/gizz-table.json`: the real records of every identifier in the brief's test table
    except the `gd1977-05-08...` row, plus every other tape of the expected-winner dates (2022-10-10, 2022-10-02,
    2024-08-30, 2024-09-01, 2016-05-23) in `KingGizzardAndTheLizardWizard`.
  - `test/fixtures/best_tape/gd1977-05-08.json`: the real records of that date's GratefulDead tapes.
  All three are fetched once on the Mac by the engineer (scrape API, `q=identifier:(...)` or
  `collection:... AND date:[...]`, the `fields` above); tests never use the network.
- References `test/reference/ui/screens/S08b-tape-list-stars.png`, `S08c-tape-list-stars-5sel.png`,
  `S08d-tape-list-stars-0sel.png` (one row set; selection on the 3.5, 5 and 0 row in turn).

### Modified
- `Archivary.py`:
  - `IATapeDownloader` fields add `venue`, `coverage`.
  - `_get_piece(..., timeout=None)` passes `timeout` to `requests.get` (refresh passes `PIECE_TIMEOUT`; other
    callers unchanged).
  - `get_all_tapes(..., period_func=None, timeout=None)`: explicit `period_func` wins over the folder-name rule;
    the `len(date_range) > 2` recursion passes `collection`, `period_func`, `timeout` through.
  - `load_current_tapes` writes the marker after a fresh full download into an empty or reloaded folder.
  - `load_tapes` calls `recover_id_dir` per folder first.
  - `GDTape.__init__`: missing `avg_rating` is 0.0 and missing `num_reviews` is 0 (unrated, not 2/1).
  - `compute_score` returns `showdata.solo_score(self.facts(...))`.
  - `venue(tracknum=0)`: set data as today (its failure path returns `""`, not the identifier); else `place`;
    else cached metadata `showdata.place([(venue_name, coverage)])`; else `""`.
  - `resort_tape_date` re-ranks with `rank_gd_tapes`.
- `sonos.py` `_send_load`: title = `showdata.clean_track(track.title, n)`, `n` = 1-based index of the track in
  `show.source.tracks()` (identity), else its position in `show.tracks`.
- `ui/text.py`: `one_line` and `clean_track` delegate to `showdata`; `tape_row(identifier, kind=None)` returns
  `(KIND_NAMES[kind or showdata.classify(identifier)], rest)`; `rest` as today (source tokens dropped).
- `ui/screens.py`:
  - `RowView` adds `stars: float | None = None`, `reviews: int = 0`.
  - `main_menu` draws, when `row.stars` is not None, 5 polygon stars (filled/half/empty, no font glyph) at the
    value line's left, then `f"({reviews}) {value}"`; colour rules as the value text (BLACK selected, MUTE not).
  - `tape_list(identifiers, sel, acc, playing_index=None, rows=None)`: `rows` = `(kind, stars, reviews)` per
    identifier, or None (kind from the identifier, no stars). Its docstring names the references
    `S08b-tape-list-stars`, `S08c-tape-list-stars-5sel`, `S08d-tape-list-stars-0sel` (`test_ui_screens` requires
    every screen name in a `screens.py` docstring).
  - `ShowView` adds `mtx: bool = False` (last field).
  - Chips `(("SBD", s.sbd), ("MTX", s.mtx), ("FLAC", s.flac))`, via a new `_tags(s)` helper.
- `ui/states.py`:
  - `Tape` adds `mtx: bool = False` (last field).
  - `TapeList` adds field `rows` (default None).
  - Controller kwarg `tape_rows=None`; `TapeList` reads `tape_rows(iso)` when given and its length equals the
    ids'; `_post_tapes` passes `rows=t.rows`.
  - `_view` passes `t.mtx` to `ShowView`.
- `ui/prebuild.py` `text_key` adds `bool(view.mtx)`.
- `ui/app.py`:
  - `_load` sets `_net` after the `ip` post and calls `_start_refresh(archive)` after `_start_updater`.
  - `_player_loop` uses `_first_player()`.
  - `_do_facts` also stores `_rows[iso] = tuple((t.kind, stars, starred) ...)` (getattr defaults for non-GD
    tapes), cleared with `_facts`.
  - `_do_play`: `sbd = kind == SBD`, `mtx = kind == MATRIX`, `flac = adapter.lossless()` read after `insert_tape`.
  - `_idle` rebuilds the snapshot and clears `_facts`/`_artists`/`_rows` when `_refreshed` changed.
  - Controller gets `tape_rows=self.tape_rows`.
  - `main()` passes `saved_room=default_saved_room, find_player=default_find_player, refresh_ids=default_refresh`.
- `test/ui_samples.py` (S08b/c/d samples: rows 5 stars, 3.5 stars, 0 stars, none, Back; sel 1, 0, 2),
  `tools/render_screens.py` (if it lists names), `test/test_ui_screens.py` (`ALLOWED_IMPORTS["text"]` adds
  `timemachine.showdata`; `SCREEN_NAMES` 58 -> 61, strips/lines 64 -> 67; pinned `tape_row`/`SOURCES` rows;
  `gd1977-05-08.mp3` -> `Track n`), `test/test_ui_app.py` (import bound: `text.py` may import
  `timemachine.showdata`), `test/test_sonos.py` only where an existing test pins a raw DIDL title.
- Docs: `docs/UI.md` (S08b/S08c/S08d rows in the screens table; Tapes rows, chips and titles in "Text in screens"; GZ-D-027),
  `docs/ARCHITECTURE.md` (module deps, Archives and tapes ranking, Files on disk marker/refresh, Threads
  `ui-refresh`, Players wait and tries), `docs/CODEMAP.md` (showdata, new tests, fixtures, 67), `README.md` (one
  line on the pick, if it describes it), `agents/IMPLEMENTATION.md` change-log entry.

### Removed
- `GDTape.download_rate` and its term (Ruling 3).
- `text.SOURCES` name map (replaced by `KIND_NAMES`; a token set stays for `rest`).
- The identifier as a venue fallback (`GDTape.venue`, both paths).
- `flac = "Flac" in tape.format` and `sbd = stream_only()` in `_do_play`.

## Data and contracts

### Rank (`showdata.rank`)
1. Split: playable vs not (`playable` False = `_remove_from_archive`, or cached metadata with no sound, as today).
   Not playable go last, in identifier order.
2. `r(x) = round(x, RANK_DIGITS)`, `w(f) = r(weighted(f))`; `key(f) = (r(w(f) + f.points),
   r(log1p(f.num_favorites)), f.lossless, r(log1p(f.downloads)))`, descending, then `identifier` ascending.
3. Top = TIER 3. If top is non-empty: promoted = lower-tier facts with `starred >= OVERRIDE_REVIEWS` and
   `w >= round(max(w(top)) + OVERRIDE_STARS, RANK_DIGITS)`; order = promoted by key, then top by key, then the
   rest by `(-TIER, key)`. If top is empty: all by `(-TIER, key)`. Against an unrated top (3.5) a lower tier needs
   `w >= 4.5` and 3+ starred reviews: 5.0/4 gives 27/6 = 4.5 and is promoted; 5.0/3 gives 22/5 = 4.4, not.
4. Same input in any order gives the same output: facts are first sorted by identifier; every float compared is
   rounded to 9 digits (equal ratings by different sums, e.g. 3.5/n vs unrated, `w + points`, and the exact-1.0
   override boundary, compare equal); identifier is the last key (total order when all rounded parts are equal).

`lossless` = `"Flac"` or `"24bit Flac"` in the tape's `format` (RB1). `points` = FAVORED_TAPER points (substring of
the lower-case identifier, as today) + metadata term when cached: `0.5*(title_fraction - 1) + min(20, tracks)/400`.

### Expected winners (real records: `gizz-table.json`, `gd1977-05-08.json`)
Weighted on the brief's table numbers (prior 3.5; unrated = 3.5): 2022-10-10 `kg2022-10-10` (SBD 3.5) by tier
over bootlegger (UNKNOWN 3.5/2: 3.5; 2 reviews, under 3); 2022-10-02 `kglw2022-10-02` (UNKNOWN 5/2: 17/4 = 4.25)
by rating over R07 and schoeps (AUD 4/1: 11/3 ≈ 3.67) and MC59 (3.5), all tier 1; 2024-08-30
`kglw2024-08-30.bandcampbootlegger` (SBD 3.5) by tier over `.YT` (WEBCAST 3.5); 2024-09-01 `.SBD` or
`.ToraTapesMX` (tier 3, both 3.5: favourites, lossless, downloads, identifier decide) over `.ToraTapesAUD` (tier 1);
2016-05-23 `kglw2016-05-23.ccm4.flac16` (AUD 4/4: 23/6 ≈ 3.83) by rating over unrated `kglw2016-05-23` (AUD 3.5),
no tie; 1977-05-08 a `stream_only` SBD (tier 3; no stars on the table: 3.5). Tests rank each whole date's real
records as fetched; if one does not put its expected winner first under the Rank contract, the engineer stops and
routes back with the records and computed keys (no fudge term, edited record or changed expectation).

### Venue (`clean_place`, `place`)
- `clean_place`: drop zero-width (`U+200B-U+200D`, `U+2060`, `U+FEFF`) and control characters, `http...`/`www.`
  runs, collapse spaces, strip leading/trailing punctuation and spaces, drop a trailing `, USA`/`, U.S.A.`
  (repeat once). `-` and `None` become `""`.
- `place(pairs)` (pairs `(venue, city)`, best tape first): venue = most common cleaned venue by
  `casefold` without a leading `the `, ties to the group holding the earliest pair; shown as that group's earliest
  text. City the same way. Drop the city when the venue contains the whole cleaned city, or its first
  comma part as a whole word (case-folded). Join `"Venue, City"`; either alone; `""` when both empty.
- Pinned (brief samples): `ExploreAsheville.com Arena, Asheville, NC`; `Brown's Island - Richmond, VA`;
  `Great Stage Park, Manchester, TN`; `HI-FI Indy, Indianapolis, IN`; Greek trio (order as the brief lists, the
  `-` row first) -> `William Randolph Hearst Greek Theatre, Berkeley, CA`.

### Titles (`clean_track`) — added to today's rules, in this order
1. A title that is only a file code or identifier (`^[a-z]{2,5}_*\d{2,4}[-.]\d{2}[-.]\d{2}` + optional
   `d\d+t\d+`/`s\d+t\d+`/`t\d+` + optional audio extension, nothing else) -> `Track n`.
2. Leading or trailing disc/track codes (`d1t03`, `s2t04`, `t05`), durations (`4:32`, `04:32`, `[04:32]`,
   `(1:02:03)`), trailing websites (`example.com`, `www.x.org`).
3. Bracket groups (`()` or `[]`) whose content is a note: a source word (`sbd`, `aud`, `mtx`, `matrix`, `fm`,
   `soundboard`, `audience`), `taper:`/`source:`/`recorded by` text, a duration, a code; trailing ` - <source
   word>`. Other parentheses stay (`(Part II)`, `(reprise)`); `>` and `->` stay.
4. Empty or nameless -> `Track n`.
Pinned pairs (≥ 20 in tests, from `titles.json` plus these): `gd1977-05-08.mp3`,3 -> `Track 3`;
`kglw2022-10-02d1t03`,3 -> `Track 3`; `Rattlesnake (sbd)` -> `Rattlesnake`; `[aud] Robot Stop` -> `Robot Stop`;
`Gamma Knife - AUD` -> `Gamma Knife`; `Hot Water [04:32]` -> `Hot Water`; `Dark Star (Part II)` kept;
`Sugar Magnolia (reprise)` kept; `Scarlet Begonias > Fire on the Mountain` kept.

### Sonos first player (`_first_player`)
`name = self._saved_room()`; empty -> `self._make_player(post)` at once (today). Else wait `_net` (or `_stop`:
return `(None, None)` and the loop ends). Then up to `PLAYER_TRIES` calls `self._find_player(name, post)`; a
player returns `(player, None)`; a try that ends early waits the rest of `PLAYER_TRY_SECONDS` on `_stop`. After
the last miss: `jack = self._make_jack()`, `wire_player(jack, post, False)`, `(jack, name)` -> S17 as today.
`saved_room=None` means `lambda: ""` (tests that inject `make_player` keep today's path).
`default_find_player` = `sonos.choose_player(name, lambda: None, discover=sonos.soco_discover)` + `wire_player`
when found (no jack built on a miss; `sonos.py` unchanged here).

### Refresh in the archive (`Archivary.refresh_ids(lock, ready=None, wait=None)`)
1. Outside `lock`: `refresh_id_dir` per stale folder (one with `.old` beside it is skipped, warned); none ok: `[]`.
2. Swap gate (as `check_for_updates`: not while playing; `ready=None` = always ready): loop { while `ready()` is
   False, `wait()` (False = give up); take `lock`; if `ready()` is now False, release `lock` and loop again }.
   Giving up leaves each `.refresh` for the next boot's `refresh_id_dir` and returns `[]`.
3. Under `lock`: per succeeded folder, add it to `attempted`, then `swap_id_dir` it; then `reload_from_disk()`.
   On success `drop_old_id_dir` each, log `id refresh finished: <names>`, return them.
4. Any exception in step 3: `unswap_id_dir` every succeeded folder in reverse order (each `attempted` one, the one
   whose rename raised included, gets `.old` back if it has one; every `.refresh` goes); the three attributes stay
   the same objects; log `id refresh failed: <error type>; tried again at the next boot`, return `[]`. A step 1
   failure logs `id refresh failed for <name>: <error type>; tried again at the next boot`.

### Reload from disk (`GDArchive.reload_from_disk()`)
Calls neither `load_tapes` (returns the existing `self.tapes` when nothing was added, Archivary.py:1832-1833,
always so without `with_latest`; else assigns `self.tapes`) nor `get_tape_dates` (assigns `self.tape_dates`).
Locals only: `records` = `self.load_current_tapes(False, meta_path=p)[0]` joined over `p` in `self.idpath`;
`tapes = [GDTape(self.dbpath, r, self.set_data, self.collection_list) for r in records]`; `tape_dates =
self.date_order(tapes, "georgeblood" not in self.collection_list)`; `dates = sorted(tape_dates)`; then `self.tapes`,
`self.tape_dates`, `self.dates` are assigned in three consecutive statements. An earlier exception changes none.

### Refresh in the app
`_start_refresh(archive)`: no-op when `refresh_ids` is None; else a daemon `ui-refresh` thread runs
`refresh_ids(archive, self.archive_lock, self._swap_ready, self._swap_wait)`; a non-empty result does
`_refreshed += 1`; an exception is logged (warning, type and code) and never ends the program. Runs whether or
not `make_updater` returned an updater. `_swap_ready()` = `self._play_state() != config.PLAYING` (paused and
stopped are ready, as for the updater); `_swap_wait()` = `not self._stop.wait(SWAP_POLL)`.
`default_refresh(archive, lock, ready, wait)` = `archive.refresh_ids(lock, ready, wait)` when the archive has it,
else `[]`.

## Requirements
R1. `showdata` imports only `math`, `re`, `unicodedata`, `collections` (AST test); every regex is module-level
    compiled. Tests: `test/test_showdata.py`.
R2. `classify` gives every row of the brief's fixture table its listed kind (25 rows, parametrised), plus
    Ruling 2 edge rows (position words, two-mic matrix, `Audacity` in the source not AUD, `stream_only`;
    `kglw2016-05-06.ck950sbd.matrix.tds.flac24` with no source -> MATRIX; `x.ck950sbd.flac` no source -> SBD;
    `x.audio.flac` no source -> not AUD; `x.matrix.flac` with source `Schoeps mk4 + AKG 414` -> AUD).
    Tests: `test/test_showdata.py`.
R3. `rank` meets the Rank contract: tiers; override both ways (≥1.0 and 3 reviews promotes; 0.99 or 2 reviews
    does not; exactly 1.0 promotes); ties by identifier in any input order; `avg_rating` 0 counts as no stars;
    unplayable last; within-tier order favourites > lossless > downloads on equal rating; shuffled input
    (50 seeded shuffles) of a date with equal-rated tapes (several starred tapes at the same avg, unrated tapes
    whose weighted equals a rated one, e.g. avgs 3.5 × 3 (= unrated 3.5) and 4.1 × 2) gives the same order every
    time; `weighted` uses the fixed prior (unrated 3.5, 4/4 = 23/6, unchanged by other tapes of the date); against
    an unrated top tape a 5.0/4 lower-tier tape is promoted, 5.0/3 not. 20,000 synthetic facts (fixed seed, 1-10
    per date) classified and ranked in < 2 s, best of 3 `perf_counter` runs (loose bound, commented).
    Tests: `test/test_showdata.py`.
R4. `GDTape` from a raw record keeps `source_text`, `scraped_venue`, `scraped_city`, `num_favorites`, `kind`; a
    record without them (old file) loads, gets its kind from identifier tokens and avg 0/reviews 0; the scrape
    field list holds `venue` and `coverage` and not `lineage`. Tests: `test/test_best_tape.py`.
R5. Through `rank_gd_tapes` on real `GDTape`s built from `gizz-table.json` and `gd1977-05-08.json` (each date's
    real records as fetched), each expected winner is first (else route back, Expected winners); `GDArchive`
    sorting and `resort_tape_date` use the same order; `compute_score` returns `solo_score`.
    Tests: `test/test_best_tape.py`.
R6. Venue: the pinned samples; `GDTape.venue()` never returns an identifier (no fields, no metadata -> `""`); set
    data still wins; cached metadata `None` values never show `None`. Tests: `test/test_showdata.py`,
    `test/test_best_tape.py`.
R7. Refresh (tmp folders, fake `download`): a folder without the marker is downloaded into `<C>_ids.refresh` and
    swapped only on success; a raising or incomplete download leaves every old file byte-identical and no
    `.refresh` folder; incomplete covers a missing period file, a file that is not JSON, a record missing an
    `REQUIRED_KEYS` key, and a count under `MIN_KEEP` (97 of 100 old fails, 98 passes); the marker is in the new
    folder; `recover_id_dir` restores `.old` when `id_dir` is missing and removes `.old` when `id_dir` has the
    marker; `ids_current` true after; `get_all_tapes` with a renamed folder uses the passed collection and period.
    Real `GDArchive` over tmp `<C>_ids` folders of `gizz-table.json` records (no faked `load_tapes` or
    `reload_from_disk`): success puts a tape found only in the new folder into `archive.tapes`, the three are new
    objects; failure after the swap (`Archivary.GDTape` patched to raise on its 3rd call; `os.rename` patched to
    raise on a swap's second rename): old folder back byte-identical, no `.old`/`.refresh`/`.failed`, the three
    the same objects, log `id refresh failed`, result `[]`. `unswap_id_dir` without `.old` removes only `.refresh`;
    `recover_id_dir` after a mid-unswap crash (`.old` + `.failed`; or unmarked `id_dir` + `.failed`) leaves the old
    files in `id_dir`, no `.failed`. Swap gate: `ready` False twice then True: no swap until True, old files
    byte-identical meanwhile; `ready` False on the re-check under `lock`: no swap, `lock` free during the next
    `wait`; `wait` False leaves the old folder and returns `[]`. Tests: `test/test_best_tape.py`.
R8. App refresh: `loaded` is posted while a blocking fake `refresh_ids` is still running; after it returns, `_idle`
    posts a `snapshot` and `_facts` is empty; the refresh runs with `make_updater` returning None; a raising
    refresh leaves the app running; the `ready` passed in is False while the controller's play state is `play`
    and True when paused or stopped; `stop()` makes `wait` return False. Tests: `test/test_best_tape_app.py`.
R9. `clean_track`: over every title in `titles.json`, no output is empty, holds a URL, an audio extension or a
    bare file code; ≥ 20 pinned pairs; the existing `test_ui_screens` table still passes except the
    `gd1977-05-08.mp3` row (now `Track n`); adversarial strings (32 × 50,000 chars) for `clean_track`,
    `clean_place` and `classify` finish < 1.0 s each set. Tests: `test/test_showdata.py`, `test/test_ui_screens.py`.
R10. Sonos queue titles: `_send_load` with a fake coordinator sends `clean_track` titles in both the DIDL and the
    plain-URI branch. Tests: `test/test_best_tape_app.py`.
R11. Tapes rows: `tape_row` names per `KIND_NAMES`; `tape_list(rows=...)` draws stars for 5, 3.5 and 0 and none
    for None; references `S08b-tape-list-stars` (sel on the 3.5 row), `S08c-tape-list-stars-5sel` (sel on the 5
    row), `S08d-tape-list-stars-0sel` (sel on the 0 row), each with the other rows unselected, match within the
    existing limits at 160x128; each name is in a `screens.py` docstring; `SCREEN_NAMES` = 61, lines/pictures =
    67; `_do_facts` fills `_rows` and the controller's `TapeList.rows`. Tests: `test/test_ui_screens.py`,
    `test/test_best_tape_app.py`.
R12. Chips: `_tags` gives `SBD` for SBD, `MTX` for MATRIX, none for others; `FLAC` only when
    `PlayerAdapter.lossless()` (Sonos, all FLAC URLs); a jack player never; `text_key` differs on `mtx`.
    Tests: `test/test_ui_screens.py`, `test/test_best_tape_app.py`.
R13. Sonos wait: with a saved room, `find_player` is not called before `_net` is set; three misses then the jack
    and one `sonos_missing`; found on try 2 -> no `sonos_missing`, jack never built; a `play` queued during the
    wait runs on the found room after; no saved room -> `make_player` at once; `stop()` during the wait ends
    `ui-player` within 2 s. Tests: `test/test_best_tape_app.py`.
R14. Import bounds: `text.py` may import `timemachine.showdata`; no other new `ui/` import of `Archivary` or
    `sonos`. Tests: `test/test_ui_screens.py`, `test/test_ui_app.py`.
R15. The full suite passes offline (`-p no_network`, JUnit XML) and `test_best_tape` ran. Tests: all of the above.
R16. Docs carry the Modified items; no shipped file mentions Relisten (owner ruling). Checked by review and
    `git diff main...HEAD -- timemachine docs README.md agents/IMPLEMENTATION.md test tools | grep -ci relisten`
    giving 0 (the release paths only; `plans/` holds the brief and spec, which name it).

## Out of scope (each asserted absent from the diff)
- `timemachine/livemusic.py`, `controls.py`, `GD.py`, `config.py`, `cloud_server/`: unchanged (Ruling 10; classic
  gets pick and venue via `Archivary.py`).
- `PLAY_LOSSLESS`, `_playable_formats` (both copies), `sonos.show_urls`, GZ-D-005 (Ruling 5).
- Phish.in, local and Plex archives; `BaseArchive.get_tape_dates`; `GDTape.get_metadata` title stripping.
- `sonos.py` beyond `_send_load`'s title (no change to `choose_player`, `find_rooms`, `PLAYER_SEARCH_SECONDS`).
- Menu-started Sonos setup; play state, saved show and options files.
- `lineage` or any other new item field; any Relisten code, server call, credit or name.
- Network in tests.

## Decisions beyond the brief (route-backs; the default applies unless the owner changes it)
- RB1. The "lossless file the output can use" term is output-independent: a tape with `Flac`/`24bit Flac` in its
  format. Reason: ranking runs once at load for every output, and Sonos' FLAC choice needs each file's STREAMINFO.
  Default/recommend: as stated (it is the 3rd tie-break, after rating and favourites).
- RB2. Only the gizz UI runs the refresh; classic never starts it (a classic fresh download still writes the
  marker). Reason: Ruling 10 "and nothing else". Default/recommend: as stated.
- RB3. The 1.0-star/3-review override applies only against the top tier; FM > AUD/UNKNOWN > WEBCAST stay strict.
  Default/recommend: as Ruling 3 words it.
- RB4. Venue city drop uses the city's first comma part as a whole word, so Asheville keeps its city
  (`ExploreAsheville.com Arena, Asheville, NC`) and Bonnaroo's festival text goes. Default/recommend: as pinned.
- RB5. Stars round to the nearest half (4.67 shows 4.5); a tape whose stars round to 0 shows 5 empty stars; the
  value line reads `★★★★½ (4) rest`. Default/recommend: as stated.

## Validation plan (`plans/best-tape/validation/`, pinned above; listing in `plans/best-tape/validation.listing`)
- `plan.json`: V1 (script, agent-run, planted pass from base output, `timeout_s` 640) and H1-H5 (owner-run, the brief's).
- `v1-best-tape-tests-pass.py`: V1; REQUIRED `test_best_tape`, `test_showdata`, `test_best_tape_app`; pytest limit 610 s.
- `no_network.py`: byte copy of wifi-setup's. `v1-planted-pass.xml`: base capture (811c629) plus passing REQUIRED cases.

</CRITICAL>
