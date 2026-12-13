# Discovery: ui-input, DESIGN SPEC, UI PACKAGE AND DOCS (read-only, repo e663b6e, main)

Nothing was run. The lgpio/gpiozero `bounce_time` behaviour was not checked externally (that is outside this area), so it is unverified here.

## Brief claims checked

Line numbers are checked against files as they are now.

| Brief claim | Result |
|---|---|
| `controls.py:422-431` `setup_buttons`, no `bounce_time`; Day `hold_time=0.3`, Year `0.5`, Select `hold_time=2, hold_repeat=True` | Holds. 422 is the def and 423-431 are the buttons. Day is `hold_time=0.3, hold_repeat=False` (line 424). Month, Rewind, FFwd, Play/Pause and Stop have no hold args, so gpiozero's default hold is 1 s. |
| `setup_knobs` at `controls.py:396-420` | Holds. They are `RotaryEncoder` with `max_steps=0` and `threshold_steps`. |
| lgpio is the pin factory, `docs/Trixie Setup.md:13` | Holds. The line reads "`RPi.GPIO` needs compiling and nothing imports it (gpiozero uses lgpio)". It is evidence of intent only. |
| `livemusic.py:94-118` `button_handler` | Differs by a little. The def is at line 95 and the function ends at line 120, with `inner` at 113-117. Content matches: a thread per press that waits on `free_event`, and a drop while `MENU_ACTIVE`. |
| `ffwd_button` / `rewind_button` at `livemusic.py:461-500`, `sleep(button._hold_time)` | Holds. `rewind_button` is 460-471 with its decorator, `ffwd_button` is 481-493, and the longpress handlers run to 500. The sleep is at 464 and 485. |
| Callbacks wired at `livemusic.py:1240-1265` | Holds. 1240-1242 are `when_rotated`. `when_pressed` is at 1244, 1247, 1250, 1253, 1256 and 1259-1261. `when_held` is at 1245, 1248, 1251, 1254, 1257, 1263, 1264 and 1265. |
| "`m_button.when_held` at `livemusic.py:1264`" | Holds. Line 1264 is `TMB.m_button.when_held = lambda button: month_button_longpress(button, state)`. `month_button_longpress` is defined at `livemusic.py:514`. `m78rpm.py:998` has its own copy, which is not in scope. |
| `test/conftest.py` `FakeButton` and `FakeRotaryEncoder` record constructor args | Holds. `FakePin` stores `.args` and `.kwargs` (lines 43-47). `FakeButton` is at 61 and `FakeRotaryEncoder` at 65, with `steps = 0`. Callbacks are plain assignable attributes. |
| After build 1, `timemachine/ui/` has `theme.py`, `viz.py`, `scenes.py`, `records.py`; `__init__.py` imports nothing | Holds. Its only content is a docstring (`ui/__init__.py:1-9`). |
| "Tests lift single functions out of `livemusic.py` with `ast` (`docs/ARCHITECTURE.md:110`)" | Holds, line 110 verbatim. `test/test_sonos.py:2822` has the helper that does it. |
| `docs/ARCHITECTURE.md:123` Month hold reaches 78 rpm | Holds. See item 5 for the text. |
| `docs/CONTEXT.md:18` and `:53` | Both hold. |
| `docs/CODEMAP.md:37` "not used by the app yet" | Holds. |
| `docs/UI.md` "Nothing in the box uses it yet"; Layout row `input.py` = "not yet" | Both hold: UI.md:8 and UI.md:29. |
| `docs/Trixie Setup.md:60` says `git checkout trixie` | Holds. |
| `plans/ui-engine/validation/` has a V1 script, planted-pass XML and `no_network.py` | Holds. Files are `v1-ui-engine-tests-pass.py`, `v1-planted-pass.xml`, `no_network.py` and `plan.json`. `plans/sonos/validation/` also exists with the same shape. |
| The spec is "Vesper's spec section 3 (GZ-D-017, GZ-D-018)" | Holds. It is `plans/ui-engine/design/SPEC.md` ("From: Vesper"), section 3 at lines 146-217, and the rulings table is at 680-681. |
| "GZ-D-014 retires the Month hold 78 rpm" | Holds. SPEC.md:237 lists "Month hold 78 RPM" among the leftovers with no screens. |
| "Reference anim A16" matches `progress = (elapsed-0.25)/0.45` | Consistent. See item 3. |

Brief claims not about the repo as it stands, for the orchestrator:
- **Space in a release path.** `agents/MEMORY.md:60-61` says "Mason's approval gate cannot read a release path with a space ... Release the folder instead, such as `docs/` for `docs/Trixie Setup.md`." The brief's Work list has `release: docs/Trixie Setup.md`. It will likely be dropped. The brief already has `release: docs/UI.md` and other docs lines, so `docs/` as a folder may be the fix. The rule is verified in the file. Whether it still applies is not.
- **`timemachine/ui/__init__.py` is not in the Work list.** Its docstring says "Nothing in the box uses this package yet. See docs/UI.md." (`ui/__init__.py:8`). That is stale after this build. A test constrains it: `test_init_is_docstring_only` (`test/test_ui_engine.py:137-143`) requires a single docstring statement that mentions `viz.py`, `theme.py`, `scenes.py`, `records.py` and `docs/UI.md`. It does not require `input.py` to be mentioned.

## Item 1. The written design spec (`plans/ui-engine/design/SPEC.md`)

