## Brief claims checked

Read-only. Nothing was run. Line numbers are at the tree as read (main, 23cd9d8). The short names below mean these files:
- render.py, anim.py, display.py, app.py, viz.py, screens.py = /Users/drayensor/dev/gizzstream/timemachine/ui/<name>
- ui_demo.py = /Users/drayensor/dev/gizzstream/tools/ui_demo.py
- core.py, panel.py, SPEC = /Users/drayensor/dev/gizzstream/plans/paper-engine/design/{papermoon/core.py, tools/panel.py, SPEC-OVERHAUL.md}
- tests = /Users/drayensor/dev/gizzstream/test/

| Claim | Result | Where / what is there |
|---|---|---|
| One thread, `ui-renderer`, draws and pushes | holds | render.py:281, 360-370 |
| Constructor `(display, clock, fps_cap=20, on_slow_scene, on_error, on_shown)`; `fps_cap` held to 1..20 | holds | render.py:227-230. `clock` defaults to `time.monotonic` |
| `TIERS = (20, 15, 10)`, `SLOW_DOWN`, `SPEED_UP` | holds | render.py:38-40 |
| Tier judged by draw plus push (`_measure`) | holds | render.py:731 -> 746 `_count_for_tier` -> 99-121 `_Tiers.add`, cost = ended - started. "push" includes dither, pack and turn |
| `_push` sends panel bytes, ready boxes, changed rows or a whole picture | holds, list incomplete | render.py:777-822. There is a fifth path: boxes without `ready`, cropped from the image (817-822) |
| `_push_rows` reads `display.shown` | holds | render.py:917, only when `_drawn` is true (915-916) |
| A failed push sends the whole picture again after 1 s (`_resend_due`) | holds | render.py:30, 690-698, 938-952. "Whole picture" is `_sent`/`_picture()` (831), a saved strip-failure image (899), or the trouble list (967) |
| `step()` drives the light through `display.tick()` | holds | render.py:381 |
| Tests call `step()` with a fake clock | holds | tests/test_ui_render.py:765-784 |
| Display has no lock; "only its thread may call a Display" | holds | display.py:7 |
| `push(data, x, y, w, h)` takes big-endian RGB565 in landscape rows | holds | display.py:193-197. It also takes a uint16-like array of w*h (104-115) |
| A fade up waits for the first picture | holds | display.py:289-291, 236-238. Only the very first picture of the Display; later waits are the renderer's `_light_after` |
| `Frame(image, push, ready, panel)`; `image` may be a function | holds | anim.py:86-104 |
| Every run today has `rate = 20.0` | **differs** | `_MenuRun.rate = 2.5` (anim.py:878). All other runs are 20.0 |

### Rulings against the code as it is
- **R1:** no renderer conflict.
- **R2:** not renderer. There is no `look` anywhere yet; the Renderer has no parameter for it (app.py:1368-1371).
- **R3:** no conflict. The one-thread path is render.py as it is.
- **R4, "every picture goes out whole":** today most sends are partial, and a ROWS frame with no change sends nothing and still counts as success (render.py:912-925).
- **R4, "a wait has an end":** the model `Sender` is wrong on timeout. `send` ignores the result of `wait_for(..., 1.0)` and overwrites `box` (panel.py:27-28). `_run` then sets `box = None` after the old push (panel.py:43), so **the newer picture is lost**. The model also has no error handling (the thread dies), and calls `tick` only after a push (panel.py:39), so no fade advances while idle.
- **R4, `on_shown`:** today it fires only from `_draw` (render.py:686-688), never from a resend or a blend. A still (length 1) whose push failed never gets `on_shown`, even after the resend works. "As today" means keeping that, or saying it changes.
- **R4, `stop()`:** today it makes no Display call and does not drain anything (render.py:285-300).
- **R5, "sent as it is, no second dither":** today every non-ready, non-panel path dithers through `push_image` (display.py:208-213), and `Frame` has no field for an array. `from565` then dither again is **not** the identity: for level L=1, 8 - 0.5*8.23 rounds to 0, so Bayer-0 pixels drop a level (viz.py:388-402, core.py:172-182, by arithmetic, not run). This affects the hold bar and crossfade over a 565 frame, including pixels outside the bar if the whole picture is converted again.
- **R6:** tension only with the design docs (SPEC OV-47, BUILD-ORDER) that say `fps_cap` goes to 30; the brief wins. Code: `min(20, ...)` at render.py:230.
- **R7:** `_Tiers.add` is hard-coded for three tiers: `wanted = 2 if ... elif 1 ... else self.index` (render.py:114). Longer constants are not enough.
- **R14:** `ui_demo.finish` calls `fade_out` even when `stop()` returned False (ui_demo.py:246-248), so two threads could then use the Display.

