# Discovery: the app side (favorites)

Root: `/Users/drayensor/dev/gizzstream`. Read in full: `timemachine/ui/app.py`, `ui/adapters.py`, `ui/settings.py`, `ui/optionsfile.py`. Read in part: `ui/states.py`, `GD.py`, `sonos.py`, `Archivary.py`. Nothing was run.

## Brief claims checked

| Claim | Verdict |
| --- | --- |
| `App._do_play` at `ui/app.py:699` reads `archive.tape_dates[iso]` and picks a tape | holds (read at :704) |
| `_pick` at `app.py:726` | holds |
| It knows only the chosen bands | holds (`default_archive`, `app.py:1211-1214`, loads `config.optd["COLLECTIONS"]`) |
| `on_playing` (`states.py:370`) sets the Dial's date to the show's | holds with conditions: at :386 only when `_arriving()`, at :383 only for a quiet load with the Dial not "home". The `dial` branch (:394) does not move it |
| `_is_current_load` (`states.py:363`) matches by date and `shownum` or tape row | holds (:363-368) |
| `Snapshot` (`ui/adapters.py:32`) holds only the chosen bands | holds |
| `_do_artist` at `app.py:792` restarts the program | holds (`_restart` = `exec_self`, :805) |
| Restart cuts a copy in progress | holds, though menu Restart is a `sudo reboot` (`app.py:61`, :779-790), not `exec_self` |
| An update cuts a copy in progress | not checked (updater is outside my files) |
| `optionsfile.update_options` and `adapters._write_state` use temp file, `fsync`, `os.replace` | holds (`optionsfile.py:43-54`, `adapters.py:524-537`). `settings.save` does not `fsync` (`settings.py:246-252`) |
| Ruling 7: today's behaviour for a saved date the box does not know | exists at `app.py:562-570` (moves to the next show date, wrapping) |
| Ruling 8: hold `archive_lock` for no network call | a requirement, not a repo fact. Today's code does hold it across network calls: `app.py:703-709` (`tape.tracks()` can fetch the item page) and :584-585 (`updater.update()`) |

## 1. The play path

**Controller to ui-player**
- `states._start_travel` (`states.py:773-796`) sets `Loading(iso, shownum, started, tape, quiet)` (:111), then `_emit_play` (:805-807) emits `("play", iso, shownum[, row])`.
- Other callers of `_emit_play`: tour quiet load (:486-487) and the no-Wi-Fi retry (:1866).
- `_dispatch` (`app.py:440-454`) calls `_warm(iso, shownum, row)` and inserts the cancel count: `("play", iso, shownum, made[, row])`, onto `self.work`.
- `execute` (:674-687) runs `_do_play`.

**`_do_play` (`app.py:699-724`)**
- Return early if `made < self._cancelled`.
- Under `archive_lock` (:703-709): `tapes = archive.tape_dates.get(iso, ())`, `_pick`, artists, titles (`tape.tracks()`), kind, `tape.venue()`.
- `adapter.insert_tape(tape)`; titles re-read from the player (`titles_of`, :712, :159-164); `flac`; saved volume; `adapter.play()`.
- Sets `_playing = (tape.identifier, venue, iso)` (:716) and `_tape = tape` (:717).
- Posts `("playing", Tape, 0)`.

**`_pick` (:726-733):** a row means `tapes[row % len]`; else with two or more artists, the first tape of `artists[shownum]`; else `tapes[shownum % len]`. So on a one-band date, `shownum` indexes tapes.

**The `Tape` sent back** (`states.py:84-97`, built at `app.py:719-720`): `collection` = `tape.artist`, date, `shownum` = `artists.index(tape.artist)`, venue, titles, sbd, flac, room, `tapes` = `len(tapes)`, `index` = `tapes.index(tape)`, mtx. It carries **no identifier**.

**Where a tape from outside the chosen bands would enter**
- :704-706 is the only source of the tape object for a play. A favorite's saved tape would have to be injected there.
- `tapes`, `artists`, `tapes.index(tape)` and `max(1, len(tapes))` at :706 and :719-720 all assume the tape is a member of `tape_dates[iso]`.
- With an unknown date, `tapes == []` and `_pick` raises `ZeroDivisionError` (`shownum % 0`), which becomes `player_error`.
- The command carries only `(iso, shownum, row)`, so it cannot name a band or an identifier today.

**Rebuilding a tape**
- `GDTape(dbpath, raw_json, set_data, collection_list)` (`Archivary.py:2312`).
- `tape.artist` comes from `collection_list` (:2333-2336). The list passed must contain the tape's band, or `colls[100]` raises when the list has more than one entry.
- `GDSetBreaks` loads every row of `set_breaks.csv` whatever the bands (:2765-2779, `get_date` :2805), so set data is available for an unchosen band.
- `meta_path` is `<dbpath>/<year>/<month>/<identifier>.json` (:2339).
- `get_metadata` (:2432-2507) falls back to `requests.get` with no timeout when the cached page is missing or broken (:2438-2445).

