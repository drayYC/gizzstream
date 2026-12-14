---
brief: plans/ui-render/BRIEF.md
briefSha256: bbb669605fbfc4c2d2344c62c8bd2efb806d9f86e826e8121712e2057a3e9bf1
validationSha256: d0b68a6cc8666ac34f36752745a964761fd7caa41d0c8ee002a5eb6f9c23815b
---
# Spec: ui-render

size: standard
build-type: feature
release: timemachine/ui/display.py
release: timemachine/ui/render.py
release: timemachine/ui/anim.py
release: timemachine/ui/__init__.py
release: timemachine/controls.py
release: timemachine/updater.py
release: timemachine/bin/trixie/install_service.sh
release: tools/ui_demo.py
release: tools/pi_bench.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_ui_render.py

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

**TLDR**
- `display.py` owns the panel and the backlight of the new UI. `render.py` holds one `Renderer` thread, the only code that draws and pushes. `anim.py` holds every animation of design section 7. Nothing in the program uses them yet; the classic screen stays.
- Other threads call `post()`. It never waits for a frame, and the newest request wins. A drawing error is logged, the last good picture stays, and the thread lives on.
- 20 frames a second, 15 or 10 when the Pi is busy, and back up one step at a time after 5 s of keeping up (memo 2a).
- `tools/ui_demo.py` plays a tour on the real panel and prints a block to paste back.
- The installer adds a password-free `sudo` rule for **exactly five commands**: the update's three, power off and restart (memo 1a). The updater asks for the rule before it changes anything. **This is the sensitive part: sections 3.4 and 9.**
- Existing boxes need the installer run once more (H4). An update never touches `/etc`.
- For the approval card: B1 to B3 (section 6) and the risks (section 8).

"Ruling n" is the brief's, "memo n" the memo's, "A1" to "A17" the animations of `plans/ui-engine/design/SPEC.md` section 7 (there is no A7). Implementation decisions are in `AMENDMENTS.md`. `release: docs/` is the folder because a release path cannot hold a space: only the five files in S24 may change.

## 1. Delta

**Added**: `timemachine/ui/display.py` (2.1), `timemachine/ui/render.py` (2.2), `timemachine/ui/anim.py` (2.3: requests, their frames and caches), `tools/ui_demo.py` (the tour, S24), `test/test_ui_render.py` (4.1).

**Modified**

| Path | What |
| --- | --- |
| `timemachine/controls.py` | `__set_psychedelic_row` and `__set_bgr` take their value from `display.screen_flags`, plus one import. Nothing else |
| `tools/pi_bench.py` | Opens the panel and pushes through `display.py`; reads the colour order with `screen_flags` |
| `timemachine/updater.py` | `sudo -n` in all five calls; the early check; the reason in the log; `label()` |
| `timemachine/bin/trixie/install_service.sh` | Installs `/etc/sudoers.d/gizzstream`; header comment |
| `timemachine/ui/__init__.py` | Docstring only: three more module names |
| `test/conftest.py` | A `PWMLED` fake and a display fake with `_block`. `FakeST7735R` stays without one |
| `test/test_ui_engine.py` | Only the `pi_bench` tests, only where the bench's opening of the panel changes them. The pinned boxes, bytes, colour order and paste-back lines stay |
| `test/test_ui_screens.py` | The three gaps of ruling 8 |
| `test/test_updater.py` | The exact commands with `-n`, the installer fake, the new sudo tests |
| `docs/UI.md`, `docs/Trixie Setup.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/CONTEXT.md`, `agents/IMPLEMENTATION.md` | S24; in the last, the next planned build and one log entry |

**Removed**: the private `.screen_desc` parsers in `controls.py` and `pi_bench.py`. No file is deleted.

## 2. Contracts

### 2.1 `timemachine/ui/display.py`

```python
def screen_flags():                      # {"psychedelic_row": bool, "bgr": bool} from ~/.screen_desc
def panel_rect(x, y, w, h, rotation):    # landscape box -> inclusive (x0, y0, x1, y1) in panel order
def pack565(im):                         # panel-converted picture -> (h, w) array of big-endian RGB565

class Display:
    def __init__(self, upside_down=False, psychedelic_row=None, bgr=None, brightness=0.8,
                 stock=False, clock=time.monotonic, panel=None, light=None)
    shown                                # (128, 160) RGB565 array: what the panel holds now
    def push(self, data, x, y, w, h)     # landscape rows, big-endian RGB565 -> True if sent
    def push_rotated(self, data, x, y, w, h)  # the same, already in panel order
    def push_image(self, im, x=0, y=0)   # an undithered picture whose top left is (x, y): to_panel, then push
    def fade(self, to, seconds)          # starts a fade and returns at once; to 0..1 of `brightness`
    def tick(self)                       # sets the due step; seconds until the next one, or None
    def close(self)                      # light off, pin released
```

