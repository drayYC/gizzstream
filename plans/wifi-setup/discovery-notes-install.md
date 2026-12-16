# Discovery: wifi-setup, area = install, systemd units, packaging, Trixie docs

Read-only. No files written. No command run (nothing needed running).

## Brief claims checked

- `install_service.sh` writes units from templates and `/etc/sudoers.d/gizzstream` (five exact commands, `visudo -cf`, rename): **holds** (`timemachine/bin/trixie/install_service.sh:44-70`, `73-81`).
- Trixie `timemachine.service` has `Wants=`/`After=network-online.target`: **holds** (`timemachine/bin/trixie/timemachine.service:15-16`). `After=` also lists `sound.target`.
- Program runs as the owner's user: **holds** (`User=__USER__`, `timemachine.service:20`).
- Upstream `connect_network.py` and `bin/connect_network.service` drive wpa_supplicant: **holds** (`timemachine/connect_network.py:39,144,176,196,319`; `timemachine/bin/connect_network.service:9` runs `connect_network` as `deadhead`).
- They are unused on Trixie: **holds, with a catch**. `setup.py:72` still registers the `connect_network` and `serve_options` console scripts, and `setup.py:87-88` still ships their `.service` files. The Trixie installer installs neither unit. Nothing else imports `connect_network`. `docs/Trixie Setup.md:115` says "Not yet adapted for Trixie: connect_network, serve_options and calibrate services".
- `cherrypy` is a dependency used by `serve_options.py`: **holds** (`setup.py:35`, `requirements.txt:8`, `requirements.lock.txt:19`, `serve_options.py:7`). It listens on port **9090** (`serve_options.py:757`), not 80. It is not started on Trixie.
- `docs/ARCHITECTURE.md:185` says Restart runs reboot "at once": **holds**. The exact text is `Restart runs ["sudo", "-n", "reboot"] at once;`.
- "`setup.py` / requirements: only `segno`, pinned": **differs, see item 3**. `timemachine.wifi` must also be added to `packages` and `package_dir`. `requirements.lock.txt` is a dead upstream file.
- `requirements.lock.txt` is in the release list: **differs**. It is stale and pinned to upstream. `docs/DEPENDENCIES.md:47-55` says "Do not use", and `docs/CODEMAP.md:10` calls it "upstream lock file, stale". Only `timemachine/bin/update.sh` reads it, and that script is upstream. It has no hashes. Leave it alone.
- The sudo rule's five lines: **holds**, at `install_service.sh:50-54`.
- `agents/IMPLEMENTATION.md` is the change log: **holds**, but it is behind. The newest entry is `2026-12-15 ui-menus` (line 18). There are no entries for ui-polish or sonos-length. Add a `### <date> wifi-setup` entry at the top of the Change log, above line 18.
- `docs/Trixie Setup.md` needs a NetworkManager-startup note: **holds**. There is no Wi-Fi setup text yet.
- Pi facts (`dnsmasq-base`, `iw reg get`): not checkable here.

## Item 1: `install_service.sh`

Style:
- Shebang is `#!/bin/bash` with `set -e` (line 16). There is no `set -u`.
- Every refusal is `echo "<plain sentence>"` then `exit 1`, printed to stdout, not stderr.
- The venv checks are at lines 18-29. `plain_user_name` is at 33-40. `SCRIPT_DIR` is at 42.
- The sudo rule:
  - `RULE=/etc/sudoers.d/gizzstream` (44).
  - `rule_text()` is a heredoc (47-56).
  - `write_rule()` (60-65) is a single `&&` chain: `sudo tee "$RULE.new" > /dev/null && sudo chmod 0440 "$RULE.new" && sudo visudo -cf "$RULE.new" > /dev/null && sudo mv -f "$RULE.new" "$RULE"`.
  - Lines 66-70: `if ! write_rule; then sudo rm -f "$RULE.new" || true; echo "The sudo rule was not installed and nothing else was changed."; exit 1; fi`.
  - Line 71: `echo "Wrote $RULE for user $USER"`.
