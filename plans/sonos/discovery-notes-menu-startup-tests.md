# Discovery: sonos, menu / options / startup / packaging / docs / tests

Repo state read: main at 7669dfe, read-only. I did not run anything. I did not read .env files, secrets or the real ~/.timemachine_options.txt.

## Brief claims checked (my area)

| Claim | Result | Evidence |
|---|---|---|
| `livemusic.py:1128` creates `player = GD.GDPlayer()` at module level | holds | livemusic.py:1128 |
| `property_observer("playlist-pos")` at :1134, `event_callback("file-loaded")` at :1147 | holds | livemusic.py:1134, :1147 |
| `:171` and `:258` restore a saved volume | holds | :171 `state.player._set_property("volume", current["VOLUME"])`; :258 same call in `select_tape` |
| `:826-833` hour-paused `audio-device` null workaround | holds | :825-833. It sits inside the `if idle_second_hand in refresh_times` block, and `TMB.scr.sleep()` at :831 is part of it. Ruling 9 says the screen still sleeps, so the Sonos skip must keep :831 and :836-837. |
| `:398-400` raises mpv volume to at least 100 on a random-show long press | not verified | Outside my area. |
| Rewind/FFwd at `:455-500` | holds | rewind_button :454, ffwd_button_longpress :490 |
| Options file is `~/.timemachine_options.txt` (JSON), via `default_options` / `load_options` / `save_options` at `config.py:67-160` | holds, range short | `default_options` is :67-83, `save_options` :126-150, `load_options` :153-200 (the range stops before the end of `load_options`). OPTIONS_PATH is config.py:19. |
| Month-knob menu `run_month_menu` at `~1000` with entries Cancel, Artist, Update code, Shutdown, Restart, Info | holds | `def run_month_menu` is at :995. The list is at :1017. |
| The Artist entry saves an option and restarts with `os.execv` (`restart_with_collections`) | holds | :984-992. `os.execv(sys.executable, [sys.executable] + sys.argv)` is at :992. |
| `livemusic.py` runs the program at import, so tests cannot import it | holds | Module level builds `controls.Time_Machine_Board` (:1087), calls `hostname -I` (:1088), builds the Archivary (:1121) and the player (:1128), and creates the event-loop thread object (:1216). `test_harness.py` imports only controls, GD, config and Archivary. `plans/test-harness/REPORT.md:39` and :47 say the same. |
| Harness in `test/conftest.py` fakes hardware and `mpv` | holds | conftest.py:115-128 |
| SoCo 0.33.0 facts | not verified | Outside my area. |
| Release list covers the work | differs | See "Files needed that are not on the release list". |

## 1. The Month-knob menu

**Entry and thread.**
- `month_button` is wrapped in `@button_handler` (livemusic.py:496). It sets `MENU_ACTIVE = True` and starts `threading.Thread(target=run_month_menu, args=(state,), daemon=True)` (:497-503).
- `button_handler` (:94-119) runs each handler in its own thread. It ignores presses while `MENU_ACTIVE` is true (:113). It also takes `free_event` around the handler, but `month_button` returns right after starting the menu thread, so that hold is short.
- The menu thread takes `free_event` itself (:1004-1005) and holds it until the `finally` at :1075.

**Playback and events while the menu is open.**
- If `PLAY_STATE == PLAYING`, the menu calls `player.pause()` and sets PAUSED (:1008-1014). On exit it calls `player.play(wait=False)` if it paused (:1061-1067), and not after Shutdown, Restart or Update.
- `event_loop` blocks on `free_event.wait(timeout=0.01)` and `continue`s (:767-768). The screen, track-title and playstate updates therefore stop while the menu is open.
- The Sonos poll thread and mpv's observer callbacks are separate threads and keep running. They only set `track_event` (:1144), and the event loop handles it after the menu exits.
- `on_track_event` with `value is None` also calls `select_button(TMB.select, state)` (:1137-1143). A Sonos "last track ended" poll during the menu would run the select handler, and `button_handler` drops it while `MENU_ACTIVE` is true.
- The menu calls `current_state.player.pause()`, `.stop()` and `.play()` from the menu thread. A SonosPlayer's network calls then run while `free_event` is held. A slow speaker freezes the box with no feedback.

