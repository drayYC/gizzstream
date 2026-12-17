## Brief claims checked

Area: Archivary.py archive.org part, plus the hooks it reaches in ui/ and the classic callers. Repo at main 811c629. Nothing was run; this is all reading.

| Claim | Code now | Verdict |
|---|---|---|
| Gizz UI plays `tapes[0]` of `tape_dates[iso]` (`app.py _do_play :569`, `_pick`) | `_do_play` `app.py:569`. `_pick` `:590-597`: a Tapes-list row picks `tapes[row % n]`. Otherwise it takes the first tape of the artist at `shownum`, or `tapes[shownum % len]` when there is one artist. | holds. Detail: with several collections it is the first tape of that artist in the list. |
| List sorted once at load by `compute_score`, `BaseArchive.get_tape_dates :454-474` | `Archivary.py:454-474`. The sort is `sorted(v, key=methodcaller("compute_score"), reverse=True)` at `:469`. A bare `except Exception` at `:470-473` keeps the date unsorted and logs. | holds. Sorted twice at load, see item 1. |
| `GDArchive.best_tape`/`resort_tape_date` `:1720-1743` re-sort and load the first 3 tapes' tracks | `resort_tape_date` `:1720-1730` loads `t.tracks()` for `tapes[:3]` (network), re-sorts, and drops `_remove_from_archive` tapes. `best_tape` `:1732-1743`. | holds. `Archivary.best_tape :269-277` ignores `resort` (the call is commented out) and returns `tape_dates[date][0]`. The gizz UI's `best_tape(date, resort=False)` is this one, not `GDArchive.best_tape`. |
| `GDTape.compute_score :1892-1921` | `:1892-1921`. Base 3. +10 `stream_only`. `FAVORED_TAPER` points as substring match on the identifier, `:1899-1908`. When cached metadata is loaded: `+3*(title_fraction-1)` and `+min(20,len(_tracks))/4`. Then `+download_rate`, `+log(1+downloads)`, `+0.5*(avg_rating-2/sqrt(num_reviews))`. Returns -1 when `_remove_from_archive`. | holds |
| `download_rate` unbounded | `:1887`: `downloads / max(100, days since addeddate)`. The 100-day floor means a tape under 100 days old gets `downloads/100`. 15,463 downloads gives about 154 for a recent upload. | holds. The floor is worth knowing, and the real size is larger than "about 10". |
| `GDTape.__init__ :1855-1887` keeps `date identifier avg_rating format collection num_reviews downloads addeddate`; `num_reviews` defaults to 1, `avg_rating` to 2 | `attribs` at `:1860`. Defaults at `:1884-1886`: `avg_rating` 2, `num_reviews` 1, `downloads` 1. | holds. The scrape fields `source`, `num_favorites`, `stars`, `files_count`, `subject`, `type` are dropped. |
| `FAVORED_TAPER` default `["miller"]`, `config.py:72` | `config.py:72`. `PLAY_LOSSLESS` False at `:75`. Parsed as a list at `config.py:191-194`. | holds |
| `IATapeDownloader :651-683` asks for `identifier date avg_rating num_reviews num_favorites stars downloads files_count format collection source subject type addeddate` | Fields at `:658-673`, parms at `:675-682`. `venue` and `coverage` are not asked for. | holds |
| `store_metadata :107-138` writes a period file only when `n_period_tapes_added > 0` | `:107-139`. Condition at `:124`, with a NOTE comment saying so. Temp file in `iddir` via `mkstemp`, then `os.replace`, at `:129-132`. | holds. Detail: an existing entry with the same identifier is replaced by the new one (`:121`). So a re-download fixes fields only for periods that also gain a tape. |
| `GDTape.venue :2057-2085` uses set data, else cached item metadata, else the identifier | `:2057-2085`. `sd.n_sets == 0` means no set data (every non-Dead band). Cached metadata is read via `get_metadata(only_if_cached=True)`. Otherwise `return self.identifier` at `:2070-2071`, and also at `:2084` on any set-data error. | holds |
| `set_breaks.csv`: Dead-family bands only, no Gizz | Columns: `date,artist,event_id,venue,city,state,show_set,time,song,...`. Looked up by `GDSetBreaks.get_date(artist, date)` where `artist` is the collection name (`:1880`, `:2325`). A grep of the first 3 lines shows only GratefulDead. | holds for what I checked. I did not enumerate every artist value in the file (my regex was rejected). Confirm with a count of distinct `artist` values. |
| `GDTape.get_metadata` strips the prefix and extensions (`:2023-2027`) | Moved to `:2021-2026`. The prefix regex is `^[a-zA-Z]{2,5}_*\d{2}(?:\d{2})?[-.]\d{2}[-.]\d{2}[ ]*([td]\d*)*` at `:2025`. The extension regex is `(.flac)|(.mp3)|(.ogg)$` at `:2026`. It is unescaped and only the last alternative is anchored, so `.mp3` mid-title is also stripped. | holds, moved. Because of that regex, `gd1977-05-08.mp3` becomes `` (empty), not `gd1977-05-08`. The brief's "shows `gd1977-05-08`" is the case where the prefix regex does not match, for example 2-digit-year or other forms. The cleaner must handle both. |
| `BaseTape._playable_formats :505-509` | `:505-509`. The `config.optd["PLAY_LOSSLESS"]` check is in `BaseTape.__init__`. | holds |
| Venue call `ui/adapters.py venue :189` | `adapters.py:189-195`: `archive.best_tape(date, resort=False)`, then `tape.venue()`, with a bare `except` returning `""`. | holds |

