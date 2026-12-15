# Amendments: ui-polish

Memo: none (no behaviour-level choice left open by the brief). Rulings 1-5 settled. Decisions continue from `plans/ui-menus/AMENDMENTS.md` (last D-243).

## Decisions made (Phase 2, architect)
- D-244. Restart: `_confirm_choose` no longer emits `power reboot`; it posts the Restart `Boot` with `knob=True`, keeps the request, and sets `_power_at = now + RESTART_SECONDS` (1.0 s) with kind `reboot`. The tick emits `power reboot` once when the timer passed and `Controller.on_shown` reported that request, or at confirm + `RESTART_LATEST` (5 s) with a WARNING (spec B1). Reason: ruling 1 reuses Shut down's timer; the controller is pure and learns "pushed" only through a message.
- D-245. `Renderer(..., on_shown=None)`: called on the renderer thread with the request, once per begun request, after the first successful push of its own frame (not a crossfade frame, not asleep). Reason: the only place that knows a frame reached the panel; same pattern as `on_slow_scene`.
- D-246. `App.on_shown` queues `("shown", request)` only for an `anim.Boot`. Reason: a Dial turn posts many requests a second; only the Restart screen is waited on.
- D-247. MIME from the queued url's file name (`.flac` audio/flac, `.mp3` audio/mpeg, `.ogg` audio/ogg); any other extension keeps today's `add_uri_to_queue` call. Reason: keeps `show_urls`' return shape and its callers and tests; the chosen formats only produce those three extensions.
- D-248. Item built with `DidlMusicTrack` + `DidlResource` (SoCo's own `_create_uri_didl_item` shape) and sent with `add_to_queue`; `creator` and `artist` = `tape.artist`, `album` = `"<date> <venue>"` (`tape.date[:10]`, `tape.venue()`), date alone when the venue is empty, equals the identifier or raises; computed once per show. Reason: SoCo validates these keys against `_translation`, no hand-written XML; Sonos shows `dc:creator`.
- D-249. Demo: "Opening" moves from the beat that posts it to the melt beat's names `("Opening", "Ambient")`, read ≥ 6.4 s after the post (worst run 5.9 s at 10 fps). No align-wait print. Reason: true numbers with no change to beats, seconds or `TOUR_CALLS`.
- D-250. `test/test_sonos.py` fake speaker gains `add_to_queue`; its `add_uri_to_queue` request names (failure injection, coordinator-only set, counts: lines 955, 1230-1231, 1331, 1350-1353, 1841, 1905-1908, 2055) become `add_to_queue`. Reason: the queue call changed; same assertions.
- D-251. V1's planted pass is the base JUnit XML (63df2f0, 2636 passed) with only the 12 `test_ui_polish` cases added, hostname scrubbed (`from: base-output`). Timed 189 s and 190 s at the base; `PYTEST_LIMIT_S` 330, `timeout_s` 360. Reason: agent rules prefer base output; the same shape as ui-menus' V1.

## Amendment 1 (owner, after H3 failed on unit 1, 2026-12-15)
release: timemachine/Archivary.py

- D-252. H3 failed: titles show, but the progress bar is gone on the box and in the Sonos app. Cause (owner): the `DidlResource` has no duration, so Sonos reports 0:00:00 and `SonosPlayer.progress()` has no length. Fix:
  - `timemachine/Archivary.py` `GDTrack.add_file` (:2209) also keeps archive.org's `length` in the file dict when present. This is the only change to that file; the other `add_file` variants are untouched.
  - `timemachine/sonos.py` `_send_load`: for each queued track, take the `length` of the file whose `url` is the one being queued. When it parses, set `DidlResource(..., duration="H:MM:SS")`. Seconds as a number or numeric string, `M:SS`, `MM:SS` and `H:MM:SS` parse; fractions are dropped. When it is missing or does not parse, leave `duration` out and queue the track exactly as today.
  - Tests, under the `sonos` key in `test/test_ui_polish.py`:
    - a known length reaches the DIDL item as `duration="H:MM:SS"` (asserted on `to_didl_string`);
    - a track with no length still queues, with no `duration` attribute;
    - `GDTrack.add_file` keeps `length`.
  - Reason: Sonos reads the track length from the resource's duration. Without it, both the box's bar and the app's bar have nothing to show.
  - Unchanged: V1, H1-H3 text and the pin. H3 is re-done by the owner after the fix.

## Route-backs (spec "Decisions beyond the brief")
- B1 reboot fallback at 5 s when the panel never reports the screen (default: yes).
- B2 `docs/ARCHITECTURE.md:185` ("Restart runs ... at once") is outside the release list (default: corrected at Close).

## Denials (ruling 5)
- None so far.
