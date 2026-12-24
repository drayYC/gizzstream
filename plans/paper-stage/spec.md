---
brief: plans/paper-stage/BRIEF.md
briefSha256: 48b6aed4a71967073b0a21d2b0f09e4133ebf93ba1679d5fb789e4a1e9c594c9
validationSha256: 8b59f471e5d91ef711747d9bd6d8d95aa6c82e483634e87a1d79aa0a37bfaae4
---

# Spec: paper-stage

size: standard
build-type: feature
release: timemachine/ui/
release: docs/
release: tools/
release: agents/
release: test/
Ungated: none
test-file: test/test_paper_stage.py
Close limit: expected to exceed; Close cites the validator's run (R5).
after-merge: H1
after-merge: H2
after-merge: H3
after-merge: H4

## 1. TLDR

- In the paper look the Dial, the flight, the landing, Playing and the rose are drawn by `ui/papermoon/`. The controller stays
  as it is and posts the same requests. One new module, `ui/paper.py`, turns them into paper ones at one place.
- `Front` stands between `app._Poster` and the renderer. It puts each request as a message in a queue, so that none is lost when
  the renderer's one slot is overwritten. `Scene`, on `ui-renderer`, takes the messages and draws. The scene lives on between posts.
- Slow drawing is made ahead on `ui-prebuild`. What is late is drawn simpler; a control never waits.
- `render.py` gets one optional seam, for the hold bar. `ShowView` and `Tape` get `kind` and `saved`.
- Without the switch, `ui/paper.py`, `push` and `papermoon` are never imported, and the same requests give the same bytes. No memo: see section 8.

`validation/` (pinned above):
- V1 (agent-run, R1 to R23, R25 to R28, R30): `v1-paper-stage-tests-pass.py`, `suite.py`, `no_network.py`, `count_collected.py`; at least 8,325 older tests.
  Planted pass: `v1-base-cases.json` with `v1-planted-additions.json`.
- V2 (agent-run, R29, sections 3 and 7): `v2-only-allowed-files-change.py`, against the merge base. Planted pass: `v2-planted-pass.json`.
  `ALLOWED_LINES` may grow, as the brief's fork table says: V2 passes a `papermoon/` line only if it is listed, with a NOTE that R29 expected none.
  Nothing else in `test_paper_engine.py` may change; a test for such a line goes into the new test file. In `states.py` it lets only `Tape`'s two fields, `_view`, `on_switched`, `on_fav_saved` and `show_notice` differ, in `anim.py` only `Static.about`.
- `plan.json`: V1, V2 and H1, H2, H3, H4 (human, after the merge, section 6).

## 2. Terms

| Term | Meaning |
| --- | --- |
| Today's look, paper look | `Settings.look` is `"now"` or `"paper"` |
| Message | what `Front` keeps of one post: name, facts, time of the post |
| Scene | the object that draws; only `ui-renderer` touches it |
| Part | what the scene shows: `dial`, `flight`, `playing`, `art`, or nothing |
| Night | a `papermoon.night.Night`: the drawn stage of one show |
| Foreign request | a request that stays today's: Boot, menus, setup, messages, shutdown, plain `Static` |
| Job | work on the `ui-prebuild` thread, in the form `prebuild.Builder` takes |
| Same show | same `collection` and `date` of the two `ShowView`s |

## 3. Delta

**Added**
- `timemachine/ui/paper.py`: `Front`, `Message`, `Screen`, `Scene`, `Job` (section 4).
- `test/test_paper_stage.py`.

**Modified**
- `timemachine/ui/app.py`: `App.__init__` (4.1), `_load_show` and `_receive` (4.8), no `_warm` in the paper look, docstring of `on_shown`.
- `timemachine/ui/states.py`: `ShowView` and `Tape` fields are filled in `_view`; `on_switched(..., saved=None)`; the save notice's
  `about` (4.6). No other line of behaviour.
- `timemachine/ui/anim.py`: `Static.about`. `timemachine/ui/screens.py`: two fields of `ShowView` (4.8), no drawing.
- `timemachine/ui/render.py`: the hold bar's seam (4.7). `push.py` only if that seam needs the same line there.
- `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/CONTEXT.md` (R27); `agents/IMPLEMENTATION.md` (change log).

**Removed**: nothing.

**The brief's facts, corrected from the code**

