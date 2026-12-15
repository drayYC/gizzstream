# discovery-notes-players: players-speaker (Standard build ui-menus)

Read-only. Nothing was run. I read the brief, `docs/CONTEXT.md`, and the code below. I did not read `docs/ARCHITECTURE.md` in full. D-numbers come from grepping AMENDMENTS (D-82, D-103, D-109, D-113, D-118).

## Brief claims checked

| Claim | Verdict |
|---|---|
| COALESCE=0.25 at states.py:31, DISAGREE=3.0 at :32 | CONFIRMED |
| `_tap_skip`/`_flush_skip` at :652-679 | CONFIRMED (`_tap_skip` 652-664, `_target` 666, `_sends` 669, `_flush_skip` 673-679) |
| `call_done("jump_to")` sets `_verify_at=now+3` at :291-298 | CONFIRMED (298: `now + DISAGREE`) |
| `_step_play` adopts `_player_track` at :611-614 | CONFIRMED |
| `on_position` at :248-264 | CONFIRMED |
| Jumps run one at a time on `ui-player` | CONFIRMED, but they never queue. See item 4. |
| `app.default_player` at app.py:534-544 | CONFIRMED |
| `sonos.choose_player` at sonos.py:997-1011 | CONFIRMED |
| `GDPlayer.__init__` runs `sudo pulseaudio stop` | DIFFERS. `__init__` (GD.py:124) calls `set_audio_device()` (:134). With no "pulse" argument that calls `stop_pulse_audio` (:157, :184-187), which runs `os.system("sudo service pulseaudio stop")`. It is `service`, not `-n`, and the result is ignored. |
| `find_rooms`/`choose_speaker` (:122-132) return rooms only at the end | DIFFERS in part. `choose_speaker` is at :122-132, but `find_rooms` is at :73-109. With `want=None`, `find_rooms` returns as soon as the first non-empty discovery lands (:99-102). It waits the full 10 s only when nothing is found. SoCo itself returns the whole set at once (item 2). |
| Brief's `SONOS_SPEAKER` and `save_options` facts | Not in my area. |

## 1. How the new UI gets and holds its player

**Creation.** `App._player_loop` (app.py:366-386) runs on the `ui-player` thread.
- Line 368 calls `self._make_player(self._post)`, which is `default_player` (app.py:534-544).
- `default_player` reads `sonos.saved_speaker(config.optd)` at :538. That function (sonos.py:112-115) reads `optd["SONOS_SPEAKER"]`, which `config` loaded at import.
- It then calls `sonos.choose_player(name, GD.GDPlayer, discover=sonos.soco_discover)`.
- `choose_player` (sonos.py:997-1011): an empty name gives `make_jack()` (the class `GDPlayer` called with no arguments) and missing `None`.
  - Otherwise it runs `find_rooms(discover, want=name, deadline=PLAYER_SEARCH_SECONDS)`, which is 10 s (sonos.py:21).
  - A match gives `SonosPlayer(found[1])`. A constructor error or no match gives `make_jack()` with `missing=name`.
- `default_player` then wires the observers onto the new player:
  - Sonos: `play_state_observer(lambda playing: post(("external_pause", not playing)))` (app.py:540).
  - Jack with `PULSEAUDIO_ENABLE`: `set_audio_device("pulse")` (:542).
  - Both: `property_observer("playlist-pos")(lambda _n, v: post(("track", v)))` (:543).
- The result is wrapped in `adapters.PlayerAdapter(player)` and stored as `self._adapter` (app.py:369; initial `None` at :118).
- `sonos_missing` is posted if the room was missing (:370-371).

**Who holds a reference.**
- `self._adapter` is read only by `ui-player` code: `_do_play` (:404, :416), `_set_saved_volume` (:432-436), `_do_stop/pause/resume/jump_to/seek` (:440-453), `_do_audio_device` (:459-461), `_do_save` (:471-476) and `_idle` (:494-495).
  - The app thread never touches it. All control flows through `self.work` (FIFO `queue.Queue`) and `self.inbox`.
  - So the swap can be one assignment of `self._adapter = PlayerAdapter(new)`, made on `ui-player`.
