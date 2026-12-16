Discovery notes: wifi-setup, area = new UI boot path, screens, menus (`timemachine/ui/`). Read-only. Prep: no Mason bootstrap was injected, so adhoc mode. I read BRIEF.md in full, ARCHITECTURE "Startup", "New UI engine" and "Menus", and the code below. I did not read `docs/UI.md` (see the end).

## Brief claims checked

Paths are under /Users/drayensor/dev/gizzstream/.

| Claim | Verdict |
|---|---|
| `app.py` `_load` `:454-469` loops on `_get_ip()` every `IP_RETRY` then posts `("ip", ip)` | holds. `_load` starts at `:454`. The loop is `:458-468`. `self._post(("ip", ip))` is at `:469`. A rollback notice is posted first (`:456-457`). |
| `IP_RETRY = 2.0` at `:41` | holds (`timemachine/ui/app.py:41`) |
| `IP_WAIT = 10` at `:49` | holds, as `IP_WAIT, IP_POLL = 10.0, 1.0` (`app.py:49`) |
| `_wait_ip` `:885-899` | holds (`:885-899`, returns `""` on timeout) |
| `GpioInput` built at `:481` | holds (`app.py:481`, `self._make_input(...)`). The `GpioInput` import is at `:33` and it is the `make_input` default at `:176`. |
| `adapters.get_ip` at `adapters.py:295`, first word of `hostname -I` | holds. It is `run("hostname -I", shell=True).decode().split(" ")[0]`. It raises when `hostname -I` fails. When the output is blank it returns `""` or `"\n"`-ish, so `_load` treats a falsy `ip` as none. A newline-only reply would be truthy; I did not verify this against a real box. |
| `states.Boot()` posted at `:159` | holds (`states.py:159`, last line of `Controller.__init__`; `_enter("boot")` at `:141`, `_boot_at` at `:142`) |
| `WIFI_SLOW = 60.0` at `:28` | holds |
| `step` `:375-377` shows S01b | holds. `step` is `:372`. Lines `:375-377` are the `if state == "boot" and not self._slow and now - self._boot_at >= WIFI_SLOW` block. |
| `on_ip` `:221-224` moves to "loading" | holds. It requires `state == "boot" and ip`, so it only works from "boot". |
| `on_no_wifi` / `RETRY_EVERY` `:213-217` / `:57` | holds. `RETRY_EVERY = 10.0` is at `:57`. |
| `RESTART_SECONDS` / `RESTART_LATEST` at `:50-51` | holds (1.0 and 5.0) |
| `screens.boot` at `screens.py:480` | holds. Its signature is `boot(rot, title=("TIME","MACHINE"), status=..., sub=..., tex=None, ring=AMBER, title_color=INK)`. |
| `menus.MAIN` `:13-15`, `main_rows` `:32-45`, `INFO_LABELS` `:94` | hold |
| `docs/ARCHITECTURE.md:185` says Restart runs reboot "at once" | holds: line 185 reads "Restart runs `["sudo","-n","reboot"]` at once". |
| `updater.py:737` "No network" | holds (`"offline": "No network"` in `STATUS_TEXTS`) |
| "Confirms use `screens.confirm` (S13)" | holds (`screens.py:653`) |
| Brief says to add reference PNGs to the `tools/render_screens.py` set | **differs**. The screen set is not in the tool. It is `ui_samples.SCREENS` (`test/ui_samples.py:124`), keyed by name and called as `lambda: screens.x(...)`. `tools/render_screens.py` only reads that dict. A new screen needs three edits. (1) A `SCREENS` entry in `test/ui_samples.py`. (2) A PNG in `test/reference/ui/screens/`. (3) The name added to `SCREEN_NAMES` (`test/test_ui_screens.py:488-497`). That list is a fixed set, so an unlisted PNG or sample will probably fail the golden test. I did not read the assertion that uses it. `test/ui_samples.py` is covered by `release: test/`, but the brief's "Work" list never mentions it. |
| Brief says the Info screen shows Wi-Fi, IP, version, MAC | holds, but Wi-Fi comes from `iwgetid -r` (`adapters.py:316-322`), which is fine under NetworkManager. |

Nothing else in my area differs. No line numbers have moved.

## 1. `ui/app.py`: the boot path and where the setup hook goes

