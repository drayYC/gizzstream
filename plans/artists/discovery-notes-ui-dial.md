DISCOVERY NOTES, area ui-dial (read-only; nothing run; main = 7a55bf8)

## Brief claims checked
- Ruling 10 "`screens.dial` years branch, about `screens.py:399`": holds. `if footer == "years":` is at `timemachine/ui/screens.py:399`; the branch runs to :413, the `else` (now-playing footer) is :414-424.
- "Max bar height 15 px, bottom edge where it is today": bottom edge holds, max height differs. Bottom edge is y=124 (`d.rectangle((x0, 124 - h, x1, 124), ...)` at :413). Today's max `h` is 19 (`round(19 * v / mx)`, :412). Because Pillow rectangles include both end rows, a bar of `h` is `h+1` rows tall. The tallest bar today is 20 rows (y 105..124) and a 1-count bar is 2 rows (y 123..124). The test `test_empty_year_bars` (`test/test_ui_screens.py:2202`) says "the bars are two rows high". So "15 px" is ambiguous: 16 rows (`124-15`, y 109..124) or 15 rows (y 110..124).
- "a year with shows is at least 1 px": differs from today. Today a year with or without shows gets `h>=1`, which is 2 rows (:412).
- "Bars ... `NEUTRAL[1]` for ALL BANDS": holds. `counts, bar = combined, NEUTRAL[1]` at :402. `NEUTRAL = [(255,190,40), (244,244,236), (96,96,120), (18,18,26)]` at `theme.py:130`.
- "the band accent for one band": holds. `counts, bar = year_counts, acc` at :400, with `name, acc, _ = band(s.collection)` at :335.
- "1 px gap between bars when a bar is at least 3 px wide; no gap when narrower": differs. Today there is always a 1 px gap, `x1 = ... - 2` at :411. A 62-year bar is 1 or 2 px wide and still has the gap.
- "S04 references that show the years footer are regenerated": holds, and S15 also shows it (list in item 4).
- "Nothing else on the Dial changes": the rows above the footer are free (item 1).

