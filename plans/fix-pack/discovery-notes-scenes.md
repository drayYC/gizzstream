# Discovery notes: fix-pack, area scenes-wallpaper (item 5 / ruling 5)

## Brief claims checked (bullet 5, "Wallpaper")
- `scenes._Wallpaper.setup` at `ui/scenes.py:1308`: holds (class at :1298).
- Motif wrap loop "at `:1328`": holds (`for wx in (-tile.width, 0, tile.width)` at :1328, inner `wy` at :1329, paste at :1330).
- Small dot "(`:1323-1324`) drawn once": holds (x, y computed at :1323, `d.ellipse` at :1324). The dot is drawn once, with no wrap.
- "Several dots sit exactly on an edge (x = 0 or y = 0 after the `%`)": holds, but the shape differs from the brief. See item 1 below. It is half dots only, from dots centred on x=0 (even rows) or y=0 (the last, odd row). A dot never lands on x=0 and y=0 together, so I found no quarter dots from this code. The owner's "quarter" is probably a half dot seen at a corner of two seams.
- `Flash` at `:1349`, `Roses` at `:1356`: hold.
- "The existing strip comparisons must still pass at their current limits": the strip test is `test_r2_strip_matches_reference_picture`, limit 2.0 (item 3). The brief does not mention a stricter test, `test_r1_parity_with_reference`, which this fix will break (item 3). The brief's "if one cannot, stop and report" applies to it.

## 1. `_Wallpaper.setup` (ui/scenes.py:1298-1346)
- Class attributes: `cell = (62, 56)` (:1305), `ground`, `dots`, `drift = (6.0, 3.5)`.
- Tile: `cols = 2`, `rows = max(2, 2*((len(motifs)+1)//2))` (:1314-1315). The tile is `Image.new("RGB", (cw*cols, ch*rows))` = 124 x (56*rows). With no motifs rows=2, so 124x112. With the 5 built-in Dead sprites rows=6, so 124x336.
- Placement: `cx = col*cw + cw//2 + (cw//2 if r%2 else 0)`, `cy = r*ch + ch//2` (:1321-1322). Odd rows are shifted half a cell.
- The dot and the loop, :1323-1330:
```
x, y = (cx + cw // 2) % tile.width, (cy + ch // 2) % tile.height  # a small mark between the motifs
d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=self.dots)
if motifs:
    ...
    for wx in (-tile.width, 0, tile.width):  # wrap round the tile's edges
        for wy in (-tile.height, 0, tile.height):
            tile.paste(m, (cx - m.width // 2 + wx, cy - m.height // 2 + wy), m)
```
- Which dots get cut. x = (cx+31) % 124 and y = (cy+28) % th = ((r+1)*56) % th.
  - Even rows (r even): col0 gives x=62. Col1 has cx=93, so x = 124 % 124 = **0**. The dot spans x=-2..2, so columns -2 and -1 fall off the left edge and are lost: a half dot (3 of 5 columns) at every x=0 seam. This happens on every even row (rows/2 dots).
  - Odd rows: x=93 and x=31, no x cut.
  - y: for r = rows-1 (always odd, since rows is even), y = rows*56 % th = **0**. Those two dots (x=93 and x=31, the last row) lose rows -2 and -1: half dots at the y=0 seam.
  - All other dots are 3 or more px from the edges (x in {62, 93, 31}; y a multiple of 56 other than 0).
  - Cause: the `%` wraps the centre only, and the ellipse is then drawn once into a non-wrapping PIL image, so the part outside 0..width/height is clipped. The motif loop has the 3x3 wrap. The dot has none.
- Repeat and scroll: `q = tile.quantize(255, MEDIANCUT, NONE)` (:1331) -> `idx` -> `self.th, self.tw` (:1337) -> `self.big = np.tile(idx, (g.h//th + 2, g.w//tw + 2))` (:1338). `frame(t)` (:1342-1346) returns `self.big[oy:oy+g.h, ox:ox+g.w]` with ox, oy = the drift offsets mod tw/th. Because the tile is 124 wide and the screen is 160 (or 200), every frame contains the x seam. Rows 0 and th are in view on a 128-high screen when th is 112 or 336.
- Fix per ruling 5: draw the ellipse at all 9 offsets of the same wrap loop, `(x + wx, y + wy)` for wx in (-W, 0, W), wy in (-H, 0, H). Nothing else changes: the setup() random draws (`rng.uniform`, `rng.choice`) stay in the same order and count, so seeds and drift are unchanged.
- Draw order and overpaint: the dot is drawn before this cell's motif and before later cells' motifs. Later motifs paint over earlier dots. Wrapped dot copies go through the same order, so they behave like the motif copies.