**Drawing and selection.**
- `_render_menu` (:892-908) draws the title at (0,0) in boldsmall (DejaVuSansMono-Bold 22 px, controls.py:816). Rows start at y=26, 24 px apart, with `MENU_VISIBLE_ITEMS = 4` (:889).
- The selected row gets a blue bar and a `>` prefix (:901-905). A `n/total` hint is drawn at the top right when there are more than 4 entries (:906-907).
- `_select_with_year_knob(title, options)` (:911-943) works as follows:
  - It resets `TMB.y.steps` to the mid-range (:916-917).
  - Year-knob steps move the index, wrapping with `divmod` (:929), and the scroll window follows it (:932-935).
  - Select press returns `options[selected_idx]` (:938-941), and an empty list returns None (:913-914).
  - It has no timeout (infinite loop), and cancel is only the `Cancel` entry, so a `Searching...` screen cannot be cancelled either.
- `choose_artist` (:972-981) is the pattern to copy. Labels are `["Cancel", "All", ...]`, it maps the label back by `labels.index(choice) - 2`, and it returns None to cancel.
- `run_month_menu` handles a None or same-value result with `continue`, so it goes back to the main menu (:1021-1024). Artist compares `sorted(new) == sorted(current)`. A Speaker entry needs the same "unchanged means continue" rule from ruling 2.

**Width limits.**
- Nothing truncates or wraps text. Rows are drawn with `draw.text` at x=0, and the display is 160x128 (`test_harness.py:49`).
- Estimate, not measured: DejaVu Sans Mono Bold 22 px is about 13 px per character, so about 12 characters fit, and about 11 after the `>` prefix. A room such as "Master Bedroom" (14) would be clipped at the right edge.
- Artist labels like "King Gizzard" (12) already sit at the limit. The brief rules out display changes (ruling 13), so the Speaker list needs either a decision to accept clipping or a name-shortening step in `sonos.py`.
- Selected-bar width is `TMB.scr.width - 1` (:902).

**Scrolling with many entries.** The window of 4 scrolls and wraps, so many rooms work. `Cancel` and `This box` are entries 1 and 2. In a wrapped list the first room is at index 3, and the hint shows e.g. `3/7`.

**Where `Searching...` goes.**
- It goes before the call into `_select_with_year_knob`. The existing pattern is `TMB.scr.show_text("...", clear=True, force=True)`, as in `restart_with_collections` (:989) and the Update path (:1032-1033).
- The search runs on the menu thread, and the Year knob is dead during it.
- `_select_with_year_knob` resets `TMB.y.steps` on entry, and the `finally` restores `TMB.y.steps` and the date (:1059-1060).

**Restart path.**
- `restart_with_collections(collections)` (:984-992) does the following:
  - sets `config.optd["COLLECTIONS"]`
  - calls `config.save_options(config.optd.copy())`
  - shows `"Loading\n" + artist names` (:989)
  - flushes stdout
  - calls `os.execv`
- The Artist branch calls `current_state.player.stop()` first (:1026), then restarts and returns. `shutdown_or_restart = True` stops the `finally` from resuming playback or restoring the screen (:1025, :1061, :1072).
- A Speaker choice needs a new or generalised function. `restart_with_collections` is hard-wired to COLLECTIONS and to the artist-name screen text, so it cannot be reused unchanged. This gives the "same way as Artist" wording in ruling 2 something to decide.

**Owner-visible and open in the brief.**
- **Which room does `stop()` hit?** Switching from room A to room B calls `stop()` on the current SonosPlayer, so room A stops. Switching Sonos to "This box" stops the room. The brief does not say whether the old room should be stopped.
- **Does restart hand over playback?** After the restart the new player starts from a fresh state (INIT) and the saved tape is not loaded, as today.
- **Saved volume across players.** `get_current()` reads `player.get_prop("volume")` (controls.py:1130) and `save_state` writes VOLUME to `etree_state.json` (livemusic.py:187-197). On Sonos that volume is the room's. After a switch back to "This box", `load_saved_state` applies it to mpv (:171), so a Sonos level can become the jack volume. The brief does not mention it.
- **The saved-state restore on a Sonos start.** `load_saved_state` calls `state.player._set_property("volume", ...)` at :171. This is ignored on Sonos (ruling 6), so it is harmless.

