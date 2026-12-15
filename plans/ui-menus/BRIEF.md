# Brief: ui-menus

size: standard
build-type: feature
prompt-token-budget: 120M

## Why

Last of the six UI redesign builds (GZ-D-021). The new UI runs on unit 1 behind `UI: "gizz"`,
but a Month press only shows "Menus arrive in the next update". This build adds the menu
system (SPEC section 4; S10 to S13, S16) and makes `gizz` the default. It also fixes what the
owner found in build 5's box checks, plus the two classic-menu fixes swept into this build
(BUILD-ORDER "Classic fixes swept into the UI builds"). Classic stays selectable for at least
one release, and it is the gift box's fallback.

After this build is released, both units run the new UI.

## Facts about the repo (checked 2026-12-15 at `main` = `stable` = e9ee943)

- **App.** `timemachine/ui/states.py` (895 lines, pure `Controller`), `app.py` (605, the
  threads), `adapters.py`, `settings.py`, `prebuild.py`. `docs/UI.md` "The app" (`:570`).
  Decisions so far are `plans/ui-app/AMENDMENTS.md` D-57 to D-126. Continue from D-127.
- **Menu screens already exist** (build 3), as pure drawing functions in `screens.py`:
  `main_menu` (S10, `:584`), `list_menu` (S11/S16, `:610`), `confirm` (S13, `:651`),
  `info` (S12, `:674`), `notice` (`:689`), `tape_list` (`:714`), `switching` (S11c, `:504`)
  and `boot` (S13 layouts, `:480`). `RowView` kinds: `item`/`back`/`muted`/`searching`
  (`:63`). Renderer requests: `anim.ListMenu` (A17 plus the A6 dots, `anim.py:831`) and
  `ShutDown` (A9, `:768`).
- **Month press today:** the `"month"` notice (`states.py:51`) and `_month` (`:839`).
  Test `test_ui_app.py:2430` pins it.
- **Skips (R9).** `COALESCE = 0.25` (`states.py:31`) and `DISAGREE = 3.0` (`:32`).
  `_tap_skip`/`_flush_skip` (`:652-679`). `call_done("jump_to")` sets
  `_verify_at = now + 3` (`:291-298`). When that time passes with no burst open,
  `_step_play` adopts `_player_track` (`:611-614`). `on_position` adopts the player's track
  when no burst or verify is pending (`:248-264`). Jumps run one at a time on `ui-player`,
  and each Sonos jump takes seconds.
- **Pre-built transitions.** Only art-only frames are pre-built (`prebuild._draw`,
  `:40-49`): Landing 8 of 16 frames, Opening 10 of 22, Closing 6 of 12. Per D-120, Landing is
  built at the play dispatch, Opening `OPEN_AHEAD = 3` s before ambient (`states.py:38`,
  `:779-794`), and Closing when ambient opens (`:790`).
- **Ambient.** It already obeys `Controller.visuals` (`states.py:111`, `:775-777`), which
  comes from `ui.json` `visuals` (`settings.py:31`).
- **Options file.** `~/.timemachine_options.txt` is JSON. `config.save_options`
  (`config.py:142-166`) rewrites the file with only the keys it is given and changes their
  types. `tools/ui_switch.py` has its own keep-every-key JSON edit (`read_options` /
  `write_options`, `:33-58`). `config.default_options()` has `"UI": "classic"` (`:84`), and
  `pick_ui` falls back to `"classic"` (`:88-98`). Tests in `test_ui_app.py:65-76` pin this.
  Unit 1's file says `"classic"` explicitly.
- **Players.** `app.default_player` (`app.py:534-544`) calls `sonos.choose_player`
  (`sonos.py:997-1011`) once at start. That makes a `SonosPlayer` or calls `make_jack`.
  `GDPlayer.__init__` runs `sudo pulseaudio stop`. `sonos.find_rooms` and `choose_speaker`
  (`:122-132`) return rooms only at the end of discovery.
- **Updater.** `updater.follow_update(show)` (`updater.py:765-825`) starts
  `sudo -n systemctl start --no-block gizzstream-update`, sleeps while it follows, and holds
  each final text for 5 s. `STATUS_TEXTS` (`:735`): `offline` shows "No network" and
  `failed` shows "Update failed". `Updater.check` returns `offline` when `git ls-remote`
  fails.
