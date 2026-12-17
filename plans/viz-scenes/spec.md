---
brief: plans/viz-scenes/BRIEF.md
briefSha256: 176d35d273759fd833e229ceddba88fcede78a32fd94a71081ef9470e91cd4c8
validationSha256: 7e5722f110ef2d4edd0b91d04d58dde0eb7c6266fa3b2a30187cd694f873c9bc
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: viz-scenes

size: standard
build-type: feature

release: timemachine/ui/
release: plans/viz-scenes/design/
release: setup.py
release: tools/pi_bench.py
release: tools/render_screens.py
release: docs/
release: README.md
release: agents/IMPLEMENTATION.md
release: test/
size-ok: test/reference/ui/anim/A13-opening-strip.png
Ungated: none

test-file: test/test_viz_scenes.py

Close limit: expected to exceed; Close cites the validator's run (R5).

The memo (`MEMO.md`, answered "as recommended") settles choice 1a and the wording of H2, H3 and H4.
Decisions D-545 on and the GZ-D-030..042 map are in `AMENDMENTS.md`. Plan: `PLAN.md`. After-merge checks: none.
"Reference" below means `plans/viz-scenes/design/`: its code wins for pixels, `SPEC-VIZ.md` for behaviour.
"Ruling n" is the brief's. Choices neither settles are route-backs RB1-RB7, with defaults.

## TLDR
- 19 new scenes join the nine shipped ones (which keep every pixel); new lists for five bands and `GENERAL`.
- Colors: OKLab styles in `viz.py`; new Billy Strings and Panic looks; era palettes for the Dead and Gizz through one
  function, `theme.show_colors`, used by the record and the ambient scene.
- A show's home scene is never one of the ten in `NOT_HOME`; `scenes.next_scene` picks what ambient melts to.
- The controller asks `ui-prebuild` to make and warm the next scene, keeps posting the scene on screen meanwhile, and
  posts the melt once the new one is ready. No render frame pays for a new scene's first frame at a melt.
- `ui/artpack.py` reads the owner's art and the built-in drawings (read only) for `roses`, `flash` and `dvd`.

## Architecture

```text
Controller (ui-app)                        Builder (ui-prebuild)             Renderer (ui-renderer)
track change / 180 s
  next_scene, other_scene -> name
  warm_for(view, step, name) --queue-----> SceneWarm.build(): make scene,
  keeps posting Ambient(shown step,          frame(0.0); finished set
    shown scene) about once a second  --------------------------------------> same key: scene runs on
  holder.ready, 1.0 s since last melt
  posts Ambient(new step, name, warm) --------------------------------------> _live: warm.take(); 20-frame melt
```

| Decision | Chosen | Not chosen, and why |
|---|---|---|
| Who decides a melt may start | the controller, by polling `holder.ready` at its tick | the renderer waiting for it: `render.py` would change, and a blocked `start()` is the hitch itself |
| Warm thread | the existing `ui-prebuild` builder | a new thread: a second CPU user beside the render thread on a small board, and one more thing to stop |
| Shown and wanted | two sets of fields in the controller | one step number: `_post_play` reposts once a second and would start the melt early |
| Era colors | one function both callers use | a palette passed by each caller: the record and the scene could disagree, and Opening would jump |

Scene ownership: the builder thread owns a new scene until it sets `finished`; from then on only the render thread
touches it, through `take()`, which gives it out once. The controller never calls a method of a scene.

## Delta

### Added
- `timemachine/ui/scenes.py`: helpers `_Drift`, `_Glow`, `_Points`, `_Roto`, `_Wallpaper`; classes (scene name)
  `Liquid`, `Milk`, `Scope`, `Stars`, `Fire`, `Drip`, `Storm`, `Aurora`, `Dvd`, `Lino`, `Rings`, `Scales`, `Fuzz`,
  `TieDye`, `Roses`, `Flash`, `Strings`, `Infinity`, `Fuse`; `DEEP`, `BAND_DEEP`, `NOT_HOME`, `CUES`, `cue_for`,
  `cue_words`, `next_scene`, `other_scene`.
- `timemachine/ui/viz.py`: the OKLab functions (`to_oklab`, `from_oklab`, `hue_chroma`, `lum`, and the ramp helpers
  the styles need), styles `flow`, `flats`, `heat`, `glow`, `tints`, `two_layer`.
