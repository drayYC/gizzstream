# CODEMAP

Purpose: where every folder and file is, with a few words on each.
Style: one header per folder: path, number of tracked files below it, description. Subfolders are one header level deeper. Immediate files only. Rebuild it from `git ls-files` when files move.

## . (1333) root

- `setup.py`: package, dependencies, console commands
- `requirements.txt`: development dependencies
- `requirements.lock.txt`: upstream lock file, stale
- `tox.ini`, `.pre-commit-config.yaml`, `.style.yapf`, `.gitignore`: tool settings
- `README.md`: upstream readme, partly stale, with three pictures of the new screen
- `DEVELOP.md`: development setup and how to run tests
- `LICENSE`: GPL-3.0
- `update_cloud_meta.py`, `update_cloud_meta.sh`: upload show lists to Google Cloud Storage
- `setbreaks.q`: upstream kdb+/q script that builds `set_breaks.csv`

## timemachine/ (157) the device program

- `main.py`: command entry; limits the memory pools first, loads options, picks the app module and, for `livemusic`, the screen (`config.pick_ui`)
- `memory.py`: limits the C library's memory pools to two as the program starts; standard library only
- `livemusic.py`: the main app; buttons, menus, event loop
- `m78rpm.py`: the 78 rpm records version of the app
- `Archivary.py`: shows, tapes, tracks; archive.org, phish.in, local, Plex; the tape pick and the id refresh
- `artists.py`: the shipped artist list (`metadata/artists.json`) and the rules that keep or leave out an archive.org item; standard library only; reads nothing at import
- `showdata.py`: recording kind, ranking, stars, venue line (`title_place` takes it from a title when nothing else gives one) and track-title cleaning; standard library only
- `favorites.py`: favorites of the new screen: the store on the card, the tapes built from a saved page, the copier, the check of archive.org and the file server for a room
- `GD.py`: mpv player for the box's own output
- `sonos.py`: Sonos rooms and the Sonos player
- `controls.py`: knobs, buttons, classic screen, date reader, state
- `config.py`: options file, play states, pin numbers
- `utils.py`: OS, board, network and USB helpers
- `updater.py`: updates the box from the `stable` branch, goes back if the new version fails; standard library only
- `calibrate.py`: first-boot knob, screen and sound setup
- `connect_network.py`: upstream on-device Wi-Fi setup, not adapted for Trixie (the new screen uses `wifi/`)
- `serve_options.py`: options web page, port 9090
- `bluetoothctl.py`: wrapper around `bluetoothctl`
- `testcontrols.py`, `testplayer.py`, `test78.py`: manual hardware scripts, not pytest
- `.latest_tag`: version number
- `__init__.py`: empty

### timemachine/ui/ (24) the new UI: engine, input model, screens, renderer, the app and the menus; classic uses only the press guard in `input.py` and `screen_flags` in `display.py`