- Units: `install_unit()` (73-78) runs `sed` on three placeholders (`__USER__`, `__HOME__`, `__VENV__`), pipes to `sudo tee /etc/systemd/system/$1`, and echoes `Wrote ... for user ..., venv ...`. It is called at lines 80-81.
- Ending: `sudo systemctl daemon-reload` (83), `sudo systemctl enable timemachine.service` (85), and the `Enabled:` echo (86).
- The header comment (lines 1-15) says "installs /etc/sudoers.d/gizzstream first, then the two units". Ruling 9 wants a header line "run once on every box after this release".

Where each new step slots in:
- **Polkit rule**: after the sudo rule success echo (line 71) and before `install_unit` (line 80). Repeat the sudo-rule pattern:
  - `sudo tee /etc/polkit-1/rules.d/50-gizzstream.rules.new`, then `chmod 0644`, then `mv -f` onto the real name.
  - Polkit only reads files ending `.rules`, so the `.new` name is ignored while half-written. There is no `visudo`-style checker, so there is no validation step.
  - A failed polkit write should print its own plain message and exit 1, with `rm -f` of the temp file.
  - Generate the file text with the same `$USER` variable the sudo rule uses. `plain_user_name` already guarantees a name safe to put in JS (`^[a-z_][a-z0-9_-]*$`).
  - The rule must test `subject.user == "<user>"`. The program is a systemd service with no logind session, so `allow_active` cannot apply.
- **dnsmasq-shared.d file**: same slot. `/etc/NetworkManager/dnsmasq-shared.d/` may not exist, so run `sudo mkdir -p` first.
  - Write `gizzstream.conf` through the dotted temp name and `mv -f`. Use mode 0644.
  - Content is `address=/#/10.42.0.1`.
  - I know from NetworkManager's source that it passes `--conf-dir=/etc/NetworkManager/dnsmasq-shared.d` in shared mode. I did not re-verify this online.
- **`dpkg -s dnsmasq-base`**: put it before the file writes, so a failure changes nothing.
  - Use `dpkg -s dnsmasq-base > /dev/null 2>&1 || sudo apt-get install -y dnsmasq-base`.
  - On failure, print a plain message and `exit 1`.
  - Print which path was taken ("already installed" or "installed").
  - `dpkg` needs no sudo.
- **`iw reg get | head -3`**: print only, and never let it abort under `set -e`. Use `iw reg get 2>/dev/null | head -3 || true`, or guard with `command -v iw`.
- **Capability line**: this goes in `timemachine.service`, not the installer (item 2).

TRAP (largest in my area): `test/test_updater.py:2323-2630` runs the real script against a fake `sudo`. Existing tests will fail, and need updating, when the installer changes.
- **PATH** (`:2452`): only `sed`, `dirname`, `cat` and the fake `sudo` are on it. `dpkg`, `iw`, `apt-get` and `mkdir` are not. A bare `dpkg -s` or `iw` makes `set -e` kill the script with "command not found". Either extend the `Install` rig with fake tools, or guard each call with `command -v`.
- **Fake sudo** (`:2423-2440`): any call not in its `case` list exits 97 with "unexpected". The new `sudo` calls need new `case` arms: `mkdir -p`, tee/chmod/mv for the polkit and dnsmasq files, and `apt-get install`.
- **Pinned sequences**:
  - `RULE_STEPS` (`:2404-2409`).
  - `test_sudo_rule_install_order` (`:2573-2593`) pins the exact full call list `RULE_STEPS + [tee timemachine.service, tee gizzstream-update.service, daemon-reload, enable]`.
  - `test_sudo_rule_refused` (`:2596-2609`) pins that a failed sudo step leaves `install.etc` empty (no unit written) and that the output is exactly the one line "The sudo rule was not installed and nothing else was changed."
  - New steps change the expected lists. The brief's "five sudo lines unchanged" is still testable (`RULE_LINES`, `test_sudo_rule_text`).
  - New refusal messages need their own tests.
