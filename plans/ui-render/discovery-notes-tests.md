# Discovery: ui-render, tests, validation plan, tools, docs (read-only)

## Brief claims checked

Claims in my area, against the repo now (main, `?? plans/ui-render/` only). I ran no code.

| Claim | Verdict | Evidence |
|---|---|---|
| `test/conftest.py` `FakeST7735R` records `image()` calls and has no `_block` | holds | `/Users/drayensor/dev/gizzstream/test/conftest.py:23-40`. Only `image()` exists. |
| `tools/pi_bench.py:30` `PANEL_BOX = (0, 0, 127, 159)`, whole panel, no psychedelic offset | holds | `pi_bench.py:30`. It builds the display with no `x_offset`/`y_offset` (`:127-137`). |
| pi_bench pushes with `disp._block(0, 0, 127, 159, data)` and `data = viz.to_panel_bytes(...)` | holds | `pi_bench.py:156` and `:171`. The call is `disp._block(*PANEL_BOX, ...)`. |
| `controls.screen.__init__` is at `controls.py:778-850` and builds the ST7735R as described | holds | The class starts at `:778` and `update_now`/`sleeping` end it at `:848-849`. `rotation_angle` is at `:796` and the `st7735.ST7735R(...)` call at `:797-809`. It passes `cs=None`, `dc=D24`, `rst=D25`, `baudrate=40000000`, `width=128+x_offset`, `height=160+y_offset`, `x_offset`, `y_offset` and `bgr`. |
| `__set_psychedelic_row` / `__set_bgr` at `:851-880` | holds | `:851-864` and `:866-881`. |
| Backlight is `LED(config.screen_led_pin, initial_value=True)`, GPIO19 at `config.py:55` | holds | `controls.py:811`. `config.py:55` is `screen_led_pin = 19`. |
| `sleep`/`wake` at `:900` and `:909` | holds, off by a line | `def sleep` is at `:899` with `led.off()` at `:900`. `def wake_up` is at `:906` with `led.on()` at `:909`. |
| `_getfontsize` at `controls.py:563` | holds | `:563`. |
| Updater lines `369/395/431/528` (`sudo systemctl restart [--no-block]`) and the `follow_update` start | holds | `updater.py:369`, `:395`, `:431`, `:528`. The start command `["sudo","systemctl","start","--no-block","gizzstream-update"]` is at `:758`. |
| Tests currently cover the install script | holds, and matters (see item 4) | `test/test_updater.py:2398-2500` |
| `FakeST7735R` "records `image()` calls; no `_block`" implies the harness display has no `_block` | holds | An existing test depends on this (see item 1). |
| `tools/pi_bench.py` and `tools/render_screens.py` exist | holds | Both are in `tools/`. |
| Release list covers `docs/Trixie Setup.md`, `docs/UI.md`, `test/` | holds | `BRIEF.md:156-158`. |
| `docs/CODEMAP.md` and `docs/ARCHITECTURE.md` are in the release list | differs, they are not | See item 5. |
| "The ui-screens test review left three gaps" | holds | `plans/ui-screens/review-findings-tests.md:7-9` and `REPORT.md:35-40`. |
| Venv for tests: "existing harness" | holds | The validation script hard-codes `~/.venvs/gizzstream/bin/python`. |

## 1. `test/conftest.py` fakes

**How fakes are installed (`conftest.py:115-131`).**
- `install_fakes()` builds fake modules for `board`, `digitalio`, `adafruit_rgb_display`, `adafruit_rgb_display.st7735`, `gpiozero` and `mpv`.
- It writes them into `sys.modules` unconditionally, so a real library on the Pi never wins.
- `FAKES = install_fakes()` runs at import. `test_harness.py:21` and `test_harness_hooks.py:34` both check this.

**The fakes themselves.**
- `FakeST7735R` (`:23-40`):
  - `__init__(spi, rotation=0, width=128, height=160, **kwargs)` stores `spi`, `rotation`, `width` and `height`.
  - Extra keyword arguments go into `.options`: `cs`, `dc`, `rst`, `baudrate`, `bgr`, `x_offset`, `y_offset`.
  - `instances` is a class-level list. The autouse fixture `_screenshot_of_last_image` (`:179-183`) clears it before each test.
  - `image(im)` appends `im.copy()` to `.images`.
  - There is no `_block`, no `fill`, no `init`.
- `FakePin` (`:43`) is the base; `digitalio.DigitalInOut = FakePin`. It keeps `args` and `kwargs`, and pi_bench's test reads `options["dc"].args == ("D24",)`.
- `FakeLED(FakePin)` (`:49-58`) takes `(pin, initial_value=False, **kw)` and has `is_lit`, `on()` and `off()`.
- `FakeButton` and `FakeRotaryEncoder` are at `:61` and `:65`. `FakeMPV` is at `:73`.
- The fake `gpiozero` module is `_fake_module("gpiozero", LED=FakeLED, Button=FakeButton, RotaryEncoder=FakeRotaryEncoder)` (`:124`).
- **`PWMLED` does not exist.** `from gpiozero import PWMLED` raises `ImportError` under the harness.
- **`board`** is `_fake_module("board", D24="D24", D25="D25", SPI=lambda: "fake-spi")` (`:120`).
  - There is no `D19`. The backlight pin is the integer 19, so that is fine.
  - There is no `board.SCK` and no `board.MOSI`.
