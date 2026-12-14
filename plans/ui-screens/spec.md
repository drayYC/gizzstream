---
brief: plans/ui-screens/BRIEF.md
briefSha256: 2ce67c80fee12f292cdc05854aee2c3fdd04c05c0f2e71cfd88f321644eea53d
validationSha256: 966ed53f8244ea884eb27d7c18d975498b89d0a1db8c76dea063d5610cacba09
---
# Spec: ui-screens

size: standard
build-type: feature
release: timemachine/ui/
release: timemachine/controls.py
release: tools/render_screens.py
release: docs/
release: agents/IMPLEMENTATION.md
release: DEVELOP.md
release: .gitignore
release: test/
Ungated: none
test-file: test/test_ui_screens.py

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

**TLDR**
- `timemachine/ui/text.py` and `timemachine/ui/screens.py` hold every screen of the redesign as pure functions: the same inputs give the same 160x128 picture. Nothing in the app uses them yet.
- 46 reference screens and 6 animation strips are copied to `test/reference/ui/` and compared on every test run: a mean difference under 2/255, and fewer than 10 clearly different pixels. The references stay as designed (memo 1a). Without Pillow's `raqm` text layout these tests fail, never skip, with one message that says what to install.
- Text is made one line before it is measured or drawn, because `raqm` raises an error on a line break and archive titles can hold one.
- One classic file changes. In `timemachine/controls.py`, measuring text with a line break no longer crashes where a newer `raqm` is on. Fonts, sizes and drawing stay as they are, so the classic screen looks exactly as it does now. The owner approved a fix in this file (end of `MEMO.md`); the method has changed since, see B1. It is the one exception to the brief's "no other behaviour changes".
- `tools/render_screens.py` renders everything, compares it with the references, and updates them only when asked.
- Owner decisions are in `MEMO.md` and are not reopened here. Implementation details are in `AMENDMENTS.md` (D-1 onward). Points for the approval card: sections 6 and 8.

"Ruling n" is the brief's; "memo n" is the memo's. "The reference" is `plans/ui-engine/design/gizz_ui.py`. `release: docs/` is the folder because a release path cannot contain a space: only the five docs files in S14 may change. `release: timemachine/ui/` covers four files: `text.py`, `screens.py`, `records.py`, `__init__.py`.

## 1. Delta

**Added**

| Path | What |
| --- | --- |
| `timemachine/ui/text.py` | Text helpers, `clean_track`, `tape_row`, `SOURCES` |
| `timemachine/ui/screens.py` | `ShowView`, `RowView`, every screen function |
| `tools/render_screens.py` | Render, compare, update references |
| `test/ui_samples.py` | Sample data and the call behind each reference |
| `test/test_ui_screens.py` | The tests of section 4 |
| `test/reference/ui/screens/*.png` (46), `test/reference/ui/anim/*-strip.png` (6) | Byte copies from `plans/ui-engine/design/reference/` |

**Modified**

| Path | What |
| --- | --- |
| `timemachine/ui/records.py` | Adds `REC_C`, `REC_R`, `zoomed_record` |
| `timemachine/ui/__init__.py` | Docstring: the module list names the two new modules. It stays a docstring only |
| `timemachine/controls.py` | The function `_getfontsize` (lines 562 to 566 today) and the line `import re` it needs, nothing else |
| `docs/UI.md`, `docs/CODEMAP.md`, `docs/CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/Trixie Setup.md`, `DEVELOP.md` | S14 |
| `agents/IMPLEMENTATION.md` | Before the final validation run (PLAN T10): the next planned build and one change-log entry |
| `.gitignore` | One line, `/ui-renders/` |

**Removed**: nothing.

## 2. Contracts

### 2.1 `timemachine/ui/text.py`

Imports: `re`, `unicodedata`, and `BLACK`, `DISPLAY`, `LABEL` from `timemachine.ui.theme`. `d` is an `ImageDraw`. Every function passes its text through `one_line` first.

```python
SOURCES = {"sbd": "SOUNDBOARD", "aud": "AUDIENCE", "mtx": "MATRIX", "matrix": "MATRIX", "fm": "FM BROADCAST"}

def one_line(t) -> str
def fit(d, t, f, w) -> str                        # truncated with "…" to w pixels
def wrap(d, t, f, w, lines) -> list[str]          # 1 to `lines` items; [""] for empty text
def shrink(d, t, sizes, w, face=DISPLAY)          # the first font that fits, else the last
def label(d, xy, t, fill, anchor="la", backed=False) -> None
def chip(d, x, y, t, bg, fg=BLACK) -> int         # x where the next item starts
def clean_track(title, n) -> str                  # n: 1-based position in the show
def tape_row(identifier) -> tuple[str, str]       # (source, rest of the identifier)
```

