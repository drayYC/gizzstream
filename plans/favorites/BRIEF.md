# Brief: favorites

size: standard
build-type: feature
prompt-token-budget: 120M

## Why

The owner wants to save a show as a favorite. Saving also copies the show to the box's SD card,
on its own, so it plays when archive.org or the internet is down. There is no separate "offline"
idea on the screen. The box gets a Favorites list and a random favorite. One small bug rides
along: a track with no title when archive.org lists a converted copy before its original.

Everything is in the new screen (`UI: gizz`). The classic screen is not touched. Screen text uses
American spelling: FAVORITE.

## Facts about the repo (read 2026-12-23 at main = stable = fc826bd, the merge of PR 20)

A line number that has moved is a fact to correct, not a stop.

- **Holds.** `Controller._labels_for` (`ui/states.py:620`) gives hold labels on `dial`, `playing`
  and `paused` only: Play/Pause random show, Day screen off, FFwd/Rewind seek, Select tape list.
  `_HOLDS` and `Controller.HOLD` are at the foot of the file. **Year has no hold.** A Year press
  opens TODAY IN HISTORY on the Dial (`_dial_year`, `:744`) and does nothing on Playing or Paused.
  A control with a hold label acts on release (`tap`), one without acts on press (`ui/input.py`).
- **Menu.** `menus.MAIN` (`ui/menus.py`) has 14 rows; `Controller._row_<action>` runs one. Levels
  are in `menus.LEVELS`; THIS DAY (`_row_thisday`, `_thisday_choose`, `menus.thisday_rows`) is the
  closest model for a list of shows: `main_menu` rows, band name over `year · venue`.
- **Confirm.** `_confirm_choose` (`states.py:1807`) treats every confirm as one that stops the
  player: it gives up the tour and emits `save` and `halt`. A confirm that must leave the music
  alone needs its own branch.
- **Playing a show.** `App._do_play` (`ui/app.py:699`) reads `archive.tape_dates[iso]` and picks a
  tape (`_pick`, `:726`); it knows only the chosen bands. `on_playing` (`states.py:370`) sets the
  Dial's date to the show's, and `_is_current_load` (`:363`) matches a report by date and
  `shownum` or tape row. A `Snapshot` (`ui/adapters.py:32`) holds only the chosen bands.
- **Tape objects.** `GDTape(dbpath, raw_json, set_data, collection_list)` (`Archivary.py:2309`) is
  built from the archive.org id record; the raw record is not kept on the tape. `PhishinTape`
  (`:1355`) likewise. `get_metadata` reads the item page from `meta_path` when cached, else the
  network, and caches it with a plain `open("w")` (`write_metadata`, `:2509`), so a power cut can
  leave a broken cache file.
- **Jack.** `GDPlayer.create_playlist` (`GD.py:171`) loads one URL per track from
  `GD.extract_urls` (`:90`): the first playable format, Ogg or MP3 (`PLAY_LOSSLESS` is off). The
  playlist is fixed when the show loads. Set breaks are `file://` silence tracks.
- **Sonos.** `sonos.show_urls` (`sonos.py:278`) picks FLAC when every track has it and the headers
  pass, else MP3/Ogg; tracks with no web address (set breaks) are left out. The player finds its
  place in the room's queue by the **file name at the end of each address** (`_queued_name`,
  `_judge` `:752`), and takes the MIME type and song length from the address too (`_mime_type`,
  `_lengths_of`). `encode_url` encodes only archive.org addresses.
- **An HTTP server exists** for the Wi-Fi pages: `timemachine/wifi/web/server.py`. It has no
  byte-range support. Its `server_bind` avoids a host-name lookup that can stall.
- **Band switch.** Choosing another artist restarts the program (`_do_artist`, `app.py:792`), as
  do Restart and an update, so any copy in progress is cut.
- **File safety.** Unit 1 has lost files to power cuts. `optionsfile.update_options` and
  `adapters._write_state` show the house pattern: temp file, `fsync`, `os.replace`.