## 2. Options

**`default_options`** (config.py:67-83) returns native Python types: lists, a bool, `datetime.time`, and a `PLEX_SERVERS` list. A `SONOS_SPEAKER: ""` entry fits the pattern.

**`load_options`** (config.py:153-200):
- It starts from `default_options()` and then does `optd.update(tmpd)` (:190). A missing key keeps its default, and an unknown key in the file is passed through unchanged.
- The conversion loop runs only over keys in the defaults. Only the listed booleans, lists, PLEX_SERVERS and DEFAULT_START_TIME are converted (:163-185). A plain string key like `SONOS_SPEAKER` is not converted, so it is used exactly as stored.
- No `.strip()` or case folding is done, so matching a saved name against room names is entirely `sonos.py`'s job.
- A JSON `null` or number in the file would come through as is. Treat any non-str or empty value as "This box".
- It ends with TZ and LED `os.system` calls unless OS name is Ubuntu (:191-200).

**`save_options`** (config.py:126-150):
- It reads the existing file, but only for the `COLLECTIONS == None` case (:133-134). It then writes only the upper-case keys of the dict it was given (:135-148) and replaces the file with `json.dump(..., indent=1)`.
- It does not merge with the file. Keys not in the dict passed are dropped.
- It mutates its argument: lists to comma strings, bool to a "true" string, and so on. `restart_with_collections` passes `config.optd.copy()` (:988), which is shallow, so mutation of list values affects only the copy's keys.
- A `str` value passes through (no branch matches), so `""` and room names save unchanged. Non-ASCII names are escaped by `json.dump`'s default and read back correctly.

**Other writers of the file:**
- `main.py:51-61`. On every start it calls `config.load_options()`, then `config.save_options(config.optd.copy())`. `SONOS_SPEAKER` therefore gets written back with `""` after the first start on new code, and a chosen room survives each start. The write is wrapped in try/except, so a failure only logs "Failed in saving options".
- `livemusic.py:515`. The 78 RPM long press writes `config.optd` (it contains `SONOS_SPEAKER` too).
- `m78rpm.py:517` does the same.
- `serve_options.py`. It has its own `default_options` (:85-106) as strings and no `SONOS_SPEAKER`. Its `save_options` (:544-551) merges onto `read_optd()` and writes the whole dict. An unknown key already in the file is therefore kept (`read_optd` :121-134 loads the file as is and only adds missing default keys). The web form (`index` :182-190) lists every key in the file except TIMEZONE, BLUETOOTH_DEVICE, MODULE and PLEX_SERVERS as a text input. `SONOS_SPEAKER` would show up as an editable text box after the first save, and submitting the form keeps it. No change is needed there. The service is not installed on Trixie (docs/Trixie Setup.md:100).
- `calibrate.py:217-225`. It loads the file, falls back to its own defaults, and writes the dict back. Unknown keys survive. It is also not part of the Trixie setup.
- `utils.py:164` only builds a path. `cloud_server/app.py:19` and `update_cloud_meta.py:15` call `load_options` (read only).

**Result:** no other writer drops or mishandles a new string key. The only edit needed is the default in `config.default_options` (and the Speaker entry path).

## 3. Startup order (livemusic.py, module level)

