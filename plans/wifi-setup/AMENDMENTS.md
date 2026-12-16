# Amendments: wifi-setup

Memo: `MEMO.md`, owner answer "As recommended" (1a, 2a, 3b, 4a, 5a, 6a). Brief Rulings 1-12 settled. Decisions continue from `plans/sonos-length/AMENDMENTS.md` (last D-266); the brief's "continue from the ui-menus AMENDMENTS" is out of date (ui-polish and sonos-length came after).

## Decisions made (Phase 2, architect)
- D-267. `requirements.lock.txt` stays unchanged though listed in `release:`. Reason: it is the dead upstream lock file (`docs/DEPENDENCIES.md:47`); segno goes in `setup.py` and `requirements.txt`.
- D-268. The hotspot is one fixed NetworkManager profile `gizzstream-setup` (autoconnect no, `10.42.0.1/24`, open, band bg, channel 6), added when missing, modified when its SSID differs, kept between runs, and left out of the health check and the backup. Reason: `device wifi hotspot` cannot make an open AP; a fixed name is easy to exclude and to take down.
- D-269. "Has a network" = a connected wifi/ethernet device whose connection is not `gizzstream-setup`, with an IPv4 address from `nmcli device show`. Reason: the hotspot's 10.42.0.1 must not count (brief trap); `hostname -I` cannot tell them apart.
- D-270. `App` gets `make_wifi=None` (factory `(post, clock, sleep) -> Setup`); with None, `_load` and `_wait_ip` behave as today. Reason: existing `make_app`/`th_menu_app` tests stay untouched; `main()` passes the real factory.
- D-271. The boot wait runs inside `Setup.boot(stop)` on the ui-loader thread; menu-started setup gets its own `wifi-setup` thread. Reason: the loader has ended when the menu starts setup (discovery).
- D-272. The machine exposes `step(now)`; tests drive it step-wise on `AppClock`. Reason: a thread looping on a fake sleep spins.
- D-273. Saved-network tries (300 s retry, Stop, after a refused menu start) use `nmcli --wait 30 device connect wlan0`; the restore uses `connection up` of the newest backup entry in range (ruling 3). Reason: NM picks the best saved profile itself; the hotspot profile has autoconnect no.
- D-274. The new profile's UUID is parsed from `connection add`'s "Connection '<name>' (<uuid>) successfully added." line, run under `LC_ALL=C`. Reason: memo 5a(ii) deletes exactly that profile; names can repeat.
- D-275. `nmcli` runs through `run_nmcli` (argv list, no shell, no `check`, timeout 60 s, `LC_ALL=C`); errors become `NmError(step, code)`. Reason: `CalledProcessError` text carries argv with the password (ruling 1).
- D-276. The Setup screen always alternates the QR screen (S21a/S21c) and the text screen (S21b) every 6 s. Reason: a 111 px QR (the 34-byte text is v3: 29 + 8 quiet-zone modules at 3 px; corrected by review finding 5, was "99 px, v2") leaves 49 px of the 160 px panel, too narrow for "TimeMachine-XXXX" at a legible size; ruling 6's fallback applies.
- D-277. The QR matrix is made in `wifi/qr.py` and passed to the controller in the `setup` message, then to `screens.setup_qr`. Reason: `screens.py` imports are pinned and only `app.py`/`adapters.py` may import `timemachine.wifi`.
- D-278. Backup: one entry per SSID; `joined` is set when an entry is written; an invalid file reads as no backup and is replaced at the next refresh. Reason: ruling 3's "newest first, up to 5" needs a dedupe key; a broken file must not block boot.
- D-279. Captive handling: probe paths on any host get the page; `/` on the bound address gets the page; everything else 302s to `http://<bound address>/`; `POST /join` needs Host = bound address. Reason: ruling 5, plus a DNS-rebinding guard.
- D-280. Installer temp names are `<dir>/.<name>.new` (leading dot). Reason: dnsmasq's conf-dir skips dot files and polkit reads only `*.rules`, so a half-written file is never read.
- D-281. The page's show/hide password is a checkbox with a few lines of inline JS. Reason: ruling 8 forbids a JS framework, not script; there is no no-JS way to switch an input's type.
- D-282. Page colours are constants in `web/layout.py`, asserted equal to `ui/theme.py`'s by a test. Reason: `timemachine/wifi/` stays free of `timemachine.ui` imports.
- D-283. Failure and refused notices reuse `REFUSED_SECONDS` (4.0 s); Joined stays `JOINED_SECONDS = 3.0` (ruling 6). Reason: precedent of the Restart refusal notice.
- D-284. Extra test files `test/test_wifi_nm.py`, `test/test_wifi_web.py`, `test/test_wifi_packaging.py` beside the brief's `test/test_wifi_setup.py`. Reason: parallel engineer tasks need files that don't overlap.

