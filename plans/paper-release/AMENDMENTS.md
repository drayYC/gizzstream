# Amendments: paper-release

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and, for a new path, its
`release:` line for the owner to approve.

1. **Spec 4.5, the sentence on a stopped show** (spec-2.1). Only a stop in a later song ends at track 1, 0:00. A stop in the first song keeps its place, as today's code does, so moving that show to the jack takes the
   wait of step 3 like a paused show. The five steps and R15 already say this; no code follows from it. No new path.
2. **T1, details the spec left open** (4.3). The trial's fixed show is Barton Hall with days 7, 8, 9 and three year counts ("a few"). `main` asks `settings.look` again after the trial and does not use the return value, as 4.3 words
   it. The test of the app's first Dial counts font openings from after the start message, which opens fonts of its own. No new path.
3. **T2, details the spec left open** (4.8, R1, R3). The older test `test_r17_the_look_is_paper_only_for_that_exact_text` is renamed `..._is_now_only_...`, because its name became false. "Today's scenes" in R3 is read from how the
   app is wired, not from a drawn scene. The unreadable state of R1 is a folder at the path of `ui.json`. No form of 4.8 was used outside its lists. No new path.
4. **T3, details the spec left open** (4.2, 4.8). The older no-file test of the tool is renamed `..._now_makes_one_and_paper_does_not`. The older test of a refused restart now starts from a file with the key, because `paper` makes
   no file any more. There and back brings `paper_fps` to 30, because `now` takes it out. No new path.
5. **Spec 4.8, three older tests its list missed** (T4). Each holds the 20 s of ruling 7, passes at 3b40aad and contradicts spec 4.4; the brief's fork table lets such a test change. `test/test_ui_app.py`
   `test_flow__a_cancelled_load_stops_the_player_only_if_it_was_in_flight_and_keeps_an_earlier_show_playing` and `test_flow__a_failed_load_that_never_reached_the_player_keeps_a_paused_earlier_show_paused`: a failed load is
   over after 25 s -> after 65 s (three `rig.after`). `test/test_this_day.py` `TestQuietTour.test_it_gives_up_without_a_word`, case `timeout`: 20 s pass in a menu -> the load is made 60 s old at once, because a menu closes by
   itself after 30 s; no claim changes. The pinned V2 does not know these three: its `OLDER` list needs them, which changes the pin and so needs the owner's new approval. Collected until the tasks are done, asked once. No new path.
6. **T4, details the spec left open** (R9, R10). At 61 s a quiet load of tour mode is given up and its late sound is not played, as today's code does at 20 s; R9's "the sound still plays" is about a chosen load. No new path.
7. **T5, details the spec left open** (4.4, R11, R12). The label is set after the landing's stage has taken over, just before the frame is asked for. Covers over a flight are posted straight to the scene in the tests, because no
   control opens a menu there. No new path.
8. **T6, details the spec left open** (4.5). The 30 s begin before step 1, so the step after a write of the track counts too. Steps 1 to 4 stand in a helper, `App._find_place`. A stop of the app is looked at in the wait only, as
   4.5 words it. Of the rigs, `Jack` (`test_favorites.py`) needed no change. Checked in mpv's source, v0.40.0 (`common/playlist.c`, `player/command.c`): `loadfile` clears the playlist first, and `playlist-playing-pos` is -1
   for an entry that was removed, so the length of the show loaded before is not taken for track 0. The version on the box was not looked at; H4 stays the proof. No new path.
9. **T7 and T8, details the spec left open** (4.6, 4.7, R17 to R19). Contrast is worked out from the served CSS, laid on the elements of the pages, without a list of pairs written by hand. The search of R19 leaves out older log
   entries, decisions below GZ-D-055 and lines on `--look` of the demo tool. "Today's look" stays as a name in the docs, defined once as the earlier look. The new number in ARCHITECTURE is D-652. No new path.
10. **The re-pin that entry 5 owed** (4.8). The three tests stand in 4.8 and in V2's `OLDER` list; of `test_this_day.py` only the body of that one method is free. Spec 5dfa6fff, pin 9ce5aada. V1, plan.json and the planted files are
   unchanged: V1 counts the three with the rest, which is stricter. Needs the owner's new approval. No new path.
