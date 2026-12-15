# Plan: ui-menus

This is the order of work for `plans/ui-menus/spec.md`. The spec says what; this says who, where and in what order.

Each build task is one engineer dispatch, sized for one run of about 60 turns. An engineer who runs short of room stops at a green state and reports what is left; the orchestrator starts a new dispatch for it.

**Check**, from the repo root: `~/.venvs/gizzstream/bin/python -m pytest test/ -q`, with no failure and no skip.
- Run it once, in the foreground, at the end of a task.
- While working, run only the task's own keys (`-k <key>` on `test/test_ui_menus.py`) plus the existing files the task touches.

**One checkout, so one test run at a time** across all tracks. The orchestrator says whose turn it is.

**What can run in parallel** (no shared source file). After T3:
- Track A (`states.py`, `menus.py`, `app.py`): T6, T7, T8, T9, T10, T11a, T11b, T12 in that order.
- Track B: T4, then T5 (T10 waits for both).
- Track C: T13 (classic).
T14 waits for every code task.

**Tests.**
- Names are `test_<key>__<detail>`, with the keys and least counts of spec section 4.
- Each task writes only under its own key headers in `test/test_ui_menus.py`, and changes old pins only at the lines AMENDMENTS "Tests updated" lists for it.
- Before each Edit to a shared test file, Read it again. A stale-file error is retried after a fresh Read; it is not a denial.
- For each key, make the deliberate break below, see a test fail, and report the break, the failing test, and that nothing of it is left.
- A break is made only with `monkeypatch` or in a copy under `tmp_path`, never by editing a repo file.
- No real sleep over 10 ms. Drive `Controller.handle`/`step(now)` with the fake clock. `test/test_ui_menus.py` alone runs in at most 25 s.

**Every engineer reads:**
- In full: the spec, `AMENDMENTS.md`, the brief, the memo, `docs/ARCHITECTURE.md`, `docs/UI.md` ("Input model", "The app") and `agents/MEMORY.md`.
- Its task's discovery notes: `discovery-notes-menus-ui.md` (T3, T7 to T10), `-players.md` (T5, T6, T10), `-system.md` (T4, T8, T9), `-render.md` (T11a, T11b, T12), `-classic.md` (T13, T14).

**Rules for every engineer:**
- Code comments say why. They carry no spec, memo, plan or amendment numbers (`GZ-D-###` is allowed).
- **No engineer opens `update.sh`: it holds an API key.** No test or tool reads the real options file or runs the real `sudo`; set `HOME` to `tmp_path`. Do not quote option values or device log lines; do not commit `plans/classic-fixes/speaker-menu-log.txt`.
- Fakes raise on anything they do not implement. Import-order tests run in a child process. A "nothing sent" test must be shown to fail. Import `config` before `utils`.
- Log network errors by type and code, never their text. No room name, Wi-Fi name, IP or MAC in a log line.
- Keep to the brief's "Limits on the shared files" (spec header).
- **If auto mode or a hook denies a step, stop.** Write `denied: <step>` in `AMENDMENTS.md`, report the denial word for word, and do not redo the step with another tool (ruling 17).
- Engineers leave their changes uncommitted. Close makes the commit.

## Tasks

