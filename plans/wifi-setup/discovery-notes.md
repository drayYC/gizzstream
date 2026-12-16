# Discovery notes: wifi-setup (index)

Four discoverer dispatches, one per area, each saved verbatim:

- `discovery-notes-ui.md`: the new UI's boot path, states, screens, menus, import bounds.
- `discovery-notes-install.md`: `install_service.sh`, units, packaging, docs.
- `discovery-notes-tests.md`: the test harness, fakes, logging and atomic-write conventions.
- `discovery-notes-external.md`: nmcli, shared mode and dnsmasq, polkit, captive-portal probes, segno, http.server, systemd.

## Brief claims checked

Merged from the three repo areas (the external area checks no repo claims). Every file:line and constant in the brief's "Facts about the repo" holds at 2d7dfa54, except these:

1. **`setup.py` limit "only `segno`" differs.** `setup.py:16-22` lists packages explicitly (no `find_packages`), so `timemachine.wifi` and `timemachine.wifi.web` must be added to `packages` and `package_dir` as well (install notes, item 3). A requirement (the package must install) rests on this, so it is the memo's first choice.
2. **`requirements.lock.txt` is a dead upstream file.** `docs/DEPENDENCIES.md:47-55` says "Do not use"; only upstream `bin/update.sh` reads it. The install discoverer recommends leaving it alone; the external one suggested pinning there too.
3. **`DEVELOP.md` is outside the release list.** Its venv `pip install` line (`DEVELOP.md:47`) must gain `segno`, or the test suite fails to import on a fresh Mac venv.
4. **Screen set lives in `test/ui_samples.py`, not `tools/render_screens.py`.** New screens mean edits to `ui_samples.SCREENS` (`:124`), `SCREEN_NAMES` and its count 46 (`test/test_ui_screens.py:488-497`, `:524`), new PNGs, and a docstring naming each screen. All under `release: test/`; `tools/render_screens.py` likely needs no change.
5. **`adapters.py` path.** The brief says `adapters.py:295`; the file is `timemachine/ui/adapters.py:295-298`. Holds otherwise.
6. **No JUnit config exists.** Only `tox.ini`; the agent-run check passes `--junitxml` on the command line.
7. **`agents/IMPLEMENTATION.md` is behind** (no ui-polish or sonos-length entries). The new entry goes at the top of the change log.

## Cross-area findings the architect needs

- **Import bounds.** `screens.py` imports are pinned by exact equality (`test_ui_screens.py:197-204`), so it cannot import `segno`: pass the QR module matrix in. Only `ui/app.py` and `ui/adapters.py` may import `timemachine.wifi` (`test_ui_app.py:3538-3633`); `states.py` and `menus.py` take setup facts as data.
- **`_confirm_choose` falls through to Shut down** (`states.py:1193-1210`): WI-FI needs an explicit branch. `main_rows` indexes `values[name]`, so the new row needs a value; the S10 menu references change.
- **`_load` waits with real time** (`self._stop.wait(IP_RETRY)`). The 90 s and 300 s rules need the injected clock and sleep. New `App` arguments need defaults in `make_app` (`test_ui_app.py:610`) and `th_menu_app`.
- **No input during boot**, so the Stop hint shows only for menu-started setup. `on_ip` accepts only `boot`; returning from setup to boot must reset `_boot_at` and `_slow`.
- **Installer tests** (`test/test_updater.py:2323-2630`) run the real script under a fake `sudo` that exits 97 on unknown calls and pin the exact call order, with only `sed`, `dirname`, `cat` on PATH. `dpkg`, `iw` and `apt-get` need fakes or `command -v` guards. The `timemachine.service` `[Service]` list is pinned at `:2350-2367`, and a new setting needs a `#` comment line before it.
- **Hotspot address.** Shared mode only promises `10.42.x.1`; pin `ipv4.addresses 10.42.0.1/24` on the hotspot profile. `device wifi hotspot` cannot make an open AP: use `connection add ... mode ap`.
- **Netplan profiles appear with FILENAME under `/run/`**, and a 0-byte yaml yields no profile at all. The health check sees it as "no Wi-Fi profile" and scans `/etc/netplan/` separately for the log line.
- **Scan while AP on the Pi 4 (brcmfmac) may drop the phone.** This bears on ruling 4's "Scan again". It is unverified, so plan an H check.
- **Wrong password** is only exit 4 from `connection up`. A failed phone-made profile should be deleted so it doesn't fight the hotspot.
- **Polkit.** A service has no session, so `allow_any` applies and the rule is required. Reading secrets (`nmcli -s`) is believed to need `settings.modify.system`; this is unverified.
- **segno 1.6.6** (pure Python, no deps). Use `error='L'`, `boost_error=False` for a fixed, smallest symbol; `.matrix` has no quiet zone.
- **ThreadingHTTPServer.** `shutdown()` deadlocks unless `serve_forever` runs in another thread. Set `daemon_threads = True`. Override `log_message`. Cap `Content-Length`.
- **Old boxes not re-installed** lack polkit, dnsmasq and port 80. Setup mode must degrade with a log line and a screen message, not crash (precedent: "Run install_service.sh once", `test_ui_polish.py:267`).
