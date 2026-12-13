# Discovery notes: SoCo 0.33.0 and Sonos/archive.org facts (area: SoCo library)

Scope: read-only. I did not run Python, and I did not contact any speaker or local device. I made no archive.org requests either, because WebFetch cannot show response headers.

SP means `/Users/drayensor/.venvs/gizzstream/lib/python3.13/site-packages/soco`. Line numbers are from the installed 0.33.0 source (`SP/__init__.py:20` `__version__ = "0.33.0"`).

Labels: **[V]** verified in source or an official doc. **[I]** inference. **[S]** only a real speaker can settle.

## Brief claims checked

| Claim | Result | Evidence |
|---|---|---|
| SoCo 0.33.0 is the current PyPI release | holds | PyPI JSON `info` reports 0.33.0 (https://pypi.org/pypi/soco/json). The release date was in the truncated part, so I did not read it. The newest dated release I could see was 0.30.15 on 2026-04-03. |
| Requires Python >= 3.6 | holds | `soco-0.33.0.dist-info/METADATA:28` |
| Imports on Python 3.13 | holds, import not run | The package is installed in the 3.13 venv. I could not run an import. |
| Has `discover`, `add_uri_to_queue`, `play_from_queue`, `clear_queue`, `next`, `previous`, `seek`, `get_current_track_info`, `get_current_transport_info`, `group`, `player_name` | holds | `discover` is exported at `SP/__init__.py:13`. In `SP/core.py` the others are at 2475, 790, 2593, 1006, 1018, 955, 2125, 2344, 1796 and 435. |
| (not in the brief) SoCo's dependencies | differs, worth noting | METADATA:32-36 lists `requests`, `xmltodict`, `ifaddr`, `appdirs` and `lxml`. `lxml` is a compiled dependency, so `pip install soco` on the Pi needs a wheel. `setup.py:43` already has `requests`. |
| Ruling 3: startup lookup, timeout about 10 s, never blocks indefinitely | holds with caveats | `discover(timeout=10)` returns `None` after about 10 s when nothing answers (details in item 1). Once a speaker answers, the follow-up topology calls are not bounded by `timeout`. Each can take up to 20 s (`SP/config.py:68`), so the "never blocks" promise needs a thread with a deadline or a lower `config.REQUEST_TIMEOUT`. |
| Ruling 3: "uses `SonosPlayer` on that room's group coordinator" | holds | `speaker.group.coordinator` (`SP/groups.py:87`). `group` can be `None` (`SP/core.py:1796-1806`), and the coordinator can change later (item 2). |
| Ruling 5: 48 kHz or less and 24-bit or less is "the Sonos S2 limit" | holds, with an S1 caveat | The Sonos support article says "mono or stereo audio files with sample rates up to 48kHz", FLAC and ALAC at 24-bit maximum, and 16-bit when played through an S1 Controller system (https://support.sonos.com/en-us/article/supported-audio-formats-for-sonos-music-library). An S1 household would drop 24-bit FLAC to 16-bit or fail. |
| Ruling 5: Ogg Vorbis, VBR MP3 and MP3 play | holds | The same article lists MP3, MP4, M4A, AAC/HE-AAC and OGG up to 320 kbps. It does not say Vorbis, VBR, or 88.2/96 kHz. `Shorten` is not listed, so never sending it is correct. |
| Ruling 5: "URLs are queued as archive.org gives them" | differs for batches | `add_multiple_to_queue` joins URIs with a single space (`SP/core.py:2556`). An unencoded space in a URL splits it into two URIs. `add_uri_to_queue` has no such problem (XML-escaped in the SOAP body). This holds only if the URLs are already percent-encoded. |
| Ruling 5: FLAC STREAMINFO readable from "the first few hundred bytes" | holds without an ID3 tag, differs with one | STREAMINFO needs only 22 bytes from offset 0 (item 5). A leading ID3v2 tag shifts the offset by its own size, which can be thousands of bytes. |
| Ruling 5: archive.org honours Range | unverified [S] | Item 5. |
| Ruling 7: poll about once a second, report a 0-based index, `None` when the last track finishes | holds, but the base differs | `get_current_track_info()["playlist_position"]` is a 1-based string from UPnP `Track` (`SP/core.py:2155`). `snapshot.py:205-214` subtracts 1 before calling `play_from_queue`. The 0-based index is `int(pos) - 1`. Nothing needs event subscriptions. |
| Ruling 8: "Stop then Play restarts the show from track 1" | differs from SoCo's own behaviour | SoCo `stop()` then `play()` resumes the current queue item, not track 1 [I]. The build must call `play_from_queue(0)` (or `seek(track=0)` then `play`). |
| Ruling 8: "each reaches the speaker within about 2 s" | differs from defaults | The default per-call timeout is 20 s (`SP/config.py:68`). See "Timeouts" in item 1. |
| Ruling 6: volume reads return the room's volume | holds | Use `speaker.volume` (`SP/core.py:1049-1063`). Do not use `group.volume` (`SP/groups.py:129-139`). Its getter calls `SnapshotGroupVolume` first, which is a write-like side effect. |

## 1. Discovery

**`discover`** (`SP/discovery.py:20-217`)
- Signature: `discover(timeout=5, include_invisible=False, interface_addr=None, household_id="Sonos", allow_network_scan=False, **network_scan_kwargs)`.
- Returns a `set` of `SoCo` objects, or **`None`** when nothing is found. Never an empty set from the multicast path [V]. `None` comes from the loop ending (the implicit end of the function, line 218), from no usable IPv4 interface (lines 108-110), or from every send failing (lines 140-142).
- `scan_network` also returns `None` on no hits (`SP/discovery.py:388-390`). `scan_network_by_household_id` can return an empty set (lines 437-443). Callers should treat `None` and `set()` the same.
- The timeout is the multicast wait only. It uses `select` in 0.1 s steps and a wall-clock check `time.time() - t0 > timeout` (lines 150-167). So "no speaker answers" takes about `timeout` seconds plus up to 0.1 s [V]. It uses `time.time()`, not a monotonic clock. A Pi without an RTC could see an NTP jump at boot, which is a minor risk [I].
- The M-SEARCH is sent 3 times per interface (lines 129-138) with `MX: 1`. A first reply normally arrives within about 1 s.
- On the first reply that contains `"Sonos"` in the datagram, `discover` calls `zone.visible_zones` or `zone.all_zones` (lines 198-203). That makes up to two HTTP calls: `GetHouseholdID` (`SP/core.py:491-494`) and `GetZoneGroupState` (`SP/zonegroupstate.py:225`).
  - Each uses `config.REQUEST_TIMEOUT` = 20 s, so a speaker that answers multicast and then stalls can hold `discover` for about 40 s [V from source, not tested].
  - `discover` does not catch exceptions here. `requests.exceptions.*`, `SoCoUPnPException` and `NotSupportedException` all propagate [V]. The build must wrap discovery in try/except.
- Only the first responder's household is used (`household_id="Sonos"` matches any household). Two households (for example split S1/S2) return only the first one that replied. `scan_network(multi_household=True)` or `scan_network_get_by_name` is the exhaustive route [V]. SoCo's own doc comment says the same (`SP/discovery.py:55-57` and `:301-305`).
- No interface address is a fast failure, not a wait. With no non-loopback, non-link-local IPv4 address (`_find_ipv4_addresses`, lines 661-686), `discover` returns `None` immediately [V].
  - The Trixie unit waits for `network-online.target` (`timemachine/bin/trixie/timemachine.service:15-16`). That target can fire before DHCP gives an IPv4 address, so a one-shot startup lookup can report "not found" for a speaker that exists [I].
  - A retry loop inside the 10 s budget fits the ruling.

**`by_name`** (`SP/discovery.py:256-278`)
- Calls `discover(allow_network_scan=..., **kw)`, so `by_name(name, timeout=10)` passes `timeout` through to `discover` [V]. Its default is 5 s, not the ruling's 10.
- Compares `device.player_name == name` over the set and returns the first match, or `None`. With duplicate room names the match is arbitrary, because set order is arbitrary [V].
- It only sees visible zones. Exact, case-sensitive string match.
- It calls `discover` every time. There is no cache.

**`any_soco`** (lines 220-253): reuses an existing visible instance from `SoCo._instances`, else `discover` and `devices.pop()`. It returns `None` when nothing is found. It is not useful here.

**`scan_network`** (lines 281-414)
- Defaults: `max_threads=256`, `scan_timeout=0.5` (per-IP TCP connect to port 1400), `min_netmask=24`, `multi_household=False`.
- It scans only private, non-loopback, non-link-local IPv4 networks, constrained to /24 or smaller. One /24 is 254 IPs, roughly one 0.5 s round of threads on a /24 [I].
- It stops after the first hit unless `multi_household=True`.
- The docstring warns it can miss speakers on ARP-cache misses.
- `discover(allow_network_scan=True)` runs it only after the multicast timeout. Worst case is therefore `timeout` plus the scan time. `allow_network_scan=True` is useful on networks that block multicast, which is a plausible household problem (mesh Wi-Fi, VLANs) [I]. The brief leaves this open.

**Invisible, bonded and satellite devices** (`SP/zonegroupstate.py`)
- `visible_zones` excludes members with `Invisible="1"` (lines 408-410). That covers the secondary half of a stereo pair, bridges, and home-theatre satellites and subs. A bonded room therefore appears once, under the room name.
- `discover` default `include_invisible=False` is what the menu wants.
- `SoCo.group` returns `None` for a stereo-pair slave (`SP/core.py:1799-1801`). A visible room should not hit that, but guard for `None`.
- `ZoneGroup` members include satellites (`SP/zonegroupstate.py:446-454`).
- Only the pair's visible half is a valid target.

**Cost of reads**
- `player_name`, `is_coordinator`, `is_visible`, `group` and `uid` all go through `zone_group_state.poll` (`SP/core.py:435-443, 524-531`).
- The topology is cached per household for `POLLING_CACHE_TIMEOUT = 5` s (`SP/zonegroupstate.py:78, 204-210`). This is not event-driven, because there is no subscription [V].
- Within 5 s they are in-memory. After that, one `GetZoneGroupState` HTTP call refreshes the cache. The first access on a fresh object also does `GetHouseholdID` (`SP/core.py:1783-1788`).
- Reading `player_name` for every discovered room costs about one HTTP call in total, not one per room [V].
- The topology call can fail with HTTP 501 on 20+ player systems. SoCo falls back to a one-second ZGT event subscription (lines 249-266). This needs the Pi to receive an inbound HTTP callback from the speaker on port 1400, which is awkward but rare [V].

**Timeouts: how to set them**
- Global: `soco.config.REQUEST_TIMEOUT = 20.0` (`SP/config.py:68`). Set it at runtime. `send_command` reads it at call time (`SP/services.py:474`). It is a single module-wide value shared by all threads.
- Per call: pass a `timeout=` kwarg. Of the high-level methods, only `play(**kwargs)` (`SP/core.py:821`), `add_uri_to_queue(**kwargs)` (2475) and `add_multiple_to_queue(**kwargs)` (2537) forward it. `pause`, `stop`, `next`, `previous`, `seek`, `clear_queue`, `play_from_queue`, `get_current_track_info` and `get_current_transport_info` do not.
- To get per-call timeouts for those, call the service directly, for example `coord.avTransport.Pause([("InstanceID", 0), ("Speed", 1)], timeout=2)` or `coord.avTransport.GetPositionInfo([...], timeout=2)`. `send_command` pops `timeout` from kwargs (`SP/services.py:474`). Direct calls bypass the coordinator check.
- The requests timeout is per phase (connect and read each), not a total deadline [I, standard `requests` semantics].
- Exceptions to expect from a dead speaker are raw `requests.exceptions.ConnectionError`, `ConnectTimeout` and `ReadTimeout`. SoCo does not wrap them (`SP/services.py:491-496`).

## 2. Queue and playback

Every row is from `SP/core.py` unless noted. "Coordinator" means decorated `@only_on_master`: `SoCoSlaveException` (`SP/exceptions.py:73`) is raised if `not self.is_coordinator`, and that uses the cached topology (`SP/core.py:163-177`).

| Call | Coordinator needed? | What it does |
|---|---|---|
| `clear_queue()` (2593) | yes | UPnP `RemoveAllTracksFromQueue`. It does not stop playback. It does not touch the transport source by itself [I]. |
| `add_uri_to_queue(uri, position=0, as_next=False, title="", mime_type=None, **kw)` (2475) | yes | One SOAP `AddURIToQueue`. `position` is 1-based, 0 means append. Returns the 1-based index of the new item (`FirstTrackNumberEnqueued`). With no `mime_type`: a generic `DidlObject` with `protocol_info="x-rincon-playlist:*:*:*"` and class `object` (2504-2505). With `mime_type`: a `DidlMusicTrack` with `http-get:*:<mime>:*` (93-101). It does no network probing by itself. |
| `add_multiple_to_queue(items, container=None, **kw)` (2537) | no decorator (still needs the coordinator to succeed) | `items` is a sequence of **DIDL objects** (it reads `item.resources[0].uri`), not strings. It sends chunks of **16** via `AddMultipleURIsToQueue` (2552-2571). URIs are joined with a space (2556) and DIDL strings with a space (2557). It returns `None`, so the first index after `clear_queue()` is 1. |
| `play_from_queue(index, start=True)` (790) | yes | Index is **0-based**. Three calls: `SetAVTransportURI(x-rincon-queue:<uid>#0)`, `Seek(TRACK_NR, index+1)`, then `Play` if `start`. It makes the queue the room's current source. It also needs `uid` and `speaker_info` (maybe 1-2 extra calls the first time). |
| `play()` (821) | yes | UPnP `Play`, `Speed=1`. |
| `pause()` (940) | yes | UPnP `Pause`. |
| `stop()` (945) | yes | UPnP `Stop`. |
| `next()` (1006), `previous()` (1018) | yes | UPnP `Next` and `Previous`. |
| `seek(position=None, track=None)` (955) | yes | `track` is **0-based** (sent as `track+1`, line 994) and only works while the queue is the current source. `position` must match `^[0-9][0-9]?:[0-9][0-9]:[0-9][0-9]$` (998), so `H:MM:SS` or `HH:MM:SS`, no fractions, else `ValueError`. If both are given, track is sought first, then position. Raises `ValueError` if neither is given. It keeps the play or pause state. |
| `get_current_track_info()`, `get_current_transport_info()` | no | One call each (`GetPositionInfo`, `GetTransportInfo`). They work on a slave but report stale data (see item 3). |

**Errors**
- SoCo's AVTransport table names `701: "Transition not available"` and `711: "Illegal seek target"` (`SP/services.py:935, 945`). `704` is "Format not supported for playback" (938). `715` is "Content BUSY", `716` "Resource Not found".
- `800` is not in SoCo's table, so the exception text has an empty description. Sonos uses it for service or content errors. Search results showed users hitting 800 with Spotify, not with plain files. I found no archive.org-specific 800 report [I].
- SoCo's docstring for `seek` says "701 if seeking is not supported, 711 if the target is invalid" (975-976). `previous` and `next` docstrings mention 701 for sources that cannot skip (Pandora), meaning "transition not available".
- For a plain queue with repeat off [I, standard Sonos behaviour, not in SoCo source]:
  - `next()` on the last track, or `previous()` on the first, most likely raises 701.
  - Seeking past the end, or to a negative time, most likely raises 711.
  - The box should catch `SoCoUPnPException` on every transport call and treat 701 and 711 as "ignored".
  - It should not catch on `error_code` strings as ints. The code is a **string** (`SP/exceptions.py:25-37`, `error_code=error_code` from `findtext`).
- Other exceptions the box must tolerate: `SoCoSlaveException` (coordinator moved), `UnknownSoCoException`, `NotSupportedException` (HTTP 405), and the `requests` ones.
- **Coordinator change** [V + I]: if the user regroups the room in the Sonos app, the held object stops being the coordinator. After the 5 s topology cache expires, `play`, `pause`, `next`, `seek` and the others raise `SoCoSlaveException`, and `get_current_track_info` on a slave returns "the last track this speaker was playing" (docstring, `SP/core.py:2139-2141`).
  - Re-resolve with `room.group.coordinator` on `SoCoSlaveException`.
  - Keep both the chosen room object (for volume and name) and the current coordinator (for transport).
  - The brief says "group coordinator" at startup only. Behaviour after regrouping is left open, and the owner would notice if the box stops responding after someone groups rooms.

**Time to queue a 30-track show** [I, unmeasured, [S]]
- One-by-one: 30 SOAP round trips, plus the cached coordinator check. Typical LAN SOAP calls are tens to a few hundred ms each, so roughly 1-6 s.
- Batch: 2 requests (16 plus 14), with `DidlObject` items built by hand and encoded URLs. The speaker still parses 30 DIDL blobs. Real speaker time unknown.
- Either meets "starts within about 10 s" (H6) only if playback start is not delayed by Sonos fetching the first track over HTTPS. That start delay is the real unknown [S].
- Per-call `add_uri_to_queue` gives titles and exact error attribution per track. The batch is faster but hides which URL failed. The brief leaves the choice to the build.

**Play mode** (`SP/core.py:627-689`)
- `speaker.play_mode` is a read via `GetTransportSettings`. Values: `NORMAL`, `REPEAT_ALL`, `SHUFFLE` (shuffle and repeat), `SHUFFLE_NOREPEAT`, `REPEAT_ONE`, `SHUFFLE_REPEAT_ONE`.
- The room keeps whatever the household left set. The brief says nothing about it, and this is the biggest behaviour the owner would notice:
  - `SHUFFLE` or `SHUFFLE_NOREPEAT`: the queue plays in random order. `Track` (`playlist_position`) is the queue index of the playing item, so the box's track title follows a random order, and `next` jumps randomly.
  - `REPEAT_ALL` or `SHUFFLE`: the queue wraps around after the last track. The transport stays PLAYING and `playlist_position` returns to 1, so the "last track finished, report `None`" rule from ruling 7 never fires.
  - `REPEAT_ONE`: the same track loops forever.
- Setting `speaker.play_mode = "NORMAL"` on load (`SP/core.py:651-658`) makes the show behave like the mpv player. It changes the room's setting for whoever uses the Sonos app next. That is a decision for the owner or ruling. Not reopening, just flagging it as an open question.
- The coordinator-only `cross_fade` (`SP/core.py:691`) also affects the TRANSITIONING window. It is not important.

## 3. Polling

**`get_current_track_info()`** (`SP/core.py:2125-2255`) is one `GetPositionInfo` call. Keys:
- `playlist_position`: the raw `Track` string, **1-based** (e.g. `"3"`). Nothing is converted to int [V].
- `duration`: `TrackDuration`, string `H:MM:SS` (e.g. `"0:04:12"`).
- `position`: `RelTime`, string `H:MM:SS`.
- `uri`: `TrackURI`.
- `metadata`: the raw DIDL string.
- `title`, `artist`, `album`, `album_art`: parsed from the DIDL, or `""`.
- If the metadata is `""` or `"NOT_IMPLEMENTED"` (line-in, nothing loaded), it returns early with `title`, `artist`, `album`, `album_art` and `position` as `""`, but the first four keys are already filled from the response (2155-2163).
- A `TrackDuration` of exactly `"0:00:00"` makes SoCo parse the track as radio (2225-2226). For an HTTP file whose duration Sonos has not learned yet, the title and artist can come from `streamContent`, not the DIDL title. The box should not trust the speaker's title field. It should use its own tape metadata and only use `playlist_position`.
- Exact values when stopped, idle, or on a non-queue source, such as `Track` `"0"` or `""`, `TrackURI` `""` and `RelTime` `"0:00:00"`: I could not verify them from source or docs. Guard `int()` against `""`, `"0"` and `NOT_IMPLEMENTED` [S].

**`get_current_transport_info()`** (2344-2375): one `GetTransportInfo` call. Returns `current_transport_state`, `current_transport_status`, `current_transport_speed`. The docstring lists `PLAYING`, `TRANSITIONING`, `PAUSED_PLAYBACK`, `STOPPED`. The UPnP standard also has `NO_MEDIA_PRESENT`, which a third-party library maps to "not playing" (that is a search-result mention, not SoCo). Handle unknown states as "not playing".

**What each situation looks like** [mostly I, none verified without a speaker, all [S]]
- Between tracks: a short `TRANSITIONING` (and sometimes briefly `STOPPED`) with `Track` moving to the next index. A poller once a second can miss it. Roon users report `STOPPED` appearing right at a track transition while position info keeps advancing, so a single `STOPPED` sample must not mean "ended". Require a few consecutive `STOPPED` readings or a short debounce (e.g. 2 polls, about 2 s).
- After the last track finishes, repeat off: Sonos stops. The queue stays loaded and `Track` normally goes back to `1`, with state `STOPPED` and `RelTime` `0:00:00` [I, from experience with Sonos; no doc or source found]. I could not confirm this from docs or source.
- After a user stop: the same shape as "ended", with `STOPPED` and the current `Track`, and I expect the position reset. The two cases are not distinguishable by one sample.
- How to tell "show ended" from "stopped by user", suggested [I]:
  - The box knows its own `stop()` calls. Set a flag when the box itself calls stop, and clear it on play.
  - Remember the last PLAYING track index. If the transport goes `STOPPED` without a box-issued stop, and the last seen PLAYING index was the final track (`len(tape) - 1`), treat it as ended. Otherwise treat it as a stop from elsewhere, and do not emit `None`.
  - Do not use the `Track == 1 and STOPPED` pattern alone, because it also matches a user stop on track 1.
- After another source takes over (the Sonos app plays something else, or AirPlay or line-in): `get_current_media_info()["uri"]` or `track["uri"]` changes to something that is not `x-rincon-queue:<uid>#0` or the archive.org URL (`SP/core.py:2257-2270`).
  - If the user replaces the queue from the app, the URI can stay `x-rincon-queue:...` while the contents change. `Track` then refers to someone else's queue [I].
  - A robust ruling-10 check compares `track["uri"]` with the URL queued at that index. The poller must tolerate an index outside the tape. Out of scope to show on screen; only needs "don't crash, don't fight".

**Thread safety**
- The SoCo docs do not state it. The page I fetched has nothing on it (https://soco.readthedocs.io/en/latest/api/soco.core.html).
- The source suggests it is fine for one poller plus button calls [I]:
  - Every SOAP call is a fresh `requests.post` with no shared session (`SP/services.py:491`).
  - `ZoneGroupState` has an `RLock` around group mutation and snapshots (`SP/zonegroupstate.py:119-120, 176-190, 228-242`).
  - The `TimedCache` uses a `Lock` (`SP/cache.py:107`).
- Residual risks:
  - `speaker_info` and `_player_name` style attributes are filled lazily without a lock. Races are benign (same values).
  - `config.REQUEST_TIMEOUT` is global.
  - A call to a hung speaker blocks only the calling thread, but `send_command` has no per-service lock. Two threads can send interleaved commands with no ordering guarantee.
- Practical rule: do all SOAP calls through one small lock inside `SonosPlayer` if command ordering matters (for example `play_from_queue` is 3 calls and a poll in the middle is harmless but a button press in the middle is not).

## 4. Formats and URLs

- Sonos official limits (https://support.sonos.com/en-us/article/supported-audio-formats-for-sonos-music-library) [V]:
  - Mono or stereo, up to 48 kHz.
  - MP3, MP4, M4A, AAC/HE-AAC and OGG up to 320 kbps; WMA up to 355 kbps.
  - FLAC and ALAC 24-bit, but 16-bit through the S1 Controller app; AIFF and WAV 16-bit.
  - The article does not mention VBR, Ogg Vorbis specifically, Opus, or sample rates above 48 kHz.
  - A Sonos Community answer says rates above 48 kHz are unsupported (secondary source, https://en.community.sonos.com/speakers-229128/24bit-flac-files-supported-on-the-new-era100-6880859).
- Archive.org MP3 and Ogg derivatives are normally within these limits. FLAC at 24/96 or higher is rejected by ruling 5. Some very old sources (Shorten) are not supported at all. Whether very high-bitrate originals exceed 320 kbps is unlikely [I].
- `http`, `https` and `x-file-cifs` in SoCo [V]:
  - SoCo does not rewrite or validate the URI scheme in `add_uri_to_queue`. It passes the URI string to Sonos as-is (`SP/core.py:2527`).
  - `SOURCES` classifies `^https?:` as `WEB_FILE` and `^x-file-cifs:` as `LIBRARY` (`SP/core.py:3410, 3418`). This affects only `music_source`.
  - `play_uri`'s docstring (`SP/core.py:879-890`) says `x-file-cifs:`, `aac:`, `http:` and `https:` default to track display. That doc is about `play_uri`, not the queue.
  - `x-file-cifs` is for the speaker's own SMB library, not for web URLs.
- Does Sonos play `https://archive.org/download/...` with redirects? **Not verified, [S].**
  - Archive.org's `/download/` URLs answer with an HTTP redirect to a datanode host (`ia80xxxx.us.archive.org`) [I, from general knowledge of the service; I made no request].
  - Sonos's developer docs say HTTPS endpoints must support TLS 1.2 with specific cipher suites and send the intermediate CA, and that as of April 24, 2025 the RSA key-exchange suites are dropped (https://docs.sonos.com/docs/security). This page is about music-service endpoints. It says nothing about redirects.
  - I found no report either way about Sonos following a 302 to another HTTPS host. I found no archive.org-plus-SoCo report. Community threads show HTTPS audio failures on Sonos from certificate chains, especially on S1 (https://en.community.sonos.com/controllers-music-services-229131/can-not-play-mp3-files-behind-my-https-server-6860905, https://en.community.sonos.com/controllers-music-services-229131/internet-radio-station-recently-switched-to-https-and-is-not-accessible-through-sonos-anymore-6855891).
  - A Home Assistant report says HTTP and HTTPS links work "if the Sonos device can reach the URI directly" (https://www.home-assistant.io/integrations/sonos/).
  - So the open risks are: S1 players and https, redirects, and archive.org's certificate chain on older firmware.
  - A plain-`http://` fallback URL for the same file is not something I could confirm archive.org still serves. Treat it as untested.
- URL encoding:
  - Archive.org file names can contain spaces and other characters. In a single `add_uri_to_queue` call the URL is XML-escaped (so `&` is safe), but spaces and non-ASCII must be percent-encoded already.
  - In `add_multiple_to_queue` an unencoded space breaks the batch (item above). A `%`-encoded URL is safe in both.
  - Double-encoding is the other risk: if the repo's URLs are already encoded, do not encode again [I]. The repo's URL builder is another discoverer's area.
- Metadata and MIME:
  - Without `mime_type`, SoCo sends protocolInfo `x-rincon-playlist:*:*:*` and class `object`. This is SoCo's long-standing default for plain HTTP files [V from source], and Sonos infers the codec from the stream itself [I].
  - With `mime_type`, it sends `http-get:*:<mime>:*` and `musicTrack` (`SP/core.py:93-101`). That is the right form for FLAC (`audio/flac`), MP3 (`audio/mpeg`) and Ogg (`audio/ogg`).
  - Which one Sonos prefers for archive.org files is untested [S].
  - Always pass a non-empty `title`. An empty `dc:title` is still emitted (`SP/data_structures.py:767`) and the Sonos app then shows odd titles.
  - The `res` element gets no `duration` or `size`, so `TrackDuration` may read `0:00:00` until playback starts (see the radio parse in item 3).
- Known archive.org plus Sonos problems: nothing relevant turned up in web searches [S].

## 5. FLAC STREAMINFO byte layout (https://www.rfc-editor.org/rfc/rfc9639.html sections 6, 8.1, 8.2) [V]

Plain FLAC starts at offset 0 (no ID3):

| File offset | Bytes | Content |
|---|---|---|
| 0-3 | 4 | `66 4C 61 43` = `fLaC` |
| 4 | 1 | bit 7 = last-block flag; bits 6-0 = block type. STREAMINFO is type 0, so the byte is `0x00` or `0x80`. The spec requires STREAMINFO first. |
| 5-7 | 3 | block length, big-endian. For STREAMINFO it is 34 (`00 00 22`). |
| 8-9 | 2 | min block size |
| 10-11 | 2 | max block size |
| 12-14 | 3 | min frame size |
| 15-17 | 3 | max frame size |
| 18-20 | 20 bits + 3 + 5 | sample rate (20 bits, Hz, stored as-is), channels-1 (3 bits), bits-per-sample-1 (5 bits), total samples starts after |
| 21 | | continues bits-per-sample and the total samples field |

Decoding, with `b[]` as the file bytes from offset 0:
```
sample_rate = (b[18] << 12) | (b[19] << 4) | (b[20] >> 4)
channels    = ((b[20] >> 1) & 0x07) + 1
bit_depth   = (((b[20] & 0x01) << 4) | (b[21] >> 4)) + 1
```
- 22 bytes (0 to 21) are enough. A Range of `0-511` is plenty.
- Check `b[0:4] == b"fLaC"` first. A sample rate of 0 is invalid for audio.
- A bit depth of 4-32 is the legal range.

With a leading ID3v2 tag (an ID3v2 tag can precede `fLaC`; RFC 9639 does not describe this, so this part is general ID3v2 knowledge, not from the spec I read) [I]:
- The tag starts with `49 44 33` (`ID3`), 2 version bytes and 1 flags byte, then a 4-byte size where each byte uses only 7 bits: `size = (b6 << 21) | (b7 << 14) | (b8 << 7) | b9`.
- The size excludes the 10-byte header. `fLaC` starts at `10 + size`, plus 10 more if the footer flag (bit 4 of the flags byte, `0x10`) is set.
- Read the STREAMINFO bytes at that offset plus 18-21.
- Tags with embedded art can be many KB, so a single "first few hundred bytes" read can end before `fLaC`. Fix: if the first 10 bytes are an ID3 header, issue a second Range request at the computed offset, or fall back to MP3. The brief's "request fails" fallback already covers the fail case, but the ID3 case needs its own branch.
- If the Range is ignored (server answers 200 with the whole file), read only the needed bytes from a streamed response and close it. Never download the full file.

Does archive.org honour Range through its redirect? **Unverified [S].** Searches found no current documentation. One 2013 Internet Archive forum thread reported a 200 instead of 206 on a resume attempt against `web.archive.org`, a different service (https://archive.org/post/246393/now-i-can-see-that-download-continuation-doesnt-always-work). Browsers and `wget -c` are widely used with `archive.org/download` links, so I expect 206 [I]. Because it is unconfirmed, the implementation should:
- send `Range: bytes=0-511` with `stream=True` and `allow_redirects=True`, which is the default for `requests.get`;
- accept either 206 or 200, and read only the first N bytes;
- apply the 3 s timeout to both connect and read, and treat any exception as "use MP3";
- remember `requests` keeps custom headers across same-scheme redirects.

## Open questions the brief leaves (owner would notice)

1. **Play mode left on by the household.** Shuffle or repeat changes track order and the end-of-show signal (item 2). Decide: force `NORMAL`, or detect and tolerate.
2. **Room grouped with others.** `play_from_queue` replaces the whole group's source, so every grouped room plays the show. The coordinator can change at any time. After a regroup the held object raises `SoCoSlaveException`.
3. **A stalled speaker.** Default 20 s timeouts block the calling thread and break the "about 2 s" goal for buttons unless `config.REQUEST_TIMEOUT` or per-call `timeout` is set.
4. **Stop then Play.** Needs `play_from_queue(0)`. SoCo's `stop()`/`play()` alone does not restart at track 1.
5. **Boot timing.** `discover` returns `None` at once with no IPv4 address, so the single lookup can false-fail at boot. A retry within the 10 s budget would avoid that.
6. **S1 households.** 24-bit FLAC is capped at 16-bit there, and HTTPS audio has more reported failures on S1. Ruling 5 assumes S2.
7. **Duplicate room names** (the same name in two households, only visible with `scan_network(multi_household=True)`). `by_name` picks arbitrarily; the menu list should de-duplicate by name.

## What only a real speaker can settle [S]

- Whether Sonos follows `https://archive.org/download/...` redirects and accepts the datanode certificate chain, on S2 and on S1.
- Whether archive.org returns 206 for a Range request through the redirect.
- The `Content-Type` archive.org serves for `.flac`, `.mp3` and `.ogg`, and whether Sonos needs `mime_type` in the DIDL for any of them.
- Time to queue 30 tracks one by one versus in batch, and time from `Play` to first audio.
- Exact `GetPositionInfo` and `GetTransportInfo` values (a) between tracks, (b) after the last track, (c) after a user stop, (d) after another source takes over.
- Whether `previous()` restarts the current track after a few seconds, and what `next()` on the last track and `seek` past the end raise (701 versus 711).
- Behaviour of `Track` and `TrackDuration` for an HTTP file before Sonos has read its length.

## Key files for the build (all absolute)

- `SP/discovery.py` lines 20-217 (`discover`), 256-278 (`by_name`), 281-414 (`scan_network`).
- `SP/core.py` lines 163-177, 435-443, 524-531, 627-689, 790-826, 940-1026, 1049-1063, 1783-1806, 2125-2255, 2344-2375, 2475-2599, 3408-3423.
- `SP/services.py` lines 434-589 (timeout, errors), 935 and 945 (701 and 711).
- `SP/zonegroupstate.py` lines 78, 192-266, 408-454 (cache and topology).
- `SP/config.py:68` (`REQUEST_TIMEOUT`).
- `SP/exceptions.py` lines 19-41, 73.
- `SP/snapshot.py` lines 143-148, 205-214 (confirms the 1-based `playlist_position`).
- `/Users/drayensor/dev/gizzstream/plans/sonos/BRIEF.md`.
- `/Users/drayensor/dev/gizzstream/timemachine/bin/trixie/timemachine.service:15-16` (network-online ordering).
- `/Users/drayensor/dev/gizzstream/setup.py:28-46` and `/Users/drayensor/dev/gizzstream/requirements.txt` (where `soco==0.33.0` goes).

Sources:
- https://support.sonos.com/en-us/article/supported-audio-formats-for-sonos-music-library
- https://docs.sonos.com/docs/security
- https://www.rfc-editor.org/rfc/rfc9639.html
- https://pypi.org/pypi/soco/json
- https://soco.readthedocs.io/en/latest/api/soco.core.html
- https://soco.readthedocs.io/en/latest/faq.html
- https://www.home-assistant.io/integrations/sonos/
- https://en.community.sonos.com/speakers-229128/24bit-flac-files-supported-on-the-new-era100-6880859
- https://en.community.sonos.com/controllers-music-services-229131/can-not-play-mp3-files-behind-my-https-server-6860905
- https://en.community.sonos.com/controllers-music-services-229131/internet-radio-station-recently-switched-to-https-and-is-not-accessible-through-sonos-anymore-6855891
- https://archive.org/post/246393/now-i-can-see-that-download-continuation-doesnt-always-work
- https://community.roonlabs.com/t/sonos-zone-encounters-playback-interruptions-on-track-transitions-ref-sm8cn5/326310
