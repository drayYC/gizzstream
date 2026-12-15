---
brief: plans/ui-menus/BRIEF.md
briefSha256: 5ac8f9db174263a204e8f5fd4123d3dac4c8293e10165f25d0bcbf3d441a418b
validationSha256: 7de456f4dad37b4e85721eafbf4ac327ee23dd9c09f49dfcb245c266be2e6fd2
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: ui-menus (build 6 of 6)

size: standard
build-type: feature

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

`timemachine/ui/` covers the new `ui/menus.py` and `ui/optionsfile.py` (memo 1a). Owner choices: `MEMO.md` (answer: as recommended, 1a to 5a; AMENDMENTS M1 to M5). Implementation decisions: `AMENDMENTS.md` D-127 onward. Tasks: `PLAN.md`. Rulings 1 to 18 of the brief are settled; this spec does not reopen them or the memo. The brief's "Limits on the shared files" hold: `config.py` only the default and the options helper; `sonos.py` only early discovery and what the switch needs, no change to skip, poll or takeover rules; `updater.py` only ruling 9 (this design changes nothing in it, D-146); `livemusic.py` only rulings 14 and 15 (B10's stop before Shutdown and Restart follows from ruling 14 but goes beyond its text, so it is a route-back; it stays inside `run_month_menu`).

## TLDR

- A Month press on Dial, Playing, Paused, Ambient or the tape list opens S10. The levels (S10, S11, S16, S12, S13, Update) are pure states in a new `ui/menus.py` that `Controller` delegates to. Music never stops for a menu.
- Speaker switches in process on `ui-player` (stop old, get new, restore tape, track, position and play state, save). Artist (one band or ALL BANDS) saves and restarts with `os.execv`. Restart and Shut down run `sudo -n reboot|poweroff` after saving state. Each of the three stops the player first (guarded), so a Sonos room does not play on (D-160); for Restart and Shut down the stop runs at confirm and Shut down's sudo only after `ShutDown` ends (D-168).
- Every option the new UI writes goes through `optionsfile.update_options` (temp file, `fsync`, rename, every key kept); `save_state` writes the same way. `UI` defaults to `gizz`.
- Quick skips: `COALESCE` 0.6 s and a 4 s window after the newest jump, during which only presses move the shown track.
- Every Landing, Opening and Closing frame is pre-built except Landing 0-3 and Closing 0-2, earlier than the animation it feeds; `ui_demo` prints wait, skipped and built counts.
- Classic: the menu no longer pauses; a failing `player.stop()` no longer blocks Speaker or Artist; Shutdown and Restart stop the player just before `os.system` (B10).

## 1. Delta

### Added
| Path | What |
|---|---|
| `timemachine/ui/menus.py` | `Menus` (D-127): the levels of 2.1, `next_row` (D-131), row builders for S10, S11, S16, S12, S13. Standard library and `timemachine.ui` imports only, none of `states` at module level |
| `timemachine/ui/optionsfile.py` | `update_options(path, changes) -> dict` (D-136). Standard library only; imports nothing from `timemachine` |
| `test/test_ui_menus.py` | The keys of section 4 |

