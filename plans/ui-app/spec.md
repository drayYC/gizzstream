---
brief: plans/ui-app/BRIEF.md
briefSha256: 84e92080c9880c53f097af7cd1fd1dae9815823ae33235b210208fff1dc27020
validationSha256: bfcbf5655608d782782172e8233640911071e114f703267dbd68e772a2210782
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: ui-app (build 5 of 6)

size: standard
build-type: feature

release: timemachine/ui/
release: timemachine/main.py
release: timemachine/config.py
release: timemachine/controls.py
release: timemachine/sonos.py
release: timemachine/GD.py
release: timemachine/Archivary.py
release: tools/ui_switch.py
release: tools/ui_demo.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_ui_app.py

`timemachine/ui/` covers the changes to `theme.py`, `viz.py`, `render.py`, `anim.py` and `display.py`. Owner choices: `MEMO.md` (answer: as recommended, 1a to 6a) and `AMENDMENTS.md` M7 (FFwd on the last track). Implementation decisions: `AMENDMENTS.md` D-1 to D-56 (a later entry supersedes an earlier one it names). Tasks: `PLAN.md`. Behaviour the owner will notice that the brief and memo leave to us: `card-items.md`.

## TLDR

- `"UI": "gizz"` in the options file starts the new controller `timemachine.ui.app`. Anything else runs classic `livemusic` as today, and junk also logs a warning. `tools/ui_switch.py gizz|classic` flips the key and restarts the service.
- New modules: `ui/app.py` (threads, wiring, `main`), `ui/states.py` (the screen state machine, pure), `ui/adapters.py` (archive, players, network, date logic), `ui/settings.py` (`ui.json`), `ui/prebuild.py` (the transition builder thread).
- Players: `jump_to(index)` on both. Sonos gets the skip trust window (memo 3a) and a network-free `progress()`. Classic sees only the window.
- Renderer: the art-only frames of Landing, Opening and Closing pre-built as panel bytes, keyed on the show only (R12); a frame-rate tier per animation; a cheaper `viz.to_panel`; brightness 0.65.
- Tests go in `test/test_ui_app.py`, 16 keys and at least 101 tests (section 4). The owner checks H1 to H6 on unit 1. Over 15 files: the owner kept one build (memo 1a), and the tasks are isolated (PLAN).

## 1. Delta

### Added
| Path | What |
|---|---|
| `timemachine/ui/app.py` | `main(parms)`, `App` wiring: board, `Display`, `Renderer`, `GpioInput`, the threads of 2.2, the updater calls. Only module with `os._exit` |
| `timemachine/ui/states.py` | `Controller`: the states of 2.1, the hold policy, the screen token, the timers. Imports only `timemachine.ui` modules and the standard library |
| `timemachine/ui/adapters.py` | `DateModel`, `ArchiveAdapter`, `PlayerAdapter`, `UpdaterState`, `get_ip`, `load_saved_state`/`save_state` |
| `timemachine/ui/settings.py` | `Settings`, `load`, `save`, `validate_bands` |
| `timemachine/ui/prebuild.py` | `Prebuilt` holder and `Builder` (thread `ui-prebuild`) |
| `tools/ui_switch.py` | The switch CLI (3.1) |
| `test/test_ui_app.py` | Every key of section 4 |
| `test/ui_fakes.py` | Shared fakes: board and `Gpio` (moved from `test/test_ui_input.py`), recording renderer, blocking player, app clock. A helper, not a test file |

