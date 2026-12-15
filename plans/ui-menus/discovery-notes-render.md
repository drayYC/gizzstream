# Discovery notes: render-prebuild (ui-menus, ruling 13)

Read-only pass. Nothing run. Files read: BRIEF.md, docs/CONTEXT.md, docs/ARCHITECTURE.md, AMENDMENTS D-98..D-101 and D-120, and the code below. Timing numbers on the Pi are from the brief only; the fps arithmetic in item 3 is my inference.

## Brief claims checked

- Only art-only frames are pre-built, `prebuild._draw` `:40-49`: CONFIRMED. `RANGES` (`prebuild.py:26`) is Landing `range(4,12)`, Opening `range(4,14)`, Closing `range(3,9)`.
- Counts 8/16, 10/22, 6/12: CONFIRMED. `anim.LANDING_FRAMES=16` (`anim.py:67`), `OPENING_FRAMES=22` (`:72`), `CLOSING_FRAMES=12` (`:74`).
- D-120, Landing built at play dispatch: CONFIRMED, with one nuance. `app.py:243-244` (`_dispatch`) calls `_warm()` (`:161-169`) when the controller emits `play`. That happens at Select, in `_start_travel` (`states.py:508-522`), not at `on_playing`. `states.py:242` only asks for the same holder again. Holders are keyed `(kind, collection, date)`, and `_warm` cancels the holders of any other show (`app.py:167-168`).
- `OPEN_AHEAD = 3` at `states.py:38`: CONFIRMED. `_warm_opening` is `:779-786`, `_open_ambient` is `:788-795`.
- Opening is built `ambient_delay - 3` s into an idle spell (default `ambient_delay_s` is 45, `settings.py:32`): CONFIRMED.
- Closing is built when ambient opens, `states.py:790`: CONFIRMED. `_close_ambient` (`:811-816`) asks for it again and gets the same holder.
- 40,960 B per frame: CONFIRMED. It is 160x128x2, from `pack_panel` (`display.py:80-90`).
- Numbers 24 frames and "979 ms" are consistent with about 41 ms a frame on the Pi (24 x 40,960 = 983 KB held).
- `test_ui_app.py:2430` `month` notice, and the 0.25 s `COALESCE`: out of my area, not checked.

## 1. `prebuild.py`

- `Prebuilt(kind, collection, date, rotation, align=None)` (`:51-92`). Key `(kind, collection, date)` (`:68`). It has no ShowView text fields in its key, and none go into `_draw`. `frames` is `{i: bytes}`. `ready` means all frames built and not cancelled (`:81-83`). `frame(i)` returns None if cancelled or missing, and the renderer then draws live (`:85-87`). `cancel()` clears the frames (`:89-92`).
- `angle_index = (align or 0) % 36` (`:71-74`). Only Opening uses it.
- `_draw` (`:40-49`) builds a `ShowView(collection, date)` with no venue, track, n, N or frac (`step`, `:134`). It calls `screens.playing(..., ui=0, k=...)` only:
  - Landing: `playing(show, (i+1)*STEP, ui=0, k=1-(i-3)/8)`
  - Opening: `playing(show, index*STEP + turns[i], ui=0, k=(i-3)/10)`, with `turns` from `_opening_turns()` (`:29-37`)
  - Closing: `playing(show, i*STEP, ui=0, k=1-(i-2)/6)`
- `Builder` (`:95-169`):
  - Thread `ui-prebuild`, a daemon, started lazily on the first `queue()` (`:107-114`).
  - Priority: on Linux only, `os.setpriority(..., prio + NICE)` with `NICE=10`, capped at 19 (`:159-163`).
  - It builds one frame per `step()`, then sleeps `YIELD = 0.005` s (`:164-168`).
  - The job is `(holder, frames left, turns)`. A cancelled holder is dropped. A frame error logs the exception type only and leaves that frame to be drawn live (`:138-140`).
  - `step()` is also callable without a thread, which the tests use.
  - `pack_panel` touches no shared state, so it is safe on this thread (`display.py:80-90`). Fonts are per thread (module docstring).
