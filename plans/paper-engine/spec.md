---
brief: plans/paper-engine/BRIEF.md
briefSha256: c8355ecff4ea3886a21e1b2a872f8597e58970fb5416237748e3609530eba17d
validationSha256: 80a23333cba59c56b3ab4c0dcb07b95a4d56ead04c66857640855d3b008b1772
---

# Spec: paper-engine

size: standard
build-type: feature
release: timemachine/ui/
release: timemachine/fonts/
release: plans/paper-engine/design/
release: setup.py
release: tools/papermoon/
release: tools/ui_look.py
release: tools/ui_demo.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_paper_engine.py
Close limit: expected to exceed; Close cites the validator's run (R5).

## 1. TLDR

- The Paper Moon drawing code, fonts, tools and reference pictures move into the app as delivered. No screen uses them yet.
- `"look": "paper"` in `ui.json` picks a second renderer class, `PaperRenderer`, in a new module `ui/push.py`. Without it
  that module is never imported, and today's `Renderer` sends the same bytes in the same order on its one thread.
- `PaperRenderer` runs today's drawing code against a canvas in memory instead of the panel. The canvas always holds one
  whole RGB565 picture, so each frame ends as the same panel picture as today. A second thread, `ui-push`, sends it.
- `ui-push` alone owns the panel, the light and the resend. What a push did comes back to `ui-renderer` as a result.
- `Frame` gets `packed`, a finished RGB565 picture, sent bit for bit in both ways.
- The brief leaves no behaviour-level choice open, so there is no memo. Two small points are in section 8.

`validation/` (pinned above): V1, V2 (agent-run, `target_free`, both fail at 23cd9d8 with their signature), H1-H3.
- V1: all of `test/` from JUnit XML, in 3 parallel groups, then the files with tight limits, then the new file alone: a passing
  `test_r<n>_` for R1-R25 and R27, R28's 30 s, at least 8016 older tests, no failure, skip or network.
  `timeout_s` 720 (118, 122, 126 s at the base).
- V2: only the 123 pictures are new under `test/reference/`, as delivered; older tests and pictures, the design folder, R2's frozen
  copy and section 7 are untouched, against the merge base with `origin/main`. `timeout_s` 30 (0.3 s).
- Planted passes, both `base-output`: V1 `v1-base-cases.json` with `v1-planted-additions.json`, V2 `v2-planted-pass.json`.

## 2. Terms

| Term | Meaning |
| --- | --- |
| Today's look, paper look | `Settings.look` is `"now"` or `"paper"` |
| Canvas | the (128, 160) RGB565 picture `ui-renderer` composes into; it never touches the panel |
| Place | room for one finished picture between the two threads |
| In hand | the picture `ui-push` is sending now, up to the end of its `on_shown` |
| Result | what `ui-push` reports about one sent frame |

## 3. Delta

**Added**
- `timemachine/ui/push.py`: `Pusher`, `PaperRenderer`, `prepare`, `freeze_memory`.
- `timemachine/ui/papermoon/` (29 modules, from `design/papermoon/`).
- `timemachine/fonts/`: `SofiaSansCondensed-Bold.ttf`, `SofiaSansCondensed-850.ttf`, `PaperMoonCut-Regular.ttf`,
  `PaperMoonCut-Black.ttf`, `SpecialGothicExpandedOne.ttf`, `SpecialGothicCondensedOne.ttf`; in `licenses/`:
  `SofiaSansCondensed-OFL.txt`, `PaperMoonCut-OFL.txt`, `SpecialGothicExpandedOne-OFL.txt`, `SpecialGothicCondensedOne-OFL.txt`.
- `tools/papermoon/`: `samples.py`, `strips.py`, `render.py`, `check.py`, `soak.py`, `bench.py`, `panel.py`, and `data/`
  with its 5 files: `bands.json`, `qr.json`, `shows.json`, `songs.json`, `venues.json`.