## Decisions made (Phase 3 review fix, architect)
- D-285. The page's form action is absolute, `http://<bound address>/join`, on every page served, probe pages under a foreign Host included (review 2). Reason: phones post the captive sheet with the probe's Host, which `/join` refuses.
- D-286. "On the bound address" compares the Host header's host part with any `:port` stripped; the bound address carries `:<port>` only when the port is not 80 (review 8). Reason: tests bind `127.0.0.1:0`; the box serves on port 80.
- D-287. Every wait in `Setup` is an injected `wait(event, seconds) -> bool`, default `event.wait`, so `stop` (boot) or `close()` (menu) ends it at once; `make_wifi`/`make` take `(post, clock)`, no `sleep` (review 4). Reason: a real `time.sleep` loop ignores `_stop`; a fake `wait` that advances `AppClock` lets `boot()` and `start_from_menu()` be tested without spinning (refines D-272).
- D-288. RB5's checks use `Nmcli.network_address(types, skip_dev)`: at a menu start `skip_dev="wlan0"` (its client link drops when the AP comes up), in the hotspot state the default. A cable refusal is `refused(origin, "cable")` with notice S21k; the 4a refusal becomes `refused(origin, "install")` (review 3). Reason: one event and one notice path; the reason picks the text.
- D-289. `Setup.address()` refreshes the backup, under a lock, when it returns a Wi-Fi address and it is the first such call since `boot()` returned or the previous call returned `""` (review 10). Reason: ruling 3's "each time the box gets an address on Wi-Fi", including S19 recovery after load.
- D-290. The installer's `iw reg get 2>&1 | head -3 || true` never aborts it; the `test_updater.py` rig gains `head` (review 7). Reason: the line is information only.
- D-291. `FakeNmcli` and `FakeMachine` live only in `test/wifi_fakes.py`, written by T1; T2 and T4 depend on T1; `test/ui_samples.py` builds the QR with `timemachine.wifi.qr` (review 9). Reason: one home for each fake; R14 compares with the real matrix.
- D-292. QR sizes in `screens.py` and R14 come from `len(matrix)`, never a constant (review 5). Reason: the version follows the text length.
- D-293. Owner checks: H4 names a wrong password of 8+ characters (`wrongpass1`); H5 says about 30 s after "Still looking" (90 s after program start); H6 runs with Ethernet unplugged (RB5) (review 1, 12; ruling 3). Reason: a correct build must pass them as written.

