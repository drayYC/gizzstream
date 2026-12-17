Discovery notes, controller area (this-day). I read docs/CONTEXT.md. I did not re-read ARCHITECTURE.md or the IMPLEMENTATION.md headers. Nothing was run. All line numbers are from main now.

## Brief claims checked (controller area)
- `_dial_year` at `states.py:563`: holds. It finds `years` from `m.dates` where `d[5:] == "MM-DD"`, and returns silently if there are none. `on_today` is `(m.m, m.d) == (today.month, today.day)`, and it sets `_top_left="TODAY IN HISTORY"` with `now + TODAY_SHOWN`.
- `TODAY_SHOWN` is 3 s (`:30`): holds.
- `today` seam: holds. `today=datetime.date.today` in `__init__` at `:142`, stored as `self.today` at `:144`.
- Dial dates are `self.model.dates`: holds (`:566`, `:850`).
- `Tape` at `:77`: holds. Fields are collection, date (a `datetime.date`), shownum, venue, titles, sbd, flac, room, tapes, index, mtx. `app._do_play` is at `app.py:647`, matching the brief.
- `on_ended` at `states.py:342`: holds.
  - On playing, paused or ambient it closes ambient, sets `play_state="ended"`, enters "paused" and posts.
  - On a menu level it only sets `play_state="ended"` (`:348-349`).
  - The brief's `_receive` at `:383` differs. `_receive` is not in states.py. The dispatch is in `app.py` around `:360-409`, where `on_ended` is called by message kind.
- `_start_travel(iso, shownum, now, years=None, tape=None)` at `:591`: holds. It sets `self.loading = Loading(iso, shownum, now, tape)`, enters "travel", emits `play` via `_emit_play` (`:615`) and posts Travel (or RandomTrip when `years` is given).
- `_row_random` at `:1258` calls `_hold_play`, which is at `:849`: holds.
- `NO_AUDIO` is 20 s (`:32`): holds. The check is in `step` at `:421-425`, and only for state in ("travel", "dial"). Travel calls `_cant_play`; the Dial calls `_cancel_load`.
- `menus.MAIN` at `menus.py:13`: differs on the line. The brief says 11 rows. There are 11 rows, in order ARTIST, SPEAKER, RANDOM SHOW, TAPES, VISUALS, INFO, WI-FI, UPDATE, RESTART, SHUT DOWN, BACK.
- `main_rows` at `menus.py:33`: holds. Its signature is `(band, speaker, count, iso, visuals)`.
- `LEVELS` at `menus.py:11`: holds. The tuple is ("menu","artist","speaker","confirm","info","update","switching","power"). "tapes" and "setup" are NOT in `LEVELS`.
- `_menu_choose` at `states.py:1209`: holds. It runs `getattr(self, "_row_" + dict(menus.MAIN)[row.text])`, so the second element of a MAIN pair must match a `_row_<action>` method.
- PRESS at `:1494`: holds. TURN at `:1520`: holds.
- `MENU_IDLE` is 30 s (`:47`): holds. It is handled in `_step_screens` (`:1444`). The idle branch is `elif self.state in ("menu","artist","speaker","confirm")` at `:1457-1459`, and calls `_menu_close`. The info level has its own `INFO_SHOWN` branch (`:1460`).
- `_MUSIC` at `:1485`: holds. It maps play_pause to `_menu_toggle`, and ffwd and rewind to `_menu_skip`.
- `_row_visuals`: differs on the line. It is at `:1264`, and does match the brief. It flips `self.visuals`, emits `("visuals", bool, counted=False)`, and calls `_post_level("menu", knob=True)`.
- `screens.main_menu(rows, sel, acc, title="Menu", current=None)` at `screens.py:647`: holds. `list_menu(title, rows, sel, acc, current=None, rot=0.0)` is at `:682`. The brief says S10 and the tape list use `main_menu`. S10 does, and `tape_list` is a separate function, `screens.tape_list(...)`, called at `states.py:827`. So the tape list does not literally call `main_menu` from the controller.

