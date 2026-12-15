# ui-render discovery: panel and backlight area

I could not read the `adafruit_rgb_display` source locally. `~/.venvs/gizzstream/lib` has no `adafruit_rgb_display` (glob returned nothing), and I did not find another copy. Item 3 therefore comes from upstream tag 3.12.3, fetched from raw.githubusercontent.com. The fetches went through a summarising model, so the quotes are short and the `_block` and `image` bodies are paraphrased. The mapping in item 3 is derived and cross-checked against the repo's own test (`test/test_ui_engine.py:812`). It has not been run against the real driver. I could not run code, so none of this was executed.

## Brief claims checked (my area)

- **`controls.screen.__init__` at `controls.py:778-850`, built as described: holds.** The class starts at 778 and `__init__` ends at 849.
  - The `ST7735R` call (797-809) matches the brief: `rotation` 90, or 270 when `upside_down`; `cs=None`; `dc` D24; `rst` D25; baudrate 40000000; `width=128+x_offset`; `height=160+y_offset`; `bgr`.
  - It also passes `x_offset` and `y_offset`, which the brief does not mention.
- **Psychedelic panels get a 1 px offset and a 129x161 driver size: holds** (`controls.py:783-786, 804-807`).
- **`__set_psychedelic_row` and `__set_bgr` at `:851-880`: holds** (851-881).
- **`LED(config.screen_led_pin, initial_value=True)` at `controls.py:811`, pin at `config.py:55`: holds** (`screen_led_pin = 19`).
- **`sleep` and `wake` at `:900` and `:909`: holds.** `led.off()` is at 900 and `led.on()` at 909. The methods are at 899 and 906.
- **`tools/pi_bench.py:30` `PANEL_BOX = (0, 0, 127, 159)`: holds.** It does not handle the psychedelic offset (confirmed in item 5).
- **`disp._block(0, 0, 127, 159, data)` with `viz.to_panel_bytes`: holds** (`pi_bench.py:156, 171`).
- **`FakeST7735R` has no `_block`: holds** (`test/conftest.py:23-40`). It only has `image()`, which copies the image into `.images`.
- **`FakeLED` has `on` and `off` only and no PWM: holds** (`conftest.py:49-58`). A `PWMLED` fake does not exist yet. Check `conftest.py` for any `gpiozero` fake that lacks `PWMLED` (see the conftest line in Risks).
- **`requirements.lock.txt` pins `adafruit-circuitpython-rgb-display==3.12.3` and `gpiozero==2.0`.** The brief does not claim this, but it fixes the version for item 3. `requirements.txt` and `setup.py:32` leave both unpinned. A commented-out `==3.10.19` pin sits at `setup.py:31`.

## 1. `controls.screen`

**Where it is built**
- The class is at `controls.py:778`.
- The only constructor call is `controls.py:435` (`self.scr = screen(screen_desc)` in `setup_screen`). `setup_screen` is called from the `TMB` constructor at `controls.py:389-395`.
- `calibrate.py:89` and `connect_network.py:115` pass `screen_desc={"psychedelic_row": False}`. That dict already has the key, so `__set_psychedelic_row` returns early and the file is never read for it. `bgr` is still read from the file.
- The `TMB` default is `{"upside_down": False}` (`controls.py:389`).

**Constructor arguments** (`controls.py:797-809`)
- `rotation_angle = 90 if not desc.get("upside_down", False) else 270` (796).
- `cs=None`. The comment at 787-789 says the kernel owns CE0 on Trixie.
- `dc=DigitalInOut(board.D24)`, `rst=DigitalInOut(board.D25)`, `baudrate=40000000`, `spi=board.SPI()`.
- `width=128+x_offset`, `height=160+y_offset`, `x_offset`, `y_offset`, `bgr=desc["bgr"]`.
- The offset is 1 and 1 when `desc["psychedelic_row"]` is true, otherwise 0 and 0 (783-786).

**Logical size after the driver is built** (813-817)
- The code swaps `disp.width` and `disp.height` when `rotation % 180 == 90`. That gives `self.width` and `self.height` of 160x128, or 161x129 on psychedelic panels.
- The classic image is therefore 161x129 on psychedelic panels, not 160x128.

