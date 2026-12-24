# Amendments: paper-stage

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and, for a new path, its
`release:` line for the owner to approve.

## Decisions made

1. 4.1, 4.2 (architect decision). `Front` stands between `_Poster` and the renderer, not inside `_Poster`: `wake`, `hold` and `release` go past
   `_Poster`, and its Ambient rule keeps working as it is. No release line.
2. 4.2, 4.3 (architect decision). A queue of messages beside the renderer's one slot: the slot keeps only the last post of a round, and turns
   and landings must not be lost. A trial on `PaperRenderer` gave 30 turns for 30 posts in one round. No release line.
3. 4.2 (architect decision). One request class for all paper screens: the renderer decides by class whether to crossfade, so ruling 11 follows
   without a change there. No release line.
4. 4.3 (architect decision). The scene reads the clock itself and does not use frame numbers: a run that starts again then moves nothing. No release line.
5. 4.3 (architect decision). A still picture ends its own run by setting `length`. The renderer reads it again every round, so it needs no change. No release line.
6. 4.4 (architect decision). A same-date update sets `now`, `old` and `face` of the Dialer from outside: 0 pixels differed in the trial, and `papermoon/` stays
   as delivered. No release line.
7. 4.1, 4.4 (architect decision). The venue is read from `App._facts`, not through `lookup`: `lookup` would ask the loader for every date a fast knob
   passes. No release line.
8. 4.5 (architect decision). A changed view at the landing gets a whole new stage. Taking over pieces of the first saved 3 of 17 ms. No release line.
9. 4.5 (architect decision). 5 s is the limit for a late stage: about ten times what `prepare` took by the wall on the Mac. No release line.
10. 4.6 (architect decision). `Static` gets the field `about`, left out of comparisons: the notice's text is inside a function, and today's requests
    must stay equal. No release line.
11. 4.1 (architect decision). In the paper look the Controller gets no `pre_for`, `pre_ahead` and `warm_for`. It handles None already, and today's jobs would sit ahead of
    paper's in the Builder's one queue. No release line.
12. 4.7 (architect decision). The renderer finds the bar by an optional method of the request, not by the kind of frame: older tests expect the 17-row bar over
    packed frames. No release line.
13. 4.8 (architect decision). `kind` and `saved` are left out of comparisons, so that older equality tests and today's rule for posting hold. No release line.
14. 4.8 (architect decision). `saved` after a speaker switch is read in `App._receive`: the "switched" message is pinned to six parts by older tests. No release line.
15. 4.3 (architect decision). The last Playing stage outlives a menu or sleep: it costs one Night of memory and saves a slow first picture. No release line.
16. Plan (architect decision). Tests are written in four tasks after the code, all in one file: the brief names one test file, and engineers work one at a
    time. No release line.
17. R29, V2 (architect decision). A `papermoon/` line replaced one for one and listed in `ALLOWED_LINES` passes V2 with a NOTE, because the brief's fork table
    allows it, though R29 expects none. An unlisted line, or any other change in `test_paper_engine.py`, fails. No release line.
18. Section 6, H1 to H4 (architect decision). The plan tells the owner `record paper-stage H1 H2 H3 H4 pass`, not `all pass`: Mason leaves after-merge checks out
    of `all`, and refuses it when nothing else is open. No release line.
19. 4.2 (architect decision, review 1.1). While asleep the queue keeps the drop mark, always first, plus the newest message: with the message alone a wake would
    turn the old Dialer on. No release line.
20. 4.3, 4.6 (architect decision, review 1.2). The rose stays with the last Playing Night over a menu or sleep, and an `Ambient` that comes without an `Opening`
    is a cut to it, as today. No release line.
21. 4.3 (architect decision, review 1.3). One list says what each message draws with nothing on, after a drop, a failure or a wake. An `after` Screen then draws
    Playing from the last show's view. No release line.
22. 4.7 (architect decision, review 1.4). `hold_bar` gets the last picture as `blend` and returns the whole picture; `_over` does not run on it. No release line.
23. 4.5, 4.6 (architect decision, review 1.5). `Front.hold` reads one reference, `scene.night`. A saving message in a flight, a landing, a closing or the art cuts to
    Playing with the notice. No release line.
24. 4.4 (architect decision, review 1.6). The Dial made ahead uses the last Dial's days and counts, or none; the message's own go in before the turn. No release line.
25. R1 (architect decision, review 1.7). Equal requests: same class, name and fields; for a `Static` the bytes of `draw()`, because its function is new each time. No
    release line.
