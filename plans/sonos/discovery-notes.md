# Discovery notes: sonos (index)

## Brief claims checked

Merged from the three area reports, verbatim.

### player (`discovery-notes-player.md`)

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

### menu, startup, tests (`discovery-notes-menu-startup-tests.md`)

| Claim | Result | Evidence |
|---|---|---|
| `livemusic.py:1128` creates `player = GD.GDPlayer()` at module level | holds | livemusic.py:1128 |
| `property_observer("playlist-pos")` at :1134, `event_callback("file-loaded")` at :1147 | holds | livemusic.py:1134, :1147 |
| `:171` and `:258` restore a saved volume | holds | :171 `state.player._set_property("volume", current["VOLUME"])`; :258 same call in `select_tape` |
| `:826-833` hour-paused `audio-device` null workaround | holds | :825-833. It sits inside the `if idle_second_hand in refresh_times` block, and `TMB.scr.sleep()` at :831 is part of it. Ruling 9 says the screen still sleeps, so the Sonos skip must keep :831 and :836-837. |
| `:398-400` raises mpv volume to at least 100 on a random-show long press | not verified | Outside my area. |
| Rewind/FFwd at `:455-500` | holds | rewind_button :454, ffwd_button_longpress :490 |
| Options file is `~/.timemachine_options.txt` (JSON), via `default_options` / `load_options` / `save_options` at `config.py:67-160` | holds, range short | `default_options` is :67-83, `save_options` :126-150, `load_options` :153-200 (the range stops before the end of `load_options`). OPTIONS_PATH is config.py:19. |
| Month-knob menu `run_month_menu` at `~1000` with entries Cancel, Artist, Update code, Shutdown, Restart, Info | holds | `def run_month_menu` is at :995. The list is at :1017. |
| The Artist entry saves an option and restarts with `os.execv` (`restart_with_collections`) | holds | :984-992. `os.execv(sys.executable, [sys.executable] + sys.argv)` is at :992. |
| `livemusic.py` runs the program at import, so tests cannot import it | holds | Module level builds `controls.Time_Machine_Board` (:1087), calls `hostname -I` (:1088), builds the Archivary (:1121) and the player (:1128), and creates the event-loop thread object (:1216). `test_harness.py` imports only controls, GD, config and Archivary. `plans/test-harness/REPORT.md:39` and :47 say the same. |
| Harness in `test/conftest.py` fakes hardware and `mpv` | holds | conftest.py:115-128 |
| SoCo 0.33.0 facts | not verified | Outside my area. |
| Release list covers the work | differs | See "Files needed that are not on the release list". |

### SoCo and Sonos (`discovery-notes-soco.md`)

