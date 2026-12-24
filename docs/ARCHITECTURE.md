# ARCHITECTURE

Purpose: how the device program works and what breaks if you change it carelessly.
Style: technical only, short bullets, function names over line numbers. Files are listed in `docs/CODEMAP.md`, versions in `docs/TECHSTACK.md`, words in `docs/CONTEXT.md`. Source wins over this file.

## Shape

- One Python process on the Pi, started by systemd (`timemachine/bin/trixie/`). Console command `timemachine` runs `main.main`.
- `main.py` picks the app with `config.pick_ui`: by the `MODULE` option (`livemusic.py` normal, or `m78rpm.py` for 78 rpm), and for `livemusic` by the `UI` option too. No `UI` key, or `gizz`, starts `ui/app.py`; `classic` or any other value starts `livemusic.py` (an unknown value logs a warning). The apps are separate copies of similar code. `m78rpm.py` is not maintained, so fixes to `livemusic.py` need not be copied to it.
- `livemusic.py` joins three parts: `controls.py` (hardware, screen, dates), `Archivary.py` (shows), and a player (`GD.py` or `sonos.py`).
- `ui/app.py` joins the same three parts for the new screen. It builds the board with `with_screen=False`, so there is no classic screen and no backlight `LED`.
- `tools/artists.py` runs on the owner's Mac: `list` shows the shipped artist list, `check <id>` asks archive.org what an entry finds and says why each item is kept or left out. It writes nothing and loads `timemachine/artists.py` by file path.
- `tools/ui_switch.py` sets `UI` in the options file and restarts the service. It does not import the package.
- `tools/ui_look.py` sets `look` (and `paper_fps`) in `ui.json` and restarts the service. It does not import the package. `tools/papermoon/` draws, checks and times the paper look's drawing code.
- `tools/art_pack.py` runs on the owner's Mac, not on the box: it makes, checks and previews band art packs, and `push` copies them to a box's `~/.gizzstream/art/` and restarts the service. It imports the package only inside functions. `tools/pi_bench.py` times the engine, the art overlay included.
- Separate commands, not part of the running app: `serve_options`, `calibrate`, `connect_network`.
- `cloud_server/` and `update_cloud_meta.py` are upstream server code, not maintained. The device does not import them.
- Boxes follow the `stable` branch, which the owner moves forward from `main` by hand. See Updates.

## Startup

1. Importing `main.py` parses arguments, loads the options file, and rewrites it.
2. `config.load_options` sets the time zone and runs two `sudo` LED commands (not on Ubuntu).
3. Importing `livemusic.py` **is** the program start. In order: board and screen, date range, `Archivary`, player, player observers, knobs, date reader, `controls.state`, button callbacks, "Powered by" screen, lock and event loop thread object.
4. `livemusic.main` restores the saved state. It starts `Archivary_Updater` only if `AUTO_UPDATE_ARCHIVE` or `UPDATE_COLLECTIONS` is set.
5. `event_loop` runs on the main thread until the program ends or an error in it restarts the program. With debug on, it runs in its own thread instead.

With `UI` `gizz`, step 3 imports `ui/app.py` instead, and `app.main(parms)` runs the program. Importing it builds nothing.

1. Read `ui.json`, hand the band overrides to `theme`, hand the artist list's names and years to `theme.set_listed`, build the board with `mdy_bounds=None` and `with_screen=False`, build `Display` (brightness from the settings), `Renderer` and `Builder`. Start the renderer, then the app threads. The boot screen shows.
   With `look` `paper`, `push.prepare` first sets the switch interval to 0.5 ms and gives the band overrides to the paper look's drawing code, and the renderer is a `push.PaperRenderer` at `paper_fps`. `push` is imported only then.
2. `ui-loader` waits for an address (`Setup.boot`, see "Wi-Fi setup"; plain polling when no setup is wired), loads `Archivary` with a progress callback (it reports the start of each band, each page of 1,000 records of the download the first-run screen waits for, and Phish as band 1), builds the Dial snapshot, calls `setup_knobs`, then builds `GpioInput` (so the controls are dead until then), posts the address and sets `_net`, starts `Archivary_Updater` if enabled, starts `ui-refresh`, and ends. `ui-player` with a saved Sonos room waits on `_net` before it looks for the room.
   With favorites (`main` gives the app a `favorites.Favorites`), `ui-loader` first runs `favorites.start()` and posts the saved rows before the load is reported done, then starts the copier, before the updater.
   With `look` `paper`, `ui-loader` runs `push.freeze_memory` (`gc.collect`, then `gc.freeze`) just before the load is reported done.
3. `ui-app` opens the Dial at the saved show (nothing plays by itself). `updater.record_health()` runs once, after the first Dial or Spin frame is drawn, and the rollback notice is read.
4. The main thread joins `ui-app`. An error in it logs one line and calls `os._exit(1)`, as `run_event_loop` does.

Classic: changing artist or speaker saves the options and replaces the process with `os.execv` (`restart_with_options`). Nothing is switched live. With `UI` `gizz`, a new artist does the same through the app's `restart` hook, and the speaker is switched in the running process (see "Menus").

## Module dependencies

- `config` and `utils` import each other. Import `config` first; `utils` first fails.
- `controls` imports `Archivary` and `config`. `sonos` imports `Archivary` and `GD`. `livemusic` imports them all.
- `showdata` imports `math`, `re`, `unicodedata` and `collections` only. It knows no tape, option or file: callers pass plain values. `Archivary` and `sonos` import it, and so does `ui/text.py` (the one `ui` file that may). An AST test checks all of this.
- `artists` imports the standard library only and nothing from the package, so the Mac tool can load it. `Archivary` and `ui/app.py` import it; no other `ui` file does. Nothing is read at import.
- `favorites` imports the standard library, `requests`, `Archivary` and `showdata`. In `ui`, only `app.py` imports it; `states` and `menus` get its rows as data. Importing it starts no thread and makes no folder.
- `ui` modules import nothing from the rest of the package, except `ui/app.py` and `ui/adapters.py` (`app.py` also imports `artists`, `showdata` and `favorites`): they import `config`, `sonos`, `updater` and, inside functions, `controls`, `GD` and `Archivary`. A test (`import_bound`) checks module-level imports in every `ui` file. Nothing in `ui` imports `livemusic`. `viz` imports `scenes` inside functions to avoid a circle. `scenes` imports `artpack` inside methods, and `artpack` imports only the standard library, numpy, Pillow, `theme` and `viz`, so importing any of them reads no file and decodes no image.
- `timemachine/wifi/` imports the standard library, `segno` (only in `qr.py`) and its own modules, never `timemachine.ui`. Only `ui/app.py` imports it; `states`, `menus` and `screens` get setup facts, even the QR, as data.
- `menus` imports the standard library and `timemachine.ui` only, and never `states` at module level. `optionsfile` imports the standard library only; `config` re-exports it, and `tools/ui_switch.py` loads it by file path.
- Inside `ui`, `anim` imports `screens`, `viz`, `records`, `text`, `theme` and `display` (for `pack565`). `render` imports `anim`, `screens`, `viz` and `display`. `push` imports `viz`, `display`, `render` and `papermoon.looks`, and only `app.main`, `App._load` and `tools/ui_demo.py` import it, inside the paper look's branch. `papermoon/` imports itself, the standard library, numpy and Pillow, and `artpack` inside a function. `display` imports only the standard library at the top. `states` imports `menus`, `scenes`, `screens`, `theme`, `viz` and `anim` only, so it is pure (`scenes` and `viz` for the next ambient scene and the home list). `prebuild` imports `display`, `screens` and `viz`, and `anim` and `overlay` inside functions. `settings` imports `scenes`, `theme` and `overlay`; `overlay` imports `artpack` and `viz`, and `anim` imports `overlay`.
- `adapters` does not import `controls`: it repeats the date logic of `date_knob_reader` (`DateModel`), and a parity test keeps them equal.
- `controls` imports `screen_flags` from `ui.display`, which reads the `~/.screen_desc` flags.
- `updater` imports the standard library only and nothing from the package. `livemusic` imports it.

