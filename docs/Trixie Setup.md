# Running on Raspberry Pi OS Trixie (Debian 13)

Notes from bringing up a Time Machine v2.1 PCB on a Raspberry Pi 4B with
**Raspberry Pi OS Lite (64-bit), Trixie, kernel 6.18, Python 3.13**.
Steps marked ✅ have been tested on real hardware.

## What changed vs. the original instructions

| Problem on Trixie | Fix in this branch |
| --- | --- |
| `python-mpv==0.5.2` calls `mpv_detach_destroy`, which libmpv 2 removed | require `python-mpv>=1.0` |
| Python 3.12+ venvs no longer ship setuptools, but `pkg_resources` is used at runtime | require `setuptools<81` |
| `RPi.GPIO` needs compiling and nothing imports it (gpiozero uses lgpio) | dropped from requirements |
| The kernel SPI driver owns CE0, so `DigitalInOut(board.CE0)` fails as "busy" | pass `cs=None` and let the kernel drive CE0 |
| Some ST7735 boards show red and blue swapped | add `bgr : true` to `~/.screen_desc` |
| `/tmp` is now its own tmpfs, so saving the show list with `os.rename` from `/tmp` failed silently ("All archives ... are empty") | write temp files next to the target and use `os.replace` |
| `config.txt` moved to `/boot/firmware/`, so `board_version.sh` reported a v1 board and moved Rewind to GPIO3 (the power button) | check `/boot/firmware/config.txt` first |

## Pin map (Time Machine v2.1 PCB) ✅

| Part | GPIO (BCM) |
| --- | --- |
| Year knob clk / dt / push | 22 / 16 / 23 |
| Month knob clk / dt / push | 5 / 12 / 6 |
| Day knob clk / dt / push | 17 / 13 / 27 |
| Select / Play-Pause / Stop / FFwd / Rewind | 4 / 20 / 2 / 26 / 21 |
| Power (gpio-shutdown) | 3 |
| Screen: DC (A0) / RESET / backlight | 24 / 25 / 19 |
| Screen: SPI0 SCLK / MOSI / CE0 | 11 / 10 / 8 |

Because GPIO19 (backlight) and GPIO21 (Rewind) are taken, an I2S DAC such as a
PCM5102 (needs GPIO18/19/21) cannot be added without modifying the board. Use the
Pi's 3.5mm jack, a USB DAC, or Sonos instead.

## Setup

1. ✅ Enable SPI and the power button, then reboot:
   ```
   sudo raspi-config nonint do_spi 0
   echo "dtoverlay=gpio-shutdown" | sudo tee -a /boot/firmware/config.txt
   sudo reboot
   ```
   Check: `ls /dev/spidev*` shows `/dev/spidev0.0  /dev/spidev0.1`.

2. ✅ System packages (hardware libraries come from apt; they are built for this OS):
   ```
   sudo apt install -y git mpv libmpv-dev python3-venv python3-dev \
     python3-libgpiod python3-lgpio python3-gpiozero python3-pil python3-numpy
   ```
   Note: the new screens need Pillow's `raqm` text layout. Check it:
   ```
   python3 -c "from PIL import features; print(features.check('raqm'))"
   ```
   On a box set up with these steps it prints `True`, and nothing more is needed.
   Only if it prints `False`: update this program first, then run
   `sudo apt install libfribidi0`. This line is **not** tested on a box. An older
   version's classic screen can crash at startup once `raqm` is on, and classic
   text is then spaced slightly differently.

3. ✅ A virtual environment that can see those apt packages:
   ```
   python3 -m venv --system-site-packages ~/tm-env
   source ~/tm-env/bin/activate
   ```

4. Install this repo in editable mode, so `git pull` takes effect without reinstalling:
   ```
   git clone https://github.com/drayYC/gizzstream.git ~/gizzstream
   cd ~/gizzstream && git checkout main
   pip install -e .
   ```
   After its first update a box is on a commit, not on a branch, and `git pull`
   no longer applies. See Updates below.

5. Per-device settings in your home folder:
   ```
   echo "bgr : true" > ~/.screen_desc   # only if red/blue are swapped
   echo 7 > ~/.knob_sense               # knob direction; 7 = all three flipped
   ```
   Note: the on-device calibration (`calibrate`) rewrites `~/.screen_desc` and drops the `bgr` line.

6. Run it by hand:
   ```
   timemachine
   ```