| Claim | Result | Evidence |
|---|---|---|
| SoCo 0.33.0 is the current PyPI release | holds | PyPI JSON `info` reports 0.33.0 (https://pypi.org/pypi/soco/json). The release date was in the truncated part, so I did not read it. The newest dated release I could see was 0.30.15 on 2026-04-03. |
| Requires Python >= 3.6 | holds | `soco-0.33.0.dist-info/METADATA:28` |
| Imports on Python 3.13 | holds, import not run | The package is installed in the 3.13 venv. I could not run an import. |
| Has `discover`, `add_uri_to_queue`, `play_from_queue`, `clear_queue`, `next`, `previous`, `seek`, `get_current_track_info`, `get_current_transport_info`, `group`, `player_name` | holds | `discover` is exported at `SP/__init__.py:13`. In `SP/core.py` the others are at 2475, 790, 2593, 1006, 1018, 955, 2125, 2344, 1796 and 435. |
| (not in the brief) SoCo's dependencies | differs, worth noting | METADATA:32-36 lists `requests`, `xmltodict`, `ifaddr`, `appdirs` and `lxml`. `lxml` is a compiled dependency, so `pip install soco` on the Pi needs a wheel. `setup.py:43` already has `requests`. |
| Ruling 3: startup lookup, timeout about 10 s, never blocks indefinitely | holds with caveats | `discover(timeout=10)` returns `None` after about 10 s when nothing answers (details in item 1). Once a speaker answers, the follow-up topology calls are not bounded by `timeout`. Each can take up to 20 s (`SP/config.py:68`), so the "never blocks" promise needs a thread with a deadline or a lower `config.REQUEST_TIMEOUT`. |
| Ruling 3: "uses `SonosPlayer` on that room's group coordinator" | holds | `speaker.group.coordinator` (`SP/groups.py:87`). `group` can be `None` (`SP/core.py:1796-1806`), and the coordinator can change later (item 2). |
| Ruling 5: 48 kHz or less and 24-bit or less is "the Sonos S2 limit" | holds, with an S1 caveat | The Sonos support article says "mono or stereo audio files with sample rates up to 48kHz", FLAC and ALAC at 24-bit maximum, and 16-bit when played through an S1 Controller system (https://support.sonos.com/en-us/article/supported-audio-formats-for-sonos-music-library). An S1 household would drop 24-bit FLAC to 16-bit or fail. |
| Ruling 5: Ogg Vorbis, VBR MP3 and MP3 play | holds | The same article lists MP3, MP4, M4A, AAC/HE-AAC and OGG up to 320 kbps. It does not say Vorbis, VBR, or 88.2/96 kHz. `Shorten` is not listed, so never sending it is correct. |
| Ruling 5: "URLs are queued as archive.org gives them" | differs for batches | `add_multiple_to_queue` joins URIs with a single space (`SP/core.py:2556`). An unencoded space in a URL splits it into two URIs. `add_uri_to_queue` has no such problem (XML-escaped in the SOAP body). This holds only if the URLs are already percent-encoded. |
| Ruling 5: FLAC STREAMINFO readable from "the first few hundred bytes" | holds without an ID3 tag, differs with one | STREAMINFO needs only 22 bytes from offset 0 (item 5). A leading ID3v2 tag shifts the offset by its own size, which can be thousands of bytes. |
| Ruling 5: archive.org honours Range | unverified [S] | Item 5. |
| Ruling 7: poll about once a second, report a 0-based index, `None` when the last track finishes | holds, but the base differs | `get_current_track_info()["playlist_position"]` is a 1-based string from UPnP `Track` (`SP/core.py:2155`). `snapshot.py:205-214` subtracts 1 before calling `play_from_queue`. The 0-based index is `int(pos) - 1`. Nothing needs event subscriptions. |
| Ruling 8: "Stop then Play restarts the show from track 1" | differs from SoCo's own behaviour | SoCo `stop()` then `play()` resumes the current queue item, not track 1 [I]. The build must call `play_from_queue(0)` (or `seek(track=0)` then `play`). |
| Ruling 8: "each reaches the speaker within about 2 s" | differs from defaults | The default per-call timeout is 20 s (`SP/config.py:68`). See "Timeouts" in item 1. |
| Ruling 6: volume reads return the room's volume | holds | Use `speaker.volume` (`SP/core.py:1049-1063`). Do not use `group.volume` (`SP/groups.py:129-139`). Its getter calls `SnapshotGroupVolume` first, which is a write-like side effect. |

## Orchestrator checks (2026-12-13)

Read in the code:
- Confirmed: with `PLAY_LOSSLESS` off (default), `Archivary.py:1992` never builds a track from a `Flac` file, and `GDTrack.add_file` (`:2208`) raises `ValueError` on a format outside `_playable_formats`. `Archivary.py` is not on the brief's release list, so ruling 5 and H6 cannot be met as written.

Measured against archive.org (public metadata plus `Range: bytes=0-511`, 8 King Gizzard items):
- Every request returned 206 after exactly one redirect. Types: `audio/flac`, `audio/mpeg`. No FLAC had a leading ID3 tag.
- Header read time was 0.6 to 1.3 s for most, but 3.3 s (kglw2022-10-22.ScheopsMK41.Flac24) and 5.2 s (KGATLW060918) for two. The brief's "about 3 s" timeout would have sent those two to MP3.
- Archive.org uses a second format label, `24bit Flac`, which the brief and the code never mention. 4 of 8 items use it and 3 of those have no plain `Flac`. The two items found at 24/48 (kglw2022-10-22.ScheopsMK41.Flac24, kglw2022-10-26.mk41) are `24bit Flac` only, so "every track has a `Flac` file" misses the 24/48 shows that H6 names.
- 16/44.1 `Flac`: kglw2022-10-21.BOOTS, kglw2022-10-05, KGATLW060918, KGATLW082319. 24/96: kglw2026-08-23.SBD (`24bit Flac`), kglw2026-08-13 (both labels; its plain `Flac` is also 24/96).
- 5 of 8 items have file names that need percent-encoding (spaces and similar). `GDTrack.add_file` builds the URL without encoding (`Archivary.py:2204`). Encoding the URL for Sonos must not change what mpv gets.
- Not tested: whether a Sonos speaker follows the redirect, and queueing speed. Only a real speaker can settle those.

## Area notes

- `discovery-notes-player.md`: GDPlayer, every call site, threads, button flows, tape and track data
- `discovery-notes-menu-startup-tests.md`: menu, options, startup order, packaging, tests
- `discovery-notes-soco.md`: SoCo 0.33.0, Sonos limits, polling, FLAC header layout
