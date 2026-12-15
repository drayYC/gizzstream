## Brief claims checked

Area: players. All paths under /Users/drayensor/dev/gizzstream, checked at b15ca54.

| Claim | Result |
|---|---|
| `GD.GDPlayer.seek_to(track_no, ...)` at `GD.py:296`, jumps once | holds. `timemachine/GD.py:296`. It changes track at `:304-307` and sleeps 5 s there. |
| `sonos.SonosPlayer` `next`/`prev` at `:826-830`, no jump | holds. `next` is `:826`, `prev` is `:829`. No `jump_to` exists. |
| `_look` at `:546-560`, skips the read only within 1.0 s of our own command | holds. The test is `:552` (`clock() - last_end < 1.0`). |
| `_step` at `:832-849`, `target = (self._slot if slot is None else slot) + delta` | holds, except the function ends at `:850`. The target line is `:845`, so a stale room slot wins. |
| `_fseek` next-track case at `:872-878` | moved by one. It is `:873-879`: the `target >= length` test is `:873`, `following` is `:874`, the seek is `:876`. |
| `_settle` at `:698-717` | holds. |
| `_apply` at `:719-756`, `:731-733` lets a kept poll move `_slot` back | holds, except `_apply` ends at `:754`. `:731` is the condition, `:732` the `_slot` write, `:733` the report. |
| Fake speaker at `test/test_sonos.py:173` | differs. `:173` is `FakeSpeaker`, a name-only stub for `find_rooms`. The speaker that has `seek` is `class Speaker` at `test/test_sonos.py:981`. |
| `seek` at `test_sonos.py:1103` changes the reported track at once | holds. `:1110` sets `self.track = track`, so the next `get_current_track_info` (`:1115`) returns it. |
| `start_player`/`follow_player` at `livemusic.py:1181-1208` | holds. `start_player` is `:1181-1190`, `follow_player` `:1193-1203`, the calls are `:1206-1207`. |
| `playlist-pos` observer at `livemusic.py:1211` | holds. The decorator is `:1210`, the `def` is `:1211`. |

I read `docs/CONTEXT.md` and `docs/ARCHITECTURE.md` in full, and the headers of `agents/IMPLEMENTATION.md` and `agents/MEMORY.md`. One line in ARCHITECTURE bears on this work: "`GDPlayer`... `SonosPlayer`... share **no base class**: a method the app calls must exist on both." Both players need `jump_to`, and the app must use only calls that both have.

## 1. GDPlayer API the app needs

`GDPlayer` subclasses python-mpv's `MPV` (`GD.py:121`).

| Call | Where | Blocks? |
|---|---|---|
| `insert_tape(tape)` | `:159`, `create_playlist` `:171-182` | Network via `extract_urls`. It ends paused at index 0. |
| `play(wait=True)` | `:216` | `retry_until_true(reset_audio_device)`, then `wait_until_playing()`. |
| `pause()` | `:224` | Sets a property only. Instant. |
| `stop()` | `:231` | Sets `playlist_pos = 0` and pauses. Instant. |
| `next(blocking=False)` | `:235` | Reads `playlist-pos` (`get_prop` retries up to 20 times), then sends `playlist-next`. A no-op on the last track. |
| `prev()` | `:243` | The same, and a no-op at 0. |
| `seek_to(track_no, destination=0.0, threshold=1)` | `:296` | At least 5 s when the track changes (`time.sleep(5)`, `:307`), then `play()` if not paused. |
| `fseek(jumpsize, sleeptime=2)` | `:325` | Always sleeps `sleeptime` in `finally`. |
| `get_prop(name)` | `:354` | Instant, with up to 20 retries on error. |

- **Blocking in `play()`.** `wait_until_playing` is python-mpv's wait on `core-idle` going false, with `timeout=None` (Context7, jaseg/python-mpv). `play()` can therefore wait without limit if audio never starts. The code comment at `GD.py:222` says "blocking occasionally here". The player worker thread (ruling 6) must treat `play`, `insert_tape` and `seek_to` as unbounded.
- **State and events.**
  - The track index is `get_prop("playlist-pos")`, and `None` means ended. Elapsed and duration are `get_prop("time-pos")` and `get_prop("duration")`; `fseek` and `seek_to` already read them. `status()` at `:357` also uses `raw.time_pos`.
  - Pause is `get_prop("pause")`, read at `:301`.
  - Only the `playlist-pos` observer and a `file-loaded` callback are used today (`livemusic.py:1210`, `:1223`). Python-mpv's `property_observer(name)` takes any mpv property name (Context7 docs), so the app can observe `pause`, `time-pos`, `core-idle` or `paused-for-cache`. Nothing in the repo does that yet.
  - Observers run on mpv's event thread, so they must only enqueue to the app thread.
