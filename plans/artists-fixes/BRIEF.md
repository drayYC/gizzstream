# Brief: artists-fixes

size: standard
build-type: follow-on
prompt-token-budget: 120M

## Why

Follow-on to the artists build (PR 19, released), plus three playback bugs the owner found
earlier. Six things, all in the new screen (`UI: gizz`), the archive reader and its tools. The
classic screen is not touched.

1. **Year knob lands on empty years.** On Osees the year bars change shape and color between a
   year with shows and one without. The owner wants the Year knob to skip years that have no
   show, as the Day and Month knobs already skip empty days and months. With 26 artists, many
   with gaps of years (Osees: 2009, 2010, 2013, 2022 to 2026), this is now common.
2. **"Venue unknown" on the new artists.** Every Osees show and nearly every Allman Brothers
   show says Venue unknown on the Dial, and some JGB ones. Their recordings play.
3. **Tapes whose only audio is MP3 do not play.** About 69 of ~27,900 recordings, e.g. a
   Widespread Panic show "10/5/14". The box goes to Couldn't play.
4. **The Couldn't play screen does not say how to leave it.** It says only "Press SELECT to try
   again"; the owner did not know a date knob leaves it.
5. **The Collecting screen looks broken with many bands.** Choosing ALL BANDS with 26 artists
   shows Collecting shows while every list downloads, and the row of band records looks buggy.
   The owner (Dec 20): the records pile up, but the main problem is that the screen seems to
   freeze for a while and then about 8 records appear at once. He loves the look of the records
   and wants to keep them; any presentation that stops the freezing is welcome. While it was
   frozen, the previous screen showed through at about half strength on top of Collecting.
6. **Speaker switch on a repeated song title.** When a show plays the same title twice (a
   reprise, "Jam", "Drums"), switching speaker while on the second one resumes at the first.

## Facts about the repo (read 2026-12-20 at main = stable = 07a810b, the merge of PR 19 whose
tree is build/artists dbc3d11)

A line number that has moved is a fact to correct, not a stop.

- **The Year knob.** `adapters.DialModel.turn` (`ui/adapters.py:127`) moves `y` by `steps`,
  clamped to the archive's years, then `_skip_empty_dates` (`:170`). For the Year knob
  (`else` branch, `:196`) it lands on the first show of the new year at or after the current
  month, else that year's last show; a year with no show leaves `target` None, so the Dial rests
  on an empty date. Days and months already skip to a date with a show.
- The model mirrors the classic date reader on purpose: `test/test_ui_app.py:3483`
  `test_date_parity__empty_year_is_passed_through` pins the pass-through, and
  `test/test_harness.py:107` `test_year_knob_into_empty_year_keeps_month_and_day` pins the
  classic reader (`controls`), which stays as it is.
- **Why the bars change.** `Controller._post_dial` (`ui/states.py:674`) builds the Dial's
  `ShowView` from `self.lookup(iso, shownum)`; on a date with no show `App.lookup`
  (`ui/app.py:261`) returns `("", "")`, so `s.collection` is empty. `screens._year_span`
  (`ui/screens.py:323`) then has no `year_range` and spans the recorded years only (Osees
  2009-2026), while on a show date it uses the list's years (Osees 1997-2026); the bar color
  (`band(s.collection)` accent, `screens.py:425-432`) changes too. ALL BANDS uses
  `self._combined` (`states.py:186`) and is not affected.
- **Where a venue line comes from.** `GDTape.__init__` keeps `scraped_venue` and
  `scraped_city` from the id records' `venue` and `coverage` (`Archivary.py:2214-2215`);
  `GDArchive.date_order` sets each tape's `place` from them via `place_of` / `showdata.place`
  (`:1946-1961`, `:2173`); `GDTape.venue` (`:2397`) returns `place`, else the cached item
  metadata's venue, else "". The scrape asks for the fields listed in
  `IATapeDownloader.__init__` (`:835-858`), which has no `title`.
