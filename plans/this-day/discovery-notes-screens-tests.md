DISCOVERY NOTES: screens, reference renders and tests (area 4 of this-day). Read-only; nothing run. Prep read: docs/CONTEXT.md, docs/ARCHITECTURE.md (Screen, New UI engine, Menus, Testing, Traps), agents/IMPLEMENTATION.md headers, agents/MEMORY.md.

## Brief claims checked (my area only)

- `screens.main_menu(rows, sel, acc, title)` at :647, three 37 px rows, name and value: **holds, with one difference.** The signature is `main_menu(rows, sel, acc, title="Menu", current=None)` (`timemachine/ui/screens.py:647`). It has a fifth `current` argument. Three rows come from `rows[top:top+3]` with `y = 16 + r*37` (:657-659). It also draws stars and review counts when `RowView.stars` is set.
- `list_menu` at :682 for S11/S16: **holds.** Signature `list_menu(title, rows, sel, acc, current=None, rot=0.0)`. It draws four 27 px rows (:692-694), a different layout from `main_menu`.
- Tape list also uses `main_menu`: **holds.** `tape_list` (:792) calls it with `title="Tapes"`.
- render_screens draws S01..S21k into `test/reference/ui/screens/`: **differs in where the scenes live.**
  - `tools/render_screens.py` declares no scenes. It imports `test/ui_samples.py` and iterates `samples.SCREENS` (`render_screens.py:93`) and `samples.STRIPS`.
  - The scenes are the `SCREENS` dict at `test/ui_samples.py:131-202`.
  - The 61 screen names run S01 to S21k.
  - References are `test/reference/ui/screens/<name>.png` and `test/reference/ui/anim/<name>-strip.png`. There are 61 screens and 6 strips, 67 pictures in all.
- S10b/S10c are the references that show the new rows: **holds, but they draw a sample list, not the live rows.**
  - `ui_samples.MAIN_ROWS` (`ui_samples.py:101-104`) is a hand-typed list of 10 rows. It is missing UPDATE, which the live menu has, and it is not read from `menus.MAIN`.
  - S10a is `main_menu(MAIN_ROWS, 0, GD_ACC)`, S10b uses selection 3 and S10c uses selection 8 (`ui_samples.py:166-168`).
  - As the sample stands, S10b shows rows 2-4 (Random show, Tapes, Visuals) and S10c shows the last three (Restart, Shut down, Back).
  - For the new rows to show in S10b/S10c, `MAIN_ROWS` in `ui_samples.py` has to change. That file is in `test/`, so it is covered by `release: test/`. S10a stays unchanged only if `MAIN_ROWS[:3]` still starts with Artist, Speaker, Random show.
- JUnit XML harness: **holds.** `plans/best-tape/validation/v1-best-tape-tests-pass.py` runs `python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=...` and judges the XML (see item 5).
- About 3342 tests and over 190 s: **holds.**
  - `plans/best-tape/REPORT.md:9` says "full offline suite 3342 passed".
  - The best-tape V1 script header says it was timed at 191 s and 169 s for 3046 tests at the wifi-setup base. Its limit is `PYTEST_LIMIT_S = 610`, and `plan.json` `timeout_s` is 640.
  - `plans/best-tape/spec.md:31` and `CARD.md:21` carry the line `Close limit: expected to exceed; Close cites the validator's run (R5).`

## Item 1: `main_menu` and `list_menu`

- **Screen size.** `W, H = viz.W, viz.H` (`screens.py:34`), which is 160x128. `main_menu` returns an RGB `Image` before panel conversion. Every reference is asserted to be 160x128 (`test_ui_screens.py:562`).
- **Title and counter.** `_menu_frame(title, pos, total, room=None)` (:564-576) draws the title `fit()` to the width and upper-cased, in `LABEL()` and `MUTE` at (5,1). It draws `pos+1/total` right-aligned at (W-5,1). With no rows the counter reads `0/0`.
- **Fonts and colours.** All come from `timemachine.ui.theme`: `AMBER, BLACK, DISPLAY, FAINT, INK, LABEL, MON, MUTE, OFF, TEXT, band` (`screens.py:18-32`).
  - Name: `DISPLAY(24)` (League Gothic), upper-cased.
  - Value: `TEXT(11, "Medium")`.
