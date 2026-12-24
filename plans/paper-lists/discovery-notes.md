# paper-lists: discovery notes (index)

Six areas, one report each, saved as delivered (section 2 of the design notes is the condensed `hands.py`):

- `discovery-notes-menus.md`: the menus in `states.py` and `menus.py`, rows, levels, ways back
- `discovery-notes-messages.md`: notices, setup, update, power, starting, Collecting
- `discovery-notes-scene.md`: `ui/paper.py`, renderer, push, prebuild
- `discovery-notes-package.md`: how to call `papermoon`
- `discovery-notes-design.md`: section 9 in full, `hands.py`, `samples.py`, contradictions
- `discovery-notes-tests.md`: rigs, older tests that change, build 2's validation

## Brief claims checked

Every line number and fact of the brief holds at 945c356, except these. None changes a ruling; the brief's own rule is "use what the code says, correct it in the spec, go on".

| Brief says | What is there | What follows |
| --- | --- | --- |
| The `Static` list names Menu, Tapes, Bands, Confirm, Info, Volume, Notice, setup code | `Static("CantPlay")` at states.py:907 is one more | It gets data too ("This show didn't load") |
| `Boot` with a title: starting, updating, restarting, Wi-Fi setup | also changing band | "Getting their shows" message |
| Restart waits for its own first picture | yes, and never before 1.0 s nor after 5.0 s (states.py:52-53) | the reboot can be asked for before the 2.0 s moon has set; ruling 7 says the wait stays as today |
| V1 and V2 find their starting point from git | only V2 does; V1 has the base count as a number | measure the count at the merge base, expected 8668 |
| An older test pins the label of a random favorite | none does | nothing to change there |
| 3 px a square, 2 above 33 squares, margin of 4 | the package draws 33 squares at 3 px, clipped to 8 px of white | the box's own code should be 29 squares, which fits; to be proven by a test |
| Section 9 has the texts | it has no row for the update result "Rolled back" and a few row values | written in the same way, listed in REPORT.md |
| The longest room name Sonos allows | no published limit found | choose a stated length and record it |
| "Never cut in the middle of a word" | `letters.fit_to` cuts by the letter when one unbroken word is too wide | the caller has to cut such a word before it hands it over, or the case is listed |

## The findings that shape the design

1. `App.on_shown` and `Controller.on_shown` look for the very `Boot` object that was posted. A wrapped one is never recognised, and every Restart would wait 5 s.
2. `Front._kind` calls any notice with `about` "saving" when the screen before was paper. Menus are paper now, so it must look at what is under the notice.
3. `Scene` holds one `Part`. A list or message has to keep the part under it, and `last`, `night` and the jobs must not be overwritten by the list.
4. `lists.Looks` makes a look on the thread that asks. `favorites.items` wants a whole Night for every row.
5. `Screen` has no `dark_after`, `crossfades` or `moves_tier`, and its hold bar cannot be left out for the code.
6. Tests that call the `Controller` give settings without `look`, so the look has to be a keyword with a default.
