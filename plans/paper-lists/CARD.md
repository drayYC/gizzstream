- With `"look": "paper"` every list, question and message is drawn in the new look; only "Screen trouble" stays plain. The menu has ten rows, and a Settings level holds Visuals, Wi-Fi, Info, Update, Restart and Shut down.
- The Dial, the flight, Playing or the rose is kept under a list or message, so it is back at once. After sleep, "This show didn't load", starting or a band change it comes up new.
- If a paper list or question fails, today's picture of the same rows is shown, with one line in the log. The box can always be used from its menu.
- Shut down and Restart: the moon sets for 2 s, then the light goes. The Wi-Fi code is plain white with exact squares, never dimmed or covered.
- Without the switch nothing changes: the requests carry one new field that stays empty, and the new code is not loaded. New: `ui/paper_lists.py`, `test/test_paper_lists.py`. Up to five tests of `test_paper_stage.py` change, where they said that lists and messages stay today's.
release: timemachine/ui/, docs/, tools/, agents/, test/
ungated: none
Validation: 2 agent checks (V1 whole suite, V2 allowed files only), 4 human checks H1-H4 on unit 1 after the merge. dry run: run by the session
    VALIDATION dry-run paper-lists
    verdict: CLEAN
    run: 20261224T163504Z-dry-3c50ff ended 2026-12-24T16:41:14.195Z
    pin: a40f73e4865211625049537f04afb3dc4f0ffceb3412148989fbd9339414ac93
    code: head 945c3569c65b clean false
    counts: AS-EXPECTED 2, HUMAN 4
    not passing: [HUMAN] H1 H1 (lists)
    not passing: [HUMAN] H2 H2 (Wi-Fi)
    not passing: [HUMAN] H3 H3 (power and update)
    not passing: [HUMAN] H4 H4 (speaker)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: none, as the brief asks; the choices are the defaults B1-B18 below
Open: (1) speed on the Pi is not measured; on the Mac a picture of the longest list takes about 2 ms, and H1 shows the rest · (2) two small spec clarifications were made after the last review round, in the reviewer's own words (AMENDMENTS 8) · (3) Docker is running on the Mac; quit it before the build, as your brief asks
B1 the new field is filled only in the paper look · B2 paper screens do not fade into one another · B3 where section 9 has no second line, today's stays · B4 "This box" always says "Headphone jack" · B5 an update that ends "Rolled back" is a fallen moon · B6 a favorite saved from a list or menu gives a message, not the postmark · B7 the dots of "Looking..." stand still · B8 Restart does not wait for the moon: a quick reboot can cut it half set · B9 the light goes after "Be right back" too · B10 room names are whole up to 32 letters, then "…" after a word · B11 one word wider than its place is cut by the letter · B12 a name the fonts can't write becomes the band's code, "Speaker" or "Your network" · B13 no count yet shows 0 · B14 unknown venue: "On the road" for a favorite, "The tape doesn't say where" for a show of the day · B15 after a failed show or a band change the Dial opens at its date, without a turn · B16 no hold strip over the Wi-Fi code · B17 `papermoon/` is not changed at all; if it must be, the build stops for an amendment · B18 H4 passes when "The show goes on in the Office after the first change and on the jack after the second, and the messages say the right room." (our words; the brief gives none)
spec sha256 bb3253532496ac5e6f299dbb950fd78e8e31c84f03a1dcef73444daae0cd10d1 397L
tokens: 18522863 prompt tokens so far (planning); budget 150000000 (12%)
approve paper-lists bb325353
Send these, one message each, waiting for each reply:
1. approve paper-lists bb325353
2. /clear
3. build paper-lists
