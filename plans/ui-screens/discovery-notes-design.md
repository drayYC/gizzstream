# Discovery report: design package for ui-screens (Phase 1, area: DESIGN PACKAGE)

Method: read-only. I read BRIEF.md, gizz_ui.py, render_all.py, SPEC.md in full. I read gizz_viz.py in part (names, Trails, scene lists), plus `timemachine/ui/{records,theme}.py` and parts of `viz.py`. I ran nothing, so every claim about pixels, timing and md5-derived values is NOT CHECKABLE by me. Paths are under `/Users/drayensor/dev/gizzstream/`. D = `plans/ui-engine/design/`.

## Brief claims checked (my area)

| Brief claim | Verdict | Evidence |
|---|---|---|
| Design package at `plans/ui-engine/design/` with `gizz_ui.py`, `render_all.py`, `reference/screens` (46), `reference/anim` strips A1, A2, A3, A12, A13, A14 | TRUE | Glob lists 46 screen PNGs and exactly six `*-strip.png`: `A1-record-spin`, `A2-travel`, `A3-landing`, `A12-reel-roll`, `A13-opening`, `A14-closing`. `SCREENS` in render_all.py:48-95 has 46 entries. |
| `gizz_ui.py` is the pixel source of truth (GZ-D-025) | TRUE | SPEC.md:19; docs/UI.md:15. SPEC itself never numbers it GZ-D-025 (SPEC §10 stops at GZ-D-020). |
| Ruling 1: `text.py` gets `fit, wrap, shrink, label, chip`, `clean_track`, `tape_row`+`SOURCES` | TRUE | gizz_ui.py:125-163, 527-533. |
| Ruling 1: `screens.py` gets boot, switching, collecting, dial (+reels), travel, travel_years, landing, playing_ui, playing, scene_for, scene_frame, ambient, opening, closing, hold_bar, main_menu, list_menu, confirm, info, notice, tape_list | TRUE | Every one exists (lines 404, 418, 425, 302, 362, 374, 382, 211, 243, 260, 269, 273, 389, 396, 204, 453, 468, 492, 504, 514, 535). Nothing public is missing. Not named in the list: constants `REC_C, REC_R, SPIN_BOX, PANEL_Y, SPIN, SLOTS, REEL_Y, REEL_H` and private helpers `_status_icon, _progress, _show_art, _reel, _menu_frame, _scrollbar`. |
| Ruling 1: `zoomed_record` goes to `records.py` | TRUE (exists, gizz_ui.py:183) | It needs `REC_R`, `REC_C`, `_show_art`, `band`, `viz.FULL_R`, `W`, `H`, `BLACK`. See Gaps. |
| Ruling 2: reference passes plain dicts keyed `collection, date, venue, track, n, N, frac, sbd, flac, room, offline, tapes, year_text` | TRUE | I found exactly these 13 keys, no others (item 3). |
| Ruling 2: RowView = text, value, kind (item/muted/searching/back, default item), collection, palette, scene | TRUE with a caveat | list_menu reads `text, kind, collection, palette, scene` (gizz_ui.py:474-478). `back` is accepted but drawn exactly like `item` (only `"muted"` and `"searching"` are branched, :481, :485). |
| Ruling 2: main_menu's (title, subtitle) pairs become text and value | TRUE | gizz_ui.py:458 `for r, (t, v) in enumerate(rows[...])`. |
| Ruling 2: time and rotation are arguments | TRUE | `rot`, `t`, `i` are parameters everywhere. No clock read in gizz_ui.py. |
| Ruling 3: threshold from SPEC §9 (mean absolute difference under 2/255 per channel) | TRUE | SPEC.md:659. |
| Ruling 4: `render_all.py` holds the sample data and exact calls | TRUE | render_all.py:19-95. |
| Ruling 5: render tool makes "a 3x contact sheet" | DIFFERS | The reference makes 3x nearest-neighbour previews, one per screen (render_all.py:102). Its contact sheets are scale S=2, three sheets, 3 columns each, built by `contact_sheet(shots, path, cols=3, S=2)` (:106-115, :233-234). |
| Ruling 6: reel layout and roll, hold bar, S07 dimming, date format | TRUE | See item 3 and the SPEC comparison. |
| Ruling 7: "These rules change no reference screen" | TRUE by inspection | The sample titles are `Playing in the Band > Uncle John's Band > Morning Dew`, `The Dripping Tap`, `Audio Track`, `03 Chilly Water`, `Set Break`, `Morning Dew` (render_all.py:20-27, 74). None has an extension, URL or filename prefix. Item 5 has the hand traces. |
| Validation: "`travel_years` eases ... in 20 frames and holds" | DIFFERS in wording | `travel_years(from, to, frames=20)` returns exactly `frames` values and never "holds" (gizz_ui.py:374-380). The hold is the caller's `ys[min(i, 19)]` (render_all.py:164). |
| Validation: "nothing is drawn outside 160x128" | NOT CHECKABLE as stated | Every screen is a fixed 160x128 image and PIL clips. Only the output size can be asserted. Some rectangles go to `W` and `H` rather than `W-1` and `H-1` (:218 `(0, PANEL_Y, W, H)`, :280 `(0, top-16, W, 124)`). |
| Facts: `render_all.py` reproduces all 46 with mean difference 0 in about 0.4 s on Linux; Pillow 13.0.0, numpy 2.5.3 | NOT CHECKABLE | I cannot run code. |
| Facts: `viz.py` has `W, H = 160, 128` and `to_panel(im, x0=0, y0=0)`; `theme.py` has `band(collection, overrides=None)`, `year_range`, `NEUTRAL`, `DISPLAY/TEXT/LABEL`, `fmt_date`, `FONTS_DIR`; `records.py` has `art, clear_art, neutral_art, record, mini_record` | TRUE | viz.py:19, :253; theme.py:135, :164, :108, :34-46, :52, :21; records.py:15, 33, 38, 43, 71. |
| Facts: fonts in `timemachine/fonts/` | TRUE | Glob lists Inter-Bold/Medium/SemiBold.otf and LeagueGothic-Regular.ttf. |
| Facts: `timemachine/ui/` holds theme, viz, scenes, records, input | TRUE | Glob shows also `__init__.py` (so six files now, eight after the build). `tools/` holds only `pi_bench.py`, so "count 2" after the build is right. |

## Item 1. `gizz_ui.py` function by function

Imports and state. Imports are `math, os, re`, numpy, PIL `Image, ImageDraw, ImageFont`, `gizz_viz as viz`, and `from gizz_viz import seed` (:14-18). Module caches:
- `_fc` (fonts, :33), `_art` (:79), `_scenes` (:259), all unbounded dicts.
- `_art` is keyed `(collection, tuple(date), scene)`. The palette is NOT in the key, as in the package's records.py:22.
- `_scenes` holds live Scene objects, which can be stateful (see Trails below).