**Titles after a load:** the player's own list replaces the archive's (`app.py:712`). After a switch, `on_switched` replaces `tape.titles` and the track (`states.py:1785-1789`).

**Facts** (names, artists and rows per date)
- `_ask` (`app.py:295-298`) puts `("facts", iso)` on `work`; `_do_facts` (:954-968) reads under the lock and posts `("facts", iso)`.
- Caches `_facts`, `_artists`, `_rows` are keyed by date only and cleared on a new snapshot (:387-390).
- For a date with no chosen-band tapes, `_ask` is never reached through `lookup` (:267-269 returns early), and `tapes_of` returns `()`.

**Failure and timeout paths**

| Case | Where | Result |
| --- | --- | --- |
| Exception in `_do_play` | `app.py:681-684` | `no_wifi` if `_offline(e)` (:104-108), else `player_error` |
| `no_wifi` | `states.py:260-266` | notice, retry every `RETRY_EVERY` |
| `player_error` during Travel | `states.py:529-533`, `_cant_play` :836 | COULDN'T PLAY |
| Jack not playing after `PLAY_WAIT` (10 s) | `adapters.py:302-316`, `app.py:721-723` | `_late`; settled by `_idle` :983-986 or the next counted command :677-678 |
| No sound after `NO_AUDIO` (20 s) | `states.py:32`, :592-598 | cantplay or `_cancel_load` |
| Report for another load | `states.py:372` | dropped |

**Cancel**
- `_cancel_load` (`states.py:814-826`) emits `cancel_play`, plus `stop` if the play was in flight.
- `_dispatch` only increments `_cancelled` (:445-447).
- The count is checked at the start of `_do_play` (:700) and in `_settle` (:695). A play already running finishes, and its report is dropped by `_is_current_load`.

**Every message carrying a show's identity**

