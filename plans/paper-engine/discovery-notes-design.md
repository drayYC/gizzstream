# Discovery notes: paper-engine, design package

D = `/Users/drayensor/dev/gizzstream/plans/paper-engine/design`, R = `/Users/drayensor/dev/gizzstream`. Read-only; no commands or tests were run, and no external lookups were made.

## Brief claims checked

| Claim | Result | Evidence |
|---|---|---|
| Package has papermoon/, tools/, fonts/, reference/screens, reference/anim | holds | Glob of D |
| reference/screens has 111 pictures | holds | Glob count: S01-S25 = 85, M01-M23 = 23, L01-L03 = 3 |
| reference/anim has 12 of 56 strips | holds | 12 files; `strips()` builds 56 with the app importable (D/tools/strips.py:73-302) |
| Package leaves out overview/ and 44 strips | holds | no overview/. D/README.md:13-20 still describes overview/ and 56 strips |
| Six fonts with licenses | holds | 6 .ttf, 4 license files in D/fonts/licenses/ (SofiaSansCondensed, PaperMoonCut, SpecialGothicExpandedOne, SpecialGothicCondensedOne) |
| Tools named samples, strips, render, check, soak, bench, panel, data/ | holds | D/tools/ |
| hands, mybox, boxcheck, fonts.py, play.sh stay in design | holds (they exist) | play.sh is D/play.sh, not in tools/ |
| hands.py is a stand-in | holds (imports and paths only read) | D/README.md:100-104 |
| `core.to565` / `core.from565` | holds | D/papermoon/core.py:178-189, see item 3 |
| gallery.py imports ui.artpack inside a function | holds | D/papermoon/gallery.py:641-647 (`_artpack`, ImportError gives None) |
| papermoon imports only itself, stdlib, numpy, Pillow, ui.artpack | holds | item 1 |
| tools/check.py subcommands states, bands, shows | holds | D/tools/check.py:4-7, 308-316 |
| panel.py Sender is a small model without the listed cases | holds | D/tools/panel.py:12-50 |
| Every reference redraws with no difference; check 0 problems | not verified | needs a run |
| theme.FONTS_DIR is timemachine/fonts; setup.py lists data files | setup.py holds | R/setup.py:61-72; theme line not re-checked |

## 1. papermoon/ (29 files)

All intra-package imports are relative, so no package name is assumed. The one absolute app import is gallery.py:644 `from timemachine.ui import artpack`. No other in-function import was found.

| File | Module-level imports (line) |
|---|---|
| `__init__` | docstring only |
| adapter | re(4); .night(6); .words(7) |
| core | collections, hashlib, math, os (3-6); numpy(8); PIL Image, ImageDraw, ImageFilter(9) |
| cuts | math; numpy; .core(8), .paper(9) |
| dial | functools, math, re; numpy; PIL; places, core, letters, night, paper, record, standing, words (10-17) |
| favorites | math; numpy; PIL; places, core, dial, letters, lists, playing, standing (8-14) |
| gallery | math, os; numpy; PIL(9); core, record, sheets, sky (11-14) |
| letters | functools, math, os, re, unicodedata (3-7); numpy; PIL incl. ImageFont(10); core(12) |
| liquid | math; numpy; core, sheets, shirt |
| lists | functools, math; numpy; core, letters, record, standing, words (8-12) |
| looks | functools; numpy; core(8) |
| messages | math; numpy; PIL; core, dial, letters, night, paper, record, standing, words (8-15) |
| motion | math; numpy; core, dial, letters, night, record (8-12) |
| night | functools, math, dataclasses; numpy; cuts, letters, places (9); core, letters, looks, paper, record, sky, words (10-16) |
| paper | math; numpy; core |
| places | re; letters.plain(6) |
| playing | core, night, record, standing, words (3-7) |
| program | re; gallery, liquid, road, rose, sea, shirt, works (5); core(6) |
| record | functools, math; numpy; core(9) |
| road | math; numpy; PIL; cuts, places, core, letters, paper, record, sheets, sky (8-14) |
| rose | math; numpy; core, record |
| sea | math; numpy; PIL; core, looks, paper, record, road, sheets (8-13) |
| sheets | math; numpy; core, looks (11-12) |
| shirt | math; numpy; core, sheets |
| sky | functools, math; numpy; core, record |
| standing | functools, math; numpy; core, letters, words |
| trip | math, re, time (3-5); numpy; core, dial, letters, looks, night, playing, record, sky, standing (9-17) |
| words | functools, re; places(7), letters(8) |
| works | math; numpy; core, record, sheets |

