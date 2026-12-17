# viz-scenes discovery: ambient flow, controller, renderer (read-only, main at 0ded49c)

## Brief claims checked

Facts bullet "Ambient flow":
- `_open_ambient` (`:998`) sets `_amb_step = 0`: confirmed, `states.py:1002`.
- `_step_ambient` (`:1013`) adds 1 on a track change or every `AMBIENT_STEP = 180.0` (`:44`): confirmed, `states.py:1015` and `:1018-1019`.
- Controller posts `Ambient(view, self._amb_step, caption)` at `:789`, `:1005`, `:1011`: confirmed. `:789` is `Ambient(view, self._amb_step, now < self._caption_until)`; `:1005` is `Ambient(view, 0)`; `:1011` is `Ambient(view, self._amb_step, caption)`.
- `anim.Ambient` (`:659`, fields show, step, caption): confirmed. `MELT_FRAMES = 20` is at `anim.py:75`. `_live` is at `:552` and `warmed_scene` at `:542`. The key is `(show.collection, tuple(show.date), step)` (`:558`).
- "`_live` makes the scene with `warmed_scene()` when the request starts: the first `frame()` runs on the render thread": confirmed, with a correction in wording. The warm-up `scene.frame(0.0)` runs inside `Ambient.start()` -> `_live` (`anim.py:679`, `:547-549`), called from `Renderer._begin` (`render.py:544`). That is on the render thread, but in `start()`, not in `_AmbientRun.frame`.
- Opening pre-builds frames 14-21 from the step-0 scene (`prebuild.py:204`): confirmed. `SCENE["Opening"] = range(14, 22)` is at `prebuild.py:42`. `_scene_picture` (`:204`) calls `anim.warmed_scene(show, 0)` into `ctx["scene"]` (`:209`), on the builder thread. This scene is a separate object from the live one.

Facts bullet "Seconds into the track":
- `on_position(pos, dur, read_at, track)` at `:341`, keeps `_pos` and `_read_at`: confirmed, `states.py:341-357`.
- `sonos.py` `progress` `:550`: confirmed. `adapters.py:258`: confirmed. The jack path is `adapters.py:263`, `time-pos` plus `time.monotonic()`.
- "`next_scene` can get elapsed seconds on both outputs": true with caveats, see item 2.

Facts bullet "Track titles":
- `showdata.py:381` `clean_track`: confirmed.
- `ui/text.py` re-exports it: confirmed, `text.py:6`.
- `screens.py` uses it: confirmed, e.g. `:180`, `:276`.
- `ShowView.track` is the RAW title (`screens.py:49`, "raw title; the screens clean it"). The controller must call `clean_track(view.track, view.n)` itself. `prebuild.text_key` already does this (`prebuild.py:53`).

Facts bullet "Open build that overlaps (show-end, PR 15)":
- `plans/show-end/coding-flow-state.md:3` says four production files change: `ui/app.py`, `ui/states.py`, `ui/adapters.py`, `ui/menus.py`.
- DIFFERS: the brief names only `states.py` and `app.py`. `adapters.py` is also on that branch, and `adapters.progress` (`:258`) is what the elapsed-seconds path reads. Treat `adapters.progress` semantics as possibly changing.
- Cited ranges on main now:
  - `:317-390` covers `on_playing` (311-339), `on_position` (341-357), `on_track` (359), `on_ended` (363) and `_tour_pick` (381).
  - `:566` is `_reset_play` (`:566-575`).
  - `:1550`: not verified. The line is inside the `_emit("switch"...)` region, 1542.
- I could NOT read the show-end diff. `.git/refs/remotes/origin/build/show-end` holds `8f499ecf4be7bc189daa0869c399edf45445f6c1`, and git objects are compressed, so I cannot read them with these tools. No ref is in `packed-refs`. The orchestrator must run `git diff main...origin/build/show-end -- timemachine/ui` (or `--stat`).
- Conflict-prone areas: this build will not touch `on_position`, `_receive` or `adapters.py`. It will touch `_step_ambient`, `_post_ambient`, `_post_play` (`:789`) and the `__init__` (`:179`). Those lines are probably outside show-end's hunks, but this is unverified.

