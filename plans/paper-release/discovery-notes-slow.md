# Discovery: area "slow" (mason:discoverer, read-only, tree at 3b40aad)

Nothing was run or changed. Paths are under /Users/drayensor/dev/gizzstream/.

## Brief claims checked
- "NO_AUDIO becomes 60 s, in all its uses, the quiet load of tour mode too": holds. One constant, `timemachine/ui/states.py:32` (`NO_AUDIO = 20.0`), used only at :656 (quiet) and :658 (travel/dial). No use in menus.py, app.py, adapters.py or tools/.
- "in both looks": holds. One Controller serves both.
- "`trip.Trip.label`, set from outside": holds. `ui/papermoon/trip.py:30-31` stores it, :157-158 reads it on every frame.
- "band line, in place of the band's name or of 'Random show'": holds (`papermoon/standing.py:50-52`, `ui/paper.py:1271-1274`). There is a third label, "Random favorite" (paper.py:1273), which the brief does not name.
- "An error the player reports, and a lost Wi-Fi, are shown at once, as today": differs in part. True only in state travel (states.py:310-316, :591-595). On the Dial, a menu, a notice or sleep they are ignored.
- "Every control does in a long flight what it does in a short one": holds for the travel tables. But a knob leads to the Dial, where a 30 s return exists that 20 s never reached (see Risks 1).
- "A show whose sound comes after the message still plays": differs in part (item 5).
- Fork table, older tests holding the 20 s: holds, they exist (list in item 1).
- "papermoon/ not touched": holds as feasible for the label.
- "archive.org took up to 17 s": not found (cannot be checked from the repo).

## 1. NO_AUDIO
```
states.py:656  if self.loading and self.loading.quiet and now - self.loading.started >= NO_AUDIO:  -> _give_up_tour()
states.py:658  elif self.loading and self.state in ("travel","dial") and now - ... >= NO_AUDIO:
                   travel -> _cant_play(now); dial -> _cancel_load()   (silent)
```
- `Loading = (iso shownum started tape quiet band)` (:128). `started` is set by `_start_travel` (:860-894) and `_tour_quiet` (:545-549). Choosing the show tour is already loading quietly resets `started` and sends no second play (:882-888). Re-selecting a running non-quiet load resets `started` and emits play again (:889-893).
- Non-quiet load in any other state (no-Wi-Fi notice, sleep, menu, tapes, bandpick): no timeout until the state is travel or dial again. Then, if already past the limit, it ends at the next step.
- Quiet (tour) load: applies in every state; `_give_up_tour` (:566-579) clears loading, emits cancel_play, and stop if a play is pending. No message.
- Loading with `quiet` false on the Dial: silent cancel.

Other timers, against a 60 s load:
- `IDLE_RESET=30` (:31; used :788-789): on the Dial with something playing, 30 s idle returns to Playing. Races, see Risks 1.
- `MENU_IDLE=30`, `TAPES_IDLE=30`: a menu opened over a load returns to the Dial before 60 s.
- `SAVE_EVERY=5` (:37): autosave keeps running; a 60 s window holds more saves.
- `RETRY_EVERY=10` (:62, :2279-2282): no-Wi-Fi notice replays; `loading.started` is not reset.
- `SLEEP_AFTER=3600`, `AMBIENT_STEP=180`, `DIAL_WAIT=3`, `STALL=3`, `WIFI_SLOW=60`, `INFO_SHOWN=60`: no dependency on NO_AUDIO found. Health marking (app.py:514-519) runs only in dial/playing/paused.
- `adapters.PLAY_WAIT=10.0` (adapters.py:252, :264-290, :307-321): unchanged. `play()` returns False if the player core is still idle; app then sets `_late` (app.py:749-807) and `_idle` (:1128-1135) waits with no limit of its own. So a jack load that never sounds ends only by NO_AUDIO. While `_late` is set no position is read.
- Sonos: `play` (sonos.py:1002-1034) returns once the command is accepted, so "playing" is posted without waiting for sound and there is no late path. The wait is in `insert_tape` (:847-877; 10 s per added file, ADD_TIMEOUT :24). NO_AUDIO therefore covers preparing and queuing there. If that passes the limit, cantplay shows while the running command goes on; cancel_play does not stop one already running, so the room may still be started (inferred from app.py:478-493, not run).

