## Brief claims checked

Read at main fc826bd. Short names below: `GD.py`, `sonos.py`, `Archivary.py` = `/Users/drayensor/dev/gizzstream/timemachine/<name>`; `server.py`, `router.py` = `/Users/drayensor/dev/gizzstream/timemachine/wifi/web/<name>`; `app.py`, `adapters.py` = `/Users/drayensor/dev/gizzstream/timemachine/ui/<name>`.

**Jack**
- `GDPlayer.create_playlist` at `GD.py:171` loads one URL per track from `extract_urls` at `GD.py:90`: holds.
- First playable format, Ogg or MP3: holds. Ogg Vorbis wins over VBR MP3, then MP3 (`Archivary.py:2668-2670`, `:2697`, `GD.py:105-117`).
- `PLAY_LOSSLESS` is off: holds as the default (`timemachine/config.py:75`). It also appears at `config.py:183`; I did not check whether that lets an options file turn it on.
- Playlist fixed when the show loads: holds (`GD.py:159-182`).
- Set breaks are `file://` silence tracks: holds (`Archivary.py:2695`; Phish.in `:1475`).

**Sonos**
- `show_urls` at `sonos.py:278`: holds.
- FLAC when every track has it and the headers pass, else MP3/Ogg: holds, with two additions. A `stream_only` tape never gets FLAC (`:295`), and one header per FLAC label is probed, not every file (`:297-300`). The lossy order is **"VBR MP3", "MP3", "Ogg Vorbis"** (`:27`), so Sonos prefers MP3 and the jack prefers Ogg.
- Tracks with no web address are left out: holds (`:288-292`).
- Place found by file name, `_queued_name` / `_judge` at `:752`: holds (`_queued_name` `:321`, `_judge` `:752`).
- MIME type and song length from the address: holds, but differently. MIME comes from the file-name extension (`:330`). Length is looked up by the **whole encoded URL**, not the file name (`:403-417`, `:791`).
- `encode_url` encodes only archive.org addresses: holds (`:172`).

**An HTTP server exists**
- `server.py` for the Wi-Fi pages: holds. No byte-range support: holds. It also has no HEAD and sends whole `bytes` bodies only.
- `server_bind` avoids a host-name lookup: holds (`server.py:32-36`).

**Stream-only and Missing titles (only the parts I saw)**
- `GDTape.stream_only()`: holds (`Archivary.py:2354`).
- `orig_titles` loop and `append_track` at `:2514`: holds (loop at `:2468-2488`).

## 1. The jack

- **URL choice.** `extract_urls(tape)` calls `tape.get_metadata()`, then takes per track the file of `_playable_formats[0]`, else the first playable one, else `None` (`GD.py:90-118`). The result is positional, one entry per `tape.tracks()`.
- **Load.** `insert_tape` (`:159`) calls `create_playlist` (`:171-182`): `playlist_clear`, `loadfile urls[0]`, `append` the rest, `playlist_pos = 0`, pause, then log the playlist. An empty list sets `_remove_from_archive` and then raises `IndexError` on `urls[0]`. A `None` entry goes straight to mpv.
- **URL source.** A GD track's URL is built in `GDTrack.add_file` (`Archivary.py:2688-2697`) as `https://archive.org/download/<identifier>/<name>`, unencoded. The file dict keeps `name`, `format`, `size` (int), `source`, `path`, `length`, which is useful to a copier.
- **Set breaks.** `insert_breaks` (`Archivary.py:2604-2656`) adds tracks with `url = file://<metadata dir>/silence*.ogg`.
- **Redirects.** Nothing in `GD.py` handles them. The `/download/` address is handed to mpv as it is. That mpv/ffmpeg follows archive.org's redirect is my inference.
- **Phish.in differs** (`Archivary.py:1454-1476`): `url` is the `mp3` field, `name` is the track **title** (not a file name), `size` is the duration rather than bytes, and there is no `length`.
- **Seam for a local path.** `GDPlayer.extract_urls` (`GD.py:168-169`), or the list at `create_playlist` `:173`. Replacing entries by index there leaves `tape.tracks()`, numbers and titles alone. Changing `track.files[...]['url']` instead would also affect Sonos, where `_is_web` drops any non-http URL (`sonos.py:212`, `:288`).
- Set breaks already give mpv a `file://` address. For saved files a plain absolute path is probably safer than `file://`, because I believe mpv percent-decodes `file://` URLs. That is from memory and not verified.
- **Callers.** `livemusic.py`, `m78rpm.py` (classic) and `adapters.py:291` call `insert_tape`; `controls.py:1130-1132` and `adapters.py:333` use `len(player.playlist)`. A change inside `GD.py` also reaches the classic screen.

