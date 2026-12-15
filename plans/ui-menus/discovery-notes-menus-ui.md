# Discovery notes: menus-ui (Controller, screens, app wiring, visuals, tests)

Read-only pass at `main` = e9ee943. All paths are under /Users/drayensor/dev/gizzstream.

## Brief claims checked

- states.py 895 lines: CONFIRMED. app.py 605 lines: CONFIRMED.
- Screen functions in screens.py: CONFIRMED at the stated lines. Those are `boot` :480, `switching` :504, `main_menu` :584, `list_menu` :610, `confirm` :651, `info` :674, `notice` :689, `tape_list` :714.
- `RowView` at screens.py:63 with kinds item/back/muted/searching (kind field :68): CONFIRMED.
- `anim.ListMenu` :831 and `ShutDown` :768: CONFIRMED (the class lines; the decorators are one line above).
- Month notice `NOTICES["month"]` at states.py:51 and `_month` at :839: CONFIRMED.
- test_ui_app.py:2430 pins the notice: CONFIRMED. It is the constant `NT_MONTH`. It is used at :2448 (`nt_raise`), :2467-2481, :2484-2497 and :2500-2512 (parametrized "month" kind). :2495-2497 also checks that the hint wraps to two lines.
- Ambient obeys `Controller.visuals`: CONFIRMED. It is read once in `__init__` at states.py:111 (`getattr(settings, "visuals", True)`, so the controller keeps its own copy). `_ambient_due` at :775-777 and `_warm_opening` at :783 read it. The default is `Settings.visuals` at settings.py:31.
- docs/UI.md "The app" at :570: CONFIRMED. :574 is the "menus are the next build" line. :616-617 give the 250 ms coalesce and the 3 s check, and :624 says "Stop, Year and Month holds do nothing".
- Other brief lines in my area, all CONFIRMED:
  - `COALESCE` :31, `DISAGREE` :32.
  - `_tap_skip`/`_flush_skip` :652-679.
  - `call_done` :291-298.
  - `_step_play` verify :611-614.
  - `on_position` :248-264.
  - `OPEN_AHEAD` :38.
  - Opening/Closing pre-build :779-794, with the Closing ask at :790.
- DIFFERS, the default-UI pins: they are not only at test_ui_app.py:65-76. See item 5.
- DIFFERS, `restart_with_options` is not in the ui package. It is `livemusic.py:1009-1016` (`config.optd.update`, `config.save_options`, show text, `sys.stdout.flush()`, `os.execv(sys.executable, [sys.executable] + sys.argv)`). The ui package must make its own execv path. The classic tests that lift it are test_sonos.py:3159-3254.

## 1. `Controller` (timemachine/ui/states.py)

**States.** boot, loading, collecting, dial, travel, cantplay, playing, paused, ambient, notice, sleep, tapes. `_enter(state)` (:358-363) bumps `_n`, sets `self.screen = "state:n"`, and sets `_labels` and `_entered`. `handle` drops any event whose `event.screen != self.screen` (:314).

**Dispatch tables** (:875-895). `PRESS[state][control] -> method name`, `HOLD`, and `TURN[state] -> method`. A new state needs rows in all three.
- `_labels_for` (:365) returns `{}` for every state but dial, playing and paused. So hold labels and hold bars are inactive in menu states, as in tapes.
- `HOLD` has no row for notice, tapes or the menus, so "holds do nothing inside menus" is free.

**Month today.** `PRESS` dial/playing/paused map "month" to `_month` (:877, :880, :882), which calls `_show_notice("month")` (:839).
- Ambient: `_ambient_press` (:818-824) makes Month only close Ambient. It runs `_close_ambient` (posts `Closing`, sets `_spin_at = now + CLOSE_WAIT`) and `_enter("playing")`.
- `TURN` for ambient, playing, paused, travel and cantplay is `_to_dial_turn` (:547).
- Sleep: every control goes to `_wake` (:760-768). It shows `_sleeping_from` and does nothing else. Month on Sleep therefore already "only wakes".