- `None` for `psychedelic_row` or `bgr` means "as `screen_flags()` says". `panel` and `light` stand in for the hardware (the demo without a panel, tests).
- Only the standard library loads on import. numpy, `viz`, `board`, `digitalio`, `adafruit_rgb_display` and `gpiozero` load on first use, so the classic start loads nothing new.
- After `Renderer.start()`, only the renderer thread may call a `Display`. It has no lock.

### 2.2 `timemachine/ui/render.py`

```python
class Renderer:
    def __init__(self, display, clock=time.monotonic, fps_cap=20, on_slow_scene=None, on_error=None)
    def start(self)                      # the daemon thread `ui-renderer`
    def stop(self, timeout=2.0)          # True when the thread has ended
    def post(self, request, knob=False)  # show this now; knob=True skips the crossfade (A11)
    def hold(self, text)                 # A16: a hold bar over whatever is shown, starting to fill now
    def release(self)                    # take the bar away
    def sleep(self)                      # fade out in 0.6 s, then draw nothing
    def wake(self, request=None)         # draw the newest request, then fade in over 0.3 s
    def stats(self)                      # {animation: frames, fps, average/worst draw and push ms, tier}
    def step(self)                       # one round; seconds until the next is due, or None
```

**Threading contract**
- `post`, `hold`, `release`, `sleep`, `wake` and `stats` may be called from any thread, the GPIO callback thread included. Each takes one short lock that guards only assignments, sets an event and returns. No drawing, pushing, logging or callback ever happens under that lock.
- There is one slot each for the picture, the hold bar and the light. The newest value replaces an unread one, so a burst of posts draws only the last, and a new picture can never lose a `sleep()` or a `wake()`.
- All drawing, pushing, fading, caches and scenes live on the renderer thread.
- `on_slow_scene(name, fps)` and `on_error(name, error)` run **on the renderer thread**. They must return quickly and may call `post`. An exception in one is logged and goes no further.
- The thread is only `while not stopping: wait(step())`. **Tests call `step()` themselves with a fake clock**; the display fake moves that clock on to act out a slow draw or push. No test needs a real sleep.

### 2.3 Requests: `timemachine/ui/anim.py`

Requests are frozen and cheap: any thread may build one, and nothing is drawn until the renderer takes it. Views, rows and unnamed arguments are those of `screens.py`.

| Request | Shows | Afterwards |
| --- | --- | --- |
| `Static(name, draw)` | `draw()` once: menus (A17), notices, info, confirm, tape list | Sleeps |
| `Boot(title, status, sub, collection=None)` | A4. With `collection`: the switching screen | Runs on |
| `ShutDown()` | A9, then the light fades out in 0.6 s | Dark |
| `Collecting(collections, done, count)` | A5 | Runs on; sleeps with no bands |
| `ListMenu(title, rows, sel, acc, current=None)` | A17; A6 while a row is `searching` | Sleeps, or runs on |
| `Dial(show, show_days, year_counts, hot=None, direction=1, **dial_options)` | A12 when the hot part changed | Sleeps |
| `Travel(show, from_year)` | A2 | Runs on |
| `RandomTrip(show, years)` | A8: the 20 `years` given, 12 eased, then A2 (S20) | Runs on |
| `Landing(show)` | A3 | `Spin(show)` |
| `Spin(show, state="play", seek=None)` | A1; a still picture unless `state` is `play` | Runs on, or sleeps |
| `Opening(show)` | A13 | `Ambient(show)` |
| `Ambient(show, step=0, caption=False)` | The live scene; a new `step` melts into it (A15) | Runs on |
| `Closing(show)` | A14 | `Spin(show)` |

## 3. Requirements

Each key is a test named `test_<key>` or `test_<key>__<detail>` in `test/test_ui_render.py`, unless it says otherwise.

### 3.1 Display

**S1. The same panel as the classic screen.** The driver gets the classic arguments: rotation 90, or 270 when `upside_down`; `cs=None`; D24; D25; 40 MHz; size 128x160, or 129x161 with offsets of 1 when `psychedelic_row`; `bgr`. `screen_flags` reads `~/.screen_desc` as today: `psychedelic_row` when a line holds that word and `true` in any case; `bgr` when a line starts with `bgr` in any case and holds `true`; False for anything else, any error included. In `controls.py` the early return for a key already set, the two log lines and the results stay exactly as they are.
Keys: `panel_arguments`, `screen_flags`, `classic_screen_unchanged`, `display_imports_light`

