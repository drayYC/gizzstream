# Brief: sonos-length

size: small
build-type: fix
prompt-token-budget: 25M

## Why

`ui-polish` (PR 10) made the Sonos app show each song's title, band and show by queueing every
track as a music track with metadata (`DidlMusicTrack`). The owner's box check H3 (unit 1,
Sonos room "Office", 2026-12-15) passed for titles but found a regression: **the song progress
bar is gone, both on the box and in the Sonos app.** With metadata given, Sonos takes the length
from the item's resource and no longer reads it from the stream. The item carries no duration,
so Sonos reports `0:00:00`, and `SonosPlayer.progress()` has no length to draw.

The fix was written as ui-polish Amendment 1 (D-252, committed in
`plans/ui-polish/AMENDMENTS.md`; read it first) but could not run there (the build had closed). This build carries the same fix on its own. `stable` does not move until it merges,
so no box ever gets ui-polish without its progress bar.

## Facts about the repo (check at `main` after PR 10 merges; written against 014fd19)

A line number that has moved is a fact to correct, not a stop.

- `timemachine/sonos.py` `_send_load` (`:~705-722`) builds
  `DidlMusicTrack(title=..., resources=[DidlResource(uri=url, protocol_info=f"http-get:*:{mime}:*")], **extra)`
  for `.flac`/`.mp3`/`.ogg` addresses and falls back to `add_uri_to_queue` for anything else.
  `show.tracks` and `show.urls` come from `show_urls` (`:274`) and are equal in length; each
  URL is one of that track's `files[*]["url"]` (encoded with `encode_url`).
- `progress()` (`:468`) returns `(position_s, duration_s, read_at)` from the last poll;
  `duration` is `_seconds(info.get("duration")) or None` (`:822`), read from
  `get_current_track_info()`.
- `timemachine/Archivary.py` `GDTrack.add_file` (`:2209`) keeps only
  `name, format, size, source, path` of each archive.org file entry, so `length` is dropped.
  The raw archive.org metadata (which has `length` per file) is what `append_track` passes in
  (`:2034-2055`).
- archive.org writes `length` as seconds (`"312.45"`) or as `M:SS` / `H:MM:SS` text.
- soco 0.33.0 `DidlResource` takes `duration="H:MM:SS"`.

## Rulings (settled)

1. `GDTrack.add_file` also keeps `length` when present. Nothing else in `Archivary.py` changes.
2. In `_send_load`, find the file of the track whose URL is queued and read its `length`:
   seconds or `M:SS`/`H:MM:SS`, fractions dropped. Set `DidlResource(duration="H:MM:SS")`.
   No length, or one that can't be read: leave `duration` out, queue exactly as today.
3. Title, band, album, MIME type, queue order, FLAC/MP3 choice and the skip logic don't change.
4. Same code quality as the UI builds. Never log a URL.
5. **When auto mode denies a step, stop and ask the owner.** Don't redo the same change with
   another tool. Write "denied: <step>" in `AMENDMENTS.md`.

## Owner setup before the build

On the Mac: `git checkout main && git pull` (PR 10 merged), and delete the old build branch
(`git branch -D build/ui-polish`). Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/sonos.py
release: timemachine/Archivary.py
release: test/
Ungated: none
test-file: test/test_sonos_length.py

Limit: `Archivary.py` only ruling 1.

## Validation

- **Agent-run:** pytest over `test/` with the existing harness, read from JUnit XML. It passes
  only if the new `test/test_sonos_length.py` ran and nothing failed (planted pass). Cover:
  - a known length (`"312.45"`, `"5:12"`, `"1:05:12"`) reaches the queued item as `duration`;
  - a missing or unreadable length still queues the track, with no `duration`;
  - `add_file` keeps `length`;
  - with mixed formats, the length is taken from the file actually queued.
- **Owner-run (human) check** on unit 1, on the build branch (needs sudo over SSH and you at
  the box; Ethernet may stay plugged in). Record it in the build session, not a Terminal tab.
  Deploy (on the Pi, prompt `drayensor@timemachine1`):
  `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/sonos-length && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/sonos-length";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
  - **H1:** play a show on "Office". The Sonos app shows the title, band and show, and its
    progress bar moves with the right song length. The box's progress bar moves too. FFwd
    twice lands two tracks on, and the bar starts again for that song.
  - A fail is waived (`waive sonos-length H1 <reason>`) or fixed and re-recorded, then
    `close sonos-length`, and the PR says ready before merge.
  - After merge: merge commit, `git push origin origin/main:stable`, then on the Pi set
    `UPDATE_BRANCH` back to `stable` and `git checkout --detach origin/stable && sync`.

## Brief's list (answer each in REPORT.md, in this order)

1. What each queued item now carries, for a FLAC and an MP3 show.
2. How the length is matched to the queued file.
3. Pi commands to deploy and to return to `stable`.