## Mapping item 1: order and score

- **Load sort.** `BaseArchive.get_tape_dates` (`:454-474`) groups tapes by `tape.date`, then sorts each date. `georgeblood` skips the sort (`GDArchive.load_archive :1714-1716`).
- **Calls at load.** `compute_score` runs twice per tape at boot:
  - `GDArchive.__init__` goes to `load_archive` (`:1710`), then `get_tape_dates` (`:1717`). That is the first sort of all ~17,000 Dead tapes.
  - `Archivary.__init__` then calls `get_tape_dates` (`:261`), which calls `a.get_tape_dates()` on each archive (`:312`). That is the second.
  - Each updater run repeats both: `Archivary.load_archive :337-345` goes to `GDArchive.load_archive`, then to `get_tape_dates`.
  - `BaseTape.__repr__ :524-529` also calls it, but only when a tape is printed.
- **What each call costs.** `compute_score` calls `self.get_metadata(only_if_cached=True)` (`:1909`).
  - An uncached tape costs one `os.path.exists`.
  - A cached tape (`meta_path` = `<dbpath>/<year>/<month>/<id>.json`) loads the whole JSON, builds GDTracks and runs `insert_breaks` (difflib) in the sort key. It then sets `meta_loaded`, so a later call skips the load.
  - If the cached file is corrupt, the `except` at `:1966` falls through to `requests.get` at load time. That is a network call inside the sort.
- **Metadata-gated terms.** `contains_sound`, `title_fraction` and track count are used only when `meta_loaded` (`:1910-1915`). `contains_sound` (`:531-532`) does `set(self.format)`. When `format` is None it raises TypeError. That is swallowed by the `except` in `get_tape_dates`, leaving the whole date unsorted.
- **Playable-format demotion.** Without cached metadata, a tape with no playable format is not demoted, even though the scrape `format` list is available. This is a seam: `format` could drive the demotion without metadata.
- **`stream_only`** is `"stream_only" in self.collection` (`:1889-1890`). `collection` is the scrape list. It is the only SBD signal today, and the Dead only.
- **`FAVORED_TAPER`.** Read from `config.optd` on every score call (`:1899-1908`). It may be a str, list or dict, with points per taper. The match is a substring of the lowercased identifier.
- **`_remove_from_archive`.** Set in three places: `compute_score` at `:1912`; `remove_from_archive` at `:1935-1936`, called by `get_metadata` when the item has no `files` (`:1984-1987`); and `BaseTape.__init__ :519`. The score is -1 and `resort_tape_date` filters the tape out (`:1729`). The gizz UI does not filter at all: `_pick` and the Tapes list read `tape_dates` as sorted, so an unplayable tape is last but still listed.
- **Caching seam.** `GDTape.__init__` runs once per tape in `load_tapes :1834`. Kind and score parts could be computed there from `raw_json` and the identifier.
  - No other state is needed for the part that does not read metadata.
  - The metadata-gated terms (`title_fraction`, `_tracks`) must stay dynamic.
  - `load_tapes` rebuilds every GDTape when `n_tapes > 0` (`:1834`). It returns the old objects unchanged when nothing was added (`:1832-1833`).
