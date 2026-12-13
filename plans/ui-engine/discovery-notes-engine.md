# Discovery notes: ENGINE (ui-engine, Phase 1)

Read-only. I read BRIEF.md, gizz_viz.py in full, SPEC.md sections 6, 8 and 9, and `gizz_ui.py:108-122`. I grepped the rest of the design package for `viz.` use. I ran no code. Anything that needs a run is marked "run".

Paths:
- `V` = `/Users/drayensor/dev/gizzstream/plans/ui-engine/design/gizz_viz.py`
- `U` = `.../design/gizz_ui.py`
- `S` = `.../design/SPEC.md`

## Brief claims checked

- **Names the brief sends to viz.py:** confirmed. Every one exists in V:
  - `seed` 24, `Rand` 27, `bayer_map` 42, `quantize565` 46, `Palette` 63, `Geom` 85, `Scene` 105
  - `show_scenes` 276, `make_scene` 282, `to_rgb` 287, `to_panel_bytes` 292, `smooth_rgb` 298, `texture` 302, `rgb_to_panel` 308, `fog` 313
  - `to_panel` is in U:113 (not V).
- **Differs (incomplete):** the brief's viz.py list omits names that other code needs:
  - Constants `W`, `H`, `FULL_R`, `TAU` (V:20-22). `FULL_R` is used by the record code at U:188.
  - Privates `_BAYER4` (40), `_ramp` (55), `_BMAP` (286).
  - Scene helpers `_u8`, `_phase`, `_sin_lut`, `_tp` (98-102). The SPEC "Adding a scene" example uses `_u8` (S:590).
  - `_BAYER` in U:112 belongs with `to_panel`.
- **scenes.py contents:** confirmed. Nine classes at V:114-259, `SCENES` at 261, `GENERAL` at 262, `BAND_SCENES` at 265-274. `_Fields` (142) is an unregistered base. `Nonagon` subclasses `Kaleido`.
- **Ruling 4 source:** differs. The brief cites SPEC section 9 for "no per-pixel loops, no float array in frame()". Those rules are in S:596 (section 6, "Adding a scene"). Section 9 (S:649-661) holds the build notes only.
- **"Every scene returns uint8 (h, w)":** confirmed for all nine. Trails returns `np.asarray(PIL "L" image)` (V:259). That array is a read-only snapshot, and I could not verify that in the Pillow 13 source.
- **"No float array allocation in frame()":** differs for Trails (V:237-242, 252). See item 3.
- **"`to_panel(im, x0, y0)`":** confirmed. U:113 takes `(im, x0=0, y0=0)`. Every other helper takes `(y0, x0)`: `bayer_map` V:42, `to_rgb` V:287, `rgb_to_panel` V:308. Keep each signature as is.
- **Where the reference reaches SCENES:** `render_all.py:119`, `tools/pi_bench.py:32` and `:76` use `viz.SCENES`. The brief puts `SCENES` in scenes.py, so pi_bench must use `scenes.SCENES`. U uses `viz.BAND_SCENES`, `viz.GENERAL`, `viz.FULL_R`, `viz.show_scenes`, `viz.texture`, `viz.make_scene`, `viz.fog`, `viz.smooth_rgb` (U:81-87, 188, 263-271).

## 1. Name inventory, destinations, dependencies

**Destinations (brief plus my recommendation).**

- **viz.py:**
  - `W`, `H`, `FULL_R`, `TAU`
  - `seed`, `Rand`
  - `_BAYER4`, `bayer_map`, `quantize565`
  - `_ramp`, `Palette` (`smooth`, `bands`, `glow`)
  - `Geom` (`square`), `Scene`
  - `_BMAP`, `to_rgb`, `to_panel_bytes`, `smooth_rgb`, `texture`, `rgb_to_panel`, `fog`
  - `show_scenes`, `make_scene`
  - `to_panel` with its own `_BAYER` (U:112-122)
