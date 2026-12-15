## Brief claims checked

Area: UI behaviour spec, screens, input. SPEC = `plans/ui-engine/design/SPEC.md`. GZ-D-021..025 are recorded only at `plans/ui-engine/BRIEF.md:168-176` (the spec has GZ-D-006..020 at SPEC:665-683).

| Claim (brief) | Result |
|---|---|
| `input.py`: `InputModel`, `GpioInput(board, hold_label, current_screen, clock)`, events on `GpioInput.events` (queue.Queue) | holds. `GpioInput.__init__` is `input.py:279-280`, `events` at `:281`, `InputModel` at `:96`. |
| sets `when_pressed`/`when_released` on eight buttons, `when_rotated_clockwise`/`_counter_clockwise` on three knobs | holds (`input.py:294-299`). |
| classic `when_held`/`when_rotated` must not be connected beside it | holds (docstring `input.py:261-265`, `docs/UI.md:224-226`). Note: `controls.py:426-432` still builds the buttons with `hold_time`, which is harmless without `when_held`. |
| "seven event kinds" in `docs/UI.md` "Input model" | holds (`docs/UI.md:173-183`). |
| `ShowView` at `screens.py:44-60` with the listed 13 fields | holds, with the dataclass ending at `:59`. Fields are exactly `collection, date, venue, track, n, N, frac, sbd, flac, room, offline, tapes, year_text` (`:47-59`). |
| `screens.dial(s, show_days, year_counts, hot, settled, now_playing, footer, top_left, hint, flash_off, roll)` at `:301` | holds (`screens.py:301-302`). |
| Renderer API `Renderer(display, clock, fps_cap, on_slow_scene, on_error)`, `start/stop/post(request, knob=False)/hold/release/sleep/wake(request=None)/stats` | holds (`render.py:194`, `:240-315`). |
| The 13 request classes | holds. In `anim.py`: Static `:111`, Spin `:209`, Boot `:279`, Dial `:333`, Travel `:410`, RandomTrip `:436`, Landing `:476`, Opening `:557`, Ambient `:610`, Closing `:661`, ShutDown `:728`, Collecting `:760`, ListMenu `:790`. |
| D-106: any post ends the hold bar | holds (`plans/ui-render/AMENDMENTS.md:145`, `docs/UI.md:417-420`). |
| Ruling 9: "while any button with a hold is down, the app posts no progress" | differs in scope. See Risks 1. The renderer only needs silence while the bar is up. |
| Ruling 5 S05: "Travel at least 24 frames" | holds, and it is already built. `anim.TRAVEL_WAIT = 24` (`anim.py:66`) and `Landing.waits_for` (`:490`) make a posted Landing wait. The app just posts `Landing(show)` when audio starts. |
| "S01/S02 ... 60 s switch to 'Still looking for Wi-Fi'" | holds (SPEC:275). Sub text is "Check that the router is on". |
| S03 `k/n` fallback | holds (SPEC:285-287). |
| "30 s idle back to Playing with the dialled date reset", Dial no timeout when nothing plays | holds (SPEC:250, 352). |
| S17 4 s | holds (SPEC:476). |
| S14 "60 min with nothing playing or on Day hold" | holds (SPEC:519). SPEC adds "(idle, paused, stopped or ended)". |
| S20 "45 s ... melt every 3 min ... slow guard" | holds (SPEC:523-539), with `ambient_delay_s` replacing the fixed 45. |
| "per-band overrides as `theme.py` already reads them" | differs. See Item 5: nothing in `screens`/`records`/`anim` passes overrides, so a loaded file would be ignored. |
| "existing 'screens import nothing else' tests stay" | holds. Names are in Item 5. |
| Month press: a notice "MENU" / "Menus arrive in the next update" / "Classic screen: tools/ui_switch.py classic" | not in SPEC. This is a brief invention, and the SPEC says Month press opens S10 (SPEC:227). Whether it fits `screens.notice` is untested (Risks 9). |

Line numbers in my area have not moved.

---

## 1. State table (S01-S09, S14, S17-S20, Month notice)

Global rules from SPEC section 3. R1: handlers never wait. R2: Stop, Month and Year fire on press-down; Select, Play, Day, FFwd and Rew fire on release if released before 0.7 s. R3: hold at 0.7 s. R4: hold bar from 0.25 s. R10: wake and notice-dismiss swallow the control; ambient acts. R11: a press belongs to the screen it began on. R12: Select on the playing date and tape returns to Playing.

