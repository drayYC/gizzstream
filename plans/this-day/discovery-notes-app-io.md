DISCOVERY NOTES, this-day, area: app wiring and persistence (read-only; docs/CONTEXT.md, docs/ARCHITECTURE.md incl. Threads/locks and Traps, IMPLEMENTATION.md headers, MEMORY.md read)

## Brief claims checked (my area)

| Claim | Verdict |
|---|---|
| `Controller.lookup` app.py:251 | holds. Returns `(artists[shownum % len], facts[0] if facts else "")`; calls `_ask(iso)` when `_facts` has no entry. Returns `("","")` if the date is not in the snapshot. |
| `_ask` :281, `_do_facts` :860 | holds. |
| `_do_play` :647 | holds. Signature `_do_play(iso, shownum, made, row=None)`. |
| `wire_player` :125 | holds. Wires `playlist-pos` at :139 (a `None` becomes `("track", None)`; `_receive` :381-383 turns it into `c.on_ended()`). |
| `_pick` :669 | holds. |
| `_set_saved_volume` :678, `_volume_set` | holds. `_volume_set` is initialised at :236 and set True at :682. |
| `_do_visuals` :844 | holds. |
| `_do_save` :849 | holds. The "every 5 s" cadence lives in states.py (`SAVE_EVERY` :37, `step` :426-428), not app.py. |
| `_menu_loop` :908 | holds. |
| `adapters.Snapshot` :31 | holds. Frozen dataclass; `of(archive)` at :40. |
| `SavedState` :373, `jack_volume` | holds. Frozen; fields `date, volume, jack_volume=100.0, track_num, tape_id`. `jack_volume` is a field of `SavedState` (:376) and a function `sonos.jack_volume` (sonos.py:1162). |
| `save_state` :406 | holds. |
| `settings.SETTING_KEYS` :24 | holds. `save` :172 holds. |
| sonos.py :954-960 | holds, with a small shift. The `stop`-twice branch is :952-960; the comment is :953-954, `was_playing` :955, the end condition :956, and `_ended, _armed, _slot` :957-960. |
| `sonos.state_to_save` | holds, at sonos.py:1173. On a `SonosPlayer` it returns `dict(current, VOLUME=volume)`. |
| GDPlayer `volume` | holds, with a nuance. `GDPlayer(MPV)` is at GD.py:121. It has no `volume` or `_set_property` of its own; both come from python-mpv. The code uses `player._set_property("volume", v)` and `get_prop("volume")` (GD.py:361 retries up to 20 times). `PlayerAdapter.volume()` (adapters.py:236) wraps it. `SonosPlayer._set_property` is a no-op (sonos.py:563); `get_prop("volume")` returns `_volume` (:541). |

Other corrections:
- The `save` cadence has more conditions than "every 5 s while a show is loaded". `_next_save` is set in `on_playing` (states.py:306). `step` emits `("save",)` every 5 s unless `_player_stopping()` (state `power`/`setup`, or `switching` with no switch). `_do_save` then returns at once if `_playing is None` (app.py:850).
- States are saved by `("save",)` on `ui-player`, so the file is written only after a first play. Other `save` emitters are at states.py:1341 and :1403.

## 1. Workers: ui-player, ui-menu, result path, coalescing

- **Queues.** `App.work` is the ui-player queue (app.py:212) and `App.menu_work` the ui-menu queue (:213). Both are plain FIFO `queue.Queue`s.
- **Routing.** `_dispatch` (:410-421) runs under `_ctl` on ui-app. It drains `controller.take_commands()`. `MENU_COMMANDS = ("visuals","discover","info","update","wifi")` (:50) go to `menu_work`; everything else goes to `work`.
  - `cancel_play` is not queued. It only does `_cancelled += 1` (:415-417).
  - A `play` command gets `_warm(*args[:3])` (starts the Landing holder, :312-324) and `made=_cancelled` inserted after `iso, shownum` (:418-420).