- **scenes.py:** `Swirl`, `Sunburst`, `_Fields`, `Plasma`, `Oil`, `Kaleido`, `Nonagon`, `Ripple`, `Tunnel`, `Trails`, `SCENES`, `GENERAL`, `BAND_SCENES`.
- **Helpers `_u8`, `_phase`, `_sin_lut`, `_tp`:** only scenes use them (V:121-224). The brief is silent on where they go. Put them in scenes.py. The docs/UI.md example then imports them from the same module as the scenes. Rename them only if the SPEC example is updated to match.
- **Imports:**
  - viz needs `hashlib`, `math`, `np`, `Image`.
  - scenes needs `math`, `np`, `Image`, `ImageChops`, `ImageDraw`.

**Dependencies.**

- **Inside viz:**
  - `Rand` is used by `Scene.__init__` (V:109).
  - `seed` is used by `show_scenes` and `make_scene`.
  - `_BAYER4` feeds `bayer_map`. `bayer_map` feeds `_BMAP`, `to_rgb` and `rgb_to_panel`.
  - `quantize565` feeds `Palette.__init__` and `rgb_to_panel`.
  - `_ramp` feeds `Palette.smooth` and `Palette.bands`.
  - `Geom` feeds `Scene` and `texture`. `texture` calls `make_scene`, `Geom.square` and `smooth_rgb`.
- **Scenes use from viz:** `Scene`, `Palette`, `TAU`, and `Geom` through `self.g`.
- **Scenes use from the helpers:** `_u8` in Swirl, Sunburst, Kaleido, Ripple, Tunnel. `_phase` in Swirl, Sunburst, Kaleido, Tunnel. `_sin_lut` in Swirl, Sunburst, Kaleido, Tunnel. `_tp` in Swirl, Sunburst, Kaleido, Tunnel.
- **Cycle:** `show_scenes` (V:278), `make_scene` (V:283) and so `texture` (V:305) need `scenes.SCENES`, `BAND_SCENES` and `GENERAL`. Scenes need `viz.Scene`, `Palette` and `Geom`. A top-level import in both directions fails when scenes is imported first.

**Ways to avoid the cycle** (the viz-first and scenes-first cases need the run check below):

- **(a) Lazy import inside `show_scenes` and `make_scene`:** `from . import scenes`. `texture` is covered because it calls `make_scene`. No cycle at import time. This is the least invasive and keeps the brief's placement. The cost is a function-level import, so it needs a comment saying why.
- **(b) Import at the bottom of viz.py:** `from . import scenes  # noqa: E402`.
  - If viz is imported first, scenes gets a fully defined viz.
  - If scenes is imported first, viz runs to its bottom and gets the half-built scenes module. That is harmless because viz only touches `scenes.SCENES` at call time.
  - It works but is fragile.
- **(c) Registry in viz.py, filled by scenes.py:**
  - Pass the registries as parameters, or use a `register()` decorator.
  - Nothing is registered unless scenes is imported. `timemachine/ui/__init__.py` is docstring only, so something must import scenes.
  - `Scene.__init_subclass__` auto-registration would change `SCENES` order unless it skips `_Fields`. `_Fields` inherits `name="scene"`. pi_bench and render_all iterate `SCENES` in order, so the order is observable.
- **(d) Move `show_scenes`, `make_scene` and `texture` into scenes.py:** no cycle, but it contradicts the brief's viz.py list. Only do this if the owner allows it.

I recommend (a). Parity tests that call `viz.make_scene` then need no extra import. Run check: import `timemachine.ui.scenes` first in a fresh interpreter, and import `timemachine.ui.viz` first in another.

**Other contract facts.**

- `fog()` uses `hasattr(scene, "fog")` (V:315). Only `Tunnel` sets an attribute named `fog` (V:221). Do not add a `fog = None` default on `Scene`: `hasattr` would turn true and break every other scene.
- `Scene.name` defaults to `"scene"` and `fps = 20`. Nothing in the design package reads `fps`; I grepped.
- `.speed` is read only inside `_Fields` and `Tunnel`.

## 2. Order-of-evaluation and numeric traps

**Rand** (V:27-37). The stream is xorshift32. A seed of 0 becomes 1.

- `uniform(a, b)` must stay `a + (b - a) * next / 4294967296.0`, evaluated as `((b - a) * next) / 2**32`.
- `uniform(a, b, n)` makes n draws in order and returns a float64 ndarray. `integers` and `choice` return Python ints or list items.
- Hand-computed first output for seed 1: 270369 (xorshift32 13/17/5). Run to confirm before using it in a test.
- `seed()` joins with `"|"` and calls `str(p)` on each part. `make_scene` passes `seed(collection, *date, name, track)`. `date` is `(m, d, y)`, and the scene `name` is part of the seed, so `kaleido` and `nonagon` differ.

