# Discovery (area a): player, call sites, threads, button flows, tape/track data

Read-only. Nothing was run. mpv and python-mpv behaviour is inferred from the code and its comments unless marked "unverified".

## Brief claims checked (my area)

| Claim | Result |
|---|---|
| `GD.py:90` `GDPlayer(MPV)` is the only player | holds. `timemachine/m78rpm.py:938` also does `player = GD.GDPlayer()` (see Open items, item 1). |
| `livemusic.py:1128` creates it at module level | holds. It sits after `Archivary(...)` is built at 1121-1127. |
| `@player.property_observer("playlist-pos")` at 1134, `None` means the tape ended | holds (1134-1144; `None` sets `config.PLAY_STATE = ENDED` at 1137-1138). |
| `@player.event_callback("file-loaded")` at 1147 | holds. The handler only logs (1147-1149). |
| Player surface used by `livemusic.py` and `controls.py` | holds, with additions (see section 2). |
| `extract_urls` at `GD.py:137` uses nothing from `self` | holds (137-153). It only calls `tape.get_metadata()` and reads `tape._playable_formats` and `tape.tracks()[i].files`. |
| `_playable_formats` is `["Ogg Vorbis","VBR MP3","MP3"]` unless `PLAY_LOSSLESS` (`Archivary.py:502-505`) | holds. It is set in `BaseTape.__init__`, so every tape type has it. `GDTrack` repeats the same switch at 2178-2181. |
| `GDPlayer.__init__` runs `sudo service pulseaudio stop` via `set_audio_device` (`GD.py:115-127`) | holds. `__init__` calls `set_audio_device()` at 103. With no arg, the `else` branch (123-126) calls `stop_pulse_audio()`, which runs the command (168-171). |
| `livemusic.py:398-400` raises volume to at least 100 on a random-show long press | holds. |
| `livemusic.py:171` and `:258` restore a saved volume | holds. 171 is in `load_saved_state`. 258 is in `select_tape`, right after `insert_tape`. |
| `livemusic.py:826-833` hour-paused workaround | holds, with a wider trigger than "paused" (see section 4). |
| Rewind/FFwd press = prev/next, hold = `fseek(-15)`/`fseek(30)` loop at 455-500 | holds, with quirks (section 4). |
| (Ruling 5) "`PLAY_LOSSLESS` does not affect Sonos" | **differs in effect.** See Finding A below. The flag decides which files exist on a track at all. |

## Finding A: ruling 5 cannot find `Flac` files under the default settings

- `config.default_options()` sets `PLAY_LOSSLESS = False` (`config.py:74`).
- `GDTape.get_metadata` only builds tracks from files whose format is in `_playable_formats` (`Archivary.py:1992`). Stream-only tapes use `_lossy_formats` instead. With the default, `Flac` and `Shorten` files never become `track.files` entries.
- `GDTrack.add_file` sorts files by `self._playable_formats.index(format)` (`Archivary.py:2208`). A `Flac` file would raise `ValueError` there if it were ever let through.
- So "every track has a `Flac` file" is false for every tape unless `config.optd["PLAY_LOSSLESS"]` is true when the archive and tapes are built. The brief says `PLAY_LOSSLESS` does not affect Sonos, and the build may not touch `Archivary.py`. A design decision is needed.
- Where the decision could go: the tapes are built at `livemusic.py:1121`, and the player is created at 1128. A startup Sonos lookup that sets `config.optd["PLAY_LOSSLESS"]=True` would have to run before 1121. If the room is then not found, the mpv fallback would see `Flac` and `Shorten` in `_playable_formats`, and `GDPlayer.extract_urls` would pick them. That changes mpv behaviour, which ruling 1 forbids.
- Cached metadata JSON (`meta_path`) holds all files, but tracks are rebuilt through the same filter each run, so the cache does not help.
- Stream-only tapes (`"stream_only" in self.collection`, `Archivary.py:1879-1880`) never get `Flac`. This matches the brief's expected MP3 fallback.
- Other tape types: `PhishinTrack` and `LocalTrack` are MP3-only (`Archivary.py:1158`, 1488). `PlexTrack` can report `Flac` (1671), but Plex is not an archive.org source.

