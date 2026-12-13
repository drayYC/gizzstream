# ui-input discovery: HARDWARE AND CLASSIC WIRING (read-only, repo at main e663b6e)

Method: I read the repo directly. External facts come from fetched upstream sources (URLs listed at the end). The fetch tool summarises pages with a small model, so I quote the code excerpts it returned and mark anything it could not show. Where I only have a summary, I say so.

## Brief claims checked

| # | Claim in brief | Verdict | Evidence |
|---|---|---|---|
| 1 | `setup_buttons` at `controls.py:422-431`, no `bounce_time`, Day `hold_time=0.3`, Year `0.5`, Select `hold_time=2, hold_repeat=True` | holds | `controls.py:422` `def setup_buttons`, `:424` `retry_call(Button, config.day_pins[2], hold_time=0.3, hold_repeat=False)`, `:425` `hold_time=0.5`, `:430` `hold_time=2, hold_repeat=True`, last Button at `:431`. Month, Rewind, FFwd, Play/Pause and Stop pass only the pin, so they use gpiozero's default `hold_time=1`. |
| 2 | `setup_knobs` at `controls.py:396-420` | holds | `:396` def, `:420` closing paren of the Year encoder. It returns early when `mdy_bounds is None` (`:397-398`). |
| 3 | Pin factory on the Pi is lgpio (`docs/Trixie Setup.md:13`) | holds, but weak | `Trixie Setup.md:13` says "gpiozero uses lgpio". `:48` installs `python3-lgpio python3-gpiozero` from apt. See item 4 on the gpiozero version, which is not established. |
| 4 | `livemusic.py:94-118` `button_handler`; each callback starts its own thread that waits on `free_event` | differs (line numbers only) | `button_handler` is `livemusic.py:95-120`. `:94` is blank. The docstring is `:96-101`, `run` is `:103-111`, `inner` is `:113-117` and `return inner` is `:120`. The mechanism holds: `:117` `threading.Thread(target=run,...).start()`, and `run` does `free_event.wait()` then `clear()` (`:104-105`). |
| 5 | `ffwd_button` / `rewind_button` at `livemusic.py:461-500` sleep `_hold_time` and act if no longer pressed | holds | `rewind_button` def `:461` (decorator `:460`), `ffwd_button_longpress` ends `:500`. Rewind has `sleep(button._hold_time)` at `:464` and `if button.is_pressed: return` at `:465`. FFwd has the same at `:485-486`. |
| 6 | Callbacks wired at module level `livemusic.py:1240-1265` as `TMB.<button>.when_pressed = lambda button: ...` | holds | Knobs `:1240-1242`, buttons `:1244-1265`. |
| 7 | Month hold wiring at `livemusic.py:1264` | holds | `:1264` `TMB.m_button.when_held = lambda button: month_button_longpress(button, state)`. The def `month_button_longpress` stays at `:513-533`. |
| 8 | `test/conftest.py` `FakeButton` and `FakeRotaryEncoder` record constructor arguments | holds | `conftest.py:43-47` `FakePin` stores `self.args` and `self.kwargs`. `:61` `FakeButton(FakePin)` has an empty body. `:65-70` `FakeRotaryEncoder` adds `steps = 0`. The fakes are installed at `:124`. The fakes have no `hold_time`, `_hold_time`, `is_pressed` or `is_held`. |
| 9 | `livemusic.py` cannot be imported by tests; tests lift single functions with `ast` (`ARCHITECTURE.md:110`) | holds | `ARCHITECTURE.md:110`. `test/test_sonos_buttons.py:6,53,62` replaces `button_handler` with `lambda func: func` and uses a `SimpleNamespace(_hold_time=0.2, is_pressed=False, is_held=False)`. |
| 10 | `timemachine/ui/` exists after build 1; `__init__.py` imports nothing | not checked | Outside my area. |
| 11 | Doc lines go stale: `ARCHITECTURE.md:123`, `CONTEXT.md:18` and `:53`, `CODEMAP.md:37`, `UI.md` "Nothing in the box uses it yet", Layout row `input.py` = "not yet" | holds | `ARCHITECTURE.md:123` (Two long presses trap), `CONTEXT.md:18` and `:53`, `CODEMAP.md:37` ("not used by the app yet"), `UI.md:8` and `UI.md:29` (`input.py` ... "not yet"). |
| 12 | `Trixie Setup.md:60` says `git checkout trixie` | holds | `docs/Trixie Setup.md:60`. |
| 13 | `bounce_time` in `setup_buttons` reaches "both UIs" | holds, and it reaches more | `Time_Machine_Board.__init__` calls `setup_buttons` (`controls.py:393`). Callers: `livemusic.py:1121`, `m78rpm.py:932`, `calibrate.py:88`, `connect_network.py:114`. `serve_options` does not build a board. `testcontrols.py:58-60` builds its own `Button`s (hold_time 2, 5, 1) and is not affected. |
| 14 | Double skip: a bounce gives two `when_pressed` callbacks and each calls `player.next()` / `prev()` | holds, with nuance | See item 3. |

