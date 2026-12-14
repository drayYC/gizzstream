# Deliberate breaks, per required test key

As each engineer reported them. Every break was undone. "Caught by" names the test that failed (`test_` left out).

| Key | Break | Caught by |
| --- | --- | --- |
| `raqm_message` | The guard skips; the guard passes | `raqm_message__without_raqm_the_guard_fails...` (the skip only after the test was strengthened) |
| `classic_multiline_text` | The fix removed | Three `classic_multiline_text__*` tests |
| `classic_text_unchanged` | Line breaks always replaced; `Layout.BASIC` on `hugefont`; `smallfont` 20 to 21 | `...asked_once_and_unaltered`; `...the_font_is_the_one_loaded_today`; the same and `...drawn_pixels_equal_plain_drawing` |
| `clean_track` | Each of the 7 steps left out; steps 4 and 5 swapped; a backtracking extension pattern | Its table cases; `...__time_bound` for the last |
| `clean_track` | Steps 2 and 3 swapped | Not caught at first; `clean_track__the_steps_run_in_order` added |
| `tape_row` | `matrix` removed from `SOURCES` | `tape_row__the_table_of_sources`, `[matrix]`, `[mixed-case-matrix]` |
| `import_light` | A font at module level; `import time` | The child-process test; the source test |
| `one_line_text` | Skipped in `label`, `fit`, `shrink`, `chip`, `tape_row`, `wrap` | Each helper's cases (`wrap` only by U+0001) |
| `one_line_text` | Skipped for the band name in `switching` | Not caught at first; `...a_band_name_with_a_break...` added |
| `one_line_text` | Raw `message.upper()` in `notice` | `edge_inputs__value_message_and_hint_none_are_empty` (a break cannot show: `wrap` cleans it) |
| `screen_parity` | Confirm button font 22 to 21 | S13a, S13b |
| `strip_parity` | `landing` shrink off by one | A3-landing |
| `references_complete` | Sample and PNG both removed; a docstring name removed | Three tests; the docstring test |
| `parity_can_fail` | Mean-only comparison; average over the whole strip | Six tests; the one-bad-frame test |
| `pure_functions` | `hold_bar` without its copy | The `hold_bar` test |
| `not_wired` | The scan ignores `from ... import` | Eight planted-import tests (the import itself is planted in a temporary folder, D-52) |
| `tape_list_back` | `Back` row removed; dot removed | Three tests; the dot test |
| `seek_chip` | U+2212 put back | `seek_chip` |
| `stopped_has_no_progress` | Progress in every state | Three tests |
| `year_footer_range` | Band table read directly | Two tests |
| `travel_years` | Straight-line steps | `travel_years` |
| `scene_is_given` | `sc` ignored in `travel`; a cache in `scene_for` | One test; three tests |
| `overflow_venue` | Dial wraps to 3 lines; no ellipsis on Playing | One test each |
| `overflow_room` | Size 10 step removed | Two tests |
| `text_stays_in_picture` | Boot status not fitted; menu title at 150 px; SBD dropped before FLAC; no room for the searching dots; count size 38 removed; `year_text` at 158 px | 4 tests; 6 tests; one test each for the rest |
| `edge_inputs` | Division by a zero length; five info pairs; `landing` limited to 14; the `footer="now"` guard removed | One test each; `A3-landing` too for `landing` |
| `tool_renders` | Output beside the references; scale 2; no names on the sheet; an extra file | Three tests; two; one; two |
| `tool_refuses_test_folder` | Check on the unresolved path; refusal only without the flag; no same-file check | Link cases; four `-update` cases; the case-spelling cases |
| `tool_updates_references` | Every file rewritten; names ignored; unknown name accepted; `raqm` refusal removed; a missing file crashes | 2; 2; 1; 1; 6 tests |

From the code review: the counter not fitted (3 of 4 huge-count cases failed), the seek time not fitted (1 test), the sign taken from the raw value (3 of 4 cases), and `tool_refuses_test_folder` with the parent folders left out (`[below-plain]` failed). All undone.
