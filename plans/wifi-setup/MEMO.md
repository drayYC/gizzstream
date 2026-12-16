# Memo: wifi-setup (choices the brief leaves open; its Rulings stand)
1. **The new package must install** (brief gap: the limit "setup.py: only segno"; `setup.py:16-22` lists packages by hand, no `find_packages`).
   - a) Also add `timemachine.wifi` and `timemachine.wifi.web` to `packages` and `package_dir`, with a packaging test.
   - b) Only segno; rely on the Pi's editable install finding the folders (a normal install ships without them).
   - Recommendation: a.
2. **segno in the Mac test venv** (brief gap: `DEVELOP.md` is outside the release list; its venv line `:47` lacks segno, so the suite fails to import on a fresh venv).
   - a) Add `release: DEVELOP.md`; its venv line gains `segno==1.6.6`.
   - b) Leave `DEVELOP.md`; `docs/DEPENDENCIES.md` and REPORT say to install segno by hand.
   - Recommendation: a.
3. **"Scan again" while the hotspot is up** (brief gap: ruling 4 assumes a refused scan only keeps the list; discovery found reports that a scan in AP mode on the Pi 4 radio can drop the phone).
   - a) As ruled: the page offers Scan again; H4 gains one step that presses it and records whether the phone stays.
   - b) No Scan again; the page says the list is from when setup began, keeps "My network isn't listed", and the list is refreshed during each 300 s saved-network retry.
   - Recommendation: b. The page never risks dropping the phone, which is ruling 4's aim.
4. **A box updated but not re-installed** (brief gap: no polkit rule, dnsmasq file or port-80 capability; the hotspot or the page then cannot start).
   - a) Notice "Couldn't start Wi-Fi setup / Run install_service.sh once" (precedent: Restart's notice), then back to waiting (boot) or Dial (menu); retried at the next 90 s boot wait.
   - b) Log only; the boot screens stay on "Still looking for Wi-Fi" as today.
   - Recommendation: a.
5. **Profiles the box deletes** (brief gap: ruling 3 and the join flow name no deletes). (i) On restore, a listed Wi-Fi profile whose file is empty is deleted before its network is added back; (ii) after a failed phone join, the profile it just made is deleted (older ones untouched); (iii) after a successful join, other saved profiles for the same network name are deleted.
   - a) All three. b) (i) and (ii) only; same-name profiles stay side by side.
   - Recommendation: a. Without (iii), H5's old wrong password keeps competing with the new one.
6. **The 300 s retry after setup from the menu** (brief gap: ruling 2's retry is written under "automatic, at boot").
   - a) Same rule: with no phone on the page for 5 minutes, the box tries the saved network and, if it joins, returns to Dial.
   - b) Menu-started setup stays up until Stop or a phone join.
   - Recommendation: a. The box never sits in setup unattended.
## Facts from the brief check
- The screen set is `test/ui_samples.py` `SCREENS` plus `SCREEN_NAMES` (46) in `test/test_ui_screens.py`; `tools/render_screens.py` only reads it. `get_ip` is `timemachine/ui/adapters.py:295`. No JUnit config exists (`--junitxml` on the command line). `agents/IMPLEMENTATION.md` has no ui-polish or sonos-length entries.
- `requirements.lock.txt` is the dead upstream file (`docs/DEPENDENCIES.md:47`); the build leaves it alone. `~/.venvs/gizzstream` has no segno today: it must be installed there before Phase 5.
Reply with the numbers you want changed, or 'as recommended'.

Owner answer:
As recommended
