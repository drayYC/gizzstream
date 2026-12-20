# ui-list discovery for build `artists`

Read-only. Paths are under /Users/drayensor/dev/gizzstream. I did not run any code. Pixel widths are not measured (see item 2).

## Brief claims checked

I checked claims in my area only. The Dial footer and Archivary-internal claims belong to other discoverers. I touched `Archivary.py` only for item 3.

| Claim | Result |
|---|---|
| `app.installed_collections()` at `ui/app.py:143` | holds |
| `menus.installed_names` at `ui/menus.py:103` | holds |
| `Controller.installed` fed at `app.py:520` | holds. `App.installed` is set at `app.py:520`. It is copied to the controller at `app.py:369` (`c.installed, c.chosen = tuple(self.installed), tuple(self.collections)`). The attribute is declared at `states.py:202`. |
| `menus.artist_rows` at `:94`, `states.py:1472` | holds |
| `_row_artist` at `:1539` | holds |
| `menus.current_band` at `:80` | differs by one: the `def` is at `menus.py:79`, the docstring at `:80` |
| `App._do_artist` at `app.py:777` | differs by one: the `def` is at `app.py:776` |
| `default_archive` at `app.py:1178` | differs by one: the `def` is at `app.py:1179` |
| `screens.collecting` at `:548` | holds |
| `theme.BANDS` at `ui/theme.py:78` | holds |
| `theme.band()` derives names and colors; `ui.json` overrides win over both | holds (`theme.py:196-222`) |
| `year_range` gives None for an unknown band | holds (`theme.py:241-248`) |
| The unit-1 folder names | not checkable from the repo |
| `default_archive`: start is 1960 only when every chosen name is in `~/.etree_collection_names.json`, else 1880 | holds (`app.py:1182-1187`) |
| Missing-file warning text | holds. `app.py:1189` is `logger.warning("collection names not read (%s); the date range starts in 1880", type(e).__name__)`. |
| A collection with no `_ids` folder is downloaded at start, with S03 Collecting showing progress | holds in part. See item 3: Collecting appears only after the first collection finishes. |
| "`BaseArchive.__init__` (`:551`) makes one `<C>_ids` folder per name" | differs. `BaseArchive.__init__` (`Archivary.py:551-582`) only computes `self.idpath`. A folder is created by `store_metadata` (`Archivary.py:227`, `os.makedirs(iddir, exist_ok=True)`) when the first archive.org piece has been fetched. |
| `Archivary.__init__` at `:290`, `GDArchive` at `:1868` | holds / off by one (`class GDArchive` is at `:1869`) |
| `_get_piece` at `:1009`, queries at `:1018` and `:1021`, `get_all_tapes` at `:912`, `download_ids` at `:1944`, `refresh_ids` at `:464` | holds |
| `_get_chunk` at `:1059` | `def` is at `:1046`; its `collection:` query is at `:1059` |
| `load_current_tapes` filter at `:2032` and `:2037` | holds |
| Dial years branch about `screens.py:399` | holds. The footer is `screens.py:395-413`, and `year_range` is called at `:405`. |

## 1. The installed list end to end

- **`installed_collections()`** (`app.py:143-151`):
  - It lists every `os.listdir(config.DB_PATH)` entry that ends in `_ids`, with the suffix stripped. An OSError gives `[]`. There is no isdir check, so a file named `Phish_ids` counts.
  - It appends every `config.optd["COLLECTIONS"]` name not already present (`app.py:150`: `names += [c for c in config.optd.get("COLLECTIONS", []) if c not in names]`). So a chosen name outside the folders is always "installed" today.
  - It returns `menus.installed_names(names)`.
  - `DB_PATH` is `timemachine/metadata` (`config.py:14`). That is the same folder that will hold `artists.json`.
  - `.refresh`, `.old` and `.failed` folders never end in `_ids` (`Archivary.py:104-111`), so they are not listed.
