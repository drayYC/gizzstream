# Brief: sonos

size: standard
build-type: feature
prompt-token-budget: 50M

## Why

Both households that will have a Time Machine use Sonos. Today the box can only play
through the Pi's headphone jack (mpv). This build lets the owner pick a Sonos room from the
box's menu, and then the knobs and buttons play and control the show on that room. The
headphone jack stays available as "This box".

## Facts about the repo (read at `main` = 7669dfe)

- `timemachine/GD.py:90` `GDPlayer(MPV)` is the only player. `livemusic.py:1128` creates it
  at module level (`player = GD.GDPlayer()`), then registers
  `@player.property_observer("playlist-pos")` (`livemusic.py:1134`; a `None` value means the
  tape ended) and `@player.event_callback("file-loaded")` (`livemusic.py:1147`).
- What the rest of the program uses of the player (from `livemusic.py` and `controls.py`):
  `insert_tape`, `play(wait=...)`, `pause()`, `stop()`, `next()`, `prev()`, `fseek(seconds)`,
  `playlist` (its `len`), `tape`, `get_prop`/`_get_property` for `volume`, `playlist-pos`,
  `audio-device`; `_set_property` for `volume` and `audio-device`; `wait_for_property`;
  `set_audio_device`.
- `GDPlayer.extract_urls(tape)` (`GD.py:137`) picks one URL per track from
  `tape._playable_formats`, which is `["Ogg Vorbis", "VBR MP3", "MP3"]` unless
  `PLAY_LOSSLESS` (`Archivary.py:502-505`). It uses nothing from `self`.
- `GDPlayer.__init__` runs `sudo service pulseaudio stop` via `set_audio_device`
  (`GD.py:115-127`).
- `livemusic.py:398-400` raises mpv volume to at least 100 on a random-show long press;
  `livemusic.py:171` and `:258` restore a saved volume.
- `livemusic.py:826-833`: after an hour paused, it sets mpv `audio-device` to `null` and
  waits for it (an ALSA workaround).
- Rewind/FFwd press = previous/next track; hold = `fseek(-15)` / `fseek(30)` in a loop
  (`livemusic.py:455-500`).
- Options live in `~/.timemachine_options.txt` (JSON) via `config.default_options()`,
  `config.load_options()` and `config.save_options()` (`config.py:67-160`).
- The Month-knob menu is `run_month_menu` (`livemusic.py:~1000`) with entries Cancel,
  Artist, Update code, Shutdown, Restart, Info. The Artist entry saves an option and
  restarts the program with `os.execv` (`restart_with_collections`).
- `livemusic.py` runs the program at import, so tests cannot import it (test-harness
  report). The harness in `test/conftest.py` fakes hardware and `mpv`.
- SoCo 0.33.0 is the current release on PyPI (requires Python >= 3.6); it imports on
  Python 3.13 and has `discover`, `add_uri_to_queue`, `play_from_queue`, `clear_queue`,
  `next`, `previous`, `seek`, `get_current_track_info`, `get_current_transport_info`,
  `group`, `player_name`.

## Rulings (settled; not memo choices)

1. A new module `timemachine/sonos.py` holds a `SonosPlayer` that offers the player
   interface listed above, so `livemusic.py` and `controls.py` use it unchanged wherever
   possible. `GDPlayer`'s behaviour does not change. (GZ-D-004)
2. Speaker choice is a new option `SONOS_SPEAKER` (a Sonos room name; empty string means
   "This box"). Default empty. It is chosen from a new **Speaker** entry in the Month-knob
   menu, placed right after Artist: `Cancel`, `This box`, then every Sonos room found on the
   network, sorted by name. While searching, the screen says `Searching...`. Choosing an
   entry different from the current one saves the option and restarts the program the same
   way Artist does. If no rooms are found, the list is just `Cancel` and `This box`.
3. At startup, with `SONOS_SPEAKER` set, the box looks for that room (timeout about 10 s).
   Found: it uses `SonosPlayer` on that room's group coordinator. Not found: it uses the
   normal mpv player and shows `Sonos <room> not found` for a few seconds. It never blocks
   startup indefinitely.
4. Loading a show onto Sonos **replaces that room's Sonos queue** with the show's tracks,
   as any Sonos source does. This is accepted.