**Leaving a screen and returning.**
- `_show_state(state, now)` (:697-704) redraws "the screen it came from". It handles only "playing"/"paused" (when a tape exists, entering playing or paused by `play_state`, then `_post_play(bump=True)`). Anything else goes to the Dial via `_post_dial(settled=True)`.
- GAP: `left="ambient"` falls to the Dial. The menu needs its own origin rule for ambient.
- The tape list is the working precedent (:706-739). It holds `TapeList(iso, ids, sel, left, playing)` (:89), where `left` is the origin state. Stop, Month and 30 s idle (`TAPES_IDLE` at :42, checked in `_step_screens` :859-861 as `now - self._touched`) close it with `_show_state(left)`. It posts `Static("Tapes", lambda: screens.tape_list(...))` with `knob=True` on turns.
- `_touched` is set on every non-stale event (:317), so "30 s with no input" is `now - _touched`.

**Requests and commands out.**
- `self._post(request, knob=False)` (:152) goes to the renderer. It is held while a hold bar is up, and redirected to `_sink` during wake.
- Player commands go through `_emit(name, *args, counted=True)` (:407) into `_commands`. The app reads them with `take_commands()`. `COUNTED = (play, stop, pause, resume, jump_to, seek)` increments `_pending`, and the app's `("done", name)` message calls `call_done`.
- Non-counted commands today: `save`, `cancel_play`, `audio_device`, `seen_dial_hint`.
- Seams the app injects: `lookup(iso, shownum)`, `tapes_of(iso)`, `pre_for`, `rng`, `today`, `settings` (read once in `__init__`; no reference is kept, :106-114).

**Notices.**
- `NOTICES[kind] = (seconds | None, title, message, hint)` (:48-53) are static strings. Only `{room}` is formatted (:836). The kinds are sonos, rollback, month and nowifi.
- `Notice(kind, left, until)` (:88). `_show_notice(kind, now, room="", left=None)` (:832) enters "notice" and posts `Static("Notice", lambda: screens.notice(title, message, hint))`.
- `_notice_close` (:842) calls `_show_state(n.left)`. It cancels the load first for "nowifi". `_step_screens` (:851-858) closes timed notices.
- Every control and every knob closes a notice and does nothing else (`PRESS["notice"]` and `TURN["notice"]` at :885 and :894).
- GAP: the menu's notices need runtime texts (previous speaker name, "Couldn't restart"), a `left` that is a menu state (`_show_state` can't return there), and a "no control closes it yet" variant (the update check).

**Confirms.** There is no confirm state yet. `screens.confirm` exists with Static as its pattern.

**Sleep and Ambient interplay a menu must respect.**
- `_step_screens` (:862-865) sleeps only from dial or paused after `SLEEP_AFTER` with `play_state != "play"`. The `_entered`/`_touched` max keeps a menu open from sleeping soon.
- `_ambient_due` (:776) needs `state == "playing"`, so Ambient never opens inside a menu.
- `_step_dial` runs only on the Dial.
- `_step_play` (:606-624) still runs in menu states. It flushes bursts, verifies tracks, judges OFFLINE, and calls `_post_play` only when state is playing, paused or ambient (:623).

**Landmines for "music keeps playing; Play/Pause, FFwd, Rew leave the menu open".**
- `_toggle` (:626) calls `_enter("playing"/"paused")` and posts a Spin. A menu needs a variant that emits pause/resume and updates `play_state` but doesn't leave the menu.
- `_tap_skip` (:652) calls `_post_play`, which posts a Spin over the menu (guard needed). It also sets `_burst`, which `_step_play` flushes. That part works unchanged.
- `_seek` posts only for playing/paused (:686). Not a problem.
- `on_ended` (:270) acts only in playing/paused/ambient, so a show ending while a menu is open is lost. `on_external_pause` (:277) updates `play_state` but doesn't redraw, which is fine.
- `on_playing`'s `_arriving()` is true only for travel or the nowifi notice (:828). The tape pick and random flows enter Travel from a menu normally.

**What a delegating `menus.py` needs from `Controller`.**
- The Controller keeps the `Notice`-like origin record. Add `("menu", ...)` states to `PRESS`/`TURN`. Hold tables stay empty.
- Menu code needs: `clock`, `renderer._post` (the hold-bar rule), `_emit`, `_enter`, `_show_state` (extended for origin = "ambient" and "menu"), `_touched`, `tape`, `play_state`, `model`, `lookup`, `_tapes_here/_focus_iso`, and `bands` (for `theme.band`).
- Recommended shape: `menus.py` has a pure `Menus` object, created by the Controller and given a small host interface (`now`, `post`, `enter`, `emit`, `show_origin`, `visuals` get/set). It returns plain values. `menus.py` must not import `states` at module level, because `states` imports it. The `import_bound` test is satisfied automatically (see item 5).

