# Discovery: area "jack" (mason:discoverer, ruling 8 / GZ-D-066, read-only, tree at 3b40aad)

Short paths: `app.py`, `adapters.py`, `states.py` are under `timemachine/ui/`; `GD.py` is `timemachine/GD.py`; tests are under `test/`. Nothing was run.

## Brief claims checked

| Claim | Verdict | Where |
|---|---|---|
| `_do_switch` loads the show in the jack's player and calls `_restore` | holds | app.py:970, 975 |
| `_restore` calls `GDPlayer.seek_to` at once | holds | app.py:1036-1039 |
| For another track `seek_to` sleeps 5 s | holds | GD.py:318-321 |
| For track 0, already current, it does not wait; `duration` None; comparison raises | holds by reading (new tape: `playlist-pos` 0, GD.py:193) | GD.py:322-325 |
| The error is only logged; the song plays from 0:00 | holds; GD logs it, not the app | GD.py:334-335, app.py:1038-1039 |
| A slow archive.org can do the same to any track | holds by reading: the 5 s sleep is not a check of `duration` | GD.py:321-325 |
| `GD.py` need not change; fix is in `timemachine/ui/` | holds as feasible: waits are already bounded from `ui/` | adapters.py:264-290 |
| App has its own clock for waiting "in steps" | holds: `self.clock`, `self._sleep` | app.py:208, 217 |
| "An older test holds that a switch to the jack is one `seek_to` and a `play`" | holds, three exact claims and one partial (item 5) | test_ui_menus.py:1457, 1496, 1509 |
| GZ-D-066 is ruling 8; D numbers from a grep | holds; highest in `docs/` is GZ-D-064 | docs/UI.md:1333-1347 |
| The observed event on 2026-12-24 | not checkable | |

## 1. `App._do_switch` and `_restore`

Thread: all of it runs on `ui-player` (app.py:709-717, `execute` 724-737). `"switch"` is in `COUNTED` (states.py:77), so `execute` first calls `_settle()` for a late load (app.py:727-728) and posts `("done","switch")` afterwards (736-737).

Command: `("switch", target, self.track, self._pos, self.play_state)` (states.py:2174), queued after nothing special; `target` "" is the jack. `_pos` is the last reading the controller took, not extrapolated. `play_state` can be `play`, `pause`, `ended` or `stop`.

`_do_switch` (app.py:943-1012):
1. 950-953: keep `old`, `previous`, `tape`, `old_titles`; `_swapping = True` (player reports are dropped, app.py:125-127).
2. 956-959: `old.stop()`, error logged. Jack stop is `playlist_pos = 0` then pause (GD.py:245-247). The jack therefore loses its place and keeps the old tape loaded.
3. 961-962: `_output(target)` (1014-1023). The jack is made once; a new one gets `wire_player`, which sets the `pulse` device (service restart).
4. 963-970: favorites `set_source`, then `new.insert_tape(loaded)`.
5. 971-975: `_adapter = new`, saved volume, titles, `map_track`, `_restore(new, mapped, pos, play_state)`.

`_restore` (1025-1039): room: `jump_to`, then if play/pause `play`, `fseek(pos, 0)`, `pause` if paused. Jack: `_try_seek(player.seek_to(track, pos))` for every play_state, also `ended`/`stop`; `adapter.play()` only if `"play"`. The return of `play()` is ignored. A paused show stays paused because `insert_tape` paused mpv (GD.py:194) and `seek_to` only calls `play` when `pause` was False (GD.py:315, 329-330).

So `_restore` has two call sites: 975 (new player, mapped track) and 989 (failure, old adapter, original `track`, `pos`, `play_state`, only if `tape is not None`). Both directions use the same code: room to jack takes the jack branch at 975; jack to room takes the room branch at 975 and, on failure, the jack branch at 989.

Failure path (977-994): log `switch failed`, `_adapter = old`, close the new player unless it is the jack, `_restore(old, ...)` inside its own try, log source, `return` (the `finally` still runs). Anything `_restore` raises at 975 also lands here; a seek error does not (`_try_seek`), a `play()` error does.

Success: close old room 995-999, set `_speaker_name`, `_unsettled.clear`, source, `_save_speaker` (1000-1006).

