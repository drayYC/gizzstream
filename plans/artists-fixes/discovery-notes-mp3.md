# Discovery notes: artists-fixes, area "file list to tracks" (rulings 6, 8)

Repo /Users/drayensor/dev/gizzstream, main 07a810b. Read-only. Files read: plans/artists-fixes/BRIEF.md, docs/CONTEXT.md, `Archivary.py`, `GD.py`, `sonos.py`, `ui/app.py`, `ui/states.py`, `showdata.py`, `artists.py` and the tests named below. I did not read `docs/ARCHITECTURE.md` in full. Nothing in it was needed for this area.

## Brief claims checked

- **`GDTape.get_metadata` at `Archivary.py:2298`: holds.**
- **Playable files go to `append_track` (`:2375`): holds.** The call is at `:2342-2343`: `if ifile["format"] in (self._lossy_formats if self.stream_only() else self._playable_formats): self.append_track(...)`.
- **Early return at `:2376` when there is no `original` key: holds.** The line is `if not "original" in tdict.keys(): return`.
- **"Originals carry no `original` key": holds live.** I fetched `https://archive.org/metadata/wsp2014-10-05.dpa4023.mp3v0` (details below).
- **GDTrack playable lists at `:2527-2530`: holds.** The `if config.optd["PLAY_LOSSLESS"]` line is `:2526`.
- **Base `_playable_formats` at `:690-693`: holds.** The lossy list is `:693`.
- **`scraped_venue` and `scraped_city` at `:2214-2215`: holds.**
- **`FIELDS_MARKER` at `:114`: holds.**
- **"A FLAC or Shorten tape gets its tracks from its derived `VBR MP3` / `Ogg Vorbis` files": holds, but only when `PLAY_LOSSLESS` is False.** False is the default (`config.py:75`).
  - With `PLAY_LOSSLESS` True, the original Flac/Shorten files pass the format filter at `:2342`. They are then dropped by the early return at `:2376`. Derived `Flac` (made from `.shn` originals) is a different case: it has an `original` key, so it is added.
  - The brief's "same files as today" must be read with that in mind (see item 2).
- **"Cached item metadata is the raw page, parsed again on each load, so a fix applies to cached items too": holds, with two caveats.**
  - `write_metadata(page_meta)` (`:2359`, `:2370`) writes the page after `append_track` has changed the file dicts. `:2388-2389` set `tdict["title"]` and `tdict["track"]` in place, and `:2388` replaces a title that is "unknown" or missing. So the cache holds the changed `title` and `track` values on files that went through `append_track`.
  - A tape already parsed in the running process keeps `meta_loaded=True` and its empty `_tracks`. The fix reaches it only after a restart.
- **"Couldn't play" chain: holds.**
  - An empty track list reaches `GD.py:171-176`, `GDPlayer.create_playlist`.
  - Line 175 sets `tape._remove_from_archive = True`. Line 176 then runs `urls[0]` and raises IndexError.
  - `App._do_play` (`ui/app.py:688`) raises. `execute` (`ui/app.py:670-673`) posts `("player_error",)`.
  - `Controller.on_player_error` (`ui/states.py:529-533`) calls `_cant_play` when the state is `travel`.
  - On Sonos, `show_urls` raises `NothingToPlay` (`sonos.py:294`), which is also an `Exception`, so it takes the same route.
- **Brief's "lossless preference": differs slightly.**
  - `Facts.lossless` is only the third tie-break after rating plus points and favourites (`showdata.py:148-156`).
  - It is true only when "Flac" or "24bit Flac" is in the scraped `format` list (`Archivary.py:2246`).
  - A higher-rated MP3-only tape beats a FLAC tape. A sole MP3-only tape on a date always wins.
- **Brief says the playable lists "already include `MP3`": holds.** The lists are `["Ogg Vorbis","VBR MP3","MP3"]`, with `Flac` and `Shorten` in front when `PLAY_LOSSLESS` is True.

## 1. Where tracks are built (`Archivary.py`, GDTape)

