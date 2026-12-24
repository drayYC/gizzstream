# paper-stage discovery: controller and app

All references are to `main` at 35c53e5. `states`, `app`, `screens`, `adapters`, `settings` mean `timemachine/ui/<name>.py`. Full paths start with `/Users/drayensor/dev/gizzstream/`. Nothing was run or changed.

## Brief claims checked

| Claim | Found | Where |
|---|---|---|
| `Dial` posted by `_post_dial` :712 | holds | states:712, :727 |
| `Travel`/`RandomTrip` by `_start_travel` :823 | holds | states:823, :840 |
| `Landing` posted by `on_playing` at :413 | holds | states:413 |
| `Spin` by `_post_play` :945 | holds. In ambient the same method posts `Ambient` | states:945, :962-965 |
| `Opening` and `Ambient` by `_open_ambient` :1289; `Closing` by `_close_ambient` | holds | states:1289-1298, :1379-1383 |
| `app._Poster` at app.py:66 sits between controller and renderer | differs in part: `wake(request)` and `hold`/`release`/`sleep` go past `_Poster.post` | app:66-85; states:1264, :2074 |
| Renderer finds requests by name (`render.py:498`, `anim.py:253/297/518/700`) | holds | those lines |
| `on_slow_scene` acts on `Ambient` | holds | states:263-266 |
| `HEALTH_SCENES = ("Dial", "Spin")`, mark written after a counted frame under these names | holds; also needs state dial, playing or paused | app:49, :485-497 |
| `_post_dial(settled=False)` leaves venue empty; reposts after `VENUE_DELAY` 0.25 | holds | states:29, :721, :747, :760 |
| `on_facts` may post the same date again | holds (not the only source, see Traps) | states:1850-1852 |
| Heart only when settled; `lookup` gives venue at once if known | holds | states:714, :724; app:276-284 |
| All bands: `self._combined` {year: shows} "replaces `_year_counts`" | differs: `Dial` carries both `_year_counts` and `combined=`. Any replacing happens in drawing | states:340-344, :728-730 |
| `ShowView` (screens.py:49) has `sbd`, `mtx`, no kind or card flag; `states.Tape` the same | holds | screens:48-67; states:89-108 |
| `App.warm_scene`, `_warm`, `pre_for`, `pre_ahead` ask for prebuilds | holds | app:311-357 |
| `_defer` at `render.py:462`; holds a request back by `waits_for` | holds (and also by `align`, :484) | render:462-488 |
| Every post begins a new run | differs in part: a post may be parked as follow-up or pending, and a run with `continues` keeps the old clock | render:453, :471-488, :592 |
| Hold bar drawn by renderer in top rows | holds | render:358, :933-980 |
| `adapter.view` never fills `View.saved`, takes `kind` only as argument | holds | papermoon/adapter.py:12-39 |
| `Posted` docstring says call `turn` for every post | holds | papermoon/adapter.py:100-118 |
| "Favorite added" is a `Static` notice for `SAVED_SECONDS` 2.0 | holds | states:82, :1238, :1414 |
| Ruling 3: Select with nothing playable is "today's four posts" | holds | states:765-768, :742-744 |
| Ruling 7: texts of `SAVED_HINTS`; a failure says "Couldn't add it" | holds | states:84-85, :1234-1235 |
| `App.on_shown` docstring says renderer's thread | holds | app:476-479 |
| Ruling 4: "a random show" has no Dial before it | differs in one case: hold Play on the Dial starts a random trip straight from a Dial | states:2167-2169, :1167-1175 |
| `main` = `stable` = 35c53e5 | `main` holds by the session's git status; `stable` not checked | - |

## 1. Posts to the renderer

All go through `Controller._post(request, knob=False)` (states:243-251). `knob` ("after a hand") is the only option. The controller has no `prev`, crossfade or cut option. The renderer decides: fade only if `not knob`, the request's `crossfades` is not False, and `type(request)` differs from the current one (render:456, :514-520). While the hold bar is up, a post is parked and only the newest is kept (states:247-248); `_bar_ended` posts it or calls `release()` (:253-261).