- **sudo rule** (`timemachine/bin/trixie/install_service.sh:46-54`). It allows exactly:
  `systemctl start --no-block gizzstream-update`, `systemctl restart [--no-block]
  timemachine.service`, and `poweroff` / `reboot` with no arguments.
- **Saved state.** `adapters.save_state` writes `etree_state.json` in place (`:345-349`).
  A power cut mid-write loses the last show. Power cuts are real on these boxes: unit 1 lost
  its Wi-Fi profile to one on 2026-12-14.
- **Classic menu.** `livemusic.run_month_menu` (`:1036-1126`) pauses at open (`:1047-1053`)
  and resumes at close (`:1112-1118`). The Speaker branch (`:1066-1075`) calls
  `player.stop()` and then `restart_with_speaker`. `test/test_sonos.py:3123` `MenuRun` runs
  `run_month_menu` with fake globals; extend it rather than parse with `ast`.
- **Classic Speaker bug** (2026-12-13, unit 1, room "Office" with its speaker off). Menu >
  Speaker > "This box" snapped back to a half-drawn screen. `SONOS_SPEAKER` stayed "Office"
  and nothing restarted. The only log line was `Sonos pause failed: SoCoUPnPException 701`
  at menu open. No `menu ...: year knob steps` lines followed. The owner's log is on the Mac
  at `plans/classic-fixes/speaker-menu-log.txt` (untracked and excluded: read it, don't
  commit it).
- **Unit 1 numbers** (2026-12-15, `ui_demo.py`, pre-built / `--live`): Landing 17.3 / 17.3
  fps, Opening 16.4 / 17.1, Closing 14.5 / 18.2. The goal is 19. Pre-built Landing draws in
  17.6 ms against 33.4 live, yet runs at the same fps. The 979 ms pre-build runs during
  Travel/Landing and competes for the GIL.
- **Knob direction** comes from `~/.knob_sense`, a per-card setting read by
  `controls.get_knob_sense`. It is right on unit 1. Don't touch it.

A line number that has moved is a fact to correct, not a stop.

## Rulings (settled; not memo choices)

1. **Module.** The menu states live in a new `timemachine/ui/menus.py` (GZ-D-022). It is pure
   like `states.py`, and `Controller` delegates to it. Same import rules as build 5. Any
   network, player, file or subprocess call runs on a worker. The app thread only posts (R1).
   D-106 still holds.
2. **Navigation (SPEC "Menu system", GZ-D-012):**
   - Month opens S10 on its first row, from any screen except notices and confirms. From
     Ambient it goes straight to S10. From Sleep it only wakes.
   - Any knob moves one row per detent. The list has hard stops at both ends. Muted and
     searching rows are skipped.
   - Select, or a Day or Year knob press, chooses (on press-down).
   - Month goes back one level, and closes from the top level. Stop closes from any level.
     So does 30 s with no input.
   - Closing returns to the screen the menu came from, redrawn as it is now.
   - BACK is always last. `n/total`, the scrollbar and second-row scrolling are as SPEC.
   - Holds do nothing inside menus.
3. **Music keeps playing.** Opening, moving in or closing a menu sends no player command.
   Play/Pause, FFwd and Rew act as on Playing (with ruling 9) and leave the menu open.
4. **S10 rows, in this order:** ARTIST, SPEAKER, RANDOM SHOW, TAPES, VISUALS, INFO, UPDATE,
   RESTART, SHUT DOWN, BACK. Values are as SPEC. UPDATE's value is "Get the latest version".
   TAPES uses the Dial's date when opened from the Dial, else the playing show's date.
   **GZ-D-026:** the new UI keeps Menu > Update (the gift box gets fixes that way), which
   overrides GZ-D-014 for that one row. The other upstream leftovers stay out of the new UI.
   Classic keeps all its handlers.