- **Stream-only tapes.** `GDTape.stream_only()` is true when `stream_only` is in the item's
  collections. Archive.org offers these Grateful Dead soundboards as streams only, at the band's
  request; the audience tapes may be downloaded
  (https://help.archive.org/help/the-grateful-dead-collection/). This repo is public.
- **Missing titles.** `GDTape.get_metadata` fills `orig_titles` and `orig_tracknums` in the same
  loop (`Archivary.py:2468-2487`) that calls `append_track` (`:2514`). A converted file listed
  before its original finds neither, so its title is None and later becomes "".
- **The card** is 32 GB. How much is free on unit 1 is not known.
- Mockup of the new screens, drawn with the repo's own functions: rulings 2 to 6 describe it in
  full; the picture itself is not in the repo.
- Decisions so far end at GZ-D-044 and D-646. Continue from the next free numbers.

## Rulings (settled; not memo choices)

1. **What a favorite is.** One band's show on one date. It remembers the tape: the one playing, or
   from the Dial the tape Select would play. One favorite per band and date.
2. **Hold YEAR saves it.** On the Dial (a date with a show), Playing and Paused, holding the Year
   knob saves the show; the label is `HOLD: SAVE SHOW`. On Playing and Paused it is the show that
   is loaded, on the Dial the show under the knobs (the band Select would play, when two bands
   share a date: the Dial's `shownum`). If it is already a favorite the label is
   `HOLD: REMOVE SHOW` and it asks first (ruling 6). The Year press on the Dial works as before,
   now on release. No other hold changes.
   - After a save: a notice for 2 s titled `FAVORITES`, message `Favorite added`, hint
     `Copying it to this box.` (ruling 8 has the stream-only hint), then back to the screen it
     came from. The music never stops or skips. Any control closes it.
3. **The heart.** A small solid heart (7x7 px, the band's accent) sits right after the band's name
   on the top row of the Dial, Playing, Paused, Stopped and End of show when that show is a
   favorite. The name is cut to leave it room; on the Dial the tape or band count keeps its place.
   Ambient, Travel and the Tapes list do not show it. A screen of a show that is not a favorite is
   pixel-equal to today.
4. **Menu row FAVORITES**, after RANDOM SHOW: value `12 shows`, `1 show`, or `Hold YEAR to save a
   show`. Never muted.
5. **The Favorites list** (new level, drawn with `main_menu`, title `Favorites`), rows in order:
   - `RANDOM FAVORITE` / `Surprise me`, only with 2 or more favorites. It plays any favorite
     except the one playing, with the same trip as RANDOM SHOW.
   - `SAVE THIS SHOW` or `REMOVE THIS SHOW`, value `5/8/1977 · Grateful Dead`, about the show of
     the screen the menu opened from, as ruling 2 picks it. Left out when there is no such show.
   - The favorites, newest saved first: the band's name over `5/8/1977 · <venue>`. While it is not
     fully copied the venue gives way to `Waiting to save`, `Saving 40%` or `Card is full`.
     The one now playing carries the dot (`current`).
   - `BACK`.
   The highlight starts on the first favorite, or the first row when there are none. Progress
   redraws the list at most once a second, never moves the highlight off its show, and redraws no
   other screen. Select on a favorite plays its saved tape through Travel; on the one playing it
   returns to it. Month, Stop, idle time-out and music buttons work as on THIS DAY.
6. **Removing asks.** `Remove it?`, note `Deletes the copy on this box.`, `CANCEL` first, then
   `REMOVE`. It never stops the music, saves nothing else and leaves tour mode alone. Cancel and
   Remove return to where it was asked from. The files are deleted only once no player has that
   show loaded: a show that is playing plays to its end after it is removed.
7. **Favorites of every band.** The list always shows all favorites, whatever Artist is chosen,
   and plays any of them **without changing the Artist or restarting**. A favorite also survives
   its item leaving the box's show lists, so it keeps what it needs to rebuild its tape (the id
   record, the item page).
   - When the show belongs to the chosen bands, all works as if picked on the Dial.
   - When it does not: Playing, skip, seek, pause, speaker switch, ambient and the heart work;
     the Dial is not moved to its date and shows now-playing as usual; its tape list is not
     offered; with Tour mode on it ends on End of show. After a restart the box opens the Dial as
     it does today for a saved date it does not know.
   - Playing a favorite's show from the Dial, THIS DAY, RANDOM SHOW or Tour mode plays its saved
     tape. A tape picked from the Tapes list still plays that tape.
8. **The copy.**
   - Same files the headphone jack streams (Ogg or MP3), one per track, never FLAC: a 32 GB card
     holds far more shows that way. Set breaks need no file.
   - Under `~/.gizzstream/favorites/`: never in the repo folder, untouched by updates and band
     switches. The index and each finished file are written the safe way (temp, `fsync`, rename).
     A broken index is set aside, not overwritten, and never stops the box from starting.
   - One background thread, one file at a time, one show at a time in the order saved. It never
     blocks ui-player, ui-app or the screen, holds `archive_lock` for no network call, and streams
     to disk in small pieces. A file counts only when its length matches what the server said.
     Lost network: try again with growing waits, up to 10 minutes. Cut by a restart: goes on at
     the next start, keeping whole files.
   - Always leave 2 GB free on the card. A show that would go under stays a favorite, reads
     `Card is full`, streams as normal, and is tried again after a favorite is removed or at the
     next start.
   - **Stream-only tapes are not copied** (see the facts). The favorite stays that tape. The copy
     made for offline is the best tape of the same band and date that is not stream-only, by the
     box's own ranking; the save hint then reads `Copying an audience tape for offline.` when
     that tape is an audience recording, else `Copying another tape for offline.` With no such
     tape: hint `This one streams only.` and the list row reads `Streams only`.
9. **Playing from the copy.**
   - *Jack:* a track whose file is saved plays from the card, always; any other track streams.
     Saving a show that is playing changes nothing until it is next loaded.
   - *Sonos:* streams from archive.org as today, FLAC included. When archive.org does not answer
     within about 5 s as the show loads, and the show is fully saved, the room gets the saved
     files from the box over the home network instead.
   - *Stream-only favorites:* when archive.org does not answer and the offline tape is fully
     saved, that tape plays, with its own titles, on the jack and on Sonos.
   - The rest of the app sees a normal show: titles, counts, skip, seek, song length, progress bar
     on Sonos, end of show, speaker switch. One log line says which source was used
     (`favorites: playing <identifier> from the card` / `... from archive.org`).
   - A saved show plays with no internet even if the item's cached page is missing or broken.
10. **Serving the files.** A small read-only server for Sonos only: GET and HEAD, byte ranges
    (206), the right MIME type and length, only finished files of favorites by an exact match, no
    folder listing, no other path, nothing logged per request. Each address ends in the original
    file name (see the Sonos fact). It starts the first time a room needs it, not on port 80 or
    9090, on the address by which the box reaches that room. If it cannot start, the load fails as
    a failed load does today.
11. **Missing title.** `get_metadata` first reads titles and track numbers from every original,
    then appends tracks in a second pass over the same list in the same order. Track lists, order
    and files are unchanged for tapes that work today. The same tape listed original-first and
    copy-first gives the same titles, numbers and order: test one FLAC tape and one MP3-only tape.
    Close open finding 43 of `artists-fixes`.
12. **Known limit, on purpose.** A box that starts with no network at all still goes to Wi-Fi
    setup. Favorites need the box to have reached the Dial, so a home network with no internet is
    fine. Do not change the boot.
13. **Reference pictures.** New: Playing and Dial with a heart (one long band name each, and one
    Dial with a tape count), the Favorites list (saved, saving, card full, streams only, empty),
    the added notice, the remove question. Only the main menu pictures (`S10a`, `S10b`, `S10c`)
    may change, for the 15th row. All others stay byte-equal.
14. **Docs.** `docs/UI.md` gets a Favorites section: how to use it, where files are, how to clear
    them all (needed when a card is cloned for someone else), the 2 GB rule and stream-only rule.
    Update `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/CONTEXT.md` and
    `agents/IMPLEMENTATION.md` where they go stale.
15. **When auto mode denies a step,** follow Mason's rule as written: a denied scripted file change
    is made once with Edit or Write and reported; any other denial is final, so stop and report.

No other behaviour changes.

## Owner setup before the build

None. `start.sh` returns the Mac to `main`.

## Work (paths the build may touch)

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

`timemachine/favorites.py` is the suggested home of the store, the copier and the file server; the
architect may place them under `timemachine/ui/` instead. No large file is expected.

## Validation

- `Close limit: expected to exceed; Close cites the validator's run (R5).` The suite is over 7,300
  tests and past 240 s.
- **After-merge checks:** none.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML; passes only if
  `test/test_favorites.py` ran and nothing failed (planted pass). No outside network: a local fake
  server stands in for archive.org and the tests fetch from the box's file server on localhost.
  Cover at least: save, remove and labels from each screen and with two bands on a date; the heart
  on and off, and pixel equality when off; list order, rows and highlight under progress;
  remove-while-playing keeps the files until the show is unloaded, on the jack and Sonos; a confirm
  that does not stop the music; a favorite of a band not chosen through every item of ruling 7;
  the copier cut mid-file, short file, 404, lost network, restart, full card; broken index and
  broken item page; stream-only with and without a second tape; jack mix of saved and streamed
  tracks; Sonos online, offline and not fully saved; the queue lookup, MIME type and length with
  the box's own addresses; byte ranges and refused paths; the title fix.
- **Owner-run (human) checks** on unit 1, on the build branch. Deploy:
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/favorites && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/favorites";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone | Headphones or speaker on the jack |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | no | no | no |
  | H2 | yes | yes | no | no | yes |
  | H3 | yes | yes | no | no | no |
  | H4 | no | yes | no | no | no |
  | H5 | no | yes | no | no | no |

  - **H1 (save and copy):** play a King Gizzard show and hold YEAR. The music does not skip, the
    heart appears, Menu > Favorites shows `Saving n%` climbing. Restart from the menu part way:
    the copy goes on and ends with the venue in the row.
  - **H2 (offline on the jack):** REPORT gives one command that blocks archive.org on the box
    (an `/etc/hosts` line) and one that undoes it. Blocked: the favorite plays on the jack, skip
    and seek work.
  - **H3 (offline on Sonos):** still blocked, the same favorite plays in the Sonos room with
    titles, progress bar and skip. Undo the block; loaded again, it streams from archive.org.
  - **H4 (another band):** with Artist King Gizzard chosen, a Grateful Dead favorite saved
    earlier plays from the list with no restart; turning a date knob opens the King Gizzard Dial.
    Random favorite plays one of the others.
  - **H5 (remove):** remove a favorite while it plays: CANCEL is first, the music goes on after
    REMOVE, the heart and the row are gone.
  - Send `record favorites all pass`, or `record favorites Hn fail` first for any that failed.
    Merge with a merge commit when Close says `pr: <url> ready`, then
    `git push origin origin/main:stable`, and return the box to `stable`.

## Brief's list (answer each in REPORT.md, in this order)

1. How a favorite is stored on the card, and what happens after a power cut mid-copy.
2. Every way a show starts, and which tape it plays when the show is a favorite.
3. How the box decides archive.org is not answering, and how long that adds to a normal load.
4. How a favorite of a band not chosen plays, and what the Dial does after it.
5. The file server: port, address, what it refuses.
6. Typical size of a saved show, from the item pages in the test fixtures, and how many fit in 20 GB.
7. The title fix, and the proof that today's track lists did not change.
8. Reference pictures added and changed.
9. Commands: block and unblock archive.org for H2 and H3, show free space, clear all favorites,
   deploy, return to `stable`.
