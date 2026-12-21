# Discovery notes: artists-fixes, Dial / Couldn't play / speaker switch

Read-only. I stopped early at the turn limit. Anything marked "not checked" was not read. I ran no code, so every claim about behaviour is from reading.

## Brief claims checked

- **Year knob, class name: differs.** The brief says `adapters.DialModel.turn`. There is no `DialModel`. The class is `DateModel` (`ui/adapters.py:89`), and `turn` is at `:127`. `_skip_empty_dates` is at `:170` (holds). The year-knob `else` branch is at `:196-200` (holds). A year with no show leaves `target` None (`:201`), so the date rests empty (holds).
- **Pinning tests: holds, with extras.**
  - `test_date_parity__empty_year_is_passed_through` is at `test/test_ui_app.py:3483` (holds).
  - `test_year_knob_into_empty_year_keeps_month_and_day` is at `test/test_harness.py:107` (holds). It tests the classic reader and stays.
  - More tests also pin the pass-through (see item 5).
- **Why the bars change: holds.**
  - `_post_dial` is at `states.py:674`. It calls `self.lookup(iso, m.shownum)` at `:680`.
  - `App.lookup` is at `app.py:261`. It returns `("", "")` when the date has no artists (`:263-265`).
  - `_year_span` is at `screens.py:323`. Bar color is `acc` (`:429`), dimmed at `:433`, read from `band(s.collection)` at `:364`.
  - `year_range("")` is None (`theme.py:257-266`), so the span falls back to the recorded years only.
  - `_combined` is at `states.py:186`, set at `:306` and `:352`. It is `snap.show_counts()` only when `snap.bands() > 1` (`:324`), so ALL BANDS is unaffected (holds). The line range `screens.py:425-432` is now `:428-432`.
- **Couldn't play: holds.**
  - `_cant_play` is at `states.py:834`. The hint at `:839` is "Press SELECT to try again".
  - The `cantplay` press table is `{"select": "_retry"}` at `:1907`. The turn table maps `cantplay` to `_to_dial_turn` at `:1930`.
  - `screens.notice` is at `screens.py:839`. The hint is 12 px Inter Medium, muted, wrapped to 2 lines at width 150 (`:856-859`).
  - The brief's table range `:1899-1935` is right.
- **Speaker switch: holds.**
  - `map_track` is at `app.py:167-173`. It is called only at `app.py:821`, inside `_do_switch`.
  - No test names `map_track`. A repo-wide search found only plan files.
- **Decision numbers: not checked.** I did not open `plans/artists/AMENDMENTS.md`.
- **Not in my area, not checked:** scrape fields, Collecting and the archive reader.

## 1. Year knob (rulings 1, 2, 11)

**Who shares the code**
- `DateModel` is used by the Controller through `self.model`. Callers of `turn`:
  - `_dial_turn` at `states.py:714` is the only production caller. It passes `PART[e.control]` and `direction * max(1, steps)`.
  - `_to_dial_turn` at `states.py:826` reaches `_dial_turn` from Travel, Playing, Paused, Cantplay and Ambient. The new rule therefore applies on all of those screens too.
- Day and Month share `_skip_empty_dates`. Only the `else` branch (year) needs to change.
- `set_date` (`adapters.py:142`) does not skip. The saved date, THIS DAY, tape list and band pick all use it. That is how an empty date is still reachable.
- TODAY press: `_dial_year` at `states.py:742` uses `set_date`, not `turn`. It is unaffected.
- `DateModel` also feeds `next_show`, `next_date` and `replace_snapshot` (`adapters.py:109`), which do not call `turn`.

**What "shows for the chosen bands" means in the snapshot**
- `Snapshot.of` (`adapters.py:42`) copies from `archive.dates` and `year_list()`. The archive only loads the chosen collections.
- So `snap.dates` and `snap.years` already are the show dates and years of the chosen bands. For ALL BANDS they are the union.
- The model needs nothing band-specific. Use `sorted(snap.years)`, or derive years from `dates`.
- The knob bounds `first_year` and `last_year` come from `_year_range` (`adapters.py:104`): min and max of `snap.years`.
- `y` is an offset from `first_year`.