## 1. Controller (`timemachine/ui/states.py`)

**State.** `__init__` sets `self.visuals = getattr(settings, "visuals", True)` (`:157`), `ambient_delay` default 45 s (`:162`) and `self.bands = settings.bands` (`:163`). Line `:179` sets `_ambient_off, _amb_step, _amb_track, _amb_last = False, 0, 0, 0.0`. `_caption_until` is at `:180`.

**Entry.**
- `_step_screens` (`:1620`) calls `_open_ambient` at `:1659-1660` when `_ambient_due` (`:985`) holds: state "playing", `visuals`, not `_ambient_off`, a tape, no hold bar, and idle >= `ambient_delay`.
- `_warm_opening` (`:989`, called at `:1661`) asks for the Opening frames `OPEN_AHEAD = 3.0` s earlier.
- `_open_ambient` (`:998-1005`) does these things:
  - It calls `_pre("closing", view)`.
  - It sets `_amb_step = 0`, `_amb_track = self.track`, `_amb_last = now` and `_caption_until = 0`.
  - It posts `Opening(view, pre)` then `Ambient(view, 0)`.
- `app._Poster.post` (`app.py:75-77`) DROPS an `Ambient` that `== self._after`, the `Opening.after` (`anim.py:616`, `Ambient(self.show)`). Pinned by `test_ui_app.py:3206`.

**Steps.**
- `_step_play` (`:793-813`) calls `_step_ambient` (`:811`) every `step()` when `state == "ambient"`. It then calls `_post_play(now)` (`:813`).
- `_step_ambient` (`:1013-1020`):
  - If `self.track != self._amb_track`: `_amb_step += 1`, `_amb_last = now`, `_pre("closing", view)`, `_post_ambient(now, True)`. The caption is on.
  - Else if `now - _amb_last >= 180`: `_amb_step += 1`, `_post_ambient(now, False)`.
- `_post_ambient` (`:1007-1011`) posts with `knob=` as given and sets `_caption_until = now + CAPTION_SHOWN(7.0)` when the caption is on.

**Progress reposts.** `_post_play` (`:771-791`) reposts `Ambient(view, self._amb_step, now < self._caption_until)` roughly once a second, because the view's bar fraction changes. Each repost enters `Ambient.start`; the same key means `continues`, with no warm-up.

**Consequence for ruling 7.** The `scene` name must be stored in the controller (`_amb_scene`) and repeated in every repost at `:789`. Otherwise `step` stays the same but the scene is recomputed or dropped.

**Entering and leaving.**
- Any control in ambient goes through `_ambient_press` (`:1029`): Month is a cut to the menu (`:1031-1033`); anything else runs `_close_ambient` (`:1022`, posts `Closing`) and `_enter("playing")`. So skip bursts cannot happen inside Ambient; they close it first.
- Also leaving ambient: `on_external_pause` (`:439-441`), `on_ended` (`:373-374`), tour (`_tour_next`, `:395`), and a settings change.
- `_row_visuals` (`:1383`) flips the bool `visuals`. `visuals` is a bool only (`settings.py:31`); there are no other values. It gates `_ambient_due` (`:986`), `_warm_opening` (`:993`), `on_playing` (`:330`) and `_show_state` (`:893`).
- Menu from ambient: `_menu_open` (`:1233-1238`) is a cut (`knob=True`). On return `_show_state("ambient")` (`:893-896`) re-enters ambient only if `visuals`, no `_ambient_off` and play. It sets `_amb_track = self.track` and `_amb_last = now`, then `_post_ambient(now, False, knob=True)` with the SAME `_amb_step`. So:
  - Track changes while the menu was open do not step.
  - The 180 s timer restarts at the return.
  - The screens in between do not keep `HOME`, so the scene is rebuilt on the render thread. It is a cut.
  - The named scene must survive in the controller, or the scene would change identity on return.
