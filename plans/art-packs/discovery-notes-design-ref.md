DISCOVERY NOTES, art-packs, area "design reference + pack reading" (main = 4949735). Read-only; nothing was run.

## Brief claims checked
- artpack.py `pack_for` :65, `wallpaper_motifs` :82, `icon_mask` :92, `_key` :110, `_note` :123, `_build` :311: all hold (def lines match exactly).
- `_key` default roots (`~/.gizzstream/art`, then `BUILTIN_ROOT`): holds (:116-117).
- Limits (artpack.py:28-33): holds. MAX_FILE 300*1024, MAX_SIDE 1024, MAX_ITEMS 8, SPRITE_MAX_H 48, SPRITE_MAX_W 120. Also MAX_PACK_JSON 64 KB, INK (8,8,16).
- One lock, converted once per band and kept: holds (`_lock` :38, `_arts` :39, `pack_for` holds the lock through `_build`).
- Stencil shape: holds. `{"mask": (128,160) uint8, "scenes", "file"}` (:323). `file` is the entry's base name, not a path. The mask is `np.asarray(PIL)` (:364), a read-only view.
- Sprite shape: holds. `dict(entry settings, images=RGBA frames, w, h)` (:335). Settings keys are file, frames, height, count, lane, speed, dir, bob, gap, fps, colors, outline, wallpaper, scenes, plus `n` (entry number). `bad` is popped.
- "No fade tables": holds. Nothing in artpack makes them; AMENDMENTS.md:84 (D-574) says they stay out until build 2.
- D-615 (0.55 s for the largest pack): holds, in AMENDMENTS.md:148.
- setup.py `package_data` :61 "already lists ui/art/": holds, with a nuance. It lists the 22 PNGs and 5 pack.json files one by one (setup.py:76-102), not a glob. Adding new art files means adding lines. test/test_ui_engine.py:64 reads `package_data`.
- Reference file/line claims for gizz_art.py: all hold, listed below.

## 1. gizz_art.py (plans/viz-scenes/design/gizz_art.py), the parts this build ports
Constants (:52-68):
- `SHIFT` :54-56 is 13 scenes at 128 (swirl, sunburst, plasma, oil, kaleido, nonagon, ripple, tunnel, liquid, rings, scales, tiedye, fuzz), plus `SHIFT["lino"]=4`.
- `GLOW` :58 is trails 150, scope 120, infinity 120, strings 120, milk 150, fire 150, aurora 120, storm 150.
- `BARE` :62 is ("dvd","roses","flash").
- `CYCLE`=80.0, `STENCIL_IN`=10.0, `STENCIL_OUT`=40.0, `FADE`=2.0, `PARADE_IN`=44.0, `PARADE_OUT`=78.0, `LEVELS`=8 (:65-68).
- Also in the reference but not in the brief's list: `PREVIEW_ROOT` :39 and `_roots()` :42 (see section 2).

`Overlay.__init__(pack, scene_name, collection, date, track=0, step=0)` :361:
- `mode` is "shift" if the scene is in SHIFT, "glow" if in GLOW, else None.
- `amount` = SHIFT/GLOW value, else 0.
- `scale` is a 256-entry uint8 table, `v*amount//255`.
- `hard = amount < 16`, which means only lino.
- `stencils` = pack stencils whose `scenes` is empty or contains the scene, and only if `mode` is set.
- `sprites` = the same filter, for any scene.
- BARE scenes clear both lists. Note that `drip`, `stars` and `fuse` (not in SHIFT/GLOW, not BARE) keep their sprites, so they get a parade but no stencil.
- `rng0 = viz.seed(collection, *date, "art", track, step)`.

`_pick(items, cycle, salt)` :372 is `items[viz.seed(rng0, cycle, salt) % len(items)]`. The salts are "stencil" and "sprite", and `cycle = int(t // CYCLE)`.

`stencil_level(t)` :375: `u = t % 80`. Returns 0 if u < 10 or u >= 40. Otherwise `edge = min(u-10, 40-u)/2`, and if edge < 1 the level is `max(1, min(8, int(edge*8)+1))`, else 8.

`index(idx, t)` :383:
- Returns `idx` if there are no stencils or the level is 0.
- `hard`: if level > 4, `idx + scale[(fade[8] >> 7) * np.uint8(255)]`, else `idx`.
- "shift": `idx + scale[fade[level]]` (uint8 add).
- "glow": `np.maximum(idx, scale[fade[level]])`.
- It reads `stencil["fade"]`, a list of 9 uint8 arrays.