**Edge cases the rulings leave open**
- *Behaviour:* the current year may itself be a no-show year, reached by `set_date` or a saved date.
  - Ruling 1 says "next year in the direction turned". Take the next show-year strictly after (or before) the current year, whether or not the current year has shows.
  - Use bisect on the year list, not the clamped `y + steps`.
- *Behaviour:* clamping at the ends.
  - "Past the first or last show-year the date stays where it is."
  - With `steps=3` and only 2 show-years left, it is open whether it moves to the last show-year or does not move at all.
  - Today's clamp semantics move to the end. The classic reader clamps the same way.
  - Pick one and say so in the tests.
- *Detail:* the landing rule is "first show at or after the current month, else the year's last show". That is the existing code at `:197-200` and can be reused.
- *Detail:* `self.shownum = 0` is reset in `turn` (`:138`). The ALL BANDS multi-band date index stays 0.
- *Detail:* the settle and VENUE_DELAY timer at `states.py:718` is unchanged.

**Callers that depend on pass-through of empty years**
- No production caller depends on it, except that `_dial_turn` and `_post_dial` render an empty date.
- Tests do depend on it (item 5).

## 2. Footer (ruling 2)

**The chain today**
- `_post_dial` (`states.py:680-688`) builds `ShowView(collection, ...)` from `lookup`. On an empty date `collection` is "".
- `screens.dial` then calls `band("")`. That gives a derived hash color and a name made from "" (`theme.py:216-228`). It also calls `year_range("")`, which is None.
- Result: the span is recorded-years only and the bar color is the derived color.
- `combined` is only passed when there is more than one band, so ALL BANDS is stable.

**Where a one-band app can learn its band on an empty date**
- `snap.artists.values()`: with `snap.bands() == 1` (`adapters.py:71`) any date's first artist is the band.
  - This is the same string `lookup` returns (`app.py:269`: `artists[shownum % len]`).
  - It is the only source that is guaranteed to match what a show date gives.
- `Controller.chosen` is set at `app.py:374`, but those are collection ids. They may differ from the `t.artist` strings, so do not use them.
- `App._snap` is not visible to `_post_dial`. Use `m.snap`.

**Where to make the change**
- Make it in `_post_dial` (or in a helper that feeds `screens.dial`), not in `screens.dial`'s default path.
- The reference samples `S04c-dial-noshow` and `S04d-dial-noyear` (`ui_samples.py:151-152`) call `screens.dial` directly with `replace(GD, date=...)`. The collection is kept, so they stay byte-equal whatever `_post_dial` does.
- `test_artists.py` pins `_year_span` at `:1688-1742`. `_year_span`'s signature and results must not change.

**What else on the Dial reads `s.collection` on an empty date**
- *Behaviour, flagged:* the top-left band name (`screens.py:378`: `name.upper()` from `band(s.collection)`) is wrong or blank on an empty date today.
- Day-dot accent (`:423`, `acc`) changes the same way.
- If `_post_dial` passes the band as `ShowView.collection` on empty dates, name and dots also change from the derived color to the real band.
  - Ruling 2 limits itself to the footer ("No other behaviour changes").
  - Whoever builds it must decide. Options: pass the real band for everything (arguably a fix, but not requested), or add a separate footer-only collection.
  - Either way the Dial for an empty date needs a test.
- Venue text is already suppressed on an empty date (`states.py:681`: `venue if settled and has`).
- `_level_accent` (`states.py:1484`) uses `lookup` on the model date. The menu accent on an empty date is the derived color. Not in ruling 2, so leave it.
- Not checked: `states.py:1015` (tape list accent) and `ambient`. I did not check whether other screens call `lookup` on an empty date.

**Reference pictures showing an empty date**
- `S04c-dial-noshow` and `S04d-dial-noyear` (`ui_samples.py:151-152`). They must stay byte-equal under ruling 12.
- No other reference was checked.

## 3. Couldn't play (ruling 7)

**How it is reached**
- `on_player_error` (`states.py:529`) sends a Travel-state load to `_cant_play`. A load with `quiet` True gives up silently instead.
- The 20 s timer is at `states.py:594-596` (`NO_AUDIO` = 20, `:32`).
- `_cant_play` (`:834`) takes `iso` from `loading.iso`, or from `model.fmtdate()`. It enters `cantplay` and posts `Static("CantPlay", notice(...))`.
- It does not clear `self.loading`.