5. **Saving options.** Every option the new UI writes (`SONOS_SPEAKER`, `COLLECTIONS`) goes
   through one keep-every-key helper in `config.py`: read the JSON, change the keys, write a
   temp file, `fsync`, rename. `ui_switch.py` uses the same helper. `config.save_options` and
   classic are unchanged. `adapters.save_state` also becomes temp file, `fsync`, rename.
6. **S11 Artist.** Rows are ALL BANDS, the installed bands by screen name (as classic's
   `downloaded_collections`), then BACK. The menu opens on the current band.
   - Choosing the current band closes the menu.
   - Choosing another shows S11c with that band's record spinning, saves `COLLECTIONS`,
     saves state, and restarts with `os.execv` as classic does.
7. **S16 Speaker, switched in process (no restart).**
   - **Rows:** THIS BOX, the rooms as found, SEARCH AGAIN, then BACK. While discovery runs
     (up to about 10 s), a `LOOKING` row shows the A6 dots. If no room is found, a muted
     "NO SONOS FOUND" row shows.
   - **Discovery:** add rooms as they are found if SoCo can report them early; otherwise add
     them at the end (SPEC allows both). The highlight stays on its item as rows arrive.
   - **The switch** runs on `ui-player`:
     1. Stop the old player. Its errors are logged and never stop the switch, so a room that
        is off can't block the move to the jack.
     2. Get the new player. One `GDPlayer` is made at most once per process and reused.
     3. Load the same tape at the same track, seek to the old position (best effort), and
        keep the play state.
     4. Save `SONOS_SPEAKER`, then show the S16d notice for 2 s and go back.
   - **If the new output fails:** notice "Couldn't switch" / "Still playing on [previous]".
     The old player carries on and nothing is saved.
   - Choosing the current output closes the menu.
8. **The other rows.**
   - **RANDOM SHOW** closes the menu and starts S09.
   - **TAPES** opens S08 (build 5). It is muted with one tape or none. Also fix D-115: a tape
     picked from another band's row shows that band on Travel.
   - **VISUALS** toggles in place and saves `visuals`.
   - **S12 Info** shows Wi-Fi name (`iwgetid -r`, or "Not connected"), IP, Version
     `gizzstream <.latest_tag> (<git short SHA>)`, and MAC. Values are read on a worker and
     show "..." until known. Info closes on any control (which does nothing else) or after 60 s.
9. **UPDATE row.** Statuses show on a notice-style screen with the record spinning, driven by
   `follow_update` on a worker.
   - **Not "Update failed" when the network just isn't up yet:** if the box has no IP, wait up
     to 10 s for one. If there is still none, show "No network" and don't start the unit.
     The unit ending `offline` also shows "No network".
   - "Update failed" is only for real failures: sudo refused, a git error, or a missing branch.
   - Music plays on while checking and while a final status shows. The updater's own restart
     ends the program as it does today.
   - During the check, controls do nothing. A final status is dismissed by any control.
   - (The 2026-12-14 cold-boot "Update failed" was the missing sudo rule, fixed in build 4.)
10. **S13 Restart / Shut down.**
    - The confirm opens with CANCEL selected. Any knob moves; Select or a knob press confirms;
      Month, Stop or 30 s cancels.
    - Save state first.
    - **Shut down:** "SEE YOU / SOON" with `ShutDown` (A9: the record slows over 2 s and the
      backlight fades), then `sudo -n poweroff`.
    - **Restart:** "BE RIGHT / BACK", then `sudo -n reboot`.
    - **If sudo refuses:** notice "Couldn't restart" / "Couldn't shut down", hint "Run
      install_service.sh once", then back to the menu.
11. **Default UI becomes `gizz` (GZ-D-023).**
    - `default_options()` and `pick_ui`'s fallback both become `"gizz"`.
    - A file that says `"classic"` stays classic, as an owner's choice. Unit 1 switches in
      the checks, and unit 2 is cloned from it.
    - Remove the `"month"` notice.
    - Tests that pin the old default, the notice or the 0.25 s coalesce are updated, not
      deleted. List them in AMENDMENTS.