`get_metadata` (`:2298-2368`), in order:
- It returns at once if `meta_loaded` is set. It also returns if `only_if_cached` is set and no cache file exists.
- `self._tracks = []` is set at `:2303`. The cache file at `meta_path` is read (`:2305`). `meta_path` is `dbpath/<year>/<month>/<identifier>.json` (`:2206`).
- If the cache is missing or corrupt, it does a network GET of `url_metadata`.
  - A non-200 status raises `Exception("Download", ...)` (`:2309-2311`).
  - A JSON error returns with no tracks and `meta_loaded` False (`:2314-2319`).
- It loops over `page_meta["files"]` (`:2329`). Each file with `source == "original"` fills two dicts as the loop goes. `orig_titles[name]` is the title, or the name when the title is missing or "unknown". `orig_tracknums[name]` is set when the file has a truthy `track`.
  - The two dicts fill progressively. A derived file listed before its original does not see that original's title or track.
  - This is a bug in current code and also affects the "derived listed first" case.
- The format filter is at `:2342`. Then comes `append_track`, then `reorder_tracks(orig_tracknums)` (`:2350`, body `:2278-2296`).
- `reorder_tracks` re-sorts only when the track numbers are out of order. It keeps the order if two originals have the same number or if the sort fails (bare except). A `track` such as "2/12" makes `int()` fail, so the order stays.
- The venue and coverage fields are read at `:2352-2357`. `write_metadata` follows at `:2359`.
- Title cleaning (`:2361-2366`):
  - A non-string title becomes "".
  - It strips a `gd77-05-08 d1t01`-style prefix.
  - It then strips `(.flac)|(.mp3)|(.ogg)$`. The `.` is a wildcard and the `$` binds only to the last alternative.
- `insert_breaks()` runs last (`:2367`).

**Every way a tape ends with no tracks or no load:**
1. `"files" not in page_meta` calls `remove_from_archive`, so `_remove_from_archive` is True, and returns (`:2324-2327`).
2. A JSON error on a fresh download returns with `meta_loaded` False and `_tracks` empty (`:2314-2319`).
3. A non-200 response raises.
4. No file's format is in the playable list for that tape. A stream_only tape uses `_lossy_formats` (`:2342`). `_tracks` is empty but `meta_loaded` is True.
5. Every playable file is an original with no `original` key, so `append_track` returns at `:2376`. This is the MP3-only bug.
6. The `_78` name prefix returns (`:2379`).
7. A file with no `source` raises KeyError at `:2331`. A file with a missing or empty `size` makes `int(d["size"])` raise at `GDTrack.add_file` `:2550`. Both are re-raised at `:2344-2349`.

`append_track` (`:2375-2395`):
- `orig` is the file's own name for an original, else `tdict["original"]`.
- It sets `tdict["title"]` and `tdict["track"]` from the two dicts.
- It joins an existing track by `t.original == orig` with `t.add_file(tdict)`. Otherwise it appends `GDTrack(tdict, identifier)`.
- Track order is therefore the order in which each original is first seen in the file list.
- Duplicate files are not detected. `add_file` appends whatever it is given.

`GDTrack` (`:2518-2556`):
- It has its own copy of the playable list (`:2526-2530`).
- `original` comes from the `original` key, or from `name` when `source == "original"` (`:2538-2539`).
- `track` goes through `int()`, and None on ValueError (`:2540-2543`).
- `add_file` keeps only the keys `name, format, size, source, path, length`. `length` is kept only when present.
- The url is `https://archive.org/download/<id>/<name>` (`:2552`). A subfolder in `name` stays in the url unencoded.
- Files are then sorted by `_playable_formats.index(format)`. A format outside the list raises ValueError. That is safe today because of the filter at `:2342`.

`BaseTrack` (`:744-760`) is an abstract shell.

**Break tracks:** `insert_breaks` (`:2463-2515`) builds `GDTrack(dict, "", True)` for Set Break, Encore Break, Location Break, Record Flip and Record Change. Each has `original: "setbreak"`, format "Ogg Vorbis" and a `file://` url. The positions come from the `_compute_breaks` fuzzy matching on titles (`:2425-2461`). An empty track list is harmless there.

