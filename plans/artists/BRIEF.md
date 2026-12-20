# Brief: artists

size: standard
build-type: feature
prompt-token-budget: 120M

## Why

Build 3 of the order the owner agreed on Dec 16. Three things:

1. **One shared artist list.** Today the Artist menu shows whatever show lists happen to be on
   the card (`metadata/<C>_ids` folders), so two boxes can drift apart. The owner wants ONE
   list, kept in the repo, that every box follows after Menu > Update. Adding an artist later
   is a one-line change to that list.
2. **Performer search.** Some bands the owner wants have no archive.org band collection:
   Allman Brothers Band, Jerry Garcia Band and Osees. Their recordings are found by performer
   (archive.org `creator`) instead of by `collection:`. The list says which way each artist is
   found.
3. **Year bars on the Dial** (designer Vesper's ruling, Dec 19). With about 26 bands the ALL
   BANDS footer spans 62 years and the chosen year gets lost among its neighbours. The bars get
   quieter and the chosen year gets an amber triangle marker.

Memory was measured on unit 1 first (Dec 19, all 8 show lists on the card): about 16 MB fixed,
then 5 to 6 KB per tape. All 8 bands load together in 158 MB (peak 236 MB); the box process ran
at 233 MB with the Dead alone, out of 1.8 GB. Archive.org counts on Dec 19: Allman Brothers
94 `etree` items / 214 `etree` or `audio`; Jerry Garcia Band 41 / 46; Osees 0 / 27. So the
small new artists add under 2 MB each; the owner's other picks (ruling 1) add a few thousand
tapes in all, about 60 to 90 MB at most. Memory is not a limit, also on unit 2 (1 GB). No
memory guard is needed in the code.

## Facts about the repo (read 2026-12-19 at main = stable = 7a55bf8, after fix-pack PR 18)

A line number that has moved is a fact to correct, not a stop.

- **Installed bands today.** `app.installed_collections()` (`ui/app.py:143`) lists every
  `<C>_ids` folder in `config.DB_PATH` plus the chosen `COLLECTIONS`, ordered by
  `menus.installed_names` (`ui/menus.py:103`, by screen name). It feeds `Controller.installed`
  (`app.py:520`), the Artist list (`menus.artist_rows` `:94`, `states.py:1472`, `_row_artist`
  `:1539`) and ALL BANDS (`menus.current_band` `:80`: ALL BANDS = the chosen set equals the
  installed set). On unit 1 the folders are BillyStrings, DarkStarOrchestra, DeadAndCompany,
  GratefulDead, JoeRussosAlmostDead, KingGizzardAndTheLizardWizard, Phish, WidespreadPanic.
- **Switching.** `App._do_artist` (`app.py:777`) saves `COLLECTIONS` with
  `config.update_options` and restarts. At start `default_archive` (`app.py:1178`) builds
  `Archivary.Archivary(config.DB_PATH, ..., collection_list=COLLECTIONS, date_range=(start,
  this year))`; `start` is 1960 only when every chosen name is in
  `~/.etree_collection_names.json`, else 1880, and a missing file logs
  `collection names not read (FileNotFoundError); the date range starts in 1880` (unit 1 has no
  such file today). A collection with no `_ids` folder is downloaded at start, with S03
  Collecting (`screens.collecting` `:548`) showing progress.
- **How a collection is found.** `Archivary.__init__` (`Archivary.py:290`) sends Phish to
  `PhishinArchive`, `Local_`/`Plex_` names to theirs, and every other name to one `GDArchive`
  (`:1868`). `BaseArchive.__init__` (`:551`) makes one `<C>_ids` folder per name and an
  `IATapeDownloader`. `IATapeDownloader._get_piece` (`:1009`) builds the archive.org scrape
  query `collection:{collection} AND date:[...]` (`:1018`, and `:1021` with `addeddate`);
  `_get_chunk` (`:1059`) has a third `collection:` query. Every download goes through
  `get_all_tapes(iddir, ..., collection=...)` (`:912`), with the collection taken from the
  folder name; that covers the first download, the `with_latest` top-up of
  `Archivary_Updater` (`:2653`) and the best-tape id refresh (`download_ids` `:1944`,
  `refresh_ids` `:464`).
- **Which tapes belong to a band.** `load_current_tapes` keeps a stored tape only when its
  `collection` field holds a chosen name (`:2032`, `:2037`), and `GDTape` sets `artist` from the
  first chosen name in that field (`:2157`). An item found by performer has no band collection
  in that field, so as written it would be dropped.
- **Names and colors.** `theme.BANDS` (`ui/theme.py:78`) holds name, accent, palette and year
  range for the 8 bands; `theme.band()` derives a stable name and colors for any other
  collection (`AllmanBrothersBand` -> `Allman Brothers Band`); `ui.json` band overrides win
  over both. `year_range` gives None for an unknown band.
- **Playback** of any archive.org item goes through `GDTape.get_metadata` by identifier, so an
  item found by performer plays like any other. Formats: `_playable_formats` (`:684`). MP3-only
  tapes failing to play is a known open bug (about 69 recordings, e.g. a Panic 10/5/14 tape)
  and is NOT fixed here; it gets its own small build.
- `setup.py` `package_data` is an explicit file list (`:61`).
- Decisions so far end at GZ-D-043 and fix-pack's D-637. Continue from GZ-D-044 and D-638.

## Rulings (settled; not memo choices)

1. **The list.** New file `timemachine/metadata/artists.json`, shipped in the repo and added to
   `setup.py` `package_data`. One entry per artist, in this shape:
   `{"id": "AllmanBrothersBand", "name": "Allman Brothers Band", "find": {"performer":
   ["Allman Brothers Band", "The Allman Brothers Band"], "media": ["etree", "audio"]},
   "years": [1969, 2014]}`. `find` is one of `{"collection": "<archive.org collection>"}`,
   `{"phishin": true}` or `{"performer": [...], "media": [...]}`. Optional keys: `name`,
   `years`, `skip` (archive.org identifiers never to load). `id` is the name used everywhere
   else (`COLLECTIONS`, `<id>_ids`, `theme`, `ui.json` overrides, art packs).
   It holds, in this order: GratefulDead, KingGizzardAndTheLizardWizard, Phish, BillyStrings,
   WidespreadPanic, DeadAndCompany, JoeRussosAlmostDead, DarkStarOrchestra (all `collection`,
   Phish `phishin`), then AllmanBrothersBand (performer "Allman Brothers Band", "The Allman
   Brothers Band"; media etree, audio; years 1969-2014), JerryGarciaBand (performer "Jerry
   Garcia Band"; media etree, audio; years 1975-1995), Osees (performer "Osees", "Oh Sees",
   "Thee Oh Sees", "OCS"; media etree, audio; years 1997-2026), then the owner's picks of
   Dec 19, in this order: Railroad Earth, Greensky Bluegrass, Tedeschi Trucks Band, RatDog,
   Drive-By Truckers, Ween, Little Feat, Derek Trucks Band, Gov't Mule, Perpetual Groove,
   Karl Denson's Tiny Universe, Lettuce, My Morning Jacket, Galactic, Pigeons Playing Ping
   Pong. These were not looked up from here (no archive.org access in the design thread), so
   the build resolves each one live with `tools/artists.py` (ruling 9) and writes what it
   finds: if archive.org's `etree` has a band collection for that band, the entry is
   `collection` and `id` is that collection's identifier (so the folder matches what the
   classic options page would make); otherwise it is `performer` over `etree` and `audio`, with
   the band's usual spellings, and a CamelCase `id` (`GovtMule`). `years` come from the live
   first and last show year. An artist with fewer than 10 recordings kept is left out of the
   list and reported (Gov't Mule may be one). A wrong match (another band of the same name) is
   fixed with `skip` or a narrower performer name, and reported. A missing or broken
   file logs one warning and the box behaves as today (folders on the card).
2. **One list for every box.** The Artist menu and ALL BANDS use the list's artists, not the
   folders on the card. ALL BANDS means every artist in the list. A folder on the card that is
   not in the list is left on disk, never deleted, and not shown. A chosen name in `COLLECTIONS`
   that is not in the list still loads as today (no change to the options file).
3. **Choosing an artist with no show list yet** works as switching does today: save,
   restart, S03 Collecting downloads it, then the Dial. No background pre-download. ALL BANDS
   on a box missing some lists downloads those at that start.
4. **Performer search.** For a `performer` artist the scrape query is
   `creator:("A" OR "B") AND mediatype:(etree OR audio) AND date:[...]` (plus `addeddate` for
   the top-up), in `_get_piece`, `_get_chunk` and every other path that downloads ids
   (first download, `with_latest` top-up, id refresh). Only items with a usable `date` whose
   year is inside the entry's `years` are kept; identifiers in `skip` are dropped. Each kept
   item gets the artist's `id` added to its stored `collection` field when it is written to
   `<id>_ids`, so `load_current_tapes`, `GDTape.artist`, set breaks and best-tape work
   unchanged. Two artists may share an item; each folder keeps its own copy.
5. **Collection and Phish entries** download exactly as today (same query, same folders), so
   the 8 existing show lists on unit 1 are reused, not fetched again.
6. **Names, colors, years.** A list entry's `name` and `years` are used where `theme.band` and
   `year_range` have nothing for that id; `theme.BANDS` and `ui.json` overrides still win. New
   artists get the derived colors (the owner may set accents later in `ui.json`). No new
   scenes or art for them.
7. **Date range at start.** An id in the list counts as known for `default_archive`'s start
   year, so the 1880 fallback and its warning go only for names outside the list.
8. **Classic UI** gets performer search for free (same `Archivary`), nothing else.
9. **New tool `tools/artists.py`** (stdlib + requests, runs on the Mac or a box):
   `check <id>` runs that entry's query live and prints the count, first and last year, and
   every item with date, identifier, title and `kept` or the reason it was skipped;
   `list` prints the entries. No writes.
10. **Year bars (Vesper, GZ-D-044).** Every Dial year footer, one band and ALL BANDS
    (`screens.dial` years branch, about `screens.py:399`), is drawn this way; the reference
    sheet is `plans/artists/vesper-histogram-ruling.png` in the project files (owner copy, not
    in the repo):
    - Bars at about 45% brightness of their color: the band accent for one band, `NEUTRAL[1]`
      for ALL BANDS (dark red for the Dead, grey for ALL BANDS). Max bar height 15 px, bottom
      edge where it is today; a year with shows is at least 1 px.
    - The chosen year's bar is full AMBER at its own count's height, at least 3 px tall, so a
      quiet year still shows.
    - An AMBER triangle pointing down, about 7 px wide and 3 px tall, sits at a fixed height
      above the tallest possible bar (top of the footer), centred on the chosen year's bar and
      kept inside the screen at the first and last year. It moves with the Year knob.
    - 1 px gap between bars when a bar is at least 3 px wide; no gap when narrower (62 years).
      No decade labels.
    - Nothing else on the Dial changes. The S04 references that show the years footer are
      regenerated; list each changed file.
11. **Docs.** `docs/AddingArchives.md` gets a short "Add an artist" section (edit
    `artists.json`, run `tools/artists.py check`, release); README names the list.
12. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file
    change is made once with Edit or Write and reported; any other denial is final: stop and
    report). Never try a denied step a third way. Note each one under `## Mason friction`.