**`~/.screen_desc` reading** (851-881)
- Both methods return at once if the key is already in `self.desc`. They then default the key to False.
- Each reads `os.path.join(os.getenv("HOME"), ".screen_desc")` when the file exists.
- `__set_psychedelic_row` sets True if any line contains `"psychedelic_row"` and also contains `"true"` (case-insensitive on the `true`). It is a substring test anywhere in the line, and it is not case-folded for the key.
- `__set_bgr` sets True if a line, lower-cased, starts with `"bgr"` and contains `"true"`.
- Both wrap the work in `except Exception: pass`. That swallows a missing HOME (a `TypeError` from `os.path.join(None, ...)`) and I/O errors.
- Both log one `logger.info` line.
- They run once, at construction. The file handle in `open(...).readlines()` is never closed.
- `calibrate.py:152-169` writes `~/.screen_desc` as `psychedelic_row : true|false`. It overwrites the file, so it drops any `bgr` line (`docs/Trixie Setup.md:80`).

**Attribute callers** (grep of `timemachine/`)
- `self.disp` is used only inside the class: `self.disp.rotation`, `.width` and `.height` at 813-818, 838-846, and `self.disp.image(self.image)` at 888. Nothing outside the class touches `scr.disp`.
- `self.desc` is used only inside the class.
- `self.led` is used only at 811, 900 and 909.
- `psychedelic_row` and `x_offset` are used outside the constructor only in the bbox lines (838-846).
- The classic bboxes use `y_offset` and `disp.height`/`disp.width` in landscape coordinates.

**What shared helper would leave classic behaviour unchanged**
- A stdlib-only module-level pair, for example `screen_flags(path=None) -> (psychedelic_row, bgr)`, or two functions, one per key. They must keep the parsing exactly as it is: the substring test for `psychedelic_row`, the `startswith("bgr")` test for `bgr`, all exceptions swallowed, default False.
- The "key already in `self.desc` returns early" guard stays in `controls.py`, because `calibrate.py` and `connect_network.py` rely on it. The `logger.info` lines can stay there too.
- The two private methods become one-line delegates to the helper. Classic behaviour then holds.
- The helper must not import `board` or `adafruit_rgb_display`, so `display.py` and `controls.py` can both import it. `docs/ARCHITECTURE.md:29-30` says `ui` modules import nothing from the rest of the package. Placing the helper in `display.py` would make `controls.py` import from `ui`, which that rule does not forbid but the doc does not describe either. Placing it in `config.py` or `utils.py` would make `display.py` import the package, which breaks that rule.
- `tools/pi_bench.py:108-118` has a third copy of the bgr parsing, with `expanduser` and `except OSError`. Reusing the helper there is the cleanest way to make the tool and the display agree.

## 2. Backlight

- **Object:** `self.led = LED(config.screen_led_pin, initial_value=True)` at `controls.py:811`. It is a plain `gpiozero.LED` (import at `controls.py:33`).
- **Pin:** `config.screen_led_pin = 19` (`config.py:55`). This is the only other use of GPIO19 in the repo. `docs/Trixie Setup.md:28,31` lists 19 as the backlight and as the reason a PCM5102 I2S DAC cannot be added.
- **Sleep:** `screen.sleep()` (`controls.py:899-904`) calls `led.off()`, saves the image bytes, clears the panel (a black push) and sets `sleeping = True`.
- **Wake:** `wake_up()` (906-911) sets `WOKE_AT`, clears `sleeping`, calls `led.on()` and refreshes the screen if `update_now`.
- **Callers of `sleep()`:**
  - `livemusic.py:573`
  - `livemusic.py:862`
  - `livemusic.py:868`
  - `m78rpm.py:543`
  - `m78rpm.py:868`
  - `m78rpm.py:874`