## Item 1: controls.py and every other touch of Button and RotaryEncoder

`Time_Machine_Board` is `controls.py:385`. `__init__` (`:388-394`) runs `setup_events`, `clear_events`, `setup_knobs(mdy_bounds)`, `setup_buttons()`, `setup_screen`.

`setup_buttons`, `controls.py:422-431`:
```
self.m_button = retry_call(Button, config.month_pins[2])
self.d_button = retry_call(Button, config.day_pins[2], hold_time=0.3, hold_repeat=False)
self.y_button = retry_call(Button, config.year_pins[2], hold_time=0.5)
self.rewind = retry_call(Button, config.rewind_pin)
self.ffwd = retry_call(Button, config.ffwd_pin)
self.play_pause = retry_call(Button, config.play_pause_pin)
self.select = retry_call(Button, config.select_pin, hold_time=2, hold_repeat=True)
self.stop = retry_call(Button, config.stop_pin)
```
- Attribute names the adapter will meet: `m_button`, `d_button`, `y_button`, `rewind`, `ffwd`, `play_pause`, `select`, `stop`.
- Eight `Button`s, so `bounce_time=0.03` goes on eight calls.
- `retry_call` is defined in `controls.py`. The fakes record kwargs, so `FakeButton.kwargs["bounce_time"]` is readable.

`setup_knobs`, `controls.py:396-420`: three `RotaryEncoder`s.
- `RotaryEncoder(config.month_pins[knob_sense & 1], config.month_pins[~knob_sense & 1], max_steps=0, threshold_steps=mdy_bounds[0])`.
- Day uses `(knob_sense >> 1) & 1` and Year uses `(knob_sense >> 2) & 1`, built the same way.
- No `bounce_time`, `wrap` or `pull_up` is passed, so the gpiozero defaults apply.
- `knob_sense` comes from `~/.knob_sense` via `get_knob_sense` (`:507-519`, default 0). It swaps pins A and B, so clockwise already follows that file.
- `livemusic.py:1121` builds the board with `mdy_bounds=None`, which returns early, so no encoders exist yet. It builds them later at `livemusic.py:1220`: `TMB.setup_knobs(mdy_bounds=[(1, 12), (1, 31), (0, num_years)])`. A `GpioInput` must attach after `:1220`, or `TMB.m/d/y` do not exist.
- `controls.py:471-505` `twist_knob` and `decade_knob` read `knob.is_active`, `knob.steps`, `knob.threshold_steps` and write `knob.steps`.

Other users of the objects (all grepped):
- `livemusic.py:1127` `TMB.rewind.is_pressed` and `:1130` `TMB.stop.is_pressed`: start-up probes, raw reads.
- `livemusic.py:945-946` (menu): `if TMB.select.is_pressed: while TMB.select.is_pressed: sleep(0.01)`.
- Handlers, listed in item 2.
- `m78rpm.py:932` builds the board and `:978-999` wires the same lambdas and handlers. It is unmaintained, but it gets `bounce_time` from `setup_buttons`.
- `calibrate.py:88-105` and `connect_network.py:114-131` build the board with `mdy_bounds=[(0, 9), ...]` and wire `lambda x: TMB.rewind_button(x)` and the like. Those methods exist at `controls.py:521-556`. `calibrate.py:93` and `connect_network.py:119` also set `rewind.when_held`.
- `testcontrols.py:45-77` is a manual script that builds its own buttons and encoders.

## Item 2: livemusic.py handlers and wiring