## 1. How a menu level is built
- `LEVELS` (`menus.py:11`) gates which states count as "menu levels". It is used by `on_ended` (`:348`) and `_return` (`:964`).
- `_post_level` (`states.py:1171`) draws a level from `_level_rows(level)`, `self.menus.at(level)` and `_level_accent()`. It returns early for info, update, switching and power.
  - "menu" posts `Static("Menu", lambda: screens.main_menu(rows, sel, acc))`.
  - "confirm" posts `screens.confirm`.
  - Any other level, for example artist and speaker, posts `ListMenu(level.title(), rows, sel, acc, current)`.
  - A new level that should use `main_menu` has no branch today (only "menu" does), and `_level_rows` falls through to `confirm_rows` for unknown names (`:1161`).
- `_level_rows` (`:1154`): "menu" returns `_menu_facts` (`:1147`), which calls `menus.main_rows(band, speaker, count, iso, visuals)`. "artist" returns `menus.artist_rows`. "speaker" returns `menus.speaker_rows(rooms, searching)`.
- The row view is `screens.RowView(text, value, kind, collection, palette, scene, stars, reviews)` (`screens.py:64`). Kinds are item, back, muted, searching. `main_menu` draws the `value` as the second line.
- Selection state is `Menus.sel` (`menus.py:105-123`).
  - `sel` is a dict level -> row index. `Menus.open(origin)` resets it to `{}` when the menu opens.
  - `at(level)` defaults to 0.
  - `move(level, rows, direction)` uses `next_row`, which steps one row per detent regardless of `steps`. It skips kinds in `SKIPPED_KINDS = ("muted","searching")` and stops hard at both ends (`menus.py:126-139`).
  - Muted rows exist today: TAPES (muted when `count < 2`, `menus.py:43`) and "NO SONOS FOUND" (`:85`).
  - `_menu_choose` returns without acting on a skipped kind (`states.py:1212`). `_speaker_choose` does the same (`:1351`).
- Entering a level: `self._enter(level)` followed by `self._post_level(level)`. Examples are `_row_artist` (`:1219`) and `_row_speaker` (`:1225`), which set `menus.sel[...]` before entering.
- The Artist level (`artist`) handles keys in PRESS (`:1510`):
  - `{**_MUSIC, **_choosing("_artist_choose"), "month": "_menu_back", "stop": "_menu_close"}`.
  - `_choosing` maps select, day and year to the choose method (`:1488`).
  - Month goes up one level via `_menu_back`, which calls `_return("menu", now)`.
  - Stop calls `_menu_close`, which calls `_show_state(self.menus.origin, now)`.
  - BACK is a row with kind "back". The choose method sends it to `_menu_back` (`:1325`).
  - MENU_IDLE closes via `_step_screens` (`:1457`). Any new level must be added to that tuple, or it never idles out.
  - TURN is `"artist": "_menu_turn"` (`:1523`). `_menu_turn` (`:1190`) moves one row and calls `_post_level(self.state, knob=True)` only if the highlight moved.
- A redraw is requested by calling `_post_level(level, knob=True)` again. There is no dirty flag. `_post` (`:199`) sends to the renderer, or holds the request while a hold bar is up (`_held`), or appends to `_sink` during wake.
- The model for "redraw when data arrives without moving the highlight" is `on_rooms` (`:1239`). It remembers the text of the highlighted row, rebuilds the rows, finds that row again, sets `menus.sel`, and posts with `knob=True`. It is dropped if `self.state != "speaker"`, and it uses a search-number token to drop stale results.
- The facts do not notify the controller today. `app._do_facts` (`app.py:860`) fills `_facts`, `_artists` and `_rows` dicts and sends nothing back. The Dial re-posts after `VENUE_DELAY`. A `tape_rows` read is a plain dict lookup and returns None until the date is read.
- `Controller.lookup` (`app.py:251`) returns `("","")` if the date has no artists. Otherwise it calls `_ask(iso)` (queues `("facts", iso)` on `self.work`) when facts are None. It returns `artists[shownum % len(artists)], facts[0] if facts else ""`.