- **`seek_to` quirks that `jump_to` inherits.**
  - It swallows every exception and only logs a warning (`:320-321`), so it cannot report failure.
  - The bounds test `track_no > len(self.playlist)` (`:299`) lets `track_no == len` through. mpv then rejects the property write and the error is swallowed.
  - The 5 s sleep is a fixed wait and not a wait for `file-loaded`.
  - The final check `abs(time_pos - destination)` raises `TypeError` if `time_pos` is `None`, which is also swallowed.
- **Shape of `jump_to(index)` on `GDPlayer` (brief: "via `seek_to`").** Clamp `index` to `0 <= index < len(self.playlist)`. Return if it equals `get_prop("playlist-pos")`. Otherwise call `self.seek_to(index, 0.0)`. `seek_to` keeps a pause (`:301`, `:315`) and ends in `play()` if not paused. The call blocks at least 5 s, which is why the app calls it from the worker thread. A cheaper alternative is `self._set_property("playlist-pos", index)` with no sleep. That is not what the brief says, so I did not choose it.
- **Test double.** `test/conftest.py:190` `FakeMPV` understands only `loadfile`. Any other command raises `NotImplementedError`, so `jump_to` tests need `seek_to` replaced or the fake extended. Nothing in `test/` calls `seek_to` directly.

## 2. SonosPlayer parity, poller, lock, `jump_to`

**API parity.** Both players have these:
- `play`, `pause`, `stop`, `next`, `prev`, `fseek`, `insert_tape`, `tape`, `playlist`
- `get_prop`, `_get_property`, `_set_property`, `set_audio_device`, `wait_for_property`
- `property_observer`, `event_callback`, `close`

Differences:
- `SonosPlayer.get_prop` (`:421-429`) answers only `volume`, `playlist-pos` and `audio-device`. **`time-pos`, `duration` and `pause` return `None`.** The screen loop must never touch the network (`:344-346`), so elapsed and duration are not available from a Sonos player today. The room's position and duration are read inside `_fseek` (`:868-871`) and in polls (`_read_room`, `:681-688`), but the poll throws `info` away after `_judge`. If the app needs a progress bar on Sonos, `SonosPlayer` has to store `position` and `duration` from the poll. That is new player behaviour and not in the brief.
- `SonosPlayer.event_callback` is a no-op (`:451`).
- Only `SonosPlayer` has `play_state_observer` (`:457`).
- The Sonos `playlist` holds only playable tracks, and `tape.tracks()` returns a `_TapeView` over exactly those, so slot and title index stay aligned. `show_urls` (`:248`) can drop tracks.

**Play state events.**
- A poll's kept result emits `("play", True/False)` in `_apply` (`:734-753`), after two agreeing polls. At the default 1.0 s poll interval (`:354`), a pause from the Sonos app is therefore seen about 2 s after it happens.
- `_publish` (`:502`) calls the observers with no lock held and in order. `_deliver` (`:510`) lets one thread deliver at a time.
- `follow_play_state(cfg, playing, busy, now)` (`sonos.py:900-917`) is a pure function. It writes `cfg.PLAY_STATE` and `cfg.PAUSED_AT` and returns True if changed. `busy` is `not free_event.is_set()` in `livemusic.py:1201`. The new app must pass its own busy flag, such as a button held or a command in flight, or reimplement the function with `config` replaced by its own state.
- `follow_player` is in `livemusic.py:1193`, which cannot be imported. `adapters.py` has to copy those few lines.

**Poller and lock.**
- `_ensure_poller` (`:646`) starts `sonos-poller` as a daemon thread on the first successful `insert_tape`. `_poll_loop` (`:657`) waits on `_closed.wait(poll_interval)`.
- `poll_once` (`:662`) never raises and holds no lock while it waits for the network.
- `_lock` (`:368`) is an `RLock`. Every command runs under it through `_command` (`:533`), so commands from several threads are serialised. Under the brief's single worker thread there is no queueing issue.
- `_book` (`:371`) is a short mutex guarding `_running`, `_started`, `_last_end`, `_memory` and the outbox. `_settle` and `_apply` run under it.

