## Brief claims checked

| Claim (brief) | Verdict | Correct ref / note |
|---|---|---|
| `render.py` 906 lines, `anim.py` 802 lines | holds | last lines are `render.py:906` and `anim.py:802` |
| `Renderer(display, clock, fps_cap, on_slow_scene, on_error)` | holds | `render.py:194`; `clock` defaults to `time.monotonic`, `fps_cap=20` is clamped to 1..20 (`:197`) |
| `start/stop/post(request, knob=False)/hold/release/sleep/wake(request=None)/stats` | holds | `render.py:240, 249, 266, 279, 288, 296, 304, 315`; `step()` is `:336` |
| Request classes `Static, Boot, Spin, Dial, Travel, RandomTrip, Landing, Opening, Ambient, Closing, ShutDown, Collecting, ListMenu` | holds | `anim.py:111, 279, 209, 333, 410, 436, 476, 557, 610, 661, 728, 760, 790` |
| D-106: any post ends the hold bar | holds | `render.py:362-363` (`_apply` clears `_bar`/`_bar_fill` when a request arrives). `hold()` is `:279`; a hold taken with a post is applied after it (`:343`). |
| `display.Display(upside_down, psychedelic_row, bgr, brightness=0.8, ...)` at `display.py:106` | holds | full signature also has `stock, clock, panel, light` |
| `screen_flags()` at `display.py:22` reads `~/.screen_desc` | holds | `display.py:22-42` |
| "`Display` default becomes 0.65 so the demo tool matches" | **differs** | `ui_demo.py` has its own default: `--brightness` default 0.8 (`ui_demo.py:83`, docstring `:8`) and passes it to `Display` (`:154-156`). Changing only `Display` leaves the demo at 0.8. |
| `render._Tiers` at `render.py:71-113`: one tier for everything; window resets after a change or a gap over 0.5 s; consecutive requests share a window | holds | class `:71-113`, `PAUSE=0.5` at `:44`, gap rule `:87-88`. Nothing resets it on `_begin`, so Travel, Landing and Spin share one window. |
| Landing 17.3 fps, Opening 15.0, Closing 18.0, push 15-17 ms (Travel 25 ms), 10.1 ms in `pi_bench` | not checkable here | These are box numbers. The 10.1 comes from `pi_bench.py:159` (`direct`). See item 4 for what it does and does not time. |
| Landing dropped the tier to 15 and the spin then stayed at 15 | consistent with the code | Landing has `after=Spin` and 16 frames, so `_count_for_tier` counts it (`render.py:681-686`). Spin follows with no gap over 0.5 s, so it shares the window (`:87`). |
| `tools/pi_bench.py` opens the panel the same way | holds | `pi_bench.py:119-128` makes `Display(upside_down, bgr, brightness=1.0)` |

Other facts I found that the brief does not state:
- `test/test_ui_render.py` has 35 hits on `0.8`. Many are `g.light.values[-1] == 0.8` (e.g. `:558, 811, 905, 1097, 1398`). Three are in the demo header parametrisation (`:3461-3464`) and one is the header line `brightness 0.8` (`:3658`). `docs/UI.md:484, 527, 550` also say 0.8.
- `RandomTrip`, `Dial`, `Boot`, `Collecting`, `Ambient` etc. take no `on_*` hooks. Only the `Renderer` has `on_slow_scene(name, fps)` and `on_error(name, error)`, and both run on the renderer thread (`_call`, `render.py:656-662`).

## 1. Renderer API as built