## 1. `GDPlayer` method by method (`timemachine/GD.py`)

State kept: `self.tape` (None at start, 100), `self.download_when_possible` (unused), `self.default_audio_device`. The playlist lives in mpv. Every function below returns None unless noted.

- `__init__(tape=None)` (93-106). It calls `MPV()`, sets `audio-buffer`=10.0 and `cache`="yes", then runs `set_audio_device()`. That runs `sudo service pulseaudio stop` through `os.system`. It inserts the tape if one was given.
- `set_audio_device(audio_device=None)` (115-126). `"pulse"` counts only if `/etc/systemd/system/pulseaudio.service` exists. Otherwise it uses "auto". It sets the `audio-device` property, then restarts or stops pulseaudio through `os.system`. `livemusic.py:1129-1131` calls it with "pulse" when `PULSEAUDIO_ENABLE`. That option defaults to True when `os_version > 10` (`config.py:76-78`). A Sonos player must offer it as a no-op, and must not run `sudo service`.
- `insert_tape(tape)` (128-130). It sets `self.tape` and calls `create_playlist`. It blocks on network, because `extract_urls` calls `tape.get_metadata()`, which does `requests.get` if the metadata is not cached.
- `create_playlist()` (155-166). It runs `playlist_clear`, then `loadfile urls[0]` (replace mode, which starts loading at once). It appends the rest, sets `playlist_pos = 0` and calls `pause()`. A new tape is therefore always loaded paused at track 0, and callers then call `play()`. With zero URLs, it sets `tape._remove_from_archive = True` and then `urls[0]` raises `IndexError`. `select_tape` catches that at `livemusic.py:266-268`. A `None` URL (a track with no playable file) is passed straight to `loadfile`, and the playlist length still counts it.
- `eject_tape()` (132-135) stops, clears `tape`, and clears the playlist. Nothing outside `GD.py` calls it.
- `extract_urls(tape)` (137-153). It returns a list with one entry per `tape.tracks()` item, and an entry can be `None`. Breaks and `file://` tracks are included (section 5).
- `play(wait=True)` (200-206). It calls `retry_until_true(reset_audio_device)`, up to 7 attempts with 1-2 s random waits. It sets `pause=False`. With `wait`, it calls `wait_until_playing()`, which blocks until mpv's `core-idle` is false. There is **no timeout** (the code comment at 206 says "blocking occasionally here"). `reset_audio_device` reads `audio-device` and `current-ao` (179-198). It only acts when `audio-device == "null"`.
- `pause(wait=True)` (208-213). It sets `pause=True`, and the wait is a no-op. It is instant.
- `stop()` (215-217). It sets `playlist_pos = 0`, then `pause()`. It does not unload anything. The queue stays, positioned at track 0 and paused.
- `next(blocking=False)` (219-225). It reads `playlist-pos` through `get_prop`. It returns without acting if the position is None or at the last track. Otherwise it sends `playlist-next`. With `blocking`, it waits for the `file-loaded` event. Nothing outside `GD.py` passes `blocking`.
- `prev()` (227-231). It does nothing if the position is None or 0. Otherwise it sends `playlist-prev`. mpv's `playlist-prev` always goes to the previous entry. It does not restart the current track.
- `time_remaining`, `seek_in_tape_to`, `status`, `close`: no callers outside `GD.py`, `testplayer.py` and `m78rpm.py`.
- `seek_to(track_no, destination=0.0, threshold=1)` (280-307).
  - It runs entirely inside a try/except that only logs.
  - If the track differs, it sets `playlist-pos` and does `time.sleep(5)`.
  - It seeks absolute, calls `play()` if it was not paused, and then raises if the time is not within 1 s (the exception is caught and logged).
  - A negative destination is turned into `duration + destination`.