- `one_line(t)`: `None` gives `""`. Each run of characters in Unicode categories `Cc`, `Zl`, `Zp` becomes one space. Then leading and trailing whitespace goes. Nothing else changes; two ordinary spaces stay two.
- The drawing rules of `fit`, `wrap`, `shrink`, `label`, `chip` and `tape_row` are the reference's.

### 2.2 `clean_track`: the steps, in order

| # | Step |
| --- | --- |
| 1 | `one_line(title)` |
| 2 | Remove every URL: `http://`, `https://` or `www.` (any case, not in the middle of a word) up to the next whitespace, bracket `()[]{}` or angle bracket `<>`. Only if one was removed: drop bracket pairs left empty, make runs of whitespace one space, trim spaces and `- _ , ; : \|` from both ends |
| 3 | Remove one or more trailing `.mp3`, `.flac`, `.ogg`, `.shn`, `.wav` (any case), then trim |
| 4 | Remove a leading file-name prefix: a name that starts with a letter, **glued** to a date, then an optional disc token (`d1`, `s2`) and a track token (`t02`), then its separators (spaces, `.`, `-`, `_`, `)`) or the end of the title. Dates: `YYYY-MM-DD`, `YY-MM-DD` (the separator may be `-`, `_` or `.`, the same one twice), `YYYYMMDD`, `YYMMDD`. The name is a letter, then letters, digits, `_`, `&`, `'` or `-`; before a date without separators, letters only. Remember whether the rest is all lower case |
| 5 | The GZ-D-015 number rule as in the reference: a leading `dNtNN`, or 1 to 3 digits that start with `0` or equal `n`, followed by a separator and more text, is dropped |
| 6 | If step 4 removed a prefix and the rest was all lower case, capitalise its first letter |
| 7 | Empty, `audio track`, `track` or `untitled` (any case) gives `Track n` |

The regular expressions must not take more than linear time in practice: a 50,000-character title returns in under a second. The table holds **29 titles** (a cell may list several); each is one test case.

| Title (`n` = 7) | Result | Title (`n` = 7) | Result |
| --- | --- | --- | --- |
| `03 Chilly Water` | `Chilly Water` | `gd77-05-08d1t02 Sugaree.flac` | `Sugaree` |
| `25 or 6 to 4` | unchanged | `gd1977-05-08s2t02 - 02 dark star.shn` | `Dark star` |
| `d1t03 Sugaree` | `Sugaree` | `ph951231d1t01 punch you in the eye.flac` | `Punch you in the eye` |
| `7 Foo` | `Foo` | `gd1977-05-08d1t02.flac` | `Track 7` |
| `8 Foo` | unchanged | `gd1977-05-08.mp3` | `gd1977-05-08` |
| empty, `None`, `Audio Track`, `Track`, `Untitled` | `Track 7` | `Live 1977-05-08` | unchanged |
| `Set Break` | unchanged | `Sugaree (http://archive.org/x.mp3)` | `Sugaree` |
| `Scarlet Begonias ->` | unchanged | `Sugaree - www.archive.org` | `Sugaree` |
| `Dark Star (encore)` | unchanged | `http://a.org/b` | `Track 7` |
| `KingGizzard2022-10-05t00 - pre show.mp3` | `Pre show` | `Awww.yeah`, `Blues in 3.5` | unchanged |
| `pre show.mp3` | `pre show` | `03.mp3` | `03` |
| `Audio Track.mp3` | `Track 7` | `Wharf Rat\r\n(reprise)` (real line break) | `Wharf Rat (reprise)` |

### 2.3 `timemachine/ui/records.py`, added

```python
REC_C = (136, 34)   # center of the record on Playing
REC_R = 50          # its radius

def zoomed_record(tex, rot, k, ring) -> Image     # RGB, 160x128
```

The reference took a show; this takes its picture and accent, as `record` does, so `records.py` needs nothing from `screens.py`. The arithmetic is the reference's.

### 2.4 The views, in `screens.py`

```python
@dataclass(frozen=True)
class ShowView:
    collection: str                  # archive.org collection
    date: tuple                      # (month, day, year)
    venue: str | None = ""           # empty shows "Venue unknown"
    track: str | None = ""           # raw title; the screens clean it
    n: int = 1                       # 1-based position of the track
    N: int = 1                       # tracks in the show
    frac: float | None = 0.0         # progress through the track, 0 to 1
    sbd: bool = False
    flac: bool = False
    room: str | None = ""            # Sonos room; empty for the box's own jack
    offline: bool = False
    tapes: int | None = 1            # tapes of this date; over 1 is shown on the Dial
    year_text: str | None = None     # a year range such as "1977–79", in place of the year

@dataclass(frozen=True)
class RowView:
    text: str
    value: str | None = ""           # second line; main_menu only
    kind: str = "item"               # "item", "back", "muted" or "searching"; "back" is drawn as "item"
    collection: str | None = None    # draws this band's mini record; list_menu only
    palette: tuple | None = None     # for that mini record
    scene: str | None = None         # for that mini record
```

