# Discovery notes, drawing area (favorites, main at fc826bd)

## Brief claims checked

| Claim | Verdict |
| --- | --- |
| `menus.MAIN` (`ui/menus.py`) has 14 rows | holds (`timemachine/ui/menus.py:13-15`; RANDOM SHOW is index 2) |
| `Controller._row_<action>` runs one; levels are in `menus.LEVELS` | `LEVELS` holds (`menus.py:11`); `_row_*` not checked (Controller area) |
| THIS DAY uses `menus.thisday_rows`, `main_menu` rows, band name over `year · venue` | holds (`menus.py:69-76`, value `"{year} · {venue or '...'}"`; `states.py:1517`) |
| Picture names `S10a`, `S10b`, `S10c` are the main menu pictures | holds (`S10a-menu`, `S10b-menu-scrolled`, `S10c-menu-end`; `test/ui_samples.py:185-187`) |
| The Dial has a tape or band count on the top row | holds (`screens.py:370-380`: `N TAPES` when more than 1; `N BANDS` replaces it when 2 or more; right-anchored at x 155) |
| Ruling 13: only S10a/b/c may change, all others byte-equal | consistent with the drawing code (see item 4), but existing tests pin S10 by sha256 and forbid new pictures (risk 1) |
| Ruling 3: a non-favorite screen is pixel-equal to today | about new work; achievable if the flag defaults to off |
| The mockup is not in the repo | not found, as stated (I did not search exhaustively) |

## 1. Top row of Dial, Playing, Paused, Stopped, End of show

**Playing, Paused, Stopped, End of show:** one function, `playing_ui(s, state, seek)`, `timemachine/ui/screens.py:163-217`.
- Line 173: `label(d, (5, 1), fit(d, name.upper(), LABEL(), W - 10), acc, backed=True)`.
- Name is `band(s.collection)[0]`, upper case. Font `LABEL()` is Inter Bold 11 (`theme.py:65-67`). Colour is the band accent.
- Max width `W - 10` = 150 px, cut with an ellipsis by `text.fit` (`text.py:13-20`; it also strips trailing ` ,>-`).
- Nothing sits to its right on this row.
- `backed=True` (`text.py:49-55`) draws a black box from `bbox.x0-5` to `bbox.x1+4`, from row 0 to `bbox.y1+2`, because the record lies behind.
- The layer is RGBA and laid over the record by `playing()` (`screens.py:220-242`).

**Dial:** `dial()`, `screens.py:351-458`; top row at 364-380.
- Name at (5,1), same font and accent, no backing (black RGB picture).
- `room = W - 10 - (textlength(tapes) + 6 if tapes else 0)` (line 377).
- Count at `(W-5, 1)`, anchor `ra`, MUTE. It is shown only when `not top_left and settled and has`.
- With `top_left` (TODAY IN HISTORY, `:373-374`) the band name is not drawn at all.

**Who else shares this code**
- `playing_ui` is called by `playing()` (so also `landing` `:499`, `opening` `:513`, `closing` `:527` text frames) and directly by `anim.Spin.start` (`anim.py:254`).
- `dial()` is called only through `anim.Dial` (`anim.py:352-402`).
- **Ambient** (`screens.py:277-302`), **Travel** (`:464-483`) and the **Tapes list** (`tape_list` `:894` into `main_menu` into `_menu_frame` `:649`, title "Tapes") do not call either top row. They need no change. None of them draws a band name on its top row.
- `label()` itself is shared by menus, notices and the hold bar; the heart does not need to change it.

**What a 7x7 heart right after the name touches**
- **Width:** `room` in both places must lose 7 px plus the gap, only when the flag is on. On the Dial it subtracts from the room left beside the count, so the count stays at x 155. A long name is cut more (today `WIDESPREAD P…` beside `9 TAPES`, `test_ui_screens.py:1339-1343`).
- **Position:** the heart's x is `5 + textlength(fitted name) + gap`. `label()` returns nothing, so the caller has to measure.
- **Playing backing box:** the box ends 4 px after the text, so a heart after it would sit on the record art unless the backing is extended or drawn for the heart.
- **Spin region:** the record box is `SPIN_BOX = (84,0,76,66)` (`screens.py:38`; `REC_C=(136,34)`, `REC_R=50`, `records.py:12-13`). A heart past x 84 is inside the turning-record crop. That works: `over = overlay.crop(spin box)` is pasted over every angle and its bytes are part of the ready-box cache key (`anim.py:259-269`). The overlay pixels must be opaque.
- **Hold bar:** `hold_bar` (`screens.py:128-136`) covers rows 0-16, so it hides the heart while a hold fills. Expected.
- **Drawing:** the fonts have no symbol glyph approach here; stars are drawn as polygons and pictures are not antialiased (`screens.py:702-722`). A heart would be a small polygon or point mask.
- **Carrying the flag:** `ShowView` (`screens.py:45-63`) is frozen and carries everything a screen draws. It is built positionally at `states.py:872-874` (`_view`), so a new field should go last with a default. It is also built at `states.py:683` (Dial) and `:780`, and bare in `prebuild.py:181`.

