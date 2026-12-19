## Discovery notes: sonos-fseek (item 7 / ruling 7)
Read-only. Nothing run. Repo at main 0e3a267. All paths under /Users/drayensor/dev/gizzstream.

### Brief claims checked (Facts bullet 7)
- Hold sends `("seek", delta)` from `states._seek`: holds. It is at `timemachine/ui/states.py:907`. It is wired through `_HOLDS = {"ffwd": "_seek", "rewind": "_seek", ...}` at `states.py:1801`. Deltas: `SEEK_AHEAD, SEEK_BACK = 30.0, -15.0` at `states.py:39`.
- `App._do_seek` at `app.py:738`: holds. It returns early if `adapter.at_end()` (never true on Sonos), else calls `adapter.player.fseek(delta, 0)` (`app.py:741`).
- `SonosPlayer.fseek` -> `_fseek` at `sonos.py:1094`: holds. `fseek` is at `:1086`.
- `SKIP_TRUST_SECONDS = 4.0`: holds (`sonos.py:37`). `states.JUMP_WINDOW = 4.0` (`states.py:36`) mirrors it.
- `_window_open` at `:617`: differs by one. The `def` is at `sonos.py:618`, and the comment above it is at `:616`.
- The window is "opened by every track seek including `_fseek`'s own move to the next track": holds. `_seek_track` (`:1060`) calls `_open_window` (`:622`). It is used by `_step` (`:1058`), `_jump` (`:1084`) and `_fseek` (`:1120`).
- `_fseek` returns without seeking unless the room reports `_sent_slot`: holds (`:1102-1109`). Details are in section 1.
- A hold that crosses a track end opens a new window: holds (`:1116-1121`).
- `_look` at `:728` does not judge the slot within 1 s of the player's own last command: holds (`:734-741`). Correction: `_fseek` passes `need_info=True`, so it still reads the room. Within 1 s it gets `(False, None, info)` with `slot=None`, and that slot is not used. `_fseek` re-judges at `:1105`.
- "`coordinator.seek(position=...)` errors are not logged by `_fseek` itself": holds literally, but it is misleading. Any exception from `_fseek` is caught in `_command` (`sonos.py:715-726`). It logs `logger.error(f"Sonos fseek failed: {_describe(e)}")` at `:723`. So a seek that raises is already one ERROR line, with no address. The silent drops are the plain `return`s, not the raises.
- The exact cause is not established: agreed (section 5).

### 1. The hold-seek path and `_fseek`, line by line
Hold timing (input to `states._seek`):
- `input.py:28-30`: `BAR_SECONDS=0.25`, `HOLD_SECONDS=0.7`, `REPEAT_SECONDS=0.5`.
- A "hold" event fires at 0.7 s, then a "repeat" event every 0.5 s while the button stays down (`input.py:200-212`, `REPEATING = ("ffwd","rewind")` at `:40`).
- `states.handle` treats `hold` and `repeat` alike (`states.py:515`).

`states._seek` (`states.py:907-919`):
- It does nothing if there is no tape, or if `_pending["seek"]` is set (a previous seek is still running).
- Otherwise it calls `_emit("seek", delta)`. "seek" is in `COUNTED` (`:74`), so `_pending` goes up until `App.execute` posts `("done","seek")`.
- When playing or paused, it moves the shown position and chip at once. The screen therefore moves whether or not the room did (`:912-919`).
- Result: at most one seek command per 0.5 s, and fewer if the previous `fseek` call is still running. Test `test_ui_app.py:1684` pins this gate.

`App.execute` (`app.py:657-670`) runs `_do_seek` on ui-player, in order. A raise is logged as `"%s failed: %s (code %s)"` at WARNING, but `_command` has already swallowed `SonosPlayer` errors.

`SonosPlayer.fseek` (`sonos.py:1086`) takes `(jumpsize=30, sleeptime=2)`. The app passes `sleeptime=0`, so there is no pacing sleep.

`_fseek(jump, events)` (`sonos.py:1094-1122`), every exit:
- `:1096` return when there is no show, the show ended, the player is armed, or `_must_reload` is set. No seek, **no log**. Armed means stopped or just loaded. Ended means the show is over. Pause alone does not arm.
- `:1099` `_look(coordinator, show, need_info=True)`. A network failure raises, and `_command` logs ERROR `Sonos fseek failed: <type>`.
- `:1100-1101` return when `taken` (another source took over the room). No seek, **no log**.
- `:1102-1110` if the window is open, `_judge` is run again on the same `info`:
  - `:1106-1109` if `slot != _sent_slot`, return with no seek and **no log** (`_close_window` only if taken). This is the main drop after a skip.
  - If `slot == _sent_slot`, `_close_window()` runs and the code continues.