### 2.5 The screen functions, in `screens.py`

`s` is a `ShowView`, `rot` is in radians, `acc` is an RGB accent. Each returns an RGB 160x128 image unless noted.

```python
def boot(rot, title=("TIME", "MACHINE"), status="Connecting to Wi-Fi", sub="This can take a minute",
         tex=None, ring=AMBER, title_color=INK)
def switching(collection, rot)
def collecting(collections, done, rot, count)
def dial(s, show_days, year_counts, hot=None, settled=True, now_playing=None, footer="auto",
         top_left=None, hint=False, flash_off=False, roll=None)
def travel(s, t, year_shown, chip_text=None, sc=None)
def travel_years(from_year, to_year, frames=20)          # list of ints
def landing(s, i, rot, last_travel)
def playing_ui(s, state="play", seek=None)               # RGBA layer
def playing(s, rot=0.0, state="play", seek=None, ui=1.0, k=0.0)
def scene_for(s, step=0, name=None)                      # a new viz.Scene on every call
def scene_frame(sc, t)
def ambient(s, t, sc=None, title=0.0)
def opening(s, i, rot, t=0.0, sc=None)
def closing(s, i, rot, last_ambient)
def hold_bar(im, text, frac)                             # a new image; `im` is left as it was
def main_menu(rows, sel, acc, title="Menu", current=None)         # current: row index
def list_menu(title, rows, sel, acc, current=None, rot=0.0)       # current: row text
def confirm(title, question, note, yes, sel, acc)        # sel 0 = Cancel, 1 = yes
def info(pairs)
def notice(title, message, hint=None, color=AMBER)
def tape_list(identifiers, sel, acc, playing_index=None)
```

- Argument meanings not given here are the reference's (its docstrings move with the code). `rows` are `RowView`s; `now_playing` is a `ShowView`; `pairs` are `(label, value)`.
- Layout constants `SPIN_BOX`, `PANEL_Y`, `SPIN`, `SLOTS`, `REEL_Y`, `REEL_H` live in `screens.py`.
- `travel_years` returns exactly `frames` values; the last is the target. Holding it afterwards is the caller's job: `years[min(i, frames - 1)]`.
- Docstrings (ruling 8): each function that draws a state names it (for example `S06 Playing`) and its reference PNGs. Each of the 46 + 6 reference names stands in the docstring of at least one function of `screens.py`. Key: `references_complete`

## 3. Requirements

**S1. Pure functions.** Every function in 2.5 depends on its arguments only: no archive, player, clock, file (other than fonts) or unseeded random. No argument is changed. `screens.py` imports only `math`, `dataclasses`, numpy, Pillow and `timemachine.ui.{records, scenes, text, theme, viz}`. The only state kept between calls is the picture cache in `records` and the font cache in `theme`.
Keys: `pure_functions`, `import_light`

**S2. Light import.** Importing `text` or `screens` draws nothing, reads no font, makes no art and loads no hardware module or other part of `timemachine`. No module outside `timemachine/ui/` imports either of them.
Keys: `import_light`, `not_wired`

**S3. Screen parity.** For each of the 46 references, `to_panel(screen)` is compared with the PNG, and both limits must hold:
- the mean absolute difference is under 2 (of 255) in each of the three channels (ruling 3);
- **fewer than 10 pixels** are clearly different, meaning by more than 24 of 255 in any channel. The mean alone misses small errors: an icon in the wrong colour moves it by 0.3 only. Measured numbers: section 5.

The sample calls are those of `render_all.py`, listed in `discovery-notes-design.md` lines 184 to 229. `records.clear_art()` runs before each test, because the cache key leaves out the palette.
Keys: `screen_parity`, `references_complete`, `parity_can_fail`

**S4. Strip parity.** Each strip is cut into its frames, and **every frame** is compared with both S3 limits, so one bad frame cannot hide in an average. Frames are dithered with `to_panel` at full size, then cropped. Frame sequences are those in the same notes, lines 231 to 256:

| Strip | Frames | Crop (x, y, w, h) | Strip | Frames | Crop |
| --- | --- | --- | --- | --- | --- |
| `A1-record-spin` | 36 | 84, 0, 76, 66 | `A12-reel-roll` | 3 | 60, 17, 31, 36 |
| `A2-travel` | 17 | full | `A13-opening` | 22 | full |
| `A3-landing` | 16 | full | `A14-closing` | 12 | full |

