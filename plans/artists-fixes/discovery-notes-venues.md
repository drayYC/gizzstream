# Discovery notes: artists-fixes, venue lines from titles and the one-time refresh (rulings 3, 4, 5)

Read-only. Base is main 07a810b. I read BRIEF.md, docs/CONTEXT.md, the relevant parts of docs/ARCHITECTURE.md, the code and the tests. No command was run. The one live fact I fetched is the Allman Brothers list from the archive.org scrape API, described at the end.

## Brief claims checked

| Claim in the brief | Result |
|---|---|
| `GDTape.__init__` keeps `scraped_venue` and `scraped_city` from `venue` and `coverage` (`Archivary.py:2214-2215`) | holds. `_scraped_text` is at `:2139`. |
| `GDArchive.date_order` sets each tape's `place` via `place_of` / `showdata.place` (`:1946-1961`, `:2173`) | holds. `place_of` is `:2171-2173`, called at `:1958`. It aggregates over every tape of one date, best first. |
| `GDTape.venue` (`:2397`) returns `place`, else the cached metadata venue, else "" | differs in an important detail. That path runs only when `set_data.n_sets == 0` (`:2403-2409`). When the show has set data, as the Dead, JGB and Ratdog rows do, it returns `set_data.location` as `"loc0, loc1, loc2"` (`:2411-2423`) and never reads `place`. See trap T1. |
| The scrape asks for the fields in `IATapeDownloader.__init__` (`:835-858`), which has no `title` | holds. The list is `:842-859` and ends with `venue`, `coverage`. |
| Of 110 stored Allman Brothers records about 8 have `venue` and 4 `coverage`; the titles carry the place | not verified on disk. My live fetch is consistent with it: most 1973-2014 rows have no venue or coverage, and the titles carry the place. The files `plans/artists-fixes/live/titles-*.json` are empty (`[]`, `summary.txt` is empty), so they give no fixture data yet. |
| The sample titles (Osees, KEXP, Yerba Buena and so on) | not checked. Only the Allman Brothers set was fetched. |
| `FIELDS_MARKER = "fields-v2"` (`:114`), `ids_current` (`:131`), `write_marker` (`:135`) | holds. |
| `refresh_ids` `:470`, swap only while nothing plays, `MIN_KEEP` 0.98 at `:119` | holds. The gate is `ready()` at `:486-493`. `MIN_KEEP` is applied at `:178`. |
| A folder without the marker is downloaded again once in the background | holds with limits. It covers only `GDArchive` folders (`stale_id_dirs` `:1979-1981`, which is `_period_files` non-empty and not `ids_current`), and only those in the loaded `COLLECTIONS`. The other archive classes (Phishin, Local, Plex) have no such method, and `getattr(a, "stale_id_dirs", list)` at `:477` skips them. See T2. |
| best-tape used this to add `venue` and `coverage` | holds. `agents/IMPLEMENTATION.md:44` and `docs/ARCHITECTURE.md:141` say so. |
| The Allman Brothers skips are right: 104 tribute records from 2019 on, nothing before 1973 | consistent with my fetch of the first ~150 rows. The first item is 1973-12-31. From 2019 on the rows are Elizabeth Reed, Idlewild and "Tribute: A Celebration..." items. The fetch was cut at ~150 rows, so the count 104 is unverified. |

## 1. Scrape fields to tape

**Field list.** `IATapeDownloader.__init__` (`Archivary.py:842-859`) asks for: identifier, date, avg_rating, num_reviews, num_favorites, stars, downloads, files_count, format, collection, source, subject, type, addeddate, venue, coverage. `title` must be added here. The list is joined into `self.parms["fields"]` (`:861-868`). The check tool has its own `FIELDS` constant (see item 4).

**What is stored on disk.** `store_metadata` (`:230-262`) dumps whole items with `json.dump(..., indent=2)` into `ids_<period>.json`. Periods are decades, or years for the `etree` and `georgeblood` collections (`YEARLY_COLLECTIONS` `:113`).
- A collection entry's items are stored untouched (`_wanted` `:90-92`, pinned by `test_artists.py:762`).
- A performer entry's items go through `artists.kept` (`artists.py:249-265`). That copies the whole dict, so the title is kept. It sets `date` to a string and normalises `collection` to a list that ends with the entry id.
- Nothing is capped on disk, so a raw `title` is stored in full. Disk growth is small (about 60 bytes times 18,000 for the Dead).
- `REQUIRED_KEYS` is identifier, date, addeddate, collection (`:120`). `title` must not be added to it. A record without a title is legal, and old records lack it until refreshed.