## Amendments
- A1 (D-294; card open item a, re-review 1+2). The cable check runs on every entry to `starting`, not only a menu start, and counts Ethernet only: `network_address(types=("ethernet",))` (no `skip_dev` needed there). Origin `menu` with an Ethernet address → `refused(menu, "cable")` (S21k), then `leaving`; origin `boot` with an Ethernet address → `online` (setup ends, no notice). A second Wi-Fi device never counts as a cable. Test: boot-origin return to `starting` with Ethernet up goes to `online` without bringing the hotspot up; a menu start with only a second Wi-Fi device's address is not refused. No `release:` line.
- A2 (D-295; card open item b, re-review 3). While the controller shows a refusal or failure notice (S21k, S21h), it stays in a `notice` hold for `REFUSED_SECONDS`; a `left` that arrives during the hold is kept and acted on when the hold ends (then Dial), never cutting the notice short. A `left` after the controller has left setup is ignored, as R11 says. Test: `refused` then `left` at 0.1 s → the notice is still on screen at 3.9 s, Dial at 4.0 s+. No `release:` line.
## Decisions made (Phase 5, engineers)
- D-296 (T5). `test/test_wifi_packaging.py` carries its own small setup.py AST reader, copied from `test_ui_engine.py`. Reason: that helper is private and there is no shared test module.
- D-297 (T5). The DEVELOP.md check finds the one line with both `-m venv` and `pip install`. Reason: pins the venv line without hard-coding line 47.
- D-298 (T5). `packages` in setup.py becomes a multi-line list. Reason: six entries exceed the line length.
- D-299 (T3). dnsmasq-base failure text: "dnsmasq-base is not installed and could not be installed. Run 'sudo apt-get install dnsmasq-base', then run this script again." Reason: the spec asked only for a plain message.
- D-300 (T3). On a Wi-Fi file failure both dotted temps go in one `sudo rm -f`. Reason: keeps the fake-sudo arm and pinned call list simple.
- D-301 (T3). `iw` is guarded by `command -v iw` plus `|| true`; a missing `iw` prints a message. Reason: no "command not found" noise.
- D-302 (T3). Fake `dpkg`/`iw` log to a shared `FAKE_EVENTS` file, not the sudo log. Reason: `sudo_calls()` still pins sudo calls only.
- D-303 (T3). The fake `mkdir -p` creates the polkit and dnsmasq folders. Reason: proves the installer makes them.
- D-304 (T1). `network_address` skips a device whose `device show` fails or has no address; a failing `device status` raises `NmError`. Reason: a device vanishing mid-call is normal.
- D-305 (T1). `hotspot_up` runs the spec's literal `connection up gizzstream-setup`, no `--wait`. Reason: exact argv; the 60 s runner timeout bounds it.
- D-306 (T1). `hotspot_ssid(mac)` is a module function in `nm.py`; `mac()` returns the raw address. Reason: `hotspot_up(ssid)` takes a ready name.
- D-307 (T1). `active_wifi()` uses `-t -f NAME,UUID,TYPE,FILENAME connection show --active` (first non-hotspot Wi-Fi); `hotspot_active()` uses `-e no -g NAME connection show --active`. Reason: spec named the methods, not the argv.
- D-308 (T1). `add()` raises `NmError("add", 2)` for a secured network with no password and `NmError("add", 1)` when no UUID is parsed. Reason: `NmError` needs a code.
- D-309 (T1). `up`, `connect_saved`, `delete` return bool and log only "step failed (code n)". Reason: spec signature; no argv in text.
- D-310 (T1). `secrets()` returns None for an invalid name, key-mgmt other than none/wpa-psk/sae, an empty or `<hidden>` password, or output not exactly 4 lines. Reason: such a profile cannot be backed up.
- D-311 (T1). Backup passwords: wpa-psk/sae 8–64 chars, no control chars; open networks store null. Reason: 64 covers a raw hex key.
- D-312 (T1). `valid_ssid` (1–32 UTF-8 bytes, no control chars) lives in `nm.py`, shared by backup and the page. Reason: one SSID rule.
- D-313 (T1). `remember(path, saved, now)` stores `int(now)` wall-clock as `joined`; a bad backup file logs a warning by exception type, a missing one logs nothing; `backup.PATH` from `expanduser("~")` at import, callers pass explicit paths. Reason: testable, quiet on first boot.
- D-314 (T1). `qr.py` tests live in `test/test_wifi_nm.py`; `test/wifi_fakes.py` holds a stand-in `Status(state, network)` namedtuple until T6 defines the real one. Reason: the spec lists no qr test file; T6 did not exist yet.
- D-316 (T2). Handlers take `(request, bound)`; `Router.add(..., any_host=False)` marks probe routes; `Router.bind(host, port)` is called by `PageServer.start()` after the bind. Reason: the bound address is known only after binding.
- D-317 (T2). The typed-name field is `typed`; non-empty `typed` overrides the `ssid` radio and means hidden (`hidden` still accepted). Reason: two fields cannot both be `ssid`.
- D-318 (T2). An SSID not in the page's list is joined as hidden with the typed-name password rule (empty = open, else 8–63). Reason: the list can be stale after a retry rescan.
- D-319 (T2). A listed open network with a non-empty password is refused ("This network has no password. Leave the password empty"); a password with a control character gets the 8-to-63 message. Reason: open means empty; NUL breaks argv.
- D-320 (T2). `PageServer` uses `socketserver.TCPServer.server_bind`, not `HTTPServer.server_bind`. Reason: the stock one does a reverse DNS lookup (35 s here) that would stall on the DNS-less hotspot.
- D-321 (T2). `serve_forever(poll_interval=0.05)`; request threads are daemons and tracked for `stop()`; HTTP/1.0 with `Cache-Control: no-store`; oversize bodies drained up to 16 KiB before 413; a handler exception gives an empty 500 logging only the exception type. Reason: fast joined `stop()`, uncached probes, clean errors.
- D-322 (T2). `test/test_wifi_web.py` is 449 lines (page + server cases in one file). Reason: the plan gives T2 one test file.
- D-323 (T4). S21d text splits into status "Pick your Wi-Fi" and sub "on the phone". Reason: the full phrase is 195 px against 155 px.
- D-324 (T4). QR centred at the top, 3 px/module, 4-module quiet border, Stop hint below; size from `len(matrix)`. Reason: fits the panel.
- D-325 (T4). Joined screen reads "Joined <net>" with an empty sub line. Reason: "Connected to <net>" truncated.
- D-326 (T4). A confirm note too wide for one line wraps to two lines at size 10 (wrap width 150); notes that fit are unchanged; the S13e note "Music stops while you set up Wi-Fi" wraps. Existing confirm test updated for the new position (5, 63). Reason: the note is 200 px at size 12.
- D-327 (T4). Setup notices use kind="setup"; a pending `left` is kept in `_Setup.left` and acted on when the notice ends. Reason: implements A2.
- D-328 (T4). After a boot-origin "Joined", the screen stays until `on_ip` enters Loading; a late `ip` during a boot-origin notice or the Joined hold is deferred (`ip_ready`). `_return("boot")` posts S01b, sets `_slow`, resets `_boot_at`; `_return("setup")` re-enters the code view. Reason: no screen flicker or lost ip.
- D-329 (T4). `_confirm_choose` returns early for an unknown confirm instead of falling through to Shut down. Reason: an explicit branch per confirm; an unknown one must never shut the box down.
- D-330 (T4). Sample network name "HomeNet"; menu counter "4/9" → "4/10"; screen table count 52 → 64 ("64 pictures"); 58 sample names = 58 PNGs (S10a–c re-rendered; S13e, S21a–S21k added). Reason: follows the new row and screens.
- D-331 (T6). In the hotspot state a menu-origin run ends only on an Ethernet address; a boot-origin run ends on any non-hotspot address. Reason: RB5 and A1 (Ethernet only, a second Wi-Fi device never counts) refine D-288's "default" for the menu; boot setup waits for any network (RB3).
- D-332 (T6). `leaving` calls `connect_saved` whenever a good saved profile exists, a cable refusal included; hotspot-down and server-stop run only if this run brought them up. Reason: A1's "then leaving"; a refusal makes no hotspot call.
- D-333 (T6). The restore deletes empty-file profiles only when the backup has entries to add back; with no backup it changes nothing and goes to `starting`. Reason: memo 5a(i) "before its network is added back".
- D-334 (T6). "Newest in range" = the first backup entry whose SSID is in the scan, or a hidden entry. Reason: a hidden network can't be seen in a scan.
- D-335 (T6). The 300 s retry timer resets at every tick, a skipped tick included. Reason: the spec's "each 300 s tick".
- D-336 (T6). A successful join writes the backup from the `Saved` it just built, not from `secrets()`. Reason: deterministic; no password read back.
- D-337 (T6). `NET_POLL` (2 s) pauses only in `waiting` and `hotspot`; other states chain without a pause. Reason: no `TICK` needed.
- D-338 (T6). `join()` answers "ok" only in `hotspot` with no join pending, else "busy"; the join is taken at the next pass, waits `JOIN_GRACE`, then `joining`; `leave()` is taken at the next pass (≤2 s). Security comes from the listed network; an unlisted one is hidden (empty = open, else wpa-psk); same password rules as the page. Reason: one join at a time.
- D-339 (T6). In `boot()`, an `NmError`/`OSError` reads as "no profiles"/"no address"; any other exception is logged by type only, the hotspot comes down, state `off`, `boot()` returns "". Reason: boot must never be blocked by setup.
- D-340 (T6). `close()` sets the halt event and joins the menu thread for up to 5 s (`CLOSE_JOIN`); it does not set the app's `stop`. `address()` tells Wi-Fi from Ethernet by a second `network_address(types=("wifi",))` call while armed. Reason: bounded shutdown; refresh only on Wi-Fi.
- D-341 (T6). `timemachine/wifi/setup.py` is ~425 lines; tests place `Setup` in a state through one helper (`Rig.begin`). Reason: one module owns the state table.
- D-342 (T7). The no-wifi boot retry loop moves unchanged into `_wait_boot_ip()`; `_load` uses `boot(self._stop)` when a setup exists. Reason: keeps `_load` flat, no-wifi behaviour identical.
- D-343 (T7). `stop()` calls `close()` only when a setup exists, after setting `_stop`/`_wake` and before the queue sentinels and joins. Reason: `close()` is bounded to 5 s.
- D-344 (T7). `_do_wifi` ignores an unknown action; with no setup a menu start posts `("wifi","refused","menu","install")`. Reason: never raise on the menu thread; the install notice is the existing refusal.
- D-345 (T7). `from timemachine.wifi import setup as wifi_setup` at module level in `app.py` only. Reason: import bounds.
- D-346 (orchestrator). R15's real-`Setup` scenarios are covered in `test/test_wifi_setup.py` (boot/menu/close tests); `test_ui_app.py` covers the fake-factory part. Reason: avoids duplicate rigs.
- D-347 (T8). CODEMAP counts are estimated from the diff (root 422, timemachine 80, test 77, reference 64 / 58 screens); the plans count is unchanged. Reason: the new files are untracked until Close commits.
- D-348 (T8). UI.md lists "no Scan again" as out with no reason; docs say Stop works only for a menu-started setup (per `PRESS["setup"]`); docs say only `ui/app.py` imports `timemachine.wifi` (per D-345); CONTEXT.md says Wi-Fi setup is not yet checked on a real box. Reason: describe what was built; H1–H7 are pending.
- D-349 (Phase 6 fix). `Profile` gains a required `empty` field (stat succeeded, size 0); `_restoring` deletes only `empty` profiles; `good` is unchanged for the health check. Reason: review F4; memo 5a(i) names an empty file only.
- D-350 (Phase 6 fix). `start_from_menu` resets the page status to ready; an unexpected error on a menu-origin thread posts `left` after teardown; the boot-origin path is unchanged (as the spec's table says). Reason: review F1, F2.
- D-351 (Phase 6 fix). The backup file is 0600; its folder is 0700 only if the backup creates it (updater.py usually creates it first). The spec's Threats row wording "0700 folder" is corrected here, not in the approved spec. Reason: review F3a.
- D-352 (Phase 9). Test helper `escaped()` in `test_wifi_setup.py`; the fake `World` prints names escaped as `nmcli -t` does. Reason: the fake mis-parsed names with `:`.
- D-353 (Phase 9). A Host of `<bound>.` (trailing dot) is pinned as redirected, never joined. Reason: the router's fail-closed behaviour.
- D-354 (Phase 9). The close-with-pending-join test calls `close()` from the setup thread via the rig's `on_wait` hook. Reason: deterministic, no race.
- D-356 (Phase 10 fix). A3 is built as a `_blind` flag on `waiting` (no new state); a list that succeeds keeps the original `_since`; a list that succeeds with none good after 90 s goes to `restoring`. Reason: the state table and `_drive` pauses stay unchanged; follows A3's wording.
- D-357 (orchestrator, applying the owner's A3 principle). `_restoring` goes to `starting`, adding and deleting nothing, when its own profile list fails. Reason: the engineer found a residual where a list that succeeds in `checking` and then fails in `_restoring` would add backup entries without removing empty profiles. The owner's ruling is that a failed list never leads to a restore.
- D-358 (Phase 10 fix). Failure tests inject through `rig.setup._sync` and monkeypatch `backup.remember`; the doc check uses keywords on whitespace-normalised text; the factory check uses AST. Reason: matches the rig; the review recommended it.
- D-315 (orchestrator). No per-wave commits: Close (Phase 12) commits the whole change set. Reason: Close owns commit and push; PLAN's "commit per wave" predates that.

- A3 (D-355; owner ruling in session 2, test review F4). A failed profile list at boot (`wifi_profiles()` raising `NmError`/`OSError` in `checking`) means "can't tell", never "no profiles". The box stays in the boot wait, re-checking every `NET_POLL`. It goes to `restoring` only after a list that succeeds and shows no good profile. If the list keeps failing until the boot wait ends, it goes to `starting` (setup) with nothing added or deleted. A network address arriving meanwhile ends the wait as usual. Owner answer: "Never restore (Recommended)". No `release:` line.

- Effect stated on the card (re-review 4): confirming WI-FI with a cable plugged in stops the show before the S21k refusal shows. No change.

## Route-backs (spec "Decisions beyond the brief")
- RB1-RB5 in `spec.md`, defaults apply unless the owner changes them at approval. RB5 (review 3): setup never offers forwarding; menu setup refused (S21k) while Ethernet has an address and ended if it comes up. Default: refuse and end.

## Accepted residuals (review)
- Review 11: anyone in range can submit a typed SSID with an empty password; accepted under ruling 4 (spec Threats table). No new behaviour.
- Review 13: `validation/v1-planted-pass.xml` stays (precedent: sonos-length, sonos). Review 14: V1's venv python outside the repo is an accepted read (spec Validation notes).

## Denials (ruling 12)
(none)