### Section 3 (lines 146-217), quoted

**Intro and findings table (lines 148-161).** Findings that matter to input:
- Line 152: "Short presses wait out the hold time before acting ... Select does nothing for 2 s. Skip takes 1 s."
- Line 153: "Hold thresholds differ per control: 0.3, 0.5, 1 and 2 s."
- Line 156: "Play/Pause fires on press, then again as a hold."
- Line 161: "Encoders are cheap and read in Python ... Expect an occasional missed or reversed step. Pressing a knob can also turn it one detent."
- Debounce is not discussed in the findings table. The double skip is not mentioned anywhere in section 3.

**R1.** "Every input shows on screen within 100 ms. Handlers never sleep and never wait on the player or the network. They post an event and return. Player and network work runs on a worker."

**R2.** "Press or release, never a delay."
- Stop, Month, Year: no hold action, short press fires on Press-down.
- Select, Play/Pause, Day, FFwd, Rew: hold action yes, short press fires on "Release, if released before 0.7 s".
- "The hold action fires at 0.7 s, once. FFwd and Rew repeat while held (first seek at 0.7 s, then as fast as the player accepts, no faster than every 0.5 s)."
- "After a hold has fired, the release does nothing."

**R3.** "One hold threshold: 0.7 s for every control."

**R4.** "The hold bar (Ref `S06g-hold`, anim A16). From 0.25 s into a press on a control that has a hold action, a bar takes over the top of the screen and fills until 0.7 s":
- Black from y 0 to 16. Label in Inter Bold 11 amber at (5,1). Bar at y 14 to 16: track OFF, fill AMBER, width = 159 × progress.
- Labels: `HOLD: RANDOM SHOW` (Play), `HOLD: PICK A TAPE` (Select), `HOLD: SCREEN OFF` (Day), `HOLD: SKIP AHEAD` (FFwd), `HOLD: SKIP BACK` (Rew).
- "Letting go before it fills cancels the hold and does the short press."
- "Select hold on a date with one tape or none shows no bar and acts as a short press."

**R5.** "A hold is a shortcut, never the only way. Random show and Tapes are also in the Menu. Seeking and screen-off are the two exceptions."

**R6.** "Press guard for knobs. Pressing a knob can turn it. When a knob is pressed: Any step from that knob in the previous 150 ms is undone. Steps from that knob are ignored while it's down and for 150 ms after release."

**R7.** "Knob steps. One detent is one step, everywhere. A lone reverse step arriving within 60 ms of a forward step is dropped. Menus keep their own position from step deltas. They never read or clamp against the date knobs' absolute steps. Save the date knobs' steps when a menu opens and restore them when it closes, as today."

**R8.** "Debounce. Give every button a 30 ms bounce time. Ignore a second press of the same button within 120 ms."

**R9.** Optimistic screen and coalesced commands. Out of scope for this build.

**R10.** "Waking from sleep: the control only wakes the screen. Dismissing a notice: the control only dismisses. Ambient mode: the control acts, and the info comes back." Out of scope.

**R11.** "A press belongs to the screen it started on. If the screen changes between press-down and release, the release is ignored. This stops the Select that chose a menu row from also loading a show."

**R12.** Select never restarts what is already playing. Out of scope.

**R13.** Menus do not touch the music. Out of scope.

### Section 4 and others: what controls do (quoted)

Global controls table (lines 225-233):

| Control | Turn | Press | Hold (0.7 s) |
|---|---|---|---|
| Month knob | Month | Menu: open. In a menu: back one level; at the top: close. | Unused |
| Day knob | Day, skipping days with no show | Next show | Screen off |
| Year knob | Year | Today in history. Pressed again on today's date: the next year with a show on this date. | Unused |
| Select | | Play the dialled date | Tapes for the dialled date |
| Play/Pause | | Toggle | Random show |
| Stop | | Stop. In a menu: close the menu, music untouched. | Unused |
| FFwd / Rew | | Next / previous track. Rew on track 1 restarts it. | Seek +30 s / -15 s, repeating |

- Line 235: "In menus, all three knobs scroll, and pressing the Day or Year knob chooses (section 4, Menu system)."
- Line 237 (GZ-D-014): the Month hold (78 RPM), Stop hold (Update code) and Year hold (IP:9090) are removed from the UI. "If the cleanup build hasn't removed the handlers yet, they must draw nothing."
- Menu system, lines 252-263:
  - "Move: turn any knob, one row per detent. The list stops at both ends, with no wraparound."
  - "Choose: Select, or press the Day or Year knob. Choosing acts on press-down."
  - "Back: Month press goes back one level, and closes from the top level."
  - "Close: Stop closes the menu from any level."
  - "Music: keeps playing. Play/Pause, FFwd and Rew work normally and leave the menu open."
- Line 463: "No confirm step ... the press guard (R6) covers slips."
- Line 508: confirm screen: "Any knob moves, Select or a knob click confirms, Month or Stop cancels."
- S04 (lines 319-320): "Detents less than 100 ms apart skip the roll"; "venue area stays blank until 250 ms after the last detent". These are app timings, not input-model timings.
- S06 Seek (lines 401-405): "Returns 1.5 s after release".
- S14 and S20: wake and ambient (R10).
- Line 697 (section 11): "Button events. R2 needs press-down and release times per button. `gpiozero.Button` provides `when_pressed`, `when_released` and `active_time`."
- Section 8 (line 630, 637): "Input and player threads post state"; "Knobs first ... No input waits on a frame."
- Line 653: "`input.py` (section 3)".
- Rulings table (680-681):
  - GZ-D-017: "Input model: instant acknowledgement, act on press or on release (never after a delay), one 0.7 s hold threshold, press guard, press ownership, optimistic screen, no restart of the playing show."
  - GZ-D-018: "Hold bar from 0.25 s; holds are shortcuts with a Menu path (Random show, Tapes)."

