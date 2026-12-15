# Plan: ui-app

This is the order of work for `plans/ui-app/spec.md`. The spec says what; this says who, where and in what order.

Each build task is one engineer dispatch, sized for one run of about 60 turns. An engineer who runs short of room stops at a green state and reports what is left. The orchestrator then starts a new dispatch for it.

**Check**, from the repo root: `~/.venvs/gizzstream/bin/python -m pytest test/ -q`, with no failure and no skip.
- It takes 87 to 104 s today.
- Run it once, in the foreground, at the end of a task.
- While working, run only the task's own tests: `-k <key>` on `test/test_ui_app.py`, plus the existing file the task touches.

**One checkout, so one test run at a time** across all tracks. The orchestrator says whose turn it is.

**What can run in parallel** (no shared file except the key sections of `test/test_ui_app.py`, D-40). After T3:
- Track A: T4.
- Track B: T5, then T10.
- Track C: T6, then T7, then T9a, then T9b.
- Track D: T8, then T9c (T9c also waits for T9b).

T11 and T12 follow Track B and T6. T13 waits for T4, T9c and T12. T14 runs after T13.

**Tests.**
- Test names are `test_<key>__<detail>`, with the keys and least counts of spec section 4.
- Each task writes only under its own key headers in `test/test_ui_app.py`.
- Before each Edit to that file, Read it again. A stale-file error is retried after a fresh Read. It is not a denial.
- The validation sees only names, counts and results. So for each key, the engineer makes the deliberate break below, sees a test fail, and reports per key: the break, the test that failed, and that nothing of it is left.
- A break is made only with `monkeypatch` or in a copy under `tmp_path`, never by editing a file in the repo.
- No real sleep over 10 ms. Drive `Controller.handle`/`step(now)` with the fake clock.
- `test/test_ui_app.py` alone takes at most 20 s.

**Every engineer reads:**
- In full: the spec, `AMENDMENTS.md`, the brief, the memo, `docs/ARCHITECTURE.md`, `docs/UI.md` ("Input model", "Rendering") and `agents/MEMORY.md`.
- Its task's discovery notes: `discovery-notes-wiring.md` (T4, T10, T13), `-players.md` (T5, T10), `-render.md` (T6 to T9c), `-flow.md` (T11, T12) and `-tests.md` (all).

**Rules for every engineer:**
- Code comments say why. They carry no spec, memo, plan or amendment numbers (`GZ-D-###` is allowed).
- **No engineer opens `update.sh`: it holds an API key.** No test or tool reads the real options file or runs the real `sudo`. Set `HOME` to `tmp_path`.
- Fakes raise on anything they do not implement. Import-order tests run in a child process. A "nothing sent" test must be shown to fail. Import `config` before `utils`.
- Log network errors by type and code, never their text.
- If auto mode or a hook denies a step, stop. Write `denied: <step>` in `AMENDMENTS.md`, and report the denial word for word. Do not redo the step with another tool (ruling 15).
- Engineers leave their changes uncommitted. Close makes the commit.

## Tasks

