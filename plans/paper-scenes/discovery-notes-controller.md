# paper-scenes discovery: CONTROLLER

Repo `/Users/drayensor/dev/gizzstream` at e8965d5, read-only, nothing run. Paths are relative to `timemachine/ui/`. I found nothing that contradicts a requirement. Traps T1 to T4 affect the design.

## Brief claims checked

- `_pick_scene`, `_ask_step`, `_melt`, `_poll_want`, `_step_ambient` at `states.py:1339`-`:1404`: holds (`:1339` is `_elapsed`, `_pick_scene` starts `:1346`).
- They use `viz.show_scenes`, `scenes.next_scene`, `scenes.other_scene`, `AMBIENT_STEP`=180, `MELT_GAP`, `warm_for`: holds (`states.py:44-45, 1346-1404`).
- `app.py:270` leaves `warm_for` out in the paper look: holds.
- Only the Controller knows the position, 0 when unknown, and all titles: holds (`states.py:1339-1344`, `tape.titles`). The paper side gets only `view.frac` and seek text.
- `anim.Ambient` carries `step` and `scene`; the paper look ignores both: holds (`anim.py:732-734`; `paper.py:1130-1144` reads `request.show` and the request class only).
- GZ-D-058 fields: holds with a nuance. The decision text is about `data` (`docs/UI.md:1270`). "Out of comparison and print" is the code convention (`anim.py:173-175, 506-507`).
- Guard watches `run.watch`, calls `on_slow_scene("Ambient", fps)` under 12: holds (`render.py:50-51, 801-807`).
- A new `watch` object starts a new count: holds (`render.py:171-201`, identity test).
- `on_slow_scene` turns all art off until the next start: holds with a nuance (`states.py:280-283`). It only blocks later openings and restores; art already on screen stays.
- A rose is still made for every show after that: holds (`paper.py:958-962` is gated by `self.visuals()`, which is `settings.visuals`, `app.py:265`).
- `App._snap.artists` has the bands of every date: holds (`app.py:283-291`).
- `_venue_of` gives a venue only when read: holds (`app.py:293-296`).
- `_ask(iso)` reads once a date (`FACTS_KEPT`): holds with a nuance, see T8 (`app.py:318-321, 1092-1106`).
- Ruling 2, "position unknown counts as 0 s, as today": holds. "No 3-minute step from it" is new: today's timer is wall clock and steps anyway (`states.py:1399-1404`).
- Ruling 10, limit of 12: holds (`render.py:50`). Ruling 11, the switch stops the rose being made: holds; the guard's off state does not (above).

## 1. `states.py`, the ambient path

State: `_amb_step, _amb_scene, _amb_warm, _amb_want, _amb_count, _amb_melt, _amb_track, _amb_last` (`:181-184`), `_ambient_off` (`:214`), `AmbientWant(step name caption warm)` (`:128`). No `papermoon` import (`:20`). The paper-only knowledge is the `paper` flag and `_data` (`:252-254`).

- **Enter**: `_ambient_due` `:1303-1305` (playing, visuals, not off, tape, no hold bar, idle for `ambient_delay`) leads to `_open_ambient` `:1316-1325`. It resets `_amb_step=0, _amb_track, _amb_last`, `_amb_scene="", _amb_count=0`, enters "ambient" and posts `Opening(view, pre)` then `Ambient(view, 0)`. `_warm_opening` `:1307-1314` runs `OPEN_AHEAD`=3 s earlier, but only calls `_pre`, a no-op in paper.
- **Step** (`_step_ambient` `:1394-1404`): on a track change, `_ask_step(_pick_scene(now, False), caption=True)` with elapsed forced to 0; after 180 s, `_pick_scene(now, True)`, skipped when None.
- **`_pick_scene`** `:1346-1363`: step = `_amb_count+1`; names from `viz.show_scenes`; title = `screens.clean_track(view.track, view.n)` if `0<=track<len(titles)`; timed steps avoid the shown name.
- **`_ask_step`** `:1365-1370` drops the earlier want, counts, calls `warm_for`. **`_poll_want`** `:1378-1392`: with no holder (paper) it melts at once; with one it waits for `ready` and `MELT_GAP`, and drops a failed one. **`_melt`** `:1372-1376` posts `Ambient`.
- **Redraw**: `_post_play` `:983-984` posts `Ambient` only when the view changed (frac-only changes at most once a second, `:980`). Fields: view, `_amb_step`, caption for `CAPTION_SHOWN`=7 s, `_amb_scene`, `_amb_warm`.
- **Restore** (`_show_state` `:1089-1091`, from menu close, return, wake, Wi-Fi/setup exit): same scene, `_amb_track=self.track`, `_amb_last=now`.
- **Leave**: `_close_ambient` `:1406-1411` posts `Closing`; callers are loading/paused report `:439-442`, show ended `:502`, tour next show `:525`, external pause `:572`, press `:1419`. Menus and the dial are cuts: `_ambient_press` month `:1415`, turn `:909-915`, `_menu_open` `:1627-1632`. Every `_enter` drops the want (`:662`).