## Threads and locks

| Thread | Does |
|---|---|
| main | `event_loop`: polls about every 10 ms, draws the screen |
| gpiozero callbacks | one thread for all knobs and buttons; `twist_knob` runs here |
| one per button press | the handler body, started by `@button_handler` |
| menu | `run_month_menu`, started by pressing the Month knob |
| mpv | property observers |
| `sonos-poller` | asks the room for its state (Sonos only) |
| `Archivary_Updater` | hourly check for new shows, when enabled |
| `ui-renderer` | the new UI's renderer: the only thread that draws and pushes to the panel. In the paper look it only draws |
| `ui-push` | `look` `paper` only: the only thread that calls the `Display` after start (pushes, light, resend). The renderer's `on_shown` arrives here, not on `ui-renderer`; the app's handler only queues a message |
| `ui-app` | `UI` `gizz` only: reads the input queue and the workers' inbox, runs `Controller`, posts to the renderer. Never waits on the network, the player, a file or `archive_lock` |
| `ui-player` | `UI` `gizz` only: every player call in order, the position read every 1 s, and archive reads under `archive_lock` |
| `ui-loader` | `UI` `gizz` only: address, archive, knobs, input, updater; then it ends |
| `ui-refresh` | `UI` `gizz` only: refreshes the downloaded show lists once per boot; downloads outside `archive_lock`, swaps under it while no show plays; then it ends |
| `ui-menu` | `UI` `gizz` only: the menus' slow work in its own queue: speaker discovery, Info reads, the update check and follow, the Visuals and Tour saves, the jack volume set and its save. The volume set is the one player call here (`_set_property("volume", n)` on the jack's mpv, newest level only): libmpv's client API is thread-safe and serialises calls through one core lock (libmpv `client.h`, "Multithreading"). Everything else for the player stays on `ui-player`. The queue is one FIFO, so a volume turn waits behind slow work already in it (discovery, Info, Update) |
| `ui-prebuild` | `UI` `gizz` only: builds the pre-built transition frames, and makes and warms the next ambient scene (`SceneWarm`) and the band's art pack with its fade tables (`ArtWarm`, and after each `SceneWarm`), one at a time, at lower priority |
| `wifi-setup` | `UI` `gizz` only: the Wi-Fi setup machine when the menu starts it (at boot it runs on `ui-loader`). Posts `("wifi", ...)` messages; never draws |
| `wifi-web` | the setup page's server on 10.42.0.1:80 (`PageServer`, daemon request threads); runs only while the hotspot is up |
| `ui-input-tick` | the input model's timer, started by `GpioInput` |
| `fav-copier` | `UI` `gizz` only: copies favorites to the card, one file at a time, at lower priority on Linux |
| `fav-probe` | one `HEAD` request to archive.org or phish.in, started for a load or switch that needs the answer |
| `fav-server`, `fav-server-request` | the box's file server for a Sonos room: the first accepts, one of the second per request; started the first time a room needs the files |

- `adapters.STATE_LOCK` (a `threading.Lock`) covers the read-modify-write of `etree_state.json`: `save_state` (`ui-player`) and `save_volume` (`ui-menu`) both take it, so neither overwrites the other's keys. `_do_save` reads the jack volume before the lock, so a save racing a volume close can write the older `VOLUME` once; the next save corrects it.
- All the `ui-` threads (`ui-menu` included) are daemons. With `UI` `gizz` the main thread joins `ui-app`, and `Archivary_Updater` is started as a daemon with no screen.
- `archive_lock` (an app-owned `threading.Lock`) is the lock passed to `Archivary_Updater`, wrapped in `adapters.OwnedLock`. `ui-loader` and `ui-player` hold it for archive reads. `ui-refresh` takes it only to swap and reload; `ui-player` rebuilds the Dial snapshot when the refresh has finished, as after an update. `ui-app` never takes it, and reads only a Dial snapshot that `ui-player` rebuilds under the lock when the updater has finished. The updater releases in a `finally` even after a timed-out acquire; `OwnedLock` makes that release do nothing for a thread that never got the lock.
- A load (`Archivary.short_holds`) lowers the process-wide interpreter switch interval to 0.5 ms while it runs so the render thread keeps its frames; overlapping loads share the setting, and the last one out restores the old value.
- The paper look sets the same 0.5 ms for the whole run (`push.prepare`), because at 5 ms the drawing and the sending thread hold each other up. So a load there puts 0.5 ms back.
- The memory clean-up (`push.freeze_memory`) stops every thread, so it runs once, after the first load, on `ui-loader` and never on `ui-renderer`, `ui-push` or `ui-app`. What it froze is left out of later collector passes, so none walks the archive between two frames (GZ-D-051).
- `Controller` has no lock of its own. The app serialises calls into it with one private lock.
- Classic button presses pass a 120 ms `PressGuard` (`ui/input.py`) before their handler. A second press of the same button inside 120 ms is dropped.
- Never block in a gpiozero callback. It freezes every knob and button. Wrap new button handlers in `@button_handler`.
- `free_event` means "no handler is busy". Handlers wait for it, clear it, and set it when done. The event loop skips its work while it is clear. The menu holds it for as long as it is open.
- Waiting and clearing are two steps, so two handlers can rarely both get through. It is not a real lock.
- `lock` is shared by the event loop and `Archivary_Updater`.
- The screen and `state.set` have semaphores with a 5 s wait. Their decorators drop return values.
- The renderer's methods (`post`, `hold`, `release`, `sleep`, `wake`, `stats`) may be called from any thread. Each takes one short lock that guards only assignments. Nothing is drawn, pushed, logged or called back under it. A `Display` has no lock: after `start()` only `ui-renderer` may call it, or in the paper look only `ui-push`. The two share one `Condition` in `push.Pusher`, never held during a `Display` call or a callback, and `ui-push` never waits for the thread that draws.
- Handlers do not redraw everything. They set an Event (`stagedate_event`, `track_event`, `playstate_event`, `TMB.select_event`, `TMB.screen_event`) and the loop draws.

## State

