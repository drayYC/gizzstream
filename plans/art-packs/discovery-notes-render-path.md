DISCOVERY NOTES: art-packs, render path (main = 4949735). Read-only. I read the files and ran no code. I did not read `gizz_viz2.py`, `settings.py` or the pi_bench files beyond what the brief cites. Another area's discoverer should cover those.

## Brief claims checked
All hold unless noted. Paths are under /Users/drayensor/dev/gizzstream/.
- screens `scene_for` `:246`: holds. Signature `(s, step=0, name=None)`. `track = s.n if step else 0` is at `:256`.
- screens `scene_frame(sc, t)` `:262`: holds. The body is at `:264-265`.
- screens `ambient(s, t, sc=None, title=0.0)` `:268`: holds.
  - The caption box runs `top - 16` to y 124 (`:282`).
  - The caption is pasted only when `title > 0` (`:277-289`).
  - The progress bar is `_progress(...)` at `:290`.
- screens `travel` `:418`: differs slightly. `def travel` is at `:411`. The `scene_frame(...)` call is at `:418`.
- anim `_Live` `:524`: holds. `t, i` are set at `:533`. `at()` is at `:535-539`. `SCENE_LEAP = 1.0` is at `:78`.
- anim `warmed_scene` `:542`, `_live` `:553`, `_AmbientRun` `:634`, `frame` `:651`, `Ambient` `:666`: all hold.
- anim `Ambient` fields: `show, step=0, caption=False, scene="", warm=None` (`:675-679`). `warm` is `compare=False`.
- anim `CAPTION_IN` 6 and `CAPTION_HOLD` 120 `:76-77`: hold.
- anim `shared[PICTURE]` `:60`: holds. Closing and Landing read it in `start` at `:515-518` and `:736-739`.
- prebuild `SceneWarm` `:217`: holds. `build` is at `:246`.
- prebuild `screens.ambient(show, 0.0, ctx["scene"])` `:214`: holds. It is inside `Prebuilt._scene_picture` (`:204-214`).
- app `:1210-1211`: holds. They read `settings = ui_settings.load(known=collections)` and `ui_settings.apply(settings)`.
- ui_samples t values: hold (details in item 5).

## 1. Callers of `scene_for`, `scene_frame`, `ambient`

`scene_frame` has two production callers:
- `screens.ambient` at `screens.py:275`.
- `screens.travel` at `screens.py:418`.

