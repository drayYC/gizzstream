# paper-lists discovery: messages, setup, update, power, starting

Read-only, nothing run. Root is `/Users/drayensor/dev/gizzstream`; short names below mean:
- states, anim, screens, render, push, paper, app, menus = `timemachine/ui/<name>.py`
- messages = `timemachine/ui/papermoon/messages.py`
- updater = `timemachine/updater.py`; qr, setup, nm = `timemachine/wifi/<name>.py`
- SPEC = `plans/paper-engine/design/SPEC-OVERHAUL.md`

## Brief claims checked

| Claim | Verdict | Evidence / what is there |
|---|---|---|
| `NOTICES` and `show_notice` in states | holds | states:66-70, :1413-1420 |
| Titled `Boot` is used for starting, updating, restarting, Wi-Fi setup | holds, incomplete | Also band switching (states:1958-1971, screens:595-603). Starting relies on the default title ("TIME","MACHINE") |
| `ShutDown` 40 frames, then 0.6 s fade, power-off waits 2.6 | holds | anim:81, :804-818; render:34, :643-646; states:51, :2061 |
| Restart waits for `on_shown` of its own request | holds, plus limits | Not before 1.0 s, and at 5.0 s regardless (states:52-53, :2114-2122) |
| Code and words swap every 6 s | holds | states:59, :1580-1592 |
| Matrix from wifi/qr | holds | qr:14-19, sent via setup:264 |
| Update texts `release.STATUS_TEXTS`, final `FINAL_TEXTS` | holds | `release` is updater imported under an alias; table updater:730-741. `FINAL_TEXTS` is app:58. "Checking...", "One moment", "Press any button" are states:57-58 |
| `Static` list and lines 907, 1105, 1147, 1420, 1488, 1657-1674, 1902 | lines hold; list of names incomplete | :907 is `Static("CantPlay")`, which the named list omits. It is the "Show didn't load" message and needs data too |
| Only `ListMenu` and `Collecting` carry data | holds for lists | `Boot` also carries title, status, sub, collection (anim:303-331) |
| Hold bar: today's over non-`Screen`, `Scene.held` over `Screen` | holds | paper:224-227, :1024-1035 |
| `RandomTrip` does not say; `_to_flight` writes "Random show" | holds | anim:460-480; paper:941 |
| Controller does not know the look | holds | states has no look setting |
| A foreign request drops the scene; Screens do not crossfade | holds | paper:1137-1139, :208-211 |
| Ruling 5 (table words) | table has gaps | See "Texts". No row for update status "Rolled back" |
| Ruling 6 (runs) | feasible, care needed | `messages.message(..., t)` is time-based (messages:21-72). A still moon must set the run length |
| Ruling 7 (moon sets, light goes, waits as today) | feasible for Shut down; for Restart the 2 s move is longer than the 1 s wait | See "Power" |
| Ruling 8 (card 3 px, 2 above 33, margin 4) | differs at exactly 33 squares | messages:187-202 at n=33 uses k=3: size 123, y0=-4, and the foot strip covers the bottom, leaving 8 px quiet, not 12. Today's screens:947-962 is always 3 px. The hotspot code should be 29 (my arithmetic, not run), which fits |
| Ruling 9 (one moon per band, 0.15 s, never ahead) | holds as today's rule; package differs in small ways | See "Collecting" |
| Ruling 10 (Screen trouble) | holds | render:1058-1079, push:461-472; no request posts it |
| Ruling 13 (random favorite field) | feasible | See trap 9 |

## 1. Every message-like request

"Any control" means press or turn (states:2158, :2181).

