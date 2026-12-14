DISCOVERY REPORT: existing timemachine/ui package (area for ui-screens Phase 1). Read-only. Nothing was run.

## Brief claims checked (my area)

| Claim | Verdict |
|---|---|
| `theme.py` has colors, `NEUTRAL`, `band(collection, overrides=None)`, `year_range`, `DISPLAY`/`TEXT`/`LABEL`, `fmt_date` | TRUE (theme.py:13-18, 108, 135, 164, 34/39/44, 52) |
| `viz.py` has `W, H = 160, 128` and `to_panel(im, x0=0, y0=0)` | TRUE (viz.py:19, 253) |
| `records.py` has `art`, `clear_art`, `neutral_art`, `record`, `mini_record` | TRUE (records.py:15, 33, 38, 43, 71) |
| `input.py` exists; `scenes.py` exists | TRUE |
| Fonts are in `timemachine/fonts/` (`theme.FONTS_DIR`) | TRUE (theme.py:21) |
| `docs/UI.md:31-32` lists `text.py` and `screens.py` as "not yet" | TRUE |
| `docs/CODEMAP.md:38-44` is the `timemachine/ui/` count and list | DIFFERS slightly: the section is lines 38-45 (header says `(6)`, the last bullet at 45 is `__init__.py`) |
| `docs/CODEMAP.md:75-85` is the test list and `fixtures/` | DIFFERS: the section is lines 76-87 (header `## test/ (14)` at 76, `fixtures/` at 87) |
| `docs/CODEMAP.md:87-89` is the tools list | DIFFERS: it is lines 89-91 (`## tools/ (1)`, only `pi_bench.py`) |
| `docs/CONTEXT.md:54` says "Only its art engine and input model exist" | TRUE (line 54) |
| `docs/ARCHITECTURE.md:117-125` is the UI section | TRUE (117-125; the heading is at 117, "Planned rules" at 125) |
| `test/conftest.py` saves each test's final screen when `GIZZ_SCREENSHOTS` is set | TRUE (conftest.py:15; also DEVELOP.md:56) |
| `test/fixtures/ui_engine_golden.npz.xz` and `make_ui_engine_golden.py` exist | TRUE |
| `plans/ui-engine/design/` holds `gizz_ui.py`, `render_all.py`, `reference/screens` (46), `reference/anim` (6 strips) | TRUE (46 screen PNGs and 6 strips A1, A2, A3, A12, A13, A14 listed) |
| `to_panel` is "the panel conversion the parity tests use" | PARTLY: it is the function, but build 1's tests use a stored golden file, not the PNGs |
| `CODEMAP` after the build: ui count 8, tools count 2 | TRUE arithmetic (6+2, 1+1). The test/ count (14) is not mentioned in the brief and will change |
| "No existing module imports `screens.py` yet" | TRUE (the only `timemachine.ui` import outside the package is `livemusic.py:38`, `from timemachine.ui.input import PressGuard`) |
| Pillow 13.0.0 / numpy 2.5.3 on Linux | NOT CHECKABLE. The Mac venv has Pillow 13.0.0 and numpy 2.5.5 (`~/.venvs/gizzstream/lib/python3.13/site-packages/pillow-13.0.0.dist-info`, `numpy-2.5.5.dist-info`) |
| `render_all.py` timing and mean-diff 0 | NOT CHECKABLE (needs a run) |
| `BRIEF` says reference "reproduces with mean difference of exactly 0" | NOT CHECKABLE here |

## 1. Public API of `timemachine/ui` today

**`__init__.py`**: docstring only (`__init__.py:1-10`). It lists `viz.py`, `theme.py`, `scenes.py`, `records.py` and `input.py`, and ends "The classic UI uses only the press guard in input.py. See docs/UI.md." `test_init_is_docstring_only` (test_ui_engine.py:137) requires exactly one body node and that the docstring contains the words `viz.py`, `theme.py`, `scenes.py`, `records.py` and `docs/UI.md`. It does not require `text.py` or `screens.py`, but the docstring is the module map, so it would go stale without them.

