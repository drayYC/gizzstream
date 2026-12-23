## Brief claims checked

Scope: Tape objects, Stream-only tapes, Missing titles. Paths below are under `/Users/drayensor/dev/gizzstream/`. Nothing was run.

| Claim | Verdict |
|---|---|
| `GDTape(dbpath, raw_json, set_data, collection_list)` at `Archivary.py:2309` | holds (class at :2309, `__init__` at :2312) |
| Built from the archive.org id record; raw record not kept on the tape | holds (:2317-2349 copies fields only) |
| `PhishinTape` at :1355, likewise | holds (`__init__` at :1358; it takes three arguments, no `collection_list`) |
| `get_metadata` reads the page from `meta_path` when cached, else the network, and caches it | holds (GD :2438-2453, :2498; Phish :1395-1413, :1429-1430) |
| Plain `open("w")` in `write_metadata` (:2509), so a power cut can leave a broken cache | holds (:2510-2511). Phish and Local do not use `write_metadata`; they have their own plain writes (:1430, :1618, :1762) |
| `GDTape.stream_only()` true when `stream_only` is in the collections | holds (:2354-2355) |
| Dead soundboards are stream-only at the band's request; audience tapes may be downloaded (help URL) | holds (fetched https://help.archive.org/help/the-grateful-dead-collection/ today) |
| "This repo is public" | not checked (outside the files) |
| `orig_titles`/`orig_tracknums` filled in the same loop (:2468-2487) that calls `append_track` | holds (loop :2468-2488) |
| `append_track` at :2514 | holds |
| A converted file listed before its original finds neither, so title is None and later "" | holds, with two qualifiers. It applies only when the converted file has no usable title of its own (:2528). The `track` number is overwritten with None even when the converted file has its own (:2530). |
| `_do_play` `ui/app.py:699`, `_pick` `:726` (relevant to item 5) | holds |

## 1. Building a tape on its own

**`BaseTape.__init__(dbpath, raw_json, set_data=None)`** (:741-759) reads `config.optd["PLAY_LOSSLESS"]`, so `config.optd` must be loaded. `raw_json` is unused there.

**`GDTape.__init__`** (:2312-2352)
- `dbpath`: root of the page cache. `meta_path = dbpath/<year>/<month>/<identifier>.json` (:2338-2339). The month is not zero padded. The app passes `config.DB_PATH` (`config.py:14`, `ui/app.py:1211-1214`), which is `timemachine/metadata`, inside the repo folder.
- `raw_json` keys:
  - Required: `identifier` (:2325), `addeddate` as a string (:2327-2329), `date` as a string or list (:2330-2332), `collection` (:2335, :2355).
  - Optional: `format` (absent means `self.format=None`, handled at :2390), `avg_rating`, `num_reviews`, `downloads`, `num_favorites`, `source`, `venue`, `coverage`, `title` (:2342-2349).
- `set_data`: a `GDSetBreaks` instance (:2762), not a date record. `.get_date(artist, date)` is called (:2337). `GDSetBreaks(collection_list)` reads `metadata/set_breaks.csv`.
- `collection_list`: decides `artist` (:2333-2336). With one element, `artist = colls[0]`. With more, it is the earliest chosen name found in the tape's collections. So `collection_list=[stored_artist]` reproduces the artist.
- Derived: `url_metadata`, `url_details`, `kind` (:2350), `place=""` (:2351, later set by `date_order` :2034-2041).

**`PhishinTape.__init__`** (:1358-1377)
- Reads `date`, `id` (required, :1364), `duration`, `incomplete`, `sbd`, `venue_name`, `venue_location` (:1360-1363). `identifier = "phishin_<id>"`, artist `Phish`, collection `["Phish"]`.
- `set_data` is discarded (`self.set_data=None`, :1365).
- API key: `~/.phishinkey`, else a default hardcoded in the source (:1372-1375). It is needed only for the network fetch.
- The stored record shape is at :831-839. Its `identifier` is the integer id, which the tape overrides.

**The raw record is not on the tape.** It lives in the id files `dbpath/<collection>_ids/ids_<period>.json` (year for `etree`/`georgeblood`, else decade, :115). `dbpath/Phish_ids` holds the Phish ones. For performer entries, `artists.kept` (`artists.py:249-265`) adds the entry id to `collection`. Records are filtered at store time (:1029) and again at load (:2164).

Attributes on the tape are not a faithful substitute. `addeddate` becomes a datetime, `date` is truncated, scrape text is capped at 200 characters and `raw_json` keys are renamed.