| Screen | Enters from | Controls here | Leaves to | Timeouts and numbers |
|---|---|---|---|---|
| S01 Boot (SPEC:271) | power on; backlight stays off until the first frame, then 0.4 s fade (A10) | not specified | S02 "straight". The record keeps spinning (`Boot` continues a `Boot`, `anim.py:294`). | After 60 s: "Still looking for Wi-Fi" / "Check that the router is on". |
| S02 Loading (SPEC:278) | S01 | not specified | S03 if show lists must be downloaded, else S04 | Text "Loading shows" / "Almost there". |
| S03 Collecting (SPEC:283) | S02, on first run or new band | not specified | S04 when done | Count = dates collected summed over bands, or `k/n` alone if no count. Mini records at cy 114. |
| S04 Dial (SPEC:294) | S03/S02; any date knob from S06 or Travel; S18 knob | See below. | Select goes to S05, or to S06 (R12). 30 s idle while a show plays goes to S06 with the date reset. Nothing playing means no timeout. | Venue blank until 250 ms after the last detent. Amber holds 1.5 s. Roll 3 frames. Year bars 2 s after a Year detent. "TODAY IN HISTORY" 3 s. Select on a no-show date: blink twice, 150 ms off and on. |
| S05 Travel (SPEC:354) | Select; "Day press onto a show with no audio loaded"; tape chosen in S08 | Date knob goes to S04 and the load continues. Stop cancels the load and returns to S04. | Landing when the player reports playback started. 20 s with no audio, or an error, goes to S18. | At least 24 frames (1.2 s) even if audio is early. Year count 20 frames, ease-out cubic. |
| Landing (SPEC:367) | audio started | not specified | S06 (`Spin`) | 16 frames at 20 fps. |
| S06 Playing (SPEC:375) | Landing; Closing; S04 after 30 s; R12 | See below. | Date knob goes to S04. 45 s idle with Visuals on goes to S20. Month press goes to the menu (the brief makes it a notice). | Track change updates in place. Seek chip returns 1.5 s after release. `OFFLINE` chip after a stall over 3 s. |
| S07 Paused/Stopped/Ended (SPEC:407) | pause (box or Sonos app, within 2 s); Stop; end of show | Play toggles or restarts ("Press PLAY to start over", "PLAY to hear it again"). | S06 when playing | Paused: amber bars. Stopped/Ended: record dims to 45%, no progress bar. |
| S08 Tapes (SPEC:413) | Select hold (Menu > Tapes is build 6) | Rows are one per tape in archive order (`resort_tape_date`). The playing tape shows the accent dot. The list ends with BACK ("Keep the current tape"). Any knob scrolls (SPEC:254-258). Select or a Day/Year knob click chooses. | Choosing a tape goes to S05. BACK, Stop, Month or 30 s closes it. | Select hold on a date with one tape or none shows no bar and acts as a short press (SPEC:184). |
| S09 Random (SPEC:424) | Play hold (Menu > Random show is build 6) | as S05 | as S05 | Year flicker 20 frames, then eases 12 frames, then the chip changes to `MON D`. |
| S14 Sleep (SPEC:517) | Day hold; 60 min with nothing playing | any control wakes the box and does nothing else (R10) | the screen it left, redrawn first | Fade out 0.6 s, fade in 0.3 s. |
| S17 (SPEC:474) | Sonos room not found at startup | "Any control dismisses early and is not otherwise acted on" (SPEC:493) | the Dial or Playing | 4 s. Title "SONOS", message "Can't find [room]", hint "Playing on this box instead." |
| S18 (SPEC:478) | S05 timeout or error | Select retries (S05). Any date knob goes to S04. | S05 or S04 | No timeout is specified. |
| S19 (SPEC:483) | nothing playing and a fetch fails for lack of network | any control dismisses | not specified | No duration is specified. "Music resumes on its own" has no defined return screen. |
| S20 Ambient (SPEC:523) | S06 playing, Visuals on, idle `ambient_delay_s`. Never over the Dial, menus or notices. | any control acts at once (R10) while Closing plays | S06. A date knob goes straight to S04. | Opening 22 frames. Closing 12 frames. See Item 4. |
| Month notice | brief only | Any control dismisses (notice template). | previous screen | No duration is specified. The brief gives none. |

