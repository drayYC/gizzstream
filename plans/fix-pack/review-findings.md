# Review findings: fix-pack (Phase 3, round one)

Phase 3 round one review: fix-pack (main 0e3a2678, Standard, fix). I did static reads only. I did not trace R6 and R4 end to end, and I did not check SoCo semantics against the docs.

1. MAJOR, medium. R2 (spec, startup hold with `facts_known`; app.py:255-263). `App.lookup` returns ("","") without calling `_ask` when `snap.artists.get(iso)` is empty. In that case `iso in self._facts` never becomes true, so a saved date with no show would always wait the full `DIAL_WAIT` of 3.0 s. The same goes for a first run with no saved date. Fix: have the spec say that `facts_known` is true when the date has no show (`iso not in model.snap.artists`) or when no date is saved. Add a test for each case. [fixed: the Dial opens at once with no saved date or a date with no show (`not model.tape_available()`); a test for each]

2. MAJOR, medium. R6/delta 3.2 (`bandpick`, states.py:437-448). The spec adds `bandpick` to `TOUR_QUIET` but does not update `Controller._dial_home`. That function handles sleep, notice, tapes and menu levels but not a new state. A quiet tour load finishing while S24 is open would call `model.set_date` and move the Dial the owner left. That breaks "BACK returns to the Dial unchanged". Fix: map `bandpick` to the Dial in `_dial_home`, the same way as `tapes`. List that edit in the delta and add a test. [fixed: `_dial_home` maps `bandpick` to "dial"; test that a quiet tour load during S24 leaves date and shownum]

3. MAJOR, medium. R9 (Sonos `_fseek`, sonos.py:1094-1122, window-open lagging-room branch). In this branch the only position and duration read is for the old track. The spec's rule "target past the track's length, seek the next track" has no valid length for `_sent_slot`. The spec also does not say whether repeated lagged steps re-issue `seek(position, track=_sent_slot)`, which may restart the sent track audibly. Fix: say the track-end check is skipped, or uses the queue's known length, when only the stale read exists. Name the INFO outcome for that case. Say whether the seek is issued once per window or per step. Also confirm the SoCo `seek(position, track)` semantics in the docs (zero-based track number, two Seek actions). I took these from memory and have not checked them. [fixed: track-end check uses the queued length for `_sent_slot` (`_lengths_of`), skipped when unknown; `seek(position, track=_sent_slot)` once per window keyed on `_sent_at`, then position only; semantics checked in installed SoCo 0.33.0 core.py:955-1003]

4. MINOR, medium. R7 (`test_r1` shim, scenes.py:1298-1362; design gizz_viz2.py:1275-1337). The design draws its dot inside `_Wallpaper.setup`, with no separate dot helper. "Monkeypatch the design dot drawing" therefore means replacing the whole design `setup`, which is a copy of the setup. The `ref` fixture in test_viz_scenes.py is module-scoped. Fix: say the shim replaces `setup` and is function-scoped. It must restore the original, so the r2 strip test, which renders design classes, still sees the unpatched design. [fixed: function-scoped monkeypatch of `ref.v2._Wallpaper.setup`, roses/flash only; restore is tested]

5. MINOR, medium. R8 (`Controller.on_switched`, states.py:1648). It returns early when `state != "switching"` or `_switch is None`, before the new `titles` and `track` are applied. In that case the titles stay stale. Fix: apply the titles before the early return, or state in the spec that this path cannot occur. [fixed: titles and track applied before the early return when ok and titles non-empty; test added]

6. MINOR, medium. R6 (`on_snapshot` while in `bandpick`). The `BandPick` data is left stale. Fix: rebuild it from `Snapshot.band_tapes`, or leave it and note that in the spec. [fixed: rebuilt and redrawn; returns to the Dial if the date drops to one band]

7. MINOR, medium. docs/CODEMAP.md:138 says `reference/ui/` (71) and `screens/` (65 screens). R11 and the docs task should list that line for the move to 74 files and 68 screens. Also check the 65-to-68 counts in docs/UI.md and the `test_references_complete__*` tests at test_ui_screens.py:504-600. [fixed: CODEMAP, docs/UI.md:1234 and the count lines in test_ui_screens.py added to T8]