- **Accent.** `acc` is an argument, an RGB tuple. Tests get it with `band("GratefulDead")[1]` (`ui_samples.py:99`). `theme.band(collection, overrides)` returns `(screen name, accent, ...)` and `[2]` is another colour (`menus.py:66`). In the controller the accent comes from the playing or dialled band. I did not trace that code. It is another area, so look at `Controller._level_rows` and the Static request for the menu.
- **Muted rows.** `RowView.kind == "muted"` (:660-666).
  - The name is drawn in `MUTE`.
  - The value is `ink = MUTE`, because `on` is False.
  - There is no highlight bar and no chevron. A muted row is never highlighted, even if `sel` points at it.
  - The knob steps over muted and searching rows via `menus.next_row` (`menus.py:10`, `SKIPPED_KINDS`).
- **`RowView` fields.** The positional order is `RowView(text, value, kind, collection, palette, scene)`, plus the keyword fields `stars` and `reviews`. For example `RowView(name, values[name], kind)` at `menus.py:44`. The kinds seen are `item`, `back`, `muted` and `searching`. `RowView` is defined in `screens.py`. I did not read its definition. I only saw it used.
- **Scrolling.**
  - `main_menu`: `top = max(0, min(sel-1, len(rows)-3))` (:656). The selected row sits in the middle of the three when it can, and stops at the ends.
  - `_scrollbar(d, top, 3, len(rows), 16, 125)` (:678, helper :584-590) draws a 2 px bar at the right edge (x = W-2..W-1) only when `total > visible`.
  - `list_menu` uses `top = max(0, min(sel-1, len(rows)-4))` and a scrollbar from 16 to 123.
  - A row's name is cut to `W-30` with `fit()` (an ellipsis). A value is cut to `W-20`, or `W-12-x` with stars.
- **`current` dot.** `main_menu(..., current=index)` draws the row's name in `acc` and a 6 px dot at x W-15..W-9 on a row that is not highlighted (:666, :676-677). On a highlighted row it draws a black chevron.
- **Selection clamp.** `sel` is clamped by `_clamped`. `test_ui_screens.py:1701-1706` pins this on `MAIN_ROWS`.

## Item 2: a big number or bar a volume screen could reuse

No existing screen draws a gauge with a large number and a bar. Only these exist.

- `_progress(d, frac, acc, thick=False, track=OFF)` (`screens.py:113-118`) draws a full-width bar at the bottom. It is `y = 125` (or 123 when thick) to 127. The track is `OFF` and the fill is `acc` up to `int(W*frac)-1`. `_unit(v)` (:90) clamps a fraction to 0..1 and maps NaN or junk to 0.
- Big text: `DISPLAY(size)` is League Gothic. `notice` draws the message in `DISPLAY(30)` (:777). `confirm` uses `shrink(d, question, (40, 34, 30), W-10)` for the question (:732). `shrink(d, text, sizes, width)` picks the largest size that fits (imported from `ui.text`).
- Text helpers: `_put(d, xy, text, font, fill, w=None, anchor=None)` (:107) draws one line, ellipsis-cut to w. `wrap(d, text, font, width, maxlines)` makes lines. `fit`, `label` and `one_line` come from `ui.text`.
- `hold_bar(im, text, frac)` (:125) is a top bar over a finished picture. The seek overlay (`playing(..., seek=(delta, pos, total))`) is a text overlay, not a bar. I did not read them.
- Title bar and counter: `_menu_frame` is reusable for a titled screen. `confirm` hides the counter with a black box (`d.rectangle((W-40, 0, W, 14), fill=BLACK)`, :730) and passes `room=109`. `info` skips `_menu_frame` and draws only its own title (:750-759).
- The accent is passed in as `acc` and nothing is looked up inside a screen. Only `list_menu` rows with `collection` pull a palette from the row.
- The docstrings of `confirm`, `info` and `notice` end with a line of the form `References: S13a-..., ...`. The test in item 4 requires this for every reference name.