1. :18-72 imports, event objects, `MENU_*` globals. gpiozero's `RotaryEncoder` and `tenacity` are imported at :32-34.
2. :1078-1082 is a commented-out loop that waited for an IP. There is no network wait in the code. The Trixie service relies on `network-online.target` (timemachine/bin/trixie/timemachine.service:15-16).
3. :1084-1085 sets `config.PAUSED_AT` and `config.WOKE_AT`.
4. :1087 `TMB = controls.Time_Machine_Board(mdy_bounds=None)`. :1088 `get_ip()` runs `hostname -I` (:874-878).
5. :1089-1090 shows "Time / Machine / Loading..." plus the IP at (0,100), with `force=False` on the first call.
6. :1093-1097 checks the Rewind and Stop buttons held at boot.
7. :1112-1116 `set_date_range`. :1118-1127 builds `Archivary.Archivary(...)`, which can take a while on first run or with RELOAD.
8. **:1128 `player = GD.GDPlayer()`.** :1129-1131 `if config.optd["PULSEAUDIO_ENABLE"]: player.set_audio_device("pulse")`. The default is True on OS version above 10 (config.py:77-78).
9. :1134-1149 the decorators `@player.property_observer("playlist-pos")` and `@player.event_callback("file-loaded")`.
10. :1152-1157 knob sense. :1159-1179 year list, `TMB.setup_knobs`, `date_reader`, `state = controls.state(date_reader, player)`, `state.get_current()` (which calls `player.get_prop("volume")`).
11. :1181-1206 button wiring. :1208-1212 clears the area (0,0)-(160,100) and shows "Powered by archive.org & phish.in" and the collection count, force=True.
12. :1215-1216 the `Lock` and the `eloop` thread object.
13. `main()` (:1219-1234) runs only when `timemachine.main` calls it: `load_saved_state(state)`, then the archive updater, then `eloop.run()` (not in debug mode). `event_loop` calls `TMB.scr.clear()` at :761.

**Where the lookup and not-found message can go.**
- The decision point is between :1127 (archive built) and :1128 (player). Nothing before :1128 uses `player`. Everything that uses it is at :1129 or later (observers :1134/:1147, `state` :1176).
- A lookup of up to 10 s fits there. The screen at that moment shows "Loading..." and the IP, so the box looks hung unless the lookup adds a line such as `Finding <room>...`. The brief says nothing about this.
- The not-found message (`Sonos <room> not found`) cannot be shown at that point and left. :1208-1212 overwrites the top 100 px a moment later, and `event_loop` clears the whole screen at :761.
- So either the code shows it and blocks for a few seconds with `sleep`, or it stores the text and shows it after :1212 and before `eloop` starts.
- There is no existing "show message for N seconds" helper. The existing patterns are inline `show_text` plus `sleep`: Info `sleep(10)` (:1056), the experience hint `sleep(5)` (:511), "Failed to Switch" `sleep(5)` (:523-524), and `sleep(1)` (:244). `docs/Trixie Setup.md` lists no helper either.
- If the SonosPlayer is made at :1128 in place of `GDPlayer`, then `GD.GDPlayer()` and its `sudo service pulseaudio stop` (GD.py:115-127) never run on the Sonos path. On the fallback path `GDPlayer()` is made after the lookup, so audio start is delayed by up to the lookup time (about 10 s).
- :1129 (`set_audio_device("pulse")`) and the `property_observer` and `event_callback` decorators at :1134 and :1147 must either be guarded or be supported by SonosPlayer. The decorators are not in the brief's list of used player calls, which only lists the calls used after construction.
- `m78rpm.py:938` makes its own `GDPlayer` and has its own startup. The brief's Speaker menu is in `livemusic.py` only, so `MODULE=78rpm` stays mpv-only. The brief does not say so.

**The event loop polls the player constantly.** `controls.state.get_current` (controls.py:1113-1146) calls `get_prop("volume")`, `_get_property("playlist-pos")`, `len(player.playlist)` and `player.tape.tracks()` on every call. `event_loop` calls it every loop iteration (about every 10 ms, livemusic.py:763 and :774), and the menu, `save_state` and others call it too. A SonosPlayer that does a network read for each of those would hit the speaker about 100 times a second. The player and its call sites are another discoverer's area. I flag it because the polling rate in ruling 7 and the "within about 2 s" in ruling 8 depend on the reads being served from the poll thread's cache.

## 4. Packaging and deployment

