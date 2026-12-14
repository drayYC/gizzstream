# Discovery: install, systemd, git, packaging

# Discovery notes: updater, area = install, systemd, git, packaging (complete)

No command was run. File facts come from reads of the repo at main = becbbae. External facts carry a URL. Anything marked "unverified" is from memory and the fetched pages did not confirm it.

## Brief claims checked
- `docs/Trixie Setup.md:57-61` clone + `pip install -e .` into `~/tm-env`: true. The code block is lines 58-62: clone at 59, `git checkout main` at 60, `pip install -e .` at 61. The venv is created at line 53 with `--system-site-packages`.
- Install script and unit (runs as installing user, `ExecStart=<venv>/bin/timemachine`, `Restart=on-failure`): true. `install_service.sh:24-25` fills the unit; `timemachine.service:20,25,27`.
- `update.sh` installs `git+https://github.com/eichblatt/deadstream.git@<tag>` into a new venv, user `deadhead`: true. `update.sh:65` reads the remote tag, `:120-121` makes a new `env_<date>` venv, `:136` pip-installs upstream. `update.service:6-7` uses `User=deadhead` and `/home/deadhead/timemachine/bin/update.sh`. Its `Requires=connect_network.service` (`update.service:3`) does not exist on Trixie.
- `update.sh` contains an API key: not re-checked. A grep for "api key" patterns found no match. The ARCHITECTURE.md:125 warning stands, so treat the file as secret-bearing. Nothing was printed.
- `timemachine/metadata/.gitignore` covers `*ids.json`, `*state.json`, `*.pkl`, year folders: true, with extras. It lists `18*`, `19*`, `20*`, `*ids.json`, `*.mp3`, `*.ogg`, `*.pkl`, `*state.json`. The root `.gitignore` adds `*_ids` (:4), `*.egg-info` (:10), `__pycache__/` (:7), `/build/` (:13), `timemachine/metadata/vcs/*` (:38), and `*mp3`, `*ogg`, `*wav` (:1-3).
- `requirements.txt` exists at the root: true, 19 lines. It differs from `setup.py` `install_requires`: it has `tox`, `pytest` and no `pulsectl`, `plexapi`, `setuptools<81`. "Changed `requirements.txt`" is therefore a weaker signal than "changed `setup.py`".
- A console script `gizzstream-update` does not exist yet, as expected. `setup.py:70-77` has 5 entries: connect_network, calibrate, serve_options, timemachine, timemachine_test_update.
- Nothing in my area contradicts the brief.

## 1. The install as it stands

**`timemachine/bin/trixie/install_service.sh`** (31 lines, `set -e`)
- `:12-15` refuses unless `$VIRTUAL_ENV` is set.
- `:16-19` refuses unless `$VIRTUAL_ENV/bin/timemachine` is executable. This is the order dependency: `pip install -e .` must run before the script, because the console script must exist. A second unit needs the same check on `$VIRTUAL_ENV/bin/gizzstream-update`. On a box that has not re-run `pip install -e .`, the existing check passes and the new one fails. The error text should say "re-run pip install -e ."
- `:21-22` `SCRIPT_DIR` and a hard-coded `TARGET=/etc/systemd/system/timemachine.service`. There is no loop, so a second unit means a parameterised target or a second block.
- `:24-25` `sed` replaces `__USER__`, `__HOME__`, `__VENV__` (from `$USER`, `$HOME`, `$VIRTUAL_ENV`), then `sudo tee`. The `|` delimiter assumes no `|` in the paths.
- `:28-30` `sudo systemctl daemon-reload`, then `enable timemachine.service`. It never starts the service. The echo text names only `timemachine`.
- A oneshot update unit should not need `enable`. It is started on demand. If it has no `[Install]` section, `systemctl enable` fails or warns. Decide this when designing.

