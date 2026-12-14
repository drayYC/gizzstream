# Amendments and decisions: updater

Implementation decisions made while writing `spec.md`, each with its reason. Later entries continue the numbering.

- **D-1** The updater reads the options file itself and does not import `config`. Reason: importing `config` loads third-party packages (`psutil`, `pkg_resources`) and its `load_options` runs `sudo` LED commands, and recovery must work with a broken package.
- **D-2** "Half done" is a journal file and "running now" is a `flock`, kept apart. Reason: one file cannot tell a live update from a dead one, and the kernel frees a `flock` when its process dies.
- **D-3** The journal is written after the fetch, just before the checkout. Reason: nothing on the box changes before that, so a cut during the download needs no recovery.
- **D-4** Going back is `git read-tree <to>` then `git checkout -f --detach <from>`. Reason: tested on every half-done state; a plain forced checkout leaves the new version's files behind, and they block the next update.
- **D-5** Refuse if any path the new version adds already exists, checked before the checkout, as well as using `--no-overwrite-ignore`. Reason: going back deletes added files, so none of them may be the user's; by default git overwrites ignored files without a word.
- **D-6** Refuse if `.git/index.lock` exists and there is no journal. Reason: someone may be using git, and deleting their lock could damage the repository.
- **D-7** Use `refs/heads/<branch>` everywhere, and fetch with `--no-tags --refmap=`. Reason: a short name matches other branches, and moving no local ref means no ref lock can be left behind.
- **D-8** Going back runs pip with `--no-build-isolation`; going forward uses the ruling's plain command. Reason: the plain command always downloads build tools, so it cannot work offline.
- **D-9** Recovery has 240 s in total and the unit gets `TimeoutStartSec=300`. Reason: a pre-start time-out fails the start despite the `-` prefix, and `Restart=on-failure` would then loop.
- **D-10** Recovery stops after three failed tries. Only failures count, not cuts. Reason: without a stop, every start could be slowed by minutes for ever.
- **D-11** Recovery leaves the files alone if `HEAD` is neither the old nor the new commit. Reason: it must not undo a repair made by hand.
- **D-12** Stay-up compares `ActiveState`, `NRestarts` and `MainPID`, and does not read the mark again. Reason: changing artist rewrites the mark but keeps the process, so only systemd's numbers show a real crash.
- **D-13** The 180 s counts from when the restart command returns. Reason: stopping the old program can itself take up to 90 s.
- **D-14** The `rolled-back` notice is its own file, written after the restart in a rollback. Reason: the failing version, still restarting, could otherwise show and delete it.
- **D-15** The screen ignores an earlier final record until the record changes, instead of adding a run number to `update.json`. Reason: it keeps the brief's five fields, and the box's clock may jump at start, so times are not compared.
- **D-16** The screen gives up after 30 s with no new record. Reason: `--no-block` reports success even if the unit then fails to start.
- **D-17** `--apply` exits 0 only for `up_to_date` and `done`, and writes nothing if the lock is held. Reason: `systemctl status` then shows a failure plainly, and a second run cannot overwrite the first one's progress.
- **D-18** `Update failed` is drawn on two lines. Reason: it is 167 px wide and the screen has 160.
- **D-19** Git failures are logged by command and exit code, without git's text. Reason: a project lesson (`agents/MEMORY.md`): network error text can hold a token in an address. Pip's output does go to the journal, because a failed build cannot be understood without it.
- **D-20** The main-loop guard is its own small function in `livemusic.py`, used only outside debug mode. Reason: `event_loop` is too large to lift into a test.
- **D-21** Failed checkout and failed restart also lead to a rollback. Reason: the brief names fetch, pip and the health wait; the same answer is the only safe one for these two.
- **D-22** Tests use one new file with their own helpers, and real git. Reason: the safety claims are about what git really does, and the brief declares one test file.
- **D-23** Docs also change at the lines the memo's fact check found, and `agents/IMPLEMENTATION.md` gets an entry. Reason: the owner asked for the extra stale lines; the change log is this project's habit.

Decided while writing the validation plan (`validation/`):