**Other tape classes:**
- `PhishinTape.get_metadata` (`:1317-1365`) builds `PhishinTrack` from the phish.in API JSON. It never calls `append_track`.
- Local, Plex and Album tapes have their own code at about `:1552` and `:1706-1730`.
- So the change touches only `GDTape` and `GDTrack`.

## 2. What goes wrong when originals become tracks

Live items confirm the shapes. The fetcher summarises pages, so the details below are not raw JSON.
- `wsp2014-10-05.dpa4023.mp3v0`: 22 audio files, all `source: original`, `format: "VBR MP3"`, no `original` key. Names are like `wsp2014-10-05s1t01.mp3`, with `title`, `track` ("1"), `length` ("29.05") and `size`. There is no derived audio. The only derived files are Columbia Peaks, PNG and Spectrogram. The scrape's `format` list is `[Columbia Peaks, Item Tile, JPEG, JPEG Thumb, Metadata, PNG, Spectrogram, Text, VBR MP3]`, so `contains_sound` is True and the tape is not dropped.
- Other WidespreadPanic items with no Flac or Shorten in the scrape (advancedsearch, 3 hits): `wsp2026-10-08` and `2017-10-29-ParkTheatre-MonteCarloHotelAndCasino-LasVegasNevada`. I did not open them.
- `Work2003-12-12.aud.mp3`: 22 originals with `format: "MP3"` and no `original` key, titles like "01 01 Track 1 - D1". The derivatives are PNGs. Each PNG has `original` set to its MP3, but PNG is not audio.
- `cb2006-09-30.CletusBaltimore`: 8 originals labelled `format: "MP3"` whose names end `.m4a`. `track` values are strings like "2/12". `int()` on that gives None for the track number. The track order would then come from the file list order.

**What stops a derived `VBR MP3` from the same original from making a second track:** `append_track` matches `t.original == orig`. For an original, `orig` is its own `name`. For a derived file, `orig` is its `original` key. This works in either listing order, because the track's `original` is set from whichever file created it.

The order of tracks follows the first-seen original. If derived files precede their originals in the list, the track order is the order of the derived files. If the originals are admitted too, track order can change for tapes where the original list order differs from the derived order. With `reorder_tracks` the order is re-sorted only when track numbers are out of order.

**If the early return were simply removed, what changes:**
- With `PLAY_LOSSLESS` False (the default on a box, and in `test/test_best_tape.py:26`):
  - Flac, Shorten, "24bit Flac" and WAV originals never pass `:2342`. FLAC/Shorten-original tapes are identical for those files.
  - Originals in `Ogg Vorbis`, `VBR MP3` or `MP3` pass. Three groups change:
    a. MP3-only tapes get tracks. This is the target.
    b. A FLAC/SHN item that also holds separate original MP3 or Ogg files (a second upload set in the same item) would gain extra tracks, because those names differ from the FLAC names and so are new `orig` values. This would double the track list. I cannot count them without a corpus. The brief's "identical" proof on fixtures would not catch it.
    c. An MP3-original tape that also has derived Ogg or 64Kbps files today plays the derived file. After the change the MP3 original is added to the same track. Sonos prefers VBR then MP3 then Ogg (`sonos.py:27`), so Sonos switches to the original MP3. The jack still prefers Ogg Vorbis when `PLAY_LOSSLESS` is off. I could not verify whether archive.org derives Ogg from MP3 originals in etree items. The two MP3-original items I opened had none.
- With `PLAY_LOSSLESS` True:
  - Flac and Shorten originals also pass `:2342`. Removing the return would put the original Flac file into every FLAC tape's `files`.
  - `GD.extract_urls` uses `playable_formats[0]`, which is "Flac" when lossless is on, as the preferred format (`GD.py:105-117`). So the jack would switch from the derived VBR MP3 to the original FLAC. That is a behaviour change on lossless boxes and breaks "same files".
  - A Shorten-original tape with a derived Flac would gain an extra Shorten file. `test_shorten_never_sent` (`test/test_sonos.py:757`) pins a derived Shorten file only.
- Stream_only tapes use `_lossy_formats`, so lossless originals never get in. They are unaffected apart from groups b and c.

