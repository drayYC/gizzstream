---
brief: plans/artists-fixes/BRIEF.md
briefSha256: e9d53104ce400b7ea78709bfece50f114db884dd111642dc06a374216e8ae3e9
validationSha256: 9860863b41c7a5e3eba433c5cadf43bbc95df66c57654a34abd3b2c05fce3bc3
---
# Spec: artists-fixes (Year knob, footer, venues from titles, MP3-only tapes, Couldn't play, Collecting, map_track)

size: standard
build-type: follow-on

release: timemachine/ui/
release: timemachine/Archivary.py
release: timemachine/showdata.py
release: timemachine/artists.py
release: tools/artists.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_artists_fixes.py

Close limit: expected to exceed; Close cites the validator's run (R5).

## 1. TLDR

- On the new screen the Year knob moves between years that have a show for the chosen bands. With one band chosen,
  the Dial's footer, band name and day dots stay that band's own on an empty date.
- Tapes keep their archive.org `title`. When a date has no scraped venue or city, the venue line comes from the title.
  The id-folder marker becomes `fields-v3`, so the existing background refresh downloads every id folder once more.
- Tapes whose only audio is original MP3 or Ogg now get tracks. FLAC and Shorten tapes get the same tracks as today.
- Couldn't play says how to leave. Stop goes to the Dial on the failed date, and Month opens the menu.
- Collecting comes in with no crossfade and the record keeps turning. The count climbs while a band downloads, records
  step in one at a time, and from 9 bands up a 7-record window slides along the row.
- A speaker switch keeps the k-th "Jam" on the k-th "Jam".

Inputs: `BRIEF.md` (rulings 1-13, settled); `MEMO.md` (owner answer "As recommended": 1a, 2a, 3a, 4a; cited, not
reopened); `discovery-notes*.md`; `live/`. Plan: `PLAN.md`. Details decided here: `AMENDMENTS.md` (entries 1-21).
Change-log ids: D-641 to D-646. Line numbers are from `main` at 07a810b.

