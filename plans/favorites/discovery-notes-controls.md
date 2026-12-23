## Brief claims checked

Read at main = fc826bd. Scope: the states.py, menus.py and input.py facts. Paths are under `/Users/drayensor/dev/gizzstream/timemachine/ui/` unless noted.

| Claim | Verdict |
| --- | --- |
| `Controller._labels_for` at `states.py:620` gives labels on `dial`, `playing`, `paused` only | holds |
| Play/Pause random show, Day screen off, FFwd/Rewind seek, Select tape list | holds. FFwd/Rewind only with a tape loaded; Select only with 2 or more tapes |
| `_HOLDS` and `Controller.HOLD` at the foot of the file | holds (`states.py:1944-1946`) |
| Year has no hold; a Year press opens TODAY IN HISTORY on the Dial (`_dial_year`, `:744`) and does nothing on Playing or Paused | holds |
| A control with a hold label acts on release (`tap`), one without on press (`input.py`) | holds (`input.py:145-146`, `158-170`). The hold itself fires at 0.7 s while still down |
| `menus.MAIN` has 14 rows; `Controller._row_<action>` runs one | holds (`menus.py:13-15`, `states.py:1554`) |
| Levels in `menus.LEVELS`; THIS DAY is `_row_thisday`, `_thisday_choose`, `menus.thisday_rows` | holds |
| THIS DAY uses `main_menu` rows, band name over `year · venue` | holds (the venue is `...` until read) |
| `_confirm_choose` (`states.py:1807`) treats every confirm as one that stops the player: gives up the tour, emits `save` and `halt` | holds for every non-CANCEL choice |
| `App._do_play` (`app.py:699`) reads `archive.tape_dates[iso]`, `_pick` (`:726`) | holds |
| `on_playing` (`states.py:370`) sets the Dial's date to the show's | differs. It sets it only when arriving (Travel or the No Wi-Fi notice over it, `:384-386`) or on a quiet load where the Dial is not home (`:382-383`). A load the owner turned away from (state `dial`) leaves the Dial's date |
| `_is_current_load` (`:363`) matches by date and `shownum` or tape row | holds |
| A `Snapshot` (`adapters.py:32`) holds only the chosen bands | holds by reading (`Snapshot.of` copies `archive.dates` / `tape_dates`) |

## 1. Holds and labels

**Flow**
- `input.py:137-146`: on an accepted press, `InputModel.press` reads the screen token and then `hold_label(control)`, which is `Controller.label_for` (`states.py:210`, a plain read of `self._labels` from the input thread; wired at `app.py:542`). With no label it emits `press` at once. With a label it emits nothing yet.
- `input.py:193-213` `tick`: from 0.25 s, `hold_progress`; at 0.7 s, `hold_progress` 1.0 then `hold`, once. `repeat` only for ffwd and rewind.
- `input.py:149-170` `release`: before 0.7 s, `tap` (preceded by `hold_cancel` from 0.25 s), only if the screen token is unchanged.
- `states.py:546-580` `handle` / `_handle`: a stale token is dropped; `hold_progress` calls `renderer.hold(label)` once and sets `_bar`; `press` and `tap` use `PRESS`; `hold` and `repeat` use `HOLD`; `hold_cancel` only ends the bar. While `_bar` is set, `_post` keeps the newest request (`:227-228`); `_bar_ended` posts it. `_bar` is cleared before the hold handler runs, so a notice posted from a hold goes out at once.

**`_labels` is recomputed** in `_enter` (`:617`), `_post_dial` when state is `dial` (`:677-678`), `_dial_stop`, `_toggle`, `_cancel_load`, `_give_up_tour`.

**What changes for Year**
- `_labels_for` (`:620-629`): add `labels["year"]` = SAVE or REMOVE when the screen has a show. Dial: `model.tape_available()`. Playing and Paused: `self.tape`.
- `_HOLDS` (`:1944`): add `"year"`. All three HOLD tables are copies of it.
- `PRESS` needs nothing. Dial: `"year": "_dial_year"` (`:1918`) now arrives as a `tap`. Playing and Paused have no `year` entry, so a tap there does nothing, as today.
- "Paused" includes Stopped (`play_state "stop"`) and End of show (`"ended"`): same state, so they get the hold too while `self.tape` exists.
- Unchanged: Ambient has no labels, so Year there is a `press` that closes to Playing (`_ambient_press`, `:1250`). Menu, tapes and bandpick use Year press as choose (`_choosing`, `:1911`).
- `_labels_for` already runs during `_enter("boot")` (`:187`) before `_reset_play`, hence `getattr(self, "tape", None)`. A favorites seam has to be set before that line or guarded the same way.

## 2. THIS DAY end to end (model for the Favorites list)

