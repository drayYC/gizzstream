# paper-lists discovery: the drawing package `timemachine/ui/papermoon/`

All paths are under `/Users/drayensor/dev/gizzstream/`. Short names below (lists.py etc.) mean `timemachine/ui/papermoon/<name>`. Nothing was run, so figures marked "computed" come from reading the code.

## Brief claims checked

| Claim | Verdict | Evidence |
|---|---|---|
| R3: one list (`lists.rows`) serves menu, settings, This day, bands of a date, tapes, artists, speakers, favorites, questions | holds | lists.py:81. Questions use `head=` with `top_room=46` (tools/papermoon/samples.py:473-483) |
| R3: moved by `motion.roll`; a new chosen row goes on from the current highlight | holds | motion.py:149. The caller keeps `at` |
| R3: rows that change while the list is open keep your row | not found in the package | `rows` has no row keys or state. The caller must re-base `at` |
| R4 (OV-31): rows wear their own show's look, made one at a time (`lists.Looks`) | holds for `rows`; differs for favorites | lists.py:65-78. `favorites.items` reads `st.v` and `st.p` of every row (favorites.py:166-174), and `favorites()` passes a plain list (:181) |
| R4: bands without a date use `adapter.face` with the years of `theme` | holds | adapter.py:66; `theme.year_range` at ui/theme.py:257 returns `(first, last or None)` or `None`, and `face` accepts both |
| R5: texts of the section 9 table | holds (table exists) | plans/paper-engine/design/SPEC-OVERHAUL.md:498-547 |
| R5: `adapter.sentence` is for a row's name | holds | adapter.py:76; `adapter.items` applies it to names only (:89) |
| R6: messages move; a new status does not restart the bus | holds | Bus x depends only on `t` (messages.py:71), so keep the same start time |
| R6: when the moon lies still, nothing more is drawn | differs in part | No duration or "still" test exists. Only `fallen` and `set` come to rest. `up` turns forever (messages.py:67), as does `work` |
| R7: the moon sets in 2.0 s, then the light goes | holds for the 2.0 s | messages.py:34. The lamp is off from 1.9 s (:24). The light fade is the caller's job |
| R8: matrix as is on a plain white card, 3 px a square, 2 above 33, margin 4 | holds for the box's code; **differs at 33 squares and at about 57 or more** | messages.py:190-201. Details in section 2 |
| R8: never dimmed, moved, or under a hold strip | caller's job | `qr()` is one still picture |
| R9: one moon per band, lit when its shows are in | holds | messages.py:138-172 |
| R9: at most one every 0.15 s, never ahead of the loader (D-644) | not in the package | Today's rule is `COLLECT_STEP` (ui/anim.py:67) and docs/ARCHITECTURE.md:214. The caller passes `done` |
| Package path `tools/hands.py` (brief line 75) | holds relative to the design folder | It is `plans/paper-engine/design/tools/hands.py`; `tools/papermoon/` has no `hands.py` |

## 1. lists.py

All pictures are new float32 arrays of shape (128,160,3), 0 to 255, not clipped.

```python
rows(st, items, sel, looks=None, head=None, top_room=0.0, full=None)   # lists.py:81
```

**Arguments**
- `items` is a sequence of `(name, value, flags)`.
  - `name` is a str.
  - `value` is a str (`""` or `None` for none) or a tuple `(stars 0..5, text)`.
  - `flags` is `""`, `"on"` (amber bulb after the name) or `"dim"` (drawn at 80%). Skipping dim rows with the knob is the caller's job.
  - There are no "muted", "marks" or per-row look fields.
- `sel` is a float row index. An integer is a resting list; a fraction is mid-roll.
- `st` supplies `.R` (256x3 ramp) and `.ros`. Nothing else of it is read.
- `looks` is a sequence of objects with `.R` and `.ros`, one per row, or `Looks`. With it, the gel blends between the two rows around `sel` and the small moon flips (`sx`, :127).
- `head` is `(title, small)`. Always pass `top_room=46` with it. With `top_room=0` the head is not masked off from the rows (:185).
- `full` is one entry per row: `None` (whole moon) or 0..1 (waxing moon for a copy). It needs at least `n` entries.
- There is no foot line.

**Scroll and layout**
- Scroll comes only from `sel` and the rows; there is no offset state (:100-111).
- A list whose height is at most `124 - top_room` stands still, centred.
- A longer one puts the chosen row's centre at y 23, 40, 56, then 72, and 88, 105 at the end (for `n > 5`).
- Row height is 16. The chosen row is 39, or 48 with a two-line name and a value. About 6 or 7 rows show.