- `:1111-1113` return when `position` is None (`_seconds` could not parse it, e.g. NOT_IMPLEMENTED). No seek, **no log**.
- `:1114-1121` when `target >= length`:
  - If a next track exists, `_seek_track(coordinator, base, following)` sends `seek(track=)`, opens a window, and sets `_slot`.
  - On the last track it returns silently, **no log**.
  - It returns after the track seek; it does not also seek by position.
- `:1122` `coordinator.seek(position=_time_text(target))`. This is the only normal "moved" path. It has no success log. A raise is logged ERROR by `_command`.

Nothing in `sonos.py` logs `sonos fseek: <outcome>` today. `logger = logging.getLogger(__name__)` (`:17`), so the name is `timemachine.sonos`. The Sonos queue of silent returns (`:1096`, `:1101`, `:1109`, `:1113`, `:1121` last track) is exactly what ruling 7 asks to log.

### 2. Skip trust window: who opens, who consults
State, set in `__init__` at `sonos.py:494-503`: `_sent_slot` (None means no window), `_sent_at` (-inf), `_sent_dir`, `_origin`, `_passed`, and `_read`.

Opened by `_open_window(base, target)` (`:622-630`), called only from `_seek_track` (`:1060-1065`). It sets `_sent_slot`, `_sent_at=clock`, `_sent_dir`, and wipes `_read` to `(None, None, read_at)`. It restarts on every call and keeps `_origin` and `_passed` only if a window was already open.

`_window_open` (`:618-620`): `_sent_slot is not None and clock - _sent_at < 4.0` (strict).

Consulted by:
- `progress()` (`:550-558`): returns `None, None` while the window is open. During a window the screen gets no position from the player.
- `_stale` (`:641-650`), used by `_settle` (`:918-921`) and `_apply` (`:939`).
- `_skip_base` (`:652-662`): in the window it returns `(coordinator, None)`, so `_step` and `_jump` do not read the room. Otherwise it goes through `_verified` and `_look`.
- `_fseek` (`:1102`): reads the room once and drops unless the sent slot is reported.

Cleared by: `_close_window` (`:636`, used by `_fseek`, `_arm` and `_reload_and_start`). Also `_clear_window` in `_settle` (`:919-920`) on a takeover or when a kept poll reports `_sent_slot`, and at the show end (`:958`).

`_look` (`:728-741`): `recent = clock - last_end < 1.0`. `last_end` is set by `_finish` (`:604-609`) when the previous command ended. Since `_fseek` runs inside the new command before `_finish`, "recent" refers to the previous command (the earlier skip or the earlier fseek). With a 0.5 s repeat, `recent` is true on nearly every repeat of a hold. With `recent` true and `need_info` true it reads `info` and returns `slot=None`, so no slot is judged.

`_settle` (`:900-925`): a poll result is dropped (`crossed`) if a command ran meanwhile or `begun - last_end < 1.0`. The poller runs every `poll_interval=1.0` (`:462`). During a hold, a command ends every ~0.5 s, so almost every poll is dropped. The window then closes only by the 4 s timeout, not by a poll, and `_read` is not refreshed. The screen's position does not refresh from Sonos during a hold.

Crossing a track end during a hold: `_fseek` sends `seek(track=next)` and opens a new window (`:1120`). The room then lags up to ~3 s. Every repeat in that time hits `:1109` (old slot) and is dropped silently. Seeking resumes only when the room reports the new slot, or after 4 s (then the unguarded path reads position from whatever the room says).

`_step` (`:1041-1058`) and `_jump` (`:1071-1084`, the `jump_to` at `:1067`) use `_skip_base`. They must stay as they are (ruling 7).

The docs match: `docs/ARCHITECTURE.md:158-164` says "`_fseek` reads the room once. The sent slot closes the window and the seek goes on; any other slot sends no seek." That line must change with the fix, and `:157/:158` text with it.

