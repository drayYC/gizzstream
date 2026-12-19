# Amendments: fix-pack

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and,
for a new path, its `release:` line for the owner to approve.

1. R6, 3.2 (memo architect decision). S24 closes on idle after `TAPES_IDLE` and returns to the Dial unchanged,
   like BACK, following the tape list S08. No release line.
2. R6, 3.2 (memo architect decision). S24's accent is the highlighted band's colour (`theme.band(...)[1]`), as
   `_level_accent` does. No release line.
3. R2, 3.2, 3.3 (memo architect decision). The startup hold uses a new Controller argument `facts_known`, default
   None = the Dial opens at once, so existing rigs keep their behaviour; `App` wires it to `iso in self._facts`.
   No release line.
4. R6, 3.1 (memo architect decision). `Snapshot` gets `band_tapes: {iso: {band: n}}`, empty default, filled in
   `Snapshot.of`, so S24's counts need no facts read. No release line.
5. R4, 3.1, 3.4 (memo architect decision). The combined footer counts are a new value beside `year_counts`
   (`Snapshot.show_counts()`, unchanged `year_counts`), passed as a `combined` keyword through `anim.Dial`'s dial
   options to `screens.dial`. No release line.
6. R7 (memo architect decision; memo 1a mechanics). `test_r1_parity_with_reference` patches the design classes'
   dot drawing for the test's duration so the design draws its dots at all 9 wrap offsets; nothing under
   `plans/viz-scenes/design/` is edited. No release line.
7. R9, 3.7 (memo architect decision). Each early return in `_fseek` writes one INFO `sonos fseek: <outcome>`; a
   failed seek writes INFO `sonos fseek: failed` beside the existing ERROR line from `_command` with `_describe`.
   No release line.
8. R2, 3.2 (spec architect decision). While held, `on_loaded` calls `lookup` for the saved date so the facts read
   is queued on ui-player; nothing else would ask for it while the Dial is not drawn. No release line.
9. R8, 3.2, 3.3 (spec architect decision). The `switched` message gains `titles` and the mapped `track`;
   `on_switched` takes them as defaulted keywords, so a 4-element message still works. No release line.
10. R9, 3.7 (spec architect decision). The late hold seek is one `coordinator.seek(position=..., track=_sent_slot)`
   (SoCo 0.33 takes both), with `FSEEK_TRUST_SECONDS = 2.0`; the trust window stays open and `_sent_at` is not
   moved, so `_step`/`_jump` keep their 4 s rule. No release line.
11. R4, 3.4 (spec architect decision). The bar colour is `theme.NEUTRAL[1]` used directly in `screens.dial`; no
   new theme constant. No release line.
12. R6, 3.2 (spec architect decision). S24 is a Controller state `bandpick` with a `BandPick` namedtuple, not a
   menu level (it opens from the Dial, not S10); it is in `TOUR_QUIET` like `tapes`. No release line.
13. R4, 3.2 (spec architect decision). "More than one band" is `Snapshot.bands() > 1`, computed with the counts
   once per snapshot in `on_loaded`/`on_snapshot`, not per post. No release line.
14. R7, 3.8 (engineer decision, T2). The R7 tests use their own art fixture (`fp_art`) and import helpers from
   `test_viz_scenes.py`; importing its autouse `empty_home` would have applied to every fix-pack test. No release line.
15. R9, 3.7 (engineer decision, T3). `_fseek` takes whole seconds (`jump = int(jump)`): the screen sends 30.0 and
   -15.0, and `_time_text` raises ValueError on a float, so no hold inside a track reached the room. No release line.
16. R9, 3.7 (engineer decision, T3; re-review item 1). The player notes its own pause and resume times (`_pauses`),
   so the lagging estimate leaves paused time out. A pause made in the Sonos app is not seen. No release line.
17. R9, 3.7 (engineer decision, T3; re-review item 2). An unknown slot inside the window sends no seek and logs
   INFO `skipped, position unknown`. No release line.
