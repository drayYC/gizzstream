# Brief: wifi-setup

size: standard
build-type: feature
prompt-token-budget: 120M

## Why

Build 7, the last must-have before the gift freeze (about Dec 21). Unit 2 goes to the owner's
father-in-law, who is not technical. If the box can't reach a saved Wi-Fi network (new router,
changed password, or a profile lost in a power cut), it must not sit on "Still looking for
Wi-Fi" forever. It makes its own setup hotspot, shows on its screen how to join it from a
phone, and a small phone page picks the home network and types the password. No keyboard,
no SSH, no laptop.

This really happened: on Dec 14 unit 1 lost its Wi-Fi when both
`/etc/netplan/90-NM-*.yaml` files became 0 bytes after the reboot and shutdown checks
(likely a power cut before the write reached the card). The box had nothing to join and only
Ethernet and SSH saved it.

The phone page is the first web page on the box. The owner wants the box played with the
knobs (the physical feel is the point), but after Christmas the same page may get a few
basic playback controls. This build does NOT add controls. It builds the page so they can
be added later without rework (ruling 8).

## Facts about the repo (re-checked 2026-12-16 at main = stable = 2d7dfa5, after ui-polish PR 10 and sonos-length PR 11)

A line number that has moved is a fact to correct, not a stop.

- **Waiting for the network.** `ui/app.py` `_load` (`:454-469`) loops on `self._get_ip()`
  every `IP_RETRY = 2.0` s (`:41`) and only then posts `("ip", ip)` and loads the archive.
  There is no limit: with no network it waits forever. `get_ip` is `adapters.get_ip`
  (`adapters.py:295`), which returns the first word of `hostname -I`.
- **Trap: the hotspot has an address.** In shared mode wlan0 holds `10.42.0.1`, so
  `hostname -I` is no longer empty and `_load` (and `_wait_ip`) would take the hotspot's own
  address as "the network is up" and try to load the archive. While setup mode runs, an
  address on the hotspot connection must not count. The health and timing rules decide
  "has a network" from NetworkManager (an active non-hotspot connection with an address),
  not from `hostname -I`. Cover it with a test.
- **The program starts late with no network.** `timemachine.service` has
  `Wants=`/`After=network-online.target` (NetworkManager-wait-online), so with no network
  systemd holds the start until that wait times out (about a minute on Debian). The 90 s of
  ruling 2 counts from the program's start, so from power-on the Setup screen can take
  about 2.5 minutes. Accepted (no unit change for this); say so in `docs/Trixie Setup.md`.
- **Boot screens.** The controller starts in state `"boot"` and posts `Boot()`
  (`states.py:159`), S01 "Connecting to Wi-Fi / This can take a minute". After
  `WIFI_SLOW = 60.0` s (`:28`) it shows S01b "Still looking for Wi-Fi / Check that the router
  is on" (`step`, `:375-377`). `on_ip` moves to `"loading"` (`:221-224`). `screens.boot`
  (`screens.py:480`) draws a turning record, a two-line title, a status line and a sub line.
- **Buttons before load do nothing.** The input source is made in `_load` after the archive
  loads (`app.py:481`). Nothing on the boot screen can be pressed, so the fallback must be
  automatic.
- **No Wi-Fi after load.** `on_no_wifi` shows S19 "NO WI-FI" over a load and retries every
  10 s (`states.py:213-217`, `RETRY_EVERY` `:57`).
- **Update after boot (already done in build 6).** `_wait_ip` (`app.py:885-899`) waits up to
  `IP_WAIT = 10` s (`:49`) for an address before an update and shows "No network" (`timemachine/updater.py:737`)
  instead of "Update failed". This build only keeps it covered by a test and a box check.
- **Menu.** `menus.MAIN` (`ui/menus.py:13-15`) and `main_rows` (`:32-45`): ARTIST, SPEAKER, RANDOM
  SHOW, TAPES, VISUALS, INFO, UPDATE, RESTART, SHUT DOWN, BACK. Confirms use
  `screens.confirm` (S13). Info shows Wi-Fi, IP, version, MAC (`INFO_LABELS`, `:94`).
- **Upstream Wi-Fi code is dead on Trixie.** `timemachine/connect_network.py` and
  `bin/connect_network.service` drive `wpa_supplicant` (Bullseye). The Trixie unit
  (`bin/trixie/timemachine.service`) waits for `network-online.target` from
  NetworkManager instead. Raspberry Pi OS Trixie manages Wi-Fi with NetworkManager.
  Leave the upstream files alone (classic image, upstream merges).
