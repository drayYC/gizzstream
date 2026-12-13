---
brief: plans/sonos/BRIEF.md
briefSha256: a13de883bc44d214afd72ad48e9e1c92ba69580566a5c1e10adc7fefea6c258a
validationSha256: 4e60d74762317678588cf7d64b23a490f1b69b69a5707f8282e0fa4395f85611
---
# Spec: sonos

size: standard
build-type: feature
release: timemachine/sonos.py
release: timemachine/GD.py
release: timemachine/livemusic.py
release: timemachine/config.py
release: setup.py
release: requirements.txt
release: test/
release: docs/Trixie Setup.md
Ungated: none
test-file: test/test_sonos.py

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

**TLDR**
- The Month-knob menu gets a **Speaker** entry. Pick a Sonos room and the box restarts and plays there; `This box` is the headphone jack, as today.
- New module `timemachine/sonos.py` holds `SonosPlayer`, which offers the calls `livemusic.py` and `controls.py` already make on `GDPlayer`. `controls.py` and `Archivary.py` do not change.
- One background thread asks the speaker what it is doing once a second. Button threads send commands. The screen loop only ever reads remembered values.
- Shows go out lossless when every track allows it, else as MP3.
- Settled elsewhere and not reopened here: the brief's rulings 1-13 (`BRIEF.md`) and memo answers 1a, 2b, 3a, 4a, 5a, 6a (`MEMO.md`).
- Three questions for the owner, each with a default: B1-B3 in section 8.

## 1. Delta

**Added**
- `timemachine/sonos.py`: room lookup, menu list, player choice, format choice, `SonosPlayer`, saved-volume helpers (R1-R30).
- `test/test_sonos.py`: the tests for every requirement below.
- `docs/Trixie Setup.md`: section "Playing on Sonos" (R34).

**Modified**
- `timemachine/GD.py`: the body of `GDPlayer.extract_urls` moves to a module function `extract_urls`; the method calls it (R8).
- `timemachine/livemusic.py`: Speaker menu entry and restart, player choice at startup, not-found message, `No Audio` for a show the room cannot play, play-state follower, jack volume kept (R5-R7, R14, R27-R32).
- `timemachine/config.py`: `SONOS_SPEAKER` default (R1).
- `setup.py`, `requirements.txt`: `soco==0.33.0` (R33).

**Removed**: nothing.

## 2. Contracts

`timemachine/GD.py`
- `extract_urls(tape, formats=None, files_of=None) -> list[str | None]`, one entry per `tape.tracks()` item.
- `GDPlayer.extract_urls(self, tape)` returns `extract_urls(tape)`.

`timemachine/livemusic.py`, new functions that start-up calls and tests lift (section 3)
- `start_player(discover=sonos.soco_discover) -> (player, missing)`: the player choice (R7).
- `follow_player(player)`: registers the play-state observer on a `SonosPlayer`; returns at once for any other player, without touching it (R27).

`timemachine/sonos.py`, module level. `soco` is imported only inside functions, so the module loads without it.

| Name | Arguments | Returns |
|---|---|---|
| `soco_discover` | `timeout` | a set of speakers. Sets `soco.config.REQUEST_TIMEOUT = 5.0`, then calls `soco.discover(timeout=timeout)`; `None` becomes an empty set |
| `find_rooms` | `discover=soco_discover, want=None, deadline=10.0, pause=1.0` | `[(name, speaker), ...]` sorted by name |
| `saved_speaker` | `optd` | the saved room name; `""` for This box |
| `speaker_labels` | `rooms` | `["Cancel", "This box", name, ...]` |
| `choose_speaker` | `select, searching, saved, running, discover=soco_discover` | `None` (nothing to do), `""` (This box) or a room name to switch to |
| `choose_player` | `name, make_jack, discover=soco_discover, **player_args` | `(player, missing)`; `missing` is the room name not found, else `None` |
| `show_urls` | `tape, fetch=fetch_header, limit=6.0` | `(tracks, urls)`, equal length, playable tracks only |
| `fetch_header` | `url, timeout` | the first bytes of the file, or raises |
| `flac_ok` | `data: bytes` | `bool` |
| `encode_url` | `url` | `str` |
| `follow_play_state` | `cfg, playing, busy, now` | `True` when it changed `cfg.PLAY_STATE` |
| `jack_volume` | `loaded_state` | the number to keep; `100.0` when missing or not a number |
| `state_to_save` | `current, player, volume` | `current`, with `VOLUME` replaced by `volume` when `player` is a `SonosPlayer` |
| `NothingToPlay` | | exception: the room can play nothing from this show (R9) |

