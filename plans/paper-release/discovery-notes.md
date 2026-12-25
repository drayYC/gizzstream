# Discovery notes: paper-release (index)

Five areas, each report saved verbatim: `discovery-notes-start.md`, `discovery-notes-slow.md`, `discovery-notes-jack.md`, `discovery-notes-page.md`, `discovery-notes-tests.md`. Tree: main at 3b40aad.

## Brief claims checked (merged; only what differs)

1. `load` has a third early return: a file that is JSON but not an object. All three must give paper.
2. `push.prepare` loads only a little drawing code and no font. `paper`, `paper_art` and the paper fonts load in `App.__init__` (app.py:268), after the renderer is made. The trial must load them itself.
3. Import and font errors end the program today. A drawing or packing error does not: it is caught on `ui-renderer`, and the box stays up with no Dial picture.
4. "They find their starting point from git": only V2 does. V1 holds a count that is written in by hand.
5. A player error and a lost Wi-Fi are shown at once only in the flight itself, not on the Dial or in a menu. "As today" keeps that.
6. "A show whose sound comes after the message still plays": the sound plays; the screen stays on the message until a control is used. If a knob is turned on the message first, the load is dropped. "As today" keeps both.
7. The flight has a third label, "Random favorite".
8. The fork table names `ui_look.py now` only. The older tests on `ui_look.py paper` writing the key become false by the same ruling 2.
9. OV-54 of the package gives the phone page a show's colors. Ruling 4 replaces that.

No difference blocks a requirement, so there is no memo.

## Points the architect has to settle, with the orchestrator's recommendation

1. **The 30 s return of the Dial during a long load** (slow, risk 1). A knob turned in a flight opens the Dial and the load goes on. With an earlier show still playing, 30 s without input now shows that earlier show while the chosen one is still loading, and nothing gives the load up any more. It could not happen at 20 s. Recommended: while a chosen (not quiet) load is under way, the Dial does not go back by itself; the 60 s limit still ends the load, and the return follows as today. Controls stay as they are. List it on the card.
2. **A stale `duration`** (jack, risk 1). A duration that is not None can belong to the tape or track from before. The wait must be sure that the length is that of the wanted track, by something mpv reports, not by a guess in seconds. Look it up in mpv's and python-mpv's documentation.
3. **Older jack fakes** (jack, risk 2). They know no `duration`. Do not put a rule in the product that only serves a fake; the brief lets the three claims in test_ui_menus.py change. A wait must also end when the clock stands still (count the steps) and when the app stops.
4. **What the trial has drawn is kept** (ruling 3). Module caches may be enough. Say what is kept and how a test shows it.
5. **Trial cost.** Nobody has measured a cold import plus one Dial. Measure it at the architect's desk if possible without writing into the repo; the limit is what the trial adds beyond work the app does anyway.
6. **Placeholder text on the phone page** counts as "every text": it needs a color of its own.
7. **docs/UI.md.** Many tests cut it by heading. Keep headings and levels; frame today's parts under "The earlier look" without breaking those cuts.
8. **V1 and V2** need a list of allowed changes per file, `NO_AUDIO` exempted, and a new base count. The two long commands of the brief come near 9 minutes: split off test_paper_scenes_long.py as build 4 did.
9. **The new test file has 60 s.** Use jumps of the clock, not walked flights.
