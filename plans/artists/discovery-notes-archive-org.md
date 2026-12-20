DISCOVERY REPORT, area archive-org, build `artists`
Lookups made 2026-12-19 (session date; the tools give no clock time). All through WebFetch on archive.org, no sign-in, nothing personal sent. Dates up to 2026-12-12 exist in the data, so "last year" below is 2026 for any live band.

## Brief claims checked
- Allman Brothers Band 94 etree / 214 etree-or-audio: HOLDS. Creator query returned total 214, 94 etree and 120 audio.
- Jerry Garcia Band 41 / 46: HOLDS. Total 46, 5 audio and 41 etree.
- Osees 0 / 27: HOLDS. Total 27, all audio, none etree. This is the brief's query (creator "Osees" OR "Oh Sees" OR "Thee Oh Sees" OR "OCS", mediatype etree OR audio).
- BUT the counts include a lot of wrong matches. See item 2 and the risks.

## 1. The 15 owner picks
Collections were found with `collection:etree AND mediatype:collection AND title:...` and each identifier was re-queried with `collection:<Id>`. First and last year come from date asc and date desc sorts, and the collection field in the results confirmed the match.

| Pick | etree collection id | item count (live scrape total) | first-last year |
|---|---|---|---|
| Railroad Earth | RailroadEarth | 2236 | 2001-2026 |
| Greensky Bluegrass | GreenskyBluegrass | 1487 | 2005-2026 |
| Tedeschi Trucks Band | TedeschiTrucksBand | 1362 | 2010-2026 |
| RatDog | Ratdog (lowercase d; title "Ratdog") | 1322 | 1995-2018 |
| Drive-By Truckers | Drive-ByTruckers (hyphen) | 1195 (collection page says 1194) | 1998-2026 |
| Ween | Ween | 1164 | 1989-2024 |
| Little Feat | LittleFeat | 1126 | 1970-2026 |
| Derek Trucks Band | DerekTrucksBand | 1063 | 1991-2009 |
| Gov't Mule | NONE (see below) | 417 audio, 0 etree | 1994-2026 |
| Perpetual Groove | PerpetualGroove | 920 | 2002-2026 |
| Karl Denson's Tiny Universe | KarlDensonsTinyUniverse | 767 | 1998-2026 |
| Lettuce | Lettuce | 756 | 1998-2026 |
| My Morning Jacket | MyMorningJacket | 620 | 1999-2026 |
| Galactic | GalacticFunk (title "Galactic"; not `Galactic`) | 499 | 1994-2026 |
| Pigeons Playing Ping Pong | PigeonsPlayingPingPong | 466 | 2008-2026 |

- Every collection id above is a real etree collection. Each collection's items list the id first in their `collection` field.
- Other etree collections that look similar and are not the band:
  - Ween: LilWeen (18), GeneWeenBand (58), DeanWeenGroup (42), TheArgusATributeToWeen (1).
  - Galactic: GalacticCowboyOrchestra (6), GalacticNuclei (0), ChadGalactic (2).
- Gov't Mule has no etree collection. Title searches for "Mule", "Govt" and `identifier:*Mule*` found only unrelated collections (GrassFedMule, McMule, WrinkleNeckMules, BigbellyMule).
  - Counts for `creator:"Gov't Mule" AND mediatype:(etree OR audio)`: 417. With mediatype etree alone: 0. With no mediatype filter: 420 (3 are other media, for example identifier `govt-mule`, an image).
  - Items are in `taperssection` or other audio collections, so the performer entry would need `media: ["audio"]` or `["etree","audio"]`.
  - Creator spellings in use: "Gov't Mule" (main), "Gov't MuLe", "Gov't. Mule". Other spellings "Govt Mule" (about 35 more items) and "Government Mule" (2) are not matched by the apostrophe form. The union of those three phrases gave 452 items.
  - Dates run 1994-08-07 (gm1994-08-07.flac16) to 2026-12-12.
  - Gov't Mule is far above the 10-recording floor.
- No pick is under 10 recordings. The smallest is Pigeons Playing Ping Pong with 466.
- Id notes: the brief says the collection `id` becomes the folder. The ids above need exact case and punctuation (Ratdog, Drive-ByTruckers, GalacticFunk). They are not the CamelCase of the band name.
- Year-edge notes:
  - Ween's first item is ween1989-00-00.fm.sbd.flac16, with date 1989-01-01.
  - Little Feat's first is lf1970-08-00..., date 1970-01-01.
  - Ween and Little Feat have placeholder January 1 dates for dates with an unknown day or month.