`finally` (1007-1012): post `("switched", ok, target or previous, previous, titles, mapped)`, then `_swapping = False`, `_check_held()`. So `switched` is posted only after the whole restore, including any wait. `ui-app` turns it into `on_switched(..., saved=)` (app.py:462-464).

Screen meanwhile: S16 stays, the chosen row reads "Looking" (kind `searching`), state `switching`, posted once (states.py:2175-2181). Paper look gets `speaker_data(..., switching=True)`. Then a notice: "SPEAKER CHANGED" 2 s, or "Couldn't switch" 4 s (states.py:2199-2208).

## 2. `GDPlayer` (GD.py, unchanged by ruling)

- `insert_tape` 168-170 to `create_playlist` 185-196: `playlist_clear`, `loadfile urls[0]`, appends, `playlist_pos = 0`, `pause()`. Returns without waiting for the file.
- `play(wait=True)` 230-236: `retry_until_true(reset_audio_device)` (up to 7 tries, 1-2 s apart, 52-59), `pause=False`, then `wait_until_playing` if `wait`. `pause` 238-243: sets `pause` only. `stop` 245-247.
- `reset_audio_device` 209-228: waits on `audio-device` only when the device is `null`.
- `seek_to(track_no, destination=0.0, threshold=1)` 310-337:
  - bounds check (`track_no > len`, off by one), read `pause` and `playlist-pos`, `self.status()`;
  - `if current_track != track_no:` set `playlist-pos`, `time.sleep(5)`;
  - `duration = self.get_prop("duration")`; `if (destination > duration) ...` raises `TypeError` when None (line 325; line 324 only for negative);
  - `seek(destination, reference="absolute")`; `play()` if it was not paused; then `abs(time_pos - destination) > threshold` raises (a None `time_pos` raises too);
  - `except Exception: logger.warning(e)` on logger `timemachine.GD`. **It never raises.**
- `status()` 378-392 runs before the seek inside the same try: with `raw.time_pos` set and `time_remaining` None it raises and the seek is skipped.
- `get_prop` 375-376 to `_get_property`; python-mpv returns None for an unavailable property.
- `jump_to` 339-344 is `seek_to(index, 0.0)`; `fseek` 346-373. There is no eager/lazy loading switch: all URLs are appended at once and mpv loads files itself. No `duration` or `playlist-pos` methods; both are mpv properties.

## 3. `PlayerAdapter` (adapters.py:255-375) and the app's clock

- **There is no `PlayerAdapter.seek_to`.** `_restore` and `_do_seek` call `adapter.player.seek_to/fseek` directly.
- `jump_to` 329-345: jack sets `playlist-pos` once (or `seek(0.0)` on the current track), no wait.
- `play` 307-321: rewind to 0 if `at_end()`, `player.play(wait=False)`, `wait_for_property("core-idle", ...)`; returns False after `PLAY_WAIT` (10.0, line 252). It returns True without waiting when `type(player)` has no `wait_for_property` (316-317).
- `_limit_waits` 264-290: instance-level `bounded` wrapper, set with `object.__setattr__`. Honours a given `timeout`, else 10 s; returns False on timeout **and logs a warning each time** (`wait for %s ran out after %ss`), True otherwise.
- Safe read: `_prop(name)` 370-375 (None on any error). `progress()` 363-368 reads `time-pos`, `duration` with `time.monotonic()`. `track_index` 350, `at_end` 353-358.
- No existing adapter helper waits in steps or watches shutdown. Precedents in app.py: `_wait_ip` 1259-1273 (`self.clock` + `self._sleep`, plus an iteration count "whatever the clock does"), `_wait_boot_ip` 599-610 and `_swap_wait` 658-660 (`self._stop.is_set()/wait`).
- Clock and sleep: `clock` is positional, `sleep=time.sleep` (app.py:201, 205); `main` passes `time.monotonic` and no sleep (app.py:1419). Tests: `AppClock` (ui_fakes.py:129-144; `advance`, and `sleep` that advances). **`make_app` (test_ui_app.py:610-617) and `th_make_app` (test_ui_menus.py:113-) do not pass `sleep=`**, so `_sleep` is real `time.sleep` while the clock is frozen.
- Shutdown: `App.stop` sets `_stop`, puts None on `work`, joins 2 s (app.py:1289-1299); threads are daemons. `ui-player` sees None only after the current command returns.
- The 1 s position read (`_idle`, app.py:718-720, 1128-1139) runs on the same thread, so it does not run during a switch; it runs right after. No concurrent mpv read from `ui-player`. `ui-menu` may set volume but skips while `_swapping` (1075).

