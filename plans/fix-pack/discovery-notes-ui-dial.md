# Discovery notes: ui-dial (fix-pack items 2, 3, 4)

Repo at main 0e3a267. Read-only. Everything below was read in the repo as it is now. Nothing was run.

## Brief claims checked

Item (2), Startup Dial:
- `Controller.on_loaded` at `ui/states.py:290`. Holds. It sets the model, `_year_counts`, the saved date, then `_enter("dial")` and `_post_dial(settled=True)` at once (:299-300).
- `_post_dial` at `states.py:617`. Holds. It calls `self.lookup(iso, m.shownum)` at :623. The venue is shown only `if settled and has` (:624).
- `App.lookup` at `ui/app.py:255`. Holds. With no facts yet it calls `_ask(iso)` (:262) and returns `artists[...]` with venue "". `_ask` (:285) does `self.work.put(("facts", iso))`. `self.work` is the ui-player queue, and `_asked` keeps it to one ask per date.
- `on_facts` at `states.py:1500`. Holds. It redraws only when `self.state == "thisday"`.
- `screens.dial` at `ui/screens.py:321`. Holds. The "Venue unknown" branch is at :371-373 (`one_line(s.venue) or "Venue unknown"`, drawn when `settled` and `has`).
- Differs, one addition: the "facts" message is posted by `App._do_facts` (`app.py:930-944`) after it fills `_facts[iso]`, `_artists[iso]` and `_rows[iso]`. `_receive` routes it at `app.py:427-428` to `c.on_facts`.

Item (3), Histogram:
- Footer `years` at `screens.py:393-402`. Holds. `y0, y1 = year_range(s.collection) or (min/max of year_counts ...)` is at :394. Bars are at :397-402. The bar color is `AMBER if y0+i == y else (acc if v else OFF)`, with `acc` from `band(s.collection)` (:331). Bar height is `round(19*v/mx)`, with `mx = max(year_counts.values())` (:396).
- `Snapshot.year_counts` at `ui/adapters.py:52-56`. Holds. It counts dates per year over all loaded bands.
- `theme.NEUTRAL` at `ui/theme.py:130` is a list of four colors. Its first entry, `(255,190,40)`, is AMBER-like. The ALL BANDS menu row uses the whole list as its palette (`menus.py:96`: `RowView(ALL_BANDS, "", "item", "TimeMachine", tuple(theme.NEUTRAL), "swirl")`). There is no separate accent constant for ALL BANDS.
- `theme.year_range` is at `theme.py:241`. It returns an override's `years`, else `BANDS[c][3]`, else None.

Item (4), Two bands:
- `Snapshot.artists[iso]` (`adapters.py:36,43`) holds. It is a tuple of the date's bands, de-duplicated and in tape order. `Snapshot.tapes[iso]` (:37,44) is the total tape count of all bands. Holds.
- `DateModel.shownum` is the index into `shows_available()` = `snap.artists[iso]`. Set by `set_date` (:125-128) and reset to 0 by `turn` (:121).
- `App._pick` at `app.py:707`. Holds. The band is `artists[shownum % len(artists)]`, then the first tape of that band, which is its best because tapes are in best-first order.
- "N TAPES" is at `screens.py:337`. Holds: `f"{s.tapes} TAPES" if not top_left and settled and has and (s.tapes or 1) > 1`. It is drawn at :344-345 as `label(d, (W-5, 1), tapes, MUTE, "ra")`. The band name beside it is fitted to the space left (:342).
- `_dial_day` at `states.py:676`. Holds. It calls `model.next_show()`, which steps through the date's bands (`adapters.py:137-141`).
- `ShowView.tapes` is filled from `m.snap.tapes.get(iso, 1)` (`states.py:625`).

## 1. Startup Dial hold (ruling 2)

### Today's flow
- `App._load` (`app.py:505-530`) runs on ui-loader. It posts `("collecting", done, count)` while loading, then `("loaded", model, date, snap, source)`. `_first_date` (:545) makes sure the saved date has a show.
- `_receive("loaded")` (:365-373) sets `_snap`, calls `c.on_loaded(model, date, volume=...)`, then `self.input = source; self.ready.set()`.
- Controller states before the Dial:
  - `on_collecting` (`states.py:284-288`) enters `collecting` only from boot, loading or collecting.
  - When the archive is cached there may be no collecting message. The state is then still `loading` (`_start_loading`, :279-282). The hold must cover both `loading` and `collecting`.