**`theme.py`** (imports `os`, `PIL.ImageFont`, `viz.seed`)
- Colors: `BLACK INK MUTE FAINT OFF AMBER` are tuples with the same values as gizz_ui.py:25-30. `NEUTRAL` is a list of 4 tuples (theme.py:108).
- `FONTS_DIR` (str) is public (theme.py:21). A test monkeypatches it (test_ui_engine.py:448).
- `_fonts = {}` is a private dict cache. `_font(file, size)` returns one `FreeTypeFont` per `(file, size)`, shared by every caller (theme.py:26-31). A missing file raises `OSError`, with no fallback. `ImageFont.truetype` is called with no `layout_engine` argument.
- `DISPLAY(size)` returns League Gothic. `TEXT(size, weight="SemiBold")` returns `Inter-{weight}.otf`. `LABEL()` is `TEXT(11, "Bold")`. These are functions, not constants, and they use capitalised names as in the reference.
- `MON` (list of 12 strings) and `fmt_date(m, d, y)` returning `"MAY 8 1977"`.
- `BANDS` (dict, 8 entries, value `(name, accent, palette list, (y0, y1))`).
- `_hsv`, `_override`, `_colors` are private.
- `band(collection, overrides=None)` returns `(name, accent, palette)`. For a known band the palette is the table's own list object (theme.py:139-140; decision D-38: "the docstrings and tests treat it as read-only"), so a caller that mutates it corrupts the table. For an unknown band it returns a fresh derived list. With overrides it returns tuples converted from lists.
- `year_range(collection, overrides=None)` returns `(first, last)` or **`None`** for an unknown band with no override (theme.py:164-171).

**`viz.py`**: `W, H = 160, 128`, `FULL_R = 80.0`, `TAU`, `seed(*parts)`, `Rand`, `bayer_map`, `quantize565`, `Palette`, `Geom`, `u8`, `phase`, `sin_lut`, `time_phase`, `Scene` (base class), `show_scenes(collection, date, overrides=None)`, `make_scene(name, collection, date, colors, track=0, geom=None)`, `to_rgb`, `to_panel_bytes`, `smooth_rgb(scene, idx)`, `texture(name, collection, date, colors, n=200, t=0.0)` returning an RGB PIL image, `rgb_to_panel`, `to_panel(im, x0=0, y0=0)` returning an RGB PIL image from `im.convert("RGB")` (viz.py:253-263), and `fog(scene, rgb)`. `show_scenes` and `make_scene` import `scenes` inside the function (viz.py:196, 206) to avoid a circle. `to_panel` has x before y (unlike `rgb_to_panel`, which has y before x: viz.py:240-243).

**`scenes.py`** (imports `math`, `numpy`, `PIL`, and from `viz` only): the nine scene classes, `SCENES`, `GENERAL`, `BAND_SCENES`, and `band_scenes(collection, overrides=None)`, which always returns a new list (scenes.py:314-325).

**`records.py`** (imports `math`, `numpy`, `PIL.Image`, and `scenes, theme, viz`)
- `_art = {}` module cache.
- `art(collection, date=(0,0,0), palette=None, scene=None)` returns a cached 200x200 RGB `Image.Image` (records.py:15-30). The key is `(collection, tuple(date), scene)`; **the palette is not in the key**, so a second call with another palette returns the first picture (records.py:18-20; D-9). **It returns the cached object itself, not a copy.** A caller that paints on it, or calls `.paste`, `.putalpha` or `.thumbnail` on it, would corrupt the cache for every later caller. Today's callers do not mutate it: `record()` calls `tex.rotate(...)` and `.resize(...)`, which return new images. The reference's `zoomed_record` also uses only `tex.rotate(...).resize(...)` (gizz_ui.py:190), so a straight port is safe.
- `clear_art()` empties the cache.
- `neutral_art()` is `art("TimeMachine", palette=theme.NEUTRAL, scene="swirl")`. It is cached by key ("TimeMachine", (0,0,0), "swirl"), so it returns the same shared image each call.
- `record(tex, R, rot=0.0, ring=None, label=True)` returns a **new** RGBA image of 2R x 2R each call. Nothing is cached, and the caller can modify it freely. The `edge` helper is a nested `def` with a docstring (records.py:59-61), where the reference has a lambda. The `astype(np.uint8)` truncation is commented as deliberate.
- `mini_record(collection, rot=0.0, palette=None, scene=None)` returns a new 16x16 RGBA image with no label, built from `art(collection, palette=palette, scene=scene)`.
- **Missing: `zoomed_record`** (brief ruling 1 puts it here beside `record`).