**Key tables** (`states.py:1899-1933`)
- `PRESS["cantplay"] = {"select": "_retry"}`.
- `TURN["cantplay"] = "_to_dial_turn"`.
- `_to_dial_turn` (`:826`) does `_reset_dial_bits`, `_enter("dial")` and `_dial_turn`. It does not clear `loading`.

**Idle timers**
- None apply to `cantplay`:
  - sleep needs state `dial` or `paused` (`:1874`);
  - the notice timer needs state `notice`;
  - `IDLE_RESET` (30 s) is only checked in `_step_dial`.
- The 20 s `NO_AUDIO` check is the only one that touches a leftover `loading`. It fires in `travel` and `dial` only (`:594`).
- Tokens: `event.screen` must equal `self.screen` (`:558`). `_enter` bumps `_n`, so each new screen invalidates held events.

**Trap 1: the leftover `loading`**
- After a failed load `loading` stays set, with an old `started`.
- When a knob or any path returns to the Dial, the next `step` runs `_cancel_load` (`:594-598`). That emits `cancel_play`, and `stop` if `_pending["play"]` is still truthy.
- This is pinned by `test_ui_app.py:698-722` and `:739-757`. Those tests do `rig.after(25)` and then a knob. They expect `cancel_play` and `loading is None`.
- For Stop on `cantplay`:
  - Call `_cancel_load()` before `_enter("dial")`. `_cancel_load` posts the Dial only when `state == "dial"` (`:822`), so post the Dial explicitly afterwards.
  - This also handles a late `playing` report. A leftover `loading` would let a late report start `on_playing` in `cantplay`; `_cancel_load` clears it and `_is_current_load` then drops the report.
  - Existing test `test_show_end.py:831-842` pins "try again: its play runs although the first never reported".
- `_cancel_load` sets `play_state = "stop"` only if the play reached the player or no tape is loaded (`:817`). An earlier show keeps playing otherwise. Keep that.

**Stop must open the Dial on the failed date**
- `model.fmtdate()` normally equals `loading.iso`, because every `_start_travel` caller does `set_date` first (`:383, :480, :1032, :1075, :1091, :1627`).
- Still, set it explicitly: `model.set_date(fromisoformat(loading.iso), loading.shownum)`. Do this before `_cancel_load` clears `loading`.

**Month from `cantplay`**
- `_menu_open` (`:1436`) does `menus.open(self.state)`, so origin would be "cantplay".
- Menu close goes through `_show_state(origin)` (`:983-994`). `cantplay` falls into the `else` branch and opens the Dial, not Couldn't play. So "closes to the Dial" falls out naturally.
- Origin "cantplay" has consequences:
  - `_dial_home` (`:489`) returns False, so a quiet tour load would move the Dial date.
  - `_menu_iso` and `_level_accent` fall to the model date, which is fine.
  - `_open_tapes(origin, "menu")` and `show_notice(..., left=origin)` return through `_show_state`. They work.
  - `on_power` rewrites only `playing` and `ambient` origins.
- The leftover `loading` also sits behind the menu. `NO_AUDIO` ignores the menu states, so it fires when the Dial returns.
- Cleaner option: Month on `cantplay` calls `_cancel_load()`, `_enter("dial")` and then `_menu_open`, so the origin is "dial". It is the same behaviour as Stop plus the menu.
  - *Behaviour:* the ruling says "as from the Dial", which supports this.
  - *Detail:* the ruling does not say whether the load is cancelled.

**What a failed load leaves**
- `self.tape` and `play_state` are those of an earlier show, if any (tests `:689-757`).
- The staged date is `model`.
- `loading` is still set, with `shownum` and `tape` row.

**Other notices that share `screens.notice`**
- The hint string is inline at `states.py:839`. It is not shared.
- Other callers: `NOTICES` (`:66-70`: sonos, rollback, nowifi), `show_notice` for Wi-Fi (`:1362, :1378`), speaker changed and failed (`:1779, :1782`), restart/shutdown refused (`:1828`), and `render.py:961` (Screen trouble).
- None of them share this hint.
- Changing the hint text does not touch any other notice, but it does touch `S18-fetch-failed`.

