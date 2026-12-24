# paper-engine discovery: app start-up and settings

Read-only. Nothing was run. Paths are relative to /Users/drayensor/dev/gizzstream. `design/` means `plans/paper-engine/design/`. The dispatch named `timemachine/optionsfile.py`; the file is `timemachine/ui/optionsfile.py`.

## Brief claims checked

| Claim | Verdict | Where |
|---|---|---|
| `ui/settings.py` has `SETTING_KEYS`, `load`, `apply`, `save` | holds | settings.py:28, 158, 193, 224 |
| `save` with no `ui.json` writes every key but `art`, including `"fps_cap": 20` | holds | settings.py:37, 234-243. `loaded` is `{}`, so every key passes line 242; `art` only if it differs from True (237-241) |
| "so `fps_cap: 20` is in the file of most boxes" | not verifiable from the repo | A file is created only if `save` ran: first Select that starts a show (`seen_dial_hint`), or a Visuals or Tour toggle (app.py:876-878, 1027-1035) |
| `art` is never written by itself | holds | settings.py:237-241. No app code changes `settings.art`. A programmatic change would be written |
| An unknown band field is dropped with a log line | holds | settings.py:146-150 (field name cut to 20 characters) |
| `Archivary.short_holds` (`Archivary.py:134`) lowers the switch interval to 0.5 ms during a load and restores the value it found | holds | `def` at 134, decorator 133, `SWITCH_INTERVAL = 0.0005` at 125, body 143-155 |
| `tools/ui_switch.py` is the model for a small settings tool | holds | tools/ui_switch.py:1-89. It cannot be copied as is (see the ui_switch section) |

## 1. settings.py

**Constants** (21-28): `FOLDER=".gizzstream"`, `FILE="ui.json"`, `BAND_FIELDS=("name","accent","palette","scenes","years","eras","cues")`, `SETTING_KEYS=("visuals","ambient_delay_s","fps_cap","seen_dial_hint","brightness","tour","art","bands")`. Imports only `overlay`, `scenes`, `theme` and the standard library (17).

**`Settings`** (31-46): `visuals=True`, `ambient_delay_s=45`, `fps_cap=20`, `seen_dial_hint=False`, `brightness=0.65`, `tour=False`, `art=True`, `bands={}`, plus `file` (raw dict as loaded) and `loaded` (deep copy of the checked values of `SETTING_KEYS`); both `repr=False, compare=False`.

**`load(path=None, known=None)`** (158-190):
- Missing file: defaults, one INFO line `No ui.json; using the defaults`; `file={}`, `loaded={}`.
- `OSError` or `ValueError`: defaults, WARNING `ui.json could not be read (<Type>); using the defaults`; `file={}`, `loaded={}`.
- Not an object: WARNING `ui.json is not a JSON object; using the defaults`; same.
- Per key (175-185): bool check for `visuals`, `tour`, `art`, `seen_dial_hint`; `_is_number` for `ambient_delay_s`, `brightness`; `_is_int` for `fps_cap`. A wrong type keeps the default and logs `ui.json: <key> has the wrong type; using the default`. There are no range checks here; ranges are clamped by consumers (render.py:230, display.py:127).
- `bands` goes through `validate_bands` (186-187).
- Unknown keys are ignored silently and stay in `file`.

**`apply(settings)`** (193-197): `theme.set_overrides(settings.bands or None)`, `overlay.set_enabled(settings.art)`.

**`save(settings, path=None)`** (224-258):
- `_keep_broken` (200-221): a file that is not a JSON object is renamed to `ui.json.broken` (replacing an older one). A file that exists but cannot be read makes `save` return False and write nothing.
- `out = dict(settings.file)` (234): the snapshot taken at load, not a re-read of the disk.
- For each key in `SETTING_KEYS`: `art` is written only if `value != loaded.get("art", True)`; any other key if it is not in `loaded` or its value differs.
- Write (244-253): `makedirs`, `mkstemp` (prefix `ui.json.`), `json.dump(indent=1)` plus newline, `os.replace`. No `fsync`. The existing file mode is not preserved (mkstemp gives 0600).
- `OSError`: WARNING with type and errno, temp removed, returns False.

**What gets written:**

