# Discovery notes: THEME-RECORDS-BENCH (ui-engine)

Everything below is from reading the design package at /Users/drayensor/dev/gizzstream/plans/ui-engine/design/ and the repo at 3b872b0. Nothing was run, so every float and rounding point is analysis, not measurement. Paths are relative to /Users/drayensor/dev/gizzstream/plans/ui-engine/design/ unless they start with `/`.

## Brief claims checked
(Only claims about the repo or design package as they are now, in my area.)

- Fonts in `timemachine/fonts/` are `ariallgt.ttf`, `DejaVuSansMono-Bold.ttf`, `FreeMono.ttf`, `__init__.py`: **confirmed** (Glob).
- `controls.py:814-819` loads fonts with `pkg_resources.resource_filename("timemachine.fonts", ...)`: **confirmed**. DejaVu is at lines 814 and 817 and ariallgt at 819. FreeMono is also loaded at 821-823.
- `setup.py` lists packages `timemachine`, `timemachine.fonts`, `timemachine.metadata`: **confirmed** (`setup.py:21`). `package_dir` is at lines 16-20. `package_data` names the three fonts at lines 51-53, under the key `"timemachine"` with paths like `"fonts/ariallgt.ttf"`, so new fonts and the `fonts/licenses/*` files follow that form.
- numpy is not in `requirements.txt` or `setup.py`: **confirmed**. Pillow is unpinned at `requirements.txt:13`, `requirements.lock.txt:36` pins `Pillow==10.1.0`, and `setup.py:37` has `"Pillow"`. `docs/Trixie Setup.md:48` lists `python3-numpy`: **confirmed**.
- No `timemachine/ui/` package: **confirmed** (Glob).
- "Display is `st7735.ST7735R(..., width=128, height=160)`": **differs slightly**. `controls.py:791-803` uses `width=128 + x_offset`, `height=160 + y_offset` (offset 1 for `psychedelic_row` panels) and `x_offset`/`y_offset`. Rotation is 90, or 270 when `upside_down` (line 790). Plain 128x160 only holds for normal panels. `tools/pi_bench.py` ignores the quirk anyway.
- Design package contents (4 fonts, 2 licences, 46 screens, 6 anim strips, `tools/pi_bench.py`, `SPEC.md`, `gizz_ui.py`, `gizz_viz.py`, `render_all.py`): **confirmed** by Glob. Both licence texts are in `assets/licenses/`: `Inter-OFL.txt` and `LeagueGothic-OFL.txt`. There is no `review/` directory.
- "46 screens": the Glob lists 46 `reference/screens/*.png`, and `render_all.py` SCREENS has 46 entries (lines 49-94). **Confirmed.**
- Brief says the reference table holds "screen name, accent, 4-color record palette, year range": **confirmed**. `gizz_ui.py:47-57` is a 5-tuple per band, `(name, accent, palette_list_of_4, (y0, y1))`.
- Brief says "unknown bands: name-derived accent and palette, CamelCase split name, exactly as `gizz_ui.band`": **confirmed** (`gizz_ui.py:66-76`).

## 1. theme.py: what to take from gizz_ui.py

**Palette tokens** (`gizz_ui.py:25-30`), all plain RGB tuples:
- BLACK (0,0,0)
- INK (255,255,255)
- MUTE (178,178,192)
- FAINT (92,92,108)
- OFF (46,46,58)
- AMBER (255,190,40)

**Constants that sit near them:**
- `W, H = 160, 128` at line 20 (also in `gizz_viz.py:20`).
- `HERE` and `FONTS` (lines 21-22) point at the design's `assets/fonts`. The port replaces these with `timemachine/fonts` via `pkg_resources`, as `controls.py` does.

**Fonts** (`gizz_ui.py:33-41`):
- `_fc = {}` is module-level mutable state. `_font(file, size)` caches `ImageFont.truetype(path, size)` under the key `(file, size)`.
- `DISPLAY(size)` loads `"LeagueGothic-Regular.ttf"`.
- `TEXT(size, weight="SemiBold")` loads `f"Inter-{weight}.otf"`. Weights in use are SemiBold, Medium and Bold.
- `LABEL()` is `TEXT(11, "Bold")`.
- The cache holds one object per `(file, size)`, so every caller shares the same `FreeTypeFont`. There is no `layout_engine` argument and no `index`.

**`MON` and `fmt_date`** (`gizz_ui.py:43-44`):
- `MON` is `"JAN FEB ... DEC".split()`.
- `fmt_date(m, d, y)` returns `f"{MON[m-1]} {d} {y}"`, e.g. `"MAY 8 1977"`. There is no zero-padding, and month and day are ints.
- `MON` is also used directly at 216, 369 and 157 (render_all), so theme.py should export it.