**What keeps FLAC/Shorten tapes identical (what the code allows):**
- Admit an original with no `original` key only if its `format` is in `_lossy_formats` (`Ogg Vorbis`, `VBR MP3`, `MP3`). This is independent of `PLAY_LOSSLESS`. It covers the PLAY_LOSSLESS=True case completely and the default case by the existing filter.
- Decision left open by rulings 6 and 8 (behaviour level): what to do with group (b), a lossless tape that also carries lossy originals. The ruling says any playable original becomes a track.
  - A stricter guard is a tape-level one. Admit lossy originals only when the tape holds no lossless original audio (Flac, Shorten, 24bit Flac, WAV and so on).
  - Alternatively, admit them only as a second pass that adds nothing if the first pass already produced tracks.
  - The guard is the only thing that makes "same tracks as today on FLAC/SHN tapes" true for all real tapes, not just the fixtures.
  - The second-pass fallback leaves any tape that builds tracks today unchanged, but then a mixed tape (some MP3-only originals, some derived) is not handled. State the choice in REPORT.

**Other edge cases:**
- **Order and titles.** The two dicts fill progressively (see item 1). A derived file listed first gets no title or track from its original. If an original MP3 is admitted and listed first, the original supplies title and track to later derived files. So title and track values for tapes with derived-first order can change when originals are admitted. `tdict` is mutated and then cached, so the first load stores the values the second load reads.
- **Missing `title`.** The original's name is used as the title, then stripped of the extension by `:2366`. On screen `showdata.clean_track` turns names like "gd1977-05-08.mp3" into "Track N" (`test/test_showdata.py:430`).
- **Missing `track`.** The track number is None (order = file order). Missing `length` just omits the key. Missing `size` raises (see item 1).
- **Subfolder names** such as "disc1/t01.mp3": the url keeps the "/". Sonos `encode_url` handles it (`test/test_sonos.py:583`). I saw none in live items.
- **Mislabelled files.**
  - `cb2006-09-30.CletusBaltimore` has `.m4a` files labelled "MP3". The jack (mpv) plays them. Sonos `_mime_type` gives None for `.m4a` (`sonos.py:326-333`), so they are queued by address (`test/test_sonos_length.py:172`).
  - `rrfb2001-05-11.shnf` has `.shn` files labelled "64Kbps MP3 ZIP", which is in no playable list. Such a tape will still not play.
- **Non-audio originals** have formats such as Text, Checksums, JPEG, Item Tile, Flac FingerPrint, Columbia Peaks. All are filtered at `:2342`, because the filter works on `format` and not on the file name. Nothing more is needed for ruling 6's last sentence.
- **Duplicates.** `add_file` never checks. Admitting originals cannot create a duplicate of a derived file, since the names differ.

## 3. How the jack and Sonos pick a file

- **Jack:** `GD.extract_urls(tape)` (`GD.py:90-118`), reached through `GDPlayer.extract_urls` (`:168`).
  - `preferred_format = tape._playable_formats[0]`. That is "Ogg Vorbis" by default and "Flac" with `PLAY_LOSSLESS`.
  - The first file in the preferred format wins. Otherwise the first playable file in list order, where `GDTrack.add_file` has sorted the list by the `_playable_formats` index.
  - Names are compared exactly (`==` and `in`).
  - A track with no file gives None, but `GDPlayer.create_playlist` does not check for None.
  - A tape with an empty track list raises IndexError at `GD.py:176`.
  - An original `VBR MP3` or `MP3` track works because both names are in the list.
