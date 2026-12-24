# Brief: paper-engine

size: standard
build-type: feature
prompt-token-budget: 110M

Build 1 of 6 of the graphics overhaul ("Paper Moon", by Vesper, the UI designer).

## Why

The owner chose a new look for the whole new screen (`UI: gizz`) and passed it on his own box. It
draws whole pictures at 30 a second, which today's renderer cannot do: it draws and sends on one
thread, at 20 a second at most. This build brings in the design's drawing code, its fonts and its
reference pictures, and gives the renderer a second way to send. **Nothing changes on the screen**:
no screen of the new look is shown yet, and a box without the new switch runs exactly as today.

## The design package (source of truth)

`plans/paper-engine/design/`, copied in by the owner before the build. Read in this order:
`README.md`, `SPEC-OVERHAUL.md` (rulings OV-1 to OV-54; sections 8 and 9 matter most here),
`BUILD-ORDER.md` (Build 1), `COSTS.md`. `papermoon/` is the drawing code, `tools/` its tools,
`fonts/`, `reference/screens/` (111 pictures), `reference/anim/` (12 of 56 strips, on purpose).
`tools/hands.py` is a stand-in for the app: read it beside `states.py`, never ship it. Where the
package and this brief differ, this brief wins; where the spec's text and its code differ, the code.

Checked against main on 2026-12-23: every reference picture redraws with no difference (Python
3.13, Pillow 13, numpy 2.5), `tools/check.py states`, `bands` and `shows` find 0 problems.

## Facts about the repo (read 2026-12-23 at main = stable = 23cd9d8, the merge of PR 21)

A line number that has moved is a fact to correct, not a stop.

- **Renderer.** `ui/render.py`: one thread, `ui-renderer`, draws and pushes. `Renderer(display,
  clock, fps_cap=20, on_slow_scene, on_error, on_shown)` holds `fps_cap` to 1..20. `TIERS = (20,
  15, 10)`, `SLOW_DOWN`, `SPEED_UP`; a tier is judged by draw plus push (`_measure`). `_push` sends
  panel bytes made ahead, ready boxes, changed rows or a whole picture. `_push_rows` reads
  `display.shown`. A failed push sends the whole picture again after 1 s (`_resend_due`). `step()`
  also drives the light through `display.tick()`. Tests call `step()` with a fake clock.
- **Display.** `ui/display.py` has no lock: "only its thread may call a Display". `push(data, x, y,
  w, h)` takes big-endian RGB565 in landscape rows. A fade up waits for the first picture.
- **Requests.** `ui/anim.py`: `Frame(image, push, ready, panel)`; `image` may be a function. Every
  run today has `rate = 20.0`.
- **Settings.** `ui/settings.py`: `SETTING_KEYS`, `load`, `apply`, `save`. `save` on a box with no
  `ui.json` writes every key but `art`, so **`"fps_cap": 20` is in the file of most boxes though
  no owner chose it**. An unknown band field is dropped with a log line.
- **Switch interval.** `Archivary.short_holds` (`Archivary.py:134`) lowers
  `sys.setswitchinterval` to 0.5 ms during a load and puts back the value it found.
- **Fonts and packaging.** `theme.FONTS_DIR` is `timemachine/fonts`. `setup.py` lists packages and
  every data file by name; `test/test_ui_engine.py` checks the font and license lists.
- **Import rule.** `test_import_bound` (`test/test_ui_app.py:3639`) looks at `ui/*.py` only, not at
  folders below it.
- **Reference pictures.** `test/reference/ui/`, compared by `test/ui_samples.py` (mean under 2 of
  255; fewer than 10 pixels differing by more than 24) and skipped or failed with one message when
  Pillow has no `raqm`.
- **Tools.** `tools/ui_demo.py` plays a tour through the renderer and prints its numbers.
  `tools/ui_switch.py` is the model for a small settings tool.
- **Suite:** about 8,000 tests, past 240 s. Decisions end at GZ-D-046 and D-651.

## Rulings (settled; not memo choices)

1. **GZ-D-047. Paper Moon is the new look.** `SPEC-OVERHAUL.md` with OV-1 to OV-54 is adopted; code
   and docs cite its rulings as `OV-n`. Where the OV rulings and an earlier GZ-D differ, the
   earlier one holds for today's look and the OV ruling for the paper look, as listed in
   `KEEP-CHANGE-DROP.md` ("Your rulings").
2. **GZ-D-048. The switch.** `ui.json` gets `"look"`. Only the exact text `paper` is the paper
   look. A missing key or any other value is today's look. The app never writes `look` by itself
   (like `art`). `Settings.look` is `"paper"` or `"now"`.
3. **GZ-D-049. The second thread runs only with `look: paper`.** This differs from BUILD-ORDER on
   purpose: with today's look the renderer keeps its one thread and sends the same bytes in the
   same order as before this build, so the gift box is not touched. With `look: paper` the
   renderer draws and a second thread, `ui-push`, sends.