**BANDS** (`gizz_ui.py:47-57`): dict keyed by collection. Each value is `(screen_name, accent_tuple, [4 rgb tuples], (year0, year1))`.
- Year ranges match SPEC section 2 table lines 76-83: GD 1965-1995, DeadAndCompany 2015-2026, JRAD 2013-2026, DSO 1997-2026, KingGizzard 2010-2026, BillyStrings 2012-2026, WSP 1986-2026, Phish 1983-2026. These match, but SPEC also tabulates scenes per band (see below).
- Accents and palettes in SPEC lines 76-83 match the code, row by row as far as I compared.
- Dict order is GD, DeadAndCompany, JRAD, DSO, KingGizzard, BillyStrings, WSP, Phish. `render_all.py:32` does `ALL = list(BANDS)`, and later builds use that order.

**Scenes per band live only in `gizz_viz.py`.** `gizz_ui.BANDS` has no scenes. `BAND_SCENES` (`gizz_viz.py:265-274`), `GENERAL` (262) and `SCENES` (261) are in `gizz_viz`. SPEC line 74-83 repeats them in the table. The brief's `BANDS` has "year range" but not scenes, and says overrides can include "scenes". So `band()` overrides are the only place scenes enter theme.py, and `show_scenes` in `gizz_viz.py` reads `BAND_SCENES` directly. Decide how overrides reach `show_scenes` (see risks).

**NEUTRAL** (`gizz_ui.py:58`): list of four tuples `[(255,190,40),(244,244,236),(96,96,120),(18,18,26)]`. It matches SPEC line 84. SPEC says the neutral scene is `swirl`, and `neutral_art()` hard-codes it.

**`_hsv(h, s, v)`** (`gizz_ui.py:60-64`):
- `i = int(h*6) % 6`, `f = h*6 - int(h*6)`, and `p, q, t` are the usual values.
- It returns `(round(r*255), round(g*255), round(b*255))`: **Python `round`, not `int`**, so it is banker's rounding on exact .5 and returns Python ints.
- It does not use `colorsys`. Port it as is.

**`band(collection)`** (`gizz_ui.py:66-76`):
- It returns the 3-tuple `(name, accent, palette)` and never returns the year range. The year range is read separately in `dial()` at line 346 via `BANDS.get(...)[3]`. That lookup falls back to `(min(year_counts), max(year_counts))`, so unknown bands have no stored year range.
- A known collection returns the table's own objects, not copies. The palette is the same list instance each call.
- Unknown path:
  - `h = (seed(collection) % 360) / 360.0` where `seed` is `gizz_viz.seed` (md5 of `str(collection)`, first 8 hex digits as int). `seed(collection)` joins the single part, so it is md5 of the bare name.
  - `if 0.10 < h < 0.16: h += 0.08`. The comparison is strict, and the nudge is applied once. The result lies in (0.18, 0.24). `h` is not wrapped modulo 1 afterwards, but 0.24 < 1 so it never needs to be.
  - `acc = _hsv(h, 0.70, 1.0)`.
  - `pal = [_hsv(h,0.80,0.95), _hsv((h+0.5)%1, 0.55, 1.0), _hsv((h+0.25)%1, 0.75, 0.75), _hsv(h, 0.6, 0.18)]`. The `%1` is applied to the nudged `h`.
  - `name = "".join(" " + c if c.isupper() and i else c for i, c in enumerate(collection))`. A space goes before every uppercase letter after index 0, **so consecutive capitals each get a space** (`"JRAD"` would become `"J R A D"`; `"TimeMachine"` becomes `"Time Machine"`, `"Osees"` stays `"Osees"`, `"AllmanBrothers"` becomes `"Allman Brothers"`). The brief's "CamelCase split" has to mean exactly this expression, not a regex.
  - Returns `(name, acc, pal)` with the palette as a list of tuples.
- SPEC line 86 says "hue = md5(collection) mod 360, nudged away from amber", consistent with the code. The "amber band" in the brief's Bands test is h in (0.10, 0.16) of the pre-nudge hue. The post-nudge hue can still land at 0.16 < h < 0.18 only if the pre-nudge was 0.16 exactly (not nudged, and `0.16` is not strictly less), so the test should check the final accent's hue against the interval the reference excludes (0.10-0.16 exclusive), not the nudge's output range.
- There is **no `NEUTRAL`-aware path**: `band("TimeMachine")` is just another unknown band. `neutral_art()` passes `palette=NEUTRAL` explicitly.

**Overrides for `band()`** are a new feature, not in the reference. The brief's wording: "overrides mapping (screen name, accent, palette, scenes, year range per collection) that wins over the built-in table." Open questions are listed under risks. The signature `band(collection, overrides=None)` must keep returning `(name, accent, palette)` with no overrides, to match the reference exactly. Year range and scenes then need separate accessors.

