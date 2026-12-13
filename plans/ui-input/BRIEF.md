# Brief: ui-input

size: standard
build-type: feature
prompt-token-budget: 50M

## Why

The box's controls feel clunky and one is buggy. On the owner's unit a single short FFwd or
Rewind press skips two tracks (seen on the headphone jack and on Sonos). Short presses wait
out the hold time before acting (Select does nothing for 2 s, a skip takes 1 s), every
control has a different hold time, and pressing a knob can turn it. Vesper's spec section 3
(GZ-D-017, GZ-D-018) defines a new input model. This build, the second of six for the UI
redesign (GZ-D-021), builds that model as a tested module, `timemachine/ui/input.py`, which
the new UI wires in at build 5 (`ui-app`). It also fixes the double skip on today's classic
UI now, with button debounce.

## Facts about the repo (read at `main` = e663b6e: build 1 `ui-engine` merged as 83b8539, plus the Mason workspace docs; every line number below re-checked there)

- `controls.Time_Machine_Board.setup_buttons` (`controls.py:422-431`) builds every
  `gpiozero.Button` with no `bounce_time`: Month/Day/Year knob buttons (Day `hold_time=0.3`,
  Year `0.5`), Rewind, FFwd, Play/Pause, Select (`hold_time=2, hold_repeat=True`), Stop.
  Encoders are `gpiozero.RotaryEncoder` (`setup_knobs`, `controls.py:396-420`).
- The pin factory on the Pi is lgpio (`docs/Trixie Setup.md:13`).
- `livemusic.py:94-118` `button_handler`: each callback starts its own thread, which waits
  on `free_event` and then runs the handler, so two presses run one after the other.
- `ffwd_button` / `rewind_button` (`livemusic.py:461-500`) `sleep(button._hold_time)`, then
  act if the button is no longer pressed. A contact bounce gives two `when_pressed`
  callbacks; each runs the handler in turn and each calls `player.next()` / `prev()`. This is
  the double skip.
- Callbacks are wired at module level, `livemusic.py:1240-1265`
  (`TMB.<button>.when_pressed = lambda button: ...`).
- `test/conftest.py` `FakeButton` and `FakeRotaryEncoder` record their constructor
  arguments; `livemusic.py` cannot be imported by tests.
- After build 1, `timemachine/ui/` exists (`theme.py`, `viz.py`, `scenes.py`,
  `records.py`); `__init__.py` imports nothing. This build adds `input.py`.