- `timemachine/ui/theme.py`: `ERAS`, `show_colors`.
- `timemachine/ui/artpack.py` (new): pack format 1, read only.
- `timemachine/ui/art/<Collection>/` (new): byte copies of the 27 files in `design/art/`; no `__init__.py`.
- `timemachine/ui/prebuild.py`: class `SceneWarm`. `timemachine/ui/app.py`: method `App.warm_scene`.
- `test/test_viz_scenes.py`. `plans/viz-scenes/design/` is committed as delivered.

### Modified
- `timemachine/ui/scenes.py`: `GENERAL`, `BAND_SCENES`, `SCENES`; the module docstring's count. No shipped class.
- `timemachine/ui/viz.py`: `Scene.__init__` and `make_scene` (collection), `show_scenes` (home rule).
- `timemachine/ui/theme.py`: the Billy Strings and Widespread Panic rows of `BANDS`.
- `timemachine/ui/records.py` (`art`), `timemachine/ui/screens.py` (`scene_for`): colors from `show_colors`.
- `timemachine/ui/settings.py`: `BAND_FIELDS`, `_checked_field`, the `validate_bands` docstring.
- `timemachine/ui/anim.py`: `Ambient`, `warmed_scene`, `_live`. Nothing else in the file.
- `timemachine/ui/app.py`: `warm_for=self.warm_scene` in the `Controller(...)` call.
- `timemachine/ui/states.py`: imports, `__init__` (keyword `warm_for=None` and the `_amb_*` fields), `_enter`,
  `_post_play` (its `Ambient` line only), `_show_state` (its ambient branch only), `_open_ambient`, `_post_ambient`,
  `_step_ambient`.