- `PlayerAdapter` (adapters.py:200-248) is a thin wrapper. `is_sonos` is an `isinstance` check against `sonos.SonosPlayer` (:208-209).
- `adapters.save_state(current, adapter.player, jack_volume, path)` (adapters.py:345-349) passes the player to `sonos.state_to_save` (sonos.py:1045-1049). On Sonos, `VOLUME` is replaced by the jack's. Nothing else holds the player.
- `App._playing = (tape.identifier, venue, iso)` (:415) holds the tape's id only, not the tape object. The switch needs the tape object, so keep it in a new field set in `_do_play`. Re-picking with `_pick` under `archive_lock` also works. Or read it from the old player: `GDPlayer.tape` is the tape, and `SonosPlayer.tape` is a `_TapeView`. Unwrap it with `.source`, because `insert_tape` already does (sonos.py:686).

**What must change for a runtime swap.**
1. **Observers.**
   - Today they are registered once, inside `default_player`.
   - Move the wiring into a helper that runs for each new player.
   - Make each closure drop messages when `player is not the current one`, or the old Sonos player's late reports will arrive after the switch (next point).
2. **Old SonosPlayer.**
   - `SonosPlayer.close()` (sonos.py:485-486) only sets `_closed`.
   - The `sonos-poller` thread (started at :720-729, loop at :731-734) exits on its next 1 s wait. A poll already in flight can still reach `_settle`, then `_deliver`, then the observers (:582-597, :772-797).
   - That would post a stale `("track", n)` or `("external_pause", ..)` after the swap.
   - Fix in `sonos.py`, which is allowed as "what the switch needs": make `close()` clear `_pos_observers` and `_play_observers`, and have `_deliver` skip when closed. Add the identity guard in the closures as well.
   - Do not call `GDPlayer.close()` (`terminate()`), because the jack is kept for reuse.
3. **The jack.**
   - "One GDPlayer at most per process" means caching it in the App (new field, e.g. `self._jack`). Every `GDPlayer()` call runs `sudo service pulseaudio stop` through `os.system`, which blocks `ui-player`. Do it on `ui-player`, never on the app thread (ruling 1).
   - A jack that has been swapped out should be paused, not stopped. `GDPlayer.stop()` is `playlist_pos = 0` then `pause()` (GD.py:231-233).
   - Observers registered on an idle jack stay attached. See the `playlist-pos` risk below.
4. **Controller state.** The pure controller needs:
   - a new COUNTED command (e.g. `switch`, added to `COUNTED` at states.py:58) so `busy` blocks `on_position` adoption and `_flush_skip` during the swap;
   - a result callback that resets `_player_track`, `_verify_at` and the burst;
   - a way to update the room name shown on the tape. `Tape.room` is set in `_do_play` from `adapter.player.room_name` (:416) and drawn at states.py:576. It goes stale after a switch.
5. **Other `ui-player` state.**
   - `_volume_set` (:432) makes the saved jack volume apply only once per process.
   - A new jack object needs `_set_saved_volume()` on its first use. After a Sonos start the flag is still False, so the first jack load works.
   - `self._playing` stays valid.
   - `_do_audio_device` and `_idle` read `self._adapter` fresh each time, so they follow the swap.
6. **Config.** Also update `config.optd["SONOS_SPEAKER"]` in memory after the save helper writes the file, so a later `saved_speaker(config.optd)` read agrees.
7. **Risk to test.** `("track", None)` makes the app call `c.on_ended()` (app.py:225). The jack's `playlist-pos` observer fires when `create_playlist` runs `playlist_clear` (GD.py:172). If that ever reads None, a switch to the jack shows "ended". Cover this with a test, or mute the observers during the swap.

## 2. Discovery (SoCo)

