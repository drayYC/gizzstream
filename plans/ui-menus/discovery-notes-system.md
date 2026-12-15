# Discovery notes: system-ops (options, saved state, update, info, restart/shutdown, default UI)

Read-only. No option values were read or quoted. Line numbers are from the tree at `main` e9ee943.

## Brief claims checked

| Claim | Verdict |
|---|---|
| `config.save_options` :142-166 rewrites only the given keys and changes types | CONFIRMED. `tmpd` is read at :146-148 but only used for `COLLECTIONS=None` (:149-150). The output dict `options` holds only upper-case keys of the argument (:151-164). Types change: list/tuple becomes a comma string (:158-159), bool becomes "true"/"false" (:160-161), dict becomes "k:v,..." (:162-163), `PLEX_SERVERS` becomes a JSON string (:153-154), `DEFAULT_START_TIME` becomes a string (:155-157). It converts the argument in place. It writes in place with `open(...,"w")` (:165-166), with no temp file. |
| `tools/ui_switch.py` `read_options` / `write_options` :33-58 | DIFFERS slightly. `read_options` is :33-44 and `write_options` is :47-64 (it runs to :64). It already uses `tempfile.mkstemp` in the real file's folder, `os.chmod` to the old mode, `os.replace`, and cleans up on error. It does **not** `fsync`. It resolves symlinks with `os.path.realpath` (:50). |
| `default_options` UI classic :84 | DIFFERS (line). `d["UI"] = "classic"` is at `config.py:85`. The function is at :67-86. |
| `pick_ui` falls back to classic :88-98 | DIFFERS (line). It is at `config.py:89-99`. The fallback is `optd.get("UI", "classic")` at :94, and the `"classic"` branch is :95-96. Unknown values run classic with a warning (:99). |
| `test_ui_app.py:65-76` pin it | PARTLY. :65-67 is the missing/classic test and :74-77 is the "anything else" test. The default is also pinned at :86-90 (`test_switch__default_options_say_classic`). |
| `adapters.save_state` writes in place :345-349 | CONFIRMED. `open(path, "w")` then `json.dump(..., indent=1, default=str)` (:348-349). |
| `follow_update` :765-825 starts `sudo -n systemctl start --no-block gizzstream-update`, sleeps, holds the final text 5 s | CONFIRMED. Start command at :785-792. 1 s poll sleep at :822. `FINAL_TEXT_SECONDS = 5` (:745) used by `hold` (:778-780). |
| `STATUS_TEXTS` :735, offline "No network", failed "Update failed" | DIFFERS (line). The dict is at `updater.py:730-741`. "No network" is :737, "Update failed" is :738. Texts hold. |
| `Updater.check` returns offline when `git ls-remote` fails | CONFIRMED. `updater.py:310-312`. |
| sudo rule :46-54 allows exactly the listed commands | CONFIRMED. The comment is :46 and the rule lines are :50-54. The five commands are `/usr/bin/systemctl start --no-block gizzstream-update`, `/usr/bin/systemctl restart timemachine.service`, `/usr/bin/systemctl restart --no-block timemachine.service`, `/usr/sbin/poweroff ""` and `/usr/sbin/reboot ""`. |

Also differs: the brief says the new UI has a `restart_with_options` / execv. It does not. `restart_with_options` exists only in `livemusic.py:1009-1016` (see item 5).

## 1. Options

- **`config.py`**
  - `default_options` :67-86, with UI at :85. `pick_ui` :89-99.
  - `load_options` :169+. It turns `COLLECTIONS` and `FAVORED_TAPER` from comma strings into lists (:189-190 area) and booleans from "true"/"false". So `COLLECTIONS` is a string in the file and a list in memory.
  - `save_options` is used by `livemusic.restart_with_options` (:1012) as `config.save_options(config.optd.copy())`. Per ARCHITECTURE "Traps", it converts the dict in place.