| Event while ambient | Effect |
|---|---|
| New song | `on_position` sets `track, _pos` (`:463`); next step sees `track != _amb_track` |
| Skip burst | No direct skip from ambient: the press closes it first (`PRESS["playing"]`); `_tap_skip` `:1040-1068` then coalesces 0.6 s. Player-side track changes each re-pick |
| Seek | A press closes first. A seek made in the Sonos app changes no track and does not reset the 180 s timer |
| Pause (external) | `_close_ambient`, leaves Ambient (`:566-574`) |
| Tour next show | `_tour_next` closes and travels (`:523-528`). From a menu it is `_tour_quiet` `:530-534` |
| Menu | Entered without `Closing`; restore as above |

## 2. `anim.py`: requests with a scene or step

- `Ambient` `:721-754`: `show, step=0, caption=False, scene="", warm=None(compare=False)`. `name="Ambient"`, `after=None`, `keeps=(HOME, OLD)`.
- `Opening` `:658-687`: `show, pre(compare=False), align`. `after` is `Ambient(self.show)`. It has **no scene field**, and `start` takes step 0 (`:682`).
- `Closing` `:774-795`: `show, pre`. `SceneWarm(show, step, name)` is in `prebuild.py:219-269`; `warmed_scene` and `_live` in `anim.py:595-628`.
- Paper-only field precedent: `field(default=None|False, compare=False, repr=False)` (`anim.py:173-175` `Static.about/data`, `:506-507` `RandomTrip.favorite`, `:352` `Boot.data`). `warm` and `pre` are `compare=False` only.

## 3. `app.py` wiring

- `_paper` `:261`; `paper.Front(renderer, builder, clock, self._venue_of, today, lambda: settings.visuals)` `:262-265`, inside `_Poster` `:266`. The `paper` import is inside the branch, so today's look never loads it.
- `Controller(...)` `:267-271`: `pre_for, pre_ahead, warm_for` are None in paper. A chooser goes in as one more keyword here, next to `warm_for`, stored at `states.py:175`. Define it in `app.py`/`paper.py` and import `papermoon.program` only inside the paper branch (it pulls in every scene module, `program.py:5`).
- Known by the Controller: date, collection, `tape.titles`, `n/N`, track, elapsed, band overrides `self.bands` (`states.py:197`; `scenes`, `cues`).
- Known by `App`: `_facts`, `_artists`, `_snap`; the show arrives as `("playing", shown, 0)` (`:418-419, :735`).
- **Night and seed: not in `app.py`.** They live on `ui-renderer` (`paper.py:827` `kept_night`, `:828` `night`); `ui-app` reads only `scene.night` (`paper.py:1252`).
- Program API: `order(code, seed, own=None, art=True)` and `scene_for(names, n, N, title, elapsed, code, shown=None, own_cues=())`, None means stay (`papermoon/program.py:124-171`); `make(kind, st, stops)` `:117-121`.
- The paper side already makes things ahead: after `AHEAD`=1.2 s of Playing, `make_ahead(night)` `paper.py:654-655, 939-943`. `ArtPart` stays on Playing until the rose is made (`:764-771, 795-807`), which fits ruling 4 at first opening. The Controller is in "ambient" meanwhile; a press then falls back cleanly (`:1151-1154`).
- The paper song name rises from a change of view (`paper.py:786-793`), not from `caption`; on return from a cover it does not rise (`:740`).

## 4. Slow-scene guard

| Step | Where | Thread |
|---|---|---|
| ui-push reports the push | `push.py:410-412` | ui-push |
| `_take` → `_count` → `_judge` | `push.py:414-428` | ui-renderer |
| `_guard.add(run.watch)` → `_call(on_slow_scene, name, fps)` | `render.py:801-807` | ui-renderer |
| lambda → `App.on_slow_scene`, queues `("slow", name, fps)` | `app.py:1393, 486-488` | ui-renderer |
| `c.on_slow_scene` | `app.py:460-461` | ui-app, under `_ctl` |