### Modified
| Path | Change |
|---|---|
| `timemachine/ui/states.py` | Menu states and Month routing (R2), `menu_from` and the `ambient` case of `_show_state` (D-129), `show` flag on `_toggle`/`_tap_skip` (D-133), `show_notice` with runtime text and the `month` notice removed (D-135), `on_rooms`/`on_info`/`on_update`/`on_switched`/`on_power`, the skip rule (R12), the pre-build triggers (R13) |
| `timemachine/ui/app.py` | Worker `ui-menu` (D-134); commands `switch`, `artist`, `halt`, `power`, `visuals`, `discover`, `info`, `update`; `App(restart=..., run=...)` (D-144); one cached jack player `App._jack`, seeded by the startup player when it is a `GDPlayer`, with one jack setup helper shared by `default_player` and the switch (D-138, D-162); a guarded `stop()` before the restart hook and, as `halt`, at the power confirm (D-160, D-168); `_holder` drops a superseded Landing (D-142); `artists_of` feeds Landing (D-150) |
| `timemachine/ui/adapters.py` | `save_state` via temp file, `fsync`, `os.replace` (D-137); Info readers (D-147); `PlayerAdapter` swap for the switch |
| `timemachine/ui/screens.py` | `main_menu` draws a `muted` row (D-132). Nothing else |
| `timemachine/ui/prebuild.py`, `anim.py`, `render.py` | Every frame but Landing 0-3 and Closing 0-2 built (R13); text keys and the rows 125-127 patch at push; `_Numbers` gains wait, skipped, built |
| `timemachine/ui/__init__.py` | The docstring also names `menus.py` and `optionsfile.py`. Nothing else |
| `timemachine/config.py` | `default_options()["UI"] = "gizz"`; `pick_ui` falls back to `"gizz"` for a missing key, unknown values still classic with a warning (memo 5a); re-exports `update_options` |
| `timemachine/sonos.py` | `find_rooms(..., on_found=None)` with a search id (D-140); the existing `SonosPlayer.close()` (`sonos.py:485`, today it only sets `_closed`) also clears its observer lists, and `_deliver` skips when closed (D-139, D-165). No skip, poll or takeover change |
| `timemachine/livemusic.py` | `run_month_menu` only: pause, resume, `resume_playback_on_exit`, `restart_expected` removed; `player.stop()` guarded inline in Speaker and Artist, and added guarded before Shutdown and Restart (B10); four INFO lines (D-151) |
| `tools/ui_switch.py` | `write_options` uses `optionsfile.update_options`, loaded by file path. Same CLI and exit codes |
| `tools/ui_demo.py` | `stat_line` adds wait, skipped, built N/M (D-143); pre-build runs in the app's order with `--in-order` (D-157) |
| `test/ui_fakes.py` | `MenuRig`, fake discovery, fake Info readers, fake sudo runner, fake restart hook (D-152). Fakes raise on anything not implemented |
| `test/test_ui_app.py`, `test/test_ui_render.py`, `test/test_sonos.py` | Pins of old behaviour updated in place (R11, AMENDMENTS "Tests updated"). Nothing deleted |
| `docs/UI.md`, `docs/Trixie Setup.md`, `docs/CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `README.md`, `agents/IMPLEMENTATION.md` | R16 |

### Removed
- The `month` notice (`states.py:51`) and `_month`'s notice path. `run_month_menu`'s pause and resume block and its two flags. Nothing else.

## 2. Architecture

### 2.1 States (each its own screen token; none has a HOLD row, so holds do nothing)

| State | Screen | Entered by | Knob turn | Select / Day press / Year press | Month | Leaves to |
|---|---|---|---|---|---|---|
| `menu` | S10 `main_menu` | Month on an origin (R2) | `next_row` | choose row | close | origin |
| `artist` | S11 `list_menu` | ARTIST | `next_row` | current: close; other: `switching` | S10 | S11c |
| `switching` | S11c `Boot(collection=...)` | another band | nothing | nothing | nothing | process replaced |
| `speaker` | S16 `list_menu` | SPEAKER | `next_row` (LOOKING and muted skipped) | current: close; other: switch (B8); SEARCH AGAIN | S10 | S16d notice, "Couldn't switch" notice |
| `info` | S12 `info` | INFO | closes (does nothing else, ruling 8) | closes | closes | S10 after any control or 60 s |
| `confirm` | S13 `confirm`, CANCEL selected | RESTART, SHUT DOWN | `next_row` | CANCEL: S10; confirm: `power` | S10 | `power` |
| `update` | `Boot` layout, record spinning (memo 3a) | UPDATE | nothing during the check (B5) | final status: S10 | final status: S10 | S10 |
| `power` | `ShutDown` (A9) or `Boot(("BE RIGHT","BACK"), ...)` | confirm | nothing | nothing | nothing | refusal notice, then S10 |
| `tapes` (exists) | S08 | TAPES | as today | as today | S10 when opened from TAPES (B4) | S10 or origin |

Origins (memo 4a): `dial`, `playing`, `paused`, `ambient`, `tapes`. Month on any other state (boot, loading, Travel, Landing, notices, confirms, sleep) does what it does today, minus the removed notice: nothing, and Sleep only wakes. From Ambient, S10 is a cut (`knob=True`), no Closing (D-130). Stop closes from any level; 30 s with no input closes from `menu`, `artist`, `speaker`, `confirm` (not from `info`, `update`, `switching`, `power`). Closing calls `_show_state(menu_from)`, redrawn from the current facts (D-129). Play/Pause, FFwd and Rew on `menu`, `artist`, `speaker`, `confirm` act as on Playing and change no screen (D-133); on `info` they only close Info (ruling 8); on `update`, `switching` and `power` they do nothing (ruling 9, B5, B8).

### 2.2 Threads

| Thread | New work |
|---|---|
| `ui-app` | Controller only. Posts and emits; no file, network, player or subprocess call (ruling 1, R1) |
| `ui-player` | `switch`, `artist` (save `COLLECTIONS`, guarded `stop()`, then restart hook), `halt` (guarded `stop()` at confirm), `power` (the sudo argv only: queued with `halt` for Restart, emitted when `ShutDown` ends for Shut down). Each is queued after `("save",)`, so state is saved first by queue order (D-134, D-160, D-168) |
| `ui-menu` (new, daemon) | `discover`, `info` reads, `update` (IP wait, `follow_update`), `visuals` save. Own FIFO, same `execute` dispatcher |
| `ui-loader`, `ui-prebuild`, `ui-renderer` | Unchanged threads. `ui-prebuild` gets jobs earlier (R13) |

Inbox messages to the controller: `("rooms", search_id, rooms, done)`, `("info", field, value)`, `("update", text, final)`, `("switched", ok, output, previous)`, `("power", ok, what)`.

## 3. Requirements

Each requirement's tests are in `test/test_ui_menus.py` under the keys named, unless another file is named.

**R1. Module and purity (ruling 1).** `menus.py` and `optionsfile.py` pass `import_bound`; `menus.py` imports no `states` at module level and nothing outside the standard library and `timemachine.ui`; `optionsfile.py` imports only the standard library. No menu handler calls a player, the network, a file or a subprocess on `ui-app`: each is an emitted command run on a worker. D-106 (nothing posted under a hold bar) still holds. Keys: `import_bound`, `threads`.

**R2. Navigation (ruling 2, memo 4a).** As 2.1: Month opens S10 on its first row from the five origins only; any knob moves one row per detent whatever `steps` says; hard stops at both ends; muted and searching rows skipped, the highlight staying when none is left that way; Select or a Day or Year press chooses on press-down; Month goes back one level and closes from S10; Stop closes from any level; 30 s closes; closing redraws the origin as it is now; BACK is last; `n/total`, scrollbar and second-row scrolling as SPEC; holds do nothing. Key: `nav`.

**R3. Music keeps playing (ruling 3).** Opening, moving in, going back in, and closing a menu emits no player command (a test shown to fail by a planted `pause` emit). Play/Pause, FFwd and Rew in a menu emit as on Playing and the menu stays open with the same row. A track that ends in a menu sets `play_state = "ended"`; the origin redraws it on close. Key: `music`.

**R4. S10 rows (ruling 4).** ARTIST, SPEAKER, RANDOM SHOW, TAPES, VISUALS, INFO, UPDATE, RESTART, SHUT DOWN, BACK, with SPEC values; UPDATE's value is "Get the latest version". TAPES counts the Dial's date when opened from the Dial, else the playing show's date, and is muted with one tape or none (D-132). Key: `rows`.

**R5. Saving (ruling 5, memo 1a).** `optionsfile.update_options(path, changes)`: realpath; a missing file starts as `{}` and is created at mode `0o600` (it can hold login values, D-166); a non-object raises `ValueError` and writes nothing; only the named keys change and every other key keeps its value and type; `json.dumps(indent=1)`; temp file in the target's folder with the old mode, `fsync`, `os.replace`, temp removed on error. `config.update_options` is the same function. `tools/ui_switch.py` loads it by file path and its existing tests (`test_ui_app.py:101-189`) pass unchanged. The app writes `COLLECTIONS` as a comma string and updates `config.optd` after a write. `adapters.save_state` writes temp, `fsync`, rename; a missing folder still raises (`test_ui_app.py:1084`). `config.save_options` and classic are unchanged. Key: `options`.

**R6. Artist, S11 (ruling 6).** Rows ALL BANDS, the installed bands by screen name (classic's `downloaded_collections` order and names), BACK; opens on the current row. ALL BANDS (B9, D-159, after classic's "All", `livemusic.py:1004-1005`): it is the current row when the set of `COLLECTIONS` equals the set of installed collections, and a band row is current only when `COLLECTIONS` is that one band and ALL BANDS is not current; with one band installed both match and ALL BANDS (the first row) wins (D-170). Choosing it saves every installed collection in `downloaded_collections` order and shows S11c as `Boot(("ALL","BANDS"), "Switching bands", "Back in a few seconds")` with no collection, so `screens.boot` draws the neutral record (`tex=None`, `screens.py:487`). The current row closes the menu. Another shows S11c with that band's record spinning, then on `ui-player`: save state, save `COLLECTIONS` with the helper (other keys kept), `stop()` in try/except (error logged by type only), call the restart hook; the order is asserted, and a `stop()` that raises still restarts (D-160). Key: `artist`.

**R7. Speaker, S16 (ruling 7).** Rows THIS BOX, rooms in discovery order, SEARCH AGAIN, BACK. While discovery runs a `searching` LOOKING row shows the dots after the found rooms and SEARCH AGAIN is hidden (design `SPEC.md:468`); none found gives a muted NO SONOS FOUND row. Rooms are added as `find_rooms(on_found=...)` reports them (D-140); a superseded search's rooms are dropped; the highlight stays on its item as rows arrive. Choosing the current output closes the menu. Another runs `switch` on `ui-player` (D-138): old `stop()` in try/except, error logged by type; new player (one jack player per process: `App._jack` is seeded by the startup player when it is a `GDPlayer`, else made once on the first switch to the jack, and never closed; its setup, the `pulse` device when `PULSEAUDIO_ENABLE` and the `playlist-pos` observer, is one helper shared with `default_player`, D-162; a room from the latest discovery); same tape, same track (mapped by title, else clamped), seek to the old position best effort, same play state; old `SonosPlayer.close()` so its late reports post nothing (D-139); save `SONOS_SPEAKER`; post `switched`. Then the S16d notice 2 s and back to the origin (B1). If the new player's constructor or `insert_tape` raises: notice "Couldn't switch" / "Still playing on [previous]", the old player is restored and plays on, nothing is saved (B2). With nothing loaded, the switch changes output and saves (B7). Keys: `speaker`, `discovery`.

**R8. RANDOM SHOW, TAPES, VISUALS, Info (ruling 8).** RANDOM SHOW closes the menu and starts S09. TAPES opens S08 with the S10 date; a tape from another band's row shows that band on Travel and Landing (D-115 fixed, D-150). VISUALS flips in place, takes effect at once (off: no Opening after the delay; on again: Opening returns), and saves `visuals` on `ui-menu` keeping the other `ui.json` keys (D-148, B6). Info shows Wi-Fi (`iwgetid -r`, else "Not connected"), IP, Version `gizzstream <.latest_tag> (<short SHA>)`, MAC; each reads on `ui-menu` with a 5 s limit, shows "..." until known and "unknown" on failure (D-147); a reader blocked 10 s never blocks `ui-app`; any control or 60 s closes Info to S10. Keys: `random_tapes`, `visuals`, `info`.

**R9. UPDATE (ruling 9, memo 3a).** On `ui-menu`: poll `get_ip` for up to 10 s on the injected clock (an exception counts as no IP); none shows "No network" and the unit is not started (no `run` call). Else `follow_update(show)` with each text shown in the Boot layout, record spinning. `offline` shows "No network"; "Update failed" only for the updater's real failures. `follow_update` returning `None` (its 200 s `FOLLOW_LIMIT`, `updater.py:820`) is a final state too: "Update failed", and any control then goes to S10 (D-163, route-back B11). Music plays on (no player command). During the check controls do nothing (B5); a final status stays until any control, then S10 (B3). `updater.py` is unchanged. Key: `update`.

**R10. Restart / Shut down, S13 (ruling 10).** CANCEL selected first; knobs move; Select or a knob press confirms; Month, Stop or 30 s cancels to S10. Confirm emits `("save",)` then `("halt",)`: on `ui-player` a `stop()` in try/except (error logged by type only), so the music stops at confirm (D-160, D-168). Restart: `Boot(("BE RIGHT","BACK"), "Restarting", ...)`, and `("power", "reboot")` is emitted with `halt`, so exactly `["sudo", "-n", "reboot"]` runs right after the stop. Shut down: "SEE YOU / SOON" with `ShutDown`; `("power", "poweroff")` is emitted only when the animation ends, a separate step (ruling 10, D-145), and runs exactly `["sudo", "-n", "poweroff"]`. A raising `stop()` still runs the argv. No shell. On `("power", False, what)` the player is stopped at its first track (`GDPlayer.stop` sets `playlist_pos` 0 and pauses, `GD.py:231-233`; Sonos `_stop` arms track 0, `sonos.py:897`), so the controller does what its own Stop does (`states.py:645-648`): `play_state = "stop"`, `track = 0`, position 0, `_burst` and `_verify_at` cleared; an origin of `playing` or `ambient` becomes `paused`, and the origin then draws Paused at track 1 (D-169). A non-zero exit or `OSError` wakes the backlight and shows "Couldn't restart" or "Couldn't shut down" with hint "Run install_service.sh once", then S10 (D-145). Key: `power`.

**R11. Default UI (ruling 11, memo 5a).** No `UI` key runs gizz; `"classic"` runs classic; an unknown value runs classic with a warning; `default_options()["UI"] == "gizz"`. The `month` notice is gone. Updated in place, not deleted: `test_ui_app.py:65-67`, `:86-90`, the month-notice tests `:2430-2512`. Keys: `default` (and those files).

**R12. Quick skips (ruling 12, D-141).** `COALESCE = 0.6`; `JUMP_WINDOW = 4.0`, pinned equal to `sonos.SKIP_TRUST_SECONDS` by a test. While `_pending["jump_to"] > 0`, a burst is open, or less than 4 s has passed since the newest `jump_to` returned, the shown track comes only from presses (neither `_step_play` nor `on_position` adopts). After that, the player's track is compared with the newest target only, and a failed jump shows the player's track. Scenarios on a fake room lagging 3 s after a seek: ten FFwd 0.5 s apart with jumps of 1.5 s and of 3.5 s each: the shown track never decreases and ends on start+10; five Rew go back five. With `COALESCE` 0.6 those 0.5 s presses form one burst, so a further case spaces ten FFwd 0.7 s apart (each its own jump) with jumps of 3.5 s: never decreases, ends on start+10, and is shown to fail on today's code (D-164). Updated in place: `test_ui_app.py:564-577`, `:1604-1677`, `:2368-2377`. Key: `skips`.

**R13. Pre-built transitions (ruling 13, memo 2a).**
- Built: Landing 4-15, Opening 0-21, Closing 3-11. Live: Landing 0-3 and Closing 0-2 (they blend the panel's last picture).
- A text frame carries a key of the view fields it draws (venue, cleaned title, n, N, tags, room, offline); at push, a key that differs from the current view draws that frame live. Rows 125-127 are patched from the current `frac` at push. Every pushed frame equals the live frame byte for byte.
- Opening 14-21 use a scene the builder makes and warms itself, equal to the live one (byte test).
- When: Landing record frames when the Dial settles on a date with a show (after the venue delay), a new settled date dropping the old holder, and at Select at the latest; Landing text frames once the tape is picked (track 0, `frac` 0); Opening record and scene frames when Playing starts, its text frames `OPEN_AHEAD` before Ambient; Closing when Ambient opens and again on a track change.
- At most one holder per kind (about 2 MB).
- Build 3's strip tests A3, A13 and A14 also run on the pre-built path (`test_ui_render.py:2327`, `:2793`, `:2811`, parametrised). Updated pins: `test_ui_app.py:2996`, `:3076`, `:3147`, `:3157`.
- REPORT item 4 gives the cause of the slower pre-built runs on unit 1; a cause in our code is fixed in this build.
- Key: `transitions`.

**R14. `ui_demo` numbers (ruling 13).** Per transition: fps, draw/push/wait mean and worst ms, skipped frames, `built N/M` (frames pushed from bytes out of those drawn), from the renderer's numbers. `test_ui_render.py:3420-3470` (`STAT_LINE`, numbers dict) updated in place. Key: `demo`.

**R15. Classic menu (rulings 14, 15).** `run_month_menu` sends no `pause` or `play` on open or close, for each exit (Cancel, Info, Artist cancelled, Speaker none) and play state; Stop, restart and update choices unchanged except B10. Speaker and Artist save and `execv` when `player.stop()` raises, on the jack fake and on a `SonosPlayer` whose `stop` raises. Shutdown and Restart call `player.stop()` in try/except (type logged only) immediately before `os.system`, after the `sleep(0.5)` (`livemusic.py:1087-1098`), so no gap is left in which `event_loop` could save state at track 0 (B10, D-171); T13 reads `event_loop` (`:775-889`, its `save_state` at `:855`, and whether the menu holds `free_event`) and reports whether it can save in that window, for REPORT item 5. The log lines emitted inside `run_month_menu` (`funcName == "run_month_menu"`) name no room or option value; `restart_with_speaker`'s existing line (`livemusic.py:1032`) is outside the limit and stays (D-161). `test_sonos.py:3263` becomes "opening sends nothing to a playing room". `MenuRun`'s lift list is unchanged. The `event_loop` redraw after close is confirmed by reading, in REPORT. Key: `classic` (with `MenuRun` imported from `test/test_sonos.py`; D-154).

**R16. Docs (ruling 16).** Per D-153 and `discovery-notes-classic.md` section 4:
- `docs/UI.md`: a new `## The menus` after `## The app` (states of 2.1, threads, the speaker switch); the default; the "next build" line and the month-notice row removed; the skip timings (0.6 s, 4 s); the pre-built ranges and moments; the `menus.py` row `exists`. Still exactly one `python` block and none in "Input model"; the `input.py` row still ends `| exists |`.
- `docs/Trixie Setup.md`: the new screen is the default; how to go back to classic.
- `README.md`: one line.
- `docs/CONTEXT.md`: Live now, the menu list, the default; `:56` (the "Not live" menus line), `:64` (music keeps playing, "Today it pauses"), `:66` (classic stays the default).
- `docs/ARCHITECTURE.md`: menu flow, speaker switch, skip rule, classic no-pause, `:9`, `:32`, `:86`, `:100`, `:115`, `:154`, Testing; the threads table gains a `ui-menu` row; `:38-39` (the `ui` import lines name `menus` and `optionsfile`); `:62` (the `ui-` daemon line covers `ui-menu`).
- `docs/CODEMAP.md`: the new files and counts.
- `agents/IMPLEMENTATION.md`: a dated `ui-menus` entry and the "Next planned build" line.
- No branch name in any doc.
- Tests: the existing docs tests (`test_ui_engine.py:137-143`, `:1574-1660`, `test_ui_input.py:1694-1729`, `test_ui_app.py:3619-3626`).

