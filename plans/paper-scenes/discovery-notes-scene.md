# paper-scenes, discovery notes: SCENE

Repo `/Users/drayensor/dev/gizzstream`, main at e8965d5. Bare names like `paper.py:682` are under `/Users/drayensor/dev/gizzstream/timemachine/ui/`, and `papermoon/x.py` is under that too. `hands.py` is `/Users/drayensor/dev/gizzstream/plans/paper-engine/design/tools/hands.py`. Nothing was run. Nothing in the brief contradicts the code in a way a requirement rests on.

## Brief claims checked

- `ArtPart` at `ui/paper.py:682` knows one scene, the rose: holds (`paper.py:682-807`, `:129-132`).
- `rose_for`, `_ask_rose`, `rose_failed`, `_belong`, `_drop_rose` at `:945-984`: holds (`:945`, `:953`, `:958`, `:969`, `:981-984`).
- "make it once for a show": holds (`:959`, `:969-974`). One addition: a drop while the job is unfinished cancels it, so it is asked again (`:882-883`).
- `_bloom` draws the first picture at `ART_FROM` = 6.0: holds (`:75`, `:129-132`).
- `_to_art` `:1130` only updates the view while art is on: holds, "on" meaning not closing and not away (`:1134-1136`).
- Record opens from the moon; from the middle (80, 64, r 8) is not built: holds (`paper.py:779` passes `record.MX, MY, MR` = 121, 38, 29 from `papermoon/record.py:11`; `hands.py:713` is the middle). `KNOWN` already holds the middle (`papermoon/record.py:122`).
- `ArtPart.back` brings art back open with no record: holds (`paper.py:730-741`).
- `ui-prebuild` takes jobs in order, one at a time, not interruptible: holds (`prebuild.py:309-362`).
- Paint about 1.4 s, Band art about 0.5 s: not verifiable without running.
- `program.py` has order, scene_for, cue, known, make, OLD, SCENES; scene_for wants n from 1: holds (`papermoon/program.py:8-25`, `:86-167`; `:163` does `max(1, n)`).
- Guard under 12 a second; a new watch object starts a new count: holds (`render.py:171-201`, `:801-807`).
- "the scene still makes one unused rose for every show" after the guard: holds (`paper.py:959` asks only `self.visuals()`, which is `settings.visuals`, `app.py:265`).
- `hands.Art.plan` as the next-song rule: holds (`hands.py:674-680`).

## 1. The art path today (`paper.py`)

