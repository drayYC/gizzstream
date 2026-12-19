# Discovery notes: fix-pack, area app-player (read-only, main = 0e3a267)

## Brief claims checked (bullets 1 and 6)
Bullet 1 (jack jump):
- `states._flush_skip` emits `("jump_to", i)`: holds. `timemachine/ui/states.py:899`, emit at `:905`. It runs from `_step_play` (`:829`) and `_tap_skip` (`:890`).
- `App._do_jump_to` calls `PlayerAdapter.jump_to`: holds. `ui/app.py:735-736` is a one-line `self._adapter.jump_to(index)`.
- `PlayerAdapter.jump_to` at `adapters.py:292` and `at_end` at `:304`: holds. `jump_to` returns if `at_end()` and else calls `self.player.jump_to(index)`.
- `GD.GDPlayer.jump_to` at `GD.py:325`: holds. It clamps to `len(self.playlist)-1`, returns if the playlist is empty, and calls `self.seek_to(idx, 0.0)`.
- `seek_to` at `GD.py:296`: holds. It reads `paused = get_prop("pause")` and the current `playlist-pos`, and calls `self.status()`. If the track differs it sets `playlist-pos` (`:305`) and runs `time.sleep(5)` (`:307`). It then does `self.seek(destination, reference="absolute")` (`:314`), calls `play()` if not paused (`:316`), checks `time-pos` and swallows exceptions with a warning.
- "Holds `ui-player` for 5 s per skip": holds (the sleep is in the call chain).
- "Classic calls `seek_to` itself": not checked here (livemusic.py is outside my area).

Bullet 6 (Sonos track list):
- `sonos.show_urls` at `sonos.py:275`: holds. It returns `[tracks[i] for i in playable], urls`, so a track without a web file (the set break) is dropped.
- `_TapeView` at `:417`: holds. `tracks()` returns only the queued tracks. `_Show.view` (`:446`) builds it, and `SonosPlayer.tape` (`:525`) returns `show.view`.
- `App._do_play` at `app.py:682`: holds. `titles = tuple(t.title for t in tape.tracks())` is at `:690`, inside `archive_lock` and BEFORE `adapter.insert_tape(tape)` (`:693`). `Tape(...)` is built at `:700`.
- `App._do_switch` at `:788`: holds. It maps by title at `:811` with `map_track(old_titles, titles_of(player), track)`. `old_titles` comes from `titles_of(self._adapter.player)` at `:796`. It does not change the controller's titles.
- `titles_of` at `:154` and `map_track` at `:162`: hold.
- "`Controller.on_ended` and tour mode use `len(self.tape.titles)`": DIFFERS in detail.
  - `on_ended` (`states.py:394`) does not read the titles. `_tour_pick` (`:412`) uses `snap.next_show`.
  - On Sonos the end arrives as `("track", None)`, which `app.py:394-397` sends straight to `c.on_ended()`.
  - On the jack the end is judged in `on_player_idle` (`states.py:389`): `self._player_track != len(self.tape.titles) - 1` means not ended.
  - Other readers of `len(titles)`:
    - `_target` (`:893`) clamps the skip target.
    - The view builder (`:793`, `:795`) takes the shown title and N.
    - `_pick_scene` (`:1069`, `:1070`) takes the song-cue title for `scenes.next_scene`.
  - So with a stale full list, a Sonos show ends fine, but N, the skip clamp and titles are off. The jack end check would be wrong only if the jack used a different list, and it does not.

## 1. Jack skip: what to change and how to observe it
Fix point: `PlayerAdapter.jump_to` (`adapters.py:292`).
- Keep the `at_end()` early return.
- Sonos: `self.player.jump_to(index)` unchanged.
- Jack: clamp to `len(player.playlist)-1`, return if the playlist is empty, and read `playlist-pos` with `self._prop("playlist-pos")`.
  - Same track: `self.player.seek(0.0, reference="absolute")`. `seek_to` also calls `play()` if not paused.
  - Different track: `self.player._set_property("playlist-pos", idx)` only.
- Pause: mpv keeps its `pause` property across a playlist-pos change, so a paused box stays paused. A paused box needs no `play()`. `at_end` is excluded, so mpv is not idle.
- `PlayerAdapter` wrapping of the GDPlayer:
  - `__init__` (`:222`) calls `_limit_waits` for a non-Sonos player (`:227-253`). That puts a bounded `wait_for_property` on the instance (cut at `PLAY_WAIT` = 10 s) only if `type(player)` has `wait_for_property`.
  - `play()` (`:270`) sets `playlist-pos` 0 itself at the end via `player._set_property`.
  - `track_index()` reads `playlist-pos` through `get_prop` (`_prop` swallows exceptions to None).
  - `pause()` just calls `player.pause()`. The adapter has no `pause` property of its own. `get_prop("pause")` is on the player.