Tests holding 20 s:
- `test/test_ui_app.py:475-485` (after 19 travel, +1.5 cantplay) and :2520-2527 (`after(20.5)` expects cantplay).
- `test/test_show_end.py:831-842` (about 10 s PLAY_WAIT plus `advance(10.0)`, expects cantplay).
- `test/test_paper_stage.py:3110-3126` (`..._gives_up_after_twenty_seconds_...`).
- `test/test_this_day.py:920, :938` use `states.NO_AUDIO` by name; comments at :922, :940 say 20 s (more autosaves at 60 s).
- Not holding it: test_fix_pack.py:1566-1568 (band picker idle), test_paper_scenes.py:2720 (ambient), test_show_end.py:586 (PLAY_WAIT 10).
This list comes from greps for the number and the phrase; only running the suite would prove it complete.

## 2. The flight in the paper look
- `FlightPart` (paper.py:436-549): `self.start = scene.clock()` (:444); `self.trip = trip.Trip(stage, year, days, counts, label)` (:448). `picture(now)` draws `trip.frame((now - start)*20, land)`; the stage job is asked at FLIGHT_ALONE 0.45 s; `land` is fixed once landing was posted and the job finished (or LANDING_LATE 5 s). `moving = True`, so it is redrawn continuously.
- Label: `_to_flight` (:1262-1274) passes "Random favorite" (RandomTrip with `request.favorite`), "Random show" (other RandomTrip) or None.
- Drawing: `name = self.label if self.label and not landing else None`, then `st.keep(("name", name), ...band_line(text=name))` (trip.py:157-158). The cache key holds the text, so assigning `trip.label` mid-flight takes effect on the next frame. `prepare()` (:69-77) does not pre-render it; the first such frame builds one layer. `_put_words` also drops shelf keys that start with "name".
- Measuring: `band_line` (standing.py:50-71) upper-cases, tries bold caps 8/7.5/7 to fit `84 - x`, else a paper strip with `fit_to` truncation at `156 - x`. The favorite heart (`st.v.kept`) stays beside any text, a set label included. Whether "STILL LOADING" needs the strip was not measured.
- Chosen show: the band's name. Random show: the label. In both, the band's name returns on the landing frames; a label stays while `land` is set but the frame is still below it.
- Past 15/20/60 s: nothing runs out in trip.py. The year counter reaches the destination within about 2.5 s and holds; sheets stream on (`sky.fly`, sky.py:96-153, takes any z); the destination point clamps at 5.0. `z` gains one float per frame and `gels` one ramp per sheet number (about 7/s), both small. I saw no loop seam. test_paper_stage.py:1942 runs a 60 s flight and asserts it is still moving with `land is None`.
- Today's look: `Travel` (anim.py:483-506) has no length and loops; `RandomTrip` (:509-531) runs its years and then hands to Travel; its "RANDOM SHOW" chip is only on the trip frames. No change needed there for the message.

## 3. How time reaches the flight
- Clock: the App's injected clock goes to both the Controller (app.py:276) and the paper Scene (:262-280). The flight starts at FlightPart creation, when the renderer takes the post, not at `message.at` (paper.py:1473-1502) nor `loading.started`.
- The paper FlightPart can tell 15 s by itself from `self.start`, inside `ui/paper.py`, and set `self.trip.label`. The controller posts nothing during travel; `_step_play` posts only for a loaded tape in playing/paused/ambient.
- A controller-driven message would need a new path: `_to_flight` returns early when the current part is a flight of the same show (`part.of == (code, date)`, :1266), so a repeat post neither restarts it nor updates its label (test_paper_stage.py:1996). A post for another show makes a new FlightPart and clock.
- Data path: controller post -> `_Poster` (app.py:67-87) -> `Front.post` -> `Message(kind, request, name, at, venue)` (paper.py:243-251) -> `Screen`/Scene parts. `_data()` returns None in today's look (states.py:265-267); posts are held while a hold bar is up (:273-281).
- The two clocks part when `loading.started` is reset (chosen quiet load, re-SELECT: the flight keeps or makes its own), and under a no-Wi-Fi cover (the FlightPart is kept and its time includes the notice).
- A quiet tour load has no flight. A landing with no flight makes an unlabeled FlightPart that lands as soon as its job is done (:1276-1283), so it never reaches 15 s.

