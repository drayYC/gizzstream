# Brief: updater

size: standard
build-type: feature
prompt-token-budget: 50M

## Why

The second Time Machine is a Christmas gift for the owner's father-in-law, in another house.
After it leaves, fixes and the rest of the UI redesign can only reach it as updates. Today's
updater is upstream's: it installs upstream deadstream over the fork, assumes the old image
(user `deadhead`, `~/timemachine` venvs, PulseAudio), and its service doesn't exist on Trixie.
This build replaces it with a small, safe updater for the Trixie install: the box follows a
`stable` branch the owner controls, updates from a menu entry, and rolls itself back if the
new version doesn't start. Raspberry Pi Connect stays the owner's remote backstop.

## Facts about the repo (read at `main` = becbbae, after ui-input)

- The Trixie install is an editable install of a git clone: `git clone
  https://github.com/drayYC/gizzstream.git ~/gizzstream`, then `pip install -e .` into the
  venv `~/tm-env` (`docs/Trixie Setup.md:57-61`). So the running code is whatever is checked
  out in `~/gizzstream`.
- The program runs as the systemd unit `timemachine.service`, installed per user by
  `timemachine/bin/trixie/install_service.sh` from `timemachine/bin/trixie/timemachine.service`
  (runs as the installing user, `ExecStart=<venv>/bin/timemachine`, `Restart=on-failure`).
- `timemachine/bin/update.sh` and `timemachine/bin/update.service` are upstream's (install
  `git+https://github.com/eichblatt/deadstream.git@<tag>` into a new venv, user `deadhead`).
  Owner ruling 2026-12-13: these upstream leftovers are not maintained.
- The classic Month menu has an `Update code` entry (`livemusic.py:1041`, `:1065-1069`) that
  runs `sudo service update start`. Stop hold also starts it (`stop_button_longpress`,
  `livemusic.py:439-460`), then waits 25 s and always says "Code is up to Date".
- `livemusic.py` runs the program at import and cannot be imported by tests. Tests lift single
  functions out of its source with `ast` (`docs/ARCHITECTURE.md:110`).
- The classic main loop is `event_loop`, run on the main thread by `main()` (`eloop.run()`
  then `sys.exit()`, `livemusic.py:1282-1297`). `Archivary_Updater` (the hourly show-list
  checker, a different thing from this build's updater) is a non-daemon thread
  (`Archivary.py:2349`), so `sys.exit()` from the main thread does not end the process while
  it runs. That is why a dead loop leaves a live process with a frozen screen
  (`docs/ARCHITECTURE.md:118`).
- Show lists live in `timemachine/metadata/` inside the clone (`config.DB_PATH`); the
  downloaded files there are covered by `timemachine/metadata/.gitignore` (`*ids.json`,
  `*state.json`, `*.pkl`, year folders). `requirements.txt` exists at the root.
- The Mason workspace docs describe today's updater and will go stale:
  `docs/ARCHITECTURE.md:118` (KeyError trap), `:123-124` (update.sh, Stop hold),
  `docs/CONTEXT.md:18`, `:44`, `:52` ("Update code" does nothing on Trixie),
  `docs/CODEMAP.md:18-35` (timemachine file list), `:46-55` (bin and trixie folders),
  `:77-82` (test list).
- The box's user has passwordless sudo (Raspberry Pi OS default for the first user; the
  service install and these docs already rely on `sudo systemctl`).
- Supported platform: Raspberry Pi OS Trixie 64-bit on Pi 4B; boxes run `main` today
  (owner, 2026-12-13).

## Rulings (settled; not memo choices)

