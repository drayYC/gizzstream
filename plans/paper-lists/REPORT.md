# Report: paper-lists

## Built

With `"look": "paper"` every list, question and message is drawn in the Paper Moon look, over the screen it was opened on, and that screen comes back when it closes. The menu has ten rows and a Settings level. Only "Screen trouble" stays plain. The default is still `now`, and that look is unchanged.

- Validation run `20261224T194229Z-run-2b3ea5`: V1 PASS (9368 tests, none failed or skipped; the new file has 700 in 40.3 s), V2 PASS (only allowed files changed). H1 to H4 are for the owner on unit 1, after the merge.
- The first run said FAIL for V1: four requirements had no test yet, as planned. No test had failed.
- Reviews: code PASS; tests PASS after a second round. The edge tests and their review found eight faults in the paper look, all fixed: names the fonts can't write or that are empty (five), a room called like a row of the box, a job left running, a hall cut inside a word.
- Mac timings, which say nothing about the Pi: menu 2 ms (5 ms the first time), a turn of the knob 2 ms (worst 3.2), opening 26 artists 7 ms, first picture of a message 4 to 7 ms.

## Decisions made

AMENDMENTS 9 to 50 hold them all, each with its reason. The ones you may notice:

- A show of the day without a venue says "Venue not known", not "The tape doesn't say where" as you approved: the longer words are 5 px too wide and were cut in every such row. The design has the short ones for this.
- A 32-letter room on the menu's Speaker line, or network on Info, ends with "…" after a whole word. The Speaker list and the messages show it whole.
- A tape without a rating shows its identifier up to a dot: "Not rated  miller.97065…".
- A message's move starts when it is first seen, so nothing of it is missed.
- A name the fonts can't write, or an empty one, becomes the band's code, "Speaker" or "Your network".
- The build went on after the first V1 result, as it was none of the brief's reasons to stop.

## Open findings

- **tests-1.13, for you to check:** the sample data holds a Wi-Fi name and a hardware address that may be real (`test/ui_samples.py`, `tools/papermoon/samples.py`, picture S12). They were there before this build, which may not change them. If they are real, replace them in a small build of their own.
- **Older fault, both looks:** a show that ends by itself while Tapes is open still counts as playing afterwards. Fixing it changes today's look, so it was left.
- **Older fault, today's look only:** a Sonos room called "BACK", "THIS BOX" or "SEARCH AGAIN" is taken for the box's own row. In both looks, two rooms of one name lead to one speaker.
- **Lapse:** in T1 an engineer made three edits to the new test file with a script, against "Edit and Write only". They were read, tested and kept.
- The code was checked square by square, not with a decoder, as none is installed. H2 is the real test.
- Commits 766cb07, a751b82 and bb78a54 name Claude Sonnet 5.6 as co-author, the others Opus 5.6.

## Brief's list

1. **Requests with data.** Every `Static`, `ListMenu` and `Boot` that is a list, question or message carries `data` (`ListData` or `Said`). Shut down and Collecting need none. In today's look `data` is always None and out of comparison and print. Proof: the older tests pass, both looks are walked side by side, and today's walk loads no paper module.
2. **The two menus.** The order is in `menus.py`: `MAIN` (fifteen rows, today) and `PAPER_MENU` (ten rows and Settings). Month goes one level up, Stop to the screen under it. From Settings, Info, Update, the Wi-Fi question, and a Restart or Shut down that was canceled or refused, the way back is Settings, on the row it left; from Settings itself the menu, on Settings.
3. **Texts the table lacked.** "Back", "Cancel"; on questions "Restart", "Shut down", "Set up", "Remove"; "Keep the current tape", "1 tape", "Only one for this date", "No show on this date"; the stand-ins "Speaker" and "Your network"; "Rolled back" for an update that was undone.
4. **How a list keeps your row.** By what a row stands for (show, room, action), never by its text. If rows come or go around it, the highlight stays without a roll. If the row itself goes, a neighbor is chosen.
5. **When a paper screen can't be drawn.** A list or question: today's picture on the same row, one line in the log, and the next list tries paper again. A message: dropped, and the last picture stays. Shut down and Restart still go dark and still happen.
6. **Changes to `papermoon/`:** none.
7. **Commands,** unit 1 only, in the order H1 to H4. What to do and when it passes stands with each check in `validation/plan.json` and on the pull request.
   - Log in, on the Mac: `caffeinate -i ssh drayensor@tm1.local`
   - Deploy, once, after the merge: `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
   - Back to today's look at any time: `cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py now`
   - To `stable`, only when all four have passed. On the Mac: `cd ~/dev/gizzstream && git fetch origin && git push origin origin/main:stable`. On the box: the Deploy line with `origin/stable` and `"stable"` in place of `origin/main` and `"main"`; it keeps the paper look. If one fails, `stable` stays where it is.
8. **Older tests that changed,** all in `test/test_paper_stage.py`, the five the spec names:
   - `test_r2_every_screen…`: the Loading screen went on as it was; now it is a paper `Screen` counted as "Boot".
   - `test_r1_both_looks_post_the_same_requests`: the same in every field; now but for `data` and the picture of the menu.
   - `test_r12_with_no_sound…`: today's notice; now the paper message. That the old flight's job is canceled is still claimed.
   - `test_r13_no_wifi…`: today's notice; now the paper message, with the flight kept under it.
   - `test_r19_a_save_asked_from_a_menu_is_todays_notice…`: now `…is_the_paper_message…`.
   - **Forks taken.** No reference for the app's own facts, so compared with `papermoon`: S01, S01b, S02, S03, S08, S10b, S11c, S16b, S21b, S21d to S21k, S22a, S22b, S24a, S25e, S25e2, M11 to M13. A text that doesn't fit: the two above. Something else open: B1 to B18 as approved, but B14 as above. A review finds something minor: fixed, but tests-1.13. Not needed: failing older tests, leaks, real time, paths outside the list, denied calls.