- **Sonos:** `sonos.show_urls` (`sonos.py:278-307`).
  - Lossy pass: `GD.extract_urls(tape, formats=LOSSY_FORMATS)` with `["VBR MP3","MP3","Ogg Vorbis"]` (`:27`). The earliest listed format wins, only over web urls.
  - Lossless pass: `LOSSLESS_FORMATS = ["Flac","24bit Flac"]` (`:28`), through `_lossless_files_of`. It reads `track.files` and also the saved cache file (`_saved_files`, `:225-230`), matching a file where `source == "original"` and the name equals the track's `original`, or where the `original` key matches. Shorten is never sent.
  - It goes lossless only if the tape is not stream_only, every playable track has a lossless file, and `_headers_pass` accepts the headers. `flac_ok` (`:202-209`) allows rates 1..48000 (`FLAC_MAX_RATE`, `:33`) and a bit limit. If any file fails, the whole show goes lossy.
  - A track with neither a lossy nor a lossless file is dropped. No playable track at all raises `NothingToPlay`.
  - MP3-only: no lossless files exist, so the show goes lossy and the track's `VBR MP3` or `MP3` file is chosen. No sample-rate rule applies to MP3.
- **Format name `320Kbps MP3`:** not in any list (`BaseTape`, `GDTrack`, `LOSSY_FORMATS`). The same holds for `64Kbps MP3` and "MP3 ZIP" styles. Those files never become files or tracks on either player, with or without the early return. If the 69 includes tapes whose only MP3 label is `320Kbps MP3`, they still will not play. This is a detail the rulings leave open. The brief's "MP3 / VBR MP3 / 320Kbps MP3 style names" is wrong for 320Kbps, which I mean literally.
- The jack and Sonos then lose none of the shape for an original `MP3`: Sonos `MIME_TYPES` maps `.mp3` to `audio/mpeg` (`:327`).

## 4. Do MP3-only tapes get this far?

- The scrape has no format filter. `IATapeDownloader.parms["fields"]` (`:842-859`) has no filter clause. `_get_piece` (`:1047-1083`) queries `find_clause AND date:[..]`. `artists.find_clause` (`artists.py:192`) holds creator and mediatype terms only. `artists.reason` (`:219`) does not look at formats either.
- `contains_sound` (`:715`) is true when the scraped `format` list meets `_playable_formats`. That includes `MP3` and `VBR MP3`.
- `facts()` (`:2223`) marks a tape unplayable only when its metadata is cached and it has no sound formats. `rank_gd_tapes` then puts unplayable tapes last (`showdata.py:159-181`).
- Cached MP3-only tapes get a tiny rank effect from `min(20, len(tracks))/400` and `title_fraction` (`:2237`) once tracks exist. That is negligible.
- `resort_tape_date` (`:1967`) loads the first three tapes' tracks. `best_tape` takes the first (`:2006-2017`).
- A sole or top-ranked MP3-only tape therefore reaches play. With the early return, it fails at `GD.py:176`, and `_remove_from_archive` is set. In the new screen the `tape_dates` list is used (`ui/app.py:693`, `_pick` `:715`), not `resort_tape_date`. A retry may pick the same tape, because `_pick` ignores that flag.
- The legacy `livemusic.select_tape` (`:243`) returns early on a removed tape.

## 5. Tests and fixtures