## 2. Screens and animations (screens.py, anim.py)

**Dataclasses and signatures.**
- `RowView(text, value="", kind="item", collection=None, palette=None, scene=None)` (:62-71).
- `main_menu(rows, sel, acc, title="Menu", current=None)` (:584). Three 37 px rows, value line under the name. `current` is an index drawn as a dot. It draws via `Static`, not `ListMenu`.
- `list_menu(title, rows, sel, acc, current=None, rot=0.0)` (:610). Four 27 px rows. `current` is the row text, matched with `one_line(row.text) == current`. Mini record when `row.collection` is set. `kind="searching"` draws the text plus 1 to 3 dots (`1 + int(rot) % 3`). `kind="muted"` draws MUTE.
- `confirm(title, question, note, yes, sel, acc)` (:651). sel 0 = Cancel (default), 1 = the yes label. There is a fixed black box at x 120 to hide the counter.
- `info(pairs)` (:674). At most 4 `(label, value)` pairs. Values are plain strings, so "..." needs no change.
- `notice(title, message, hint=None, color=AMBER)` (:689). It has no record. A caller passes the accent through `color`.
- `tape_list(identifiers, sel, acc, playing_index)` (:714) is `main_menu` with a trailing `RowView("Back", "Keep the current tape", kind="back")`.
- `boot(rot, title, status, sub, tex, ring, title_color)` (:480). `switching(collection, rot)` (:504) wraps it for S11c.

**How the displayed elements are represented.**
- `n/total`: `_menu_frame` (:555-567) draws `pos+1/total` top right, counting every row including BACK.
- Scrollbar: `_scrollbar` (:575-581). A 2 px bar at x 158-159, drawn only when total > visible.
- "Second-row scrolling": `top = sel - 1` (clamped), so the selection sits on the second visible row when scrolling (main_menu :592, list_menu :618). There is no marquee (SPEC GZ-D-009 forbids it). Long text is ellipsised.
- BACK: just a row. `kind="back"` is "drawn as item" (:68). It has no special look. The controller puts it last and guards it.
- Hard stops: `_clamped`. The skip-muted/searching rule is only in the docstring; the controller must do it. `tape_list` shows no existing skip logic, so `_tapes_turn` doesn't skip anything either.

**Animations.**
- `ListMenu(title, rows, sel, acc, current)` (anim.py:830-843). Rate 2.5 fps, length None only when a row is "searching", else a still. `current` is passed as text; there is no `ROWS`-only knob handling beyond `Frame(..., ROWS)`.
- `Static(name, draw)` (:126) is for main_menu, confirm, info, notice and tape_list. Posts with `knob=True` skip the crossfade (render.py:279, :390).
- `Boot(title, status, sub, collection=None)` (:294) spins the record. A collection gives S11c. Another `Boot` posted over a Boot continues the turn. `Boot(title=("BE RIGHT", "BACK"), status="Restarting", ...)` therefore gives the Restart screen with no new code.
- `ShutDown` (:767-781) has fixed text `SHUTDOWN_TEXT = (("SEE YOU", "SOON"), "Shutting down", "Unplug when it goes dark")` (:81). It does 40 frames of slowing, then the light fade, with `dark_after=True`.

**What the rulings need that is missing.**
- A muted row in S10 (TAPES with one tape or none): `main_menu` ignores `kind`. Only `list_menu` handles "muted". Needs a change in `main_menu`, or the whole menu goes through another path.
- Skip logic for muted/searching rows: nothing exists, so it goes in `menus.py`.
- Notice with a spinning record (UPDATE statuses): `notice` has no record and `Static` doesn't spin. Options: (a) reuse `Boot` (two big title lines, 14 px status, 12 px sub) for the update screens, with no new drawing; (b) add a spinning-notice request. `Boot` is cheapest, but the layout differs from `notice`. Needs an owner or architect call, since the brief says "notice-style".
- The S16d notice ("SPEAKER CHANGED" in accent, room name big, hint) is `screens.notice` with `color=acc`; it fits.
- A LOOKING row with dots, "NO SONOS FOUND" muted, and Info "...": all work with existing views (`kind="searching"`, `kind="muted"`, a plain string). One catch: the text of a "searching" row is upper-cased with `"."*(1..3)` appended. So pass "Looking" with no dots.
- `list_menu`'s `current` matches by text. Duplicate room names would double-mark.
- The S10 "value" for UPDATE ("Get the latest version") is a plain string; no problem.
- The Info value is fitted to `W-10` with an ellipsis. A long SSID is cut.

