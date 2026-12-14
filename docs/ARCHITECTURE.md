# ARCHITECTURE

Purpose: how the device program works and what breaks if you change it carelessly.
Style: technical only, short bullets, function names over line numbers. Files are listed in `docs/CODEMAP.md`, versions in `docs/TECHSTACK.md`, words in `docs/CONTEXT.md`. Source wins over this file.

## Shape

- One Python process on the Pi, started by systemd (`timemachine/bin/trixie/`). Console command `timemachine` runs `main.main`.
- `main.py` picks the app by the `MODULE` option: `livemusic.py` (normal) or `m78rpm.py` (78 rpm). They are separate copies of similar code. `m78rpm.py` is not maintained, so fixes to `livemusic.py` need not be copied to it.
- `livemusic.py` joins three parts: `controls.py` (hardware, screen, dates), `Archivary.py` (shows), and a player (`GD.py` or `sonos.py`).
- Separate commands, not part of the running app: `serve_options`, `calibrate`, `connect_network`.
- `cloud_server/` and `update_cloud_meta.py` are upstream server code, not maintained. The device does not import them.
- Boxes follow the `stable` branch, which the owner moves forward from `main` by hand. See Updates.

## Startup

1. Importing `main.py` parses arguments, loads the options file, and rewrites it.
2. `config.load_options` sets the time zone and runs two `sudo` LED commands (not on Ubuntu).
3. Importing `livemusic.py` **is** the program start. In order: board and screen, date range, `Archivary`, player, player observers, knobs, date reader, `controls.state`, button callbacks, "Powered by" screen, lock and event loop thread object.
4. `livemusic.main` restores the saved state. It starts `Archivary_Updater` only if `AUTO_UPDATE_ARCHIVE` or `UPDATE_COLLECTIONS` is set.
5. `event_loop` runs on the main thread until the program ends or an error in it restarts the program. With debug on, it runs in its own thread instead.

Changing artist or speaker saves the options and replaces the process with `os.execv` (`restart_with_options`). Nothing is switched live.

## Module dependencies

- `config` and `utils` import each other. Import `config` first; `utils` first fails.
- `controls` imports `Archivary` and `config`. `sonos` imports `Archivary` and `GD`. `livemusic` imports them all.
- `ui` modules import nothing from the rest of the package. `viz` imports `scenes` inside functions to avoid a circle.
- Inside `ui`, `anim` imports `screens`, `viz`, `records`, `text`, `theme` and `display` (for `pack565`). `render` imports `anim`, `screens`, `viz` and `display`. `display` imports only the standard library at the top.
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
| `ui-renderer` | the new UI's renderer: the only thread that draws and pushes to the panel. Not started by the app yet |

- Classic button presses pass a 120 ms `PressGuard` (`ui/input.py`) before their handler. A second press of the same button inside 120 ms is dropped.
- Never block in a gpiozero callback. It freezes every knob and button. Wrap new button handlers in `@button_handler`.
- `free_event` means "no handler is busy". Handlers wait for it, clear it, and set it when done. The event loop skips its work while it is clear. The menu holds it for as long as it is open.
- Waiting and clearing are two steps, so two handlers can rarely both get through. It is not a real lock.
- `lock` is shared by the event loop and `Archivary_Updater`.
- The screen and `state.set` have semaphores with a 5 s wait. Their decorators drop return values.
- The renderer's methods (`post`, `hold`, `release`, `sleep`, `wake`, `stats`) may be called from any thread. Each takes one short lock that guards only assignments. Nothing is drawn, pushed, logged or called back under it. A `Display` has no lock: only the renderer thread may call it after `start()`.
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
| `~/.timemachine_options.txt` | options, JSON; only upper-case keys are saved; can hold Plex login details |
| `<package>/metadata/etree_state.json` | last show, track and volume |
| `<package>/metadata/<collection>_ids/` | downloaded show lists, one file per period |
| `~/.etree_collection_names.json` | archive.org collection names |
| `~/.knob_sense`, `~/.screen_desc` | knob direction; screen quirks (`bgr`, `psychedelic_row`) |
| `~/.phishinkey` | phish.in API key |
| `~/archive` | shows stored on the box |
| `~/.gizzstream/update.json` | progress of the last update: `state`, `from`, `to`, `time`, `message` |
| `~/.gizzstream/healthy` | the commit the running program started on, or `unknown` |
| `~/.gizzstream/update.lock` | held with `flock` while an update or a recovery runs |
| `~/.gizzstream/update-in-progress.json` | the journal: an update is half done |
| `~/.gizzstream/rolled-back` | one-time notice; the program shows it once and deletes it |

- Show lists are written to a temp file in the same folder, then `os.replace`d. Keep that: `/tmp` is another filesystem on Trixie. The options file is not written this way.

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
- **Password-free restart.** The updater runs `sudo` with no terminal, so each of its calls uses `sudo -n`; the Stop hold and Menu > Update code start the update through it. The menu's Shutdown and Restart (in `livemusic.py`) run `sudo poweroff` and `sudo reboot` without `-n`, and the rule is what lets them through. `/etc/sudoers.d/gizzstream` allows exactly five commands: start `gizzstream-update` with `--no-block`, restart `timemachine.service` (with and without `--no-block`), `poweroff` and `reboot` with no argument. `install_service.sh` writes it, and must be run once on each box. An update never touches `/etc`.
- **Early rule check.** After `available` and before anything moves, `_require_restart_rule` runs `sudo -n -l systemctl restart timemachine.service`. If that fails the update ends `failed` with a message that names the installer. A pass does not prove the rule, because `sudo -l` also passes after a recent password or any other password-free entry. It does not run when the box is up to date, nor when an earlier cut update is put back.
- **Keep recovery small.** `updater.py` is replaced by git while it runs, and recovery must work when the rest of the package does not import. Imports stay at the top of the file, standard library only, nothing from the package. A mistake in this one file can disable updates and recovery.