Keys: `strip_parity`, `references_complete`, `parity_can_fail`

**S5. `raqm` is required to compare.** `test/ui_samples.py` has one function that returns `None`, or this message when `PIL.features.check("raqm")` is false: `raqm text layout is off, so text spacing cannot match the references. On a Mac: brew install fribidi. See DEVELOP.md.` Every parity test, and every test whose expected value depends on text width, **fails** with it. None skips. The tool uses the same function.
Keys: `raqm_message`

**S6. The limits stand.** 2, 24 and 10 are constants in `test/ui_samples.py`, used by one comparison function that the tests and the tool share. None is ever loosened. If a screen fails on the Mac with `raqm` on, only that reference is regenerated, with its difference image reviewed, and REPORT says so. If more than half fail, the build stops and asks the owner (memo 1a). None is expected: with `raqm` on, the untouched design code matches all 46 on this Mac.
Keys: `parity_can_fail`

**S7. One-line text.** Every string a caller gives a screen passes through `one_line` before it is measured or drawn, including those drawn without a helper (boot title, status and sub, travel chip, confirm question, note and button, list rows, `year_text`, band names). A screen given `A<break>B` equals the screen given `A B`, for `\n`, `\r`, `\r\n`, U+0085, U+001C, U+2028 and U+2029. No reference changes.
Keys: `one_line_text`

**S8. Overflow (GZ-D-009).** As in the reference, with every remaining caller-given text fitted too, so no word is cut by the edge of the panel:

| Text | Rule |
| --- | --- |
| Venue on Playing | One line, 150 px, `…`. Empty: `Venue unknown` |
| Venue on the Dial | Two lines, the second truncated |
| Track title | Cleaned, two lines, the second truncated |
| Sonos room | Inter Bold 11, else 10, then `…` |
| List rows | Sizes 24, 21, 18, then `…`. A searching row is drawn at 21: its text is fitted to the row's width less the width of `...`, then `1 + int(rot) % 3` dots follow, as in the reference |
| Top-row titles with something at the right (menu counter, the Dial's `n TAPES`, collecting) | 150 px less the width of the right-hand text less 6 px, then `…`. So `WIDESPREAD PANIC` with `9 TAPES` is `WIDESPREAD P…`, where the design draws the two over each other |
| Confirm title | 109 px, then `…`: it ends left of the black box at x 120 |
| Other top-row titles, hold text, info labels | 150 px, then `…` |
| Chips on Playing while offline | If the `OFFLINE` chip would end past x 155, `FLAC` is left out, then `SBD`. The design cuts `OFFLINE` off at the panel's edge when both are there (it would end at x 174) |
| Boot title lines | 152 px, then `…` |
| Boot status and sub, confirm note | 155 px, then `…` (one reference line is 152 wide) |
| Travel chip | 140 px, then `…` |
| Confirm question, confirm button | Question: the last size, then `…` at 150 px. Button: 130 px, then `…` |
| `year_text` that does not fit at 32 | Truncated so the line fits 154 px |
| Collecting count | The first of sizes 54, 46, 38, 30 that fits 150 px: `1,234,567` at 54, `12,345,678` at 46 |

Literals: the venue `("Barton Hall Cornell University " * 7)[:200]` gives `Barton Hall Cornell Univ…` on Playing, and `Barton Hall Cornell` / `University Barton Hall…` on the Dial. On the `KG` sample, the room `Living Room And Kitchen Upstai` (30 characters) gives `Living Roo…` at size 10, and `Main Kitchen` is whole at size 10.
Keys: `overflow_venue`, `overflow_room`, `text_stays_in_picture`

**S9. Edge inputs never raise.**

| Input | Result |
| --- | --- |
| `frac` `None` or outside 0 to 1 (also in `hold_bar`) | Treated as 0, or limited to 0 to 1 |
| `seek` with a length of 0, a position outside the track, or float seconds | Bar empty or limited; times rounded down to whole seconds |
| `tapes` `None`; `venue`, `track`, `room`, `value`, `message`, `hint` `None` | As 1; as empty |
| Empty `year_counts`, or all zero | Year bars drawn at their lowest. An unknown band with no counts shows the one year of `s.date` |
| `footer="now"` with no `now_playing` | The years footer |
| Band name of one word or none in `switching` | One title line; the other empty |
| `collecting` with no bands, or `count` `None` | No mini records and `0/0`; no large number |
| Empty `rows` | The frame and title, counter `0/0`, no rows |
| `info` with more than four pairs | The first four; a fifth would fall off the panel |
| `opening`, `landing`, `closing` with `i` past the last frame | The last frame's picture |

Keys: `edge_inputs`

**S10. The seek chip.** Forward `+30s`, backward `–15s` with an en dash (U+2013), which the font has (memo 2a).
Keys: `seek_chip`

**S11. Playing states and Dial texts.** Stopped and ended dim the record and draw no progress bar; they keep the counter and chips. The Dial's year footer takes its range from `theme.year_range`, else from `year_counts`. `tape_row` gives `SOUNDBOARD`, `AUDIENCE`, `MATRIX` (for `mtx` and `matrix`) and `FM BROADCAST` from a token in any case, else `RECORDING`; the rest is the identifier without its first token and its source tokens, or the whole identifier if nothing is left. `tape_list` adds the row `Back` / `Keep the current tape`. `clean_track` follows 2.2 and `travel_years` follows 2.5.
Keys: `stopped_has_no_progress`, `year_footer_range`, `tape_row`, `tape_list_back`, `clean_track`, `travel_years`

**S12. Scenes without a hidden cache.** The reference kept every scene for ever. `scene_for` here makes a new one per call. Eight of nine scenes give the same frame for the same time either way. `trails` builds on its earlier frames, so a new scene at every frame would look wrong. Build 4 must therefore make a scene once when a screen starts, keep it while that screen is shown, and pass it as `sc` to `travel`, `opening` and `ambient`. The docstring of `scene_for` and `docs/UI.md` both say so.
Keys: `scene_is_given`

**S13. The render tool.** `tools/render_screens.py [--out DIR] [--update-references [NAME ...]]`, run from anywhere.
- It writes `DIR/screens/<name>.png`, `DIR/anim/<name>-strip.png` (panel-converted, as the references) and `DIR/contact-sheet.png` (all screens at 3x, nearest neighbour, with names). `DIR` defaults to `./ui-renders/`. No GIF or MP4. It deletes nothing.
- It prints one line per screen and strip with the largest channel mean and the count of clearly different pixels (for strips, the worst frame of each) and marks those that fail the comparison. For each that differs at all it writes `DIR/diff/<name>.png`: reference, new, and the difference made 8 times brighter, side by side.
- With `--update-references` and no names, it rewrites only the references that **fail** the comparison (a missing file or a wrong size fails). With names, it rewrites those of the named ones that differ at all. An identical one is never rewritten. An unknown name stops it before anything is written.
- Its entry point is `main(argv=None, references=None)`, which returns the exit code. `references` is the folder that holds `screens/` and `anim/`; it is read and, with the flag, written. The default is the repo's `test/reference/ui`. It is for the tests and is not a command-line option. Tests that use the flag always pass a temporary copy.
- It refuses (exit 2, one line, nothing written) an `--out` that resolves, through links and `..`, to the repo's real `test/` or below (found from the tool's own path, whatever `references` is), with or without the flag; and `--update-references` when `raqm` is off. Without the flag and without `raqm` it prints the S5 message and goes on.
- It exits 0 also when differences are found: it is a viewer, the tests are the judge. `timemachine` and `test.ui_samples` are imported inside `main()`, with the repo root first on the path.