**S2. Where a region lands.** One `_block` call per region, with the rows turned by `np.rot90`:

| Rotation | x0, y0, x1, y1 | Turn | Full frame | Spin box (84,0,76,66) |
| --- | --- | --- | --- | --- |
| 90 | `y, 160-x-w, y+h-1, 159-x` | 1 | 0,0,127,159 | 0,0,65,75 |
| 270 | `128-y-h, x, 127-y, x+w-1` | 3 | 0,0,127,159 | 62,84,127,159 |

With the psychedelic offset the **same** rectangle is passed: the driver adds the offset inside `_block`, so adding it here would shift twice. A region outside 160x128 or data of the wrong length raises `ValueError` before anything is sent.
Keys: `panel_rect`, `partial_push_bytes`, `full_push_bytes`

**S3. One dither.** Every pushed pixel is dithered once, anchored to the screen. `push_image` takes an undithered picture; `pack565` takes a converted one. A full scene frame (`viz.to_rgb`, packed) sends the bytes of `viz.to_panel_bytes`, and a part sends exactly those bytes for its pixels.
Keys: `full_push_bytes`, `partial_push_bytes`, `panel_matches`

**S4. No garbage at the start.** The first push always covers the whole 160x128: a smaller first region goes out inside a black frame. On a psychedelic panel, one black `_block(-1, -1, 127, 159)` goes before it, because the row and column outside the picture would otherwise show old memory for ever. On other panels nothing extra is sent.
Keys: `first_push_is_whole`, `psychedelic_edge_is_black`

**S5. Fallback.** `shown` always holds the whole picture. If `_block` is missing or raises, the display logs once and sends the whole picture with `disp.image()`, then keeps to that path. `stock=True` starts there. If `image()` fails too, `push` returns False, one line is logged, and the renderer sends a whole frame again at most once a second until one works.
Keys: `fallback` (missing, raising, stock), `fallback_fails_too`

**S6. Backlight.** `PWMLED` on `config.screen_led_pin`'s number (19), created at 0, so the light is off until a picture is there.
- A fade has 12 equal steps; the step comes from elapsed time, so late steps are skipped and the last value is exact. Nothing blocks. A new fade starts from the present value.
- A fade up asked for before the first push waits for it.
- Full light is `brightness`, limited to 0.1 to 1.0. No fade goes above it.
- If `PWMLED` cannot be made for any reason, a plain `LED` (off at first) is used: on when a fade in starts, off when a fade out ends. If that fails too, one line is logged and drawing goes on without a light. Never two devices on the pin.
- The renderer fades in over 0.4 s after its first frame, 0.3 s after `wake()` (the picture is drawn first), and out over 0.6 s for `sleep()` and after `ShutDown`.

Keys: `light_waits_for_picture`, `fade_steps`, `light_without_pwm`, `brightness_limits`, `sleep_and_wake`

### 3.2 Renderer

**S7. Idle.** A still picture is pushed once. After that `step()` returns `None` and nothing is drawn or pushed until something is posted. Posting a picture that looks the same pushes nothing.
Keys: `idle`

**S8. Posting.** `post` returns while a frame is being drawn or pushed (tested with the real thread and a push held by an event). Of several posts before the next round, only the last is drawn.
Keys: `post_never_blocks`, `newest_wins`

**S9. Retarget.** The next round after a post draws the new request; it does not wait for the old one's frame time. Two exceptions, so that ordinary data updates do not cut a transition short:
- `Spin` in state `play` without `seek`, posted for the same show (collection and date) during `Landing` or `Closing`, replaces what follows it. The same for `Ambient` during `Opening`, and `Travel` during `RandomTrip`.
- `Landing` posted before `Travel` has run 24 frames (1.2 s) waits for them (A2).

Any other request, a paused `Spin` included, takes over at once, in the middle of any animation.
Keys: `retarget`, `updates_do_not_cut`, `travel_runs_24_frames`

**S10. Time.** A frame number is `floor(elapsed x 20)` at every tier (A6: `x 2.5`). A late frame is skipped, never queued, and the next one is due on the next grid point. A finished transition hands over at its planned end, so lateness does not add up.
Keys: `late_frames_are_skipped`

**S11. Tiers, down and up (ruling 2, memo 2a).** The cost of a frame is its draw plus push time, averaged over a full 2 s window.
- Down to 15 above 35 ms. Down to 10 above 55 ms, also straight from 20.
- Up one tier after 5 s at or below 30 ms (15 to 20) or 50 ms (10 to 15).
- Only frames of running animations count. The window starts again after a change, a pause of over 0.5 s, sleep or a still picture, so one slow frame or one short transition changes nothing.
- The gap between the limits stops switching back and forth. `fps_cap` (1 to 20) caps every tier. Each change logs one `INFO` line with the tier and the average.