`SonosPlayer(room, fetch=fetch_header, clock=time.monotonic, sleep=time.sleep, poll_interval=1.0, start_poller=True)`

| Member | Behaviour |
|---|---|
| `room_name` | the room's name, read once |
| `tape` | `None` until a show is loaded, then a view of the tape: every attribute comes from the real tape, except `tracks()`, which lists only the tracks in the room's queue |
| `playlist` | list of queued URLs; `[]` when no show is loaded |
| `insert_tape(tape)` | R13, R14. Does not start playing. Raises on failure |
| `play(wait=True)` | R15, R24. Returns when the speaker accepts; never waits for sound |
| `pause(wait=True)`, `stop()`, `next(blocking=False)`, `prev()` | R16-R18. Return `None` |
| `fseek(jumpsize=30, sleeptime=2)` | R19 |
| `get_prop(name)`, `_get_property(name)` | the same, with no network call: `volume` is the room's last known level (a number, `100.0` if never read); `playlist-pos` is the 0-based index, or `None` with no show or after the end; `audio-device` is `"null"`; anything else is `None` |
| `_set_property(name, value)`, `set_audio_device(audio_device=None)`, `wait_for_property(name, cond=None, **kw)` | do nothing, return `None` at once |
| `property_observer(name)` | decorator; registers `f(name, value)` and returns `f` unchanged. Only `playlist-pos` is ever reported. Not called at registration |
| `event_callback(*names)` | decorator; returns `f` unchanged and never calls it (the only use logs `file-loaded`) |
| `play_state_observer(f)` | decorator; registers `f(playing: bool)` and returns it |
| `poll_once()` | one poll, for the poller thread and for tests |
| `close()` | stops the poller. Sends nothing to the speaker |

A fake speaker needs only: `player_name`, `group` (with `coordinator`), `volume`, `play_mode`, `play`, `pause`, `stop`, `seek`, `clear_queue`, `add_uri_to_queue`, `play_from_queue`, `get_current_track_info`, `get_current_transport_info`.

## 3. Requirements: rooms, menu, startup

Every requirement is tested in `test/test_sonos.py`. Where a requirement is about `livemusic.py`, which cannot be imported, the test takes the named function out of the file's source with `ast` and runs it with fake globals.

