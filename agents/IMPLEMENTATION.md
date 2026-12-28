# IMPLEMENTATION

Purpose: the starting point of the code and what changed since, newest first.
Style: one header per change with its date; one or two lines, then a pointer to the report. Details stay in `plans/<feature>/`.

## Baseline (2026-12-12, before Mason)

Fork of `eichblatt/deadstream`, changed directly in commits with no build plan:

- Runs on Raspberry Pi OS Trixie with its own systemd service; show lists save across filesystems; the options file is created on first run.
- Artist menu, opened by pressing the Month knob; dates with no show are skipped.
- Button handlers run in their own threads, so a busy handler no longer freezes the knobs.

Next planned build: none recorded here. Open questions: `docs/ASSUMPTIONS.md`.

## Change log

### 2026-12-26 box-memory

The program limits the C library's memory pools to two before anything loads (`timemachine/memory.py`, `main.py`), and mpv's stream cache on the jack is limited to 64 MiB ahead and 16 MiB behind (`ui/app.py`). Sound that comes after "This show didn't load" goes to Playing, and a speaker change during a load starts the new show at its first track (`ui/states.py`, `app.py`). New tests in `test/test_box_memory.py`; they use fakes. Real mpv, a real Sonos room and the memory of the gift box are for the owner to check after the merge. Details: `plans/box-memory/` (decisions GZ-D-069 to GZ-D-072, D-654 to D-656).

### 2026-12-28 fix-pack-2

The screen now says what the box does. After a speaker change the jack counts as loading until its first sound, and the FLAC badge follows the speaker (`ui/app.py`, `ui/states.py`). The show on the screen, chosen again, is loaded again while another loads; Stop cancels a show that loads; after a cancelled or failed load Play/Pause loads the show on the screen; a show that ends by itself is marked ended on every screen. New tests in `test/test_fix_pack_2.py`; they use fakes. Real mpv, a real Sonos room and the box are for the owner to check after the merge. Details: `plans/fix-pack-2/` (decisions GZ-D-073 to GZ-D-078, D-657 to D-682).

### 2026-12-25 paper-release

A box now shows Paper Moon; `"look": "now"` in `ui.json` (`tools/ui_look.py now`) brings the earlier look back, and a trial at start falls back to it if the paper look cannot draw (`timemachine/ui/settings.py`, `app.py`, `paper.py`, `tools/ui_look.py`). A chosen show has 60 s to start, the flight says "Still loading" from 15 s and the Dial stays while it loads (`states.py`, `paper.py`). A switch from a room to the jack keeps the song and the place (`app.py`, `adapters.py`). The phone page takes the paper look's colors (`wifi/web/layout.py`). `docs/UI.md` describes the paper look as the look and today's under "The earlier look", and `README.md` has three pictures. New tests in `test/test_paper_release.py`. The owner's checks on a real box are still to do. Details: `plans/paper-release/REPORT.md` (decisions GZ-D-055, GZ-D-065 to GZ-D-068, D-652).

### 2026-12-24 paper-scenes

With `"look": "paper"` the full-screen art is now sixteen scenes of its own, not only the rose. `ui/paper_art.py` chooses them for a show and a song, `ui-prebuild` makes them behind what the controls need, and the record opens onto the next one. A scene that runs too slowly is left out until the next start, and the third turns the art off. A band's `scenes` and `cues` in `ui.json` take the names of either look, and `tools/art_pack.py sheet` draws the paper look unless given `--look now`. Today's look is unchanged, and the default stays `now`.

The owner's checks on a real box are still to do. Details: `plans/paper-scenes/` (decisions GZ-D-054, GZ-D-062 to GZ-D-064).

### 2026-12-24 paper-lists

With `"look": "paper"` every list, question and message is now drawn in the paper look, over a screen that is kept under it, and the menu has ten rows and a Settings level. Requests carry what they say as `data`; `ui/paper_lists.py` draws it, and a list that fails is shown in today's picture. Restart goes dark there, as Shut down does. Today's look is unchanged, and the default stays `now`.

The owner's checks on a real box are still to do. Details: `plans/paper-lists/` (decisions GZ-D-053, GZ-D-058 to GZ-D-061).