- **D-24** (V1) The check fails on any failure or skip anywhere in `test/`, not only in `test_updater.py`. Reason: the same rule as the `ui-input` build, and today's suite has no skip.
- **D-25** (V1) pytest's own limit is 150 s and the check's `timeout_s` is 170. Reason: Close allows the whole validation run 180 s, so the check must end before that. Two runs of today's suite took 52.9 s and 22.1 s on a busy Mac; 1.5 times the slower is 79 s.
- **D-26** (tests) The new tests should add no more than about 60 s to the suite. Reason: D-25 leaves about 95 s above the slower run. Measured here, one full git scenario (remote, two clones, check, fetch, checkout, going back) is 20 git commands and takes about 0.6 s. Build the repositories once and copy the folder for each test; use fakes where git's real behaviour is not the point.
- **D-27** (V1) pytest runs with `GIT_ALLOW_PROTOCOL=file`, so git started by a test refuses every remote that is not a local folder. Reason: the network guard sees only the pytest process, not the git programs it starts. For test writers: a real git command given an `https` address fails at once, with a text that does not repeat the address, so a test about git's error text needs a fake git or a local path.
- **D-28** (V1) The check stops with "cannot evaluate" if git is missing from `PATH` or does not run. Reason: otherwise every git test fails one by one and hides the cause.
- **D-29** (H5, H1) `Restarting...` need not be seen. Reason: the screen reads the state once a second, and the restart stops the program at once (it handles no stop signal), so the word may never be drawn.
- **D-30** (H5) The cut-off commands may be sent from `Restarting...` until about 30 s after the normal screen is back. Reason: the update is not confirmed before then, so any moment in that time tests the same recovery, and D-29 makes the word alone a poor cue. Sent too early or too late, the check is set up again and not failed.
- **D-31** (H3) The owner allows 5 minutes. Reason: the brief's "about 3 minutes" is the 180 s wait alone; the second restart and loading the show lists come on top.
- **D-32** (H1) If H1 fails, H2 and H3 are not done. Reason: H2 needs a box that is up to date, and H3's branch starts from H1's.
- **D-33** (H5, H1 to H4) The checks name no command and point to `REPORT.md`. It must therefore give, for each step: deploy; make each throwaway branch; point the box at it; the two cut-off commands as one line; read the version and `update.json`; set H5 up again after a mistimed try (a new commit on the branch if the update was already `done`); turn Wi-Fi off and on; what to copy after a fail; the way back to `main`; the clean-up.

Decided while settling the plan review (`review-findings.md`):

- **D-34** (finding 1, S2) The default `run` is a small `run_command` that ends the command's whole process group at the limit, in place of `subprocess.run`. Reason: tried with real processes, `subprocess.run` leaves git's network helper and any grandchild running, and they could write while going back starts.
- **D-35** (finding 1, S2) A command that may not be signalled (`sudo`) is not waited for: it counts as timed out at once. Reason: `subprocess.run` would wait until it ends by itself and then raise `PermissionError`; systemd does the restart either way.
- **D-36** (finding 1, S2, S11) Limits: fetch 120 s; pip in `--apply` 600 s, forward and back; pip in `--recover` stays 180 s of 240 s. Reason: check and fetch must fit the screen's 200 s; nothing limits the forward pip, because the unit has no start limit; recovery must end before systemd's 300 s. 600 s is a judgement, not measured on a Pi.
- **D-37** (finding 1, S4) The fetch gets `--no-auto-maintenance`. Reason: git can otherwise start a clean-up job that detaches from the process group.
- **D-38** (finding 2, S6, S4 step 2) When going back fails, the updater writes `failed`, releases the lock, then restarts with `--no-block`, and writes nothing more. Reason: the `--recover` of that start can then repair the box at once, and only the holder of the lock ever writes. A waiting restart would last as long as that recovery.
- **D-39** (finding 3, section 2, H5, H1) Only the wording changes: `Restarting...` may not show, and that is no fail. The optional 2 s pause is rejected. Reason: the normal screen would gain nothing but a word, and every update would get longer.
- **D-40** (finding 4, S9, S4 step 2) A journal that cannot be read is treated as a hand repair: no file changed, `failed`, journal removed, exit 0, and no restart from `--apply`. Reason: it names no version to go back to. Keeping it would block every later update. Shown to the owner as B7.
- **D-41** (finding 5, S2) The restart command's limit is 120 s, and running over it counts as a failed restart. Reason: stopping the old program can take 90 s; the pre-start step ends at once in a live update.
- **D-42** (finding 6, S18) `MENU_ACTIVE` is true while the Stop hold's update runs. Afterwards the date, show number and knobs go back, and `MENU_ACTIVE` gets its earlier value. Reason: tried with the real `button_handler` and `twist_knob`, five presses fired together without this and none with it. A waiting Month press may already have set the flag, so a plain `False` would be wrong. Shown to the owner as B6.
- **D-43** (finding 7, S16) `show_update_status` breaks `Update failed` into two lines; `follow_update` passes the plain text. Reason: the line break belongs to the one function that knows the screen.
- **D-44** (finding 8, S4) No command inherits the lock, and `lock` tests it with a child that outlives a killed holder. Reason: tried here, an inherited descriptor keeps the lock held.
- **D-45** (finding 9, PLAN) T3 and T4 become four tasks, T3 to T6, and the later ones are renumbered up to T13. Reason: each was too much for one dispatch.
- **D-46** (finding 10, PLAN) In T3 to T8, a suite over 110 s stops the engineer until the tests are cheaper. V1's limits stay. Reason: 110 s leaves 40 s for a slower machine, and Close's 180 s leaves no room for a higher limit.
- **D-47** (finding 11, section 8) No change in behaviour: a failed fetch still restarts, as ruled. The choice is on the approval card as B5. Reason: only the owner can change a ruling.
- **D-48** (finding 12, section 10) The risk is card risk 4, and `import_is_light` also runs `--recover` in a clone with no other module of the package. Reason: splitting recovery into its own file would add a second part to keep in step; the test is cheap and proves that only `updater.py` itself matters.
- **D-49** (V1) The new key `time_limit_ends_children` makes 58 keys. The spec table, the check's list, the planted pass and the plan's title changed together, and the plan was pinned again.

