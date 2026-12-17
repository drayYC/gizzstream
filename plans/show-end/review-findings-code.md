# Review findings: show-end (Phase 6, code and tests)

Verdict: PASS. 0 blocker, 0 major, 4 minor.

1. MINOR, high. agents/IMPLEMENTATION.md:20 cites D-517 to D-529, but AMENDMENTS.md runs further. Fix: cite the full range. [fixed]
2. MINOR, medium. docs/ARCHITECTURE.md:149-151 "never waits without limit on the jack" overstates it: libmpv's synchronous calls and the pulseaudio restart are not limited. Fix: say each wait on a property is cut at 10 s and name the unlimited calls. [fixed]
3. MINOR, low. timemachine/ui/adapters.py `bounded`: a `timeout` passed as the 4th positional argument would raise TypeError. No caller does this today. Fix: take it as a named parameter. [fixed]
4. MINOR, low. No test runs `wait_for_property` against a real python-mpv, so `timeout=` and the error it raises are unproven. [fixed: closed by reading python-mpv 1.0.0, 1.0.1 and 1.0.8, D-542; real proof is H1, H1b, H2]

## Reviewer's answers
- Counted commands: each posts `done` exactly once; `_late` is always settled by the next counted command or by `_idle`.
- End rule: no false end found. Missed ends are the accepted residuals.
- One-track show and a stale -1 after `on_playing`: not reachable. python-mpv delivers events on one thread in order, the load's events are posted before `core-idle` goes False, and `ui-player` posts no position during a load.
- Not read by the reviewer: parts of test/test_show_end.py (300-405, 484-575, 1054-1295), the PNGs (read by the orchestrator), `save_state`, python-mpv's source (read by the orchestrator, see finding 4).