- **setup.py.** Dependencies are in `install_requires` (:28-47), listed alphabetically-ish, with comments. `soco==0.33.0` goes in there, and it uses an exact pin only in the brief. The others are unpinned except `python-mpv>=1.0` and `setuptools<81`. `packages` lists `timemachine`, `.fonts` and `.metadata` (:21), so a new `timemachine/sonos.py` is included automatically. Console script: `timemachine=timemachine.main:main` (:66).
- **requirements.txt** (17 lines) is the dev list: tox, pytest, aiofiles, aiohttp, python-mpv, cherrypy, psutil, requests, adafruit-*, Pillow, gpiozero, tenacity, pre-commit, wheel. Add `soco==0.33.0` here (ruling 12). Its comment says `pip install -r requirements.txt`; `DEVELOP.md:4` tells developers to use it.
- **requirements.lock.txt** is old: `python-mpv==0.5.2` (:47), which `docs/Trixie Setup.md:11` says breaks on Trixie. It also ends with `timemachine@git+...@main` (:60). It is not on the release list and nothing in the Trixie docs uses it. Leave it alone and say so in the report.
- **tox.ini** has `deps = pytest` and `commands = pytest`. It installs the package, so `install_requires` matters there, but tox needs the Pi libraries. The test-harness report says tests run through the venv instead. No change is needed.
- **Systemd.**
  - On Trixie, `timemachine/bin/trixie/timemachine.service` runs `ExecStart=__VENV__/bin/timemachine` as the current user (:20-25). It has `Restart=on-failure` and `After=network-online.target sound.target` (:15-16, :27).
  - `install_service.sh:24-29` fills in user, home and venv and writes `/etc/systemd/system/timemachine.service`. It needs `$VIRTUAL_ENV/bin/timemachine`.
  - The upstream `timemachine/bin/timemachine.service` runs as `deadhead` with `source /home/deadhead/timemachine/bin/activate && timemachine`. It is the old image, not relevant to the Trixie box.
- **How the code runs on the Pi.** `docs/Trixie Setup.md:57-62`: `git clone ... ~/gizzstream`, `git checkout trixie`, `pip install -e .` in `~/tm-env` (a `--system-site-packages` venv, :51-55). It is an editable install, so a checkout takes effect on a service restart without reinstalling the package. A new third-party dependency does need `pip install` into `~/tm-env`. The Artist restart under systemd keeps the same PID (:97-98).
- **Do the brief's deploy commands fit?**
  - The brief's item H deploy line is `cd ~/gizzstream && git fetch && git checkout build/sonos && ~/tm-env/bin/pip install soco==0.33.0 && sudo systemctl restart timemachine`.
  - Yes: the paths, the venv name `tm-env` and the service name `timemachine` all match the Trixie doc, and the editable install means no `pip install -e .` is needed (a new module in an already-listed package is picked up).
  - **Return command is the open point.** The Trixie doc says the Pi checks out `trixie` (:60) and `refs/remotes/origin/trixie` exists. The local repo's `main` already includes the Trixie commit (945b120 is in the recent history). The brief's item 6 asks for the "return to `main`" command, but I cannot tell which branch the Pi is on now. The report should say `git checkout <the branch the Pi was on>`, then restart. I did not verify the Pi's branch.
  - A Pi that checks out `build/sonos` without the `pip install` fails at start, if `livemusic.py` imports `soco` at module level, because `systemd` restarts it every 5 s (`Restart=on-failure`, `RestartSec=5`). Keep the `soco` import inside `sonos.py` guarded (or lazy), so a missing library gives "no rooms found" and the jack fallback. The brief does not say what should happen.
- **Other entry points** that import GD or create a player: `m78rpm.py:938`, `test78.py:35`, `testplayer.py:20` (scratch scripts), `main.py:78` (commented out), `config.py:12` (imports `ROOT_DIR` only). Only `livemusic.py` is in scope.
- **Pre-commit** (`.pre-commit-config.yaml`): trailing-whitespace, end-of-file-fixer, check-yaml, autopep8 at max line length 180. The installed hook uses `/usr/bin/python3` (.githooks/pre-commit:24). New files need no trailing whitespace and one final newline.

## 5. Tests

**conftest fakes** (test/conftest.py):
- It replaces `board`, `digitalio`, `adafruit_rgb_display(.st7735)`, `gpiozero` and `mpv` in `sys.modules` unconditionally (:115-131).
- `FakeMPV` (:73-102) has a `properties` dict, `playlist`, `_set_property`, `_get_property`, `playlist_clear` and a `command` that only knows `loadfile` and raises `NotImplementedError` otherwise. It has no `play`, `pause`, `get_prop`, `property_observer` or `event_callback`.
- Fixtures: `screen` (fake display, fresh desc), `encoders`, `archive` (`FakeArchive`), `FakeTape(artist)` with only an `artist` attribute (:227-229). It has no `tracks()`, `_playable_formats`, `get_metadata` or track files.
- Autouse: `shell_calls` replaces `os.system` with a recorder (:189-205) except for `test_archivary`. Another autouse clears `FakeST7735R.instances` and saves screenshots when `GIZZ_SCREENSHOTS` is set (:179-183).