5. Track format for Sonos: lossless when Sonos can play it, else MP3. Per tape, if
   every track has a `Flac` file, read the first track's FLAC STREAMINFO with one small
   HTTP Range request (the first few hundred bytes). If its sample rate is 48000 Hz or
   less and its bit depth 24 or less (the Sonos S2 limit), queue the `Flac` files.
   Otherwise, or if that request fails or times out (about 3 s), use `VBR MP3`, then
   `MP3`, then `Ogg Vorbis`. `Shorten` is never sent to Sonos. `PLAY_LOSSLESS` does not
   affect Sonos. The URL list for a tape is built by one function shared with
   `GDPlayer.extract_urls` (moving it to module level in `GD.py` is allowed; the method
   stays and gives the same result for mpv). URLs are queued as archive.org gives them.
   Some archive.org collections (many Grateful Dead soundboards) are stream-only and
   have no downloadable `Flac`; those fall back to MP3, which is expected. (GZ-D-005)
6. The box never changes the Sonos volume. Volume reads return the room's volume; volume
   writes are ignored for Sonos. Volume is the Sonos app's job.
7. Track changes on Sonos are noticed by polling the speaker about once a second while a
   tape is loaded, and reported to the `playlist-pos` observers with a 0-based index, and
   `None` when the last track finishes. No SoCo event subscription.
8. Buttons on Sonos behave as they do now: press Rewind/FFwd = previous/next track;
   hold = seek -15 s / +30 s within the track (clamped to the track; past the end goes to
   the next track); Stop then Play restarts the show from track 1; Play/Pause toggles.
   Each should reach the speaker within about 2 s.
9. The hour-paused `audio-device` workaround (`livemusic.py:826-833`) does not run against
   Sonos. The screen still sleeps as it does now.
10. If someone takes the room over from the Sonos app (plays something else), the box must
    not crash or fight back. Detecting it and showing it on screen is out of scope.
11. Testable logic (finding rooms, building the menu list, matching a saved name, the
    player's state, polling, seek clamping) lives in `sonos.py` and takes the SoCo
    discovery function and speaker objects as arguments, so tests use fakes and never touch
    the network. `livemusic.py` keeps only the wiring.
12. `soco==0.33.0` is added to `setup.py` `install_requires` and `requirements.txt`.
13. No other behaviour changes. The display redesign is a separate build; the Speaker menu
    uses the existing menu code as is.

## Owner setup before the build

- `~/.venvs/gizzstream/bin/pip install soco==0.33.0` (test venv on the Mac).

## Work (paths the build may touch)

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

`docs/Trixie Setup.md` gets a "Playing on Sonos" section: installing `soco` into
`~/tm-env`, the Speaker menu, the not-found fallback, the queue and volume rulings, and
that the Pi and the Sonos system must be on the same network.

## Validation

- Agent-run: pytest over `test/` with the existing harness, read from JUnit XML (as in
  `plans/test-harness/validation/`), passing only if the new `test/test_sonos.py` tests
  ran and nothing failed. Cover at least: room list and sort with `This box` first; saved
  name found / not found (fallback); `insert_tape` clears the queue and queues one URL per
  track; the ruling-5 format choice (FLAC 16/44.1 and 24/48 accepted, 24/96 rejected,
  failed header read falls back to MP3, Shorten never sent), from fake headers; play, pause, stop-then-play from track 1, next, prev;
  seek clamping; poll reports index changes 0-based and `None` at the end; volume writes
  do not reach the speaker.
- Owner-run (human) checks on the box, after the owner deploys the build branch to the Pi
  (`cd ~/gizzstream && git fetch && git checkout build/sonos && ~/tm-env/bin/pip install soco==0.33.0 && sudo systemctl restart timemachine`):
  - H1: the Speaker menu lists the household's Sonos rooms within about 10 s.
  - H2: choosing a room restarts the box; a chosen show plays on that room, and the screen's
    track title changes when the track changes.
  - H3: Play/Pause, Stop then Play, FFwd/Rewind press and hold all act on the Sonos room;
    skipping a track in the Sonos app updates the box's track title.
  - H4: choosing `This box` plays through the headphone jack as before.
  - H6: a King Gizzard show with 16/44.1 or 24/48 FLAC plays as FLAC (the Sonos app's
    track info shows FLAC) and starts within about 10 s.
  - H5: with `SONOS_SPEAKER` set to a name that does not exist, the box starts on the jack
    and shows the not-found message.

## Brief's list (answer each in REPORT.md, in this order)

1. Which player calls `SonosPlayer` implements, and any it implements as a no-op and why.
2. Any change made to `GD.py`, and evidence that mpv playback is unaffected.
3. How room discovery and the startup lookup behave on timeout, and the timeouts chosen.
4. Which format was chosen for each show tried during the build, and any archive.org
   URL or format that Sonos may reject, as far as the code can tell.
5. What happens on the box if the room is taken over from the Sonos app.
6. Exact Pi commands to deploy this build and to return to `main` afterwards.
