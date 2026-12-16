# Card: sonos-length (Small, fix)

Changes
- `GDTrack.add_file` also keeps archive.org's `length` (nothing else in `Archivary.py`).
- `sonos.py`: new `_length_text` (seconds, M:SS, MM:SS, H:MM:SS → `H:MM:SS`; fractions dropped) and `_lengths_of` (URL → length, from the track's files, then the saved file list).
- `_send_load` gives each queued item `duration="H:MM:SS"` when the length of the file actually queued can be read; otherwise it queues exactly as today.
- New `test/test_sonos_length.py`: 14 tests over 6 keys; no log line names a URL.

Release paths: timemachine/sonos.py, timemachine/Archivary.py, test/
ungated: none

Validation: 2 checks, V1 (agent-run pytest over test/, planted pass) and human check H1 (unit 1, room "Office").
```
VALIDATION dry-run sonos-length
verdict: CLEAN
run: 20261215T231859Z-dry-78e0a2 ended 2026-12-15T23:24:32.256Z
pin: 44a961febd8746f8a274e7482d53de8c4114b501c09b34834f9b3fde4893830e
code: head 01d9b42a10ed clean false
counts: AS-EXPECTED 1, HUMAN 1
not passing: [HUMAN] H1 Sonos: the app shows title, band and show, and both progress bars move with the right song length; FFwd twice lands two tracks on and the bar starts again
planted passes: 1 (0 synthetic)
```
dry run: run by the session
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.

Memo decision 1 = A: a FLAC show's length comes from the saved archive.org file list, matched to the queued URL.

Open items: none.

Spec: plans/sonos-length/spec.md sha256 5b04db6de68b4aabe7b03a10104ff398fc2033370adfbd9912f71e8a9f62aefa, 50 lines
tokens: 6190998 prompt tokens so far (planning); budget 25000000 (25%)

Approval: approve sonos-length 5b04db6d

Send these, one message each, waiting for each reply:
1. approve sonos-length 5b04db6d
2. /clear
3. build sonos-length