| Request (args) | Where / trigger | State | knob |
|---|---|---|---|
| `Boot()` | :226 construction | boot | no |
| `Boot(status="Loading shows", sub=)` | :311 | boot | no |
| `Collecting(collections, done, count, order)` | :317 | boot | no |
| `Boot` "Still looking for Wi-Fi" | :617 slow boot; :1424 return from notice | boot | no |
| `Dial(show, days, year_counts, hot, direction, settled, now_playing, top_left, hint, flash_off, combined)` | `_post_dial` :727-732 | dial | see next table |
| `Travel(show, from_year)` / `RandomTrip(show, years)` | :849 adopted quiet load; :856 | travel | no |
| `Landing(view, pre)` | :413 `on_playing` when `_arriving()` (travel, or No Wi-Fi notice :1399) | playing | no |
| `Spin(view, state=play_state, seek=)` | `_post_play` :965 | playing, paused | no |
| `Ambient(view, step, caption, scene, warm)` | :963 progress or track change; :1298 `(view, 0)`; :1304 | ambient | no; yes at :1070 |
| `Opening(view, pre)` then `Ambient` back to back | :1297-1298 | ambient | no |
| `Closing(view, pre)` | :1383; sets `_spin_at = now+0.6` | ambient to playing | no |
| `Static("CantPlay")` | :904 | cantplay | no |
| `Static("Tapes")` / `Static("Bands")` | :1101 / :1143 | tapes / bandpick | yes on turns (:1108, :1150) |
| `Static("Notice")` | :1414 (sonos, rollback, nowifi L66-70; fav :1238; setup :1516, :1532; speaker :2015, :2018; power :2068) | notice | no |
| `Static("Setup")` / `Boot(SETUP_TITLE,...)` | :1482 / :1492 | setup | no |
| `Static("Volume"/"Menu"/"Confirm")`, `ListMenu` | `_post_level` :1645-1672 | menu levels | yes on turns/toggles (:1751, :1825, :1830, :1877), open from ambient (:1595), list refresh (:1715), rooms (:1814), facts (:1849) |
| `Static("Info")` | :1896 | info | yes on `on_info` :1902 |
| `Boot(("UPDATE",),...)`, artist switch Boot, `ListMenu("Speaker")` | :1909, :1917, :1965, :1995 | update, switching, speaker | no |
| `Boot(("BE RIGHT","BACK"))` / `ShutDown()` | :2049 / :2053 | power | yes / no |
| `renderer.sleep()` | :1254 (hold Day, or 1 h idle :2114-2116) | sleep | n/a |
| `renderer.wake(request)` | :1264, :2074 | the screen left | bypasses `_Poster.post` |
| `renderer.hold(label)` / `release()` | :595 once per bar / :261 | dial, playing, paused | n/a |

### `_post_dial` callers (defaults `hot=None, direction=1, settled=True`)

| Line | Trigger | Arguments, note |
|---|---|---|
| :359 | `_open_dial` after load | settled |
| :374 | `on_snapshot` | current hot, direction, settled |
| :419 | `on_playing` while on Dial (turn in flight, or quiet load) | hot, settled |
| :547 | tour given up | hot, settled |
| :744 | each remaining blink step | settled, `flash_off` |
| :747 | settle, 0.25 s after last detent | hot, direction, settled=True |
| :750 | TODAY IN HISTORY banner ends (3 s) | settled |
| :761 | knob turn | `hot=HOT[control]`, settled=False, **knob=True** |
| :768 | Select, nothing plays | first of four; `flash_off` True, False, True, False at 0, .15, .30, .45 |
| :783 / :796 | Day press / Year press (today in history) | settled, no unsettled post first |
| :804, :875, :889, :916, :1004, :1076 | Stop on Dial, travel stop, cancel load, CantPlay stop, play/pause on Dial, return to screen | - |
| :1687 | `on_favorites`, heart changed, settled, no banner | hot, direction |
| :1852 | `on_facts`, settled and date matches | hot, direction, settled, no knob |

