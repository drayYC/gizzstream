# Discovery notes: classic menu fixes and docs (ui-menus, rulings 14, 15, 16)

Read-only. Repo `/Users/drayensor/dev/gizzstream`, `main` = e9ee943. The owner's log was read, and no option values are quoted. The log holds no option lines at all.

## Brief claims checked

- `run_month_menu` at `livemusic.py:1036-1126`: CONFIRMED. `def` is `:1036`, the last line `free_event.set()` is `:1126`.
- Pause at open, `:1047-1053`: CONFIRMED, with a small drift. The `try:` is `:1047`. The pause block runs `:1049-1055`: `player.pause()`, `PAUSED_AT`, `PLAY_STATE = PAUSED`, `state.set`, `playstate_event.set()`, `resume_playback_on_exit = True`. `:1038` is the flag's initial value.
- Resume at close, `:1112-1118`: CONFIRMED. It sits in the `finally` (`:1109`). The `if` is `:1112`, `PAUSED` is checked at `:1114`, `PLAYING` is set at `:1115`, `play(wait=False)` is `:1117`, and `playstate_event.set()` is `:1118`.
- Speaker branch, `:1066-1075`: DIFFERS. It is `:1071-1080`. `:1066-1069` is the Artist branch, which also does `shutdown_or_restart = True`, then `player.stop()`, then `restart_with_collections`.
  - Speaker branch: `player = current_state.player` (`:1072`), `running` (`:1073`), `sonos.choose_speaker(...)` (`:1074`), `if new_speaker is None: continue` (`:1075-1076`), `shutdown_or_restart = True` (`:1077`), `player.stop()` (`:1078`), `restart_with_speaker(new_speaker)` (`:1079`), `return`.
- `MenuRun` at `test/test_sonos.py:3123`: DIFFERS by one line. It is `class MenuRun:` at `:3124`, up to `:3189`. The harness is `lift()` (`:2821`), `FakeScreen` (`:2831`) and `JackPlayer` (`:2846`).
- Other facts (not asked, but checked):
  - `config.py:85` `d["UI"] = "classic"` and `:94` `optd.get("UI", "classic")`: CONFIRMED.
  - `ARCHITECTURE.md:86` says "classic startup writes `classic` if the key is missing". NOT FOUND in code. `"UI"` appears only at `config.py:85` and `:94`, and `main.py` has no write. The line is already stale. Fix it in ruling 16.

## 1. `run_month_menu`: what to remove for ruling 14

Remove (all in `livemusic.py`):
- `:1038` `resume_playback_on_exit = False`.
- `:1048-1055`, the whole `if current["PLAY_STATE"] == config.PLAYING:` block. After it goes, `current = current_state.get_current()` at `:1048` is unused, so drop it too.
- `:1112-1118`, the whole resume `if` block in `finally`.
- `:1040` `restart_expected = False`, and `:1084-1085` (the comment and `restart_expected = ...`). Its only reader is the resume condition. In the Update branch, keep `run_update_screen()` and `return`.
- After this, `run_month_menu` no longer touches `config.PLAYING`, `config.PAUSED`, `playstate_event`, `datetime.now()` for PAUSED_AT, or `player.pause/play`.
  - `MENU_SUPPRESS_UNTIL` still uses `datetime` (`:1121`).
  - `playstate_event` stays a module global (`:58`), used elsewhere.

Keep:
- `shutdown_or_restart`. It still gates the screen restore at `:1123-1125`.
- The Artist branch's `player.stop()` (`:1067`). Stop, restart and update choices are unchanged per the brief.
- `resume_playback_on_exit` appears only in `livemusic.py` (`:1038`, `:1055`, `:1112`). Old plans (`plans/sonos/*`, `plans/updater/*`) mention it. Those are history, not live docs.

Side effects to know:
- Shutdown and Restart (`:1087-1098`) no longer leave the music paused at the end. The music plays on until `sudo poweroff` or `sudo reboot` takes effect.
- `SonosPlayer.play(wait=False)` has a docstring "(the menu closing)" (`sonos.py:840`). After this change no `livemusic.py` code calls it with `wait=False`.
  - `m78rpm.py:275` still does.
  - Tests at `test_sonos.py:1751, 1900, 1910` still use it, so keep it.
  - The docstring goes stale. The brief limits `sonos.py` edits to discovery and the switch, so leave it and say so in REPORT.