- **R1** (ruling 2) `config.default_options()` has `SONOS_SPEAKER = ""`. `saved_speaker` strips the value and returns `""` when it is missing or not a string. Save then load keeps a name unchanged, including non-ASCII letters.
- **R2** (rulings 2, 3, 11) `find_rooms` runs the search in a daemon thread and returns within `deadline`, whatever `discover` or a speaker does. Inside the thread it repeats `discover`, with `pause` between tries, until it finds any room or, with `want`, that room. Each try is given at most 5 s and never more than the time left. An exception or an empty result is a failed try. This covers the network not being up yet at power-on. After the deadline the thread starts no further try.
- **R3** (ruling 2) Rooms are sorted without regard to case, one entry per name. Names are read inside the search thread. No subnet scan is used. If `soco` is not installed, the answer is `[]` at once, with no retry and one log line.
- **R4** (ruling 2) `speaker_labels` gives `Cancel`, `This box`, then the rooms; with no rooms, just those two.
- **R5** (ruling 2) `choose_speaker` calls `searching()`, finds rooms, calls `select("Speaker", labels)`, and returns `None` for Cancel, for no choice, and for a choice equal to both the saved option and what is running now. `running` is `""` on the jack. See B2 for the case where they differ.
- **R6** (rulings 2, 13) `run_month_menu` lists `Cancel, Artist, Speaker, Update code, Shutdown, Restart, Info`. `searching` shows `Searching...` on a cleared screen. `None` goes back to the menu. Otherwise, in this order: mark the menu as restarting, `player.stop()`, save `SONOS_SPEAKER`, show `Loading` with the new speaker's name, flush output, `os.execv` with the same arguments Artist uses. Artist and Speaker share that last part in one function. Menu drawing is unchanged.
- **R7** (ruling 3) `choose_player("", ...)` builds the jack player and does not search. With a name, it searches for at most 10 s, matching exactly first, then ignoring case and outer spaces. Found: a `SonosPlayer`, and `make_jack` is never called, so `pulseaudio` is left alone. Not found, or building the `SonosPlayer` raises: the jack player and the name. `start_player` shows `Searching...` before a search, calls `choose_player` with the saved name and `GD.GDPlayer`, and applies today's `set_audio_device("pulse")` step only to a jack player. Tested with fakes: with the default options it returns the jack player, shows nothing and never calls `discover`; with a missing room it returns the jack player and the name. When a name is missing, `livemusic.py` shows `Sonos <room> not found` for 4 s after the "Powered by" screen, because anything shown earlier is overwritten. `SONOS_SPEAKER` is not changed, so the next start looks again.

## 4. Requirements: which files are sent

- **R8** (rulings 1, 5) With only `tape` given, `GD.extract_urls` returns exactly what the method returns today, for every mix of formats, including `None` for a track with no playable file. With `formats`, each track gives its first file of the earliest listed format. `files_of(track)` replaces `track.files`.
- **R9** (memo 3a) A track is *playable* when it has an MP3/Ogg file (R10) or a lossless file (R11) at an `http://` or `https://` address. Set breaks and files on the box have neither: they are not sent, and the `tape` view does not list them. The n-th listed track is always the n-th queued URL. With nothing left, `show_urls` raises `NothingToPlay`. It raises the same for an `Archivary.PlexTape`, before it reads the tape's tracks, so a Plex address (which holds an access key) reaches neither the speaker nor a header request (B3).
- **R10** (ruling 5, memo 1a) MP3 path: formats in the order `VBR MP3`, `MP3`, `Ogg Vorbis`. `Shorten` is never chosen, and `PLAY_LOSSLESS` changes nothing. If the MP3 path is used, a track that has only a lossless file is left out, like a break.
- **R11** (ruling 5, memo 1a, 2b) Lossless path. Candidates are files labelled `Flac` or `24bit Flac`, from `track.files` and from the `files` list saved at `tape.meta_path`. A saved file belongs to a track when its `name` (if its `source` is `original`) or its `original` equals `track.original`. A track with both labels uses `Flac`. The show is sent lossless only if all of these hold:
  - the tape is not `stream_only()`;
  - every playable track (R9) has a candidate. A saved list that is missing (including a `meta_path` of `None`) or unreadable adds none and is not an error;
  - for each label in use, the header of the first track using it passes `flac_ok`. Headers are read in parallel and share one limit of 6 s, after which waiting stops.

  Otherwise the whole show uses the MP3 path. A show is never half lossless.
- **R12** (ruling 5, memo facts) `flac_ok` is true only for data that starts with `fLaC` and whose STREAMINFO gives 1-48000 Hz and at most 24 bit. Short data, other data or an ID3 tag gives false. `fetch_header` asks for bytes 0-511, accepts status 206 or 200, reads at most 512 bytes and closes the connection. `encode_url` percent-encodes the part after `https://archive.org/download/` once, keeping `/`; a raw `%` becomes `%25`. Any other address is unchanged. Encoding is applied to the header request and to the queue, never to mpv.

## 5. Requirements: playing

The *slot* is the 0-based place in the room's queue. *Armed at n* means nothing is playing and the next Play starts at slot n.

