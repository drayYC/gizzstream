---
brief: plans/ui-engine/BRIEF.md
briefSha256: 60620852ab60472355036c62331497dc87b53b5416a6f23c6cf21232e968d5c3
validationSha256: f0decb3486e9d133e43ce934a532889021b96515cae731a458a76bb0d18d8459
---
# Spec: ui-engine

size: standard
build-type: feature
release: timemachine/ui/
release: timemachine/fonts/
release: tools/pi_bench.py
release: docs/UI.md
release: DEVELOP.md
release: setup.py
release: requirements.txt
release: test/
Ungated: none
test-file: test/test_ui_engine.py

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

**TLDR**
- A new package, `timemachine/ui/`, holds the colors, bands, fonts, nine art scenes, record art and panel dithering of the redesign. Nothing the box shows changes: no existing module imports it.
- It is a pixel-exact port of `gizz_viz.py` and part of `gizz_ui.py` in `plans/ui-engine/design/` ("the reference" below). Where this spec and the reference differ on a pixel, the reference wins (GZ-D-025).
- Golden data made from the reference is committed under `test/fixtures/`. The tests compare the package with it and never read the design folder.
- `tools/pi_bench.py` times the engine on the Pi. Fonts, licences, packaging and docs come with it.
- The only place the code must be built differently is the `trails` scene: the reference allocates float arrays in `frame()`, which the brief forbids. Reused buffers give the same numbers (section 8).
- No memo: the brief's nine rulings leave no behaviour-level choice open. One small step past the brief's wording is in section 9 for the approval card. Implementation details are in `AMENDMENTS.md`.

## 1. Delta

**Added**
- `timemachine/ui/__init__.py`, `theme.py`, `viz.py`, `scenes.py`, `records.py` (R1-R19).
- `timemachine/fonts/`: `LeagueGothic-Regular.ttf`, `Inter-Bold.otf`, `Inter-SemiBold.otf`, `Inter-Medium.otf`, `README.md`, `licenses/Inter-OFL.txt`, `licenses/LeagueGothic-OFL.txt` (R20).
- `tools/pi_bench.py` (R23-R26).
- `docs/UI.md` (R27).
- `test/test_ui_engine.py`, `test/fixtures/make_ui_engine_golden.py`, `test/fixtures/ui_engine_golden.npz.xz` (R29-R31).
- `plans/ui-engine/design/`, committed byte for byte (R32).

**Modified**
- `setup.py`: package, fonts and licences, numpy (R21, R22).
- `requirements.txt`: numpy (R22).
- `DEVELOP.md`: one line pointing to `docs/UI.md`; `numpy` in the test venv command (R28).

**Removed**: nothing.

## 2. Modules and contracts

Import direction: `viz` <- `scenes`; `viz` <- `theme`; `viz`, `scenes`, `theme` <- `records`. The one link the other way is `viz.show_scenes` and `viz.make_scene`, which need the scene tables (R2). Signatures not listed here are the reference's, unchanged.

`theme.py`

| Name | Contract |
|---|---|
| `BLACK, INK, MUTE, FAINT, OFF, AMBER` | RGB tuples, as the reference |
| `MON`, `fmt_date(m, d, y)` | `fmt_date(5, 8, 1977)` is `"MAY 8 1977"` |
| `BANDS` | collection -> `(screen name, accent, palette of 4, (first year, last year))` |
| `NEUTRAL` | the four neutral colors |
| `band(collection, overrides=None)` | `(screen name, accent, palette)`: a 3-tuple, as the reference |
| `year_range(collection, overrides=None)` | `(first, last)`, or `None` for an unknown band with no override |
| `DISPLAY(size)`, `TEXT(size, weight="SemiBold")`, `LABEL()` | a Pillow font, one object per (file, size) |

`viz.py`