## Item 3: `render_screens.py`

- **Declaring scenes.** In `test/ui_samples.py`, add a key and a `lambda: screens.<fn>(...)` to `SCREENS` (:131-202). `STRIPS` holds the animations. Sample data (`GD`, `GD_ACC`, `MAIN_ROWS`, `Row = screens.RowView`, `TAPES`) sits above `SCREENS` (:79-126). A scene is called with no argument and returns the screen before panel conversion.
- **Rendering and comparison.** `tools/render_screens.py:main()` renders each scene after `records.clear_art()` and loads `refs/<folder>/<name>.png`. It compares with `ui_samples.compare` (:54-61) and writes PNGs to `--out` (default `./ui-renders/`). It refuses an `--out` under `test/` (exit 2). It always exits 0 on differences ("a viewer; the tests are the judge").
- **Comparison is tolerant, not byte-identical.**
  - `compare` allows a mean difference per channel under `MEAN_LIMIT = 2`.
  - It also allows fewer than `PIXEL_LIMIT = 10` pixels differing by more than `PIXEL_DELTA = 24` (`ui_samples.py:26-29`).
  - A different size is a failure.
  - The tool's `differs()` (`render_screens.py:53`) is exact (`np.array_equal`) and decides whether `--update-references` rewrites.
  - The brief's "match" is therefore the tolerant check.
- **Regeneration.** `python tools/render_screens.py --update-references NAME ...` rewrites the named references that differ at all. With no names it rewrites only those that fail. An unknown name gives exit 2 and nothing is written. It also refuses with exit 2 if Pillow has no raqm (`ui_samples.raqm_problem()`). The tests skip or fail through `need_raqm()` when raqm is missing. `DEVELOP.md:64` has the raqm check. Use `~/.venvs/gizzstream/bin/python`.
  - **A new name has no reference file.** `load_reference` returns None for it, which counts as FAIL. `--update-references NAME` writes it.
  - **A write to `test/reference/ui/screens/` from a script may be denied** under the auto-mode rule in the brief (ruling 6). I cannot run commands, so I did not try.
- **Tests that check the reference PNGs** are in `test/test_ui_screens.py`.
  - `test_screen_parity(name)` (:587-591) is parametrised over `SCREEN_NAMES`. It compares the reference with a fresh render using the tolerance above.
  - `test_references_complete__*` (:542-581) checks the set of names (see item 4).
  - `test_tool_renders__*` (:1886-1925) runs the tool in a subprocess.
  - `test_ui_render.py:2160-2175` loops over `MAIN_ROWS` through a real `Renderer`.

## Item 4: tests that pin the 11-row S10 menu or its indexes

The live rows are `menus.MAIN` (`menus.py:13-15`, 11 rows). `main_rows(band, speaker, count, iso, visuals)` is at :33-45. It has the tapes-muted logic (`muted` only for `action == "tapes" and count < 2`) and the `values` dict keyed by row name. A new row needs a key in `values` and an entry in `MAIN`, and `main_rows` needs new arguments for THIS DAY, TOUR MODE and VOLUME. That changes the signature that the tests call.

**`test/test_ui_menus.py`.** A rename or rewire is needed in the places below.
- Row-order constants. Both would need the new 14-row order.
  - `:122` `TH_ROWS` (11 names). It is used by `th_goto` (:146-154) and thereby by `th_goto(app, "VISUALS"/"INFO"/"UPDATE")` (:237, :1783, :1867, :2011) and `pw_app_go`.
  - `:285` `NAV_ROWS` (11 names). It is used by `nav_to` (:311-318). It is used by `:400,403` (`len(NAV_ROWS)-1`, "BACK, with no wrap"), `:512` (`[r.text for r in rows] == list(NAV_ROWS)`), `:544` (`NAV_ROWS.index("TAPES")`), `:608` (`NAV_ROWS.index("VISUALS")`) and `:702`.