## 1. Lifecycle and state

**Constructor** (render.py:227-272): stores refs, builds `_Tiers`, sets `_published = {"tier": fps, "animations": {}}`. No Display call, no thread.

| Method | Lines | Behaviour | Callers |
|---|---|---|---|
| `start()` | 276-283 | Under `_lock`: no-op if started or stopped; creates and starts the daemon `ui-renderer`, then sets `_thread` | app.py:1380, ui_demo.py:303 |
| `stop(timeout=2.0)` | 285-300 | Sets `_stopped` under lock, then `_halt`, `_wake`. No thread: True. Called on the renderer thread: False. Else join; True if dead. Never restartable | app.py:1386 (result ignored), ui_demo.py:246 |
| `post(request, knob=False)` | 302-313 | `posted = clock()` outside lock; `_slot = (request, knob, posted)`; sets `_wake` | ui-app (states.py:251, 258; app.py:74-82 `_Poster`) |
| `hold(text)` | 315-322 | `_hold = ("hold", text, clock())` | states.py:595 |
| `release()` | 324-330 | `_hold = ("release",)` | states.py:261 |
| `sleep()` | 332-338 | `_light = "sleep"` | states.py:1254 |
| `wake(request=None)` | 340-349 | `_light = "wake"`; request goes into `_slot` with knob False | states.py:1264, 2074 |
| `stats()` | 351-356 | Takes the `_published` ref under lock, copies outside it | app.py:494, ui_demo.py:262 |

**Lock** (`_lock`, 235): guards `_slot`, `_light`, `_hold`, `_stopped` (writes), `_thread`, `_published`. Nothing is drawn, pushed or called back under it. `_stopped` is read without it at 361, 368.

**Wait and wake:** `_wake` (Event) is cleared in `_take` **before** reading the slots (384), so a later post sets it again. `_loop` (360-370): `delay = step()`; if stopped, break; `_wake.wait(delay)` (None waits for ever). An exception in `step` is logged, then `_halt.wait(1.0)`.

**`step()`** (372-381), in this order:
1. `_take`.
2. `_apply(picture, light)`: sleep first; a new request ends the bar; wake or post.
3. `_apply_hold`.
4. `_advance()`: dark check, fade blends, hand-overs, draw the due frame.
5. It returns `_soonest(advance, _bar_due(), _resend_due(), display.tick(), _dark_delay())`, evaluated left to right. So `_bar_due` and `_resend_due` can push before `tick`.

One `step` can push more than once (release strip, frame or blend, bar, resend).

**Clock:** injected, default `time.monotonic`. Called on caller threads (308, 317, 342) and on the renderer thread. `Display` has its own `clock` for fades (display.py:129, 307, 315).

**Attributes** ("R" = renderer thread, or whoever calls `step()`):