7. Start on boot. The upstream services in `timemachine/bin/` assume a
   `deadhead` user, `wpa_supplicant` and PulseAudio, none of which apply on Trixie
   (it uses NetworkManager, and mpv plays straight to ALSA). Use the Trixie
   version instead, which runs as you, from your venv:
   ```
   source ~/tm-env/bin/activate
   ~/gizzstream/timemachine/bin/trixie/install_service.sh
   sudo systemctl start timemachine
   ```
   The script first installs the password-free sudo rule (see **The
   password-free rule** under Updates). Then it installs two units,
   `/etc/systemd/system/timemachine.service` and
   `/etc/systemd/system/gizzstream-update.service`, with your user name and venv
   path filled in. It enables only `timemachine`. The update unit is never
   enabled: an update starts it. Re-run the script if you move the venv.

   Day-to-day commands:
   ```
   systemctl status timemachine            # is it running?
   journalctl -u timemachine -f            # watch its log live (Ctrl+C to stop watching)
   sudo systemctl restart timemachine      # restart after a change by hand
   sudo systemctl stop timemachine         # stop it, e.g. to run `timemachine` by hand
   sudo systemctl disable timemachine      # stop it starting at boot
   ```
   Only one copy can own the knobs and screen, so stop the service before running
   `timemachine` by hand. The Artist menu's self-restart works under the service
   (the process replaces itself, so systemd sees the same program keep running).

Not yet adapted for Trixie: `connect_network`, `serve_options` and `calibrate`
services. The menu's **Update code** works: see Updates below. Wi-Fi setup works
on the new screen: see **Wi-Fi setup** below.

## Updates

A box follows the remote branch `stable`. The owner moves it forward when a
version is ready. Nothing updates by itself: no timer, no schedule.

**Install by hand, once.** A box gets the updater by hand the first time, from a
`stable` that already holds it. After that, updates work from the box:
```
cd ~/gizzstream && git fetch origin && git checkout --detach origin/stable
source ~/tm-env/bin/activate
pip install -e .
~/gizzstream/timemachine/bin/trixie/install_service.sh
sudo systemctl restart timemachine
```
The installer also writes the password-free rule. Without it the box cannot
restart itself after an update. See **The password-free rule** below.

**Release (owner).** Move `stable` to `main`. Git refuses unless it is a
fast-forward, and that is the rule: a box never goes backwards.
```
git push origin main:stable
```
A release that changes `timemachine/updater.py` can break updating and
recovery on every box. Try it first on your own box: set its `UPDATE_BRANCH` to
`main` and update it before you move `stable`.

**Update from the box.** Press the Month knob and choose **Update code**, or
hold Stop for about 5 s. The screen shows `Checking...`, `Updating...` and
`Restarting...` (this last one may flash by unseen), then `Up to date`,
`No network`, `Update failed` or `Rolled back`. After a good update the
program restarts by itself.

**Update over SSH.** Ask first, without changing anything:
```
~/tm-env/bin/gizzstream-update --check
```
Then start the update unit. It waits until the update ends, which can take
minutes:
```
sudo systemctl start gizzstream-update
```
Start an update only through the unit, never by running
`gizzstream-update --apply` yourself.

**What an update does.** It fetches `stable`, moves the clone to that commit
(detached), runs `pip install -e .` only if `setup.py` or `requirements.txt`
changed, then restarts `timemachine`. It counts as good only when the new
program reaches its main loop within 180 s and then stays up for 30 s. The
options file and the downloaded show lists are never changed. The updater keeps
its own files in `~/.gizzstream/` (the record, the journal, the lock, the
health mark and the notice) and touches nothing else there.

**Rollback.** If the new version does not start or does not stay up, the box
puts the old files back, runs pip again if it ran, restarts, and shows
`Rolled back` once for about 5 s. If the download fails, or the checkout fails
and is undone, nothing restarts and the screen says `Update failed`.

**Recovery after a power cut.** Before every start, `timemachine.service` runs
`gizzstream-update --recover`. With an update half done it puts the old files
back first, so the box starts on the old version, and shows `Rolled back`. In
every normal start it does nothing. After three failed tries it gives up and
starts the program on whatever is there. Then you need Raspberry Pi Connect.

**Refusals.** The update says `Update failed` and changes nothing if a tracked
file has local edits, if `stable` does not continue from the box's commit, if a
file the new version adds is already on disk, or if the box has no password-free
restart rule (see below). A box that is ahead of `stable` gets
`Update failed` until `stable` catches up.