Per-control behaviour on S04 and S06 (SPEC:223-233):
- **Month turn / Day turn / Year turn:** change month, day (skipping days with no show) or year. Pressing a knob can cause an undo turn (`undo=True`, `steps>1`), which the Dial must apply as that many detents in reverse.
- **Month press:** Menu (here the notice).
- **Day press:** "Next show": another tape that date, else the next date with a show. Day hold: screen off.
- **Year press:** Today in history. Pressed again on today's date: the next year with a show on that date.
- **Select:** play the dialled date. Hold: Tapes.
- **Play/Pause:** toggle. Hold: Random show.
- **Stop:** stop. Hold: none.
- **FFwd/Rew:** next/previous track, and Rew on track 1 restarts it. Hold: seek +30 s / -15 s, repeating on `repeat` events every 0.5 s.
- **Stop hold, Year hold, Month hold:** nothing (GZ-D-014, SPEC:237). These have no hold label, so they are plain `press`.

Hold policy (`hold_label`), from R4 (SPEC:182): `HOLD: RANDOM SHOW` (Play), `HOLD: PICK A TAPE` (Select, only with 2 or more tapes), `HOLD: SCREEN OFF` (Day), `HOLD: SKIP AHEAD` (FFwd), `HOLD: SKIP BACK` (Rew). It returns None for Stop, Month and Year.

Left undefined by the spec (the app must pick):
- Hold labels on S01-S03, notices, S14 and S20, and on FFwd/Rew when no show is loaded.
- Stop on S04 while a show plays.
- S18 and S19 end conditions.
- What "Day press onto a show with no audio loaded" does (Risks 3).
- Controls on S01-S03 (ignore is the obvious choice).

## 2. `input.py`

- `InputModel(hold_label, current_screen)` (`:114`). Pure, with no thread or clock. Methods are `press(control, t)`, `release(control, t)`, `step(knob, direction, t)`, `tick(t)` and the property `any_down`.
- `GpioInput(board, hold_label, current_screen, clock=time.monotonic)` (`:279`). It looks up all 11 devices first (`:292-293`), so a bad board raises AttributeError and changes nothing. Then it attaches the callbacks.
- Board attributes (`_BUTTON_ATTRS`/`_KNOB_ATTRS`, `:227-229`):
  - Buttons: `select`, `play_pause`, `stop`, `ffwd`, `rewind`, `m_button`, `d_button`, `y_button`.
  - Knobs: `m`, `d`, `y`, which must be rotary encoders with `when_rotated_clockwise` and `when_rotated_counter_clockwise`.
  - These match `controls.py:402-433`. The fake board needs exactly these attributes. Event control names are `select, play_pause, stop, ffwd, rewind, month, day, year` (`BUTTONS`, `:38`), and knobs are `month, day, year`.
- Seven event kinds (`InputEvent`, `:44-67`): `press`, `tap`, `hold`, `repeat`, `hold_progress`, `hold_cancel`, `turn`.
  - Fields: `kind, control, t, screen, label, progress, direction, steps, undo`.
  - `press` is only for controls whose `hold_label` is None, and comes at press-down.
  - A control with a label gives NOTHING at press-down. The app first hears of it at `hold_progress` (from 0.25 s), then `hold` (0.7 s), `repeat` (FFwd/Rew every 0.5 s after the hold), or `tap`/`hold_cancel`+`tap` on release.
  - Release after the hold fired gives nothing.
- Constants (`:26-33`): bounce 30 ms (documentation only, `controls.py` sets it), guard 120 ms, bar 0.25 s, hold 0.7 s, repeat 0.5 s, knob guard 150 ms, reverse 60 ms, tick 50 ms.
- Callbacks (`:99-107`). `hold_label(control)` runs once per accepted press. `current_screen()` runs at an accepted press, an accepted step, and a release that can still give a tap. Both run under `GpioInput`'s lock on the gpiozero or tick thread. They must be quick, must not call `GpioInput`, and a raised error gives None (`:324-336`).
- R11 is applied by the model only to `tap` (`:164`). `hold`, `repeat` and `hold_progress` still arrive with the old `screen` token, so the app must discard events whose `event.screen` no longer matches (`docs/UI.md:212-213`).
- Threads: gpiozero callback threads (one lock), and one daemon `ui-input-tick` thread, created at the first accepted press and woken while a control is down (`:344-351`). Its sleeping uses `time.monotonic` while the model uses the injected `clock` (`:385`). Tests that use a fake clock must account for this.
- `close()` (`:301`) must not be called from an app callback. Events are never dropped (unbounded queue).
- The hold bar must be removed by the app: `docs/UI.md:215-219` says that after `hold`, `hold_cancel` or `tap` the release gives no event, so the app calls `renderer.release()` or posts.