- Also touched: the `test_install_service__*` tests at `:2484-2535`, and the one-line mentions in `test/test_ui_app.py` and `test/test_ui_polish.py:267` (a notice string; unaffected).
- Docs mirror the script: `docs/Trixie Setup.md:207-229` lists the installer's order and "What it prints, word for word". It must be updated when messages are added.

## Item 2: units

`timemachine/bin/trixie/timemachine.service` (39 lines):
- `[Unit]` at lines 13-16: `Description`, `Wants=network-online.target`, `After=network-online.target sound.target`.
- `[Service]` at lines 18-36: `Type=simple`, `User=__USER__`, `WorkingDirectory=__HOME__`, `Environment=PYTHONUNBUFFERED=1`, a comment, `ExecStartPre=-__VENV__/bin/gizzstream-update --recover`, a comment, `TimeoutStartSec=300`, `ExecStart=__VENV__/bin/timemachine`, `Restart=on-failure`, `RestartSec=5`.
- `[Install]` has `WantedBy=multi-user.target`.
- `AmbientCapabilities=CAP_NET_BIND_SERVICE` goes in `[Service]`, preceded by a comment line explaining why. A natural spot is after `User=__USER__` / `WorkingDirectory`, or just before `Restart=`.
- No `CapabilityBoundingSet`, `ProtectSystem` or `NoNewPrivileges` exists, so the ambient cap works without further changes.

TRAP: `test/test_updater.py:2350-2367` asserts the exact `[Service]` setting list for `timemachine.service`. The name is "...gains_exactly_the_recover_step...". It must be edited to add `AmbientCapabilities=CAP_NET_BIND_SERVICE`. `:2370-2375` requires that `ExecStartPre=` and `TimeoutStartSec=` have a `#` comment line immediately before them. Follow that for the new line even though the test doesn't require it. `:2394` allows only the three placeholders. The header comment (lines 7-11) lists "Differences from upstream" and could gain one bullet.

`gizzstream-update.service` is a oneshot with no `[Install]` and no tie to the program. It needs no change. Its test (`:2378-2391`) pins the exact settings. No other Trixie unit exists. The upstream units in `timemachine/bin/*.service` use `Requires=connect_network.service` and are left alone.

Port 80 note: `network-online.target` wait is in the brief. The unit has `Wants=`, not `Requires=`, so a timeout does not block the start. The program starts late, as the brief says.

## Item 3: packaging and dependencies

- `setup.py:29-50` `install_requires` is an unpinned alphabetical list. The only exact pins are `soco==0.33.0` (line 47) and `setuptools<81` (46). `python-mpv>=1.0` has a trailing comment saying why. So `"segno==1.6.6"` (my search found 1.6.6 as latest; its date was not confirmed on pypi.org) fits after `requests` (45) and before `setuptools`. Add a short `# why` comment in the style of lines 44 and 46.
- `requirements.txt` (19 lines) is a flat unpinned list, with `soco==0.33.0` at line 18. Add `segno==1.6.6` there. There are no hashes anywhere.
- `requirements.lock.txt` has `CherryPy==18.9.0` and no `segno`, `soco` or numpy. It is stale upstream. Leave it alone and say so in the spec. Do not pin segno there.
- `docs/DEPENDENCIES.md:10-31` is a table of setup.py and requirements.txt versions per package, with a "Used in" column. Add a `segno | ==1.6.6 | ==1.6.6 | timemachine/ui/screens.py (QR)` row, with the real file once known.
- The updater runs `pip install -e .` only if `setup.py` or `requirements.txt` changed (`docs/ARCHITECTURE.md:109`, `timemachine/updater.py:631`). Changing both is enough to get segno installed on each box by the update. The installer is still a separate, manual step.

