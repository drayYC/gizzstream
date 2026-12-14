# Discovery: classic app

# Discovery notes: updater, classic app area

Scope: `timemachine/livemusic.py`, `controls.py`, `config.py`, `main.py`, `Archivary_Updater`. Read-only. Nothing was run, so the screen text widths in item 5 are estimates. Status: complete.

## Brief claims checked (my area)

- `livemusic.py:1041` Menu list contains "Update code": true. `:1065-1069` is the handler running `os.system("sudo service update start")` at `:1069`: true.
- Stop hold at `livemusic.py:439-460` starts `sudo service update start`, waits 25 s, then always says "Code is up to Date": true. The function ends at `:458`; `:459-460` are blank.
- `main()` runs `eloop.run()` then `sys.exit()` at `livemusic.py:1282-1297`: true (`:1296-1297`).
- `Archivary_Updater` is a non-daemon thread at `Archivary.py:2349`: true. It is `class Archivary_Updater(Thread)`, with `super().__init__()` and no `daemon=` argument (`:2387`). It is started in `main()` at `livemusic.py:1290`.
- `event_loop` stops for good "after repeated `KeyError`s", at `key_error_count > 100`: **differs**. The `except KeyError` is outside the `while` (`livemusic.py:868`; the `while` is at `:774`). The first KeyError leaves the loop. The counter is only ever 1 there, so `if key_error_count > 100: return` (`:872-873`) is never true. The function returns after the `except` block anyway. See item 3.
- `Restart=on-failure` in the unit: true (`bin/trixie/timemachine.service:27`).
- `config.DB_PATH` is the show-list location: true (`config.py:13`, `ROOT_DIR/metadata`, with `ROOT_DIR` from `GD.py:37`).
- `livemusic.py` runs the program at import: true (top-level code `:1119-1279`).
- Doc-line claims, only checked against the lines they cite:
  - `ARCHITECTURE.md:118` (KeyError trap) is true as text, but its cause is understated, see item 3.
  - `:123-124` are the update.sh and Stop hold traps: true.
  - `CONTEXT.md:18`, `:44` (menu list) and `:52` ("Update code" does nothing on Trixie): true.
  - The test-lifting-by-`ast` sentence is at `ARCHITECTURE.md:111`, not `:110`. `:110` is the fake-mpv line.
- Brief ruling 5 says the screen is "put back" after the wait. Today it is not: the Update code path deliberately skips the restore (item 1).

## 1. `Update code` menu path

- Entry: `run_month_menu`, `livemusic.py:1019-1110`. The list is `["Cancel","Artist","Speaker","Update code","Shutdown","Restart","Info"]` at `:1041`.
- Start: pressing the Month knob runs `month_button` (`:504-511`, wrapped in `@button_handler`).
  - It sets `MENU_ACTIVE=True` and starts `MENU_THREAD = threading.Thread(target=run_month_menu, args=(state,), daemon=True)`.
  - The `@button_handler` wrapper (`:96-121`) runs in its own daemon thread. It takes `free_event` (wait, clear), runs `month_button`, and sets `free_event` again in `finally`.
  - So the handler releases `free_event` right after starting the menu thread.
  - The menu thread then does `free_event.wait(); free_event.clear()` itself (`:1028-1029`) and holds it until the `finally` (`:1110`).
  - The two steps are a race, which `ARCHITECTURE.md:46` already notes.
- Which thread runs it: the menu thread (daemon). The event loop is on the main thread, gpiozero callbacks on their own thread.
- On entry the menu:
  - saves the screen as `saved_screen = TMB.scr.image.tobytes()` (`:1026`);
  - saves `original_date` and `original_steps`;
  - if the state is PLAYING, pauses and sets `resume_playback_on_exit=True` (`:1032-1038`).
- The handler block, `:1065-1070`:
  ```
  if selection == "Update code":
      launched_update = True
      TMB.scr.clear()
      TMB.scr.show_text("Updating\nCode\n\nStand By...", force=True)
      os.system("sudo service update start")
      return
  ```
  It returns at once. The wait in the brief does not exist today.
