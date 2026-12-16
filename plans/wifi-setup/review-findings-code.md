# Code review (Phase 6): wifi-setup

Reviewer: mason:reviewer, static only. Inputs: diff vs main (-w and plain), the untracked files, spec bea0f33a, PLAN, AMENDMENTS D-267..D-348, MEMO. Verdict: PASS (no blockers). The 3027-passed result and the 0 plan references were taken on trust.

## Checks
1. Spec ↔ code: every state-table row is implemented in `timemachine/wifi/setup.py`.
   - A1: `_starting` checks Ethernet only, on every entry. Boot origin goes to `online` with no hotspot call; menu origin goes to `refused("menu","cable")`, then `leaving`.
   - A2: `_Setup.left` keeps a `left` that arrives during a notice, and `_setup_notice_end` acts on it; a later `left` is ignored.
   - The Controller table matches. The installer and unit match the spec.
   - D-323 and D-325 change the visible S21d and S21f text (card item).
2. Secrets: clean.
   - `run_nmcli` uses an argv list, no shell, no check, and a timeout.
   - `NmError` text holds only the step and code. No log line carries an SSID, a password or argv.
   - The backup uses mkstemp (0600, dot prefix), fsync, os.replace, then a folder fsync.
   - `POST /join` sits behind the Host guard, and the form action is absolute. SSIDs are escaped; the password is never echoed.
   - Polkit lists `$USER` and 5 actions. Port 80 comes from AmbientCapabilities only. The server binds 10.42.0.1 with no reverse DNS.
3. Deletes happen only in the three memo-5a cases (see F4).
4. Import bounds hold. `web/setup.py` imports `nm.valid_ssid`, which D-312 covers.
5. Threads are bounded. Every wait goes through the injected `wait`, and there is no `time.sleep` in `timemachine/wifi/`. `close()` joins for at most 5 s. `PageServer.stop()` joins all of its threads.
6. Comment standard: no plan references. See F3b and N1.
7. Docs:
   - ARCHITECTURE.md:185 matches `RESTART_LATEST`.
   - The UI.md seam table matches.
   - The CODEMAP counts add up.
8. The engineers' decisions D-318, D-329, D-331 and D-333 are sound.

## Findings
- F1. MINOR, medium. `timemachine/wifi/setup.py:135-137` (`start_from_menu`) and `_starting`: a "failed" status carries over from an earlier session, so a new menu setup's page first shows "Couldn't join Home…". Fix: reset `_status` to `Status("ready","")` under `_lock` in `start_from_menu`, and not in `_starting`. [fixed]
- F2. MINOR, medium. `timemachine/wifi/setup.py:148-159` (`_drive`): an unexpected exception on the menu thread posts no `left`, so the controller stays in `setup` until a power cycle. Fix: post `("wifi","left")` after teardown when the origin is menu. At boot origin, `boot()` returning "" ends `_load`, as the spec specifies (card item). [fixed: menu-origin `left` posted; boot origin left as specified]
- F3. MINOR, high. [fixed: a and b; spec Threats row left unchanged (approved bytes), noted in AMENDMENTS]
  - (a) The "0700 folder" wording is inaccurate in the `backup.py` docstring, the `docs/ARCHITECTURE.md` Files-on-disk row and the spec's Threats row. The folder is made 0700 only if the backup creates it, and `updater.py` creates it first. Fix the wording; do not chmod the folder.
  - (b) `timemachine/ui/states.py:58,244,1078` still say "Connected to …"; the screen says "Joined <net>".
- F4. MINOR, medium. `timemachine/wifi/setup.py:194-196` with `nm.py:129-133` (`_exists`): `good` is also false for a missing or unreadable file or a blank FILENAME, so `_restoring` can delete more than the "empty file" case memo 5a(i) names. Fix: give `Profile` an `empty` flag (stat succeeded with size 0) and delete only those profiles. [fixed]
- F5. MINOR, medium. `docs/Trixie Setup.md` ("At power-on with no network", step 6) says "drops the hotspot for a moment". The retry runs `--wait 30`, so make it "for up to about 30 s". [fixed]
- N1. NIT, high. `timemachine/ui/app.py:47`: `#the controller's…` lost its space. [fixed]
- N2. NIT, high. `timemachine/ui/menus.py` `main_rows`: the WI-FI line is about 150 chars; wrap it like its neighbours. [fixed]

Counts: BLOCKER 0, MAJOR 0, MINOR 5, NIT 2.

Card items (not defects):
- D-323/D-325 wording changes.
- The F2 boot-origin behaviour is as specified.
- Confirming WI-FI with a cable in stops the show first.
