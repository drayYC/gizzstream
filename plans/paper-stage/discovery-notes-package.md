# Discovery notes (drawing package and stand-in app): paper-stage

Read-only, at main 35c53e5. Nothing was run. "Verified" means read in the file; assumptions are marked.

Path prefixes used below:
- `P/` = `/Users/drayensor/dev/gizzstream/timemachine/ui/papermoon/`
- `U/` = `/Users/drayensor/dev/gizzstream/timemachine/ui/`
- `hands` = `/Users/drayensor/dev/gizzstream/plans/paper-engine/design/tools/hands.py` (imports the design folder's `papermoon`, not the app's)
- `samples` = `/Users/drayensor/dev/gizzstream/tools/papermoon/samples.py`
- `SPEC` = `/Users/drayensor/dev/gizzstream/plans/paper-engine/design/SPEC-OVERHAUL.md`

## Brief claims checked

Only the claims that fall in this area, plus a few line numbers checked in passing.

| Claim | Found | Where |
|---|---|---|
| `push.PaperRenderer`, 30 a second, thread `ui-push` | holds | U/push.py:355,362,114 |
| `Frame.packed`: finished (128,160) RGB565, which the renderer copies | holds | U/anim.py:94-108, U/render.py:77-83 |
| `core.to565` exists | holds | P/core.py:178 |
| Hold bar is `screens.hold_bar`, `BAR_BOX`, top 17 rows, drawn by the renderer | holds | U/render.py:41,933-940 |
| `trip.hold` paints 24 rows with shadow and needs the stage | holds | P/trip.py:192-209 |
| `adapter.view` never fills `View.saved`; `kind` only as an argument | holds. **But see trap 1: the argument does not take `classify`'s values as they are** | P/adapter.py:9,12-39 |
| `Posted`'s docstring says `turn` for every post | holds | P/adapter.py:101-105 |
| `test_paper_engine.py` holds `papermoon/` equal to the delivery but one line; frozen renderer | holds (29 `.py` files) | /Users/drayensor/dev/gizzstream/test/test_paper_engine.py:157-210 |
| `_post_dial` :712, `_start_travel` :823, Landing posted :413, `_post_play` :945 | holds | U/states.py |
| `ShowView` :49 has `sbd`, `mtx`, no class, no saved | holds | U/screens.py:49-67 |
| The Dial posts one date twice; venue empty until settled; heart only when settled | holds | U/states.py:29,718-725,760-761 |
| All bands: `_combined` replaces `_year_counts` | holds | U/states.py:728-730 |
| "Favorite added" is a `Static` notice for `SAVED_SECONDS` 2.0 | holds for the number and call | U/states.py:82,1238 |
| "Select where nothing plays ... not today's four posts" | holds, with a nuance: the four flash posts happen when the date has no tape (`not m.tape_available()`) | U/states.py:765-769 |
| Table in OV-28; `motion.sign`, `lamp`, `notice`, `page` | holds (table is just under OV-28) | SPEC:200-210; P/motion.py:128-146 |
| `favorites.py`, 2.0 s, OV-34 | holds | P/favorites.py:87-89 |
| A save that fails: "Couldn't add it" | holds | U/states.py:1234-1235 |
| Ruling 8: a new song keeps the scene | **differs from the package**: OV-38 and `hands.Art` open the next scene. The brief wins | SPEC:352-356; hands:660-734 |
| Table of OV-48 (made ahead) | holds | SPEC:433-439 |
| Ruling 3: update a date in place | **no such API** in `Dialer` or `adapter`; the wiring has to build it | P/motion.py:20-50 |
| Ruling 4: a Landing tells the trip sound is ready | **no method**: readiness is the `land` argument of `Trip.frame` | P/trip.py:79-86 |
| Pictures in `test/reference/papermoon/` | holds (`screens/` and `anim/`) | tools/papermoon/render.py:11-12,39-56 |

## 1. adapter.py and the caches

### Signatures (P/adapter.py)