- **Services and root.** `bin/trixie/install_service.sh` writes the units from templates and
  `/etc/sudoers.d/gizzstream` (five exact commands, validated with `visudo -cf`, written by
  rename). The program runs as the owner's user, not root. The script must be re-run on each
  box after a release that changes it.
- **Web stack already on the box.** `cherrypy` is a dependency (used by upstream
  `serve_options.py`). Python's `http.server` is in the stdlib.
- **Where profiles live (unit 1).** Imager-made profiles were
  `/etc/netplan/90-NM-<uuid>.yaml` (NetworkManager's netplan backend). The one made by hand
  on Dec 14 with `nmcli device wifi connect` is a keyfile,
  `/etc/NetworkManager/system-connections/This One.nmconnection`. Both kinds must be handled.
  Unit 1's network is "This One"; Sonos room "Office"; SSH `drayensor@timemachine1.local`.
- **Classic UI** (`livemusic.py`) is still selectable, but both units run gizz by default.
- Decisions so far end at GZ-D-026 (project) and the ui-menus AMENDMENTS. Continue the
  build's own D-numbers from there.

## Rulings (settled; not memo choices)

1. **Our own small setup, comitup-style, no comitup.** comitup (Debian package) runs its own
   web app on port 80 and its own state machine, has no screen, and would fight the later
   remote page. Build a small module of our own over `nmcli` (NetworkManager), with an
   injectable command runner so every rule is tested on the Mac with a fake `nmcli`.
   - New package `timemachine/wifi/`, stdlib only (plus `segno` for the QR code, ruling 6):
     `nm.py` (the `nmcli` adapter: list profiles, scan, hotspot up/down, connect, add),
     `backup.py` (ruling 3), `setup.py` (the setup mode as a small state machine),
     and `web/` (ruling 8).
   - Never log a password, the `nmcli` command line of a connect, or raw `nmcli` error text
     (it can hold the password or an address). Log the step and the exit code.
2. **When setup mode starts (automatic, at boot).** In `_load`, before the IP loop:
   - **Health check.** Ask NetworkManager for its Wi-Fi profiles
     (`nmcli -t -f NAME,TYPE,FILENAME connection show`). A profile counts only if its file
     exists and is not empty. Log (name only) any 0-byte file visible in `/etc/netplan/`.
   - **No good profile:** restore from the backup (ruling 3). If there is no backup, or the
     restore fails, start setup mode at once.
   - **A good profile but no address:** keep the S01/S01b screens; after `SETUP_AFTER = 90` s
     with no address on any interface, start setup mode. An address on Ethernet counts (no
     setup when the cable works).
   - **While in setup mode with saved profiles:** every `RETRY_SAVED = 300` s, if no phone has
     loaded the page in the last 5 minutes, drop the hotspot, try the saved networks for up
     to 30 s, and bring the hotspot back if none joins. This covers a router that boots
     slower than the box after a house power cut. With no saved profile, never drop it.
3. **Backup of the Wi-Fi profiles.**
   - `~/.gizzstream/wifi-backup.json`, mode 0600, written as temp file + fsync + rename +
     fsync of the folder. Up to 5 networks, newest first: SSID, password (or none),
     hidden flag, security type, last time joined.
   - Refreshed each time the box gets an address on Wi-Fi and the profile in use differs
     from the backup (read with `nmcli -s -g` on that profile).
   - Restore = add each network back with `nmcli connection add` as a keyfile profile, then
     `connection up` the newest that is in range. `os.sync()` after every profile change.
   - Also `os.sync()` after the box joins a network through the phone page.
   - The password passes on the `nmcli` command line for a moment. Accepted: a one-user
     box. Never written anywhere else, never logged.
4. **The hotspot.**
   - Name `TimeMachine-XXXX`, XXXX = last 4 hex digits of the wlan0 MAC (two boxes in one
     house never clash).
   - Open (no password). Why: one less thing for a non-technical user to type, it is only up
     during setup, and the page only offers network setup. It goes down the moment setup ends.
   - NetworkManager shared mode (its own DHCP and DNS on 10.42.0.1). The radio can't scan
     while it is an access point, so scan just before the hotspot goes up and keep that list.
     "Scan again" on the page may try a scan while the hotspot is up; if the driver refuses,
     the list stays and the page says so. Never drop the hotspot for a scan (the phone would
     lose the page).
5. **Captive portal.** A phone that joins the hotspot opens the page by itself (the iPhone
   "Log in" sheet, the Android "Sign in to network" notice).
   - `install_service.sh` writes `/etc/NetworkManager/dnsmasq-shared.d/gizzstream.conf`
     with `address=/#/10.42.0.1` (it only applies in shared mode).
   - The server answers every unknown host and path with a redirect to
     `http://10.42.0.1/`. It answers the iOS and Android check URLs with the page, not with
     "Success" or 204.
   - Port 80: `timemachine.service` gets `AmbientCapabilities=CAP_NET_BIND_SERVICE`, so the
     program still runs as the user.
6. **What the box screen shows.** New screens drawn with `screens.boot`'s layout and the
   theme's fonts and colours (no new design package). Add reference PNGs to the
   `render_screens.py` set. Each must be legible on the 160x128 panel.
   - **Setup:** title "WI-FI" / "SETUP", a QR code that joins the hotspot
     (`WIFI:T:nopass;S:TimeMachine-XXXX;;`, made with `segno`, pinned, pure Python), and
     the network name in text. The QR code is crisp black on white, at least 3 px per module,
     with its quiet zone. If the QR and text can't both fit legibly, alternate two screens
     every 6 s: QR, then "On your phone, join Wi-Fi TimeMachine-XXXX".
   - **Phone joined the page:** "Pick your Wi-Fi on the phone".
   - **Connecting:** "Joining <network>" / "About 30 seconds".
   - **Joined:** "Connected to <network>", 3 s, then the normal Loading screen.
   - **Didn't join:** "Couldn't join <network>" / "Check the password on your phone", then
     back to Setup with the hotspot up. The page shows the same message when the phone is
     back.
7. **Setup from the menu (the manual way).**
   - New main-menu row "WI-FI" ("Set up a network"), after INFO.
   - It asks first (S13 confirm, CANCEL highlighted): "Music stops while you set up Wi-Fi".
   - Confirm stops the player and enters setup mode.
   - On the Setup screen, Stop leaves setup and brings back the saved network, if there is
     one. It returns to Dial.
   - Joined from the menu: return to Dial (the archive is already loaded).
   - The Stop hint shows on the Setup screen only when Stop works.
8. **The phone page, built to grow.**
   - `timemachine/wifi/web/`: a tiny router on stdlib `ThreadingHTTPServer`; each page is a
     module that registers its paths (`setup.py` now; a later `remote.py` will add playback).
   - One shared layout (header, CSS from the theme colours, big touch targets, works with no
     internet and no JavaScript framework). Inline CSS, no external fonts or CDNs.
   - The server talks to the app only through the setup state machine's methods, the way a
     later remote page will talk to the controller's event queue. Write that seam down in
     `docs/UI.md` under "The phone page: adding a page".
   - In this build the server runs only in setup mode, bound to 10.42.0.1:80, and stops when
     setup ends.
   - Page content: the network list (strongest first, with lock icons), "My network isn't
     listed" (type a name), a password field with show/hide, Join. Then: "The box is
     joining <network>. Your phone will leave this Wi-Fi. Look at the box's screen." Plain
     words, nothing technical.
   - Password checks on the page: 8-63 characters for WPA, empty for open networks.
9. **Permissions (install_service.sh).**
   - Add a polkit rule `/etc/polkit-1/rules.d/50-gizzstream.rules`: the installing user
     only, NetworkManager actions only (`network-control`, `settings.modify.system`,
     `wifi.share.open`, `wifi.scan`, `enable-disable-wifi`). Exact action IDs, no wildcard
     beyond `org.freedesktop.NetworkManager.` names the build lists.
   - Plus the dnsmasq file (ruling 5) and the capability line (ruling 5).
   - Same care as the sudo rule: write to a dotted temp name, then rename. Fail with a plain
     message and change nothing else.
   - Header comment: "run once on every box after this release".
10. **Restart and power.** The ui-polish Restart fix is merged (`states.py:50-51`,
    `RESTART_SECONDS = 1.0`, `RESTART_LATEST = 5.0`). Don't touch the Restart path here.
    `docs/ARCHITECTURE.md:185` still says Restart runs reboot "at once" (ui-polish B2): correct
    it to "after the Restart screen is on the panel (at most 5 s)".
11. **Classic UI:** no Wi-Fi setup. Say so in `docs/Trixie Setup.md`. Both gift boxes run gizz.
12. **When auto mode denies a step,** follow Mason's rule as written (a denied scripted file
    change is made once with Edit or Write and reported; any other denial is final: stop and
    report). Never try a denied step a third way. Note each one under `## Mason friction`.