**Current code.**
- `soco_discover(timeout)` (sonos.py:39-44) calls `soco.discover(timeout=...)`.
- `find_rooms` (:73-109) runs the discover call in a daemon thread `sonos-search`, repeating every `pause` seconds.
  - `discover` is an injection point: `find_rooms(discover=..., want=None, deadline=10.0, pause=1.0)`.
  - It stops at the first non-empty set when `want is None` (:99-102) and publishes it via `seen[:] = [rooms]` (:100).
  - Names are read sequentially in `_named_rooms` (:47-58). Each `speaker.player_name` is a network call that may hang.
  - The caller blocks in `thread.join(deadline)` (:107) and gets one list at the end.
- `choose_speaker` (:122-132) is the classic flow: `searching()`, then `find_rooms`, then `select("Speaker", labels)`. Only classic uses it. The new `menus.py` should not use it.

**SoCo facts** (Context7 docs for `/soco/soco`, `doc/api/soco.discovery.rst`; source `soco/discovery.py` on master, fetched and summarised):
- `soco.discovery.discover(timeout=5, include_invisible=False, interface_addr=None, household_id='Sonos', allow_network_scan=False, **scan_kwargs)` "will block for up to timeout seconds". It returns a set of SoCo instances, or `None`.
- Per the source, it **returns on the first matching SSDP response**. It builds the set from that one player's topology (`zone.visible_zones`), not from many responses. So it is neither a stream nor "at the end of the timeout". It returns all rooms of the household at once, when the first speaker answers.
- There is **no callback API and no event-based discovery**. I found no `discover_thread`; the fetch of the master source showed no callback-based function.
- `scan_network(...)` is a fallback for multicast problems and also blocks. With `multi_household=False` it stops at the first speaker found.
- The docs warn that a returned SoCo may not be reachable, because the topology can lag (e.g. a speaker recently switched off). That matches the "Office with its speaker off" case.

**Consequence for ruling 7.**
- SoCo cannot report zones "as found" one by one. The earliest possible signal is the first `discover()` return, which already carries every visible room.
- The only slow part we control is the per-room `player_name` read in `_named_rooms`. A small `find_rooms` variant could take an `on_found(rooms)` callback, or a `_named_rooms` that reports each name as it is read.
- If the speaker menu runs a repeated search (SEARCH AGAIN or a retry loop), a callback also lets later retries add rooms.
- Recommendation: add rooms when the search thread publishes. Fire the callback from the existing search thread, not a new one. The posting side must ignore results from a search that has been superseded.
- The brief allows adding rooms at the end. The simplest correct path is one callback when `discover()` returns plus one per name read.

## 3. Player APIs for "same tape, same track, old position, same play state"

There is no shared base class. `PlayerAdapter` already offers the common calls (adapters.py:211-241):

| Need | GDPlayer (GD.py) | SonosPlayer (sonos.py) |
|---|---|---|
| Load | `insert_tape(tape)` :159, then `create_playlist` :171: `loadfile` of each url, `playlist_pos = 0`, `pause()`. Raises `IndexError` if no urls (`urls[0]` :176). Accepts the tape object. | `insert_tape(tape)` :684. Accepts a tape or a `_TapeView`. **Raises** `NothingToPlay` (Plex, or no playable file) or `RuntimeError` on a load failure. Leaves the player *armed* at track 0, stopped. |
| Play | `play(wait=True)` :216 (resets the audio device, `pause=False`, `wait_until_playing`, **no timeout**). Rarely raises. | `play()` :839 via `_command` (:605-616), which **catches and logs every error**. It never raises. |
| Pause | `pause()` :224 | `pause()` :883, same (never raises) |
| Stop | `stop()` :231: `playlist_pos = 0` then pause. This loses the track. | `stop()` :891, via `_command` so it **never raises** to the caller. `_stop` :894-905 always arms at slot 0, even when the room call failed. This also loses the track. |
| Jump to track | `jump_to(i)` :325 calls `seek_to(i, 0.0)` (:296-323). It swallows errors (`logger.warning`) and does `time.sleep(5)` when the track changes. | `jump_to(i)` :939. While armed it only sets `_slot` and sends nothing (:948-951). Never raises. |
| Seek to a position | `seek_to(track, destination)` is absolute and error-swallowing. | **No absolute seek exists.** There is only `fseek(jump, sleeptime)` (:958), relative to the room's position (:966-994). |
| Position | `get_prop("time-pos")`, `"duration"`, `"playlist-pos"`. `get_prop` retries 20 times (:361). | `progress()` :445 returns remembered values only. `(None, None, read_at)` inside the 4 s skip window. `get_prop("playlist-pos")` is `_slot`. |

