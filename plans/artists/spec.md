---
brief: plans/artists/BRIEF.md
briefSha256: 8d6b9d2142d2b81cce4519d109db3dd42017bffa59afdd60efcf2e71009dc4c5
validationSha256: 13cb9b6da1ea81f2a1a2ab9518a0e8bd18065f246687083bc65b6d87abd20a50
---
# Spec: artists (one artist list, performer search, year bars)

size: standard
build-type: feature

release: timemachine/Archivary.py
release: timemachine/artists.py
release: timemachine/metadata/artists.json
release: timemachine/ui/
release: timemachine/config.py
release: tools/artists.py
release: setup.py
release: README.md
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_artists.py

Close limit: expected to exceed; Close cites the validator's run (R5).

## 1. TLDR

- A shipped list, `timemachine/metadata/artists.json`, says which artists every box offers and how archive.org finds
  each one: by collection, by phish.in, or by performer name.
- Performer artists download with a new query; only wanted recordings are stored, each tagged with the artist's id.
- The Artist menu, ALL BANDS, names, years and the 1960 start year come from the list.
- `tools/artists.py` shows what an entry finds. It writes nothing.
- Year bars on the Dial are dimmer and shorter, with an amber triangle and bar on the chosen year. A year without
  shows goes from 2 px high to 1.

Inputs: `BRIEF.md` (rulings 1-12, settled), `MEMO.md` (owner answers 1a, 2a, 3a, 4a; cited, not reopened), the
discovery notes. Plan: `PLAN.md`. Details decided here: `AMENDMENTS.md`.