- **ui-player** (`_player_loop` :605-632):
  - It first builds the player (`_first_player`, which can wait on the network for a Sonos room).
  - Then it loops: `work.get(timeout)`, `execute(item)`, and `_idle()` every `IDLE_READ` 1 s (position read plus snapshot rebuild).
  - `execute` (:634-645) calls `getattr(self, "_do_" + name)(*args)`. A failure is logged by type and code. A failed `play` posts `("no_wifi",)` or `("player_error",)`. For names in `COUNTED` it posts `("done", name)` in a `finally`.
  - A `_do_play` can hold the queue for seconds (archive lock, `tape.tracks()`, `insert_tape`, `play`), and everything behind it waits.
- **ui-menu** (`_menu_loop` :908-917): `menu_work.get()` then `self.execute(item)`, one item at a time, so the same `_do_<name>` dispatch applies. A new command only needs a `_do_<name>` method and an entry in `MENU_COMMANDS` to land on this thread.
  - `_do_discover` (:919) is the pattern for a long job with results posted back.
  - Nothing in the loop skips or merges items.
- **Back to the controller.** Workers call `App._post(message)` (:432), which does `inbox.put` and `_wake.set()`. `tick()` (:334-345) drains up to `INBOX_ROUND` 200 messages under `_ctl`, calls `_receive(message)` (:347-408), then `controller.step()` and `_dispatch()`. `_receive` is a plain `if/elif` on the message kind; a new kind means a new branch plus a `Controller.on_*` method.
- **Coalescing today.** There is no generic "newest value only" queue. The nearest patterns are:
  - `_cancelled` counter: `_do_play` returns silently if `made < self._cancelled` (:648-649).
  - Search numbers: `("discover", n)` and `("rooms", n, ...)`; the controller drops stale numbers (states.py:1235-1242).
  - The skip burst: `COALESCE` 0.6 s, one `jump_to` per burst (states.py:744-782).
  - The renderer, where a newer post replaces an unread one (ARCHITECTURE "One renderer").
  - A volume "newest only" would be new.

## 2. Facts for a date

- **Ask.** `_ask(iso)` (:281-284) keeps an `_asked` set and does `work.put(("facts", iso))`, so it is asked once per date per snapshot. `lookup`, `tapes_of` and `artists_of` call it; `tape_rows` does not. It runs on ui-player, FIFO behind any running play.
- **`_do_facts(iso)`** (:860-873): under `archive_lock` it reads `ArchiveAdapter(self._archive).tapes(iso)` and `.venue(iso)`. Venue comes from `archive.best_tape(date, resort=False).venue()` (adapters.py:189-195), with `""` on error. Outside the lock it writes three dicts: `_facts[iso]=(venue, tape identifiers)`, `_artists[iso]` and `_rows[iso]`. When `len(_facts) >= FACTS_KEPT` (2000, :47) it clears all three dicts first, so a venue can vanish and be re-asked.
- **Lookup.** Returns `(artist, venue)`. The artist comes from the snapshot at once. Venue is `""` until facts exist. `_snap`, `_facts` and `_asked` are read and written with no lock and replaced as a whole (see Risks).
- **Venue string.** `tape.venue()` is the archive's cleaned venue line (`showdata.place`, ARCHITECTURE "Archives and tapes"). Whether it includes the city is a Archivary/showdata question, outside my area; I did not check it.
- **No arrival signal.** `_do_facts` posts nothing, and there is no callback or event. The Dial re-reads on its own `VENUE_DELAY` timer (states.py:29). A list screen that wants a redraw on arrival needs one of these (not a design proposal, only what exists):
  - the controller polling `lookup` on its own timer;
  - a new `_post(("facts", iso))` message with a `_receive` branch.