- **Loop.** `_loop` (`render.py:324-334`) runs `delay = self.step()` then `self._wake.wait(delay)`. An exception logs, waits `ERROR_PAUSE`, and carries on. `step()` (`:336-345`) does `_take()`, `_apply(picture, light)`, `_apply_hold(hold)`, `_advance()`, and returns the soonest of the advance, bar, resend, `display.tick()` and dark delays. A test drives `step()` with a fake clock.
- **Slots.** There is one slot each for the picture (`_slot`), the light (`_light`) and the hold bar (`_hold`), all under one lock (`:201-207`). The newest post wins. `post(request, knob)` stores `(request, knob, time of post)` (`:266-277`). `knob=True` skips the crossfade (`_post`, `:372-381`).
- **Request protocol** (docstring `anim.py:1-33`). A request has `name`, `after` and `start(shared) -> run`. A run has `rate` (20.0), `length` (None runs on), `frame(i) -> Frame` and optionally `continues` and `finish()`. Optional request hooks are `replaces_follow_up(base)`, `waits_for(current)`, `keeps` and `crossfades`. `Frame(image, push=WHOLE, ready=None)` is at `anim.py:83-96`. `image` may be a callable. `push` is `WHOLE`, `ROWS` or a tuple of landscape boxes. `ready` is one dithered, packed bytes per box.
- **How a request becomes frames.**
  - `_begin` (`:457-497`) fills `shared` with SHOWN, LAST, POSTED and PICTURE, calls `request.start(shared)`, and keeps the run.
  - `_advance` (`:512-554`) computes `n = floor((now-t0)*rate)`. It skips late frames, always shows the last frame of a finite run, hands over to `after` at the planned moment, and holds `_pending` for `waits_for`.
  - `_draw` (`:607-623`) times draw and push, sets `_due_at` to the next grid point, and calls `_measure`.
  - The first frame of every request is forced to `ROWS` (`:717`).
  - A crossfade (`_fades`, `:412-417`) runs 3 blends at 20 Hz when the request type changes, unless `knob` is true or the request has `crossfades=False`. Landing, Opening, Closing and ShutDown have `crossfades=False`.
- **`on_slow_scene`.** `_Guard` (`:116-146`) fires once per watched scene when the pushed rate stays under 12 fps for 5 s. Only runs with a `watch` attribute count (Travel and Ambient). It is off when `fps_cap < 12` (`:675`). The guard is reset on sleep and wake.
- **`on_error`.** `_fail` (`:635-654`) logs, calls `on_error(name, error)`, drops the request, and goes on to its `after` or follow-up. With no picture ever drawn it shows a "Screen trouble" notice (`_show_trouble`, `:880-896`).
- **What the app posts.**
  - `anim.Static(name, draw)` (`anim.py:111-120`) is a one-frame picture from a zero-argument `draw()`. Use it for S17/S18/S19 (`screens.notice(...)`), the Month notice and "Rolled back". It is one frame, so it never counts for the tier (`_count_for_tier`, `:682-684`).
  - `anim.ListMenu(title, rows, sel, acc, current=None)` (`anim.py:790-802`) is for menus (build 6). Rows are pushed as ROWS at 2.5 Hz only while a row is `searching`.
  - Notice 4 s timing is the app's job. The renderer has no timed request; the app must re-post after 4 s.
- **What `docs/UI.md` already says.** "Rendering" starts at `docs/UI.md:353` and the API table at `:368`. The guard text is at `:451`.

## 2. Landing, Opening, Closing

All three are computed live today.

**Landing** (`anim.py:458-497`, `screens.py:435-446`). Frame `i` is `screens.landing(show, i, rot=(i+1)*STEP, last_travel)`.
- Frames 0-3: `Image.blend(last_travel, zoomed_record(art, rot, 1.0, acc), (i+1)/4)`. These need the last Travel picture, which comes from `shared[PICTURE]` (`:494-496`), so they depend on live pixels.
- Frames 4-11: `playing(s, rot, ui=0, k=1-(i-3)/8)`.
- Frames 12-15: `playing(s, rot, ui=(i-11)/4)`.
- The angle is fixed per frame and does not depend on the held angle, so frames 4-15 depend only on the `ShowView`. `finish()` sets `ANGLE` and `RUN_ON` to `16*STEP`.
- `LANDING_FRAMES = 16`.
- `Frame(image)` is WHOLE for every frame.