- Dead-state check: `PAUSED_AT` is still set by the Stop and Play handlers (`:371, :434`) and by `on_track_event` (`:1215`).

Does `event_loop` draw a track that changed while the menu was open? CONFIRMED by code reading, with one caveat.
- `on_track_event` (`:1210-1220`) calls `track_event.set()`. `track_event` is a persistent `threading.Event` (`:57`). It is never cleared except by the loop at `:822`.
- `run_month_menu` takes `free_event` at `:1045-1046` (`wait`, then `clear`) and holds it until `:1126`.
- `event_loop` (`:775-889`) does `if not free_event.wait(timeout=0.01): continue` at `:798`. While the menu is open it never reaches `:820` or `:822`, so the flag stays set.
- When the menu's `finally` runs `free_event.set()` (`:1126`), the next loop pass reaches `if track_event.is_set(): update_tracks(state)` (`:820-823`). It draws the current track, then sets `screen_event`.
- Sonos is the same: the poller's observers call `on_track_event` through `player.property_observer("playlist-pos")`. `playstate_event` also persists.
- A second path covers it. The idle block at `:841-855` sets `track_event` and `playstate_event` about every 5 s.
- Caveat: the menu's `finally` first restores `saved_screen` (`:1123-1125`), the picture from menu open. That is stale for a few ms, until the loop's next pass (10 ms delay) redraws the track area. No code change is needed.
- Ruling 14 says "confirm". This is a code-reading confirmation. A test is possible only by lifting `event_loop`, which is heavy. I recommend no new test for it. Record the reading in REPORT.

## 2. Classic Speaker > "This box" bug

### What the log shows

Timeline (UTC offsets as in the file), process 1886, one run. It ends at 20:53:29, so about 2 min of log:
- 20:51:19-20: tape `kglw2024-08-19.SBD` loads. `INFO Set TAPE_ID` at `:4`.
- 20:51:26: `SetAVTransportURI`, `Seek`, `SetPlayMode`, `Play` (`:219-267`), `INFO track event playlist-pos 0` (`:243`). Then a second `Seek`/`Play` and a `Stop` at `:272-275`, the same second. It is not from the menu. Somebody (probably `select_tape` or the settle logic) stops the room right after `Play`. This suggests the room was not actually playing.
- 20:51:27.934: second `INFO track event playlist-pos 0` (`:285`).
- Then a `Pause` envelope (`:288-291`) and `ERROR timemachine.sonos Sonos pause failed: SoCoUPnPException 701` at 20:51:27.996 (`:302`). This is the menu-open pause. 701 means the transport is not in a state that allows pause.
- After that, only the poller's fixed cycle runs: `GetTransportInfo`, `GetPositionInfo`, `GetVolume`, and `GetZoneGroupState` every 5.3 s (88 lines each, from `:350` to `:2286`, 25 cycles).
- The log shows none of these anywhere after `:302`:
  - any `Stop` or `Play` SOAP envelope;
  - any `Sonos stop failed` or `Sonos play failed` ERROR;
  - any `Switching SONOS_SPEAKER` INFO line (`restart_with_speaker`, `:1032`);
  - any `Traceback` or thread exception.
- No line says "Loading", and nothing records an `execv`. The PID never changes.

### What the missing "menu ...: year knob steps" lines are worth

NOT EVIDENCE. `logger.debug(f"menu {title}: year knob steps ...")` is at `:953`. `livemusic.py:52` sets the module logger to INFO. The `DEBUG` line level is raised only by `set_logger_debug` (`:234-238`), under a debug flag. The Archivary DEBUG lines in the log come from a different logger.
- So the missing step lines tell us nothing, unless the unit ran with `-v`. Check that against `timemachine/bin/trixie/` before relying on them.
- The same goes for any `logger.debug` on this path.

### Trace of the Speaker branch