## 4. Controls during a flight (state "travel")
- `PRESS["travel"] = {"stop": "_travel_stop"}` (states.py:2336): cancel the load, go to the Dial. A load with an earlier show still loaded follows `_cancel_load` (:915-927).
- Knobs: `TURN["travel"] = "_to_dial_turn"` (:2365, :929-935): enters the Dial and turns; the load goes on with the same `started`.
- Select, Month, Day, Year presses, Play/Pause, FFwd, Rew: nothing.
- Holds: no `HOLD["travel"]` entry (:2364 area) and `_labels_for("travel")` is `{}` (:688-692), so no hold bar and no year hold.
- No control behaves differently by elapsed time in the flight.
- On the Dial over a load: STOP gives up only a quiet load and stops a loaded tape (`_dial_stop` :835-841); a non-quiet load with no tape is left running. SELECT of the show already playing returns to Playing without cancelling (:800-814).

## 5. Errors, lost Wi-Fi, late sound
- Origin: an exception in play becomes `no_wifi` (connection/timeout names, `_offline` app.py:107-111) or `player_error` (app.py:724-747). A stream that just stalls raises nothing.
- `on_player_error` (:591-595): quiet -> give up; travel -> `_cant_play`; else ignored.
- `on_no_wifi` (:310-316): quiet -> give up; travel with loading -> no-Wi-Fi notice over the flight, retry every 10 s; else ignored. Any control on the notice cancels the load and goes to the Dial (:1536-1544). No NO_AUDIO limit while the notice is up.
- `_cant_play` (:937-944): notice "COULDN'T PLAY" / date / "SELECT tries again · STOP goes back", data `Said("didnt-load", ...)`. Paper text: paper_lists.py:43-72, "This show didn't load". Never timed out. It does NOT clear `self.loading` or cancel the play.
- Sound after the message (`on_playing` :424-457): tape is set and `play_state` becomes "play", sound is heard, but no branch handles state cantplay, so the screen stays on the message. SELECT (`_retry` :962-965) then does nothing because loading is None. STOP leaves to the Dial with the music on, and Playing returns after 30 s.
- If a knob is turned on the message BEFORE the sound comes, state becomes dial with an already expired `started`, so the next step cancels the load and the sound never comes (read from :658 and :929-935, not run).
- A quiet tour load that was given up does not play late.
- `on_player_idle` returns while `loading` is set (:493), so an earlier show ending during a long load is not noticed.

Docs stating 20 s: `docs/UI.md:880` (Travel row), `docs/UI.md:1449`, `docs/ARCHITECTURE.md:178`. UI.md:946 is the Couldn't play row. CONTEXT.md and ASSUMPTIONS.md matched my grep but the lines seen are about the classic date revert, not this limit.

## Risks and traps
1. Dial return during a long load (most important). `_start_travel` leaves an earlier show's `play_state` "play". Turn a knob in the flight and wait: at 30 s `_back_to_playing` shows the OLD show while the new load is still pending, and in state playing there is no timeout at all. The new show then replaces it whenever it arrives, with no landing. Unreachable today (20 < 30), reachable at 60.
2. On Sonos, a queue slower than the limit shows the message and may still start the room.
3. The knob-after-message cancel (item 5) means "plays late" depends on no knob being touched.
4. Existing flight pictures: test_paper_stage.py:1935-1939 builds a reference `Trip` with the old label; a comparison taken at or past 15 s would differ. The 60 s case at :1942 does not compare pixels mid-flight, but lands into Playing and should be run.
5. A label that is set once stays on a FlightPart restored from under a cover; a new FlightPart (new post after the message) starts from 0.
6. Assigning `trip.label` also replaces "Random show" for good on that Trip; the landing still shows the band's name.

## Open choices (the option that changes less of today's code)
1. Where 15 s is timed: in `paper.FlightPart` from its own `start` (less), against a controller timer plus a new message path.
2. "Random favorite": the brief names only the band's name and "Random show". Replacing whatever label is there is less code than a special case.
3. Heart beside "Still loading": leave as `band_line` draws it.
4. Late sound under Couldn't play: leave as today ("as today").
5. 30 s Dial return with a load pending: leaving it is no code change but lets the old show's screen return and drops the timeout; holding the return off while loading is a small change to today's Dial. The brief does not rule on it, so the architect should decide it openly (and it may need the orchestrator).
6. Today's look: no "Still loading"; only the 60 s.

Confidence: high on the code paths cited (read), medium on the two behaviours marked "not run" and on completeness of the test list. No external library facts were needed.