## 3. app.py wiring

**Threads.** `ui-app` (`_app_loop` :281, only `handle` + `tick`), `ui-player` (`_player_loop` :366), `ui-loader` (`_load` :302), plus the renderer and `ui-prebuild`. `start()` :508 starts the three app threads, all daemons. Any exception ends the process via `_die` (`os._exit(1)`).

**Posting and receiving.**
- Workers post tuples to `self.inbox` through `_post(message)` (:252, which also sets `_wake`).
- `tick()` (:179) drains up to `INBOX_ROUND = 200` messages through `_receive` (:192-234, an if-chain on message kind that calls `Controller.on_*`), then `controller.step()`, then `_dispatch()`.
- The controller's commands go through `_dispatch` (:236) onto `self.work` (a `queue.Queue`, oldest first). `ui-player` is the only consumer.
- `cancel_play` is special: it bumps `_cancelled` and sends nothing. `play` gets `made=self._cancelled` inserted and starts `_warm`.
- `execute(item)` (:388) runs `getattr(self, "_do_" + name)(*args)`. It catches and logs `name, type, _code` (no text). It posts `("done", name)` for `COUNTED` names.
- A new job is therefore: a controller `_emit("name", ...)`, a `_do_name` method, and result messages posted back, handled with a new `_receive` branch and a `Controller.on_*`. All under `self._ctl`.

**Where new jobs go, and the blocking risk.**
- ui-player is serial. A blocking job (10 s Sonos discovery, `iwgetid`, `follow_update`, a 5 s sudo call) would stall every player command and the 1 s position read. The brief says the speaker switch runs on `ui-player` (ruling 7), so that one belongs there.
- Discovery, Info reads, and update follow should not. Recommend a second worker thread (`ui-menu` or `ui-work`) with its own queue and the same `execute`-style dispatcher. Info needs a worker that "blocks 10 s without blocking the app thread", and both threads satisfy that. A separate thread also keeps a 10 s discovery from delaying skips.
- The controller is not thread-safe. Everything goes through the inbox, as today.

**Player state in the app (needed for the switch).**
- `self._adapter` (PlayerAdapter), `self._playing = (tape.identifier, venue, iso)` (:415). It does not keep the tape object. A switch needs to reload "the same tape at the same track", so `_do_play` must also keep `tape` (and its row/artist).
- `_make_player(post)` (:368) is called once in `_player_loop`. `default_player` (:534-544) runs `sonos.choose_player(sonos.saved_speaker(config.optd), GD.GDPlayer, discover=...)`, then wires `play_state_observer` and `property_observer("playlist-pos")` to `post`. A switch needs a second factory, `make_player(post, speaker)`, with the same observer wiring, and a way to reuse one `GDPlayer` (a `_jack` cache in the app).
- `_idle()` (:490) posts `("position", pos, dur, read_at, track_index)` each second. After a switch it reads the new adapter, so swapping `self._adapter` on `ui-player` is enough.
- `_do_save` (:467) uses `self._adapter.player`, so save also follows the new player. `_set_saved_volume` (:430) reads `self._volume_set`. On a switch to the jack its first-use volume rule may need a reset.

**Saving and restart.**
- `("save",)` is emitted every `SAVE_EVERY = 5.0` s (:352). `_do_save` calls `adapters.save_state(current, player, jack_volume, path)`, which writes in place (adapters.py:345-349, plain `open(path, "w")`, no temp file). The ruling-5 change is inside that function.
- Menu actions that must "save state first" (Artist switch, Restart, Shut down) can emit `("save",)` and then the follow-up. Because `ui-player` is serial, queue order guarantees the save runs before a later job.
- There is no restart hook in `app.py`. Add `App._restart(...)`, as `os.execv(sys.executable, [sys.executable] + sys.argv)`. `app.py` is a wiring file, so `os` and `sys` are allowed. Make it an injectable seam, as `make_updater` and `record_health` are, so tests don't exec. The Artist switch also needs `COLLECTIONS` written through the new keep-every-key helper, then `config.optd` updated (mind the string/list trap in ARCHITECTURE "Traps").
- `ui-loader` holds `collections` (`self.collections`, :94, :322).
- Sudo commands: no `subprocess` use in app.py today. `follow_update` is `updater.follow_update(show)` (the app already imports `updater as release`, :24). Run these on the new worker thread and post results.