All assignments (`livemusic.py:1240-1265`). No `when_released` and no `when_rotated_clockwise` / `_counter_clockwise` exists anywhere in the package.
```
1240 TMB.m.when_rotated = lambda x: twist_knob(TMB.m, "month", date_reader)
1241 TMB.d.when_rotated = lambda x: twist_knob(TMB.d, "day", date_reader)
1242 TMB.y.when_rotated = lambda x: twist_knob(TMB.y, "year", date_reader)
1244 TMB.play_pause.when_pressed = lambda button: play_pause_button(button, state)
1245 TMB.play_pause.when_held    = lambda button: play_pause_button_longpress(button, state)
1247 TMB.select.when_pressed     = lambda button: select_button(button, state)
1248 TMB.select.when_held        = lambda button: select_button_longpress(button, state)
1250 TMB.ffwd.when_pressed       = lambda button: ffwd_button(button, state)
1251 TMB.ffwd.when_held          = lambda button: ffwd_button_longpress(button, state)
1253 TMB.rewind.when_pressed     = lambda button: rewind_button(button, state)
1254 TMB.rewind.when_held        = lambda button: rewind_button_longpress(button, state)
1256 TMB.stop.when_pressed       = lambda button: stop_button(button, state)
1257 TMB.stop.when_held          = lambda button: stop_button_longpress(button, state)
1259 TMB.m_button.when_pressed   = lambda button: month_button(button, state)
1260 TMB.d_button.when_pressed   = lambda button: day_button(button, state)
1261 TMB.y_button.when_pressed   = lambda button: year_button(button, state)
1263 TMB.d_button.when_held      = lambda button: day_button_longpress(button, state)
1264 TMB.m_button.when_held      = lambda button: month_button_longpress(button, state)
1265 TMB.y_button.when_held      = lambda button: year_button_longpress(button, state)
```
- That is eight `when_pressed` lines: `:1244, 1247, 1250, 1253, 1256, 1259, 1260, 1261`.
- The brief's range `:1244-1265` includes the `when_held` lines. Only the eight above are `when_pressed`.
- The only `m_button.when_held` assignment is `:1264`.
- Nothing rewires callbacks later. The month menu (`:1018-1109`) does not touch `when_*`.
- One handler call bypasses the lambdas: `livemusic.py:1200` `select_button(TMB.select, state)`, inside `on_track_event` when `playlist-pos` is `None` (the show ended). A guard on the `when_pressed` lambdas does not see it.
- Imports at the top are `livemusic.py:18-37` (`from time import sleep` at `:30`, `from timemachine import Archivary, config, controls, GD, sonos` at `:37`). That is where an `input` import would go.

`button_handler` (`:95-120`):
- `inner` returns at once if `MENU_ACTIVE` (`:114`). Otherwise it starts a daemon thread running `run`, which waits on `free_event`, clears it, calls the handler, and sets it in `finally`.
- Two presses therefore run one after the other, and the second starts only after the first returns.

How each handler reads the button after the press, and whether a 120 ms same-button guard on `when_pressed` changes it. All decorated `@button_handler` unless noted.