- `tools/ui_look.py`.
- `test/test_paper_engine.py`, `test/reference/papermoon/screens/` (111), `test/reference/papermoon/anim/` (12),
  `test/fixtures/paper_engine/render_23cd9d8.py` (today's `render.py`, byte for byte, for R2).
- `plans/paper-engine/design/`, committed as delivered.

**Modified**
- `timemachine/ui/render.py`: the seams of section 4.4, `packed` frames, docstring. No change of behaviour for today's frames.
- `timemachine/ui/anim.py`: `Frame.packed`; `image` may be None when `packed` is given.
- `timemachine/ui/display.py`: docstring only (which thread may call it).
- `timemachine/ui/settings.py`: `look`, `paper_fps`, the band field `gel`, `save`.
- `timemachine/ui/app.py`: `main`, and the place in `_load` just before the `loaded` post.
- `timemachine/ui/__init__.py`: the docstring names `push` and `papermoon`.
- `setup.py`; `tools/ui_demo.py` (`--look`); `test/test_artists_fixes.py` (R26).
- `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/CONTEXT.md`, `docs/DEPENDENCIES.md`, `agents/IMPLEMENTATION.md`.

**Removed**: nothing.

## 4. Contracts

### 4.1 Settings (`ui.json`)

| Key | Valid | Otherwise | `Settings` |
| --- | --- | --- | --- |
| `look` | the exact text `paper` | today's look; one log line unless missing or `now` | `look: str = "now"` |
| `paper_fps` | whole number 1 to 30, not a boolean | 30, one log line unless missing | `paper_fps: int = 30` |
| `bands.<id>.gel` | 7 colors, each 3 whole numbers 0 to 255 | the field is dropped whole, as the others are | in `bands` |

`look` and `paper_fps` are not in `SETTING_KEYS`. `save` takes both lines, as raw values, from the file as it is on disk at
that moment: there, they stay; not there, they are not written. If the file is missing, those of `settings.file` stay. So a
running app neither writes them by itself nor undoes what `ui_look.py --no-restart` wrote.

### 4.2 `anim.Frame`

`Frame(image, push=WHOLE, ready=None, panel=None, packed=None)`. `packed` is an unsigned 16-bit array of (128, 160) in
landscape rows, any byte order, as `core.to565` returns it. With `packed`, `image` may be None: the renderer makes the Pillow
picture when something needs it, with the levels of `display._unpack565` (the same formula as `core.from565`, so nothing
imports `papermoon`). A wrong shape or type raises `ValueError`, handled as any drawing error. The renderer keeps a copy, so
a run may draw into the same array again.

### 4.3 `ui/push.py`

```python
class Pusher:                      # the thread "ui-push"; one Condition, never held during a Display call or a callback
    def __init__(self, display, clock, on_result, on_shown)
    def start(self); def finish(self); def join(self, timeout) -> bool
    def send(self, pixels, light=None, show=None, meta=None, instead=None)
                                   # hand over one whole picture; waits, at most SEND_WAIT.
                                   # `instead`: tried at once when the panel refuses `pixels` (R10)
    def fade(self, to, seconds); def drop_resend(self)
    def reached(self) -> bool      # has a picture reached the panel; until one has, waits for what is on its way
    def round(self) -> float|None  # one round of work; the thread's loop, or the caller while not started
class PaperRenderer(Renderer):     # same constructor and public methods; fps_cap here is `paper_fps`
def prepare(settings)              # switch interval 0.0005 and looks.set_own(settings.bands)
def freeze_memory()                # gc.collect(); gc.freeze()
```

`SEND_WAIT = 1.0` s. It stays below the 2.0 s of `stop()`, and is far above a push (11 ms).

### 4.4 Seams in `render.py` (today's values are the defaults)

| Seam | Today | `PaperRenderer` |
| --- | --- | --- |
| `STEPS`, `DOWN`, `UP`, `FASTEST` (class attributes) | `TIERS`, `SLOW_DOWN`, `SPEED_UP`, 20 | (30, 20, 15, 10), (None, .031, .045, .060), (None, .026, .038, .052), 30 |
| `_Tiers(down, up)`, `add(started, ended, cost=None)` | cost is `ended - started` | cost is given |
| `_frame_out(run, ok, whole, started, drawn, ended, n)`: the tail of `_draw` | `_after_push`, `_measure`, `on_shown` | sends the canvas with the frame's data |
| `_pushed(ok)` | light up after a whole picture | sends the canvas (blend, hold bar, Screen trouble) |
| `_panel_has_picture()`, asked last in `_fades` and in `_fail` | `_drawn` | `Pusher.reached()` |
| `_publish(name, numbers)` | the current numbers | the numbers the frame belonged to |

The names `TIERS`, `SLOW_DOWN` and `SPEED_UP` and every private name that tests use stay. `render.py` uses no new name of
`threading`, so tests that replace `render.threading` or `_lock` hold as they are.

### 4.5 The two threads

```mermaid
sequenceDiagram
    participant A as any thread
    participant R as ui-renderer
    participant P as ui-push
    participant D as Display
    A->>R: post, hold, sleep, wake
    R->>R: draw frame n into the canvas
    R->>P: send(copy, light, show, meta), waits while a picture is on its way (at most 1.0 s)
    R->>R: draw frame n+1 meanwhile
    P->>D: push the whole picture
    P->>D: fade, if the light waited for this picture
    P->>A: on_shown(request), once per request
    P->>R: result into the inbox, then wake
    P->>D: tick
    R->>R: next round: count the result (stats, tier, guard)
    A->>R: stop: the frame in hand is finished and sent
    R->>P: finish: send what is in the place, then end
```

| State | Owner | Rule |
| --- | --- | --- |
| Requests, runs, crossfade, hold bar, canvas, `_drawn` | `ui-renderer` | `_drawn` means "the canvas holds a whole picture"; nothing asks it about the panel |
| Panel, light, resend, "a picture has reached the panel" | `ui-push` | one owner, so an old success can never cancel a newer failure |
| `on_shown` once per request | `ui-push` | a mark that travels with the request's own frames |
| Stats, tiers, slow-scene guard | `ui-renderer` | changed only from results, in order, at the start of a round |

**No deadlock.** `ui-renderer` waits for `ui-push` only in `send` and `reached`, holds no lock there, and each wait ends after
1.0 s. `ui-push` never waits for `ui-renderer` and never takes its lock: a result is an append and an event. `stop()` joins
with its timeout and joins nothing when called on one of the two threads.

## 5. Requirements

All tests are in `test/test_paper_engine.py` unless a line says otherwise, and are named `test_r<n>_...`. "Stepped" means
without `start()`: `send` then does the round of `ui-push` at once on the calling thread, with the fake clock.

### The two ways of sending

- **R1 One choice, made once (rulings 2, 3).** `app.main` makes `PaperRenderer(display, time.monotonic, settings.paper_fps, ...)`
  with look paper, and otherwise today's call to `Renderer`, unchanged. `ui.push` is imported only inside the paper branch.
  `ui_demo.py` makes the same choice from `--look`. With today's look no thread `ui-push` exists and neither `ui.push` nor
  `ui.papermoon` is in `sys.modules`.
  *Tests:* `main` with fakes for both looks; a subprocess that runs today's look and lists modules and threads.
- **R2 Today's bytes and boxes (ruling 3).** The tour of `ui_demo.build_tour`, stepped on a fake clock, sends the same
  `_block` calls (box and bytes) in the same order through `render.py` as through the frozen copy of 23cd9d8.
  *Tests:* both streams are made in one run on one machine, in both rotations, and compared call by call (over 400 calls);
  the copy's git blob id is that of `23cd9d8:timemachine/ui/render.py`. A light trace is compared too.
- **R3 Every picture goes out whole, and it is today's picture (ruling 4).** In the paper look every push to the `Display`
  covers 160x128. The picture is the canvas after today's own code has composed into it.
  *Tests:* for Pillow WHOLE, ROWS and boxes, a function as image, `ready` boxes, `panel` bytes and `packed`: the final
  panel memory equals today's bit for bit, with and without a hold bar, after release, and at each blend of a crossfade.
- **R4 One place, one wait (ruling 4).** `send` waits while a picture is in the place or in hand. If that lasts 1.0 s, the new
  picture takes the place instead of an older one there, and drawing goes on. The newest picture is never lost. A replaced
  picture's `on_shown` mark passes on only to a picture of the same request. Nothing else queues.
  *Tests:* a panel held by an event: frame n+1 is drawn while n is in hand, n+2 is not begun; after the wait the newest
  picture goes out when the panel comes back, and no older one after it.
- **R5 Only `ui-push` calls the `Display` after `start()` (ruling 4).** This covers pushes, `fade` and `tick`.
  *Tests:* a `Display` that records the thread of every call, over posts, hold, sleep, wake, a failing push and stop.
- **R6 Results come later, and count where they belong (ruling 4).** A frame carries its request, its numbers object, frame
  number and times. A result of a push that went through adds to those numbers and publishes them. It feeds tier and guard
  only while its request is still the one shown and the box is awake. A frame drawn asleep is not counted.
  *Tests:* `stats()` does not count a frame in hand and counts it afterwards; a result that arrives after the next request
  began adds to the old name and leaves the new tier alone; failed pushes are not counted.
- **R7 Resend (ruling 4).** After a failed push `ui-push` sends the newest picture it was given again, 1 s later and then once
  a second, until one goes through or a newer picture is sent instead. Dark ends it.
  *Tests:* a push that fails once; one that fails for 5 s with a still picture (5 or 6 tries) and with a running one; hold,
  release and a new request during the failure; no try once dark.
- **R8 The light follows the picture (ruling 4).** `ui-push` holds one wish for the light, and the newest replaces the older.
  A fade up for a first picture or a wake starts only after that picture or a later one has reached the panel. A fade out starts
  after the pictures given before it have been tried. A sleep that arrives while the wake picture is in hand cancels its fade up.
  *Tests:* first picture, sleep and wake, wake whose picture fails twice, sleep during the wake's push, wake during the
  fade out: the order of panel and light calls, and the last light value.
- **R9 `on_shown` after the push (ruling 4).** It is called on `ui-push`, once per request, when the first of the request's own
  frames has reached the panel: not for a blend, a hold bar, a resend or a frame drawn asleep, as today. A callback that
  raises is logged.
  *Tests:* a held push gives no call until it is let go; one call for a running request; posting the same object twice gives two.
- **R10 A drawing error (ruling 4).** The request is dropped as today. If no picture has reached the panel yet, `reached`
  first waits for the one in hand, at most 1.0 s. Then either that picture stays, or `Screen trouble` is sent, with
  today's grey picture as its `instead`. If the panel refuses the notice, `ui-push` sends the grey at once, in the same round.
  Grey that goes through counts as a picture on the panel: the light comes up and nothing is sent again. If both are refused,
  both are tried again each second, the notice first. If the notice cannot be drawn, the grey is sent alone.
  *Tests:* a second request that fails while the first picture is in hand, with a push that then succeeds, and one that fails;
  a panel that refuses only the notice; one that refuses both and later takes the notice; a notice that cannot be drawn. In
  the last three the order of pushes, the final panel and the light are those of today's `Renderer`.
- **R11 `ShutDown` ends dark (ruling 4).** The fade out comes after the last frame's push has been tried, also when that push
  fails or the request cannot be drawn, and the light ends at 0.
  *Tests:* these three cases, and an old fade up that is still waiting does not come back.
- **R12 `stop()` (ruling 4).** Order: `ui-renderer` finishes its frame and hands it over, its loop then calls
  `Pusher.finish()`, and `ui-push` sends what is in the place and ends. One timeout covers both joins. `True` means both
  have ended and the caller may use the `Display`. Called on either thread it returns False and both still end. A stop before
  or during `start()`, and a second stop, are safe.
  *Tests:* a stop with a push in hand (the last picture is on the panel); from `on_shown`; before `start`; twice.
- **R13 A stuck panel and an error on `ui-push` (ruling 4).** With a push that never returns, `post` returns at once, the
  renderer goes on at about one round a second, and `stop(timeout)` returns False within the timeout plus 0.2 s. An
  exception from a `Display` call or a callback is logged with its traceback. An exception from a push counts as a failed
  push. One from `fade` or `tick` pauses the light for 1 s. The thread goes on.
  *Tests:* a push held by an event; a `Display` whose `push`, `fade` or `tick` raises once and later works.

### Pictures, speed and settings

- **R14 `packed` frames (ruling 5).** Without a hold bar the panel gets exactly `packed`, in both ways of sending, whatever
  `push` says. Under a hold bar only pixels the bar changed are dithered, and every other pixel stays exactly as given.
  Release and resend send the exact rows. Crossfade blends are made from the unpacked levels and dithered; the request's
  first own frame is exact again.
  *Tests:* noise and a `core.to565` picture through both renderers: first frame, WHOLE, ROWS, boxes, hold, release, a failed
  push, a crossfade in and out; big- and little-endian arrays; an array changed after the frame; wrong shape and type.
- **R15 Rates and tiers (rulings 6, 7).** Paper steps are 30, 20, 15, 10, limited by `paper_fps`. The cost is the larger of
  draw (up to the hand-over, without the wait) and push. It goes straight down to the lowest step whose limit is passed,
  over 31, 45 and 60 ms, and up one step at or under 26, 38 and 52 ms. The windows stay 2 s and 5 s. Today's three steps
  give the same moves as before. No run is drawn faster than its own `rate`.
  *Tests:* each limit just under and just over, for draw and for push; 25 + 11 ms stays at 30; `paper_fps` 1, 12, 30;
  `fps_cap` 20 in the file changes nothing; a rate-20 run gives at most 20 a second; the slow-scene guard with both looks.
- **R16 30 a second with 25 ms draw and 11 ms push (ruling 7).** On the real clock at least 27 a second reach the panel. The same
  holds with 25 ms for each. That second run is what proves two threads: sent one after the other, 25 + 11 ms could still give
  27.8 a second, but 25 + 25 ms at most 20.
  *Tests:* both runs, 3 s each, on the started `PaperRenderer` and a real `Display` over a fake panel, with a run of rate 30 and
  the switch interval of `prepare`. No timer paces them, because timers run late in agent sessions: draw and push loop on
  `time.sleep(0)` up to a `time.monotonic` deadline, and the renderer's `_wake` is replaced by an `Event` whose timed `wait`
  loops the same way. A run under 27 is tried again, at most 3 tries in all; the best counts. The test never skips.
- **R17 Settings (rulings 2, 6).** Section 4.1. *Tests:* `paper`, `Paper`, `"paper "`, true, missing; `paper_fps` 0, 1, 30, 31, 20.5,
  true; saves with no file, with the keys, with wrong values, after a toggle, and with a line added or removed on disk
  while the app runs.
- **R18 `gel` (ruling 12).** Checked in `settings.py` without importing `papermoon`. `looks.set_own` gets the checked bands once
  at the start, paper look only. A `gel` changes nothing in today's look.
  *Tests:* good; 6 or 8 colors, 256, -1, a float, a boolean; the other fields of that band stay; `theme.band` as before.
- **R19 Switch interval and garbage collector (ruling 8).** With look paper `main` calls `push.prepare` before `app.start()`.
  `_load` calls `push.freeze_memory` once on `ui-loader`, when the archive and date model are made and just before
  `loaded` is posted. Today's look does neither.
  *Tests:* order of the calls in `main` and `_load` with `freeze_memory` replaced by a stub; the interval is still 0.5 ms after
  `short_holds`; the real `freeze_memory` only in a subprocess. A fixture puts the interval and `looks.OWN` back.

### Files, tools and docs

- **R20 The drawing code as delivered (ruling 9).** Each module equals its design file but for the `core.FONTS` line and what
  a test proves wrong, each listed in REPORT.md. It imports only itself, the standard library, numpy, Pillow and, in a function
  of `gallery.py`, `ui.artpack`.
  *Tests:* a line comparison with a written list of allowed differences; an AST walk of all imports.
- **R21 Packaging.** `setup.py` lists `timemachine.ui.papermoon` in `packages` and `package_dir`, and the 6 fonts and 4 licenses
  under the one `"timemachine"` key of `package_data`.
  *Tests:* the lists against the folders; fonts and licenses equal the design files.
- **R22 Reference pictures (ruling 11).** The 111 screens and 12 strips equal the design files. All 123 redraw within the limits of
  `ui_samples.py`, and `check.py states` finds 0 problems. Without `raqm` the test fails with `RAQM_MESSAGE`, as today's do.
  *Tests:* names and bytes; `render.py --compare` and `check.py states` as two subprocesses started side by side; the compare
  line says 123 compared, 0 differ.
- **R23 Tools (ruling 10).** Only these edits: imports of `papermoon` become `timemachine.ui.papermoon`; the `sys.path` lines
  give the repo root and the tool's own folder; `render.py` points at `test/reference/papermoon` and with `--compare` skips a
  strip (never a screen) that has no reference and says how many; `soak.py hands` stops with a message that names the
  design folder, because `hands.py` stays there; `render.py` removes its temporary HOME folder when it ends (`atexit`);
  the command lines in docstrings.
  *Tests:* a line comparison with a written list; the names and bytes in `data/` equal those in `design/tools/data/`; each tool
  runs its shortest form in a subprocess with a TMPDIR of its own; none leaves a file or folder behind, there or in the repo.
- **R24 `tools/ui_look.py` (ruling 13).** `paper` sets `look`, and `paper_fps` only with `--fps N` (1 to 30). `now` removes both and
  refuses `--fps`. Every other key and its order stay. It writes a temporary file beside it, then `os.replace`, and keeps the file's mode.
  It prints old and new `look`, then restarts with the `RESTART` line of `ui_switch.py` unless `--no-restart`. Exit 0 done, 1 written
  but not restarted, 2 nothing written (bad arguments, not a JSON object, or a file it cannot read or write).
  *Tests:* both ways, no file, other keys, broken file and list (bytes unchanged), refused restart; `RESTART` equals
  `ui_switch.RESTART`; an AST walk: standard library only.
- **R25 `ui_demo.py --look paper` (ruling 14).** It plays the same tour through `PaperRenderer` at 30, with the switch interval the app
  uses, put back at the end. The block gets one more line, `sending: two threads (ui-push)`. Without the option the block is as today.
  *Tests:* a short tour with `--no-panel` for both, and the thread list after it.
- **R26 Existing tests.** One old assertion's data changes: in `test/test_artists_fixes.py` the set of new pictures allowed beside the
  pin gets the exact 123 names under `papermoon/`, read from the design folder. The pin and every assertion stay.
  `test_wifi_packaging` is met by R21. No other old test changes; one that fails is a finding, not an edit.
  *Tests:* the full suite.
- **R27 Docs.** GZ-D-047 to GZ-D-051 are recorded, OV rulings are cited as `OV-n`. `docs/UI.md`: renderer, settings table, fonts and
  licenses, "The paper look" (what exists so far), and still exactly one python block. `docs/ARCHITECTURE.md`: thread table,
  startup, who may call the `Display`, One renderer, Frame rate, switch interval. `CODEMAP`, `CONTEXT`, `DEPENDENCIES` where stale.
  *Tests:* the existing doc tests; a test that the five decisions and the three keys are in the docs.
- **R28 Test time.** The new file stays under 30 s on the owner's Mac, with subprocesses side by side. `check.py bands` (35 s) and
  `shows` (44 s) stay out of pytest. REPORT.md gives the measured time and the size added to the repo.
  *Tests:* the validator's timing.

## 6. Human checks (owner, unit 1)

Carried from the brief as written, as the human checks H1 to H3 of `validation/plan.json`. Their exact commands, the deploy line
and the way back to `stable` go in REPORT.md.

- H1 passes when nothing looks or sounds different. H2 passes with no flicker, torn picture, skipped sound or late answer.
- H3 passes at 29 a second or more, under 80 C and `throttled=0x0`. A miss goes to build 2 and does not block the merge. H3 runs
  the design folder's own copy of the drawing code and its own model of the two threads, not `ui/push.py`; H2 tests that.

## 7. Out of scope (each absent from the diff)

- `ui/states.py`, `ui/menus.py`, `ui/screens.py`, `ui/scenes.py`, `ui/records.py`, `ui/overlay.py`, `ui/prebuild.py`.
- Any other part of `ui/app.py` than `main` and the lines before the `loaded` post in `_load`.
- `Archivary.py`, player, Sonos, updater, Wi-Fi, installer and `play.sh` outside the design folder.
- Any paper screen reachable in the app, a menu entry for the look, and paper names for `scenes` and `cues`.
- Any edit under `plans/paper-engine/design/` and to any existing reference picture or pin.
- `hands.py`, `mybox.py`, `boxcheck.py`, `fonts.py` under `tools/`. The other plan folders. The branch `steady-tests`.

## 8. Decisions beyond the brief

Route-backs. The default is built unless the owner changes it on the approval card.

- **B1 Where the memory clean-up pause falls (gap: ruling 8 says "after the first load").** `gc.collect()` stops every thread while it
  runs; its length on the box is not measured. *Recommendation and default:* just before the Dial opens, while Collecting is
  still up, so that no first turn of a knob is late. Other option: after the Dial has opened. Paper look only.
- **B2 A stuck panel (gap: "a wait has an end").** *Recommendation and default:* 1.0 s, and the newest picture goes out when the panel
  comes back. The design's model loses it. A shorter wait would let drawing run ahead of a panel that is only slow.

If the build meets one of these, it stops and reports; no default works around it:
- The tour of R2 differs from the frozen copy. The renderer is wrong, never the copy.
- A reference of R22 does not redraw. The picture is never changed.
- An old test other than R26's fails because of this build.
- R16 cannot reach 27 a second in one of its two runs on a quiet machine.