### Terms with a precise meaning the model must serve
- **"Short press"** is not one event. For a control with a hold it fires on release before 0.7 s. For a control without a hold it fires on press-down. The brief maps these to `tap` and `press`.
- **"Acts on press-down"** is used for menu choosing (line 257). Day and Year are no-hold controls in the global table. Select has a hold in the table, but in menus it chooses on press-down. So the same physical control is hold or no-hold depending on the screen. That is the reason for the per-screen policy in brief ruling 3.
- **"Screen"** in R11 is undefined as a granularity. Spec screens are S01-S20. A menu level, a Dial footer switch, a notice and a crossfade may or may not count. The model only compares tokens for equality.
- **"Step", "detent", "forward step"** (R7) versus the brief's `turn` and "previous step".
- **"Within 120 ms"** and **"within 60 ms"**: no reference point is given.
- **"The hold action fires at 0.7 s"** and "released before 0.7 s" leave exactly 0.7 s ambiguous.
- **"From 0.25 s into a press"** is measured from the press, presumably an accepted press-down.

## Item 2. Brief rulings 1-8 against section 3

These are questions with both texts. None is settled here.

**Q1. Exactly 0.7 s.** Spec: "Release, if released before 0.7 s" and "fires at 0.7 s". Brief: "`tap`: release before 0.7 s", "`hold`: fires once at 0.7 s". A release at exactly 0.7 s, or one arriving before the tick that would fire `hold`, can be read either way. The model is event-fed and ticks at 50 ms. Does `release(t=0.7)` count as a tap or a hold? Does `release(t>=0.7)` arriving before a `tick` produce a late `hold`, a `tap`, or nothing?

**Q2. Exactly 0.25 s and the cancel event.** Spec: "From 0.25 s into a press ... a bar takes over"; "Letting go before it fills cancels the hold and does the short press." Brief: "`hold_progress`: from 0.25 s to 0.7 s", "`hold_cancel`: release between 0.25 s and 0.7 s". A release at exactly 0.25 s: is the bar showing, so is there a `hold_cancel`? Release before 0.25 s: the brief gives only a `tap`. Is that right, given the bar was never shown? "Between" does not say whether the ends are open or closed.

**Q3. Order at one timestamp.** The brief orders `hold_cancel` before `tap` ("the bar goes away; a `tap` follows"). The spec has no event names and no order. Is the order a hard contract, and are both returned from one `release()` call, as a list?

**Q4. Last `hold_progress` versus `hold` at 0.7 s.** Brief: "`hold_progress`: from 0.25 s to 0.7 s, on each tick"; test list: "is 0 there and 1 at 0.7 s". At the 0.7 s tick, does the model emit `hold_progress(1.0)` and then `hold`, only `hold`, or only `hold_progress(1.0)` followed by `hold` on the next tick? The reference A16 shows the full bar for 5 frames: `fr[-1]` appears once at i=9 and then 4 more times (`render_all.py:227`). The spec does not say how long the full bar stays once the hold has fired. Is there a first `hold_progress` at exactly 0.25 s with progress 0? "On each tick" with 50 ms ticks is only aligned if ticks run from press-down. The brief says the tick thread starts "while a control is down". It does not say whether tick phase is anchored to the press, so the first tick after 0.25 s may be up to 50 ms late.

**Q5. Tick granularity versus the numbers.** Spec: no tick rate, except "20 fps throughout" (line 12) and the tier drops in section 8. Brief: ticks every 50 ms and `hold_progress` at 20 Hz. The pure model is called with made-up times. So are `hold`, `repeat` and `hold_progress` caught up on a late `tick(t)` (several `repeat` events at once), or only the latest? The spec says "no faster than every 0.5 s", so catching up may violate it.

**Q6. `repeat` timing.** Spec: "first seek at 0.7 s, then as fast as the player accepts, no faster than every 0.5 s". Brief: `hold` at 0.7 s, then `repeat` "every 0.5 s after `hold`". These are consistent: repeats come at 1.2, 1.7 and so on. The brief makes the first seek come from `hold`. Is `repeat` anchored to the hold time or to the last emission? What is the state if a repeat tick is skipped? "As fast as the player accepts" is the app's job and out of the model.

**Q7. Select with one tape or none.** Spec R4: "Select hold on a date with one tape or none shows no bar and acts as a short press." R2: Select's short press fires on release. Brief ruling 3: Select hold on a one-tape date has "no hold (R4)", and ruling 4 says a control with no hold fires `press` on press-down. Does a no-hold Select act on press-down (brief) or on release as the spec's "acts as a short press" suggests? This changes the feel of the Select press and interacts with R11. The brief's reading follows R2's table, where no-hold controls fire on press-down.