- **R13** (ruling 4, memo 4a) `insert_tape` works out the tracks and URLs first. Only then, on the room's coordinator: stop (an error is ignored), `clear_queue`, one `add_uri_to_queue(url, title=<track title>, timeout=10)` per track in order, `play_from_queue(0, start=False)`, `play_mode = "NORMAL"` (an error is logged only). It ends armed at 0 and reports index 0 to the observers even if the index was already 0, so the titles refresh. Given a view, it loads the tape behind it.
- **R14** If working out the URLs fails, nothing is sent and the show already loaded is untouched. If sending fails, the player keeps the show it had before, armed at 0 and marked *must reload*; `tape` is `None` if there was none. Either way the error is raised, and `select_tape` and `button_handler` log it as they do for an unplayable tape today. The box's screen stays on the old show, Select can retry the new one, and Play loads the old one again.
  For `NothingToPlay` only, `select_tape` also shows `No Audio` for 2 s, with the same call `select_current_date` uses today for a date with no usable recording. Tested with `select_tape` lifted: `NothingToPlay` shows it and leaves the state alone; any other error shows nothing new. The jack player never raises `NothingToPlay`.
- **R15** (ruling 8) `play()`: must reload: load the same show again, then start at the armed slot. Armed: `play_from_queue(slot)`. Otherwise: `play()`, which resumes. If the speaker answers with an error (not a time-out), the show is loaded again and started at the current slot, once. With no show, it does nothing.
- **R16** (ruling 8) `pause()` sends one pause. `stop()` sends one stop, arms at 0 and reports index 0, so the next Play starts track 1. Neither does anything with no show.
- **R17** (ruling 8) `next()` and `prev()` move by one slot with `seek(track=slot)`, report the new index at once, and keep playing or paused as it was. They do nothing on the last and first slot, with no show, and after the end. Armed, they only move the armed slot.
- **R18** With today's button code unchanged: Rewind on track 1 restarts it. FFwd on the last track stops the room and the box shows the show as ended; Play then starts it from track 1.
- **R19** (ruling 8) `fseek(jump)` reads the position and length fresh and seeks to `position + jump`, not below 0. At or past the end of the track it goes to the next slot; on the last slot it does nothing. An unreadable position counts as no seek; an unreadable length means no upper limit. Armed, ended or with no show it sends nothing. Every call lasts at least `sleeptime` (2 s) including its network time, so a held button steps once per 2 s.
- **R20** (ruling 6) `_set_property("volume", x)` and `set_audio_device` send nothing. Volume is read when the player is built and then on every fifth poll, from the room itself, not its group. A failed read keeps the last value.
- **R21** (ruling 10) Every call but `insert_tape` logs an error and returns; it does not raise. Log lines and the errors `sonos.py` raises give a file's name only, never a full address.

**Threads, order and time limits**
- **R22** (ruling 8) Three kinds of thread call the speaker: button and menu threads, the poller, and the search and header threads. The screen loop and the observers never do. One re-entrant lock orders commands: a second command waits for the first. The poller never holds that lock while it waits for the network, so a slow poll cannot delay a button. Observers are called with no lock held.
- **R23** (ruling 8) `soco.config.REQUEST_TIMEOUT` is 5 s, set once. It is global to SoCo, and only `sonos.py` uses SoCo; SoCo's own 20 s is never in force. Only adding to the queue passes its own limit, 10 s. No command but `fseek` sleeps. On a healthy network a press therefore costs at most five short requests: group, current track, then the command. `play_from_queue` is three (choose the queue, go to the slot, play); every other command is one, and `fseek` may read the track once more. A Play that has to load the show again costs a load on top. With the room unreachable a press gives up after one time-out (loading a show: after two) and makes no further request.
- **R24** (ruling 10) The target of every command and poll is `room.group.coordinator`, or the room itself when `group` is `None`, looked up each time (SoCo remembers it for 5 s). If the lookup fails for any reason but a time-out, the last known one is used. So buttons keep working when rooms are grouped or split.
  Before play, pause, stop, next, prev or fseek, the player reads the current track and decides whether the room still plays this show. It skips that read within 1 s of its own last command. The room plays *this show* when the file name at the end of the reported address matches a queued one (ignoring host and encoding). If the reported queue number matches that file, it is the slot; else the slot is found by name. No address means unknown, and is treated as this show. Anything else is a *takeover*. During a takeover pause, next, prev and fseek send nothing; stop sends nothing, arms at 0 and marks must reload; `play(wait=True)` loads the show again at its last slot (B1); `play(wait=False)`, used only when the menu closes, sends nothing.

