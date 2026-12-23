---
brief: plans/favorites/BRIEF.md
briefSha256: 6d85e65f6fff36b0ed5dffe02938a5e7f355c7ee50e6c134e428f9b58dbd9348
validationSha256: 05e2b3a54dc35a8ff0fdf194ce2d7ad4827b7a09691020606b1610c3d21f82cf
---
# Spec: favorites (hold YEAR to save a show; the list, the copy on the card, offline play)

size: standard
build-type: feature

release: timemachine/ui/
release: timemachine/favorites.py
release: timemachine/Archivary.py
release: timemachine/GD.py
release: timemachine/sonos.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_favorites.py

Close limit: expected to exceed; Close cites the validator's run (R5).

## 1. TLDR
- Holding YEAR on the Dial, Playing or Paused saves the show, or asks before it removes it. A heart marks it.
- Menu > Favorites lists every favorite of every band and plays any of them without changing the Artist.
- A background thread copies one file per track to `~/.gizzstream/favorites/`: MP3, or Ogg for a track with no MP3
  (memo 1b, which overrides ruling 8's "same files the headphone jack streams"). 2 GB of the card stays free.
- The jack plays saved tracks from the card. A Sonos room streams from archive.org as today, and gets the box's own
  files, from a small read-only server, only when archive.org does not answer and the show is fully saved.
- A favorite whose band is not chosen carries its band as its identity, so it never moves or matches the Dial.
- `get_metadata` reads all originals before it appends tracks, so copy-first tapes get their titles.
- The build adds one module, `timemachine/favorites.py`. The feature is off when the app gets no favorites object.

`validation/` (pinned above): V1, V2 (agent-run, `target_free`, both fail at fc826bd with their signature), H1-H5.
- V1: all of `test/`, in parallel groups, from JUnit XML: a passing `test_r<n>_` for R1-R38, R40, R41; the 11 S10 and S25 parity cases and four
  older tests R3, R17, R38, R39 lean on; no failure, skip or network; at least 7307 cases. `timeout_s` 1200 (141 to 315 s).
- V2: only S10a-c may differ, only the 8 S25 are new, the section 7 files are byte-equal. `timeout_s` 30 (1.6, 0.1 s).
- Planted passes, both `base-output`: V1 `v1-base-cases.json` with `v1-planted-additions.json`, V2 `v2-planted-pass.json`.

## 2. Terms
- **Key**: `(band, iso)`, the archive.org collection id and the ISO date. One favorite per key.
- **Foreign**: a favorite whose band is not in `snap.artists.get(iso, ())` when it is loaded. It covers a band that is
  not chosen and a show that left the lists. It is fixed for the length of the load.
- **Saved tape**: the tape the favorite remembers. **Offline tape**: for a stream-only saved tape, the tape that is copied.
- **Copied tape**: the offline tape when there is one, else the saved tape. **Fully saved**: every file of its plan is
  on the card and none is refused. **Held**: an entry a player may still read (R19).

## 3. Delta
### Added
- `timemachine/favorites.py`: `Store`, `build_tape`, `copy_plan`, `Copier`, `answers` (the probe), `FileServer`,
  `Favorites` (the one object the app holds). Import starts no thread and makes no folder.
- `test/test_favorites.py`, its fixtures under `test/fixtures/favorites/`, and new pictures under
  `test/reference/ui/screens/`: `S25a-playing-heart`, `S25b-dial-heart`, `S25c-dial-heart-tapes`, `S25d-favorites`,
  `S25e-favorites-status`, `S25f-favorites-empty`, `S25g-favorite-added`, `S25h-favorite-remove`.
### Modified
- `timemachine/Archivary.py`: `get_metadata` two passes (:2432-2487), `reorder_tracks` guard (:2412), `append_track` None
  titles (:2514), atomic `write_metadata` (:2509); `BaseTape` gains `raw`, `page`, `saved`, `box` (all None by default);
  `PhishinTape` (:1355) keeps `raw` and honours `page`.
- `timemachine/GD.py`: `GDPlayer.extract_urls` (:168) uses `tape.saved`.
- `timemachine/sonos.py`: `insert_tape`, `_Show`, `_send_load` and `_lengths_of` accept box addresses with their own MIME
  types and lengths; `_saved_files` (:220) reads the tape's `page` first; the app can read the coordinator's address.
- `timemachine/ui/states.py`: `Tape`, `Loading`, labels, YEAR holds, the Favorites level, the notice, the confirm branch, the
  foreign rules (:363, :370, :456, :620, :733, :767, :773, :830, :846, :859, :1022, :1090, :1465, :1636, :1807, :1873).
- `timemachine/ui/menus.py`: the FAVORITES row, level, rows and confirm. `timemachine/ui/screens.py`: heart, `ShowView.fav`,
  the row kind `favorite`. `timemachine/ui/prebuild.py`: `text_key` (:35-75) includes `bool(view.fav)`.
- `timemachine/ui/adapters.py`: `Snapshot.unsavable`. `timemachine/ui/app.py`: the `favorites=None` seam, `_warm`,
  `_do_play` (:699), `_do_switch` (:807), save and remove commands, `_load`, `start`, `stop`, `main` (:1232).
- Tests that change on purpose: `test/test_artists_fixes.py` (:270-290, S10a-c and the new names), in
  `test/fixtures/artists_fixes/`: `reference-sha256.json` (three lines) and `golden-tracks.json` (the null `track` values of
  one tape, R38); `test/test_ui_screens.py` (:504-560, :1330-1336), `test/test_fix_pack.py` (:1828-1833),
  `test/test_this_day.py` (:295-298, :327-331, :357-392, :420), `test/test_ui_menus.py` (:122, :286, :409-426, :642-698),
  `test/ui_samples.py` (:105 and samples), `test/ui_fakes.py` (`HOLDS` gains year). Beyond those track numbers, only row
  lists, row numbers, picture counts and picture names change in them.
- Docs (ruling 14): `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/CONTEXT.md`, `agents/IMPLEMENTATION.md`.
### Removed
- Nothing. The sentence that the Year hold does nothing goes from `docs/UI.md` (:836-841).

## 4. Contracts
- Store entry points, all safe to call from ui-player: `find(band, iso)`, `rows()`, `save(tape, venue, candidates)`,
  `remove(band, iso)`, `held(keys)`, `tape_for(entry, offline=False)`.
- `rows()` gives an immutable tuple of `FavRow(band, iso, venue, state, pct)`, newest saved first. `state` is `saved`,
  `waiting`, `saving`, `full` or `streams`.
- Messages to ui-app: `("favorites", rows)`; `("fav_saved", band, iso, hint)`, where `hint` is `copy`, `audience`,
  `another`, `streams` or `failed`.
- Commands from the Controller: `("fav_save", band, iso, shownum, loaded)` (`loaded`: save the loaded tape, R1),
  `("fav_remove", band, iso)`, and `("play", iso, shownum, None, band)` for a pick from the Favorites list. The name stays
  `play`, so `_pending` counts it.
- `Loading` gains the last field `band=""`; `Tape` gains the last fields `foreign=False`, `savable=True`. `Tape.index` is
  -1 for a foreign show and for a tape that is not in the date's list.
- `states.py` and `menus.py` import nothing from `favorites.py` (the import rule at test_ui_app.py:3570-3686).

Store layout under `~/.gizzstream/favorites/` (the root is a constructor argument):

| Path | Holds |
| --- | --- |
| `index.json` | `version`, and entries in the order saved |
| `shows/<iso>-<8 hex of sha256(saved identifier)>/page.json` | the item page of the saved tape |
| `.../offline.json` | the item page of the offline tape, when there is one |
| `.../NNN.mp3` or `NNN.ogg` | one finished file per copied track, numbered by its place in the plan |
| any `*.part` | a file being written; deleted at the next start |

An entry holds: band, iso, `kind` (`gd` or `phishin`), saved identifier, folder name, id record, venue line, time saved,
offline candidates (id records in ranking order, at most 5), files (`url`, original name, card name, size, length in
seconds, `refused`), `removed`.

## 5. Requirements
Tests are in `test/test_favorites.py`, named `test_r<n>_...`, unless another file is named.
### Saving, removing and the screens
- **R1 Favorite (ruling 1).** `save` stores one entry per key, with the tape's identifier. Saving a key that exists changes
  nothing. From Playing, Paused, Stopped and End of show the saved tape is the loaded one. From the Dial it is the loaded one
  only while it plays or is paused and its band and date both match, as Select then returns to it (:733); else it is what
  Select would start, `_pick(iso, shownum, ...)`. SAVE THIS SHOW follows the menu's origin. ui-app sets `loaded`; ui-player
  settles the tape before the notice, and uses `_pick` if another show is loaded by then.
  *Tests:* a Tapes pick saved while it plays; the same pick stopped or ended, saved from the Dial, gives the tape Select
  starts; two bands on a date with the other one playing; Dial save of band 2 of 2; a second save is a no-op.
- **R2 Hold labels (ruling 2, memo 2a).** YEAR has the label `HOLD: SAVE SHOW`, or `HOLD: REMOVE SHOW` for a favorite,
  on the Dial over a date with a show (the band is `shownum`'s) and in the states `playing` and `paused` (Stopped and End
  of show included). There is no label with favorites off, on an empty date, for a Plex or Local tape (`Snapshot.unsavable`,
  `Tape.savable`), on Playing and Paused while a load runs, or on any other screen. The hold handler reads the show and the
  favorite state again when it fires. No other hold changes.
  *Tests:* the label table per state; two bands on a date; a stale label; Plex and Local.
- **R3 Year press on the Dial (ruling 2).** Where YEAR has a hold label, its press acts on release and does what it does
  today. A hold does not also press. Where it has no label, press timing is as today.
  *Tests:* press, hold and long hold through `input`; `test/test_ui_app.py`:2299-2307 stays unchanged and passes.
- **R4 Notice (ruling 2, 8).** On `fav_saved`: title `FAVORITES`, message `Favorite added`, for 2 s, then the screen it
  came from. The hint is `Copying it to this box.`, `Copying an audience tape for offline.`, `Copying another tape for
  offline.` or `This one streams only.` Any control closes it and does nothing else. It is shown only if the screen is
  still the one the save came from (Dial, Playing, Paused, or the Favorites list, which it returns to). No player command
  is emitted. If the show ends under it, the return draws End of show; Tour mode goes on as under other notices.
  *Tests:* each origin, each hint, close by each control, end of show under the notice, zero player calls.
- **R5 Heart (ruling 3).** `ShowView.fav` (last field, default False) draws a solid 7x7 heart in the band's accent, its
  left edge 3 px right of the drawn name, rows y 5 to 11. The name is cut to 10 px less than its present room. On Playing,
  Paused, Stopped and End the black box behind the name reaches 3 px past the heart. On the Dial it is drawn when the date
  is at rest, like the count, which keeps its place and its 6 px of clear space. TODAY IN HISTORY (`top_left`) draws no heart
  while it covers the name. Ambient, Travel and Tapes never draw it. `prebuild.text_key` differs by `fav`.
  *Tests:* a pixel mask of the heart; the longest name; a count; every existing reference equal with `fav=False`;
  Travel's frames show none; a heart appears and goes with no change of track.
- **R6 Menu row (ruling 4).** FAVORITES follows RANDOM SHOW. Its value is `12 shows`, `1 show` or
  `Hold YEAR to save a show` (measured 137.5 px of 140). It is never muted. With favorites off there is no row.
  *Tests:* the three values, the order; `test/test_ui_menus.py`, `test/test_this_day.py` row lists.
- **R7 Favorites list (ruling 5).** Level `favorites`, drawn with `main_menu`, title `Favorites`. Rows in order:
  `RANDOM FAVORITE` / `Surprise me` (2 or more favorites); `SAVE THIS SHOW` or `REMOVE THIS SHOW` with
  `5/8/1977 · Grateful Dead` for the show R2 would act on from the menu's origin, left out when there is none; the
  favorites; `BACK`. A favorite is the band's name over `5/8/1977 · <venue>`; the part after the dot is, by state,
  the venue, `Waiting to save`, `Saving 40%`, `Card is full` or `Streams only`. The date has no leading zeros. The dot is
  on the favorite whose key is the loaded show's. The highlight starts on the first favorite, else on the first row.
  *Tests:* rows for 0, 1 and 3 favorites, from the Dial, Playing and an empty date; order; dot; highlight; every state.
- **R8 Text widths.** A row of kind `favorite` draws its value at 11 px when it fits 140 px, else at 10 px when it fits,
  else cut at 11 px. (Measured: `10/30/2004 · Waiting to save` is 151.3 px at 11 and 137.6 at 10.) Other rows are unchanged.
  *Tests:* no date from 1966 to 2026 cuts a status word; a long venue is cut with an ellipsis; S22 and S24 equal.
- **R9 Progress (ruling 5).** New rows redraw only the Favorites list, at most once a second; the last change is drawn
  within a second. The highlight stays on its key, or moves to the nearest row when that favorite is gone. On any other
  screen `("favorites", rows)` posts a picture only when the heart of the show on that screen changes.
  *Tests:* 50 messages in 1 s on a fake clock; the highlight; renderer posts counted on every other screen.
- **R10 List controls (ruling 5).** Select on a favorite plays it through Travel; on the one loaded and playing it
  returns to that screen. RANDOM FAVORITE picks any favorite but the loaded one, with RANDOM SHOW's trip. Month, Stop,
  the idle time-out, the music buttons, and Select on a paused or stopped favorite do as on THIS DAY.
  *Tests:* each control; random never picks the loaded one with 2 favorites; Select on a paused and a stopped one.
- **R11 Remove (ruling 6, memo 3a).** Confirm: title `Favorites`, `Remove it?`, note `Deletes the copy on this box.`
  (165.9 px at 12, so `confirm` draws it at 10 on one line), CANCEL first. CANCEL, Month and REMOVE return to where it was
  asked: the list, or the screen the hold was on. Stop and the 30 s time-out leave the menu for its origin. Only REMOVE
  removes. No choice emits `save`, `halt`, `stop` or any player command, or changes Tour mode.
  *Tests:* every exit from both places; command lists; Tour mode still on; other confirms unchanged.
### Identity of a foreign favorite (ruling 7)
- **R12 Load identity.** `Loading.band` is set for a pick from the list. `_is_current_load` accepts a foreign tape only
  for a load with the same band and date, and a chosen band's tape only for a load that is not foreign. So a late report
  of one never lands on the other, on the same date too. A second Select on the loading show is told apart the same way.
  *Tests:* foreign and chosen shows on one date, each report arriving late; cancel; retry keeps the band.
- **R13 The Dial stays.** For a foreign show nothing sets the Dial's date: not the landing, a quiet landing, Back to
  playing, the idle return, a date-knob turn from Playing, Paused or Ambient, or Couldn't play. A turn opens the Dial at the
  date it had and moves it from there. The now-playing footer shows as usual. With the Dial on the same date, Select (:733)
  and the band pick (:1090) start the chosen band's show, never the foreign one, and the tape list there follows R15.
  *Tests:* one per path; the same-date case, Hold Select on the Dial included; the footer.
- **R14 What works and what is off.** Track skip, seek, pause, speaker switch, ambient, heart, Couldn't play and Retry
  work. Travel and warm-up use the favorite's own band and venue line, not `lookup`. Tapes is not offered: no hold label
  on the playing screens, and the menu's TAPES row is muted (B1). `_tour_pick` gives None, so with Tour mode on the show
  ends on End of show. After a restart the box opens as today for the saved date.
  *Tests:* each item; Tour on; warm-up gets the favorite's band; the saved state after a foreign show.
- **R15 A favorite of a chosen band** acts as if picked on the Dial, by `shownum`: the Dial's date is set, Tapes and Tour
  work. Its row in Tapes is found by identifier. When the loaded tape is foreign, or its index is not a row of the list (-1
  too), `_open_tapes` (:1022) highlights the first row, draws no dot, and Select there starts that row's tape.
  *Tests:* date set, tape list open, tour goes on; an item gone from the lists, and a foreign show on the Dial's date: the
  highlight, no dot, the first turn, Select while playing and when stopped.
- **R16 Which tape plays (ruling 7).** Dial, THIS DAY, RANDOM SHOW and Tour mode play the saved tape when the show is a
  favorite. A row of the Tapes list always plays that tape. If it is the copied tape, its files on the card and the probe
  (R30) apply; for any other tape neither does. Retry repeats the load it retries: same band, date and Tapes row. Shows that
  are not favorites load through the same calls as today.
  *Tests:* each route, with a saved tape that is not the best one; a Tapes pick of another tape, then its Retry: that tape,
  no probe, no card file; a Tapes pick of the offline tape; the call log of a non-favorite equal to the base.
### The store and unloading
- **R17 Store (rulings 7, 8).** Layout and fields as in section 4. Index and pages are written by temp file, `fsync`,
  `os.replace` and a folder `fsync`. A broken or unknown-version index is renamed `index.json.broken-<n>` and an empty one
  starts in memory, written at the next save; if the rename fails, nothing is written in that run and a save fails (B2). A
  bad entry is skipped, logged by type and written back as it was. **Start deletes only `*.part` files and the folders of
  entries marked `removed`.** A folder that no entry names, for whatever reason, is kept in that run and every later one
  (B6); start logs how many there are. Saving such a show again copies its files anew into the same folder. An entry is
  written before its folder is made. An indexed file of the wrong size is copied again. No folder is made before a save.
  *Tests:* a write killed before `os.replace`; broken JSON, a wrong type, an unknown version and a missing index: every copy
  is there after start, after a save and after a restart; a bad entry: its copy and text are there after a save and two
  restarts; a failed rename; size mismatch; no folder at import or start (`test/test_art_packs.py`:1103 unchanged).
- **R18 Card names.** No name from a server is ever part of a card path: folders and files are named from the date, a
  hash and a number, the extension from the format. Folder deletion refuses a path that does not resolve to a direct
  child of `shows/`, or that is a link.
  *Tests:* original names with `/`, `..`, a leading `/`, NUL, 300 characters, duplicates, no extension; a link in `shows/`.
- **R19 When files go (ruling 6, memo facts).** Remove takes the row, heart and count away at once and marks the entry
  `removed`. Once it is not held, its folder is deleted (unless another entry names it) and then its entry. Held means: the
  tape loaded in the player in use, on the jack or on Sonos, also when paused, stopped or ended; and, while a load or switch
  runs or after one failed, the old and the new tape. After a completed switch to a room the idle jack does not hold, as a
  switch back loads again. Nothing is held at start. The check runs on ui-player after a remove, a load and a switch, and at
  start. A `removed` entry no longer counts for its key: saving the same tape again brings it back with its files, another
  tape gets a new entry. A copy in progress of a removed show stops.
  *Tests:* remove while playing on each output, then the next load; Stop; a failed load; a switch both ways; restart;
  save again, the same tape and another; two entries with one folder; remove during its copy.
### The copy
- **R20 What is copied (memo 1b).** `copy_plan` gives, per track in order, the first web file among `VBR MP3`, `MP3`,
  `Ogg Vorbis`. FLAC and set breaks give no file. A track with none of the three is left out and does not stop the show
  from being fully saved. phish.in: the page's MP3 address as given; its size is unknown until the server says it, its
  file name in the page is a title and its `size` a duration, so neither is used as such.
  *Tests:* MP3 and Ogg; one track Ogg only; FLAC only; phish.in; a mixed show.
- **R21 The copier (ruling 8).** One daemon thread `fav-copier`, at lower priority, one show at a time in the order
  saved, one file at a time, in 64 KB pieces, with its own tape objects. It never takes `archive_lock`. The store's own
  lock is held for file work and never over the network. It starts after the `loaded` message. `stop()` closes the open
  response and ends within the app's 2 s. ui-player makes no network call to save: the page is taken from the item's
  cache when it is good, else the copier fetches it.
  *Tests:* order; thread name; stop in mid-file; a lock spy; after `App.stop` no `fav-copier`, `fav-server*` or `ui-*`
  thread is left (`fav-probe` is not in this check, R30).
- **R22 A finished file.** Requests send `Accept-Encoding: identity`, have connect and read time-outs, and percent-encode
  archive.org names. Only https addresses are requested, the first one as well as redirects (at most 5); a file with any
  other address is refused as in R23, with no request. The allowed scheme and host are injectable, for the tests' localhost
  fake. The server's `Content-Length` is needed and must equal the bytes written; then `fsync`, rename, index record.
  *Tests:* a name with a space, `#`, `%` and an accent; a page with a `file:` and an `http:` address, no request made; a
  redirect to http refused; cut mid-file; no length; short file.
- **R23 Failures (memo 4a).** Lost network, a time-out, 408, 425, 429 and 5xx: the same file is tried again after 5, 10,
  20 and so on up to 600 s, and a success sets the wait back to 5. Any other 4xx, or a wrong length 3 times: the file is
  refused until the next start, and the box goes on with the show's other files and then the next show. The show then reads,
  for example, `Saving 96%` and is not fully saved. Any other error is logged by type and never ends the thread.
  *Tests:* the waits on a fake clock; 404 on one track; 404 on the page; restart tries it again; an unexpected error.
- **R24 Restart (ruling 8).** After a restart whole files are kept and the first missing one is copied from its start.
  *Tests:* a kill mid-file, then a new copier; request counts per file.
- **R25 Full card (ruling 8).** Before a show and before each file, the copier checks that free space less what is still
  to come leaves 2,000,000,000 bytes. If not, or on `ENOSPC`, the show reads `Card is full`, keeps its whole files, and
  the next show is tried. Full shows are tried again after a removed show's files are deleted and at the next start.
  *Tests:* the exact limit; `ENOSPC` mid-file; retry after a removal; a smaller show that still fits.
- **R26 Row states.** `waiting`: no byte copied. `saving`: bytes copied of the plan's total (files of files when a size is
  unknown), rounded down, 0 to 99. Others: R7. The copier posts at most once a second and on a change of state.
  *Tests:* each state; never 100%; message rate.