### 3. Error handling and logging
- `_describe(error)` at `sonos.py:307-310`: `"<TypeName> <error_code>"` if the error has `error_code`, else the type name. Never the text, so no address.
- `_command` (`:715-726`): `logger.error("Sonos <name> failed: <_describe>")`. Every seek that raises (`seek(position=)` at `:1122`, `seek(track=)` at `:1062`) ends there.
- Levels in `sonos.py`: `debug` (volume read, stop-before-load), `info` (`:116`, `:299`, `:877`), `warning` (many), `error` (`:723`, `:820`, `:842`, `:1138`). `_poll_failed` logs a run of failures once.
- `_unreachable(e)` (`:313`) is true for `requests.RequestException`.
- `logger.exception` is only used for observers (`:689`).
- `App.execute` logs failures as `%s failed: %s (code %s)` at WARNING (`app.py:665`). `_code` is in `app.py`.
- There is no `sonos fseek:` line anywhere in the repo (a grep of `sonos fseek` over `timemachine` found nothing; the Grep calls I made did not search for it by string, so confirm with one grep before building).
- An INFO "skipped" line per dropped repeat means up to 2 per second during a hold. Ruling 7 asks for one line per drop; keep that in mind for log volume.

### 4. Test rigs
`test/test_sonos.py`:
- `FakeClock` (`:966-978`): `now=1000.0`, moves only when told or when the speaker has latency. `sleep()` advances it and records `sleeps`.
- `Speaker` (`:981-1138`):
  - `latency` (per request, scaled by `cost`) advances the fake clock.
  - `fail = {name: exception}` raises on any command name. For example `fail["seek"] = upnp_error("711")` makes a seek raise. `upnp_error(code)` is at `:958`.
  - `unreachable` raises a requests timeout.
  - `track`, `position` (int seconds), `duration=240` and `state` are plain attributes.
  - `reported(uri)` rewrites the reported uri.
  - `calls`, `sent()` and `forget()` exist. `sent()` hides the reads.
  - `get_current_track_info` reports `playlist_position = track + 1`, `position` and `duration` as H:MM:SS.
  - `seek(position=, track=)` sets `track` and resets `position=0` on a track seek, and sets `position` on a position seek.
  - A foreign `takeover()` exists.
- `World(tape, latency=0.0)` (`:1146`): player with `clock=` and `sleep=` fakes, `start_poller=False`. `world.press(cmd, ...)` first adds `GROUP_CACHE_SECONDS = 5.0` (`:954`) to the clock. That would close a 4 s window, so window tests must call `world.player.fseek(30, sleeptime=0)` directly and move `world.clock.now` by hand, as `test_ui_app.py:1866-1913` does.
- Fixtures: `world`, `loaded`, `playing`, `three_tracks`, `poll(world, state, track, times)` (`:1201`), and `reach_end`.
- Existing fseek tests are at `:1588-1672`, and `fseek` is also in the takeover and end tests at `:1580`, `:1875`, `:1952` and `:2063`.

`test/test_ui_app.py`:
- `LagSpeaker(ts.Speaker)` at `:1707-1737`: after a TRACK seek the room keeps the old track for `lag` seconds (class attribute `lag = 3.0`). Set `world.speaker.lag = 1.0` to vary it. `land()` applies it when read, and `settle(track)` forces it. It lags the track only: after a `seek(position=)` the position changes at once, so a stale-position room is not modelled.
- Fixture `lagged` (`:1741`): 6-track playing show, `World` with `LagSpeaker` (monkeypatches `ts.Speaker`). Helpers: `seeked_tracks(world)` (`:1752`) and `room_reads(world)` (`:1756`).
- Tests that pin the current behaviour, which ruling 7 changes:
  - `:1881` `fseek_in_the_window_sends_no_seek_while_the_room_reports_the_old_track`. It asserts `sent() == []` at 2 s after a skip.
  - `:1891` `fseek_past_the_end_of_a_track_skips_on_and_opens_a_window`. It asserts `seeked_tracks == [1, 2]` and that the next skip reads nothing.
  - `:1866` `fseek_in_the_window_seeks_once_the_room_reports_the_sent_slot` should still pass.
  - The 4 s strict window and `_step` and `_jump` tests (`:1760-1840`, `:1905`) must keep passing unchanged.
- `FlowRig` (used at `:1684`) drives a `Controller` with a fake clock: `rig.hold("ffwd", kind="repeat")`, `take_commands()`, `call_done("seek")`.

`test/test_ui_menus.py` `skips` (`:2368-2493`): `lagging_room` (12-track show with `LagSpeaker`, imported from `test_ui_app`), and `SkipDrive` (`:2390-2435`), which advances the Controller at 0.1 s ticks and routes only `jump_to`. `if name != "jump_to": continue` (`:2417`) drops every other command, so it does not exercise `seek` today. A hold test through the app path needs a rig that sends `("seek", delta)` to `player.fseek(delta, 0)` (as `App._do_seek` does) and calls `call_done("seek")`. `test_ui_menus.py:1226` has a fake `fseek(self, pos, extra)` on `SpRoom` that only logs.