## 4. What else happens during a wait of up to 30 s

- **Controls:** `switching` takes none: `"switching": {}` in PRESS (states.py:2359), HOLD only on dial/playing/paused (2364), no TURN entry (2365-2370). So no Stop, skip, second switch or Restart can be queued from the box. Held by test_ui_menus.py:1624-1633.
- **No controller timeout** for switching: not in the 30 s idle list (states.py:2289), no sleep (2308 needs dial/paused). It ends only on `on_switched`.
- **Still queued on `ui-player`:** `("save",)` every 5 s (states.py:663-665; `_player_stopping` is False during a speaker switch, 667-670), so about 6 pile up and run after. `facts` reads can also queue. Test: test_ui_menus.py:1469-1478.
- **Player reports:** -1 ignored (`switch` pending or state switching, states.py:495-498); reports from mpv observers dropped while `_swapping`. No position messages, so no OFFLINE (`busy`, states.py:1021); `call_done` resets the stall clock (597-602).
- **A running quiet tour load** is given up before the switch (states.py:2169). A late load is settled before the switch runs (app.py:727-728). Queued SONOS/rollback notices wait for dial/playing/paused (states.py:2312).
- **Today already blocks:** 5 s sleep in `seek_to`, then `adapter.play()` up to 10 s, plus `reset_audio_device` waits (10 s each, retried). Stop/Restart are already dead for that time; the new wait lengthens the same blocked state to roughly 30 s plus play.
- **Stopping the program** mid-wait: nothing interrupts a plain sleep loop today; the join gives up after 2 s.

## 5. Tests that hold today's behaviour

Exact claims on a switch to the jack (all use `SpJack`, test_ui_menus.py:1155-1190):
- 1457: `assert sp_calls(w, "jack") == [("insert", w.source), ("seek_to", 2, 42.0), ("play",)]`
- 1496 (failed switch, back to jack): `== [("stop",), ("seek_to", 2, 42.0), ("play",)]`
- 1509: `sp_calls(w, "jack")[-2:] == [("seek_to", 1, 7.0), ("play",)]`
- test_fix_pack.py:730: `assert ("seek_to", 4, 42.0) in sp_calls(w, "jack")`

Others that run the jack branch without asserting the exact calls:
- test_show_end.py:735-752 (real `seek_to` on `GdJack`, `duration` 200.0; `waited_within_the_limit` 710-713 asserts every wait has `timeout <= adapters.PLAY_WAIT` and total clock time `<= PLAY_WAIT * len(waits)`). **A 30 s `wait_for_property` timeout would break line 712.**
- test_favorites.py:4516-4590 (`Jack` with `seek_to` that sets `playlist-pos`; `get_prop` raises KeyError for `duration`; no `wait_for_property`); switches to "" via the `switch` helper and line 5285.
- test_paper_stage.py:241-260 (`sp_go(w, "THIS BOX")` at 250); test_ui_menus.py:1549-1577.
- test_this_day.py:971-986 (switch gives up a tour load first).
- test_ui_polish.py: a grep for seek/jack/switch/speaker found nothing that holds this path (its grep returned no lines).

What the fakes offer:

| Fake | `duration` | `wait_for_property` | Notes |
|---|---|---|---|
| `SpJack` (menus:1155) | none, any unknown name raises | not on the class | no `get_prop` |
| favorites `Jack` (4516) | KeyError | none | |
| show_end `Jack`/`TimedJack` (25-97) | `get_prop` gives None | only `TimedJack`; asserts a timeout; only `core-idle` moves with time | |
| `GdJack` (654-699) | 200.0 fixed | yes, advances the clock | real `GDPlayer` methods |
| `FakeJack` (test_ui_app.py:1513-1543) | 200.0 fixed | none | `jack_with_real_seek_to` records `GD.time.sleep` |
| `conftest.FakeMPV` (test/conftest.py:190-) | unset reads None | not seen | `mpv` is always stubbed in tests |