- **R27 Stream-only (ruling 8).** `stream_only()` tapes are never copied. The offline tape is the first in
  `archive.tape_dates[iso]`, in the box's order, of the same band that is not stream-only; its record is kept at save. If
  its page is refused or has no file to copy, the next candidate is used. With none: `Streams only`. The hint is
  `audience` when the first candidate's kind is audience.
  *Tests:* none, one and two candidates; an audience and a matrix tape; no request ever names the stream-only item's files.
### Playing
- **R28 Building the tape (rulings 7, 9).** A favorite loads as a new tape object from the id record, band, venue line and the
  store's page, with no network call and no write to the item's cache. If the store's page is missing or broken, the item's
  cached page is used, then the network. `BaseTape.page` holds the page the tape was built from. For a favorite
  `archive_lock` is held for the look-up only, not while tracks are read.
  *Tests:* network refused with the cached page missing, empty and cut; the band not chosen; a lock spy; GD and phish.in.
- **R29 Jack (ruling 9).** `GDPlayer.extract_urls` puts the card's absolute path in place of any track whose file is in
  `tape.saved`; other tracks keep the address they have today; set breaks stay. The playlist length and order do not
  change. Saving the loaded show changes nothing until its next load or speaker switch. A saved file missing then streams.
  *Tests:* none, some and all saved; MP3 and Ogg mixed; the `loadfile` list; the classic player with a plain tape equal.