| The brief says | The code says |
| --- | --- |
| Every post begins a new run | A post can also wait (`_defer`), be kept while asleep, be overwritten in the one slot (`Renderer.post`), or be dropped by `_Poster` |
| Every post passes `_Poster` | `wake(request)`, `hold`, `release`, `sleep` go past it through `__getattr__`; `after` requests are made in `anim.py` |
| `render.py` is held equal to a frozen copy | Its output over the demo tour is; its source may change |
| A random show has no Dial before it | Holding Play on the Dial starts one from a Dial |
| A load of 60 s | `states.NO_AUDIO` ends a flight after 20 s. R12 says how 60 s is tested |
| OV-39: a name 6 s, a seek 1.2 s | `CAPTION_SHOWN` is 7.0, `CHIP_SHOWN` 1.5. The controller's times stay; the drawing uses `motion`'s |
| Four posts blink the Dial | True, and only for a date with no tape (`_dial_select`) |
| Each state equals its reference | S04b2 (in mid-roll) and S15 (range of years) are not states the controller can make: see R6 |

## 4. Contracts

### 4.1 Where the look is chosen (ruling 13)

`App.__init__`, and no other place: when `getattr(settings, "look", "now") == "paper"` it imports `ui/paper.py` and builds
`Front(renderer, builder, clock, venue_of, today)`; `_Poster` is then built over the `Front` instead of over the renderer, unchanged.
`venue_of(iso)` reads `App._facts.get(iso)` and returns the venue or `""`; it never asks for one. `today()` is today's date.
The Controller gets `pre_for=None, pre_ahead=None, warm_for=None` in the paper look (it handles `None` today), and `_dispatch` does
not call `_warm`. So no work for today's drawing sits in the Builder's one queue ahead of paper's. No job is queued at load.
`paper.py` imports `papermoon` at its top. Nothing else outside `papermoon/` does, except what does so today.

### 4.2 `Front`: from request to message (on `ui-app`)

- `post(request, knob=False)`, `wake(request=None)`, `sleep()`, `hold(text)`, `release()`; everything else by `__getattr__`.
- The kind is found by the request's class:

| Request | Message | `after` |
| --- | --- | --- |
| `Dial` | dial | None |
| `Travel`, `RandomTrip` | flight | None (`RandomTrip` runs on by itself as the same flight) |
| `Landing` | landing | a `Screen` "Spin" |
| `Spin` | playing | None |
| `Opening`, `Ambient` | art | Opening: a `Screen` "Ambient"; Ambient: None |
| `Closing` | closing | a `Screen` "Spin" |
| `Static` with `about` set, if the request before it was a paper one | saving | None |
| any other | none: the same object goes on to the renderer | as it is |

- A message holds the request itself, `name`, `at = clock()` and, for the Dial, the venue of 4.4. It is frozen.
- `Front` appends the message to the queue first (a `deque` with a lock), then calls `renderer.post(Screen(...), knob)`.
- A foreign request (posted, or given to `wake`), and `sleep()`, empty the queue and put one *drop* mark in it, then go on. While asleep the
  queue holds the mark, always first, plus the newest message. Only `take()` removes a mark. So the queue is short at all times.
- Whoever holds the lock only appends, takes or empties. Nothing is drawn under it.
- `Screen(scene, message, name, after)` is a frozen request with identity equality (`eq=False`). `name` is today's name (GZ-D-052). All paper
  requests are this one class, so the renderer crossfades only between paper and today's (it decides by class), and never after a hand (`knob`).

### 4.3 The run and the scene (on `ui-renderer`)

- `Screen.start(shared)` calls `scene.take(message)`, and returns a run with `rate = 30`, `length = None`, and
  `continues = isinstance(shared.get(anim.SHOWN), Screen)`. It puts nothing in `_shared`.
- `scene.take(message)` first obeys a drop mark at the head of the queue, also when its own message is no longer in it. Then it takes all
  messages up to and including this one and applies them in order: 30 Dial messages in one round are 30 turns. A message no longer in
  the queue was applied before: nothing is done, unless nothing is on (after a wake or a failure); then it is applied again.
  An `after` Screen never takes from the queue and changes nothing while a part is on.
- **Drop:** a *drop* mark, or an exception in `take` or `frame`, sets the part to nothing and cancels its jobs. An exception is raised on, so
  that the renderer's `_fail` works as today. These stay: the last Playing Night, with its rose if that was ready; the last Dial message; the
  last show's view and state (from a landing, playing, art or closing message); `scene.picture` and `scene.night`.