| Name | Contract |
|---|---|
| `W, H, FULL_R, TAU` | 160, 128, 80.0, 2 pi |
| `seed(*parts)`, `Rand(sd)` | `Rand` has `uniform(a, b, n=None)`, `integers(a, b)`, `choice(seq)` |
| `bayer_map(h, w, y0=0, x0=0)`, `quantize565(rgb, bayer)` | note the order: y before x |
| `Palette(rgb)` | `.rgb` float32 (256, 3); `.lut565` `>u2` (16, 256); `.lut888` uint8 (16, 256, 3); `smooth(colors)`, `bands(colors, plateau=0.72)`, `glow(colors)` |
| `Geom(w, h, cx, cy, R)`, `Geom.square(n, extent=1.3)` | `.x .y .r .th` float32 |
| `u8(a)`, `phase(a)`, `sin_lut(amp)`, `time_phase(t, rate)` | the reference's `_u8`, `_phase`, `_sin_lut`, `_tp`, public because scene authors use them |
| `Scene(sd, colors, geom=None)` | `name`, `fps`, `setup()`, `frame(t)` -> uint8 (h, w) |
| `show_scenes(collection, date, overrides=None)` | list of scene names, home scene first |
| `make_scene(name, collection, date, colors, track=0, geom=None)` | a ready scene |
| `to_rgb(scene, idx, y0=0, x0=0)`, `smooth_rgb(scene, idx)`, `fog(scene, rgb)` | as the reference |
| `to_panel_bytes(scene, idx, rotation=90)` | 40960 bytes |
| `texture(name, collection, date, colors, n=200, t=0.0)` | RGB image |
| `rgb_to_panel(rgb, y0=0, x0=0)` | uint8 array; y before x |
| `to_panel(im, x0=0, y0=0)` | RGB image; **x before y**, as in `gizz_ui` |

`scenes.py`: classes `Swirl, Sunburst, Plasma, Oil, Kaleido, Nonagon, Ripple, Tunnel, Trails`; `SCENES` (name -> class, in that order), `GENERAL`, `BAND_SCENES`; `band_scenes(collection, overrides=None)` -> the band's list, or `GENERAL`. `Trails._curve(t)` keeps the reference's name and result, a list of 120 `(x, y)` pairs of Python floats in pixels, and `frame()` draws exactly that list: R12's test calls it.

`records.py`: `art(collection, date=(0, 0, 0), palette=None, scene=None)`, `clear_art()`, `neutral_art()`, `record(tex, R, rot=0.0, ring=None, label=True)`, `mini_record(collection, rot=0.0, palette=None, scene=None)`.

**Overrides mapping** (build 5 will fill it from `ui.json`; this build reads no file):
`{collection: {"name": str, "accent": [r, g, b], "palette": [4 colors], "scenes": [scene names], "years": [first, last]}}`. Every field is optional.

## 3. Requirements: package and theme

Every requirement is tested in `test/test_ui_engine.py` unless it says otherwise. Section 7 lists the required test names.

- **R1** (ruling 2) `timemachine/ui/__init__.py` holds only a docstring that names the four modules, one line each, and points to `docs/UI.md`. It imports nothing.
- **R2** (ruling 2) Each of the four modules can be imported first in a fresh interpreter. `viz` imports `scenes` inside `show_scenes` and `make_scene`, with a comment saying why. No module does drawing, reads a font or touches hardware at import.
- **R3** (rulings 2, 3) With no overrides, `band()` equals the reference for every collection: the eight in `BANDS` and any other name. For an unknown name that means: hue `seed(name) % 360 / 360`; 0.08 added when it lies strictly between 0.10 and 0.16; the reference's color formulas with Python's `round`; a space before each capital after the first character.
- **R4** (ruling 2) No unknown name gets an accent with a hue between 36.5 and 57.5 degrees (`AMBER` is 41.9). The test uses generated names until all 360 starting hues have been seen.
- **R5** (ruling 2) An override field wins over the table and over derived values, field by field; fields left out, `None` or empty keep their normal value. This holds for known and unknown bands. `name`, `accent` and `palette` act in `band()`, `years` in `year_range()`, `scenes` in `band_scenes()` and `show_scenes()`. Colors given as lists come back as tuples. The mapping and `BANDS` are never changed.
- **R6** (ruling 2) `show_scenes` with a `scenes` override rotates that list by the same rule as the table's. An unknown scene name in an override is not checked here; `make_scene` raises `KeyError`. Checking `ui.json` is build 5's work.
- **R7** (ruling 2) `DISPLAY` loads League Gothic; `TEXT` loads Inter `Bold`, `SemiBold` or `Medium`; `LABEL()` is `TEXT(11, "Bold")`. Fonts load from `timemachine/fonts/`, found from the module's own path, as `controls.py` does with `FONTS_DIR`. The same arguments return the same object. A missing file or weight raises `OSError`; there is no silent fallback.