- **R30 The probe (ruling 9).** `answers(url)` is one HEAD, redirects not followed, to a file address of the show, on a daemon
  thread `fav-probe`, waited for 5 s at most in all (DNS included). Any status under 500 is an answer. It runs at most once a
  load, only when its result can matter: on Sonos when the tape to load is a copied tape, fully saved; on either output when
  it is a stream-only saved tape, not picked from the Tapes list, whose offline tape is fully saved. A switch to a room
  follows the Sonos rule for the loaded tape (R34); a switch to the jack makes none. No other load is probed or delayed. A
  probe that hangs is left behind, does nothing late, and is not in R21's after-stop check.
  *Tests:* 200, 302, 404, 503, refused; hung DNS, whose fake the test releases before it ends; the call count is 0 for a
  normal load, a partly saved one, a Tapes pick of a tape that is not copied, and a switch to the jack.
- **R31 Sonos (ruling 9).** When the probe answers, `insert_tape` works as today, FLAC included: `_saved_files` reads the
  lossless files and lengths from `BaseTape.page`, else from `meta_path`. When it does not, the room gets the box's
  addresses for exactly the tracks that have a file, with no header check. A tape not fully saved loads as today.
  *Tests:* online with FLAC equal to the base, also with the item's cached page missing or cut (FLAC and all lengths);
  offline saved; offline partly saved fails as today.