**The password-free rule.** The updater and the menu run `sudo` with no
terminal to type a password into. A box needs one rule file,
`/etc/sudoers.d/gizzstream` (owner root, mode 0440), or the updater cannot
restart the program, and the Shutdown and Restart entries of the menu fail. The
installer writes it. **Run the installer once on each box after the release
that brings it.** An update never touches `/etc`, so it cannot do this for you.

The file holds one comment line and these five rules, with your user name in
place of `USER`:
```
USER ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block gizzstream-update
USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart timemachine.service
USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart --no-block timemachine.service
USER ALL=(root) NOPASSWD: /usr/sbin/poweroff ""
USER ALL=(root) NOPASSWD: /usr/sbin/reboot ""
```
The `""` after `poweroff` and `reboot` allows no argument at all. There is no
wildcard, no alias, no `Defaults` line and no bare `systemctl`: only these five
commands, and nothing else.

The installer works in this order. It checks that a venv is active and that
`timemachine` and `gizzstream-update` are installed in it. It checks the user
name: lower-case letters, digits, `_` and `-`, and not `root`. It writes the
rule to `/etc/sudoers.d/gizzstream.new` (sudo ignores a name with a dot, so a
half-written file is never read), sets mode 0440, checks it with
`visudo -cf`, and only then renames it to `/etc/sudoers.d/gizzstream`. Then it
does the Wi-Fi setup steps: it installs `dnsmasq-base` if `dpkg -s` says it is
missing, writes the polkit rule and the dnsmasq file (each as a dotted `.new`
file, then `mv -f`), and prints the Wi-Fi country from `iw reg get` (information
only; a missing or failing `iw` never stops the install). After that it writes
the two units, runs `daemon-reload` and enables `timemachine.service`. If any
step of the rule fails, it removes the new file, says so, and exits 1; an earlier
rule file stays as it was. A failure of the Wi-Fi files does the same and
leaves the units unchanged.

What it prints, word for word:
```
Activate your venv first, for example: source ~/tm-env/bin/activate
$VIRTUAL_ENV/bin/timemachine not found. Run 'pip install -e .' in the repo first.
$VIRTUAL_ENV/bin/gizzstream-update not found. Run 'pip install -e .' in the repo first.
The user name <name> is not allowed in the sudo rule: use lower-case letters, digits, _ and -, and not root.
The sudo rule was not installed and nothing else was changed.
dnsmasq-base is not installed and could not be installed. Run 'sudo apt-get install dnsmasq-base', then run this script again.
The Wi-Fi setup files were not installed and the units were not changed.
Wrote /etc/sudoers.d/gizzstream for user <user>
dnsmasq-base is already installed        (or: Installed dnsmasq-base)
Wrote /etc/polkit-1/rules.d/50-gizzstream.rules and /etc/NetworkManager/dnsmasq-shared.d/gizzstream.conf for user <user>
Wi-Fi country (should name yours, not 00):        (then up to three lines from iw; or: iw not found, so the Wi-Fi country was not checked)
Wrote /etc/systemd/system/<unit> for user <user>, venv <venv>
Enabled: it will start at every boot. Start it now with: sudo systemctl start timemachine
```
The first five and the two after them are the refusals and the failures. The
`Wrote` lines and `Enabled` are the good run.

**The first update to this version.** The old updater on the box has no rule to
check, so it is the one that does this update. Start it over SSH, then run the
installer, then restart:
```
sudo systemctl start gizzstream-update
~/tm-env/bin/gizzstream-update --check      # repeat until it says Up to date
source ~/tm-env/bin/activate
~/gizzstream/timemachine/bin/trixie/install_service.sh
sudo systemctl restart timemachine
```

**Check the rule.** This must list the five lines and ask for no password:
```
sudo -k; sudo -n -l
```
A single check passes also after a recent password or any other password-free
entry, so it does not prove the rule alone. The updater makes its own early check
after it finds a new version and before it moves anything: it runs
`sudo -n -l systemctl restart timemachine.service`. If that fails the update ends
`Update failed`, changes nothing, and `update.json` says:
```
This box may not restart itself without a password. Run timemachine/bin/trixie/install_service.sh once.
```

To see what a box has before you change anything:
```
command -v systemctl; ls -l /usr/sbin/poweroff /usr/sbin/reboot; sudo --version | head -1; sudo visudo -c
```

**Remove the rule.**
```
sudo rm /etc/sudoers.d/gizzstream
```
The updater's early check then ends every update with `Update failed`, and the
menu's Shutdown and Restart ask for a password nobody can type. Run the
installer to put the rule back.

