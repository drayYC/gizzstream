# Report: fix-pack-2

## Built

The six faults are fixed, with your three points. Code changed only in `timemachine/ui/app.py` and `states.py`. A is the show on the screen, B the one chosen next.

- Validation, run `20261228T230640Z-run-f00e6c` on 137930e: V1 PASS (10877 tests, none failed or skipped; the new file has 744 in 1.7 s), V2 PASS (only allowed files changed). H1 is for you on unit 1, after the merge.
- Review of code and tests: round 1 found one serious fault and one wrong comment, both fixed; round 2 PASS, with one minor finding left open.
- Not proven here: the tests use stand-ins for mpv and Sonos. H1 checks the real ones, but it does not press Play after its Stop.

## Decisions made

D1 to D16 are as approved. D-673 to D-687 in `AMENDMENTS.md` were made while building. The ones worth knowing:

- **Chosen without you (D-687).** You choose B, then a third show C while B is on its way, and C fails. A is then stopped and one Play loads it, because B may already be in the player and the box cannot tell. So A also stops in the rare case where neither ever got there.
- **A load that fails inside the player stops A at once (D-686).** Found in the review: else a speaker change started A again and the 60 s limit cut it off later.
- **Play/Pause also loads A again from the tape list and Info (D-678)**, after a cancelled load only. Otherwise both act as before.
- **The change-log entry stands second, not on top (D-683).** Two older tests want the box-memory entry to be the newest, and your table keeps older tests.
- The 60 s on Playing, Paused and the art are a net only (D-676): no control leads there any more with B still loading.
- Trying the same show again while its first try is on its way counts as having lost A (D-675). An "offline" goes with a change to the jack, whatever screen is up (D-673). An open tape list is drawn again at every end, and one opened on an ended show has no mark (D-681, D-682). `docs/UI.md` has one new part, "While a show loads" (D-684).
- What the tests cover and why some combinations do not exist: D-674, D-677, D-679, D-680, D-685.

## Open findings

- **code-2.1, minor, Sonos only.** A plays in a room, you choose B and then C, the room does not take the box's stop, and both loads fail. The room can play on while the screen shows nothing playing, until you press Play. Left open: after a failed load `sonos.py` sends no stop to the room, and that file is outside this build. One sentence in `docs/ARCHITECTURE.md` does not name this case.
- **Seen by reading, not tested, older than this build.** If B fails while C is already in Travel, the screen can say "didn't load" for C. If C's sound then comes, it still goes to Playing.
- **Test order, not from this build.** `test_ui_screens.py` has one test that fails when it runs right after `test_ui_polish.py`, on 4cac4de too. Two r30 tests of `test_paper_lists.py` failed once in an unusual order and passed in every full run; I did not find out why.
- **Lapse:** one engineer ran one shell command with a heredoc that wrote no file, against "Edit and Write only".

## Brief's list

1. **The six faults.** All tests are in `test/test_fix_pack_2.py`, named by requirement.
   - False "offline": it came 3 s after a change to This box -> it waits for the first sound. `test_r1_*` to `test_r3_*`.
   - A load that nothing ends: A showed as playing while B loaded without end -> A loads again from its first song, B is dropped. `test_r4_*` to `test_r6_*`, `test_r18_*`, `test_r19_*`.
   - Stop or Pause on the Dial while B loads: B showed as playing, in silence -> Stop cancels B, Play/Pause does nothing. `test_r7_*` to `test_r9_*`; Play after a cancel: `test_r17_*`.
   - A speaker change after that Stop started B -> silent. `test_r10_*`.
   - The FLAC badge stayed that of the old speaker -> it follows the new one. `test_r11_*`.
   - A show that ended under the Dial, tapes or a notice still counted as playing -> marked ended, one Play starts it again. `test_r12_*`; tour mode as before: `test_r13_*`.
2. **What ends the wait.** The first sound, 60 s after the change, another show, or another speaker change. A Pause, skip or seek does not. Meanwhile both looks show the show as playing, with the time standing still and no "offline".
3. **Every way to leave a load, and what it does to A.** "Lost" means: A is stopped, Play loads it again from its first song, skips do nothing until a show plays, a speaker change stays silent.
   - Stop on the Dial, in Travel, on Playing or Paused: A lost. If B failed before the player, Stop on the Dial, Playing or Paused only stops A, and Play resumes it.
   - 60 s on the Dial; Stop, Month or a date knob on "didn't load": A lost if B may have reached the player, else A plays on.
   - A knob in Travel: the Dial comes, B goes on loading, A unchanged until B sounds.
   - A chosen again: A loads through Travel, the same tape; if B failed before the player, A just plays on.
   - Another show C chosen: B is dropped. C plays, or if C fails, A is lost.
   - B fails inside the player: A lost at once.
   - A speaker change: B goes along and goes on loading.
   - Tour mode's own load given up: the ended show stays ended; one Play loads it again if the load may have reached the player.
4. **Older tests that changed, and forks.** The four you named, no others:
   - `test_paper_release.py`, now `test_r10_select_on_the_show_playing_loads_it_again_with_its_own_60_s`: B loads without a limit -> A loads again, B dropped, 60 s run.
   - `test_box_memory.py`, now `test_r11_after_a_speaker_change_stop_cancels_a_silent_load_and_play_pause_sends_nothing`: Stop and Pause are sent, B goes on -> Stop cancels B, Play/Pause sends nothing.
   - `test_show_end.py`, now `test_a_failing_command_leaves_a_silent_late_load_which_still_counts_once`: a Pause settles the late load -> it stays late, counted once.
   - `test_show_end.py`, now `test_the_end_under_the_dial_with_tour_off_is_marked_and_play_once_restarts_the_show`: not marked, Play twice -> marked, Play once.
   - **Forks taken:** an older test failed on the place of the change-log entry, so the entry moved. A minor review finding outside the paths went here. No call was denied.
5. **Commands for H1,** unit 1 only. What to do at the box stands in `validation/plan.json`.
   - On the Mac: `ssh tm1`
   - On the box: `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync`
   - Then Settings > Restart at the box, never pull the power.