## 2. Allman Brothers Band, Jerry Garcia Band, Osees
There is no usable band collection for any of the three. Titles containing Allman, Garcia, Osees or Oh Sees in etree returned only tribute or fan collections: TributeACelebrationOfTheAllmanBrothersBand (85), IdlewildBand (8), MountainJam-... (9), RosebudJGB (40), GarciaBirthdayBand (230), and others. No `AllmanBrothersBand`, `JerryGarciaBand` or `Osees` collection exists in etree.

**Allman Brothers Band.** Query: creator ("Allman Brothers Band" OR "The Allman Brothers Band") AND mediatype etree OR audio. Total 214.
- Genuine creator spellings: "Allman Brothers Band" (about 81), "The Allman Brothers Band" (about 29), "Allman Brothers band" (1). That is about 111 real items.
- Noise matched by the phrase:
  - "Tribute: A Celebration of The Allman Brothers Band" (86), plus variants "Tribute - A Celebration Of ..." (4) and an upper-case form (1)
  - "Idlewild: A Celebration Of The Allman Brothers Band" (8)
  - "Dreams - A Celebration of the Music of the Allman Brothers Band" (1, ElizabethReed, 2019)
  - 3 multi-artist compilation items, all undated: the Pearl Jam collection, Rock_Pops_Hi-Res_CD_Sampler and LocalHoney (2025-11-08)
- All tributes are dated 2019 to 2026, so the brief's years filter 1969-2014 removes them.
- Real items run from abb1973-12-31 on. The first sort positions were 1973, 1979, 1981, 1989. Dates were not seen before 1973 (page limit: only the first page was inspected).
- Date oddities: `StormyMonday` (creator "The Allman Brothers Band") has no date, so the date rule drops it. `ABB1997-08-17DralleMaster` has date 1994-08-17 (identifier and date disagree).

**Jerry Garcia Band.** Query: creator ("Jerry Garcia Band") AND mediatype etree OR audio. Total 46. Only about 4 are the real band:
- jgb1975-12-19d1t04 (1975-12-19, "Jerry Garcia Band")
- jerry-garcia-band-capitol-theatre-nj-1978-wnew (1978-03-17, "Jerry Garcia Band / WNEW")
- jgb1992-10-31_202604 and jgb1992-10-31d2t08 (1992-10-31)
- The other 42 are noise: "Rosebud (Jerry Garcia Band Tribute)" 2019-2025 (about 40), "Spud Boy Allstars - A Tribute to the Jerry Garcia Band" (2022), and "Jerry Garcia Band Cover Band" (jerry-2021-05-14).
- The years filter 1975-1995 removes all tributes and leaves about 4 items.
- Most real JGB recordings are filed under a different creator. A side query (title "Jerry Garcia Band" OR identifier `jgb*`, mediatype etree or audio, 1975-1995) found 11 items:
  - creator "Jerry Garcia" (5)
  - "Jerry Garcia Band" (2)
  - "Jerry Garcia Band / WNEW" (1)
  - no creator (3)
  - examples: jgb1975-12-31.mtx.chappell.sb33.flac16, Jerry-Garcia-Band-Hartwick-College-1977-12-03, jgb1990-11-24.pete, jgb1993-11-01, 05-19phx.az.sony.strizak.24.48.flac
  - none of these is in the GratefulDead collection
- Creator "Jerry Garcia" without the Band (excluding "Jerry Garcia Band") gives 1676 items, mostly the 1960s-1970s. It also includes collaborations such as "Merl Saunders & Jerry Garcia". It cannot be used for JGB.

**Osees.** The brief's query returned 27, all audio. Spellings seen: "Osees", "Thee Oh Sees", "Thee Oh sees" and "osees" (lowercase).
- Dates and ids of the 27 (all mediatype audio). The 23 shown with a date have dates inside 1997-2026:
  - Peanut_Butter_Oven_EP-476, 2009-01-15 (EP, not a show)
  - OCS_34_Songs_About_Death_and_Dying_Vol_3_Get_Stoved-2252, 2009-03-29 (album)
  - Live__Yerba_Buena_Center_for_the_Arts-2466, 2009-04-05
  - Live_at_The_Bell_House_442009-2511, 2009-04-08
  - TheeOhSees2009-10-08.acidjack, 2009-10-08
  - daytrotter-thee-oh-sees, 2009-12-08
  - Thee_Oh_Sees_Live_at_KEXP_9102010-8425, 2010-09-10
  - Osees_2013-02-16 and Osees_2013-08-24
  - ShockWavesandShrunkenHeads_20, 2013-11-23 (various-artists compilation, includes Thee Oh Sees)
  - EXD-20-06-28, 2020-06-28 (radio-archive compilation, lists "Oh Sees")
  - Osees_2022-07-06, Osees_2022-07-09, Osees_2022-09-09
  - Osees2023-09-22
  - osees2024-10-16.ca11o.flac16
  - CLF052A16 and CLF052A24, 2025-03-07
  - OseesParadiso25, 2025-05-18
  - Osees_Indy_2025-10-22, Osees2025-10-26
  - Osees2026-08-28