- **What the shared keep-every-key helper must preserve**
  - Read the whole JSON dict and change only the named keys. Do not filter to upper-case keys the way `save_options` does. Keep lower-case or unknown keys, and keep `PLEX_SERVERS` exactly as it is.
  - Write to disk the file's own types.
    - `COLLECTIONS` is a string in the file. When the caller has a list, join it with "," before writing.
    - Do not store `config.optd`'s list.
    - `SONOS_SPEAKER` is a plain string, and "" means this box.
  - Keep the file mode and follow symlinks. `ui_switch.write_options` already does both, and `test_ui_app.py:175-183` pins them. Keep `indent=1`. `test_ui_app.py:101-107` pins the text of the file against `json.dumps(..., indent=1)`.
  - Add `fsync` of the temp file before `os.replace`. An fsync of the directory is optional.
  - A missing file becomes just the changed keys (`test_ui_app.py:122-126`).
  - A file that is not a JSON object raises `ValueError` and writes nothing (`test_ui_app.py:167`).
  - The temp file must be in the same folder as the real file (realpath), because of the /tmp filesystem trap. It must be cleaned up on error.
  - The memory side is the caller's job. After `SONOS_SPEAKER` is saved, the app updates `config.optd["SONOS_SPEAKER"]` itself.
- **`ui_switch.py` and the "does not import the package" rule**
  - Header at :11: "it must work when the package cannot load". `tools/ui_switch.py` is a repair tool, and the package may not import (the `config`/`utils` circle, Pi-only libraries, a broken update).
  - It is pinned by `test_switch__ui_switch_does_not_import_config` (`test_ui_app.py:186-189`). That AST test fails on any `timemachine` import in the file.
  - If the helper lives in `config.py`, `ui_switch.py` cannot import it without breaking that test and that purpose.
  - Options for the ruling "ui_switch uses the same helper":
    - **(a)** Put the helper in a new standard-library-only module that does not import the package, for example `timemachine/optionsfile.py`.
      - `config.py` and `ui/*` import it as `from timemachine import optionsfile`.
      - `ui_switch.py` loads it by file path with `importlib.util.spec_from_file_location`, as the test does at `test_ui_app.py:37-42`. That is not a `timemachine` import, so the AST test still passes.
      - It still cannot run if the package folder is missing, which is the same as today's need for the repo.
    - **(b)** Keep the helper in `config.py` and have `ui_switch.py` try the import, falling back to its own copy. This is two copies, which is what the brief wants to remove.
    - **(c)** Copy the helper into `ui_switch.py`, with a parity test. Weak.
  - The brief's Limits say `config.py`: "only the default and the options helper". A new module for the helper is not listed under "Work" paths, but `release: timemachine/ui/` covers a file in it. A new file in `timemachine/` would need the orchestrator's call. `config.py` is allowed.
- **Tests that pin the default or the helper**
  - `test_ui_app.py:65-67` (missing UI key or "classic" runs classic). This one must flip: no key gives "ui".
  - `test_ui_app.py:70-71` (gizz starts the app, stays).
  - `test_ui_app.py:74-77` (junk values run classic with a warning). Keep. Decide whether the fallback for a junk value stays classic. The brief only changes the missing-key fallback, so a bad value would probably still run classic with a warning.
  - `test_ui_app.py:80-83` (non-livemusic modules). Stays.
  - `test_ui_app.py:86-90` pins `default_options()["UI"] == "classic"`. It must flip.
  - `test_ui_app.py:101-186` is the ui_switch set.
    - Keeps the other keys and writes the file's own form (:101-107).
    - Changes the existing value and prints both (:114).
    - A missing file gives just the key (:122).
    - The restart command is exactly `RESTART_ARGV` with no shell (:129).
    - `--no-restart` runs nothing (:139).
    - A refused restart exits 1 (:146).
    - Bad arguments exit 2 (:160).
    - A file that is not an object exits 2 (:167).
    - Keeps the file mode and a symlink (:175).
    - Does not import config (:186).
  - `test_sonos.py:142-149, 202, 2873` use `default_options` for SONOS_SPEAKER and the player. They are unaffected by the UI value.
  - `test_updater.py:325` pins `UPDATE_BRANCH == "stable"`.
  - A `main.py` flow cannot be tested. `pick_ui` is the unit.

## 2. Saved state