### Modified
| Path | Change |
|---|---|
| `timemachine/main.py` | Branch through `config.pick_ui`. A lazy `import timemachine.ui.app` only in the gizz branch |
| `timemachine/config.py` | `default_options()` gains `"UI": "classic"`. Adds `pick_ui(optd)` |
| `timemachine/controls.py` | `Time_Machine_Board(..., with_screen=True)`: `False` builds no `screen` and no LED. No other change |
| `timemachine/sonos.py` | Trust window (3.4), `jump_to`, `progress()` |
| `timemachine/GD.py` | `GDPlayer.jump_to` only |
| `timemachine/Archivary.py` | Optional `progress=None` callback on `Archivary` (and `GDArchive.load_tapes`), which classic does not pass |
| `timemachine/ui/theme.py` | `set_overrides(mapping)` / `overrides()`. `band`, `year_range` use it when `overrides=None`. `_fonts` becomes a `threading.local` cache |
| `timemachine/ui/scenes.py`, `ui/viz.py` | `band_scenes`, `show_scenes` fall back to `theme.overrides()`. `viz.to_panel` gets a Bayer tile cache and fewer float64 temporaries (byte-identical). `viz.py` and `scenes.py` sit under the same release prefix |
| `timemachine/ui/anim.py` | `moves_tier` class flag. `pre` field (`compare=False`) on `Landing`, `Opening`, `Closing`, whose runs use the pre-built bytes (R12). `Frame.panel: bytes \| None = None`. `Opening.align: int \| None` (the built angle index) |
| `timemachine/ui/render.py` | `_Tiers` per animation (R13). A `Frame.panel` is pushed with `Display.push_rotated(panel, 0, 0, 160, 128)` (R12). `_defer` waits for `Opening.align` (R12) |
| `timemachine/ui/display.py` | `brightness=0.65` default. `pack_panel(image, rotation) -> bytes` (dither, pack, panel order; pure, thread-safe; `viz` imported inside the function). No new push method: `push_rotated` already takes panel-order bytes and updates `shown` |
| `timemachine/ui/__init__.py` | Its one docstring keeps `viz.py`, `theme.py`, `scenes.py`, `records.py`, `docs/UI.md` (`test_ui_engine.py:137-143`, unchanged) and adds `app.py`, `states.py`, `adapters.py`, `settings.py`, `prebuild.py`. Its last line "The classic UI uses only the press guard in input.py" is reworded to say `UI: gizz` runs `app.py` and classic uses the press guard and the screen flags (D-56). Nothing else |
| `tools/ui_demo.py` | Default brightness 0.65. Landing, Opening and Closing go through `prebuild` by default. `--live` draws them per frame. Prints both timings with `--no-panel` |
| `test/test_ui_input.py` | Imports the fakes from `test/ui_fakes.py`. Tests unchanged in name and count |
| `test/test_ui_render.py` | The brightness default (D-41): `new_display` (`:69-73`) gains `kwargs.setdefault("brightness", 0.8)`, so the light asserts at `:558-573`, `:693-703`, `:811-1765`, `:3177-3274` stay at 0.8 unchanged; `test_demo_flags` rows `:3461`, `:3463`, `:3464` and the paste line `:3658` become `0.65`. Nothing else |
| `docs/UI.md`, `docs/Trixie Setup.md`, `docs/CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/DEPENDENCIES.md`, `agents/IMPLEMENTATION.md` | Section 3.11 |

### Removed
None. `test_sonos.py`, `livemusic.py`, `screens.py`, `text.py` and `input.py` stay byte-unchanged.

## 2. Architecture

### 2.1 States (brief list item 1)
`Controller` holds `state` and posts one request per screen change. Screen token = `f"{state}:{n}"`, where `n` grows on every screen change but not on a progress post. An event whose `screen` differs is dropped (R11).

| State | Request posted | In from | Out to (trigger) |
|---|---|---|---|
| S01 Boot | `Boot("Connecting to Wi-Fi")`; after 60 s `"Still looking for Wi-Fi"/"Check that the router is on"` | start | S02 (`get_ip` returns an address) |
| S02 Loading | `Boot("Loading shows"/"Almost there")` | S01 | S03 (progress reports a download), S04 (loaded) |
| S03 Collecting | `Collecting(collections, done, count)` | S02 | S04 (loaded) |
| S04 Dial | `Dial(...)`, `knob=True` on detents | S02/S03, date knob from S06/S07/S05/S18/S20 | S05 (Select, a show on the date), S06 (Select on the playing date and tape, R12; 30 s idle while playing, date reset), S08, S09, S14, notice |
| S05 Travel | `Travel(show, from_year)`, then `Landing(show, pre=...)` once the player reports playback | Select, S08 choice, S18 Select | S06 (Landing done), S04 (date knob; load goes on), S04 (Stop; load cancelled), S18 (20 s with no audio, or an error) |
| S06 Playing | `Spin(view)`; `Spin(view, seek=...)` while FFwd/Rew hold (S06e) | Landing, Closing, S04 timeout, R12, S07 Play | S07, S04, S20 (`ambient_delay_s` idle, `visuals`), S14 never while playing |
| S07 Paused/Stopped/Ended | `Spin(view, state=pause/stop/ended)` | pause (box or Sonos app, within 2 s), Stop, show end | S06 (Play), S04, S14 (60 min) |
| S08 Tapes | `Static("Tapes", tape_list)` | Select hold with 2 or more tapes | S05 (choose), the screen it left (BACK, Stop, Month, 30 s) |
| S09 Random | `RandomTrip(show, years)` then as S05 | Play hold | as S05 |
| S14 Sleep | `renderer.sleep()` / `wake()` | Day hold; 60 min with nothing playing | the screen it left (any control, which does nothing else) |
| S17/S18/S19, Rolled back, Month | `Static(name, notice(...))` | 3.6 | 3.6 |
| S20 Ambient | `Opening(view, pre)` then `Ambient(view, step, caption)`; `Closing(view, pre)` to leave | S06 | S06 (any control, which also acts; pause, stop or end), S04 (date knob) |