### 2026-12-24 paper-stage

With `"look": "paper"` the Dial, the flight, the landing, Playing and one full-screen picture (the rose) are now drawn in the paper look. `ui/paper.py` puts `Front` between the app and the renderer: it turns those posts into one request class, `Screen`, and queues a message for each, so no knob turn or landing is lost. `Scene` draws on `ui-renderer`, and `ui-prebuild` makes the slow things ahead. A screen keeps today's name. The renderer takes a request's own hold bar, `Static` takes `about` for the saving notice, a show carries its recording kind and whether it is saved, and the log gets one line a minute while the picture moves. Menus and messages keep today's look, and the default stays `now`.

The owner's checks on a real box are still to do. Details: `plans/paper-stage/` (decisions GZ-D-052, GZ-D-057).

### 2026-12-23 paper-engine

The engine for a new look, "Paper Moon". `"look": "paper"` in `ui.json` (default `now`; `tools/ui_look.py`) runs `ui/push.py`: `ui-renderer` draws into memory and a second thread, `ui-push`, sends whole pictures, at up to `paper_fps` (30). A frame can carry a finished RGB565 picture, `ui.json` bands take `gel`, `tools/ui_demo.py --look paper` plays the tour that way, and `timemachine/ui/papermoon/`, its fonts, `tools/papermoon/` and `test/reference/papermoon/` hold the drawing code, its tools and pictures (GZ-D-047 to GZ-D-051). No screen of the new look is shown yet, and today's look sends what it sent before (`test/test_paper_engine.py`).

The owner's checks on a real box are still to do. Details: `plans/paper-engine/` (decisions GZ-D-047 to GZ-D-051).

### 2026-12-23 favorites

Favorites on the new screen (`timemachine/favorites.py`, `ui/app.py`, `states.py`, `menus.py`, `screens.py`, `Archivary.py`, `GD.py`, `sonos.py`). Holding YEAR saves or removes a show, Menu > FAVORITES lists and plays them, and a heart marks them. Each is copied to `~/.gizzstream/favorites/` with 2 GB kept free: MP3, or Ogg for a track with no MP3 (GZ-D-045); a stream-only tape is never copied, another tape of the date is. The box plays the card's files itself, and serves them to a Sonos room only when archive.org does not answer. One module (D-647), identity carried by the band (D-648), a tape object of its own per favorite (D-649), a 5 s check of archive.org (D-650), a file server on a system port with random paths (D-651). A title that is `None` now counts as missing and the page cache is written safely (GZ-D-046); this closes open finding 43 of artists-fixes. The owner's checks on a real box are still to do. Details: `plans/favorites/` (decisions GZ-D-045, GZ-D-046, D-647 to D-651).

### 2026-12-20 artists-fixes

Fixed what the owner found on unit 1 after `artists` (`timemachine/Archivary.py`, `showdata.py`, `tools/artists.py`, `timemachine/ui/states.py`, `screens.py`, `anim.py`, `app.py`, `adapters.py`). The Year knob moves over the years with a recording, and an empty date of a one-band Dial keeps that band's bars, name and dots (D-641). A date with no set data and no scraped venue takes its venue line from the title (`showdata.title_place`); `title` is now stored, so the lists are marked `fields-v3` and each is refreshed once (D-642; **classic text changes too**; `fields-v2` stays in the history above). MP3-only archive.org tapes now get tracks, only on items with no lossless original, so FLAC tapes stay as they were (D-643). Collecting steps one band every 0.15 s, shows a window of 7 from 9 bands, counts pages of 1,000 records, counts Phish as band 1 and has no crossfade in (D-644; S03b and S03c are new, S18 is redrawn); the load no longer freezes the screen. Couldn't play gets a new hint, and Stop and Month leave it (D-645). `map_track` follows a repeated title by its place among the repeats (D-646). `tools/artists.py check` prints each item's venue line. The owner's checks on a real box are still to do. Details: `plans/artists-fixes/` (decisions D-641 to D-646).

### 2026-12-20 artists