- Sleep: `_sleep` (`:960`) enters state "sleep", so `_step_ambient` does not run. On `_wake` (`:965`) it goes through `_show_state` (same as the menu return). A track change during sleep makes no step.
- Return to Ambient from Playing after Closing means a fresh `_open_ambient`: step 0, home scene, Opening.
- `on_slow_scene("Ambient")` (`:228-231`) sets `_ambient_off`. It only blocks re-entry, not the current run.

**What the controller has for next_scene inputs.**
- Collection: `view.collection` (from `Tape.collection`).
- `n = self.track + 1`, built in `_view` (`:755-764`): 1-based, `ShowView.n`.
- `N = max(1, len(t.titles))`, `ShowView.N`.
- Raw title: `t.titles[self.track]`. Cleaned: `clean_track(view.track, view.n)`; the "Track n" fallback applies for nameless titles.
- Band overrides: `self.bands` is a dict of collection -> fields. A `cues` field is not in `BAND_FIELDS` yet (`settings.py:23`), so the controller reads `self.bands.get(collection, {}).get("cues")` after `validate_bands` accepts it.
- Names list: `viz.show_scenes(collection, date)` reads `theme.overrides()`, which is global state. The controller's `self.bands` and `theme.overrides()` should agree (both come from the same settings).

**Do silent set-break tracks count in N?** Yes, on the jack. `app._do_play` builds `titles = tuple(t.title for t in tape.tracks())` (`app.py:665`). `Archivary.py` inserts break tracks ("Set Break", "Encore Break", "Record Flip", etc.) in the tracklist (`Archivary.py:1314`, `:1361`, `:2426-2440`), so `n` and `N` include them. A break track runs ~10 min of silence (`silence600.ogg`), so the deep list (>= 540 s) would fire during one.

**Sonos mismatch, NOT verified.** `sonos.show_urls` (`sonos.py:275-304`) drops tracks with no web file, i.e. local silence files, so the room's slot index runs over a shorter list than `Tape.titles`. `map_track` (`app.py:162`) only handles the speaker switch. I did not find any mapping from slot to title index in `on_position`, so `n == N` ("last track") may never fire on Sonos for shows with breaks, and the title may be off. The owner or implementer should confirm before relying on `n == N` on Sonos.

## 2. Elapsed seconds

**Fields.**
- `on_position(pos, dur, read_at, track=None)` (`:341`) does this:
  - `pos is None` sets `_known = False` and calls `_reset_stall`, then returns. `_pos` and `_read_at` keep their OLD values.
  - Otherwise it sets `_known = True`, `_pos, _dur, _read_at = pos, dur, read_at` and `_player_track = track`.
  - If `track` differs from `self.track` and no burst, no `_verify_at` and not busy, then `self.track, self._pos = track, pos` (`:355-357`). This is how the controller notices a track change in Ambient.
- `_shown_pos(now)` (`:766-769`) is `self._pos + max(0, now - self._read_at)` only when `play_state == "play"`, `not offline` and `_known`. Otherwise it returns `self._pos`, the STALE value, not 0.
- So `elapsed_s` must be: `self._shown_pos(now)` if `self._known and play_state == "play" and not self.offline`, else 0. Do not use `_shown_pos` blindly; it returns the old position when unknown.
- Other writers of `_pos`/`_read_at`: `on_playing` (`:319`, 0 and `now`), `_step_play` verify (`:804`, 0 and `now`), `_tap_skip` (`:855`), `_seek` (`:885`), `:568`, `:1197`, `:1602`.

**Clock.**
- The controller clock is `time.monotonic` in production (`app.py:1179`, `:1183`). `read_at` is `time.monotonic()` on the jack (`adapters.py:263`) and `begun` on Sonos (`sonos.py:921`, `clock=time.monotonic` at `:460`). They agree in production. In tests the fake clocks must be consistent.
- The jack is polled every `IDLE_READ = 1.0` s (`app.py:44`, `_idle` at `:922-930`). Sonos is polled by its own poller; `progress()` returns "remembered values only" (`sonos.py:550`).