## 2. Mapping `gizz_ui.py` names to the package

| Reference name (gizz_ui.py) | Counterpart | Status |
|---|---|---|
| `W, H` (line 20) | `viz.W, viz.H` | same value, lives in `viz`, not in `theme` |
| `HERE`, `FONTS` (21-22) | `theme.FONTS_DIR` (the `timemachine/fonts` folder) | renamed, public |
| `BLACK INK MUTE FAINT OFF AMBER` | `theme.*` | same |
| `_fc`, `_font` (33-38) | `theme._fonts`, `theme._font` | renamed private cache; docstring and error behavior added |
| `DISPLAY`, `TEXT`, `LABEL` (39-41) | `theme.*` | same |
| `MON`, `fmt_date` (43-44) | `theme.*` | same |
| `BANDS` (47) | `theme.BANDS` | same, 8 entries, same order |
| `NEUTRAL` (58) | `theme.NEUTRAL` | same |
| `_hsv` (60) | `theme._hsv`, rewritten in several lines | same arithmetic |
| `band(collection)` (66) | `theme.band(collection, overrides=None)` | extra optional arg; same results without overrides |
| `_art`, `art` (79-88) | `records._art`, `records.art` | same key and caching. The default-scene lookup is `scenes.band_scenes(collection)[0]` in place of `viz.BAND_SCENES.get(collection, viz.GENERAL)[0]`; same result without overrides |
| `neutral_art` (89) | `records.neutral_art` | same |
| `record` (91) | `records.record` | same pixels (D-49 / golden); nested `edge` def |
| `mini_record` (108) | `records.mini_record` | same |
| `_BAYER`, `to_panel` (112-122) | `viz._BAYER_UNIT`, `viz.to_panel` | renamed constant, same function |
| `viz.show_scenes`, `viz.make_scene`, `viz.FULL_R`, `viz.fog`, `viz.smooth_rgb` (used at 188, 263-271) | same names in `timemachine.ui.viz` | present (`FULL_R` at viz.py:20). Use `from timemachine.ui import viz`, not `gizz_viz as viz` |
| `viz.BAND_SCENES`, `viz.GENERAL` | `scenes.BAND_SCENES`, `scenes.GENERAL` | moved. Only used by reference `art` (line 86) |
| `seed` (imported from `gizz_viz` at line 18, used at 71) | `viz.seed` | same |
| `year_range` | `theme.year_range` | **new**; no reference equivalent. The reference's dial reads `BANDS.get(s["collection"], (0, 0, 0, (min(year_counts), max(year_counts))))[3]` (gizz_ui.py:346). The port returns `None` for unknown bands, so the dial needs its own fallback to `(min, max)` of `year_counts`. The reference passes it through `BANDS` directly, ignoring overrides |
| Text helpers `fit`, `wrap`, `shrink`, `label`, `chip`, `clean_track` (125-163) | **not ported** | all for build 3 (`text.py`) |
| `REC_C, REC_R, SPIN_BOX, PANEL_Y, SPIN` (166-169) | **not ported** | `pi_bench` has its own constants (notes in REPORT, D-12) |
| `_status_icon`, `_progress`, `_show_art`, `zoomed_record`, `hold_bar` (171-208) | **not ported** | `zoomed_record` goes in `records.py`; the rest in `screens.py` |
| `playing_ui`, `playing`, `scene_for` + `_scenes` cache, `scene_frame`, `ambient`, `SLOTS`, `REEL_Y/H`, `_reel`, `dial`, `travel`, `travel_years`, `landing`, `opening`, `closing`, `boot`, `switching`, `collecting`, `_menu_frame`, `_scrollbar`, `main_menu`, `list_menu`, `confirm`, `info`, `notice`, `SOURCES`, `tape_row`, `tape_list` | **not ported** | all for this build. Spec section 10 of build 1 lists them as explicitly out of scope (spec.md:231-232) |

