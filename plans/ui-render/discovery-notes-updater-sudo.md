# Discovery: ui-render ruling 10 (updater sudo fix)

Read-only. Nothing was run on a Pi, and I did not read `/etc/sudoers.d`, so the sudoers behaviour below comes from docs, not from the box.

## Brief claims checked

| Claim | Result |
|---|---|
| `updater.py:369` `sudo systemctl restart timemachine` | holds. `restart = ["sudo", "systemctl", "restart", SERVICE]`, with `SERVICE = "timemachine.service"` (`updater.py:23`). |
| `updater.py:395` | holds. `_after_a_cut`: `self._exec(["sudo","systemctl","restart",SERVICE], RESTART_LIMIT)`. |
| `updater.py:431` | holds. `_finish_going_back`: same restart command. |
| `updater.py:528` | holds. `_leave_for_recovery`: `["sudo","systemctl","restart","--no-block",SERVICE]`. |
| `follow_update` runs `sudo systemctl start --no-block gizzstream-update` | holds, at `updater.py:758`. The unit name has no `.service`. |
| The updater runs as the owner's user, without a terminal | holds. `gizzstream-update.service:18` has `User=__USER__`, and `Type=oneshot`. `timemachine.service:20` also has `User=__USER__`. Nothing in the repo runs either as root. |
| Log shows "sudo: a password is required" | differs for the menu path. `follow_update` passes `stdout=DEVNULL, stderr=DEVNULL` (`updater.py:758`) and logs nothing, so the menu's own sudo failure leaves no trace. The restarts inside the update unit do inherit stderr, so sudo's message does reach `journalctl -u gizzstream-update`. See item 4. |
| "The updater fails fast with `sudo -n`" | not yet true. No `-n` appears anywhere in the repo (grep over `*.py`, `*.sh`, units). |
| `/etc/sudoers.d/` holds `010_at-export`, `010_dpkg-threads`, `010_global-tty`, `010_proxy` | not checkable from the repo. |

Other brief claims in my area (`install_service.sh` path, `docs/Trixie Setup.md` "Updates"): both exist. The doc says to re-run the installer only under "When a release changes a unit file" (`Trixie Setup.md:192-198`), with no sudoers text yet.

## 1. Every `sudo` in the repo

**On the update path (ruling 10).**
- `updater.py:758` `["sudo","systemctl","start","--no-block","gizzstream-update"]`, run by `follow_update`.
  - Called from `livemusic.py:452` (`run_update_screen`). That is reached from the Menu's "Update code" (`livemusic.py:1082-1083`) and from the Stop hold (`livemusic.py:473`).
  - It runs as the program's user, from `timemachine.service` with `User=`.
- `updater.py:369`, `:395`, `:431`: `["sudo","systemctl","restart","timemachine.service"]`.
- `updater.py:528`: `["sudo","systemctl","restart","--no-block","timemachine.service"]`.
  - These four run inside `gizzstream-update --apply`, which is started by systemd as `User=<owner>`. They are not root.
- `updater.py:633`: `["systemctl","show",SERVICE,"--property=ActiveState,NRestarts,MainPID"]`. It has no sudo and needs no rule.

**Other sudo in the Trixie / UI path, not covered by the brief.**
- `livemusic.py:1091` `os.system("sudo poweroff")` (menu Shutdown).
- `livemusic.py:1097` `os.system("sudo reboot")` (menu Restart).
- `livemusic.py:548` and `m78rpm.py:518` `sudo service timemachine restart` (the Month long-press that switches to 78 RPM).
- `config.py:198` and `:200`: `sudo bash -c "echo default-on > /sys/class/leds/led1/trigger"` and the same with `none`. Both run in `load_options`, except on Ubuntu.
- `GD.py:185` and `:191`: `sudo service pulseaudio stop` / `restart`, when `GDPlayer` is built.
- `Archivary.py:917-937`: `sudo rm/touch/mv/find/cat`.
- `utils.py:145` and `:147`: `sudo mkdir /mnt/usb` and `sudo mount ...`.
- `bluetoothctl.py:44`: `sudo rfkill unblock bluetooth`.
- `calibrate.py`: `sudo reboot`, `sudo rm`, `rfkill`, `ifconfig`.
- `connect_network.py` and `serve_options.py`: `sudo service ...`, `iwlist`, `killall`, `mv`, `chown`, `reboot`.
- Upstream shell scripts `bin/services.sh`, `bin/update.sh`, `bin/make_image.sh`. These are not used on Trixie.

