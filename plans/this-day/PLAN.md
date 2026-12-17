# PLAN: this-day

Spec: `plans/this-day/spec.md` (owns WHAT; requirements R1-R17). This file owns HOW and order only.
Size: Standard. Gates: spec approval (C2), Phase 8 owner checks (H1-H4 in the brief). No memo.

## Tasks

| Id | Title | Files (exclusive) | Pred. | Acceptance | Risk |
|---|---|---|---|---|---|
| T1 | Adapters and settings: `shows_on`, `next_show`, `STATE_LOCK`, `save_volume`; `tour` setting | `timemachine/ui/adapters.py`, `timemachine/ui/settings.py`, `test/test_this_day.py` (adapter/settings part) | spec approved | R2 (`shows_on` part), R6 (settings part), R7, R13 pass offline; `save_state` output byte-identical to before | Med: lock must not deadlock `save_state` callers; atomic write on a missing folder raises as `save_state` does |
| T2 | Pure menus, screens, samples, references: 14 S10 rows, `thisday_rows`, values, `screens.volume`; S22a/b, S23a/b new, S10a/b/c regenerated; the pure screen/render pins updated | `timemachine/ui/menus.py`, `timemachine/ui/screens.py`, `test/ui_samples.py`, `tools/render_screens.py` (only if needed), `test/test_ui_screens.py`, `test/test_ui_render.py`, `test/test_this_day.py` (pure rows part: `main_rows`, `this_day_value`, `tour_value`, `volume_value`, `thisday_rows`), `test/reference/ui/screens/S10*.png`, `S22*.png`, `S23*.png` | T1 | Runs only `test/test_ui_screens.py`, `test/test_ui_render.py`, `test/test_this_day.py` (none drives the controller at this point, so the new `main_rows` signature cannot break them): R1 (pure rows part), R2 (rows part), R15 pass; no test function removed; regeneration command of spec Modified run with `~/.venvs/gizzstream/bin/python`; changed PNGs listed in the report. Controller-driven tests are not run in T2 (`states._menu_facts` still calls the old `main_rows` until T3) | Med: raqm needed for renders (DEVELOP.md:64); a scripted PNG write denial falls under brief Ruling 6 (report, no third way) |
| T3 | Controller: THIS DAY level, `on_facts`, TOUR MODE row and tour/quiet-load rules (`_give_up_tour` and its callers, `_dial_home`, same-key Travel), VOLUME level, `_today_count`; `MenuRig` `today`; the controller-driven and `main_rows` pins of `test_ui_menus.py` | `timemachine/ui/states.py`, `test/ui_fakes.py`, `test/test_ui_menus.py`, `test/test_this_day.py` (controller part) | T2 | `test/test_ui_menus.py`, `test/test_ui_screens.py`, `test/test_ui_render.py`, `test/test_this_day.py` pass: R1 (controller part), R3, R4 (controller part), R5, R8, R9, R10, R11, R14 (controller part), R18; no test function removed from `test_ui_menus.py` | High: quiet-load interplay with `_cancel_load`, `_start_travel`, NO_AUDIO, sleep, `_stop`/`_dial_stop` and the switch/power/update paths; tests use the fake clock only |
| T4 | App wiring: `MENU_COMMANDS`, volume coalescing and set (`_volume_want`/`_volume_done` start None), `_saved` update, `volume_save`, `tour` save, `facts` post and `_receive`, `on_loaded(volume=)`; `_do_save` unchanged | `timemachine/ui/app.py`, `test/test_ui_app.py` (only pins that break), `test/test_this_day.py` (app part) | T3 | `test/test_ui_app.py`, `test/test_this_day.py` pass: R4 (app part), R5 (`_pick` part), R6 (app part), R12, R14 (app part); app.py diff limited to the brief's list | High: threads; prove "set lands while ui-player is blocked" with an event-held fake play, no sleeps |
| T5 | Docs | `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `docs/CODEMAP.md` (only if it lists changed functions), `agents/IMPLEMENTATION.md` | T4 | R17; GZ-D-028 after GZ-D-027; client.h "Multithreading" cited for the ui-menu volume set | Low |
| T6 | Full offline suite + scope check (executor) | none (reads only) | T5 | R16: whole suite passes with JUnit XML; `test_this_day` ran; `git diff --name-only` inside the `release:` list; the out-of-scope files unchanged | Low |

`test/test_this_day.py` is shared by T1, T2, T3 and T4, which run in sequence (no two in one wave); each adds its
own test classes and leaves the others' untouched. Between T2 and T3 the controller-driven tests (`test_ui_menus.py`,
`test_ui_app.py`) fail on the new `main_rows` signature; no task runs them in that gap (D-477). T4 owns
`test_ui_app.py` and runs it after T3.

Waves (no shared files inside a wave): W1 T1 -> W2 T2 -> W3 T3 -> W4 T4 -> W5 T5 -> W6 T6.

## Phase steps
1. Phase 3: reviewer reads spec + PLAN. Then the second architect dispatch writes `plans/this-day/validation/`
   and the `validationSha256:` pin (spec unchanged otherwise).
2. C2 approval by the owner. Phase 4: build branch `build/this-day` from main.
3. Phase 5: engineers per wave above; each runs only its own tests
   (`~/.venvs/gizzstream/bin/python -m pytest test/<file>`), one run at a time in the checkout.
4. Phase 6 review; Phase 7 validator runs the pinned plan; Phase 8 owner checks H1-H4 on the box and Sonos.

## Assumptions
- python-mpv `_set_property` from ui-menu is safe on an initialised handle (client.h "Multithreading"). If no jack
  adapter exists yet, `_do_volume` only updates `_saved`, and the first play's `_set_saved_volume` applies it.
- Reference renders run on the Mac with raqm, as for best-tape.
