# Amendments: this-day

Memo: none (the brief's Rulings 1-6 settle every behaviour-level choice; the rest are spec route-backs RB1-RB6). Decisions continue the global series (last D-441, best-tape). Next durable UI decision: GZ-D-028 (GZ-D-027 already exists in `docs/UI.md:817`; the brief says the series ends at GZ-D-026).

## Owner rulings

## Decisions made (Phase 2, architect)
- D-442. S10a is regenerated with S10b and S10c, and `ui_samples.MAIN_ROWS` becomes the real 14 rows (UPDATE included). Reason: the counter `1/10` becomes `1/14`; a trial render of S10a with the new rows failed `compare` (45 pixels over 24, limit 10). Ruling 5's "only S10b, S10c" cannot hold for S10a.
- D-443. `app._pick` is unchanged; THIS DAY and tour pass `shownum = artists[iso].index(artist)`. Reason: `DateModel.set_date` keeps `shownum` an artist index; on a one-artist date it is 0, so `tapes[0]` (the best, best-tape ranking) plays; on a two-band date `_pick` picks that artist's first (best) tape.
- D-444. THIS DAY and tour read `self.model.snap` (the loaded archive: the chosen bands); the THIS DAY list is taken once when it opens (`_this_day`). Reason: a band change restarts the program, so the snapshot is the box's bands; a fixed list keeps `sel` meaningful while venues arrive.
- D-445. A THIS DAY row's value is `lookup(iso, shownum)[1]`, `...` while empty. Reason: the same source as the Dial; a date whose venue is truly empty keeps `...` (rare, harmless).
- D-446. Every `_do_facts` posts `("facts", iso)`; `on_facts` ignores it off the `thisday` level. Reason: one message, no per-caller flag; the cost is one queue item per facts read.
- D-447. THIS DAY passes `current=None` to `main_menu` (no in-use marker). Reason: the ruling names no marker; Select on the playing row already goes back to it.
- D-448. A tour load off Playing is a `Loading` with `quiet=True`, not a new screen state. Reason: `_is_current_load`, `cancel_play` and replacement by a later `_start_travel` keep working unchanged.
- D-449. When a quiet load reports playing, the controller enters Playing if the screen is Playing/Paused/Ambient (the menu closed first), and moves the Dial's date to the new show unless the Dial is shown or is what the menu/notice returns to. Reason: avoids Paused shown over music; keeps the owner's Dial browsing.
- D-450. A quiet load's `NO_AUDIO` limit applies in every state, checked before the existing Travel/Dial rule; giving up keeps `play_state = "ended"` and re-posts the Dial when on it. Reason: Ruling 3 "given up quietly: the box stays Ended"; `_cancel_load` would set `stop`.
- D-451. With tour on, a show ending on the Dial (or the tape list, a notice, sleep) sets `play_state = "ended"` before the quiet load. Reason: the give-up path needs "Ended" to stay true; with tour off `on_ended` is unchanged.
- D-452. Tour runs only from `playing`, `paused`, `ambient` and `TOUR_QUIET` (dial, tapes, notice except kind `setup`, sleep, menu, artist, speaker, confirm, info, thisday, volume), with `loading is None` and not `_player_stopping()`. Reason: Ruling 3's never-list plus the screens where a load is already running or the box is not ready (boot, loading, collecting, travel, cantplay).
- D-453. Tour needs `play_state == "play"` when the end arrives. Reason: Ruling 3 "a show that ends by itself"; a paused or stopped show does not end.
- D-454. The tour play reuses the `play` command; the controller logs `tour: next show <iso> <artist>` (`logger.info`). Reason: no app change needed; it answers the brief's REPORT item 5.
- D-455. "Only the newest level" uses `app._volume_want` (set in `_dispatch` on ui-app) and `_volume_done` (ui-menu): each queued `("volume",)` applies the latest wanted level once. Reason: one attribute write is atomic under the GIL; no queue scan or extra lock.
- D-456. The set targets `self._adapter.player` when the adapter exists, is not Sonos and no swap runs; otherwise only `_saved` changes. Reason: the jack player in use; never a Sonos call (GZ-D-004).
- D-457. The controller's level comes from `on_loaded(volume=...)` (`_saved.volume`, else `jack_volume`), rounded and clamped. Reason: the controller holds no file; the ui-loader reads `_saved` before posting `loaded`.
- D-458. `adapters.save_volume` reads, sets `VOLUME`, and writes atomically; `adapters.STATE_LOCK` serialises it with `save_state`. Missing or corrupt file: start from `{}`; other read `OSError`: no write. Reason: Ruling 4 "keeping every other key, also when no show has been played"; ui-player and ui-menu would otherwise race on the file.
- D-459. `("volume_save", level)` is emitted on each close path and runs on ui-menu after the set (same FIFO queue). Reason: the file gets the level the player has.
- D-460. "On the jack" is `Controller.speaker == "This box"`. Reason: the existing SPEAKER value source (`on_output`), no new seam.
- D-461. `menus.main_rows` gains keyword-only `today, today_count, tour, jack, level` with no defaults. Reason: no hidden fake date; every caller states the facts.
- D-462. `screens.volume` uses `_menu_frame` with the counter hidden as `confirm` does, and the `_progress` bar look. Reason: no new font or drawing primitive (Ruling 5).
- D-463. `MenuRig` takes `today` as a parameter (date or callable). Reason: the fixed `today=` keyword collides with `extra`.
- D-464. Only the brief's `test-file: test/test_this_day.py` is declared; the updated test files are named in R1, R15, R16. Reason: the orchestrator asked for the brief's lines verbatim; V1 requires the new file.
- D-465. Samples: S10b `sel=3` (THIS DAY highlighted), S10c `sel=12` (SHUT DOWN; window RESTART/SHUT DOWN/BACK), S22a `sel=0` with known and `...` venues, S22b `sel=4`. Reason: keep each reference's old meaning (scrolled, end).
- D-466. The durable UI decision for the three rows is GZ-D-028. Reason: GZ-D-027 is taken (best-tape).

## Decisions made (Phase 3 fixes)
- D-467. One give-up helper `_give_up_tour(stop=True)` for a quiet load: `cancel_play`, plus `stop` when `_pending.get("play")` (the play is in flight), `loading = None`, `play_state` stays `"ended"`, the Dial re-posted when shown. Reason: review 1; `_cancel_load`'s in-flight rule without its `play_state = "stop"`, so Ruling 3's "stays Ended" holds and a late play never sounds.
- D-468. `_stop` and `_dial_stop` call it with `stop=False` before their own work. Reason: review 2; their own `stop` follows on the same ui-player FIFO, so a second stop would be redundant; Stop then sets `"stop"` as today (Ruling 3: Stop unchanged).
- D-469. `_speaker_switch`, `_artist_switch`, `_confirm_choose` (power and Wi-Fi, after CANCEL) and `_row_update` give up a quiet load first; the switch then carries the ended show's track, position and `"ended"`. Reason: review 3; Ruling 3 "never while a switch, Restart, Shut down, Wi-Fi setup or Update runs".
- D-470. A `_start_travel` with the same key as a quiet load turns it into the Travel load (`quiet=False`, `started=now`) and emits neither `play` nor `cancel_play`. Reason: review 6; avoids the show starting twice; `started=now` gives Travel its full `NO_AUDIO` window.
- D-471. `_dial_home()` decides whether a quiet load may move the Dial's date: the Dial shown, or the return target of the menu (`menus.origin`), notice (`_notice.left`), tape list (`_tapes.left`) or sleep (`_sleeping_from`), a menu level in that chain resolving to `menus.origin`. Reason: review 5; D-449 for every screen over the Dial.
- D-472. "Ended on Paused -> Travel" is kept as a branch but no control path reaches it (Paused is entered only with `play_state` not `play`); the test forges the state. Reason: review 7; Ruling 3 lists Paused, D-453 needs `play`; recorded as an accepted residual.
- D-473. `_tour_quiet` posts nothing on any state; the Dial is redrawn only by `on_playing`'s existing Dial branch and by `_give_up_tour`; RB2 now follows `_wake`/`_show_state`. Reason: review 8; today's `on_ended` never re-posts the Dial.
- D-474. The S10 THIS DAY count is memoised in the controller (`_today_count`, keyed on the snapshot object and `(month, day)`), not cached on `Snapshot`. Reason: review 9; keeps `adapters.py` to the brief's two helpers and `Snapshot.of` unchanged; a new day or snapshot recounts.
- D-475. `app._volume_want` and `_volume_done` start `None`; `_do_volume` returns when nothing is wanted. Reason: review 9; the first set is never skipped.
- D-476. `_do_save` is unchanged: it reads the jack volume outside `STATE_LOCK`; the stale-`VOLUME` window is an accepted residual. Wrapping `save_state` in `STATE_LOCK` is the one change to an existing `adapters.py` function and goes on the approval card. Reason: review 10; reading inside the lock would change `_do_save` beyond the brief's app.py list, and the next 5 s save corrects the file.
- D-477. PLAN re-split: T2 is pure (menus, screens, samples, PNGs, `test_ui_screens.py`, `test_ui_render.py`, pure row tests in `test_this_day.py`); `test_ui_menus.py` and `ui_fakes.py` move to T3. Reason: review 4; each task's acceptance runs only files that its own changes can make pass.

## Route-backs (spec "Decisions beyond the brief")
RB1-RB6 in `spec.md`; defaults apply unless the owner changes them.

## Accepted residuals (review)
- AR1 (review 7, D-472). Tour from Paused is unreachable by any control: Paused shows a paused or stopped show, which does not end, and D-453 requires `play_state == "play"`. The branch is tested with a forged state only.
- AR2 (review 10, D-476). `_do_save` reads the jack volume before taking `STATE_LOCK`; a save running while a volume close's `save_volume` lands can write the older `VOLUME`. The next 5 s save (only while a show is loaded) or the save before Restart, Shut down or a band switch writes the player's level again.

## Denials
none

## Decisions made (Phase 5, T1 engineer)
- D-478. Temp-file write factored into private `adapters._write_state`, shared by `save_state` and `save_volume`. Reason: "as `save_state` does" without duplicating the code.
- D-479. `save_state` builds its JSON text before taking `STATE_LOCK`; the lock covers only the write. Reason: short lock, unchanged bytes.
- D-480. `save_volume` writes `json.dumps(state, indent=1, default=str)`, `save_state`'s format. Reason: one file format whichever writer wrote last.
- D-481. `save_volume`: `FileNotFoundError` and `ValueError` (corrupt or empty JSON) read as `{}`; any other `OSError` logs its type name and does not write. Reason: the spec's contract.
- D-482. `shows_on` matches the `-MM-DD` suffix over sorted `dates`. Reason: result is oldest first with no sort.
- D-483. `next_show` uses `bisect_right` on `dates`, so an `iso` that is not a show date starts at the next date. Reason: "first date after `iso`".
- D-484. The `STATE_LOCK` test holds the lock on the main thread and joins with timeouts, no sleeps. Reason: deterministic.

## Decisions made (Phase 5, T2 engineer)
- D-485. `menus.thisday_rows(shows, names, venues)` takes `names` and `venues` parallel to `shows`; a falsy venue shows `...`. Reason: spec fixes order not shape; T3 builds both from `shows_on`.
- D-486. S23 layout: number `DISPLAY(56)` centred at baseline y 66; bar x 10-149, y 76-83, track `OFF`, fill `acc`; hint `TEXT(9, "Medium")` centred at y 108. Reason: the hint at 10-11 pt was cut with an ellipsis in 150 px.
- D-487. `screens.volume` clamps `level` to 0-100 with the existing `_count` helper. Reason: a stray value cannot draw outside the bar.
- D-488. Test names `..._the_61_and_6` and `..._writes_61_screens_...` kept though they now check 65. Reason: a rename could read as a removed test.
- Process note: T2's first `menus.py` edit was made by a Python heredoc script, not Edit/Write (not denied); later edits used Edit/sed.

## Decisions made (Phase 5, T3 engineer)
- D-489. THIS DAY rows ask for facts through `lookup` in `_level_rows("thisday")`, no pre-ask loop. Reason: `app._ask` already dedups.
- D-490. One `_volume_ok` serves Select, Day, Year and Month: emits `volume_save`, then goes back. Reason: one close path.
- D-491. VOLUME's idle close saves and returns to S10, like Select (spec "MENU_IDLE returns to S10"). Reason: the spec's wording.
- D-492. `_give_up_tour` on the Dial re-posts the Dial and `_dial_stop` posts again; the double post is accepted. Reason: harmless redraw.
- D-493. `_today_count` caches on snapshot identity plus (month, day). Reason: D-474.
- D-494. `Loading` gains `quiet: bool = False`. Reason: existing constructors unchanged.
- Process note: T3 edited `test/test_ui_menus.py` and `test/test_this_day.py` with heredoc/Python scripts, not Edit/Write (not denied).
- Coverage gaps for Phase 9: power/Wi-Fi/Update `cancel_play` give-ups; S10 music keys in THIS DAY.

## Decisions made (Phase 5, T4 engineer)
- D-495. `_do_volume` with no adapter yet only updates `_saved`; the first play's `_set_saved_volume` applies it. Reason: PLAN assumption.
- D-496. `_dispatch` queues a bare `("volume",)`; `_do_volume` reads `_volume_want`. Reason: the spec's `_do_volume()` signature.
- D-497. A failed set logs `volume not set: <type>` and still updates `_volume_done` and `_saved`. Reason: one bad set does not stall later levels.
- D-498. A failed save logs `volume not saved: <type> (code ...)`. Reason: same shape as the other `_do_*` warnings.
- D-499. `_do_tour` mirrors `_do_visuals`. Reason: same settings-save path.
- D-500. `MENU_COMMANDS`' comment moved to its own line. Reason: line over 120 characters.

## Decisions made (Phase 5, T5 engineer)
- D-501. `docs/CODEMAP.md` unchanged. Reason: it lists files and purposes, not changed functions.
- D-502. THIS DAY, TOUR MODE and VOLUME are one GZ-D-028 bullet in `docs/UI.md`. Reason: GZ-D-027 is one bullet; small diff.
- D-503. ARCHITECTURE's tour text is one bullet in Menus. Reason: no new thread or file.
- D-504. CONTEXT says VOLUME sets the box's own output; Sonos volume stays in the Sonos app. Reason: matches the existing Sonos line.
- D-505. IMPLEMENTATION.md says the owner's real-box checks are still to do. Reason: neighbouring entries' convention.

## Decisions made (Phase 6 fix round)
- D-506. `on_loaded`'s level comes from `saved.jack_volume` (not `saved.volume` else `jack_volume`, D-457 wording). Reason: review 3; `jack_volume` rejects non-finite values and equals `saved.volume` for a valid file, 100 when missing.
- D-507. The non-finite test writes `etree_state.json` with raw NaN/Infinity literals. Reason: `json.dumps` in the `seeded` helper cannot write them reliably; matches a hand-edited file.
- D-508. `menus.py:54` (122 characters) left unwrapped. Reason: not named by the review; existing style.

## Decisions made (Phase 9 engineer)
- D-509. The UPDATE give-up case reaches the row with `open_menu` and `at_row`, not `open_row`. Reason: Select on UPDATE runs it, so the quiet load starts before that press.
- D-510. New give-up and music-key tests assert exact command lists with `==`. Reason: also pins that nothing extra is emitted.
- D-511. Restart, Shut down and Wi-Fi are confirmed with `menus.sel["confirm"] = 1`. Reason: row 1 confirms, CANCEL is row 0.

## Decisions made (Phase 10 fix round)
- D-512. The 20 s timeout give-up test filters the periodic `("save",)` and keeps the rest of the list exact. Reason: the autosave fires in the same window.
- D-513. The never-start tests assert no commands and no loading, not `play_state`. Reason: existing code sets `ended` in some of those states.
- D-514. Quiet-gate starts from `tapes`, `notice`, `sleep`, `artist`, `speaker`, `confirm`, `info` are forged by setting `state`. Reason: the gate is state-only; real routes are covered elsewhere.
- D-515. The threading race is fixed by dropping the `_volume_done` assertion there. Reason: a bounded poll needs real time; another test pins it.
- D-516. `test_a_play_already_on_the_player_is_followed_by_a_stop` (new file, Phase 5) folded into the parametrised give-up test. Reason: duplicate coverage.