**Q8. Which holds exist per screen.** Spec gives holds only in the global table. In menus, Select, Day and Year choose on press-down (line 257). Play/Pause, FFwd and Rew "work normally" in a menu (line 259). It is silent on whether Play/Pause, FFwd and Rew still have holds in a menu, and on Day's hold (screen off) in a menu. The brief delegates all of this to the policy callback. The spec never says what happens if the policy changes while a control is held. The brief reads the policy at press-down only. If the label changes mid-hold, should `hold_progress` keep the press-down label? The brief's wording (label from the callback at press-down) suggests so.

**Q9. A press that starts while another control is down.** The spec is silent on multiple simultaneous presses. The brief is silent too. Does each control keep its own hold timer and bar? The spec has a single bar ("takes over the top of the screen"). Does `hold_progress` carry the control so the app can pick one? Does the tick thread keep running while any control is down? What does a second control's `release` or `hold` do while the first is held? The classic UI handles this with one thread per press and `free_event`. The 120 ms guard is per button, not global.

**Q10. R8 window and boundaries.** Spec: "Ignore a second press of the same button within 120 ms." Brief: "within 120 ms of its previous accepted press". The brief makes the window start at the previous accepted press, so a rejected press does not extend it. The spec does not say "accepted". The brief's PressGuard example (press, release 4 ms later, press 2 ms later) counts the window from press-down to press-down (6 ms apart). A press at exactly 120 ms: ignored or accepted? Is 120 ms measured press-to-press or release-to-press? The spec's "within" is silent. The brief's validation says the second press 6 ms after the first is ignored; "release 80 ms later" is the release of the second press.

**Q11. `release` after an ignored or suppressed press.** Brief ruling 6: "the release that belongs to an ignored press" is ignored. Ruling 5: an R11 mismatch produces "no `tap` (and no `hold_cancel`)". The brief does not say what a `release` produces after:
- a `press` event (a no-hold control): presumably nothing;
- a `hold` (spec says "the release does nothing");
- an ignored press;
- an R11-suppressed press;
- a press the model never saw (the app attached while held, or a control it does not know);
- a knob press (nothing, but the 150 ms post-release window starts).

How the model pairs a release with an ignored press when two presses of the same button overlap is not specified.

**Q12. Release bounce inside a hold.** This follows from the brief's own PressGuard validation case (press, release 4 ms later, press 2 ms later, release 80 ms later gives one `tap`). That 4 ms release produces a `tap` immediately. If the same sequence happened mid-hold, say a release bounce at 0.5 s, the model would emit `hold_cancel` and `tap`, then ignore the re-press. A real hold would die. The spec has only a press-side guard (R8), and hardware `bounce_time` of 30 ms covers it. Do you want a release debounce, or is the hardware filter assumed enough? The brief says "If the lgpio pin factory refuses `bounce_time`, the software guard alone must cover it". The press guard alone does not cover a release bounce.

**Q13. R11 details.** Spec: "If the screen changes between press-down and release, the release is ignored." Brief: "the release produces no `tap` (and no `hold_cancel`)". What if the screen changes between press-down and 0.7 s? Does `hold` still fire? Does the bar get a `hold_cancel` or does it stay? The brief says no `hold_cancel` on a token mismatch at release. If the screen changed, the old screen's bar is gone. If the model suppresses `hold_cancel` and the app's bar belongs to the new screen, there may be a stuck bar. Is the token compared at each tick, or only at release? Also: once the screen changes under a control with no hold (a `press`), nothing needs guarding. R11's motivating example (the Select that chose a menu row) is already covered by "choosing acts on press-down" plus the menu policy returning `None`. So R11 in the brief matters only for controls with a hold. Is that the intended scope?

**Q14. R6 versus R8.** The brief's order of checks is unspecified. When a knob's button bounces, is the second (ignored) press processed by R6's undo and guard extension? The ignored press's release, which comes later, could restart the 150 ms post-release window. R6 says "after release" and R8 says to ignore the release of an ignored press. The two can conflict: an ignored press's release arrives later than the first press's release and, if it is honoured by R6 only, would extend the guard. Which release ends the guard?

**Q15. R6 undo shape.** Spec: "Any step from that knob in the previous 150 ms is undone." Brief ruling 7: "(one `turn` with `undo=True` and the opposite total)". Brief ruling 4: "`turn`: one knob detent, `direction` +1 or -1, and `undo=True` when it reverses steps removed by the press guard." One detent versus a total: if three steps were undone, is that one event with a count, or three events of direction -1? The `turn` event schema needs either a count or several events. If the net of steps in the window is zero (+1 then -1), is there an undo event at all? Do steps that R7 already dropped, or R6 already ignored, count toward the 150 ms history? Is "the previous 150 ms" closed at exactly 150 ms? Does the window use the step's timestamp against the press timestamp?

**Q16. R6 versus R7 interaction.** R7's previous-step memory and R6's undo history are the same stream. Questions:
- (a) Does an R6 undo update R7's "previous step" (the opposite direction would then look like a reversal)?
- (b) Do steps ignored by R6 update R7's previous-step record?
- (c) Does a step 151 ms after release count as the first step for R7, or is the previous step still the one before the press?

The brief's tests say "steps at 151 ms count". Does "ignored ... for 150 ms after release" include exactly 150 ms (ignored) or is it a strict window? "100 ms before a knob press are undone" also leaves exactly 150 ms before open.

