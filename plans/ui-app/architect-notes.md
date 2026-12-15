# Architect notes: ui-app (first dispatch)

For the spec writer (second architect dispatch, after the owner answers `MEMO.md`). These are
implementation decisions already made, each with a one-line reason. They go into
`AMENDMENTS.md` as D-n entries when the spec is written. Memo choices are not repeated here.

## Decisions made

1. **Date logic is reimplemented, not moved.** `adapters.DateModel(dates_by_iso, years)` with
   `turn(knob, steps)`, `next_show()`, `today_in_history()`, clamping month 1..12, day 1..31,
   year min..max with no wrap; a parity test runs it and `controls.date_knob_reader` (fake
   encoders, `conftest.py` archive) over the same turn sequences. Reason: classic keeps its
   state in the encoders' `steps` and `_skip_empty_dates` writes back into them; a move needs a
   write-back shim on every classic path, which ruling 5's fallback exists to avoid.
   `controls.py` changes only for `with_screen`.
2. **Module pick is a pure function.** `config.pick_ui(optd) -> (name, warning|None)`;
   `MODULE` is checked first and `UI` applies only when `MODULE == "livemusic"`; exact,
   case-sensitive `"gizz"`/`"classic"`; missing key = classic; anything else = classic plus a
   warning. `main.py` imports `timemachine.ui.app` lazily inside `main()`. Reason: `main.py`
   cannot be imported in a test (argv parse, options rewrite).
3. **`tools/ui_switch.py`** reads `config.OPTIONS_PATH`-equivalent path (`$HOME/.timemachine_options.txt`)
   without importing `config`, sets `UI`, writes `json.dump(indent=1)` to a temp file in the same
   folder and `os.replace`s it; a missing file becomes `{"UI": value}`. Restart is exactly
   `["sudo", "-n", "systemctl", "restart", "--no-block", "timemachine.service"]` through an
   injectable runner; a non-zero result prints the installer hint and exits 1, key kept.
   Reason: `save_options` drops unknown keys and needs `COLLECTIONS`.
4. **Board order.** `Time_Machine_Board(mdy_bounds=None, ..., with_screen=False)` at start;
   `setup_knobs([(1,12),(1,31),(0,num_years)])` once the archive is loaded; `GpioInput` built
   after that. Controls on S01 to S03 are therefore not wired (the design gives them none).
5. **Player adapter.** `adapters.PlayerAdapter` wraps both players for the app: `progress()`
   reads `get_prop("time-pos"/"duration"/"pause")` on the jack; on Sonos a new non-network
   `SonosPlayer.progress()` returns the position and duration stored by the last kept poll plus
   the time of that read (the app interpolates). Not via `get_prop`, so classic sees nothing new.
   `GD.py` gets only `jump_to` (clamp to `0 <= i < len(playlist)`, no-op if current, else
   `seek_to(i, 0.0)`).
6. **Stall / `OFFLINE`.** The player worker reads `progress()` every 1 s when no command is
   queued; the app shows `OFFLINE` when playing and the position has not moved for over 3 s.
7. **"20 s with no audio"** is an app-thread timer against the injected clock, never inside a
   player call (`GD.play` can block without limit).
8. **Archive lock.** The app passes its own `threading.Lock()` to `Archivary_Updater` and never
   takes it; Dial data (show days, year counts) is a snapshot built on the loader worker.
   Reason: the updater holds the lock across network calls (R1). `Archivary.dates` not
   refreshing after an update is existing behaviour, noted in REPORT.
9. **Updater state stand-in.** `adapters.UpdaterState` gives `Archivary_Updater` the
   `date_reader.archive` and `get_current()` it reads; not `controls.state`, which writes `config` globals.
10. **Saved state parity.** The app reads `etree_state.json` at boot to place the Dial on the
    last show (no auto-play) and writes it about every 5 s in the same format
    (`sonos.state_to_save`), so switching `gizz`/`classic` keeps the last show.
11. **Hold labels.** Labels only on S04 and S06/S07: Play, Day, FFwd/Rew (only with a show
    loaded), Select (only with 2 or more tapes on the dialled date). `None` on Ambient (R10
    "acts at once"), S14 (wake at once), notices, Travel, Boot.