- **R32 Box addresses in the room.** For a box address the MIME type is `audio/mpeg` or `application/ogg`, by format, per
  track; the length is the page's, by address. Types declared for archive.org stay as they are. `_queued_name` and `_judge`
  find the place by the original file name at the end of the address, two equal names included. A reload after the room
  lost its queue sends the same addresses; the next load decides the source again.
  *Tests:* a mixed MP3 and Ogg show; the lengths and progress; duplicate names; a reload; offline then online.
- **R33 Stream-only offline (ruling 9).** When the probe of a stream-only saved tape's load gets no answer, the offline tape
  plays, with its own titles, kind and count, on both outputs. The show is still the favorite: heart, dot, REMOVE.
  *Tests:* jack and Sonos; the heart; the next load back online plays the saved tape; a Tapes pick of the saved tape offline.
- **R34 A normal show (ruling 9).** Titles, count, skip, seek, song length and end of show work for card, box and mixed
  sources. **A speaker switch keeps the loaded tape, its track and position, both ways,** even if archive.org went or came
  back; it only decides again where that tape's files come from (R29 to R31). So a stream-only tape has no sound on either
  output while archive.org is down (B7), and all else is as for any stream today. A switch to a room goes through once the
  room takes the addresses; if it refuses them, `Couldn't switch`, and the jack loads the stream again, silent too. A switch
  to the jack goes through, as the jack does not wait for sound. OFFLINE does not show while the jack gives no position. While
  the show counts as playing or paused, Select on it only returns to its screen (R10, :733, :1642). **After Stop, Select
  loads the favorite again, with the offline tape (R33).** Each load and switch logs one line at info: `favorites: playing
  <identifier> from the card` when every playable track comes from the card, else `... from archive.org`, for a phish.in
  stream too. *Tests:* switch both ways, online, offline, and with archive.org going and coming back between: identifier, kind
  and count the same; a stream-only tape offline, to a room that takes it, to one that refuses it, and to the jack: Select from
  the Dial, the Favorites list and THIS DAY sends no `play`, and after Stop it loads the offline tape; end of show; the log
  line, once, for each source.
