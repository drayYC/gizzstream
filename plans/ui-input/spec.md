---
brief: plans/ui-input/BRIEF.md
briefSha256: 1365a3fd57bc07b0e0a75b39aa25c94126d3e9a272b5a5567cd10331c91abcf3
validationSha256: f77c596b456f89004af50866e675438af0479698f5c95b73f594005767c07dea
---
# Spec: ui-input

size: standard
build-type: feature
release: timemachine/ui/input.py
release: timemachine/ui/__init__.py
release: timemachine/controls.py
release: timemachine/livemusic.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_ui_input.py

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

**TLDR**
- A new module, `timemachine/ui/input.py`, turns raw button and knob events into `press`, `tap`, `hold`, `repeat`, `hold_progress`, `hold_cancel` and `turn`. It uses only the standard library. The new UI starts using it in build 5.
- `InputModel` is pure: it is fed times and returns events. `GpioInput` connects it to the board and a queue. `PressGuard` drops a second press of one button within 120 ms.
- The classic UI gets the double-skip fix now: `bounce_time=0.03` on all eight buttons, and every `when_pressed` goes through its own `PressGuard`. The Month hold (78 rpm mode) is no longer connected. Nothing else in the classic UI changes.
- Section 4 gives the timing rules as tables. Tests can be written from them alone.
- No memo: the brief settles every change a user can notice. Points for the approval card are in section 9. Implementation details are in `AMENDMENTS.md`.

Requirements here are numbered **S1** onwards, because code and docs cite **R1 to R13**, the rules in section 3 of `plans/ui-engine/design/SPEC.md`. "Ruling n" is the brief's.

## 1. Delta

**Added**
- `timemachine/ui/input.py`: the module (S1 to S18).
- `test/test_ui_input.py`: the tests in section 7.

**Modified**
- `timemachine/controls.py:423-431`: `bounce_time=0.03` on each of the eight `Button`s (S19).
- `timemachine/livemusic.py`: one import line after line 37, and the eight `when_pressed` lines 1244, 1247, 1250, 1253, 1256, 1259, 1260, 1261 (S20).
- `timemachine/ui/__init__.py:8`: docstring only (S22).
- `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `docs/CODEMAP.md`, `docs/Trixie Setup.md`, `agents/IMPLEMENTATION.md`: the lines in S23 and S24.

**Removed**
- `timemachine/livemusic.py:1264`, the Month `when_held` line (S21).

## 2. Module contracts (`timemachine/ui/input.py`)

Constants, in seconds:

| Name | Value | Rule |
|---|---|---|
| `BOUNCE_SECONDS` | 0.03 | R8, hardware. Documented here; `controls.py` writes the number itself and does not import this module |
| `PRESS_GUARD_SECONDS` | 0.12 | R8 |
| `BAR_SECONDS`, `HOLD_SECONDS` | 0.25, 0.7 | R4, R3 |
| `REPEAT_SECONDS` | 0.5 | R2 |
| `KNOB_GUARD_SECONDS` | 0.15 | R6 |
| `REVERSE_SECONDS` | 0.06 | R7 |
| `TICK_SECONDS` | 0.05 | ruling 1 |

Also `BUTTONS` (the eight controls of ruling 2, in its order), `KNOBS` (`month`, `day`, `year`) and `REPEATING` (`ffwd`, `rewind`).

`InputEvent`, a frozen dataclass:

| Field | Contract |
|---|---|
| `kind: str` | One of the seven kinds |
| `control: str` | A name from `BUTTONS`, or for `turn` from `KNOBS` |
| `t: float` | Time of the call that produced the event |
| `screen: Any` | The token from press-down. For a plain `turn`, the token when the step arrived. For an undo `turn`, the token of the press that caused it |
| `label: str or None = None` | The policy's label for that press. `None` on `press` and `turn` |
| `progress: float or None = None` | 0 to 1 on `hold_progress`, otherwise `None` |
| `direction: int = 0` | +1 (clockwise) or -1 on `turn`, otherwise 0 |
| `steps: int = 0` | Detents in a `turn`: 1, or the total of an undo. Otherwise 0 |
| `undo: bool = False` | `True` only on the `turn` that reverses steps (R6) |

| Signature | Contract |
|---|---|
| `InputModel(hold_label, current_screen)` | `hold_label(control)` returns a label or `None`. `current_screen()` returns any value that can be compared with `==` |
| `.press(control, t)`, `.release(control, t)`, `.step(knob, direction, t)`, `.tick(t)` | Each returns a `list[InputEvent]`, often empty, in the order the app must handle them |
| `.any_down` (property) | `True` while an accepted press is held |
| `GpioInput(board, hold_label, current_screen, clock=time.monotonic)` | Attaches to a board whose `setup_knobs` and `setup_buttons` have run. `.events` is an unbounded `queue.Queue` of `InputEvent` |
| `GpioInput.close()` | Detaches every callback and ends the tick thread. Safe to call twice |
| `PressGuard(handler, clock=time.monotonic)` | `.pressed(button)` calls `handler(button)`, or drops the press (S17) |

## 3. How the parts connect

```
gpiozero callback thread          tick thread (daemon, only while a control is down)
  when_pressed, when_rotated_...    every 50 ms
            \                        /
             one lock: read clock, call InputModel, put events
                          |
                   queue.Queue  ->  the app's main loop (build 5)