`validation/` (pinned above): `plan.json` (V1, V2, H1-H5 as the brief; no after-merge checks). Both script checks
are agent-run, `target_free`, python3 3.9-safe, no network; both fail at 07a810b with their signature.
- V1: `v1-artists-fixes-tests-pass.py` (pytest over `test/` from JUnit XML: a passing `test_r<n>_` for R1-R15 in
  `test_artists_fixes.py`; S03, S03b, S03c and S18 parity and the render-tool comparison; the progress call shape, the
  classic empty-year test, the docs pin, title_place's adversarial-text case; nothing failed or skipped; at least
  max(5313, collected) cases; no network), `no_network.py`, `count_collected.py` (artists' copies). `timeout_s` 1020
  (runs at 07a810b 307 s and 290 s; inner pytest limit 960 s). Planted pass `from: base-output`: `v1-base-cases.json`
  is the check's own `--keep-cases` capture at 07a810b (5313 passed, none failed or skipped), with
  `v1-planted-additions.json` (one case per R1-R15, S03b, S03c, title_place) put over it.
- V2: `v2-only-allowed-pictures-change.py`: S18 differs from 07a810b, S03b and S03c exist, and the other 73 base
  references and 25 out-of-scope files of section 4 are byte-equal (git blob ids read from 07a810b at run time;
  `timemachine/bin/update.sh` is not read). `timeout_s` 30 (runs 0.7 s and 0.2 s). Planted pass
  `v2-planted-pass.json` (`base-output`: the base's ids with only the three pictures' ids changed).

## 2. Delta

### 2.1 Modified: `timemachine/ui/adapters.py`: Year knob (ruling 1, D-641)

`DateModel.turn` (adapters.py:127): the show-year step replaces the clamp at :134. With no show-year in the direction
turned, `turn` returns before :136-138, so the date and `shownum` are kept. Otherwise :136-138 run as today (`shownum`
0) and the year branch of `_skip_empty_dates` (:196-201) lands, unchanged. Day, month, `set_date` and classic unchanged.

- `years = sorted(snap.years)` are the show-years of the chosen bands. ALL BANDS chooses every band.
- Turning forward by `steps`: the target is the `steps`-th year in `years` after the current year. If fewer are left,
  the target is the last one. If none is left, nothing changes: same date, same show.
- Turning backward works the same way, in the other direction.
- From an empty year, the first show-year in the direction turned counts as one step.
- Inside the target year the landing rule is today's: the first show at or after the current month, else the year's
  last show.

### 2.2 Modified: `timemachine/ui/states.py` `_post_dial`: footer on an empty date (ruling 2, memo 4a)

This applies when `snap.bands() == 1` and the date has no show:
- The band is the one in `snap.artists.values()`, passed as `ShowView.collection`.
- The year bars (span and color), the band name at the top, and the day dots then draw exactly as they do on a show
  date of that band. Only the venue lines differ.

Unchanged: ALL BANDS and several bands; `_year_span`'s signature (pinned at test_artists.py:1688-1742); `screens.dial`,
so S04c and S04d stay byte-equal.

### 2.3 Modified: `timemachine/Archivary.py`: title, venue from title, marker (rulings 3, 4, D-642)

- **Scrape fields** (:842-859): add `title`. It is not added to `REQUIRED_KEYS` (:120), so an older folder still
  loads.
- **On the tape**: `GDTape` keeps `self.scraped_title = _scraped_text(raw.get("title"))`, capped at `SCRAPED_TEXT_MAX`
  (200) like venue and coverage (beside :2213-2215).
- **Where the venue line comes from**, in `date_order`'s `place_of` (:1958, :2171-2173). Per date, in this order:
  1. Set-break data, as today. `GDTape.venue()` returns it first (:2397-2423).
  2. Scraped venue or coverage of any tape of that artist and date, as today.
  3. Only when neither exists: `showdata.title_place(title, names, iso_date, identifier)`. It is tried on that date's
     tapes in their existing order, and the first non-empty result is used.
- **The names passed**, built in `Archivary.py` from `artists.entry(GDTape.artist)`: `entry.name`, the id split at
  CamelCase (`AllmanBrothersBand` gives `Allman Brothers Band`) and each of `entry.performers`. For a collection
  artist with no entry, the names are the id and its split form.
- **Who gets the line**: every archive.org artist. Classic and Sonos read the same `venue()`, so they show the line too.
  Their code is not touched.
- **Marker**: `FIELDS_MARKER = "fields-v3"` (:114), with the comment at :114 and the docstring at :1980 updated.
  `ids_current`, `write_marker` and `refresh_ids` (:470-529) keep their rules (one folder at a time, swap all
  together, no swap while playing, `MIN_KEEP`). Phish (phish.in) has no id folder and is untouched.
- **Page size, per call** (memo 1a, D-644). The waiting load and the refresh share one `self.downloader`, so it is
  not a constructor setting:
  - `IATapeDownloader.get_all_tapes` (:918) and `_get_piece` (:1047) gain `page_size=10000` and `on_page=None`; the
    year split (:945) passes both on. `on_page(kept)` runs after each stored page with the tapes stored so far.
  - `GDArchive.load_current_tapes` (:2019) gains both and forwards them to its downloads (:2044, :2053) only when
    given, so every other call, and the fake at test_best_tape.py:662, is as today.
  - `GDArchive.load_tapes` passes `page_size=1000` and a page callback only when `progress` is given (the new
    screen's waiting load; classic passes none). `download_ids` (:1983), `with_latest` (:2106) and the tool keep 10,000.
- **Per-page report and start report** (ruling 9b, D-644):
  - `load_tapes` gains a keyword `started(index, total, count, collection)`, called before band `index` (1-based, in
    `idpath` order) is read or downloaded. The page callback calls `progress(index - 1, total, count + kept)`.
  - The pinned shape `progress(done, total, count)`, 3 positional arguments, is unchanged: test_ui_app.py:3537 still
    expects `[(1, 3, 2), (2, 3, 2), (3, 3, 4)]`; only its helper's fake `load_current_tapes` (:3532) gains `**kw`.
  - `started` goes through `Archivary.__init__` (:296-382), `GDArchive.__init__`, `load_archive` (:1938) and
    `load_tapes`, beside `progress`. With Phish chosen, `Archivary.__init__` reports Phish itself as band 1
    (`started` before `PhishinArchive` is built, `progress` after) and wraps the `GDArchive` callbacks to add 1 to the
    index and Phish's count and to use the chosen total: 26 bands give `x/26`, not `x/25`. Local_ and Plex_ are not
    reported, as today.
- **Freeze fix** (ruling 9a):
  - The cause found in PLAN T1 is fixed in the loader path. For example: parse, build and store in pieces, and yield
    the GIL between pieces.
  - Acceptance is R11's stall bound.
  - Whatever is found is recorded in `plans/artists-fixes/freeze-measure.txt` and in REPORT 7.

### 2.4 Modified: `timemachine/Archivary.py` `get_metadata` / `append_track`: MP3-only tapes (ruling 6, D-643)

- **Admission**: a file is admitted as an original track when all of these hold:
  - `source == "original"`;
  - it has no `original` key;
  - its format is in `("VBR MP3", "MP3", "Ogg Vorbis")`;
  - the item's `files` hold no original in a lossless format (`Flac`, `24bit Flac`, `Shorten`, `WAVE`, `AIFF`,
    `Apple Lossless Audio`).
  
  Its `original` is its own name. A pre-pass over `page_meta["files"]` decides the last condition.
- **Plumbing**: `append_track` gains a keyword `admit_original=False`, and `get_metadata` (:2343) passes the pre-pass
  result. Such a file passes the check at :2376. No key is added to its dict: `GDTrack.__init__` already sets
  `.original` from the name (:2538-2539), so `write_metadata(page_meta)` (:2359) writes no new key.
- **Joining**: a derived file whose `original` names that file joins the same `GDTrack` as another format, whichever
  of the two is listed first. A file never gives a second track.
- **Never admitted**: non-audio originals (images, text, `.ffp`, `.md5`, `.txt`); `64Kbps MP3` and `320Kbps MP3`
  (not playable formats today); any original when the item has a lossless original.
- **Unchanged**: FLAC and Shorten items (the same tracks, order, titles and files, with or without `PLAY_LOSSLESS`);
  the `_78` skip, the title clean-up and `reorder_tracks`; `GD.py` and `sonos.py` (the jack plays through
  `GD.extract_urls`, and Sonos keeps its FLAC-else-MP3 rule).
- **Phish**: tapes from phish.in never call `append_track` and are unaffected.

### 2.5 Added: `timemachine/showdata.py` `title_place` (ruling 3, D-642)

`title_place(title: str, names, iso_date: str, identifier: str) -> str`. It is pure and stdlib, and returns `""` for
no venue.

**Steps, in order**:
1. NFKC-normalise the title and fold whitespace.
2. Drop every `[...]` note.
3. Drop a `(...)` group only when it is a recording note: it holds a date, `SBD`, `AUD`, `Matrix`, `FM`, `bit`, `kHz`,
   `Remaster`, `set`, `disc` or `source` (case ignored). `(Reading, PA)` stays.
4. Drop each name in `names`, case and punctuation ignored. A leading `The ` or `Thee ` before a name goes with it.
5. Drop dates in any common form, including ones that differ from `iso_date`:
   - `2013-02-16`, `1994/08/30`, `2015-09.12`, `1975-09-xx`;
   - `9/10/2010`, `06.20.98`, `9-30-14`;
   - `July 31, 1999`, `26 Ocobter 2025` (a month word within edit distance 2);
   - `'25`;
   - a bare 4-digit year from 1900 to 2100.
6. Drop the words `Live`, `Live at`, `Live @`, `Live in`, `Live from`, `on`, `at`, `@` at either end, and `Session` or
   `Sessions` anywhere.
7. Strip leading and trailing separators: `-`, `–`, `—`, `:`, `,`, `|`, `/`, `@`, `.` and spaces.
8. Clean with `clean_place`.

**No venue**: the function returns `""` when what is left is empty, digits and separators only, equal to `identifier`
(case ignored), or `Unknown Venue` or `Unknown`.

**Module rules** (test_showdata.py:25-46, :556-568):
- The only imports are `math`, `re`, `unicodedata` and `collections`.
- Every pattern is a module-level `re.compile`.
- Matching is written like `_has_word` (:240-251), with no nested unbounded quantifiers.
- `title_place` joins the adversarial-text test: each 50,000-character set finishes in under 1 s.

### 2.6 Modified: `tools/artists.py` (ruling 5)

- `FIELDS` (:25) gains `venue,coverage`. The pin at test_artists.py:1201 is updated.
- `check` prints, for each kept item, the venue line the box would show. The rule is 2.3 step 2, else `title_place`.
- `showdata` is loaded by file path as `_gizzstream_showdata` and popped from `sys.modules` in `finally`, as
  `load_reader` does (:37-46). Test :1358-1366 still holds.
- The existing output lines (test_artists.py:1163-1191) gain the venue text and stay pinned in their new form.

### 2.7 Modified: `timemachine/ui/states.py`: Couldn't play (ruling 7, D-645)

- **Hint**: `_cant_play` (:834-839) uses `SELECT tries again · STOP goes back`. It wraps to at most 2 lines in
  TEXT(12) and draws the U+00B7 glyph (no `.notdef` box).
- **Stop** in `cantplay`:
  1. `model.set_date(fromisoformat(loading.iso), loading.shownum)`; when `loading` is None, the model's date and show
     are kept (as `_cant_play` falls back to `model.fmtdate()`, :835);
  2. `_cancel_load`;
  3. `_enter("dial")`;
  4. post the Dial.
  
  Nothing loads or plays. A show that was already playing before the failed load keeps playing.
- **Month** in `cantplay`: the same first three steps, then `_menu_open` (:1436) with origin `dial`.
- **Unchanged**: a date-knob turn still leaves to the Dial, and Select still retries. Every other button stays dead
  (`PRESS["cantplay"]` at :1907 gains only `stop` and `month`).
- Classic is untouched.

### 2.8 Modified: `timemachine/ui/app.py` `map_track` (ruling 10, D-646)

`map_track(old, new, track)` (:167-173). Its only caller, :821, is unchanged.
- When `old != new` and `old[track]` is in `new`: let k be how many times that title occurs in `old[:track]`. The
  result is the index of its k-th occurrence in `new`.
- When `new` has fewer than k+1 occurrences: today's index rule, clamped to `[0, len(new)-1]`.
- Equal lists: the same index.

### 2.9 Modified: `timemachine/ui/app.py`, `anim.py`, `render.py`, `screens.py`: Collecting (ruling 9, memo 1a-3a, D-644)

**Loader side (`app.py` `_load` :520, `_receive` :369-370, `default_archive` :1184-1202)**:
- The 3-argument lambda at :520 becomes `progress(done, total, count, loading=None)`. It adds each `loading` name to
  a load-order list and posts `("collecting", done, count, order)`; `_receive` passes it on, and
  `on_collecting(collections, done, count=None, order=())` posts `Collecting(collections, done, count, order)`.
- `anim.Collecting` and `screens.collecting` gain a last `order=()`: band i's name and record come from `order[i]`
  when present, else `collections[i]` as today. The equality at test_ui_app.py:380 and the calls at
  test_fix_pack.py:838 and :2042 hold unchanged. The fake loaders (test_ui_app.py:1311, test_best_tape_app.py:243)
  still call `progress` with 3 positional arguments, unchanged.
- `default_archive` passes `started=lambda i, t, c, name: progress(i - 1, t, c, loading=name)`, so Collecting posts
  as band 1 starts, with its name.

**No crossfade (9a2)**:
- `anim.Collecting` gains `crossfades = False`, like Landing and Opening. Its first frame replaces the panel.
- The renderer leaves no blend under it, also when a fade was mid-way on the render thread when Collecting arrived.
- The record's angle is kept in a `shared` key outside `anim.SCENES`, so a new post does not reset it to 0.

**Stepping (9c)**:
- The renderer keeps a shown index `s`. It moves by at most 1 every 0.15 s toward the posted index, and never past it.
- The counter `s+1/n`, the name and the ring follow `s`. The count of shows is the posted count.
- When the loader finishes, the Dial opens at once and any steps not yet shown are dropped.

**Drawing (`screens.collecting`, 9d)**:
- **n ≤ 8**: today's drawing, unchanged (step `min(19, 150 // n)`; 8 bands at 18 px). `S03-collecting` is byte-equal.
- **n ≥ 9**: a window of 7 records at 19 px. The centres are `(14 + j * 19, 114)` for j = 0..6.
  - The window starts at `first = clamp(s - 3, 0, n - 7)`. Slot j shows band `first + j`: done bands as records, band
    `s` turning in its INK ring, later bands as FAINT rings.
  - On the y = 88 line, "First time only" is centred. A muted TEXT(12, Medium) `+first` is drawn at x = 5 when
    `first > 0`, and `+(n - 7 - first)` right-aligned at W - 5 when that is above 0.
  - Nothing overlaps: the records, labels and text stay inside the panel and apart.
- Counter, label, count and name positions are as today.

**Pushed box (9e)**:
- On a frame where only the angle changes, the box is the turning record's: `(3 + slot * step, 103, 22, 22)`.
- On a frame where `s`, the window, the count or the name changes, the whole panel is pushed. No stale piece remains.

**Samples (`test/ui_samples.py`)**:
- `S03b-collecting-many`: 26 bands, band 13 loading (`s = 12`). The window is 9..15, with `+9` and `+10`.
- `S03c-collecting-many-start`: 26 bands, band 1 (`s = 0`), with `+19` on the right only.
- Both are made with `tools/render_screens.py --update-references NAME` on the Mac (raqm).

### 2.10 Modified: tests (ruling 11)

These are updated, not deleted. Each is listed in REPORT 1, 6 and 7 with what changed.

- **test_ui_app.py**:
  - :3483 `test_date_parity__empty_year_is_passed_through` now expects the skip.
  - :3476 `..._day_month_and_year_sequences` and :3517 `..._leap_day_follows_the_reader`: year steps now compare with
    the show-year rule, and day and month steps still compare with the reader.
  - :2520-2539 couldnt_play: new hint, and `stop` and `month` taken out of the dead-button loop.
  - Kept unchanged (2.9): :380 `Collecting` equality; :3525-3541 progress pin, its helper's fake (:3532) gains `**kw`.
- **test/ui_samples.py**: S18 (:197) hint becomes `SELECT tries again · STOP goes back`; S03b, S03c added (2.9).
- **test_ui_render.py**: :2097 `test_collecting_box` and :2106, :2111, :2118; `BOXES["collecting"]` :315;
  `FIRST_REQUESTS` :1593.
- **test_ui_screens.py**: `SCREEN_NAMES` :504-516 gains the two names; the count at :543 goes from 68 to 70; the
  8-band text at :1657-1690 holds for 8 and gains n ≥ 9.
- **test_artists.py**: FIELDS :1201; `check` lines :1163-1191.
- **test_best_tape.py**: scrape fields :45-48.
- **test_showdata.py**: `title_place` is added to the adversarial parametrize at :556.
- **test_fix_pack.py**: `on_collecting` calls at :838 and :2042 kept unchanged.
- Every other test that fails because of rulings 1, 7 or 9 is updated, not deleted. Candidates are the
  `rig.turn("year")` users: test_ui_app.py :383 to :2249, test_fix_pack.py:1515-1730, test_this_day.py:460,
  test_ui_menus.py:569, test_ui_input.py:1269.
- The classic reader's tests stay unchanged.

### 2.11 Added: fixtures (`test/fixtures/artists_fixes/`)

- **MP3-only (ruling 8)**: `meta-wsp2014-10-05.dpa4023.mp3v0.json` and `meta-kglw2025-08-01.Soundboard.json`, copied
  from `live/` with `reviews` removed.
- **MP3 plus Ogg**: `meta-2017-10-29-ParkTheatre-...json` (Widespread Panic) and
  `meta-Live_at_The_Bell_House_442009-2511.json` (derived Ogg listed before and after its MP3), copied from `live/`.
- **FLAC-shaped (ruling 6 proof)**, fetched read-only once in PLAN T6, minus `reviews`:
  - a Dead SBD: `gd1977-05-08.sbd.cantor.sacks.266.shnf`, Shorten;
  - a Gizz FLAC: `kglw2024-09-01.SBD`;
  - a "Phish-shaped" etree item: FLAC originals, derived VBR MP3 and Ogg, two or more sets, several discs.
  
  If an identifier is gone, take the nearest of the same shape and name it in REPORT 5. H4's item page (PLAN T6) is
  kept the same way, minus `reviews`.
- **Before-equals-after (ruling 6)**: `golden-tracks.json` holds the track list (title, original, formats per track,
  order) of each FLAC-shaped fixture. It is made by the code at the base commit, with and without `PLAY_LOSSLESS`.
- **Titles (ruling 3)**: `titles.json`, one row per kept item of AllmanBrothersBand, JerryGarciaBand, Osees and
  GovtMule. Each row holds `{id, identifier, date, title, expected}`, from a live `tools/artists.py check` run. The
  `live/titles-*.json` copies are the fallback if archive.org is down, as REPORT 3 says.

### 2.12 Modified: docs

- **ARCHITECTURE.md**:
  - :102 and :141 change `fields-v2` to `fields-v3`, and say the lists also hold `title`.
  - "Dial footer and bands (GZ-D-044)" covers the empty date.
  - The loader progress covers start, per-page and Phish.
  - The new screen's Collecting has no crossfade.
- **UI.md**:
  - :573, :651 and :787 describe Collecting: stepping, the window, `+N`, no crossfade.
  - :850 describes Couldn't play's hint, Stop and Month.
  - The Year knob section describes the skip.
- **CODEMAP.md**: counts and the new function.
- **agents/IMPLEMENTATION.md**: a new history entry naming D-641 to D-646. The entry at :44 stays as written.
- **The "19 px" pin**: test_artists.py:1917-1923 forbids the string `19 px` in ARCHITECTURE.md and UI.md. Write
  "19 pixels" or the step formula instead.

### 2.13 Removed

- The new screen's pass-through of empty years on the Year knob.
- The hint "Press SELECT to try again" (`states.py`, `ui_samples.py`).
- The crossfade into Collecting.
- The per-post reset of the Collecting record's angle.

## 3. Requirements

All new tests go in `test/test_artists_fixes.py`, named `test_r<n>_...`, unless stated otherwise. No test uses the
network; clocks are fake; fixtures are in `test/fixtures/artists_fixes/`; run with
`~/.venvs/gizzstream/bin/python -m pytest`; never run `test/test_archivary.py` with `GIZZ_ARCHIVE_TESTS=1`.

| # | Requirement (rulings, memo) | Tests cover |
| --- | --- | --- |
| R1 | The Year knob moves by show-years (1). | Osees-shaped fixture (list years 1997-2026; recordings 2009, 2010, 2013, 2022-2026): forward from 2009 visits 2010, 2013, 2022 ... 2026, then stays; back the same way; 3 detents from 2010 land on 2023; 9 detents from 2013 stop at 2026; from an empty year (2015) forward goes to 2022 and back to 2013; month landing rule (first at or after, else last); ALL BANDS moves over the union; day and month knobs as before. Updated: test_ui_app.py :3476, :3483, :3517. |
| R2 | Footer, name and dots on an empty date with one band (2, memo 4a). | Same Osees fixture: year-bar pixel rows, band name and day-dot colors equal on a show date and an empty date of the same year; ALL BANDS and two bands as before; S04c and S04d byte-equal. |
| R3 | `title` is scraped and kept (3, 4). | `title` in the scrape fields, not in `REQUIRED_KEYS`; `scraped_title` capped at 200; folder without `title` loads; test_best_tape.py :45-48 updated. |
| R4 | `title_place` as 2.5 (3). | `titles.json` table: every row equals `expected`; each date form of 2.5 once; `(Reading, PA)` kept; recording-note brackets dropped; `Unknown Venue`, digits-only and identifier-equal give `""`; adversarial 50,000 characters under 1 s (in test_showdata.py); the module's import and regex rules still pass. |
| R5 | Venue precedence (3). | Set data beats scraped beats title (JGB date from `set_breaks.csv`); scraped venue on one tape of a date beats a title on another; title used when none; classic `venue()` gets the same line; a collection artist (Dead-shaped) with no venue gets the title line. |
| R6 | `fields-v3` refresh (4). | A folder with `fields-v2` only is refreshed once by the existing refresh, with its rules, and gets `fields-v3`; one with `fields-v3` is not; Phish untouched; test_artists.py marker tests pass against `A.FIELDS_MARKER`. |
| R7 | The tool prints the venue line (5). | `check` output per kept item with its venue line from fixtures; FIELDS pin updated (test_artists.py:1201, :1163-1191); `_gizzstream_showdata` not left in `sys.modules`. |
| R8 | MP3-only tapes get tracks; nothing else changes (6, 8). | Both MP3-only fixtures give one track per MP3 in order, each with its MP3 file; `GD.extract_urls` gives a URL per track; Sonos `show_urls` gives the MP3s; MP3 plus Ogg fixtures: one track per original, both formats, in either listing order; each FLAC-shaped fixture equals `golden-tracks.json` with and without `PLAY_LOSSLESS`; images, `.ffp`, `.md5`, `.txt` and `64Kbps MP3` never tracks; an item with a FLAC original and an MP3 original admits no MP3 original. |
| R9 | Couldn't play (7). | Hint text; wraps to at most 2 lines at TEXT(12); `·` glyph present in the font; Stop: state `dial`, model on the failed date and show, `loading` cleared, no load or play posted, an earlier playing show still playing; Month: menu open with origin `dial`; Select retries; a knob turn leaves to the Dial; every other button dead. Updated: test_ui_app.py:2520. |
| R10 | `map_track` k-th occurrence (10). | `[A, Jam, B, Jam, C]` to `[Jam, Jam, C]` (A and B dropped) maps 1 to 0, 3 to 1, 4 to 2; new list with one Jam maps the second Jam by the index rule, clamped; equal lists same index; empty new list 0. |
| R11 | The freeze is measured and fixed (9a). | Fake loader on a thread: one band in at least 5 pages with a 0.2 s wait each, then an 18,000-record Dead-shaped parse and store; the real render thread through Boot to Collecting. The largest gap between frames is at most 0.5 s on the Mac, taken as the best of 3 runs (the smallest of the three largest gaps); the 3 runs take under 30 s. The before and after numbers are written to `plans/artists-fixes/freeze-measure.txt`. |
| R12 | No ghost (9a2). | Render thread held mid-crossfade, then Collecting posted: the last panel picture equals a clean `screens.collecting` picture of that request; `Collecting.crossfades is False`; angle continues across two posts. |
| R13 | Progress, steps, window and box (9b-9e, memo 1a-3a). | `started` called before each band with Phish as band 1 of 26; waiting load asks for 1,000 records a page and refresh for 10,000; count rises per page; pinned `(done, total, count)` calls unchanged (test_ui_app.py:3537), fake loaders unchanged; three bands finishing in one call step 0.15 s apart, one at a time, never ahead; the Dial opens at once when loading ends; drawing at 1, 7, 8, 9, 13 and 26 bands inside the panel with no overlapping boxes; 8 bands byte-equal to today; `+N` values at s = 0, 3, 12, 25; boxes per 2.9. Updated: test_ui_render.py and test_ui_screens.py entries of 2.10. |
| R14 | Only the allowed pictures change (12). | `test/test_ui_screens.py` reference tests pass (70 names); an exact-bytes test in `test_artists_fixes.py`: every PNG under `test/reference/` at 07a810b (68 screens and the 6 anim strips A1-A3, A12-A14) except `S18-fetch-failed` has the SHA-256 it had then (those 73 kept in `test/fixtures/artists_fixes/reference-sha256.json`); `S03-collecting` is in that list; `S03b` and `S03c` are new. |
| R15 | Docs as 2.12. | `fields-v3` in ARCHITECTURE.md and no `fields-v2` except history; `19 px` absent (test_artists.py:1917-1923 passes); reviewer reads the rest. |
| R16 | Nothing else breaks (11). | Full suite once: no failure, `test/test_artists_fixes.py` ran; every updated test is listed in REPORT. |

Human checks: H1-H5 as in the brief, with the text unchanged. These are owner-run on unit 1 with the brief's deploy
command:
- The memo answers keep H5's "count climbs during each download" (1a).
- H4's route to Couldn't play is a date whose only tape has no playable audio under 2.4. PLAN T6 finds one and
  proves the route with a `test_r9_` case; REPORT 6 names it.

## 4. Out of scope (each absent from the diff)

- Classic screen code (`timemachine/main.py`, `controls.py`, the options page) and the classic reader's date rules.
- `timemachine/GD.py`, `timemachine/sonos.py`, `timemachine/config.py`, and Sonos's FLAC-else-MP3 rule.
- The Day and Month knobs, `set_date`, and the now-playing footer.
- Refresh rules other than the marker: swap timing, `MIN_KEEP`, the 98% rule and the 60 s request limit.
- `timemachine/metadata/artists.json`, `set_breaks.csv`, the best-tape pick and the period file format.
- Every reference picture except the three of R14.
- `test/conftest.py`, the installer and service files, `setup.py`, and `README.md`.

## 5. Decisions beyond the brief

There are no open behaviour-level choices: the memo settled four. The ids below go into the change log, and each is
also an AMENDMENTS entry:

- **D-641 Year knob over show-years.** `sorted(snap.years)` and bisect. A turn with too few years left stops at the
  last. From an empty year, the next show-year counts as one step. At the end, nothing moves.
- **D-642 Venue from title.** A pure `title_place` in `showdata.py`, used per date only when no tape of that artist
  and date has set data or scraped text; round brackets dropped only for recording notes; every archive.org artist and
  every reader of `venue()` gets the line. Trade-off: Dead-sized lists are touched for 28 dates; classic text changes.
- **D-643 MP3 admission.** Only lossy-playable originals, only on items with no lossless original, so FLAC and Shorten
  tapes stay identical even with `PLAY_LOSSLESS`. Cost: a mixed item (FLAC plus MP3 originals) gains no MP3s.
- **D-644 Collecting.** A start report as a separate keyword. 1,000-record pages, set per call, for the waiting load
  only. Phish counted as band 1. The renderer owns the 0.15 s stepping and the angle. Steps not yet shown are
  dropped when the Dial opens. A full-panel push when anything but the angle changes.
- **D-645 Couldn't play exits.** Stop and Month set the model to the failed date (kept as it is when `loading` is
  None) and clear `loading` before leaving. A show already playing keeps playing.
