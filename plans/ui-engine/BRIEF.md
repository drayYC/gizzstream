# Brief: ui-engine

size: standard
build-type: feature
prompt-token-budget: 50M

## Why

The UI redesign (Vesper's final spec, 2026-12-13) replaces the stock screen with a black,
band-colored design and generative art: every show gets its own record, and the art can fill
the screen. It lands as six builds (GZ-D-021, `plans/ui-engine/design/` is the design
package). This first build adds the foundation that every later build draws with: the
`timemachine/ui/` package with the palette, bands, fonts, the art engine (nine scenes), record
art, and panel dithering, plus `tools/pi_bench.py` to time it on the real Pi. Nothing the box
shows changes in this build.

## Facts about the repo (read at `main` = 3b872b0)

- There is no `timemachine/ui/` package. `setup.py` lists packages `timemachine`,
  `timemachine.fonts`, `timemachine.metadata` and names each font in `package_data`.
- Fonts live in `timemachine/fonts/` (`ariallgt.ttf`, `DejaVuSansMono-Bold.ttf`,
  `FreeMono.ttf`, `__init__.py`) and are loaded with
  `pkg_resources.resource_filename("timemachine.fonts", ...)` (`controls.py:814-819`).
- numpy is not in `requirements.txt` or `setup.py`. On the Pi it is installed from apt as
  `python3-numpy` (`docs/Trixie Setup.md:48`); `~/tm-env` uses system site packages.
- The test harness (`test/conftest.py`) fakes `board`, `digitalio`, `adafruit_rgb_display`,
  `gpiozero` and `mpv` before any `timemachine` import. Tests run with
  `~/.venvs/gizzstream/bin/python -m pytest` from the repo root (GZ-D-003).
- The screen is 160x128 after rotation 90 (270 when `upside_down`). The display is
  `st7735.ST7735R(..., width=128, height=160)`; the panel's own order is portrait.
- Licence: the repo is GPL-3.0 (`LICENSE`).

## The design package (owner places it before the build)

`plans/ui-engine/design/` holds Vesper's package without `review/`: `SPEC.md`, `gizz_ui.py`,
`gizz_viz.py`, `render_all.py`, `tools/pi_bench.py`, `assets/fonts/` (League Gothic Regular
TTF, Inter Bold/SemiBold/Medium OTF), `assets/licenses/` (SIL OFL 1.1 for both),
`reference/screens/*.png` (46), `reference/anim/*-strip.png` (6). No file is over 490 KB.
The build commits it as is (it is the reference for all six builds, GZ-D-025) and does not
edit it. Read `SPEC.md` sections 2, 6 and 8 and `gizz_viz.py` in full before planning.

## Rulings (settled; not memo choices)

1. Adopted for the whole redesign: GZ-D-006 to GZ-D-020 as written in SPEC section 10, and
   GZ-D-021 to GZ-D-025 (listed at the end of this brief).
2. New package `timemachine/ui/` (GZ-D-022). This build creates:
   - `__init__.py`: a short docstring naming the modules and pointing to `docs/UI.md`.
   - `theme.py`: the palette tokens (BLACK, INK, MUTE, FAINT, OFF, AMBER), `fmt_date`,
     the bands table (`BANDS`: screen name, accent, 4-color record palette, year range),
     `NEUTRAL`, `band(collection)` (unknown bands: name-derived accent and palette, CamelCase
     split name, exactly as `gizz_ui.band`), and the font loader (`DISPLAY(size)`,
     `TEXT(size, weight)`, `LABEL()`), cached, loading from `timemachine/fonts/`.
     `band()` takes an optional overrides mapping (screen name, accent, palette, scenes, year
     range per collection) that wins over the built-in table; build 5 feeds it from
     `ui.json`. With no overrides, results equal the reference exactly.
   - `viz.py`: the engine core from `gizz_viz.py`: `seed`, `Rand`, `bayer_map`,
     `quantize565`, `Palette`, `Geom`, `Scene` base class, `show_scenes`, `make_scene`,
     `to_rgb`, `to_panel_bytes`, `smooth_rgb`, `texture`, `rgb_to_panel`, `fog`, and
     `to_panel(im, x0, y0)` from `gizz_ui.py`.
   - `scenes.py`: the nine scenes (`swirl`, `sunburst`, `plasma`, `oil`, `kaleido`,
     `nonagon`, `ripple`, `tunnel`, `trails`), `SCENES`, `GENERAL`, `BAND_SCENES`.
   - `records.py`: `art()` (cached record texture per collection, date, scene),
     `neutral_art()`, `record()`, `mini_record()` from `gizz_ui.py`.
3. **Pixel-exact port.** For the same inputs, the package returns the same arrays and images
   as the reference modules: scene index frames, `Palette.lut565`/`lut888`, `texture()`,
   `record()`, `to_panel()`, `to_panel_bytes()` and `band()`. Code may be restructured,
   renamed internally, typed and documented, but not "improved" in a way that changes a pixel.
   Performance work on the render path (pre-rotated tables, caches) belongs to build 4.
4. **Code quality for sharing** (SPEC section 9): module and class docstrings, comments that
   say why (no build or brief IDs in comments except durable `GZ-D-###` IDs), no per-pixel
   Python loops in a scene's `frame()`, no float array allocation in `frame()`, and every
   scene works for any `Geom` (full screen and the square texture). The reference's one-line
   compound statements are expanded to normal style. PEP 8, with the repo's pre-commit
   settings (autopep8, max line length 180; aim for 120).
5. **Fonts and licences.** Copy the four font files into `timemachine/fonts/` and the two
   OFL texts into `timemachine/fonts/licenses/`. Add all six to `setup.py` `package_data`,
   and add `timemachine.ui` to `packages` (and `package_dir`). A short
   `timemachine/fonts/README.md` says which fonts are OFL and where they came from (League
   Gothic: The League of Moveable Type; Inter: Rasmus Andersson), Latin subset.
6. **numpy** is added to `requirements.txt` and `setup.py` `install_requires`, unpinned.
7. **`tools/pi_bench.py`** is ported from the package to import `timemachine.ui` instead of
   `gizz_ui`/`gizz_viz`. It keeps its flags (`--screen`, `--flip`, `--rgb`, `--bgr`) and its
   "paste this back" block. Where the reference uses screens that don't exist yet
   (`ui.playing`), it times the record spin frame with `records.record()` on the 76x66 spin
   box instead, and its final still is a scene frame. It must run on the Pi as
   `~/tm-env/bin/python tools/pi_bench.py --screen` from the repo root with the
   timemachine service stopped, and on the Mac without `--screen`.
8. **Docs.** New `docs/UI.md`: what the new UI is, the package layout (all six builds'
   modules, marking which exist yet), the bands table and how per-band overrides will work,
   "Adding a scene" lifted from SPEC section 6, fonts and licences, and how to run
   `tools/pi_bench.py`. `DEVELOP.md` gets one line pointing to it.
9. Nothing outside `timemachine/ui/`, `timemachine/fonts/`, `tools/`, `docs/UI.md`,
   `DEVELOP.md`, `setup.py`, `requirements.txt`, `test/` and `plans/ui-engine/` changes.
   No existing module imports `timemachine.ui` yet. No other behaviour changes.

## Owner setup before the build

1. Put the design package in place (on the Mac):
   `mkdir -p ~/dev/gizzstream/plans/ui-engine/design && rsync -a --exclude review/ ~/dev/gizzstream-ui-final/ ~/dev/gizzstream/plans/ui-engine/design/`
2. `~/.venvs/gizzstream/bin/pip install numpy` (test venv on the Mac).

## Work (paths the build may touch)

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

`plans/ui-engine/design/` is committed with the build's bookkeeping. If Close's size guard
trips on any file there, the spec carries `size-ok: plans/ui-engine/design/`.

## Validation

- Agent-run: pytest over `test/` with the existing harness, read from JUnit XML (as in
  `plans/sonos/validation/`), passing only if the new `test/test_ui_engine.py` tests ran and
  nothing failed. Before the build the check fails (no test file), so it carries a planted
  pass. Cover at least:
  - **Parity with the reference.** Golden data generated during the build from
    `plans/ui-engine/design/gizz_viz.py` and `gizz_ui.py` and committed as a compressed
    fixture under `test/fixtures/` (under 512 KB): for every scene, the index frame at
    t = 0, 1.0 and 7.3 s for `GratefulDead` 1977-05-08 and for the unknown band `Osees`
    2019-06-02; `lut565` for each palette style; `texture()` and `record()` (R 50, rot 0.4)
    for two shows; `to_panel()` on a reference screen with and without an offset;
    `band()` for every known band and three unknown names. The package must match exactly
    (index frames, lut, bytes), or within 1 level per channel for resampled images
    (`texture`, `record`) if Pillow versions differ. The test reads only the fixture, not the
    design folder.
  - **Determinism.** `show_scenes()` and `make_scene()` give the same result twice and across
    a fresh `Rand`; `Rand` matches known first values for a fixed seed.
  - **Every scene** returns a `uint8` array of shape `(128, 160)` for `Geom()` and
    `(200, 200)` for `Geom.square(200)`, and `frame()` does not allocate float arrays
    (check with a numpy allocation spy or by asserting array dtypes created in `frame()`;
    the build picks the method and says so).
  - **Panel bytes.** `to_panel_bytes(rotation=90)` and `270` are 40960 bytes and equal the
    big-endian RGB565 of `to_rgb()` rotated into portrait order.
  - **Bands.** Overrides win over the table; an unknown band's accent hue never falls in the
    amber band the reference nudges away from; known bands keep their table screen names
    (`King Gizzard`, not a CamelCase split).
  - **Fonts.** Each of the four new fonts loads through the theme loader from the package.
  - **pi_bench** imports and its math-only path runs to the "paste this back" block in
    under 60 s on the Mac (`--screen` is not run on the Mac).
- Owner-run (human) checks on the box, after deploying the build branch to the Pi:
  `ssh drayensor@timemachine1.local`, then
  `cd ~/gizzstream && git fetch && git checkout build/ui-engine && sudo systemctl stop timemachine && ~/tm-env/bin/python tools/pi_bench.py --screen`
  - H1: pi_bench finishes on unit 1 and every scene plays on the screen with correct colors
    and no visible tearing. The owner pastes the "paste this back" block into the design
    thread (it sets frame rates and scene lists in build 4).
  - H2: after `git checkout main && sudo systemctl start timemachine`, the box starts and
    plays a show with the classic screen exactly as before.

## Brief's list (answer each in REPORT.md, in this order)

1. The module map of `timemachine/ui/` as built, with one line per public name.
2. Every place the port differs from the reference code, and why; confirm no pixel changed.
3. How the parity fixture was generated, its size, and the command to regenerate it.
4. Mac timings from `tools/pi_bench.py` (math only), per scene.
5. How `frame()` was checked for float allocation.
6. Exact Pi commands to deploy this build, run pi_bench, and return to `main` afterwards.

## Rulings carried for the whole redesign (from `plans/ui-redesign/BUILD-ORDER.md`)

- GZ-D-021: the redesign lands as six builds: ui-engine, ui-input, ui-screens, ui-render,
  ui-app, ui-menus.
- GZ-D-022: the new UI lives in `timemachine/ui/` (module names above; later builds add
  `input.py`, `text.py`, `screens.py`, `display.py`, `render.py`, `app.py`, `settings.py`,
  `adapters.py`, `menus.py`). The nine scenes share `scenes.py`.
- GZ-D-023: the classic screen stays, chosen by option `UI` (`"classic"` or `"gizz"`);
  default classic until build 6.
- GZ-D-024: new-UI settings and state live in `~/.gizzstream/ui.json`.
- GZ-D-025: the design package is committed at `plans/ui-engine/design/` and is the
  reference for all six builds; reference code wins for pixels, the spec for behaviour.
