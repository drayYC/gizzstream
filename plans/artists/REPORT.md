# REPORT: artists (Standard)

## Built
- One shipped list, `timemachine/metadata/artists.json` (26 artists), feeds the Artist menu, ALL BANDS, names, years and the 1960 start year.
- Search by performer name for Allman Brothers Band, Jerry Garcia Band, Osees and Gov't Mule. Only wanted recordings are stored, tagged with the artist's id.
- Dial year bars: 45% color, 15 px at most, 1 px for a year without shows; the chosen year is amber with a triangle (GZ-D-044).
- `tools/artists.py` (`list`, `check <id>`) writes nothing. Docs say how to add an artist.
- Final run 20261220T140441Z-run-d985ec: V1 PASS (5313 tests, none failed or skipped, no network), V2 PASS (only the nine pictures changed). H1 to H4, the checks on unit 1, are recorded on the pull request.

## Decisions made
- D-638 to D-640 and the planning choices: `AMENDMENTS.md` 1 to 20, in the approved spec.
- Gov't Mule skips four recordings (21): one titled Warren Haynes (2019-12-27), three Trey Anastasio (2025-04-04). Judged by title only; Warren Haynes is the least certain.
- `performer_entry` and `usable_date` are public in the reader (22), because the download code and the tool use them.
- The tool prints `archive.org did not answer (ValueError)` for an unreadable answer and `(endless paging)` past 500 pages (23); both exit 1.
- "Nothing above row 105 changes" is tested against the old pictures with the suite's own comparison (24), as fonts differ by a few levels. Two stored crops in `test/fixtures/artists_footer/` replace a git call; that fix was first rejected, then made after the test review.
- A test clock is frozen and every request a test did not fake now fails, so the suite depends on neither the date nor the network.
- An artist whose stored recordings are all filtered out gets no top-up (25), as before this build.

## Open findings
- A performer artist's list refresh is refused at each start while a stored period holds only filtered recordings; the old list still loads. An artist with nothing left to load gets no new recordings. Cure for both: move its `<id>_ids` folder away.
- A box set to a `Local_` or `Plex_` name still loads it, but the Artist menu has no row for it.
- An id typed in the options file with other capitals than the list's is searched as a plain collection, not by performer.
- The first validation run failed: one new test asked archive.org for a made-up collection. Earlier full runs in this build sent that request too. Fixed; the final run made no network attempt.

## Brief's list
1. The 26, in menu order: Grateful Dead, King Gizzard, Phish, Billy Strings, Widespread Panic, Dead & Company, Joe Russo's Almost Dead, Dark Star Orchestra (names and years as before), then the 18 in 1b. No existing test changed because of the list. Changed for the new bars: five tests and a helper in `test_fix_pack.py`, three tests in `test_ui_screens.py`.
1b. Kept count and the list's years. None left out; narrowed: the four performer artists.
   - Performer: `AllmanBrothersBand` 110, 1969-2014; `JerryGarciaBand` 1123, 1975-1995 (needs `jgb` in the identifier, your choice 1a); `Osees` 18, 1997-now (four skipped, 4a); `GovtMule` 446, 1994-now (four skipped).
   - Collection: `RailroadEarth` 2236, 2001-now; `GreenskyBluegrass` 1487, 2005-now; `TedeschiTrucksBand` 1362, 2010-now; `Ratdog` 1322, 1995-2018; `Drive-ByTruckers` 1195, 1998-now; `Ween` 1164, 1989-2024; `LittleFeat` 1126, 1970-now; `DerekTrucksBand` 1063, 1991-2009; `PerpetualGroove` 920, 2002-now; `KarlDensonsTinyUniverse` 767, 1998-now; `Lettuce` 756, 1998-now; `MyMorningJacket` 620, 1999-now; `GalacticFunk` 499, 1994-now; `PigeonsPlayingPingPong` 466, 2008-now.
