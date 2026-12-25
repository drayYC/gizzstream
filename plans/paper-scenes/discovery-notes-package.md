# Discovery notes: package area (paper-scenes, Phase 1)

Repo at e8965d5. Read-only; nothing was run. Paths are relative to `/Users/drayensor/dev/gizzstream`. `pm/` = `timemachine/ui/papermoon/`, `design/` = `plans/paper-engine/design/`.

No contradiction found that blocks a requirement. Rulings 8 and 10 need handling beyond filtering the list (see Risks 1).

## Brief claims checked

- `program.py` has `order`, `scene_for`, `cue`, `known`, `make`, `OLD`, `SCENES`: holds (pm/program.py:124, :148, :139, :112, :117, :86, :8).
- All pure but `make`: holds by reading (`make` :117 builds a scene).
- `scene_for` wants `n` from 1: holds (:163 `max(1, n) - 1`).
- 15 scenes give the same picture for the same `t`, `liquid` does not: not re-run. By reading, only `Liquid` keeps Python state between draws (pm/liquid.py:118).
- Six names in both tables (`tiedye liquid kaleido tunnel scope scales`): holds (pm/program.py:8-25; timemachine/ui/scenes.py:1512-1519, 28 classes). `OLD` has the other 22 (:86-109).
- `road.Drive(st, stops)`, stops `[((m,d,y), venue line)]`: holds (pm/road.py:322).
- Venue-less stops read as one place and equal neighbors merge: holds (pm/road.py:325-328 compares hall and town from `places.read(v)`; `places.py` not opened). With one stop left, `n = max(2, len)` (:330), so the bus goes from a place to the same place.
- COSTS under `ui-prebuild` ("Poured paint about 1.4 s, Band art about 0.5 s, the others less"): **differs**. The Drive and Paper sea are about 1.1 s each, longer than Band art (design/COSTS.md:82-101). The table says "All times are guesses" (:82); none is measured on the box. The Works is about 450 ms.
- `ui-prebuild` one job at a time, not interruptible: not checked (another area).
- Ruling 1 (OV-37, the seed is the show Night's): consistent. `Night.seed` depends on code and date only (pm/night.py:127).
- Ruling 6, the middle opening is `hands.Art` x 80, y 64, r 8 and not built: holds (design/tools/hands.py:713 `(W / 2, H / 2, 8.0)`; the app's only openings and closings use `MX, MY, MR`, timemachine/ui/paper.py:759, :779).
- Line numbers checked here hold: `ArtPart` paper.py:682, `rose_for` :945, `rose_failed` :954, `_ask_rose` :958, `_belong` :969, `_drop_rose` :981, `_to_art` :1130, `ART_FROM = 6.0` :75, `_bloom` :129.

## Design copies vs app modules

No differences found.
- `program.py`: read in full in both places, identical.
- `gallery, liquid, road, rose, sea, shirt, works`: same line counts (848, 160, 685, 101, 349, 246, 276), and the import, class, def, seed and `st.` lines match at the same numbers. `gallery.py` lines 636-815 were also read side by side. This was not a byte diff.

## 1. `pm/program.py`

Tables:
- `SCENES` :8-25, name to class, 16: `rose art tiedye liquid dish drive sea works feathers scope tunnel kaleido rays donuts scales bounce`. `NAMES` :26-43 has the screen names.
- `GENERAL` :45, 13 names (no `art`, `donuts`, `scales`). `BANDS_OWN` :46-57, 10 bands.
- `CUES` :59-72, 12 rows `(words, scene)`. `DEEP` :76 = `tunnel liquid dish feathers`; `BANDS_DEEP` :77-83.
- `EVERY, DEEP_AT = 180.0, 540.0` :84. `OLD` :86-109.

Functions:
- `known(names) -> list` :112. Maps old names through `OLD`, drops unknown ones and duplicates, keeps order.
- `make(kind, st, stops=None)` :117. `drive` gets `stops or [(st.v.date, st.v.venue)]`; others `SCENES[kind](st)`. It does not map old names (`KeyError`).
- `order(code, seed, own=None, art=True) -> list` :124-136.
  - Names are `known(own or ())`, else `BANDS_OWN.get(code, GENERAL)`. An own list of only unknown names falls back to the band's.
  - `art=False` removes `art`; if nothing is left, `["rose"]`.
  - `Rand(seed % 999983 + 71)`. First is one of the first two if `own` is truthy or the band is listed, else any; the rest are shuffled. Never empty.
- `cue(title, own=()) -> name | None` :139-145. Whole words only (lowercased, non-alphanumerics become spaces). Own rows go before `CUES`; first match wins. A row naming an unknown scene is skipped; old names work.
- `scene_for(names, n, N, title, elapsed, code, shown=None, own_cues=()) -> name | None` :148-167, pure, in this order:
  1. `step = int(max(0, elapsed) // 180)`.
  2. step 0, `N > 1`, `n >= N`: `names[0]` (last song beats a cue).
  3. step 0 and `cue(title, own_cues)`: that scene, **whether or not it is in `names`**.
  4. `elapsed >= 540`: `deep[step % len(deep)]`, **also regardless of `names`**.
  5. else `names[(max(1, n) - 1 + step) % len(names)]`.
  6. If the result equals `shown`: the next name in `names` that differs, or `None` when there is none.
- `elapsed` must be a number (unknown = 0, ruling 2). "Same scene when opened twice in one part of a song" holds only if `shown` is the same both times; pass `shown=None` at an opening.

## 2. The sixteen scenes

Common (OV-36): `Scene(st)`, then `draw(t)` returns a float (128,160,3) picture 0..255. Random draws happen only in `__init__`. `st` is a `Night`. No scene takes titles, and only the Drive takes stops.
Make = guessed time with first picture and MB (COSTS.md:82-101). Draw = ms on unit 1, middle (COSTS.md:45-60).

| name | class (file: class / init / draw) | needs beyond `R`, `c()`, `seed` | state | make | draw |
|---|---|---|---|---|---|
| rose | rose.py `Rose` :94/:97/:100 | nothing (only `seed`, `R`) | no | 20 ms, 0.8 | about 12 (19.5 older code) |
| art | gallery.py `BandArt` :699/:704/:718 | `v.code`, `ros`, **art pack at make** | no | 540 ms, 0.6 | 14.7 |
| tiedye | shirt.py `Shirt` :162/:167 `(st, fold=None)`/:228 | **`v.n`, `v.kept` at make**, `ros` | no | 90 ms, 1.8 | 11.7 |
| liquid | liquid.py `Liquid` :14/:22/:118 | 420 sim steps at make | **yes** | 1.4 s, 0.3 | 17.4 |
| dish | liquid.py `Dish` :134/:137/:142 | | no | 10 ms, 0.3 | 13.6 |
| drive | road.py `Drive` :316/:322 `(st, stops)`/:644 | stops, `v.date`, `ros`, `pin`, `weather` | no | 1.1 s, 14.8 | 12.1 |
| sea | sea.py `Sea` :42/:54/:327 | `v.code`, `ros`, `weather`; calls `record.know` | no | 1.1 s, 15.7 | 10.7 |
| works | works.py `Works` :211/:216/:269 | `ros`; calls `record.know` | no | 450 ms, 14.2 | 18.4 |
| feathers | gallery.py `Feathers` :551/:557/:600 | `ros` | no | 360 ms, 0.8 | 12.4 |
| scope | gallery.py `Scope` :18/:24/:70 | `ros` (petal count) | no | 20 ms | 19.9 |
| tunnel | gallery.py `Tunnel` :89/:95/:105 `(t, speed=0.85)` | `ros`, `v.code` | no | 20 ms | 14.4 |
| kaleido | gallery.py `Kaleido` :184/:187/:208 | `ros`, `v.code` | no | 20 ms | 14.2 |
| rays | gallery.py `Rays` :240/:243/:267 | `ros` | no | 40 ms, 1.4 | 18.2 |
| donuts | gallery.py `Donuts` :438/:445/:478 | `ros` | no | 90 ms, 1.1 | 16.5 |
| scales | gallery.py `Scales` :356/:362/:401 | | no | 90 ms, 0.5 | 8.0 |
| bounce | gallery.py `Bounce` :754/:761/:798 | `v.code`, `ros`, **icon from pack at make** | no | 20 ms, 0.4 | 10.4 |

- Seeds are `st.seed % <prime> + k` per class; `Shirt` adds `977 * st.v.n` (shirt.py:168).
- `Liquid.draw` steps by elapsed `t` (1/30 s, at most 3 steps a call). The same `t` twice does not advance; a jump back or ahead re-bases and takes one step. The same object that drew 6.0 should keep drawing.
- Art pack loading: `gallery.band_art` (gallery.py:670-696) and `artpack.icon_mask` (gallery.py:765). Named only.

## 3. `design/tools/hands.py`, class `Art` (:660-734)

- **First scene** (Playing): after 1.2 s of playing with art on, `ask()` (:536-543):
  `self.kind = program.scene_for(program.order(v.code, self.st.seed), m.n + 1, len(m.songs), m.title, 0.0, v.code)`, then `make_ahead`.
- **make_ahead** (:312-326): one worker thread; stops = this and the next band dates `[i : i + 8]` with their venues; work is `s = program.make(kind, st, stops)` and `return kind, s, s.draw(6.0)`. Older submissions are not cancelled.
- **Opens** (:598) when idle `> art_after` (12 s) and `h.ahead.done()`.
- **Start** (:663-672): `self.old = play.draw(h.now)`; `self.at, self.clock, self.named = (MX, MY, MR), h.now, -99.0`; `self.shown = self.first`.
- **Plan** (:674-680), 1.8 s after a scene began to open (:707):
  `n, code = min(m.n + 1, len(m.songs) - 1), ...`; `scene_for(..., n + 1, len(m.songs), m.songs[n], 0.0, code, shown=self.kind)`; `h.make_ahead(kind or self.kind)`.
- **Change** (:698-713): when the song ends, `named = h.now` and `waiting`. Once planned and ready: `self.old = self.shown` ... `self.at, self.clock, ... = (W / 2, H / 2, 8.0), h.now, ...`. No 3-minute step and no skip handling.
- **Two still pictures** (:725-730): `p, turn = motion.opening(now - self.clock)`; if `p < 1`, `through(self.st, self.old, self.first, p, *self.at, rot=turn)`; else `self.art.draw(6.0 + now - self.clock - motion.OPEN)` and `self.shown = img`.
- **Name** (:731-733): `up = motion.named(now - self.named)`; `caption(img.copy() if p >= 1 else img, self.st, up)`. `st.v` already holds the new song.
- **Close** (:682-684, :716-724): `self.closing = (self.h.now, self.shown)`; `through(self.st, self.back, self.closing[1], p, MX, MY, MR, rot=turn)`. During a change opening `shown` is still the old scene, and it uses the full closing `p`, not how far the opening got. Do not copy this; the app's `min(p, self._reached)` is right.

Times (pm/motion.py:124-125, :154-168): `OPEN, CLOSE = 0.8, 0.45`; `NAME, RISE = 6.0, 0.25`. `opening(s)`: `p = min(1, (s + 1/FPS) / 0.8)`, `turn = 0.8p`. `closing(s)`: `p = 0.72 (1 - q)`, `turn = -0.5q`, `q = min(1, s/0.45)`. `named(s)` rises 0.25 s, holds, sinks, and is 0 from 6 s.

## 4. Design text

| Rule | Says | Difference |
|---|---|---|
| OV-35 (SPEC-OVERHAUL.md:285-305) | 16 scenes replace 28, with each one's round | none |
| OV-36 (:307-341) | `Scene(st)`, `draw(t)`, same `t` same picture (liquid excepted), draw at most 25 ms on unit 1 | none seen |
| OV-37 (:343-351) | last song; cue in first 3 min; deep list from 9 min; else place in list, one on per 3 min; never the one on | "List" does not bound cue and deep picks, in text or code |
| OV-38 (:352-356) | opens from moon; new song from the middle; control closes and acts at once; pause, stop, end close; two still pictures; picture at 6.0 made ahead | brief adds the 3-minute step from the middle (spec section 7, :412-416, also has it) and a cover ending a change; hands changes on song end only |
| OV-39 (:357-358) | name rises on a new song, 6 s in all, placed as on Playing with strip | brief: not on a 3-minute step; same in intent |
| OV-40 (:359-364) | packs: stencils refit to 92x74, owner sprites at least 20x16, icon; owner before built-in; other fields unused | code matches (gallery.py:670-696) |
| OV-41 (:365-366) | old names allowed via `OLD`; `art: false` leaves Band art out of every list | brief also removes it from owner's cues; `program.py` does not |
| OV-48 (:430-443) | all made on `ui-prebuild`; next scene right after the Dial, then 1.8 s after each opening; old picture stays until ready | brief's "once the art is open" agrees |
| COSTS.md:103 | "At most two scenes are held at once, the one that is on and the next" | **differs**: ruling 4 allows two made scenes beside the shown one (three; brief wins) |
| KEEP-CHANGE-DROP.md:43-96 | which of today's scenes merge into which; record opens where the melt was; same song same scene | mapping agrees with `OLD` |

hands vs brief on the drive: both take 8 dates with this one; hands keeps venue-less dates, ruling 9 drops them except this show's. `Drive` shows at most 4 stops after merging (road.py:329), OV-35 "up to four stops".

## 5. record, night, words, rose as the scenes use them

- `record.through(st, outside, inside, p, cx=W/2, cy=H/2, r0=8.0, rot=0.0)` (pm/record.py:260). `p <= 0` returns the `outside` object, `p >= 1` the `inside` object, else a new array. The 5th to 7th positions are `cx, cy, r0`. Centres must be in `record.KNOWN` (:122); (121,38) and (80,64) are. `MX, MY, MR = 121, 38, 29` (:11).
- `Night(v)` (pm/night.py:112-129): everything comes from `v` (code, date, venue) plus per-show seeds. `adapter.stage` replaces `night.v` in place for the same show (pm/adapter.py:58-62). `pin` (:134) writes on the picture passed in, not on the Night.
- `words.py` draws nothing; scenes do not call it. The name is `messages.caption(img, st, k)` (pm/messages.py:206), which uses `words.fit_song`, **draws into `img`** and returns it (`img` untouched when `k <= 0`).
- `Rose(st)` is stateless (pm/rose.py:97-101).

`timemachine/ui/paper.py` today:
- Ask (:958-962): `look = types.SimpleNamespace(seed=night.seed, R=night.R)`; `self._ask("rose", functools.partial(_bloom, look))`, gated by `self.visuals()`. `_bloom` (:129-132) returns `(rose, rose.draw(ART_FROM))`.
- Come on (:795-807): `self._old = self.under.picture(now)`; `self.rose, self._first = made`.
- Open (:776-780): `record.through(st, self._old, self._first, p, record.MX, record.MY, record.MR, turn)`; `self._reached = p`.
- Running (:782): `self.rose.draw(ART_FROM + s - (motion.OPEN if self.opens else 0.0))`; `self.watch = self.rose`.
- Name (:786-793): raised as soon as `(st.v.n, st.v.track)` changes; `caption(image.copy(), st, up)`.
- Close (:714-716, :756-760): `self._from, self._back = self.scene.picture, playing(st, 0.0)`; `record.through(..., self._back, self._from, min(p, self._reached), MX, MY, MR, turn)`.

## Risks and traps

1. **Filtering `names` is not enough for rulings 8 and 10.** `scene_for` returns cue and deep-list scenes outside `names`, and `names[0]` on the last song. A Band art owner cue, a slow scene (`liquid` and `tunnel` are in deep lists) or a failed one can still come back. Filter `own_cues` for `art: false`, and check the result against the left-out set, then go to the next in the list, all outside `papermoon/`. Filtering `names` also shifts every song's slot, and `order` picks its first name by index.
2. **A `SimpleNamespace(seed, R)` will not do for scenes.** They need `v`, `ros`, `c`, `pin`, `weather`. Passing the live `Night` to the builder races with `night.v` being replaced. One option (inference, not tried): build a fresh `Night(dataclasses.replace(v, ...))`; its output depends only on the view.
3. **The next song's Tie-dye needs the next song's `n` in the view** (and `kept`). hands passes the current song's number at plan time, so its picture differs from what an opening in that song would make. The same applies to `title`, `n` and `elapsed=0` for the wish itself.
4. **Thread placement.** `BandArt` and `Bounce` read packs in `__init__` (ruling 7). `Sea` and `Works` call `record.know` (mutates a global) from the builder thread; this looks harmless in CPython but is unverified.
5. **Longest uninterruptible jobs:** Poured paint about 1.4 s, Drive and Sea about 1.1 s, all guesses. This bounds how late a landing's stage can start (ruling 5).
6. **Memory:** Drive, Sea and Works are about 14-16 MB each; with three made scenes held, about 45 MB at worst.
7. **Copy before captioning** any kept picture (the made first picture, `_old`, `_first`, `_from`). For a change, `_old` must be a still copy of what is on screen, which may already carry the caption.
8. **Built-in cues can ask for scenes outside a band's list** (for example `drive`, `scales`), so the drive's venue asks (ruling 9, "in its list or cues") depend on the cue and deep tables too, not only on `order`.