**What each does on a password prompt.**
- The `os.system` calls have no `-n` and no stdin from a tty. They fail with "a terminal is required" or "a password is required" and return non-zero. The return code is ignored, so there is no visible effect except that the action does not happen.
- `run_command` sets `stdin=DEVNULL` and `start_new_session=True` (`updater.py:74-75`), so sudo can never prompt. It exits 1 at once. It does not hang until `START_LIMIT`.
- Without `-n`, sudo reads the password from the tty if there is one, else it fails. Adding `-n` mainly makes the failure explicit and uniform.

**Stays unfixed by the brief's rule:** menu Shutdown and Restart, the Month 78 RPM switch (`service timemachine restart`), the LED commands, pulseaudio and the others. Unless the owner has a separate rule, these still depend on a recent sudo timestamp (`010_global-tty`). The brief's rule covers exactly four command lines (see item 2).
- `systemctl restart timemachine` and `service timemachine restart` are different command lines to sudoers.
- Shutdown and Restart matter for the gift box. Tell the owner they remain broken after a cold boot, if they are broken today.

## 2. Command lines the sudoers rule must match

Built in `updater.py` as literal lists. No shell is involved, so argv is exactly what sudo sees. The updater passes `sudo` and `systemctl` unqualified, resolved by PATH.

| # | argv after `sudo` | Source |
|---|---|---|
| 1 | `systemctl start --no-block gizzstream-update` | `updater.py:758`. The name has no `.service` suffix. |
| 2 | `systemctl restart timemachine.service` | `updater.py:369`, `:395`, `:431`. Has the `.service` suffix. |
| 3 | `systemctl restart --no-block timemachine.service` | `updater.py:528` |

- `--no-block` comes before the unit in #1 and #3. The argument order must be matched exactly.
- Unit-name suffixes differ between #1 and #2/#3. The rule must list each form the code uses, or the updater lines must be unified in the same change.
- `gizzstream-update.service` is the installed name (`install_service.sh:36`).
- If the build changes the argv, for example adding `-n` or `/usr/bin/systemctl`, `updater.py` and the rule must stay in step.

## 3. `timemachine/bin/trixie/install_service.sh` (41 lines)

**Shell options.** `#!/bin/bash`, `set -e` only (line 11). There is no `-u` and no `pipefail`.

**Steps.**
1. Lines 13-24: refuse (exit 1, message on stdout) if `$VIRTUAL_ENV` is unset, or if `$VIRTUAL_ENV/bin/timemachine` or `$VIRTUAL_ENV/bin/gizzstream-update` is not executable.
2. Line 26: `SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"`.
3. Lines 28-33: `install_unit`. It runs `sed` with `s|__USER__|$USER|g`, `s|__HOME__|$HOME|g` and `s|__VENV__|$VIRTUAL_ENV|g`, then `| sudo tee "$target" > /dev/null`, then echoes.
4. Lines 35-36: install `timemachine.service`, then `gizzstream-update.service`.
5. Line 38: `sudo systemctl daemon-reload`.
6. Line 40: `sudo systemctl enable timemachine.service`.
7. Line 41: echo.