2. Live run 2026-12-20, 08:04:39 to 08:05:37 (`live-check.txt`). The box adds ` AND date:[...]`, and for a top-up ` AND addeddate:[...]`.
   - `creator:("Allman Brothers Band" OR "The Allman Brothers Band") AND mediatype:(etree OR audio)`: 110 of 214, 1973-2014
   - `creator:("Jerry Garcia" OR "Jerry Garcia Band") AND mediatype:(etree OR audio)`: 1123 of 1722, 1975-1995
   - `creator:("Osees" OR "Oh Sees" OR "Thee Oh Sees" OR "OCS") AND mediatype:(etree OR audio)`: 18 of 27, 2009-2026
   - `creator:("Gov't Mule" OR "Govt Mule" OR "Government Mule") AND mediatype:(etree OR audio)`: 450 of 452, 1994-2026; 446 after the skip
   - The others use `collection:<id>` and keep all; their first and last years are those in 1b, with "now" being 2026.
3. Osees, 27 items (date, identifier, title).
   - Kept: 2009-04-05 `Live__Yerba_Buena_Center_for_the_Arts-2466` Live @ Yerba Buena Center for the Arts; 2009-04-08 `Live_at_The_Bell_House_442009-2511` Live at The Bell House 4/4/2009; 2009-10-08 `TheeOhSees2009-10-08.acidjack` Live at the Mercury Lounge; 2009-12-08 `daytrotter-thee-oh-sees` Daytrotter Session; 2010-09-10 `Thee_Oh_Sees_Live_at_KEXP_9102010-8425` Live at KEXP; 2013-02-16 `Osees_2013-02-16` Westgate Entertainment Centre, Melbourne
   - Kept: 2013-08-24 `Osees_2013-08-24` Historic State Park, Los Angeles; 2022-07-06 `Osees_2022-07-06` Manufaktur, Schorndorf; 2022-07-09 `Osees_2022-07-09` Paradiso, Amsterdam; 2022-09-09 `Osees_2022-09-09` Roseland Theater, Portland; 2023-09-22 `Osees2023-09-22` Live at Warsaw; 2024-10-16 `osees2024-10-16.ca11o.flac16` Colorado Springs
   - Kept: 2025-03-07 `CLF052A16` and `CLF052A24` Croxton Park Hotel, Melbourne (16 and 24 bit); 2025-05-18 `OseesParadiso25` Live at Paradiso Amsterdam '25; 2025-10-22 `Osees_Indy_2025-10-22` Live in Indianapolis '25; 2025-10-26 `Osees2025-10-26` Live at Warsaw; 2026-08-28 `Osees2026-08-28` Live in SF 2026
   - In `skip`: 2009-01-15 `Peanut_Butter_Oven_EP-476` Peanut Butter Oven EP; 2009-03-29 `OCS_34_Songs_About_Death_and_Dying_Vol_3_Get_Stoved-2252` OCS 3+4; 2013-11-23 `ShockWavesandShrunkenHeads_20` Shock Waves and Shrunken Heads episode 20; 2020-06-28 `EXD-20-06-28` EXD-20-06-28
   - No usable date: `78_mattinata_johannes-wahl-ocs-2419-1-leoncavallo_gbia7014602b` MATTINATA; `osees-bootleg-record-archive-2024-03-25_v2` Osees Bootleg Record Archive; `osees2026-10-11-ogden-discocape-4ch` The Osees 10-11-2026 Ogden Theater; `thebodymechanic` The Body Mechanic; `thee-hounds` thee hounds of foggy notion
4. `artists.kept` returns copies of the wanted recordings with the id added to `collection` if it is missing. `find` is honoured by the first download, later pages, the top-up, the id refresh, `_get_chunk` and `_get_tapes_year`; loading filters and tags again without changing the files.
5. S04a, S04b, S04b2, S04c, S04d, S04f, S04g, S04h and S15.
6. On the Pi. Deploy: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/artists && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/artists";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
   - Back to `stable`: pick a band `stable` knows in Menu > ARTIST first, then run the same line with `origin/stable` and `"stable"` in place of `origin/build/artists` and `"build/artists"`.
   - Add an artist: add an entry to `artists.json`, run `python tools/artists.py check <id>` on the Mac, fix wrong matches with `skip`, release (`docs/AddingArchives.md`). A box on ALL BANDS gets it after ALL BANDS is picked again.
