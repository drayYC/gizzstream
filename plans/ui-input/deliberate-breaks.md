# Deliberate breaks: ui-input

For each key, the engineer broke the code (or the docs) on purpose and saw the named test fail, then restored it. Test names are given without `test_<key>__`. Taken from the engineers' reports; the orchestrator did not repeat the breaks.

| Key | Deliberate break | Test seen failing |
|---|---|---|
| model_is_pure | an unknown name no longer raises in `press` | `unknown_name_raises` |
| boundaries | the 120 ms guard loses its 1 microsecond allowance | `press_guard_120[120]` |
| press_without_hold | a tick no longer skips presses with no hold | `press_at_once_then_nothing` and one more |
| policy_read_at_press_down | `hold_progress` asks the policy again instead of using the kept label | `a_later_change_does_not_affect_the_press`, `call_counts` |
| tap_and_hold | the hold fires at 0.8 s | `071_is_a_hold` |
| hold_fires_once | `fired = True` removed | three tests |
| hold_progress | the formula becomes `elapsed / 0.7` | `zero_at_250_one_at_700_then_hold_last` |
| hold_cancel | never sent | `from_250_cancel_then_tap_without_any_tick` and one more |
| late_tick | a release at or after 0.7 s gives `tap` | `a_late_release_with_no_tick_gives_one_hold_and_no_tap` and one more |
| repeat | the repeat time is not updated after a repeat | `at_1200_and_1700`, `one_per_tick_after_a_gap` |
| screen_change | the token comparison is removed | `no_tap_and_no_hold_cancel` (3 cases) |
| one_press_one_skip | model guard off; separately, `PressGuard` passes everything | `model_gives_one_tap`; `a_guard_passes_one_of_the_presses_at_0_and_6_ms` |
| repeat_guard | an ignored press restarts the 120 ms | `no_hold_scripts` |
| unmatched_release | a press whose release was lost is not replaced | `a_press_whose_release_was_lost_is_replaced` |
| two_controls | a tick serves only the first held control | three tests |
| knob_press_undo | the step list is not cleared at an accepted press | `the_steps_are_undone_once` |
| knob_press_ignores_steps | an ignored press no longer counts as down | `table` |
| reverse_filter | the "next step this way is accepted" state is removed | `table` (6 cases) |
| gpio_attaches | three: knobs looked up after the buttons are set; late binding in the loop; counter-clockwise sends +1 | `a_board_with_no_knobs_is_left_unchanged`; `22_callbacks_each_gives_its_own_control_and_direction` (twice) |
| handler_signatures | a handler takes two arguments | `gpiozeros_check_accepts_all_22_handlers` |
| gpio_posts | release events not posted; events posted in reverse | `a_press_and_release_put_the_right_events_in_order`. The reverse order was not caught at first; the test was strengthened and then failed |
| gpio_never_blocks | the tick thread waits while holding the lock; `time.sleep(0)` added | `every_callback_ends_while_the_tick_thread_waits`; `input_py_has_no_sleep` |
| tick_thread_runs_only_while_down | a press shortens the 50 ms wait; ticking with nothing down | `none_before_a_press_none_early_none_after_the_release` (both) |
| tick_thread_restarts | no notify at a press; the try around the tick removed; a new thread per press | `a_hold_fires_after_many_quick_presses_and_an_idle_wait`; `a_tick_that_raises_is_logged_and_a_later_tick_gives_the_hold` |
| gpio_close | five: no notify, no closed check in the loop, join under the lock, callbacks not cleared, callbacks ignore closed | `the_thread_ends_the_callbacks_are_none_and_an_old_callback_does_nothing`, `does_not_hold_the_lock_while_it_joins` |
| press_guard | three: a dropped press restarts the window; time recorded after the handler; `<` for `<=` | one named test each |
| app_callback_raises | no try around `hold_label`; none around `current_screen`; error not logged | the matching tests |
| import_is_light | `import numpy` added | `child_process_loads_no_other_module`, `imports_are_standard_library_only` |
| bounce_time_on_every_button | three: missing on Stop; 0.3 on Select; Year `hold_time` changed | `all_eight_have_0_03_and_their_old_arguments` |
| classic_wiring | five: `.pressed` missing; wrong handler; `state` missing; no guard; import missing | `each_press_goes_through_its_own_guard_around_its_own_handler`, `livemusic_imports_the_guard_from_the_input_module` |
| month_hold_removed | the Month line put back; another `when_held` removed or changed; the handler renamed | `no_month_hold_is_connected_and_its_handler_is_still_defined`, `the_other_seven_holds_remain_unchanged` |
| docs_input_model | four, made together: a kind renamed, `not yet` in the table, a timing changed, a second code block | all four tests |

## Fix round

Breaks made one at a time after the review fixes, each restored before the next. Each ran only that key's tests, under a time limit. Test names are given without `test_<key>__`.

| Key | Deliberate break | Test seen failing |
|---|---|---|
| boundaries | the bar tick (`elapsed >= 0.25`) loses its 1 microsecond allowance | `allowance_bar_tick_at_250` |
| boundaries | the bar at release loses its allowance | `allowance_bar_release_at_250` |
| boundaries | the hold tick (0.7) loses its allowance | `allowance_hold_tick_at_700` |
| boundaries | the hold at release (0.7) loses its allowance | `allowance_hold_release_at_700` |
| boundaries | the repeat (0.5) loses its allowance | `allowance_repeat_at_500` |
| model_is_pure | `press` stores a real `time.monotonic()` instead of the time it was given | `made_up_times_give_the_results` |
| model_is_pure | `press` starts a thread that ends at once | not caught at first (`active_count` is the same afterwards); `no_clock_is_read_and_no_thread_is_started` was added and then failed |
| model_is_pure | `press` reads `time.monotonic()` and ignores it | `no_clock_is_read_and_no_thread_is_started` |
| unmatched_release | a release with no press returns a `tap` | `gives_nothing_and_reads_nothing` (8 cases) and `a_second_release_after_a_tap_gives_nothing` |
| docs_input_model | `hold_cancel` renamed `hold_abort` in the kinds table | `section_names_all_seven_kinds` |
| docs_input_model | the `input.py` row of the layout table says `not yet` | `layout_table_marks_input_py_as_existing` |
| docs_input_model | the 0.7 s row of the timings table says 0.8 s | `section_lists_the_seven_timings` |
| docs_input_model | a second `python` code block added in the section | `page_keeps_one_python_block_and_the_section_has_none` |
| gpio_never_blocks | the tick thread waits in a loop that keeps the lock for good | `every_callback_ends_while_the_tick_thread_waits` failed with "never reached its wait", and its teardown failed with "close() did not return within 10 s", with no hang (run took 21 s) |
