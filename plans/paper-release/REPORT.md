# Report: paper-release

## Built

Every box now shows the Paper Moon look, unless `ui.json` says `"look": "now"`. Before the first picture the program draws one paper date screen as a trial; if that fails, the run comes up in the earlier look. A show you choose has 60 s to start, not 20, and from 15 s on the paper flight says "Still loading". A show that moves to "This box" keeps its song and place. The phone page has fixed paper colors. The docs describe paper as the look, with the earlier one under its own heading, and the README has three pictures.

- Final validation, run `20261225T183929Z-run-83ef6c` on 00d79ba: V1 PASS (9998 tests, none failed or skipped; the new file has 330 in 4.8 s), V2 PASS (only allowed files changed). H1 to H4 are for you on unit 1, after the merge.
- Reviews: code PASS, changed check PASS, tests PASS. Two minor findings, both fixed: a sentence in ARCHITECTURE.md, and two tests that ran in one look only.
- You approved twice: three older tests were missing from the spec's list (`AMENDMENTS.md` 5 and 10).

## Decisions made

AMENDMENTS 1 to 10 hold them, each with its reason; B1 to B11 are as approved. The ones worth knowing:

- The 30 s to find a place on the jack begin before the track is set, so the whole wait is bounded.
- A show that tour mode picks by itself is given up after 60 s without a message, and a late sound of it is not played, as before at 20 s.
- `now` takes `paper_fps` out of the file, so after `now` and `paper` the rate is 30 again.
- In V2 only one method of `TestQuietTour` was freed, not the class, so the rest of it is still compared.
- Drawing and packing faults of the trial are also tested in real starts, not only inside the test process, so all four faults are followed to the earlier look's screen.
- The older speaker fault below was left: a fix is outside the approved spec.

## Open findings

- **Older fault, both looks, shown with simulated players.** Show A plays at song 2, 1:40. You choose B, and while B still loads you change the speaker. B then starts on the new speaker at song 2, 1:40, and counts as playing even if it never made a sound. If A was paused, B stays paused while the screen says it plays. The code before this build is the same (read, not run), but 60 s make it easier to reach. It needs a small build of its own.
- **The place on the jack is proven on a simulated player only.** H4 is the real test. The weakest spot: after a failed switch back to the same show, only one step of 0.25 s keeps the length of the closing song out.
- **The trial's time on the box is not measured.** H1 shows whether it matters.
- **Lapse:** an engineer changed a throwaway file outside the repo with a script, against "Edit and Write only". No file of the repo was changed that way.
- The first five commits name Claude Opus 5.6 as co-author, the other eleven, from fb01e55 on, Claude Sonnet 5.6. Each engineer named the model it said it ran as.

## Brief's list

1. **What a box shows for every `look`.** `"now"`, exactly: the earlier look. `"paper"`, no `look`, no file, or a file that is empty, broken or unreadable: paper. Anything else (`"Now"`, `"now "`, a number, `null`, a list): paper, with one warning in the log that doesn't repeat the value.
2. **When paper cannot start.** (1) The board comes up. (2) The program loads the paper look with its fonts, draws one date screen and packs it for the panel; nothing is shown yet. (3) If any of that fails, the log gets one line, `paper: cannot start, today's look instead:` and the kind of error. (4) The run goes on in the earlier look, with its menu and controls, and is marked healthy, so an update is not undone. (5) `ui.json` is not changed, so the next start tries paper again. A fault that comes only with a later picture is handled as before this build.
3. **What the trial costs on the Mac.** About 0.1 s (96 to 98 ms); the limit in the test is 0.5 s. The first date screen is then drawn faster.
4. **For the owner of unit 2, to send:**
   - After its next update your box has a new look, like a stage cut from paper with a lamp behind it.
   - The knobs and buttons work as before, but the menu is shorter and has a Settings page.
   - If a show takes long to start, the box now waits a full minute and tells you "Still loading".
   - When you move the music from another speaker back to the box, the song goes on where it was.
   - The page on your phone for setting up Wi-Fi has the new colors too.