Added one shipped artist list, `timemachine/metadata/artists.json` (26 entries), read by the new `timemachine/artists.py` (D-638): the first eight artists, Allman Brothers Band, Jerry Garcia Band, Osees and fifteen more. An entry is found by collection, by phish.in or by performer name. Performer artists download with `creator:(...) AND mediatype:(etree OR audio)` (D-639, `Archivary.py`); only wanted recordings are stored, each tagged with the artist's id, and the same filter runs when a folder loads, so `skip` and `years` act at the next start. Set breaks match `Jerry Garcia Band` with its spaces removed. The Artist menu, ALL BANDS, names, years and the 1960 start year come from the list (D-640, `ui/app.py`, `theme.py`, `states.py`). The Dial's year bars are dimmer and shorter, with an amber triangle and bar on the chosen year; the span grows only to years with a recording (GZ-D-044, `screens.py`); nine reference pictures were redrawn. New `tools/artists.py` (`list`, `check <id>`) shows what an entry finds and writes nothing. The owner's checks on a real box are still to do. Details: `plans/artists/` (decisions GZ-D-044, D-638 to D-640).

### 2026-12-18 fix-pack

Fixed seven bugs found on unit 1 (`timemachine/ui/adapters.py`, `states.py`, `app.py`, `screens.py`, `scenes.py`, `timemachine/sonos.py`). Jack skip: `PlayerAdapter.jump_to` sets `playlist-pos` and returns, so the new track no longer restarts after about 3 s and `ui-player` is not held for 5 s; a paused box stays paused by design, and how the real player behaves there is not verified yet. Startup: Loading or Collecting stays until the saved date's facts are read or 3 s pass, and late facts redraw a settled Dial (a refresh during the wait can still show "Venue unknown" until the venue is read again). With more than one band the year footer is one footer for every date (all bands' shows per year, neutral bars); a date with two bands reads `N BANDS` and Select opens the new band list S24 (`bandpick`). Wallpaper dots of `roses` and `flash` are drawn through the tile's wrap loop, so no dot is cut at a seam. Sonos: the screen's titles are the room's queued tracks after a load and after a switch, so a set break no longer puts the count one track behind; a hold of FFwd acts at most 2 s after a skip, goes on across a track end, and every step that sends no seek logs `sonos fseek: <outcome>` (the position estimate does not see a pause made in the Sonos app). Three new references (`S04g`, `S04h`, `S24a`): 68 screens and 6 strips. The existing `S20b-ambient-title` had been saved with cut dots and was replaced with the owner's approval. `GD.py` and the classic screen are unchanged. The owner's checks on a real box are still to do. Details: `plans/fix-pack/` (decisions D-635 to D-637: S24's title is `Bands`; a hold step deferred while the room lags is added to the 2 s seek; a sent hold seek logs at DEBUG).

### 2026-12-17 art-packs

Added the band's own art over ambient scenes (`timemachine/ui/overlay.py`, new; `screens.py`, `anim.py`, `prebuild.py`, `app.py`, `settings.py`, `artpack.py`): a stencil that fades in at 10 s, holds to 38 s and fades out at 40 s, and a parade from 44 s to 78 s, on an 80 s clock from when the scene comes on screen. Packs and fade tables are made only on `ui-prebuild` (`ArtWarm`, `SceneWarm`), so no render frame pays for them; a pack not yet ready gives that visit no overlay. `ui.json` gains `art` (default true; `false` turns stencils and parades off, never written by the app unless the file has it). New `tools/art_pack.py` (`add`, `check`, `sheet`, `push`) runs on the Mac and puts a pack on a box with `rsync --delete` into `.gizzstream/art/` only, then restarts the service; `tools/pi_bench.py` prints four more lines. No reference picture changes. The owner's checks on a real box are still to do. Details: `plans/art-packs/` (decisions D-626 to D-634).

### 2026-12-17 show-end

Fixed the end of a show on the jack in the new screen (`timemachine/ui/states.py`, `adapters.py`, `app.py`, `menus.py`): mpv reports -1, not `None`, so the show never ended. `Controller.on_player_idle()` now ends it when the last track was playing and nothing is loading, jumping or switching; Play after the end restarts the show, and the saved track is `null`. Waits for the jack are bounded to 10 s (`PLAY_WAIT`), and a slow load shows Playing only once sound starts. THIS DAY rows (S22) show the band as the name and `<year> · <venue>` as the value; `S22a` and `S22b` regenerated. `GD.py`, Sonos and classic are unchanged. The owner's checks on a real box are still to do. Details: `plans/show-end/` (decision GZ-D-029, D-517 to D-543).