## 1. The years branch, current geometry (`screens.py:399-413`)
```
if footer == "years":
    counts, bar = year_counts, acc
    if combined:
        counts, bar = combined, NEUTRAL[1]
        y0, y1 = min(combined), max(combined)
    else:
        y0, y1 = year_range(s.collection) or ((min(year_counts), max(year_counts)) if year_counts else (y, y))
    n = y1 - y0 + 1
    mx = max(counts.values(), default=0) or 1
    for i in range(n):
        v = counts.get(y0 + i, 0)
        x0 = 5 + int(i * 150 / n)
        x1 = max(x0, 5 + int((i + 1) * 150 / n) - 2)
        h = max(1, round(19 * v / mx)) if v else 1
        d.rectangle((x0, 124 - h, x1, 124), fill=AMBER if y0 + i == y else (bar if v else OFF))
```
- x range is 5..153. The first bar starts at x=5. The last bar always ends at x1 = 5+150-2 = 153. Columns 154..159 and 0..4 are black.
- Width of bar i = `int((i+1)*150/n) - int(i*150/n) - 1`, minimum 1. The gap is the column after the bar, and it is black.
- Rounding: `int()` (floor) for x, `round()` (banker's rounding) for h. `mx` is the maximum over ALL values in `counts`, including years outside [y0,y1].
- Colors: chosen year `AMBER` (255,190,40), at its own height with no count floor; the chosen year is amber even with v=0 (a 2-row amber bar, per tests at :967-994 and :1629). A year with shows is the full `bar` color, a year without is `OFF` (46,46,58) at h=1, i.e. 2 rows. If `y` is outside [y0,y1] no bar is amber.
- Data path:
  - `states.py:305` `self._year_counts = model.snap.year_counts()`, and :351 on a refresh. `adapters.py:58` counts dates (not shows) per year.
  - `states.py:306` and :352 `self._combined = self._combined_of(snap)` (:321-324) is `snap.show_counts()` (`adapters.py:64`, shows per year) when `snap.bands() > 1`, else None. So a 2-band pick also gets the neutral combined footer.
  - `_post_dial` (`states.py:674-690`) builds `Dial(show, show_days, self._year_counts, hot=..., combined=self._combined)`. `show` is a `ShowView` with `date=(m, d, y)`, so the chosen year is `y = s.date[2]` (:340 `m, dd, y = s.date`). `anim.Dial.start` (`anim.py:384-398`) passes `*args` and `**options` (including `combined`) straight to `screens.dial`.
  - The range comes from `theme.year_range(s.collection)` (`theme.py:241`: ui.json override, then `BANDS` table, else None). With None it falls back to min/max of `year_counts`, or (y, y).
  - The Year knob range is set in `app.py:524-525` from `snap.years`, so y stays inside the snapshot's years but not necessarily inside a table/override range.
- Elements above the footer (rows):
  - Reels y 17..52 (`REEL_Y, REEL_H = 17, 36`, :42).
  - Hint labels y=54 and "then press SELECT" at (5,70) (:374-375), hint mode only.
  - Venue lines at y=57 and y=72 (`TEXT(13)`, :379), or "No shows in y" and "Turn YEAR for more" (:381-382), or "No show this date" and "Press DAY for the next" (:384-386). All end by about y=88.
  - Day dots: other days y 94..96 (:394); the chosen day is a box y 91..98 (:392).
  - Rows 99..104 are empty today. The tallest bar today starts at y=105.
  - Rows 125..127 are black in the years footer. The progress bar (`_progress`, :116) is drawn only in the now-playing branch.
- Does a 7x3 triangle fit above a 15 px bar? Yes. Rows 99..108 are free (10 rows) under either reading of "15 px". The tallest bar's top row is y=109 (16 rows) or y=110 (15 rows).
  - A 3-row triangle at y 105..107 leaves row 108 as a 1 px gap above a y=109 bar and clears the day box (ends y=98) by 6 rows.
  - At y 106..108 it would touch a 16-row bar's top row (109), not overlap.
  - A 7 wide, 3 tall triangle is an odd number of columns, so it is symmetric only about a whole pixel (widths 7,5,3 and a 1 px tip as a 4th row, or 7,5,3).
- Horizontal fit: bar centres lie between x=5 and x=153. A 7 px triangle (centre ±3) then spans at least x=2 and at most x=156, so it is never off screen. A clamp only matters if the intent is to stay inside the footer extent 5..153. For a 1 or 2 px wide bar (62 years) the centre is a half pixel or on the bar's single column, and the triangle's odd width needs a rounding choice.

## 2. Other footers and other users
- The Dial has only two footers: `years` (:399-413) and `now` (:414-424: a polygon `(5,107),(5,117),(12,112)` (:418), date text at y=105, track, and `_progress` at rows 125..127). There is no months or days footer. The day dots (rows 91..98) are the only other thing near the footer and sit above it.
- No other function draws the years bars. `screens.py:293` (`cd.rectangle((0, top-16, W, 124))`) is in the landing/playing caption, unrelated. `screens.py:796` is a comment on the info screen.
- Callers of `screens.dial`: `anim.py:391,398` (`Dial.start`), `test/ui_samples.py:147-158,238`, many tests. `states.py` only builds the `Dial` request (:686); it does no drawing.
- Push, patch and hash logic:
  - `prebuild.py` patches only rows 125..127 (`BAR_TOP = 125`, :46) of text/Landing frames. It does not touch the Dial, and the years footer (up to y=124) does not overlap those rows.
  - `render.py` `BAR_BOX = (0,0,WIDTH,17)` (:36) is the top hold bar, not the footer.
  - A Dial roll pushes only the hot reel's box `(x, REEL_Y, w, REEL_H)` (`anim.py:400`) after the first frame. `docs/UI.md:648` says: "the first frame pushes what changed". The first frame uses `anim.ROWS` (`render.py:785`), and `_push_rows` (`render.py:912-920`) diffs against the panel picture row by row, so a moving triangle or recolored bars on a year change are pushed by that first full diff. Nothing in the code hashes or hard-codes the footer rows. Runs of changed rows less than `GAP_ROWS = 4` (:26) share a push.
  - Because a new triangle is a changed small area, the first frame will push rows from about 105 to 124 as part of the diff. No code change is required for that.
- Docs that name the footer: `docs/UI.md:400` (Dial and its reference names), `:571` (the `Dial(...)` row, `combined`), `:796-800` ("neutral bars, the current year amber"). The `screens.dial` docstring (:325-334) must keep the reference names, since `test_references_complete__every_name_stands_in_a_docstring_of_screens` (`test/test_ui_screens.py:579`) checks it.

## 3. Colors
- `theme.py:14-19`: BLACK (0,0,0), INK (255,255,255), MUTE (178,178,192), FAINT (92,92,108), OFF (46,46,58), AMBER (255,190,40). NEUTRAL at :130 as above.
- No named dimming helper exists. The only existing 45% brightness code is inline: `screens.py:234` and `anim.py:264`, `rc = Image.merge("RGBA", [*[c.point(lambda v: int(v * 0.45)) for c in rc.split()[:3]], rc.getchannel("A")])`, applied to an image's channels. `viz.py:121` uses `tuple(c * 0.35 for c in colors[0])`. I found no color-tuple helper in theme.py, screens.py or viz.py (grep for `_?dim|mix|shade|lerp|blend|darken` found only unrelated `fade`).
- The 45% value with the existing `int(v * 0.45)` truncation: GD accent (255,64,84) -> (114,28,37); NEUTRAL[1] (244,244,236) -> (109,109,106); Dead and Co (70,215,120) -> (31,96,54); Phish (60,160,255) -> (27,72,114). With plain `round` GD would be (115,29,38). Panel conversion dithers per pixel (`prebuild.py:14-16`), so on the panel the dimmed colors appear as RGB565 dither of these.

## 4. The references
- Files showing the years footer (all in `test/reference/ui/screens/`): `S04a-dial-first-run.png`, `S04b-dial.png`, `S04b2-dial-rolling.png`, `S04c-dial-noshow.png`, `S04d-dial-noyear.png`, `S04f-dial-today.png`, `S04g-dial-all-bands.png`, `S04h-dial-two-bands.png`, `S15-dial-year-range.png`. That is 9 files.
- `S04e-dial-while-playing.png` uses the now-playing footer (`now_playing=` with footer "auto"), so it should not change. Strip `anim/A12-reel-roll-strip.png` is cropped to `(60,17,31,36)` (`ui_samples.py:267`), above the footer, so it should not change.
- How they are made: `tools/render_screens.py` runs `samples.SCREENS` and `STRIPS` (`test/ui_samples.py:142+`, calls at :147-158) and saves to `--out`. `--update-references` with no names rewrites only the ones that fail the comparison. `--update-references NAME ...` rewrites the named ones that differ at all (:148-150). It refuses (exit 2) without Pillow raqm (:125-128, `ui_samples.raqm_problem`) and refuses an `--out` inside `test/` (:112). Diff images go to `<out>/diff/<name>.png`. The tool writes through `main(argv)` and exits 0 even with differences (:157).
- Compare tests: `test_ui_screens.py:591` (screens, via `ui_samples.compare(reference_screen(name), fresh(render_screen, name))`), :600 (strips), and :1899-1905 (the tool's `full_run` output against the references).
- Tolerance (`ui_samples.py:27-29`, asserted at `test_ui_screens.py:621`): mean per-channel difference under 2 (of 255) AND fewer than 10 pixels with any channel differing by more than 24. A year-bars change moves far more than 10 pixels, so those 9 will fail until regenerated.
- Samples and view facts: `GD` (`ui_samples.py:81`), `GD_YEARS` (:94-96) with years 1965..1995 (30 listed years, 1975 missing, max 145), `MAY77` day set (:97), `ALL_BANDS_YEARS` (:111-113) with 25 listed years 1965..2024 (so n=60, max 300), `combined=ALL_BANDS_YEARS` only in S04g and S04h (:157-158; both use `replace(GD, bands=1 or 2)`, date 5/8/1977). `GD` has `collection="GratefulDead"` so the span is the table's 1965..1995 (n=31). Chosen years: 1977 in most; S04c 1977 (May 6); S04d 1975 (no show, `set()` days); S04b2 1977; S15 1977 with `year_text`.
- Other golden or design comparisons: none that would break from a Dial change that I found.
  - `test/fixtures/make_ui_engine_golden.py` / `ui_engine_golden.npz.xz` is the viz engine golden (its docstring says it imports nothing from timemachine). I did not open the .npz.
  - `plans/ui-engine/design/gizz_ui.py:302-349` is the old design copy of dial (old bars: x 5..155, `h=19*v/mx`, bottom 124). It is mentioned in docs and plans but I found no test that imports it (grep on the file names found only `make_ui_engine_golden.py` among test files, and that file does not render the Dial).
  - `plans/ui-screens/validation/v1-ui-screens-tests-pass.py` is an old validator script.
- Other tests that assert footer pixels and will break with dimmed accents, 15 px, a triangle, or no amber without count:
  - `test_ui_screens.py:964-994` (`footer_row`, y=124: `[AMBER]*4` at x125..128, `row[124]==BLACK`, `row[129]==BLACK`, `row[130]==OFF`, `row[5..7]==OFF`, `row[153]==OFF`, `row[154]==BLACK`; unknown band: `row[5]==acc` at :982,985, `row[40]==OFF`, `row[65]==AMBER`).
  - `test_ui_screens.py:1620-1631` (zero or empty counts give the "lowest" bars; unknown band without counts has amber at x5 and 153, black at 4 and 154).
  - `test_ui_screens.py:2192-2202` (`test_empty_year_bars`: rows 123 and 124, bars 2 rows high, `getpixel((10,122))` black, OFF `(46,46,58)` and black gaps, amber at x63..65).
  - `test_ui_render.py:2364+` and :2367-2739 compare `anim.Dial` output with `screens.dial` (self-consistent, so they follow any change).

## 5. Width arithmetic (present formula, bars of `int((i+1)*150/n) - int(i*150/n) - 1` px, min 1; first bar starts at x=5, last bar ends at x=153 in every case)
| span | n | step | bar width in px |
|---|---|---|---|
| one year | 1 | 150 | 149 |
| Dead and Co 2015-2026 | 12 | 12.5 | 11 or 12 |
| JRAD 2013-2026 | 14 | 10.7 | 9 or 10 |
| Billy Strings 2012-2026 | 15 | 10 | 9 |
| King Gizzard 2010-2026 | 17 | 8.82 | 7 or 8 |
| Jerry Garcia Band 1975-1995 | 21 | 7.14 | 6 or 7 |
| DSO 1997-2026, Osees 1997-2026 | 30 | 5 | 4 |
| Grateful Dead 1965-1995 | 31 | 4.84 | 3 or 4 |
| Widespread Panic 1986-2026 | 41 | 3.66 | 2 or 3 |
| Phish 1983-2026 | 44 | 3.41 | 2 or 3 |
| Allman Brothers 1969-2014 | 46 | 3.26 | 2 or 3 |
| ALL BANDS, 62 years | 62 | 2.42 | 1 or 2 |
- Gap is the black column after each bar (width = step minus 1), so a bar of 3+ px with a gap has a step of 4+.
- The brief's "12 to 46 years" range: 12 is Dead and Co (table), 46 is the Allman Brothers. The 15 later picks have no years yet, so their widths are unknown.
- Edge distances: the first bar's left edge is 5 px from x=0 (columns 0..4 black). The last bar's right edge (x=153) is 6 px from x=159 (columns 154..159 black, 154 is the gap column). Triangle centres are at least 5 px from either screen edge for a 1 px bar, so a 7 px triangle sits at x>=2 and x<=156.

## Risks and unknowns
1. "15 px" is ambiguous with the inclusive rectangle (15 or 16 rows), and so is "at least 1 px" and "at least 3 px" (h=1 is 2 rows today). The tests count rows exactly (`test_empty_year_bars`).
2. A bar-width gap rule has two readings. By the bar width: at 41 to 46 years the width is 2 or 3 mixed within one footer (Panic, Phish, ABB), so "gap when a bar is at least 3 px" would give a gap on some bars and not others unless decided per footer (n, or mean) or on the step. At 62 years a no-gap bar fills its whole step, so the last bar would end at x=154 instead of 153 and bars become 2 or 3 px wide.
3. "Years without shows": ruling is silent on the empty year bar color/height. Today `OFF` (46,46,58) at h=1 (2 rows). A 45% accent next to OFF is the contrast Vesper's sheet decides, and the sheet is not in the repo (`plans/artists/` has only BRIEF.md and coding-flow-state.md; no `vesper-histogram-ruling.png`).
4. The chosen year can lie outside [y0,y1] (table or override range narrower than the data, e.g. a new band whose `years` in the list excludes a year with shows, or `y` not in the combined span after a snapshot refresh). Today no amber bar is drawn then. A triangle at that year has no bar to centre on. Also `mx` includes counts from years outside the range, so scaling can be set by a bar that is not drawn.
5. Chosen year with no shows (S04d, "No shows in 1975") is drawn today as an amber 2 row bar. The ruling's "at least 3 px tall" applies.
6. A triangle over a half-pixel centre (even bar width) has no exact center for a 7 px wide shape; a rounding rule is needed.
7. No existing dim helper for a color tuple; the inline `int(v*0.45)` truncation exists only for image channels (`screens.py:234`, `anim.py:264`). Truncation versus rounding changes values by 1 (S04 references are compared with tolerance 24 per pixel, but they are regenerated anyway).
8. Tests that pin the old footer will fail and need edits (list in item 4): `test_ui_screens.py` :964-994, :1620-1631, :2192-2202. The reference names count test `len(SCREEN_NAMES) == 68` (:544) stays unchanged as no new screen is added.
9. Docs to update with the change: `docs/UI.md:400` area, :571 and :796-800 ("neutral bars, the current year amber"), `screens.dial` docstring (:325-334, keep reference names).
10. The references can only be regenerated where Pillow has raqm (`tools/render_screens.py:125-128`); on the Mac `brew install fribidi` is needed, per `DEVELOP.md`. I could not run anything to check that.

Files: /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py, /Users/drayensor/dev/gizzstream/timemachine/ui/theme.py, /Users/drayensor/dev/gizzstream/timemachine/ui/states.py, /Users/drayensor/dev/gizzstream/timemachine/ui/anim.py, /Users/drayensor/dev/gizzstream/timemachine/ui/render.py, /Users/drayensor/dev/gizzstream/timemachine/ui/prebuild.py, /Users/drayensor/dev/gizzstream/tools/render_screens.py, /Users/drayensor/dev/gizzstream/test/ui_samples.py, /Users/drayensor/dev/gizzstream/test/test_ui_screens.py, /Users/drayensor/dev/gizzstream/docs/UI.md