Keys: `tool_renders`, `tool_refuses_test_folder`, `tool_updates_references`

**S14. Docs.** Plain words, no plan or memo numbers, no branch name but `main` and `stable`.

| File | Change |
| --- | --- |
| `docs/UI.md` | Lines 8 to 14 (what exists, what the box uses), 21, 31 to 32 (`exists`) and 42 (number of modules). New section "Screens": a table of states, functions and reference names; the two views; the scene rule of S12; the title cleaning; how to render, review the difference and update references; the need for `raqm` and the check command. The parity section says references are PNGs for screens, a stored file for the engine. Must keep **exactly one** python code block, the heading `## Input model` and the table row of `input.py`: tests read them, so code samples in the new section use no `python` fence |
| `docs/CODEMAP.md` | Counts from `git ls-files` after the change, and entries for the new files, `test/reference/ui/` and the tool. `plans/classic-fixes/` is not part of this build |
| `docs/CONTEXT.md` | Line 54: the new screen has its art engine, input model and screens; the renderer, app and menus are next. Planned builds lose `ui-screens` |
| `docs/ARCHITECTURE.md` | "New UI engine": one line that screens are pure functions of view dataclasses, checked against reference PNGs. "Screen": one line that `_getfontsize` measures a line break as a space when Pillow refuses to measure it, as newer `raqm` versions do |
| `docs/Trixie Setup.md` | A note under step 2: the new screens need `raqm`; how to check it; on the box set up with these steps it is on and nothing more is needed. Only for a box where the check says `False`, and **not** marked as tested: update this program first, then `sudo apt install libfribidi0`. An older version's classic screen can crash at startup once `raqm` is on, and classic text is then spaced slightly differently |
| `DEVELOP.md` | Mac tests: `brew install fribidi`, the check command, and what the tests say without it |

