# Brief: ui-screens

size: standard
build-type: feature
prompt-token-budget: 60M

## Why

Third of six builds for the UI redesign (GZ-D-021). Builds 1 and 2 added the art engine and
the input model. This build adds every screen of Vesper's spec (section 5) as pure drawing
functions in `timemachine/ui/`, checked against the 46 reference screens and the animation
strips in the design package. Nothing is wired to the hardware yet (builds 4 and 5 do that),
so the box looks the same after this build. The reference renderer `gizz_ui.py` is the source
of truth for pixels (GZ-D-025).

## Facts about the repo (checked 2026-12-14 at `main` = b61ccae, after builds 1, 2 and `updater`)

- `timemachine/ui/` holds `theme.py` (colors, `NEUTRAL`, `band(collection, overrides=None)`,
  `year_range`, fonts via `DISPLAY`/`TEXT`/`LABEL`, `fmt_date`), `viz.py` (engine core,
  `W, H = 160, 128`, and `to_panel(im, x0=0, y0=0)`: the panel conversion the parity tests
  use), `scenes.py`, `records.py` (`art`, `clear_art`, `neutral_art`, `record`, `mini_record`)
  and `input.py`. Fonts are in `timemachine/fonts/` (`theme.FONTS_DIR`).
- Build 1's parity tests use a stored golden file (`test/fixtures/ui_engine_golden.npz.xz`,
  made by `test/fixtures/make_ui_engine_golden.py`). This build compares against the
  reference PNGs instead.
- The design package is at `plans/ui-engine/design/`: `gizz_ui.py` (screens),
  `render_all.py` (the worst-case sample data and the exact calls that made each reference),
  `reference/screens/*.png` (46, 160x128, panel-converted with `to_panel`) and
  `reference/anim/*-strip.png` (A1, A2, A3, A12, A13, A14; frames stacked vertically).
- `test/conftest.py` saves each test's final screen when `GIZZ_SCREENSHOTS` is set.

- Checked 2026-12-14 on Linux (Pillow 13.0.0, numpy 2.5.3): `render_all.py` reproduces all 46
  reference screens with a mean difference of exactly 0, and renders all of them in about
  0.4 s; the strip frames take under 1 s in total. So any difference on the Mac comes from
  its FreeType build, and the parity tests are cheap enough to run every time.
- Workspace docs that this build makes stale: `docs/UI.md:31-32` (`text.py`, `screens.py`
  "not yet"), `docs/CODEMAP.md:38-44` (the `timemachine/ui/` count and list), `:75-85`
  (the test list and `fixtures/`), `:87-89` (the tools list), `docs/CONTEXT.md:54`
  ("Only its art engine and input model exist"), `docs/ARCHITECTURE.md:117-125`.

A line number that has moved is a fact to correct, not a stop.

## Rulings (settled; not memo choices)

1. **Modules.** `timemachine/ui/text.py`: layout helpers from `gizz_ui.py` (`fit`, `wrap`,
   `shrink`, `label`, `chip`), `clean_track` (GZ-D-015), and `tape_row` with its `SOURCES`
   table. `timemachine/ui/screens.py`: every screen function in `gizz_ui.py`: `boot`,
   `switching`, `collecting`, `dial` (with the reels), `travel`, `travel_years`, `landing`,
   `playing_ui`, `playing`, `scene_for`, `scene_frame`, `ambient`, `opening`, `closing`,
   `hold_bar`, `main_menu`, `list_menu`, `confirm`, `info`, `notice`, `tape_list`, and their
   private helpers. `zoomed_record` goes into `records.py` beside `record`.