## 2. records.py

All in `gizz_ui.py:78-109`.

**Module state:** `_art = {}` (line 79). `pi_bench.py:39` calls `ui._art.clear()`, so the port must expose a way to clear it, e.g. `_ART` or a `clear_cache()`. The brief requires `art()` to be "cached per collection, date, scene".

**`art(collection, date=(0,0,0), palette=None, scene=None)`** (lines 80-88):
- Key is `(collection, tuple(date), scene)`, with `scene` being the **argument as passed (possibly None)**, taken before the default is resolved.
- **The palette is NOT in the key.** Any later call with a different palette for the same key returns the first palette's art. `neutral_art()` avoids it by using a unique collection name. List menus pass `palette=row.get("palette")` for `"TimeMachine"` (render_all line 37), same key. Keep the quirk (pixel exactness), but note it in the docstring.
- Scene choice when `scene is None`: `viz.show_scenes(collection, date)[0]` if `any(date)`, else `viz.BAND_SCENES.get(collection, viz.GENERAL)[0]`. `any(date)` is false only for `(0,0,0)`.
- Body: `viz.texture(scene, collection, date, palette or band(collection)[2])`. Defaults to `n=200, t=0.0`. Note `texture` is called with the raw `date` (the tuple the caller passed, not `tuple(date)`), and `make_scene` does `seed(collection, *date, name, track)`, so the tuple vs list does not change the seed (both are stringified element by element). Dates must be ints for `str()` to match.
- Returns a 200x200 RGB `PIL.Image` (from `Image.fromarray` of a uint8 (200,200,3) array, mode inferred).
- Fully depends on `gizz_viz`: `show_scenes`, `BAND_SCENES`, `GENERAL`, `texture`. So records.py imports from `timemachine.ui.viz` and `.scenes`, plus `theme.band`.
- Mutable: the cache returns the **same Image object** every time. `record()` only reads it (`tex.rotate(...)` returns a new image), but anything that paints on it would corrupt the cache.

**`neutral_art()`** (line 89): `art("TimeMachine", palette=NEUTRAL, scene="swirl")`. Key `("TimeMachine", (0,0,0), "swirl")`. Date is `(0,0,0)`, so the seed is `seed("TimeMachine",0,0,0,"swirl",0)`.

**`record(tex, R, rot=0.0, ring=None, label=True)`** (lines 91-106). Returns an RGBA `PIL.Image` of 2R x 2R. Steps, in order:
1. `n = tex.width; d = n / 1.3`. `d` is a float (153.846... for n=200).
2. `im = tex.rotate(-math.degrees(rot), resample=Image.BICUBIC)`. Rotation is about the centre, no `expand`, fill black. Counter-clockwise angle in PIL, so the negation gives clockwise turn.
3. `im = im.resize((2R, 2R), Image.LANCZOS, box=((n-d)/2, (n-d)/2, (n+d)/2, (n+d)/2))`. The `box` is float and non-integer (about 23.077..176.923). This is a Pillow resampling-with-box call, so the exact output depends on the Pillow version's resampler (hence the brief's "1 level per channel" allowance).
4. Geometry: `yy, xx = np.mgrid[0:2R, 0:2R]` (int64). `x = xx + .5 - R; y = yy + .5 - R` (float64). `dist = np.hypot(x,y); r = dist/R`.
5. Sheen: `np.clip(np.cos(2*(np.arctan2(y,x) + 0.9)), 0, 1) ** 6 * np.clip(r*1.2, 0, 1)`. Note the operator order: `clip(...) ** 6` binds before `*`. The sheen is fixed in screen space, so it does not rotate.
6. `col = np.asarray(im, np.float32) * 0.82 + sheen[..., None] * 70`. The first term is float32 times a Python float (stays float32), but adding the float64 sheen term promotes the sum to **float64**.
7. `col *= np.clip(1.15 - 0.35*r, 0, 1)[..., None]`. In-place on a float64 array.
8. If `label`: three composited discs, each `col = col*(1-edge(rad)) + colour*edge(rad)`:
   - `edge = lambda rad: np.clip(rad*R - dist + 0.5, 0, 1)[..., None]` (soft edge, 1 px wide).
   - Ring disc at rad 0.20 with colour `ring or (200,200,200)`, as `np.float32` array.
   - Dark label disc at rad 0.165 with `(8,8,12)`.
   - Spindle at rad 0.035 with `(230,230,230)`.
   - Order matters: ring, then dark, then spindle.
   - The `label=False` path (mini records) skips all of it, so there is no ring, label or spindle.