**R17. Denials (ruling 17).** A denied step stops its task; `denied: <step>` goes in `AMENDMENTS.md`; nothing is redone with another tool. Process only (PLAN).

**R18. Scope (ruling 18).** Section 7.

## 4. Required tests (`test/test_ui_menus.py`)

The suite passes with no failure and no skip, and each key has at least the count given. No real sleep over 10 ms; the fake clock drives `Controller.handle`/`step(now)`. The file alone runs in at most 25 s.

| Key | Min | Cases (brief "Validation" line in brackets) |
|---|---|---|
| `import_bound` | 2 | `menus.py`, `optionsfile.py` inside the bound; `optionsfile.py` stdlib only and `ui_switch.py` still imports no `timemachine` [R1] |
| `threads` | 3 | each menu command lands on its worker; handler under 5 ms while a worker blocks; nothing posted under a hold bar [R1] |
| `nav` | 14 | [Navigation] Month from dial, playing, paused, ambient (cut), tapes; nothing on notice, confirm, boot, Travel; sleep only wakes; one row per detent per knob with `steps=3`; hard stops; muted and searching skipped; Select/Day/Year choose; Month back and close; Stop from S11, S16, S13; 30 s; origin redrawn as now; holds do nothing; BACK last |
| `music` | 5 | [Music] no player command open/move/back/close (shown to fail); Play/Pause in S10 and S16; FFwd/Rew in S10 keep the row; track ends in a menu |
| `rows` | 4 | order and values; TAPES date from Dial vs playing; TAPES muted at 0 and 1 tape; UPDATE value |
| `options` | 8 | [Saving] keeps every key and type; temp, `fsync`, replace order; mode and symlink; missing file; non-object writes nothing; temp removed on error; `COLLECTIONS` as a string; `save_state` temp, `fsync`, replace and missing folder raises |
| `default` | 4 | [Default] no key gizz; classic; `Gizz` classic with a warning; `default_options` |
| `artist` | 7 | [Artist] rows; opens on current; current closes; another: S11c, save state, `COLLECTIONS` saved, `stop()`, restart hook, in that order; other keys kept; ALL BANDS: current when `COLLECTIONS` is the installed set (with one band installed, ALL BANDS is current and the band row is not, D-170), saves every installed collection, S11c neutral record (B9); a raising `stop()` still restarts |
| `speaker` | 12 | [Speaker] rows; LOOKING with SEARCH AGAIN hidden; NO SONOS FOUND; highlight holds as rows arrive; superseded search dropped; jack→room→jack same tape and track, saved, other keys kept; old `stop` raises still switches; unreachable room: "Couldn't switch", nothing saved, old plays on; one jack player (starts on the jack's startup player: jack→room→jack builds no second `GDPlayer` and runs the jack setup once); current output closes; old player's late report posts nothing; S16d 2 s then origin; nothing loaded (B7) |
| `discovery` | 3 | `on_found` fires as names are read; no callback gives today's result; an error is logged by type |
| `random_tapes` | 3 | Random closes and starts S09; TAPES opens S08 with the S10 date; another band's tape shows that band on Travel |
| `visuals` | 4 | [Visuals] off: no Opening after the delay; saved, other keys kept; on again works; failed save logs only |
| `info` | 4 | [Info] "..." then values; a reader blocked 10 s never blocks `ui-app`; failures read "Not connected"/"unknown"; any control or 60 s closes |
| `update` | 7 | [Update] no IP 10 s: "No network", no `run`; `offline`: "No network"; sudo refusal: "Update failed"; nothing on `ui-app`; controls dead during check; final status until a control, then S10; `follow_update` returns `None`: "Update failed", then a control goes to S10 |
| `power` | 7 | [Restart / Shut down] CANCEL default; cancel by Month, Stop, 30 s; restart exact argv after save; shut down `ShutDown` then exact argv after save; refusal notice and S10, with `play_state` "stop", track 0 and the origin drawn Paused (D-169); no shell; `stop()` at confirm after the save, Shut down's argv only after `ShutDown` ends (D-168), and a raising `stop()` still runs it |
| `skips` | 7 | [Skips] 1.5 s jumps; 3.5 s jumps; never decreases and ends +10; failed jump shows player's track after 4 s; 0.6 s coalesce; five Rew; `skips__spaced_0_7s_jumps_3_5s`: ten FFwd 0.7 s apart, 3.5 s jumps, never decreases, ends +10 (fails on today's code) |
| `transitions` | 8 | [Pre-built] each kind's built frames equal live; stale text key draws live; rows 125-127 patch exact; Opening scene equal; Landing queued at Dial settle and at Select at the latest; date change drops the old Landing; Opening queued at Playing start; one holder per kind |
| `demo` | 2 | `stat_line` has wait, skipped, built N/M; built count from the renderer |
| `classic` | 5 | [Classic] no `pause`/`play` over exits and play states; Speaker saves and restarts when `stop` raises (jack and `SonosPlayer`); Artist the same; lines logged inside `run_month_menu` hold no room name (D-161); Shutdown and Restart call `stop()` after the sleep and immediately before `os.system`, and a raising `stop()` still runs it (B10, D-171) |