- Tests lift single functions out of `livemusic.py` with `ast` (`docs/ARCHITECTURE.md:110`).
- The workspace docs describe what this build changes, so they go stale with it:
  `docs/ARCHITECTURE.md:123` (Month hold still reaches 78 rpm), `docs/CONTEXT.md:18`
  (78 rpm can still start from a long press) and `:53` (the app does not use the new UI),
  `docs/CODEMAP.md:37` ("not used by the app yet"), and `docs/UI.md` ("Nothing in the box
  uses it yet"; Layout table row `input.py` = "not yet").
- The validation pattern to copy is `plans/ui-engine/validation/` (V1 script reading JUnit
  XML, planted-pass XML, `no_network.py` plugin).

## Rulings (settled; not memo choices)

1. **A pure model.** `timemachine/ui/input.py` holds an input model with no hardware and no
   real clock: it is fed raw events with timestamps (`press(control, t)`,
   `release(control, t)`, `step(knob, direction, t)`, `tick(t)`) and returns semantic
   events. Tests drive it with made-up times. A thin adapter class in the same module
   (`GpioInput`) attaches it to a `Time_Machine_Board` (`when_pressed`, `when_released`,
   `when_rotated_clockwise`, `when_rotated_counter_clockwise`), stamps events with
   `time.monotonic()`, ticks the model from one daemon thread only while a control is down,
   and puts semantic events on a `queue.Queue`. Callbacks only post and return (R1); nothing
   in this module sleeps on the GPIO callback thread or calls the player. The tick thread
   ticks every 50 ms (so `hold_progress` updates at 20 Hz, the screen's frame rate).
   `input.py` imports only the standard library (no numpy, no other `timemachine.ui`
   module, no gpiozero at import time), because the classic `livemusic.py` imports it at
   start-up and must stay as fast to start as today.
2. **Controls.** Buttons: `select`, `play_pause`, `stop`, `ffwd`, `rewind`, and the knob
   presses `month`, `day`, `year`. Knobs: `month`, `day`, `year`.
3. **Per-screen hold policy.** At press-down the model asks a policy callback supplied by
   the app: "on the current screen, does this control have a hold action, and what is its
   label?" (returns `None` or a label such as `HOLD: RANDOM SHOW`). It also records a screen
   token from a second callback (`current_screen()`). This lets the app say, for example,
   that Select hold on a date with one tape has no hold (R4), and that in menus a knob click
   chooses on press-down (section 4).
4. **Event kinds** (each carries control, time and the screen token from press-down):
   - `press`: press-down of a control with no hold on this screen (R2).
   - `tap`: release before 0.7 s of a control that has a hold on this screen (R2).
   - `hold`: fires once at 0.7 s of holding (R3). After it, the release does nothing.
   - `repeat`: FFwd and Rewind only, every 0.5 s after `hold` while still held (R2).
   - `hold_progress`: from 0.25 s to 0.7 s, on each tick, with `label` and
     `progress = (elapsed - 0.25) / 0.45` clamped to 0..1, for the hold bar (R4, matches
     reference anim A16). Not sent for a control without a hold.
   - `hold_cancel`: release between 0.25 s and 0.7 s (the bar goes away; a `tap` follows).
   - `turn`: one knob detent, `direction` +1 or -1, and `undo=True` when it reverses steps
     removed by the press guard.
5. **R11, a press belongs to the screen it started on.** If `current_screen()` at release
   differs from the token at press-down, the release produces no `tap` (and no
   `hold_cancel`).
6. **R8, debounce.** Every button on the board gets `bounce_time=0.03`. The model also ignores
   a second press of the same button within 120 ms of its previous accepted press, and the
   release that belongs to an ignored press.
7. **R6, knob press guard.** When a knob's button goes down, any steps from that knob in the
   previous 150 ms are undone (one `turn` with `undo=True` and the opposite total), and steps
   from that knob are ignored while its button is down and for 150 ms after release.
8. **R7, knob steps.** One detent is one `turn`. A step in the opposite direction arriving
   within 60 ms of the previous step on that knob is dropped; a second step in the new
   direction is accepted. The model keeps no absolute position and never clamps (menus keep
   their own position from `turn` events, build 6).
9. **The classic UI gets the debounce now.** `setup_buttons` passes `bounce_time=0.03` to
   every `Button` (this applies to both UIs), and the classic wiring in `livemusic.py`
   (`livemusic.py:1244-1265`, `when_pressed` lines, plus removing the Month `when_held` line) passes each press through a small
   same-button 120 ms guard from `input.py` (for example `PressGuard`). Nothing else in the
   classic UI changes: its hold times, handlers, menus and screens stay as they are,
   except one retired shortcut: the Month hold (about 5 s switches to 78 rpm mode and saves
   it, GZ-D-014) is no longer wired (`livemusic.py:1264`). The Stop hold is handled by the
   `updater` build. Other
   `livemusic.py` lines do not change. If the lgpio pin factory refuses `bounce_time`, the
   software guard alone must cover it, and REPORT says so.
10. Code quality as in build 1 (docstrings, comments that say why, durable `GZ-D-###` IDs
    only). Section 3's rules are cited by number (R1 to R13) in docstrings where they apply.
11. Out of scope (later builds): what each event does (build 5 and 6), the hold bar's drawing
    (build 3), coalescing skips and the optimistic screen (R9, build 5), swallowing presses
    on wake or notices (R10, build 5/6), R12 and R13. No other behaviour changes.

## Owner setup before the build

None (build 1 merged into `main`).

## Work (paths the build may touch)

release: timemachine/ui/input.py
release: timemachine/controls.py
release: timemachine/livemusic.py
release: docs/UI.md
release: docs/Trixie Setup.md
release: docs/ARCHITECTURE.md
release: docs/CONTEXT.md
release: docs/CODEMAP.md
release: test/
Ungated: none
test-file: test/test_ui_input.py

`docs/Trixie Setup.md:60` still says `git checkout trixie`; the boxes run `main` (GZ-D-001,
`trixie` is stale). Change that step to `main`; no other edit to that file.

`docs/UI.md` gets an "Input model" section: the event kinds, the timings (30 ms bounce,
120 ms repeat guard, 0.25 s bar, 0.7 s hold, 0.5 s repeat, 150 ms press guard, 60 ms reverse
filter), and how the app supplies the hold policy. Its Layout table marks `input.py` as
existing, and "What it is" says the classic UI now uses one piece of the package (the
press guard).

The workspace docs are corrected only where this build makes them wrong, nothing else:
`docs/ARCHITECTURE.md:123` (only the Stop hold still reaches an unmaintained part; add a
line under "Threads and locks" that classic presses pass a 120 ms `PressGuard`),
`docs/CONTEXT.md:18` (78 rpm can no longer start from a button) and `:53` (the input model
exists; the classic UI uses its press guard), `docs/CODEMAP.md:37` (module count and
`input.py`).

## Validation

- Agent-run: pytest over `test/` with the existing harness, read from JUnit XML (as in
  `plans/sonos/validation/`), passing only if the new `test/test_ui_input.py` tests ran and
  nothing failed. Before the build the check fails (no test file), so it carries a planted
  pass. Cover at least:
  - **One press, one skip:** FFwd press-down, release 4 ms later, press again 2 ms later,
    release 80 ms later gives exactly one `tap` (and the classic `PressGuard` passes exactly
    one press).
  - Tap vs hold at 0.69 s and 0.71 s; `hold` fires once; release after `hold` gives nothing.
  - Controls without a hold on the screen fire `press` on press-down, with no bar.
  - `hold_progress` starts at 0.25 s, is 0 there and 1 at 0.7 s; `hold_cancel` on early
    release.
  - FFwd/Rewind `repeat` every 0.5 s after `hold`, stopping on release.
  - R11: screen token changes between press and release, so no `tap`.
  - R6: steps 100 ms before a knob press are undone; steps while down and 150 ms after are
    ignored; steps at 151 ms count.
  - R7: a lone reverse step within 60 ms is dropped; a real reversal (two steps) goes
    through with one step lost.
  - `GpioInput` attaches callbacks to fake buttons and encoders, posts to the queue, and
    its callbacks return without blocking.
  - `setup_buttons` passes `bounce_time=0.03` to every `Button` (read from the fakes).
  - Classic wiring, read from `livemusic.py` with `ast` (it can't be imported): every
    `when_pressed` assignment goes through a `PressGuard`, and no `m_button.when_held`
    assignment remains.
  - Importing `timemachine.ui.input` loads no numpy and no other `timemachine.ui` module.
- Owner-run (human) checks on the box (classic UI), after deploying the build branch:
  `ssh drayensor@timemachine1.local`, then
  `cd ~/gizzstream && git fetch && git checkout build/ui-input && sudo systemctl restart timemachine`
  - H1: on a show, ten single short FFwd presses move exactly ten tracks, and five Rewind
    presses move back exactly five (on the headphone jack).
  - H2: the same on a Sonos room (Speaker menu). Also: from a fresh start on a Sonos room,
    one Play press starts the show and it stays playing (on 2026-12-13 one press started
    then paused it 13 s later, after the classic handler's blocking `play()` returned; a
    bounced second press is the likely cause).
  - H3: FFwd and Rewind holds still seek; Select, Play/Pause, Stop, the Month menu and the
    knobs behave as before. Holding Month for 6 s does nothing.

## Brief's list (answer each in REPORT.md, in this order)

1. The public API of `input.py`: event type, model methods, `GpioInput`, `PressGuard`.
2. Whether the lgpio factory accepted `bounce_time`, and how that was checked.
3. Any timing in section 3 that could not be met exactly, and why.
4. The exact `livemusic.py` and `controls.py` lines changed.
5. Exact Pi commands to deploy this build and to return to `main` afterwards.