**Tests that pin track building.** All of them use synthetic file lists through `test/test_sonos.py`'s `make_tape` (`:617-638`). It builds a real `GDTape` in `tmp_path`, writes `{"files": files, "created": 0}` to `meta_path`, and calls `get_metadata()`. Items from the 600-820 range of that file:
- `:660 test_show_urls__all_flac_goes_lossless_with_one_header_read`: three tracks from `track_files` (Flac original plus derived VBR MP3, `PLAY_LOSSLESS` False). It asserts the track and url lists.
- `:680 ... mixed_labels_read_one_header_each_and_pass`, `:687 ... second_failing_sends_the_whole_show_as_mp3`: derived-only and mixed-label tracks.
- `:694 ... one_track_lacking_lossless_sends_mp3`: `label=None` makes a derived-only track.
- `:702 ... stream_only_uses_mp3_though_the_saved_list_has_lossless`: stream_only.
- `:728 ... lossless_from_the_track_files_when_play_lossless_is_on`: original Shorten + derived Flac + derived VBR MP3, `lossless_on=True`. It would see the original Shorten join the track under a naive fix, though its assertion (urls are `t1.flac`, `t2.flac`) would still pass.
- `:741 ... lossless_only_track_is_left_out_of_an_mp3_show`: `[t.original for t in tracks] == ["t1.flac"]`.
- `:750 ... playlist_order_follows_the_tracks`: tracks keep file order (`["b.flac","a.flac"]`).
- `:757 test_shorten_never_sent`: asserts `"Shorten" in files` for a derived Shorten file. `:767 ... only_shorten_has_nothing_to_play`: asserts `len(tape.tracks()) == 1` and `NothingToPlay`.
- `:774 ... mp3_beats_ogg_and_vbr_beats_mp3`: derived formats only.
- `:782`, `:792`: break insertion and skipping.
- `:800 ... every_track_a_file_address_has_nothing_to_play`, `:811 ... no_tracks_has_nothing_to_play`: `make_tape([])` is a no-track tape.
- `:79-130` use fake tracks and tapes (`FakeTape`, `FakeTrack`, `legacy_extract_urls`), not the real builder. They pin `GD.extract_urls`.
- `test/test_sonos_length.py:41 test_add_file__keeps_length_only_when_the_entry_has_it` pins that `length` is kept only when present. `:15-23 mp3_show` builds three derived-only MP3 tracks with an optional length. `:131-169` read the saved list.
- `test/test_fix_pack.py:575-580 fp_break_tape` asserts `FP_FULL == ("Alpha","Bravo","Set Break","Charlie","Delta","Echo")` after `insert_breaks`.
- `test/test_best_tape.py:34-35 make_tape` builds a `GDTape` from an id record with dbpath "/nonexistent". It is used for ranking and venue, not for tracks (`:203` stubs `get_metadata`).
- `test/test_archivary.py` (`:14-73`, `:148-154`, `:187-193`) are live-archive tests that depend on the machine's data, `$HOME` caches and the network. Local, Bob Dylan, GratefulDead 1982-11-25, `len(tracks) > 10`. They are not fixture-based.
- Nothing pins the original-without-`original` case. Derived-only fixtures dominate.

**Cached item-metadata fixtures: none exist in the repo.** No file under `test/` or `timemachine/` holds a `"source": "original"` item page except these synthetic builders. The only fixtures are id records, in `test/fixtures/best_tape/`:
- `gd1977-05-08.json`: Dead scrape records, including `gd1977-05-08.111493.mtx.seamons.sbeok.flac16`.
- `gizz-table.json`: Gizz scrape records, e.g. `kglw2024-09-01.SBD`.
- `titles.json`.

No `~/.timemachine*` cache exists on this machine. So the fixtures needed for ruling 6's equality proof for a Dead SBD and a Gizz item, and for the two MP3-only pages from ruling 8, must be fetched or written.

**"Phish-shaped" caveat:** Phish runs on `PhishinTape`, which has its own `get_metadata` (`:1317`). It never calls `append_track`, so any equality check on it holds trivially. If the owner means an archive.org Phish item, it would be an etree-shaped item like the others. This is a detail to settle.

**How to prove "before equals after":** the repo's pattern is `legacy_extract_urls` in `test/test_sonos.py:20-37`, a copy of the old code inside the test. The same can be done for `append_track`. Alternatively, record golden track lists on the stable code and check them in, as `test/fixtures/make_ui_engine_golden.py` and `ui_engine_golden.npz.xz` do. Include a track-list snapshot that holds `(original, title, track, [(format, name, size, length, url)])` per track.

**Helpers to reuse for `test/test_artists_fixes.py`:**
- `from .test_sonos import make_tape, set_data, track_files, derived, ID, BASE, names, Headers, World` (pattern at `test/test_sonos_length.py:11-12`).
  - `make_tape(files, lossless_on=False, stream_only=False, own_meta_path=True, identifier=ID)` monkeypatches `config.optd`.
  - `track_files(stem, label="Flac", lossy=("VBR MP3",))` makes a Flac original plus derived files.
  - `track_files(stem, label=None)` makes derived-only files.
  - `derived(stem, fmt, original)` builds one derived entry.
  - The module-scoped `set_data` fixture is `GDSetBreaks(["GratefulDead"])`.