```

## 4. Requirements: the model

**S1** (ruling 1) The model has no thread, no clock, no sleep and no hardware. Times are seconds on any one clock and never go backwards. An unknown control or knob name raises `KeyError` or `ValueError`. Keys: `model_is_pure`.

**S2** (all timings) "Within n ms" includes exactly n. "At n" means elapsed is n or more. Every comparison allows 1 microsecond, because `10.7 - 10.0` is slightly under 0.7 in floating point. Keys: `boundaries`.

**S3** (rulings 3, 4; R2) At an accepted press-down the model calls `current_screen()`, then `hold_label(control)`, once each, and keeps both results until release. With a label of `None` it returns one `press` at once, and the rest of that press gives nothing. With a label it returns nothing yet. The model calls the two callbacks at these moments and no others:
- `hold_label`: once at each accepted press.
- `current_screen`: once at each accepted press, once at each accepted step, and once at a release that can still give a `tap` (the press was accepted, has a label, its hold has not fired, and under 700 ms have passed).
- So neither is called by an ignored press, an ignored or dropped step, a tick, or any other release: an unmatched one, one after `hold`, one at or after 700 ms, or one of a control with no hold.

Keys: `press_without_hold`, `policy_read_at_press_down`.

**S4** (ruling 4; R2, R3, R4) One press of a control that has a hold, pressed at 0, with no screen change:

| Call | Result |
|---|---|
| `tick` before 250 ms | nothing |
| `tick` from 250 ms, hold not yet fired | `hold_progress`, `progress = (elapsed - 0.25) / 0.45`, limited to 0..1 |
| first `tick` at or after 700 ms | `hold_progress` with exactly 1.0, then `hold`, in the same list |
| `release` before 250 ms | `tap` |
| `release` from 250 ms to under 700 ms | `hold_cancel`, then `tap`, in the same list. This holds even if no tick fell in between |
| `release` at or after 700 ms, hold not yet fired (a late tick) | `hold` only. A held button never becomes a tap |
| `release` after `hold` | nothing |

With ticks every 50 ms, the first `hold_progress` is at 250 ms with 0.0 and the last at 700 ms with 1.0. Keys: `tap_and_hold`, `hold_fires_once`, `hold_progress`, `hold_cancel`, `late_tick`.

**S5** (ruling 4; R2) After `hold`, `ffwd` and `rewind` return `repeat` at the first tick that is 500 ms or more after the `hold`, then 500 ms or more after each `repeat`. One tick returns at most one `repeat` per control, so a late tick never causes a burst. Other controls never repeat. Release stops it. With 50 ms ticks: `hold` 700, `repeat` 1200, 1700. Keys: `repeat`.

**S6** (ruling 5; R11) If `current_screen()` at release differs from the token at press-down and the hold has not fired by time, release returns nothing. The token is compared only at release. A hold that reaches 700 ms after the screen changed still fires, with the press-down token, so the app can compare and discard it (section 9, B4). Keys: `screen_change`.

**S7** (ruling 6; R8) A press within 120 ms of the previous **accepted** press of the same button is ignored: no event, no policy call. An ignored press does not restart the 120 ms. Its release does nothing, unless the accepted press is still held (S8). Each button has its own guard.

| Script (ms) | Result |
|---|---|
| ffwd with a hold: press 0, release 4, press 6, release 86 | one `tap`, at 4 |
| no hold: press 0, release 50, press 120, press 121 | `press` at 0 and 121 |
| no hold: press 0, release 10, press 100, release 110, press 130 | `press` at 0 and 130 |
| ffwd with a hold: press 0, press 50, release 90, then ticks to 1300 | one `tap`, at 90; no `hold` and no `repeat` |

Keys: `one_press_one_skip`, `repeat_guard`.

**S8** (gap in the brief) A release with no accepted press held returns nothing, for example when a button was down at start-up. An accepted press of a button already held (its release was lost) replaces the old press and returns only what a new press returns. An ignored press while the accepted one is still held leaves that one in place, and the next release ends it. Keys: `unmatched_release`, `repeat_guard`.

**S9** (gap in the brief) Controls are independent. Each has its own press, timer, label and token, and each event names its control. One `tick` serves them all, in the order they were pressed. Keys: `two_controls`.

**S10** (ruling 7; R6) When a knob's press is accepted, the steps from that knob that were returned as `turn` within the previous 150 ms are added up. If the total is not zero, the model returns one `turn` with `undo=True`, `direction` opposite to the total and `steps` equal to its size. It comes before the `press`, if there is one. The knob's step history and R7 memory are then cleared. Steps of other knobs are untouched. Keys: `knob_press_undo`.

**S11** (ruling 7; R6) Steps from a knob are ignored while its button is down and within 150 ms after its release. This follows the contact itself: an ignored press still counts as down, and any release of that knob means up and starts the 150 ms, also when an ignored press came while the accepted one was held. Ignored steps leave no trace in the history or in R7's memory. Keys: `knob_press_ignores_steps`.

**S12** (ruling 8; R7) An accepted step returns one `turn` with `steps=1`. A step opposite to the last accepted step of that knob, and within 60 ms of it, is dropped. The next step in that new direction is then accepted, whatever its timing. Any accepted step ends this state. The rule is the same in both directions. The model keeps no position and never clamps. Keys: `reverse_filter`.

Month knob, no hold on this screen (`+` and `-` are steps, `P` press, `R` release; times in ms):

| Script | Result | Shows |
|---|---|---|
| `+`0, P 100, `+`110, R 200, `+`350, `+`351 | turn +1 at 0; undo -1 x1 then `press` at 100; turn +1 at 351 | S10, S11 |
| `+`0, `+`40, `+`80, P 100 | three turns; one undo, -1 x3; `press` | one event for the total |
| `+`0, P 150 | turn; undo; `press` | 150 is included |
| `+`0, P 151 | turn; `press` | 151 is not |
| `+`0, `-`70, P 100 | turn +1, turn -1; `press` | total zero, no undo |
| `+`0, `-`50, P 100 | turn +1; undo -1 x1; `press` | a dropped step is not undone |
| P 20, R 24, P 26, `+`300, R 400, `+`550, `+`551 | `press` at 20; turn at 551 | an ignored press still counts as down |
| R 0, `+`150, `+`151 | turn at 151 | a release with no press |
| `+`0, `-`40, `+`80 | +1 at 0 and 80 | a lone reverse step is dropped |
| `+`0, `-`40, `-`80, `-`120 | +1 at 0; -1 at 80 and 120 | a reversal loses one step |
| `+`0, `-`60 and `+`0, `-`61 | -1 dropped; -1 accepted | the 60 ms boundary |
| `+`0, `-`40, `+`50, `-`90, `-`95 | +1 at 0 and 50; -1 at 95 | an accepted step ends the state |

## 5. Requirements: `GpioInput` and `PressGuard`

**S13** (rulings 1, 2; R1) `GpioInput` sets `when_pressed` and `when_released` on `select`, `play_pause`, `stop`, `ffwd`, `rewind`, `m_button`, `d_button`, `y_button`, and `when_rotated_clockwise` (+1) and `when_rotated_counter_clockwise` (-1) on `m`, `d`, `y`. It touches no other attribute. It looks up all eleven devices before setting anything, so a board without knobs raises `AttributeError` and is left unchanged. Keys: `gpio_attaches`.

**S14** (gpiozero's rule) gpiozero checks a handler when it is assigned: it must be callable with no argument or with one, the device. An object with `__call__` is refused (section 8). So `GpioInput` assigns plain functions that take no argument, and the classic wiring assigns the bound method `PressGuard.pressed`. The test applies gpiozero's check to every assigned handler, because the fakes do not. Keys: `handler_signatures`.

**S15** (ruling 1; R1) A callback takes the lock, reads the clock, calls the model, puts the events on the queue and returns. Reading the clock inside the lock keeps times and queue order consistent between the two threads. The module never calls `sleep` and never touches the player. The lock is held only for a model call and the two app callbacks, never during the tick thread's wait. Keys: `gpio_posts`, `gpio_never_blocks`.

**S16** (ruling 1) The tick thread:
- One daemon thread, named `ui-input-tick`, created at the first accepted press and kept until `close()`.
- It waits on a `threading.Condition` built on the same lock, with the condition "a control is down, or closed" checked under that lock. A press therefore cannot be missed between the check and the wait. Only a press and `close()` notify the condition; a release or a step never does.
- While a control is down, it waits until 50 ms have passed or `close()` was called, checks again, and ticks. A press during that wait does not shorten it, so two ticks are never less than 50 ms apart. No tick runs once the last release has returned.
- If a tick raises an unexpected error, the thread logs it with `logger.exception`, loses that tick's events, and goes on with its next wait.
- `close()` sets the closed state and notifies, clears the attached callbacks, and joins the thread for at most 1 s, not holding the lock. A callback that arrives later does nothing. `close()` is not called from an app callback.

Keys: `tick_thread_runs_only_while_down`, `tick_thread_restarts`, `gpio_close`.

**S17** (rulings 6, 9; R8) `PressGuard` passes the first press, and each press more than 120 ms after the last one it passed. It records the time before it calls the handler. A dropped press does not restart the 120 ms. An exception from the handler is passed on, as today. One guard serves one button. Presses at 0, 6, 120, 121, 200, 242 ms: passes 0, 121 and 242. Keys: `press_guard`.

**S18** (R1; ruling 1)
- App callbacks: `hold_label` and `current_screen` run under the lock, on the gpiozero or tick thread's time. They must be quick, must not wait, and must not call `GpioInput`. The docstring says so.
- If one raises, `GpioInput` logs it with `logger.exception` and uses `None`: no hold for `hold_label`, and the token `None` for `current_screen`. If `current_screen` fails at only one end of a press, the tokens differ and S6 gives no `tap`. Nothing reaches gpiozero's thread, and later presses work. `InputModel` alone does not catch exceptions.
- Imports: the standard library only. Importing the module loads no numpy, no gpiozero, and no module of this repo except `timemachine`, `timemachine.ui` and itself. It starts no thread.
- Docstrings cite R numbers where a rule applies, and only `GZ-D-###` IDs. No S numbers, D numbers or plan paths in code or docs.