**Draw order per scene** (the `setup` bodies at V:117-235). Draw order is left to right and statement by statement.

| Scene | Draws, in order |
|---|---|
| Swirl (V:119-120) | `integers(1,4)` (arms); then the one line `tw = uniform(1.2,3.2) * choice([-1,1])` (uniform first, then choice); `uniform(0,TAU,2)` (two draws, p1 then p2); `integers(2,6)` (k) |
| Sunburst (V:134-137) | `choice([5,6,8,10,12])`; `choice([-1,1])`; `uniform(3.0,5.5)`; `uniform(18,34)`; `uniform(1.6,2.6)` |
| _Fields (V:149, 152) | `uniform(*freq,4)` (4 draws); `uniform(0.6,1.4,4)` (4); `uniform(0,TAU,4)` (4). That is 12 draws. |
| Plasma, Oil | the 12 `_Fields` draws, no more (`Plasma.setup` calls `super().setup()` first, V:162) |
| Kaleido (V:180-181) | 12 `_Fields` draws, then `n = self.folds or rng.choice([6,8,10,12])` (one draw) |
| Nonagon | 12 `_Fields` draws, no more. The `or` skips `choice` because `folds=9`. |
| Ripple (V:202-203) | `uniform(2.0,3.2)` (inside the `d*...` expression); `uniform(0.6,1.4,6)`; `uniform(0,TAU,6)` |
| Tunnel (V:217) | `integers(2,5)`; `choice([-1,1])` |
| Trails (V:231-233) | `choice([-1,1])` (inside `0.03 * ...`); `choice([3,4,5,6,7])`; `choice([2,3,4])`; `uniform(0.7,1.3,3)` |

For Kaleido and Nonagon, `Kaleido.setup` calls `super().setup()` (V:180), which draws `_Fields`' 12, and only then reads `rng.choice`. Do not hoist or reorder.

**Dtype traps** (these decide pixels).