**Text sizes**

| Text | Code | Sizes and limit |
|---|---|---|
| Chosen name, one line | `_name`, :22 | 17 to 12; 118 px, or 109 when `"on"` |
| Chosen name, two lines | | with a value 11.5 to 10; without 14 to 10 |
| Chosen name, three lines | | only without a value, 9.4 to 8.6 |
| Fallback | | 9.5 with "…" |
| Other rows | `_small`, :39 | 9.5 to 7.25, then "…" |
| Value line | `fit_value`, :49 | 8.5 to 7; drops trailing comma parts, then keeps the town, then "…"; room `126 - x` (x is 8, or about 54 after stars) |
| Head title | :187 | 20, 18, 16, 15 on one line, 146 px, then "…" |
| Head line | :190 | 8.5 to 7 |

**`Looks(make)`** (:65) takes a list whose entries are zero-argument callables or ready Nights. It copies the list, then replaces entries in place on first access. It has no lock. The cache lives in the instance, so **keep the `Looks` across posts and frames**; a new one per post rebuilds every look. When rows change, carry the already built Nights over.

`star_row(img, x, y, n, c, a)` (:195) is the only other public function. It changes `img`.

**Edge cases**
- An empty `items` raises `IndexError`.
- `sel > n-1` raises `IndexError`. This happens if the list shrinks while `at` is high, so clamp `at` and `sel`.
- A negative `sel` draws wrong without raising.
- A `looks` list shorter than the rows is indexed `min(i, n-1)` for the gel, so it must have at least `n` entries.

**Cost per call.** Nothing is cached per frame. Every visible row is laid out again, and the chosen one gets a blur. Figures from design/COSTS.md:36-38, on a Pi 4: menu 18.6 ms (slowest 28.8), artists 21.1 (29.9), favorites about 26 (a guess). The budget at 30 fps is 33 ms.

**Cost of looks.** About 8 ms per Night; about 200 ms and 14 MB for all 26 (COSTS.md:80, guesses). A mid-roll frame may need two new ones. Look depends only on collection and date, not venue (night.py:118-121).

## 2. messages.py

There is no confirm or page function here. Questions are `lists.rows` with `head`. Paging is `motion.page` (song names).

```python
message(st, title, small="", keys=(), moon="fallen", t=9.0, amber=False)   # :21
volume(st, v, foot="Turn a knob. SELECT when done.")                       # :124
collecting(st, count, band, looks, done, t=0.0)                            # :138
info(st, pairs)                                                            # :175
qr(st, grid, foot)                                                         # :187
caption(img, st, k=1.0)      # :206, song name over art; changes img
bulbs(img, st, n, lit, y=100.0)   # :111, helper; changes img
```

`t` is seconds since the message began. All except `caption` and `bulbs` return new arrays. `st` for box-level screens is a Night of `adapter.face("", "TimeMachine")`, as ui/paper.py:1034 does (samples.py:188 `home()` uses date 12/25/2026).

**`message`**
- `moon` is `"fallen"`, `"up"`, `"work"` or `"set"`. Anything else raises `KeyError`. `t=None` raises `TypeError` for every moon.
- `keys` is a sequence of `(key_or_None, rest)`, drawn as foot lines with the key in amber. `rest` must be a str. The tuple is a cache key, so it must be hashable.
- With both `small` and `keys`, `small` sits under the title (92 px, one line).
- With only `small`, it wraps to at most two foot lines.
- The foot is cut silently to 3 lines.
- The table's "title / small / foot" rows are usually passed with `small=""` and `(None, line)` keys (samples.py:298, 453). "Show didn't load" passes the date as `small` and SELECT/STOP as keys (:500).
- Sizes: title 19 to 15 in two lines or 15 to 11 in three, 85 px (:76-85); foot 8.5 to 6.6, 148 px; then "…".

**When motion ends** (no constant is exported; the caller needs its own)

| Moon | Still from | Note |
|---|---|---|
| `set` | 2.0 s | Stop drawing exactly at 2.0. Later `t` keeps turning the record, and by my geometry a sliver and its string may still show above the hill |
| `fallen` | 6.25 s exactly | The cord is fixed from `q = 6` (:52, :63). It looks still from about 3 s. The default `t=9.0` is the rest picture |
| `up` | never | One turn in 16 s |
| `work` | never | Bus period 192/26, about 7.4 s; moon turns 1.4x |

`favorites.LENGTH = 2.0` (favorites.py:87) is the only exported duration.

**`volume`** is a single still picture. `v` is an int 0..100; it is not range-checked, `str(v)` is printed, and 0 shows "Muted. Turn a knob." COSTS.md:39 guesses about 28 ms per picture.