- **Snapshot reset.** The `snapshot` message (:361-370) clears `_facts`, `_artists`, `_rows` and `_asked`. Venues then vanish and re-ask, so a list built from them must tolerate that.
- **Dates for a day.** `Snapshot.dates` is sorted ISO strings and `artists[iso]` is a tuple in tape order. Neither "shows on a month/day" nor "next show of an artist" exists yet. `year_counts` and `show_days` (adapters.py:46-55) are the nearest. The snapshot has no per-artist index.

## 3. Play path (`play` event to the player)

- **Controller.** `_start_travel(iso, shownum, now, years, tape)` (states.py:591-606) runs `lookup`, sets `self.loading = Loading(iso, shownum, now, tape)`, emits `cancel_play` if a different load was in flight, then `_enter("travel")`, `_emit_play()` (`("play", iso, shownum[, row])`) and posts the Travel animation. `_row_random` (:1258) goes to `_hold_play` (:849).
- **App.** `_dispatch` adds `made`; `_do_play` (:647-667):
  - drops itself if `made < _cancelled`;
  - under `archive_lock`: `tapes = list(_archive.tape_dates[iso])`, `_pick`, `artists` (de-duplicated), `titles`, `kind`, `venue`;
  - then, outside the lock: `adapter.insert_tape(tape)`, `adapter.lossless()` (Sonos only), `_set_saved_volume()`, `adapter.play()`;
  - then sets `self._playing=(tape.identifier, venue, iso)` and `self._tape=tape`;
  - then posts `("playing", Tape(artist, date, artists.index(tape.artist), venue, titles, sbd, flac, room, max(1,len(tapes)), tapes.index(tape), matrix), 0)`.
  - `_set_saved_volume` is called after `insert_tape` and before `play`.
- **`_pick`** (:669-676): a `row` means `tapes[row % len(tapes)]`. Otherwise, with more than one artist on the date, it takes the first tape of `artists[shownum % len(artists)]` (tapes are already best-first, via `archive.tape_dates`). With a single artist it takes `tapes[shownum % len(tapes)]`. That last case means `shownum` is a tape index on a single-artist date, not an artist index. For a one-band date with several tapes, a `shownum` above 0 would pick a worse tape; callers pass the artist index, which is 0 there.
- **Controller side of the report.** `on_playing` (states.py:297-318) is dropped unless `_is_current_load` (same iso and `tape.index == want.tape`, or `shownum == want.shownum`). It then clears `loading`, sets `tape` and `play_state="play"`, and sets `_next_save`. If `_arriving()` it goes to Playing with Landing; if on the Dial it reposts the Dial. On a menu level it sets `tape` and `play_state` and nothing else.
- **Failure reporting.**
  - A load exception goes through `execute` to `("no_wifi",)` if `_offline(e)`, else `("player_error",)`.
  - `on_player_error` (states.py:361-363) acts only in `state == "travel"` (`_cant_play`, S18). `on_no_wifi` (:236-240) acts only in `travel` with a `loading`.
  - On the Dial or any menu level a failure is silent, and `self.loading` stays set. The `NO_AUDIO` (20 s) check in `step` (:421-425) covers only `travel` (`_cant_play`) and `dial` (`_cancel_load`). A menu level, the tape list or a notice never times out a load. A later `on_playing` for that load would still be accepted, and a stale `loading` can make a later `on_playing` match.
  - A play dropped by `cancel_play` posts nothing.
- **Sonos differences.**
  - `adapter.is_sonos` skips `_set_saved_volume`.
  - `lossless()` is read after the load.
  - `room = player.room_name`.
  - `insert_tape` can raise `NothingToPlay` (Plex or no playable file, sonos.py:283/291/303) or `RuntimeError` (:821/:843), all logged by type and shown as `player_error`.
  - End of show: a room reading STOPPED twice after playing on the last track gives `_report` and a `playlist-pos` of `None` (sonos.py:952-960). A stop from the Sonos app during the last track also reads as the end.
- **Other load paths.** `_do_switch` (:748-799) loads `self._tape` into the new player and calls `_set_saved_volume()` again (:770).

