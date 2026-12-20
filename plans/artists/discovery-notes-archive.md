DISCOVERY NOTES, area "archive" (build `artists`, repo /Users/drayensor/dev/gizzstream, main = 7a55bf8). Read-only; nothing was run. All line numbers are from the files as read today.

## Brief claims checked (my area only)

- `Archivary.__init__` at `Archivary.py:290`: holds. Phish goes to `PhishinArchive` (`:318-323`), `Local_*` to `LocalArchive` (`:324`), `Plex_*` to `PlexArchive` (`:338`), every other name to one `GDArchive` (`:329-337`, `ia_collections` at `:310`).
- `GDArchive` at `:1868`: differs by one. The class line is `:1869`.
- `BaseArchive.__init__` at `:551`: holds. Correction: it does not make folders. It only builds `idpath` (`:568`, `:577`) and an `IATapeDownloader` (`:575`, `:581`). The folder is created by `store_metadata` (`:227`, `os.makedirs`).
- `_get_piece` at `:1009`: holds. Queries at `:1018` and `:1021`: hold.
- `_get_chunk`: the def is `:1046`; the `collection:` query is `:1059`. Holds.
- `get_all_tapes` at `:912`, `download_ids` at `:1944`, `refresh_ids` at `:464`, `Archivary_Updater` at `:2653`: all hold.
- "with_latest top-up of `Archivary_Updater`": correct in effect, but the chain is longer. `Archivary_Updater.update` calls `archive.load_archive(reload_ids=False, with_latest=True)` (`:2721`). That reaches `GDArchive.load_tapes` and then `self.downloader.get_all_tapes(meta_path, min_download_addeddate)` (`:2062`).
- "Collection taken from the folder name": holds for `get_all_tapes` when no `collection=` is passed (`:929`) and for `download_ids` (`:1947`).
- `load_current_tapes` filters at `:2032` and `:2037`: hold. `GDTape.artist` at `:2157`: holds.
- `_playable_formats` at `:684`: holds.
- `setup.py` `package_data` at `:61`: holds. It is an explicit list that includes `metadata/set_breaks.csv` (`:72`). It has no `artists.json`.
- "A collection with no `_ids` folder is downloaded at start": holds (`load_current_tapes`, `:1999`, `len(meta_files) == 0`).
- `app.installed_collections` at `ui/app.py:143`: holds (outside my area).
- `default_archive` at `app.py:1179` (brief says `:1178`): differs by one. The start-year logic is `:1182-1189`; the warning text is as quoted.
- I cannot check "unit 1 has no `~/.etree_collection_names.json`" or "the 8 folders on unit 1". Both are box facts.

## 1. Every path that downloads ids

All archive.org id downloads end in ONE method, `IATapeDownloader.get_all_tapes` (`:912`). The only collection name it has comes from the `collection=` argument, or else from the folder name: `os.path.basename(iddir).replace("_ids", "")` (`:929`). The downloader holds no per-name settings.

Callers of `get_all_tapes`:
- **First download.** `GDArchive.load_current_tapes` (`:1999-2009`) runs when `reload_ids` is set or `meta_files` (the `.json` files whose trailing integer is in `years_to_load`) is empty. The call is `self.downloader.get_all_tapes(meta_path, date_range=self.date_range)` (`:2005`). `date_range` is the app's tuple `(start, this_year)`, or `[1880, now]` when none is given (`:1989-1990`).
  - A marker file is written at `:2008-2009` only when the folder had no tape files before and `n_tapes > 0`.
  - The chain is: `Archivary.__init__` -> `GDArchive.__init__` (`:1897`) -> `load_archive` (`:1899`) -> `load_tapes` (`:2041`) -> `load_current_tapes`.
  - `load_tapes` loops over `self.idpath`, one folder per chosen name, in `collection_list` order. It first runs `recover_id_dir` on each (`:2049`).
