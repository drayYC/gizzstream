# Amendments: paper-engine

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and,
for a new path, its `release:` line for the owner to approve.

1. R1, 4.3 (architect decision). The second way of sending is a subclass in its own module, `ui/push.py`, not a switch
   inside `Renderer`. Today's look then never runs or imports a line of it. No release line.
2. R3 (architect decision). `PaperRenderer` composes with today's own code into a canvas in memory. The final pictures are
   then equal by construction, and there is no second set of composing rules to keep in step. No release line.
3. R7, R8 (architect decision). The resend and the light belong to `ui-push`, not to `ui-renderer`. The thread that knows how a
   push ended decides, so a late result cannot undo a newer one. No release line.
4. R2 (architect decision). The pin is a frozen copy of the old `render.py`, played beside the new one, not a stored hash. A hash
   would depend on the machine's text engine. No release line.
5. R10 (architect decision). WITHDRAWN on 2026-12-23 after review finding spec-1.4; entry 10 replaces it. It said: "In the paper
   look the grey picture is used only when the notice cannot be drawn. If the panel refuses the notice, the notice is sent
   again each second." That departed from the brief's ruling 4, under which `Screen trouble` behaves as today.
6. R13 (architect decision). An exception out of `Display.push` on `ui-push` counts as a failed push and is sent again. Today it
   drops the request, but the request may be long gone when it arrives. No release line.
7. R17 (architect decision). `save` reads `look` and `paper_fps` from the disk, not from the start of the program, so a running app
   does not undo `ui_look.py --no-restart`. No release line.
8. R23 (architect decision). `soak.py hands` in `tools/papermoon/` stops with a message, because ruling 10 keeps `hands.py` in the
   design folder. No release line.
9. R25 (architect decision). `ui_demo.py --look paper` uses the app's switch interval, or its numbers would not be the app's.
   No release line.
10. R10, 4.3 (architect decision, spec-1.4; replaces entry 5). A panel that refuses the notice is sent the grey picture at once, as
    today, now by `ui-push`: `send` gets `instead`, a second picture for the same attempt. The thread that learns of the refusal
    acts on it, so nothing waits for a result to travel back. No release line.
11. R16, V1 (architect decision, spec-1.2). The test waits without timers and never skips, and V1 accepts no skip. The brief lets it
    skip on a machine too loaded to tell; instead a slow run is tried up to 3 times. In a trial with today's `Renderer` and a
    small second thread both runs gave 30.0 a second, 5 times out of 5 (one of them beside 5 busy processes), and 28.8 and 30.1
    beside 10 on this 10-core Mac, while a 25 ms sleep took 77 to 96 ms. No release line.
12. R16 (architect decision, spec-1.2). A second run with 25 ms for draw and 25 ms for push. At 25 + 11 ms one thread could give
    27.8 a second and pass the mark of 27; at 25 + 25 ms it can give at most 20. No release line.
13. Section 3, R23 (architect decision, spec-1.3). `data/` has 5 files, not 3, and R23's test compares them with the design's.
    No release line.
14. R23 (architect decision, spec-1.5). One more allowed edit: `render.py` removes its temporary HOME folder with `atexit`, so it goes
    after an error too. The tools' tests give each tool a TMPDIR of its own and find it empty. No release line.
15. Section 6 (architect decision, spec-1.1). The `owner-step:` lines are gone. H1 to H3 are only human checks in
    `validation/plan.json`, so the owner records each once. No release line.
16. 4.4, R10 (review spec-2.1, orchestrator decision). One more seam in `render.py`: `_show_trouble` takes the notice and the grey
    picture from one method, which both classes use. So the notice text exists once and `PaperRenderer` can hand over the
    grey as `instead`. Today's order of pushes stays. No release line.
17. R2 (engineer decision, T1). The frozen copy's blob id is a literal in the test, hashed from the file's bytes, so the test needs
    no git and no history. No release line.
18. R2 (engineer decision, T1). The light trace holds time, blocks sent so far and value, so it also pins the light's order against
    the pushes. Pushes take no fake time, so no tier moves during the tour. No release line.
19. R20 (engineer decision, T2). The import test names the allowed standard library modules one by one, so a new dependency is
    noticed. No release line.
20. R23 (engineer decision, T3). `soak.py hands` wraps `import hands` in a try, so the rest of the function is not dead code; its
    docstring's second example is now a mode that runs from this copy. No release line.
