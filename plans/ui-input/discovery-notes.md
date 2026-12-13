# Discovery notes: ui-input

Index. Three reports, saved as returned: `discovery-notes-hardware.md` (controls.py, livemusic.py, gpiozero, lgpio), `discovery-notes-design.md` (SPEC.md section 3 against the brief, `timemachine/ui/`, docs), `discovery-notes-tests.md` (fakes, `ast` helpers, validation pattern).

## Brief claims checked

All claims about the repo hold, with these differences. None changes a requirement.

| Brief | Found |
|---|---|
| `button_handler` is at `livemusic.py:94-118` | It is `:95-120`. `inner` also drops presses while `MENU_ACTIVE` (`:114`). |
| `when_pressed` wiring `livemusic.py:1244-1265` | Eight `when_pressed` lines: 1244, 1247, 1250, 1253, 1256, 1259, 1260, 1261. Line 1264 is the only `m_button.when_held`. The other lines in the range are `when_held` and stay. |
| `bounce_time` "applies to both UIs" | It also reaches `m78rpm.py:932`, `calibrate.py:88` and `connect_network.py:114`, which build the same board. |
| `release: docs/Trixie Setup.md` | Mason 0.26.0 still drops a release path with a space (`hooks/dist/consent-phrase.cjs:253`, pattern `\S+`). Release `docs/` instead. |
| Docs that go stale | More lines go wrong than the brief names: `docs/ARCHITECTURE.md:13` (says the Trixie checkout step is out of date) and `:97` ("not used by the app"); `docs/UI.md:10`, `:20` and `:41-43` ("No existing module imports it", "the first four", "the four modules"); other counts and lists in `docs/CODEMAP.md` (`:6`, `:18`, `:73`, `:79`, `:101`, `:103`). |
| Not in the Work list | `timemachine/ui/__init__.py:8` says "Nothing in the box uses this package yet", which becomes wrong. `test_init_is_docstring_only` (`test/test_ui_engine.py:137-143`) constrains that file. |

## Settled by the orchestrator after the reports

Read in full from upstream source, not from a summary (gpiozero v2.0.1 `pins/lgpio.py` and `input_devices.py`; `joan2937/lg` master `lgGpio.c` and `lgPthAlerts.c`; Raspberry Pi's own trixie package index, arm64).

- **Version.** Raspberry Pi OS Trixie ships `python3-gpiozero 2.0.1-0+rpt1+trixie` and `python3-lgpio 0.2.2-1~rpt1+trixie`. Debian's own 1.6.2 is not what the box gets. What is installed on the box itself was not read.
- **`bounce_time` is accepted.** `_set_bounce` refuses only negative values. 0.03 becomes 30,000 microseconds through `gpio_set_debounce_micros`.
- **It survives the pin being claimed again.** gpiozero sets the bounce, then the edges, then the callback. lg keeps `debounce_us` on the line (`lgGpio.c:1579`), nothing clears it, and each new alert record copies it (`lgPthAlerts.c:683`). This closes risk 5 of the hardware report.
- **What it does.** An edge is reported only after the level has been stable for more than 30 ms, and only if it differs from the last reported level (`lgPthAlerts.c:281-333`). So presses and releases are both cleaned, both arrive about 30 ms late, and a contact shorter than 30 ms is never reported. This differs from gpiozero's own docstring ("ignore changes after the first").
- **`is_pressed` is a raw read** and is not debounced.
- **The guard alone does not cover a release bounce** more than 120 ms after the press went down. With the 30 ms debounce active that case does not reach Python.
- All gpiozero pin callbacks share one lgpio thread. `when_held` runs on gpiozero's own hold thread.
- The knob encoders do not exist until `livemusic.py:1220`.

## Open points for the architect

`discovery-notes-design.md` item 2 lists Q1 to Q22: boundaries, event order, late ticks, two controls down at once, releases with no accepted press, the R6/R7/R8 interplay, and the shape of an undo `turn` (ruling 4 says one detent, ruling 7 says one `turn` with the opposite total).

Test traps: `docs/UI.md` must keep exactly one python code block (`test/test_ui_engine.py:1581-1582`). The fakes accept any keyword and do not enforce gpiozero's callback signature rule. Board construction in a test needs a full `screen_desc`.