| Case | Result |
|---|---|
| No file | every key but `art`, including `"bands": {}` |
| File with some keys | the file's own content, plus every `SETTING_KEYS` key missing from `loaded` (all are present after a good load, so only changed values are written; see below) |
| Owner's unknown keys, bad band entry, wrong-typed value | kept as written |
| Broken file | renamed to `.broken`, then as "No file" |

Precisely for "file with some keys": `loaded` holds all eight keys after a good load (189), including defaults for keys absent from the file. So an absent key is **not** added unless the app changed it (test_art_packs.py:958-963 shows `{"visuals":False,"extra":1}` gaining only `tour`).

**Consequences for `look` and `paper_fps`:**
- If added to `SETTING_KEYS` with no special case, a no-file or broken-file save writes them. They need the treatment `art` gets (or to stay out of the loop, where an owner's line still survives through `out`).
- An owner's `"look": "Paper"` loads as not-paper and survives a save, as long as the attribute does not change.

**Callers.**
- `load`: app.py:1362 (`known=collections`).
- `apply`: app.py:1363.
- `save`: app.py:878 (`_do_seen_dial_hint`, on `ui-player`), app.py:1030 (`_do_visuals`, on `ui-menu`), app.py:1035 (`_do_tour`, on `ui-menu`; MENU_COMMANDS is at app.py:54). No lock between the two threads.
- `App` holds the object as `self.settings` (app.py:207) and passes it to `Controller` (261; states.py:182 reads `seen_dial_hint`).

**Docs and tests that pin this.** docs/UI.md:959-986 (settings table and save rules; it names only `seen_dial_hint` and `visuals` as rewritten, though `tour` is too). Tests: test_ui_app.py:2604-2843, test_art_packs.py:920-1007, test_this_day.py:251-288. `docs/UI.md` must hold exactly one python block (test_ui_engine.py:1715-1721).

## 2. Band fields and `gel`

**Where checked:** `_checked_field(field, value)` settings.py:66-86, called from `validate_bands` 125-155 (gate at 148: `field in BAND_FIELDS`). A wrong value drops the whole field with `ui.json: bands field <collection>.<field> is not valid; dropped`; the rest of the entry stays; an entry with nothing good is left out (153). Entries for bands not in `known` (the configured `COLLECTIONS`) are dropped (140-142).

**Where `gel` goes:** add it to `BAND_FIELDS` (23) and a branch in `_checked_field`. `_is_color` (62-63) already means three ints 0..255, bools excluded. The `palette` branch (72-74) is the model, with length 7. No `papermoon` import is needed. Docstring 128-133 and docs/UI.md:975-978 list the fields. `theme` reads only named fields (theme.py:196-204), so a `gel` in the overrides does not change today's look. There is no band-field check in `theme.py`; `set_overrides` (167-172) stores the mapping as given. `scenes` and `cues` are checked against today's `scenes.SCENES`.

**`looks.set_own(bands)`** (design/papermoon/looks.py:133-136): `OWN.clear(); OWN.update(bands or {})`. A shallow copy, no checks, module state, meant to be called once before drawing. Readers:
- `from_palette(code)` 169-172: truthiness of `gel`, `palette`, `eras`, or a `BY_ALBUM` band. Used by sea.py:36 and sheets.py:232.
- `own_look(code, date, r)` 175-185: a truthy `gel` wins over `palette`, `eras` and the album table (177-179); colors are cast to float tuples; the record uses `own["palette"]` or `[gel[2], gel[1], gel[3], gel[5]]`. Otherwise `eras` rows (or `ALBUMS` for King Gizzard) with `first <= date[2]`, and `palette` wins over them; four colors go to `gel_of` (139-155), else it returns None.
- `look(code, date)` 196-219 calls `own_look` when `code in OWN` or the band is in `ALBUMS` (201).
- `accent`, `name`, `years`, `scenes`, `cues` are **not read** by `looks.py`.

**Unchecked dicts would fail** (while drawing, not in `set_own`): an entry that is not a dict (`.get`); a `gel` with fewer than 6 entries and no `palette` (IndexError, 179); non-numeric entries (ValueError or TypeError, 178); unsorted or ill-typed `eras` (wrong row, or TypeError at 180). A gel of the wrong length of 6 or more is silently accepted. With output of `validate_bands` (with a 7-color `gel` check), I see no failing path; `eras` arrive sorted and as lists, which `looks` handles.

Importing `looks` imports numpy and computes `_decade_labs` at import (232).

## 3. `app.main` order (app.py:1353-1386)

| Line | Step |
|---|---|
| 1355-1357 | imports `controls`, `Display`, `Renderer` inside `main` |
| 1359-1360 | debug log level |
| 1361 | `collections` |
| 1362 | `settings = ui_settings.load(known=collections)` |
| 1363 | `ui_settings.apply(settings)` (theme overrides, overlay) |
| 1364 | `theme.set_listed(...)` (a test pins it before the board, test_artists.py:1501-1537) |
| 1365 | `controls.Time_Machine_Board(mdy_bounds=None, with_screen=False)` |
| 1366 | `Display(brightness=settings.brightness)` |
| 1368-1371 | `Renderer(display, time.monotonic, settings.fps_cap, on_slow_scene=lambda, on_error=_renderer_error, on_shown=lambda)` |
| 1372-1378 | `App(...)`, including `Builder(display.rotation)` (its `ui-prebuild` thread starts on first `queue`, prebuild.py:332) and `Favorites(...)` |
| 1379 | `made.append(app)` |
| 1380 | `renderer.start()` |
| 1381 | `app.start()`: starts `ui-app`, `ui-player`, `ui-loader`, `ui-menu` in that order (1235-1241) |
| 1382-1386 | `app.join()`; `finally: app.stop(); renderer.stop()` |

- **Ruling 8, interval:** anywhere after 1362 (look known) and before 1381. `sys` is already imported (app.py:27). `gc` is not imported anywhere in the package.
- **Ruling 12, `set_own`:** anywhere after 1362 (next to 1363) and before 1380. The import must be conditional on the paper look. `ui_settings.apply` itself is inside settings.py and is stubbed by two `main` tests.
- **Hooks:** `App.__init__` (200-206) takes `renderer, clock, settings` positionally and keyword-only hooks, many with real defaults (`record_health`, `rollback_notice`, `restart`, `run`, `follow`, `sleep`, and so on). `App` can read the look from `self.settings`.
- **Tests without main:** `make_app(renderer, clock, builder, settings, **over)` at test_ui_app.py:610-617 (`th_make_app` test_ui_menus.py:113). Tests drive `handle` and `tick` by hand, and several call `app._load()` synchronously on the test thread (test_artists_fixes.py:469, test_best_tape_app.py:231-381, test_favorites.py:4355-4443, 5340).
- **Tests that run main:** test_ui_app.py:210-251, test_ui_polish.py:213-245 and test_favorites.py:~4464-4476 stub `controls`, `Display`, `Renderer`, `Builder`/`App` (not all in each), and replace `ui_settings.load` with `lambda known:` (so keep that signature) and `apply`. `Handle` stubs in test_ui_app.py:215-223 expose only `rotation`, `start`, `stop`, and tell the renderer apart by the `on_shown` kwarg.

## 4. The first load (`ui-loader`)

`App._load`, app.py:531-567:
1. 533-534 rollback notice.
2. 535-539 wait for an address (`self._wifi.boot(self._stop)` or `_wait_boot_ip`, retried every `IP_RETRY`=2 s, 569-580). Returns with no load if stopped.
3. **547 `archive = self._load_archive(progress)`** is the first load (`default_archive`, 1316-1335, builds `Archivary`).
4. 548-563, same thread: snapshot under `archive_lock`, installed collections, saved state, date model, `setup_knobs`, `GpioInput`, favorites `start()`, **561 posts `("loaded", ...)`** (the Dial opens), `start_copying()`.
5. 564 `_start_updater` (592-607): when `update_now`, it calls `found.update()` synchronously on `ui-loader` under `archive_lock` (a second load, possibly minutes).
6. 565 `_start_refresh`: starts `ui-refresh`; then `ui-loader` ends.

- **Failure and retry:** there is no retry of the load in `app.py`. Any exception in `_load` goes to `_die` (520-527): `os._exit(1)`, and systemd restarts (`Restart=on-failure`, timemachine.service:37). Only the address wait retries. I did not audit the retries inside the downloaders.
- **Once:** `_load` is started once by `start()`, which `main` calls once. There is no guard flag, but no other production caller. Later reloads are elsewhere: the updater's `load_archive(with_latest=True)` (Archivary.py:2956) and `ui-refresh`'s `reload_from_disk`. So code in `_load` after 547 runs once per process, on a thread that is none of `ui-renderer`, `ui-push`, `ui-app`. If `_load_archive` raises or the program stops first, it does not run.
- A test with a paper `Settings` that calls `app._load()` would run a real `gc.freeze()` in the pytest process unless it is stubbed.

**`short_holds`** (Archivary.py:128-155): under `_holds_lock`, the first one in (`_holds_open == 0`) saves `sys.getswitchinterval()` and sets 0.0005; the last one out restores the saved value, in any exit order. If `main` sets 0.0005 first, the saved value is 0.0005, so it stays. Setting it *during* a hold would be undone at the last exit. Used only at Archivary.py:2022 (`GDArchive.load_archive`) and 2088 (`reload_from_disk`); Phish, local and Plex loads do not use it.

**Other uses:** no other `setswitchinterval` in shipped code. Tests: test_artists_fixes.py:178-215 (with a restoring fixture at 178-182). Design: tools/hands.py:1234-1239 (`smooth()`: interval, `gc.collect()`, `gc.freeze()`), tools/bench.py:139, SPEC OV-49 (SPEC-OVERHAUL.md:445-448). `gc` otherwise only in tests (test_viz_scenes.py:541-552 among others).

## 5. Callbacks, stop and exit

| Handler | Does | Thread it assumes | Safe from `ui-push`? |
|---|---|---|---|
| `App.on_shown` (app.py:476-479) | if `request` is a `Boot`, `_post(("shown", request))` | docstring: renderer's | yes: `queue.put` and `Event.set` (481-483) |
| `App.on_slow_scene` (472-474) | `_post(("slow", name, fps))` | renderer's | yes, same |
| `_renderer_error` (1349-1350) | one `logger.error` | any | yes |

- `main` wraps the first two in `made[0] ... if made else None` lambdas (1369, 1371).
- On `ui-app`, `"shown"` goes to `Controller.on_shown` (app.py:449-450; states.py:268-271), which matches by **identity** (`request is self._restart[0]`). The same object must come back.
- `"slow"` turns ambient off until the next start (states.py:263-266).
- `Renderer._call` (render.py:721-727) swallows callback exceptions with a log; `on_shown` is called once per request after a successful push (684-688).
- Health mark: `_check_health` (485-497) needs `stats()` frames > 0 for `Dial` or `Spin` (`HEALTH_SCENES`, 49). If `ui-push` never counts a frame, health is never recorded, and after an update the updater would roll back.

**`Renderer.stop(timeout=2.0)`** (render.py:285-300): sets `_stopped` under the lock, sets `_halt` and `_wake`, joins; False if called from the renderer thread or the join timed out; picture and light stay. `post`, `hold`, `sleep`, `wake` become no-ops.

**What happens to the Display:**
- `main` (1384-1386): `app.stop()` then `renderer.stop()`; the return value is ignored and **`app.py` never calls `display.close()` or touches the Display afterwards**. `app.stop()` (1247-1262) joins app threads, stops favorites, input, builder; it posts nothing to the renderer.
- That `finally` is reached only if `app.join()` returns or raises (for example Ctrl-C).
- Artist change: `_do_artist` (898-911) calls `exec_self` (88-91, `os.execv`) on `ui-player`. No renderer stop, possibly mid-push.
- Power: `_do_power` (885-896) runs `sudo -n reboot|poweroff`. No `SIGTERM` handler exists in the package, so systemd's stop (and `systemctl restart`) kills the process with no cleanup.
- Errors: `_die` does `os._exit(1)` from whichever thread.
- `tools/ui_demo.py:242-252, 309-314`: `renderer.stop()` (prints if False), then fades with `display.fade`/`tick` on the main thread, then `display.close()`. So after `stop()` returns True, both renderer threads must be done with the Display.
- `display.py` header (7) and docs/ARCHITECTURE.md:88 say only the renderer thread calls a `Display` after `start()`. `display.tick()` is driven from `Renderer.step` (render.py:381).

## `tools/ui_switch.py` as the model for `tools/ui_look.py`

- **Header:** docstring with usage lines; standard library only; no package import (test_ui_app.py:186-189 and test_ui_menus.py:67 check this).
- **Constants** (20-25): file name, `RESTART = ["sudo","-n","systemctl","restart","--no-block","timemachine.service"]` (exactly what the sudo rule allows), `INSTALLER_HINT`.
- **Path** (28-29): `~` expanded when called, so tests move `HOME`.
- **Read** (32-43): missing file gives `{}`; unreadable or bad JSON raises `ValueError("the options file is not JSON")`; non-object raises `... not a JSON object`.
- **Write** (46-53): loads `timemachine/ui/optionsfile.py` **by file path** (`importlib.util.spec_from_file_location`) and calls `update_options` (optionsfile.py:26-55): `realpath` (symlink kept), temp file in the same folder, `indent=1` with no trailing newline, `fsync`, old mode kept (0600 for a new file), `os.replace`.
- **`main(argv=None, run=subprocess.run)`** (56-85): argparse, positional `choices`, `--no-restart`; `SystemExit` caught and its code returned (bad argument 2, `--help` 0).
- **Messages:** errors to stderr as `<reason>; nothing was changed`; `UI: <old|(not set)> -> <new>`; `not restarted; the new screen starts at the next restart`; `restarted`; the installer hint on stderr. It prints nothing else from the file.
- **Exit codes:** 0 done; 1 written but restart failed (non-zero return or `OSError` from `run`); 2 bad input, nothing written. A write failure is not caught (traceback). Entry: `sys.exit(main())`.
- **Tests** (test_ui_app.py:17-189): `load_switch` loads the file by path under another module name; `RunRecorder` stands in for `subprocess.run`; `home` fixture sets `HOME` to `tmp_path`. Cases: keys and order kept, exact text, no temp left, old and new printed, secrets not printed, missing file, exact argv and no shell, `--no-restart`, refused restart and missing sudo, bad arguments, non-object files left byte-identical, mode and symlink kept.

**Where `ui.json` differs from the options file:**
- `update_options` only sets keys. `ui_look.py now` must **remove** `look` and `paper_fps`, so it needs its own delete and write (or a new helper).
- `update_options` does not create `~/.gizzstream/`; `mkstemp` would raise on a box without the folder.
- Its error texts say "options file".
- The brief says `ui_look.py` imports nothing from the package; `ui_switch.py` loads a package file by path, which the tests accept as not importing.

## Risks, surprises, open unknowns

1. **A running app can undo `ui_look.py`.** `save` rewrites the whole file from the boot-time snapshot (settings.py:234). After `ui_look.py --no-restart paper` (or `now`), any first Select, Visuals or Tour toggle before the restart reverts the change. With a restart there is only a small window. Any hand edit has the same exposure today.
2. **Naive addition to `SETTING_KEYS`** would make the app write `look` and `paper_fps` itself on a new or broken file, against rulings 2 and 6.
3. **`fps_cap` also gates the slow-scene guard** (render.py:740, `_fps_cap >= GUARD_FPS`). With ruling 6 the paper look must not inherit that from `fps_cap`.
4. **Process-wide state in tests:** `setswitchinterval` from a `main` test and `gc.freeze()` from an `_load` call leak into the rest of an 8,000-test run unless restored or stubbed (`gc.unfreeze()` exists).
5. **`gc.freeze` timing:** at line 547-561 it runs before the `update_now` reload and the id refresh, which replace archive objects. Frozen objects are still freed by reference counting, but cycles among them are never collected. I did not check whether tape objects form cycles. `gc.collect()` holds the interpreter while it runs; after line 561 the Dial may already be drawing (spec guesses about 45 ms on the box).
6. **`set_own` gets the same dict** as `theme.set_overrides` (shallow). Entries are filtered to configured collections.
7. **Brief limits on `app.py`** allow only `main` and the load place. A new injectable `App` hook for `gc` would touch `__init__` as well; reading `self.settings.look` inside `_load` avoids that.
8. **Open, not settled by the brief:** a `paper_fps` outside 1..30 or a non-int (default 30, or clamp; today's `fps_cap` is clamped by the renderer and only type-checked by `load`); whether `look` of a wrong type logs a line; whether `ui_look.py paper` without `--fps` keeps or removes an existing `paper_fps`; whether `--fps` with `now` is an error; what `ui_look.py` does when the file is missing for `now`.
9. **Not verified:** that `os.execv` mid-push on `ui-push` leaves the panel and SPI usable (the new process sends a whole first picture, display.py:219-223). Nothing external was needed or searched for this area. No code was run.