**User and paths.**
- The user comes from `$USER`, the home from `$HOME`, the venv from `$VIRTUAL_ENV`. It does not use `id -un` or `$SUDO_USER`. Under `sudo ./install_service.sh`, `$USER` would be root, so it must be run unprivileged. The doc already says so.
- `$USER` and `$VIRTUAL_ENV` are put inside a sed replacement with `|` as the delimiter. A `|`, `&` or `\` in a path would corrupt it. `$VIRTUAL_ENV` can be a path with spaces or dots, which is covered by tests.

**Quoting.** `$target`, `$SCRIPT_DIR/$1` and the sed expressions are double-quoted. The rest are literals.

**sudo.** Only `sudo tee` plus `sudo systemctl daemon-reload` and `enable`. It uses no `-n` and runs interactively, so the owner types a password during install over SSH.

**Failure mid-way.**
- `set -e` stops at the first failing command.
- `sed ... | sudo tee`: the pipeline's status is `tee`'s, so a `sed` failure is not caught. A failing `sed` would write an empty or partial unit with exit 0.
- Units are written non-atomically by `tee` directly onto the final path. An interrupt can leave a truncated unit.
- A failure after `timemachine.service` is written but before `daemon-reload` leaves new files on disk and old ones loaded.

**Re-run safety.** Yes. It overwrites both units, and `enable` is idempotent. Re-running is already the documented way to refresh units (`Trixie Setup.md:192-198`). Adding a sudoers step keeps that true if the file is installed whole.

**Placeholders.** `__USER__`, `__HOME__` and `__VENV__` only (tested at `test_updater.py:2389`).

## 4. How failure of those sudo calls is handled and logged now

**Menu path, `follow_update` (`updater.py:739-784`).**
- It runs `run(["sudo","systemctl","start","--no-block","gizzstream-update"], START_LIMIT=10, stdout=DEVNULL, stderr=DEVNULL)`.
- `started.returncode == 0` means `unit_started` is true.
- `TimeoutExpired` or `OSError` gives `unit_started = False`.
- If it did not start: `hold("Update failed")`, which shows the text and sleeps 5 s (`FINAL_TEXT_SECONDS`), then it returns `"failed"` at once (`updater.py:762-764`). It writes no file and takes no lock.
- So `sudo -n` exiting 1 (a password is required) gives `Update failed` straight away, after "Checking...". `update.json` is not touched.
- Nothing is logged and sudo's stderr is thrown away. There is no log line anywhere for the menu path, so the brief's "log: sudo: a password is required" does not exist today for the menu. It was probably seen from the update unit's journal or by hand. For "logs why", `follow_update` needs a capture of stderr plus a `log()` or logger line.
- The caller `run_update_screen` (`livemusic.py:448-455`) logs only exceptions. A final `"failed"` is just returned.
- `show_update_status` (`livemusic.py:439-445`) breaks "Update failed" into `Update\nfailed`.
- `livemusic.py:1085`: `restart_expected = result not in ("up_to_date","offline","failed")`. A `failed` return is treated as no restart expected, which is right.
- Without `-n`, a missing rule gives the same `Update failed`, because stdin is DEVNULL and sudo cannot prompt. The difference is only a possible tty prompt when a timestamp or tty exists. A cached timestamp (`010_global-tty` shares it over SSH) lets it pass. That explains why unit 1 worked after an SSH sudo.

**In-unit restarts (`_exec`, `updater.py:251-269`).**
- It runs `self.run(args, timeout, **popen)` with no stderr redirect, so sudo's message goes to the unit's journal.
- Return code `!= 0` gives `Outcome(code, "", "exit code N")`.
- `TimeoutExpired` gives `"timed out"`. `OSError` gives `"could not be run"`.
- `log(f"{label(args)}: {how or 'ok'}")` is the log line. `label()` (`updater.py:127-130`) for a sudo command returns `args[1:3]` joined, so today the log says `systemctl restart: exit code 1`.
- **If `-n` is added, `label` breaks.** It would log `-n systemctl: exit code 1`. It needs to skip the flag.
- `_must` raises `StepFailed("The restart failed: exit code 1.")` for the line 369 restart. That goes through `_end_failed`, with stage `CHECKED_OUT`. It restores and reinstalls, then `_finish_going_back` tries the restart again (`updater.py:431`), which fails the same way. It writes `rolled_back` with the message "Restarting the earlier version failed too.", and the notice file.
- So with a missing rule, an update that got as far as the checkout would roll back. The new files are put back, but the old program is never restarted. Because the checkout happens before the restart, the sudoers failure is not detected early.
- Line 395 (`_after_a_cut`) and line 528 (`_leave_for_recovery`) ignore failures, via `_best_effort` or by checking the code only to change the state.
- The updater could check `sudo -n true` or `sudo -n -l <cmd>` before the checkout to fail early. That is a design choice for the owner, not decided here.

## 5. Tests that assert these command lines

All in `test/test_updater.py` unless noted. Adding `-n` to the argv changes the assertions below.

- **Fake dispatch**, `FakeSystem.__call__` (`test_updater.py:174-189`):
  - Line 182: `args == ["sudo","systemctl","restart",updater.SERVICE]`.
  - Line 184: `args == ["sudo","systemctl","restart","--no-block",updater.SERVICE]`.
  - Anything else is appended to `unexpected` and raises `AssertionError`. An argv with `-n` would hit that.
  - Line 186 `["systemctl","show",...]` is unaffected.
- **`name_of`** (`test_updater.py:117-120`) drops `"sudo"` only. With `-n` it would return `-n systemctl`. Every `world.calls_named("systemctl restart")` and `world.names()` check would then miss, or pass vacuously where it asserts absence. Examples are lines 538, 543 (the `limits` dict), 607, 628, 638, 646, 742, 767-801, 1004, 1046, 1201, 1288, 1500, 1556 and 1834. The helper must also drop `-n`.
- **Exact lists**:
  - 1064-1065: `[["sudo","systemctl","restart","--no-block",SERVICE]]`.
  - 1108: `[["sudo","systemctl","restart",SERVICE]]`.
  - 1346-1347: both forms.
  - 1803 and 1817: the same restart forms.
  - 2121: `CLICK = ["sudo","systemctl","start","--no-block","gizzstream-update"]`, used at 2168 as `(CLICK, 10)` and in the `TimeoutExpired(CLICK, 10)` case at 2241.
- `test_status_unit_never_starts` (2236-2249) already covers a non-zero exit, OSError and timeout. All show `["Checking...","Update failed"]` with `sleeps == [5]`. It would pass unchanged with `-n` as long as `CLICK` is updated. There is no stderr or logging assertion for the menu path.
- **Popen guard** (`test_updater.py:201-210`): the autouse fixture raises if a test runs `sudo`, `systemctl`, `pip` or `pip3`. A real `visudo` is not guarded.
- **Installer tests**, class `Install` (2398-2444):
  - PATH holds only symlinks to `sed`, `dirname`, `cat` plus a fake `sudo`. Any new non-sudo tool the script uses, such as `mktemp`, `install` or `id`, must be added to that symlink list (2424) or the script fails.
  - The fake sudo accepts only `tee /etc/systemd/system/<unit>`, `systemctl daemon-reload` and `systemctl enable timemachine.service`. Anything else exits 97 (2406-2414).
  - `test_install_service__installs_both_units...` (2447-2465) asserts the exact `sudo_calls()` list of 4 entries. It will break by design when sudoers steps are added.
  - The refusal tests (2480-2502) assert `sudo_calls() == []`, which constrains any new step to come after the prerequisite checks.
  - Tests also check the units' placeholders, spaces and dots in paths (2468) and that the script stays executable (2394).
- `test/conftest.py` has no sudo fake for the updater. Its lines 140-193 are about archive tests and `GDPlayer`.
- `test_updater.py:2690`: `app.os_calls == ["sudo poweroff"]`. This is the menu Shutdown path and is not changed by ruling 10.
- `test/test_updater_texts.py` uses fakes only.
- No test asserts the log line text for the sudo failure.

### External documentation (sudo 1.9.16p2, `visudo`, Debian)

- **Arguments** ([sudoers(5) manual](https://www.sudo.ws/docs/man/sudoers.man/)):
  - "If no command line arguments are specified, the user may run the command with any arguments they choose."
  - `""` means no arguments at all.
  - Arguments "must match those given by the user on the command line", with wildcards allowed or a regex between `^` and `$`.
  - Arguments are matched as one string, so a wildcard "will match across word boundaries".
  - So the rule must spell each full argv (for example `/usr/bin/systemctl start --no-block gizzstream-update`) with no wildcards. A path-only entry would allow any `systemctl` subcommand, which is root.
- **Escaping:** unless a regex is used, `,`, `:`, `=` and `\` must be escaped with a backslash in command arguments. The three command lines above contain none of them. Hyphens and dots are safe. Write the unit names exactly.
- **File names in `/etc/sudoers.d`:** `@includedir`/`#includedir` skips names that end in `~` or contain a `.`. Files are read in sorted lexical order, and for sudoers entries the last match wins. The name `gizzstream` has no dot, so it is read. A name such as `gizzstream.conf` would be silently ignored. Debian's default `/etc/sudoers` has `@includedir /etc/sudoers.d`. I did not verify that line here.
  - Because it sorts after `010_*`, a later entry in `gizzstream` overrides earlier ones for the same user. `010_global-tty` is probably only a `Defaults` line. I cannot see it.