- Hard-coded indexes.
  - `:398-400`: `for _ in range(14): turn("month", 1, steps=5)` then `at("menu") == len(NAV_ROWS)-1`. This holds as long as 14 turns of one row reach the last row. With 14 rows the last is index 13, so 14 turns is enough.
  - `:414-423` (`test_nav__muted_and_searching_rows_are_stepped_over...`). With one tape, two turns reach index 2 (RANDOM SHOW) and the third turn is asserted to land on `4  # VISUALS: TAPES stepped over`. In the new order the third turn from RANDOM SHOW (2) goes to THIS DAY (3), not VISUALS. **Both asserts change** (`== 4` after the next turn, then back to `2`). This matters for the knob-steps-over-muted-rows checks. It also matters because TAPES will be at index 5.
  - `:687` `rig.ctl.menus.sel["menu"] = 3  # the highlight cannot get here by a knob` sets the highlight to TAPES at index 3. It becomes 5.
  - `:682-683` `rows[3].kind == "muted"` and `main_rows(...)[3].kind == "item"` (TAPES index). Also `[r.kind for r in rows].count("muted") == 1`. THIS DAY with 0 shows and VOLUME on Sonos are muted too, which breaks that count unless the call keeps them non-muted.
  - `:666` and `:673` `rows_drawn(rig)[3] == ("TAPES", ...)` (index 3 becomes 5). `:658` `rows_drawn(rig)[4] == ("VISUALS", "Full-screen art: Off", "item")` (index 4 becomes 6). `:660` `rows_drawn(rig)[:2]` (ARTIST, SPEAKER) is unchanged.
- Full table `ROWS_TWO` (:639-645, 11 tuples) is compared at `:650` (`test_rows__the_eleven_rows_in_order...`). That test also draws with `main_menu(expected, 0, acc)` and compares bytes. The name says "eleven". It needs THIS DAY, TOUR MODE and VOLUME tuples with the values from the brief, and `_level_rows("menu")` in the rig (`MenuRig`: today = `datetime.date(2026,5,8)`, so THIS DAY would read `May 8`; dates in `MENU_DATES` include `1972-05-08` and `1977-05-08`, so THIS DAY would be `May 8: 2 shows`).
- `:697-702` `main_rows("All bands","This box",2,"1977-05-08",False)` calls with 5 positional args. The call and its `[-1].value == "Back to the music"` and `list(NAV_ROWS)` asserts change.
- `:386-392` knob steps of 1 row per detent are unaffected.
- Rows reached through `nav_to` or `pw_go` (RESTART, SHUT DOWN, INFO, TAPES, VISUALS, WI-FI): `:324` (`nav_level("confirm")` uses "RESTART"), `:432`, `:470`, `:526`, `:532`, `:540`, `:567`, `:598`, `:656`, `:1741`, `:1751`, `:1783`, `:2183-2344`, `:3088`. They are by name through `NAV_ROWS.index`, so only the constants need to change. They could still break where a test assumes a number of knob turns. I did not read each.
- `test/test_ui_polish.py:34,91,102,122` use `nav_to`/`pw_go` by name (via imports from test_ui_menus). They follow the constants.