- **Lock to note.** `get_tape_dates` has no lock. `Archivary_Updater.update` runs it under `archive_lock`, and `ui-player` and `ui-loader` read under that lock.
- **Open question.** Should the second sort at load (`Archivary.get_tape_dates` re-sorting what the archive just sorted) be fixed, or only made cheap? With the parts cached, both are cheap.

## Mapping item 2: scrape fields and id files

- **Field list.** `IATapeDownloader.__init__ :658-673`; `sorts` at `:674`. The request is built in `_get_piece :822-857`.
  - Query: `collection:{c} AND date:[{min} TO {max}]`, plus an `addeddate:[..]` clause for updates (`:831-834`).
  - `requests.get(self.api, params=parms)` has no timeout.
  - It retries 502s and exceptions up to 5 times with `time.sleep(5*n)`. If the first `requests.get` raises, `r` is unbound until a retry succeeds. A non-200 raises `Exception("Download", ...)` at `:853-855`.
- **Paging.** `get_all_tapes :732-783`. It takes `count=10000` per request and advances `min_date` to the last item's date (`:775-777`, no cursor). It loops while `current_rows < 1.25*total and n_tapes_added > 0` (`:773`).
  - `n_tapes_added` is what `store_metadata` reports. Overlapping chunks that add nothing end the loop.
  - A failure partway through raises and leaves earlier periods written.
  - Both `Local` and `Phish` downloaders subclass `BaseTapeDownloader`, so `store_metadata` is shared. Any layout change must keep them working.
- **`store_metadata :107-139`.** It groups by `period_func(date)`: decade (`to_decade`), or year for `etree` and `georgeblood` (`:768`). Files are `ids_<period>.json`.
  - A tape's `date` from the scrape can be a list or a longer string. `GDTape` trims it (`:1873-1875`), but `store_metadata` calls `period_func(t["date"])` raw, so check `to_year`/`to_decade` at `:75-85`.
  - Temp file via `mkstemp(".json", dir=iddir)`, then `os.replace` (`:129-132`). If `mkstemp` itself fails, `tmpfile` is unbound in the `except` (`:135-136`).
  - `json.load(open(outpath))` is not closed, and a corrupt existing file raises out of `store_metadata`.
- **Where dbpath comes from.** `config.DB_PATH = os.path.join(ROOT_DIR, "metadata")` (`config.py:14`). The gizz UI passes it at `app.py:992`, classic at `livemusic.py:1175`. `BaseArchive.__init__ :389-399` sets `idpath` to `[<dbpath>/<Collection>_ids ...]`.
- **Loading.** `GDArchive.load_current_tapes :1745-1800`.
  - It lists `*.json` files in the folder (`:1760-1761`), then filters with `int(splitext(x)[0].split("_")[-1])` (`:1762`). A non-numeric `.json` name in that folder crashes the load.
  - A marker file with no `.json` extension (for example `fields-v2`) is skipped at `:1761`. The directory loop at `:1786` has the same `.json` filter.
  - Each chunk keeps tapes whose `collection` intersects `collection_list`: `x["addeddate"]` (`:1792`) and `t["collection"]` (`:1793`) are direct key reads. A tape with no `addeddate` or `collection` raises and aborts the load.
  - `reload_ids` runs `os.system("rm -rf {meta_path}")` (`:1766`). With no files it downloads everything (`:1764-1770`), and with `with_latest` it asks for tapes added since the newest `addeddate` minus 1 h (`:1816-1824`).
