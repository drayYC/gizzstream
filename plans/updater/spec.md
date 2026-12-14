---
brief: plans/updater/BRIEF.md
briefSha256: 95c8e9aba9ff6c85b2601530649c3f4491bb05ccfdf24e544140d603ce82fcf8
validationSha256: 4e74031ef01629fd96e626fc6d3e659177d70fef8933eba71e5b49b1ec1dfd47
---
# Spec: updater

size: standard
build-type: feature
release: timemachine/updater.py
release: timemachine/livemusic.py
release: timemachine/config.py
release: timemachine/bin/trixie/
release: setup.py
release: docs/
release: agents/IMPLEMENTATION.md
release: test/
Ungated: none
test-file: test/test_updater.py

<CRITICAL ATTRIBUTION="DO NOT COMPACT/OPTIMIZE/SUMMARIZE/REPHRASE, PASS AS-IS">

**TLDR**
- A new module, `timemachine/updater.py` (standard library only), moves the box to the tip of the remote branch `stable`, restarts the program, and goes back by itself if the new version does not start and stay up.
- `gizzstream-update` has three modes: `--check`, `--apply` (run by the new oneshot unit) and `--recover` (run by `timemachine.service` before every start, to finish going back after a power cut).
- What says "an update is half done" is a small file, the **journal**, written just before the files change and removed only when the update is confirmed or undone. What says "an update is running now" is a kernel lock that a dead process cannot leave behind.
- The classic menu's Update code and the Stop hold start the unit and show its progress. A main-loop error now restarts the program.
- Owner decisions are in `MEMO.md` (all six as recommended, with the owner's amendment to 3, and the later ruling on a failed download, which replaces that part of ruling 2). They are not reopened here. Implementation details are in `AMENDMENTS.md` (D-1 onward). Points for the approval card are in sections 8 and 10.

"Ruling n" is the brief's; "memo n" is the memo's. `release: docs/` is the folder because a release path cannot contain a space. Only the five docs files named in S26 may change.

## 1. Delta

**Added**
- `timemachine/updater.py`: S1 to S18.
- `timemachine/bin/trixie/gizzstream-update.service`: S22.
- `test/test_updater.py`: section 6.

**Modified**
- `timemachine/livemusic.py` (S16 to S21): the import on line 36 gains `updater`; `stop_button_longpress`; the `except KeyError` block and `key_error_count` in `event_loop`; the `Update code` branch and the `finally` of `run_month_menu`; `main()`; three small new functions, `show_update_status`, `run_update_screen` and `run_event_loop`.
- `timemachine/config.py`: one line in `default_options` (S1).
- `timemachine/bin/trixie/timemachine.service`: two lines and their comments (S23).
- `timemachine/bin/trixie/install_service.sh`: installs both units (S24).
- `setup.py`: one `console_scripts` entry (S25).
- `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `docs/CODEMAP.md`, `docs/ASSUMPTIONS.md`, `docs/Trixie Setup.md`, `agents/IMPLEMENTATION.md` (S26).

**Removed**
- The 25 s wait and the "Code is up to Date" text in the Stop hold, and both calls of `sudo service update start`.

## 2. Files, states and contracts

Files in `~/.gizzstream/` (created when missing):

| File | Written by | Meaning |
|---|---|---|
| `update.json` | `--apply`, `--recover` | progress: `state`, `from`, `to`, `time`, `message` |
| `healthy` | the program, just before its main loop | the running commit, or `unknown` |
| `update.lock` | whoever runs an update or a recovery | held with `flock`; the file stays, the lock ends with the process |
| `update-in-progress.json` | the updater | the journal: `from`, `to`, `pip` (true once pip was started), `failures` (failed recoveries) |
| `rolled-back` | the updater or `--recover` | one-time notice; the program shows it once and deletes it |

- `from` and `to` are full commit ids, or null when not known. `time` is UTC ISO 8601 with microseconds. `message` is one plain sentence. It names the step and an exit code or `timed out`, never git's own error text or the remote's address.
- `update.json` and the journal are written to a temp file in the same folder, flushed to disk (`fsync`), then renamed with `os.replace`. The folder is flushed after the journal is written or removed.

States and the classic screen's text:

| State | Final | Text | When |
|---|---|---|---|
| `checking` | no | `Checking...` | start of `--apply` |
| `available` | no | `Updating...` | the tip differs from the box |
| `downloading` | no | `Updating...` | fetch, then the files change |
| `installing` | no | `Updating...` | pip runs |
| `restarting` | no | `Restarting...` | from just before the restart until the update is confirmed; often not seen, see below |
| `up_to_date` | yes | `Up to date` | nothing to do |
| `offline` | yes | `No network` | GitHub could not be reached |
| `failed` | yes | `Update failed` | refused, the branch does not exist, the fetch or the checkout failed (S6), or going back failed too |
| `rolled_back` | yes | `Rolled back` | the old version is back |
| `done` | yes | none | confirmed; the program that showed the status is gone by then |

**`Restarting...` may never be drawn.** The screen reads the state once a second, and the restart ends the program that shows it. So the text appears only if a read falls in that short moment. Not seeing it is never a fault, in the tests or in an owner check. `Update failed` is drawn on two lines (S16). At the normal font it is 167 px wide and the screen has 160.

```python
# timemachine/updater.py
Result = namedtuple("Result", "state local remote message")     # state: up_to_date, available, offline, failed

def run_command(args, timeout, **popen) -> CompletedProcess: ...  # like subprocess.run, but the limit ends the whole process group (S2)

class Updater:
    def __init__(self, repo=None, data_dir=None, options_path=None, pip=None,
                 run=run_command, clock=time.monotonic, sleep=time.sleep,
                 health_wait=180, stay_up=30): ...              # None means the real path
    def check(self) -> Result: ...                              # writes nothing
    def apply(self) -> int: ...                                 # exit code; 0 only for up_to_date and done
    def recover(self) -> int: ...                               # exit code; 0 when there is nothing to do

def record_health(repo=None, data_dir=None) -> str: ...         # never raises
def take_rollback_notice(data_dir=None) -> bool: ...            # true once, deletes the notice; never raises
def follow_update(show, data_dir=None, run=run_command, clock=time.monotonic, sleep=time.sleep) -> str | None: ...
def main(argv=None) -> int: ...                                 # --check | --apply | --recover
```

Defaults: the repo is found from the module's own path, pip is `<sys.prefix>/bin/pip`, options are `~/.timemachine_options.txt`.

## 3. Requirements: the updater

**S1** (ruling 1) `config.default_options()` gains `UPDATE_BRANCH` = `"stable"`. The updater reads the option straight from the options file at every run and does not import `config`, whose import loads third-party packages and runs commands, and whose `load_options` runs `sudo` LED commands. A missing file, key or value, or a file that does not parse, means `stable`. A name git would refuse (`git check-ref-format`), or one that begins with `-`, gives `failed`. Keys: `branch_option`.

**S2** (ruling 2) Every external command goes through the injected `run`, as a list of arguments (never a shell), with a time limit and no standard input. Git runs with `GIT_TERMINAL_PROMPT=0`, `GIT_OPTIONAL_LOCKS=0`, `LC_ALL=C` and without any inherited `GIT_DIR`, `GIT_WORK_TREE` or `GIT_INDEX_FILE`. `updater.py` imports only the standard library and nothing else from the package, all at the top of the file, because the files change under it while it runs.

`run_command` is the real `run`. It starts each command in its own session. If the limit passes, or anything else interrupts the wait, it sends SIGTERM to the whole process group, waits up to 5 s, sends SIGKILL to the group, waits up to 5 s more, and raises `TimeoutExpired`. So no git or pip helper is still writing when going back starts. `sudo` runs as root and may not be signalled: that `PermissionError` is ignored, and `run_command` raises `TimeoutExpired` at once without waiting. Nothing is lost by that, because systemd, not `systemctl`, does the restart. Fakes are given the same arguments and may raise `TimeoutExpired`.

| Command | Limit | Why |
|---|---|---|
| `git ls-remote` | 15 s | ruling 2 |
| `git fetch` | 120 s | check and fetch together stay inside the screen's 200 s |
| other git commands | 60 s | local work |
| pip in `--apply`, forward and back | 600 s | a slow download of real packages must not count as a failure. The screen does not limit it: after 200 s the old screen comes back and the update goes on (S15, S17) |
| pip in `--recover` | 180 s, inside 240 s in all | S11 |
| `sudo systemctl restart` | 120 s | stopping the old program can take 90 s, and the pre-start step comes on top |
| `systemctl show` | 5 s | a slow read counts as a failed one (S7) |

Keys: `import_is_light`, `time_limit_ends_children`.

**S3** (ruling 2, memo 5) `check()` runs `git ls-remote origin refs/heads/<branch>` with a 15 s limit and accepts only that exact name (a short name would also match `x/stable`). Same commit as `HEAD`: `up_to_date`. Different: `available`. Non-zero exit or time-out: `offline`. Exit 0 with no match: `failed`, and the message names the branch. `--check` prints one line with short ids and exits 0 for the first two, 1 otherwise. It does not touch `update.json`, so it can be run during an update. Keys: `check_up_to_date`, `check_available`, `check_offline`, `check_branch_missing`, `check_exact_branch`.

**S4** (ruling 2) `apply()` does these steps in this order:
1. Take the lock without waiting. If it is held, log it and exit 1 without touching `update.json`. No command may inherit the lock's file descriptor: a git or pip that outlives a killed updater must not hold the lock.
2. Write `checking`. If a journal is present, an earlier update was cut off while the program kept running: do the same work as S9 for a free lock, then restart `timemachine.service`, and end there with exit 1. If that work fails and the journal is still there, end as S6 does when restoring fails. If it changed no file (a hand repair, an unreadable journal), do not restart.
3. `check()`. For `up_to_date`, `offline` and `failed`, write that state and end. Nothing is changed and nothing restarts.
4. Write `available`. Refuse if the tree is not fit (S5).
5. Write `downloading`. Fetch the branch, without moving any local or remote-tracking branch, and with `--no-auto-maintenance`, so that git leaves no clean-up job running in the background. If the fetch fails, end with `failed` (S6). Refuse if the tip is not a descendant of `HEAD`, or if a file is in the way (S5).
6. Write the journal, then `git checkout --no-overwrite-ignore --detach <to>`. If that fails, undo it and end with `failed` (S6).
7. Only if `setup.py` or `requirements.txt` differs between the two commits: set `pip` in the journal, write `installing`, run `<venv>/bin/pip install -e .`
8. Write `restarting`. Delete `healthy`. Run `sudo systemctl restart timemachine.service`.
9. Wait for the health mark (S7).
10. Flush the disks (`os.sync`), remove the journal, write `done`.

Keys: `apply_happy_path`, `apply_up_to_date`, `apply_offline`, `state_sequence`, `state_file_atomic`, `pip_only_when_needed`, `lock`, `apply_after_a_cut`.

**S5** (ruling 2) `apply()` refuses, with state `failed`, `HEAD` and every file unchanged, no journal and no restart, when:
- a tracked file has local edits (`git status --porcelain --untracked-files=no` prints anything or fails);
- `.git/index.lock` exists (someone is using git, or a hand-run git died);
- the tip is not a descendant of `HEAD`;
- a path that the new version adds already exists on disk, ignored or not (compare `git diff --name-only --diff-filter=A --no-renames -z <from> <to>` with the disk; a file where a folder is needed counts too).

The last rule is what makes going back safe (S8). Keys: `refuses_local_edits`, `refuses_git_lock`, `refuses_non_descendant`, `refuses_file_in_the_way`.

**S6** (ruling 2; the owner's last ruling in `MEMO.md`) Something fails once `available` is written: a command exits non-zero, cannot run or times out, or an unexpected error is raised. What follows depends on how far the update got:
- **No journal yet** (the fetch, or anything else before step 6): nothing on the box has moved. Write `failed`. No restart, no notice.
- **Journal written, checkout not completed:** files may be half changed. Restore them (S8), flush the disks, remove the journal, write `failed`. No restart, no notice: the program still running is the old version, and its files are back.
- **Checkout completed** (pip, restart, health wait): restore (S8); if `pip` is set, run pip again (S10); flush the disks; write `rolled_back` with the reason, remove the journal, restart `timemachine.service`, then write the `rolled-back` notice. The notice comes after the restart command returns, so that the failing version cannot use it up. If only the restart fails, the state is still `rolled_back` and the message says so.

**If that restore or pip fails, in either of the last two cases:** write `failed`, keep the journal, **release the lock**, and only then run `sudo systemctl restart --no-block timemachine.service`. Write nothing after the release.
- The `--recover` of that same start then finds a free lock and tries again at once (S9). With the lock still held it would do nothing, and the box would run on half-restored files. `--no-block`, because otherwise the command would wait for that recovery.
- This first failure is not added to `failures`; those at the starts are. If a second `--apply` takes the free lock first, it does the recovery itself (S4 step 2) and the start's `--recover` does nothing. Whoever holds the lock is the only writer.

Keys: `fetch_fails`, `checkout_fails`, `rollback_on_pip`, `rollback_on_health_timeout`, `rollback_fails`.

**S7** (ruling 3, memo 2) The health test:
- For up to 180 s after the restart command returns, read `healthy` once a second. A mark that names another commit, or `unknown`, is not the mark. At 180 s: go back.
- Once the mark names `to`, read `ActiveState`, `NRestarts` and `MainPID` with `systemctl show timemachine.service`. Not `active` means it crashed after the mark: go back.
- For 30 s, read the three values once a second. `ActiveState` other than `active`, or a changed `NRestarts` or `MainPID`, is a crash: go back at once. A read that fails is tried again the next second; if none succeeds in the 30 s, go back.
- `healthy` is not read again in those 30 s. Choosing an artist or speaker replaces the program in place: same `MainPID`, same `NRestarts`, a rewritten mark. That is not a crash.

Keys: `rollback_on_early_crash`, `artist_restart_is_not_a_crash`.

**S8** (ruling 2, memo 3) Restoring the files, the same code for a failed checkout, a rollback and a recovery:
1. Remove `.git/index.lock` and `.git/HEAD.lock` if present. They are ours: `apply()` refused to start with an `index.lock`, and it holds the update lock.
2. `git read-tree <to>`, which rebuilds git's index whatever state it was in.
3. `git checkout -f --detach <from>`.

- **Why forcing is safe.** It rewrites tracked files only, and `apply()` began only when none had local edits. Step 2 makes git see the new version's added files as its own, so step 3 deletes them. A plain `checkout -f` leaves them behind, and they then block the next update. None of them can be the user's, because S5 refused if any existed.
- **Ignored and untracked files** (show lists, `etree_state.json`, stray files) are not touched. `git clean` is never run. `~/.timemachine_options.txt` is only read. In `~/.gizzstream/` only the five files in section 2 are written.
- It gives the same result however often it runs, so a cut during a rollback or a recovery is repaired by running it again.
- What can be lost: edits someone makes by hand to tracked files during the few minutes an update runs.

Keys: `user_data_kept`, `recover_removes_new_files`.

**S9** (memo 3 and the owner's amendment) `gizzstream-update --recover`:
- **No journal**: exit 0 at once. It runs no git, no pip and no systemctl, and writes nothing. This is every normal start.
- **Journal, but the lock is held**: a live update is restarting the program. Exit 0 at once, without waiting. This covers the restart in every healthy update. In a rollback the journal is already gone, or the lock already free (S6).
- **Journal and a free lock**: the update was cut off. Restore (S8), run pip if `pip` is set (S10), flush the disks, write `rolled_back` and the notice, remove the journal, exit 0. systemd then starts the program, so `--recover` never calls systemctl.
- **`HEAD` can be read and is neither `from` nor `to`**: someone repaired the box by hand. Change no file, remove the journal, write `failed` with that message, exit 0.
- **The journal cannot be read** (empty, not JSON, or without two full commit ids): there is nothing to go back to. Do the same as for a hand repair. Otherwise it would fail at every start and block Update code for good. If the files are in fact mixed, the next Update code is refused by S5.
- **It fails**: add 1 to `failures`, keep the journal, exit 1. The `-` prefix lets the program start anyway. After the third failure it writes `failed` and removes the journal, so it cannot slow down every start forever.

Keys: `recover_nothing_to_do`, `recover_while_update_runs`, `recover_each_step`, `recover_during_rollback`, `recover_git_locks`, `recover_keeps_user_data`, `recover_leaves_a_hand_repair`, `recover_gives_up`.

What recovery does for a power cut at each step:

| Cut during | Left behind | Next start |
|---|---|---|
| check, fetch | no journal, old files | nothing to do; the old version runs |
| checkout | journal; a mix of files; perhaps git locks | restored, no network needed |
| pip | journal with `pip`; new files; packages half changed | restored, then pip again |
| restart, health wait, 30 s stay-up | journal; new files | restored, even if the new version was fine: it was not confirmed |
| rollback, or undoing a failed checkout, before the journal is removed | journal; any mix | restored again |
| after the journal is removed | no journal; the files are complete and flushed | nothing to do |

Shutdown or Restart from the menu during an update is the same as a power cut.

**S10** (memo 3) Going back runs `<venv>/bin/pip install --no-build-isolation -e .`. This needs no network when the old version's packages are still installed; the ruling's plain command always needs it, because it downloads its build tools. If a needed version is no longer installed and there is no network, it fails, and S6 or S9 applies. Keys: `recover_pip`.

**S11** (memo 3) `--recover` has 240 s in total. Each command gets the smaller of its own limit (git 60 s, pip 180 s) and what is left. After a command that ran out of time it starts no other, so ending that one (S2) adds at most 10 s: 250 s in all. `timemachine.service` gets `TimeoutStartSec=300`, because the pre-start step counts against that limit (normally 90 s) and running over it fails the start even with the `-` prefix, which would loop. Keys: `recover_time_limit`, `units`.

**S12** (ruling 2) Each step is logged to standard output, which is the journal under systemd. Pip's output goes there too. Git's error text is not logged, only the command's name and exit code. Keys: `log_has_no_git_text`.

**S13** (ruling 4) `main()` needs exactly one of `--check`, `--apply`, `--recover`. An unexpected error in `--apply` is logged with its traceback and ends in a final state, never in a stuck `downloading`. Keys: `main_modes`.

**S14** (ruling 3) `record_health()` writes the output of `git rev-parse HEAD` in the clone found from the package's own path. If that fails it writes `unknown` and logs why. It never raises. Keys: `health_mark`, `health_mark_unknown`.

**S15** (ruling 5, memo 5) `follow_update(show)`:
- Read `update.json` first and remember it. An earlier **final** record is old: it is ignored until the record changes. An earlier record that is not final counts as a running update, and is followed.
- Start `sudo systemctl start --no-block gizzstream-update` with a 10 s limit. Show `Checking...`.
- Read `update.json` about once a second. Call `show` only when the text changes. A file that is missing or does not parse is tried again.
- If the start command fails, cannot run or times out, or if the old record has not changed after 30 s: show `Update failed` and return `failed`.
- Stop at a final state, or after 200 s in all. Keep a final text on the screen for 5 s. Return the state, or None after 200 s.

Keys: `status_texts`, `status_ignores_old_result`, `status_unit_never_starts`, `status_time_limit`.

## 4. Requirements: the classic app

**S16** (ruling 5) `show_update_status(text)` wakes the screen and draws the text alone on it with `show_text(text, clear=True, force=True)`. It is the one place that breaks a line: it draws `Update failed` as `Update\nfailed`. `follow_update` always passes the texts as they stand in section 2. `run_update_screen()` calls `updater.follow_update(show_update_status)`. An unexpected error is logged and returns `failed`, so the menu always closes. Every line it draws fits 160 px, measured with the real font. Keys: `status_text_fits`.

**S17** (ruling 5, memo 6) The menu's `Update code` calls `run_update_screen()` and leaves the menu. The previous screen always comes back. Music that the menu paused resumes only for `up_to_date`, `offline` and `failed`. It stays paused for None, `done` and `rolled_back`, because a restart is coming. (After None, a very slow checkout can still fail without a restart. The music then waits for Play/Pause.) The menu's entries and their order do not change. Keys: `menu_update`.

**S18** (ruling 5, memo 6) The Stop hold keeps its 5 s "Hold 5s to Update" step. If the button is still held it stops the music as today, calls `run_update_screen()`, and puts the previous screen back. Music stays stopped.

The hold keeps `free_event` for up to about 205 s. Today every press in that time waits in its own thread, and all of them act at once at the end. So, from the moment the update is decided:
- `MENU_ACTIVE` is true while `run_update_screen()` runs. `button_handler` then drops presses and `twist_knob` leaves the date alone, as in the menu.
- In a `finally`, in this order: the knobs go back with `date_reader.set_date(date, shownum)`, using the values from before (a dropped turn still moves the knob's own count); the previous screen comes back; `MENU_ACTIVE` gets the value it had before. Not simply `False`: a Month press that was already waiting has set it for its own menu.
- `MENU_SUPPRESS_UNTIL` is not touched: it guards the Select press that picks a menu row. The 5 s before the update, and a hold released early, work as today. Keys: `stop_hold`.

**S19** (rulings 3, 5; memo 4) In `main()`, just before `if parms.debug:`, in this order: if `take_rollback_notice()` is true, show `Rolled back` for 5 s; then call `updater.record_health()`. `event_loop` then draws the normal screen. The notice is deleted before it is shown, so it appears once, whether the updater or `--recover` wrote it, and never on later starts. Keys: `rollback_notice_once`, `health_mark_before_loop`.

**S20** (ruling 6, memo 1) The `except KeyError` block and `key_error_count` leave `event_loop`. `main()` calls `run_event_loop(eloop.run)` in place of `eloop.run()`:
- A normal return goes on to `sys.exit()`, as today.
- `KeyboardInterrupt` and `SystemExit` pass through unchanged.
- Any other exception is logged with its traceback, the log is flushed, then `os._exit(1)`. The exit sits in a `finally`, so a failure while logging cannot prevent it. `os._exit` does not wait for `Archivary_Updater` or any other thread.
- Debug mode (`eloop.start()`) is unchanged.

It is tested by lifting the function with `ast`, and by a child process that holds a live non-daemon thread and must end with code 1 within 10 s. Keys: `loop_error_exits`, `loop_exit_does_not_wait`, `loop_other_exits_unchanged`.

**S21** (ruling 7) Nothing in `livemusic.py` mentions `service update`. `update.sh` and `update.service` are unchanged. Keys: `menu_update`, `stop_hold`.

## 5. Requirements: units, packaging, docs

**S22** (ruling 4) `gizzstream-update.service`: `Type=oneshot`, `User=__USER__`, `WorkingDirectory=__HOME__`, `Environment=PYTHONUNBUFFERED=1`, `ExecStart=__VENV__/bin/gizzstream-update --apply`. It has no `[Install]` part and is never enabled (ruling 9). It has no tie to `timemachine.service`, whose restart would otherwise stop it. A oneshot has no start limit by default, and none is set. Keys: `units`.

**S23** (memo 3) `timemachine.service` gains `ExecStartPre=-__VENV__/bin/gizzstream-update --recover` and `TimeoutStartSec=300`, each with a comment that says why. Nothing else in it changes. Keys: `units`.

**S24** (ruling 4) `install_service.sh` fills in and installs both units the same way, checks that `$VIRTUAL_ENV/bin/gizzstream-update` exists (with the same kind of message as for `timemachine`), and enables only `timemachine.service`. It is tested by running it with a fake `sudo` first on `PATH`, which accepts only the expected commands and writes into a temp folder. Keys: `install_service`.

**S25** (ruling 4) `setup.py` gains `"gizzstream-update=timemachine.updater:main"` in `console_scripts`. The unit is not added to `scripts`. Keys: `entry_point`.

**S26** (brief, Work; memo, facts) Docs. Keep each file's Style line. Use no branch name except `main` and `stable`.

| File | Change |
|---|---|
| `docs/ARCHITECTURE.md` | Shape: boxes follow `stable`, not `main`. Startup step 5: the loop runs until the program ends or an error restarts it. Threads: "the updater" that shares `lock` becomes `Archivary_Updater`. Files table: the `~/.gizzstream/` files. Module dependencies: `updater` imports nothing from the package. New short part "Updates": channel, states file, health mark and stay-up, rollback, journal and recovery, and that recovery must stay small and standard library only. Traps: the `KeyError` trap becomes "an error in the main loop exits non-zero without waiting for threads, so systemd restarts it"; `update.sh` stays unused and nothing calls it; the Stop hold starts `gizzstream-update`; keep the Month-hold sentence and the phish.in key warning |
| `docs/CONTEXT.md` | Drop "Update code" and the sentence about starting it from the inherited list. Move it to "Live now". Keep the Wi-Fi, calibration and options-page sentence under "Not live" |
| `docs/CODEMAP.md` | `updater.py`, `gizzstream-update.service`, `test_updater.py`, `plans/updater/`; `install_service.sh` installs both units; every changed count, from `git ls-files` |
| `docs/ASSUMPTIONS.md` | Drop the `KeyError` exit from the "found by reading" line |
| `docs/Trixie Setup.md` | Step 4: after its first update a box is on a commit, not a branch. Step 7: the script installs two units; the restart line is for after a change by hand. The "Not yet adapted" lines: Update code works; the other three services are still not adapted. New "## Updates" section after Setup, with the brief's list: the channel, the install by hand once, how the owner releases, updating from the box and over SSH, rollback and recovery, where to look when one fails. It also says that a release that changes a unit file needs `install_service.sh` run again on the box, that a box ahead of `stable` gets `Update failed`, and that after changing `UPDATE_BRANCH` the program must be restarted |
| `agents/IMPLEMENTATION.md` | One change log entry, at Close |

## 6. Required tests (`test/test_updater.py`)

A key is proven by at least one passing test named `test_<key>` or `test_<key>__<detail>`.

Rules for every test:
- Real git in temporary folders: a bare remote, a work clone to push from, and the box's clone. Own identity, `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` set to `/dev/null`, branch names given explicitly. No dependence on `HOME`.
- `git` goes to the real one. Fake `pip`, `sudo` and `systemctl` raise on any command they do not expect. An automatic fixture makes the real `subprocess.Popen`, which `run_command` uses, refuse `sudo`, `systemctl` and `pip`, so a missed fake fails and does not run.
- Fake clock and sleep: no test waits 30 s or 180 s. Threads and child processes have a 10 s limit.
- "Nothing changed" tests compare `HEAD`, `git status`, every file's bytes and the recorded commands.
- No skips.

| Key | Must show |
|---|---|
| `branch_option` | default; another branch; missing, empty, broken file; a name with `..` or a leading `-` |
| `import_is_light` | in a child process: only the standard library, nothing else from the package, no thread. Also: in a clone whose `timemachine/` holds only `__init__.py` and `updater.py`, a child process running `--recover` repairs a cut-off update |
| `time_limit_ends_children` | real processes, limit and grace about 1 s: a child that starts a grandchild which ignores SIGTERM and holds the output pipe; both are gone when `TimeoutExpired` arrives. With signals refused (`PermissionError`): `TimeoutExpired` at once, while the child still runs |
| `check_up_to_date`, `check_available`, `check_offline` | state, short ids, exit code; `update.json` not written |
| `check_branch_missing`, `check_exact_branch` | message names the branch; `x/stable` alone is not `stable` |
| `apply_happy_path` | `HEAD` at the tip, detached; `done`; journal gone; one restart; each command got its limit from S2 |
| `apply_up_to_date`, `apply_offline` | final state; nothing changed; no restart |
| `state_sequence` | exact order of states with and without pip; all five fields each time |
| `state_file_atomic` | a write that fails half way leaves the old record readable |
| `pip_only_when_needed` | `setup.py`, `requirements.txt`, neither |
| `fetch_fails` | non-zero exit, time-out, and an unexpected error before the journal: `failed`, the message names the step and the exit code or `timed out`; nothing changed; no journal, no notice, no restart |
| `checkout_fails` | a checkout that stops half way, by exit code and by time-out: `HEAD` and files at `from`, the new version's files gone; `failed`, with the message as above; no journal, no notice, no restart. If the restore fails too: `failed`, journal kept, lock free when the restart (`--no-block`) is called |
| `rollback_on_pip`, `rollback_on_health_timeout` | `HEAD` and files at `from`; pip again only if it had run; restart; `rolled_back`; notice; no journal |
| `rollback_fails` | `failed`; journal kept; lock free when the restart (`--no-block`) is called; nothing written after it. A `--recover` run from inside that fake restart gets the lock, repairs the box and leaves `rolled_back` and the notice; if it fails, `failures` is 1 |
| `rollback_on_early_crash` | not active at the mark; each of the three values changing within 30 s; failed reads |
| `artist_restart_is_not_a_crash` | the mark rewritten, also with another value, same `MainPID` and `NRestarts`: `done` |
| `refuses_local_edits`, `refuses_git_lock`, `refuses_non_descendant`, `refuses_file_in_the_way` | `failed`; nothing changed; no restart. The last one with an untracked file, an ignored file, and a file where a folder is needed |
| `user_data_kept` | ignored show lists, an untracked file and the options file byte-identical after an update and after a rollback |
| `lock` | a second `apply()` with the lock held, in another process, changes nothing; a killed holder leaves no lock, also while a long command it started through `run_command` is still alive |
| `recover_nothing_to_do` | no command run and nothing written, with and without `~/.gizzstream/` |
| `recover_while_update_runs` | `--recover` called from inside the fake restart, in an update and in a rollback, does nothing and does not wait |
| `recover_each_step` | every row of the table in S9, with old index and part-new files, new index and old `HEAD`, a truncated file, an empty index |
| `recover_during_rollback` | cut after each step of S6 and S8, then repaired |
| `recover_git_locks` | leftover `index.lock` and `HEAD.lock` |
| `recover_removes_new_files` | files only the new version has are gone, and the same update then succeeds |
| `recover_keeps_user_data` | as `user_data_kept` |
| `apply_after_a_cut` | a journal left behind and the lock free: `apply()` goes back, restarts once, ends `rolled_back`, and does not update. If going back fails: `failed`, lock free before the restart. An unreadable journal: `failed`, no restart |
| `recover_leaves_a_hand_repair` | `HEAD` elsewhere, and a journal that is empty, cut short or without full ids: files unchanged, journal removed, `failed`, exit 0 |
| `recover_pip` | only if pip had started; exact command |
| `recover_gives_up` | three failures, then the journal is gone and the fourth start does nothing |
| `recover_time_limit` | the limits passed to the commands never add up to more than 240 s; after one that timed out, no other command runs |
| `log_has_no_git_text` | a secret-looking word in git's error text is in neither the log nor `update.json` |
| `main_modes` | each mode; none or two given is an error; an unexpected error ends in a final state |
| `health_mark`, `health_mark_unknown`, `health_mark_before_loop` | the commit; `unknown` and a log line; the order in `main()` by `ast` |
| `rollback_notice_once` | written by the updater and by `--recover`; true once, then false; shown 5 s before the mark |
| `status_texts` | every state gives the text in section 2; `show` is called only on a change |
| `status_ignores_old_result` | each old final state; an old record that is not final is followed |
| `status_unit_never_starts` | non-zero exit, `OSError`, time-out, no new record in 30 s |
| `status_time_limit` | None at 200 s |
| `status_text_fits` | `show_update_status`, lifted with `ast`, called with every text in section 2: the width of each line it passes to `show_text`, with the real font. `Update failed` arrives there as two lines |
| `menu_update` | command, texts, screen restored, music for each result; no `service update` |
| `stop_hold` | still held and released; no 25 s wait; screen restored; music stays stopped. With the real `button_handler` and `twist_knob`: presses and turns during the update do nothing, then or later; date, show and knobs as before; a press afterwards works. `MENU_ACTIVE` gets its earlier value back, true or false, also after an error |
| `loop_error_exits`, `loop_exit_does_not_wait`, `loop_other_exits_unchanged` | S20 |
| `units`, `install_service`, `entry_point` | S22 to S25 |

All existing tests still pass unchanged.

**Owner checks on unit 1**, after the brief's deploy command. `REPORT.md` gives the exact commands. Do them in this order.

| Check | Do | Expect |
|---|---|---|
| H5 (new, memo 3) | Point the box at the H1 branch and start Update code. As soon as it says `Restarting...` or the box begins to start again, and at most 30 s after the normal screen is back, over SSH: `sudo systemctl kill -s KILL gizzstream-update`, then `sudo systemctl restart timemachine` | It starts on the old version and shows `Rolled back` for about 5 s. A second restart does not show it |
| H1 | Update code again | As in the brief, and about a minute later `update.json` says `done`. "The status lines" means `Checking...` and `Updating...`. `Restarting...` may flash by or not show at all: that is not a fail |
| H2 | Update code again | `Up to date`; music that was playing resumes |
| H3 | As in the brief | Back by itself, and `Rolled back` shows once at the start |
| H4 | As in the brief | `No network`; nothing changes |

H5 stands in for pulling the power, which the owner need not do. Memo 2 needs no check of its own: H1 ending in `done` shows the 30 s test works with the real systemd, and its failure cases are tested with fakes.

## 7. Evidence behind the design

**Verified** here with git 2.43.2 in throwaway repositories:
- S8 gives a clean `from`, with ignored and untracked files kept, from each of these: part-new files with the old index and a stale `index.lock`; new index with old `HEAD`; a truncated file with an empty index; a cut-short index with `HEAD.lock`; a run repeated; a cut during the recovery itself.
- `git checkout -f <from>` alone, from part-new files, leaves the new version's files behind, and the next update then stops with exit 1.
- `git fetch --no-tags --refmap= origin refs/heads/<branch>` brings the commit and moves no branch. `merge-base --is-ancestor` gives 0, 1, and 128 for an unknown commit.
- The text widths in section 2, with the real font. Also the facts in `discovery-notes.md` (ls-remote, checkout, pip).
- A plain `subprocess.run` limit leaves git's network helper and a grandchild running. Ending the process group as in S2 leaves neither, even if the grandchild ignores SIGTERM. With a child that refuses signals, `subprocess.run` waits for it to end and raises `PermissionError`; S2's way returns at the limit.
- pip (26.2.2) stopped while it downloads leaves the installed packages whole: it replaces them only when all downloads are there. So a slow network alone cannot damage them. A command started by a killed lock holder does not keep the lock. `git fetch` starts `git maintenance`, and `--no-auto-maintenance` stops that.

**Assumed**, not checked on a Pi:
- Trixie's git behaves the same. It is newer than the version tested.
- systemd: the `-` prefix does not cover a pre-start time-out; `NRestarts` counts automatic restarts; replacing the program in place keeps `MainPID`. H1, H3 and H5 exercise all but the first.
- systemd: commands left over from a killed updater end with its unit (the default `KillMode`). So the docs start an update only through the unit, never with `gizzstream-update --apply` by hand.
- 600 s is enough for a real pip install on a Pi 4. No check exercises it. `sudo` needs no password (brief).

## 8. Decisions beyond the brief (for the owner)

The brief and the memo settle every main behaviour. These small ones follow from them. Each has a default, and nothing is needed if the defaults are fine.

| # | Behaviour | Default, recommended | Otherwise |
|---|---|---|---|
| B1 | Update code pressed after an update was cut off, with no restart in between | It first goes back to the old version, restarts and shows `Rolled back`. Press again to update | Go back and update in one go: longer, with more to go wrong |
| B2 | Going back after a cut fails three times | The box stops trying, starts whatever is there, and waits for you over Pi Connect | Try at every start: each one could take up to 4 minutes |
| B3 | Final texts on the screen | 5 s, then the previous screen | Any other time |
| B4 | One more owner check, H5 | Do it: it is the only proof on real hardware for memo 3 | Rely on the tests |
| B5 | The network fails between the check and the download | **Decided by the owner** (last ruling in `MEMO.md`): `Update failed`, no restart, and the music resumes. The same when the checkout fails and is undone (S6) | Settled |
| B6 | Buttons and knobs during an update started with the Stop hold | Ignored, as in the menu | As today: every press waits, and all of them act at once at the end |
| B7 | The updater's own note about an unfinished update cannot be read (very unlikely) | Leave the files as they are, record `failed`, and start the program. If the files are mixed, Update code then says `Update failed` and you repair it over Pi Connect | Try at every start, which can never succeed and blocks Update code |

## 9. Out of scope (each absent from the diff)

- Changes to `update.sh`, `update.service`, or any other upstream unit or script outside `timemachine/bin/trixie/`.
- Automatic or scheduled updates: no timer, no cron, no enabled update unit.
- Anything for the new UI, or a change under `timemachine/ui/`.
- `m78rpm.py`, `main.py`, `Archivary.py`, `controls.py`.
- A second recovery path outside the console script.
- Updating system packages, or the unit files themselves, from the box.
- `README.md`, `DEVELOP.md`, `docs/Building Pi Image.md`, `docs/DEPENDENCIES.md`, `requirements.txt`.

## 10. Risks

**For the approval card** (the box needs you over Raspberry Pi Connect; each needs bad luck or bad timing):
1. Power lost in the instant that git rewrites `updater.py`, or in the second or so that pip replaces the box's commands: recovery itself may not run. Closing this needs a second, separate recovery script. Not recommended, because the window is tiny and the owner's design keeps one small command.
2. Power lost so that git's own `HEAD` file is left empty: the box cannot find its version. Git flushes that file, so this is unlikely.
3. A good update is undone if the program takes over 180 s to reach its main loop (for example `UPDATE_ARCHIVE_ON_STARTUP` is on), or if `MODULE` is the unmaintained `78rpm`, which never writes the mark. Nothing is lost; the box stays on the old version.
4. Recovery after a cut runs the new version's `updater.py`, all of it. A release with a mistake in that one file can therefore disable recovery, and the updater itself. A mistake in any other file cannot (tested by `import_is_light`). So try every release that changes `updater.py` on your own unit before moving `stable`.

Others:
- Power lost, or pip's 600 s limit reached, while pip is replacing packages, and no network afterwards: going back may lack a package until the network is there (memo 3 accepts this). After three failed tries the box waits for you (B2). During a checkout, and while a failed one is undone, the files are mixed for a moment. The running program is already loaded and is not affected. If it crashes or changes artist in just that moment, it may stop and be started again by systemd, or run partly new code until its next restart.
- A main-loop error that returns at every start restarts the program forever (memo 1, accepted). Update code can still be reached only while the menu works; otherwise Pi Connect.
- The journal's fields `from`, `to` and `pip` must keep their meaning in later versions, because a newer `--recover` may read them. The more the tests use real git, the slower the suite. `PLAN.md` sets its limit.

**Security.** An update runs whatever `stable` holds, with the box user's rights, and that user has passwordless sudo. The protection is who can push to the GitHub repository. Fetches use HTTPS. The branch name is checked, refs are always written in full, and no command goes through a shell. Nothing the updater logs or stores holds git's error text or the remote's address. No new open port, no new secret.

## 11. Validation plan (second architect dispatch)

- **V1** (agent): pytest over `test/`, read from the JUnit XML, as in `plans/ui-input/validation/`. It passes only if every key in section 6 has a passing test in `test/test_updater.py`, nothing failed or was skipped, and no network call was tried. Before the build it fails with `V1: no test from test/test_updater.py passed`. Its planted pass is `synthetic`: there is no test file at the base commit, so no base output to change.
- **H5, H1, H2, H3, H4** (owner, on the box, in this order): section 6. Recorded with `record updater H1 pass` or `fail`, and the same for the others.
- **Files** in `plans/updater/validation/`: `plan.json`, `v1-updater-tests-pass.py`, `no_network.py`, `v1-planted-pass.xml`.

</CRITICAL>
