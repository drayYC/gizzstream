# paper-stage discovery: the renderer and the runs

All paths are under `/Users/drayensor/dev/gizzstream/`. In this file `render.py`, `anim.py`, `push.py`, `display.py`, `app.py`, `states.py` and `screens.py` are in `timemachine/ui/`. Read from source; nothing was run.

## Brief claims checked

| Claim | Found | Where |
|---|---|---|
| `push.PaperRenderer`, 30 a second, thread `ui-push` | holds | `push.py:114`, `:355-366` |
| `Frame.packed` is one (128,160) RGB565 picture that the renderer copies | holds | `anim.py:99-108`, `render.py:75-83` |
| `core.to565`, `tools/ui_look.py`, `ui_demo.py --look paper` | holds | `papermoon/core.py:178`, `tools/ui_demo.py:91` |
| Answer 3 of the paper-engine REPORT shows the run pattern | holds | `plans/paper-engine/REPORT.md:34-41` |
| Every post begins a new run (`_begin`) | **differs in part**: a deferred post waits (`render.py:453`), a post while asleep is kept (`:446-447`), several posts in one round leave only the last (`:355`), `_Poster` drops one Ambient (`app.py:78-80`) | |
| Today's runs carry state in `_shared` | holds | `render.py:288`, `anim.py:223-228`, `:586` |
| `waits_for` holds a request back (`_defer`, `render.py:462`); Landing uses it | holds | `render.py:462-488`, `anim.py:517-518` |
| Hold bar drawn by the renderer: `screens.hold_bar`, top 17 rows, `BAR_BOX` | holds | `render.py:41`, `:937`; `screens.py:148-156` |
| `trip.hold` paints 24 rows, shadow included, and needs the stage | holds | `papermoon/trip.py:192-209` |
| Names found at `render.py:498`, `anim.py:253`, `:297`, `:518`, `:700` | holds, **but the list is not complete**: there are also `isinstance` and type checks (item 2) | |
| `Controller.on_slow_scene` acts on `Ambient` | holds | `states.py:263-266` |
| `HEALTH_SCENES = ("Dial", "Spin")`, counted from frames | holds (the updater's rollback was not checked) | `app.py:49`, `:485-497` |
| `test_r20...` pins `papermoon/` (same files, same line count, one listed line) | holds | `test/test_paper_engine.py:182-210` |
| `test_r2_...` holds today's renderer equal to a frozen copy | holds, as **behaviour** (same blocks and light over the demo tour), not equal source | `test/test_paper_engine.py:162-172` |
| `app._Poster` sits between controller and renderer; "every post of the controller passes it" | holds for `post()`; **`wake(request)` bypasses it** | `app.py:66-85`; `states.py:1264`, `:2074` |
| Each request makes a run on the render thread | holds | `render.py:587-588` |
| `App.on_shown`'s docstring says the renderer's thread; in paper it is `ui-push` | holds | `app.py:476-477`, `push.py:263` |

## 1. Life of a post

**Post to run**
- `post(request, knob)` puts `(request, knob, time)` in one slot and sets the wake event (`render.py:345-356`). The newest wins.
- `step()` runs `_take`, `_apply`, `_apply_hold`, `_advance` (`render.py:415-424`).
- `_apply` (`:436-449`): a new request clears the hold bar (`:442`). Asleep, it goes to `_held`.
- `_post` (`:451-460`): `if self._run is not None and self._defer(request, now): return`. Otherwise it takes `fade_from` and calls `_begin`.

**`_begin`** (`render.py:560-602`)
- `shown` is the old request only if its run is still going; `last` is the old request in any case.
- It sets `_request`, `_t0`, `_last = -1`, enters the tier by name, sets `_run = None`, clears `_pending`, `_fade`, `_first`, and ends the numbers if the name changed.
- It pops `TUNNEL`, `HOME`, `OLD` from `_shared` unless the request names them in `keeps` (`:581-584`). **No other key is ever cleared by `_begin`.**
- `shared[SHOWN, LAST, POSTED, PICTURE]` exist only during `start()` (`:585-602`). `POSTED` is None for a hand-over.
- `self._run = request.start(self._shared)`. If `run.continues`, the old `_t0` is kept, so frame numbers go on. Otherwise, for a posted request, the clock starts after `start()` returns (`:592-599`), and a crossfade may be set up.

**`_shared` today**: `ANGLE`, `BASE`, `RUN_ON` (popped by the next Spin, `anim.py:294`), `"spin"` and `"boot"` box caches (one key each), `DIAL_AT`, `COLLECTING`, and the three scene keys (`anim.py:55-68`).

**Deferral** (`_defer`, `render.py:462-488`), only while a run is live:
- `request.replaces_follow_up(base)`: base is the pending request or the current one. With one pending, this request becomes its follower. Else it is stored in `_follow` only if `run.length is not None and current.after is not None`. Otherwise it falls through and takes over now.
- `request.waits_for(current)` returns a frame number of the current run, else `_align_wait` (needs `request.align`, current name `"Spin"` and `run.angle_at`, `:498`). It waits only while `_frame_now < frame`. Today: Landing waits for frame 24 of Travel (1.2 s).
- Released when `n >= frame` (`:629-634`, started at the planned time with `posted=None`). Replaced by any later post that takes over (`:578`). Moved to `_held` on sleep (`:525-528`). Used as the follow-up if the running one fails (`:755-756`).

**The previous run** is dropped by assignment. It gets no notice when interrupted. `finish()` is called only at a planned end that hands over to `after` (`:644-646`). The last picture stays in `_image`/`_packed` until a new frame is pushed (`:842`); `shared[PICTURE]()` gives it as an RGB image.

**What a request offers** (`anim.py:1-36`): `name`, `after`, `start(shared)`. Optional: `replaces_follow_up`, `waits_for`, `keeps`, `crossfades`, `moves_tier`, `align`, `dark_after`.

**What a run offers**: `rate`, `length` (None means endless), `frame(n)` returning `anim.Frame`. Optional: `continues`, `finish()`, `watch`, `angle_at(i)`.
- `n = int((now - t0) * run.rate)` (`render.py:628`). Late frames are skipped, not queued. A run with a length always shows its last frame (`:649-651`).
- `length` and `request.after` are re-read every round (`:635-636`), so a run may set its length late.

**`anim.Frame`** (`anim.py:86-108`)
- `image`: undithered 160x128 picture, or a function that makes it.
- `push`: `WHOLE` (None), `ROWS`, or a tuple of boxes. A request's first frame is pushed as `ROWS`.
- `ready`: packed bytes, one per box. `panel`: pre-built whole frame in panel order.
- `packed`: (128,160) unsigned 16-bit RGB565, landscape, any byte order. If set, `image`, `push`, `ready` and `panel` are ignored. `_kept` checks shape and dtype and copies it (`render.py:79-83`). A wrong one is a drawing error.

## 2. Where a request or run is found by name, class or scene

| Where | Test | What depends on it |
|---|---|---|
| `render.py:100` `_name` | `getattr(request, "name", type(...).__name__)` | tier memory, `stats()` keys, numbers, `on_error`, `on_slow_scene` |
| `render.py:518` `_fades` | `type(request) is not type(self._request)` | crossfade |
| `render.py:498` | current name `"Spin"` + `angle_at` | Opening's wait for the record angle |
| `render.py:508` | `align` + `angle_at` | writes `ANGLE` at hand-over |
| `render.py:574`, `:804` | `moves_tier` | tier entry and counting |
| `render.py:581` | `keeps` | scene lifetime |
| `render.py:637`, `:667`, `:766` | `dark_after` | shutdown goes dark |
| `render.py:799` | `run.watch` (object identity) | slow-scene guard |
| `anim.py:247` `Spin.continues` | `isinstance(shown, Spin)` | record goes on |
| `anim.py:253` | base name in `("Landing","Closing")`, reads `base.show` | Spin as follow-up |
| `anim.py:297` | last name in `("Landing","Closing")` | angle step |
| `anim.py:318`, `:878` | `isinstance(shown, Boot / Collecting)` | continue (not replaced in this build) |
| `anim.py:388`, `:392` | `isinstance(last, Dial)` | reel roll, detent timing, reads `last.show` |
| `anim.py:447`, `:453` | `isinstance(.., RandomTrip)`, reads `.show` | Travel as follow-up, continue |
| `anim.py:518` | current name `"Travel"` | Landing waits 24 frames |
| `anim.py:700` | base name `"Opening"` | Ambient as follow-up |
| `anim.py:704` | `isinstance(shared[SHOWN], Ambient)` | scene goes on |
| `app.py:76-81` | `isinstance(request, Opening / Ambient)`, `==` with `after` | align; drops the Ambient that would hide the Opening |
| `app.py:478` | `isinstance(request, Boot)` | `on_shown` to the controller |
| `states.py:270` | `request is self._restart[0]` (identity) | Restart wait; a Boot must not be rebuilt |

`push.py` has no name test; it uses `_name` only for numbers (`push.py:452`). The health mark counts `frames` under `"Dial"` and `"Spin"`. The controller acts only on the slow-scene name `"Ambient"`.

`after` is made inside `anim.py`, **not by the controller**: `Landing.after = Spin` (`:515`), `RandomTrip.after = Travel` (`:472`), `Opening.after = Ambient` (`:638`), `Closing.after = Spin` (`:748`). These never pass `_Poster`.

## 3. The hold bar

- `hold(text)` stores `("hold", text, time)`; `release()` stores `("release",)` (`render.py:358-373`). The controller calls `hold` once per bar (`states.py:592-595`). The only thing the renderer learns is the label.
- Applied after the picture of the same round (`:421-422`), ignored while asleep.
- Fill: `frac = min(1.0, (now - started) / HOLD_FILL)`, 0.45 s (`:936`). `_bar_due` pushes at most once a frame at the tier's rate and works when `_run` is None (`:942-964`).
- One drawing site: `_barred(image)` (`:933-940`), used by `_push` (`:864-866`) and `_bar_due` (`:955`).
- Over a packed picture: `screens.hold_bar` on the unpacked levels, then `_over` dithers (with `viz.to_panel`) only the pixels that changed (`:86-94`, `:938-939`). The rest stays bit for bit.
- Coming back: `release` pushes `_base()` (the packed array if any) through `_push_strip`, **`BAR_BOX` only** (`:916-929`, `:966-973`).
- A new post clears the bar (`:442`); its first frame redraws the rows. **But the controller holds back posts while its bar is up** (`states.py:247-248`) and sends the newest when the bar ends (`:253-261`). The running run continues meanwhile.

**What a paper bar would have to change** (constraints, not a design)
- The 17-row box is fixed in three places: `_push_strip` (`:973`), `_push_picture`'s `[BAR_BOX, *mode]` (`:881`), and the constant (`:41`). In the paper look the canvas takes only what is pushed into it (`push.py:336-342`). With 24 rows drawn and 17 pushed, rows 17-23 would not appear while filling and would stay after release.
- `trip.hold(img, st, text, p)` changes `img[0:24]` in place and needs a **float** array: `core.over`/`dim` use `ch *= k` (`core.py:241-263`), which fails on uint8. `core.from565` returns uint8 (`core.py:185-189`).
- The renderer keeps only RGB565, not the float picture. `hands.py:308` and `tools/papermoon/samples.py:400`, `:559-560`, `:649-650` apply `hold` to the float picture **before** dithering. Re-dithering unpacked levels moves some of them (`render.py:87-89`), so composite only the changed pixels, or pixels may not match a reference of a held state.
- The choice cannot hang on `_run`: a still picture has `_run = None` (`:668`). It can hang on `_request` or on stored state. After `_fail`, `_request` may be None or a follow-up while the old picture is still up.
- It cannot hang on `Frame.packed` alone: `test_r14_*hold*` and `under_bar` require today's bar over packed pictures that have no stage (`test/test_paper_engine.py:815-942`).
- During a crossfade `_packed` is None (blends are pictures), so the bar is composed on a blend.
- Over today's menus the bar stays today's (ruling 9).

## 4. Crossfade and "at once after a hand"

- Decided in one place, `_post`: `fade_from = self._picture() if not knob and self._fades(request)` (`render.py:456`). `_fades` (`:514-520`) needs `crossfades` (default True), a previous request, a picture, another **class**, and a picture on the panel.
- No fade for: hand-overs, pending releases, `wake`, continuing runs (`:592-599`).
- `knob=True` is used for dial turns (`states.py:761`) and menu moves. The trip posts from `_start_travel` use the default False (`states.py:840`; no `knob` there in a grep), so today SELECT from the Dial crossfades into Travel.
- How: `_start_fade` (`:604-615`) calls `run.frame(0)` immediately, stores it, and moves `t0` to the end of the fade (3 blends at 20 a second, 0.15 s). The stored frame is then drawn as frame 0.
- `old` is the RGB of the last picture (for packed, `_unpacked` via `_unpack565`, `:72`). `new` is frame 0's RGB. Blends are `Image.blend` sent as unpacked pictures, so they are dithered by `viz.to_panel` (`:694-695`, `:892`).
- **Packed on either side**: `core.from565` is not needed (`display._unpack565` uses the same formula, `display.py:94-102`). Blend pictures from a packed side are **dithered a second time** with today's dither. The new request's own first frame is then sent bit for bit. Tests pin this (`test_paper_engine.py:953-980`).

## 5. PaperRenderer and Pusher

**Threads**
- `ui-renderer`: `step`, `request.start`, `run.frame`, all composing (the bar included), tiers, guard, `on_slow_scene` (`push.py:414-429`), `on_error`.
- `ui-push`: every `Display` call, light, resend, and `on_shown` (`push.py:218-270`). Not started (tests), these run on the caller (`push.py:401-406`).
- The sender holds one waiting picture. `send` waits at most 1 s for it (`push.py:141-158`). The canvas is replaced per push, never mutated (`push.py:336-342`).

**`on_shown`** is once per `Mark` (one per `_begin`), only for the request's own frame that the panel took (`push.py:259-263`). The app forwards only Boot.

**Speed and stats**
- `paper_fps` becomes `fps_cap` (`app.py:1371-1379`), clamped to 1..30. Steps 30/20/15/10 (`push.py:362-364`). The rate in force is `min(cap, step)` (`render.py:705-706`); the frame index still follows `run.rate`.
- The guard is off when the cap is under 12 (`render.py:798`). Cost of a frame is `max(draw, push)` (`push.py:428`).
- `stats()` is `{"tier", "animations": {name: ...}}`. Paper frames are counted when the push result comes back and succeeded (`push.py:420-429`).

**How nothing is sent for a still run**
- The only way is a finite `length`: at the last frame with `after` None, `_due` sets `_run = None` (`render.py:664-670`). A settling lamp is therefore a run of N frames.
- `frame()` returning None is **not** supported: `_kept` would raise, and the request is dropped as a drawing error.
- `length = None` sends a whole picture every frame even if unchanged: packed frames are never compared (`:845-847`).

**Sleep, wake, dim, shutdown**
- Sleep fades out 0.6 s; frames go on until `_dark_at`, then `_go_dark` ends the run (`:522-533`, `:553-556`). The paper version also drops resends (`push.py:477-479`).
- `wake` starts the chosen request again with `start()` (`:535-548`), possibly the same object, never crossfaded. Paper `start` must cope with being re-run.
- The renderer has no dim function; the only light control is `fade`. The dim record of stop/ended is drawn by `Spin` (`anim.py:259`).
- `ShutDown` has `dark_after`; it goes dark after its last frame (`render.py:637-640`).

**Errors in a run** (`_fail`, `render.py:748-767`)
- Logs, calls `on_error(name, error)` (the app only logs, `app.py:1352-1353`), drops the run. No retry.
- Next is `_follow`, else `request.after`, else the pending one. With none, `_request = None`, and the last good picture and the light stay. If nothing ever reached the panel, "Screen trouble" or grey (`:1035-1046`, `push.py:461-472`).

## Traps

1. **One slot.** Posts between two rounds coalesce. A Dialer that turns in `start()` can get fewer than 30 turns for 30 clicks if a round is slow, and a `Landing` followed by another post in the same round never starts. The state that must see every post, or the detection of a skipped one, needs deciding.
2. **Landing reaching the trip.** A post cannot modify the running run; it starts a new one. The trip must be carried in shared state and the new run return `continues = True`. That needs `shared[SHOWN]`, which is None once a run has ended (a still picture).
3. **Unknown landing length.** While `run.length` is None, a playing Spin is not stored as follow-up (`render.py:478`). It takes over at once and cuts the flight.
4. **Follow-up checks read `base.show`** (`anim.py:253`, `:447`). A paper request under those names without `.show` raises inside `_defer`, and that post is lost.
5. **`after` bypasses `_Poster`** (item 2). Paper requests need their own `after`, or today's drawing comes back after Landing, RandomTrip and Opening.
6. **`wake()` bypasses `_Poster`** (`app.py:84-85`), so the request after sleep or after a refused shutdown would be today's.
7. **`_Poster`'s Ambient drop** uses `==` against `request.after` (`app.py:78`). A conversion must keep that equality true, or Ambient replaces Opening in the one slot.
8. **Crossfade is by class.** One class for all paper requests never crossfades among them; separate classes crossfade on any post with `knob=False`, Dial to flight included, unless `crossfades = False`. A crossfade also calls `frame(0)` 0.15 s before the run's clock starts.
9. **Clocks.** `t0` restarts on each post unless `continues`. Record, sign and weather time cannot come from `n` alone.
10. **State that nothing clears.** A paper key in `_shared` survives menus and sleep. "As long as Dials follow one another" must be judged from `shared[LAST]` or cleared on purpose. `LAST` is None after a failure.
11. **Hold delays posts.** A paper Landing or Spin posted while a hold bar is up reaches the renderer only when the bar ends.
12. **Hold bar rows and dtype** (item 3). Today's-look behaviour must stay byte for byte under `test_r2`.
13. **Interrupted runs get no callback**, so dropping unwanted prebuild jobs cannot rely on the run being told.
14. **`watch`** must be the same object across posts, or the guard's 5 s window restarts each time (`render.py:185-187`).
15. **Tiers are per name.** `moves_tier = False` on today's Landing, Opening and Closing; a paper `Landing` run that is the whole trip end has to choose. Names used for numbers change as `Travel` becomes `Landing`, which resets the tier window.

**Assumptions, not verified**
- Whether papermoon stage caches (`st.keep`) are safe when `ui-prebuild` and `ui-renderer` both use them. `Trip.prepare` is written for a thread of its own (`trip.py:69-77`), but I did not read `night.py`.
- Whether any reference picture for a held state takes part in the brief's "matches its reference" check. `check.py:181` lists the holding samples.
- `motion.Dialer`, `playing`, `lamp` and `Stage` internals are the drawing discoverer's area and were not read here.