| # | Task | Files | Requirements | Done when | Risk and watch-for | Owner | After |
|---|---|---|---|---|---|---|---|
| T0 | Validation plan and its pin (reserved) | `plans/ui-app/validation/`, the pin line in `spec.md` | spec 4, 10 | `validate.sh pin ui-app` succeeds | A second architect dispatch. Not part of this plan's writing | architect | - |
| T1 | Review the spec and this plan | none | all | Findings settled or answered in `AMENDMENTS.md` | Read 2.1, 2.2, R6, R7, R12 and section 9 most closely | reviewer | T0 |
| T2 | **Owner approves** the spec | none | all | Approval recorded by the owner | Card: B1 to B4, section 8, `card-items.md`. No code before this | owner | T1 |
| T3 | Scaffold: shared fakes, the test file, import bound | `test/ui_fakes.py` (new), `test/test_ui_input.py`, `test/test_ui_app.py` (new, one header comment per key of spec 4), `timemachine/ui/__init__.py` | R16 | Check; `import_bound`; the `test_ui_input.py` test count is unchanged | Move `make_board`/`Gpio` (`test_ui_input.py:1069`, `:1120`) and re-export the same names. Add the recording renderer, a blocking player (an `Event`, never a sleep) and the app clock. `__init__` stays one docstring statement and gains no text "ui.input". Reword its last line, "The classic UI uses only the press guard in input.py", which becomes false (D-56) | engineer | T2 |
| T4 | Switch and board | `timemachine/config.py`, `timemachine/main.py`, `timemachine/controls.py`, `tools/ui_switch.py` (new) | R1, R2 (board side) | Check; `switch` (9); `no_clash` first 2 cases | `main.py` cannot be imported in a test, so test `pick_ui`. `controls.py` gains no import (`test_ui_render.py:258`, `test_ui_input.py:1772`). `calibrate.py`, `connect_network.py` and `m78rpm.py` keep the default. `ui_switch.py` does not import `config` | engineer | T3 |
| T5 | Sonos trust window and `jump_to` on both players | `timemachine/sonos.py`, `timemachine/GD.py` | R5 (player side), R6 | Check; `sonos_window` (10); the `r9` GD and Sonos cases; `test/test_sonos.py` byte-unchanged (`git diff --quiet test/test_sonos.py`) | Hook points: `_step` `:832-850`, `_fseek` `:873-879`, `_settle` `:698-717`, `_apply` `:719-754`. Use the strict `<`. `test_poll__just_after_a_command_is_thrown_away` (`:2501`) must pass. Subclass the seekable fake speaker (`test_sonos.py:981`) to lag 3 s. `progress()` reads only stored fields. `seek(track=)` is 0-based. `jump_to` takes `_step`'s branches (armed, ended, `_must_reload`, takeover). The stale set (D-45) needs the reversal test | engineer | T3 |
| T6 | Settings, overrides, fonts | `timemachine/ui/settings.py` (new), `timemachine/ui/theme.py`, `timemachine/ui/scenes.py`, `timemachine/ui/viz.py` (`show_scenes` only) | R11 | Check; `settings` (7); every `test_ui_screens.py` and `test_ui_engine.py` test passes | `set_overrides(None)` restores today's pixels, and a test fixture resets it. Scene names are checked against `viz`'s table | engineer | T3 |
| T7 | Push cost and brightness | `timemachine/ui/viz.py` (`to_panel`), `timemachine/ui/display.py` (default only), `tools/ui_demo.py` (default only), `docs/UI.md` (`:484`, `:527`, `:550` only), `test/test_ui_render.py` (D-41 lines only) | R14 (`to_panel`), brightness of R11 | Check; `push_cost` first and last cases; all strip tests; existing assert changes, all in `test_ui_render.py` (D-41): `new_display` (`:69-73`) gains `kwargs.setdefault("brightness", 0.8)` so the light asserts at `:558-573`, `:693-703`, `:811-1765`, `:3177-3274` stay unchanged; `test_demo_flags` rows `:3461`, `:3463`, `:3464` read `"0.65"`; `:3658` reads `brightness 0.65`. No other existing assert changes | Byte-identical, or revert. **Apply the `Display` default and the `new_display` change together, in one step, then run `test/test_ui_render.py` and report it green before T8 runs any test** (same checkout). **Measurement for REPORT item 5:** on the Mac, time `viz.to_panel` + pack + `rot90` against `pi_bench`'s pre-made `push_rotated`, 200 frames each, before and after. Put the numbers in the task report | engineer | T6 |
| T8 | Tier per animation | `timemachine/ui/render.py` (`_Tiers`, `_begin`, `_count_for_tier`), `timemachine/ui/anim.py` (`moves_tier` only) | R13 | Check; `tiers` (3); `test_ui_render.py:1179-1276` pass unchanged | Crossfade frames add no samples. A short transition after a slow scene keeps the tier in force | engineer | T3 |
| T9a | Panel bytes | `timemachine/ui/display.py` (`pack_panel` only) | R14 (panel) | Check; `push_cost` middle case (`push_rotated(pack_panel(im, rotation))` = `push_image(im)`, wire and `shown`, 4 setups); `test_display_imports_light` unchanged | `viz` imported inside `pack_panel`. Pure, no state touched, so the builder thread may call it | engineer | T7 |
| T9b | Builder | `timemachine/ui/prebuild.py` (new) | R12 (holder, builder) | Check; `prebuilt` cases: bytes = live for each kind, built off the renderer thread, cancelled on show change | Builds only the art-only frames of R12's table, from `screens.playing(..., ui=0, k)` at the table's angles. `Builder(rotation)` and `Prebuilt(..., rotation)` pass it to `pack_panel` (D-53). Own font cache (D-16). One frame per step, 5 ms yield | engineer | T6, T9a |
| T9c | Renderer use and demo | `timemachine/ui/anim.py` (`pre`, `Frame.panel`, `Opening.align`, `_OpeningRun` snap), `timemachine/ui/render.py` (panel push, `_defer` angle wait), `tools/ui_demo.py` | R12 (runs, push, Opening wait) | Check; the other `prebuilt` cases (10 in all); the A3, A13 and A14 strips and `test_strip_parity` with bytes injected; `ui_demo` tests (`test_ui_render.py:3336-3670`) pass | The panel frame keeps a lazy `image`; the panel path skips a bar, a first frame and `ROWS`. Holders use `compare=False`, or `newest wins` treats equal requests as different. `_defer` reads `shared[ANGLE]` on the renderer thread only. **Measurement for REPORT item 4:** `tools/ui_demo.py --no-panel` and `--no-panel --live` on the Mac, the per-transition draw ms (mean and worst) and the bytes held per transition, in the task report | engineer | T8, T9b |
| T10 | Adapters and the archive hook | `timemachine/ui/adapters.py` (new), `timemachine/Archivary.py` | R15, R3 (progress) | Check; `date_parity` (4); the progress callback is called with `(done, total, count)` and classic passes none | Hook at `GDArchive.load_tapes` (`:1802-1821`). `DateModel` does not import `controls`. The parity test drives `date_knob_reader` with fake encoders and the `conftest` archive. `PlayerAdapter` uses only `jump_to`, `progress`, `get_prop` and the existing calls. Add `OwnedLock` (D-54); T13 writes its `r1` test | engineer | T5 |
| T11 | Controller: boot, Dial, Travel, Playing, skips | `timemachine/ui/states.py` (new) | R3, R5 (screen side), 2.1 | Check; `flow` (except record_health and the real-renderer case), `r9` (screen cases, Rew on track 1 → `jump_to(0)`, FFwd ×1 and ×3 on the last track → no call and no screen change, D-55) | No OFFLINE while a call is in flight (D-48). Post Dial detents with `knob=True`. Drop events with a stale `screen`. Pure: no thread, no sleep, no import outside `timemachine.ui` | engineer | T6, T10 |
| T12 | Controller: holds, sleep, Ambient, notices, hold-bar quiet | `timemachine/ui/states.py` | R7 to R10 | Check; `d106` (4), `holds` (6), `ambient` (7), `notices` (6) | Ambient off only for the name `"Ambient"`. Render the Month notice once; if it is cut, write a route-back (D-23) and go on | engineer | T11 |
| T13 | App wiring and threads | `timemachine/ui/app.py` (new) | R2 (app side), R3 (record_health, saved state), R4, 2.2 | Check; `r1` (4, with the `OwnedLock` case); `no_clash` last 2 cases; `flow` real-renderer and record_health cases; the `prebuilt` app-flow hits pass with the real builder | Daemon threads, named. `on_slow_scene` only queues. Pass `scr=None` and `OwnedLock(archive_lock)` to `Archivary_Updater` (D-54); loader and player reads hold it, `ui-app` never does (D-47). Nothing in `ui/` imports `livemusic` | engineer | T4, T9c, T12 |
| T14 | Docs | spec 3.11 paths | ruling 14 | Check, naming these docs tests: the single-python-block and `input.py` row tests (`test_ui_input.py:1805-1832`), `test_init_is_docstring_only` (`test_ui_engine.py:137-143`) | `docs/UI.md`: one python block, none in "Input model", the `input.py` row still ends `\| exists \|`. The 0.8 lines were changed in T7. No branch names. Cite `docs/Trixie Setup.md` only by folder in commands | engineer | T13 |
| T15 | Code review | none | all | Findings settled | Check R6 against the classic paths, and that `test_sonos.py` is byte-unchanged | reviewer | T14 |
| T16 | Validation | `plans/ui-app/validation/results/` | spec 4 | V1 passes | Quit Docker first (brief) | validator | T15 |
| T17 | REPORT and Close | `plans/ui-app/REPORT.md` | brief list | Close passes | REPORT sources below | orchestrator | T16 |