- Menu > Speaker: `choose_speaker(select, searching, saved, running)` (`sonos.py:122-132`) draws "Searching..." and runs `find_rooms`, then `select("Speaker", ["Cancel", "This box", *rooms])`.
  - With the room off, "Office" is probably not listed.
- It returns `None` on Cancel or `None`. For "This box", `target = ""`. `if target == saved and target == running: return None` is false (saved is "Office"), so it returns `""`.
- In `run_month_menu`, `"" is None` is False, so it goes on to `player.stop()` (`:1078`).
- `SonosPlayer.stop()` is `_command("stop", self._stop)` (`sonos.py:891-905`). `_command` (`:605-616`) runs `action` inside `try/except Exception`, logs `Sonos stop failed`, and never raises. `_stop` only sends a Stop if `_verified()` is truthy (`:899-903`), then always `_arm(0, ...)` in `finally`.
  - Consequence: for `SonosPlayer`, `player.stop()` raising out of the menu is nearly impossible. Only a failure outside the inner `try`, such as observers in `_deliver`, could do it.
  - The brief's "an error from `player.stop()` must not keep the switch from saving and restarting" is therefore a safety net, not the cause on Sonos. It matters for `GDPlayer` and any fake.
- `restart_with_speaker("")` logs INFO `Switching SONOS_SPEAKER` (`:1032`), saves, draws "Loading", and `execv`s (`:1009-1016`).
- None of that appears, so the branch was never reached or never got past `choose_speaker`/`stop()`.

### Most likely cause (confidence: LOW, about 35-40%)

The run never entered the Speaker branch's `restart_with_speaker`. No log line proves where it left. Ranked, with what separates them:

1. **The menu closed through the Cancel/None path (about 35-40%).** The "half-drawn screen" fits the restore at `:1123-1125`:
   - `saved_screen = TMB.scr.image.tobytes()` (`:1043`) was taken 1.2 s after playback began (the log shows load at 20:51:26.7 and the pause at :27.9), while the screen was still mid-update after loading.
   - Restoring that picture gives a half-drawn screen. This fits a menu that closed unchanged.
   - It would happen if the Select press landed on "Cancel", or if the knob moved the highlight differently from what the owner saw. `_select_with_year_knob` starts at index 0 (Cancel) and wraps (`:954`, `divmod`).
   - Against it: a close would send `Play` (`:1117`). The log shows none, but `SonosPlayer._play(wait=False)` returns silently when the room is judged taken or needs a reload (`sonos.py:847-856`). So that does not rule it out.
2. **`choose_speaker` stalled, or the menu thread hung (about 20%).** No evidence either way. The poller keeps its normal cadence, so the player's `_lock` was not held.
3. **A thread exception that the log does not show (about 10%).** There is no `Traceback` in the log. `run_month_menu` has no `except`, and `finally` would still restore the screen. A Python thread exception would normally print.
4. **A `stop()` or save failure (about 5%).** Excluded for Sonos by `_command`, and `config.save_options` was never reached (no `Switching` line).

### Evidence that would confirm

Add INFO-level logging, as ruling 15 allows when the cause cannot be pinned down. In `run_month_menu`, use `logger.info`, with no option values:
- `Menu choice: <selection>` after each `_select_with_year_knob` (`:1058`).
- `Speaker choice: <new_speaker!r>` after `choose_speaker` (`:1074`).
- `Stopping player for speaker switch` before `:1078`, and `logger.exception` if it raises.
- `Menu closed: <reason>` in the `finally`, and a `logger.exception` around the whole body (a bare `except Exception: logger.exception(...); raise`).

With those lines, one more owner run settles it: "Menu choice: Cancel" means H1; "Speaker choice: ''" with no "Switching" means stop or save; a traceback means H3.

### Fix to ship regardless

- Wrap `player.stop()` in `try/except Exception` with `logger.exception`, so the save and restart always follow. Do the same for the Artist branch (`:1067`) for symmetry. The ruling names only Speaker. Doing both is cheap and consistent.
- Ruling 14 changes the experience too: with no pause at open, a 701 at open is gone.