## 2. The end-of-show path and gates
- `on_ended` (`:342`) on playing, paused or ambient: `_close_ambient`, `play_state="ended"`, `_enter("paused")`, `_post_play(bump=True)`. On a menu level (state in `LEVELS`) only `play_state="ended"` is set; the origin is drawn from it on close.
- It does nothing on these states, because they are not in the tuple or not in `LEVELS`: dial, travel, tapes, notice, sleep, cantplay, setup, boot. Also, `tape` must be truthy. So a tour start on the Dial, the tape list or a notice needs new code in `on_ended`.
- `play_state` values: "stop", "play", "pause", "ended" (set at `:345`, `:349`). `_playing()` is true only for play or pause (`:518`).
- Stop on playing, paused or ambient (`_stop`, `:739`) sets "stop" and emits `stop`, so it is not an end.
- Travel:
  - On load success, `on_playing(tape)` (`:297`) drops a report that does not match `self.loading` (`_is_current_load`, `:290`: date plus `index` or `shownum`). It sets `self.tape`, `play_state="play"` and clears `loading`. It then enters "playing" only if `_arriving()` (state "travel", or the nowifi notice). If the state is "dial" it re-posts the Dial. In every other state (menu, tapes, notice) it does nothing visible, but `self.tape` and `play_state` are already set.
  - On failure or timeout, `step` (`:421-423`) calls `_cant_play` (state "cantplay", with a retry on Select via `_retry` `:653`). `on_player_error` (`:361`) also calls it, for travel only. On Dial the 20 s timeout calls `_cancel_load` (`:624`), which sets `loading=None`, emits `cancel_play` (and `stop` if a play was in flight), and sets `play_state="stop"` if reached or there is no tape.
  - For a no-network load, `on_no_wifi` (`:236`) shows a notice with kind "nowifi" over the load and retries every 10 s. It only acts when `state == "travel" and self.loading`.
- NO_AUDIO applies only to state travel or dial (`:421`). A load from a menu level has no timeout today, and there is no `_cant_play` path for a menu. The brief's "given up quietly on a menu level" needs new code.
- Does a load from a menu exist today? No. `_row_random` -> `_hold_play` -> `_start_travel` always does `self._enter("travel")` (`:604`), so the menu is closed. `_tapes_choose` also goes to Travel. The loading data is just `self.loading` plus `_pending["play"]`; `_start_travel` forcibly enters travel.
- `_cancel_load` and `_start_travel` both use `self.loading`. A second `_start_travel` with different keys emits `cancel_play` first (`:601-603`).
- Gates for a tour start (states or flags that mean a stop or setup is running):
  - "power" (Restart and Shut down), set at `_confirm_choose` (`:1408`). `_power_at` and `_restart` are set. `_player_stopping` (`:430`) is true for state in ("power","setup") or state "switching" with `self._switch is None` (band change).
  - "setup" (Wi-Fi). `_setup_begin` (`:1098`) sets `play_state="stop"`, so a tour check on `play_state=="ended"` is already false afterward. The code relies on state and `_setup`.
  - "switching" with `_switch` set is a speaker switch (`:1363`, `_speaker_switch`). With `_switch None` it is a band switch (`_artist_switch`, `:1332`).
  - "update" and `_update_final` (`:1286`).
  - `on_power` failure (`:1420`) sets `play_state="stop"` and returns to a notice and then the menu.
  - On restart, shutdown and Wi-Fi the confirm emits `save` and `halt` (`:1403-1404`).

## 3. Jack vs Sonos, SPEAKER and VISUALS
- The controller keeps `self.speaker` (`:178`). It is "This box" for the jack, otherwise the room name. It is set by `on_output(name)` (`:1391`: `name or "This box"`), and by `on_switched` on success (`:1382`: `output or "This box"`). `app.py:399-400` forwards the `output` message; the poster is at `app.py:615` (`self._speaker_name`).
- The menu already passes `self.speaker` into `main_rows`. Jack test: `speaker.upper() == "THIS BOX"`, which is the same test as `_speaker_current` (`:1188`) and the speaker row (`:1229`). The Tape also has `room` (`tape.room`, empty on the jack).
- `Tape.room` is set from `_do_play`; `on_switched` replaces it (`:1383`).
- Where the controller reads the jack's saved volume: nowhere today. Volume is not in the controller. `app._do_save` writes `adapter.volume()` (`app.py:856`), and `_saved.jack_volume` comes from `adapters.SavedState`.
- Emit mechanism: `_emit(name, *args, counted=True)` (`:488`) appends to `self._commands`. `counted` matters only for names in `COUNTED` (play, stop, pause, resume, jump_to, seek, switch), which raises `_pending`. The app calls `take_commands()` in `_dispatch` (`app.py:410-421`).
  - `cancel_play` is handled inline there. `play` gets `_cancelled` inserted.
  - `MENU_COMMANDS = ("visuals","discover","info","update","wifi")` (`app.py:50`) go to `self.menu_work` (the ui-menu worker). Everything else goes to `self.work` (ui-player).
  - Other emitted commands seen: `save`, `halt`, `artist`, `power`, `audio_device`, `seen_dial_hint`, `jump_to`, `seek`, `pause`, `resume`, `stop`, `switch`. A new volume command must be added to `MENU_COMMANDS`, or it queues behind a load on ui-player.
