# REPORT: ui-polish (Small, fix)

## Built
- Restart: the "BE RIGHT BACK" screen is posted with no crossfade (`knob=True`). `sudo -n reboot` runs once, only after the renderer reports that screen pushed (new `Renderer(on_shown=)` → `App.on_shown` → `Controller.on_shown`) and at least 1 s after confirm. If the panel never reports it, the box reboots 5 s after confirm and logs a WARNING (B1). Shut down, `on_power` and the refusal notice are unchanged.
- Opening: `tools/ui_demo.py` now reads the Opening numbers in the melt beat, 6.4 s after the post, past the slowest run. The renderer and app are unchanged.
- Sonos: each track is queued with `add_to_queue(DidlMusicTrack(...))`, carrying its real MIME type, title, band and album. Any other file extension keeps `add_uri_to_queue`.
- Docs: `docs/UI.md` covers the Renderer `on_shown` row and callbacks, the demo's Opening read, and the Restart/Shut down bullet.
- Tests: new `test/test_ui_polish.py` with 30 tests (restart 12, refusal 1, opening 3, sonos 14). The fake speaker in `test/test_sonos.py` gains `add_to_queue`, which rejects any argument but `timeout`. Four power tests in `test/test_ui_menus.py` pinned the old immediate reboot and now step through `on_shown` + 1 s: `an_accepted_command_changes_nothing_on_screen`, `restart_runs_the_exact_argv_after_the_save_and_the_stop`, `a_stop_that_raises_is_logged_and_the_argv_still_runs`, `a_refusal_from_sudo_or_a_missing_sudo_reaches_the_screen_as_a_notice`.
- Local run: `~/.venvs/gizzstream/bin/python -m pytest test/ -q` gave 2666 passed, 0 failed, 0 skipped (192.6 s).

## Decisions made
- D-244..D-251 as in AMENDMENTS.md (architect).
- Engineer:
  - The Restart state is held in `_restart`/`_restart_shown` and reuses `_power_at`. `_restart` is cleared in the Shut down branch, so a refused Restart can't make a later Shut down reboot (tested).
  - `on_shown` matches the request by identity (`is`), not equality.
  - `sonos.py` gets `MIME_TYPES`, `_mime_type` and `_album_of`, and imports `soco.data_structures` inside `_send_load`.
  - Opening test: 18 of the 22 demo-flow frames have pre-built bytes, and those are compared with `pack_panel(live)`. The 4 live-drawn frames are compared byte for byte with a run that has no pre-built data. All 22 are counted in both flows.
- The `docs/UI.md` Restart/Shut down bullet (~787) was also rewritten, because its old text ("then runs `sudo -n reboot`") would have been false.

## Open findings
- None. Review: PASS, 0 major. All 6 minor/nit findings were fixed (REVIEW.md); item 5 is answered by the test list above.
- B2 is still owed: `docs/ARCHITECTURE.md:185` still says Restart reboots "at once". It is outside this build's releases, so it is to be corrected at Close or in a follow-up.
- Process: the engineer made some edits with python heredocs rather than the Edit tool. All were within the released paths, and none was denied.
- H1 and H2 passed (owner, unit 1). H3 is waived by the owner (OP-1): Sonos titles work, but the progress bar is lost because the DIDL resource has no duration. The fix goes in a follow-up build, sonos-length, before stable.
- Amendment 1 (D-252: `length` kept in `GDTrack.add_file`, DIDL `duration` in `_send_load`) was approved but not built here. The approval was for a closed activation from the earlier session, so this session couldn't write under it. Carry D-252 into sonos-length as its starting point.

## Brief's list
1. Restart: no crossfade, then reboot once the screen is shown and ≥ 1.0 s has passed (`RESTART_SECONDS`), with a 5.0 s fallback (`RESTART_LATEST`) and a WARNING.
2. Opening: the renderer and app already push all 22 frames, so the app was not affected (DIAGNOSIS.md). The demo read its stats 1.2 s after the post while the align wait (up to 36 frames) held the run back. The demo now reads the Opening 6.4 s after the post (slowest run 5.9 s at 10 fps).
3. Sonos, per track, an `object.item.audioItem.musicTrack` with:
   - a resource of `http-get:*:audio/flac:*`, `audio/mpeg` or `audio/ogg`
   - `dc:title`
   - `dc:creator` and `upnp:artist` set to the band
   - `upnp:album` set to "<date> <venue>", or the date alone when there is no usable venue

   The fake tests assert this DIDL, so the item no longer arrives bare. Whether the Sonos app stops showing "No content" can only be seen on the real room: that is H3.
4. Deploy on the Pi: `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/ui-polish`, set `UPDATE_BRANCH` to `build/ui-polish` in `~/.timemachine_options.txt` (exact one-liner in validation/plan.json H1), then `sync && sudo systemctl restart timemachine`. Return: set `UPDATE_BRANCH` back to `stable` (H3 one-liner), then `git fetch origin && git checkout --detach origin/stable && sync && sudo systemctl restart timemachine`.