- **Per-year gap fill** (`:2011-2014`). It applies only to folders named `etree_ids` or `georgeblood_ids`: `get_all_tapes(meta_path, date_range=[year])`.
- **with_latest top-up** (`:2056-2064`). The call is `get_all_tapes(meta_path, min_download_addeddate)` with no `date_range`, so the window is 1880-01-01 to today (`:931-933`).
  - `min_download_addeddate` is a `datetime` (max addeddate minus 1 hour). It is formatted by the f-string into the query as `YYYY-MM-DD HH:MM:SS[.ffffff]`.
  - The top-up never writes the marker. When it adds tapes, `load_current_tapes` runs again (`:2067`).
  - Callers of `with_latest=True`: the updater thread (`:2721`) and `Archivary(with_latest=True)`. `default_updater` (`app.py:1195`) builds the updater only if `AUTO_UPDATE_ARCHIVE` or `UPDATE_COLLECTIONS` is set. `Archivary_Updater.check_for_updates` also runs only when `AUTO_UPDATE_ARCHIVE` is on (`:2706`). `default_archive` passes `with_latest=False`.
- **UI-gizz id refresh.**
  - Chain: `app.default_refresh` (`:1156`) -> `Archivary.refresh_ids` (`:464`) -> `refresh_id_dir(d, lambda tmp: a.download_ids(d, tmp))` (`:476`) -> `GDArchive.download_ids` (`:1944-1951`).
  - `download_ids` takes the collection from the folder name (`:1947`), uses `to_year` only for `etree` or `georgeblood` and `to_decade` otherwise (`:1948`), and calls `get_all_tapes(into, date_range=self.date_range, collection=collection, period_func=period_func, timeout=PIECE_TIMEOUT)`. `PIECE_TIMEOUT` is 60 s.
  - The target is `<C>_ids.refresh`. Which folders are refreshed: `stale_id_dirs` (`:1940`), meaning an existing folder that has period files and no `fields-v2` marker.
  - `reload_from_disk` (`:1953`) re-reads through `load_current_tapes(False, meta_path=p)`. That call can itself download again if a folder has no matching period files.
- **`reload_ids`.** `__reload__` in `COLLECTIONS` is turned into `config.RELOAD_COLLECTIONS` (`main.py:55`). `default_archive` passes it as `reload_ids`. `load_current_tapes` then runs `os.system(f"rm -rf {meta_path}")` (`:2003`) and downloads again.
- **Classic UI.** `livemusic.py:1174` builds `Archivary(... with_latest=False, collection_list=COLLECTIONS, date_range=...)` and takes the same paths. `m78rpm.py:200` is similar. Phish and Local use their own downloaders, not this method.

**Query construction.** `_get_piece` (`:1009-1044`):
- `collection = self.collection_list if collection is None else collection` (`:1016`).
- Without top-up (`:1018`): `f"collection:{collection} AND date:[{min_date} TO {max_date}]"`.
- With top-up (`:1021`): the same, plus `f" AND addeddate:[{min_addeddate} TO {max_date}]"`.
- The query is set as `parms["q"]`. `get_all_tapes` calls `_get_piece` at `:947` and `:964`.

**Other scrape parameters** (`IATapeDownloader.__init__`, `:836-862`):
- `debug=false`, `xvar=production`, `total_only=false`, `count=10000`.
- `sorts = "date asc,avg_rating desc,num_favorites desc,downloads desc"`.
- `fields = identifier,date,avg_rating,num_reviews,num_favorites,stars,downloads,files_count,format,collection,source,subject,type,addeddate,venue,coverage`.
- There is no cursor in the `_get_piece` path. It uses `requests.get(self.api, params=parms, timeout=timeout)` with the module-level `requests`.
- `timeout` is None on first download and top-up; only refresh passes 60.
- Retry handling is at `:1023-1037`: it retries on an exception or a 502 with `time.sleep(5*n)`. Any other non-200 raises `Exception("Download", ...)` (`:1040-1042`).

**Paging loop** (`:947-969`):
- The first page sets `total` and `current_rows`, and `tapes = j["items"]` (unfiltered).
- `store_metadata` returns `n_tapes_added`.
- The loop continues only while `current_rows < 1.25 * total and n_tapes_added > 0` (`:960`). Each next page restarts from `tapes[-1]["date"][:10]`, which is a date overlap, not a cursor.
- So page termination depends on how many items were actually stored. `tapes[-1]["date"]` is read from the unfiltered page.
- With `count=10000`, a small artist is one page.