- `last_recorded_image()` (`:159-164`) reads `.images[-1]` of the newest display. It is used for the `GIZZ_SCREENSHOTS` screenshots.
- Other autouse fixture: `shell_calls` (`:189-205`) replaces `os.system`. Fixtures `screen`, `encoders`, `archive` follow at `:208-246`.

**What adding a `_block` and a `PWMLED` touches.**
1. `_block(x0, y0, x1, y1, data)` on `FakeST7735R`.
   - Signature: pi_bench calls `_block(*PANEL_BOX, data)`, so it is `(x0, y0, x1, y1, data)` with inclusive corner coordinates. The real adafruit driver signature is the same.
   - It would record the rectangle and bytes, for example `self.blocks.append(((x0,y0,x1,y1), bytes(data)))`.
2. **A conflicting existing test.** `test/test_ui_engine.py:1506-1507` asserts `assert not hasattr(display_class, "_block")  # the harness's display has none`.
   - The test then patches `_block` in with `monkeypatch.setattr(display_class, "_block", block, raising=False)` (`:1522`).
   - It asserts the absence again at `:1563`.
   - If the fake class gains a `_block` method, both asserts fail. The test must change. It is in `test/`, so it is releasable.
   - Alternative: add `_block` to the fake only through a subclass or an opt-in, and leave the class alone. The "image-only" display is useful for the fallback test (`_block` missing). This is a design choice.
3. **That same test also pins pi_bench's behaviour.**
   - It checks pi_bench's constructor arguments: `disp.options["dc"].args == ("D24",)`, `baudrate`, `bgr`, rotation, `(width, height) == (128, 160)`.
   - It checks every push has box `(0,0,127,159)` with `len(data) == 40960`, and `pushes[0][1] == to_panel_bytes(...)`.
   - It checks the last `disp.images[-1]` equals the swirl, so the `stock` path really calls `disp.image()`.
   - Ruling "pi_bench reuses `display.py`'s push" will change what this test sees. The test needs updating, not just adding to.
4. `PWMLED` on the fake gpiozero.
   - A `FakePWMLED` needs `value` as a settable attribute (gpiozero `PWMLED.value` 0..1). It is better if it records every assigned value in a list, for "12 PWM steps".
   - `display.py` must also handle `PWMLED` missing (`ImportError`) or raising on construction. The fake must support both: one with `PWMLED` present and one where the name is deleted. A test can do `monkeypatch.delattr(gpiozero_fake, "PWMLED")`. Today it is absent, so that path is the harness default.
   - Do not hand `PWMLED` and `LED` the same pin in one test process. The classic `controls.screen` makes a `LED(19)` (`controls.py:811`). The fakes do not model pin conflicts, so a test must prove "never a second device on the same pin" itself.
5. `test_harness.py:21-24` and `test_harness_hooks.py:34-39` check `FAKES` and `install_fakes` identity. They do not care about extra attributes.
6. **Child pytest reuse.** `test_harness_hooks.py:30` copies the whole conftest text into a pytester child. Any new conftest code must stay self-contained (no imports from other test files).

**Existing tests that depend on the display fake.**
- `test_harness.py:31-43`, `:46-57`: `FakeST7735R` constructor values, `disp.images` copies, `screen.show_text`.
- `test_harness_hooks.py:16-22`, `:41-50`: the screenshot hook, using the fake `.image`.
- `test_ui_engine.py:1500-1565`: the pi_bench screen test.
- Everything using the `screen` fixture or `controls.screen` (the sonos, updater and classic tests). They run `controls.screen(desc)` with the fake and read `screen.disp.images`.
- `conftest.last_recorded_image`: the autouse screenshot fixture.

## 2. Reference pictures, samples and tools

**Comparison helpers.** The helpers live in `test/ui_samples.py`, not in `test_ui_screens.py`. The test file only wraps them: `reference_screen` and `reference_strip` (`test_ui_screens.py:510-515`), and `fresh()` (`:518-521`), which clears the art cache.
- Limits (`ui_samples.py:25-27`): `MEAN_LIMIT=2`, `PIXEL_DELTA=24`, `PIXEL_LIMIT=10`. `Difference.ok` is `mean < 2 and pixels < 10`.
- `compare(reference, picture)` (`:52`): a different size is a failure with mean 255.
- `compare_strip(reference, frames)` (`:62`): per-frame comparison, worst frame reported.
- `render_screen(name)` is `viz.to_panel(SCREENS[name]())`. `strip_frames(name)` converts each frame at full size, then crops. `stack(frames)` and `render_strip(name)` follow (`:234-259`).
- `raqm_problem()` (`:30`) returns `None` or `RAQM_MESSAGE`. It is checked on every call.

**References.**
- `test/reference/ui/screens/` holds 46 PNGs and `test/reference/ui/anim/` holds 6 strips (A1, A2, A3, A12, A13, A14).
- Strip frame counts and crops are pinned in `test_ui_screens.py:500-507`:

| Strip | Frames | Crop (x, y, w, h) |
|---|---|---|
| A1 | 36 | (84,0,76,66) |
| A2 | 17 (every second of 34) | whole frame |
| A3 | 16 | whole frame |
| A12 | 3 | (60,17,31,36) |
| A13 | 22 | whole frame |
| A14 | 12 | whole frame |

