# ui-render Phase 1 discovery: drawing code and animation spec

I read the files only and ran nothing. Everything below comes from reading the code and the spec. The Pi timings in the brief are unchecked because they were measured on the box. Paths are under /Users/drayensor/dev/gizzstream.

## Brief claims checked (my area)

| Claim | Result |
|---|---|
| `timemachine/ui/` holds theme, viz, scenes, records (with `zoomed_record`), input, text, screens | Holds. `records.py:79` is `zoomed_record`. |
| `screens.py` public functions: playing, playing_ui, ambient, scene_for, scene_frame, dial, travel (`sc=`), travel_years, landing, opening (`sc=`), closing, boot, switching, collecting, main_menu, list_menu, confirm, info(pairs), notice, tape_list, hold_bar (copy) | Holds, all present (lines in item 2). `ambient` also takes `sc=`. `ShowView`/`RowView` at `screens.py:44` and `:63`. |
| `travel_years` returns the 20 eased values and the caller holds the last | Holds (`screens.py:422`; the `frames=20` default, last value is the target). |
| `tools/pi_bench.py` and `tools/render_screens.py` exist | Holds. |
| `pi_bench.py:30` `PANEL_BOX = (0, 0, 127, 159)`; pushes with `disp._block(...)` of `viz.to_panel_bytes(...)` | Holds. The calls are at `pi_bench.py:156` and `:171`, with `*PANEL_BOX` as inclusive x0, y0, x1, y1. |
| `pi_bench` does not handle the psychedelic offset | Holds. There is no `psychedelic` or offset text in the file. |
| "One record spin frame 19.1 ms (rotate, light, dither)" | Matches what `pi_bench.spin_frame` measures (`pi_bench.py:83-88`). That is the bare record on a black 76x66 box with no artist label, no text overlay and no `playing()` composition. See Risks. |
| Scene timings of 0.8 to 2.3 ms | Not checked. `pi_bench.py:76` measures `viz.to_panel_bytes(scene, scene.frame(t))`, the lookup-table path. It does not measure `screens.scene_frame` plus `to_panel`. |
| "SPEC section 11: drop a scene below 15 fps" | Holds (`SPEC.md:691`). |
| "SPEC 8.5: fall back to `disp.image()`" | Partly. `SPEC.md:634` says "Keep `disp.image()` as the fallback". The "log once" part is the brief's own addition. |
| 8.2, 8.3, 8.4, 8.6, 8.7 (35 ms to 15 fps, 55 ms to 10 fps, 2 s average), 8.8, 8.13 | Hold (`SPEC.md:631-645`). |
| Ambient guard under 12 fps for 5 s (S20) | Holds (`SPEC.md:539`). The spec says ambient switches itself off for the session; the brief hands that to build 6. |
| A1 36 frames, A3 16, A8 20+12, A9 40 at 0.92, A11 3, A12 3, A13 22, A14 12, A15 20, A6 2.5 fps | All hold against the table at `SPEC.md:604-621`. |

Where the brief and SPEC disagree or leave a gap:
1. **A2.** The brief says it "runs on until stopped". The spec says it ends when audio starts, then runs A3, and the timeout is 20 s with no audio, which goes to S18 (`SPEC.md:361-365`). A "Stop" cancels the load and returns to S04. The "at least 24 frames" rule agrees.
2. **Regions.** Ruling 2 lists boxes for A1, A4, A12, A16 and A17 only. SPEC adds:
   - A5: 22x22 around the current mini record.
   - A6: the LOOKING row.
   - A9: the spin box 84,0,76,66.
