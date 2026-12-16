# Set up a development environment

1. Clone the repo
2. `cd deadstream`
2. Run `python -m venv env` to create a python virtual environment
3. Activate the virtual environment by `source env/bin/activate`
4. Run `pip install -r requirements.txt` to install required packages (into the virtual environment)

# MPV (libmpv) on Fedora

Fedora's package repository does not have mpv, but it is in the RPM Fusion repository.

Follow the instructions at https://rpmfusion.org/Configuration/ to enable the RPM Fusion
repository.

```bash
dnf install \
    https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-$(rpm -E %fedora).noarch.rpm \
    https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-$(rpm -E %fedora).noarch.rpm
```

Once Fusion is enabled, install libmpv.

```bash
dnf install mpv-libs-devel
```

# Tox complaining about missing modules

If you make a change that requires re-building the tox virtual environment(s),
such as changing the `install_requires` in `setup.py`, use:

```
tox --recreate
```

This will force tox to rebuild its virtual environments.

# Running the tests on a Mac (gizzstream)

The Pi-only libraries (`board`, `digitalio`, `adafruit_rgb_display`, `gpiozero`, `mpv`)
cannot be imported on a Mac. `test/conftest.py` replaces them with fakes before any
`timemachine` module loads (on the Pi too), so the tests never touch pins, the display
or audio. Create the environment once:

```
python3.13 -m venv ~/.venvs/gizzstream && ~/.venvs/gizzstream/bin/pip install pytest Pillow numpy tenacity requests psutil segno==1.6.6 "setuptools<81"
```

Run the tests from the repository root (no editable install needed):

```
~/.venvs/gizzstream/bin/python -m pytest test/
```

- `GIZZ_SCREENSHOTS=<folder>`: saves the last image each test sent to the fake screen as
  `<test name>.png` in that folder (created if missing). Unset, nothing is written.
- `GIZZ_ARCHIVE_TESTS=1`: also runs `test/test_archivary.py`, which is not collected otherwise.
  Those tests use the network, run `sudo` and delete cached tape metadata files, so use this only on a machine you trust with that.
- The new screens are compared with reference pictures, and that needs Pillow's `raqm` text layout. On a Mac:
  `brew install fribidi`. Check it:

  ```
  ~/.venvs/gizzstream/bin/python -c "from PIL import features; print(features.check('raqm'))"
  ```

  It must print `True`. Without it, the tests that compare text **fail** (they do not skip) with the message
  `raqm text layout is off, so text spacing cannot match the references. On a Mac: brew install fribidi. See DEVELOP.md.`
  The render tool prints the same message and goes on.
- The new UI engine (`timemachine/ui/`) is described in `docs/UI.md`.
