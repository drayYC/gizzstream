Memo written, spec NOT written: /Users/drayensor/dev/gizzstream/plans/artists-fixes/MEMO.md (28 lines, 4 choices: count per 1,000-record page; row slides from 9 bands; `+N` on the "First time only" line; band name and dots on an empty date). I recommend option a on all four. Waiting for the owner's answer.

Decisions made (input for the next architect)
- 26 vs 25 bands: the loader reports which band starts by id, not index. The counter runs over the chosen list, the row follows load order, Phish comes first and is named.
- First progress: add a start-of-band report by a new keyword or callback, so Collecting shows during band 1. The pinned `(done,total,count)` calls stay.
- End of load: the Dial opens at once and leftover 0.15 s steps are dropped ("No other behaviour changes"; 26 steps would add 3.9 s).
- Ghost and turning: `Collecting` gets no crossfade; the record's angle carries on across posts (today each post resets it to 0).
- Small pages (if 1a): page size is a parameter passed only by the waiting load; the background refresh keeps 10,000. `store_metadata` re-reads and rewrites the period file on every page, so ruling 9a must measure that cost.
- Ruling 6: admit an original with no `original` key only if its format is lossy playable, and only when the item has no lossless original audio, so FLAC/SHN tapes stay identical even with PLAY_LOSSLESS. `320Kbps`/`64Kbps MP3` stay unplayable. "Phish-shaped" means an etree-shaped fixture; `PhishinTape` never calls `append_track`.
- Ruling 3: all archive.org artists. Titles are used only when no tape of that artist and date has scraped text; set-break data still wins first. Round brackets are dropped only for recording notes, so "(Reading, PA)" stays. "Unknown Venue" gives no venue. Classic and Sonos get the lines too (shared `venue()`).
- Title dates also seen: `06.20.98`, `1994/08/30`, `9-30-14`, `July 31, 1999`, `26 Ocobter 2025` (sic), `2015-09.12`, `1975-09-xx`, bare `2026`. A title date can differ from the item's (Osees 2009-04-08 says 4/4/2009).
- Ruling 1: a turn with too few show-years left stops at the last one (Validation says "clamped"). From an empty year, go to the next show-year in that direction. At the end, nothing moves.
- Ruling 7: Stop and Month set the model to the failed date, clear `loading` and go to the Dial (Month then opens the menu). An earlier show still playing keeps playing.
- Ruling 10 fallback: clamp the index, as today. Ruling 4: folders download one at a time, then swap together with one reload.
- Ruling 12: the reference tests are tolerant, so the spec needs an exact-bytes check.

Verified in source
- Archivary.py: page size "10000" in `IATapeDownloader.__init__`; `get_all_tapes` pages by last date, stopping at 1.25 x the first total or no new ids; `load_tapes` reports only after each band; `append_track` returns without an `original` key; `venue()` uses set data first.
- ui/adapters.py:89 `DateModel`; ui/states.py:674 `_post_dial`; ui/screens.py:581 `collecting`, step `min(19, 150//n)` = 18 at 8 bands; ui/anim.py `Collecting.start` same step; ui/theme.py:212 `band('')` = blank name, (77,216,255).
- `+19` is 19 px wide and "First time only" is 80 px, so option 3a fits.
- Live timing, real paging rule, one run each, same ids at both sizes: Dead 3 requests/14.0 s vs 20/33.6 s; Widespread Panic 2/3.5 s vs 6/8.0 s; Ween 2/2.3 s vs 3/3.2 s. The memo's "very roughly a minute more" for 26 bands is my extrapolation, and Pi times are unmeasured.

Wrong in the brief or notes: no year chunks; `DialModel` is `DateModel`; about 63 silent MP3 recordings, not 69 (format-list estimate; 12 items' metadata read); brief fact 2 says "some" JGB lack venues, but 1,122 of 1,123 records do, and Gov't Mule (445 of 446) is not mentioned. The venues note read the titles files while they were empty.

Files written: MEMO.md only. No tests run, no denials, no servers started. Two scratch scripts made and removed.
