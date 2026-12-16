# wifi-setup: build report

## Built
- New `timemachine/wifi/`: `nm.py` (nmcli adapter, argv only, `LC_ALL=C`, no password in errors), `backup.py` (`~/.gizzstream/wifi-backup.json`, 0600, atomic, newest 5), `qr.py` (segno), `setup.py` (state machine), `web/` (phone page on 10.42.0.1:80 with captive probes, a Host guard and an absolute form action).
- `ui/app.py` boot hook: the health check and backup restore run first; setup starts after 90 s with no network. There is a WI-FI menu row with a confirm; menu setup is refused while Ethernet has an address. 12 new screens (S13e, S21a-S21k) carry the QR.
- `install_service.sh`: checks for `dnsmasq-base`, then writes the polkit rule and the dnsmasq file. `timemachine.service`: `CAP_NET_BIND_SERVICE`. segno==1.6.6 is in setup.py, requirements.txt and DEVELOP.md. Nine docs updated.
- Verdicts: suite 3046 passed. Code review 0 blockers (7 fixed), test review 0 blockers (6 fixed), re-review PASS. Run 20261216T205210Z-run-90e9b4: V1 PASS. H1-H7 are human checks, recorded on the pull request.

## Decisions made
- A1 (D-294): the cable check runs on every setup start and counts Ethernet only. At boot a cable ends setup quietly; from the menu it is refused (S21k).
- A2 (D-295): a refusal or failure notice holds its full 4 s; a `left` that arrives meanwhile waits for it.
- A3 (D-355), your ruling: if the saved-network list can't be read, the box never restores from the backup. It re-checks every 2 s through the boot wait; if the list never reads, setup starts with nothing added or deleted. D-357 applies the same rule inside restoring.
- The engineers' and orchestrator's decisions are D-296 to D-358 in AMENDMENTS.md, each with its reason. The notable ones:
  - Visible text: "Joined <net>" (D-325); S21d split over two lines (D-323).
  - Deletes: an empty-file profile is deleted only if a backup entry will replace it (D-333). "Empty" means size 0; a missing or unreadable file is kept (D-349).
  - An unlisted pick on the page joins as a hidden network (D-318).
  - The page server skips the reverse DNS lookup that stalled for 35 s (D-320).
  - An unknown confirm no longer falls through to Shut down (D-329).
  - A menu-thread crash now says `left`; the boot path is as specified (D-350).
  - Close makes one commit (D-315).
- Five file edits were made by script rather than Edit/Write. Nothing was denied or redone; each is logged under Mason friction.

## Open findings
- R1 (MINOR): a list that keeps failing logs the same warning every 2 s, up to about 45 lines. It is noise only, with no secrets. Left open because another code edit would re-enter review.
- R2 (NIT): the spec's table has no failed-list row; A3 and D-357 are in AMENDMENTS. Left open so the approved spec stays unchanged.
- Effects you will notice:
  - Confirming WI-FI with a cable in stops the show before the refusal shows.
  - An unexpected error in boot setup ends the loader (as specified).
  - The hotspot is open and the page is plain HTTP; anyone in range can submit a typed SSID (accepted residuals).
- `timemachine.ui.app` does not import outside pytest on the Mac (`mpv` is missing from the venv). Unrelated to this build.

## Brief's list
1. State machine:
   - checking → waiting (good profile), restoring (none good), or a blind wait (list failed).
   - restoring → waiting (an entry added) or starting (no backup, no entry, or the list failed).
   - waiting → online (an address; polled every 2 s) or starting (90 s).
   - starting → online (boot, Ethernet up), refused cable then leaving (menu), hotspot (scan, AP, server), or refused install.
   - hotspot → joining (`join()` + grace), leaving (Stop), retrying (every 300 s with no page hit), or online/refused (Ethernet appears).
   - joining → online/off, or starting (the profile just added is deleted).
   - retrying (`--wait 30`) → online/off or starting.
   - leaving → off.
   - Full table: spec.md plus A1/A3.
2. Profiles: keyfiles in `/etc/NetworkManager/system-connections/` (e.g. "This One.nmconnection"); netplan profiles in `/run/NetworkManager/system-connections/`, generated from `/etc/netplan/*.yaml`. The health check reads `nmcli -t -f NAME,UUID,TYPE,FILENAME connection show`. A profile is good when its FILENAME exists and is non-empty. 0-byte netplan yaml files are logged by name and never deleted.
3. `install_service.sh` writes:
   - `dnsmasq-base` (apt, if missing): NM shared mode needs it for DHCP/DNS.
   - `/etc/polkit-1/rules.d/50-gizzstream.rules`: your user may run the 5 NM actions, secrets included, without a password.
   - `/etc/NetworkManager/dnsmasq-shared.d/gizzstream.conf` with `address=/#/10.42.0.1`: every name resolves to the box, so the captive sheet opens.
   - The unit's `CAP_NET_BIND_SERVICE`: port 80 as your user.
   - All writes use dotted temp names, so a half-written file is never read.
4. A playback page: add `timemachine/wifi/web/<page>.py` with `register(router, machine)` and list it in `web/__init__.py` `PAGES`. The seam is `networks()`, `status()`, `seen()` and `join(ssid, password, hidden)` (docs/UI.md, "The phone page"). Keep the Host guard on POSTs, the absolute form action, no `timemachine.ui` import and no password echo.
5. Screens:
   - S13e-confirm-wifi and S21a-setup-qr to S21k-setup-cable (12 new); S10a-c re-rendered; 58 PNGs in all.
   - The QR matrix is compared with `segno.make` of the join text, and the picture size follows `len(matrix)`.
   - Scan with a phone on the box (H4).
6. Pi commands:
   - Deploy: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/wifi-setup && ~/tm-env/bin/pip install -e . -q && timemachine/bin/trixie/install_service.sh && sudo systemctl restart timemachine`. H1's command also points UPDATE_BRANCH at the build branch.
   - Back to stable: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/stable && ~/tm-env/bin/pip install -e . -q && sudo systemctl restart timemachine`. Set UPDATE_BRANCH back to `stable` in `~/.timemachine_options.txt` if H1 changed it.
   - Once per box after the release: `~/gizzstream/timemachine/bin/trixie/install_service.sh`.
