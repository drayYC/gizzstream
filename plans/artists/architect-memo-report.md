Four behaviour-level choices remain open, so I wrote only `/Users/drayensor/dev/gizzstream/plans/artists/MEMO.md` (26 lines) and stopped: no spec, PLAN, AMENDMENTS or validation plan. Nothing was denied and no servers were started. My scratch folder is removed. I ran read-only, generic archive.org queries on 2026-12-19.

**Choices (recommended option in brackets)**
1. JGB source [a: performer "Jerry Garcia" + "Jerry Garcia Band", with a new optional `find` key `"identifier": "jgb"`]. Re-queried: 1,123 recordings, 589 dates. Creator alone gives 1,448 on 758; as ruled gives 4. None of the 1,123 is in the `GratefulDead` collection.
2. Last year of a band still playing [a: `null` = still playing]. A fixed 2026 would drop 2027 shows for Osees and Gov't Mule from January 1.
3. JGB set breaks [a: match the csv's "Jerry Garcia Band"]. The csv covers 580 of the 589 dates. It falls outside the brief's `Archivary.py` limits. `Ratdog` matches its csv rows already.
4. Osees `skip` [a: `ShockWavesandShrunkenHeads_20`, `EXD-20-06-28`, `Peanut_Butter_Oven_EP-476`, `OCS_34_Songs_About_Death_and_Dying_Vol_3_Get_Stoved-2252`; keep the Daytrotter session; 18 stay].

**Not choices: how I would settle them in the spec**
- **Year bars, heights:** heights are drawn rows. Tallest is 15 (y 110-124), a year with shows at least 1, the chosen year at least 3 (also with no shows). A year without shows stays `OFF`, 1 row. Scale to the counts inside the drawn range. Triangle rows 105-107, widths 7/5/3.
- **Year bars, gaps:** one rule per footer. Gap if every bar stays 3 px or wider with it (up to 37 years in today's formula), else none.
- **Chosen year outside the drawn range:** stretch the range to include it, since ruling 10 wants it always marked. `theme.BANDS` ends at 2026 for seven of the eight bands, so this bites in January.
- **Vesper's sheet** is not in the repo. The memo states my reading of the heights, empty years and gap rule so the owner can object; the stretch rule is not in the memo.
- **Gov't Mule:** performer, id `GovtMule`, spellings "Gov't Mule", "Govt Mule", "Government Mule": 450 kept, 1994-2026.
- **ALL BANDS after the list grows:** `COLLECTIONS` holds explicit names, so the box shows "8 bands" until ALL BANDS is picked again. Ruling 2 forbids changing the options file. Stated in the memo as a fact.
- **Network failure in the long first download:** as today (exit, systemd restart, finished lists kept). Also a memo fact.
- **Where `find` lands:** query, tag and `years`/`skip` filter go in the `get_all_tapes` path, so first download, top-up and refresh all get them. Paging must count and date from the raw page, not the filtered one. Force `collection` to a list. The top-up passes no date range, so `years` must be applied there. `_get_chunk` is dead code but the brief requires it to honour `find`.
- **List reader:** outside `ui/`, standard library only, so both `Archivary` and `app.py` can import it. `theme`/`menus` get the data from `app.py` (import-bound test). `test_ui_engine.py:338` and `:375-423` expect no built-in years for Osees and LittleFeat, so `theme` must not read the file by itself.

**Split:** not offered. Performer search needs the list, and the owner agreed the build as one unit. The year bars are the only separable part; they share the S04 references and H1, so a split would cost a second gate and box visit for little. PLAN can still make them their own step.

**Risks**
- Close limit: expected to exceed, so the spec needs the brief's `Close limit:` line.
- The year bars change 9 references (eight S04 plus S15) and break footer pixel tests in `test_ui_screens.py` (about :964, :1620, :2192) and perhaps `test_fix_pack.py:1302`. Regenerating needs Pillow with raqm on the Mac.
- H4 memory: the picks plus JGB add about 16,500 tapes, so at 5-6 KB each about 80-100 MB. My estimate is under the 400 MB limit; not measured.
- If the owner picks 1c, H2 and the JGB tests change, and choice 3 drops out.
- Live counts drift daily, so checks must use fixtures, not live numbers.
