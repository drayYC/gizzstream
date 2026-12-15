# Diagnosis: ui-polish, pre-built Opening "4 of 22 frames" (ruling 2)

Method: code reading only. I could not run anything. Confidence is high that this is the demo's accounting and not a renderer fault. It is not proven by a run. The 4 and 5 figures follow from arithmetic and from the tour's timing, and an executor run should confirm them (section 3).

## 1. Cause

The renderer does not cut the Opening. `tools/ui_demo.py` reads the Opening's stats before the Opening has finished. The Opening is held back by the `align` wait, and the beat that posts it is only 1.2 s long.

Path through the code:

- **How the demo posts it.**
  - `tools/ui_demo.py:184-185` is the beat "opening into the ambient scene": `r.post(a.Opening(show, opening, 0 ...))`, with `names=("Opening",)` and `seconds=1.2`.
  - `opening` is the holder built with `align=0` (`ui_demo.py:170`). Only the pre-built modes pass `align=0`. With `--live` the holder is None and the call passes `None`.
  - It is posted over a playing Spin (beat "back to the music", `ui_demo.py:183`) that started only 0.5 s earlier.
- **How the renderer meets it.**
  - `Renderer._post` calls `_defer` (`render.py:408`, `:417-443`).
  - `Opening` has no `waits_for`, so `_align_wait` runs (`render.py:439`, `:445-459`).
  - Because `align=0` and the record is not at 0, `_align_wait` returns `here + (align - index) % 36 + 1` frames. The request goes into `self._pending` and nothing is drawn until then.
  - The wait is 1 to 36 frames at 20 fps, so 0.05 to 1.8 s. It is deterministic in the demo, because the angle is fixed by the tour's earlier beats.
  - At the planned frame `_advance` hands over (`render.py:582-587`: `_hand_over`, then `_begin(request, t0 + frame/rate)`). The Opening's own 22 frames (1.1 s) start only then.
- **How the demo counts.**
  - `play()` (`ui_demo.py:253-269`) sleeps `beat.seconds`, then takes `renderer.stats()["animations"]["Opening"]` once for that beat and never again.
  - `_measure`/`_publish` (`render.py:725-756`) update the stats after every drawn frame, so the number is cumulative up to the read.
  - So the number is the frames drawn inside `[post, post + 1.2 s]`, which is `24 - wait_frames` (a wait of about 19 to 20 frames gives 4 to 5).
  - The next beat, "ambient scene" (`ui_demo.py:186`), has no names, so the rest of the Opening is never reported.
  - Wait plus run is at most 36 + 22 frames, which is 2.9 s. That is under the 3.2 s that pass before the `Ambient` post (`ui_demo.py:187-189`), so the whole Opening is shown.
- **"built" is one less than "frames".**
  - The first frame of any run is pushed as rows from the picture (`render.py:673` passes `first=self._last < 0`, and `_push` at `:779` picks `ROWS`), not from the bytes. That is why 4 frames show "3 built".
  - Landing and Closing do not go through `_align_wait` and run alone for their beats, so they show full counts.
- **Why `--live` shows 17.** With no holder, `align` is None and there is no wait, so the run starts at once. Draw time cuts it to 17 of 24 slots (tier skipping), and frames may be skipped for time. The 17 is therefore not a like-for-like comparison.

Frames supplied by `prebuild.Builder`: not the cause.
- `Prebuilt.frame()` (`prebuild.py:149-170`) returns None for a missing or stale frame, and `anim._built` (`anim.py:105-107`) then makes the frame live (`_frame`, `anim.py:110-112`). A missing frame is drawn live, not skipped.
- Pre-built draw times of 1.4 to 1.9 ms mean time cannot cause skipping.
- The Ambient follow also does not cut it. `Ambient.replaces_follow_up(Opening)` (`anim.py:675-676`) only swaps `self._follow` or `_pending[2]`. It does not end the run. In the app, `_Poster` drops the `Ambient` that repeats the Opening's own `after` (`app.py:62-70`).

## 2. Is the app affected?

No frames are lost in the app. The renderer pushes all 22 frames (skipping only for time).
- States: `states.py:847-854` `_open_ambient` posts `Opening(view, self._pre("opening", view))`, and `_Poster.post` sets `align=pre.angle_index` when `pre.ready` (`app.py:64-65`). The Opening then goes through the same `_align_wait` and `_hand_over`.
- The wait is not a frame loss. It is a delay of up to 36 frames (1.8 s) after the Ambient delay before the record starts to open, because the record has to be at the built angle. Nothing in the app reads a stats window.
- That delay may be what the owner sees as "late". It is by design (`anim.py` Opening docstring, `:601-604`). The brief does not ask for a change to it, so I would not change it.
- Existing tests already pin the full push with a long play window:
  - `test/test_ui_app.py:3041-3058` `test_prebuilt__an_opening_over_a_playing_spin_waits_for_its_angle_and_then_pushes_the_bytes` plays 4.0 s and asserts `calls == [p.frame(i, PRE_LIVE) for i in pre_frames("Opening")]`. `pre_frames` is RECORD + SCENE only, so the text frames 0-3 are not in that list.
  - `test/test_ui_menus.py:2793-2816` runs the same at tiers 1 and 2 and asserts at least 5 pushed byte frames.
  - `test/test_ui_app.py:3109-3128` covers the real app path and asserts `opening.align == holder.angle_index`.