21. R23 (engineer decision, T3). "No file left behind" is checked in the tool's TMPDIR, the repo root, `tools/papermoon` and
    `test/reference/papermoon`, without `__pycache__`. No release line.
22. R18 (engineer decision, T4). `BAND_FIELDS` stays as it is and `gel` is checked beside it, because an old test pins that tuple.
    No release line.
23. R24 (engineer decision, T4). `ui_look.py` prints the look in effect, so a missing or wrong line reads `now`. `now` with no
    `ui.json` makes no file and still restarts. A symlinked file stays a symlink. No release line.
24. R17 (engineer decision, T4). `save` reads the file once: `_keep_broken` also returns what is on disk. A broken file that cannot be
    renamed counts as missing, so the loaded lines stay. No release line.
25. R14 (engineer decision, T5). A packed frame goes as one whole push whatever `push` says; an `image` given beside it is ignored.
    No release line.
26. R14 (engineer decision, T5). "Pixels the bar changed" means the RGB differs between the unpacked picture and the same picture
    with the bar. `render.py` uses `display._unpack565`, which holds the levels the spec names. No release line.
27. 4.4 (engineer decision, T6). Two more small seams: `_numbers(name)` and `_judge(run, request, started, ended, cost)`, split out of
    `_measure`, so results do not copy the tier and guard rules. `_trouble_pictures()` is the method of entry 16. No release line.
28. 4.4 (engineer decision, T6). `_panel_has_picture()` is asked after the type check in `_fades`, since the paper one may wait; the
    answer is the same today. No release line.
29. R4, R9 (engineer decision, T7). `show` is `(mark, own)`, one `Mark` per posting. A hold-bar or release picture that takes the place
    of the request's own frame keeps its `on_shown`, without counting as one itself. No release line.
30. R8 (engineer decision, T7). `fade` up waits for the newest picture handed over, unless none is coming; the `light` of `send` waits
    for its own picture or a later one. No release line.
31. R7 (engineer decision, T7). `drop_resend` also covers a picture in hand or in the place. No release line.
32. R12 (engineer decision, T7). `send` after `finish` is ignored, and `finish` does not try a refused picture again. No release line.
33. 4.3 (engineer decision, T7). `RESEND_EVERY` and `ERROR_PAUSE` come from `render.py`, so each has one value. No release line.
34. R6 (engineer decision, T8). Not started, `step()` returns 0.0 while a result waits, so a still picture is counted without a new
    post. No release line.
35. R6 (engineer decision, T8). A name's numbers with no frames yet are dropped when its animation ends; a late result still adds to
    and publishes the old name. No release line.
36. 4.3 (engineer decision, T8). `PaperRenderer` has 30 as the default of `fps_cap`; `Pusher` has two small extras, `running` and
    `on_thread()`. No release line.
37. R10 (engineer decision, T8). The `Screen trouble` notice goes into the canvas too, so later pictures compose over what the panel
    shows. No release line.
38. R1 (engineer decision, T9). The renderer's class and rate are chosen into variables, so `main` keeps one constructor call.
    No release line.
39. R19 (engineer decision, T9). `push.py` has its own `SWITCH_INTERVAL`, because `ui` modules import nothing outside `ui`; a test holds
    it to Archivary's 0.5 ms. No release line.
40. R25 (engineer decision, T9). `ui_demo.py` sets only the switch interval, not `set_own`, as it reads no `ui.json`; the `sending:`
    line follows the header line. No release line.
41. R27 (engineer decision, T10). GZ-D-047 to GZ-D-051 are recorded in `docs/UI.md` "The paper look". `docs/DEPENDENCIES.md` is
    unchanged: the build adds no runtime dependency. No release line.
42. Section 3 (orchestrator decision, Phase 6). `timemachine/fonts/README.md` lists the six new fonts, because `docs/UI.md` points to
    it. It lies inside the approved release `timemachine/fonts/`. No release line.
43. Section 3 (orchestrator decision, Phases 9 and 10). `test/test_paper_engine_edges.py` is a second test file, because the test phase
    may not change a file the pinned check runs. It lies inside the approved release `test/`. No release line.
44. R27 (orchestrator decision, Phase 10). The counts in `docs/CODEMAP.md` include the plan records Close commits. No release line.