9. Alpha: `a = np.clip(R - dist + 0.5, 0, 1) * 255` (float64).
10. `Image.fromarray(np.dstack([np.clip(col, 0, 255), a]).astype(np.uint8), "RGBA")`. **`astype(np.uint8)` truncates** (floor for positives), it does not round. The port must keep the truncation and the `"RGBA"` mode argument (see risks on Pillow).
- The `ring` argument is an accent tuple in `playing()`/`boot()`/`switching()`. `ring=None` gives grey (200,200,200).
- The `rot` argument is radians. `playing()` is called with `i * 0.1745` in the bench. `SPIN` in `gizz_ui.py:169` is `2*pi*(100/3)/60` rad/s, and STEP is `SPIN/20`, about 0.17453.

**`mini_record(collection, rot=0.0, palette=None, scene=None)`** (lines 108-109): `record(art(collection, palette=palette, scene=scene), 8, rot, label=False)`. A 16x16 RGBA image. It calls `art` with the default `date=(0,0,0)`, so it uses the band's first scene.

**Callers inside gizz_ui.py:**
- `art`: `_show_art` (181) as `art(s["collection"], s["date"])`; `switching()` (422) as `art(collection)`; `neutral_art` (89); `mini_record` (109).
- `record`: `playing()` line 249 (`R = REC_R = 50`, `ring=acc`); `boot()` 407 (`tex or neutral_art()`, R 50, `ring=ring`); `mini_record`; `render_all.py:130` (`record(art(c, dt), 50, 0.3, ring=band(c)[1])`).
- `mini_record`: `collecting()` 436 (`mini_record(c, rot if i == done else 0)`), `list_menu()` 478 (with `palette=row.get("palette")`, `scene=row.get("scene")`).
- Not part of this build: `zoomed_record` (183-202) re-implements the same lighting with its own variants, so the brief lists only `art`, `neutral_art`, `record`, `mini_record`.

**Float and rounding traps for a pixel-exact port:**
- Keep float64 for `sheen`, `dist`, `r`, `col` (do not "optimise" to float32). The float32 `np.asarray(im, np.float32)` first term is promoted by the float64 sheen term.
- Keep truncation (`astype(np.uint8)`), not rounding, on the final cast.
- Keep the `"RGBA"` mode argument and the `d = n/1.3` float box. Do not integer-round the box.
- Keep `np.arctan2(y, x)` argument order and the `+ 0.9` offset.
- `Image.BICUBIC` / `Image.LANCZOS` still exist in current Pillow as the `Image.*` aliases (the enum members were restored in 9.4+), but prefer `Image.Resampling.*` only if the supported Pillow range allows it. `python_requires>=3.6` and the lock pins Pillow 10.1.0, so the `Image.*` names are safe either way. I did not verify the Pillow 12/13 state of these aliases.
- No module-level side effects besides the `_art` dict and, in `to_panel`, the `_BAYER` array.

## 3. to_panel(im, x0, y0)

`gizz_ui.py:112-122`.

- `_BAYER = np.array([[0,8,2,10],[12,4,14,6],[3,11,1,9],[15,7,13,5]]) / 16 - 0.5` is a float64 4x4 (module-level array). Values run from -0.5 to 0.4375.
- Signature `to_panel(im, x0=0, y0=0)`. **Argument order is (im, x0, y0)**, i.e. x first, then y.
- `viz.bayer_map(h, w, y0=0, x0=0)` (`gizz_viz.py:42`) takes **y0 before x0**, and returns the uint8 index 0..15, not the offset. The same slicing `[y0%4 : y0%4+h, x0%4 : x0%4+w]` is used in both. Both anchor to screen coordinates.
- Behaviour:
  1. `a = np.asarray(im.convert("RGB")).astype(np.float32)`; `h, w = a.shape[:2]`. Accepts any PIL mode (RGBA is flattened by `convert("RGB")`, which drops the alpha without compositing).
  2. `b = np.tile(_BAYER, (h//4+2, w//4+2))[y0%4:y0%4+h, x0%4:x0%4+w][..., None]`.
  3. For each channel with bits (5, 6, 5): `st = 255 / ((1<<bits) - 1)` (Python float: 8.2258... or 4.0476...); `out[...,c] = np.clip(np.round((a[...,c] + b[...,0]*st) / st), 0, (1<<bits)-1) * st`.
  4. `out` is `np.empty_like(a)`, so **float32**. `a[...,c]` is float32 plus `b*st` float64, which gives float64 arithmetic, then it is stored into float32.
  5. `Image.fromarray(out.astype(np.uint8))`. **Truncation to uint8** of `level * st`, e.g. level 31 * (255/31) may land at 254.99997 in float32 and truncate to 254 rather than 255 (not checked by running; check in the parity tests that white maps to 255).