**Capping and cleaning of text.** `GDTape.__init__` runs each scraped text through `_scraped_text` (`:2139-2143`) with `SCRAPED_TEXT_MAX = 200` (`:2136`). A list gives its first item, None gives "", and anything else becomes `str(value)[:200]`. `clean_place` runs later, inside `showdata.place`. `title` should follow the same pattern as `:2213-2215`, for example `self.scraped_title = _scraped_text(raw_json.get("title"))`. There is no `title` attribute on tapes today. `BaseTape` has none (`:685-703`), and `.title` elsewhere is a track title, so use a new name.

**Multi-valued fields.** `venue`, `coverage`, `source` and `title` may arrive as lists, and the first item is taken. `date` and `collection` are also lists. `test_best_tape.py:71-77` pins the venue list case and the 200 cap.

**Where `scraped_venue` and `scraped_city` are read.** Only `place_of` (`:2173`). Tests read them at `test_best_tape.py:55,67,76`.

**Every consumer of `place`, `venue()` and `place_of`.**
- `GDArchive.date_order` sets `t.place = line` for every tape of a date (`:1958-1960`).
- `GDTape.venue()` is the one reader (`:2404`).
- Callers of `tape.venue()`: `ui/adapters.py:223`, `ui/app.py:698` and `:946`, `sonos.py:349`, `controls.py:169,173,311,315,1129`, `livemusic.py:256,403,758,762`, `cloud_server/app.py:64,164,215`, `update_cloud_meta.py:105`.
- So a venue computed in `place_of` reaches the new screen, Sonos and the classic screen alike (ARCHITECTURE line 140 says classic gets venue lines through `Archivary` alone).
- `place_of` is also reached from `reload_from_disk` (`:1992-2004`), through `date_order`. That is the refresh swap path.
- Phish, Local and Plex have their own `venue()` (`:1313`, `:1496`, `:1854`) and are not affected.

## 2. showdata.py

**`clean_place`** (`:207-218`): None gives "". It removes zero-width characters and control characters, replaces URLs (`www.` and `http`) with a space, and collapses spaces. It strips the edge characters `" ,;:|/\\-–—_"` (`_PLACE_EDGE` `:203`), strips a leading `.`, and removes a trailing `, USA` or `, U.S.A.` up to twice.
- It does not remove bare domains such as `ctnow.com`. One real ABB title reads "...ctnow.com Meadows Music Theatre...".
- It does not cap length. Input is already capped at 200 characters.

**`place`** (`:254-264`): takes `(venue, city)` pairs, best tape first. It cleans both, then takes the most common venue and the most common city, grouped by case-folded text with a leading "the " dropped. A tie goes to the earliest. The city is dropped when the venue contains it, or contains its first comma part, as a whole word (`_has_word` `:240-251`, hand-written to avoid pattern backtracking).

**Regex and limits rule.** The module docstring (`:3-5`) says every regex is compiled once at module level and is anchored or bounded, because archive text is untrusted.
- `test_showdata.py:35-46` fails if any `re.` call is anything but `re.compile` at module level. A name-stripping function therefore cannot build a pattern from the artist names. It needs hand-written `str.find` or casefold loops like `_has_word`.
- `test_showdata.py:556-568` runs each text function over 50,000-character adversarial strings and expects them to finish in under 1 s (best of 3). Add the new function to that parametrize list.

**AST import rule.** `test_showdata.py:25-32` asserts the imported module set is exactly `{math, re, unicodedata, collections}`. Importing `datetime`, `string` or anything else fails it. A date-recognising title function must use regexes only, or hand parsing.

**Importers.** `Archivary` and `sonos` import `showdata`, and so does `ui/text.py` (ARCHITECTURE lines 40 and 249). `Archivary.py:42-45` already imports `artists`, `config` and `showdata`.