**Q17. R7 wording.** Spec: "A lone reverse step arriving within 60 ms of a forward step is dropped." Brief: "A step in the opposite direction arriving within 60 ms of the previous step on that knob is dropped; a second step in the new direction is accepted." The spec says "lone" and "forward step". The brief makes no step "lone": it always drops the first reverse step and accepts the second, which costs one detent on a real reversal (the brief's test says this is intended: "a real reversal (two steps) goes through with one step lost"). Open points: after the drop, what is "the previous step" for the next reverse step: the last accepted forward step or the dropped one? Does the second reverse step need to arrive within 60 ms? If "previous step" means the last accepted step, a fast reversal could drop every reverse step within 60 ms of the last forward one. The spec says only "forward step", so is a lone *forward* step after a reverse one dropped too? Is the "previous step" for the first step ever (no history) treated as no-reverse? Does time zero count? The exact 60 ms boundary again.

**Q18. `turn` and the absolute position.** Spec R7: "Menus keep their own position from step deltas. They never read or clamp against the date knobs' absolute steps." Brief: "The model keeps no absolute position and never clamps." Consistent. Spec also says "Save the date knobs' steps when a menu opens and restore them when it closes, as today", which is the classic menu behaviour with gpiozero's `steps`. This is the app's job.

**Q19. R1 versus `release`.** Spec R1: "Handlers never sleep... They post an event and return." Brief ruling 1 matches. The model's `tap` fires on release; that is the spec's R2.

**Q20. R10 swallowing.** Out of scope for this build, but the model has to leave room. If the app swallows a press (wake from sleep, dismissing a notice), the matching release of a hold-control would still produce `tap` from the model (R10: "the control only wakes the screen"). Is the intended mechanism for the app to change the screen token (R11) so the release is ignored, or should the model offer a cancel method? The brief says R10 is "build 5/6" but does not say whether the model provides such a hook.

**Q21. Day knob's chosen order.** The brief lists the controls as `select`, `play_pause`, `stop`, `ffwd`, `rewind`, plus knob presses `month`, `day`, `year`. The spec's names are Select, Play/Pause, Stop, FFwd, Rew (Rewind), and Month, Day, Year knob. The Power button is not an input control (spec line 698).

**Q22. R3/hold times for the classic UI.** The brief keeps classic hold times (Day 0.3, Year 0.5, Select 2, Month default 1, and so on). The new model uses 0.7 s for all. No conflict, since classic uses gpiozero's own hold logic.

## Item 3. Reference code for the hold bar

**`plans/ui-engine/design/gizz_ui.py:204-208`:**
```python
def hold_bar(im, text, frac):
    """Shown from 0.25 s into a hold until it fires at 0.7 s (GZ-D-018)."""
    d = ImageDraw.Draw(im); d.rectangle((0, 0, W - 1, 16), fill=BLACK)
    label(d, (5, 1), text, AMBER); d.rectangle((0, 14, W - 1, 16), fill=OFF); d.rectangle((0, 14, int((W - 1) * frac), 16), fill=AMBER)
    return im
```
- The function takes `frac` and does not compute it. W is 160, so the fill width is `int(159 * frac)`.
- At `frac = 0` the fill rectangle `(0,14,0,16)` is one pixel wide (PIL rectangles are inclusive).
- The label is drawn with `label()` (`gizz_ui.py:149-152`) in Inter Bold 11 (`LABEL()`).

**`plans/ui-engine/design/render_all.py`:**
- Line 69, the S06g still: `hold_bar(playing(GD, 0.4), "HOLD: RANDOM SHOW", 0.6)`.
- Lines 226-227, anim A16, at `FPS = 20` (`render_all.py:134`): `fr = [hold_bar(playing(GD, i * STEP), "HOLD: RANDOM SHOW", min(1, i / 9)) for i in range(10)]` then `gif("A16-hold-bar-20fps", [playing(GD, 0)] * 5 + fr + [fr[-1]] * 4, FPS)`.

What that gives:
- Progress is linear in frames: `i/9` over 10 frames at 20 fps, reaching 1.0 at 0.45 s of bar time. That matches `(elapsed - 0.25)/0.45` over the 0.25-0.70 s span.
- The animation has 5 frames (0.25 s) with no bar, then 10 bar frames, then 4 more repeats of the full bar (0.2 s).
- Label text: `HOLD: RANDOM SHOW` is the only one drawn in reference code. The other four are in SPEC.md R4 (line 182): `HOLD: PICK A TAPE`, `HOLD: SCREEN OFF`, `HOLD: SKIP AHEAD`, `HOLD: SKIP BACK`. The labels are uppercase text passed in by the caller. The model never needs to build them. It only passes through what the policy returns.

`gizz_viz.py` has no hold or input timings. A grep for `hold`, `0.25` and `0.7` found only scene constants (`speed = 0.7`, `plateau=0.7`, `rng.uniform(0.7, 1.3, 3)`), which are unrelated.

## Item 4. `timemachine/ui/` as built

Files: `__init__.py`, `records.py`, `scenes.py`, `theme.py`, `viz.py`. Stale `__pycache__` directories exist (cpython-313).

- **`__init__.py`** holds a docstring only (`ui/__init__.py:1-9`). It lists `viz.py`, `theme.py`, `scenes.py`, `records.py` with one line each, and ends "Nothing in the box uses this package yet. See docs/UI.md." The test constrains it (`test/test_ui_engine.py:137-143`).
- **Module style:**
  - The first line is a module docstring summarising what the module is. `theme.py:1-6` and `records.py:1-4` are examples.
  - Imports are the standard library first, then third-party, then `from timemachine.ui import ...` (`records.py:5-10`).
  - Private helpers are underscore-prefixed (`_fonts`, `_font`, `_art`, `_BAYER4`).
  - Public functions carry short docstrings, for example `theme.py:27` and `records.py:19-21`, which say what the function returns and any trap.
  - Constants are all-caps tuples with a trailing comment (`theme.py:13-18`).
  - Comments explain why, for example `theme.py:20`: "Found from this file's own path, so the fonts load wherever the package is installed."
- **Cited IDs:** `GZ-D-007` appears once, in `theme.py:137`, in a docstring ("from the collection name (GZ-D-007)"). There are no rule-number citations (R1 to R13) in code yet. The docs cite IDs in prose (`docs/UI.md:10, 14, 20, 35, 39, 63`).
- **Import discipline:** `theme.py` imports `viz` (`from timemachine.ui.viz import seed`) and `records.py` imports `scenes, theme, viz`, so the package does have internal imports. The brief wants `input.py` to import only the standard library.
- **Tests that bind a new module:**
  1. `test/test_ui_engine.py:1371-1413` `IMPORT_PROBE` and `test_import_order`, parametrized over `["viz", "theme", "scenes", "records"]` (line 1401). It runs the module in a child process with a short environment and checks that no hardware module (`HARDWARE_MODULES` at line 1173: `board, digitalio, adafruit_rgb_display, gpiozero, mpv, spidev, RPi`) loads, that no font is read or art made, and that no `timemachine.*` module outside `timemachine.ui` is loaded. A new `input.py` is not in that list, so nothing forces or checks it. The brief's own validation item ("Importing `timemachine.ui.input` loads no numpy and no other `timemachine.ui` module") is new, and the existing probe does not check numpy or sibling modules.
  2. `test/test_ui_engine.py:56-72` packaging: `"timemachine.ui" in kwargs["packages"]`, `package_dir["timemachine.ui"] == "timemachine/ui"`, `numpy` in `install_requires` and `requirements.txt`. `setup.py:20-22` lists the package, so a new module in the package needs no setup.py change.
  3. `test/test_ui_engine.py:1574-1596` `docs_example_source()` reads `docs/UI.md` and requires exactly one python code block (regex at line 1581, assertion at 1582: "docs/UI.md must hold exactly one python block"). **The new "Input model" section in `docs/UI.md` must not add a fenced ```python block.** Use no fence, or `text` fences (the existing page already uses `text` for one snippet, lines 144-146, and bare fences for commands).
  4. `test_init_is_docstring_only` as above.
- **Hardware fakes for the new tests:** `test/conftest.py:43-70` (`FakePin`, `FakeButton`, `FakeRotaryEncoder`) and `install_fakes()` at line 131, which replaces `gpiozero` with a fake module unconditionally. The existing harness imports `timemachine.controls`, so `setup_buttons` can be read with the fakes (the brief's plan).
- **ARCHITECTURE.md:29** says "`ui` modules import nothing from the rest of the package." That holds for the rule, since `input.py` imports no timemachine module.

## Item 5. The docs to change, exact current lines

### `docs/UI.md`
- Line 3-11, "What it is":
  - Line 5-6: "The new UI is a redesign of the Time Machine's screen. It is black, each band gets its own colors, and every show gets a generated "record" picture. The picture can also fill the screen as moving art."
  - Line 8-11: "**Nothing in the box uses it yet.** The package only holds the parts that later builds draw with: colors, bands, fonts, nine art scenes, record art and the dithering that turns pictures into what the panel can show. No existing module imports it, and the classic screen is unchanged. The new UI lands as six builds (GZ-D-021); this page is kept up to date as each one arrives."
- Line 20: "The package is `timemachine/ui/` (GZ-D-022). Later builds add modules next to the first four."
- Layout table (lines 22-37): line 29 is `` | `input.py` | Dial and button input. | not yet | ``. Line 24 `__init__.py` says "A docstring only. It imports nothing."
- Line 41-43: "Each of the four modules that exist can be imported on its own. Importing draws nothing, reads no font and touches no hardware. The one link back from `viz` to `scenes` is made inside `show_scenes` and `make_scene`, so there is no import circle."
- Line 213 mentions fixtures (not affected).
- The page holds exactly one python block (lines 116-139); do not add another.

### `docs/ARCHITECTURE.md`
- Line 13: "Boxes run the `main` branch. The `trixie` checkout in `docs/Trixie Setup.md` step 4 is out of date." This becomes wrong once the Trixie Setup step is fixed. The brief does not name it. See "other lines" below.
- Threads and locks (lines 31-48), table and notes. Line 43: "Never block in a gpiozero callback. It freezes every knob and button. Wrap new button handlers in `@button_handler`." Line 44: "`free_event` means ... The menu holds it for as long as it is open." Line 45: "Waiting and clearing are two steps, so two handlers can rarely both get through. It is not a real lock." Line 48 ends the section. The brief's new line goes after line 48. Line 38 in the table reads "`gpiozero callbacks | one thread for all knobs and buttons; twist_knob runs here`".
- New UI engine section (lines 95-103):
  - Line 97: "Built and tested, not used by the app. No `UI` option exists yet. Contributor guide: `docs/UI.md`."
  - Line 99: "Pillow and numpy only. No hardware imports."
  - Line 103: "Planned rules for later builds: one renderer, push only changed rectangles, and never let drawing block input."
  - The brief does not list lines 97 and 99 for change. Line 99 is wrong once `input.py` exists (it is stdlib-only, but `GpioInput` takes a board). It is still a hardware-free import. The "not used by the app" in 97 is wrong after this build, because `livemusic.py` uses `PressGuard`.
- Long-press trap, line 123: "**Two long presses still reach unmaintained parts.** Holding Month about 5 s saves `MODULE` as `78rpm` and restarts into that app (`month_button_longpress`). Holding Stop about 5 s starts the update service (`stop_button_longpress`)."
- Line 110: "`livemusic.py` cannot be imported in a test. Tests lift single functions out of its source with `ast`." (Brief calls this line 110: holds.)

### `docs/CONTEXT.md`
- Line 18: "Inherited and not maintained: 78 rpm mode, the cloud server, the SD card image and the "Update code" script. The box can still start 78 rpm mode and "Update code" from long button presses."
- Line 53: "The new screen. Only its art engine exists, and the app does not use it. Planned builds after `ui-engine`: `ui-input`, `ui-screens`, `ui-render`, `ui-app`, `ui-menus`."
- Line 37: "**78 rpm mode**: upstream's second app, which plays old 78 rpm records by decade. Not maintained here." (still true.)

### `docs/CODEMAP.md`
- Line 37: "### timemachine/ui/ (5) the new UI engine, not used by the app yet". Lines 39-43 list `viz.py`, `theme.py`, `scenes.py`, `records.py`, `__init__.py`.
- Counts that change with this build:
  - line 6 "`. (220) root`" (counts all tracked files; plans/ui-input files and `test_ui_input.py` add to it).
  - line 18 "`timemachine/ (55)`".
  - line 73 "`test/ (11)`".
  - line 101 "`plans/ (109)`" and the plans list (line 103).
  - line 87 "`docs/ (12)`" (unchanged unless files are added).
- Line 35 of the module list in `timemachine/` says `__init__.py: empty`.

### `docs/Trixie Setup.md`
- Line 57-62:
  ```
  4. Install this repo in editable mode, so `git pull` takes effect without reinstalling:
     git clone https://github.com/drayYC/gizzstream.git ~/gizzstream
     cd ~/gizzstream && git checkout trixie
     pip install -e .
  ```
  The edit is line 60. The file also says at line 1-4 "Running on Raspberry Pi OS Trixie".

### Other lines this build would make wrong, not named in the brief
1. `docs/ARCHITECTURE.md:13` says the `trixie` checkout "is out of date" in `docs/Trixie Setup.md` step 4. After the fix it is stale. The brief says "no other edit to that file" about Trixie Setup, but does not mention this line in ARCHITECTURE.
2. `docs/ARCHITECTURE.md:97` "Built and tested, not used by the app." The classic app now imports `timemachine.ui.input`.
3. `docs/CODEMAP.md:37` header text and the counts listed under item 5 (`(5)`, `(55)`, `(11)`, `(220)`, `(109)`), plus `test/` list line 79 (adds `test_ui_input.py`) and the plans line 103 (adds `ui-input/`).
4. `docs/UI.md:10`, "No existing module imports it, and the classic screen is unchanged." The brief covers the "Nothing ... yet" sentence, but "No existing module imports it" also becomes wrong (`livemusic.py` imports `input.py`). So does the table header on lines 41-43 ("the four modules that exist"), and line 20 ("next to the first four").
5. `timemachine/ui/__init__.py:8`: "Nothing in the box uses this package yet." Stale. It is also not in the Work list.
6. `docs/CONTEXT.md:46`, "The classic upstream screen" under Live now, and `:42`, "a random show (hold Play/Pause)": still true for the classic UI.
7. `docs/CONTEXT.md:64`: "The design code decides pixels; the written spec decides behaviour." Not wrong.
8. `agents/IMPLEMENTATION.md:14`: "Next planned build: `ui-input` (order in `docs/CONTEXT.md`)." It goes stale after the build, and IMPLEMENTATION.md has a change log newest first (lines 16-31) that gets a new entry. These are agents notes, not docs/*.md, so this is probably the orchestrator's close-out job, but the brief's Work list does not include `agents/`. `agents/MEMORY.md:27-28`: "Keep branch names out of docs [ACTIVE]. They go stale. (ui-engine D-44)". The brief's owner commands name `build/ui-input` (fine in the brief, not for docs). Items 2 and 5 of the brief's own answer list ask for exact Pi commands, which belong in REPORT.md, not docs.
9. `docs/ARCHITECTURE.md:38`/`:43` "Never block in a gpiozero callback" is untouched and consistent with `GpioInput`.
10. No other `docs/*.md` file mentions long presses, 78 rpm starting from a button, or the UI not being used. Other hits: `docs/ARCHITECTURE.md:9` and `docs/CONTEXT.md:37` say 78 rpm is not maintained (true).
11. `README.md` and `DEVELOP.md` were not read (outside docs/).

### Where GZ-D-### decisions are recorded
- GZ-D-001, the brief's source for "boxes run `main`; `trixie` is stale", appears in no file except the brief. A search of the repo for `GZ-D-001` returned only `plans/ui-input/BRIEF.md`.
- GZ-D-006 to GZ-D-020 appear in `plans/ui-engine/design/SPEC.md` (the "Proposed rulings" table at lines 665-683, and in the body). GZ-D-014 is also in SPEC.md:237.
- GZ-D-021 to GZ-D-025 are recorded at `plans/ui-engine/BRIEF.md:168-176` ("GZ-D-021: the redesign lands as six builds ..."), and cited in `docs/UI.md`.
- There is no central decision log in `docs/` or `agents/`. `docs/ASSUMPTIONS.md` has open questions only. The memory file cites per-build decision numbers (`sonos D-63`, `ui-engine D-44`), a different numbering (Mason build decisions) from the GZ-D ones.
- Code cites GZ-D IDs rarely (`timemachine/ui/theme.py:137`), docs more often.
- GZ-D-017 and GZ-D-018 are only in SPEC.md:680-681 (and in the brief). GZ-D-014 is only in SPEC.md:237 and the brief.

## Risks and open questions beyond item 2

1. **Spec/design silent areas** for the `input.py` surface: multiple controls down (Q9), what to do on a release with no press (Q11), tick catch-up (Q5), release bounce (Q12) and the hold-cancel-on-R11 gap (Q13). These need rulings before a test can fix them.
2. **`turn` shape contradiction** inside the brief (Q15): ruling 4 says one detent with direction +1/-1, ruling 7 says one `turn` with the opposite total.
3. **Select no-hold timing** (Q7): spec and brief can be read differently on press-down versus release.
4. **R6 versus R8** (Q14) and **R6 versus R7** (Q16): the order of checks is unspecified.
5. **Brief's 78 rpm Month-hold claim**: SPEC.md:237 (GZ-D-014) lists the Month hold as retired. The brief removes only `livemusic.py:1264`. `m78rpm.py:998` keeps its own `m_button.when_held` and `month_button_longpress` (`m78rpm.py:508`). If the owner starts `m78rpm.py` it still wires its hold, but `month_button_longpress` in `livemusic.py:514` stays defined and unwired. After the change, nothing in the classic app can reach the 78 rpm switch, but `m78rpm.py` itself is only started by `MODULE` option. ARCHITECTURE.md:123 should be reworded as the brief says. Check the `month_button_longpress` handler for the Month long press once more: `when_held` for Month uses gpiozero's default `hold_time=1` (the Month button has no `hold_time`), yet the docs say "about 5 s"; the 5 s may include `hold_repeat`. I did not read the handler body (`livemusic.py:514`), so the "about 5 s" is unverified.
6. **Brief's classic wiring test** (read with `ast`): `when_pressed` assignments are `lambda` expressions at module level (`livemusic.py:1244-1261`). A guard wrapper there would change the lambda body. The existing test helper (`test/test_sonos.py:2822`) lifts only named top-level functions, so an `ast`-based check of module-level assignments is new. The Month `when_held` removal check is simple (`TMB.m_button.when_held` at line 1264 is the only match in `livemusic.py`).
7. **`bounce_time` with the classic hold code.** `ffwd_button` and `rewind_button` use `button._hold_time` (`livemusic.py:464, 485`). `setup_buttons` gives them gpiozero's default 1 s. Passing `bounce_time=0.03` does not change that. `test/test_sonos_buttons.py:62, 113, 120` builds a button stand-in with `_hold_time=0.2`. These tests would not break.
8. **Other callers of `setup_buttons`.** `calibrate.py:88`, `connect_network.py` and `testcontrols.py:56` build a `Time_Machine_Board` too, and `bounce_time` there applies to them as well (the brief says "applies to both UIs"). `testcontrols.py:56` builds its own `Button` with no bounce, which is outside the brief's scope.
9. **Confirmations I did not make:** that `gpiozero.RotaryEncoder` has `when_rotated_clockwise` and `when_rotated_counter_clockwise` on the installed version; that `bounce_time` is accepted by the lgpio pin factory; the "about 5 s" Month hold. All are external or in code not read.
10. **Sonos Play bug (brief H2).** The brief's note about Play pausing 13 s after starting on Sonos is in the brief only. The code path (`play_pause_button`) was not read here.

Files referenced:
- /Users/drayensor/dev/gizzstream/plans/ui-input/BRIEF.md
- /Users/drayensor/dev/gizzstream/plans/ui-engine/design/SPEC.md
- /Users/drayensor/dev/gizzstream/plans/ui-engine/design/gizz_ui.py
- /Users/drayensor/dev/gizzstream/plans/ui-engine/design/render_all.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/__init__.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/theme.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/records.py
- /Users/drayensor/dev/gizzstream/timemachine/controls.py
- /Users/drayensor/dev/gizzstream/timemachine/livemusic.py
- /Users/drayensor/dev/gizzstream/test/test_ui_engine.py
- /Users/drayensor/dev/gizzstream/test/conftest.py
- /Users/drayensor/dev/gizzstream/docs/UI.md
- /Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md
- /Users/drayensor/dev/gizzstream/docs/CONTEXT.md
- /Users/drayensor/dev/gizzstream/docs/CODEMAP.md
- /Users/drayensor/dev/gizzstream/docs/Trixie Setup.md
- /Users/drayensor/dev/gizzstream/agents/MEMORY.md
- /Users/drayensor/dev/gizzstream/agents/IMPLEMENTATION.md