Also noted (not asked): the early `Stop` right after `Play` at `:272` is odd. It is outside this build's scope. It suggests that when the room is off, the first `Play` ends in a Stop within a second. Mention it in REPORT.

## 3. `MenuRun` (`test/test_sonos.py:3124-3189`)

How it runs: `lift([...names])` (`:2821`) parses `livemusic.py`, takes the named top-level `FunctionDef`s, and `exec`s them in a namespace holding only the fakes. It already lifts `run_month_menu`, `restart_with_options`, `restart_with_collections`, `restart_with_speaker`, `show_searching` and `artist_display_name` (`:3157-3164`).

Fakes it provides:
- `_select_with_year_knob` is a function returning the next item of `selections` and appending `(title, options)` to `self.menus`.
- `sonos` is a namespace with a fake `choose_speaker` (records `(chooser is select, searching.__name__, saved, running)` into `self.speaker_asked`, returns `new_speaker`), the real `saved_speaker`, and the real `SonosPlayer` (used for `isinstance`).
- `config` has `optd`, `PLAYING=1`, `PAUSED=2`, and `save_options` which records `("save", dict)`.
- `TMB.scr` is `FakeScreen`, which records `show_text`, `refresh` and `("restore",)`. `TMB.y.steps` is a plain number.
- `os.execv` and `sys.stdout.flush` record `("execv", ...)` and `("flush",)`. `sleep` is a no-op.
- `free_event`, `playstate_event`, `MENU_ACTIVE`, `MENU_SUPPRESS_UNTIL`, `datetime`, `logger` (`logging.getLogger("livemusic-test")`), `choose_artist`, `ARTIST_NICKNAMES`, `re`.
- The state's `get_current` returns `{"PLAY_STATE": play_state}` with default 0 (not playing).

What it can observe: `calls` (one ordered list) holds `("save", options)`, `("show_text", ...)`, `("flush",)`, `("execv", ...)`, `("restore",)`, `("refresh",)`, and any player command the player appends to it. `JackPlayer` appends `("stop",)`. Also `run.menus`, `run.speaker_asked`, `run.optd`.
- Gap: `JackPlayer` has no `pause` or `play`. A call to either would be an `AttributeError`, not a recorded call.
  - Today the tests pass `play_state=0`, so no pause is attempted, except the two real-`SonosPlayer` tests at `:3263-3277` that use the `playing`/`world` fixtures and read `speaker.sent()`.
- Tests that pin the old behaviour:
  - `test_menu__opening_it_pauses_a_playing_room` (`:3263-3268`): asserts `sent() == ["pause"]`. Change it, do not delete. After the fix it should assert `sent() == []` for a playing room with `play_state=1`.
  - `test_menu__opening_it_sends_nothing_to_a_room_that_is_not_playing` (`:3271-3277`) stays true.
  - `world`/`playing`/`loaded` fixtures and `FakeSpeaker.sent()`, `forget()`, `.clock`: defined earlier in the file. Reuse them.

### How to extend

- No pause/play (jack-style, no `SonosPlayer` needed). Add `pause` and `play` to `JackPlayer` that append `("pause",)` and `("play", wait)`, or add a separate `RecordingPlayer`. Then:
  - `MenuRun(["Cancel"], player, play_state=1)`, set `player.calls = run.calls`, and assert `("pause",)` and `("play", False)` are not in `calls` (use `not any(c[0] in ("pause", "play") for c in calls)`).
  - Parametrize over `play_state` 0 and 1, and over the exits (`Cancel`, `Info`, `Artist`-cancel, `Speaker`-none).
  - Also assert `playstate_event` is not set (`run.space["playstate_event"].is_set() is False`).
- Real Sonos room: a fixed version of `:3263` asserting `sent() == []` for `playing` after open and close.
- Speaker branch when `stop()` raises:
  - Add `class RaisingStopPlayer(JackPlayer)` with `stop` appending `("stop",)` then `raise RuntimeError("room off")`.
  - `MenuRun(["Speaker"], RaisingStopPlayer(...), new_speaker="").run()` must give `["stop", "save", "show_text", "flush", "execv"]` with save `SONOS_SPEAKER: ""`.
  - Also test it with `SonosPlayer` by monkeypatching `player.stop` to raise (as `:3222` does for recording).
  - Do the same for the Artist branch if it is wrapped.