## 3. `screens.py` views and the requests that wrap them

| State | Request (anim.py) and fields | Screen function (screens.py) |
|---|---|---|
| S01/S02 | `Boot(title=("TIME","MACHINE"), status, sub)` (`:287-289`). S01: "Connecting to Wi-Fi"/"This can take a minute". 60 s: "Still looking for Wi-Fi"/"Check that the router is on". S02: "Loading shows"/"Almost there". | `boot(rot, title, status, sub, ...)` `:480` |
| S03 | `Collecting(collections, done, count=None)` (`:763-765`). `done` is the index of the band now loading and is clamped. `count` is an int or None. | `collecting(collections, done, rot, count)` `:515` |
| S04 | `Dial(show, show_days, year_counts, hot=None, direction=1, **dial_options)` (`:347`). Options are `settled, now_playing, footer, top_left, hint, flash_off`. Do not pass `roll`: the request fills it. | `dial(...)` `:301`. `top_left="TODAY IN HISTORY"` replaces the artist name (amber), `hint=True` is the first-run hint, `flash_off=True` hides the amber line for the blink. `settled=False` blanks the venue. `now_playing` is a `ShowView`. |
| S05 | `Travel(show, from_year)` (`:410-417`). Runs on until something replaces it. Year count comes from `travel_years(from_year, show year, 20)` (`screens.py:422`). | `travel(s, t, year_shown, chip_text, sc)` `:400` |
| S09 | `RandomTrip(show, years)` (`:436`), where `years` is 20 years in the band's range. `after` is `Travel`, which joins it. | same `travel` |
| Landing | `Landing(show)` (`:476`), `after` = `Spin(show)`. | `landing` `:435` |
| S06 | `Spin(show, state="play", seek=None)` (`:209`). A playing Spin of the same show continues the clock, so progress updates every second are safe. | `playing` `:210`, `playing_ui` `:152` |
| S07 | `Spin(show, state="pause")` / `"stop"` / `"ended"`. Only "play" runs. | same |
| Seek (S06e) | `Spin(show, state, seek=(delta_s, pos_s, dur_s))` | `playing_ui` `:178-189` |
| S08 | `Static("Tapes", lambda: screens.tape_list(identifiers, sel, acc, playing_index))` | `tape_list` `:714` (uses `main_menu`). D-103: two-line menus go through `Static`, not `ListMenu`. |
| Notices S17/S18/S19/Month/Rolled back | `Static(name, lambda: screens.notice(title, message, hint=None, color=AMBER))` | `notice` `:689`. The title is uppercased, the message is uppercased League Gothic, and the hint wraps to 2 lines. |
| S14 | no request. `Renderer.sleep()` / `wake(request=None)` (`render.py:296-313`). | none |
| S20 | `Opening(show)` (`:557`), whose `after` is `Ambient(show)`. Then `Ambient(show, step=0, caption=False)` (`:610`). `Closing(show)` (`:661`), whose `after` is `Spin(show)`. | `opening` `:449`, `ambient` `:257`, `closing` `:463` |
| Shutdown | `ShutDown()` | out of scope (build 6) |

Notes for the app:
- `ShowView` is a frozen dataclass whose `frac` and `track` change with progress. `same_show` (`anim.py:167`) compares collection and date only. "Rolled back" has no spec screen, so use `notice`.
- "Rolled back" has no hold, and the brief gives no text. Open question.
- `Dial` ignores `hot` unless the previous request was also a `Dial`. A first Dial after a post of another kind draws one picture.
- The `Dial` roll needs posts with `knob=True` from the app (`post(request, knob=True)` skips the crossfade, SPEC A11). Posting `knob=False` crossfades on a request kind change.
- The renderer picks `Dial` detent speed from the time of `post()` (`DETENT_GAP`, `anim.py:67`), so posts must not be delayed.

## 4. Ambient (S20) rules

