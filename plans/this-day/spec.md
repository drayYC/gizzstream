---
brief: plans/this-day/BRIEF.md
briefSha256: fa6f747f7b3f839a26e0d97804f8fcb83e351781b16bc1f4e4142c4492f73d6f
validationSha256: 632e4449ffd95c315d589c6af866a5de65dfd3f9655b8151e8c83d4f32da80b1
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: this-day

size: standard
build-type: feature

release: timemachine/ui/
release: tools/render_screens.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_this_day.py

Close limit: expected to exceed; Close cites the validator's run (R5).

No memo: Rulings 1-6 settle every behaviour-level choice; what they leave open is RB1-RB6 (defaults apply).
Decisions D-442..D-466 and GZ-D-028 (Phase 2) and D-467..D-477 (Phase 3 fixes) are in `AMENDMENTS.md`.
Plan: `PLAN.md`. After-merge checks: none.

## TLDR
- S10 gets THIS DAY, TOUR MODE and VOLUME (14 rows, Ruling 1 order); `menus.MAIN`/`main_rows` carry their values.
- THIS DAY: new level `thisday` drawn with `main_menu` titled `This day`; rows from `Snapshot.shows_on(month, day)`;
  venues fill in through a new `facts` inbox message (`app._do_facts` posts it, `Controller.on_facts` redraws).
- TOUR MODE: `ui.json` `tour` (default false). `on_ended` with tour on plays `Snapshot.next_show(artist, iso)`:
  Travel from Playing/Paused/Ambient, else a quiet load (`Loading.quiet`) that keeps the screen and gives up silently.
- VOLUME: new level `volume` (S23, jack only). Turns emit `("volume", level)`; ui-menu applies only the newest level
  to the jack mpv (`_set_property`), never queued on ui-player; close emits `("volume_save", level)`, which
  read-modify-writes `etree_state.json` `VOLUME` through `adapters.save_volume` under a lock shared with `save_state`.
- New references S22a/S22b/S23a/S23b; S10a/S10b/S10c regenerated (the counter reads `/14`, so S10a changes too).

## Architecture
Unchanged: pure `states.Controller` (no thread, file or player call) and pure `menus.py`; `app.py` runs commands on
`ui-player` (`work`, FIFO) or `ui-menu` (`menu_work`, names in `MENU_COMMANDS`); results come back as inbox messages
handled in `app._receive`. This build adds one inbox kind (`facts`), three ui-menu commands (`volume`,
`volume_save`, `tour`) and no thread. The volume set moves the first player call onto ui-menu: libmpv's client API
"is generally fully thread-safe" and serialises calls through one core lock (`include/mpv/client.h`, section
"Multithreading"); python-mpv's `_set_property` is a direct `mpv_set_property` call on an initialised handle.

```
knob turn -> Controller._volume_turn -> emit ("volume", n) -> app._dispatch: _volume_want = n; menu_work.put(("volume",))
ui-menu: _do_volume -> n = _volume_want; skip if n == _volume_done -> jack player._set_property("volume", n); _saved updated
```

## Delta

### Added
- `timemachine/ui/adapters.py`
  - `Snapshot.shows_on(month: int, day: int) -> tuple[tuple[str, int, str], ...]`: `(iso, shownum, artist)` for
    every date with that month and day, oldest first; within a date one entry per artist in `artists[iso]` order,
    `shownum` = that index.
  - `Snapshot.next_show(artist: str, iso: str) -> tuple[str, int] | None`: the first date after `iso` in `dates`
    whose `artists` holds `artist`, with `shownum = artists[date].index(artist)`; `None` past the last (no wrap).
  - `STATE_LOCK = threading.Lock()`; `save_state` takes it around its write (no other change).
  - `save_volume(level: int, path=None) -> None`: under `STATE_LOCK`, read the file (missing or not a JSON object:
    start from `{}`; any other `OSError` on read: log by type, write nothing), set `VOLUME = level`, write as
    `save_state` does (`mkstemp` `.state-` in the same folder, fsync, `os.replace`, temp removed on failure). Raises
    on a failed write; the caller logs.