- `on_loaded` has no wait. At that moment `_facts` is empty, so `lookup` queues the ask and returns "". `_post_dial` then draws "Venue unknown" with `has` true. `on_facts` does not redraw the Dial. This is the bug.

### Seams a 3 s cap needs
- The Controller is pure. `self.clock()` gives the time. `step(now=None)` (`states.py:528-546`) runs every timer. `App.tick` calls `controller.step()` each round (`app.py:345-356`), and `_step_dial` is its dial timer pattern.
- A new timer fits in `step()` beside `_step_dial` or `_step_screens`. For example, store `self._dial_wait = (iso, deadline)` in `on_loaded` and test it in `step`.
- The Controller cannot tell "facts not read" from "no venue", because `lookup` returns `(collection, venue)` and "" means both. It needs a new optional constructor seam, for example `facts_known=None` (`Controller.__init__`, wired at `app.py:249-251`). `App` would answer `iso in self._facts`.
- With that seam defaulting to None (open at once), the current Controller tests keep passing. These helpers all call `on_loaded` and expect state `dial` immediately: `MenuRig.dial` (`test/ui_fakes.py:282-285`), `FlowRig.dial` (`test_ui_app.py:335-338`), `test_ui_app.py:361`, `:1994`, `test_ui_menus`, `test_this_day`.
- Two tests call `app.controller.on_loaded(...)` on a real `App`: `test_ui_app.py:622` and `test_best_tape_app.py:457`. Once `App` supplies the seam, the Controller will hold in them (facts empty). They need a `_facts` entry or a `step`, or must be checked. Flag this to the implementer.
- On facts, `on_facts(iso)` is where the wait ends if `state in (loading, collecting)` and `iso` is the waited date. It then does `_enter("dial"); _post_dial(settled=True)`.
- The 3 s deadline ends the same way, with the venue still "". A date with no venue still says "Venue unknown".

### Redraw on late facts (ruling 2, second half)
- In `on_facts`, add: `if self.state == "dial" and iso == self.model.fmtdate() and self._settled` then `_post_dial(hot=self._hot, direction=self._direction, settled=True)`.
- Do not redraw while unsettled (knob moving), or the reel text would appear early. `_settle_at` redraws later anyway.
- `_post_dial` with the same `hot` can start a roll (`anim.Dial.start`, `anim.py:380-400`). It rolls only when the hot part differs from the last Dial, so same `hot` and same date is safe. The `_flash`/`_step_dial` code calls `_post_dial(hot=self._hot, ...)` the same way.
- `on_facts` is also called for dates the Dial is not showing (THIS DAY rows ask many). Guard on iso.

### Input during the hold
- State `collecting` or `loading` has no `PRESS`/`TURN`/`HOLD` rows, so input is ignored (`_handle`, `states.py:513-526`). `self.input = source` is set right after `on_loaded`.
- The model exists during the hold. `on_snapshot` (:302-309) guards `self.state == "dial"` and would also work.
- While held, `_labels_for` and `_reset_dial_bits` need no change. `_enter("dial")` gives a new token.

### How tests drive it
- Controller-level rigs: `MenuRig`, `FlowRig`, `AppClock`, `RecordingRenderer` (`test/ui_fakes.py`). Typical pattern: `rig.ctl.on_ip(...)`, `rig.ctl.on_loaded(DateModel(snapshot), saved)`, `rig.after(seconds)` (advances `AppClock` then `ctl.step()`), `rig.last` is the latest request, `rig.ctl.on_facts(iso)`.
- Patterns for the new tests: `test_ui_app.py:356-364` (boot to Dial), `test_this_day.py:638-647` (on_facts redraw counts via `len(rig.renderer.posts)`), `test_this_day.py:1203-1231` (`App._do_facts`/`_receive` with `make_app`, `facts_app`).
- A late-facts test can check the drawn text with `anim.Dial` options and `screens.dial`, or via `texts_of` (`test_ui_screens.py:1226`).

## 2. Histogram (ruling 3)