- `KINDS = {"SOUNDBOARD":"sbd","MATRIX":"matrix","AUDIENCE":"aud","FM":"fm","WEBCAST":"webcast"}` (:9)
- `view(s, name, clean=lambda title, n: title, kind=None) -> View` (:12-39)
- `same_stage(a, b)` (:42-55); `stage(v, now=None) -> Night` (:58-63); `face(name, code, years=None)` (:66-70)
- `sentence(t)` (:76), `items(rows, current=None, dots=0)` (:83-97): build 3
- `Posted(v, days, counts)`, `.take(v, days, counts)`, `.days(month, year)`, `.view(date)` (:100-118). There is no module function `days`; it is this method.

### View fields and their sources (P/night.py:21-42, P/adapter.py)

- Read with `getattr(s, ..., None)`: `frac` (clamped 0..1, bad value 0), `n`, `N` (at least 1), `track` (`tidy(clean(track, n))`), `venue`, `room`, `tapes` (default 1), `bands` (default 1), `offline`, `flac`, `kept=bool(fav)`.
- Required attributes: `s.collection` (becomes `code`) and `s.date`, `(month, day, year)`.
- `band` is the `name` argument (today `theme.band(...)[0]`).
- `kind`: if `kind` is given, `KINDS.get(str(kind).upper(), "")`; else `"sbd"` if `s.sbd`, else `"matrix"` if `s.mtx`, else `""` (:32).
- Never filled: `saved`, `sets`, `part` (night.py:41-42). `ShowView.year_text` is not read at all.
- `clean=` should be `showdata.clean_track(title, n)` (showdata.py:566).
- `offline` is carried, but the sign's "Offline. Waiting." comes from the `notice=` argument (samples:391-399). I saw no drawing code reading `v.offline` (assumption from reads, not an exhaustive search).

### What the drawing reads from a View

`band` (standing.py:52, favorites.py:63), `code` (night.py:118-126, dial.py:178), `date`, `venue` (night.py:114), `track` (standing.py:159, playing words key), `n`/`N`/`frac` (playing.py:31, strip), `kind`/`room`/`flac`/`saved` (sign turns, night.py:185), `tapes`/`bands` (dial.py:243), `kept` (dial.py:281, standing.py:53), `sets`/`part` (night.py:183).

### Which changes keep the stage

`same_stage` compares `code, band, date, venue, kind, room, flac, saved, part`. It does not compare `track, n, N, frac, tapes, bands, offline, kept, sets`. When the same, `stage()` sets `now.v = v` **in place** and returns `now`.

### Caches

| Cache | Size | Key | Where |
|---|---|---|---|
| `core.Shelf` (class) | per owner | | P/core.py:18-35; two threads may both make an entry, by design |
| `Night.shelf` | 32 | scene, words, town, dark, postmark, caption, name, trip pieces | P/night.py:129,141 |
| `Gel.shelf` | 48 | bus, bulbs, hill, ground, years | P/night.py:89 |
| `night.gel_for` | lru 8 | colors | P/night.py:103 |
| `dial._bulbs`, `_far`, `_near` | lru 1, 32, 32 | -, seed(code), sorted counts | P/dial.py:113,161,166 |
| `letters.plain`; `Face.masks`; `Face.wide` | lru 4096; Shelf 240; dict cleared above 4000 | text; (text,cap,fx,track) | P/letters.py:61-105 |
| `words.fit_song`, `fit_sign` | lru 512 each | (text, w); text | P/words.py:58,99 |
| `lists._small` | lru 512 | (text, room) | P/lists.py:38 |
| `looks._undesigned`; `looks.OWN` | lru 96; global set by `push.prepare` | | P/looks.py:116-188; U/push.py:32-35 |
| `standing._heart`, `pressed` | lru 64, 72 | | P/standing.py:25,74 |
| `record.KNOWN`; `_by_distance` | dict (2 centres precomputed); lru 8 | (cx,cy) | P/record.py:122-132 |
| `sheets._table` | dict by `s` | | P/sheets.py:293-301 |
| `cached_property`: `Gel.dark`, `Night.turns/board/flakes`, `FlightSky.fold/by_distance` | per object | | night.py:95,175-246; sky.py:42,85 |