**`collecting`**
- `count` is an int (printed with `,`).
- `band` is the name being read (92 px, 8.5 to 6.2, then "…").
- `looks` is one Night per band. All of them are built on the first call, even if passed as `Looks`.
- `done` is the number of bands finished; the moon at index `done` glows and turns with `t`. At `done >= n` nothing moves.
- The still layer is cached on `st` under `("collect", done, n)` only (:160). If the bands or their order change with the same `n` and `done`, the picture is stale.

**`info`** takes `[(name, value)]` with str values. It fits four pairs, 31 px apart. Values are 9 to 7, 112 px wide for the first and 146 for the rest, then "…".

**`qr`**
- `grid` is square rows of 0/1 with 1 dark. The app's `tuple(bytes)` from wifi/qr.py:19 works with `np.asarray(grid, np.uint8)` if rows are turned into lists first. I did not verify that `np.asarray` accepts a tuple of `bytes` as a 2-D uint8 array. Safest is `[list(r) for r in matrix]`, as screens.py:954 does.
- The box's SSID is `TimeMachine-XXXX` (wifi/nm.py:59), a 34-byte join text. By QR capacity tables (from memory, not checked against segno) that is 29 squares: card 111 px, x 6..117, y 2..113, full 4-square margin.
- Computed for 33 squares: `y0 = -4`, so the top is clipped and the foot band overwrites the bottom. About 8 px (2.7 squares) of white remain above and below.
- At about 59 or more, a negative index breaks the slice.
- Test with the real 29-square matrix. tools/papermoon/data/qr.json is also 29.
- The foot is not fitted (TEXT 8).

**Layer caches in `message`.** `"m1"`, `"m2"`, `("m3", title, small, keys, amber)` and `"cord"` go on the Night's shelf of 32 (:27-31). The first call for new words draws the front layer twice.

## 3. favorites.py and adapter.py

```python
favorites.items(kept, here=None, playing_=None) -> (items, looks, full)    # favorites.py:151
favorites.favorites(st, sel, kept, here=None, playing_=None)               # :179
```

- `kept` is `[(night, state)]`, newest first. `state` is `None` (whole), a float 0..1 (0 shows "Waiting to save", else "Saving N%") or a str ("Card is full", "Streams only").
- **Pass floats.** An int fails `isinstance(state, float)` (:174) and the moon stays dark. Any str also gives a dark moon.
- `here` is `(night, is_kept)`.
- `playing_` is matched by identity (`st is playing_`).
- Row order equals today's (`menus.favorites_items`, ui/menus.py:115-130): random (2 or more), this show, favorites, Back.
- The random row reads "One of your N"; today it reads "Surprise me". The value separator is two spaces; today it is " · ".
- Today's rows are `Item(key, RowView, show)`. The source is `FavRow(band, iso, venue, state, pct 0..99)` (timemachine/favorites.py:291-298), with state `saved`, `waiting`, `saving`, `full` or `streams`.
- **Trap:** `items` needs `.v.date`, `.v.band` and `.p` for every row, so real Nights for 40 favorites would stall (about 0.3 s, estimated). One way round it from outside: pass small stand-ins with `.v` and `.p = places.read(venue)` to `items`, then give `rows` a `Looks` of lambdas in the returned order. If `looks` is empty (no `here`, no kept), use `st`.

