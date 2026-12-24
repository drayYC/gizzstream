# Amendments: paper-lists

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and, for a new path, its
`release:` line for the owner to approve.

1. 4.4, R24, PLAN T3 (spec-1.1). A rose that comes back from under a cover comes back as build 2 shows it: open, no record, its clock starting anew, the same part and the same
   made rose. The spec let the opening run on by the clock, which
   `test_r20_a_menu_opened_over_the_rose_and_closed_brings_it_back_at_once_with_no_record` forbids; that test stays unedited. No release line.
2. 4.4, R24, PLAN T3 (spec-1.1). The cases beside it are settled the same way. Still opening: it comes back open. Closing: Playing at once. Not made yet: its job goes on, and the rose
   comes as a cut. A song that changed under the cover raises no name. No release line.
3. 4.12, PLAN rules, T3, T5, T6, T7, T9 (spec-1.2). Each task that adds an entry to `KINDS` adds its row to the table in `docs/UI.md` in the same commit, because an older test
   compares the two and would fail from T3 to T9. No release line (`docs/` is released already).
4. 4.4, 4.12, R24, PLAN T5 (spec-1.3). "didnt-load" lets the kept flight go. Kept, it would swallow the new Travel of SELECT, and the claim in `test_r12_...` that the old job is
   cancelled would be false. That claim stays. No release line.