**S18 sample**
- `ui_samples.py:197` is `screens.notice("Couldn't play", "This show didn't load", "Press SELECT to try again.")`.
- The message there differs from the controller's (a date). It also ends with a period.
- Reference files:
  - `test/reference/ui/screens/S18-fetch-failed.png` is the test reference.
  - `plans/ui-engine/design/reference/screens/S18-fetch-failed.png` is the design copy.
  - `ui-renders/screens/S18-fetch-failed.png` is another copy.
  - Which of these the screens test compares was not fully checked (`test_ui_screens.py:512, :1858-2022`).
- The sample hint must become the new string for the picture to change.

**Hint glyphs and wrapping**
- `·` (U+00B7) appears already in the THIS DAY rows (`menus.py:74`; `docs/UI.md:1062`). Those rows use a different font weight and size, so it is not proof for Inter Medium 12.
- Inter is a full Latin-1 face, but I did not run a glyph check (cannot run code). Hand this to the tests.
- `text.wrap` (`text.py:23`) splits on spaces. The `·` is its own word, and it may land at a line start or end. Check the picture.
- Width is `W-10 = 150`.

**Reaching Couldn't play without the network**
- The 20 s timer, a player error, or `on_player_error` in a test.
- On a box: a date whose only tape has no tracks. A cached item (not downloaded) that exists on the card but has no audio would hit `insert_tape` and fail without the network. I did not verify how `_do_play` reports that failure (`app.py:688-713`), nor whether it posts `player_error`. Not checked.
- On a stuck jack: `test_show_end.py` uses `StuckJack`.
- Unplugging Ethernet gives No Wi-Fi (`nowifi`), not Couldn't play.

## 4. Speaker switch (ruling 10)

- `map_track(old, new, track)` is at `app.py:167-173`.
  - If `old != new`, `0 <= track < len(old)` and `old[track] in new`, it returns `new.index(old[track])`, the first occurrence.
  - Otherwise it clamps `track` into `0..len(new)-1`.
- The only caller is `_do_switch` (`app.py:821`).
  - `old_titles = titles_of(self._adapter.player)` (`:804`) is the old player's `tape.tracks()`.
  - A Sonos player lists only what is queued through `_TapeView` (`sonos.py:420-438`). Set breaks are dropped there.
  - The controller's `track` indexes that same list, so occurrence counting in the old list is consistent.
- `on_switched` (`states.py:1761`) applies `titles` and `track` to the screen.
- Edge cases for ruling 10:
  - Count the occurrences of `old[track]` among `old[:track+1]` to get k. Apply the same count in `new`.
  - *Behaviour:* the ruling says "falling back to the same index rule as today" when the new list has fewer occurrences. This is ambiguous. It could mean first occurrence, last occurrence, or a clamped index. Choose one.
  - When `old == new`, return `track` unchanged (existing guard).
  - Dropped tracks before and between the two "Jam"s change the index. The k-th rule covers this.
- Existing tests: none on `map_track` itself. Search for `_do_switch` tests was not done.

## 5. Tests to update or reuse

**Pin the old Year pass-through** (updated, not deleted, under ruling 11)
- `test/test_ui_app.py:3483` `test_date_parity__empty_year_is_passed_through`.
  - Asserts `model.date.year == 1970 and not model.tape_available()` after one `("y", 1)` from 1969-03-05, and parity with the real reader.
  - With the new rule the model jumps to 1971.
- `test_ui_app.py:3476` `test_date_parity__day_month_and_year_sequences` (`y` x3, back x3, and mixed).
  - `run_parity` asserts model equals the real reader after every turn (`:3472`). Once the model skips years, it diverges at the first year turn into 1970.
- `test_ui_app.py:3517` `test_date_parity__leap_day_follows_the_reader`: `("y", 1)*3` on a fixture with 1969 and 1972 only.
  - The same divergence. The fixture is `FakeArchive` with 1969-02-28, 1969-03-03, 1972-02-29 and 1972-03-03.
- `test_date_parity__clamp_no_wrap` (`:3506`) uses only months and days. It is unaffected.
- The `archive` fixture (`conftest.py:379`) has shows in 1969 and 1971 only, so 1970 is empty.
- `test_harness.py:107` (the classic reader) stays.
- Fix idea for `run_parity`: for `y`, step the real reader until it lands on a show year, or compare only after the model's detent count.