- **D-646 `map_track`.** k-th occurrence, with today's clamped index as the fallback.

These route back to the owner only if a reviewer finds one shown wrong. Each default above stands unless the owner
says otherwise.

## 6. Errors, security, limits

- **archive.org failure during the waiting download**: as today (the program exits and systemd restarts it).
  1,000-record pages mean more requests (Dead: about 19), each with today's timeout.
- **Titles are untrusted text**: capped at 200 and cleaned by `clean_place`. `title_place` is linear on adversarial
  input, and the tool's terminal clean-up applies.
- **Live archive.org use** is read-only and happens only in PLAN T6 (three item pages, plus at most one scrape query
  and one item page for H4's date) and T7 (`check` for four ids). No test holds a live count.
- No secret is read or printed. `update.sh` is not opened.
- **The 0.5 s bound is measured on the Mac**, best of 3, inside V1's full run. The fix aims at 0.25 s, so load
  noise does not reach the bound, and bounds the work per GIL hold rather than relying on Mac speed. H5 checks the Pi.

## 7. Notes for engineers

- **Ruling 13**: a denied scripted file change is made once with Edit or Write and reported; any other denial is
  final: stop, quote it, report, never a third way. Each goes under `## Mason friction`.
- **Import rule**: `ui` imports only stdlib, numpy and PIL, except `app.py` and `adapters.py` (test_ui_app.py:3549).
- **References**: `test_ui_screens.py` compares tolerantly; R14's SHA-256 test and `render_screens.py` `differs()`
  are exact. `reference-sha256.json` is made in PLAN T1, before any code change.