Thread safety (assessment from reading, not tested): `lru_cache` and `Shelf` tolerate two callers (worst case computes twice); `cached_property` is unlocked (same worst case); `Face.wide` handles a concurrent clear (letters.py:98). Returned arrays are shared and must not be mutated. `Dialer` and `Trip` instances are not thread safe. Whether one PIL font object is safe across threads was not verified (`letters.Face` draws through shared fonts).

## 2. The Dial

### motion.Dialer (P/motion.py:15-117)

- Units are twentieths of a second. Constants `ROLL, SPIN_, DRIVE, LAMP, REST = 5, 8, 9, 6, 4` (:18).
- `__init__(shows, date)` (:20-26): `t=0, now=old=_state(date), at=-99, hot=None, dir=1, x=None, tried=-99, face=now["st"]`.
- `_state(date)` (:28-38): `v = shows.view(date)`; `st = Night(v)` (**always new**); returns `st, on = tuple(date) in shows.by, days = shows.days(month, year), x, year = date[2] in shows.counts`. So `shows` needs `.view`, `.counts`, `.by`, `.days`: that is `Posted`.
- `turn(date, hot)` (:40-46), hot 0 Month, 1 Day, 2 Year. Direction is derived from the dates.
- `blink()` (:48-50): `tried = t`; the lamp tries twice for 0.45 s, seen only on a dark show.
- `frame(dt=20/FPS, **more)` (:57-114): draws, then `t += dt`. `more` goes to `dial()` (`label, now, date, kept, heart_r, count, year`). `say_over=` replaces the two lines (:94); passing `say=` raises a duplicate-keyword `TypeError`.
- `run(n)` (:116).

Motion after a turn: the date rolls 0.25 s; lamp ramps 0.3 s; venue vanishes at the click and returns between 0.2 and 0.4 s (:87); moon waits 0.2 s, then turns over 0.4 s (:74-82); sky crossfades 0.4 s (:83-86); long halls page every 2.8 s (:88). Lines: none if on; `("No shows in {year}", "Turn YEAR for more")` if no show that year; else `("No show this date", "Press DAY for the next")` (:89-93).

### Where the facts come from

- Venue: `v.venue` of the Night. Heart: `v.kept` (dial.py:281) or `kept=`/`heart_r=`.
- Tape count text (dial.py:243): `count` if given, else `"{bands} bands"` if >1, else `"{tapes} tapes"` if >1, else nothing.
- No show: `on` False, so lamp dark and the two lines.
- All bands: `Posted.counts` = the combined `{year: shows}`; `Dialer` reads it live (:98) into `years_of` (dial.py:25-47) and the hills (dial.py:176-189). `samples.Shows.view` uses name "All bands" and the date's band code, else "TimeMachine" (samples:52-55). The far hill is seeded from `code`.

### Replacing facts of the same date without a turn (no API)

`Posted.take` updates the source, but `Dialer.now` is a snapshot (`st`, `on`, `days`, `x`, `year`). Constraints on whatever does it:
- Replacing `now` with `_state(date)` must leave `at`, `hot`, `t`, `dir` alone.
- `face` is compared **by identity** (:74-75). If `face` was the old `now["st"]` and `face` is not moved to the new one, the moon turns again (visibly if the post lands between 0.2 and 0.6 s after the click, which the 0.25 s `VENUE_DELAY` does).
- A venue change needs a new `Night` (place, weather, gel inputs are built in `__init__`). Reusing a Night and editing `v` leaves stale pictures: the Dial words cache key is `("dialwords", label, hot, bool(roll), year, say, id(now), date, kept, heart_r, page, count)` and lacks venue, tapes and bands (dial.py:271-285).
- `kept` alone can be changed in `st.v` (hands:479).

### How hands.Dial drives it (hands:381-480)

