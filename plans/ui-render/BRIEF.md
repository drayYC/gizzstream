# Brief: ui-render

size: standard
build-type: feature
prompt-token-budget: 60M

## Why

Fourth of six builds for the UI redesign (GZ-D-021). Builds 1 to 3 added the art engine,
the input model and every screen as pure drawing functions. This build adds the part that
puts pictures on the panel: one renderer that owns the screen, pushes only what changed,
runs every animation in SPEC section 7 against a clock, and fades the backlight (SPEC
section 8, GZ-D-013, GZ-D-016). A demo tool plays the animations on the real panel. The
program itself still uses the classic screen until build 5 wires the new UI in.

## Facts about the repo (checked 2026-12-14 at `build/ui-screens` 72a0475 = PR 6, before its merge)

- `timemachine/ui/` holds `theme.py`, `viz.py`, `scenes.py`, `records.py` (with
  `zoomed_record`), `input.py`, `text.py` and `screens.py` (every screen function,
  `ShowView`/`RowView`). `tools/pi_bench.py` and `tools/render_screens.py` exist.
- `screens.py` public functions: `playing`, `playing_ui`, `ambient`, `scene_for`,
  `scene_frame`, `dial`, `travel` (takes `sc=`), `travel_years` (returns the 20 eased values;
  the caller holds the last), `landing`, `opening` (takes `sc=`), `closing`, `boot`,
  `switching`, `collecting`, `main_menu`, `list_menu`, `confirm`, `info(pairs)`, `notice`,
  `tape_list`, `hold_bar` (draws on a copy). Text helpers in `text.py`.
- `controls.screen.__init__` (`controls.py:778-850` at 72a0475) builds the display:
  `st7735.ST7735R(board.SPI(), rotation=90 or 270 (upside_down), cs=..., dc=D24,
  rst=D25, baudrate=40000000, width=128, height=160, bgr=...)`, with a 1 px offset and a
  129x161 driver size for `psychedelic_row` panels. `psychedelic_row` and `bgr` are read from
  `~/.screen_desc` by the private methods `__set_psychedelic_row` and `__set_bgr`
  (`controls.py:851-880`). It also creates `LED(config.screen_led_pin, initial_value=True)`
  for the backlight (`config.py:55`, GPIO19), switched by `sleep`/`wake` (`:900`, `:909`).
- `_getfontsize` (`controls.py:563`) now retries a failed `getbbox` as one line (ui-screens).
- `tools/pi_bench.py:30` `PANEL_BOX = (0, 0, 127, 159)`: it pushes the whole panel and does not
  handle the psychedelic offset.
- Boxes follow `stable` through the updater and check it out detached (`docs/Trixie Setup.md`
  "Updates"). A box left on another commit gets `Update failed` until it is back on `stable`.