- `finally` (`:1093-1110`), always runs, even on `return`:
  - `TMB.y.steps = original_steps` and `date_reader.set_date(original_date)`;
  - **resume is skipped** if `launched_update` (`:1096`): playback stays PAUSED, and the box shows PAUSED while the old state is lost;
  - `MENU_ACTIVE=False`, and `MENU_SUPPRESS_UNTIL` is set to now+0.5 s (`:1104-1105`);
  - **screen restore is skipped** if `launched_update` (`:1107-1109`): the "Updating" screen stays until the event loop next draws;
  - `free_event.set()` (`:1110`).
- While in the menu:
  - `free_event` is clear, so the event loop does `continue` at `:775-776` and draws nothing: no screen refresh, no `save_state`, no idle revert, no hour-sleep.
  - New button presses are dropped by the wrapper (`inner`, `:114-117`: `if MENU_ACTIVE: return`). That includes Stop and its hold.
  - Knobs: `twist_knob` (`:216-228`) returns early under `MENU_ACTIVE`, so the date reader is not touched.
  - The menu itself reads `TMB.y.steps` and `TMB.select.is_pressed` directly (`:919-951`, 10 ms poll). It does not use callbacks.
- A wait of up to 200 s in the menu thread:
  - The menu thread can poll `update.json` about once a second and call `show_text`; there is precedent in the Info entry, `sleep(10)` at `:1091`.
  - Buttons and knobs are dead for the whole wait, which is acceptable since the entry says "Updating". There is no cancel.
  - No timeout fires: `free_event` has no wait timeout elsewhere that matters, the event loop's `free_event.wait(timeout=0.01)` just loops, and the screen sleep (3600 s) and idle logic live in the paused loop.
  - Screen semaphore (`controls.py:78-85`): each `refresh` waits up to 5 s and raises if it cannot get the semaphore.
  - The event loop sets `TMB.scr.update_now = False` (`:766`). After that, `show_text` only draws to the device with `force=True`. Always pass `force=True`.
  - If the screen was asleep (`scr.sleeping` True, LED off), `refresh` returns without drawing (`controls.py:879-880`). Call `TMB.scr.wake_up()` first, as the Stop hold does (`:450`).
  - `Archivary_Updater.update()` can write "UPDATING ARCHIVE" to the venue box (`Archivary.py:2414`) while the menu is open. It does so at most every 5 h when not playing. A minor overwrite, no lock needed.
- Today's restore code on the ordinary exit: `TMB.scr.image.frombytes(saved_screen); TMB.scr.refresh(force=True)` (`:1108-1109`). The pattern is reusable once the update ends in a non-restart state (up_to_date, offline, failed, rolled_back).
- Changing `launched_update` handling:
  - Both the resume (`:1096`) and the restore (`:1107`) conditions use the flag.
  - For a "no restart" end state the brief wants the previous screen back, so the flag must stop blocking the restore.
  - For a restart the process dies, so it does not matter.
  - Whether playback resumes after a final state is not stated in the brief (see Open questions).

## 2. Stop hold (`stop_button_longpress`, `livemusic.py:439-458`)

- Wiring:
  - `TMB.stop = Button(config.stop_pin, bounce_time=0.03)` at `controls.py:431`. No `hold_time` is given, so the gpiozero default (1 s) applies. `hold_repeat` defaults to False.
  - `TMB.stop.when_pressed = PressGuard(lambda b: stop_button(b, state)).pressed` (`livemusic.py:1257`).
  - `TMB.stop.when_held = lambda b: stop_button_longpress(b, state)` (`:1258`). The long press is not behind the PressGuard.