A new `Dialer(h.shows, h.date())` each time the screen is made, then `d.hot = hot`. `turn()`: `d.turn(date, HOT[knob])` only if the date changed, else just `d.hot` (:405-412). Select on an empty date: `d.blink()` (:429-436). `draw()` passes `dt = max(0, now - last) * 20` (:456-458). "Today in history" is `label=` for 3 s (:461). While another show plays, `now=` is the playing Night (small moon). Idle 30 s with music: Playing (:449-454).

## 3. The flight

### trip.py

- `SPEED=7.0`; `AWAY, LAND = 9, 30`; `SHORT=24`; `FLICKER=(0,0,0.5,0.15,0,0.7,1)`.
- `Trip(st, now=2026, days=(), counts=None, label=None)` (:30). `now` is the current **year**; `st` is the destination stage.
- `prepare(rest=0.005)` (:69-77): 13 jobs (`playing(st, 0.0)`, far and front pieces, house and sign at 5 lamp levels), sleeping `rest` between. **Returns nothing**; "done" is the caller's future. `frame()` makes any missing piece on demand, so landing with pieces drawn live works.
- `frame(i, land=None)` (:79-165): `i` = twentieths since SELECT (fractions fine); `land` = the moment sound and stage were ready, same units, `None` while waiting. Clamped `land = max(24, land)` (:82). The first landing frame sets `k0` for good (:85-86): `land` must stay constant after, and a Trip cannot be reused.
- `Trip.length(land)` = `max(24, land) + 41` (:168-170). Shortest flight 65 units = **3.25 s**.
- `travel(st, p, label=None, now=2026)` (:185-189): still pictures for S05/S09.
- `hold(img, st, text, p)` (:192-209): paints rows 0..23 **into `img`** and returns it; `p` 0..1; adds "Hold: " (a given one is not doubled).

### The falling street

Drawn while `i < 9` **only if `counts` is non-empty** (:129). `street(img, st, days, counts)` (:173-182) uses the destination `st`'s gel and date. No Dialer object is needed. So "no Dial before" = pass no counts. `hands` passes the destination month's days and destination band's counts, only when it came from a Dial (hands:490); the brief says "uses the Dial that was on" (same thing when the Dial stood on that date).

### Time line, seconds from SELECT

- 0-0.35: the still sky melts into the flight. 0-0.45: the street falls. Full speed by about 0.55.
- Caller starts `prepare` after 0.45 (`i > 9`).
- From landing moment L (L >= 1.2): sheets slow over 1.5; far hills rise L+0.4..1.1; house and sign L+0.65..1.3; front L+0.85..1.4; lamps flicker L+1.3..1.6; weather L+1.4..2.0; song L+1.25..1.8; strip L+1.45..1.8; Playing at **L+2.05**.
- `label` ("Random show") shows only before landing (:157).

### hands.Travel (hands:483-523)

Makes `st` with first song, `n=1`, `frac=0`; `Trip(st, today.year, days, counts, label)`; `i = (now - t0) * 20`; submits `prepare` when `i > 9`; sets `land = max(24.0, i)` once its stand-in load wait has passed **and** `stage.done()`. A failed `prepare` also counts as done (result never read), giving the live-drawn landing. At `i >= Trip.length(land)`: `h.music = Music(st, songs)` and `Playing(h, spin=i/20)`, drawn at once (:516-522). Stop goes to the Dial; a knob goes to Dial with a turn.

**"Without a cut" requirement:** Playing must use `t = seconds since SELECT` (record angle `i/20*SPIN`, weather time `i/20`, trip.py:123,153) and the same stage look.

## 4. Playing

### playing.py

`playing(st, t=0.0, turn=0, flip=1.0, rot=None, frac=None, page=0, notice=None, lamp=1.0, color=None, foot=None, date=True, kept=None, heart_r=5.2, n=None)` (:11-27). Returns a fresh image. `notice` is the sign's text (first turn of `fit_sign` only); `foot` replaces the song; `t` drives record and weather; weather only if `lamp > 0`. `frac` rounds to 30ths.

### motion timings (P/motion.py:121-168)