**To rebuild without the archive:** the id record, artist (hence `collection_list`), a `GDSetBreaks`, `dbpath` or an overridden `meta_path`, and the item page. Set breaks are not stored anywhere: `insert_breaks` recomputes them from `set_breaks.csv`, the artist, the date and the titles (:2566-2602). The venue line comes from set data, else `tape.place`, else the cached page (:2543-2550). A rebuilt tape has `place=""`, so it may show a different venue than the listed one unless the line is stored.

**Other tape types**
- `LocalTape(dbpath, meta_dict, set_data)` (:1544-1557): `identifier` is a directory path, `meta_path=<dir>/metadata.json`, track URLs are `file://`, `stream_only` False. No `kind` and no `facts`. It depends on the folder or USB stick being present, and a "copy" would be a local file copy.
- `PlexTape(dbpath, album, plex, collection)` (:1902-1918): needs a live album object and server. Track URLs carry an access token (:1964) and Sonos refuses it (`sonos.py:285-286`). It cannot be rebuilt offline.
- The brief does not say whether Local or Plex shows can be favorites. This is an open question.

## 2. get_metadata and friends

**`tracks()`** (:778-780) calls `get_metadata()` and returns `_tracks`.

**GD `get_metadata(only_if_cached)`** (:2432-2507)
- Returns at once if `meta_loaded`.
- `only_if_cached` checks existence only (:2435). A file that exists but is broken falls through to **a network call**.
- A cached file that is missing or does not parse leads to `requests.get(url_metadata)` with **no timeout** (:2441).
  - A connection error propagates raw.
  - A non-200 raises `Exception("Download", ...)` (:2445).
  - A JSON error returns None with `meta_loaded` False and `tracks()==[]`.
- A page with no `files` key sets `_remove_from_archive`, returns, and is not rewritten (:2458-2461). If it was cached that way, it is never refetched.
- A file entry without `source` or `format` raises KeyError (:2483-2485).
- Every successful load, including from cache, **rewrites** `meta_path` with the mutated page (:2498). A write failure (card full) raises after the tracks are built but before `meta_loaded` and the set breaks.
- `meta_loaded` is set True at :2512, before title cleanup and `insert_breaks` (:2500-2506). A second thread reading the same tape object can see an unfinished list. `_tracks` is also reset at :2437.

**Phish `get_metadata`** (:1389-1437): the same pattern, `requests.get` with headers and no timeout (:1400; `parms` is built but not sent). It writes the cache at :1430 after building the tracks. A page missing `total_pages` or `data` raises KeyError.

**`remove_from_archive`** (:2409-2410) only sets a flag. It deletes nothing. `resort_tape_date` filters on it (:2057) and ranking puts it last (:2363-2364, :2381). PhishinTape has no such method. `GD.py:174-176` also sets the flag on an empty list, then indexes `urls[0]`.

**Where a missing or broken page bites outside playing**
- `facts()` calls `get_metadata(only_if_cached=True)` (:2362) during `date_order` at archive load. With a broken page and no network, the exception is caught per date (:2029-2033) and that date stays **unsorted**, so "best tape" and `shownum` order change.
- `venue()` (:2547) can raise the same way when there is no set data and no `place`.
- `_do_play` calls `tracks()` and `venue()` **while holding `archive_lock`** (`ui/app.py:703-709`). A hanging fetch there blocks every other lock user. This matters for rulings 8, 9 and 7.
- `sonos._saved_files` and `_lengths_of` also read `meta_path` (`sonos.py:220-230`, :403-417).

**Seam:** `meta_path` is a plain instance attribute and can be pointed at a favorite's own page. Because of the rewrite at :2498, that stored copy would then be rewritten non-atomically on each load.

## 3. The title bug

**Mechanism**
1. The single loop (:2468-2488) records an original into `orig_titles[name]` (title, or the name when missing or "unknown", :2472-2474) and `orig_tracknums[name]` only when it reaches that original. Then it calls `append_track` for any playable format.
2. A derived file listed first goes to `append_track` with `orig = tdict["original"]` (:2527). `tdict.get("title","unknown")=="unknown"`, so `tdict["title"] = orig_titles.get(orig)`, which is None (:2528-2529). `tdict["track"] = orig_tracks.get(orig)`, also None (:2530). `GDTrack` is created with these.
3. When the original arrives, `append_track` matches `t.original` and calls only `add_file` (:2532-2535), so title and number are never revisited.
4. At :2501-2502 the None title becomes "".

