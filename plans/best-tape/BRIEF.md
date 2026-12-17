# Brief: best-tape

size: standard
build-type: feature
prompt-token-budget: 120M

## Why

Build 1 of the post-wifi-setup roadmap the owner agreed on Dec 16 (PRIORITY). A date can have
5 to 10 tapes. Today the box plays whichever one the old deadstream score puts first. That
score mostly counts downloads and only spots a soundboard for the Grateful Dead (stream-only
items), so for King Gizzard it never really prefers a soundboard. The owner wants the box to
pick the best recording by itself: soundboard over audience, good ratings and reviews, the
best format the output can use. The Tapes list should show why (source and stars).

The same build cleans the show data the screen shows (venue, city, track titles), because the
picker and the cleaner read the same fields. It also fixes a small Sonos bug seen in the
wifi-setup checks.

Prior art (read, don't depend on): Relisten (MIT licence) picks a show's default recording by
soundboard first, then favoured tapers (Charlie Miller), then the newer etree ID, then a
weighted rating that mixes the tape's reviews with the show's
(`RelistenNet/RelistenApi` `RelistenApi/Services/Catalog/CatalogSourceRanking.cs`,
`relisten-web` `src/lib/sortSources.ts`). This build takes the idea, not the code, and credits
it in `docs/UI.md`. The box keeps reading archive.org directly. It never calls Relisten's servers.

## Facts about the repo (read 2026-12-16 at main = stable = 811c629, after wifi-setup PR 12)

A line number that has moved is a fact to correct, not a stop.

- **Which tape plays.** The gizz UI plays `tapes[0]` of `archive.tape_dates[iso]`
  (`ui/app.py` `_do_play` `:569`, `_pick`). That list is sorted once at load by
  `compute_score` (`Archivary.py` `BaseArchive.get_tape_dates` `:454-474`, sort_within).
  `GDArchive.best_tape`/`resort_tape_date` (`:1720-1743`) re-sort and fetch the first 3 tapes'
  metadata over the network; the gizz UI calls `best_tape(date, resort=False)` only for the
  venue (`ui/adapters.py` `venue` `:189`).
- **The old score.** `GDTape.compute_score` (`Archivary.py:1892-1921`): +10 for stream-only
  items (the Dead's soundboards), `FAVORED_TAPER` points (config default `["miller"]`,
  `config.py:72`), title fraction and track count when metadata is cached,
  `download_rate` (downloads per day since added, unbounded: about 10 for a 2022 Gizz show,
  which swamps everything else), `log(1+downloads)`, and `0.5*(avg_rating - 2/sqrt(n))`.
  `GDTape.__init__` (`:1855-1887`) keeps only `date identifier avg_rating format collection
  num_reviews downloads addeddate`; `num_reviews` defaults to 1 and `avg_rating` to 2.
- **What archive.org already sends.** `IATapeDownloader` (`:651-683`) asks the scrape API for
  `identifier date avg_rating num_reviews num_favorites stars downloads files_count format
  collection source subject type addeddate`. So `source` and `num_favorites` are already in the
  cached id files (`<dbpath>/<Collection>_ids/ids_<period>.json`) when archive.org has them.
  `venue`, `coverage` (city) are NOT asked for. The scrape API does serve them (checked live
  2026-12-16).
- **Id files are only rewritten when tapes are added.** `store_metadata` (`:107-138`) writes a
  period file only when it gains new identifiers (`n_period_tapes_added > 0`). So asking for
  more fields changes nothing on a box that already has its id files: a one-time refresh
  must replace them (ruling 6).
- **Venue for a show nobody played yet.** `GDTape.venue` (`:2057-2085`) uses set data
  (`metadata/set_breaks.csv`, Dead-family bands only, no Gizz), else the cached item
  metadata, else returns the **identifier**. So the Dial can show `kglw2022-10-02.MC59` as the
  venue of a Gizz show whose metadata is not cached.
- **Track titles.** `ui/text.py` `clean_track` (`:146`, GZ-D-015) drops URLs, audio
  extensions, the date/identifier prefix and track numbering, and names nameless tracks
  `Track n`. `GDTape.get_metadata` (`:2023-2027`) strips a leading `xx1977-05-08 d1t01`
  prefix and extensions. Deferred to this build at ui-screens: a title that is only a file
  code (`gd1977-05-08.mp3` shows `gd1977-05-08`) must become `Track n`.
  Sonos gets the raw `track.title` (`sonos.py` `:769`, `:774`), not the cleaned one.
- **Tapes list (S08).** `screens.tape_list` (`:724`) draws `RowView(src, rest)` from
  `text.tape_row` (`:165`), which reads the source only from identifier tokens (`SOURCES`,
  `:11`: sbd, aud, mtx, matrix, fm), else "RECORDING". Rows are drawn by `main_menu`
  (`:586`): three 37 px rows, name in League Gothic 24, value in Inter 11.
- **Playing chips.** `screens.py:195` draws `SBD` when `tape.stream_only()` and `FLAC` when
  `"Flac" in tape.format` (`app.py` `_do_play`). Neither says what is really playing: SBD is
  Dead-only, FLAC is shown on the jack (which plays MP3) and misses `24bit Flac`.
- **Formats.** Jack: `PLAY_LOSSLESS` defaults False (`config.py:75`), so the jack plays
  `Ogg Vorbis`, `VBR MP3`, `MP3` (`BaseTape._playable_formats` `:505-509`). Sonos: `sonos.py`
  `show_urls` (`:275-300`) sends the whole show as FLAC (`Flac`, `24bit Flac`) when every
  file's STREAMINFO is <=48 kHz/<=24-bit, else as MP3 (GZ-D-005).
- **The Sonos bug.** `App.start` starts `ui-player` and `ui-loader` together (`app.py:925`).
  `_player_loop` (`:529-539`) calls `sonos.choose_player` (`sonos.py:1114`) at once, which
  searches `PLAYER_SEARCH_SECONDS = 10.0` (`:22`) and, if the room isn't found, returns the
  jack player and posts `sonos_missing` (S17, `states.py` `on_sonos_missing` `:227`). When the
  network comes up late (Wi-Fi setup from boot, a slow router) the search runs before there
  is a network: the owner saw a "Sonos missing" notice flash before shows loaded, and the box
  then sits on the headphone jack although the room is there. The loader posts `("ip", ip)` at
  `app.py:466` once there is a network.
- Decisions so far end at GZ-D-026 and the wifi-setup AMENDMENTS. Continue the build's own
  D-numbers from there.

## Live archive.org data (scrape API, 2026-12-16): the test table

Use these records as fixtures (no network in tests). `src` is the `source` field, `-` = none.

| identifier | src | stars / reviews | expected kind |
| --- | --- | --- | --- |
| `kg2022-10-10` | `SBD > WAV` | - | SBD |
| `kglw2022-10-10.bootlegger` | - | 3.5 / 2 | UNKNOWN |
| `kglw2022-10-02` | - | 5 / 2, 36 favs, 15463 dl, 24bit Flac | UNKNOWN |
| `kglw2022-10-02.MC59` | `Nevaton MC59/W > Sound Devices MixPre-6 II (32/96) (behind soundboard, center, PAS)` | - | AUD |
| `kglw2022-10-02.R07` | `Roland R07` | 4 / 1 | AUD |
| `kglw2022-10-02.schoeps` | `"Probably Schoeps in a hat down front" - Unknown audience recording > 24/48 WAV by Anonymous` | 4 / 1 | AUD |
| `kglw2022-10-04.aud.flac24` | `Zoom H4n Pro > SanDisk Extreme Plus 32GB SDHC` | avg 0 / 2 (unrated) | AUD |
| `kglw2022-10-05` | `2x IEM (in ear monitor) > A10` | 4.67 / 4 | SBD (board feed) |
| `20240413_20240413_1941` | `FOB > Taped from in front of the soundboard, about 10 feet high` | 5 / 2 | AUD |
| `kglw2015-06-19` | `SBD / CCM4(U) > 744T` | 5 / 2 | MATRIX |
| `kglw2015-09-12.sbd-mk41v.flac1644` | `Schoeps MK41V (LOC, PAS)>KCY>Z-PFA + Soundboard (engineer: Jack)>>Roland R-26>2x24bit/48kHz WAV` | 5 / 1 | MATRIX |
| `kglw2014-10-13.multitrack.flac` | `Multitrack Soundboard (engineered and recorded by Devin Foley) > Devin mix Wav files + Room mic wav files` | - | MATRIX |
| `kglw2016-05-06.ck950sbd.matrix.tds.flac24` | `SDHC> Macbook Air>Audacity>Fission` | - | MATRIX |
| `kglw2024-08-23.dank_202408` | `Neumann km184 + zoom shotgun matrix 24/48` | - | AUD (two mics, no board) |
| `kglw2024-08-28.mtx.flac16` | `Schoeps mk4/mk8 > vms02ib > mp6 & Schoeps mk21 > kc5 > cmc6 > m248 > mp6` | - | AUD (two mics, no board) |
| `kglw2024-08-28` | `DAUD > FOB` | - | AUD |
| `kglw2024-08-23.mysteryjackofficial` | `AUD- Source: Chopped/Modded Nakamichi CM700 microphones>mini XLR>...>Tascam DR40X` | - | AUD |
| `kglw2024-09-01.SBD` | `SBD` | - | SBD |
| `kglw2024-09-01.ToraTapesMX` | `AUD+SBD > WAV` | - | MATRIX |
| `kglw2024-09-01.ToraTapesAUD` | `AUD > WAV` | - | AUD |
| `kglw2024-08-30.bandcampbootlegger` | `SBD` | - | SBD |
| `kglw2024-08-30.YT` | `SBD` | - | WEBCAST |
| `kglw2016-05-23` | `AUD > Schoeps CCM4s > Tinybox > Sony PCM-M10 > WAVE (16/48) > Audacity` | - | AUD |
| `kglw2016-05-23.ccm4.flac16` | `Schoeps CCM4s > Tinybox > Sony PCM-M10 > WAVE (16/48)` | 4 / 4 | AUD |
| `gd1977-05-08.sbd.hicks.4982.sbeok.shnf` (stream_only) | - | - | SBD |

Venue/city samples (venue | coverage) for the venue rules:
`ExploreAsheville​.​com Arena | Asheville, NC` (zero-width spaces),
`Brown's Island - Richmond, VA | Brown's Island - Richmond, VA` (same text in both),
`Great Stage Park, Manchester, TN, USA | Manchester, TN, Bonnaroo 2015`,
`HI-FI Indy, Indianapolis, IN, USA | Indianapolis, Indiana, USA`,
`William Randolph Hearst Greek Theatre | -` with siblings
`The William Randolph Hearst Greek Theatre | Berkeley, CA` and `Greek Theater | Berkeley, CA`.

## Rulings (settled; not memo choices)

1. **One pure module.** New `timemachine/showdata.py`, stdlib only (classic UI, Sonos and the
   gizz UI all import it; no PIL): the source classifier, the score, the venue and title
   cleaners. `Archivary.py`, `sonos.py` and `ui/text.py` call it. Precompiled patterns; a tape's
   kind and score parts are worked out once and cached on the tape (the Dead collection has
   ~17,000 tapes and every one is scored at load).
2. **Source kinds**, in this order of checks (first match wins):
   1. **WEBCAST**: identifier token or source naming a stream rip (`yt`, `youtube`, `webcast`,
      `livestream`, `stream rip`). A rip of the board feed is still a lossy re-encode.
   2. **MATRIX**: a board part (`sbd`, `soundboard`, `board`, `iem`, `desk`, `multitrack`) AND an
      audience part (`aud`, a microphone, `room mic`, a mic brand) in the source, or identifier
      tokens that say so (`mtx`/`matrix` together with `sbd` in a token, as in `ck950sbd.matrix`,
      `sbd-mk41v`). `matrix`/`mtx` with only microphones (two-mic matrix) is AUD.
   3. **SBD**: a board part with no microphone part. A board word that only says where the
      taper stood is not one: `behind/in front of/near/at the (sound)board`, `FOB`, `DFC`, `PAS`.
   4. **AUD**: `aud`, `daud`, `audience`, a taper position (`FOB`, `DFC`, `PAS`, `taped from`),
      or a microphone or a handheld recorder named first in the chain (Schoeps, Neumann, AKG,
      Nevaton, Church Audio/CA-14, Sound Professionals, Zoom, Tascam, Roland R-07, Sony, ...).
   5. **FM**: `fm`, `pre-fm`, `broadcast` (not webcast).
   6. Identifier tokens alone when the source says nothing (`sbd`, `aud`, `mtx`, `fm`).
   7. A Dead `stream_only` item is SBD.
   8. Else **UNKNOWN**.
   The fixture table above is the acceptance test: every row must classify as listed.
3. **The pick, best first.**
   - Tier: SBD = MATRIX (top), then FM, then AUD = UNKNOWN, then WEBCAST. Unplayable tapes
     (`_remove_from_archive`, no playable format) stay last, as today.
   - **Rating** = weighted average, Relisten-style: a tape's own stars count only when
     `avg_rating > 0` (archive.org gives 0 when reviews have no stars);
     `weighted = (n*avg + 2*show_avg) / (n + 2)`, where `show_avg` is the mean of the starred
     tapes of the same date, or 3.5 when none has stars. One 5-star review can't win alone.
   - **A top-tier tape loses to a lower-tier one only when** the other's weighted rating is at
     least 1.0 star higher and it has 3 or more starred reviews.
   - Within a tier: weighted rating, then `log(1+num_favorites)`, then a lossless file the
     output can use (Sonos), then `log(1+downloads)`. `FAVORED_TAPER` (Charlie Miller) keeps
     its points inside the tier. Title fraction and track count stay as a small term when the
     metadata is cached. `download_rate` is dropped (unbounded, favours new uploads).
   - Expected winners (agent tests): 2022-10-10 `kg2022-10-10`; 2022-10-02 `kglw2022-10-02`;
     2024-08-30 not `.YT`; 2024-09-01 `.SBD` or `.ToraTapesMX`; 2016-05-23 `.ccm4.flac16`;
     1977-05-08 a stream-only SBD as today.
   - Deterministic: ties broken by identifier. The same data gives the same order on every box.
4. **What the screen shows.**
   - **Tapes list (S08):** each row's name is the kind (`SOUNDBOARD`, `MATRIX`, `AUDIENCE`,
     `FM`, `WEBCAST`, `RECORDING` for unknown). The value line shows the tape's own stars as 5
     small drawn stars (filled, half, empty; shapes, not font glyphs) and the review count, then
     the rest of the identifier as now. No stars for a tape with no starred review. The best
     tape stays first (it already is: the list is the sorted tapes). New reference PNGs
     `S08b-tape-list-stars` (selected and unselected rows, 0, 3.5 and 5 stars) in the
     `render_screens.py` set; legible at 160x128.
   - **Playing chips:** `SBD` for SBD, `MTX` for MATRIX, none otherwise. `FLAC` only when the
     output is really streaming lossless (Sonos sent FLAC). The jack never shows FLAC.