**`test/test_ui_screens.py` and `test/ui_samples.py`** (screen references).
- `:504-515` `SCREEN_NAMES` is a hand-typed list of 61 names, and `:542-545` asserts `len == 61` and `len(set) == 61`. Four new names make 65. The names are `S22a-this-day`, `S22b-this-day-scrolled`, `S23a-volume`, `S23b-volume-zero`. They would have to be added here and also to `ui_samples.SCREENS`, or `test_references_complete__the_samples_are_exactly_these` (:554-558) fails, and so does `:548-551` (the files in `test/reference/ui/screens/` must be exactly these names).
- `:1886` (name says 61 screens), `:1910` `len(table) == 67` (61+6), `:1914` `lines[-1].startswith("67 pictures, 0 fail")`, and `:1921` `sheet.width * sheet.height >= 61 * 480 * 384`. With 65 screens these become 71 pictures, and `>= 61 *` still passes but should be updated to 65.
- `:578-581` `test_references_complete__every_name_stands_in_a_docstring_of_screens`: **every reference name must appear as text inside some function docstring in `screens.py`.** New screen functions need `References: S22a-this-day, ...` lines in their docstrings. S10b and S10c names stay in `main_menu`'s docstring (:652).
- S10 references. `ui_samples.MAIN_ROWS` feeds S10a/b/c, `:775` and `:784` (the arguments-not-changed test, which compares with `MAIN_ROWS` itself, so any change passes), `:1328` (`main_menu(MAIN_ROWS, 3, ACC, title=LONG)` is a long-title test), `:1703-1705` (clamp test) and `test_ui_render.py:2168` (a `for sel in range(1, len(MAIN_ROWS))` loop with `if 2 <= sel <= 6:` at :2175 for scrolling). That last one depends on `MAIN_ROWS` having enough rows. The `2 <= sel <= 6` window logic should be checked against the new length. I did not read past :2175. `test_ui_render.py` is also a large-suite test file that includes strip/frame checks. If `MAIN_ROWS` stays at 10 rows nothing in `test_ui_render.py` changes. Only the S10b/S10c reference pixels move if rows are added to `MAIN_ROWS`.
- Add new row/screen sample rows in `ui_samples.py` (a venue-known row, a `...` row, 0 and 80).

**Other files.** I found no other test file that names `menus.MAIN`, an "11" in a row-count assertion or `main_rows`. `test/test_ui_app.py` and `test_ui_polish.py` were checked only through grep. I did not read `test/test_ui_app.py` for places that press Select on a row by position (`th_goto`/`nav_to` names are safer than indexes). A grep for numeric `menu` selections turned up only those in `test_ui_menus.py` above. The docs check (`docs/UI.md`, "The menus") is not a test.

## Item 5: the test harness

- **How to run.** `~/.venvs/gizzstream/bin/python -m pytest test/` (`DEVELOP.md:53`, `docs/ARCHITECTURE.md` "Testing"). There is no `pytest.ini`, `pyproject.toml` or `setup.cfg`. `tox.ini` just runs `pytest`. All config is in `test/conftest.py`.
- **`test/conftest.py`.**
  - Fakes replace `board`, `digitalio`, `adafruit_rgb_display`, `gpiozero` and `mpv` (`FakeMPV`, :190-219) with `sys.modules.update`.
  - `FakeMPV` has a `properties` dict with `_set_property`/`_get_property`. Its `command()` raises `NotImplementedError` for anything but `loadfile`. A volume set through `GDPlayer.volume` writes `properties["volume"]`. A new command for the volume would need a new branch in the fake. I did not check how `GDPlayer.volume` is implemented.
  - An autouse `shell_calls` fixture replaces `os.system` with a recorder (`:306-322`).
  - `FakeClock` (:43) and the `fake_clock`, `make_panel`, `screen`, `encoders` and `archive` fixtures.
