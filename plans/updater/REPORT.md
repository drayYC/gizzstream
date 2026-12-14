# Report: updater

## Built

- `timemachine/updater.py` and the command `gizzstream-update` (`--check`, `--apply`, `--recover`). The box follows the branch `stable`, restarts, goes back by itself if the new version fails, and repairs a cut-off update at the next start.
- `gizzstream-update.service` (new); `timemachine.service` runs the repair step before every start; `install_service.sh` installs both. Menu > Update code and the Stop hold use the new updater and show its progress. If the program's main loop fails, the program now ends with an error, so systemd restarts it.
- `test/test_updater.py` and `test/test_updater_texts.py`, an "Updates" section in `docs/Trixie Setup.md`, and corrections in four other docs and `agents/IMPLEMENTATION.md`.
- Verdicts: V1 passes (1218 tests, all 58 required keys, none skipped). On a busy Mac it can hit its 150 s limit; that happened once, and the retry passed. Code and tests were each reviewed, and the important finding of the test review is fixed. **Not shown yet:** nothing has run on a real box. H5, H1, H2, H3 and H4 are waiting for the owner, before the merge.

## Decisions made

D-1 to D-56 were made before the build and are in `AMENDMENTS.md`. Made during the build:
- D-57: a running update that is quiet for over 30 s no longer shows `Update failed`. Cost: in one rare double failure the screen says `Updating...` for up to 200 s.
- An update that first has to repair a cut-off one uses the recovery time limits (240 s in all, 180 s for pip).
- A failed write of the last record does not undo an update that was already confirmed good.
- If `~/.gizzstream/` or the lock cannot be used, no final state can be written; the screen then says `Update failed`.
- `install_service.sh` handles special characters in paths no better than before.

## Open findings

No known fault in the updater. Four small points in `test/test_updater.py` (`test-review-findings.md`, 2 to 5) stay open, because that file is locked once the approved check has run on it. They are worth doing in the next build that touches it:
- 2: one comment holds a spec number.
- 3: two tests start real processes inside a 1 s or 2 s limit, so a stalled computer could make them fail.
- 4: most tests really flush to disk, which costs time on a busy computer.
- 5: one test fails if pytest's temporary folder is inside a git repository.

## Brief's list

1. **States and screen texts.** `checking`: `Checking...`. `available`, `downloading`, `installing`: `Updating...`. `restarting`: `Restarting...` (may flash by unseen). `up_to_date`: `Up to date`. `offline`: `No network`. `failed`: `Update failed`. `rolled_back`: `Rolled back`. `done`: no text. Final texts stay for 5 s.
2. **User data.** The options file and the show lists are never written. In `~/.gizzstream/` the updater touches only its own five files. Going back uses `git read-tree` and a forced checkout, which change tracked files only; nothing is ever cleaned. An update is refused if a tracked file was edited or a new file would cover one of yours. Tests compare the files byte for byte after an update, a rollback and a recovery.
3. **Commands for the checks.** Tried in temporary clones, except those that need the box. [box] is `ssh drayensor@timemachine1.local`; [Mac] is your laptop. Deploy first (answer 5).
   - **Look** [box], version and state: `git -C ~/gizzstream log -1 --format='%h %s'; cat ~/.gizzstream/update.json`
   - **H1 branch** [Mac], used by H5 too: `cd ~ && git clone -b build/updater https://github.com/drayYC/gizzstream.git updater-throwaway && cd updater-throwaway && git switch -c throwaway-h1 && echo one > throwaway.txt && git add throwaway.txt && git commit -m "throwaway h1" && git push origin throwaway-h1`
   - **Point the box** [box]. Change `B=` to `throwaway-h1`, `throwaway-h3` or `stable`:
     `B=throwaway-h1; sudo systemctl stop timemachine; python3 -c "import json,os,sys;p=os.path.expanduser('~/.timemachine_options.txt');d=json.load(open(p));d['UPDATE_BRANCH']=sys.argv[1];json.dump(d,open(p,'w'),indent=1)" $B; grep UPDATE_BRANCH ~/.timemachine_options.txt; sudo systemctl start timemachine`
   - **H5 cut-off** [box]: `sudo systemctl kill -s KILL gizzstream-update; sudo systemctl restart timemachine`. Second restart: `sudo systemctl restart timemachine`
   - **H5 mistimed.** Look. If the box is still on the version you noted, start again at Update code. If it says `done`, add a commit [Mac], note the box's version again, then repeat: `cd ~/updater-throwaway && git switch throwaway-h1 && echo two >> throwaway.txt && git commit -a -m "throwaway h1 again" && git push origin throwaway-h1`
   - **H3 branch** [Mac], after H1 says `done`; then point the box at `throwaway-h3`: `cd ~/updater-throwaway && git switch -c throwaway-h3 throwaway-h1 && echo 'raise SystemExit("throwaway h3: stops at start")' > timemachine/main.py && git commit -a -m "throwaway h3" && git push origin throwaway-h3`
   - **H4 network.** Unplugging the router is safest. Or [box], off now and on again after 5 minutes: `sudo systemd-run --on-active=5min nmcli radio wifi on && sudo nmcli radio wifi off`. Do not cut the box's power meanwhile: Wi-Fi would stay off. This does nothing for a network cable.
   - **After a fail, copy** [box]: `cat ~/.gizzstream/update.json; git -C ~/gizzstream status | head -20; git -C ~/gizzstream log -3 --oneline; journalctl -u gizzstream-update -u timemachine -n 150 --no-pager`
   - **Clean-up**, also after a fail. Point the box at `stable`. Then [box]: `cd ~/gizzstream && git checkout build/updater && sudo systemctl restart timemachine`. Without this the box stays on a throwaway commit and refuses every later update. Then [Mac]: `cd ~/updater-throwaway && git push origin --delete throwaway-h1 throwaway-h3`, and delete the folder `~/updater-throwaway`.
4. **Release and channel.** Release, after the merge: `cd ~/dev/gizzstream && git fetch origin && git push origin origin/main:stable`. Channel: "Point the box" above, with any branch name. A box ahead of its branch gets `Update failed` until the branch catches up; so does your box on `build/updater` until you move `stable`. Merge with a merge commit, not a squash, or that box must be installed by hand again.
5. **Deploy and return** [box].
   - Deploy: `cd ~/gizzstream && git fetch && git checkout build/updater && ~/tm-env/bin/pip install -e . && source ~/tm-env/bin/activate && ~/gizzstream/timemachine/bin/trixie/install_service.sh && sudo systemctl restart timemachine`
   - Return to `main` as it is before the merge. `-f` drops hand edits to the program's files: `sudo systemctl stop gizzstream-update timemachine; rm -f ~/.gizzstream/update-in-progress.json; cd ~/gizzstream && git fetch && git checkout -f main && git pull && ~/tm-env/bin/pip install -e . && source ~/tm-env/bin/activate && ~/gizzstream/timemachine/bin/trixie/install_service.sh && sudo rm -f /etc/systemd/system/gizzstream-update.service && sudo systemctl daemon-reload && sudo systemctl restart timemachine`

**Deliberate breaks:** `breaks.md` has one or more for each of the 58 keys, with the test that failed.

**Risks** (spec section 10). These need Raspberry Pi Connect, and each needs bad luck: power lost in the instant that `updater.py` or the box's commands are being replaced, or while git's `HEAD` is written. A release with a mistake in `updater.py` can disable updating and recovery, so try such a release on your own box first. A good update is undone if the program needs over 180 s to start. Whoever can push to `stable` controls every box.
