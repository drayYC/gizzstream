# Discovery notes: this-day (index)

Three discoverer dispatches, one per area, saved verbatim:
- `discovery-notes-controller.md`: states.py and menus.py (levels, on_ended, travel/load, knobs).
- `discovery-notes-app-io.md`: app.py workers, facts, play path, volume and state file, ui.json.
- `discovery-notes-screens-tests.md`: screens, reference renders, tests that pin the menu, harness.

## Brief claims checked (merged)

Holds (line numbers on main d34bd05): `_dial_year` :563, `TODAY_SHOWN`, `today` seam :142, `Tape` :77, `on_ended` :342, `_start_travel` :591, `_row_random` :1258 / `_hold_play` :849, `NO_AUDIO` (Travel and Dial only), `menus.MAIN` :13 (11 rows), `main_rows` :33, `LEVELS` :11, `_menu_choose` :1209, PRESS :1494 / TURN :1520, `MENU_IDLE` / `_step_screens` :1444, `_MUSIC` :1485, `_row_visuals` :1264; app.py `lookup` :251, `_ask` :281, `_do_facts` :860, `_do_play` :647, `wire_player` :125, `_pick` :669, `_set_saved_volume` :678, `_do_visuals` :844, `_do_save` :849, `_menu_loop` :908; adapters `Snapshot` :31, `SavedState` :373, `save_state` :406; settings `SETTING_KEYS` :24, `save` :172; `sonos.state_to_save` :1173; `main_menu` :647, `list_menu` :682; `tape_list` uses `main_menu`; JUnit harness; ~3342 tests, >190 s.

Differs (none of these is one a requirement rests on; they go in the memo under "Facts from the brief check"):
1. `_receive` is in `app.py` (:347-408, `on_ended` from :381-383), not `states.py:383`.
2. `main_menu` has a fifth argument `current=None`.
3. Scenes live in `test/ui_samples.py` `SCREENS` (:131-202), not in `tools/render_screens.py`. S10a/b/c draw the hand-typed `ui_samples.MAIN_ROWS` (10 rows, no UPDATE), so S10b/S10c change only when that sample changes.
4. Reference comparison is tolerant (mean < 2, < 10 pixels over 24), not byte-identical; the tool's own `--update-references` diff is exact.
5. `save_state` rewrites the whole file from `_do_save`'s 8 keys (no merge); the brief's "keeping every other key" needs a new read-modify-write helper. `_do_save` today already drops classic-only keys; that is existing behaviour.
6. The 5 s save cadence lives in `states.step` (`SAVE_EVERY`), and `_do_save` is a no-op until a first play.
7. sonos.py end branch is :952-960 (brief :954-960).
8. `GDPlayer` has no `volume` of its own; the code sets `player._set_property("volume", v)` (python-mpv). `SonosPlayer._set_property` is a no-op.
9. ARCHITECTURE says ui-menu "never the player"; the brief's volume set on ui-menu changes that line (docs/ is released).
10. Unverified, not in the repo: libmpv/python-mpv thread safety of a property set from a second thread (the brief's ruling 4 rests on it).

## Cross-area traps for the architect

- No load from a menu exists; `_start_travel` always enters Travel; `on_playing` off Travel/Dial only sets `tape`/`play_state`; `NO_AUDIO`, `on_player_error`, `on_no_wifi` act only on Travel (and Dial for NO_AUDIO). Tour from the Dial/menu/tape list/notice needs new code; `on_ended` has no state branch for dial/tapes/notice.
- `_cancel_load` on the Dial sets `play_state="stop"`, which differs from "stays Ended".
- `_do_facts` posts nothing; a list redraw on arrival needs a new message (`on_rooms` is the redraw-keeping-highlight model).
- New levels must be added to `menus.LEVELS`, `_step_screens` idle tuple, `_post_level` (main_menu branch), `_level_rows`, PRESS and TURN.
- `Menus.sel` is sticky within one menu session; THIS DAY must reset it on open.
- `MENU_COMMANDS` routes to ui-menu; the volume command must be added there. `_adapter` may be None or Sonos; `_jack` may be None.
- `SavedState` is frozen and replaced whole; `_volume_set` makes `_set_saved_volume` run once; no lock on the state file between ui-player and ui-menu.
- `_pick` on a single-artist date treats `shownum` as a tape index.
- Tests: `TH_ROWS` / `NAV_ROWS` constants, hard-coded indexes and `count("muted") == 1` in `test_ui_menus.py`; `SCREEN_NAMES` (61), the 67-picture counts and the docstring `References:` rule in `test_ui_screens.py`; `MenuRig` already passes `today=` (collides with `extra`).
- PNG references cannot be written with Edit/Write; a scripted regeneration denial falls under brief ruling 6.