**Which calls raise.**
- Sonos: only the `SonosPlayer(room)` constructor (`room.player_name` and `volume` are read at :366-369) and `insert_tape` raise. Everything else logs and returns.
- So "the old room's `stop` raises" is not possible through the real `SonosPlayer.stop()`.
  - A test must use a fake player that raises, or a fake room. Still wrap `stop()` in try/except, as ruling 7 says.
  - The classic "Sonos pause failed ... 701" in the log is that swallowed path.
- A failed `play()` after a good `insert_tape` is invisible to the caller.
  - "Couldn't switch" can only be triggered by the constructor failing or `insert_tape` raising.
  - That is the right gate (an unreachable room fails in the constructor or `insert_tape`).
- Jack: `GDPlayer()` can raise on mpv init. `insert_tape` can raise (`IndexError`, mpv errors).

**If a Sonos stop raised first.** It is independent. The old player's failure leaves `_arm(0)` applied (sonos.py:905) and affects no other object. The jack player is built or reused separately.

**Capture before stop.**
- Both `stop()` calls reset the track to 0. Ruling 7 step 1 says stop first. So read `(track, position, play_state)` **before** step 1.
- The controller can pass them in the command (it has `track`, `_pos`, `play_state`). The old player's own `track_index()`/`progress()` are the alternative; they are None in the skip window.

**Restoring on each target.**
- Sonos target: `insert_tape` (armed at 0), then `jump_to(i)` (armed, sets the slot only), then `play()` (`play_from_queue(slot)`), then `fseek(pos, 0)` best effort. Right after `play_from_queue` the position is about 0, so a relative seek works as absolute.
  - To keep a "pause" state, call `pause()` after `play()` + seek. Or add a small `seek_to` method to `SonosPlayer` as "what the switch needs".
- Jack target: `insert_tape`, then `seek_to(track, pos)`. The jack is paused after load, so `seek_to` does not start it (`if not paused: self.play()`, :315). Then `play()` for the play state. When the track differs from 0 this blocks 5 s on `ui-player`.
- **Track index mapping.**
  - The Sonos queue drops tracks with no playable file (`show_urls`, sonos.py:251-280). `_TapeView.tracks()` lists only what is queued.
  - So a track index on one player can differ from the other when a show has unplayable tracks. Map by track identity (title or file name), not by number, or at least clamp. Normal shows have equal lists.
