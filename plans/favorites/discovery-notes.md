# Discovery notes: favorites (index)

Area reports, verbatim: `discovery-notes-controls.md`, `discovery-notes-drawing.md`, `discovery-notes-app.md`,
`discovery-notes-tapes.md`, `discovery-notes-players.md`, `discovery-notes-tests.md`. Read at main = fc826bd.
Everything was read, nothing was run. String widths, mpv and Sonos behavior marked "inferred" there are not proven.

## Brief claims checked

Merged from the area reports. Every claim and line number not listed here holds.

1. **Differs, and rulings 8 and 9 rest on it (Sonos format order).** The jack prefers Ogg, then MP3 (`Archivary.py:2670`). Sonos prefers VBR MP3, then MP3, then Ogg (`sonos.py:27`). So the copy ("same files the headphone jack streams") is mostly Ogg, while a room today gets Ogg only when a show has no MP3. The repo sends Ogg as `audio/ogg`; Sonos's docs name `application/ogg` (cloud-service docs, not proven for a home server). H3 would be the first real test of Ogg on the room.
2. **Differs in part, ruling 11 rests on it (missing titles).** The cause is as the brief says, but the bug is also stored: `append_track` edits the page dicts and `write_metadata` caches them with `"title": null`. On the next read null is not "unknown", so a plain two-pass fix leaves tapes already cached on a box blank. The track number is lost too. With numbers filled in, `reorder_tracks` can now reorder or drop tracks of a copy-first tape.
3. **Differs (`on_playing`, `states.py:370`).** It moves the Dial's date only when arriving (Travel, or No Wi-Fi over it) or for a quiet load with the Dial not home. A load the owner turned away from leaves the Dial alone.
4. **Differs ("existing harness", no outside network).** `test/` has no network block and no global HOME isolation; the block is the pytest plugin in `plans/artists-fixes/validation/no_network.py`. `test_favorites.py` needs its own HOME fixture.
5. **Differs ("all others stay byte-equal").** `test/test_artists_fixes.py:270-290` pins 73 pictures by sha256 and also refuses any new picture, so that test or its fixture must change (inside `release: test/`).
6. **Adds to a claim (Sonos).** A box address gets no song length today: `_lengths_of` matches whole archive.org addresses, not file names. FLAC is probed by one header per format label; a stream-only tape never gets FLAC.
7. **Adds to a claim (archive.org).** `get_metadata` uses `requests.get` with no timeout, runs under `archive_lock` in `_do_play` (`app.py:703-709`), goes to the network when a cached page is broken even with `only_if_cached`, and rewrites the cached page (not safely) on every first load.
8. Not checkable from the repo: free space on unit 1's card; whether archive.org refuses downloads of stream-only files (its help page states the policy).

## Points the spec must settle

- **Identity.** `Tape`, `Loading`, the `play` command and `_is_current_load` carry date and `shownum`, never an identifier or band. A favorite of a band not chosen can collide with a chosen band's show on the same date (`states.py:363`, `:733`, `:1090`; `lookup`, `tapes_of`, `_labels_for`).
- **Dial moves.** `states.py:383`, `:386`, `:767`, `:831`, `:847` move the Dial to the loaded show's date.
- **Unloaded.** Nothing signals that a player has let go of a show: Stop keeps the jack's playlist and the room's queue, `_playing` and `_tape` are never cleared, and the jack keeps its playlist after a switch to Sonos.
- **Archive.org not answering.** A Sonos load with a cached page and no FLAC makes no network call, so a bounded probe is needed. The existing header check may take 6 s. An `/etc/hosts` block fails fast, so H2 and H3 do not exercise a hang; tests must.
- **Tape kinds.** Local and Plex tapes cannot be rebuilt offline and are not named by the brief. Phish.in tapes are rebuildable (id record), but a track's `name` is its title and `size` its duration.
- **Remove question.** No confirm today works without a menu origin; the brief gives question, note and buttons, no title.
- **Heart.** `prebuild.text_key` needs the flag; TODAY IN HISTORY draws no band name on the Dial.
- **Notice.** A show that ends under a notice with tour off is drawn as Playing afterwards (today's behavior; the 2 s save notice adds a way to hit it).
- **Page cache.** `meta_path` lives inside the repo folder; the favorite needs its own page copy.
- **Sizes.** Six full-show fixtures: mean 173 MB, about 115 shows in 20 GB (22 to 305 MB each).
- **Threads in tests.** A leftover thread named `ui-*` fails the suite; `ui/` modules may import only the standard library, numpy, PIL and `timemachine.ui`.