| # | Task | Files | Requirements | Done when | Risk and watch-for | Owner | After |
|---|---|---|---|---|---|---|---|
| T0 | Validation plan and its pin (reserved) | `plans/ui-menus/validation/`, the pin line and listing in `spec.md` | spec 4, 10 | `validate.sh pin ui-menus` succeeds | Second architect dispatch; not part of this plan's writing | architect | - |
| T1 | Review the spec and this plan | none | all | Findings settled or answered in `AMENDMENTS.md` | Read 2.1, R7, R12, R13 and section 9 most closely | reviewer | T0 |
| T2 | **Owner approves** the spec | none | all | Approval recorded by the owner | Card: B1 to B11, section 8. No code before this | owner | T1 |
| T3 | Scaffold | `test/test_ui_menus.py` (new, one header comment per key), `test/ui_fakes.py`, `timemachine/ui/menus.py` (new, docstring and `next_row`), `timemachine/ui/optionsfile.py` (new, empty module docstring), `timemachine/ui/__init__.py` | R1 | Check; `import_bound` (2) | Add `MenuRig`, fake discovery, fake Info readers, a sudo runner and a restart hook that record calls. `__init__` stays one docstring with no text `ui.input` (`test_ui_app.py:3619-3626`, `test_ui_engine.py:137-143`) | engineer | T2 |
| T4 | Options helper, saved state, default UI | `timemachine/ui/optionsfile.py`, `timemachine/config.py`, `tools/ui_switch.py`, `timemachine/ui/adapters.py` (`save_state` only), `test/test_ui_app.py` (`:65-67`, `:86-90`) | R5, R11 (config side) | Check; `options` (8), `default` (4); `test_ui_app.py:101-189` and `:1084` pass unchanged | `ui_switch.py` imports nothing from `timemachine` (`:186`); `fsync` before `os.replace`; temp in the realpath's folder; `config.save_options` untouched | engineer | T3 |
| T5 | Sonos discovery and close | `timemachine/sonos.py` (`find_rooms`, `SonosPlayer.close`, `_deliver`) | R7 (player side) | Check; `discovery` (3); the closed-player case of `speaker`; `test/test_sonos.py` passes unchanged | No change to `_step`, `_settle`, `_apply`, the poller, takeover or `SKIP_TRUST_SECONDS`. `choose_speaker` (classic) keeps its result. Callback runs on the search thread: it only calls the given function | engineer | T3 |
| T6 | Skip rule | `timemachine/ui/states.py` (`COALESCE`, `JUMP_WINDOW`, `_flush_skip`, `call_done`, `_step_play`, `on_position`), `test/test_ui_app.py` (R9 sites) | R12 | Check; `skips` (7) | The spaced case (0.7 s presses, 3.5 s jumps, D-164) must fail on today's code (show it); with `COALESCE` 0.6 the 0.5 s cases are one burst. Reuse `LagSpeaker` and `lagged` (`test_ui_app.py:1703`, `:1736`). Rew uses the same window | engineer | T3 |
| T7 | Menu core | `timemachine/ui/menus.py`, `timemachine/ui/states.py` (states, Month, origin, `show` flags, `show_notice`, `month` removed), `timemachine/ui/screens.py` (`main_menu` muted row only), `test/test_ui_app.py` (month notice sites) | R2, R3, R4, R11 (notice) | Check; `nav` (14), `music` (5), `rows` (4); `test_ui_screens.py` passes (references unchanged) | Post S10 from Ambient as a cut. Stale tokens dropped. Every level has no HOLD row. Rows with no action yet (ARTIST to SHUT DOWN) emit their commands; T8 to T10 wire them | engineer | T6 |
| T8 | Worker, hooks, Random, Tapes, Visuals, Restart and Shut down | `timemachine/ui/app.py` (`ui-menu`, inbox, `App(restart, run)`, `visuals`, `power`), `timemachine/ui/menus.py`, `timemachine/ui/states.py` | R1, R8 (Random, Tapes, Visuals), R10 | Check; `threads` (3), `random_tapes` (3), `visuals` (4), `power` (7) | Commands queued behind `("save",)` on `ui-player`. Confirm emits `halt` (guarded `stop()`) at once; Restart emits `("power","reboot")` with it; Shut down emits `("power","poweroff")` only when `ShutDown` ends, as a separate step (D-160, D-168). A refusal wakes the backlight and sets `play_state` "stop", track 0, origin Paused (D-169); the `power` test pins it. D-115 needs `artists_of` (D-150) | engineer | T4, T7 |
| T9 | Info and Update | `timemachine/ui/adapters.py` (readers), `timemachine/ui/app.py`, `timemachine/ui/menus.py`, `timemachine/ui/states.py` | R8 (Info), R9 | Check; `info` (4), `update` (7); `git diff --quiet timemachine/updater.py` | Inject `get_ip`, clock and sleep; `follow_update` with a fake `run`; its `None` return is final "Update failed" (D-163). Readers time out at 5 s with a fake. `.latest_tag` read directly (no `controls` import in `ui/`) | engineer | T8 |
| T10 | Artist and Speaker | `timemachine/ui/app.py` (`switch`, `artist`, `_jack`), `timemachine/ui/adapters.py` (`PlayerAdapter` swap), `timemachine/ui/menus.py`, `timemachine/ui/states.py` | R6, R7 | Check; `artist` (7), `speaker` (12) | ALL BANDS per B9, D-159 and D-170 (with one band installed ALL BANDS is current, pinned in `artist`); S11c for it is `Boot(("ALL","BANDS"), ...)` with no collection; a guarded `stop()` before the restart hook (D-160). One jack player per process, seeded by the startup `GDPlayer`, setup helper shared with `default_player` (D-162); the one-jack test starts on the jack. SEARCH AGAIN hidden while searching. Old `stop` raising must not stop the switch. Restore order per D-138. `playlist-pos None` after the swap is not adopted. Every other option key kept | engineer | T5, T9 |
| T11a | Pre-build: frames | `timemachine/ui/prebuild.py` (new ranges, text keys), `timemachine/ui/anim.py` (Opening scene builder), `timemachine/ui/render.py` (rows 125-127 patch and text-key check at push), `test/test_ui_render.py` (three strips) | R13 (what is built, keys, patch, scene) | Check; the `transitions` cases: built equals live per kind, stale text key draws live, rows 125-127 patch exact, Opening scene equal; strips A3, A13, A14 on both paths; `test_strip_parity` | Pixels equal live or the frame goes live. If the scene byte test fails, Opening 14-21 stay live: write a decision and go on | engineer | T10 |
| T11b | Pre-build: moments | `timemachine/ui/states.py` (triggers), `timemachine/ui/app.py` (`_holder`), `test/test_ui_app.py` (pre-built sites) | R13 (when, one holder) | Check; `transitions` (8) with the remaining cases: Landing at Dial settle and at Select at the latest, date change drops the old Landing, Opening at Playing start, one holder per kind | One holder per kind. **Measurement for REPORT item 4:** `ui_demo --no-panel` and `--no-panel --live` on the Mac, draw ms per transition and bytes held | engineer | T11a |
| T12 | `ui_demo` numbers | `timemachine/ui/render.py` (`_Numbers`), `tools/ui_demo.py`, `test/test_ui_render.py` (`:3420-3470`, `test_demo_flags`) | R14 | Check; `demo` (2) | `--in-order` (D-157). Wait is the idle from one push to the next frame's start | engineer | T11b |
| T13 | Classic menu | `timemachine/livemusic.py` (`run_month_menu` only), `test/test_sonos.py` (`:3263` only) | R15 | Check; `classic` (5); `MenuRun`'s lift list unchanged | Inline try/except, no new top-level function; a guarded `stop()` in Shutdown and Restart after the `sleep(0.5)` and immediately before `os.system` (B10, D-171). Log the error type only; no room name. The no-room-name test reads only records with `funcName == "run_month_menu"`; `:1032` stays (D-161). Read `event_loop` (`:775-889`) and write two findings in the task report: the redraw after close, and whether its `save_state` (`:855`) can run between the `stop()` and `os.system` (does the menu hold `free_event`?) | engineer | T3 |
| T14 | Docs | spec R16 paths | R16 | Check, naming the docs tests of R16 | One `python` block in `docs/UI.md`, none in "Input model"; `## The menus` after `## The app`; no branch names. Include R16's line list: `CONTEXT.md:56`, `:64`, `:66`; `ARCHITECTURE.md` threads table (`ui-menu` row), `:38-39`, `:62` | engineer | T4 to T13 |
| T15 | Code review | none | all | Findings settled | Check the Limits, R1 (nothing on `ui-app`), D-138 and section 9 | reviewer | T14 |
| T16 | Test completion (Phase 9) | `test/test_ui_menus.py`, `test/ui_fakes.py` | spec 4 | Every key at its count; each break of the table below reported; the file within 25 s; Check | Fixes only tests and fakes; a code fault goes back to the orchestrator | engineer | T15 |
| T17 | Validation | `plans/ui-menus/validation/results/` | spec 4 | The plan's checks pass | Quit Docker first (brief) | validator | T16 |
| T18 | REPORT and Close | `plans/ui-menus/REPORT.md` | brief list | Close passes | Sources below | orchestrator | T17 |

