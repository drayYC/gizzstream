# Memo: sonos-length

Rulings 1-5 of the brief stand. One choice is open, because a fact in the brief does not hold at `main` (01d9b42).

## Choices

1. Where a FLAC show's song length comes from (brief gap: Facts say each queued URL is one of the track's `files[*]["url"]`; Ruling 2 rests on it).
   At `main` that holds for MP3/Ogg only. `append_track` skips archive.org originals (they have no `original` key), so an original FLAC or 24bit FLAC is never in `track.files`. `show_urls` builds lossless URLs from the saved archive.org file list (`_lossless_files_of`, `timemachine/sonos.py:229-249`), which does carry `length`. With only `track.files`, an ordinary FLAC show still gets no duration and no progress bar, and H1 fails on it.
   - A: For a lossless file taken from the saved list, read `length` from that saved entry (changes `timemachine/sonos.py` only, still matched to the queued URL). FLAC and MP3 shows both get the bar.
   - B: Only the track's own files, as the brief reads. MP3/Ogg shows get the bar; most FLAC shows queue with no duration, as today.
   Recommendation: A.

## Facts from the brief check
- `_send_load` is at `timemachine/sonos.py:700-727` (brief ~705-722); the DIDL item is built at :719-720.
- `progress()` is at :490 (brief :468). The duration is read at :856 in the poll, and again at :1048 in the skip path (brief :822).
- `show_urls` :274, `GDTrack.add_file` :2209, `append_track` :2035-2055: as stated.
- `show_urls` returns `encode_url(...)` of each chosen URL, so the match compares encoded URLs.
- soco 0.33.0 (`~/.venvs/gizzstream`): `DidlResource(duration=...)` accepts any string and writes it unchanged as `<res duration="...">`; it checks no format. The `H:MM:SS` form comes from our side (`_time_text`, sonos.py:353, already makes it).

Reply with the numbers you want changed, or 'as recommended'.

Owner answer: as recommended