**`timemachine/bin/trixie/timemachine.service`** (31 lines)
- `:14-16` `Wants=network-online.target`, `After=network-online.target sound.target`.
- `:19-21` `Type=simple`, `User=__USER__`, `WorkingDirectory=__HOME__`.
- `:23` `Environment=PYTHONUNBUFFERED=1`.
- `:25` `ExecStart=__VENV__/bin/timemachine`.
- `:27-28` `Restart=on-failure`, `RestartSec=5`.
- `:31` `WantedBy=multi-user.target`.
- There is no `TimeoutStopSec`, no `StartLimit*`, and no `KillMode`, so all are defaults (see item 3). The header comment (`:3-5`) says "Do not copy this file by hand", so a new unit file should repeat it.
- The unit has no `HOME=`, and none is needed. `User=` sets it (item 3).

**Old units.** `timemachine/bin/timemachine.service` and `update.service` are upstream's and untouched. `setup.py:79-90` ships them via `scripts=[...]` (including `update.sh`, `update.service`). The new unit must NOT be added to `scripts=`, because `scripts` copies files into `<venv>/bin` on a normal install.

**`docs/Trixie Setup.md`** (149 lines). Structure:
- `:1-5` title and intro.
- `:7-17` "What changed vs. the original instructions" table.
- `:19-33` "Pin map".
- `:35-101` "Setup", numbered steps 1-7. Step 7 (`:76-98`) is the service install and day-to-day commands. Line 92 says `sudo systemctl restart timemachine  # restart after a git pull`.
- `:100-101` "Not yet adapted for Trixie: ... `update` ... so the menu's **Update code** does nothing yet." This is now false and must be removed or reworded. It is outside the brief's doc list (the brief only says to add an "Updates" section).
- `:103-120` "gizzstream additions".
- `:122-149` "Playing on Sonos", the last section.
- An "Updates" section fits as a new `##` between "Setup" (ends :101) and "gizzstream additions" (:103), or after "Playing on Sonos". Putting it right after Setup keeps it next to the service steps. It follows the Sonos section's style: a numbered list, then "What to expect:".
- Step 4 (`:57-62`) says "so `git pull` takes effect without reinstalling". After this build, a detached HEAD means `git pull` no longer works on the box. The Updates section should say so.
- The doc uses ✅ markers for hardware-tested steps. Updates should carry none until H1-H4 pass.

## 2. What is written inside the clone, and git's view

Clone = `~/gizzstream`. `config.DB_PATH` = `timemachine/metadata` (`config.py:12-13`; `GD.py:37`).

| Written when | Path | Git view |
|---|---|---|
| runtime | `metadata/<coll>_ids/ids_<period>.json`, plus mkstemp temp `*.json` in the same dir (`Archivary.py:110-132`) | ignored (`*_ids`) |
| runtime | `metadata/<year>/<month>/<id>.json`, per-show metadata (`Archivary.py:1069`, `:1128`, `:1872`, `:2021`; Phishin and IA) | ignored (`18*`/`19*`/`20*`) |
| runtime | `metadata/etree_state.json` (`livemusic.py:127,193,200`), `georgeblood_state.json` (`m78rpm.py:99,150`) | ignored (`*state.json`) |
| runtime | `metadata/vcs/*` | ignored (root :38). Nothing in `timemachine/*.py` references it. |
| runtime | `*.pkl` | ignored. No pickle code was found in `timemachine/*.py`, so this is legacy. |
| import time | `__pycache__/` in every package dir, including `metadata/` | ignored |
| install time | `timemachine.egg-info/` in the repo root. The `Glob` found none locally, so it is absent on this Mac. | ignored (`*.egg-info`) |
| install time | `build/` (possible with some editable modes) | ignored (`/build/`) |
| test | `.pytest_cache`, `.tox` | ignored |