3. **A7 and A10.** The spec has no A7. A10 is the backlight, which belongs to `display.py`. The brief's animation list (ruling 3) rightly leaves both out.
4. **A11 has no reference.** The design code has no crossfade, and no screens function. The spec only says 3 frames, 0.15 s. The blend weights are therefore undefined. `closing` uses (i+1)/3 and `landing` uses (i+1)/4, which would be the natural choice.
5. **A16 timing.** The brief gives none. SPEC R4 (`SPEC.md:179-184`) says the bar appears 0.25 s into the press and fills until 0.7 s. The labels are `HOLD: RANDOM SHOW`, `PICK A TAPE`, `SCREEN OFF`, `SKIP AHEAD` and `SKIP BACK`.
6. **A9 per-frame decay.** The spec says speed x 0.92 per frame, which conflicts with ruling 6's "time-based". The renderer will need the frame index to come from elapsed time.

## 1. SPEC sections 7, 8 and 11

Section 7 is at `SPEC.md:600-624`. "All at 20 fps unless noted. `STEP` = 0.1745 rad."
- STEP is exactly 2π/36, because `SPIN`/20 = 2π(100/3)/60/20. A loop of 36 frames is therefore exact, and one turn takes 1.8 s.
- The table has no easing column. The only easings are in the code:
  - A2 and A8 use `travel_years`: ease-out cubic `1-(1-t)^3` with t=(i+1)/frames (`screens.py:422-432`).
  - Reel roll offset is linear: `round((1-p)*36)`.
  - The record opening uses smoothstep `e=k*k*(3-2k)` (`records.py:84`).

| ID | Frames, speed | Region | Easing | Stops |
|---|---|---|---|---|
| A1 | 36-frame loop at 20 fps, +STEP per frame. Cached per show, built during the first turn. | 84,0,76,66 | none (linear spin) | Pause, stop or end. Stopped or ended dims the record to 45% (`screens.py:223`). |
| A2 | At least 24 frames, then runs on. The year count uses 20 frames and then holds. | full | year count ease-out cubic | Audio started, then A3. Timeout 20 s goes to S18. |
| A3 | 16: frames 0-3 blend travel to the record, 4-11 shrink (k 0.875 to 0), 12-15 text fades in at quarter steps. | full | k linear in i, then smoothstep inside `zoomed_record` | After frame 15 the Playing screen stays. |
| A4 | 36-frame loop, "cached once" (neutral swirl art). Used on S01 and S02, and S13. | 84,0,76,66 | none | When the screen changes. S01 to S02 keeps spinning without a restart. |
| A5 | 36-frame loop of the current mini record (live). | 22x22 around the current mini record | none | When the current band finishes. |
| A6 | 3 steps at 2.5 fps (a dot step every 0.4 s). | the LOOKING row | none | When discovery ends. |
| A8 | 20 flicker frames, 12 ease frames, then A2. The chip reads "RANDOM SHOW" and changes to `MON D` after the ease (`SPEC.md:424-429`). | full | cubic over the 12 ease frames | Continues into A2. |
| A9 | 40 frames (2 s), speed x 0.92 per frame, using `boot(...)` with "SEE YOU / SOON". | 84,0,76,66 | geometric decay | The record is stopped, then the backlight fades out, then the OS shutdown runs. |
| A10 | 0.4 s in at boot, 0.6 s out, 0.3 s in on wake. | backlight | none | The brief gives 12 PWM steps (`SPEC.md:642`). |
| A11 | 3 frames, 0.15 s. Skipped for anything a knob turn causes. | full | blend weights unspecified | |
| A12 | 3 frames at 20 fps. | the reel's box, y 17 to 52 | linear offset, p=(i+1)/3 | A new detent snaps to the new value and restarts the roll, so rolls never queue. Detents under 100 ms apart skip the roll (`SPEC.md:314-316`). |
| A13 | 22: frames 0-3 text fades out, 4-13 the record opens (coasting to a stop), 14-21 dissolve into the live scene. | full | smoothstep on the record size | After frame 21 the scene stays. |
| A14 | 12: frames 0-2 dissolve to the record, 3-8 shrink, 9-11 text fades in. | full | | |
| A15 | 20 frames (1 s) crossfade between two live scenes. The caption fades in over 0.3 s, holds 6 s, then fades out. Every 3 min with no track change it melts to the next scene with no caption. | full | linear blend (i+1)/20 | |
| A16 | Bar visible from 0.25 s into a hold, filling to 0.7 s. | 0,0,160,17 | linear fill | A release before it fills cancels the hold and does the short press. |
| A17 | 1 frame per detent. | changed rows | none | |