### 2026-12-17 viz-scenes

Added 19 art scenes to the new screen (28 in all; the original nine are untouched), new scene lists for five bands, new Billy Strings and Widespread Panic colors, and a palette for each era of the Grateful Dead and King Gizzard (`timemachine/ui/scenes.py`, `viz.py`, `theme.py`, `records.py`, `screens.py`, `settings.py`). A show's home scene is never a mostly-black one. Ambient now picks its next scene by track title, track position and a deep list after 9 minutes, and never melts to the scene on screen; `ui.json` bands gain `eras` and `cues`. The next scene is made ahead on `ui-prebuild` (`SceneWarm`), so no render frame pays for it (`anim.py`, `prebuild.py`, `app.py`, `states.py`). New `artpack.py` and `timemachine/ui/art/` give `roses`, `flash` and `dvd` the band's own art: the owner's, read only from `~/.gizzstream/art`, then built-in original drawings. Several record and ambient pictures change by design. The owner's checks on a real box are still to do. Details: `plans/viz-scenes/` (decisions GZ-D-030 to GZ-D-042).

### 2026-12-17 this-day

Added three rows to the new screen's menu (`timemachine/ui/menus.py`, `states.py`, `screens.py`, `adapters.py`, `app.py`, `settings.py`): THIS DAY lists the shows on today's month and day (S22) and plays the one chosen; TOUR MODE (`ui.json` `tour`, default off) plays the band's next show when one ends; VOLUME (S23, jack only) sets the jack's mpv volume from `ui-menu` and saves `VOLUME` in `etree_state.json`. `save_state` now holds the new `STATE_LOCK`. New references `S22a`, `S22b`, `S23a`, `S23b`; `S10a`-`S10c` regenerated (14 rows). The owner's checks on a real box are still to do. Details: `plans/this-day/` (decisions GZ-D-028, D-442 to D-505).

### 2026-12-16 best-tape

Changed how the box picks the tape for a date (`timemachine/showdata.py`, new): soundboard and matrix recordings first, then FM, audience and unknown, then webcast, and inside a tier a star rating weighed against a fixed 3.5 so one lone review cannot win; a lower kind with 3 or more reviews a full point above goes first. **Classic gets the new pick too**, through `Archivary.py`, and shows one cleaned venue line per date (never the identifier). The new screen's Tapes rows show the kind and 5 drawn stars with the review count (new references `S08b`-`S08d`); the chips read `SBD` or `MTX` by kind and `FLAC` only when Sonos was sent FLAC; track titles are cleaned on screen and in the Sonos queue. Once per boot the new screen refreshes the downloaded show lists in the background (`<Collection>_ids`, marker `fields-v2`): the old lists stay unless the new ones pass the checks, and the swap waits while a show plays. With a saved Sonos room the new screen waits for the network and tries 3 times before it falls back to the jack. The owner's checks on a real box are still to do. Details: `plans/best-tape/`.

### 2026-12-16 wifi-setup

Added Wi-Fi setup for the new screen (`timemachine/wifi/`, `segno==1.6.6`): with no network after 90 s the box makes an open hotspot `TimeMachine-XXXX` with a QR code and a phone page; every 5 minutes it quietly tries its saved network; networks are backed up in `~/.gizzstream/wifi-backup.json` and put back if NetworkManager loses them. A WI-FI menu row (after INFO) starts it by hand. Setup never runs beside an Ethernet cable. `install_service.sh` must be run once more on every box (`dnsmasq-base`, a polkit rule, a dnsmasq file); the unit gains `CAP_NET_BIND_SERVICE`. The classic screen has none. The owner's H1-H7 checks on a real box are still to do. Details: `plans/wifi-setup/`.

### 2026-12-15 ui-menus