**Skip trust window.** `Sonos.progress()` returns `(None, None, read_at)` while `_window_open()` (`sonos.py:556-557`, 4.0 s, `SKIP_TRUST_SECONDS` at `:37`). It follows a jack-side `JUMP_WINDOW = 4.0` (`states.py:36`). In ambient no presses happen, so the window is rarely open. `_verify_at` after a `jump_to` return is the controller's version of the same window.

**Position left over from the previous track.**
- Sonos: position and slot come from one `get_current_track_info` call (`sonos.py:884-886`), and stale reads are set to None (`:921`), so they are coherent.
- Jack: `time-pos` and `playlist-pos` are two separate mpv reads (`app.py:928-929`, `adapters.py:252-263`). A track change can pair the new index with the old track's late position (or the reverse). A false `elapsed` of 300 s at a track start would skip the `< 180` cue and last-track rules; 540+ would fire the deep list.
- Recommendation: at a track-change step pass `elapsed_s = 0.0` (it is the start of the track by definition); use the position for timer steps only.

**Pause.** In ambient, pause closes ambient (`on_external_pause`, `:439-441`; pause via control goes through `_ambient_press`). So elapsed never has to cover a pause while in Ambient.

**Elapsed vs the 180 s timer.**
- The timer is anchored to `_amb_last` (last step, track change, or menu return). `elapsed` comes from the player position. They drift apart: ambient can open mid-track, a menu return resets `_amb_last`, and jitter is one poll (1 s on the jack).
- A timer step at "elapsed 179.x" is below 180 and so repeats the cue or last-track scene. A step at 539.9 misses the deep list (it comes 180 s later).

## 3. `timemachine/ui/anim.py`

**`_Live`** (`:524-539`): scene plus clock `t`, `i`. `at(i, rate)` never goes back and never advances more than `SCENE_LEAP = 1.0` s per frame (`:78`).

**`warmed_scene(show, step)`** (`:542-549`): `screens.scene_for(show, step=step)` then `scene.frame(0.0)`. This is the 100-150 ms hitch.

**`_live`** (`:552-565`):
- `shared[HOME]` is `(key, _Live)` with `key = (collection, date, step)`.
- Hit: it returns `(live, None)` and updates `live.show`.
- Miss: it makes a new `_Live`, stores it in `HOME`, and returns `(new, kept[1])`, the replaced one.
- `shared` is the renderer thread's dict (`render.py:246`, "The renderer thread only").

**Lifetime.**
- In `Renderer._begin` (`render.py:537-540`) every key in `anim.SCENES` (`TUNNEL, HOME, OLD`) NOT listed in the new request's `keeps` is popped. `Opening.keeps = (HOME,)` (`anim.py:612`); `Ambient.keeps = (HOME, OLD)` (`:673`). Closing, Spin and menus drop the scene, so every return to Ambient rebuilds it. That is the "leaving Ambient" case in the renderer.

**`Ambient.start`** (`:678-689`):
- A replaced scene sets `replaced.i = -1` and puts it in `shared[OLD]`.
- `continues` is true when the SHOWN request was an Ambient and nothing was replaced.
- A hand-over (Opening to Ambient) sets `live.i = None`.

**`_AmbientRun.frame`** (`:644-655`): the clock is `live.at(i, rate)`. While `old is not None` and `i < MELT_FRAMES`, it blends with `(i+1)/20`. At `i >= 20` it drops `OLD`. The melt is therefore frame-based; the new scene's t advances from 0 during the melt.

**A new step arriving during a melt.** `_live` again returns `replaced = kept[1]`, the mid-melt scene, and `shared[OLD]` is overwritten. The earlier old scene is lost. The picture CUTS from a blend to scene B alone and then melts B to C (existing behaviour; `test_melt_and_caption`, `test_ui_render.py:3018`, covers the single melt only). So posts should be spaced at least 1 s apart.

**A request replaced while starting.** One slot in the renderer (`render.py:238`, `:312`): the newest post wins. The `_pending/_defer` logic is frame-based, for Opening, and has no "wait until ready".