**Opening** (`anim.py:538-575`, `screens.py:449-460`).
- `_OpeningRun` takes `start = _held(shared)`, the last drawn angle. The turn is `total += STEP*max(0, 1-k/14)` for 22 frames, so angle `= start + turns[i]`.
- Frames 0-3 are `playing(ui fade)` and 4-13 are `playing(k=(i-3)/10)`. Both use the angle. Frames 14-21 are `blend(zoomed_record(angle), ambient(s, 0, sc), (i-13)/8)`. The scene stands at t=0, so `ambient(...)` is deterministic and does not depend on the angle.
- So every Opening frame depends on the start angle. In practice the angle is a multiple of `STEP = SPIN/20` (2π/36), because Spin and Landing run on whole steps. That gives 36 distinct starts.
- `start()` also builds a live scene (`_live`, `:521-535`) that Ambient keeps; the prebuilder must use its own scene instance.

**Closing** (`anim.py:643-679`, `screens.py:463-474`).
- Frames 0-2: `blend(last_ambient, zoomed_record(art, i*STEP, 1.0, acc), (i+1)/3)`. `last_ambient` is the last Ambient picture, which is live.
- Frames 3-8 are `playing(ui=0, k=1-(i-2)/6)` and frames 9-11 are `playing(ui=(i-8)/3)`. Both depend only on the show. `rot = i*STEP`, fixed.
- `finish()` sets `ANGLE` and `RUN_ON` to `11*STEP`.

**Existing strip tests that compare their pixels** (all in `test/test_ui_render.py`, via `panel_matches` / `display_mod.pack565(strip[i])`):
- `test_strips__A3_landing` (`:2326-2343`). It also checks the Spin hand-over at `17*STEP`.
- `test_strips__A13_opening` (`:2792-2807`). It uses the `opening_frames` fixture (`:2785-2789`), built at angle 0 with `coasted(0.0, i)`.
- `test_strips__A14_closing` (`:2810-2825`).
- `test_strips__A2_travel` (`:2311`) and `test_strips__A1_record_spin` (`:1473`) are not pre-built but share the panel path.
- `test/test_ui_screens.py`: `test_strip_parity` (`:577`) compares `ui_samples.strip_frames` to the reference PNGs. `test/ui_samples.py` has `_trip` (`:200`), `_opening` (`:210`), `_closing` (`:215`) and `strip_frames` (`:239`, dithered with `viz.to_panel`).
- "Pre-built path equals live" is best proven by running these tests with the pre-built request, and by adding a new byte equality check `prebuilt == pack565(viz.to_panel(live_image))`.

**Concrete design shape.**
- Unit: one frame is `pack565(viz.to_panel(img, 0, 0)).tobytes()` for the whole 160x128 box at (0,0), which is the same as `push_image` (`display.py:195-200`). That is 160*128*2 = **40,960 bytes**.
- Landing: precompute frames 4-15 (12 frames, 491,520 B) and the four zoomed records for frames 0-3 (as 4 RGB images of 61,440 B, 245,760 B total). At `start()` the live frames 0-3 blend `last_travel` with the stored zoomed image, then dither and pack. Total about 0.74 MB per transition. Keyed on the whole `ShowView` and not on collection and date.
- Opening: precompute all 22 frames for one start angle `k*STEP` (901,120 B, about 0.9 MB). Each further angle costs another 0.9 MB (36 angles would be 32 MB, so build one only).
- Closing: precompute frames 3-11 (9 frames, 368,640 B) and the three zoomed records (184,320 B, 3 RGB images). Frames 0-2 stay live: blend, dither, pack, as the brief says. Total about 0.55 MB.
- Mechanism. A `Prebuilt` holder that is not part of the request's equality or hash (`field(compare=False)`) is read by `start()` at post time. Per frame it returns bytes if built, else None, and the run falls back to live for that frame. A late builder is then harmless. A "cancel" flag drops it on show change.
- Frame shape. `Frame(image=<callable that makes the live picture>, push=((0,0,160,128),), ready=(bytes,))`. The `ready` branch at `render.py:718-725` pushes as is. Gaps to fill in `render.py`:
  1. The first frame is forced to `ROWS`, which needs a PIL image and does `to_panel`+`pack565` (`_push_rows`, `:838-851`). Opening frame 0 differs only in the text area, so ROWS is the cheapest push there. Add a `packed` input to `_push_rows`.
  2. `image` must stay valid as a callable. A hold bar, a failed push (`_resend_whole`, `:756`) and the next request's crossfade or Landing/Closing `last` all call `_picture()`. Do not rebuild the image from the packed bytes (`display._unpack565`): re-dithering a dithered picture gives different pixels.
  3. `Display.push` (`display.py:180`) still runs `np.rot90(...).tobytes()` and `shown.copy()` per call. Storing the bytes in panel order and using `push_rotated` (`:186`) skips the rotation copy, but `Frame.ready`'s contract is landscape. That needs a new flag.