- `fseek(jumpsize=30, sleeptime=2)` (309-336).
  - It reads `playlist-pos`, `time-pos` (None becomes 0) and `duration`.
  - It computes `destination = time_pos + jumpsize`.
  - It always ends with `time.sleep(sleeptime)` in a `finally`, so each call takes at least 2 s. That sleep is what paces the hold loops.
  - **Existing quirk:** the `if destination < 0` block is not an `elif` chain. After `seek_to(current_track-1, ...)`, the next `if destination > duration ... else: seek_to(current_track, destination)` also runs, because `destination` is still negative. A rewind past the start of a track therefore seeks into the previous track and then jumps back to the original track, near its end.
  - At the other end, `seek_to(current_track+1, destination-duration)` sleeps 5 s on the track change.
  - Ruling 8 ("clamped to the track") is therefore different from, and sane compared with, what mpv really does at track edges.
  - mpv's intent was to cross to the previous or next track.
- `get_prop(name)` (338-339) is `retry_call.retry_with(stop_after_attempt(20))(self._get_property, name)`: up to 20 immediate retries. `_get_property` and `_set_property` come from python-mpv.
- `__repr__` (111-113) is `str(self.playlist)`.

## 2. Every player use in `livemusic.py` and `controls.py`

`state.player` is the module-level `player` (`livemusic.py:1176`, `controls.state(date_reader, player)`).

`controls.py` (`state.get_current`, 1113-1146). It runs on **every event-loop iteration**, about every 10 ms: `livemusic.py:774` calls `retry_call(get_current, state)` each pass of `event_loop`. Button handlers and other places also call it.
- `1130` `self.player.get_prop("volume")`. A non-mpv player must return a number, and it must be cheap and cached (no network per call). This runs at about 100 Hz.
- `1131` `self.player._get_property("playlist-pos")`. It must return an int index into `tape.tracks()`, or None.
- `1132-1133` `isinstance(self.player.tape, type(None))`. `tape` must be a real attribute, and None before any tape is inserted. Then it reads `tape.identifier`.
- `1134` `tape.venue()`.
- `1135` `TRACK_NUM < len(self.player.playlist)`. `playlist` must support `len()` and equal the count of `tape.tracks()` for the title lookup at 1136 to line up.
- `1136` `tape.tracks()[TRACK_NUM].title`, and `1137-1139` the next title: `tape.tracks()[TRACK_NUM+1].title`.
- Everything is in `try/except Exception: pass` (1142). If the position is None, the comparison raises `TypeError`. `TRACK_TITLE` stays "" while `TRACK_NUM` stays None. A negative index would silently pick the wrong title, so Sonos must not return -1 or any negative number.

`livemusic.py`:
- `171` `_set_property("volume", saved)` in `load_saved_state`, called from `main()` (1224). It sets the player volume from the saved JSON. Sonos ignores it.
- `257` `insert_tape(tape)` in `select_tape` (blocking).
- `258` `_set_property("volume", current["VOLUME"])`.
- `262` `play()` (default `wait=True`, blocking). `select_tape` returns early if the tape id equals `current["TAPE_ID"]` (242-245).
- `361-362` `pause()`.
- `371` `play()` for PAUSED or STOPPED. `376-380` for READY or ENDED it does `tape = state.player.tape`, then `insert_tape(tape)`, then `play()`. The tape is re-queued from scratch each time.
- `398` `get_prop("volume")`, `399` `_set_property("volume", max(vol,100))`, `400` `get_prop("volume")`. The value is stored in `current["VOLUME"]`. The result is saved to `etree_state.json` (see Open items, item 3).
- `403` `stop()` (only if PLAYING or PAUSED), `404` `insert_tape`, `406` `play()`.
- `424` `stop()` in the stop button.
- `461-464` rewind: `stop()`, `play()`, `len(state.player.playlist)`, `prev()`.
- `471` `fseek(-15)`.
- `481-484` ffwd: `len(playlist) - 1`, `next()`, or `stop()`.
- `493` `fseek(30)`.
- `601` `state.player.tape` (in `refresh_venue`, which handles None).
- `826` `get_prop("audio-device")`, `832` `_set_property("audio-device","null")`, `833` `wait_for_property("audio-device", ...)`.
- `843` `state.player.tape.date`, inside a bare try/except.
- `1009` `pause()` and `1066` `play(wait=False)` in `run_month_menu`. It pauses on entry if PLAYING, and resumes on exit if the menu itself paused it.
- `1026` `stop()` just before `restart_with_collections` (the `os.execv` restart). Under Sonos this only pauses the room at track 1. The queue stays. The Speaker menu choice would presumably do the same.
- `1128-1131` construct, plus `set_audio_device("pulse")` if `PULSEAUDIO_ENABLE`.
- `1134` `property_observer` and `1147` `event_callback`. These are decorators used at import time. A replacement must have both, and must return the decorated function. Otherwise the names `on_track_event` and `my_handler` become None. That behaviour is unverified for python-mpv, which I did not read.