**Period-file naming and writing** (`store_metadata`, `:224-256`):
- `ids_<period>.json` in the folder. The period is `to_year(date)` for `etree` or `georgeblood` (`YEARLY_COLLECTIONS`, `:107`) and `to_decade(date)` (for example 1970) for every other folder. The choice is made from the folder name at `:955`, or from `period_func`.
- `to_year` and `to_decade` (`:77-86`): a list-valued date uses its first element. They then call `to_date(datestring[:10])`, which is `datetime.fromisoformat`. A malformed date raises `ValueError` and aborts the whole download.
- Existing period files are merged. Items already stored with the same identifier are replaced by the new copy, so there is de-duplication within a folder and period.
- A period file is written only if the net count grew (`n_period_tapes_added > 0`, `:241`), through a temp file in the same folder and `os.replace`.
- A fetched item whose identifier is already stored and whose period gains no new items is not rewritten.
- `os.makedirs(iddir)` runs on every `store_metadata` call, even with zero items. An empty folder is therefore created by a fruitless download.
- The marker file is `fields-v2` (`:108`, `write_marker` at `:129`).

**Dead code.**
- `IATapeDownloader._get_chunk` (`:1046`), `_get_tapes_year` (`:983`) and `get_tapes` (`:972`) have no callers anywhere in the repo (grep over `*.py`, `*.md`, `*.sh`). Only the brief mentions them.
- If they were ever called, `_get_chunk` would use `self.collection_list` (`:1059`). That is the single name string, or `"etree"` for a downloader built without a name (`:581`). It is not the folder name. It also uses a cursor.
- `Archivary.get_all_collection_names` / `save_all_collection_names` are live only for the `.etree_collection_names.json` file (see item 3).

## 2. How stored items are read back

`GDArchive.load_current_tapes` (`:1980-2039`), per folder:
- `meta_files` are the `.json` files whose trailing `_<int>` is in `years_to_load` (`:1995-1997`). A `.json` file with no integer suffix raises `ValueError`. Decade files are named for the decade (for example 1960), which must be inside `range(min(date_range), max(date_range)+1)`. With the current start of 1960 or 1880 it is. A start year such as 1969 would skip `ids_1960.json`.
- For each file in range: `addeddates.append(max([x["addeddate"] for x in chunk]))` (`:2031`). `max()` of an empty file raises `ValueError`, so an empty period file would break the load. `store_metadata` never writes one.
- Then the chunk is filtered: `[t for t in chunk if any(x in self.collection_list for x in t["collection"])]` (`:2032`, same at `:2037`).
  - `self.collection_list` is the whole chosen list of the `GDArchive`, not the folder's own name.
  - A record with `collection` as a bare string would iterate characters and be dropped. A record with no `collection` key raises `KeyError`.
  - So an item in folder A that also lists name B in its `collection` field is loaded from A when B is chosen too.
- `max_addeddate = max(addeddates) if len(tapes) > 0 else None` (`:2038`) is safe when nothing is kept.

`GDTape` (`:2132-2178`):
- Reads `date`, `identifier`, `avg_rating`, `format`, `collection`, `num_reviews`, `downloads`, `addeddate` by `raw_json.keys()`.
- `addeddate.startswith("0000")` is replaced by 1990 (`:2150`). A missing `addeddate` raises `AttributeError`. A missing `date` raises `AttributeError` at `:2153`.
- A list `date` takes its first element (`:2153`), then `[:10]`.
- **Artist** (`:2157-2159`): `colls[min([colls.index(c) if c in colls else 100 for c in self.collection])] if len(colls) > 1 else colls[0]`.
  - With ONE chosen name the artist is that name whatever the record says.
  - With more than one, it is the chosen name that comes first in `collection_list` order among the item's own collection names. This is the `collection_list` of the GDArchive, in `COLLECTIONS` order.
  - A string-valued `collection` iterates characters and reaches the sentinel 100 -> `IndexError`. A record with none of the chosen names would also hit 100, but the filter prevents that.
  - `stream_only()` (`:2176`) is `"stream_only" in self.collection`.
