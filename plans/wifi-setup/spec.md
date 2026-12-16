---
brief: plans/wifi-setup/BRIEF.md
briefSha256: 4ca76ac43c179668d89583ad631815713c7c5cbb8d60d82139482e0a65215296
validationSha256: 310a021666aa930f29003cb452bc25ef35ac8cdb31bcc22f179847382959bc2b
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: wifi-setup (build 7)

size: standard
build-type: feature

release: timemachine/wifi/
release: timemachine/ui/
release: timemachine/bin/trixie/
release: setup.py
release: requirements.txt
release: requirements.lock.txt
release: tools/render_screens.py
release: docs/
release: README.md
release: agents/IMPLEMENTATION.md
release: test/
release: DEVELOP.md
Ungated: none

test-file: test/test_wifi_setup.py
test-file: test/test_wifi_nm.py
test-file: test/test_wifi_web.py
test-file: test/test_wifi_packaging.py

Close limit: expected to exceed; Close cites the validator's run (R5).

Cites `MEMO.md` (owner answer "As recommended": 1a, 2a, 3b, 4a, 5a, 6a) and the brief's Rulings 1-12; neither is reopened.
`release: requirements.lock.txt` stays in the list (brief) but the file is not changed (D-267). `release: DEVELOP.md` is memo 2a.

## TLDR
- New stdlib package `timemachine/wifi/` (+ `segno==1.6.6`): `nm.py` (nmcli adapter), `backup.py`, `qr.py`,
  `setup.py` (the setup state machine, own thread), `web/` (router, layout, server, `setup.py` page).
- At boot `App._load` hands the network wait to `Setup.boot()`: health check, restore from backup, 90 s wait,
  then an open hotspot `TimeMachine-XXXX` + captive page on 10.42.0.1:80; every 300 s a quiet retry of the saved network.
- Setup never runs while another network (Ethernet) is up, so hotspot clients reach only the box (RB5).
- "Has a network" comes from NetworkManager (non-hotspot device with an address), never `hostname -I`.
- New Controller state `setup` and screens S21a-S21k + S13e; menu row WI-FI after INFO with an S13 confirm.
- Memo 3b deviates from ruling 4 by the owner's choice: no "Scan again"; the list is from setup start and is
  refreshed in each 300 s retry. Memo 4a: a refused start shows a notice. Memo 5a: three profile deletes.
- `install_service.sh`: dnsmasq-base check, polkit rule, dnsmasq file (dotted temp + rename), `iw reg get`,
  `AmbientCapabilities=CAP_NET_BIND_SERVICE`. The five sudo lines are unchanged.

## Architecture

```
 ui-loader / ui-menu threads            wifi-setup thread (menu) or ui-loader (boot)
 ┌──────────── App (ui/app.py) ─────┐   ┌──────── Setup (wifi/setup.py) ────────┐
 │ _load ── Setup.boot(stop) ───────┼──▶│ state machine, injected clock/wait     │
 │ _wait_ip ── Setup.address() ─────┼──▶│ post(("wifi", event, *args)) ──────────┼──▶ App inbox ─▶ Controller.on_wifi
 │ _do_wifi("menu"|"stop") ─────────┼──▶│ start_from_menu() / leave()            │      (states.py, data only)
 │ stop() ── Setup.close() ─────────┼──▶│                                        │
 └──────────────────────────────────┘   │ seam: networks() status() seen() join()│◀── web/setup.py page handlers
                                        │ nm: Nmcli(run) ─▶ nmcli argv, no shell │    (web/server.py ThreadingHTTPServer
                                        │ backup.json (0600, atomic)             │     on 10.42.0.1:80, wifi-web thread)
                                        └────────────────────────────────────────┘
```
Import bounds (discovery, pinned by tests): only `ui/app.py` and `ui/adapters.py` import `timemachine.wifi`
(`test_ui_app.py:3538-3633`); `ui/states.py` and `ui/menus.py` take setup facts as data (`test_ui_menus.py:21-70`);
`ui/screens.py` imports stay exactly as pinned (`test_ui_screens.py:197-204`), so it gets the QR as a matrix and never
imports segno. `timemachine/wifi/` imports nothing from `timemachine.ui`. `web/` imports only stdlib and its siblings.

### Setup state machine (`wifi/setup.py`)
Timers: `SETUP_AFTER = 90.0`, `RETRY_SAVED = 300.0`, `PHONE_WINDOW = 300.0`, `TRY_SAVED = 30` (nmcli `--wait`),
`JOIN_WAIT = 30`, `NET_POLL = 2.0`, `TICK = 1.0`, `JOIN_GRACE = 1.0`. All read the injected clock. Every wait is the injected
`wait(event, seconds) -> bool` (default `event.wait`; `event` is boot's `stop` or the menu thread's halt, set by `close()`),
so a set event ends the wait at once: server stopped, hotspot down, `boot()` returns `""` / the thread ends. A running
nmcli call finishes first (60 s timeout). Tests inject a `wait` that advances `AppClock` and returns `event.is_set()`.