**What a pure title function needs passed in.**
- The title.
- The artist names: `entry.name` (may be None), the id (for example `KingGizzardAndTheLizardWizard`, which is CamelCase, so a spaced or split form is needed), and `entry.performers` (a tuple, empty for collection entries). Titles also use shortened or odd forms the list does not have: "Allman Brothers" without "Band", "Allman Brothers Band", and "The ..." prefixes.
- The tape date, ISO `YYYY-MM-DD` (`GDTape.date`, `:2199`), so that the date can be dropped in any form. The real titles show `2013-02-16`, `9/10/2010`, `10/04/2008`, `06-22-2002`, `07.19.96`, `1994/08/30`, `March 21 2012`-style, `June 28, 1992`, `SATURDAY, FEBRUARY 11, 2023` and `'25`.
- The identifier, to refuse a result equal to it (the brief's "or the identifier" case).

**Where the caller gets them.** `GDTape` has `self.artist` (the entry id, `:2201-2203`), `self.date` and `self.identifier`. `artists.entry(id)` (`artists.py:168-172`) returns the `Entry` for collection, performer and phishin kinds, and None for ids outside the list. `artists.performer_entry` returns only performer entries. `Archivary` can call both, since `artists.py` is stdlib only and `timemachine`-free. `showdata` must receive the names as plain arguments.

**Artists outside the list and collection artists.**
- An id not in `artists.json` (a user-added `COLLECTIONS` entry) gives `entry()` None. The names come from the id alone.
- Collection entries have `performers == ()`. The first 8 shipped entries (Dead, Gizz, Phish, Billy Strings, WSP, D&C, JRAD, DSO) have `name` None, so only the CamelCase id is available.
- The brief says "when a tape has no scraped venue and no city" with no artist-kind limit. Applying it to collection artists is a behaviour decision. See open question O1.
- Dead: `set_data` covers most dates, so `place` is never read there (T1). On the rest, titles are often identifier-like, and the identifier guard handles that.
- Gizz: no set data (`GDSetBreaks(["KingGizzard..."])` gives `n_sets == 0` by test_best_tape.py:184-191). The fixtures `gizz-table.json` and `gd1977-05-08.json` carry **no `title` field**, so existing tests cannot exercise the title path. Gizz records there all have venue and coverage.

## 3. Marker and refresh

**Definitions.**
- `FIELDS_MARKER = "fields-v2"` (`:114`). `ids_current` checks that the file exists in the folder (`:131-132`). `write_marker` creates an empty file (`:135-137`).
- `refresh_id_dir` (`:159-185`) downloads into `<id>_ids.refresh`. A refresh fails when a period file of the old folder is missing, when counts or records are bad, or when `new_count < 1` or below `MIN_KEEP * old_count`. On success it writes the marker into the `.refresh` folder only.
- `swap_id_dir` renames the old folder to `.old` and the `.refresh` folder into place. `drop_old_id_dir` runs after a successful reload. `recover_id_dir` runs at load, in `load_tapes` (`:2093`).
- `REQUIRED_KEYS = (identifier, date, addeddate, collection)` (`:120`), checked by `count_id_dir` (`:140-152`).

**A fresh download.** `load_current_tapes` writes the marker for a fresh download (`:2038-2048`), when `reload_ids` is set or the folder held no tape files. It marks only if at least one tape was downloaded. A folder that already holds some years is not marked. `test_best_tape.py:657-674` pins this.

**Every hard-coded `fields-v2`.** Only three places:
- Code: `Archivary.py:114`.
- Docs: `docs/ARCHITECTURE.md:102` (a table row), `docs/ARCHITECTURE.md:141` (the "Id refresh" paragraph), and `agents/IMPLEMENTATION.md:44` (an old change-log entry for best-tape). That entry is history, so leave it and add a new one.
- Tests: none. Every test uses the symbol `A.FIELDS_MARKER` or `A.ids_current` (`test_artists.py:849,857,947,977,995`; `test_best_tape.py:282,330,347,475,484,637,669,674`). Renaming the constant to `fields-v3` breaks none of them.
- The `plans/` files mention it, but they are history.
- Update the comment at `:114` and the docstring at `:1980`. Both say "venue and coverage fields".

**What happens to a v2 marker file left in a folder.**
- A refreshed folder is a new download, so after the swap it holds only the v3 marker. The `.old` folder with the v2 marker is dropped.
- A v2-marked folder that is never refreshed keeps the file. It is ignored, because `ids_current` looks only for v3, and the folder is stale until refreshed.
- With `with_latest` top-ups, `get_all_tapes` writes into an existing folder (`:2106`), so new records get titles and old ones do not. No new marker is written there.

**Folder order and one at a time.**
- `refresh_ids` (`:477-483`) builds `owners` in archive order, then `idpath` order, which follows the saved `COLLECTIONS` order (`ui/app.py:1200-1202`).
- It downloads each stale folder one after another, calling `refresh_id_dir(d, ... download_ids ...)` in a loop. Each download is synchronous and runs outside the lock.
- Only after every download has finished does it wait for `ready()` (not playing) and take the lock once. `_swap_and_reload(done)` (`:499-529`) then swaps all done folders together, with one reload. So 26 folders download one at a time, but swap together, not one by one.
- If a show plays, the `.refresh` folders wait in place. `_swap_wait` polls every `SWAP_POLL` seconds (`app.py:597-599`; ARCHITECTURE line 141 says 30 s). If the program stops first, the next boot deletes them and downloads again.
- Phish is not touched: its archive has no `stale_id_dirs` and its `idpath` is a string.
- Which folders: only those of the collections the box has loaded. Choosing one band refreshes that one. ALL BANDS (25 archive.org folders plus Phish) refreshes all of them. Picking a band restarts the program (`_do_artist` `app.py:781-794`), and the refresh starts after the next boot (`_start_refresh` `:578-584`).
- Date range: `default_archive` uses a start year of 1960 when every chosen name is in the list, else 1880 (`app.py:1184-1202`). Refresh downloads use `self.date_range` (`download_ids` `:1988-1990`). A pre-existing folder with a period file older than that range (for example `ids_1950.json`) fails the "missing period file" check and is retried at every boot. `docs/AddingArchives.md:31` documents this existing limit. It is not new.

**Request count per band** (`IATapeDownloader.get_all_tapes` `:918-991`, `count=10000`).
- One `_get_piece` call, then a loop while `current_rows < 1.25 * total`. When `total == count`, `1.0 < 1.25` holds, so the loop always runs at least once more.
- Performer entries stop when a page brings no new identifier (`test_artists.py:802-806`: two requests). Collection entries stop when a page adds no new tape (`n_tapes_added <= 0`).
- So at least 2 requests per band. A band over 10,000 records needs about 3 (the Dead, 18,000 records: page 1, page 2 from the last date, then a page with nothing new).
- With 25 archive.org folders that is roughly 50 to 60 requests. Each has a 60 s timeout (`PIECE_TIMEOUT` `:118`). On a network error or a 502 `_get_piece` sleeps 5 s times the try number, up to 4 retries (`:1067-1076`).
- Phish gets zero. The brief's "tested the refresh with fixtures" is easy with the existing `answers` helper, which yields at least 2 canned pages per folder.

## 4. tools/artists.py check

**Fetch.** `FIELDS = "identifier,title,date,addeddate,collection"` (`:25`). `fetch_pages(get, query)` (`:76-103`) follows the cursor with `count=10000`, `sorts=date asc` and a 60 s timeout. It stops at `MAX_PAGES = 500` or a repeated cursor. Failures print a safe message and exit 1.

**Print.** For each item (`command_check` `:112-137`) it prints `date<TAB>identifier<TAB>title(80 chars)<TAB>kept|skipped: why`, sorted by (undated, date, identifier). The last line is `found N, kept K, first year Y, last year Z`. `clean` (`:49-57`) takes the first element of a list, collapses whitespace, drops non-printable characters, and cuts to the width. The title is cut at 80. A venue line should be computed from the uncut title.

**How it loads `artists.py`.** `load_reader()` (`:37-46`) uses `importlib.util.spec_from_file_location(READER_NAME, READER_FILE)`, registers the module in `sys.modules` under `_gizzstream_artist_reader` (a dataclass needs it), and pops it on failure. `main` pops it in `finally` (`:170-171`). `READER_FILE = tools/../timemachine/artists.py`. `tools/ui_switch.py:50` does the same for its helper.

**Calling showdata without the package.** Load `timemachine/showdata.py` the same way, for example as `_gizzstream_showdata`.
- `timemachine/__init__.py` has no imports, so the package import itself would be harmless. The pattern in the tool avoids needing `sys.path`, and `python -I` is used by the script tests (`test_artists.py:1369-1380`).
- `showdata` is stdlib only and has no dataclasses. Registration is optional, but pop it in `finally` like the reader.
- The tool needs the venue and coverage fields to apply "scraped wins", so `FIELDS` must grow to include `venue,coverage`. `test_artists.py:1201` pins the exact set `{identifier, title, date, addeddate, collection}` and must be updated.
- The tool would use the same names logic as `GDTape`: `entry.name`, the id, and `entry.performers`, which come from the already-loaded `Entry`. For a performer entry the names come straight from `reader`. The same "pairs then title fallback" rule has to be shared. Put it in showdata so the box and the tool cannot disagree. A function that takes `(title, names, date, identifier)` and returns a line fits the tool and the box.
- The tool test `test_r10_the_tool_leaves_the_module_table_and_the_package_reader_alone` (`:1358-1366`) asserts `READER_NAME not in sys.modules` after a run. Add the same check for the new module name.

## 5. Tests and fixtures

**Tests that pin the field list, marker, venue or check output.**
- `test_best_tape.py:45-48` `test_scrape_fields__venue_and_coverage_in_and_lineage_out`: asserts `venue` and `coverage` are in the field list and `lineage` is not. Unaffected by adding `title`. Add a new assertion for `title`.
- `test_best_tape.py:51-58`, `:61-68`, `:71-77`: the tape keeps the scraped fields. Line 73 pins `venue=["First","Second"]` giving "First", and a source cap of 200.
- `test_best_tape.py:184-213`: venue line tests. `:184` gives one venue line per Gizz date and never the identifier. `:194` gives "" when fields and metadata are absent. `:201` never shows None. `:210` says set data still wins ("Cornell" in venue even with `t.place` set).
- `test_best_tape.py:236-421`: the `refresh_id_dir`, swap and recover tests (marker through `A.ids_current`, 98% bound at `:315-321`). They are symbolic and unaffected.
- `test_best_tape.py:422-651`: the real-archive `World` tests (`:473` unmarked folder is stale, `:478` swap and reload, gates, rollbacks). Symbolic.
- `test_best_tape.py:657-674`: a fresh download is marked and existing files are not.
- `test_artists.py:849,857,947`: marker presence and absence with `A.FIELDS_MARKER`. Symbolic.
- `test_artists.py:963-997`: a refreshed performer folder is swapped in and tagged; a refresh is refused when the old folder has a period file that only held filtered items. Both use `A.ids_current` and `refreshed_world` (`:950`). A new `fields-v3` test can reuse them.
- `test_artists.py:1034-1041`: JGB set breaks and "Sophie's, Palo Alto, CA" (set data wins over scraped).
- `test_artists.py:1163-1191`: pins the exact `check` output lines.
- `test_artists.py:1194-1203`: pins the exact `FIELDS` set, `count >= 100`, no cursor on the first call and `timeout == 60`.
- `test_artists.py:1206-1216`, `:1219-1231` (title cleaned and cut at 80, takes the first list item), `:1234-1242`, `:1344-1355` (writes nothing), `:1358-1366`, `:1369-1380` (runs as a script under `python -I`).
- `test_artists.py:1895-1923`: the docs tests. `:1917-1923` fails if `ARCHITECTURE.md` or `UI.md` contains `"19 px"`. Ruling 9d's Collecting text must avoid that string in docs, or the test must be updated.
- `test_showdata.py:25-32` (import set), `:35-46` (regex rule), `:370-412` (`place` and `clean_place` tables), `:556-568` (adversarial inputs).
- `test_ui_app.py:796-813`: a fake tape with `place` and `venue()`. Unaffected.
- `test_sonos.py`, `test_show_end.py` and others hold fake `venue()` methods. They do not read the scrape fields.

**Fixtures of scrapes in test/fixtures.**
- `best_tape/gd1977-05-08.json` and `best_tape/gizz-table.json`: real archive.org records with `venue`, `coverage` and `source`, and no `title`. Dates there are like `"2015-06-12T00:00:00Z"`. The Gizz set includes a record whose identifier is `20240413_20240413_1941`, which is an identifier-only name.
- `best_tape/titles.json`: track titles, not item titles.
- No fixture holds an item `title`. The fixture table for ruling 3 must be new data. `plans/artists-fixes/live/` is empty. The build has to produce it, from `tools/artists.py check` or its own fetch.

**Helpers to reuse for `test/test_artists_fixes.py`** (`test/__init__.py` exists, but these are module-level helpers in test files, so copy them or import from the module).
- `test_artists.py`: `raw(identifier, date, **over)` (`:573`), `Reply` and `Answers` and the `answers` fixture (`:533-570`, which patches `A.requests.get`), `perf_list` (`:731`), `write_list`, `performer`, `good`, `write_folder` (`:863`), `folder_bytes`, `refreshed_world` (`:950`), the autouse request guard `no_unfaked_requests` (`:62-67`), `frozen_today` (`:72-84`), `fresh_list`, `options`. For the tool: `tool`, `tool_list`, `FakeGet`, `FakeResponse`, `jgb_item`, `run_tool` (`:1075-1132`).
- `test_best_tape.py`: `load`, `make_tape`, `real_date`, `FakeArchive` (`:149`), `rec`, `write_ids`, `snapshot`, `siblings`, `World` (`:425-462`, it monkeypatches `GDArchive.download_ids`), and `set_data`.
- The autouse fixtures in `conftest.py:296-322` (screenshots, shell calls).

## Traps and findings

- **T1.** When `set_data.n_sets > 0`, `GDTape.venue()` returns the set-data location and never `place`. That is why JGB dates with set data already show a venue and the ones without show "Venue unknown". A title fallback placed in `place_of` fixes only the second group. It matches the brief ("some JGB ones"), but it means title-derived lines never win over set data. Test `test_best_tape.py:210` pins that.
- **T2.** The refresh covers only the folders of the chosen bands, GDArchive only, on each boot.
- **T3.** `place_of` runs once per date over every tape of that date. With ALL BANDS, one date can hold tapes from different artists (`GDTape.artist` per tape). A title fallback therefore needs the names per tape (from each tape's `self.artist`), not one name set per archive.
- **T4.** Titles cap at 200 characters and `_scraped_text` takes the first list item. A venue longer than the title's rest is not a concern, but clean first and then cut, not the reverse.
- **T5.** `test_artists.py:1201`, the exact field set of the tool, will fail once `venue,coverage` are added. That is an intended update (ruling 11 allows it). List it.
- **T6.** Docs: ARCHITECTURE lines 102 and 141 name `fields-v2` and must change. `test_artists.py:1917-1923` forbids "19 px" in ARCHITECTURE.md and UI.md.
- **T7.** A crash mid-swap leaves a `.old` folder beside a v2-marked folder from the previous release. `recover_id_dir` (`:217-220`) then sees an unmarked folder and refuses to touch it ("not touching it"), and `refresh_ids` skips it (`:480-481`). This is rare and needs a crash during the upgrade window. Mention it, no fix needed.
- **T8.** The classic screen also shows the new venue lines (same `tape.venue()`). The brief says the classic screen is not touched, which is true of the screen code, but its text will change for the new artists. Say so in REPORT.

## Open questions the rulings leave

- **O1 (behaviour).** Does the title fallback apply to collection artists (Dead, Gizz and the rest) and to ids outside the list, or only to the four performer artists? The ruling's wording is general. Collection ids have no `performers` and mostly no `name`, so only a split CamelCase id is available as a name. The fixture table covers only the four performer artists.
- **O2 (behaviour).** Per date or per tape for "scraped wins". `place_of` is per date. The safest rule is: build the title-derived venue only when no tape of the date has a scraped venue or city. Otherwise a tape with a title and another with scraped text would mix. State the rule in the title ruling.
- **O3 (behaviour).** Brackets: the ruling names `[...]` notes. The real titles also have round-bracket notes such as "(Mr. Sifter remaster)", "(Remastered by Mr. Sifter)" and "(FM)". "Allman Brothers Band 1990-08-24 (Remastered by Mr. Sifter)" should give no venue, but only if the round brackets go too. Decide whether `(...)` is stripped in general, which would lose "(Hall)"-style place text, or only when it holds words like remaster, FM, SBD, AUD.
- **O4 (behaviour).** Venue words after the band name that are not a place, for example "Allman Brothers Band Live at Wanee" (a festival, fine), "Another One For Woody, Roseland Ballroom, New York, NY", "Madison Blues Fest", and "Allman Brothers 07.19.96" (no place at all). The "only digits or the identifier gives none" rule handles the last one, but the date forms must include `MM.DD.YY`.
- **O5 (detail).** Date forms to recognise: ISO, `M/D/YYYY`, `MM-DD-YYYY`, `MM.DD.YY`, `YYYY/MM/DD`, `Month D, YYYY` with an optional weekday, and `'YY`. The tape's own date is available to catch odd forms, but a title may also hold a date that differs from the item date (see `abb1997`/`1994-08-17` and `2000-09-23` rows in the live sample).
- **O6 (detail).** Words to drop besides "Live", "Live at", "Live @", "Live in" and "Session": a leading "on" before the date ("... on 1993-07-30"), "at", "in", "@", "~", "-", "LIVE" in capitals, and a trailing "(FM)". Case-insensitive matching is implied.
- **O7 (detail).** Where the title-derived line sits relative to the cached item-metadata venue in `GDTape.venue()`. As the `place` path comes first (`:2404`), a non-empty title line would hide a cached metadata venue. Only matters when the scrape has no venue but the item page has one. Unlikely, but state it.
- **O8 (detail).** How long a venue line can be after the title fallback. Titles can be 200 characters. The Dial draws its own line fitting, so this is cosmetic.
- **O9 (detail).** Names with apostrophes: Gov't Mule is written "Govt Mule", "Gov't Mule" and "Government Mule". The ruling says "any performer spelling". The list has all three. "Mule" titles were not fetched.
- **O10 (detail).** The `.refresh` folders hold full copies on the SD card while waiting to swap. 25 folders of mostly small JSON files is fine.

## Live data I did fetch

The archive.org scrape for the Allman Brothers query returned about 150 rows (fetched through the web tool, not the check tool, and cut at the count I asked for). It matches the brief's claims about venue and coverage. Useful real titles for the fixture table:
- "Allman Brothers Band 1973-12-31 Cow Palace San Francisco" (no venue field).
- "Allman Brothers Band Live at Concord Pavilion - Concord, CA, USA on 1989-08-10".
- "Allman Brothers Band 1990-08-24 (Remastered by Mr. Sifter)" (no place).
- "Allman Brothers 07.19.96" (no place).
- "Allman Brothers Band live at Chicago Theater on 06-22-2002".
- "Allman Brothers Band - July 31, 1999 Greek Theater, Los Angeles, CA (Mr. Sifter Remaster)" (scraped venue "Greek Theater" also present).
- "The Allman Brothers Band - The Beacon Theatre, New York, NY 2009-03-19".
- "Allman Brothers Band, 2001-08-26, ctnow.com Meadows Music Theatre, Hartford, CT".
- "The Allman Brothers Band 1994/08/30 New York State Fairgrounds, Syracuse, NY (Mr. Sifter remaster)".
- "Allman Brothers Band Live at Warren Haynes Christmas Jam @ The Asheville Civic Center on 2008-12-12".

The JGB, Osees and Gov't Mule title sets were not fetched. Per the ruling they should come from a live `tools/artists.py check` run during the build.

## Relevant files
- /Users/drayensor/dev/gizzstream/timemachine/Archivary.py
- /Users/drayensor/dev/gizzstream/timemachine/showdata.py
- /Users/drayensor/dev/gizzstream/timemachine/artists.py
- /Users/drayensor/dev/gizzstream/timemachine/metadata/artists.json
- /Users/drayensor/dev/gizzstream/tools/artists.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/app.py
- /Users/drayensor/dev/gizzstream/test/test_artists.py
- /Users/drayensor/dev/gizzstream/test/test_best_tape.py
- /Users/drayensor/dev/gizzstream/test/test_showdata.py
- /Users/drayensor/dev/gizzstream/test/fixtures/best_tape/
- /Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md
- /Users/drayensor/dev/gizzstream/agents/IMPLEMENTATION.md