18. R9, 3.7 (engineer decision, T3; re-review item 3). The sent track's queued length is read once per window and
   kept in `_hold`. No release line.
19. R9, 3.8 (engineer decision, T3). Of the two named tests in `test_ui_app.py`, only the first was changed; the
   track-end one already passes under the new rule. No release line.
20. R8, 3.2 (engineer decision, T4). `on_switched` sets `_player_track` with the track, else the old list's index
   would pull the shown track back at the next check. `_do_play` reads the player with `getattr`, so an adapter
   with no `.player` keeps the archive titles. No release line.
21. R12, 3.8 (orchestrator, spec correction). Three tests in `test/test_show_end.py` pin the mechanism R1 removes
   (the jack's own `jump_to` called, and its wait for sound): `test_a_minus_one_ignored_during_a_jump_to_the_last_
   track_ends_the_show_at_the_next_position`, `test_a_jump_and_a_seek_on_a_playing_jack_still_reach_it`,
   `test_a_jump_to_returns_when_the_sound_never_starts`. 3.8 did not name them. They change to R1's `playlist-pos`
   set with no wait; what else they assert stays. `test/` is already released. No release line.
22. R2, 3.8 (engineer decision, T5). The two tests 3.8 names for the hold (`test_ui_app.py` :622,
   `test_best_tape_app.py` :457) load no saved date and did not break. Two shared helpers in `test_ui_app.py` did:
   `load_with_state` now advances the fake clock by `DIAL_WAIT`, and the `r1` fixture seeds `_facts`. No release line.
23. R2, 3.2 (engineer decision, T5). `_enter` (any state but loading or collecting) and `_start_loading` drop the
   hold, so a notice, Wi-Fi setup or sleep that took the screen is not overwritten. No release line.
24. R5, 3.8 (orchestrator, spec correction). `test_tags__the_view_has_the_new_field_last_and_off`
   (`test/test_ui_screens.py`) pins `mtx` as the last `ShowView` field; 3.4 appends `bands` last. The test follows the
   spec and still checks `mtx`'s default and the older order. `test/` is already released. No release line.
25. R6, 3.8 (orchestrator, spec correction). `test_a_tape_of_another_band_picked_from_the_tape_list_tours_by_its_
   artist` (`test/test_this_day.py`) starts a show with one Select on a two-band date, which now opens S24. Its setup
   picks the band with a second Select; its assertions stay. `test/` is already released. No release line.
26. R6 (engineer decision, T7). Select on a two-band date that has not settled opens the list too, as Select never
   waited for the date to settle. A snapshot with no tape counts shows `1 TAPE` per band. No release line.
27. R10 (orchestrator decision, T8). Both Dial references use the combined footer: S04g on a one-band date, S04h on a
   two-band date. A two-band date always comes with more than one band loaded, so `2 BANDS` over a one-band footer is
   a screen the box cannot draw. No release line.
28. R2 (code review fix). `on_loaded` waits only in `loading` or `collecting`, as R2 says; in any other state the Dial
   opens at once as before. A load that ended under Wi-Fi "Joined" left the box on Loading for good. No release line.
29. R7, R10, section 2 (owner answer, 2026-12-19: "Yes"). The existing reference `S20b-ambient-title.png` is replaced:
   it was saved with three cut wallpaper dots, which R7 makes whole (24 pixels, nothing else differs). It is the one
   exception to "no existing PNG changes". `test/` is already released. No release line.
30. R9 (orchestrator decision, Phase 9 finding). The hold's own seek that names the track restarts the room's lag, so
   the old track can still be reported after the 4 s window; the step was then placed from the old track and could skip
   an extra track. For `SKIP_TRUST_SECONDS` after that seek, a room that still reports the same old slot is placed by
   the lagging rule. `_sent_at` and the window are unchanged. This narrows R9's "window closed: as today". No release
   line.