- **What the new artists' records hold (unit 1, Dec 20).** Of 110 stored Allman Brothers
  records only about 8 have `venue` and 4 `coverage`. Their titles carry the place, e.g.
  `Osees Live - 2013-02-16 Westgate Entertainment Centre, Melbourne, Australia`,
  `Thee Oh Sees Live at KEXP 9/10/2010`, `Live @ Yerba Buena Center for the Arts`,
  `Osees, 2024-10-16, Colorado Springs, CO`, `Osees Live at Warsaw 9/22/23`,
  `Osees - Live in Indianapolis '25`, `Live at The Bell House 4/4/2009`. (Run
  `tools/artists.py check <id>` live for the full sets; it prints titles.)
- **One-time refresh.** Id folders carry a marker file `FIELDS_MARKER = "fields-v2"`
  (`Archivary.py:114`, `ids_current` `:131`, `write_marker` `:135`); a folder without it is
  downloaded again once in the background (`refresh_ids` `:470`, swap only while nothing plays,
  `MIN_KEEP` 0.98 at `:119`). best-tape used this to add `venue`/`coverage`.
- **The allmans skips are right.** All 104 Allman Brothers records left out are tribute bands
  from 2019 on (years outside 1969-2014). Archive.org has nothing before 1973 for them. No
  change to the list's rules for them.
- **MP3-only tapes (likely cause, not yet confirmed live).** `GDTape.get_metadata`
  (`Archivary.py:2298`) passes each file whose format is playable to `append_track` (`:2375`),
  which returns at once when the file has no `original` key (`:2376`). On archive.org an
  item's ORIGINAL files (`source: "original"`) carry no `original` key; only derived files do.
  A FLAC or Shorten tape gets its tracks from its derived `VBR MP3` / `Ogg Vorbis` files, but a
  tape whose originals ARE the MP3s, and that has no derived audio, gets no tracks at all, so
  the load fails and the box shows Couldn't play. The playable lists (`GDTrack`, `:2527-2530`;
  base `:690-693`) already include `MP3`. The cached item metadata is the raw page, parsed again
  on each load, so a fix applies to cached items too. The build must confirm the cause live
  before fixing (see ruling 8).
- **Couldn't play.** `Controller._cant_play` (`ui/states.py:834`) enters state `cantplay` and
  posts `screens.notice("COULDN'T PLAY", <date>, "Press SELECT to try again")`. The tables at
  `:1899-1935`: in `cantplay` only Select (retry) is a press; a date knob turn goes to
  `_to_dial_turn` (leaves to the Dial). Stop, Month, Play/Pause, FFwd and Rewind do nothing.
  `screens.notice` (`screens.py:839`) draws the hint in 12 px muted, up to 2 lines.
- **Collecting.** `Controller.on_collecting` (`ui/states.py:293`) posts
  `anim.Collecting(collections, done, count)` (`ui/anim.py:830`), which pushes only a 22x22
  box around the current band's record, at `3 + done * min(19, 150 // n)`.
  `screens.collecting` (`screens.py:581`) draws one 16 px mini record per band at
  `step = min(19, 150 // n)` px apart: fine up to 7 bands (the reference `S03-collecting` has
  the current 8-band style, `test/ui_samples.py:146`), but with 26 bands the step is 5 px, so the
  records overlap into a smear and only the current one's box is redrawn each frame, leaving
  cut-off pieces of its neighbours. The counter reads `done+1/n` and the band name sits at y 72.
- **Collecting progress.** `GDArchive.load_tapes` (`Archivary.py:2085`) calls
  `progress(done, total, count)` once per collection, AFTER `load_current_tapes` returns
  (`:2096`, `:2114`); a collection not on the card is downloaded inside that call, year by year
  (`IATapeDownloader.get_all_tapes` `:918`, `_get_chunk` `:1085`), with no progress until the
  whole band is done. Bands already on the card load in well under a second each, so after one
  slow download several bands finish within one frame and the screen jumps by many records.
  `App._receive` (`ui/app.py:369`) passes each `collecting` message to the Controller, which
  posts a new `Collecting` request each time. Whether the record also stops turning during a
  download (render thread starved by JSON parsing under the GIL, or the 22x22 pushed box
  hidden by overlapping neighbours) is not known.
