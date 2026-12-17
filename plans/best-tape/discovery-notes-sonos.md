## Brief claims checked

Mason prep: no bootstrap was injected, so I ran adhoc mode. I read docs/ARCHITECTURE.md (Startup, Players, Wi-Fi setup, Testing) and the brief in full. I ran nothing and wrote nothing.

| Claim | Code now | Verdict |
|---|---|---|
| `PLAY_LOSSLESS` default False, config.py:75 | config.py:75 `d["PLAY_LOSSLESS"] = False` | holds |
| Jack plays Ogg/VBR MP3/MP3 via `BaseTape._playable_formats` :505-509 | Archivary.py:505-509. True: `["Ogg Vorbis","VBR MP3","MP3"]`. False: that list plus Flac and Shorten, ahead of the lossy ones. | holds |
| (extra) a second copy of that block | Archivary.py:2188-2192, in another tape class (not BaseTape). Same logic. | differs: the brief names one site, there are two. Not my area to change. |
| `show_urls` sonos.py :275-300 | def at :275, body runs to :304. FLAC if `not tape.stream_only()` and every playable track has a lossless file and `_headers_pass` (STREAMINFO <=48k/24-bit, constants :33-34). Else lossy, never a mix. | holds (range is :275-304) |
| Sonos gets raw `track.title`, :769 and :774 | :769 `add_uri_to_queue(url, title=track.title, ...)` when `_mime_type(url)` is None; :774 `DidlMusicTrack(title=track.title, ...)`. Both inside `SonosPlayer._send_load` (:751-782). | holds |
| `App.start` starts ui-player and ui-loader together, app.py:925 | :925-929. Order: ui-app, ui-player, ui-loader, ui-menu. Each is a daemon thread started in turn. | holds |
| `_player_loop` :529-539 | :529-554. Lines 531-539 build the player, `("output", name)`, then `("sonos_missing", missing)`. The loop starts at :540. | holds |
| `choose_player` sonos.py:1114 | :1114 `choose_player(name, make_jack, discover=soco_discover, **player_args)` | holds |
| `PLAYER_SEARCH_SECONDS = 10.0` :22 | sonos.py:22. Also `SEARCH_TRY_SECONDS = 5.0` at :21. | holds |
| `on_sonos_missing` states.py :227 | :227-229. It only does `self._queued.append(("sonos", room))`. | holds |
| Loader posts `("ip", ip)` at app.py:466 | :466, inside `_load` (:459-482) | holds |
| `FAVORED_TAPER` default `["miller"]`, config.py:72 | config.py:72 | holds |
| Brief says S17 "flashes before shows loaded" | The notice is queued and shown on "the first screen that can take it" (`test_notices__sonos_missing_shows_4_s...`, test_ui_app.py:2449). It cannot draw over boot or loading, so the flash is the Dial opening onto S17 for 4 s. | differs (detail): "flash before shows loaded" is really "notice on the first Dial". It does not change the fix. |

## 1. Player start path

- `App.start` (app.py:923-929) starts the four threads in a loop. `ui-player` and `ui-loader` run concurrently, with no ordering and no shared Event.
- `_player_loop` (app.py:529-554):
  - :531 `player, missing = self._make_player(self._players_post)`. This blocks, and it is the only place the player is made at start.
  - :532 `self._adapter = adapters.PlayerAdapter(player)`.
  - :533-536 a Sonos player sets `_speaker_name`; a jack player is stored in `self._jack`.
  - :537 posts `("output", name)`; :538-539 posts `("sonos_missing", missing)` if truthy.
  - :540-552 is the work-queue loop. `self.work.get(timeout=...)` runs `self.execute(item)` and calls `_idle()` every `IDLE_READ`.
  - :553 any exception goes to `_die("ui-player", e)`, which does `os._exit(1)` so systemd restarts the program.