**`_load` (`app.py:454-485`).**
- It runs on the `ui-loader` thread.
- It posts `("rolled_back",)` if there was a rollback.
- It loops `self._get_ip()` with `self._stop.wait(IP_RETRY)` (real `threading.Event` time), swallowing exceptions with a type-only log (`:461-463`).
- It posts `("ip", ip)`, calls `self._load_archive(progress_cb)`, builds the snapshot under `archive_lock`, and calls `board.setup_knobs(...)` (`:480`).
- It builds the input with `self._make_input(self.board, self.controller.label_for, lambda: self.controller.screen)` (`:481`) and posts `("loaded", model, date, snap, source)`.
- It then calls `_start_updater`.
- Any exception goes to `_die("ui-loader", e)`, which logs the type and code only and calls `os._exit(1)`.

**Where the hook goes.** Setup mode would sit between `:457` and `:458`, in front of the IP loop.
- The loop is the only place with no limit, and it runs before any input exists (`self.input = None`, `app.py:198`). That is why the fallback must be automatic.
- `self._stop.wait(IP_RETRY)` uses real time, not `self.clock`. A fake-clock test of the 90 s rule therefore cannot use `_stop.wait` as written. The new code needs an injected `sleep`/`wait` and `clock`. Exits through `_stop` must still return.

**Time and sleep seams already in `App.__init__` (`:175-192`).**
- `clock` is the 2nd positional argument. `main` passes `time.monotonic` (`:1007`). Tests pass `ui_fakes.AppClock`.
- `sleep=time.sleep` is a keyword argument (`:179`, stored as `self._sleep`). It is used by `_wait_ip` (`:898`) and `follow`.
- `run=run_argv` (`:82`, stored as `self._run`) runs argv with no shell, `stdin=DEVNULL`, and no output. It is used only by `_do_power` (`:631-642`). It returns the finished process, so only the exit code is available.
- Other injectables: `get_ip`, `load_archive`, `make_player`, `make_updater`, `make_input`, `restart`, `record_health`, `rollback_notice`, `info_readers`, `follow`, `find_rooms`, `make_room`, `make_jack`.
- There is no network-state or setup-mode injectable today. A new keyword such as `make_wifi=` (default builds the `timemachine.wifi` runner with the real `nmcli`) fits the pattern. `main` (`:1007-1009`) passes `get_ip=adapters.get_ip`. `make_app` (`test/test_ui_app.py:610`) defaults to `get_ip=lambda: "10.0.0.2"`. Any new required argument must be defaulted there and in `test/test_ui_menus.py`'s `th_menu_app`, or every existing test breaks.

**The `("ip", ip)` inbox pattern.**
- Workers call `_post(msg)`, which does `inbox.put` and `_wake.set()` (`:404-406`).
- `tick` drains up to 200 messages under `self._ctl` (`:309-320`).
- `_receive` (`:322-380`) maps a message kind to a `Controller.on_*` method. A new message such as `("setup", ...)` needs a branch there and a matching `Controller.on_*`.
- `Controller` is pure. It has no thread, no clock of its own (the clock is injected), and no I/O. States talk to workers only through `_emit(name, *args)` commands (`states.py:448`).
- `App._dispatch` (`:382-393`) routes them. Names in `MENU_COMMANDS` (`:46`, currently `visuals`, `discover`, `info`, `update`) go to the `ui-menu` queue. All others go to `ui-player` (`self.work`).
- For setup, the web server and nmcli work must run on a worker, never on `ui-app`.
- Add a command name to `MENU_COMMANDS` and a `_do_<name>` handler, or add a new thread. `execute`/`_do_*` (`:547+`) is the player-side dispatcher. I did not read how `ui-menu` dispatches (`:802-813`).

**How a menu stops the player.**
- `_confirm_choose` (`states.py:1193-1210`) emits `("save", counted=False)` then `("halt", counted=False)`. It then enters state `"power"`.
- `_do_halt` (`app.py:626-629`) calls `self._adapter.stop()`. The `power` command comes later, from `_step_screens` (`states.py:1254-1262`).
- Restart waits `RESTART_SECONDS`, or `RESTART_LATEST` if the panel never reports. Both routes emit `power` through `ui-player`, after `save`/`halt` in order.
- The WI-FI confirm should reuse `("save")`/`("halt")`. It should not reuse the `power` state, because `_player_stopping()` (`states.py:390-393`) treats `state == "power"` as "stop saving". Brief ruling 10 says not to touch the Restart path, and this reuses it without editing it.