| State | Event or timer | Action | Next |
|---|---|---|---|
| checking (boot) | entry | `connection down gizzstream-setup` if active (left by a crash); health check | — |
| checking | ≥1 good Wi-Fi profile | — | waiting |
| checking | none good | — | restoring |
| restoring | entry | 5a(i): delete listed Wi-Fi profiles with an empty file; add each backup entry (keyfile); scan; `up` the newest in range; `os.sync()` | — |
| restoring | ≥1 entry added | — | waiting |
| restoring | no backup, or no entry added | — | starting |
| waiting | NM network address found (poll `NET_POLL`) | refresh backup | online |
| waiting | `SETUP_AFTER` since waiting began, no address | — | starting |
| starting | menu origin and `network_address(skip_dev="wlan0")` ≠ `""` (RB5) | post `refused("menu","cable")`; nothing else runs | off |
| starting | entry (boot or menu) | scan and keep the list; ensure + up hotspot; start server | hotspot; post `setup` |
| starting | any step raises `NmError`/`OSError` | stop server, hotspot down; post `refused(origin,"install")` (4a) | boot: waiting (new 90 s); menu: leaving |
| hotspot | first page GET this session | — | hotspot; post `phone` |
| hotspot | `join()` accepted | wait `JOIN_GRACE` (response flushes) | joining |
| hotspot | `leave()` (menu origin) | — | leaving |
| hotspot | `RETRY_SAVED` since hotspot up or last retry, a saved Wi-Fi profile exists, no page hit in `PHONE_WINDOW` | — | retrying; post `trying` |
| hotspot | a non-hotspot network appears (Ethernet; poll `NET_POLL`) | stop server, hotspot down | boot: online; menu: post `refused("menu","cable")`, leaving (RB5) |
| joining | entry | post `joining`; stop server; hotspot down; `add`; `up --wait JOIN_WAIT` | — |
| joining | `up` exit 0 and an address | 5a(iii) delete other profiles with this SSID; `os.sync()`; refresh backup; post `joined` | boot: online; menu: off |
| joining | any failure | 5a(ii) delete the profile just added; `os.sync()`; record failure for the page; post `failed` | starting |
| retrying | entry | stop server; hotspot down; scan (refreshes the page list, 3b); `device connect wlan0 --wait TRY_SAVED` | — |
| retrying | joined with an address | refresh backup | boot: online; menu: off, post `left` |
| retrying | not joined | — | starting |
| leaving | entry | stop server; hotspot down; `device connect wlan0 --wait TRY_SAVED` (if a saved profile exists) | off; post `left` |
| online | — | `boot()` returns the address | (end) |
| off | — | thread ends | (end) |

A step that times out or raises in `joining`/`retrying`/`leaving` follows the failure row; nothing raises out of the thread
(an unexpected error is logged by type and code and ends in `off`, after hotspot down).

### Controller view (`ui/states.py`)
Messages `("wifi", event, *args)`; `on_wifi(event, *args)` ignores an event that does not fit the state.

| Event | Controller | Screen |
|---|---|---|
| `setup(ssid, matrix, origin)` | enter `setup` (view `qr`), remember facts | S21a/S21c QR, alternating every `SETUP_SWAP = 6.0` s with S21b text |
| `phone()` | view `phone`, alternation stops | S21d |
| `joining(net)` | view `joining` | S21e |
| `joined(net)` | view `joined` for `JOINED_SECONDS = 3.0`; then menu: Dial; boot: Loading when `ip` has come | S21f |
| `failed(net)` | notice `REFUSED_SECONDS` (4.0), `left="setup"` | S21g |
| `trying()` | view `trying` | S21j |
| `refused(origin, reason)` | notice 4.0 s, `left="boot"` (posts S01b, `_slow=True`, `_boot_at` reset) or `"dial"` | `install`: S21h; `cable`: S21k |
| `left()` | menu origin, in `setup`: Dial; elsewhere ignored (e.g. after a `cable` notice) | — |
`on_ip` also accepts state `setup` with boot origin: during `joined` it waits out the 3 s, else it enters `loading` at once.
`PRESS["setup"] = {"stop": "_setup_stop"}`; it acts only for menu origin in views `qr`/`phone`, emits `("wifi","stop")`,
shows S21i, and takes no further control. No other control does anything in `setup`; no idle or sleep timer runs there.
`_player_stopping()` is also true in `setup`.

## Delta