19 keys, at least 109 tests.

## 5. Human checks

H1 to H7 are the brief's, with its commands, on unit 1. H6 also runs `tools/ui_demo.py --live` and `--in-order` once each, three times, for REPORT item 4.

## 6. Decisions beyond the brief (route-backs; the default applies if the owner says nothing)

- **B1. After S16d** (2 s): back to the screen the menu came from, as SPEC S16. Default: as stated.
- **B2. "Couldn't switch"** stays 4 s or until any control, then S16, so another row can be tried. Default: as stated.
- **B3. A final Update status** stays until any control (the 30 s menu close does not take it), then S10. Default: as stated.
- **B4. Month on the tape list** goes back to S10 when the list came from TAPES; opened by the Select hold, Month closes it as today (`test_ui_app.py:2180` kept). Default: as stated.
- **B5. During the update check** every control does nothing, Play/Pause included (ruling 9 over ruling 3). Default: as stated.
- **B6. A failed Visuals save** keeps the toggle for this run and logs one line; nothing on screen. Default: as stated.
- **B7. Choosing a room with nothing loaded** switches the output and saves it. Default: as stated.
- **B8. While a speaker switch runs** (seconds on Sonos), S16 stays with a LOOKING-style row in place of the chosen row's value and controls do nothing until it ends; on S11c and the Shut down and Restart screens controls do nothing. Default: as stated.
- **B9. ALL BANDS** (the brief names the row but gives it no behaviour). Default: it saves every installed collection, shows S11c with a neutral record and the name "ALL BANDS", and is the current row (choosing it closes the menu) when `COLLECTIONS` equals the installed set; classic's "All" (`livemusic.py:1004-1005`) is the precedent (R6).
- **B10. Classic Shutdown and Restart stop the player first** (ruling 14 removes the pause that used to leave a Sonos room paused before `sudo poweroff`/`reboot`). This goes beyond ruling 14's text ("Stop, restart and update choices are unchanged"): it changes the restart and shutdown choices. Default: a guarded `player.stop()` (type logged only) after the `sleep(0.5)` and immediately before each `os.system`, inside `run_month_menu` (R15, D-171). Without it a Sonos room plays on after the box is off.
- **B11. Update that never ends** (extends ruling 9, which names only sudo, git and branch failures as "Update failed"). Default: `follow_update` returning `None` after its 200 s `FOLLOW_LIMIT` shows "Update failed", and any control then goes to S10 (R9, D-163). Without it the controls stay dead (B5) with no way out.