Notes on the reference that matter for the port:
- `scene_for` keeps a module-level `_scenes` dict keyed `(collection, tuple(date), name, track)` (gizz_ui.py:259-267). The brief rules caches out of scope for build 4, but the reference screen functions call `scene_for` with this cache.
- The reference reads `rf.size` from a font object (gizz_ui.py:239). That works because `theme.TEXT/LABEL` return `FreeTypeFont`.
- `list_menu` uses `row.get("palette")`, `row.get("scene")`, `row["collection"]` (gizz_ui.py:478). Those map to `RowView.collection/palette/scene`.

**What build 1 ported from `gizz_ui.py`:** the palette, fonts, bands, `fmt_date`, `art`, `neutral_art`, `record`, `mini_record` and `to_panel`. All layout, text helpers and screens were left. REPORT.md:5 says "Nothing in the program uses it yet".

## 3. How build 1 and 2 changed things

**Build 1** (`plans/ui-engine/REPORT.md`, `AMENDMENTS.md`):
- REPORT item 2 deviations: `Trails` buffers in `setup()`; `_u8 _phase _sin_lut _tp` became `u8 phase sin_lut time_phase`; added `overrides` arguments, `year_range`, `band_scenes`, `clear_art`; `viz` imports `scenes` inside two functions; fonts load from the package; "No pixel changed".
- D-7: `art()` takes no overrides; callers pass `palette` and `scene`. D-9: the cache key stays without the palette, and `clear_art()` was added. D-38: `band()` returns the table's own palette list for known bands. D-13: fonts found from the module's path, not `pkg_resources`. D-15, D-36, D-37, D-39 as in section 1. D-42: `neutral_art()` is checked by digest on every Pillow version.
- **Handed on to `ui-screens`**: `plans/ui-engine/spec.md:244`: "The three Inter files seem to lack the minus sign U+2212, which the reference uses on the Playing screen's seek chip. Nothing here draws it; the `ui-screens` build must deal with it." `discovery-notes.md:24` repeats it: U+2212 "looks missing from all three Inter files"; U+2026, U+2013, U+2019 and é are present. The brief says nothing about this. The reference draws `'−'` at gizz_ui.py:228 (S06e seek). A pixel-parity port that keeps the glyph will draw whatever Inter renders for a missing glyph, which is what the reference PNG `S06e-seek.png` shows. Not verified by me because I have not viewed it. Worth viewing, and the brief's ruling 3 ("same RGB image as the reference") and "never loosens the threshold" apply.
- `spec.md:231-232` lists `text.py`, `screens.py`, `playing`, `zoomed_record`, `scene_for`, `scene_frame` as out of scope for build 1, so build 3 owns them.
- Open finding in REPORT: formatters (yapf, autopep8) are not installed on the Mac, so no lint ran in build 1.

