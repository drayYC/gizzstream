# Report: paper-stage

## Built

- With `"look": "paper"` in `ui.json` the Dial, the flight, the landing, Playing in all its states and one full-screen picture (the rose) are drawn in the "Paper Moon" look. Menus, messages, boot, setup and shutdown still look like today. The default stays `now`.
- New: `timemachine/ui/paper.py` and `test/test_paper_stage.py` (343 tests, 38.9 s, limit 60 s). Small changes in `app.py`, `render.py`, `states.py`, `screens.py`, `anim.py`; docs brought up to date.
- Final validation on ef60543: V1 PASS, 8668 tests passed, 8325 of them the older ones, unedited, no network. V2 PASS, only allowed files differ. The brief's two long commands passed on bf5059b (8658 and 30 tests); after it only six small points in the new test file changed.
- Reviews: spec, code and tests PASS. Two faults were found and fixed late: one failing message lost the rest of its round, and a wake without a request could show an old picture after a move had ended in the dark.
- H1 to H4 come after the merge and are recorded on the pull request. Nothing has run on a box yet: speed, heat and sound are known only from the Mac.

## Decisions made

All 78 are in `AMENDMENTS.md`, each with its reason. Those you may notice on the box:
- The landing waits at most 5 s after the sound for its stage, then lands drawn live. A new stage on Playing may keep the old picture for 1 s.
- If the postmark or the rose is not ready, the notice comes without the mark, and Playing stays until the rose is there.
- After a menu over the rose is closed, the rose comes back at once, without the record opening.
- In the paper look the program writes one log line for each minute of moving pictures. Today's look writes none.

## Open findings

- code-1.2 (minor, left): after the slow-scene guard has turned the art off, one rose per show is still made aside (about 8 ms) and never shown. The fix needs a new member on `Controller`, which the approved list of changes does not allow.
- Seen, left: after "Couldn't play" or "No Wi-Fi" the old flight is let go at the next paper screen, not at once. Nothing of it is seen.

## Brief's list

1. **Where the look is chosen.** Only in `App.__init__`: `look: paper` puts `paper.Front` between `_Poster` and the renderer. Proof for today's look: the older tests pass unedited, a test shows that it loads none of `paper`, `push`, `papermoon`, and another that the controller posts the same requests in both looks (V1). V2 shows that nothing else differs.
2. **A Dial post.** Every post is a message in a queue, so none is lost. Another date is one turn. The same date with new facts (venue, heart, count) changes them in place, without a turn. The same date with the same facts is nothing. The four posts of a Select on an empty date are one blink.
3. **The landing.** The controller's `Landing` says that sound is ready. The stage is a job, and the flight looks at each picture whether it is finished, without waiting. If either is late the flight goes on. If the stage failed, or is not there 5 s after the sound, the landing is drawn live. No sound for 20 s ends the flight, as today.
4. **Made ahead,** all on `ui-prebuild`. Mac (M1 Max), median by the wall: stage at 0.45 s of flight, 556 ms (48 ms of work, the rest is its own short sleeps); Dial 1.2 s after Playing starts, 10 ms; rose right after, 8 ms; postmark while YEAR is held, 34 ms; new stage on Playing, 11 ms. No picture took over 33 ms: median 0.7 to 2.5, worst 16. Beside a made-up Python thread that never rests the flight's stage took 22 s and Playing's 8 s, past their limits, so they would be drawn live. H2 decides.
5. **`kind` and `saved`.** All loads pass `App._load_show`: archive, card, late start, tour, picked tape, favorite, random. `kind` is the tape's own, else from `showdata.classify`; `saved` is true when the source is the card. A speaker switch keeps `kind` and sets `saved` by the new source. A favorite removed while it plays keeps "saved" until the next load or switch. The Dial and the flight have neither.
6. **Changes to `papermoon/`:** none.
7. **Commands,** unit 1 only, in the order H1 to H4. What to do and when it passes stands with each check in `validation/plan.json` and on the pull request.
   - Log in, on the Mac: `caffeinate -i ssh drayensor@tm1.local`
   - Deploy, once, after the merge: `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
   - Watch, H2 and H3 (`sudo` before `journalctl` if no `paper:` line comes after two minutes of motion): `while sleep 60; do journalctl -u timemachine --since=-70s -o cat --no-pager | grep ' paper: ' | tail -n 1; vcgencmd measure_temp; grep VmRSS /proc/$(systemctl show -p MainPID --value timemachine)/status; done`
   - If speed or heat misses: `cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py paper --fps 20`, and note both sets of numbers.
   - H4: `cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py now`, then the same with `paper`.
   - To `stable`, only when all four have passed. On the Mac: `cd ~/dev/gizzstream && git fetch origin && git push origin origin/main:stable`. On the box: the Deploy line with `origin/stable` and `"stable"` in place of `origin/main` and `"main"`; it keeps the paper look. If one fails, `stable` stays where it is.
8. **Forks taken.**
   - A picture differs from its reference: S25b, the test had not listed the band's display name. All 15 Dial and 17 Playing states now equal their references.
   - A state needs facts the app does not have: none had to be compared with `papermoon`'s own drawing. S04b2 (in mid-roll) and S15 (range of years) are left out, as the controller cannot make them.
   - `papermoon/` seems to need a change: the far town's lit windows jumped in at the hand-over; `ui/paper.py` now lays them in from outside.
   - A fact in the brief is wrong: eight are corrected in spec section 3, and three more in AMENDMENTS 29, 44 and 52.
   - Brief, code and text disagree, or today's rules and `hands.py`: today's times stay (a seek shows 1.5 s, a song's name follows the controller).
   - Work made ahead is late: what is ready is drawn, and no control waits; a test holds the builder still and tries each one.
   - A review finds something minor: nine code and test points, eight fixed, one left (above).
   - Something else is open: B1 to B12 of spec section 8, as approved, and AMENDMENTS 29 to 78. Not needed: the forks for failing older tests, leaking tests, real time, slow drawing, paths outside the list, and denied calls.
