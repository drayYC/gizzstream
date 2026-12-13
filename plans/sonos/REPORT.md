# Report: sonos

## Built

The box can play through a Sonos room. The Month-knob menu has a Speaker entry; `This box` is the headphone jack, as before. Everything was tested on the Mac with a simulated speaker. Nothing has run on the Pi or a real Sonos speaker yet: that is H1 to H6, yours to do before the merge.

- `timemachine/sonos.py` (new): finds rooms, picks FLAC or MP3, plays and controls the show, and watches the room once a second.
- `timemachine/livemusic.py`: the Speaker menu, the player choice at startup, the not-found and `No Audio` messages, and the jack's own saved volume.
- `timemachine/GD.py`, `timemachine/config.py`, `setup.py`, `requirements.txt`: a shared address function, the `SONOS_SPEAKER` option and `soco==0.33.0`.
- `docs/Trixie Setup.md`: a section "Playing on Sonos".
- Tests: `test/test_sonos.py`, `test_sonos_buttons.py` and `test_sonos_extra.py`. All 443 tests pass.

## Decisions made

D-1 to D-62 (planning) and the full wording of these are in `AMENDMENTS.md`. Made during the build:

- D-63: `docs/` was released, because the gate cannot read a path with a space.
- D-64, D-65: a search keeps the rooms it saw, and skips a speaker whose name cannot be read, so one fault does not hide the rest.
- D-66, D-67: saved files get the usual archive.org address, and files not on the web are dropped before a format is chosen, so they cannot hide a playable one.
- D-68: errors are logged by type and code only, because their text can hold an address.
- D-69: closing the menu never reloads a show, so it cannot replace the room's queue.
- D-70, D-72: a failed connection is not tried again at once, and a reload reuses known addresses; both keep presses short.
- D-71, D-73, D-74, D-75: slow work runs without blocking buttons, and reports reach the screen in order.
- D-76, D-77: two polls must agree before the screen changes; volume is read every fifth poll. This is the spec read literally.
- D-78: an unusable saved volume becomes 100, because the jack needs a real number.
- D-79, D-80: the not-found message uses three lines, and `Loading` names the new speaker, to fit the screen and match Artist.
- D-81, D-83: late tests went into two new files, because the main test file had already passed its check.
- D-82, D-84: button tests run without threads so timing cannot affect them; the lock test uses real ones because nothing else proves it.

## Open findings

- The simulated speaker does not check the format of a seek position. Left because other tests check the exact text sent.
- `test_follow_player__observer_sends_nothing_to_the_room` cannot fail. It stays because it is harmless; a new test in `test_sonos_extra.py` proves the point.

## Brief's list

1. **Which player calls `SonosPlayer` implements, and any it implements as a no-op and why.** Working: `insert_tape`, `play`, `pause`, `stop`, `next`, `prev`, `fseek`, `get_prop`, `_get_property`, `property_observer` (track changes only), `tape`, `playlist`. No-ops: `_set_property` (volume is set in the Sonos app), `set_audio_device` (no sound card to choose), `wait_for_property` (nothing to wait for), `event_callback` (its only use writes a log line).
2. **Any change made to `GD.py`, and evidence that mpv playback is unaffected.** The body of `extract_urls` became a shared function that the player's method calls. Tests compare it with a copy of the old code on mixed shows and get the same result. Real sound from the jack is H4.
3. **How room discovery and the startup lookup behave on timeout, and the timeouts chosen.** Both stop after 10 s, retrying inside that time with at most 5 s per try. The menu then lists only Cancel and This box. Startup uses the jack, shows `Sonos <room> not found` for 4 s and keeps the saved name. Requests to a speaker get 5 s, adding a track 10 s, and reading FLAC headers 6 s in total.
4. **Which format was chosen for each show tried during the build, and any archive.org URL or format that Sonos may reject, as far as the code can tell.** No show was played. Headers of real shows were read during planning, and by the rules built:
   - FLAC, 16/44.1: kglw2022-10-05, kglw2022-10-21.BOOTS, KGATLW060918, KGATLW082319. FLAC, 24/48: kglw2022-10-22.ScheopsMK41.Flac24, kglw2022-10-26.mk41.
   - MP3, because the FLAC is 24/96: kglw2026-08-23.SBD, kglw2026-08-13.
   - Possible trouble: every archive.org address redirects once, and older (S1) speakers may not accept https. H2 settles both. Shorten is never sent.
5. **What happens on the box if the room is taken over from the Sonos app.** The box leaves the other music alone and its screen does not change. Pause, Stop, skip and seek do nothing to the room. Play takes the room back and restarts your show at the track it had reached, which may take two presses.
6. **Exact Pi commands to deploy this build and to return to `main` afterwards.** First note the current branch; it may be `trixie`, not `main`: `cd ~/gizzstream && git branch --show-current`.
   - Deploy: `cd ~/gizzstream && git fetch && git checkout build/sonos && ~/tm-env/bin/pip install soco==0.33.0 && sudo systemctl restart timemachine`
   - Return: choose This box in the Speaker menu, then `cd ~/gizzstream && git checkout main && sudo systemctl restart timemachine`. Use `trixie` instead of `main` if that is what you noted.