A release that changes one of these five commands must say so in its notes, and
every box then runs the installer again. The 78 rpm Month hold has no rule,
because no button reaches it.

**Changing the channel.** The branch is `UPDATE_BRANCH` in
`~/.timemachine_options.txt` and defaults to `stable`. Stop the program, edit
the value, and start it again. The running program must be restarted, or it may
write the old value back:
```
sudo systemctl stop timemachine
nano ~/.timemachine_options.txt
sudo systemctl start timemachine
```

**When a release changes a unit file.** Updates never change files outside the
clone. Run the installer again on the box, then restart:
```
source ~/tm-env/bin/activate
~/gizzstream/timemachine/bin/trixie/install_service.sh
sudo systemctl restart timemachine
```

**Where to look when one fails.**
```
cat ~/.gizzstream/update.json
journalctl -u gizzstream-update
journalctl -u timemachine
```
`update.json` has the state and a plain message.
`journalctl -u gizzstream-update` has each step. The recovery step logs under `timemachine`.

When the menu cannot start an update, `timemachine` logs one line:
`Could not start the update: ` followed by the last line of the error text (at
most 200 characters), or `timed out`, `could not be run` or `exit code N`. The
screen shows `Update failed`. If the text speaks of a password, the rule is
missing: run the installer.

These logs hold Plex login details. Read them on the box. Never paste a log into
a chat, an issue or an email.

## gizzstream additions

These describe the classic screen's menu. The new screen's menu is described under
**The new screen and the classic screen**.

- **Artist menu.** Press the Month knob for the menu, choose **Artist**, then pick
  **All** or one artist with the Year knob and press Select. The choice is saved
  to `COLLECTIONS` in `~/.timemachine_options.txt` and the program restarts itself
  to load that archive. The list contains every collection that has been
  downloaded (folders named `timemachine/metadata/<collection>_ids`).
- **Adding an artist.** Add its archive.org collection name to `COLLECTIONS` once
  (comma-separated), run `timemachine`, and it is downloaded and appears in the
  Artist menu from then on. To find a collection name, run
  `curl -s https://archive.org/metadata/<any-show-identifier>/metadata/collection`.
- **Short names on screen** come from `ARTIST_NICKNAMES` in `timemachine/livemusic.py`.
- **Skip empty dates.** Day jumps to the next/previous show in the month. Month
  jumps to the next month with a show (turning forward) or the previous one
  (turning back), within the year. Year lands on the show nearest the same month.
  Years with no shows at all can still be passed through.
- **Menus** show a solid highlight bar on the current choice and an `n/total`
  hint when the list is longer than the screen.

## Playing on Sonos

The box can play through a Sonos room instead of its own audio output.

1. Install the Sonos library into the venv, then restart the service:
   ```
   ~/tm-env/bin/pip install soco==0.33.0
   sudo systemctl restart timemachine
   ```
2. The Raspberry Pi and the Sonos speakers must be on the same network.
3. Press the Month knob for the menu and choose **Speaker**. The screen shows
   `Searching...`, then a list: **Cancel**, **This box**, and each Sonos room found.
   Pick a room with the Year knob and press Select. The box restarts and plays in
   that room from then on. Pick **This box** to go back to the jack. The choice is
   saved in `SONOS_SPEAKER` in `~/.timemachine_options.txt`. On the new screen the list
   is **This box**, the rooms, **Search again** and **Back**, and the switch happens in
   place with no restart. These steps describe the classic screen.
4. If the saved room cannot be found when the box starts (the speaker is off, or
   the network is not up), the box plays on its own audio output and shows
   `Sonos <room> not found` for a few seconds. The saved name is kept, so the next
   start looks for the room again.

What to expect:

- Loading a show replaces the room's queue and turns shuffle and repeat off.
- Set the volume in the Sonos app. The box does not change it.
- Set breaks are skipped.
- Plex shows, and shows that are only on the box's own disk, do not play on Sonos.
  The screen says `No Audio` and goes back to the show that was loaded before.
  They still play on the box's own audio output.

## Wi-Fi setup

With `UI` `gizz`, a box with no network makes its own Wi-Fi so you can give it one from a phone. The classic
screen has none of this: `connect_network` is still not adapted, and a `classic` box does nothing.

