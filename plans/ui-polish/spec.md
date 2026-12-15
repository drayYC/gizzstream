---
brief: plans/ui-polish/BRIEF.md
briefSha256: 1dca7d6a48c137276efbdbc17d76c9a3870e3a508ffbb451cd9fbd30c5f8c5ac
validationSha256: 00120be058e1d09b982548a8f1ae8decb8af531a2fe507cb663509bfcd9b0f4b
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: ui-polish (fix)

size: small
build-type: fix
release: timemachine/ui/
release: timemachine/sonos.py
release: tools/ui_demo.py
release: docs/UI.md
release: test/
Ungated: none
test-file: test/test_ui_polish.py

Rulings 1-5 of the brief are settled; no memo (no open behaviour choice). Cause of the Opening: `DIAGNOSIS.md` (renderer and app push all 22; the demo reads its numbers 1.2 s after the post while the align wait holds the run back). Decisions D-244 onward: `AMENDMENTS.md`. Nothing else changes (ruling 4).

## Delta
**Added**
- `timemachine/ui/render.py`: `Renderer(..., on_shown=None)`; calls `on_shown(request)` on the renderer thread once per begun request, after the first successful push of that request's own frame (not a crossfade frame, not while asleep) (D-245).
- `timemachine/ui/app.py`: `App.on_shown(request)` queues `("shown", request)` only for an `anim.Boot` (D-246); `_receive` passes it to `Controller.on_shown`; `main` wires it.
- `timemachine/ui/states.py`: `RESTART_SECONDS = 1.0`, `RESTART_LATEST = 5.0`; `Controller.on_shown(request)` marks the Restart screen shown when `request is` the one posted at confirm.
- `test/test_ui_polish.py`: the keys of R5.
**Modified**
- `timemachine/ui/states.py` `_confirm_choose` (restart): no `power reboot` emit; posts the Restart `Boot` with `knob=True`, keeps it, sets `_power_at = now + RESTART_SECONDS` and the kind `reboot`. `_step_screens` power branch: `poweroff` as today; `reboot` emitted once when `now >= _power_at` and the screen was shown, or at confirm + `RESTART_LATEST` with a WARNING (route-back B1) (D-244). Save, halt, `on_power` and Shut down unchanged.
- `timemachine/sonos.py` `_send_load`: each track goes as `coordinator.add_to_queue(item, timeout=ADD_TIMEOUT)` with `item = DidlMusicTrack(title=track.title, parent_id="0", item_id="1", resources=[DidlResource(uri=url, protocol_info=f"http-get:*:{mime}:*")], creator=band, artist=band, album=album)` (SoCo's own `_create_uri_didl_item` shape plus three fields; `soco.data_structures` imported inside the helper). `mime` from the url's file name: `.flac` audio/flac, `.mp3` audio/mpeg, `.ogg` audio/ogg; any other extension keeps today's `add_uri_to_queue(url, title=..., timeout=...)` (D-247). `band = tape.artist`; `album = "<date> <venue>"` from `tape.date[:10]` and `tape.venue()`, date alone when the venue is empty, equals the identifier, or raises; a field with no value is left out (D-248). Computed once per show. URLs, order, FLAC/MP3 choice, `_judge` and skips unchanged.
- `tools/ui_demo.py`: the beat "opening into the ambient scene" names nothing; "the scene melts into the next..." names `("Opening", "Ambient")`, so the Opening is read ≥ 6.4 s after its post, past its longest run (37 + 22 frames at the 10 fps tier, 5.9 s). Beats, calls and seconds otherwise unchanged (D-249).
- `docs/UI.md`: `on_shown` in the `Renderer` row (:373) and the callbacks paragraph (:386); the demo section says the Opening line is read after the run.
- `test/test_sonos.py`: the fake speaker gains `add_to_queue` (records the item); `add_uri_to_queue` names in failure injection and counts become `add_to_queue` (D-250). Other tests only where they pin the old Restart emit (listed in AMENDMENTS).
**Removed**: none.

## Requirements (all in `test/test_ui_polish.py`, plus `test/test_sonos.py` kept green)
- R1 Restart: the post has `knob=True` and the renderer draws no crossfade; `power reboot` (argv `sudo -n reboot`) is emitted exactly once, never before 1 s after confirm and never before `on_shown` for that request (fallback B1). A refusal (`on_power(False, "reboot")`) shows the RESTART notice as today. Keys `restart` (5), `refusal` (1).
- R2 Opening: with a fake clock, the pre-built Opening started the demo's way (Spin, 0.5 s, `Opening(view, holder, 0)`) and the app's way (`_Poster` + `_open_ambient`) pushes all 22 frames given time, each equal to the live frame; the demo tour's Opening read comes after its longest run and reports 22 frames. Key `opening` (3).
- R3 Sonos: a FLAC show queues `object.item.audioItem.musicTrack` items with `http-get:*:audio/flac:*` and each title; an MP3 show `audio/mpeg`; `dc:creator`/`upnp:artist` band and `upnp:album` as in D-248 (asserted on `soco.data_structures.to_didl_string(item)`). Key `sonos` (3).
- R4 Docs: `docs/UI.md` as in the delta. Reviewed, not tested.
- R5 V1 passes: pytest over `test/` offline, nothing fails or skips, each key at its least count (`validation/v1-ui-polish-tests-pass.py`, naming rule in its docstring).

## Out of scope (each absent from the diff)
Shut down timing and `SHUTDOWN_SECONDS`; `on_power`; `render._align_wait`/`_hand_over` and the align delay (by design, DIAGNOSIS 2); `prebuild.py`, `anim.py`; `show_urls` return shape, `insert_tape`, URLs, skip/poll/takeover; `livemusic.py` (classic Restart); `docs/ARCHITECTURE.md` (see B2).

## Decisions beyond the brief (route-backs; the default applies if the owner says nothing)
- B1 Panel never reports the Restart screen (push fails): reboot anyway 5 s after confirm, with a WARNING. Recommended and default; else the box would sit on the menu until unplugged. Goes beyond ruling 1's "only after that screen is on the panel" in that one case.
- B2 `docs/ARCHITECTURE.md:185` says Restart runs reboot "at once"; it is outside the release list. Default: unchanged here, corrected at Close. Option: add `release: docs/ARCHITECTURE.md`.

## Validation
V1 (agent-run, `target_free`) and H1-H3 (owner, the brief's text) in `validation/plan.json`. V1's planted pass is the base JUnit XML (63df2f0) with only the 12 `test_ui_polish` cases added (`from: base-output`; hostname scrubbed). At the base V1 fails with its signature (2636 passed, none failed); the planted pass passes. Timed twice at the base: 189 s, 190 s; `timeout_s` 360. Files: `validation/` (listing `validation.listing`).
Close limit: expected to exceed; Close cites the validator's run (R5).

</CRITICAL>