Checked in code review, plus the existing tests that read `docs/UI.md`.

**S15. Classic text with a line break no longer crashes, and nothing else about it changes.** In `timemachine/controls.py` only `_getfontsize` changes (plus `import re`). The seven font loads, `show_text` and all drawing stay as they are.
- When `fnt.getbbox(message)` returns, the result is exactly today's, also for text with a line break that an older `raqm` accepts.
- When it raises `RuntimeError`, the text is measured once more with each run of `\n` replaced by one space. If that raises too, the error goes to the caller, as today.
- Drawing needs no fix: Pillow splits text at `\n` itself and draws line by line. With `raqm` on, `show_text("Time\n  Machine\n   Loading...")` draws three lines, and `test_updater.py::test_status_text_fits[Update failed]` passes again without being edited.
- "Line break" here is `\n` only. `\r` (also in `\r\n`), U+001C to U+001E, U+0085 and U+2029 still raise where `raqm` refuses them, as today: `draw.text` raises on them too, so measuring differently would not help, and changing the drawn text is more than this fix. The new screens handle them all (S7).
- Where `raqm` refuses line breaks (the Mac, not the box), the size measured for text of several lines can differ from the box's, so the classic selection lists, which place their parts by it, may be spaced differently there. Before this fix they crashed there, so nothing gets worse.

Keys: `classic_multiline_text`, `classic_text_unchanged`

## 4. Required tests

All in `test/test_ui_screens.py`. A test is named `test_<key>` or `test_<key>__<detail>`; parametrize ids may follow. There are 26 keys; every key needs at least one passing test and no failing or skipped one. Expected values are literals from this spec or reference files, never read from the code under test.

**Three keys must be parametrized exactly like this.** V1 counts their passing cases in the XML, and a loop inside one test counts as one:

| Test function | Cases | Parametrize id |
| --- | --- | --- |
| `test_screen_parity[<id>]` | 46 | the reference name, such as `S01-boot-wifi` |
| `test_strip_parity[<id>]` | 6 | the strip name, such as `A1-record-spin` |
| `test_clean_track[<id>]` | 29 | any; one case per title of 2.2. The time bound is `test_clean_track__time_bound` |