- `set_data = set_data.get_date(self.artist, self.date)` (`:2160`). The set-break csv is keyed by the `artist` column (see item 3).

**Two folders, one identifier.** `load_tapes` extends `all_loaded_tapes` per folder (`:2068`) with no de-duplication across folders, and builds one `GDTape` per record (`:2074`). `reload_from_disk` does the same (`:1958-1960`).
- `rank_gd_tapes` (`:2116`) keeps both copies, using per-identifier lists (the test `test_rank__two_tapes_with_one_identifier_both_survive` pins this).
- `Snapshot.of` (`ui/adapters.py:42-51`) counts every tape in `tapes[d]` and `band_tapes`, but `artists` is de-duplicated per artist.
- Today, an item that carries two chosen collection names and sits in both folders gives two tapes with the SAME artist. A date then reports one band and two tapes.
- With the planned tag (each folder's copy gets only its own `id` added to the item's real `collection`), the two copies resolve to different artists whenever the raw collection holds neither name, or to the first one in list order when it holds one of them. The same identifier then appears under two bands, so ALL BANDS shows `N BANDS` for that date.

**Missing or odd values.**
- A missing date: such an item is not returned by the `date:[...]` range query, so none is stored.
- A list-valued date: handled in `to_year`, `to_decade` and `GDTape` (first element). The paging step `min_date_field[:10]` (`:963`) would slice a list instead, which would produce a non-date `min_date`.
- Collection as a list versus a string: the code assumes a list everywhere (`:2032`, `:2158`, `:2177`, and `Archivary.sort_across_collection`, `:417`, which does `in t.collection`). The fixtures use lists, for example `["KingGizzardAndTheLizardWizard", "etree"]`. I did not verify whether archive.org returns a bare string for an item with a single collection; the live-facts discoverer should.

## 3. Other places that assume a collection name is an archive.org collection

- **`Archivary.sort_across_collection`** (`:411-426`) and `resort_tape_date` (`:444-452`):
  - For each name in `collection_list`, it takes tapes where `c.replace("Local_","") in t.collection`.
  - A tape whose field holds two chosen names lands in both groups and is output twice.
  - A tape whose field holds none is dropped.
  - `max([...])` over an empty `collection_list` would fail.
  - It is applied in `get_tape_dates` only when more than one archive object exists (`:439-441`, for example Phish plus archive.org). `resort_tape_date` calls it always. `GDArchive.resort_tape_date` (`:1928`) is separate.
- **Set breaks.** `GDSetBreaks.get_artist_set_dict` (`:2605-2617`) matches `sd.artist == artist` against the `artist` column of `timemachine/metadata/set_breaks.csv`. `GDTape.artist` is the id.
  - The csv has 5387 `GratefulDead` rows. It also has rows whose artist is literally `Jerry Garcia Band` (with spaces; first row at csv line 1258, last around 6854). That is not the id `JerryGarciaBand`, so those set breaks will not apply to the new artist.
  - The 8 current ids total 5099 rows, which suggests ids are used for the others. I did not enumerate every distinct artist value in the csv.