- `setup.py`: `package_data` gains the `ui/art` PNG files and `pack.json` files, as literals.
- `docs/UI.md`, `docs/CODEMAP.md`, `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `agents/IMPLEMENTATION.md`.
- `test/test_ui_engine.py`, `test/test_ui_app.py`, and the pictures under `test/reference/ui/` that rulings 4 to 6 change.

### Removed
- Nothing: no scene, function, setting or test.

## Data and contracts

### Scenes and engine
- `Scene.__init__(self, sd, colors, geom=None, collection="")` sets `self.collection` before `setup()`.
  `make_scene(name, collection, date, colors, track=0, geom=None)` keeps its signature and passes the collection on.
- `_Wallpaper` names its own set in the class attribute `art` (`Roses.art = "GratefulDead"`,
  `Flash.art = "BillyStrings"`), not `collection`, which is now the show's band.
- The order of random draws in each ported `setup()` is the reference's; it fixes the picture.
- `scenes.py` imports `artpack` inside methods. `artpack.py` imports only the standard library, numpy, PIL, `theme`
  and `viz`. Importing any of them reads no file, decodes no image and draws nothing.

### Lists and home
- `GENERAL` = `GENERAL2`; `BAND_SCENES` = the shipped table updated with `BAND_SCENES2`. `DEEP`, `BAND_DEEP`,
  `NOT_HOME`, `CUES` are the reference's, written as plain literals.
- `show_scenes(collection, date, overrides=None)`: the candidates are the positions in the band's list of names not in
  `NOT_HOME`, or all positions if there are none; the home is candidate `seed(collection, *date, "scene") % len`; the
  list is rotated to it. Positions, not names, so a list that repeats a name behaves as it does today.

### Colors
- `show_colors(collection, date, overrides=None)` returns four tuples. First match wins: override `palette`; override
  `eras`; `ERAS`; the band palette. `date` is `(month, day, year)`. In an era table the row is the last one whose first
  year is not after the show's year; no year (0), or a year before the first row, gives the band palette.
  `overrides=None` means the ones in force, as in `theme.band`.
- `records.art` without a `palette` uses `show_colors(collection, date)`. `screens.scene_for(s, step, name)` uses it
  too, except for a named scene at step 0. Only Travel asks for that (`name="tunnel"`); it keeps the band palette.
- `records.art` with no date draws the first scene of the band's list not in `NOT_HOME`, else the first (RB3).

### `ui.json`, per band
- `eras`: `[[year, [[r, g, b], [r, g, b], [r, g, b], [r, g, b]]], ...]`: 1 to 32 rows, whole years 1 to 9999, no year
  twice. Stored in year order.
- `cues`: `[[["word", ...], "scene"], ...]`: 1 to 64 rows, 1 to 32 words a row, each a string with a letter or digit,
  the scene a name in `SCENES`. Words are stored by `scenes.cue_words`, the same clean-up a title gets (lower case,
  anything but letters and digits to single spaces), so a word may be a phrase.
- One bad row drops the whole field with the existing one log line (band, field, type name). Other fields stay.

### Which scene is next
`next_scene(names, step, n, N, title, elapsed_s, collection, cues=None)`, first match wins:
1. `step == 0`: `names[0]`.
2. `N > 1`, `n == N`, `elapsed_s < 180`: `names[0]` (the last track comes home).
3. `elapsed_s < 180` and a cue matches: its scene. The owner's `cues` are tried in order, then `CUES`.
4. `elapsed_s >= 540`: `deep[int(elapsed_s // 180) % len(deep)]`, `deep` = `BAND_DEEP` of the band, else `DEEP`.
5. `names[step % len(names)]`.

A cue matches when its word or phrase stands whole in the cleaned title. `other_scene(names, current, step)` is what the
repeat rule puts in: the first name after `current` in `names`, wrapping, that differs from it; if `current` is not in
`names`, `names[step % len(names)]`; `None` if the list has no other name.

Inputs, worked out by the controller when it steps:
- `names` = `viz.show_scenes(collection, date, self.bands)`; `cues` = the band's `cues` in `self.bands`, if any.
- `n` = `track + 1` and `N` = the number of titles, as `_view` has them; `title` = `screens.clean_track(view.track, n)`.
  A track index below 0 or past the list gives `""`, which matches no cue, and `n` 0 or above `N`, which is never
  `n == N`. It raises nothing.
- `elapsed_s` at a track change is 0.0: the new track starts now, and on the jack a position read in the same tick may
  still be the old track's. At a 3-minute step it is `_pos + (now - _read_at)` only while `play_state == "play"`, the
  position is known (`_known`) and the box is not offline; otherwise 0.0. It never uses `_shown_pos`, which gives the last
  value when the position is unknown. So an unknown position never reaches the deep list; rules 2, 3 and 5 still can.
- The repeat rule runs at a 3-minute step only. The scene on screen is `_amb_scene`, or `names[0]` while that is `""`
  (step 0, the home scene). Only a pick equal to the scene on screen is replaced, by
  `other_scene(names, <scene on screen>, step)`; any other pick stands. A track change may name the scene on screen: it
  melts to the same scene with the new track's seed, as today.

### The `Ambient` request
- `Ambient(show, step=0, caption=False, scene="", warm=None)`. `scene` is `""` at step 0, always, so `Ambient(view, 0)`
  still equals `Opening.after` and `_Poster` still drops it. `warm` has `compare=False`. Both are last and have
  defaults, so `tools/ui_demo.py` needs no change.
- `warmed_scene(show, step, name=None)` makes the scene and its first frame. `_live` keeps its key (collection, date,
  step). On a miss it takes `warm.take()`, and only if that is `None` calls `warmed_scene(show, step, scene or None)`.
- The renderer still melts on a new step, over the same 20 frames, with both scenes live.

### Warm holder
- `SceneWarm(show, step, name)` has what `Builder` uses (`kind` = `"Ambient scene"`, `view` = `None`, `frames`,
  `finished`, `cancelled`, `missing()`, `build(i, ctx)`), plus `cancel()`, `ready` (finished, not cancelled, a scene is
  there) and `take()` (the scene once, then `None`; `None` before `finished` is set). `Builder` is not changed.
- The scene is held only in `frames[0]`, where `build` puts it after its first frame is made. `cancel()` sets the flag,
  then clears `frames`, as `Prebuilt` does. Cancelled before the build: nothing is made; during it: `Builder.step` clears
  `frames` when the build returns; after it: that clear drops the scene. A posted holder is never cancelled.
- `App.warm_scene(view, step, name)` makes one, queues it, returns it. With `warm_for=None` (existing test rigs) the
  controller posts a melt at once and the renderer makes the scene, as today.

### Ambient in the controller
Shown: `_amb_step`, `_amb_scene`, `_amb_warm`. Wanted: one pending record (step, name, caption, holder) or `None`.
`_amb_count` counts steps asked for since Opening and numbers them, so a step number is never used twice. `__init__` sets
all of these, and the time of the last melt, before its first `_enter("boot")`, since `_enter` reads the pending record.

| Event | What happens |
|---|---|
| Track change | cancel the pending record, count up, name by `next_scene` (elapsed 0), queue the warm, then ask for `closing` |
| 180 s since the last step was asked for | the same with the real `elapsed_s`, then the repeat rule; `None` from it: no step, the 180 s start again |
| Any repost while a record is pending | carries the shown step, scene and warm with the new view: the scene on screen runs on |
| Each tick with a record pending | holder ready, and 1.0 s or more since the last melt was posted: wanted becomes shown, the melt is posted |
| A newer step while one is pending | the older holder is cancelled; only the newest is ever posted |
| A newer step during a melt | it waits out the 1.0 s: a running melt is never cut |
| The warm failed (finished, no scene) | the record is dropped; the scene on screen stays until the next step (RB2). The builder has logged one line with the kind and type |
| The warm never finishes (queued on a builder that was stopped) | no wait blocks: the scene on screen runs on, and `_enter` or the next step drops the record |
| `_enter()` to any state (menu, sleep, closing, pause, end, Travel) | the pending record is cancelled and cleared. One place, every path |
| Back to ambient from a menu or sleep | a cut to the shown step and scene, made before its first frame on the render thread, as today; tracks that changed meanwhile cause no step, as today |
| `_open_ambient` | step, count and scene start again at 0, 0, `""`, and the time of the last melt at `now`: the first melt is posted 1.0 s later at the earliest. One posted while Opening still runs is what Opening hands over to, as today |

The caption and its 7 s start when the melt is posted, not at the track change (RB4). While a warm is pending a
caption already up runs its course.

### Art packs
- Roots, in order: `~/.gizzstream/art` (home looked up at the call), then `timemachine/ui/art`. A pack is
  `<root>/<Collection>/pack.json` and the PNG files it names. The collection must be a plain folder name (no path
  separator, not empty, no leading dot); anything else has no pack.
- One pack per band: the owner's items, then the built-in ones, at most 8 stencils and 8 sprites. `"replace": true` in an
  owner `pack.json` that can be read means the built-in folder is not read (RB6).
- Read and converted once, on first use, under one lock; kept by (collection, roots); "no pack" is kept too. `clear()`
  empties it for tests. A change on the card shows after a restart. Nothing is ever written.
- `pack_for(collection, roots=None)` returns the pack or `None`. A sprite's `"colors": "band"` or `"accent"` uses
  `theme.band(collection)`, not the era palette, so one conversion serves every show of the band (RB5).
- Limits: `pack.json` 64 KB; an image is a PNG, at most 300 KB and 1024 px a side; sizes, counts and defaults as in
  `SPEC-VIZ.md` 7.4. Files are read through a size-bounded read and decoded from memory. Numbers outside a limit, and
  ones that are not numbers (`1e999`), take the limit or the default, as the reference does.
- `file` and `icon` are plain `.png` names in the pack's folder: no separator, no `..`, no absolute path. A symlink is
  followed only to a regular file inside the limits; a broken one counts as not found.
- Any error in an entry drops that entry only; an unreadable `pack.json` drops that root only. Nothing raised in
  `artpack` reaches a scene.
- One log line per problem, once per process: `art pack <Collection>: <stencil|sprite|icon|pack> <number>: <reason>`.
  The reason is fixed text or an error's type name. It never holds a path, an exception's text or a raw value.
- `wallpaper_motifs(collection, own)`: the first frame of each sprite with `wallpaper` true in the pack of `collection`;
  if there is not one, the same for `own`; else an empty list, and the scene draws its ground and dots. "The band has
  any art" (memo 1a) means at least one such converted sprite: a band with only stencils, only opted-out or only broken
  sprites falls back to the scene's own set.
- `icon_mask(collection, box_w, box_h)`: the first usable of owner `icon`, owner first stencil, built-in `icon`,
  built-in first stencil (the last two not after `replace`), honouring a stencil's `invert`; else `None`, and `dvd` draws
  its small record. Memo 1a is about wallpapers only; `dvd` never borrows another band's icon.

## Requirements

Tests are in `test/test_viz_scenes.py` (V) unless another file is named. No network, fake clock, empty temporary HOME.
Naming rule, which V1 checks in the JUnit XML: a V test for requirement n is a function named `test_r<n>_...`, and each of
R1 to R26 has at least one. R1 and R2 have a case for each of the 19 new scenes and R3 for each of the nine shipped ones,
by `parametrize`, with the scene's name as one whole part of the id between dashes (`[liquid]`, `[liquid-full-Phish]`).

- R1. Each of the 19 ported scenes gives the same `uint8` frame as its reference class at t = 0, 2, 4, 8, 16, 32 s, at
  full screen and `Geom.square(200)`, in the colors of at least two bands. For `roses` and `flash` the reference's own
  band is passed as the collection; for `dvd` both sides get the same one. (Rulings 2, 9; GZ-D-030.) Tests: V.
- R2. Rendered by `render_viz2.strips()`'s recipe (0.25 s steps, its band and date per scene), each new scene matches
  `frames/<name>-strip.png` with a mean absolute difference under 2/255. (Ruling 2.) Tests: V.
- R3. The nine shipped scenes give frames byte-identical to main at 0ded49c: one pinned hash per scene, taken at the base
  commit. (Ruling 2.) Tests: V; the golden tests of `test/test_ui_engine.py` stay.
- R4. Each new scene follows the scene rules: `frame()` makes no float array of frame size, changes no table, works at
  any `Geom`, returns `uint8` (h, w), and gives the same picture for the same seed. (Ruling 2.) Tests: V,
  `test/test_ui_engine.py`.
- R5. `Scene` and `make_scene` pass the collection; no shipped class mentions it; `SCENES` holds 28 names.
  (Ruling 9; GZ-D-042.) Tests: V.
- R6. Dead & Co, JRAD and DSO lists are as at the base; the five bands' lists are `BAND_SCENES2`; `GENERAL` is
  `GENERAL2`; `DEEP`, `BAND_DEEP`, `NOT_HOME` and `CUES` are the reference's; every name in them is in `SCENES`.
  (Ruling 3; GZ-D-031.) Tests: V.
- R7. Over a range of dates for every band, the home scene is never in `NOT_HOME`. A list with no such scene gives the
  shipped home and order. A list of only `NOT_HOME` scenes still gives a home. (Ruling 6; GZ-D-034.) Tests: V.
- R8. Each OKLab function and each of the six styles gives the reference's table for the same colors; the shipped
  `Palette` methods are unchanged. (Ruling 4; GZ-D-032.) Tests: V.
- R9. Billy Strings and Widespread Panic have ruling 4's accents and palettes; every band accent is at least 40 degrees of
  OKLCH hue from `AMBER`; no other row of `BANDS` changes. (Ruling 4.) Tests: V.
- R10. `show_colors` gives the right row at each era's first year and the year before it, the band palette with no year
  or before the first era, an override `palette` over `eras`, and override `eras` over `ERAS`. Accents do not change
  by era. (Ruling 5; GZ-D-033.) Tests: V.
- R11. `records.art` and the step-0 `scene_for` of a show use the same four colors; Travel's tunnel uses the band's.
  Dateless art is drawn from a scene not in `NOT_HOME`. (Ruling 5, memo facts, RB3.) Tests: V.
- R12. `frames/eras.png` and `frames/records.png` are reproduced by `render_viz2.py`'s recipes with a mean absolute
  difference under 2/255. (Ruling 5.) Tests: V.
- R13. `next_scene` applies its rules in the order above: each `CUES` row by a title that has its word; whole words only
  (`rosebud` is not `rose`); the owner's cues before the built-in ones; the last track home; deep from 540 s and not at
  539 s; elapsed 0 never deep; a bad track index raises nothing. (Ruling 7; GZ-D-035.) Tests: V.
- R14. `other_scene` never returns the current name and covers: next, wrap, the home scene as current (Dead, home
  `trails`: `names[1]`), the name twice, a current name not on the list, a one-scene list (`None`). (Ruling 7.) Tests: V.
- R15. The controller posts the chosen name with a new step at a track change and every 180 s; a 3-minute melt never
  names the scene on screen, the home scene of step 0 included (Dead, home `trails`, first 3-minute step 900 s into the
  track: the pick is `trails`, `names[1]` is posted); any other pick is posted as it is; `elapsed_s` is as defined above
  when playing, paused, offline, unknown, stale, and with an old track's position at a track change. (Ruling 7.) Tests: V.
- R16. `Ambient(view, 0)` equals `Opening(view).after` and `_Poster` drops it; step 0 always has `scene == ""`; `warm` takes
  no part in equality. (Ruling 7.) Tests: V, `test/test_ui_app.py`.
- R17. A melt to a fake scene with a 150 ms first frame, with the real builder thread and the real renderer, stepped by the
  test on the fake clock. Asserted: that frame ran on `ui-prebuild`; while it was held there, the renderer drew at least 3
  new frames of the old scene (150 ms of ticks); no render step took over one tick (50 ms) of fake time, where the fake
  frame adds 150 ms if the render thread runs it; the melt then ran its 20 frames. Printed for REPORT.md: that longest
  step, and the longest by the Mac's real clock, never asserted. Frame times on the box are H1's and H2's. (Ruling 8.)
  Tests: V.
- R18. Every row of the controller table holds: reposts while pending carry the shown step; a newer step replaces an older
  one; a melt is never cut; none comes in the first 1.0 s; a `Controller` can be made, and `_enter` cancels; a holder
  cancelled before, during or after its build keeps no scene; a failed warm, or one on a stopped builder, leaves the scene
  and the next step works; a menu and sleep return to the same scene; the caption starts with the melt. (Ruling 8.) Tests: V.
- R19. Packs: owner's first, then built-in; `replace`; a missing folder; the 8, 300 KB, 1024 px and 64 KB limits; a second
  call opens no file; two threads asking at once convert once; nothing under either root is written or changed.
  (Ruling 10; GZ-D-036, 039.) Tests: V.
- R20. For each of these a scene is still made, the bad entry is dropped, the good ones stay, and there is exactly one log
  line, with no path in it: `1e999`; a string, list or `null` where a number or list belongs; a `pack.json` that is not
  JSON, not an object or not UTF-8; a corrupt, cut-off, oversized or non-PNG image; a decompression bomb; a `file`
  with a separator, `..` or an absolute path; a broken symlink, one to a folder, one to a file over the limit. A
  collection with a separator has no pack and needs no line. (Ruling 10.) Tests: V.
- R21. `roses` and `flash` draw the show's band's sprites, owner's first; `"wallpaper": false` opts out; a band with no
  usable wallpaper sprite gets the scene's own set; with no pack at all, ground and dots. (Ruling 11, memo 1a.) Tests: V.
- R22. `dvd` bounces the icon by the order above, else the small record; a broken `icon` falls to the next. (Ruling 11.)
  Tests: V.
- R23. `setup.py` `package_data`, read with `ast.literal_eval`, matches every file under `timemachine/ui/art/`, and those
  files are byte copies of `design/art/`. (Ruling 10.) Tests: V.
- R24. `validate_bands` keeps good `eras` and `cues` in the stored form above and drops a bad one whole with one line; the
  band's other fields stay; a `ui.json` without them loads as before. (Rulings 5, 7; GZ-D-040 in part.) Tests: V.
- R25. On the same machine each new scene's `frame()` takes at most twice the reference's time: medians of interleaved
  runs, the reference's taken as at least 0.05 ms (D-572). Both are printed for REPORT.md. (Ruling 12; GZ-D-041.) Tests: V.
- R26. Importing `scenes`, `viz`, `theme` and `artpack` in any order works and opens no image or pack file; `states.py`
  still imports no thread, network or player module. Tests: V, `test/test_ui_engine.py`, `test/test_ui_app.py`.
- R27. No test function is removed. The ones below change because a ruling changes what they check; every other test passes
  unedited. `test_pi_bench_math_only` keeps its 60 s limit. (Brief, Validation.) Tests: the files named below.
- R28. Only reference pictures changed by rulings 4 to 6 are rewritten, and REPORT.md lists each with its ruling. Tests:
  `test/test_ui_screens.py`, `test/test_ui_render.py`.
- R29. Docs say what is true after the build (list below). Tests: the docs example test of `test/test_ui_engine.py`.

## Existing tests and pictures that change by design

| File | What changes |
|---|---|
| `test/test_ui_engine.py` | golden and digest tests pinned to the nine shipped names; rule tests (tables, shapes, floats, panel bytes, determinism) run over all 28, with the new scratch buffers named: `Scope` `pad px py b1 b2 b3`, `Stars` `z a b lev pad`, `Fire` `buf acc out`, `Dvd` and `Fuse` `pad px py`, `Drip` `canvas`, `_Roto` `u v w`, `_Glow` `im`; scene-table order; band, home-scene, texture and record pins for the changed bands; import-order test gains `artpack` |
| `test/test_ui_app.py` | scene count 9 to 28; band-field tests gain `eras` and `cues`; tests that expect a melt posted in the tick of the track change now let the builder finish. The dropped-duplicate test passes unedited |
| `test/test_ui_render.py`, `test_ui_screens.py`, `test_ui_menus.py` | nothing expected but the pictures: their fakes hold if `warmed_scene` calls `scene_for(show, step=..., name=...)` by keyword and `scene_for` calls `make_scene` by position |

Pictures expected to change: S03, S06b, S06e, S06f, S07a, S09, S11a, S11b, S20c; likely the Dead ones (S04e, S06a, S06g,
S07b, S20a, S20b, strips A1, A3, A13, A14), the Phish ones (S06c, S07c) and Osees (S06d). The list is a forecast. The true
set is what `tools/render_screens.py` reports as FAIL after the port; a FAIL that rulings 4 to 6 do not explain is a
defect, not a picture to rewrite.

## Docs
- `docs/UI.md`: Bands (two new looks, eras, `eras` and `cues` with an example each); Adding a scene (styles, `NOT_HOME`,
  `collection`; still exactly one Python block); the scene table (28); the line about "eight of the nine scenes"; the
  ambient, pre-built and rendering text; one bullet each for GZ-D-030 to 036, 039, 040 (in part), 041, 042. No "Art
  packs" section.
- `docs/CODEMAP.md`: scene count, `artpack.py`, `ui/art/`. `docs/ARCHITECTURE.md`: scene count, what `states.py` imports,
  the warm path, the art folders. `docs/CONTEXT.md`: the line on band names and artwork gains the owner's own art.
- `agents/IMPLEMENTATION.md`: one entry. `README.md`: no change expected.

## What must be validated
The brief's Validation list, in its order: parity and strips R1, R2; shipped scenes R3; scene rules R4; lists and home
R6, R7; `show_colors`, record and scene, sheets R10-R12; accents R9; `next_scene` R13, R14 (no repeat: R15); controller,
melt, render thread R15, R17, R18; packs, wallpapers, icon R19-R22; `setup.py` R23; `validate_bands` R24; frame time R25.
- `validation/` (pinned above): `plan.json` (V1 and H1-H4 below), `v1-viz-scenes-tests-pass.py`, its plugins `no_network.py` (this-day's copy) and `count_collected.py`, and `v1-planted-pass.xml` (`base-output`: the full run at 0ded49c plus passing `test_viz_scenes` cases; D-582).
- V1, the one agent-run check: pytest over `test/`, offline, empty HOME, read from JUnit XML; passes only if `test/test_viz_scenes.py` has a passing test for each of R1 to R26 and a passing case for each scene of R1, R2 and R3 (the naming rule above), nothing failed or was skipped, and the suite was not cut short. `timeout_s` 1560 (D-576). The out-of-scope list below is asserted from the diff by the code review and T19, not by V1 (D-578).

### Owner checks (unit 1, Wi-Fi "This One", Sonos room "Office", on the build branch)
Deploy:
`cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/viz-scenes && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/viz-scenes";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
Use Menu > Restart, never pull the power. This branch lacks show-end's jack fix: if the box freezes at the end of a show,
`sudo systemctl restart timemachine` gets it going. Record each with `record viz-scenes Hn pass|fail`.

| Check | sudo over SSH | At the box | Ethernet unplugged | Phone |
|---|---|---|---|---|
| H1 | yes | yes | no | no |
| H2 | no | yes | no | no |
| H3 | no | yes | no | no |
| H4 | yes (copy art) | yes | no | no |

- H1 (speed): `sudo systemctl stop timemachine`, then `cd ~/gizzstream && ~/tm-env/bin/python tools/pi_bench.py --screen`,
  then `sudo systemctl start timemachine`. Pass: every scene 19.5 fps or better. Paste the last block.
- H2 (the look): play 5/8/1977 (Dead). Pass: the record and, after 45 s idle, the ambient scene are a tie-dye-family look
  in the 1972 red, white and blue era. Then, on a Dead date of your choice, start the track before a cue song (such as
  `Dark Star` or `Scarlet Begonias`), let ambient come up, and let that track run out: any control closes ambient and it
  comes back on the home scene. Pass: the melt goes to `stars` or `roses`; no visible stutter at any melt. Billy Strings and
  Widespread Panic Playing screens show the new accents.
- H3 (eras and records): play a Gizz 2017 show and a Gizz 2022 show. Pass: the record and ambient colors differ by era. A
  Dead & Co show has the same record, colors and scene list as before; its song-cue melts and its melts after 9 minutes
  can differ.
- H4 (your art, read only):
  `rsync -av ~/Desktop/gizzcast_images/gizz-art/ drayensor@timemachine1.local:.gizzstream/art/`, then Menu > Restart. On a
  Dead show let ambient run: start the track before a rose song, or wait for the list to reach `roses`. Pass: the wallpaper
  shows your images among the built-in roses, and `dvd` bounces your icon. Then Menu > Update. Pass: the art folder is
  still there (`ls ~/.gizzstream/art`).
- A failed check is waived (`waive viz-scenes Hn <reason>`) or fixed and recorded again before the merge. Merge (merge
  commit) only when Close's last line says `pr: <url> ready`. Then `git push origin origin/main:stable`, and on the box set
  `UPDATE_BRANCH` back to `stable`, `git checkout --detach origin/stable`, `sync`.

## Out of scope (each asserted absent from the diff)
- Build 2: the stencil and parade overlay, its clock and fade tables, the `art` key in `ui.json`, `add`, `check`, `sheet`
  and `bench` of `gizz_art.py`, the "Art packs" section of `docs/UI.md`.
- Any edit to the nine shipped scene classes or the shipped `Palette` methods.
- `states.on_position`, `App._receive`, and anything from show-end (PR 15).
- `timemachine/ui/render.py`, `display.py`, `menus.py`, `adapters.py`, `input.py`, `timemachine/sonos.py`, the updater, the
  classic UI: no change. Layouts, menus, input, tiers, Travel, Landing, Closing and the slow-scene guard stay.
- New pre-built transition frames, a new thread, a new dependency, a heavy effect.
- Edits to `plans/viz-scenes/design/`, its `review/` media, running or importing `make_art.py`, `tools/ui_demo.py`.
- A band's logo, mascot or album art in the repo; any write under `~/.gizzstream/art`.
- The Sonos queue leaving out tracks with no file, which can put the title or `n == N` off: a known limit, as today.

## Decisions beyond the brief (route-backs; the default applies unless the owner changes it)
- RB1. An owner `scenes` list with one scene has no "next name". Default/recommend: no 3-minute melt to itself; the scene
  runs on. Cues and the deep list still apply to any list, as the rulings have them.
- RB2. If the next scene cannot be made (a defect, not slowness), the scene on screen stays, with no caption for that
  change, and the next step tries again. Default/recommend: as stated; making it on the render thread would bring the
  hitch back and most likely fail again.
- RB3. A picture of a band with no date takes its list's first scene that can be a record. For Panic that is `liquid`,
  since `fuse` comes first and is nearly black at its start. Default/recommend: as stated, ruling 6's rule.
- RB4. The track's name comes up with the melt, not at the track change: on the box up to about a second later than
  today. Default/recommend: as stated, so the name and the new picture arrive together.
- RB5. An owner sprite drawn in "the band's four" colors uses the band palette, also on a show with era colors.
  Default/recommend: as stated; the pack format says the band's, and one conversion serves every show.
- RB6. `"replace": true` is taken at its word: if nothing usable is in that pack, the built-in drawings do not come back
  for that band (`roses` and `flash` then use their own set, `dvd` its small record). The reference falls back.
  Default/recommend: as stated.
- RB7. An owner pack with 8 or more sprites leaves no room for the built-in ones (the format's limit is 8 per band).
  Default/recommend: accept. The Dead pack H4 copies has 2, so it shows with the 3 built-in ones.

</CRITICAL>