## 2. Pre-built transition frames

**Kinds** (`prebuild.py:40-43`):

| Kind | Record frames (key: kind, collection, date) | Scene frames | Text frames (draw the top row) |
| --- | --- | --- | --- |
| Landing | 4-11 | none | **12-15** |
| Opening | 4-13 | 14-21 | **0-3** |
| Closing | 3-8 | none | **9-11** |

- Record and scene frames call `playing(..., ui=0)`, which returns before any text (`screens.py:236`). They never draw a heart. Landing 0-3 and Closing 0-2 are never pre-built.
- **Text key** (`prebuild.py:51-54`): `(collection, date, venue, cleaned title, n, N, sbd, mtx, flac, room, offline)`. It has no favorite flag. **The flag must be added to this tuple.** Without it, a toggled heart is served from a stale frame.
- The rest then follows if the flag is a `ShowView` field:
  - `build()` draws text frames from `dataclasses.replace(ctx["view"], frac=0.0)` (`prebuild.py:186`).
  - `frame()` refuses a key mismatch and the frame is drawn live (`:161`).
  - `missing()` (`:141-147`) and `App._holder` (`app.py:309-324`) rebuild only the stale text frames.
- Views reach the holder through `pre_for` at `states.py:389` (Landing), `:1151` (Opening warm), `:1155` (Closing) and `:1161` (Opening). `pre_ahead` (`states.py:391`, `:694`) passes no text.
- **Not pre-built:** Dial and Spin are drawn live from the request.

**Re-post and redraw facts**
- `_post_play` skips a post when `view == last` (`states.py:890-896`). A `ShowView` field takes part in that equality, so a save on Playing or Paused re-posts.
- `_step_play` only calls `_post_play` in `playing`, `paused` and `ambient` (`states.py:922-923`). A removal that returns to Stopped or End of show must post that screen itself (Controller area).
- `Spin.continues` uses `same_show` (collection, date; `anim.py:185`, `:241-243`), so the record does not jump. A continuing run is still pushed as a first frame (changed rows of the whole picture, `render.py:517-556`, `:785`), so a heart left of the spin box reaches the panel.

## 3. `main_menu`, confirm, notice

**`main_menu(rows, sel, acc, title="Menu", current=None)`**, `screens.py:732-764`.
- **Row type:** `RowView` (`:66-77`): `text`, `value=""`, `kind="item"` (`item`, `back`, `muted`, `searching`), `collection`, `palette`, `scene` (list_menu only), `stars`, `reviews`. There is no label/value dataclass besides this, and no per-row "current" field: `current` is a row index argument.
- **Layout:** 3 rows of 37 px from y 16; `top = max(0, min(sel-1, len-3))`; counter `pos/total` top right.
- **Name:** upper case, `DISPLAY(24)`, cut to `W-30` = 130 px.
- **Value:** Inter Medium 11, cut to `W-20` = 140 px (with stars, less).
- **Current row:** name in accent when not selected, and a dot at right when not selected. A selected current row shows the chevron, not the dot.
- **Scrollbar:** when more than 3 rows (`:669-675`).
- **Value MUTE/BLACK:** the value is not cut to avoid the chevron; the chevron is at rows y+12..24 and the value is lower.
- **THIS DAY:** `thisday_rows(shows, names, venues)` (`menus.py:69-76`) gives `RowView(band, "1977 · venue")` and `RowView("BACK","","back")`, posted as `Static("Menu", ... main_menu(rows, sel, acc, "This day"))` (`states.py:1515-1517`).
- **Main rows:** `menus.main_rows` (`menus.py:50-66`) builds values from a dict keyed by name, with a `muted` dict keyed by action. Its docstring says "fourteen".
- **Date format:** the brief writes `5/8/1977 · …`. The repo has only `fmt_date`, which gives `MAY 8 1977` (`theme.py:73-75`). A numeric formatter is new.