**`SonosPlayer.jump_to(index)` with one `seek(track=)`.** It fits as a sibling of `_step`:
```
def jump_to(self, index): self._command("jump", lambda events: self._jump(index, events))
def _jump(self, index, events):
    show = self._show
    if show is None or self._ended or not 0 <= index < len(show.urls): return
    if self._armed: self._slot = index; self._report(events); return   # same as _step's armed case, :836-840
    found = self._verified()
    if not found: return
    ... coordinator.seek(track=index); self._slot = index; (open trust window); self._report(events)
```
- Inside a trust window it also skips the `_verified` read, as `_step` will.
- Armed behaviour should copy `_step`'s armed case (`:836-840`): move the slot with no network call.
- `jump_to` must also exist on the box player under the same name, as the "no base class" rule requires.

## 3. The Sonos skip path, and why ten quick `next()` calls lose track

**Today's path.** `next()` runs `_command("next", _step(1))` under `_lock`.
1. `_step` (`:832`) returns early if there is no show or the show ended. If armed, it moves `_slot` with no network call.
2. It calls `_verified` (`:791`), which calls `_look(coordinator, show)` (`:546`). `recent = clock() - _commands_seen()[2] < 1.0`, where the third value is `_last_end`, set in `_finish` (`:475`) when the previous command ended. With `recent` true and no info needed, `_look` returns `(False, None, None)`. So `slot` is None and `_step` uses `self._slot`. This works for presses that start within 1 s of the last command ending.
3. If `recent` is false, `_look` calls `coordinator.get_current_track_info()` (`:555`) and `_judge` (`:562-576`) turns it into `(taken, slot)`.
   - `slot` comes from `playlist_position - 1` if the queued name matches, else from the name's index.
   - A uri that is not in the show means `taken=True`.
   - So `_step` computes `target = reported_slot + delta` (`:845`).
4. It sends `coordinator.seek(track=target)` (`:848`), sets `self._slot = target` and reports.

**Why ten presses do not move ten tracks.** The speaker lags after a seek, which the brief measures at about 3 s. There are two ways stale data gets in. I traced the code but have not run it on a box.
- **Read inside `_step`.** The room read is skipped only when the press starts within 1.0 s of the last command ending. A press with a gap over 1 s (a person pressing about once a second, or a slow command) reads the room. The room still reports the pre-seek track, so `target = stale + delta` re-sends the same track or an earlier one. `self._slot` was right, and the stale read replaces it.
- **Poller write-back.** `poll_once` can run in the gap between presses. `_settle` drops a poll only if a command is running, or started or ended since the poll began (`:708`), or `begun - last_end < 1.0`. A poll that starts 1 s or more after the last command ended reads the lagging room, and `_apply` `:731-733` sets `_slot` back to the stale slot and reports it. The next `_step` then starts from the regressed `_slot`. The poller runs every 1.0 s, so a burst longer than about 2 s is very likely to be hit.
- **`_fseek` next-track case** (`:873-879`) has the same flaw: `following = (self._slot if slot is None else slot) + 1`. `_look(need_info=True)` always reads info (`:555`). It returns `slot=None` only when `recent`, otherwise the stale slot.