No direct mpv calls other than the ones above: no `command`, no `raw`, no `playlist_pos`, and no `isinstance(..., MPV)` or `GD.` references apart from the constructor. `controls.py` has no decorators on the player. The brief's list is complete for `livemusic.py` and `controls.py`.
- Not in the brief's list: the `tape` attribute is also reassigned implicitly by `insert_tape`.
- `play(wait=False)` exists (1066).
- `set_audio_device` is only reachable when `PULSEAUDIO_ENABLE`.
- `wait_for_property` is called only at 833.

`m78rpm.py` is a near-copy of `livemusic.py`. It creates its own `GDPlayer` (938) and also uses `_set_property("volume")` (452, 477, a volume-by-button feature), `get_prop("audio-device")` (862), and the same observer. `main.py:79-84` picks `livemusic` or `m78rpm` by `config.optd["MODULE"]`. The brief only covers `livemusic.py`, so 78 RPM mode stays on mpv.

## 3. Threads and callbacks

- **mpv observer and `file-loaded` callback.** I believe python-mpv runs both on its internal event thread (the library was not read; unverified). `on_track_event` (1134-1144) runs `logger.info`, then if value is None sets `config.PLAY_STATE = config.ENDED` and `config.PAUSED_AT = now`, then calls `select_button(TMB.select, state)`. That call is wrapped in `try/except Exception` (the comment says `state` is not defined at startup). `select_button` is a `@button_handler`, which only starts a daemon thread (94-119), so the observer never blocks. Finally it calls `track_event.set()`. The `file-loaded` handler only logs.
- **When mpv fires them** (from the code, unverified against mpv).
  - Registration. The comment at 1142 shows the observer fires at startup with `state` undefined. That means an initial callback happens at registration, with the current value. Value is None when nothing is loaded.
  - Changes only; no repeats. Expect 0 after load or stop, n after next, prev or a seek. After the last track, None.
  - Does `playlist_clear` or `loadfile` replace make a transient None or 0 on a tape change while playing? Unverified.
- **What the None path does.** `PLAY_STATE = ENDED`, then, about 2 s later (`select_button` sleeps `hold_time*1.01`, and `select` has `hold_time=2`, `controls.py:430`), it behaves as if Select were pressed. If the date knobs show a different show than the current one (`DATE != DATE_READER`), it selects that show and autoplays it. If they match, it goes to READY and `select_tape` early-returns after flashing the version string (242-245).
- **`track_event` consumer.** `event_loop` (789-792) calls `update_tracks(state)` when `track_event` is set. That calls `get_current` and redraws the titles. `event_loop` also sets `track_event` every 5 s from the idle refresh (822). The title therefore updates only when the observer fires or on that 5-second tick.
- **Other threads.**
  - `event_loop` runs on the main thread (`eloop.run()` at 1233), or as a thread under `--debug`.
  - Each button handler runs in its own daemon thread, serialised by `free_event` (94-119).
  - The menu runs in its own thread (`MENU_THREAD`).
  - `event_loop` skips its work while `free_event` is held: `if not free_event.wait(timeout=0.01): continue` (767-768).
  - While a long blocking handler (`play()` waiting, or a hold loop) holds `free_event`, nothing else runs, and `state.get_current()` is called only from that handler.