### What the screen has
- `screens.dial(s, show_days, year_counts, hot, settled, now_playing, footer, top_left, hint, flash_off, roll)` gets only `year_counts: {year: n}` and the shown `ShowView`. It cannot see how many bands there are.
- `Controller._year_counts = model.snap.year_counts()` is set in `on_loaded` (`states.py:296`) and `on_snapshot` (:307). Init is `{}` at :178. It is passed positionally to `anim.Dial(show, show_days, year_counts, hot, direction, **dial_options)`. `**dial_options` is forwarded to `screens.dial` (`anim.py:391`, `:398`), so a new keyword (for example `combined=True`) reaches it.
- Count data: `Snapshot.artists[iso]` is a de-duplicated tuple, one entry per band. So shows per year = `sum(len(artists[d]) for d in dates if d starts with year)`. A two-band date counts 2. With one band this equals the date count, so S04/S15 do not change. (Existing test data: `test_ui_app.py:1166` asserts `year_counts() == {1969: 2, 1971: 1}`, `:735` compares the Controller's `_year_counts` to `year_counts()`. Check if the existing method is changed instead of added.)
- More than one band is detectable from the snapshot: `len({a for t in snap.artists.values() for a in t}) > 1`. Compute it once in `on_loaded`/`on_snapshot`, not on each post.
- Snapshot is a frozen dataclass with four positional fields (`adapters.py:32-38`). Tests build it positionally, for example `ui_fakes.menu_snapshot` and `test_this_day`'s `adapters.Snapshot(tuple(dates), dates, {..: 1}, (1972,))`. A new field must have a default.
- Combined span: first to last year in `snap.years` (or `year_counts` keys). It is fixed for every date. In `screens.dial` it replaces the `year_range(s.collection) or ...` expression at :394.
- Color: one neutral bar color instead of `acc` (:402). Use `theme.NEUTRAL[0]` = `(255,190,40)`. This is close to AMBER `(255,190,...)`. Check `theme.AMBER` and MUTE/OFF before choosing: if AMBER equals `NEUTRAL[0]`, the current year bar is not distinguishable. If so, use a different NEUTRAL entry (for example `NEUTRAL[1]` `(244,244,236)`) and say so. Open question for the spec: the brief says "the ALL BANDS accent from `theme.NEUTRAL`, as its menu row uses", and the menu row passes the whole list as `palette`, with no accent defined.
- `screens.dial` also uses `year_counts` for the "No shows in {y}" branch (:374). It only tests truthiness, so a shows-per-year count does not change it.
- `top_left`, `settled`, and the now-playing footer are untouched. Only the `years` footer changes.

## 3. Two bands (ruling 4)

### Top right
- The label is drawn at `screens.py:337-345`. Its inputs: `s.tapes` and `has`. For N BANDS the view needs the band count. `ShowView` (:45-61, a frozen dataclass; fields have defaults) needs a new field, for example `bands: int = 1`. `_post_dial` (:624-625) builds `ShowView(collection, date, venue, tapes=...)`, so add `bands=len(m.snap.artists.get(iso, ()))`.
- When `bands >= 2`, draw `f"{bands} BANDS"` in the same place and `MUTE`, in place of the tape count. The `room` calculation at :342 uses the same string, so the title still fits. Keep the `top_left`, `settled`, `has` conditions.
- Other users of `ShowView.tapes`: `_start_travel` at `states.py:718`. `Landing` prebuild frames are keyed by the view. A new field with a default should not change their keys, but check `prebuild`.

### S24 pick list
- Model screens: S22 THIS DAY is `screens.main_menu(rows, sel, acc, "This day")` (`screens.py:660`, three 37 px rows, name in DISPLAY(24) over a value line). Rows are `RowView(text, value, kind)` (`screens.py:65-75`).
- Its state plumbing is in the menus: `menus.LEVELS` (`menus.py:11`), `thisday_rows` (`menus.py:69-76`: `RowView(name, f"{year} · {venue}")` then `RowView("BACK","","back")`), `_level_rows` (`states.py:1361-1372`), `_post_level` (:1382-1401; thisday branch at :1393-1394), `_row_thisday` (:1491), `_thisday_choose` (:1505-1515), `PRESS["thisday"]` (:1795), `TURN` (:1808), idle close list at `states.py:1732`, `TOUR_QUIET` (:78).
- S24 is not a menu level: it opens from the Dial, not from S10. `menus.origin` is the menu's origin, and `_menu_back` returns to "menu" (:1416-1418). So `_return("menu")`-style handlers do not fit. The closer model for a Dial-origin list is the tape list S08 (`_hold_select` :936, `_open_tapes` :939, `_tapes_choose` :965-973, `_tapes_close` :975 returns with `self._return(self._tapes.left, now)`). `_return(left)` falls to `_show_state("dial")` for the Dial (:1157-1170, :923-934). BACK should return to the Dial unchanged, so `_show_state("dial")` or `_return("dial")` is the end.
- Highlight start = `model.shownum`.
- Select on a band row: `model.set_date(date, shownum=row)` then `_start_travel(iso, shownum, now)` as `_dial_select` does (:664-674). If it is the playing band's show, `_back_to_playing(now)` like :671-673.
- `_dial_select` (:664): add a branch for `bands >= 2` before the travel: enter a new state (for example "bandpick"), post the list, with rows from `snap.artists[iso]`. A date with one band behaves as today.
- Row data:
  - Band screen name: `theme.band(artist, self.bands)[0]` (that is what `states.py:1365` does for THIS DAY), upper-cased by `main_menu`.
  - Per-band tape count on the date is NOT in the Snapshot. `Snapshot.tapes[iso]` is the total. Options: (a) add a snapshot field computed in `Snapshot.of` (for example `band_tapes: {iso: {band: n}}`, default empty, `adapters.py:41-45`); (b) use `self.artists_of(iso)` (`app.py:274`), which lists the artist of each tape but is empty until ui-player has read the date (:278, :281). (a) works at once and needs no facts. With (b), `on_facts` would also have to redraw S24.
  - Value text: `N TAPES` or `1 TAPE`.
- The `Controller._labels_for("dial")` holds `HOLD: PICK A TAPE` when the date has two or more tapes (`states.py:570-571`). A date with two bands has two or more tapes. The hold-Select tape list (S08) stays.
- New state name needs entries in `PRESS`, `TURN`, `_MUSIC`-style rows if wanted, the idle-close list at :1732 (if S24 should time out; the brief does not say), `TOUR_QUIET` (:78, decides which screens a tour may take), and `menus.LEVELS` only if it is made a menu level (not recommended). `_enter` makes the token.
- `_level_accent` (:1374-1380) and `_post_level` pass an `acc`. For S24 use the accent of the highlighted band (`theme.band(...)[1]`) or the Dial's.

## 4. Reference screen harness

- `test/ui_samples.py` is the shared data. `SCREENS` (dict name to zero-argument lambda, :136-...) and `STRIPS`. S04 samples at :141-150: `S04b-dial: screens.dial(GD, MAY77, GD_YEARS, hot=1)` and so on. S22 samples at :174-175: `main_menu(THIS_DAY_ROWS, 0, GD_ACC, "This day")`. The row constants are `THIS_DAY_ROWS` (:107-109, `Row = screens.RowView`), `GD`, `GD_YEARS` (:94), `MAY77`, `GD_ACC`. Limits: MEAN_LIMIT 2, PIXEL_DELTA 24, PIXEL_LIMIT 10 (:26-30). `compare()` is the one comparison.
- The tool is `tools/render_screens.py`. Run `python tools/render_screens.py` to render all samples to `./ui-renders/` and compare. `--update-references NAME ...` writes the named ones (refuses without raqm). It loads `test.ui_samples`.
- References are `test/reference/ui/screens/<name>.png`. Existing: `S04a-dial-first-run`, `S04b-dial`, `S04b2-dial-rolling`, `S04c-dial-noshow`, `S04d-dial-noyear`, `S04e-dial-while-playing`, `S04f-dial-today`, `S15-dial-year-range`, `S22a-this-day`, `S22b-this-day-scrolled`, `S23a/b`. New ones: `S04g-dial-all-bands`, `S04h-dial-two-bands`, `S24a-band-pick`.
- Tests that must change when screens are added, all in `test/`:
  - `test/test_ui_screens.py:504-516`: the hard-coded `SCREEN_NAMES` list. Add the three names.
  - `test_ui_screens.py:543-546`: `len(SCREEN_NAMES) == 65` (twice) and the test id "the_names_are_the_61_and_6". Becomes 68.
  - `test_ui_screens.py:549-557`: the directory listing and `ui_samples.SCREENS` must equal `SCREEN_NAMES` exactly.
  - Also probably a docstring check on the `References:` lines: `test_this_day.py:409` asserts `"S22a-this-day, S22b-this-day-scrolled" in screens.main_menu.__doc__`. If S24a is named in a `main_menu` docstring, keep that substring intact. `screens.dial.__doc__` (:329) lists its references, and each screen docstring names its pictures ("Each docstring in `screens.py` names its states and its reference pictures", `docs/UI.md:393`), so add the new names there.
- The references can only be generated with raqm text layout, which needs a Mac with `fribidi` (`test/ui_samples.py:19-37`). The agent that writes them must run `tools/render_screens.py --update-references <names>` and check `ui-renders/diff/`. Discovery cannot run it.
- Existing references must not change: S04b, S04c, S04d, S04e, S04f, S15 render the single-band path. The harness passes a `year_counts` of dates, which equals shows for one band.
- Interplay: `ShowView.bands` default must be 1 so existing samples are unchanged.

## 5. Docs that these changes make stale

- `docs/UI.md:396-419` screens table and the count line: "That is 58 pictures and 6 strips" (:418-419). The Dial row (:400) must add `S04g`, `S04h`. A new row for the band pick list with `S24a-band-pick`. (The "58" is already out of step with 65 listed in CODEMAP and the test, so check the real total before changing it.)
- `docs/UI.md:425-428`: the `ShowView` field list (add `bands`, :425-428). `:429-430` RowView.
- `docs/UI.md:569`: the `Dial(...)` anim row (add the new option if one is added).
- `docs/UI.md:780-782`: state table. Loading goes to "Collecting when a download starts, else the Dial"; Collecting goes to "the Dial". Both must say the Dial opens when the saved date's facts are read or after 3 s. Add a row for the new S24 state, and the Dial's "Goes on to" entry (:782).
- `docs/UI.md:965-967` (levels table) and `:1022` (THIS DAY text): only if S24 joins the menu levels. Probably a new section near the Dial.
- `docs/ARCHITECTURE.md:204-212` ("Menus") and `:209`: "venues arrive as `facts` messages (`ui-player` reads them, `Controller.on_facts` redraws)" and the Dial-side use of `facts`. `on_facts` now also redraws the Dial and ends the startup hold. The "New UI engine" bullet at :185 says the Controller has "no clock of its own", which stays true.
- `docs/ARCHITECTURE.md:234-236` ("Testing"): optional mention of the hold tests.
- `docs/CODEMAP.md:138`: "(71) ... `screens/` (65 screens) and `anim/` (6 strips)". Becomes 74 and 68.
- `test/test_ui_screens.py` docstring `references` lines for `dial` (`screens.py:329`).

## Risks and open questions to pass on
1. NEUTRAL accent vs AMBER, see section 2. Check `theme.AMBER` before choosing which `NEUTRAL` entry is the bar color.
2. The Controller needs a facts-known seam (section 1). Without one, every test that calls `on_loaded` would wait 3 s.
3. A per-band tape count is not in the Snapshot (section 3). Adding a defaulted `Snapshot` field is the least invasive.
4. S24's idle timeout is not specified in the brief. `MENU_IDLE` (`states.py` :1733) governs the menu levels only.
5. A hold at boot also covers the `loading` state, not only `collecting` (section 1).
6. If `Snapshot.year_counts` itself is changed to count shows, `test_ui_app.py:735,1166,1176` and the Controller's `_year_counts` comparison need a second look. Equal for one band, but 1166's data should be checked for two-band dates.
7. I did not find real two-band dates (REPORT.md names them for H3). They need the archive and are outside this area.

Files: `/Users/drayensor/dev/gizzstream/timemachine/ui/states.py`, `.../app.py`, `.../screens.py`, `.../adapters.py`, `.../theme.py`, `.../menus.py`, `.../anim.py`; `/Users/drayensor/dev/gizzstream/test/ui_samples.py`, `.../test/ui_fakes.py`, `.../test/test_ui_screens.py`, `.../tools/render_screens.py`, `/Users/drayensor/dev/gizzstream/docs/UI.md`, `.../docs/ARCHITECTURE.md`, `.../docs/CODEMAP.md`.
