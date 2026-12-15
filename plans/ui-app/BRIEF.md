# Brief: ui-app

size: standard
build-type: feature
prompt-token-budget: 85M

## Why

Fifth of six builds for the UI redesign (GZ-D-021). Builds 1 to 4 made the art engine, the
input model, every screen and the renderer, all tested but not used by the program. This
build writes the new UI's controller and wires it into the program behind the option `UI`
(GZ-D-023): with `"UI": "gizz"` the box boots, browses, plays and sleeps on the new screens;
the default stays `"classic"` until build 6 (menus) flips it. The owner wants to try the new
UI on unit 1 before build 6, so this build also adds a one-command switch.

It also carries the build-4 findings from the box (pre-built transitions, frame-rate tier
recovery, brightness 0.65) and the Sonos quick-skip fix (BUILD-ORDER "Classic fixes swept
into the UI builds"), which the classic UI gets too because `sonos.py` is shared.

## Facts about the repo (checked 2026-12-15 at `main` = `stable` = b15ca54, PR 7 merged)

- `timemachine/ui/` holds `theme.py`, `viz.py`, `scenes.py`, `records.py`, `input.py`,
  `text.py`, `screens.py`, `display.py`, `render.py` (906 lines), `anim.py` (802 lines).
  `docs/UI.md` "Rendering" documents the renderer API; `plans/ui-render/REPORT.md` item 1
  lists it: `Renderer(display, clock, fps_cap, on_slow_scene, on_error)`, `start/stop`,
  `post(request, knob=False)` (newest wins; `knob=True` skips the crossfade), `hold(text)`,
  `release()`, `sleep()`, `wake(request=None)`, `stats()`. Requests: `Static`, `Boot`,
  `Spin`, `Dial`, `Travel`, `RandomTrip`, `Landing`, `Opening`, `Ambient`, `Closing`,
  `ShutDown`, `Collecting`, `ListMenu`.
- ui-render D-106: any post ends the hold bar, so **the app must not post progress while a
  button is held**.
- `input.py`: `InputModel`, `GpioInput(board, hold_label, current_screen, clock)` puts
  `InputEvent`s on `GpioInput.events` (a `queue.Queue`), sets `when_pressed`/`when_released`
  on the eight buttons and `when_rotated_clockwise`/`_counter_clockwise` on the three knobs.
  The classic `when_held` and `when_rotated` must not be connected beside it (double turns,
  double holds). `docs/UI.md` "Input model" has the seven event kinds.
- `screens.ShowView` (`screens.py:44-60`): `collection, date, venue, track, n, N, frac, sbd,
  flac, room, offline, tapes, year_text`. `screens.dial(s, show_days, year_counts, hot,
  settled, now_playing, footer, top_left, hint, flash_off, roll)` (`:301`).
- `display.Display(upside_down, psychedelic_row, bgr, brightness=0.8, ...)` (`display.py:106`);
  `display.screen_flags()` (`:22`) reads `~/.screen_desc`.
- `render._Tiers` (`render.py:71-113`): one tier for everything; the window resets after a
  change or a gap over 0.5 s, so consecutive requests (Travel, Landing, Spin) share a window.
- `main.py:76-86` picks the module from `config.optd["MODULE"]` and calls `tm.main(parms)`.
  `config.default_options()` (`config.py:67-85`) has no `UI` key. The options file
  `~/.timemachine_options.txt` is **JSON**; `config.save_options` and
  `serve_options.save_options` keep keys they don't know.
- `livemusic.py` does all its work at import (board, classic screen, archive, player, knob and
  button wiring, `:1138-1296`), so it cannot be imported by the new app or by tests.
  Pieces the app needs and must not get by importing it: `get_ip` (`:899`, `hostname -I`),
  `set_date_range` (`:1151`), `start_player`/`follow_player` (`:1181-1208`), the
  `playlist-pos` observer (`:1211`), `run_event_loop`'s `os._exit(1)` on a loop error
  (`:1298-1314`), and `main`'s updater calls (`take_rollback_notice`, `record_health`,
  `Archivary_Updater`, `:1317-1336`).
