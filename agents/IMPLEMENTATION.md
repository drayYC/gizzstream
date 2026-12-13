# IMPLEMENTATION

Purpose: the starting point of the code and what changed since, newest first.
Style: one header per change with its date; one or two lines, then a pointer to the report. Details stay in `plans/<feature>/`.

## Baseline (2026-12-12, before Mason)

Fork of `eichblatt/deadstream`, changed directly in commits with no build plan:

- Runs on Raspberry Pi OS Trixie with its own systemd service; show lists save across filesystems; the options file is created on first run.
- Artist menu, opened by pressing the Month knob; dates with no show are skipped.
- Button handlers run in their own threads, so a busy handler no longer freezes the knobs.

Next planned build: `ui-input` (order in `docs/CONTEXT.md`). Open questions: `docs/ASSUMPTIONS.md`.

## Change log

### 2026-12-13 ui-engine (PR #3)

Added `timemachine/ui/` (art engine, nine scenes, record art), new fonts, the numpy requirement, `tools/pi_bench.py` and `docs/UI.md`. No change to what the box does. The owner has checked it on a real box.
Report: `plans/ui-engine/REPORT.md`

### 2026-12-13 sonos (PR #2)

Added `timemachine/sonos.py`, the Speaker menu and the `SONOS_SPEAKER` option. With no room set, the box plays as before. The owner has checked it on a real box.
Report: `plans/sonos/REPORT.md`

### 2026-12-13 test-harness (PR #1)

Added the pytest harness with hardware and mpv fakes, and test steps in `DEVELOP.md`. No program file changed.
Report: `plans/test-harness/REPORT.md`