Keys: `app_callback_raises`, `import_is_light`.

## 6. Requirements: classic UI and docs

**S19** (rulings 6, 9; R8) Every `Button` in `setup_buttons` gets `bounce_time=0.03`. Its other arguments are unchanged. Keys: `bounce_time_on_every_button`.

**S20** (ruling 9; R8) `livemusic.py` gains one line after line 37: `from timemachine.ui.input import PressGuard`. Each of the eight `when_pressed` lines keeps its lambda and wraps it, each with its own guard:

`TMB.ffwd.when_pressed = PressGuard(lambda button: ffwd_button(button, state)).pressed`

Keys: `classic_wiring`.

**S21** (ruling 9) The line `TMB.m_button.when_held = ...` is deleted. `month_button_longpress` stays defined and unused. The other seven `when_held` lines are unchanged: `play_pause`, `select`, `ffwd`, `rewind`, `stop`, `d_button`, `y_button`. Keys: `month_hold_removed`.

**S22** (section 9, B2) `timemachine/ui/__init__.py` stays a docstring only. The sentence "Nothing in the box uses this package yet." becomes: the classic UI uses only the press guard in `input.py`. The docstring also names `input.py`. Keys: none new; `test_init_is_docstring_only` in `test/test_ui_engine.py` still passes.