- `lift` constraint: any new top-level helper used by `run_month_menu` (for example `_stop_quietly`) must be added to the `lift` list at `:3157-3164`, or the test fails with a `NameError`/`assert {…} == set(names)`. Safer: wrap inline in `run_month_menu`.
- After the fix, `run_month_menu` no longer reads `config.PLAYING`/`PAUSED`. Leaving them in the fake config is harmless.
- Logging calls: the namespace has `logger`. If you use `logger.exception`, no change is needed.

## 4. Docs that become wrong (ruling 16)

### `docs/UI.md`
- `:8` "**The box runs it when the option `UI` is `gizz`.** The default is still `classic`." Becomes: default is `gizz`; classic when the file says `classic`.
- `:8-9` "The classic screen uses only the press guard..." stays true.
- `:12-13` "The menus are not built yet." Remove. "Later builds add modules" at `:25` becomes past tense.
- `:15-16` "lands as six builds (GZ-D-021); this page is kept up to date as each one arrives." Fine, or note it is complete.
- `:45` table row `| menus.py | The menus. | not yet |` becomes `exists`. Also update the `ui/__init__.py` docstring only if the owner wants it to name menus (the test at `test_ui_app.py:3625` requires seven file names, not menus).
- `:47` "The option `UI` ... chooses the screen (GZ-D-023)." Fine.
- `:567-568` "Menu > Update code ... Menu > Restart ... Menu > Shutdown" in "Checks on the box": now also valid for the new screen. Check wording.
- `:570` heading `## The app`, `:572-574` "The menus (Menu, Restart, Shutdown, Visuals and the Update row) are the next build." This is the "next build" line. Remove it.
- `:578` `"classic"` or no key runs `livemusic`: now no key runs gizz. Rewrite.
- `:600` the Dial row ("Goes on to ... a notice") and the state table at `:595-608`: add the menu states (`menus.py`).
- `:615-618` skip text: "one `jump_to(track)` 250 ms after the last tap" and "3 s after the jump, the screen shows the player's" are wrong after rulings 12 (0.6 s coalesce, 4 s window). Likely owned by the skip-fix section, but flag it.
- `:621-624` "Stop, Year and Month holds do nothing (GZ-D-014)." Month hold still does nothing. Fine, but "GZ-D-014 overridden for the Update row" per GZ-D-026.
- `:639` notice table row `| Month press | MENU / Menus arrive in the next update / Classic screen: tools/ui_switch.py classic | 4 s, or any control |` must be removed (ruling 11).
- Add `## The menus` as a new top-level section after `## The app` (after line 704, the end of the file; `## Settings` is a `###`, so the file ends inside `## The app`). Do not use a ```python fence. Avoid any triple-backtick fence at all inside `## Input model`.
- `:669-681` pre-built transitions text changes with ruling 13 (frame ranges, when each is built). Flag for the other discoverer.

### `docs/Trixie Setup.md`
- `:356` "## Trying the new screen" and `:358-359` "`classic` is the default and is what a box runs until you switch." Wrong after ruling 11. Rename, and say the new screen is the default; `classic` is the choice that is kept. Explain going back: `~/tm-env/bin/python tools/ui_switch.py classic`.
- `:362-364` "Get a version that holds the new screen..." and `:370-373` the switch-back block: keep the commands, change the framing.
- `:380-387` "What to expect on gizz": `:382-384` "The Month knob press shows a short notice, because the menus are not built yet. That means no Artist, Speaker, Update code, Shutdown or Restart on the box itself." Wrong. Replace with the menu description.
- `:385` "Stop hold, Year hold and Month hold do nothing. Update over SSH as described in Updates." Update is now in the menu. Fix.
- `:308-325` "gizzstream additions" (Artist menu, `Menus show a solid highlight bar...`) is about classic. Add "on the classic screen" or leave.
- `:337-341` "Press the Month knob for the menu and choose **Speaker**... The box restarts and plays in that room." This is classic behaviour. On the new screen the switch is live (no restart). Needs a sentence for each.
- `:112, :116, :187-190` mention the menu's Shutdown/Restart/Update: still true.