- The press also runs `stop_button` (`:~420-436`), which stops playback and sets STOPPED, unless already READY, INIT or STOPPED. So after a Stop hold the player is already stopped.
- The hold runs in its own daemon thread via `@button_handler`. It takes `free_event` and holds it for the whole body, so the loop is frozen as in item 1.
- Body, in order:
  1. `pixels = TMB.scr.image.tobytes()`.
  2. `show_experience("Hold 5s to Update\nCode and Restart", force=True)`. This is the `exp_bbox` area, y 55 to 100, `smallfont`, stroke 1.
  3. `sleep(5)`.
  4. `if button.is_held:` then `clear()` and `os.system("sudo service update start")`, `TMB.stop_event.set()` (nothing in livemusic waits on it), `wake_up()`, `show_text("Updating\nCode\n\nStand By...", force=True)`, `sleep(25)`, `show_text("Code is\nup to Date", clear=True, force=True)`, `sleep(5)`, then `image.frombytes(pixels)` and `refresh(force=True)`.
- If the button is released before the 5 s are up, nothing runs and the saved `pixels` are not restored. The "Hold 5s" prompt stays until the loop's next `update_tracks` draw, which happens within about 5 s (the `refresh_times` path at `:818-865`, via `track_event`).
- Restore after a held update: `frombytes(pixels)` plus `refresh(force=True)`, at `:456-457`.
- The brief removes the 25 s sleep and the "Code is up to Date" guess. The 5 s hold prompt and the `is_held` check can stay.
- The `button.is_held` check is done only once, right after the 5 s sleep.
- `free_event` dependence:
  - Because the hold starts only after the 1 s `when_held`, and the press thread already holds `free_event` briefly, the handlers queue on `free_event` in separate threads.
  - The menu has no direct interaction with it: `MENU_ACTIVE` makes the hold return at `inner`.
- The `month_button_longpress` (`:514-534`) is unused (`when_held` is not wired for the month button, `:1260`). It still contains the same 25 s pattern and `sudo service timemachine restart`. It is out of scope; leave it.

## 3. `event_loop` outline, exits, logging, other restarts

- `event_loop(state, lock)`, `livemusic.py:751-879`:
  - setup at `:751-769`: `TMB.scr.update_now=False`, **`free_event.set()`**, `stagedate_event.set()`, `TMB.scr.clear()`;
  - `while not stop_loop_event.wait(timeout=0.01):` at `:774`;
  - inside: `if not free_event.wait(timeout=0.01): continue`, then `lock.acquire()`, then `current = retry_call(get_current, state)`;
  - then screen, staged date, track, select and playstate event handling, and the idle revert;
  - every ~5 s on the idle clock: `save_state`, the overnight sleep logic, venue refresh;
  - `lock.release()` at `:866`, the last statement of the loop body.
- The `try` encloses the whole `while`; the handlers are `except KeyError` (`:868`), `except KeyboardInterrupt` (`:874`) and `finally: pass` (`:877`).
- `stop_loop_event` is never set anywhere (grep: only the `wait` at `:774`, plus `m78rpm.py`). The loop therefore only ends by an exception.
- Exit paths:
  - **KeyError**: logs it, `key_error_count = 1`, the `> 100` test is false, the handler ends and the function returns normally. The `lock` acquired at `:777` is never released (the `finally` has `lock.release()` commented out). The count variable is dead code.
    - `eloop.run()` returns, so `main()` does `sys.exit()` (`:1297`). That raises SystemExit in the main thread. The interpreter then waits for non-daemon threads, so the live `Archivary_Updater` keeps the process alive with a frozen screen.
    - Without that thread the exit code would be 0, which `Restart=on-failure` does not restart.
  - **Any other exception** (for example a `KeyError` raised from a daemon thread is not caught here, but `TypeError`, `RuntimeError` from a semaphore, `RetryError` from `retry_call`): it propagates out of `event_loop`. On the main thread that prints a traceback and the process exits with status 1 after the non-daemon thread ends. So the same hang happens for any exception, not just KeyError. In debug mode the loop is in its own thread, so an exception there only kills that thread.
    - A fix limited to `except KeyError` would miss these. A wrapper in `main()` (try/except BaseException around `eloop.run()`, with `os._exit(1)` after logging) covers both.
  - **KeyboardInterrupt**: `exit(0)` (`:876`), the site `exit` builtin, so SystemExit with 0.
  - **Normal return**: none exists.