- `controls.Time_Machine_Board.__init__` (`controls.py:390-396`) always builds the classic
  `screen` (its own ST7735 and backlight LED on GPIO19), which would clash with `display.py`.
- `controls.date_knob_reader` (`controls.py:210-366`) holds the date logic the Dial needs
  (`_skip_empty_dates`, `next_show`, `next_date`, `venue`, `shows_available`) but reads
  `RotaryEncoder.steps`.
- `Archivary.Archivary.__init__` (`Archivary.py:173-259`) loads all collections with no
  progress hook; `tape_dates` keys give the show dates; `year_list()` at `:261`.
  `Archivary_Updater(state, ..., scr=None, lock=None)` accepts no screen (`:2413`).
- Players: `GD.GDPlayer.seek_to(track_no, ...)` (`GD.py:296`) jumps once. `sonos.SonosPlayer`
  has `next`/`prev` (`sonos.py:826-830`) and no jump. Sonos skip path: `_look`
  (`:546-560`, skips the room read only within 1.0 s of our own command), `_step`
  (`:832-849`, `target = (self._slot if slot is None else slot) + delta`, so a stale room
  slot wins), `_fseek` next-track case (`:872-878`), `_settle` (`:698-717`) and `_apply`
  (`:719-756`; `:731-733` lets a kept poll move `_slot` back). Fake speaker:
  `test/test_sonos.py:173` (`seek` at `:1103` changes the reported track at once).
- The sudo rule (`timemachine/bin/trixie/install_service.sh:50-54`) allows
  `systemctl restart [--no-block] timemachine.service` without a password.
- Measured on unit 1 in build 4's checks (2026-12-14, `ui_demo.py`): Spin, Travel, Ambient,
  Boot about 20 fps; Landing 17.3 fps (draw 33.5 ms, worst 86 ms); Opening 15.0 (draw 34.7);
  Closing 18.0 (draw 30). Landing dropped the tier to 15 and the spin then stayed at 15 fps for
  the rest of the tour. Full-frame push 15 to 17 ms in the renderer (Travel push 25 ms) vs
  10.1 ms in `pi_bench`. Owner picked brightness 0.65.

A line number that has moved is a fact to correct, not a stop.

## Rulings (settled; not memo choices)