Checked and clean:
- Spec: it has `release:` lines, `test-file:`, `size-ok` and `build-type`.
- Rulings: rulings 1-8 and the brief's validation section each trace to R1-R10.
- Brief limits: nothing the spec requires is forbidden by the brief. Classic UI, GD.py and existing references are untouched.
- Plan and routes: the T1-T10 plus Close order is serial and consistent, and the D-635..D-637 defaults are sensible.
- R1: it matches `seek_to` same-track behaviour (seek 0).
- R9: the 4 s window for `_step` and `_jump` is untouched.
- V1 check and its pinned files (plan.json, v1 script, no_network.py, count_collected.py):
  - There are no secret-store calls and no network. `no_network.py` is an audit hook allowing only local hosts.
  - It reads nothing outside the repo except the interpreter path `~/.venvs/gizzstream/bin/python`, which is only executed. That is the repo's documented convention (DEVELOP.md and others). It does not copy or print session state.
  - `target_free` is fine because the check is a local pytest run. All files are .py or .xml.
  - Timing is `timeout_s` 1260 and `PYTEST_LIMIT_S` 1200, against base runs of 308 s and 286 s, which is at least 3x the slower. Reporter files sit under the run-id folder.
  - The planted pass is built from base output (4926 tests) with the expected R1-R10 and reference names. The check requires the R1-R10 names, the 3 new reference ids, `test_tool_renders` and the 8 roses/flash parity cases. It asserts nothing beyond the spec and passes only with the behaviour.
  - It uses no git-state fixture. `MASON_RELEASES` is not read, and the check does not need it.

Verdict: PASS (0 blockers, 3 major, 4 minor)

## Re-review

Round one fix diff, spec.md. I read the fix diff against the code it cites: `states.py` `_dial_home`, `on_switched`, `on_snapshot`, `on_loaded`; `sonos.py` `_fseek`, `_lengths_of`, `_open_window`, `_length_text`, `_seconds`, `_time_text`; SoCo 0.33.0 `core.py:955-1003`. Static read only; nothing run.

All 7 round-one findings are resolved against the code (1: hold skipped with no saved date or no show, matches `App.lookup` app.py:257-259; 2: `bandpick` -> "dial" in `_dial_home`; 3: queued length via `_lengths_of` as `_send_load` does at sonos.py:774-783, one `track=` seek per window matches SoCo (zero-based, `Seek(TRACK_NR, track+1)` then `Seek(REL_TIME)`), `_hold` keyed on `_sent_at`, `_open_window` unchanged; 4: function-scoped shim with restore assertion; 5: titles/track applied before the guard, `_end_told` reset first; 6: rebuild from `snap.artists`/`snap.band_tapes` or back to the Dial; 7: cited count lines are right). The diff stays within ruling 7; `_step`, `_jump` and the 4 s `SKIP_TRUST_SECONDS` are untouched.

1. MINOR, medium. spec.md R9, lagging-window rule, "estimate = whole seconds the show has played since `_sent_at` (0 while paused)", and 3.7. `SonosPlayer` keeps no pause state (no `_paused`, no pause/resume timestamps; `_pause` at sonos.py:1014 only calls `found[1].pause()`). The spec does not say where "0 while paused" comes from. Recommendation: say how the player learns of a pause (e.g. `pause`, `resume`, `play` record a time in the same `_hold` state), or drop the paused clause and state the over-count as an accepted limit. Add a test for a hold while paused.
2. INFO, medium. spec.md R9, lagging bullet. Inside the window `_judge` can return `(False, None)` (empty uri, unknown slot); `slot != _sent_slot` holds yet the room is not shown to be behind. Recommendation: say an unknown slot inside the window logs INFO `skipped, position unknown`, or is treated as lagging; today it returns silently, which ruling 7 forbids.
3. INFO, low. spec.md R9, track-end check. `_lengths_of(show)` re-reads the saved file list (a JSON load) on every lagging step. Cheap at hold cadence; optionally compute once per window and keep it in `_hold`.

Verdict: PASS. 0 blockers, 0 major, 1 minor, 2 info.