- **Missing field in an old file.** `GDTape.__init__` uses `if k in raw_json` for attribs, so a missing attribute is never set. `avg_rating`, `num_reviews` and `downloads` have defaults. `format` is only on `BaseTape` (None). `source` and `num_favorites` do not exist on `GDTape` today.
- **Name traps for new fields.**
  - A `venue` attribute set from the scrape would shadow the `venue()` method. Use another name.
  - `coverage` and `venue_name` are already used for the item-metadata values (`:1858-1859`, overwritten at `:2013-2014`). A new scrape-venue field needs a different name.
  - `sonos._TapeView` (`sonos.py:416-433`) delegates attributes to the tape. A new `source` attribute on `GDTape` is fine because the view's own `source` wins, but check any `getattr` on the view.

## Mapping item 3: updater and refresh

- **`Archivary_Updater :2359-2447`** is a `Thread`.
  - `run :2430`: waits `interval` (3600 s) plus up to 10% jitter. It then needs `check_for_updates` (`AUTO_UPDATE_ARCHIVE` set, not playing, and 5 h since `last_update_time`, which starts at construction). It then does `lock.acquire(timeout=10)` and calls `update()`.
  - `update :2419-2428`: `archive.load_archive(reload_ids=False, with_latest=True)`, then `last_update_time = now`. The archive is changed in place, not on a copy (see the NOTE at `:2426`).
  - The `finally` (`:2444-2447`) always releases the lock. `OwnedLock` (`adapters.py:252-278`) makes that a no-op for a thread that never got it.
  - The `except` (`:2440-2443`) logs and carries on, or re-raises when `stop_on_exception`. `last_update_time` is not set on failure.
  - Gizz UI start: `default_updater` (`app.py:996-1004`) returns None unless `AUTO_UPDATE_ARCHIVE` or `config.UPDATE_COLLECTIONS`. That gate would also keep a one-time refresh from running if it lived in this thread alone. The thread is a daemon there. Classic starts it non-daemon (`livemusic.py:1325-1329`), and with `UPDATE_COLLECTIONS` also calls `update()` once at start on the main thread.
- **How the swap happens.** `GDArchive.load_archive` replaces `self.tapes`, `tape_dates` and `dates`. `Archivary.load_archive` then rebuilds the merged `tape_dates` and `dates`. All of it runs under `archive_lock`.
- **How the snapshot is rebuilt (hook only).** `ui-player`'s `_idle` (`app.py:796-810`) compares `found.last_update_time` with `self._seen_update`. On a change it takes `archive_lock`, calls `adapters.Snapshot.of(self._archive)` (`adapters.py:39-44`) and posts `("snapshot", snap)`. `states.py:283` then calls `DateModel.replace_snapshot`.
  - So the hook is "set `last_update_time` after the swap".
  - A refresh thread with its own timestamp would not trigger it. `_idle` reads only `self._updater.last_update_time`.
  - The first Dial snapshot is taken at `app.py:469-471` after `_load_archive` returns.
- **How the full id list is downloaded today.** `IATapeDownloader.get_all_tapes(iddir, min_addeddate=None, date_range=None, collection=None)` (`:732`), called by `load_current_tapes` (`:1768`).
  - It can target another folder: `iddir` is a parameter. Pass `collection=` explicitly (`:746`). Otherwise the collection is derived from `basename(iddir).replace("_ids", "")`.
  - `period_func` also derives from the basename (`:768`), so a sibling folder name matters for `etree` and `georgeblood`, which use yearly files.
  - A date range of `(start, now.year)` is the normal call; with none it covers 1880 to today. The gizz UI uses 1960 or 1880 (`app.py:983-993`).