`paint(im, t)` :396, in place on the PIL RGB image:
- Returns early if there are no sprites, or `u < 44` or `u >= 78`.
- `pitch = w+gap`, `train = count*pitch - gap`.
- `speed = max(s.speed, (160+train)/34)`, so the parade is off screen by 78.
- `moved = (u-44)*speed`.
- Lane tops: top 4, mid `(118-h)//2`, bottom `122-h`.
- `flip = int(u*fps)`.
- Per sprite i: x for dir>0 is `int(moved) - train + i*pitch`, else `160 - int(moved) + i*pitch`. Skip if `x <= -w` or `x >= 160`.
- `y = top + int(round(bob*sin(u*1.7 + i*1.3)))`, then clamped `min(122-h, max(0, y))`.
- Frame `images[(flip+i) % n]`, drawn with `im.paste(frame, (x,y), frame)`.
- Sprite keys read: scenes, w, h, gap, count, speed, lane, fps, dir, bob, images. All exist in artpack's sprite dict.

`ambient_picture(scene, overlay, t)` :423 is `idx = scene.frame(t)`, then `overlay.index`, then `Image.fromarray(clip(viz.fog(scene, viz.smooth_rgb(scene, idx))))`, then `overlay.paint`. This is the same order as `screens.scene_frame` at screens.py:262-265 plus the two hooks.

`_cut_background(im, tolerance=40)` :436 and `_to_stencil(im, lines="black")` :479 use only numpy and PIL. They have no repo dependency, so they port as they are. `_to_stencil` returns `(RGBA image, how-string)`.

`add(root, collection, image_path, kind="both", frames=1, lines="black")` :503:
- `kind` takes "both", "sprite" or "stencil".
- Writes `<name>.png` (sprite) and `<name>-stencil.png`, and `pack.json` with indent=2 and a trailing newline.
- Sprite entry: `{file, frames, height: tall, count, lane:"bottom", speed:7, bob:2, gap:14}`.
- Stencil entry: `{file, size:106}`, inserted first. It also sets `manifest["icon"]`.
- Prints "sprite ..." and "stencil ...", plus a closing hint naming `python gizz_art.py sheet` (the hint text needs changing for the new tool).
- Issues to handle when porting:
  - No Collection-name check. `os.path.join(root, collection)` allows `../x`; `os.makedirs` runs first, so an empty folder can be created even when "nothing left" returns 1.
  - It does `expanduser(root)`.
  - It uses its own `MAX_FILE`, `MAX_SIDE` and `SPRITE_MAX_H` (:46-49) and shrinks the sprite file in a loop.
  - It uses a local `from PIL import ImageDraw as _D` (:463) and `ImageFilter as _F` (:472).
  - Its CLI parse (:665-670) takes `kind` as the first of stencil/sprite/both in `args[4:]`, `frames` as the first digit token, and `dark`.
  - `frames == 1` is required for the stencil.

`_packs_in(root)` :559: if `root/pack.json` exists, the root itself is one pack (name = basename). Otherwise it returns the sorted sub-folders that hold a `pack.json`. The brief's `push` rule "refuses a root with no band folder holding a pack.json" is stricter than this.