- **Guard and opt-in.** `test_archivary.py` is ignored unless `GIZZ_ARCHIVE_TESTS=1` (`conftest.py:254-273`). It also raises `UsageError` if named directly. `GIZZ_SCREENSHOTS` saves the last image per test (`:296-300`). There are no network markers. The network guard is the plan's: `plans/best-tape/validation/no_network.py`, loaded with `-p no_network`, which blocks and records non-loopback connections.
- **Controller tests without threads** (`test/ui_fakes.py`).
  - `MenuRig` (:247-311) builds `states.Controller(renderer, clock, lookup, settings, today=lambda: datetime.date(2026,5,8), tapes_of=..., **extra)`. `extra` is how a test adds seams. `settings` is a `SimpleNamespace` with `seen_dial_hint, visuals, ambient_delay_s, bands` and overrides. Methods are `press`, `turn`, `hold`, `after(seconds)`, `dial()`, `go_to(iso)`, `start_show()`, `run(seconds)` (a position tick each second) and `commands()` (`ctl.take_commands()`).
  - `AppClock` (:129) never sleeps. `RecordingRenderer` (:147) records `post`, `hold`, `release` and so on, and raises on anything else. `BlockingPlayer` (:186) blocks `play` on an Event (`entered`, `release`). This is the model for "the set never waits behind a running play" with a blocked ui-player.
  - Fixture data: `MENU_DATES`, `menu_lookup(iso, shownum)` returns `("GratefulDead", f"Venue of {iso}")` (:233), `menu_snapshot()` builds `adapters.Snapshot(dates, {d: ("Grateful Dead",)}, {d: tapes}, years)` (:241). Every date has one artist (GratefulDead). **Two bands on one date and a second band's dates need a new snapshot in `test_this_day.py`.** `MENU_TWO = "1969-03-05"`.
  - The Controller takes `today` as a seam, set in `MenuRig` to 2026-05-08. THIS DAY tests can pass `extra={"today": ...}`, but `MenuRig.__init__` already passes `today=`. Passing `today` in `extra` would be a duplicate keyword (a `TypeError`), so a test must construct its own `Controller` or the rig must be changed. That is a trap, not a design.
- **App tests** (`test_ui_app.py:610` `make_app(renderer, clock, builder=None, settings=None, **over)` builds `app_mod.App(...)` never started, and `app._snap = flow_snapshot()`; `open_dial(app)`; `select(app)`). `test_ui_menus.py:113-120` `th_make_app` adds `run=ThSudo()` (`FakeSudo`), `restart=ThRestart()`, and `settings_path` and `state_path` in a tmp folder. `HOME` is a tmp dir per test through the autouse `th_tmp_home` fixture (:104-110). `th_workers(app)` (:167) starts only the `ui-player` and `ui-menu` threads, for the few tests that need them. `test_best_tape_app.py:240-258` builds an app with `state_path` and `settings_path` under `tmp_path`, and has a `drain(app)` for the inbox.
  - **Settings save model:** `test_visuals__the_choice_is_saved...` (`test_ui_menus.py:1811-1820`) writes a `ui.json` with extra keys, calls `app._do_visuals(False)` directly, and asserts the other keys stay and `settings.load(path)` reads the new value. It is the model for the `tour` save and `_do_*` tests. The failing-save variant is at `:1823`.
  - `threading` is used only where the thread itself is the subject (the `r1` tests in `test_ui_app.py`, `ThreadPlayer` in menus).
- **Plan shape used by best-tape.**
  - `plans/best-tape/validation/plan.json` is `{"contract":"mason-validation/1","feature":..., "checks":[...]}`.
  - V1 is `kind:"script"`, `run:["python3","plans/best-tape/validation/v1-best-tape-tests-pass.py"]`, `target_free:true`.
  - Its `before` is `{expect:"fail", signature:"V1: no test passed from test/test_best_tape.py"}` and its `after` is `{expect:"pass"}`.
  - Its `pass_control` runs the script with `--xml plans/best-tape/validation/v1-planted-pass.xml`, `from:"base-output"`.
  - `timeout_s` is 640.
  - H1-H5 are `kind:"human"` with `look_at` and `pass_when`.
  - The script lives beside the plan with `no_network.py` and `v1-planted-pass.xml`. It carries `REQUIRED` (the new test file module names). It must edit `REQUIRED = ("test_this_day",)` to name `test/test_this_day.py` instead.
  - The environment: it runs `~/.venvs/gizzstream/bin/python -m pytest test/ -p no:cacheprovider -p no_network --junitxml=<tmp>/junit.xml`.
  - It uses a temp HOME and TMPDIR, `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH=<validation dir>`, `GIT_ALLOW_PROTOCOL=file` and only `PATH, LANG, LC_ALL, LC_CTYPE` of the caller's env. The git check (`need_git`) is because updater tests use a real git.
  - Skipped counts as a failure there. A missing venv, git or raqm gives exit 2 ("could not be evaluated"). A `segno` or raqm error gets a hint.