| Attribute (line) | Meaning | Written / read |
|---|---|---|
| `_display`, `_clock`, `_on_slow_scene`, `_on_shown`, `_on_error`, `_fps_cap` (228-233) | config | ctor / R (`_clock` also callers) |
| `_lock`, `_wake`, `_halt` (235-237) | sync | any |
| `_slot`, `_light`, `_hold` (238-240) | one-place inboxes, newest wins | callers write, R takes; all locked |
| `_stopped`, `_thread` (241-242) | lifecycle | callers / R |
| `_published` (244) | stats snapshot, replaced whole | R writes (760-762), any reads |
| `_tiers` (243), `_guard` (269) | tier and slow-scene state | R |
| `_shared` (246) | run cache and context | R |
| `_request`, `_run`, `_t0`, `_last`, `_due_at` (247-251) | current animation and timing | R |
| `_image` (252) | last frame's picture or maker, no bar | R |
| `_sent` (253) | what the last push meant the panel to show; None means `_image` | R |
| `_bar`, `_bar_fill`, `_bar_at` (254-256) | hold bar | R |
| `_drawn` (257) | a whole picture has reached the panel | R |
| `_resend_at`, `_resend_push` (258-259) | owed resend | R |
| `_light_after` (260, init `FADE_IN` 0.4) | fade-up owed to a picture | R |
| `_asleep`, `_dark_at`, `_held` (261-263) | sleep | R |
| `_pending`, `_follow` (264-265) | deferred requests | R |
| `_fade`, `_first` (266-267) | crossfade, its pre-made frame 0 | R |
| `_told` (268) | `on_shown` done for this request | R |
| `_current`, `_values` (270-271) | numbers | R |
| `_from_bytes` (272) | last whole push used made-ahead bytes | R |

## 2. Display calls from render.py

There is no `off`, `sleep` or `shown()` method. render.py uses:

| Call | Lines |
|---|---|
| `push` | 798 (ready boxes), 916 and 923 (rows), 966 (grey, as partial) |
| `push_rotated` | 791 |
| `push_image` | 816, 820, 831, 894, 896, 899 (partial), 962 (partial) |
| `shown` (read) | 917 |
| `fade` | 487, 501, 936 |
| `tick` | 381 |

`close` is not called by the renderer. app.py never calls it; ui_demo.py:314 does.

**Inside Display:** `_send` (215-239) pads a non-full first picture to the whole panel (219-223), clears the psychedelic edge once, tries `_block`, falls back permanently to `panel.image()` on failure (232, 265-267), updates `shown` only on success, and on the first success starts a waiting fade. It returns False and does not raise for panel errors. It raises `ValueError` for bad size or region (110, 114, 60).

**Order by case**
- **First picture after start:** `_begin` (no calls) -> `_draw` -> `_push` with mode ROWS (785) -> `push` whole (916; `shown` not read) -> `_after_push` -> `_pushed` -> `fade(1.0, 0.4)` (936) -> `_measure` -> `on_shown` -> `tick` (381). Panel bytes are never used on a first frame.
- **Wake:** `_wake_up` (491-504) sets `_light_after = 0.3` and calls `_begin`, no Display call -> the frame is pushed as ROWS against `shown` -> `fade(1.0, 0.3)` -> `tick`. If nothing changed, nothing is sent and the light still comes. With no request at all, `fade(1.0, 0.3)` is immediate (501). Wake while awake is only a `_begin`, no light change.
- **Sleep:** `fade(0.0, 0.6)` at once (487), before any draw in that round; `_light_after = None`, bar dropped, tiers and guard reset. Frames keep being pushed and `tick` runs until `_dark_at`; then `_go_dark` (509-512) drops run, resend, fade and pending with no Display call. The picture stays on the panel. Posts while asleep are held (403-404). No `on_shown` and no stats while asleep (686, 732).
- **ShutDown:** first frame ROWS, then ready `SPIN_BOX` boxes, 40 frames; then `_advance` 593-596 -> `_fall_asleep` -> `fade(0.0, 0.6)` -> dark. `_last` advances even when a push failed, so it goes dark regardless. A ShutDown that cannot be drawn also sleeps (718-719). The app's poweroff timer is 2.6 s (ARCHITECTURE.md:236).
- **Failed push:** `_after_push` (690-698) sets `_resend_push = _resend_whole`, `_resend_at = now + 1`. Boxes that succeed later do not clear it (only `whole`, 694). Later `_resend_due` -> `push_image` -> `_pushed(ok)` (lights up if owed) -> retry in 1 s. A strip failure does the same (897-900). `_begin` re-points a pending resend (532-533); `release` does too (843-845).
- **Screen trouble:** `_fail` with nothing following and `not _drawn` (714-715) -> `_show_trouble` (954-970): `push_image(notice)`, else `push(grey)`, run synchronously inside the failing draw or start -> `_pushed` -> fade; retried every 1 s. With `_drawn` true, `_fail` calls `_light_up()` with **no push** (716-717).
- **`stop()`:** no Display call. A fade in progress freezes. After True, `ui_demo` calls `fade`/`tick` from main (ui_demo.py:232-248).