4. **How the two threads share the work** (paper look; OV-45, OV-46; `design/tools/panel.py` class
   `Sender` is a small model, without the cases below):
   - Every picture goes out whole. There is one place between the threads. Drawing waits only
     while the last picture is still on its way out; nothing queues up. A wait has an end, so a
     stuck panel cannot hang the renderer for ever.
   - After `start()`, `ui-push` is the only thread that calls the `Display`: pictures, `fade`,
     `tick`. The light keeps its order: a wake shows its picture first and brightens after it.
   - Today's requests work through it unchanged: a Pillow picture, a function that makes one, ready
     boxes and panel bytes all become one whole RGB565 picture. The hold bar, the crossfade, the
     resend after a failed push, sleep, wake, `ShutDown` ending dark, `Screen trouble` and
     `on_shown` behave as today.
   - `on_shown` is called once the picture is really on the panel. A frame counts in `stats()` only
     then. `on_shown` may now arrive on `ui-push`; the app only queues in it (keep it so).
   - `stop()` ends both threads, in the order that lets the last picture out, within its timeout.
     After it returns `True` the caller may use the `Display` (as `ui_demo.finish` does).
   - An error on `ui-push` is logged and the thread goes on; it never ends silently.
5. **`Frame` can carry RGB565.** A frame may give a finished `uint16` array of (128, 160) as
   `core.to565` makes it. It is sent as it is, with no second dither. If something needs a Pillow
   picture of it (hold bar, crossfade), it is made from the array with `core.from565`'s levels.
   Name and shape of the field are yours. It works in both ways of sending.
6. **GZ-D-050. Frame rates.** With today's look: 20, 15, 10 and `fps_cap`, as now. With the paper
   look: steps 30, 20, 15, 10, and a new key `paper_fps`, a whole number from 1 to 30, default 30,
   never written by the app by itself. `fps_cap` does not touch the paper look. This replaces the
   `fps_cap` part of OV-47, because the app itself has written `"fps_cap": 20` into most files and
   both boxes would be held at 20. A run never goes faster than its own `rate`, so today's requests
   stay at 20 in the paper look.
7. **Tiers with two threads** are judged by the larger of draw and push, not by their sum. Move
   down when the average is over 31 ms (to 20), 45 ms (to 15), 60 ms (to 10); up at or under 26, 38
   and 52 ms. The windows stay (2 s down, 5 s up). The slow-scene guard stays.
8. **GZ-D-051. OV-49, corrected.** With the paper look, `sys.setswitchinterval(0.0005)` is set in
   `app.main` **before** the loader starts, not after the load: `short_holds` would put the old
   value back. `gc.collect(); gc.freeze()` runs once after the first load is done, off the
   `ui-renderer`, `ui-push` and `ui-app` threads. Today's look does neither.
9. **The drawing code** moves to `timemachine/ui/papermoon/` as delivered. Allowed changes:
   `core.FONTS` (now `timemachine/fonts`), and what a test proves wrong (each one listed in
   REPORT.md). No restyling and no reformatting. With today's look nothing imports it, except
   `settings` checking a `gel` if that needs it (prefer a check that does not).
10. **Tools** move to `tools/papermoon/`: `samples.py`, `strips.py`, `render.py`, `check.py`,
    `soak.py`, `bench.py`, `panel.py` and `data/`, importing `timemachine.ui.papermoon`. `hands.py`,
    `mybox.py`, `boxcheck.py`, `fonts.py` and `play.sh` stay only in the design folder.
11. **Reference pictures** go to `test/reference/papermoon/screens/` (111) and `.../anim/` (the 12
    strips that are in the design folder). `render.py --compare` compares the strips that are
    there. They are never changed to make a test pass.
12. **`gel` in `bands`:** seven colors, light to dark, each three whole numbers 0 to 255 (OV-16).
    Checked as the other fields are; a wrong one is dropped whole. `scenes` and `cues` keep today's
    names until build 4. `looks.set_own(bands)` is called once at the start, paper look only.
13. **`tools/ui_look.py paper|now [--fps N] [--no-restart]`:** sets or removes `look` (and
    `paper_fps`) in `ui.json`, keeps every other key, writes safely, restarts the service with the
    line `ui_switch.py` uses. Standard library only, imports nothing from the package. It stops
    with a message on a file that is not a JSON object.
14. **`tools/ui_demo.py --look paper`** plays its tour through the two threads and prints the same
    block, plus which way of sending was used.
15. **When auto mode denies a step,** follow Mason's rule as written: a denied scripted file change
    is made once with Edit or Write and reported; any other denial is final, stop and report.
    Tests may create and delete files in their own temporary folders; the owner agrees to that now.

No other behaviour changes. No screen, menu, text, control, scene, player or updater code changes.

## Owner setup before the build

The design package is copied into `plans/paper-engine/design/` (the owner has the command with a
check value). It leaves out `overview/` and 44 of the strips. Nothing on the box. Quit Docker and
other heavy apps before validation.