| Key | Proves | A deliberate break it must catch |
| --- | --- | --- |
| `screen_parity` | S3; one test per screen, its id is the reference name | A colour, position or font size changed in one screen |
| `strip_parity` | S4; one test per strip, every frame | One wrong frame, such as `landing` off by one |
| `references_complete` | The 46 + 6 names (literals), the PNG files, the sample entries and the docstrings (2.5) agree; sizes and frame counts match S4 | A sample and its PNG both removed |
| `parity_can_fail` | The comparison fails for `S06a-playing` with the play icon in `MUTE`, with the counter `12/22` moved 4 px right, and with the venue at size 11 in place of 12; for the same three in the last frame of `A3-landing` (the test makes these by wrapping the draw calls or fonts that `screens.py` uses); for one channel off by 3, one bad frame in a good strip, and a wrong size. 9 clearly different pixels pass and 10 fail; a difference of 24 does not count and 25 does. The limits equal 2, 24 and 10 | A comparison that always passes, uses the mean only, or averages over the whole strip |
| `raqm_message` | With `features.check` made false, the guard **fails** (not skips) with the install command | The guard skips or passes |
| `pure_functions` | Two calls of each screen are equal; `hold_bar` leaves its input alone; `playing` is the same after other shows were drawn | `hold_bar` paints on its input |
| `import_light` | S2 in a child process, as `test_ui_engine.py::test_import_order` does, for `text` and `screens`; only the S1 modules are imported (read from the source) | A font loaded at module level; `import time` |
| `not_wired` | No file under `timemachine/` outside `ui/` imports `screens` or `text` from it | An import in `livemusic.py` |
| `clean_track` | Every row of the 2.2 table, a number equal to the position, and the time bound | Any one step left out or moved |
| `tape_row` | Each source token, upper case, `RECORDING`, nothing left over | `matrix` removed from `SOURCES` |
| `tape_list_back` | The last row is `Back`, and the counter includes it. The playing tape's row has its dot and accent text when it is in view and not selected (no reference shows this) | The row not added; the dot removed |
| `one_line_text` | S7: every function that takes text, with each break character; also two ordinary spaces are kept | One direct draw that skips `one_line` |
| `overflow_venue` | S8 literals on both screens; empty venue | Wrapping to 3 lines; no `…` |
| `overflow_room` | S8 literals with their font sizes | The size 10 step removed |
| `text_stays_in_picture` | With 200-character input in every text field of every screen: the size is 160x128 and every drawn text's box lies between x 0 and 160 (reels: inside their own tile). The test wraps `ImageDraw.ImageDraw.text` and takes `textbbox` of each non-empty text with the same position, font and anchor, and the size of the picture drawn on. On 160x128 pictures no two boxes that start above y 15 overlap, and confirm's title ends at or before x 120. Also the S8 literals for `WIDESPREAD PANIC`, the count sizes, and `OFFLINE` with `SBD` and `FLAC` | `fit` removed from the boot status; a menu title fitted to 150 px |
| `edge_inputs` | Every row of S9, with the stated result and not only "no error" | A division by a zero length |
| `seek_chip` | The text drawn for +30 and for -15, and that the dash has ink in the label font | U+2212 put back |
| `stopped_has_no_progress` | No accent or track pixels in rows 125 to 127 when stopped or ended, some when playing; the counter is there | Progress drawn in every state |
| `year_footer_range` | A known band, an unknown band with counts and one without | The table read directly, so unknown bands fail |
| `travel_years` | 2026 to 1977 gives exactly 2019, 2013, 2007, 2002, 1998, 1994, 1990, 1988, 1985, 1983, 1981, 1980, 1979, 1978, 1978, 1977, 1977, 1977, 1977, 1977; the same year twice stays; counting up ends on the target | Straight-line steps |
| `scene_is_given` | `scene_for` gives a new scene each time; `travel`, `opening` and `ambient` use the `sc` they are given | A hidden cache; `sc` ignored |
| `tool_renders` | One full run into a temporary folder, started from another folder: 46 + 6 files, the 3x sheet, no other file type; `test/` is unchanged | Output written beside the references |
| `tool_refuses_test_folder` | `test`, a folder below it, a `..` path and a link into it: exit 2, nothing written; also with the flag | The check made on the unresolved path |
| `tool_updates_references` | On a temporary copy of the references: without names only one that fails is rewritten, and one that differs by a single pixel is not; with its name that one is, and no other; an unknown name and `raqm` off write nothing; the difference image exists | Every file rewritten |
| `classic_multiline_text` | With `raqm` on (S5 guard), the three-line startup text through `show_text` on the fake screen has ink in three separate bands of rows, and its pixels equal the test's own drawing (below). `A\n\nB` measures as `A B` | The fix removed |
| `classic_text_unchanged` | With `raqm` on (S5 guard), for each of the seven fonts: size, layout engine and font name equal those of the test's own font; for several texts without a line break, `_getfontsize` gives the width and height + 2 of that font's `getbbox`, and `show_text` gives the same pixels. Also, with a stand-in font whose `getbbox` accepts `\n`, the text is measured once, unaltered | `Layout.BASIC` on one font; one size changed by 1; line breaks always replaced |

The test's own font for the two `classic_` keys is loaded in the test with `ImageFont.truetype(file, size)` and no other argument, from literals, and drawn with a plain `ImageDraw`: `boldfont` `DejaVuSansMono-Bold.ttf` 33, `boldsmall` the same file 22, `font` `ariallgt.ttf` 30, `smallfont` the same file 20, `oldfont`, `largefont` and `hugefont` `FreeMono.ttf` 20, 30 and 40. The layout engine must be compared by itself, because `FreeMono` gave the same pixels in both layouts.

## 5. Evidence