- Opening depends on the spin angle (see item 3 risk below). The build has to start Opening at a hand-over where the angle equals the built one. `waits_for(current)` (`anim.py:21-28`, called at `render.py:403`) only gets the request, not the run or `shared[BASE]`, so the renderer needs one small change (pass the run or an angle), or `_OpeningRun` must check `abs(held - built_angle) < 1e-6` and otherwise use live frames. Under a 15 or 10 fps tier frames are skipped, so the exact angle may not be drawn. `ANGLE` is the last drawn frame, not the planned one. A live fallback must exist.
- The thread must not touch `shared` (renderer-only, `anim.py:32`). It must use its own `screens.scene_for(show)` for Opening's `ambient(show, 0, sc)`.

## 3. `_Tiers` (`render.py:71-113`) and ruling 11

- **Choice.** `index` is into `TIERS = (20, 15, 10)` (`:38`). `_fps()` is `min(fps_cap, TIERS[index])` (`:599`). `add(started, ended)` collects `(end, cost)` samples over `UP_AFTER = 5 s`. Once `span >= WINDOW = 2 s` it averages the last 2 s. Over `SLOW_DOWN[2] = 0.055` goes to tier 2; over `SLOW_DOWN[1] = 0.035` goes to tier 1 (`:101`). Climbing needs `span >= 5 s` and a 5 s average at or under `SPEED_UP[index]` (0.030 for 15, 0.050 for 10), one step at a time (`:104-107`).
- **Resets.** `reset()` runs after a move (`_move`), after a gap over `PAUSE = 0.5 s` (`:87-88`), on `_fall_asleep` and `_wake_up` (`:429, 439`), and when a still picture is counted (`_count_for_tier`, `:683-684`). `_begin` does not reset it.
- **What counts.** `_count_for_tier` (`:681-689`) counts any run with `length is None or length > 1 or request.after is not None`. That includes Landing, Opening, Closing (they have an `after`) and ShutDown (length 40). Crossfade blends (`_draw_blend`) do not call `_measure`, so they are already outside the window, but they do use `_fps()`.
- **Changes ruling 11 needs.**
  1. Key the tier by animation kind. Add `enter(kind)` called from `_begin`: when the kind (the request's `name`) changes, reset the window and set `index` to what that kind last held, else 0 (a plain dict).
  2. Mark the short transitions as not moving the tier. Use a request attribute in the style of `crossfades` and `keeps` (the renderer holds no list of names, `:383-390`), for example `moves_tier = False` on Landing, Opening, Closing and ShutDown. Their frames then skip `_tiers.add`, and entering and leaving them must neither change nor reset the stored indices.
  3. Frames of the short transition must not seed the next animation's window. Skipping `add` is not enough: the gap rule only resets after 0.5 s, and Closing is 0.6 s but Landing/Opening at a slow tier could be shorter. An explicit reset on kind change covers it.
  4. `step`/`_draw` use `self._fps()` for the grid, so a transition inherits the current index. Say which tier a short transition runs at: it keeps whatever the animation before it had.
  5. Keep resetting the stored indices on sleep and wake (`:429, 439`) and probably on `post(knob=True)` Dial kinds (a Dial is length 3 with no `after`, so it never counts).
- **Existing tier tests to keep or adapt.** `test_tiers_down__40_ms_goes_to_15` (`:1179`), `..__36_ms` (`:1197`), `..__54_ms_stays_at_15` (`:1205`), `..__60_ms_goes_to_10` (`:1215`), `test_tiers_up` (`:1226`), `test_tiers_ignore_short_bursts` (`:1245`, and `..__a_still_picture_does_not_count` `:1267`), `test_fps_cap` (`:1276`). They post `Scene`/`running()` fakes in `test_ui_render.py`; check that each fake has a stable `name`, since kind-keying would treat different names as different animations. The `:1245` test posts "still" and "running" alternately and expects tier 20.
- **New test (brief):** Landing at 40 ms a frame, then Spin at 10 ms, with Spin at 20 fps from its first frame.

## 4. Full-frame push cost (code trace, no measurement possible here)

Path for a WHOLE frame (Landing, Opening, Closing, Travel, Ambient):
1. `_draw` times `run.frame(n)` as draw (`render.py:613`). The push is `ended - drawn` (`:673`), so it includes everything below.
2. `_push` (`:710-736`): `_picture()`, `mode WHOLE` goes to `_push_picture` then `display.push_image(image)` (`:742`).
3. `Display.push_image` (`display.py:195-200`): `viz.to_panel(im, x, y)` then `pack565(...)` then `push`.
4. `viz.to_panel` (`viz.py:253-263`): `np.asarray(im.convert("RGB")).astype(np.float32)`, then `np.tile(_BAYER_UNIT, (h//4+2, w//4+2))` allocated per call (float64), then 3 per-channel loops with float64 `a + b*st`, `round`, `clip`, `*st`, then `astype(uint8)` and `Image.fromarray`.
5. `pack565` (`display.py:66-77`): `np.asarray(im)`, three `astype(uint16)` and shifts, `|`, `astype(">u2")`.
6. `push` then `_pixels`, `panel_rect`, `_send` (`:202-226`): `self.shown.copy()` (40 KB), assign the region, `_send_block` runs `np.rot90(pixels, turn).tobytes()` (a strided transpose copy), then `panel._block(*rect, wire)`.
7. adafruit `_block`: CASET, RASET, then RAMWR with one `write` of the whole 40,960 bytes, no chunking in the library (checked in the library source on GitHub, not in the Pi's installed copy).

What `pi_bench` times for 10.1 ms (`pi_bench.py:152-159`): `push_frame` is `disp.push_rotated(data, 0, 0, 160, 128)` with `data` already made by `viz.to_panel_bytes` outside the timer. The timed part is `_pixels`, `panel_rect`, `rot90` view, `shown.copy()`, assign, `panel_order.tobytes()` reused as `wire`, and the SPI write. At 40 MHz, 40,960 B is about 8.2 ms of wire time, so 10.1 ms is roughly wire time plus a little overhead.

**Candidate causes of 15-17 ms in the renderer, in order of likelihood:**
1. The renderer's push time includes the dither and pack, which `pi_bench` leaves out. Its scenes go through the LUT path (`viz.to_panel_bytes`, `viz.py:221-225`, a table lookup). The renderer's screens yield RGB images, so every frame runs the float64 `to_panel` plus `pack565` (steps 3-5). On a Pi 4 that plausibly costs 4-7 ms. This alone explains most of the 5-7 ms gap for Landing/Opening/Closing (WHOLE path).
2. `to_panel` is wasteful in ways that keep the same pixels: a fresh `np.tile` of 184x... float64 per call, float64 promotion of `a[..., c] + b[..., 0] * st` (`b` is float64), and `uint8` to `Image` to `array` round trips. A cache of the tiled Bayer map keyed `(h, w, x0%4, y0%4)`, plus integer or float32 math, should be small and keep exact output. Use the existing strip tests to prove it.
3. `np.rot90(...).tobytes()` in `_send_block` (`display.py:247`) does a transposing copy that `pi_bench`'s `push_rotated` skips. Sub-millisecond to about 1 ms on a Pi. `push_rotated` with pre-rotated bytes removes it for pre-built frames.
4. Backlight PWM at brightness below 1.0. `pi_bench` opens at `brightness=1.0` (`pi_bench.py:126`, then `fade(1.0, 0)`), so the PWMLED sits at constant 1.0. `ui_demo` runs at 0.8 (`:83`), and the brief's owner pick is 0.65. A `PWMLED` below 1.0 may use a software PWM thread, which can steal CPU or the GIL during SPI writes. I could not confirm how gpiozero or lgpio implements it on Trixie. This cannot be told apart from cause 1 without running both on the box. Suggested check: run `pi_bench --screen` with `Display(brightness=0.65)` and the demo with `--brightness 1.0`.
5. Travel at 25 ms. Travel uses the same WHOLE path as Landing, so code alone does not show why it costs 8-10 ms more. Travel frames are fully noisy RGB, and `scene_frame` plus `travel()` text drawing are drawing, not push. Treat the 25 ms as unexplained by code: it needs an on-box profile (`cProfile` around `_push`, or splitting `push` into dither, pack and SPI timers). `_draw_blend` is not counted, so the crossfade into Travel is not the cause.
6. A thread-safety effect: `_publish` and `tick()` run each round (cheap) and the GIL can be held by the numpy loop. Minor.

Fix size: causes 1-3 are small to medium and in our code (a cached tile and cheaper math in `viz.to_panel`, the rotation copy). Most of the saving for the three transitions comes from pre-building (ruling 10), which removes the dither and pack from the frame path altogether. Cause 4 is a measurement to take on the box. This is Standard rather than Small if `viz.to_panel` is touched, because `test_ui_engine.py`/`test_ui_screens.py` strip parity depends on exact bytes.

## 5. `Display`, `ui_demo.py`, `pi_bench.py`

- `Display(upside_down=False, psychedelic_row=None, bgr=None, brightness=0.8, stock=False, clock=time.monotonic, panel=None, light=None)` at `display.py:106-107`. `brightness` is clamped to 0.1..1.0 (`:114`), and `MIN/MAX_BRIGHTNESS` are `:18`. It is used only in `_set_level` (`:316`: `min(self.brightness, level*self.brightness)`) for a PWM light. The fade runs in `FADE_STEPS = 12`. `ui_demo.header_line` prints it (`ui_demo.py:148`). On/off lights ignore it.
- `screen_flags()` (`:22-42`) returns `{"psychedelic_row", "bgr"}` from `$HOME/.screen_desc`. `Display.__init__` calls it when either flag is None (`:110`). The classic screen also imports it, so keep the signature.
- Backlight ownership: `LIGHT_PIN = 19` (`:16`), made in `_make_light` (`:156-171`) as `PWMLED(19, initial_value=0)`, else `LED`, else none. It is made in `Display.__init__` (`:129-132`) and released by `close()` (`:335-350`). That is why `controls.Time_Machine_Board` must not build its classic screen (ruling 3). `ui_demo` and `pi_bench` also claim it, so the service must be stopped (`ui_demo.py:28, 218`).
- `ui_demo.py` structure. `main(argv, pace, sleep, tour)` (`:207`) parses args, builds the display (`make_display`, `:152`, with `NullPanel`/`NoLight` for `--no-panel`), creates `Renderer(display, on_slow_scene=..., on_error=...)` (`:223-227`), starts it, and runs `play` over the beats of `build_tour` (`:88-132`). `play` (`:188-204`) posts each beat, sleeps, then reads `renderer.stats()["animations"]` for the named animations and prints `stat_line` (`:135-140`). The final block starts at `--- paste this back ---` (`:245`).
- What must change for the pre-built path in the demo. Landing is posted straight after Travel (`ui_demo.py:110-111`, 1.5 s then 0.9 s), Opening straight after `Spin` (`:121-122`), Closing after Ambient (`:127`). The tour must build first, as the app does: create the pre-built holders and start the builder when each show's Travel/Spin starts, post `Landing(show, prebuilt=...)`, `Opening(show, prebuilt=...)` and `Closing(show, prebuilt=...)`, and wait until the holder is ready (or print "built in X ms"). Include a `--live` flag to compare. Its tests are at `test_ui_render.py:3336-3670`; the header assertion at `:3658` and `"0.8"` at `:3461-3464` change with the brightness default.
- `ui_demo` default brightness `0.8` (`:83`) and its docstring (`:8`) must be changed to 0.65, plus `docs/UI.md:484, 527, 550`.
- `pi_bench` opens at `brightness=1.0` and times `push_rotated`, so it stays a floor. To make the numbers comparable, add a line that times `push_image` of an RGB picture (the real path) and, ideally, a 0.65 run. `pi_bench` tests: `test_ui_engine.py:1416-1567`, `test_ui_render.py:3601, 3663`.

## Risks and open questions

1. **Tier test churn.** Per-kind tiers (item 3) touch seven existing tier tests and the fakes' names. Decide the `moves_tier` attribute name and which tier a short transition runs at.
2. **Brightness default.** Changing `Display(brightness=0.65)` breaks about 30 asserts of `0.8` in `test_ui_render.py`, the demo header test and three doc lines. The brief names `Display` only. `ui_demo`'s own 0.8 must change too, or the demo will not match.
3. **Opening depends on the spin angle.** One pre-built angle needs the renderer to start Opening on that exact angle. `_defer`/`waits_for` cannot see the run (item 2), the angle is the last drawn one, and a slow tier skips frames, so the build needs a live fallback and a decision on API (extra argument to `waits_for`, or a check in `_OpeningRun`). The brief's "at most one turn, 1.8 s" assumes 20 fps. At 15 fps the target frame may be skipped, so also say what happens when the idle time runs out first.
4. **The `ShowView` can change between pre-build and post** (track title, `n`, `frac`, `sbd`, `flac`, `room`, `offline`). `playing(...)` draws all of them (`screens.py:152-232`), so a pre-built Landing/Opening/Closing is only valid for an equal `ShowView`. Key on the full frozen dataclass (`screens.py:43-59`), not on collection and date. `frac` changes every second, so "same show" is not enough for Opening/Closing. This needs a ruling: key on the text parts only, or exclude `frac` and the progress bar from the pre-built part.
5. **Threads and shared caches.** `records._art` (`records.py:15`) and `theme._fonts` (`theme.py:23-31`) are plain dicts with no lock. Two threads at once can build the same art twice. More serious, Pillow `FreeTypeFont` objects are shared between the renderer and the builder, and I did not find that Pillow guarantees a font object is safe across threads. Consider building text with per-thread font objects, or serialise text drawing.
6. **GIL.** A Python thread cannot have a lower priority. "Low priority" means small steps (one frame per step) with a short sleep between them, so a 33 ms Pi frame build does not delay a 50 ms frame. Most of the work is in numpy and PIL, which release the GIL, but the Python parts do not. The Landing build has to finish inside Travel's 1.2 s (Sonos about 6 s). About 12 frames at about 34 ms each is about 0.4 s on a Pi, which is tight but fits if the thread gets CPU time. Measure on the box.
7. **Memory.** Per frame 40,960 B (RGB565) or 61,440 B (a PIL RGB). Landing about 0.74 MB, Opening about 0.9 MB, Closing about 0.55 MB, so about 2.2 MB at most for all three, small for a Pi 4. Dropping them on a show change keeps it bounded.
8. **First-frame ROWS and hold bars.** The pre-built `ready` branch is skipped when a hold bar is up (`render.py:718`) or on a request's first frame. Both fall back to `image()`, so keep a live image callable (or accept a one-off live frame) and test both.
9. **Push cost fix scope.** Do not change `to_panel` output (exact bytes feed the strip tests and the reference PNGs). The fix in cause 2 is to cache the tile and cut allocations only, then prove byte equality on all strips. Causes 4 and 5 need box measurements the orchestrator cannot get on the Mac. This needs one executor step on unit 1, or a note in REPORT.md.
10. **Not run here.** I read only. I did not run any tests or timings, and the numbers in the brief are the owner's from unit 1.

Files (absolute): `/Users/drayensor/dev/gizzstream/timemachine/ui/render.py`, `/Users/drayensor/dev/gizzstream/timemachine/ui/anim.py`, `/Users/drayensor/dev/gizzstream/timemachine/ui/display.py`, `/Users/drayensor/dev/gizzstream/timemachine/ui/screens.py`, `/Users/drayensor/dev/gizzstream/timemachine/ui/viz.py`, `/Users/drayensor/dev/gizzstream/timemachine/ui/records.py`, `/Users/drayensor/dev/gizzstream/tools/ui_demo.py`, `/Users/drayensor/dev/gizzstream/tools/pi_bench.py`, `/Users/drayensor/dev/gizzstream/test/test_ui_render.py`, `/Users/drayensor/dev/gizzstream/test/ui_samples.py`.