- **With nothing on** (start, drop, failure), what a message draws. "Playing at once" is Playing of its view with the kept Night if it is
  `same_stage`, else one made live, `t0 = up = now` and the lamp where the state wants it:
  - dial: a new Dialer at its date, no turn and no blink. Flight: no street. Landing: a Trip without a street that lands as soon as it can (4.5).
  - playing, closing: Playing at once. Art: Playing at once until the rose is there (4.6).
  - saving: first the screen of the last message that was not a saving one, by this list, then the notice on it.
  - an `after` Screen: Playing at once from the last show's view. If that raises too, it has no `after`: the last picture stays, as today.
- `run.frame(i)` reads the clock itself; `i` serves only to end and to count (4.10). It returns `Frame(None, packed=core.to565(picture))` and
  sets `scene.picture`, the float picture, and `scene.night`, the Night on show: on the Dial the Dialer's current one, in a flight the Trip's.
- When a picture will not change any more, the run sets its own `length = i + 1`. The renderer then stops asking.
- With `after` set (Landing, Opening, Closing), the run sets its `length` the same way in the picture where the move ends. The renderer then begins
  `after`, whose name ("Spin", "Ambient") `HEALTH_SCENES` and the guard read. If a later message took over during the move, the scene moves on in its run.
- All moments are seconds of the renderer's clock. The scene has these attributes, which tests may set back:
  `t0` (the show's start for the record and weather), `up` (when Playing came up, for the sign and the song's pages).

### 4.4 The Dial (ruling 3)