- **Writer.** `adapters.save_state(current, player, jack_volume, path=None)` is at `ui/adapters.py:345-349`. The default path is `config.DB_PATH/etree_state.json` (`_state_path` :300-301). `sonos.state_to_save` (`sonos.py:1045-1049`) puts the jack's volume into `VOLUME` on Sonos.
- **Format.** A JSON object, `indent=1`, `default=str`. Keys written by the new UI (`app.py:472-475`): `PLAY_STATE, DATE, DATE_READER, STAGED_DATE, VENUE, TAPE_ID, TRACK_NUM, VOLUME`. `load_saved_state` (:320-342) reads `DATE` (or `DATE_READER`), `VOLUME`, `TRACK_NUM`, `TAPE_ID`, and the jack volume through `sonos.jack_volume`. Classic writes the same file with `livemusic.save_state` (:192-193, same path), called at :855. `m78rpm` has its own copy.
- **Callers of the new UI's writer.** Only `app.py:476` in `_do_save`. It exits early when `self._playing is None`. The menus build will call it on Artist change, restart and shut down ("save state first"). It must run on a worker, because it does file I/O. `_do_save` already runs somewhere off the app thread. Check which thread when wiring.
- **Temp + fsync + rename needs.**
  - The temp file in the same directory as `path`, as ARCHITECTURE "Files on disk" says for show lists (`/tmp` is another filesystem on Trixie).
  - `fsync` the temp file, then `os.replace`. Clean up the temp file on error.
  - Keep the missing-folder behaviour. `test_ui_app.py:1084` uses `state_path=.../no_such_folder/etree_state.json` and expects the save to fail without killing the app. Check what that test expects before deciding whether `save_state` creates the folder.
  - Existing tests: `test_ui_app.py:875-946` (path, format, default path in `DB_PATH`, no file made by reading), `:1036`, and `test_sonos.py:3291` (the classic fake). A new test can assert the call order with a fake `os.replace` or a temp dir listing.
- **Cut-power note.** `os.replace` is atomic only on the same filesystem. With no fsync, ext4 can leave a zero-length file after a power cut. That is why fsync is wanted.

## 3. Update

- **`follow_update(show, data_dir=None, run=run_command, clock=time.monotonic, sleep=time.sleep)`** is at `updater.py:765-825`. Constants: `START_LIMIT = 10`, `NO_NEW_RECORD = 30`, `FOLLOW_LIMIT = 200`, `FINAL_TEXT_SECONDS = 5` (:742-745). `FINAL_STATES` is at :24.
  - Flow:
    - Say "Checking...".
    - Run `sudo -n systemctl start --no-block gizzstream-update`. Stdout goes to DEVNULL, stderr to a pipe.
    - A non-zero return, a timeout or an `OSError` gives `failed`, then `hold("Update failed")` (5 s), and it returns "failed" (:793-802).
    - It then polls `~/.gizzstream/update.json` (`_read_record`) every `sleep(1)` (:822).
    - It shows each new state's text through `say`, which de-duplicates.
    - On a final state it calls `hold(text)` (show, then `sleep(5)`) and returns the state (:812-815). `done` has text None, so there is no hold.
    - With no new record for 30 s it holds "Update failed" and returns "failed" (:817-819).
    - After 200 s it returns None (:820-821).
  - Everything is injectable (`run`, `clock`, `sleep`), so tests need no real sleep.
  - It blocks the calling thread for up to 200 s plus 5 s, so it must run on a worker thread, not the app thread.
- **How `offline` arises.** `Updater.check` (`updater.py:298-322`): `git ls-remote origin refs/heads/<branch>` returns non-zero gives `Result("offline", ...)` (:310-312). The unit then writes `offline` to `update.json`, and `follow_update` shows `STATUS_TEXTS["offline"]` = "No network" and holds 5 s.
- **How `failed` arises.**
  - **sudo refused or a start error.** `follow_update` itself, :793-802.
  - **No new record for 30 s.** `follow_update`, :817-819. This is the source of the cold-boot case in the brief: the unit did not run, so no record came.
  - **Unit-side.**
    - `rev-parse HEAD` unreadable (:303-304).
    - Invalid branch name (:306-308).
    - Branch missing on the remote (:318-319).
    - Missing restart rule from `_require_restart_rule` (:392, `_state("failed")` at :423 and :446).
    - A checkout or fetch error, an unexpected exception (:343), and rollback failure paths (:525-544).