| Handler | Lines | After the press | Effect of a 120 ms guard on `when_pressed` |
|---|---|---|---|
| `select_button` | `:301-321` | `sleep(button._hold_time * 1.01)` = 2.02 s, then `if button.is_pressed or button.is_held: return`. Also returns early when `MENU_ACTIVE` or inside `MENU_SUPPRESS_UNTIL`. | A dropped bounce removes a duplicate select, which is harmless. It does not touch the Select hold. |
| `select_button_longpress` | `:324-356` | `while button.is_held:` loop that cycles tapes, with `sleep(4)` or `sleep(0.25)`, and `if not button.is_held: break`. | None. `when_held` is not guarded. Select has `hold_repeat=True`, so gpiozero fires `when_held` every 2 s while held. Observation, unrun: each extra fire queues on `free_event`. After release it runs with `itape = -1`, skips the loop and selects `tapes[-1]` (`:350-355`). This can only happen on a hold of 4 s or more. It is not caused by this build. |
| `play_pause_button` | `:359-389` | Reads no button state and does not sleep. It reads `PLAY_STATE` and branches. `player.play()` blocks (`:378`, `:387`). | This is where the guard changes behaviour. Each accepted press toggles play and pause, so a bounced second press undoes the first. |
| `play_pause_button_longpress` | `:392-418` | None. Default `hold_time` 1. | None. |
| `stop_button` | `:421-435` | None. | A bounce is mostly harmless (it returns when already stopped). |
| `stop_button_longpress` | `:438-457` | `sleep(5)`, then `if button.is_held:` (the update service). | None. The brief hands the Stop hold to the `updater` build. |
| `rewind_button` | `:460-471` | `current = state.get_current()` first, then `sleep(button._hold_time)` (1.0 s), then `if button.is_pressed: return`. | Fixes the double skip when the bounce is within 120 ms of the first accepted press. |
| `rewind_button_longpress` | `:474-478` | `while button.is_held: state.player.fseek(-15)`. | None. |
| `ffwd_button` | `:481-493` | Same pattern. `:485` `sleep(button._hold_time)`, `:486` `if button.is_pressed: return`. | Same as rewind. |
| `ffwd_button_longpress` | `:496-500` | `while button.is_held: state.player.fseek(30)`. | None. |
| `month_button` | `:503-510` | None. Sets `MENU_ACTIVE = True` and starts the `run_month_menu` thread. | A bounce is already handled by `if MENU_ACTIVE: return` at `:506`. |
| `month_button_longpress` | `:513-533` | `sleep(5)`, then `if button.is_held:` (switch to 78 rpm). | Wiring at `:1264` is to be removed. The def stays. |
| `day_button` | `:536-543` | `sleep(button._hold_time * 1.01)` (0.303 s), then `if button.is_pressed or button.is_held: return`. | Dedupes. |
| `day_button_longpress` | `:546-548` | NOT decorated. Runs `TMB.scr.sleep()` straight from gpiozero's hold thread. | None. |
| `year_button` | `:551-577` | `sleep(button._hold_time)` (0.5 s), then `if button.is_pressed: return`. | Dedupes. |
| `year_button_longpress` | `:580-587` | `sleep(button._hold_time)`, then `if not button.is_held: return`, then `sleep(2 * button._hold_time)`. | None. |
| `twist_knob` (not a button handler) | `:215-230` | Runs directly on the callback thread. It checks `MENU_ACTIVE`, then `TMB.twist_knob` and `stagedate_event.set()`. | The brief does not guard the knobs in the classic UI. |

The menu reads Select itself, so `PressGuard` cannot affect it: `_select_with_year_knob` polls `TMB.select.is_pressed` every 10 ms (`:945-948`). That is a raw level read. It is not debounced by `bounce_time`, because `lgGpioRead` does not use the debounce setting (item 4). While the menu is open, `inner` drops every `when_pressed` through `MENU_ACTIVE` (`:114`), so the guard sees presses that do nothing.

A related existing quirk, unchanged by this build: a contact bounce on the Select release inside the menu can make the polling loop return early and then see `is_pressed` again.

When the menu closes, `MENU_SUPPRESS_UNTIL = now + 0.5 s` (`:1104`) makes `select_button` return for 0.5 s.

A press that was dropped by the guard still arms gpiozero's own hold timer, so the `when_held` timing is unchanged.

## Item 3: double-skip path end to end

**FFwd, confirmed.** Press at t0, release 4 ms later, press again 2 ms later.
1. Without `bounce_time`, gpiozero reports the state change each time. `when_pressed` fires on press 1 and again on press 2 (`DigitalInputDevice._pin_changed` leads to `_fire_events`, which calls the handler only when the active state changes).
2. Each fire runs the lambda at `livemusic.py:1250` and then `ffwd_button` (the `inner` wrapper) on the single callback thread. `inner` starts thread 1 and thread 2 and returns at once, because `MENU_ACTIVE` is false (`:114`).
3. Thread 1 takes `free_event` (`:104-105`). `ffwd_button` reads `current`, then `sleep(1.0)` (`:485`). `is_pressed` is false, so it runs `player.next()` (`:488-489`).
4. Thread 2 is blocked in `free_event.wait()`. After thread 1 finishes (`free_event.set()` at `:111`), it runs the same function: a fresh `get_current`, `sleep(1.0)`, `is_pressed` false, `player.next()` again. That is the second skip.
5. Rewind is identical (`:461-471`). It also has a track-0 branch that calls `stop()`, `play()` and then `prev()` at `:467-471`.

Nuance: a bounce on release also gives this. Sequence: press, release, bounce (re-press), release. The second `when_pressed` arrives within about tens of ms. Thread 2 waits for thread 1's sleep, then runs its own sleep, finds the button released and skips again. So it can come from either contact edge. The 120 ms guard counts from the previous accepted press. A release bounce that comes more than 120 ms after the first press (a press held about 0.2 s, say) would not be caught by the guard. The 30 ms `bounce_time` would catch it if lgpio accepts it. This is a risk to the brief's "software guard alone must cover it" fallback.