`validation/` (pinned above): `plan.json` (V1, V2, H1-H4 as the brief; no after-merge checks).
- V1: `v1-artists-tests-pass.py` (passing `test_r<n>_` for R1-R15 and R17 in `test_artists.py`; `test_screen_parity` of
  the nine references and the render-tool comparison; nothing failed or skipped, as at the base; at least max(5097,
  collected) cases; no network), `no_network.py`, `count_collected.py` (fix-pack's copies), `v1-planted-pass.xml`.
  `timeout_s` 1260 (recorded runs of the base code 312 s and 279 s). The planted pass is `synthetic`: the 5097 names
  are pytest's own collection at 7a55bf8, marked passed as that code's recorded run had them, plus one case for each
  of R1-R15 and R17; the suite was not run again to capture its XML.
- V2: `v2-only-nine-pictures-change.py`, `v2-base-files.json` (SHA-256 at 7a55bf8): the nine references differ from the
  base; the other 65 pictures and 51 out-of-scope files of section 5 do not. Planted pass `v2-planted-pass.json`
  (`base-output`: the base's list with only the nine hashes changed).

size-ok: plans/artists/validation/v1-planted-pass.xml

Release list: the brief's, plus one path. `timemachine/artists.py` (the reader) is added because `config.py` imports
the box's player libraries, so `tools/artists.py` could not load a helper there on the Mac. `config.py` stays
released as in the brief, but this spec leaves it unchanged.

## 2. The list file (Added: `timemachine/metadata/artists.json`)

A JSON array in ruling 1's order (the menu sorts by name itself). UTF-8, 2-space indent. Each entry is an object:

| Key | Required | Value |
| --- | --- | --- |
| `id` | yes | matches `^[A-Za-z0-9][A-Za-z0-9._-]*$`, unique ignoring case, not starting `Local_` or `Plex_`, not ending `_ids` |
| `find` | yes | exactly one of the three shapes below |
| `name` | no | non-empty string |
| `years` | no | `[first, last]`: integers 1900-2100 with first <= last; `last` may be `null` = still playing (memo 2a) |
| `skip` | no | array of non-empty strings, performer entries only; compared exactly |

`find` shapes:

- `{"collection": "<X>"}` where X equals `id` (the folder name is the collection, as on the classic options page).
- `{"phishin": true}` where `id` is `Phish`.
- `{"performer": [names], "media": [types]}` plus optional `"identifier": "<text>"` (memo 1a). `performer`: one or
  more non-empty strings with no `"` or `\`. `media`: one or more of `etree`, `audio`. `identifier`: non-empty string.

Two entries as they are shipped:

```json
{"id": "JerryGarciaBand", "name": "Jerry Garcia Band", "years": [1975, 1995],
 "find": {"performer": ["Jerry Garcia", "Jerry Garcia Band"], "media": ["etree", "audio"], "identifier": "jgb"}}
{"id": "Osees", "name": "Osees", "years": [1997, null], "find": {"performer": ["Osees", "Oh Sees", "Thee Oh Sees", "OCS"], "media": ["etree", "audio"]}, "skip": ["..."]}
```

Content:

- The first eight entries (the collections and Phish) carry only `id` and `find`; `theme.BANDS` names them.
- AllmanBrothersBand: ruling 1, `[1969, 2014]`. JerryGarciaBand: as above. Osees: skip exactly the four identifiers of
  memo 4a (`ShockWavesandShrunkenHeads_20`, `EXD-20-06-28`, `Peanut_Butter_Oven_EP-476`,
  `OCS_34_Songs_About_Death_and_Dying_Vol_3_Get_Stoved-2252`); the Daytrotter session stays.
- The fifteen picks, in ruling 1's order. Expected from the 2026-12-19 look-up, to be confirmed live by the build:

| id | find | years | recordings on Dec 19 |
| --- | --- | --- | --- |
| RailroadEarth | collection | 2001-null | 2236 |
| GreenskyBluegrass | collection | 2005-null | 1487 |
| TedeschiTrucksBand | collection | 2010-null | 1362 |
| Ratdog (name `RatDog`) | collection | 1995-2018 | 1322 |
| Drive-ByTruckers (name `Drive-By Truckers`) | collection | 1998-null | 1195 |
| Ween | collection | 1989-2024 | 1164 |
| LittleFeat | collection | 1970-null | 1126 |
| DerekTrucksBand | collection | 1991-2009 | 1063 |
| GovtMule (name `Gov't Mule`) | performer `Gov't Mule`, `Govt Mule`, `Government Mule`; etree, audio | 1994-null | 450 |
| PerpetualGroove | collection | 2002-null | 920 |
| KarlDensonsTinyUniverse (name `Karl Denson's Tiny Universe`) | collection | 1998-null | 767 |
| Lettuce | collection | 1998-null | 756 |
| MyMorningJacket | collection | 1999-null | 620 |
| GalacticFunk (name `Galactic`) | collection | 1994-null | 499 |
| PigeonsPlayingPingPong (name `Pigeons Playing Ping Pong`) | collection | 2008-null | 466 |

All entries after the first eight carry `name` and `years`. For each of the fifteen picks the build runs
`tools/artists.py check <id>` live and writes into `years` the first and last kept year it prints, with `null` when
the last kept year is the current year; a first or last year that rests on a plainly misdated recording is not used,
and is reported. An entry with fewer than 10 kept is left out and reported. A wrong match is
fixed with `skip` or a narrower performer name and reported. `years` on a collection entry is display only (ruling 5).

**Bad entry.** An entry that breaks a rule above (unknown key, wrong type, bad id, duplicate id: the later one) is
dropped and the rest of the list is used. All dropped entries are named in one warning.
**Broken file.** Missing, unreadable, not UTF-8 JSON, not an array, or no valid entry left: one warning, the list is
empty, and the box behaves as today (folders on the card, `collection:` queries).
Either way at most one warning per process, naming ids and the problem or the error type, never a path.

## 3. Delta

### 3.1 Added: `timemachine/artists.py` (the reader, D-638)

Standard library only; imports nothing from `timemachine`. Contract:

```python
@dataclass(frozen=True)
class Entry: id: str; kind: str; name: str | None; years: tuple | None; performers: tuple; media: tuple; identifier: str | None; skip: frozenset
PATH: str                                  # metadata/artists.json beside this module
def load(path) -> tuple[tuple[Entry, ...], list[str]]   # entries, problems; never raises, never logs
def entries() -> tuple[Entry, ...]         # load(PATH) once per process; logs the one warning
def entry(id) -> Entry | None              # exact id
def reset() -> None                        # forget the cached list (tests)
def find_clause(collection) -> str
def reason(entry, item, this_year=None) -> str          # "" = kept
def kept(entry, items) -> list[dict]       # new dicts, filtered and tagged
```

- `kind` is `collection`, `phishin` or `performer`. Annotations must work on the box's Python.
- `entries()` is safe when two threads call it at once (a lock), so there is still one warning.
- `find_clause(name)`: for a performer entry, `creator:("A" OR "B") AND mediatype:(etree OR audio)`, names and media in
  the list's order, parentheses kept with one name. For anything else, including a Python list, exactly
  `f"collection:{name}"` as today. A one-element list holding a performer id counts as that id.
- `reason`, performer entries, first match wins:
  1. identifier in `skip`: `in skip`
  2. `date` (its first element if a list), first 10 characters, is not an ISO date: `no usable date`
  3. `addeddate` is not a non-empty string: `no added date`
  4. year outside `years` (`null` last = `this_year`, default the calendar year): `year 2019 outside 1975-1995`
  5. `identifier` text not in the item's identifier, ignoring case: `no "jgb" in the identifier`

  For the other kinds only rule 2 applies, and only `tools/artists.py` asks.
- `kept` copies each kept item, turns `date` into a string if it was a list, makes `collection` a list (a string
  becomes one element, missing becomes empty) and appends the entry's id if absent. Running it twice changes nothing.

### 3.2 Modified: `timemachine/Archivary.py` (ruling 4, D-639)

- `_get_piece`: the query is `{find_clause(collection)} AND date:[{min_date} TO {max_date}]`, with
  ` AND addeddate:[{min_addeddate} TO {max_date}]` added for a top-up. For Allman Brothers Band, exactly:
  `creator:("Allman Brothers Band" OR "The Allman Brothers Band") AND mediatype:(etree OR audio) AND date:[1960-01-01 TO 2026-12-31]`
- `_get_chunk`: `{find_clause(self.collection_list)} AND year:{year}`. It and `_get_tapes_year` have no caller today;
  `_get_tapes_year` passes its items through `kept` when the name is a performer entry.
- The date window stays the caller's. `years`, `skip` and `identifier` are applied to the items, never in the query.
- `get_all_tapes`: for a performer entry, items go through `artists.kept` before both `store_metadata` calls. The next
  page's date, the row count and the stop rule use the **raw** page: continue while `current_rows < 1.25 * total` and
  the last raw page held an identifier not seen in this call. (Today's rule, "something new was stored", would stop
  early on a page that is all filtered out.) The next date is that of the raw page's last item with a usable date
  (3.1 rule 2, so a list gives its first element); with none, stop. For every other name the loop is unchanged.
- This covers each caller: first download (`load_current_tapes`), `reload_ids`, the `with_latest` and updater top-up
  (`min_addeddate`), and the id refresh (`download_ids`, which passes the name explicitly because its folder is
  `<id>_ids.refresh`).
- `load_current_tapes`: for a performer entry's folder (name from the folder, without `_ids`), each period's items go
  through `artists.kept` after the newest `addeddate` is taken from the raw items and before the `collection` filter.
  So a folder downloaded earlier without the tag shows its usable items, and a later `skip` or narrower `years` takes
  effect at the next start. Files on disk are not rewritten. An item `skip` hides is not fetched again.
- `GDSetBreaks.get_artist_set_dict`: a row matches when `sd.artist` equals the artist, or equals it once its spaces are
  removed (memo 3a). Only `Jerry Garcia Band` has spaces in the file, so no other artist changes. Venues follow:
  `GDTape.venue` already prefers the set-break file.
- Nothing kept on a first download: no period file and no marker, so the search runs again at each start, as for an
  empty collection today.
- Known limit, accepted: the refresh compares the old folder's raw count with the filtered new one (98%, no period
  file missing). Only a folder without the marker is refreshed, and a finished first download sets it, so a `skip` or
  `years` edit never starts a refresh. A folder copied by hand, or whose first download was cut short, and whose entry
  is then narrowed can fail at every start: one background download each time; its old files stay and load
  filtered. Moving the folder away cures it (3.6).
- Unchanged: `store_metadata`, `REQUIRED_KEYS`, refresh swap rules, best-tape pick, players, `GDTape`.

**One recording in two artists' folders.** Each folder keeps its own copy with its own id. `GDTape.artist` is
unchanged: with one chosen name it is that name; with several it is the first chosen name, in `COLLECTIONS` order,
found in the copy's `collection`. So each copy is its folder's artist, and the date shows as two bands. If
archive.org's own `collection` of the item also holds a chosen name earlier in `COLLECTIONS`, that one wins, as today.

### 3.3 Added: `tools/artists.py` (ruling 9)

Standard library and `requests`. It loads `timemachine/artists.py` by file path (as `tools/ui_switch.py` does with its
module), so it needs no package import, and reads the checkout's `artists.json`. It puts the module in `sys.modules`
before running it; a dataclass with postponed annotations fails to load otherwise.

- `list`: one line per entry, tab separated: id, name (or `-`), how it is found, years (`1997-now`, or `-`). No network.
- `check <id>`: prints `query: <query>`, then one line per item sorted by date, undated last, tab separated:
  `date` (or `-`), identifier, title, `kept` or `skipped: <reason>`. Then
  `found N, kept K, first year Y1, last year Y2` (`-` when none kept).
  - The query is `find_clause(id)` without the date window, so undated and out-of-range items show with a reason.
  - It follows the API's `cursor` to the end. Fields: identifier, title, date, addeddate, collection. 60 s per request.
  - Titles: whitespace collapsed, non-printing characters removed, cut at 80 characters.
  - Phish: prints that its shows come from phish.in, no network, exit 0.
- Exit codes: 0 done; 1 the list is broken or archive.org failed; 2 wrong usage or an id not in the list.
- Dropped list entries are printed to stderr by both commands; exit 0 if the rest loaded.
- Failure text: `archive.org did not answer (<error type>)` or `archive.org answered <HTTP code>`. No URL, address,
  response body or traceback. Nothing is written to disk. `main(argv, get=None)` takes the getter for tests.

### 3.4 Modified: `timemachine/ui/` (rulings 2, 6, 7; D-640)

- `theme.py`: new `set_listed(mapping)`, `None` clears. Mapping: `{id: (name or None, years or None)}`.
  - `band()` name: override, then `BANDS`, then listed, then derived. Colors are unaffected.
  - `year_range()`: override, then `BANDS`, then listed, then `None`. A listed range may be `(first, None)`.
  - With nothing set, both answer exactly as today. `theme.py` and `menus.py` never read the file; only `app.py` and
    `adapters.py` may import non-UI modules (existing import test).
- `app.py` `main`: after the settings are applied and before the board is built, `theme.set_listed` gets the list.
- `app.py` `installed_collections`: with a list, `menus.installed_names` of the list's ids. With an empty list, as today.
  - A folder not in the list is not shown and not touched. A chosen name not in the list loads, gets no row, and the
    Artist value is its name when alone, else `N bands`. `menus.py` needs no change: ALL BANDS is current only when the
    chosen set equals the list's set, and picking it saves the list's ids.
- `app.py` `default_archive`: names in the list (ignoring case) are known. The downloaded names file is read only when
  some chosen name is outside the list; then only those names are looked up in it, with today's 1880 fallback and
  warning. All chosen names in the list: 1960, no file read, no warning.
- `states.py` `_hold_play`: when the range's last year is `None`, use the model's last recorded year, never below first.
- `screens.py`: section 3.5.

### 3.5 Modified: `timemachine/ui/screens.py`, years footer (ruling 10, GZ-D-044)

Applies to one band's footer and to the combined one, drawn whenever more than one band is loaded (two bands or ALL
BANDS). W = 160. `y` is the chosen year.