- Four have no date, so the rule "usable date" drops them:
  - 78_mattinata_johannes-wahl-ocs-2419-1-leoncavallo_gbia7014602b (classical, creator "JOHANNES WAHL, OCS 2419-1, Leoncavallo"; wrong match from the "OCS" term)
  - thebodymechanic (creator "Ryan Borck, PT, DPT, OCS, cert. MDT"; wrong match)
  - osees-bootleg-record-archive-2024-03-25_v2 (creator "Osees"; possibly a real item)
  - osees2026-10-11-ogden-discocape-4ch (creator "Osees"; a real show, lost for lack of a date)
  - thee-hounds (creator "osees", no date)
- With `date:[1997-01-01 TO 2026-12-31]` added, the scrape returned 22 items. That is the 27 minus 5 undated, and it works as a range filter in the scrape endpoint.
- Of the 22, about 5 are not shows: Peanut_Butter_Oven_EP, OCS_34_Songs..., ShockWavesandShrunkenHeads_20, EXD-20-06-28, daytrotter-thee-oh-sees (session). Likely about 15 to 17 live items.

## 3. Query semantics
- `creator:("A" OR "B")` is a phrase match inside the creator text. Longer creator strings containing the phrase also match:
  - JGB: "Rosebud (Jerry Garcia Band Tribute)", "Jerry Garcia Band Cover Band", "Spud Boy Allstars - A Tribute to the Jerry Garcia Band"
  - Allman: the Tribute, Idlewild and Dreams creators
  - Ween: "Gene Ween Band" (about 36 seen), plus "gene ween" and ["Ween","Elektra"]
  - Galactic: also pulls in "Galactic Netcasts" (~120), "Galactic Activation Radio" (~41), "Galactic Hole" (13), "Galactic Cowboy Orchestra", "Galactic Cowboys", "Chad Galactic", "Sounds Galactic", "Union Galactic", and others. These are fuzzy counts from a truncated read, so treat them as approximate: roughly one third of the items seen were not "Galactic".
  - Lettuce: "beep beep lettuce" (about 175 seen), "Lettuce Prey", "Hot Lettuce!", "Lettuce Leslie", "lettuce field children". Same truncated read.
  - OCS: pulls in unrelated "OCS" credits (classical item, physiotherapy item). Osees is not otherwise contaminated beyond the compilations above.
  - Exact totals for Ween, Galactic and Lettuce creator queries: NOT CHECKED (count=100 queries returned unreliable "1").
- Case does not matter: "Gov't MuLe", "Thee Oh sees", "osees" and "Allman Brothers band" all matched.
- Punctuation inside a creator name:
  - "Gov't. Mule" matched `"Gov't Mule"`, so the trailing period is ignored.
  - "Govt Mule" and "Government Mule" do not match the apostrophe form (they added 35 and 2 items when queried as extra phrases).
  - So the apostrophe form and "Govt Mule" are different phrases and both are needed if both are wanted.
- `mediatype:(etree OR audio)` works in the scrape endpoint; results returned both mediatypes (ABB 94 etree and 120 audio). `mediatype:etree` alone also works.
- Array creators exist. For example ["Ween","Elektra"] and ones with several artists (`creator` returns a list). Matching a phrase inside any element is expected; the tool must cope with a list in the creator field if it reads that field.
- URL encoding: queries were sent encoded (%28 %29 %22 %3A %5B %5D %20). The query parentheses, quotes and the date range worked.

## 4. Date quality
- Undated items sort last in `date asc` (seen with ABB and Osees: `(no date)` or `none` at the end). The scrape field is simply missing or a literal "none" in some summaries; treat as no usable date.
- The `date` field is ISO with `T00:00:00Z` for most, plain `YYYY-MM-DD` for others. Both occur in the same collection (for example Derek Trucks 2009-12-13 without time, Galactic 2026-10-16 without time). Parse by the first 10 characters.
- Placeholder dates:
  - ween1989-00-00.fm.sbd.flac16 has date 1989-01-01
  - ween-gws-brownness has 1990-01-01
  - lf1970-08-00.sbd.unknown... has 1970-01-01
  - lf1973-01-01.flacf has 1973-01-01
  - jg70-09-xx.141852..., jg70-xx-xx... (creator "Jerry Garcia") have 1970-01-01