`_post_dial` also: venue is blanked when unsettled or no show (:721); `tapes=`, `bands=` set; `fav` only if settled (:724); `now_playing` set only while play or pause; an empty one-band date changes the collection (:719-720); after a settled post with a show it calls `_ahead("landing", show)` (:733-734).

**Returns.** The only idle return is 30 s (`IDLE_RESET`, :31): Dial back to Playing when `_playing()` (:751-752). `NO_AUDIO` 20 s (:32, :624-630) is a load time-out. `docs/CONTEXT.md:36` says 20 s for the return; the code says 30.

**Flight.** `Travel` gets only the `ShowView` and `from_year` (current tape's year, else `first_year`, :839). No Dial information is passed. Quiet tour load (`_tour_quiet` :513-517) posts nothing; its `on_playing` posts `Spin`/`Ambient` with no `Landing`, or the Dial. The tour's next show is a `Travel` (:506-511) posted from the ended state, so no Dial precedes it. A turn during flight sets state dial while the load goes on (:891-897); when it arrives only a `Dial` is posted (:418-419). The trip gets no `Landing` and is just replaced. `_cant_play` posts `Static` (:899-904); Select retries (:922).

## 2. How app.py joins it

- **`_Poster`** (app:66-85). `post(request, knob)`: an `Opening` with `align=None` and a ready `pre` is replaced by `dataclasses.replace(..., align=pre.angle_index)`. An `Ambient` equal to the last `Opening.after` is dropped (`return`, never reaches the renderer). `_after` is then updated. `__getattr__` passes `hold`, `release`, `sleep`, `wake`, `stats`. Built at app:260 and given only to the Controller (:261-264); `App.renderer` stays the real renderer.
- **Renderer choice** (`main`, app:1365-1379): `settings.look == "paper"` calls `push.prepare(settings)` and uses `push.PaperRenderer` at `paper_fps`; else `Renderer` at `fps_cap`. `PaperRenderer` (push.py:355) does not override `post`, `wake`, `hold`. `App` sees the look only as `self.settings.look`. `push.freeze_memory()` runs on `ui-loader` (app:561-563).
- **`on_shown`** (app:476-479): called on the render thread (`ui-push` in paper), only queues, only `Boot` instances are forwarded. The controller matches by identity `request is self._restart[0]` (states:268-271).
- **Healthy start**: `_check_health` (app:485-491, once) in dial/playing/paused; `_frames` sums `stats()["animations"][name]["frames"]` over `HEALTH_SCENES` (:493-497); then `work("health")`, `record_health` on `ui-player` (:1098-1099).
- **`on_slow_scene`** (app:472-474, render thread) queues `"slow"`; `ui-app` calls `controller.on_slow_scene`. **`on_error`** = `_renderer_error` (app:1352-1353), logs name and error type only.
- **Prebuild**, all requested on `ui-app` under the controller lock: `pre_for` (:311-314), `pre_ahead` (:316-318), `_holder` (:320-335, `Prebuilt(kind, collection, date, rotation)` + `builder.queue`), `warm_scene` (:337-341, `SceneWarm(view, step, name)`). `_warm` (:343-357, landing holder plus `ArtWarm`) is called from `_dispatch` on a `"play"` command (:464-466), so not for an adopted quiet load.
- **Calls into the controller** all on `ui-app`: `handle` (:361-365), `tick` (:367-378), `_receive` (:380-454: playing, track, switched, slow, shown, facts, ...).

**What `_Poster` sees**: the request object and `knob`. **What it lacks for a paper request**: `kind`, `saved` (until added to `ShowView`); controller state (a `Spin`/`Ambient` has only `state`/step); whether a save is pending (`hold` carries only the label "HOLD: SAVE SHOW"/"HOLD: REMOVE SHOW", states:652-665, and `_Poster` does not intercept it); that a `Static("Notice")` or `Static("CantPlay")` is about favorites or anything else (its text is inside a lambda); the trip's Dial (only the earlier `Dial` request it saw); the band screen name and cleaned song title (the paper adapter takes `name`, `clean` as arguments, adapter.py:12). `show_days` and counts are only inside `Dial`.

## 3. Show facts: `kind` and `saved`

**Fields.** `ShowView` (screens:48-67): `collection, date (m,d,y), venue="", track="", n=1, N=1, frac=0.0, sbd, flac, room="", offline, tapes=1, year_text=None, mtx, bands=1, fav`. `Tape` (states:89-108): `collection, date, shownum, venue, titles, sbd, flac, room, tapes, index, mtx, foreign, savable`. There is no `DialView`; the `Dial` request is the equivalent.

**Construction.** `ShowView`: states:721 (Dial, from lookup), :836 (flight, before the load: kind and saved unknown), :936 (`_view`, from `self.tape`; it does not set `bands` or `year_text`); also `prebuild.py:183` (bare). `Tape`: only app:773-776 in production, positional, the last argument fills `savable`; `replace(tape, room=)` in `on_switched`. Tests build both with positional collection and date, so new fields need defaults and go at the end. `ShowView` equality drives `_post_play` dedupe (states:956-959), so new fields take part.

**Where to read them.** One path, on `ui-player`, in `_load_show` (app:730-780): `kind = getattr(tape,"kind",None) or showdata.classify(tape.identifier, "", bool(tape.stream_only()))` (:756); `favorites.set_source(tape, entry, room, down)` sets `tape.saved`/`tape.box` (:759); `_source_of` gives `"the card"` or `"archive.org"` by `favorites.from_card(tape, adapter.is_sonos)` (:769, :834-836); `Tape` is built after that (:773). Both facts are available there. The late-play path posts the same object (:712-720, :777-780).

| Load | kind | saved |
|---|---|---|
| archive.org (`GDTape`) | `.kind`, classified with source text (Archivary.py:2359) | card only if a kept copy covers it |
| phish.in (`PhishinTape`), Plex, local | no `.kind`; fallback with source `""`; `stream_only()` False (Archivary.py:1386, :1567, :1928), so often `unknown` unless the identifier has tokens | Plex/local have `raw=None` (not savable, adapters:41-53) |
| favorite from card / streamed | as its class; `entry = favorites.store.find(show, iso)` (app:744), dropped if the picked row differs (:745-746) | `from_card`: Sonos = `bool(tape.box)`; jack = `tape.saved` and all web tracks covered, so a part copy says False (favorites.py, `from_card` near :1552) |
| another tape (hold Select) | row passed to `_do_play`; tape list uses `getattr(tape,"kind",None)` (app:1092-1096) | same path |
| tour's next show / quiet load | same `_do_play` | same |
| speaker switch | unchanged tape | re-set (app:938-942, :975-977) but the `("switched", ok, target, previous, titles, mapped)` post (:982-983) carries no `saved`; `on_switched` (states:1997-2019) updates only titles and room |
| restored show at start | nothing is loaded: the saved date only sets the Dial (app:585-593; adapters:502) | `self.tape` is None |

**Classify values do not fit the adapter.** `classify` returns `"sbd","matrix","aud","fm","webcast","unknown"` (showdata.py:12, :96-127). `papermoon/adapter.py:9, :32` looks up `str(kind).upper()` against names such as "SOUNDBOARD", "AUDIENCE". Passing the raw value drops sbd and aud; `showdata.KIND_NAMES[kind]` (:14-21) maps them ("RECORDING" for unknown gives nothing). An empty `kind` falls back to `sbd`/`mtx`.

`adapter.same_stage` (adapter.py:42-55) compares code, band, date, venue, kind, room, flac, saved, part: a change in any one makes a new stage.

## 4. Favorites on screen

- **Timing.** The bar appears 0.25 s after the press (`BAR_SECONDS`, input.py:28), fills in 0.45 s (`HOLD_FILL`, render.py:40), the hold fires at 0.7 s (input.py:29, :201-208). So "while Year is held" is at most a 0.45 s window, starting with `renderer.hold(label)`.
- **Release early** gives `hold_cancel` and `tap` (input.py:167-170): bar ends, the Year press still acts (on the Dial, today in history).
- **At the hold** (`_hold_year` states:1217-1227): not a favorite, `_emit_save` sends `fav_save` and **posts nothing**; `_save_from[(band, iso)] = self.state`. A favorite opens the confirm "remove". No label or action with `favorites is None`, during a load, or for unsavable tapes (`_show_of` :1193-1206). Labels only on dial/playing/paused.
- **Result** arrives later (`_do_fav_save`, app:791-809): the `favorites` rows are posted before `fav_saved`. So `on_favorites` (states:1674-1689) posts the heart first (a Dial or `Spin` post), then `on_fav_saved` posts the notice. On failure there is only the notice.
- **Notice**: `Static("Notice")` for 2.0 s, state changes to `notice`, any control or knob only closes it (`PRESS`/`TURN`, states:2149, :2172), then `_return`.
- **Removed**: there is no notice. `_confirm_choose` (:2030-2033) sends `fav_remove` and goes back.
- **Left the screen**: `_save_from.pop(...) != self.state` returns silently (:1232). It compares state names, not the screen instance.
- **Heart**: not refreshed in ambient, nor on the Dial while the TODAY banner shows.

## 5. The art and Playing's states

**Art.** Opens when state is playing, `visuals`, not `_ambient_off`, a tape, no bar, idle for `ambient_delay_s` (45, settings:45) since `max(_touched, _entered)` (states:1276-1278, :2121). `_warm_opening` (:1280-1287) prebuilds ahead. `_open_ambient` (:1289-1298): `_pre("closing")`, enter ambient, `Opening` then `Ambient(view, 0)`. `_step_ambient` (:1367-1377): a track change sets caption True; every `AMBIENT_STEP` 180 s picks a new scene (caption False). `_pick_scene` (:1319-1336) uses `viz.show_scenes`; `_ask_step` asks `warm_for` (:1338-1343) and `_poll_want` waits for that holder (:1351-1365). A press (`_ambient_press` :1386-1395): Month opens the menu (cut, no `Closing`); any other closes (`Closing`), enters playing and runs the Playing action. A **turn** goes to `_to_dial_turn` with no `Closing`: a cut to the Dial. Pause, end and external pause call `_close_ambient` (:555, :485). Holds do nothing in ambient. Notices are not shown over ambient (:2118). Slow guard: `on_slow_scene("Ambient")` sets `_ambient_off` (:263-266).

**Playing.** `_view` (:929-938) carries track, n, N, frac, offline. `play_state` values: play, pause, stop, ended; stop and ended are both state `paused`.

| Event | Where | Post |
|---|---|---|
| pause / resume | `_toggle` :989-1007 | `Spin` with `state=`, bump |
| stop | `_stop` :1009-1017 | `Spin(state="stop")` |
| end | `on_ended` :472-490 | tour: next show; else `Spin(state="ended")` |
| external pause | :549-557 | `Spin` bump |
| offline (no movement 3 s) | :979-981 | `view.offline`, on the next post |
| seek (hold FFWD/RWD) | :1049-1061 | `Spin(seek=(total,pos,dur))`, chip 1.5 s |
| skip burst | `_tap_skip` :1019-1032; `_flush_skip` after 0.6 s | a `Spin` per tap with the optimistic track |
| progress | `_step_play` :967-987 | each tick calls `_post_play`; deduped (:955-960): a change of `frac` only is sent at most once per 1.0 s. It continues in pause only if something changes |
| after `Closing` | :946-949 | paused `Spin` held back 0.6 s |
| Sonos / speaker notices | §1 | `Static("Notice")`, replaces the screen |

## Traps

Verified facts, each a point the architect must settle. No designs here.

1. **A progress `Spin` will cut a paper flight.** After `Landing`, `_post_play` posts `Spin` as soon as the view changes (at most 1 s apart for `frac`). Today `Spin.replaces_follow_up` (anim.py:249-254, names "Landing"/"Closing") parks it as the follow-up (render:471-480). A post without that begins at once (render:460). This includes `seek` and non-play spins, which today cut too.
2. **A paper Landing must not have `waits_for`** (today's: anim.py:517-518). Today's `Spin` also relies on `Landing.after = Spin(show)` and `same_show`.
3. **`wake(request)` skips `_Poster.post`** (states:1264, :2074). A conversion made only in `post` leaves today's picture after sleep or a failed restart.
4. **`_Poster` behaviour to keep:** the `Ambient == _after` swallow (app:78-80) and `Opening.align` (:76-77). `on_shown` relies on `Boot` identity (states:270): a replaced `Boot` breaks the reboot wait (up to its deadline).
5. **Type drives fades.** `_fades` compares `type(request)`; one wrapper class for all would never fade, and differing classes per post would fade mid-screen. Names must stay (GZ-D-052): health, slow guard, `stats()`, and the name checks. `_align_wait` needs `run.angle_at` on a run named "Spin" (render:498).
6. **Same date posted from many places** (§1 table): none may call `turn`. The reverse also holds: Day, Year, snapshot and `_hold_play`'s `set_date` change the date with no unsettled post. `on_snapshot` can change days and counts for the same date.
7. **Ruling 3 "venue at once" against states:721**, which blanks it when unsettled; the heart is also gated. "One controller, same requests" (and the Validation line "with today's look the posted requests are the same") limits how this can be done.
8. **Blink is four posts** differing only in `flash_off` (True, False, True, False), and `flash_off` is cleared by a turn (:755). One `blink()` must be derived from the edge. During a held bar only the newest post survives.
9. **Save flow against ruling 7.** Nothing is posted at hold time; the only signal then is `renderer.hold(label)`. The result is a `Static("Notice")` whose text `_Poster` cannot read, and a notice changes state (controls then only close it). Ruling 1 keeps states and timers, so the postmark has to be drawn for the `notice` state, over a Dial or a Playing the request does not name. The heart post comes just before it. "Couldn't add it" likewise.
10. **Which flights have a Dial** cannot be read from `Travel`. Cases: Select on Dial (yes); hold Play on Dial (Dial on screen, though ruling 4 lists random shows as having none); Menu random, favorites, this day (a menu between); tour (from ended); tape list (`Static` between); adopted quiet load; `Landing` after the "No Wi-Fi" notice; a second trip replacing the first; Select on CantPlay (retry).
11. **`Landing` is not the only way a load ends.** A quiet load posts `Spin`/`Ambient`; a turn in flight ends with a `Dial` only, so a trip object must be dropped on any non-flight post.
12. **`saved` goes stale** after a speaker switch (no field in the `switched` message; `flac` has the same gap today), after a background copy finishes, and after a favorite is removed (files kept, app:811-817). `from_card` calls `tape.tracks()`, which may fetch metadata; call it where app:769 does.
13. **`kind` strings** need `KIND_NAMES` (§3). phish.in/Plex/local mostly classify as `unknown`.
14. **Art in the paper look:** the controller still calls `warm_scene`, `_warm`, `pre_for`, `pre_ahead`, so today's scenes, landing and opening frames are still built on `ui-prebuild`, and `_poll_want` (the 180 s step) waits on that warm. Ruling 10 jobs (stage at 0.45 s of flight, Dial at 1.2 s, rose) have no controller call; they must come from the run side or `_Poster`, and `_warm` runs for the landing only on a `"play"` command.
15. **Art exits:** turn and Month are cuts with no `Closing`; sleep/wake returns to ambient as a knob-style cut (:1070) with no `Opening`.
16. **Song-only posts:** `_view` leaves `bands` at 1 and the flight's `ShowView` has no track or kind, while `_view` later has them. `venue` differs between the lookup (flight) and the loaded tape, which would count as a new stage.

## Verified and not verified

- Verified by reading code: everything with a line number above. The `from_card` line (favorites.py, about :1552) was read earlier and is approximate.
- Not verified: how `anim`/`screens` use `combined`; `PaperRenderer` internals beyond not defining `post`/`wake`/`hold`; prebuild and tests (other areas); `stable`; any runtime behaviour. Trap 1 follows from `_defer` and `_post` as read, not from a run. `docs/ARCHITECTURE.md` was not read.