- `main(parms_arg)`, `:1282-1297`:
  - sets `parms`, `set_logger_debug()` if `-v` or `--debug`, then `load_saved_state(state)`;
  - starts `Archivary.Archivary_Updater(state, 3600, stop_update_event, scr=TMB.scr, lock=lock)` if `config.optd["AUTO_UPDATE_ARCHIVE"] or config.UPDATE_COLLECTIONS` (`:1288-1290`). With `UPDATE_COLLECTIONS` it also calls `archive_updater.update()` synchronously (`:1291-1292`), which can take a long time;
  - `if parms.debug: eloop.start()` else `eloop.run(); sys.exit()`.
- `main.main()` (`main.py:76-88`) calls `tm.main(parms)` then `exit()`. `parms.debug` is an int from `-d`.
- `main.py:101-102`: `if __name__ == "__main__" and parms.debug == 0: main()`. The `timemachine` console script (setup.py:75) imports `timemachine.main:main` directly, so the `__main__` branch does not run for it.
- Logging handlers:
  - There is no file handler or `FileHandler` anywhere in `timemachine/` (grep found none).
  - Everything goes to one root stderr `StreamHandler`, created by the first `logging.basicConfig` to run. Later `basicConfig` calls are no-ops.
  - Import order from `main.py:21` is `config` then `utils`, so `utils.py:28` runs first, with `level=logging.DEBUG`. The root level is probably DEBUG for loggers without their own level (not verified by running). `livemusic.py:42` and `controls.py:39` and `Archivary.py:44` also call `basicConfig`.
  - Output goes to the journal. The unit sets `PYTHONUNBUFFERED=1`, so stderr is written as it happens.
  - To flush before `os._exit(1)`: `logging.shutdown()` flushes and closes every handler. Alternatively `sys.stderr.flush()` and `sys.stdout.flush()` (the `restart_with_options` code already does `sys.stdout.flush()`, `:997`).
  - `os._exit` skips `atexit` and thread joins, which is what is wanted here.
- Other exit and restart paths a health mark or the updater should know about:
  - `restart_with_options` (`:992-999`): `config.save_options(config.optd.copy())`, `show_text("Loading...")`, `sys.stdout.flush()`, then `os.execv(sys.executable, [sys.executable] + sys.argv)`. It is used by Artist (`:1051`) and Speaker (`:1062`) restarts. Same PID, same cwd and environment, systemd sees nothing.
  - Menu Shutdown: `sudo poweroff` (`:1075`). Menu Restart: `sudo reboot` (`:1081`). In both, `shutdown_or_restart=True`. These go through `os.system` and the process is killed by the OS.
  - `main_test_update` and `test_update` (`:679-717`, `main.py:69-73`): the old upstream test mode, with several `sys.exit` calls. It is reached only with `--test_update` or the `timemachine_test_update` console script. It does not reach `main()`.
  - Uncaught exceptions at import time or in `main()` before the loop: process exits with status 1.
  - systemd stop or restart: SIGTERM, default handler, process ends at once (no signal handler is installed: grep found none).

## 4. Where the health mark could go

- Best spot: in `livemusic.main()`, after the `Archivary_Updater` block and **just before** `if parms.debug:` (`livemusic.py:1293`), so it covers both the debug and the normal branch. Putting it inside `event_loop` after `free_event.set()` (`:767`) would also work but would run on the loop thread and would be skipped by the debug thread path only if the thread fails.
- Completed by then:
  - everything at import of `livemusic.py` (board, screen, archive, player, knobs, date reader, state, button callbacks, "Powered by" screen, the 4 s Sonos "not found" sleep, `lock` and `eloop` creation);
  - `load_saved_state(state)`;
  - the `Archivary_Updater` start, and a synchronous `archive_updater.update()` if `UPDATE_COLLECTIONS` (network time; it can take longer than the 180 s health wait on a slow link, and the mark is not written until it ends).