## 4. Volume and state file

- **File.** `<package>/metadata/etree_state.json` (`adapters._state_path`, adapters.py:361; `config.DB_PATH`). Tests pass `state_path`.
- **Read.** `load_saved_state` (adapters.py:381-403) runs once on ui-loader at boot (app.py:497). It returns an empty `SavedState` on a missing or unreadable file. It reads `DATE`/`DATE_READER`, `VOLUME` (an int or float, not bool, else None), `jack_volume=sonos.jack_volume(loaded)` (100.0 if not a finite number), `TRACK_NUM` and `TAPE_ID`. `self._saved` is then a frozen dataclass, replaced whole. Before the load it is `SavedState()`.
- **Write.** `save_state(current, player, jack_volume, path)` (adapters.py:406-423) runs `sonos.state_to_save`, `json.dumps(indent=1, default=str)`, `mkstemp` in the same folder with prefix `.state-`, fsync and `os.replace`. It is atomic. A missing folder still raises.
  - It does NOT merge. It rewrites the whole file from `current`. `_do_save` (:849-858) builds only `PLAY_STATE, DATE, DATE_READER, STAGED_DATE, VENUE, TAPE_ID, TRACK_NUM, VOLUME`. Keys the classic UI writes (`EXPERIENCE`, `TRACK_TITLE`, `NEXT_TRACK_TITLE`, `TRACK_ID`, `ARTIST`) are therefore dropped by the new UI's save today.
  - The brief's "keeping every other key" needs a read-modify-write helper; `save_state` does not do it.
  - Classic reads those keys with `loaded_state[field]` (livemusic.py:158-162), so a file with only `VOLUME` sends classic to its `except BaseException` handler. It then keeps defaults and writes `INIT` state; that is existing behaviour for UI-written files, but a VOLUME-only file is a new shape.
  - Classic `save_state` (livemusic.py:191-201) refuses to write if the file does not exist (it logs an error). `load_saved_state` there creates an empty file.
- **Who writes.** `_do_save` on ui-player, emitted every 5 s by `Controller.step` and by the commands at states.py:1341 and :1403 (before power/artist/switch). It only runs when `_playing is not None`.
- **VOLUME value on jack.** `adapter.volume()` is `get_prop("volume")`, the live mpv value, read on ui-player at each save. `SavedState.jack_volume` is passed only to `state_to_save`. It matters only on a `SonosPlayer`, where `VOLUME` becomes the boot-time `jack_volume`. `SavedState` is never updated after boot. So a volume screen has to update both `volume` and `jack_volume`, or a Sonos save writes the old number. Replacing `_saved` crosses threads by reference (see Risks).
- **Setting mpv volume.** `_set_saved_volume` (:678-686) runs on ui-player from `_do_play` (:660) and `_do_switch` (:770). It sets `adapter.player._set_property("volume", saved.volume)` once per process (`_volume_set`). It skips `volume is None` and Sonos. Exceptions are logged by type only. The saved volume is not capped at 100 (a stray 130 in the file would be applied).
  - Nothing else in the new UI sets the volume.
  - `_do_audio_device` (:703-709) sets `audio-device` via `_set_property` on ui-player when the controller mutes the jack on sleep.
- **Classic UI use of VOLUME.**
  - `controls.state` initialises `VOLUME=100.0`, then `player.get_prop("volume")` (controls.py:1117/1125).
  - `load_saved_state` sets `state.player._set_property("volume", current["VOLUME"])` (livemusic.py:175).
  - `select_tape` sets it again at :262.
  - Random show forces `max(current_volume, 100)` (livemusic.py:406-408), i.e. classic raises the volume to at least 100 on a random show (it never lowers it).
  - There is no volume control on the classic UI, as the brief says.
