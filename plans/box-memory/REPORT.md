# Report: box-memory

## Built

The program now limits the C library's memory pools to two before anything else loads, and mpv's stream cache on the box's own output to 64 MiB ahead and 16 MiB behind. When a show that "didn't load" makes sound after all, the message goes and Playing comes, in both looks. When you change the speaker while a show loads, that show starts on the new speaker at its first song, and the earlier show's place is never used for it.

- Validation, run `20261226T174032Z-run-13ac39` on 1e23c4c: V1 PASS (10133 tests, none failed or skipped; the new file has 135 in 1.3 s), V2 PASS (only allowed files changed). H1 and H2 are for you on unit 1, after the merge.
- Reviews of code and tests: two rounds, both PASS. Three findings: one fixed, two open (below).
- Not proven here: the tests use stand-ins for mpv, Sonos and the C library. That the gift box now has memory enough is what H2 shows.

## Decisions made

D1 to D7 are as approved; `AMENDMENTS.md` 1 to 6 hold the rest. The ones worth knowing:

- Every play gets a number and replaces all earlier ones, so a retry's first try can no longer show as Playing. Choosing the loading show again counts as a retry.
- If you turn a date knob on "This show didn't load", the show is given up at once, as today. Late sound then changes nothing, unless its report was already waiting.
- After a speaker change, Stop, Pause or a seek no longer shows a silent show as playing. This was found in the review and reproduced. Without a speaker change it stays as before, because an older test holds it and your fork table keeps older tests.
- While the new show is still silent, the earlier one stays on the screen, without the new one's "saved" badge.
- One stray space in a test was put back after the last review; the validation ran after that.

## Open findings

- **code-2.1, rare, both looks.** You change the speaker to This box while a show loads silently, press Pause on the Dial, turn back to the earlier show's date and press Select. The box is then on the earlier show, paused, with the new one still loading, and the 60 s limit does not run on that screen. If you also press Stop there, skips do nothing until you choose another show. Left open: the fix would also give up loads on Playing and Paused, where none is given up today (D4). It needs a small build.
- **code-1.2, the part without a speaker change.** A show plays, another one loads silently, and you press Stop on the Dial: the screen has the new show as playing, in silence. Older than this build. A fix changes the claim of `test_a_failing_command_after_a_late_load_still_counts_once` in `test_show_end.py`; I recommend doing it together with code-2.1.
- **code-1.1, minor.** If the new show starts in the same moment in which you pick the speaker, its FLAC badge stays that of the old speaker. An ordinary speaker change does the same today.
- **After a Stop on a silent show, another speaker change starts it.** It follows ruling 3, but you had pressed Stop. From reading the code, not tested.
- **Lapse:** one engineer ran two small scripts in the shell that changed no file, against "Edit and Write only".

## Brief's list

1. **Where the limit is set.** `timemachine/main.py`, first statement after its docstring: it imports `timemachine/memory.py`, which needs only `ctypes` and `os`, and calls `limit_pools()`. `config`, `GD`, numpy and mpv are not loaded yet; a test shows it in a fresh process. It holds for every UI.
2. **What the log says.** One line, `memory pools:` and then: `limited to 2`; `left as the environment sets them`; `not limited: no mallopt here` (macOS); `not limited: refused`; `not limited: <error type>`. If mpv refuses a cache size: `stream cache: <name> not set: <error type>`, once per size.
3. **When sound comes late.** Earlier look: at 60 s "COULDN'T PLAY" with the date; sound comes; the landing runs; Playing. Paper: at 60 s "This show didn't load" covers the screen; sound comes; the message is taken off, the landing runs on the stage without the flight before it; Playing. In both, every control works from then on, and the art opens after its usual time. A show that tour mode started plays to its end and the next one follows.
4. **Each speaker change in the tests.** A is the earlier show, B the one that loads. The same to a room and to This box.
   - B in the player, A playing, paused or absent: B starts at track 1, 0:00, playing. The screen keeps A until B has sound, then shows B with its own list and the new speaker.
   - B never has sound: given up 60 s after the load began, not after the change.
   - B failed before it reached the player: A moves with its track, place and play state. No A: nothing plays. If you had pressed Stop, A moves silent, as today.
   - B cancelled after it reached the player: B moves silent, at 0:00; the screen keeps A.
   - Two changes in a row: B starts at track 1 again. B replaced during the change: never shown.
   - The change fails: "Couldn't switch", nothing saved. B in the player starts again at 0:00 on the old speaker; else A plays on at its place.
5. **Commands,** unit 1 only. What to do at the box stands with each check in `validation/plan.json`. If H1 of `paper-release` is not done yet, do it first: it needs a box with the older version.
   - Log in, on the Mac: `caffeinate -i ssh drayensor@tm1.local`
   - H1, deploy: `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
   - H2, memory of the gift box: `sudo cp -n /boot/firmware/config.txt /boot/firmware/config-before-h2.txt && printf '\n[all]\ntotal_mem=1024\n' | sudo tee -a /boot/firmware/config.txt && sync`, Settings > Restart, then `grep MemTotal /proc/meminfo` and `sudo journalctl -u timemachine -b -o cat --no-pager | grep 'memory pools' | tail -n 1`, which must end in `limited to 2`
   - H2, the night, the morning and the setting out again: the three lines of `plans/paper-release/REPORT.md`, unchanged.
6. **Older tests that changed, and forks.** All in `test_paper_release.py`.
   - `test_r9_a_chosen_show_has_60_s_and_sound_after_the_message_still_plays` and `test_r9_through_the_app_sound_that_is_59_or_61_s_late_still_plays`: sound at 61 s leaves the message up -> it brings Playing and the message is gone.
   - `test_r19_no_file_of_the_program_the_services_or_the_docs_names_the_malloc_setting`: no file names it -> only `timemachine/memory.py` does. On the approval card, as ruling 1 asks for it.
   - **Forks taken:** an older test failed on the first form of the code-1.2 fix, so the code was changed, not the test. Not needed: paths outside the list, denied calls, repeats of real-time tests.