Keys: `tiers_down`, `tiers_up`, `tiers_ignore_short_bursts`, `fps_cap`

**S12. Ambient guard.** When `Ambient` or `Travel` averages under 12 pushed frames a second over 5 s, `on_slow_scene` is called, once for each scene shown. With `fps_cap` under 12 the guard is off: that rate was asked for.
Keys: `ambient_guard`

**S13. A drawing error never kills the screen.** If drawing raises:
1. The traceback is logged once for that request, and `on_error` is called.
2. The request is dropped: no retry, no busy loop. If something follows it (2.3), that is shown next. `ShutDown` still fades out.
3. The last good picture stays, and the light with it. The next post is drawn as usual.
4. If nothing was ever drawn, a notice is pushed (B1) and the light comes on. If the notice fails too, a plain dark grey frame is pushed.
5. An error anywhere else in a round is logged, and the thread goes on after 1 s.

Keys: `draw_error_keeps_picture`, `draw_error_first`, `draw_error_moves_on`, `callback_error`, `thread_survives`

**S14. Start and stop.** `post` before `start` is kept. A second `start` does nothing. `stop` ends the thread after the frame in hand, leaves picture and light as they are, and is safe to call twice or from a callback (where it does not wait). Later posts are ignored.
Keys: `start_and_stop`

**S15. Numbers.** `stats()` gives each animation's frames, fps, average and worst draw and push ms, and tier. When an animation ends, the same values are logged at `DEBUG`.
Keys: `stats`

### 3.3 Animations and what each pushes

**S16. Rectangles.** "Changed rows" means: compare the new frame with `shown`; join changed rows less than 4 rows apart into one run; narrow each run to its changed columns; push the runs from top to bottom. The first frame of every request is pushed this way. After it:

| Animation | Each later frame pushes |
| --- | --- |
| A1, A4, A9 | The spin box (84,0,76,66) only |
| A2, A3, A8, A11, A13, A14, A15, live scenes | The whole screen |
| A5 | 22x22 at `(3 + done * min(19, 150 // n), 103)`, with `done` limited to 0..n-1 as `screens.collecting` does. With no bands (n = 0) there is no box and nothing moves: the picture is pushed once |
| A6 | Changed rows, all inside the searching row |
| A12 | First frame (the detent): everything that changed, once. The other two: the hot reel's box only: (3,17,52,36), (60,17,31,36) or (96,17,61,36) |
| A16 | The bar (0,0,160,17). **Over a spinning record** the spin box goes out too, with the bar laid over its rows 0 to 16 |
| A16 ends | (0,0,160,17) of the picture underneath |
| A17 | One push round of changed rows: the rows, the scrollbar, the counter |

After every push in every test, the panel's content equals `viz.to_panel` of the frame that was meant, for all 20480 pixels. This is what catches a rectangle that is too small. `collecting_box` also covers `done` below 0, `done` = n, and no bands.
Keys: `changed_rows`, `spin_box_only`, `reel_box_only`, `collecting_box`, `search_dots`, `hold_bar`, `menu_scroll`, `panel_matches`

**S17. Frames match the references.** A1, A2, A3, A12, A13 and A14 show, frame by frame, the pictures of `ui_samples.strip_frames`, exactly. One STEP is 2&pi;/36. The record's angle runs on through hand-overs: `Landing` and `Closing` end on whole steps, `Opening` begins at the spin's angle and coasts by `STEP * max(0, 1 - i/14)`, and its scene stands at t=0 until `Ambient` runs it on.
Keys: `strips` (six cases), `angle_runs_on`

**S18. Spin cache (ruling 4).** 36 frames of the spin box, ready to push, each made when first needed, so the cache fills in the first turn. The text over the record is drawn once, not per frame; the picture is identical.
- Kept through progress, track change, seek, pause and resume. Built again when the show (collection, date) changes, or when the text over the spin box does. Only one show is kept. A pause holds the angle.
- `Boot` has one such cache, for the last record it showed; new status text keeps it.

Keys: `spin_cache`, `pause_holds_angle`, `boot_cache`