## 6. Requirements: the poller

- **R25** (ruling 7) One daemon thread, started by the first successful `insert_tape`, polls every `poll_interval` until `close()`. It skips the speaker when no show is loaded. No error ends it; a run of failures logs once. A poll reads the transport state and the current track. Its result is thrown away when a command was running, or ran at any time between its start and its end, or ended less than 1 s before it began. Loading and stopping are commands, so they are never mistaken for the show's end.
- **R26** (rulings 7, 10; memo 5a) What a kept poll does. "Twice" means two kept polls in a row agree.

| Speaker says | Playing or paused before | Armed or ended before |
|---|---|---|
| a takeover that is playing, starting or paused; or `PLAYING` with no address | nothing changes, nothing is reported | same |
| `TRANSITIONING` | take the slot | nothing |
| `PLAYING` | take the slot; twice: report playing | twice: no longer armed, take the slot, report playing |
| `PAUSED_PLAYBACK` | take the slot; twice: report not playing | twice: report not playing |
| `STOPPED` or anything else, once | nothing (a short stop between tracks) | nothing |
| the same, twice | last slot, and the poll before these two had this show playing or starting: **the end**. Else: report not playing | report not playing |

  - Taking the slot calls the `playlist-pos` observers with the 0-based index, once per change. `STOPPED` never moves the slot, because a finished queue may jump back to track 1.
  - The end: `playlist-pos` becomes `None`, observers get `None` once, the player is armed at 0, and not playing is not reported. A show paused on its last track that later reads `STOPPED` has not ended.
  - Reports of playing or not playing repeat on every later agreeing poll, so one that was skipped (R27) is made good.

```mermaid
sequenceDiagram
    participant B as Button thread
    participant P as SonosPlayer
    participant L as Poller
    participant S as Speaker
    L->>S: read state and track
    B->>P: next()
    P->>S: seek(track)
    P-->>B: index reported at once
    S-->>L: old answer
    Note over L: a command ran, answer dropped
    L->>S: read again 1 s or more later
```

- **R27** (memo 5a) `follow_player(player)` registers a `play_state_observer` on a `SonosPlayer` and does nothing for a jack player, which has no such member. It is tested with both. The observer calls `follow_play_state(config, playing, busy, now)` with `busy = not free_event.is_set()`, and sets `playstate_event` when it returns `True`. Busy (a button or the menu is in use): nothing changes. Not playing changes only `PLAYING` to `PAUSED` and sets `PAUSED_AT`. Playing changes any other state to `PLAYING`. It never sends anything to the speaker. So a pause in the Sonos app shows within about 3 s, and one press of Play/Pause resumes. After a press, the next polls put right any mismatch.

## 7. Requirements: state, sleep, packaging, docs