### The file server (ruling 10)
- **R35 Start.** `FileServer` starts at the first load that needs it, on a port the system gives (never 80 or 9090), bound
  to the address the box uses towards the room's coordinator (a UDP `connect`, injectable), not to all addresses. If that
  address changes, the next load starts it again there. It runs until `App.stop`, which ends its `fav-server*` threads. It
  does no host-name lookup. If it cannot start, the load fails as a failed load does today.
  *Tests:* not started for the jack or online; injected 127.0.0.1; a bind error; a second room; stop.
- **R36 Requests.** Paths are `/<token>/<NNN>/<percent-encoded original file name>`; `<token>` is random per start and per
  show. A phish.in file uses the last part of its address, with `.mp3` added if it has none. Only a path in the server's
  table is served, by exact match on the raw path; the table holds only finished files. GET and HEAD give 200 with
  `Content-Length`, `Content-Type` and `Accept-Ranges: bytes`. A single range gives 206 with `Content-Range`, for `a-b`,
  `a-` and `-n`. A range past the end gives 416 with `bytes */<size>`. A malformed or multiple range gives the whole file.
  Everything else is 404, other methods 501, all with no detail. Nothing is logged per request.
  *Tests:* each case against localhost; `..`, encoded `..`, double slash, query, index, part file, wrong token; log empty.