- **Entry (SPEC:525, :246):** S06, playing, Visuals on, `ambient_delay_s` (45) with no input. Never over menus, notices, the Dial or Paused. The app starts a timer from the last input or screen change.
- **Opening:** 22 frames, then `Ambient`. The renderer hands over automatically (`Opening.after`, `anim.py:568`).
- **Track change:** `Ambient(show_new, step=old_step+1, caption=True)`. The melt is 20 frames (`MELT_FRAMES`, `:73`). The caption fades in over 6 frames, holds 120 frames (6 s), and fades out over 6 (`:74-75`). The scene is picked by `show_scenes()` and cycles with `step % len(names)` (`screens.py:238-248`).
- **Every 3 min** with no track change: `Ambient(show, step+1, caption=False)`.
- **Progress updates** while in Ambient: post `Ambient(show_with_new_frac, same step)`. The scene carries on (`anim.py:612-618`).
- **R10:** any control acts at once while Closing plays. A date knob goes straight to S04, and Month goes straight to S10 (here the notice).
- **Pause/stop/end** from anywhere, including the Sonos app, closes to S06.
- **Slow guard** (`render.py:45-46`, `:116-146`): the renderer calls `on_slow_scene(name, fps)` once per scene when it averages under 12 pushed fps for 5 s, and only if `fps_cap >= 12`.
  - The guard also watches Travel (`anim.py:401`), so `name` can be `"Travel"`. The app must turn ambient off only for `name == "Ambient"`.
  - The callback runs on the renderer thread (`_call`, `:660`). It must only set a flag.
- **Hold bar and D-106:** SPEC and the renderer never mention a hold bar over Ambient.
  - Posting any request while the bar is up ends it. `Ambient` posts arrive on track change, which can fall inside a button hold.
  - If `hold_label` returned labels during Ambient, Select, Play, Day, FFwd and Rew taps would fire only on release, which contradicts "acts at once" (R10).
  - See Risks 2.

## 5. Theme overrides and import tests

`theme.py` (`:122-171`) reads overrides only when a mapping is passed in:
- Shape: `{collection: {"name": str, "accent": [r,g,b], "palette": [[r,g,b] x4], "scenes": [names], "years": [first, last]}}`. Every field is optional, and None or empty falls back (`_override`, `:122`).
- Consumers: `theme.band(collection, overrides=None)` (`:135`), `theme.year_range(collection, overrides=None)` (`:164`), `scenes.band_scenes(collection, overrides)` (`scenes.py:314`), `viz.show_scenes(collection, date, overrides)` (`viz.py:193`).
- **They are not wired.** Every call in `screens.py` (e.g. `band(s.collection)` at `:158, 262, 311, 386`, `viz.show_scenes(s.collection, s.date)` at `:245`), `records.py` and `anim.py` (`band` at `:237`) omits overrides, so a loaded `ui.json` would change nothing.
- Wiring needs either a module-level default set in `theme.py` (smallest change, for example `theme.set_overrides(mapping)`) or an argument through every screen function. `docs/UI.md:100-101` says the settings build fills the mapping from `ui.json`.
- `scenes` names are not checked at read time. `viz.make_scene` raises KeyError for a bad name (`docs/UI.md:97-98`), so `settings.py` should validate scene names. A bad override must not crash a frame.

Tests that enforce import rules (to keep green):
- `test/test_ui_screens.py:197-204` `ALLOWED_IMPORTS` has exactly `text` and `screens`. `:264` `test_import_light__the_source_imports_only_the_allowed_modules` asserts exact equality, and `:249` `test_import_light__importing_draws_nothing_and_loads_no_hardware` runs a child-process import probe. Do not add imports to `screens.py` or `text.py`.
- `test/test_ui_screens.py:796` `test_not_wired__nothing_outside_ui_imports_screens_or_text` forbids files outside `timemachine/ui/` from importing `timemachine.ui.screens` or `.text`. `main.py` must import only `timemachine.ui.app`. `app.py` and `adapters.py` are inside `ui/`, so they are fine. `controls.py` and `livemusic.py` must not import them.
- `test/test_ui_render.py:258` `test_classic_screen_unchanged__controls_imports_only_screen_flags`: `controls.py` may import only `screen_flags` from `timemachine.ui.display`. The `with_screen` change must add no `ui` imports, and moving the date logic must not make `controls.py` import a `ui` module (put a shared class in `controls.py` itself, or a non-`ui` module).
- `test/test_ui_input.py:1761` and `:1772`: `livemusic.py` imports only `PressGuard` from `timemachine.ui.input` and none of `InputModel`/`GpioInput`/`InputEvent`. `controls.py` and `ui/__init__.py` must not contain the text "ui.input".
- `test/test_ui_input.py:1034`: `input.py` imports only the standard library.
- `test/test_ui_render.py:289` `test_display_imports_light`.
- `test/test_ui_engine.py:137` `test_init_is_docstring_only`: `ui/__init__.py` is one docstring statement naming `viz.py, theme.py, scenes.py, records.py, docs/UI.md`. New modules can be listed in the docstring only.
- Nothing yet bounds `app.py`/`adapters.py`/`settings.py` imports. The brief's "only `app.py` and `adapters.py` may import from outside `ui/`" has no enforcing test. The new `test/test_ui_app.py` should add one (an AST check like `imported_names`, `test_ui_screens.py:236`).

