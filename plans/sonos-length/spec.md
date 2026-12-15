---
brief: plans/sonos-length/BRIEF.md
briefSha256: 4fbd155ae333b9624befa99346755bc650186aa6ec3893f711d7d814011ffc80
validationSha256: 44a961febd8746f8a274e7482d53de8c4114b501c09b34834f9b3fde4893830e
---

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

# Spec: sonos-length (fix)

size: small
build-type: fix
release: timemachine/sonos.py
release: timemachine/Archivary.py
release: test/
Ungated: none
test-file: test/test_sonos_length.py

Carries ui-polish Amendment 1 (D-252). Rulings 1-5 settled; memo `MEMO.md` choice 1 = A (owner: as recommended). Decisions D-253 to D-257: `AMENDMENTS.md`. Lines as at 01d9b42 (memo "Facts from the brief check").

## Delta
**Added** (`timemachine/sonos.py`)
- `_length_text(value) -> str | None`: `"H:MM:SS"` via `_time_text`, or None. Reads an int/float (not bool, finite) or numeric text as seconds; `M:SS`, `MM:SS`, `H:MM:SS` text with digit parts (a fraction on the last part only). Fractions dropped. None when missing, unreadable, seconds (or, with hours, minutes) ≥ 60, or total ≤ 0 (D-253, D-256).
- `_lengths_of(show) -> dict[str, object]`: `{encode_url(url): length}` built once per show from each `show.tracks[i].files` entry with `url` and `length`, then from `_saved_files(show.source)` entries with `name` and `length` at `encode_url(f"{DOWNLOAD_PREFIX}{identifier}/{name}")`; a track's own file wins on the same key (memo A, D-254, D-255).
- `test/test_sonos_length.py`: the keys of R1-R4 and R6; may import helpers from `test/test_sonos.py` (`World`, `make_tape`, `track_files`).
**Modified**
- `timemachine/Archivary.py` `GDTrack.add_file` (:2209): `attribs` also keeps `length` when present (ruling 1). Nothing else in the file.
- `timemachine/sonos.py` `_send_load` (:700-727): calls `_lengths_of(show)` once; for each `(track, url)` with a MIME type, `duration = _length_text(lengths.get(url))`; the `DidlResource` gets `duration=duration` only when it is not None, else is built exactly as today. The `add_uri_to_queue` fallback is unchanged.
**Removed**: none.

## Requirements (tests in `test/test_sonos_length.py`; `test/test_sonos.py`, `test/test_ui_polish.py` stay green)
- R1 `add_file` keeps `length` from the archive.org entry; an entry without it gets no `length` key. Key `add_file` (2).
- R2 Parse: `312.45` (number), `"312.45"`, `"5:12"`, `"05:12"` → `duration="0:05:12"`; `"1:05:12"` → `"1:05:12"`, asserted on `to_didl_string(item)`. Missing, `""`, `"abc"`, `"0"`/`"-3"`: the track is still queued with `add_to_queue`, same title and MIME, and the XML has no `duration` attribute. Keys `known_length` (5), `no_length` (4).
- R3 Match: the length is the one of the file whose `encode_url(url)` equals the queued URL. A track with MP3 and Ogg files of different lengths gets the queued file's length. Key `mixed_formats` (1).
- R4 Lossless (memo A): a FLAC show (originals only in the saved list, `track_files` + `length`) queues each FLAC item with the saved entry's length. Key `lossless` (1).
- R5 V1 passes: pytest over `test/` offline, nothing fails or skips, each key at its least count (`validation/v1-sonos-length-tests-pass.py`, naming rule in its docstring).
- R6 No log line names a URL (ruling 4); an unreadable length logs nothing (D-257). Loading a show with unreadable lengths leaves no `archive.org/download` text in `caplog` at DEBUG. Key `no_url_logged` (1).
- R7 H1 (owner, unit 1): the brief's text and deploy command, in `validation/plan.json`.

## Out of scope (each absent from the diff; ruling 3)
Title, band, album, MIME type, queue order, FLAC/MP3 choice and skip logic in `sonos.py`; `show_urls` return shape and `_lossless_files_of`; `progress()` and the poll/skip duration reads; every other function in `Archivary.py`; `test/test_sonos.py` and `test/test_ui_polish.py` (their tests stay as they are); docs; any new log line carrying a URL.

## Decisions beyond the brief (route-backs)
None: the memo settled the one open choice; D-253 to D-257 are implementation details.

## Validation
V1 (agent-run, `target_free`) and H1 (owner) in `validation/plan.json`. V1's planted pass is the base JUnit XML (01d9b42, 2666 passed) with only the 14 `test_sonos_length` cases added, hostname scrubbed (`from: base-output`). At the base V1 fails with its signature; the planted pass passes. Timed twice at the base: 122 s, 188 s (load 11-13); `PYTEST_LIMIT_S` 300, `timeout_s` 330. Files: `validation/` (listing `validation.listing`). The return to `stable` after merge is the brief's post-merge step, not part of H1.
Close limit: expected to exceed; Close cites the validator's run (R5).

</CRITICAL>