- `sign(s, lines) -> (turn, flip)`: first turn at 3.5 s, then each 2.8 s; `s` counts from the screen coming up.
- `page(s) = int(s // 5)`; `notice(s)` flips in over 0.2 s; `lamp(was, want, s)` reaches `want` at 0.3 s.

### States, exact sample calls and facts

`G` = Grateful Dead fixture (samples:154-165), `K` = King Gizzard (:168-181, room set), `P` = Phish (:184-185). All are direct calls.

| State | Call (samples line) | Facts needed |
|---|---|---|
| S06a/b/c playing | `playing(G,4.0)`; `playing(K,4.0,turn=len(K.turns)-1)`; `playing(P,4.0)` (:382-384) | kind, room, venue, track, n, N, frac |
| S06d no band design | `playing(night("Osees",...,"Set Break",9,16,0.5),4.0)` (:385-389) | |
| S06e seek | `playing(K,4.0,notice="+30 sec",foot="12:41 of 18:02",frac=0.70)` (:390) | app formats the seek time (`Spin.seek`) |
| S06f offline | `playing(night(... offline=True),4.0,notice="Offline. Waiting.")` (:391) | |
| S06g hold | `hold(playing(G,4.0),G,"Random show",0.6)` (:400) | |
| S07a paused | `playing(K,4.0,notice="Paused",lamp=0.38)` (:401) | |
| S07b stopped | `playing(G,4.0,notice="Stopped",lamp=0.0,foot="PLAY starts over",frac=0,n=1)` (:402) | |
| S07c ended | `playing(P,4.0,notice="The end",lamp=0.0,foot="PLAY to hear it again",frac=1,n=P.v.N)` (:403) | |
| S25a heart | `playing(kg9,4.0)` (:536) | kept |
| S25g / M15 saved | `favorites.saving_playing(G,0.8,4.0,<SAVED_HINTS text>)` (:551,638) | |
| S25g3 failed | `playing(G,4.0,notice="Couldn't add it")` (:553) | |
| S25j / M18 | `hold(playing(..).copy(), st, "Remove show"/"Screen off", 0.6)` (:560,649) | |
| M20 flac, M21 saved | `playing(st,4.0,turn=len(st.turns)-1)` (:651-666) | flac, room; **saved**, kept |
| M22, M23 | `playing(gd(n=31,N=62),4.0)`; `playing(one,5.0,page=1)` (:667-677) | |

| Dial state | Call (samples line) |
|---|---|
| S04a first run | `dial(G,MAY77,YEARS,say=("Turn MONTH, DAY and YEAR","Press SELECT to play"))` (:315): the `hint` option |
| S04b, b2 rolling | `dial(G,...,hot=1)`; `...,hot=1,roll=("8",0.5,1),say=("","")` (:320-325) |
| S04c, S04d no show / no year | `hot=1/2, lit=0.0, say=(...)` (:326-342) |
| S04e while playing | `dial(st,days,YEARS,hot=0,now=G)` (:343) |
| S04f today | `hot=2,label="Today in history"` (:354) |
| S04g, h all bands / two | combined counts; `bands=2` (:365-378) |
| S15 year range | `hot=2,year="1977–79"` (:379) |
| S25b, c heart | `dial(karl/panic,days,years,hot=1)` with `kept=True`, tapes (:537-538) |
| S25g2 / M16 saved | `favorites.saving_dial(G,0.8,MAY77,YEARS,<text>,hot=1)` (:552,643) |
| M17 failed | `dial(...,hot=1,say=("Couldn't add it",""))` (:648) |
| S25i, M19 hold | `hold(dial(...),G,"Save show",0.6)`; `"Pick a tape",0.3` (:559,650) |
| L02, L03 | per-song facts, sets: later builds; the app has none (:722-728) |

Flight samples: S05 `travel(G,0.62)[0]`; S09 `travel(K,0.72,label="Random show")[0]`.

### Still pictures

Paused (lamp 0.38), stopped and ended (0.0) have settled 0.3 s (`motion.LAMP`) after the change. The picture still depends on `t` (record angle; snow or rain while lamp > 0), so **the caller must freeze `t` and keep the image**. `playing` caches its scene layer only at lamp 0.0 or 1.0; at 0.38 every call redraws.