`check(root)` :567 uses the reference's own reader (`Pack(folder)` and `read_manifest`), not artpack.
- Per pack it prints `name: N stencils, M sprites, K KB`.
- Then one line per sprite (`s['path']`, w x h, frames, count) and per stencil (`os.path.basename(s['file'])`, the reference's full path).
- Then `PROBLEM <text>` lines, where the text is free-form with file names (e.g. "x.png: file not found", "over 300 KB").
- It prints `total KB on the card` and returns 1 if any problem.
- `disk_bytes()` :277 sums every file in the folder (`listdir`).

`sheet(root, out_path)` :587:
- Imports `gizz_viz2 as v2` and `gizz_art as shared` inside the function, so it cannot run in the repo. It calls `v2.register()`, `v2.era_palette`, `v2.make_scene2`.
- If `root` has no `pack.json` it sets `shared.PREVIEW_ROOT` and clears `_packs`. It never resets PREVIEW_ROOT, which is the "reset after" the brief wants.
- Per band: date (5,8,1977) for GratefulDead, else (10,10,2022); `colors = era_palette`; `Pack(folder, colors, theme.band(name)[1])`; `names = scenes.band_scenes(name)`.
- Stencil tiles: for each stencil, the first 2 scenes in the band's names that are in SHIFT/GLOW and match its `scenes`. A fresh scene, `Overlay`, then `ov.stencils=[st]`, drawn at t=24.0.
- Sprite tiles: scene = first non-BARE name matching `sp["scenes"]`, else "swirl"; `ov.sprites=[sp]`; t=62.0.
- `tiles = tiles[:6]`, then one tile per BARE scene in the band. These are `ambient_picture(sc, None, t)` with t = `sc.hits[0][0]+0.45` for dvd, else 5.0.
- Every tile goes through `viz.to_panel`. The grid cell is `(W+4)x(H+4)` on a (24,24,28) background, then `resize x2` NEAREST. No `run()` stepping, so history scenes (trails, storm, drip) are drawn at t straight away.
- Note `sc.hits` is a dvd attribute; check the repo `Dvd` has it before porting.

`bench(frames=200)` :632 uses the reference's `pack_for` with `era_palette`, and `viz.make_scene("swirl", ...)`. It prints `overlay ms: stencil= sprites=` (stencil at t=20+i/20, sprites at 55+i/20) and `ambient picture ms (swirl): plain= with stencil= with sprites=`. The version in bench_viz2.py (which the brief cites) differs; see section 4.

Reference-reader dependencies (everything that does not use artpack):
- `_roots`, `_clamp`, `_names`, `_image_path`, `read_manifest`, `find_pack`, `_open`, `convert_stencil`, `convert_sprite`, `Pack`, `pack_for`, `_stands_alone`, `icon_mask`, `PREVIEW_ROOT`, `_packs`. All of them are replaced by artpack.
- `Overlay` itself depends on the pack only through `.stencils[i]["scenes"|"fade"]` and `.sprites[i][...]`.
- `check` depends on `Pack.problems`, `disk_bytes`, `s['path']`, `s['file']` (full path).
- `sheet` depends on `Pack(folder, colors, accent)` and `PREVIEW_ROOT`.

## 2. artpack.py in full
- Public: `BUILTIN_ROOT` :26, `Pack(title, stencils, sprites)` :47 (`__bool__` = any art), `clear()` :58 (clears `_arts` and `_logged`, for tests), `pack_for(collection, roots=None)` :65, `wallpaper_motifs(collection, own)` :82, `icon_mask(collection, w, h, roots=None)` :92.
- `_key(collection, roots)` :110 returns `(collection, tuple(roots))`, or None for a non-str, empty, leading ".", or a name containing "/", "\\" or a control character. Default roots are `(expanduser("~/.gizzstream/art"), BUILTIN_ROOT)`. "Home looked up now" means it reads `HOME` on every call.
- `wallpaper_motifs` calls `pack_for(name)` with roots=None. `icon_mask(..., roots=None)` calls `_key` the same way. So a default-roots hook in `_key` covers pack_for, icon_mask and wallpaper_motifs (and so the `_Wallpaper`, `Flash`, `Roses` and `Dvd` scenes).
- Cache: `_arts[key]` holds `_Art` (roots read, `built`, `pack`, `icons`, `shape`). `_Art.__init__` reads each root's pack.json at once (`_read_root` :208) and stops at the first root with `replace: true` (:197-198, RB6). Conversion happens in `_build` :311, under the lock.
- Problem reporting: `_note(collection, root, kind, number, reason)` :123 logs `"art pack %s: %s %d: %s"` through `logger = logging.getLogger(__name__)` (name `timemachine.ui.artpack`), once per process via `_logged`. It returns nothing and the problem is not stored anywhere.
- The reasons are fixed. `_Bad` texts: "not a file", "too big", "not a PNG", "too large", "empty image", "bad file name", "not a pack", "more frames than pixels". Others: "bad number", "not a list". A FileNotFoundError gives "not found"; any other exception gives `type(e).__name__`. A whole-pack failure is logged as kind "pack" number -1 (:78), and an icon failure as kind "icon" number -1 (:105).
- Kinds and numbers (the entry's 1-based position, the root index + 1 for "pack"):
  - "pack": pack.json unreadable, or not `{"pack":1}` (:216).
  - "icon": bad icon name (:226), or the icon's image failing (:451).
  - "stencil" / "sprite": the list is not a list (number 1, :243), an entry fails (:250), "bad number" (:253), or conversion fails (:321/:333/:456).
- A missing pack.json (FileNotFoundError or NotADirectoryError) is silent. Entries beyond the first 8 are silently ignored. The 9th and later conversions are skipped silently once 8 are held.
- `_build` converts the owner's entries first, then the built-in ones, up to 8 of each. `Pack.title` is `roots[0].title`. It returns None if nothing converted.
- Sprite colours: `theme.band(collection)` (:329), palette = `band[2]`, accent = `band[1]`, "the band's own four, not a show's era colors".
- Fade tables: none anywhere. Per ruling 2 they are made once per stencil and kept with the band's pack. `Pack` has no slot for them, so either add an attribute (e.g. lazily filled `Pack` field) or keep a side cache in overlay.py. artpack's stencil dicts are shared and "Do not modify" per the docstring.

What `check` needs that is not exposed:
- A per-band problem list `(kind, number, reason)` that is not deduped by `_logged` and not frozen in the cache. The simplest hook is a recording variant of `_note` (e.g. a module-level collector list set only by the tool). Notes are called in `_read_root`, `_items`, `_build` and `_icon_shape`; callers hold the lock.
- A way to read a root alone: `roots=(root,)` already works for `pack_for`. Cache entries are keyed per roots tuple, so check results are cached per root tuple. A recording run needs a fresh `_Art`, or a `clear()` first.
- Per-pack facts it can print from existing fields: stencil `file`, sprite `file`, `w`, `h`, `len(images)`, `count`. Disk bytes are not available. The tool can sum the folder itself.
- The icon: `check` must call `icon_mask(...)` or `_icon_shape` to surface icon decode problems. `pack_for` never decodes the icon.
- `pack_for` returns None when nothing converted, so "clean empty" (valid json, zero entries) and "all entries bad" look the same. Problems are what tell them apart.
- A "stencils/sprites dropped beyond 8" case has no reason line today (silent).

Where a preview root hooks in:
- In `_key` at :116-117, where `roots is None` falls back to the default tuple. Add a module-level `PREVIEW_ROOTS` (None by default). `if roots is None: roots = PREVIEW_ROOTS or (default...)`. The reference's equivalent is `PREVIEW_ROOT or expanduser(USER_ROOT), BUILTIN_ROOT`.
- Open ruling: the brief says `sheet` reads packs "from `<root>` only (never from ~/.gizzstream/art)". The reference keeps `BUILTIN_ROOT` as the second root, which is also how the box behaves. Decide whether the preview is `(root,)` or `(root, BUILTIN_ROOT)`. The frames/band-*.png reproductions use design/art (the built-in drawings), so the sheet probably wants `(root, BUILTIN_ROOT)`.
- "Reset after": set it in try/finally and call `artpack.clear()`; the cache key includes the roots, so stale entries are only a memory issue.

## 3. Reading half: differences from the reference, and what they mean for the port
Sources: plans/viz-scenes/AMENDMENTS.md:84, :123-124, :146-148; spec.md:206, :395; REPORT.md:15-18, :34; CARD.md:23; review-findings-code.md:28-29. Docs under docs/ have no D-590..D-615 text (grep found none).
- D-590 (AMENDMENTS:123): files opened non-blocking, `fstat`, read up to the limit; PNG size read from the header before decoding. The reference uses `isfile`/`getsize`/`Image.open`. This changes check's reasons: artpack says "not a file"/"too big"/"not found"/"not a PNG", the reference says "over 300 KB"/"file not found"/free text. Ruling 9 already says `check` uses artpack's reasons.
- D-591 (:124; REPORT:15 adds D-592/593): a non-number, bool, or non-finite value takes the default and logs "bad number"; an out-of-range number is clamped without a line. Only the first 8 entries of a list are read, and `replace` counts only as `true`. The reference's `_clamp` accepts numeric strings ("5") and gives no line for bad values. Effect on `add`/`check`: artpack flags values the reference accepts. `add` writes only ints and floats, so it is not affected.
- D-613 (:146): the size is rechecked on the opened image. The reference checks `max(im.size) > MAX_SIDE` once after open (:155-157).
- D-614 (:147): sprite max width 120. Wider art is shrunk; `pixel_art` also requires width <= 120 (artpack.py:384). The reference's `convert_sprite` (:204) has no width limit. Sprite `w` can therefore differ for wide art. review-findings-code.md:29 says all 22 built-in sprite frames are identical to before, so built-in packs are unaffected. `add`'s size rule (tall at most 38, about 64 px wide) stays under 120.
- RB6 (spec.md:395, CARD:23): `"replace": true` always turns the built-in art off, even if nothing usable is in the owner pack. The reference (`pack_for` :298-303) skips an unusable pack and falls back to built-in, and `_stands_alone` is only checked after a usable pack. Affects `check` and `sheet` if they pass `(root, BUILTIN_ROOT)`; it does not affect `Overlay` or `paint`.
- Other differences the build-1 notes do not name, found by reading both:
  - Sprite palette: the reference `Pack` gets `palette=era_palette(band, date)` and `accent=band_look(band)[0]`; artpack uses `theme.band(...)` (band palette and accent, no era). Only `colors:"band"`/`"accent"` sprites differ, and no built-in pack uses them (grep of the pack.json files finds no "colors" field). So a shared pack is fine for the built-in art, and a test of a `colors:"band"` sprite must build the reference Pack from the same artpack output instead.
  - Dict keys: the reference stencil has `fade`, `scenes`, `file` (full path); the reference sprite has `path` plus the settings and no `n`. artpack stencils have `mask`, `scenes`, `file` (base name); sprites have `file` (base name), `n`, `w`, `h`, `images`.
  - artpack merges the owner and built-in packs at convert time (up to 8 each, the owner's entries first), as the reference does at :305-306. The reference's `Pack.problems` list is per folder; artpack's is only logged.
- Effect on porting `Overlay`: none beyond the keys above. It needs a `fade` list per stencil (built once per stencil from `mask*k//8`, k=0..8, uint8), and `s["scenes"]` and the sprite keys already present. The reference does `mask.astype(np.uint16)` before `*k//LEVELS`; artpack's mask is uint8 and `mask*k` would wrap at 255 for k>=2, so cast to uint16 first (a bug trap).
- Effect on `check`: use artpack's reader and reasons; do not port `read_manifest`, `_image_path`, `Pack.problems`, `disk_bytes` (the tool sums the folder itself).
- Effect on `sheet`: replace `Pack(...)`/`PREVIEW_ROOT` with `artpack.pack_for(name, roots=...)` and the preview-root hook; the era palette comes from `theme.show_colors(collection, date)` (theme.py:225) in place of `v2.era_palette`; `scenes.band_scenes(name)` exists (scenes.py:1564); scenes are built with `viz.make_scene(...)` (viz.py:320), which now takes the collection, so `v2.register()` and `make_scene2` are not needed. Sprites in `sheet` are drawn from the pack that the band's scene draws (not a second Pack).

## 4. Spec 7.2-7.5, 8, ART-SHOPPING-LIST, render_viz2, bench_viz2, frames
- SPEC-VIZ.md 7.2 (:272-287), 7.3 (:289-303), 7.4 (:305-361), 7.5 (:363-378), section 8 rows: `screens.py` (:387) and `anim.py` (:388), plus `settings.py` ("top-level `art`", :389) and `tools/pi_bench.py` (:391) / `tools/art_pack.py` (:392).
- Spec vs reference code:
  - 7.2 says `drip`, `stars`, `fuse`, `dvd` and the wallpapers "take none" (:284-285). The reference only blocks stencils for these three; sprites are drawn over them (only BARE blocks both). The brief's ruling 7 already follows the code ("take no stencil").
  - 7.3 says "0 to 10: nothing: the caption is up after a track change". The reference has no caption rule; ruling 7 adds it ("while the caption's opacity is above 0, draws nothing").
  - 7.3 says "12 to 38 holds" and "38 to 40 dissolves", which matches the code (FADE=2, STENCIL_OUT=40). The "stencil above y 118 / sprites stop at y 121" claims hold: `_stencil` pastes at `max(2,(118-h)//2)` and size <= 112, sprites are clamped at `122-h`.
  - 7.4 says "stencils are cropped, scaled and given a 2 px soft edge". Code does 40..215 soft-threshold; it is not an explicit 2 px. Reference wins for pixels.
  - 7.4's `add` text says "writes the sprite and a stencil made from it" and that it sets the icon, matching code (:549).
  - 7.5's push line (:373) is `rsync -av --delete ~/gizz-art/ USER@BOX:.gizzstream/art/ && ssh USER@BOX sudo systemctl restart timemachine`; the brief's version adds `-n`, `-n systemctl` (`sudo -n`), the check first, and the Menu > Restart message.
  - 7.5 says the updater should not touch `~/.gizzstream/art` "(design thread: confirm against the updater)". The brief states it as confirmed. Not checked here (not my area).
  - ART-SHOPPING-LIST.md "Three commands" use `gizz_art.py add/sheet` with `PYTHONPATH=~/dev/gizzstream`; the new tool is `tools/art_pack.py`; its help text should keep the same three-command flow. Its band folder names match the five built-in folders.
  - `bench_viz2.py` (:59-74): `overlay ms: stencil= sprites=` (`%.2f`, ms() with n=100, t = 20+i/20 and 55+i/20), then `ambient picture ms: plain= stencil= sprites=` (`%.1f`) with `viz.to_panel` added, and `first-frame ms: name=ms ...` (timed `sc.frame(0.0)` per new scene, GratefulDead 5/8/1977, `theme.band("GratefulDead")[2]`). bench_viz2's `ms` is not the same as `gizz_art.bench` (n=200, `%.3f`/`%.2f`, no `to_panel`). The brief says "(as bench_viz2.py)", so use bench_viz2.
- render_viz2.py `band_sheets` (:89-103) writes `frames/band-<band>.png`, 1280x256 (8 tiles of 160x128 in 2 rows) for each of the five bands in `BANDS = list(v2.BAND_SCENES2)`:
  - Pack: `gizz_art.Pack(design/art/<band>, era_palette(band, SHOWS[band][0]), band_look(band)[0])`, i.e. the design's own art folder. Show dates (`SHOWS[...][0]`): GratefulDead (5,8,1977), KingGizzard (10,10,2022), Phish (12,31,1995), BillyStrings (2,24,2024), WidespreadPanic (10,31,2000).
  - Row 1 (not this build's pixels, but in the PNG): each band scene at t=6.0 via `run(sc, 6.0)` then `viz.to_rgb(scene, idx)`. This is the dithered index-to-RGB path, not `smooth_rgb`/`fog`. The scene is made with `v2.make_scene2(name, band, date, era_palette)`. `run()` steps the scene in 0.25 s increments from t=0 so history scenes build up.
  - Row 2 (7 tiles), where `takes` = the band's scenes that are in SHIFT or GLOW, in list order. Each is made via `overlay_frame(band, name, t, pk, stencil=None, sprite=None)` (:78-86): a new scene, `Overlay(pk, name, band, SHOWS[band][0])`, then `ov.stencils = [pk.stencils[stencil % len(pk.stencils)]]` if given (this ignores the stencil's `scenes` filter and `_pick`), the same for sprites, then `run(sc, t)` and `viz.to_panel(ambient_picture(sc, ov, t))` (so `sc.frame(t)` is called twice at the same t):
    1. takes[0], t=11, stencil 0
    2. takes[0], t=24, stencil 0
    3. takes[1 % n], t=24, stencil 1
    4. takes[2 % n], t=24, stencil 0
    5. takes[0], t=60, sprite 0
    6. takes[1 % n], t=62, sprite 1
    7. takes[2 % n], t=64, sprite 2
  - The rest of each row is black padding (`blank`).
  - Dead worked example (matches the image I read): takes = tiedye, storm, liquid, swirl, trails. Row 2 = tiedye@11 st0 (rose), tiedye@24 st0, storm@24 st1 (bolt), liquid@24 st0, tiedye@60 sprite0 (rose row), storm@62 sprite1 (turtles), liquid@64 sprite2 (bolts, top lane). The 8th tile of row 1 is `dvd`... no: it is `roses` (a white rose on black); the band list is 8 names and the 8th tile of row 2 is blank. The PNG sizes and tile contents were read for GratefulDead only; the other four PNGs were not opened.
  - A test must set `ov.stencils`/`ov.sprites` as the reference does. This means the port's `Overlay` should keep `stencils` and `sprites` as plain assignable lists, like the reference.
  - Repo equivalents for reproduction: `theme.show_colors(collection, date)` for `era_palette` (assumed equal; not compared), `viz.make_scene(name, collection, date, colors)`, `viz.to_panel`, `viz.smooth_rgb`, `viz.fog` (all exist, viz.py:320-408). Pack from `artpack.pack_for(band, roots=(design_or_builtin_root,))`.
  - Row 1 tiles use `to_rgb`, so row 1 will differ from `scene_frame` (smooth + fog + to_panel). The acceptance "mean absolute difference under 2/255" is safe for row 2 only if the test builds the same path. Row 2 tiles use `ambient_picture` (smooth/fog then `to_panel`).
- The five frames: `frames/band-GratefulDead.png`, `-KingGizzardAndTheLizardWizard.png`, `-Phish.png`, `-BillyStrings.png`, `-WidespreadPanic.png`.

## 5. Built-in art and importability
- `timemachine/ui/art/` has 5 band folders, 22 PNGs and 5 pack.json: BillyStrings (banjo, banjo-stencil, dagger, goat, goat-stencil, rose, star), GratefulDead (bolt, bolt-stencil, rose, rose-stencil, turtle, turtle-stencil), KingGizzardAndTheLizardWizard (bolt, gator, gator-stencil, nonagon-eye), Phish (donut, donuts-stencil), WidespreadPanic (bolt-stencil, burst-stencil, firecracker).
- Stencils: GratefulDead 3 (rose 106, bolt 110, turtle 100); sprites 3 (rose, turtle with frames 2, bolt top lane). Phish has no sprite with its logo. `pack.json` fields used: `pack`, `title` ("Built-in art (original drawings)"), `stencils[{file,size}]`, `sprites[{file,frames,height,count,lane,speed,bob,gap,fps}]`. No `icon`, `replace`, `scenes`, `colors` or `invert` in the built-in files.
- plans/viz-scenes/design/art/ has the same 28 files (same names), as the reference's `BUILTIN_ROOT`. The bytes were not compared; I could not run a diff.
- A loader already exists: test/test_viz_scenes.py:88-134. `_load_design(name)` uses `importlib.util.spec_from_file_location` with `sys.dont_write_bytecode`, `class Reference` (`.art` = gizz_art, `.v2`, `.render`), and the module-scoped `ref` fixture. Reuse it (or copy its pattern) for test/test_art_packs.py. The autouse fixture `empty_home` (:61-69) sets `HOME` to an empty tmp dir and calls `artpack.clear()`.
- gizz_art.py imports at top: json, logging, math, os, sys, numpy, PIL (Image, ImageFilter), `timemachine.ui.viz`. There are no side effects at import: only constants and `_packs={}`. `gizz_viz2` and `render_viz2` import inside functions or at the top. `render_viz2` calls `band_sheets()` at :325 (check that it sits under `if __name__ == "__main__"`; the existing loader already loads it without trouble).
- Sharing a converted pack: the reference `Overlay` only needs `pack.stencils` (each with `fade`, `scenes`) and `pack.sprites` (the same keys artpack makes). A test can wrap the artpack pack in a stand-in object whose `.stencils` copy each dict and add `fade = [(m.astype(uint16)*k//8).astype(uint8) for k in range(9)]`, and `.sprites = pack.sprites`. The reference's `gizz_art._packs` and `PREVIEW_ROOT` need no setting (Overlay takes the pack as an argument).
- `viz.seed` (viz.py:25) is the same function both sides call, so the picks match.

## Notes and risks for the plan
- The brief's claim "`Overlay.index` + `paint` within 2x the reference": the reference `index` rebuilds nothing per frame except picks and `scale[...]` gathers, so the port is close to the same code; not measured.
- Repo `screens.scene_frame(sc, t)` (screens.py:262) and `ambient` (:268) are as the brief says. `screens.scene_for` is at :246.
- `art_pack.py add` cannot use `artpack._key` directly for the folder name without importing a private function (it returns `(collection, roots)` or None); a public check would be cleaner, or the tool duplicates the same rule.
- `artpack.pack_for` holds the global lock during conversion (D-615). Ruling 6 (never on the render thread) cannot be met by artpack alone; the warm hook belongs in prebuild/anim.
- Not verified: external library behaviour (no external lookups were needed; Pillow/numpy calls here are copied from code already in the repo and the reference).

Files: /Users/drayensor/dev/gizzstream/timemachine/ui/artpack.py, /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/gizz_art.py, /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/render_viz2.py, /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/bench_viz2.py, /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/SPEC-VIZ.md, /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/ART-SHOPPING-LIST.md, /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/frames/band-*.png, /Users/drayensor/dev/gizzstream/plans/viz-scenes/AMENDMENTS.md, /Users/drayensor/dev/gizzstream/test/test_viz_scenes.py (loader at :88-134), /Users/drayensor/dev/gizzstream/setup.py (:61-102).