- `tools/pi_bench.py` pushes with `disp._block(0, 0, 127, 159, data)` where `data` is
  `viz.to_panel_bytes(...)` (big-endian RGB565 in the panel's portrait order).
- **Measured on unit 1 (Pi 4 2 GB, 2026-12-13, `pi_bench --screen`):** scene draw +
  convert 0.8 to 2.3 ms per frame (trails 2.3, nonagon 2.2, kaleido 2.1, others about 1);
  one record spin frame (rotate, light, dither) 19.1 ms; new-show record art 13 ms;
  full-frame push 10.1 ms direct vs 12.9 ms through `disp.image()`. All nine scenes held
  20.0 fps on the panel (trails 19.8, with one 106 ms frame at its start).

- `test/conftest.py` `FakeST7735R` records `image()` calls; it has no `_block`.

A line number that has moved is a fact to correct, not a stop.

## Rulings (settled; not memo choices)

1. **`timemachine/ui/display.py`** owns the panel for the new UI:
   - Builds the `ST7735R` with the same arguments and quirks as `controls.screen`
     (rotation 90, or 270 when `upside_down`; `psychedelic_row` offset and driver size; bgr
     from `~/.screen_desc`), sharing the reading of `~/.screen_desc` with `controls.py` rather
     than copying it, if that can be done without changing classic behaviour.
   - `push(region_rgb565_bytes, x, y, w, h)` in landscape coordinates: maps the rectangle to
     the panel's portrait order for rotation 90 and 270 (and the 1 px offset) and sends it in
     one `_block` call. `push_image(im, x, y)` converts with `to_panel` (anchored dither) and
     pushes. If `_block` is missing or raises, it falls back to `disp.image()` for the whole
     frame and logs once (SPEC 8.5).
   - Backlight on GPIO19 via `gpiozero.PWMLED`: `fade(to, seconds)` in 12 steps, off until
     the first frame is on the panel, 0.4 s in at boot, 0.6 s out for sleep and shutdown,
     0.3 s in on wake (A10, GZ-D-016). If `PWMLED` can't be made, plain on/off.
   - Full brightness is a setting, `brightness` (0.1 to 1.0, default 0.8): on unit 1 the
     owner found the art "a little too bright/overexposed" at full backlight. Fades end at
     that level. Build 5 reads it from `ui.json`; here it is a constructor argument and a
     `--brightness` flag on the demo tool so the owner can try levels.
   - It never creates a second device on a pin the classic `controls.screen` uses in the
     same process: only one of the two UIs runs (option `UI`, build 5).
2. **`timemachine/ui/render.py`**: one `Renderer` thread is the only code that draws and
   pushes (SPEC 8.1). Others post to it through a thread-safe method that never blocks
   (the newest request wins). It:
   - draws a static screen once and then sleeps until something changes (8.2);
   - composes, then pushes the smallest rectangle that changed: the spin box (84,0,76,66)
     for A1/A4, a reel's box for A12, the hold bar's 160x17 for A16, the changed rows for
     A17, the whole screen for scenes and transitions (8.3);
   - dithers every pushed pixel with the screen-anchored 4x4 Bayer (8.4);
   - reads a monotonic clock; a late frame is skipped, never queued (8.6);
   - targets 20 fps, capped by `fps_cap`; if the average draw + push over 2 s exceeds 35 ms
     it drops to 15 fps, over 55 ms to 10 fps, and logs the tier (8.7); at debug level it logs
     per-animation average draw ms, push ms and tier (8.13);
   - lets a new request retarget or cancel the running animation at once (8.8);
   - reports to a callback when a full-screen scene averages under 12 fps for 5 s (the
     ambient guard, S20; build 6 acts on it).
3. **Animations** (SPEC section 7) are small objects the renderer steps by time, each
   built from build 3's screen functions: A1 record spin (36-frame loop of the composed spin
   box including the artist label, cached per show and built during the first turn), A2
   travel (at least 24 frames, runs on until stopped), A3 landing (16), A4 boot spin (cached
   once), A5 collecting mini record, A6 search dots (2.5 fps), A8 random-year flicker (20
   flicker + 12 ease, then A2), A9 shutdown slow-down (40 frames, speed x 0.92), A11
   crossfade (3 frames, skipped when the change comes from a knob), A12 reel roll (3 frames;
   a new detent snaps and restarts; detents under 100 ms apart draw directly), A13 opening
   (22), A14 closing (12), A15 scene melt (20, two scenes blended), A16 hold bar, A17 menu
   scroll. Frame contents must match build 3's strip tests where a strip exists. Put them in
   `timemachine/ui/anim.py` if `render.py` would pass about 600 lines.
4. **Caches.** The A1 spin cache is built for the playing show during its first turn (a
   spin frame takes about 19 ms on the Pi, inside the 50 ms frame budget) and dropped when
   the show changes. A scene's warm-up (trails steps 2.5 s of history on its first frame)
   happens before the scene's first pushed frame, off the input path, so no visible frame
   takes over 50 ms because of it.
5. **All nine scenes stay** in every band list: each held 20 fps on unit 1 (section 11's
   "drop a scene below 15 fps" is not needed). Unit 2 may be a 1 GB Pi 4 with the same CPU;
   the tiers cover it.
6. **Demo tool.** `tools/ui_demo.py` runs on the Pi (service stopped) and plays a scripted
   tour with sample data from `test/ui_samples.py`: boot spin with backlight fade-in, Dial
   with reel rolls, travel, landing, playing spin, hold bar, menu scroll, opening into
   ambient, a scene melt with caption, closing, pause, sleep fade-out and wake. It prints
   per-animation fps, average and worst draw and push ms, and the tier, ending with a
   "paste this back" block. Flags as in `pi_bench.py` (`--flip`, `--rgb`, `--bgr`) and
   `--stock` to force the `disp.image()` path.
7. Code quality as in build 1. Threads are daemon threads with names; nothing blocks the
   GPIO callback thread.
8. **Carried over from ui-screens (its test review left three gaps).** Add to
   `test/test_ui_screens.py`: a very long title on the ambient caption and on the Dial's
   "now playing" line stays inside 160x128 and is cut with `…`; the year bars and the seek
   bar when empty are checked against what they should look like, not only against each
   other; the "screens import nothing else" test also catches `from timemachine.ui import
   input` style imports.
9. **When auto mode denies a step, stop and ask the owner.** Do not redo the same edit by
   another tool. (In ui-screens an engineer did this twice; the edits were harmless, but the
   owner decides.)