### hands.Playing (hands:526-657)

`st = h.music.st`, `spin0 = now - spin`, `t = now - spin0`, `t0 = now`. `want = {"play":1.0,"pause":0.38}.get(state, 0.0)`; lamp = `motion.lamp(was, want, gone)`. Playing: `playing(st,t,turn,flip,page)` with `sign(now-t0, len(st.turns))`, `page(now-t0)`; a seek notice shows for 1.2 s with `flip=motion.notice(...)`. Not playing: freeze `t` (`stop_at`, :654-657), cache the still under `(state, notice, n)` (:636-651). Texts in `words()` (:601-608). Asks for made-ahead work after 1.2 s (Dial's first frame, then the scene, :536-543); art opens when idle > 12 s and ready (:592-599).

### Favorites (P/favorites.py)

- `LENGTH=2.0`, `ADDED="Favorite added"`; `prepare(st)` puts the postmark on the Night's shelf (COSTS.md:78: about 220 ms, 30 KB).
- `saving(st, s, draw)` (:97-129): `draw(date, kept, heart_r, flip)`; `flip` turns in and out over 0.23 s.
- `saving_playing(st, s, t=0.0, small="Copying it to this box.", **kw)` (:132); `saving_dial(st, s, days, counts, small=..., **kw)` (:140).
- With a Dialer, `draw` is called **twice** in the fly-to-heart phase (:118-119), so advance `dt` once only (hands does `d.frame(dt if date else 0, say_over=(fav.ADDED, small), date=date, kept=kept, heart_r=heart_r)`).
- After the save, `h.keep` and set `st.v` kept (hands:479).
- `SAVED_HINTS` has `copy`, `audience`, `another`, `streams` (U/states.py:84-85); `.get(hint)` may be `None`.
- The postmark is started on the hold event: `fav.prepare(st)` when the label is "Save show" (hands:283-285). `hold` is drawn over a **copy** of the picture (hands:308).

## 5. The art

### Interfaces

- `rose.Rose(st)`, `.draw(t)` -> float (128,160,3) (P/rose.py:94-101). Wraps `Bloom(st.seed % 9973 + 3, st.R)` at `20 + t`. Also via `program.make("rose", st).draw(t)` (P/program.py:9,117-121; importing `program` imports every scene module).
- First picture about 20 ms, 0.8 MB (COSTS.md:86, "all guesses"); OV-36 asks <= 25 ms a frame (SPEC:307-317).
- `messages.caption(img, st, k=1.0)` (P/messages.py:206-220): draws the song paper **into** `img`; cached by `(track, n, round(frac*30))`.
- `record.through(st, outside, inside, p, cx=W/2, cy=H/2, r0=8.0, rot=0.0)` (P/record.py:260-283): `p<=0` returns `outside` itself, `p>=1` returns `inside` itself. `(cx,cy)` must be in `KNOWN`: moon `(MX,MY)=(121,38)` with `MR=29`, or the centre.
- `motion.opening(s) -> (p, rot)`: p reaches 1 at 0.8 s. `motion.closing(s) -> (p, rot)`: p falls 0.72 -> 0 over 0.45 s; 0 means done. `motion.named(s) -> 0..1`: rises 0.25 s, gone at 6.0 s.

### hands.Art (hands:660-734)

Opening: `through(st, old_playing_picture, first_picture, p, MX,MY,MR, rot)`, then `art.draw(6.0 + elapsed - 0.8)`. Name: `up = motion.named(now - named)`; `caption(img.copy() if p>=1 else img, st, up)`; no name on first open (`named = -99`). Close: `through(st, back, last_art_frame, p, MX,MY,MR, rot)`, then Playing. A knob turn goes to the Dial with no closing move; play/pause/stop/skip act first, then close; pause or stop closes by itself. Under ruling 8, hands' "next scene on a new song" (`plan`/`waiting`) does not apply.

### Randomness and clocks

The package reads no wall clock in drawing (`Trip.prepare` only sleeps; `Trip`'s `now` defaults to 2026). Randomness is seeded only (`core.seed` md5, `core.Rand`), in constructors. `Rose.draw` is a pure function of `t`. `hands` uses `random.Random(77)`, `date.today()` and `time.monotonic()` on its own side.

## Traps

1. **Kind mapping.** `showdata.classify` returns `"sbd","matrix","aud","fm","webcast","unknown"` (showdata.py:12) but `KINDS` is keyed by the display names. Passing `classify`'s value as `kind=` turns `"sbd"` and `"aud"` silently into `""` (and skips the `sbd`/`mtx` fallback). Pass `showdata.KIND_NAMES[...]`, or `replace(view, kind=...)`. `dataclasses.replace` for `saved` does the same job.
2. **Year range.** `view()` drops `year_text`; pass `year=` to `dial` for a range.
3. **Sign time and record time are two clocks.** References draw `playing(st, 4.0)` with `turn=0`, but `motion.sign(4.0, >1)` gives turn 1. A controller-to-panel test needs `t = 4.0` while the screen is under 3.5 s old (as after a flight hand-over), or another way to the same numbers.
4. **Dialer is not `dial()` at t>0.** It rotates the moon by `t/20*SPIN`; references are at rot 0. A new Dialer has `at=-99`, so `i=99` and `page = int(91/56) = 1`: a long hall starts on its second page.
5. **Dialer time.** `frame()`'s default `dt` assumes 30 fps and counts frames; late or skipped frames need `dt = elapsed*20`. Nothing advances while no frame is drawn.
6. **Same-date update**: section 2 (identity of `face`, new Night for a new venue, stale words cache).
7. **Small moon goes stale.** The Dial's cached words are keyed by `id(now)`; `adapter.stage` changes `now.v` in place, so the other show's song and heart there may not refresh.
8. **In-place `v` across threads.** `stage()` mutates a Night that `ui-prebuild` may be preparing. Cached turns and board ignore later `v` changes (they are covered by `same_stage`, `kept`/tapes are not in them).
9. **Late facts at landing.** The trip's `st.v` holds track, `n`, `N`; when the Landing brings them, update that same Night (`same_stage` allows it) without building a new Trip.
10. **Venue change between flight and landing** (`on_facts`) gives a different stage than the flight's: `same_stage` is False.
11. **Night shelf holds 32.** Words are cached per 30th of `frac` and per song, which can push out the postmark, town or dark layers. `favorites.saving` then makes the postmark **on the drawing thread** (about 220 ms), against "never on the render thread".
12. **Turns cost on the render thread.** `Dialer._state` builds a `Night` on every `turn`; the first picture of a new show is drawn in the frame. This is how the package works; ruling 10's list does not cover it.
13. **Frozen time.** `hands` never clears `self.frozen` after a resume (:654-657), so a second pause in the same screen jumps the record back. Do not copy it. Its still key also lacks `kept` and `frac`; a post that changes them while paused must redraw.
14. **Mutating calls.** `trip.hold` and `messages.caption` write into the array given; `through` can return its input. Copy cached or still pictures first.
15. **Hold bar height.** `trip.hold` covers 24 rows, today's `BAR_BOX` 17: push and restore boxes must use 24 in the paper look (ruling 9).
16. **Close jump.** `hands.Art.leave()` draws the way back with `playing(st, 0.0)`, so record angle and snow jump when real Playing takes over. Use the live `t`.
17. **`SAVED_HINTS.get` may be None**: for the Dial `say=(ADDED, None)` needs a string; for Playing `small=None` shows the song instead of a line.
18. **A prepare failure is silent in hands**; ruling 4 wants a fallback and the future's exception should be read.

## Not verified

- No code was run: timings are from the code's constants and COSTS.md (which calls them guesses).
- PIL font thread safety, and behaviour of the caches under real contention.
- `_open_ambient` :1289, `_Poster`, `HEALTH_SCENES`, renderer name lookups and `prebuild` are outside this area.