- **Best tape.** `GDArchive.best_tape` (`:1967`) and `Archivary.best_tape` (`:386`) work on dates only, not on artist names. Ranking (`rank_gd_tapes`, `showdata.rank`) works on tape facts. `favored_taper()` (`:2102`) reads the `FAVORED_TAPER` option and does not use the collection.
- **`reload_from_disk`** (`:1953-1965`): rebuilds from `self.idpath` using `self.collection_list`. No assumption beyond item 2.
- **`recover_id_dir`** (`:205-215`) and the **swap and refresh helpers**: only path and file based. No collection comparison.
- **Refresh 98% check:** `count_id_dir` (`:134-146`) counts records and checks the keys `identifier`, `date`, `addeddate`, `collection` exist (`REQUIRED_KEYS`, `:114`). It does not check that `collection` holds any chosen name. A refreshed folder that lacks the tag would pass the check and then load as empty. `MIN_KEEP = 0.98` (`:113`).
- **fields-v2 marker** (`ids_current`, `write_marker`, `stale_id_dirs`, `:125-131`, `:1940`): written only on a fresh first download with `n_tapes > 0`, and by a successful refresh (`:174`). A folder with files and no marker is refreshed at every start under UI gizz until it is swapped.
- **`.etree_collection_names.json`.**
  - `default_archive` (`app.py:1182-1189`): start year 1960 only if every lower-cased name in `COLLECTIONS` is in the file's identifiers; any exception (missing file included) logs `collection names not read (%s); the date range starts in 1880` and keeps 1880.
  - `save_all_collection_names` (`:873`) writes it from `collection:etree AND mediatype:collection`. It is called from `load_current_tapes` only if `reload_ids`, or the file is missing and the path ends `etree_ids` (`:2016`).
  - Classic has its own copy of the logic: `livemusic.set_date_range` (`:1153`; falls back to 1880 on any error).
  - `serve_options.py:109-118`, `:572-594` validate options-page names against this file, so a non-etree-collection id would be rejected or fuzzy-matched there. Not touched by `artists`.
  - The start year only reaches `Archivary` as `date_range=(start, year)`. It sets `years_to_load` and the first-download query `min_date` of `{start}-01-01`. It does not change an entry's own `years` filter.
- **Classic livemusic paths:**
  - Artist menu: `downloaded_collections()` (`:985`) lists `_ids` folders plus configured names. `artist_display_name` (`:979`) uses a nickname dict and a CamelCase split.
  - `"GratefulDead" in archive.collection_list` (`:1241`, `:1251`).
  - Classic gets the new downloads for free through `Archivary` (ruling 8). Its artist list is not changed.
- **utils helpers** (`timemachine/utils.py`): nothing assumes collection names except `get_local_mode` (`:156`), which checks for `"Local_"` in `COLLECTIONS`. `get_version()` uses `pkg_resources.resource_filename("timemachine", ".latest_tag")` (`:80`).
- **Phish** is separate: `PhishinTapeDownloader`/`PhishinArchive` (`:756`, `:1139`) store with `collection=["Phish"]`, `artist = "Phish"` (`:1255-1256`). Its load does not filter by collection. It is not touched by the performer query.

## 4. Empty results and progress

- **Empty result.** `get_all_tapes` on a zero-item reply: `j["items"]` is `[]`, and `store_metadata` returns 0 (periods empty; no files written, but `os.makedirs` creates the empty folder). The loop does not run. The return is 0.
- `load_current_tapes`: `n_tapes == 0` -> no marker. With an empty folder, `os.listdir` finds nothing. `tapes` is `[]`, and `max_addeddate` is None (guarded, `:2038`). No `max([])`.
- `load_tapes`: `len(loaded_tapes) == 0` -> `progress(...)` still fires, then `continue` (`:2051-2054`). No error.
- Empty folder consequences:
  - It has no period files, so `meta_files` is empty at every start, and the download is attempted again at every start (never "first time only").
  - `app.installed_collections()` (`app.py:143-150`) lists it as installed, since it lists any `_ids` directory.
  - If every folder is empty, `GDArchive.dates` is empty. `Archivary` then sets `ia_archive = None` (`:370`), logs `All archives for collections ... are empty -- check the system!` (`:374`), and has `tape_dates = {}`, `dates = []`.
- **First and last period** are not chosen anywhere. Periods come from the items' own dates, and the request window comes from `date_range` (`:931-945`):
  - no `date_range`: 1880-01-01 to today.
  - 2 values: `{a}-01-01` to `{b}-12-31`.
  - 1 value: that year.
  - more than 2 values: one recursive call per year (`:937-942`).