- **Mode and owner:** the default mode is `0440`, and the owner must be uid 0. The sudoers page lists errors such as "owned by uid N, should be 0" and "world writable". The sudo.ws page I fetched does not state what sudo does with a bad included file. I recall that sudo rejects it with a parse warning and does not apply the rule. I could not verify that here.
- **`visudo -cf <file>`** ([visudo(8) on manpages.debian.org](https://manpages.debian.org/trixie/sudo/visudo.8.en.html)): `-c` checks syntax only. `-f` names the file. Exit 0 on success, 1 on error. `-s` adds strict mode (undefined aliases are errors).
  - The ownership and permission checks (`-O`, `-P`) are on by default only when no path is given. With `-cf <tmpfile>` the temp file's mode and owner are not checked, so the script must set `0440` and `root:root` itself, for example with `sudo install -m 0440 -o root -g root`.
  - `visudo -cf` needs read access to the temp file. A file made by the user can be read by the user, and `sudo visudo` also works.
- **`sudo -n`:** the sudoers page says the log entry is "a password is required" when "the `-n` option was specified but a password was required". That is the exact message the brief quotes. The `noninteractive_auth` option is off by default.
- **systemctl path** ([Debian package contents](https://packages.debian.org/trixie/all/systemd/filelist)): the trixie `systemd` package ships `/usr/bin/systemctl`, with no `/bin/systemctl` entry in the file list. On a merged-/usr system `/bin` is a symlink to `usr/bin`, so both resolve to the same file. Use `/usr/bin/systemctl` in the rule. I did not verify how sudo handles a rule that names one path when the caller resolved the other. `sudo systemctl` resolves through sudo's `secure_path`, which on Debian includes `/usr/bin`.
- **sudo version** ([Debian package page](https://packages.debian.org/trixie/sudo)): trixie ships `sudo 1.9.16p2-3+deb13u5`. This is the classic sudo.
- **sudo-rs** ([Debian security tracker](https://security-tracker.debian.org/tracker/rust-sudo-rs)): trixie has `sudo-rs 0.2.5-5` as an optional package. A third-party guide says it installs alongside the original under `-rs` names rather than replacing it. I found no source on what Raspberry Pi OS Trixie installs. It most likely follows Debian, so classic sudo, but `sudo --version` on the box settles it. sudo-rs reads `/etc/sudoers.d` too, but it is a rewrite and does not support everything. I did not verify its argument matching, so the rule should stay plain: literal paths and literal arguments, no regex.

## Open questions

1. **Does the box run classic sudo or sudo-rs?** Needs `sudo --version` on unit 1 (the owner or an executor must run it).
2. **Which of the three commands does the rule cover?** The brief says "exactly those systemctl command lines". Is `--no-block` listed as separate lines, with and without `.service` where used? Two forms of restart, one start.
3. **Should shutdown and restart be granted?** `poweroff` and `reboot` (`livemusic.py:1091`, `:1097`) are outside the brief. The owner needs to know they stay on the old behaviour.
4. **Where does `-n` go in the argv?** `sudo -n systemctl ...` changes `label()` and the test helpers (`name_of`, `FakeSystem`, `CLICK`). `label()` must skip flags.
5. **Is `Update failed` enough, or must the menu path log why?** Today stderr is discarded, so "logs why" needs a change in `follow_update`. `follow_update` runs in the program's process, so its logging would go to `timemachine`'s journal.
6. **Detect a missing rule before the checkout?** Today a missing rule is found only at the restart, after files are moved, causing a rollback that cannot restart (item 4). A pre-check such as `sudo -n -l ...` could fail early with `failed` and nothing moved. This needs the owner's decision.
7. **`$USER` in the rule.** The installer could use `id -un` rather than `$USER`, which is unset under some shells and wrong under `sudo`. A user name with a character that sudoers treats specially would be rejected by `visudo -c`.

## Security risks

- **Wildcards or a bare `systemctl` entry give root.** The rule must be literal full argv lines. If it lists `/usr/bin/systemctl` with no arguments, the user could run any subcommand.
- **Unit-file editing is equivalent to root.** The user owns the repo and the venv, and the update unit runs `ExecStart=$VIRTUAL_ENV/bin/gizzstream-update` as the user. The rule does not give root through that, because it only starts or restarts units. A unit that runs as `User=<owner>` stays non-root. But `restart timemachine.service` runs `ExecStartPre` as the user too, so nothing escalates.
- **Anyone who can edit `/etc/systemd/system/*.service`** (root only) is unaffected. The sudoers file adds no new root path as long as the unit files stay root-owned.
- **A bad sudoers file can lock the user out of sudo.** That is why `visudo -cf` must pass on a temp file before the move, and why the move should be atomic (`install` or `mv` within the same filesystem, with `0440 root:root`). A failure in the middle must leave no half-written file in `/etc/sudoers.d/`.
- **A temp file in a user-writable directory is a race.** A user-owned temp file passed to `visudo -cf` and then moved could be changed in between. Create it with `mktemp` (mode 0600, user-owned), then copy it with `sudo install` from a root-owned copy, or write it through `sudo tee` to a root-owned temp path, before checking. This needs care in the design.
- **`$USER` goes into the file.** If it is not a plain login name the file could grant more than intended, or fail `visudo`. Validate it, for example against `^[a-z_][a-z0-9_-]*$`.
- **A file name with a dot or `~` is silently ignored**, so the rule would look installed but not work. Use `/etc/sudoers.d/gizzstream`.
- **The rule does not cover `service timemachine restart`.** If anything else (menu, 78 RPM) still calls it, those keep depending on a password, as noted in item 1.

Files touched or relevant, all absolute:
- `/Users/drayensor/dev/gizzstream/timemachine/updater.py` (lines 23, 35, 127-130, 251-286, 369, 395, 431, 528, 633, 723-784)
- `/Users/drayensor/dev/gizzstream/timemachine/livemusic.py` (439-455, 473, 548, 1082-1097)
- `/Users/drayensor/dev/gizzstream/timemachine/bin/trixie/install_service.sh`
- `/Users/drayensor/dev/gizzstream/timemachine/bin/trixie/gizzstream-update.service`
- `/Users/drayensor/dev/gizzstream/timemachine/bin/trixie/timemachine.service`
- `/Users/drayensor/dev/gizzstream/test/test_updater.py` (117-120, 174-189, 1064, 1108, 1346, 1803, 1817, 2121-2168, 2236-2249, 2398-2502)
- `/Users/drayensor/dev/gizzstream/docs/Trixie Setup.md` (116-207)
- `/Users/drayensor/dev/gizzstream/docs/ARCHITECTURE.md` (79-92)

Sources:
- [sudoers(5) manual, sudo.ws](https://www.sudo.ws/docs/man/sudoers.man/)
- [visudo(8), Debian trixie](https://manpages.debian.org/trixie/sudo/visudo.8.en.html)
- [Debian trixie sudo package](https://packages.debian.org/trixie/sudo)
- [Debian trixie systemd file list](https://packages.debian.org/trixie/all/systemd/filelist)
- [Debian security tracker, rust-sudo-rs](https://security-tracker.debian.org/tracker/rust-sudo-rs)