5. Section 8, PLAN rules (spec-1.4). New default B17: `papermoon/` is not changed at all; the brief's last resort needs an amendment first, because V2 forbids it. No release line.
6. Section 8 (spec-1.5). New default B18: H4's pass sentence is ours, and is quoted from `plan.json` for the owner to see. No release line.
7. 4.4, row Playing (found by the architect while fixing round 1, applied by the orchestrator in the architect's words). If the show changed under a cover, the new one comes at once and
   the kept part is let go. "Build 2's new stage" could leave the old show up for as much as a second, against R25. No release line.
8. 4.4, row Rose and the bullet on the way back (spec-2.1, spec-2.2), in the reviewer's words. An `Ambient` of another show gets the new show at once; the bullet points to the table
   for its exceptions. No release line.

## Decisions made

9. T1: the Back row of Settings has an empty second line, as the design's own sample has it: "Back to the music" would be false there.
10. T1: `level_actions` takes `favorites`, so the chosen place matches the rows of a box without favorites.
11. T1: `RandomTrip.favorite` is set in both looks, as it is out of comparisons.
12. T1: Settings posts a `Static` named "Menu", drawn by today's `main_menu` under the title "Settings" (the fallback of 4.9).
13. T1, a lapse: three fixes to the rig in `test/test_paper_lists.py` were made with a short script, against the brief's "Edit and Write only". The result was read and tested, and is kept.
14. T2: the matrix of the Wi-Fi code travels as tuples of 0 and 1, not as `bytes` (R2: tuples, texts, numbers and None only).
15. T2: a tape's row says "Audience", not "Audience tape", as the design's samples of the list do.
16. T2: an unread venue is told from an empty one with `facts_known`; without it the row says "...".
17. T2: a favorite "saving" at 0% says "Waiting to save", as `favorites.items` does.
18. T2: `Said.names` is empty where the row of section 9 shows no name (no-wifi, rolled-back, setup-starting, setup-phone, setup-trying, setup-leaving).
19. T2: a tape with stars but no reviews is "Not rated". The playing favorite's flag follows today's dot of the loaded show, also when it is stopped.
20. T2: the question on Wi-Fi has section 9's note, "The music stops while you do."; today's look keeps its own.
21. T3: `Part` moved to `paper_lists.py`, so that module never imports `paper.py`. A cover's picture does not set `Scene.night`.
22. T3: a Spin (play, no seek) of a covered flight's show lands the flight. "The same show" under a cover is the Night's code and date.
23. T3: an art message over a rose that was closing goes to the Playing under it; a rose not drawn since the cover gets no closing move.
24. T3: a band name the fonts can't write becomes its code also inside a second line; the speaker's value becomes "Speaker". A question with another title is a new part.
25. 4.10, orchestrator, built in T4: in the second line of a tape without a rating, the parts of the identifier between its dots count as words. So a long one reads "Not rated  miller.97065…"
   and not "Not rated…" for every tape. Nothing is cut inside a word. No release line.
26. T4: when even the first part of such an identifier is too wide, the package cuts it by the letter (B11).
27. T4: the fallback is kept per level and title, as `ListPart` is, so another question tries paper again.
28. T4: R29 needed no code: Screen trouble uses `screens.notice` only. It covers faults in drawing. A box whose `papermoon` can not be imported at all does not start in the paper look, as in build 2
   (`push.py` imports it); the package ships with the code, so this stays.
29. T5: a message's time starts at its first picture, not at its post, so the move is seen from its start, also after a wake.
30. T5: a `Boot` or `Static` whose data says nothing known stays foreign. "Changing band" to all bands wears the box's own night.
31. T5: the labels of Info are "Wi-Fi", "Address", "Version", "Hardware"; a network the fonts can't write is "Your network" there too.
32. T6: Collecting steps as today's does: the next moon comes with the first picture after 0.15 s, so about every 0.167 s at 30 pictures a second.
33. T6: Collecting wears the home night. When `order` changes, the row of moons is made anew on a new home Night, because the package keeps moons by how many are lit; the Night of each band is made once.
34. T6: no decoder of such codes is installed, so the test reads every square from the panel against the matrix, as the brief allows.
35. T7: `Screen.request` is a property read from its message; `App.on_shown` unwraps it with `getattr`, so `app.py` imports nothing of the paper look.
36. T7: `paper_lists.said()` gives Shut down its words, as that request has no data; the three fields of `Screen` go by the message's kind.
37. T8: "tiers as today" is read as the paper look's own rule (every `Screen` moves its tier); only "see-you" and "right-back" do not, as 4.8 says.
38. T8: the walk is checked against `PRESS`, `LEVELS`, `SAYS` and `KINDS`. A new state in none of them, as boot, loading and collecting are today, is caught only if it brings a new kind or message.
39. T9: no D number was needed; GZ-D-053 and 058 to 061 are in `docs/UI.md`. `docs/CODEMAP.md` also got the missing `plans/paper-stage` row and true totals.
40. T9: the engineer's commit 766cb07 names Claude Sonnet 5.6 as co-author, not the line the task gave, because it says that model did the work. Left as it is. The same holds for E1's a751b82.
41. Phase 7, orchestrator: run 20261224T182605Z-run-28787c says FAIL for V1, only because no test is named for R12, R25, R27 and R32; the plan has them in E2 and E4. No test failed; V2 passed. The build goes on, as this is
   none of the brief's reasons to stop. V1 has to pass in Phase 11.
42. E1, orchestrator: in the Speaker list `on_rooms`, `_speaker_choose` and `_speaker_switch` go by a row's text, against 4.5 and R10 ("a room called THIS BOX is a room"). E2 fixes it for the paper look only, by the rows' keys;
   today's look keeps its lines. No release line: `states.py` is in the list.
43. E1, orchestrator: a show that ends by itself while Tapes is open is still taken for playing afterwards, in both looks, as before this build (`on_ended` leaves Tapes out). Not changed here, because today's look may not change. For REPORT.md, as a follow-up.
44. E2: amendment 42 is built in 9eb68c1 (`_speaker_keys`, `_paper_speaker_choose`). Left as they are, in both looks: two rooms of one name lead to one speaker, as the player takes a name; a room named exactly "This box" counts as the jack once it
   is in use. Today's look keeps the faults by text; a follow-up for REPORT.md.
45. E3 (bb78a54): `Row` has `code`, the band that stands for a value the fonts can't write; `menu_data` takes the chosen bands. An empty room or network name gets the stand-in as well. No release line: files of the list.
46. 4.5, 4.10, B14, R30, orchestrator, by the brief's fork "A text does not fit" (the table in section 9): a show of the day whose venue is read and empty says "Venue not known", the design's words "where there is less room", because "1977  The tape
   doesn't say where" is 123 px in a place of 118 and would be cut in every such row.
47. R30, 4.10, orchestrator, same fork: a room of 32 letters on the menu's Speaker line and a network of 32 letters on Info end with "…" after a whole word; the Speaker list and the messages hold them whole. "Join this Wi-Fi" shows only the
   box's own network, `TimeMachine-` and four digits, so 32 letters can't occur there and R30 is tested with that name.
48. E4 (a5f0efc): `Scene._uncover` keeps the screen as `under` until it has taken the post, so that one that fails on its way back lets its job go. When sleep and wake fall into one round of the renderer, the cover and what is under it stay
   as they were, because the light never went off.
49. Phase 10 (8b5dbd7): a venue whose hall is too long by itself is cut at a word before `papermoon` gets it (`_venue_line`), as 4.10 forbids half words.
50. Phase 10, orchestrator: tests-1.13 stays open for the owner. The sample network name and hardware address were in `test/ui_samples.py`, `tools/papermoon/samples.py` and the reference S12 before this build, which may not change them.