**Controller notice and exit-the-menu messages.** The app needs `_receive` branches for: discovery rooms (incremental and final), the switch result, info values, the update status, and the restart/shut-down sudo result. Each is a message into the Controller through a new `on_*`.

## 4. Visuals

- `Settings.visuals: bool = True` (settings.py:31). `load` accepts it only if `isinstance(v, bool)` (:127). `SETTING_KEYS` (:24) includes "visuals".
- ui.json is written by `settings.save(settings, path)` (:172-201). It keeps `settings.file` as loaded, overwrites only keys whose value differs from `settings.loaded`, writes a mkstemp file in the same folder, and `os.replace`s it. There is no `fsync`. It returns False on `OSError`. It keeps a broken file as `ui.json.broken`. Only `_do_seen_dial_hint` (app.py:463-465) uses it today, and it is the pattern to copy: set `self.settings.X` on the worker, then `ui_settings.save(self.settings, self._settings_path)`.
- Toggling twice works with `save`, because `file` and `loaded` stay as first read. A toggle back to the loaded value writes the original `file` value again.
- The Controller has its own copy: `self.visuals` (:111), a plain attribute. No setter or settings reference. Menu toggle must (1) flip `Controller.visuals` on the app thread (it then reads the new value in `_ambient_due` and `_warm_opening`), (2) emit a command so `ui-player` or the worker sets `settings.visuals` and calls `ui_settings.save`.
- Turning visuals Off while Playing: `_warmed` stays set for the idle spell. Turning On again needs the idle timer to restart, which a menu close does through `_touched`.
- A ready `_do_visuals(on)` is the natural command name. Missing from the brief: a save failure is silent (returns False). Whether to show a notice on failure is a decision.

## 5. Tests

**Structure.**
- test/test_ui_app.py (about 3600 lines) has one section per key, named `test_<key>__<detail>`. Rigs:
  - `FlowRig` (:307) is a Controller with `AppClock` and `RecordingRenderer`. Its `press/turn/hold/after/dial/start_show` helpers drive it by hand.
  - `HoldRig` (:1981) adds two-tape dates, a `types.SimpleNamespace` of settings (`visuals`, `ambient_delay_s`, `bands`, `seen_dial_hint`), `tapes_of`, `rng` and `pre_for`, and a moving position (`run(seconds, track)`).
  - App-level tests build an `App` with fakes (about :638).