- VISUALS: `_row_visuals` emits `("visuals", self.visuals, counted=False)` and the app handler is `_do_visuals(on)` (`app.py:844`: sets `settings.visuals` and `ui_settings.save`). The controller reads `getattr(settings, "visuals", True)` at init (`:152`). A tour toggle copies this (a `getattr(settings, "tour", False)` default).
- SPEAKER row's value is `speaker`. Choosing opens the speaker level (`_row_speaker`).
- Important: `MAIN` is a pair table, `dict(menus.MAIN)[row.text]`. Row names must be unique. `main_rows` builds a `values` dict keyed by name (`menus.py:35`), so every new row needs a value there, and the rows loop uses `action == "tapes"` for muting.

## 4. Snapshot, playing Tape, "select on playing show"
- `self.model` is set in `on_loaded` (`:274`) from the adapters model. `model.snap` is the Snapshot. The controller uses `model.dates` (sorted ISO strings), `model.snap.artists` (iso -> artists), `model.snap.tapes` (iso -> count), `model.snap.year_counts()`, `model.fmtdate()`, `m.shownum`, `m.m/d/y + first_year`, `set_date(date, shownum=0)`, and `next_show()`.
- `self.model` is None until `on_loaded`; `on_snapshot` replaces the snapshot after an update.
- The playing Tape is `self.tape` (None until the first play). It carries `collection` (the artist, `tape.artist`), `date` (a `datetime.date`), `shownum` and `index`. `_view` (`:659`) uses `t.collection`.
- A tape picked from the list may be another artist's: `on_playing` calls `model.set_date(tape.date, tape.shownum)` (`:309`). The comment there says the picked tape "may be another artist's". `self.loading.shownum` is 0 for a list pick, with `tape=row`.
- The artist and `shownum` link: `lookup(iso, shownum)` returns `artists[shownum % len(artists)]` (`app.py:259`), so the snapshot artist index is the `shownum`.
- "Select on the show already playing goes back to it" on the Dial: `_dial_select` (`:552`):
  - `if self.tape and (m.date, m.shownum) == (self.tape.date, self.tape.shownum) and self._playing(): self._back_to_playing(now); return`.
  - The model's `date` is a `datetime.date`, compared with `tape.date`.
  - The `_playing()` requirement means that after "ended" or "stop" the same show reloads.
  - `_back_to_playing` (`:583`) does `model.set_date(...)` and enters playing or paused. `_tapes_choose` does the same with `t.sel == t.playing and self._playing()` (`:840`).
- RANDOM SHOW sets `model.set_date(datetime.date.fromisoformat(iso), 0)` before `_start_travel` (`:857`). `_tapes_choose` also sets the date first (`:843`). `_start_travel` itself does not set the model date, but `on_playing` does when arriving.
- Existing helper candidates in `states.py`: `_tapes_at`, `_row_collection(iso, row, default)`, `theme.band(collection, bands)` -> (screen name, accent, palette). Screen name is `theme.band(c, overrides)[0]` (see `menus.artist_rows`, `:66`).