**Where the light depends on a picture being on the panel:** `_pushed` -> `_light_up` (927-936, after a successful whole push only); `_wake_up` setting `_light_after` (503); `_fail` 717 (old picture is good enough); `Display.fade`'s `_waiting` (289-291).

## 3. Push paths and formats

**`_push(frame, first)`** (777-810): sets `_image = frame.image`, `_from_bytes = False`; `mode = ROWS if first or not _drawn else frame.push`.

| # | Condition | Action | Returns (ok, whole) |
|---|---|---|---|
| 1 | `panel` set, no bar, mode WHOLE (786-791) | `push_rotated`; `_sent = None`; `_from_bytes = True`; `image` not evaluated | (r, True) |
| 2 | `ready` set, no bar, mode a box tuple (792-799) | `push(data, *box)` each; `_sent = None`; `image` not evaluated | (r, False) |
| 3 | ROWS (813-814) | `_push_rows(picture)` | (r, True) |
| 4 | WHOLE (815-816) | `push_image` | (r, True) |
| 5 | boxes (817-822) | crop + `push_image` each; `BAR_BOX` first if the bar fill changed | (r, False) |

With the bar up, paths 3-5 use `screens.hold_bar(picture, ...)`, a copy (screens.py:148-156), and `_sent` is the barred picture.

**`display.shown`:** `(128,160)` `>u2`, landscape (display.py:131). Replaced by a new array on each success (226-235). It is the last content that got through, not the last intended. Only render.py:917 reads it.

**`_push_rows`** (912-925): `packed = pack565(viz.to_panel(image))`; diff with `shown`; row runs closer than 4 rows merged (`_runs` 49-57), each cut to its changed columns.

**Formats**
- Landscape: `>u2`, (h, w), rows.
- Panel order (`push_rotated`, `Frame.panel`): for the whole screen 160 rows x 128, `np.rot90(landscape, turn)`, turn = 1 for rotation 90, 3 for 270 (display.py:45-50, 80-90). Back: `np.rot90(np.frombuffer(b, ">u2").reshape(160,128), -turn)` (203-205).
- `Frame.ready`: one `bytes` per box, landscape `>u2`.
- Image to 565: `viz.to_panel(img, x0, y0)` (4x4 Bayer anchored at screen coordinates, float64), then `pack565` (`>>3, >>2, >>3`).
- 565 to RGB: `_unpack565` (display.py:93-101), the same formula as `core.from565` (core.py:185-189).
- `core.to565` gives **native** uint16 (128,160), whole screen only (`_OFF` is that size). Passed to `push` as an array it converts correctly (display.py:112-115). Passed as `.tobytes()` it would be byte-swapped, because bytes are read as `>u2` (108-111).
- `core.to565` is not bit-equal to `to_panel` + `pack565` (float32; SPEC:455-456 says 12 of 20,480 differ on noise). Today's Pillow requests must keep the `to_panel` route to give the same panel picture.

