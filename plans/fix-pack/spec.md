---
brief: plans/fix-pack/BRIEF.md
briefSha256: 38119802efbfbed529666c8fdde2827fcb6f847a1c31fc856a156a68af7419d1
validationSha256: ffdbfda51e82cefcc0595a99550a89e4e9779d991228cd2e05a5a5d369c85a69
---
# Spec: fix-pack (seven bugs from unit 1, Dec 17)

size: standard
build-type: fix

release: timemachine/ui/
release: timemachine/sonos.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_fix_pack.py

Close limit: expected to exceed; Close cites the validator's run (R5).

Inputs: `BRIEF.md` (bugs 1-7, rulings 1-8, settled), `MEMO.md` (owner answer "as recommended": 1a, 2a),
`discovery-notes.md` and its four area notes, `docs/ARCHITECTURE.md`. Plan: `PLAN.md`. Implementation details
decided outside the brief: `AMENDMENTS.md` entries 1-13.
`validation/` (pinned above): `plan.json` (V1, H1-H6 as the brief; no after-merge checks), `v1-fix-pack-tests-pass.py`
(passing `test_r<n>_` for R1-R10 in `test_fix_pack.py`; `test_ui_screens.py` cases for S04g, S04h, S24a and the
render-tool comparison; the 8 roses/flash `test_r1` parity cases; nothing failed or skipped; at least max(4903,
collected) cases; no network), `no_network.py`, `count_collected.py` (art-packs' copies), `v1-planted-pass.xml`
(`base-output`: the suite's JUnit XML at 0e3a267, 4903 passing, plus only the build's passing additions). `timeout_s`
1260 (base runs 308 s and 286 s). The jack jump test failing on `main` is T1's recorded acceptance, not a V1 control.

size-ok: plans/fix-pack/validation/v1-planted-pass.xml

## TLDR

- Jack: `PlayerAdapter.jump_to` sets `playlist-pos` and returns (no 5 s sleep, no seek); same track seeks to 0:00.
- Boot: Loading/Collecting stays until the saved date's facts are read or 3 s pass; late facts redraw a settled Dial.
- ALL BANDS: a combined year footer (all bands' shows per year, fixed span, `theme.NEUTRAL[1]` bars, AMBER year).
- Two-band dates: `N BANDS` top right; Select opens new S24 band pick list (rows: band, `N TAPES`; BACK).
- Wallpaper dots drawn through the motifs' 3x3 wrap loop; `test_r1` parity kept by a test-side shim (memo 1a).
- Sonos: the screen's titles are the player's own list (load and switch); hold FFwd acts at most 2 s after a
  skip, crosses track ends, and logs every drop as `sonos fseek: <outcome>`.
- Three new references (S04g, S04h, S24a); none changes. Screens 65 -> 68. `GD.py` and classic UI untouched.

## 1. Requirements

All new tests go in `test/test_fix_pack.py`, named `test_r<n>_...` with `<n>` the requirement number. Where an
app message path exists the test drives it (`App.execute`, `App._receive`, Controller `on_*`).

- **R1 Jack skip (bug 1, ruling 1).** On the jack, `PlayerAdapter.jump_to(i)` with `i` != current `playlist-pos`
  sets `playlist-pos` to `clamp(i, 0, len(playlist)-1)` once and does nothing else: no `seek`, no `play`, no
  `time.sleep`. With `i` == current it sends one `seek(0.0, reference="absolute")` and nothing else. Empty playlist
  or `at_end()`: no call. Paused stays paused (no `play`). Sonos path unchanged (`player.jump_to(i)`).
  Tests (FakeJack + `jack_with_real_seek_to`, through `app.execute(("jump_to", 4))`): `moves ==
  [("playlist-pos", 4)]`, `sleeps == []`; same-track; paused; clamp; empty; at_end; Sonos delegates. The
  different-track test fails on `main` (planted pass base: `moves` holds the seek and `play`, `sleeps == [5]`).
- **R2 Startup hold (bug 2, ruling 2a).** With a `facts_known` callable given, `Controller.on_loaded` for a saved
  date whose facts are not known stays in its current state (`loading` or `collecting`; that screen stays),
  queues the facts read (calls `lookup`), and opens the Dial (`_enter("dial")`, `_post_dial(settled=True)`) at the
  first of: `on_facts(iso)` for that date; `step()` at `now >= loaded_at + DIAL_WAIT` (3.0 s). The Dial opens at
  once, as today, when any of these holds: `saved_date is None` (nothing to wait for); the saved date has no
  show (`not model.tape_available()` after `set_date`, so no facts read is ever asked: `App.lookup` returns
  `("", "")` without `_ask`); `facts_known(iso)` is true; `facts_known is None`. The Controller makes these checks
  itself; `App` wires only `facts_known` to `iso in self._facts`. Input during the hold is ignored (as today in
  those states). Tests: holds then opens on facts with the venue drawn; opens at 3.0 s (not at 2.9 s) with
  "Venue unknown" when no facts come; known facts open at once; `facts_known=None` opens at once; no saved date
  opens at once; a saved date with no show opens at once (no `lookup` call needed, no 3 s wait); through a real
  `App` (`make_app`): `_do_facts` -> `_receive` ends the hold.
- **R3 Late facts redraw the Dial (ruling 2b).** `on_facts(iso)` with `state == "dial"`, the Dial settled and
  `iso == model.fmtdate()` posts the Dial again with the same hot part and direction (no roll starts), so the
  venue replaces "Venue unknown". Unsettled Dial, another date, or another state: no Dial post. THIS DAY
  behaviour unchanged. A date with no venue in the archive still draws "Venue unknown". Tests: post count and
  drawn venue text for each case.
- **R4 Combined year footer (bug 3, ruling 3, memo 2a).** When the Dial's snapshot holds more than one band
  (distinct artists over `snap.artists` > 1), every Dial the Controller posts carries `combined = snap.show_counts()`
  (`{year: shows}`, a date with k bands counts k). `screens.dial` then draws the years footer with span
  `min(combined)..max(combined)` (the same for every date), bar heights from `combined`, filled bars
  `theme.NEUTRAL[1]` (244,244,236), empty bars `OFF` as today, the current year `AMBER`. With one band,
  `combined is None` and the footer is pixel-identical to today (S04b-S04f, S15 unchanged). `year_counts` and
  `Snapshot.year_counts()` unchanged. Tests: span fixed across dates of different bands; counts (two-band date
  counts 2); bar colours read from the image; single-band frame byte-equal with and without the change;
  `on_snapshot` recomputes.
- **R5 `N BANDS` (bug 4, ruling 4a).** `ShowView.bands` (default 1) is the date's band count from `_post_dial`.
  When `bands >= 2`, the Dial's top right reads `f"{bands} BANDS"` in `MUTE` where `N TAPES` sits, under the same
  conditions (`not top_left and settled and has`); else as today. Tests: label text via `texts_of`/drawn text;
  one-band date still `N TAPES`; unsettled shows neither.
- **R6 S24 band pick (ruling 4b).** On the Dial, Select on a settled date with `len(snap.artists[iso]) >= 2`
  enters new state `bandpick` and posts S24 = `screens.main_menu(rows, sel, acc, "Bands")` (D-635): one
  `RowView(theme.band(artist, bands)[0], "N TAPES" | "1 TAPE")` per artist in `snap.artists[iso]` order
  (count = `snap.band_tapes[iso][artist]`), then `RowView("BACK", "", "back")`. `sel` starts at `model.shownum`.
  Turn moves `sel` (clamped 0..len(rows)-1). Select/Day/Year on band row `i`: if `(date, i)` is the playing show,
  back to Playing; else `model.set_date(date, i)` and `_start_travel(iso, i, now)` (that band's best tape, as
  Select today). Select on BACK, Stop or Month, or no input for `TAPES_IDLE`: back to the Dial with the date and
  `shownum` unchanged. Accent: the highlighted band's `theme.band(...)[1]`. One-band date: Select as today. Day
  press unchanged. Hold Select (S08 tape list) unchanged. S24 always returns to the Dial, so `_dial_home()` is true
  in `bandpick` (also when `bandpick` is the state a sleep or notice returns to): a quiet tour load that lands
  while S24 is open does not call `model.set_date`. `on_snapshot` while in `bandpick`: if the date still has
  `>= 2` bands, `BandPick` is rebuilt from the new `snap.artists[iso]` and `snap.band_tapes[iso]` (`sel` kept,
  clamped to the new rows) and S24 is posted again; else back to the Dial (date and `shownum` as the model keeps
  them). Tests: rows and values; start highlight on the second band; pick second band emits the play of that band
  (`shownum` 1); BACK, Stop, idle return with the Dial unchanged; playing band row returns to Playing; one-band
  Select travels at once; a quiet tour `on_playing` while in `bandpick` leaves `model.date`/`shownum` unchanged and
  BACK then shows that Dial; `on_snapshot` in `bandpick` rebuilds the rows (new count drawn), and one that drops
  the date to one band returns to the Dial.
- **R7 Wallpaper seam (bug 5, ruling 5, memo 1a).** `scenes._Wallpaper.setup` draws each small dot at the 9
  offsets `(x+wx, y+wy)`, `wx in (-W, 0, W)`, `wy in (-H, 0, H)`, in the same draw order and with the same RNG
  draws as today. Tests on the dots-only tile (art pack with one broken sprite, the `pk_*` fixture of
  `test_viz_scenes.py`) for `roses` and `flash`, full and square geom: columns 1,2 equal columns W-1,W-2 and rows
  1,2 equal rows H-1,H-2; dot-coloured pixel count = dots x one whole dot's pixels. `test_r1_parity_with_reference`
  keeps `np.array_equal` for every scene. The design draws its dots inside `_Wallpaper.setup`
  (`gizz_viz2.py:1275-1329`, no separate helper), so for roses/flash only the test replaces the whole method:
  `monkeypatch.setattr(ref.v2._Wallpaper, "setup", _design_wallpaper_setup_wrapped)`, where the replacement is a
  test-side copy of the design's `setup` with only the dot `ellipse` call moved inside a 9-offset loop (same RNG
  draws, same order). `monkeypatch` is function-scoped, so the original is restored when each case ends; the
  module-scoped `ref` fixture keeps the unpatched class for every other test (`test_r2_strip_...` renders design
  classes). A test asserts `ref.v2._Wallpaper.setup` is the original after a patched case. Nothing under
  `plans/viz-scenes/design/` is edited. `test_r2_strip_matches_reference_picture` and the `SHEET_LIMIT` sheet tests
  pass at their current limits (before/after numbers in REPORT.md).
- **R8 Sonos titles follow the room (bug 6, ruling 6).** `App._do_play` builds `Tape.titles` from
  `titles_of(adapter.player)` after `insert_tape`, falling back to the archive titles when it returns `()`.
  `App._do_switch` posts `("switched", ok, output, previous, titles, track)` where on success `titles =
  titles_of(new player)` and `track` = the mapped index it restored; on failure `titles = ()`, `track = None`.
  `Controller.on_switched(ok, output, previous, titles=(), track=None)`: when `ok`, `self.tape` is set and `titles`
  is non-empty, `self.tape = replace(self.tape, titles=titles)` and the controller's track becomes `track` when
  not None; this runs first, before the existing `state != "switching" or _switch is None` early return, because
  the player has changed whichever screen the report finds. The `room=output` replace, `self.speaker` and the
  notice stay behind that guard, as today. Jack titles unchanged. Tests (World/`three_tracks` show with a set break, `insert_breaks(..., force=True)`; or
  `SpSource` with a "Set Break" title and `SpView` dropping it): titles = queued tracks; the room's 5th track
  after the break shows the room's title and `n`; the skip clamp `_target` stops at the room's last track; the
  song-cue title passed to `_pick_scene` is the room's; end and tour fire on the room's last track (`("track",
  None)` path); a switch jack -> Sonos and Sonos -> jack keeps the same song title on screen; a successful
  `switched` that finds the state no longer `switching` still replaces the titles and track (and posts no notice).
- **R9 Sonos hold FFwd (bug 7, ruling 7).** Reproduce first: tests on the fake room (`lagged`/`LagSpeaker`,
  `FakeClock`) for a hold right after a skip, a hold across a track end, room lag 1, 2 and 3 s, a room whose
  `seek` raises (`fail["seek"] = upnp_error("701")`), each run against `main` code first; the engineer reports
  which fail and the cause(s) found. Required behaviour of `SonosPlayer._fseek`:
  - Window closed, or the room reports `_sent_slot`: seek by position on every step, as today.
  - Window open and the room still reports another slot (lagging): the only read is the old track's, so its
    `position` and `duration` are not used. Before `FSEEK_TRUST_SECONDS` (2.0) since `_sent_at`, the step is
    deferred (added to the box's estimate) and logged `deferred, room behind`. At or after 2.0 s the step seeks
    `target = estimate + jump`, where the estimate = whole seconds the show has played since `_sent_at` (0 while
    paused) + every deferred and sent step of this window, floor 0 (D-636); `target` is an int before
    `_time_text`. Per window (keyed on `_sent_at`), the first such seek is
    `coordinator.seek(position=_time_text(target), track=_sent_slot)` (SoCo sends two Seek actions, TRACK_NR then
    REL_TIME); every later lagging step in the same window sends `coordinator.seek(position=_time_text(target))`
    only, so the sent track is not restarted on each step. The window stays open and `_sent_at` is unchanged.
    Sent lagging seeks log DEBUG `sonos fseek: ahead of room` (D-637).
  - Track end in the lagging branch: the length is the queue's known length of `_sent_slot`
    (`_seconds(_length_text(_lengths_of(show).get(show.urls[_sent_slot])))`, the value the box queued). Known and
    `target >= length`: seek the next track (`_seek_track`, as today) when there is one, else INFO
    `skipped, last track`. Unknown: no track-end check; the seek is sent, and a room that rejects it (UPnP 711)
    gives INFO `sonos fseek: failed` + the ERROR below.
  - Window closed or room caught up: target past the reported `duration` seeks the next track (as today); the new
    window's steps then follow the lagging rule above.
  - Every return that sends no seek logs exactly one INFO `sonos fseek: <outcome>` (AMENDMENTS 7); a seek that
    raises logs INFO `sonos fseek: failed` and re-raises, so `_command` still logs its ERROR with `_describe`.
    No line holds an address. Successful seeks log at DEBUG only (D-637).
  - `_step`, `_jump`, `_open_window`, `_window_open`, `SKIP_TRUST_SECONDS` (4.0) unchanged; their existing tests
    pass unchanged.
  Tests: after `next()` the room's position moves by 2.0 s at the latest for lag 1, 2, 3 s; in one lagging window
  `speaker.calls` holds exactly one seek with `track=` and later steps position-only; a lagging target past the
  queued length of `_sent_slot` seeks the next track; with no queued length the seek is sent unchecked; a hold
  crossing a track end lands in the next track and keeps moving; each step is either a seek in `speaker.calls` or exactly one
  INFO line (caplog); a raising seek gives INFO + ERROR and no address (`\d+\.\d+\.\d+\.\d+` absent); one test
  through `App.execute(("seek", 30.0))`. Existing pinned tests `test_ui_app.py` `..._sends_no_seek_while_the_room_
  reports_the_old_track` (:1881) and `..._skips_on_and_opens_a_window` (:1891) are updated to the new rule.
- **R10 References (rulings 3, 4).** New `test/ui_samples.py` entries and PNGs in `test/reference/ui/screens/`:
  `S04g-dial-all-bands` (combined footer, a year with bars of mixed height, current year amber),
  `S04h-dial-two-bands` (`2 BANDS` top right), `S24a-band-pick` (two band rows + BACK, highlight on row 0). Written
  with `tools/render_screens.py --update-references S04g-dial-all-bands S04h-dial-two-bands S24a-band-pick` on the
  Mac (raqm); `python tools/render_screens.py` then reports every sample within limits. `test_ui_screens.py`
  `SCREEN_NAMES` gains the three names, counts 65 -> 68. No existing PNG changes (`git diff --stat` of
  `test/reference/` shows only the three additions). `screens.dial` and `main_menu` docstrings name the new
  references (the `"S22a-this-day, S22b-this-day-scrolled"` substring stays).
- **R11 Docs.** As section 3.9. Checked by the reviewer (no test).
- **R12 No regressions.** The full `test/` suite passes; existing tests change only where this spec names them.

## 2. Out of scope (each asserted absent from the diff)

- `timemachine/GD.py`, `livemusic.py`, `controls.py` and every classic-UI file: no change.
- `plans/viz-scenes/design/**`: no change. Existing PNGs under `test/reference/`: no change.
- `SKIP_TRUST_SECONDS`, `_step`, `_jump`, `_open_window`, `_window_open` in `sonos.py`: no change.
- Day press (`_dial_day`), S08 tape list, THIS DAY (S22) behaviour, `Snapshot.year_counts()`: no change.
- No boot restore of a saved show on either output (the path does not exist; memo facts). `_restore`'s jack
  `seek_to` (5 s wait on a switch) stays.
- No new dependency; no file outside the release paths.

## 3. Delta

### 3.1 Modified: `timemachine/ui/adapters.py`
- `PlayerAdapter.jump_to(index)`: jack branch as R1 (reads `playlist-pos` with `_prop`, writes with
  `player._set_property`, same-track `player.seek(0.0, reference="absolute")`); Sonos branch unchanged.
- `Snapshot`: new field `band_tapes: dict = field(default_factory=dict)` (`{iso: {artist: n}}`), last, so positional
  construction keeps working; `Snapshot.of` fills it from `archive.tape_dates`.
- `Snapshot.show_counts() -> dict` `{year: sum(len(artists[d]))}` over `dates`.
- `Snapshot.bands() -> int` number of distinct artists over `artists` (computed per call; the Controller caches).

### 3.2 Modified: `timemachine/ui/states.py`
- Constant `DIAL_WAIT = 3.0`. `Controller.__init__(..., warm_for=None, facts_known=None)`.
- `on_loaded`: R2 hold (`self._dial_wait = (iso, deadline)` or None); computes `self._combined =
  snap.show_counts() if snap.bands() > 1 else None`. No hold when `saved_date is None` or
  `not model.tape_available()` (R2). `on_snapshot` recomputes `_combined`; in `bandpick` it rebuilds or closes
  S24 (R6).
- `_dial_home`: after the sleep/notice/tapes mapping, `bandpick` maps to `"dial"` (R6).
- `step()`: ends the hold at the deadline (beside `_step_dial`).
- `on_facts(iso)`: ends the hold for the held date; R3 redraw; THIS DAY branch unchanged.
- `_post_dial`: `ShowView(..., bands=len(m.snap.artists.get(iso, ())))`; `Dial(..., combined=self._combined)`.
- `_dial_select`: two-band branch (R6) after the `tape_available` check, before the back-to-playing check.
- New S24 handlers: `_open_bandpick(now)`, `_post_bandpick(knob=False)`, `_bandpick_turn`, `_bandpick_choose`,
  `_bandpick_close`; state data `BandPick(iso, artists, counts, sel)` (namedtuple). Tables: `PRESS["bandpick"] =
  {"select","day","year": "_bandpick_choose"; "stop","month": "_bandpick_close"}`, `TURN["bandpick"] =
  "_bandpick_turn"`, no HOLD; idle close in `_step_screens` beside `tapes` (`TAPES_IDLE`); `"bandpick"` in
  `TOUR_QUIET`.
- `on_switched(ok, output, previous, titles=(), track=None)` as R8 (titles and track applied before the guard).

### 3.3 Modified: `timemachine/ui/app.py`
- `Controller(..., facts_known=lambda iso: iso in self._facts)`.
- `_do_play`: titles from `titles_of(adapter.player)` after `insert_tape`, fallback archive titles (R8).
- `_do_switch`: the `switched` message gains `titles` and `track` (R8). `_receive("switched")` passes them
  (`c.on_switched(*a)` already spreads).

### 3.4 Modified: `timemachine/ui/screens.py`
- `ShowView.bands: int = 1` (last field).
- `dial(..., roll=None, combined=None)`: R4 footer when `combined` is a non-empty dict; R5 label. Docstring:
  `combined` and references `S04g-dial-all-bands, S04h-dial-two-bands`.
- `main_menu` docstring adds `S24a-band-pick`.

### 3.5 Modified: `timemachine/ui/anim.py`
- None expected: `combined` reaches `screens.dial` through `Dial`'s `**options`. If `Dial.__repr__`/equality or a
  prebuild key must see it, the engineer adds it there and reports.

### 3.6 Modified: `timemachine/ui/scenes.py`
- `_Wallpaper.setup`: R7. Nothing else.

### 3.7 Modified: `timemachine/sonos.py`
- Constant `FSEEK_TRUST_SECONDS = 2.0`. `_fseek` as R9; new player state for the lagging window, keyed on
  `_sent_at` so `_open_window` stays unchanged (for example `_hold = (sent_at, steps_s, track_sent)`; a `_hold`
  whose `sent_at` differs from `_sent_at` is stale and starts over). INFO outcomes: `skipped, no show` (no show,
  ended, armed, reload), `skipped, taken`, `deferred, room behind`, `skipped, position unknown`,
  `skipped, last track`, `failed`. DEBUG: `moved`, `ahead of room`.

### 3.8 Added / Modified tests
- Added `test/test_fix_pack.py` (R1-R10 tests). Added three PNGs (R10).
- Modified: `test/ui_samples.py` (three samples), `test/test_ui_screens.py` (`SCREEN_NAMES`; :543-545 65 -> 68,
  test names unchanged; :1911 and :1915 71 -> 74; :1922 65 -> 68; the other
  `test_references_complete__*` cases at :549-600 follow the names), `test/test_viz_scenes.py`
  (`test_r1` setup shim, roses/flash only, function-scoped), `test/test_ui_app.py` (:1881, :1891 per R9; :622 hold-aware per R2),
  `test/test_best_tape_app.py` (:457 hold-aware), and any test that builds a 4-element `switched` message or
  constructs `Snapshot`/`ShowView` in a way the new defaulted fields break (none expected).

### 3.9 Modified docs
- `docs/ARCHITECTURE.md`: :148 (screen titles are the player's list on both outputs, mapped by title on a switch);
  :157-164 (new-UI jack jump sets `playlist-pos`, classic still `seek_to`; `_fseek`'s 2 s rule and log lines);
  :204-212 (`on_facts` also ends the startup hold and redraws a settled Dial).
- `docs/UI.md`: screens table (Dial row adds S04g, S04h; new S24 row) and its count line (recount the real total);
  `ShowView` fields (`bands`); the `Dial(...)` anim row (`combined`); state table (Loading/Collecting -> Dial when
  the saved date's facts are read or after 3 s; new `bandpick` row; Dial "Goes on to" adds S24); :861 (the adapter
  does the jack jump); :995 (titles follow the player's list); :1234 (`46 screens and 6 strips`, stale, becomes the
  recounted 68 screens and 6 strips).
- `docs/CODEMAP.md`: :138 `reference/ui/` (71) -> (74) files, `screens/` (65 screens) -> (68 screens).
- `agents/IMPLEMENTATION.md`: change-log entry `### 2026-12-18 fix-pack`, newest first, decisions D-635 to D-637.

### 3.10 Removed
- Nothing.

## 4. Sequences that change

- Boot: `_load` -> `("loaded")` -> `on_loaded` [held: `lookup` queues `("facts", iso)` on ui-player] ->
  `_do_facts` -> `("facts", iso)` -> `on_facts` -> Dial. Or `App.tick` -> `step()` at +3 s -> Dial.
- Switch: `_do_switch` -> `insert_tape` -> `_restore(mapped)` -> `("switched", ok, out, prev, titles, track)` ->
  `on_switched` replaces `tape.titles` and track.
- Hold: `states._seek` -> `("seek", d)` -> `App._do_seek` -> `fseek(d, 0)` -> `_command` -> `_fseek` (one seek,
  one deferral line, or one skipped line). Lagging room: deferred < 2 s; then one `seek(position, track=_sent_slot)`;
  then position-only seeks until the room reports `_sent_slot` or the 4 s window ends.

## 5. Decisions beyond the brief (route-backs; default = recommendation)

- **D-635** S24's title line reads `Bands` (the S22 list reads `This day`). Alternative: the date. Default `Bands`.
- **D-636** A hold step deferred while the room lags is not lost: the 2 s seek lands at the box's estimate, which
  includes the deferred steps, so the room ends where the screen shows. Alternative: drop deferred steps (room
  lands short of the screen). Default: include.
- **D-637** Successful hold seeks log at DEBUG, so the journal at INFO shows only `skipped`, `deferred` and
  `failed` lines (a working hold prints nothing; up to 2 lines/s while the room lags). Alternative: INFO
  `sonos fseek: moved` on every step. Default: DEBUG.

## 6. Non-functional

- No new thread, no new lock. The hold adds one timer check per `step()`. `_combined` is computed once per
  snapshot, not per post. Ruling 7 log volume: at most one line per hold step (0.5 s repeat).
- Scene rules (ARCHITECTURE.md:182) hold: the change is in `setup()` only, no new random draws.
- `test/test_fix_pack.py` runs without network, real mpv or a real room; fake clocks only (no real 2-5 s waits).

## 7. Errors

- `facts_known` raising: treated as known (Dial opens at once) and logged once at WARNING.
- `titles_of` returns `()` (no `.tape`, any error): archive titles (R8); `switched` with `()` keeps the old titles.
- `_fseek` seek raising: INFO `sonos fseek: failed`, re-raised to `_command` (ERROR with `_describe`).
- Facts never arriving: the 3 s deadline opens the Dial with "Venue unknown"; a later `on_facts` redraws (R3).

## 8. Security

No sensitive surface. Log lines never carry a speaker address (`_describe` only); tests assert it (R9).

## 9. Assumptions

- SoCo 0.33.0 (pinned in `requirements.txt:18`, `setup.py:57`; installed in `~/.venvs/gizzstream`), checked in its
  source `soco/core.py:955-1003`: `seek(position=None, track=None)`; `track` is the zero-based queue index, sent
  as one `Seek` with `Unit=TRACK_NR`, `Target=track+1`; then `position` (`H:MM:SS`, regex
  `^[0-9][0-9]?:[0-9][0-9]:[0-9][0-9]$`, else `ValueError`) as a second `Seek` with `Unit=REL_TIME`. Paused stays
  paused; `track` needs the queue in use; UPnP 701/711 for unsupported/invalid targets. Hence one `track=` seek per
  lagging window (R9). The fake `Speaker.seek` already handles both arguments.
- mpv keeps `pause` across a `playlist-pos` change (discovery, not fetched); H1 confirms on the box.
- REPORT.md answers the Brief's list 1-8 in order; two real two-band dates for H3 come from the archive at Close.
