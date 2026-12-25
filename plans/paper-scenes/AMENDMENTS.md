# Amendments: paper-scenes

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and, for a new path, its
`release:` line for the owner to approve.

1. **Spec 4.4 and 4.7, how the stops of the drive reach the Scene** (spec-2.1). `app.py` hands `paper.Front` one more optional argument: a call from
   `paper_art.py` that gives the stops for a view. `_bloom` gets it as `stops` and reads it on `ui-prebuild` when the drive is made. Without it the drive has
   this show alone, so the older tests' `Front(...)` calls stay as they are. A test of R23 goes from the Controller to the panel with two or more stops. Reason: the spec names
   the reader and the maker of the stops, not the way between them. No new path.
2. **Details decided in T1.** `scenes.PAPER_ONLY` is a tuple, like `NOT_HOME`. `cue_for` skips paper-only rows of the built-in table too, so one check covers both. One helper,
   `settings._is_scene`, serves `scenes` and `cues`. The tests pass overrides in instead of changing the theme's globals.
3. **Details decided in T2.** The Chooser keeps the deal of every show it has seen since the start, so going back to a show does not deal it again. The owner's cue rows are filtered once per show,
   with the order. An unreadable cue word is dropped from its row; the row's other words still work. Agents sign commits with their own model's name.
4. **Details decided in T3.** The Controller judges steps by the raw position reading, never one carried forward by the clock. At a song change the choice is at second 0, and readings taken by then
   are ignored, because they may be the old song's. The position counts as unknown while a command is pending, a skip burst is open, or the player names another track. With the art closed and the position
   unknown, the last choice stays. `step` rises with every new choice, also with the art closed. A cover is any screen but playing, paused, Dial or travel that comes while the art is open.
5. **Details decided in T4.** A scene job carries the store of the show it was made for, so a result for a show that was left is never taken. Without `data` the song number is 0, so the rose is made once a show, as
   before. The next song's scene gets the present view with the next number and no title; no scene draws the title. If the shown scene is the only one left to pick, it stays. The replacement of a failed scene counts
   as a replaced wish, so it waits 1.2 s in Playing. A step during the opening is asked for at once and shown after it. R26 `replace` is tested with an owner's pack that has no art of its own.
6. **Details decided in T5.** After a cover, the present scene is drawn once before a change to a scene that was picked only then. A scene counts as waited for under the cover if it was picked before the cover came; made by then, it is
   there open, with no change. During a change the next song's scene is not asked for; during an opening from the moon it is.
7. **Details decided in T6.** `Front` takes the Scene's `put_off_scene` when it is built, because an older test replaces `front.scene` with a stub. The mark for a flight that comes on is set in `FlightPart.__init__`, one place for both ways in.
   A put-off job that is asked for again counts its wish as having stood already; a replaced wish still waits 1.2 s.
8. **Details decided in T7.** The slow scenes are one set of names on the Scene, kept over shows. With the art off, the picture on the screen stays, also when another scene is ready. A waiting job reads whether the art is off as it
   begins, like the put-off mark. `Chooser.tour` holds all seven dates; the stops leave out those whose first band is another. The drive "can come" by the show's order and its titles, not by the spare list. "The show plays"
   leaves out a paused one. `App._ask_venue` keeps its own list, because a new snapshot clears `_asked`.
9. **Details decided in T8.** `_sheet_row(band)` serves both looks and reads the look from the module value `_drawn_look`, because a test replaces it with one argument. Both tiles of a band share one `Night` with no venue. A band folder
   without usable art still gets both tiles, as the box would show them.
10. **Details decided in T9.** The memory test measures the second 1,000 pictures and leaves out the packing for the panel, which no scene holds (with it the file came close to its 90 s). No D numbers were added: the new decisions are GZ-D.
    The rules for a paper scene in `docs/UI.md` are prose, so that the file keeps one block marked `python`. The count of `plans/` in `docs/CODEMAP.md` was stale before this build and is left.
11. **Details decided in E1.** The new tests carry the number of the rule they check. The message cover is raised with `show_notice` and the volume cover with the older tests' `open_row`. The comment at `ART_FROM` was reworded with the others.
    No new test for unnamed songs or seeks over several boundaries, which earlier tests cover. An unknown position read as 0 with the art open is caught by the test of the skip burst.
12. **Details decided in E2.** Jobs that end late are stepped by hand, the event falling inside the maker's call, so the points in time are fixed. The tests of failing scenes use stand-ins for `program.make`, because the handling does not
    depend on the pictures. "A slow scene" in the flight case is a scene job that takes long, not one that the guard left out.
13. **Details decided in E3.** The message cover over a move is the box's own "sonos" notice, which carries the data that a message on the box has. Held buttons go through `InputModel` and count as one press, because the art has no holds.
    Waits in the walks are shortened by jumps of the fake clock, so that no case is left out. The expected closing picture is computed in the test, not read from the code.
14. **Details decided in E4.** Broken packs are tested where the scene is made, not on a whole box, because an older case already goes to the panel. "Damaged" covers missing, not a PNG, cut off and all clear. A failing `_ask` is a read of
    saved facts that raises, the only way it can fail. Today's art sheet is pinned by a table written out in the test.
15. **Details decided in E5.** The whole suite was run in three commands, as the risk note allows, with the memory test on its own. `overlay._arts` keeps entries for the test packs after a run: it is a cache keyed by the pack itself, so
    no later test can meet them, and no reset was added.
16. **Details decided in the fixes after the test review.** `open_rose` compares with a fresh scene and asserts that the shown one is not poured paint, which depends on the pictures drawn before; no caller shows it. No test of the new
    file reads the home folder of the runner any more.