**Threads.**
- `start()` (`:903-909`) makes `ui-app`, `ui-player`, `ui-loader` and `ui-menu`, each `daemon=True`, from a fixed tuple.
- Per-call helper threads such as `ui-info` (`:850`) are daemon threads started inline.
- `ui-loader` ends after the updater starts. Setup mode started from the menu (ruling 7) happens after the loader has ended, so it cannot live in `_load`. The manual path and the boot path therefore need a thread owned by the setup machine, or a `ui-menu` command. A server thread and its stop will also need handling in `stop()` (`:915-924`).
- A first setup-mode run in `_load` that must also return to the IP loop and then load the archive is a different shape from a menu entry that returns to Dial. The state machine needs both exits.

**Trap: `_load` and `_wait_ip` take any non-empty `get_ip()`.**
- A 10.42.0.1 hotspot address would count as "network is up" (brief Trap). `get_ip` is injected, so the new "has a network" check must replace or wrap `get_ip` for both `_load` and `_wait_ip` (`:460`, `:890`).
- `InfoReaders(get_ip)` (`:189`) shows the IP on Info. It is fine to leave it alone.
- `_do_update` posts `release.STATUS_TEXTS["offline"]` when `_wait_ip` is empty (`:867-869`). Build 6's tests at `test/test_ui_menus.py:2002-2047` (`up_app`, `get_ip=lambda: ""` gives "No network") must stay green.

## 2. `ui/states.py`

**Constants (`:27-57`).**
- Seconds are plain module-level constants: `WIFI_SLOW = 60.0`, `RETRY_EVERY = 10.0`, `RESTART_SECONDS`, `REFUSED_SECONDS = 4.0`, `SWITCHED_SECONDS = 2.0`.
- A new `SETUP_AFTER = 90` could live here. The brief puts it in the setup state machine instead. If `states` consumes it, `states` cannot import `timemachine.wifi` (see item 4).

**Token and state model (`:397-402`).**
- `_enter(state)` bumps `_n`, sets `state` and `screen = f"{state}:{n}"`, resets labels and `_entered = clock()`.
- `_handle` drops any event whose `event.screen != self.screen` (`:348`).
- Each state needs entries in `Controller.PRESS`, `HOLD` and `TURN` (`:1284-1313`).
- `Controller.PRESS` has no `"boot"` key. That is why the buttons are dead during boot.
- The brief's Setup screen "Stop leaves setup" needs a new `"setup": {"stop": ...}` row in `PRESS` and in `TURN` (to ignore turns).
- The input source (`GpioInput`) is only built after the archive loads. A Setup screen opened at boot has no input at all. A Stop hint on it would be false, which ruling 7 says must not happen. The "Stop hint only when Stop works" rule therefore means: show the hint only when started from the menu, where `self.input` already exists.

**Boot / S01b.**
- `step` (`:372-388`) posts S01b once after `WIFI_SLOW`, but only while `state == "boot"`.
- `on_ip` (`:221-224`) calls `_enter("loading")` only from `"boot"` and posts `Boot(status="Loading shows", sub="Almost there")`.
- `on_collecting` (`:226-230`) moves `boot`, `loading` and `collecting` to `"collecting"`.
- A setup state must be able to go back to `"boot"`, or `on_ip` and `on_collecting` need to accept it. After a join, the app posts `("ip", ip)` and the state must be one that `on_ip` accepts. `_enter` has no "return to boot" helper. Re-entering `"boot"` bumps the token and re-posts `Boot()`, but `_boot_at` and `_slow` are only set in `__init__` (`:142-143`), so they would need resetting.
- `Boot` follows `Boot` by continuing the record turn (`anim.py:296-321`, `continues`). A new `Boot(...)` with a different title or status keeps the record turning with no crossfade. That is the cheapest way to build the "Joining X / About 30 seconds", "Connected to X" and "Couldn't join X" screens: `Boot(title=("WI-FI","SETUP"), status=..., sub=...)` already exists as a dataclass (`title`, `status`, `sub`, `collection`). Only the QR screen needs a new draw function. Title length: `boot()` shrinks titles with `fit(...152)`. Long network names will need truncation.