- **The half-strength ghost.** `render.Renderer._post` (`ui/render.py:408`) crossfades a new
  request from the last picture when its type differs (`_fades`, `:471`): Boot ("Loading
  shows") to the first `Collecting` gets `FADE_BLENDS = 3` blends at 1/4, 2/4, 3/4
  (`:33`, `_draw_blend` `:651`), each pushed whole, and only then Collecting's own frame 0
  (pushed as changed rows, `_push` `:777`). A blend frozen on the panel at 2/4 is exactly "the
  previous screen at half strength". Likely cause (not confirmed): the loader thread starves the
  render thread (GIL) while parsing a large id file or downloading, right during that fade, so the
  2/4 blend stays up until the loader lets go, and by then several bands are done. Collecting to
  Collecting is not crossfaded (same type).
- **Speaker switch.** `ui/app.py:167` `map_track(old, new, track)` maps by title with
  `new.index(old[track])`, so a title that appears twice maps to its first occurrence. Called at
  `app.py:821` when the speaker changes.
- Decisions so far end at GZ-D-044 and the artists build's D numbers
  (`plans/artists/AMENDMENTS.md`, last D-640); continue from the next free number.

## Rulings (settled; not memo choices)

1. **Year knob skips empty years (new screen only).** Each detent moves to the next year, in
   the direction turned, that has at least one show for the chosen bands; a turn of `steps`
   detents moves that many show-years. Within the year it lands as today (first show at or
   after the current month, else the year's last show). Past the first or last show-year the
   date stays where it is. Day and Month knobs and the classic reader are unchanged.
2. **The footer belongs to the band being browsed.** The year bars' span and color never
   depend on whether the date under the knobs has a show. With one band chosen, an empty date
   (reached another way, e.g. a saved date) draws the footer for that band. ALL BANDS is
   unchanged.
3. **Venue from the title.** Add `title` to the scrape fields and keep it on the tape
   (capped like the other scraped text). When a tape has no scraped venue and no city, its
   venue line comes from its title through a new pure, stdlib function in
   `timemachine/showdata.py`: drop the band name (any of the artist's names and performer
   spellings), the date in any common form (`2013-02-16`, `9/10/2010`, `'25`), words like
   `Live`, `Live at`, `Live @`, `Live in`, `Session`, bracketed notes (`[24-Bit ...]`), and
   leading/trailing separators; what is left is the venue line, cleaned with the existing
   `clean_place`. If nothing sensible is left (empty, only digits, or the identifier), no
   venue: the Dial says Venue unknown as today. A scraped venue or city always wins over the
   title. Build a fixture table from every title of Allman Brothers Band, Jerry Garcia Band,
   Osees and Gov't Mule found in a live `tools/artists.py check` run, with the expected line
   for each, and include it in the tests.
4. **Getting the titles onto the box.** The marker becomes `fields-v3`, so every id folder is
   downloaded again once in the background by the existing refresh, one band at a time, with
   its existing rules (no swap while playing, `MIN_KEEP`). Nothing else about the refresh
   changes. Phish (phish.in) is not affected.
5. `tools/artists.py check` prints the venue line the box would show for each kept item.
6. **MP3-only tapes play.** An original audio file in a playable format becomes a track even
   though it has no `original` key (its own name is its `original`). A derived file of the same
   original is still added to that track as another format, never as a second track, whichever
   file the metadata lists first. Tapes with FLAC/Shorten originals give the same tracks, in the
   same order, with the same files as today (prove it on cached fixtures of at least one Dead
   SBD, one Gizz and one Phish-shaped tape: track lists before and after are equal). The jack
   and Sonos both play the MP3s; Sonos's FLAC-else-MP3 rule is unchanged. Non-audio originals
   (images, text, `.ffp`, `.md5`) never become tracks.
7. **Leaving Couldn't play.** The hint reads `SELECT tries again · STOP goes back` (fits 2
   lines at 12 px; picture checked). Stop on Couldn't play opens the Dial on the date that
   failed (no load, nothing plays); Month opens the menu as from the Dial; a date knob turn
   leaves to the Dial as today; Select retries as today. The other buttons stay dead. The
   classic screen is not touched.
8. **Confirm the MP3 cause first.** Before changing `append_track`, fetch the metadata of two
   MP3-only items live (find them with the scrape: playable format list holds only `MP3` /
   `VBR MP3` and no `Flac`/`Shorten`; one Widespread Panic item dated 2014-10-05 if it
   exists) and record in REPORT what files they hold and why they gave no tracks. Save both
   pages (minus `reviews`) as test fixtures. If the cause is something else, fix that cause
   under the same rule 6 outcome and say so in REPORT; that is not a stop.
9. **Collecting never looks frozen, and keeps the records.**
   a. *Find the freeze first.* With a fake loader that downloads one band slowly (several
      chunks) and parses a large id file (Dead-sized, 18,000 records) on the loader thread,
      measure the render thread's frame times through Boot -> Collecting on the Mac, and say in
      REPORT whether frames stop (and why), and whether a crossfade blend can be left on the
      panel. Fix the cause (e.g. parse in smaller pieces, yield between chunks) so the turning
      record never stalls more than 0.5 s; record the before/after numbers.
   a2. *No ghost, whatever the stall.* Collecting comes in without a crossfade (its first
      picture replaces the previous screen at once), and no blend of another screen is ever
      left on the panel under Collecting. A test with a render thread that is held mid-fade
      proves the panel ends on a clean Collecting picture.
   b. *Progress inside a band.* While a band downloads, the screen shows that it is working:
      the count of shows climbs as each year's chunk arrives (the loader reports progress per
      chunk, not only per band), and the band's name shows from the moment its download
      starts.
   c. *One record at a time.* When several bands finish together, the screen still steps
      through them one by one, about 0.15 s each, never jumping more than one record per step;
      the counter and name follow the step. It never runs ahead of the real loader.
   d. *Records kept, no pile-up.* The mini records and their spacing stay as today (19 px) for
      up to 7 bands (`S03-collecting` stays byte-equal). With more bands the row shows a window
      of 7 records at 19 px that slides along so the band now loading is always in view
      (done records to its left, empty rings to its right), with a small muted `+N` at either
      end when records are off-screen. Nothing overlaps. New references
      `S03b-collecting-many` (26 bands, band 13 loading) and `S03c-collecting-many-start`
      (26 bands, band 1).
   e. The pushed box covers whatever moves (the turning record, and the count when it
      changes); no stale pieces are left on the panel.