- **Span.**
  - One band: `year_range`, with a `None` last year read as the latest year with a count (or first, if none). Then
    widened, both ends, only to years whose count is above 0. With no range: first to last year with a count. With
    neither: `y` alone.
  - Combined: first to last year with a count, as today.
  - Never widened for a year without a recording, and never to fit `y`. `y` is always inside in use, because the Year
    knob runs from the first to the last recorded year. If a caller passes a `y` outside, no bar is amber and there is
    no triangle. The span depends on counts only, so it stays still while the knob turns.
- **Bars.** n years; year i has `x0 = 5 + int(i*150/n)`, `next = 5 + int((i+1)*150/n)`.
  - With gap, when `150 // n >= 4` (n <= 37; every bar stays 3 px or wider): `x1 = max(x0, next - 2)`.
  - Without gap, n >= 38, for the whole footer: `x1 = max(x0, next - 1)`.
  - Height in drawn rows, v the year's count, mx the highest count: `max(1, round(15*v/mx))` with shows, 1 without;
    the chosen year `max(3, that)`. Bottom row 124; top row `125 - h`, so never above row 110. Effect: a year without
    shows goes from 2 rows to 1, the tallest bar from 20 to 15.
  - Color: `tuple(int(c * 0.45) for c in color)` of the band accent, or of `NEUTRAL[1]` when combined (Grateful Dead
    `(114, 28, 37)`, combined `(109, 109, 106)`). A year without shows is `OFF`. The chosen year is full `AMBER`.