- `timemachine/ui/menus.py`
  - `MAIN` rows `("THIS DAY","thisday")`, `("TOUR MODE","tour")`, `("VOLUME","volume")` at their Ruling 1 places.
  - `this_day_value(month, day, count) -> str`: `Dec 17: 6 shows`, `Dec 17: 1 show`, `No shows on Dec 17`
    (month from `theme.MON`, title case; day without a leading zero).
  - `tour_value(on)`: `On: next show plays after` / `Off: stop at the end`.
  - `volume_value(jack, level)`: `Headphone jack: <level>` / `Set in the Sonos app`.
  - `thisday_rows(shows, names, venues) -> tuple[RowView]`: one `RowView(f"{year} {name}", venue or "...")` per show,
    then `RowView("BACK", "", "back")`.
  - `VOLUME_STEP = 5`.
- `timemachine/ui/screens.py`: `volume(level: int, acc) -> Image` (S23): `_menu_frame("Volume", 0, 1, room=109)`
  with the counter hidden as `confirm` does; the number large and centred; a bar under it filled `level/100` in
  `acc` (existing `_progress` look); hint `Turn a knob. Select when done.` at the foot. Docstring
  `References: S23a-volume, S23b-volume-zero.` No new font or animation.
- `timemachine/ui/states.py`
  - Attributes: `tour = bool(getattr(settings, "tour", False))`, `volume = 100`.
  - `on_facts(iso)`: on the `thisday` level only, redraw it with the same `sel` (as `on_rooms`); else nothing.
  - `_row_thisday`, `_thisday_choose`, `_row_tour`, `_row_volume`, `_volume_turn`, `_volume_close`, `_volume_ok`,
    `_volume_back`, `_volume_stop`, `_tour_next`, `_tour_quiet`, `_give_up_tour`, `_dial_home`,
    `_today_count` (contracts below). `self._count_key = None` (the `_today_count` memo).
  - PRESS/TURN rows for `thisday` and `volume` (tables below). `logger.info("tour: next show %s %s", iso, artist)`
    when a tour play starts.
- `test/test_this_day.py` (new; all behaviour of R1-R14 and R18 not already pinned elsewhere).
- References `test/reference/ui/screens/S22a-this-day.png`, `S22b-this-day-scrolled.png`, `S23a-volume.png`,
  `S23b-volume-zero.png`.

### Modified
- `timemachine/ui/menus.py`: `LEVELS += ("thisday", "volume")`. `main_rows(band, speaker, count, iso, visuals, *,
  today, today_count, tour, jack, level)` (keyword-only, no defaults; `today` is `(month, day)`) returns 14 rows; THIS DAY is muted when
  `today_count == 0`, VOLUME is muted when `not jack`; docstring says fourteen. Other values unchanged.