The hold policy returns a label only on S04, S06 and S07: Play `HOLD: RANDOM SHOW`, Day `HOLD: SCREEN OFF`, FFwd/Rew `HOLD: SKIP AHEAD`/`SKIP BACK` (only with a show loaded), Select `HOLD: PICK A TAPE` (only with 2 or more tapes on the dialled date). It returns `None` for everything else (D-11). Stop, Year and Month holds do nothing (GZ-D-014).

### 2.2 Threads (brief list item 2)
| Thread (daemon, named) | Does | May block on |
|---|---|---|
| `ui-app` | Reads `GpioInput.events` (`get(timeout=0.05)`), drains the app inbox (player, loader and builder results), runs `Controller.handle`/`step(now)`, posts to the renderer. Uses only the Dial snapshot, never the archive. Wrapped: any error logs and `os._exit(1)` | Only those two queue reads. Never the network, the player, `archive_lock` or a file |
| `ui-player` | Runs every `PlayerAdapter` call in order from its command queue. Reads `progress()` every 1 s when idle. Holds `archive_lock` around each archive read (`tape_dates`, `tape.tracks()`) | The player (`GD.play` can block without limit), the network, `archive_lock` |
| `ui-loader` | Waits for `get_ip`, builds `Archivary` with `progress`, builds the Dial snapshot and the `DateModel` under `archive_lock`, starts `Archivary_Updater`, then ends | The network, the disk, `archive_lock` |
| `ui-renderer` (existing) | Draws and pushes. `on_slow_scene` only puts a message in the app inbox | SPI |
| `ui-prebuild` | Builds one queued `Prebuilt` frame at a time (3.7) | Nothing but CPU. It checks the cancel flag between frames |
| `ui-input-tick` and gpiozero callbacks (existing) | `InputModel`. `hold_label` and `current_screen` read one attribute of a `Controller` snapshot | `GpioInput`'s own lock |
| Updater and the Sonos follow thread (existing) | As classic. The updater gets `archive_lock`, an app-owned `threading.Lock`, as its `lock`, wrapped in `adapters.OwnedLock` (R4, D-54) (classic passes the event-loop lock, `livemusic.py:1294, 1324`). When `last_update_time` changes, `ui-player` rebuilds the Dial snapshot under it on its next idle tick and sends it to the app inbox (D-47) | Their own I/O |

The main thread runs `main(parms)`: builds everything, starts the threads, then `join`s `ui-app`.

## 3. Requirements

Every key below is a test `test_<key>__<detail>` in `test/test_ui_app.py`. Counts are in section 4.

**R1. The switch** (ruling 1).
`config.pick_ui(optd) -> tuple[str, str | None]`:
- `MODULE != "livemusic"` gives `(MODULE, None)`, and `UI` is not read.
- Otherwise `UI` missing or `"classic"` gives `("livemusic", None)`, and `"gizz"` gives `("ui", None)`.
- Anything else, case included, gives `("livemusic", "<warning>")`, which `main.py` logs.
- `main.py` calls `timemachine.ui.app.main(parms)` for `"ui"` and otherwise runs as today.

`tools/ui_switch.py [--no-restart] gizz|classic`:
- Reads `$HOME/.timemachine_options.txt` without importing `config`. A missing file becomes `{}`, and a file that is not a JSON object exits 2 having written nothing.
- Sets `UI`, keeps every other key and value, and writes `json.dump(..., indent=1)` to a temp file in the same folder, then `os.replace`.
- Then runs exactly `["sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]` through an injectable `run` (no shell).
- Prints the old value, the new value, and whether it restarted.
- On a non-zero restart it prints the installer hint (`timemachine/bin/trixie/install_service.sh`) and exits 1, and the key stays written.
- A bad argument exits 2 and writes nothing.

Keys: `switch`

**R2. No clash** (ruling 3).
- `Time_Machine_Board(with_screen=False)` builds no classic `screen` and no backlight `LED`. Every other caller keeps `True`.
- The app builds the board with `mdy_bounds=None`, calls `setup_knobs` once the archive is loaded, and only then builds `GpioInput`. Controls on S01 to S03 are therefore not wired (B3).
- The app never sets `when_held` or `when_rotated`. One knob step moves the Dial one detent.
- `controls.py` gains no import.

Keys: `no_clash`

**R3. Boot to Dial to Playing** (ruling 5).
- The S01 to S03 texts and timings are as in the state table.
- `progress(done, total, count)` from `Archivary` drives `Collecting`.
- The Dial (`Dial` options per `docs/UI.md`):
  - Venue blank until 250 ms after the last detent.
  - First-run `hint` while `seen_dial_hint` is false.
  - The blink on Select with no show: `flash_off` twice, 150 ms.
  - `TODAY IN HISTORY` for 3 s after a Year press. A second press on that date goes to the next year with a show.
  - Year bars or the now-playing footer.
  - Day press moves to the next show only (memo 5a).
  - 30 s idle while playing goes to S06 with the dial reset to the playing show. Nothing playing means no timeout.
  - Stop on the Dial stops the player and stays on the Dial (B1).