**S23** (brief, Work) `docs/UI.md`:
- "What it is", lines 8 to 11: the classic UI uses one piece, the press guard; nothing else is used yet.
- Line 20 ("the first four") and lines 41 to 43 ("the four modules that exist"): now five.
- Line 29: `input.py` is `exists`.
- A new section, "Input model": the seven kinds; the timings 30 ms, 120 ms, 0.25 s, 0.7 s, 0.5 s, 150 ms, 60 ms; how the app gives the hold policy and screen token, and the limits on those callbacks; that any other event of a control ends its hold bar, and so does a screen change; that `GpioInput` needs `setup_knobs` first and replaces the classic `when_pressed`, while classic `when_held` lines must not be connected beside it.
- The page keeps exactly one `python` code block, so the new section has none.

Keys: `docs_input_model`.

**S24** (brief, Work) Other docs, only these lines:

| File | Change |
|---|---|
| `docs/ARCHITECTURE.md:97` | The app uses only the press guard; the rest is built and tested, not used |
| `docs/ARCHITECTURE.md:99` | "Pillow and numpy only" does not describe `input.py`, which is standard library only |
| `docs/ARCHITECTURE.md`, "Threads and locks" | One new line: classic button presses pass a 120 ms `PressGuard` before their handler |
| `docs/ARCHITECTURE.md:123` | Only the Stop hold still reaches an unmaintained part |
| `docs/CONTEXT.md:18` | "Update code" can still start from a long press; 78 rpm mode can no longer start from a button |
| `docs/CONTEXT.md:53` | The art engine and input model exist; the classic UI uses the press guard; `ui-input` leaves the list of planned builds |
| `docs/CODEMAP.md` | The `timemachine/ui/` heading and module list, `test_ui_input.py`, `ui-input/` under plans, and the file counts those touch |
| `docs/Trixie Setup.md:60` | `git checkout trixie` becomes `git checkout main` |
| `docs/ARCHITECTURE.md:13` | It says step 4 of the setup page is out of date. Remove that sentence only |
| `agents/IMPLEMENTATION.md` | Line 14: the next planned build is `ui-screens`. One new change log entry for `ui-input`, at the top. Nothing else |