**Paths**
- D/papermoon/core.py:14 is `FONTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")`. At `timemachine/ui/papermoon/core.py` this gives `timemachine/ui/fonts`. It needs one more level to reach `timemachine/fonts`.
- gallery.py:676 reads `~/.gizzstream/art`, with `artpack.BUILTIN_ROOT` as well (R/timemachine/ui/artpack.py:27, which is `ui/art`).
- papermoon reads no data file and no `timemachine/` file directly (no `open()` found). art pack files are read through artpack.

**Fonts opened**
- letters.py:217-220: `PaperMoonCut-Black.ttf`, `PaperMoonCut-Regular.ttf`, `SofiaSansCondensed-Bold.ttf`, `SofiaSansCondensed-850.ttf`. These open at import time (`Face.__init__`, letters.py:82-86).
- favorites.py:16-17: `SpecialGothicExpandedOne.ttf`, `SpecialGothicCondensedOne.ttf`.
- None is in R/timemachine/fonts/, which holds DejaVuSansMono-Bold, FreeMono, ariallgt, Inter x3, LeagueGothic and two licenses. There are no name collisions.

**Global state and caches**
- core.py:15 has the YY/XX grids and core.py:172-175 the dither constants. `core.Shelf` (core.py:18-35) has no lock.
- letters.py: `_fonts = Shelf(72)` (15); one shared `_probe` ImageDraw (22); `lru_cache(4096)` (61); `Face.masks = Shelf(240)` and a `Face.wide` dict cleared above 4000 (86-99); a global `PROBE` checker hook (136-142, also night.py:226-227).
- looks.py: mutable `OWN` (116); `_undesigned` `lru_cache(96)` (188); `_decade_labs` computed at import (232).
- night.py: `Shelf(48)` in Gel (88-90); `gel_for` `lru_cache(8)` (103); `Night.shelf = Shelf(32)` (129). The comment at :141 says about 15 MB at most.
- record.py: `KNOWN` dict filled at import and by `know()` (122-129); `lru_cache(8)` (132).
- sky.py: `SKY` and `FLY` are built at import (72, 156); `wob` dict (31, 36-40).
- Other caches: places.py:122 `REGION` filled at import; sheets.py:293 `_table` dict; dial.py:113 (1), 161 and 166 (32); lists.py:38 (512); standing.py:25 (64), 74 (72, `pressed`); words.py:58, 99 (512).
- The plain dicts have no cap.

**Clock and random**
- No `random`, no `datetime`, and no time is read. The one clock use is `time.sleep(rest)` at trip.py:77 in `Trip.prepare`.
- Randomness is `core.seed` (md5, core.py:39-40) and xorshift32 `Rand` (core.py:43-67).
- adapter.py:70 hardcodes year 2026 when `last` is None.

**adapter.py**
- Functions: `view` (12-39), `KINDS` (9), `same_stage` (42-55), `stage` (58-63), `face` (66-70), `sentence` (76-80), `items` (83-97), `Posted` (100-118). It imports nothing from the app.
- `view` reads `s.collection` and `s.date`, and by `getattr` frac, n, N, track, venue, sbd, mtx, room, tapes, bands, offline, flac, fav.

**Coupling to artpack**
- gallery.py:670-696 and 761-765 call `pack_for`, `BUILTIN_ROOT`, `pack.stencils`, `pack.sprites` and `icon_mask(code, 116, 84)` (R/timemachine/ui/artpack.py:68, 27, 151).
- Signatures exist. Behaviour was not checked.

**What must change to move:** only core.py:14.

## 2. tools/ and play.sh