- Outside the clone: `~/.timemachine_options.txt`, `~/.screen_desc`, `~/.knob_sense`, `~/.etree_collection_names.json` (`Archivary.py:682,717,1746`). There is no `~/.gizzstream` code yet (grep found none), so `update.json`, `healthy` and the lock file are all new.
- `Archivary.py:1255` and `:930-937` write next to user media, not in the clone. The `Archivary.py:1461` write is `path`, which I did not trace.
- No code in the package writes `timemachine/.latest_tag`. It is tracked (`v1.4.7`, read by `setup.py:4-5` and `controls.py:728`, `utils.py:80`). The updater will never change it, so the package version stays `1.4.7` across updates.
- **Not ignored:** any stray file in `timemachine/metadata/` root (such as `x.tmp`, as the orchestrator found) and any other new untracked file. The code writes none today, as far as I can tell. Its temp files go inside `*_ids`.
- Consequences:
  - For "local edits" use `git status --porcelain --untracked-files=no`, or filter `??` lines. Tracked modifications mean a real edit. Untracked files are not edits. Default porcelain shows `??` untracked entries and omits ignored ones unless `--ignored` is given (https://git-scm.com/docs/git-status).
  - With `--untracked-files=no`, a stray untracked file never causes a false refusal, but it can still make checkout fail (below). Use `--no-optional-locks status` if it can run beside the app. Status refreshes the index and takes `index.lock` (same page).
  - **Checkout and collisions** (https://git-scm.com/docs/git-checkout). By default an untracked file in the way makes the checkout fail. `-f` clobbers it. Ignored files are overwritten silently by default (`--overwrite-ignore` is the default; `--no-overwrite-ignore` aborts). Ignored user data can be clobbered only if the new tree tracks a file at exactly that path. Today's tracked paths in `metadata/` are `set_breaks.csv`, `silence*.ogg`, `timezones.txt`, `__init__.py` and `.gitignore`. A future commit that tracks e.g. `etree_state.json` would be overwritten silently. `--no-overwrite-ignore` turns that into a failure, which is safer.
  - Never use `-f`, `reset --hard` or `clean` in the updater.
  - Tracked files that the box edits: none found at run time. `docs/Trixie Setup.md:69` says `calibrate` rewrites `~/.screen_desc` in HOME, not in the clone.
  - Rollback is a checkout of the old SHA. The same rules apply: ignored data stays, and an untracked collision aborts.
- `.gitignore:1-3` `*mp3`, `*ogg`, `*wav` also ignore any new `.ogg` file. Silence files are tracked only because they were force-added.

## 3. systemd facts (Trixie ships systemd 257; the versions below are from the latest docs. Not verified against 257 specifically.)
- **oneshot start timeout.** The default is disabled for `Type=oneshot` ("except when Type=oneshot is used, in which case the timeout is disabled by default"). The manager default for other types is 90 s (https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html, https://www.freedesktop.org/software/systemd/man/latest/systemd-system.conf.html). Do not set `TimeoutStartSec` below pip + 180 s. If one is set, it kills the update mid-way. The unit sits in the "starting"/activating state until the program ends. Without `RemainAfterExit` it never shows "active". It goes inactive when done, so `systemctl is-active gizzstream-update` is not a "done" signal. Use `update.json`.
- **`--no-block`.** The job is only verified and enqueued, and systemctl returns at once (https://www.freedesktop.org/software/systemd/man/latest/systemctl.html). Plain `start` on a oneshot would block the caller until it exits, which is minutes. The classic UI must use `--no-block`, as the brief says.
- **Does the job survive the restart of `timemachine.service`?** `KillMode=control-group` by default: stop kills only that unit's cgroup (https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html). Unrelated units are not touched. The document does not state the cross-unit case in words, but it follows from the cgroup scope. Do not add `PartOf=`, `BindsTo=` or `Requires=` on `timemachine.service` to the update unit. That would stop it with the app. Starting the update from the app via `sudo systemctl start --no-block` hands the job to PID 1, so the update lives in its own cgroup and outlives the app.
- **`User=`.**
  - HOME, LOGNAME and SHELL are set when `User=` is set. USER is always set.
  - PATH is fixed at `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin` (https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html). The venv's `bin` is NOT on PATH, so call `<venv>/bin/pip` and `git` by plain name (`/usr/bin/git` is on PATH) and use absolute venv paths.
  - `NoNewPrivileges` defaults to false, so `sudo` works inside the unit. Do not add `NoNewPrivileges=yes` or `ProtectSystem` to the update unit. It needs passwordless sudo and no tty. This is unverified on a real box; the `H1` check covers it.
  - Add no `DynamicUser`, because it forces NoNewPrivileges.
- **Start limit.** Defaults are `DefaultStartLimitIntervalSec=10s` and `DefaultStartLimitBurst=5` (system.conf page above). With `RestartSec=5` (`timemachine.service:28`) a start-time crash makes at most about 2 starts per 10 s window, so the limit is never reached. The service crash-loops forever every ~5 s and shows `activating (auto-restart)`. Manual starts also count towards the limit. If the limit is hit, `systemctl restart` is refused ("start request repeated too quickly"). `systemctl reset-failed <unit>` clears the counter (https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html and systemctl page). The rollback restart sequence should call `reset-failed timemachine` first. A manual restart does not clear it by itself.
- **`is-active` output.** The docs describe `activating` as "Changing from inactive to active". They do not mention `auto-restart`. From memory (unverified): during `RestartSec` a service reports ActiveState `activating`, SubState `auto-restart`, and `is-active` prints `activating` with a non-zero exit. A crash-looping service is therefore `active` only briefly at best. The health wait must require BOTH an `active` result and the `healthy` file naming the new SHA, and must remove a stale `healthy` file before restarting. Otherwise a crash-looping box that wrote the mark once, or a repeated update to the same SHA, passes falsely.
- **Network-online.** `After=network-online.target` alone orders it, and `Wants=` pulls it in (`timemachine.service:15-16`). Ordering is only useful at boot. The update unit starts long after boot, from the menu, so ordering does not matter for normal use. It matters only if a future caller starts it at boot. Do not use `Requires=network-online.target`. `--check` handles "No network" itself.
- **Stop with SIGTERM ignored.** `timemachine.service` sets no `TimeoutStopSec`, so 90 s applies. After it, `SIGKILL` is sent (`SendSIGKILL` default yes). A blocking `systemctl restart` can therefore take up to 90 s. `grep` finds no `signal.signal`/`SIGTERM` handler in `timemachine/*.py`, so SIGTERM kills Python at once unless a non-daemon thread or C code blocks it. This is a point for the other discoverers. The 180 s health wait must start after `restart` returns, or be counted from before it.
- Note `livemusic.py:999` uses `os.execv`, which keeps the same PID, and `livemusic.py:524` uses `sudo service timemachine restart` (the Artist/Speaker restart). `service` is the SysV wrapper for systemctl.

## 4. git facts
- **`git ls-remote origin <pattern>`.** Output is `<oid>\t<ref>`. The pattern is a glob matched against the ref tail, from the start or from a `/` separator. So `stable` DOES match `refs/heads/foo/stable`, but not `refs/heads/unstable` (https://git-scm.com/docs/git-ls-remote). Use `git ls-remote origin refs/heads/stable` (full name). Add `--refs` to drop peeled `^{}` lines. Parse the first column of exactly one line whose ref equals `refs/heads/stable`.
- **Exit codes.** With the remote reachable and no matching ref, the exit is 0 with empty output; `--exit-code` makes it 2 (same page). Failure to reach the remote (DNS, offline, HTTP error) exits 128 from memory (unverified, standard git `fatal:` exit). So "no network" = non-zero other than 2. "Branch missing" = empty output with 0 (or 2 with `--exit-code`). The brief folds both into "could not check", so only the message differs.
- **Credentials.** `GIT_TERMINAL_PROMPT=0` stops terminal prompts (https://git-scm.com/docs/git). In a unit there is no tty, so git fails instead of hanging in most cases. Set it anyway, with `GIT_ASKPASS=true` or `echo` for helper prompts. The repo is public over HTTPS (`.git/config:9`), so no credentials are needed today. If the owner makes it private the box would fail as "could not check". Apply the 15 s timeout in the subprocess (`timeout=15`), not in git. For `git fetch` use `-c http.lowSpeedLimit` / `http.lowSpeedTime` as well. `.git/config:14-15` sets `http.postBuffer` only.
- **`git fetch origin stable`.** Clone fetch refspec is `+refs/heads/*:refs/remotes/origin/*` (`.git/config:10`). The command with an explicit branch writes `FETCH_HEAD` and opportunistically updates `origin/stable`. Use `git rev-parse FETCH_HEAD` or `origin/stable` after. If the ref was not fetched it fails with exit 128. Verify the object with `git rev-parse --verify <sha>^{commit}`.
- **`git merge-base --is-ancestor <HEAD> <new>`.** 0 = ancestor, 1 = not, other = error (https://git-scm.com/docs/git-merge-base). Treat other as failure, not "diverged". The same ancestry test can cover "new tip == HEAD" (exit 0), so check equality first.
- **`git status --porcelain`.** See item 2. It takes an optional index lock for the refresh. `--no-optional-locks` avoids it.
- **`checkout --detach <sha>`.** See item 2. The command is `git checkout --detach <sha>` (documented). `git switch --detach` is the modern equivalent.
- **`safe.directory`.** Git refuses repos owned by another user. When the same user owns the clone and runs git (the unit has `User=<owner>`) there is no check failure. Danger case: running the updater as root or with `sudo` on a user-owned clone. The updater's own `sudo` calls must be only `systemctl`, never git. This is from memory and is unverified; the page fetched was truncated before the section.
- **Stale `.git/index.lock` after power loss.** From memory (unverified): git fails with "Unable to create '.git/index.lock': File exists" and exit 128, and does not clean it. Power loss during a checkout leaves a half-updated worktree with the old HEAD. A box that loses power during `apply()` can be stuck: every later `check/apply` fails. Behaviour question below.
- Also: `.git/config` here is the Mac clone. The box clone's config is not visible to me.

## 5. pip and packaging
- **No `pyproject.toml`** (the glob found `tox.ini`, `test/conftest.py`, no `pyproject.toml`/`setup.cfg`/`MANIFEST.in`). pip then uses `setuptools>=40.8.0` and `setuptools.build_meta:__legacy__` (https://pip.pypa.io/en/stable/reference/build-system/). With the default build isolation, pip creates a temp env and installs the build requirements from the index, so `pip install -e .` needs network or a cached `setuptools` (and `wheel`) even with `--no-deps`. The page does not say "from the index" in words, but isolation installs requirements, so there is no other source. `--no-build-isolation` skips that and needs `setuptools` and `wheel` in the venv. `setup.py:46,49` makes `setuptools<81` and `wheel` runtime requirements, so they are in the venv after a first install, so `--no-build-isolation` works offline today. Evaluating that choice is part of the design. `--no-index` stops index access (https://pip.pypa.io/en/stable/cli/pip_install/).
- **Rollback with no network.** If the update's pip step failed because the network died, the rollback "re-run pip if it had run" (brief ruling 2) will fail the same way. Because the editable install keeps the old state already installed unless pip actually replaced it, a failed pip leaves the old install, so the rollback pip may be unneeded. When pip succeeded for the new version and then the health check failed, the rollback pip needs the build env again. Options: use `--no-build-isolation`, or skip rollback pip when the dependencies are unchanged in that direction.
- **Editable install and console scripts.** The setuptools doc says new entry points, dependencies or metadata need "a fresh 'editable' re-installation" (https://setuptools.pypa.io/en/latest/userguide/development_mode.html). So `gizzstream-update` does not exist on a box until `pip install -e .` runs after the commit that adds it. That is why the brief's deploy command (`pip install -e .`) comes first. After that, `git checkout` of any other commit leaves `<venv>/bin/gizzstream-update` in place. The wrapper is a file in the venv, and a rollback checkout does not remove it. A reinstall of the OLD commit (rollback pip) would not remove it either, because pip does not uninstall entry points that disappeared, and the old reinstall replaces the dist-info in place, which drops the old script record (from memory, unverified). A rollback to a commit with no `gizzstream-update` could leave the updater unable to run if pip uninstalls it. Test this with the fake pip: does the entry point survive a pip reinstall of a commit that lacks it? Real pip: reinstalling the same dist name uninstalls the previous files first, which removes the old wrappers. So rolling back to becbbae (no updater) with a real `pip install -e .` DOES delete `gizzstream-update` (high confidence; unverified here). A box that rolled back to a pre-updater commit then loses its update tool. The brief's `stable` currently points at such a commit (becbbae), so test the bootstrap and rollback of the first update.
- **`import timemachine` resolves to the clone.** In an editable install, `setup.py:16-22` maps four packages to directories inside the clone, so the editable finder or `.pth` points into `~/gizzstream`. The console script entry `timemachine.updater:main` imports the clone's code. A checkout therefore changes the code the next run of `gizzstream-update` uses, including in the middle of one run (modules already imported stay old in memory, lazily imported ones come from the new tree). Import everything the updater needs at its start, or run `git` and `pip` via subprocess only. For new files, a non-strict editable install picks up new modules without reinstall (setuptools page: "allowed so you can iteratively create new Python modules"). Strict mode would not. The `timemachine/updater.py` file will appear after the checkout, but the wrapper needs the reinstall first.
- **`distutils` in `setup.py:2`** (`from distutils.util import convert_path`). The stdlib `distutils` is gone in Python 3.12+ (Trixie has 3.13), but setuptools ships a vendored copy, enabled by default since 60.0.0 (https://setuptools.pypa.io/en/latest/deprecated/distutils-legacy.html). Line 1 imports `setuptools` first, which installs the shim, so line 2 works. This only works while the build env's setuptools provides it. In the isolated build env pip installs a recent setuptools. Moving the `convert_path` import above `from setuptools import setup` would break. `setup.py:4` also uses a relative path, so `pip install -e .` must run with the clone root as cwd (pip does `cd` into the project). The `print(...)` at `:6` adds a line to the pip output. Do not touch these lines (unneeded for the brief).
- **setup.py edits for this build:** add `"gizzstream-update=timemachine.updater:main"` to `console_scripts` (`:70-77`). Do not add the unit to `scripts=` (`:79-90`). Changing `setup.py` also makes the "pip only when setup.py or requirements.txt changed" test true for the build commit itself, so the first update from a pre-updater box would run pip. That is by design for this build only.

## Risks and traps
1. `stable` pattern match: a loose `ls-remote origin stable` also matches `refs/heads/*/stable`. Use `refs/heads/stable`.
2. Stale `healthy` file: a leftover mark naming the new SHA gives a false pass. Remove it before restart. Crash-loops show `activating`, not `active`.
3. `systemctl restart` refused after a start-limit hit: not reachable with `RestartSec=5` for a start-time crash, but possible after repeated manual restarts (menu presses). Call `reset-failed` first.
4. Real `pip install -e .` of the old commit removes `gizzstream-update` when rolling back to a commit without it. The first update on a box from `stable`=becbbae to this build ends at a commit that has it, so only a rollback across the boundary is affected. Test it.
5. Rollback pip needs network for build isolation. A failed update because the network died also fails the rollback pip. A rollback should try `--no-build-isolation` (the venv already holds setuptools and wheel).
6. Detached HEAD: `git pull` in docs step 7 and the Sonos block (`:92`, "restart after a git pull") no longer apply. The existing Setup doc says `git checkout main` at `:60`; the box will be detached after the first update.
7. Power loss mid-checkout: half-updated tree plus stale `index.lock`. Nothing in the brief covers recovery.
8. Mid-run code change: the editable install means the checkout changes the updater's own source while it runs. Imports are cached, but a late `import` of a submodule gets the new tree. Keep it in one module with early imports.
9. `install_service.sh:16-19` blocks the install on a box that has not re-run pip. The brief's deploy command handles this, but the REPORT must say "pip first".
10. `update.sh` and `update.service` are shipped by `setup.py:79-90` `scripts=`. `pip install -e .` copies them into `<venv>/bin` as scripts (this existing behaviour is unchanged by the build). `update.service` and `update.sh` are not installed in `/etc/systemd/system` on Trixie.
11. `timemachine/metadata/` root accepts untracked stray files from users (e.g. `x.tmp`). They do not count as local edits under `--untracked-files=no`, but they would stop a checkout that wants to create a tracked file of the same name.
12. Sudo: the update unit needs passwordless sudo for `systemctl restart/reset-failed timemachine`. On a box with a custom sudoers rule restricted to some commands this fails. The brief says the default passwordless applies.

## Open questions
- (behaviour) Stale `.git/index.lock` at start: refuse and say `failed`, or remove the lock when no git process runs? The brief says nothing.
- (behaviour) A failed `check` must tell "no network" from "branch missing". `ls-remote` exit 0 with empty output means the branch is missing. The brief's states have no separate "branch missing" (it is folded into `offline`). Is that the intended text on screen ("No network")?
- (behaviour) Does `git status` untracked-file handling count a stray non-ignored file in `timemachine/metadata/` as "local edits"? Tracked modifications only, or also untracked? Recommend tracked only, plus abort if checkout itself fails untracked-collision (then roll back nothing and say `failed`).
- (behaviour) Rolling back across a commit that lacks the console script (item 5): accept, or skip rollback pip when only the entry point set changes?
- (behaviour) Is the oneshot update unit installed with `enable` (needs an `[Install]` section) or not enabled at all? `install_service.sh:29` enables only `timemachine.service`.
- (implementation detail) Parameterise `install_service.sh` with a loop or helper function for both units, with the venv check for `gizzstream-update`.
- (implementation detail) Set `Environment=GIT_TERMINAL_PROMPT=0` and `PYTHONUNBUFFERED=1` in the new unit.
- (implementation detail) Use `--no-build-isolation` for the pip call, or default. Offline H4 only covers `check`, not pip, so the choice is untested on hardware.
- (implementation detail) Where the 180 s health wait starts, given `systemctl restart` can block up to 90 s on a SIGTERM-resistant process.

Sources:
- https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd-system.conf.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html
- https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html
- https://www.freedesktop.org/software/systemd/man/latest/systemctl.html
- https://git-scm.com/docs/git-ls-remote
- https://git-scm.com/docs/git-merge-base
- https://git-scm.com/docs/git-checkout
- https://git-scm.com/docs/git-status
- https://git-scm.com/docs/git
- https://pip.pypa.io/en/stable/reference/build-system/
- https://pip.pypa.io/en/stable/cli/pip_install/
- https://setuptools.pypa.io/en/latest/userguide/development_mode.html
- https://setuptools.pypa.io/en/latest/deprecated/distutils-legacy.html

Files (absolute): /Users/drayensor/dev/gizzstream/timemachine/bin/trixie/install_service.sh, /Users/drayensor/dev/gizzstream/timemachine/bin/trixie/timemachine.service, /Users/drayensor/dev/gizzstream/timemachine/bin/update.service, /Users/drayensor/dev/gizzstream/timemachine/bin/update.sh, /Users/drayensor/dev/gizzstream/setup.py, /Users/drayensor/dev/gizzstream/requirements.txt, /Users/drayensor/dev/gizzstream/docs/Trixie Setup.md, /Users/drayensor/dev/gizzstream/.gitignore, /Users/drayensor/dev/gizzstream/timemachine/metadata/.gitignore, /Users/drayensor/dev/gizzstream/timemachine/.latest_tag