- It differs from `viz.rgb_to_panel` (`gizz_viz.py:308-311`), which uses integer `r*255//31`. The two are not guaranteed to match, and the brief says to port `to_panel` as it is. Do not replace it with `rgb_to_panel`.
- `np.round` is half-to-even.
- The reference parity data in `reference/screens/*.png` is **already panel-converted**. `render_all.py:100-101` does `im = to_panel(fn()); im.save(...)`. The anim strips are as well (`render_all.py:152`, `to_panel(f)` inside `strip`).
- So `to_panel(reference_png)` is a second dither of already-quantised pixels. It is deterministic but not idempotent. Re-dithering a level 8 pixel (8 = trunc(8.2258)) gives (8 + b*8.2258)/8.2258 = 0.97 + b, which rounds to 0 or 1 depending on the Bayer cell, so the output differs from the input. It is a usable deterministic input, but it exercises a double-conversion, not the real use.
- **Better parity input** for a fixture generator: the pre-conversion image, e.g. `gizz_ui.playing(GD, 0.4)` (the `fn()` in the SCREENS table) or a synthetic gradient. The generator must run with `design/` on `sys.path` so `import gizz_ui` and `import gizz_viz` work (they use bare imports). Importing `render_all` is a poor choice: it does `os.makedirs` for `reference/` and `review/` at import (lines 17), so it would create `review/`, which the owner excluded.
- Test the offset case with e.g. `to_panel(im, 84, 0)` and `to_panel(im, 1, 3)` (x0, y0 not multiples of 4).

## 4. Fonts

**Files** (`assets/fonts/`), from the Glob and SPEC:
- `LeagueGothic-Regular.ttf`: League Gothic Regular, TTF, 22 KB (SPEC:23). Condensed display face.
- `Inter-Bold.otf`, `Inter-SemiBold.otf`, `Inter-Medium.otf`: Inter, OTF, Latin subset, about 81 KB each (SPEC:23).
- I could not get exact byte sizes (no shell). SPEC gives the rounded figures above. The brief says no file in the package is over 490 KB.

**Licences** (`assets/licenses/`):
- `Inter-OFL.txt` line 1: "Inter, Copyright 2016-2023 The Inter Project Authors (https://github.com/rsms/inter)"; line 2: "Subset to Latin glyphs for size. Licensed under the SIL Open Font License 1.1".
- `LeagueGothic-OFL.txt` line 1: "Copyright 2020 The League Gothic Project Authors (https://github.com/theleagueof/league-gothic)"; line 3: SIL OFL 1.1.
- The brief's README attributions (League Gothic: The League of Moveable Type; Inter: Rasmus Andersson) are not in the licence files, which name "The League Gothic Project Authors" and "The Inter Project Authors". The README can use the licence wording and add the brief's names.
- The repo's `LICENSE` is GPL-3.0 (brief), unchanged here.

**How the reference loads them:** `ImageFont.truetype(os.path.join(FONTS, file), size)` through the cache `_fc` (`gizz_ui.py:33-41`), paths relative to `design/assets/fonts`. The brief and SPEC:644 ("load once at start from `timemachine/fonts/`") have the port use `pkg_resources.resource_filename("timemachine.fonts", name)`, as in `controls.py:814-819`. Cached per `(file, size)`. `render_all.py:108` also loads `Inter-Bold.otf` at 15 and 14 directly for contact sheets (not in scope).

**Sizes and weights in use**, from SPEC:94-98 and the code:
- DISPLAY (League Gothic Regular): 58 (travel year), 54 (collecting count), 42 (dial reels), 40/36/32 (year range and confirm question 40/34/30), 30 (boot title, notice; 24 for three lines), 24/21/18 (list rows, auto-shrink), 24 (menu rows), 23 (playing month-day), 22 (confirm rows), 40 (playing year).
- TEXT SemiBold (default): 14 (track title, status), 13 (dial venue), 12 (info values).
- TEXT Medium: 12 (secondary), 11 (menu values, dial now-playing).
- TEXT Bold (via `LABEL()` = 11): labels, chips, counters; 10 for the Sonos room (`gizz_ui.py:238` `TEXT(10, "Bold")`), 13 for travel chip (`gizz_ui.py:369` `TEXT(13, "Bold")`). **SPEC:98 lists Bold only at 11 (and 10) and does not mention the 13 on the travel chip**, so SPEC and code differ there (code wins for pixels).
- Only these four files exist, so `TEXT(size, "Regular")` or any other weight raises `OSError` from `truetype`.