**Play/Pause on Sonos (H2), consistent with the brief, not reproduced.**
- `play_pause_button` from `READY` or `ENDED` with a tape loaded sets `current["PLAY_STATE"] = PLAYING` locally (`:385`) and then calls blocking `state.player.play()` (`:387`). `state.set(current)` runs only after `play()` returns (`:388`).
- On Sonos, `play()` is `_command("play", ...)` (`sonos.py:758-760`). `_play` can go through `_reload_and_start` (`sonos.py:762-775`). That is a network operation and could take seconds. The brief's 13 s is plausible, but I cannot measure it.
- A bounced second press queues a thread on `free_event`. When it runs, `get_current` reads config `PLAY_STATE`, now `PLAYING`. It takes the `PLAYING` branch (`:367-371`) and calls `state.player.pause()`.
- So the second press pauses the show after `play()` returns. This is an inference from reading the code. The brief's own account matches it.
- The Sonos observer `follow_play_state` (`sonos.py:900-917`) returns early while `busy`. It does not change this.

## Item 4: gpiozero and lgpio facts

**Version**
- `requirements.txt:15` is `gpiozero` (unpinned). `setup.py:36` is unpinned.
- `requirements.lock.txt:24` pins `gpiozero==2.0`, but that lock file is the stale upstream one (`ARCHITECTURE.md:122`, and `RPi.GPIO==0.7.1` at `:52`).
- On the box, `docs/Trixie Setup.md:48-53` installs `python3-gpiozero` and `python3-lgpio` from apt and builds the venv with `--system-site-packages`.
- Not established: which gpiozero version the Pi runs. `packages.debian.org/trixie/python3-gpiozero` (fetched) lists 1.6.2-1 for Debian trixie. Debian sid has 2.0.1-0.1. `LGPIOFactory` first appeared in gpiozero 2.0. I could not read Raspberry Pi's own apt archive (HTTP 403), so I cannot say whether Raspberry Pi OS Trixie ships its own 2.0.x.
- The `button_handler` docstring (`livemusic.py:98`) and the brief both say lgpio. The owner should confirm with `python3 -c "import gpiozero; print(gpiozero.__version__); from gpiozero import Device, LED; LED(4); print(Device.pin_factory)"` (or any free pin).
- If the box actually used the `RPi.GPIO` shim (`rpi-lgpio`) under gpiozero 1.6.2, `bounce_time` would take another path. I did not check that path.

**`Button(bounce_time=0.03)` with `LGPIOFactory`** (`gpiozero/pins/lgpio.py`, gpiozero main)
```
def _set_bounce(self, value):
    if value is None: value = 0
    elif value < 0: raise PinInvalidBounce('bounce must be 0 or greater')
    value = int(value * 1000000)
    lgpio.gpio_set_debounce_micros(self.factory._handle, self._number, value)
    self._bounce = value
```
- The unit is seconds in and microseconds out, so 0.03 becomes 30000 µs. There is no refusal other than a negative value. Errors from lgpio itself are not handled in that code.
- `DigitalInputDevice.__init__` sets `self.pin.bounce = bounce_time` unconditionally, even when it is `None` (`input_devices.py`). Then it sets `edges = 'both'` and `when_changed = self._pin_changed`.
- The lgpio code claims the pin as an alert in `_enable_event_detect` and registers `lgpio.callback(handle, pin, edges, self._call_when_changed)`.
- `_call_when_changed` converts the lg timestamp from ns to seconds: `ticks / 1000000000`.
- Because `_get_bounce` tests truthiness, a stored 0 reads back as `None`. Reading `pin.bounce` back would not prove the debounce is active.