- **R37 Slow rooms.** The body goes in 64 KB pieces, each with its own 120 s time-out, as one `sendall` counts its time-out
  over the whole call. The request itself must arrive in 10 s. At most 16 requests run at once; more get 503. A reader that
  goes away ends its thread quietly. A removed show stays served while held (R19); then its paths are 404.
  *Tests:* a reader slower than one piece's time-out in total but not per piece; a stalled reader; the cap; remove.
### Titles, pictures, docs and scope
- **R38 Missing titles (ruling 11).** `get_metadata` first reads title and track number of every original, then appends
  tracks in a second pass over the same list. A title of None counts as missing in both, so a page cached with null titles
  gives the right ones when read. The page is written by temp file and `os.replace`. Copy-first tapes now have numbers, so
  one listed out of track order is put in order, as its original-first twin is. No list gains or loses a track: a tape the
  base reorders keeps the base's result; any other keeps its listed order when the new one would not hold the same tracks,
  each once. *Tests:* one FLAC and one MP3-only tape, original-first and copy-first, give equal titles, numbers and order;
  copy-first with one unnumbered original, with a `_vbr` stem, and out of order; a cached page with nulls; a cut write leaves
  the old page. In `golden-tracks.json` only the 25 null `track` values of the copy-first tape
  `gd1977-05-08.sbd.cantor.sacks.266.shnf` become 1 to 25, in both lists (measured); titles, originals, files and order are
  equal, and `test/test_artists_fixes.py`:1006-1057 is unchanged. A `test_r38_` digest test proves it: in the fixture those
  values are 1 to 25 in both lists; set back to null, the whole JSON has the digest of the fc826bd file. The digest is the
  SHA-256 of `json.dumps(data, sort_keys=True, separators=(",", ":"))`, a constant in the test (value: `PLAN.md` T1).
