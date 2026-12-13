1. Changes (sonos, Standard, feature): new `timemachine/sonos.py` finds rooms, picks FLAC or MP3, and plays and controls the show; `livemusic.py` gets the Speaker menu entry, the player choice at startup and the not-found message; `GD.py`'s URL code becomes a shared function with the same result for the jack; plus the `SONOS_SPEAKER` option, `soco==0.33.0`, tests and a Trixie doc section. `controls.py` and `Archivary.py` do not change.
2. release: `timemachine/sonos.py`, `timemachine/GD.py`, `timemachine/livemusic.py`, `timemachine/config.py`, `setup.py`, `requirements.txt`, `test/`, `docs/Trixie Setup.md`
ungated: none
3. Validation: 1 agent-run check and 6 human checks (H1 to H6, yours, on the Pi after Close and before the merge). dry run: run by the session
```
VALIDATION dry-run sonos
verdict: CLEAN
run: 20261213T063114Z-dry-1d06d3 ended 2026-12-13T06:31:18.093Z
pin: 4e60d74762317678588cf7d64b23a490f1b69b69a5707f8282e0fa4395f85611
code: head 7669dfe37781 clean false
counts: AS-EXPECTED 1, HUMAN 6
not passing: [HUMAN] H1 The Speaker menu lists the household's Sonos rooms
not passing: [HUMAN] H2 Choosing a room plays the show there, and the screen follows the tracks
not passing: [HUMAN] H3 The buttons control the room, and the Sonos app's changes reach the screen
not passing: [HUMAN] H4 This box plays through the headphone jack as before
not passing: [HUMAN] H5 A room that does not exist falls back to the jack with a message
not passing: [HUMAN] H6 A King Gizzard show with lossless files plays as FLAC and starts quickly
planted passes: 1 (1 synthetic)
```
4. Memo decisions: 1a lossless files found from the saved list; 2b wait up to 6 s; 3a set breaks skipped; 4a shuffle and repeat turned off; 5a the box follows a pause in the app; 6a the room plays on after a power loss.
5. Open (approval accepts these defaults). B1, someone else is using the room: Pause, Stop, skip and seek leave their music alone; Play takes the room back and restarts your show at the track it had reached.
- B2, the saved room was not found and you pick it again: the box restarts and looks again.
- B3, Plex: Plex shows do not play on Sonos (the screen says `No Audio`), because the link would expose your Plex access key on your home network.
6. spec sha256: a72c1d6c83f29fb4387de32f332a338677718b99ab3b365d1f0424213b344d20, 244 lines
tokens: 18489703 prompt tokens so far (planning); budget 50000000 (37%)
7. `approve sonos a72c1d6c`

Send these, one message each, waiting for each reply:
1. `approve sonos a72c1d6c`
2. `/clear`
3. `build sonos`