- Strip frames are vertically stacked.
- The references are tied to the sample functions: `test_references_complete__the_samples_are_exactly_these` (`:536`) asserts `sorted(ui_samples.SCREENS) == sorted(SCREEN_NAMES)` and the same for `STRIPS` and their crops.
- **Adding sample entries, or renaming them, fails `references_complete` and the "46 and 6" counts.** New samples for the demo tool must therefore go in a separate dict or helpers, not in `SCREENS` or `STRIPS`, or those tests need changing.
- `test_references_complete__the_names_are_the_46_and_6` (`:524`) hard-codes 46 and 6.

**What `ui_samples.py` offers for a demo (`:77-118`).**
- Shows: `GD`, `KG`, `PH`, `WSP`, `OSEES`, `WINTERLAND`, `TODAY`.
- Other data: `GD_YEARS`, `MAY77`, `WINTERLAND_DAYS`, `TODAY_DAYS`, `ALL`, `GD_ACC`.
- Menus and lists: `MAIN_ROWS`, `ARTISTS`, `SPEAKERS`, `SPEAKERS_SEARCH`, `SPEAKERS_NONE`, `TAPES`, `INFO_PAIRS`.
- Animation helpers: `FPS=20`, `TURN=36`, `step()` (`screens.SPIN / FPS`), `_rolled`, `_trip`, `_opening`, `_closing`.
- The frame builders (`_trip`, `_opening`, `_closing`) are private underscored functions. The public API is `SCREENS`, `STRIPS`, `render_screen`, `strip_frames`, `stack` and `render_strip`.
- `ui_samples.py` imports only `numpy`, `PIL`, `timemachine.ui.screens`, `viz` and `theme`. It does not import `pytest` or `conftest`, so it can run on the Pi.
- The frame logic of the strips (`_trip` and the others) is the "frame contents must match build 3's strip tests" source. Animations built from the same `screens.*` calls with `step()` and `travel_years(2026, y, 20)` will match.

**Can `tools/ui_demo.py` import it when run as `python tools/x.py`?** Yes, with the same trick as `render_screens.py`.
- `render_screens.py:116-118` does `sys.path.insert(0, str(ROOT))` and then `from test import ui_samples as samples`. `test/__init__.py` exists and is empty.
- With the repo root first on `sys.path`, the repo's `test` package wins over the standard library's `test` package.
- Risk: if anything has already imported the stdlib `test` package, the import fails or picks the wrong one.
- On the Pi the venv is `~/tm-env`. `ui_samples` needs only numpy and Pillow, which `screens` needs anyway.
- ui_samples imports `screens`, which pulls `timemachine.ui.*`. Those are import-light with no hardware, so there is no collision with the fakes (the fakes are not installed outside pytest).

**How the tools import things.**
- `pi_bench.py:20-22` inserts `ROOT` at `sys.path[0]` at module level. `timemachine.ui` modules and numpy/PIL are imported inside `load_engine()` (`:34-43`) so that importing the file loads nothing. Hardware imports (`board`, `digitalio`, `adafruit_rgb_display.st7735`, `gpiozero.LED`) are inside `open_display()` (`:121-145`).
- `render_screens.py` imports `timemachine.ui.records` and `test.ui_samples` inside `main()` after the `--out` refusal check.
- Both have `if __name__ == "__main__": sys.exit(main())` and a `main(argv=None, ...)` seam.

**pi_bench details a rewrite touches.**
- `open_display` (`:121-145`) has its own copy of the `ST7735R(...)` call: no `x_offset`/`y_offset`, 128x160.
- It uses `LED(19, initial_value=True)` and catches any exception from the import or construction.
- `screen_wants_bgr(args)` (`:108-118`) is its own `~/.screen_desc` reader. It reads `bgr` with `startswith("bgr")` and `"true"`, matching `controls.py:876`.

**How the tools are tested.**
- pi_bench is tested in `test/test_ui_engine.py:1416-1571`:
  - `test_pi_bench_imports` is a fresh-interpreter probe (`BENCH_IMPORT_PROBE`). The file must load with no hardware modules, `sys.path[0] == ROOT`, and no `timemachine` module imported at load time. `display.py` imports in `pi_bench.py` must stay lazy.
  - `test_pi_bench_imports__flags_are_checked`.
  - `test_pi_bench_math_only` runs the real process and reads the paste-back block. It needs the block to be exactly two lines, `scenes ms:` and `record ms:`.
  - `test_pi_bench_screen_on_fakes` is the one described above. It runs five argv/desc cases and monkeypatches `run_math`.
  - `test_pi_bench_screen_on_fakes__rotations_differ`.
- `bench_env(home)` (`:1434`) is the short explicit environment for subprocesses.
- `render_screens.py` is tested in `test_ui_screens.py:1726-2020`:
  - One module-scope full run in a subprocess from another folder (`full_run`, `:1751`).
  - `small` fixture (`:1805`) with 5 screens and 1 strip and a temp references copy.
  - A `--out`-inside-`test/` refusal.
  - Tool tests: 52 pictures, `test/` unchanged.
- A new `tools/ui_demo.py` will need the same pair of tests: import-light probe and a fake-display run. Mirror `test_pi_bench_*`: a fresh-interpreter probe plus a `main(argv, ...)` seam that can run on fakes.

## 3. The three test gaps (ruling 8)