- Original MP3 entries need to be built by hand: `{"name":"t1.mp3","source":"original","format":"VBR MP3"|"MP3","size":"100","title":"..","track":"1","length":"29.05"}`.
- Use `Headers()` with `sonos.show_urls(tape, Headers())` to check Sonos without a network. Use `GD.extract_urls(tape)` for the jack.
- `test/test_best_tape.py` has `load(name)`, `make_tape(record, set_data, collection)` and `real_date(file, collection, date, set_data)` for id-record fixtures. It sets `config.optd` through an autouse fixture (`:24-26`).
- For a failure on empty tracks: `sonos.NothingToPlay`, `make_tape([])` (`:811`).

## Traps and open points

Behaviour level:
1. **Group (b) above:** a FLAC/SHN item that also holds lossy original files would get extra tracks under a plain removal. Ruling 6 says "same tracks" for such tapes, but it cannot be proven by fixtures alone. A tape-level guard is needed (see item 2).
2. **`PLAY_LOSSLESS=True`:** a plain removal changes jack playback to the original FLAC, as explained in item 2. Admit only formats in `_lossy_formats`.
3. **`320Kbps MP3` and `64Kbps MP3` originals** are not in any list and will not play. Decide whether that matters for the "69 recordings" count.

Detail level:
4. **Progressive title and track dicts.** For derived-first lists, titles come from the derived file's own `title`. Add a test for derived-first vs original-first order. A fix that does a pre-pass over the files would make both orders equal and would also fix the progressive filling, but it changes titles on tapes that have derived files before originals today. That is out of ruling 6's "same tracks" claim, so a pre-pass should be limited to the new originals.
5. **`track` strings like "2/12"** become None via `int()`. `reorder_tracks` then keeps file order. This applies to the Cletus item.
6. **Cache mutation:** admitted originals will now have `title` and `track` written back into the cache page, like derived ones do today. Harmless, but a golden comparison of the cached JSON files would differ.
7. **`.m4a` files labelled MP3** work on the jack but are queued by address on Sonos.
8. **`GDPlayer.create_playlist`** raises IndexError on an empty list after setting `_remove_from_archive`. The ruling does not ask to change it. The new Couldn't play work (ruling 7) depends on this path, since an unplayable tape still lands there.
9. **WebFetch worked** (archive.org metadata and advancedsearch), but it returns a model summary, not raw JSON, so the file counts and key names are second-hand. The scrape endpoint `services/search/v1/scrape` returned HTTP 400 through the tool, so I used advancedsearch to find items. For ruling 8 the build should save the real pages with its own network call. `https://archive.org/metadata/gd1977-05-08.sbd.miller.97065.sbeok.flac16` returned `{}`, so that identifier is not a valid item (I guessed it from `test/ui_samples.py:125`).
10. **Candidates for ruling 8:** `wsp2014-10-05.dpa4023.mp3v0` (the 2014-10-05 item exists, confirmed), and `Work2003-12-12.aud.mp3` for original format `MP3`. `cb2006-09-30.CletusBaltimore` is a useful odd case (`.m4a`, "2/12" tracks).

## Files for the build

- `/Users/drayensor/dev/gizzstream/timemachine/Archivary.py`: `append_track` `:2375`, `get_metadata` `:2298`, `GDTrack` `:2518`, `BaseTape` `:684`, `facts` `:2223`, `resort_tape_date` `:1967`.
- `/Users/drayensor/dev/gizzstream/timemachine/GD.py`: `extract_urls` `:90`, `create_playlist` `:171`.
- `/Users/drayensor/dev/gizzstream/timemachine/sonos.py`: `show_urls` `:278`, `_lossless_files_of` `:233`, formats `:26-28`.
- `/Users/drayensor/dev/gizzstream/timemachine/ui/app.py:670` (`execute`), `:688` (`_do_play`); `/Users/drayensor/dev/gizzstream/timemachine/ui/states.py:529` and `:834`.
- `/Users/drayensor/dev/gizzstream/test/test_sonos.py:595-820` (builders and the pinned tests), `/Users/drayensor/dev/gizzstream/test/test_sonos_length.py`, `/Users/drayensor/dev/gizzstream/test/fixtures/best_tape/`.