**S19. Scenes.** The renderer makes each scene once and keeps it while it is shown: the home scene from `Opening` into `Ambient`, the tunnel from `RandomTrip` into `Travel`; during a melt, two. They are dropped with the screen. Time never runs backwards in a scene, nor jumps on by over 1 s (after a stall the scene goes on from where it was), so `trails` never builds its history again in view.
- A scene's first `frame()` call (106 ms for `trails` on the Pi) is made before any frame of it is due: for `Opening` in the round that takes the request, for a melt while the old scene still runs. No animation frame's draw time includes it.
- A melt blends both live scenes by `(i+1)/20`; the new one starts at t=0. `caption=True` fades the caption in over 6 frames, holds it 6 s, and fades it out over 6. Without it there is none.

Keys: `scene_made_once`, `scene_warmed_first`, `melt_and_caption`

**S20. The rest.**
- **A8** shows the 20 given `years`, one per frame; then the 12 of `travel_years(years[-1], show's year, 12)`; then `Travel` holds the show's year and does not count again, whatever the `from_year` of a `Travel` posted meanwhile (S9). The chip says `RANDOM SHOW` for these 32 frames, then the date. The design says "eases to the chosen year" and names no start; its sample (`render_all.py`) eases from a fixed 2012 after a last random year of 2016, a jump that is not copied. `ui_samples.py` has no A8.
- **A9**: 40 frames of `boot(title=("SEE YOU", "SOON"), status="Shutting down", sub="Unplug when it goes dark")`, as in the design and `ui_samples.py` (S13c). The angle of frame i is STEP times the closed-form sum of 0.92^0 to 0.92^i, so skipped frames do not change where it stops. The text and everything else that stands still are composed once, as for the spin; the picture is identical to `boot`'s. The angles are not whole steps, so the 36 cached frames do not serve: a frame costs about what a spin frame costs in the record's first turn.
- **A11**: three blends of the last picture and the new request's first frame (1/4, 2/4, 3/4), then the request starts. It runs when the kind of request changes and `knob` is False. Not for `Landing`, `Opening`, `Closing` and `ShutDown`, not after `wake()`, and not when there is no earlier picture.
- **A12**: 3 frames at 1/3, 2/3, 1. A new detent snaps the old roll to its end and starts its own. Detents under 100 ms apart, by the time of `post`, draw the end at once. A part shown as one line of text (a year range) does not roll.
- **A16**: the fill runs from `hold()` for 0.45 s and stays full until `release()` or a new post.

Keys: `random_trip`, `shutdown_slows`, `crossfade`, `crossfade_skipped`, `fast_detents`, `hold_bar`

### 3.4 Updater and installer (ruling 10, memo 1a)

**S21. The rule.** `/etc/sudoers.d/gizzstream`, `root:root`, mode 0440. One comment line, then exactly these five, with the user's name for `USER`:

```
USER ALL=(root) NOPASSWD: /usr/bin/systemctl start --no-block gizzstream-update
USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart timemachine.service
USER ALL=(root) NOPASSWD: /usr/bin/systemctl restart --no-block timemachine.service
USER ALL=(root) NOPASSWD: /usr/sbin/poweroff ""
USER ALL=(root) NOPASSWD: /usr/sbin/reboot ""
```

`""` allows no argument at all. There is no wildcard, alias, `Defaults` line or bare `systemctl`. The program's own calls match these lines letter for letter; a test takes them from the source of `updater.py` and `livemusic.py`, so neither side can change alone.