- **What is needed for "no IP: wait up to 10 s, then No network and don't start the unit".**
  - **Where.** Do it before `follow_update` starts the unit, on the worker. `follow_update` has no IP check, and ruling 9 says `updater.py` is limited to ruling 9. There are two shapes.
    - **(1)** Add the IP wait inside `follow_update`: a `get_ip` and a wait parameter (default off, so classic is unchanged). It would return "offline" and hold "No network" without calling `run`.
    - **(2)** Do the wait in the new UI's worker code before calling `follow_update`: poll `get_ip` with the injected clock and sleep for up to 10 s, then show the "No network" screen and skip the call.
    - Recommendation: (2) keeps `updater.py`'s recovery file small (its docstring at ARCHITECTURE "Keep recovery small" says imports at the top, stdlib only, nothing from the package). But the brief puts the "final text for 5 s" in `follow_update` for the update statuses, so (2) must hold "No network" itself, in the notice, until dismissed.
  - **Final status dismissal.** Ruling 9 says a final status is dismissed by any control. `follow_update` holds for 5 s with `sleep(5)` and returns, so the new UI's `show` callback has to keep the last text on screen until a control press. The 5 s sleep does not block the app thread because the call runs on a worker.
  - **Statuses to map in the callback.** `show(text)` receives only the text. The new UI must map the text to a screen. Texts: Checking..., Updating..., Restarting..., Up to date, No network, Update failed, Rolled back. Return values are `up_to_date`, `offline`, `failed`, `rolled_back`, `done`, None.
- **How code gets the box's IP today.**
  - `ui/adapters.py:294-297`: `get_ip(run=subprocess.check_output)` runs `hostname -I` with `shell=True` and returns `out.decode().split(" ")[0]`. It returns "" when there is no address. The `run` command raising is possible too.
  - `app.py:308-317`: `ui-loader` calls `self._get_ip()` in a loop, treats an exception as "" and waits `IP_RETRY`.
  - `livemusic.py:899-903` is the classic copy, plus `utils.py:104` and `serve_options.py:712`.
  - `app.py:596` wires `get_ip=adapters.get_ip`. The menu code needs the same injected `get_ip` (D-20).
  - Note: `hostname -I` returns the first address, which can also be an IPv6 one or a non-Wi-Fi one. It is the existing definition of "has an IP".
- **Stop-hold update path in the new UI.** None. `states.py` has no update call. Its holds are only RANDOM SHOW (Play/Pause), SCREEN OFF (Day), SKIP AHEAD/BACK and PICK A TAPE (`states.py:369-373`). Classic's Stop hold is `livemusic.stop_button_longpress` (:458-481), which runs `run_update_screen()` (:448-455, wraps `follow_update(show_update_status)`). `app.py` already imports `updater` as `release` (`app.py:24`) and calls `release.record_health` (:488) and the rollback notice (:304).
- **Existing tests of follow_update.** `test/test_updater.py` (8 mentions) and `test/test_updater_texts.py` (2) use the injectable `run`, `clock` and `sleep`. Texts are pinned there. Changing `STATUS_TEXTS` would break them.

## 4. Info