No other behaviour changes.

## Owner setup before the build

None on the box. On the Mac: nothing by hand on git (`start.sh` returns to `main`). Quit
Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/Archivary.py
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

Limits on the shared files:
- `Archivary.py`: reading the list, the performer query, the `collection` tag on stored items,
  the `years`/`skip` filter. No change to the best-tape pick, refresh swap rules or players.
- `ui/`: the installed list, ALL BANDS, names/years from the list, the start year. Nothing else.
- `config.py` only if a list helper must live there.

## Validation

- **Close limit.** The suite passed 190 s at best-tape and has grown, so the spec carries
  `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if `test/test_artists.py` ran and nothing failed (planted pass). No network: archive.org
  answers are fixtures. Cover at least:
  - the list loads; a missing, empty or broken file falls back to the folders, with one warning;
  - Artist rows and ALL BANDS come from the list (every entry plus ALL BANDS and BACK),
    sorted as today; a folder not in the list is not shown and not deleted; a chosen name outside the
    list still loads;
  - the exact scrape query for a performer entry (first download, top-up with `addeddate`,
    `_get_chunk`, id refresh) and that collection entries' queries are byte-for-byte as before;
  - stored performer items carry the id in `collection`; an item with no date, a year outside
    `years`, or an identifier in `skip` is not stored; `GDTape.artist` is the id;
  - names and Dial year ranges for the three new ids; BANDS and overrides still win;
  - the start year is 1960 when every chosen id is in the list, with no warning;
  - `tools/artists.py check` and `list` on fixtures;
  - year bars: the chosen year is AMBER and at least 3 px; the triangle is centred on it and
    clamped at both ends; bars dimmed and at most 15 px; gaps only when bars are 3 px or wider;
    the regenerated S04 references match `render_screens.py`.
- **Owner-run (human) checks** on unit 1 (Wi-Fi "This One", Sonos room "Office"), on the build
  branch. Deploy (no installer re-run: no service change):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/artists && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/artists";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  Use Menu > Restart, never pull the power. Record each check in the build session
  (`record artists Hn pass|fail`) or from a Terminal tab.

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone | Headphones or speaker on the jack |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | no | no | no |
  | H2 | no | yes | no | no | yes |
  | H3 | no | yes | no | yes (Sonos app) | no |
  | H4 | no (SSH only) | yes | no | no | no |

  - **H1 (the list and the year bars):** Menu > ARTIST lists ALL BANDS, every artist in the
    list by name, then BACK. On the Dial, turn the Year knob across a quiet year and a busy
    one: the amber triangle and bar always show which year is chosen. Over SSH,
    `~/tm-env/bin/python ~/gizzstream/tools/artists.py check Osees` prints the items and which
    were kept.
  - **H2 (a new artist on the jack):** Speaker THIS BOX. Pick Allman Brothers Band: Collecting,
    then the Dial on ABB's years. Play a show: it plays. Then Jerry Garcia Band, same. Then
    Osees: the Dial shows its dates; play one (an MP3-only tape may show "Couldn't play": that
    is the known separate bug, note the date and try another).
  - **H3 (Sonos):** Speaker Office, an Allman Brothers show plays in Office and the Sonos app
    shows its titles.
  - **H4 (ALL BANDS and memory):** Menu > ARTIST > ALL BANDS. The first time, Collecting
    downloads every list not yet on the card, which can take several minutes. Then the Dial
    shows all bands. Over SSH: `ps -eo rss=,args= | grep '[b]in/timemachine'` and `free -m`. Pass if
    the box process is under 400 MB and the box plays. Then back to the owner's usual band.
  - A check recorded fail is either waived (`waive artists Hn <reason>`) or fixed and
    re-recorded before the merge. Merge (merge commit) only when Close's last line says
    `pr: <url> ready`. Then `git push origin origin/main:stable`, and set `UPDATE_BRANCH` back
    to `stable`, `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. The final `artists.json` entries, and the tests changed because the Artist list now comes
   from it.
1b. For each of the owner's Dec 19 picks: collection or performer, the id, kept count, years,
   and any artist left out or narrowed, with why.
2. The exact performer query for each new artist, and each new artist's kept count, first and
   last year from a live `tools/artists.py check` run (with the time of the run).
3. Every Osees item from that run: date, identifier, title, kept or why not.
4. How the `collection` tag is added, and every download path that now honours `find`.
5. The S04 reference files regenerated for the year bars.
6. Pi commands to deploy, to return to `stable`, and how to add an artist later.
