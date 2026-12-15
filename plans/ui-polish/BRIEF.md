# Brief: ui-polish

size: small
build-type: fix
prompt-token-budget: 35M

## Why

Two defects the owner found in build 6's box checks (`ui-menus`, PR 9, H4 and H6), both on
the new UI (now the default on both units), plus one small Sonos cosmetic fix the owner has
seen since the Sonos build: the Sonos app shows "No content" instead of the track title.

## Facts about the repo (checked 2026-12-15 at `main` = `stable` = 63df2f0, PR 9 merged)

- **Restart screen.** Confirming Restart (`states.py`, the confirm handler near `:1185-1195`)
  emits `power reboot` and posts `Boot(("BE RIGHT", "BACK"), ...)` in the same step. The post
  crossfades from the menu (`render._begin` with `fade_from`), and the reboot kills the
  process mid-fade. On unit 1 the panel froze half menu, half "BE RIGHT BACK", and neither
  was legible. Shut down is right: it posts `ShutDown`, and the power-off waits for
  `SHUTDOWN_SECONDS` (`_power_at`).
- **Pre-built Opening.** Unit 1, `tools/ui_demo.py`, 2026-12-15. Opening measured 4 frames
  (3 built) in the default run and 5 (4 built) with `--in-order`, against 17 drawn with
  `--live`. `OPENING_FRAMES` is 22 (`anim.py:72`). Landing and Closing showed their full
  counts in every mode. Pre-built draw times are 1.4 to 1.9 ms, so the frames that do show
  are cheap; most of the Opening never reaches the panel. The cause is unknown. Suspects:
  `_align_wait` / `_hand_over` (`render.py:~433-450`) starting the run late or partway
  through, the Ambient follow (`after` / `_follow`) cutting it short, or the demo's own
  timing. It is not yet known whether the app shows the same in daily use.

- **Sonos "No content".** `timemachine/sonos.py:687` (`_send_load`) queues each track with
  `coordinator.add_uri_to_queue(url, title=track.title, timeout=ADD_TIMEOUT)` and no
  `mime_type`. In soco 0.33.0 (`core.py:2501-2506`), without `mime_type` SoCo builds a bare
  `DidlObject` with protocol info `x-rincon-playlist:*:*:*`; with `mime_type` it builds a
  `DidlMusicTrack` with `http-get:*:<mime>:*` (`_create_uri_didl_item`, `core.py:93`). The
  likely cause is the bare object: Sonos doesn't treat it as a music track with a title. Not yet
  proven on a speaker.

A line number that has moved is a fact to correct, not a stop.

## Rulings (settled)

1. **Restart draws cleanly.**
   - Post the Restart screen with no crossfade (`knob=True`, or the renderer's equivalent).
   - Run `sudo -n reboot` only after that screen is on the panel: at least one pushed frame,
     and about 1 s, through a timer like Shut down's `_power_at`.
   - Shut down is unchanged.
   - The refusal notice path stays as it is.
2. **Opening plays all its frames.**
   - Find why the pre-built Opening shows only 4 or 5 of its 22 frames, and fix it, so the
     pre-built Opening shows the same frames as the live one (frames may still be skipped
     for time, never cut).
   - Say in REPORT whether the app was affected, or only the demo. If only the demo, fix the
     demo so its numbers are true.
3. **Sonos shows the track title.**
   - Queue each track as a music track with its real MIME type (FLAC `audio/flac`, MP3
     `audio/mpeg`, Ogg `audio/ogg`, from the format already chosen for the show), so the Sonos
     app shows the track title, not "No content".
   - Also fill in the artist (band name) and album (show date, plus venue when known) if SoCo's
     DIDL classes allow it without hand-written XML. Say in REPORT what was sent.
   - Playback, the queue order, FLAC/MP3 choice and the skip logic do not change.
4. Nothing else changes. Same code quality as the UI builds.
5. **When auto mode denies a step, stop and ask the owner.** Don't redo the same change with
   another tool. Write "denied: <step>" in `AMENDMENTS.md`.

## Owner setup before the build

None. The Mac is on `main` (63df2f0).

## Work (paths the build may touch)

release: timemachine/ui/
release: timemachine/sonos.py
release: tools/ui_demo.py
release: docs/UI.md
release: test/
Ungated: none
test-file: test/test_ui_polish.py

## Validation

- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It
  passes only if the new `test/test_ui_polish.py` ran and nothing failed. The check carries a
  planted pass. Cover at least:
  - Confirming Restart: the post has no crossfade, and `power reboot` is not emitted until at
    least one frame of it was pushed and the timer passed.
  - The Restart refusal still shows the notice.
  - Loading a show to Sonos queues each track with the right MIME type and its title (fake
    SoCo records the DIDL item), for a FLAC show and an MP3 show.
  - With a fake clock, a pre-built Opening started the way the app starts it, and the way the
    demo starts it, pushes all 22 frames when time allows. Each pushed frame equals the live
    frame.
- **Owner-run (human) checks** on unit 1, on the build branch. Deploy:
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/ui-polish && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/ui-polish";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  - **H1:** Menu > Restart > confirm. "BE RIGHT BACK" shows cleanly with no menu mixed in,
    then the box reboots.
  - **H2:** `sudo systemctl stop timemachine && ~/tm-env/bin/python tools/ui_demo.py`, then
    `sudo systemctl start timemachine`. Opening shows about 20 or more frames. Leave a show
    playing 45 s: the record opens smoothly into the art.
  - **H3:** Play a show on Sonos ("Office"). The Sonos app on your phone shows the song title
    (and band and show if sent), not "No content". FFwd twice still lands two tracks on.
  - Afterwards, set `UPDATE_BRANCH` back to `stable` and `git checkout --detach origin/stable`.

## Brief's list (answer each in REPORT.md, in this order)

1. The exact change for Restart, and the delay chosen.
2. Why the Opening lost frames, whether the app was affected, and what changed.
3. What the Sonos queue now sends per track, and whether "No content" is gone in the fake tests.
4. Pi commands to deploy and to return to `stable`.