**Added**
- `timemachine/wifi/__init__.py`, `timemachine/wifi/nm.py`:
  `class NmError(Exception)` (`step`, `code`; `str` is `"<step> (code <n>)"`, never argv or nmcli text).
  `run_nmcli(argv) -> (code, stdout)`: `subprocess.run(["nmcli", *argv], capture_output=True, text=True, timeout=60,
  env={**os.environ, "LC_ALL": "C"})`, no shell, no `check`; `TimeoutExpired` → code 3.
  Named tuples `Profile(name, uuid, filename, good)`, `Saved(ssid, password, hidden, security)`, `Network(ssid, signal, security)`.
  `class Nmcli(run=run_nmcli, stat=os.stat, listdir=os.listdir)` with:
  `wifi_profiles()`, `empty_netplan() -> tuple[str]`, `network_address() -> str`, `active_wifi() -> Profile|None`,
  `secrets(uuid) -> Saved|None`, `ssid_of(uuid) -> str`, `scan() -> tuple[Network]`, `mac() -> str`,
  `hotspot_up(ssid)`, `hotspot_down()`, `hotspot_active() -> bool`, `add(saved) -> uuid`, `up(uuid, wait) -> bool`,
  `connect_saved(wait) -> bool`, `delete(uuid) -> bool`. Exact argv in "Data and commands" below.
  `network_address(types=("wifi","ethernet"), skip_dev="") -> str` (types/`skip_dev` filter the devices below).
- `timemachine/wifi/backup.py`: `PATH = ~/.gizzstream/wifi-backup.json`, `MAX = 5`, `Entry(ssid, password, hidden,
  security, joined)`; `load(path) -> tuple[Entry]`; `remember(path, saved, now) -> bool`; `write(path, entries)`.
- `timemachine/wifi/qr.py` (the only segno import): `join_text(ssid) -> str`; `matrix(text) -> tuple[bytes, ...]`.
- `timemachine/wifi/setup.py`: `class Setup(nm, post, clock, *, wait=event_wait, backup_path=backup.PATH,
  make_server=web.make_server, sync=os.sync, wall=time.time, host="10.42.0.1", port=80)`; `event_wait(event, s) -> bool`.
  App side: `boot(stop: threading.Event) -> str`, `address() -> str`, `start_from_menu()`, `leave()`, `close()`.
  `address()` refreshes the backup (under a lock) when it returns a Wi-Fi address (`types=("wifi",)`) and it is the
  first such call since `boot()` returned or the previous call returned `""` (ruling 3, e.g. S19 recovered after load).
  Page seam: `networks() -> tuple[Network]`, `status() -> Status(state, network)` (`ready|joining|failed`),
  `seen()`, `join(ssid, password, hidden) -> "ok"|"busy"|"invalid"`. Test seam: `step(now)` (one pass of the table).
  `make(post, clock) -> Setup` (the real `Nmcli`). Thread name `wifi-setup`.