10. **Updater sudo fix (found on unit 1, 2026-12-14; gift blocker, carried here to save a
    build).** The menu's update (`updater.follow_update`, `sudo systemctl start --no-block
    gizzstream-update`) and the update unit's restarts (`updater.py:369/395/431/528`, `sudo
    systemctl restart [--no-block] timemachine`) run as the owner's user without a terminal.
    Trixie's user has no NOPASSWD rule (`/etc/sudoers.d/` holds only `010_at-export`,
    `010_dpkg-threads`, `010_global-tty`, `010_proxy`); it only worked during the updater's
    checks because `010_global-tty` shares a recent SSH `sudo` timestamp. After a cold boot the
    menu shows `Update failed` (log: "sudo: a password is required"). Fix:
    `timemachine/bin/trixie/install_service.sh` also installs `/etc/sudoers.d/gizzstream`
    (mode 0440, checked with `visudo -cf` before it is moved into place) granting the user
    NOPASSWD for exactly those systemctl command lines and nothing else. The updater fails
    fast with `sudo -n` so a missing rule shows `Update failed` at once and logs why.
    `docs/Trixie Setup.md` says to re-run the installer once on existing boxes. Tests check
    the rule text, the `-n` flag and that `visudo -cf` is used.
11. Out of scope: deciding which screen to show and when (builds 5 and 6), wiring into
   `livemusic.py`. The classic screen is untouched. No other behaviour changes.

## Owner setup before the build

None. The box already has Pillow's raqm text layout (owner checked 2026-12-13), which the
ui-screens references assume; ui-screens fixed the classic screen's multi-line text crash with
raqm on. A human check here confirms the panel's text spacing matches the reference screens.

## Work (paths the build may touch)

release: timemachine/ui/display.py
release: timemachine/ui/render.py
release: timemachine/ui/anim.py
release: timemachine/controls.py
release: tools/ui_demo.py
release: tools/pi_bench.py
release: timemachine/updater.py
release: timemachine/bin/trixie/install_service.sh
release: docs/Trixie Setup.md
release: docs/UI.md
release: test/
Ungated: none
test-file: test/test_ui_render.py

`controls.py` may change only to share the `~/.screen_desc` reading (ruling 1), with the
classic screen's behaviour unchanged. `tools/pi_bench.py` may change only to reuse
`display.py`'s push (so both tools map the panel the same way). `docs/UI.md` gets a "Rendering" section (the renderer's
rules, tiers, caches, the demo tool and its flags).

## Validation

- Agent-run: pytest over `test/` with the existing harness, read from JUnit XML (as in
  `plans/sonos/validation/`), passing only if the new `test/test_ui_render.py` tests ran and
  nothing failed. Before the build the check fails (no test file), so it carries a planted
  pass. The fake display gains a `_block` that records its rectangle and bytes. Use a fake
  clock; no test sleeps for real time beyond a few ms. Cover at least:
  - **Bytes.** For rotation 90 and 270, with and without the psychedelic offset, a partial
    push of a region sends exactly the bytes and rectangle that a full-frame push of the same
    composed image would send for those pixels, and `push` of a full frame equals
    `viz.to_panel_bytes` for a scene frame.
  - **Fallback.** A display whose `_block` raises falls back to `image()` and logs once.
  - **Idle.** A static screen produces one push, then none while nothing changes.
  - **Dirty rectangles.** Spin pushes only (84,0,76,66); a reel roll only that reel's box.
  - **Time.** With a fake clock running slow, frames are skipped, not queued; an animation's
    frame index follows elapsed time.
  - **Tiers.** Fake draw + push times of 40 ms and 60 ms move to 15 and 10 fps; the tier is
    logged.
  - **Retarget.** A new request during A2 replaces it on the next frame.
  - **Spin cache.** 36 frames, built once per show, dropped on show change.
  - **Ambient guard.** 5 s under 12 fps calls the callback once.
  - **Backlight.** Fades use 12 PWM steps; without PWM it falls back to on/off; it stays off
    until the first frame is pushed.
- Owner-run (human) checks on the box, after deploying the build branch:
  `ssh drayensor@timemachine1.local`, then
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/ui-render && sudo systemctl stop timemachine && ~/tm-env/bin/python tools/ui_demo.py`
  - H1: the tour plays with correct colours, smooth motion and no flash of garbage at
    start; the backlight fades in, out and in again. Try `--brightness 0.6` and `0.8` and
    say which looks right. The owner pastes the block into the
    design thread.
  - H2: the record spin and the ambient scenes show no visible tearing.
  - H4 (sudo fix): on `stable` after this build is released, re-run the installer
    (`source ~/tm-env/bin/activate && ~/gizzstream/timemachine/bin/trixie/install_service.sh`),
    reboot, do NOT ssh or sudo, then Menu > Update code: it says `Up to date` (or updates),
    not `Update failed`.
  - H3: after `git checkout --detach origin/stable && sudo systemctl start timemachine`, the
    classic screen works as before, and Menu > Update code says it is up to date.

## Brief's list (answer each in REPORT.md, in this order)

1. The renderer's public API (what builds 5 and 6 call) with one line each.
2. How partial pushes map to the panel for rotation 90 and 270 and the psychedelic offset.
3. Where each animation in section 7 lives and how it is cached, if at all.
4. Mac timings of the demo tour (draw ms per animation).
5. Exact Pi commands to deploy this build, run the demo, and return to `main` afterwards.