**Guards.**
- `test_archivary.py` is not collected unless `GIZZ_ARCHIVE_TESTS=1` (:137-156). Naming it on the command line raises a UsageError.
- There is no guard against network access and no fake for `requests` or sockets. A test that reaches `soco.discover()` or `requests.get` would hit the network. The fakes only stop sudo (`os.system` is recorded) and hardware.
- `test_harness_hooks.py` copies the whole `conftest.py` text into a pytester child (`pytester.makeconftest(...)`, :30). Any new fakes in conftest are copied as well, which is fine, but a conftest that imported `soco` at top level would fail in the child if the child's interpreter lacks it. Child runs are `runpytest_subprocess`, so they use the same venv.
- Import rules: tests use `from timemachine import ...` and `from . import conftest` (`test/__init__.py` exists). Fakes are installed when conftest loads, before any `timemachine` import.

**How `soco` would import.**
- `soco` is not faked, so `import soco` loads the real package from `~/.venvs/gizzstream` after the owner runs `pip install soco==0.33.0`. DEVELOP.md:47's venv command does not include it. The venv currently lacks cherrypy and pexpect (REPORT.md:39), so installed packages in it are minimal.
- SoCo's own dependencies (I believe `requests`, `xmltodict`, `ifaddr`) come with the pip install. I did not verify this externally, and it is the other discoverer's area.
- If `sonos.py` takes the discovery function and speakers as arguments (ruling 11) and imports `soco` lazily or in a try block, the tests need neither the library nor the network. That approach also keeps `test_sonos.py` passing in a venv where `soco` is missing, but then the V2 check cannot tell "soco installed" from "not installed".

**What a `sonos.py` test needs that the fakes lack:**
- A fake speaker object with the SoCo methods the player calls (`clear_queue`, `add_uri_to_queue`, `play_from_queue`, `play`, `pause`, `stop`, `next`, `previous`, `seek`, `get_current_track_info`, `get_current_transport_info`, `volume`, `player_name`, `group.coordinator`), recording calls and returning configurable state.
- A fake discovery function (returns a set of fake speakers, or None as `soco.discover` does when nothing is found).
- A tape fake with `get_metadata()`, `tracks()` returning objects with `.files` (dicts with `format` and `url`), `.title`, `identifier`, `venue()`, `_playable_formats`. The existing `FakeTape` only has `artist`.
- An injectable HTTP range fetcher and a way to step the poll without real threads and sleeps (an injectable sleep or clock, or a public `poll_once()`), so "poll reports index changes" is deterministic.
- FLAC header bytes for the 16/44.1, 24/48 and 24/96 cases. These must be built in the test.
- An HTTP fake only if `sonos.py` uses `requests` directly. Better to pass the fetcher in.

**Prior validation plan to follow** (plans/test-harness/validation/):
- `plan.json` uses contract `mason-validation/1`, with one check `V1`, `kind: script`, `run: ["python3", "plans/test-harness/validation/v1-harness-passes.py"]`, `target_free: true`, `before: {expect: fail, signature: ...}`, `after: {expect: pass}`, a `pass_control` that runs the same script with `--xml <planted pass>` (`from: base-output`), and `timeout_s: 90`.
- `v1-harness-passes.py` runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider --junitxml=<tmpdir>/junit.xml` with `GIZZ_*` and `PYTEST_*` stripped from the environment, `stdin=DEVNULL` and a 75 s limit. It then judges the XML: any failure or error is bad, any skipped test (outside `test_archivary`) is bad, at least 6 ran, and at least one test whose name contains `test_harness` ran. Exit 0 holds, 1 does not hold, 2 cannot be evaluated.
- `v1-planted-pass.xml` is a hand-written JUnit file with 10 passing `test.test_harness` cases. Its test names are old (`test_module_imports[controls]`, `test_player_builds`) and do not match the current test file, which does not matter because the script only counts and matches the module name.
- `plans/test-harness/validation.listing` holds sha256 sums of the three files. `.mason/validation/adapter.json` is a stub (`adapter_version 0.1.0`, one `dev` target at `http://127.0.0.1:9`, no personas), and `.mason/validation/adapter` also exists. Results of the earlier runs are under `plans/test-harness/validation/results/`.
- A new check should copy this shape. Brief says "passing only if the new `test/test_sonos.py` tests ran and nothing failed". So the script needs a changed rule: require tests whose classname contains `test_sonos`, with a minimum count, plus the checks for the Brief's list (room sort, fallback, format choice, and so on). It can match `test.test_sonos` classnames the same way as `"test_harness" in name`. The planted pass needs a hand-written XML with `test.test_sonos` cases. A `before: fail` signature such as "V2: no test from test/test_sonos.py ran" works because the file does not exist yet.
- The interpreter path is hard-coded to `~/.venvs/gizzstream/bin/python`. If `soco` is imported at module level, the script reports an error if the owner has not done the owner setup step.