Section 8, quoted briefly:
- 8.1 "One renderer owns the screen."
- 8.2 "A static screen is drawn once and not redrawn."
- 8.3 "Compose, then push the smallest rectangle that changed."
- 8.4 "Every pushed pixel is dithered ... 4x4 ordered (Bayer) pattern anchored to screen coordinates."
- 8.5 "Send pre-converted bytes with the driver's block write ... Keep `disp.image()` as the fallback."
- 8.6 "A late frame is skipped, never queued."
- 8.7 "Target 20 fps. If the average draw + push time over 2 s exceeds 35 ms, drop to 15 fps; over 55 ms, to 10 fps. Log the tier." SPEC says nothing about climbing back up.
- 8.8 "A knob event retargets or cancels the current animation at once."
- 8.9 Tearing: push each frame in one transfer, and avoid hard vertical edges in motion.
- 8.10 PWM in 12 steps, falling back to on/off.
- 8.11 Odd panels: 1 px offset and a 129x161 driver size, plus rotation 270 for `upside_down`.
- 8.12 Fonts load once.
- 8.13 Debug logging.

Section 11 (`SPEC.md:687-698`):
- "If any scene can't hold 15 fps, drop it from the band lists."
- Per-year counts, track duration, SBD and FLAC detection, incremental Sonos discovery, button events and the Power button are listed as unsettled app-side facts (builds 5 and 6).

Sections the spec points to:
- S20 (`SPEC.md:523-539`):
  - The idle trigger is 45 s on Playing, never over menus, notices or the Dial.
  - The caption is a black band whose top is 16 px above the first title line and runs to y 124.
  - There is an ambient guard.
