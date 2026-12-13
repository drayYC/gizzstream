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

3. ✅ A virtual environment that can see those apt packages:
   ```
   python3 -m venv --system-site-packages ~/tm-env
   source ~/tm-env/bin/activate
   ```

4. Install this repo in editable mode, so `git pull` takes effect without reinstalling:
   ```
   git clone https://github.com/drayYC/gizzstream.git ~/gizzstream
   cd ~/gizzstream && git checkout trixie
   pip install -e .
   ```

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
   The script writes `/etc/systemd/system/timemachine.service` with your user
   name and venv path filled in, and enables it. Re-run it if you move the venv.

   Day-to-day commands:
   ```
   systemctl status timemachine            # is it running?
   journalctl -u timemachine -f            # watch its log live (Ctrl+C to stop watching)
   sudo systemctl restart timemachine      # restart after a git pull
   sudo systemctl stop timemachine         # stop it, e.g. to run `timemachine` by hand
   sudo systemctl disable timemachine      # stop it starting at boot
   ```
   Only one copy can own the knobs and screen, so stop the service before running
   `timemachine` by hand. The Artist menu's self-restart works under the service
   (the process replaces itself, so systemd sees the same program keep running).

Not yet adapted for Trixie: `connect_network`, `serve_options`, `update` and
`calibrate` services, so the menu's **Update code** does nothing yet.

## gizzstream additions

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
   saved in `SONOS_SPEAKER` in `~/.timemachine_options.txt`.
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