- **Confirmed in Trixie's own documents:** `/usr/sbin/poweroff` and `/usr/sbin/reboot` (file list of `systemd-sysv`); exact arguments, `""`, names with a dot skipped, last match wins (`sudoers(5)`).
- **Only the box can confirm:** `/usr/bin/systemctl`, and that `sudo` looks commands up in `/usr/sbin` and `/usr/bin` (`secure_path`, Debian's default).

A safe check for the owner, which changes nothing: `command -v systemctl; ls -l /usr/sbin/poweroff /usr/sbin/reboot; sudo --version | head -1; sudo visudo -c`. After the installer has run: `sudo -k; sudo -n -l` must list the five lines without asking for a password.
Keys in `test/test_updater.py`: `sudo_rule_text`, `sudo_rule_matches_the_code`

**S22. The installer.** Order:
1. Today's refusals (venv, `timemachine`, `gizzstream-update`), then a new one: `$USER` must match `^[a-z_][a-z0-9_-]*$` in the C locale and not be `root`. Nothing has run with `sudo` yet.
2. `sudo tee /etc/sudoers.d/gizzstream.new`. `sudo` ignores names with a dot, so a half-written file is never read.
3. `sudo chmod 0440` on it, then `sudo visudo -cf` on it.
4. `sudo mv -f` to `/etc/sudoers.d/gizzstream`: a rename in one folder, so the old rule or the new one is there, never half of one.
5. The two units, `daemon-reload` and `enable`, as today.

If step 2, 3 or 4 fails, the script removes `gizzstream.new`, says in one line that the rule was not installed and nothing else was changed, and exits non-zero. An earlier `/etc/sudoers.d/gizzstream` stays as it was. A second run gives the same result. No new command is needed on the PATH beyond those `sudo` runs.
Keys in `test/test_updater.py`: `sudo_rule_install_order`, `sudo_rule_refused`, `sudo_rule_user_names`

**S23. The updater.**
- `-n` follows `sudo` in all five calls, so a missing rule fails at once instead of waiting for a password.
- **Early check.** In `_apply`, after the state `available` and before any other step: `sudo -n -l systemctl restart timemachine.service` (limit `START_LIMIT`). On failure the update ends as `failed`, exit code 1, with `This box may not restart itself without a password. Run timemachine/bin/trixie/install_service.sh once.` No fetch, journal, checkout or install has happened. It does not run when the box is up to date, nor when an earlier update is being undone: that must always go on.
- **Its limit.** A pass does **not** prove that the rule of S21 is there: `sudo -l` can also succeed after a recent password, or when the user has any other password-free entry. The check catches the common case, a box with no password-free entry at all. H4 proves the rule. A restart that fails later is still handled as today.
- `follow_update` catches the error text of the start command. If it fails, it logs `Could not start the update:` and the last line of that text, at most 200 characters, or `timed out` or `could not be run`. The screen shows `Update failed` as today.
- `label()` leaves out `-n`, so the log still says `systemctl restart`; the early check is `-l systemctl`.

Keys in `test/test_updater.py`: `sudo_never_asks`, `missing_rule_stops_early`, `early_check_only_when_needed`, `start_failure_is_logged`

### 3.5 Tools, carried-over tests, docs

**S24. Tools and docs.**
- `tools/ui_demo.py [--flip] [--rgb | --bgr] [--stock] [--brightness B] [--no-panel]` plays ruling 6's tour in its order, with `test/ui_samples.py`, through a real `Renderer`. It imports nothing from `timemachine` or `test` on load. `--no-panel` runs it without hardware (the Mac timings). If the panel cannot be opened, it says so, names `sudo systemctl stop timemachine`, and exits 1. Ctrl-C and the end both stop the thread, fade out and release the pins.
- It prints, per animation, fps, average and worst draw and push ms, and tier. Last comes `--- paste this back ---` with the same lines, headed by rotation, offset, colour order, push path, brightness and the kind of light (`pwm`, `on/off` or `none`).
- `pi_bench.py` keeps its flags, its full light and its output. New: it honours the psychedelic offset.
- Docs, in plain words, with no plan numbers:
  - `docs/UI.md`: a new "Rendering" section (API, threads, requests, rectangles, tiers, caches, light, errors, the demo and its flags) and the module rows. **Still exactly one** python block.
  - `docs/Trixie Setup.md`, "Updates": what the rule allows; existing boxes run the installer once; the owner's check of S21; the new refusal; what the log says. **The first update to this version** is still done by the old updater, so start it over SSH with `sudo systemctl start gizzstream-update`, then run the installer.
  - `docs/ARCHITECTURE.md`: "Updates", "Screen", "New UI engine", "Threads and locks", "Testing". `docs/CODEMAP.md`: new files and counts. `docs/CONTEXT.md`: the "Not live" line (the renderer exists; `ui-app` and `ui-menus` are next).

Keys: `demo_tour`, `demo_flags`, `demo_without_panel`, `bench_uses_display`. Docs: code review, and the existing tests that read them.

**S25. Ruling 8, in `test/test_ui_screens.py`.** Expected values are written out, never read from the code. Today's code should pass all three; if it does not, stop and report.
- A title of 200 characters, as words and as one word, on the ambient caption and on the Dial's now-playing line: cut with `…`, ending by x 155, nothing outside 160x128. Caption lines start at x 5, size 14, at y `top + 1 + 15i` with `top = 108 - 15 * lines`.
- Empty year bars: rows 123 and 124 in `OFF`, the dialled year in `AMBER`. Empty seek bar: rows 123 to 127, x 0 to 159, all `OFF`, no accent.
- The import test resolves `from timemachine.ui import input` to `timemachine.ui.input` and finds such an import planted in a copy under `tmp_path`.

Keys in `test/test_ui_screens.py`: `long_title_ambient`, `long_title_now_playing`, `empty_year_bars`, `empty_seek_bar`, `imports_from_package_are_seen`

## 4. Required tests for the validation plan

The plan requires each key by file and name, at least this many passing tests for each, and no failure or skip in the whole suite. It goes by names, so `test_ui_screens.py` and `test_updater.py` need entries of their own.

### 4.1 `test/test_ui_render.py`: 60 keys, at least 92 tests

The keys are the 60 names on the `Keys:` lines of S1 to S20 and S24. One test each, except:

- `panel_arguments` (4), `partial_push_bytes` (4), `full_push_bytes` (4): rotation 90 and 270, each with and without the offset. `panel_rect` (6): three boxes, both rotations.
- `screen_flags` (8): no file; no `HOME`; each key true; each key false; capitals; another word before `psychedelic_row`.
- `fallback` (3): missing, raising, stock. `tiers_down` (2): 40 ms to 15, 60 ms to 10. `reel_box_only` (3): month, day, year.
- `strips` (6): A1, A2, A3, A12, A13, A14. `hold_bar` (2): over a still picture; over a spinning record, then released.

### 4.2 Other files

The number after a key is its least count where that is over 1.
- `test/test_ui_screens.py` (5 keys, at least 7 tests): `long_title_ambient` (2), `long_title_now_playing` (2), `empty_year_bars`, `empty_seek_bar`, `imports_from_package_are_seen`.
- `test/test_updater.py` (9 keys, at least 18 tests): `sudo_rule_text`, `sudo_rule_matches_the_code`, `sudo_rule_install_order`, `sudo_rule_refused` (3: `tee`, `visudo` and `mv` fail), `sudo_rule_user_names` (5: `tester` and `pi_2-x` pass; empty, `root` and `a ALL=(ALL) NOPASSWD: ALL` are refused), `sudo_never_asks`, `missing_rule_stops_early`, `early_check_only_when_needed` (2), `start_failure_is_logged` (3).

The deliberate break for each key is in `PLAN.md`. `test_ui_render.py` alone takes at most 15 s. No test sleeps for more than a few ms.

## 5. Human checks (owner, on the box)

H1 to H4 are the brief's, with its commands. H1 and H2 run on the build branch, H3 after going back, H4 and H5 after the release.

- **H1.** The demo tour: colours, smooth motion, text spacing, no garbage at the start, the fades; `--brightness 0.6` against `0.8`; paste the block back.
- **H2.** No visible tearing in the record spin and the ambient scenes.
- **H3.** Back on `origin/stable`: the classic screen starts, plays a show and works as before. Within 10 minutes of that `sudo` command, Menu > Update code says `Up to date` (`stable` has no rule yet and relies on the recent password).
- **H4.** Over SSH, first start the update with `sudo systemctl start gizzstream-update`, until `gizzstream-update --check` says `Up to date`. Then run the installer once, then both checks of S21: the five lines are listed, with no password asked. Reboot; from here no SSH and no `sudo`. Menu > Update code says `Up to date`, or updates and restarts; never `Update failed`.
- **H5 (memo 1a).** After H4: `sudo poweroff` over SSH, wait 30 s, unplug and plug in; from here no SSH. Menu > Restart: it restarts by itself. Once it is back, still no SSH: Menu > Shutdown: it turns off, stays off, and after a minute does not answer `ping`.

## 6. Decisions beyond the brief

Each has a default that applies if the owner says nothing.

- **B1. What shows when the very first picture cannot be drawn.** Gap: the brief does not say. Recommendation and default: the notice `Screen trouble` / `Could not draw this screen` / `Turn the box off and on.`, with the light on, so that a dark box never hides a fault. After any good picture, that picture stays instead. Nobody sees this before build 5.
- **B2. Unusual user names are refused.** Gap: the rule carries the user's name. Recommendation and default: the installer stops, changing nothing, unless the name is lower-case letters, digits, `_` and `-`, and not `root`. Raspberry Pi OS allows only such names, and anything else could change what the rule means.
- **B3. One more docs file.** Gap: the brief's path list lacks `docs/CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `agents/IMPLEMENTATION.md` and `timemachine/ui/__init__.py`. The memo named all but the first. Recommendation and default: change them, since each would otherwise be wrong after this build.

## 7. Out of scope (each absent from the diff)

- `timemachine/livemusic.py`, `m78rpm.py`, `config.py`, the option `UI`, `ui.json`. No module outside `timemachine/ui/` imports `render` or `anim`; `controls.py` imports only `screen_flags`.
- Which screen to show and when: the 45 s before ambient, the 3 minutes before a melt, what a slow scene leads to. Builds 5 and 6.
- Any change to `screens.py`, `scenes.py`, `viz.py`, `records.py`, `text.py`, `theme.py`, `input.py`, the references or the golden fixture. No scene leaves a band list (ruling 5).
- Other `sudo` uses (LED triggers in `config.py`, pulseaudio, the Wi-Fi and options services, the 78 rpm hold that no button reaches), the unit files, `setup.py`, `requirements*.txt`.

## 8. Risks

| Risk | Answer |
| --- | --- |
| Landing, opening and closing are estimated at 28 to 47 ms a frame on the Pi, close to the 50 ms budget | Late frames are skipped, so the length stays right. Their text is drawn once. H1 shows the real numbers |
| The panel mapping was read from the driver's source (3.12.3), not run | Byte tests in both rotations, and H1. The psychedelic offset has no panel to try it on |
| Not confirmed: that GPIO19 uses hardware PWM with `gpiozero`, and what the light does once the program has ended and the pin floats | A fade needs 12 values only, and `close()` turns the light off first. H1 looks for flicker at a steady 0.8 |
| The first update to this version runs on the old updater, without the rule | `docs/Trixie Setup.md` gives the order (S24) |

## 9. Security: the password-free rule

**What changes.** Any program running as the box's user can, without a password, start the update, restart the program, turn the box off or restart it. It gets nothing else. The user could already do all of this, and more, with the password.

**Threats (STRIDE)**

| Kind | Threat | Answer |
| --- | --- | --- |
| Spoofing | The rule names another user, or one chosen by an attacker | The name check of S22. The installer runs by hand, as the user it names |
| Tampering | A changed rule gives more power; a half-written one is read | Root owns the folder. Temporary name with a dot, `visudo -cf`, then a rename |
| Repudiation | Who restarted or updated the box | `sudo` logs every use to the journal; the updater logs its steps |
| Information disclosure | Error text in the log | Only `sudo`'s last line, cut at 200 characters. The rule holds no secret |
| Denial of service | (1) Any program of the user turns the box off again and again. (2) A broken file in `sudoers.d` disables `sudo` | (1) Accepted with memo 1a: whoever runs code as the user can already stop the music. (2) `visudo -cf` before the move; on failure nothing is installed |
| Elevation of privilege | The rule is stretched to run something as root | Full paths, exact arguments, no wildcard, `""` for no arguments. See the list below |

**Attack paths and answers**
- `systemctl` with other words (`edit`, `link`, `--root`, another unit, a pager that opens a shell): no line matches, and `start` and `restart` open no pager. `poweroff` or `reboot` with options: `""` refuses every argument.
- A fake `systemctl` earlier on the PATH: the rule holds full paths, and `sudo` uses its own `secure_path`.
- The user changes the code the update runs: the units run as the user, so root runs no file that the user can write. The unit files belong to root.
- A name such as `a ALL=(ALL) NOPASSWD: ALL`, or with `%`, `#`, a comma or a line break: refused before any `sudo`.
- A left-over `gizzstream.new`: `sudo` ignores it, the next run writes over it, the failure path removes it.
- A rule that no longer fits newer code: the early check may miss it (S23); the restart then fails at once (`-n`) and today's way back follows. A release that changes these commands must say so in `docs/Trixie Setup.md`.

**Compliance.** No personal, payment or health data is involved, and none is added. Least privilege is the standard applied: five literal commands.

**Security tests.** `sudo_rule_text` (the exact file; a sixth line, a `*` or a missing `""` fails it), `sudo_rule_matches_the_code`, `sudo_rule_install_order`, `sudo_rule_refused` (nothing after the failed step, no temporary file left), `sudo_rule_user_names`, `sudo_never_asks`, `missing_rule_stops_early`. Tests use a fake `sudo`: they prove the order and the text, not that Debian's `sudo` accepts them. H4, H5 and the check in S21 prove that.

## 10. Dependencies, assumptions, validation

- **No new package.** Uses what `requirements.lock.txt` holds: `gpiozero` 2.0, `adafruit-circuitpython-rgb-display` 3.12.3, numpy, Pillow.
- **Assumed:** one UI per process, so nothing else holds GPIO19; the installer runs on Trixie with `sudo` 1.9; `~/gizzstream` is the checkout, as in `docs/Trixie Setup.md`.
- **Validation.** `validation/` holds `plan.json`, `v1-ui-render-tests-pass.py`, `no_network.py` and `v1-planted-pass.xml`. V1 is agent-run: the whole suite, read from JUnit XML, against the keys and counts of section 4. Before the build it fails with `V1: no test from test/test_ui_render.py passed`. Its planted pass is `synthetic`, because the test file does not exist at the base. H1 to H5 of section 5 are human checks. No check is owner-run.

Close limit: expected to exceed; Close cites the validator's run (R5).

</CRITICAL>