## 5. Knob turns
- Knobs are "month", "day", "year" (`input.py:39`, `KNOBS`). There is no other knob.
- A turn event is `InputEvent("turn", knob, t, screen, direction, steps=1)` from `Input.step` (`input.py:191`).
- The only other turn event is the undo (`input.py:223`). When a knob press is accepted within the guard window, it sends `direction=-1 if total>0 else 1, steps=abs(total), undo=True`. So `steps` can exceed 1 only on an undo turn. This is consistent with the brief's "detents of 1 and of 3 steps" tests.
- `_handle` (`:401-405`) looks up `TURN[state]` and calls it with `(event, now)`. The screen token check at `:388` drops stale events. The press of a knob (day or year press) is a normal "press" or "tap" with control "day" or "year" (`_choosing`).
- Level TURN handlers:
  - `_menu_turn` ignores `steps` (one row per detent) and moves with `e.direction`.
  - `_tapes_turn` uses `e.direction * max(1, e.steps)`, clamped to `[0, len(ids)]`.
  - `_dial_turn` uses `e.direction * max(1, e.steps)`.
  - Any turn on any of the three knobs reaches the same handler; the control name is ignored in the menu levels. The Dial's turn on other screens (`_to_dial_turn`) uses the control name.
- Hold events and the music keys on a level: `_MUSIC` is spread into PRESS for menu, artist, speaker and confirm. TURN does not include info or update beyond closing.

## Risks and traps
- `_step_screens` (`:1457`) lists the idle-closing levels by name. A new level (`thisday`, `volume`) is not idle-closed unless added there. Also `LEVELS` is used for `on_ended` and `_return`, so the new levels must be in `menus.LEVELS` for `_return(left, ...)` to rebuild them, and for `on_ended` to set "ended" while they are open.
- `_post_level` has no branch for a new level: anything not "menu" or "confirm" goes to `ListMenu`, with `_artist_current` or `_speaker_current` for the `current` argument. A `main_menu` level needs its own branch (Static, as for "menu"). `_level_rows` falls through to `confirm_rows(menus.CONFIRMS[self._confirm][3])` for an unknown level, which would raise KeyError when `_confirm` is None.
- `Menus.open` resets `sel` on menu open; `_return` to a level keeps its `sel`. For "the highlight starts on the first row", `sel` must be reset on each open, because `sel` is sticky between opens within one menu session.
- The menu's origin: `_level_accent` uses `self.menus.origin` and `self.tape`; `_menu_close` returns to the origin state via `_show_state`, which redraws from `play_state` (so after "ended" it shows paused).
- Tour from a menu level: `on_playing` only enters "playing" when `_arriving()`. From a menu or the tape list, `on_playing` sets `self.tape` and `play_state` and does not redraw. `_start_travel` always enters travel. A tour load that "keeps the screen" cannot reuse `_start_travel` as is. `_cancel_load` and `step`'s NO_AUDIO branch only run for travel and dial, and `on_player_error` only for travel.
- `step` NO_AUDIO on "dial" calls `_cancel_load`, which sets `play_state="stop"` (if reached, or if there is no tape). That differs from "stays Ended". `on_playing` only accepts the report if `loading` matches, and `_cancel_load` sets `loading=None`.
- `_pending["play"]` and `_is_current_load` matter: a stale report is dropped. `on_ended` could fire for the old show after a new play has started; there is no guard on loading in `on_ended`.
- `on_ended` has no `loading` check, so a tour start during a running load must be guarded by the new code. `_start_travel` with a different key emits `cancel_play`.
- On Sonos, `on_ended` can come from a stop in the Sonos app during the last track (brief claim at `sonos.py:954-960`; I did not check it, it is out of my area).
- The `step` timers are not independent of state: `ended` + the state "paused" is checked for sleep at `:1473` (`state in ("dial","paused") and play_state != "play"`), after which the screen sleeps after `SLEEP_AFTER`.
- Brief claims about `app.py` lines (`_pick` `:669`, `_set_saved_volume` `:678`, `_do_save` `:849`, `wire_player` `:125`, `_menu_loop` `:908`) are outside my area; I checked only `lookup` `:251` (holds), `_do_facts` `:860` (holds), `_do_visuals` `:844` (holds), `_do_save` `:849` (holds), and `_do_play` `:647` (holds). `_dispatch` is at `:410`, which the brief does not give.
- Tests that pin 11 rows or the MAIN order will fail; the brief already covers this.

Relevant files:
- /Users/drayensor/dev/gizzstream/timemachine/ui/states.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/menus.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/app.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/input.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py