26. 4.5, R13, B3 (architect decision, corrects the first text). A tour's next show from Playing, Paused or the art is a flight without a street; only a quiet tour
    load has none. No release line.
27. 4.10, R30, section 6, B12 (architect decision). The paper look logs one line a minute while the picture moves, and H2 and H3 read it with one command from tools the
    box has. Today's numbers per animation are DEBUG and come only at its end. No new tool file, no timer. No release line.
28. 4.6 (architect decision). A rose job that failed is not asked for again for that show; Playing stays on. No release line.
29. 4.8 (T1, corrects the text). `ShowView.kind` and `.saved` stand after `year_text`, before `mtx`, not after `bands`: `test_ui_screens.py` pins the last three
    fields as `mtx, bands, fav`. `fav` is still last. No release line.
30. 4.8 (T1). `Tape.kind` and `.saved` are left out of comparisons too, as entry 13 says for `ShowView`. No release line.
31. 4.8 (T1). `on_switched` leaves `saved` as it is when the caller does not say (None). No release line.
32. 4.8 (T1). A show that cannot be classified has `kind="unknown"` in `Tape` and in the view of Playing; only the Dial and the flight have `""`. On the sign both say
    nothing about the kind. No release line.
33. 4.7 (T2). The renderer keeps the height of the bar last pushed and covers the larger of old and new, so today's 17 rows after a paper bar of 24 leave nothing behind.
    Every end of a bar clears the height. No release line.
34. 4.7 (T2). `bar_rows` is required beside `hold_bar`, with no default, and the picture `hold_bar` returns is checked like a finished frame. A fault is a logged
    drawing error, as in a frame. No release line.
35. 4.3 (T3, closes a gap). An `after` Screen obeys a drop mark at the head of the queue, though it takes no message: the renderer can start one again at a wake, which
    would otherwise draw the dropped part. No release line.
36. 4.3 (T3). One `_to_<kind>` method per kind of message and a `Part` base with `picture`, `night`, `moving`, `still` and `cancel`. No release line.
37. 4.3 (T3). An `after` Screen with nothing on applies a made-up `Spin` of the last show and state, so Playing is written once. No release line.
38. 4.2 (T3). `wake` with a paper request while asleep replaces the message kept in the dark: the queue stays the mark plus the newest. No release line.
39. 4.10 (T3). The minute counts the pictures after the one that opens it, so 30 a second reads 30.0. No release line.
40. 4.2 (T3). `Screen` keeps the renderer's default for `moves_tier` (true), also in a landing, an opening and a closing. No release line.
41. 4.4 (T4, in place of "one shallow copy per song view"). The small moon has one Night per playing show, updated in place, and the words the Dial kept are cleared when
    the song changes: `papermoon` keeps them by `id()`, which Python may use again for a new copy, so old words could show. No release line.
42. 4.4 (T4). The time of a flash-off post counts on a Dial that has just come on too, so a later one of the same four does not start half a blink. No release line.
43. 4.4 (T4). A Dial opened by a knob builds the playing show's view with the Dial's own mapping, so it fits the next post. No release line.
44. R6 (T4). All of S04a to S04f are drawn with `direction=-1` in the references, not only S04b. The tests pass it. No release line.
45. 4.6 (T5). Offline counts as playing for the clocks and for "still": the player's state is still "play". No release line.
46. 4.6 (T5). A song's pages count from `up` plus the song's offset, so a new song starts on page 1. No release line.
47. 4.6 (T5). A lamp or notice that is on already when Playing comes up does not move in. No release line.
48. 4.6 (T5). The job for a new stage draws one Playing picture and not the pieces of the landing: nothing lands there. No release line.
49. 4.6 (T5). While the stage of another show is made, the old picture and state stay; for a change of speaker, `saved` or `kind`, song and state go on the old sign at
    once. The limit of 1 s counts from the first ask, also when a newer one replaces it. No release line.
50. 4.6 (T5). `papermoon` does not key the strip it keeps by the number of songs, so a stage whose number changes gets an empty shelf. No release line.
51. 4.7 (T5). A hold with no Night or picture yet uses a plain face over black: a fault there would drop the screen. No release line.
52. R15 (T5, corrects the plan). M23 shows the sign's first line over the second page of the name, which no course of `t0` and `up` gives; its test sets the song's
    offset too. No release line.
53. 4.5, R11 (T6 and orchestrator). `trip.py` leaves out the lit windows of the far town that Playing draws, so they would jump in at the hand-over. `paper.py` puts a far
    piece with its windows on the Night's shelf, where the Trip looks for it: the town rises with them. `papermoon/` stays as delivered. No release line.