12. **Screen token** = state name plus a counter bumped on every app screen change (not on
    progress posts); events whose `screen` no longer matches are dropped (R11).
13. **S14 audio.** On the 60-min idle sleep with the jack player, set the audio device to
    `"null"` as classic does; `GD.play` already resets it. Day-hold sleep leaves audio alone.
14. **Pause during Ambient.** Post `Closing`, then the paused `Spin` once Closing's 12 frames
    are done (0.6 s app timer); a paused `Spin` would otherwise cut Closing short.
15. **Pre-built keying.** A pre-built transition is built for the exact `ShowView` the app will
    post, and the app posts that view: Landing for track 1 at `frac=0`; Opening for the view
    predicted at its planned start and one start angle (`_OpeningRun` uses the bytes only if
    the held angle equals the built one, else live per frame); Closing rebuilt on track change
    and at most every 10 s during Ambient (the `Spin` after it carries the true view). Holder is
    `field(compare=False)` on the request; missing bytes fall back to live per frame; a cancel
    flag drops it on show change. Frame shape `Frame(image=<live callable>, ready=(bytes,))`;
    first frame and hold-bar frames stay live.
16. **Fonts across threads.** `theme._fonts` becomes a per-thread cache (`threading.local`),
    same pixels. Reason: the builder thread and the renderer would share FreeType faces.
17. **Tiers.** Requests gain `moves_tier = False` (Landing, Opening, Closing, ShutDown);
    `_Tiers.enter(name)` on `_begin` keeps a per-name index and resets the window on a kind
    change; short transitions run at the tier of the animation before them and never add samples.
18. **Push cost.** Cache the Bayer tile per `(h, w, x%4, y%4)` and cut float64 temporaries in
    `viz.to_panel`, byte-identical (all strip tests prove it); pre-built frames stored in panel
    order and pushed without the `rot90` copy. The PWM-below-1.0 question is an owner
    measurement (H5) reported in REPORT.
19. **Brightness.** `Display` and `tools/ui_demo.py` default 0.65; `test_ui_render.py:3658`
    and `docs/UI.md:484, 527, 550` change with it.
20. **Testability.** `App` takes an injected clock, renderer, player factory, board, settings
    path and `get_ip`, and exposes `handle(event)` and `step(now)` so tests drive it without
    threads; real threads only in the R1 test (a released `Event`, no sleep over a few ms).
    Fake board/`Gpio` move from `test_ui_input.py` into a shared helper under `test/`.
21. **Sonos window tests live in `test/test_ui_app.py`** with a lagging `Speaker` subclass
    imported from `test_sonos` (as `test_sonos_buttons.py` does), so `test_sonos.py` stays
    byte-unchanged and "every existing Sonos test passes unchanged" is literal. Window
    compares `clock() - sent_at < SKIP_TRUST_SECONDS` (strict) for the 5.0 s `World.press` margin.
22. **Takeover inside the window.** `_settle` clears the window under `_book` when a poll reads
    a takeover (any state), so the next command reads the room as today.
23. **Month notice fit.** The engineer renders it once; if the hint is cut, that is a
    route-back in `AMENDMENTS.md`, not a silent rewording.
24. **Import bound test.** `test_ui_app.py` adds an AST test: only `app.py` and `adapters.py`
    (and `states.py` if split) import from outside `timemachine/ui/`; `ui/__init__.py` stays one
    docstring (new modules named in it only).

## V1 test keys (brief bullets, `test_<key>__<detail>` in `test/test_ui_app.py`)

`switch`, `no_clash`, `flow`, `r1`, `r9`, `sonos_window`, `d106`, `holds`, `ambient`,
`settings`, `prebuilt`, `tiers`; plus `date_parity` (decision 1) and `notices` (memo 6).

## Spec form reminders

- `release:` lines exactly as the brief's Work section; `docs/` stays a folder prefix (never
  `docs/Trixie Setup.md` by name); `Ungated: none`; `test-file: test/test_ui_app.py`;
  `size: standard`; `build-type: feature`; brief pin front-matter.
- `ui/theme.py`, `ui/viz.py`, `ui/render.py`, `ui/anim.py`, `ui/display.py` are touched under
  `release: timemachine/ui/` (decisions 15 to 19).
- Docs tests: `docs/UI.md` keeps exactly one python block and none in "Input model".