## Files needed that are not on the release list

- **timemachine/Archivary.py. This could block ruling 5, so please read it.**
  - Archivary.py:1992 appends a track file only if its format is in `_playable_formats`, or in `_lossy_formats` when the tape is stream-only. `_playable_formats` (:502-505) contains `Flac` and `Shorten` only when `PLAY_LOSSLESS` is true. Default is false (config.py:74).
  - GDTrack's `_playable_formats` (:2178-2181) is the same, and `add_file` sorts by `self._playable_formats.index(...)` (:2208), so it would raise on a Flac file when lossless is off.
  - In the default setup, `tape.tracks()[n].files` never contains a Flac entry, so "every track has a `Flac` file" is never true there. FLAC never reaches Sonos, and H6 (FLAC plays on Sonos) cannot pass. This also conflicts with "PLAY_LOSSLESS does not affect Sonos" in ruling 5.
  - Either the build changes Archivary (not on the list), or the owner sets `PLAY_LOSSLESS`, which would also change what mpv plays and breaks "GDPlayer behaviour does not change". I did not check the stream-only case for GD tapes further. This overlaps the other discoverers' area and should be settled before the plan.
- **DEVELOP.md.** The test venv command (:47) needs `soco` in it, and the brief's owner setup step covers only this one Mac. It is not on the release list.
- **docs/Trixie Setup.md** is on the list. Its table at :9-17 and the "gizzstream additions" at :103-120 are the natural place for the new section. The Trixie doc's line 33 already says "or Sonos instead".
- `requirements.lock.txt`: leave it as is (stale, see above).
- `timemachine/serve_options.py`: no change needed (see section 2).
- `plans/sonos/validation/` (plan.json, a .py check, the planted pass, the listing) is created by the plan, not by the build.

## Unclear points the brief leaves open (owner-visible)

1. What `Searching...` and the lookup look like at startup, and that the box looks frozen for up to 10 s on the Loading screen.
2. Whether room names longer than about 11 characters may be clipped at the right edge of the menu.
3. Whether the old Sonos room is stopped when the owner switches rooms or goes back to "This box". The current Artist code stops the player before restarting.
4. A Sonos volume saved in `etree_state.json` is applied to mpv after switching back.
5. A missing `soco` install, and whether a missing library should fall back to the jack instead of crashing at import.
6. The no-timeout menu and the `Searching...` screen cannot be cancelled during the lookup.
7. The `MODULE=78rpm` path stays mpv-only and has no Speaker entry.
8. The not-found message needs a place and a hold time (I suggest right after :1212 or a short blocking `sleep`), since the screen is redrawn twice right after the player is made.
9. The return-to-main command depends on which branch the Pi is on now (`trixie` per the setup doc).

## Not verified

- Anything on a Pi, the real `~/.timemachine_options.txt`, and the Pi's current branch.
- Pixel width of menu text (estimated from font metrics, not measured).
- SoCo's dependencies and import behaviour on Python 3.13 (other discoverer's area).
- livemusic.py:398-400.
- Whether `tape.tracks()` for non-GD collections (Phish, Plex, 78rpm) has the same format filtering. I only read the GD path at Archivary.py:1992 and :2170-2208.