No clock, no random, no network. The only file reads are fonts (`ImageFont.truetype`, :37), found from `HERE/assets/fonts` (:21-22). `HERE`, `FONTS`, `W`, `H` are exported by `import *`.

**Constants**

| Constant | Value | Line |
|---|---|---|
| `W, H` | 160, 128 | :20 |
| `BLACK, INK, MUTE, FAINT, OFF, AMBER` | same as theme.py:13-18 | :25-30 |
| `MON`, `BANDS` (name, accent, palette, years), `NEUTRAL` | duplicates of theme | :43, 47, 58 |
| `REC_C, REC_R` | (136, 34), 50 | :166 |
| `SPIN_BOX` | (84, 0, 76, 66), used only by render_all | :167 |
| `PANEL_Y` | 66 | :168 |
| `SPIN` | 2π(100/3)/60 | :169 |
| `SLOTS` | [(3, 52), (60, 31), (96, 61)] | :289 |
| `REEL_Y, REEL_H` | 17, 36 | :291 |
| `SOURCES` | sbd, aud, mtx, matrix, fm | :527 |

**Helpers duplicated by the package**
- `_font`, `DISPLAY(size)`, `TEXT(size, weight="SemiBold")`, `LABEL()`.
- `fmt_date`, `_hsv`, `band(collection)`, `art`, `neutral_art`, `record`, `mini_record`, `to_panel`.
- Package differences: `band(collection, overrides=None)`; `art` calls `scenes.band_scenes(collection)[0]` instead of `viz.BAND_SCENES.get(...)`; `record` has a comment about `astype`.

**Text helpers** (go to `text.py`)
- `fit(d, t, f, w)` :125. Returns `t` if it fits. Otherwise it drops characters until `t + "…"` fits, then returns `t.rstrip(" ,>-") + "…"`. The rstrip means a cut after `>` or `-` loses it. A string that cannot fit even as "…" returns `"…"`. Pure.
- `wrap(d, t, f, w, lines)` :131. Splits on whitespace. When the next word will not fit on the last allowed line, it fits the rest (`cur + " " + rest`) with `fit`. Each output line is fitted again. Empty text returns `[""]`. A single word wider than `w` on a non-last line is fitted (truncated) on its own line. Pure.
- `shrink(d, t, sizes, w, face=DISPLAY)` :143. Returns a font object (the first size that fits, else the last). Pure.
- `label(d, xy, t, fill, anchor="la", backed=False)` :149. When `backed`, it draws a black rectangle `(b0-5, 0, b2+4, b3+2)` from `d.textbbox` before the text.
- `chip(d, x, y, t, bg, fg=BLACK)` :154. Rectangle `(x, y+1, x+w+5, y+12)` with `w = int(textlength)`. Text at `(x+3, y)`. Returns `x + w + 10`.
- `clean_track(title, n)` :158. See item 5.
- `tape_row(identifier)` :528. Returns a **tuple** `(source, rest)`. Tokens come from `identifier.split(".")`. The source is the first token (in order, including `toks[0]`) whose lowercase is in `SOURCES`, else `"RECORDING"`. `rest` is `".".join(t for t in toks[1:] if t.lower() not in SOURCES) or identifier`. Examples:
  - `gd1977-05-08.sbd.hicks.4982.sbeok.shnf` gives `("SOUNDBOARD", "hicks.4982.sbeok.shnf")`.
  - `gd1977-05-08.137684.sirmick.flac24` gives `("RECORDING", "137684.sirmick.flac24")`.
  - An identifier with no dot, or with only a source after the date, gives `rest = identifier`.

**Record and zoom** (`zoomed_record` goes to records.py)
- `zoomed_record(s, rot, k)` :183. Input `s` is a dict reading `collection` and `date` (via `_show_art`). Output is an RGB `Image` (undithered). It uses the module constants `REC_R, REC_C`, `viz.FULL_R`, `band(...)[1]` and numpy.
  - Smoothstep `e = k²(3-2k)`.
  - `R = 50 + (80-50)e`; center moves to (79.5, 63.5).
  - `side = 2*1.3*R`; the art is rotated by `-degrees(rot)` with BICUBIC, then resized to `round(side)` (BICUBIC), and pasted at `round(cx - side/2)` on black.
  - Lighting fades with `(1-e)`. The three label discs use accent, `(8,8,12)` and `(230,230,230)`, also scaled by `(1-e)`.
  - The edge mask is `clip(R*(1+0.3e) - dist + 0.5, 0, 1)`.
  - Final `astype(uint8)` truncates.
  - The cached art is not mutated: `tex.rotate` and `resize` return new images.
  - Unlike `record()`, the rotated image is not cropped to the 1/1.3 box and not Lanczos.
- Note the `dist` grid uses `xx + .5 - cx - .5`, so the center is the pixel index. At `k=0` the shape is not identical to `record()`. `playing()` therefore switches to `record()` when `k <= 0` (:247).

**Shared drawing pieces**
- `_status_icon(d, state, acc, y0=110)` :171. `play` is a triangle in the accent. `pause` is two amber bars. Anything else is a 9x9 MUTE square. The `y0` parameter is never passed by anyone (effectively constant 110).
- `_progress(d, frac, acc, thick=False, track=OFF)` :176. `y = 123 if thick else 125`. Track rectangle `(0, y, W-1, 127)`. Fill `(0, y, max(0, int(W*frac)-1), 127)` when `frac > 0`. A `None` frac raises TypeError.
- `_show_art(s)` :181 is `art(s["collection"], s["date"])`.
- `hold_bar(im, text, frac)` :204. **Mutates `im` in place** and returns it. It draws a black rectangle `(0,0,159,16)`, the label at (5,1) in AMBER, a track `(0,14,159,16)` in OFF, and a fill `(0,14,int(159*frac),16)` in AMBER. At `frac=0` the fill is still a 1-px column at x=0 because the coordinates are inclusive.