- **Folder-name traps.** `installed_collections` (`app.py:135-143`) and `livemusic.py:988` list every `DB_PATH` entry ending `_ids` as an installed collection. A temp sibling must not end in `_ids`, or it would show up as an artist. The root `.gitignore:4` has `*_ids`.
- **Failure handling today.** There is no resumable or atomic whole-collection download. `get_all_tapes` writes period files as it goes, and `_get_piece` raises on a non-200. A refresh must catch it, delete the partial sibling folder, and rename only on full success.
- **Where it could live.** `Archivary_Updater` has the thread and a lock hand-off. For a one-time refresh that does not hold up boot, the seams are the loader (`app.py:459-482`, which starts the updater only after the Dial is posted) and the updater thread. In both, the refresh has to be started after the first snapshot. If the refresh swaps tapes in under the lock, it can set `last_update_time` or share the `_idle` hook.
- **Caution.** `Archivary.__init__` is blocking and builds the archive on `ui-loader`; classic does the same at import. Anything added to the load path delays the Dial.

## Mapping item 4: venue

- **`GDTape.venue :2057-2085`**
  - `sd = self.set_data` (a `GDDate_info`; `n_sets == 0` for Gizz).
  - With no set data and metadata cached, it returns `f"{venue_name}, {city_state}"` from `self.venue_name` and `self.coverage`. Either may be None, so a cached tape with no venue gives `"None, None"` (`:2066-2069`). The `try` that reads them at `:2012-2017` is a bare `except` with `pass`.
  - With no set data and no cache it returns the identifier (`:2070-2071`).
  - Set-data path: `f"{loc[0]}, {loc[1]}, {loc[2]}"`, and `tracknum > 0` loads metadata and may switch to `location2`.
- **Item metadata fields kept on a tape.** `venue_name` and `coverage` only, from `page_meta["metadata"]["venue"]` and `["coverage"]` (`:2013-2014`). Nothing else from the item is kept except `created_date` (`:1988`) and the file list.
- **Title stripping.** `:2021-2026` (see the claims table). `track.title` falls back to the original filename when the title is `unknown` or missing (`:1993-1995`, `:2047-2048`), which is why a title can be a bare file code. A non-str title becomes `""` (`:2022-2023`).
- **Classic callers of `venue()`:**
  - `controls.py:172-173` and `:314-315`: `best_tape(fmtdate(), resort=False).venue()`.
  - `controls.py:1129`: `player.tape.venue()`.
  - `livemusic.py:256`, `:403`, `:758`, `:762`: `show_id` shows the identifier on purpose.