**Run on this Mac**, `raqm` on, Pillow 13 and the untouched design code unless noted:
- All 46 screens match exactly, in about 1.5 s. The largest strip frame difference is 0.06 of 255 (`A14-closing`). These ran with no scene cache at all, so removing it changes no reference.
- Pixels that differ by more than 24, unmodified: 0 on all 46 screens and in all 106 strip frames. The largest single difference is 9, one step of the panel's colours.
- The same count after one change to the design code, on the least affected screen that shows it: play icon in `MUTE` 46 (mean 0.26), playing row's dot in the wrong colour 37, menu counter moved 4 px 114, Playing counter moved 4 px 155 (mean 1.13), a 12 px font one size off 399 or more. In the last frame of `A3-landing`: icon 46, counter 209, venue font 764. The mean limit misses the icon, dot and counter changes. A strip shifted by one frame: 180 or more in every compared pair, where the mean misses 8 of the 21 in `A13-opening`. Still not caught: changes under 10 pixels, such as a progress bar 1 px short (3).
- With the title limits and the `OFFLINE` rule of S8 patched into the design code, all 46 screens still match exactly.
- The default layout raises on `\n`, `\r`, U+0085, U+001C to U+001E and U+2029. No other character from U+0000 to U+2FFF or U+FE00 to U+FFFF does.
- Every row of 2.2 and the literals of S8 and `travel_years` come from a prototype.
- Without S15: 1 failed, 1217 passed (the orchestrator's run). With S15 in a scratch copy of `main`: the whole suite passes, 1218 tests and 11 trial tests for S15. Each deliberate break listed for the two `classic_` keys made a trial test fail.
- `draw.text` accepts `\n` and raises on every other character that `getbbox` raises on.
- The basic layout would have changed the classic screen: 12 of 13 sample texts differ, by up to 8 px in width (the orchestrator's comparison).

**Run on the box by the owner** (2026-12-14): `features.check('raqm')` is `True`, and the box starts normally on `main` (b61ccae).

**Inferred, not run**: the box's older `raqm` accepts line breaks, because its first startup text has two and it starts. S15 holds either way.

## 6. Decisions beyond the brief

- **B1. For information, no answer needed: the classic fix uses another method than the one first approved.** This build does **not** do what the owner approved word for word. The owner approved "basic text layout for the seven classic fonts", on the understanding that the classic screen keeps its look. The owner's check then showed that `raqm` is on in the box, so that method would have changed the letter spacing there. S15 instead changes only how text with a line break is measured, and only where measuring fails. The classic screen on the box keeps exactly the pixels it has now, and nothing has to be installed there. The fix matters for the Mac tests, and for the box if a later Pillow brings a newer `raqm`.
- **B2. How titles are cleaned where ruling 7 leaves room.** The first letter is capitalised only when a file-name prefix was removed, so `pre show.mp3` gives `pre show`. A name and date with no track token stays, so `gd1977-05-08.mp3` gives `gd1977-05-08`. **Recommendation and default:** as written; both leave a title alone when unsure.
- **B3. Texts with no overflow rule in the design are truncated with `…`** (S8, from "Top-row titles" down). The design code lets them run off the panel or over each other. Two cases use real data: on the Dial, `WIDESPREAD PANIC` becomes `WIDESPREAD P…` on a date with several tapes; on Playing, `FLAC` (then `SBD`) is left out while offline if `OFFLINE` would not fit. No reference changes. **Recommendation and default:** as written.
- **B4. Two behaviours the brief did not ask for.** Line breaks and control characters in any text are drawn as one space (S7), because drawing them raises an error. Missing or odd input, such as no progress, a track length of 0 or an empty list, gives a fixed plain result and no error (S9), because the app will have half-known data while a show loads. **Recommendation and default:** keep both.

Nothing shows B2, B3 or B4 on the box before build 5.

## 7. Out of scope

Each of these must be absent from the diff:
- A rendering loop, frame timing, caches of frames or scenes, pushing to the panel (build 4).
- Choosing which screen to show, the `UI` option, menus, `ui.json` (builds 5 and 6).
- Any change to `timemachine/livemusic.py`, or any line of `controls.py` outside `_getfontsize` other than `import re`. The font loads stay as they are.
- Any change to `theme.py`, `viz.py`, `scenes.py`, `input.py`, `setup.py`, or to an existing test or fixture.
- Any change under `plans/ui-engine/` or `plans/classic-fixes/`.
- Scrolling text, GIF or MP4 output, per-band overrides as arguments to screens.

## 8. Risks (for the approval card)

| Risk | What limits it |
| --- | --- |
| The test suite now needs `fribidi` on every computer that runs it | One message with the command; `DEVELOP.md` |
| Classic text with a `\r` or another rare separator still crashes where a newer `raqm` is on, as today | S15 says so; the app's own classic texts use `\n` only, and the box's `raqm` is the older one |
| A later Pillow or FreeType changes pixels | The tool shows each difference; references change only by command and review |
| 2.2 MB of PNGs are added to the repo | Each is under the 500 KB commit limit (the largest is 489 KB) |
| On the Pi, making a new scene per frame would be slow | S12: build 4 passes `sc` |

## 9. Security

No network, no secrets, no shell. Archive text is only measured, matched and drawn. The regular expressions are bounded (2.2). The tool writes only under `--out`, and under `test/reference/ui/` when asked.

## 10. Validation

`validation/` holds `plan.json`, `v1-ui-screens-tests-pass.py`, `no_network.py`, `v1-planted-pass.xml`. V1 only; pytest's limit is 210 s and `timeout_s` 225, above Close's default 180 s (D-45). V2 is left out (D-27).
Close limit: expected to exceed; Close cites the validator's run (R5).

- V1 is agent-run: the whole suite, read from JUnit XML, as `plans/updater/validation/` does. It passes only if every key of section 4 has a passing test, at least 46 `test_screen_parity[...]`, 6 `test_strip_parity[...]` and 29 `test_clean_track[...]` cases passed, and nothing failed or was skipped. At the base it fails with `V1: no test from test/test_ui_screens.py passed`. Its planted pass is `synthetic`: there is no test file at the base. There are no owner-run checks.

</CRITICAL>