**Read back from the last picture** (all from `_image`/`_sent`, never from the panel):
- `_picture()` (824-828) resolves and caches a lazy `_image`.
- Landing and Closing: `shared[PICTURE] = self._picture` (541), called in `start()` (anim.py:517-519, 747-749). No bar; may be a frame whose push failed.
- Crossfade: `old = self._picture()` (413); `_start_fade` converts old and new to RGB (570); blends are `Image.blend` sent as `Frame(blend)` (650-651).
- Hold bar: `_barred(_picture())` (855-859, 874); release pushes the top 17 rows of `_picture()` (848).
- Resend: `_sent` if set, else `_picture()` (831).

**Trap for R5:** `_start_fade` rebuilds the frame as `anim.Frame(image, frame.push, frame.ready)` (569). It already drops `panel` and would drop any new RGB565 field; it also calls `image.convert` (570).

## 4. Frame kinds

| Run (anim.py) | Requests | `image` | `push` | ready / panel | rate / length | Renderer state used |
|---|---|---|---|---|---|---|
| `_StaticRun` 117 | Static | Pillow | WHOLE | - | 20 / 1 | none |
| `_TurningRun` 193 | Spin, Boot | function | `(SPIN_BOX,)` | ready | 20 / None, or 1 (spin not playing) | `ANGLE`, `BASE`, `SHOWN`; Spin also `RUN_ON`, `POSTED`, `LAST` (288-294) |
| `_SlowingRun` 753 | ShutDown | function | `(SPIN_BOX,)` | ready | 20 / 40 | as above |
| `_PicturesRun` 342 | Dial | Pillow | WHOLE at i=0, then hot reel box (`()` when not rolling) | - | 20 / 1 or 3 | `LAST`, `POSTED`, `DIAL_AT` |
| `_TunnelRun` 414 | Travel, RandomTrip | Pillow | WHOLE | - | 20 / None (Travel), len(years) (trip) | `TUNNEL`, `LAST`; `watch` on Travel |
| `_LandingRun` 477 | Landing | Pillow, or function when `panel` | WHOLE | panel if pre-built | 20 / 16 | **`PICTURE`**; writes `ANGLE`, `RUN_ON` (`finish`) |
| `_OpeningRun` 586 | Opening | same as Landing | WHOLE | panel | 20 / 22 | `ANGLE`, `HOME` |
| `_AmbientRun` 645 | Ambient | Pillow | WHOLE | - | 20 / None | `HOME`, `OLD`, `SHOWN`; `watch` |
| `_ClosingRun` 712 | Closing | as Landing | WHOLE | panel | 20 / 12 | **`PICTURE`**; `ANGLE`, `RUN_ON` |
| `_CollectingRun` 818 | Collecting | Pillow | ROWS (no bands), WHOLE, or one 22x22 box | - | 20 / None or 1 | `COLLECTING`, `SHOWN` |
| `_MenuRun` 877 | ListMenu | Pillow | ROWS | - | **2.5** / None or 1 | none |

- **Renderer-made pictures:** blends (651), hold bar, resend, trouble notice and grey.
- **Display state:** no run reads it. anim.py imports only `pack565` from display (anim.py:43). The only other display read by drawing code is the immutable `display.rotation`, given to `Builder` (app.py:1372, ui_demo.py:291).
- **Lazy `image` functions** close over scenes, `_Live`, `Turning` caches (`_last`, `kept`) and thread-local fonts. They are not safe to evaluate off the renderer thread.
- **Renderer reading the run:** `_defer`, `_align_wait`, `_hand_over` use `run.length`, `rate`, `angle_at`, and `shared[ANGLE]` (419-466).

## 5. Timing