**Once per box.** Run `install_service.sh` after the release that brings this. It installs `dnsmasq-base` (which
NetworkManager uses for the hotspot), a polkit rule so the program may drive NetworkManager (your user only, five
exact actions), and a dnsmasq file; see **The password-free rule** for the order and the printed text. It also
prints the Wi-Fi country from `iw reg get`: it must name yours, not `00`, or the hotspot may not start. An update
never touches `/etc`, so this is by hand, and until it is run the screen says `Run install_service.sh once`
when setup is refused. Then restart `timemachine`; the unit now also lets the program use port 80.

**At power-on with no network.**
1. The box checks its saved Wi-Fi profiles. If none is usable it puts back the networks it remembers in
   `~/.gizzstream/wifi-backup.json` (the last five, with passwords; a file only you can read).
2. It waits 90 s for an address. With the network-online wait this is about 2.5 minutes from power-on.
3. Then the screen shows a QR code and, every 6 s, the name `TimeMachine-XXXX` in text. This is an open Wi-Fi
   network. Join it from a phone (scan the QR, or pick the name).
4. The phone opens the setup page by itself, or open `http://10.42.0.1`. Pick your network, type its password, press
   Join. The phone leaves the box's Wi-Fi; watch the box's screen: `Joining`, then `Joined`, then it loads.
5. A wrong password shows `Couldn't join` on the box and the page again. The box forgets the failed network.
6. While waiting, every 5 minutes the box drops the hotspot for up to about 30 s to try its saved network, unless someone
   opened the page in that time.

**From the menu.** WI-FI (after INFO) asks `Set up Wi-Fi?`. Music stops. Stop on the code screen goes back to the
Dial and reconnects the saved network (about 30 s). Setup from the menu is refused (`Unplug the network cable first`)
while an Ethernet cable has an address.

**No setup beside a cable.** The hotspot shares the box's connection with phones that join it, so setup never runs
while Ethernet is up: an Ethernet address ends a boot setup and stops a menu one. Test setup with Ethernet unplugged.

**Things to know.**
- The hotspot is open (no password) and the page is plain HTTP, so someone in radio range during setup could see
  the password you type or join the box to their own network. Setup is on only when there is no network or you ask.
- The list of networks is from when setup began (and each 5-minute retry); the page has no "Scan again".
- WEP and company (802.1X) networks are not listed; this page cannot join them.
- The box never changes the files in `/etc/netplan`. A 0-byte one is only logged by name.

## The new screen and the classic screen

The screen is chosen by the option `UI` in `~/.timemachine_options.txt`. The new screen
(`gizz`) is the default: a box with no `UI` key runs it. A file that says `classic` keeps the
classic screen, as a choice. The archive, the players and Sonos are the same code on both
screens.

1. Get a version that holds the new screen onto the box (see **Updates**), and make sure the
   password-free rule is installed. The switch, and the new menu's Update, Restart and Shut down,
   use it.
2. Go back to classic when you need it. This sets `UI` to `classic`, keeps every other option and
   restarts the service:
   ```
   cd ~/gizzstream
   ~/tm-env/bin/python tools/ui_switch.py classic
   ```
3. Switch to the new screen again:
   ```
   ~/tm-env/bin/python tools/ui_switch.py gizz
   ```

The tool prints the old and new value of `UI` and whether it restarted. `--no-restart` only
writes the key; the screen changes at the next start. If it says the restart was refused, run
`~/gizzstream/timemachine/bin/trixie/install_service.sh` once. The key is already written, so
`sudo systemctl restart timemachine` finishes the switch.

What to expect on `gizz`:

- The box boots, browses, plays, pauses, skips and sleeps on the new screens. The Month knob press
  opens the menu: Artist, Speaker, Random show, This day, Tour mode, Tapes, Visuals, Volume, Info, Wi-Fi, Update, Restart and
  Shut down. Music keeps playing while it is open. Month goes back, Stop closes it, and so does 30 s
  with no input.
- Speaker switches live: the music carries on in the new room or on the box's jack at the same
  track, with no restart. Artist still restarts the program.
- Stop hold and Month hold do nothing. Year hold saves or removes a favorite show. Update is a menu row; over SSH, see **Updates**.
- Settings are in `~/.gizzstream/ui.json` (brightness, ambient delay, frame rate). The file is
  optional. See `docs/UI.md`, "The app".
- To time the screen on the panel, stop the service first, then run the demo:
  ```
  sudo systemctl stop timemachine
  ~/tm-env/bin/python tools/ui_demo.py
  sudo systemctl start timemachine
  ```