| Message | Request, data, post site | Today's words | Stays / closes / reposts |
|---|---|---|---|
| Starting | `Boot()`, states:229 | TIME MACHINE / Connecting to Wi-Fi / This can take a minute | Until progress or IP |
| Starting, 60 s | `Boot(status,sub)`, states:618-620 | Still looking for Wi-Fi / Check that the router is on | Posted once; `_return("boot")` :1427-1430 reposts and restarts the 60 s |
| Loading | `Boot`, states:310-314 | Loading shows / Almost there | Until `on_loaded`, which may hold it up to 3 s (:322-341) |
| First run | `Collecting(collections,done,count,order)`, states:316-320 | see 4 | Reposted per progress report |
| Couldn't play | `Static("CantPlay")`, states:902-907; date in hand | COULDN'T PLAY / `MON d, yyyy` / SELECT tries again · STOP goes back | State `cantplay`, no timer. Select retries :925-928, Stop :917, Month opens menu :921, date knobs go to Dial |
| Sonos missing | `Static("Notice")`, `NOTICES["sonos"]`, room name | SONOS / Can't find {room} / Playing on this box instead. | 4 s or any control. Queued; shown only in dial/playing/paused with no hold bar (:2127-2129) |
| Rolled back at start | `NOTICES["rollback"]`, :280-281 | UPDATE / Rolled back / The last update was undone. | 5 s or any control; queued the same way |
| No Wi-Fi (travel) | `NOTICES["nowifi"]`, :283-289 | NO WI-FI / Can't reach the archive / Music resumes on its own | No timer. A control cancels the load (:1437-1445), or `on_playing` (:411-414). Retries play every 10 s (:2094-2097) with no repost |
| Favorite | `Static("Notice", about=...)`, :1233-1244; colour = band accent, kind "fav" | "Favorites" / Favorite added + `SAVED_HINTS[hint]` (:84-85), or Couldn't add it. `about` = "failed", the line, or "" | 2 s or any control. Only if the state the save was asked from is still up |
| Favorite removed | none | confirm then `fav_remove` (:2039-2042) | no notice |
| Speaker changed / not | `Notice`, :2003-2028 | SPEAKER CHANGED / name; or SPEAKER / Couldn't switch / Still playing on {previous or This box} | 2 s back to menu origin; 4 s back to speaker list |
| Changing band | `Boot(("ALL","BANDS"),...)` or `Boot(collection=...)`, :1958-1971 | band or ALL BANDS / Switching bands / Back in a few seconds | No control; process restarts |
| Update | `Boot(("UPDATE",), text, sub)`, :1910-1928; app:1213-1233 | Checking... / Updating... / Restarting... + One moment; Up to date / No network / Update failed / Rolled back + Press any button | Repost per changed text (updater:773-776). Controls only after a final text, then menu. No timeout |
| Info | `Static("Info")`, :1894-1908; `menus.info_pairs` (menus:199-202), "..." until read | four label/value pairs | Reposted per value with `knob=True`; any control or 60 s back to menu |
| Setup code / words | `Static("Setup")`, :1482-1498; matrix, ssid, origin | code with optional "Press Stop to go back" (menu origin only); or WI-FI SETUP / On your phone, join Wi-Fi / SSID | Swap every 6 s |
| Setup states | `Boot(("WI-FI","SETUP"), status, sub)`, :1493-1498 | Starting setup / One moment; Pick your Wi-Fi / on the phone; Joining {net} / About 30 seconds; Joined {net} / empty; Trying saved Wi-Fi / About 30 seconds; Reconnecting / About 30 seconds | Joined ends after 3 s (:1515-1518). No idle or sleep in setup |
| Join failed | `Notice`, :1520-1523, kind "setup" | WI-FI / Couldn't join {net} / Check the password on your phone | 4 s |
| Setup refused | `Notice`, :1529-1538 | WI-FI / Couldn't start Wi-Fi setup / Unplug the network cable first, or Run install_service.sh once | 4 s, then dial (menu) or boot |
| Shut down | `ShutDown()`, :2062 | SEE YOU SOON / Shutting down / Unplug when it goes dark (anim:83) | see 2 |
| Restarting | `Boot(("BE RIGHT","BACK"),"Restarting","Back in about a minute")`, :2055 | as quoted | see 2 |
| Power refused | `Notice` via `renderer.wake`, :2064-2083 | RESTART or SHUT DOWN / Couldn't restart or Couldn't shut down / Run install_service.sh once | 4 s, then `left="menu"` |
| Sleep | no request; `renderer.sleep()` :1257-1270 | none | Any control wakes and reposts; auto after 3600 s idle |