All in `/Users/drayensor/dev/gizzstream/test/test_ui_screens.py`. Test helpers `shoot`, `assert_stays`, `SCREEN_TAKERS` are at `:1056-1130` and `:1236-1260`.

**Gap A: a very long title on the ambient caption and on the Dial's "now playing" line.**
- Nearest tests:
  - `test_text_stays_in_picture__a_200_character_text_in_every_field` (`:1256-1263`). It is parametrized over `SCREEN_TAKERS` (`:1104-1117`) with `LONG` and `LONG_WORD` (`:1064-1065`).
  - `test_one_line_text__a_screen_given_a_break_equals_...` (`:1134`), over the same dict.
  - `EXTREME` (`:1274-1289`).
  - `test_overflow_venue__...` (`:1189-1208`) and `test_overflow_room__...` (`:1215-1233`) pin cut literals with `…`, the style to copy for the title.
- What they check now: every ImageDraw.text box is within 160x128, and no two top-row texts overlap.
- Why the gap exists:
  - `SCREEN_TAKERS` has no `ambient` entry. It has `playing`, `dial`, `dial_tapes`, `travel`, ... but not `ambient`.
  - The `dial` takers never pass `now_playing=`. The footer line `screens.py:384-393` is only drawn when `now_playing` is set.
  - `S04e` and `S20b` use a short title.
- Would today's code pass a stricter test? By reading the code, yes.
  - Ambient caption (`screens.py:266-278`): `lines = wrap(cd, clean_track(s.track, s.n), TEXT(14), W-10, 2)`. `wrap` (`text.py:67-81`) always finishes with `fit()` per line, which ends in `…` when cut (`text.py:57-64`).
  - For a single 200-character word, `wrap` makes `out = [""]` then the word, so the first line is empty and the second is the cut word (noted as a known limit in `REPORT.md:42`).
  - Lines are drawn at x=5 with width limit 150, so they end by x=155. `top = 108 - 15*len(lines)`, so a 2-line caption is at y 78 and 93 plus 14 high, inside 128.
  - The caption is an RGBA `cap` the size of the frame (160x128), so `shoot`'s `s.size == FULL` holds.
  - The counter `f"{s.n}/{s.N}"` and the date are fixed and not cut. They would only overflow for huge `n`/`N`, which is a different test.
  - Dial footer: `fit(d, clean_track(p.track, p.n), TEXT(11,"Medium"), W - 5 - tx)` (`:391`). It cuts with `…` to a box ending at x=155. Caveat: if `tx` reaches about 155, `W-5-tx` is non-positive and `fit` returns just `…`, which may overflow.
  - For `GD` the date text is short, so there is no problem.
  - The orchestrator's earlier hand check (`review-findings-tests.md:7`) agrees: 200 characters, one 200-character word and line breaks all stay inside.
- Needed in a new test: assert the caption text contains `…` and the box sits inside (0..160, 0..128). Use `wrap` output lines from `shoot` (`s.font` size 14, `xy[0]==5`) the same way `test_overflow_venue__the_dial_shows_two_lines...` filters by `xy`. The `n/N` text at `(5, top-14)` is also a Shot.

**Gap B: empty year bars and seek bar "against what they should look like".**
- Nearest tests:
  - `test_edge_inputs__no_year_counts_draw_the_bars_at_their_lowest` (`:1493-1497`). It only asserts `same(dial(GD, MAY77, years), dial(GD, MAY77, {1977: 0}))`. It compares one empty picture with another.
  - `test_edge_inputs__a_seek_with_length_0_shows_0_of_0_and_an_empty_bar` (`:1443-1447`). It checks the texts `["+30s","0:00 / 0:00"]` and that three variants of the picture are equal, nothing about the bar's pixels.
  - `test_year_footer_range__a_known_band_takes_its_table_range` (`:945-955`) does check literal pixels. Its helper `footer_row(shot)` (`:940`) reads row y=124 for every x; it asserts amber at 125-128, black gaps, OFF at 130. It also has a no-counts case (`:1500-1505`: `row[5]`/`row[153]` amber and `row[4]`/`row[154]` black).
  - `test_stopped_has_no_progress...` (`:907-935`) uses `accent_or_track_pixels` for the playing bar.
- Why the gap exists: the equality test would also pass if both pictures were wrong the same way.
- Would today's code pass a literal check?
  - Year bars: `screens.py:374-382`. With empty or all-zero counts, `mx = ... or 1`, `v=0`, so `h = 1`: one pixel row at y=124 (`124 - h`..`124`), drawn in `OFF` colour except the bar for the show's year, which is `AMBER`. The review note says "2 pixels high"; by the code `h = 1` gives `rectangle((x0, 123, x1, 124))`, which is 2 rows (y 123 and 124). So y=123 and y=124 are both `OFF`.
  - Seek bar: `_progress(d, 0, acc, thick=True)` (`:110-115`) does `d.rectangle((0,123,159,127), fill=OFF)` and draws no accent. So rows 123-127, x 0-159 are `OFF` only, with the accent absent. This sits on the overlay and is pasted over the black panel, so the colours are exact in the pre-conversion image.
  - A stricter test passes today.
- Needed: pixel checks, for example every pixel in the bar rows equals `theme.OFF` (no accent colour present), and for the empty footer `row[x]` per bar equals `OFF` or `AMBER` for the current year.

