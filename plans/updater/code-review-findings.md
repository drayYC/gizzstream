# Code review findings: updater (Phase 6)

Reviewer: `mason:reviewer`, read-only, one dispatch. Verdict: PASS, no BLOCKER, no MAJOR.

1. MINOR (95) `docs/Trixie Setup.md`, "What an update does": says `~/.gizzstream/` is never touched, but the updater's own files are there. [fixed]
2. MINOR (90) `docs/Trixie Setup.md`, Updates: two commands in code spans are split over a line break (`gizzstream-update --apply`, `journalctl -u gizzstream-update`). [fixed]
3. Weak breaks in `breaks.md`:
   - a. `state_file_atomic`: only "no fsync"; nothing writes in place. [fixed: existing tests fail with the new breaks, see breaks.md]
   - b. `lock`: no break for the killed holder, nor for a command that inherits the lock. [fixed: existing tests fail with the new breaks, see breaks.md]
   - c. `time_limit_ends_children`: no break for the refused-signals case. [fixed: existing tests fail with the new breaks, see breaks.md]
   - d. `recover_git_locks`: no break for `index.lock`. [fixed: existing tests fail with the new breaks, see breaks.md]
   - e. `recover_each_step`: one break, one case. [fixed: existing tests fail with the new breaks, see breaks.md]
   - f. `recover_during_rollback`: one break, one case. [fixed: new breaks, and a new test for a cut during recovery itself]
   - g. `user_data_kept`: no break for the forward update. [fixed: existing tests fail with the new breaks, see breaks.md]
   - h. `fetch_fails`: no break for a journal or a notice left behind. [fixed: existing tests fail with the new breaks, see breaks.md]

Suspected and ruled out by the reviewer: the order in success, rollback and failed checkout; writes after the lock is released; the power-cut table; two writers; deletion of user files; process groups and `sudo`; recovery against 300 s; branch name injection; git text in logs; the units; `install_service.sh`; `livemusic.py` against S16 to S21; spec section 9.