- **R39 Pictures (ruling 13).** The 8 new references of section 3 exist: S25a King Gizzard & The Lizard Wizard's full name on
  Playing; S25b a long band name on the Dial; S25c the Dial with a tape count; S25d saved rows; S25e saving, card full and
  streams only; S25f empty; S25g; S25h. Of the old ones only S10a, S10b and S10c change; the rest keep their SHA-256.
  *Tests:* `test/test_ui_screens.py` (the count 70 becomes 78), `test/test_fix_pack.py`, `test/test_artists_fixes.py`.
- **R40 Docs (ruling 14).** `docs/UI.md` has a Favorites section: how to save, list and remove; the folder; the command that
  clears them all, with the program stopped, for a cloned card; the 2 GB rule; the stream-only rule; and how to free copies
  the list no longer names (B6): save that tape again and remove it, or, with the program stopped, one command that lists
  those folders with their sizes and one that deletes them. It keeps exactly one Python block. `docs/ARCHITECTURE.md`:
  module, threads `fav-copier`, `fav-probe`, `fav-server`, locks, the server's port and the stale Month line (:222).
  `docs/CODEMAP.md` counts, `docs/CONTEXT.md` (:27-61), the change log, decisions from GZ-D-045 and D-647. The change log entry
  says that R38 closes open finding 43 of artists-fixes, and `REPORT.md` item 7 says it too; `plans/artists-fixes/` is not edited.
  *Tests:* `test/test_favorites.py` finds the section, folder, rules, thread names and finding 43; the old doc tests pass.
- **R41 Threads and boot (rulings 8, 12).** The index is read on `ui-loader`, and `("favorites", rows)` is posted before
  `("loaded", ...)`. A store that cannot be read or written leaves the box working, with favorites empty. The order and
  the network rule of the boot do not change. ui-app makes no file or network call for favorites.
  *Tests:* the message order; an unreadable folder; no network at boot still goes to Wi-Fi setup.