- `timemachine/wifi/web/__init__.py`: `PAGES = (setup,)`; `make_server(machine, host, port) -> PageServer` (each page
  module's `register(router, machine)`).
- `timemachine/wifi/web/router.py`: `Router.add(method, path, handler)`, `Router.handle(request) -> Response`
  (`Request(method, path, host, form)`, `Response(status, headers, body)`); unknown path or foreign host → 302.
- `timemachine/wifi/web/layout.py`: `page(title, body_html) -> bytes`: one HTML document, inline CSS from colour
  constants equal to `ui/theme.py`'s (a test compares them), touch targets ≥ 44 px, no external URL.
- `timemachine/wifi/web/server.py`: `PageServer(router, host, port)` with `start()`, `stop()` (`shutdown()` from another
  thread, then `server_close()`), `port` (the bound one); `ThreadingHTTPServer`, `daemon_threads = True`,
  `log_message`/`log_error` silenced, socket timeout 10 s, body cap 4096 B (413), thread `wifi-web`.
- `timemachine/wifi/web/setup.py`: `register(router, machine)`: `GET /` and the probe paths → the page
  (calls `machine.seen()`); `POST /join` → validates, `machine.join(...)`, answers the joining page. Contents in "Page".
- `timemachine/ui/screens.py` (no new imports): `setup_qr(matrix, hint=None)`, `setup_text(ssid, hint=None)`; the
  rest use `boot`/`notice`. QR: black on white, 3 px per module, 4-module white quiet zone; size from `len(matrix)`, never
  a constant (the 34-byte text is v3: 29 + 8 = 37 modules = 111 px, leaving 49 px of the 160 px width).
- Screens (in `test/ui_samples.py` `SCREENS`, `SCREEN_NAMES` 46 → 58, PNGs in `test/reference/ui/screens/`, each name
  in a `screens.py` docstring):
  S13e-confirm-wifi; S21a-setup-qr (boot, no hint); S21b-setup-text ("On your phone, join Wi-Fi" / name);
  S21c-setup-qr-menu (hint "Press Stop to go back"); S21d-setup-phone ("Pick your Wi-Fi on the phone");
  S21e-setup-joining ("Joining <network>" / "About 30 seconds"); S21f-setup-joined ("Connected to <network>");
  S21g-setup-failed ("Couldn't join <network>" / "Check the password on your phone");
  S21h-setup-refused ("Couldn't start Wi-Fi setup" / "Run install_service.sh once");
  S21i-setup-leaving ("Reconnecting" / "About 30 seconds"); S21j-setup-trying ("Trying saved Wi-Fi" / "About 30 seconds");
  S21k-setup-cable ("Couldn't start Wi-Fi setup" / "Unplug the network cable first", RB5).
  S21e/f/i/j are `Boot(("WI-FI","SETUP"), status, sub)`; S21g/h/k are notices titled "WI-FI".
- `test/wifi_fakes.py` (the one home of both fakes): `FakeNmcli` (scripted argv → (code, stdout); records calls; raises
  on unscripted argv, as `FakeSudo`); `FakeMachine` (the page seam, for web tests).
- Tests: `test/test_wifi_nm.py`, `test/test_wifi_web.py`, `test/test_wifi_setup.py`, `test/test_wifi_packaging.py`.

**Modified**
- `timemachine/ui/app.py`: `App(..., make_wifi=None)`; `self._wifi = make_wifi(self._post, clock) if make_wifi else None`.
  `_load`: with `_wifi`, `ip = self._wifi.boot(self._stop)` replaces the `get_ip` loop (`""` → return); without, as today.
  `_wait_ip`: with `_wifi`, polls `self._wifi.address()` instead of `get_ip`. `_receive`: `"wifi"` → `c.on_wifi(*a)`.
  `MENU_COMMANDS += ("wifi",)`; `_do_wifi(action)`: `"menu"` → `start_from_menu()`, `"stop"` → `leave()`;
  with no `_wifi` it posts `("wifi","refused","menu","install")`. `stop()` calls `self._wifi.close()` first. `main()` passes
  `make_wifi=wifi_setup.make`. `make_app` (`test_ui_app.py:610`) and `th_menu_app` keep working with the default.
- `timemachine/ui/states.py`: `on_wifi`, `_setup_stop`, `_row_wifi`, the `"wifi"` branch of `_confirm_choose`
  (`emit save`, `emit halt`, play state stop/track 0/pos 0 as `on_power`'s refusal, `emit ("wifi","menu")`, enter
  `setup`, post `Boot(("WI-FI","SETUP"), "Starting setup", "One moment")`), `on_ip` (above), `_return` to `"boot"` and
  `"setup"`, `_step_screens` (swap, joined), `PRESS`/`TURN` rows for `setup` (TURN: none), constants
  `SETUP_SWAP`, `JOINED_SECONDS`. `_confirm_choose` no longer falls through to Shut down for an unknown `what`.
- `timemachine/ui/menus.py`: `MAIN` gains `("WI-FI","wifi")` after INFO (11 rows); `main_rows` value
  `"WI-FI": "Set up a network"`, docstring "eleven rows"; `CONFIRMS["wifi"] = ("Wi-Fi", "Set up Wi-Fi?",
  "Music stops while you set up Wi-Fi", "Set up")`. S10 references (`S10a/b/c`) re-rendered for the new row.
- `timemachine/bin/trixie/install_service.sh` (after the sudo rule's echo, before `install_unit`; header gains
  "run once on every box after this release"): (1) `dpkg -s dnsmasq-base`, else `sudo apt-get install -y dnsmasq-base`,
  prints which happened, plain failure message + exit 1; (2) polkit rule; (3) dnsmasq file; (4) prints
  `iw reg get 2>&1 | head -3 || true` (or "iw not found"); an `iw` or `head` failure never aborts the installer.
  (2) and (3): `sudo mkdir -p` the folder, write `<dir>/.<name>.new`, chmod 0644, `mv -f` onto the name; on failure
  remove the temp, print "The Wi-Fi setup files were not installed and the units were not changed.", exit 1. `rule_text` and the five sudo lines are byte-identical.
- `timemachine/bin/trixie/timemachine.service` `[Service]`: a `#` comment line ("Port 80 for the Wi-Fi setup page,
  still as your user"), then `AmbientCapabilities=CAP_NET_BIND_SERVICE`.
- `setup.py`: `package_dir`/`packages` gain `timemachine.wifi` and `timemachine.wifi.web` (1a); `install_requires` gains
  `"segno==1.6.6"`. `requirements.txt` gains `segno==1.6.6`. `DEVELOP.md:47` venv line gains `segno==1.6.6` (2a).
- Tests: `test/test_ui_screens.py` (names, count 58), `test/ui_samples.py` (QR from `timemachine.wifi.qr`, no literal
  matrix), `test/test_ui_menus.py` (row counts, S10 references, confirm), `test/test_ui_app.py` (import bound list
  unchanged; wiring), `test/test_updater.py` (installer rig: fake `dpkg`, `iw`, and `head` among the rig's PATH tools;
  `RULE_STEPS`, `[Service]` list at `:2350-2367`, install order).
- Docs: `docs/Trixie Setup.md` (new `## Wi-Fi setup`: what the box does, ~2.5 min from power-on with no network
  (network-online wait), classic UI has none (ruling 11), no setup while a cable is in (RB5), the open-hotspot
  residuals, installer order and printed text at 207-229, menu list 389-391, line 115); `docs/ARCHITECTURE.md` (`:185` → "after the Restart screen is on the panel (at most 5 s)",
  Files on disk + `wifi-backup.json`, Updates `:117` installer re-run, Menus, import rule `:38`, Threads table:
  `wifi-setup`, `wifi-web`); `docs/UI.md` (new H2 "The phone page: adding a page" after "The menus": files to add,
  `register(router, machine)`, the seam methods, what must not change; screens table 245-259; app screens 610-653;
  menus table 754); `docs/CODEMAP.md`; `docs/TECHSTACK.md` 30-33; `docs/DEPENDENCIES.md` (segno row, `dnsmasq-base`
  apt); `docs/CONTEXT.md` (`:44` menu list, `:55` "Not live" line); `README.md` (one line under the upstream WiFi text at
  `:98`: on Trixie gizz the box makes a setup hotspot, see `docs/Trixie Setup.md`); `agents/IMPLEMENTATION.md`
  (entry at the top of the change log).

**Removed**
- Nothing. `timemachine/connect_network.py`, `bin/connect_network.service`, `requirements.lock.txt` are untouched.

## Data and commands
- Health: `nmcli -t -f NAME,UUID,TYPE,FILENAME connection show`, parsed honouring `\:` escapes; keep TYPE
  `802-11-wireless`, drop NAME `gizzstream-setup`; `good` = FILENAME exists and `st_size > 0`. `empty_netplan()` lists
  0-byte `*.yaml` in `/etc/netplan/` (logged by name only; never deleted).
- Network address: `nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device status`; devices of TYPE in `types`, DEVICE ≠
  `skip_dev`, STATE `connected`, CONNECTION ≠ `gizzstream-setup`; first `nmcli -e no -g IP4.ADDRESS device show <dev>`
  value without `/prefix`. `""` when none. The hotspot's `10.42.0.1` therefore never counts.
- Secrets: `nmcli -s -e no -g 802-11-wireless.ssid,802-11-wireless-security.key-mgmt,802-11-wireless-security.psk,802-11-wireless.hidden connection show <uuid>`.
- Scan: `nmcli -t -f SSID,SIGNAL,SECURITY device wifi list --rescan yes`; drop empty SSID; dedupe by SSID keeping the
  strongest; sort by signal desc; security `--`/empty → `none`; contains `WPA3` without `WPA2`/`WPA1` → `sae`;
  contains `WPA` → `wpa-psk`; anything else (WEP, `802.1X`) dropped (route-back RB1). A failed scan keeps the old list.
- Hotspot ensure: `-e no -g 802-11-wireless.ssid connection show gizzstream-setup`; code 10 → `connection add type wifi
  ifname wlan0 con-name gizzstream-setup autoconnect no ssid <name> 802-11-wireless.mode ap 802-11-wireless.band bg
  802-11-wireless.channel 6 ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled`; another SSID →
  `connection modify gizzstream-setup 802-11-wireless.ssid <name>`; then `connection up gizzstream-setup`.
  Down: `connection down gizzstream-setup` (code 10 = already down, fine). Name: `TimeMachine-` + last 4 hex of
  `-e no -g GENERAL.HWADDR device show wlan0`, upper-case, colons removed.
- Add: `connection add type wifi ifname wlan0 con-name <ssid> ssid <ssid>` + `wifi-sec.key-mgmt wpa-psk|sae
  wifi-sec.psk <pw>` (not for `none`) + `802-11-wireless.hidden yes` (hidden). The UUID is parsed from
  `Connection '<name>' (<uuid>) successfully added.`. Up: `--wait <n> connection up <uuid>`. Saved: `--wait 30 device
  connect wlan0`. Delete: `connection delete <uuid>`. Exit codes: 0 ok; others are a failure, logged as step + code.
- Backup JSON: `{"version": 1, "networks": [{"ssid": str, "password": str|null, "hidden": bool, "security":
  "wpa-psk"|"sae"|"none", "joined": int}]}`; ≤ 5, newest first, one entry per SSID. `load` returns `()` for a missing,
  unreadable or invalid file (logged by type) and drops invalid entries. `remember` writes only when the in-use profile's
  `Saved` differs from that SSID's entry or that entry is not first; it then moves it first with `joined = wall()`.
  Write: `mkstemp` in the folder (0600), write, fsync, `os.replace`, fsync the folder; folder made 0700 if missing.
- QR text: `WIFI:T:nopass;S:<ssid with \ ; , : " escaped>;;`; `segno.make(text, micro=False, error='L',
  boost_error=False)`; `matrix` returns rows of 0/1 bytes, no quiet zone.

### Page (`web/setup.py`, via `web/layout.py`)
- `GET /`: title "Wi-Fi setup"; status line from `status()` ("Couldn't join <network>. Check the password." after a
  failure); "Networks found when setup began" (3b) as radio rows, strongest first, lock mark for secured; "My network
  isn't listed" (name field, sets hidden); password field (`type=password`, `maxlength=63`) with a show/hide checkbox
  (8 lines of inline JS, no framework); Join button. Every SSID is `html.escape`d. The password is never echoed back.
  The form's action is absolute, `http://<bound address>/join`, on every page served (probe paths on a foreign host too).
  Bound address = `host`, plus `:<port>` when the port is not 80.
- Probe paths, on any host, answered with the page (200): `/hotspot-detect.html`, `/library/test/success.html`,
  `/generate_204`, `/gen_204`, `/ncsi.txt`, `/connecttest.txt`. `GET /` on the bound address → the page. Anything else
  (another path, or `/` on another host) → `302 Location: http://<bound address>/`. "On the bound address" compares the
  Host header's host part, any `:port` stripped, with the bound host (`10.42.0.1` and `10.42.0.1:80` both match).
- `POST /join` (Host on the bound address, as above; `application/x-www-form-urlencoded`, ≤ 4096 B, else 400/413):
  fields `ssid` (1-32 UTF-8 bytes, no control chars), `password`, `hidden`. WPA/SAE: 8-63 characters; open: empty;
  a typed name: empty → open, else WPA rule. Invalid → the page again with "The password must be 8 to 63 characters"
  (or the matching message), `join` not called. `busy` → "The box is already joining a network". `ok` → "The box is
  joining <network>. Your phone will leave this Wi-Fi. Look at the box's screen."

## Requirements
Tests named per requirement. "Fake" = `FakeNmcli` + `AppClock` (`test/ui_fakes.py:129`); no real network or sleep > a few ms.
- R1 (ruling 1) `nm.py` parses profiles (escaped `\:` names, both keyfile and `/run/` netplan filenames), scan
  (dedupe, order, security mapping, drop WEP/802.1X), network address (hotspot and loopback excluded, Ethernet counted),
  add/up/delete argv exactly as above; a failing step raises `NmError` whose text has no argv. `test/test_wifi_nm.py`
- R2 (ruling 2) Health: no Wi-Fi profile, or only 0-byte files → restoring; a good profile → waiting; 0-byte netplan
  names logged. Restore: 5a(i) deletes only listed Wi-Fi profiles with an empty file, adds each entry, ups the newest in
  range, calls `sync`; no backup or nothing added → starting at once. `test/test_wifi_setup.py`
- R3 (ruling 2) Timing: good profile, no address → starting at 90 s, not at 89.9; an Ethernet address before 90 s →
  online, never starting; the hotspot's address (device `connected` on `gizzstream-setup`) never ends waiting or setup.
  `test/test_wifi_setup.py`
- R4 (ruling 2, memo 6a) Retry: at each 300 s tick with a saved profile and no page hit in 300 s → retrying (server
  stopped, hotspot down, rescan, `device connect`), back to starting if none joins; skipped when `seen()` came < 300 s
  ago; never with no saved profile; same for menu origin, which ends with `left` on a join. `test/test_wifi_setup.py`
- R5 (ruling 3) Backup: 0600 file via temp in the same folder + `os.replace` + folder fsync; ≤ 5, newest first, one
  per SSID; `remember` writes only when changed; invalid file → `()`; restore adds keyfile profiles and calls `sync`.
  After `boot()` returned: the first `address()` with a Wi-Fi address refreshes the backup once; repeated calls do not;
  `""` then a Wi-Fi address refreshes again; an Ethernet-only address does not. `test/test_wifi_nm.py` (backup module),
  `test/test_wifi_setup.py` (restore, `address()`)
- R6 (rulings 1, 3) Secrets: the whole flow (restore, join fail, join ok, backup refresh) with password `S3cret-pass!`;
  it is in no log record (message or args, any level), in no file under the test home except `wifi-backup.json`, in no
  HTTP response, and not in any `NmError` text. `test/test_wifi_setup.py`
- R7 (ruling 4) Hotspot: added once with the exact argv, modified when the SSID differs, kept between runs, absent from
  health and backup; name from the MAC; a crash-left hotspot is taken down at `boot()`. `test/test_wifi_nm.py`,
  `test/test_wifi_setup.py`
- R8 (ruling 4, memo 3b) The page has no "Scan again" and says the list is from when setup began; the list after a
  retry is the retry's scan. `test/test_wifi_web.py`, `test/test_wifi_setup.py`
- R9 (rulings 5, 8) Page, real `PageServer` on `127.0.0.1:0` with `http.client`: list order and lock marks; hidden
  network; short password refused on the page (no `join`); one Join posts once (`join` called once; a second while
  joining → busy); unknown host/path → 302 to `http://127.0.0.1:<port>/`; iOS and Android probe URLs → 200 page;
  a probe page fetched with Host `captive.apple.com` has form action `http://127.0.0.1:<port>/join`; `POST /join` with
  Host `127.0.0.1` and `127.0.0.1:<port>` accepted, `evil.example` and `evil.example:<port>` refused (no `join`);
  oversize body → 413; SSID `<script>` escaped; colours equal `ui/theme.py`; no `https://` in the page HTML and every
  `http://` URL in it is the bound address; `stop()` frees the port. `test/test_wifi_web.py`
- R10 (ruling 6, memo 5a) Join flow: ok → post `joining`, `joined`; 5a(iii) other same-SSID profiles deleted, older
  others kept; `sync` called; backup refreshed. Wrong password (`up` exit 4) → 5a(ii) only the new profile deleted;
  `failed` posted; hotspot and server back; the page shows "Couldn't join". `test/test_wifi_setup.py`
- R11 (memo 4a) Refused start (hotspot `up` fails, or the server cannot bind) → `refused` posted; boot: waiting with a
  new 90 s window; menu: leaving then `left`. Controller shows S21h 4 s, then S01b (boot) or Dial (menu).
  RB5: a menu start with an Ethernet address (Wi-Fi on wlan0 not counted) → `refused("menu","cable")` and no hotspot,
  scan or server call; Ethernet appearing while a menu hotspot is up → server stopped, hotspot down, `refused("menu",
  "cable")`, leaving; same at boot → online. Controller shows S21k 4 s, then Dial; a later `left` is ignored.
  `test/test_wifi_setup.py`, `test/test_ui_menus.py`
- R12 (ruling 7) Menu: WI-FI row after INFO with "Set up a network"; S13e confirm with CANCEL selected; CANCEL returns
  to the menu; confirm emits `save`, `halt`, `("wifi","menu")` and shows "Starting setup"; Stop on S21c emits
  `("wifi","stop")` and shows S21i, then `left` → Dial; Stop does nothing on S21a (boot) and the hint is absent there;
  joined from the menu → S21f 3 s → Dial. `test/test_ui_menus.py`
- R13 (ruling 6) Controller views: S21a/S21b alternate every 6 s; `phone` stops it; `joined` at boot → Loading after
  3 s even if `ip` came first; `failed` → S21g 4 s → Setup. `test/test_ui_menus.py`
- R14 (ruling 6) Screens: the 12 new names render at 160x128 and match their PNGs; the QR area equals `qr.matrix` of
  `join_text("TimeMachine-AB12")` at 3 px/module with a 4-module white border, its size computed from `len(matrix)`
  (37 modules, 111 px here; no constant 99); `screens.py` imports unchanged.
  `test/test_ui_screens.py`, `test/test_wifi_setup.py` (matrix vs `segno.make`)
- R15 (build 6) App: with a fake `make_wifi`, `_load` posts `("ip", addr)` from `boot()`; `_wait_ip` uses `address()`
  and gives "No network" after 10 s with only the hotspot up; `_do_wifi` routes; `stop()` calls `close()`; the build 6
  "No network" tests (`test_ui_menus.py:2026,2038,2046`) stay green; import bounds unchanged. A real `Setup` on
  `FakeNmcli` with a fake `wait` that advances `AppClock`: `boot(stop)` returns the address scripted to appear at 30 s;
  with `stop` set by the fake `wait` once the hotspot is up, `boot()` returns `""`, the hotspot is down and the server
  stopped; `start_from_menu()` runs on thread `wifi-setup` to a retry join and posts `left`; with a `wait` that also
  blocks 10 ms real on the event, `close()` ends a menu thread in its hotspot state (joined within 1 s real time). `test/test_ui_app.py`, `test/test_wifi_setup.py`
- R16 (rulings 5, 9) Installer: `bash -n` passes; order sudo rule → dnsmasq-base check → polkit → dnsmasq → `iw` →
  units; polkit and dnsmasq written via `.<name>.new` then `mv -f`; polkit text names the user and exactly these
  action IDs, no wildcard: `org.freedesktop.NetworkManager.network-control`, `.settings.modify.system`,
  `.wifi.share.open`, `.wifi.scan`, `.enable-disable-wifi` (each with the full prefix); dnsmasq text
  `address=/#/10.42.0.1`; a fake `iw` exiting 1 still lets the installer write the units and exit 0;
  `apt-get` only when `dpkg -s` fails; a refused write
  prints the plain message, removes the temp, writes no unit; the five sudo lines unchanged; `[Service]` gains the
  comment + capability line. `test/test_updater.py`
- R17 (memo 1a, 2a) Packaging: `setup.py` lists `timemachine.wifi` and `timemachine.wifi.web` in `packages` and
  `package_dir`, every folder under `timemachine/` with an `__init__.py` is listed, `segno==1.6.6` in
  `install_requires`, `requirements.txt` and `DEVELOP.md`'s venv line. `test/test_wifi_packaging.py`
- R18 (ruling 10, docs) `docs/ARCHITECTURE.md:185` corrected; `docs/UI.md` has "The phone page: adding a page";
  `docs/Trixie Setup.md` has "## Wi-Fi setup" naming the classic UI exclusion; string checks in
  `test/test_wifi_packaging.py`, content read by the reviewer (Phase 6).

## Threats (STRIDE; sensitive surface: Wi-Fi passwords, polkit, port 80, a system install script)
| Threat | Vector | Mitigation | Test |
|---|---|---|---|
| S | Anyone in radio range joins the open hotspot and submits a network | Hotspot only while setup runs; the box screen names the network it joins; accepted by ruling 4 (open) | R10 |
| S | Anyone in range submits a typed SSID with an empty password: the box joins their open network, puts it first in the backup and deletes same-name profiles (5a iii) | Accepted residual of ruling 4 (an open hotspot, setup only, by the owner's ruling); the box screen names the network; no new behaviour | — |
| S | DNS rebinding / a foreign page posting to `/join` | `POST /join` needs the Host's host part = bound host; other hosts get 302 | R9 |
| E | Open-hotspot clients reach the LAN or internet through the box: `ipv4.method shared` always turns on forwarding + NAT (discovery-notes-external.md:67-68) and has no setting this build can test on a Mac to stop it | Setup never runs beside another uplink (RB5): boot setup starts only with no address and ends when one appears; menu setup is refused while Ethernet has an address and ended when one appears; wlan0's own client link is down while it is the AP | R3, R11 |
| T | Edited `wifi-backup.json` injects nmcli options | Strict schema; SSID 1-32 bytes, no control chars; security allowlist; argv list, no shell; each value after its keyword | R5, R1 |
| T | Half-written backup or installer file after power loss | temp + fsync + rename + folder fsync; installer `.new` + `mv -f`; polkit/dnsmasq ignore dot names | R5, R16 |
| R | Can't tell what setup did | Log each step + exit code, profile names only; never argv, password or nmcli text | R6 |
| I | Password in logs, errors, page, files | `NmError` carries step + code; never `str(e)` of subprocess errors; page never echoes it; backup 0600 in a 0700 folder; argv exposure for a moment accepted (ruling 3) | R6 |
| I | Password sniffed on the open hotspot (plain HTTP) | Accepted residual of ruling 4: radio range, setup window only; noted in `docs/Trixie Setup.md` | — |
| I | Neighbour SSID with HTML | `html.escape` on every SSID | R9 |
| D | Flood or slow-loris on port 80 | daemon threads, 10 s socket timeout, 4 KiB body cap, `join` busy while joining, scans only at start/retry | R9 |
| E | polkit rule too broad | User only (name passes `plain_user_name`, so it cannot break out of the JS string), five exact action IDs | R16 |
| E | Port-80 capability | `CAP_NET_BIND_SERVICE` only, ambient for the user's service; server binds 10.42.0.1 only and only in setup | R16, R9 |
| E | dnsmasq file | Static text, applies only in shared mode | R16 |
Compliance: none applies (personal device). Security tests: R6, R9 (escape, host, size), R16.

## Out of scope (each asserted absent from the diff)
- Playback controls on the page, `remote.py`, any page beyond `setup.py` (ruling 8).
- "Scan again" on the page (memo 3b).
- Changes to `timemachine/connect_network.py`, `bin/connect_network.service`, upstream units, `livemusic.py` (classic UI).
- Changes to `requirements.lock.txt` (D-267), to `rule_text`/the five sudo lines, to the Restart path (`RESTART_*`,
  `_restart`), to `Wants=`/`After=network-online.target`, and any `NoNewPrivileges` line.
- HTTPS / port 443, a hotspot password, 5 GHz, deleting `/etc/netplan` files, `comitup`, `cherrypy` use.
- Any path outside the release list (`Ungated: none`).

## Decisions beyond the brief (route-backs; default applies unless the owner changes it)
- RB1. WEP and enterprise (802.1X) networks are not listed on the page: this page cannot join them. Default: not listed.
- RB2. During a 300 s retry the box shows S21j "Trying saved Wi-Fi" instead of the QR (the hotspot is down). Default: yes.
- RB3. A boot-started setup ends by itself when a non-hotspot network appears (Ethernet plugged in) and the box loads
  shows. Default: as stated. (Menu-started setup: RB5.)
- RB4. Stop on Setup returns to Dial even when the saved network doesn't join within 30 s (S19 shows on the next load).
  Default: yes (ruling 7's "if there is one" read as best effort).
- RB5. Setup never offers forwarding: the open hotspot's clients reach only the box. WI-FI from the menu is refused
  with S21k ("Couldn't start Wi-Fi setup" / "Unplug the network cable first") while Ethernet has an address, and a
  menu-started setup ends the same way if Ethernet comes up. Removing NM's NAT instead is not specified: shared mode
  always forwards, and no other route can be tested on a Mac with the fake nmcli. H6 therefore runs on Wi-Fi only,
  Ethernet unplugged (the brief's table said either). Default: refuse and end, as stated. Alternative: allow it and
  record forwarding as an accepted residual.

## Unverified until the H checks (discovery)
Keyfile vs netplan on `connection add` (H2-H4); polkit for `-s` secrets (H1); scan drop in AP mode (avoided by 3b);
dnsmasq `/#/` catch-all and the Android probe classification (H4). H1-H7 are the brief's owner checks; H6 now runs
with Ethernet unplugged (RB5), H4 names the wrong password `wrongpass1`, and H5 gives the timing as the state table has it.

## Validation notes
- V1 runs `~/.venvs/gizzstream/bin/python`, outside the repo: an accepted read (review 14; no state, no env beyond `KEPT_ENV`).

</CRITICAL>