1. **Channel.** A box updates to the tip of the remote branch `stable` (option
   `UPDATE_BRANCH`, default `"stable"`; the owner's own unit may set `"main"`). The owner
   moves `stable` forward by hand when a version is ready (`git push origin main:stable`,
   fast-forward only). The updater never follows tags or upstream.
2. **`timemachine/updater.py`**, plain Python, testable with temporary git repositories:
   - `check()`: compares the local `HEAD` with the remote branch tip
     (`git ls-remote origin <branch>`, 15 s timeout). Returns up to date / update available
     (with short SHAs) / could not check (no network, or the branch does not exist).
   - `apply()`: records the current commit as the rollback point; `git fetch` the branch;
     refuses (no change) if the working tree has local edits or the new tip is not a
     descendant of `HEAD` (no force updates); checks out the new commit detached
     (`git checkout --detach <sha>`; the box never commits, so no local branch is needed); runs `<venv>/bin/pip install -e .` only when
     `setup.py` or `requirements.txt` changed; restarts `timemachine.service`; then waits
     for the health mark (ruling 3) for up to 180 s.
   - On a failed fetch, pip install, or health wait: checks out the rollback commit, re-runs
     pip if it had run, restarts the service, and records `rolled back`.
   - Writes progress to `~/.gizzstream/update.json` (`state`: checking, available,
     downloading, installing, restarting, done, failed, rolled_back; `from`, `to`, `time`,
     `message`) so any UI can show it, and logs each step to the journal. `--apply` on a box
     that is already current writes `up_to_date`; one that cannot reach the remote writes
     `offline`. Those two are states too, so the full list is: checking, up_to_date,
     offline, available, downloading, installing, restarting, done, failed, rolled_back.
     `update.json` is written atomically (temp file and rename).
   - Only one update runs at a time (a lock file).
   - Never touches the user's data: `~/.timemachine_options.txt`, `~/.gizzstream/`,
     downloaded show lists in `timemachine/metadata/` (those are untracked or ignored; the
     build checks how git treats them and keeps them intact across checkout and rollback).
3. **Health mark.** After start-up reaches its main loop (show lists loaded, controls wired),
   the program writes `~/.gizzstream/healthy` holding the running commit (read with
   `git rev-parse HEAD` in the clone found from the package's own path; if that fails it
   writes `unknown` and logs why). It is written just before `event_loop` starts. The
   updater counts an update good when that file names the new commit and the service is
   active.
4. **How it runs.** A console script `gizzstream-update` (`setup.py` entry point) with
   `--check` and `--apply`. A new unit `timemachine/bin/trixie/gizzstream-update.service`
   (oneshot, runs as the installing user, `ExecStart=<venv>/bin/gizzstream-update --apply`)
   so the update survives the restart of `timemachine.service`. `install_service.sh`
   installs and fills in both units the same way.
5. **Classic UI entry.** The classic menu's `Update code` entry and the Stop hold start
   `sudo systemctl start --no-block gizzstream-update` instead of the upstream service, and
   the classic screen shows short status text from `update.json` (`Checking...`,
   `Up to date`, `No network`, `Updating...`, `Restarting...`, `Update failed`,
   `Rolled back`) using the existing `show_text`. It reads `update.json` about once a second
   until a final state (up_to_date, offline, failed, rolled_back) or 200 s, then puts the
   previous screen back; on success the program is restarted by the updater, so the screen
   never needs a `done` line. The Stop hold drops its fixed 25 s wait and "Code is up to
   Date" guess. This keeps updates working whichever UI ships on the gift. The new UI's
   Menu row comes in build `ui-menus`.
6. **Restart when the classic loop gives up.** The classic main loop stops for good after
   repeated `KeyError`s (`livemusic.py` `event_loop`, `key_error_count > 100`) and systemd
   does not restart it because the process doesn't fail. When that happens the program logs
   it and exits non-zero, so `Restart=on-failure` brings it back. Because
   `Archivary_Updater` is a non-daemon thread, this exit must not wait for it (for example
   `os._exit(1)` after logging and flushing the log), or the process stays alive. (Found by the workspace
   review, 2026-12-13; not reproduced.)
7. **Upstream leftovers stay.** `update.sh` and `update.service` are not edited or deleted;
   nothing calls them anymore.
8. Code quality as in the UI builds (docstrings, comments that say why, durable IDs only).
9. No automatic or scheduled updates. No other behaviour changes.

## Owner setup before the build

1. Create the branch once: `cd ~/dev/gizzstream && git push origin main:stable`
   (`stable` then points at becbbae, which has no updater yet. That is expected: each box
   gets this build once by hand, and after this build merges the owner moves `stable` to
   the new `main` the same way.)

## Work (paths the build may touch)

release: timemachine/updater.py
release: timemachine/livemusic.py
release: timemachine/config.py
release: timemachine/bin/trixie/
release: setup.py
release: docs/Trixie Setup.md
release: docs/ARCHITECTURE.md
release: docs/CONTEXT.md
release: docs/CODEMAP.md
release: test/
Ungated: none
test-file: test/test_updater.py

`docs/Trixie Setup.md` gets an "Updates" section: the `stable` channel, how to install the
update unit (re-run `install_service.sh`), how the owner releases (`git push origin
main:stable`), how to update from the box and from SSH (`gizzstream-update --check`,
`sudo systemctl start gizzstream-update`), how rollback works, and where to look when one
fails (`journalctl -u gizzstream-update`, `~/.gizzstream/update.json`). It also says that a box
must get this build once by hand (deploy commands below); updates work from then on.

Workspace doc edits (keep each file's own Style line):
- `docs/ARCHITECTURE.md:118`: the KeyError trap is fixed; say the program now exits non-zero
  so systemd restarts it. `:123-124`: the Stop hold and Menu > Update code now start
  `gizzstream-update`; `update.sh` and `update.service` stay unused (keep the phish.in key
  warning). Add a short "Updates" part: `stable` channel, `update.json`, health mark,
  rollback.
- `docs/CONTEXT.md:18`: drop "Update code" from the inherited list. `:52`: "Update code"
  works on Trixie: the box follows `stable` and rolls back by itself; move it under
  "Live now" (that file's "Live" means merged, and this lands at merge).
- `docs/CODEMAP.md`: add `updater.py` to the timemachine list, `gizzstream-update.service`
  to the trixie folder (count 2 to 3), `test_updater.py` to the test list; fix file counts.

## Validation

- Agent-run: pytest over `test/` with the existing harness, read from JUnit XML (as in
  `plans/sonos/validation/`), passing only if the new `test/test_updater.py` tests ran and
  nothing failed. Before the build the check fails (no test file), so it carries a planted
  pass. Tests use temporary bare and working git repositories and fake `pip`, `systemctl`
  and health mark; no network, no real service. Cover at least:
  - `check()`: up to date; update available; remote unreachable gives "could not check".
  - `apply()` happy path: moves to the new tip, writes `done`, `update.json` sequence
    correct.
  - pip runs only when `setup.py` or `requirements.txt` changed.
  - Rollback on a failed pip, on a health mark that never names the new commit within the
    (shortened) wait, and on a failed fetch; the rollback commit is restored and the service
    restarted.
  - Refuses with local edits, and when the new tip is not a descendant of `HEAD`.
  - User data files present before an update are byte-identical after update and after
    rollback.
  - The lock stops a second concurrent `apply()`.
- Owner-run (human) checks on unit 1, after deploying the build branch:
  `ssh drayensor@timemachine1.local`, then
  `cd ~/gizzstream && git fetch && git checkout build/updater && ~/tm-env/bin/pip install -e . && source ~/tm-env/bin/activate && ~/gizzstream/timemachine/bin/trixie/install_service.sh && sudo systemctl restart timemachine`
  - H1: the owner makes a throwaway branch one harmless commit ahead of `build/updater`
    (REPORT gives the exact commands; `main` can't be used because `build/updater` is ahead
    of it and the updater refuses non-descendants), sets `UPDATE_BRANCH` to it, and Menu >
    Update code updates, restarts, and the box comes back playing-ready; the screen showed
    the status lines.
  - H2: run again: it says `Up to date`.
  - H3: rollback: the owner points `UPDATE_BRANCH` at a throwaway branch whose tip makes the
    program exit at start (the build's REPORT gives the exact commands to make one); the
    update rolls back by itself within about 3 minutes and the box works again.
  - H4: Wi-Fi off (or router unplugged): Update code says it could not check, and nothing
    changes.

## Brief's list (answer each in REPORT.md, in this order)

1. The updater's states and what the screen shows for each.
2. How user data (options, show lists, `~/.gizzstream/`) is kept safe across update and
   rollback, with the git facts checked.
3. Exact commands for H1's and H3's throwaway branches, how to set `UPDATE_BRANCH` on the
   box for each, and how to delete them and set it back afterwards.
4. Exact commands for the owner to release to `stable`, and for a box to switch channel.
5. Exact Pi commands to deploy this build and to return to `main` afterwards.
