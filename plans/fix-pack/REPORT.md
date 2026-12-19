# REPORT: fix-pack (Standard, seven fixes from unit 1)

## Built
- Jack skip: a skip no longer restarts the new track after 5 seconds.
- Startup: the box waits up to 3 s for the saved date's details, so the first Dial shows the venue.
- ALL BANDS: one histogram for all bands that stays put. A date with several bands says `2 BANDS`, and Select opens a band list (S24).
- Wallpaper: dots on the edge of the `roses` and `flash` tile are drawn whole.
- Sonos: titles come from the list the player really plays, so a set break no longer puts them one behind. Holding FFwd or Rewind moves the position.
- Docs: `ARCHITECTURE.md`, `UI.md`, `CODEMAP.md`, `IMPLEMENTATION.md`. Tests: new `test/test_fix_pack.py`; reference pictures S04g, S04h, S24a added, S20b replaced (owner: Yes).

## Decisions made
- D-635 to D-637 as in the spec and `agents/IMPLEMENTATION.md`.
- The startup wait holds only on Loading or Collecting (28): a show list landing during a notice left the box on Loading for good. Found after the code review; fixed and tested.
- After a hold names the new track to a slow room, the room gets 4 s more to catch up (30): otherwise a long hold skipped one track too many. Found while adding tests; fixed and tested.
- Sonos hold: whole seconds (15), as the room takes no fractions; the player keeps its own pause times (16) and reads the track's length once per hold (18), to spare the room and the disk; an unknown track logs `position unknown` (17), so every step leaves a line.
- Speaker switch: the mapped track is set with the new titles (20), so title and track change together.
- Leaving Loading, or a new load, ends the startup wait (23), so an old wait cannot act later.
- Two bands: Select on a Dial still turning opens the list too, and a band with no tape count shows `1 TAPE` (26), so the list never stalls. S04g and S04h both show the combined footer (27), as the box does.
- Tests: own art fixture (14); existing tests changed only where they pinned old behaviour or needed the new setup (19, 21, 22, 24, 25). S20b replaced (29): the old picture had cut dots saved in it.
- No redo after a denial. Two of the validator's ways to wait for the final run were denied (auto mode; the kill-by-name rule) and not retried. One recursive scratch delete was refused and not retried. A hook timed out now and then; each identical call was sent once more.

## Open findings
- Older than this build, not changed: after a speaker switch, a song title that occurs twice in a show resumes at its first place (`app.py`, `map_track`). Fix: map the second occurrence to the second.
- Not proven on real hardware: the new jack skip while paused, and all Sonos timing (tests use a simulated player and room).
- Sonos, slow rooms: after a long hold the screen may show the previous song for about 2 s; a room more than 4 s behind can still skip one track too many; going back to the old track in the Sonos app within 4 s of a hold is taken for a slow room; a pause made in the Sonos app during a hold is not seen.
- Rewind held past 0:00, then FFwd at once on a slow room, starts from 0:00.
- If the show list refreshes during the startup wait, "Venue unknown" can show briefly until it is read again.
- A comment in `test/test_fix_pack.py` (about line 1934) says the 1 s room lands at 3.2 s; it lands at 1.0 s. The test is right. Left so that the validated code stays unchanged.

## Brief's list
1. Jack jump. Before: set `playlist-pos`, wait 5 s, seek to 0, play. After: set `playlist-pos` only. A jump to the current track is one seek to 0:00. A paused box stays paused.
2. The wait ends when the saved date's details are read, or after 3.0 s. Details that arrive later redraw the Dial once it is settled on that date; nothing else redraws on them.
3. Footer: first to last year over all loaded bands, the same for every date. A bar counts shows, so a two-band date counts 2. Color `theme.NEUTRAL[1]`, (244, 244, 236); the current year is amber. Used when more than one band is loaded.
4. S24: one row per band with its tape count, then BACK. The highlight starts on the band the Dial shows. Select plays that band; BACK returns to the Dial. Dates for H3, from archive.org on 2026-12-19: **2023-06-04** (King Gizzard, Joe Russo's Almost Dead) and **2021-09-24** (Billy Strings, Joe Russo's Almost Dead). Without Joe Russo's Almost Dead on the box: 2019-11-09 (Billy Strings, Dead & Company).
5. Cut dots on the 124x112 tile: (0,56), (93,0) and (31,0) were halves; dot pixels went from 60 to 84. Mean difference to the design before and after (limit 2.0): `roses` 0.0 to 0.1149, `flash` 0.0 to 0.1565, `eras.png` 0.0 to 0.0, `records.png` 0.0 to 0.0189.
6. Titles come from the player when a show starts (`_do_play`), on a speaker switch (`_do_switch`) and on the screen's `switched` message. Boot reads `TRACK_NUM` from the state file but plays nothing from it; only the date and volumes are used. The classic screen's restore was not checked.
7. Causes: the screen sent 30.0 and -15.0, which the time format refused, so no hold within a track reached the room; steps were dropped silently while the room lagged; a hold over a track's end dropped the steps after it. INFO lines: `skipped, no show`, `skipped, taken`, `deferred, room behind`, `skipped, position unknown`, `skipped, last track`, `failed`. DEBUG: `moved`, `ahead of room`.
8. H4, on the Pi, 20 s each, then the box starts again (tried on the Mac without a panel):
   `cd ~/gizzstream && sudo systemctl stop timemachine && ~/tm-env/bin/python -c "from tools import pi_bench as b; e=b.load_engine(); d=b.open_display(False, b.screen_wants_bgr(b.parse_args([]))); [setattr(b, 'COLLECTION', c) or b.play_scene(e, d, n, e.theme.band(c)[2], 90, 20) for n, c in (('roses', 'GratefulDead'), ('flash', 'BillyStrings'))]"; sudo systemctl start timemachine`
