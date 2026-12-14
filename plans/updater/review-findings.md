# Plan review findings: updater

Round one, saved as returned. The mark at the end of each finding's first line is the orchestrator's, after the fix round.

Verdict: PASS (no blockers). 1 major, 11 minor. Fix finding 1 in AMENDMENTS.md before T3. Findings 2-10 can be folded into the spec or plan. Finding 11 is for the approval card.

1. MAJOR, medium. S2, S6, S10, S11: a timeout kills only the child it started. [fixed: D-34 to D-37]
Scenario: subprocess.run(timeout=) kills only the direct child. A timed-out git fetch leaves git-remote-https or index-pack running. A timed-out pip (180 s) leaves its build subprocess running, and pip itself is SIGKILLed mid-install, which can leave packages uninstalled. The rollback or recovery pip (--no-build-isolation) then starts while the orphan is still writing to the venv. If the 180 s timeout came from a bad network, the rollback pip has no network to fetch the missing packages. That is the box-bricking path.
Fix: start every external command with start_new_session=True and, on timeout, SIGTERM then SIGKILL the whole process group. Give the forward pip a limit that real wheel installs on a Pi 4 fit within. Add a rollback_on_pip or recover_time_limit test whose fake command leaves a grandchild alive and asserts it is gone.

2. MINOR, high. S6 last paragraph, S9 second bullet (and S4 step 2): a failed restore restarts the service while apply() still holds the lock. [fixed: D-38]
Scenario: restore fails, the journal is kept, systemctl restart runs. --recover sees "journal, lock held" and exits 0, so that start is on the half-restored tree with recovery skipped. S6's "the next start tries again" is wrong for this start. If the program runs on the mixed tree and does not crash, the journal stays until the next reboot. Neither path touches `failures`.
Fix: release the lock, then restart, so the --recover on that start does the retry and counts it. Or say plainly that the next crash or boot is the retry. Add a test that restarts the fake from the failed-restore path with the lock released.

3. MINOR, high. Spec section 6 H5 row (line 302), section 2 `restarting` row, brief H1: `Restarting...` may never be drawn. [fixed: D-39, wording only]
Scenario: apply() writes `restarting` and runs sudo systemctl restart at once. The program dies within about 0.5 s, while the screen polls once a second and the draw takes time. Often only `Updating...` is on screen when the program dies. D-29, D-30 and plan.json already say this, but the spec's H5 row still says "While it says `Restarting...`" and section 2 promises the text "from the restart until confirmed". An owner reading the brief's H1 ("the screen showed the status lines") could fail it for a missing `Restarting...`.
Fix: reword both spec places to "shown if the screen happens to poll in that window" and record it on the card for H1. Optionally make the promise true with a pause of about 2 s after writing `restarting` (fake sleep keeps the tests fast).

4. MINOR, medium. S9, S4 step 2: a journal that cannot be read has no behaviour. [fixed: D-40]
Scenario: a truncated or empty journal file (atomic rename makes this rare). --recover cannot add to `failures`, so it fails on every start and never gives up. apply() step 2 also fails on it, so Update code is dead until a hand repair.
Fix: treat an unreadable journal as a hand repair: write `failed`, remove the journal, change no file, exit 0. Add it to recover_leaves_a_hand_repair.

5. MINOR, medium. S2, S6, S7: the `sudo systemctl restart` has no stated time limit. [fixed: D-41]
Scenario: the old program can take up to 90 s to stop. A limit shorter than that turns a good update into "restart failed", so it rolls back and restarts again while the first job is still running.
Fix: state a limit of at least 120 s for the restart and test it with the fake clock.

6. MINOR, medium. S18 and button_handler: the Stop hold holds free_event for up to about 205 s without setting MENU_ACTIVE. [fixed: D-42]
Scenario: the old hold took about 30 s. Every button press during the update spawns a thread that waits on free_event. When the screen returns, free_event.set() wakes them all at once (the documented non-atomic wait-then-clear race), so a Play or Month press made while waiting fires as a burst, for example the menu opening unasked. The menu path is protected by MENU_ACTIVE; this path is not.
Fix: guard presses for the duration, the way the menu does, and set MENU_ACTIVE back in a finally. Add it to the stop_hold test.

7. MINOR, medium. S16, section 2, status_text_fits: nothing says who splits `Update failed` into two lines. [fixed: D-43]
Scenario: status_texts expects show to be called with "Update failed". status_text_fits measures real-font width, and the one-line text is 167 px against 160. The two tests pull in opposite directions unless show_update_status does the split.
Fix: say in S16 that show_update_status inserts the line break, and make status_text_fits lift that function.

8. MINOR, medium. S4, S9, `lock` test: nothing proves the lock is not inherited by children. [fixed: D-44]
Scenario: it is safe today because Python's file descriptors are non-inheritable and subprocess.run uses close_fds. A later pass_fds or os.set_inheritable would let a surviving git or pip hold the lock past a killed apply(). That blocks every later update and recovery, with no journal-based way out.
Fix: extend test_lock__killed_holder: the holder runs a long child through the injected run, the holder is killed, the child stays alive, and a new flock must succeed.

