# Discovery notes: best-tape (index)

Four discoverer dispatches, one per area, run in parallel at main 811c629. Each report is saved verbatim:

- `discovery-notes-archivary.md`: Archivary.py (score, fields, id files, updater, venue, callers)
- `discovery-notes-ui.md`: ui/ (which tape plays, Tapes rows, chips, text cleaning and import rules, reference PNGs)
- `discovery-notes-sonos.md`: sonos.py, config.py, player start in ui/app.py and S17
- `discovery-notes-tests.md`: test harness, validation layout, docs, Relisten prior art

## Brief claims checked (merged)

Every claim in the brief's "Facts about the repo" holds, some at moved line numbers. The per-area tables are at the top of each file. Differences and details found:

1. **`ui/text.py` cannot import `showdata` under today's tests** (ui). `test_ui_screens.py` `ALLOWED_IMPORTS["text"]` is exactly `{re, unicodedata, timemachine.ui.theme}` and walks function-level imports too; `import_bound` (test_ui_app.py:3538-3632) allows `timemachine.showdata` only in `app.py`/`adapters.py`. Ruling 8's "ui/text.py keeps a thin wrapper" needs either that expected set widened (a test edit, inside `test/`) or the wrapper moved to the wiring layer. `screens.py`/`prebuild.py` call `clean_track` at draw time from `text`.
2. **`GDTape.get_metadata` stripping** moved to Archivary.py:2021-2026. Its unanchored extension regex turns `gd1977-05-08.mp3` into an empty title, not `gd1977-05-08`; the brief's example is the case where the prefix regex fails. The cleaner must handle both (archivary).
3. **`download_rate`** is `downloads / max(100, days)` (Archivary.py:1887): about 154 for a new 15,463-download upload, larger than "about 10" (archivary). It is dropped by ruling 3 anyway.
4. **Score runs twice per tape at every load** and again at every update: `GDArchive.load_archive` then `Archivary.get_tape_dates` (archivary). `compute_score` also reads cached item metadata from disk inside the sort key, and a corrupt cache file can reach the network there.
5. **`Archivary.best_tape`** (Archivary.py:269-277) ignores `resort` and returns `tape_dates[date][0]`; that is what the gizz UI calls (archivary, ui).
6. **`_playable_formats` has a second copy** at Archivary.py:2188-2192 (sonos). No ruling depends on it.
7. **S17 "flash before shows loaded"** is the queued notice shown on the first Dial for 4 s (sonos). The fix is unchanged.
8. **`text.SOURCES` maps `fm` to `FM BROADCAST`** (text.py:11); ruling 4 says `FM`. Tests `test_tape_row*` (test_ui_screens.py:454-483) and the `clean_track` row `gd1977-05-08.mp3 -> gd1977-05-08` (:368) pin today's behaviour and change with this build (tests).
9. **Relisten licences**: RelistenApi is MIT; relisten-web is AGPL-3.0. Relisten's `avg_rating_weighted` formula was not found in either repo; the brief's `(n*avg + 2*show_avg)/(n+2)` cannot be called Relisten's formula, only "inspired by" (tests).
10. **D-numbers**: there are two series. GZ-D-xxx (UI design, last GZ-D-026, only in docs/UI.md:750) and the global build series D-n in `plans/*/AMENDMENTS.md`, whose highest is D-358. This build's own decisions continue the build series from D-359; a durable UI decision, if any, takes GZ-D-027.
11. **No offline test covers `compute_score`, venue or `GDTape` fields today**; `test_archivary.py` is opt-in and uses the network (tests).

## Cross-area seams (from the reports, not a design)

- Tapes rows need kind and stars per tape, but `tapes_of`/`TapeList.ids` carry identifiers only; `_facts` shape is pinned by many tests (ui).
- No public "Sonos sent FLAC" fact: `use_lossless` is local to `show_urls`; sonos.py is limited to the DIDL title (ui, sonos).
- New chip field must join the `prebuild.py:53` frame-cache key (ui).
- Date-wide venue needs all of a date's tapes, but classic reaches venue only through `best_tape(...).venue()` (archivary).
- Refresh: `store_metadata` never rewrites a period without new ids; a sibling folder must not end in `_ids` (`installed_collections`, `livemusic.py:988`); `get_all_tapes` takes collection and period granularity from the folder name unless `collection=` is passed; `requests.get` has no timeout; `update()` holds `archive_lock` for its whole download; the snapshot rebuild hook reads only `updater.last_update_time`; `default_updater` returns None unless `AUTO_UPDATE_ARCHIVE`/`UPDATE_COLLECTIONS` (archivary).
- Sonos wait: no "network up" Event exists; `choose_player` builds the jack on a miss (three tries would stop pulseaudio three times); the saved-room check lives only in `default_player` (sonos).
- Existing counts to bump for a new reference: `SCREEN_NAMES` 58, tool output 64 (ui, tests).
- Validation layout to copy: `plans/wifi-setup/validation/` (plan.json, v1 script with `REQUIRED`, `no_network.py`, planted XML) (tests).
