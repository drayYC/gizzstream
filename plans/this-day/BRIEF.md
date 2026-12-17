# Brief: this-day

size: standard
build-type: feature
prompt-token-budget: 90M

## Why

Build 2 of the roadmap the owner agreed on Dec 16 ("this day + tour mode, small, reads the
existing show list"). Three things, all in the new screen (`UI: gizz`), all from the menu:

1. **THIS DAY.** The box already has "today in history" as a Year press on the Dial, but nobody
   finds it. A menu row lists every show played on today's month and day, across the bands the
   box has, and plays the one picked.
2. **TOUR MODE.** An on/off menu row. When on, a show that ends by itself is followed by the same
   band's next show, the way the tour went. Good for an evening of listening without touching
   the box.
3. **VOLUME.** A volume control for the headphone jack. The owner rarely needs it, so it is a
   menu row (not a knob mode). Sonos volume stays in the Sonos app.

No classic-UI change, no Sonos change, no change to the show list or the pick.

## Facts about the repo (read 2026-12-17 at main = stable = d34bd05, after best-tape PR 13)

A line number that has moved is a fact to correct, not a stop.

- **Today in history exists.** `states.Controller._dial_year` (`ui/states.py:563`): a Year press
  on the Dial moves to today's month and day, then to the next year with a show; the Dial's top
  left says `TODAY IN HISTORY` for `TODAY_SHOWN` (3 s). `today` is a constructor seam
  (`datetime.date.today`, `:142`). The Dial's dates are `self.model.dates` (sorted ISO dates of
  the chosen bands). Keep it as it is.
- **The show list.** `adapters.Snapshot` (`ui/adapters.py:31`): `dates` sorted ISO dates,
  `artists[iso]` the artists of a date in tape order (de-duplicated), `tapes[iso]` the count.
  The artist index on a date is the `shownum` the controller and `app._pick` (`app.py:669`) use.
  `Controller.lookup(iso, shownum)` (`app.py:251`) gives `(artist, venue)`; the venue is empty
  until ui-player has read the date (`_ask` -> `_do_facts`, `app.py:281`, `:860`), and nothing
  tells the controller when it arrives (the Dial re-posts after `VENUE_DELAY`).
- **The playing show.** `states.Tape` (`:77`) is what the loader reports: `collection` holds
  `tape.artist` (`app.py` `_do_play` `:647`), plus `date`, `shownum`, `index`.
- **A show that ends.** ui-player wires `playlist-pos` (`app.py` `wire_player` `:125`); a `None`
  reaches `Controller.on_ended` (`states.py:342`, via `_receive` `:383`). On Playing, Paused or
  Ambient it sets `play_state = "ended"` and shows Paused (S07c-ended); on a menu level it only
  sets `ended`. A Stop press is not an end. On Sonos the end is a room that reads STOPPED twice
  after playing on the last track (`sonos.py:954-960`); a stop from the Sonos app during the
  last track therefore also reads as the end.
- **Starting a show.** `_start_travel(iso, shownum, now, years=None, tape=None)` (`:591`) enters
  Travel and emits `play`; RANDOM SHOW (`_row_random` `:1258` -> `_hold_play` `:849`) uses it
  from the menu. `NO_AUDIO` (20 s) gives up a load on Travel or the Dial (`step`).
- **The menu.** `menus.MAIN` (`ui/menus.py:13`) lists the 11 rows of S10 in order;
  `main_rows` (`:33`) builds their values; `_menu_choose` (`states.py:1209`) calls `_row_<action>`.
  `menus.LEVELS` (`:11`) lists the levels; each level has rows in `Controller.PRESS` and
  `Controller.TURN` (`states.py:1494`, `:1520`); `MENU_IDLE` (30 s) closes waiting levels
  (`_step_screens`). `_MUSIC` (`:1485`) keeps Play/Pause, FFwd and Rewind working in a menu.
  Row drawing: `screens.main_menu(rows, sel, acc, title)` (`:647`, three 37 px rows, name and
  value, used by S10 and the tape list) and `list_menu` (`:682`, S11/S16).
- **Settings.** `ui/settings.py` keeps `~/.gizzstream/ui.json`; `SETTING_KEYS` (`:24`);
  `save` (`:172`) writes only keys that are new or changed. VISUALS is the model for an on/off
  row: `_row_visuals` (`states.py:1264`) emits `visuals`, `app._do_visuals` (`:844`) saves.