A post made during a hold bar is held until the bar ends, newest only (states:246-254).

### Texts: today's words against SPEC:501-543
- **Same:** Starting (both), Loading, Shutting down, Restarting, Wi-Fi setup/Starting/One moment.
- **Couldn't play:** "This show didn't load" / date / SELECT tries again / STOP goes back.
- **Sonos:** "Can't find the speaker" / name / "Playing on this box instead" (no full stop).
- **No Wi-Fi:** "Lost the Wi-Fi" / "Trying again. The music comes back on its own."
- **Speaker:** "Speaker changed" / name / "The music plays there now"; "Couldn't switch" / "Still playing on" / name.
- **Changing band:** band or "All bands" / "Getting their shows" (today "Switching bands") / "Back in a few seconds".
- **Update:** "Update" / Checking, Updating or Restarting (no "...") / One moment. Results: "Up to date" (moon up), "No network" or "Update failed" (fallen), foot "Press any button".
- **Undone at start:** "The update was undone" / "The version from before is back."
- **Refused:** "Couldn't restart" or "Couldn't shut down" / "Run install_service.sh once"; no RESTART heading.
- **Code:** foot "Scan with your phone", or from the menu "Press STOP to go back".
- **By hand:** "Join this Wi-Fi" / "On your phone, join" / SSID / "Then a page opens by itself".
- **Joining:** "Joining your Wi-Fi" / name; "Joined your Wi-Fi" / name; "Couldn't join the Wi-Fi" / name / "Check the password on your phone".
- **Moon per message:** SPEC:250-255.
- **No table row:** update status "Rolled back" (not the same thing as the start-up "undone" notice).

The name must now be a separate line, so the data field needs the room or SSID on its own, not only the formatted sentence.

`message(st, title, small, keys, moon, t, amber)`: `keys` is a list of (button, rest) with at most 3 foot lines. `small` with no keys becomes the foot (messages:91-97). Button names go amber via the key slot.

## 2. Power

**Sequence** (states:2034-2062): give up tour, emit `save`, `halt` (app:898-901 stops the player), enter `power`.
- **Restart:** `_restart=(screen, now+5.0)`, `_restart_shown=False`, `_power_at=now+1.0`, `post(screen, knob=True)`. `on_shown` (:271-274) tests `request is self._restart[0]`. `_step_screens` (:2114-2122) emits reboot when now >= `_power_at` and (shown or now >= +5.0; that case logs a warning).
- **Shut down:** `_restart=None`, `_power_at=now+2.6`, `post(ShutDown())`, then emits poweroff.
- **sudo:** app:903-914 runs `sudo -n reboot|poweroff` on ui-menu and posts `("power", ok, what)`. Non-zero or an error is a refusal.
- **The `power` state** takes no control and has no hold labels.

**Light today:** `ShutDown` has `dark_after=True`, `crossfades=False`, `moves_tier=False`, no `after`. 40 frames at 20 fps = 2.0 s; once the last frame is drawn, `_fall_asleep` (render:643-646, :528-539) fades 0.6 s (in the paper look the Pusher waits for the picture to be tried first, push:209-215). Restart never darkens today.

**For "moon sets 2.0 s, then the light goes":**
- The paper `Screen` needs `dark_after=True`, `after=None`, `crossfades=False`, `moves_tier=False`. `Screen` (paper:208-227) has none of the three flags today, so the defaults apply.
- `_Run.length` is None until `part.still` (paper:232, :243-244). The set needs a length of 2.0 s x 30 = 60 (SPEC:410). `ended` goes by the clock, so late pictures do not stretch it.
- A still picture marked before 2.0 s would darken early.
- `t0` starts after `start()` returns (render:601-603), and a crossfade shifts it further (:620-621). Anything slow in `start()` eats into the 2.6 s, which has no slack.
- `messages.message(..., "set", t)` sets the moon by t=2.0 and the lamp by 1.9 (messages:24, :33-34).
- **Restart** also needs `dark_after` under ruling 7, but the reboot is issued at about 1.0 s. The fade at 2.0 s is seen only if the process is still alive then. That is consistent with "wait as today"; do not lengthen the wait. I saw no SIGTERM handler in app, but did not verify what the panel shows during the real reboot.