- test/ui_fakes.py has `FakeClock` (ms), `Gpio`, `AppClock` (:126, seconds, `advance`, `sleep` doesn't wait), `RecordingRenderer` (:144; `posts` as `(request, knob)`, `calls`, `requests()`, `hold/release/sleep/wake/stats`; anything else raises `NotImplementedError`) and `BlockingPlayer` (:183; `play` blocks on an Event; calls recorded; unknown attribute raises).
- `jump_to` appears only in test_ui_app.py (39 hits). No other file pins the coalesce.
- test_ui_menus.py doesn't exist. It can reuse `HoldRig` only if the rigs move to `ui_fakes.py` or are imported; today they live in test_ui_app.py. Decision: copy a menu rig into `ui_fakes.py` or import from `test_ui_app`.

**Tests that pin the month notice (to update, not delete).**
- `NT_MONTH` :2430, `nt_raise` :2439-2448, `test_notices__rolled_back_shows_5_s_and_month_4_s` :2467-2481, `test_notices__month_shows_on_the_dial_and_on_both_playing_screens_and_its_hint_is_not_cut` :2484-2497, and the "month" parameter of `test_notices__any_control_closes_a_timed_notice_and_does_nothing_else` :2500-2512. The `nt_shows`/NT_SONOS/NT_ROLLED/NT_NOWIFI helpers stay. The wrapped-hint check at :2495-2497 is only for the month hint.
- `NOTICES["month"]` is removed, so `sonos` and `rollback` stay as the parameters.
- Also affected by Month changing meaning:
  - :2180 `test_holds__back_stop_month_and_30_s_of_idle_close_the_list_to_the_screen_it_left` (Month closes the tape list; menus will make Month go back one level).
  - :2291-2295 (Month hold does nothing).
  - :2526 `cantplay` (Month does nothing: still true, as Month press on cantplay has no row).
  - Tests using `rig.turn("month")`, which is the knob and not the button: untouched.

**Tests that pin the `UI` default.**
- :65-67 `test_switch__pick_ui_missing_or_classic_runs_classic_with_no_warning`. A missing key must now give gizz. The "classic" half stays.
- :74-77, :80-83: the "anything else" and "78rpm" tests are unaffected.
- :86-90 `test_switch__default_options_say_classic` pins `default_options()["UI"] == "classic"`. The brief's :65-76 missed this one.
- :100-182 (`ui_switch` tests) use `OPTIONS` without a UI key and read `UI` back. They change if `ui_switch.py` uses the new helper, but expected values stay.

**Tests that pin `COALESCE = 0.25` (implicitly: no test names the constant).** With 0.6 these send nothing at the old times.
- :1604-1616 `five_ffwd_taps...250_ms_after_the_last`: 5 taps 0.05 apart, then `after(0.19)` empty, `after(0.02)` sends. Rewrite with the new constant.
- :564-577 (`after(0.3)` at :568), :1619-1629 (:1622), :1632-1645 (:1635), :1648-1652, :1655-1660, :1663-1677 (:1667), :2368-2377 (:2374). All expect `jump_to` after 0.3 s.
- :1632-1645 `the_players_track_is_shown_when_it_still_differs_3_s_after_the_jump_returns` pins `DISAGREE = 3.0` (`after(2.0)`, then `after(1.2)`). Ruling 12's 4 s window changes it.
- :3207 and the UI.md text at :616-617 ("250 ms", "3 s") need updating with them.
- test_ui_input.py's `DOC_TIMINGS` includes "0.25 s", but that is the input hold bar (`BAR_SECONDS`), not the coalesce.

**`import_bound` (test_ui_app.py:3522-3626).**
- `module_level_outside(UI_DIR)` globs every `*.py` in `timemachine/ui`. Only `app.py` and `adapters.py` (`WIRING_FILES`) may import outside the stdlib, numpy, PIL and `timemachine.ui*` at module level. A new `menus.py` is covered automatically as a non-wiring file. It must import only stdlib, numpy, PIL, and `timemachine.ui` modules, and must not import `livemusic` at any level (`livemusic_importers`).
- `__init__.py` must stay one docstring that names `app.py states.py adapters.py settings.py prebuild.py input.py display.py` and never "ui.input" (:3619-3626). `menus.py` need not be named there, but the docstring is a good place to list it. Adding it breaks nothing.
- The circular-import trap: `states.py` imports `menus`. `menus.py` must not import `states` at module level (it is still allowed inside functions).

## Decision candidates (architect to settle; my recommendation)

1. **Where the menu state lives.** Recommend a `Menus` class in `menus.py`, owned by the Controller, with its own sub-states. Sub-states ("menu", "artist", "speaker", "info", "confirm", "update", "menu_notice") are Controller `state` names so they get tokens, `PRESS` and `TURN` rows through the existing tables. Alternative, a single "menu" state with an inner stack: simpler tables, but the token wouldn't change on each level, so a stale event could act on a new level. Recommend a distinct `state` per level.
2. **Origin record.** One `menu_from` field (dial, playing or paused, ambient) kept for the whole menu. `_show_state` gets an `ambient` case. Recommend: return from an ambient origin to Playing (a fresh `Spin`, no Closing replay), and let the idle timer start Ambient again. The brief says "redrawn as it is now".
3. **Month from Ambient.** Skip `_close_ambient`'s `Closing` and enter the menu directly (ruling 2), so `_spin_at` stays None. The menu draws over whatever the ambient scene is. The renderer's `Static` without `knob` would crossfade from the ambient scene; recommend `knob=True` so it cuts.
4. **Play/Pause, FFwd, Rew in a menu.** Add menu variants (`_menu_toggle`, `_menu_skip`) that reuse `_emit`, `play_state` and `_burst` but never `_enter` or post a Spin. Make `_tap_skip`/`_toggle` take a `show=` flag, or guard on `self.state`. `on_ended` while in a menu needs handling: set `play_state = "ended"` and let the return redraw.
5. **Rows skipped by the knob.** Hard stops, with muted and searching rows skipped. If all other rows are muted, stay put. Implement in `menus.py` as a pure `next_row(rows, sel, direction)`. Recommend one row per detent (`direction` only, ignoring `steps`) to honour "one row per detent". `_tapes_turn` uses `steps` today, so the two differ. Check whether `steps > 1` ever occurs outside undo (input.py:55, :191, :223: only an undo gives `steps > 1`). If so, using `max(1, steps)` would move several rows after an undo; recommend clamping to 1.
6. **A muted S10 row.** Change `main_menu` to honour `kind="muted"` (MUTE text, no chevron on that row), and keep the tape list unchanged.
7. **Update status screen.** Recommend `Boot` (two-line title, e.g. "UP TO DATE" or "NO NETWORK", plus status/sub) for the spinning-record notice. It needs no renderer work. The alternative, a new spinning-notice request, costs a reference PNG and a golden test. Ask the owner if the Boot layout is acceptable; the brief says "notice-style".
8. **Restart / Shut down screens.** Restart: `Boot(("BE RIGHT", "BACK"), ...)`. Shut down: the existing `ShutDown` (text fixed in `SHUTDOWN_TEXT`). Both need no new anim code.
9. **A second worker thread** (`ui-menu`) for discovery, Info, `follow_update` and the sudo commands. The switch runs on `ui-player` as ruled. This keeps skips live while discovery runs. The inbox is already thread-safe. Add `("rooms", rooms, done)`, `("info", values)`, `("update", status)`, `("switched", ok, name)` and `("power", ok)` messages.
10. **Player factory for the switch.** `make_player(post, speaker=None)` with the observer wiring in one place, a `_jack` cache so one `GDPlayer` exists per process, and the app keeping the loaded tape object in `ui-player`'s state (`_playing` gets `tape`). `config.optd["SONOS_SPEAKER"]` must be updated before `choose_player` reads it. Saving goes through the ruling-5 helper after the switch succeeds.
11. **Notice generalisation.** Replace the `NOTICES` lookup with a `show_notice(title, message, hint, seconds, left, color)` that accepts runtime texts. Keep the `NOTICES` dict for sonos, rollback and nowifi. `Notice.left` gains the menu origin, and `_notice_close` goes back through one `_return(left)` that handles the menu states.
12. **D-115 fix (tape from another band's row).** Make the tape rows carry an artist: `App._do_facts` stores `(venue, names, artists)` (the `ArchiveAdapter.tapes(iso)` objects have `.artist`). Add `artists_of(iso)` next to `tapes_of`, so `_post_tapes`, `_start_travel(shownum)` and `App._warm` can name the right collection. `_pick` already selects by `row`. Today `lookup(iso, 0)` and `_warm(iso, shownum)` use the first artist.
13. **Testing.** Put a menu rig (`HoldRig` plus a fake host) in `test/ui_fakes.py` so `test_ui_menus.py` can import it. Keep the existing rigs in `test_ui_app.py` (moving them risks the `import_bound` and doc-timing tests). A fake discovery worker and a fake `follow_update`/sudo run with the fake clock, no real sleep.
14. **Coalesce and verify rule (ruling 12).** `COALESCE` becomes 0.6 and `DISAGREE` becomes a 4 s window that also covers queued and running jumps. I counted 9 test sites to update (see item 5). `call_done` (:297-298) sets `_verify_at`; with `_pending["jump_to"]` the rule "queued, running, or under 4 s since the newest returned" is already visible to the controller. `busy` is `any(_pending.values())`, which includes other commands, so a dedicated `_pending["jump_to"]` check is cleaner for the verify and `on_position` guards (:262-263, :611-614).

Not verified (no run possible here): that `main_menu`'s Static posts push only changed rows on unit 1 at the needed speed; the full SPEC S13 text for the confirm screens (I read S10, S11, S16, S12 and notices only); `sonos.find_rooms`/SoCo incremental discovery (another discoverer's area).