`screens.ambient` has these production callers:
- `screens.opening` at `screens.py:471`: `ambient(s, t, sc)`, the blend for frames 14-21.
- `anim._AmbientRun.frame` at `anim.py:654` (live scene) and `anim.py:660` (the melt's old scene, with no `title`).
- `prebuild.Prebuilt._scene_picture` at `prebuild.py:214`.
- `Closing` does not call `ambient` itself. It blends a `last_ambient` picture handed in from `shared[PICTURE]`.

Callers that must never pass an overlay:
- Opening: `anim._OpeningRun.frame` (`anim.py:598`) calls `screens.opening(..., self._live.scene)`. `screens.opening` then calls `ambient` at `:471`.
- Pre-built frames: `prebuild.py:192` (`screens.opening(..., None)`) and `:214`.
- Travel: `screens.travel` at `:418`. `anim.py:408` makes the tunnel with `scene_for(show, name="tunnel")`.
- Landing and Closing: neither calls `scene_frame` or `ambient`.

Because `ambient` and `opening` take `sc` but no overlay, an `overlay=None` default keeps every one of these callers unchanged. Only `anim.py:654` and `:660` should pass one. Add the new `overlay` parameter to `ambient` after `title`, so existing positional calls stay valid.

`scene_for` callers:
- `anim.py:408` (tunnel) and `anim.py:548` (inside `warmed_scene`).
- Tests: `test_ui_render.py:2615`, `:2683`, `:2806`, `:3019`, `:3304`.
- `test_ui_screens.py:1042-1062`, `:1725`, `:1731`.
- `test_ui_menus.py:2548-2626`.
- `test_viz_scenes.py:966-995`, `:3568`.

Two facts the overlay needs:
- `scene.name` is a class attribute on `viz.Scene` (`viz.py:286`). `scene.collection` is set in `Scene.__init__` (`viz.py:293`).
- The scene's track is `s.n if step else 0`, and `viz.make_scene` seeds with it (`viz.py:320-325`). The overlay seed `viz.seed(collection, *date, "art", track, step)` can use the same expression. The reference's `Overlay.__init__` is `(pack, scene_name, collection, date, track=0, step=0)` (`gizz_art.py:361-370`).

Caption rule, where it fits:
- Inside `screens.ambient`, the caption is the `title > 0` branch at `:277`. Ruling 7 (nothing drawn while the caption's opacity is above 0) means skipping both `overlay.index` and `overlay.paint` when `title > 0`.
- But `scene_frame` runs before the caption branch (`:275`). So `ambient` must either pass `overlay=None` to `scene_frame` when `title > 0`, or `scene_frame` must be told.
- The melt's old scene is drawn with no `title` (`anim.py:660`), so it keeps its overlay. That matches ruling 5.
- The caption opacity comes from `_AmbientRun._caption(i)` (`anim.py:643-649`). It is 0 when `request.caption` is False, ramps `i/6` for i < 6, holds 1.0 until frame 126, then ramps down over 6 frames.

## 2. anim.py: the live scene, melt and clock
- **`_Live`** (`anim.py:524-539`): `__init__(show, scene)` sets `.show, .scene, .t = 0.0, .i = None`. `at(i, rate)` adds `min(SCENE_LEAP, max(0, (i - self.i) / rate))`. The first frame adds 0. The clock never goes back. This is the natural home for `overlay`, which is made and dropped with it.
- **`warmed_scene(show, step, name=None)`** (`:542-550`): calls `screens.scene_for` and then `scene.frame(0.0)`. It returns the scene only.
- **`_live(shared, show, step, scene="", warm=None)`** (`:553-572`):
  - The key is `(collection, tuple(date), step)`.
  - A kept `shared[HOME] = (key, _Live)` with the same key is reused. `kept[1].show = show` updates the show, and the scene and clock are kept.
  - Otherwise the new scene comes from `warm.take()` (made on `ui-prebuild`), or from `warmed_scene(...)` on the calling (render) thread. A new `_Live` is stored in `shared[HOME]`. The old `_Live` is returned as `replaced`.
  - **`Ambient.start`** (`:687-698`): sets `replaced.i = -1` and `shared[OLD] = replaced`.
  - **Melt**: `_AmbientRun.frame` draws `old` via `screens.ambient(old.show, old.at(i, rate), sc=old.scene)` while `i < MELT_FRAMES` (20), then drops it with `shared.pop(OLD)` (`:655-661`). An overlay on `_Live` therefore travels with the old scene automatically. No extra bookkeeping is needed. It is dropped when `_Live` is dropped (the melt over, or `SCENES` keys not kept via `keeps`, `anim.py:65`).
- **`Opening.start`** (`:625`) calls `_live(shared, show, 0)` with no `warm`. If no `_Live` is kept, the scene and any overlay are made on the render thread. The overlay must be cheap there and must never convert a pack. It gets none if the pack is not ready.
- **Run-on (D-603)**: when no other scene is available, `Ambient` is not re-posted with a new step. The `_Live` and its `t` keep running, so an overlay on `_Live` keeps its clock and cycle. `continues` (`:689`) affects only `live.i` and `OLD`.
- **Threads**: `_live` runs on the render thread (`Opening.start` and `Ambient.start`). `warmed_scene` also runs on `ui-prebuild` via `SceneWarm.build`.
- **Pack lock hazard (important)**: `artpack.pack_for` (`artpack.py:65-79`) holds the module-wide plain `_lock` (`:38`, `threading.Lock`) for the whole conversion. A render-thread call to `pack_for` while `ui-prebuild` converts that band blocks for the whole conversion (about 0.55 s on the Mac, several seconds on the Pi). So ruling 6's "pack not ready, no overlay, never wait" needs a non-blocking readiness check. Examples are `_lock.acquire(blocking=False)`, or reading `_art(key).built` without taking the lock. `pack_for` itself cannot be the check. Existing scenes (`_Wallpaper`, `Dvd`) already call `pack_for` in `setup` on whichever thread makes the scene. That is existing behaviour, not part of this build.
- **Pack data**: `Pack` (`artpack.py:47-55`) has `.title, .stencils, .sprites`. A stencil dict is `{"mask","scenes","file"}`. The reference's stencil dict also needs `"fade"` (`gizz_art.py:391-393`, `stencil["fade"][level]`, indexed 0..LEVELS). The fade tables must be added without changing reading behaviour. Ruling 2 says to keep them with the band's pack.
- **Reference `Overlay` details** (`gizz_art.py:352-420`) relevant to the port:
  - `stencil_level(t)`: `u = t % CYCLE`.
  - `index` has a `hard` branch for `lino` (`amount < 16`).
  - `paint` uses `viz.W`, `speed = max(s["speed"], (W + train) / (PARADE_OUT - PARADE_IN))`, and clamps `y` to `122 - s["h"]`.
  - Constants: `CYCLE` 80, `STENCIL_IN` 10, `STENCIL_OUT` 40, `FADE` 2, `PARADE_IN` 44, `PARADE_OUT` 78, `LEVELS` 8 (`gizz_art.py:65-68`).
  - **Brief mismatch to flag**: the reference's `paint` clamps sprites to `122 - h` (`:417`), and the reference's bottom lane is `122 - h`. The brief says "sprites never below y 121". The sprite's top row is at most `122 - h`, so its last row is y 121. I read the brief's "never below y 121" as the bottom row. The plan should say which. The stencil's "above y 118" is not in the reference code I read (the masks are 128x160 uint8). The plan must check how the reference limits it. I did not search for it.
  - `rng0 = viz.seed(collection, *date, "art", track, step)`.

## 3. prebuild.py
- **Thread and queue**: `Builder` (`:266`) has one thread named `"ui-prebuild"`, daemon, nice +10 (`:289`, `:332-345`). `queue(prebuilt, view=None)` puts it on a `queue.Queue` (`:278-291`). `step()` builds one frame, then the thread yields `YIELD = 0.005`.
- **Holder protocol** (any new warm job must follow it): attributes `kind` (logged on failure), `view` (None or a view), `frames` (dict), `finished` (threading.Event), `cancelled`, `missing()` (the frame numbers left), `build(i, ctx)` and `cancel()`. A build exception is caught at `:313-315` and logged as `pre-build of <kind> stopped: <ExcType>`.
- **`SceneWarm`** (`:217-263`): `build` does `anim.warmed_scene(...)` and stores it in `frames[0]` unless it was cancelled. `take()` returns the scene once, only after `finished` is set. This is the hook for "warm the pack and the fade tables with each SceneWarm". Add a call before or after `warmed_scene`, inside `build`, on `ui-prebuild`.
- **Where a show's record art and Opening frames are pre-built**:
  - Opening scene frames 14-21 are built in `Prebuilt.build` (`:177-195`) and `_scene_picture` (`:204-214`). The record art comes from `screens.art(...)` at `:211`. The scene is made once per job via `anim.warmed_scene(show, 0)` at `:209`.
  - When a show is chosen: `App._warm(iso, shownum, row)` (`app.py:322-334`, called at `:438`) cancels other shows' holders and queues only the Landing holder (`_holder("Landing", ...)`, `:299-314`).
  - Opening's holder is queued by `pre_ahead("opening", view)`: `states.py:339` (`_ahead`, "the record and the scene are built while the show plays") calls `App.pre_ahead` (`app.py:295`) and then `_holder`. `_pre("opening", view)` at `states.py:1028` and `:1038` adds the text frames.
  - **Brief mismatch**: the brief says "when a show is chosen (the same place its record art and Opening frames are pre-built)". The single place is `App._warm` (`app.py:322`) for Landing. Opening and its scene are queued later, once the show is playing. A pack warm for "show chosen" fits in `App._warm`, or as a new holder queued from `_holder`.
- **Seeding today**: `viz.seed(*parts)` (`viz.py:25-27`) is `int(md5("|".join(map(str, parts)))[:8], 16)`. A scene is seeded as `seed(collection, *date, name, track)` (`viz.py:325`). `track` is 0 at step 0 so the scene matches the record art. At step >= 1 it is `s.n`. Opening and the pre-build always use `step=0` and `track=0`, with `ambient(show, 0.0, scene)` at t = 0.
- **SceneWarm builds in tests**: `test_viz_scenes.py:3382-3407` has `Made` and `Gate` stand-ins for `anim.warmed_scene`. `:3371-3379` has a `builder` fixture that stops and joins the thread. `:3410-3523` cover SceneWarm cancel, fail and stop.

## 4. app.py, settings, tick and test machinery
- **`app.main`** (`app.py:1201-1231`): `:1209` reads collections, `:1210` `settings = ui_settings.load(known=collections)`, `:1211` `ui_settings.apply(settings)`, `:1219` `Builder(display.rotation)` is passed to `App`.
- **`SETTING_KEYS`** is at `settings.py:28`: `("visuals","ambient_delay_s","fps_cap","seen_dial_hint","brightness","tour","bands")`. The `Settings` dataclass is at `:31-45`. It has `file` and `loaded` (`compare=False`) for the save rule.
- **What "one tick" is**: no tick constant in render code. `test_viz_scenes.py:3546-3615` (`test_r17_...`) is the exact model for the 500 ms pack test:
  - `tick = 0.05` (20 fps).
  - `fake_clock` and `make_panel` are fixtures from `test/conftest.py:326` and `:331`. `FakeClock` is at `conftest.py:43` (`advance(s)`).
  - It builds a real `display_mod.Display(panel=..., clock=fake_clock, ...)` and a `render_mod.Renderer(display, clock=fake_clock, fps_cap=20, ...)`.
  - It drives frames with `drawn_step()`: `fake_clock.advance(tick)`, then `renderer.step()`. It records `longest_fake` and `longest_real` (`time.perf_counter`) around `renderer.step()`.
  - It asserts `longest_fake <= tick`. It also checks that the slow first frame runs on a thread named `ui-prebuild` and that nothing else does.
  - It warms with `app_mod.App.warm_scene(pool, view, 1, "milk")` on `pool = SimpleNamespace(builder=prebuild.Builder(0))`.
  - The fake clock moves 0.15 s only for work on a non-`ui-prebuild` thread (`fake_clock.advance(0.15)`). A fake 500 ms pack can reuse that trick: the conversion advances the fake clock on the render thread, and the test asserts that it never happens there.
  - The real clock is also measured. A real 500 ms sleep on the render thread would show in `longest_real`.
- **Also useful**: `AmbientRig` (`test_viz_scenes.py:2830-2882`, `tick(seconds, track, read, late)`, `open()`) drives the controller on a fake clock with `Holders` behind `warm_for`.
- **Autouse fixture** `empty_home` (`test_viz_scenes.py:61-69`) points `HOME` at an empty temp dir and calls `artpack.clear()` before and after each test. A new `test/test_art_packs.py` needs the same, so the owner's `~/.gizzstream/art` is never read.
- **Reference loader**: `class Reference` (`test_viz_scenes.py:96-128`) loads `gizz_art`, `gizz_viz2` and `render_viz2` from the design folder (`DESIGN`) as private modules (no `sys.modules`, no bytecode). It exposes `.art`, `.v2`, `.render`. Reuse or copy it for the parity tests, and for `frames/band-*.png` via `render_viz2.band_sheets`.
- **Renderer**: `Renderer.step()` is at `render.py:372-381`. It takes the posted picture, draws what is due, and returns seconds until the next. `SLOW_DOWN = (None, 0.035, 0.055)` is at `:39`.

## 5. References and test drivers
- **`ui_samples.py:163-166`**:
  - S20a: `screens.ambient(GD, 4.0)`. The brief's t = 4 holds.
  - S20b: `screens.ambient(replace(GD, n=13, track="Morning Dew", frac=.02), 6.0, sc=screens.scene_for(replace(GD, n=13), step=1), title=1.0)`. t = 6 holds.
  - S20c: `screens.ambient(KG, 5.0, sc=screens.scene_for(KG, step=1))`. t = 5 holds.
  - Closing: `_closing()` at `:248-250` uses `screens.ambient(GD, 3.0)` as the last frame. t = 3 holds.
  - Opening: `_opening()` at `:243-245` is `scene_for(GD)` and `screens.opening(GD, i, 0.0, sc=home)`.
  - All of these call `screens.ambient` with no overlay and no `_Live`. They are unchanged by an `overlay=None` default.
- **References**: PNGs at `test/reference/ui/screens/*.png` (S20a, S20b and S20c are there) and `test/reference/ui/anim/*-strip.png`. They are **not compared byte for byte**: `ui_samples.compare` (`ui_samples.py:54-61`) passes when the mean per-channel difference is under 2/255 and fewer than 10 pixels differ by more than 24 (`MEAN_LIMIT=2`, `PIXEL_DELTA=24`, `PIXEL_LIMIT=10`). The tests are `test_screen_parity` and the strip tests at `test_ui_screens.py:588-600`, with the loaders at `:529-534`. They need Pillow's raqm layout (`need_raqm`).
- **Byte-identical existing tests**: `test_ui_menus.py:2636-2644` compares Opening's built frames 14-21 to the live ones through `pack_panel` with `==` on bytes. `test_ui_menus.py:2620-2631` does the same for the bar-patched frames. `test_ui_screens.py` lines 118 and 174 compare `tobytes()`. Ruling "byte-identical to main" is best met by these plus the fact that no caller passes an overlay.
- **Ambient and Opening drivers to model new tests on**:
  - `test_ui_render.py:3019-3044` (melt with `old_ref` and `new_ref`, caption frames) and `:3304-3336`.
  - `test_ui_screens.py:1042-1062` (`Counting` scene wrapper), `:2164` (`ambient(... title=1.0)`).
  - `test_viz_scenes.py:3546` (above).
  - `test_ui_menus.py:2636` (Opening).

## Planning notes
- A natural shape: `overlay.make(...)` called from `_live` (on the render thread, without waiting for the pack) and from `SceneWarm.build` (on `ui-prebuild`, which may warm the pack and its fade tables). It stores the overlay on `_Live` as `live.overlay`. `_AmbientRun.frame` passes `live.overlay` and `old.overlay` to `screens.ambient(..., overlay=...)`. `screens.ambient` skips it when `title > 0`.
- Because `warm.take()` returns only the scene, either the overlay is made in `_live` after `take()` (cheap when the pack is warm), or `SceneWarm.build` stores a second thing. The first is simpler and keeps the holder protocol.
- `scenes.py` and `viz.py` need no edits.
- The `_live` key excludes track, so an overlay made for a `_Live` with the same key is reused. That matches ruling 5 ("for the same key").
- Unverified: I did not run any code, so the "first frame of the largest pack takes about 0.55 s" figure is the brief's, not mine. I did not check `artpack._build` for where fade tables would be added. I did not read `settings.load` or `apply` bodies.

Relevant files:
- /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/anim.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/prebuild.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/artpack.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/app.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/states.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/render.py
- /Users/drayensor/dev/gizzstream/test/ui_samples.py
- /Users/drayensor/dev/gizzstream/test/test_viz_scenes.py
- /Users/drayensor/dev/gizzstream/test/conftest.py
- /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/gizz_art.py