## 2. Flash, Roses, art packs
- `Flash`: `art = "BillyStrings"` (:1353). `Roses`: `art = "GratefulDead"`, `ground = (16,18,74)`, `dots = (255,236,214)` (:1359-1362).
- Motifs come from `artpack.wallpaper_motifs(self.collection, self.art)` (:1312), imported inside `setup` (:1309). `artpack` is only read, and a band with no sprite gets the scene's own set. With no sprites at all, the sheet is ground and dots (docstring :1299-1300).
- The fix does not touch artpack or sprite pasting. The dots are a separate layer drawn in `setup`. Where it matters:
  - `test_r21_..._own_set` (test_viz_scenes.py:2668-2678) compares two scenes' frames with each other, so both change equally.
  - `test_r21_with_no_pack_at_all_the_sheet_is_ground_and_dots` (:2681-2690) checks `pk_sheet_colors(...) == {ground, dots}`. Extra dot copies add no colour, so it holds.
  - test_art_packs.py:949-955 compares roses frames with each other (art on and off). It is unaffected.
- With motifs, quantize to 255 colours could in theory be affected by more dot pixels. In practice no, since the dot colour is already present.

## 3. Tests that compare these scenes
All in /Users/drayensor/dev/gizzstream/test/test_viz_scenes.py (NEW_SCENES at :48 includes roses and flash; DATE = (5,8,1977); TIMES = (0,2,4,8,16,32); GEOMS "full" = viz.Geom 160x128 and "square" = Geom.square(200)).
- **Strip comparison**: `test_r2_strip_matches_reference_picture` (:168-183), parametrised over NEW_SCENES. The metric is the mean absolute difference over the whole RGB strip (int16), compared to `plans/viz-scenes/design/frames/{roses,flash}-strip.png`. `STRIP_LIMIT = 2.0` (:165), asserted with `<`. The frames come from the reference's own `render.scene_for` / `render.run` / `render.panel` (the reference code renders `mine`, which is why the shapes are asserted equal). Odd, and worth noting: `mine` is built with `ref.render`, i.e. the reference's own scene classes, not ours. So the strip test does not exercise `scenes.py`, and the port fix cannot change it. This is from reading the code only. I did not run it. Confirm by checking that the test never calls `viz.make_scene`; the grep shows it does not (:168-183).
- **Pixel parity, not mentioned in the brief**: `test_r1_parity_with_reference` (:151-161), parametrised over band (GratefulDead, Phish), geom (full, square) and NEW_SCENES. For roses and flash it builds our scene (`viz.make_scene(name, collection_for(...), DATE, colors, geom)`) and the reference scene (`ref.scene(...)` -> `gizz_viz2.Roses/Flash`) and asserts `np.array_equal` on every frame at TIMES. The reference has the same cut-dot bug (item 4), so after the fix our frames will differ from the reference in the seam pixels at every t and geom. Those 8 roses/flash cases (2 scenes x 2 bands x 2 geoms, 16 counting bands x geoms x scenes) will fail. This is the decision the brief did not foresee. Options for the orchestrator: (a) in test_r1 make roses/flash exempt or compare with the dot seam pixels excluded; (b) stop and report per ruling 5's "if one cannot, stop and report". The tests are in `test/`, which the brief lists as touchable, but the ruling says only that the strip comparisons stay at current limits. Test-file edits to test_r1 are an owner-level call.
- Byte-for-byte golden: `SHIPPED_DIGESTS` (:189) and `test_ui_engine.py` `test_parity_frames` cover only the 9 shipped scenes (test_ui_engine.py:459-460, 542-552). Roses and flash have no golden digest. Other roses/flash tests (test_r21 above, test_art_packs.py:441, 949-955, test_ui_engine shape tests at :843) compare scenes with each other or check only shape/colours, and are unaffected.
- `SHEET_LIMIT = 2.0` (:1028): eras.png / records.png sheet comparisons (:1052, :1066). Home scenes of Dead (roses possible) and Billy (flash home at 9-14-2024) could appear in eras.png/records.png if those pictures render a wallpaper. I did not trace this. Check `test_r*` at :940-1066 once the fix is in, since an eras.png comparison is a mean difference and the dot change is tiny, but a pixel-exact one would fail.
- Timing: `TIME_LIMIT = 2.0` x the reference (:479, :530). Nine more ellipse calls per dot are in setup() only, if that is timed. Not frame().