What a test needs for each case:
- Hold right after a skip: `lagged`, `world.player.next()` (or `jump_to`), advance 0.7 s (the first hold), then `fseek(30, sleeptime=0)` repeated every 0.5 s with the clock advanced. Assert on `speaker.calls`, and on `speaker.position` once `lag` has passed.
- Hold across a track end: set `speaker.position = duration - 10` (`duration=240`), repeat `fseek`, and assert `seek(track=n+1)` then position seeks in the new track. Note `LagSpeaker` resets the position only when it lands.
- A room that lags 1-3 s: `LagSpeaker.lag` between 1.0 and 3.0, ticking the clock in 0.5 s steps. The fake clock moves only on `latency`, `sleep` or direct `now +=`.
- A room whose seek raises: `world.speaker.fail["seek"] = ts.upnp_error("711")` (or `"701"`), plus `caplog` at ERROR (the pattern is at `test_sonos.py:1470`).
- A stale position (not modelled): a `LagSpeaker` subclass that applies `seek(position=)` after `lag`.

### 5. Candidate causes of "hold FFwd does nothing, especially right after a skip" (ranked, none established)
1. **Window drop (`sonos.py:1102-1109`).**
   - Evidence: a skip opens a 4 s window. The app sends the skip 0.6 s after the last tap (`states.py:35`, `COALESCE`). The hold first fires 0.7 s after the press and repeats every 0.5 s. The room lags about 3 s (`sonos.py:35`, test comments and `LagSpeaker.lag = 3.0`).
   - While the room reports the old slot, every repeat falls on `:1106-1109` and sends nothing. For about 3 to 4 s no seek is sent and no line is logged. Because `states._seek` updates the shown position anyway (`:912-919`), the screen can look as if it moved while the room did not.
   - Existing test `test_ui_app.py:1881` pins this behaviour. It matches "especially right after a skip".
2. **Track-end crossing, repeated drops.** After `_fseek`'s own `seek(track=next)` opens a new window (`:1120`), the following repeats are dropped for 1-3 s (same `:1109` path). A hold from a position near the end loses seconds. The same applies to a hold started 30 s or less from a track end.
3. **Position unreadable (`:1111-1113`).** A room in TRANSITIONING or just after a track change can report `NOT_IMPLEMENTED` or `0:00:00`. `_seconds` returns None and `_fseek` returns silently. The existing test `:1625` pins the no-seek behaviour. Whether Sonos does this right after a skip is not verified.
4. **Stale position on repeat (the 1 s rule).** On repeat, `_look` is `recent` and returns `slot=None`, but `info` is read. If the room has not applied the previous position seek, the new target is computed from the old position, so repeats seek to the same place and the hold looks stuck. Not modelled in `LagSpeaker`. Unverified: needs a real room, or a fake that lags position.
5. **Seek refused by the room.** A `seek(position=)` that raises (for example a UPnP error such as 701 or 711 while the track is loading) is logged ERROR by `_command` (`:723`), so it would be visible in the journal as `Sonos fseek failed: SoCoUPnPException <code>`. Whether the room does this is not verified. I did not look up Sonos behaviour externally.
6. **Overlap with the ui-player queue.** `states._seek` drops a repeat while the previous `seek` is pending (`states.py:908`), so a slow `fseek` (network latency plus a possible `group` lookup of one more request every 5 s) lowers the rate. It does not stop the hold. The jump or skip commands are on the same FIFO, so a hold sent right after a `jump_to` also waits for it.
7. **Takeover and armed.** `:1096` and `:1100` drop silently for armed, ended, `_must_reload` or a foreign source. After a stop, an end, or a takeover, a hold would do nothing. That does not match "especially right after a skip".
8. **Display only.** During a hold, polls are dropped (`_settle`, `crossed`), `progress()` returns None in the window (`:556-557`), and `_fseek` never updates `_read`. The box's progress display can lag while the room moves. The owner says the room itself does not move, so this is secondary.

### Fix size (for the plan, not a diagnosis)
Likely Standard: `timemachine/sonos.py` (`_fseek`, with a logged outcome on every return), `test/test_sonos.py` and `test/test_ui_app.py` (new hold cases; change the two pinned tests at `:1881` and `:1891`), and `docs/ARCHITECTURE.md:158-164` (the `_fseek` bullet). No UI-layer change is needed unless the hold-rate or `SkipDrive` rig is extended. No command needs to run for reproduction; the repo's own pytest path with the fake room reproduces causes 1, 2 and 5 directly. Causes 3 and 4 need a modified fake (position lag) to test.
