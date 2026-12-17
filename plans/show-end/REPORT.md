# REPORT: show-end

## Built
- The end of a show is now seen on the headphone jack: the record stops and the screen shows Ended, or the box travels to the next show with TOUR MODE on.
- Play after the end starts the show again at track 1. Each wait on the player is cut at 10 s, so a stuck player no longer holds up later loads, switches and saves.
- A load that is slow to start keeps Travel up until sound starts. "Couldn't play" still comes at 20 s.
- THIS DAY rows show the band alone on the big line, and the year and venue under it.
- Code: `timemachine/ui/` (`states.py`, `app.py`, `adapters.py`, `menus.py`). Tests: new `test/test_show_end.py` (93); fake players and row text updated in five other files in `test/`. References: only S22a and S22b changed. Docs: ARCHITECTURE.md, UI.md (GZ-D-029), agents/IMPLEMENTATION.md. `GD.py`, Sonos and the classic screen are unchanged.
- Verdicts: the jack end test failed on the old code first, as required. Code and test review PASS (4 minor, all closed). Validation run 20261217T155020Z-run-2241ed on the final code: V1 PASS, 3662 tests, none failed or skipped. H1, H1b, H2 and H3 (owner, unit 1) are recorded on the pull request.
- No test runs the real mpv. H1, H1b and H2 are its only proof.

## Decisions made
- D-517..D-529 (spec, before approval) are in AMENDMENTS.md with their reasons.
- D-530: a speaker switch always clears the "end told" mark, because the player restarts whatever the screen shows.
- D-531: a position with a negative track keeps the position and drops the track, because only the track is meaningless then.
- D-532: only a whole number below 0 counts as the end, because an unreadable position is not an end.
- D-533: a newer Play closes a slow load without showing it as Playing, because the old tape would flash up.
- D-534: a slow load whose player was swapped for a Sonos room is closed the same way, because nothing is left to wait for.
- D-535: the wait limit is added once per player, so that two adapters do not stack it.
- D-536: a failed start logs two warnings, because the wait inside `GD.py` needs its own line.
- D-537: a resume with no sound after 10 s still shows Playing, because the spec holds back Playing for loads only and this is today's screen.
- D-538: the middle dot is written as an escape in the source, to keep it ASCII.
- D-539: the red tests and the end rule went to one engineer and the docs ran beside them, because they share no files.
- D-540, D-543: the case of a late -1 in a one-track show is left as it is, because the review found it cannot be reached.
- D-541: two deliberate code breaks that no test catches are left, because they change nothing in production.
- D-542: the 10 s limit was checked against the source of python-mpv 1.0.0, 1.0.1 and 1.0.8, because mpv cannot run in the Mac tests.
- D-544: the limit also works when a caller passes its own by position, because python-mpv's versions differ after that argument.
- Process: the fix round for the minor findings was not reviewed again (the flow asks for that only after a major finding); the orchestrator read its diff. No tool call was denied during the build; two denials from planning are in coding-flow-state.md.

## Open findings
- None from the review.
- Accepted residuals: if the network drops, mpv can run through the remaining tracks and the show reads as ended. If the last track fails before mpv reports it, the end is missed; Play and Select still work. mpv's own calls and the pulseaudio restart have no limit, so a play after sleep can take about 20 s, or about 90 s if no audio output opens.
- With TOUR MODE off, a show that ends while the Dial is up is not marked Ended, so Play must be pressed twice there (RB3, as before). A long venue is cut with an ellipsis.

## Brief's list
1. The exact rule that turns a jack `-1` into the end, and where it lives. `Controller.on_player_idle()` in `ui/states.py`, called from `App._receive` for a track below 0 and from `on_position`. It is the end only when a show is loaded; it is playing or paused; nothing is loading; no play, jump, switch or stop is pending; no skip burst is open; the box is not switching or stopping; and the last track the player reported is the show's last. It then calls `on_ended()` once. A pending seek does not block it, because a held FFwd is still in flight at the end.
1b. How Play after the end restarts the show, and the 10 s limit on waiting for playback. `PlayerAdapter.play()` sees the jack at a position below 0, sets `playlist-pos` to 0, calls `play(wait=False)`, then waits for `core-idle` to be False for at most `PLAY_WAIT` (10 s), else logs a WARNING and returns False. The waits inside `GD.py` get the same limit through a bounded `wait_for_property` on the player instance.
2. Every `-1` case the tests prove is ignored. During a show's load (also between its report and its count); during a speaker switch; after Stop and with a stop in flight; while powering off or in Wi-Fi setup; with a jump pending; with a skip burst open; on track 4 of 10; with no show loaded; after a band switch; around a tour's new show; during a slow load; a repeat after the end was told; and a stale position after a Play press.
3. What `TRACK_NUM` is saved as after the end, on the jack and on Sonos. `null` on both. Sonos already wrote `null`, so the jack now matches it.
4. The S22 row text before and after (reference PNG names). Before: `1977 Grateful Dead` over `Winterland Arena...`. After: `Grateful Dead` over `1977 · Winterland Arena...`, and `1985 · ...` until the venue is known. `S22a-this-day.png` and `S22b-this-day-scrolled.png`.