- **Sort** (`menus.py:103-105`): `sorted(installed, key=lambda c: (theme.band(c, overrides)[0].lower(), c))`. That is the screen name, lowercased, then the id. `overrides=None` uses the `set_overrides` global.
- **When it is read:** `App._load` sets `self.installed = installed_collections()` after the archive loads (`app.py:520`). It is read once per process and never re-read. Folders created during this load are included.
- **`Controller.installed`** defaults to `()` (`states.py:202`). It is set on the `loaded` message (`app.py:369`) together with `chosen = tuple(self.collections)`.
  - `self.collections` is the constructor's `collections` (`app.py:199`).
  - It is replaced with `list(archive.collection_list)` at `app.py:519`.
- **`menus.artist_rows(installed, overrides)`** (`menus.py:94-100`):
  - First row: `RowView(ALL_BANDS, "", "item", "TimeMachine", tuple(theme.NEUTRAL), "swirl")`. `ALL_BANDS = "All bands"` (`menus.py:21`), drawn upper-case.
  - Then one row per `installed_names(...)`: `RowView(theme.band(c)[0], "", "item", c, tuple(theme.band(c)[2]))`.
  - Then `BACK`.
- **`states._level_rows("artist")`** (`states.py:1472`) calls `menus.artist_rows(self.installed, self.bands)`.
- **`current_band`** (`menus.py:79-86`):
  - `set(chosen) == set(installed)` gives `ALL_BANDS`. With one band installed and chosen, ALL BANDS therefore wins.
  - Otherwise `len(chosen) == 1` gives `theme.band(chosen[0])[0]`.
  - Otherwise `None`.
  - `band_label` (`menus.py:89`) gives the S10 ARTIST value: that text, or `f"{len(chosen)} bands"`.
- **`_artist_current`** (`states.py:1536`) calls `current_band(self.installed, self.chosen, self.bands)`.
- **`_row_artist`** (`states.py:1539-1543`):
  - It sets `menus.sel["artist"]` to the index of the row whose text equals `_artist_current()`, else 0.
  - A chosen name that is not in the rows therefore opens the menu on row 0.
- **`_artist_choose`** (`states.py:1704-1712`):
  - BACK goes up one level.
  - A row equal to the current one closes the menu.
  - Anything else calls `_artist_switch`.
- **`_artist_switch`** (`states.py:1714-1727`):
  - ALL BANDS sets `chosen = tuple(menus.installed_names(self.installed, self.bands))`, with `Boot(("ALL","BANDS"), "Switching bands", "Back in a few seconds")`.
  - A band row sets `chosen = (row.collection,)`.
  - Then `_emit("save")`, `_emit("artist", chosen)`, `_enter("switching")`.
- **`App._do_artist`** (`app.py:776-789`):
  - `config.update_options(config.OPTIONS_PATH, {"COLLECTIONS": ",".join(collections)})`, then `config.optd["COLLECTIONS"] = list(collections)`.
  - Then a guarded `self._adapter.stop()`, then `self._restart()`.
  - A failure of save or stop is logged by type and the restart still goes.
  - `update_options` comes from `timemachine/ui/optionsfile.py` (`config.py:8`).
- **ALL BANDS written to COLLECTIONS:** the file gets all installed ids, ordered by screen name (not folder order, not list order). Example in the test: `"GratefulDead,Phish"`.
  - `load_options` re-reads it as a list (`config.py:191-198`; Phish is normalised to `"Phish"`).
- **ALL BANDS compared:** as a set, in any order (`menus.py:82`). A chosen name outside `installed` makes it not-ALL-BANDS, so `current_band` is None or that band's name.
- **A chosen name outside the list today:** `installed_collections` adds it to `installed`, so it gets its own Artist row. Under ruling 2 (rows from the list only) that line must change. If it did not, ALL BANDS could never equal the chosen set while an outside name was chosen, and the outside name would not match any list row.

## 2. Names and colors

**`theme.band(collection, overrides=None)`** (`theme.py:196-222`):
- A collection in `BANDS` gives its (name, accent, palette).
- Any other collection gets a derived color from `seed(collection) % 360`:
  - hue h; if `0.10 < h < 0.16` it becomes `h + 0.08`, to keep clear of AMBER.
  - accent `_hsv(h, .7, 1)`, palette of 4 colors.
  - name from `"".join(" " + c if c.isupper() and i else c for i, c in enumerate(collection))`.