- Date and identifier disagreement: ABB1997-08-17DralleMaster has date 1994-08-17.
- Items with no date: StormyMonday, the Pearl Jam compilation item, Rock_Pops_Hi-Res_CD_Sampler (ABB query); four Osees items above.
- Years outside the brief's ranges (so the filter would drop them):
  - ABB: all items 2019-2026 are tributes. Real ABB items outside 1969-2014: none seen.
  - JGB: tributes 2019-2025 outside 1975-1995.
  - Osees: all 22 dated items are inside 1997-2026.
  - Gov't Mule has dates to 2026-12-12; the first page of 100 in date desc covers 2025-01-22 to 2026-12-12. Gov't Mule ranges were not asked of the brief, since it has none.
- Real dated items per `years`: ABB real range lower bound unclear (first items 1973, 1979, 1981, 1989). The brief's 1969 start is plausible but no 1969-1972 item was seen on the first page (not checked beyond it).

## 5. Scrape endpoint facts
- Base: https://archive.org/services/search/v1/scrape?q=...&fields=...&count=...&sorts=...
- Response JSON has `items`, `count`, `total`, and `cursor` when more exist. When all results fit (JGB 46 with count=200), no cursor key.
- `count` below 100 returns HTTP 400 (tried 3, 5, 10). 100 works; 101 to 2002 also worked. Maximum not tested.
- Any unknown query parameter returns HTTP 400 (I tried `tag=...`). Only q, fields, count, sorts, and presumably cursor are accepted.
- `sorts=date asc` and `date desc` both worked. Other sorts not tested.
- `fields` takes a comma list. `identifier,date,creator,mediatype,collection,title` all returned. `collection` and `creator` can come back as lists.
- Cursor: a base64 string. The one seen decodes to `[{"date":"2012-01-09T00:00:00.0Z"},{"identifierSorter":"lettuce2012-01-09.mk4.flac24"}]`. That is the sort key of the last item on the page. Passing it back as `&cursor=...` was NOT tested, so paging itself is not checked.
- `date:[1997-01-01 TO 2026-12-31]` inside q works (Osees 27 to 22).
- Rate limits: none seen across about 60 requests. No 429 or other errors apart from the 400s above.
- Tool caveat for whoever repeats these lookups with WebFetch: two requests with the same fields, count and sorts but different q came back with the first request's data (collection queries for Greensky, Tedeschi, RatDog and Drive-By Truckers all returned Railroad Earth's 2236). They were redone with different `count` and `collection` in fields and the results then differed and matched. This is a quirk of WebFetch (cached or merged results), not of archive.org. The real Python tool will not see it.

## Risks and unknowns
- Performer search is very noisy for the three. JGB: 42 of 46 matches are tributes and only the years filter 1975-1995 removes them, leaving about 4 real items. The rest of the real JGB shows sit under creator "Jerry Garcia" or have no creator, so they are not found by the brief's query. The JGB entry will be tiny and incomplete.
- ABB is fine after the year filter (about 110 real items), but compilation items without a date or with an old date could slip in if they ever get one. Tribute bands (2019 and later) are dropped only by `years`.
- Osees: wrong matches via "OCS" (classical, physiotherapy items; both undated so dropped today) and via compilations ShockWavesandShrunkenHeads_20 and EXD-20-06-28 (dated, would be kept). Real show `osees2026-10-11-ogden-discocape-4ch` has no date and is dropped. Candidates for `skip`: the two compilations, Peanut_Butter_Oven_EP-476, OCS_34_Songs..., daytrotter-thee-oh-sees (session, not a show).
- Gov't Mule needs performer search and has no etree items; its extra spellings ("Govt Mule", "Government Mule") hold about 35 more items and may be added. Wrong matches there were not examined (no other Mule band spotted in the first pages).
- Ween, Galactic, Lettuce as performer (if collection use is dropped) would carry heavy noise; collections exist for all three, so use `collection`.
- Not checked: cursor paging with a real cursor; exact creator-query totals for Ween, Galactic, Lettuce; Gov't Mule date quality; items with creator spellings other than those found for Gov't Mule; the maximum `count`; other sort fields; whether any of the 15 collections holds mis-dated or undated items (only the first two and last two per sort were read); ABB items before 1973.
- Counts drift: DBT shows 1195 by scrape and 1194 by collection `item_count`; others agree. New uploads arrive daily (items dated 2026-12-11 and 12-12 already present).
- Several ids differ in case or form from the CamelCase the brief expects (Ratdog, Drive-ByTruckers, GalacticFunk). The entry `id` must follow the collection identifier exactly.