5. **Formats (owner's call, Dec 16).** The jack keeps lossy MP3/Ogg (`PLAY_LOSSLESS` stays
   False). Sonos keeps GZ-D-005. Only the pick (ruling 3) and the FLAC chip change here.
6. **Fields and the one-time refresh.**
   - Add `venue` and `coverage` to the scrape fields. `GDTape` keeps `source`, `venue`,
     `coverage`, `num_favorites` (short strings; nothing else from the item; no `lineage`).
   - Each `<Collection>_ids` folder gets a marker file naming the field set (e.g.
     `fields-v2`). A folder without it is refreshed once: the collection's ids are downloaded
     into a new sibling folder, which replaces the old one by rename only when the whole
     download succeeded. A failed or partial refresh leaves the old files untouched and is
     tried again on a later boot. Old files without the new fields still load and score
     (kind from identifier tokens, venue as today).
   - The refresh never holds up the boot: the box loads from what it has and refreshes in the
     background (the archive updater's thread or one like it), then swaps the new tapes in
     under `archive_lock` and rebuilds the snapshot, the way a found update does today.
   - Nothing else on the card is deleted or changed (play state, saved show, options).
7. **Venue and city.**
   - The venue line for a date comes from the scrape fields of that date's tapes, never from
     an identifier. Set data (Dead family) still wins where it exists.
   - Clean: remove zero-width and control characters, full URLs (`http`, `www.`), collapse
     spaces, trim punctuation. A name with a domain inside (`ExploreAsheville.com Arena`) keeps
     it once the zero-width spaces are gone.
   - Choose: the most common cleaned venue among the date's tapes (compare case-folded,
     without a leading `The`), ties to the best tape's. Same for the city.
   - Join as `Venue, City`, dropping the city when the venue already contains it, and dropping
     a trailing `USA`/`U.S.A.`. Empty when nothing is known ("Venue unknown" as today).