12. **The screen never jumps back during quick skips** (owner, 2026-12-15). Ten FFwd presses
    0.5 s apart on Sonos ended right, but the screen showed track 4 midway. Likely cause:
    presses that far apart exceed `COALESCE`, so several jumps queue, and an earlier jump's
    3 s check fires while a later one is still queued or running. It then adopts the room's
    in-between track. Confirm or correct this in REPORT.
    - **Rule:** while any `jump_to` is queued, running, or under 4 s since the newest one
      returned, the shown track comes only from the presses. After that, reconcile against
      the newest target only.
    - `COALESCE` becomes 0.6 s, so presses about 2 a second become one jump.
    - A jump that really failed still shows the player's track once the window ends.
13. **Transitions at 19 fps (goal, not a merge blocker).**
    - Pre-build every frame of Landing, Opening and Closing, text and blend frames included.
      The exception is Closing's first 3 frames, which blend the live scene.
    - Pixels equal the live path. Build 3's strip tests run on the pre-built path.
    - Build earlier, so the pre-build never runs during the animation it feeds:
      - Landing: when the Dial settles on a date with a show (after the venue delay), rebuilt
        when the date changes, and at Select at the latest.
      - Opening: when Playing starts.
      - Closing: when ambient opens, as now.
    - Hold one show's set per kind at most (about 2 MB).
    - Report why pre-built Opening and Closing ran slower than live on unit 1, and fix it if
      the cause is in our code.
    - `tools/ui_demo.py` prints, per transition: fps, mean and worst ms for draw, push and
      wait, and the pre-built frame count.
14. **Classic menu no longer pauses** (classic-fixes ruling 3).
    - Drop `run_month_menu`'s pause at open and resume at close, along with
      `resume_playback_on_exit`.
    - Stop, restart and update choices are unchanged.
    - Confirm that `event_loop` draws a track that changed while the menu was open, right
      after the menu closes.
15. **Classic Speaker > "This box"** (classic-fixes item 3).
    - Find the cause from the code and the owner's log, and fix it.
    - In every case, an error from `player.stop()` must not keep the switch from saving and
      restarting.
    - If the cause can't be pinned down, add logging on that path and say so in REPORT.
16. **Docs.**
    - `docs/UI.md`: a new "The menus" section, the new default, and the "next build" line
      removed.
    - `docs/Trixie Setup.md`: the new screen is the default, and how to go back to classic.
    - `README.md`: one line.
    - `docs/CONTEXT.md`, `ARCHITECTURE.md` (menu flow, speaker switch, the skip rule, classic
      no-pause) and `CODEMAP.md`.
17. **When auto mode denies a step, stop and ask the owner.** Don't redo the same change with
    another tool (Edit, Write, a shell redirect or a script). Engineers did exactly that in
    builds 3, 4 and 5 despite this ruling. Write "denied: <step>" in `AMENDMENTS.md` and stop
    that task until the owner answers.
18. **Out of scope:** Wi-Fi setup and the empty Wi-Fi profile guard (build 7), the Power
    button showing S13, show-data cleanup, favourites, removing classic, and `~/.knob_sense`.

## Owner setup before the build

None. The Mac is on `main` (e9ee943). Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: timemachine/config.py
release: timemachine/sonos.py
release: timemachine/updater.py
release: timemachine/livemusic.py
release: tools/ui_demo.py
release: tools/ui_switch.py
release: docs/
release: README.md
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_ui_menus.py

Limits on the shared files:
- `config.py`: only the default and the options helper.
- `sonos.py`: only early discovery and what the switch needs. No change to skip, poll or
  takeover rules.
- `updater.py`: only ruling 9.
- `livemusic.py`: only rulings 14 and 15.

## Validation

- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if the new `test/test_ui_menus.py` ran and nothing failed. The file doesn't exist
  before the build, so the check carries a planted pass. Use the fakes in
  `test/ui_fakes.py`, a fake clock, and no real sleep over a few ms. Cover at least:
  - **Navigation:** ruling 2 rule by rule, from Dial, Playing, Paused and Ambient. No menu
    from a notice or confirm. Sleep only wakes.
  - **Music:** no player command from opening, moving in or closing a menu. Play/Pause and
    FFwd/Rew work inside and leave the menu open.
  - **Speaker:**
    - jack to room to jack in process: same tape and track, `SONOS_SPEAKER` saved, every
      other option key kept;
    - an old room whose `stop` raises still switches;
    - an unreachable new room shows "Couldn't switch" and saves nothing;
    - the highlight holds its item as rows arrive;
    - one `GDPlayer` at most.
  - **Artist:** the current band closes; another saves and calls the restart hook after
    saving state.
  - **Visuals:** off means no Opening after the delay; the setting is saved; turning it on
    again works.
  - **Info:** a reader that blocks 10 s never blocks the app thread.
  - **Update:** no IP for 10 s gives "No network" and the unit is not started; `offline`
    gives "No network"; a sudo refusal gives "Update failed"; nothing runs on the app thread.
  - **Restart / Shut down:** CANCEL by default; confirming runs exactly `sudo -n reboot` or
    `sudo -n poweroff` after saving state; a refusal shows the notice.
  - **Saving:** the options helper and `save_state` keep every key and write via
    temp file + rename.
  - **Default:** no `UI` key runs gizz; `"classic"` runs classic.
  - **Skips:** a fake room that lags 3 s after a seek, jumps that take 1.5 s, ten FFwd 0.5 s
    apart: the shown track never decreases and ends on start+10. A failed jump shows the
    player's track after the window.
  - **Pre-built:** every pre-built frame equals the live one and build 3's strips. Landing
    starts on Dial settle and Opening at Playing start. A date change drops the old Landing.
  - **Classic** (with `MenuRun`): no `pause` or `play` command from opening and closing the
    menu; the Speaker branch saves and restarts when `player.stop()` raises.
- **Owner-run (human) checks** on unit 1 (Sonos room "Office"), on the build branch:
  `ssh drayensor@timemachine1.local`, then
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/ui-menus && ~/tm-env/bin/python tools/ui_switch.py gizz`
  - **H1 (menu):**
    - Month opens it while a show plays.
    - Every knob scrolls one row per click and stops at both ends.
    - The music never pauses. Play/Pause and FFwd work inside.
    - Month backs out, Stop closes, and 30 s closes.
  - **H2 (Speaker):**
    - Office to This box to Office: each shows "SPEAKER CHANGED", the music carries on at
      the same track, and LOOKING dots show while searching.
    - Then with the Office speaker off, This box still works.
  - **H3 (Artist, Tapes, Random, Visuals):**
    - Switch to another band and back.
    - Tapes and Random show work from the menu.
    - Visuals Off: no art after 45 s. On: the art returns.
  - **H4 (Info, Update, Restart):**
    - Info shows Wi-Fi, IP, version with SHA, and MAC.
    - Update says "Up to date".
    - Restart: CANCEL is highlighted first; confirming restarts.
    - As soon as the box is back, Update shows "No network" or "Up to date", never
      "Update failed".
  - **H5 (skips):** on Office, ten FFwd presses about 2 a second: the counter only goes
    forward and ends ten on. Five Rew presses go back five.
  - **H6 (numbers, goal only):**
    `sudo systemctl stop timemachine && ~/tm-env/bin/python tools/ui_demo.py`, then
    `sudo systemctl start timemachine`. Paste the block.
  - **H7 (classic, then shut down):**
    - `~/tm-env/bin/python tools/ui_switch.py classic`: the classic menu doesn't pause the
      music, and Speaker > This box with the Office speaker off moves to the jack.
    - Set Speaker back to Office.
    - `~/tm-env/bin/python tools/ui_switch.py gizz`.
    - Last, Menu > Shut down: the record slows, the screen fades, and the box turns off.
      Plug it back in.

## Brief's list (answer each in REPORT.md, in this order)

1. The menu states and what moves between them, as a table.
2. The speaker switch: what happens to each player, and what fails safe.
3. The cause of the jump-back on quick Sonos skips, and the rule now.
4. Why pre-built Opening and Closing were slower than live, what changed, memory held, and
   Mac timings live vs pre-built.
5. The cause of the classic "This box" bug (or the logging added), and the `livemusic.py`
   lines changed.
6. Tests changed because they pinned old behaviour.
7. Exact Pi commands to deploy, switch classic/gizz, and return to `stable`.