**Light back on refusal:** already handled. `on_power` calls `renderer.wake(notice)` (:2075-2083). If asleep, `_wake_up` draws the notice and fades in 0.3 s after its picture (render:541-554). If still awake (a quick Restart refusal mid-set), it begins at once. After a `dark_after` sleep `Front._asleep` is still False, so `Front.wake(request)` (paper:1119-1126) queues without a drop and the old ShutDown part is still in the Scene; the new message must replace it. If a hold bar is up, the notice goes into `_held` instead.

## 3. Setup code
- **Matrix:** qr:8-19, `segno`, `micro=False`, error L, `boost_error=False`. Returns a tuple of `bytes` rows, 1 = dark, no quiet zone. Join text is `WIFI:T:nopass;S:<escaped>;;`.
- **SSID in the code:** always the hotspot, `TimeMachine-XXXX` (nm:57-59, setup:254). The 32-letter case applies to joining, joined and failed network names (`valid_ssid`: 1-32 UTF-8 bytes, nm:47-54). SPEC:557 says 32 fits on a foot line; `fit_to` cuts with an ellipsis below 6.6.
- **Request:** `Static("Setup")` for both faces; the swap posts a new, unequal `Static` every 6 s. The data field needs matrix or SSID, plus origin or hint.
- **Never under a hold strip:** holds today, since setup has no hold labels and input.tick skips a label of None (input:196-198).
- **`messages.qr(st, grid, foot)`:** does `np.asarray(grid, np.uint8)` (messages:199). On a tuple of `bytes` I expect this to raise (not run). Pass `[list(r) for r in matrix]` as screens:954 does.
- Whether `core.to565` leaves the white card undithered: not checked.

## 4. Collecting
- **Loader:** `progress(done,total,count,loading)` (app:557-560) appends each newly started name to `order` and posts `("collecting", done, count, order)`. `total` is dropped. Both a completion and a start report (app:1353, `done=index-1`) arrive here. `on_collecting` gets `self.collections`, the configured list (app:398).
- **Phases:** boot/loading, then `collecting` (states:316-320), then `on_loaded` (maybe held 3 s), then Dial. `push.freeze_memory` runs while it is still up (app:576-578).
- **Today's walk** (anim:824-881): `shown` moves one band per 0.15 s, never past `min(done, n-1)`; the first post starts at the target. The walk and the record angle survive reposts. No crossfade in. 20 fps.
- **Per band** there is only the collection id. Name and accent come from `theme.band`. Band i is `order[i]` if reached, else `collections[i]` (screens:634); that mix can repeat or misplace unreached names. No per-band show count. Count may be None.
- **Package** (messages:138-172): `collecting(st, count, band, looks, done, t)`: i < done lit, i == done amber and turning, the rest dim. All n at once.
  - `f"{count:,}"` raises on None (today guards it, screens:639-644).
  - `looks` is one Night per band, up to 26, to be built at first run; cost unverified.
- **Paper part** must own `shown` and the last step time across posts, as `shared["collecting"]` does today. The last band is never lit, since `done` is clamped to n-1; keep that unless the data says done == n.

## 5. Requests in anim