- Gap: no test counts "all 22 frames pushed", and none covers the demo's start with a 1.2 s window.

## 3. How it was confirmed, and what a run would show

- Confirmed by reading the code and by the arithmetic above. The demo reads stats at `post + 1.2 s`, and the run starts `wait` frames after the post.
- Reproduce (the existing tests that exercise the path):
  `~/.venvs/gizzstream/bin/python -m pytest test/test_ui_app.py -k "an_opening_over_a_playing_spin_waits" test/test_ui_menus.py -k "an_opening_over_a_spin_that_skips_frames" -q`
  I did not run this. It should pass today, which would show the renderer is fine.
- To prove the cause, the new `test/test_ui_polish.py` should use the fake clock rig (`pre_rig`, `pre_play`, `pre_spy` in `test_ui_app.py` around `:2845-3060`, and `fake_clock` / `make_panel` fixtures). Steps:
  - Post Spin and play 0.5 s.
  - Post `Opening(view, holder, 0)`.
  - Count pushes after 1.2 s: expect about 4 or 5.
  - Count after 3.2 s or more: expect all 22. Assert each pushed frame equals the live frame. For byte frames, compare `holder.frame(i, view)` with the pushed bytes. For text frames, compare with `pre_live`.
- Do the same through the app's start, which is `_Poster` plus `states._open_ambient`. The rig is `pre_app_rig` (`test_ui_app.py:3064`), as `:3109-3128` does.
- The demo's own tests live in `test/test_ui_render.py` (`DEMO`, `STAT_LINE`, `load_tool`) and `test/test_ui_menus.py:2819` onward. They may assert beat names or seconds, so check them before changing the tour.

## 4. Size and shape of the fix: Small

- The renderer needs no change.
- `tools/ui_demo.py` only, about 5 to 15 lines. Make the demo's numbers true in one of these ways:
  - Move `"Opening"` from the beat at `:184-185` to the next beat, "ambient scene" (`:186`), or lengthen the Opening beat to at least 3.0 s (36 + 22 frames = 2.9 s). Prefer taking the stat after the Opening is over, so the beat text and the read agree.
  - Optionally print the wait (frames from post to the first frame) so the owner can tell the delay from lost frames.
