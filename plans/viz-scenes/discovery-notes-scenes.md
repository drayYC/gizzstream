# Discovery notes: viz-scenes, area SCENES / ENGINE / COLORS

Repo /Users/drayensor/dev/gizzstream, main at 0ded49c. I only read files and ran nothing. Anything that needs running code is marked UNVERIFIED. I did not read docs/ARCHITECTURE.md "New UI engine", the golden generator body, test/reference/ui, or the frames/*.png images. I also did not read gizz_art.py from line 352 on, which is build 2.

## Brief claims checked
All paths below are under /Users/drayensor/dev/gizzstream/timemachine/ui/.

Scenes
- Nine scene classes, `SCENES`, `GENERAL`, `BAND_SCENES`: confirmed at scenes.py:298, :299 (8 names, no nonagon) and :302-311 (8 bands).
- `band_scenes()`: confirmed at :314-330. An override list wins, then the table, then GENERAL, and the result is always a new list. It imports `theme` lazily at :323.

Engine (all confirmed)
- `Scene.__init__(self, sd, colors, geom=None)`: viz.py:179, and it calls `setup()`.
- `show_scenes`: viz.py:194-201, with `seed(collection,*date,"scene") % len(names)` and a rotation.
- `make_scene(name, collection, date, colors, track=0, geom=None)`: viz.py:204-209.
- `texture`: viz.py:234. `to_panel`: :272. `fog`: :289.
- `Palette.smooth`, `bands`, `glow`: :109, :114, :119. `Geom`: :130, `Geom.square` :144.
- `Scene` docstring at :171-174 says only Tunnel has `fog`. This must stay true.

Colors (all confirmed)
- `AMBER` theme.py:19. `BANDS` :78-128 (8 bands, tuple shape `(name, accent, palette, years)`). `NEUTRAL` :129.
- `band()` :175-201 returns `(name, acc, pal)`. An override field wins, and None or empty keeps the normal value.
- Current Billy: accent 255,100,210. Current Panic: accent 255,150,30.

Who reads a show's colors (confirmed)
- `records.art()` at records.py:18-33 passes `theme.band(collection)[2]` to `viz.texture`. The cache key is `(collection, tuple(date), scene)` and the palette is not in it.
- `screens.scene_for()` at screens.py:245-255 passes `band(s.collection)[2]`. It picks `names[step % len(names)]` unless `name` is given.

Brief claims in other areas (Ambient, anim, states, settings, packaging, updater) were not checked by me.

## 1. Shipped scenes.py and viz.py

Imports
- scenes.py imports `viz` at the top (:7-12): `TAU, Palette, Scene, phase, sin_lut, time_phase, u8`.
- `viz.show_scenes` and `viz.make_scene` import `scenes` lazily inside the function.
- `theme` imports `seed` from `viz` at theme.py:12, so any new `viz` -> `theme` import must be lazy.
- records.py:10 imports `scenes, theme, viz`.

scenes.py
- Classes: Swirl :15, Sunburst :40, `_Fields` :61, Plasma :96, Oil :111, Kaleido :128, Nonagon :156, Ripple :163, Tunnel :187 (the only scene with `fog`), Trails :211.
- The docstring at :1 says "nine art scenes" and needs updating. The viz.py docstring needs the same check.

viz.py
- `u8` :149, `phase` :154, `sin_lut` :159, `time_phase` :164.
- `to_rgb` :216, `to_panel_bytes` :222, `smooth_rgb` :229, `rgb_to_panel` :244, `_bayer_steps` (lru_cache) :256.
- `viz` has no `collection` handling yet.

Callers of functions whose signature or result will change
- `viz.make_scene`:
  - screens.py:255 (`scene_for`);
  - tools/pi_bench.py:73, :138, :156;
  - tests, which call it positionally;
  - test_ui_screens.py:1047-1070, which monkeypatches `ui_samples.viz.make_scene` with `lambda *a: ...`. If `scene_for` starts passing `collection=` as a keyword, these break.
- `viz.show_scenes`:
  - screens.py:247 (`scene_for`);
  - records.py:25-28 (`art`);
  - tests.
- `viz.texture`: records.py:32.
- `scenes.band_scenes`:
  - records.py (`art`, with date 0);
  - menus.py:85 and :105 (names);
  - settings.py:65-73, which checks scene names against `scenes.SCENES`.
- `scene_for` callers:
  - anim.py:408, `scene_for(show, name="tunnel")`, the Travel scene;
  - anim.py:547, `warmed_scene(show, step)`, which calls `scene.frame(0.0)`;
  - screens.py:270 and :414;
  - tests, and `test/ui_samples.py` (:165-166 and others).
- prebuild.py:209 sets `ctx["scene"] = anim.warmed_scene(show, 0)`.
- `anim._live` (anim.py:552-565) is keyed `(collection, tuple(date), step)`.
- anim.py:65 has an unrelated `SCENES = (TUNNEL, HOME, OLD)`. It is a name clash in meaning only.
- tools/pi_bench.py:72-73 loops `eng.scenes.SCENES`. It uses COLLECTION "GratefulDead" and DATE (5,8,1977), colors from `theme.band(...)[2]`.

## 2. design/gizz_viz2.py (1559 lines)

Imports
- `from timemachine.ui import scenes as shipped`
- `from timemachine.ui.viz import TAU, Palette, Scene, phase, sin_lut, time_phase, u8`
- `PIL Image, ImageChops, ImageDraw, ImageFilter`
- All the engine names exist and match. `ImageFilter` is new for scenes.py.
- `gizz_art` is imported inside methods as `import gizz_art`. It must become `from timemachine.ui import artpack`.

Helpers (:21-211)
- Color: `_M1`, `_M2`, `to_oklab`, `from_oklab`, `hue_chroma`, `lum`, `ok_ramp(colors, n, plateau)`, `ok_stops(stops, n, gamma)`, `by_light`, `lift`.
- Palette styles: `flow`, `flats`, `heat`, `glow`, `tints(colors, bands=4)`, `two_layer(a, b, rim, plateau)`.
  - They are module functions, so they do not collide with `Palette.glow` or `Palette.bands`.
- Shared bases: `_Drift` (3 double-size sine fields), `_Glow` (history picture; decay 0.945; warm 2.5; PIL MESH warp), `_Points` (mixin), `_Roto` (:1061), `_Wallpaper` (:1275).

The 19 scenes (the `NEW` tuple at :1347) and what each needs
- Liquid: `_Drift`; `two_layer`, `by_light`, `lift`.
- Milk: `_Glow`; `heat`.
- Scope: `_Glow` + `_Points`; `glow`. It has class attr `home = False`, which nothing reads.
- Infinity and Strings: subclasses of Scope.
- Stars: `Scene` + `_Points`; `tints`.
- Fire: `Scene`; `heat`.
- Drip: `Scene`; `by_light`, `lift`, a direct `Palette`.
- Storm: `_Glow`; `ok_stops`, `by_light`, `lift`.
- Aurora: `Scene`; `ok_stops`, `by_light`, `lift`.
- Dvd: `Scene` + `_Points`; `tints`; `artpack.icon_mask`.
- Lino: `_Drift`; direct `Palette`.
- Rings and Scales: `_Roto`; `ok_stops`, `by_light`, `lift`.
- Fuzz: `Scene`; `flats`, `by_light`.
- TieDye: `Scene`; `ok_ramp`, `by_light`, `lift`, `phase`, `sin_lut`, `u8`.
- Fuse: `_Glow` + `_Points`; `tints`.
- Roses and Flash: `_Wallpaper`; they need `pack_for`.

Name collisions with shipped scenes: none.

How it patches shipped behaviour
- `register()` mutates `shipped.GENERAL[:]`, `BAND_SCENES.update`, `SCENES` and `viz.show_scenes`/`make_scene`. This goes away in the build and becomes plain edits.
- `make_scene2` takes the collection from a module global `_context["collection"]`. That is not thread-safe, because prebuild and render make scenes on different threads. Ruling 9 replaces it with the `collection=""` constructor argument.

Tables
- `GENERAL2` is the shipped 8 plus liquid, milk, scope, stars, fire, drip, storm, aurora, dvd, which makes 17.
  - Seven of the new GENERAL names are in `NOT_HOME`: scope, stars, fire, drip, storm, aurora and dvd.
- `BAND_SCENES2` has 5 bands (Dead, King Gizzard, Phish, Billy, Panic). Dead & Co, JRAD and DSO keep the shipped table.
- `DEEP = ["tunnel","stars","milk","scope"]`, and `BAND_DEEP` has 5 bands.
- `NOT_HOME` has 10 names: scope, infinity, strings, stars, fire, fuse, storm, aurora, drip, dvd.
- `show_scenes2` (:1375) takes `homes = [n for n in names if n not in NOT_HOME] or names`, then `home = homes[seed % len(homes)]`, and rotates so the home scene comes first.
  - With no NOT_HOME name in the list, the index is the same as the shipped `seed % len(names)`, so the result is the same as today. For a list of only NOT_HOME names it falls back to all names.

Scene-rule review (by reading only; the spy result is UNVERIFIED)
- No random, clock or `time` use outside `setup()`. All `rng` draws are in `setup()`, through `viz.Rand`.
- No hard-coded 160x128 in the scenes. Dvd scales by `k = g.R/80`, Fire by `max(6, round(g.R/5))`, Milk grid by w/h.
- No float array made in `frame()` was found by reading. Spots to confirm with `test_no_float_allocation`:
  - Fire `np.roll` on uint16;
  - Storm `self.lit[...]`;
  - Liquid `inside.view(np.uint8) * np.uint8(255)`;
  - Scope `np.bincount`.
- Scratch buffers written in `frame()` will fail `test_frame_changes_no_table` (test_ui_engine.py:746) unless they are added to `SCRATCH` (:733). They are:
  - Scope `pad/px/py/b1..b3`;
  - Stars `z/a/b/lev/pad`;
  - Fire `buf/acc/out`;
  - Dvd and Fuse `pad/px/py`;
  - Drip `canvas`;
  - `_Roto` `u/v/w`;
  - `_Glow` `im`.
- Fire and Drip make thousands of `Rand` calls in `setup()`, so setup time matters.
- Filesystem dependence: `_Wallpaper.setup` (via `pack_for`) and Dvd (via `icon_mask`) read disk in `setup()`. A scene's picture then depends on the owner's folder as well as the seed.

Roses, flash and dvd packs (gizz_art.py)
- `Roses.collection = "GratefulDead"` and `Flash.collection = "BillyStrings"` are fixed class constants. `_Wallpaper.setup` calls `pack_for(self.collection, self.colors, None)`, so the show's collection is not used.
- `_Wallpaper` uses only `images[0]` of each sprite.
- With no pack, the sheet is ground plus dots only.
- Dvd calls `icon_mask(collection, box_w, box_h)`.

gizz_art.py build-1 contents (:1-352)
- Roots:
  - `USER_ROOT = ~/.gizzstream/art`;
  - `BUILTIN_ROOT = <dir of gizz_art.py>/art`, which must become `timemachine/ui/art`;
  - `PREVIEW_ROOT` is for the build-2 `sheet` tool.
- Limits: `MAX_FILE` 300 KB, `MAX_SIDE` 1024, `MAX_ITEMS` 8, `SPRITE_MAX_H` 48.
- It imports `viz` only (for `W` and `H`).
- Functions and classes:
  - `read_manifest` (returns (manifest, problems));
  - `find_pack`;
  - `convert_stencil`;
  - `convert_sprite`;
  - `Pack`, which has `problems`, `disk_bytes`, and is falsy when it has no stencils and no sprites;
  - `pack_for`;
  - `_stands_alone` (re-reads pack.json for `"replace": true`);
  - `icon_mask`.
- Problems in `pack_for`:
  - The cache `_packs` is keyed `(collection, tuple(roots or ()))`. Palette and accent are not in the key, so a sprite with `colors: band/accent` keeps the first caller's palette. This matters once eras vary the palette per show.
  - It logs one warning per problem.
- Problems in `icon_mask`:
  - It does not cache. It re-reads the manifest and image on every call. This conflicts with the brief's "converted once; second call does no I/O" test.
  - It ignores `replace` and does not use the merged pack.
  - Its order is: the owner's `icon`, the owner's first stencil, the built-in `icon`, the built-in first stencil.
  - It does not log manifest problems.
  - A pack with only an `icon` is falsy for `pack_for`, but `icon_mask` still reads it.
- Build 2, to leave out: `Overlay` :352, `ambient_picture` :423, `_cut_background`, `_to_stencil`, `add` :503, `_packs_in`, `check` :559, `sheet` :587, `bench` :632.
- plans/viz-scenes/design/art/ holds 5 band folders (BillyStrings, GratefulDead, KingGizzardAndTheLizardWizard, Phish, WidespreadPanic). Phish has `donut.png` and `donuts-stencil.png`.

## 3. Differences: SPEC-VIZ (sections 1-6, 8), gizz_viz2.py, brief rulings 2-7, 9 and 12

1. Cue-list semantics (ruling 7):
   - The brief says `ui.json` cues are "put before the built-in ones".
   - The reference `cue_for(title, cues)` replaces `CUES` entirely when `cues` is given.
   - Matching is whole-word, first match wins, and `rose` does not match `rosebud`. This is the same in both.
2. `elapsed_s < 180` gate (ruling 7):
   - The reference applies it to rule 1 (last track starts) and to the cue rule.
   - The SPEC table and the brief state neither gate.
   - Reference order:
     - `step==0` gives `names[0]`;
     - `N>1 and n==N and elapsed_s<180` gives `names[0]`;
     - `elapsed_s<180` plus a cue whose scene is in `SCENES` gives the cued scene;
     - `elapsed_s>=540` gives `deep[int(elapsed_s//180) % len(deep)]`;
     - otherwise `names[step % len(names)]`.
   - The reference has no "no repeat at a 3-minute melt" rule, which the brief adds.
   - An unknown position (`elapsed_s` defaults to 0.0) never reaches the deep list. That matches the brief's "unknown position = no deep list".
3. Home rule (ruling 6): the reference falls back to all names when every name is in NOT_HOME. The brief says only "drawn only from scenes not in NOT_HOME". An override list made only of NOT_HOME scenes is therefore undefined in the brief.
4. Era lookup (ruling 5):
   - Reference `era_palette` uses the year `date[2] if len(date)>2 else 0`, takes the last row with `first <= year`, and uses the band palette for a year before the first row.
   - It reads only the `overrides` argument. It does not fall back to the global `theme.overrides()` the way `theme.band` does.
   - `records.art` and `scene_for` pass no overrides, so `theme.show_colors` must fall back to the global overrides, as `theme.band` does.
   - `eras` override rows are `(year, colors)`, and the colors must be tuples.
   - ERAS rows in the reference match SPEC section 5 row by row (Dead 1965, 1972, 1980; KG 2010, 2016, 2017, 2019, 2021, 2022, 2023, 2024).
   - Accents never change by era in either source.
5. Billy and Panic (ruling 4): `BAND_PALETTES2` in the reference matches ruling 4.
   - Billy accent `(242,84,48)`, palette `[(214,44,40),(236,176,44),(40,130,112),(22,16,20)]`.
   - Panic accent `(255,104,40)`, palette `[(255,150,30),(204,62,28),(250,225,180),(6,44,54)]`.
   - In the build these go straight into `theme.BANDS`, so `band_look` goes away.
   - `band_look` tests the override with `o.get(...)`, not theme's `_override` rule. The effect is the same.
6. Ruling 9 versus the reference: the reference uses the `_context` global. The brief and spec VZ-13 say roses and flash read "their band".
   - The reference uses fixed class collections instead.
   - The two differ for any band other than Dead (roses) or Billy (flash), including a cued `roses` in Phish.
7. SPEC "Dead & Co, JRAD and DSO are unchanged (verified)": this holds for the lists, because `BAND_SCENES2` has only 5 bands. Their GENERAL-based fallbacks are not involved.
8. Spec sections 7.2, 7.3 and 8 (overlay, stencil, parade, `screens.scene_frame` overlay, settings `eras`/`cues`/`art`) are build 2. Do not take them from the reference.
9. Speed (ruling 12 and spec section 1): the brief requires frame time within 2x the reference on the Mac. I could not measure it.
10. The reference `GENERAL2` has the seven scenes that are NOT_HOME, and the spec says GENERAL grows from 8 to 17. These agree.

## 4. theme.py

- `AMBER` :19. `BANDS` :78-128. `NEUTRAL` :129. `set_overrides` :146, `overrides()` :154, `_override` :159. `band()` :175-201 returns `(name, acc, pal)`. `year_range` :204.
- `theme.show_colors(collection, date, overrides=None)`:
  - `ERAS` and `show_colors` go in theme.py. `theme` can import `viz` (it already does for `seed`).
  - The order is: the override `palette`, then the override `eras`, then `ERAS`, then the band palette. No year means the band palette.
  - Once the Billy and Panic rows are in BANDS, the band palette itself carries the new colors.
  - The reference's `era_palette` and `ERAS` are the model.
- Readers of a band palette or accent
  - Covered by ruling 5 (palette per show):
    - `records.art` (records.py:32);
    - `scene_for` (screens.py:255).
  - Not covered, band palette only:
    - menus.py:96-97 (ALL BANDS RowView uses `theme.NEUTRAL`; band rows use `tuple(theme.band(c, overrides)[2])`; no date, so the band palette is correct and picks up the new Billy and Panic palettes via BANDS);
    - `records.neutral_art` (`theme.NEUTRAL`);
    - `mini_record(collection, rot, palette, scene)` (records.py:74), which calls `art` with no date;
    - anything passing an explicit `palette=` to `records.art`, which skips era colors;
    - tools/pi_bench.py:68, :154.
  - Travel: `scene_for(show, name="tunnel")` at anim.py:408 uses `scene_for`, so era colors would reach the Travel tunnel for Dead (before 1972 and after 1980) and KG shows. The brief says Travel is untouched (open question e below).
  - Accent readers (`band(...)[1]`, unaffected by eras, changed only for Billy and Panic via BANDS):
    - screens.py:166, :224, :269, :318, :393, :413, :447, :461, :475, :515;
    - anim.py:254;
    - prebuild.py:165 and :210;
    - states.py:923, :1267, :1276-1282 (`_level_accent`), :1289, :1292, :1546, :1561.
  - Name readers: screens.py:546, menus.py:85 and :105.
  - settings.py:23 (`BAND_FIELDS`), :65 (accent), :70-73 (scenes against `scenes.SCENES`). The `eras` field validation belongs to the settings area.
- Import-cycle limits:
  - `viz` imports no `scenes` or `theme` at module top.
  - `scenes` imports `viz` at the top and `theme` lazily.
  - `theme` imports `viz.seed` at the top.
  - `artpack` must import only `viz` (for `W`, `H`) plus PIL and numpy, so `scenes` can import it at the top.
  - `next_scene` and the tables belong in scenes.py (which already imports `theme` lazily), not in viz.py.

## 5. Cost, determinism, caches, pinned tests

Caches
- `records._art` key `(collection, tuple(date), scene)`; the palette is not in the key.
  - This is pinned by `test_art_cache__palette_is_not_part_of_the_key` (test_ui_engine.py:1301).
  - Era colors depend on the date, which is in the key, so per-show eras work.
  - A changed `eras` override needs `clear_art()`. The `set_overrides` docstring says art already made is not redone.
- `anim._live` is keyed `(collection, date, step)`. Once the controller picks names, the scene name or the inputs of `next_scene` must be in the key.
- `artpack._packs` is keyed by collection and roots only. It must not apply palette or accent, or the key must grow. This is a determinism risk across eras.
- `texture` has no cache, and scenes are made fresh each call. The first `frame()` is the slow one for `_Glow` and `_Wallpaper`.

Tests that pin scenes, lists, palettes or accents (test/test_ui_engine.py unless noted)
- Golden-pinned and breaking by design:
  - `test_parity_band` (~:320-323): Billy and Panic change.
  - `test_known_names_from_table` :326 holds if `BANDS` is edited in place (8 bands, `NEUTRAL[0] == AMBER`).
  - `test_parity_show_scenes` :616-624 and `__shows_of_the_fixture` :627-631: the 5 custom bands and the unknown bands change. Dead & Co, JRAD and DSO stay the same.
  - `test_parity_texture` :634 (Dead 5/8/1977 gd; Osees 6/2/2019): a changed home scene or palette.
  - `test_overrides_win__result_is_a_copy` :859-868: `band_scenes("Phish") == [...]` at :862 and `len(scenes.GENERAL) == 8` at :865.
  - `test_overrides_win__show_scenes_rotation` :871-881: the lines comparing to the golden `meta["shows"]["gd"]["scenes"]`.
  - `test_overrides_win__empty_scenes_list_keeps_table` :884-887: :886.
  - `test_parity_frames__scene_table_order` :504-507: asserts `SCENES` is exactly the nine names.
- `SCENE_NAMES = list(scenes.SCENES)` at :455 drives these tests, which would look up goldens that do not exist for the new scenes:
  - `test_parity_frames` :489-501;
  - `test_parity_digests__frames_and_panels` :648-664;
  - `test_parity_digests__only_tunnel_has_fog` :689;
  - `test_deterministic__two_scenes_same_inputs` :719;
  - `test_frame_changes_no_table` :746;
  - `test_scene_shapes` :770;
  - `test_panel_bytes` :804;
  - `test_no_float_allocation` :1014.
  - Pin `SCENE_NAMES` to the nine shipped scenes for the golden tests, and run the new 19 through their own tests. The four rule tests (no float allocation, shapes, determinism, no table change) should run over all 28.
- Tests that follow the code (no change needed if code and test agree):
  - records tests at :1331-1350 (they compute `viz.texture(home, ..., theme.band(...)[2])` live);
  - `test_art_cache__date_zero_uses_the_first_scene_of_the_band` :1338;
  - `test_art_cache__neutral_art...` :1353;
  - `test_art_cache__mini_record...` :1360.
  - With era colors these must use `theme.show_colors(...)` for a dated show. Dead 5/8/1977 is in the 1972 era, whose palette equals the shipped one. Osees has no ERAS, so it keeps the band palette.
- Tests that need a check:
  - `test_parity_record` :1205 and `accent_of` (:1184), which read golden band accents. Dead 5/8/1977 holds; the other shows change only if the home scene changes (the golden stored arrays `record50__<show>` are exact).
  - `test_parity_record__small_ring_record` :1215 and `test_parity_record__mini_record` :1222: Dead only, with the 1977 palette and band palette, so they hold unless the Dead date-0 first scene (`band_scenes` first entry) changes.
- Table-relative tests that hold: `test_overrides_win__band_scenes_without_overrides` :827-831 and `__scenes_field` :834-856; test_ui_app.py:2822.
- Will break:
  - test_ui_app.py:2827-2830: `assert len(names) == 9` (`test_settings__every_scene_of_the_table_is_accepted_and_nothing_else`).
  - pi_bench tests (:1471-1564) follow `scenes.SCENES`, so they stay valid but run longer:
    - `test_pi_bench_math_only` has a 60 s subprocess timeout and times all scenes in `run_math`, which now includes the 19 new ones. UNVERIFIED whether it still fits.
    - `len(pushes) >= 40 + len(scenes.SCENES)` at :1550 follows the table.
    - The comment at :1549 says "nine".
- test_docs_example_scene (:1599) holds if `SCENES` is unchanged by running the doc block. The docs/UI.md "Adding a scene" text and its one python block must keep working, so `Scene.__init__` must stay constructible as `cls(1, palette, geom)`.
- Spy coverage: `test_no_float_allocation` patches `scenes.np`, `viz.np` and the test's own `xp`. A new module that makes float arrays for the new scenes (such as `artpack`) is not spied. `SpyArray` wraps every ndarray attribute of the scene and its Geom, which is fine for in-place `out=` writes.
- Reference screens (test/reference/ui, samples in test/ui_samples.py) will change for: Gizz 9/14/2024 (2024 era palette and list), Phish 12/31/1995 (list), Panic 4/18/1998 (palette, accent, list), Dead 5/8/1977 (home scene, since the Dead list changes), Osees 6/2/2019 (GENERAL grows). I did not open the reference list, so which images change is UNVERIFIED.

## Assumptions (not verified)
- No frame equality, timing or spy result was run.
- Pillow and numpy behavior was not checked externally. The design's performance numbers are only the design's own.

## Open behaviour-level questions (one recommendation each)
a. `roses`/`flash` collection source. The reference uses a fixed class collection; ruling 9 and VZ-13 say "their band". Recommendation: use the show's own pack when that band has one, and otherwise the class default (Dead for roses, Billy for flash). This keeps the 2-band reference comparisons passing, since the reference calls them with the class collection.
b. Cues from `ui.json`: prepend (the brief) or replace (the reference). Recommendation: prepend, as the brief says, and note in REPORT.md that this differs from the reference code.
c. The `elapsed_s < 180` gate on rule 1 and the cue rule. Recommendation: keep it as in the reference, and state it in the spec because the brief does not say it.
d. Home fallback when every name is in NOT_HOME. Recommendation: keep the reference fallback, which picks from all names.
e. Travel's `tunnel` getting era colors via `scene_for`. Recommendation: `name="tunnel"` for Travel keeps the band palette (the brief says Travel is untouched), by giving `scene_for` a flag or by leaving Travel out of the `show_colors` path.
f. `icon_mask` caching and `replace`. Recommendation: route it through the merged and cached pack, so the second call does no I/O.
g. Billy and Panic: put the new accents and palettes straight into `theme.BANDS` (ruling 4) and drop `band_look`.
h. A year before the first `eras` row. Recommendation: use the band palette, as the reference does.
i. The new GENERAL list contains seven NOT_HOME scenes. This is allowed, and the home scene is drawn from the other names, but it is worth stating in the spec.

## Risks
1. SCENES growth auto-enrolls the 19 new scenes in the golden-parametrized tests (see section 5).
2. `test_frame_changes_no_table` needs the new scratch buffers added to `SCRATCH`.
3. `pack_for` caches by collection and ignores the palette.
4. `icon_mask` is uncached and ignores `replace`.
5. Scene output depends on the filesystem, so tests need `HOME` and the roots controlled.
6. The `_context` global is not thread-safe.
7. Differences between the brief and the reference on `next_scene` and cues (section 3).
8. A cued `roses` in a non-Dead band.
9. The Billy and Panic reference screens change.
10. Travel's tunnel era colors.
11. Docstrings that say "nine" (scenes.py:1, viz.py) and docs/UI.md rows for Billy and Panic (:62-71), plus :78 on `BAND_SCENES`.
12. The `Scene` docstring "only Tunnel has `fog`" must stay true (`test_parity_digests__only_tunnel_has_fog`).
13. `scene_for` passing keyword arguments breaks the positional `lambda *a` monkeypatches in test_ui_screens.py:1047-1070 and the scene_for monkeypatches in test_ui_render.py (:1923, :2940, :2975) and test_ui_menus.py (:2548-2626).
14. `test_pi_bench_math_only` has a 60 s timeout and now times 28 scenes (UNVERIFIED).

## Key files
- /Users/drayensor/dev/gizzstream/timemachine/ui/scenes.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/viz.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/theme.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/records.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py
- /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/SPEC-VIZ.md
- /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/gizz_viz2.py
- /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/gizz_art.py
- /Users/drayensor/dev/gizzstream/test/test_ui_engine.py
- /Users/drayensor/dev/gizzstream/test/test_ui_app.py
- /Users/drayensor/dev/gizzstream/test/test_ui_screens.py
- /Users/drayensor/dev/gizzstream/tools/pi_bench.py