No test covers: room to jack with a paused show, `duration` None, or a seek on a not-yet-loaded file. A new test needs a fake whose `duration` becomes known after N seconds of the app's clock, with `sleep=clock.sleep` passed to `make_app`.

## Risks and traps

1. **Stale `duration`.** A non-None `duration` may belong to another file. The jack keeps the old tape loaded after `stop()` (GD.py:245-247), `playlist_clear` keeps the current file, and mpv's manual says a replacing `loadfile` returns before the old file stops and loading happens independently. Likewise right after writing `playlist-pos`. "Wait until not None" alone can read track 0's or the previous tape's duration. How the real mpv behaves here is **not verified**; fakes will not show it unless written to.
2. **Older fakes and the wait.** `SpJack` and favorites `Jack` never report a duration. A wait applied to them runs the full 30 s, adds a log line, and with real `time.sleep` plus frozen `AppClock` a clock-only loop **never ends**. The `hasattr(type(player), "wait_for_property")` guard (adapters.py:316) skips both. `TimedJack` gives `duration` None but no current test switches to it.
3. **`seek_to` cannot report failure.** "If ... the seek fails ... one log line" cannot be seen from its return. It already logs its own warning (GD.py:335), so an app line can make two.
4. `seek_to`'s post-seek check (GD.py:331-333) may log a warning after a good seek if `time-pos` is None or not yet moved on a slow stream. Not verified on real mpv.
5. After a timeout, calling `seek_to` anyway logs the TypeError; with another track it also sleeps 5 s. "Plays from its start" still needs the track set: `seek_to` currently sets `playlist-pos`, so skipping it without setting the track leaves track 1 playing (both after `insert_tape` and after `stop()`).
6. Waiting through `wait_for_property` in steps logs one "ran out" warning per step, against "one log line"; one 30 s call breaks the limit of test_show_end.py:712 only if reached there (`duration` is 200.0, so it returns at once) but cannot be stopped on shutdown.
7. An exception out of the wait at app.py:975 is treated as a failed switch and undoes it.
8. A position past the jack file's duration (room played another format) raises and plays from 0:00; that is the "seek fails" case.
9. The wait also delays `switched`, so the screen shows "Looking" for up to about 30 s plus play time. No controller change is needed for that to stay safe.
10. Whether writing `playlist-pos` to the already current entry restarts the file (failed switch back on track 0) is not verified; mpv's manual says only that writing "may start playback at the new position".

## Open choices (option that changes less of today's code)

1. **Where the wait lives:** in the jack branch of `_restore` (app.py:1036-1039), which covers both call sites and leaves the room branch and the controller alone.
2. **How to wait:** poll `adapter._prop("duration")` with `self.clock`/`self._sleep`, as `_wait_ip` does (count bound plus `self._stop`), rather than `wait_for_property`; it leaves `_limit_waits` as is.
3. **Players without `wait_for_property`:** skip the wait, the existing guard at adapters.py:316. Older tests then stay unchanged, including the three "one `seek_to` and a `play`" claims, which would then not need the edit the brief's fork table allows.
4. **Seek:** keep calling `player.seek_to(track, pos)`, with the track already set and loaded so it does not sleep. Alternative that sees failures: `player.seek(pos, reference="absolute")` from `ui/`; it departs from today's call and from the brief's test wording ("with `GDPlayer.seek_to`'s real behaviour"), so keep `seek_to`.
5. **Ended or stopped show:** today the jack branch seeks for every play_state. Keeping that means those switches wait too; no narrowing is asked by the brief.
6. **Screen and controls during the wait:** leave as today (no new text, controls dead).

## Sources and confidence
Repo facts: read directly, high confidence; nothing executed. External: python-mpv `wait_for_property`/`_get_property` from https://raw.githubusercontent.com/jaseg/python-mpv/main/mpv.py (main branch, not the box's installed version; setup.py:55 asks `>=1.0`); mpv `loadfile`, `playlist-pos`, `duration` ("If the duration is unknown, the property is unavailable") from https://raw.githubusercontent.com/mpv-player/mpv/master/DOCS/man/input.rst. The stale-`duration` window and seek-before-load behaviour are inferences, not confirmed by those pages.