Added the new screen's menus (`timemachine/ui/menus.py`, a `ui-menu` worker, `optionsfile.py` for saving options): Artist, Speaker (switched live, no restart), Random show, Tapes, Visuals, Info, Update, Restart, Shut down. Music keeps playing in a menu. **Both boxes now run the new screen by default** (no `UI` key means `gizz`; `classic` stays a choice), and **classic no longer pauses** while its menu is open and its Speaker and Artist choices survive a failing `stop()`. Quick skips use a 0.6 s coalesce and a 4 s window; transitions are built ahead at the Dial and at Playing start; options and saved state are written by temp file and rename. The owner's checks on a real box are still to do.
Report: `plans/ui-menus/REPORT.md`

### 2026-12-14 ui-app

Added the new screen's program (`timemachine/ui/app.py`, `states.py`, `adapters.py`, `settings.py`, `prebuild.py`) and the option `UI`: `gizz` runs it, `classic` stays the default. `tools/ui_switch.py gizz|classic` flips the key and restarts the service. Also: `jump_to` on both players, a skip trust window and `progress()` in `sonos.py` (**classic Sonos quick skips change too**), an optional progress callback in `Archivary`, `with_screen` on the board, record transitions built ahead, a frame-rate tier per animation, a cheaper panel conversion and brightness 0.65. No menus yet: the Month press shows a notice, and updating a `gizz` box is over SSH. The owner's checks on a real box are still to do.
Report: `plans/ui-app/REPORT.md`

### 2026-12-14 ui-render

Added the panel driver, the drawing thread and every animation of the new design (`timemachine/ui/display.py`, `render.py`, `anim.py`), and `tools/ui_demo.py`. The app does not use them yet, so the box looks the same. `install_service.sh` now writes a sudo rule for five commands, so the updater, Restart and Shutdown need no password: **run the installer once on each box after the release.** The owner's checks on a real box are still to do. For `ui-app`: any post ends the hold bar, so post no progress while a button is held.
Report: `plans/ui-render/REPORT.md`

### 2026-12-14 ui-screens

Added every screen of the new design as pure drawing functions (`timemachine/ui/screens.py`, `text.py`), their reference pictures in `test/reference/ui/`, and `tools/render_screens.py`. Nothing calls them yet, so the box looks the same. One classic file changed: `controls.py` measures text with line breaks without crashing when Pillow's `raqm` layout is on. For `ui-app`: three small test gaps are listed in `plans/ui-screens/review-findings-tests.md`.
Report: `plans/ui-screens/REPORT.md`

### 2026-12-13 updater

Added `timemachine/updater.py`, the command `gizzstream-update` and `gizzstream-update.service`. Menu > Update code and the Stop hold now work on Trixie: the box follows the branch `stable`, goes back by itself if the new version fails, and repairs a cut-off update at the next start. If the main loop fails, the program exits non-zero so systemd restarts it. Each box needs this build once by hand. The owner's checks on a real box are still to do.
Report: `plans/updater/REPORT.md`

### 2026-12-13 ui-input (PR #4)

Added `timemachine/ui/input.py`: the input model, the board adapter and the press guard. On the box now: a 30 ms debounce on every button, a second press within 120 ms is ignored, and holding Month no longer starts 78 rpm mode. The owner's checks on a real box are still to do. For `ui-app`: the classic knob `when_rotated` lines must not stay connected beside `GpioInput`.
Report: `plans/ui-input/REPORT.md`

### 2026-12-13 ui-engine (PR #3)

Added `timemachine/ui/` (art engine, nine scenes, record art), new fonts, the numpy requirement, `tools/pi_bench.py` and `docs/UI.md`. No change to what the box does. The owner has checked it on a real box.
Report: `plans/ui-engine/REPORT.md`

### 2026-12-13 sonos (PR #2)

Added `timemachine/sonos.py`, the Speaker menu and the `SONOS_SPEAKER` option. With no room set, the box plays as before. The owner has checked it on a real box.
Report: `plans/sonos/REPORT.md`

### 2026-12-13 test-harness (PR #1)

Added the pytest harness with hardware and mpv fakes, and test steps in `DEVELOP.md`. No program file changed.
Report: `plans/test-harness/REPORT.md`