## Pi facts (unit 1, 2026-12-15 7:30 PM ET, on stable 2d7dfa5; re-sent by the owner 2026-12-16)

- `nmcli -t -f NAME,TYPE,FILENAME connection show`:
  `This One:802-11-wireless:/etc/NetworkManager/system-connections/This One.nmconnection`,
  `lo:loopback:/run/NetworkManager/system-connections/lo.nmconnection`,
  `Wired connection 1:802-3-ethernet:/run/NetworkManager/system-connections/Wired connection 1.nmconnection`.
- `/etc/netplan/` is now EMPTY (the two 0-byte Imager files were removed Dec 14).
  `/etc/NetworkManager/system-connections/` (mode 755, root) holds only
  `This One.nmconnection` (273 bytes, 0600 root). So profiles made by `nmcli` on this box are
  keyfiles. A cloned card or an Imager-made card may still carry netplan yaml: handle both.
- `WIFI-PROPERTIES.AP: yes`, `ADHOC: yes` (the radio can be a hotspot).
- `nmcli general permissions` lists `network-control`, `settings.modify.system`, `wifi.scan`,
  `wifi.share.open`, `enable-disable-wifi` among others, but the yes/no column was cut off
  by the pager (from an SSH session, which differs from a service anyway). Ruling 9's polkit
  rule stays.