- **Classic Info** (`livemusic.py:1099-1108`): draws three lines, `IP: {get_ip()}`, `V:  {controls.get_version()}` and `MAC:{get_mac_id()}`, then `sleep(10)`. There is no Wi-Fi name in classic.
- **IP.** `livemusic.get_ip` (:899-903) and `ui/adapters.get_ip` (:294) both use `hostname -I`.
- **MAC.** `livemusic.get_mac_id` (:906-911) runs `ifconfig -a | awk '/ether/{print $2}'` and takes the first line, or "unknown" on any exception. `connect_network.get_mac_address` (:207) has the same shell command. Nothing for it exists under `ui/`. A `/sys/class/net/wlan0/address` read (commented out at `connect_network.py:210,213`) avoids the shell and `ifconfig`, but is a decision for the build.
- **Wi-Fi name.** Nothing in the repo calls `iwgetid -r`. It is new code. The grep for `iwgetid` found only the brief. `connect_network.py` uses `iwlist wlan0 scan` for choices. `iwgetid` prints the SSID, and nothing when not connected (so the "Not connected" fallback is for empty output or a non-zero exit). Unverified on this Mac. Whether `iwgetid` is installed on Trixie (package `wireless-tools`) is not checked here. The owner's H4 check on unit 1 is the check. Handle `OSError` (command missing) as "Not connected" or "unknown".
- **Version.**
  - `controls.get_version()` (`controls.py:736-747`) reads `timemachine/.latest_tag` through `pkg_resources.resource_filename` and returns the first line, stripped. It returns "v1.0" on any error. The `finally: return` swallows errors. `utils.py:80` has a similar read.
  - `.latest_tag` is at `timemachine/.latest_tag`, tracked and read by `setup.py:4`, shipped as package data (`setup.py:67`). Per `plans/updater/discovery-notes-install-git.md:69` it is `v1.4.7` and no code writes it, so the updater never changes it.
  - The git short SHA does not exist in code. The brief's format `gizzstream <.latest_tag> (<git short SHA>)` needs it. Sources: `git rev-parse --short HEAD` (a subprocess on the worker), or the `~/.gizzstream/healthy` file, which holds the full running commit or `unknown` (`updater.record_health`). `healthy` is written at startup after the first frame. `updater.py` already has `Updater._git` and `COMMIT` for full SHAs.
  - `ui/*` cannot import `controls` at module level (the `import_bound` test; only inside functions, per ARCHITECTURE). Reading `.latest_tag` directly in a worker, or importing `controls.get_version` inside the function, are both allowed.
- All four reads are subprocess or file work. They must run on a worker and show "..." until known (ruling 8). The `ui-player` thread is busy with player calls, so a separate short-lived thread, or the loader pattern, is the safer choice for a reader that can block.

## 5. Restart / Shut down

- **Classic handlers** (`livemusic.py`)
  - Shutdown (:1087-1092): `show_text("Shutting down...")`, `sleep(0.5)`, `os.system("sudo poweroff")`.
  - Restart (:1093-1098): `show_text("Restarting...")`, `sleep(0.5)`, `os.system("sudo reboot")`.
  - Neither uses `-n`. Per ARCHITECTURE the sudo rule lets them through. With `-n` and no rule, `sudo -n` fails at once instead of waiting for a password prompt.
  - `os.system` returns the wait status, and classic ignores it. The new UI needs the return code to show "Couldn't restart" / "Couldn't shut down".
- **Sudo rule** (`install_service.sh:46-54`). The rule lines are quoted in the claims table. The `""` makes the command match only when it has no arguments.
  - So `sudo -n poweroff` and `sudo -n reboot` match.
  - A `-f`, `now` or any other argument does not.
  - Run the command with exactly that argv.
  - One thing to watch: the rule names `/usr/sbin/poweroff` and `/usr/sbin/reboot`. On Trixie these are symlinks (to `systemctl`). Sudo normally matches by the path it finds on `PATH`, so it should match. This was not checked on a box. Mention it for H4/H7.
- **Test capture of commands.** `test/conftest.py:306-322`, the autouse fixture `shell_calls`. It replaces `os.system` with a function that appends the command string to a list and returns 0. Tests ask for the `shell_calls` fixture to read the list. It does not run for `test_archivary.py`.
  - It captures `os.system` only. `subprocess.run`, `Popen` and `check_output` are not captured. For `sudo -n poweroff`, if the new UI uses `subprocess.run(["sudo","-n","poweroff"])` the fixture records nothing, so the new tests need an injected `run` (as `ui_switch.main(run=...)` does, with `RunRecorder` in `test_ui_app.py:45-53`).
  - If the new UI calls `os.system("sudo -n poweroff")`, the fixture records the exact string, but a refusal cannot be simulated except by replacing `os.system` in the test.
  - The brief's test wants "exactly `sudo -n reboot` or `sudo -n poweroff`". An injected `run_command` hook with an argv list is the cleanest, and the refusal test returns a non-zero code.