TRAP: `setup.py:16-22` lists packages explicitly (`packages=["timemachine","timemachine.fonts","timemachine.metadata","timemachine.ui"]` plus a matching `package_dir`). `find_packages` is not used. The new `timemachine.wifi` and `timemachine.wifi.web` need entries in both `package_dir` and `packages`, or a non-editable install omits them. An editable install (the Pi's `pip install -e .`) would probably import them anyway. I did not confirm this. This conflicts with the brief's "only `segno`" limit, so the architect should widen the limit explicitly.
- If `wifi/web` has static files, `package_data` (`setup.py:51-69`) needs them. The brief says inline CSS, so probably none.
- `test/test_ui_engine.py:59-72` (`test_packaging`) reads `setup.py` with `ast` and only checks `timemachine.ui`, fonts, `numpy` and `requirements.txt`. A new test of the same form is the pattern for the wifi packaging.

TRAP: `test/test_ui_app.py:3540-3561` has an import-bound test: only `app.py` and `adapters.py` may import outside `timemachine.ui` (plus the standard library, numpy and PIL). `segno` and `timemachine.wifi` imports in `ui/` hit this. The QR drawing in `ui/screens.py` must either receive a module matrix from the caller or the test must change.

## Item 4: docs

- `docs/Trixie Setup.md` (404 lines) structure:
  - Table of changes (7-17).
  - Pin map (19).
  - `## Setup` steps 1-7 (35-116). Step 7 (87-101) is "Start on boot" and describes the installer's output. Line 115 says connect_network etc. are "not yet adapted".
  - `## Updates` (118-306), with the sudo rule and installer order at 187-229.
  - `## gizzstream additions` (308).
  - `## Playing on Sonos` (330).
  - `## The new screen and the classic screen` (361).
  - Where the Wi-Fi text fits: a new `## Wi-Fi setup` section after "Playing on Sonos" or after "The new screen and the classic screen". It should cover the boot delay (about 2.5 minutes from power-on, per the brief), "classic UI has no Wi-Fi setup" (ruling 11), the polkit, dnsmasq and port-80 installer additions, and the `dnsmasq-base` check.
  - Also update the line 96-101 paragraph ("installs two units") and the installer order and printed text at 207-229.
  - The "What to expect on `gizz`" menu list at 389-391 needs WI-FI added after INFO.
  - Line 115 should stop saying connect_network is not adapted (or say it is replaced by the new setup).
- `docs/ARCHITECTURE.md`:
  - Line 185 is the target. Replace "at once" with "after the Restart screen is on the panel (at most 5 s)".
  - `## Files on disk` (84-102): add `~/.gizzstream/wifi-backup.json` (0600, written by temp file and rename). It also records `os.replace` practice in line 102.
  - `## Updates` line 117 describes the sudo rule and says an update never touches `/etc`. Add the polkit and dnsmasq files there, and say the installer must be re-run.
  - `## Menus` (178) should gain a WI-FI row. The module-dependency rules at line 39 may need a line for `timemachine/wifi/`.
- `docs/UI.md`: H2 sections are "What it is", "Layout", "Bands", "Adding a scene" (108), "Input model" (170), "Screens" (233), "Rendering" (358), "The app" (583), "The menus" (739), "Timing the engine..." (798), "The parity fixture" (834). H3 "Updating a gizz box over SSH" is at 732. "The phone page: adding a page" should be a new H2 after "The menus" (ends at 797) and before "Timing the engine" (798). The screens table (245-259) lists the references by name, and screens are added there plus in the `render_screens.py` set. The app screens table (610-653) needs the Setup, Joined and similar rows. The menus table (754) needs WI-FI.
- `docs/CODEMAP.md` (149 lines) format: one H2/H3 per folder, `path (count) description`, immediate files only.
  - Add `### timemachine/wifi/ (n)` and `#### timemachine/wifi/web/`.
  - Update the counts: root `395`, `timemachine/ 70`, `test/ 72`, `reference/ui 52 (46 screens + 6 strips)`, `docs/ 12`, `bin/trixie/ 3`, `plans/ 207`.
  - Line 31 says `connect_network.py`: "on-device Wi-Fi setup". The new one should be noted as separate.
  - Line 68-72 describes the trixie folder and the installer. Update it for polkit and dnsmasq.
  - Line 97 describes `test_updater.py`, which includes the installer.
  - Line 10 already marks the lock file stale.
- `docs/TECHSTACK.md`:
  - "Network and web" (30-33) says "cherrypy serves the options page on port 9090". Add the phone page (stdlib `ThreadingHTTPServer`, NetworkManager via `nmcli`, `segno` for the QR).
  - Line 41-44 "Build and packaging" is a possible mention.
- `README.md` (upstream, "partly stale", per CODEMAP): lines 93-107 describe connect_network and serve_options. Line 5 points to `docs/Trixie Setup.md`. A one-line pointer is the only change needed, if any.
- `agents/IMPLEMENTATION.md` change-log form (line 4): "one header per change with its date; one or two lines, then a pointer to the report. Details stay in `plans/<feature>/`." Format:
  ```
  ### YYYY-MM-DD feature

  <one or two sentences>
  Report: `plans/<feature>/REPORT.md`
  ```
  The newest entry (ui-menus, line 18) is long. The "Next planned build" line (14) says "none recorded here". The installer-reminder wording used in the ui-render entry (line 30) is "run the installer once on each box after the release" and should be reused.

## Item 5: Wi-Fi / hostapd / dnsmasq / polkit / port 80 elsewhere

- No code mentions hostapd, dnsmasq, polkit or `nmcli` anywhere outside `plans/`. The only NetworkManager mention is the comment at `timemachine/bin/trixie/timemachine.service:9`.
- Upstream wpa_supplicant uses (all upstream, leave alone):
  - `timemachine/connect_network.py:39,144,176,196,319`.
  - `timemachine/calibrate.py:20,352`.
  - `timemachine/bin/services.sh:15-18`.
  - `timemachine/bin/make_image.sh:67-86`.
- `serve_options.py:757-758`: `cherrypy.config.update({"server.socket_host": ip_address, "server.socket_port": 9090})`. It runs by `serve_options.service` (upstream, not installed on Trixie). It binds to the box's IP, not 80. There is no conflict with a server on `10.42.0.1:80`.
- Wi-Fi code in `ui/`, outside my area: `adapters.py` (`get_ip`, the INFO Wi-Fi name) and `app.py` (`_load`, `_wait_ip`). Another discoverer covers it.

## Other traps and notes

- The installer is only re-run by hand (`docs/ARCHITECTURE.md:117`; `docs/Trixie Setup.md:191-192,282-287`). The update path installs segno and the new Python code but not the polkit rule, the dnsmasq file or the capability line. A box updated without a re-run has:
  - no polkit rule (the `nmcli` calls would be refused);
  - no dnsmasq catch-all (the page still works but there is no captive pop-up);
  - no port-80 capability (the bind fails with `PermissionError`).
  The setup mode must degrade with a clear log line and an on-screen message, not crash the program. The existing precedent is the notice "Couldn't restart / Run install_service.sh once" (`test/test_ui_polish.py:267`).
- The Restart/boot ordering: the program starts late with no network, so `network-online.target` is held about a minute (already accepted in the brief).
- The polkit rule file is JavaScript (`polkit.addRule`). It is not validated at install time. A syntax error is logged by polkitd and the rule is ignored. The installer cannot check it beyond a plain-text round-trip.
- `docs/DEPENDENCIES.md:33-36` lists apt packages. `dnsmasq-base` and NetworkManager's `nmcli` should be mentioned there.
- Test count: the CODEMAP says `test/ (72)`. The new `test/test_wifi_setup.py` is the one named test file. Installer tests live in `test/test_updater.py`. Edit that file (it is under the `test/` release path), or the brief's "install_service.sh" checks go in the new file with their own rig. Either way the existing tests in `test_updater.py` must be updated.

Sources: https://pypi.org/project/segno/ (version unconfirmed); search result for segno 1.6.6 at https://data.safetycli.com/changelogs/segno and https://tracker.debian.org/pkg/segno.