**`confirm(title, question, note, yes, sel, acc)`**, `screens.py:808-832`.
- Title: top label, cut to 109 px.
- Question: upper case, `DISPLAY` 40, 34 or 30 to fit 150 px.
- Note: Inter Medium 12 on one line if 155 px or less, else up to 2 lines of Inter Medium 10 at 150 px.
- Buttons: `Cancel` (sel 0) then `yes`.
- There is no separate hint. Existing texts are in `menus.CONFIRMS` (`menus.py:16-20`).

**`notice(title, message, hint=None, color=AMBER)`**, `screens.py:867-888`.
- Title: `LABEL`, 150 px.
- Message: upper case, `DISPLAY(30)` up to 2 lines, else `DISPLAY(24)` up to 3.
- Hint: Inter Medium 12, up to 2 lines of 150 px at y 96 and 111; a third line is cut with an ellipsis.
- Posted as `Static("Notice", ...)` (`states.py:1278`).

**Brief strings against the widths.** These are estimates from pixel widths of similar strings in S10c, S13e and S16d, not measurements. A raqm render must confirm them.

| String | Limit | Estimate |
| --- | --- | --- |
| `Copying an audience tape for offline.` (hint) | 2 x 150 | about 220 px; 2 lines, not cut |
| `Copying another tape for offline.` | 2 x 150 | about 200 px; 2 lines |
| `Copying it to this box.` | 2 x 150 | about 135 px; 1 line |
| `This one streams only.` | 2 x 150 | about 130 px; 1 line |
| `Favorite added` (message) | 150 at size 30 | about 135 px; 1 line |
| `Deletes the copy on this box.` (note) | 155 at size 12 | about 170 px, so it drops to size 10; about 142 of 150, 1 line |
| `Remove it?` | 150 | fits at size 40 |
| `Hold YEAR to save a show` (menu value) | 140 | about 135 px; **tight, measure it** |
| `5/8/1977 · Grateful Dead` | 140 | about 125 px; fits; longer band names would be cut |

## 4. Main menu reference pictures

- Only `S10a-menu`, `S10b-menu-scrolled` and `S10c-menu-end` use `MAIN_ROWS` (`test/ui_samples.py:105-110`, `:185-187`).
- A 15th row changes all three: counter `/14` becomes `/15` (S10c also the position), and the scrollbar thumb goes from 23 to 21 px.
- Row positions (37 px pitch) do not change. S10a shows the same three rows.
- With the sample selections unchanged, S10b (sel 3) would show RANDOM SHOW / **FAVORITES selected** / THIS DAY, and S10c (sel 12) would select RESTART instead of SHUT DOWN. Whether to shift the sel values is a choice for the plan.
- **No anim strip shows a menu** (`STRIPS`, `ui_samples.py:269-276`). `S08*`, `S22*` and `S24a` use `main_menu` with their own rows and do not change.

**Tests tied to the 14-row menu**
- `test/test_ui_screens.py:1330-1336` asserts `"4/14"`.
- `test/test_this_day.py:331` compares `menus.MAIN` names with built rows.
- `test/test_ui_render.py:2174-2180` and `test_ui_screens.py:1763` iterate `MAIN_ROWS`.

## 5. References: names, generation, comparison

**Where things are**
- Files: `test/reference/ui/screens/<name>.png` (160x128) and `anim/<name>-strip.png` (frames stacked downwards).
- Calls behind them: `test/ui_samples.py`, `SCREENS` (`:146-226`) and `STRIPS` (`:269-276`). Pictures are compared after `viz.to_panel` (dither).

**Comparison** (`ui_samples.py:27-76`): pass when the largest channel mean is under 2 and fewer than 10 pixels differ by more than 24. A heart is about 30-40 pixels, so a missing heart would fail parity. Parity is tolerant; byte equality is enforced only by the sha256 pin.

**Generation** (`tools/render_screens.py:107-157`):
- `--update-references NAME...` writes the named pictures that differ; with no names, only the failing ones.
- It refuses without raqm, and refuses `--out` inside `test/`.
- A missing reference is treated as failing.
- Running it is an executor task; I ran nothing.

**Adding a reference, as the last builds did** (S04g, S04h, S24a: `test_fix_pack.py:1767-1833`):
1. A sample in `ui_samples.SCREENS`.
2. The name in `SCREEN_NAMES` (`test_ui_screens.py:504-517`).
3. The name in a docstring of a function in `screens.py` (enforced at `test_ui_screens.py:580-583`).
4. The PNG made by the render tool.
5. A per-build test that the new names have a sample and a reference within limits.