**Timers and commands.**
- A new timer follows the existing style: an instance field holding the deadline, checked in `step`/`_step_screens` (see `_power_at`, `_retry_at`, `_restart`).
- The 6 s QR-and-text alternation fits there.
- The "Connected" 3 s then Loading fits the notice style (`show_notice(... seconds, return_state)`, `NOTICES`, `states.py:62-66`).
- The brief's nmcli work should be reached with `_emit("name", ..., counted=False)`. `COUNTED` (`:71`) lists the commands whose return the player reports. Do not add setup commands to it.

**S19 (`on_no_wifi`).**
- It is posted by `ui-player` when a play finds no network (`("no_wifi",)`). It does not start setup. It is a notice with a 10 s retry (`:213-217`, `:1242-1245`). Ruling 2 covers only boot. S19 is out of scope here.

## 3. `ui/screens.py`, reference PNGs and the golden test

**`boot` (`:480-501`).**
- It is 160x128 (`W`, `H`). A turning `record(...)` (`REC_R`, `REC_C`) is pasted top right.
- Title lines are `DISPLAY(30)` at y `30 + 32*i`, fitted to 152 px, in `title_color=INK`.
- A black bar fills from `PANEL_Y` down.
- The status line is at (5,72) in `TEXT(14)`, `INK`, clipped to 155 px. The sub line is at (5,90) in `TEXT(12,"Medium")`, `MUTE`, 155 px.
- Fonts and colours: `DISPLAY(n)`, `TEXT(n, weight)`, `LABEL()`, `INK`, `MUTE`, `AMBER`, `BLACK`. Helpers are `_put`, `fit`, `shrink`, `wrap`, `one_line`.
- Only the status and sub lines sit below the spin box. Changing them keeps the 36 pre-rendered spin boxes. A new QR screen cannot be a `Boot` unless it fits in the status or sub area. A QR of at least 3 px per module plus a quiet zone does not. `WIFI:T:nopass;S:TimeMachine-XXXX;;` is about 36 characters. That is about a version 3 QR at medium error correction, which I estimated and did not verify. 29x29 modules plus a quiet zone of 4 modules each side is 37x37, so at 3 px about 111 px. That fits on a screen drawn without the record, not in the lower panel. Ruling 6 allows the alternation fallback.
- A QR screen should be a static picture with its own draw function: `Static("Setup", lambda: screens.setup_qr(...))`, as menus do (`states.py:978-981`). `Static` is a once-drawn frame with no turning record (`anim.py:127-135`).
- **Import trap.** `test_ui_screens.py:197-204` pins `screens`'s imports exactly:
  - `{"math","dataclasses","numpy","PIL","timemachine.ui","timemachine.ui.records","timemachine.ui.text","timemachine.ui.theme"}`.
  - `test_import_light__the_source_imports_only_the_allowed_modules` uses `==` over every import in the file, including inside functions (`ast.walk`). `import segno` anywhere in `screens.py` fails it.
  - Keep `segno` out of `screens.py`. Take the module matrix as a plain argument of the draw function. Build it in `app.py`, or in `timemachine/wifi/`, which `app.py` may import. `tools`/`test` can compare the matrix against `segno.make`.
  - `screens` is also checked by the `IMPORT_PROBE` (`:206-233`), which fails if any `timemachine.*` module outside `ui` loads at import.
- **Notice** (`screens.py:691-710`). The title is a label in `color`, the message is `DISPLAY(30)` (or 24 for three lines), and the hint is 12 px muted. This fits "Couldn't join X / Check the password on your phone" without a new screen.
- **Confirm** (`screens.py:653-673`): `confirm(title, question, note, yes, sel, acc)`. The question is upper-cased and shrunk to `W-10`. The note is 12 px, one line, 155 px wide. "Music stops while you set up Wi-Fi" is 34 characters. At `TEXT(12,"Medium")` it may be clipped, so check it. The menu's confirm text is in `menus.CONFIRMS` (`menus.py:16-19`): `what -> (title, question, note, yes)`.