- `default_player(post)` (app.py:953-959) is the production `make_player`. It calls `sonos.choose_player(sonos.saved_speaker(config.optd), GD.GDPlayer, discover=sonos.soco_discover)` and then `wire_player(...)`. It is injected through `App.__init__` as `make_player` (:177, :185).
- `sonos.choose_player(name, make_jack, discover=soco_discover, **player_args)` (sonos.py:1114-1128):
  - No name returns `make_jack(), None` at once, with no search. This is the "no saved room" case: the jack `GDPlayer` is built immediately.
  - Otherwise one call, `find_rooms(discover, want=name, deadline=PLAYER_SEARCH_SECONDS)`, then `_match_room`.
  - If found, it returns `SonosPlayer(found[1], **player_args), None`. If `SonosPlayer` raises, it logs the type and falls through.
  - Otherwise it returns `make_jack(), name`. The `missing` value is the saved name.
- The injectables are `discover` and the module constant `PLAYER_SEARCH_SECONDS`. There is no clock or sleep parameter and no try count. Tests shrink the time with `monkeypatch.setattr(sonos, "PLAYER_SEARCH_SECONDS", 0.1)` (test_sonos.py:431).
- `find_rooms` (sonos.py:80-133) runs a daemon thread, `sonos-search`, with `SEARCH_TRY_SECONDS` 5 s per `discover` call and a 1 s pause. It repeats until the wanted room is found or the deadline ends, then joins with a timeout of `deadline`. It uses real `time.monotonic()` and `threading`, not an injected clock.
- Seam: the brief says "search up to 3 times, about 10 s each", and sonos.py is limited to the DIDL title. So the retry loop would go in `_player_loop` or a new helper in app.py, calling `choose_player` or `make_player` up to 3 times. `make_player` returns `(player, missing)` and builds the jack on a miss. So three tries through `make_player` would build the jack (`sudo service pulseaudio stop`, ARCHITECTURE Players) up to three times. The existing `make_room` (`sonos.SonosPlayer(speaker)`, app.py:968), `find_rooms` (`default_find_rooms`) and `make_jack` injectables already exist for the speaker switch (`_make_room`, `_make_jack` at app.py:193-194). These are traps and open questions for the designer.
- `sonos_missing` handling: the message goes through `_receive` (app.py:364-365) to `Controller.on_sonos_missing(room)` (states.py:227), which only queues `("sonos", room)`. It is shown as S17 (4 s notice) on the first screen that can take it. The test is `test_notices__sonos_missing_shows_4_s_on_the_first_screen_that_can_take_it` (test_ui_app.py:2449) with the helper `nt_raise` and `NT_SONOS` at :2430-2447.
- The `("output", name)` message is posted before `sonos_missing`. A retry design that posts `output` only after the last try keeps the screen from saying "jack" while still looking. Check `Controller.on_output` (states.py:1387) before changing that.

## 2. The network moment

- The loader (`_load`, app.py:459-482):
  - :461 posts `rolled_back` if needed.
  - :463 `ip = self._wifi.boot(self._stop) if self._wifi else self._wait_boot_ip()`.
  - :464-465 `if not ip: return`. That happens only when `_stop` is set, because both waits block until an address or stop.
  - :466 `self._post(("ip", ip))`, then the archive loads.
