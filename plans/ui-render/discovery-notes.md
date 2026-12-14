# Discovery notes: ui-render (index)

Four areas, each report saved verbatim:
- `discovery-notes-display.md`: panel driver, offsets, backlight, pi_bench
- `discovery-notes-animation.md`: SPEC sections 7, 8, 11; screens/viz/scenes/records; rectangles
- `discovery-notes-updater-sudo.md`: ruling 10
- `discovery-notes-tests.md`: fakes, ruling 8 gaps, validation plan form, docs

## Brief claims checked

The full tables are at the top of each report. Every line number the brief quotes holds. Claims that differ or are incomplete:

| Claim | Finding |
|---|---|
| Ruling 10: the menu logs "sudo: a password is required" | Differs for the menu path: `follow_update` (`updater.py:758`) discards stderr and logs nothing. The update unit's restarts do reach the journal. |
| Ruling 10: the command is `restart [--no-block] timemachine` | The code uses `timemachine.service` for the restarts and `gizzstream-update` (no suffix) for the start. A sudoers rule must match each exactly. |
| `FakeST7735R` has no `_block` | Holds, and `test_ui_engine.py:1507` and `:1563` assert the absence, so adding one changes that test. |
| Spin frame 19.1 ms | It is the bare record on black. `playing()` also composes the text overlay; its cost on the Pi is not measured. |
| Scene draw + convert 0.8 to 2.3 ms | Measured through `viz.to_panel_bytes(scene, scene.frame(t))`, not `screens.scene_frame` / `ambient` + `to_panel`. |
| `push` of a full frame equals `viz.to_panel_bytes` for a scene frame | Probably true only on the same palette path; `scene_frame` + `to_panel` rounds differently. Not run. |
| GPIO19 hardware PWM (GZ-D-016) | Not confirmed for gpiozero's lgpio factory. |
| `/etc/sudoers.d` contents on unit 1 | Not checkable from the repo. |

## Findings that need a decision

1. Menu Shutdown (`livemusic.py:1091`, `sudo poweroff`) and Restart (`:1097`, `sudo reboot`) use sudo the same way and are outside ruling 10. Whether they fail after a cold boot is not tested on a box.
2. A missing sudoers rule is found only at the restart, after the checkout; the rollback then cannot restart either.
3. `docs/ARCHITECTURE.md` and `docs/CODEMAP.md` go stale and are not released. `docs/Trixie Setup.md` has a space, which the approval gate drops.
4. A12: a detent also changes the day dots, year bars, the reel that was hot and the venue area, outside the rolling reel's box. A16: the hold bar overlaps the spin box's top 17 rows. A17: the `n/total` counter changes with the rows.
5. SPEC 8.7 and the brief do not say whether a tier climbs back to 20 fps. A11's blend weights are undefined.
6. On a psychedelic panel the classic picture is 161x129; the new 160x128 picture leaves one row and one column of panel memory unwritten.
