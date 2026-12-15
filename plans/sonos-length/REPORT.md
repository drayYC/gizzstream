# Report: sonos-length

## Built
- `timemachine/Archivary.py`: `GDTrack.add_file` keeps the archive.org `length` when the entry has one.
- `timemachine/sonos.py`:
  - `_length_text` reads seconds (`312.45`) or `M:SS` / `H:MM:SS` text into `"H:MM:SS"`, dropping fractions. It returns None for anything unreadable, zero, negative or overflowing.
  - `_lengths_of` maps each queueable URL of a show to its length.
  - `_send_load` sets `DidlResource(duration=...)` when a length reads. Otherwise the item is built exactly as before.
- `test/test_sonos_length.py`: 60 offline tests (R1-R4, R6, plus edge cases).
- Verdicts:
  - Phase 6 review: PASS, with F1 minor and F2-F3 nits, all fixed. The second pass was clean.
  - Full `test/` suite: 2726 passed, 0 failed (engineer run after the fixes).
  - V1 runs in Close.
  - H1 (box check) is waiting for the owner.

## Decisions made
- D-253 to D-257 (Phase 2): see `AMENDMENTS.md`.
- D-258: `M:SS` without hours may carry 60+ minutes. Reason: minutes are capped only when hours are present.
- D-259: a fraction on clock seconds (`"5:12.5"`) is dropped. Reason: the spec allows a fraction on the last part.
- D-260: `duration` is passed through a kwargs dict that is empty with no length. Reason: the resource stays byte-for-byte as before.
- D-261: one why-comment in `_send_load`. Reason: the comment standard.
- D-262: the `_length_text` unit tests use the `known_length__` / `no_length__` prefixes. Reason: they prove R2, so they count toward those keys.
- D-263: the `_lengths_of` tests use a `SimpleNamespace` show and write malformed saved entries to the meta file directly. Reason: a real tape cannot disagree with its own saved list.
- D-264: an overflowing length returns None. Reason: an unreadable length must never abort the load (review F1).
- D-265: the `.wav` fallback test was renamed `test_other_extension__is_queued_by_address`. Reason: it proves no known length (review F2).
- D-266: `_lengths_of` skips a non-string `url`. Reason: this guards `encode_url` (review F3).

## Open findings
- None. F1-F3 are fixed, and the review's second pass found nothing new.

## Brief's list
1. What each queued item now carries, for a FLAC and an MP3 show:
   - MP3 show: each item is a `DidlMusicTrack` with title, creator/artist (band) and album (show), as before. Its one `DidlResource` has `uri`, `protocol_info` `http-get:*:audio/mpeg:*` and now `duration="H:MM:SS"` from that MP3 file's `length`.
   - FLAC show: the same, with `audio/flac` and the `duration` of the FLAC original, taken from the saved archive.org file list.
   - A file with no readable length gets no `duration` attribute and queues exactly as before. A non-music address still goes through `add_uri_to_queue`, unchanged.
2. How the length is matched to the queued file:
   - `_lengths_of(show)` builds one map per load.
   - Each track file's `encode_url(url)` maps to its `length`.
   - Each saved-list entry's `encode_url("https://archive.org/download/<identifier>/<name>")` maps to its `length`. These fill only keys the tracks lack, so a track's own file wins.
   - `show_urls` queues `encode_url(...)` of the chosen file. The queued URL is therefore looked up by exact string equality, so an MP3 and an Ogg of the same song each get their own length.
3. Pi commands to deploy and to return to `stable`:
   - Deploy (on the Pi, prompt `drayensor@timemachine1`): `cd ~/gizzstream && git fetch origin && git checkout --detach origin/build/sonos-length && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="build/sonos-length";json.dump(d,open(p,"w"),indent=1)' && sync && sudo systemctl restart timemachine`
   - Return to `stable` after the merge and `git push origin origin/main:stable` on the Mac (on the Pi): `cd ~/gizzstream && git fetch origin && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="stable";json.dump(d,open(p,"w"),indent=1)' && git checkout --detach origin/stable && sync && sudo systemctl restart timemachine`