- `viz.py`: engine core; random stream, palettes and color styles, geometry, panel conversion
- `input.py`: input model, GPIO adapter and press guard; standard library only
- `theme.py`: colors, band table, era palettes, fonts, date format
- `scenes.py`: 28 art scenes, each band's list, and the rules for the next ambient scene
- `artpack.py`: reads band art (the owner's, then the built-in); read only; reads nothing at import; `peek`, `inspect` and `preview` serve the overlay and `tools/art_pack.py`
- `overlay.py`: the band's stencil and parade over an ambient scene, the 80 s clock and the fade tables
- `records.py`: record art, the zoomed record and their cache
- `text.py`: one-line text, fitting, chips, title cleaning (through `showdata`), tape rows
- `screens.py`: every screen as a pure function; `ShowView` and `RowView`
- `display.py`: the panel (block pushes, the backlight, the screen flags); standard library only on import
- `render.py`: the renderer; draws and picks the frame rate on one thread, which in today's look also pushes and fades the light
- `push.py`: the paper look's way of sending; `PaperRenderer` draws while the thread `ui-push` sends whole pictures
- `paper.py`: the paper look's screens: `Front` between the app and the renderer, `Scene` on the render thread, and the jobs that make things ahead
- `paper_art.py`: which scenes the paper look's full-screen art may show and in what order, and the stops of the drive; pure but for the venues it is told
- `paper_lists.py`: the paper look's lists, questions, messages, Volume, Info, the Wi-Fi code and Collecting shows, and the words of the messages
- `anim.py`: the requests the renderer takes (`Boot`, `Spin`, `Travel`, `Ambient` and the rest) and their animations
- `app.py`: the program for `UI: gizz`; the threads and the wiring to the board, archive, players and updater
- `states.py`: the screen state machine (`Controller`); pure
- `menus.py`: the menu rows and moves (`Menus`), built by `Controller`; pure, no `states` import
- `optionsfile.py`: `update_options`, which changes keys in the options file and keeps the rest; standard library only
- `adapters.py`: date logic, archive and player adapters, saved state, the updater's lock
- `settings.py`: `~/.gizzstream/ui.json` and the band overrides
- `prebuild.py`: the transitions built ahead as panel bytes, and the next ambient scene and the band's art pack made ahead, on their own thread
- `__init__.py`: docstring only

#### timemachine/ui/art/ (27) built-in band drawings

- `<Collection>/`: one folder each for `BillyStrings`, `GratefulDead`, `KingGizzardAndTheLizardWizard`, `Phish` and `WidespreadPanic`, with a `pack.json` and PNG files; no Python

#### timemachine/ui/papermoon/ (29) the drawing code of the paper look; `paper.py` calls it, only with `look` `paper`

- `core.py`, `letters.py`, `paper.py`, `looks.py`, `motion.py`, `cuts.py`: the base: panel size, type, cut paper, band colors, movement
- `playing.py`, `dial.py`, `trip.py`, `night.py`, `lists.py`, `messages.py`, `standing.py`, `words.py`: screens and their words
- `program.py`, `rose.py`, `gallery.py`, `favorites.py`, `shirt.py`, `record.py`, `liquid.py`, `sea.py`, `sky.py`, `road.py`, `sheets.py`, `places.py`, `works.py`: the full-screen pictures, the record and the favorite's postmark
- `adapter.py`: from the app's views to what the drawing code takes
- `__init__.py`: docstring only

### timemachine/wifi/ (5) Wi-Fi setup for the new screen; the UI imports it only in `ui/app.py`

- `nm.py`: the `nmcli` adapter (`Nmcli`, `NmError`, the profile, saved and network records, `valid_ssid`)
- `backup.py`: `wifi-backup.json`, up to 5 networks, written atomically with mode 0600
- `qr.py`: the join text and the QR matrix; the only `segno` import
- `setup.py`: the setup machine (`Setup`): health check, restore, 90 s wait, hotspot, join, retry, leave; its own thread
- `__init__.py`: docstring only

#### timemachine/wifi/web/ (5) the phone pages served over the setup hotspot

- `router.py`: paths to handlers; anything else redirects to the box
- `layout.py`: one HTML document with inline CSS; the fixed colors of the paper look
- `server.py`: `PageServer`, a threaded HTTP server with a size cap and a socket timeout
- `setup.py`: the Wi-Fi setup page (`register(router, machine)`); `PAGES` in `__init__.py` lists the pages
- `__init__.py`: `PAGES` and `make_server`

### timemachine/bin/ (14) services and device scripts

- `timemachine.service`, `calibrate.service`, `connect_network.service`, `serve_options.service`, `update.service`, `pulseaudio.service`: upstream systemd units
- `services.sh`: installs the upstream units
- `update.sh`: updates a device from upstream
- `make_image.sh`: builds an upstream SD card image
- `calibrate.sh`: runs calibration at boot
- `board_version.sh`: reports board version 1 or 2

#### timemachine/bin/trixie/ (3) the services used on Trixie

- `install_service.sh`: writes the password-free sudo rule, installs `dnsmasq-base` and the Wi-Fi polkit and dnsmasq files, fills in user and venv, installs both units
- `timemachine.service`: unit template (with `AmbientCapabilities=CAP_NET_BIND_SERVICE` for the setup page on port 80)
- `gizzstream-update.service`: unit template for the update; never enabled

### timemachine/fonts/ (21)

- `LeagueGothic-Regular.ttf`, `Inter-Bold.otf`, `Inter-SemiBold.otf`, `Inter-Medium.otf`: new UI fonts
- `PaperMoonCut-Black.ttf`, `PaperMoonCut-Regular.ttf`, `SofiaSansCondensed-Bold.ttf`, `SofiaSansCondensed-850.ttf`, `SpecialGothicExpandedOne.ttf`, `SpecialGothicCondensedOne.ttf`: paper look fonts
- `__init__.py`: empty
- `ariallgt.ttf`, `DejaVuSansMono-Bold.ttf`, `FreeMono.ttf`: classic screen fonts
- `README.md`: font sources and licences
- `licenses/`: six OFL texts

### timemachine/metadata/ (9)

- `artists.json`: the artist list: id, name, years and how archive.org finds each artist
- `set_breaks.csv`: where sets break in each show
- `silence0.ogg`, `silence30.ogg`, `silence120.ogg`, `silence600.ogg`: silent tracks for breaks
- `timezones.txt`: time zone list; no code reads it
- Downloaded show lists (`<collection>_ids/`) also land here; git ignores them.

## test/ (276)

- `conftest.py`: hardware and mpv fakes (a block-pushing panel and a hand-moved clock among them), fixtures, opt-in rules
- `test_harness.py`: imports, screen, knobs, player on the fakes
- `test_harness_hooks.py`: the harness's own rules
- `test_sonos.py`, `test_sonos_buttons.py`, `test_sonos_extra.py`: Sonos player, menu, buttons
- `test_ui_engine.py`: pixel-exact checks of the UI engine
- `test_ui_input.py`: input model, GPIO adapter, press guard, classic wiring
- `test_ui_render.py`: the display, the renderer and every animation, on a fake clock and a fake panel
- `test_updater.py`: the updater on real git in temp folders, its units, the sudo rule and the installer, and the classic app's update screen
- `test_updater_texts.py`: the screen text of each update state
- `test_showdata.py`: kind, ranking, stars, venue line and title cleaning
- `test_artists_fixes.py`: the year knob over show-years, the venue from a title, MP3-only tapes, Couldn't play, the Collecting row, the freeze bound and the reference-picture hashes
- `test_artists.py`: the artist list, performer search, tag and filter, the tool, the Artist rows, names, start year, the years footer and the docs
- `test_best_tape.py`: the pick on real records, the venue, the id refresh and its rollback
- `test_best_tape_app.py`: the app's refresh thread, the Sonos wait, chips, Tapes rows and queue titles
- `test_art_packs.py`: the overlay against the design's reference, its clock, where it draws, the `art` key, `tools/art_pack.py` (`add`, `check`, `sheet`, `push` on an injected runner) and the overlay's speed
- `test_paper_engine.py`: the paper engine: today's look unchanged, the two threads, packed frames, the settings, `tools/ui_look.py`, the new drawing code and its pictures
- `test_paper_engine_edges.py`: the paper engine's edges, on the harness of `test_paper_engine.py`: the demo tour ends in today's picture, a resend under the hold bar, the light, the notice, `stop()` and its one timeout, the shutdown's last frame and the numbers in `stats()`
- `test_paper_stage.py`: the paper look's screens: the queue, each screen against its reference, the jobs, the hold bar, the line in the log and the docs
- `test_paper_lists.py`: the paper look's lists, questions and messages: the request data, its menu and Settings, the kept screen, failures and the tables in `docs/UI.md`
- `test_paper_scenes.py`: the paper look's art scenes: the drawings, who chooses and when, the jobs, the change between scenes, the slow ones, the owner's names, the art sheet and the docs
- `test_paper_scenes_long.py`: a long run of each art scene: what it holds does not grow
- `test_paper_release.py`: the paper look as the look a box shows: the default and the switch, the trial at start, the 60 s bound on a chosen show, the move to the jack, the phone page's colors and the docs
- `test_ui_screens.py`: the new screens against their reference pictures, title cleaning, the render tool, the classic line-break fix, long titles and empty bars
- `test_favorites.py`: favorites: store, copier, tapes, server, players, screens, menu, app and docs; every address is on `127.0.0.1`
- `test_box_memory.py`: the memory pools at start, the jack's stream cache, late sound, a speaker change during a load, and the docs
- `test_fix_pack_2.py`: the wait and the FLAC badge after a speaker change, the show on the screen chosen again, Stop and Play around a load, the end of a show on every screen, and the docs
- `ui_samples.py`: sample data, the call behind each reference, and the comparison the tests and the tool share
- `test_ui_app.py`: the app, the switch, the Sonos skip window, settings, pre-built frames and the import bound
- `test_ui_menus.py`: the menus (navigation, speaker switch, artist, info, update, power), saving, the default, skips, pre-built transitions and the classic menu
- `ui_fakes.py`: shared fakes (board and `Gpio`, recording renderer, blocking player, app clock, the menu rig); not a test file
- `test_wifi_nm.py`: the `nmcli` adapter, the backup file and the QR
- `test_wifi_web.py`: the phone page and its server, on `127.0.0.1:0`
- `test_wifi_setup.py`: the setup machine on a fake `nmcli` and a fake clock; secrets never leak
- `test_wifi_packaging.py`: `setup.py` packages, the `segno` pin, and the Wi-Fi doc strings
- `wifi_fakes.py`: `FakeNmcli` and `FakeMachine`; not a test file
- `test_archivary.py`: live archive tests; opt-in, uses network and `sudo`
- `fixtures/`: stored UI frames and the script that makes them; `favorites/` holds item pages of the favorites tests; `best_tape/` holds real archive.org records and track titles (`gizz-table.json`, `gd1977-05-08.json`, `titles.json`); `artists_fixes/` holds archive.org records, the title table, the golden track lists and the reference hashes of the artists-fixes tests; `artists_footer/` holds the top of two Dial pictures as they were before the new year bars; `paper_engine/` holds a copy of the earlier renderer
- `reference/papermoon/` (123): reference pictures of the paper look, `screens/` (111) and `anim/` (12 strips); `tools/papermoon/render.py` draws them
- `reference/ui/` (84): reference pictures of the new screens, `screens/` (78 screens) and `anim/` (6 strips); change them only with `tools/render_screens.py --update-references`

## tools/ (19)

- `artists.py`: shows the artist list and what an entry finds on archive.org (`list`, `check <id>`), run on the Mac; writes nothing
- `art_pack.py`: the owner's band-art tool, run on the Mac: `add` makes pack files from a picture, `check` lists problems, `sheet` draws a preview, `push` copies the folder to a box and restarts it
- `pi_bench.py`: times the UI engine on Mac or Pi, including the band art
- `render_screens.py`: renders every new screen, compares it with its reference, writes a contact sheet and difference pictures
- `ui_demo.py`: plays a tour of the new screen on the panel through the renderer and prints the timings of each animation, the frames skipped and how many were built ahead
- `ui_switch.py`: sets `UI` to `gizz` or `classic` in the options file, keeping every other key through `optionsfile.py`, and restarts the service
- `ui_look.py`: chooses the look in `ui.json` (`now` writes `look`, `paper` removes it) and sets `paper_fps`, keeping every other key, and restarts the service

### tools/papermoon/ (12) tools for the paper look's drawing code

- `render.py`, `samples.py`, `strips.py`: every screen and strip, drawn, compared or put on a contact sheet
- `check.py`: the words and the finished pictures of a show
- `soak.py`: looks for crashes and for pictures that differ between two draws
- `bench.py`: draw and send times on the machine it runs on
- `panel.py`: opens the panel and sends on a thread of its own, for `bench.py`
- `data/`: five JSON files of sample shows, bands, songs, venues and a QR code

## docs/ (12) documentation

- `CONTEXT.md`, `ARCHITECTURE.md`, `TECHSTACK.md`, `DEPENDENCIES.md`, `CODEMAP.md`, `ASSUMPTIONS.md`: workspace context
- `Trixie Setup.md`: device setup, pin map, gizzstream features
- `UI.md`: the new UI engine, the bands, scenes and era colors, how to add scenes, the app (screens, threads, settings), art packs and the bench
- `AddingArchives.md`: adding an artist to the list, and a new archive source
- `Building Pi Image.md`: upstream image steps, stale
- `front_panel.eps`, `front_panel.fig`: front panel drawing

## agents/ (3) agent notes

- `IMPLEMENTATION.md`: baseline and change log
- `MEMORY.md`: lessons from agent sessions
- `init-workspace-flow-state.md`: working notes of the workspace setup

## plans/ (838) Mason build records, one folder per feature

- `test-harness/` (10), `sonos/` (19), `sonos-length/` (12), `ui-engine/` (79), `ui-input/` (18), `updater/` (20), `ui-screens/` (20), `ui-render/` (19), `ui-app/` (22), `ui-menus/` (24), `ui-polish/` (13), `wifi-setup/` (20), `best-tape/` (23), `this-day/` (19), `show-end/` (11), `viz-scenes/` (82), `art-packs/` (20), `fix-pack/` (21), `artists/` (27), `artists-fixes/` (46), `favorites/` (30), `paper-engine/` (208), `paper-stage/` (24), `paper-lists/` (25), `paper-scenes/` (25): brief, spec, amendments, reviews, report, `validation/`
- `init-workspace/` (1): the spec for these context docs
- `ui-engine/design/` (63): the design package for all six UI builds; `SPEC.md`, reference code and pictures. Do not edit.
- `paper-engine/design/` (184): the design package of the paper look; `SPEC-OVERHAUL.md` holds `OV-1` to `OV-54`

## cloud_server/ (3)

- `app.py`: Flask API for show and track lookups
- `app.yaml`: App Engine settings
- `requirements.txt`: its dependencies

## .githooks/ (12)

- `pre-commit`: pre-commit stub, not active by default; the rest are git samples

## .mason/validation/ (2)

- `adapter`, `adapter.json`: lets Mason run validation plans here