**Where the 4.0 s trust window hooks in (ruling 8).**
- **State.** Two new fields in `__init__`, near `_slot` (`:379-384`): `_sent_slot` and `_sent_at`, with `None` meaning no window. Add `SKIP_TRUST_SECONDS = 4.0` beside the constants at `:19-33`.
- **Clock.** An injected clock is already there: `clock=time.monotonic` (`:352`, `self._clock` at `:359`). It is used in `_finish` (`:475`), `_look` (`:552`) and `poll_once` (`:671`). Tests pass `FakeClock` (`World`, `test_sonos.py:1148-1150`). No new injection is needed.
- **Open or restart the window** right after each successful track seek: in `_step` after `coordinator.seek(track=target)` (`:848`), in `_fseek`'s next-track branch after `:876`, and in the new `jump_to`. Set `_sent_slot = target` and `_sent_at = self._clock()`. A new seek restarts it. A failed seek raises before the assignment, so no window opens.
- **`_step` while the window is open.** Skip the `_verified` read and use `self._slot` as the base. Keep the armed branch and the range check as they are. `_fseek` already needs the `info` read for the position, so only its slot choice changes. Use `self._slot` in the window, instead of the `slot` that `_look` returns.
- **Close the window early when a read reports the sent slot.** There are two read paths. In `_look`'s non-recent branch, compare the `_judge` slot with `_sent_slot`. In `_settle`/`_apply`, where a kept poll's `slot` comes from `_judge` (`:706`), compare `slot == _sent_slot` while under `_book` and clear the window.
- **Stale polls.** `_apply` line `:731` gets a guard: while the window is open and `slot != _sent_slot`, do not run `self._slot = slot`.
- **A guard needed at `:737-739`.** The `kind == "play" and twice and not live` branch also writes `self._slot = slot`. That is the armed or ended case, where no seek window exists. I'd clear the window whenever the player becomes armed or ended, so this path is unaffected.
- **Takeover detection today.**
  - `_judge` returns `taken=True` when the reported uri's name is not in `show.names` (`:568-569`), for example another source playing.
  - A poll that reads a takeover only clears `_memory` and returns, for any non-stop state (`:724-726`). It does not set a flag.
  - The player learns of a takeover only when a command itself reads the room: `_verified` returns None, so `pause`, `next`, `prev` and `fseek` do nothing. `play` reloads (`:771-775`).
  - With `_step` no longer reading during the window, a takeover would go unseen for up to 4 s. The brief says "a takeover inside the window is seen", so it needs a hook. The smallest one is in `_settle`: when `taken` is true, clear the window under `_book` (before `_apply`). The next `_step` then reads the room and sees the takeover as today. The hook has to run for a stopped state as well as for non-stop states, because `_apply`'s early return only covers `kind != "stop"`.
  - A poll that begins within 1 s of a command's end is dropped (`:708`), so a takeover can only be seen after that.
- **Clear the window** in the paths that change what the slot means: `_arm` (`:604`, which `insert_tape` and `_stop` use), `_reload_and_start` (`:595`), a reload in `_play`, and the ended branch in `_apply` (`:749`).
- **Thread note.** Commands write the new fields under `_lock`. `_settle` reads and clears them under `_book`, and `_apply` runs only when no command is running or started since the poll began. That is the same discipline the code already relies on for `_slot`, so no new lock is needed.

## 4. The fake speaker and the tests

**Fake structure.**
- `Speaker` (`test_sonos.py:981`): every `_request` adds `latency * cost` to `clock.now` (`:1029`). `track`, `position`, `state` and `queue` are plain attributes.
- `FakeClock` (`:966`): `now` moves only when the speaker answers or `sleep` is called. The tests also move it by hand.
- `World` (`:1140`): builds `SonosPlayer(... clock=self.clock, sleep=self.clock.sleep, start_poller=False)`. `World.press(command)` first advances the clock by `GROUP_CACHE_SECONDS` (`:954`, 5.0 s), so each press is outside any 4 s window.
- `poll(world, state, track)` (`:1195`): advances 2 s, optionally sets `speaker.state` and `speaker.track`, then calls `poll_once()` directly. No test thread is involved.

**How to make it lag 3 s after a seek.** Add an opt-in `seek_lag = 0.0` attribute and keep the true track apart from the reported one.
- In `seek(track=...)`, record `self._pending = (track, self.clock.now + self.seek_lag)` and do not change `self.track`.
- In `get_current_track_info` (`:1115`) and `get_current_transport_info`, first apply the pending track if `clock.now >= due`.
- Default 0 gives today's immediate behaviour. Many tests assign `speaker.track = n` directly and treat it as truth (for example `poll(..., track=2)` at `:1202`), so the lag must be opt-in and must not touch direct assignment.
- The trust-window tests then step `clock.now += 0.5` between `next()` calls and assert on `speaker.calls`, which records every request including `get_current_track_info`. A `speaker.sent()` helper (`:1021`) already strips reads.
- Use `World.player` with `start_poller=False`, so the "no `get_current_track_info` in the window" assertion cannot be hit by the poller thread. Real poller tests use `start_poller=True` (`:2729`).