**Gap C: "screens import nothing else" and `from timemachine.ui import input`.**
- The test is `test_import_light__the_source_imports_only_the_allowed_modules` (`:263-265`), parametrized over `ALLOWED_IMPORTS` (`:197-204`) with `imported_names(module)` (`:236-245`).
- The cause, in `imported_names`: for `ast.ImportFrom` it adds only `node.module`, so `from timemachine.ui import input` records `"timemachine.ui"`, which is already in the allowed set for screens (the comment at `:199` says `"timemachine.ui"` "stands for `from timemachine.ui import viz`").
- So `from timemachine.ui import input` (or `setup`, `scenes`, `display`, `render`) is invisible to the static test.
- The runtime probe (`IMPORT_PROBE`, `:206-233`) would catch `input` only if it loaded hardware, and its "other timemachine modules" check excludes `timemachine.ui*` (`:230`).
- Today's code passes a stricter test. `screens.py:9-20` imports exactly `math`, `dataclasses`, `numpy`, `PIL` (`Image`, `ImageDraw`), `timemachine.ui` (`viz`), `timemachine.ui.records`, `timemachine.ui.text`, `timemachine.ui.theme`. `text.py` imports `re`, `unicodedata` and `timemachine.ui.theme`.
- A stricter test would resolve `from timemachine.ui import X` to `timemachine.ui.X` (adding aliases' names), and `ALLOWED_IMPORTS["screens"]` would then list `timemachine.ui.viz` instead of the bare `timemachine.ui`.
- A related guard is `importers_of_screens` / `WIRED` (`:774-793`), the "not wired" scan. It resolves `from X import Y` into `X.Y`. That is the pattern to reuse.
- Planted-import tests follow in `test_not_wired__a_planted_import_is_found` (`:800-821`), a precedent for a "plant a bad import in a temp file" test.
- New modules `display.py`, `render.py` and `anim.py` need their own import-light entries. `ALLOWED_IMPORTS` only has `text` and `screens`, and `test_ui_input` has its own for `input.py`.

**Wiring test interplay.** `test_not_wired__nothing_outside_ui_imports_screens_or_text` (`:796`) forbids anything outside `timemachine/ui/` from importing `screens` or `text`. If `controls.py` imports a screen-desc reader from `ui/display.py`, that is allowed. But `controls.py` importing `ui.screens` or `ui.text` is not.

## 4. Pinned validation plans of earlier builds

**`plans/ui-screens/validation/` (newer form; use this one).**
- Files: `plan.json`, `v1-ui-screens-tests-pass.py`, `no_network.py`, `v1-planted-pass.xml`. The folder `results/` holds runner output.
- `plan.json`:
  - `contract: "mason-validation/1"`, `feature`, one check `V1` of `kind: "script"`, `run: ["python3", ".../v1-...-pass.py"]`, `target_free: true`.
  - `before: {expect: "fail", signature: "V1: no test from test/test_ui_screens.py passed"}`.
  - `after: {expect: "pass"}`.
  - `pass_control: {run: [..., "--xml", ".../v1-planted-pass.xml"], from: "synthetic"}`.
  - `timeout_s: 225`.
- `v1-ui-screens-tests-pass.py`:
  - Runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=...` (`:122`).
  - Environment: only `PATH`, `LANG`, `LC_ALL`, `LC_CTYPE` (`KEPT_ENV`), plus `HOME` and `TMPDIR` in a temporary folder, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<validation dir>`, `V1_NETWORK_LOG`, `GIT_ALLOW_PROTOCOL=file`.
  - stdin is closed and output goes to a file. `PYTEST_LIMIT_S = 210`.
  - `need_git()` first checks that a working git exists, because the updater tests use the real git.
  - `judge(xml, exit_code, attempts)` reads `<testcase>` entries:
    - `failure` or `error` counts as failing, `skipped` as skipped (a skip is a failure).
    - A test counts toward the feature when `"test_ui_screens" in classname`.
    - `key_of(name)` takes the part after `test_` up to `__`.
  - `REQUIRED` maps 26 keys to descriptions. `CASES` requires parametrized counts (46, 6, 29).
  - Exit 0 holds, 1 does not hold, 2 could not be evaluated.
  - Failure message is `V1: ` plus problems joined by `; `. The first problem when the feature file does not exist yet is `no test from test/test_ui_screens.py passed`.
  - The `--xml FILE` form judges a saved XML. The planted pass is `v1-planted-pass.xml`: a `<testsuite tests="111">` with sample testcases (`classname="test.test_harness"` and so on) in JUnit shape.
- `no_network.py` is the pytest plugin loaded with `-p no_network`. It uses `sys.addaudithook` on `socket.connect`, `sendto`, `sendmsg`, `getaddrinfo` and `gethostbyname`. Non-local addresses are appended to the file named by `V1_NETWORK_LOG` and then raise `OSError`. Local means `localhost`, `::1`, an empty host, `127.*` or a path. A recorded attempt fails the check even if the code swallowed the error.
- **For ui-render:** adapt it with the key set `ui_render` (the "Bytes", "Fallback", "Idle", "Dirty rectangles", "Time", "Tiers", "Retarget", "Spin cache", "Ambient guard" and "Backlight" areas) plus the ruling-8 gaps and sudo-fix tests. The match is by `classname` containing `test_ui_render`.
  - Brief says "passing only if the new `test/test_ui_render.py` tests ran and nothing failed". The `feature` count rule at `:200-209` already works this way.
  - Note: ruling 8's gap tests are in `test_ui_screens.py`, and the sudo tests will probably be in `test_updater.py` or `test_ui_render.py`. The check keys must name the right file, or "feature" detection by classname only covers one file.
- Human checks: H1-H4 are given in the brief. The format is in `plans/sonos/validation/plan.json`:
  - `{"id":"H1","title":..., "kind":"human","human":{"look_at":"...","pass_when":"..."}}`.
  - `look_at` is a step list the owner follows (it includes how to put the build on the Pi and how to go back). `pass_when` is the observable result.
  - Sonos has H1-H6.
  - **Two human items (H1/H2 and H4/H3) in the brief use different ssh/`git checkout --detach origin/build/ui-render` commands. Keep them in `look_at`.**
- `plans/sonos/validation/` has the same files: `plan.json` (V1 with `timeout_s: 90` plus human checks H1-H6), `v1-sonos-tests-pass.py`, `no_network.py`, `v1-planted-pass.xml`. The ui-screens one is the later, hardened form (D-28, D-29, D-36, D-45).

**Suite size and time (ui-screens).**
- Final V1 run (`results/20261214T123754Z-run-a96447/report.md`): 20261214T12:37:54 to 12:39:16, so about 81 s. REPORT says 81 s, 1904 tests in the whole suite.
- `test_ui_screens.py` alone: 6.9 s for 686 tests (limit 15 s, PLAN T9).
- Earlier dry runs: 138 s and 72 s at load 9-10 (AMENDMENTS D-45). Two earlier runs took 77 s and 62 s (D-31).
- Limits used: pytest 210 s, `timeout_s` 225 (D-45). Close's default is 180 s, so the spec carried a `Close limit: expected to exceed` line and no `close.json` was added.
- ui-render adds tests, so it will take longer. The brief asks for no real sleeps beyond a few ms and a fake clock. Keep the same limits unless the new tests add a lot.

**What ui-screens' REPORT, review and AMENDMENTS say that matters here.**
- The three gaps were left open because PLAN locked the test file after code review (`REPORT.md:35-40`, `review-findings-tests.md:5`). The orchestrator checked each by hand with a scratch script: the code is right in all three. They were to be closed in `ui-app`, now moved to ui-render (ruling 8).
- **Auto-mode denial** (`REPORT.md:29-33`): twice an engineer made the same edit with Edit after a script was denied. Ruling 9 forbids that. A third denied script waited for the owner. A planted break left a stray folder `test/zz-none/`, which was removed.
  - D-52: the not-wired scan takes a folder argument, so a planted import can go in a temp dir. The deliberate-break procedure needed a file outside the released paths, and the approval gate rightly blocked it.
  - Design tests for ui-render so that "planted break" checks write only to `tmp_path` or monkeypatch.
- Test design lessons: D-46, D-48, D-49, D-58 (tests stricter than the spec because a planted mistake got past). D-35: the picture comparison misses a change under 10 pixels. D-36: V1 counts passing parametrized cases (one empty test per key could pass before).
- `BREAKS.md` exists (`plans/ui-screens/BREAKS.md`): at least one deliberate break per required key. Expect the same in ui-render.
- `REPORT.md:42`: a first word wider than the line leaves an empty first line.
- Left-over facts: `docs/CODEMAP.md` counts (D-62) are from `git ls-files`.
- V1 judges "that a test with the right name passed", not whether it proves its name. The review decides that.
- **Updater/installer tests that the sudo fix will break** (not strictly "went wrong in ui-screens", but in my area, since tests are mine):
  - `test/test_updater.py:182-184`, `:1065`, `:1108`, `:1347`, `:1803`, `:1817` and `:2121` assert the exact argv `["sudo","systemctl","restart",SERVICE]`, `[..."restart","--no-block",SERVICE]` and `CLICK = ["sudo","systemctl","start","--no-block","gizzstream-update"]`. Adding `-n` changes all of them.
  - `Install` (`:2398-2441`) uses a fake `sudo` that logs `"$*"` and exits 97 on any command outside the list `tee /etc/systemd/system/<unit>`, `systemctl daemon-reload`, `systemctl enable timemachine.service` (`:2406-2414`).
  - `test_install_service__installs_both_units...` asserts the exact `sudo_calls()` list (`:2452-2457`).
  - PATH there holds only symlinks to `sed`, `dirname`, `cat` and the fake `sudo`. A new installer step that runs `visudo -cf`, `install`, `mv` or `chmod` would need those tools added and a fake `visudo` (it does not exist on a Mac). The call-list asserts must be extended.
  - Existing test `test_units__the_installer_script_stays_executable` (`:2394`) requires the script to stay executable.
  - `install_service.sh` (read): `set -e`, `install_unit()` pipes `sed ... | sudo tee`, then `sudo systemctl daemon-reload` and `sudo systemctl enable timemachine.service`. It runs as the user, no root.
  - Mac has no `visudo` and no `/etc/sudoers.d`; a test must run the installer with a fake `visudo` as it does for `sudo`.

## 5. Docs

**`docs/UI.md` structure (399 lines).**
- Sections: What it is, Layout (module table at `:25-40`), Bands (with Overrides), Adding a scene (the only python block, `:119-142`), Input model, Screens (state table, views, scenes, text, render tool, update a reference, raqm), Fonts and licences, Timing the engine with `tools/pi_bench.py`, The parity fixture.
- Layout table already lists `display.py` and `render.py` as "not yet" (`:35-36`). It says "Later builds add modules next to the first seven." `anim.py` is not in the table.

**Tests that check `docs/UI.md`.**
1. `test_ui_engine.py:1574-1600`: `docs_example_source()` requires exactly one fenced `python` block (regex `^```python\n(.*?)^```$`), then `exec`s it and requires one `viz.Scene` subclass. A "Rendering" section must not add another ```python block (use ```text or plain ```).
2. `test_ui_input.py:1798-1832`:
   - `input_model_section()` takes `^## Input model\n(.*?)(?=^## |\Z)`. It requires the seven event rows `| `press` |` etc. and the seven timings, and no code fence inside that section.
   - A table row starting with `| `input.py` |` must exist exactly once and end with `| exists |`.
   - The page must have one `^```python$` line.
   - So a new `## Rendering` section is safe if it stays outside `## Input model`, which ends at the next `## `.
3. The layout-table rows for the new modules must keep the exact shape (`| `display.py` | ... | not yet |`). Changing them to `exists` breaks nothing today, but keep the pipes format.
4. `test_ui_engine.py:137-143`: `timemachine/ui/__init__.py` must be docstring-only and mention `viz.py`, `theme.py`, `scenes.py`, `records.py` and `docs/UI.md`.
5. No test reads CODEMAP or ARCHITECTURE.

**Stale after this build (only if documentation follows the code).**
- `docs/UI.md`:
  - Layout table rows `display.py`/`render.py` say "not yet" (`:35-36`). `anim.py` is missing.
  - "What it is" (`:8-14`) says the screens are not shown on the box and the box uses only the press guard. Still true until build 5, but the new panel code is not on the classic path either.
  - The pi_bench section (`:348-381`) will change if pi_bench uses `display.py`.
  - Needs a new `## Rendering` section and a tools section for `ui_demo.py`.
  - `docs/UI.md` is in the release list.
- `docs/ARCHITECTURE.md` (**not in the release list**):
  - Lines 112-116 "Screen" describe only `controls.screen`.
  - Lines 118-127 "New UI engine" say "Planned rules for later builds: one renderer, push only changed rectangles, and never let drawing block input" (`:127`) and "`docs/UI.md`" as the contributor guide.
  - Lines 83-86 and `:85` describe Menu > Update code and the update unit as running `sudo systemctl start gizzstream-update`. Ruling 10 changes this (NOPASSWD rule, `-n`).
  - Line 132 (Testing) says conftest "replaces the Pi-only libraries ... with fakes". Adding `_block`/PWMLED touches this lightly.
- `docs/CODEMAP.md` (**not in the release list**):
  - `timemachine/ui/ (8)` header and file list (`:38-47`) would become 8+3 (`display.py`, `render.py`, `anim.py`).
  - `tools/ (2)` (`:94-97`) becomes 3 with `ui_demo.py`.
  - `test/ (68)` (`:78`) gains `test_ui_render.py` (and the `reference/ui` count is unchanged unless references are added).
  - `timemachine/bin/trixie/ (3)` (`:58-62`) description of `install_service.sh`.
  - `plans/ (167)` and the `ui-render` folder (`:114-118`).
  - Root count `(342)` at `:6`, and `timemachine/ (60)` at `:18`.
- **Release-list consequence:** the brief's `release:` list names `docs/UI.md`, `docs/Trixie Setup.md`, `test/`, the ui modules, `controls.py`, `tools/ui_demo.py`, `tools/pi_bench.py`, `updater.py` and `install_service.sh`. It does not name `docs/CODEMAP.md`, `docs/ARCHITECTURE.md`, `DEVELOP.md` or `agents/IMPLEMENTATION.md`. Ruling D-25 of ui-screens added `agents/IMPLEMENTATION.md`, `DEVELOP.md` and `.gitignore` as "paths beyond the brief's list". The orchestrator must decide whether to add the two context docs (and `.gitignore` if the demo writes anything), or leave them stale. `ui-screens` corrected CODEMAP counts anyway (D-62).
- `docs/Trixie Setup.md` is in the list. Not read by me. The updater discoverer should cover its "Updates" section and where to add the re-run-the-installer sentence.

## Open questions and risks

1. **The `_block` conflict.** Adding `_block` to `FakeST7735R` fails `test_pi_bench_screen_on_fakes` at `test_ui_engine.py:1507` and `:1563` as written. Choose: change those lines (the test already patches `_block` in), or give the fake an opt-in subclass. A `FakeST7735R` without `_block` is needed for the "missing `_block` falls back to `image()`" case.
2. **Test-shape of the pi_bench change.** If pi_bench reuses `display.py`'s push and builder, the five-case test (`:1513-1564`) checks for pushed box `(0,0,127,159)`, data size 40960 and `disp.options` (dc, rst, baudrate, bgr, 128x160). Those expectations stay valid only if `display.py` builds the display the same way. A real full-frame push through the new `push` must still produce `(0,0,127,159)` and the same bytes for rotation 90 and 270 (with 270 giving different bytes, `:1567`).
3. **`PWMLED` is missing from the fake gpiozero module**, and `from gpiozero import PWMLED` fails today. Any test of "without PWM falls back to on/off" works by default but the "12 steps" test needs a recording fake. The fake must live in `conftest.py` or in the new test file; pytester copies conftest text (`test_harness_hooks.py:30`) so it must be self-contained.
4. **Import-light constraint.** `test_pi_bench_imports` demands no hardware modules at file load and no `timemachine` import at load time. `ui_demo.py` should follow the same pattern (lazy `load_engine`, lazy hardware) or its tests need a different probe. `display.py` itself will need an import-light test like `ALLOWED_IMPORTS` (hardware loaded only when a display is built).
5. **`from test import ui_samples` in a tool run on the Pi** relies on the repo root being first on `sys.path`. It works for `render_screens.py` run as a script. A name clash with the stdlib `test` package is possible only if something imports `test` earlier. `ui_samples` pulls in `timemachine.ui.screens` and `viz`, so the demo's start-up cost includes that.
6. **Adding to `SCREENS`/`STRIPS` breaks `references_complete`.** The new animations and their sample data should not be added to those dicts. (The brief says frame contents "must match build 3's strip tests where a strip exists", so compare to `ui_samples.strip_frames` or the reference PNGs.)
7. **Gap A edge:** the Dial footer's `fit` returns only `…` when `W - 5 - tx <= 0`. Today's sample date is short, so the test passes. No test covers a long date text, which cannot happen with `fmt_date`.
8. **Updater/installer tests.** The sudo fix changes argv in about 10 asserts in `test_updater.py` and the installer's `Install` fake (exit 97 on unknown calls, exact call list). A fake `visudo` and extra PATH tools are needed. The tests are in `test/`, so releasable; this is a bigger change than the brief's "tests check the rule text, the `-n` flag and that `visudo -cf` is used".
9. **Validation script key naming.** The V1 naming rule (`test_<key>` or `test_<key>__detail`) and the classname match `"test_ui_screens" in module`. For ui-render the feature file is `test_ui_render.py`; the sudo and ruling-8 tests may live elsewhere. Decide in which file they go and what the check counts.
10. **The suite will grow.** The previous final run was 81 s for 1904 tests, with a 210 s limit, which is comfortable. A fake clock keeps new tests fast. The tool-run tests (subprocess, 52 pictures) are the slow part; limit the new tool tests to one full run at most.
11. **Docs scope.** `docs/CODEMAP.md` and `docs/ARCHITECTURE.md` are not in the release list and will be stale (new modules, the updater's sudo behaviour, tools count). Decision for the orchestrator.
12. **Not verified.** `docs/Trixie Setup.md`, SPEC section 7/8, `plans/ui-screens/discovery-notes-tests-docs.md` and `BREAKS.md` were not read. Nothing was run, so claims that code "would pass" a stricter test come from reading the code, not from executing it.

## Files relevant

- `/Users/drayensor/dev/gizzstream/test/conftest.py` (fakes `:23-131`, fixtures `:179-246`)
- `/Users/drayensor/dev/gizzstream/test/ui_samples.py`
- `/Users/drayensor/dev/gizzstream/test/test_ui_screens.py` (`:194-265` imports, `:486-583` references, `:774-838` not-wired, `:937-955` year footer, `:1056-1130` takers, `:1243-1297` stays-in-picture, `:1443-1505` edge inputs, `:1726-2020` tool tests)
- `/Users/drayensor/dev/gizzstream/test/test_ui_engine.py` (`:137-143`, `:1416-1571` pi_bench, `:1574-1600` docs block)
- `/Users/drayensor/dev/gizzstream/test/test_ui_input.py` (`:1005-1044` import probe, `:1798-1832` docs checks)
- `/Users/drayensor/dev/gizzstream/test/test_harness.py`, `/Users/drayensor/dev/gizzstream/test/test_harness_hooks.py`
- `/Users/drayensor/dev/gizzstream/test/test_updater.py` (`:182-184`, `:1065`, `:2121`, `:2398-2500`)
- `/Users/drayensor/dev/gizzstream/tools/pi_bench.py`, `/Users/drayensor/dev/gizzstream/tools/render_screens.py`
- `/Users/drayensor/dev/gizzstream/timemachine/controls.py` (`:778-881`, `:899-911`)
- `/Users/drayensor/dev/gizzstream/timemachine/ui/screens.py` (ambient `:257-280`, dial `:301-394`, `_progress` `:110-115`, playing seek `:178-189`), `/Users/drayensor/dev/gizzstream/timemachine/ui/text.py` (`fit` `:57`, `wrap` `:67`)
- `/Users/drayensor/dev/gizzstream/timemachine/bin/trixie/install_service.sh`
- `/Users/drayensor/dev/gizzstream/plans/ui-screens/validation/` (`plan.json`, `v1-ui-screens-tests-pass.py`, `no_network.py`, `v1-planted-pass.xml`), `/Users/drayensor/dev/gizzstream/plans/sonos/validation/plan.json`
- `/Users/drayensor/dev/gizzstream/plans/ui-screens/REPORT.md`, `review-findings-tests.md`, `AMENDMENTS.md`
- `/Users/drayensor/dev/gizzstream/docs/UI.md`, `/Users/drayensor/dev/gizzstream/docs/CODEMAP.md`, `/Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md`, `/Users/drayensor/dev/gizzstream/DEVELOP.md`
