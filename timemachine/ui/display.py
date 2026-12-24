"""The panel and the backlight of the new UI.

Only the standard library loads on import: numpy, viz, board, digitalio, adafruit_rgb_display and
gpiozero load when a Display is made or used, so the classic screen, which imports screen_flags from
here, loads nothing new.

After the renderer has started, only one thread may call a Display: `ui-renderer`, or in the paper look
`ui-push` (`ui.push`). There is no lock here on purpose.
"""
import logging
import os
import time

logger = logging.getLogger(__name__)

WIDTH, HEIGHT = 160, 128  # the picture, landscape
LIGHT_PIN = 19  # config.screen_led_pin; ui modules import nothing from the rest of the package, a test keeps the two equal
FADE_STEPS = 12
MIN_BRIGHTNESS, MAX_BRIGHTNESS = 0.1, 1.0
BAUDRATE = 40000000


def screen_flags():
    """The quirks of the panel from ~/.screen_desc, read as the classic screen reads them.

    `psychedelic_row` is True when a line holds that word and `true` in any case; `bgr` when a line
    starts with `bgr` in any case and holds `true`. Anything else, an unreadable file included, is False.
    """
    flags = {"psychedelic_row": False, "bgr": False}
    try:
        path = os.path.join(os.getenv("HOME"), ".screen_desc")
        if os.path.exists(path):
            with open(path, "r") as f:
                lines = f.readlines()
            for line in lines:
                lowered = line.lower()
                if "psychedelic_row" in line and "true" in lowered:
                    flags["psychedelic_row"] = True
                if lowered.startswith("bgr") and "true" in lowered:
                    flags["bgr"] = True
    except Exception:
        return {"psychedelic_row": False, "bgr": False}
    return flags


def _turns(rotation):
    if rotation == 90:
        return 1
    if rotation == 270:
        return 3
    raise ValueError(f"rotation must be 90 or 270, not {rotation!r}")


def panel_rect(x, y, w, h, rotation):
    """A landscape box -> the inclusive (x0, y0, x1, y1) the driver's `_block` takes, in panel order.

    The psychedelic offset is not added: the driver adds it inside `_block`, so adding it here would shift twice.
    """
    turn = _turns(rotation)
    if w < 1 or h < 1 or x < 0 or y < 0 or x + w > WIDTH or y + h > HEIGHT:
        raise ValueError(f"region {(x, y, w, h)} is outside {WIDTH}x{HEIGHT}")
    if turn == 1:
        return (y, WIDTH - x - w, y + h - 1, WIDTH - 1 - x)
    return (HEIGHT - y - h, x, HEIGHT - 1 - y, x + w - 1)


def pack565(im):
    """A picture already converted to panel levels -> (h, w) array of big-endian RGB565.

    Shifting by 3, 2 and 3 recovers the exact levels that viz.to_panel and viz.to_rgb produce.
    """
    import numpy as np

    a = np.asarray(im)
    r = a[..., 0].astype(np.uint16) >> 3
    g = a[..., 1].astype(np.uint16) >> 2
    b = a[..., 2].astype(np.uint16) >> 3
    return ((r << 11) | (g << 5) | b).astype(">u2")


def pack_panel(image, rotation):
    """A whole-screen picture (top left at 0, 0) -> the bytes `Display.push_rotated(..., 0, 0, w, h)` takes.

    Dithered as `push_image` does, then turned to the panel's own order for `rotation`. It touches no
    state, so the pre-build thread may call it while the renderer draws.
    """
    import numpy as np

    from timemachine.ui import viz

    return np.rot90(pack565(viz.to_panel(image, 0, 0)), _turns(rotation)).tobytes()