- Travel: `Landing` is posted once the player reports playback, and the renderer holds it for 24 Travel frames.
  - 20 s with no audio, on the app clock, or a player error goes to S18.
  - A date knob during Travel goes to S04 and the load goes on.
  - Stop cancels: the worker drops the queued play and sends `stop`.
- Playing:
  - The SBD/FLAC chips and the Sonos room.
  - `OFFLINE` when playing and the position has not moved for over 3 s. Not while a player call is in flight (`GD.seek_to` sleeps 5 s) or `progress()` gives `None`; the 3 s count restarts when the call returns (D-48).
  - A pause from the Sonos app shows within 2 s.
  - Seek chip back 1.5 s after release.
- R12 is in the state table. `etree_state.json` is read at boot to place the Dial (no auto-play) and written in the classic format about every 5 s while a show is loaded.
- `updater.record_health()` runs once, after the first Dial or Playing frame is pushed (`renderer.stats()` frame count). `take_rollback_notice()` gives the Rolled back notice.

Keys: `flow`

**R4. Threads** (ruling 6).
- With a player whose `play` blocks for 10 s on an `Event`, `App.handle` of any event returns in under 5 ms. The real `ui-app` and `ui-player` threads are used, and the `Event` is released at the end.
- An exception in the `ui-app` loop calls `os._exit(1)` (monkeypatched) after one log line.
- All threads are daemons with the names of 2.2.
- Archive reads on `ui-loader` and `ui-player` hold `archive_lock`, the lock passed to `Archivary_Updater`. The `ui-app` thread never takes it: with the lock held by a test, `App.handle` still returns in under 5 ms (D-47).
- The updater's `lock` is `OwnedLock(archive_lock)`: `acquire(timeout)` records success per thread, and `release()` does nothing unless that thread's acquire succeeded. So the updater's `finally: release()` after a timed-out acquire leaves `ui-player`'s hold intact (D-54).

Keys: `r1`

**R5. Optimistic screen and coalesced skips** (ruling 7).
- Play/Pause flips the screen at once.
- Each FFwd/Rew tap moves the shown track, title and progress at once, clamped to the show.
- The worker sends one `jump_to(target)` once 250 ms pass with no FFwd/Rew tap. If it is busy then, it sends as soon as the current call returns.
- `jump_to(i)` always means "track `clamp(i)` from 0:00", on both players (D-43). So Rew on track 1 sends `jump_to(0)` and restarts it (SPEC), and taps that add up to no move restart the current track.
- Except on the last track (owner, M7): a burst whose net move is forward but clamps to the track shown when it began (that is, the last) sends nothing and changes nothing on screen, as classic `GD.next` and Sonos `_step` (D-55).
- The screen follows `progress()`. If the player's track still differs 3 s after the jump returns, the player's track is shown.
- `GDPlayer.jump_to(i)`: clamp to `0 <= i < len(playlist)`, then `seek_to(i, 0.0)`. For the current track this seeks to 0 with no 5 s sleep (`GD.py:296-323`).
- `SonosPlayer.jump_to(i)` (`seek(track=)` is 0-based, as in `_step`), with `_step`'s branches (D-44):
  - No show, or `_ended`: nothing.
  - `_armed`: sets `_slot = clamp(i)` and reports. No network, no window.
  - Otherwise `_must_reload` is checked as `_step` does. Outside the window, `_verified()` returning `None` (a takeover) sends nothing. Inside the window the room is not read (as `_look` within 1 s of a command); a takeover is still caught by polls and `_settle`.
  - Then one `seek(track=clamp(i))` on the coordinator, `_slot = clamp(i)`, and the window opens or extends (R6).
- FFwd/Rew holds seek +30 s / -15 s on `hold` and each `repeat`. A repeat is dropped while a seek is still running.

Keys: `r9`

**R6. Sonos skip trust window** (ruling 8, memo 3a).
- New `SonosPlayer` fields, set under `_book` after the seek in `_step`, `_fseek` (next-track case) and `jump_to`. Each seek restarts the window:
  - `_sent_slot`, `_sent_at`, `_sent_dir` (+1 or -1, the direction of this seek);
  - `_origin` (`_slot` before the first seek of a run, kept while the window stays open) and `_passed` (every slot sent in the run).