- `_wait_boot_ip` (app.py:484-495) polls `get_ip` every `IP_RETRY` with `_stop.wait`. The Wi-Fi `Setup.boot` is the production path. It waits 90 s, then the hotspot and setup page, and loops until joined or stopped (ARCHITECTURE Wi-Fi setup, "Boot").
- The `("ip", ip)` message goes to the inbox, which only `ui-app` reads (`tick` -> `_receive` :328-329 -> `Controller.on_ip`). So `ui-player` cannot learn it from the inbox. No `threading.Event` for "network up" exists today. The only Events are `_stop`, `_wake` and `ready` (app.py:202-204). `ready` is set at `loaded`, which is after the archive has loaded.
- Seam: add an Event set next to `self._post(("ip", ip))` at app.py:466. That is the natural spot. `ui-player` waits with `Event.wait` in short slices that also check `self._stop`, so `stop()` can end it. `stop()` (:935-947) sets `_stop`, then puts `None` on `work` and `menu_work`, then joins with a 2 s timeout.
- If setup never gets a network: `boot` never returns an address, so the Event is never set. A player that waits with no stop check would hang past `stop()`. Until then `ui-player` sits in the wait and `work` is not drained, but nothing can be played anyway, because the input is not wired until `loaded` (app.py:201, :337) and `_load` never gets there without an address.
- Existing no-network handling: `execute` posts `("no_wifi",)` when a play fails with `_offline(e)` (:563-564), and `on_no_wifi` shows S19 only in state "travel" while loading. This is unrelated to the player wait, but it is the only offline notice.
- Menu-started Wi-Fi setup: `start_from_menu()` runs on thread `wifi-setup`. The player already exists, because `ui-player` built it at start (ARCHITECTURE Wi-Fi). It posts `("wifi", ...)` messages and never posts `ip`. So the new wait only matters at boot. If the brief's wait were put on `_make_player` itself, a speaker switch would not be affected (`_do_switch` uses `_make_room`/`_make_jack`, app.py:669+). Ruling 9 says menu setup is unchanged.
- Play pressed before the player exists:
  - Controller play commands go through `_dispatch` (app.py:387-398) into `self.work` (a `queue.Queue`). `("play", iso, shownum, made, row)` is queued FIFO.
  - `ui-player` does not read the queue until `_make_player` returns, so a queued Play waits and then runs. The screen stays in "travel" (loading) in the meantime. There is no timer on the player and no S18 on a slow player. S18 and `player_error` fire only when a play raises in `execute` (:563-564, `on_player_error` at states.py:359 -> `_cant_play`).
  - `cancel_play` bumps `_cancelled` and skips older plays (app.py:392-394, :570-571).
  - Trap: `_do_play` uses `self._adapter` and `self._archive`. `_adapter` is set only after `_make_player` returns. The Play can only be pressed after `loaded`, so `_archive` is always set. `_adapter` is not.
  - Trap: `execute` is not entered until the wait and the tries finish, so a Play pressed during the up-to-30 s of retries shows loading for that long. Ruling 9 accepts this.

## 3. Sonos queue titles and the FLAC fact

- `track.title` source: the `track` objects come from `show_urls` -> `tape.tracks()` (sonos.py:284, :304). `SonosPlayer.insert_tape` (:801-833) builds `_Show(source, tracks, urls)` (class at :429-437). `_send_load` (:751-782) zips `show.tracks` with `show.urls`. `_TapeView` (:~410-426) wraps the tape and the tracks the room kept.
- The title is `track.title`, the raw value set by `GDTape.get_metadata` (Archivary.py ~:2023-2027, per the brief). The UI shows `titles = tuple(t.title for t in tape.tracks())` (app.py:577), which is the raw archive title list. It is not `ui/text.clean_track`.
- Seam for ruling 8: replace `track.title` at :769 and :774 with the cleaned name. The index n for "Track n" must count the tape's own track number (set breaks make numbers include silent tracks, ARCHITECTURE :131). The loop at :766 has no index. `show.tracks` here may be a subset of `tape.tracks()`, since `playable` drops tracks with no usable file (:289, :301-304). So `enumerate(show.tracks)` would differ from the real track number. The UI list `titles` (:577) uses `tape.tracks()` and `map_track` (app.py:154-160) maps by title when lists differ, which is a trap: if Sonos titles become cleaned and UI titles are cleaned by the same function, `map_track` still matches. If only one side is cleaned, the title match breaks and falls back to the same index.
- What the player exposes after loading: `_Show.urls` holds the chosen addresses (encoded) and `_Show.names` the queued file names. There is no `lossless` flag. FLAC would be decided from `player._show.urls` (MIME map at sonos.py:324, `MIME_TYPES = {".flac": ..., ".mp3": ..., ".ogg": ...}`) or via `sonos._mime_type(url)`. Only `SonosPlayer` has `_show`. `PlayerAdapter` (adapters.py:201-240) exposes `insert_tape`, `is_sonos`, `play`, `pause`, `stop`, `jump_to`, volume and progress, but nothing about format. The brief limits sonos.py to the DIDL title, so a flag on `SonosPlayer` is outside the stated limits. Without one, the app would compute it from `show_urls` or `player._show.urls`, or call a new helper in `ui/adapters.py`. Open question for the designer.
- Today's chip: `_do_play` sets `flac = "Flac" in (getattr(tape, "format", None) or ())` (app.py:579), computed under `archive_lock` before `insert_tape`. `Tape(... flac ...)` (app.py:586-587). So it needs the same data after `adapter.insert_tape(tape)` (:580), which can raise `NothingToPlay`, so the flag can be read only after it returns.
- `show_urls` decides FLAC only when `not tape.stream_only()`, every playable track has a lossless file, and `_headers_pass` (`fetch_header`, 6 s limit) passes (:292-299). `use_lossless` is local and is not returned. The log line at :299 fires when a lossless show falls back.