- **R42 Off by default.** `App(favorites=None)` has no YEAR label, row, heart, thread or folder. `main` passes the real
  object. *Tests:* the existing suites run with no change but those listed in section 3.
- **R43 Denials (ruling 15).** Not code: a denied scripted file change is made once with Edit or Write and reported; any
  other denial is final. Checked in `plans/favorites/REPORT.md`; no test file.

## 6. Threats

| Threat | Answer | Req. |
| --- | --- | --- |
| Someone on the home network reads other files of the box | exact table, no path from the request reaches the file system, random token | R36 |
| Someone keeps the server busy | time-outs, a cap of 16, daemon threads, bound to one address | R35, R37 |
| Someone who learns an address downloads a saved show | accepted: read-only, tapes anyone may download; no log-in, as a room cannot log in | R36 |
| A hostile file name or address in an archive page | no server name in a card path; https only, for the first address and redirects; length checked | R18, R22 |
| Deleting the wrong folder | deletes only direct children of `shows/`, no links, and only of shows the owner removed | R17, R18, R19 |
| A copy fills the card or breaks the boot | 2 GB rule; the store's errors never leave it | R25, R41 |
| Private data in logs | errors logged by type, no address and no per-request line; the phish.in key is never written to the store or a log (`test_r23_` and `test_r36_` look for the header's value) | R23, R36 |

## 7. Out of scope
Each is asserted absent from the diff.
- The boot and Wi-Fi setup (`timemachine/wifi/`, `bin/`), the classic screen, `timemachine/config.py`, `setup.py`, `tools/`.
- New options, a web page or phone control for favorites, sorting or searching the list, export or import.
- FLAC copies, a choice of format, copies of Plex or Local shows, album art; changing the saved tape in place.
- MIME types declared for archive.org files; time-outs of loads that are not favorites; old pictures but S10a, S10b, S10c.
- `plans/favorites/BRIEF.md`, `MEMO.md`, the discovery notes, and `plans/artists-fixes/` (its tracked files, V2).

## 8. Human checks
H1 to H5, their needs table, the deploy command and the record phrases are those of `plans/favorites/BRIEF.md`,
"Validation". Notes for the tester:
- H2: the block is one `/etc/hosts` line for `archive.org`. Load the favorite after blocking it.
- H3: use a show that reads its venue in the list (fully saved). It plays as MP3. Also try one with an Ogg-only track if one
  is at hand: `application/ogg` on a real room is not proven.
- H5: the space comes back when another show loads, or at the next start.
- What only these prove: that a running copy does not make the music skip on the box (H1), that mpv plays the card's files
  (H2), and that a room accepts the box's addresses (H3). `REPORT.md` answers the Brief's list 1 to 9 in order.

## 9. Decisions beyond the brief
Route-backs for the owner. The default is built unless the owner changes it. Implementation decisions are in
`plans/favorites/AMENDMENTS.md`.

- **B1 The TAPES row for a favorite of a band not chosen.** Ruling 7 does not say what the menu shows. a. it
  stays, muted, with `Not for this favorite`; b. it is left out. Recommendation and default: a, as rows keep their places.
- **B2 A save that cannot be written to the card.** a. a 2 s notice `FAVORITES` / `Couldn't add it`, nothing saved, no
  heart; b. nothing is shown. Recommendation and default: a.
- **B3 Year hold on Stopped and End of show.** Ruling 2 names Playing and Paused; these two share Paused's holds and carry
  the heart. a. the hold works there; b. it does not. Recommendation and default: a.
- **B4 Small text for a status that does not fit.** `10/30/2004 · Waiting to save` is 11 px too wide. a. such a row's second
  line is drawn one size smaller; b. it is cut to `Waiting to…`. Recommendation and default: a.
- **B5 Restart after a favorite of a band not chosen, on a date the chosen band also played.** a. the Dial opens on that
  date with the chosen band's show, as today; b. it opens as for an unknown date. Recommendation and default: a.
- **B6 Copies the list no longer names, after its file was damaged or lost.** a. they stay, and take space, until the owner
  clears them (`docs/UI.md` says how); b. a later start deletes them. Recommendation and default: a.
- **B7 Speaker switch with a stream-only tape loaded and archive.org down.** a. the switch keeps that tape, so there is no
  sound. To this box: the switch goes through, and the screen can show the show as playing with no OFFLINE mark. To a room: it
  goes through and the room is silent, or the room refuses the show and the box says `Couldn't switch` and stays on its own
  output, silent too. Picking the show again only returns to its screen. To hear the offline tape, press Stop, then pick the
  favorite again; it plays on the output in use. b. the switch changes to the offline tape by itself, from the first track.
  Recommendation and default: a, the simplest rule.