- **Row:** `menus.MAIN` name/action pair; value from `main_rows` (`menus.py:50-66`, `values` keyed by name); facts gathered in `_menu_facts` (`:1465`). `_menu_choose` (`:1549`) maps row text to `_row_<action>`.
- **Open:** `_row_thisday` (`:1614`) copies `snap.shows_on(month, day)` into `self._this_day` (tuples `(iso, shownum, artist)`), sets `menus.sel["thisday"] = 0`, `_enter("thisday")`, `_post_level`.
- **Rows:** `_level_rows("thisday")` (`:1487-1490`): names from `theme.band`, venues from `lookup(iso, shownum)[1]` (which queues the facts read), then `menus.thisday_rows` (`menus.py:69`) adds BACK.
- **Draw:** `_post_level` (`:1516-1517`) posts `Static("Menu", screens.main_menu(rows, sel, acc, "This day"))`. Accent from `_level_accent` (`:1497`).
- **`current`:** THIS DAY does **not** pass it, so it shows no dot. `main_menu(..., current=<row index>)` (`screens.py:732`) is used by the Tapes list (`tape_list(current=playing)`, `_open_tapes` `:1022`). `list_menu` takes the row *text* instead (Artist, Speaker).
- **Highlight:** an index in `menus.sel[level]`; `_menu_turn` (`:1530`) calls `Menus.move` / `next_row`, one row per detent.
- **Facts while open:** `on_facts` (`:1630-1631`) calls `_post_level("thisday", knob=True)`. The row set is fixed at open, so the index stays on the same show. Nothing re-anchors by identity here. The only keep-the-row-across-changes code is `on_rooms` (`:1579-1596`, matches by row text). A Favorites redraw where the list can change needs that kind of seam.
- **Throttle:** level redraws have none. The only once-a-second rule is in `_post_play` (`:895`, `_last_post`).
- **Idle:** `_step_screens` (`:1873-1878`): a literal tuple of state names, `MENU_IDLE` 30 s from `max(_touched, _entered)`, then `_menu_close`. Redraws do not reset it.
- **Stop** → `_menu_close` → `_show_state(menus.origin)`. **Month** → `_menu_back` → `_return("menu")`. **Music buttons** → `_MUSIC` (`:1908`): `_menu_toggle`, `_menu_skip`, with no redraw. So a dot or a row depending on play state does not refresh by itself.
- **Pick:** `_thisday_choose` (`:1636`): index past the list means back; if the same `(iso, artist)` is playing or paused, `_back_to_playing`; else `model.set_date(date, shownum)` then `_start_travel`.

**Places a new level must be added:** `menus.LEVELS` (used by `on_ended` `:461`, `_dial_home` `:500`, `_return` `:1282`), `TOUR_QUIET` (`:79`), `PRESS`, `TURN`, the idle tuple (`:1873`), `_level_rows` (its fall-through returns confirm rows, `:1495`), `_post_level` (its fall-through builds a `ListMenu`, `:1521-1523`), `menus.MAIN`, `main_rows`.

**Tests that pin the menu:** `test/test_this_day.py:298,331,358-375` and `test/test_ui_menus.py:685-702` call `main_rows` with today's keywords. `test_ui_menus.py:687` indexes `[5]` for TAPES; a row after RANDOM SHOW shifts it to 6.

## 3. Confirm flow and notices

**Confirm**
- `_confirm_open(what)` (`:1718`): `self._confirm = what` (`"restart"`, `"shutdown"`, `"wifi"`), `menus.sel["confirm"] = 0`, `_enter("confirm")`, `_post_level`.
- `menus.CONFIRMS[what]` = `(title, question, note, yes)`; `confirm_rows(yes)` = `CANCEL`, `YES`. Drawn by `screens.confirm` (`screens.py:808`); a note wider than 155 px wraps to two smaller lines.
- `_confirm_choose` (`:1807`): row 0 → `_menu_back` → **the main menu, not the origin**. Otherwise a guard returns for unknown `what` (`:1812`), then `_give_up_tour()`, `("save",)`, `("halt",)`, then `_setup_begin` (`("wifi","menu")`) or state `power` (restart: `Boot` then `("power","reboot")`; shutdown: `ShutDown` then `("power","poweroff")`).
- Month → `_menu_back` (main menu). Stop and 30 s idle → `_menu_close` → `_show_state(menus.origin)`.

**What a remove confirm needs (seams)**
- Its own branch before the guard at `:1812`, with no `_give_up_tour`, `save` or `halt`.
- Its own return target, for CANCEL, Remove, Month, Stop and idle. All current exits assume the menu.
- A defined `menus.origin` when opened by a hold. `menus.open()` runs only in `_menu_open` (`:1457`), so from a hold `origin` is None or stale. `_level_accent` (`:1498`), `_dial_home` (`:501`), `on_power` (`:1841`) and `_menu_close` read it.
- `_show_state` (`:1001`) knows only screens; anything else falls to the Dial. Returning to a list level goes through `_return` (`:1280`).
- A title: ruling 6 gives question, note and buttons but no title for `CONFIRMS`.