1. **Entry and switch.** `config.default_options()` gains `"UI": "classic"`. `main.py`
   starts `timemachine.ui.app.main(parms)` when `UI` is `"gizz"`, else `livemusic` as now;
   any other value logs a warning and runs classic. `tools/ui_switch.py gizz|classic` sets
   the key in the options file (keeping every other key and the file's JSON form), then runs
   `sudo -n systemctl restart --no-block timemachine.service` (inside the sudo rule), and prints
   what it did. `--no-restart` skips the restart. Classic is untouched in behaviour.
2. **Package layout (GZ-D-022).** `timemachine/ui/app.py` (the controller), `settings.py`
   (`~/.gizzstream/ui.json`, GZ-D-024), `adapters.py` (archive, player, network and date
   logic behind small interfaces). If `app.py` would pass about 800 lines, split the screen
   states into `timemachine/ui/states.py`. Nothing in `timemachine/ui/` imports `livemusic`.
   Only `app.py` and `adapters.py` may import from outside `timemachine/ui/` (`config`,
   `Archivary`, `GD`, `sonos`, `controls`, `updater`); the existing "screens import nothing
   else" tests stay.
3. **Board without the classic screen.** `controls.Time_Machine_Board` gets
   `with_screen=True`; the app passes `False` so only `display.Display` owns the panel and
   GPIO19. The app wires `GpioInput` and never sets classic `when_held`/`when_rotated`.
4. **Settings.** `settings.py` reads and writes `ui.json` with defaults `visuals: true`,
   `ambient_delay_s: 45`, `fps_cap: 20`, `seen_dial_hint: false`, **`brightness: 0.65`**
   (owner's pick), plus per-band overrides as `theme.py` already reads them. A missing or
   broken file means defaults and a log line; writes are atomic (temp file + rename). The
   `display.Display` default brightness also becomes 0.65 so the demo tool matches.
5. **What the app does (SPEC sections 3, 4, 5, 7; build 3's screens; build 4's requests).**
   - **S01/S02 boot and loading** while the network comes up (`hostname -I`, 60 s switch to
     "Still looking for Wi-Fi") and the archive loads on a worker thread; the record keeps
     spinning from S01 into S02.
   - **S03 collecting** when a collection's id list must be downloaded. If `GDArchive` loads
     collections one at a time, add an optional `progress(done, total, count)` argument to
     `Archivary` that classic does not pass; otherwise show `k/n` with the current band only.
   - **S04 Dial** with the reels (A12), day dots, venue, first-run hint (`seen_dial_hint`),
     no-show lines, the blink on Select with no show, "TODAY IN HISTORY" after a Year press,
     year bars / now-playing footer (GZ-D-011), 30 s idle back to Playing with the dialled
     date reset. The date logic is shared with classic by moving it out of
     `date_knob_reader` into a class that takes a date and deltas (classic keeps reading its
     encoders through it, behaviour unchanged), or, if that can't be done without touching
     classic behaviour, reimplemented in `adapters.py` with tests against the same archive
     fixture.
   - **S05 Travel → Landing → S06 Playing**, Travel at least 24 frames, 20 s timeout or an
     error to S18. Knobs during travel go to S04 and the load continues; Stop cancels.
   - **S06 Playing** and **S07 Paused / Stopped / Ended** with SBD/FLAC chips, Sonos room, the
     `OFFLINE` chip after a stall over 3 s, seek display while FFwd/Rew is held (S06e).
     A pause from the Sonos app shows within 2 s (existing `follow_play_state`).
   - **S08 Tapes** (Select hold) and **S09 Random show** (Play hold), both of which the Menu
     will also reach in build 6.
   - **S20 Ambient** (moved here from build 6 so the owner sees it when trying the UI):
     after `ambient_delay_s` idle on Playing with `visuals` on; melt on track change with the
     caption; melt every 3 min; any control acts and closes (R10); pause/stop/end closes; the
     slow-scene guard turns ambient off for the session. Menu > Visuals stays in build 6.
   - **S14 sleep** after 60 min with nothing playing or on Day hold; wake on any control,
     which does nothing else.
   - **Notices**: S17 (Sonos room not found, 4 s), S18 (couldn't play), S19 (no Wi-Fi while
     nothing plays), and "Rolled back" from `updater.take_rollback_notice()`.
   - **Month press** (menus are build 6): a notice "MENU" / "Menus arrive in the next
     update" / "Classic screen: tools/ui_switch.py classic". Stop hold, Year hold, Month hold
     do nothing (GZ-D-014).
6. **Threads (R1, SPEC 8.1).** One app thread reads `GpioInput.events` and player events and
   posts to the renderer; it never waits on the network or the player. A player worker thread
   runs every player call in order. Handlers return at once. The hold policy and screen token
   given to `GpioInput` are quick reads of app state. The app thread's loop is wrapped like
   `run_event_loop`: an error logs and `os._exit(1)` so systemd restarts it. Daemon threads,
   named.
7. **R9 optimistic screen, coalesced skips.** Play/Pause flips at once. FFwd/Rew move the
   counter, title and progress at once; rapid presses add up on screen and the worker sends
   one jump to the target track once presses stop for 250 ms (or at once if idle). Both
   players get `jump_to(index)`: `GDPlayer` via `seek_to`, `SonosPlayer` with one
   `seek(track=)`. The screen reconciles within 2 s; if the player disagrees after 3 s it
   shows the truth. R12: Select on the playing date and tape returns to Playing.
8. **Sonos skip trust window (classic-fixes ruling 1, now here).** After this player sends a
   track seek (`_step`, `jump_to`, or `_fseek` moving to the next track), for
   `SKIP_TRUST_SECONDS = 4.0` or until a read reports the slot that was sent: `_step` does not
   read the room and steps from `_slot`; `_fseek`'s next-track case uses `_slot`; a kept poll
   reporting another slot of this show does not change `_slot` (a takeover still counts). The
   window restarts on each seek. Injected clock. Classic `next`/`prev` get this too.
9. **D-106.** While any button with a hold is down, the app posts no progress or track
   updates; it posts the newest state on release.
10. **Pre-built transitions (owner's box numbers above).** Landing, Opening and the record
    part of Closing are built ahead into panel bytes, off the renderer's frame path:
    Landing for the show being fetched while Travel runs (Travel lasts at least 1.2 s; Sonos
    about 6 s); Opening for the playing show during the idle wait before ambient, starting
    when the spin reaches the angle it was built for (at most one turn, 1.8 s); Closing's
    shrink and text frames while Ambient runs, with only its first 3 dissolve frames blended
    live. Built on a low-priority named daemon thread in small steps so it never delays a
    frame or an input; dropped when the show changes. Same pixels as build 3's strips (the
    existing strip tests must pass on the pre-built path). `tools/ui_demo.py` uses the same
    path. Goal on unit 1: Landing, Opening and Closing hold 19 fps or better with no frame
    over 50 ms.
11. **Tier per animation.** The frame-rate tier belongs to the running animation: a new
    animation kind starts at 20 fps (or the tier it last held itself), short transitions
    (Landing, Opening, Closing, crossfade, ShutDown) never move the tier, and their frames are
    not counted in the next animation's window. Fixes the spin staying at 15 fps after a slow
    landing.
12. **Full-frame push.** Find why a whole-frame push takes 15 to 17 ms in the renderer (25 for
    Travel) against 10.1 ms in `pi_bench`; fix it if the cause is in our code and the fix is
    small, else report it.
13. **Updater and health.** `updater.record_health()` once the first Dial or Playing frame is
    on the panel. `Archivary_Updater` runs with `scr=None` and the app's lock. The new UI has
    no Update row until build 6; `docs/UI.md` says how to update a box on `gizz` over SSH.
14. **Docs.** `docs/UI.md` gets "The app" (states, threads, settings, the switch) and the
    brightness default; `docs/Trixie Setup.md` "Trying the new screen" (the switch and back);
    `docs/CONTEXT.md`, `docs/ARCHITECTURE.md` (Startup, Threads and locks, Players: skip trust
    window) and `docs/CODEMAP.md` updated; `docs/DEPENDENCIES.md` adds `ui/display.py` and
    `ui/app.py` as `gpiozero` users (left over from build 4).
15. **When auto mode denies a step, stop and ask the owner.** Do not redo the same change
    with another tool (Edit, Write, a script). In builds 3 and 4 engineers did exactly that
    four times despite this ruling. A denied step is written in `AMENDMENTS.md` as
    "denied: <step>" and the task stops there until the owner answers.
16. Out of scope: menus and every menu screen (S10 to S13, S16), Restart/Shutdown confirms,
    Menu > Visuals, flipping the default to `gizz`, and the classic menu's pause and Speaker
    fixes (all build 6). No change to classic behaviour except the Sonos skip window.

## Owner setup before the build

None. The Mac is on `main` (b15ca54). Quit Docker and other heavy apps before validation
(earlier validations timed out under load).

## Work (paths the build may touch)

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

`controls.py` may change only for `with_screen` and, if chosen, moving the date logic out of
`date_knob_reader`. `Archivary.py` only for the optional progress callback. `GD.py` only for
`jump_to`. `livemusic.py` is not released.

## Validation

- Agent-run: pytest over `test/` with the existing harness, read from JUnit XML (as in
  `plans/sonos/validation/`), passing only if the new `test/test_ui_app.py` tests ran and
  nothing failed. Before the build the check fails (no test file), so it carries a planted
  pass. Fake clock, fake board (buttons and knobs), fake display, fake players (jack and the
  Sonos fake speaker); no real sleeps over a few ms. Cover at least:
  - **Switch.** `UI` missing/`classic`/`gizz`/junk picks the right module; `ui_switch.py`
    keeps every other key, writes JSON, and calls exactly the allowed restart command.
  - **No clash.** In gizz mode no classic screen or LED is built, and no classic
    `when_held`/`when_rotated` is set (one knob step moves the Dial one detent).
  - **Flow.** Boot → Loading → Dial; Select → Travel (≥ 24 frames) → Landing → Spin; Stop
    during Travel → Dial; 20 s with no audio → S18; date knob during Travel → Dial while the
    load continues; 30 s idle on Dial while playing → Playing with the date reset; R12.
  - **R1.** A handler returns in under 5 ms while the fake player blocks for 10 s.
  - **R9.** Five quick FFwd presses show 5 steps at once and send one `jump_to(+5)`;
    disagreement after 3 s shows the player's track.
  - **Sonos window.** With a fake speaker that lags 3 s after a seek: three `next()` 0.5 s
    apart reach slot+1, +2, +3; no `get_current_track_info` inside the window; a stale poll
    at 2 s does not move `_slot` back, one at 5 s does; a takeover inside the window is
    seen; the window ends early when a read reports the sent slot; every existing Sonos test
    passes unchanged.
  - **D-106.** No post reaches the renderer while a hold button is down; the newest state is
    posted on release.
  - **Holds.** Select hold → Tapes (no bar with one tape), Play hold → Random show, Day hold →
    sleep; any control wakes and does nothing else.
  - **Ambient.** Opens after `ambient_delay_s`; track change melts with caption; any control
    acts and closes; pause from the player closes; the slow guard switches it off.
  - **Settings.** Defaults (brightness 0.65), broken file → defaults, atomic write,
    `seen_dial_hint` set after the first successful Select.
  - **Pre-built transitions.** Landing, Opening and Closing frames from the pre-built path
    equal the live ones (and build 3's strips); building happens off the renderer thread and
    is dropped on show change.
  - **Tiers.** Landing at 40 ms a frame followed by Spin at 10 ms: Spin runs at 20 fps from its
    first frame.
- Owner-run (human) checks on unit 1, after deploying the build branch:
  `ssh drayensor@timemachine1.local`, then
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/ui-app && ~/tm-env/bin/python tools/ui_switch.py gizz`
  - H1 (boot): screen dark, then the boot record fades in; Connecting / Loading; lands on
    the Dial. Knobs move one detent per click, reels roll, the day knob skips empty days.
  - H2 (play on the jack, then Sonos): Select → tunnel → landing → spinning record, music
    plays; Play/Pause flips at once; ten quick FFwd presses move exactly ten tracks and the
    screen keeps up; five Rew back five. On Sonos the same, each skip prompt, and a pause
    from the Sonos app shows on the box within 2 s.
  - H3 (holds): Select hold shows the hold bar then Tapes; Play hold → Random show; Day hold
    → screen off, any control wakes it without acting.
  - H4 (ambient): leave a show playing 45 s: the record opens into the art; a track change
    melts with the caption; any control brings the info back. Smooth to the eye.
  - H5 (numbers): `sudo systemctl stop timemachine && ~/tm-env/bin/python tools/ui_demo.py`:
    Landing, Opening, Closing at 19 fps or better, Spin at 20 after the landing; paste the
    block into the thread.
  - H6 (back to classic and stable):
    `~/tm-env/bin/python tools/ui_switch.py classic && git checkout --detach origin/stable && sudo systemctl restart timemachine`:
    the classic screen works as before, and on Sonos ten quick FFwd presses on classic now
    move exactly ten tracks.

## Brief's list (answer each in REPORT.md, in this order)

1. The app's states and what moves between them, as a table.
2. Threads and what each may block on.
3. How the date logic is shared with classic (moved or reimplemented) and why.
4. How each transition is pre-built, its memory cost, and Mac timings live vs pre-built.
5. What made full-frame pushes slower in the renderer than in `pi_bench`, and what changed.
6. Exact Pi commands to deploy, switch to `gizz`, run the demo, switch back to `classic`
   and return to `stable`.