- `timemachine/ui/states.py`
  - `Loading = namedtuple("Loading", "iso shownum started tape quiet", defaults=(None, False))`.
  - `on_loaded(model, saved_date=None, volume=None)`: `volume` not None sets `self.volume = clamp(round(volume))`.
  - `_menu_facts`: passes today's `(month, day)` from `self.today()` (read at each draw), `self._today_count(month,
    day)`, `self.tour`, `self.speaker == "This box"`, `self.volume`.
  - `_start_travel`: same-key replacement of a quiet load (THIS DAY / Tour rules below); else unchanged.
  - `_dial_stop`, `_speaker_switch`, `_artist_switch`, `_confirm_choose` (Restart, Shut down, Wi-Fi, after its
    CANCEL check), `_row_update`: call `_give_up_tour` first when a quiet load runs; else unchanged.
  - `_level_rows("thisday")`: `menus.thisday_rows(self._this_day, names, venues)` with names
    `theme.band(artist, self.bands)[0]` and venues `self.lookup(iso, shownum)[1]`; `self._this_day` is the
    `shows_on` tuple taken when the list opened.
  - `_post_level`: `thisday` -> `Static("Menu", lambda: screens.main_menu(rows, sel, acc, "This day"))`;
    `volume` -> `Static("Volume", lambda: screens.volume(self.volume, acc))`.
  - `_step_screens` idle tuple gains `thisday`, `volume`; the idle close of `volume` runs `_volume_close`
    then returns to S10 (as Month does).
  - `on_ended`, `on_playing`, `on_player_error`, `on_no_wifi`, `step` (NO_AUDIO), `_stop`: quiet-load rules below.
- `timemachine/ui/settings.py`: `Settings.tour: bool = False`; `SETTING_KEYS += ("tour",)`; load check: bool,
  else the default and the usual log line.
- `timemachine/ui/app.py` (only these):
  - `MENU_COMMANDS += ("volume", "volume_save", "tour")`.
  - `_dispatch`: `"volume"` stores `self._volume_want = level` and puts `("volume",)` on `menu_work`.
  - `__init__`: `self._volume_want = None`, `self._volume_done = None` (so the first set is never skipped).
  - `_do_volume()`: `n = self._volume_want`; return if `n is None or n == self._volume_done`; target = `self._adapter.player` when
    `self._adapter` is set, is not Sonos and `not self._swapping`, else no set; `_set_property("volume", n)` (an
    exception is logged by type); then `self._volume_done = n` and
    `self._saved = replace(self._saved, volume=float(n), jack_volume=float(n))`.
  - `_do_volume_save(level)`: `adapters.save_volume(level, self._state_path)`; failure logged by type.
  - `_do_tour(on)`: as `_do_visuals`, for `settings.tour`.
  - `_do_facts` ends with `self._post(("facts", iso))`; `_receive` `"facts"` -> `c.on_facts(iso)`.
  - The `loaded` branch passes `volume=` from `self._saved` (`volume`, else `jack_volume`) to `on_loaded`.
- `test/ui_samples.py`: `MAIN_ROWS` -> the 14 rows of `main_rows` with sample values (THIS DAY `Dec 17: 6 shows`,
  TOUR MODE off, VOLUME `Headphone jack: 80`); `SCREENS`: S10b `sel=3` (THIS DAY), S10c `sel=12` (SHUT DOWN);
  add S22a (`sel=0`, five 1977-2023 rows, two with venues and three `...`), S22b (`sel=4`), S23a (80), S23b (0).
- `test/ui_fakes.py`: `MenuRig(extra=None, today=datetime.date(2026, 5, 8), **settings)` (the `today` collision
  goes; `today` may be a date or a callable).
- Tests that pin the old menu, updated in place, none deleted (each listed in the build report):
  `test/test_ui_menus.py` (`TH_ROWS`, `NAV_ROWS`, row indexes, the muted-row count, two-band rows),
  `test/test_ui_screens.py` (`SCREEN_NAMES` +4, picture counts +4, the `main_menu`/`volume` docstring
  `References:` rule), `test/test_ui_render.py` (S10 scenes), `test/test_ui_app.py` (`MENU_COMMANDS`, inbox kinds,
  settings keys) where a pin breaks.
- References regenerated: `S10a-menu.png`, `S10b-menu-scrolled.png`, `S10c-menu-end.png`, with
  `~/.venvs/gizzstream/bin/python tools/render_screens.py --update-references S10a-menu S10b-menu-scrolled
  S10c-menu-end S22a-this-day S22b-this-day-scrolled S23a-volume S23b-volume-zero`.
- `tools/render_screens.py`: only if a new scene needs it (scenes live in `ui_samples.SCREENS`).
- Docs: `docs/UI.md` (S10 row list and values; THIS DAY, TOUR MODE, VOLUME sections; `ui.json` table row `tour`;
  levels list; GZ-D-028 after GZ-D-027), `docs/ARCHITECTURE.md` (ui-menu row: also the jack volume set and the
  volume save, citing client.h "Multithreading"; "Nothing blocks ui-app": `facts` message; state file lock),
  `docs/CONTEXT.md` ("Live now" menu list), `docs/CODEMAP.md` (only where it lists changed functions),
  `agents/IMPLEMENTATION.md` (change-log entry).

### Removed
- `MenuRig`'s fixed `today=` keyword in the Controller call (replaced by the parameter). Nothing else.

## Data and contracts

### S10 (Ruling 1)
| # | Row | Value | Muted when |
|---|---|---|---|
| 0-2 | ARTIST, SPEAKER, RANDOM SHOW | unchanged | - |
| 3 | THIS DAY | `this_day_value(m, d, n)` | `n == 0` |
| 4 | TOUR MODE | `tour_value(self.tour)` | never |
| 5-6 | TAPES, VISUALS | unchanged | TAPES as today |
| 7 | VOLUME | `volume_value(jack, self.volume)` | output is a Sonos room |
| 8-13 | INFO, WI-FI, UPDATE, RESTART, SHUT DOWN, BACK | unchanged | - |

`n` counts shows (date x artist), the rows the list will show. A muted row is stepped over and Select does nothing
(existing `SKIPPED_KINDS`). `_today_count(month, day)` memoises `n`: it returns the stored count when
`self._count_key` is `(snap, month, day)` with `snap is self.model.snap`, else runs `len(snap.shows_on(month, day))`
once and stores it, so a knob turn or redraw of S10 never scans the dates; a new day or a new snapshot recounts.

### THIS DAY level (`thisday`)
- `_row_thisday`: `self._this_day = self.model.snap.shows_on(t.month, t.day)` with `t = self.today()`;
  `menus.sel["thisday"] = 0`; for each distinct iso call `self.lookup(iso, shownum)` once (asks ui-player for
  facts it lacks); enter `thisday`; post. A muted row never reaches here.
- `on_facts(iso)`: if `self.state == "thisday"`: `_post_level("thisday", knob=True)` (same `sel`). No other effect.
- `_thisday_choose` (Select, Day, Year): BACK -> `_menu_back`. Row `(iso, shownum, artist)`: if
  `self.tape and (tape.date.isoformat(), tape.collection) == (iso, artist) and self._playing()` ->
  `_back_to_playing(now)`; else `model.set_date(fromisoformat(iso), shownum)`, `_start_travel(iso, shownum, now)`.
- PRESS `thisday`: `{**_MUSIC, **_choosing("_thisday_choose"), "month": "_menu_back", "stop": "_menu_close"}`;
  TURN `thisday`: `_menu_turn`. `MENU_IDLE` closes it as it closes `artist`.
- 29 February: `shows_on(2, 29)` on Feb 29 only; on other days there is no Feb 29 row.

### TOUR MODE
- `_row_tour`: `self.tour = not self.tour`; `_emit("tour", self.tour, counted=False)`; `_post_level("menu", knob=True)`.
- `on_ended` (new first step): `ran = self.play_state == "play"`. Tour runs iff `self.tour and ran and self.tape and
  self.loading is None and not self._player_stopping()` and the state is in `TOUR_QUIET + ("playing", "paused",
  "ambient")`, where `TOUR_QUIET = ("dial", "tapes", "notice", "sleep", "menu", "artist", "speaker", "confirm",
  "info", "thisday", "volume")`, the notice is not kind `setup`, and `nxt = snap.next_show(tape.collection,
  tape.date.isoformat())` is not None. Otherwise the existing `on_ended` runs unchanged.
- `_tour_next` from `playing`/`paused`/`ambient`: `_close_ambient`; `play_state = "ended"`;
  `model.set_date(fromisoformat(iso), shownum)`; `_start_travel(iso, shownum, now)`.
- "Ended on Paused" (D-472): the controller enters `paused` only with `play_state` not `"play"` (`_stop`,
  `_toggle`, `on_ended`, `_show_state`, `on_external_pause`), and a paused or stopped show does not end, so with
  D-453 no control path tours from `paused`. The `paused` branch is kept for a state/play_state mismatch; the test
  forges `state = "paused"`, `play_state = "play"` to pin it, and pins that a show paused by Play/Pause and then
  reported ended does not tour. Accepted residual (AMENDMENTS).
- `_tour_quiet` from `TOUR_QUIET`: `play_state = "ended"`; `self.loading = Loading(iso, shownum, now, None, True)`;
  `_emit_play()`; no `_enter` and no post on any state (as today's `on_ended` off Playing). The Dial is drawn
  again only where any load redraws it: `on_playing`'s existing Dial branch, and `_give_up_tour`.
- `_dial_home()`: True when the Dial is shown or is what the screen returns to: take `s = self.state`; for
  `sleep` use `self._sleeping_from`, for `notice` `self._notice.left`, for `tapes` `self._tapes.left`; then if
  `s in menus.LEVELS` use `self.menus.origin`; return `s == "dial"`.
- `on_playing` of a quiet load (match unchanged): sets `tape`, `play_state = "play"` as today; `model.set_date` to
  the new show unless `_dial_home()`; when the state is `playing`, `paused` or `ambient` (the menu closed before
  the load ended), enter `playing` and `_post_play(now, bump=True)`; on `dial` the existing re-post.
- `_give_up_tour(stop=True)`: `reached = bool(self._pending.get("play"))`; `loading = None`;
  `_emit("cancel_play", counted=False)`; if `reached and stop`: `_emit("stop")` (FIFO on ui-player after the
  in-flight play, as `_cancel_load` does, so the dropped show never sounds); `play_state` stays `"ended"`; on the
  Dial: labels and `_post_dial(hot=self._hot, settled=self._settled)`. A no-op when `loading` is not quiet.
  Called (only for a quiet load):
  - `on_player_error`, `on_no_wifi`, and `step` when `now - loading.started >= NO_AUDIO` in any state (checked
    before the existing Travel/Dial rule; a `playing` that arrives later fails `_is_current_load` and is dropped);
  - `_stop` and `_dial_stop` with `stop=False`, before their own work, whose `stop` follows on the same FIFO and
    sets `play_state = "stop"` as today (RB5);
  - `_speaker_switch` before it emits `switch` (which then carries `play_state` `"ended"` and the ended show's
    track and position), `_artist_switch` before its `save`, `_confirm_choose` before its `save`/`halt`, and
    `_row_update` before `update` (Ruling 3: never while a switch, Restart, Shut down, Wi-Fi setup or Update runs).
- A later `_start_travel` (Dial Select, THIS DAY, RANDOM SHOW, tape list) replaces a quiet load: a different key
  emits `cancel_play` as today; the same key `(iso, shownum, tape)` sets `self.loading = old._replace(quiet=False,
  started=now)`, enters Travel and posts the trip, and emits neither `cancel_play` nor `play` (the in-flight play
  is the one Travel waits for).

### VOLUME level (`volume`)
- `_row_volume`: only when `self.speaker == "This box"` (else the row is muted): enter `volume`; post.
- `_volume_turn` (TURN, any knob): `n = clamp(self.volume + VOLUME_STEP * e.direction * max(1, e.steps), 0, 100)`;
  if `n != self.volume`: `self.volume = n`, `_emit("volume", n, counted=False)`, post with `knob=True`.
- `_volume_close`: `_emit("volume_save", self.volume, counted=False)`. Bound to Select, Day and Year (then S10),
  Month (then S10), Stop (then the origin, `_menu_close`) and the `MENU_IDLE` close (then S10).
- PRESS `volume`: `{**_MUSIC, **_choosing("_volume_ok"), "month": "_volume_back", "stop": "_volume_stop"}`, each
  running `_volume_close` first. TURN `volume`: `_volume_turn` for all knobs.
- `clamp(v) = max(0, min(100, v))`; the controller never emits a level outside 0-100.

### State file (`etree_state.json`)
| Writer | Thread | When | Keys |
|---|---|---|---|
| `save_state` (unchanged content) | ui-player | `("save",)` every 5 s while a show is loaded | the 8 keys of `_do_save` |
| `save_volume` (new) | ui-menu | volume level closes | `VOLUME` only; all other keys kept |
Both hold `adapters.STATE_LOCK` for the read and the replace. `_do_save` reads `VOLUME` from the jack player, which
already holds the new level, and on Sonos from `_saved.jack_volume`, which `_do_volume` updated.
`_do_save` is unchanged (D-476): it reads `adapter.volume()` before `save_state` takes the lock, so a save running
while a close's `save_volume` lands can write the older level; the next 5 s save (a show is loaded, or no save
runs) and the save before Restart/Shut down/a band switch write the player's level again. Accepted residual.
Wrapping `save_state`'s write in `STATE_LOCK` is the one change to an existing `adapters.py` function, beyond the
brief's literal limit; the approval card lists it.

## Requirements
R1. S10 has the 14 rows of Ruling 1 in order with the values of the S10 table: THIS DAY for 0, 1 and 6 shows
    (`Dec 17: 1 show`, muted `No shows on Dec 17`), TOUR MODE on/off, VOLUME on the jack and muted on Sonos; the
    knob steps over muted THIS DAY and VOLUME; Select on a muted row does nothing. Tests: `test/test_this_day.py`,
    `test/test_ui_menus.py`.
R2. `Snapshot.shows_on` and `thisday_rows`: two bands on one date are two rows in `artists` order; dates oldest
    first; names `<year> <screen name>`; value the venue or `...`; BACK last; 29 Feb rows on Feb 29 only; `today`
    read at each draw (a fake `today` that changes between two opens changes the rows). Tests:
    `test/test_this_day.py`.
R3. THIS DAY opens on row 0 (even after an earlier visit left another `sel`), asks `lookup` once per date, and
    Month (S10), Stop (origin), BACK (S10), `MENU_IDLE` (closes as Artist) and Play/Pause/FFwd/Rewind act as on
    the Artist list. Tests: `test/test_this_day.py`.
R4. `_do_facts` posts `("facts", iso)`; `on_facts` redraws `thisday` with the venue filled and `sel` unchanged, and
    posts nothing on any other state. Tests: `test/test_this_day.py`.
R5. Select on a THIS DAY row emits `("play", iso, shownum)` with `shownum` the artist's index, enters Travel and
    sets the Dial to that date and artist; Select on the row of the show playing returns to Playing with no play.
    Through `app._pick`, the play gets the artist's best tape (`tapes[0]` of that artist). Tests:
    `test/test_this_day.py`.
R6. TOUR MODE toggles on Select, redraws S10 with the new value, emits `("tour", bool)` routed to ui-menu, and
    `ui.json` keeps `tour` across a reload; a missing or non-bool `tour` loads False. Tests:
    `test/test_this_day.py`.
R7. `Snapshot.next_show`: the same artist's next date across a gap of months and across another band's dates
    (the other band's date is skipped); a two-band date gives the artist's own index; `None` after the last show.
    Tests: `test/test_this_day.py`.
R8. Tour on, a show that ends on Playing, Paused (forged state, D-472) or Ambient: Travel to the next show
    (`("play", iso, shownum)`, log line `tour: next show`); no next show: Paused/Ended exactly as with tour off; a
    show paused with Play/Pause and then reported ended does not tour. A tape picked from the list tours by its
    artist. After a THIS DAY pick, tour follows that band. Tests: `test/test_this_day.py`.
R9. Tour on, a show that ends on the Dial, a menu level, the tape list, a notice or sleep: the play is emitted and
    `_tour_quiet` posts nothing; the Dial is redrawn only when the load lands or is given up. After the load reports
    playing, closing the menu shows Playing of the new show; a menu closed before the report shows Paused-Ended,
    then Playing when it arrives. The Dial's date stays where the owner left it when the Dial is shown or is the
    return target of the menu, notice, tape list or sleep (`_dial_home`, one test each); otherwise it moves to the
    new show. A quiet load that fails (`player_error`, `no_wifi`) or is not playing after `NO_AUDIO` emits
    `cancel_play`, plus `stop` when the play is still in flight, and stays Ended (`play_state == "ended"`, no notice,
    no Can't-play); a `playing` for it that arrives after the 20 s give-up is dropped (no Playing, tape unchanged).
    Tests: `test/test_this_day.py`.
R10. Tour never starts: tour off (unchanged `on_ended`); after Stop or a pause (`play_state` not `play`); while
    `loading` is set; in `power`, `setup`, `switching`, `update`, the Wi-Fi setup notice, Boot/Loading/Collecting,
    `cantplay`, or while `_player_stopping()`. Tests: `test/test_this_day.py`.
R11. VOLUME opens S23 only on the jack; one detent moves 5, a 3-step detent 15, both directions, clamped at 0 and
    100 (no emit at a clamp); every change emits `("volume", n)` and redraws. Select/Day/Year/Month return to S10,
    Stop closes the menu, `MENU_IDLE` returns to S10, each emitting one `("volume_save", n)`; music keys act as in
    the menu. Tests: `test/test_this_day.py`.
R12. App volume: `volume` runs on ui-menu, not ui-player; with ui-player blocked in a play, the set still lands;
    the first turn after start sets the player (`_volume_done` starts None); several queued turns set the player
    once, to the newest level; no set on a Sonos adapter or during a swap;
    `_saved.volume == _saved.jack_volume == n` after, so a later first play's `_set_saved_volume` uses `n`; the
    `loaded` branch seeds the controller (saved 60 -> row `Headphone jack: 60`; saved 150 -> 100). Tests:
    `test/test_this_day.py`.
R13. `save_volume` writes `VOLUME` and keeps every other key byte-equal in value (a classic file with its extra
    keys); works with no show played and with no file (writes `{"VOLUME": n}`); a corrupt file is replaced by
    `{"VOLUME": n}`; a read `OSError` writes nothing; temp files never remain; `save_state` and `save_volume` on two
    threads never interleave (both under `STATE_LOCK`). Tests: `test/test_this_day.py`.
R14. Never above 100 and never a Sonos volume call: no path emits or sets a level outside 0-100, and
    `SonosPlayer`/the room is never asked to change volume (fake records no call). Tests: `test/test_this_day.py`.
R15. Screens: `screens.volume` and the `thisday` drawing match the new references S22a, S22b, S23a, S23b and the
    regenerated S10a/b/c under `ui_samples.compare`; `SCREEN_NAMES` and picture counts grow by 4; each new or
    changed screen function's `References:` docstring names its pictures. Tests: `test/test_ui_screens.py`,
    `test/test_ui_render.py`, `test/test_this_day.py`.
R16. Every old test that pinned the 11-row menu is updated, not deleted (no test function removed from
    `test/test_ui_menus.py`, `test/test_ui_screens.py`, `test/test_ui_render.py`, `test/test_ui_app.py`), and the
    offline suite passes. Tests: the whole suite (validation V1, dispatch 2).
R17. Docs: each `docs/` item under Modified is present; GZ-D-028 follows GZ-D-027 in `docs/UI.md`; ARCHITECTURE's
    ui-menu row no longer says "Never the player". Tests: review (no test file).
R18. A quiet load is given up before other work: Stop on Playing/Paused and Stop on the Dial during a tour load emit
    `cancel_play` then one `stop` (with the play in flight), set `play_state == "stop"`, and a later `playing` for
    that load is dropped; a speaker switch, band switch, Restart, Shut down, Wi-Fi setup or Update chosen while a
    tour load runs emits `cancel_play` (and `stop` when in flight) before its own commands, and the `switch`
    command carries `"ended"`. Select on the Dial (or THIS DAY) for the show being loaded quietly enters Travel
    and emits no second `play` and no `cancel_play`; that load's `playing` lands as a Travel load. Repeated S10
    draws and knob turns call `shows_on` once per day and snapshot (`_today_count`). Tests: `test/test_this_day.py`.

## Out of scope (each asserted absent from the diff)
- Classic UI (`timemachine/controls.py`, `GD.py`, `livemusic.py`, `config.py`): no change; classic ignores `tour`.
- `timemachine/sonos.py` and any Sonos volume call; `GZ-D-004` holds.
- The show list and the pick: `Archivary.py`, `showdata.py`, `app._pick`, `Snapshot.of`, `DateModel`.
- The Dial's Year press (`_dial_year`, `TODAY_SHOWN`), RANDOM SHOW, the tape list behaviour.
- A volume knob mode, mpv amplification (`volume-max`), a volume on any screen but S23.
- Tour "same day next year", wrap after the last show, tour across bands.
- New fonts, animations or threads; `list_menu` changes.
- Network in tests.

## Decisions beyond the brief (route-backs; the default applies unless the owner changes it)
- RB1. On Sonos, a stop from the Sonos app during the last track reads as the end (brief fact), so with tour on
  the next show starts in the room. Default/recommend: accept (the box cannot tell the two apart).
- RB2. A show that ends while the screen sleeps (tour on) loads quietly; the screen stays off until a control
  wakes it, then the wake draws the screen sleep came from (`_wake` -> `_show_state`): from Playing or Paused it
  shows Playing of the new show once the load has arrived (Paused-Ended before), from the Dial it shows the Dial
  at the date the owner left. Default/recommend: as stated.
- RB3. A saved `VOLUME` above 100 (old file) shows as 100 on the row and S23; `_set_saved_volume` still puts the
  saved number on the player at the first play until the owner turns the knob ("no other behaviour changes").
  Default/recommend: as stated.
- RB4. Play/Pause during a quiet tour load acts as today on an ended show (resume); the tour load goes on.
  Default/recommend: as stated.
- RB5. A Stop press (Playing, Paused or the Dial) while a quiet tour load is in flight gives that load up
  (`cancel_play`) and then stops as today (its `stop` follows the in-flight play on ui-player), so the box does not
  start playing after Stop. Default/recommend: as stated.
- RB6. THIS DAY counts shows (date x band), so a two-band date counts 2 in `Dec 17: 6 shows`. Default/recommend:
  as stated (the count equals the rows the list shows).

## Validation plan (`plans/this-day/validation/`, pinned above; listing in `plans/this-day/validation.listing`)
- `plan.json`: V1 (script, agent-run, planted pass from base output, `timeout_s` 730) and H1-H4 (owner-run, the brief's).
- `v1-this-day-tests-pass.py`: V1; REQUIRED `test_this_day`; pytest limit 700 s (base timed 203 s and 227 s).
- `no_network.py`: byte copy of best-tape's. `v1-planted-pass.xml`: base capture (d34bd05) plus passing REQUIRED cases.

</CRITICAL>