- Not captured, and the box is off while the build runs: `dnsmasq-base` install state and
  `iw reg get`. Don't ask the owner for them; plan around both:
  - `install_service.sh` checks `dpkg -s dnsmasq-base`. If it is missing, it installs it with
    `sudo apt-get install -y dnsmasq-base` (the installer runs while the box has a network) and
    fails with a plain message if that fails. It prints which happened.
  - The hotspot uses `802-11-wireless.band bg` (2.4 GHz) on a fixed channel allowed everywhere
    (6), so the country setting can't block it. Wi-Fi already works on unit 1, so a country is
    set. The installer prints `iw reg get | head -3` once for the record.
  - H checks catch the rest on the box.

## Owner setup before the build

Facts above were captured already. Only if the architect needs more, run on unit 1:

```
nmcli -t -f NAME,TYPE,FILENAME connection show
sudo ls -la /etc/netplan /etc/NetworkManager/system-connections
nmcli -f WIFI-PROPERTIES device show wlan0
nmcli general permissions
dpkg -l dnsmasq-base | tail -1
iw reg get | cat | head -3
```

On the Mac: nothing to do by hand on git. `start.sh` returns to `main` and fast-forwards it
(the last build branches are merged). Tracked files must be clean. Quit Docker and other heavy
apps before validation.

## Work (paths the build may touch)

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
Ungated: none
test-file: test/test_wifi_setup.py

Limits on the shared files:
- `ui/`: only the setup hook in `_load`, the new screens, the WI-FI menu row and its confirm.
- `bin/trixie/`: only rulings 5 and 9. The sudo rule's five lines stay as they are.
- `setup.py` / requirements: only `segno`, pinned.

## Validation