5. **Commands,** unit 1 only, in the order H1 to H4. What to do at the box, and when it passes, stands with each check in `validation/plan.json`.
   - Log in, on the Mac: `caffeinate -i ssh drayensor@tm1.local`
   - H1, before anything else puts the merged version on the box: `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py now`, then `~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync`, then UPDATE in the menu. Before and after: `cd ~/gizzstream && git log -1 --format=%s`
   - Deploy, once, for H2 to H4: `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
   - H2, memory of unit 2: `sudo cp -n /boot/firmware/config.txt /boot/firmware/config-before-h2.txt && printf '\n[all]\ntotal_mem=1024\n' | sudo tee -a /boot/firmware/config.txt && sync`, Settings > Restart, then `grep MemTotal /proc/meminfo`
   - H2, the night: `sudo -v`, then `nohup sudo bash -c 'for i in $(seq 600); do date "+at %F %H:%M"; journalctl -u timemachine --since=-70s -o cat --no-pager | grep " paper: "; systemctl show -p MainPID timemachine; grep MemAvailable /proc/meminfo; sleep 60; done' > ~/paper-release-night.txt 2>&1 &`, and after three minutes `tail -n 8 ~/paper-release-night.txt`
   - H2, the morning: `grep -c '^at ' ~/paper-release-night.txt`; `grep -o 'MainPID=.*' ~/paper-release-night.txt | sort | uniq -c`; `grep MemAvailable ~/paper-release-night.txt | sort -k2 -n | head -n 5`; `grep 'paper: Ambient' ~/paper-release-night.txt | grep -o '[0-9.]* a second' | sort -n | head -n 5`; `grep ' paper: ' ~/paper-release-night.txt | grep -v ' late, ' | sort | uniq -c`
   - H2, the setting out again, also after a fail: `sudo mv /boot/firmware/config-before-h2.txt /boot/firmware/config.txt && sync`, Settings > Restart, then `grep -c total_mem /boot/firmware/config.txt` must say 0
   - H3 and H4 need no command: they are done at the box, with the phone and with the Office.
   - Back to the earlier look at any time: `cd ~/gizzstream && ~/tm-env/bin/python tools/ui_look.py now`; `paper` in place of `now` takes that back.
   - To `stable`, only when all four have passed and unit 1 has run on it for two days. On the Mac: `cd ~/dev/gizzstream && git fetch origin && git push origin origin/main:stable`. On the box: the Deploy line with `origin/stable` and `"stable"` in place of `origin/main` and `"main"`.
6. **Older tests that changed, old claim -> new claim, and forks taken.** All are in spec 4.8, by line.
   - `test_paper_engine.py`, five tests of the setting and the tool: only "paper" is paper, `paper` writes the key and makes a file -> only "now" is now, `now` writes the key and makes a file, `paper` takes it out and makes none.
   - `test_ui_app.py`, four tests of the settings: a loaded default is `Settings()` -> it is `Settings(look="paper")`.
   - `test_ui_app.py` (two), `test_show_end.py` (two), `test_paper_stage.py`, `test_paper_lists.py`: a silent load is given up at 20 s -> at 60 s.
   - `test_ui_app.py`, two more, not in the first spec: a load that came back with an error is over after 25 s -> after 65 s. `test_this_day.py`, one, also not in it: a quiet load behind a menu is given up after 20 s -> once it is 60 s old.
   - `test_wifi_web.py`: the page's colors equal `ui/theme.py` -> equal the paper look's. `test_ui_menus.py` (three), `test_fix_pack.py`: a switch to the jack is one `seek_to` and `play` -> track, seek, `play`.
   - Rigs only: `SpJack`, `sp_world`, `GdJack`; one menu test asks for the earlier look in its file. **Forks:** three older tests outside the list, changed because they contradicted the 60 s, with your new approval; minor findings, fixed. Not needed: changes to `papermoon/`, paths outside the list, denied calls.