- Live state is module globals in `config` (`PLAY_STATE`, `DATE`, `VENUE`, `ARTIST`, ...). `controls.state.get_current()` copies them and adds date reader and player values. `state.set()` writes them back.
- Play states: `NOT_READY` -1, `INIT` 0, `READY` 1, `PAUSED` 2, `STOPPED` 3, `PLAYING` 4, `ENDED` 5.
- The date reader holds the staged date. `config.DATE` is the playing date.
- After 20 s idle the loop draws the playing date again. It does **not** reset the date reader, so Select still loads the date the knobs were left on.
- The loop saves state about every 5 s. After an hour without playing it turns the screen off and points mpv at a null device.

## Files on disk

| Path | Holds |
|---|---|
| `~/.timemachine_options.txt` | options, JSON; only upper-case keys are saved; can hold Plex login details. `UI` (`classic` or `gizz`) is written by `tools/ui_switch.py`; a missing key means `gizz`, and nothing writes the default |
| `<package>/metadata/etree_state.json` | last show, track and volume; both screens read and write the same format. The new screen writes `VOLUME` alone, keeping the other keys, when the volume screen closes (`adapters.save_volume`); with `save_state` it holds `STATE_LOCK` |
| `<package>/metadata/artists.json` | the shipped artist list: each artist's id, name, years and how archive.org finds it (part of the install, `setup.py` `package_data`); read once per process by `artists.py`; never written by the program |
| `<package>/metadata/<collection>_ids/` | downloaded show lists, one file per period |
| `<package>/metadata/<collection>_ids.refresh`, `.old`, `.failed` | a refresh in progress: the new lists, the old lists kept until the reload works, a folder that failed. Only a crash leaves one; the next load puts things right |
| `<package>/metadata/<collection>_ids/fields-v3` | marker file: the lists hold the venue, coverage and `title` fields. A folder without it is refreshed once |
| `~/.etree_collection_names.json` | archive.org collection names; the new screen reads it only for a chosen name that is not in the artist list |
| `~/.gizzstream/ui.json` | the new screen's settings (`visuals`, `tour`, `art`, ...) and band overrides (including `eras` and `cues`), JSON; written by temp file and `os.replace`; optional. `art` is written only when the file already has it. `look` and `paper_fps` are the owner's (`tools/ui_look.py` writes them too): the app keeps their lines as they are on disk |
| `~/.gizzstream/art/<Collection>/` | the owner's band art: `pack.json` and PNG files. Read once per boot, never written or changed by the program; an update leaves it alone. Optional. `tools/art_pack.py push` on the owner's Mac replaces this folder, and only this folder, over SSH (`rsync --delete`), then restarts the service |
| `<package>/ui/art/<Collection>/` | the built-in band drawings, part of the install (`setup.py` `package_data`), read after the owner's |
| `~/.knob_sense`, `~/.screen_desc` | knob direction; screen quirks (`bgr`, `psychedelic_row`) |
| `~/.phishinkey` | phish.in API key |
| `~/archive` | shows stored on the box |
| `~/.gizzstream/favorites/` | `index.json` and `shows/<date>-<hash>/` (`page.json`, `offline.json`, the files numbered `001.mp3` or `.ogg`, `*.part`); see "Favorites" |
| `~/.gizzstream/wifi-backup.json` | up to 5 Wi-Fi networks with their passwords, newest first, file mode 0600 (the folder is 0700 only when the backup creates it); written by temp file, `fsync`, `os.replace`; read only to put a lost profile back. Never log it or paste it |
| `~/.gizzstream/update.json` | progress of the last update: `state`, `from`, `to`, `time`, `message` |
| `~/.gizzstream/healthy` | the commit the running program started on, or `unknown` |
| `~/.gizzstream/update.lock` | held with `flock` while an update or a recovery runs |
| `~/.gizzstream/update-in-progress.json` | the journal: an update is half done |
| `~/.gizzstream/rolled-back` | one-time notice; the program shows it once and deletes it |

- Show lists are written to a temp file in the same folder, then `os.replace`d. Keep that: `/tmp` is another filesystem on Trixie. The new screen writes the options file and `etree_state.json` this way too (`optionsfile.update_options` keeps every other key and type; `adapters.save_state`). Classic's `save_options` does not.

## Updates

Code: `timemachine/updater.py`, console command `gizzstream-update`. Not `Archivary_Updater`, which checks for new shows.

- **Channel.** A box moves to the tip of the remote branch named by the `UPDATE_BRANCH` option, default `stable`. The updater reads the option straight from the options file and does not import `config`.
- **Forward only.** It refuses (`failed`, nothing changed) on edits to tracked files, `.git/index.lock`, a tip that is not a descendant of `HEAD`, or a path the new version adds that already exists on disk. It checks the commit out detached. It runs `pip install -e .` only if `setup.py` or `requirements.txt` changed.
- **Three modes.** `--check` only reads. `--apply` runs in the oneshot unit `gizzstream-update.service`, which is never enabled and has no tie to `timemachine.service`, so the restart does not stop it. `--recover` runs before every start of `timemachine.service`. Start an update only through the unit: Menu > Update code, the Stop hold, or `sudo systemctl start gizzstream-update`.
- **States file.** `update.json` holds `checking`, `available`, `downloading`, `installing`, `restarting`, then a final `up_to_date`, `offline`, `failed`, `rolled_back` or `done`. It is written to a temp file and renamed. The classic screen reads it about once a second (`follow_update`) and gives up after 200 s. `Restarting...` may never be drawn, because the restart ends the program that draws it.
- **Health mark.** `record_health` writes the running commit to `healthy` just before the main loop. After the restart the updater waits up to 180 s for the mark to name the new commit. It then watches `ActiveState`, `NRestarts` and `MainPID` from `systemctl show` for 30 s. A crash in that time rolls back. It does not read the mark again: changing artist replaces the program in place, with the same `MainPID`, and rewrites the mark.
- **Rollback.** Restore the files, run pip again if it ran, restart, write the `rolled-back` notice. The program shows `Rolled back` once for 5 s as it starts. A failed fetch, or a checkout that fails and is undone, ends in `failed` with no restart and no notice.
- **Restore.** `git read-tree <new>`, then `git checkout -f --detach <old>`. The first step makes git treat the new version's added files as its own, so the second deletes them. Ignored and untracked files are never touched. `git clean` is never run.
- **Journal.** `update-in-progress.json` is written just before the files change and removed only when the update is confirmed or undone. It means "half done". The kernel lock `update.lock` means "running now", and a dead process cannot leave it behind.
- **Recovery.** With a journal and a free lock, `--recover` restores the files before the program starts, so a power cut mid-update does not leave a mixed tree. With no journal it does nothing and runs no command. After three failed tries it gives up and removes the journal.
- **Password-free restart.** The updater runs `sudo` with no terminal, so each of its calls uses `sudo -n`; the Stop hold and Menu > Update code start the update through it. The classic menu's Shutdown and Restart (in `livemusic.py`) run `sudo poweroff` and `sudo reboot` without `-n`, and the rule is what lets them through. The new screen runs `sudo -n poweroff` and `sudo -n reboot` as argument lists, no shell; a refusal shows a notice that names the installer. `/etc/sudoers.d/gizzstream` allows exactly five commands: start `gizzstream-update` with `--no-block`, restart `timemachine.service` (with and without `--no-block`), `poweroff` and `reboot` with no argument. `install_service.sh` writes it, and must be run once on each box. An update never touches `/etc`. The Wi-Fi setup release adds files there too (a polkit rule, a dnsmasq file, `dnsmasq-base`), so every box runs the installer again after it.
- **Early rule check.** After `available` and before anything moves, `_require_restart_rule` runs `sudo -n -l systemctl restart timemachine.service`. If that fails the update ends `failed` with a message that names the installer. A pass does not prove the rule, because `sudo -l` also passes after a recent password or any other password-free entry. It does not run when the box is up to date, nor when an earlier cut update is put back.
- **Keep recovery small.** `updater.py` is replaced by git while it runs, and recovery must work when the rest of the package does not import. Imports stay at the top of the file, standard library only, nothing from the package. A mistake in this one file can disable updates and recovery.