- Not yet done: the first loop pass, the first draw by the loop, `free_event.set()` (it is still clear until `event_loop` runs, so a Sonos `follow_player` observer sees `busy`, `:1185`).
- Import-time failures: `main.main()` imports `livemusic` at `main.py:80`, which runs the whole start-up. Any exception propagates out of `main()` before `tm.main(parms)`. Exit status 1, no mark, and `Restart=on-failure` loops (every 5 s per `RestartSec`). Hangs (for example `Archivary` with no network, `get_ip()`) never reach the mark either. This is what the 180 s wait is for.
  - A start-up that raises is cleanly "no mark". A start-up that gets as far as `main()` and then hangs in `update()` is also "no mark".
- cwd and environment:
  - No `os.chdir` anywhere in `timemachine/` (grep: none). The service has `WorkingDirectory=__HOME__` (unit `:21`), so the cwd is `$HOME`, not the clone. Run git with `-C <clone>` or `cwd=`.
  - Environment changes: `config.load_options` sets `os.environ["TZ"]` and calls `time.tzset()` (`config.py:195-196`); `GD`'s mpv import and `sudo` calls are separate. None of these affect git.
  - The clone root from the package path: `os.path.dirname(os.path.dirname(os.path.abspath(<livemusic or config>.__file__)))`, since `GD.ROOT_DIR` is the package dir (`GD.py:37`) and the repo root is its parent. This holds for an editable install, which `docs/Trixie Setup.md:57-61` uses. A non-editable install would give a `site-packages` parent that is not a git repo, hence the brief's "unknown" fallback.
- `os.execv` restarts: `execv` replaces the process image, re-runs `main.py` imports and `livemusic` start-up, and reaches `main()` again, so the mark is rewritten. The updater's check is "mark names the new commit". A restart for Artist or Speaker during an update window is therefore harmless to the check but would happen on the same commit. A mark left by an older run holds the old SHA, so a stale mark cannot satisfy a new commit. A stale mark could satisfy the rollback commit; the updater side should delete or ignore it before restart.

## 5. Options, config import, `show_text`

- `config.py` defaults: `default_options()` at `:67-84`. The last entry is `d["SONOS_SPEAKER"] = ""` (`:83`). Add `d["UPDATE_BRANCH"] = "stable"` after it.
- Why that is enough:
  - `load_options` (`:154-201`) starts from `default_options()`, then `optd.update(tmpd)` (`:191`), so file values override and any extra file key is kept. The per-key conversion block (`:161-188`) only covers named booleans, lists, PLEX_SERVERS and DEFAULT_START_TIME. A plain string passes through untouched.
  - `save_options` (`:127-151`) writes every key where `arg == arg.upper()` and applies the type conversions. `"UPDATE_BRANCH"` is upper-case and a string, so it is written as is.
  - `main.py:60-61` calls `config.save_options(config.optd.copy())` on start-up, so a default key is written into `~/.timemachine_options.txt` at the next start. `restart_with_options` also saves `config.optd.copy()` (`:994-995`), so the key survives Artist and Speaker changes.
  - `save_options` opens the file with `"w"` (not atomic, `:150`). A reader can see an empty or truncated file for a moment. The updater must treat a bad parse as "use the default `stable`" (or retry once).
  - Do not forget `serve_options.py` and `calibrate.py` also mention options or `default_options`. They were not read; they are out of scope but a new option may show in `serve_options` if it lists the dict. Not checked.