## 4. Config

- config.py:72 `d["FAVORED_TAPER"] = ["miller"]`; config.py:75 `d["PLAY_LOSSLESS"] = False`; config.py:84 `d["SONOS_SPEAKER"] = ""` (the saved room).
- Parsing: config.py:183 lists `PLAY_LOSSLESS` with the booleans; :191-194 turns `COLLECTIONS` and `FAVORED_TAPER` comma strings into lists.
- The saved room is read by `sonos.saved_speaker(optd)` (sonos.py:136-139): strips a string, else "". `default_player` calls it with `config.optd`. The speaker switch writes it with `config.update_options(config.OPTIONS_PATH, {"SONOS_SPEAKER": target})` and `config.optd["SONOS_SPEAKER"] = target` (app.py:757-761).
- Readers: `FAVORED_TAPER` is read at Archivary.py:1900 (`config.optd.get(...)`, accepts str, list or tuple). `PLAY_LOSSLESS` is read at Archivary.py:505 and :2188. Other copies in calibrate.py:187-191, serve_options.py:89-93, test78.py:11 and testplayer.py:10 are dev or option-server scripts.
- No new option is needed for the Sonos wait or retries. Try count and seconds would be new constants. `PLAYER_SEARCH_SECONDS` lives in sonos.py, which the brief limits to the DIDL title, so a retry count and per-try seconds would be constants in app.py that pass `deadline` or reuse the module value.

## 5. Existing tests

- `test/test_sonos.py:409-466`: `choose_player` tests (found, case-insensitive match, exact-name-first, missing -> `("jack", "Attic")` with `PLAYER_SEARCH_SECONDS` patched to 0.1, "this box never searches", unbuildable player, log without text, player args, jack skipped). Fakes are `FakeSpeaker`, `rooms_of`, `never_discover`. Discovery is `lambda t: {speaker}`.
- `find_rooms` tests are at test_sonos.py ~:192-260 (`saved_speaker` at :192, `find_rooms` around :224). `test_sonos.py:966` has its own `FakeClock`. Other Sonos clock tests are at ~:1395+.
- `show_urls` tests: `test_show_urls__...` (e.g. :792, with the `make_tape` fixture). DIDL title tests are in test_sonos.py, and test_sonos_length.py has `_lengths_of` tests (:165) that use the same `_send_load`. I did not read these.
- `test/test_ui_app.py`:
  - `make_app` (:610-617) builds an unstarted `App` with fakes. It defaults `get_ip=lambda: "10.0.0.2"` and `make_player=None`, so a test of the player path must pass `make_player=lambda post: (player, "")` as at :1315 and :1450, or an instance with the real `_make_player`.
  - `r1` fixture (:1300-1321): a real started `App` (`ui-app`, `ui-player`, `ui-loader`, `ui-menu`) on fakes: `R1Player` (`BlockingPlayer`, :1268), `R1Archive`, `R1Input`, `R1Board`, real `time.monotonic` as the clock, `make_player=lambda post: (made.player, "")`. Tests call `r1.app.start()` then `ready.wait(10)`. Teardown is `release.set()` then `stop(timeout=2.0)`. The three `r1` thread tests are at :1334-1363. This is the model for a thread-level test of "`choose_player` not called before the network is up".
  - Wi-Fi tests at :3685-3743: `wifi_app(fake={"boot_ip": "10.1.2.3"}, ...)` builds an app with a fake setup; `app._load()` is called directly (no thread) and the posted message is read with `app.inbox.get_nowait() == ("ip", "10.1.2.3")` (:3691-3699). A no-address boot ends `_load` before the archive (:3702). These show how to drive the `ip` moment without threads. The `wifi_app` helper itself is defined above :3685 (not read).
  - `test_notices__sonos_missing...` at :2449 and the helpers at :2430-2447, which use `HoldRig` and `rig.ctl.on_sonos_missing`.