## 4. Requirements: engine, scenes and records

- **R8** (ruling 3) For the same inputs, the package gives exactly the reference's index frames, `lut565`, `lut888`, `texture()`, `record()`, `to_panel()`, `to_panel_bytes()`, `to_rgb()`, `rgb_to_panel()`, `smooth_rgb()`, `fog()`, `show_scenes()` and `band()`. `fog()` returns its input unchanged for a scene without a `fog` table. `texture`, `record` and `mini_record` may differ by 1 level per channel only when the running Pillow version is not the one stored in the fixture. Everything else must be equal always; R12 has its own rule for curve points.
- **R9** (brief, Determinism) `Rand(1)` gives 270369, 67634689, 2647435461, 307599695 as its first four raw values; a seed of 0 behaves as 1. `show_scenes()` and `make_scene()` give the same result when called twice and when other random streams were used in between.
- **R10** (ruling 4) Every scene returns a uint8 array of shape (128, 160) for `Geom()` and (200, 200) for `Geom.square(200)`. A non-square, off-centre `Geom(96, 72, cx=10)` works too.
- **R11** (ruling 4) `frame()` creates no float array, in any scene, at both sizes above, at t = 0, 1.0 and 7.3 and again at 7.35. Python floats and numpy scalars are allowed, and so is writing into a buffer made in `setup()`. Section 6 gives the method.
- **R12** (rulings 3, 4) `Trails` makes its angle table, `petals * angle`, `inner * angle` and scratch buffers in `setup()`, after the random draws, and fills them with `out=` in the reference's order of operations. Its curve points are equal to the reference's as floats, not only after drawing. `test_parity_trails_sequences__curve_points` compares `_curve(t)` of a fresh `trails` scene with the six curves in the fixture (R29). On the fixture's numpy version the float64 values must be equal (`np.array_equal`). On another version they must agree within 1e-9 pixel, because numpy does not promise the last bit of `sin` and `cos` from one version to the next. The index frames must be equal either way, and the test never skips.
- **R13** (ruling 3) `Trails` depends on the calls made before. Its state rules stay: it restarts 2.5 s back when `t` goes backwards or jumps more than 5 s, and steps in 0.05 s ticks with a 1e-6 tolerance. Both call sequences in section 5 match.
- **R14** (brief, Panel bytes) `to_panel_bytes` gives 40960 bytes for rotation 90 and 270, equal to the big-endian RGB565 of `to_rgb()` turned into portrait order (`np.rot90` by 1 and by 3).
- **R15** (ruling 3) `to_panel` and `rgb_to_panel` stay two functions with their own arithmetic. They round differently and take x and y in a different order; a comment says so. Pure white through `to_panel` gives 246 and 255 in red and blue, and only 255 in green; through `rgb_to_panel` it gives 255 everywhere.
- **R16** (ruling 2) `art()` uses the show's home scene when the date has any non-zero part, else the first scene of the band's list. It is cached by collection, date and scene. The palette is not part of the key, as in the reference; the docstring says so and points to `clear_art()`, which empties the cache.
- **R17** (ruling 2) `neutral_art()` is the swirl scene for `"TimeMachine"` in `NEUTRAL`. `mini_record()` is 16x16 with no label.
- **R18** (ruling 4) Code style, checked in code review: docstrings on modules, classes and public functions; comments say why; no build, brief or requirement IDs in code, only `GZ-D-###`; one statement per line; lines up to 120 wide, 180 at most; no per-pixel Python loop in `frame()`.
- **R19** (ruling 3) Port rules, checked by the parity tests and in code review:
  - The order of random draws in each `setup()` is unchanged. Moving one changes every later value.
  - `int()` cuts toward zero, also for negative values; it is not replaced by `floor` or `//`.
  - `round` in `Trails`' line width is Python's (half to even).
  - float32 and float64 stay where the reference has them. `_Fields`' `f`, `k` and `ph` stay numpy arrays, so their elements stay float64.
  - `phase(a)` is `a * 256 / TAU`, in that order.
  - Tables are never changed in place; frames are slices of them.
  - Only `Tunnel` has a `fog` attribute. `Scene` does not define one, because `fog()` tests for it. `test_parity_digests__fog` covers the table, `fog()` on a tunnel and `fog()` on a swirl (R29).
  - `Sunburst` needs four colors.
  - `record()` keeps its math and its final cast, which cuts instead of rounding.
  - No caching or pre-rotation beyond the reference's (build 4).