No branch name except `main` enters the docs. Keys: none; the code review checks them, except the last row, which is written at Close.

## 7. Required tests (`test/test_ui_input.py`)

Each key needs at least one passing test named exactly `test_<key>` or `test_<key>__<detail>`. No skip, no xfail, no network, no write outside `tmp_path`.

| Key | Shows |
|---|---|
| `model_is_pure` | Made-up times give the results; no thread starts; an unknown name raises |
| `boundaries` | 250, 700, 120, 150 and 60 ms on both sides, from a start time such as 1000.0 |
| `press_without_hold` | `press` at once, no bar, no `hold`, nothing at release |
| `policy_read_at_press_down` | One call of each callback at press-down; a later policy change does not affect the press; the call counts S3 gives for every other case |
| `tap_and_hold` | 0.69 s gives a tap, 0.71 s a hold |
| `hold_fires_once` | Many ticks give one `hold`; release gives nothing |
| `hold_progress` | 0.0 at 0.25 s, 1.0 at 0.7 s, the label, then `hold` last |
| `hold_cancel` | `hold_cancel` then `tap` from 0.25 s; only `tap` before |
| `late_tick` | A late tick, and a late release with no tick, both give one `hold` and no `tap` |
| `repeat` | 1.2 s and 1.7 s; one per tick after a gap; stops at release; not for `select` |
| `screen_change` | No `tap` and no `hold_cancel`; a hold during a change carries the old token |
| `one_press_one_skip` | The 0, 4, 6, 86 ms script: one `tap`, and one call through `PressGuard` |
| `repeat_guard` | The other three scripts in S7; two buttons do not guard each other |
| `unmatched_release` | The first two cases of S8 (the third is in `repeat_guard`) |
| `two_controls` | Two overlapping holds, each with its own times and label |
| `knob_press_undo` | The S10 rows of the table; another knob's steps stay |
| `knob_press_ignores_steps` | The S11 rows |
| `reverse_filter` | The S12 rows, in both directions |
| `gpio_attaches` | All 22 callbacks set on fakes; each gives its own control and direction; a board with no knobs is left unchanged |
| `handler_signatures` | gpiozero's check, copied into the test, accepts all 22 handlers and `PressGuard.pressed`, and refuses a handler with two required arguments |
| `gpio_posts` | A press and release through the fakes put the right events, in order, on the queue |
| `gpio_never_blocks` | While the tick thread is waiting, the test runs each kind of callback in a thread of its own and joins it with a limit of 10 s; every one has ended. With `ast`, `input.py` has no name, attribute or import called `sleep` |
| `tick_thread_runs_only_while_down` | No thread before the first press; a spy on `tick` never sees `any_down` false, and by the real clock never runs less than 45 ms after the tick before it (5 ms allowed for rounding), also while other buttons are pressed during a hold |
| `tick_thread_restarts` | After many quick press and release pairs, and then 0.5 s of real time with nothing down (so the thread waits for a notify), one more hold still fires; one thread in total. A `tick` made to raise once is logged, and the `hold` still comes from a later tick |
| `gpio_close` | The thread ends (the test waits up to 10 s for `is_alive()` to be false), callbacks are `None`, an old callback does nothing, a second `close()` is safe |
| `press_guard` | The S17 sequence with a fake clock; the button is passed on; a handler error is passed on |
| `app_callback_raises` | Each callback raising: no exception leaves the GPIO callback, the fallback applies, the error is logged, the next press works |
| `import_is_light` | A child process imports the module; no numpy, gpiozero or other repo module is loaded |
| `bounce_time_on_every_button` | All eight `FakeButton`s have 0.03, and their old `hold_time` and `hold_repeat` |
| `classic_wiring` | With `ast`: the eight `when_pressed` targets, each `PressGuard(lambda button: <its handler>(button, state)).pressed` |
| `month_hold_removed` | With `ast`: no `m_button.when_held`; the other seven `when_held` lines remain |
| `docs_input_model` | `docs/UI.md` has the section, names all seven kinds, and marks `input.py` as existing |