- **How the room is read today.**
  - `SONOS_SPEAKER` is read at `default_player`, app.py:538 (and classic's startup in livemusic).
  - `saved_speaker` (sonos.py:112-115) strips it and treats non-strings as "".
  - It is written only by the classic path (`livemusic.py:1031-1033`, `restart_with_options`). `config.default_options()` has `""` (config.py:83).

## 4. Skip logic in `timemachine/ui/states.py`

**Mechanics.**
- `_tap_skip` (:652-664) opens a `_Burst(start=self.track)` if none exists, adds ±1 to `net`, stamps `last`, and moves the shown `track`, `_pos` and offline flag immediately (optimistic screen). It then calls `_flush_skip`.
- `_flush_skip` (:673-679) returns while `now - b.last < COALESCE` **or `self.busy`**. Otherwise it closes the burst and emits `("jump_to", target)` if `_sends`.
- `busy` is `any(self._pending.values())` (:149-150). `_emit` increments `_pending[name]` at emit time (:407-410) for the `COUNTED` names (:58).
- **So at most one `jump_to` is ever queued or running.** No second one is emitted until the first returns.
  - Jobs on `ui-player` are FIFO (`self.work`, app.py:375) and are executed one at a time inline (`execute`, :388-399). Nothing is dropped or merged, except stale `play` commands (`made < self._cancelled`, :402).
  - The brief's "several jumps queue" is therefore wrong. Presses made while a jump runs stay in the one open burst. The burst keeps `last` updated and is flushed when `call_done` frees the controller. This is the "held back by the call" case that `test_r9__a_busy_worker_...` (test_ui_app.py:1619-1629) pins.
- `call_done("jump_to")` (:291-298) decrements, resets the stall and sets `_verify_at = now + DISAGREE`. It overwrites any earlier `_verify_at`.
- `_step_play` (:606-624), every step:
  - flush the burst if one is open;
  - if `_verify_at` has passed, clear it, and if `_burst is None and _player_track is not None and != self.track`, adopt `_player_track` (:611-615).
  - **This check does not look at `busy` or `_pending["jump_to"]`.**
- `on_position` (:248-264) with `pos is None` returns early at :252-254, before `_player_track` is set (:261). Otherwise it stores `_player_track = track` and adopts it only when `track != self.track and _burst is None and _verify_at is None and not busy` (:262-264).
- `on_track` (:266-268) only sets `_player_track`. On Sonos, `_player_track` is `SonosPlayer._slot`, which is the **target of the last completed jump** (`_seek_track` sets `_slot` at sonos.py:936 and reports it). It is not the room's reading.

**Trace: ten FFwd presses at 0, 0.5 ... 4.5 s, jump 1.5 s, room lag 3 s (`COALESCE` 0.25).**

| Time | Event |
|---|---|
| 0 | Press 1. Burst start 0, net 1, shown idx 1. |
| 0.25 | Flush. Jump 1 emitted, target 1, runs 0.25-1.75. |
| 0.5, 1.0, 1.5 | Presses 2-4 join one new burst (start 1, net 3, shown idx 4). `busy`, so no flush. |
| 1.75 | `call_done`, `_verify_at` = 4.75. Flush gives jump 2, target 4, runs to 3.25. |
| 2.0, 2.5, 3.0 | Presses 5-7, new burst (start 4). |
| 3.25 | `call_done`, `_verify_at` = 6.25. Jump 3 emitted (target 7). |
| 3.5, 4.0, 4.5 | Presses 8-10, new burst (start 7, net 3). |
| 4.75 | `call_done`, `_verify_at` = 7.75. Jump 4 emitted (target 10). |
| 6.25 | `call_done`, `_verify_at` = 9.25. Verify at 9.25 adopts `_slot` = 10, which equals the shown track. |

- Every `call_done` pushes `_verify_at` out before it can fire (each is 1.5 s after the last, less than 3 s). `on_position` is blocked by `busy` or `_verify_at`.
- **With 1.5 s jumps, this idealised trace shows no jump-back.** I could not reproduce the owner's symptom on paper with those numbers.

**Where the hypothesis does hold.** It holds in mechanism, but the "queued" part is wrong:
- The `_verify_at` timer is anchored to an earlier jump's return. It is not cancelled when a later jump starts, and it is checked without `busy`.
- If a later jump takes longer than about 3 s from the earlier `call_done` (a slow Wi-Fi seek, up to the 5 s `REQUEST_TIMEOUT`, sonos.py:19; or a gap before the next burst flushes), `_verify_at` fires **while the later jump is running**.
- At that point the burst is `None` (it was just flushed) and `_player_track` is the previous jump's target. It differs from the shown (ahead) track, so the screen snaps back to that in-between track (:611-615). The next press then starts a new burst from the wrong `track`.
- The owner's "track 4 midway, ending right" fits an adoption of an earlier jump's target followed by later jumps carrying on. That is consistent with this, though the exact timing on unit 1 is unverified.
- The same hole opens after any gap: a press 2 s after a return starts a burst that flushes at +0.25. The 3 s check from the previous jump then fires while that jump runs.
- On the jack a jump blocks 5 s (GD.py:307), which exceeds `DISAGREE`, so the same bug is easier to hit there.

**Fix needed (ruling 12).**
- The "newest-jump window" must be: `_pending["jump_to"] > 0`, or an open burst, or `now < last_return + 4`. `_step_play` and `on_position` must both honour it.
- Anchor the verify to the newest `call_done` only. Do not adopt at all while a `jump_to` is pending (extra guard at :611).
- Use 4 s to equal `SKIP_TRUST_SECONDS` (sonos.py:36). `states.py` must not import `sonos` (pure); define a constant with a comment instead.
- After the window, reconcile against the **newest target** only.
- "A jump that really failed still shows the player's track once the window ends" falls out of this: `execute` posts `done` for failures too (app.py:397-399).
- `COALESCE = 0.6` makes ten presses 0.5 s apart one burst, so one `jump_to(10)` at about 5.1 s. Presses 1.0 s apart still produce several jumps, so the verify guard is still needed.

**Test warning.**
- The brief's skip test (fake room lag 3 s, jump 1.5 s, presses 0.5 s apart) may **pass on the current code**. It cannot prove the fix.
- Add a variant with a slow jump (about 3.5-4 s), or a press gap after a return, that fails today and passes with the guard.

## 5. Sonos skip trust window, and the existing R9 tests

**Window** (sonos.py):
- `SKIP_TRUST_SECONDS = 4.0` (:34-36). `_sent_slot`/`_sent_at`/`_sent_dir`/`_origin`/`_passed` are initialised at :389-396.
- `_window_open()` (:509-511) is strict: true while `_clock() - _sent_at < 4.0`, so exactly 4.0 s later it reads the room.
- `_open_window(base, target)` (:513-521) runs after a successful `coordinator.seek(track=)` (`_seek_track`, :932-937). Each seek restarts the window and clears `_read` (position None).
- `progress()` (:445-453) returns `(None, None, read_at)` inside the window.
- `_stale` (:532-541) treats a lagging poll read as stale. `_settle` (:772-797) and `_apply` (:811) keep `_slot` unchanged for such reads.
- `_skip_base` (:543-553) does not read the room inside the window.

**Interaction with item 4.**
- `_adapter.progress()` returns `pos None` inside the window, so `on_position` returns at states.py:252-254 and never refreshes `_player_track`.
  - During those 4 s, `_player_track` changes only via the `("track", ...)` observer (`on_track`), which equals the last sent slot.
  - Adoption at `_verify_at` (+3 s, inside the window) therefore uses the last *sent* slot. The room's lagging value never reaches the controller.
- Whatever is adopted is the previous jump's target, not the room's lag. The bug is the missing busy guard.
- After the window (about +4 s), `progress()` and `track_index()` report real values.
  - `_slot` follows the room. The room has caught up by then (lag 3 s < 4 s), so reconcile-after-4-s is safe.
  - A room that processes queued seeks one by one could still show an in-between slot just after the window. Reconciling against the newest target only avoids this.

**Reusable tests** (`test/test_ui_app.py`):
- `LagSpeaker(ts.Speaker)` (:1703-1733): `lag = 3.0`, `pending`, `land()`, `settle(track)`. It reports the old track for 3 s after `seek(track=)`.
- `lagged` fixture (:1736-1745): a 6-track `World` from `test_sonos.py:1140` (own `FakeClock`, `speaker`, `player` with `start_poller=False`, `positions`). Helpers: `seeked_tracks` (:1748), `room_reads` (:1752), `SHOW_TRACKS` (:1700).
- Controller side: `FlowRig` (:307-353) has `press`, `after` (advances the `AppClock`, then `ctl.step()`), `start_show`, `.last.show.n`, `take_commands`; `r9_taps` is at :1590.
- **A new test needs a bridge** between the two worlds: drain `rig.ctl.take_commands()`, run each `jump_to` against `world.player.jump_to(i)` while advancing both clocks by the jump time (1.5 s, and a 3.5 s variant), then call `rig.ctl.call_done("jump_to")` and `rig.ctl.on_position(*world.player.progress(), track=world.player.get_prop("playlist-pos"))` plus `on_track`.
  - Both clocks must be moved together (`AppClock` vs `ts.FakeClock`).
  - Assert the sequence of `rig.last.show.n` is non-decreasing and ends at start+10.
- **Pins that change with `COALESCE` 0.25 to 0.6 and the verify window:**
  - `test_r9__five_ffwd_taps_...` (:1604-1616: 0.19 and 0.02 steps).
  - `test_r9__a_busy_worker_...` (:1619-1629, `after(0.3)`).
  - `test_r9__the_players_track_is_shown_when_it_still_differs_3_s_...` (:1632-1645, `after(2.0)`, `after(1.2)`; the new rule is 4 s).
  - `after(0.3)` at :1651, :1659, :1667, :1622, :1635. Also :402, :568, :2374 (check whether they are skip-related), and the ambient skip test at :2368 (`after(0.3)`).
  - GD jump tests (:1539-1562) and `sonos_jump_to` tests (:1565-1587) are unaffected.
  - The `MenuRun` classic fakes (`test_sonos.py:3123`) are not mine.

## Decision candidates

**D-127 (candidate): the player is swapped in place on `ui-player`.**
- Only `ui-player` reads `_adapter`, so replace it with a new `PlayerAdapter`.
- Cache the `GDPlayer` in `App` (e.g. `self._jack`) and never `close()` it.
- Re-wire observers per player through a helper whose closures check `player is current`.
- Make `SonosPlayer.close()` also drop its observer lists.
- Recommend: yes.

**D-128 (candidate): the switch is a counted `switch` command.**
- Add it to `COUNTED` (states.py:58) so `busy` blocks `on_position` adoption and skip flushing while it runs. The controller captures `(track, pos, play_state)` into the command.
- The completion callback sets the new room name on `Tape`, resets `_player_track`/`_verify_at`/burst, and posts the S16d notice.
- Recommend: yes.

**D-129 (candidate): capture before stop.**
- Both `stop()` calls reset the track to 0. Read track, position and play state first, then stop (try/except, log), then build or reuse the new player.
- Recommend: yes.

**D-130 (candidate): "Couldn't switch" is triggered by `SonosPlayer(...)` or `insert_tape` raising, or a jack build or load failing.**
- `SonosPlayer.play/pause/stop/jump_to/fseek` never raise (via `_command`), so a failed `play` after load cannot be seen.
- Recommend: accept, and say so in REPORT.

**D-131 (candidate): restore position.**
- Sonos: `insert_tape`, `jump_to`, `play`, `fseek(pos, 0)`, then `pause` if it was paused.
- Jack: `insert_tape`, `seek_to(track, pos)`, then `play` if playing.
- Position is best effort. A jack track change blocks 5 s on `ui-player`.
- Recommend: yes, no new `SonosPlayer` API unless the `fseek` approach tests badly.
- Map tracks by identity when the two players' track lists differ.

**D-132 (candidate): discovery.**
- SoCo has no callback or event API. `discover()` returns the whole household at the first answer; only `player_name` reads are slow.
- Add a `find_rooms` variant (or an `on_found` callback) in sonos.py that reports at the first discovery return and as names are read, and ignores results from a superseded search. Do not use `choose_speaker`.
- Recommend: yes.

**D-133 (candidate): the skip rule.**
- Track the window in the controller: no adoption while `_pending["jump_to"]`, an open burst, or `now < last_return + 4`. Adopt only after that, and only against the newest target.
- `COALESCE = 0.6` (states.py:31). Define the 4 s constant in `states.py`, commenting that it equals `sonos.SKIP_TRUST_SECONDS`.
- Recommend: yes.
- **Correct the REPORT cause:** jumps never queue (`_flush_skip` waits on `busy`). The real hole is that the 3 s verify check ignores `busy` and is anchored to an earlier return.
- Say it was not reproduced with 1.5 s jumps on paper.

**D-134 (candidate): tests.**
- Update the R9 pins listed above (not delete them).
- Add a skip test with a slow-jump variant (about 3.5 s), because the brief's parameters may not fail on current code.
- List the updated tests in AMENDMENTS per ruling 11.
- Recommend: yes.

**Items I could not verify.**
- The jump times on unit 1.
- Whether a `playlist-pos` None from `playlist_clear` reaches the app on a swap to the jack (needs a run).
- Whether SoCo's `player_name` can hang (the code already guards for it).