- **Triangle.** `AMBER`, rows 105, 106, 107, widths 7, 5, 3. Centre `cx = (x0 + x1) // 2` of the chosen bar (an even
  width rounds left), clamped to 3..W-4. Rows 108 and 109 stay clear. Drawn as three horizontal lines by a helper that
  takes `x0, x1`. Real centres lie in 5..154, so the clamp is only a guard, tested through the helper alone.
- The now-playing footer and everything above row 105 do not change. No decade labels.
- References regenerated with `tools/render_screens.py --update-references <names>`, nine files in
  `test/reference/ui/screens/`: `S04a-dial-first-run`, `S04b-dial`, `S04b2-dial-rolling`, `S04c-dial-noshow`,
  `S04d-dial-noyear`, `S04f-dial-today`, `S04g-dial-all-bands`, `S04h-dial-two-bands`, `S15-dial-year-range`. No other
  reference changes (S04e shows the now-playing footer). Pillow on the Mac must have raqm; `~/.venvs/gizzstream` has it.

### 3.6 Modified: `setup.py`, docs

- `setup.py`: `metadata/artists.json` in `package_data`.
- `docs/AddingArchives.md`: short "Add an artist" section: edit `artists.json` (the keys of section 2), run
  `tools/artists.py check <id>`, release. Says: a band still playing has `null` as last year; `skip` works at the next
  start; widening `years`, or changing `performer`, needs that `<id>_ids` folder moved away so it downloads again, as
  does a folder whose refresh fails at every start; a box on ALL BANDS gets a new artist after ALL BANDS is picked again.