**Reference PNGs and the golden test.**
- References are in `test/reference/ui/screens/<name>.png` and `.../anim/<name>-strip.png`. The boot ones are `S01-boot-wifi.png` and `S01b-boot-wifi-slow.png`.
- The call behind each is in `test/ui_samples.py` `SCREENS` (`:124`, for example `"S01-boot-wifi": lambda: screens.boot(0.5)` at `:125`, `"S13a-confirm-shutdown"` at `:172`).
- `tools/render_screens.py` renders every `SCREENS` and `STRIPS` entry and compares it with the reference. `--update-references NAME ...` rewrites the named ones that differ at all. With no names it rewrites only those that fail the comparison. It refuses `--out` inside the test folder.
- Comparison limits are in `ui_samples.py:24-27`: mean difference under 2, and fewer than 10 pixels differing by more than 24.
- `ui_samples.py` needs raqm. `raqm_problem()` explains the message ("On a Mac: brew install fribidi"). References must be made on a machine with raqm.
- New screen names must be added to `SCREEN_NAMES` (`test_ui_screens.py:488-497`) and the sample dict. `plans/ui-engine/design/render_all.py` is the design source (not needed here).
- QR check: `segno.make(text).matrix` (a tuple of bytes rows, as I recall) can be compared with the matrix passed to the draw function. The brief already says this.

## 4. `ui/menus.py` and the import bound

**`MAIN` (`menus.py:13-15`).**
- It is a tuple of `(name, action)` and `LEVELS` is `:11`.
- `main_rows` (`:32-44`) builds a `values` dict keyed by row name, then loops `MAIN`. A new `("WI-FI", "wifi")` row after INFO needs a `values["WI-FI"]` entry ("Set up a network"). Without it, `values[name]` raises a `KeyError`.
- `_menu_choose` (`states.py:1010-1015`) dispatches `getattr(self, "_row_" + dict(menus.MAIN)[row.text])`. So the action `"wifi"` needs `Controller._row_wifi`.
- The docstring says "The ten rows of S10": it is now eleven. The visible count and `S10a/b/c` reference menus (`screens.main_menu`, scrolled and end screens) change. `S10c-menu-end` and the scroll references will probably need regenerating. I did not check `screens.main_menu`'s row-count assumptions, for example a scroll window or a counter.
- Existing tests that assert the ten rows, or the "RESTART is row 7" positions, will need updating. I did not grep the tests for them.

**Confirm wiring (Restart/Shut down).**
- Rows call `_row_restart` / `_row_shutdown` (`states.py:1105-1109`), which call `_confirm_open(what)` (`:1114-1118`).
- `_confirm_open` sets `self._confirm = what`, sets `menus.sel["confirm"] = 0` (CANCEL default) and does `_enter("confirm")`, then `_post_level("confirm")`.
- `_level_rows("confirm")` (`:962`) reads `menus.CONFIRMS[self._confirm][3]` (yes label).
- `_confirm_choose` (`:1193-1210`) branches only on `what == "restart"`, else it shows ShutDown and powers off. **Trap:** a third `what` of `"wifi"` would fall into the shut-down branch, so `_confirm_choose` needs an explicit `"wifi"` branch. Add `CONFIRMS["wifi"] = ("Wi-Fi", "Set up Wi-Fi?", "Music stops while you set up Wi-Fi", "Set up")`. The title and note must fit the S13 layout (`room=109` title, 155 px note).
- Info (`menus.py:94-101`): `INFO_LABELS` is `(("Wi-Fi","wifi"),("IP address","ip"),("Version","version"),("MAC address","mac"))` and it lists four rows. `info()` draws at most four. Nothing needs adding for this build.

**Import bound.**
- `test_ui_app.py:3538-3633` (`import_bound`): only `WIRING_FILES = {"app.py", "adapters.py"}` may import outside the standard library, numpy, PIL and `timemachine.ui*`. Every other `ui/*.py` has its module-level imports checked.
- So `from timemachine.wifi import ...` is fine in `app.py` or `adapters.py`, at module level or inside a function. It is not allowed at module level in `states.py`, `menus.py` or `screens.py`.
- `menus.py` has its own stricter check (`test_ui_menus.py:21-70`, `test_import_bound__menus_and_optionsfile_stay_inside_the_bound`). It permits the standard library and `timemachine.ui` only, and never `states` at module level.
- `timemachine/wifi/` itself is outside `ui/`, so none of these tests scan it. Anything `ui/*.py` (other than app and adapters) needs from it must be passed in as data. `states.py` must not import `timemachine.wifi`, even for constants.
- A separate trap: `test_import_bound__init_is_one_docstring...` (`:3635-3642`) wants `ui/__init__.py` to name `app.py`, `states.py`, `adapters.py`, `settings.py`, `prebuild.py`, `input.py` and `display.py`. Leave it alone.
- `docs/ARCHITECTURE.md:38` ("ui modules import nothing from the rest of the package, except `ui/app.py` and `ui/adapters.py`") needs one phrase added for `wifi`.