- S13 (`SPEC.md:501-515`): the record slows over 2 s, then the backlight fades out, then the OS shutdown runs.
- S14 (`SPEC.md:517-521`): sleep fades over 0.6 s; wake redraws first, then fades in over 0.3 s.
- S03 (`SPEC.md:283-292`): mini record row at cy 114, step=min(19,150//n), first cx 14, ring radius 11.
- S09 (`SPEC.md:424-429`).
- S10 (`SPEC.md:431-449`): rows are 37 px tall at y 16, 53 and 90.
- S16 (`SPEC.md:465-472`).
- A10 is in section 8.10 and S01 (`SPEC.md:273`): the backlight stays off until the first frame is on the panel.

## 2. `timemachine/ui/screens.py`

Every function returns a new 160x128 RGB `PIL.Image` (undithered) unless noted. Nothing is shared between calls, except that records and fonts use caches. The `_` prefix means private. Constants: `SPIN_BOX=(84,0,76,66)` (`:36`), `PANEL_Y=66`, `SPIN` rad/s (`:38`), `SLOTS` (`:39`), `REEL_Y, REEL_H = 17, 36` (`:40`).

| Line | Signature | Returns | Time or frame argument | Serves |
|---|---|---|---|---|
| `:122` | `hold_bar(im, text, frac)` | copy of `im` (160x128 RGB) | `frac` 0..1 | A16 |
| `:152` | `playing_ui(s, state="play", seek=None)` | 160x128 RGBA overlay (text layer) | none | static Playing text |
| `:210` | `playing(s, rot=0.0, state="play", seek=None, ui=1.0, k=0.0)` | new RGB | `rot` radians; `ui` is text opacity; `k` is how far the record has opened | A1, S06, S07 |
| `:238` | `scene_for(s, step=0, name=None)` | **new live scene on every call** (not the design's cached one) | none | A2 (`name="tunnel"`), A13 to A15 |
| `:251` | `scene_frame(sc, t)` | new RGB, undithered | `t` seconds | all scenes |
| `:257` | `ambient(s, t, sc=None, title=0.0)` | new RGB | `t` seconds; `title` is caption opacity | A13 to A15 |
| `:301` | `dial(s, show_days, year_counts, hot=None, settled=True, now_playing=None, footer="auto", top_left=None, hint=False, flash_off=False, roll=None)` | new RGB | `roll=(old_text, p 0..1, direction)` | A12 |
| `:400` | `travel(s, t, year_shown, chip_text=None, sc=None)` | new RGB | `t` seconds since Select | A2, A8 (`chip_text="RANDOM SHOW"`) |
| `:422` | `travel_years(from_year, to_year, frames=20)` | list of ints | | A2, A8 |
| `:435` | `landing(s, i, rot, last_travel)` | new RGB | `i` frame, clamped to 0..15 | A3 |
| `:449` | `opening(s, i, rot, t=0.0, sc=None)` | new RGB | `i` frame, clamped to 0..21 | A13 |
| `:463` | `closing(s, i, rot, last_ambient)` | new RGB | `i` frame, clamped to 0..11 | A14 |
| `:480` | `boot(rot, title=..., status=..., sub=..., tex=None, ring=AMBER, title_color=INK)` | new RGB | `rot` radians | A4, A9, S13 |
| `:504` | `switching(collection, rot)` | new RGB | | S11c |
| `:515` | `collecting(collections, done, rot, count)` | new RGB | `rot` radians | A5 |
| `:584` | `main_menu(rows, sel, acc, title="Menu", current=None)` | new RGB | | A17 |
| `:610` | `list_menu(title, rows, sel, acc, current=None, rot=0.0)` | new RGB | `rot` is the dot step: `1 + int(rot) % 3` | A6 and the Artist and Speaker menus |
| `:651` | `confirm(title, question, note, yes, sel, acc)` | new RGB | | static |
| `:674` | `info(pairs)` | new RGB | | static |
| `:689` | `notice(title, message, hint=None, color=AMBER)` | new RGB | | static |
| `:714` | `tape_list(identifiers, sel, acc, playing_index=None)` | new RGB (via `main_menu`) | | A17 |

`landing`, `closing` and `opening` clamp the frame index (`:441`, `:469`, `:452`).

Which animations have no ready function:
- **A1 and A4**: no spin-box function. `playing()` and `boot()` compose the whole screen, so a cache needs a crop of `SPIN_BOX`.
- **A9**: reuses `boot()` with a decaying `rot` and "SEE YOU / SOON" text (a generic `boot()` call).
- **A6**: `list_menu(..., rot=step)` is the function.
- **A8**: `travel()` plus `travel_years()`, with the random flicker years made by the caller.
- **A11**: nothing, and the design has no code for it either.
- **A15**: nothing. The reference blends two `ambient()` images with `Image.blend`.
- **A12** has no roll-only function. The caller builds a full `dial()` image and crops the reel box.
- **A5**: `collecting(...)` is a whole screen; the 22x22 crop is the caller's job.
- **A10**: not a drawing animation; it is a display concern.

## 3. `viz.py`, `scenes.py`, `records.py`

`viz.py`:
- `to_panel(im, x0=0, y0=0)` (`:253`) takes a PIL image of any mode and returns a PIL RGB image at exact RGB565 levels, dithered with a Bayer pattern anchored at screen (x0, y0). **The argument order is x0, y0.**
- `rgb_to_panel(rgb, y0=0, x0=0)` (`:243`) and `bayer_map(h, w, y0=0, x0=0)` (`:67`) take y0 before x0. The comment at `:240-242` says the order differs on purpose, and so does the rounding.
- `to_panel_bytes(scene, idx, rotation=90)` (`:221`) is the only bytes function.
  - It takes an index image from `scene.frame(t)`, full 160x128 and anchored at (0,0).
  - It returns big-endian RGB565 bytes in portrait order: `np.rot90(px, 1)` for 90 and `3` otherwise.
  - It ignores fog and does no smoothing.
- `to_rgb(scene, idx, y0=0, x0=0)` (`:215`) returns lut888 (8-bit RGB of the same dithered pixels).
- `Palette.lut565` is a (16,256) array of `>u2`, and `Palette.lut888` is the same pixels as 8-bit RGB (`:96-105`).
- `make_scene(name, collection, date, colors, track=0, geom=None)` (`:203`). `show_scenes(collection, date, overrides=None)` (`:193`). `fog(scene, rgb)` (`:266`).
- **There is no function from a partial dithered RGB region to panel bytes.** `to_panel` gives back an 8-bit image. The 565 values can be recovered with `>>3` for red and blue and `>>2` for green. I checked this by arithmetic: floor(255k/31)>>3 = k for every k, and floor(255k/63)>>2 = k for every k. I did not run it.
- The `x0`, `y0` anchor only matters modulo 4. For the boxes below: spin (84,0) is 0,0 mod 4, reels are (3,17), (60,17) and (96,17), the hold bar is (0,0), and A17 rows are (0, y).

Scenes:
- A `Scene` is built by `make_scene` or `scene_for`. Its constructor runs `setup()`, so there is no separate warm-up call.
- `frame(t)` returns a uint8 index image and is stateless for every scene except `Trails`.
- `Trails.frame` (`scenes.py:286-295`) keeps history. On its first call, or when `t` goes backwards, or when `t - last > 5`, it resets to `t-2.5` and runs about 50 `_step` calls inside that one call. That is the 2.5 s warm-up, and the measured 106 ms frame (`scenes.py:288-291`). The renderer has to warm it by calling `frame()` ahead of the first visible frame (ruling 4), and must keep calling it at least every 5 s or re-warm.
- The Tunnel is the only scene with a `fog` attribute.
- `Geom()` builds four 160x128 float32 arrays on every scene made.

`records.py`:
- `art(collection, date=(0,0,0), palette=None, scene=None)` (`:18`) returns a cached 200x200 `Image`. The cache key is (collection, date, scene), and palette is not part of it.
- `clear_art()` at `:36`. `neutral_art()` at `:41`. `record(tex, R, rot, ring, label)` at `:46` returns an RGBA 2R x 2R image (the 19 ms operation). `mini_record(...)` at `:74` returns 16x16 RGBA. `zoomed_record(tex, rot, k, ring)` at `:79` returns 160x128 RGB.
- `art()` also does a `viz.texture` render on first call (13 ms per the brief).

Module-level mutable state that a render thread and another thread could both touch:
- `records._art` (`records.py:15`) is a plain dict with no lock. A concurrent miss by two threads is only duplicate work, but `clear_art()` during a draw is a race. Keep all calls on the renderer thread, or prewarm.
- `theme._fonts` (`theme.py:23-31`) is a plain dict of shared `FreeTypeFont` objects. Whether sharing these between threads is safe I could not verify. Keep all drawing on the renderer thread, as the brief says.
- Constants only: `viz._BMAP` (`:212`), `viz._BAYER_UNIT` (`:250`), `scenes.SCENES`, `scenes.BAND_SCENES`. `band_scenes` returns a new list each time.
- Scene instances (especially `Trails`) and their palettes are not thread-safe. They belong to the renderer.
- `text.py` has only regex and constant globals.
- The design reference caches scenes in `_scenes` (`gizz_ui.py:259-267`). The port deliberately does not (`screens.py:238-248` docstring says "Nothing is kept"). The renderer must hold the scenes itself: two scenes during an A15 melt, and one tunnel scene per travel.

## 4. How the reference code composes the animations

(`plans/ui-engine/design/render_all.py:134-229`. `FPS=20`, `STEP=SPIN/FPS`, `turn=36`.)
- **A1:** `[playing(GD, i*STEP) for i in range(36)]`. The strip is `to_panel(f).crop(SPIN_BOX)` of the full frame (the `strip()` helper, `:149-153`). The artist label is inside `playing()` (`playing_ui` draws it with `backed=True`), so it is part of the cropped box.
- **A4:** `[boot(i*STEP) for i in range(36)]` (GIF only).
- **A5:** `collecting(ALL, 6, i*STEP, 23412)`, 36 frames (GIF only).
- **A2 and A3:** `trip_frames`: `ys = travel_years(2026, year, 20)`, then 34 frames `travel(s, i/FPS, ys[min(i,19)])`, then 16 landing frames with `rot += STEP` before each call (so `rot=(i+1)*STEP`) and `last_travel = fr[33]`. The strips are `trip[:34:2]` (17 frames) and `trip[34:]`. The test version (`test/ui_samples.py:200-207`) passes the same `sc` to every `travel()`.
- **A12:** `rolled()` builds 3 `dial(..., hot=..., settled=False, roll=(old, (i+1)/3, direction))` frames. The strip crops the day reel `(60, REEL_Y, 31, REEL_H)`. `ui_samples._rolled` takes the direction from `new.date[::-1] > prev.date[::-1]`, which is (y,d,m), while `render_all` uses (y,m,d). They agree when a single reel changes.
- **A13:** the reference loop holds `t=0.0` for all 22 frames and the record coasts with `rot += STEP*max(0, 1-i/14)` before frame 14. The strip is `opening(GD, i, 0.0)`. The scene time stays 0 during the opening (so the hand-off to the record is seamless), then `ambient` continues with `t += 1/FPS` (`:190-194`).
- **A14:** `closing(nxt, i, rot, last)` with `rot += STEP` per frame, `last = fr[-1]`. The strip is `closing(GD, i, i*STEP, ambient(GD, 3.0))`.
- **A15 and the caption:**
  - On a track change, `Image.blend(ambient(old, t, sc=home), ambient(nxt, t2, sc=sc2, title=min(1, i/6)), (i+1)/20)` for 20 frames. The new scene's own time `t2` starts at 0 at the melt.
  - The caption holds `title=1.0` for 50 frames, then fades out over 6 frames, `max(0, 1-(i-50)/6)` (`:195-199`).
  - The Dead and Gizz demos run 2.5 s of scene plus a 1 s melt. Both scenes get their own time.
- **A8:** `rng.randint` flicker years for 20 frames with `chip_text="RANDOM SHOW"`, then `travel_years(2012, 2017, 12)`, then 14 frames held with the `SEP 14` chip. The tunnel time is `t=i/FPS` throughout (`:215-220`).
- **A6:** `list_menu("Speaker", SPEAKERS_SEARCH, 1, GD_ACC, current="This box", rot=i)` for i in 0..5 at 2.5 fps.
- **A9:** `v=STEP; for 40: rot += v; v *= 0.92; boot(rot, title=("SEE YOU","SOON"), status="Shutting down", sub="Unplug when it goes dark")`.
- **A16:** `hold_bar(playing(GD, i*STEP), "HOLD: RANDOM SHOW", min(1, i/9))` for 10 frames, so the bar fills over 9 frames (0.45 s, the same as 0.25 s to 0.7 s). The record keeps spinning under the bar.
- **A17:** `main_menu(MAIN_ROWS, i, GD_ACC)` for `i` in `list(range(9)) + [8,8] + list(range(8,-1,-1))`, at 4 fps.

Spin box composition:
- The Playing screen is the record (centre (136,34), r 50) pasted on black, then the full-frame text overlay (`playing_ui`), which includes the backed artist label at (5,1).
- `label(..., backed=True)` blacks a box from y=0 to the text bottom +2 and from x-5 to x+4 past the text (`text.py:93-99`).
- Nothing in the reference or in `screens.py` composes a "spin frame" other than cropping `playing()`.
- `pi_bench.spin_frame` (`:83-88`) does something different: a 76x66 black box with the record pasted at (2,-16), with no label.

Strips that exist under `test/reference/ui/anim/`: A1-record-spin, A2-travel, A3-landing, A12-reel-roll, A13-opening and A14-closing (the six in `STRIP_SHAPES`, `test/test_ui_screens.py:501-506`; the other strip names in the repo are not there).
Strips that do not exist (GIF or MP4 only, in `review/`): A4, A5, A6, A8, A9, A15, A16, A17. A11 and A10 are not in the design code at all.
There are also static references for the screens: `S06g-hold.png` (the hold bar, frac undefined in the name) and `S20a`, `S20b`, `S20c`.

## 5. Rectangles: what can change per animation

- **A1 and A4 (84,0,76,66).**
  - Record: centre (136,34), r 50. Disc extent is x 86 to 185, y -16 to 84. The text panel (`d.rectangle((0,66,W,H))` in the overlay for `playing`, and in `boot` at `screens.py:497`) covers y 66 and below. So changing pixels are x 86 to 159, y 0 to 65, inside the box.
  - The left text (date at x 4, year at baseline 64) is static and left of x 84.
  - The artist label and the boot title black boxes (`boot` draws a black box up to x `b[2]+4`, `screens.py:494-495`) may overlap the spin box, but they are static, so they are part of the cached frame. This confirms the spec's "including the artist label". The `fit` width is up to 150 px, so a label can reach x 155.
  - **Outside the box while Playing:** the progress bar at y 125 to 127 (every second or so), the track title and counter, and the status icon on a pause. These need pushes of their own (0,123..127,160,5 and so on) even while the record spins. Stopped or ended also change the whole panel text.
- **A9 (84,0,76,66).** Same box as A1 and A4, because it uses `boot()`.
- **A5.** The current mini record is 16x16, and the ring drawn by `d.ellipse((cx-11, cy-11, cx+10, cy+10))` makes the 22x22 box: x from cx-11 to cx+10, y 103 to 124, with cx=14+done*step. The pixels that actually change are only the 16x16 record at cx-8..cx+7. With 14 or more bands the step is under 11, so the box overlaps neighbouring records and outlines, which are drawn after it and are static. When `done` changes, the count, band name and counter change as well, so that is a bigger push.
- **A6.** The searching row is not selectable, so it has no highlight. The changing pixels are the dots in the row text at x 7 or 28 up to W-22 (at most x 138), y roughly +3 to +23 of the 27 px row. The row's y is `16 + r*27` with `r` from the scroll position (`top = max(0, min(sel-1, len(rows)-4))`). The caller would have to work out that r (no helper exists). A row-wide box (0, y, 156, 27) is safe.
- **A12.**
  - The pasted tile is (sx, 17, sw, 36): month (3,17,52,36), day (60,17,31,36), year (96,17,61,36). The text is drawn inside the tile and clipped to it, so the roll never leaves the box (`screens.py:286-298`).
  - **A detent also changes pixels outside the reel box:**
    - The day dots at y 91 to 98.
    - The year bars at y 101 to 124 (the dialled year is amber).
    - The amber colour moves to the reel being turned, so the box of the reel that stops being hot also changes.
    - The label row's tape count (`settled` only), and the venue area, which goes blank when `settled=False` (`dial`, `screens.py:317-360`).
  - A pure reel-box push on the first frame of a detent would leave those stale. The brief's test "a reel roll only that reel's box" holds for the roll frames only if the detent's other changes are pushed once with it.
  - A year range text such as "1977–79" that does not fit draws one centred line (baseline y 50, DISPLAY 36 to 40) across x 3 to 157, with no roll. That is a different region.
- **A16 (0,0,160,17).** `hold_bar` draws a black rectangle 0..159 x 0..16, the label at (5,1) fitted to 150 px, and the track and fill at y 14 to 16. All of it is inside the box. **Conflict:** the bar covers x 84 to 159, y 0 to 16 of the spin box. While the record spins under the bar (as the reference does), each spin frame has to be composed with the bar on top, or the bar will be overwritten. When the bar is cancelled, the top 17 rows have to be restored from the base screen.
- **A17.**
  - `main_menu` rows are at y 16 + r*37 with a highlight 36 px tall (x 0..156). The scrollbar is at x 158 to 159, y 16 to 125. `list_menu` rows are 27 px (highlight 26 px) in 4 slots.
  - A detent inside the visible window changes the old and new selected rows, **plus the label row's `n/total` counter** (y 1 to about 13, right-aligned to x 155), which changes every detent.
  - When `top` changes, all rows and the scrollbar change as well.
  - A changed-rows box must be the union of the row boxes, the counter and, if the window moves, the scrollbar (x 158 to 159 only).
- **A13, A14, A15, A2, A3, A8, A11 and ambient.** Full screen. Ambient adds a progress bar at y 125 to 127 that is drawn on a black track and changes with the playing position. The A12 and A16 points above are the only cases of drawing outside the named box that I found.
- **Dither anchoring.** Every region needs `to_panel(region, x0, y0)`, or a full-screen `to_panel` and a crop, which gives the same pixels when x0 and y0 are multiples of 4 (the spin box and the hold bar). The reel boxes (3,17), (60,17) and (96,17) are not multiples of 4, so cropping a full frame converted at (0,0) is what the reference strips do.
- **Mapping to portrait.** I derived this and did not read the driver. `to_panel_bytes` uses `np.rot90`, so a landscape rectangle (x,y,w,h) maps for rotation 90 (k=1) to portrait columns y..y+h-1 and rows 160-x-w..159-x. For rotation 270 (k=3) it is rows x..x+w-1 and columns 128-y-h..127-y. `_block` takes inclusive end coordinates (`pi_bench.py:30`). Another discoverer covers the driver's own x/y handling.

## Open questions and risks

1. **Byte-equality test vs `scene_frame`.** The brief wants "`push` of a full frame equals `viz.to_panel_bytes` for a scene frame". `screens.scene_frame` goes through `smooth_rgb` (float), `fog` and `astype(uint8)`, and then `to_panel` (float math). `to_panel_bytes` goes through `lut565` with a different rounding (`viz.py:240-242`). The two will probably differ on some pixels (not run). Only a push built from the same palette path would match exactly. The test needs to say which path it compares against.
2. **Measured cost vs real composition.** 19.1 ms is for the bare record. `playing()` also builds a full 160x128 RGBA overlay and text each call, and `to_panel` is a float loop over the box. The cost of a real cached-frame build (record + overlay crop + to_panel) is not measured. The 36-frame cache build during the first turn may exceed 50 ms per frame on the Pi if it calls `playing()`. A cheaper build would compute `playing_ui` once and paste its crop. The brief's 0.8 to 2.3 ms scene numbers do not cover `scene_frame`+`to_panel`+`ambient`.
3. **Trails warm-up** (item 3). The 2.5 s warm-up is about 50 `_step` calls inside one `frame()`. A scene left uncalled for more than 5 s re-warms. The renderer must pre-call it off the visible path.
4. **Opening scene time.** The reference holds `t=0.0` during A13, so the record art lines up with the scene's first frame. Passing live time instead makes frames 14 to 21 blend with a scene already at about 0.7 s.
5. **A11 weights and A9 per-frame decay** need a decision (above).
6. **Hold bar over a spinning record** and **A12 side-effects** need a rule for what the renderer pushes (item 5).
7. **Cache format.** The 36-frame cache can hold dithered RGB images or portrait-order bytes. Bytes depend on the rotation, which is fixed for the process. The spec says 36 x 10 KB (76x66x2 = 10,032 bytes).
8. **Thread safety of shared `FreeTypeFont` objects** in `theme._fonts` is unverified. The brief's rule that only the renderer draws avoids it.
9. **The `to_panel` x0, y0 vs `rgb_to_panel` y0, x0 argument order** is an easy mistake to make.
10. **Tier recovery.** SPEC 8.7 only describes dropping tiers. The brief is silent on climbing back to 20 fps.
11. **Not covered:** the panel driver, the updater and the tests, which other discoverers are reading.