- `date_range` is also used by `BaseArchive.__init__` (`:565`), and `PlexArchive` filters on `min`/`max` of it (`:1761-1763`).
- `date_range` use in the load (`:1989-1993`): `None` -> `[1880, now]`; an int -> `[int]`; length <= 2 -> `range(min, max+1)`; longer -> as given.
- `max()` of an empty list: only at `:2031` (empty period file) and `:421` (`sort_across_collection` with an empty `collection_list`). `:2038` is guarded.
- **Progress callback.**
  - Signature `progress(done, total, count)`, called once after each folder in `GDArchive.load_tapes` (`:2053`, `:2071`). `done` is 1-based, `total` is `len(self.idpath)`, `count` is `len(all_loaded_tapes)` so far.
  - `app.py:515`: `lambda done, total, count: self._post(("collecting", done, count))`. `total` is dropped. `on_collecting(self.collections, done, count)` (`app.py:364-365`; `states.py:293-297`) enters the `collecting` state and posts `Collecting(tuple(collections), done, count)`.
  - `screens.collecting` (`screens.py:548-582`): `done` is clamped to `[0, n-1]` and used as the index of the band "now loading", so the screen reads `done + 1`/`n`. The label is `band(collections[done])[0]`. Records are drawn at `14 + i*step`, `step = min(19, 150 // n)`, so n = 26 gives 5 px.
  - The collections list given to the screen is `self.collections` set in the constructor (`COLLECTIONS`), not the archive's `idpath` order. Phish is in `COLLECTIONS` but not in `idpath` (it is handled by `PhishinArchive`, and `PhishinArchive` is built first with NO progress calls, `:318-323`). So with Phish in the list, the label index runs one off after Phish's position. A first-ever Phish-only download shows no progress.
  - Progress is per folder, so one large first folder shows a static count until it finishes.
  - The progress parameter exists on `Archivary.__init__` (`:298`) and `GDArchive.__init__` (`:1880`). Classic passes none. `Archivary.load_archive` (the updater path) passes none.

## 5. Test seams

- **Import.** `from timemachine import Archivary as A` works under `test/conftest.py`. The conftest installs fakes for `board`, `digitalio`, `adafruit_rgb_display`, `gpiozero` and `mpv` before import (`conftest.py:232-248`). It replaces `os.system` with a recorder in every module except `test_archivary.py` (`:306-322`).
  - `config.py` imports `timemachine.GD` for `ROOT_DIR` (`config.py:13`, `GD.py:37`). `DB_PATH` is defined only if that import succeeds.
  - `test_archivary.py` runs `sudo` and the network, and is skipped unless `GIZZ_ARCHIVE_TESTS=1` (`conftest.py:254-273`). It has no fake-network tests.
  - `test_best_tape.py` sets `config.optd` with an autouse fixture: `monkeypatch.setattr(config, "optd", {"PLAY_LOSSLESS": False, "FAVORED_TAPER": []}, raising=False)` (`:24-26`).
- **How existing tests fake archive.org.**
  - No existing test patches `requests.get` for `IATapeDownloader` or checks a query string. `test_get_all_tapes__recursion_keeps_collection_period_and_timeout` (`test_best_tape.py:223-233`) patches `dl._get_piece` and `dl.store_metadata` on an `A.IATapeDownloader()` instance with a `FakeResponse` whose `json()` returns `{"total": 0, "count": 0, "items": []}`.
  - Archive.org replies are fixture JSON files, real scrapes: `test/fixtures/best_tape/gd1977-05-08.json`, `gizz-table.json` (records show `date: "2015-06-12T00:00:00Z"`, `collection: ["KingGizzardAndTheLizardWizard", "etree"]`, `addeddate`), and `titles.json`. The `rec(i)` helper (`:239`) builds minimal records with the four required keys.
  - Helpers there: `write_ids(folder, records, name)`, `snapshot(folder)`, `siblings(folder)`, `downloads(...)`.
  - `World` (`:425`) builds a real `GDArchive(dbpath=tmp, collection_list=["GratefulDead"])` over a temp `GratefulDead_ids`, wires it into `object.__new__(A.Archivary)`, and monkeypatches `A.GDArchive.download_ids`. That is the pattern to reuse for a refresh test.
  - `FakeArchive(A.GDArchive)` (`:149`) bypasses `__init__`.
  - `test_best_tape_app.py:243` fakes `load(progress)` with `progress(1, 1, 2)`.