- `test/test_ui_menus.py:113` `th_make_app`, :125 `ThreadPlayer`, :159 and :208 inject `make_player=lambda post: (ThreadPlayer(...), "")`. This is another thread rig.
- `test/ui_fakes.py`: `AppClock` (:129-144, a number where `sleep` moves it and never waits, `advance` moves by hand), `RecordingRenderer` (:147), `BlockingPlayer` (:186-223, `play` blocks until `release` is set, `entered` is set once inside, other calls are recorded, unknown calls raise `NotImplementedError`).
- `test/conftest.py:43` has `FakeClock`, the fake mpv and an `os.system` recorder.
- Trap for the planned test "3 tries before S17": `find_rooms` uses real `time.monotonic()` and real threads, so a test of retries cannot use the fake clock unless the retry loop injects its own `choose`/`make_player` and an `Event.wait`/sleep. With `make_player` faked, the test controls tries directly. A test with the real `sonos.choose_player` would need `PLAYER_SEARCH_SECONDS` patched (as test_sonos.py:431 does), which makes about 0.1 s per try.
- No test today covers `_player_loop` waiting on the network. The existing `r1` tests start both threads and assume `make_player` returns at once.

## Open questions and traps (no design)

1. `choose_player` builds the jack on a miss. Three tries via `make_player` would build `GDPlayer` three times (pulseaudio stop each time) unless the retry calls `find_rooms`/`_make_room` first and builds the jack once at the end. Both `_make_room` and `_make_jack` exist on `App` (app.py:193-194).
2. `default_player` also calls `wire_player(player, post, is_sonos)` (:958). A retry design must keep that.
3. The wait must also end on `_stop` (and on the thread's `None` sentinel) so `stop()` does not hang for 2 s.
4. If the wait is on the `ip` Event but no wifi object is wired (plain `_wait_boot_ip`), the Event must be set there too. Both branches reach :466, so one `set()` after :466 serves both.
5. A saved room and an Event set before `ui-player` starts waiting is fine for `Event.wait`, since the Event stays set.
6. A tape-list or app test that builds an `App` with `make_player` and calls `app._player_loop` directly would now have to set the Event or pass a flag. Existing tests start `ui-player` through `start()` with `make_player=lambda post: (player, "")`, i.e. an empty room name. The "no saved room builds the jack at once" rule needs the wait to depend on the saved room, which `App` does not see (only `default_player` reads `config.optd`). Decide where the saved-room check lives.
7. Title cleaning on Sonos: see section 3 (track numbering and `map_track` matching by title).
8. The FLAC chip needs a fact the player does not expose (`_Show.urls` is internal), see section 3.

Files: /Users/drayensor/dev/gizzstream/timemachine/sonos.py, /Users/drayensor/dev/gizzstream/timemachine/config.py, /Users/drayensor/dev/gizzstream/timemachine/ui/app.py, /Users/drayensor/dev/gizzstream/timemachine/ui/states.py, /Users/drayensor/dev/gizzstream/timemachine/ui/adapters.py, /Users/drayensor/dev/gizzstream/test/test_sonos.py, /Users/drayensor/dev/gizzstream/test/test_ui_app.py, /Users/drayensor/dev/gizzstream/test/ui_fakes.py, /Users/drayensor/dev/gizzstream/test/test_ui_menus.py.