- **Cap:** `_fps() = min(_fps_cap, TIERS[_tiers.index])` (661-662). Used for the frame grid (666), blend grid (657, with `FADE_RATE` 20), bar pacing (805, 882) and stats.
- **Frame number:** `n = floor((now - _t0) * run.rate + 1e-9)` (584). Drawn when `n > _last` and `now >= _due_at` (610). An ended run always draws its last frame (605-607).
- **Grid:** `_due_at` = next point of `min(run.rate, _fps())` after the push **ended** (683, 664-667). Late frames are skipped, never queued. `_due` (618-632) also caps at run end and pending hand-over.
- **Tiers** (80-126): thresholds `SLOW_DOWN = (None, .035, .055)`, `SPEED_UP = (None, .030, .050)`, `WINDOW` 2 s, `UP_AFTER` 5 s, `PAUSE` 0.5 s. Down when the 2 s average is **over** the limit (may jump 20->10); up one step when the 5 s average is at or under. A tier is remembered per request name (86-93). `moves_tier False` (Landing, Opening, Closing, ShutDown) is neither counted nor entered. A still (length 1, no `after`) resets the window (749-752). After a move, `_due_at` is recomputed (756).
- **`_measure`** (731-744) runs only for `_draw` frames with `ok` and not asleep: not blends, bar pushes or resends. `started` to `drawn` = `run.frame(n)`; `drawn` to `ended` = `_push`, including lazy image making, hold bar and dithering. A lazy frame's picture cost therefore counts as push.
- **Slow-scene guard** (129-159): only when `_fps_cap >= 12` (740); counts successful pushed frames of `run.watch` (Travel, Ambient) over 5 s; under 12 fps fires once per scene. Reset on sleep, wake, or a run with no `watch`.
- **Stats** (174-223, 758-762): per name `frames, fps, draw_avg_ms, draw_worst_ms, push_avg_ms, push_worst_ms, wait_avg_ms, wait_worst_ms, skipped, built, tier`; top-level `tier`. `wait` = start of this frame minus `started + draw + push` of the last, which assumes draw and push are serial. `skipped` = gaps in frame numbers, so tier-induced skips count. `built` = `_from_bytes`. `_end_animation` only logs at debug.

**Callbacks** (all via `_call`, which logs exceptions, 721-727; all on the renderer thread today):

| Callback | Fires | Consumers |
|---|---|---|
| `on_shown(request)` | 688: once per request, first own frame with `ok`, not asleep | app.py:1371 -> 476-479 (queues `Boot` only) -> states.py:268-271 (identity `request is self._restart[0]`, gates the reboot). ui_demo passes none |
| `on_error(name, error)` | 704, from `_fail` | app.py:1349-1350 (logs). ui_demo.py:295 (list append) |
| `on_slow_scene(name, fps)` | 743 | app.py:1369 -> 472-474 (queues) -> states.py:263-266. ui_demo.py:294 |

Other callers: `stats()` in app.py:485-497 (`_check_health` counts `Dial` and `Spin` frames, so a paper box depends on frames being counted after the push). Tools: only ui_demo.py (no `on_shown`, default `fps_cap`; `header_line` reads `display.rotation, psychedelic_row, bgr, path, brightness, light_kind` at 210-216; no `--look` flag today, args at 81-97). Tests build `Renderer` in test_ui_render.py:770, 946, 1002, 1812, 1874; test_ui_polish.py:158; test_art_packs.py:801; test_viz_scenes.py:3601; test_artists_fixes.py:111. Many tests read private `g.r._*` fields (`_shared`, `_resend_at`, `_drawn`, `_asleep`, `_image`, `_bar`).

## Risks and surprises for two threads

