- With `"look": "paper"` the Dial, the flight, the landing, Playing in all its states and one full-screen scene (the rose) are drawn by the new design. Menus and messages stay today's.
- One new module, `ui/paper.py`, turns today's requests into paper ones at one place. The controller keeps its rules, controls and timers, and no fast turn or landing is lost.
- Slow drawing (stage, Dial, rose, postmark) is made ahead on its own thread. What is late is drawn simpler; a control never waits.
- Two new facts per show: the kind of recording, and whether it plays from the box's own copy. The hold bar gets the paper form over paper screens.
- Without the switch nothing changes: the new code is not even loaded, and all 8,325 older tests must pass unedited.
release: timemachine/ui/, docs/, tools/, agents/, test/
ungated: none
Validation: 2 agent checks (V1 whole suite, V2 allowed files only), 4 human checks H1-H4 on unit 1 after the merge. dry run: run by the session
    VALIDATION dry-run paper-stage
    verdict: CLEAN
    run: 20261224T035758Z-dry-35decc ended 2026-12-24T04:03:04.251Z
    pin: 8b59f471e5d91ef711747d9bd6d8d95aa6c82e483634e87a1d79aa0a37bfaae4
    code: head 35c53e5ac229 clean false
    counts: AS-EXPECTED 2, HUMAN 4
    not passing: [HUMAN] H1 H1 (the look)
    not passing: [HUMAN] H2 H2 (speed and heat beside the sound, on the jack)
    not passing: [HUMAN] H3 H3 (the same with a Sonos room)
    not passing: [HUMAN] H4 H4 (the way back to today's look)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: none, as the brief asks; the choices are the defaults B1-B12 below
Open: (1) only 3 screens were tried against their pictures so far; the build compares the rest · (2) the command that reads speed, heat and memory for H2 and H3 was not tried on a box
B1 a random favorite also says "Random show" · B2 several bands: the Dial says "All bands" · B3 a tour's next show is a flight without the falling street; one loaded quietly has no flight · B4 the landing waits at most 5 s for its stage, then draws live · B5 a late postmark is left out · B6 Playing stays until the rose is ready · B7 back on Playing, the record and the sign start anew · B8 after a speaker switch the old sign stays up to 1 s · B9 today's times stay: seek 1.5 s, back from the Dial after 30 s, no sound ends a flight after 20 s · B10 no progress line on the rose · B11 "saved" stays on the sign after removing a favorite, until the next load or speaker switch · B12 one log line a minute in the paper look, for H2 and H3
spec sha256 796ec9d6ea222da5dbe291501b6ec8460f588e6cd3de5a0823a40ff2e66eabe8 400L
tokens: 18228159 prompt tokens so far (planning); budget 150000000 (12%)
approve paper-stage 796ec9d6
Send these, one message each, waiting for each reply:
1. approve paper-stage 796ec9d6
2. /clear
3. build paper-stage