- **For a new `test/test_artists.py`.**
  - To capture queries, patch `A.requests.get` (module attribute `requests` at `Archivary.py:29`). It is called as `requests.get(self.api, params=parms, timeout=timeout)` (`:1024`, `:1035`; `_get_chunk` calls it without `timeout`, `:1061`). The fake reply needs `status_code` (200), `json()` (`total`, `count`, `items`) and `.url` (logged at `:1039`).
  - For store paths: `tmp_path` plus `write_ids` and `GDArchive(dbpath=str(tmp_path), collection_list=[...])`.
  - The file name `test/test_artists.py` is declared in the brief as `test-file`.
  - Tests of ui files: `test/test_ui_app.py` (import-bound, around `:3549`) and `test/ui_fakes.py` belong to the UI discoverers. Existing tests that monkeypatch `config.DB_PATH` for `installed_collections`: `test_this_day.py:151`, `test_ui_app.py:920`.
- **Packaging checks.** `test/test_wifi_packaging.py` parses `setup.py` by `ast` and checks every `__init__.py` folder is in `packages` and `package_dir`. It does not check `package_data`.
- **Where a helper reading `artists.json` could live.**
  - The folder `timemachine/metadata/` is a package (it has `__init__.py`). The repo already reads package data two ways: `pkg_resources.resource_stream("timemachine.metadata", "set_breaks.csv")` (`:2587`) and `os.path.join(ROOT_DIR, "metadata")` as the default `dbpath` (`:292`, `:554`). `config.DB_PATH = ROOT_DIR/metadata` (`config.py:14`; it is also where the `<C>_ids` folders live).
  - Import graph at module level: `Archivary` imports `config`, `showdata`, `utils`. `config` imports `utils` and `timemachine.ui.optionsfile` (stdlib only). `utils` imports `config` (an existing cycle that works). `Archivary` does not import `ui`.
  - `ui/*.py` may import only stdlib, numpy, PIL and `timemachine.ui.*` at module level. Only `ui/app.py` and `ui/adapters.py` may import other `timemachine` modules, and `text.py` may import `timemachine.showdata` (`test_ui_app.py:3552-3554`; the AST test `import_bound`). So a helper outside `ui/` (in `config.py` or a new module that imports only the standard library) can be imported by `Archivary` and by `app.py` without a cycle. `menus.py` and `theme.py` cannot import it at module level; they would have to be given the data by `app.py`.
  - `setup.py` `package_data` for `timemachine` is an explicit file list (`:61-105`). `metadata/artists.json` is not there. The deploy command in the brief uses `pip install -e .`, which reads from the repo checkout. `package_data` matters only for a non-editable install.
- **.gitignore.**
  - The root `.gitignore` ignores `*_ids`, `*mp3`, `*ogg`, `*wav`, `timemachine/metadata/vcs/*`, `timemachine/metadata_orig/*`.
  - `timemachine/metadata/.gitignore` ignores `18*`, `19*`, `20*`, `*ids.json`, `*.mp3`, `*.ogg`, `*.pkl`, `*state.json`.
  - Neither matches `artists.json` or `tools/artists.py`.

## Risks and unknowns