**Playing**
- `playing_ui(s, state="play", seek=None, pending=None)` :211 returns an RGBA layer. **`pending` is unused.** It also assigns `name, acc, pal` and `m, dd, y`, of which `pal` is unused.
  - Label is `band` name upper-cased, backed. `MON dd` is DISPLAY 23 at (4,34), year DISPLAY 40 at (4,64), both baseline `ls`.
  - It paints a black rectangle `(0,66,W,H)` on the layer. Venue is `fit(s.get("venue") or "Venue unknown", TEXT(12,"Medium"), W-10)` at (5,66).
  - States `stop` and `ended` use fixed lines and sub-lines. Other states use `wrap(clean_track(s["track"], s["n"]), TEXT(14), W-10, 2)`. Lines are drawn at y 80 and 95 (`80 + i*15`), and the sub-line at (5,95).
  - The icon is `"stop"` for stop or ended.
  - With `seek = (delta, pos, dur)`: chip `+Ns` or `−Ns` (U+2212) at x=17, AMBER, then `m:ss / m:ss` at `x-2`, then a thick progress with `pos/dur` (dur 0 raises ZeroDivisionError).
  - Without seek: `n/N` at (17,110), `x = 17 + int(textlength) + 6`. Chips are, in order, `SBD` and `FLAC` (accent) and `OFFLINE` (AMBER). Otherwise, if `room` is set, the room label uses LABEL if it fits in `W-7-x`, else TEXT(10,"Bold") at y 111, right-aligned at x=155, truncated by `fit`. Progress is drawn only for `play` or `pause`.
  - Note: for stop or ended the counter, chips and room are still drawn. Only the progress bar is dropped.
- `playing(s, rot=0.0, state="play", seek=None, ui=1.0, k=0.0)` :243. If `k > 0` it calls `zoomed_record`. Otherwise it pastes `record(_show_art(s), 50, rot, ring=acc)` at (86,-16). For `stop` and `ended` the RGB channels are scaled `int(v*0.45)` (alpha kept). If `ui <= 0` it returns here. Otherwise the layer is pasted, with alpha `int(a*ui)` when `ui < 1`. Never mutates the cache. `band` unused locals: `name`, `pal`.

**Ambient and scenes**
- `scene_for(s, step=0, name=None)` :260. Reads `collection`, `date`, and `n` (only when `step` is truthy). The home scene list is `viz.show_scenes(...)`. The name defaults to `names[step % len(names)]`. The seed track is `s["n"] if step else 0`. The key is `(collection, tuple(date), name, track)`, kept in module-level `_scenes`. Returns a live Scene.
- `scene_frame(sc, t)` :269. `idx = sc.frame(t)`, then `viz.fog(sc, viz.smooth_rgb(sc, idx))`, clipped, uint8. **`frame()` may carry history:** `Trails.frame` (gizz_viz.py:254-259) steps in fixed 1/20 s ticks from `last`, resets when `t < last` or the gap is over 5 s, and uses a tick counter for the "flash every sixth tick". Frames of a cached Trails scene therefore depend on the call sequence. I could not tell whether any sample show lands on Trails: GD's list is swirl, trails, oil, sunburst, and the home scene depends on an md5 seed. See Gaps.
- `ambient(s, t, sc=None, title=0.0)` :273. Uses `scene_for(s)` when `sc` is None. With `title > 0` it draws a caption layer: lines `wrap(clean_track(...), TEXT(14), W-10, 2)`, `top = 108 - 15*len(lines)`, black rectangle `(0, top-16, W, 124)`, `n/N` in the accent at `(5, top-14)`, date in MUTE at `(W-5, top-14)` via `fmt_date`, title lines at `top + 1 + i*15`. Alpha is `int(a*title)`. Then `_progress(d, s.get("frac", 0), acc, track=BLACK)`. Reads `date, collection, track, n, N, frac`.

**Dial**
- `_reel(text, color, old=None, p=1.0, direction=1, w=52, align="m")` :293. A tile `w x 36`. `off = round((1-p)*36)*direction`. Text baseline y=33 in the tile, DISPLAY 42, anchor `align+"s"`. The old value draws at `off - 36*direction` when `old is not None and p < 1`.
- `dial(s, show_days, year_counts, hot=None, settled=True, now_playing=None, footer="auto", top_left=None, hint=False, flash_off=False, roll=None)` :302. Reads `collection`, `date`, `tapes` (`.get(...,1) > 1`; `s['tapes']`), `year_text` (`.get("year_text", str(y))`), `venue` (`.get(...) or "Venue unknown"`). It also needs `show_days` (a set), `year_counts` (a dict), `roll` (tuple `(old, p, dir)`) and `now_playing` (a show dict).
  - **Year-reel switch:** it tests `textlength(parts[2], DISPLAY(42)) <= SLOTS[2][1]` (61). If true it uses three reels (month `r`, day `m`, year `l`). Otherwise it uses a single centered line, trying sizes 40/36/32 with `gap = round(9*size/48)`, baseline y=50, no roll. The `for ... break` leaves `f` at size 32 even if 32 does not fit.
  - The tapes label requires `not top_left and settled and has and tapes > 1`.
  - `hint` replaces the venue area entirely, even when not settled. Otherwise, when `settled`: `has` gives the wrapped venue at y 57+15i (TEXT 13, 2 lines); no shows that year gives `No shows in {y}` plus `Turn YEAR for more`; else `No show this date` plus `Press DAY for the next` (the second suppressed when `flash_off`).
  - Day dots use `mdays` with `y % 4 == 0` as the leap rule (1900 and 2100 would count as leap).
  - The footer `"years"` takes its range from the reference's own `BANDS.get(collection, (0,0,0,(min(year_counts), max(year_counts))))[3]`. The package has `theme.year_range(collection, overrides=None)`, which returns None for unknown bands (the fallback must be added), and which honours overrides. `max(year_counts.values()) or 1` and `min(year_counts)` raise on an empty dict.
  - Bars: `x0 = 5 + int(i*150/n)`, `x1 = max(x0, 5 + int((i+1)*150/n) - 2)`. `h = max(1, round(19*v/mx)) if v else 1`. The rectangle is `(x0, 124-h, x1, 124)`, **inclusive, so the tallest bar is 20 rows** (SPEC says 19).
  - Footer `"now"`: triangle (5,107)(5,117)(12,112) in the playing band's accent. `fmt_date` at (17,105) in LABEL. Title `fit(clean_track(p["track"], p["n"]), TEXT(11,"Medium"), W-5-tx)` in MUTE. `_progress(d, p.get("frac", 0), pacc)`.
  - `footer="auto"` resolves to `"now"` if `now_playing` is truthy, else `"years"`.