- The classic UI is untouched because `GD.py` stays unchanged. The new UI's other `seek_to` callers are `_restore` for the jack (`app.py:864`, `seek_to(track, pos)`), and that keeps its 5 s sleep (a switch, not a skip). Flag that this is not a skip path.

Fakes:
- `test/conftest.py:190` `FakeMPV` implements ONLY `command("loadfile", ...)`. Any other command raises `NotImplementedError` (`:216`). Properties are a dict via `_set_property` / `_get_property`. It has no `seek`, `wait_for_property` or `get_prop`, so it cannot run a real `GDPlayer` seek.
- `test/test_ui_app.py:1510` `FakeJack` is the best fit.
  - Members: `playlist`, `props` (`pause`, `playlist-pos`, `duration`, `time-pos`), `get_prop`, `_set_property`, `status`, `seek(destination, reference)` and `play(wait=True)`. Every call is recorded in `jack.moves` as `("playlist-pos", n)`, `("seek", dest, ref)` and `("play",)`.
  - It has no `jump_to`, so `PlayerAdapter(FakeJack)` raises AttributeError today. That is the "must fail on main" shape the brief wants.
  - It has no `wait_for_property`, so `_limit_waits` returns early.
  - `jack_with_real_seek_to` (`:1535`) records `time.sleep` through `monkeypatch.setattr(GD, "time", SimpleNamespace(sleep=sleeps.append))`. Use it for "no sleep": after the fix, `sleeps == []` and `moves == [("playlist-pos", 4)]`.
  - A paused test sets `props["pause"] = True` and asserts there is no `("play",)`.
  - The same-track test expects `[("seek", 0.0, "absolute")]` with no play when paused.
- For "main must fail": on main, `PlayerAdapter(jack_with_real_seek_to(...)).jump_to(4)` calls `jack.jump_to`, which is missing. Bind `jack.jump_to = functools.partial(GD.GDPlayer.jump_to, jack)` so main produces `[("playlist-pos",4),("seek",0.0,"absolute"),("play",)]` and `sleeps == [5]`.
- Through the app path: `make_app(...)` in test_ui_app.py (`:610`), then `app._adapter = PlayerAdapter(jack)` and `app.execute(("jump_to", 4))`. `App._do_jump_to` is dispatched by name from `execute`.

## 2. Sonos titles: current flow and fix points
- `_do_play` (`app.py:682-705`) builds `Tape.titles` at `:690` from the archive tape (all tracks, including the "Set Break"). Fix: after `adapter.insert_tape(tape)` (`:693`), use `titles_of(adapter.player)`.
  - Order and lock: today the tape read is under `archive_lock`, and `insert_tape` and the rest run outside it.
  - Fallback: `titles_of` returns `()` on any exception or if the player has no `.tape`. Fakes without `.tape` (see Tests) would then give empty titles, so fall back to the archive titles when it returns `()`.
  - Jack: `GDPlayer.insert_tape` (`GD.py:159`) sets `self.tape = tape`, so titles are identical to today.
  - Sonos: `SonosPlayer.tape` returns `_Show.view`, and `view.tracks()` is the queued list.
- `_do_switch` (`:788-839`): the old tape's titles on screen are never replaced.
  - Facts: `_tape` is `self._tape` (set at `:698`). It is the archive tape, or `getattr(tape, "source", tape)` for a `_TapeView`. `new.insert_tape(...)` runs at `:808`, then `self._restore(new, map_track(old_titles, titles_of(player), track), ...)` at `:811`.
  - After the switch the controller still holds the OLD list. The message is `("switched", ok, target-or-previous, previous)` (`:838`), handled at `app.py:415-416` by `Controller.on_switched` (`states.py:1648`). That only does `self.tape = replace(self.tape, room=output)` (`:1658`).
  - So a controller-side change is needed. Either add the new titles to the `switched` message and have `on_switched` do `replace(self.tape, room=output, titles=new)`, or post a separate message.
  - Also map `controller.track` (Controller `self.track`, `_player_track`) to the new list's index. Today it keeps the old index. The player's next `on_position` and `on_track` readings do move it, but only if `track != self.track and burst is None and verify_at is None and not busy` (`states.py:368-370`).
- Song cues: `_pick_scene` (`states.py:1060-1071`) uses the screen's `view.track` / `view.n` / `self.track` against `self.tape.titles`. So once titles match the room's list, cues follow.
- Skip clamp `_target` (`states.py:892-893`) reads `len(self.tape.titles)`, so a longer-by-one list lets a skip jump to a slot the room does not have.