## Archives and tapes

- `Archivary` splits the `COLLECTIONS` option: `Phish` to `PhishinArchive`, `Local_*` to `LocalArchive`, `Plex_*` to `PlexArchive`, anything else to `GDArchive` (archive.org).
- It merges them into `tape_dates` (ISO date to a list of tapes) and `dates` (sorted). `best_tape` takes the first.
- `GDArchive` orders each date with `showdata.rank`: recording kind first (soundboard and matrix, then FM, then audience and unknown, then webcast), then a rating weighed against a fixed prior of 3.5 (`(n*avg + 2*3.5) / (n + 2)`, no stars counts as 3.5), then favourites, lossless, downloads and identifier. A lower tier with 3 or more starred reviews and a rating a full point above the top tier's best goes first. Kind comes from `showdata.classify` (identifier tokens and the source text). Each date also gets one cleaned venue line (`showdata.place`); a date whose tapes have no set data and no scraped venue gets the place from the first title that gives one (`showdata.title_place`, D-642), for every archive.org artist and for classic too. An item with no lossless original also lists its MP3 and Ogg originals as tracks (D-643). Classic gets both through `Archivary` alone.
- **Id refresh (`UI` `gizz` only).** A `<collection>_ids` folder without the `fields-v3` marker is downloaded again into `<collection>_ids.refresh` (60 s per request). It is used only if every old period file is there, every file parses with the keys `load_current_tapes` reads, and the count is at least 98% of the old one. The swap waits while a show plays (polls every 30 s); under `archive_lock` the folder is renamed to `.old`, the new one put in place and `reload_from_disk` builds tapes, dates and order before it assigns any. Any failure puts `.old` back. `recover_id_dir` fixes a folder left by a crash at the next load.
- **Artist list (`artists.py`, D-638).** `metadata/artists.json` says which artists every box offers and how each is found: by collection, by phish.in, or by performer name. `artists.entries()` reads it once per process, under a lock. A bad entry is dropped and the rest is used; a broken file gives an empty list and the box behaves as before (folders on the card, `collection:` queries). One warning at most, naming ids, never a path.
- **Performer search (D-639).** `_get_piece` and `_get_chunk` build the query with `artists.find_clause`: a performer entry gives `creator:("A" OR "B") AND mediatype:(etree OR audio)`; any other name gives `collection:<name>` as before. `years`, `skip` and `identifier` are not in the query: they are applied to the items.
- **Tag and filter.** For a performer entry, `get_all_tapes` passes each raw page through `artists.kept` before `store_metadata`: only wanted items are stored, each with the artist's id added to `collection`. Paging follows the raw page (next date, row count, stop when a page brings no new identifier), so a page that is all filtered out does not end the download. Nothing kept on a first download writes no file and no marker. `load_current_tapes` applies the same filter when a performer folder is loaded, so a folder stored without the tag works and a new `skip` acts at the next start; files on disk are not rewritten. `GDTape.artist` is unchanged, so a recording kept for two artists is a copy in each folder, one per artist.
- `GDSetBreaks.get_artist_set_dict` matches a row when the file's artist equals the id or equals it with its spaces removed (`Jerry Garcia Band`).
- Each source subclasses `BaseTapeDownloader`, `BaseArchive`, `BaseTape` and `BaseTrack`. A new source needs all four roles and a branch in `Archivary.__init__`.
- Track lists load on first use of `tape.tracks()`, which may use the network.
- A tape's `page` (a saved item page) is used in place of the cached or downloaded one; `saved` (address to file on the card) and `box` (address to the box's server) say where a player takes its files.
- A title that is `None` counts as missing when a page is read, so pages cached earlier need no download (GZ-D-046). The page cache is written through a part file and `os.replace`.
- Set breaks are silent tracks inserted from `set_breaks.csv`, so track numbers include them.

## Players