**`adapter.items(rows, current=None, dots=0)`** (adapter.py:83)
- Takes objects with `.text`, `.value`, `.kind`, `.stars`, `.reviews` (today's `RowView`, ui/screens.py:74).
- `"muted"` and `"searching"` become `"dim"`. `current` is compared with the raw `r.text` and gives `"on"`; dim wins.
- `dots` (0..3) is appended to the searching row only.
- Stars with reviews give `(stars, "12 reviews …")`; without, `"Not rated …"`.

**`adapter.sentence`** (:76) lowercases any all-capital text except the first letter, then restores FM, IP, MAC, Wi-Fi and ID. **Trap:** a Sonos room named "TV" or "DEN" becomes "Tv" or "Den", and so would an all-capital artist name. To keep such names as written, build those tuples without `adapter.items`, or pass it only the app's own all-capital rows.

**Other adapter functions**
- `face(name, code, years=None)` (:66) returns a View dated 21 June mid-range. `(None, None)` would raise; `None` gives 2000.
- `view(s, name, clean, kind)` (:12) needs `.collection` and `.date`; other fields default, and `View`'s default date is (1,1,1970) (night.py:27).
- `stage(v, now)` (:58) **mutates `now.v`** when it reuses the stage.
- An unknown band never fails: `looks.look` derives a gel and record from the code (looks.py:42, :212).

## 4. motion.py

```python
roll(at, to, dt) -> float     # motion.py:149
```

- It returns `float(to)` when `abs(to-at) < 0.02`, else `at + (to-at)*(1-exp(-17*max(dt, 1/30)))`.
- The only state is `at`; `dt` is seconds since the last picture. There is no velocity, so a new `to` just continues from `at`.
- Start a newly opened list with `at = float(sel)`.
- One row takes about 0.23 s; 40 rows about 0.45 s (computed).
- `dt=0` still advances one thirtieth of a second.
- The still test is `at == float(sel)`; `rows` is then constant for the same data.
- The hands model calls `self.at = motion.roll(self.at, self.sel, dt)` and then `rows(..., self.at, ...)` (design/tools/hands.py:782-787).

Others: `page(s)` :134, `notice(s)` :139, `lamp(was, want, s)` :144. `Dialer`, `sign`, `opening`, `closing` and `named` are already used by ui/paper.py.

## 5. Text fitting, glyphs, threads

**letters.py**
- `plain(t)` (:62) drops or swaps glyphs the fonts lack. It never raises and leaves no boxes. **A name in a non-Latin script or emoji becomes `""`** (a blank row).
- `fit_to(t, face, cap, w, track)` (:178) cuts **character by character** and adds "…".
- `flow_lines(t, face, cap, w, n) -> (lines, whole)` (:186) and `best_fit(t, face, caps, w, n)` (:208) use it.
- So an unbroken long word (a long one-word room or Wi-Fi name) is cut mid-word. This conflicts with the brief's "never cut in the middle of a word", and the drawing code cannot be changed. Check the longest-name tests against it. I did not verify the Sonos name limit.
- `words.py` is for songs, the sign and the Dial; lists use only its `_lines` (words.py:33, breaks at spaces).

**Caches**

| Cache | Size | Where |
|---|---|---|
| fonts | Shelf 72 | letters.py:15 |
| masks per face | Shelf 240 | letters.py:86 |
| widths per face | dict, cleared past 4000 | letters.py:95 |
| `plain` | lru 4096 | letters.py:61 |
| `_small` | lru 512 | lists.py:38 |
| `fit_song`, `fit_sign` | lru 512 | words.py:58, :99 |
| `_heart` / `pressed` | lru 64 / 72 | standing.py:25, :74 |
| `_undesigned` | lru 96 | looks.py:188 |
| `gel_for` | lru 8; each Gel has Shelf 48 and a lazy `dark` | night.py:83-105 |
| Night shelf | Shelf 32 | night.py:129 |

**State shared between threads**
- `letters.PROBE` is a global list for checks. Cached layers do not record into it again, so fit tests need a fresh Night.
- `letters._probe` is one `ImageDraw` used for every width measure.
- `record.KNOWN` (:122) and `sky.SKY.wob` / `fold` are filled lazily.
- `looks.OWN` is set once (ui/push.py:35).
- `Shelf` is documented as safe for any thread (core.py:19), and two threads may both make an item. `lru_cache` behaves the same way.
- `Looks` mutates itself without a lock, so keep each instance on one thread, or accept a double build.
- Build 2 already draws with this package on both `ui-renderer` and `ui-prebuild`. I did not check FreeType thread safety beyond that.

## Traps in short

1. **Slow first calls.** The first Night computes `SKY.fold`; a new gel computes its lamp sky; the first `.dark` computes the dark sky. A show's stage plus first picture is about 70 ms (COSTS.md:76). Build long-list looks lazily, and consider pre-making the box Night on `ui-prebuild` (the design asks for This day, Favorites and Settings to be warmed 0.3 s after the menu opens, SPEC-OVERHAUL.md:439).
2. `rows` crashes on an empty list or an `at` past the end.
3. `favorites.favorites()` as written needs every Night in advance.
4. Pass `head` and `top_room=46` together.
5. `up` messages never come to rest, and `set` must stop at 2.0 s.
6. `adapter.sentence` changes all-capital room or artist names.
7. The QR margin is only right up to 29 squares (computed; 33 is clipped).
8. The `collecting` cache ignores which looks were passed.
9. `papermoon` is held line for line to the delivered code (test/test_paper_engine.py:199, `ALLOWED_LINES` :182), and replacements must be one line for one.

**Confidence.** High for signatures and behaviour read from code. The QR margins, motion end times and the 40-favorite stall are computed, not run. The timings are the design's own, and some are marked there as guesses. No external library facts were needed or checked.
