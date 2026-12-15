# Amendments: sonos-length

Memo: `MEMO.md`, owner answer "as recommended" (choice 1 = A: a lossless file's length comes from the saved archive.org file list). Rulings 1-5 of the brief settled. Carries ui-polish Amendment 1 (D-252) on its own. Decisions continue from `plans/ui-polish/AMENDMENTS.md` (last D-252).

## Decisions made (Phase 2, architect)
- D-253. A length of 0 or less counts as unreadable: no duration. Reason: Sonos would show a 0:00:00 bar, the same fault as today.
- D-254. The match is exact equality of `encode_url(file url)` with the queued URL. Reason: `show_urls` returns `encode_url(...)` of the chosen URL, so equal strings name the same file.
- D-255. `_lengths_of(show)` builds one `{encoded url: raw length}` map per show from the queued tracks' `files` and the saved list (`_saved_files`); a track's own file wins over a saved entry with the same URL. Reason: memo choice A; the saved list is a local file, read once per load, no network.
- D-256. Parse: `bool` and non-finite numbers are unreadable; seconds number or numeric text; `M:SS`/`MM:SS`/`H:MM:SS` with whole digit parts except a fraction on the last part, which is dropped; seconds and (with hours) minutes must be under 60, else unreadable. Output `_time_text(seconds)`. Reason: archive.org's two forms only; anything odd falls back to today's queueing rather than a wrong bar.
- D-257. An unreadable length logs nothing. Reason: ruling 4 (never log a URL); nothing for the owner to act on.

## Decisions made (build: Phases 5, 9, 6)
- D-258. `M:SS` text without hours may carry 60+ minutes (`"75:12"` reads as 1:15:12). Reason: D-256 caps minutes only when hours are present.
- D-259. A fraction on clock text's seconds (`"5:12.5"`) is accepted and dropped. Reason: the spec allows a fraction on the last part.
- D-260. `duration` is passed to `DidlResource` through a kwargs dict that is empty when there is no length. Reason: with no length the resource is built byte-for-byte as before.
- D-261. One why-comment in `_send_load`, saying Sonos takes the length from the item. Reason: the comment standard; it cites no IDs.
- D-262. The `_length_text` unit tests carry the `known_length__` and `no_length__` prefixes. Reason: they prove R2's parse and fallback rules, and the naming rule counts them toward those keys.
- D-263. The `_lengths_of` unit tests use a `SimpleNamespace` show with a real tape, and write malformed saved-list entries straight to the tape's meta file. Reason: a real tape's files can't disagree with its own saved list, and `GDTape` parsing rejects entries that have no `source` or `format`.
- D-264. Review F1: an overflowing length (`"9"*400`, `10**400`) returns None, by wrapping only the two numeric conversions in `try/except OverflowError`. Reason: an unreadable length must fall back to queueing as before, never abort the load.
- D-265. Review F2: the `.wav` fallback test is renamed `test_other_extension__is_queued_by_address`. Reason: it proves no known length, so it counts toward no key.
- D-266. Review F3: `_lengths_of` skips a track file whose `url` is not a non-empty str. Reason: this guards `encode_url` the way `show_urls` filters.

## Amendments
- None so far.

## Route-backs (spec "Decisions beyond the brief")
- None.

## Denials (ruling 5)
- None so far.