**Existing tests a trust window could break.**
- **`test_poll__just_after_a_command_is_thrown_away` (`test_sonos.py:2501-2510`) conflicts with ruling 8 as written.** It does `press(next)` (a track seek, so the window opens, sent slot 1), sets `speaker.track = 2`, polls at +0.9 s (dropped), then polls at +1.9 s and asserts `positions == [2]` and that `_slot` moved. That poll reads slot 2, which is not the sent slot 1, and is inside 4.0 s. Ruling 8 says a kept poll reporting another slot of this show does not change `_slot`. The ruling's own validation also says "every existing Sonos test passes unchanged". Both cannot hold.
  - Options: change the test and say so in `AMENDMENTS.md`; or narrow the rule to the stale side (ignore a read that is behind the sent slot on a forward skip, or ahead of it on a backward one). A read that is not stale, like this one, is then accepted. I cannot decide this and the orchestrator should settle it before the build starts. The narrowing keeps the lag tests working, because stale reads are always on the old side of the sent slot.
- **`test_request_budget__...` (`:1783-1785`).** `press(p.next) == 3` and `press(p.prev) == 3`. Each press adds 5 s first, so the window from the previous seek has ended (5 > 4). The margin is thin: 5.0 s against 4.0 s. They pass if `_sent_at` is compared with `<`.
- **Tests with `next` then another seek-type call, each through `press`:** `:1436-1437`, `:1517-1518`, `:1593-1594`. The 5 s gap protects them. A call to `player.next()` directly with no `press` is the risk. The ones I checked are safe because nothing seeks within 4 s afterward: `:1329`, `:1559`, `:2096`, `:2599`, and `:2599` runs after a poll set the slot, with a `+= 5` first.
- **Takeover tests (`:1865-2012`)** use `press` and a takeover set before the call, with no earlier seek in the window. They are not affected.
- **`test_takeover__slot_follows_the_reported_queue_number` and `..._by_name` (`:2003-2012`).** These check the read path `_step` uses outside a window. They pass because nothing opened a window.
- **`test_load__failed_send_keeps_the_old_show_armed_at_0` (`:1328`)** does `next()` then `insert_tape`. If `insert_tape` clears the window it is unaffected either way.

## 5. Other app-facing player behaviour

- **Stall and `OFFLINE`.** Nothing in `GD.py`, `sonos.py` or `livemusic.py` detects a stall. The `stall` grep over `livemusic.py` found nothing. The app has to build it. For the jack, that means observing mpv properties such as `time-pos` (no change for over 3 s while playing) or `paused-for-cache`. Python-mpv can observe any property name (Context7), but I did not verify that `paused-for-cache` is exposed by the mpv build on the box. For Sonos, `get_prop("time-pos")` is `None` and the poll discards position, so a stall rule on Sonos needs the player to store the polled position first (see item 2).
- **"Couldn't play".** In classic, `select_tape` (`livemusic.py:245-277`) catches `sonos.NothingToPlay` and shows "No Audio" for 2 s (`:270-273`). Any other exception is logged and dropped (`:274-276`). `SonosPlayer.insert_tape` raises `RuntimeError` for a load failure (`sonos.py:641`) and `NothingToPlay` for Plex or no playable files (`:255-264`, `:616`). On the jack, `insert_tape` raises nothing for an empty show, but `create_playlist` sets `tape._remove_from_archive = True` and then does `urls[0]` on an empty list (`GD.py:174-176`), which raises `IndexError`. `play()` on the jack never reports a failure either. The "20 s with no audio" timeout in the brief (ruling 5, S05) has to be watched by the app.
- **Room not found.** `sonos.choose_player(name, make_jack, discover=..., **player_args)` (`sonos.py:883-897`) returns `(player, missing)`. `missing` is the room name, else None. It searches for up to `PLAYER_SEARCH_SECONDS` = 10 s (`:21`) on the calling thread, so the app calls it from a worker. `start_player` (`livemusic.py:1181-1190`) wraps it, calls `show_searching()` (classic screen, not usable), and sets pulse audio on the jack. `missing_speaker` is shown for 4 s at `:1288-1291`. That is the S17 hook. `sonos.saved_speaker(optd)` (`sonos.py:109`) reads the room name.
- **Track titles.**
  - Classic reads them in `controls.state.get_current` (`controls.py:1104-1137`): `tape.tracks()[TRACK_NUM].title`, plus `NEXT_TRACK_TITLE`. `tape.tracks()` may use the network on first call (ARCHITECTURE "Archives and tapes"), so it is not safe on the app thread.
  - `TRACK_NUM` there is `player._get_property("playlist-pos")`, and `None` raises inside the `try` and is swallowed.
  - Titles for the `ShowView.track` field should come from `player.tape.tracks()` on the worker, cached once per show.