- `README.md`: names the list and the tool.
- `docs/ARCHITECTURE.md`: the new module and its dependency row; list, performer search, tag and filter under archives;
  `artists.json` under files; Artist menu, start year and Dial footer; tools; testing.
- `docs/CODEMAP.md`: new module, metadata file, tool and test file; counts recounted from the tree.
- `docs/UI.md`: names and years order, Artist rows, the year bars (GZ-D-044) wherever the old footer is described.
- `agents/IMPLEMENTATION.md`: one change-log entry, newest first, with GZ-D-044 and D-638 to D-640.

### 3.7 Modified: existing tests

Exactly nine tests change, all footer expectations; their names stay (V1 counts cases). Found by drawing 3.5 in a
scratch copy of 7a55bf8 and running the whole suite. Dim neutral is `(109, 109, 106)`, dim Grateful Dead `(114, 28, 37)`.

In `test/test_fix_pack.py`:

| Test | Expectation becomes |
| --- | --- |
| `test_r4_the_footer_does_not_move_when_the_dial_turns_to_a_date_of_another_band` (:1307) | colors amber, dim neutral, off, black; `shape` compares rows 110-124 only (the triangle moves with the year) |
| `test_r4_the_bars_are_neutral_off_or_amber_and_their_heights_follow_the_shows` (:1323) | dim neutral; heights counted on rows 110-124: 1970 15, 1969 4, 1972 8 (no `+ 1`) |
| `test_r4_the_bar_colour_is_the_neutral_one_whatever_the_shown_band` (:1338) | dim neutral |
| `test_r4_with_one_band_the_footer_is_the_one_of_today` (:1344) | the 1969 pixel is dim Grateful Dead; the byte comparisons stay |
| `test_r10_the_all_bands_footer_has_bars_of_mixed_height_and_the_current_year_amber` (:1801) | columns read on rows 110-124 (the triangle covers neighbouring years); dim neutral |
| `test_r4_a_footer_whose_shows_are_all_in_one_year_is_one_bar` (:2048) | dim neutral; top row 110, row 109 black |