8. **Track titles.** Extend `clean_track` (moved into `showdata`, `ui/text.py` keeps a thin
   wrapper) for what real titles hold:
   - a title that is only a file code or the identifier (`gd1977-05-08`, `kglw2022-10-02d1t03`)
     becomes `Track n`;
   - taper or source notes in brackets or after a dash (`(sbd)`, `[aud]`, `- AUD`,
     `(taper: name)`), durations (`4:32`, `[04:32]`), disc/track codes, and trailing websites;
   - keep real parentheses that are part of a name (`(Part II)`, `(reprise)`) and segue marks
     (`>`, `->`).
   - The build fetches real titles once on the Mac (archive.org metadata of about 40 King
     Gizzard tapes across 2012-2025 and 10 Grateful Dead tapes, any mix of kinds), keeps ONLY
     the file titles in `test/fixtures/best_tape/titles.json` (small), and tests the cleaner
     on all of them.
   - Sonos gets the same cleaned titles in its queue (`sonos.py` DIDL title).
9. **The Sonos fix.**
   - With a saved room, `ui-player` waits for the loader's network (the `("ip", ...)` moment)
     before it searches. With no saved room it builds the jack player at once, as today.
   - Then it searches up to 3 times, about 10 s each, before falling back. S17 "Sonos
     missing" shows only after the last try fails. No notice while it is still looking.
   - A Play pressed before the player is ready waits in the work queue as today (no error,
     no S18).
   - Setup started from the menu is unchanged (the player already exists).
