- With `"look": "paper"` the full-screen art shows all sixteen scenes, chosen by the song, the show and the time in the song. A new song, or three more minutes of the same one, brings the next scene from the middle of the screen; until it is made, the present one stays.
- Scenes are made ahead in the background, one at a time, behind whatever a control needs. A scene that has already begun is finished first; your design guesses at most about 1.4 s on the box.
- A scene that is too slow is left out until the next start; at the third the art goes off. A scene that cannot be made is passed over for that show only.
- `ui.json` takes old and new scene names in both looks, and `"art": false` keeps Band art away. `art_pack.py sheet` draws the paper look, and today's with `--look now`.
- Today's look keeps its pictures, scenes and steps. New: `ui/paper_art.py`, `test/test_paper_scenes.py`, `test/test_paper_scenes_long.py`. `papermoon/` is not changed. Six older tests, and the helpers they share, may change.
release: timemachine/ui/, tools/, docs/, agents/, test/
ungated: none
Validation: 2 agent checks (V1 whole suite, V2 allowed files only), 4 human checks H1-H4 on unit 1 after the merge. dry run: run by the session
    VALIDATION dry-run paper-scenes
    verdict: CLEAN
    run: 20261224T211214Z-dry-705f63 ended 2026-12-24T21:19:44.996Z
    pin: 79320eb3e0ddcd1088705e58bad0cce9eae0bed77bb948be031a247140005d10
    code: head e8965d5ae5a5 clean false
    counts: AS-EXPECTED 2, HUMAN 4
    not passing: [HUMAN] H1 H1 (speed)
    not passing: [HUMAN] H2 H2 (your art)
    not passing: [HUMAN] H3 H3 (Gizz colors)
    not passing: [HUMAN] H4 H4 (a night)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: none, as the brief asks; the choices are the defaults B1-B13 below. Look closely at B1, B4, B5, B8 and B10
Open: (1) B1 goes beyond your brief: it says no other older test changes, but ruling 12 makes two tests of today's sheet impossible as they are called · (2) speed on the box is not measured; H1 shows it before `stable` moves · (3) one small gap found in the last review, how the drive gets its stops, is settled in AMENDMENTS 1
B1 `sheet` draws paper by default, so two tests in `test_art_packs.py` get `--look now` in their call; what they check stays word for word · B2 the memory test of 2,000 pictures a scene is a second new test file (about 45 s) · B3 a show's order is dealt once and kept, even if a later venue brings snow · B4 a slow scene stays on until the next one is made · B5 if every scene of your own list is out or failed, the band's normal list goes on · B6 after a seek, the next scene comes at the next 3-minute mark that is played through · B7 coming back from a menu shows the scene that was on, also after a song change · B8 a new song's name rises at once, even if its scene comes later · B9 with the art closed, a changed choice waits 1.2 s before it is made · B10 the venue is known per date: on a date two bands share, only the first band's drive has it · B11 your cue words without a-z or a digit are ignored in the paper look · B12 a drive already made does not change; a late venue is on the next one · B13 today's own choice of scene goes on unseen in the paper look, so both looks send the same requests
spec sha256 dafe6b1a32c8952f8b349fd92b493f8d23ce36291d20eac0e9ee1e3f3e5c6ed7 386L
tokens: 17913762 prompt tokens so far (planning); budget 150000000 (12%)
approve paper-scenes dafe6b1a
Send these, one message each, waiting for each reply:
1. approve paper-scenes dafe6b1a
2. /clear
3. build paper-scenes