- Paper `watch`: `_Run.watch = part.watch` (`paper.py:280`); `Part.watch=None` (`paper_lists.py:87`); only `ArtPart` sets it, to `self.rose`, after the opening move (`:755, 784`). Menus and Playing reset the count. The name is "Ambient" through `AFTER` (`paper.py:49`).
- The guard runs only if the fps cap is at least 12 (`render.py:804`; paper cap is `settings.paper_fps`, `app.py:1391`). It judges only the request still on show (`push.py:427`). It fires once per watch object.
- Art is turned off by `_ambient_off` (ui-app) alone. The switch is `Controller.visuals` (`states.py:1902-1903`, immediate) and `settings.visuals` (written on ui-menu, `app.py:1046-1049`, slightly later).
- **Rulings 10 and 11 need**: (a) the scene's kind with the report, which today carries only "Ambient" and fps, although `scene.part.watch` is at hand on the calling thread; (b) a left-out set that the chooser on ui-app can read, kept until restart; (c) a repost or step so the slow scene is replaced now, as nothing is posted today; (d) `_ambient_off` only after the third; (e) `visuals` in `app.py:265` to include that off state, so nothing is made (a late-bound lambda can reach `self.controller`); (f) a per-show pass-over for a failed make, which today is `rose_failed` (`paper.py:953-956`).

## 5. Venues for the drive (ruling 9)

- `_ask` `app.py:318-321`: adds to `_asked`, puts `("facts", iso)` on `self.work`, a plain FIFO shared with play, stop and seek (`:225`).
- `_do_facts` `:1092-1106` (ui-player, under `archive_lock`) fills `_facts[iso]=(venue, names)` and posts `("facts", iso)`; `ui-app` calls `Controller.on_facts` (`:466-467`). The venue is per date from `best_tape(date)` (`adapters.py:240-246`), not per band.
- Next dates: ISO keys of `_snap.artists` after this show whose tuple holds its collection.
- `_player_loop` `:684-711`: `work.get` with a timeout, `execute`, then `_idle` each `IDLE_READ`=1 s. **Nothing publishes "idle".** `work.empty()` read on ui-app is also true while ui-player is inside a long play or load.
- Hooks, both assumptions about design: (i) in `_player_loop`, when `work.empty()` and no `_late` load, ui-player takes one date from a wish list that `ui-app` fills; this is exact about idleness. (ii) `ui-app` calls `_ask` for the next date on each `facts` reply when a ui-player idle flag is set. Brief's wording names `_ask`, so (i) should keep its `_asked` bookkeeping.
- Drive wanted: `"drive"` in `order(...)` or `program.cue(title, own) == "drive"` over `tape.titles` (`program.py:139-145`).
- Stops must reach the maker: `Scene` has no `venue_of` (only `Front` does, `paper.py:1240`), so they go in a request field or a callable.

## Risks and traps

- **T1. The first `Ambient` after `Opening` never reaches `Front`.** `_Poster` swallows an `Ambient` equal to `Opening.after` (`app.py:78-81`), and `compare=False` fields do not break equality. The opening's chosen scene must travel on `Opening` (or by another route).
- **T2. The Night seed depends on the venue.** `Night.seed = rng.next()` comes after a draw count of 34 snow bits or 13 others (`papermoon/night.py:117, 122-127`), and weather and venue come from the parsed venue line. `(collection, date)` alone cannot give it, and a Night with venue "" can differ from the one made once the venue is known. That would break "same scene twice". The architect must say which Night the order is taken from, and keep the order once per show.
- **T3. The 180 s timer is not the song's 3-minute part.** `_amb_last` counts from the opening, the last change or a restore; `scene_for` counts `elapsed // 180`. The paper path has to step on a change of part.
- **T4. A restore swallows a song change.** `states.py:1090` resets `_amb_track` and `_amb_last`, so a song that changed under a menu brings no new scene and the old one returns.
- **T5.** `scene_for(shown=...)` can give another scene than `shown=None` at the same moment (`program.py:164-166`). Passing `shown` at an opening breaks "same scene twice"; a None result must not count a step or drop the want (today's track path passes the name to `_ask_step` unchecked, `:1397`).
- **T6.** The paper side cannot call the chooser at make-ahead time: it has no title or seconds. The wish has to come from the Controller. `_belong` and `drop` cancel made things on a show change or sleep (`paper.py:874-883, 969-974`).
- **T7.** `_to_art` only updates the view while art is on (`paper.py:1134-1136`), so a new scene on a later `Ambient` needs new handling there. `ArtPart.back` restarts the scene clock (`:740`).
- **T8.** `_facts` is cleared at `FACTS_KEPT`=2000 but `_asked` is not (`app.py:1099-1102`), and a failed facts read posts nothing (`:718-721`). In both cases that date is never asked again until a new snapshot. A one-at-a-time chain waiting for the reply would stall.
- **T9.** Any `facts` reply redraws THIS DAY whatever its date (`states.py:1927-1928`), so background asks cause redraws there.
- **T10.** `builder` is one FIFO (`prebuild.py:309-333`). Ruling 5 (stage and postmark ahead of any scene not begun) cannot come from queue order; `paper.py` must hold or cancel the scene job. This overlaps the prebuild area.

Not checked: nothing was run. Threads are from reading the code. `Scene` internals, `papermoon` scene modules, settings, art packs and tests are left to the other discoverers.