- Memory today: 24 frames x 40,960 B = 983,040 B per show. Ruling 13 (16 + 22 + 9 = 47 frames if Closing's first 3 stay live, or 50 if all) is about 1.9 to 2.0 MB. That matches the brief's "about 2 MB".
- Angle match check, two places:
  - `Opening.start` (`anim.py:607-613`) drops `pre` if `align is not None and pre.angle_index != align`.
  - `_OpeningRun.__init__` (`anim.py:562-576`) drops `pre` if the held angle `_held(shared)` differs from `pre.angle_index*STEP` by more than 1e-6. Otherwise it starts from the built angle exactly.
  - Either failure draws every frame live. `_Poster.post` (`app.py:43-59`) sets `align = pre.angle_index` only when `pre.ready`. The renderer then holds the Opening until the spinning record is at that angle (`render._align_wait`, `:424-435`, which can wait up to 35 frames, about 1.75 s). That is D-98 and D-107.
  - An Opening built without `align` always uses angle 0. So every real Opening waits for the record to come round to index 0, so up to about 1.75 s of extra delay after the ambient delay. This is existing behaviour. It costs no fps.

## 2. `anim.py` frame composition

All three requests carry `pre` with `compare=False`. They have `moves_tier = False` (`:504`, `:600`, `:709`). `_built(pre, i)` (`:105-107`) returns bytes or None. `_frame(make, panel)` (`:110-112`) returns `Frame(make, panel=bytes)` with a lazy image, or `Frame(make())` when there are no bytes. A live frame is therefore a `Frame` with the default `push=WHOLE` (`:100`), and it is pushed whole.

**Landing** (`_LandingRun` `:474-488`, `screens.landing` `:435-446`)
- Frames 0-3: `Image.blend(last_travel, zoomed_record(art, rot, 1.0, acc), (i+1)/4)`. The `last_travel` picture is `shared[PICTURE]()`, the Travel frame on the panel when Landing starts (`Landing.start`, `:513-517`). Travel is `length=None` and runs until something else is posted. The tunnel is drawn at `t = i/20` with the year text. Landing only waits until Travel has run 24 frames (`TRAVEL_WAIT`, `:68`, `waits_for` `:510-511`). In a real load the last Travel frame depends on how long the load took, so it is **not known at Dial settle**. These 4 frames cannot be pre-built pixel-exact. Only the target `zoomed_record(...)` half can be cached.
- Frames 4-11: record only. Pre-built today.
- Frames 12-15: `playing(s, rot, ui=(i-11)/4)`. This is the full text layer (`playing_ui`, `screens.py:152-207`) at alpha ui. It depends on:
  - collection and date;
  - venue;
  - `clean_track(track, n)`, n and N;
  - sbd and flac tags;
  - room;
  - offline;
  - frac (the 3 px progress bar, quantised to `int(160*frac)`).
  - Track title, n/N, tags and room are only known after the tape loads (`on_playing`, `states.py:228-243`; `_view`, `:568-577`). At Dial settle only collection, date and venue are known (`:420-425`).
- Rotation: `rot = (i+1)*STEP`, whole steps.

**Opening** (`_OpeningRun` `:558-581`, `screens.opening` `:449-460`)
- Frames 0-3: `playing(s, rot, ui=1-(i+1)/4)`. This is the text fading out. It depends on the same view fields as Landing 12-15, at the moment ambient opens. The track, n and frac will differ from a view taken at Playing start, and frac changes about every second.
- Frames 4-13: record only. Pre-built today.
- Frames 14-21: `Image.blend(zoomed_record(art, rot, 1.0, acc), ambient(s, 0.0, sc), (i-13)/8)`.
  - `sc` is the live scene, made and warmed in `_live` (`:541-555`, `scene_for` plus `frame(0.0)`). It is seeded per show, so it is deterministic. The blend at t=0 should be buildable if the builder makes its own scene and warms it the same way (**to be verified by a byte-equality test**, since `trails` keeps history).
  - `ambient()` (`screens.py:257-280`) also draws `_progress(d, s.frac, acc, track=BLACK)`: a 3-row bar at rows 125-127 that depends on `frac` at open time. `title=0` gives no caption.
- Angle: `rot = start + turns[i]`, with the coast `STEP * max(0, 1 - k/14)` summed.

**Closing** (`_ClosingRun` `:681-695`, `screens.closing` `:463-474`)
- Frames 0-2: `blend(last_ambient, zoomed_record(...), (i+1)/3)`. `last_ambient` is the live scene on the panel, so it is not buildable. This is the ruling's exception.
- Frames 3-8: record only. Pre-built today.
- Frames 9-11: `playing(s, rot, ui=(i-8)/3)`. This is text, with the same dependencies as Landing 12-15, at close time.
- Rotation: `rot = i*STEP`.

**What decides pre-buildable:** a frame depends only on (collection, date), the seeded scene at t=0, and the record angle. Those frames are already exact or can be. A frame is not pre-buildable when it blends the **panel's last picture** (Landing 0-3, Closing 0-2). It is also not pre-buildable when it carries **per-moment text or progress** (venue, track, n/N, tags, room, offline, frac). The ordered 4x4 Bayer dither is per pixel and anchored to screen coordinates (`viz.py:65-70`, `to_panel`). So a region of a built frame can be patched exactly, for example the 3 bar rows 125-127 or the text band. That is a patch of the packed bytes, not a full rebuild.

## 3. `render.py` push path, and why pre-built was slower on unit 1

- Frame loop: `_advance` (`:541-583`) draws the frame due. `_draw` (`:636-652`) times `run.frame(n)` as draw and `_push` as push, then sets `_due_at = _grid_after(...)` (`:631-634`). A frame that is late is **skipped**, never queued. The fps in `ui_demo` is `(frames-1)/span` over the frames **actually drawn** (`_Numbers`, `:174-203`), so every skipped frame costs fps. On a 12-frame Closing, 11 drawn of 12 gives 10/0.55 = 18.2 fps, and 9 drawn gives 8/0.55 = 14.5 fps. The brief's numbers fit these counts: live Closing about 1 skipped frame, pre-built about 3. Landing 17.3 is 2 skipped. Opening 17.1 is about 3 skipped, and 16.4 is about 4. Each skipped Closing frame is 1.8 fps; each skipped Opening frame is 0.9 fps.
- Wait: there is no wait counter today. It is the idle between a frame's push and the next frame's due time (`_wake.wait(delay)`, `:347`). Per frame it is the grid interval minus draw minus push (about `1000/fps - draw - push`).
- `_push` (`:741-772`):
  - Pre-built: a frame with `panel` bytes, `mode is WHOLE`, no hold bar, and not the first frame of the run goes to `display.push_rotated` (`:749-753`). No dither, pack or turn. `_send` still copies `shown` and assigns the region (`display.py:226-227`), and sends 40,960 B (`:259-263`, `wire` is given).
  - First frame of every request: `mode = ROWS` (`:748`). It forces `image()`, so frame 0 is drawn live and pushed with the row-diff (`_push_rows`, `:874-887`).
  - Live: `Frame(image)` with push `WHOLE`, so `push_image` does dither + pack + a whole 40,960 B send (`_push_picture`, `:774-784`; `display.push_image`, `:208-213`). So **live frames also push the whole screen**, not changed rows. The saving from pre-build is draw plus dither/pack only. Push time is the same; the SPI send is 40,960 B at `BAUDRATE = 40000000` (`display.py:19`, about 8 ms of wire time plus driver overhead).
- Tiers (`_Tiers`, `:72-` and `TIERS = (20,15,10)` at `:38`): Landing, Opening, Closing, ShutDown and crossfades have `moves_tier = False`, so they neither move the tier (`_count_for_tier`, `:710-712`) nor reset it. They run at the tier in force (`_grid_after` uses `min(run.rate, self._fps())`, `:631-634`). So a tier dropped to 15 or 10 by an earlier animation, for example **Travel**, which does move the tier, caps Landing and Opening below 19 fps.
- Pre-built Landing draw is 17.6 ms against 33.4 live: that is half the frames at about 0 and half at about 35 ms. The text and blend frames (0-3, 12-15) stay live and still skip frames. That is why fps did not improve. Ruling 13 is aimed at this.

Likeliest reasons pre-built Opening and Closing ran slower than live, in order:
1. **Not the pre-build running during the animation, in the demo.** `ui_demo.Ahead.wait()` (`tools/ui_demo.py:109-114`, called at `:272`) finishes all three holders before `renderer.start()` (`:275`). The builder thread is idle (`_wake.wait`) during the tour. So GIL contention from the builder is **not** in the unit-1 `ui_demo` numbers. It does exist in the app flow: `app.py:243-244` queues Landing at Select, so about 0.65 s to 1 s of pure-Python builder work competes with Travel's frames (about 1.2 s or more). I could not measure the GIL effect. This is the contention that ruling 13's earlier build points would remove from the animation. It is also a possible way for Travel to drop the tier (Travel does move it) and so cap everything after it. Nothing in `ui_demo` shows that. **In our code, but only in the app, not in the demo.**
2. **Single-run noise and frame quantisation.** The live and pre-built runs are two separate invocations. One extra skipped frame is 1.8 fps on Closing. Variation of 2 frames is within what an unpinned Pi 4 does (CPU clock changes, other processes). With the builder idle and the frames cheap, the CPU may drop its clock between frames, so the live text frames (9-11, about 35 ms) then start slow. This is **not in our code** and is a guess. It cannot be settled from the code. It needs repeated runs and a per-frame log.
3. **The live frames that still skip are the same in both paths.** Blends and text still cost more than 50 ms with push. Pre-build does not touch them. It removes only the cheap-to-skip middle. So pre-built can only match live at best, unless the expensive frames are also built. **Our design.**
4. **`push_rotated` is not cheaper to send than `push_image`.** Wire bytes are equal (40,960). It saves dither+pack only (about 5 to 10 ms on the Pi; unmeasured). **Our code, not a cause of the slowdown.**
5. **Opening `align`.** With `align=0` the demo's Opening waits for the record's angle (`:161`, `render._align_wait`). That delays the start but not fps, since fps is measured from the first frame drawn.
6. Not causes: the angle mismatch falling back to live. The demo posts `Opening(show, opening, 0)` right after `Spin`, and `pre.angle_index == 0 == align`. The remaining check is `1e-6` on the held angle. If it had fallen back, Opening would have been live-identical, not slower. Nothing in the run shows it did fall back. The report should log it (see item 5).
- The fix, if the cause is ours: build every frame (ruling 13), and take a per-frame skip count so the slowdown is visible and measured.

## 4. `states.py` timing today, and where the new triggers go

- Landing queued: `app._dispatch` at the `play` command (`app.py:243-244`) via `_warm`. The controller asks again at `on_playing` (`states.py:242`), which is a lookup of the same holder.
- Opening: `_warm_opening` (`:779-786`) once per idle spell, at `now - start >= ambient_delay - OPEN_AHEAD`. Posted by `_open_ambient` (`:788-795`) with `Opening(view, self._pre("opening", view))`. `_warmed` guards the once-per-spell.
- Closing: `_open_ambient` calls `_pre("closing", view)` at `:790`. `_close_ambient` (`:811-816`) posts `Closing(view, _pre("closing", view))`.
- **"Dial settles on a date with a show (after the venue delay)"**: `_dial_turn` sets `_settle_at = now + VENUE_DELAY` (0.25 s, `:25`, `:459`). `_step_dial` (`:438-451`) fires at `:444-446` and calls `_post_dial(..., settled=True)`. `tape_available()` is the model's check for a show on that date (used at `:463`). The venue and collection come from `self.lookup(iso, shownum)` and the Dial `show` (`:420-425`). Other `settled=True` places: `on_loaded` (`:210`), `_dial_day` (`:478`), `_dial_year` (`:491`), `_flash` (`:443`).
- **"Playing starts"**: `on_playing` (`:228-243`). The gate is `_arriving()` (`:828-830`), then `_enter("playing")` at `:241`. The `Opening` build can be asked there. `_view(now)` is built at `:242` and `:243`.
- **Date change dropping the old Landing**: today only `_warm` drops other-show holders, and only on `play`. A Dial-settle trigger needs a new call (a `cancel` of holders whose key differs from the settled show). `Controller` is pure and only has `pre_for(kind, view)`. So either `pre_for` does the dropping inside `App._holder`, or the controller gets a second callback such as `pre_drop`. The holder stays one per kind (`_holders`), which gives the "one set per kind, about 2 MB" bound.
- Landing started at settle runs while the user may still be turning knobs (a Dial reel roll is 3 frames). That is some GIL contention with the Dial's own frames. The venue delay of 0.25 s makes a quick scroll cheap, since a build starts only after that gap, and a date change cancels it.

## 5. `tools/ui_demo.py`, and the tests

**Today** `ui_demo.py` prints per animation (`stat_line`, `:174-179`) `fps, draw avg (worst), push avg (worst), tier, frames`. It is fed by `renderer.stats()["animations"]` (`render._Numbers.values`, `:193-203`, published at `:722-726`). `Ahead.lines()` (`:116-120`) prints `pre-built <kind>, N frames, B bytes held` and the total build time. `--live` skips pre-building (`:86-87`, `:262`). Tour beats: Landing (`:149`), Opening (`:160-161`), Closing (`:166`). Opening is posted with `align=0` over the Spin.

**To add** (the brief: per transition fps, mean/worst ms for draw/push/wait, and pre-built frame count):
- `Renderer._Numbers.add` (`render.py:183-191`) has draw and push only. Add a `wait` value (idle: the gap from one frame's end to the next frame's start; mean and worst), plus a count of frames **skipped** and frames **pushed from bytes**. Publish them in `values()`. The tests pin the `STAT_LINE` regex and a numbers dict (`test_ui_render.py:3427`, `:3449`), so both `stat_line` and the test regexes change together.
- `stat_line` gains `wait X ms (worst Y)` and `built N/M frames` (number of frames pushed from bytes out of those drawn, which is more telling than the holder's `len(frames)`).
- Only `Ahead.hold` knows the holders (`made`). Per-transition built count can come from the renderer (a count of `push_rotated` calls in an animation), which also catches fallbacks. That one number would show an angle fallback, which the demo can't show today.
- The demo should also run its pre-build **during** the tour, not before, to match the app. Today `Ahead.wait()` hides contention. Add a flag, or time the real order: Landing at settle, Opening at Playing start.
- Print worst-frame ms plus skipped count so the 1.8 fps quantisation is visible.

**Tests that run on the pre-built path today**
- `test_ui_app.py:2901-3205`, 16 tests keyed `test_prebuilt__*`, using `pre_built`, `pre_live` (`:2860-2889`), `check_bytes_equal_live` (`:2892-2898`), `pre_spy`, `pre_app_rig`:
  - bytes equal live at rotations 90 and 270 (`:2901`, `:2905`, `:2910`)
  - thread name `ui-prebuild` (`:2914`)
  - cancel (`:2930`)
  - missing or cancelled frame goes live (`:2971`)
  - Opening off-angle goes live (`:2983`)
  - Landing and Closing push the built frames with the live text of the moment (`:2996-3006`)
  - hold bar and resend (`:3009`, `:3023`)
  - Opening waits for its angle (`:3036`)
  - app flow Landing (`:3076`), app flow Opening (`:3097`)
  - queue timing: Landing at the play dispatch and Opening and Closing not (`:3147`); Opening 3 s before the delay, once, Closing when it opens (`:3157`); the input moves the Opening ask (`:3177`); the two Ambient tests (`:3190`, `:3205`)
- Tests that **pin today's behaviour and will change** with ruling 13:
  - `RANGES`, the 8/10/6 frame sets, and `calls == [p.frames[i] for i in RANGES[kind]]`.
  - `:2996` (text is live, built for another track) and `:3076` (Landing `show.track == "Scarlet Begonias"` with a holder built before the track was known).
  - `:3147` (only Landing is queued at the play dispatch) and `:3157` (the Opening ask at `delay - 3`).
  - `ui_demo` stat-line tests at `test_ui_render.py:3420-3470`, `STAT_LINE` and `TOUR_CALLS`.
- Strip tests: `test_ui_render.py:2327` (A3, `strip_frames("A3-landing")`), `:2793` (A13, with `opening_frames` at `:2787`) and `:2811` (A14). All three post `anim.Landing(GD)`, `anim.Opening(GD)` and `anim.Closing(GD)` with **no `pre`**, so they run the live path. `test_ui_screens.py:577` `test_strip_parity` and `panel_matches` (`test_ui_render.py:1415-1427`) are the reference. D-101: the strip files are not fed bytes, and the check is `panel_matches` per pushed frame. To run build 3's strips on the pre-built path, make those three tests parametrised with a built `pre` (built by `pre_built(kind, rotation)`) and check each pushed frame with `panel_matches` plus the strip file comparison, as the live versions already do.

## Decision candidates (recommendation)

1. **Scope of "every frame" for Landing's text and Closing's text.** Text frames need track, n/N, tags and room (known only at `on_playing`), and frac. Recommend: build the **record frames and the zoomed-record halves** at Dial settle; build the **text frames when the view is known** (Landing at `on_playing`, Opening and Closing text at `ambient_delay - 3` and at ambient open as today); key every holder by the pixel-relevant view fields (cleaned track title, n, N, tags, room, offline, venue, `int(160*frac)`) so a stale holder is never pushed. If the key differs at use, rebuild or draw those frames live. Owner decision: does "pixels equal live" tolerate a late text build, or must the text come from the same view?
2. **Landing 0-3 and Closing 0-2 (blend the last picture).** Cannot be pre-built exactly: the last picture is unknown. The brief names only Closing's first 3 as the exception. **Landing's first 4 frames are the same kind** and the brief omits them. Recommend: treat both alike. Pre-build the `zoomed_record` target and do the blend and dither live (cheap relative to drawing the record), or leave them live. Needs the owner's OK that Landing 0-3 is a second exception.
3. **Opening frames 14-21 and progress.** Buildable only if the builder's scene at t=0 equals the live one (verify with a byte test), and the bar rows come from the frac at open time. Recommend patching rows 125-127 at use (exact with ordered dither) rather than rebuilding for every frac.
4. **When to start building.** Recommend Landing at Dial settle on a date with a show (`_step_dial`, `states.py:444-446`, only if `tape_available()`), cancelling the old one on a date change (a new `pre_drop` callback or `_holder` doing it). Keep the `_warm` call at `play` as the "at Select at the latest" fallback. For Opening, build the record frames at Playing start (`on_playing`), and **refresh the text frames at `OPEN_AHEAD` only if the key changed**. Closing as now.
5. **Make the build not compete.** Even before Select, a ~1 to 2 s Python build overlaps with Travel and with the Dial. Options: (a) lower `sys.setswitchinterval`; (b) build in a worker **process** (the frames are pure functions of the show and return as bytes, about 2 MB through a pipe; the Pi 4 has 4 cores; fonts and theme are per process); (c) leave as is and measure. Recommend (c) first with the new demo numbers, then (b) if the contention is real. I could not measure it from here.
6. **Report the cause honestly.** From the code the demo numbers cannot be explained by the pre-build running. The report should say so, and say the likely cause is noise on 1.8-fps frame quantisation plus the unchanged expensive frames. Recommend the demo runs each mode 3 times and prints skipped frames, so one run can't mislead.
7. **Opening `align`.** Always 0, so every real Opening waits up to about 1.75 s for the record to reach angle 0. Not in the brief. If it matters for feel, a per-frame-angle build is 36x the memory, so leave it and note it in the report.
8. **Tests.** Parametrise the three strip tests with a built holder, update the `prebuilt` tests listed above, and add one that a date change drops the old Landing and that Landing starts at Dial settle and Opening at Playing start (the brief's validation line).

Not verified: the builder scene at t=0 equals the live scene byte for byte (needs a test run); Pi timings; whether `trails` history changes the second `frame(0.0)`.

Key files (absolute):
- /Users/drayensor/dev/gizzstream/timemachine/ui/prebuild.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/anim.py (`:474-519`, `:558-613`, `:681-719`)
- /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py (`:152-232`, `:257-280`, `:435-474`)
- /Users/drayensor/dev/gizzstream/timemachine/ui/render.py (`:174-203`, `:424-435`, `:541-652`, `:710-772`)
- /Users/drayensor/dev/gizzstream/timemachine/ui/display.py (`:66-90`, `:193-239`)
- /Users/drayensor/dev/gizzstream/timemachine/ui/states.py (`:38`, `:228-243`, `:438-460`, `:508-522`, `:568-577`, `:772-816`)
- /Users/drayensor/dev/gizzstream/timemachine/ui/app.py (`:43-59`, `:149-169`, `:243-244`)
- /Users/drayensor/dev/gizzstream/tools/ui_demo.py
- /Users/drayensor/dev/gizzstream/test/test_ui_app.py (`:2860-3205`)
- /Users/drayensor/dev/gizzstream/test/test_ui_render.py (`:1415`, `:2327`, `:2793`, `:2811`, `:3388-3470`)