In `test/test_ui_screens.py`:

| Test | Expectation becomes |
| --- | --- |
| `test_year_footer_range__a_known_band_takes_its_table_range` (:964) | a count in 1999 widens the span to 1965-1999: x 153 dim Grateful Dead, 154 black, 5-7 still off; comment corrected |
| `test_year_footer_range__an_unknown_band_takes_the_range_of_its_counts` (:977) | x 5, 33, 125, 153 are the dimmed accent |
| `test_empty_year_bars` (:2192) | 1977 amber on rows 122-124; the other years off on row 124 and black on 122-123 |

Green again without an edit once the nine references are redrawn: `test_screen_parity`, the two `test_tool_renders__*`
tests of pictures and table, and `test_r10_each_new_picture_has_a_sample_and_a_reference_within_the_limits`.

No other test changes. `test_ui_app.py`, `test_ui_menus.py`, `test_ui_render.py` and `test_ui_engine.py` (with :338 and
:375-423, no built-in years for Osees and LittleFeat) pass as they are. No test calls `installed_collections` or
`default_archive`. Any other test that has to change is reported in `AMENDMENTS.md`.

### 3.8 Removed

Nothing.

## 4. Requirements

Tests go in `test/test_artists.py`, named `test_r<n>_...`, unless stated. No network: archive.org answers are fixtures.
An autouse fixture there calls `artists.reset()` and `theme.set_listed(None)` before and after each test; a test that
needs its own list patches `artists.PATH`.

| # | Requirement | Tests cover |
| --- | --- | --- |
| R1 | The shipped list loads with no problem, in ruling 1's order, and holds section 2's content. | Every id once and in order (picks left out under the floor are named in the test); ABB, JGB, Osees and GovtMule `find`, `years`, `skip` exact; every entry after the eighth has name and years; file listed in `setup.py`. |
| R2 | Bad entries are dropped and a broken file falls back, with at most one warning. | Each rule of section 2 broken once; two bad entries give one warning naming both; missing, empty, not JSON, not UTF-8, object instead of array, all entries bad give `()` and one warning over many calls; no path in the text. |
| R3 | `artists.py` imports only the standard library, and nothing is read at import. | Import in a clean process with `timemachine` absent. |
| R4 | Performer queries are exactly 3.2's on every path; all others are byte for byte as before. | Full query strings for first download, top-up, `_get_chunk`, refresh for ABB, JGB (no `jgb` in the query), Osees; literal strings for `GratefulDead` in `_get_piece` (both forms) and `_get_chunk` with a list; all again with a broken list. |
| R5 | Only wanted performer items are stored, tagged with the id. | Each reason of 3.1 and its order; `null` last year across a new year; `date` and `collection` as string or list; `kept` twice equals once; input not mutated; a collection entry's items stored untouched, `years` or not. |
| R6 | Paging follows the raw pages. | A first page all filtered, then a good page: both fetched, good one stored; stops when a page brings nothing new; next date from the raw page, also when its last item's `date` is a list, missing or broken; nothing kept writes no file and no marker; the collection loop makes the same requests as before. |
| R7 | Loading honours the list for folders already on the card. | Untagged performer folder loads its usable items; a new `skip` hides a stored item; newest `addeddate` from raw items; files unchanged on disk. |
| R8 | `GDTape.artist` is the artist's id, also with several names chosen and for a shared recording. | One name; several; the same identifier in two folders gives two tapes, one per artist; a raw collection with an earlier chosen name wins. |
| R9 | JGB gets its set breaks and the file's venue. | A date from `set_breaks.csv` for `JerryGarciaBand`: breaks and venue text; `GratefulDead`, `Ratdog`, `DeadAndCompany` rows same as by exact match. |
| R10 | `tools/artists.py` as 3.3. | `list`; `check` with all reasons, two pages by cursor, title clean-up, totals; Phish; unknown id 2; no arguments 2; HTTP 503 and a timeout 1 with no URL; nothing written; runs as a script for `list`. |
| R11 | The Artist list and ALL BANDS come from the list. | Rows: ALL BANDS, every entry sorted by name, BACK; an unlisted folder not shown and still on disk; unlisted chosen name loads, value as 3.4; ALL BANDS saves the list's ids; broken list gives the folders. |
| R12 | Names and years from the list, below overrides and `BANDS`. | ABB, JGB, Osees; override wins; `BANDS` wins; cleared gives today's answers; `main` sets them before anything is drawn; hold Play on a band with `null` last year. |
| R13 | Start year. | All listed: 1960, names file not opened, no warning; one unlisted and known: 1960; unlisted unknown: 1880; unlisted and no file: 1880 with the warning. |
| R14 | Footer span. | Range only; widened by a recorded year before and after; not by a zero count; `None` last year; no range; nothing at all; same span for every `y`; combined with two bands and with ALL BANDS; `y` outside draws no amber. |
| R15 | Bars and triangle. | Heights 1, 3 and 15 rows; quiet, busy and empty chosen year; exact colors; gap at n = 37, none at 38 and 62; triangle rows, widths, centre on odd and even bars, first and last year; the clamp, by calling the helper only; rows 108-109 clear; pixels above row 105 equal before and after for both footers. |
| R16 | Nine references redrawn, no other. | `test/test_ui_screens.py` reference comparison passes; `git diff --name-only` lists exactly those nine PNGs. |
| R17 | Docs as 3.6. | The doc files name `artists.json` and `tools/artists.py`; reviewer reads the rest. |
| R18 | Nothing else breaks. | Full suite once, no failure, `test/test_artists.py` ran. |