## Deliberate breaks (monkeypatch or a `tmp_path` copy only)

| Key | Break | Expected failure |
|---|---|---|
| `switch` | `pick_ui` lower-cases `UI`; `ui_switch` adds `"--now"` to the argv | the `Gizz` case; the exact argv |
| `no_clash` | the board ignores `with_screen` | "no screen built" |
| `flow` | the 20 s timer set to 200 s | 20 s → S18 |
| `r1` | the handler calls the player directly | under 5 ms |
| `r9` | the worker sends each tap at once | one `jump_to(+5)` |
| `sonos_window` | `SKIP_TRUST_SECONDS = 0` | three `next()` reach +3 |
| `d106` | the quiet flag never set | nothing posted while the bar is up |
| `holds` | the hold policy returns `None` for Select | Select hold → Tapes |
| `ambient` | the slow guard ignores the name | `"Travel"` does not turn ambient off |
| `notices` | the S17 timer at 40 s | S17 4 s |
| `settings` | `save` writes in place | atomic write |
| `prebuilt` | the builder skips the dither | bytes = live |
| `tiers` | `enter` does not reset the window | Spin at 20 fps from frame 1 |
| `push_cost` | the Bayer cache key drops `x%4` | byte-identical |
| `date_parity` | `DateModel` wraps the month | clamp, no wrap |
| `import_bound` | a copy under `tmp_path` of `states.py` imports `config` | the AST bound |

## Where REPORT.md's answers come from

| Brief item | Source |
|---|---|
| 1 States | spec 2.1, checked against `states.py` |
| 2 Threads | spec 2.2, checked against `app.py` |
| 3 Date logic | AMENDMENTS D-1 and the `date_parity` tests |
| 4 Pre-built | T9c report: how each is built, bytes held, Mac timings live vs pre-built (`ui_demo --no-panel` with and without `--live`); unit 1 numbers come from H5 |
| 5 Push cost | T7 report and H5 |
| 6 Pi commands | the brief's H commands and `docs/Trixie Setup.md` "Trying the new screen" |