### `README.md`
- It is upstream text. It has no mention of `UI`, `gizz` or `classic` (grep found none). Ruling 16 wants one line. Suggest adding after the opening paragraph at `:3`: one line saying the fork has a new screen by default, and where to read (`docs/Trixie Setup.md`). `docs/CONTEXT.md:19` says `README.md` describes upstream, so keep it to one line.

### `docs/CONTEXT.md`
- `:44` "The menu (press the Month knob): Artist, Speaker, Update code, Shutdown, Restart, Info." Classic's list. Add the new screen's list: Artist, Speaker, Random show, Tapes, Visuals, Info, Update, Restart, Shut down.
- `:47` "The classic upstream screen. It is the default." Wrong after the build.
- `:48` the new screen "is for trying; the owner has not yet checked it on a real box." Update once the owner's checks pass; keep it honest until then.
- `:56` the whole "Not live" menu bullet, and "Planned build: `ui-menus`." Remove it (or move it to Live once merged).
- `:64` "Music keeps playing while a menu is open. (Today it pauses.)" Becomes true everywhere (classic no longer pauses).
- `:66` "The classic screen stays as a choice, and stays the default until the last build." Rewrite: the default is the new screen from this build.
- `:49` the quick-skip line ("The owner has not yet checked this") is a ruling 12 matter.
- `:16` "It is building a new screen design." Becomes past or present.
- `:9` `README.md ... describe upstream` stays.

### `docs/ARCHITECTURE.md`
- `:9` "`UI` `gizz` starts `ui/app.py`; `classic`, no key or any other value starts `livemusic.py`." Wrong. Now: no key starts `gizz`; `classic` or an unknown value... check what `pick_ui` does with unknown values after the change. Unknown currently runs classic with a warning.
- `:32` "Changing artist or speaker saves the options and replaces the process with `os.execv`... Nothing is switched live." Wrong for the new screen's Speaker (in-process switch). Artist still `execv`.
- `:51` thread table row "menu | `run_month_menu`..." is classic's, still true. Add the new menus' thread note (workers).
- `:67` "The menu holds it for as long as it is open." Still true for classic.
- `:86` "`UI` ... is written by `tools/ui_switch.py`, and classic startup writes `classic` if the key is missing" Wrong now and not true in code. Fix.
- `:100` "The options file is not written this way." (temp file). Wrong after ruling 5: the new helper writes a temp file, `fsync`, rename, for `ui_switch.py` and the new UI's saves. `save_options` (classic) still does not. Say which.
- `:115` "The menu's Shutdown and Restart (in `livemusic.py`) run `sudo poweroff` and `sudo reboot` without `-n`" still true for classic. Add the new UI's `-n` form.
- `:154` "The menus are not built." and "classic (the default) uses only the press guard in `input.py`..." Both wrong.
- `:161-166` "Controller and app", "Optimistic screen": the Controller delegates to `menus.py` (ruling 1). Add `menus.py` and the speaker switch.
- `:135-142` skip trust window / `:184` "`test_sonos.py` is unchanged by the skip window." Check after rulings 12 and 14 (it changes: `:3263` test).
- `:182-185` testing: add `test_ui_menus.py`. `:185` "An AST test (`import_bound`)..." keep, and add `menus.py`.
- `:197` Traps: "The Stop hold starts an update... The Month hold is no longer connected" Fine.
- Add the lines ruling 16 lists: menu flow, speaker switch, the skip rule, classic no-pause (the "Threads and locks" and "Players" sections are the natural places).

### `docs/CODEMAP.md`
- `:38` "### timemachine/ui/ (16)" becomes 17 with `menus.py`. Add a `menus.py` bullet after `states.py` (`:51`).
- `:21` "`livemusic.py`: the main app; buttons, menus, event loop" is fine.
- Test list (`:93-99`): add `test_ui_menus.py`. `:99` `test_ui_app.py` line says "the app, the switch, the Sonos skip window, settings, pre-built frames and the import bound": update if tests move.
- `:110` `ui_switch.py` line: add that it keeps every key by the shared helper.
- `:97` mentions reference counts (`reference/ui/ (52)`): may change if screens change.