- The override fields `name`, `accent` and `palette` then win. The override lookup is `_override` (`theme.py:180-188`). Empty or None values are ignored. `overrides=None` falls back to the `_overrides` global.
- Name derivation puts a space before every capital except the first character. It never removes hyphens or apostrophes, and it does not treat acronyms or digits specially.

**Derived names for the brief's example ids:**

| Id | Derived name | Characters |
|---|---|---|
| RailroadEarth | Railroad Earth | 14 |
| GovtMule | Govt Mule (the list name is Gov't Mule) | 9 |
| RatDog | Rat Dog | 7 |
| DriveByTruckers | Drive By Truckers (the list name is Drive-By Truckers) | 17 |
| KarlDensonsTinyUniverse | Karl Densons Tiny Universe | 26 |
| Osees | Osees | 5 |
| AllmanBrothersBand | Allman Brothers Band | 20 |
| JerryGarciaBand | Jerry Garcia Band | 17 |

Other examples: a lowercase id such as `ween` stays `ween`. `PigeonsPlayingPingPong` gives `Pigeons Playing Ping Pong` (25).

**`year_range`** (`theme.py:241-248`): the override `years`, else `BANDS[c][3]`, else None.

**`set_overrides`, `overrides()`, `_overrides`** (`theme.py:164-177`):
- It is a single module global.
- `settings.apply` calls `theme.set_overrides(settings.bands or None)` (`settings.py:193-197`).
- `main` calls `ui_settings.load(known=collections)` and then `apply` (`app.py:1218-1220`).
- Tests reset it with `set_overrides(None)`.
- Overrides layer as: the override field, then `BANDS`, then the derived value.

**Callers of `theme.band`** (default overrides unless noted):
- `ui/screens.py`: 169, 227, 260, 284, 335, 343, 417, 437, 471, 485, 499, 539, 570. Line 539 is `switching`, 570 is the Collecting name, 335 is the Dial name.
- `ui/anim.py:254`, `ui/prebuild.py:165,210`, `ui/artpack.py:395`.
- `states.py` passes `self.bands` explicitly at 1015 (tape list accent), 1054 and 1057 (S24), 1468 (THIS DAY names) and 1483 (menu accent).
- `menus.py:85, 97, 105`.

**Callers of `year_range`:**
- `screens.py:405`: the Dial years footer. It is imported at `:33` and uses the global overrides.
- `states.py:1087`: `_hold_play` (random Travel years), with `self.bands`. The fallback is `(self.model.first_year, self.today().year)`.

**Where a collection id becomes text:**
- Artist rows (`menus.py:97`) and the sort key (`menus.py:105`).
- S10 ARTIST value (`menus.py:85, 91`).
- THIS DAY rows (`states.py:1468`).
- S24 band-pick rows (`states.py:1054`).
- Dial top-left name (`screens.py:335, 349`).
- Collecting band name (`screens.py:570`).
- S11c switching title (`screens.py:539-545`).
- Tape-list and now-playing accents (`states.py:1015`; `screens.py:417`).

**Length limits and fitting.** `fit()` (`ui/text.py:13-20`) truncates with an ellipsis. `shrink()` (`text.py:40`) picks the first font size that fits, else the last. W is `viz.W` (the code uses `W-5` = 155 as the right edge, so 160).

| Screen | Font | Width | Behaviour |
|---|---|---|---|
| S11 Artist list (`screens.py:729-738`) | League Gothic, `shrink(t, (24,21,18), maxw)` | `maxw = W - x - 22`; with the mini record (`row.collection` set), `x = 28`, so 110 px | Then `fit` with an ellipsis. ALL BANDS (collection `"TimeMachine"`) also has a record. |
| S10 ARTIST value (`screens.py:693`) | Inter 11 | `W - 20` = 140 px | `_put` truncates |
| S24 band-pick and THIS DAY rows (`main_menu`, `screens.py:688`) | League Gothic 24, fixed | `W - 30` = 130 px | `fit` |
| Dial name, top-left (`screens.py:349`) | label font | `W - 10` minus the tapes text and 6 px | `fit` |
| S03 Collecting name (`screens.py:570`) | Inter 14 | `W - 10` = 150 px | `_put` fits |
| S11c switching (`screens.py:537-545`) | League Gothic 30 | 152 px | Two lines built from words; if line 1 is over 11 characters it splits as first word / the rest. `fit` can cut the second line. "KARL DENSONS TINY UNIVERSE" gives `KARL` over `DENSONS TINY UNIVERSE`. |

I did not measure pixel widths. "Pigeons Playing Ping Pong" and "Karl Densons Tiny Universe" will probably shrink to 18 and may still be cut in the 110 px Artist-list slot. Measuring needs a run, which I did not do, so this is a guess.

## 3. default_archive and start up

- **`default_archive(progress)`** (`app.py:1179-1192`):
  - `start = 1880`.
  - It reads `$HOME/.etree_collection_names.json`, lowercases every `x["identifier"]` under `["items"]`, and sets `start = 1960` if `{c.lower() for c in COLLECTIONS} <= set(known)`.
  - Any exception (missing file, bad JSON, bad shape) logs the warning above with the exception type and leaves 1880.
  - It then builds `Archivary.Archivary(config.DB_PATH, reload_ids=config.RELOAD_COLLECTIONS, with_latest=False, collection_list=config.optd["COLLECTIONS"], date_range=(start, datetime.datetime.now().year), progress=progress)`.
  - The warning is per start, not per name.
- **Who writes the names file:** `load_current_tapes` (`Archivary.py:2016-2021`) calls `save_all_collection_names` only if `reload_ids` is set, or the file is missing and the path ends in `etree_ids`. A default list therefore never creates it. The saver lives at about `Archivary.py:880-910`.
- **What the date range does:**
  - `load_current_tapes` (`Archivary.py:1989-1997`) uses it as `years_to_load`.
  - Only `.json` period files whose trailing number is in that range count as present.
  - The `get_all_tapes` call (`:2005`) passes `date_range=self.date_range` as the query's min and max date.
- **Progress path:**
  - `progress(done, total, count)` is passed only to `GDArchive` (`Archivary.py:336`, `:2041-2071`). It is called after each IA collection (and for an empty one) with `done` starting at 1, `total = len(self.idpath)` (IA names only) and `count` = tapes loaded so far.
  - `App._load` wraps it as `self._post(("collecting", done, count))` (`app.py:515`).
  - `Controller.on_collecting(collections, done, count)` (`states.py:293-297`) enters state `collecting` only if the state is boot, loading or collecting, then posts `Collecting(tuple(collections), done, count)`. `app.py:365` passes `self.collections`, the full chosen list including Phish.
  - Phish uses the separate `PhishinArchive`, which is built first and gets no progress callback. If it fails to initialise, that is logged and skipped (`Archivary.py:318-323`).
  - Before the first IA collection finishes, the screen is Loading ("Loading shows", `states.py:291`). The Collecting screen appears only after the first collection is done.
  - `screens.collecting(collections, done, rot, count)` shows:
    - the counter `done+1/n` with `done` clamped to `n-1`;
    - the big count;
    - `band(collections[done])[0]` as the name of the one "now loading" (the one after the last finished);
    - a row of mini records at `step = min(19, 150 // n)`, starting at `cx = 14 + i*step`.
  - With n = 26 the step is 5 px, so the 16 px records overlap heavily. With n over 150 the step is 0.
- **Chosen collection with no `_ids` folder and no network:**
  - `_load` waits for an IP first (`Setup.boot` or `_wait_boot_ip`). "No network" here means an address but archive.org is unreachable.
  - `GDArchive` init calls `load_tapes` → `load_current_tapes` → `get_all_tapes(meta_path, date_range=...)` with the default `timeout=None` (`Archivary.py:2005`). The `PIECE_TIMEOUT = 60` applies only to `download_ids` (the refresh).
  - In `_get_piece` (`Archivary.py:1023-1042`) a failed `requests.get` is logged and retried after sleeps of 5, 10, 15, 20 and 25 s (about 75 s), then `r` is still unbound. Evaluating `r.status_code` in the loop condition raises `UnboundLocalError`.
  - Nothing catches it between `GDArchive.__init__` and `App._load`. Only the Phish init is wrapped.
  - `App._load` catches it and calls `_die("ui-loader", e)` (`app.py:530-531`, `:495-502`). That logs and calls `os._exit(1)`, and systemd restarts the program. The result is a restart loop of about 75+ s per start until the network comes back. No Dial and no error screen appear.
  - A connection that hangs rather than fails would hang with no timeout.
- **ALL BANDS with about 18 missing folders:**
  - `idpath` follows `collection_list`, which is name-sorted for ALL BANDS. Each missing folder is downloaded one after another inside `load_tapes`.
  - Progress is after each one (`done/total`, count = tapes so far). The Collecting screen then counts `done+1/len(collections)`, with Phish's slot in the denominator but not in `total`. There is no overall timeout.
  - On the first failure (a fetch error after retries) the exception ends the whole load as above. Earlier collections are finished on disk and keep their `fields-v2` marker; later ones are untouched.
  - The first piece of the failing collection creates its folder only on success. If a mid-pagination piece fails, the folder holds some `ids_*.json` files and no marker (`write_marker` runs only after `get_all_tapes` returns more than 0 tapes and the folder was fresh, `Archivary.py:2005-2009`).
  - A collection that returns 0 items leaves an empty folder with no marker, and it is downloaded again at every start (`meta_files == 0`).
- **Is an interrupted download detected at the next start?**
  - The load itself does not detect it. A folder with period files in the year range is treated as complete and loaded as is (`len(meta_files) == 0` is false). Nothing re-downloads at load.
  - `stale_id_dirs` (`Archivary.py:1940-1942`) flags it: the folder exists, has period files and `not ids_current(p)` (no marker).
  - `ui-refresh` (`app.py:573-586`, `Archivary.refresh_ids` `:464-491`) then downloads a copy into `<C>_ids.refresh` with `PIECE_TIMEOUT = 60`, checks it (no missing period files, `new_count >= 1` and at least `MIN_KEEP = 0.98` of the old count, `Archivary.py:153-179`), writes the marker and swaps it in when nothing is playing.
  - So a half-downloaded band is shown partially until the background refresh completes. Another outcome is that the refresh fails offline and is retried at the next boot.

## 4. Screens with a long list

- **Artist list (S11, `screens.list_menu`, `screens.py:706-744`):**
  - Four 27 px rows. `top = max(0, min(sel-1, len(rows)-4))` and `rows[top:top+4]`, so it scrolls with one row of context above the selection.
  - There is no fixed row limit, and `_scrollbar(d, top, 4, len(rows), 16, 123)` is drawn when `total > 4`.
  - Title counter `pos+1/total` via `_menu_frame`. With about 26 artists plus ALL BANDS and BACK, that is 28 rows and it scrolls normally.
  - The knob moves one row per detent (`menus.next_row`, `menus.py:157-170`), with a hard stop at both ends.
  - The "current" row gets a dot, matched by text. Duplicate screen names would both be marked current.
- **Band pick S24** (`states.py:1046-1079`, `screens.main_menu(rows, sel, acc, "Bands")`):
  - Three 37 px rows with the same scrolling. Rows are the bands on one date, with "N TAPES".
  - It also has an index-based `sel` and `BACK` as the last row.
  - Names come from `theme.band(a, self.bands)[0]`. That is how the listed artists would appear there too.
  - With one date holding many bands it scrolls the same way.
- **THIS DAY** (`menus.thisday_rows`, `main_menu` with title "This day") is a three-row scrolling list as well.
- **S10 main menu** has 14 rows and scrolls the same way.
- **Import rules (the `import_bound` AST tests):**
  - `test/test_ui_app.py:3549-3655`: `WIRING_FILES = {"app.py", "adapters.py"}`.
  - For every other `timemachine/ui/*.py` file (including `theme.py`, `menus.py`, `states.py`, `settings.py`, `screens.py`), module-level imports may only be the standard library, numpy and PIL, plus `timemachine.ui` and `timemachine.ui.*`.
  - The one exception is `text.py`, which may import `timemachine.showdata`.
  - Function-level imports are not checked for the general bound. Only `livemusic` is refused at any level in any `ui` file.
  - `test/test_ui_menus.py:21-79` adds, for `menus.py` and `optionsfile.py`:
    - `menus.py` may not import `states` at module level.
    - `optionsfile.py` may import only the standard library, even inside functions.
  - Consequence: a list reader that imports `config` or `Archivary` can live only in `app.py` or `adapters.py`. A stdlib-only reader (`json`, `os`, `pathlib`, `logging`) could also live in a `ui` module, including `theme.py`.
  - Today the controller gets data through seams, as constructor kwargs (`tapes_of`, `artists_of`, `facts_known`, `tape_rows`, `warm_for` and others, `states.py:153`). `App` sets `installed` and `chosen` on the controller.
  - `docs/ARCHITECTURE.md` describes `menus.py` as pure: it does no file or player call and imports nothing outside the standard library and `timemachine.ui`.
  - `config.py` imports `timemachine.ui.optionsfile`, so a helper in `config.py` is reachable from `app.py` only.
- **`.gitignore` of `timemachine/metadata/`:** the patterns are `18*`, `19*`, `20*`, `*ids.json`, `*.mp3`, `*.ogg`, `*.pkl`, `*state.json`. `artists.json` is not matched by any of them.

## 5. Tests

**Tests that assert the installed list, the artist rows, ALL BANDS or the theme tables.** All set `Controller.installed` and `chosen` directly, or call `menus.*` with explicit tuples. None calls `installed_collections()` or `default_archive`. A repo-wide grep for `installed_collections`, `default_archive`, `etree_collection_names` and `collection names not read` finds no test. Only `ar_app` seats `installed` in the app (`test_ui_menus.py:931`).

*`test/test_ui_menus.py` (S11 and ALL BANDS):*
- `ar_app` (`:921`): installed and chosen are set directly on `app.controller`; `COLLECTIONS` goes to a tmp options file.
- `test_artist__the_rows_are_all_bands_the_installed_bands_by_name_and_back_and_the_menu_opens_on_the_current` (`:964`): expects `[ALL_BANDS, "Grateful Dead", "Phish", "BACK"]`.
- `test_artist__another_band_saves_the_state_then_the_band_then_stops_then_restarts_in_that_order` (`:980`).
- `test_artist__every_other_key_of_the_options_file_stays` (`:1012`).
- `test_artist__all_bands_saves_every_installed_collection_and_shows_the_neutral_record` (`:1020`): expects `"GratefulDead,Phish"`.
- `test_artist__all_bands_is_the_current_row_when_the_chosen_set_is_the_installed_set` (`:1031`).
- `test_artist__with_one_band_installed_all_bands_is_current_and_the_band_row_is_not` (`:1039`).
- `test_artist__a_part_of_the_installed_bands_has_no_current_row_and_all_bands_can_be_chosen` (`:1047`): uses `installed_names`.
- `test_artist__only_the_same_set_is_all_bands_a_stray_or_missing_band_is_not` (`:1062`): the "Stray" name case.
- `test_artist__a_part_of_the_installed_bands_shows_its_count_as_the_artist_value` (`:1073`).
- `test_artist__no_periodic_save_is_queued_while_the_box_restarts_for_another_band` (`:994`): `installed = ("GratefulDead", "Phish")`.
- Other tests there set `rig.ctl.installed` (`:663`, `:1000`-ish) or `main_rows("All bands", ...)` (`:643-702`).

*`test/test_fix_pack.py`:*
- `:1499-1515` (Artist rows from `theme.band("GratefulDead", {})`, `theme.band("Phish", {})`).
- `:1186-1421` (combined footer and `N BANDS`).

*`test/test_this_day.py:1000`* sets installed and chosen.

*Theme tests that would change if `theme.band` or `year_range` consult the list for ids in it:*
- `test/test_ui_engine.py:329-333`: `len(theme.BANDS) == 8` and each table row.
- `:338-339`: `assert theme.year_range("Osees") is None`. Osees will have years in the list.
- `:361-363`: LittleFeat accent hue 74-75.5. Derived colors are not changed by ruling 6.
- `:366-372`: derived names (`X`, `ABC`, `TheStringCheeseIncident`).
- `:375-386`, `:408-423`: `OVERRIDES` with `Osees` and `LittleFeat` as "unknown bands"; `theme.year_range("Osees", overrides) == (2000, 2020)`, `theme.year_range("LittleFeat", overrides) is None` and `theme.band("LittleFeat", overrides) == theme.band("LittleFeat")`. The `LittleFeat` expectations break if the list is read by default and gives `LittleFeat` a range.
- `test/test_ui_app.py:2793-2835`: `Phish` overridden to name "Osees", `year_range("Phish") == (2000, 2020)`, `set_overrides(None)` reset at `:2592-2594`, `:2807`, `:2835`.
- `test/test_ui_app.py:2223`: `hr_theme.year_range("GratefulDead")`.
- `test/test_art_packs.py:1647`: five bands in `BANDS`. `:1730` expects `len(on_disk) == 27` for the art folder.
- `test/test_viz_scenes.py:1505-1527` (override `years` fixtures).
- Settings override validation (`settings.validate_bands`) tests: not read.

*Footer, S04 and regenerated references (for item 10):*
- `test/ui_samples.py` holds `ALL_BANDS_YEARS` (`:111`), the S04g and S04h samples (`:157-158`) and the Artist list sample `ARTISTS` (`:119`).
- `test_fix_pack.py:1302-1349` asserts pixels such as `(5 + int(4 * 150 / 31) + 1, 124)`.
- Both belong to the Dial discoverer. They are listed so the overlap is known.

**How the fakes set up metadata folders.** No ui test builds `_ids` folders under a fake `DB_PATH`. The only `DB_PATH` monkeypatches write `etree_state.json` (`test_ui_app.py:919-923`, `test_this_day.py:150-153`). The ui fakes take the archive as a seam: `load_archive=lambda progress: saved_archive()` (`test_ui_app.py:883`, `:3717`) or `load` (`:1316`, `test_best_tape_app.py:247`). `test_archivary.py` needs `GIZZ_ARCHIVE_TESTS=1` and the network, so it is not a model for new tests.

**Reusable helpers:**
- `test/ui_fakes.py`: `MenuRig` (`:247`, accepts `extra=` seams for the Controller, `.dial()`, `.press`, `.turn`, `.after`), `FakeRestart` (`:412`), `RecordingRenderer`, `AppClock`, `FakeClock`, `BlockingPlayer`, `FakeDiscovery`, `FakeInfoReaders`, `FakeSudo`, `menu_snapshot`, `menu_lookup`, `menu_tapes_of`.
- In `test_ui_menus.py`: `th_menu_app` (`:158`), `th_goto`, `th_press`, `th_event`, `pw_playing`, `pw_drain`, `ar_app`, `ar_open`, `ar_rows`, `ar_choose`, `queued`, `nav_to`.
- In `test_ui_app.py`: `make_app` (`:610`) (takes `load_archive=`, `collections=` and so on).
- Import-bound helpers `module_level_outside`, `copy_of_ui`, `import_names` (`test_ui_app.py:3558-3614`) are reusable if a new helper lands in `ui/`.
- `test/conftest.py` replaces the Pi-only libraries and mpv with fakes (see `docs/ARCHITECTURE.md` "Testing").

## Risks and unknowns

1. **Chosen name outside the list vs ALL BANDS.**
   - `installed_collections` appends `COLLECTIONS` names (`app.py:150`).
   - Under ruling 2 the Artist rows come from the list only, but a chosen outside name must "still load as today".
   - `current_band` compares `set(chosen) == set(installed)`. Chosen = every list artist plus an outside name is not equal and shows "N bands".
   - A single outside name shows its derived name in S10 with no Artist row highlighted (the menu opens on row 0).
   - The owner would see this on a box whose options file names a band outside the list.
2. **ALL BANDS order.** `COLLECTIONS` is written in `installed_names` order (screen name, case-insensitive). It is not list order, so the Dead is not first. That order feeds `collection_list` and the progress order: collections download in that order and Collecting counts them in that order. Ruling 2 says "sorted as today".
3. **ui.json overrides are dropped for bands not currently chosen.** `ui_settings.load(known=collections)` (`app.py:1219`) passes the chosen `COLLECTIONS` as `known`, and `validate_bands` drops other entries with one warning each (`settings.py:139-142`). The overrides apply to the Artist row names and colors only while that band is in `COLLECTIONS`. With the list's 26 bands and one band chosen, the 25 others show list or derived names and colors. An owner who sets an accent in `ui.json` for, say, Osees would see it only after switching to Osees or ALL BANDS. I did not check whether `settings.save` keeps those dropped entries (`settings.py:224-234` starts from `settings.file`).
4. **Ruling 6 vs `theme.band` order.** `theme.band` always returns a derived name, so "the list name only where theme.band has nothing" has to be defined as: override, then `BANDS`, then list name, then derived. `theme.band` and `year_range` are called from about 25 sites, mostly without an overrides argument and through module imports. `screens.py` has no way to receive a list except through a module global like `_overrides` (or a stdlib-only reader in a `ui` module). The tests listed in item 5 would need to reset it, as they reset `set_overrides(None)`.
5. **Sort uses the screen name**, so list `name` values (for example "Gov't Mule" vs derived "Govt Mule") change the order of rows against what a folder-only list gives. "Sorted as today" means by screen name, lowercased, then id. Derived names ("Rat Dog", "Drive By Truckers", "Karl Densons Tiny Universe") differ from the list `name` values; `RatDog` sorts as "rat dog".
6. **Start year.** `default_archive` tests `COLLECTIONS` names against the etree names file only. Under ruling 7 an id in the list counts as known. The 1960 start then applies to every list artist, including performer artists such as Allman (1969) and Osees (1997), which are not etree collection ids. A collection or a performer item dated before 1960 would be cut. The 1880 vs 1960 change also alters `years_to_load`, which decides which period files count as present. I found no pre-1960 files in the code paths read; I did not check the data on a box.
7. **No network at start with a missing folder** ends in an `os._exit(1)` restart loop (see item 3). This is today's behaviour for a switch to a new band, and ruling 3 keeps it. ALL BANDS with about 18 missing folders adds roughly 75 s per attempt at the first failure, with no timeout on the downloads (`timeout=None`). The Dial never shows. Nothing in the UI path catches it.
8. **A partly downloaded band** (no marker) is loaded as it is at the next start, and only the background refresh (`ui-refresh`) completes it, unless it has 0 files. The owner could see a partial list of dates until it swaps. The refresh is skipped if `<C>_ids.old` exists.
9. **Collecting screen at 26-27 collections:** the record strip gets a 5 px step, so the 16 px mini records overlap. Phish is in the denominator `n` but not in the `total` that the progress callback reports. The screen shows nothing until the first IA collection is done.
10. **Name fitting:** 17 to 26 character names in the 110 px Artist row will shrink to 18 and may be cut with an ellipsis. Measure with a run before assuming they fit.
11. **Only the S11c switching screen** (`screens.py:537-545`) splits names by words with an 11-character cut, so long names fall into a different layout there.
12. **Unit 1 facts** (no names file today, folder names) cannot be confirmed from the repo.
13. **Duplicate screen names** (an override that names two bands the same) would mark both rows current, because the current row is matched by text (`screens.py:721`, `states.py:1541`).