| Message | Payload | Where |
| --- | --- | --- |
| `play` | iso, shownum, row | `states.py:807`, `app.py:448-450` |
| `playing` | `Tape` | `app.py:696`, :724; `states.py:370` |
| `facts` (both directions) | iso | `app.py:298`, :968 |
| `switch` | target, track, pos, play_state (the show is ui-player's `_tape`) | `states.py:1771`, `app.py:807` |
| `switched` | ok, output, previous, titles, track | `app.py:861` |
| `save` | none (uses ui-player's `_playing`) | `states.py:601`, :1744, :1816; `app.py:940-952` |

`halt`, `artist(chosen)` (`states.py:1745`), `position` and `track` carry no show identity.

## 2. The `Snapshot`

**Fields** (`adapters.py:31-39`): `dates` (sorted ISO), `artists` `{date: (artist, ...)}`, `tapes` `{date: count}`, `years`, `band_tapes` `{date: {artist: count}}`. It holds no identifiers or venues. Frozen, and replaced whole.

**Built** by `Snapshot.of(archive)` (:41-51), under `archive_lock`:
- ui-loader at `app.py:533-535`, posted in `loaded` (:543).
- ui-player in `_idle` (:991-1001), when `updater.last_update_time` changed or `_refreshed` changed; posted as `snapshot`.
- The updater starts at :544, `ui-refresh` at :545. `refresh_ids` swaps `tape_dates` and `dates` under the lock (`Archivary.py:522-569`), only while not playing (`app.py:604-606`).

**Applied**
- `app.py:375-383` (`loaded`) and :384-393 (`snapshot`, which clears the facts caches and calls `on_snapshot`, `states.py:346-361`, then `DateModel.replace_snapshot`, `adapters.py:109-116`).
- `App._snap` starts as an empty `Snapshot()` (:230).

**Read by date or band**

| Where | What |
| --- | --- |
| `app.py:267`, :273 | `lookup`: collection of `(iso, shownum)` |
| `app.py:282` | placeholder tape count |
| `app.py:538-542`, :568 | model, knob year bounds, first date |
| `adapters.py:53-86` | `show_days`, `year_counts`, `show_counts`, `bands`, `shows_on`, `next_show` |
| `adapters.py:122`, :149, :164, :187-219 | shows available, year stepping, next date, skipping empty dates |
| `states.py:305-306`, :324, :351-352 | year counts and combined bars |
| `states.py:357`, :1060-1061 | band pick |
| `states.py:474` | tour: `next_show(tape.collection, date)` |
| `states.py:640`, :780, :1468 | tape counts |
| `states.py:681-688`, :730 | Dial draw and Select |
| `states.py:1481`, :1618 | THIS DAY (`shows_on`) |

Verified: for a band not in the snapshot, `next_show` returns None, so tour ends on End of show (`adapters.py:81-86`, `states.py:474`). This relies on `tape.collection` being the unchosen band's id.

## 3. Speaker, artist, restart, shutdown, saved state, boot

| Path | Reads | Show of an unchosen band or unknown date |
| --- | --- | --- |
| Speaker switch `_do_switch` (`app.py:807-863`) | `_tape` object (`getattr(tape, "source", tape)`, :828), player titles. No archive read | Works with any tape object. No `archive_lock`. `insert_tape` may call `get_metadata` |
| Restore inside a switch (:876-890) | track, pos, play_state | Same |
| Artist `_do_artist` (:792-805), preceded by `save` | writes `COLLECTIONS`, `adapter.stop()`, `execv` | `_do_save` writes the outside show's date |
| Restart, Shut down (`states.py:1807-1831`; `app.py:774-790`) | `save`, `halt`, `power` | Same |
| Periodic save `_do_save` (:940-952) | `_playing`, player track and volume | Writes `DATE`, `DATE_READER`, `STAGED_DATE`, `VENUE`, `TAPE_ID`, `TRACK_NUM` regardless of band |
| Boot (`app.py:537-540`, `adapters.load_saved_state` :494-516) | `DATE` or `DATE_READER`, `VOLUME`, jack volume | Unknown date: next show date via `_first_date` (:562-570). A date a chosen band also has opens on that band. The knob bounds come from the snapshot only |

- `SavedState.track_num` and `tape_id` are read but I found no use of them in `app.py`. Nothing starts playing at boot.
- A speaker switch failure restores the old player (:835-850).
- `app.stop()` (:1128-1141) and `_die` (:504-511, `os._exit`) are the other exits.

**Places that move the Dial to the loaded show's date, or assume it is a chosen band's** (ruling 7 touches these):
- `states.py:383` and :386 (`on_playing`).
- `states.py:831` (`_to_dial_turn`, a date knob on Playing).
- `states.py:847` (leaving cantplay).
- `states.py:481` (tour; unreachable for an unchosen band, per above).
- `states.py:777-780` (`_start_travel`: collection, venue and count from `lookup` and the snapshot).
- `app.py:332-345` (`_warm`: collection from `lookup`, so `""` or another band for the Landing and `ArtWarm`).

## 4. Threads, queues, locks

**Threads**
- `App.start` (`app.py:1116-1122`) starts `ui-app`, `ui-player`, `ui-loader`, `ui-menu`, all `daemon=True`.
- The model for a later-started thread is `ui-refresh`: `_start_refresh` (:589-595) is called from `_load` after `loaded`, and the thread is kept in `_refresh_thread` and joined in `stop` (:1136).
- `_info` threads (:1063) and the updater (`default_updater`, :1217-1225) are daemons too.

**Stop and waits:** `self._stop` (Event, :227). Loops wait with `self._stop.wait(n)` (:559, :610, :639), so `stop()` wakes them. `work` and `menu_work` end with `None` (:1134-1135). A copier with its own queue or event would need its own wake in `stop()`.

**Clock and hooks**
- `App.__init__` (:197-203) injects `clock`, `sleep`, `follow`, `run`, `restart`, `state_path`, `settings_path`, `refresh_ids` and the player factories.
- A `None` default means the feature is off (`refresh_ids`, `make_updater`, `make_wifi`).
- `test/test_ui_app.py:610-617` `make_app` builds an App that is never started and drives `handle` and `tick` by hand; `FakeClock` is in `test/conftest.py:43`.
- Real wiring is in `main` (:1232-1263).

**Posting to ui-app**
- `App._post((kind, *args))` (:465-467) is thread safe. `tick` takes up to `INBOX_ROUND` messages under `_ctl`.
- `_receive` (:368-438) is an if/elif chain with no else: a new kind needs a branch or is silently ignored.
- Redraws happen only if the Controller method posts to the renderer, so "redraw only the Favorites list" is decided by the state check inside that method (`on_facts`, `states.py:1623`, is a model).
- `on_shown` and `on_slow_scene` (:456-463) show the queue-only pattern for foreign threads.

**Queues:** `_dispatch` sends `MENU_COMMANDS` (:52) to `ui-menu`, everything else to `ui-player`. `ui-menu` is one FIFO and can be blocked about 200 s by an update follow.

**Locks**
- `archive_lock` (:220), wrapped in `OwnedLock` for the updater (`adapters.py:373-399`). ui-app never takes it.
- `_ctl` (:226).
- `STATE_LOCK` (`adapters.py:521`).

**How the app would know no player has a show loaded: there is no such signal today.**
- `_playing` and `_tape` are set only on a successful play (:716-717) and are never cleared.
- `eject_tape` exists (`GD.py:163`) but nothing in `ui/` calls it.
- Jack: `GDPlayer.stop` (`GD.py:231-233`) only rewinds and pauses, so the playlist (the file paths) stays. It also stays after a switch to Sonos, because `_jack` is never closed (`app.py:252`). It is replaced only by the next `create_playlist` (`GD.py:171-181`).
- Sonos: `_stop` keeps `_show` and the room's queue (`sonos.py:1046-1060`). A switch away stops and closes the player (`app.py:820-855`) but I saw nothing that clears the room's queue.
- After a failed `play`, the player can hold the new tape while `_tape` and `_playing` still name the old one (:710-717).
- On the screen side, `Controller.tape` is cleared by `_reset_play` (`states.py:654-662`, called at :191).

**Seams:** the two `insert_tape` calls (`app.py:710`, :828) are the only places the app loads a show into a player.

## 5. File safety

| Writer | Pattern | Errors | Folder |
| --- | --- | --- | --- |
| `adapters._write_state` (:524-537) | `mkstemp` in the same folder (`.state-`), write, flush, `fsync`, `os.replace`; unlink temp on `BaseException` | re-raises | missing folder raises; no mkdir |
| `optionsfile.update_options` (:26-55) | `realpath`, read, merge, `.options-` temp, `fsync`, `chmod` to the old mode (0600 if new), `os.replace` | non-JSON raises `ValueError`, nothing written; re-raises | no mkdir |
| `settings.save` (:224-258) | temp `ui.json.` plus `os.replace`, **no `fsync`** | returns False and logs type and errno | `os.makedirs(folder, exist_ok=True)` (:247) |

- `mkstemp` creates files with mode 0600, so `_write_state` output is 0600.
- None of the three syncs the directory, and I saw no cleanup of leftover temp files.
- `~/.gizzstream`: `settings.default_path` uses `expanduser` at call time (:49-51). Also created by `wifi/backup.py:69` (0700) and `updater.py:329`, :709.

**A broken file at load**
- `settings.load` (:158-172): logs, uses defaults, leaves the file.
- The "set aside" precedent is at save time: `_keep_broken` (:200-221) renames to `ui.json.broken`, and refuses to replace a file that exists but cannot be read.
- `load_saved_state` (:499-507): logs, returns an empty `SavedState`.
- `save_volume` (:556-567): a broken file starts from `{}`; another `OSError` writes nothing.
- `update_options`: raises.
- Logs carry only the error type and code (`_die`, `_code`, `app.py:98-101`); no paths or addresses.

## Risks and open questions

**Verified in the code**
1. `_is_current_load` matches on date plus `shownum` only. An unchosen band's favorite on a date a chosen band also has would likely get `shownum` 0, the same as the chosen band's show, so a stale report could be accepted. Neither `Tape` nor `play` carries an identifier.
2. Date-keyed reads would return the other band's data for such a favorite: `tapes_of` and `_labels_for` would offer "HOLD: PICK A TAPE" with that band's tapes (`states.py:627-645`), against ruling 7; `lookup` would give its collection and venue.
3. `settings.load(known=collections)` (`app.py:1240-1241`, `settings.py:140`) drops `ui.json` band overrides for unchosen bands. A favorite of such a band would draw without the owner's overrides. Names and years come from `set_listed` for all listed artists (:1243).
4. Every play needs `tape.tracks()`; with a missing or broken cache and no network it raises a `requests` error, so today's result is the no-Wi-Fi notice.
5. `write_metadata` (`Archivary.py:2509-2512`) runs inside `get_metadata`, so a full card makes the load raise. The cache lives under `dbpath` inside the package, not under `~/.gizzstream`.
6. `exec_self`, reboot and `_die` join no threads.

**Inferred, not tested**
7. A copier that calls `tracks()` on a tape object ui-player is also loading could race: `get_metadata` resets `_tracks` and sets `meta_loaded` only at the end.
8. A copier that takes `archive_lock` can wait behind a network fetch or an updater run. Ruling 8 only forbids the copier from holding it across the network.
9. A Sonos room left with a queue of box addresses would lose its source after a restart. The `halt` before a restart stops the room but does not empty its queue.
10. `ui-menu` is a poor home for long work: one FIFO that also carries volume.

**Open questions**
- Does the classic screen cope with a saved `DATE` it does not know, written after playing an unchosen band? I did not check `livemusic`.
- Are favorites meant to cover `PhishinTape` (phish.in) and `Local_` or `Plex_` collections? The rulings speak of archive.org, and those tapes have different constructors and metadata.
- What counts as "loaded" for ruling 6 on a stopped player that still holds the playlist (jack) or queue (room)?
