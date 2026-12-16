# Plan: wifi-setup

Spec: `plans/wifi-setup/spec.md` (owns WHAT; requirements R1-R18). This file owns order and ownership only.
Gates (Standard): memo answered ("As recommended"); spec approval (C2) before T1; Phase 8 after validation.

## Prerequisite (before the first engineer runs tests)
- P0. `segno==1.6.6` installed in the Mac test venv: `~/.venvs/gizzstream/bin/pip install segno==1.6.6`
  (memo fact: it is absent today; without it every test that imports `timemachine.wifi.qr` fails to collect).
  Owner or orchestrator runs it once; engineers check with `~/.venvs/gizzstream/bin/python -c "import segno"`.
- Builds and test runs are one at a time in this checkout; parallel tasks below run their own test files only and
  queue for the full suite.

## Tasks (owner: `mason:engineer` unless noted; one dispatch each)

| Id | Title | Files (exclusive) | Pred. | Acceptance | Risk / watch-for |
|---|---|---|---|---|---|
| T1 | nmcli adapter, backup, QR, fakes | `timemachine/wifi/__init__.py`, `wifi/nm.py`, `wifi/backup.py`, `wifi/qr.py`, `test/wifi_fakes.py` (`FakeNmcli` and `FakeMachine`, their one home), `test/test_wifi_nm.py` | P0, C2 | R1, R5 (module part), R7 (nm part) green | `\:` escapes; `-e no -g`; never `check=True`; `NmError` text has no argv; `network_address(types, skip_dev)` |
| T2 | Web package | `timemachine/wifi/web/__init__.py`, `router.py`, `layout.py`, `server.py`, `web/setup.py`, `test/test_wifi_web.py` (imports `FakeMachine` from `test/wifi_fakes.py`) | T1 | R8 (page part), R9 green on `127.0.0.1:0` | Absolute form action to the bound address; Host compared with `:port` stripped; join on POST only; no password echo; server threads joined on `stop()` |
| T3 | Installer and unit | `timemachine/bin/trixie/install_service.sh`, `timemachine/bin/trixie/timemachine.service`, `test/test_updater.py` | C2 | R16 green; `bash -n` | Fake sudo exits 97 on unknown calls: extend `RULE_STEPS`; PATH holds only sed/dirname/cat, so add fake `dpkg`/`iw` and `head` to the rig tools; `iw`/`head` failure never aborts; leading-dot temp names |
| T4 | UI: menu row, confirm, setup screens, controller | `timemachine/ui/menus.py`, `ui/states.py`, `ui/screens.py`, `test/ui_samples.py`, `test/test_ui_screens.py`, `test/test_ui_menus.py`, `test/reference/ui/screens/*.png` | T1 | R11 (controller part, S21h and S21k), R12, R13, R14 (render part) green; 58 names = 58 PNGs | No `timemachine.wifi` import in ui/states, menus, screens; `_confirm_choose` explicit `wifi` branch; S10 PNGs re-rendered; raqm needed for PNGs; samples build the QR with `timemachine.wifi.qr` (no literal matrix); QR size from `len(matrix)` |
| T5 | Packaging | `setup.py`, `requirements.txt`, `DEVELOP.md`, `test/test_wifi_packaging.py` | C2 | R17 green | Do not touch `requirements.lock.txt`; keep `test_ui_engine.py`'s setup.py AST reader green |
| T6 | Setup state machine | `timemachine/wifi/setup.py`, `test/test_wifi_setup.py` (uses `test/wifi_fakes.py`; adds its own fixtures) | T1, T2 | R2, R3, R4, R5 (`address()` refresh), R6, R7, R8, R10, R11 (machine part, incl. RB5), R14 (matrix vs `segno.make`), R15 (`boot()`/`start_from_menu()`/`close()` part) green | Table rows via `step(now)` on `AppClock`; `boot()`/`start_from_menu()` via a fake `wait` that advances `AppClock` (never a real sleep); every wait goes through `wait(event, s)`; real `PageServer` only on `127.0.0.1:0`; secret scan covers tmp home files, caplog, HTTP bodies |
| T7 | App wiring | `timemachine/ui/app.py`, `test/test_ui_app.py` | T4, T6 | R15 (app part) green; import-bound tests unchanged | `make_app`/`th_menu_app` defaults (`make_wifi=None`); `make_wifi(post, clock)`; `stop()` calls `close()` before joins; `main()` uses `wifi.setup.make` |
| T8 | Docs | `docs/Trixie Setup.md`, `docs/ARCHITECTURE.md`, `docs/UI.md`, `docs/CODEMAP.md`, `docs/TECHSTACK.md`, `docs/DEPENDENCIES.md`, `docs/CONTEXT.md`, `README.md`, `agents/IMPLEMENTATION.md`, `test/test_wifi_packaging.py` (R18 string checks) | T5, T7 | R18; every doc item in the spec's Modified list done | `ARCHITECTURE.md:185` text exact; seam in `docs/UI.md` matches `Setup`'s page methods |
| T9 | Full suite + scope check (`mason:executor`) | none | T1-T8 | `pytest test/ --junitxml` all green; `git diff --stat` only release paths; `requirements.lock.txt`, `rule_text` unchanged | Suite ~190 s+; one run at a time |

Parallel waves (no file overlap within a wave): wave 1 = T1, T3, T5; wave 2 = T2, T4; wave 3 = T6; wave 4 = T7; wave 5 = T8; then T9.
T4 and T7 both live under `timemachine/ui/` but share no file. T5 and T8 share `test/test_wifi_packaging.py` and are sequential.

## Phase steps after the tasks
- Phase 6 review (`mason:reviewer`): spec ↔ diff, threats table, import bounds, secrets.
- Validation plan: second architect dispatch writes `plans/wifi-setup/validation/` and the `validationSha256:` pin.
- Phase 7 validation (`mason:validator`); Phase 8 HITL with H1-H7 on unit 1 (brief); Close.
- Git: one branch `build/wifi-setup`; a commit per wave after its tests pass.

## Assumptions
- `nmcli` output formats and exit codes per discovery (`discovery-notes-external.md`); the H checks verify on the box.
- The Mac venv is Python 3.13 (`DEVELOP.md:47`); segno 1.6.6 is pure Python.
- Unverified items in the spec's last section are owner-checked, not blockers.