## 3. Boot restore of a saved TRACK_NUM
The path does not exist.
- `adapters.SavedState` (`adapters.py:441-447`) has `track_num` and `tape_id`, and `load_saved_state` (`:450-472`) fills them. Its docstring says "Nothing starts playing from it."
- `track_num` and `tape_id` are never read outside `adapters.py:446-471`. A grep of `timemachine/ui` finds only those lines and the writes at `app.py:921-928` (`_do_save` writes `TRACK_NUM`: `adapter.track_index()`, None if negative).
- `App._load` (`app.py:505-530`) uses `self._saved` only for the date (`_first_date`, `:545-553`) and the jack volume (`_set_saved_volume`, `:716`, and `on_loaded` volume). It never starts or restores a tape.
- Output at boot: `make_player` (`:601-`) and `default_make_player` (`:1127`) use `sonos.choose_player(saved_speaker)`, falling back to the jack with a missing-room notice. No code loads a saved show onto either output at boot.
- So the only place a saved track or output change meets a loaded show is `_do_switch`. The brief's "map by title at boot" is not needed. Report "path does not exist; `TRACK_NUM` is only saved, never restored on the new UI". The classic UI's restore is in `livemusic.py` / `controls.py` (matches in `controls.py`, `livemusic.py`, `m78rpm.py`); not examined.

## 4. Existing tests to reuse or update
Reuse:
- `test/test_ui_app.py`:
  - `FakeJack` (`:1510`) and `jack_with_real_seek_to` (`:1535`).
  - `make_app` (`:610`), `open_dial`, `select`, `flow_tape` (`:669`), `FLOW_TITLES`.
  - `R1Archive` / `R1Tape` / `R1Player` (`:1226-1281`). `R1Player` lacks a `.tape`, so `titles_of` gives `()`.
  - `PickTape` / `PickAdapter` (`:2142`, `:2156`). `PickAdapter` has its own `insert_tape`.
  - `HoldRig` (`:1982`) and `lagged` fixtures (hold, skip, Sonos window tests at `:1569-1942`).
  - r9 skip tests (`:1608-1673`) drive the controller only (`rig.ctl.take_commands() == [("jump_to", n)]`).
- `test/test_ui_menus.py:1101-1330` has the speaker-switch rig (`sp_world`, `SpJack`, `SpRoom`, `SpSource`, `SpView`, `sp_start`, `sp_run`) and `test_sonos` fixtures `loaded`, `make_tape`, `playing`, `poll`, `set_data`, `world` imported at `:1104`.
  - Gaps for the fix:
    - `SpSource.tracks()` gives the same titles for both players. `SpRoom.insert_tape` wraps in `SpView` with the same titles, so nothing drops a track and nothing exercises a break.
    - `SpJack` has no `.tape` property (it sets `self.tape` in `insert_tape`).
    - To show the bug, give `SpSource` a "Set Break" title and have `SpView` drop it.
- `test/test_sonos.py`:
  - `test_show_urls__set_break_is_not_sent_or_listed` (`:782`), `test_load__break_is_not_queued_or_listed` (`:1270`). These use `tape.insert_breaks({"long": [2]}, force=True)`, `three_tracks(make_tape)`, `World(tape)` and `world.load()`. Real `SonosPlayer` on a fake room and clock.
  - `:2149` builds `titles` without "Set Break".
- `test/ui_fakes.py`: `BlockingPlayer` (`:186`, has `jump_to`, `play`, `pause`, `stop`, `next`, `prev`), `MenuRig` (`:247`, `start_show`, `run`, `commands`), `FakeDiscovery`, `AppClock` and `FakeClock`.

Tests that assert current behaviour and may need to change:
- The r9 GD jump tests (`:1543-1566`) test `GD.GDPlayer.jump_to` directly, which stays unchanged. They stay valid.
- A test that has the app call `adapter.jump_to` on a jack double and expects `player.jump_to` called: not found in the new-UI tests (`jump_to` hits are controller commands, Sonos player calls, and `SpRoom.jump_to` on rooms). `SpRoom.jump_to` is Sonos-only and unchanged.
- Any test using `R1Player` or `FakeJack`-like jack doubles through `_do_play` and expecting `Tape.titles` from the archive: I did not run them. `R1Player` has no `.tape`, so the `()` fallback above must apply for them to stay green. (Not run; I cannot run tests.)

## 5. Docs made stale
- `docs/ARCHITECTURE.md:157` ("`GDPlayer` calls `seek_to(index, 0.0)`"). The new UI's `PlayerAdapter.jump_to` now sets `playlist-pos` itself, with no wait and no seek (a same-track jump seeks to 0:00). Add that classic still uses `seek_to`.
- `docs/ARCHITECTURE.md:148` (Sonos queue titles) and `docs/UI.md:995` ("load the same tape at the same track and position"): should say the screen's track list is the player's own list on both outputs, mapped by title on a switch.
- `docs/UI.md:861` ("Both players have `jump_to(index)`", repeated). Note the adapter does the jack jump.
- `docs/UI.md:799-803` skip rule is about the controller and stays as is.
- Docs about Dial footer, S24, and the others are outside my area.

Not verified: nothing was run (read-only). The python-mpv behaviour that `pause` persists across a `playlist-pos` change is from my knowledge of mpv, not a source I fetched. Check it on the box (H1).
