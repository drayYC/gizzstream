# Discovery: area "start" (mason:discoverer, read-only, tree = main at 3b40aad, nothing run)

All paths are under /Users/drayensor/dev/gizzstream/. "ui/" means timemachine/ui/.

## Brief claims checked
- `look` read at ui/settings.py:209, paper only for the exact text: **confirmed** (:209-212).
- `load` returns plain `Settings()` early when the file is missing or unreadable: **confirmed, with one more path**. Not a JSON object also returns early (:189-197).
- `Settings.look` defaults to "now" (:52): **confirmed**. Many older tests make `Settings()` themselves: **confirmed** by grep (count not taken).
- Save never writes `look`/`paper_fps` and keeps the disk lines: **confirmed** (ui/settings.py:273-278; :266 is in the docstring).
- `settings.look` is asked in three places: **confirmed**. ui/app.py:1411 (main), :262 (App.__init__), :588 (loader). No other reader in timemachine/. Menu rows and scenes follow from `self._paper` via `Controller(paper=...)` (:280).
- `push.prepare` in main is the first thing that loads drawing code: **confirmed, but it loads very little**. `import push` brings only `papermoon.looks` and `core`, which open no fonts (ui/push.py:21). `paper`, `paper_art`, the rest of papermoon and the paper fonts load at ui/app.py:268, **after** the renderer is made (:1415).
- A later picture failure is handled: **confirmed** (request dropped, or a list shown in today's picture).
- Nothing catches a paper look that cannot start, so the program ends: **partly differs**. Import or font-at-import errors do end it (no try in main or App.__init__). Drawing or packing errors happen on ui-renderer and are caught there, so the program stays up with no good Dial picture.
- tools/ui_look.py imports nothing of the package, and `now` takes `look` and `paper_fps` out: **confirmed** (:98-100).
- `fps_cap` 20 is today's look; paper has `paper_fps` default 30: **confirmed** (ui/settings.py:46, :53; ui/app.py:1410, :1414).
- The updater's health mark needs a picture of Dial or Playing: **confirmed in substance**. The names counted are "Dial" and "Spin" (ui/app.py:50), in state dial/playing/paused (:512-524).
- Next free decision number GZ-D-067: **confirmed** (docs go to GZ-D-064; 055, 065, 066 are used in the brief).
- Trial adds at most 0.5 s: **not checkable** without running.

## 1. ui/settings.py
- `LOOK_KEYS = ("look","paper_fps")` :35; `MAX_PAPER_FPS = 30` :36; `Settings` :40-57, `look: str = "now"` :52 (comment `# or "paper"`), `file`/`loaded` :56-57. `default_path` :60-62 (~/.gizzstream/ui.json).
- `load` :181-223. Early returns of a plain `Settings()`:
  1. FileNotFoundError :189-191, info "No ui.json; using the defaults".
  2. OSError or ValueError (bad JSON, bad encoding) :192-194, warning "ui.json could not be read (%s); using the defaults".
  3. Not a dict (list, string, top-level null, number) :195-197, warning "ui.json is not a JSON object; using the defaults".
- Look :209-212: `if data.get("look") == "paper": result.look = "paper"` / `elif "look" in data and data["look"] != "now":` warning `ui.json: look is not "paper" or "now"; using today's look`.
- Today, `"Now"`, a number and `null` as the value of `look` all give "now" with that one line.
- `paper_fps` :213-218: int 1..30 (bool rejected), else one warning and 30. `loaded` :221-222 holds only SETTING_KEYS, never `look`.
- A default flip inside `load` has to touch: the three early returns, the :209-212 logic and its warning text, the docstring (:1-11, :182-183), and the comment at :52.
- Save :258-302: `out = dict(settings.file)`; `look`/`paper_fps` are copied from disk or popped (:273-278). An in-memory change of `look` is never written. `_keep_broken` :233-255 renames a broken or non-dict file to ui.json.broken on save and does not replace an unreadable one. After such a rename the new file has no `look`, so under the new rule it still means paper.
- `apply` :226-230 does not involve `look`.

## 2. Readers of `look`, and the order in app.main (ui/app.py:1395-1433)
1. imports controls, Display, Renderer (:1397-1399); log level; collections (:1403)
2. `settings = ui_settings.load(known=collections)` :1404; `apply` :1405; `theme.set_listed` :1406
3. board :1407 (`controls.Time_Machine_Board`); `display = Display(brightness=...)` :1408
4. `renderer_class, rate = Renderer, settings.fps_cap` :1410
5. `if settings.look == "paper":` import push; `push.prepare(settings)`; `PaperRenderer, settings.paper_fps` :1411-1414
6. renderer constructed :1415-1418 (PaperRenderer makes Pusher and canvas, starts no thread, ui/push.py:355-479)
7. `App(...)` :1419-1425; `made.append` :1426; `renderer.start()` :1427; `app.start()` :1428; join; stop.

- App.__init__ :262 `self._paper = getattr(settings, "look", "now") == "paper"`; :266-273 imports paper and paper_art and wraps the renderer in `paper.Front(renderer, builder, clock, venue_of, today, visuals, art_for.stops)`; Controller gets `pre_for/pre_ahead/warm_for=None` and `paper=True` (:276-280); `_dispatch` skips `_warm` (:486-488).
- Loader :588-590: `if self.settings.look == "paper": push.freeze_memory()` (gc collect + freeze, ui/push.py:38-42).
- What `prepare` changes process-wide (ui/push.py:29-35): `sys.setswitchinterval(0.0005)` and `looks.set_own(settings.bands)` (`looks.OWN`, papermoon/looks.py:116, :133-136; "what has been drawn already is not drawn again"). To undo after a failure: the switch interval (previous value) is the one that affects today's look. `looks.OWN` only matters to papermoon. Imported modules stay in sys.modules. `Archivary.short_holds` restores whatever interval it finds or sets its own equal value (test_paper_engine.py:2601-2609), so restore before the loader runs.
- tools/ui_demo.py has its own `--look` and does not call `settings.load` or `prepare`; :295-300 sets the switch interval itself and uses PaperRenderer (restores at :324). tools/pi_bench.py reads no look. tools/art_pack.py has its own `--look`, unrelated.

## 3. What a trial can use
- One Dial in memory: `paper._dial_view(show, venue, combined)` (ui/paper.py:105-112), `_new_dialer(view, days, counts)` (:121-122, `motion.Dialer(adapter.Posted(...), view.date)`), `_first_dial(make)` (:125-129, calls `dialer.frame(0.0)`). Packing: `core.to565(image)` (papermoon/core.py:178-182, uint16 128x160); big-endian bytes via `.astype(">u2")`, or through the in-memory `push._Canvas` (ui/push.py:324-352), which needs a rotation and a fade function. None of this needs a thread or the real display.
- Fonts: papermoon/letters.py:217-220 opens four at import (`CUT`, `SONG`, `TEXT`, `BOLD`; `Face.__init__` :82-85 calls `font(file, 1000)`), papermoon/favorites.py:16-17 two more (SpecialGothic*). Other sizes open lazily (`letters.font` :18-19, `Shelf(72)`). paper.py reaches all of these at import. `core.FONTS` is timemachine/fonts (core.py:14). Today's fonts are separate and lazy (ui/theme.py:51).
- Module-level caches the app would reuse with no hand-over: `letters._fonts`, per-Face `masks`/`wide`, `dial._bulbs`, `_far`, `_near` (dial.py:113, :161-173), `looks._undesigned` (96), `night.gel_for` (lru 8, :103-105), words/standing/record caches; grids, `SKY`, `FLY` built at import.
- Per instance, so reused only if the object is passed on: the Dialer and its Night (`Night.shelf`, night.py:109-129; motion.py:20-38). The Scene gets a Dialer only from its own `_dial_job` or builds one in `_to_dial` (ui/paper.py:1229-1260). There is no way today to hand one in. At startup the first real date is not known yet (the archive loads later).
- Import rules: test/test_ui_app.py:3571-3682 limits module-level imports in ui/*.py (app.py and adapters.py excepted) to stdlib, numpy, PIL and timemachine.ui.*, so a ui/ module may import push/paper/papermoon. The binding rule is that "now" must load none of them: test_paper_engine.py START_PROBE :2614-2712, test_paper_lists.py:287-326 and :1833-1852, test_paper_scenes.py:465-466, test_paper_stage.py:1133. Keep any such import in app.py inside a function. test_paper_engine.py:189-250 limits papermoon's own imports.
- Earlier timing facts (not cold import): show stage + first picture about 70 ms (plans/paper-engine/design/COSTS.md:76; plans/paper-stage/discovery-notes-design.md:153, which also has Dial in new colors about 40 ms). Menu 2 ms, 5 first; first message 4-7 ms on the Mac (plans/paper-lists/REPORT.md:10). **No cold import or cold first-Dial time was found**; it needs a measurement run.

## 4. How failures surface today
- Import of push raises (ui/app.py:1412) or of paper/paper_art raises (:268): uncaught out of `main`; timemachine/main.py:76-94 calls `tm.main(parms)` with no try; the process ends; systemd `Restart=on-failure`, `RestartSec=5` (timemachine/bin/trixie/timemachine.service:37-38), and the updater's waiting/rollback logic follows from a missing healthy mark.
- Missing paper font: raises at import of letters/favorites, so the same as above, at :268.
- Drawing or packing raises later: `Renderer._fail` (ui/render.py:754-773) logs "Drawing %s failed; the request is dropped", calls on_error, and keeps the last good picture or shows trouble (ui/push.py:461-472). `_loop` (render.py:409-419) catches anything else and continues. `paper.Scene.draw` (:1375-1393) falls back to today's picture only for lists (log at :1225); other parts are dropped and re-raised.
- ui-loader: any exception goes to `_die` (`os._exit(1)`, thread, type, code) (ui/app.py:547-597).
- Health mark: `_check_health` :512-518 needs `_frames() > 0` over "Dial"/"Spin" (:520-524), then `work.put(("health",))`, `_do_health` :1125-1126, `updater.record_health` (timemachine/updater.py:687 on; never raises). Paper screens keep the request's name (ui/paper.py:1497), so both looks count the same way.

## 5. tools/ui_look.py (126 lines)
- Usage docstring :4-7; it says it does not import timemachine because it must work when the package cannot load. `RESTART = ["sudo","-n","systemctl","restart","--no-block","timemachine.service"]` :22; `INSTALLER_HINT` :23-26; max fps 30.
- `settings_path` :30-31. `read_settings` :34-45: None if missing; ValueError "ui.json is not JSON" / "ui.json is not a JSON object"; OSError passes up. `write_settings` :48-67: realpath, keeps mode and symlink, temp file then replace, indent 1, final newline.
- `main` :77-121: choices `paper`/`now`, `--fps` (paper only; `now --fps` is a parser error), `--no-restart`. `old = "paper" if data.get("look") == "paper" else "now"` :93. `paper` sets `data["look"]="paper"` and optionally `paper_fps`; `now` pops both (:98-100). Writes only `if found is not None or data` (:101-102).
- Errors exit 2 with "...; nothing was changed" (OSError names only the type). Output: `look: {old} -> {new}` :109, then "restarted" or "not restarted; the new look starts at the next restart"; a failed restart prints the hint to stderr and exits 1. Parser description :79.
- Under ruling 2: `old` has to read anything but "now" as paper. `now` with no file will create it by the existing condition (data is non-empty). `paper` with no file has nothing to write, which is already the behavior.
- tools/ui_switch.py is separate (~/.timemachine_options.txt); it shares only the value of `RESTART`, asserted equal at test_paper_engine.py:714-715.

## Existing tests that hold the old default (seen; may not be all)
- test/test_paper_engine.py:507-515 (`{}` gives now with 0 lines; "Paper", "paper ", True, None give now with 1 line).
- test/test_paper_engine.py:625-726 (ui_look): :632-649 expects `look: now -> paper` from "Paper" and `now` removing the key; :652-659 expects no file created by `now`. :518-526 (paper_fps) asserts `fps_cap` 20 and may be unaffected.
- test/test_ui_app.py:2604-2612, :2614-2620, :2623-2630, :2773-2787: `load(...) == Settings(...)` for missing, broken, partial or unreadable files. These fail if `load` says paper while the class default stays "now".
- test_ui_polish.py:233 and test_favorites.py:4471 stub `load` with `Settings()` (class default), so they are unaffected if that default stays.
- test_artists.py:1501-1537 runs real `main` with no ui.json and stops at the board; unaffected if the trial sits after the board.
- test_paper_engine.py:2540-2592 stubs main (`push.prepare`, renderers, App) with `Settings(look=...)`; a real trial under "paper" would run inside these unless it is stubbable. test_paper_lists.py:685-689 pins 15 menu rows for now, 10 for paper.

## Risks and traps
- `load` has three early returns; flipping only the :209 logic leaves missing and broken files on "now".
- The trial must import `paper` and `paper_art` (and so all their imports), not only `push`, or font and import errors still strike at app.py:268.
- On failure the fallback must reassign both `renderer_class` and `rate` (`fps_cap`, not `paper_fps`) and restore the switch interval.
- Setting `settings.look = "now"` on the one shared object covers :262 and :588; do it before `App(...)`.
- Run `looks.set_own` before the trial draws: `gel_for` and `_undesigned` cache by color, and already-drawn things are not redrawn.
- A failed import leaves submodules that did load in sys.modules (harmless to today's look, but "papermoon never loaded" holds only for a chosen "now", not for the fallback).
- A trial catching `Exception` covers MemoryError but not a hang or a crash in a C extension.
- A trial cannot catch an error that only later dates, scenes or lists trigger.
- The log line should carry the type name only (house style, as `_die` does).
- ui_look.py refuses a broken or non-dict file (exit 2), although the box will then show paper; so `ui_look.py now` cannot switch such a box.

## Open choices (with the option that changes less)
- Where the default lives: in `load` (brief ruling 1). Less change: set paper on the fresh result before the first early return and let only exact "now" undo it; the class default stays.
- Where the trial lives: a function in ui/push.py or ui/app.py versus a new ui module. Less change: an existing file, imports inside the function.
- How the trial draws: the existing `_dial_view`/`_new_dialer`/`_first_dial` + `core.to565` versus driving PaperRenderer/Scene. Less change: the former.
- Undoing the interval: remember `sys.getswitchinterval()` before `prepare` and restore it, versus restructuring `prepare`. Less change: remember and restore.
- Keeping what the trial drew: rely on module-level caches versus handing the Dialer/Night to Front/Scene. Less change: the caches. The architect should check this meets ruling 3's wording on keeping the drawings.

## Not verified
Cold import and trial times; which ui_demo `--look` value is the default (test ids suggest "now"; it does not read ui.json); a complete list of older tests that will fail (needs a test run after the change).
