- The design's drawing code, 6 fonts, 7 tools and 123 reference pictures move into the app. No new screen is shown yet.
- `"look": "paper"` in `ui.json` turns on a second thread that sends whole pictures, up to 30 a second. `tools/ui_look.py paper|now` switches it.
- Without that line the box runs as today: one thread, the same bytes in the same order, proven against a frozen copy of today's renderer.
- New settings `paper_fps` (1 to 30) and `gel` (7 colors per band). The app never writes `look` or `paper_fps` by itself.
- In the paper look only: a faster thread switch, and one memory clean-up after the first load.
release: timemachine/ui/, timemachine/fonts/, plans/paper-engine/design/, setup.py, tools/papermoon/, tools/ui_look.py, tools/ui_demo.py, docs/, agents/IMPLEMENTATION.md, test/
ungated: none
Validation: 2 agent checks (V1 whole suite, V2 allowed files only), 3 human checks H1-H3 on unit 1. dry run: run by the session
    VALIDATION dry-run paper-engine
    verdict: CLEAN
    run: 20261223T232656Z-dry-7cd713 ended 2026-12-23T23:31:12.071Z
    pin: 80a23333cba59c56b3ab4c0dcb07b95a4d56ead04c66857640855d3b008b1772
    code: head 23cd9d805d32 clean false
    counts: AS-EXPECTED 2, HUMAN 3
    not passing: [HUMAN] H1 H1 (today's look, as before)
    not passing: [HUMAN] H2 H2 (today's screens through the new thread)
    not passing: [HUMAN] H3 H3 (speed and heat of the new design)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: none, the brief leaves no choice open
Open: the 30-a-second test never skips, though the brief allows a skip on a busy Mac: timers run late in agent sessions, so a skip would have left it unproven
B1 the memory clean-up pause falls just before the Dial opens, while Collecting is up; its length on the box is not known yet · B2 a stuck panel is waited for 1 second, then drawing goes on and the newest picture is sent when it comes back
spec sha256 673fa38a3df080fa423c27106c82dbb06453bdfa9676eb91817fbfaed9fc6c93 342L
tokens: 15046225 prompt tokens so far (planning); budget 110000000 (14%)
approve paper-engine 673fa38a
Send these, one message each, waiting for each reply:
1. approve paper-engine 673fa38a
2. /clear
3. build paper-engine