## 4. The design reference
- /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/gizz_viz2.py:1275-1327 is `_Wallpaper`. It is the same code, with the same bug: the dot is drawn once at :1303-1305 (`for ox, oy in ((cw // 2, ch // 2),)` then `d.ellipse` at :1305), motifs wrapped at :1309-1311. Flash/Roses at :1330-1337 (`collection` attribute instead of `art`).
- The reference differs in `pack_for` / `gizz_art` for sprites, not in the dot logic.
- If the port fixes the dots, the pixel parity test (test_r1) drifts from the design as described above. The strip test (r2) is rendered from the reference classes and the stored PNGs, so it does not change. The stored strip PNGs show the reference's cut dots. If the strip test did use our scene, the extra dot pixels would be ~10 px per seam per panel against a 2.0 mean limit: negligible. I could not run either test.
- Not suggesting editing the design.

## 5. How a test can check "no dot pixels cut at x=0 / y=0"
Scene API: `scenes.SCENES[name](seed, colors, None, collection)` (the helper `pk_make`, test_viz_scenes.py:1786-1790; seed `viz.seed(collection, *DATE, name, 0)`; geom None = full) or `viz.make_scene(...)`. After setup: `scene.big`, `scene.th`, `scene.tw`, `scene.pal.rgb`, `scene.frame(t)`. `pk_sheet_colors(scene)` (:1804) maps `scene.big` to RGB colours. The tile itself is `scene.big[:scene.th, :scene.tw]`. The no-sprite fixture exists: `pk_put(pk_art, owner, {"pack": 1, "replace": True, "sprites": [{"file": "a.png"}]}, {"a.png": b"broken"})` then `pk_make(name, owner)` (:2687-2689) gives a sheet of only ground and dots, so the dot layer is alone, with no motif overpaint.
- Rolling the tile by half a tile and comparing with itself **does not work as stated in the brief** (:151-155 "compare the tile wrapped by half a tile with itself"). The dot grid is not invariant under a shift of (th/2, tw/2). For rows=2, dots are at (y56: x62, x0) and (y0: x93, x31); shifted by (56, 62) they land at (y0: x0, x62) and (y56: x31, x93), which is not the same set. So that comparison fails even with a correct fix. Do not use it.
- Better checks, all on the dots-only tile `T = scene.big[:th, :tw]` with the dot colour index `dot = T[th//2 ... ]` (take the dot index from `pk_sheet_colors` / `scene.pal.rgb` or use `np.unique`; ground is the most frequent index):
  1. Mirror symmetry about the seam: a whole dot centred on x=0 has columns k and -k equal. Assert `np.array_equal(T[:, 1:3], T[:, :-3:-1][:, ::-1])`, or equivalently `T[:, k] == T[:, tw-k]` for k=1,2, and the same for rows (`T[k, :] == T[th-k, :]`). Before the fix, column 1/2 hold dot pixels and tw-1/tw-2 do not.
  2. A dot-pixel count: the dots-only tile must have `n_dots * (pixels of one full dot)` dot-coloured pixels. n_dots = 2*rows (4 for rows=2, since 2 per row). One full dot is the pixel count of a dot drawn alone in the middle (draw one in a PIL image the same way, or count a non-edge dot). A cut dot loses pixels, so the count is lower. Exact and easy.
  3. Wrapped rolls: `np.roll(T, (th//2, tw//2), axis=(0,1))` and check each connected dot has the full pixel count, or check that rolling by 2 px (or any shift) leaves the number of dot pixels in each 5x5 window at the dot's full count. Simplest is (2): total count of dot pixels is invariant under any roll for whole dots, trivially, so it must be paired with the per-dot area.
  4. Seam-in-frame check: take `scene.frame(t)` for several t and assert no column adjacent to a seam has an unmatched half dot. More fragile than 1 and 2.
- Use both scenes (roses: ground (16,18,74), dots (255,236,214); flash: (244,230,196), (214,44,40)), and the full and a square geom, to show the fix is independent of geometry. Keep the test in `test/test_fix_pack.py`.

## Other
- ARCHITECTURE.md:182 scene rules: no per-pixel Python loops, no float arrays in `frame()`, random draws only in `setup()`, works for any `Geom`. The fix stays inside `setup()` with no new random draws, so the rules hold. UI.md:126-127 and 1103 describe the scenes as "a sheet ... drifting"; no text there needs a change for the dots.
- Not run: nothing here was executed (read-only). The strip numbers "before and after" (Brief's list item 5) need the orchestrator to run the strip test on main and on the build. Because the strip test renders the reference classes, expect no change at all, and say so in REPORT.md.
- Files: /Users/drayensor/dev/gizzstream/timemachine/ui/scenes.py (:1298-1362), /Users/drayensor/dev/gizzstream/test/test_viz_scenes.py (:48-57, 151-183, 1028, 1786, 1804, 2668-2700), /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/gizz_viz2.py (:1275-1337), /Users/drayensor/dev/gizzstream/plans/viz-scenes/design/render_viz2.py (:35-74).
