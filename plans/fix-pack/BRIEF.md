# Brief: fix-pack

size: standard
build-type: fix
prompt-token-budget: 100M

## Why

Seven bugs the owner found on unit 1 while testing on Dec 17. He chose every fix below from a
recommendation, so the behaviour is settled. Two of them matter for the gift (unit 2 goes to a
relative who will use the headphone jack and won't know any workarounds): the jack skip restart
(1) and the Sonos track count after a set break (6). The rest are polish.

1. **Jack: a skip restarts the new track.** FFwd on the headphone jack starts the next track,
   plays about 3 s, then jumps back to 0:00 of that same track.
2. **"Venue unknown" at startup.** The first Dial after boot shows "Venue unknown" for the saved
   date, and keeps it until a knob is turned.
3. **ALL BANDS histogram jumps.** With ALL BANDS chosen, turning the Dial redraws the year
   histogram with the shown band's year span and color, so it jumps from date to date.
4. **Two bands on one date are hidden.** Nothing on the Dial says a date has shows by two bands.
5. **Roses wallpaper seam.** The `roses` scene (and Billy's `flash`) shows half and quarter dots
   along straight lines where the tile repeats.
6. **Sonos runs one track behind after a set break.** The box counts the set-break track that the
   room never gets, so after each break the box's track number, title and song-cue scene changes
   are one track behind what the room plays.
7. **Sonos hold FFwd does nothing.** Holding FFwd on Sonos often does not move the position,
   especially right after a skip. The owner has to seek in the Sonos app.

## Facts about the repo (read 2026-12-18 at main = stable = 0e3a267, after art-packs PR 17)

A line number that has moved is a fact to correct, not a stop.

- **Jack jump (1).** The new UI's skip path: `states._flush_skip` emits `("jump_to", i)`;
  `App._do_jump_to` (`ui/app.py`) calls `PlayerAdapter.jump_to` (`ui/adapters.py:292`), which
  returns at the show's end (`at_end`, `:304`) and else calls `GD.GDPlayer.jump_to` (`GD.py:325`)
  -> `seek_to(index, 0.0)` (`GD.py:296`): when the track changes it sets `playlist-pos`, then
  `time.sleep(5)`, then `seek(0, reference="absolute")`. mpv starts the new track as soon as
  `playlist-pos` is set, so the seek back to 0 lands about 3 s into it. It also holds `ui-player`
  for 5 s per skip. The classic UI calls `seek_to` itself (livemusic.py) and is not part of this.
- **Startup Dial (2).** `Controller.on_loaded` (`ui/states.py:290`) enters `dial` and posts it at
  once. `_post_dial` (`:617`) gets the venue from `App.lookup` (`ui/app.py:255`), which returns ""
  and queues `("facts", iso)` on `ui-player` when the date is not read yet. When the facts arrive,
  `on_facts` (`states.py:1500`) redraws only THIS DAY. `screens.dial` (`ui/screens.py:321`) draws
  "Venue unknown" for an empty venue on a settled date that has a show.
- **Histogram (3).** `screens.dial` footer `years` (about `:393`): span `theme.year_range(
  s.collection)` (the SHOWN band's years) else min/max of `year_counts`; bar color `acc` of the
  shown band; current year AMBER. `year_counts` comes from `adapters.Snapshot.year_counts`
  (`ui/adapters.py:52`), which counts DATES per year over every loaded band, not shows.
- **Two bands (4).** `Snapshot.artists[iso]` lists the bands of a date; `DateModel.shownum` picks
  one; `App._pick` (`app.py`) plays that band's best tape. `screens.dial` draws `"{n} TAPES"` top
  right (about `:337`) from `Snapshot.tapes[iso]`, which counts every band's tapes together. Day
  press (`_dial_day`, `states.py:676`) steps through shows including the other band's on the same
  date. Menu list screens use `menus.RowView` rows drawn by `screens.main_menu` (S10, S22).
- **Wallpaper (5).** `scenes._Wallpaper.setup` (`ui/scenes.py:1308`): motifs are pasted with a
  wrap loop over the tile's edges (`:1328`), but the small dot between motifs (`:1323-1324`) is
  drawn once, and several dots sit exactly on an edge (x = 0 or y = 0 after the `%`), so the tiled
  sheet shows half dots at every seam. Used by `Flash` (`:1349`) and `Roses` (`:1356`).
- **Sonos track list (6).** `sonos.show_urls` (`sonos.py:275`) sends only tracks with a web file;
  a set break is a local silence file (`Archivary.py` "Set Break", `silence600.ogg`), so it is left
  out. `_TapeView` (`:417`) lists only the queued tracks so a slot equals a list place. BUT
  `App._do_play` (`app.py:682`) builds the screen's `Tape.titles` from `tape.tracks()` BEFORE the
  load, i.e. the full list with the set break. The player reports queue slots, the controller reads
  them as places in the full list: everything after a break is off by one. `App._do_switch`
  (`:788`) maps the track by title with `titles_of`/`map_track` (`:154`, `:162`) but keeps the old
  `Tape` titles on screen. `Controller.on_ended` and tour mode use `len(self.tape.titles)`.
- **Sonos hold FFwd (7).** The gizz hold sends `("seek", delta)` (`states._seek`) ->
  `App._do_seek` (`app.py:738`) -> `SonosPlayer.fseek(delta, 0)` -> `_fseek` (`sonos.py:1094`).
  While the skip trust window is open (`SKIP_TRUST_SECONDS = 4.0`, `_window_open` `:617`, opened by
  every track seek including `_fseek`'s own move to the next track) `_fseek` returns WITHOUT
  seeking unless the room already reports `_sent_slot`, and a hold that crosses a track end opens a
  new window. `_look` (`:728`) does not judge the slot within 1 s of the player's own last command.
  `coordinator.seek(position=...)` errors are not logged by `_fseek` itself. The exact cause of the
  owner's case is NOT established.

## Rulings

1. **Jack skip.** The new UI's jump on the jack sets `playlist-pos` to the target and returns: no
   sleep, no seek afterwards. A jump to the track already playing seeks to 0:00 (absolute) instead.
   Pause state is kept (a paused box stays paused on the new track). Do this in
   `ui/adapters.py` (`PlayerAdapter.jump_to`), not in `GD.py`. `GD.py` and the classic UI unchanged.
2. **Startup Dial.** After the archive loads, the Collecting screen stays until the saved date's
   facts are read or 3 s pass, whichever is first; then the Dial opens. And whenever facts arrive
   for the date the Dial is showing (settled), the Dial redraws with the venue (`on_facts`), so a
   late read never leaves "Venue unknown" standing. A date with no venue in the archive still says
   "Venue unknown".
3. **One histogram for ALL BANDS.** When the Dial's snapshot holds more than one band, the year
   footer is combined: span = first to last year over all loaded bands' shows, fixed for every
   date; each bar = number of SHOWS that year (a date with two bands counts 2), summed over all
   bands; one neutral bar color (the ALL BANDS accent from `theme.NEUTRAL`, as its menu row uses);
   the current year still AMBER. With one band the footer is exactly as today (reference S04/S15
   unchanged).
4. **"2 BANDS".** On a date with shows by two or more bands, the top right of the Dial reads
   `N BANDS` (MUTE, where `N TAPES` sits) instead of the tape count. Select on such a date opens a
   short pick list (new screen S24, drawn like the S22 THIS DAY list): one row per band, band
   screen name as the row name, `N TAPES`/`1 TAPE` of that band on that date as the value, then
   BACK. The highlight starts on the band the Dial shows. Select on a band row plays that band's
   best tape for the date (as Select does today); BACK returns to the Dial unchanged. A date with
   one band behaves exactly as today. Day press unchanged.
5. **Wallpaper seam.** The small dots are drawn with the same wrap loop as the motifs, so the
   tiled sheet has no cut dots. Nothing else in the scenes changes. The design references under
   `plans/viz-scenes/design/` are NOT edited; the existing strip comparisons must still pass at
   their current limits (if one cannot, stop and report).
6. **Sonos track list.** The track list the screen uses is always the player's own list: after a
   load (`_do_play`) and after a speaker switch (`_do_switch`), `Tape.titles` comes from
   `titles_of(adapter.player)` (on Sonos, the queued tracks only; on the jack, unchanged). Track
   numbers, titles, the show's end, tour mode and song-cue scene changes then follow the room.
   The jack is unchanged. A saved `TRACK_NUM` is the place in the list of the output that saved
   it; if the box restores a show onto the other output at boot, map it by title as `_do_switch`
   does (check whether that path exists and report).
7. **Sonos hold FFwd.** First reproduce it in tests with the fake room (hold right after a skip;
   hold across a track end; a room that lags 1-3 s; a room whose seek raises). Required behaviour:
   holding FFwd (or Rewind) on Sonos moves the room's position on every step once the room reports
   the track the box sent, and at most 2 s after a skip it acts even if the room has not caught up
   yet, seeking within the track the box sent; a hold that crosses a track end moves to the next
   track and keeps seeking there; no seek is ever silently dropped without one log line
   `sonos fseek: <outcome>` (INFO for skipped/failed, never an address). Any seek error is logged
   with `_describe`. Quick skips keep the 4 s trust window as it is (`_step`, `_jump`).
8. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file change
   is made once with Edit or Write and reported; any other denial is final: stop and report).
   Never try a denied step a third way. Note each one under `## Mason friction`.

No other behaviour changes. Classic UI and `GD.py` unchanged.

## Owner setup before the build

None. `main` = `stable` = 0e3a267. Nothing by hand on git on the Mac (`start.sh` returns to `main`).

## Work (paths the build may touch)

release: timemachine/ui/
release: timemachine/sonos.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_fix_pack.py

New references go in `test/reference/ui/screens/` and `test/ui_samples.py`: S04g-dial-all-bands
(combined footer), S04h-dial-two-bands (`2 BANDS`), S24a-band-pick. No existing reference changes.

## Validation

- **Close limit.** The whole suite ran well over 190 s at art-packs (4903 tests), so the spec
  carries `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. Passes only
  if `test/test_fix_pack.py` ran and nothing failed (planted pass from base output: the jack jump
  test must fail on `main`). Cover each ruling, through the app's message path where there is one:
  jack jump sends one `playlist-pos` and no seek (fake mpv, fake clock: no 5 s wait); Collecting
  holds until facts or 3 s, late facts redraw the Dial; combined footer span/counts/color and the
  single-band footer unchanged; `2 BANDS` + S24 pick + BACK; wallpaper tile has no dot pixels cut
  at x = 0 / y = 0 edges (compare the tile wrapped by half a tile with itself); Sonos show with a
  set break: titles = queued tracks, track 5 after the break shows the room's title, end and tour
  fire on the room's last track, switch jack <-> Sonos keeps the same song; hold FFwd cases from
  ruling 7. New references match `render_screens.py`.
- **Owner-run (human) checks** on unit 1, on the build branch. Deploy:
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/fix-pack && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/fix-pack";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone | Sound on the jack | Sonos room |
  | --- | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | no | no | yes | no |
  | H2 | no | yes | no | no | no | no |
  | H3 | no | yes | no | no | no | no |
  | H4 | yes | yes | no | no | no | no |
  | H5 | no | yes | no | yes (Sonos app) | no | yes |
  | H6 | no | yes | no | yes (Sonos app) | no | yes |

  - **H1 (jack skip):** Speaker THIS BOX. Play a show, press FFwd once, listen 20 s: the new
    track plays on from 0:00 and never jumps back. Then 3 quick FFwd presses land 3 tracks on.
  - **H2 (startup venue):** Menu > Restart. The first Dial shows the saved date's venue, not
    "Venue unknown".
  - **H3 (ALL BANDS):** Menu > Artist > ALL BANDS. Turn Day and Year: the histogram stays put in
    one color, only the amber year moves. Go to a two-band date (REPORT.md names two real ones):
    top right says `2 BANDS`; Select shows the band list; pick the second band: it plays.
  - **H4 (wallpaper):** show the `roses` and `flash` scenes with the command REPORT.md gives
    (one line, over SSH): no half dots along straight lines.
  - **H5 (Sonos set break):** Speaker = the Sonos room. Play 1977-05-08, skip into the second
    set: the box's title matches the Sonos app's title on every track after the break.
  - **H6 (Sonos hold FFwd):** on Sonos, hold FFwd: the position moves in the Sonos app. Press
    FFwd once, then at once hold FFwd: within about 2 s it moves. Paste
    `sudo journalctl -u timemachine -b | grep "sonos fseek" | tail -5` if anything looks off.
  - Merge (merge commit) only when Close's last line says `pr: <url> ready`. Then
    `git push origin origin/main:stable`, set `UPDATE_BRANCH` back to `stable`,
    `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. The jack jump before and after, and how a jump to the current track and a paused box behave.
2. How the Collecting hold ends (facts, 3 s) and every place the Dial now redraws on facts.
3. The combined footer: span, what a bar counts, the color value; when it is used.
4. S24: rows, highlight start, what Select and BACK do; two real two-band dates for H3.
5. Which wallpaper dots were cut, and the strip comparison numbers before and after.
6. Every place the screen's titles now come from the player, and what boot restore does with a
   `TRACK_NUM` saved on the other output.
7. The cause(s) of the Sonos hold-FFwd failure found by the tests, and each `sonos fseek:` outcome.
8. The one-line command for H4.