## Deliberate breaks (monkeypatch or a `tmp_path` copy only)

| Key | Break | Expected failure |
|---|---|---|
| `import_bound` | a copy of `menus.py` under `tmp_path` imports `config` | the AST bound |
| `threads` | the `discover` command run inline on `ui-app` | handler under 5 ms |
| `nav` | `next_row` moves `steps` rows | one row per detent |
| `music` | opening S10 emits `pause` | no player command |
| `rows` | TAPES uses the playing date from the Dial | TAPES date from the Dial |
| `options` | `update_options` drops `fsync` | temp, `fsync`, replace order |
| `default` | `pick_ui` falls back to `"classic"` | no key runs gizz |
| `artist` | restart hook called before the state save | the order |
| `speaker` | the old `stop()` error re-raised | old `stop` raises still switches |
| `discovery` | `on_found` called only at the end | fires as names are read |
| `random_tapes` | `artists_of` returns the playing band | another band shown on Travel |
| `visuals` | `_ambient_due` (`states.py:775`) ignores the toggle | no Opening when off |
| `info` | a reader called on `ui-app` | never blocks `ui-app` |
| `update` | the IP wait skipped | "No network", no `run` |
| `power` | the argv gains `"now"` | exact argv |
| `skips` | `JUMP_WINDOW = 0` | `test_skips__spaced_0_7s_jumps_3_5s` |
| `transitions` | the text key ignores the track title | stale text draws live |
| `demo` | `built` counts holder frames, not pushes | built from the renderer |
| `classic` | the pause block put back (monkeypatched lift) | no `pause` command |

## Where REPORT.md's answers come from

| Brief item | Source |
|---|---|
| 1 Menu states | spec 2.1, checked against `menus.py` and `states.py` |
| 2 Speaker switch | spec R7, D-138, D-139 and the `speaker` tests |
| 3 Jump-back cause and rule | AMENDMENTS "Facts" first entry, D-141, T6 report (the 3.5 s case failing on the base) |
| 4 Pre-built | T11b and T12 reports (Mac timings live vs pre-built, memory held); H6 for unit 1 |
| 5 Classic "This box" | D-151, D-171, T13 report (lines changed, `event_loop` reading: redraw after close, and any save between `stop()` and `os.system`) |
| 6 Tests changed | AMENDMENTS "Tests updated" |
| 7 Pi commands | the brief's H commands and `docs/Trixie Setup.md` |
