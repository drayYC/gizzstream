# Amendments: show-end

Memo: none (the brief's Rulings 1-5 and "No other behaviour changes" settle every behaviour-level choice; the rest are spec route-backs RB1-RB3). Decisions continue the global series (last D-516, this-day). Next durable UI decision: GZ-D-029.

## Owner rulings

## Decisions made (Phase 2, architect)
- D-517. The end rule is a new `Controller.on_player_idle()`; `on_ended()` and the Sonos `None` path are not edited. Reason: the two signals differ: `None` is sent only at a real end, -1 is sent at every idle.
- D-518. A pending `seek`, `pause` or `resume` does not block the end. Reason: holding FFwd past the end is the owner's own H1 step, and the seek is still in flight when mpv goes idle. Ruling 1 names load, jump and switch only.
- D-519. A position report with a negative track also runs the rule. Reason: the -1 event comes once; if it lands while a jump is in flight it would be lost and the show would never end.
- D-520. The latch `_end_told` is cleared by a track of 0 or more from `on_track`, by `on_playing`, by `on_switched` and by `_reset_play`, never by a position. Reason: a position read before a Play press can arrive after it and would end the show again.
- D-521. `on_playing` sets `_player_track`. Reason: a one-track show has no track change to report, and the old show's last index must not count for the new one.
- D-522. At the end Play sets `playlist-pos` to 0 and unpauses, in the adapter, for the jack only. Reason: mpv ignores an unpause while idle; Sonos already restarts by itself.
- D-523. The limit on waits inside `GD.py` is an instance-level replacement of `wait_for_property`. Reason: Ruling 2 leaves `GD.py` unchanged, and `seek_to` and `reset_audio_device` call it inside `GD.py`. Rejected: a watchdog thread (cannot stop a blocked call) and copying `seek_to` into the adapter (two copies of the same logic).
- D-524. The limit is 10 s per wait, not per call. Reason: `reset_audio_device` and `play` each wait, so one play from the `null` device can take about 20 s; a limit over the whole call would need `GD.py`.
- D-525. A slow load withholds `playing` and `done play` until sound starts (`_late`, `_settle`). Reason: today Travel waits for the sound and gives up at 20 s; returning after 10 s as if it played would show Playing with no sound.
- D-526. Only `False` from `adapter.play()` means "not started". Reason: adapter fakes in the old tests return `None`.
- D-527. After the jack's end the save holds `null`. Reason: it is what Sonos writes; no code in `timemachine/ui/` reads `TRACK_NUM` back, so a box saved with -1 before this build is safe too.
- D-528. The S22 separator is a middle dot (U+00B7). Reason: it is the brief's own text.
- D-529. V1 was not timed on this base. `timeout_s` 830 and pytest limit 800 come from the runner's records of the same suite for this-day (264 s the slowest of four). The planted pass is real output of 9 tests from `test/test_this_day.py` at 0ded49c, with two `test_show_end` cases added, the count corrected and the host name replaced by `localhost`; it is not the full suite. Reason: the dispatch says not to run the full suite for this spec.

## Route-backs (spec "Decisions beyond the brief")
- RB1 `TRACK_NUM` is `null` after the end. RB2 Rewind and FFwd do nothing on an Ended jack. RB3 an end under the Dial, Tapes, a notice or sleep with tour off is not marked. Defaults stand unless the owner changes them.

## Corrections to the brief
- The adapter class is `PlayerAdapter`, not `AppAdapter`.
- Ruling 3 "saves the last track": Sonos saves `null` after its end (RB1).
- The repo's line numbers moved by 1 to 3 lines in `app.py`; the spec has the current ones.

## Corrections to the decisions above (orchestrator, before approval)
- D-527's reason is worded too widely: `adapters.load_saved_state` does read `TRACK_NUM` into `SavedState.track_num`, but nothing uses that field. `null` and an already saved `-1` are both harmless, so the decision stands.
- D-524's "about 20 s" is the usual case. `GDPlayer.play` retries `reset_audio_device` up to 7 times while no audio output opens, so a broken audio device can hold one play longer (about 90 s at worst). It still ends.

## Accepted residuals
- If the network drops, mpv can skip through the remaining tracks and report the last one; that reads as the end.
- If the last track fails before mpv reports it, the end is missed; Play and Select still work.
- After an end, a speaker switch restores near the last track's end, as today.
- A band name that is not in `theme.BANDS` can still be cut on the big line, and a long venue is cut with an ellipsis. All names in `theme.BANDS` were measured at base: none is cut.

## Denials
- Phase 2, architect: one Bash call blocked by the `dangerous-actions` hook (`rm-rf-recursive`), for a recursive delete of a `__pycache__` folder under `plans/show-end/validation/` after an optional compile check. Nothing in that call ran. The compile and the delete were dropped; the pin was run in a call of its own.

## Decisions made (Phase 5, engineers and orchestrator)
- D-530. `on_switched` clears `_end_told` before its state guard. Reason: the restore restarts the player even when the screen has moved on.
- D-531. A position with a negative track still stores the position, but never the track. Reason: only the track is meaningless while mpv is idle.
- D-532. `at_end()` and `_do_save` act only on an int below 0. Reason: an unreadable position is not an end.
- D-533. A newer `play` settles a late load without `playing` (`_settle(show=False)`); other counted commands settle it as the spec says. Reason: the replaced tape would flash as Playing when the same date is tried again.
- D-534. A late load whose player was swapped for a Sonos room is settled without `playing`. Reason: a room has no load left to wait for.
- D-535. `bounded` looks up the class's `wait_for_property` when called, and an instance that already holds one is not wrapped again. Reason: the second adapter on one jack must not stack limits.
- D-536. A start that fails logs two WARNINGs, one for the wait and one for the play. Reason: the wait inside `GD.py` needs its own line.
- D-537. A resume that gets no sound in 10 s still shows Playing. Reason: R4 covers loads only, and this is today's screen; the queue is free after 10 s.
- D-538. The middle dot is written as an escape in Python source. Reason: ASCII source, and the character is plain to a reader.
- D-539. The red tests and the end rule went to one engineer, and the docs ran beside them with no test run. Reason: one red-to-green step, and no shared files.

## Decisions made (Phase 9, engineer and orchestrator)
- D-540. The one-track stale -1 case is not pinned by a test and not changed; the Phase 6 reviewer judges whether it can be reached. Reason: D-521 settles that `on_playing` sets `_player_track`.
- D-541. Two mutation survivors are equivalent and get no test (the empty-titles check, and `started is False` against `not started`). Reason: no input tells them apart in production.

## Decisions made (Phase 6, orchestrator)
- D-542. Review finding 4 is closed by reading python-mpv 1.0.0, 1.0.1 and 1.0.8 (`setup.py` asks for 1.0 or later): `wait_for_property` takes `timeout` and waits with `Future.result(timeout)`, so it raises the error `bounded` catches. The real player is still proved only by H1, H1b and H2. Reason: a test against mpv cannot run on the Mac.
- D-543. The one-track case of D-540 stays as it is. Reason: the review found it cannot be reached.
- D-544. `bounded` replaces the timeout by position when four or more positional arguments are given, else by name. Reason: python-mpv 1.0.0 and 1.0.8 differ after that argument, so nothing else may be added.