**Debounce semantics (lg library)**
- Docs (`py_lgpio.html`, `lgpio.html`): "This only affects alerts." "An alert will only be issued if the edge has been stable for at least debounce microseconds." "Level changes will be timestamped debounce microseconds after the actual level change."
- Implementation (`lgPthAlerts.c`, function `xDebWatEvt`, as returned by the fetch tool): each new edge overwrites the pending one (`last_evt_ts = ts; last_evt_lv = ...; debounced = 0`) and restarts the window. When a gap longer than `debounce_nanos` has passed with no new edge, the edge is reported if the level differs from the last reported level. The report timestamp is `last_evt_ts + debounce_nanos`.
- In `LG_BOTH_EDGES` mode a report is made only if `last_rpt_lv != last_evt_lv`. The tool also showed a second call, `xDebWatEvt(p, nowGT-50000, &count, NULL)`, that flushes a pending edge once it has been stable long enough.
- Worked through for the brief's scenario (press at 0, release at 4 ms, press at 6 ms, release at 86 ms, 30 ms debounce). The tool reported: one press at 36 ms, one release at 116 ms, and nothing for the 4 ms and 2 ms glitches. So `when_pressed` fires once, about 30 ms after the second contact.
- Short presses: a press shorter than 30 ms is overwritten by its own release before it is reported. Since the reported level then equals the last reported level, nothing is emitted. Neither `when_pressed` nor `when_released` fires. The press is lost, not delayed.
- A real press is reported about 30 ms late, and its release also about 30 ms late. Latency beyond 30 ms depends on how often the alert thread wakes. I could not read that polling interval, so it is unmeasured.
- `lgGpioRead` (`lgGpio.c`) does not reference the debounce value. It reads the line through an ioctl. So `button.is_pressed` and `is_held` use a raw, undebounced level. Between a physical press and the reported edge, `is_pressed` can already be true while `when_pressed` has not fired. This also means the menu's `is_pressed` polling and the handlers' post-sleep checks see raw bounce.
- gpiozero's own docs describe `bounce_time` as "ignore further changes after the first change". With lgpio, `LGPIOFactory` does not do that. It delegates to lg's "stable for" rule, which delays and drops short edges. Do not assume the gpiozero docstring semantics on the box.

**Effect on `when_held` and hold timing**
- `HoldThread` starts when `_fire_activated` runs (`mixins.py`: `HoldMixin._fire_activated` sets `self._hold_thread.holding`). It then waits `parent._inactive_event.wait(parent.hold_time)`. If the wait times out while active, it sets `_held_from` and calls `when_held`.
- So the hold clock starts at the reported press (about 30 ms after the physical contact), not at the physical edge. Holds fire about 30 ms later than today. `is_held` becomes true only after `hold_time`.
- Nothing in the code refuses or changes this, but I did not run it.

**Which thread callbacks run on**
- lg has one global alert thread (`lgPthAlertStart` creates it once). It calls each registered callback, so all `Button` and `RotaryEncoder` pin callbacks (`when_pressed`, `when_released`, `when_rotated*`) run on that one thread. This matches `docs/ASSUMPTIONS.md:35` and `ARCHITECTURE.md:36`. Blocking there freezes everything.
- `when_held` does not run there. It runs on gpiozero's own `HoldThread` (`mixins.py`). That is why the undecorated `day_button_longpress` (`livemusic.py:546`) runs off the callback thread.
- Not verified by running it. I could not read the Python `lgpio` wrapper source, so I rely on the C code and on the repo's assumption.

## Item 5: gpiozero facts for the adapter

**Callback signatures** (`mixins.py`, `EventsMixin._wrap_callback`, as returned by the fetch tool):
- It raises `BadEventHandler('value must be None or a callable')` for a non-callable.
- It unwraps `functools.partial` in a loop, collecting the partial's args.
- It returns builtins unchanged (`inspect.isbuiltin`).
- It tries `inspect.getcallargs(wrapped_fn, *args)`. If that binds with no extra argument, the callable is used as is and gets no argument.
- If that raises `TypeError`, it tries binding with `(instance,)`. If that works, it wraps with `@wraps(fn)` as `return fn(instance)`, so the device is passed in.
- If both fail it raises `BadEventHandler('value must be a callable which accepts up to one mandatory parameter')`.
- The check runs when the handler is assigned, not when it fires.
- gpiozero docs (`migrating_from_rpigpio.rst`, via Context7): "The callback functions don't have to take any arguments, but if they take one, the button object is passed in."
- Consequences:
  - Plain functions, bound methods, lambdas and closures work. A callable with zero mandatory parameters gets no argument. One with exactly one mandatory parameter gets the device.
  - A parameter with a default (`lambda b=None: ...`) is a zero-mandatory callable, so it is called with no argument and `b` stays `None`. For the adapter, use a closure per control so the control name is bound at wiring time and no device argument is needed.
  - `functools.partial` works, but its pre-bound arguments are counted in the binding check. Binding is checked with `getcallargs`, so a callable object with `__call__` is untested here.
- `RotaryEncoder` callbacks go through the same mixin. The repo uses `lambda x: ...` today (`livemusic.py:1240-1242`).