## 7. Out of scope (each absent from the diff)

- Wi-Fi setup and the empty Wi-Fi profile guard, the Power button showing S13, show-data cleanup, favourites, removing classic, `~/.knob_sense` (ruling 18).
- `timemachine/updater.py` byte-unchanged (`git diff --quiet`). `timemachine/bin/trixie/install_service.sh`, `main.py`, `controls.py`, `GD.py`, `Archivary.py` untouched (outside `release:`).
- In `sonos.py`: `SKIP_TRUST_SECONDS`, `_step`, `_settle`, `_apply`, the poller and takeover; the stale `:840` docstring is left and noted in REPORT.
- In `livemusic.py`: anything outside `run_month_menu`. `config.save_options` unchanged.
- The upstream menu rows other than Update in the new UI (GZ-D-014, GZ-D-026). No new package.

## 8. Risks

| Risk | Answer |
|---|---|
| A swap to the jack returns `playlist-pos None` before mpv loads | Restore waits on the existing `insert_tape` return, then `seek_to`; a `None` read is not adopted inside the 4 s window (R12) |
| `GDPlayer()` stops pulseaudio | Made once (`App._jack`), never closed (D-138) |
| A late poll from the old room posts a stale track | `close()` and the closed check in `_deliver` (D-139) |
| Earlier pre-build still competes with Dial or Travel | The 0.25 s venue delay before a Landing build; one frame per step with a yield; H6 and the `--in-order` demo measure it; REPORT says what remains |
| The builder's scene at t=0 differs from the live one | Byte test; if it differs, Opening 14-21 stay live and REPORT says so (D-142) |
| `sudo -n poweroff` does not match the rule through the Trixie symlinks | A refusal shows the notice (R10); H7 checks on the box |
| `iwgetid` missing on Trixie | `OSError` reads "Not connected" (R8); H4 checks |