9. MINOR, medium. PLAN T3 and T4: tasks are too large for one dispatch each. [fixed: D-45]
Scenario: T3 is the whole apply/rollback core plus about 30 keys, and T4 is recovery plus main, health, notice and follower with about 20 keys, both carrying the real-git fixtures. The engineer's context is likely to run out, and the "deliberate break per key" list degrades first.
Fix: split T3 into check, refusals and apply happy path, then rollback, health wait and user data. Split T4 into recovery, then command line, health, notice and follower.

10. MINOR, medium. plan.json V1 timeout_s 170, pytest limit 150 s, D-25 and D-26: the time margin is thin and fixed by the pin. [fixed: D-46]
Scenario: the 170 s value comes from today's suite (52.9 s) plus an allowed addition of about 60 s. recover_each_step is parametrised over many index states, so about 100 real-git scenarios at 0.6 s each can pass 60 s. Past 150 s, V1 returns "cannot evaluate" (exit 2). The pin hash blocks an easy fix after the build.
Fix: add a hard rule to PLAN T3 to T6. If the full suite with the new file takes more than about 110 s on the engineer's machine, they stop, share the real-git fixture, and report.

11. MINOR, high. Ruling 2 (settled): a failed fetch restarts the program and shows `Rolled back`. This is for the owner, not a reopening. [fixed: D-47, ruling kept, on the card as B5]
Scenario: a Wi-Fi blip between check() and fetch changes nothing on disk, yet S6 still restarts the program, which stops the music and ends with `Rolled back` on screen. For the recipient of the gift this reads as a fault. S17 also leaves the music paused until that restart.
Fix: none required. Put it on the approval card as an accepted cost, or let the owner allow "fetch failed: state `failed`, no restart".

12. MINOR, medium. The amendment said recovery stays "small": --recover loads the whole of updater.py. [fixed: D-48]
Scenario: a bug in any part of the new version's updater.py, such as follow_update or record_health, also disables recovery of a cut update. This is the "half-updated tree" case the amendment wanted to survive. Spec section 10 states the file-rewrite window but not the size.
Fix: put it on the card with risk 1. A cheap partial fix is an import_is_light test that imports updater and also runs --recover on a tree where the rest of the package is absent.

CHECKED AND FOUND SOUND
- Brief, rulings, memo, amendment: all six memo answers and the ExecStartPre amendment are honoured in S1-S26. The release lines, Ungated: none, size: standard and build-type: feature are present. docs/ and agents/IMPLEMENTATION.md cover the doc work. timemachine/__init__.py is empty, so the console script really imports only the standard library.
- S8 and user data: going back cannot delete a user file. S5 refuses when any path the new version adds already exists, and --no-overwrite-ignore backs it up. After git read-tree <to>, the forced checkout removes only those added paths. The truncated-file and empty-index cases are covered because changed paths are rewritten from the index. Ignored show lists, etree_state.json and ~/.timemachine_options.txt are never written or cleaned.
- HEAD neither from nor to: I found no route without a hand repair. HEAD is written last by git, and the journal stores full commit ids, so a box that started on branch main still compares equal.
- Interleavings: apply() holds the lock from step 1 to the end, so --recover always exits 0 during a live restart, rollback or crash loop. Journal removal comes before the rollback restart and the notice after it, which stops the failing version using the notice up. Restart rate limits are not reached at RestartSec=5. systemctl show needs no sudo, and the - prefix covers a missing script after a return to an older version.
- S7: the mark deletion before the restart, the baseline read at the mark, and the same-PID execv for Artist and Speaker are all consistent with livemusic.py.
- Classic app: free_event, MENU_ACTIVE and the screen semaphore behave as S16-S18 assume. The menu finally restores the screen, and resuming music only for up_to_date, offline and failed matches memo 6. The S20 guard is lifted by ast without needing any new name in the other MenuRun branches. event_loop returns only if stop_loop_event is set, which never happens. Archivary_Updater is non-daemon, so os._exit(1) is the right exit.
- Tests: all 57 keys in section 6 match REQUIRED in v1-updater-tests-pass.py one for one. In-process --recover during the fake restart works because a second flock on a new file description conflicts. The real-systemd facts are correctly left to H1, H3 and H5.
- Validation plan: no secret-store CLI, no network (the guard plus GIT_ALLOW_PROTOCOL=file), no session-state use, only .py, .xml and .json files. The reads outside the repo are the established venv and temp folder pattern. The git tests build their own bare remote and clones. target_free and the synthetic planted pass are right, since there is no base test_updater output.
- Over-engineering: nothing can be dropped without losing a ruling or memo decision. The NRestarts read is redundant with MainPID but cheap.

Not run: this was a static review, so none of the git, flock, systemd or pip behaviour was run here. Spec section 7 lists what was verified with git 2.43.2 and what is assumed for the Pi.

Files read (all under /Users/drayensor/dev/gizzstream): plans/updater/spec.md, BRIEF.md, MEMO.md, PLAN.md, AMENDMENTS.md, discovery-notes.md, validation/plan.json, validation/v1-updater-tests-pass.py, validation/no_network.py, validation/v1-planted-pass.xml, timemachine/livemusic.py, timemachine/controls.py, timemachine/main.py, timemachine/config.py, timemachine/bin/trixie/timemachine.service, timemachine/bin/trixie/install_service.sh, setup.py, test/conftest.py, test/test_sonos.py, docs/Trixie Setup.md.