## 5. Requirements: fonts, packaging, bench, docs, fixture

- **R20** (ruling 5) The four fonts and two licence texts are byte-identical copies of those in `plans/ui-engine/design/assets/`. `timemachine/fonts/README.md` says: League Gothic is by The League of Moveable Type and Inter by Rasmus Andersson; both are under the SIL Open Font License 1.1, texts in `licenses/`, Latin subset; the older three fonts are not covered by those texts. Tested: each font loads, and its family name is the expected one.
- **R21** (ruling 5) In `setup.py`, `timemachine.ui` is in `packages` and `package_dir`, and the six files are in `package_data["timemachine"]` as `fonts/...`. Tested by reading the `setup()` call with `ast`; every file listed there for fonts exists.
- **R22** (ruling 6) `numpy` is in `install_requires` and in `requirements.txt`, without a version.
- **R23** (ruling 7) `tools/pi_bench.py` runs as `python tools/pi_bench.py [--screen] [--flip] [--rgb | --bgr]` from the repo root, with no install: it puts the repo root first on `sys.path`. All work is in `main(argv=None, scene_seconds=6.0)` behind a `__main__` guard, so importing it prints nothing and touches no hardware. The `timemachine.ui` imports sit inside a function: autopep8, run by the repo's pre-commit settings, can move module-level imports above the path line.
- **R24** (ruling 7) The math part times, per scene, `frame` plus `to_panel_bytes`, 60 frames from t = 3 in steps of 1/20 s; then the record spin frame, 30 turns of 0.1745 rad; then the one-time art of a new show after `clear_art()`. One spin frame is: `record(art, 50, rot, ring=accent)` pasted at (2, -16) on a black 76x66 image, then `to_panel(box, 84, 0)`. The show is `GratefulDead` (5, 8, 1977).
- **R25** (ruling 7) The output ends with `--- paste this back ---` and these lines: `scenes ms: <name>=<n.n> ...`, `record ms: <n.n>   new-show art ms: <n>`; with `--screen` also `push ms: direct=<n.n> stock=<n.n>` and one `<name>: <n.n> fps, worst <n> ms` per scene. On the Mac the math-only run takes under 60 s. Tested in a subprocess.
- **R26** (ruling 7) `--screen` keeps the reference's display setup (pins D24 and D25, 40 MHz, 128x160, rotation 90 or 270 with `--flip`), backlight on pin 19, color order from `--bgr`, `--rgb` or `~/.screen_desc`, direct push through `disp._block(0, 0, 127, 159, data)`, and the 20 fps play of every scene. The hardware libraries are imported only here. The last picture is a frame of the swirl scene sent with `disp.image`. Tested with the harness's fake display plus a `_block` the test adds, and a short `scene_seconds`. The real screen is H1.
- **R27** (ruling 8) `docs/UI.md` covers: what the new UI is, and that nothing uses it yet; the layout of all six builds' modules (GZ-D-022), marking which exist; the bands table and how overrides will work (section 2's mapping, fed by build 5); "Adding a scene" from `SPEC.md` section 6 with this package's names and its three rules; which fonts and licences; how to run `pi_bench` on the Mac and on the Pi, with the service stopped before and started after; how to regenerate the fixture. Checked in code review. One test runs the document's example scene through R10 and R11.
- **R28** (ruling 8) `DEVELOP.md` gets one line pointing to `docs/UI.md`, and `numpy` is added to the venv command on line 47. Without it, the suite fails in a venv made from that page.
- **R29** (brief, Parity) `test/fixtures/ui_engine_golden.npz.xz` is one LZMA stream holding an `.npz` with no pickled objects. It is under 500,000 bytes, which a test checks. Contents:

| Item | Cases |
|---|---|
| Index frames, full arrays | 9 scenes x t = 0, 1.0, 7.3 x `GratefulDead` (5, 8, 1977) and `Osees` (6, 2, 2019); a fresh scene for each |
| `lut565`, `lut888` | both shows x `smooth`, `bands` (0.72), `bands` (0.78), sunburst's six-color `bands` (0.7), `glow` |
| `texture()`, `record(R=50, rot=0.4)` | home-scene art of both shows |
| `record(R=16)` with a ring, `mini_record` | `GratefulDead` |
| `to_panel` | input: the reference's `playing(show, 0.4)`; output at (0, 0) and at x0 = 3, y0 = 1 |
| `Trails` curve points, float64 | `_curve(t)` at t = 0, 7.3 and 1234.5 for `GratefulDead`, at `Geom()` and `Geom.square(200)`: 6 x 120 x 2 values, 11,520 bytes |
| `band()` | the eight known bands; `Osees`, `LittleFeat` (hue 46 of 360, moved away from amber), `TheStringCheeseIncident` |
| `show_scenes()` | the same eleven names, three dates each |
| SHA-256 of bytes | per scene and show: the (200, 200) frame at t = 7.3, `to_panel_bytes` at 90 and 270, a frame with `track=3`; `to_rgb` with y0 = 1, x0 = 3; per show, at t = 1.0 and as float32: `smooth_rgb()` and `fog(scene, smooth_rgb())` for `tunnel` and for `swirl` (the pass-through case), and the `Tunnel.fog` table at both sizes; `rgb_to_panel` of the `playing` screen with y0 = 1, x0 = 3; `neutral_art()`; every `Trails` frame of one scene called at 0, 1.0, 7.3 and of one called at 7.3, 7.35, 7.4, 7.6, 2.0, 30.0 |
| Versions | Python, numpy and Pillow used |

  The offset is (3, 1) because the record's own offset (84, 0) is a multiple of 4 and would hide a wrong or swapped offset. Index frames are stored as differences along each row (uint8, wrapping) and read back with `np.cumsum(..., axis=-1, dtype=np.uint8)`. Band values, scene lists, digests and versions are one JSON text stored as a uint8 array; a separate array for each would cost space.
- **R30** (brief, Parity) `make_ui_engine_golden.py` builds that file from `gizz_viz` and `gizz_ui` alone. It does not import `timemachine`, so the package cannot grade itself, nor `render_all`, which writes pictures when imported. It writes no bytecode into the design folder. Running it again gives the same arrays. Command, from the repo root: `~/.venvs/gizzstream/bin/python test/fixtures/make_ui_engine_golden.py`.
- **R31** (brief, Parity) The tests read the fixture only, never `plans/`. A parity failure names the scene, show and time, and the stored and running versions.
- **R32** (brief, The design package) `plans/ui-engine/design/` is committed unedited. No formatter or whitespace fixer runs on it. Its largest file is 489,385 bytes and Close's limit is 512,000, so no size exemption is needed.

## 6. How float allocation is checked (R11)

The test puts a spy in two places while one `frame()` runs:
- **On the scene's data.** After `setup()`, the scene's arrays and its `Geom`'s arrays are viewed as an `ndarray` subclass. It records each new float array made from them: by a ufunc or operator without `out=`, by picking elements with an index array, or by a method such as `astype`, `copy` or `take`.
- **On the module name `np`** in `scenes` and `viz`. It records float arrays returned by numpy functions that start from nothing, such as `linspace` or `zeros`.

Each spied frame must also equal a plain frame, so the spy itself changes nothing.

The check is shown to be able to fail. The test file holds small broken scenes that the spy must catch: an operator on a float table, `astype(float32)`, `np.zeros`, an index into a float table, `np.where` with a float, and a `Trails`-like `np.linspace`. `REPORT.md` also gives the result of running the spy once on the reference's own `Trails`.