**Strong or weak references**
- Handlers set on the device (`when_pressed`, `when_held`, `when_rotated*`) are stored strongly in the `event` descriptor's `handlers` dict, keyed by `id(instance)`. They live until the device is closed. This comes from the tool's summary of the code, medium confidence.
- At pin level, `pins/pi.py` stores `when_changed` as a `WeakMethod` for bound methods and a plain `ref` otherwise, and clears itself if the target dies. gpiozero itself uses a bound method of the device there, so the device must stay referenced. In the app `TMB` is a module global, so it stays alive.
- An adapter that sets handlers through the device properties gets strong references. The adapter object must still be kept alive if the closures point at it, or hold the closures itself.

**`RotaryEncoder` and "one detent is one turn"** (`input_devices.py`)
- `RotaryEncoder(a, b, *, bounce_time=None, max_steps=16, threshold_steps=(0, 0), wrap=False, pin_factory=None)`.
- It builds two pull-up `InputDevice`s, sets both to `edges='both'`, and attaches `_a_changed` and `_b_changed`.
- A state machine (`TRANSITIONS`) needs a full Gray-code cycle (0, 2, 3, 1 clockwise; 0, 1, 3, 2 counter-clockwise). A `+1` is emitted only from state `cw3` on reading 0, and a `-1` only from `ccw3`.
- It fires `when_rotated_clockwise` (or `_counter_clockwise`) first, then `when_rotated`, then the activation events. Once a direction is entered, it must return to idle before reversing. The source comment says this works with jittery encoders without debouncing.
- Repo settings: `max_steps=0`. With 0, `steps` is never clamped and grows without limit, and `value` is 0. Because `wrap` is `False` and `max_steps` is 0, the encoder never wraps. `threshold_steps` only affects `is_active`, not the count.
- So one `when_rotated_*` call is one gpiozero step. Whether that equals one physical click depends on how many Gray cycles the hardware gives per detent. gpiozero cannot know. `plans/ui-engine/design/SPEC.md:161` says "Expect an occasional missed or reversed step. Pressing a knob can also turn it one detent." Not verifiable without hardware (H3).
- The brief's 60 ms reverse filter (R7) and 150 ms press guard (R6) sit on top of this, and gpiozero has no matching behaviour.
- The classic wiring uses `when_rotated` (any direction) plus `TMB.y.steps` and similar reads. `GpioInput` would add `when_rotated_clockwise` and `_counter_clockwise`. It should not share the same encoders' `steps` bookkeeping without checking `twist_knob`, which edits `knob.steps`.

## Risks and open questions

1. **gpiozero version on the box is unknown.** Debian trixie lists 1.6.2-1, and `LGPIOFactory` is 2.0 or later. Ask the owner for the version and `Device.pin_factory` before REPORT says "lgpio accepted `bounce_time`". The check the brief wants (item 2 of REPORT) cannot be done from here. A readback of `pin.bounce` is weak proof (0 reads back as `None`). Better proof is a short script on the box that logs `when_pressed` times for a deliberate contact bounce.
2. **Debounce costs about 30 ms of latency and drops presses shorter than 30 ms.** R1 and R8 should account for this. A press the model sees is never earlier than about 30 ms after contact, so any timing in section 3 measured from `press` is shifted by that. The model's 0.25 s and 0.7 s are measured from the reported press, so they are not exact against the finger. That belongs in REPORT item 3.
3. **The 120 ms software guard measures press to press.** A release bounce more than 120 ms after the first accepted press is not caught by the guard. If lgpio refuses or ignores `bounce_time`, the guard alone leaves that case open.
4. **`is_pressed` and `is_held` are raw reads.** After `bounce_time` is added, handler checks like `sleep(_hold_time); if button.is_pressed` are unchanged, and a bounce right at that instant can still mislead them. The menu loop has the same exposure.
5. **A debounce set before the alert claim is stored per line in lg (`lgGpioCreateAlertRec` copies `state->debounce_us`).** The tool's summary says the debounce value reaches the alert record, but I could not read the claim code. gpiozero sets bounce before `edges` and `when_changed`, and its `_set_edges` setter temporarily clears `when_changed`, which re-claims the line (`gpio_claim_input`). I could not confirm the debounce survives that. This is the main reason to test on hardware.
6. **The `lgPthAlerts.c` excerpt came through a summarising fetch tool.** Re-read `xDebWatEvt` directly (`https://raw.githubusercontent.com/joan2937/lg/master/lgPthAlerts.c`) before the REPORT states debounce behaviour as fact.
7. `select_button_longpress` with `hold_repeat=True` can run extra times after release (item 2). Pre-existing, outside scope, but the Select hold stays classic.
8. Wiring only after `:1220`: `TMB.m/d/y` do not exist before then. `GpioInput` must also tolerate being built with `mdy_bounds=None`, where the encoders are missing.
9. `FakeButton` has no `when_pressed` etc. as real properties. They are plain attributes, so a test reads back whatever the adapter assigned. Calling the callbacks directly works. Nothing in the fakes checks the one-argument or zero-argument rule that gpiozero enforces at assignment. A test of `GpioInput` would not catch a `BadEventHandler`.
10. `test_sonos_buttons.py` lifts handlers with `ast` and substitutes `button_handler`. Changing `livemusic.py:1244-1265` to go through `PressGuard` is checked with `ast` as the brief says, not by import.
11. The hardware H1 to H3 checks cannot be done here. `play_pause_button` double press (H2) and the double skip (H1) are inferred from code, not reproduced.