| Tool | Path setup and papermoon imports | Imports a stay-behind file | Command line | Reads |
|---|---|---|---|---|
| samples.py | no sys.path line, relies on the importer; imports 7-17 | no | none (a library: `screens()`, `more()`, `jobs()` at 732, `ahead()` at 806) | `DATA` = own dir/data (32): shows.json, bands.json (at import, :143), qr.json |
| strips.py | `sys.path` 6-7; imports 8-15; `samples` 16 | no | none (`strips()`) | `S.DATA/shows.json` (75) |
| render.py | `sys.path` 20-21; imports 26-29 | no | `[prefix...] [--out DIR] [--compare] [--sheet DIR]` | `REFERENCE = dirname(HERE)/reference` (31) |
| check.py | `sys.path` 16-17; imports 21-29; `samples` inside `states()` (201) | no | `states` (default), `bands [part]`, `shows [file] [part]`; exit 0 or 1 | `DATA` (145): bands, venues, songs, shows .json |
| soak.py | unconditional `sys.path` 18-19; imports 22-24 | **yes: `import hands as X` at :82** | `scenes SECONDS [kinds] [run]`, `hands SECONDS [run]`; defaults `scenes 30` | bands, venues, shows .json (26) |
| bench.py | `sys.path` 17-18; `panel` 19; core 20; `samples` 62, 88, 104; program 105 | no | `--soak MIN` plus panel options | /proc/self/statm, thermal_zone0 |
| panel.py | no sys.path line; `from papermoon.core import H, W` (9) | no | `main()` adds `--flip --rgb/--bgr --brightness --repo --no-panel` | `~/.gizzstream/ui.json` brightness (81-87) |