## Work (paths the build may touch)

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

Limits on the shared files:
- `plans/paper-engine/design/`: committed as delivered, never edited.
- `ui/states.py`, `ui/menus.py`, `ui/screens.py`, `ui/scenes.py`, `ui/records.py`, `ui/overlay.py`,
  `ui/prebuild.py`: not touched.
- `ui/app.py`: only `main` (settings to the renderer, rulings 6, 8, 12) and the place where the load
  is done (ruling 8).
- `setup.py`: `packages`, `package_dir` and `package_data` for `papermoon` and the new fonts.
- `docs/UI.md`: the renderer, the settings table, fonts and licenses, "The paper look" (what exists
  so far). Also `ARCHITECTURE.md` (threads, One renderer, Frame rate), `CODEMAP.md`, `CONTEXT.md` and
  `DEPENDENCIES.md` where they go stale.

This is one build on purpose: the drawing code arrives finished with its own pictures, so the
engineering is the renderer. If a split is proposed, the answer is one build.

## Validation

- **Close limit.** `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML; it passes only
  if `test/test_paper_engine.py` ran and nothing failed (planted pass). No network, no hardware,
  fake clock except where a thread itself is tested. Cover at least:
  - every picture in `test/reference/papermoon/` redraws within the limits of `ui_samples.py`, and
    `check.py states` finds 0 problems; the `raqm` message as for today's pictures;
  - with today's look the bytes and boxes sent to the fake panel for the `ui_demo` tour are the
    same, in the same order, as before this build (pinned), no `ui-push` thread exists, and
    `timemachine.ui.papermoon` is not imported;
  - paper look: every kind of today's `Frame` gives the same final panel picture as today's look
    gives; a hold bar over each; a crossfade; sleep and wake with the light after the picture; a
    push that fails once and one that fails for 5 s; `ShutDown` ends dark; `on_shown` only after the
    push; `stop()` with a push in hand; a push that hangs; an error on `ui-push`;
  - only `ui-push` calls the `Display` after `start()` (a fake that checks the thread);
  - with a 25 ms draw and an 11 ms push on a real clock, 30 a second are sent (generous margin;
    skipped with a reason when the machine is too loaded to tell);
  - tiers of rulings 6 and 7, up and down; a run with `rate` 20 is never sent faster than 20;
  - settings: `look` exact text only, `paper_fps` limits, neither written by itself, `"fps_cap":
    20` does not slow the paper look, `gel` good and bad; a save keeps an owner's lines;
  - the switch interval is still 0.5 ms after a load through `short_holds`;
  - an RGB565 frame reaches the panel bit for bit in both ways of sending;
  - `papermoon/` imports only itself, the standard library, numpy, Pillow and (`gallery.py`, inside
    a function) `ui.artpack`; `setup.py` lists all its files, fonts and licenses;
  - `ui_look.py`: both ways, other keys kept, broken file refused.
- **Owner-run (human) checks** on unit 1 (Wi-Fi "This One", Sonos room "Office"). Deploy (no
  installer re-run):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/paper-engine && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/paper-engine";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  Use Menu > Restart, never pull the power. Put the exact commands of each check in REPORT.md.

  | Check | sudo over SSH | At the box | Sound | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | headphone jack | no | no |
  | H2 | yes | yes | jack and Sonos | no | no |
  | H3 | yes | no | no | no | no |

  - **H1 (today's look, as before):** dial, play a show on the jack, open the menu, let the art open,
    hold Day to sleep and wake it. Pass: nothing looks or sounds different.
  - **H2 (today's screens through the new thread):** `python tools/ui_look.py paper`, then the same
    round on the jack and in the Office, 10 minutes with the art open. Pass: no flicker, torn
    picture, skipped sound or late answer to a knob. Then `python tools/ui_look.py now`.
  - **H3 (heat and speed of the new design, about 25 minutes, nobody needed):** `bash
    ~/gizzstream/plans/paper-engine/design/play.sh bench --soak 20`, then `vcgencmd
    get_throttled`. It stops the app and starts it again. Pass: 29 a second or more, under 80 C,
    `throttled=0x0`. A miss does not block the merge, because nothing uses it yet; it goes to
    build 2.
  - A check recorded fail is waived with a reason or fixed and recorded again before the merge.
    Merge with a merge commit when Close's last line says `pr: <url> ready`, then `git push origin
    origin/main:stable`, and unit 1 back to `stable`.

## Brief's list (answer each in REPORT.md, in this order)

1. The two ways of sending: where the choice is made, and what proves today's look is untouched.
2. What happens to a picture, a light change and a stop that meet a push in hand.
3. The `Frame` field for RGB565, with a five-line example of a run for build 2.
4. Every change made to `papermoon/` or its tools, with the reason.
5. How long the new tests take, and the size the build adds to the repo.
6. The exact commands for H1 to H3, the way back to `stable`, and turning `look` on and off.