- **R28** (ruling 6) The jack keeps its own saved volume. `load_saved_state` keeps `jack_volume(loaded_state)` straight after reading the file; before that, or when the file is unreadable, it is `100.0`. `save_state` writes `state_to_save(...)`. On Sonos the number in `etree_state.json` is therefore the same after any number of starts, saves and speaker changes, and the jack gets it back when it is next used, including after a not-found start. On the jack, what is saved is unchanged.
- **R29** (ruling 9) `get_prop("audio-device")` is `"null"`, which makes the existing test in `event_loop` skip the hour-paused workaround and go on to its screen-sleep branch. `event_loop` is not edited.
- **R30** (ruling 1) `controls.state.get_current()` works unedited with a `SonosPlayer`: before a load, while playing, on the last track and after the end.
- **R31** (memo 6a) Opening the menu pauses the room when a show is playing, as today, so Shutdown and Restart leave it paused. Nothing is sent to the room when the program starts or exits.
- **R32** (ruling 11) The only other `livemusic.py` edits are the import, the calls to `start_player` and `follow_player`, the two messages (R7, R14) and the saved volume (R28). Two observers matter on Sonos: today's `on_track_event` (`playlist-pos`), unchanged and registered on either player, and the play-state one from `follow_player`. Every player member that `livemusic.py` uses at import outside those two functions exists on both players: `property_observer` and `event_callback`. The 78 RPM module is not touched and keeps using mpv.
- **R33** (ruling 12) `soco==0.33.0` is in `install_requires` and in `requirements.txt`.
- **R34** `docs/Trixie Setup.md` has "Playing on Sonos": `~/tm-env/bin/pip install soco==0.33.0`; the Speaker menu; the fallback and its message; loading a show replaces the room's queue and turns shuffle and repeat off; volume is set in the Sonos app; the Pi and Sonos must be on the same network; set breaks are skipped; Plex shows and shows on the box's own disk do not play there, and the screen says `No Audio`.

**What tests cannot show for R27-R32.** Importing `livemusic.py` runs the program, so tests run its functions one at a time and never the start-up as a whole. These parts rest on the owner's checks, with code review before them:
- The order of the start-up steps, and that they call `start_player` and `follow_player` (R27, R32): H2 (Sonos), H4 (jack), H5 (not found).
- R27 on the real screen: H3, part 6. R28, the jack's usual volume after Sonos: H4.
- R29's hour-long pause and R31's Shutdown and Restart have no owner check. Their values and calls are tested; the unedited code that uses them is read in code review.
- R30 rests on tests alone.