- **Callers of `wake_up()`:** `livemusic.py:320, 375, 382, 444, 551, 818, 829` and the matching `m78rpm.py` lines.
- **Exit:** the repo has no explicit backlight handling at process exit. There is no `led.close()`, no `atexit` use in `timemachine/` for it, and `os._exit(1)` skips `atexit` (`docs/ARCHITECTURE.md:141`). I verified the following from gpiozero upstream, not from the repo:
  - gpiozero registers its own `atexit` shutdown that closes all live devices, so a normal exit closes the LED.
  - `GPIODevice.close()` calls `pin.close()`.
  - In `LGPIOPin.close()` that is just `gpio_claim_input(..., SET_PULL_NONE)`, which turns the pin into a floating input. The backlight level after exit then depends on the board's pull, which the repo does not document.
  - `os._exit` skips this entirely, so the pin keeps its last driven state until the kernel releases the line.
- `plans/ui-engine/discovery-notes-theme.md:207` notes that a failed LED claim only prints a message in the bench tool.
- `tools/pi_bench.py:139-144` opens its own `LED(19, initial_value=True)`. It is never closed or turned off. If the service is running it fails with an exception that is caught and printed.

## 3. `adafruit_rgb_display` 3.12.3

**Source:** upstream `rgb.py` and `st7735.py` at tag 3.12.3 (raw.githubusercontent.com/adafruit/Adafruit_CircuitPython_RGB_Display/3.12.3/adafruit_rgb_display/).

**What the library does**
- `Display._X_START = 0` and `_Y_START = 0` are class defaults. `DisplaySPI.__init__` sets `self._X_START = x_offset` and `self._Y_START = y_offset`. `ST7735R.__init__` passes `x_offset` and `y_offset` through unchanged, as keyword-only arguments, so the controls and bench calls work as written.
- `_ENCODE_POS = ">HH"` and `_ENCODE_PIXEL = ">H"`. `_encode_pos(x, y)` is `struct.pack(">HH", x, y)`.
- `_block(x0, y0, x1, y1, data)` does three writes:
  - `write(_COLUMN_SET, _encode_pos(x0 + _X_START, x1 + _X_START))`
  - `write(_PAGE_SET, _encode_pos(y0 + _Y_START, y1 + _Y_START))`
  - `write(_RAM_WRITE, data)`
  - Coordinates are inclusive.
- `DisplaySPI` does not override `_block`.
- `image(img, rotation=None, x=0, y=0)`:
  - `rotation` falls back to `self.rotation`.
  - If it is non-zero, `img = img.rotate(rotation, expand=True)` (PIL rotates counter-clockwise).
  - It raises `ValueError` if `x + w > self.width` or `y + h > self.height`. These are the driver's portrait sizes, 128x160 or 129x161.
  - `pixels` come from `image_to_data` with numpy. Each pixel is RGB565, high byte then low byte, rows top to bottom (big-endian).
  - It then calls `_block(x, y, x + w - 1, y + h - 1, pixels)`.
