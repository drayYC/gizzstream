# TECHSTACK

Purpose: the languages, libraries, tools and runtimes this project uses, and the stack decisions behind them.
Style: current state only, no history. Package versions are in `docs/DEPENDENCIES.md`; how the parts fit is in `docs/ARCHITECTURE.md`.

## Language

- Python only, plus bash for services and device setup.
- Working target: **Python 3.13**, on the Pi (Raspberry Pi OS Trixie) and in the Mac test environment.
- `setup.py` still says `python_requires=">=3.6"`; that is inherited, not tested.

## Device

- Raspberry Pi 4B on Raspberry Pi OS Trixie, with a Time Machine v2.1 board. Nothing else is supported. Pin map and setup: `docs/Trixie Setup.md`.
- `gpiozero`: three rotary knobs with push, five buttons.
- `adafruit-blinka` and `adafruit-circuitpython-rgb-display`: ST7735R screen over SPI, 160x128 after rotation.
- The kernel drives the screen's chip-select pin, so the code passes `cs=None`.

## Drawing

- Pillow draws the classic screen (`timemachine/controls.py`).
- Pillow and numpy draw the new UI engine (`timemachine/ui/`).

## Audio

- `python-mpv` 1.0 or later over libmpv 2, for the box's own output. On Trixie mpv plays straight to ALSA.
- `soco` 0.33.0 for Sonos rooms. It is imported only when needed.
- PulseAudio and Bluetooth are optional (`pulsectl`, `pexpect` driving `bluetoothctl`).

## Network and web

- `requests` with `tenacity` retries for archive.org and phish.in. `plexapi` for Plex, imported only when needed.
- `cherrypy` serves the options page on port 9090 (`serve_options`).
- Wi-Fi setup (`timemachine/wifi/`): NetworkManager through the `nmcli` command, an open hotspot with `dnsmasq-base` (from apt) behind it, and a phone page on the standard library's `http.server` (port 80, as the user, by `AmbientCapabilities=CAP_NET_BIND_SERVICE`). `segno` 1.6.6 (pure Python) makes the QR code.

## Cloud (inherited, not maintained)

- `cloud_server/`: Flask and gunicorn on Google App Engine flex, Python 3.10, with Google Cloud Storage.

## Build and packaging

- setuptools through `setup.py`; there is no `pyproject.toml`. The version comes from `timemachine/.latest_tag`.
- `setup.py` imports `distutils`, and the code uses `pkg_resources`. Both need `setuptools<81` on Python 3.12 and later.
- Pi install: `pip install -e .` in a venv made with `--system-site-packages`, so hardware libraries come from apt.
- Keep the install editable: `package_data` leaves out `silence0.ogg`, which the code uses for encore breaks.

## Tests

- pytest. The hardware and mpv are replaced by fakes in `test/conftest.py`, so tests run on a Mac.
- Run from the repo root: `~/.venvs/gizzstream/bin/python -m pytest test/`
- Environment setup and the `GIZZ_*` switches are in `DEVELOP.md`. `test_sonos.py` also needs `soco==0.33.0`, which the
  command there leaves out.
- `tox.ini` runs the same suite with only pytest declared.

## Lint and format

- `.pre-commit-config.yaml`: whitespace, YAML and large-file checks, then autopep8 at 180 columns.
- `.style.yapf` (128 columns) is present, but its hook is commented out.
- Git hooks are not active in a fresh clone: `core.hooksPath` is not set.

## Process

- Features are built with Mason. Each has a folder in `plans/<feature>/` with its brief, spec, amendments and report.