1. **Paging loop and filtering.** The loop continues only while `n_tapes_added > 0` and reads `tapes[-1]["date"]` from the unfiltered page (`:960-969`). If the `years`/`skip` filter runs inside `store_metadata`, a page whose items are all dropped would stop paging early (`n_tapes_added` would be 0) even though more remain. Only matters when a result is more than one page (above 10000 items); the performer artists are small, but the Dead and Dead-and-Company folders are the collection path and unchanged.
2. **Top-up window.** The `with_latest` call passes no `date_range` (1880 to today) and a `datetime` addeddate. A performer top-up that does not apply the `years` filter would store items outside the artist's years, and would add the tag only if tagging also sits on that path.
3. **Empty or fully filtered artist.** An artist whose items are all dropped leaves an empty `<id>_ids` folder: the download is retried at every start, Collecting shows each time, the Archivary warning `All archives ... empty` can fire, and installed-folder listing treats it as installed. That is new behaviour for an artist with 0 kept items, though the brief leaves artists with fewer than 10 recordings out of the list.
4. **Tag on every path.** The refresh check only counts records and checks keys. If the tag is added anywhere other than the single `get_all_tapes`/`store_metadata` chokepoint, a refreshed performer folder would pass the 98% check and then load as empty because `load_current_tapes` would filter every record out (item 3).
5. **String-valued collection.** If archive.org returns a bare string for a single-collection item, an `audio`-only performer item would be dropped by the filter or crash `GDTape` (item 2). The tag step must produce a list. Unverified here.
6. **Overlap between folders.** The same identifier in two folders is kept twice (no cross-folder de-duplication). With the tag, the two copies can show as two different artists (`N BANDS` for one recording), or as the first name in list order if the raw collection holds a chosen name. Existing folders from the same collection already behave this way within one artist. A Jerry Garcia Band recording that is also in `GratefulDead` is likely.
7. **Set breaks.** `set_breaks.csv` has rows under the artist name `Jerry Garcia Band` (with spaces); the id will be `JerryGarciaBand`, so no set-break data will match. An owner-visible difference: set breaks missing for JGB, if anyone expects them.
8. **Start year.** Ruling 7 changes only `default_archive` (`app.py:1182-1189`). Classic `livemusic.set_date_range` keeps its own logic (and `1880` on error), which gives a different date range on the same box under classic; the brief says classic gets nothing else.
9. **Collecting screen.** Progress labels index `COLLECTIONS` while Phish has no entry in `idpath` and no progress; Phish is built first. Also one `progress` call per folder, so with ALL BANDS on a box lacking 15+ lists the screen shows only per-folder steps, and `step = min(19, 150 // n)` shrinks to 5 px at n = 26. A first download has `timeout=None` and no overall timeout (a dead socket would hang on Collecting), as today.
10. **Decade file names.** Non-etree folders store decade files (`ids_1990.json`), and `years_to_load` must contain the decade number. Current starts (1960 or 1880) are fine; a different start year would hide a decade file.
11. **Existing `_ids` folders for new ids.** A card that already holds an `AllmanBrothersBand_ids` folder (for example from the classic options page) was downloaded by `collection:` and its records carry the name natively. They are merged with new items by identifier on a later download. I cannot see what is on unit 1.
12. **Marker state of unit 1's 8 lists.** If any of the 8 existing folders lacks `fields-v2`, the UI-gizz refresh re-downloads it through `download_ids`, which for those ids is the unchanged collection query (ruling 5). I cannot tell from here which folders are marked.
13. **Unknown at this layer (not examined):** list ordering/sorting by `installed_names`, theme and Dial footer (other discoverers); what archive.org returns for `creator:` queries and how `collection` looks for audio-only items (live-facts discoverer). No command needs to run for my area; everything above is from reading the code.

Files read: /Users/drayensor/dev/gizzstream/plans/artists/BRIEF.md, /Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md ("Archives and tapes", "Id refresh", "Testing"), /Users/drayensor/dev/gizzstream/timemachine/Archivary.py, /Users/drayensor/dev/gizzstream/timemachine/config.py, /Users/drayensor/dev/gizzstream/timemachine/utils.py, /Users/drayensor/dev/gizzstream/setup.py, /Users/drayensor/dev/gizzstream/timemachine/ui/app.py (parts), /Users/drayensor/dev/gizzstream/timemachine/ui/adapters.py (Snapshot), /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py (collecting), /Users/drayensor/dev/gizzstream/timemachine/livemusic.py (classic paths), /Users/drayensor/dev/gizzstream/timemachine/main.py, /Users/drayensor/dev/gizzstream/test/conftest.py, /Users/drayensor/dev/gizzstream/test/test_best_tape.py, /Users/drayensor/dev/gizzstream/test/test_wifi_packaging.py, /Users/drayensor/dev/gizzstream/test/test_ui_app.py (import_bound), /Users/drayensor/dev/gizzstream/.gitignore, /Users/drayensor/dev/gizzstream/timemachine/metadata/.gitignore.