**After the move to tools/papermoon/**
- The one line that breaks because a file stays behind is soak.py:82. Only the `hands` mode dies (`ModuleNotFoundError`); `scenes` mode is unaffected.
- The design folder stays whole and self-contained, so hands.py, mybox.py, boxcheck.py (`from check import ...` at :18) and fonts.py keep working against the design copies.
- hands.py also loads `data/songs.json` from its own folder (:176). fonts.py needs fontTools and writes into design/fonts.

**Output**
- render.py without `--compare` writes PNGs under `--out` in `screens/` and `anim/`. `--sheet` writes contact sheets and opens `SofiaSansCondensed-Bold` (:58).
- check.py prints `states: N drawn in S s, P problems, lowest contrast X (who)`. It uses the global `letters.PROBE` hook (77-83).
- bench.py and panel.py end with a "paste this back" block.

**`render.py --compare`** (render.py:80-88)
- It draws each picture first, then looks for the reference file.
- A missing file is counted and listed as a difference ("there is no reference of that name"), and the exit code is 1.
- A size mismatch scores (255, W*H).
- `difference()` (49-53) takes, over frames, the largest channel mean difference and the count of pixels whose largest channel difference is over 24. A picture fails at mean >= 2 or pixels >= 10.
- It has no raqm check.
- With only 12 strips present, a plain `--compare` fails: 44 missing with the app importable, 40 without. Ruling 11 (compare only strips that are there) needs a change in render.py, or name prefixes. Prefixes only narrow by name start.

**Strip list**
- 52 strips always draw. 4 more (`scene-{art,bounce}-{dead,gizzard}`) are added only if `gallery._artpack()` works (strips.py:287-294).
- The 12 present are dial-day, dial-year, travel-off, travel-land, playing-pause, hold, favorite-playing, menu-roll, message-fallen, art-open, art-next, art-close.
- The screens' art pictures use tiedye, rose and tunnel only (samples.py:502-508), so no screen reference depends on art packs.

**Import side effects**
- render.py:22 sets `os.environ["HOME"]` to a new temp dir at import and leaves the dir.
- soak.py:30 sets `np.seterr(all="raise", under="ignore")` process-wide.

**play.sh**
- It uses `~/tm-env/bin/python`, else python3 (8-9). The default command is `hands` (10).
- `check` runs `nice -n 15 tools/boxcheck.py` (12-14).
- `hands` and `bench` set an EXIT trap, run `sudo systemctl stop timemachine`, then `tools/$what.py` (15-22). The service is started again by the trap. Anything else exits 2.
- It runs the design's own tools, papermoon and fonts, so H3 `bench --soak 20` measures the design copy and the design's Sender, not the installed `timemachine.ui.papermoon` or the app's ui-push. Only `Display` comes from the installed package (panel.py:90-107).
- Its header says it changes nothing on the box, but it uses sudo.

## 3. RGB565 and the Sender

core.py:171-194:
- `_BAYER` is the 4x4 matrix /16 - 0.5 in float32. `_STEP = [255/31, 255/63, 255/31]`.
- `_OFF = np.tile(_BAYER, (H//4, W//4))[..., None] * _STEP`.
- `to565(rgb)` computes `clip(rint((a + _OFF)/_STEP), 0, top)` and packs `r<<11 | g<<5 | b`.
  - Input is (128,160,3) only, float or uint8. Other sizes fail on broadcast.
  - Output is uint16 (128,160) in native byte order.
  - There is no BGR swap, rotation or region offset. The dither is anchored at the screen origin.
- `from565(p)` returns uint8 (H,W,3) by `r*255//31`, `g*255//63`, `b*255//31`.
- `panel(rgb)` is `Image.fromarray(from565(to565(rgb)))`.
- Callers swap to big-endian before push with `.astype(">u2")` (bench.py:72, 113). `Display.push(data, x, y, w, h)` takes big-endian landscape rows (R/timemachine/ui/display.py:193).

**Against today's dither**
- R/timemachine/ui/viz.py:360-364 `rgb_to_panel` uses the same level formula. `to_panel` (388-402) works in float64 and keeps `level*step` truncated to uint8, not `level*255//top`.
- The spec notes that exact-halfway pixels can round differently (12 of 20,480 in noise, SPEC-OVERHAUL.md:455-456).

**Sender** (panel.py:12-50)
- It holds one slot `box`, a `threading.Condition` and a daemon thread `ui-push` started in `__init__`.
- `send(data, note)` waits up to 1.0 s for `box is None or not open`, ignores the result, then sets the box.
- `_run` waits with no timeout, then does `display.push(data,0,0,W,H)`, `display.tick()`, `on_shown(note, monotonic)`, `box = None`, `notify_all`. The box stays full while its picture is being pushed.
- `close()` clears `open`, notifies and joins for 2 s. A pending picture is still sent.

**What it leaves out**
- After a 1 s timeout `send` overwrites the box, and `_run` then sets `box = None`, so the newer picture is silently lost.
- There is no try/except. An exception in push, tick or on_shown kills the thread, and every later send waits 1 s.
- The push result is ignored, `on_shown` fires even after a failed push, and there is no resend.
- `close` returns nothing, so a stuck thread is not reported.
- Fades are not handled (bench.py:129 and 110-116 do them from the main thread, outside the Sender).
- `tick` runs only after pushes, so a light ramp stalls when nothing is sent.

Also in panel.py: `NullPanel`/`NullDisplay` (53-78) and `open_display` (90-107). `open_display` builds the app's `Display` (R/timemachine/ui/display.py:119) and falls back to inserting `--repo` (default `~/gizzstream`) into sys.path.

## 4. SPEC-OVERHAUL sections 8 and 9, and the rulings

**Section 8** (D/SPEC-OVERHAUL.md:418-456)
- OV-45: 30 whole pictures a second. Boxes and changed rows are no longer needed.
- OV-46: one thread draws and another sends, with room for one picture. Drawing waits only while the last one is on its way out. ui-renderer is the only drawer and the sender the only thread touching the panel. panel.py's Sender is a small working version.
- OV-47: paper steps 30, 20, 15, 10. `fps_cap` 1..30, default 30, and a file saying 20 keeps 20.
- OV-48: make ahead on ui-prebuild (Trip.prepare 0.45 s into the flight, Dial picture 1.2 s after Playing, next scene, postmark at 0.25 s of hold, menus 0.3 s after opening; Trip.prepare rests 5 ms; lists.Looks is lazy).
- OV-49: `sys.setswitchinterval(0.0005)`, and `gc.collect(); gc.freeze()` once after everything is loaded.
- OV-50: every cache has an end; `core.Shelf` is thread-safe; sizes 32 show, 48 gel, 240 face, 72 font sizes and date pieces, 8 gels.
- OV-51: a progress update must not build a new stage (`adapter.stage`).
- Dither: the shipped 4x4 in float32.

**OV-16** (83-87): palettes and eras stay four colors (`looks.gel_of`/`record_of`). A new optional `gel` gives seven colors directly. `accent` is read and no longer used.

**Section 9** (458-563)
- The adapter imports nothing; `view(show_view, name, clean, kind)`. `ShowView` lacks `kind` and `saved`.
- Mapping table at 467-482.
- Run example at 486-496: `rate, length = 30.0, None`, and `frame(i)` returns `Frame(to565(...))`.
- Settings at 560-563: visuals, tour, ambient_delay_s, seen_dial_hint, brightness and art keep their meaning; `fps_cap` per OV-47; band keys name, years, palette, eras, scenes, cues, and gel (new); accent does nothing; `looks.set_own` is called once, like `theme.set_overrides`.

**Where the brief differs**
1. The send thread exists only with look `paper` (ruling 3). OV-46 and BUILD-ORDER.md:21-36 apply it to everything.
2. `fps_cap` stays 1..20 for today's look, and `paper_fps` is 1..30, default 30 (ruling 6). This replaces OV-47 and BUILD-ORDER's "fps_cap up to 30".
3. OV-49 as corrected (ruling 8): the switch interval is set in `app.main` before the loader starts; `gc.freeze` runs once after the first load, off ui-renderer, ui-push and ui-app; today's look gets neither.
4. Today's look keeps boxes and changed rows (OV-45 says they are no longer needed).
5. The brief adds tier rules on max(draw, push): down over 31/45/60 ms, up at or under 26/38/52, with 2 s and 5 s windows (ruling 7). The spec has none.
6. Sharing (ruling 4) adds the cases the Sender lacks.
7. `gel` gets validation: seven colors of three whole numbers 0..255, a wrong one dropped whole (ruling 12). The design code has none.
8. Scenes and cues keep today's names until build 4. OV-41 (section 6) and the settings text accept old names through `program.OLD`.
9. OV-48 (make ahead) and OV-51 (stage reuse) are not in this build's brief, and `ui/prebuild.py` is not touched.
10. GZ-D-047 and other earlier decisions hold for today's look (ruling 1), whereas KEEP-CHANGE-DROP.md:70-97 changes GZ-D-013 to whole pictures, a second thread and 30 a second.

## 5. looks.set_own and gel

`set_own(bands)` (D/papermoon/looks.py:133-136) is `OWN.clear(); OWN.update(bands or {})`. It writes only the module dict `OWN` (:116), keyed by collection code. It validates nothing and clears no cache. Its docstring says to call it once at start, and pictures already drawn are not redrawn.

**Reads**
- `own.get("gel")`, `"palette"`, `"eras"`. `name`, `years`, `scenes`, `cues` and `accent` are not read by looks.
- `from_palette` (169-172): true if own gel, palette or eras is truthy, or if the band is `BY_ALBUM` and in `ALBUMS`.
- `own_look` (175-185), with a truthy gel:
  - The gel is made into float tuples with no length or range check.
  - The record colors are `own["palette"]` or `[gel[2], gel[1], gel[3], gel[5]]`, so it needs at least 6 entries, else `IndexError`.
  - Gel beats palette and eras.
- Without a gel:
  - The owner's `eras` replace `ALBUMS` for that band. They are expected as (first_year, colors) pairs in ascending order, and the last with `first <= year` wins.
  - `palette` beats the era row.
  - A date before the first era with no palette gives None, and the designed look is used.
- `gel_of` (139-155) and `record_of` (158-166) take four colors.

**Missing or wrong field**
- A missing field is skipped.
- A wrong type raises (ValueError, TypeError or IndexError) at draw time, when a Night is built (night.py:118), not in `set_own`.
- More than 7 gel colors are accepted.
- Ruling 12's check therefore has to happen before `set_own`, in the app's settings. An unknown band field is dropped with a log line today (BRIEF.md:44). Whether the app's `eras` shape equals looks' pairs was not verified (settings area).

**Looks that exist**
- Designed gels (looks.py:11-17): dead70, flightless, frost, ember, lagoon.
- Added (66-74): dead60, dead80, dead90, deadco, jrad, dso, strings.
- Pool of 12 for other bands (19-32): lagoon, sorbet, harvest, northern, cherry, denim, moss, canyon, seaglass, marigold, orchid, tide.
- `DESIGNED` (103-112): GratefulDead 1960-1990, DeadAndCompany 2010, JoeRussosAlmostDead 2010, DarkStarOrchestra 2000, KingGizzard 2010 (`ALBUMS` overrides it, `BY_ALBUM` :130), Phish 1990, WidespreadPanic 1990, BillyStrings 2010.
- Others: `look_of(code)` seeded with `"look511"` (42-62), drifting by decade (188-193). Designed bands drift 9 degrees a decade, clamped to 27 (204-211).
- Flight decade gels 1965-2026 (223-241).

## Forced edits beyond core.FONTS

**Inside papermoon:** none. All relative imports work, and gallery.py:644 is already absolute.

**In the moved tools.** The brief allows only the import rename plus what a test proves wrong. These are forced:
1. Imports to `timemachine.ui.papermoon` (expected by ruling 10): panel.py:9; samples.py:7-17; strips.py:8-15; render.py:27-28; check.py:21-29; soak.py:22-24; bench.py:20, 105.
2. **sys.path** (render.py:21, strips.py:7, check.py:17, soak.py:19, bench.py:18): `dirname(HERE)` becomes `R/tools`, not the repo root. Without an editable install the repo root is not on the path. `HERE` is still needed for the sibling imports.
3. **render.py:31**: `REFERENCE` would be `R/tools/reference`. The brief puts the pictures in `test/reference/papermoon/`.
4. **render.py:82-84**: missing strips fail `--compare`.
5. **soak.py:82**: the `hands` mode cannot import. The brief does not mention this.
6. Docstrings that say `bash play.sh` or `tools/x.py` go stale (cosmetic).

**Packaging and tests**
- R/setup.py:16-31 needs `timemachine.ui.papermoon` in `package_dir` and `packages`.
- `package_data` (61-71) needs the 6 fonts and 4 licenses.
- R/test/test_ui_engine.py:59-65 is `test_packaging`, with font and license lists near :34-39.

**Existing import-bound test**
- R/test/test_ui_app.py:3598-3610 uses a non-recursive `glob("*.py")` on `ui/`, so it does not cover `ui/papermoon/`. The brief's new papermoon import test is separate.
- The same applies to `livemusic_importers` (:3612).

## Risks, surprises, open unknowns

- **Pre-commit:** R/.pre-commit-config.yaml:7-16 runs autopep8 (`--max-line-length=180`), trailing-whitespace, end-of-file and large-file checks. These could rewrite delivered files (ruling 9 forbids reformatting; the design folder is committed as delivered). No hook is installed locally: `.git/hooks` has only the `.sample`.
- **Import cost:** importing papermoon opens fonts, builds SKY, FLY and grids. Today's look must not import it (ruling 9); settings calling `looks.set_own` or checking `gel` is where that could happen.
- **Threads:** `Shelf`, `_probe` and `PROBE` have no lock. Whether any thread besides ui-renderer would call papermoon was not determined.
- **Pillow pictures under paper:** converting them with `core.to565` instead of `viz.to_panel` can differ by one level in a few pixels. Ruling 5 sends `core.from565` levels and its floor expansion, which was not compared with how `Display.shown` expands.
- **raqm:** whether papermoon text rendering depends on it is unverified.
- **Not verified:** reference equality and check results on this machine; picture and file sizes (BUILD-ORDER gives 2.2 MB and 12 MB); that `ALBUMS` equals `theme.ERAS`.
- **Not fully read:** hands.py, mybox.py, boxcheck.py, fonts.py (imports and paths only), much of samples.py, and most papermoon drawing bodies.
- **Performance (from D/COSTS.md:4-13, 65-69, not measured here):** Pi 4 with numpy 2.2.4 and Pillow 11.1.0. A whole push takes 10.6-11.6 ms (15-17 ms inside the app). Heavy 15-30 ms draws rely on the two threads. A 197 s run gave 29.8 a second. Memory rose from 57 to 190 MB, and scene preparation takes up to 1.4 s.