| Class | Fields / equality | after, crossfades, frames |
|---|---|---|
| `Static` :132-143 | `name`, `draw` compare; `about` does not. Lambdas make two posts unequal | None; default True (fades when the type changes and not `knob`, render:520-526); 1 frame |
| `ListMenu` :883-908 | title, rows, sel, acc, current | None; rate 2.5, endless while a row is "searching" |
| `Collecting` :864-880 | collections, done, count, order | None; False; 20 fps; `length` None, or 1 with no bands |
| `Boot` :303-331 | title, status, sub, collection; all instances equal by fields | None; default True; endless 20 fps; any Boot continues any Boot (:319-320) |
| `ShutDown` :804-818 | no fields, all equal | see 2 |
| `RandomTrip` :460-480 | show, years | `after=Travel(show, show.date[2])`, `keeps=(TUNNEL,)`, 20+12 frames |

- **`hold_bar` / `bar_rows`:** only `Screen` has its own (24 rows); others get `screens.hold_bar` (17 rows).
- **Names:** `stats()` and renderer numbers key on `name`. The health mark counts only "Dial" and "Spin" (app:49, :502-512). `Screen.name` is the request's name, so messages keep today's names ("Boot", "Notice", ...).
- **`on_shown`:** once per posting, for its first own picture on the panel (render:579, push:258-263), never while asleep.

**Screen trouble:** raised by the renderer itself (`_fail`) only when no picture has ever reached the panel; `screens.notice("Screen trouble","Could not draw this screen","Turn the box off and on.")` with a plain grey fallback, resent each second (render:1058-1079; paper look push:461-472).

## Traps for the implementer
1. **Restart and `on_shown`.** A paper Boot reaches `app.on_shown` as a `Screen`; `isinstance(request, Boot)` (app:490-494) fails, and states:273 also needs identity with the original object. Unwrap `screen.message.request` and pass that very object. Otherwise every Restart waits 5 s and logs the warning.
2. **Favorite notice over a paper list.** `_emit_save` can be asked from the Favorites list (states:1737-1738, state `favorites`). `Front._kind` (paper:1147-1150) calls any `Static` with `about` "saving" once the previous request was paper. With paper lists that sends `_to_saving` (paper:988-995) `leave()`/`save()` onto a list part. Decide "saving" by what is under it (Dial, Playing, flight), not by `_paper`.
3. **Messages over Playing.** Making a notice a `Screen` removes the automatic `drop=True`, but `Scene` holds one `Part`. The stage under it is lost unless kept (the brief says the way back is quick).
4. **Restarting a move.** Keep the start time across reposts with the same title (Boot status changes, `_return`, wake, held posts), or the bus jumps back and a fallen moon drops again. The setup swap alternates code and words, so the by-hand words replay every 12 s unless handled.
5. **Telling messages apart.** Boot's title and status are the only clue to which moon and words to use (restart, update, setup, band switch, start all use `Boot`), and `Notice` has only the lambda. An explicit kind in the new data field is safer than matching strings. Keep it out of comparisons.
6. **A Night before any data.** `message()` needs `st` at first boot. `Scene.held` falls back to `adapter.stage(adapter.face("", "TimeMachine"))` (paper:1034). Build cost on the box is unverified, and boot and ShutDown timing depend on it.
7. **Ruling 11 for messages** ("drops that request") would leave a dropped Restart screen never reported (reboot at 5 s). `_fail` still sleeps on `dark_after` (render:754-773).
8. **`test_paper_stage.py`** asserts today's `Boot` passes through unchanged and is the reported object (:665-670) and that a notice over flight is today's (about :3115-3149). These fall under the brief's fork row for that file.
9. **Random favorite.** Add `field(False, compare=False)` to `RandomTrip`, set where it is built (states:826-859, `trip = ...` near :843) from the call at :1744-1748 via `_play_favorite` (:1246-1252). `_retry` (:925-928) passes no years, so a retry is a plain `Travel`; a band with no trip years also gives `Travel` and no label. `_to_flight` returns early for a flight to the same date (paper:936), keeping the old label. Today's chip "RANDOM SHOW" (anim:73) must not change.

Confidence: high on the states, anim, render, push and app facts (read directly). Unverified because nothing was run: the matrix size, the `np.asarray` failure, the quiet-zone arithmetic and all timing on the box. No external library facts were needed.