Test rules:
- Thread tests give `GpioInput` a fake clock and wait for a queue item with a limit of 10 s. They never assert how many ticks ran: on this Mac a 50 ms wait took about 195 ms (section 8). Every test that builds a `GpioInput` closes it.
- The fake clock stands still between a test's changes, so from 250 ms on every real tick adds one more equal `hold_progress`. Tests filter events by kind, or keep the clock below 250 ms until the step they check.
- A board for these tests can be a plain namespace of `FakeButton`s and `FakeRotaryEncoder`s. `setup_buttons` can be called on an empty namespace.
- The engineer breaks each rule once on purpose and sees its test fail.

**Owner checks**, after Close pushes the branch and before the merge. Steps and deploy commands are the brief's:
- **H1** headphone jack: ten short FFwd presses move exactly ten tracks, five Rewind presses move back exactly five. One added step, before the presses: `systemctl is-active timemachine; dpkg-query -W python3-gpiozero python3-lgpio`. Expected: `active`, 2.0.1 and 0.2.2 (a package suffix is fine). This answers REPORT item 2: a refused `bounce_time` would stop the program at start-up.
- **H2** Sonos: the same counts, and one Play press from a fresh start begins the show and it keeps playing.
- **H3** FFwd and Rewind holds still seek; Select, Play/Pause, Stop, the Month menu and the knobs work as before. Holding Month for 6 s: the menu opens at press-down as it always has; no 78 RPM message, no mode change, no restart.

**Only the Pi can settle**: how long this unit's contacts bounce, and whether 30 ms plus 120 ms is enough.

## 8. Evidence behind the design

Verified:
- **Upstream source, read by the orchestrator** (Raspberry Pi OS Trixie: gpiozero 2.0.1, lgpio 0.2.2): the lgpio factory refuses only a negative bounce. 0.03 becomes a 30,000 microsecond debounce. An edge is reported once the level has been stable that long, so press and release both arrive about 30 ms late, and a contact shorter than 30 ms is not reported. `is_pressed` is a direct read, so the classic handlers that poll it are unaffected.
- **gpiozero 2.0.1 installed in the scratchpad, with its mock pins**, not on the box: an object with `__call__` is refused at assignment (`AttributeError`); `PressGuard(...).pressed` is accepted and gets the button; a prototype `GpioInput` attached to real `Button` and `RotaryEncoder` objects and gave the expected events.
- **A prototype of sections 4 and 5**, run in `/private/tmp/claude-501/s/913862651461/scratchpad` (`proto_input.py`, `try_input.py`): the scripts in S7, S12's table and S17 gave the results written here, as did S4 and S5. After 300 quick presses a hold still fired. It is not the implementation and nobody copies it in.
- On this Mac, in the agent's shell, `Condition.wait(0.05)` took 140 to 202 ms. Not measured on the Pi.
- The repo: `livemusic.py` sets no `when_released` or `when_rotated_clockwise`, and nothing replaces a `when_*` handler after line 1265.