**Notices**
- `show_notice(title, message, hint, seconds, left=None, color=None, kind="text")` (`:1271`): sets `Notice(kind, left or self.state, until)`, `_enter("notice")`, posts `screens.notice` (default colour amber). The `NOTICES` table (`:66`) is for the fixed ones.
- Closed by any button (`PRESS["notice"]`) or knob turn (`TURN["notice"]`), and the control does nothing else. `_step_screens` (`:1860-1862`) closes it when `until` passes.
- `_notice_close` (`:1295`) → `_return(left)`: a level re-enters and redraws; `boot` and `setup` are special; else `_show_state(left)`.
- A 2 s save notice is one `show_notice(..., 2.0)` call from the hold handler. It emits no command, so the music is untouched.

## 4. Which show each screen is about, and every way one starts

**State**
| Screen | Show | Tape identity known to the Controller |
| --- | --- | --- |
| Dial | `model.date` + `model.shownum` (artist index in `snap.artists[iso]`) | none. `tapes_of(iso)` gives identifiers (placeholders `tape1..` until facts are read), `artists_of(iso)` the band per row |
| S24 band pick | `_bandpick.iso`, `.sel` (becomes `shownum`) | none |
| Tapes list | `_tapes.iso`, `.ids`, `.sel` (row), `.playing` | `ids[sel]` |
| Playing, Paused, Stopped, End | `self.tape` (`Tape`, `:83-97`: `collection`, `date`, `shownum`, `index`) | **`Tape` has no identifier**. Only `app.py` has it (`self._playing[0]`, `self._tape`, `:716-717`) |

- A turn resets `shownum` to 0. A Day press (`_dial_day` → `next_show`) steps to the next band on the date. With one band on a date `shownum` is always 0 (`set_date` takes it modulo the band count).
- Select on a date with 2 or more bands opens S24 with the highlight on `shownum` (`_open_bandpick`, `:1064-1066`). That is "the band Select would play".
- "The tape Select would play" = the app's `_pick` (`app.py:726`): the first tape of that artist in tape order. The Controller can derive it only from `tapes_of` and `artists_of` after facts are read (inference).

**Ways a show starts**
| Way | Where | Identifies the load by |
| --- | --- | --- |
| Dial Select | `_dial_select` `:723` → `_start_travel` | iso, shownum |
| S24 pick | `_bandpick_choose` `:1085` | iso, `b.sel` as shownum |
| Tapes pick | `_tapes_choose` `:1043` | iso, 0, `tape=row` |
| Hold Play and menu RANDOM SHOW | `_hold_play` `:1099` / `_row_random` | random iso, shownum 0 |
| THIS DAY | `_thisday_choose` `:1636` | iso, shownum |
| Tour, from Playing/Paused/Ambient | `_tour_next` `:476` | `snap.next_show(tape.collection, iso)` → iso, shownum |
| Tour, from a quiet screen | `_tour_quiet` `:483` | the same, `Loading(..., quiet=True)`, no Travel |
| Retry after Couldn't play | `_retry` `:859` | `loading.iso`, `.shownum`, `.tape` |
| No Wi-Fi retry every 10 s | `_step_screens` `:1863-1866` → `_emit_play` | the same `loading` |
| A tour load the owner then picks | `_start_travel` `:783-790` | reuses the in-flight play, no second `play` |
| Speaker switch | `app._do_switch` `:807` | reloads the same tape object; not a new pick |
| Play after Stop | `_toggle` → `resume` | no new load |
| Boot | nothing plays (`on_loaded` `:299`) | |

- `Loading = (iso, shownum, started, tape, quiet)` (`:111`). The command is `("play", iso, shownum[, row])` (`_emit_play`, `:805`).
- Load identity is compared as `(iso, shownum, tape)` at `:784` and `:792`.
- `on_playing` accepts a report when `tape.date` equals `loading.iso` and either `tape.index == loading.tape` or, with no row, `tape.shownum == loading.shownum` (`:363-368`). The app builds the report at `app.py:719-720` (`shownum = artists.index(tape.artist)`, `index = tapes.index(tape)`).
- Inference: swapping in the saved tape inside `_pick` when `row is None` stays compatible with this match, since only shownum is compared. A favorite of a band not chosen needs its own identity in `Loading` and in the command, and a matching rule in `_is_current_load`.

## 5. Places that assume the loaded or requested show belongs to the chosen bands

For a band not chosen, `App.lookup` (`app.py:265-273`) returns `("", "")` if the date is not in the snapshot. If another, chosen band played that date, it returns **that band's** name and venue.