Trade-off: memory tracing (`tracemalloc`) sees sizes, not types, and `kaleido`'s integer index arrays are as large as float ones. Reading the source would miss a float made by an operator.

Limit: a float array made inside Pillow or inside a numpy function from plain Python numbers is not seen. Code review covers that.

## 7. Required tests

Each key needs at least one passing test in `test/test_ui_engine.py` named exactly `test_<key>` or `test_<key>__<detail>`. Other tests may have any name. No test is skipped or marked `xfail`, uses the network, or writes outside `tmp_path`.

| Key | Shows |
|---|---|
| `parity_frames` | R8: the 54 index frames |
| `parity_trails_sequences` | R13: both call sequences; R12: the curve points, in `..__curve_points` |
| `parity_luts` | R8: both tables, every style |
| `parity_texture`, `parity_record` | R8, with the tolerance rule |
| `parity_to_panel` | R8, R15: with and without an offset |
| `parity_band`, `parity_show_scenes` | R3, R8 |
| `parity_digests` | R8, R17: the SHA-256 cases; R19: `smooth_rgb()` and `fog()`, in `..__fog` |
| `fixture_size` | R29 |
| `rand_known_values`, `deterministic` | R9 |
| `scene_shapes` | R10 |
| `no_float_allocation`, `float_spy_catches` | R11, section 6 |
| `panel_bytes` | R14 |
| `overrides_win`, `unknown_hue_avoids_amber`, `known_names_from_table` | R4-R6 |
| `fonts_load` | R7, R20 |
| `packaging` | R21, R22 |
| `import_order` | R2 |
| `art_cache` | R16 |
| `pi_bench_imports`, `pi_bench_math_only`, `pi_bench_screen_on_fakes` | R23-R26 |
| `docs_example_scene` | R27 |

**Edge cases to include**: `Rand(0)`; `integers` and `choice` at both ends; a one-letter and an all-lower-case collection; an override for an unknown band with only `accent`; an empty `scenes` list; `art()` with date (0, 0, 0); `Trails` asked for the same `t` twice.

The two names ending in `__curve_points` and `__fog` are required as well. V1 looks only for the keys, so the code review confirms these two.

**Owner checks**, after Close pushes `build/ui-engine` and before the merge. They are human checks in `validation/plan.json`; the owner types `record ui-engine H1 pass` (or `fail`) and the same for `H2`. The commands are the brief's and go into `REPORT.md` in full: H1 (pi_bench with `--screen`; paste the block into the design thread) and H2 (back to `main`, classic screen as before).

**Only the Pi can settle**: real color order and tearing (H1), frame rates (build 4 uses them), and that the engine runs on the Pi's own numpy and Pillow.

## 8. Evidence behind the design

Run by the architect on the Mac test venv (Python 3.13, numpy 2.5.5, Pillow 13.0.0), in the scratchpad, against the reference:
- **Trails with reused buffers is bit-identical.** 24,000 curves (60 seeds, both sizes, random times up to 4000 s) had no differing float. Frames matched for 8 seeds at both sizes over a seven-call sequence with a rewind and a jump.
- **The spy works.** It finds nothing in the other eight reference scenes or in the changed `Trails`, 3,120 float arrays in the reference's `Trails` over three calls, and it caught all eight broken scenes tried.
- **The stored curves catch what pixels do not.** Adding the two cosine terms first, or multiplying by `R` before the cosine, moved points by up to 2.8e-14 pixel: all 6 curves differed, and none of 18 frames did.
- **The fixture fits.** A file with every case in R29, 122 digests included, is 489,604 bytes; 479,600 of them without the curves. Curves for both shows would make it 496,140, so only one show has them. Reading it back gives the reference's frames and curves exactly, and row differences also return random uint8 data unchanged. If the real file comes out over 500,000, store `kaleido` and `nonagon` frames plain and the rest as differences along rows and columns: that saved 22,276 bytes on the frames, tables and images.
- **Wrong versions of `fog()` are caught.** Multiplying by `fog` itself, 0.27 for 0.26, 0.21 for 0.20, and no fog at all each change the digest. `fog()` changes 1,372 pixels of a full-screen tunnel and returns a swirl's array itself.
- **The amber band is clear.** Over all 360 starting hues, no accent falls between 36.5 and 57.5 degrees. `LittleFeat` starts at 46 and ends at an accent hue of 74.8.

