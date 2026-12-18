# Memo: art-packs

1. **`push`'s restart command** (gap: ruling 9's `sudo -n systemctl restart timemachine` is refused by the
   box's sudo rule, `timemachine/bin/trixie/install_service.sh:52-53`, which allows only the two exact forms below).
   - a. `ssh <user@host> sudo -n systemctl restart --no-block timemachine.service`: allowed; returns at once, so
     ssh never hangs on the stopping service; the same command as `tools/ui_switch.py:21` and docs/UI.md.
   - b. `ssh <user@host> sudo -n systemctl restart timemachine.service`: allowed; waits for the restart, so a slow
     stop can hold the ssh session open; a failed start would show in its exit code.
   - c. Keep the brief's text: refused on every correctly installed box, so `push` always ends with the
     Menu > Restart line and exits 1.
   Recommendation: a. A refused restart (non-zero exit) still prints the one Menu > Restart line and exits 1.

## Facts from the brief check

- "Warm when a show is chosen, the same place its record art and Opening frames are pre-built" names two
  places: `App._warm` (`ui/app.py:322-334`, at the choice) and `pre_ahead("opening")` (`states.py:339`,
  `app.py:295`, once playing). Not a behaviour choice: the spec warms at `App._warm` and with each `SceneWarm`.
- `screens.travel` is defined at `:411` (its `scene_frame` call is at `:418`, as the brief says).
- `setup.py` lists `ui/art/` file by file (`:76-102`); this build adds no art files, so nothing changes.
- `~/.gizzstream/` also holds `wifi-backup.json` (`timemachine/wifi/backup.py:17`); `push` touching only
  `.gizzstream/art/` keeps it safe.
- The ">190 s" suite time is not in a recorded file; the 4613-test count holds.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer:
1: a. Also change the sheet decision: sheet reads <root> first, then the built-in art after it, the same order the box uses. "Only <root>" in the brief means it never reads ~/.gizzstream/art on the Mac, not that it drops the built-in drawings.