## Risks and traps

1. **`main_rows`'s signature and `[3]`-style indexes** are pinned in tests (see item 4). Thirteen-plus tests use `nav_to`/`th_goto` by name, which is safe once `NAV_ROWS` and `TH_ROWS` are updated. The hard-coded ones (`:419-423`, `:687`, `:666`, `:673`, `:658`, `:682-683`) are not.
2. **`test_nav__muted...` (`test_ui_menus.py:414-423`)**: with muted THIS DAY/VOLUME rows the "knob steps over muted rows" behaviour must be re-pinned. The existing test uses a one-tape date, where TAPES is muted. The rig's today is 2026-05-08, and the dates in `MENU_DATES` that match "May 8" are 1972-05-08 and 1977-05-08, so in the rig THIS DAY is not muted. The `count("muted") == 1` assertion at `:682` breaks if VOLUME is muted on Sonos, or THIS DAY with 0 shows, in the same call.
3. **A new reference needs its name in five places:** `ui_samples.SCREENS`, `test_ui_screens.SCREEN_NAMES` and its `61` count (`:543-544`), the `67 pictures` and `67`-line asserts (:1886, :1910, :1914), a `References:` line in a `screens.py` docstring (`:578`), and the PNG itself in `test/reference/ui/screens/` (the exact-files test at :548).
4. **`MAIN_ROWS` is a hand-typed sample** (10 rows, no UPDATE). The S10 references change only if this sample changes. The brief's "S10 references change only where the new rows show" therefore depends on editing `MAIN_ROWS`, not on the code.
5. **Tolerant compare.** Parity passes under a mean of 2 and fewer than 10 pixels over 24, so a small drawing change can pass without regenerating. The tool's own "differs" test is exact. Regenerate by name to be safe.
6. **`MenuRig` already passes `today=`**, so `extra={"today": ...}` collides. The shared rig pins today at 2026-05-08. THIS DAY tests would either build their own `Controller` or use `MenuRig`'s date.
7. **FakeMPV `properties` dict** accepts any property. `command()` raises on anything but `loadfile`, so a volume test that goes through a command, not `volume =`, fails in the fake.
8. **The venv needs raqm** for the reference tests. Without it `--update-references` refuses (exit 2), the parity tests call `need_raqm()`, and the validation script prints a hint. The V1 script judges any skip as a failure.
9. **Suite time.** About 190 s at 3046-3342 tests, so a close limit cannot be met in one executor call. The brief's `Close limit` line is the same as best-tape's.
10. **A write into `test/reference/ui/screens/` by script** is likely to hit the brief's ruling 6 (a denied scripted file change is made once with Edit or Write). PNGs cannot be written with Edit or Write, so the owner or orchestrator should plan for this.

Files, all absolute:
- /Users/drayensor/dev/gizzstream/timemachine/ui/screens.py
- /Users/drayensor/dev/gizzstream/timemachine/ui/menus.py
- /Users/drayensor/dev/gizzstream/tools/render_screens.py
- /Users/drayensor/dev/gizzstream/test/ui_samples.py
- /Users/drayensor/dev/gizzstream/test/ui_fakes.py
- /Users/drayensor/dev/gizzstream/test/conftest.py
- /Users/drayensor/dev/gizzstream/test/test_ui_menus.py
- /Users/drayensor/dev/gizzstream/test/test_ui_screens.py
- /Users/drayensor/dev/gizzstream/test/test_ui_render.py
- /Users/drayensor/dev/gizzstream/plans/best-tape/validation/plan.json
- /Users/drayensor/dev/gizzstream/plans/best-tape/validation/v1-best-tape-tests-pass.py
- /Users/drayensor/dev/gizzstream/plans/best-tape/validation/no_network.py
- /Users/drayensor/dev/gizzstream/plans/best-tape/validation/v1-planted-pass.xml