## Archives and tapes

- `Archivary` splits the `COLLECTIONS` option: `Phish` to `PhishinArchive`, `Local_*` to `LocalArchive`, `Plex_*` to `PlexArchive`, anything else to `GDArchive` (archive.org).
- It merges them into `tape_dates` (ISO date to a list of tapes) and `dates` (sorted). `best_tape` takes the first.
- Each source subclasses `BaseTapeDownloader`, `BaseArchive`, `BaseTape` and `BaseTrack`. A new source needs all four roles and a branch in `Archivary.__init__`.
- Track lists load on first use of `tape.tracks()`, which may use the network.
- Set breaks are silent tracks inserted from `set_breaks.csv`, so track numbers include them.

## Players

- `GDPlayer` (a python-mpv `MPV`) plays on the box. `SonosPlayer` offers the same calls to a room through SoCo. They share **no base class**: a method the app calls must exist on both.
- `sonos.choose_player` returns the box player if no room is set, the room is not found in 10 s, or `SonosPlayer` cannot be built.
- Build `GDPlayer` only when needed. Building it runs `sudo service pulseaudio stop`.
- `SonosPlayer`: commands run one at a time under `_lock`. The screen loop reads remembered values and must never touch the network. Polls overtaken by a command are dropped.
- Some mpv calls do nothing on Sonos: setting properties, audio device, waiting for a property, event callbacks.
- `playlist-pos` becoming `None` means the show ended. The jack's volume is kept apart from the room's.
- Sonos gets FLAC up to 48 kHz / 24 bit, else MP3. Plex is refused, because its address holds an access key.

## Screen

- `controls.screen` draws with Pillow on one 160x128 image in fixed boxes, then sends the whole image to the ST7735R.
- The kernel drives the chip-select pin (`cs=None`). Claiming it fails on Trixie.
- `psychedelic_row` and `bgr` come from `ui.display.screen_flags()`, which reads `~/.screen_desc`. The classic screen and the new one read it the same way.
- `_getfontsize` measures a line break as a space when Pillow refuses to measure it, as newer `raqm` versions do. Drawing is unchanged: Pillow splits text at `\n` itself.

## New UI engine (`timemachine/ui/`)

Built and tested. The app uses the press guard in `input.py` and `screen_flags` in `display.py`; the rest is not used. No `UI` option exists yet. Contributor guide: `docs/UI.md`.

- Pillow and numpy only, except `input.py`, which is standard library only. Hardware libraries (`board`, `digitalio`, `adafruit_rgb_display`, `gpiozero`) are imported only inside `display.py`, on first use, so importing any module loads none of them.
- It is a pixel-exact port of `plans/ui-engine/design/`. A changed pixel fails the golden test.
- Scenes: no per-pixel Python loops, no float arrays made in `frame()`, random draws only in `setup()`, must work for any `Geom`.
- Art is fixed by the show. Use the engine's seeded stream, never `random` or the clock.
- Screens (`screens.py`) are pure functions of view dataclasses, checked against reference PNGs in `test/reference/ui/`. The app does not import them yet.
- **One renderer.** `render.Renderer` is the only code that draws and pushes. It runs one daemon thread, `ui-renderer`. Callers post a request (`anim.py`) and return at once; drawing never blocks input. A newer post replaces an unread one.
- **Push only what changed.** Changed rows, a fixed box or the whole screen, as each animation chooses. The first push of a run covers the whole picture. If a push fails, the whole picture is sent again, at most once a second.
- **Frame rate.** 20 frames a second, falling to 15 or 10 when frames cost too much, and back up when they cost less. A late frame is skipped and never queued. A scene that stays under 12 frames a second calls `on_slow_scene`.
- **Light.** `Display` owns the backlight (PWM on GPIO19, falling back to on/off, then none). Fades are timed from the clock, not counted in frames.
- **One hold bar rule.** Any post ends the hold bar. The app must not post progress while a button is held.
- **Errors.** A request that cannot be drawn is logged once, reported to `on_error` and dropped. The last good picture stays. A failed `ShutDown` still ends dark.
- The renderer is tried on the box with `tools/ui_demo.py`. Its frame rates on a Mac show late timers and say nothing about the renderer.

## Testing

- Run `~/.venvs/gizzstream/bin/python -m pytest test/`. Setup is in `DEVELOP.md`.
- `test/conftest.py` always replaces the Pi-only libraries and mpv with fakes, even on a Pi. It also records `os.system` calls instead of running them, except in `test_archivary.py`.
- The fake mpv raises on any command but `loadfile`. Add the command to the fake when a test needs it.
- `livemusic.py` cannot be imported in a test. Tests lift single functions out of its source with `ast`.
- `sonos.py` takes `discover`, clocks and speakers as arguments. Tests must not reach the real network.
- `render.py` tests call `Renderer.step()` with a fake clock and a fake display. They start no thread except where the thread itself is tested.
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