**Opening handing over.**
- `Opening.start` calls `_live(shared, show, 0)` and sets `live.i = None`. `after` is `Ambient(self.show)`. `Ambient.replaces_follow_up` (`:675`) lets a posted Ambient replace what follows an Opening.
- `scene_for(show, step=0)` gives home name `names[0]` and seed track 0 (`screens.py:254`, `track = s.n if step else 0`).
- Ruling 7 keeps step 0 as the home scene, so the Opening frames and the first Ambient scene match.
- WARNING: `Ambient` equality is by dataclass fields (`show, step, caption`). `_Poster` (`app.py:75`) compares `Ambient(view, 0)` with `Opening.after = Ambient(show)`. A new `scene` field must default so that step 0 posts equal `Ambient(show)`, e.g. `scene=None` for home and step 0 (or `compare=False`). Otherwise the duplicate is no longer dropped and the Opening is hidden.

**Scene seed.** `scene_for` seeds via `make_scene(name, collection, date, colors, track)` (`viz.py:204-209`), where track = `s.n` for step > 0. So a timer step on the same track with the same name gives an IDENTICAL scene restarted at t = 0. The same name with a different `n` gives a different seed. This is why the "next name on repeat" rule matters.

**Thread.** `warmed_scene` runs on the `ui-renderer` thread today (and the Opening's pre-built scene on `ui-prebuild`).

**Existing test.** `test_scene_warmed_first` (`test_ui_render.py:2971`) pins today's design: the warm happens at request start, before the first frame, while the old scene is on show. Draw time under 100 ms. It monkeypatches `screens.scene_for`.

## 4. Where to warm off-thread

**Builder** (`prebuild.py:217-295`):
- FIFO `queue.Queue` of holders, a single thread `ui-prebuild`, started lazily at `queue()`.
- `step()` builds one frame at a time from `p.missing()` using `p.build(frame, ctx)`, and checks `p.cancelled`. `p.finished` is an Event. `YIELD = 0.005` between frames; nice +10 on Linux.
- No priorities. An exception in `build` is logged by `p.kind` and the type; the holder is "finished" with nothing built.
- It already makes a scene off-thread (`_scene_picture`, `:209`), so scene construction on this thread has precedent.
- `Prebuilt` is the only holder type today. A new holder needs `kind`, `cancelled`, `finished`, `missing()`, `build()`, `view`. These are the attributes `step()` touches; see lines 251-269.

**`App` wiring** (`app.py`):
- `pre_for`/`pre_ahead` (`:289-296`) create holders via `_holder` (`:298-313`), one per `(kind, collection, date)`.
- `_warm` (`:315-327`) drops holders of other shows when a show is about to play.
- The controller gets `pre_for=self.pre_for, pre_ahead=self.pre_ahead` at `:248-249`. When those are None (tests), the controller skips them (`states.py:977-983`).

**Practical places to warm.**
1. Controller-side with a new injected callable, same pattern as `pre_for` (None means no warm-up and an immediate post, like today and the `HoldRig` tests).
   - `_step_ambient` asks the app to warm `(view, step, name)` and stores the pending holder. On later ticks it checks `holder.finished.is_set()` (polling, as the app tick drives `controller.step()`, `app.py:346`).
   - When ready it posts `Ambient(view, step, caption, scene=name, warm=holder)`, with `warm` `compare=False`, like `Opening.pre`.
   - `_live` then uses `holder.scene` and skips `warmed_scene`. If the holder is unusable, `_live` falls back to the on-thread warm (today's behaviour).
   - The outgoing scene keeps running because the progress reposts keep carrying the old step and name. It requires a SEPARATE "shown step/name" and "wanted step/name" in the controller. If `_amb_step` is incremented before the warm is ready, the `_post_play` repost (`:789`) would switch the scene at once, which is the hitch.
2. A plain daemon thread in `App`. It is simpler but outside the builder's single queue and nice. The brief allows "a thread like it". The builder is preferable: one background thread, already stopped in `Builder.stop`.
3. Renderer-side warm (`Renderer` runs `start()` elsewhere). Rejected: `start()` returns the run synchronously and `_begin` has no async path. Needs a render.py change, which the brief says is untouched.

**Queue order.** At a track change `_step_ambient` calls `_pre("closing", view)` (`:1016`) first, which queues up to three Closing text frames on the same builder. A warm job queued after them waits behind. That is fine (the outgoing scene keeps running), but a warm may take 150 ms to well over 300 ms to start.

**Races for each place.**
- Newer step while warming: keep one pending holder. Cancel the older one (a flag; a build in progress cannot be aborted, so its result is just dropped). Post only the newest. A track step should override a timer step. The caption flag should start at the melt, not before, or the caption would appear over the old scene (`:789` computes it from `_caption_until`).
- Leaving Ambient while warming: `_step_ambient` runs only in state "ambient" (`:810-811`), so a finished holder is consumed only there. Still cancel and clear the holder in `_close_ambient`, `_menu_open`, `_sleep`, `_open_ambient`, `on_ended`, tour, and when `_warm` drops the show (`app.py:325`), or a stale holder could be matched after re-entry.
- Warm fails: the holder ends with `scene=None`. Recommend posting anyway with the on-thread fallback and one log line, so a melt still happens.
- `Renderer._fail` on a failing `start()` (`render.py:700-719`): the request is dropped, the last picture stays, `_run` is None, and the `_on_error` callback only logs (`app.py:1161-1162`). Every progress repost then retries and fails again, about once a second. This applies to an unknown scene name (`make_scene` raises KeyError) or a bad cue name in `ui.json`. The reference guards only CUES (`in shipped.SCENES`); `names`, `DEEP` and `BAND_DEEP` entries are not guarded. Validate names (`scenes.SCENES`) in the controller or `next_scene`, and validate `cues` scene names in `settings.validate_bands` (as `scenes` is at `settings.py:70-73`).
- Sleep: `Renderer._fall_asleep` keeps the newest request in `_held`; `start()` runs on wake (`render.py:403-404`, `:496-504`) and the fade-in hides a warm on the render thread. Cancel any pending warm in `_sleep`.
- Renderer slot: only one post per round, the newest wins. Because the controller always reposts its current request, nothing is lost.
- GIL: the warm is a single 100-150 ms Python-plus-numpy unit. numpy releases the GIL in large array ops, but Python-level code in scenes contends with the render thread (default switch interval 5 ms). `nice +10` affects CPU scheduling, not the GIL. The fake-clock test harness cannot measure it. Test "no frame longer than a tick" with a fake slow scene, as in `test_scene_warmed_first`, proves ordering, not real GIL cost. Real cost is an H1 bench question on unit 1.
- Packs: the new `artpack` cache is shared between threads (warm on the builder, `texture` for record art on render/prebuild threads). Needs a lock around the one-time conversion.
- `render.py` is untouched by design: tiers, `_Guard` (`:129`; `watch = live.scene` at `anim.py:634` resets per scene) and `on_error` stay as they are.

## 5. Spec vs reference vs ruling 7

All three agree on the base: the order is step 0 -> last track -> cue -> deep -> default. `n` and `N` are 1-based and `N` counts every track.

**Differences and gaps.**
1. **`cues` replace, not prepend.** The reference does `for keys, scene in (cues or CUES)` (`gizz_viz2.py:1509`), so a passed list REPLACES the built-ins. Ruling 7 says "put before the built-in ones". The controller must pass `owner_cues + CUES`. Also: owner words must be lowercased (the matcher lowercases the title and does not lowercase the keys), and the JSON has lists, not tuples (fine for the loop).
2. **Gates.** Rules 1 and 2 are gated by `elapsed_s < 180`, not "at track start", and the controller's timer is not aligned with it. A timer step at 179.x re-picks the same cue or home scene; the "repeat" rule is the only guard. Spec table row 1 says "the last track starts"; the code allows up to 180 s.
3. **Deep index.** The reference uses `deep[int(elapsed_s // 180) % len(deep)]` (`:1533`), which is absolute time, not "one per melt". At 540 s the first pick is index 3 mod len: `deep[0]` for the 3-item `BAND_DEEP` lists and `"scope"` (index 3) for the 4-item `DEEP`. The spec says "one per 3-minute melt" and does not state the start. Timer jitter can skip an index or repeat one (539.9 then 719.9; or 540.0 then 719.9 gives the same index twice). Ruling 7's repeat rule covers the repeat only.
4. **Default.** `names[step % len(names)]` uses the step counter, which includes track steps and cue picks. After a cue scene it is not "the next name after the one on screen". Ruling 7's "take the next name on the list instead" does not say next after what. Recommendation: the next name after the one on screen in `names` (wrapping), and if the on-screen name is not in `names`, `names[step % len]`.
5. **Scope of the repeat rule.** The ruling limits it to "a 3-minute melt". A track change to the same scene is left open. Different `n` gives a different seed, so the picture does differ; a same-name melt is then only a re-seed. Recommend allowing it (no change) for track changes, and applying the rule to timer steps only.
6. **Base of "home scene" at step 0.** `names[0]` after `show_scenes2` is non-`NOT_HOME` for lists with at least one such scene. `or names` makes an all-`NOT_HOME` list possible; then the home scene is a NOT_HOME scene.
7. **Cue vs home.** The last-track rule wins over a cue (earlier in the order). A cue naming the home scene equals `names[0]` and produces a same-scene melt (see 5).
8. **Cue names outside the band list.** Allowed (only `in SCENES` is checked). E.g. `ripple`/`kaleido` for Billy Strings, whose list lacks them.
9. **Cue words are order-dependent.** Rows are tried in table order, so "Run Like Hell" gives `fire` (the "hell" row precedes the "run" row), and "Sun Is Shining" gives `sunburst`. "Dark Star" matches `stars` first. This is by design.
10. **Single-scene list** (valid: `ui.json` `scenes` needs only `len > 0`, `settings.py:71`; duplicates allowed): "take the next name" has no other name. A melt to the same name is unavoidable. Recommendation: allow it, no error, and log nothing.
11. **Next name on screen as well**, i.e. the cue/deep/next name equals the scene on screen: covered by item 5. In the controller track the name actually shown (`_amb_scene`), not just the step.
12. **Unknown title.** `clean_track` gives "Track n" for empty or nameless titles. `cue_for` of "Track 7" matches nothing; `title=""` also gives None. Fine.
13. **One-track show.** `N > 1` makes rule 1 never fire (reference `:1525`), and a track change cannot happen, so only the timer steps. Deep list works.
14. **Last track vs break tracks.** `n == N` counts break entries; see the Sonos caveat above.
15. **Step 0 on re-entry.** `next_scene(step=0)` returns home, so a re-entered Ambient at the last track starts at home anyway.
16. **Repeated steps while paused/asleep.** No steps happen outside state "ambient", so a title with a cue that changed during a menu or sleep gives no cue scene at the return (`_amb_track` is reset at `:895`).

## Tests that pin ambient behaviour and would change by design

- `test/test_ui_app.py`:
  - `:2314` Ambient fields `(step, caption) == (0, False)`.
  - `:2351` track change steps, caption, and 180 s steps; asserts `r.step`/`r.caption` of the posted `Ambient`.
  - `:2369-2430` closing and exits.
  - `:3206` the Opening's `Ambient` dedup (equality with a new field).
  - `:3221` an `Ambient(show, 1, True)` is posted as it is.
  - `:3171`, `:3193` Closing text asked on a track change.
- `test/test_ui_render.py`:
  - `:2971` `test_scene_warmed_first` (the warm on the render thread, monkeypatches `screens.scene_for`; by design it changes).
  - `:3018` `test_melt_and_caption`, `:3065` guard `watch`, `:3079` retarget, `:1922` clock after start, `:1306`/`:1325` guard, `:3310` hold bar over Ambient.
  - They construct `anim.Ambient(GD, ...)` and `Ambient(NEXT, 1, True)`; a new default field keeps them valid if `scene_for(step)` is kept for `scene=None`.
- `test/test_ui_menus.py`: `:1796`/`:1805` visuals; `:2636` opening scene frames equal the live scene; `:2761`, `:2791` (Closing text asked on a track change in ambient); `:346` Month from ambient.
- `test/test_ui_polish.py:304-342` Opening frames; `test/test_this_day.py:702` (ambient tours); `test/test_ui_screens.py:1056` (scenes are given).
- `test/test_ui_app.py:2905-3171` the prebuilt tests build the same `Prebuilt` holders. Adding a holder type to `Builder` must not change `Prebuilt` or `queue()` semantics.

## Open behaviour-level questions (one recommendation each)

1. How should elapsed be passed at a track change (jack read skew)? Recommend 0.0 at the change step; the position only for timer steps.
2. How should elapsed be computed when position is unknown? Recommend `0.0` when `not _known`, play_state not "play", or offline (not the stale `_shown_pos`).
3. What does "next name on the list" mean at the repeat? Recommend: after the name on screen in `names`, wrapping; fall back to `names[step % len]` if the on-screen name is not in `names`.
4. Should the repeat rule apply to track changes? Recommend: no; timer steps only.
5. Deep index: absolute (`elapsed // 180`) as in the reference, or a per-run counter? Recommend a per-track counter that starts at the first deep melt, so each melt differs and jitter does not matter.
6. Owner `cues`: prepend to `CUES` (ruling), not replace. Normalize to lowercase and validate scene names against `SCENES` in `validate_bands`.
7. What if a warm fails? Recommend: post anyway and fall back to the on-thread warm, one log line.
8. When does the caption start with a delayed melt? Recommend: start `_caption_until` when the delayed `Ambient` is posted, not at the track change.
9. How should the controller space steps? Recommend: no new post while a melt (1 s) or warm is pending; collapse to the newest wanted step.
10. Return from a menu or sleep: warm it too? Recommend no; it is a cut already (`knob=True`). Keep the stored name so the scene is the same.
11. The `scene` field default and equality: recommend `scene: str = None` with step 0 and home as `None`, so the Opening dedup (`_Poster`) still works; the warm holder `compare=False`.
12. Sonos `n`/`N` with break tracks (title index vs slot index): confirm on a Sonos Dead show or leave `n == N` as is and accept that it may not fire there.

## Risks

- Hitch: if `_amb_step` is bumped before the warm is ready, the next progress repost switches scenes on the render thread (see item 4).
- Renderer error loop: an unknown scene name drops the request and repeats every progress repost (about 1 per second) with the old picture frozen.
- A new step during a melt cuts (not blends) to the mid-melt scene.
- Merge with show-end: `adapters.py` and `menus.py` are changed there too (per its state file); I could not read the diff.
- The GIL's real effect on 20 fps cannot be shown by fake-clock tests.
- Scene objects cross threads (built on `ui-prebuild`, used on `ui-renderer`); fine if handed over only after `finished` is set and not touched by the builder again.
- Pack cache concurrency (see item 4).
- `theme.overrides()` is global while the controller holds `self.bands`; both must see the same overrides for `show_scenes`.

## Facts versus assumptions

Verified by reading the code: everything with a `file:line` above. Not verified: show-end diff contents, Sonos slot vs title index mapping with breaks, `states.py:1550`, the real GIL cost, and the app's tick period (only that `controller.step()` is called from `App.tick`, `app.py:346`, and `tick()` is called from the loop at `app.py:477`).

Files read: `/Users/drayensor/dev/gizzstream/timemachine/ui/states.py`, `anim.py`, `prebuild.py`, `render.py`, `app.py`, `screens.py`, `settings.py`, `scenes.py`, `viz.py`, `/Users/drayensor/dev/gizzstream/timemachine/sonos.py`, `/Users/drayensor/dev/gizzstream/timemachine/showdata.py`, `/Users/drayensor/dev/gizzstream/plans/viz-scenes/design/gizz_viz2.py` (`:1346-1559`), `/Users/drayensor/dev/gizzstream/plans/viz-scenes/design/SPEC-VIZ.md` (`:165-255`), and the tests listed above.