**Baseline and glyph notes:**
- The code draws League Gothic with baseline anchors (`anchor="ls"`, e.g. `(4, 34)`, `(4, 64)`; reels `"ms"/"ls"/"rs"` at y 33 in a 36 px tile), and Inter text with the default `la` anchor at the top. SPEC:104 states left margins and baselines (e.g. SPEC:274, 286, 304, 435).
- SPEC says nothing about missing glyphs. The Inter files are a **Latin subset** and `gizz_ui.py` uses non-ASCII characters: `"…"` in `fit()` (128-129), the Unicode minus `"−"` in `playing_ui` (line 228), and the en dash in `"1977–79"` (render_all line 60). I could not check the font cmaps, so whether the subset covers U+2026, U+2212 and U+2013 is **unverified**. A "Fonts" test should draw or `getmask` those three characters rather than just load each file. Real track and venue names can contain accents.

## 5. tools/pi_bench.py

**Structure** (`tools/pi_bench.py:1-89`): a script with top-level code and no `if __name__ == "__main__"` guard, no `main()`.

**What it imports and needs that this build lacks:**
- Line 12: `sys.path.insert(0, <tools>/..)`. In the repo this puts the repo root on the path, so `import timemachine.ui...` works from the repo root.
- Line 14-15: `import gizz_viz as viz`, `import gizz_ui as ui`.
- `ui.band(...)[2]` (line 20): from `timemachine.ui.theme`.
- `viz.to_panel_bytes`, `viz.SCENES`, `viz.make_scene`, `viz.to_rgb`: all in the brief's `viz.py` and `scenes.py` list.
- `ui.art(SHOW["collection"], SHOW["date"])` (line 36): in `records.py`. Note `tex` is unused afterwards (assigned and never read), but the call warms the art cache.
- `ui._art.clear()` (line 39): private cache access, needs an equivalent.
- `ui.to_panel(...)` (lines 37 and 86): in `viz.py` per the brief.
- `ui.playing(...)` (lines 37 and 86): **not in this build**. It is used for the record timing and for the closing frame pushed to the screen.