**A second half of the bug that the brief does not mention (verified by reading, not run).** `append_track` mutates the page dicts, and `write_metadata` caches them. An affected box therefore has `"title": null` on those derived files in its cached page. On reload, `tdict.get("title","unknown")` returns **None, not "unknown"**, so the :2528 condition is False and the title stays None even after a two-pass fix. The fix must treat None like a missing title, or existing caches keep the blank title. `track` recovers because it is always overwritten. A test should load from a page written by the old code. A favorite that stores a copy of the cached page would carry these nulls.

**What a two-pass version must keep the same**
- Append order: page list order (:2468), with the same format filter including the `stream_only` lossy-only rule (:2481).
- `admit_original` as computed at :2465-2467, the `original`-key rule (:2517) and the `_78` skip (:2520).
- Grouping of formats by `original` (:2531-2535). Within a track, files are sorted by `_playable_formats` (:2697).
- The track takes its title and number from the first file appended. A derived file's own title still wins over the original's (:2528). So a derived title that differs from its original's would still be order dependent.
- `reorder_tracks(orig_tracknums)` after the loop (:2412-2430), then the title regexes (:2504-2505), then `insert_breaks` (:2506).
- KeyError propagation (:2483-2485). Exceptions from originals in the title step are logged and swallowed (:2478-2480).

**Behavior that will change for copy-first tapes (inferred)**
- Today their numbers are all None, which counts as -1 and "already sorted", so there is no reorder (:2414-2416). With numbers filled in, `reorder_tracks` may now reorder them. It can also drop tracks whose first file stem matches no numbered original (:2421-2428).
- A copy-first tape whose derived files have their own titles "works today" for titles but has no numbers, so it could be reordered. Check this against "order unchanged for tapes that work today".
- Titles feed `title_fraction` (:2370-2371, :2397-2407) and set-break matching (:2569-2591), so ranking and break positions can change for those tapes.

**Existing tests**
- `test/test_artists_fixes.py:1006-1019` pins titles only in original-first order.
- :1043-1057 does the same for FLAC.
- `golden-tracks.json` (:1022-1028) is the no-change proof for FLAC and Shorten fixtures.
- MP3 fixtures: `meta-2017-10-29-ParkTheatre...` and `meta-Live_at_The_Bell_House...`.

**Open finding 43** is recorded at `plans/artists-fixes/AMENDMENTS.md:95`. It reads:

> 43. 2.4, R8 (Phase 6 engineer, code-review finding 7). A derived file listed before its original starts the track with no title (the BELL and PARK fixtures' derived files carry none). `append_track` is unchanged from base, so this is not a regression and stays out of this build; `..._either_listing_order` pins the title in original-first order only. Listed under Open findings. No release line.

It is also at `plans/artists-fixes/REPORT.md:23-24`, under `## Open findings`:

> - If archive.org lists a converted copy before its original, the track starts with no title. It was so before this build, so it was left alone (43).

## 4. Track objects

**`GDTrack`** (:2659-2697)
- Fields: `track` (int or None), `original` (file name), `title`, `files`, `parent_id`.
- Each file dict holds `name`, `format`, `size` (int bytes; KeyError if absent, :2691), `source`, `path`, `length` when given, and `url`.
- URL: `https://archive.org/download/<identifier>/<name>`, **not percent-encoded** (:2693). Sonos encodes it later (`sonos.py:166-174`). A downloader using `requests` must encode names with `#`, `?` and similar (inferred).
- `name` is untrusted archive text and could contain `/` or `..`. That matters for on-card file names.

**Which file the jack uses:** `GD.extract_urls(tape)` (`GD.py:90-118`) takes the preferred format (`_playable_formats[0]`, Ogg when `PLAY_LOSSLESS` is off) else the first playable. With `PLAY_LOSSLESS` on, the preferred format is FLAC, so the copier cannot simply reuse this call if copies are never FLAC.

**Set-break tracks** (:2604-2656)
- `url="file://<.../timemachine/metadata>/silence600.ogg"`, or `silence0.ogg` for an encore.
- Title `Set Break`, `Encore Break` or `Location Break`; `original` is the silence file name; `track=-1`; `size=1`; `parent_id=""`; no `length`.

**PhishinTrack** (:1440-1476)
- One file: `name` is the **song title, not a file name**, `format="MP3"`, `size` is the **duration, not bytes**, `url` is the `mp3` field. No `length` key.
- The address's last segment is the file name that ruling 10 and the Sonos queue lookup need, not `d["name"]`.
- Break tracks have no `size`, and their URL is `file://`.

**Local and Plex:** LocalTrack files have no size or length (:1784-1803). PlexTrack has `size=1` (:1957).

**Sizes and lengths from the item page**
- `files[].size` is a string of bytes. `files[].length` is `"MM:SS"` or decimal seconds (`sonos._length_text` :374-400 parses both).
- It is on the track for archive.org tapes, so the server's length can be checked against it. Whether archive.org's `size` always equals `Content-Length` is unverified.
- Phish gives no byte size, so only the server header works there.

**Size estimate** (one fixture pair, `meta-gd1977-05-08.sbd.cube.87486.flac16.json:133-163`): a 361 s track is 3,867,744 B as Ogg and 8,319,488 B as VBR MP3, about 10.7 and 23 KB/s. For 2.5 h that is roughly 100 MB Ogg or 210 MB MP3. This is extrapolation; REPORT item 6 needs a computed pass over the fixtures.

## 5. Stream-only, ranking, best tape, identity

**Order**
- `date_order` (:2022-2042) sorts each date with `rank_gd_tapes` (:2261-2269), which calls `showdata.rank` (`showdata.py:159-181`). The order is: playable tapes, with lower tiers promoted by the override, then SBD/matrix, then FM, audience/unknown and webcast, with unplayable tapes last. The sort key is at :148-156.
- `facts()` adds `FAVORED_TAPER` points, and title and track-count points only when the page is cached (:2369-2371). The order can therefore differ between boxes and between boots. `resort_tape_date` (:2048-2058) loads the first three tapes and re-ranks, but nothing in `ui/app.py` or `ui/adapters.py` calls it (`adapters.py:237` uses `resort=False`).
- `georgeblood` is not sorted (:2017-2018). Phish is not sorted (:1275).
- With several archives, `sort_across_collection` (:469-484, :497-499) interleaves by chosen collection. It can list a tape twice if it is in two chosen collections.

**Best non-stream-only tape of one band and date (seam):** walk `archive.tape_dates[iso]` in order and take the first with `t.artist == band and not t.stream_only()`. A tape can rank as playable yet yield no tracks (the 64Kbps-only case, and unloaded pages), so the result needs a `tracks()` check.

**Audience recording:** `tape.kind == showdata.AUD` (`showdata.classify(identifier, source_text, stream_only)`, :96-127, set at `Archivary.py:2350`). A matrix is not AUD. `ui/app.py:708` uses `getattr(tape, "kind", None) or classify(...)` for types without `kind`.

**Identity fields**
- `identifier`: unique per item. Phish is `phishin_<id>`.
- `artist`: the band key. It depends on the chosen collection list.
- `collection`: a list from the record.
- `date`: a `YYYY-MM-DD` string. Local dates come from a regex `\d\d\d\d.\d\d.\d\d` (:1192), so they may not be ISO.
- Do not hold object references across a refresh: `reload_from_disk` and `load_archive` build new tape objects (:2081, :2219).

**`shownum`:** the artist's index in `dict.fromkeys(t.artist for t in tape_dates[date])`, in tape order (`adapters.py:44`, :75-79; `app.py:706`, :719). It is not stable across band choices, so it should not be a stored key. `_pick` (`app.py:726-733`) with no row takes the first tape of that artist when a date has several artists, else `tapes[shownum % len(tapes)]`. That is the "tape Select would play".

## Risks and open questions

**Verified by reading**
1. Cached `"title": null` survives a naive two-pass fix (item 3).
2. No `get_metadata` fetch has a timeout, and `_do_play` fetches under `archive_lock`.
3. `only_if_cached=True` still goes to the network on a broken page, including during archive load.
4. Every successful load rewrites `meta_path` non-atomically.
5. `meta_loaded` turns True before the list is finished, so a copier thread sharing a tape object with the player is unsafe.
6. The page cache is inside the repo folder, while ruling 8 puts favorites outside it.
7. Phish has no byte sizes, and `files[0]["name"]` is not a file name.

**Inferred, not verified**
- Archive download URLs need encoding for the copier.
- The reorder, ranking and break changes on copy-first tapes.
- How many real tapes have copy-first pages with `null` cached.

**Not verified externally**
- Whether phish.in's `/api/v1` still answers. The code uses it (:823, :1371) and one web search found nothing either way. It affects whether a Phish favorite can be built without a cached page.
- Whether archive.org refuses downloads of `stream_only` files. The help page states the policy, but no file request was tried.

**Open for the orchestrator**
- Can Local or Plex shows be favorites?
- What happens for Phish size checks and size estimates?
- With `PLAY_LOSSLESS` on, the copier needs its own lossy pick.
- A stream-only favorite needs a second record and page (the offline tape) stored beside the chosen one.