- `docs/UI.md`: one line if it quotes the demo output. Check for "frames" or "built" there.
- New test: `test/test_ui_polish.py` (already in the brief's list).
- Nothing falls outside the release list (`timemachine/ui/`, `timemachine/sonos.py`, `tools/ui_demo.py`, `docs/UI.md`, `test/`).
- Open point for the brief's H2 ("Opening shows about 20 or more frames"): with the demo's stats read after the full run, the pre-built count should be 22 (21 built, because the first frame is rows). That is close enough to "about 20 or more".
- Ruling 2 says "frames may still be skipped for time, never cut". Nothing is cut. The REPORT should say: the app was not affected, only the demo's reading (the Opening ran in full), and the delay from the align wait is the by-design behaviour.

## Brief claims checked

- **Restart handler.**
  - Holds, with a moved line. `states.py:1189-1191`: `if what == "restart": self._emit("power", "reboot", counted=False); self._post(Boot(("BE RIGHT", "BACK"), "Restarting", "Back in about a minute"))`. The brief says `:1185-1195`; the method `_confirm_choose` is at `:1181-1194`.
  - The reboot is emitted in the same step as the post, before the frame is on the panel.
  - `Boot` crossfades by default. `render._fades` (`:469-474`) is true for a type change when `knob` is False, and `_post` (`:411`) passes `fade_from`. It runs on `_post` -> `_begin`, with `knob` taken from the `post` call, so the fix needs `knob=True` on this post.
  - I did not check how `states._post` maps its arguments to `renderer.post`'s `knob`. The planner should confirm it.
  - The `power` emit is consumed at `app.py:625-629` (`POWER_ARGV["reboot"] = ("sudo","-n","reboot")`, `app.py:51`).
- **Shut down.** Holds. `states.py:1193`: `self._power_at = now + SHUTDOWN_SECONDS` and `self._post(ShutDown())`. `SHUTDOWN_SECONDS = 2.6` is at `states.py:46`; `_power_at` is declared at `:121`. The timer fires in `tick` at `:1238-1240` (`_emit("power", "poweroff", counted=False)`). `on_power` (`:1196-1209`) is the refusal path and must stay as it is (it clears `_power_at`).
- **Sonos `_send_load`.** Holds. `sonos.py:678-693`; `:686-687` is `for track, url in zip(show.tracks, show.urls): coordinator.add_uri_to_queue(url, title=track.title, timeout=ADD_TIMEOUT)`, with no `mime_type`.
- **SoCo 0.33.0** (`/Users/drayensor/.venvs/gizzstream/lib/python3.13/site-packages/soco/core.py`). The version number was not checked. The path and line numbers hold:
  - `_create_uri_didl_item(uri, title, mime_type)` is at `:93-101`. It builds `DidlResource(uri, protocol_info=f"http-get:*:{mime_type}:*")` and returns `DidlMusicTrack(title=title, parent_id="0", item_id="1", resources=[resource])`.
  - `add_uri_to_queue(uri, position=0, as_next=False, title="", mime_type=None, **kwargs)` is at `:2475-2506`. With `mime_type` it uses that item. Without it, it builds a bare `DidlObject(resources=[DidlResource(uri, "x-rincon-playlist:*:*:*")], title=title, parent_id="", item_id="")` (`:2504-2505`). This matches the brief.
  - `add_uri_to_queue` cannot carry artist or album. It takes only `title` and `mime_type`, with `**kwargs` passed through to `add_to_queue` (timeout and so on).
  - `DidlMusicTrack` can carry them without hand-written XML (`data_structures.py:875-891`). Its translation includes `artist` (upnp:artist), `album` (upnp:album), `original_track_number`, `contributor`, `date`, plus `DidlObject`'s `creator` (dc:creator, around `:449-450`). Its `__init__(title, parent_id, item_id, restricted=True, resources=None, desc="RINCON_AssociatedZPUDN", **kwargs)` accepts those names as keyword arguments (`data_structures.py:454-463`). I read the signature but did not read how `**kwargs` are validated. The planner should check it.
  - The route is `item = DidlMusicTrack(title=..., parent_id="0", item_id="1", resources=[DidlResource(uri=url, protocol_info=f"http-get:*:{mime}:*")], artist=..., album=...)`, then `coordinator.add_to_queue(item, timeout=ADD_TIMEOUT)`. Both `DidlMusicTrack` and `DidlResource` come from `soco.data_structures`.
  - `add_to_queue` is `@only_on_master` and takes `(queueable_item, position=0, as_next=False, **kwargs)` (`:2508-2509`). `_create_uri_didl_item` is private, so build the item directly. Alternatively pass `mime_type=` to `add_uri_to_queue` for the minimal fix and add artist and album through `add_to_queue`.
- **Format and mime info at `_send_load`.**
  - `_Show` (`sonos.py:356-364`) holds only `source` (the tape), `tracks`, `urls`, `names` and `view`.
  - `show_urls` (`:274-303`) decides `use_lossless`, but returns only `(tracks, urls)`. The format and the `labels` dict (url to format label) are lost.
  - The chosen file's format is at hand inside `show_urls` and `_lossless_files_of`: `LOSSLESS_FORMATS = ["Flac", "24bit Flac"]` and `LOSSY_FORMATS = ["VBR MP3", "MP3", "Ogg Vorbis"]` (`sonos.py:26-27`).
  - Two ways to get the mime type. First, derive it from the chosen url's extension in `_send_load` (`.flac` to `audio/flac`, `.mp3` to `audio/mpeg`, `.ogg` to `audio/ogg`). Second, return it from `show_urls`. The second changes the return shape that `insert_tape` and the tests use, so the planner should check the callers, such as `insert_tape` at `sonos.py:712` and the tests.
  - `show.source` is the tape. Band and date come from the tape's `collection` and `date`, and the venue from the tape too. I did not confirm those attribute names on the Sonos tape object. The UI's `ShowView(collection, date, venue)` is a hint. The planner should check the tape class, such as `Archivary.PlexTape` and the archive tape.
  - `_queued_name(url)` (`:317`) decodes the file name from the URL. `_judge` relies on it, so the URL must not change.
- **Line moves:** none beyond the ones noted. `render.py:433-450` matches the brief's `:~433-450`, though `_align_wait` is at `:445` and `_hand_over` at `:461`. `OPENING_FRAMES = 22` is at `anim.py:72`, as the brief says.

## Files for the implementer

- `/Users/drayensor/dev/gizzstream/tools/ui_demo.py` (beats at `:183-190`; `play` at `:253-269`)
- `/Users/drayensor/dev/gizzstream/timemachine/ui/render.py` (`:417-466`, `:570-613`; no change expected)
- `/Users/drayensor/dev/gizzstream/timemachine/ui/anim.py` (`:568-624`, Opening)
- `/Users/drayensor/dev/gizzstream/timemachine/ui/app.py` (`:54-70`, `_Poster`)
- `/Users/drayensor/dev/gizzstream/timemachine/ui/states.py` (`:838-854`, `:1181-1194`, `:1236-1240`)
- `/Users/drayensor/dev/gizzstream/timemachine/sonos.py` (`:274-303`, `:678-693`)
- `/Users/drayensor/dev/gizzstream/test/test_ui_app.py` (`:2845-3128`) and `/Users/drayensor/dev/gizzstream/test/test_ui_menus.py` (`:2793-2816`): the rigs to reuse