- Inside the window (`clock() - _sent_at < SKIP_TRUST_SECONDS`, strict):
  - `_step` and `jump_to` do not read the room and step from `_slot`. `_must_reload` is still honoured.
  - `_fseek` reads the room once. If it reports `_sent_slot`, the window closes and the seek goes on as today. Otherwise no seek is sent (D-46).
  - A kept poll (`_apply`) or a read is stale when its slot is in `old_side(_sent_slot, _sent_dir) ∪ {_origin} ∪ _passed`, minus `_sent_slot` (D-45). A stale slot does not change `_slot`. Any other slot is taken.
  - `old_side` is memo 3a's rule: behind `_sent_slot` after a forward seek, ahead after a back seek. For a run in one direction the added terms lie on the old side already, so 3a is unchanged. They matter only on a reversal (next, next, prev: a lagging poll reporting the origin or `+2` is ignored).
- The window closes early when a read reports `_sent_slot`. It is also cleared on `_arm`, `_reload_and_start`, a show end, and in `_settle` on a takeover. Closing clears `_origin` and `_passed`.
- `SKIP_TRUST_SECONDS = 4.0`. The clock is the player's existing injected clock.
- `progress() -> (position_s | None, duration_s | None, read_at)` returns what the last kept poll read, and `(None, None, read_at)` while the window is open (the old track's numbers are not shown). It never touches the network, and `get_prop` is unchanged.
- Every test in `test/test_sonos.py` passes, and the file is byte-unchanged.

Keys: `sonos_window`

**R7. Hold bar quiet** (ruling 9, memo 2a).
- From a control's first `hold_progress` (where the app calls `renderer.hold(label)`) until that control's `hold`, `tap` or `hold_cancel`, nothing is posted. The newest wanted request is kept and posted when the bar ends, or `renderer.release()` is called if nothing changed.
- After `hold` fires, the seek display posts on `hold` and `repeat` (S06e).
- A second control's `hold_progress` while a bar is up is ignored by the app.

Keys: `d106`

**R8. Holds and sleep.**
- Select hold goes to S08. With one tape there is no label, so the press is a tap.
- Play hold goes to S09.
- Day hold goes to S14, and audio is left alone.
- 60 min with nothing playing goes to S14 and, with the jack player, sets the audio device to `"null"` as classic does.
- In S14 any control (all labels are `None`) wakes to the screen it left and does nothing else.

Keys: `holds`

**R9. Ambient** (S20).
- Opens after `ambient_delay_s` with no input on S06 while playing and `visuals` is true. The timer restarts on any input or screen change.
- On a track change: `Ambient(view, step+1, caption=True)`. Every 180 s without one: `step+1, caption=False`. Progress posts keep the step.
- Any control closes and also acts (all labels are `None`), with `Closing` posted. A date knob goes straight to S04.
- Pause, stop or end posts `Closing`, then the paused or stopped `Spin` 0.6 s later.
- `on_slow_scene("Ambient", fps)` turns ambient off until restart. Other names are ignored.

Keys: `ambient`

**R10. Notices** (memo 6a). `screens.notice` in AMBER through `Static`:

| Notice | Text (title / message / hint) | Ends | Control while shown |
|---|---|---|---|
| S17 | `SONOS` / `Can't find <room>` / `Playing on this box instead.` | 4 s | closes, nothing else |
| S18 | `COULDN'T PLAY` / `<date>` / `Press SELECT to try again` | never | Select retries (S05). A date knob goes to S04. Others: nothing |
| S19 | `NO WI-FI` / `Can't reach the archive` / `Music resumes on its own` | when a retry works | Retries every 10 s on the worker, then plays on its own. Any control closes it |
| Rolled back | `UPDATE` / `Rolled back` / `The last update was undone.` | 5 s | closes, nothing else |
| Month | `MENU` / `Menus arrive in the next update` / `Classic screen: tools/ui_switch.py classic` | 4 s | closes, nothing else |

If the Month hint is cut when drawn, the engineer records a route-back in `AMENDMENTS.md` and does not reword it (D-23).

Keys: `notices`

**R11. Settings** (ruling 4, memo 4a).
- `~/.gizzstream/ui.json`, a JSON object. The defaults are `visuals: true`, `ambient_delay_s: 45`, `fps_cap: 20`, `seen_dial_hint: false`, `brightness: 0.65`, `bands: {}`.
- A missing or broken file means the defaults and one log line. A wrong-typed key gets its default.
- `bands` entries are checked (`validate_bands`): a known collection; `accent` and palette colours are 3 ints 0 to 255; palette has 4 colours; scene names come from `viz`'s scene table; `years` is 2 ints. A bad field is dropped with one log line.
- The checked mapping goes to `theme.set_overrides`.
- `save` writes a temp file in the folder, then `os.replace`. `seen_dial_hint` becomes true after the first Select that starts a show.
- `Display(brightness=settings.brightness)`.

Keys: `settings`

**R12. Pre-built transitions** (ruling 10, D-42).
- Only the art-only frames are pre-built: `screens.playing(s, rot, ui=0, k>0)` is `zoomed_record(art(collection, date), rot, k, accent)`, with no text and no progress. So the key is `(kind, collection, date)` plus the angle index for Opening, and track, `n`, `N`, `frac`, `sbd`, `flac`, `room` and `offline` never miss it.

| Kind | Pre-built frames | Angle | Live frames (text, blends) | Built when |
|---|---|---|---|---|
| Landing | 4-11 | `(i+1)*STEP` | 0-3, 12-15 | Travel starts (the show is known) |
| Opening | 4-13 | `k*STEP + turns[i]`, `k = 0` | 0-3, 14-21 | S06, `ambient_delay_s - 3` s idle |
| Closing | 3-8 | `i*STEP` | 0-2, 9-11 | Ambient opens |

- `Prebuilt(kind, collection, date, rotation, align=None)` holds `frames: dict[int, bytes]`, `ready`, `cancel()` and `cancelled`. `Builder(rotation)` takes `Display.rotation` from the app; `Builder.queue(p)` builds on `ui-prebuild` with `display.pack_panel(image, p.rotation)`, one frame per step, a 5 ms yield between frames. It tries `os.setpriority` +10 on its thread id and ignores failure. A show change cancels. Its scene and font state are its own (D-16).
- Opening (ruling 10, "starting when the spin reaches the angle it was built for"): `Opening.align = k` once its holder is ready. The renderer's `_defer`, on its own thread, reads the spin's angle index `round(shared[ANGLE]/STEP) % 36` and holds the request for `(k - index) % 36` frames, at most 35 (1.75 s). `_OpeningRun` snaps `start` to `k*STEP` when within 1e-6 and uses the bytes; otherwise (a slow tier skipped the frame, or not ready) it draws live from the held angle, as today.
- Push: a frame with `panel` keeps a lazy `image` callable (the live draw), which the hold bar, `_resend_whole`, fades and `_picture()` use. The panel path is taken only when no bar is up, the frame is not the run's first, and the push mode is not `ROWS`. It calls `Display.push_rotated(panel, 0, 0, 160, 128)`, which skips the dither, pack and transposing copy and still sets `shown` from a cheap `rot90` view. `ready` is honoured as today.
- A missing frame falls back to live for that frame. Pre-built bytes equal `display.pack_panel(live frame)` for every frame. The strip tests (`test_ui_render.py` A3/A13/A14, `test_ui_screens.py` `test_strip_parity`) pass with pre-built bytes injected.
- `tools/ui_demo.py` builds first, as the app does, and uses this path by default. `--live` draws every frame.

Keys: `prebuilt`

**R13. Tier per animation** (ruling 11).
- `_Tiers.enter(name, moves_tier)` runs on every `_begin`. A new kind starts at the tier it last held itself, else 20 fps, with an empty window.
- Requests with `moves_tier = False` (Landing, Opening, Closing, ShutDown) and crossfade frames run at the tier in force and add no samples.

Keys: `tiers`

**R14. Push cost** (ruling 12).
- `viz.to_panel` output is byte-identical to today's for every image, offset and size tested.
- `push_rotated(pack_panel(im, display.rotation), 0, 0, 160, 128)` sends the same wire bytes and leaves the same `shown` as `push_image(im)`, for rotations 90 and 270, with and without the psychedelic offset.
- REPORT item 5 gives the cause, from the Mac measurement of PLAN T7.

Keys: `push_cost`

**R15. Date logic** (brief list item 3, D-1).
- `DateModel` is reimplemented in `adapters.py`. It is not moved out of `controls.py`.
- For the same `conftest` archive and the same turn sequences it matches `controls.date_knob_reader`, driven by fake encoders, on the dialled date, `next_show` and the empty-day skip.
- Month clamps to 1..12, day to 1..31 and year to the archive's span, with no wrap. Feb 29 follows `date_knob_reader`.

Keys: `date_parity`

**R16. Import bounds** (ruling 2).
- An AST test over the module-level statements of each file in `ui/` (D-49): only `ui/app.py` and `ui/adapters.py` import modules outside `timemachine.ui`, the standard library, numpy and PIL. Imports inside functions are allowed; for `ui/display.py` that is its hardware set (`adafruit_rgb_display`, `board`, `digitalio`, `gpiozero`) and `timemachine.ui.viz`.
- No file in `ui/` imports `livemusic` at any level. `ui/__init__.py` is one docstring (`test_ui_engine.py:137-143` passes unchanged). `test_display_imports_light` (`test_ui_render.py:269-306`) passes unchanged, so `pack_panel` imports `viz` lazily.
- The existing import tests listed in PLAN pass unchanged.

Keys: `import_bound`

### 3.11 Docs (ruling 14)
- `docs/UI.md`:
  - A new `## The app`, after "Rendering" and before "Timing the engine": states (2.1), threads (2.2), settings, the switch, updating a gizz box over SSH.
  - The `app.py` row of the file table is marked `exists`, with rows for the new modules.
  - Brightness 0.65 at the three lines that say 0.8 (`:484`, `:527`, `:550`).
  - Still exactly one python block, and none in "Input model"; the `input.py` row still ends `| exists |` (`test_ui_input.py:1805-1832`).
- `docs/Trixie Setup.md`: a new last section `## Trying the new screen`, with the switch both ways.
- `docs/ARCHITECTURE.md`: Shape, Startup, Module deps, Threads and locks, Files on disk (`ui.json`), Players (the skip trust window, `jump_to`), New UI engine, Testing.
- `docs/CONTEXT.md`: Live now / Not live.
- `docs/CODEMAP.md`: counts and new files.
- `docs/DEPENDENCIES.md`: the `gpiozero` row names `ui/display.py` and `ui/app.py`.
- `agents/IMPLEMENTATION.md`: a `### <date> ui-app` entry above ui-render, and the stale "Next planned build" line fixed.

No branch name in any doc.

## 4. Required tests for the validation plan

All are in `test/test_ui_app.py`. The plan requires each key with at least the count given, and no failure or skip in the suite.

| Key | Min | Cases |
|---|---|---|
| `switch` | 9 | pick_ui: missing, classic, gizz, `Gizz` (warning), MODULE not livemusic; ui_switch: keeps keys and JSON, missing file, exact argv, `--no-restart`, non-zero restart (exit 1, key kept), bad argument / non-object file |
| `no_clash` | 4 | no screen/LED with `False`; default `True` unchanged; no `when_held`/`when_rotated`; one step one detent |
| `flow` | 13 | boot → loading → dial; 60 s Wi-Fi text; collecting from progress; select → travel → landing (≥ 24 frames, real `Renderer.step`) → spin; stop in travel; 20 s → S18; knob in travel (load goes on); 30 s idle reset; R12; Day press stages only; OFFLINE after 3 s; no OFFLINE while a 5 s `jump_to` is in flight; record_health once |
| `r1` | 4 | handler under 5 ms while play blocks 10 s; loop error → `os._exit(1)`; archive reads hold `archive_lock`, and the handler stays under 5 ms while a test holds it; `OwnedLock`: a timed-out acquire's `release()` leaves another thread's hold intact |
| `r9` | 9 | flip at once; 5 FFwd → 5 steps, one `jump_to(+5)`; busy worker sends after; player disagrees after 3 s; Rew on track 1 → `jump_to(0)`; FFwd ×1 and ×3 on the last track → no call, screen unchanged; GD clamp and `jump_to(current)` → `seek_to(current, 0.0)`; Sonos one `seek(track=i)` 0-based, current restarts; repeat dropped while seeking |
| `sonos_window` | 10 | lag 3 s: three `next()` 0.5 s apart reach +1, +2, +3; no `get_current_track_info` in window; stale poll at 2 s ignored, at 5 s taken; far-side report taken (3a); reversal (next, next, prev): lagging origin and +2 ignored; takeover seen; early close on sent slot; `_fseek` in window (sent slot read → seeks; old slot → no seek); `jump_to` armed (slot only, no call) / ended (nothing) / takeover (no seek); `progress()` makes no call and is `None` in window |
| `d106` | 4 | nothing posted while bar up; newest posted on end; release when nothing changed; seek posts after hold |
| `holds` | 6 | Select hold → Tapes; one tape → tap; Play hold → Random; Day hold → sleep; wake does nothing else; 60 min → sleep with `"null"` audio |
| `ambient` | 7 | opens after delay; not with visuals off; melt with caption; 3 min melt; control acts and closes; pause → Closing then Spin; slow guard Ambient only |
| `notices` | 6 | S17 4 s; S18 Select/knob/other; S19 retry and play; Rolled back 5 s; Month 4 s; other control only closes |
| `settings` | 7 | defaults; broken → defaults; wrong type; atomic write; seen_dial_hint; overrides reach `theme.band`; bad override dropped |
| `prebuilt` | 10 | Landing, Opening, Closing bytes = live; built off renderer thread; cancelled on show change; missing frame → live; angle mismatch → live; app flow hit: Select → Travel → Landing pushes frames 4-11 from the holder with a track title and `frac` that differ from build time; Opening waits `(k - index) % 36` frames on a real `Spin` then pushes 4-13 from the holder; a panel frame under a hold bar and `_resend_whole` use the lazy image |
| `tiers` | 3 | Landing 40 ms then Spin 10 ms: Spin at 20 fps from frame 1; short transitions add no samples; a kind gets back its own tier |
| `push_cost` | 3 | `to_panel` byte-identical, and `Display()` defaults to 0.65; `push_rotated(pack_panel(im))` = `push_image(im)`, wire and `shown` (4 setups); Bayer cache keyed by phase |
| `date_parity` | 4 | month/day/year sequences; next_show; empty-day skip; clamp, no wrap |
| `import_bound` | 2 | AST bound on module-level imports, function-level hardware imports in `display.py` allowed, `livemusic` at any level refused; `__init__` docstring only |

That is 16 keys and at least 101 tests. No real sleep is longer than 10 ms. The file alone runs in at most 20 s.

## 5. Human checks (owner, unit 1)

H1 to H6 are the brief's, with its commands. H5 also runs `tools/ui_demo.py --live` once, to compare against the pre-built path (REPORT item 4).

## 6. Decisions beyond the brief (route-backs; the default applies if the owner says nothing)

- **B1. Stop on the Dial while a show plays.** Gap: SPEC leaves it open. Default: stop the player and stay on the Dial, as Stop does everywhere.
- **B2. Holds on Ambient, Travel, notices and sleep.** Gap: SPEC names no holds there. Default: none, so every control acts at once (R10). A Select or Play hold during Ambient acts as a press. FFwd/Rew held during Ambient skip once and do not seek.
- **B3. Controls before the Dial (S01 to S03).** Gap: the design gives them none. Default: not wired, so pressing does nothing until the archive is loaded.
- **B4. Notice texts not in the design** (S18, S19, Rolled back): as in R10. Default: as written.

Other behaviour an owner would notice, each settled by the brief, the memo or classic parity, is listed for the approval card in `card-items.md` with its reason. Only its last item (the pre-build narrower than ruling 10) is a route-back, defaulting to R12.

## 7. Out of scope (each absent from the diff)

- Menus and every menu screen (S10 to S13, S16), Restart/Shutdown confirms, Menu > Visuals, and the Update row. The default stays `classic`.
- `timemachine/livemusic.py`, `test/test_sonos.py`, `ui/screens.py`, `ui/text.py`, `ui/input.py`, the references and the golden fixture.
- `controls.py` beyond `with_screen`. `GD.py` beyond `jump_to`. `Archivary.py` beyond `progress`.
- Any classic behaviour change other than the Sonos window. No new package.

## 8. Risks

| Risk | Answer |
|---|---|
| The builder thread competes with the renderer for the GIL and the CPU on a Pi 3 | One frame per step, a yield, a lower priority. H5 measures. If frames still go over 50 ms, REPORT says so and the live path stays as the fallback |
| Opening's start angle is missed at a 15 or 10 fps tier | The renderer waits for the built angle (R12); a skipped frame falls back to live per frame. REPORT counts hits from the demo |
| The cause of the push cost lies outside our code (SPI driver, PWM) | Ruling 12: report it. Only the byte-identical changes of R14 go in |
| `test_ui_input.py` fakes move | Same names re-exported. The test count is unchanged and checked by T3 |
| Real `GpioInput` tick thread uses `time.monotonic` | App tests feed `Controller.handle` directly. Only R4 uses real threads |

## 9. Security

**`ui_switch.py` restart.**
- The argv is a literal list, with no shell and no user text in it. `sudo -n` never asks for a password, and it fails if the rule is missing.
- The rule (`install_service.sh:50-54`) allows only that restart.
- Threats:
  - Tampering: a fake `sudo` earlier on PATH. Accepted, because it runs as the same user who could run anything anyway.
  - Elevation: none beyond the existing rule.
- Test: the exact argv, and `shell` never set.

**Options-file write.**
- The file holds Plex login values. The tool never prints or logs any value but `UI`'s old and new value.
- It writes with the same file mode as the original (`os.chmod` to the old mode, else 0o600).
- It resolves the path with `os.path.realpath` first, so a symlinked options file keeps its link and the target is replaced. The temp file is made in the target's folder and unlinked on any error (D-50).
- Atomic replace, so a half-written file is never read by the service.
- Tests:
  - Every other key is byte-equal after the round trip.
  - Nothing but `UI` appears in stdout.

**`ui.json`.** No secrets. Unchecked values are dropped before they reach drawing code. No engineer opens `update.sh`, and no log or test fixture holds a real option value.

## 10. Dependencies, validation

- No new package. Python 3.11+, numpy, Pillow, gpiozero 2.0, SoCo as locked.
- **Validation plan.** `validation/` holds `plan.json`, `v1-ui-app-tests-pass.py`, `no_network.py` and `v1-planted-pass.xml`. V1 is agent-run: the whole suite, read from JUnit XML, against the 16 keys and counts of section 4. Before the build it fails with `V1: no test from test/test_ui_app.py passed`. Its planted pass is `synthetic`, because `test/test_ui_app.py` does not exist at the base. H1 to H6 of section 5 are human checks. No check is owner-run.

Close limit: expected to exceed; Close cites the validator's run (R5).

</CRITICAL>