- **Jack volume.** The jack player is mpv (`GD.GDPlayer`); its `volume` property is the level
  (mpv default 100). The saved volume lives in `etree_state.json` key `VOLUME`, read by both
  UIs (`adapters.SavedState` `:373`, `jack_volume`; `save_state` `:406`; on Sonos the file keeps
  the jack's number, `sonos.state_to_save`). `app._set_saved_volume` (`:678`) puts the saved
  number on the player once (`_volume_set`) at the first play. `_do_save` (`:849`) writes the
  state file every 5 s only while a show is loaded. The classic UI has no volume control on
  Trixie. Sonos volume is never changed by the box (GZ-D-004).
- **Workers.** `ui-player` runs player calls in order (a show load can hold it for seconds);
  `ui-menu` runs the menus' slow work (`_menu_loop` `:908`).
- **References.** `tools/render_screens.py` draws every screen into
  `test/reference/ui/screens/` (S01 to S21k exist). The visualizer builds planned next will add
  scenes, not screens; this build takes S22 and S23.
- Decisions so far end at GZ-D-026 and the best-tape AMENDMENTS. Continue the build's own
  D-numbers from there.

## Rulings (settled; not memo choices)

1. **Menu rows.** S10 becomes, in this order: ARTIST, SPEAKER, RANDOM SHOW, THIS DAY,
   TOUR MODE, TAPES, VISUALS, VOLUME, INFO, WI-FI, UPDATE, RESTART, SHUT DOWN, BACK.
   Values (second line):
   - THIS DAY: `Dec 17: 6 shows` (today's month and day, and how many shows the box has on it;
     `1 show`); muted `No shows on Dec 17` when there are none.
   - TOUR MODE: `On: next show plays after` or `Off: stop at the end`.
   - VOLUME: `Headphone jack: 80` on the jack; muted `Set in the Sonos app` while a Sonos room
     is the output.
2. **THIS DAY list (new level `thisday`, S22).**
   - Select on THIS DAY opens a list drawn with `main_menu` titled `This day`: one row per
     show (date and artist, so two bands on one date are two rows) on today's month and day,
     oldest year first, then BACK. Row name: the year and the band's screen name
     (`1977 Grateful Dead`). Row value: the venue and city once ui-player has read that date,
     `...` before. The highlight starts on the first row.
   - Opening the list asks ui-player for each date's facts (as `lookup` does). The list redraws
     when a date's facts arrive, without moving the highlight; no redraw on other screens.
   - Select on a row closes the menu and plays that show with Travel, as RANDOM SHOW does
     (the artist's best tape, `shownum` from the snapshot). Select on the show already
     playing goes back to it, as on the Dial.
   - "Today" is the box's local date (`Controller.today`), read when the row or list is drawn.
     Month, Stop, BACK, `MENU_IDLE` and the music keys behave as on the Artist list.
   - The Dial's Year press is unchanged.
3. **TOUR MODE.**
   - Select toggles it, like VISUALS. Saved in `ui.json` as `tour` (bool, **default false**),
     so it survives Restart and an update. The classic UI ignores it.
   - When on, and a show ends by itself (`on_ended`), the controller plays **the same artist's
     next show date** after the ended show's date in the snapshot, its best tape. No wrap: after
     the band's last show the box stays Ended, as today. A tape picked from the tape list counts
     by its artist.
   - From Playing, Paused or Ambient the next show starts with Travel (the normal Select path).
     From the Dial, a menu level, the tape list or a notice the load runs and the screen stays;
     when that screen closes the box shows the new show as usual. A tour load that fails, or
     has not started in `NO_AUDIO`, on such a screen is given up quietly: the box stays Ended.
   - Never while Restart, Shut down, Wi-Fi setup, a speaker or band switch or Update runs.
   - A Stop press, a pause, Ended reached with TOUR MODE off: unchanged.
   - Tour mode follows the band, also after a THIS DAY pick (one rule; no "same day next
     year").
4. **VOLUME (new level `volume`, S23).**
   - Select on VOLUME (jack only) opens a screen titled `Volume`: the number (0 to 100) large,
     a bar under it in the band accent, and the hint `Turn a knob. Select when done.`
   - Each detent of any knob moves the level 5 (the turn's `steps` count), clamped 0 to 100.
     The jack's level changes at once, while music plays or not.
   - The set is not queued behind a show load on ui-player: it runs on `ui-menu` (libmpv
     properties may be set from another thread), and only the newest level is applied.
   - Select, Day/Year press, Month, Stop or `MENU_IDLE` close it to S10 (Month goes up one
     level, Stop closes the menu, as on the other levels). Play/Pause, FFwd, Rewind act as in
     the menu.
   - The level is kept: `SavedState.volume` and `jack_volume` take the new number (so
     `_set_saved_volume` never puts an old number back), and `etree_state.json` `VOLUME` is
     written when the screen closes, keeping every other key, also when no show has been
     played since boot. Classic reads the same key, so it keeps the level too.
   - Never above 100 (no mpv amplification). No Sonos volume change, ever.
5. **Screens.** New pure screen functions in `screens.py` with reference PNGs in the
   `render_screens.py` set, legible at 160x128: `S22a-this-day` (several rows, venue known and
   `...`), `S22b-this-day-scrolled`, `S23a-volume` (80), `S23b-volume-zero` (0). S10 references
   change only where the new rows show (`S10b`, `S10c`); regenerate them and list the changed
   files. The THIS DAY list uses `main_menu`; no new font or animation.
6. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file
   change is made once with Edit or Write and reported; any other denial is final: stop and
   report). Never try a denied step a third way. Note each one under `## Mason friction`.

No other behaviour changes.

## Owner setup before the build

None on the box. On the Mac: nothing by hand on git (`start.sh` returns to `main`). Quit
Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: tools/render_screens.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_this_day.py

Limits on the shared files:
- `ui/app.py`: the facts ask for the list, the tour play, the volume set and save, the `tour`
  save. Nothing else.
- `ui/adapters.py`: a helper for "the artist's next show date" and "the shows on a month and
  day" on `Snapshot`, and the volume save. Nothing else.
- Tests that pin the old 11-row menu (`test/test_ui_menus.py` and others) are updated to the
  new rows, not deleted; list each one changed.

## Validation

- **Close limit.** The whole suite ran over 190 s at best-tape (3342 tests) and grows here, so
  the spec carries `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none. Every human check runs on the build branch.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if `test/test_this_day.py` ran and nothing failed (planted pass). No network, fake
  clock, fake `today`. Cover at least:
  - S10 rows and values in the new order: THIS DAY with 0, 1 and many shows; TOUR MODE on/off;
    VOLUME on the jack and muted on Sonos (the knob steps over muted rows);
  - THIS DAY: rows of two bands on one date, oldest first; 29 February; the venue fills in
    without moving the highlight; Select plays that date and artist via Travel; Select on the
    playing show goes back to it; Month/Stop/BACK/idle;
  - TOUR MODE: next show of the same artist across a gap of months and across another band's
    dates; no wrap after the last show; ended on Playing, Paused and Ambient -> Travel; ended on
    the Dial and on a menu level -> load runs, screen stays, the closed menu shows the new show;
    a failed or 20 s tour load on a menu stays Ended; nothing on Stop, pause, power, setup,
    switching, update; off -> unchanged; `tour` saved and loaded from `ui.json`, default false;
  - VOLUME: detents of 1 and of 3 steps, clamps at 0 and 100; only the newest level is set
    when several turns queue; the set never waits behind a running play; the saved number is
    what a later first play uses; the state file keeps every other key, also with no show
    played; the row opens nothing on Sonos;
  - the four new reference PNGs and the regenerated S10 ones match `render_screens.py`.
- **Owner-run (human) checks** on unit 1 (Wi-Fi "This One", Sonos room "Office"), on the build
  branch. Deploy (no installer re-run needed: no service change):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/this-day && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/this-day";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  Use Menu > Restart, never pull the power. Record each check in the build session
  (`record this-day Hn pass|fail`) or from a Terminal tab.

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone | Headphones or speaker on the jack |
  | --- | --- | --- | --- | --- | --- |
  | H1 | yes (`timedatectl`) | yes | no | no | no |
  | H2 | no | yes | no | no | yes |
  | H3 | no | yes | no | yes (Sonos app) | no |
  | H4 | no | yes | no | no | yes |

  - **H1 (THIS DAY):** `timedatectl | grep "Time zone"` shows the owner's zone. Menu > THIS
    DAY's value names today's date. The list shows today's shows oldest first, with band and
    venue. Pick one: it plays that date.
  - **H2 (TOUR MODE on the jack):** Speaker THIS BOX. Turn TOUR MODE on. Play a show, FFwd to
    the last track, hold FFwd to near its end, wait: Travel to the same band's next show, which
    plays. Menu > Restart: TOUR MODE still On. Turn it off, repeat: the show ends and stays
    Ended.
  - **H3 (TOUR MODE on Sonos "Office"):** same as the first part of H2 on Office: the next show
    plays in Office and the Sonos app's queue shows it.
  - **H4 (VOLUME):** on the jack, Menu > VOLUME: turning a knob changes the sound at once,
    the number follows, 0 is silent, 100 is the old full level. Set 60, Select, Menu > Restart:
    the next show plays at 60. Switch Speaker to Office: VOLUME is greyed out with "Set in the
    Sonos app". Switch back to THIS BOX and set the level you like.
  - A check recorded fail is either waived (`waive this-day Hn <reason>`) or fixed and
    re-recorded before the merge. Merge (merge commit) only when Close's last line says
    `pr: <url> ready`. Then `git push origin origin/main:stable`, and set `UPDATE_BRANCH` back
    to `stable`, `git checkout --detach origin/stable`, `sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. The new S10 row list with each row's value, and the old tests changed for it.
2. How THIS DAY finds its rows and fills in venues, with the reference PNG names.
3. Tour mode's rule for the next show, and what happens on each screen when a show ends.
4. How the volume set avoids waiting behind ui-player, and where the level is saved.
5. Pi commands to deploy, to return to `stable`, and the log line (if any) for a tour start.