## 5. `adapters.get_ip`, nmcli, "No network"

- `adapters.get_ip(run=subprocess.check_output)` (`adapters.py:295-298`) takes an injectable `run`, but the signature does not include a timeout. It is also used by `InfoReaders.ip` (`:324-328`), which raises when empty.
- `grep` for `nmcli` and `NetworkManager` in `timemachine/` finds nothing in Python. The only hit is a comment in `bin/trixie/timemachine.service:9` about `network-online.target`. So there is no existing NetworkManager adapter and no `nmcli` pattern to copy. A new `wifi/nm.py` is greenfield.
- Other `hostname -I` copies (`livemusic.py:899`, `m78rpm.py:915`, `utils.py:104`, `serve_options.py:712`) are classic or upstream. Leave them alone.
- Existing runner patterns to follow:
  - `app.run_argv(argv)` (`:82`): no shell, `stdin=DEVNULL`, output dropped. It returns `CompletedProcess`. nmcli needs captured stdout, so `wifi/nm.py` needs its own runner. Follow `InfoReaders`' `run=subprocess.run` (`:312`, `capture_output=True, text=True, timeout=READ_LIMIT, check=False`, and `except OSError`).
  - Logging style: `type(e).__name__` plus `_code(e)` only (`app.py:462`, `:443-450`), never the message or traceback. The tests assert this (`test_r1__an_error_that_ends_a_thread_logs_its_type...`, `test_ui_app.py:1440`, with the `SECRETKEY` canary). A new secrets test can copy the same canary technique (`UrlError`, `r1_log_has_only_type_and_code`, `:1425-1437`).
- `POWER_ARGV` (`app.py:51`) is the pattern for the "literal argv, no shell, matches the sudoers rules" idea. nmcli goes through polkit, not sudo, so no sudoers line is needed.
- `updater.py:737`: `STATUS_TEXTS["offline"] = "No network"` (shown by `_do_update` when `_wait_ip` is empty). It is unaffected by this build, except that `_wait_ip`'s `get_ip` must not accept the hotspot address.

## Traps (summary)

1. **`screens.py` may not import `segno`.** Its import set is pinned by an exact-equality test. Pass the QR matrix in.
2. **`states.py` and `menus.py` may not import `timemachine.wifi`.** Only `app.py` and `adapters.py` may.
3. **`_confirm_choose` has an implicit `else` for shut down.** Add an explicit `"wifi"` branch before touching `CONFIRMS`.
4. **`main_rows` indexes `values[name]`.** A missing row text raises a `KeyError`. The `S10*` references, the row-count docstring and any test that counts rows must be updated.
5. **`_load` uses real-time `self._stop.wait(IP_RETRY)`.** The 90 s rule needs the injected `clock` and `sleep`, or tests need a way around the real wait. `ui_fakes.AppClock` is the fake clock (`test/ui_fakes.py`). I did not read its interface.
6. **No input exists during boot.** A Stop hint on a boot-time Setup screen would be false. Show it only for menu-started setup.
7. **State returns.** `on_ip` and `on_collecting` only work from `boot`/`loading`/`collecting`. Setup states need a path back, and `_boot_at`/`_slow` do not reset.
8. **`_player_stopping()`** treats `state == "power"` as no more saves. Do not use that state name for WI-FI.
9. **`SCREEN_NAMES` and `ui_samples.SCREENS`**, not `render_screens.py`, hold the screen list. References need raqm on the machine that makes them.
10. **New `App` constructor arguments** need defaults in `make_app` (`test_ui_app.py:610`) and in the menus rig, or all existing tests break.

## Not done

- `docs/UI.md` was not read (the dispatch asked for it). The brief refers to `docs/UI.md` for a new section "The phone page: adding a page", so that file will need an addition.
- I did not read `ui/anim.py`'s `Static` run or the renderer for a QR image path. I did not read how `ui-menu` executes commands (`app.py:802-860`). I did not read `test/ui_fakes.py`'s `AppClock` or the menu rig `th_menu_app`. I did not check `screens.main_menu` for hard-coded row counts. I did not verify QR dimensions against `segno`'s real output.
- Nothing needing a run was checked. No commands were run.