- **Tests** pinned to current behaviour (test/test_ui_app.py): :899-901 (save format), :904-914 (Sonos writes the jack's volume), :1064-1071, :1074-1082 (uses `app._saved = SavedState(jack_volume=80.0)` by direct assignment).

## 5. Settings (`ui.json`)

- **File.** `~/.gizzstream/ui.json` (`default_path`, settings.py:43).
- **Load** (:110-140):
  - A missing file gives defaults and an info log; an unreadable file or a non-object also gives defaults.
  - The per-key type checks are in the `checks` dict at :127-128 (`visuals` and `seen_dial_hint` bool; `ambient_delay_s` and `brightness` number; `fps_cap` int). A wrong type keeps the default and logs a warning.
  - On success `result.file = data` and `result.loaded` = deep copy of `{key: getattr(...) for key in SETTING_KEYS}` (:138-139).
  - A new `tour` bool needs three edits: the `Settings` dataclass field (default False, :31-36), the `checks` dict, and `SETTING_KEYS` (:24).
  - A missing or unreadable file returns early with `file={}` and `loaded={}`.
- **Save** (:172-201): `_keep_broken` first. It then builds `out = dict(settings.file)` and, for each key in `SETTING_KEYS`, writes `value` if the key is not in `settings.loaded` or differs from it. This is written through `mkstemp` and `os.replace`, and returns False on OSError. A key equal to its loaded value is left as the file had it, which stays correct because `file` is the original.
  - `loaded` is never refreshed after a save, so later saves keep re-writing changed keys. That is harmless.
- **Visuals flow, end to end.**
  1. `states.Controller.__init__` reads `self.visuals = getattr(settings, "visuals", True)` (states.py:152).
  2. `_row_visuals` (:1264-1267) toggles `self.visuals`, emits `("visuals", bool)` uncounted and redraws the menu.
  3. `_dispatch` sends it to `menu_work`; `_do_visuals(on)` (app.py:844-847) sets `self.settings.visuals = bool(on)` and `ui_settings.save(self.settings, self._settings_path)` on ui-menu.
  4. At boot, `app.main` does `ui_settings.load(known=collections)` and `apply` (:1136-1137), and passes `settings` to `App(...)` and on to `Controller(..., settings, ...)` (:245).
  - `menus.main_rows(band, self.speaker, count, iso, self.visuals)` (states.py:1152) is the row builder and takes the value as an argument.
  - A `tour` flag mirrors this: a `getattr(settings, "tour", False)` read in the constructor and an emitted command routed through `MENU_COMMANDS`.
- **Shared Settings object.** `seen_dial_hint` is saved by `_do_seen_dial_hint` (app.py:711-713) on ui-player, while `visuals` is saved on ui-menu. Both write the same `Settings` object and `ui_settings.save` has no lock. Writes are atomic by `os.replace`, and each save carries all current values, so the last writer wins without losing a key. It is worth knowing if `tour` and `visuals` saves are close together.

## Risks and traps

1. **Thread safety of libmpv property sets.** The brief says libmpv properties may be set from another thread. Python-mpv's `_set_property` goes through `mpv_set_property`, which is thread-safe in libmpv itself. But the codebase has no precedent for setting an mpv property off ui-player except where no show is loading. All current sets are on ui-player, or at boot on classic's main thread. mpv `get_prop` is retried 20 times (GD.py:361). I could not verify concurrency behaviour of python-mpv versions from the repo; check python-mpv/libmpv docs through Context7 if the build needs it (not done: out of my read-only app-wiring scope).
2. **`self._adapter` is not a stable target for ui-menu.** It is None until ui-player has built the first player (a Sonos room can take up to ~30 s: `PLAYER_TRIES` 3 x 10 s). `_do_switch` swaps `self._adapter` in the middle (:769-772) with `_swapping=True` (`_PlayerPost.is_current` already uses this guard). A volume set on ui-menu has to cope with None, a Sonos adapter (no-op `_set_property`), and the jack player that exists only as `_jack`. `_jack` is None while the box started on a Sonos room.
3. **`_volume_set` ordering.** If a level is set before any first play, `_set_saved_volume` would later overwrite it with the old `_saved.volume` unless `_saved` is replaced. `_saved` is frozen and is read by ui-player (`_set_saved_volume`, `_do_save`) and replaced by ui-loader at :497. A boot-time race exists already: ui-loader sets `_saved` while ui-player may run. A volume path that replaces `_saved` from ui-menu would be a second writer with no lock; the replacement is atomic, but a read-modify-write of two fields is not.
4. **Saving with no show played.** `_do_save` is a no-op when `_playing is None`, and `save_state` rewrites the whole file. A VOLUME-only write needs a read-modify-write; if the file is missing or unreadable it must create it. Classic's `load_saved_state` fails on missing keys, as noted in item 4.
5. **Save stalls.** `_do_save` and the volume write share the state file with no lock, written from ui-player and (if on ui-menu) ui-menu. `os.replace` makes each atomic, but a read-modify-write on ui-menu can lose a concurrent ui-player save of `TRACK_NUM`/`PLAY_STATE` (or the reverse). I did not find a lock around the state file.
6. **Tour on a menu level.** On a menu level `on_ended` only sets `play_state="ended"` (states.py:348-349), and `on_playing` on a menu does not enter Playing (:317-318). `loading` is not timed out on menu levels (`step` :421-425), so "a tour load not started in NO_AUDIO is given up quietly" has no existing timer on those screens. Failures there are silent: `on_player_error` and `on_no_wifi` act only on `travel`.
7. **Stale `loading`.** `loading` is matched by `iso` plus `tape` (row) or `shownum`. A tour play for a different artist on the same date must set `shownum` to the artist index, or `_is_current_load` may drop the report.
8. **Ended on Sonos.** A stop from the Sonos app during the last track reads as the end (sonos.py:952-960), so tour mode could start the next show after the user stopped on the last track. This is existing behaviour the brief already notes.
9. **Facts cache.** `FACTS_KEPT` 2000 clear (:867-870) and the snapshot reset (:361-370) can drop a venue that a list had already shown, back to `...`.
10. **`ui_settings.save` blocks on I/O.** It runs on ui-menu for visuals, so a slow SD card there is acceptable; it would not be acceptable on ui-app. `ui-app` must never wait (ARCHITECTURE "Threads and locks").
11. **Tests and fakes.** `test/conftest.py` `FakeMPV` has `_set_property` and `_get_property` dict-backed, so a volume set is testable there. `test_ui_app.py` constructs `SavedState` directly and assigns `app._saved`, so a test that replaces the field type or makes it mutable would need those updated. The fake mpv raises on any command but `loadfile`.
12. **Threads doc.** ARCHITECTURE lists the `ui-menu` jobs as "speaker discovery, Info reads, the update check and follow, the Visuals save. Never the player". A volume set on ui-menu touches the player, so that line (and `docs/UI.md`) would need updating; the app.py module docstring :11-12 as well.

Files read (all absolute): /Users/drayensor/dev/gizzstream/timemachine/ui/app.py, /Users/drayensor/dev/gizzstream/timemachine/ui/adapters.py, /Users/drayensor/dev/gizzstream/timemachine/ui/settings.py, /Users/drayensor/dev/gizzstream/timemachine/ui/states.py (parts), /Users/drayensor/dev/gizzstream/timemachine/sonos.py (parts), /Users/drayensor/dev/gizzstream/timemachine/GD.py (parts), /Users/drayensor/dev/gizzstream/timemachine/livemusic.py (parts), /Users/drayensor/dev/gizzstream/timemachine/controls.py:1110-1130, /Users/drayensor/dev/gizzstream/test/conftest.py:190-220.

Not verified: libmpv/python-mpv thread-safety of `mpv_set_property` (no external lookup done; not in the repo); `tape.venue()` city content; behaviour on a real box.