**State.** `ArtPart` (`:682-807`) holds `under` (the Playing part beneath), `opens`, `rose`, `since`, `closing`, `away`, `then`, `_of` (rose's show), `_first`/`_old` (the two opening pictures), `_from`/`_back` (the two closing pictures), `_reached`, `_song`, `_named`.

**Open.** `_to_art` (`:1130-1144`): art already on and not closing/away gives `under.update(view, "play", None)` only. Otherwise `under = part.under or play`, then `ArtPart(self, under, isinstance(message.request, anim.Opening))`.

**Picture** (`:754-793`):
- `watch = None`; not away: `under.follow(now)`; a rose of another show is dropped, `opens = False` (`:764-765`).
- No rose: `_come_on` (`:795-807`). It returns without a rose while `under.waiting`; else `made = scene.rose_for(under.night)`; if opening, `_old = under.picture(now)`; then `rose, _first = made`, `_of`, `since`.
- Still no rose: shows Playing (`under.picture`), records `_song`. `moving = opens and not scene.rose_failed`.
- Opening, `s < motion.OPEN` (0.8, `papermoon/motion.py:124-125`): `record.through(st, _old, _first, p, MX, MY, MR, turn)`, two still pictures.
- After: `rose.draw(ART_FROM + s - (OPEN if opens else 0))`, `watch = rose`.
- Song name: `(n, track) != _song` sets `_named = now`; `messages.caption(image.copy(), st, motion.named(now - _named))`. Caption reads `st.v.track`, `st.v.n`, `st.v.frac` (`papermoon/messages.py:220`).

**Close.** `close()` (`:704-716`): for another show sets `away`; else `closing = clock`, `under.update`, `_from = scene.picture`, `_back = playing(st, 0.0)` (drawn on `ui-renderer`). Picture: `record.through(night, _back, _from, min(p, _reached), MX, MY, MR, turn)`, so it closes from how far the opening got. `current()` (`:743-752`) ends it with `scene.play(under.night)` then `update(*then)`.

**Other entries.** `_to_closing` (`:1146-1154`) closes only if art is on with a rose and `since` set, else shows Playing. `_to_playing`/`_show_playing` (`:1086-1110`): closing art stores `then`; away art updates `under`; art with no rose keeps `under` as the part; art with a rose, open, falls to `self.play(...)`, a cut. `leave()` (`:718-725`) serves `_to_saving` (`:1121-1128`). `cancel` (`:727`) cancels only `under`.

**Back from a cover.** `back(message)` (`:730-741`): a non-art message, or closing, or away, gives `under.back`. Else `under.follow`; another show gives None; else `opens = False, since = None, _song = None, _named = -inf` and returns self. The rose object is kept, but its clock restarts at 6.0.

**The hand-over to `after`.** A run gets a length when the part is still, or has an `after` and is not moving (`:282-283`). So an Opening screen lasts through the wait for the rose and the record, then hands to the after screen named `"Ambient"` (`:1295-1296`).

**Differences from the artifact** (`hands.Art`, `hands.py:660-734`): a change takes `old` = the shown scene, `at` = (80, 64, 8), and a new clock (`:698-713`); closing always uses the moon (`:715-734`). `shown` moves only at `p >= 1`, so a close mid-change shows the previous scene there, while ruling 6 says close from what is on screen. The plan is made after 1.8 s idle.

## 2. Messages and requests that reach the art

**Steps and threads.**
1. Controller posts `Opening` then `Ambient(view, 0)` back to back (`states.py:1324-1325`); later `Ambient` (`:984`, `:1331`); `Closing` (`:1410`). `ui-app`.
2. `Front.post` then `_queued` (`paper.py:1267-1296`): `_kind` (`:1298-1307`, `KINDS` at `:35-37`: Opening and Ambient are `"art"`, Closing is `"closing"`), makes `Message(kind, request, name, at, venue)`, `scene.put` appends under `_lock` (`:834-872`), returns a `Screen`. `ui-app`. The message is queued before the renderer has the request.
3. `Screen.start` calls `scene.take(message)`, which applies the batch up to that message (`:257-259`, `:834-872`). `ui-renderer`.
4. `_apply` (`:885-899`): covers dispatch straight; a `SHOWS` kind sets `show`/`state` and calls `_belong`; an active cover is uncovered first; then `_to_<kind>`.
5. `_Run.frame` calls `scene.draw()` (`:277-286`, `:1176-1198`): `part.current`, `_paint`, `picture = part.picture(now)`. `ui-renderer`.
6. `on_shown` arrives on `ui-push` and only queues (`push.py:263`, `app.py:490-495`). The guard verdict is reached on `ui-renderer` (`push.py:414-428`, `render.py:801-807`) and only queues (`app.py:486-488`).

**Other inputs.**
- `post` of a non-paper request, and `sleep`: `put(drop=True)` (`paper.py:1267-1296`). While asleep every put drops, so only the newest is kept.
- `hold`/`release` (`:1249-1257`): queues or cancels the postmark job from `ui-app`; reads `scene.night` once.
- `Screen` has no `replaces_follow_up` (compare `anim.py:740`), so a newer post takes over at once. All are class `Screen`, so no crossfades.
- In the paper look `warm_for` is None (`app.py:270`), so a step posts its melt at once (`states.py:1365-1392`). The paper scene ignores `step`, `scene`, `warm`, `caption`: repeated `Ambient` posts just update the view.
- After a menu with no Closing, the app re-enters ambient "as a cut" (`states.py:1088-1089`) and posts `Ambient`; that is what reaches `ArtPart.back`.

## 3. Jobs

`paper.Job(kind, make)` (`paper.py:195-223`): `view`, `finished`, `cancelled`, `failed`, `result`, `frames`. `build` stores `result`, or sets `failed` and re-raises. `cancel()` only sets the flag.

`prebuild.Builder` (`prebuild.py:309-387`): one FIFO `queue.Queue`, one current `_job`, thread `ui-prebuild` started lazily, niced 10. `queue()` `:321-334`; `step()` `:336-362` skips cancelled jobs, on an exception logs a warning with the type and sets `finished`. No priority, removal, pause or "busy" query. Shared with today's look (`SceneWarm`/`ArtWarm`, `:219-306`).

| Job | Who asks, when | Thread asking | Result held by, until | Cancel | Failure |
|---|---|---|---|---|---|
| `stage` (flight) | `FlightPart._ask` (`:475-483`): at `FLIGHT_ALONE` 0.45 s (`:523`) or on landing (`:445`) | renderer | the FlightPart | `FlightPart.cancel` (`:440-531`) | `_come_down` makes it on the renderer (`:485-496`); `LANDING_LATE` 5 s |
| `stage` (Playing) | `PlayingPart._want` (`:572-581`) | renderer | PlayingPart until `_take_over` (`:611-625`) | part's cancel drops wanted | made on the renderer; waits `STAGE_LATE` 1 s |
| Dial | `Scene.make_ahead` (`:939-943`) | renderer | `_dial_job`; taken or discarded at the next fresh Dial (`:1030-1061`) | `_drop_dial` (`:976-984`) | Dial made on the spot |
| rose | `_ask_rose` (`:958-962`) from `make_ahead` (after Dial) and `rose_for` (`:945-951`) | renderer | `_rose_job`, for the show's life: until `_belong` changes show, or a drop while unfinished | `_drop_rose` | `rose_failed` (`:953-956`); Playing stays, no retry while the job is held |
| postmark | `Front.hold` (`:1249-1257`) at `SAVE_HOLD`, over a screen, awake | **app** | mask on `night.shelf` (`papermoon/favorites.py:94`); `Front._mark` holds the job | release before `LET_GO` 0.3 | date stays, heart comes on (`:299-305`) |

`make_ahead` is called only from `PlayingPart.picture` when `state == "play" and not waiting and now - scene.up >= AHEAD` (1.2 s) (`:654-655`). So it is asked only while Playing is the picture being drawn.

**What rulings 4 and 5 would have to change.**
- Newest wish only: `_ask_rose` is a single slot asked once (`if self._rose_job is None`). A scene wish needs a key (show plus name, see Risks), and a replace step that cancels the older job and drops its reference.
- Three wishes: opening scene (asked at the rose's point), next song's scene (once open: a new call site in `ArtPart`, since `make_ahead` is not reached under art), and a step's scene.
- Ordering: a queued job cannot be moved. Two options, the architect's choice. (a) `Scene` holds the wish and queues it only when no flight part is on and no stage or postmark job is unfinished, so at most one scene job is ever in the Builder. (b) Priority or gating in `Builder`, which today's look shares and where "nothing changes".
- Under (a), the gate must cover the 0.45 s of a flight before its stage job exists, and must see a postmark queued from `ui-app`.
- At most two held: needs explicit slots. Today one result (the rose) is held, plus the Dial's.

## 4. Covers

`COVERS` = list, message, volume, info, code, collecting (`paper.py:39`). Parts are in `paper_lists.py`: `Part` base `:76-107` (`back(message)` returns None for a Dial, else self), `ListPart :242`, `PlainPart :311`, `MessagePart :334`, `StillPart :371`, `VolumePart :385`, `CodePart :395`, `CollectingPart :411`, `InfoPart :467`.

- Cover on: `_cover` keeps `part.under` = the ArtPart, rose included (`paper.py:903-935`). The cover draws from its own backdrop (under art, `under.night`).
- While covered the ArtPart is not drawn: no `follow`, no `make_ahead`, no caption, no time check, and `watch` is None so the guard count resets.
- Off: `_uncover` calls `part.cancel()`, then `under.back(message)`; None cancels the lower part. An art message returns art open with no record. A saving over a cover goes to Playing.
- `LETS_GO` messages (`:47`) and collecting cancel `under`; `_rose_job` survives.
- **Ruling 6, cover over a changing scene:** today's `back` would restart a clock and cut. A change in flight must be completed inside `back` (new scene becomes the shown one, clock set so it is open), including when the new scene is ready but `through` is mid-way.
- **Scene still being made:** `back` sets `opens = False`, so a cover during the first wait turns the opening into a cut when it arrives. A change wish has to survive the cover, or be resolved on return; decide which.
- `back` returns None for another show, and only takes `kind == "art"`.

## 5. Memory and ownership

| Object | Built on | Then owned by | Freed when |
|---|---|---|---|
| `Scene`, parts, `picture` | renderer (Scene itself made by Front) | `ui-renderer`; `ui-app` only appends to the queue and reads `scene.night` | part replaced; `drop()` (`:874-883`) |
| `(Rose, first picture)` | `ui-prebuild`, or renderer in `rose_for` | job, then `_rose_job.result` and `ArtPart.rose/_first` | `_belong` / unfinished drop. A finished one outlives sleep |
| Stage `Night` | `ui-prebuild` or renderer | part, `scene.kept_night` | replaced |
| `_old`, `_from`, `_back` | renderer | ArtPart | with the part |

- A float picture is 128 x 160 x 3 float32, about 246 KB (computed). The weight of a scene object is not known; only running can tell it.
- The rose gets `SimpleNamespace(seed, R)`, "not the Night itself: the job would keep it alive" (`:960-964`; `Rose` reads only those two).
- **Other scenes take the whole Night.** `program.make(kind, st, stops=None)` (`papermoon/program.py:117-121`); many keep `self.st` and read it in `draw` (for example `papermoon/gallery.py:706-716`, `:745`; `road.py:334`, `:671`; `sea.py:349`).
- A `Night` is mutable and shared: `night.v` is replaced in place (`paper.py:377`, `:503`; `papermoon/adapter.py:58-63`), and keys are popped from `night.shelf` (`:505-506`).
- `Shelf` is written to be shared between threads: "Any thread may ask; two that ask at once may both make it" (`papermoon/core.py:18-35`). So sharing it is tolerated; the cost is eviction (32 entries, "at most about 15 MB", `night.py:140-142`) and doubled work. `_prepared` already draws on a live Night's shelf from `ui-prebuild` (`paper.py:156-174`).
- Module caches shared across threads: `lru_cache(maxsize=8)` at `night.py:103` and `record.py:132`; `record.KNOWN` (`:122-128`).
- One scene per show is assumed by: `_rose_job` (single slot), `_belong` keyed `(collection, date)` (`:969-974`), `ArtPart.rose/_of/_first` (one, dropped only on a show change), `rose_failed` (one flag per show).

## Risks and traps

1. **Guard identity (ruling 10).** The callback carries only the name `"Ambient"` or `"Opening"` (`render.py:102-105`, `:807`), and `states.py:280-283` turns all art off for `"Ambient"`. Leaving out one scene needs the slow scene to be identified, by the app, the controller or `Scene` (which scene is on show may already have changed by the time it is handled). `Scene` also has no way to know art is off by guard (ruling 11): `visuals()` is only the switch. The guard is off altogether if `fps_cap < 12`.
2. **`st.v` under a made scene.** `Shirt` reads `st.v.n` and `st.v.kept` (`papermoon/shirt.py:168`, `:178`), and `night.v` changes in place. A scene made ahead for the next song on the live Night sees the current song. A separate view or `Night` per job avoids this; it also decides whether a made scene may be keyed by name alone.
3. **Night kept alive.** `under.night` can be replaced by a new stage; a scene holding the old Night keeps it, with its shelf, alive.
4. **Close mid-change.** `_reached` and `record.MX/MY/MR` assume an opening from the moon. A change opens from the middle, so `_reached` from it must not limit a close to the moon. `_from = scene.picture` includes any caption.
5. **Name only for a new song.** `_song` is `(n, track)`; a 3-minute step must not set `_named`. `back` resets `_song`, so the name rises again after a cover.
6. **Cancelled is not freed.** A job cancelled mid-build still stores `result` (`Job.cancel` sets a flag only; the Builder clears `frames`, not `result`). Drop the reference, and count a running cancelled job against memory.
7. **Guard window.** `watch` is None during the record, so each change of scene resets the count. A scene slow only in its first seconds after a change is judged from the end of the record.
8. **`drop()` asymmetry.** A finished rose survives sleep; an unfinished one is cancelled. Two held scenes need their own rule.
9. **A flight under a cover.** Its stage job may be queued or not yet asked (nothing draws it). "While a flight is on" needs a definition for that case.
10. **A playing post over open art** replaces the ArtPart through `scene.play` (`:1086-1119`), a cut. Scene wishes and jobs tied to the part need cancelling there too.

## Not verified
- Job timings, scene memory, and whether drawing on a shared Night from two threads misbehaves in practice (all need running; the orchestrator would dispatch that).
- Which scene modules besides those named read `st.v` at draw time (another discoverer's area).

Read scope: `docs/ARCHITECTURE.md` was read for the threads and new-engine parts you named, not in full.