## 2. Sonos load

**Sequence.** `insert_tape` (`sonos.py:822-854`) unwraps `_TapeView`, calls `show_urls`, builds `_Show`, then `_send_load` under `_lock`. A `NothingToPlay` passes through; any other error becomes `RuntimeError`.

**`show_urls` (`:278-307`).**
- Refuses `PlexTape`.
- `tape.tracks()` can call `get_metadata`.
- Lossy files are the track files with an http(s) URL.
- Lossless files come from the track files plus the saved list at `tape.meta_path` (`_saved_files` `:220`, `_lossless_files_of` `:233-253`).
- Returns `(tracks, [encode_url(u)])`.

**Header check.** It runs only when the tape is not stream-only and every playable track has a lossless URL. `fetch_header` (`:177`) does `requests.get` with `Range: bytes=0-511`, `stream=True`, accepts 200 or 206, and follows redirects (requests' default for GET). `_headers_pass` (`:256-275`) runs the probes in daemon threads with `HEADER_SECONDS = 6.0` overall (`:30`), and `flac_ok` (`:202`) checks rate and bits. A failure is silent to the user: the show goes out as MP3 with **archive.org** URLs.

**Room calls** (`_send_load`, `:768-801`): `group.coordinator`, `stop`, `clear_queue`, one `add_to_queue` per track (`ADD_TIMEOUT = 10`), `play_from_queue(0, start=False)`, `play_mode`. The others use `REQUEST_TIMEOUT = 5.0`, set as `soco.config` in `soco_discover` (`:47`).

**DIDL** (`:784-795`): `DidlMusicTrack(title, parent_id="0", item_id="1", creator/artist/album)` with `DidlResource(uri, protocol_info="http-get:*:<mime>:*", duration)`. None of it needs archive.org. An unknown extension falls back to `add_uri_to_queue`.

**Places that assume archive.org**

| Place | Effect on `http://<box>:<port>/.../<file name>` |
|---|---|
| `DOWNLOAD_PREFIX` `:31`; `encode_url` `:166-174` | The box URL is passed through unencoded, so it must be built already encoded (spaces, `#`, `?`). |
| `_lossless_files_of` `:247` | Lossless only; the copy is never FLAC. |
| `_lengths_of` `:403-417` | **Breaks.** Keys are `encode_url(track url)` and `DOWNLOAD_PREFIX+identifier+name`. A box URL matches neither, so there is no duration (0:00:00, no progress bar, per the comment at `:790`). `_fseek_behind` `:1174` uses the same lookup. |
| `GDTrack.add_file` (`Archivary.py:2693`) | The source of the track URLs. |

`_mime_type` (`:330`), `_is_web` (`:212`), `_queued_name` (`:321`) and `_file_name` (`:216`) work with a box URL that ends in the encoded file name.

**Seam.** `show_urls`' returned `urls` / `_Show.urls` (`:441-449`) is where addresses can be swapped. The lengths must then be keyed to match; each lossy file's `length` is on `track.files`.

## 3. Sonos while playing

- `_Show.names = [_queued_name(url)]` (`:448`). `_queued_name` drops the query, takes the last path segment and unquotes it. Host and encoding are ignored.
- `_judge` (`:752-766`): no URI means not taken. A name **not in** `show.names` means taken. Otherwise the slot is `playlist_position - 1` when the name there matches, else the first matching name.
- **Takeover** is therefore a file-name comparison only. It is used by `_look` (`:736`, skipped within 1 s of a command), `_verified` (`:1011`), `_settle` (`:918`) and `_fseek` (`:1133`, `:1145`). `_apply` (`:942`) leaves a taken room alone.
- **Reload** (`_reload_and_start`, `:803-812`) re-sends the **stored** `self._show` (same URLs) and does not run `show_urls` again. It runs when `_must_reload` is set (failed load `:843`; stop during a takeover `:1058`), on a takeover at Play (`:991`), or when Play is refused (`:1000-1005`). `_must_reload` clears on reload, on a successful load, or when a poll reads the show playing (`:955`). `_arm` (`:814`) only resets slot and flags; it compares nothing.
- **Same show from archive.org and later from the box.**
  - Each load replaces the queue and `_show` together, so the comparison is consistent with what was sent.
  - If both loads use the same names (lossy to lossy, same format), the player cannot tell them apart. A queue of archive.org URLs for these names judges as "this show" for a box load, and the reverse.
  - If the extensions differ (FLAC or MP3 from archive.org, Ogg from the box), a queue from the other source judges as taken.
  - A reload reuses the old source. If internet availability changed since the load, or the box file server has stopped, the URLs sent can be dead.
- **Speaker switch** (`app.py:807-858`) stops the old player, then calls `insert_tape(tape.source)` on a new one, so the source is chosen again. Tracks are mapped by title (`map_track`, `:832`). Jack-to-Sonos lists differ only by the set breaks.
- `adapters.lossless()` (`adapters.py:294-300`) reads `_show.urls` extensions; box Ogg/MP3 URLs correctly read as not FLAC.

## 4. Archive.org not answering

**Network calls during a load**

| Call | Where | Timeout | On failure today |
|---|---|---|---|
| `requests.get(url_metadata)` for GD | `Archivary.py:2441` | **none** | Raises. |
| Same for Phish.in | `Archivary.py:1400` | **none** | Raises. |
| Sonos FLAC header probes | `sonos.py:183` | 6 s overall | MP3 fallback. |
| mpv stream of the jack URLs | `GD.py:176-178` | mpv's own, not set here | Not reported by `create_playlist`. |

- **A broken cache file causes a network call even with `only_if_cached=True`**: the check at `Archivary.py:2435` tests existence only, so a bad JSON falls through to `requests.get`. Ranking (`facts`, `:2362`) and `venue()` (`:2547`) use that path. This matters for "plays with no internet even if the cached page is broken".
- **The cache is rewritten, non-atomically, on every first load of a tape object**, not only after a fetch (`:2498`, `:2511`). A power cut after an ordinary play can break it. A write failure (full card) raises out of the load.
- **The load holds `archive_lock` while it fetches metadata** (`app.py:703-709`). With no timeout, a black-holed connection can hold the lock for minutes on connect, or indefinitely on a stalled read.
- **App handling.** An exception in `play` posts `no_wifi` when `_offline(e)`, else `player_error` (`app.py:104-108`, `:681-684`). `sonos.insert_tape` wraps errors in `RuntimeError` (`:831`, `:853`), so a metadata connection failure during a Sonos load reads as `player_error`. In `_do_play`, `tape.tracks()` runs first, so usually the raw requests error arrives.
- **Jack offline with cached metadata (inference):** `adapter.play()` waits `PLAY_WAIT` for `core-idle` to be false (`adapters.py:302-316`), then reports a late load. mpv may skip failed entries and could reach a local set-break silence and "play" it.
- **Sonos offline with cached metadata (inference):** with no FLAC or a stream-only tape, `show_urls` makes **no network call at all**. The load succeeds with archive.org URLs, and failure shows only when the speaker tries to fetch. Existing errors therefore cannot serve as the detector; an explicit bounded probe is needed. The existing 6 s header limit is already above the brief's "about 5 s".
- **The probe tests the box's reach, not the speaker's.** This agrees with H3 (block on the box only). An `/etc/hosts` block normally fails fast (refused), so H2/H3 will not exercise the hang/timeout path.

**The box's address towards a room**
- SoCo objects carry `ip_address` (not re-checked here against the installed version). The coordinator from `_coordinator()` (`sonos.py:678`) is what takes the queue.
- A UDP socket `connect((room_ip, 1400))` followed by `getsockname()[0]` sends no packet. SoCo does the same in `get_listen_ip` in [events_base.py](https://raw.githubusercontent.com/SoCo/SoCo/master/soco/events_base.py): it honors `config.EVENT_LISTENER_IP` and returns `None` on `OSError`. SoCo's [play_local_files example](https://raw.githubusercontent.com/SoCo/SoCo/master/examples/play_local_files/play_local_files.py) uses the same trick against 8.8.8.8, which would fail on a LAN with no route out.
- The repo's `get_ip()` (used in `livemusic.py:1141`, `serve_options.py:756`) is not tied to a room; I did not read it.

## 5. The HTTP server

**Structure (`server.py`)**
- `_Server(ThreadingHTTPServer)` (`:21-48`): daemon request threads tracked in `live` so `stop()` can shut and join them; `server_bind` without the name lookup; `handle_error` silent.
- `_Handler(BaseHTTPRequestHandler)` (`:51-99`): `timeout = 10`, `protocol_version = "HTTP/1.0"`, `log_message` / `log_error` empty, `do_GET` / `do_POST` through `router.handle`, `_send` writes a whole body with `Cache-Control: no-store`.
- `PageServer` (`:102-139`): `start()` binds (raises `OSError`), reads back the port (port 0 works), serves in a daemon thread. `stop()` does shutdown, close, join, then shuts live sockets.
- Built by `make_server(machine, host, port)` (`timemachine/wifi/web/__init__.py:10`).

**Reusable for a second server:** the `server_bind` override, thread tracking with `stop()`, the silent logging and the start/stop shape. `_Server.__init__` takes a `router` argument, and the request thread name is fixed as `wifi-web-request`.

**Not reusable:** `Router` (it redirects every unknown path, `router.py:37-50`), `_Handler._send` (whole body), and `do_GET`. HEAD currently gets the stock 501.

**Socket timeout hazard.** `timeout = 10` also applies to writes, and Python's `sendall` timeout limits the [total duration of the call](https://docs.python.org/3/library/socket.html#socket.socket.sendall). Writing a whole file in one call would cut a slow or paused player off after 10 s. Stream in chunks, and expect a player to drop and resume with `Range`.

**What Sonos needs (outside sources)**
- [Streaming basics](https://docs.sonos.com/docs/streaming-basics): answer HEAD ("or listeners won't be able to seek" in some cases), honor `Range` with **206** (not 200), give **416** for an invalid range, and send an accurate `Content-Length` (needed for seeking). `Accept-Ranges: bytes` and HTTP/1.1 appear only in the examples.
- [Supported audio formats](https://docs.sonos.com/docs/supported-audio-formats): MP3 is `.mp3` with `audio/mp3`, `audio/mpeg3` or `audio/mpeg`, 16-48 kHz. Ogg Vorbis is `.ogg` with **`application/ogg`**, up to 48 kHz. VBR files need a Xing table of contents for scrubbing (page as summarized by the fetch tool).
- **Caveat:** these are the cloud content-service docs. I found nothing official for a LAN server with a UPnP queue.
- **Not confirmed:** whether Sonos accepts `audio/ogg` (the repo sends it, `sonos.py:327`; pinned by `test/test_ui_polish.py:450` and `:471`); whether an HTTP/1.0 reply or a missing keep-alive is acceptable; how the speaker reacts to 302 redirects. SoCo's example serves with `SimpleHTTPRequestHandler`, which as far as I know ignores `Range`, so ranges may not be needed for plain playback; not verified.

## Risks and open questions

**Verified from code or docs**
1. **Ogg to Sonos is mostly untrodden.** Sonos picks MP3 first today, so Ogg goes out only when a show has no MP3. The offline copy is the jack's choice (usually Ogg), sent as `audio/ogg` while Sonos documents `application/ogg`. H3 on the real room is the first real test. This also affects how ruling 8 ("same files the jack streams") interacts with Sonos.
2. Box URLs get no song length from `_lengths_of` without a change.
3. Metadata requests have no timeout and run under `archive_lock`.
4. A broken cache file defeats `only_if_cached` and goes to the network.
5. Phish.in tracks have the title as `name`, duration as `size`, and no `length`. "Original file name" must come from the URL. A length check against `size` would be wrong there.
6. **Title fix (belongs to the Archivary area).** `append_track` edits the dict inside `page_meta["files"]` (`:2528-2530`) and `write_metadata` then saves it. A page cached after the bug has `"title": null` on the derived file. On re-read, `tdict.get("title", "unknown") == "unknown"` is false, so the title stays `None`. A two-pass fix that only fills "unknown" would leave already-cached tapes blank.

**Inferred or open**
- Ruling 6 keeps files until no player has the show loaded, while ruling 10 serves only "finished files of favorites". The server's exact-match list has to cover a removed but still loaded show.
- "Unloaded" is undefined for Sonos: the room keeps its queue after the box moves on or restarts (band switch stops the player first, `app.py:801-805`), and box URLs die with the server.
- A server bound to one address serves only rooms reached through that interface. A later switch to a room on another subnet needs another address.
- For a Sonos load, lossless selection reads the cached page. With no page, only lossy URLs exist, which is harmless offline. Online, a favorite with cached metadata still streams as today.
- A favorite's offline path needs `get_metadata` to work from the favorite's own saved page, since every route calls it first (`GD.py:96`, `Archivary.py:778-780`). The seam is `meta_path` / `get_metadata`.