- **New UI's restart hook.** There is none. `ui/app.py` has no `execv` and no `restart` (grep found nothing). The classic code is `livemusic.restart_with_options` (:1009-1016):
  - `config.optd.update(changes)`.
  - `config.save_options(config.optd.copy())`.
  - Show "Loading".
  - `sys.stdout.flush()`.
  - `os.execv(sys.executable, [sys.executable] + sys.argv)`.
  - `restart_with_collections` (:1019-1022) and `restart_with_speaker` (:1030-1033) call it.
  - `ui` cannot import `livemusic`, and the `import_bound` test forbids it. So the new UI needs its own hook in `app.py`, for example an injected `restart=os.execv` callable (or `exec_self`) on `App`, like `make_player`. A test replaces it and asserts it ran after save-state and the options write. The brief's Artist test ("calls the restart hook after saving state") needs it.
  - Per ARCHITECTURE the updater's mark logic expects the same `MainPID` across execv, so a plain `os.execv` is consistent with classic.
  - Rule 5 says every option the new UI writes goes through the helper, so the new hook should call the helper instead of `config.save_options` (which `livemusic` still uses, unchanged).
  - `downloaded_collections` (`livemusic.py:985-994`) lists `metadata/<name>_ids` folders plus the current `COLLECTIONS`, sorted by `artist_display_name`. Ruling 6 says "as classic's". It is in `livemusic`, so the new UI needs its own copy or a move to a shared module. `artist_display_name` was not checked in this pass.
- **Month press today.** `states.py:51` (the `"month"` notice, 4.0 s) and `_month` at ~:839. Pinned by `test_ui_app.py:2430` (`NT_MONTH`). Removal per ruling 11.

## Decision candidates (with recommendation)

1. **Where the shared options helper lives.** Recommend a standard-library-only function in a small new module, imported by `config.py` and `ui/`, and loaded by file path in `ui_switch.py`. This keeps `test_switch__ui_switch_does_not_import_config` (:186) and the "must work when the package cannot load" rule. If the orchestrator does not want a new file, the fallback is two copies and a parity test. Do not import `config` into `ui_switch.py`.
2. **Types in the helper.** Caller passes file-type values: `COLLECTIONS` as a comma-joined string, `SONOS_SPEAKER` as a string. The helper writes keys as given and keeps all others untouched. Recommend a small `collections_to_file(list)` step inside the helper so a list is joined, which is the trap in ARCHITECTURE.
3. **fsync in `ui_switch.write_options`.** It has temp + replace but no fsync today. Adding fsync is a small change to a tested function. Existing tests keep passing.
4. **`adapters.save_state` temp file.** Same directory, fsync, replace. Decide whether a missing folder still raises (current behaviour, `test_ui_app.py:1084`). Recommend keeping it, and cleaning up the temp file on error.
5. **IP wait before the update.** Recommend (2) in item 3: the new UI's update worker polls the injected `get_ip` for up to 10 s with the injected clock and sleep, and shows "No network" without calling `follow_update`, so `updater.py` stays unchanged. Then ruling 9's "offline shows No network" works through `follow_update`'s existing text, and the "failed" cases keep working. The caller holds the final text until a control. Note `get_ip` can raise, so treat an exception as no address (as `app.py:308-311` does).
6. **Restart/shut down command runner.** Inject a `run` callable in `App` for `sudo -n poweroff` / `sudo -n reboot` (list argv, no shell), because `shell_calls` only records `os.system`. A non-zero code or `OSError` shows the "Couldn't ..." notice.
7. **Restart hook for Artist.** Add an injected `restart` callable defaulting to `os.execv(sys.executable, [sys.executable] + sys.argv)`. It should be called after the state save and the options write.
8. **Default flip.** Change `default_options()` (:85) and `pick_ui`'s `.get("UI", ...)` (:94) to "gizz". Tests to update: `test_ui_app.py:65-67`, `:86-90`, and `:2430` (the notice). Keep the junk-value test (:74-77).
9. **Info version string.** The short SHA has no existing source in code. Recommend reading it on a worker with `git rev-parse --short HEAD` (`cwd` = package folder), with "unknown" on any failure, and `.latest_tag` read directly. `iwgetid -r` and the MAC read are new code too, all with a short timeout.

Unverified: `iwgetid` presence on Trixie, the sudo-rule match through the Trixie symlinks for `poweroff`/`reboot`, and `artist_display_name`. Nothing could be run from this read-only role.