### `agents/IMPLEMENTATION.md`
- Form: `:3-4` "newest first", "one header per change with its date; one or two lines, then a pointer to the report." Add at the top of `## Change log` (above `:18`):
  - `### 2026-12-DD ui-menus` (the newest entry is `### 2026-12-14 ui-app`).
  - One or two lines, then `Report: plans/ui-menus/REPORT.md`.
  - Existing entries put bold warnings inline, for example "**run the installer once on each box**". For this build, say "both boxes now run the new screen" and "classic no longer pauses".
- `:14` "Next planned build: `ui-menus` (order in `docs/CONTEXT.md`)." Wrong after this build. Replace it.
  - Note: `docs/CONTEXT.md` has no build order now. The order lives in BUILD-ORDER. Fix the pointer too.

### Others
- `docs/ASSUMPTIONS.md:45` "### Plans for the new screen": not read in full. Check it for the "menus later, classic default" text.

## 5. Tests that read docs, and `import_bound`

Docs tests (all would break on a careless edit):
- `test/test_ui_engine.py:1574-1660`. `UI_DOC = docs/UI.md` (`:1576`). The test at `:1581-1582` requires exactly one ```python block in `docs/UI.md`, by the regex `^```python\n(.*?)^```$`. It executes that block (`:1589`). A new "The menus" section must use plain fences (```` ``` ```` with no language, or no fences), never ```` ```python ````.
- `test/test_ui_input.py:1694-1729`:
  - `:1703` extracts `## Input model` up to the next `## ` heading. `## The menus` must not land inside that section. Put it after `## The app`, or anywhere between `##` headings. A `###` subsection of `## The app` is not an `##`.
  - The section must keep the seven `| `kind` |` rows and the seven timing rows (`30 ms`, `120 ms`, `0.25 s`, `0.7 s`, `0.5 s`, `150 ms`, `60 ms`). Do not touch them.
  - `:1715-1717` needs exactly one line starting `| `input.py` |` ending `| exists |`. Keep it. The new `| `menus.py` | ... | exists |` row is not matched.
  - `:1727` requires exactly one ```` ```python ```` line in the page. `:1728` forbids any ```` ``` ```` fence inside `## Input model`.
- `test/test_ui_engine.py:137-143`: `timemachine/ui/__init__.py` must be one docstring that contains `viz.py`, `theme.py`, `scenes.py`, `records.py` and `docs/UI.md`.
- `test/test_ui_app.py:3619-3626`: the same `__init__` docstring must contain `app.py`, `states.py`, `adapters.py`, `settings.py`, `prebuild.py`, `input.py`, `display.py`, and the source must not contain the text `ui.input`. Adding `menus.py` to the docstring is allowed.
- `test/test_ui_input.py:1043-1046`: `input.py` must not contain `plans/`, `spec.md`, `AMENDMENTS`, `BRIEF` or `\bsection \d`. It reads `input.py` only. Mind it if `menus.py` copies such text (that test does not cover `menus.py`, but keep the style).
- No test reads `README.md`, `CONTEXT.md`, `ARCHITECTURE.md`, `CODEMAP.md`, `Trixie Setup.md` or `IMPLEMENTATION.md` (grep for those names in `test/` found nothing; `test_updater.py:86` is a unrelated git fixture).
- `test/test_ui_app.py:94-182` reads `main.py` and `ui_switch.py` text and the options file. Those pin the default and are for the other discoverer.

