# DEPENDENCIES

Purpose: the direct dependencies of each project in this repo, with the version each file asks for.
Style: flat lists, direct dependencies only, current state. `any` means no version is given.

## timemachine (the device)

`setup.py` is what the Pi installs from. `requirements.txt` is the development list.

| Package | setup.py | requirements.txt | Used in |
|---|---|---|---|
| adafruit-blinka | any | any | `controls.py`, `testcontrols.py` |
| adafruit-circuitpython-rgb-display | any | any | `controls.py`, `testcontrols.py` |
| aiofiles | any | any | nothing |
| aiohttp | any | any | nothing |
| cherrypy | any | any | `serve_options.py` |
| gpiozero | any | any | `controls.py`, `livemusic.py`, `m78rpm.py`, `testcontrols.py`, `ui/display.py`, `ui/app.py` |
| numpy | any | any | `ui/` |
| pexpect | any | missing | `bluetoothctl.py` |
| Pillow | any | any | `controls.py`, `ui/` |
| plexapi | any | missing | `Archivary.py` (imported when needed) |
| pre-commit | any | any | development tool |
| psutil | any | any | `utils.py` |
| pulsectl | any | missing | `serve_options.py` |
| python-mpv | >=1.0 | any | `GD.py` |
| requests | any | any | `Archivary.py`, `sonos.py` |
| segno | ==1.6.6 | ==1.6.6 | `wifi/qr.py` |
| setuptools | <81 | missing | `pkg_resources` in `Archivary.py`, `controls.py`, `utils.py` |
| soco | ==0.33.0 | ==0.33.0 | `sonos.py` (imported when needed) |
| tenacity | any | any | most modules that use the network or hardware |
| wheel | any | any | build tool |
| pytest, tox | not listed | any | tests |

## System packages on the Pi

From apt: `git`, `mpv`, `libmpv-dev`, `python3-venv`, `python3-dev`, `python3-libgpiod`, `python3-lgpio`,
`python3-gpiozero`, `python3-pil`, `python3-numpy`.

Also from apt, by `install_service.sh`: `dnsmasq-base`, which NetworkManager runs for the Wi-Fi setup hotspot. Used but not installed by this repo: `network-manager` (`nmcli`), `polkit`, and `iw` (read only, to print the Wi-Fi country).

## cloud_server

From `cloud_server/requirements.txt`: Flask, google-cloud-storage, gunicorn, requests, tenacity, pytest, pre-commit and
wheel, all `any`, plus `timemachine` from `eichblatt/deadstream@dev`. That is the upstream project, not this fork.

## update_cloud_meta.py

Needs google-cloud-storage, which only `cloud_server/requirements.txt` lists.

## Do not use: requirements.lock.txt

It is an upstream lock file and does not match this project:

- It pins `python-mpv==0.5.2`, which fails with libmpv 2.
- It has no soco, numpy, plexapi or setuptools.
- It installs `timemachine` from `eichblatt/deadstream@main`.

`timemachine/bin/update.sh` reads it when updating a device.