1. **Success is now known late.** `_drawn`, `_resend_at`, `_light_after`, `_sent`, `_bar_fill`, `_told`, stats, tiers and the guard are all set from the push's return value, synchronously. Either results come back to the renderer thread (which must wake for them) or `ui-push` owns that state under a lock.
2. **`_drawn` lags while the first picture is in flight.** `_fail` could then draw `Screen trouble` over a good in-flight picture (714-715), `_fades` would refuse (475), and `_push_strip` would go whole.
3. **Light ordering.** The "light after this picture" mark must travel with that picture. A `sleep()` arriving before it lands must cancel it (today 485), or the light comes back after the fade out. `_fail`'s bare `_light_up()` (717) must not overtake a queued picture.
4. **`fade` and `tick` are Display calls.** 381, 487, 501, 936 must all move to `ui-push`, which needs its own timed wait (`tick`'s delay) while idle, or fades stall. `step()`'s return currently includes it.
5. **The one place and latest-wins.** A newer picture replacing a queued one must still keep that picture's light mark, `on_shown` request and resend duty. `on_shown`'s request must travel with the picture, not be read from `_request` at completion. A stale success must not clear a newer failure.
6. **Blocking.** If the renderer waits for the slot, `post`/`sleep` only set an event and are seen after the wait. A step with several pushes waits several times. Never wait while holding `_lock`.
7. **Stop and deadlock.** `stop()` called from a callback on `ui-push` (on_shown) would join the renderer while the renderer may be waiting for `ui-push`; today only `_thread is current_thread()` is checked (297). The order is: renderer ends, slot drains, `ui-push` ends, all within one timeout. `_halt` and `_wake` must also release a slot wait.
8. **Shared objects.** Lazy images must be resolved on the renderer thread; hand over finished arrays or bytes. `Display.shown` must not be read from the renderer thread after `start()` (917). `display.path`/`_whole_pictures` change on the pushing thread. `viz._bayer_steps` arrays are read-only and shared safely (viz.py:383-385).
9. **Composing boxes into a whole.** Either dither `frame.image()` (relies on box == crop of the whole, which the anchoring gives) or paste `ready` bytes onto a renderer-held 565 base (matches today's panel content exactly). `panel` bytes can be sent with `push_rotated` or rotated back; both are whole.
10. **Resend.** `_resend_push` closures call the Display directly (831, 899, 962, 966) and must become data. The trouble fallback (notice, then grey) needs the push result.
11. **Time accounting.** Today's "push" includes `to_panel` + pack. The 11 ms in the brief is the raw send. Where conversion runs changes which side of `max(draw, push)` it lands on. `_Numbers.wait` and `ended` assume serial work. Time spent waiting for the slot must not count as draw.
12. **Exceptions.** Today a push-side exception (dithering, `ValueError`) is caught around `_draw` and drops the request (678). On `ui-push` it must be caught, logged, and either reported back or treated as a failed push.
13. **Today's look and the existing tests.** `step()` is used without `start()`, so the paper path needs a defined behaviour then. A test replaces `render.threading` with only `Thread, Lock, Event, current_thread` (test_ui_render.py:1860-1863) and swaps `r._lock` (1859), so a `Condition` built on the today path would break it. Fake panels advance the fake clock during a push (conftest.py:43-47), which a second thread would do concurrently.
14. **Sleep end.** `_dark_at` is timed on the renderer from when the sleep was taken; if `ui-push` starts the fade later, drawing can stop just before the fade ends. The fade itself must still finish there.
15. **Docs that go stale:** ARCHITECTURE.md:63, 88, 220, 222; display.py:7; render.py:1-10.

## Open unknowns
- Whether `_block` through the Adafruit SPI driver releases the GIL enough for draw and send to overlap. Only the design documents claim it (panel.py:14-15, SPEC:423); not verified externally or on hardware.
- Real draw cost of today's frames plus conversion on the Pi; nothing was measured.
- What should happen when the bounded wait expires with a push still in hand (drop the new picture, replace a queued one, or keep it owed). Neither the brief nor the model settles it.
- Whether `on_shown` after a successful resend should stay absent in the paper look (see R4 above).
- Whether the hold bar and blends over an RGB565 frame must be composed in 565 to avoid the second-dither level drop (see R5 above).