- **Gizz callers:** `adapters.py:189-195` (Dial, any date, no network) and `app.py:578` (on play, after `tape.tracks()`, so metadata is loaded by then). `sonos.py:337` uses `tape.venue()` for the Sonos album text. A change to `venue()` therefore reaches classic, gizz and Sonos together.
- **Seam.** Date-wide venue (most common among a date's tapes, ruling 7) needs all tapes of the date. `tape.venue()` only sees one tape. Either a date-level helper in `Archivary`/`GDArchive`, or per-tape scrape venue plus a chooser in `showdata` called from `adapters.venue`. Classic calls `best_tape(...).venue()`, so a per-tape change to `GDTape.venue()` is the only route that reaches classic unchanged (ruling 10).
- **Caveat.** The date-wide choice cannot be made inside `GDTape.venue()` without a reference back to its date's tapes. The tape would need a pointer to the archive, or the best tape could hold the chosen text.

## Mapping item 5: callers outside Archivary.py

- **Order and score**
  - Classic `livemusic.py:284` and `:333` call `resort_tape_date`, which re-runs `compute_score` and loads 3 tapes' tracks over the network. The long-press selector at `:337-352` shows `stream_only()` as the colour.
  - `livemusic.py:400` calls `best_tape(new_date)`, which is `Archivary.best_tape` (first of `tape_dates`).
  - `m78rpm.py:289` and `:377` do the same, but that file is unmaintained.
- **`stream_only()` consumers:** `sonos.py:292` (lossless only when not stream_only), `livemusic.py:352` and `:637`, `app.py:578` (the SBD chip).
- **Gizz Tapes list and chips:** `app.py:574` (`tape_dates` order), `app.py:579` (`"Flac" in tape.format`), `adapters.py:187`.
- **Other readers of `tape_dates`:** `controls.py:182-183`, `:248`, `:324-325`, `:339`; `adapters.py:42-43` (`Snapshot.of`, which assumes each date's list order = best first).
- **`sonos.py`** touches only `stream_only` (`:292`) and `venue` (`:337`).
- **Tests.** The existing tests that mention these names are `test/test_ui_app.py` (4 hits), `test_sonos.py`, `test_ui_input.py`, `test_updater.py`. `test/test_archivary.py` needs `GIZZ_ARCHIVE_TESTS=1` and the network, and deletes cached data, so it cannot be the home for the new tests. They go in `test/test_best_tape.py` with fakes.
- **Classic reach.** The score reaches classic via `get_tape_dates` and `resort_tape_date` with no classic edit. Venue reaches classic via `GDTape.venue()`.

## Risks and traps

1. Scoring runs twice per tape at every load and every successful update. Any new per-tape work (regex over `source`) must be precompiled and cached on the tape, or boot gets slower on a Pi.
2. The metadata read inside the sort key (`:1909`) is a file read for every cached tape and a possible network call for a corrupt file.
3. Broad excepts hide failures: `get_tape_dates :470` (a date left unsorted), `get_metadata :2015` (`pass`), `adapters.venue :193` (returns `""`), `GDTape.venue :2082` (returns the identifier). A bug in new scoring would degrade quietly to unsorted tapes.
4. `GDTape.__init__` raises `KeyError` on a missing `identifier`, `collection` or `addeddate`. It assumes `date` exists (a missing `date` raises `AttributeError` at `:1873`). A new field must be read with `.get`.
5. Attribute names: do not use `venue` as a tape attribute (it shadows the method). `coverage` and `venue_name` are taken.
6. Sort stability: `sorted(..., reverse=True)` with equal keys keeps input order. Ruling 3 asks for a tie-break by identifier, so the key needs the identifier. File order comes from `os.listdir`, so it is not stable across boxes.
7. `store_metadata`'s no-rewrite rule (`:124`) also blocks a refresh into the same folder. A new sibling folder avoids this because every period starts empty.
8. A sibling folder name ending `_ids` is treated as an installed collection (`app.py:139`, `livemusic.py:988`). `get_all_tapes` also takes its collection and period granularity from the folder name unless `collection=` is passed.
9. A refresh of every collection means many requests of up to 10,000 items. Whole-collection `etree` is not a candidate (it is far larger); for a Gizz box the cost is small, for the Dead about 17,000 items.
10. `requests.get` has no timeout. A stalled refresh thread would hold nothing (it does not need the lock until the swap), but a stalled update holds `archive_lock` only after acquiring it, and `update()` runs under the lock for the whole download. A refresh run through `update()` would hold the lock for its whole download and block `ui-player`. The download should happen outside the lock and only the swap inside.
11. The classic updater is not a daemon, and a stalled non-daemon thread would block exit (see ARCHITECTURE "Traps").

## Open questions

- Whether the refresh should run even when `AUTO_UPDATE_ARCHIVE` is off. `default_updater` returns None in that case, so there is no thread to hang it on.
- Whether the refresh covers every collection in `COLLECTIONS` or only archive.org ones that have a folder without the marker.
- What happens to tapes whose metadata cache is already loaded: the venue from the scrape field and from item metadata can differ.
- How `Archivary` should expose a date-wide venue to classic without a classic edit (see item 4).
- Whether set data (Dead) should still win over scrape fields. The brief says yes (ruling 7).
- Items I could not verify: that the scrape API serves `venue` and `coverage` (the brief says it was checked live on 2026-12-16; I did not call archive.org), and the full artist list in `set_breaks.csv`.