- **`Geom` arrays are float32.** The grid is `np.mgrid[...].astype(np.float32)` (V:90). `x`, `y`, `r`, `th` are float32. `cx`, `cy`, `R` are Python floats (V:89, 96), so they stay weak under NEP 50.
- **Python scalars stay float32; numpy scalars promote.** A float32 array times a Python float stays float32. A float32 array times an `np.float64` scalar becomes float64 (NEP 50, [NEP 50](https://www.numpy.org/neps/nep-0050-scalar-promotion.html), [promotion docs](https://numpy.org/doc/stable/reference/arrays.promotion.html)). Where this bites:
  - `_Fields` uses `f = rng.uniform(..., 4)`, then `x * f[0]`, `y * f[1]`, `np.hypot(x,y) * f[2]` and `(x - y) * f[3] * 0.6`. `f[i]` is `np.float64`, so f1 and f2 are computed in float64. Converting `f` to a list of Python floats would silently make these float32 and change the tables. Keep `f` as the ndarray and index it.
  - `Swirl` and `Sunburst` multiply by `rng.uniform(...)` with no `n`, which returns a Python float, so those stay float32. A port must not wrap those results in `np.float64`.
- **`_u8` and `_phase` hold float32 arrays** when fed float32 (V:98-99). `_phase` computes `a * 256 / TAU`, i.e. `(a * 256) / TAU`. Do not fold it into `a * (256 / TAU)`: different float32 rounding.
- **`_sin_lut`** runs in float64 (V:101): `np.arange(256) * TAU / 256`, then `amp * np.sin`.
- **`Palette`** (V:79-82) and **`_ramp`** (V:57-61):
  - `_ramp` multiplies float32 `P` by a float64 `f`, so it is float64, then `np.asarray(..., np.float32)` in `Palette.__init__` (V:66).
  - `glow` also goes float64, then float32.
  - Do not build `P` as float64, and do not skip the final float32 cast.
- **`quantize565`** (V:46-53). The bayer offset is `bayer.astype(np.float32) / 16.0 - 0.5`, so float32. `rgb[..., c] + off * st` and `/ st` stay float32 (`st` is a Python float). `np.round` on float32 is half-to-even. The result is `astype(np.uint16)`.
- **`to_panel` is a separate float path** (U:112-122): `_BAYER` is float64, `a` float32 + `b * st` is float64, the quotient is rounded in float64, multiplied by `st`, then stored into a **float32** `out` and `astype(np.uint8)` truncates. `rgb_to_panel` uses `r * 255 // 31` instead (V:311). The two can differ on rare ties. Do not unify them or share `_BAYER4` and `_BAYER`. The brief lists both as parity targets.
- **Smooth texture:** `texture()` uses `np.clip(...).astype(np.uint8)` (V:306). That truncates; it does not round.
- **Time terms:** `int(t * rate)` truncates toward zero for negatives, then `& 255` wraps as two's complement.
  - `Ripple` is the clearest case: `int(-t * 30) & 255` (V:206). `int(self.dir * t * 12) & 255` (V:140) and `int(self.dir * t * 25)` (V:224) also go negative.
  - A floor, `np.floor`, `//` or `round` here changes pixels.
  - `_tp` is `int(t * rate * 256 / TAU) & 255`, evaluated left to right (V:102).
- **uint8 wraparound is relied on.** `np.uint8(x)` with `x > 255` raises on numpy 2, but every call is masked with `& 255`. Array + `np.uint8` scalar wraps silently, so the frame sums are fine. Scalar + scalar would warn. `Ripple` starts as `np.uint8` scalar + array (V:209), which is array arithmetic and fine. Do not turn the sums into in-place `+=`: for `Plasma`, `Oil` and `Ripple` the operands are views into `self.f1`, `self.f2` and `self.d`, so that would corrupt the tables.
- **Python `round` is half-to-even in Trails' line width:** `max(2, round(g.R / 32))` (V:252). R=80 gives `round(2.5) = 2`; R=76.92 gives 2. Do not replace it with `int(x + 0.5)` (that gives 3).
- **numpy 2.2.x (Pi) vs 2.5.5 (Mac):**
  - NEP 50 applies from numpy 2.0 on, so promotion is the same on both.
  - I found no breaking numpy 2.2-to-2.5 change in the promotion docs.
  - Transcendental accuracy is the open item. numpy changed float64 sin/cos implementations in 1.25 (AVX512 SVML, up to 4 ULP; [thread](https://mail.python.org/archives/list/numpy-discussion@python.org/thread/C6EYZZSR4EWGVKHAZXLE7IBILRMNVK7L)). A PR milestoned 2.4.0 adds Highway SIMD sin/cos for float64 (~1 ULP; [PR 29699](https://github.com/numpy/numpy/pull/29699)). I could not confirm the final 2.4 release-note text or the aarch64 behaviour. Mac (numpy 2.5.5) and the Pi (2.2.x) may use different float64 and float32 sin/cos/hypot/arctan2 paths. Only a run on the Pi can say. The SPEC claim "same art on any machine and any numpy version" (S:551) is therefore unproven for scene geometry; it holds for the `Rand` stream only.
- **Kaleido index math is float32** (V:182-184): `np.mod(g.th + TAU, wedge)`, `np.cos`/`np.sin(th)`, `* 0.9`, `* g.R`, `np.round(...).astype(np.intp)`, `np.clip(...)`.

## 3. Per-scene frame(): allocations, dtypes, loops

| Scene | Arrays allocated in frame() | Float arrays? | Python loop |
|---|---|---|---|
| Swirl (V:125-127) | `a1 + np.uint8(ph1)`, `a2 + np.uint8(ph2)` (uint8 (h,w)); two table gathers (uint8); sum temporaries (uint8) | No | None (scalar `int` math) |
| Sunburst (V:139-140) | `rad - np.uint8`, gather, sum (uint8) | No | None |
| Plasma, Oil (V:163-174) | two slice views; sum (uint8) | No | None |
| Kaleido, Nonagon (V:187-189) | `iy + a`, `ix + b`, `iy + c`, `ix + d`: four **int64** (h,w) arrays; two fancy-index gathers (uint8); `rad - np.uint8` and gather (uint8); sums | No (int64 is not float) | None |
| Ripple (V:205-210) | per iteration: a slice view + a uint8 sum | No | `for i in range(3)`: 3 centres, not per pixel |
| Tunnel (V:223-224) | `wob + np.uint8`, gather, sums (uint8) | No | None |
| Trails (V:254-259) | PIL images (`Image.transform`, `Image.new`, `ImageChops.lighter`), `np.asarray(self.im)` (uint8), a 256-item Python list from `self.decay.tolist()` each step, **and float64 arrays in `_curve`** | **Yes (below)** | Python `zip` over 120 points, not per pixel |

**Trails `_curve` allocation** (V:237-242). `a = np.linspace(0, TAU, 120)` is float64. Each step then creates about 22 temporaries of 120 float64 values:

- `petals * a`, `+ t*0.6*k[1]`, `np.cos`, `0.45 *`, `1 +`
- `inner * a`, `- t*0.9*k[2]`, `np.cos`, `0.18 *`, `+`
- `rad` (`breathe * ...`)
- `a + t*0.25`, `np.cos`, `rad * ...`, `* g.R`, `+ cx` (the `x` chain)
- the same five for `np.sin` (the `y` chain)
- `x.tolist()`, `y.tolist()` and the `zip` list.

A fresh scene's first `frame()` runs 50 steps, so about 1,100 small float64 allocations. Later calls run one step per 0.05 s.

Tick and curve are time-driven, not frame-driven. The curve is evaluated at the accumulated `self.last`, not at `t`.

**Options.** Pixel risk comes from `ImageDraw.line` truncating or rounding each coordinate to an integer. A last-bit change in a coordinate flips a pixel only when it lands within about 1e-14 of an integer or half. That is astronomically unlikely, except on structural cases (below).

- **A. Preallocated scratch buffers plus `out=` ufuncs.**
  - In `setup`, build `a = np.linspace(0, TAU, 120)`. Precompute `petals * a` and `inner * a`; these are pure functions of setup state, so values are bit-identical.
  - Allocate buffers for the per-step temporaries once.
  - In `frame`, call `np.cos(..., out=buf)` and `np.multiply(..., out=buf)` in the exact same op order as V:239-241: `((1 + 0.45*c1) + 0.18*c2)`, then `breathe * ...`.
  - The same numpy inner loops run, so values should be bit-identical to the reference, as far as the loops are per-element.
  - **Pixel risk:** lowest. Verify with the fixture. It matches ruling 3 and satisfies ruling 4 literally (no new arrays in `frame()`).
  - **Cost:** it needs the same ufuncs, so don't mix `math.cos` in.
- **B. Scalar `math.cos` and `math.sin` per point over precomputed tables.**
  - Precompute `a.tolist()` and the `petals*a`, `inner*a` lists. Loop 120 points with `math.cos`.
  - **Pixel risk:** `math.cos` is libm (glibc on the Pi, Apple libm on the Mac). numpy float64 `np.cos` may be a SIMD path with up to 1 ULP difference (see section 2). The fixture is generated on the Mac with numpy, so a Mac-libm run could differ from the fixture in the last bit. That only matters when a coordinate lands within ~1e-14 of the truncation boundary.
  - **Structural cases:** with an odd-size Geom, `cx` or `cy` is an integer and the first point at t=0 has `sin(0)=0` exactly. The closing point has `sin(TAU) ≈ -2.4e-16`, which makes `y = cy - ~1e-14`. A truncating cast then gives `cy - 1`. Both libraries should round `sin(TAU)` the same way, but this is only unproven. The two tested Geoms (160x128 and 200x200) have half-integer centres, so they are not at risk.
  - **Speed:** about 600 Python math calls per step. Slower than A on the Pi per step.
- **C. Angle-addition tables** (precompute `cos(petals*a)` and `sin(petals*a)`, combine with `cos(t*...)`). Recomputes values by a different formula, so last bits change. Highest pixel risk. Not recommended.
- **D. Leave it** as float allocation. Violates ruling 4. Only valid if the owner relaxes the rule for Trails.

Recommendation: **A**. If A is chosen, the allocation-spy test needs a method that fits it (see risks).

**Trails state: what frame(t) depends on** (V:234-259).

- State: `self.im` (the trail image), `self.last` (accumulated float), `self.tick` (step counter since reset).
- On first call, or `t < last`, or `t - last > 5`: `last = t - 2.5`, `tick = 0`, image cleared.
- Then, while `last + 0.05 <= t + 1e-6`: `last += 0.05; _step(last)`. The `+=` accumulates float error, and the curve is evaluated at that accumulated value. A port using `t - 2.5 + i*0.05` would change last bits. The 1e-6 tolerance makes the step count on a fresh scene exactly 50 for any t, so a fresh scene at t=0.0 runs 50 steps ending at about 2e-15.
- `_step` brightness: bright flash (255) when `tick % 6 == 0`, otherwise 150. Last flash in a fresh 50-step run is tick 48.
- The result depends on the call sequence, not only on `t`. Fresh vs reused instances give different frames:
  - A fresh scene at t=1.0 runs 50 steps from -1.5.
  - An instance already at t=0 continues from there: 20 steps, with `tick` already at 50, so the flash phase differs.
  - t=7.3 after t=1.0: `t - last = 6.3 > 5`, so it resets (same as fresh).
  - A call with `t < last` resets.
- **Sequences the parity test must reproduce.** The brief's "frame at t = 0, 1.0 and 7.3" is ambiguous. Pick one and record it in the fixture:
  - (i) fresh scene per t (all three give 50 steps), or
  - (ii) one scene instance with the three calls in order (t=1.0 continues, t=7.3 resets).
  - Also cover monotone advance with small steps (e.g. 0.05 s) to hit the tick/flash phase, and one `t < last` rewind. `texture()` always uses fresh scene and t=0.0.
- **External coupling:** the trail uses `Image.transform` with BILINEAR affine and `ImageDraw.line(width=2)`. Index frames from Trails are therefore tied to the Pillow version that generated the fixture (13.0.0 here). Pillow version differences could change pixels by a level. Exact comparison is fine while the fixture is regenerated with the test venv; if Pillow upgrades, Trails frames may drift. This is a behaviour-level question for the brief's "exact for index frames" wording.
- **Pillow constants:** `Image.AFFINE` and `Image.BILINEAR` are used (V:247). Pillow docs say only `LINEAR`, `CUBIC`, `ANTIALIAS` were removed in 10.0.0 and the other constants were un-deprecated in 9.4.0 ([deprecations](https://pillow.readthedocs.io/en/stable/deprecations.html)). I did not find a removal in 12 or 13, but I could not confirm it for 13.0.0; run `from PIL import Image; Image.AFFINE, Image.BILINEAR` in the test venv. `Image.Transform.AFFINE` and `Image.Resampling.BILINEAR` are the safe spellings.
- **Returned array:** `np.asarray(self.im)` is a snapshot of the current image. `_step` replaces `self.im` each tick, and only the reset path pastes in place, so the earlier returned array is not mutated.

## 4. Any Geom, bounds, and output contracts

**Any Geom.** Geom works for non-square shapes: `x`, `y` use per-axis `cx`, `cy`.

- **`_Fields` offsets** (V:153-156). Each offset is `int(dim/2 * (1 + o))` with `o` in [-1, 1], so it is in [0, dim]. The slice `a:a + g.h` ends at most at `2*g.h`, which fits the `(2h, 2w)` tables (V:147). Same for columns. Safe for any size.
- **Kaleido:** `ix` and `iy` are clipped to `[0, w-1]` and `[0, h-1]` (V:184). In frame, `iy + a <= h-1+h = 2h-1` and `ix + b <= 2w-1`. Safe.
- **Ripple:** offsets are `int(dim/2 * (1 + 0.8*sin/cos))`, giving `[0.1*dim, 0.9*dim]`, so slices end at most at `1.9*dim`. Safe.
- **Tunnel:** `depth = 0.55 / np.maximum(g.r, 0.02)` avoids divide by zero at the centre.
- **Swirl and Sunburst:** no indexing hazards.
- **Sunburst palette:** `Sunburst` reads `c[0]` to `c[3]` (V:138), so it needs at least 4 colours. Other scenes tolerate fewer (`glow` uses `1 % len`).
- **Trails width:** `max(2, round(R/32))`, so 2 for both tested Geoms; for tiny Geoms `max(2, ...)` keeps it at 2.
- **Tiny or degenerate Geom:** no scene guards against `R <= 0`.

**Contracts.**

- **`bayer_map(h, w, y0, x0)`** (V:42-44) returns a uint8 `(h, w)` view into a tiled array. Tile size is `(h//4 + 2) * 4`, enough for any `y0 % 4`. Negative offsets work because Python `%` is non-negative.
- **`Palette.lut565`** is `(16, 256)`, dtype `>u2` (big-endian), built as `(r << 11) | (g << 5) | b` (V:69). `lut888` is `(16, 256, 3)` uint8: `r*255//31`, `g*255//63`, `b*255//31`. Those intermediate products fit uint16 (max 16065).
- **`to_rgb(scene, idx, y0=0, x0=0)`** returns `(h, w, 3)` uint8 via `lut888[b, idx]`. It uses `_BMAP` only when `idx.shape == (128,160)` and no offset; otherwise it builds a new bayer map (V:289). It works for any shape.
- **`to_panel_bytes(scene, idx, rotation=90)`** (V:292-296):
  - It always indexes `_BMAP`, so `idx` must be exactly `(128, 160)`. Any other shape (the 200x200 texture, a partial region) raises an IndexError (shape mismatch).
  - `rotation == 90` uses `np.rot90(px, 1)`; any other value, including 0 and 180, is treated as 270 (`rot90(px, 3)`).
  - Result is 160x128 `>u2`, 40960 bytes, MSB first, C order of the rotated view.
  - It cannot apply the `psychedelic_row` 1 px offset (S:643). That is build 4's work.
- **Test-writing trap for "equals big-endian RGB565 of `to_rgb()`":** `lut888` expands with floor (`r*255//31`), so inverting it needs rounding (`round(v*31/255)`), not floor. Compare against `lut565[_BMAP, idx]` or invert with rounding.
- **`smooth_rgb`** returns `scene.pal.rgb[idx]`: float32 `(h, w, 3)`, undithered.
- **`texture(name, collection, date, colors, n=200, t=0.0)`** returns a PIL RGB image (n, n); it does not apply `fog`.
- **`fog(scene, rgb)`** (V:313-315) multiplies float32 `rgb` by `(1 - scene.fog[..., None])`. Shapes must match the scene's `(h, w)`. Only Tunnel has `fog` (V:221); other scenes return `rgb` unchanged. `rgb_to_panel` (V:308-311) takes float or uint8 `(h, w, 3)` and returns uint8 levels at dithered 565 values; its bayer is float32 (see section 2).

## 5. SPEC sections 6, 8, 9 vs the code and the brief

- **S:551 vs reality:** "The same show gets the same art on any machine and any numpy version." This holds for `Rand` only. Scene geometry uses numpy float32 trig and `hypot`, so cross-version exactness is a claim, not a guarantee (section 2).
- **S:653 vs brief ruling 2:** SPEC 9 says "`viz.py` plus one file per scene". The brief and GZ-D-022 say one `scenes.py` for the nine scenes. The brief wins (GZ-D-025 says the spec rules behaviour, the reference code rules pixels; module layout is the brief's).
- **S:659 vs brief ruling 3:** SPEC 9 suggests comparing PNGs with a mean absolute difference under 2/255. The brief asks for exact index frames, `lut` and bytes, and within 1 level only for resampled images. Different standards; the brief governs for this build.
- **S:549, S:633 vs code:** the spec says "Every pushed pixel is dithered ... (`to_panel`, `rgb_to_panel`, `Palette.lut565`)". These are three implementations with float64 (`to_panel`) and float32 (`quantize565`) paths (section 2). The spec treats them as one behaviour.
- **S:634 vs code:** "`to_panel_bytes()` shows the conversion" and `disp._block(x0, y0, x1, y1, data)`. `to_panel_bytes` handles only full-screen `(128, 160)` and rotation 90 or 270 (other values fall through to 270). Partial pushes are not covered.
- **S:643 (odd panels, 1 px offset, 129x161) vs code:** no code path in V handles it. Out of scope for this build.
- **S:572, S:574 vs code:** consistent with `texture` (V:302-306), `show_scenes` (V:276-280) and U:86-87, U:263.
- **S:596 vs V:** the rule "no per-pixel Python loops, no allocation of float arrays in `frame()`" is violated by Trails (item 3). `Ripple`'s three-iteration loop is not per-pixel.
- **S:585-594 ("Adding a scene") for docs/UI.md.** What it says:
  - A `Scene` subclass needs a `name`, a `setup()` that runs once (`self.g` is the grid, `self.rng` is seeded) and a `frame(t)` that returns a uint8 `(h, w)` array.
  - It uses `_u8` (private, V:98) and `Palette.bands(self.colors)`.
  - Registration: "Add it to `SCENES`, and to `GENERAL` or a band's list in `BAND_SCENES`". In code `SCENES` is a dict comprehension over a hand-written tuple (V:261), so registration means editing that tuple.
  - Rules: no per-pixel loops, no float arrays in `frame()`, must work for any `Geom` (S:596).
  - What docs/UI.md must lift beyond that: the import lines (the SPEC snippet has none), the helper names if `_u8` moves or is renamed, the `t`-in-seconds contract, the colour list contract (4 colours), draw-order stability (new scenes must not reorder the others' `Rand` draws, since seeds are per scene name), the Trails history caveat, and the SPEC example's own usage (`g.x`, `g.y` float32 arrays).
  - The example itself is correct as written: `self.base` is uint8 and `+ np.uint8(...)` wraps.

## Risks and unknowns

**Behaviour-level (the owner would notice).**

- **Trails vs ruling 4.** Ruling 4 forbids float allocation in `frame()` and ruling 3 forbids pixel changes. Option A reconciles them, but the owner should be told the Trails implementation differs structurally (out-buffers), not just stylistically.
- **Trails parity sequence** is ambiguous in the brief (section 3). Needs a decision: fresh-per-t vs one instance.
- **Rotation 0/180 in `to_panel_bytes`** silently mean 270. Keep for parity, but document it.
- **Cross-platform exactness.** The fixture is generated on the Mac (numpy 2.5.5, Pillow 13.0.0). The Pi (numpy 2.2.x, Debian Pillow) is not covered by any test. Whether art is pixel-identical on the Pi is unknown (SIMD trig path, Pillow transform). The owner's H1 check is visual only.
- **Unknown bands with fewer than 4 colours** would crash `Sunburst` (V:138). Build 5 overrides could trigger this. It is outside this build but worth a note.
- **Fixture coupling to Pillow** for Trails index frames (section 3).

**Implementation details.**

- **Dtype discipline** (section 2): `f` stays a numpy array, `Palette` keeps float32 storage, `to_panel` keeps its own float64 bayer, `_phase` keeps `a * 256 / TAU` order, `int()` truncation stays.
- **Import cycle** (section 1): recommend a lazy `from . import scenes` inside `show_scenes` and `make_scene`.
- **Allocation-spy test for `frame()`:** an operator-level numpy float allocation cannot be intercepted. `tracemalloc` cannot tell Trails' 1 KB float64 arrays from uint8 frames (20 KB). Practical options: monkeypatch `np.cos`, `np.sin`, `np.linspace` (and the other creation functions) to raise during `frame()`, plus a source-level assertion that `frame()` bodies contain no float constructors. The build must pick and document a method (brief item 5).
- **Kaleido's four int64 `(h, w)` arrays per frame** are not float, so they pass ruling 4. They are a build 4 performance matter (ruling 3).
- **Read-only Trails result.** If any caller or test writes into the returned array it will fail. I did not verify this against the Pillow 13 source.
- **Unchecked runs:** `Rand` first values, the 270369 hand computation, both import orders, `Image.AFFINE` on Pillow 13, and the Trails fresh-vs-reused difference. All need a run by the orchestrator's executor.

Sources:
- [NEP 50](https://www.numpy.org/neps/nep-0050-scalar-promotion.html)
- [NumPy promotion docs](https://numpy.org/doc/stable/reference/arrays.promotion.html)
- [numpy-discussion: sin/cos precision change](https://mail.python.org/archives/list/numpy-discussion@python.org/thread/C6EYZZSR4EWGVKHAZXLE7IBILRMNVK7L)
- [numpy PR 29699](https://github.com/numpy/numpy/pull/29699)
- [Pillow deprecations](https://pillow.readthedocs.io/en/stable/deprecations.html)
