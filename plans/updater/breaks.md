# Deliberate breaks, per key

Each break was made in the code, the named test was seen to fail, and the code was restored. Taken from the engineers' reports (T3 to T8).

| Key | Break | Test that failed |
|---|---|---|
| branch_option | always the default | another_branch, bad_name |
| import_is_light | `config` imported; recovery imports `config` | import_is_light, __recover_needs_only_updater_py |
| time_limit_ends_children | only the leader is killed; when signals are refused, wait for the child instead of returning | both tests; __refused_signals_end_the_wait_at_once |
| check_up_to_date | comparison replaced | check_up_to_date, apply_up_to_date |
| check_available | gives `failed` | check_available |
| check_offline | gives `failed` | check_offline, __timeout |
| check_branch_missing | gives `offline` | check_branch_missing |
| check_exact_branch | name compared by its end | __only_the_exact_name_is_taken |
| apply_happy_path | ends in `restarting` | apply_happy_path |
| apply_up_to_date | exit code 1 | apply_up_to_date |
| apply_offline | exit code 0 | apply_offline |
| state_sequence | `available` not written | all state_sequence tests |
| state_file_atomic | no fsync; written in place, no temp file and no rename | state_file_atomic; (in place) state_file_atomic and __a_failed_rename_leaves_the_old_record |
| pip_only_when_needed | pip always runs | [stable-False] |
| refuses_local_edits | check off | 3 cases |
| refuses_git_lock | wrong lock name | refuses_git_lock |
| refuses_non_descendant | wrong exit code compared | refuses_non_descendant |
| refuses_file_in_the_way | check off | all 4 cases |
| lock | result of taking the lock ignored; a plain file that exists instead of flock (does not end with its holder); the descriptor inherited by commands the holder starts (set_inheritable and close_fds=False) | __a_second_apply_changes_nothing; (plain file) __a_second_apply_changes_nothing, __a_killed_holder_leaves_no_lock, __a_command_the_holder_started_does_not_keep_it; (inherited) __a_command_the_holder_started_does_not_keep_it |
| log_has_no_git_text | git's text logged | both tests |
| fetch_fails | restart added; journal written before the fetch and left; a notice written before the fetch | exit, time-out and unexpected cases (each of the three breaks) |
| checkout_fails | no `read-tree`; `failed` before the journal is removed; journal removed before the flush | checkout_fails (3) |
| rollback_on_pip | pip never runs again; notice before the restart | rollback_on_pip (2) |
| rollback_on_health_timeout | any mark accepted; pip always runs | both cases; [stable] |
| rollback_on_early_crash | changed numbers ignored; `ActiveState` ignored | restart-counted, new-pid; not-active-at-the-mark, stopped-later |
| artist_restart_is_not_a_crash | mark read again in the 30 s | [other-values] |
| user_data_kept | untracked and ignored files cleaned in the restore; in the forward update, after the checkout: `clean -fdx`, `clean -fdX` (ignored only), `clean -fd` (untracked only), the options file rewritten | [rollback]; (forward breaks) [update] and [rollback] |
| rollback_fails | lock released after the restart; a write after the release; failures not counted | rollback_fails (3), __the_recover_of_that_start |
| recover_nothing_to_do | folder made before the journal check | [no-folder] |
| recover_while_update_runs | held lock ignored | [update] |
| recover_each_step | restores to the wrong commit; (1) no `read-tree`; (2) `checkout` without `-f`; (3) no pip again; (4) nothing done when HEAD is already the new commit | [checkout-old-index-and-part-new-files]; (1) [checkout-old-index-and-part-new-files], [checkout-empty-index], [checkout-index-cut-short]; (2) all five checkout cases; (3) [pip]; (4) [pip], [restart-or-health-wait-or-stay-up]. Together every case fails at least once: new-index and truncated-file by (2), the rest by (1), (3), (4) |
| recover_during_rollback | journal removed first; (1) no files put back; (2) journal removed before the `rolled_back` record; (3) journal removed after the restart; (4) notice written before the journal is removed; (5) no pip again; (6) `_undo_cut` removes the journal first; (7) `_undo_cut` removes the journal before the flush | [after-read-tree]; (1) after-read-tree, after-checkout, pip, flush, state; (6) __a_cut_during_recovery, all five cases; (7) __a_cut_during_recovery [flush] and [state]; (2) [state]; (3) [restart]; (4) [notice]; (5) after-read-tree, after-checkout, pip, flush, state. Every one of the seven cut points fails under at least one break |
| recover_git_locks | `HEAD.lock` left; `index.lock` left | [head]; [index], [both] |
| recover_removes_new_files | `read-tree` of the old commit | recover_removes_new_files |
| recover_keeps_user_data | untracked and ignored files cleaned in the restore | recover_keeps_user_data |
| recover_leaves_a_hand_repair | `HEAD` check off; unreadable-journal branch off | both tests |
| recover_pip | pip never, pip always | [True], [False] |
| recover_gives_up | limit 99; `pip` lost when the journal is rewritten | recover_gives_up |
| recover_time_limit | own limits kept; commands start after a time-out; total not checked | 3 tests |
| apply_after_a_cut | old refusal; no restart; restart with no file changed; lock held at the restart | 3 tests |
| main_modes | `--recover` calls apply; no mode needed; errors escape; no final state | 5 tests |
| health_mark | always `unknown`; written in place | health_mark, __is_never_readable_half_written |
| health_mark_unknown | git errors escape; no log line | both tests |
| rollback_notice_once | not deleted; undeletable gives true; not held 5 s | 3 tests |
| status_texts | wrong text; `show` on every read; no 5 s; `done` has a text | status_texts, __a_final_text_stays_five_seconds |
| status_ignores_old_result | old record counts as new; old unfinished record ignored; 30 s rule on a running update | 4 tests |
| status_unit_never_starts | exit code not checked; `OSError` escapes; no 30 s rule | 3 tests |
| status_time_limit | limit 2000 s; gives `failed` | status_time_limit |
| status_text_fits | no line break | [Update failed] |
| menu_update | music resumes after None; screen not restored | [None], [rolled_back] |
| stop_hold | flag set to False; flag not set; knobs not put back | [True], [False] |
| health_mark_before_loop | mark written after the loop starts | health_mark_before_loop |
| loop_error_exits | `os._exit` outside the `finally` | __a_failure_while_logging_cannot_prevent_the_exit |
| loop_exit_does_not_wait | `sys.exit(1)` | loop_exit_does_not_wait |
| loop_other_exits_unchanged | `KeyboardInterrupt` swallowed | __interrupt_and_exit_pass_through |
| units | no `-`; no `TimeoutStartSec`; `[Install]` added | 3 tests |
| install_service | `__HOME__` left in; update unit enabled; no check for `gizzstream-update` | 3 tests |
| entry_point | entry removed; unit added to `scripts` | entry_point |
