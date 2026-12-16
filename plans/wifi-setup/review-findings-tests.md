# Test review (Phase 10): wifi-setup

Reviewer: mason:reviewer, static only; I took the 3035-passed result on trust. Verdict: PASS (no blockers). No regression in the Phase 6 fixes (F1, F2, F4, F3, F5, N1, N2 re-checked).

## Part A summary
- FakeNmcli/World fidelity is sound. Every argv is pinned, `-t` escaping is modelled, and exit codes match (10 not found, 4 failed up, 3 timeout).
  - Check on hardware: how nmcli prints a profile with no 802-11-wireless-security setting, and FILENAME with `--active`. The code accepts both "" and `--`.
- Timing is sound: AppClock and the injected `wait`; only three bounded real-time polls.
- The secret scan covers caplog, every tmp-home file except the backup (that one gets a 0600 check), and HTTP bodies. It does not cover stdout or stderr (F3).
- The A1 and A2 tests assert the right observable outcomes. The Phase 6 fix tests are present.

## Findings
- F1. MINOR, high. `test/test_wifi_setup.py:1010-1015` (`test_menu__a_second_start_while_one_runs_is_ignored`) cannot fail, because `close()` runs before `_drive`'s first step. Fix: use real_wait; start twice and wait for "setup", then assert one `wifi-setup` thread and one server, then close. [fixed]
- F2. MINOR, medium. `test/test_wifi_setup.py:972-982` does not assert R15's "close() ends the thread within 1 s". Fix: time `close()` and assert under 1.0 s. [fixed]
- F3. MINOR, medium. `test/test_wifi_setup.py:1050-1091` and `test/test_wifi_web.py:254-264`: the secret scan misses stdout/stderr and formatted tracebacks. Fix: add capfd and `caplog.text`. [fixed]
- F4. MINOR, medium. `timemachine/wifi/setup.py` has I/O failure branches with no test:
  - sync raising OSError in `_restoring` or `_syncing`;
  - `backup.remember` raising in `_joining` (expected: the join is still reported joined);
  - `wifi_profiles()` failing in `_checking`, which today goes to `restoring` and can add duplicate profiles;
  - `hotspot_down` failing in `_teardown`;
  - the cable check failing in `_starting`.
  Fix: one test each. [fixed: one test per branch; the `_checking` branch changed per owner ruling A3, and `_restoring` likewise per D-357]
- F5. MINOR, medium. D-332 has no test of a cable refusal with a saved profile. Fix: `profile("Home")` plus a cable; assert CONNECT == 1, HOTSPOT_DOWN == 0 and no server. [fixed]
- F6. MINOR, medium. `test/test_wifi_packaging.py:61-64` pins an exact ARCHITECTURE sentence, and `test/test_ui_app.py:636-638` greps app.py source text. Fix: a keyword assertion for the doc; an AST or stub check for `make_wifi`. [fixed]

Counts: BLOCKER 0, MAJOR 0, MINOR 6. Three NITs were dropped by the reviewer.

## Re-review (A3, D-357 and the F1-F6 fixes)
Verdict: PASS. No failed list reaches `connection add` or `delete`. The R3 timing is unchanged, `_blind` is safe, and the new tests can fail. Count: BLOCKER 0, MAJOR 0, MINOR 1, NIT 1.
- R1. MINOR, high. `timemachine/wifi/setup.py:231-232` with `:377`: while the list keeps failing, "profile list failed" is logged every `NET_POLL`, up to about 45 identical lines in the 90 s wait. It is log noise only and carries no secrets. [left open: any further code edit would re-enter review; noted in REPORT.md]
- R2. NIT, medium. The spec's state table has no "list failed" row; A3 and D-357 live in AMENDMENTS. [left open: the approved spec's bytes stay unchanged]

## Owner ruling (F4, `_checking` with a failed profile list)
The owner was asked in the session and answered "Never restore". A failed list means "can't tell": the box re-checks every `NET_POLL` through the boot wait and restores only after a list that succeeds and shows no good profile. If the list keeps failing, setup starts after the usual boot wait and nothing is added. Recorded as AMENDMENTS A3 (D-355).