54. 4.5 (T6). A playing post of the flight's show before any landing post cuts to Playing: it is not "while landing". No release line.
55. 4.5 (T6). The 5 s run from the first landing post. A later one with another stage replaces the job until the landing's first frame is chosen; after that the new
    stage comes with Playing. No release line.
56. 4.5 (T6). On a Night that stays, only the kept words and name go when the view changes, so the prepared pieces stay. No release line.
57. 4.5 (T6). The flight's clock starts when the message is applied, not when it was posted: at most a picture apart while awake. No release line.
58. 4.6, 4.9 (T7, closes a gap). The app calls `release()` after a hold that fired too, about 0.45 s after `hold()`. So a release cancels the postmark's job only within
    0.3 s of the hold; a later one lets it finish. No release line.
59. 4.6 (T7). With no hint ("") Playing keeps its song line, because `papermoon` draws "Track n" for an empty text; on the Dial the second line is empty. No release line.
60. 4.6 (T7). A postmark once seen is kept for that notice by show, and it survives the two places that empty a shelf, so it is never cut on `ui-renderer`. No release line.
61. 4.6 (T7). Any later Dial or Playing post ends the notice; "Paused" and the like then turn in again. A notice that cut a flight makes the flight's show the one to come
    back to. No release line.
62. 4.1, 4.6 (orchestrator, closes a gap). With Visuals off no rose may be made, and the scene had no way to know. `Front` gets one more argument, `visuals`, a function
    that `app.py` gives it and that is asked each time, because the menu changes the setting while the box runs. No release line.
63. 4.6 (T8). A rose that is made survives a drop and a pause, so a menu over the art comes back as a cut; one still being made is cancelled by a drop. No release line.
64. 4.9 (T8). The Dial made ahead is used once and let go at any drop: a Dialer that has turned cannot be used again. No release line.
65. 4.6, 4.10 (T8). The rose's job gets the Night's seed and colors, not the Night, so it keeps none alive. No release line.
66. 4.6 (T8). A closing for another show keeps the rose on until that show's stage is made (1 s at most), then cuts to its Playing. No release line.
67. 4.6 (T8). A saving notice in a closing ends it and keeps the state or stage that was waiting. No release line.
68. 4.10, R26 (orchestrator, makes the text exact). "At most four Nights" counts the scene's own: part, new stage, last Playing, small moon. The Dialer of `papermoon` holds up
    to three by itself (now, old, the face on the moon), so on the Dial in a fast spin five may live in all. No release line.
69. 4.10, R25 (code review 1.1). When a message in the middle of a round fails, the scene is dropped, one error is logged and the rest of the round is applied; the
    error of the last one goes up to the renderer as before. No release line.
70. 4.6 (code review 1.2, left). After the slow-scene guard has turned the art off, one rose per show is still made aside (about 8 ms) and never shown. The fix needs a new
    member on `Controller`, which the list of allowed changes does not have. No release line.
71. 4.2, 4.10, R25 (E1, a fault found by its test). A move that ended while the light went down let its `after` take the drop mark of `sleep()`, so a wake without a
    request did not draw afresh. `Front.wake` puts a mark of its own when the box is asleep and no request is given. No release line.
72. 5 (E1). 35 tests of T3 to T8 carried the number of another requirement in their name; they were renamed, with no change to a check. The comparison of requests in both
    looks leaves out `pre` and `warm`, the made-ahead objects that only today's look has. No release line.
73. R6 (E2). S25b differed only because the test had not listed the band's display name from `artists.json`, as `main` does. With it, all 15 Dial states equal their
    references; none had to be compared with `papermoon`'s own drawing. No release line.
74. 4.5, 4.9 (E2, seen, left). After "Couldn't play" or "No Wi-Fi" the old flight and its job are let go at the next paper screen, not at once: the renderer draws the
    notice and the drop mark waits in the queue. Nothing of it is seen. No release line.
75. 5 (E2, E3). Tests were proven by breaking a copy of the code in a scratch folder, not the files of the repo. No release line.
76. R15, R17 (E3). All 17 Playing states equal their references. The skip burst is compared with an undisturbed screen with the song's lines and the strip masked out,
    because those follow the player. No release line.
77. R22 (E4). With a Builder that never finishes, "every control" means every one that does something visible on that screen by design: turns and STOP in the flight, no
    holds in the art. No release line.
78. R26 (E4). The 500 shows each pass the Dial, the flight and Playing, but each is drawn on one of them only and every 50th in full, to keep the time of the file. Counted:
    at most 5 Nights in all on the Dial, 3 in the flight, 2 in Playing. No release line.