2. **Typed inputs.** The reference passes plain dicts (`s["collection"]`, `s["date"]`, ...).
   The package uses small frozen dataclasses instead: `ShowView` (collection, date, venue,
   track, n, N, frac, sbd, flac, room, offline, tapes, year_text) and `RowView` (text, value,
   kind: item/muted/searching/back as in the reference's `list_menu`, default item;
   collection, palette, scene; `main_menu`'s (title, subtitle) pairs become text and value), defined in `screens.py`
   with docstrings. Screens never read the archive, the player or the clock; the app
   (build 5) fills these views. Time and rotation are arguments, as in the reference.
3. **Pixel parity.** Each screen returns the same RGB image as the reference for the same
   inputs. Tests compare `to_panel(screen)` with the reference PNGs: mean absolute
   difference under 2/255 per channel (SPEC section 9), and the build reports the largest
   per-screen difference. If FreeType on the Mac renders text differently enough to fail,
   the build regenerates the references on the Mac with `render_all.py`, reviews the diff
   image for each changed file, and says so in REPORT; it never loosens the threshold.
4. **References in the test tree.** Copy `reference/screens/` and `reference/anim/` into
   `test/reference/ui/` so tests don't depend on `plans/`. Port the sample data and the exact
   calls from `render_all.py` into `test/ui_samples.py` (one entry per reference, same name).
   The strips are checked frame by frame using the same frame sequences `render_all.py` used.
5. **A render tool for contributors.** `tools/render_screens.py` (from `render_all.py`)
   renders every screen and strip from `timemachine.ui` and `test/ui_samples.py` into a
   folder (`--out`, default `./ui-renders/`), plus a 3x contact sheet. No GIFs or MP4s, and
   it never writes into `test/` unless given `--update-references`.
6. **Behaviour in drawing code stays as specified.** Overflow rules (GZ-D-009), date format
   `MAY 8 1977` (GZ-D-008), the hold bar layout (R4), chips and icons (section 2), the reel
   layout and roll (GZ-D-019), stopped and ended dimming (S07). No marquee scrolling.
7. **Cleaner titles than the reference (owner request, 2026-12-13).** `clean_track` keeps
   every GZ-D-015 rule and also strips, before the GZ-D-015 rules run: a trailing audio file
   extension (`.mp3`, `.flac`, `.ogg`, `.shn`, `.wav`); any URL (`http...`, `www....`); and a
   leading filename-style prefix made of a name glued to a date and a track token, with its
   separator (seen on the box: `KingGizzard2022-10-05t00 - pre show.mp3` must give
   `Pre show`, first letter capitalised only when the whole title was lower case). Ordinary
   titles, parentheses (`(encore)`), segues and `Set Break` are untouched. These rules
   change no reference screen; if one would, the reference wins and REPORT says why.
   The Tapes list still shows taper and source names on purpose (S08).
8. Code quality as in build 1. Each screen function's docstring names its spec state (for
   example `S06 Playing`) and its reference PNG.
9. Out of scope: rendering loops, frame timing, caches, pushing to the panel (build 4);
   choosing which screen to show (builds 5 and 6). No existing module imports `screens.py`
   yet. No other behaviour changes.

## Owner setup before the build

None.

## Work (paths the build may touch)

release: timemachine/ui/text.py
release: timemachine/ui/screens.py
release: timemachine/ui/records.py
release: tools/render_screens.py
release: docs/UI.md
release: docs/CODEMAP.md
release: docs/CONTEXT.md
release: docs/ARCHITECTURE.md
release: test/
Ungated: none
test-file: test/test_ui_screens.py

`docs/UI.md` gets a "Screens" section: the list of states and their functions, the view
dataclasses, and how to regenerate and review the references with
`tools/render_screens.py`; its module table marks `text.py` and `screens.py` as existing.
`docs/CODEMAP.md`: add `text.py` and `screens.py` to the `timemachine/ui/` list (count 8),
`test_ui_screens.py`, `ui_samples.py` and `reference/ui/` to the test list, and
`render_screens.py` to tools (count 2). `docs/CONTEXT.md:54`: the new screen now has its
art engine, input model and screens; the renderer, app and menus are next.
`docs/ARCHITECTURE.md` UI section: one line that screens are pure functions of view
dataclasses (no archive, player or clock reads) checked against the reference PNGs.

## Validation

- Agent-run: pytest over `test/` with the existing harness, read from JUnit XML (as in
  `plans/sonos/validation/`), passing only if the new `test/test_ui_screens.py` tests ran and
  nothing failed. Before the build the check fails (no test file), so it carries a planted
  pass. Cover at least:
  - All 46 reference screens within the parity threshold, one test per screen, named after
    the reference.
  - Every frame of the six animation strips within the threshold.
  - `clean_track`: `03 Chilly Water` gives `Chilly Water`; `25 or 6 to 4` unchanged;
    `d1t03 Sugaree` gives `Sugaree`; a number equal to the track position is stripped;
    empty, `Audio Track`, `Track`, `Untitled` give `Track n`; `Set Break` and segues kept;
    `KingGizzard2022-10-05t00 - pre show.mp3` gives `Pre show`; `gd77-05-08d1t02 Sugaree.flac`
    gives `Sugaree`; a title holding a URL loses the URL; `Dark Star (encore)` unchanged.
  - `tape_row` for each source token and the fallback `RECORDING`.
  - Overflow: a 200-character venue truncates with `…` on Playing and wraps to 2 lines on
    the Dial; a 30-character Sonos room drops to size 10 then truncates; nothing is drawn
    outside 160x128.
  - `travel_years` eases from the start year to the target in 20 frames and holds.
- No owner-run checks: nothing on the box changes.

## Brief's list (answer each in REPORT.md, in this order)

1. The list of screen functions and view dataclasses as built.
2. The largest parity difference per screen and per strip, and whether any reference was
   regenerated (with the reason).
3. Every place the port differs from `gizz_ui.py`, and why.
4. Wall time of `test_ui_screens.py` on the Mac.
5. The command to regenerate references and review the diff.