- **Polling and inferring state elsewhere.** `PLAY_STATE` comes only from button handlers and the observer's None path. The program does not poll `pause` or `core-idle`, except inside `play()`'s wait. Nothing reads `time-pos` or `duration` outside `fseek`.
- **Hazards for a polling-thread player.**
  1. `get_current` hits `get_prop("volume")` and `_get_property("playlist-pos")` about 100 times per second, so both must come from a cache that the poller updates.
  2. The observer should fire on change only, and should not fire an initial None at construction. A startup None is harmless today only because `state` is undefined (NameError caught).
  3. A poll that reads an empty or transitional queue during `insert_tape` (clear plus about 30 add calls, several seconds) or `stop()` would look like "tape ended". The poller needs a lock or suppress flag during insert/stop, and to treat our own Stop as not an end.
  4. After the last track, Sonos goes to STOPPED. `stop()` also leaves the transport STOPPED or PAUSED. Telling "finished" from "we stopped it" needs a state flag.
  5. SoCo and UPnP errors in the poller must not kill the thread.
  6. The poll must not call `track_event.set()` repeatedly.

## 4. Button flows end to end

All buttons use gpiozero's default `hold_time=1` s, except Select (2 s, `hold_repeat=True`) and the d/y buttons (`controls.py:422-431`). Each handler thread waits for `free_event`.

- **Play/Pause** (353-382).
  - INIT: select the staged date and play.
  - PLAYING: `pause()`, state PAUSED, `PAUSED_AT = now`.
  - PAUSED or STOPPED: `play()`, which blocks until audio starts.
  - READY or ENDED with a `TAPE_ID`: `insert_tape(player.tape)` then `play()`. This is the only place the whole queue is rebuilt without picking a new tape.