- Rotation does not change `width` or `height`, and the rotation property does not either.
- `ST7735R._INIT` sets `_MADCTL` to `0xC8`. `init()` writes `0xC0` if `bgr` is true (the summariser's wording is "if `self._bgr`"). So `rotation` is applied to the image data and not to the panel's memory-access order. That is why a pushed rectangle must be given in portrait order.

**Mapping**

Let `W=160, H=128` be the landscape size. A landscape pixel `(X, Y)` is mapped to a portrait pixel `(px, py)` by `rotate(rotation, expand=True)`:
- **Rotation 90** (CCW): `px = Y`, `py = W-1-X`. Check with the top-right landscape corner `(159, 0)`: it goes to `(0, 0)`, the portrait top-left. That is the rotate-90 rule.
- **Rotation 270** (CW): `px = H-1-Y`, `py = X`. Check with the top-left landscape corner `(0, 0)`: it goes to `(127, 0)`, the portrait top-right.

For a landscape region `(x, y, w, h)` the inclusive portrait rectangle for `_block` is:

| Rotation | `x0` | `y0` | `x1` | `y1` | Portrait width x height |
|---|---|---|---|---|---|
| 90 | `y` | `W-x-w` = `160-x-w` | `y+h-1` | `W-1-x` = `159-x` | `h` x `w` |
| 270 | `H-y-h` = `128-y-h` | `x` | `H-1-y` = `127-y` | `x+w-1` | `h` x `w` |

**Byte order of the data sent**
- The portrait rectangle is `h` pixels wide and `w` rows tall. Bytes go row by row in `_block` order, rows with ascending `py`. Each pixel is two bytes, high byte first.
- **Rotation 90:**
  - Row 0 of the rectangle is `py = W-x-w`, which is landscape column `X = x+w-1`, the rightmost column. So rows are landscape columns right to left.
  - Within a row `px` ascends, so `Y` ascends top to bottom.
  - This equals `np.rot90(region, 1)` (CCW) converted to big-endian RGB565.
- **Rotation 270:**
  - Row 0 is `py = x`, the leftmost column. So rows are landscape columns left to right.
  - Within a row `px` ascends, which means `Y` descends, bottom to top.
  - This equals `np.rot90(region, 3)` (CW) converted to big-endian RGB565.
- The repo's own test says the same: `test/test_ui_engine.py:812` builds `np.rot90(..., 1 if rotation == 90 else 3)`.
- A full frame has `x=0, y=0, w=160, h=128`. That gives `_block(0, 0, 127, 159)` for both rotations, which matches `PANEL_BOX`.

**With and without the psychedelic offset**
- The 1 px offset is applied inside `_block` through `_X_START` and `_Y_START`. So `push()` should pass the same unshifted portrait rectangle in both cases. The physical rectangle then becomes `(x0+1, y0+1)` to `(x1+1, y1+1)` for free.
- Do not add the offset in the mapping: that would double it.
- The 129x161 driver size only matters for the bounds check in `image()`. `_block` never reads `width` or `height`.
- The new UI draws 160x128 landscape images, so with the offset the full frame is still `_block(0, 0, 127, 159)`, landing at physical `(1,1)-(128,160)`.
- Classic differs: it draws 161x129 landscape on a psychedelic panel and sends the whole image with `image()`.

**Cross-check against `image()` and show of working** (rotation 90, region `(x=84, y=0, w=76, h=66)`, the spin box)
- `x0 = 0`, `y0 = 160-84-76 = 0`, `x1 = 65`, `y1 = 159-84 = 75`. That is a 66-wide, 76-tall portrait rectangle at the top-left of the panel.
- Via `image()`: an image of landscape size 160x128, rotated 90 and expanded to 128x160, is sent at `(0, 0)` as `_block(0, 0, 127, 159)`. The spin box's landscape top-right corner `(159, 0)` goes to portrait `(0, 0)`, and its bottom-left `(84, 65)` goes to `(65, 75)`. That equals the rectangle above.
- **Not verified:** `image()` does not crop. It sends the whole rotated image, so a partial push has to call `_block` directly, which the brief intends.
- **Not verified:** the bounds check in `image()` uses `self.width` and `self.height` and would fail for a 161x129 landscape image on a 128x160 driver. That does not apply to the 129x161 driver.

## 4. `gpiozero.PWMLED` (docs at gpiozero.readthedocs.io, stable)

- **Constructor:** `PWMLED(pin, active_high=True, initial_value=0, frequency=100, pin_factory=None)`.
- **Value:** 0.0 is off and 1.0 is fully on. Values outside 0 to 1 raise `OutputDeviceBadValue("PWM value must be between 0 and 1")`.
- **`initial_value`:** `None` is not allowed (`initial_value must be between 0 and 1` is the check text in the upstream source), because PWM cannot leave the pin state alone. The default is 0, so the backlight starts off. The classic `LED` call uses `initial_value=True`.
- **Default frequency:** 100 Hz (docs and source). One search result, a third-party mirror of the 2.0.0 docs, said 1000. I treat the official 100 as correct.
- **Pin factories:**
  - Default order is lgpio, rpigpio, pigpio, native.
  - rpigpio does PWM in software.
  - pigpio does hardware PWM, but only through the `pigpiod` daemon.
  - native has no PWM: any class that needs PWM raises an exception.
  - Pi 5 works with lgpio only.
  - **Not verified:** the pin docs do not say whether lgpio supports PWM.
- **lgpio in the source (`gpiozero/pins/lgpio.py`):**
  - The pin calls `lgpio.tx_pwm(handle, pin, frequency, duty)`. Duty is stored as an integer percent, so you get at most 101 levels.
  - Setting `frequency` to `None` calls `tx_pwm(..., 0, 0)` and stops PWM.
  - I could not confirm whether `tx_pwm` uses the hardware PWM peripheral. My memory is that lgpio's `tx_pwm` is software timed, but I did not verify it (the lgpio docs fetch returned 404).
  - So "GPIO19 as hardware PWM" is not confirmed by anything I read. 12 steps at 100 Hz is fine either way, and GZ-D-016's claim of hardware PWM should be treated as unverified.
- **Raised when it cannot be made:**
  - `GPIOPinMissing` if `pin` is `None`.
  - A pin-in-use error (`GPIOPinInUse`) if another device already holds the pin. It is raised by `reserve_pins` in `GPIODevice.__init__` before the pin is created.
  - `BadPinFactory` if no factory loads.
  - `PinPWMUnsupported` when the factory cannot do PWM (the native factory).
  - `PWMOutputDevice.__init__` wraps the frequency and value setting in a bare `except:` that calls `self.close()` and re-raises.
  - A catch of plain `Exception` around the construction therefore covers all of these, as `pi_bench.py:142` does for `LED`.
- **Close:**
  - `PWMOutputDevice.close()` stops any blink thread, sets `pin.frequency = None` (stops PWM), then `GPIODevice.close()` releases the reservation and calls `pin.close()`.
  - For lgpio that makes the pin a floating input with no pull. The level the backlight settles at is therefore not driven. **Not verified on the box.**
  - Calling `close()` twice is harmless.
  - gpiozero's `atexit` hook closes live devices at normal exit. `os._exit` skips it.
- **LED and PWMLED on one pin in one process:** no. gpiozero reserves each pin per device, so a second device on GPIO19 raises the pin-in-use error while the first is open (I read `GPIODevice.__init__` calling `reserve_pins` before creating the pin). Closing the first releases it. This matches the brief's ruling that only one UI runs.
  - I did not read `reserve_pins` itself. The `Device._conflicts_with` docstring says that by default all devices conflict on shared pins.

## 5. `tools/pi_bench.py`

- **Flags** (`parse_args`, 46-54): `--screen`, `--flip` (rotation 270 instead of 90), and a mutually exclusive `--rgb` or `--bgr`. `main(argv, scene_seconds)` returns 0 and prints a "paste this back" block last.
- **Colour order** (`screen_wants_bgr`, 108-118): the flags win. Otherwise it reads `~/.screen_desc` through `expanduser` and treats a line starting with `bgr` and containing `true` as True. It catches only `OSError`, so a differing exception would propagate (the classic code swallows everything).
- **Opening the display** (`open_display`, 121-145): imports `board`, `digitalio` and `st7735` inside the function. It builds `ST7735R(board.SPI(), rotation=..., cs=None, dc=D24, rst=D25, baudrate=40000000, width=128, height=160, bgr=...)`. It passes no `x_offset`, `y_offset` or psychedelic handling at all, and the size is fixed at 128x160. On a psychedelic panel the picture would sit 1 px off. It then opens `LED(19, initial_value=True)` and prints a message on failure.
- **Pushing:**
  - The full-frame push is `disp._block(*PANEL_BOX, eng.viz.to_panel_bytes(scene, frame, rotation))` (156, 171). `PANEL_BOX` is the constant at line 30.
  - The stock-path timing is `disp.image(still)` (172, 181).
  - `to_panel_bytes` does the rotation and the dither.
  - It is timed at `direct` and `stock`, and per-scene fps goes into the paste-back lines.
- **Reuse:**
  - A shared function would replace `PANEL_BOX` and the `_block` calls with `display.push(bytes, 0, 0, 160, 128)`. The rotation and offset would then come from the display object.
  - `open_display` could become a `display.py` constructor taking `rotation`, `bgr` and a psychedelic flag, and the bench would still need to read the flag from `~/.screen_desc`.
  - The test at `test/test_ui_engine.py:1502-1567` exercises the bench on fakes: it patches `HOME`, builds `ST7735R` and checks `disp.rotation`, bgr and the pushed bytes against `viz.to_panel_bytes`. That test depends on the fake having `_block`. It looks up the fake class through `sys.modules["adafruit_rgb_display.st7735"].ST7735R` (line 1506).
  - Any change to what the bench pushes has to keep that test passing, or the test needs updating. `FakeST7735R` has no `_block`, so I do not know how that test currently passes on a `--screen` run. Check how the test replaces `_block`.

## Open questions and risks

- **Library not installed locally.** Item 3 rests on 3.12.3 upstream. The box runs whatever `requirements.lock.txt` pins, which is 3.12.3, but `setup.py` and `requirements.txt` do not pin it.
- **Hardware PWM on GPIO19 is unconfirmed.** gpiozero's lgpio pin calls `tx_pwm`, and I could not confirm what that uses. GZ-D-016 says "hardware PWM". The brief only needs `PWMLED` to work, but flicker or CPU load from software PWM at 100 Hz is untested.
- **PWM at low brightness.** Duty is quantised to whole percent in the lgpio pin, so `brightness=0.1` gives a duty of 10 and the 12 fade steps map to at most 12 distinct values. That is enough.
- **Backlight state at exit is undefined.** `LGPIOPin.close()` leaves the pin a floating input and `os._exit` skips `atexit`. If the screen stays lit or dark after the service stops depends on the board. Worth a line in the owner H1 check.
- **The backlight starts off with `PWMLED(initial_value=0)`, but the driver initialises the panel before.** The brief's "off until the first frame" needs the backlight created after the display and not turned on until `push` has run once. The classic code turns the LED on at construction (`initial_value=True`, line 811) and shows whatever is in the panel RAM (the driver does not clear it).
- **`psychedelic_row` and the 129x161 size.** The new UI's 160x128 image maps to the same `_block(0, 0, 127, 159)` either way, and the offset is added by the driver. A test with `x_offset=1` on a fake `_block` must check the unshifted rectangle is passed, not a shifted one.
- **`calibrate.py` rewrites `~/.screen_desc`** and drops `bgr`, so a box can lose its colour setting after calibration (`docs/Trixie Setup.md:80`). Not in scope, but the shared reader inherits the problem.
- **`test/conftest.py` fakes.** `FakeLED` has no PWM and `FakeST7735R` has no `_block`. The tests need a `PWMLED` fake in the `gpiozero` fake module and a recording `_block` (the brief says the fake display gains one). I did not read the `gpiozero` fake module's exports (`conftest.py:~100-125`), so check that `PWMLED` is added there too.
- **Two processes on one pin.** If `display.py` builds a `PWMLED` on GPIO19 while `controls.screen` holds the `LED`, the second raises. The brief rules this out: only one UI runs.
- **Item 2 gap.** I did not search the service files under `timemachine/bin/` for a backlight or pin setup, only the Python files and docs. Grep of `*.sh` and `*.service` for `GPIO19`, `pwm` and `dtoverlay` found only `dtoverlay=gpio-shutdown`.

Sources:
- https://raw.githubusercontent.com/adafruit/Adafruit_CircuitPython_RGB_Display/3.12.3/adafruit_rgb_display/rgb.py
- https://raw.githubusercontent.com/adafruit/Adafruit_CircuitPython_RGB_Display/3.12.3/adafruit_rgb_display/st7735.py
- https://gpiozero.readthedocs.io/en/stable/api_output.html
- https://gpiozero.readthedocs.io/en/stable/api_pins.html
- https://raw.githubusercontent.com/gpiozero/gpiozero/master/gpiozero/pins/lgpio.py
- https://raw.githubusercontent.com/gpiozero/gpiozero/master/gpiozero/output_devices.py
- https://raw.githubusercontent.com/gpiozero/gpiozero/master/gpiozero/devices.py

Repo files: `/Users/drayensor/dev/gizzstream/timemachine/controls.py` (778-911), `/Users/drayensor/dev/gizzstream/timemachine/config.py` (55), `/Users/drayensor/dev/gizzstream/tools/pi_bench.py`, `/Users/drayensor/dev/gizzstream/test/conftest.py` (23-58), `/Users/drayensor/dev/gizzstream/test/test_ui_engine.py` (806-812, 1502-1567), `/Users/drayensor/dev/gizzstream/requirements.lock.txt`.