**Travel**
- `travel(s, t, year_shown, chip_text=None)` :362. Reads `collection`, `date`. Background is `scene_frame(scene_for(s, name="tunnel"), t)` (note `name` explicitly given, step 0, track 0). Year box is `rounded_rectangle(W/2-w/2-9, 30, W/2+w/2+9, 88)` radius 8, year at (80,59) anchor `mm`, DISPLAY 58. Chip is `chip_text or f"{MON[m-1]} {dd}"`, TEXT(13,"Bold"), rounded rectangle y 96-114 radius 5, text at (80,105) anchor `mm` in the accent. `name`, `pal` unused.
- `travel_years(from_year, to_year, frames=20)` :374. Frame i uses `t = (i+1)/frames` eased `1-(1-t)³`. Returns a list of `frames` ints, `round(...)` (banker's rounding on .5). Entry 0 is already 14.26% of the way. The last entry equals `to_year`.

**Landing, opening, closing** (:382-401)
- `landing(s, i, rot, last_travel)`: i<4 `Image.blend(last_travel, zoomed_record(s, rot, 1.0), (i+1)/4)`; 4-11 `playing(s, rot, ui=0, k=1-(i-3)/8)`; else `playing(s, rot, ui=(i-11)/4)`.
- `opening(s, i, rot, t=0.0)`: i<4 `playing(ui=1-(i+1)/4)`; i<14 `playing(ui=0, k=(i-3)/10)`; else `Image.blend(zoomed_record(k=1), ambient(s, t), (i-13)/8)`.
- `closing(s, i, rot, last_ambient)`: i<3 blend with `(i+1)/3`; i<9 `k=1-(i-2)/6`; else `ui=(i-8)/3`.
- All inputs are consumed, not mutated. `last_travel` and `last_ambient` are **undithered RGB** images. `Image.blend` requires matching mode and size.

**Boot, switching, collecting**
- `boot(rot, title=("TIME","MACHINE"), status=..., sub=..., tex=None, ring=AMBER, title_color=INK)` :404. Record via `record(tex or neutral_art(), 50, rot, ring=ring)` at (86,-16). Each title line is DISPLAY 30, baseline `30+32i`, x=4. A black box `(0, b1-2, b2+4, b3+2)` is drawn behind it only when `b2 > 84`. Then a black rectangle from y=66, status at (5,72) TEXT 14, sub at (5,90) TEXT 12 Medium MUTE.
- `switching(collection, rot)` :418. Splits `band(collection)[0].upper()` into two lines: all words but the last, then the last word; one word gives `[word, ""]`. If the first line exceeds 11 characters it uses `[words[0], rest]`. Calls `boot` with `tex=art(collection)`, `ring=acc`, `title_color=acc`. An empty collection name raises IndexError.
- `collecting(collections, done, rot, count)` :425. Uses `f"{count:,}"` (**no None path**), `n = len(collections)`, `step = min(19, 150 // n)` (n=0 raises), `mini_record(c, rot if i == done else 0)`, ring `(cx-11 ... cx+10)`, pending `(cx-8 ... cx+7)` in FAINT. Uses the band short name, `fit` at TEXT 14.

**Menus** (:441-536)
- `_menu_frame(title, pos, total)` returns `(im, d)`. Label row has the upper-cased title (MUTE) and `pos+1/total` right-aligned.
- `_scrollbar(d, top, visible, total, y0, y1)`. Returns early if `total <= visible`. Track `(158, y0, 159, y1)` in OFF. Thumb height `max(6, (y1-y0)*visible//total)`.
- `main_menu(rows, sel, acc, title="Menu", current=None)`. `rows` is a list of `(label, value)` tuples. `top = max(0, min(sel-1, len(rows)-3))`. Row y is `16 + r*37`. **`current` is a row INDEX.**
- `list_menu(title, rows, sel, acc, current=None, rot=0.0)`. `rows` is a list of dicts. Row y is `16 + r*27`. **`current` is the row TEXT, compared with the raw (not upper-cased) `row["text"]`.** `shrink(t, (24,21,18), W-x-22)`; `x = 28` when `collection` is truthy, else 7. `searching` rows ignore the shrink and draw DISPLAY 21 with `"." * (1 + int(rot) % 3)`. The scrollbar spans 16-123 (main_menu 16-125).
- `confirm(title, question, note, yes, sel, acc)`. It calls `_menu_frame(title, 0, 1)`, then paints a black rectangle `(120, 0, 160, 14)` to cover the "1/1". Question size comes from `shrink(..., (40,34,30), W-10)`, baseline y=50. Note at (5,56). Rows at y 76 and 102, 25 px tall.
- `info(pairs, acc)`. `acc` is accepted but **unused**. Rows at `16 + i*27`; the value is `fit(v, TEXT(12), W-10)`.
- `notice(title, message, hint=None, color=AMBER)`. Message is upper-cased. It starts at DISPLAY 30 (lh 30, 2 lines) and falls to DISPLAY 24 (lh 25, 3 lines) when 3-line wrap at 30 has more than 2 lines or the 2-line wrap contains "…". Baseline `16 + lh + lh*i - (6 if lh == 30 else 0)`. Hint is wrapped to 2 lines of TEXT 12 Medium MUTE, starting at y=96.
- `tape_list(identifiers, sel, acc, playing_index=None)`. `main_menu([tape_row(i) ...] + [("Back", "Keep the current tape")], sel, acc, title="Tapes", current=playing_index)`.

**Mutation and dead code summary**
- The only in-place mutation of an argument is `hold_bar` (it mutates `im`). All the rest are fresh images. Cached art and scenes are not mutated, except that Scene objects advance their own internal state when asked for frames (Trails).
- Unused or dead items: `playing_ui(pending=)`, `info(acc=)`, `_status_icon(y0=)` (never passed), the `name`/`pal` locals in playing, playing_ui, ambient, travel and switching, the `kind in ("muted",)` single-element tuple, and `neutral_art` called only by `boot`. `SPIN_BOX` and `SPIN` are used only by render_all.

**Dict keys read** ([] = KeyError on missing; .get = default)

| Key | Where | Access and default |
|---|---|---|
| `collection` | :181, 213, 246, 263, 266, 275, 308, 346, 364 | `[]` |
| `date` | :181, 214, 263, 265, 266, 282, 309, 369 | `[]` (unpacked as `(m, d, y)`; `tuple(date)`, `any(date)` in `art`) |
| `venue` | :219 (playing_ui), :331 (dial) | `.get("venue") or "Venue unknown"` (None and "" both give the default) |
| `track` | :222, 279; now-playing :357 | `[]`, but `clean_track` accepts None |
| `n` | :222, 232, 279, 281; scene_for :264 (only when `step`); now-playing :357 | `[]` |
| `N` | :232, 281 | `[]` |
| `frac` | :240, 285; now-playing :358 | `.get("frac", 0)` (None raises TypeError) |
| `sbd`, `flac`, `offline`, `room` | :234-239 | `.get(...)` truthy tests (`s["room"]` read only after the truthy test) |
| `tapes` | :313 | `.get("tapes", 1) > 1`, then `s['tapes']` |
| `year_text` | :314 | `.get("year_text", str(y))` |

The row dict keys are `text` (`[]`), `kind` (`.get`, default `"item"`), `collection`, `palette`, `scene` (`.get`, default None).

## Item 2. `render_all.py`

**Import side effects:** `os.makedirs` for `reference/screens`, `reference/anim`, `review/preview`, `review/anim` next to the file (:15-17). It does `from gizz_ui import *` (which re-exports `W, H, HERE, FONTS, BANDS, NEUTRAL, MON, REC_*`, `SPIN`, `SPIN_BOX`, `REEL_Y`, etc., but not the underscore names `_art`, `_scenes`, `_fc`).

**Outputs, all under `design/`:**
- `reference/screens/*.png` and `reference/anim/*-strip.png`: committed test references.
- `review/preview/*@3x.png`, `review/contact-sheet-{1,2,3}.png`, `review/scene-gallery.png`, `review/record-gallery.png`.
- `review/anim/*.gif` and `.mp4` (ffmpeg through `subprocess` when installed).
- `--no-anim` skips the anims. `__main__` writes everything; the process overwrites the committed references.

**Screens** are all `to_panel(fn())` saved as `{key}.png` (:97-104). The shared sample data (:20-46):
- `GD`: GratefulDead, (5,8,1977), long Barton Hall venue, a segue track, n 12, N 22, frac .3, sbd, tapes 9.
- `KG`: King Gizzard, (9,14,2024), `Living Room + Kitchen`, flac.
- `PH`: Phish (12,31,1995), `Audio Track`, flac, `Master Bedroom`.
- `WSP`: venue "", track `03 Chilly Water`, n 3, no flags.
- `OSEES`: unknown band, `Set Break`.
- `GD_YEARS` (no 1975), `MAY77` (19 days), `ALL = list(BANDS)`, `GD_ACC = band("GratefulDead")[1]`.
- `MAIN_ROWS` (9 tuples), `ARTISTS` (All bands with `collection="TimeMachine", palette=NEUTRAL, scene="swirl"`, then the 8 bands, then `Back` with `kind="back"`), `SPEAKERS_SEARCH`, `SPEAKERS`, `SPEAKERS_NONE`, `TAPES` (9 ids), `BOOT` (**defined, never used**).

The 46 calls (name: exact call, from render_all.py:49-94; lambdas):
```
S01-boot-wifi: boot(0.5)
S01b-boot-wifi-slow: boot(1.4, status="Still looking for Wi-Fi", sub="Check that the router is on")
S02-loading: boot(2.1, status="Loading shows", sub="Almost there")
S03-collecting: collecting(ALL, 6, 0.8, 23412)
S04a-dial-first-run: dial(GD, MAY77, GD_YEARS, hint=True)
S04b-dial: dial(GD, MAY77, GD_YEARS, hot=1)
S04b2-dial-rolling: dial(dict(GD, date=(5,9,1977)), MAY77, GD_YEARS, hot=1, settled=False, roll=("8", 0.5, 1))
S04c-dial-noshow: dial(dict(GD, date=(5,6,1977)), MAY77, GD_YEARS)
S04d-dial-noyear: dial(dict(GD, date=(5,6,1975)), set(), GD_YEARS, hot=2)
S04e-dial-while-playing: dial(dict(GD, date=(12,31,1978), venue="Winterland Arena, San Francisco, CA", tapes=6), {2,12,15,16,17,19,21,22,27,28,29,30,31}, GD_YEARS, now_playing=dict(GD, frac=.42))
S04f-dial-today: dial(dict(GD, date=(12,13,1980), venue="Long Beach Arena, Long Beach, CA"), {1,5,6,12,13,26,27,28,30,31}, GD_YEARS, top_left="TODAY IN HISTORY")
S15-dial-year-range: dial(dict(GD, year_text="1977–79"), MAY77, GD_YEARS)      # U+2013 en dash
S05-travel: travel(GD, 0.9, 1991)
S09-travel-random: travel(KG, 0.6, 2017, chip_text="RANDOM SHOW")
S06a-playing: playing(GD, 0.4)
S06b-playing-sonos: playing(KG, 1.2)
S06c-playing-generic: playing(PH, 2.6)
S06d-playing-noband: playing(OSEES, 0.9)
S06e-seek: playing(KG, 1.2, seek=(30, 761, 1082))
S06f-offline: playing(dict(WSP, offline=True), 0.3)
S06g-hold: hold_bar(playing(GD, 0.4), "HOLD: RANDOM SHOW", 0.6)
S07a-paused: playing(KG, 1.2, state="pause")
S07b-stopped: playing(GD, 0.4, state="stop")
S07c-ended: playing(PH, 2.6, state="ended")
S20a-ambient: ambient(GD, 4.0)
S20b-ambient-title: ambient(dict(GD, n=13, track="Morning Dew", frac=.02), 6.0, sc=scene_for(dict(GD, n=13), step=1), title=1.0)
S20c-ambient-gizz: ambient(KG, 5.0, sc=scene_for(KG, step=1))
S08-tape-list: tape_list(TAPES, 2, GD_ACC, playing_index=0)
S10a-menu: main_menu(MAIN_ROWS, 0, GD_ACC)
S10b-menu-scrolled: main_menu(MAIN_ROWS, 3, GD_ACC)
S10c-menu-end: main_menu(MAIN_ROWS, 7, GD_ACC)
S11a-artist: list_menu("Artist", ARTISTS, 1, GD_ACC, current="Grateful Dead")
S11b-artist-scrolled: list_menu("Artist", ARTISTS, 7, GD_ACC, current="Grateful Dead")
S11c-switching: switching("KingGizzardAndTheLizardWizard", 0.7)
S16a-speaker-searching: list_menu("Speaker", SPEAKERS_SEARCH, 1, GD_ACC, current="This box", rot=1)
S16b-speaker: list_menu("Speaker", SPEAKERS, 3, GD_ACC, current="Living Room")
S16c-speaker-none: list_menu("Speaker", SPEAKERS_NONE, 2, GD_ACC, current="This box")
S16d-speaker-set: notice("Speaker changed", "Living Room + Kitchen", "The music plays there now.", color=GD_ACC)
S17-sonos-missing: notice("Sonos", "Can't find Living Room", "Playing on this box instead.")
S18-fetch-failed: notice("Couldn't play", "This show didn't load", "Press SELECT to try again.")
S19-no-wifi: notice("No Wi-Fi", "Lost the connection", "Trying again. Music resumes on its own.")
S12-info: info([("Wi-Fi","Ensor Home 5G"),("IP address","192.168.1.42"),("Version","gizzstream 2.0 (7669dfe)"),("MAC address","dc:a6:32:4f:19:0b")], GD_ACC)
S13a-confirm-shutdown: confirm("Shut down", "Shut down?", "The music will stop.", "Shut down", 0, GD_ACC)
S13b-confirm-restart: confirm("Restart", "Restart?", "Back in about a minute.", "Restart", 1, GD_ACC)
S13c-shutting-down: boot(0.2, title=("SEE YOU","SOON"), status="Shutting down", sub="Unplug when it goes dark")
S13d-restarting: boot(0.9, title=("BE RIGHT","BACK"), status="Restarting", sub="Back in about a minute")
```
Notes on these calls:
- `S06c` and `S07c` use `PH` with track `Audio Track` (so the title shows `Track 7`).
- `S06f` shows `WSP` with an empty venue, which draws "Venue unknown". Its title `03 Chilly Water` with n=3 shows `Chilly Water`.
- `S04e` is the only call passing `now_playing`. Its `tapes=6` shows `6 TAPES`.
- `S04d` passes an empty `show_days` set, and the 1975 count is missing from `GD_YEARS`, which gives `No shows in 1975`.
- `S04b2` has settled=False and shows reels rolled mid-way (hot reel 1: old `"8"`, new `9`).
- `S11a` and `S11b` highlight rows 1 and 7 of 10; `current="Grateful Dead"` equals the row text.
- `S16c` has the muted row selected? No: `sel=2` is "Search again", row 1 is the muted one.

**Strips** (`strip(name, frames, box=None)` :149-153; each frame goes `to_panel(f)` on the FULL 160x128 frame, then `.crop(box)`; stacked with no spacing; `Image.new("RGB", (w, h*len(frames)))`):

| Strip | Frames | Box (x,y,w,h) | Size | Source |
|---|---|---|---|---|
| A1-record-spin | 36 (`turn = round(2π/STEP)`, STEP = SPIN/20 = 0.17453) | SPIN_BOX (84,0,76,66) | 76 x 2376 | `[playing(GD, i*STEP) for i in range(36)]` (:171-172) |
| A2-travel | 17 | full | 160 x 2176 | `trip[:34:2]`, i.e. travel frames 0,2,...,32 (:185) |
| A3-landing | 16 | full | 160 x 2048 | `trip[34:]` (:185) |
| A12-reel-roll | 3 | (60, 17, 31, 36) | 31 x 108 | `rolled(dict(GD, date=(5,7,1977)), GD, 1, MAY77)` (:186) |
| A13-opening | 22 | full | 160 x 2816 | `[opening(GD, i, 0.0) for i in range(22)]` (:204) |
| A14-closing | 12 | full | 160 x 1536 | `[closing(GD, i, i*STEP, ambient(GD, 3.0)) for i in range(12)]` (:204) |

Size and count come from the code, not from reading the PNG headers.

Frame sequences:
- `trip_frames(s)` (:161-167): `ys = travel_years(2026, s["date"][2], 20)`. For i in 0..33 the frame is `travel(s, i/20, ys[min(i,19)])` (no chip text). Then `rot = 0.0; for i in range(16): rot += STEP; landing(s, i, rot, fr[33])`. So landing frame i uses rot `(i+1)*STEP` and `last_travel` = the **undithered** travel frame 33 (t = 1.65).
- `rolled(prev, new, hot, days, n=3)` (:155-159): `old = [MON[m-1], str(d), str(y)][hot]`. Direction is +1 when `(y,m,d)` of new is greater than prev (the expression builds the tuple `date[::-1][0:1] + date[0:2]`, i.e. `(y, m, d)`). Frames `dial(new, days, GD_YEARS, hot=hot, settled=False, roll=(old, (i+1)/n, direction), **kw)`. For A12 that is hot=1, old `"7"`, p = 1/3, 2/3, 1.0, direction +1.
- A13 uses `opening(GD, i, 0.0)`, i.e. `rot=0` and `t=0.0` for all 22 frames. A14 recomputes `ambient(GD, 3.0)` each frame, and uses `rot = i*STEP` (NOT `(i+1)*STEP`).

**Global state and order dependence**
- `_art`, `_scenes` and `_fc` persist for the whole process. `anims()` runs after `save_screens()` and `galleries()`.
- The cached scene for `scene_for(GD)` (home scene) is shared by S20a, the A13 and A14 strips, and the GIFs. If it is a Trails scene, `frame(t)` depends on call history (see item 1). Its reset rule (`t < last` or gap over 5 s) means the strips should still come out the same, but only by that rule, not by design. Tunnel and the other scenes I read are stateless, so that note covers only Trails.
- The art cache ignores the palette, but in render_all every key maps to one palette (`TimeMachine`+swirl always uses NEUTRAL, bands always use their own). `galleries()` caches `art(c, dt)` for 8 bands x 8 dates, including `(GratefulDead, (5,8,1977))`, the same key as the playing art (same palette, same pixels).
- `random.Random(4)` is used only for the A8 GIF (not a reference).
- Nothing else is time-based.
- GD's GIF section, A15 and the galleries are review-only and have no references.

## Item 3. Brief rulings 1 and 2 against the source

- **Ruling 1:** complete for functions (see the checks table). Not listed but needed:
  - `REC_C`, `REC_R`, `PANEL_Y`, `SPIN`, `SLOTS`, `REEL_Y`, `REEL_H` need homes. `zoomed_record` in `records.py` needs `REC_R` and `REC_C`. `records.py` cannot import `screens.py` (screens will import records), so those constants cannot live in `screens.py`.
  - `to_panel`, `W`, `H`, `band`, art, record, fonts, `NEUTRAL` already exist in the package. `BANDS` also exists (`theme.py:57`). The dial's year range should come from `theme.year_range`, which returns None for unknown bands and needs the min/max-of-`year_counts` fallback.
  - `_scenes` (live-scene memo) has no home in the brief; ruling 9 says "caches" are out of scope.
- **Ruling 2 field coverage:** ShowView's 13 fields cover every key read. Types and defaults needed to be faithful:
  - `collection: str`, `date: (m, d, y)` ints (a tuple or sequence; `art` calls `tuple(date)`), `track: str|None` (guarded by `clean_track`), `n: int`, `N: int`.
  - `venue: str|None` (""/None both give "Venue unknown"; used at :219 and :331).
  - `frac: float`, default 0, **never None** (None breaks `_progress`).
  - `sbd, flac, offline: bool` default False; `room: str|None`.
  - `tapes: int` default **1** (not 0); None would raise at `> 1`.
  - `year_text: str|None` default None meaning `str(y)`. None must be mapped; passing None through would crash `textlength`.
  - The samples' `dict(GD, ...)` pattern maps to `dataclasses.replace`.
- **Non-dict inputs** (not covered by ShowView or RowView):
  - tuples and lists: `seek=(delta, pos, dur)`, `roll=(old, p, dir)`, `info(pairs)`, `main_menu(rows)` of `(label, value)`, `title` tuple in `boot`, `collecting(collections: list[str])`;
  - sets and dicts: `show_days` (set), `year_counts` (dict);
  - colors: `acc` (a tuple) is passed explicitly to menus, `confirm`, `info`, `tape_list` and `notice(color=)`;
  - palettes: `art(palette=)`, `mini_record(palette=)`, `RowView.palette`; `boot(tex=)` takes an image;
  - images: `hold_bar(im)`, `landing(last_travel)`, `closing(last_ambient)`; `ambient(sc=)` takes a Scene;
  - strings: `switching(collection: str)`, `tape_list(identifiers: list[str])`, `notice` args.
- **Dial's `now_playing`** is a show dict that is read for `collection, date, track, n, frac` only, so it can be a ShowView.
- **`current` has two meanings:** an index in `main_menu`/`tape_list`, a text in `list_menu`. RowView does not say which applies.
- **`tape_row`** returns a plain tuple, not a RowView. `tape_list` feeds those tuples to `main_menu`, which the brief turns into RowView pairs.

## Item 4. SPEC.md vs the code, and the brief

**§5 state map (S-code: function, reference PNG).**
- S01: `boot`; `S01-boot-wifi`, `S01b-boot-wifi-slow`. S02: `boot`; `S02-loading`.
- S03: `collecting`; `S03-collecting`.
- S04: `dial`; `S04a`, `S04b`, `S04b2`, `S04c`, `S04d`, `S04e`, `S04f`, `S15-dial-year-range`. S15 is a sub-state of S04, not its own section (SPEC.md:294).
- S05: `travel`; `S05-travel`. S09: `travel` with `chip_text`; `S09-travel-random`.
- Landing: `landing`; **no reference PNG**, only strip A3.
- S06: `playing`; `S06a` to `S06g` (`S06g` = `hold_bar(playing(...))`).
- S07: `playing(state=...)`; `S07a`, `S07b`, `S07c`.
- S08: `tape_list`/`tape_row`; `S08-tape-list`.
- S10: `main_menu`; `S10a`, `S10b`, `S10c`.
- S11: `list_menu`; `S11a`, `S11b`; `S11c-switching` (`switching`).
- S12: `info`; `S12-info`.
- S13: `confirm`; `S13a`, `S13b`; `S13c`, `S13d` via `boot`.
- **S14 screen sleep: no function and no reference.** SPEC.md:517-521 (backlight fade, then rendering stops; nothing to draw).
- S16: `list_menu`; `S16a`, `S16b`, `S16c`; `S16d-speaker-set` via `notice`.
- S17, S18, S19: `notice`; `S17-sonos-missing`, `S18-fetch-failed`, `S19-no-wifi`.
- S20: `ambient`, `opening`, `closing`; `S20a`, `S20b`, `S20c`; strips A13 and A14.
- There is no `S15`/`S14`/`S09` heading mismatch beyond the above.

**SPEC vs `gizz_ui.py` disagreements** (code wins under GZ-D-025, but REPORT item 3 should list the ones that matter):
1. S03 count: SPEC.md:286 "If no count is available, show `k/n` alone." Code always draws `f"{count:,}"` and has no None path.
2. Year bars height: SPEC.md:342 "height = round(19 × count / max)". Code draws an inclusive rectangle `(x0, 124-h, x1, 124)`, which is `h+1` rows tall (gizz_ui.py:351).
3. Tapes label: SPEC.md:299 says right label when the date has more than one tape. Code also needs `settled` and `has` and no `top_left` (:313).
4. Leap years: SPEC.md:333 "leap years respected". Code uses `y % 4 == 0` (no century rule).
5. Sonos room: SPEC.md:98 "may drop to 10 before truncating". Code also moves the baseline to y=111 for size 10 (:239), not in SPEC.
6. clean_track (SPEC.md:140): see item 5. The SPEC lists no separator set, does not mention that `0`/`00`/`007` also count as zero-padded, and does not say whether the fallback check runs before or after stripping (code: after).
7. SPEC.md:336 Select hint blink and `flash_off`: SPEC says "blink twice", the code only has the boolean `flash_off` and the caller makes the blink.
8. S11c name split: SPEC.md:460 only says two lines and a black box behind any line wider than 84 px. The split algorithm (:420-421) is only in the code.
9. SPEC.md:337: seek `−15s` uses a real minus sign (U+2212) in code only.
10. Notice: SPEC.md:490-492 does not give the baselines; the code's special `(lh-24 if lh == 30 else 0)` offset is only in the code.
11. Hold bar: SPEC.md:181 "width = 159 × progress". Code is `int(159*frac)` as an inclusive right edge, so frac 0 still paints one pixel column.
12. Menu scrollbar end: SPEC says nothing; code uses 125 for main_menu and 123 for list_menu.
13. SPEC.md:653 §9 proposes `render.py` and `viz.py` plus one file per scene. The repo has a single `scenes.py`; unrelated to this build.
14. SPEC §2 date format GZ-D-008 says four-digit years everywhere, but the S15 year range uses a two-digit `79` in the `year_text` sample.

**Brief vs SPEC or source:**
- Ruling 5, "3x contact sheet": the reference has 3x per-screen previews and 2x contact sheets (see checks table).
- Ruling 2 `back` kind: SPEC and code have no visual rule for it. SPEC.md:257 only says every list ends with BACK.
- Ruling 7 "first letter capitalised only when the whole title was lower case": the example `KingGizzard2022-10-05t00 - pre show.mp3` is itself not lower case, so "whole title" must mean the remainder after stripping. The brief does not say that.
- Validation `travel_years` "holds": not in the function.
- Brief header says all 46 screens "from the design package"; correct. But the brief lists `render_all.py` as holding "the exact calls that made each reference": true for 46 screens and the 6 strips only.

**SPEC §2/§9 and the rest (hold bar R4, S07, S08, GZ-D-008/-009/-015/-019) check:** layout numbers in the code match SPEC for R4 (black 0-16, label (5,1), bar y 14-16), S07 (45% dim, y 95 sub, square icon, no progress), S08 (rows, `tape_row` tokens, BACK row text), GZ-D-009 truncation rules, and GZ-D-019 reels (x 3/60/96, widths 52/31/61, alignment r/m/l, baseline y 50, clip y 17-52). Landing, opening and closing frame ranges and k/alpha steps match SPEC.md:369-373, 526-536.

## Item 5. `clean_track` (gizz_ui.py:158-163), exact

```python
def clean_track(title, n):
    t = (title or "").strip()
    m = re.match(r"^(?:(d\d+t\d+)|(\d{1,3}))[\s.\-_)]+(\S.*)$", t, flags=re.I)
    if m and (m.group(1) or m.group(2).startswith("0") or int(m.group(2)) == n): t = m.group(3).strip()
    return t if t and t.lower() not in ("audio track", "track", "untitled") else f"Track {n}"
```
Rules, in order:
1. None or "" becomes "" and is stripped.
2. Regex: `^` then either `dNtN` (case-insensitive) or 1-3 digits, then one or more of whitespace, `.`, `-`, `_`, `)`, then a non-space and the rest. `.` does not match newlines. The title is only stripped when the match has a `dNtN`, or the digits begin with `0` (so `0`, `00`, `007` count), or the number equals `n`.
3. Fallback: the (possibly stripped) result becomes `Track n` if empty or if its lower case is `audio track`, `track` or `untitled` (exact match after strip, not collapsing inner spaces).
4. Segues (`>`) and `Set Break` have no code at all; they simply don't match.

Quirks that matter for tests and ruling 7:
- `03 -` becomes `-` (the separator class backtracks so `\S` takes the dash).
- `03.mp3` has no separator then `\S`: `03.mp3` matches as `03` + `.` + `mp3` and (zero-padded) becomes `mp3`.
- `1977 Live` stays unchanged (4 digits cannot satisfy `\d{1,3}` plus a separator).
- `10 Years Gone` is stripped only when `n == 10`.
- A title such as `03` alone is not stripped (needs `\S` after a separator).

Hand traces for the brief's examples (n = track position; for the keep-case choose n != 25):

| Input | Current code gives | Brief wants |
|---|---|---|
| `03 Chilly Water` | `Chilly Water` | same |
| `25 or 6 to 4` (n != 25) | unchanged | same |
| `25 or 6 to 4` with n == 25 | `or 6 to 4` | (not tested; this is rule behaviour) |
| `d1t03 Sugaree` | `Sugaree` | same |
| `7 Foo` with n=7 | `Foo` | same |
| `""`, `Audio Track`, `Track`, `Untitled` | `Track n` | same |
| `Set Break` and segues | unchanged | same |
| `Dark Star (encore)` | unchanged | same |
| `KingGizzard2022-10-05t00 - pre show.mp3` | **unchanged** (starts with `K`, no match) | `Pre show` (needs new rules) |
| `gd77-05-08d1t02 Sugaree.flac` | **unchanged** | `Sugaree` (needs new rules) |
| a title holding a URL | unchanged | URL removed (needs new rules) |

**Where ruling 7's additions interact with it**
- Ordering: ruling 7 says the new strips run before the GZ-D-015 rules. So `Audio Track.mp3` becomes `Audio Track` and then `Track n` (correct); `.mp3` alone, a URL-only title, and an empty remainder all end in `Track n`. A title like `Track 5.mp3` ends as `Track 5` (not in the fallback tuple, whatever `n` is).
- `03.mp3` becomes `03` after extension removal. GZ-D-015 does not strip a bare number (needs a following `\S`), so the result is `03`, not `Track 3`.
- A prefix rule that stops at the date would leave `d1t02 Sugaree`, which GZ-D-015 then strips. The rule `t00 - pre show` has no `d` and is not matched by GZ-D-015's `d\d+t\d+`, so the new rule must consume a bare `tNN` token itself.
- Ordinary titles with a name and a date: `Barton Hall 1977-05-08` or `Live 1977-05-08` have a space between name and date. The ruling says "glued", so those stay untouched. But a name glued to a date with no track token (for example `Bonnaroo2019-06-14 Opening`) is ambiguous: the ruling lists a track token as part of the prefix, so it should stay untouched, but the brief does not say it outright.
- A URL strip with `\S+` swallows trailing `)` or `,` (`Foo (see http://a.org)` would leave `Foo (see`). The brief does not say how to tidy that.
- Capitalising: after the prefix is removed, `pre show` is all lower case, so the first letter is raised. Applying that to every lower-case title (for example `03 chilly water`) would change ordinary titles the ruling says stay untouched. Ambiguous.
- None of this alters the reference screens (all six sample titles are unaffected).

## Gaps and risks

Verified facts are file:line quotes above. The following are assumptions or unknowns.
1. **Trails history (unverified).** I could not run `viz.show_scenes('GratefulDead', (5,8,1977))`, nor the step-1 scenes for GD (n=13) and KG, so I do not know whether S20a, S20b, S20c, A13 or A14 land on Trails. If one does, its frames depend on call order and on the shared `_scenes` cache. One orchestrator command settles it: print those three lists with the repo's own `timemachine.ui.viz`. If Trails turns up, `test/ui_samples.py` must reproduce the call order and must start each test from a fresh scene cache (note the package has `clear_art()` but nothing for a scene cache).
2. **Scene cache** `_scenes` is in `scene_for`, which ruling 1 ports, but ruling 9 puts "caches" out of scope. The brief does not say whether the port memoizes, and a cache also breaks the "pure functions" statement in ARCHITECTURE (brief Work section).
3. **Constants for zoomed_record.** It needs `REC_R`/`REC_C`; they must live where both `records.py` and `screens.py` can import them (records.py cannot import screens.py).
4. **`current` semantics differ** (index vs text) between `main_menu` and `list_menu`; `RowView` as specified would carry neither. `tape_row` returns tuples while the brief wants RowView pairs.
5. **`back` kind** has no drawing effect; nothing in the reference tests proves it should.
6. **Brief wording** on `travel_years` "holds" and the "3x contact sheet" does not match the source; "nothing is drawn outside 160x128" is only checkable as output size.
7. **Unvalidated input paths** (reference crashes or misbehaves): `frac=None`, `tapes=None`, `year_text=None` (must default to `str(y)`), empty `year_counts`, `seek` with `dur=0`, `collecting` with no collections or `count=None`, `switching("")`, and `hold_bar` with `frac=0` still paints one pixel column.
8. **FreeType.** Parity numbers (exact 0 mean difference on Linux) come from the brief and are NOT CHECKABLE here; ruling 3's Mac fallback depends on `render_all.py`'s ability to write references (it also writes review files and shells out to ffmpeg), which the tool in ruling 5 does not replicate.
9. **Dead code to decide on:** `playing_ui(pending=)`, `info(acc=)`, `_status_icon(y0=)`. A faithful port keeps their signatures; the brief does not say whether to drop them (relevant to REPORT item 3).
10. **Dependency on the package differences:** `records.art` uses `scenes.band_scenes(collection)` instead of `viz.BAND_SCENES.get`, and `theme.band` takes `overrides`. Screens call `band(collection)` without overrides, which gives the same result as the reference; the brief does not say whether screens should accept overrides.