- Importing `timemachine.config`:
  - No argument parsing, no sudo, no options-file rewrite at import. Those are in `main.py` (optparse at `:23-37`, `load_options` with its two `sudo bash -c "echo ... > /sys/class/leds/led1/trigger"` commands, and `save_options`). `load_options` is not called by importing `config`.
  - Import does have side effects: `from timemachine import utils` (`:7`), which sets up root logging at DEBUG (`utils.py:28`), imports `psutil` and `pkg_resources`, and runs `cat /etc/os-release` (via `get_os_version`, `:14`); `from timemachine.GD import ROOT_DIR` (`:12`), which imports `mpv` (needs libmpv; a failure is caught at `:15-17` and leaves `DB_PATH` undefined); and `utils.get_board_version()` at `:61`, which runs `board_version.sh` through a shell, outside any try, though `get_board_version` has its own `except`.
  - `config` and `utils` import each other, so `config` must be imported first (`ARCHITECTURE.md:27`).
  - Conclusion: a separate `gizzstream-update` script should **not** import `timemachine.config`. It would pull in mpv, psutil and the DEBUG root logging, and `load_options()` would flip the board's LED trigger through `sudo`. Read `~/.timemachine_options.txt` with `json` directly (`os.path.join(os.getenv("HOME"), ".timemachine_options.txt")`, same path as `config.OPTIONS_PATH`, `:19`), take `UPDATE_BRANCH`, default `"stable"` when the file or key is missing, empty or unparseable. An env var or `--branch` argument would help tests. Under a oneshot unit with `User=` set, `HOME` is set by systemd.
- `show_text` (`controls.py:907-918`): `show_text(text, loc=(0, 0), font=None, color=(255, 255, 255), stroke_width=0, force=False, clear=False)`.
  - The default font is `self.font` (ariallgt.ttf 30, `:819`).
  - `clear=True` wipes the whole screen first (`clear()` also refreshes). Without it the text is drawn over whatever is there, so a second status needs a `clear=True` or `clear_area(bbox)`.
  - It does no wrapping, scaling or clipping. Line breaks come from `\n` in the string (PIL multi-line).
  - It only pushes to the device if `force or self.update_now`. `update_now` is False once the loop starts, so pass `force=True`.
  - Fonts: `boldfont` DejaVuSansMono-Bold 33, `boldsmall` DejaVuSansMono-Bold 22 (monospace), `font` ariallgt 30, `smallfont` ariallgt 20, `oldfont` FreeMono 20, `largefont` FreeMono 30, `hugefont` FreeMono 40 (`:813-823`).
  - Existing multi-line uses at the default size 30 are short: "Updating\nCode\n\nStand By..." (`:451`), "Time\n  Machine\n   Loading..." (`:1124`), "Loading\n<name>" (`:996`).
  - Screen is 160x128 after the 90 degree rotation (`controls.py:807-811`).
- Fit estimates (not measured, estimate only):
  - 160 px wide. `boldsmall` is monospace at about 0.6 of 22 px, about 13 px a character, so about 12 characters a line. `boldfont` is about 20 px, about 8 characters. The proportional ariallgt at 20 px averages roughly 9 to 10 px, so about 16 characters; at 30 px about 14 px, about 11 characters.
  - The brief's strings are 10 to 13 characters: "Checking..." 11, "Up to date" 10, "No network" 10, "Updating..." 11, "Restarting..." 13, "Update failed" 13, "Rolled back" 11.
  - At `boldsmall` the 13 character strings overflow by about one character. At the default size 30 the 13 character strings are borderline. At `smallfont` (20) all fit on one line. A 2-line split ("Update\nfailed") fits any size.
  - The implementer should measure with `controls._getfontsize(font, text)` (`:562-566`, uses `font.getbbox`) on the Pi fonts. I could not run it.

## Risks and traps

