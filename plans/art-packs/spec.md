---
brief: plans/art-packs/BRIEF.md
briefSha256: 156d37308b1a3353d2bdc52f8ef272de64c93cebb98311888d261d873454dcf6
validationSha256: fcf58cee84de08e95527c63e4332eaea0abe8f161189267f7d5a68ebec0e9947
---
# Spec: art-packs (visualizer pass 2, build 2 of 2)

size: standard
build-type: feature
size-ok: plans/art-packs/validation/v1-planted-pass.xml

release: timemachine/ui/
release: tools/art_pack.py
release: tools/pi_bench.py
release: docs/
release: README.md
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none

test-file: test/test_art_packs.py
test-file: test/test_ui_engine.py

Close limit: expected to exceed; Close cites the validator's run (R5).

Inputs: `BRIEF.md` (rulings 1-13 settled), `MEMO.md` (owner answer: 1a, and `sheet` reads `(<root>, BUILTIN_ROOT)`),
`discovery-notes*.md`, `plans/viz-scenes/design/` (SPEC-VIZ 7.2-7.5 and 8, `gizz_art.py`, `bench_viz2.py`,
`render_viz2.py`, `frames/band-*.png`). Reference code wins for pixels, this spec for behaviour. Plan: `PLAN.md`.
`validation/` (pinned above): `plan.json` (V1, H1-H4 as the brief; no after-merge checks), `v1-art-packs-tests-pass.py`
(section 1's naming rule; R1-R14, R16, R17, R15's three pi_bench tests; at least max(4706, collected) cases; failing
`ssh`/`rsync` shims first on `PATH`, a call fails V1; echoes the `R16 `/`R8:` lines), `no_network.py`,
`count_collected.py` (viz-scenes' copies), `v1-planted-pass.xml` (`synthetic`: the suite was not run in the dispatch;
collected ids at 4949735, each passing, plus section 1's test names). `timeout_s` 1560.

## TLDR

- New `timemachine/ui/overlay.py`: the reference `Overlay` on an 80 s clock, fade tables once per converted pack;
  only `anim._AmbientRun` passes it to `screens.scene_frame`/`ambient`, from the `_Live` that owns the scene.
- Packs and fade tables only on `ui-prebuild` (`ArtWarm`, `SceneWarm`); the render thread uses `artpack.peek`.
- `ui.json` `art` (default true) switches stencils and parades off. New `tools/art_pack.py` (`add`, `check`,
  `sheet`, `push`); `pi_bench.py` gains four lines; docs gain "Art packs". No reference picture changes.

## 1. Requirements

Each names the tests Phase 5 writes (all in `test/test_art_packs.py` unless a path is given). Test names start
`test_r<n>_` with `<n>` the requirement number; parametrized ids use scene names as whole dash-separated parts.

- **R1 Port parity (rulings 1, 2, 12).** `overlay.Overlay` gives byte-equal `index` arrays and `paint` images to
  the reference `gizz_art.Overlay` built on the same `overlay.Art`, for every `SHIFT` and `GLOW` scene, `roses`
  (BARE) and `drip` (no stencil), at t = 0, 9.9, 10.5, 11, 20, 38.5, 39.9, 44, 60, 77.9, 80, 90.5, with the
  Grateful Dead built-in pack; `lino` covers `hard`. Tests: `test_r1_index_matches_reference[<scene>]`,
  `test_r1_paint_matches_reference[<scene>]`, `test_r1_hard_lino_matches_reference`,
  `test_r1_tables_equal_reference` (`SHIFT`, `GLOW`, `BARE`, the seven clock constants, `LEVELS`).
- **R2 Fade tables once (ruling 2).** `overlay.prepare(pack)` makes, per stencil, nine uint8 (128, 160) arrays
  `(mask.astype(uint16) * k // LEVELS).astype(uint8)`, k = 0..8, once per `artpack.Pack` object; a second call
  returns the same `Art`; `index`/`paint` allocate no float array. Tests: `test_r2_fade_tables_made_once_per_pack`,
  `test_r2_fade_tables_do_not_wrap` (a 255 mask gives 255 at k = 8), `test_r2_no_float_arrays_per_frame`,
  `test_r2_new_pack_after_clear_never_gets_old_art` (`artpack.clear()`, old Pack dropped, a new Pack converted).
- **R3 Band frames.** Row 2 (the seven overlay tiles, y 128-255) of each of the five `frames/band-*.png` is
  reproduced through `screens.scene_frame(sc, t, ov)` + `viz.to_panel` with the reference's tile recipe
  (`render_viz2.overlay_frame`, its `run()` stepping) within a mean absolute difference under 2/255 (D-633).
  Test: `test_r3_band_sheet_row_matches_reference[<band>]`.
- **R4 Clock (ruling 4).** Silent for u = t mod 80 in [0, 10), [40, 44), [78, 80); stencil level rises 1..8 over
  10-12, holds 8 to 38, falls 8..1 over 38-40; the parade's last sprite is off screen at u = 78 for the slowest
  speed and longest train the reader allows; sprite rows never below y 121; stencil rows never at or below y 118;
  the pick is the same for the same (collection, date, track, step, cycle) and differs across cycles for at
  least one cycle of 0..9 with two or more items; a run-on `_Live` keeps its clock, so its cycle advances.
  Tests: `test_r4_silent_windows`, `test_r4_stencil_levels_rise_and_fall`, `test_r4_parade_off_by_78`,
  `test_r4_sprites_never_below_121`, `test_r4_stencils_above_118`, `test_r4_pick_is_fixed_by_show_and_cycle`,
  `test_r4_run_on_keeps_the_cycle`.
- **R5 Where it draws (ruling 3).** `scene_frame(sc, t, overlay)` calls `overlay.index` before `smooth_rgb` and
  `overlay.paint` after `fog`; `ambient` passes it through; `overlay=None` gives the same bytes as before. Only
  `_AmbientRun.frame` passes an overlay: Opening (live and pre-built), Travel, Landing and Closing never do.
  Tests: `test_r5_scene_frame_order_matches_ambient_picture`, `test_r5_no_overlay_is_unchanged`,
  `test_r5_only_ambient_passes_an_overlay` (spy on `scene_frame` through an Opening run, `Prebuilt` frames 14-21,
  `screens.travel`, a Closing run), `test_r5_opening_prebuilt_frames_byte_identical` (built vs live, overlay
  ready and art on). The existing reference tests (`test_ui_screens.py` parity and strips) pass unchanged.
- **R6 Caption and melt (rulings 5, 7).** `screens.ambient` withholds the overlay (both halves) while
  `title > 0`; during a melt the old scene is drawn with its own `_Live.overlay` and clock, the new one with
  its own. Tests: `test_r6_nothing_drawn_while_caption_shows`, `test_r6_drawn_again_after_caption`,
  `test_r6_melt_keeps_old_overlay_on_old_scene`.
- **R7 Made and dropped with the scene (ruling 5).** `anim._live` sets `_Live.overlay` from
  `overlay.for_scene(scene, show, step)` when it makes a `_Live` (same key `(collection, date, step)`); seed
  `viz.seed(collection, *date, "art", track, step)`, `track = show.n if step else 0`. A reused `_Live` keeps its
  overlay, except one withheld because the pack was not ready, which tries again (D-627). Dropping the `_Live`
  drops the overlay. BARE scenes and `art` false give `None`. Tests: `test_r7_overlay_made_with_live_scene`,
  `test_r7_kept_live_keeps_overlay`, `test_r7_seed_uses_track_and_step`, `test_r7_bare_scene_has_none`,
  `test_r7_drip_stars_fuse_parade_only`.
- **R8 Never on the render thread (ruling 6).** `artpack._build` and `overlay.prepare` run only on `ui-prebuild`.
  With a fake pack conversion of 500 ms (real sleep; fake clock advanced 0.5 s if not on `ui-prebuild`), driven
  as `test_viz_scenes.py:3546-3615` with a real `Renderer` and `tick = 0.05`: no render frame longer than one
  tick, the visit made while converting has `overlay is None`, a later visit has one; it prints
  `R8: longest render frame <n> ms`. `App._warm` queues an `ArtWarm`; `SceneWarm.build` makes the scene, then
  warms the pack; a failing warm never loses the scene. `peek`, `prepared` and `for_scene` never wait or read disk.
  Tests: `test_r8_conversion_and_tables_only_on_prebuild`, `test_r8_slow_pack_no_long_render_frame`,
  `test_r8_peek_never_waits` (lock held by another thread: returns `(False, None)` at once),
  `test_r8_peek_reads_no_disk` (file opens and `_read_root` patched to raise; no log line),
  `test_r8_prepared_returns_while_prepare_builds` (`prepare` blocked on an event: `prepared` and `for_scene`
  return within 50 ms), `test_r8_app_warm_queues_art_warm`, `test_r8_scene_warm_warms_pack`,
  `test_r8_scene_warm_keeps_scene_when_warm_raises` (`prepare` raises).
- **R9 `art` key (ruling 8).** `Settings.art: bool = True`, `"art"` in `SETTING_KEYS`, bool check in `load` with
  the existing wrong-type line, `apply` calls `overlay.set_enabled(settings.art)`. False: `for_scene` gives
  `None`; `roses`, `flash`, `dvd` still use pack art. `save` writes `art` only when it is in `settings.file` or
  differs from what `load` read (`True` when none), so never into a new, broken or art-less file. Tests:
  `test_r9_art_defaults_true`, `test_r9_non_bool_gets_default_and_log_line`, `test_r9_false_no_stencil_or_parade`,
  `test_r9_false_keeps_wallpapers_and_icon`, `test_r9_save_does_not_add_art`, `test_r9_save_new_file_has_no_art`,
  `test_r9_save_broken_file_has_no_art` (`ui.json.broken` kept), `test_r9_save_keeps_owner_art`,
  `test_r9_apply_sets_overlay_switch`.
- **R10 `add` (ruling 9).** As the reference `add` for plain, clear, checkerboard and dark-line images the test
  draws (files, `pack.json` entries, `icon`, printed lines but the closing hint); refuses a name `artpack._key`
  refuses (exit 1, nothing created); writes only under `<root>/<Collection>/`. Tests:
  `test_r10_add_matches_reference[plain|clear|checker|dark]`, `test_r10_bad_collection_writes_nothing[<name>]`
  (`../x`, `.x`, `a/b`, `""`, a control character), `test_r10_writes_only_inside_band_folder`,
  `test_r10_stencil_needs_one_frame`.
- **R11 `check` (ruling 9).** Per band folder, the counts, items and every problem from `artpack.inspect`, the
  icon included; reasons are artpack's own; exit 0 clean, 1 any problem or no band folder. Tests:
  `test_r11_clean_root_exits_0`, `test_r11_problems_equal_artpack_log` (each bad case of artpack's reader: the
  `PROBLEM` lines equal the `art pack` log lines `pack_for` + `icon_mask` write for that band),
  `test_r11_bad_icon_reported`, `test_r11_no_band_folder_exits_1`, `test_r11_reads_root_alone` (no built-in
  items listed), `test_r11_main_restores_artpack_log_level` (after a clean run, a refusal and a usage error).
- **R12 `sheet` (ruling 9, memo).** Writes a PNG of the reference layout drawn with the repo's scenes and
  `overlay.py`; every pack, wallpaper and icon read during it uses roots `(<root>, BUILTIN_ROOT)`; the owner's
  `~/.gizzstream/art` is never read; `artpack.PREVIEW_ROOTS` is `None` after, also on an exception. Tests:
  `test_r12_sheet_writes_png`, `test_r12_reads_root_then_builtin_only` (a poisoned pack in `$HOME`),
  `test_r12_preview_reset_after_error`.
- **R13 `push` (ruling 9, memo 1a).** Runs `check`, stops on exit 1; refuses a root with no band folder holding
  a `pack.json`; then runs exactly the two argv lists in section 4; prints each command first; a non-zero rsync
  stops before the restart; a refused restart prints the Menu > Restart line and exits 1; `--dry-run` adds `-n`
  and skips the restart. No shell. Tests: `test_r13_push_argv_exact`, `test_r13_stops_on_bad_pack`,
  `test_r13_refuses_root_without_packs`, `test_r13_delete_only_on_art_folder`, `test_r13_dry_run`,
  `test_r13_refused_restart_exits_1`, `test_r13_rsync_failure_no_restart`, `test_r13_missing_tool_exits_1`,
  `test_r13_bad_host_exits_2`, `test_r13_prints_each_command`.
- **R14 Help (ruling 9).** `art_pack.py --help` and a bare call print plain-English help naming the three-command
  flow (`add`, `sheet`, `push`) and `check`. Test: `test_r14_help_names_the_flow`.
- **R15 Bench (ruling 10).** The paste-back block gains, after the two existing lines, in this order:
  `first-frame ms: <name>=<int> ...` (every `scenes.SCENES` name), `overlay ms: stencil=<.2f> sprites=<.2f>`,
  `ambient picture ms: plain=<.1f> stencil=<.1f> sprites=<.1f>`, `art packs: <n> bands converted in <int> ms,
  +<.1f> MB`. Always printed (`-` for a value with no pack). Tests (`test/test_ui_engine.py`): update
  `test_pi_bench_math_only` (6 lines, regexes, timeout 120 s) and `test_pi_bench_screen_on_fakes` (fake
  `run_art`, `run_packs`; block lines 0-5 then push and fps); `test_pi_bench_imports` unchanged and passing.
- **R16 Speed (ruling 12).** On the Mac, `index` + `paint` per frame of the port is at most 2x the reference on
  the same inputs (best of 5 runs of 200 frames each, kinds shift `swirl`, hard `lino`, glow `trails`, sprites);
  each case prints `R16 <kind>: reference <x.xx> ms, port <y.yy> ms per frame` (under `capsys.disabled()`, as
  R8's line). Test: `test_r16_overlay_within_2x_reference[shift|hard|glow|sprites]`. The orchestrator writes
  `REPORT.md` at Close and quotes these lines from V1's output.
- **R17 Original art only (ruling 11).** Tests read only `timemachine/ui/art/`, `plans/viz-scenes/design/` and
  images they draw under `tmp_path`, with `HOME` at an empty temp folder (autouse fixture, `artpack.clear()` and
  `overlay.clear()` before and after). No image file is added to the repo. Test:
  `test_r17_no_new_art_files` (`setup.py` `package_data` art list and `timemachine/ui/art/` unchanged: 22 PNG,
  5 `pack.json`).
- **R18 Docs.** `docs/UI.md` "Art packs" (contents per the brief's Work list), the four bench lines in
  "Timing the engine", the `art` row in "Settings"; `docs/CODEMAP.md` (`overlay.py`, `tools/art_pack.py`,
  `test_art_packs.py`, counts); `docs/ARCHITECTURE.md` (overlay paragraph, `settings` imports `overlay`, tool
  lines, `push` testing note); `agents/IMPLEMENTATION.md` change-log entry. Reviewed, not tested.

Ruling 13 is process (Mason friction notes in `coding-flow-state.md`); no requirement.

## 2. Out of scope (each asserted absent from the diff)

- Any edit to `timemachine/ui/scenes.py`, `viz.py`, `theme.py`, `records.py`, `states.py`, `menus.py`.
- Any file under `test/reference/ui/`, `plans/viz-scenes/`, `timemachine/ui/art/`; any change to `setup.py`.
- Reading behaviour of `artpack` (`pack_for`, `icon_mask`, `wallpaper_motifs`, `_build`, limits, reasons) beyond
  the additions in 3.2; no fade tables or new fields on `artpack.Pack`.
- New pre-built frames, a menu row for `art`, the app writing `art`, a new GZ-D decision.
- Any change to Opening, Travel, Landing, Closing drawing, the next-scene rule, the slow-scene guard, renderer
  tiers, the installer, the sudoers rule, the updater.
- Running or importing `make_art.py`/`render_viz2.py` outside tests (tests load `render_viz2` only for `run` and
  `SHOWS`; never call `band_sheets`), and any read of the owner's art folder.
- `README.md`: no change (no art mention today).

## 3. Delta

### 3.1 Added: `timemachine/ui/overlay.py`

Imports: stdlib, numpy, Pillow, `timemachine.ui.artpack`, `timemachine.ui.viz`. Ported from `gizz_art.py`
`SHIFT`, `GLOW`, `BARE`, `CYCLE`, `STENCIL_IN`, `STENCIL_OUT`, `FADE`, `PARADE_IN`, `PARADE_OUT`, `LEVELS` (values
as is) and `Overlay` (body as is; `stencils`/`sprites` stay plain assignable lists).

```text
class Art                       # .pack (the Pack, strong ref), .stencils: [{"fade": [9 x uint8 (128,160)], "scenes", "file"}], .sprites: pack.sprites (read only)
prepare(pack) -> Art | None     # None for None; made once per Pack object, under overlay's own lock; stored only when whole; ui-prebuild only
prepared(pack) -> Art | None    # _arts.get(id(pack)), returned only if art.pack is pack; no lock, no work, no IO
warm(collection) -> None        # artpack.pack_for(collection) (default roots), then prepare() if enabled(); ui-prebuild only
set_enabled(on: bool); enabled() -> bool      # the `art` switch, default True
for_scene(scene, show, step) -> Overlay | None   # render-safe: see below
clear()                         # forget every Art; enabled back to True (tests)
class Overlay(art, scene_name, collection, date, track=0, step=0)
    .mode .scale .hard .stencils .sprites .rng0; stencil_level(t) -> int; index(idx, t) -> ndarray; paint(im, t) -> im
```

`for_scene` returns `(overlay, pending)`. Overlay `None` when `not enabled()`, `scene.name in BARE`,
`artpack.peek(show.collection)` is not done or gives no pack, or `prepared(pack)` is `None` (`pending` True only
for these two not-ready cases); else `Overlay(art, scene.name, show.collection, tuple(show.date), show.n if step
else 0, step)`, or `None` if it holds no stencil and no sprite.

### 3.2 Modified: `timemachine/ui/artpack.py` (additions only)

```text
PREVIEW_ROOTS = None            # tool-only; when set, _key's default roots are this tuple
peek(collection, roots=None) -> (bool, Pack | None)   # _key, then _lock.acquire(blocking=False); under it only _arts.get(key);
                                # (True, art.pack) if built, else (False, None); never calls _art, reads no file, logs nothing
inspect(collection, roots) -> (Pack | None, [(kind, number, reason)])   # fresh read of that key, every _note recorded (not deduped), icon via icon_mask(collection, 46, 30, roots)
preview(root)                   # context manager: PREVIEW_ROOTS = (root, BUILTIN_ROOT) and clear(); finally PREVIEW_ROOTS = None and clear()
```

`_key`: `roots = PREVIEW_ROOTS if PREVIEW_ROOTS is not None else (home art, BUILTIN_ROOT)` when `roots is None`.
`_note`: appends `(kind, number, reason)` to the active `inspect` record before the once-per-process check;
the log line is unchanged. Default state (no `inspect`, no preview) behaves exactly as today.

### 3.3 Modified: `timemachine/ui/screens.py`

- `scene_frame(sc, t, overlay=None)`: `idx = sc.frame(t)`; `idx = overlay.index(idx, t)` if given; RGB as today;
  `overlay.paint(im, t)` if given.
- `ambient(s, t, sc=None, title=0.0, overlay=None)`: `scene_frame(sc, t, overlay if title <= 0 else None)`;
  rest unchanged. `travel`, `opening` unchanged (no overlay argument).

### 3.4 Modified: `timemachine/ui/anim.py`

- `_Live`: new fields `overlay = None`, `pending = False`.
- `_live`: after making a `_Live`, `live.overlay, live.pending = overlay.for_scene(made, show, step)`. On reuse
  of a kept `_Live` with `pending` True, the same call again (clock untouched).
- `_AmbientRun.frame`: `screens.ambient(show, t, sc=live.scene, title=..., overlay=live.overlay)` and, in the
  melt, `screens.ambient(old.show, old.at(i, rate), sc=old.scene, overlay=old.overlay)`.
- Nothing else (Opening's run still draws through `screens.opening`, which passes no overlay).

### 3.5 Modified: `timemachine/ui/prebuild.py`

- New `ArtWarm(collection)`: holder protocol (`kind = "Art pack"`, `view = None`, `frames`, `finished`,
  `cancelled`, `missing()`, `build(i, ctx)`, `cancel()`); `build` imports `overlay` inside and calls
  `overlay.warm(collection)`, then `frames[0] = True`.
- `SceneWarm.build`: after `frames[0] = scene`, `overlay.warm(self.show.collection)` in `try`/`except Exception`
  (one log line with the error type); the scene is kept either way, and `finished` is set after both.

### 3.6 Modified: `timemachine/ui/app.py`

- `App._warm`: after `self._holder("Landing", ...)`, `self.builder.queue(prebuild.ArtWarm(collection))`.
  (`App._warm` is "when a show is chosen", MEMO facts.) No other change; `main` already calls `settings.apply`.

### 3.7 Modified: `timemachine/ui/settings.py`

- `SETTING_KEYS += ("art",)`; `Settings.art: bool = True` (before `bands`); `checks["art"] = bool check`;
  `apply`: also `overlay.set_enabled(settings.art)`. Module imports `overlay`; docstring updated. `save`: `art` is
  written only when `"art" in settings.file` or `settings.art != settings.loaded.get("art", True)` (R9).

### 3.8 Added: `tools/art_pack.py`

Load rule as `pi_bench.py`: `ROOT` on `sys.path`, package imports inside functions. `main(argv=None,
run=subprocess.run) -> int`; `SystemExit` from argparse returned as its code. Exit codes: 0 done, 1 refused or
failed, 2 usage. `main` sets the `timemachine.ui.artpack` logger to ERROR (problems are printed, not logged)
and restores its previous level in `finally`, on every exit path.

- `add <root> <Collection> <image> [stencil|sprite] [<frames>] [dark]`: the reference CLI parse and `add`, with
  `_cut_background` and `_to_stencil` ported as is. First: `artpack._key(collection, (root,)) is None` -> print
  `not a band folder name: <name>` and exit 1, nothing created. Limits from `artpack` (`MAX_FILE`, `MAX_SIDE`,
  `SPRITE_MAX_H`; equal values). `pack.json` written as the reference (indent 2, newline). The closing hint
  names `tools/art_pack.py sheet` (D-629). `<root>` is expanded, never defaulted.
- `check <root>`: bands = sorted sub-folders holding a `pack.json` whose names pass `_key`; none -> print
  `no band folder with a pack.json in <root>` and exit 1. Per band, `artpack.inspect(band, (root,))`, then:

```text
<band>: <n> stencils, <m> sprites, <K> KB          # K = sum of the band folder's file sizes / 1024, rounded
    sprite  <file> <w>x<h> px, <frames> frame(s), row of <count>
    stencil <file>
    PROBLEM <kind> <number>: <reason>
total <K> KB on the card
```
  Exit 1 if any `PROBLEM`, else 0 (D-630).
- `sheet <root> <out.png>`: `with artpack.preview(root):` per band of `check`'s list: date (5, 8, 1977) for
  `GratefulDead`, else (10, 10, 2022); `colors = theme.show_colors(band, date)`; `names =
  scenes.band_scenes(band)`; `art = overlay.prepare(artpack.pack_for(band))`; tiles as the reference `sheet`
  (stencil tiles at t = 24 for the first two matching SHIFT/GLOW names, sprite tiles at t = 62, first six, then
  one per BARE name with `dvd` at `sc.hits[0][0] + 0.45`, else 5.0), each `viz.to_panel(screens.scene_frame(
  viz.make_scene(n, band, date, colors), t, ov))`; grid and x2 NEAREST as the reference; prints `wrote <out>`.
  A band with no pack gives a row of its BARE tiles only (D-631).
- `push <root> <user@host> [--dry-run]`: see section 4.
- Help: module docstring and argparse epilog give the three-command flow of `ART-SHOPPING-LIST.md` with
  `~/.venvs/gizzstream/bin/python tools/art_pack.py`, plus `check`, and that Desktop/Downloads paths run in
  Terminal on the Mac, not over SSH.

### 3.9 Modified: `tools/pi_bench.py`

- `load_engine` also imports `artpack`, `overlay`, `screens` (inside, as now).
- New `run_packs(eng) -> str`: the `art packs:` line. Bands = sorted folder names in `artpack.BUILTIN_ROOT`;
  `artpack.clear()`, RSS before, `pack_for` each (default roots, so a box's own packs count), RSS after. RSS:
  `/proc/self/status` `VmRSS` on Linux, else `resource.getrusage(RUSAGE_SELF).ru_maxrss` (bytes on macOS: the
  peak's growth). Runs first in `main`, before `run_math` (whose `roses`/`flash`/`dvd` would convert packs).
- New `run_art(eng) -> [str, str, str]`: `first-frame ms` (fresh `viz.make_scene` per `SCENES` name, GD
  5/8/1977, `theme.band("GratefulDead")[2]`, `frame(0.0)` timed once), then for swirl with
  `overlay.prepare(artpack.pack_for(COLLECTION))`: `overlay ms` (`ms(index, t = 20 + i/20)`,
  `ms(paint, t = 55 + i/20)`), `ambient picture ms` (`viz.to_panel(screens.scene_frame(sc, t, ov))`, plain at
  55 + i/20 with `None`, stencil 20 + i/20, sprites 55 + i/20). `ms` is the existing helper (D-632).
- `main`: `packs = run_packs(eng)`, `run_math`, `lines = math_lines(...) + run_art(eng) + [packs]`, then
  `--screen` lines as now.

### 3.10 Added: `test/test_art_packs.py`; Modified: `test/test_ui_engine.py`

Fixtures: autouse `HOME` to an empty temp dir, `artpack.clear()`, `overlay.clear()` (before and after);
reference loader copied from `test_viz_scenes.py:88-134` (private modules, no bytecode); `RunRecorder`-style
injected `run` for `push`; `fake_clock`, `make_panel` from `conftest.py`. Images for `add` are drawn by the test.

### 3.11 Modified docs

`docs/UI.md`, `docs/CODEMAP.md`, `docs/ARCHITECTURE.md`, `agents/IMPLEMENTATION.md` per R18. In ARCHITECTURE
line 42: `settings` imports `scenes`, `theme` and `overlay`; `overlay` imports `artpack` and `viz`.

### 3.12 Removed

Nothing.

## 4. Contract: `push`

```text
argv: push <root> <host> [--dry-run]     host = <user>@<name>, each part [A-Za-z0-9._-]+, not starting with "-"; else exit 2
```

1. bands empty -> `no band folder with a pack.json in <root>; nothing pushed`, exit 1.
2. `check(root)` (prints its report); 1 -> `check found problems; nothing pushed`, exit 1.
3. `src = os.path.join(os.path.abspath(os.path.expanduser(root)), "")` (absolute, so rsync never reads it as
   remote). Print `$ ` + `shlex.join(argv)`, then `run(argv)` (list, no `shell`, no `check=True`):
   `["rsync", "-av", "--delete", src, f"{host}:.gizzstream/art/"]`, with `"-n"` after `"--delete"` on `--dry-run`.
   Non-zero -> `rsync failed (exit <n>); the box was not restarted`, exit 1.
4. `--dry-run` -> `dry run: nothing copied, the box was not restarted`, exit 0.
5. `["ssh", host, "sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]` (memo 1a; the
   sudoers form, as `tools/ui_switch.py:21`). Non-zero -> one line
   `The box did not restart: use Menu > Restart on the box.`, exit 1. Else `pushed; the box is restarting`, exit 0.
6. `FileNotFoundError` from `run` -> `<tool> not found`, exit 1.

`--delete` appears only in the rsync argv whose destination is exactly `<host>:.gizzstream/art/`.

## 5. Threads and data flow

| Step | Thread | Where |
| --- | --- | --- |
| Pack conversion, fade tables | `ui-prebuild` | `ArtWarm.build` (show chosen), `SceneWarm.build` (each next scene) |
| `peek`, `prepared`, `Overlay(...)` | render | `anim._live` (Opening.start, Ambient.start) |
| `index`, `paint` | render | `screens.scene_frame` via `_AmbientRun.frame` |
| Overlay dropped | render | with its `_Live` (`shared[HOME]` replaced, `OLD` popped after the melt) |

`Overlay(...)` on the render thread is list filters and a 256-entry table. A scene made on the render thread
that reads a pack (`roses`, `flash`, `dvd`) may still wait on `artpack._lock` as today; not changed here.

## 6. Port differences (D numbers)

- **D-626** Fade tables live in `overlay.Art` (it holds its Pack, so a reused `id` never matches), once per
  `artpack.Pack` object, not in artpack's shared stencil dicts. `Overlay` reads the same `stencil["fade"]` key.
- **D-627** On the box the overlay can be absent: not ready -> none for that visit; a kept `_Live` retries on
  reuse. The reference always has its pack.
- **D-628** The caption rule (ruling 7): no overlay while the caption shows. The reference has none.
- **D-629** `add` checks the Collection name first (artpack's rule), uses artpack's limit constants, and its
  hint names `tools/art_pack.py`. Pixels and `pack.json` as the reference.
- **D-630** `check` uses artpack's reader and fixed reasons (`PROBLEM <kind> <n>: <reason>`), not the
  reference's free text; KB summed by the tool; a root that is itself one pack is not read (bands only).
- **D-631** `sheet` uses `theme.show_colors` and `viz.make_scene` (no `gizz_viz2`), artpack's Pack (sprite
  colors from the band, not the era; no built-in sprite uses colors), roots `(<root>, BUILTIN_ROOT)` (memo),
  reset after; a band with no pack still gets its BARE tiles.
- **D-632** Bench: `first-frame ms` over all 28 `SCENES` (reference: the 19 new), `ms` with `FRAMES` (60, not
  100), ambient picture through `screens.scene_frame`; `art packs` line is new (no reference).
- **D-633** The band-frame test compares row 2 only; row 1 is `viz.to_rgb` scenes from build 1.
- **D-634** `push` restarts with `sudo -n systemctl restart --no-block timemachine.service` (memo 1a).

## 7. Decisions beyond the brief (route-backs; default = recommendation)

1. **`check`/`sheet`/`push` on a root that is itself one pack** (brief: "per band"). Options: a. not read; the
   no-band-folder line, exit 1. b. read it as one band named by its folder. Recommendation and default: a
   (artpack keys packs by `<root>/<Collection>`, and the owner's root holds five band folders).
2. **`art packs` memory on the Mac** (brief: "resident memory before and after"). macOS stdlib has only the
   peak; the line shows the peak's growth there and true `VmRSS` growth on the Pi. Recommendation and default:
   as stated; H1 reads the Pi.
3. **`first-frame ms` covers all 28 scenes**, not only the 19 new (brief: "as bench_viz2.py"). Recommendation
   and default: all 28.

## 8. Non-functional

- 20 fps on unit 1 (H1: every scene >= 19.5 fps, ambient picture with stencil or sprites <= 6 ms).
- No per-frame float arrays, no new pre-built frames (ruling 12); fade tables at most 8 x 9 x 20 KB per band.
- Determinism: the pick depends only on (collection, date, track, step, cycle).

## 9. Errors

- Pack or table failure on `ui-prebuild`: caught by `Builder` (`pre-build of Art pack stopped: <Type>`), or in
  `SceneWarm.build` after the scene is made; the scene runs with no overlay.
- An exception in `index`/`paint` is not caught: the inputs are fixed-shape arrays from artpack's checked
  conversion, as the reference.
- Tool: every refusal is one plain line on stdout and exit 1; usage errors exit 2.

## 10. Security

`push` runs two commands on the owner's Mac against his own box: argv lists only, no shell; `host` checked
(no leading `-`, so it cannot become an ssh or rsync option); the source is absolute; `--delete` is confined
to `.gizzstream/art/` (never `.gizzstream/`, which holds `ui.json`, updater files, `wifi-backup.json`); the
restart is the sudoers form, `-n` so it never prompts. Owner art stays untrusted: `check`/`sheet` read it only
through artpack's size-checked reader; `add` decodes the owner's chosen image on the Mac (Pillow, as the
reference). No secrets, no network in tests.

## 11. Assumptions

- `theme.show_colors` equals the reference `era_palette` for the five sheet shows (R3 catches a difference).
- macOS rsync (openrsync on recent macOS) accepts `-av --delete -n` and creates `art/` under an existing
  `~/.gizzstream/` on the box (H4 confirms).
- `plans/viz-scenes/design/art/` and `timemachine/ui/art/` hold the same built-in drawings (R3 uses
  `artpack.pack_for(band, roots=(BUILTIN_ROOT,))`).