## 9. Security

- **sudo.** Literal argv lists, no shell, no user text; `-n` never prompts; only the rules at `install_service.sh:50-54`. Tests assert the exact argv and that `shell` is never set.
- **Options file.** Holds login values. `update_options` never logs or prints values; `ui_switch.py` prints only `UI`'s old and new value as today. Old file mode kept; realpath; temp in the same folder; atomic replace. No test or tool reads the real options file (`HOME` is `tmp_path`).
- **Logs.** Room names, Wi-Fi name, IP and MAC appear on screen only, never in a log line this build adds (classic's existing `livemusic.py:1032` line is outside the limit and kept, D-161). Errors are logged by type and code, never their text. Classic's new INFO lines name "this box" or "a room".
- No engineer opens `update.sh`. The owner's speaker log is never committed.

## 10. Dependencies, validation

- No new package. Python 3.11+, numpy, Pillow, SoCo as locked. `iwgetid` (wireless-tools) is used if present.
- **Validation plan.** `validation/` holds `plan.json`, `v1-ui-menus-tests-pass.py`, `no_network.py` and `v1-planted-pass.xml`. V1 is agent-run and `target_free`: the whole suite offline, read from JUnit XML, against the 19 keys and counts of section 4 (109 tests). Before the build it fails with `V1: no test from test/test_ui_menus.py passed`. Its planted pass is `synthetic`, because `test/test_ui_menus.py` does not exist at the base. Timed twice at the base: 169 s and 108 s; `timeout_s` 360. H1 to H7 of section 5 are human checks with the brief's commands. No check is owner-run.

Close limit: expected to exceed; Close cites the validator's run (R5).

</CRITICAL>