- **New Dialer:** when the part is not dial. `Dialer(Posted(view, days, counts), date)`, then `hot` from the message, `dir` from `direction`.
  If the part was playing or art, a knob opened the Dial: the Dialer is the Dial job's, or the same made live, `Dialer(Posted(the playing show's
  view, days, counts), its date)` with the last Dial message's days and counts, empty if none. The message is then applied by the two rules
  below, so its own facts go in by `s.take` before the `turn`. In every other case it starts at the message's date, without a turn.
- **Another date:** `s.take(view, days, counts)`, then one `turn(date, hot)`.
- **The same date:** never `turn`. If the facts are equal, nothing. `hot` changes only when the message has one.
  A changed heart alone: `st.v = replace(st.v, kept=...)`. Any other fact: `s.take(...)`, `new = d._state(date)`, `d.now = new`; `d.old = new`
  if `old` was the old `now`; `d.face = new["st"]` if `face` was the old one's. A trial differed in 0 pixels from a Dialer that knew it from the start.
- **View:** `adapter.view(show, band name, kind=None)`. `counts` is `combined` if that is not None, else `year_counts`. With `combined` the
  band's line is "All bands", and an empty collection becomes code `TimeMachine`.
- **Venue at once:** an unsettled post has no venue: `Front` puts in `venue_of(iso)` if the date has a show. Else the settled post brings it, as today.
- **Small moon:** `now=` a Night of the playing show when `now_playing` is another show than the Dial's. One shallow copy is
  kept per song view, because `papermoon` keys what it kept by the object.
- **Words:** `label` "Today in history" when `top_left` is set. `hint`: `say_over=("Turn MONTH, DAY and YEAR", "Press SELECT to play")`.
- **Blink:** a message with `flash_off` true, and no blink begun in the 0.45 s before its `at`: one `blink()`. The other three posts do nothing.
- **Time:** `frame(dt)` with `dt = (now - last) * 20`; 0 for the first picture. The Dial's run never ends (the moon turns).

### 4.5 The flight and the landing (ruling 4)

- **Start:** `Trip(Night(view), today's year, days, counts, label)`. `days` and `counts` are those of the Dial on show when the flight
  message comes, also for a random show; with no Dial, none, and there is no street. `label` is "Random show" for `RandomTrip`, else None.
  A second flight message of the same show changes nothing; of another show it starts a new flight, without a street.
- **Stage job:** 0.45 s after the start, or at the landing message if that is sooner: `Trip.prepare` for the Trip's Night.
- **Landing message:** the full view is known. If it is not `same_stage` as the Trip's, the first job is cancelled and a second makes a
  new Night for the full view and prepares it. (Taking pieces over from the first saves 3 of 17 ms, so it is not done.)
- **Down:** when the job is finished, `land = max(24, frames since the start)`, once. If the job failed, or is not finished 5 s after the
  landing message, the same, and the pieces are drawn live. `trip.st` gets the new Night at the first picture with `i >= land`.
- **Hand-over:** at `trip.length(land)` the part becomes playing with the Trip's Night. `t0` is the start of the flight, so the record and
  the weather go on; `up` is the hand-over. The lamp is on.
- **While landing:** a playing message of the same show, playing and without a seek, only gives its view. Paused, stopped, ended or
  with a seek it cuts to Playing at once.
- **Any other message** (Dial, saving, art, foreign, a landing or a playing message of another show) ends the flight and its job. A Dial message then
  builds a new Dialer (4.4), a saving one cuts to Playing with the lamp on (4.6), the others draw as with nothing on (4.3).
- **A tour's next show** from Playing, Paused or the art is a flight without a street, then a landing. From the art, closing and flight
  come in one round: the flight wins. Only a quiet tour load (behind the Dial, a menu or a notice) has no flight: on the Dial just the
  small moon changes; if the box is back on Playing or the art by then, the new show comes by the rule for a new stage in 4.6.

### 4.6 Playing, saving and the art (rulings 5, 7, 8)

**Playing.** `playing(night, t, turn, flip, page=, notice=, lamp=, foot=, frac=, n=, kept=)`:

| State (first that fits) | Lamp | Notice | Song line | Strip |
| --- | --- | --- | --- | --- |
| saving | as it was | see below | the hint | as it was |
| seek | as the state's | "+30 sec", "-15 sec" | "12:41 of 18:02" (without a length: the place alone) | the place asked for |
| paused | 0.38 | "Paused" | the song | stands |
| stopped | 0 | "Stopped" | "PLAY starts over" | `n=1, frac=0` |
| ended | 0 | "The end" | "PLAY to hear it again" | `n=N, frac=1` |
| offline | 1 | "Offline. Waiting." | the song | stands |
| playing | 1 | none: `motion.sign(now - up, len(night.turns))` | `motion.page` since the song began | follows |

- The lamp goes by `motion.lamp(was, want, s)` from what it is now. A notice turns in by `motion.notice(s)` from when its text changed.
  On resume the notice goes at once and the lamp rises.
- **Clocks:** `t = now - t0`. When the state leaves "play", `t` stands; on resume `t0` moves on by the time it stood. Posts never touch
  `t0` or `up`. After a Dial `t0 = up = now` and the lamp is where the state wants it, as with nothing on (4.3).
- **Still:** when the state is not "play" and the lamp and the notice have settled, the run ends (4.3). Nothing is drawn or sent until the
  next message. An equal message then sends no new picture either: the kept one is returned once and the run ends.
- **Stage:** `adapter.stage(view, night)`: a new song, place, progress or heart never makes a new Night.
- **New stage while Playing or the rose is on** (other show, as after a quiet tour load; speaker, `saved`, `kind`): a job makes and prepares
  the Night. Until it is finished, 1 s at most, what is on is drawn on. Then the new one takes over; for another show `t0 = up = now`. With no old one it is drawn live.

**Saving.** `anim.Static` gets `about: object = field(default=None, compare=False, repr=False)`. `Controller.on_fav_saved` sets it, through `show_notice`,
to `"failed"` or to the hint's sentence (`""` if there is none). Today's look does not read it.
- `Front.hold("HOLD: SAVE SHOW")` asks for a job `favorites.prepare(scene.night)`, if there is one, then calls the renderer. It reads nothing else of the scene.
- In a flight, a landing, a closing or the art a saving message first cuts to Playing of that show, with the lamp on. `s` counts from the message's `at`.
- A saving message on Playing: `favorites.saving_playing(night, s, t, small=hint, ...)`; on the Dial: `favorites.saving(st, s, draw)` where `draw` calls
  `dialer.frame(dt, date=, kept=, heart_r=, say_over=(ADDED, hint))`, with `dt` only in the first call of a picture and 0 after it. From 2.0 s on the heart is kept.
- **Mask not ready:** the mask is never cut on `ui-renderer`. As long as `"postmark"` is not on the Night's shelf, the notice and the hint show
  without the mark, and the heart from `favorites.HOME` on. A mask that comes while `s < FLY` is used from then on.
- **Failed:** `notice="Couldn't add it"` on Playing, `say_over=("Couldn't add it", "")` on the Dial, for as long as the controller shows it.
- **The screen since left:** `on_fav_saved` returns early, as today. From a menu, the notice is today's, because the last request is foreign.
  The notice ends when the controller posts Dial or Playing again, as today.

**Art.** The rose only: `rose.Rose`, whatever scene the controller names.
- **Jobs**, in this order, asked for 1.2 s after Playing starts if the state is "play": the Dial for the playing show (its first
  picture), then the rose with `draw(6.0)`. They belong to the show; another show or a drop cancels them.
- **An `Opening` message** opens. If the rose is ready: `record.through(night, old, first, p, MX, MY, MR, rot)` with `motion.opening(s)`, then
  `rose.draw(6.0 + s - motion.OPEN)`. `old` is the last Playing picture. If it is not ready, Playing goes on until it is, then it opens.
- **An `Ambient` message with no rose on and no opening before it** (back from a menu over the art, or from sleep) is a cut, as today: to
  `rose.draw(6.0 + s)` if this show's rose was kept, else to Playing (4.3) until the rose is ready, and then a cut to it.
- If no rose job was asked for, either message asks now. A rose job that failed leaves Playing on and is not asked for again for that show.
- **Later art messages** change the view only. `step`, `scene`, `caption` and `warm` are not used. When the song changes, `messages.caption` over
  a copy of the picture for `motion.named(s)`. The art has no progress line.
- **Closing message:** `through(night, playing(night, 0.0), last picture, p, MX, MY, MR, rot)` with `motion.closing(s)`, and `p` never more than the
  opening had reached. At `p <= 0` Playing begins with `t0 = up = now` and the lamp on, and then takes the state of the last playing message.
  If no rose is on, straight to Playing. For another show than the rose's (a quiet tour load): no move, but the rule for a new stage.
- **Other messages while the art is on** cut it as today: a Dial message starts a Dial; paused, stopped or ended go to Playing.
  A playing message during the closing gives its view and state for after it.
- **Slow guard:** the run has `watch` (the rose) only while the rose is on and drawn live, and the name "Ambient". The renderer's guard
  and `App.on_slow_scene` then work as today.

### 4.7 The hold bar (ruling 9)

- The renderer asks the request on show for `hold_bar(blend, text, frac)` with `getattr`. Without it today's code runs, line for line. This is
  the one place that asks. `blend` is the last picture (PIL) if that was not a packed one, as in a crossfade (`_packed is None`); else None.
- `Screen.hold_bar(blend, text, frac)` returns a whole packed picture: `trip.hold` with `scene.night` over `np.asarray(blend, np.float32)`, or
  without a blend over a copy of `scene.picture`; then `to565`. It is pushed as it is: neither `screens.hold_bar` nor `_over` runs on this
  way. `Screen.bar_rows = 24`.
- The renderer remembers how many rows the bar on the panel had (17 or 24) and puts that many back on `release()`, or the next frame does.
- Filling takes 0.45 s, a new post ends the bar, and `release` and `hold` meet as today. A still picture is not drawn again: the bar
  is laid over the kept one. An exception in `hold_bar` is handled as one in a frame.

### 4.8 `kind` and `saved` (ruling 6)

- `ShowView`: `kind: str = field(default="", compare=False)`, `saved: bool = field(default=False, compare=False)`, after `bands`, before `fav`. `fav` stays last.
- `Tape`: the same two at the end, after `savable`.
- `App._load_show` fills them: `kind` is the code it works out already (`tape.kind`, else `showdata.classify`), `saved` is `self._source == "the card"`.
- `Controller._view` hands both on. The Dial, Travel and RandomTrip leave them empty.
- `paper.py` gives `adapter.view` `kind=text.KIND_NAMES.get(kind) or None`: with None the `sbd` and `mtx` marks decide. Then
  `replace(view, saved=..., kept=show.fav)`.

| Load | `kind` | `saved` |
| --- | --- | --- |
| a show from the archive | the tape's own, else classified | false |
| from the card (a kept copy) | the same | true |
| late start, a tour's next, a picked tape, a favorite, a random show | the same; all pass `_load_show` | by its source |
| after a speaker switch | stays | true only if the new source is the card |
| a favorite removed while it plays | stays | stays until the next load or switch: the copy is still being read |

- Switch: `App._receive` calls `on_switched(*args, saved=self._source == "the card")`. The message itself stays as it is: older tests pin its
  six parts. When the switch worked, `on_switched` puts `saved` in `self.tape`, also when its screen was left.

### 4.9 Jobs (ruling 10)

- `Job(kind, make)` fits `prebuild.Builder.queue`: `cancelled`, `finished` (an Event), `missing()`, `build(i, ctx)`, `frames`, `view = None`, `kind`. It has `result`, `failed` and
  `cancel()`. An error is kept as `failed` (its type is logged by the Builder) and sets `finished`.
- Only the scene and `Front.hold` ask. The scene asks and looks from `frame()`, without waiting: `finished.is_set()`.
- The scene that wanted a job cancels it when it goes. A finished result nobody wants is let go with it. A failed job is late at once.

| Job | Asked for | If it is late |
| --- | --- | --- |
| stage | 0.45 s into a flight; landing; new stage | the flight goes on, at most 5 s; the old stage stays, at most 1 s |
| Dial | 1.2 s after Playing starts | a knob builds the Dialer live |
| rose | right after the Dial | Playing goes on |
| postmark | `hold("HOLD: SAVE SHOW")` | the notice without the mark |

### 4.10 Sleep, errors, speed

- `sleep()` drops the scene; a wake, with a request or without, draws as with nothing on (4.3) and is never crossfaded. Light and dark are
  the renderer's, as today. A failure in a paper run: the renderer logs it and goes to `after` or waits, as today.
- **The minute line** (for H2 and H3; today's numbers per animation are DEBUG and come only at its end). `run.frame(i)` counts, and at the
  first picture 60 s or more after the count began it logs at INFO, logger `timemachine.ui.paper`, and counts anew:
  `paper: Ambient 29.9 a second, 3 late, slowest 48 ms`: the run's name; pictures by seconds; late, the numbers `i` passed over within a run
  or a chain of continuing ones; the longest time between two pictures. A picture that ends its run as still, and a drop, end the count
  without a line. At a slower step or `--fps 20` pictures are left out by design and count as late: read the rate there.
- `paper_fps` and the steps 30, 20, 15, 10 stay build 1's. All motion goes by the clock: a slower step skips pictures and never slows a move.
- Memory: a scene holds at most four Nights of its own (part, new stage, last Playing, small moon). `papermoon`'s shelves keep their sizes.

## 5. Requirements

Each is proven by at least one `test_r<n>_...` in `test/test_paper_stage.py`, with a fake clock, no network, and the steps of
`Stepped(push.PaperRenderer, 90)`, unless it says another way. "Reference" is the tolerance of `ui_samples.compare`, read from the panel.

- **R1 Today's look is the same (goal, ruling 13).** A subprocess that builds the App with `look` "now" and plays a show has none of
  `timemachine.ui.paper`, `.push`, `.papermoon` in `sys.modules`. For one script of inputs the Controller posts equal requests in both looks: the
  same class, name and fields in the same order, and for a `Static` the same bytes from `draw()`. *Also:* all older tests pass unedited (V1).
- **R2 Names and health mark (ruling 2).** Every message of the table in 4.2 reaches `on_shown` and `stats()` with today's name. With `look: paper` the healthy-start
  mark is written after the first picture of the Dial or Playing, as today (`App._frames` counts by name); Boot reaches `on_shown` as the same object.
- **R3 No message is lost (rulings 1, 3, 4).** 30 Dials posted before one round are 30 turns. `Landing` and `Spin` in one round land the
  flight. A Dial after a menu in one round starts new. 10,000 posts while asleep leave the drop mark and one message. With real threads and
  the panel held by an event, the last date posted is the one shown.
- **R4 The queue is the only shared thing (ruling 13).** But for the one reference `scene.night`, read by `hold`, `Front` never touches the scene: a
  scene whose `frame` runs on another thread than the posts gives the same last picture. `_shared` has no new key.
- **R5 Dial turns (ruling 3).** 30 clicks in a second: 30 turns, one flip of the moon's face, at the end. A second post of the date moves nothing:
  the pictures are the same as without it. Opened by a knob from Playing it starts at the playing date, also after a random
  show with no Dial before it; then the posted days and counts are the ones drawn.
- **R6 Dial states (ruling 3).** From a posted `Dial` to the panel, each equals its reference: S04a, S04b (`direction=-1`), S04c, S04d, S04e, S04f, S04g,
  S04h, S25b, S25c, M17, S25g2, M16, S25i, M19. A state the app has no facts for is compared with `papermoon`'s own drawing of the app's
  view and listed in REPORT.md. S04b2 and S15 are left out for the reason in section 3.
- **R7 Venue (ruling 3).** Known: on the first post. Two seconds late: it appears, no turn, and all else in the picture is as if it had been there.
  The Controller's requests are unchanged. `venue_of` asks for nothing.
- **R8 Blink and empty dates (ruling 3).** Select on a date with no tape: one `blink()` for the four posts, a second Select a second one. "No
  show this date", "No shows in 2001".
- **R9 All bands, hints, Today in history, small moon (ruling 3).** `combined` gives the hills; the three texts show and go; the small moon is
  there only while another show plays or is paused, and follows its record.
- **R10 Dial and back (rulings 3, 5).** After 30 s without a touch Playing comes back, without a flight or a new Night.
- **R11 Flight and landing (ruling 4).** Loads of 0.2, 1.3 and 5 s: one Trip each, no cut: the last landing picture and the first of Playing differ
  by no more than two neighbouring pictures of Playing do. At least 24 + 41 frames of 1/20 s. The street is there after a Dial (random too), and not otherwise.
- **R12 Long load (rulings 1, 4).** `Front` and renderer alone: a landing after 60 s lands the same Trip. With the Controller: "Couldn't play" after 20 s, as today.
- **R13 Things in the way (ruling 4).** Stop, and a knob, in flight: the next picture is no longer the flight, and the job is cancelled. A second
  show in flight; "No Wi-Fi" and back; "Couldn't play"; a random show; a favorite of another band; with TOUR MODE on the end of a show in
  Playing and in the art (closing and flight in one round): a flight without a street; a quiet tour load behind the Dial and behind a menu: no
  flight. Each ends on the right screen with the right show.
- **R14 Stage late or failing (ruling 4).** A `prepare` that takes 2 s after the sound holds the landing back 2 s, with the flight going on. One that
  raises, and one that never ends (5 s), land with pictures drawn live. The final picture is the same in all cases.
- **R15 Playing states (ruling 5).** Each equals its reference: S06a to S06f, S07a to S07c, S25a, S25g3, S25g, M15, M20 to M23. The tests may set
  `scene.t0` and `scene.up`. The rule for missing facts is R6's. Seek goes before paused, paused before offline.
- **R16 Still (ruling 5).** Paused, stopped, ended: after the lamp and the notice have settled no picture is drawn or sent for 60 s, and `step()` has
  nothing due. Resume: the lamp rises and the record goes on from its angle.
- **R17 One stage (ruling 5).** 1,000 progress posts and a skip burst make no Night. Record, sign and weather do not jump at any of them.
- **R18 `kind` and `saved` (ruling 6).** Each row of the table in 4.8, through `_load_show` and `on_switched`. Unknown: `""` and false, and the
  sign has no such line. `ShowView`'s last field is `fav`.
- **R19 Saving (ruling 7).** From Playing and from the Dial: hold, postmark, heart at 2.0 s, for each of the four hints. A failure. Hold let go early:
  no notice, the job is let go. Mask late: no mark, and `postmark_mask` never runs on `ui-renderer`. From a menu or a screen since left:
  as today. During a landing: Playing with the notice. The posted `Static` equals today's as R1 says.
- **R20 The rose (ruling 8).** Opens after `ambient_delay_s`; not with `visuals` off. A new song's name shows and goes. Each control closes it and does
  its work. Pause and end close it. Closed while opening, it goes back from there. Not ready, or its job failed: Playing goes on. A menu opened
  over it and closed: the rose at once, no record. Too slow: the guard turns it off, as today. None of today's scenes is made.
- **R21 Hold bar (ruling 9).** Over a moving and a still paper picture, and in a crossfade: 24 rows, full after 0.45 s. S06g-hold, S25j, M18 equal
  their references. After `release` all rows are as without the bar. Over a menu in the paper look, and in today's look, today's 17 rows.
- **R22 Made ahead (ruling 10).** Each job of 4.9 is asked for at its moment and runs on `ui-prebuild`, never on `ui-renderer`. Unwanted ones are
  cancelled. With a Builder that never finishes, every control still changes the picture in the next round.
- **R23 Crossfades (ruling 11).** Paper to paper: never a blend. Paper to a menu and back: a blend, and none when `knob` is true.
- **R24 Speed (ruling 12).** Not a limit in a test. T9 measures on the Mac Dial, flight, Playing, the rose and each job, and writes it in
  REPORT.md. At 20 frames a second a flight takes as long as at 30. *Proven by H2 on the box.*
- **R25 Sleep, wake, errors.** Sleep in each part, posts while asleep or none, and wake with a request and without: the right screen by 4.3, no
  crossfade, a Dial without a turn, Playing with new `t0` and `up`, the art as a cut. A `frame` that raises: the next message draws again;
  raised in a landing, an opening or a closing, `after` draws Playing of that show.
- **R26 Memory.** 500 shows through Dial, flight and Playing: at most four Nights alive in the scene; no shelf or `lru_cache` of `papermoon` over its size.
- **R27 Docs.** `docs/UI.md`: "The paper look" (who does what, the table of 4.2, 4.9, the names rule) and the stale places at lines 17-18, 30-55, 68,
  589-600, 627-641, 688-699, 973-1005, 1064-1071 ("No request calls it yet"), 1099-1112. `docs/ARCHITECTURE.md` 31, 66, 73, 221, 225, 227-229.
  `docs/CODEMAP.md` 6, 41, 62, 69, 125, 142-147, 194-199. `docs/CONTEXT.md` 36 (30 s, not 20), 64, 76. Decision lines GZ-D-047 to 051 and the `look` and
  `paper_fps` rows stay; new decisions start at GZ-D-057. The test reads that `docs/UI.md` names `ui/paper.py` and no longer says "No request calls it yet".
- **R28 Time of the tests.** `test/test_paper_stage.py` alone takes at most 60 s. *Proven by V1, not by a test.*
- **R29 Untouched (work list of the brief).** `papermoon/` is as delivered: `ALLOWED_LINES` of `test_paper_engine.py` is unchanged. *Proven by V2 and the
  older `test_r20_each_module_is_the_delivered_one`.*
- **R30 The minute line (brief, Validation: H2 and H3).** With the fake clock, 3 minutes of the rose log 3 lines at INFO in the form of 4.10; with pictures
  held back, the rate and the late count are the ones the test made. None over a still picture, asleep, or in today's look.

## 6. Human checks (after the merge)

As the brief's table and text, on unit 1 (`tm1.local`) only. H1: it looks like what was passed in Vesper's test. H2, archive.org by jack, 10 minutes of
dialing and an hour of the rose: no skipped sound, 29 a second or more, under 80 C, memory stops growing. H3: 10 minutes with a Sonos room,
the song's name keeps up. H4: `ui_look.py now`, then `paper`. REPORT.md and the pinned plan hold the commands. The one that shows late pictures,
pictures a second, temperature and memory once a minute, on the box, until Ctrl+C (`sudo` before `journalctl` if no line comes after two minutes of motion):

    while sleep 60; do journalctl -u timemachine --since=-70s -o cat --no-pager | grep ' paper: ' | tail -n 1; vcgencmd measure_temp; grep VmRSS /proc/$(systemctl show -p MainPID --value timemachine)/status; done

**Risk.** No secrets, no network, no change to stored data: `kind` and `saved` live in memory only. Text in a view (song, venue) goes to
the same drawing code that has read it since build 1. The one real risk is a paper box that shows nothing: `ui_look.py now` brings today's
look back, and `stable` does not move before H1 to H4.

## 7. Out of scope (each absent from the diff)

- Any change under `timemachine/ui/papermoon/`, `tools/papermoon/`, `test/reference/`, `plans/paper-engine/`. Any older test file.
- Drawing in `menus.py`, `screens.py`, `scenes.py`, `records.py`, `overlay.py`: of these only `screens.py` changes, by the two fields of `ShowView`.
- Menus, messages, boot, setup, shutdown in the paper look; scenes other than the rose; what comes after a song in the art.
- `tools/ui_demo.py`, `tools/ui_look.py`, `settings.py`: no change. The default look stays `"now"`. Any new timer, control, text or request of the Controller.

## 8. Defaults taken

The brief asks for no questions. Each of these is the way that changes less; the approval card lists them.

- **B1** Random favorite: the flight says "Random show" for it too. The request does not tell them apart, and the brief keeps requests as they are.
- **B2** With several bands loaded the Dial's band line says "All bands" (OV 5.1), and an empty date there uses the look of `TimeMachine`.
- **B3** A tour's next show from Playing, Paused or the art is a flight without a street. Only one loaded quietly behind the Dial, a menu or a notice has none.
- **B4** The landing waits for its stage for at most 5 s after the sound, then lands drawn live.
- **B5** If the postmark is not ready, the notice comes without it. It is not waited for.
- **B6** If the rose is not ready, Playing stays until it is.
- **B7** Coming back to Playing from the Dial, a menu or sleep, the record starts from its first angle; the sign from its first line.
- **B8** When only the speaker or the kept copy changes, the old sign stays for up to 1 s until the new one is made.
- **B9** The controller's times stay where OV has others: a seek shows 1.5 s, the Dial goes back after 30 s, no sound ends a flight after 20 s.
- **B10** The rose has no progress line; nor has the design.
- **B11** After removing a favorite that plays from the card, "saved" stays on the sign until the next load or speaker switch.
- **B12** In the paper look the program writes one log line for each minute of moving pictures, for H2 and H3. Today's look writes none.