- **Close limit.** The whole suite ran about 190 s at ui-polish (2726 tests at 2d7dfa5) and
  grows here, so the spec carries
  `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** none. Every human check below runs on the build branch.
- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if the new `test/test_wifi_setup.py` ran and nothing failed (planted pass). A fake
  `nmcli` that records every call, a fake clock, no real network, no real sleep over a few ms.
  Cover at least:
  - **Health check:** no Wi-Fi profile; a profile whose file is 0 bytes; a good profile.
    The first two restore from backup; with no backup they start setup at once.
  - **Timing:** a good profile and no address starts setup after 90 s, not before; an
    Ethernet address never starts it; the saved-network retry every 300 s, skipped while a
    phone used the page in the last 5 minutes, and never with no saved profile.
  - **Backup:** written 0600 via temp + rename; at most 5, newest first; refreshed only when
    the profile changed; restore adds keyfile profiles and calls `os.sync`.
  - **Secrets:** run the whole join flow with password `S3cret-pass!` and assert it appears
    in no log record and in no file except the backup.
  - **Page (real server on a free port, test client):** list, hidden network, a short
    password is refused on the page, Join posts once, any other host or path redirects to
    `/`, the iOS and Android check URLs get the page.
  - **Join flow:** success saves, syncs, shows Joined then Loading; a wrong password shows
    "Couldn't join", brings the hotspot back, and the page shows the message.
  - **Menu:** WI-FI asks first, CANCEL by default; confirm stops the player; Stop on Setup
    brings back the saved network and returns to Dial.
  - **Screens:** each new screen renders at 160x128; the QR decodes back to the join string
    (`segno` can't decode: check the module matrix against `segno.make` of the same text).
  - **Update after boot:** no address for 10 s gives "No network" (keep build 6's test green).
  - **install_service.sh:** `bash -n` passes; the polkit and dnsmasq files go through a
    dotted temp name; the five sudo lines are unchanged.
- **Owner-run (human) checks** on unit 1 (Wi-Fi "This One", Sonos "Office"), on the build
  branch. Deploy (also re-runs the installer, for the polkit rule, dnsmasq file and port 80):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/wifi-setup && ~/tm-env/bin/pip install -e . -q && source ~/tm-env/bin/activate && timemachine/bin/trixie/install_service.sh && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/wifi-setup";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  Keep the Ethernet cable unplugged for H1-H5 (it would count as a network). Use Menu >
  Restart, never pull the power. Record each check in the build session (`record wifi-setup Hn pass|fail`)
  or from a Terminal tab; either way Close runs once nothing else is owed.

  | Check | sudo over SSH | At the box | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- |
  | H1 | no | no | yes | no |
  | H2 | yes | yes (Menu > Restart) | yes | no |
  | H3 | yes | yes (Menu > Restart) | yes | no |
  | H4 | yes | yes | yes | yes (iPhone) |
  | H5 | yes | yes | yes | yes (iPhone) |
  | H6 | no | yes | no | no |
  | H7 | no | yes | no | no |

  SSH over Wi-Fi drops during H2-H5 while the box has no network: run the commands, then
  watch the box. For H4 and H5, plug Ethernet in only AFTER the check to get SSH back if
  needed.
  - **H1 (backup made):** after the box loads shows, `ls -l ~/.gizzstream/wifi-backup.json`
    shows `-rw-------`.
  - **H2 (lost profile comes back):** `sudo nmcli connection delete "This One" && sync`,
    then Menu > Restart. The box loads shows on its own; `nmcli connection show` lists
    "This One" again.
  - **H3 (empty profile file, the Dec 14 failure):** find the file with
    `nmcli -t -f NAME,FILENAME connection show`, then
    `sudo truncate -s 0 "<that file>" && sudo nmcli connection reload && sync`,
    Menu > Restart. Same result as H2.
  - **H4 (setup from a phone):** `mv ~/.gizzstream/wifi-backup.json ~/wifi-backup.saved`,
    delete the profile as in H2, Menu > Restart. Then:
    - The Setup screen shows a QR code. Scan it with the iPhone camera.
    - The phone joins TimeMachine-XXXX and the page opens by itself.
    - Pick "This One" and type a WRONG password: the box says "Couldn't join" and the setup
      screen comes back.
    - Rejoin, type the right one: Joining, Connected, then shows load.
    - Afterwards: `rm ~/wifi-backup.saved` (a fresh backup was made).
  - **H5 (router away):** `sudo nmcli connection modify "This One" wifi-sec.psk wrongpass1`,
    Menu > Restart. About 90 s after "Still looking", the Setup screen appears. Fix it from
    the phone as in H4.
  - **H6 (from the menu):** while a show plays, Menu > WI-FI > confirm: the music stops,
    the Setup screen shows, Stop brings the box back to Dial on "This One". Play a show.
  - **H7 (update after boot):** Menu > Restart; as soon as the box is back, Menu > Update
    says "No network" or "Up to date", never "Update failed".
  - A check recorded fail is either waived (`waive wifi-setup Hn <reason>`) or fixed and
    re-recorded before the merge. Merge only when Close's last line says
    `pr: <url> ready`.
  - Afterwards: set `UPDATE_BRANCH` back to `stable`, `git checkout --detach origin/stable`,
    `sync`. After merge and release, run `install_service.sh` once on each box.

## Brief's list (answer each in REPORT.md, in this order)

1. The setup state machine as a table (states, what moves between them, timers).
2. Where profiles were found on the box (from PI-FACTS.md) and how the health check reads
   both kinds.
3. Exactly what `install_service.sh` now writes, and why each is needed.
4. How a later build adds a playback page: files to add, the seam it calls, and what must not
   change.
5. What the new screens look like (reference PNG names) and how the QR was checked.
6. Pi commands to deploy, to return to `stable`, and the one-time installer run per box.