- **Stop** (415-428). It returns if state is READY, INIT or STOPPED. Otherwise `stop()` (position 0, paused), and state STOPPED with `PAUSED_AT` set. Stop then Play is the PAUSED/STOPPED branch above: `play()` from the start of track 1, with nothing re-queued. The mpv fallback does not need the queue rebuilt. Sonos needs `play_from_queue(0)` or equivalent from `stop()`/`play()`.
- **Rewind press** (453-464). `current` is read before `sleep(hold_time)` (1 s). If the button is still pressed it returns (that is a hold). If `TRACK_NUM == 0` it calls `stop()` then `play()`. That starts playing even if the state was PAUSED (no state update, existing quirk). Then `prev()` if `TRACK_NUM < len(playlist)`. `prev()` itself guards position 0.
- **Rewind hold** (467-471). `while button.is_held: fseek(-15)`. The loop runs inside the handler thread and holds `free_event` for the whole hold, so no other button works meanwhile. Each `fseek` takes at least 2 s (sleeptime), more with a track change (a 5 s sleep) or `play()`. Rate is about one seek per 2 s. `is_held` goes true 1 s after the press.
- **FFwd press and hold** (474-493). Same shape. Press: if `TRACK_NUM < len(playlist)-1` then `next()`, else `stop()` and `config.PLAY_STATE = config.ENDED` (set directly on config, not through `state.set`). Hold: `fseek(30)`.
  - So SonosPlayer needs `fseek` to keep that 2 s pacing, or the loop will fire network calls as fast as SOAP allows.
  - It also needs `next()` and `prev()` to swallow the SoCo errors for first and last tracks, as the `GDPlayer` guards do.
  - SoCo's `previous()` restarts the current track if it is past a few seconds, unlike mpv's `playlist-prev`. That is unverified (it is the SoCo discoverer's area); mpv always goes to the previous entry.
- **Random-show long press** (386-411). `TMB.scr.show_playstate`, pick a random date, then `get_prop("volume")`, `_set_property("volume", max(vol,100))`, `get_prop("volume")` into `current["VOLUME"]`. Then `stop()` if PLAYING or PAUSED, `insert_tape`, `play()`. The volume dance is harmless on Sonos because writes are ignored. The stored VOLUME will be the room's own.
- **Tape change while playing.** `select_tape` (237-269) runs `insert_tape`, then the volume set, then `play()`. On mpv the new tape is loaded and paused, then played. On Sonos the queue is replaced (ruling 4), so the old queue must be cleared and playback stopped or paused first, then `play()` starts at index 0. The poller needs resetting here.
- **Volume restore.** `load_saved_state` (171) sets the player volume from the saved JSON (`VOLUME`), and `select_tape` (258) sets it after every insert. All of that is ignored under Sonos. `get_current` rewrites `VOLUME` into state every loop and `save_state` writes it to `etree_state.json` every ~5 s.
- **Hour-paused workaround** (825-837). It runs whenever `PLAY_STATE != PLAYING` (that is, any of INIT, READY, PAUSED, STOPPED and ENDED, not just paused) and `now - config.PAUSED_AT > 3600 s` and `get_prop("audio-device")` is not "null" or "pulse". It does `TMB.scr.sleep()`, `_set_property("audio-device","null")`, `wait_for_property`, `state.set(current)`, `playstate_event.set()`. `PAUSED_AT` starts at process start (1084), so an idle READY box triggers it too. If `get_prop("audio-device")` returned "null" or "pulse" for Sonos, the branch is skipped and the `elif` at 836 sleeps the screen once `WOKE_AT` is old enough. That is a cheap way to meet ruling 9 without editing the branch. Skipping the branch also skips its `state.set(current)` and `playstate_event.set()`; I judge that harmless but it is unverified.

## 5. Tape and track data

- **Track and file shape (`GDTrack`, `Archivary.py:2170-2208`).** `track.files` is a list of dicts built from `["name","format","size","source","path"]` of the archive.org file entry, plus `"url"`. `size` is bytes as an int. `path` is only present when the source dict had one, which real archive.org files do not. The url is `"https://archive.org/download/" + parent_id + "/" + name`, built **without URL-encoding** (2204). Names with spaces, `#`, `?`, `&` or non-ASCII will go to Sonos as raw text, which mpv tolerates and Sonos may reject. There is no `length` or duration in the dict (`attribs` drops it). Sonos reports duration itself. `source` is "original" or a derivative. `files` is sorted by `_playable_formats.index` (Flac first, if enabled). A track is keyed by `original`, so alternate formats of one source file join the same track (2040-2044).
- **Format names.** "Flac", "Shorten", "Ogg Vorbis", "VBR MP3", "MP3". The lossless list is only present with `PLAY_LOSSLESS` (Finding A).
- **`extract_urls`.** The preferred format is `playable_formats[0]`. The last file of that format wins. Otherwise the first other playable file wins. If a track has none, the result is `None`.
- **Inserted non-archive tracks (`insert_breaks`, `Archivary.py:2115-2167`).** `get_metadata` ends with `self.insert_breaks()` (2017). Set-break tracks are made with `GDTrack(..., True)` (break_track). The file dict has `format` "Ogg Vorbis", `name` such as `silence600.ogg`, `silence0.ogg` (encore) or `silence30.ogg`, a `path` (the packaged `timemachine/metadata` directory) and `url = "file://" + os.path.join(path, name)` (2206). There are five kinds: long, short, location, flip and record (flip and record are never passed by `get_metadata`). They are added when the GD set data lists breaks, and not if the tape already has a track close to "Set Break" (2141-2144). **A Sonos speaker cannot fetch a `file://` URL on the Pi.** These tracks sit between real tracks in `tape.tracks()`, so `tracks()`, `playlist` length and `playlist-pos` include them.
  - The same applies to `PhishinTape` and `LocalTape`, which insert break tracks with `file://` URLs (`Archivary.py:1119-1126`, 1312, 1501) and, for Local, `file://` for every track (1479, 1489). Plex tracks use `part.key` URLs with `includeToken=True`; they are LAN URLs and may or may not be reachable from Sonos (unverified).
  - The brief does not mention breaks at all. The owner will notice that Grateful Dead set breaks disappear under Sonos, or play wrongly.
- **Index mapping.** Titles come from `tape.tracks()[playlist-pos]` (`controls.py:1136`). If SonosPlayer skips break tracks in the Sonos queue, positions no longer match. Either the player keeps an index map (queue slot to tape-track index) and reports the tape-track index to observers and `_get_property("playlist-pos")`, and `playlist` has `len == len(tape.tracks())`, or titles go wrong for every track after the first break. `next()` and `prev()` must jump over break indices, so the next-track title shown (1137-1139) matches what plays. The brief's "0-based index" in ruling 7 needs a definition: queue index or tape-track index. I recommend tape-track index.
- **`None` URLs.** A track without a playable file gives `None`. The queue and the map must skip those too, and the count must stay consistent with `tape.tracks()`.
- **Local archives.** `LocalArchive` uses `file://` and is not reachable by Sonos. Treat Local collections as unsupported on Sonos, or fall back, and show something. The brief does not cover it.

## Open items for the owner and orchestrator (behaviour the brief leaves open)

1. **`m78rpm.py`.** It builds its own `GDPlayer` and keeps using mpv. Sonos wiring in `livemusic.py` leaves 78 RPM mode on the headphone jack.
2. **Restart and Sonos state.** On restart (Artist change, Speaker change, systemd restart, `os.execv`) the Sonos queue keeps playing or stays paused. The new process starts with `player.tape = None` and READY. The saved `TRACK_NUM` and `TAPE_ID` are not tied to the Sonos queue. The owner could see music still playing while the box shows READY.
3. **Volume across players.** `get_current` writes the player's volume into state, and `save_state` stores it (see section 4). `load_saved_state` (171) then pushes that into mpv at the next start. If the Sonos room was at 20, a later "This box" start sets mpv to 20, which is quiet. Ruling 6 says reads return the room's volume. The orchestrator may want `get_prop("volume")` for Sonos to return a fixed value, or to skip restoring volume when the saved player was Sonos.
4. **Rewind and fseek semantics.** Real mpv crosses into the neighbouring track on a hold. Ruling 8 clamps to the track, and past the end goes to the next. The two differ at the start of a track.
5. **Break tracks** (see section 5): no inserted silence under Sonos.
6. **`PLAY_LOSSLESS` and Finding A.** Unless something sets it before the archive loads, ruling 5's FLAC path never triggers.
7. **Un-encoded archive.org file names.** Sonos may reject URLs with spaces and special characters. The format and quoting question belongs to the SoCo/Sonos-formats discoverer.
8. **A takeover from the Sonos app** (ruling 10): the box's `PLAY_STATE` is not derived from the speaker, so it stays PLAYING after someone else pauses or switches the room. Out of scope per the brief, but the poller must not crash when the current track is not one of ours.

## Not verified

- python-mpv internals: observer decorator return value, event thread, initial-value behaviour and `playlist-pos` transitions on `playlist_clear` or `loadfile` replace (I only inferred them from the code comment at `livemusic.py:1142`).
- SoCo behaviour of `previous()`, `next()`, queue-clear while playing, `add_multiple_to_queue`, and Sonos acceptance of https, redirects, and un-encoded URLs. The queue loop of about 30 `add_uri_to_queue` calls could take seconds, and `add_multiple_to_queue` may be better (SoCo discoverer's area).
- Whether any real tape in the owner's collections has no Flac, or has set data (I did not open any cache files).
- Tests and `test/conftest.py`: only checked that `FakeMPV` has no `command` other than `loadfile` (73-102).

## Key files
- `/Users/drayensor/dev/gizzstream/timemachine/GD.py`
- `/Users/drayensor/dev/gizzstream/timemachine/livemusic.py` (171, 257-262, 361-406, 424, 453-493, 774, 825-837, 1009-1066, 1128-1149)
- `/Users/drayensor/dev/gizzstream/timemachine/controls.py` (422-431, 1113-1146)
- `/Users/drayensor/dev/gizzstream/timemachine/Archivary.py` (497-516, 1992, 2115-2208, 1139-1175, 1468-1502)
- `/Users/drayensor/dev/gizzstream/timemachine/m78rpm.py` (938 and similar player use)
- `/Users/drayensor/dev/gizzstream/timemachine/config.py` (67-83)
