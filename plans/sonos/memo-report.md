The memo is written: `/Users/drayensor/dev/gizzstream/plans/sonos/MEMO.md` (30 lines, six choices). No spec was written and nothing else in the repo changed. No split is needed (8 files expected). No denials, no servers started.

**Choices and recommendations**
1. Finding lossless files: `sonos.py` reads the file list the box already saves per show. No `Archivary.py` change and no new `release:` path.
2. Quality-check wait: 6 s instead of "about 3 s".
3. Set-break silence: skip it. Shows on the box's own disk do not play on Sonos.
4. Shuffle/repeat in the room: turn both off when a show loads, and leave them off.
5. Show paused from the Sonos app or speaker (my addition): the box follows, so one press resumes.
6. Power loss or crash mid-show: let the room play on.

**Evidence for choice 1.** I ran the real `GDTape` code on live metadata with `PLAY_LOSSLESS` off, writing only to the scratchpad. On 5 shows every track joined to its lossless file through `track.original`, and mpv's URLs stayed mp3/ogg. `get_metadata()` writes the full file list to `tape.meta_path`, so the cache serves this. A sixth, stream-only tape errored because my guessed item ID returned no files; `stream_only()` must be checked explicitly, and that path was read, not run.

**Facts from the brief check**
- `PLAY_LOSSLESS` off drops `Flac` files (`Archivary.py:1992`), so ruling 5 and H6 fail as written: choice 1.
- `24bit Flac` is a separate label. I treat counting it as settled by ruling 5's limit and H6; it is stated in the memo, not offered as a choice.
- File names with spaces need percent-encoding for Sonos only; also in the memo.
- Not in the memo: `kglw2026-08-13` mixes labels (15 tracks `Flac`, 15 `24bit Flac`), so a first-track check is not enough there.
- Not in the memo: `DEVELOP.md:47`'s venv command lacks `soco`, and the file is not released. Leave it and note it in REPORT.md.
- Not in the memo: the Trixie doc checks out `trixie`, so the Pi may not be on `main`. Brief's list item 6 needs the Pi's real branch.
- For the test author: `config.default_options()` raises `TypeError` on the Mac because `os_version` is None.

**Decisions made**
- Read one header per lossless label in a show, within one 6 s total: covers mixed shows.
- Encode URLs only in the Sonos path: mpv must not change.
- Headphone jack keeps its own saved volume; a Sonos level is never saved over it: H4 says "as before".
- Old room is stopped on a Speaker change, only if the box has a show loaded: ruling 2 says same as Artist, and this spares other people's music.
- Long room names may clip: ruling 13 keeps the menu code as is.
- Startup lookup shows `Searching...`: reuses ruling 2's wording.
- The not-found message goes after the "Powered by" screen: anything earlier is overwritten.
- Missing `soco` means no rooms and the jack fallback: matches rulings 2 and 3, and avoids a restart loop.
- The whole lookup runs under one deadline, with a retry inside it: SoCo's own calls can take 20 s each, and it returns at once when there is no network yet.
- Regrouped room: look up the coordinator again on load and on command failure, so buttons keep working.
- A show with no file Sonos can fetch raises an error in `insert_tape`: handled as an unplayable tape is today.
- Volume and position reads come from the poll's cache: the event loop reads them about 100 times a second.
- The end is reported only after the last track stops without our own stop, confirmed over two polls: Sonos can show a brief stop between tracks.
- Positions and titles stay aligned by listing only the tracks the room plays: avoids wrong titles after a break.
- `audio-device` reads as `null` on Sonos: skips the hour-paused workaround while the screen still sleeps.
- 78 RPM mode stays on mpv: not in the brief.

**Only a real speaker can settle:** whether Sonos follows archive.org's redirect, and how long queueing takes.

**Remaining:** the owner's answer, then the spec, PLAN and validation files.