- `GDPlayer` (a python-mpv `MPV`) plays on the box. `SonosPlayer` offers the same calls to a room through SoCo. They share **no base class**: a method the app calls must exist on both.
- `sonos.choose_player` returns the box player if no room is set, the room is not found in 10 s, or `SonosPlayer` cannot be built.
- The new screen (`ui/app.py`) with a saved room waits for the network, tries `choose_player` 3 times (padded to 10 s each, ending on stop), then builds the jack once and shows the `SONOS` notice. No room: the jack at once.
- Sonos queue titles go through `showdata.clean_track`, with the track's number from the show.
- The new screen's track list is the player's own, on both outputs. After a load (`App._do_play`) `Tape.titles` comes from `titles_of(adapter.player)`: on Sonos the queued tracks only, so a set break the room never gets is not counted; on the jack the full list. The archive titles are used only if the player gives none. After a speaker switch the `switched` message carries the new player's titles and the mapped track, and `Controller.on_switched` replaces both, also when the screen has left Switching. The track number, title, show end, tour mode and song-cue scenes then follow the room.
- Build `GDPlayer` only when needed. Building it runs `sudo service pulseaudio stop`.
- `SonosPlayer`: commands run one at a time under `_lock`. The screen loop reads remembered values and must never touch the network. Polls overtaken by a command are dropped.
- Some mpv calls do nothing on Sonos: setting properties, audio device, waiting for a property, event callbacks.
- The show ended when Sonos reports `playlist-pos` as `None`. The jack never does: mpv reports -1 each time it goes idle (after the last track, but also after a stop or between loads). `Controller.on_player_idle()` takes a -1 as the end only when a show is Playing or Paused, with no load, jump, switch or stop under way, and the track mpv last played was the last one of the show; it then calls `on_ended()` once until the next play. A -1 in a position report is checked the same way.
- On the jack, `PlayerAdapter.at_end()` is true when the track is below 0. Play then sets `playlist-pos` to 0 and starts, so the show restarts from track 1; Rewind and FFwd do nothing, as on Sonos.
- The new screen never waits without limit on an mpv property of the jack. `PlayerAdapter` cuts each wait on an mpv property at 10 s (`PLAY_WAIT`), including the waits `GDPlayer` makes itself in `seek_to` and `reset_audio_device`, by replacing `wait_for_property` on the player instance. `GD.py` is unchanged and classic keeps its own unlimited path. A load with no sound after 10 s is not shown as Playing: the app holds back Playing until sound starts, and Travel gives up at 20 s as before. libmpv's own synchronous calls and the pulseaudio service commands in `GDPlayer.reset_audio_device` are not limited.
- A negative track is saved as `null` in `TRACK_NUM`, as Sonos does after its end.
- The jack's volume is kept apart from the room's.
- Both players have `jump_to(index)`: play track `index` from 0:00, clamped to the show. On the jack the new screen's `PlayerAdapter.jump_to` sets mpv's `playlist-pos` once and returns: no wait, no seek, no `play`. mpv starts the track at 0:00 and keeps its pause, so a paused box stays paused by design; how the real player behaves there is not verified yet. A jump to the track already playing sends one absolute `seek(0.0)`. The adapter does not call `GDPlayer.jump_to`, so a skip does not hold `ui-player`; classic still reaches `seek_to(index, 0.0)`, which waits. `SonosPlayer` takes the branches of `_step` (no show or ended: nothing; armed: set `_slot` only; `_must_reload` honoured; a takeover outside the window sends no seek) and then sends one `seek(track=)`, which is 0-based. The new screen sends one `jump_to` for a burst of skip taps. Classic still calls `next` and `prev`.
- **Skip trust window (`sonos.py`).** The room reports the old track for a few seconds after a seek, so a quick second skip would step from a stale slot. After a track seek (`_step`, `_fseek`'s next-track case, `jump_to`) the player remembers `_sent_slot`, `_sent_at`, `_sent_dir`, `_origin` and `_passed`. For `SKIP_TRUST_SECONDS` (4.0, compared with a strict `<`) or until a read reports `_sent_slot`:
  - `_step` and `jump_to` do not read the room and step from `_slot`. `_must_reload` still counts.
  - `_fseek` (a hold of FFwd or Rewind) reads the room once. The sent slot closes the window and the seek goes on by position. Any other slot is the old track's, so its position and length are not used. Before `FSEEK_TRUST_SECONDS` (2.0) after the skip the step is deferred and added to the player's own estimate of the position. From 2.0 s on it seeks to that estimate plus the step: whole seconds the show has played since the skip (paused time left out), plus every deferred and sent step. The first such seek of a window names the sent track (`seek(position, track=)`); later ones send the position only, so the track is not restarted. The window stays open and `_sent_at` does not move, so `_step` and `_jump` keep the 4 s rule. If the target passes the queued length of the sent track, the next track is sought, or on the last track nothing. The player notes its own pauses; a pause made in the Sonos app is not seen, so the estimate then runs ahead. After the 4 s window has closed, a room that still reports the old track within `SKIP_TRUST_SECONDS` of the seek that named the sent track is placed by the same rule, so its old position does not carry the hold on to a further track; a takeover is judged first, any other slot follows the position as usual.
  - Every hold step that sends no seek logs one INFO line `sonos fseek: <outcome>` (`skipped, no show`, `skipped, taken`, `deferred, room behind`, `skipped, position unknown`, `skipped, last track`, `failed`). A seek that raises logs `failed` and the error goes on to `_command`, which logs it with `_describe`. A seek that is sent logs at DEBUG (`moved`, `ahead of room`). No line holds an address.
  - A kept poll or a read that names a slot on the old side of the seek, the origin or a slot passed in this run is ignored, except the sent slot. Any other slot is taken. A takeover is still seen.
  - Each seek restarts the window. `_arm`, `_reload_and_start`, a show end and a takeover found in `_settle` clear it.
  - `progress()` gives `(position, duration, read_at)` from the last kept poll with no network call, and `(None, None, read_at)` while the window is open. It is how the new screen shows progress on Sonos.
  - Classic `next` and `prev` get the window too, because the code is shared.
- Sonos gets FLAC up to 48 kHz / 24 bit, else MP3. Plex is refused, because its address holds an access key.

## Screen

- `controls.screen` draws with Pillow on one 160x128 image in fixed boxes, then sends the whole image to the ST7735R.
- The kernel drives the chip-select pin (`cs=None`). Claiming it fails on Trixie.
- `psychedelic_row` and `bgr` come from `ui.display.screen_flags()`, which reads `~/.screen_desc`. The classic screen and the new one read it the same way.
- `_getfontsize` measures a line break as a space when Pillow refuses to measure it, as newer `raqm` versions do. Drawing is unchanged: Pillow splits text at `\n` itself.

## New UI engine (`timemachine/ui/`)

Built and tested. With `UI` `gizz` (the default) the box runs it through `ui/app.py`; classic uses only the press guard in `input.py` and `screen_flags` in `display.py`. Contributor guide: `docs/UI.md`, including "The app" (screens, threads, settings) and "The menus".

- Pillow and numpy only, except `input.py`, which is standard library only. Hardware libraries (`board`, `digitalio`, `adafruit_rgb_display`, `gpiozero`) are imported only inside `display.py`, on first use, so importing any module loads none of them.
- It is a pixel-exact port of `plans/ui-engine/design/`. A changed pixel fails the golden test. The 19 scenes added later are a port of `plans/viz-scenes/design/`, checked against its frames; the original nine stay byte for byte.
- There are 28 scenes. A scene knows its band (`Scene.collection`). A show's home scene is never one of `scenes.NOT_HOME`.
- Colors: `theme.show_colors` gives a show's four colors (override palette, override `eras`, `ERAS`, band palette). `records.art` and `screens.scene_for` both use it, so the record and the ambient scene agree; Travel's tunnel keeps the band's palette.
- Scenes: no per-pixel Python loops, no float arrays made in `frame()`, random draws only in `setup()`, must work for any `Geom`.
- Art is fixed by the show. Use the engine's seeded stream, never `random` or the clock.
- Screens (`screens.py`) are pure functions of view dataclasses, checked against reference PNGs in `test/reference/ui/`. `states.py` and the renderer use them.
- **Controller and app.** `states.Controller` is the screen state machine. It is pure: no thread, no sleep, no clock of its own. The app gives it events and a clock and takes requests and player commands back. `app.App` does the wiring and runs the threads. A screen change makes a new token (state name and a counter); an event with an old token is dropped.
- **Startup wait.** After the archive loads, a saved date with a show whose facts are not read keeps Loading or Collecting on screen and queues the facts read. The Dial opens when `on_facts` names that date or 3 s (`DIAL_WAIT`) have passed, whichever is first. It opens at once with no saved date, a date with no show, facts already read, a load that finishes while Wi-Fi setup or its notice holds the screen, or a `Controller` built without `facts_known` (`App` passes `iso in self._facts`). A notice, Wi-Fi setup or sleep that takes the screen during the wait ends it. If the facts come late, the Dial shows "Venue unknown" until `on_facts` redraws it. A refresh during the wait can show "Venue unknown" until the venue is read again.
- **Dial footer and bands (GZ-D-044).** With more than one band loaded, the years footer is the same for every date: one span from the first to the last year with a recording, one bar per year counting shows (a date with two bands counts 2), dimmed neutral bars. With one band the footer is that band's own years, widened only to years with a recording, in its accent dimmed to 45%. A date with no show keeps that one band's bars, name and day dots too. Bars are 1 to 15 px high; the chosen year is full amber with a small triangle above it (rows 105 to 107). The span uses counts only, so it does not move while the knob turns. A date with shows by two or more bands reads `N BANDS` top right in place of `N TAPES`, and Select on it opens S24, the band list (state `bandpick`): a row per band with its tape count, then BACK. It returns to the Dial unchanged on BACK, Stop, Month or 30 s idle, and plays that band's best tape for the chosen row.
- **Year knob (D-641).** The model's year knob moves over the years with a recording (`sorted(snap.years)`), not over the list's years. A turn with too few of them left stops at the last; from a year with none, the next one in the direction turned is one step; at either end nothing moves.
- **Collecting (D-644).** The renderer owns the record's walk: it moves one band every 0.15 s and never past the band the loader has reached, and the angle of the turning record is kept across posts. The screen has no crossfade in. From 9 bands a window of 7 slides along the row. Steps not yet shown are dropped when the Dial opens. The loader's page size (1,000 records) is set only for the download the screen waits for; the refresh and the tool keep 10,000.
- **Couldn't play (D-645).** Select retries; Stop and Month leave to the Dial (Month opens the menu) on the date that failed. A show already playing keeps playing. `map_track` follows a repeated title by its place among the repeats (D-646).
- **Artist list in the UI (D-640).** `app.main` gives `theme.set_listed` the names and years of the list before the board is built. `app.installed_collections` returns the list's ids (the Artist rows); a folder outside the list is not shown and not touched, and with an empty list it is the downloaded folders as before. `app.default_archive` starts the date range in 1960 when every chosen name is in the list, and reads the downloaded names file only for names outside it (1880 with a warning when that fails). Hold Play's random trip ends a `None` last year at the last recorded year (`states._hold_play`).
- **Optimistic screen.** Play/Pause and skip taps change the screen at once. The player worker gets one command for a burst, and the screen follows `progress()` after the call.
- **Skip rule.** Taps within `COALESCE` (0.6 s) become one `jump_to`. While a jump is queued or running, a burst is open, or less than `JUMP_WINDOW` (4 s, equal to `sonos.SKIP_TRUST_SECONDS`) has passed since the newest jump returned, the shown track comes only from the taps. After that it is compared with the newest target only, so a jump that failed shows the player's track. Without this, an earlier jump's check could adopt the room's in-between track while a later jump ran.
- **Pre-built transitions.** `Landing` 4-15, `Opening` 0-21 and `Closing` 3-11 are built ahead by `prebuild.Builder` as panel bytes (`Display.pack_panel`) and pushed with `push_rotated`. `Landing` 0-3 and `Closing` 0-2 blend the panel's last picture and stay live. A text frame carries a key of the facts it draws; if the key differs at use, or no view is given, it is drawn live, and the progress-bar rows are patched at use. A missing frame, or an angle that does not match, is drawn live. Every pushed frame equals the live one byte for byte. `Landing` record frames build when the Dial settles on a date with a show (a new date drops the old holder), `Opening` when Playing starts (not with Visuals off), `Closing` when Ambient opens. One holder per kind, about 2 MB.
- **Warm path (ambient melts).** A new ambient scene is never made on the render thread. At a track change and every 180 s, the controller names the scene (`scenes.next_scene`, then `other_scene` at a timed step) and asks `warm_for` (`App.warm_scene`) for a `prebuild.SceneWarm`, which `ui-prebuild` fills: scene made, first frame drawn. Until it is ready the controller keeps posting `Ambient` with the shown step, scene and holder, once a second, so the scene on screen runs on. On a tick where the holder is ready and 1.0 s has passed since the last melt, the controller posts the new step with the scene name and the holder. The renderer's `_live` takes the scene from the holder with `take()`, once, and makes one itself only if there is none. Ownership: the builder thread until `finished` is set, then only the render thread. `_enter` cancels a pending holder; a newer step cancels an older one; a failed or never-finished warm leaves the scene on screen. The controller polls and never waits. `Builder` and `render.py` are unchanged.
- **Art packs.** `artpack.py` reads the owner's folder, then the built-in one, once, under one lock, and keeps the result (a band with no art too). It writes nothing. `roses` and `flash` ask it for wallpaper sprites, `dvd` for an icon. A bad file drops its entry with one log line that holds no path. The owner's art is untrusted: sizes are checked before a file is decoded.
- **Art overlay.** `overlay.py` draws a band's stencil and parade through `screens.scene_frame(sc, t, overlay)`, only for ambient scenes (`anim._AmbientRun`). Converting a pack and making its fade tables run only on `ui-prebuild` (`ArtWarm`, `SceneWarm.build`); the render thread only peeks (`artpack.peek`, `overlay.prepared`), so a pack not ready gives that visit no overlay. Details in `docs/UI.md` "Art packs".
- **`tools/art_pack.py push`.** Runs `check`, then `rsync -av --delete [-n] <abs root>/ <host>:.gizzstream/art/` and `ssh <host> sudo -n systemctl restart --no-block timemachine.service`, as argument lists with no shell and the host checked (no leading `-`). `--delete` appears only on that destination, never on `.gizzstream/`, which holds `ui.json` and the updater's files. The restart is one of the five commands the sudoers rule allows.
- **Menus.** `menus.Menus` holds the menu states; `Controller` builds it with a small host and delegates (see "Menus" below).
- **Settings.** `settings.py` reads `~/.gizzstream/ui.json`, checks each key and each band override, and hands the overrides to `theme.set_overrides`. `Display(brightness=...)` defaults to 0.65. `look` (`now` or `paper`) and `paper_fps` are read once at start, and a band may carry `gel`, seven colors that only the paper look reads.
- **Paper look.** `papermoon/` is the drawing code of the new look (`docs/UI.md`, "The paper look"). Its screens are not wired to any request yet: with `look` `paper` the box shows today's screens, sent by two threads.
- **Date logic.** `adapters.DateModel` repeats `date_knob_reader` on a snapshot of the archive taken under `archive_lock`, so the app thread needs no lock. Classic keeps using the encoders.
- **One renderer.** `render.Renderer` holds the only drawing loop, on the daemon thread `ui-renderer`, and in today's look it also pushes. Callers post a request (`anim.py`) and return at once; drawing never blocks input. A newer post replaces an unread one. The paper look's `push.PaperRenderer` is a `Renderer` whose Display is a canvas in memory: it hands each whole picture to `ui-push`, one at a time, so nothing queues (GZ-D-049).
- **Push only what changed.** Today's look: changed rows, a fixed box or the whole screen, as each animation chooses. The first push of a run covers the whole picture. If a push fails, the whole picture is sent again, at most once a second. The paper look always sends the whole picture.
- **Finished pictures.** A `Frame` with `packed` (RGB565) is sent bit for bit, as one whole push. No request makes one yet.
- **Frame rate.** Today's look: 20 frames a second, falling to 15 or 10 when frames cost too much, and back up when they cost less. The paper look: 30, 20, 15 or 10, up to `paper_fps`, judged by the longer of draw and push (GZ-D-050). A request never runs faster than its own rate; today's run at 20. A late frame is skipped and never queued. The tier belongs to the running animation: `Landing`, `Opening`, `Closing`, `ShutDown` and crossfades never move it. A scene that stays under 12 frames a second calls `on_slow_scene`.
- **Light.** `Display` owns the backlight (PWM on GPIO19, falling back to on/off, then none). Fades are timed from the clock, not counted in frames.
- **One hold bar rule.** Any post ends the hold bar. The app must not post progress while a button is held.
- **Errors.** A request that cannot be drawn is logged once, reported to `on_error` and dropped. The last good picture stays. A failed `ShutDown` still ends dark.
- The renderer is tried on the box with `tools/ui_demo.py`. Its frame rates on a Mac show late timers and say nothing about the renderer.

## Menus (`UI` `gizz`)

- **Flow.** Month on Dial, Playing, Paused or Ambient opens the main menu (from Ambient as a cut); on the tape list it closes the list. Month goes back one level and closes from the top; Stop closes from any level; 30 s with no input closes the lists, the THIS DAY list, VOLUME and the confirm (not Info, Update, or a switch or power screen). Closing redraws the origin as it is now. Each level is its own `Controller` state with its own screen token, and none handles a hold. Every knob moves one row per detent (on VOLUME, the level).
- **Music keeps playing.** Opening, moving in and closing a menu send no player command (a VOLUME turn sets the jack's level). Play/Pause, FFwd and Rew act as on Playing and leave the menu open; on Info they only close it.
- **Nothing blocks `ui-app`.** A menu handler only posts and emits commands. Discovery, Info reads, the update, the Visuals and Tour saves and the volume set run on `ui-menu`; the speaker switch, the artist change and the power commands run on `ui-player`, queued after `("save",)`, so state is saved first. Results come back to the controller as inbox messages (`rooms`, `info`, `update`, `switched`, `power`, `output`, `facts`).
- **This day, Tour mode, Volume.** THIS DAY lists `Snapshot.shows_on(month, day)`; venues arrive as `facts` messages (`ui-player` reads them, `Controller.on_facts` redraws). `on_facts` also ends the startup wait (below) and redraws a settled Dial of that date with its venue. With `tour` on, `on_ended` (reached on the jack through `on_player_idle`) plays `Snapshot.next_show(artist, iso)`: through Travel from Playing, Paused or Ambient, else as a quiet load (`Loading.quiet`) that keeps the screen and is given up (`cancel_play`, then `stop` if the play is in flight) before Stop, a switch, Restart, Shut down, Wi-Fi setup or Update. Volume turns emit `("volume", n)`, and the close emits `("volume_save", n)`; only the jack has it.
- **Speaker switch (no restart).** On `ui-player`: stop the old player (an error is logged by type and never stops the switch), get the new one, load the same tape, restore the track and position (a room restores by `jump_to`, `play`, then a relative seek, as Sonos has no absolute seek) and the play state, close the old `SonosPlayer` so late reports post nothing, save `SONOS_SPEAKER`. One jack `GDPlayer` per process, reused. If the new output fails, the old player is restored, nothing is saved, and the screen says so. Rooms are listed as `sonos.find_rooms(on_found=...)` reads their names; a superseded search is dropped.
- **Artist menu and change.** The rows are ALL BANDS, every artist of the list sorted by name, and BACK. Picking ALL BANDS saves the list's ids, so a box on ALL BANDS gets a new artist only after ALL BANDS is picked again. A chosen name outside the list loads but has no row. Choosing saves state and `COLLECTIONS`, makes a guarded `stop()`, then the app's `restart` hook (`os.execv`). A failed `stop()` or save is logged and the restart still goes.
- **Restart / Shut down.** Confirm saves state and stops the player. Restart runs `["sudo", "-n", "reboot"]` after the Restart screen is on the panel (at most 5 s); Shut down shows `ShutDown` and runs `["sudo", "-n", "poweroff"]` after a 2.6 s timer. On a refusal the player counts as stopped at track 1 and the origin is drawn Paused.
- **Wi-Fi.** The WI-FI row (after INFO) asks a confirm, then saves state, stops the player and emits `("wifi", "menu")`; Stop on the setup screen emits `("wifi", "stop")`. The `setup` state has no other control and no idle or sleep timer.
- **Classic menu no longer pauses.** `run_month_menu` sends no `pause` or `play` on open or close. Its Speaker and Artist branches wrap `player.stop()` so a failing stop (a room that is off) cannot keep them from saving and restarting; Shutdown and Restart do the same just before `os.system`.

## Favorites (`timemachine/favorites.py`, `UI` `gizz` only)

One module holds the store, the tape builder, the copier, the check and the file server (D-647). The app gets the object through a keyword that defaults to `None`, which turns favorites off: no thread, no folder. What the owner sees is in `docs/UI.md`, "Favorites".

- **Identity.** A favorite is one (band, date). A pick from the list passes the band with `play`, as a show number means nothing for a band that is not chosen (D-648).
- **Store.** Nothing is read before `start` and no folder is made before a save. Index and pages are written by temp file, `fsync`, rename. A broken index is renamed aside; a bad entry is kept as read. Files are deleted only as `*.part` at start and as the folder of a removed entry that no player holds. `delete_show_folder` is the only code that deletes a folder: keep it so.
- **Held.** The app names every show a player may still read (`held`): the loaded tape's and those of loads under way.
- **Tapes.** A favorite plays from a tape object of its own, built from the saved record and page with no network call, because the archive's objects are swapped by the refresh (D-649). The tape list's row of another tape is an ordinary tape.
- **Copier.** HTTPS only, at most 5 redirects, no `archive_lock`. A lost connection, 408, 425, 429 or 5xx waits 5 s, doubling to 600 s. Another refusal leaves that file until the next start. It keeps 2,000,000,000 bytes free, and never copies a `stream_only` tape.
- **Check.** `answers` sends one `HEAD` with its own 5 s limit (D-650); any status below 500 counts. It runs for a room, or for a stream-only show with an offline tape, and only when the copy is whole. Never make it under `archive_lock`.
- **File server.** It binds to the address towards the room, never `0.0.0.0`, on a port the system gives; paths start with a random token per show and start (D-651). `GET` and `HEAD`, single ranges, at most 16 readers. A change of address starts it again.
- **Locks.** `Store`, `Copier` and `FileServer` (and its listener) each have their own. No network call is made under the store's.
- **Sonos.** `sonos.py` queues `tape.box` with no header check; with no file there it raises `NothingToPlay`.

## Wi-Fi setup (`timemachine/wifi/`, `UI` `gizz` only)

- **Parts.** `nm.py` runs `nmcli` (argument list, no shell, `LC_ALL=C`, 60 s timeout; errors are `NmError(step, code)` with no argv or output). `backup.py` keeps `wifi-backup.json`. `qr.py` makes the join QR (the only `segno` import). `setup.py` is the machine (`Setup`). `web/` is the phone page: `router`, `layout`, `server`, and the page module `setup.py`.
- **Boot.** `App._load` hands the network wait to `Setup.boot(stop)` on `ui-loader`: health check of the Wi-Fi profiles, restore from the backup if none is good (a failed profile list never restores: it is asked again every 2 s during the wait), wait 90 s for an address, then the open hotspot `TimeMachine-XXXX` (fixed profile `gizzstream-setup`, 10.42.0.1) and the page. Every 300 s with a saved network and no page hit, the hotspot drops and the saved network is tried once. "Has a network" comes from NetworkManager (a non-hotspot device with an address), never `hostname -I`.
- **Menu.** `start_from_menu()` runs the same machine on thread `wifi-setup`; `leave()` (Stop) reconnects the saved network and ends it. `close()` ends it at once on shutdown.
- **Cable check.** Setup would share an uplink with the hotspot's clients, so it never runs beside Ethernet. On every entry to `starting`, an Ethernet address ends boot setup (online) and refuses a menu start (`refused("menu", "cable")`, S21k). Menu setup also ends if Ethernet comes up. A second Wi-Fi device never counts as a cable.
- **Messages.** The machine posts `("wifi", event, *args)` into the app inbox (`setup`, `phone`, `joining`, `joined`, `failed`, `trying`, `refused`, `left`); `Controller.on_wifi` turns them into screens S21a-S21k. A `refused` or `failed` notice holds the screen for 4 s; a `left` that arrives during the hold is acted on when it ends.
- **Page seam.** The page calls only `Setup.networks()`, `status()`, `seen()` and `join(ssid, password, hidden)`; see `docs/UI.md`, "The phone page: adding a page".
- **Secrets.** A password lives in the backup file, in `nmcli` argv for a moment, and in memory. It is in no log line, no error text, no page and no other file.

## Testing

- Run `~/.venvs/gizzstream/bin/python -m pytest test/`. Setup is in `DEVELOP.md`.
- `test/conftest.py` always replaces the Pi-only libraries and mpv with fakes, even on a Pi. It also records `os.system` calls instead of running them, except in `test_archivary.py`.
- The fake mpv raises on any command but `loadfile`. Add the command to the fake when a test needs it.
- `livemusic.py` cannot be imported in a test. Tests lift single functions out of its source with `ast`.
- `sonos.py` takes `discover`, clocks and speakers as arguments. Tests must not reach the real network.
- `render.py` tests call `Renderer.step()` with a fake clock and a fake display. They start no thread except where the thread itself is tested.
- `test/test_paper_engine.py` holds the paper engine's tests. It compares today's look push for push with a copy of the earlier renderer (`test/fixtures/paper_engine/`).
- `test/test_ui_app.py` holds the tests of the app, in keys named `test_<key>__<detail>`. `test/ui_fakes.py` holds the shared fakes (board and `Gpio`, a recording renderer, a blocking player, the app clock); it is a helper, not a test file. Tests drive `Controller.handle` and `step(now)` with the fake clock. Only the `r1` tests use the real `ui-app` and `ui-player` threads.
- `main.py` cannot be imported in a test, so `config.pick_ui` is tested instead. `tools/ui_switch.py` takes an injectable `run`, so no test runs `sudo`; tests set `HOME` to a temp folder.
- The skip window's tests are in `test_ui_app.py` and `test_ui_menus.py` (`skips`), with a room that lags 3 s. `test/test_ui_menus.py` also holds the menu tests, in keys named `test_<key>__<detail>`; its `classic` key reuses `MenuRun` from `test_sonos.py`. The menu rig is in `test/ui_fakes.py`.
- An AST test (`import_bound`) fails if a `ui` file (`menus.py` and `optionsfile.py` included) imports outside the allowed set at module level, or any `ui` file imports `livemusic`. `ui/text.py` may import `timemachine.showdata`, no other file may.
- `test/test_showdata.py`, `test/test_best_tape.py` and `test/test_best_tape_app.py` hold the ranking, the id refresh and the Sonos wait. Their records are real archive.org scrapes in `test/fixtures/best_tape/`; no test uses the network.
- `test/test_art_packs.py` holds the overlay, `art` and `tools/art_pack.py` tests. `push` takes an injectable `run`, so no test runs `ssh` or `rsync`; `HOME` is an empty temp folder, tests read only `timemachine/ui/art/`, `plans/viz-scenes/design/` and images they draw, and the design's `gizz_art.Overlay` is the reference for the overlay's pixels. The overlay's speed is tested against it as a ratio (within 2x), never as absolute milliseconds.
- `test/test_artists.py` holds the artist list tests: the shipped file, the reader, the filter and paging (archive.org answers are plain dicts, no network), the tool on an injected getter, the menu rows, names, years and start year, the footer's span, bars and triangle, and the docs. An autouse fixture resets `artists` and `theme.set_listed` around each test; a test that needs its own list points `artists.PATH` at a file in `tmp_path`.
- `test_archivary.py` runs `sudo`, uses the network and deletes cached tape data. It needs `GIZZ_ARCHIVE_TESTS=1`.
- Fakes do not prove the hardware works. The owner checks that on a box.

## Traps

- **An error in the main loop exits non-zero without waiting for threads, so systemd restarts it.** `run_event_loop` logs it, then calls `os._exit(1)`. `Archivary_Updater` is a non-daemon thread, and a plain exit would leave the process alive with a dead screen. An error that comes back at every start restarts the program for ever.
- **`COLLECTIONS` is a string in the file and a list in memory.** `save_options` converts the dict you pass in place, so pass a copy.
- **`utils.get_local_mode` never returns 2 or 3.** It calls `.split` on the list and hides the error. Building `Archivary` also calls it, and it may mount a USB stick with `sudo`.
- **Options are logged in full** by `config.load_options` and `livemusic.py`, Plex login details included. Do not paste device logs anywhere.
- **Startup fails if every archive is empty**: `max(year_list)` has nothing to work on.
- **`update.sh` installs upstream's code and the stale lock file**, replacing this fork. It is not maintained, and nothing calls it. Do not run it or enable `update.service` on a fork box.
- **The Stop hold starts an update.** Holding Stop about 5 s starts `gizzstream-update` through its unit (`stop_button_longpress`), as Menu > Update code does. The Month hold is no longer connected; `month_button_longpress` stays in `livemusic.py`, unused.
- **`update.sh` contains a phish.in API key.** Do not copy it into docs, logs or reports.
- **Broad `except` blocks hide failures** across the older code. A default value may be a swallowed error.
- **A double fault in an id swap keeps the new folder.** If the reload after a swap fails and putting the old folder back also fails, the new marked folder stays with `.old` beside it. The next boot keeps the new folder and drops `.old`.
- **Play waits while ids are swapping.** The reload runs under the archive lock, so a Play pressed then waits for it. On a Pi that is seconds.