## Verified facts vs assumptions

Verified by reading the repo: every `file:line` above, the handler bodies, the wiring, the double-skip trace, the fake classes, and that no code here uses `when_released`, `when_rotated_clockwise` or `_counter_clockwise`.

Verified from upstream source (via fetch tool summaries): the `_set_bounce` body, the `_wrap_callback` logic, the debounce algorithm in lg, the single alert thread, `lgGpioRead` ignoring debounce, `HoldThread` timing, and the `RotaryEncoder` state machine.

Assumptions or unverified: the gpiozero version on the box; that the debounce survives `_set_edges` re-claiming; the alert thread's wake-up interval; the strong-reference detail; whether this hardware gives one Gray cycle per detent; the 13 s `play()` timing on Sonos.

## Sources

- gpiozero lgpio pin: https://raw.githubusercontent.com/gpiozero/gpiozero/main/gpiozero/pins/lgpio.py
- gpiozero pin base (`when_changed`, weak refs): https://raw.githubusercontent.com/gpiozero/gpiozero/main/gpiozero/pins/pi.py
- gpiozero mixins (`_wrap_callback`, `HoldMixin`, `HoldThread`): https://raw.githubusercontent.com/gpiozero/gpiozero/main/gpiozero/mixins.py
- gpiozero input devices (`Button`, `DigitalInputDevice`, `RotaryEncoder`): https://raw.githubusercontent.com/gpiozero/gpiozero/main/gpiozero/input_devices.py
- gpiozero devices (`_read`, `value`, `is_active`): https://raw.githubusercontent.com/gpiozero/gpiozero/main/gpiozero/devices.py
- gpiozero callback docs (Context7 `/gpiozero/gpiozero`, `migrating_from_rpigpio.rst`): https://github.com/gpiozero/gpiozero/blob/main/docs/migrating_from_rpigpio.rst
- lg debounce algorithm: https://raw.githubusercontent.com/joan2937/lg/master/lgPthAlerts.c
- lg gpio code (`lgGpioSetDebounce`, `lgGpioRead`): https://raw.githubusercontent.com/joan2937/lg/master/lgGpio.c
- lg docs: http://abyz.me.uk/lg/py_lgpio.html and http://abyz.me.uk/lg/lgpio.html
- Debian trixie package page (python3-gpiozero 1.6.2-1): https://packages.debian.org/trixie/python3-gpiozero
- Debian sid / tracker (2.0.1-0.1): https://tracker.debian.org/pkg/gpiozero

Repo files cited (absolute):
- /Users/drayensor/dev/gizzstream/timemachine/controls.py
- /Users/drayensor/dev/gizzstream/timemachine/livemusic.py
- /Users/drayensor/dev/gizzstream/timemachine/sonos.py
- /Users/drayensor/dev/gizzstream/timemachine/m78rpm.py
- /Users/drayensor/dev/gizzstream/timemachine/calibrate.py
- /Users/drayensor/dev/gizzstream/timemachine/connect_network.py
- /Users/drayensor/dev/gizzstream/timemachine/testcontrols.py
- /Users/drayensor/dev/gizzstream/test/conftest.py
- /Users/drayensor/dev/gizzstream/test/test_sonos_buttons.py
- /Users/drayensor/dev/gizzstream/docs/Trixie Setup.md
- /Users/drayensor/dev/gizzstream/docs/ASSUMPTIONS.md
- /Users/drayensor/dev/gizzstream/plans/ui-engine/design/SPEC.md