## Risks and open questions

1. **D-106 vs the brief's ruling 9 vs seek.** The renderer needs silence only while the hold bar is up: from the first `hold_progress` until a `hold`, `hold_cancel`, `tap`, or a `release()`.
   - The app learns of a held control only at `hold_progress`, because no event is emitted at press-down (`input.py:145`).
   - If ruling 9 is read literally ("while any button with a hold is down"), the FFwd/Rew seek display (S06e) can never be posted, since it must appear on `hold` and `repeat` while the button is still down.
   - Recommend: suppress posts from `hold_progress` until that control's `hold`/`tap`/`hold_cancel` event, and let `hold` and `repeat` post. The test "no post reaches the renderer while a hold button is down" should be reworded to "while a hold bar is up".
   - Also decide whether a second control's progress is deferred while the first bar is up.
2. **Hold labels on Ambient, S14, notices, Boot and the Travel screens.** The spec does not say which screens have holds.
   - Returning labels in Ambient delays every action to release, which contradicts R10.
   - Returning labels in S14 delays the wake, so use None (the press fires at once and is swallowed).
   - Suggested policy: labels only on S04 and S06/S07, and None everywhere else. Select's label also needs the tape count, and FFwd/Rew need a loaded show.
3. **"Day press onto a show with no audio loaded" (SPEC:357).** Classic Day press only stages the date (`livemusic.py:562-568`, `next_show`, then `stagedate_event`). The spec does not say whether the new Day press starts Travel. The brief says nothing. The safest reading is "stage only, Select plays", with S05's trigger being a Day press while a stale dial is on screen. Needs an owner decision.
4. **S18 vs the notice template.** SPEC:481 says Select retries and a date knob goes to S04. SPEC:493 says any control dismisses and is not otherwise acted on. S18 is the exception, and the brief's S19 and Month notice follow the template. S19 has no end condition (recheck the network and drop back to the Dial?) and S18/S19/Month have no timeout.
5. **Pause during Ambient.** `Closing.after` is a playing `Spin`. A paused `Spin` posted during Closing does not replace it (`Spin.replaces_follow_up`, `anim.py:226-231`, requires `state=="play"`), so it cuts Closing short. Either let it cut, or post `Closing` and post the paused `Spin` after about 12 frames (0.6 s).
6. **Overrides are unwired** (Item 5). `settings.py` needs a `theme` hook, which touches `ui/theme.py` and probably `viz.py`/`records.py`, and needs a decision on module-global versus argument passing. Brief ruling 4 is wrong to say "as theme.py already reads them".
7. **Screen token design.** `current_screen` must change when an app action changes screens (R11) but not on progress posts. Using the state-machine name (Dial, Playing, Ambient, Sleep, Notice, Tapes, Travel) works, with the opening ambient timer being a case: a press at 44.9 s whose release lands after ambient opens gives no tap. That is accepted by R11.
8. **Time inside the app.** `GpioInput` takes an injected `clock` for events, but its tick thread waits on real `time.monotonic` (`input.py:385`). Tests with a fake clock must feed `InputModel` directly or accept the real 50 ms ticks, as `test_ui_input.py` does.
9. **Month notice fit.** The hint "Classic screen: tools/ui_switch.py classic" is 42 characters and the message "Menus arrive in the next update" is uppercased, wrapped to 3 lines of DISPLAY(24). `notice` (`screens.py:689-708`) caps the hint at 2 lines with an ellipsis. I cannot run code, so ask the executor to render it once and look.
10. **Slow-guard `name` filter** (Item 4): `on_slow_scene("Travel", fps)` is possible, so check the name before switching ambient off.
11. **Seek stalls:** the spec says FFwd/Rew repeat "as fast as the player accepts, no faster than every 0.5 s". The model already limits `repeat` to 0.5 s (`input.py:209`), and the app's worker must drop repeats while a seek is in flight.
12. **Unverified:** I did not read `controls.py`'s `setup_knobs`/`setup_buttons` bodies (the brief says they run before `GpioInput`), the `docs/ARCHITECTURE.md` text, or the `agents/MEMORY.md` rule bodies (only headers were listed). Brief claims about `render.py` (906 lines), `anim.py` (802 lines) and `_Tiers` (`render.py:71-113`) are outside my area and unchecked.