10. **Speaker switch on a repeated title.** `map_track` maps the k-th occurrence of the title
    in the old list to the k-th occurrence in the new one (falling back to the same index rule
    as today when the new list has fewer). Unit tests with a two-"Jam" list, dropped tracks
    before and between them.
11. Tests that pinned the old pass-through in the new screen
    (`test_date_parity__empty_year_is_passed_through` and any other), the `fields-v2` marker,
    the old Couldn't play hint or the old Collecting row are updated, not deleted; list each.
    The classic reader's test stays.
12. **Reference pictures.** Only these may change or be added: `S18-fetch-failed` (new hint)
    and the Collecting pictures named in ruling 9. Every other reference stays byte-equal.
13. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file
    change is made once with Edit or Write and reported; any other denial is final: stop and
    report). Never try a denied step a third way.

No other behaviour changes.

## Owner setup before the build

None. `start.sh` returns to `main` (07a810b, released to stable).

## Work (paths the build may touch)

release: timemachine/ui/
release: timemachine/Archivary.py
release: timemachine/showdata.py
release: timemachine/artists.py
release: tools/artists.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_artists_fixes.py

## Validation

- **Close limit.** The suite is over 5,000 tests and past 240 s, so the spec carries
  `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML; passes only
  if `test/test_artists_fixes.py` ran and nothing failed (planted pass). No network. Cover at
  least: Year knob forward and back across one and several empty years; a turn of 3 detents;
  clamped at the first and last show-year; landing month rule kept; the footer span and color
  identical on a show date and an empty date for one band (Osees-shaped fixture: list years
  1997-2026, recordings 2009, 2010, 2013, 2022-2026); ALL BANDS unchanged; the title fixture
  table; scraped venue beats title; `title` in the scrape fields; the `fields-v3` refresh;
  MP3-only fixtures give tracks with MP3 files and the same tracks on FLAC-shaped fixtures as
  before; Couldn't play: Stop to Dial on the failed date with nothing loading, Month to menu,
  Select retries, knob leaves; Collecting at 1, 7, 8, 13 and 26 bands draws inside the panel
  with no overlap; Collecting steps one record at a time when bands finish together; per-chunk
  progress; the stall measurement of ruling 9a; `map_track` repeated titles; reference pictures as ruling 12.
- **Owner-run (human) checks** on unit 1, on the build branch. Deploy:
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/artists-fixes && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/artists-fixes";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone | Headphones or speaker on the jack |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | no | no | no |
  | H2 | no (SSH only) | yes | no | no | no |
  | H3 | no | yes | no | no | yes |
  | H4 | no | yes | no | no | no |
  | H5 | no | yes | no | no | no |

  - **H1 (Year knob):** Artist Osees. Turn the Year knob forward from 2009: 2010, 2013, 2022,
    2023, 2024, 2025, 2026, then it stays. Back again the same way. Every stop shows a show and
    the bars never change shape or color. Then ALL BANDS: the Year knob still moves and the
    bars stay still.
  - **H2 (venues):** leave the box idle (nothing playing) about 15 minutes after start so the
    refresh can run; `journalctl -u timemachine | grep "id refresh"` shows `id refresh
    finished` for the new artists. Then Osees and Allman Brothers Band dates show a venue on
    the Dial (a few may still say Venue unknown when the title has no place).
  - **H3 (MP3-only tape):** Artist Widespread Panic (or the MP3-only date REPORT names), play
    it on the jack: music within ~15 s and FFwd moves to the next track. Then the same on the
    Sonos room.
  - **H4 (Couldn't play):** REPORT names a way to reach Couldn't play on purpose without
    touching the network (e.g. a date whose only tape has no audio). On the screen the hint says how to leave; Stop goes back to the
    Dial on that date; Month opens the menu.
  - **H5 (Collecting):** Menu > Artist > ALL BANDS on a box where some lists are not yet on the
    card (REPORT gives a command that moves 3 id folders aside first, including one big band,
    and puts them back after). No faded copy of the previous screen ever shows; the record
    keeps turning the whole time, the show count climbs
    during each download, records appear one at a time, and nothing piles up.
  - Record each (`record artists-fixes Hn pass|fail`). Merge (merge commit) when Close says
    `pr: <url> ready`. Then `git push origin origin/main:stable`, set `UPDATE_BRANCH` back to
    `stable`, `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. The new Year knob rule as built, and each test changed for it.
2. How the footer now picks its band on an empty date.
3. The title rules, and the fixture table's results: for each of the four performer artists,
   how many kept items get a venue line, and every one that does not.
4. How the `fields-v3` refresh runs and how long it took for all 26 folders in a test of the
   real refresh code against fixtures (or an estimate from the request count).
5. The MP3-only cause as confirmed live (ruling 8), the two items used, and how many
   recordings across the 26 lists are MP3-only now playable (estimate from the scrape format
   lists is fine).
6. The Couldn't play changes and how H4 reaches that screen on purpose.
7. What caused the freeze and the half-strength ghost (ruling 9a, 9a2) with before/after frame
   numbers, and the Collecting
   design as built, with the pictures named.
8. Pi commands to deploy and to return to `stable`.