def _unpack565(packed):
    """(h, w) RGB565 -> uint8 RGB with the levels of viz.lut888, which the driver truncates back exactly."""
    import numpy as np

    p = np.asarray(packed).astype(np.uint16)
    r = (p >> 11) & 31
    g = (p >> 5) & 63
    b = p & 31
    return np.dstack([r * 255 // 31, g * 255 // 63, b * 255 // 31]).astype(np.uint8)


def _pixels(data, w, h):
    """Bytes or an array of w*h RGB565 values -> (h, w) big-endian array. Raises ValueError on a wrong size."""
    import numpy as np

    if isinstance(data, (bytes, bytearray, memoryview)):
        if len(data) != 2 * w * h:
            raise ValueError(f"{len(data)} bytes for a {w}x{h} region, expected {2 * w * h}")
        return np.frombuffer(data, ">u2").reshape(h, w)
    a = np.asarray(data)
    if a.size != w * h or a.dtype.itemsize != 2 or a.dtype.kind != "u":
        raise ValueError(f"data of shape {a.shape} and type {a.dtype} for a {w}x{h} region")
    return a.reshape(h, w).astype(">u2", copy=False)


class Display:
    def __init__(self, upside_down=False, psychedelic_row=None, bgr=None, brightness=0.65,
                 stock=False, clock=time.monotonic, panel=None, light=None):
        import numpy as np

        flags = screen_flags() if psychedelic_row is None or bgr is None else {}
        self.psychedelic_row = flags["psychedelic_row"] if psychedelic_row is None else bool(psychedelic_row)
        self.bgr = flags["bgr"] if bgr is None else bool(bgr)
        self.rotation = 270 if upside_down else 90
        self.brightness = min(MAX_BRIGHTNESS, max(MIN_BRIGHTNESS, float(brightness)))
        self.stock = bool(stock)
        self._clock = clock
        self._turn = _turns(self.rotation)
        self.shown = np.zeros((HEIGHT, WIDTH), ">u2")
        self._has_picture = False  # becomes True with the first picture that reached the panel
        self._edge_cleared = False
        self._whole_pictures = self.stock  # True: only disp.image() is used
        self._image_failure_logged = False
        self._level = 0.0  # the light as a share of `brightness`
        self._written = 0  # the last value given to a PWM light, which starts at 0
        self._fade = None  # (start, from, to, seconds, last step applied)
        self._waiting = None  # (to, seconds): a fade up that waits for the first picture
        self._closed = False
        self.panel = panel if panel is not None else self._open_panel()
        if light is not None:
            self.light, self.light_kind = light, ("pwm" if hasattr(light, "value") else "on/off")
        else:
            self.light, self.light_kind = self._make_light()

    # ------------------------------------------------------------------ hardware

    def _open_panel(self):
        import adafruit_rgb_display.st7735 as st7735
        import board
        import digitalio

        offset = 1 if self.psychedelic_row else 0  # such panels have one more row and column in memory
        return st7735.ST7735R(
            board.SPI(),
            rotation=self.rotation,
            cs=None,  # the kernel owns CE0 on Trixie
            dc=digitalio.DigitalInOut(board.D24),
            rst=digitalio.DigitalInOut(board.D25),
            baudrate=BAUDRATE,
            width=128 + offset,
            height=160 + offset,
            x_offset=offset,
            y_offset=offset,
            bgr=self.bgr,
        )

    def _make_light(self):
        # Any error leads to the plain LED: the kind of error depends on the pin library. Only one device
        # is ever made on the pin: a PWMLED that failed has released it.
        try:
            from gpiozero import PWMLED

            return PWMLED(LIGHT_PIN, initial_value=0), "pwm"
        except Exception as error:
            logger.info("No PWM backlight (%s); using on/off", type(error).__name__)
        try:
            from gpiozero import LED

            return LED(LIGHT_PIN, initial_value=False), "on/off"
        except Exception as error:
            logger.warning("No backlight control (%s); drawing goes on without one", type(error).__name__)
        return None, "none"

    @property
    def path(self):
        """`block` when regions are sent with `_block`, `image` when only whole pictures are."""
        return "image" if self._whole_pictures else "block"

    # ------------------------------------------------------------------ pushing

    def push(self, data, x, y, w, h):
        """Send landscape rows of big-endian RGB565 for the box (x, y, w, h). True if it was sent."""
        pixels = _pixels(data, w, h)
        rect = panel_rect(x, y, w, h, self.rotation)  # checked before anything is sent
        return self._send(pixels, (x, y, w, h), rect, None)

    def push_rotated(self, data, x, y, w, h):
        """The same, with data that is already in panel order (w rows of h pixels)."""
        import numpy as np

        panel_order = _pixels(data, h, w)
        rect = panel_rect(x, y, w, h, self.rotation)
        landscape = np.rot90(panel_order, -self._turn)
        return self._send(landscape, (x, y, w, h), rect, panel_order.tobytes())

    def push_image(self, im, x=0, y=0):
        """An undithered picture whose top left is (x, y): dithered once here, then pushed."""
        from timemachine.ui import viz

        w, h = im.size
        return self.push(pack565(viz.to_panel(im, x, y)), x, y, w, h)

    def _send(self, pixels, box, rect, wire):
        import numpy as np

        x, y, w, h = box
        if not self._has_picture and (w, h) != (WIDTH, HEIGHT):
            # The first push covers the whole panel: what lies outside the region is black, not old memory.
            frame = np.zeros((HEIGHT, WIDTH), ">u2")
            frame[y:y + h, x:x + w] = pixels
            return self._send(frame, (0, 0, WIDTH, HEIGHT), panel_rect(0, 0, WIDTH, HEIGHT, self.rotation), None)
        if not self._has_picture and self.psychedelic_row and not self._whole_pictures and not self._edge_cleared:
            self._clear_edge()
        new = self.shown.copy()
        new[y:y + h, x:x + w] = pixels
        sent = False
        if not self._whole_pictures:
            sent = self._send_block(pixels, rect, wire)
        if not sent:
            sent = self._send_whole(new)
        if not sent:
            return False
        self.shown = new
        if not self._has_picture:
            self._has_picture = True
            self._start_waiting_fade()
        return True

    def _clear_edge(self):
        # The row and column outside the picture of a psychedelic panel would show old memory for ever.
        self._edge_cleared = True
        try:
            # Portrait columns -1..127 and rows -1..159: the driver adds its offset, so this is its whole memory.
            self.panel._block(-1, -1, HEIGHT - 1, WIDTH - 1, bytes(2 * (HEIGHT + 1) * (WIDTH + 1)))
        except Exception:
            pass  # the first picture goes the same way and chooses the fallback

    def _send_block(self, pixels, rect, wire):
        import numpy as np

        try:
            block = self.panel._block
        except AttributeError:
            logger.warning("The display has no _block; sending whole pictures with image()")
            self._whole_pictures = True
            return False
        if wire is None:
            wire = np.rot90(pixels, self._turn).tobytes()
        try:
            block(*rect, wire)
            return True
        except Exception as error:
            logger.warning("Sending a region failed (%s); sending whole pictures with image()", type(error).__name__)
            self._whole_pictures = True
            return False

    def _send_whole(self, picture):
        from PIL import Image

        try:
            self.panel.image(Image.fromarray(_unpack565(picture), "RGB"))
        except Exception as error:
            if not self._image_failure_logged:
                logger.error("Sending a picture to the display failed (%s)", type(error).__name__)
                self._image_failure_logged = True
            return False
        self._image_failure_logged = False
        return True

    # ------------------------------------------------------------------ backlight

    def fade(self, to, seconds):
        """Start a fade to `to` (0 to 1 of `brightness`) and return at once. A new fade starts from the present value."""
        if self._closed or self.light is None:
            return
        to = min(1.0, max(0.0, float(to)))
        if to > self._level and not self._has_picture:
            self._waiting = (to, seconds)  # a dark box is better than a light on old memory
            return
        self._waiting = None
        self._begin(to, seconds)

    def _start_waiting_fade(self):
        waiting, self._waiting = self._waiting, None
        if waiting is not None and not self._closed:
            self._begin(*waiting)

    def _begin(self, to, seconds):
        if self.light_kind == "on/off" and to > self._level:
            self._light_call("on")
        if seconds <= 0 or to == self._level:
            self._fade = None
            self._set_level(to, done=True)
            return
        self._fade = (self._clock(), self._level, to, float(seconds), 0)

    def tick(self):
        """Set the step that is due. Seconds until the next one, or None when no fade runs."""
        fade = self._fade
        if fade is None:
            return None
        start, a, b, seconds, applied = fade
        now = self._clock()
        step = FADE_STEPS if now - start >= seconds else int((now - start) * FADE_STEPS / seconds + 1e-9)
        if step > applied:
            if step >= FADE_STEPS:
                self._fade = None
                self._set_level(b, done=True)  # the last value is exact
                return None
            self._set_level(a + (b - a) * step / FADE_STEPS, done=False)
            self._fade = (start, a, b, seconds, step)
        return max(0.0, start + (step + 1) * seconds / FADE_STEPS - now)

    def _set_level(self, level, done):
        self._level = level
        if self.light_kind == "pwm":
            self._light_set(min(self.brightness, level * self.brightness))
        elif self.light_kind == "on/off" and done and level == 0:
            self._light_call("off")

    def _light_set(self, value):
        if value == self._written:
            return
        self._written = value
        try:
            self.light.value = value
        except Exception as error:
            logger.warning("Setting the backlight failed (%s)", type(error).__name__)

    def _light_call(self, name):
        try:
            getattr(self.light, name)()
        except Exception as error:
            logger.warning("Switching the backlight failed (%s)", type(error).__name__)

    def close(self):
        """Light off, pin released. Safe to call twice."""
        if self._closed:
            return
        self._closed = True
        self._fade = self._waiting = None
        if self.light is None:
            return
        if self.light_kind == "pwm":
            self._light_set(0)
        else:
            self._light_call("off")
        try:
            self.light.close()
        except Exception as error:
            logger.warning("Releasing the backlight failed (%s)", type(error).__name__)