Assumed: the box has those package versions (H1 shows it); the double skip is contact bounce, as the brief says (H1 and H2 show it).

**REPORT item 3, known now**: times count from the reported press, about 30 ms after the finger. `hold`, the bar and `repeat` land on the first tick after their time, so up to one tick late (50 ms or a little more). R6's 150 ms before a press covers about 120 ms before the finger.

## 9. Decisions beyond the brief (for the owner)

| # | Choice | Recommendation and default | Otherwise |
|---|---|---|---|
| B1 | `release: docs/` is wider than the brief's five files. Mason drops a release path that has a space, so `docs/Trixie Setup.md` cannot be named | Accept it. Only the brief's five files may change; the review checks this | Leave that one-line fix out and name four files |
| B2 | Two files outside the brief's Work list become wrong: the docstring of `timemachine/ui/__init__.py` says nothing uses the package, and `agents/IMPLEMENTATION.md:14` names `ui-input` as the next build | Release both: the docstring only, and line 14 plus one change log entry only | Leave two false sentences |
| B3 | `setup_buttons` is shared, so the 30 ms debounce also reaches `m78rpm.py`, `calibrate.py` and `connect_network.py` | Accept it. The brief says every `Button`, and those programs gain the same protection | Not possible without a second code path |
| B4 | The screen changes while a button is held and the hold time passes. The brief covers only the release | The `hold` is still sent, with the old screen's token. Build 5 decides whether to ignore it. No user sees this until then | The model drops the hold itself |
| B5 | What happens if the box refuses `bounce_time` | No fallback code, because the source shows it is accepted. If H1 shows the program not starting, remove the argument from `controls.py` and rely on `PressGuard`, as ruling 9 says | Add a retry without the argument |
| B6 | A knob jitters: forward, back, forward, all within 60 ms. The brief compares each step with the previous step; the spec compares it with the last step it kept | Keep the spec's rule: only the false step back is lost. No user sees this until build 5 | The brief's literal rule: the second forward step is lost too |

**Fact for the card, the Month hold.** The brief's "holding Month for 6 s does nothing" means "only the menu opens", because the menu opens at press-down. In normal use today the hold is already ignored: the menu is open by then, and `button_handler` drops every button while it is. The hold could act only if Month was pressed while the box was still busy with another action. Removing the line closes that rare case. H3 step 8 therefore passes on the old code too; `month_hold_removed` is what proves the removal.

## 10. Out of scope (each absent from the diff)

- Anything that consumes the events: no import of `InputModel` or `GpioInput` outside `input.py` and its tests.
- Drawing the hold bar; R9, R10, R12 and R13.
- Any change to a classic handler, hold time, menu or screen, to `button_handler`, or to `month_button_longpress`.
- The Stop hold and `update.sh`.
- `m78rpm.py`, `calibrate.py`, `connect_network.py`, `bin/`, `config.py`, `setup.py`, `requirements.txt`, `plans/ui-engine/`.
- The `UI` option.
- Other `docs/` files, other lines of the five named ones, and other lines of `agents/IMPLEMENTATION.md`.

## 11. Risks

- **`PressGuard` alone does not cover a release bounce** more than 120 ms after press-down: the contact opens and closes again, which looks like a new press. The 30 ms hardware debounce covers it. The docstring says so.
- **A very quick or light press** under 30 ms is no longer seen at all. That is the purpose of R8, and a finger press is normally longer.
- **The guard hides a real second press** within 120 ms of the first. H1 uses ten separate presses.
- **gpiozero's own hold timer** runs whether or not the guard drops the press. This is the same as today.
- **Start-up**: `livemusic.py` gains one import, standard library only (`import_is_light`).

## 12. Validation plan (second architect dispatch)

- **V1** (agent): run pytest over `test/` with the `no_network` plugin and read the JUnit XML, as in `plans/ui-engine/validation/`. It passes only if every key in section 7 has a passing test in `test/test_ui_input.py`, nothing failed or was skipped, and no network call was tried. Before the build it fails with `V1: no test from test/test_ui_input.py passed`. Its planted pass is `synthetic`: there is no such test file at the base commit, so there is no base output to change.
- **H1, H2, H3** (owner, on the box): section 7. Recorded with `record ui-input H1 pass` or `fail`, and the same for H2 and H3.

</CRITICAL>