**Only a real speaker can settle** (owner checks; each is covered by fakes up to the speaker's door)
- H1: rooms answer the search within about 10 s.
- H2: the room accepts the queued addresses, follows archive.org's redirect, and plays. Titles follow.
- H3: presses land within about 2 s; holds step evenly; the states Sonos reports between tracks and at the end match R26; a skip and a pause in the Sonos app reach the screen.
- H4: the jack sounds as before. H5: the message is readable on the screen.
- H6: FLAC is shown in the Sonos app, and the show starts within about 10 s. That covers up to 6 s of header reading plus one request per track.

**Where the brief's validation bullets land**: room list and sort R3, R4; saved name found or not R7; load clears and queues R13; format choice R10-R12; play, pause, stop then play, next, prev R15-R17; seek clamping R19; poll index and `None` at the end R25, R26; volume writes R20.

## 8. Decisions beyond the brief (for the owner)

- **B1. The room is playing something else and you press a button on the box.** Ruling 10 says do not fight back; it does not say what a press means. Recommendation and default: Pause, Stop, skip and seek leave the other music alone. A Play press loads the show again at the track it had reached and plays it, replacing the queue. Closing the menu never does. The box may still say "playing" when the takeover happens, so it can take two presses.
- **B2. The saved room was not found, the box is on the jack, and you choose that same room in the menu.** Ruling 2 restarts only for an entry "different from the current one", so read literally nothing would happen. Recommendation and default: restart and look for it again.
- **B3. Plex shows on Sonos.** The brief does not mention Plex. A Plex address contains your Plex access key, and the speaker needs the address to play, so the key would sit in that room's queue, where any device on your home network could read it. Recommendation and default: Plex shows do not play on Sonos; they still play on the jack. The alternative is to let them play and accept that the key can be read.
  What you would see when a show cannot play on Sonos (Plex, only on the box's own disk, or no file Sonos can use): the play symbol, then `No Audio` for about 2 s, then the screen goes back to the show loaded before, which carries on if it was playing. The box already says `No Audio` for a date with no usable recording. One exception: if holding Play/Pause (random show) lands on such a show, the current show stops and there is no message; Play starts it again from track 1.

## 9. Out of scope (each absent from the diff)

- Any change to `timemachine/controls.py`, `Archivary.py`, `m78rpm.py`, `serve_options.py`, `test/conftest.py` or `DEVELOP.md`.
- `requirements.lock.txt`. Only `timemachine/bin/update.sh` reads it. That script installs the upstream program, not this repo, and the Trixie setup does not use it (`docs/Trixie Setup.md`: "Not yet adapted"). Sonos reaches the Pi by H1's steps.
- Any SoCo event subscription (`.subscribe(`), subnet scan (`allow_network_scan`) or web server.
- Any write to a speaker's volume or mute, or any change to its grouping.
- Showing on screen that the room was taken over.
- Any change to menu drawing (`_render_menu`, `_select_with_year_knob`) or to `event_loop`.
- Any change to what mpv is told, or to `GDPlayer` beyond `extract_urls`.
- Stopping or looking at the room when the box starts after a power loss.

## 10. Assumptions and trade-offs

- **A view of the tape, not an index table.** The screen code looks up titles by queue index in `player.tape.tracks()`. Hiding unsent tracks there keeps the index and the title equal by construction and leaves `controls.py` alone. Cost: `player.tape` is not the same object as the archive's tape; nothing compares them.
- **Throwing polls away, not locking.** A lock shared with the poller would be simpler, but a poll stuck for 5 s would hold up a button.
- **Two agreeing polls.** One poll would be faster but could end a show at a gap between tracks. Cost: the end, and a pause from the app, show up to about 3 s late.
- **One add per track.** SoCo can add 16 at once, but with hand-built descriptions. Single adds are the widely used form. H6 shows whether a long show needs the faster one.
- A stop (not a pause) made elsewhere on the last track looks the same as the end and is shown as the end.
- If someone edits the queue in the Sonos app, titles still follow by file name; next and previous use this show's own numbering and may be off until the show is loaded again.

## 11. Test data

- Headers: 16/44.1, 24/48, 24/44.1 pass; 24/96, 16/88.2, 32/48, `ID3`, empty, 20 bytes, time-out, HTTP error fail.
- Shows: all `Flac`; all `24bit Flac`; mixed labels with both passing, and with the second failing; one track lacking lossless; stream-only with lossless in the saved list; `Shorten` only; a break in the middle; every track `file://`; a `PlexTape` whose file addresses hold a made-up key, which must appear in no request, queue or log line; a `meta_path` of `None`; MP3 beside Ogg; names with spaces, `#`, `%` and non-ASCII letters.
- Rooms: none; three in mixed case; a duplicate name; `discover` that returns `None`, raises, hangs, or finds the room on the third try; `soco` missing.
- Playing: a skip in the app; a one-poll stop between tracks; the end of the last track; a pause and a play in the app; a takeover and its return; a command during a poll; a speaker that times out; a coordinator that changes; a failed add in the middle of a load.

## 12. Validation plan (`validation/plan.json`)

- **V1** (agent-run, no server): `v1-sonos-tests-pass.py` runs all of `test/` and judges the JUnit XML. It holds only if pytest exits 0, nothing fails, errors or is skipped (apart from `test_archivary.py`), no test tries to use the network (`no_network.py` blocks and records it), and each of the 20 behaviours behind the brief's validation bullets has a passing test in `test_sonos.py`. Tests are tied to behaviours by name; the rule is in the script's header and in `PLAN.md`. V1 reads names and results, so whether a test proves its name is for the code review.
- Before the build V1 fails with `V1: no test from test/test_sonos.py passed`. It took 1.5 to 7.3 s there; the limit is 90 s.
- V1's planted pass, `v1-planted-pass.xml`, is `synthetic`: `test_sonos.py` has no output at the base. It is a real pytest run of 7669dfe's tests plus empty tests with the right names, with `hostname` set to `localhost`.
- V1 passes pytest only a short list of environment variables, so no session value or secret reaches the tests, and removes its temporary folder when it ends.
- **H1-H6** (owner, on the box, after Close has pushed `build/sonos` and before the pull request is merged): the brief's six checks with their steps. H1 holds the commands to deploy the build and to go back.

</CRITICAL>