## 9. Decisions beyond the brief (for the owner)

One item goes on the approval card, because it goes past the brief's wording:

1. **`DEVELOP.md` gets two edits, not one** (R28). Ruling 8 says it gets one line pointing to `docs/UI.md`. The spec also adds the word `numpy` to the venv command on line 47, because a test venv made from that page could not run the new tests without it.
   - Recommendation and default: make both edits.
   - Otherwise: only the pointer line; whoever makes a new venv must then install numpy by hand.

Nothing else is open at behaviour level. Nothing the box shows, does or saves changes in this build, and the brief settles what the bench prints. The details decided are D-1 onward in `AMENDMENTS.md`.

## 10. Out of scope (each absent from the diff)

- Any change to an existing module in `timemachine/`, or an import of `timemachine.ui` from one.
- Any change to `timemachine/fonts/__init__.py` or the three fonts already there.
- The option `UI`, `~/.gizzstream/ui.json`, or any code that reads or checks it (build 5).
- `input.py`, `text.py`, `screens.py`, `display.py`, `render.py`, `app.py`, `settings.py`, `adapters.py`, `menus.py`.
- Porting `playing`, `zoomed_record`, `scene_for`, `scene_frame` or any other screen code from `gizz_ui.py`.
- Performance work on the render path: pre-rotated tables, more caches (build 4).
- A new scene, color, band or font.
- `test/conftest.py`, `tox.ini`, `.gitignore`, `.pre-commit-config.yaml`, `requirements.lock.txt`, `docs/Trixie Setup.md`.
- Any edit to `plans/ui-engine/design/`.
- `plans/.DS_Store`. It is a macOS file outside this build's folder; Close leaves it untracked. No agent deletes it.

## 11. Assumptions and risks

- The fixture is made and checked on the Mac (GZ-D-003). Another processor's `sin` or `cos` could round a table entry differently, so the parity tests are not promised to pass on the Pi. H1 is the check there.
- `trails` frames go through Pillow too. The brief asks for exact index frames, so a Pillow release that changes its line or affine drawing fails the parity test. The failure message gives both versions; the answer then is to look at the difference, and regenerate only if it is Pillow's.
- `~/tm-env` uses the system's packages, so apt's `python3-numpy` meets the new requirement. H1 needs no install step on the Pi.
- The three Inter files seem to lack the minus sign U+2212, which the reference uses on the Playing screen's seek chip. Nothing here draws it; the `ui-screens` build must deal with it.

## 12. Validation plan (`validation/plan.json`)

- **V1** (agent-run, no server): `v1-ui-engine-tests-pass.py` runs all of `test/` and judges the JUnit XML. It holds only if pytest exits 0, nothing fails, errors or is skipped (`xfail` counts as skipped), no test tries to use the network (`no_network.py` blocks and records it), and each of section 7's 27 keys has a passing test in `test/test_ui_engine.py`. It reads names and results only; whether a test proves its name is for the code review.
- Before the build V1 fails with `V1: no test from test/test_ui_engine.py passed`. It took 16.7 and 21.6 s there, on a busy Mac (3 s of processor time). pytest gets 120 s and the check 150 s, under Close's 180 s.
- V1's planted pass, `v1-planted-pass.xml`, is `synthetic`: `test/test_ui_engine.py` has no output at the base. It is a real pytest run of 3b872b0's harness tests plus stub tests with the required names, with `hostname` set to `localhost`.
- The tests get a temporary `HOME` and a short environment, which programs they start inherit. The network block covers the pytest process, not those programs.
- **H1, H2** (human checks: owner, on the box, after Close has pushed `build/ui-engine` and before the merge): the brief's two checks with their steps. Recorded with `record ui-engine H1 pass|fail` and `record ui-engine H2 pass|fail`. H1 says that `trails` has no blue, so a correct picture is not failed: its palette runs black, dark red, red, cream, white, and no pixel of it was blue in 12 frames over 6 s, while the other eight scenes showed red, cream and blue.

</CRITICAL>