10. **Classic UI** gets the new pick and the venue rules through `Archivary.py` and nothing
    else. No classic screen changes.
11. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file
    change is made once with Edit or Write and reported; any other denial is final: stop and
    report). Never try a denied step a third way. Note each one under `## Mason friction`.

No other behaviour changes.

## Owner setup before the build

None on the box. On the Mac: nothing by hand on git (`start.sh` returns to `main`). Quit
Docker and other heavy apps before validation. The Mac needs internet once, for ruling 8's
title sample.

## Work (paths the build may touch)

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

Limits on the shared files:
- `Archivary.py`: the score, the kept fields, the scrape fields, the refresh, venue. Not the
  Phish.in, local or Plex archives.
- `ui/`: the Tapes rows, the chips, the venue/title wrappers, the player wait in `app.py`.
- `sonos.py`: the DIDL title and nothing else (the search retries live in `ui/app.py`).

## Validation

- **Close limit.** The whole suite ran over 190 s at wifi-setup (3046 tests) and grows here, so
  the spec carries `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none. Every human check runs on the build branch.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if `test/test_best_tape.py` ran and nothing failed (planted pass). No network, fake
  clock. Cover at least:
  - every row of the fixture table classifies as listed;
  - the expected winners of ruling 3, the 1.0-star/3-review override both ways, ties by
    identifier, unrated (`avg_rating` 0) counts as no stars;
  - scoring 20,000 synthetic tapes takes under 2 s on the Mac;
  - the refresh: a folder without the marker is refreshed into a new folder and swapped only
    on full success; a failed download leaves the old files byte-identical; old files without
    the new fields still load; boot (load) does not wait for the refresh;
  - venue rules on every sample above; never an identifier as a venue;
  - title cleaner over the whole `titles.json`: no output holds a URL, an audio extension, a
    bare file code or is empty; a pinned list of at least 20 before/after pairs;
  - Tapes rows: kind names, stars at 0, 3.5, 5 and none render at 160x128 (reference PNGs);
    chips: SBD/MTX by kind, FLAC only when Sonos streams lossless, never on the jack;
  - Sonos: with a saved room, `choose_player` is not called before the network is up; 3 tries
    before S17; no S17 when the room appears on try 2; a Play queued meanwhile plays after;
  - Sonos queue titles are the cleaned titles.
- **Owner-run (human) checks** on unit 1 (Wi-Fi "This One", Sonos room "Office"), on the build
  branch. Deploy (no installer re-run needed: no service change):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/best-tape && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/best-tape";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  Use Menu > Restart, never pull the power. Record each check in the build session
  (`record best-tape Hn pass|fail`) or from a Terminal tab.

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- |
  | H1 | yes (log) | yes | no | no |
  | H2 | no | yes | no | no |
  | H3 | no | yes | no | no |
  | H4 | no | yes | no | yes (Sonos app) |
  | H5 | yes | yes | yes | yes (iPhone) |

  - **H1 (refresh, once):** after deploy the box reaches the Dial as fast as before (not held
    by the refresh). Within a few minutes the log
    (`journalctl -u timemachine -b | grep -i refresh`) says the refresh finished. Menu >
    Restart: no refresh the second time.
  - **H2 (the pick):** play 10/10/2022: the Tapes list's first row is SOUNDBOARD and it is the
    one playing. Play 8/30/2024: the playing tape is not WEBCAST. Play 10/2/2022: the first
    row has 5 stars. The owner's ear: does the first tape sound like the best on 3 dates of
    his choice?
  - **H3 (what the screen says):** turn the Dial over 10 Gizz dates the box has never played:
    each shows a venue and city, never a tape name. Play 8/30/2024 (Asheville): no odd
    characters. Track titles show no file names, websites or taper notes.
  - **H4 (Sonos titles):** on Sonos "Office", the Sonos app's queue shows the same clean titles.
  - **H5 (Sonos after Wi-Fi comes back, the Dec 16 bug):**
    `sudo nmcli connection modify "This One" wifi-sec.psk wrongpass1`, Menu > Restart, wait
    for the Setup screen, fix it from the phone as in wifi-setup H4/H5. After "Connected": no
    "Sonos missing" notice, and a played show comes out of "Office", not the jack.
  - A check recorded fail is either waived (`waive best-tape Hn <reason>`) or fixed and
    re-recorded before the merge. Merge (merge commit) only when Close's last line says
    `pr: <url> ready`. Then `git push origin origin/main:stable`, and set `UPDATE_BRANCH` back
    to `stable`, `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. The classifier's rules as a short table, and any fixture row that needed a special case.
2. The score as a formula, with the expected winners and the scores behind them.
3. How the refresh works (marker, folders, swap, retry) and what happens on a failed download.
4. Twenty before/after title pairs from `titles.json`, and the rules that made them.
5. What the Tapes rows and chips look like (reference PNG names).
6. The Sonos wait and retries: timeline from boot to "Office" or S17.
7. Pi commands to deploy, to return to `stable`, and what to watch in the log for H1.