- **SBD and FLAC.** `tape.stream_only()` is the soundboard test (`Archivary.py:1879`, `:1078`, `:1258`, `:1619`; classic uses it at `livemusic.py:338`, `:352`). The format is not exposed as a player attribute.
  - On Sonos, `show_urls` decides lossless versus lossy locally (`sonos.py:265-273`) and discards it. Only `chosen` reaches `_Show.urls`.
  - On the jack, `GDPlayer.extract_urls` follows `PLAY_LOSSLESS` (`Archivary.py:2178`), but `GD.extract_urls` is not recorded either.
  - The FLAC chip needs either the playlist URL extension or a new field from the player (`.flac` suffix on `playlist[n]`). The Sonos show carries the encoded URL strings in `playlist` (`:412-414`), so an extension test works there. I did not check what `GDPlayer.playlist` returns for each item. In python-mpv it is a list of dicts with `filename`, so the code would be different on the two players.
- **How `livemusic` consumes events.**
  - `on_track_event` (`:1211-1220`) sets `config.PLAY_STATE = ENDED` and calls `select_button` when the position becomes `None`. Otherwise it sets `track_event`.
  - The new app replaces that with a queue item for the app thread.
  - `follow_player` uses `play_state_observer` (`:1198`); on the jack there is no such observer, so pause state is whatever the app last asked for. A pause done another way on the jack (for example a remote) would not be seen.
- **Classic button behaviour that the app replaces.**
  - The classic ffwd handler stops at the last track with `player.stop()` and `PLAY_STATE = ENDED` (`livemusic.py:513-518`).
  - Rewind at track 0 does `stop()` then `play()` (`:492-494`).
  - FFwd/Rew long-press loops call `fseek(±)` with a 2 s step (`:499-525`).
  - R9's `jump_to` coalescing must keep the last-track and first-track cases, which are not part of the brief's table.

## Risks and open questions

1. **Ruling 8 versus "every existing Sonos test passes unchanged".** `test_poll__just_after_a_command_is_thrown_away` (`test_sonos.py:2501-2510`) fails with a rule that ignores any other slot. Decide: amend that test, or define "stale" as behind the sent slot. This needs an answer before the engineer starts.
2. **Takeover inside the window needs an explicit hook.** Today a takeover is only noticed by the next command's own read, and `_apply` ignores `taken` for non-stop polls. Without clearing the window in `_settle` when `taken`, a takeover inside 4 s goes unseen. I traced this in code and have not run it.
3. **Sonos has no elapsed time or duration for the app.** `get_prop("time-pos")`, `"duration"` and `"pause"` return None, and polls discard `info`. S06e (seek display), a progress fraction and the stall rule all need the player to store a polled position and duration, or a shorter read path. This is a design choice outside "GD.py only for jump_to" and "sonos.py for the skip window". It touches the released `sonos.py` and needs a ruling.
4. **`GD.play()` and `seek_to` block without a time limit or for at least 5 s.** The worker thread for the jack must be allowed to block, and the "20 s with no audio" timeout has to run on the app thread against a clock, not inside a player call.
5. **`seek_to` swallows errors and has an off-by-one (`:299`).** `jump_to` cannot report failure, so R9's "if the player disagrees after 3 s shows the truth" is the only recovery.
6. **Thin timing margin in the existing request-budget tests.** 5.0 s (`GROUP_CACHE_SECONDS`) against a 4.0 s window; do not compare with `<=`.
7. **Not verified.** I did not run any test or any code. `paused-for-cache` and `core-idle` as observable properties on the Pi's mpv build, and what `GDPlayer.playlist` items look like, are from python-mpv documentation or inference only. The `0 s`/1 s timing of a real Sonos lag is the brief's own measurement ("about 3 s"), not mine.
8. **The fake speaker needs the lag as opt-in.** Some tests assign `speaker.track` directly as truth (`poll()` at `:1195-1203`); default `seek_lag = 0.0` keeps them as they are.

Files read: `/Users/drayensor/dev/gizzstream/plans/ui-app/BRIEF.md`, `docs/CONTEXT.md`, `docs/ARCHITECTURE.md`, `timemachine/GD.py`, `timemachine/sonos.py`, `timemachine/livemusic.py`, `timemachine/controls.py`, `timemachine/Archivary.py`, `test/test_sonos.py`, `test/conftest.py`.