- The `key_error_count > 100` path is dead code (item 3). A fix has to change the structure (a `try` per iteration, or one outer handler), not just the test.
- Any exception out of `event_loop`, not just KeyError, leaves a live process with a frozen screen because of the non-daemon `Archivary_Updater`. Guard `eloop.run()` in `main()` too. In debug mode the loop runs in a thread and the main thread has already returned, so `os._exit` from that thread would be needed there.
- `os._exit(1)` inside `event_loop` skips the SIGTERM-style clean up (GPIO, mpv). That is acceptable (systemd restarts it), but note `restart_with_options` relies on exec to release GPIO and mpv, so an abrupt exit is the same case.
- The lock taken at `livemusic.py:777` is not released on an exception. An exit makes this moot.
- `Archivary.Archivary_Updater.run` calls `self.lock.release()` in `finally` (`:2437`) even when `acquire` timed out (`:2428`), which raises RuntimeError. A latent bug, not in scope.
- Update code today skips the screen restore and the playback resume (`launched_update` at `:1096` and `:1107`). A change to "restore on final states" must touch those two conditions.
- The Stop hold's saved `pixels` are never restored when the button is released early (item 2). Behaviour is self-healing within about 5 s.
- Writing status from a thread that holds `free_event` and calls `show_text(force=True)` is safe against the loop, but the screen semaphore (5 s, raises on timeout) is shared with the loop and `Archivary_Updater`.
- The options file write is not atomic (`config.py:150`); a concurrent reader could see a partial file.
- A long synchronous `archive_updater.update()` before the mark (`UPDATE_COLLECTIONS`) can push the first mark past the 180 s health wait.
- `main.py:101` runs `main()` only for `python -m timemachine.main`; the console script calls `main:main` directly. Do not put the mark in the `__main__` block.
- Root logging is configured at DEBUG by `utils` (first import). A new module that adds its own `basicConfig` has no effect.
- `m78rpm.py` has its own copies of `event_loop`, menu and Stop hold. It is unmaintained (`ARCHITECTURE.md:9`), so it needs no change, but a grep for "update" will show it.

## Open questions

- Behaviour-level: after a final no-restart state (up_to_date, offline, failed, rolled_back), should paused playback resume as for any other menu exit? Today Update code leaves it paused. The brief says only "puts the previous screen back".
- Behaviour-level: the 200 s screen wait has no cancel (buttons are dead while the menu holds `free_event`). Is that intended? If a cancel is wanted, the menu thread would need to watch `TMB.select.is_pressed` or similar.
- Behaviour-level: from the Stop hold, if `update.json` stays in a final state from an earlier run, the poll must ignore it. It should look for a state newer than the start time, or clear or timestamp-check before starting the unit (an update unit start race).
- Behaviour-level: should the Stop hold also show the status screen for the whole wait (its thread holds `free_event` the whole time) and what restores the screen: the saved `pixels`, as today.
- Implementation detail: which font and layout for the status lines (estimates in item 5; measure on the Pi fonts).
- Implementation detail: where the health mark helper lives (a small function in `updater.py` imported by `livemusic.py`, or inline), and whether to catch every exception around `eloop.run()` or add handlers inside `event_loop`.
- Implementation detail: how to start the unit from Python. Today it is `os.system`; `subprocess.run([...,"sudo","systemctl","start","--no-block","gizzstream-update"])` would give a return code to show "Update failed".
- Implementation detail: whether `UPDATE_BRANCH` needs a read-back path through `config.optd` in the app (it is not used there) or only the console script reads it.

Files (absolute): /Users/drayensor/dev/gizzstream/timemachine/livemusic.py, /Users/drayensor/dev/gizzstream/timemachine/controls.py, /Users/drayensor/dev/gizzstream/timemachine/config.py, /Users/drayensor/dev/gizzstream/timemachine/main.py, /Users/drayensor/dev/gizzstream/timemachine/Archivary.py, /Users/drayensor/dev/gizzstream/timemachine/utils.py, /Users/drayensor/dev/gizzstream/timemachine/GD.py, /Users/drayensor/dev/gizzstream/timemachine/bin/trixie/timemachine.service, /Users/drayensor/dev/gizzstream/setup.py.