Human checks H1 to H4: as in the brief, text unchanged. Memo answers do not alter them (1a keeps H2's Jerry Garcia
Band step).

## 5. Out of scope (each absent from the diff)

- `timemachine/config.py` and the options file or its format (released in the brief, not needed).
- `theme.BANDS`, `ERAS`, scenes, art packs, and any color for a new artist.
- Classic screen code: `timemachine/main.py`, `controls.py`, the options page.
- Background download of artists not chosen; deleting or rewriting folders on the card.
- Best-tape pick, refresh swap rules, `store_metadata`, players, Sonos.
- `timemachine/metadata/set_breaks.csv`, `test/conftest.py`, installer and service files.
- A decade label on the footer, and any change to the now-playing footer.

## 6. Decisions beyond the brief

No behaviour-level choice is open; the memo settled four. These ids are recorded in the change log:

- **GZ-D-044** Year bars: 3.5. The span grows only to years with a recording on the box, as the owner was told after
  the memo. Trade-off: a band whose table ends in 2026 grows by itself when a 2027 show arrives.
- **D-638** The list is read by its own small module, not `config.py`, so the Mac tool and the box share one reader.
- **D-639** Filters run on items, not in the query, so the query is ruling 4's exactly and `check` can say why an item
  was left out. Cost: JGB downloads about 325 rows it then drops. The same filter runs on load, so `skip` edits work
  without a new download.
- **D-640** The UI gets names and years pushed in by `app.py`, as overrides are, so `theme.py` stays free of file reads
  and its existing tests hold.

## 7. Errors, security, limits

- archive.org failure during a first download: as today (the program exits, systemd restarts it, finished lists stay).
- The list is repo content, but names go into a query: quotes and backslashes are refused, and ids become folder names,
  so separators and leading dots are refused.
- archive.org titles are untrusted text printed to a terminal: 3.3's clean-up applies.
- No secret is read or printed. Requests carry no personal data.
- Memory with all artists is H4's check (under 400 MB); estimated, not measured.

## 8. Notes for engineers

- Ruling 12: a scripted file change that is denied is made once with Edit or Write and reported. Any other denial is
  final: stop, quote it, report. Never a third way. Each goes under `## Mason friction` in the report.
- Live archive.org use is limited to `tools/artists.py check` in PLAN T4. Counts drift daily, so no test holds a live
  number.
- Line numbers here are from `main` at 7a55bf8.