**Build 2** (`plans/ui-input/`): nothing there says what screens must do, except AMENDMENTS D-36: "the new line 14 of `agents/IMPLEMENTATION.md` names `ui-screens`, and it is written at Close." `docs/UI.md:161` says "The screens will read those events" (events/hold timings are the app's job, build 5). The model reports `hold_progress` (0..1) as the hold bar fraction, which is `hold_bar(im, text, frac)`'s `frac`.

## 4. Code quality, style and package-wide tests

**Docstring and comment style in the existing modules.**
- Module docstring: one summary line, a blank line, then a short paragraph in plain English (theme.py:1-6, records.py:1-4, viz.py:1-12).
- Function docstrings are one-line imperative or noun phrases ("Month, day, year as "MAY 8 1977"."), or a short paragraph for complex ones (`art`, `band_scenes`). No `Args:` or `Returns:` sections. They state caching, mutability and gotchas in prose ("the palette is not part of the key...").
- Comments explain why, not what ("# astype cuts toward zero instead of rounding; the parity data was made that way."; "# keep clear of AMBER"). Section dividers in viz.py use `# ---------------------------------------------------------------- output`.
- Trailing comments use two spaces before `#`.
- Unit-ish constants get a one-line trailing comment.
- No decision numbers (D-nn) in source. `test_ui_input.py:1047-1049` asserts `input.py` has no `D-\d+` outside `GZ-D-`; check if that applies only to `input.py`. It reads only `INPUT_PY`, so it does not scan `screens.py`. Brief ruling 8 says "code quality as in build 1", so no D-nn or plan references in source is the safe rule.

**Import rules** (`docs/ARCHITECTURE.md:121,29`):
- ARCHITECTURE.md:29 "`ui` modules import nothing from the rest of the package." Allowed outside the package: Pillow and numpy only, except `input.py` which is stdlib only (ARCHITECTURE.md:121). No hardware imports.
- Intra-package import style: absolute `from timemachine.ui import scenes, theme, viz`, or `from timemachine.ui.viz import seed`. No relative imports. Dependency direction: `viz` is the base (imports `scenes` only inside two functions), `scenes` imports `viz`, `theme` imports `viz.seed`, `records` imports `scenes, theme, viz`. `text.py` and `screens.py` can import `theme`, `viz`, `records` without a cycle.
- **Import-time rules checked by `test_import_order`** (test_ui_engine.py:1371-1413): parametrized over exactly `["viz", "theme", "scenes", "records"]`. The child process stubs `ImageFont.truetype/load/load_default`, `ImageDraw.Draw`, `Image.new/fromarray/open` to raise, imports `timemachine.ui.<module>`, then asserts: no hardware modules (`board digitalio adafruit_rgb_display gpiozero mpv spidev RPi`), `theme._fonts` empty, `records._art` empty, and no `timemachine.*` module other than `timemachine.ui*`. A new `text.py` and `screens.py` are not covered by it (the list is fixed), but if the new test adds them, they must draw or load nothing at import, so no module-level `Image.new`, fonts, or `art()` calls. That includes module-level constants such as `SLOTS`, which are plain tuples in the reference, so fine. **The probe reads private names `theme._fonts` and `records._art`.** Renaming either breaks it.
- `test_ui_input.py:1005-1044` restricts only `timemachine.ui.input`: stdlib-only imports and no `numpy`/`PIL` in a fresh process.
- No test asserts a package file list or line counts. `test_init_is_docstring_only` is the only package-wide file-content assertion. The packaging test (test_ui_engine.py:59+) asserts `"timemachine.ui"` in `packages`, `package_dir`, `numpy` in `install_requires`, and every `FONT_FILES` / `LICENSE_FILES` entry in `package_data`. New modules inside `timemachine/ui/` need no `setup.py` change, because the package is listed as a whole.
- `test/test_ui_engine.py` also executes the one python block in `docs/UI.md` and requires exactly one such block (test_ui_engine.py:1574-1589). **Adding a second ```python fenced block to `docs/UI.md` (for example in the new "Screens" section) fails `test_ui_engine`.** Use ```text or plain fences for examples in the new section. Also, `test_ui_input.py:1798-1808` finds an "Input model" section in `docs/UI.md` by heading, so do not rename it.

**Formatting config:**
- `.style.yapf`: `column_limit=128`, 4-space indent, `spaces_before_comment=15,20` (trailing comments align to column 15 or 20 in a block), `split_before_logical_operator=True`, `arithmetic_precedence_indication=True` (that is `a*b + c/d`), `join_multiple_lines=True`, `spaces_around_default_or_named_assign=False`. Existing modules have 128-column lines (e.g. records.py:48) and the compact `1.15 - 0.35*r`-style spacing is not used there (they write `0.35 * r`, which yapf with `arithmetic_precedence_indication` would change: it sets `no_spaces_around_selected_binary_operators=True`, but the style key is unset to list `*,/`, so it has no effect). No yapf run was possible.
- `.pre-commit-config.yaml`: `trailing-whitespace`, `end-of-file-fixer`, `check-yaml`, `check-added-large-files` (default limit 500 KB), `autopep8 --in-place --max-line-length=180`. yapf is commented out (lines 17-21). **Binary PNG references count as large files if one exceeds 500 KB.** 46 screens and 6 strips at 160x128 should be tiny, but the strips are stacked frames (A1 strip etc.); plans/ui-engine/discovery-notes.md:17 says "no file over 490 KB" in the whole design package, so the strips are under the hook's limit. Verify sizes before commit. `end-of-file-fixer` and `trailing-whitespace` also touch text files under `test/` and docs.
- `.githooks/pre-commit` is just the generated pre-commit launcher (shebang `python3.7`, runs `pre-commit hook-impl`). `.githooks/*.sample` are git defaults.

## 5. Fonts

- Files in `timemachine/fonts/` (11 entries per CODEMAP:62): `LeagueGothic-Regular.ttf`, `Inter-Bold.otf`, `Inter-SemiBold.otf`, `Inter-Medium.otf`, `ariallgt.ttf`, `DejaVuSansMono-Bold.ttf`, `FreeMono.ttf`, `README.md`, `__init__.py`, `licenses/` (2 OFL texts). `fonts/README.md:10` says the new fonts "are a Latin subset". The three older fonts are classic-screen only.
- Sizes and weights the reference uses (from the gizz_ui.py excerpt I read): `DISPLAY` 23, 40, 42, (40, 36, 32 shrink in `dial`), and 24 in `notice`; `TEXT` 14 (default SemiBold), `TEXT(12, "Medium")`, `TEXT(13)`, `TEXT(11, "Medium")`, `TEXT(10, "Bold")`, `LABEL()` = `TEXT(11, "Bold")`. I did not read gizz_ui.py:360-560 in full, so the list is partial.
- Loader and caching: `theme._font` caches one object per `(file, size)` for the process lifetime. It is never cleared by `clear_art()`. `render_all.py` also calls `ImageFont.truetype(..., Inter-Bold.otf, 14/15)` directly (render_all.py:108, 118) for contact-sheet labels, a tool detail that `tools/render_screens.py` will have to replicate through `theme.TEXT(14, "Bold")` or a direct call.
- Pillow version requirements: `requirements.txt` lists `Pillow` and `numpy` unpinned (lines 13-14). `setup.py` lists `numpy` and `Pillow` in `install_requires` unpinned (lines 37, 39). `requirements.lock.txt` pins `Pillow==10.1.0` and has no numpy, and CODEMAP calls it "upstream lock file, stale". Python requirement `>=3.6` in setup.py is stale. The Mac venv is Pillow 13.0.0, numpy 2.5.5, Python 3.13 (discovery-notes.md:15). The Pi uses `~/tm-env` with system packages (apt `python3-numpy`; Pillow from apt would be an older release than 13). `ImageDraw.textlength` and `anchor=` need Pillow >= 8.0; `textbbox` needs >= 8.0. `Image.BICUBIC` / `Image.LANCZOS` constants are used by `records.py` and exist in Pillow 13 (build 1 ran on it).
- `setup.py` `package_data` lists the four new fonts and two licenses (setup.py:56-61), so there is nothing to add for fonts.
- Layout engine: `ImageFont.truetype` is called with no `layout_engine`, so Pillow picks Raqm when it is available and Basic otherwise (from my knowledge of Pillow, not re-verified this session). The Mac measurement says "FreeType 2.14.3, no raqm" (discovery-notes.md:15). The Linux machine that reproduced the references with mean 0 is not described, so whether it had raqm is unknown. Raqm and Basic can differ in kerning and advance widths, which would shift `textlength` results (and therefore truncation points, chip widths and right-aligned text) between machines. The reference's `anchor="ra"`/`"ms"` anchors and `textlength` all depend on this. The design package's `pi_bench.py` or ReportNotes do not mention it, and nobody has pinned `layout_engine=ImageFont.Layout.BASIC`. This is an assumption to confirm, not a measured fact.
- Glyph coverage in the Inter subset: `…` (U+2026) is present; `−` (U+2212) appears missing from all three Inter files; League Gothic has U+2212 per discovery-notes.md:24 ("League Gothic has all five"). The reference draws the minus in Inter Bold 11 (`chip` uses `LABEL()`), so the seek chip's "−15s" shows the font's missing-glyph box (or nothing) in the reference too. Confirm by viewing `S06e-seek.png`.

## Gaps and risks

1. **U+2212 in Inter** (see section 5). The brief does not address it, but build 1 explicitly handed it to this build. The brief's ruling 3 and 6 and parity against the reference PNG conflict with any fix that changes the glyph, so the owner or orchestrator needs to decide whether the reference's look (box or gap) is kept or the chip text changes. This is a design choice, so I propose nothing here.
2. **`records.art()` shares one cached image object.** Safe for read-only use, but `zoomed_record`, `switching`, `collecting` and `list_menu` all receive the same object on repeated calls. Any new code that pastes into it, or any change that makes `record()` or `zoomed_record()` work in place, would corrupt every later screen. A test that mutates `art()` output would leak between tests (existing tests use a `fresh_art_cache` fixture; test_ui_engine.py:1176).
3. **Cache key ignores the palette.** In `list_menu`, `mini_record(collection, palette=row.palette, scene=row.scene)` with the same collection and scene but another palette returns the first call's picture. The reference has the same behavior, but the sample set in `test/ui_samples.py` must be called in an order that does not depend on earlier cache entries, or each parity test must call `records.clear_art()` first, to be independent of test order. If a test passes a palette first (for example S16 rows), then another test with the same key but no palette gets the wrong colors. Check `render_all.py`'s call order against per-test parametrization (I did not read it fully).
4. **`theme.year_range` returns `None` for unknown bands** while the reference's `dial` falls back to `(min(year_counts), max(year_counts))` and ignores overrides. A port that calls `year_range` and indexes it will fail on an unknown band (S04 samples with `year_counts`-driven ranges, S15). Behavior to match is the reference's.
5. **Shared font objects and the `rf.size` check** in `playing_ui` rely on `FreeTypeFont.size`, available on the cached objects. Fine. No `layout_engine` pinned (see section 5), so parity can differ on a machine with raqm.
6. **Doc and test edits that can break existing tests**: a second ```python block in `docs/UI.md` fails `test_ui_engine` (section 4); the "Input model" heading is looked up by `test_ui_input.py:1798-1808`; `__init__.py` docstring must keep its five required words (the brief does not list `__init__.py` as a file the build may touch, and the Work list omits it, so `__init__.py` will stay stale unless added to the Work list, as will `docs/UI.md`'s statement "Each of the five modules that exist can be imported on its own", UI.md:42).
7. **Brief's Work list omits `timemachine/ui/__init__.py`**, whose docstring is the module map (its text will say nothing of `text.py` and `screens.py`), and `DEVELOP.md`, and `tools/` listing in CODEMAP (it names `tools/render_screens.py`, so fine). Also the CODEMAP `test/ (14)` count and `plans/ (147)` count (CODEMAP:107-109, 111) will change; the brief names the test-list items but not the counts.
8. **CODEMAP line numbers in the brief are off by one or two** (above). Per the brief, a moved line is a fact to correct.
9. **`test/__init__.py` exists**, so `test/ui_samples.py` is importable as `from . import ui_samples` (the pattern `test_harness.py:12` uses for `conftest`). Reference PNGs under `test/reference/ui/` are binary, and `check-added-large-files` is at its 500 KB default.
10. **Formatters not installed on the Mac**, as in build 1; no lint runs in this build either unless the owner installs them.

Confidence: high for items 1, 2 and 4 (read directly); medium for item 5's layout-engine point (from Pillow knowledge, unverified this session, and I could not run or view PNGs); I did not view any reference image.

Key files: /Users/drayensor/dev/gizzstream/timemachine/ui/theme.py, /Users/drayensor/dev/gizzstream/timemachine/ui/records.py, /Users/drayensor/dev/gizzstream/timemachine/ui/viz.py, /Users/drayensor/dev/gizzstream/timemachine/ui/scenes.py, /Users/drayensor/dev/gizzstream/plans/ui-engine/design/gizz_ui.py, /Users/drayensor/dev/gizzstream/plans/ui-engine/spec.md (lines 231-244), /Users/drayensor/dev/gizzstream/test/test_ui_engine.py (137, 1371-1413, 1574-1589), /Users/drayensor/dev/gizzstream/test/test_ui_input.py (1005-1049, 1798-1808), /Users/drayensor/dev/gizzstream/docs/UI.md, /Users/drayensor/dev/gizzstream/docs/CODEMAP.md, /Users/drayensor/dev/gizzstream/.pre-commit-config.yaml, /Users/drayensor/dev/gizzstream/.style.yapf, /Users/drayensor/dev/gizzstream/setup.py.