**"The record spin frame on the 76x66 spin box" in `gizz_ui.playing`:**
- `SPIN_BOX = (84, 0, 76, 66)` (`gizz_ui.py:167`): x 84, y 0, w 76, h 66. `REC_C, REC_R = (136, 34), 50` (line 166). The record is therefore 100x100, drawn centred at (136, 34), so its bounding box is x 86..186, y -16..84. It overflows both the screen's right edge (160) and top (0), and in the box only the part inside x 84..160, y 0..66 is kept.
- `playing(s, rot, ...)` (lines 243-256) builds an RGB black 160x128 image, `rc = record(_show_art(s), REC_R, rot, ring=acc)`, optionally dims stop/ended states, and `im.paste(rc, (REC_C[0]-REC_R, REC_C[1]-REC_R), rc)`, i.e. paste at (86, -16) using the RGBA as mask. Then with `ui=1.0` it composes `playing_ui` (the text overlay layer): the band label with `backed=True` (black rectangle behind it, which reaches x to the label's right), the date text `MON D` (DISPLAY 23, baseline y 34, x 4) and year (DISPLAY 40, baseline y 64, x 4), then a black panel from y 66 down, venue, track, status icon, progress.
- So the 76x66 crop contains: the top-right part of the record, whatever part of the date/year text and the artist label spills into x >= 84 (the label's backing rectangle `b[2]+4` can reach into it for long names; the day text and year are narrower), and the black panel starts at y 66 (outside the crop). The crop does not include the progress bar.
- So the bench's `rec` timing = `playing()` full frame composition + crop + `to_panel` of the 76x66 crop at offset (84, 0), `np.asarray`. 30 iterations, `rot = i * 0.1745`.
- The brief's replacement: time `records.record()` on the 76x66 box instead. To keep the number meaningful, replacement code should do: `record(tex, 50, rot, ring=acc)` -> paste on a black 76x66 (or 160x128 and crop) at the offset (86-84, -16) = (2, -16), then `to_panel(box, 84, 0)`. Without the paste and crop the timing would drop the pasted-mask work, so say in the output what is timed. Note the cost model differs from the reference's (no text layer).
- The brief says "its final still is a scene frame". Replace line 86 `disp.image(ui.to_panel(ui.playing(SHOW, 0.4)))` with e.g. a scene frame through `to_panel_bytes`/`to_rgb`. Note `disp.image(...)` is given an image the driver rotates itself (rotation=ROT), unlike `push()` which sends bytes in the panel's own order, so a scene frame needs `Image.fromarray(viz.to_rgb(sc, sc.frame(t)))` (as lines 70-71 already do) rather than raw bytes.
- SHOW is `collection="GratefulDead", date=(5,8,1977), venue=..., track="Morning Dew", n=12, N=22, frac=0.3, sbd=True`. It lacks `tapes`, `room`. The keys not needed once `playing` is gone (`venue, track, n, N, frac, sbd`) can be dropped or left; only `collection` and `date` are needed by the remaining calls.

**Bench flow:**
- `ROT = 270 if "--flip" in sys.argv else 90` (line 19). `COLORS = ui.band(...)[2]`.
- `ms(fn, n=60)`: calls `fn()` once for warm-up, then `n` times `fn(i)`, returns mean ms. Note the warm-up call passes no arg and the lambdas use `i=0` defaults.
- Scene loop (lines 32-35): `for name in viz.SCENES` (insertion order: swirl, sunburst, plasma, oil, kaleido, nonagon, ripple, tunnel, trails): `make_scene(name, collection, date, COLORS)` then `ms(frame_bytes(sc, 3 + i/20))`, where `frame_bytes` = `viz.to_panel_bytes(sc, sc.frame(t), ROT)`. 60 frames per scene, nine scenes.
- Record timing (37-38), then art timing (39-40): clears the cache and rebuilds one `art(...)`, timed in ms.
- `lines` list holds the "paste this back" text. `--screen` appends `push ms` and one fps line per scene.

**Hardware calls (`--screen` only, lines 44-86):**
- Imports `board`, `digitalio`, `adafruit_rgb_display.st7735 as st7735`, `PIL.Image`. These fail on the Mac, and the `--screen` path is not run there.
- `bgr()` helper (49-55): `--bgr` / `--rgb` flags, else reads `~/.screen_desc` for a line starting with `bgr` and containing `true`, else False.
- `st7735.ST7735R(board.SPI(), rotation=ROT, cs=None, dc=digitalio.DigitalInOut(board.D24), rst=digitalio.DigitalInOut(board.D25), baudrate=40000000, width=128, height=160, bgr=bgr())`. Unlike `controls.py:791-803`, no `x_offset`/`y_offset` (psychedelic-row panels would be mis-framed, and `upside_down` is only via `--flip`).
- `gpiozero.LED(19, initial_value=True)` for the backlight, failures only print a message (so on a unit where the service holds the pin it just warns).
- `disp._block(0, 0, 127, 159, data)` pushes the whole screen, and `disp.image(still)` is the stock path. **`_block` is a private driver method** and has to exist in the installed `adafruit_rgb_display` version.
- Plays each scene for 6 s with a 50 ms budget (`time.sleep(max(0, 0.05 - dt))`), printing fps and worst frame ms.
- The test harness fakes `board`, `digitalio`, `adafruit_rgb_display`, `gpiozero` (brief), but `--screen` is not run on the Mac.

**What "imports and its math-only path runs" needs from a test:**
- The script has top-level code (no `main()`), so import = run. The test must therefore run it via `subprocess` (`python tools/pi_bench.py` from the repo root with the venv python, with a 60 s timeout, assert exit code 0, and the "--- paste this back ---" marker plus one `scenes ms:` line in stdout) or `runpy.run_path(..., run_name="__main__")` with `sys.argv` patched (clean `sys.argv` without `--screen`) and stdout captured. The script mutates `sys.path` at line 12 (inserts the repo root, harmless).
- Both need `timemachine.ui` importable (repo root on `sys.path`, or `PYTHONPATH`), numpy and Pillow installed in the test venv. A subprocess does not inherit the pytest-faked modules, which is fine since the math path touches no hardware imports as long as `import timemachine.ui` pulls none (it must not import `timemachine.controls`).
- Consider restructuring the port into a `main()` behind `if __name__ == "__main__"` to make it testable and safe to import. That is allowed (the brief says "ported ... keeps its flags"), and the brief's test says "imports and its math-only path runs", which a guard plus `main()` makes clean. That is the implementer's call; flag it.
- Runtime: 9 scenes x 61 frames plus 31 record frames plus art. Trails steps its history in 1/20 s ticks (`gizz_viz.py:255-258`), so the bench's first call at `t=3` is a catch-up of about 5 s of history. The 60 s budget is a Mac figure I could not measure, so the build should time it.

## Risks and unknowns

**Behaviour-level (the owner would notice):**
1. **`art()` ignores the palette in its cache key** (`gizz_ui.py:83`). Two calls with different palettes but the same `(collection, date, scene)` return the first one's art. Keeping it is needed for pixel parity. The `ui.json` override palettes (build 5) will go stale in the cache, within one process, if palettes change at runtime. This is for the later build to decide, but records.py should say so.
2. **Overrides and scenes.** The brief puts `scenes` in the `band()` overrides, but `band()` returns only `(name, accent, palette)`, and scene lists live in `gizz_viz.BAND_SCENES`, consumed by `show_scenes()` and `art()`. Unknown: does `show_scenes`/`art` take the overrides too? A palette override also changes `art(collection)` through `band(collection)[2]` only when the caller passes it (`art` calls `band(collection)` with no overrides, so overrides never reach the art unless `art` gets a parameter). The brief gives no signature. The implementer has to pick one, and tests must confirm "no overrides = reference".
3. **Year range for unknown bands**: the reference gives no stored range, `dial()` falls back to the archive's min/max. `band()` returns no range, so an overrides "year range" needs a separate accessor (e.g. `year_range(collection)` returning `None` for unknown bands). SPEC:87 says to prefer the archive's real range where known.
4. **Brief vs SPEC vs code (conflicts):**
   - SPEC:98 gives Bold at 11 (10 for Sonos) only, while code also uses Bold 13 (`gizz_ui.py:369`).
   - Brief says `LABEL()` is a loader; code `LABEL()` is `TEXT(11,"Bold")` (agrees).
   - The brief's `to_panel` list item sits under `viz.py`, with `_BAYER` as a second Bayer table next to `viz._BAYER4`/`bayer_map`. The two are equal in values (`_BAYER` = `_BAYER4/16 - 0.5` in float64), but the reference computes them separately. Do not merge them unless the float results are identical (`bayer_map(...).astype(np.float32)/16.0 - 0.5` in `quantize565` is float32; `to_panel` uses float64).
   - The brief's attribution names (The League of Moveable Type, Rasmus Andersson) are not in the licence files (see section 4).
   - SPEC:87 says "first to last year in the archive for unknown bands"; the brief's table field is a year range for known bands only.
   - SPEC:634 calls `to_panel` and `rgb_to_panel` both "panel conversion"; they differ numerically (float truncation vs integer divide) as noted above.
5. **Missing glyphs** (…, −, –) in the Latin-subset Inter files: unverified. Not a pixel parity risk for this build, but a visible hole for builds 3-5 if the subset lacks them.
6. **Pi fonts and the `FreeType` build**: the reference PNGs were rendered on the designer's FreeType (SPEC:659). Text is outside this build's parity list, so only the "each font loads" test applies.

**Implementation details:**
- `import theme` needs `seed` from `viz` (`gizz_ui.py:18`), and `records` needs `viz.texture/show_scenes/BAND_SCENES/GENERAL`. Keep the import order `viz` -> `scenes` -> `theme` -> `records`, and avoid a cycle if `viz.py` ever imports theme (the reference viz imports nothing from ui).
- `gizz_viz.show_scenes` and `make_scene` do not take overrides (`gizz_viz.py:276-283`).
- The fixture generator needs `sys.path` with `design/` and must not import `render_all` (creates `reference/`, `review/` at import).
- `Image.fromarray(arr, "RGBA")` (`gizz_ui.py:106`): the Pillow `mode` argument was deprecated in 11.3.0 and partly restored in 12.0.0 (deprecated only when it changes the data type), per [Pillow deprecations](https://pillow.readthedocs.io/en/stable/deprecations.html). I did not confirm what Pillow 13 (due 2026-10-15) does with it, and today is 2026-12-13, so check the installed Pillow in `~/.venvs/gizzstream` and the Pi's apt Pillow. The `mode`-free alternative `Image.fromarray(arr)` infers RGBA from a (h,w,4) uint8 array and gives the same image.
- Pi Pillow: Trixie apt `python3-pil` (version not checked) can differ from the Mac's, hence the brief's 1-level tolerance for resampled images.
- `fit`, `wrap`, `shrink`, `label`, `chip`, `clean_track` and the rest of gizz_ui.py (`gizz_ui.py:125-163` onward) are not in this build.
- `setup.py` `package_data` is keyed on `"timemachine"` with relative paths, so add `fonts/LeagueGothic-Regular.ttf`, `fonts/Inter-Bold.otf`, `fonts/Inter-SemiBold.otf`, `fonts/Inter-Medium.otf`, `fonts/licenses/Inter-OFL.txt`, `fonts/licenses/LeagueGothic-OFL.txt`. `timemachine/fonts/licenses/` has no `__init__.py`, so `resource_filename("timemachine.fonts", "licenses/...")` still works through the `timemachine.fonts` package.
- `python_requires=">=3.6"` and the reference uses f-strings and Python 3.6-compatible syntax, nothing newer found in the files I read (I read all of `gizz_ui.py`, and the first 60 and last 130 lines of `gizz_viz.py`).

Not read by me (covered by the other discoverers): the rest of `gizz_viz.py` (scene classes, `Palette`, `Geom`), `test/` and the harness, `docs/`.