Decided while applying the owner's ruling at the approval card (the last quote in `MEMO.md`):

- **D-50** (S4, S6, section 8; replaces D-47) A failed fetch writes `failed`, shows `Update failed`, does not restart and leaves no notice; the music resumes as for any `failed`. B5 stays in the table, marked as decided. Reason: the owner's ruling; nothing has been checked out yet. B5 keeps its row so that the other numbers do not move.
- **D-51** (S6) Any other failure or unexpected error after `available` and before the journal is written ends the same way. Reason: nothing on the box has moved there either.
- **D-52** (S6, S8; replaces D-21 for the checkout) A failed checkout is undone (restore, flush, remove the journal), then writes `failed`, with no restart and no notice. If the restore fails, D-38 applies as before. A failed restart still leads to a rollback, as D-21 says. Reason: the ruling keeps going back with a restart for failures after the checkout, and the program still running is the old version with its files back.
- **D-53** (S6, section 10) Checked by reading the code: not restarting after an undone checkout is safe. The running program loads its modules at start; the only imports inside functions that name this package are in `ui/viz.py` and `main.py`, and they find the restored files. The data files it opens later (silence tracks, `set_breaks.csv`) are exposed in the same way during every update. What remains is a program that starts in that moment, by a crash or a change of artist; it is listed as a risk.
- **D-54** (S6) After a failed checkout the journal is removed before `failed` is written. Reason: a cut in between then leaves complete old files and an old `downloading` record, the same as a cut during the fetch, which S15 already handles.
- **D-55** (S17) If the screen gave up after 200 s and a slow checkout then fails, the music stays paused until Play/Pause. Reason: memo 6 fixes "stays paused" for 200 s, and the screen that would resume it has gone.
- **D-56** (section 6, PLAN, V1) `rollback_on_fetch` becomes `fetch_fails` and `rollback_on_checkout` becomes `checkout_fails`, both still under S6 and in T4. There are still 58 keys, so the plan's title does not change. No H check changes: none makes a fetch or a checkout fail. Reason: neither is a rollback any more.

Decided during the build:

- **D-57** (S15, D-16) The 30 s rule applies only when the record read at the start was final, missing or unreadable. A record that was not final counts as a running update and is followed for up to 200 s. Reason: S15 calls only a final record "old". With a slow pip, pressing Update code a second time would otherwise show `Update failed` and resume the music while the update is still running. Cost: if an update was cut off and the unit then also fails to start without `systemctl` saying so, the screen shows `Updating...` for 200 s in place of `Update failed` after 30 s.