**Counts and pins to move**
- `len(SCREEN_NAMES) == 70` at `test_ui_screens.py:545` and `test_fix_pack.py:1830`.
- Exact file and sample lists at `test_ui_screens.py:550-560`.
- `test_fix_pack.py:1831-1833` asserts name sequences inside docstrings (`dial`, `main_menu`); append, do not reorder.
- `test_artists_fixes.py:270-290` pins 73 pictures by sha256 (`test/fixtures/artists_fixes/reference-sha256.json`, S10a-c at lines 37-39) and allows only the `REDRAWN` set as unpinned.
- `docs/CODEMAP.md:142` says 76 (70 + 6). `docs/UI.md:1276` says "68 screens", already stale.

**`test/reference/ui/anim`** (6, each `-strip.png`): A1-record-spin, A2-travel, A3-landing, A12-reel-roll, A13-opening, A14-closing.

**`test/reference/ui/screens`** (70, each `.png`):
S01-boot-wifi, S01b-boot-wifi-slow, S02-loading, S03-collecting, S03b-collecting-many, S03c-collecting-many-start, S04a-dial-first-run, S04b-dial, S04b2-dial-rolling, S04c-dial-noshow, S04d-dial-noyear, S04e-dial-while-playing, S04f-dial-today, S04g-dial-all-bands, S04h-dial-two-bands, S05-travel, S06a-playing, S06b-playing-sonos, S06c-playing-generic, S06d-playing-noband, S06e-seek, S06f-offline, S06g-hold, S07a-paused, S07b-stopped, S07c-ended, S08-tape-list, S08b-tape-list-stars, S08c-tape-list-stars-5sel, S08d-tape-list-stars-0sel, S09-travel-random, S10a-menu, S10b-menu-scrolled, S10c-menu-end, S11a-artist, S11b-artist-scrolled, S11c-switching, S12-info, S13a-confirm-shutdown, S13b-confirm-restart, S13c-shutting-down, S13d-restarting, S13e-confirm-wifi, S15-dial-year-range, S16a-speaker-searching, S16b-speaker, S16c-speaker-none, S16d-speaker-set, S17-sonos-missing, S18-fetch-failed, S19-no-wifi, S20a-ambient, S20b-ambient-title, S20c-ambient-gizz, S21a-setup-qr, S21b-setup-text, S21c-setup-qr-menu, S21d-setup-phone, S21e-setup-joining, S21f-setup-joined, S21g-setup-failed, S21h-setup-refused, S21i-setup-leaving, S21j-setup-trying, S21k-setup-cable, S22a-this-day, S22b-this-day-scrolled, S23a-volume, S23b-volume-zero, S24a-band-pick.

## Risks and open questions

**Verified in code**
1. **The existing suite will fail on the intended changes.** `test_r14_a_reference_picture_keeps_its_sha256` fails for redrawn S10a-c, and `test_r14_no_other_picture_appears` fails for every new picture. The pin file or `REDRAWN` must be updated under `test/`; the brief does not mention this.
2. `text_key` has no favorite flag (item 2).
3. Stopped and End of show are not re-posted by the play step (item 2).
4. The Dial's `top_left` mode has no band name, so "heart after the name" has nowhere to go on TODAY IN HISTORY. It is a Dial screen, so the plan should say there is no heart there.
5. The Dial hides the count while unsettled (`screens.py:370`), so the name has more room during a roll than at rest; a cut name and its heart can move when the Dial settles. The plan should also say whether the heart shows while unsettled. A date with no show must never show it (the one-band empty date keeps the band name, `states.py:681-682`).
6. The notice defaults to an AMBER title; the brief names no colour for `FAVORITES`. `confirm` also takes a top title, and the brief gives only the question and note for the remove screen.
7. `main_menu` takes one accent for the whole list, so favorites of other bands use whatever `acc` the Controller passes; rows have no per-band colour.

**Inferred, needs a raqm run**
- All string widths in item 3.
- The heart's exact rows: cap height of the label at y=1 should be taken from `textbbox`.

Nothing here needed an external library fact, so I made no web or Context7 lookups.

**Main files** (under `/Users/drayensor/dev/gizzstream/`): `timemachine/ui/screens.py`, `timemachine/ui/prebuild.py`, `timemachine/ui/anim.py`, `timemachine/ui/menus.py`, `timemachine/ui/text.py`, `test/ui_samples.py`, `test/test_ui_screens.py`, `test/test_artists_fixes.py`, `test/fixtures/artists_fixes/reference-sha256.json`, `test/test_fix_pack.py`, `tools/render_screens.py`.