**Year turns elsewhere**
- `rig.turn("year"...)` is used in many Controller tests (`test_ui_app.py:383, :412, :414, :501, :707, :720, :751, :2122, :2249`; `test_fix_pack.py:1515-1730`; `test_this_day.py:460`; `test_ui_menus.py:569`; `test_ui_input.py:1269`).
- I did not read them. Each may assume a one-step move onto an empty year, or a particular date after a year turn.
- Run the full suite and read each failure.
- `FLOW_DATES` (`test_ui_app.py:293`) is 1969, 1971, 1972, 1977.
- `test_ui_app.py:696-722` and `:739-757` use `turn("year")` just to leave Couldn't play. They will still pass if the new Year rule moves to a real show-year.

**Pin the old Couldn't play hint and buttons**
- `test_ui_app.py:2520` `test_notices__couldnt_play_is_never_timed_select_retries_a_knob_opens_the_dial_others_do_nothing`.
  - `:2527` asserts the hint "Press SELECT to try again".
  - `:2531-2533` presses `play_pause, stop, ffwd, rewind, month, day, year` and asserts the state stays `cantplay`, nothing is posted and there are no commands. Under ruling 7, `stop` and `month` now do something, so the loop must drop them.
  - `:2534-2539` also pins Select to retry and `turn("month", 1)` to the Dial. Both stay.
- `test_ui_app.py:475-486` (20 s then Select) and `:488-493` (player error) stay as they are.
- `test_show_end.py:831-842` and `:1160-1171` keep working (no Stop or Month).
- `test_this_day.py:756` sets `state = "cantplay"` by hand and checks tour. It is unaffected.
- `ui_samples.py:197` changes (ruling 12).
- `docs/UI.md:850` describes the screen. Update it ("Select retries; a date knob goes to the Dial").

**Other tests that touch the area**
- `test_artists.py:1685-1746`: `_year_span` and `footer` (a helper there, not read). Must not break.
- `test_artists.py:1859-1872` and `test_ui_screens.py:505` list the reference names.
- `test_fix_pack.py:1771-1831` pins S04g and S04h.

**Fakes and fixtures for `test_artists_fixes.py`**
- `test/conftest.py`: `FakeArchive`, `FakeTape`, `archive` and `encoders`. They are enough for `DateModel` and `Snapshot.of` (it needs `dates`, `tape_dates` and `year_list`).
- `test_ui_app.py`: `FlowRig` (with `.dial()`, `.go_to()`, `.press()`, `.turn()`, `.after()`, `.start_show()`), `HoldRig`, `make_app`, `open_dial`, `RecordingRenderer` and `AppClock`. Helper `nt_shows` checks notice text.
- `test_ui_app.py:293`: `FLOW_DATES`.
- `test/ui_fakes.py`: `MENU_DATES`.
- `test_this_day.py` has `MenuRig`.
- `test_show_end.py` has `Rig`, `slow_rig` and `StuckJack` for the full App stack.
- For an Osees-shaped Snapshot: build `adapters.Snapshot(dates, {d: ("Osees",)}, {d: 1}, years)` directly. Its `Snapshot` signature is `(dates, artists, tapes, years, band_tapes)`.
- Controller `lookup` must also be faked to return `("", "")` on empty dates, as `App.lookup` does.

## Traps and open edge cases

Behaviour-level:
1. Stop (and Month) on Couldn't play must not leave `loading` set (see item 3, trap 1).
2. Empty-date footer: only the footer is in the ruling. Passing the real band into `ShowView.collection` also changes the band name and the day-dot color.
3. Year knob clamping with `steps` greater than the show-years left.
4. A current year with no show: "next in the direction turned" must be defined as strictly after.
5. `map_track` fallback when the new list has fewer occurrences.
6. Does Month on Couldn't play cancel the load first?

Detail-level:
- The S18 sample and the controller text differ (message, trailing period).
- The `·` glyph in Inter Medium 12 is unverified.
- Each `wrap` split of the new hint is unchecked. A lone `·` could sit at a line end.
- `lookup` also calls `_ask` for facts on show dates only. No change needed.
- The brief's `DialModel` name is wrong.

Not checked: facts reads on empty dates, `_do_play` failure paths, tests of `_do_switch`, which S18 copy the test compares, and the decision numbers.
