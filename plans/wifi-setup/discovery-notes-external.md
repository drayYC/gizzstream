DISCOVERY NOTES, wifi-setup, area: external facts. Read-only, no files written.

Brief claims checked: not applicable. This area is external facts only, and the brief's repo claims belong to the other discoverers.

Confidence tags: [V] verified in the cited source today. [M] from memory or inference and NOT confirmed (the on-box H checks must confirm it). The nmcli table in 1(a)-(f) is mostly [M] plus the nmcli manpage, as marked.

## 1. nmcli (NetworkManager, nmcli(1))
Manpage: https://networkmanager.dev/docs/api/latest/nmcli.html. Property reference: https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html

- Terse mode `-t`: `:` and `\` inside a value are escaped with a backslash. This is on by default and `-e no` turns it off [V]. So a profile named `A:B` prints `A\:B:802-11-wireless:/etc/.../A\:B.nmconnection`.
  - Never `split(":")`. Parse with a regex that honours `\:` and `\\`, or use `-g` on one field at a time.
  - The FILENAME field can hold `:` too. Split on the first two unescaped colons only.
  - `-e no` plus `-g` is the safer way to read a single value.
- (a) `nmcli -t -f NAME,TYPE,FILENAME connection show` prints `This One:802-11-wireless:/etc/NetworkManager/system-connections/This One.nmconnection`. TYPE is `802-11-wireless` for Wi-Fi [V by the brief's Pi facts].
  - A profile under `/run/NetworkManager/system-connections/` is in-memory or generated, not persistent. Netplan-generated profiles also land in `/run`, regenerated from `/etc/netplan/*.yaml` at boot [V, sources in (e)].
  - Health check consequence: for a netplan profile, FILENAME points at `/run/...`, not at the yaml. A 0-byte `/etc/netplan/90-NM-*.yaml` yields no profile at all, which matches the Dec 14 failure.
  - Treat "file exists and non-empty" on the FILENAME as necessary, not sufficient. For `/run` files, a separate `/etc/netplan/` scan is the only way to see the yaml.
  - `Wired connection 1` and `lo` are `/run` files, so they are not persistent Wi-Fi profiles.
  - Add `connection.autoconnect`, or at least filter TYPE=`802-11-wireless` and exclude the hotspot profile by name.
- (b) `nmcli -s -g 802-11-wireless.ssid,802-11-wireless-security.key-mgmt,802-11-wireless-security.psk,802-11-wireless.hidden connection show "<name>"`.
  - `-g` is `--mode tabular --terse --fields` [V]. It prints one value per line, no headers. Newlines are not escaped, so a SSID with a newline is a theoretical trap.
  - Fields come in the order requested. An empty value gives an empty line, e.g. psk for an open network and key-mgmt for open.
  - `hidden` prints `yes` or `no` [M].
  - `-s` is required, or psk prints `<hidden>` [V for the flag].
  - `-g` with `ssid` can come back with `\:` escapes; use `-e no` to be safe [M].
  - Pass the NAME or UUID as the argument. Names can contain anything, so prefer the UUID (`-f UUID,...` in (a)). Pass argv as a list, no shell.
  - `psk-flags` can be agent-owned or not-saved (`0x1` or `0x2`). Then the psk is not in the profile and `-s` returns empty or prompts. Treat an empty psk on a `wpa-psk` profile as "cannot back up" [V flags, M behaviour].
- (c) `nmcli -t -f SSID,SIGNAL,SECURITY device wifi list --rescan yes [ifname wlan0]`.
  - `--rescan auto|yes|no`; default `auto` keeps the list under 30 s old [V].
  - It returns one row per BSSID, so dedupe by SSID and keep the strongest. Hidden APs show an empty SSID, so drop them [M].
  - SECURITY is a space-joined string such as `WPA2`, `WPA1 WPA2`, `WPA2 WPA3` or `--` for open [M]. Treat `--` or empty as open. Any WPA/RSN/SAE means a password. Show a lock for everything except `--`.
  - `--rescan yes` can fail or return a stale list when the radio is busy. Scanning can error with "Scanning not allowed immediately following previous scan" (about 4 s throttle) [M]. Catch the error and keep the previous list.
- (d) Open AP hotspot in shared mode. The manpage `device wifi hotspot` auto-secures with WPA and cannot make an open AP [V], so use `connection add`:
  `nmcli connection add type wifi ifname wlan0 con-name gizzstream-setup autoconnect no ssid TimeMachine-ABCD 802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled`
  - Property values are confirmed [V]: mode takes `infrastructure|adhoc|ap|mesh`; band takes `a|bg|6GHz`; channel requires band to be set; ssid is required.
  - No `802-11-wireless-security` setting means open [M]. Do not set key-mgmt.
  - **Trap, address:** `shared` gives `10.42.x.1/24`, with x chosen by NetworkManager, only when no address is configured [V: nm-settings-nmcli ipv4.method]. The settings page does not promise `10.42.0.1`. The brief's server bind and the dnsmasq `address=/#/10.42.0.1` depend on it. Pin it with `ipv4.addresses 10.42.0.1/24`. 10.42.0.1 is what NM assigns first if free, but pinning removes the doubt.
  - Set `autoconnect no` so the setup profile never wins at boot over saved networks. Use a fixed NAME and delete or re-add it.
  - Up: `nmcli connection up gizzstream-setup` (add `--wait 30`). Down: `nmcli connection down gizzstream-setup` [V, manpage says use `connection down`]. Use `connection delete` on setup end if the profile should not persist.
  - Note `connection add` of a hotspot writes a persistent keyfile. Decide whether to keep it or delete it at the end (backup does not cover it).
- (e) WPA-PSK client profile as a keyfile:
  `nmcli connection add type wifi ifname wlan0 con-name "<ssid>" ssid "<ssid>" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "<pw>" [802-11-wireless.hidden yes]`
  - Properties: `key-mgmt` accepts `wpa-psk`, `sae` and others. `psk` is 8-63 ASCII chars or 64 hex; SAE passphrases can be any length [V]. `hidden` is boolean [V]. The brief's 8-63 check matches the WPA2 rule.
  - Add `connection.permissions ""` (leave empty) so it is for all users [V: empty means all users].
  - WPA3-only networks need `sae`. `wpa-psk` against a WPA3-only AP fails. Map the scan SECURITY: if it contains WPA3 and not WPA2, use `sae` [M].
  - Hidden network: `802-11-wireless.hidden yes` on the profile. `nmcli device wifi connect <ssid> password <pw> hidden yes` also works [M, not in the manpage excerpt I could fetch].
  - **Netplan vs keyfile:** NM keyfile profiles live in `/etc/NetworkManager/system-connections/` (default `[keyfile] path`) [V: https://networkmanager.dev/docs/api/latest/NetworkManager.conf.html]. Files must be root-only (no group or other access) or NM ignores them [V: https://networkmanager.dev/docs/api/latest/nm-settings-keyfile.html].
  - A plain `nmcli connection add` on a netplan system writes a keyfile in `/etc/NetworkManager/system-connections/`. That is consistent with the brief's Pi evidence ("This One.nmconnection" made by nmcli on Dec 14). Web sources say nmcli profiles go to /etc keyfiles, not netplan, on the standard Debian NM [https://bugs.launchpad.net/netplan/+bug/1985994; https://www.raspberrypi.com/news/cloud-init-on-raspberry-pi-os/]. This is only partly verified. Ubuntu's patched NM can write netplan yaml instead; I found no evidence Raspberry Pi OS does.
  - I found NO documented nmcli switch to force keyfile vs netplan, and `connection.keyfile-plugin` is not in the nm-settings-nmcli page. Do not rely on it.
  - Practical rule: on the box, after `connection add`, check `FILENAME` for the new profile (`-f FILENAME`). If it is not under `/etc/NetworkManager/system-connections/`, log the step and treat it as a failed restore. H2 covers this.
  - **Collision trap:** if a netplan profile with the same name or SSID exists in `/run`, the restore creates a duplicate. Look the name up first (`connection show` by name) and use `connection modify` or delete the stale one.
  - `nmcli --offline connection add ...` prints a keyfile to stdout [https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/configuring_and_managing_networking/assembly_networkmanager-connection-profiles-in-keyfile-format_configuring-and-managing-networking]. That is an alternative if writing keyfiles directly (0600 root-only) is needed. The service user is not root, so it would still need `sudo` or NM to write. Stay with `connection add`.
- (f) Exit codes [V, https://networkmanager.dev/docs/api/latest/nmcli.html]: 0 ok, 1 unknown, 2 invalid input, 3 timeout (`--wait`), 4 activation failed, 5 deactivation failed, 6 disconnect device failed, 7 deletion failed, 8 NM not running, 10 connection/device/AP does not exist.
  - Wrong password [M]: `connection up` or `device wifi connect` exits 4. The message is "Connection activation failed: (7) Secrets were required, but not provided" or "(...) 802.1X supplicant took too long" style text. A timeout gives exit 3 only if `--wait` is smaller than the activation time.
  - A wrong password makes NM retry and may leave a half-active profile. After exit 4, `connection down` and delete the profile if it was created by the phone join, so the next try starts clean (a bad profile would otherwise keep autoconnecting and fight the hotspot).
  - The brief says never log raw nmcli error text, so log only step plus exit code. Exit 4 is the only wrong-password signal you get; the PSK-wrong vs AP-gone distinction is not available from the exit code alone.
  - Use `--wait 30` on `connection up` to bound the 30 s join [V flag exists, M details].

## 2. Shared mode and dnsmasq
- Shared mode starts its own dnsmasq, with `--conf-dir=/etc/NetworkManager/dnsmasq-shared.d` added only if that directory exists [V: https://raw.githubusercontent.com/NetworkManager/NetworkManager/main/src/core/dnsmasq/nm-dnsmasq-manager.c]. The same source shows `--listen-address=<iface addr>`, `--except-interface=lo`, `--bind-interfaces`. The directory has no mention in the NetworkManager.conf manpage.
  - The `.conf` extension is a dnsmasq rule: with `--conf-dir=dir`, dnsmasq reads all files in the directory (an ending filter applies only with the optional `*.conf` argument) [M]. Name it `gizzstream.conf` as planned.
  - `address=/#/10.42.0.1`: the `/#/` wildcard form [M]. dnsmasq has supported `address=/#/ip` since 2.8x, but verify on the box.
  - Trap: this applies only while the shared dnsmasq is running, as the brief says. The directory must exist and be readable by NM (root) before the hotspot comes up.
- Binary is found with `nm_utils_find_helper("dnsmasq", DNSMASQ_PATH)` [V]. So `dnsmasq-base` (provides `/usr/sbin/dnsmasq`) is what shared mode needs on Debian [M: no source fetched naming the package]. If it is missing, the connection activation fails with an NM error (exit 4).
  - Do not install the `dnsmasq` package (it starts a system daemon on port 53 that conflicts); `dnsmasq-base` is the right one [M].
  - The installer's `dpkg -s dnsmasq-base` check is sound.
- Default subnet `10.42.x.0/24`, DHCP server and DNS forwarder, NAT [V: nm-settings-nmcli ipv4.method]. Default DHCP lease 1 hour; the range follows the address [V: https://networkmanager.dev/docs/api/latest/settings-ipv4.html].
  - NM also enables IP forwarding and NAT even without an uplink; harmless. With no uplink, DHCP gives clients a gateway and DNS of 10.42.0.1 and no internet. Phones then show "no internet" and run captive-portal detection, which is what ruling 5 wants.
- Scanning while in AP mode on brcmfmac (Pi 4): not documented in NM. Kernel reports show that a scan on an AP-mode interface can disconnect AP clients [M from search, https://lore.kernel.org/brcm80211/CAG17S_NgSOPg72_oNOvGsNr_nt5xmbNu4MGPDuVtb2UWjUnnJg@mail.gmail.com/]. A raspberrypi/linux issue describes scan error -52 when client and AP are combined on a Pi 4 [https://github.com/raspberrypi/linux/issues/3671]. A Trixie report has firmware crash with concurrent STA+AP on a Pi 5 [https://github.com/raspberrypi/linux/issues/7092].
  - Consequence for ruling 4: "Scan again" while the hotspot is up may drop the phone's association. The brief says the list stays if the driver refuses, but it may also kill the session. Safest design: no rescan while the hotspot is up, and say "list is from before setup began". If a rescan is kept, treat it as risky and test on the box (add to the H4 steps).
  - `WIFI-PROPERTIES.AP: yes` on unit 1 only says AP is supported, not scan-while-AP.

## 3. polkit
- Action IDs (all standard NM names) [M]: `org.freedesktop.NetworkManager.network-control`, `.settings.modify.system`, `.settings.modify.own`, `.wifi.share.open`, `.wifi.share.protected`, `.wifi.scan`, `.enable-disable-wifi`, `.enable-disable-network`. I could not fetch the policy file (404 on the GitHub path, Anubis block on GitLab). Verify on the box with `pkaction | grep NetworkManager` and `pkaction --verbose --action-id org.freedesktop.NetworkManager.settings.modify.system`. A search result confirms `settings.modify.system` and `.own` exist and that `.system` is `auth_admin_keep` for `allow_any` [partly V via search snippet].
- Which action each step needs [M]:
  - creating or modifying or deleting a system profile: `settings.modify.system`;
  - activating, deactivating: `network-control`;
  - `wifi.share.open` for an open AP (`ipv4.method shared` on an open wifi profile); `wifi.share.protected` for a WPA hotspot;
  - scan: `wifi.scan`;
  - reading secrets of a system connection (`nmcli -s`): I believe `settings.modify.system`. Treat as unconfirmed.
  - `settings.modify.own` is for per-user profiles and is not needed for system profiles.
  - Not needed per the brief: `enable-disable-wifi`. It is only needed if the code toggles the radio (`nmcli radio wifi on`).
  - Gap: `connection reload` and `connection load` may need `.reload`. Not needed unless the code calls them.
- Session fallback: polkit picks `allow_active` for active local sessions, `allow_inactive` for inactive ones, and `allow_any` for everything else, including processes with no session and SSH [M, https://wiki.archlinux.org/title/Polkit]. A systemd service user has no seat or session, so `allow_any` applies. For `settings.modify.system` that is `auth_admin_keep`, so it fails without an agent ("Insufficient privileges"). So yes, a rule is required for the service, even though SSH tests may behave differently. This matches the brief's note that the SSH `nmcli general permissions` output differs from a service.
- Rules syntax [V: https://www.freedesktop.org/software/polkit/docs/latest/polkit.8.html]. Files `*.rules` in `/etc/polkit-1/rules.d` sorted lexically, `/etc` wins on a tie, both dirs are monitored and reloaded on change (no restart needed). ECMAScript 5 only (no arrow functions, no `let`/`const`). `subject.user`, `subject.isInGroup()`, `subject.local`, `subject.active`, `action.id`.
```
polkit.addRule(function(action, subject) {
    var allowed = [
        "org.freedesktop.NetworkManager.network-control",
        "org.freedesktop.NetworkManager.settings.modify.system",
        "org.freedesktop.NetworkManager.wifi.share.open",
        "org.freedesktop.NetworkManager.wifi.scan",
        "org.freedesktop.NetworkManager.enable-disable-wifi"
    ];
    if (subject.user == "<install user>" && allowed.indexOf(action.id) >= 0) {
        return polkit.Result.YES;
    }
});
```
  - Use `==` on `subject.user`. Do not test `subject.local` or `subject.active`: they are false for a service. `indexOf` is ES5. Return nothing otherwise.
  - Polkit version 126 on Trixie: not verified (no source fetched). The syntax above has been stable across versions.
  - Trap: the user name is substituted by the installer at install time. Quote or validate it (no `"` or `\`) before writing it into JS.
  - Debug: `journalctl -u polkit`; add `polkit.log(action.id + " " + subject.user)` temporarily.
  - Trap: `auth-polkit` defaults true [V: NetworkManager.conf]. If the box sets `auth-polkit=false`, the rule is moot. Not expected.
  - Trap: if `settings.modify.system` is missing from the rule, `connection add` fails with "Insufficient privileges" even though `nmcli general permissions` looks fine over SSH.

## 4. Captive portal detection
- Apple (iOS, macOS): `http://captive.apple.com/hotspot-detect.html`. Expected body is HTML whose title and body contain `Success`. Anything else (a redirect, other HTML) triggers the Captive Network Assistant sheet [V via search: https://en.wikipedia.org/wiki/Captive_portal; https://www.purple.ai/guides/captive-portal-detection-cna-android-ncsi]. Older probes: `www.apple.com/library/test/success.html`. Other hosts iOS may probe: `gsp1.apple.com`, `www.appleiphonecell.com`, `www.itools.info`, `www.ibook.info`, `www.airport.us`, `www.thinkdifferent.us` [M].
  - Apple fetches over HTTP with a CaptiveNetworkSupport user-agent. The CNA is a restricted browser: no cookies persisting, and the page must work without JavaScript frameworks. The brief's plain page fits.
  - The CNA sheet shows once on join; if the user dismisses it ("Cancel" then "Use without Internet"), iOS stops probing for that network. Keep the page reachable at `http://10.42.0.1/` for manual open.
  - Trap: if the response is 200 with the page, iOS shows the sign-in sheet because the body is not "Success". It should. A redirect (302 to `http://10.42.0.1/`) also triggers it. The brief's choice (serve the page, not Success) is correct. Returning "Success" would hide the sheet.
  - iOS 14+ may also probe with HTTPS-less DNS only; since DNS wildcard resolves everything to 10.42.0.1, HTTPS probes get connection refused on 443. That is fine for detection, but any `https://` URL the user opens shows a certificate or refused error. No fix without TLS; don't try.
- Android: primary `http://connectivitycheck.gstatic.com/generate_204`, also `http://www.google.com/gen_204`, `http://play.googleapis.com/generate_204`, `clients3.google.com/generate_204`, `clients2.google.com/generate_204`, `connectivitycheck.android.com` [V partly: purple.ai guide lists gstatic, clients2, connectivitycheck.android.com; others M]. A 204 with an empty body means internet is OK. A 200 with a body, or a 30x, means captive portal [M: AOSP treats 200-399 other than 204 as portal; I could not fetch `CaptivePortalProbeResult.java`, so this is unverified here]. No response or DNS failure shows "Connected, no internet" and no sign-in notice [V via purple.ai guide].
  - Android 11+ also probes HTTPS (`https://connectivitycheck.gstatic.com/generate_204`) in parallel. With port 443 closed, the HTTPS probe fails, but the HTTP probe getting a portal-like response is still enough to raise "Sign in to network" [M].
  - Newer Android may use DHCP option 114 or RFC 8908 (Captive Portal API), not required here [M, no source].
  - Firefox: `detectportal.firefox.com/canonical.html` / `firefox-portal-detection.com/generate_204` [V via search: https://firefox-source-docs.mozilla.org/networking/captive_portals.html].
  - Trap: the 302 redirect must use an absolute `Location: http://10.42.0.1/`, not a relative path, and the server must answer on the Host header of the probe (any host), which the catch-all in ruling 5 does.
  - Trap: answering `/generate_204` with 204 would kill the sign-in prompt; the brief says to serve the page instead.
- Wi-Fi QR format [V: https://github.com/zxing/zxing/wiki/Barcode-Contents]: `WIFI:T:<WEP|WPA|WPA2-EAP|nopass>;S:<ssid>;P:<password>;H:<true|false>;;`. Field order does not matter; `H` is optional.
  - Escape `\`, `;`, `,`, `"` and `:` with a backslash. Example: SSID `"foo;bar\baz"` becomes `WIFI:S:\"foo\;bar\\baz\";;`. An SSID that looks like hex (such as `ABCD`) should be wrapped in double quotes.
  - For `TimeMachine-XXXX`: XXXX is hex, so the name contains `-` and letters; it is not all hex because of `TimeMachine-`, so no quoting. The string is `WIFI:T:nopass;S:TimeMachine-AB12;;`. The `nopass` form with no `P:` is accepted by iOS and Android cameras [M].
  - segno ships `segno.helpers.make_wifi(ssid=, password=, security=, hidden=)` that does the escaping [V via Context7: /heuer/segno docs/special-qrcode-factories.rst]. For nopass use `security=None` or omit the password [M, check the signature]. The brief wants to compare the module matrix against `segno.make` of the same text, so build the string yourself (it is one line) and test the helper against it.

## 5. segno and stdlib
- segno 1.6.6, released 2025-03-12, wheel `segno-1.6.6-py3-none-any.whl` (pure Python), `requires_python >=3.5` [V: https://pypi.org/pypi/segno/json]. No 3.13 or 3.14 classifier is listed, so 3.13 support rests on pure-Python and requires_python, not an explicit statement. Dependencies: none [V via Context7 description].
  - Pin `segno==1.6.6` in `requirements.txt` and `requirements.lock.txt` (and `setup.py` install_requires). Check the lock file's format for hashes.
  - The mask/encoder code is plain Python, so the Pi (aarch64) and the Mac behave the same.
- API [V via Context7: https://github.com/heuer/segno/blob/master/segno/__init__.py, docs/make.rst]:
  - `segno.make(content, error=None, version=None, mode=None, mask=None, encoding=None, eci=False, micro=None, boost_error=True)`. `micro=False` gives a QR code (never Micro). `segno.make_qr(...)` is the same with `micro=False`.
  - `error` is `'L'|'M'|'Q'|'H'`, case-insensitive. **Trap:** `boost_error=True` is the default, so `error` is a minimum and segno may raise the level if it does not change the version. For a pinned, reproducible symbol use `boost_error=False`. `version` is an int 1-40; passing it forces the version. A too-small version raises `DataOverflowError` (a `ValueError`).
  - For a ~35-char string, error `L` gives version 2 (25x25 modules), `M` gives version 3 (29x29) [M]. Pinning `error='L'` and `boost_error=False` makes the module count smallest, which suits 160x128 at 3+ px per module (25+8=33 modules x 3 = 99 px, fits; 29+8=37 x 3 = 111 px also fits the 128 px height). Verify the designator with `qr.designator` or `qr.version`.
  - `qr.matrix` is a tuple of bytearrays, 1 = dark, 0 = light, WITHOUT the quiet zone. `qr.matrix_iter(scale=1, border=None, verbose=False)` can add the border. `qr.symbol_size(scale=1, border=None)` returns `(width, height)` including the border; border `None` means the default quiet zone of 4 modules for QR (2 for Micro) [V]. The ISO quiet zone is 4 modules. A 2-module border often still scans but is out of spec.
  - The test idea (matrix equality) works: `segno.make(text, micro=False, error='L', boost_error=False).matrix` is deterministic for a given segno version and mask.
  - `segno` has no decoder, as the brief says. If the architect wants a real decode check, none is available in pure Python here.
- `http.server` and `socketserver` [V: https://docs.python.org/3/library/http.server.html, https://docs.python.org/3/library/socketserver.html]:
  - `ThreadingHTTPServer` (added 3.7) is `HTTPServer` plus `ThreadingMixIn`. `HTTPServer` sets `allow_reuse_address = 1` already [M], while `socketserver.TCPServer` defaults to False [V]. Set `allow_reuse_address = True` explicitly in the subclass if you want it independent of that.
  - Bind with the constructor tuple: `ThreadingHTTPServer(("10.42.0.1", 80), Handler)`. The address must exist on an interface at that moment, so start the server only after the hotspot is up (the brief already says so), or the bind fails with `EADDRNOTAVAIL`. Binding to a specific address also keeps it off other interfaces (Ethernet) [M].
  - `shutdown()` blocks until `serve_forever()` stops, and deadlocks if `serve_forever()` is not running in a different thread [V]. Run `serve_forever()` in a thread, call `shutdown()` then `server_close()` from another. Calling `shutdown()` before `serve_forever()` started blocks forever [M], so guard with a flag.
  - `daemon_threads = True` stops the process waiting on request threads; `block_on_close` is the other related flag [V]. Keep-alive browsers hold threads open, so set `daemon_threads = True` or `server_close()` can hang on exit.
  - Logging: `log_message` writes to stderr with the client IP, and is meant to be overridden [V]. Override it (and `log_error`) so request lines are not logged. The brief forbids logging passwords, and a POST body is never logged by default, but the query string would be. Never put the password in a GET URL.
  - HTTP/1.0 is the default `protocol_version`; fine. If set to HTTP/1.1, every response needs an accurate `Content-Length` [V].
  - Python 3.12 scrubs control characters in log output [V]. No 3.13 changes affect `ThreadingHTTPServer` [V: page lists only `guess_type`].
  - The handler must read at most `Content-Length` bytes and cap it (for example 4 KiB) to avoid a hang.
- systemd [V: https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html]:
  - `AmbientCapabilities=CAP_NET_BIND_SERVICE` with `User=` keeps the capability across the user change; systemd adds `keep-caps` to `SecureBits=` automatically. It works without `CapabilityBoundingSet=`. If a bounding set is set elsewhere, it must include `CAP_NET_BIND_SERVICE`.
  - Ambient capabilities are inherited by child processes, so the `sudo` and `nmcli` children also get it. Harmless.
  - Trap: `NoNewPrivileges=true` would break the `sudo` rules in `/etc/sudoers.d/gizzstream` (setuid binary cannot raise). Check that the existing unit does not set it, and do not add it.
  - Trap: the capability applies only after `daemon-reload` and a restart; the installer already restarts the service. A unit with `AmbientCapabilities` and `User=` needs `Type` unchanged.
  - Alternative for later if port 80 binding is a problem: bind to 8080 and `iptables` redirect. Not recommended; the brief fixed port 80.

## Unverified items to settle on the box (H checks)
1. Whether `nmcli connection add` makes a keyfile on this Trixie image when netplan files exist (check FILENAME after add).
2. Whether `settings.modify.system` is what `nmcli -s -g` needs from the service user (and the `.own`/`.system` defaults in the installed policy).
3. Scan-while-AP behaviour on the Pi 4 brcmfmac (client drop or error).
4. `address=/#/10.42.0.1` accepted by the installed dnsmasq-base version.
5. Android probe response classification (203/200/30x) and which iOS hosts it probes (not verified from AOSP source).
6. Polkit version on Trixie (126 assumed from the brief, no source fetched).

Sources:
- https://networkmanager.dev/docs/api/latest/nmcli.html
- https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html
- https://networkmanager.dev/docs/api/latest/settings-ipv4.html
- https://networkmanager.dev/docs/api/latest/NetworkManager.conf.html
- https://networkmanager.dev/docs/api/latest/nm-settings-keyfile.html
- https://raw.githubusercontent.com/NetworkManager/NetworkManager/main/src/core/dnsmasq/nm-dnsmasq-manager.c
- https://www.freedesktop.org/software/polkit/docs/latest/polkit.8.html
- https://wiki.archlinux.org/title/Polkit
- https://bugs.launchpad.net/netplan/+bug/1985994
- https://www.raspberrypi.com/news/cloud-init-on-raspberry-pi-os/
- https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/9/html/configuring_and_managing_networking/assembly_networkmanager-connection-profiles-in-keyfile-format_configuring-and-managing-networking
- https://en.wikipedia.org/wiki/Captive_portal
- https://www.purple.ai/guides/captive-portal-detection-cna-android-ncsi
- https://firefox-source-docs.mozilla.org/networking/captive_portals.html
- https://github.com/zxing/zxing/wiki/Barcode-Contents
- https://pypi.org/pypi/segno/json
- https://github.com/heuer/segno (Context7 /heuer/segno: docs/make.rst, segno/__init__.py, docs/special-qrcode-factories.rst)
- https://docs.python.org/3/library/http.server.html
- https://docs.python.org/3/library/socketserver.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html
- https://lore.kernel.org/brcm80211/CAG17S_NgSOPg72_oNOvGsNr_nt5xmbNu4MGPDuVtb2UWjUnnJg@mail.gmail.com/
- https://github.com/raspberrypi/linux/issues/3671
- https://github.com/raspberrypi/linux/issues/7092