| Place | What goes wrong for such a favorite |
| --- | --- |
| `_start_travel` `:777-780` | Travel view's band, venue and tape count come from `lookup` and `snap.tapes` |
| `app._warm` `:332-345` | Landing and art are built for the looked-up band |
| `on_playing` `:383`, `:386` | `model.set_date(tape.date, tape.shownum)` moves the Dial |
| `_back_to_playing` `:767` | moves the Dial. Reached from the idle return (`_step_dial` `:711-712`), Dial Select, Tapes, S24 and THIS DAY |
| `_to_dial_turn` `:830-831` | sets the Dial to the tape's date before turning. Ruling 7 and H4 want the chosen band's Dial |
| `_dial_select` `:733` | compares only `(date, shownum)`. A foreign show on the same date as a chosen band's show collides, and Select returns to the favorite instead of starting that show |
| `_bandpick_choose` `:1090` | the same collision (`_thisday_choose` also compares collection, so it is safe) |
| `_focus_iso` / `_tapes_here` / `_labels_for` `:627` | Playing would offer HOLD: PICK A TAPE for the chosen band's tapes on that date |
| `_menu_facts` `:1467-1468`, `_row_tapes`, `_open_tapes` `:1022` | TAPES row and list show the other band's tapes, and `tape.index` marks a wrong row |
| `_leave_cant_play` `:846-847` | a failed favorite load would move the Dial to its date |
| `_thisday_choose` `:1645`, `_hold_play` `:1109`, `_bandpick_choose` `:1093`, `_tour_next` `:480` | `model.set_date` before travel. A favorite start must not copy this step |
| `_tour_pick` `:474` | works already: `next_show` returns None for an artist not in the snapshot, so it ends on End of show. It would not if that band is in the snapshot |

**Not affected (by reading):**
- `_view`, `_post_play`, `on_position`, `on_player_idle`, `on_switched`, `_do_switch`, `_do_save`.
- Ambient: `viz.show_scenes(view.collection, ..., self.bands)`, where `bands` is the settings overrides, not the chosen list.
- `_level_accent` from a Playing origin.
- Startup: `app._first_date` (`app.py:562-570`) sets the saved date and, if the snapshot lacks it, moves to the next show date (wrapping to the first). If a chosen band has that date, the Dial opens on that band's show. Nothing reloads the saved tape.

## Heart and favorite-state seams (states side only)

- `ShowView` is built at `_post_dial` `:683` (Dial), `_view` `:872` (Playing, Paused, Stopped, End, Ambient) and `_start_travel` `:780` (Travel, excluded by ruling 3).
- The Controller takes its archive knowledge as injected callables (`tapes_of`, `artists_of`, `tape_rows`, `facts_known`, `:152-153`); a favorites read would follow that pattern.
- Background results arrive as inbox messages dispatched in `app._receive` (`:368-438`) to `on_*` methods.
- Ruling 6's "delete only once unloaded" has no existing signal: Stop leaves the show loaded, and only a new load or a switch replaces it.

## Risks and open questions

**Verified by reading**
1. **A show ending under a notice is lost when tour is off.** `on_ended` (`:456-462`) updates `play_state` only in playing, paused, ambient or a menu level. In `notice`, it stays `"play"` and the return draws Playing. This exists today for other notices; the 2 s save notice adds a way to hit it. With tour on, `notice` is in `TOUR_QUIET`, so the next show loads.
2. **Year label can be stale on the Dial.** `input.py:138` reads the label before the knob-press undo turn at `:144`, and it may also precede queued turns. So SAVE/REMOVE can be for the pre-undo date, and the hold handler must re-check the show and its favorite state itself.
3. **Year press now waits for release**, and is dropped if the screen token changes while held (R11).
4. **A hold is ignored if the screen changes while held**, for example the show ends or a load lands (`:558`).
5. **Favorite state changes do not refresh labels by themselves.** Labels refresh on `_enter` and Dial posts. A save returns through `_show_state` → `_enter`, which covers the hold path.

**Inferred, not run**
6. A SAVE/REMOVE answer for the Dial before facts are read has no reliable tape identifier (`tapes_of` returns placeholders).

**Open for the architect or orchestrator**
- Does the 30 s idle Dial still return to Playing for a foreign favorite, without moving the Dial? Ruling 7 says "the Dial is not moved to its date and shows now-playing as usual".
- Where "asked from" leads for Month, Stop and idle on the remove question, as opposed to Cancel and Remove.
- The confirm title for remove.
- "The show of the screen the menu opened from": `_menu_iso` / `_focus_iso` give only a date. From the Dial you also need `shownum`. From the Tapes list, Month is not wired to the menu: `PRESS["tapes"]["month"]` closes the list, although `docs/ARCHITECTURE.md:222` says Month opens the menu there, so that doc line is stale.

Not checked here: drawing, Archivary, the players, and the test suite beyond the pins listed. Nothing was run.