`import_bound` (`test/test_ui_app.py:3522-3626`):
- `module_level_outside` (`:3548`) walks `Path(folder).glob("*.py")` of `timemachine/ui` and skips `WIRING_FILES = {"app.py", "adapters.py"}` (`:3525`). For every other file, module-level imports must be the standard library, `numpy`, `PIL`, or `timemachine.ui[.x]` (`allowed_anywhere`, `:3542`). Relative imports count as `timemachine.ui.*`.
- So the new `menus.py`, like `states.py`, may import only the standard library, numpy, PIL and `timemachine.ui` modules at module level. Importing `config`, `sonos`, `updater`, `controls`, etc. there fails the test. A function-level import is allowed (`:3605-3606` shows a planted function-level `import requests` passes).
  - That is why ruling 5's helper lives in `config.py` and is reached from `app.py`/`adapters.py` (wiring files), not from `menus.py`.
  - `display.py` has its own hardware-import check (`:3574-3579`).
- `livemusic_importers` (`:3562`): no `ui` file may import `livemusic`, at any level, in any form. `menus.py` must not either.
- `ARCHITECTURE.md:38-39` already says the same. Add `menus` to the "`states` imports `screens`, `theme` and `anim` only" line, or a new line for `menus`.
- A new test file is needed: `test/test_ui_menus.py` (brief). It is not in the allow-list of anything.

## Decision candidates

1. **Where to wrap `player.stop()` (ruling 15).** Recommend wrapping both the Speaker and the Artist branch inline, in `run_month_menu` (no new top-level helper, so `MenuRun`'s `lift` list stays valid):
   `try: player.stop()` / `except Exception: logger.exception("player.stop() failed; switching anyway")`.
2. **How to report the Speaker bug (ruling 15).** The log cannot name the cause (confidence low). Recommend the fix above plus the INFO logging listed in section 2, and a plain statement in REPORT item 5 that the cause is unconfirmed, with H1 as the leading candidate and the evidence that settles it. Do not claim a root cause.
3. **Is the `-v` flag relevant?** Check whether the service starts with debug. If not, the "no year-knob lines" fact is empty. Mention it in REPORT.
4. **Old pause test.** Convert `test_menu__opening_it_pauses_a_playing_room` (`test_sonos.py:3263`) into its opposite, as ruling 11-style "updated, not deleted". List it in AMENDMENTS. Add the new no-pause and raising-stop tests beside it.
5. **`SonosPlayer.play` docstring** (`sonos.py:840`, "the menu closing") goes stale. Recommend leaving it (outside the `sonos.py` limit) and noting it in REPORT.
6. **Docs scope.** Treat `docs/UI.md:615-618` (skip timing) and `:669-681` (pre-built transitions) as owned by the skip and transitions sections of the build. Put the list of stale lines in AMENDMENTS so one engineer edits each file once.
7. **`ARCHITECTURE.md:86` stale claim** ("classic startup writes classic if the key is missing") is false in the current code. Fix it in this build, since ruling 11 changes the default and the sentence.
8. **Unknown `UI` values.** After `pick_ui`'s fallback becomes `"gizz"`, decide what `"Gizz"` or `"foo"` do (today: log a warning and run classic, per `UI.md:578-580`). The docs lines at `UI.md:578`, `ARCHITECTURE.md:9` and `Trixie Setup.md:358` depend on the answer. Recommend keeping "unknown runs classic with a warning" only if the owner wants that. Otherwise unknown follows the default (gizz). Put it to the owner.

Files cited (absolute): `/Users/drayensor/dev/gizzstream/timemachine/livemusic.py`, `/Users/drayensor/dev/gizzstream/timemachine/sonos.py`, `/Users/drayensor/dev/gizzstream/test/test_sonos.py`, `/Users/drayensor/dev/gizzstream/test/test_ui_app.py`, `/Users/drayensor/dev/gizzstream/test/test_ui_engine.py`, `/Users/drayensor/dev/gizzstream/test/test_ui_input.py`, `/Users/drayensor/dev/gizzstream/docs/UI.md`, `/Users/drayensor/dev/gizzstream/docs/Trixie Setup.md`, `/Users/drayensor/dev/gizzstream/docs/CONTEXT.md`, `/Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md`, `/Users/drayensor/dev/gizzstream/docs/CODEMAP.md`, `/Users/drayensor/dev/gizzstream/README.md`, `/Users/drayensor/dev/gizzstream/agents/IMPLEMENTATION.md`, `/Users/drayensor/dev/gizzstream/plans/classic-fixes/speaker-menu-log.txt`.
