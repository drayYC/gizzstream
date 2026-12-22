# Discovery notes: artists-fixes (index)

Reports, saved verbatim: `discovery-notes-dial.md`, `discovery-notes-collecting.md`, `discovery-notes-venues.md`,
`discovery-notes-mp3.md`. Live archive.org data gathered by the orchestrator on 2026-12-20: `live/`.

## Brief claims checked

Each area's table is in its report. Claims that differ, the ones a ruling rests on first:

1. **"Year by year" download (ruling 9b) differs.** Checked again by the orchestrator: `get_all_tapes` pages through
   `_get_piece`, up to 10,000 records a page (`count` in `IATapeDownloader.__init__`), by date window. `_get_chunk` is not
   on this path. Every band but the Dead has under 5,000 records, so a band is one page with everything, then one page
   that adds nothing. With today's page size the count cannot climb during a download.
2. **`S03-collecting` (ruling 9d) has 8 bands at 18 px**, not up to 7 at 19 px (`test/ui_samples.py:98,146`). "A window
   above 7 bands" and "`S03-collecting` stays byte-equal" cannot both hold as written.
3. **The `+N` label has no room on the left**: seven records at 19 px from centre x 14 start at x 6 (ruling 9d).
4. **The screen's list and the loader's count differ.** The screen shows the chosen list (26 with Phish); `progress` counts
   archive.org folders only (25), and Phish loads first with no progress. After Phish's place the shown name is the wrong
   band. Local_ and Plex_ names drift the same way.
5. **No progress before the first band is done**: Boot stays up for the whole first band, and nothing is reported while
   tapes are built and ranked after the last band.
6. The class is `DateModel`, not `DialModel`. `_draw_blend` is at `render.py:648`.
7. `GDTape.venue()` reads `place` only when the show has no set data; set data wins first.
8. References are compared with a tolerance in the tests, not byte for byte.
9. Decision numbers: `plans/artists/AMENDMENTS.md` and the docs end at D-640 (checked by the orchestrator).

## Corrections to the reports

- venues: it read `live/titles-*.json` while they were empty. They are filled now: Allman Brothers 110 kept, JGB 1123,
  Osees 18, Gov't Mule 446, each with identifier, date, title, venue, coverage, creator.
- mp3: "could not verify whether archive.org derives Ogg from MP3 originals": it does (see below).

## Live facts (`live/summary.txt`, `mp3-only.json`, `meta-*.json`)

- **MP3 cause confirmed.** `wsp2014-10-05.dpa4023.mp3v0`: 22 `VBR MP3` files, all `source: original`, none with an
  `original` key, no derived audio: `append_track` returns on every one, so no tracks. `daytrotter-thee-oh-sees` (4) and
  `kglw2011-12-09.KG` (8) are the same.
- 63 kept items across the 25 archive.org lists hold VBR MP3 as their only audio and no Flac or Shorten.
- 35 more hold VBR MP3 and Ogg Vorbis. In the ones opened (three Osees, one Widespread Panic) the MP3s are the originals
  and the Ogg files are derived with an `original` key, so these tapes already get tracks, from Ogg.
- A few hold AIFF, Apple Lossless or 128/192Kbps MP3 originals with derived VBR MP3: they already work.
- Items with no venue and no coverage: Allman Brothers 102 of 110, JGB 1122 of 1123, Osees 18 of 18, Gov't Mule 445 of
  446, Dead 28, Widespread Panic 8, every other list 0.
