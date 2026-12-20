# Discovery notes: artists (index)

Area reports, verbatim: `discovery-notes-archive.md`, `discovery-notes-ui-list.md`,
`discovery-notes-ui-dial.md`, `discovery-notes-archive-org.md`.

## Brief claims checked

Merged from the area reports; everything not listed here holds.

1. **Differs, and a requirement rests on it (ruling 1, JerryGarciaBand).** The counts are right (41 / 46) but not what they mean. With performer "Jerry Garcia Band" and years 1975-1995 only 4 recordings on 3 dates are kept; 42 of the 46 are tribute bands from 2019 on. Under the brief's own rule (fewer than 10 kept: left out) JGB would drop off the list. See "Live check" for where the real shows are.
2. **Differs.** `BaseArchive.__init__` makes no `<C>_ids` folder; `store_metadata` (`Archivary.py:227`) makes it, even for zero items.
3. **Differs.** `_get_chunk`, `_get_tapes_year` and `get_tapes` have no callers (dead code). All live archive.org id downloads end in `IATapeDownloader.get_all_tapes` (`:912`). The brief still requires `_get_chunk` to honour `find`.
4. **Differs.** Year bars: today a bar of h is h+1 rows (inclusive rectangle), the max is 19 (20 rows), and there is always a 1 px gap. S15 also shows the years footer, so 9 references change, not only S04.
5. **Differs.** S03 Collecting appears only after the first archive.org collection has finished; until then the screen is Loading. Its label can be one band off when Phish is among the chosen bands.
6. **Differs.** Three collection ids are not the CamelCase of the name: `Ratdog`, `Drive-ByTruckers`, `GalacticFunk`.
7. Line numbers off by one: `current_band` `menus.py:79`, `_do_artist` `app.py:776`, `default_archive` `app.py:1179`, `GDArchive` `Archivary.py:1869`; `_get_chunk` def `:1046`, its query `:1059`.
8. Not checkable from the repo: what is on unit 1's card; Vesper's reference sheet (not in the repo).

## Live check (orchestrator, raw scrape API, 2026-12-19 23:45 to 23:47 EST)

These figures replace the web-summary figures in `discovery-notes-archive-org.md` where the two differ.

| Entry | Query | Total | Kept in years | Dates | Playable |
|---|---|---|---|---|---|
| ABB | brief | 214 (3 undated) | 110 (1969-2014), all creator ABB | 96, 1973-12-31 to 2014-10-25 | all FLAC/SHN |
| JGB | brief | 46 | 4 (1975-1995) | 3 | yes |
| Osees | brief | 27 (5 undated) | 22 (1997-2026) | 21, 2009-01-15 to 2026-08-28 | 14 FLAC/SHN, 6 Ogg, 2 MP3 only |
| Gov't Mule | "Gov't Mule", "Govt Mule", "Government Mule" | 452 (2 undated) | 450 (1994-2026) | 351, 1994-08-07 to 2026-12-12 | 447 FLAC/SHN, 1 Ogg, 3 MP3 only |

- Osees, kept but not Osees shows: `ShockWavesandShrunkenHeads_20`, `EXD-20-06-28` (various artists); `Peanut_Butter_Oven_EP-476`, `OCS_34_Songs_About_Death_and_Dying_Vol_3_Get_Stoved-2252` (records); `daytrotter-thee-oh-sees` (a session).
- Gov't Mule has no band collection. The 14 others do; their ids, counts and years are in `discovery-notes-archive-org.md`.
- `collection` was a list on every item in these performer queries.

**Where the Jerry Garcia Band shows are.** The uploader files them under creator "Jerry Garcia", not "Jerry Garcia Band", with a mark in the identifier (`jg78-10-10.104920.jgb.sonyECM99...`). All `mediatype:audio`.
- creator "Jerry Garcia" (which also matches "Jerry Garcia Band"), 1975-1995: 1,448 recordings on 758 dates. No band collection `JerryGarcia` exists.
- Of these, 1,126 on 589 dates are marked JGB (a `jgb` token in the identifier, or the band in the title or creator). 1,124 are FLAC/SHN, 2 Ogg.
- The other 322 are his other line-ups: `jgjk` (with John Kahn) 78, `lom` (Legion of Mary) 76, `recon` (Reconstruction) 35, `jgdg` (with David Grisman) 32, plus interviews, guest spots and unmarked audience tapes.
- Server side, `creator:("Jerry Garcia" OR "Jerry Garcia Band") AND identifier:*jgb* AND mediatype:(etree OR audio)` keeps 1,123 in 1975-1995, so the filter can be in the query or applied to the items.
- A plain `find` entry (performer, media) cannot express that filter; it would need one more optional key, or taking all 1,448.
- `set_breaks.csv` has 1,468 lines naming `Jerry Garcia Band` (with spaces); the id `JerryGarciaBand` will not match them.

## Effects to state, not faults

- Recordings in two artists' folders give one date two bands under ALL BANDS.
- A first download that fails (archive.org unreachable) ends the program after about 75 s of retries and systemd restarts it, until the network is back. Today's behaviour; finished lists stay on the card. ALL BANDS now does about 18 downloads in a row on first use.
- A list cut off mid-download is loaded as it is at the next start, then completed by `ui-refresh`.
- `ui.json` band overrides are dropped for bands not chosen (`settings.py:139`), so the Artist list shows them only for chosen bands. Today's behaviour.
- `KarlDensonsTinyUniverse` and `PigeonsPlayingPingPong` names may be cut in the 110 px Artist row; not measured.
