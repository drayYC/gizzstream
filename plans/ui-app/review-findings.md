# Review findings: ui-app spec

Spec blob reviewed: fcd5af4fdb29dd95d75751eab0dbb609582a5c12 (sha256 23333bd7).
Saved by the orchestrator: the reviewer has no Write tool, so its report is copied here verbatim below.
Orchestrator note: the report's header says 7 major; it lists M-1 to M-8, so the count is 8 (its own closing count says 8).

## Round 1

VERDICT: CHANGES-REQUESTED

Not read by the reviewer: docs/CONTEXT.md, docs/ARCHITECTURE.md, the IMPLEMENTATION.md headers, architect-notes.md, and four of the five discovery-notes-*.md (it grepped the render one). The findings rest on the spec, PLAN, AMENDMENTS, BRIEF, MEMO, MEMORY.md, the validation files and the code. Static review only; nothing was run.

### Blockers

**B-1. blocker · high · spec section on the brightness default and PLAN T7 · The spec says test_ui_render.py changes only at :3658. The brightness change breaks about 30 more asserts.**
- The `Display` default (display.py:106) and the ui_demo default (tools/ui_demo.py:8, 83) move from 0.8 to 0.65.
- Many tests build `Display` through `new_display` (test_ui_render.py:69-73) with no explicit brightness. They assert `light.values[-1] == 0.8` or `0.8*k/12` at about lines 558, 570, 573, 693-703, 811, 905, 918, 1097-1164, 1398, 1626-1765 and 3177-3274.
- The `test_demo_flags` rows at 3461, 3463 and 3464 expect "0.8".
- docs/UI.md lines 484, 527 and 550 also say 0.8.
- The spec and T7 say "Nothing else". The discovery notes already flagged about 30 asserts.
- Fix, either of these:
  - List every affected assert and the three demo rows. Have the tests pass `brightness=0.8` explicitly, or read the default from `display_mod`. Name this in T7's Check.
  - Keep the `Display` default at 0.8. Set 0.65 only through `Display(brightness=settings.brightness)` and the ui_demo default. Then only the demo rows change.

### Majors

**M-1. major · medium-high · spec R9/D-15 (pre-built frames) · The hit rate of pre-built Landing, Opening and Closing is undefined.**
- Landing frames 4-15 call `playing(s, ...)` (screens.py:435), which needs title, N, sbd and flac. These are known only after the tape loads, not at Travel start.
- Opening and Closing use `frac`, which changes every second.
- With D-15's "exact view" key, the builder would almost never hit. The 19 fps / 50 ms goal then rests on a path that may never be taken.
- Fix: state which view the builder builds and what the key ignores. For example, ignore `frac` where it is not drawn, or build on the tape-loaded event. Add a test that a hit happens in the real app flow.

**M-2. major · medium · spec R9 (`Frame.panel`) · A panel frame has no picture for the renderer's other paths.**
- The renderer needs `self._image = frame.image` (render.py:716) for the hold bar, `_resend_whole` (756-757), fades and `_picture()`.
- Fix: say that panel frames keep a lazy `image`. Say the panel path is used only when no bar is up and the mode is not ROWS.
- `push_panel` must update `Display.shown`, as `_send` does. It could reuse `push_rotated` (display.py:186-193), which already takes panel-order bytes. Say so.
- The "no rot90" claim is only partly true, because `_send` still builds the rot90 view for `shown`.

**M-3. major · high · spec R5 · "Rew on track 1 restarts it" contradicts `jump_to` and GD.**
- R5 says `jump_to` makes no call if the track is already current.
- Classic `GD.prev` at track 0 is a no-op (GD.py:243-247). Sonos `jump_to(0)` would seek and restart.
- The spec does not say how GD restarts.
- Fix: decide it. Either `seek_to(0, 0.0)` for Rew on track 1, or a stated exception. Add a test for both players.

**M-4. major · medium · spec R6 · `SonosPlayer.jump_to` has no stated handling of `_armed`, `_ended`, `_must_reload` or takeover.**
- `_step` (sonos.py:832-850) handles armed, which changes `_slot` only.
- `_step` uses `_verified` (791-800), which returns None when `_must_reload`.
- Fix: give `jump_to` the same branches as `_step`. Keep the `_must_reload` and takeover checks on the window path.

**M-5. major · medium · spec R6 and the memo-3a old-side rule · The rule breaks on direction reversal.**
- Take next, next (sent +2), then prev (sent +1). A lagging poll reporting the original slot lies on the far side of the last skip, so it is taken and `_slot` reverts.
- Fix: keep the window's origin slot, or the set of slots sent. Ignore reads that equal a slot from before the skip run. Add a reversal test to sonos_window.
- Related: `_apply` line 731 lets a kept poll move `_slot`.

**M-6. major · high · spec R16 (`import_bound`) · The AST test as written fails on the existing display.py.**
- display.py imports adafruit_rgb_display, board, digitalio and gpiozero inside functions. "numpy and PIL allowed as today" does not cover them.
- Fix: restrict the test to module-level imports, or exempt display.py and list the hardware imports.
- Keep `pack_panel` and `push_panel` imports lazy, with no module-level `viz` import. `test_display_imports_light` (test_ui_render.py:269-306) depends on this.

**M-7. major · medium · spec R1 and the thread table · Archive reads can race the updater.**
- The app never takes the updater's lock. Classic serialises through `event_loop`'s lock (livemusic.py:775-896, passed to the updater at 1294 and 1324).
- `ui-loader` and `ui-player` read `archive.tape_dates` while `Archivary_Updater.update()` (Archivary.py:2349-2437) runs `load_archive` over the network. Select during an update can race. The updater only runs when idle, about every 5 hours.
- Fix: take an app-owned lock around archive reads and `load_archive` on non-app threads, or document and test the snapshot guarantee.
- Existing, harmless: the updater's `finally: lock.release()` runs even if acquire failed.

**M-8. major · medium · PLAN T9 · Too big for one engineer dispatch.**
- T9 covers prebuild, anim, render, display and ui_demo, and must follow T7 and T8.
- Fix: split it into display/panel, prebuild and renderer-integration tasks.
- The ordering is otherwise correct (T6, T7, T9; T4 and T13).

### Minors

- **minor · medium · sonos.py `progress()` and `_fseek` (860-880):** `progress()` returns the last kept poll, which is stale old-track position/duration during the window. `_fseek` reads `get_current_track_info` inside the window, so the 30 s seek is computed on the old track. Fix: return None, or use `_slot`, while the window is open.
- **minor · medium · spec R5/D-6 (OFFLINE):** The worker's 1 s `progress()` reads stop while `GD.jump_to` blocks about 5 s (`seek_to` `time.sleep(5)`, GD.py:296-323). OFFLINE, defined as 3 s without movement, must be ignored while a call is in flight. Add a test.
- **minor · high · spec Risks table:** it says the test count is "checked by T12", but that is T3 in PLAN.
- **minor · medium · spec section 9 and tools/ui_switch.py:** The options file may be a symlink, and `os.replace` would replace the link. A leftover temp file on failure is unspecified. Fix: `realpath` first, and unlink the temp file on error.
- **minor · medium · docs/UI.md:** the single-python-block rule (test_ui_input.py:1805-1832) and the `input.py` row ending `| exists |` must hold. Name them in the docs task's Check.
- **minor · medium · test_ui_engine.py:137-143:** `test_init_is_docstring_only` needs the new modules (app, states, adapters, settings, prebuild) added to the `ui/__init__.py` docstring, or the spec must say the test is unchanged.

### Checked and fine

- The release lines match the brief's Work section and cover every PLAN file. `docs/Trixie Setup.md` is covered by `docs/` and is never named alone.
- controls.py, Archivary.py, GD.py and sonos.py change only within the brief's allowances.
- The memo answers are applied: M2 in R7, M3 in R6, M4 in R11, M5 in R3, M6 in R10.
- The V1 script REQUIRED counts are 16 keys and 91 tests, matching spec section 4. The planted pass has 91 testcases.
- `timeout_s` 320 is above PYTEST_LIMIT_S 300 and above 1.5 times the 181 s measured. The planted pass is `synthetic`, which is justified because test_ui_app.py does not exist at base.
- test_sonos.py is untouched: T5's `git diff --quiet test/test_sonos.py` is good. `test_poll__just_after_a_command_is_thrown_away` (test_sonos.py:2501-2510) fits the old-side rule.
- Security: literal argv, no shell, `sudo -n`, mode preserved with a 0o600 fallback, atomic replace, and only UI values printed. The sudoers rule from install_service.sh covers `restart timemachine.service` and `restart --no-block timemachine.service`. The `ui_switch` argv must match one of these exactly, with no extra flags. Check this in the T-task.
- Existing issue, out of scope: config.py:195 logs the whole options dict, including Plex passwords. Do not extend it.
- Not verified, for the validator: `to_panel` byte-identity of the Bayer cache, and thread safety of the `records._art` and viz caches (duplicate builds are possible; dict writes are GIL-safe).

### Hidden behaviour choices for the approval card

These are decided in AMENDMENTS, but the brief and memo did not settle them. The owner would notice them.
- D-13: the 60 min sleep sets the jack audio to "null", while Day-hold leaves audio alone.
- D-14: a pause during Ambient posts Closing, then Spin 0.6 s later.
- D-30: skips are sent after 250 ms idle.
- D-6: the OFFLINE definition (3 s without movement).
- D-31: a second control's hold is ignored.
- D-38: control behaviour for S18/S19.
- Spec section 6 (B2): FFwd/Rew held during Ambient skip once, with no seek.
- R3: `TODAY IN HISTORY` shows for 3 s, with a second-press rule.
- The 60 s Wi-Fi message text, and the Month notice hint text.
- The brightness default 0.65 also applies to ui_demo.
- Startup now rewrites `UI: classic` into every options file (config.save_options, main.py:61), a classic-visible file change.

### Counts

1 blocker, 8 major, 6 minor.

## Round 2

Spec blob reviewed: a8845b51e01b947dacf9c4d2bd1453b193ec7132 (399 lines). Saved verbatim by the orchestrator.

**Verdict: APPROVE.** This is a static review and I ran nothing. There are no blockers or majors. The round-1 blocker and all 8 majors are resolved, and the 6 round-1 minors are resolved. Ten new minors are open, none of which blocks.

### 1. Round-1 findings

| ID | Status | Evidence |
|---|---|---|
| B-1 brightness asserts | Resolved | D-41 adds `kwargs.setdefault("brightness", 0.8)` to `new_display` (test/test_ui_render.py:69-73). Every 0.8 assert goes through it, so they stay green. The direct `Display(` constructors at :134, :153, :617, :642, :651 and :663 assert no 0.8, and :689-695 pass an explicit 0.8. `test_demo_flags` rows :3461, :3463, :3464 and :3658 are the only rows that move to 0.65, and the spec lists exactly those. The Display default in the source is at display.py:106. |
| M-1 prebuild hit rate | Resolved | D-42 prebuilds only art-only frames, keyed on `(kind, collection, date)` plus the Opening angle. None of them depend on track, frac, chips, room or offline. The spec adds an app-flow hit test. |
| M-2 `Frame.panel`, `shown`, `push_rotated` | Resolved | D-51 reuses `Display.push_rotated`, which calls `_send` and updates `shown` (display.py:186-193, :222). It keeps a lazy `image`, and the panel path is skipped under a bar, on the first frame and in ROWS mode. |
| M-3 Rew on track 1 vs `jump_to` | Resolved | D-43 says `jump_to(i)` always restarts track `clamp(i)` from 0:00. That matches `GDPlayer.seek_to(i, 0.0)` without the 5 s sleep, which happens only when the track differs (GD.py:296-323). No "already current" text remains. |
| M-4 Sonos `jump_to` branches | Resolved | D-44 mirrors the `_step` branches. |
| M-5 reversal | Resolved | D-45 keeps `_origin`, `_passed` and `_sent_dir`. Tracing next, next, prev gives stale {0, 2, 3+}, and the sent slot 1 is taken. For a run in one direction the stale set equals memo 3a. The existing `test_poll__just_after_a_command_is_thrown_away` (test/test_sonos.py:2501-2510) still passes. The poll at +0.9 s is dropped by `_settle`'s `crossed` check. The poll at +1.9 s reports slot 2, a far-side slot under D-45, so it is taken. It also passes if the window has already closed. |
| M-6 `import_bound` AST test | Resolved | D-49 limits the check to module-level imports, allows function-level imports, and refuses `livemusic` at any level. |
| M-7 archive/updater race | Partly resolved | D-47 adds `archive_lock`, and the ui-app thread never takes it, which meets R1. It brings in new minors 2 and 3 below. |
| M-8 T9 too big | Resolved | T9 is now T9a (`pack_panel`), T9b (prebuild.py) and T9c (anim/render/ui_demo, which also waits for T9b). Parallelism holds. The only file shared between parallel tasks is test_ui_app.py (D-40). Every other same-file pair is sequential: viz.py T6→T7, display.py T7→T9a, ui_demo.py T7→T9c, render.py/anim.py T8→T9c, docs/UI.md T7→T14, Archivary.py T10 alone, sonos.py T5 alone. |
| Minor: `progress()` and `_fseek` in the window | Resolved | D-46. |
| Minor: OFFLINE during a GD 5 s seek | Resolved | D-48. |
| Minor: T12→T3 reference | Resolved in PLAN | See minor 10a below. |
| Minor: symlinked options file | Resolved | D-50 covers realpath and temp unlink. |
| Minor: docs/UI.md single python block and `\| exists \|` row | Resolved | Named in the spec and in the T14 check. |
| Minor: `__init__` docstring | Resolved, with a caveat | See new minor 8. |

### 2. New problems (all minor)

1. **minor · high · spec R12/R14, Delta row, PLAN T9a — `pack_panel` has no rotation argument.**
   - `pack_panel(image) -> bytes` takes no rotation, but panel-order bytes depend on it.
   - `viz.to_panel_bytes` (viz.py:221-225) does `rot90(px, 1 if rotation == 90 else 3)`, and `_turns` (display.py:45-50) maps 90 to 1 and 270 to 3.
   - R14 requires byte equality with `push_image` for rotations 90 and 270.
   - The 4-setup `push_cost` test would catch the mismatch, but the spec contradicts itself.
   - Fix: `pack_panel(image, rotation)`, and give `Builder`/`Prebuilt` the rotation.
2. **minor · medium · D-47 with Archivary.py:2349-2437 — the updater releases a lock it may not own.**
   - `Archivary_Updater` does `if self.lock.acquire(timeout=10.0): self.update()` and then runs `finally: self.lock.release()`. The release runs even when the acquire failed.
   - Round 1 called this harmless. D-47 makes it live: if `ui-player` holds `archive_lock` for more than 10 s (for example a slow `tape.tracks()`) when the 5-hourly update fires, the updater's `finally` releases the UI's lock.
   - The result is either broken mutual exclusion or a RuntimeError when `ui-player` exits its `with`.
   - It is rare. It needs `AUTO_UPDATE_ARCHIVE` (default True, config.py:72), 5 h or more since the last update, and nothing playing.
   - Fix: in app.py pass a small lock wrapper whose `release()` does nothing unless that caller acquired the lock, and add a test. The spec confines Archivary.py to `progress`.
3. **minor · medium · D-47 — commands wait while an archive update runs.**
   - While the updater runs `load_archive` under `archive_lock`, `ui-player` commands (Select, Stop, jump) block until it ends.
   - The UI stays responsive, but Select can end in S18 after 20 s, and Stop cannot cancel the worker. Classic does not behave like this.
   - It is not in card-items.md. Fix: add a card item or a known-limitation note.
4. **minor · medium · D-43 with clamping — FFwd on the last track.**
   - FFwd on the LAST track, including net-zero or clamped taps, sends `jump_to(last)`, which restarts the track from 0:00.
   - Classic `GD.next` is a no-op there, and so is Sonos `_step`.
   - R5 and card item 4 name only Rew on track 1 and "taps that add up to no move".
   - Fix: say explicitly whether it restarts or sends nothing, and put it on the card. This is an owner choice.
5. **minor · medium · D-42 against BRIEF ruling 10.**
   - The brief says Closing's shrink and text frames are pre-built, and Landing is built whole.
   - The spec keeps the text frames (Landing 12-15, Closing 9-11) and the blend frames live.
   - The cost is probably small, and the H5 19 fps goal is unchanged and covered by the risk table.
   - Fix: record it as a route-back note on the card.
6. **minor · medium · card-items.md item 10 — wrong source.**
   - It says "the brief gives both texts". The brief gives "Still looking for Wi-Fi" and the Month text. "Check that the router is on" comes from plans/ui-engine/design/SPEC.md:275.
   - The behaviour is settled. Only the stated source is off.
7. **minor · low-medium · PLAN, same checkout.**
   - T8 (track D) runs tests while T7's two edits (the Display default and `new_display` in test_ui_render.py) may be half-applied.
   - Fix: tell T7 to apply both edits together and report green before T8 starts testing.
8. **minor · high · ui/__init__.py docstring.**
   - Its last line, "The classic UI uses only the press guard in input.py", becomes false.
   - Fix: add rewording that sentence to the T-task that changes the docstring. The spec's "Nothing else" is too loose.
9. **minor · medium · D-32 rationale.**
   - "22 frames at about 35 ms" is stale now that D-42 prebuilds 10 Opening frames. The timing conclusion still holds.
   - A related imprecision: R12 says "playing(..., ui=0, k>0) is zoomed_record". Landing frame 11 and Closing frame 8 have k=0 and take the corner-record branch (screens.py:210-232, :435-474). They are still art-only and still use `screens.playing`, so bytes stay equal to live. Fix the wording.
   - Also, D-51's "skips the transposing copy" is only partly true, because `_send` still makes a strided copy for `shown`.
10. **Other minors.**
    - a. The Risks table should read T3, not T12. I did not re-confirm the wording there, but PLAN is correct.
    - b. `ambient_delay_s` has no range check. At 3 s or less, the Opening prebuild trigger "ambient_delay_s − 3" is at or before zero.
    - c. `Opening.align` relies on whole-multiple Spin angles. A 15 or 10 fps tier may skip the angle. The risk table covers it, and the code falls back to live per frame.
    - d. plans/ui-app/discovery-notes.md item 10 says `Archivary.dates` is not refreshed by an update. That is wrong, because `load_archive` at Archivary.py:341-342 refreshes `tape_dates` and `dates`. It is harmless.

### 3. Other areas you named

- **D-45 stale set under reversal:** correct, as traced in the M-5 row. The existing test is unaffected.
- **D-43 against "no call if already current":** consistent. The remaining wrinkle is minor 4.
- **D-42 against strip tests A3/A13/A14:** these tests (test_ui_render.py:2326, :2792, :2810) post `Landing(GD)`, `Opening(GD)` and `Closing(GD)` with no `pre` or `align`, so the live path is unchanged and they are unaffected.
- **D-47 against R1:** the app thread never takes `archive_lock`, so R1 holds. The cost falls on `ui-player` and `ui-loader` (minors 2 and 3).
- **D-51 and `Display.shown`:** correct, because `push_rotated` goes through `_send`.
- **T7's changed-assert list:** matches the real asserts exactly, as in the B-1 row. No other test file asserts brightness.
- **PLAN parallelism after the T9 split:** holds, as in the M-8 row.

### 4. Validation

- **REQUIRED counts match.**
  - Spec section 4 minimums: switch 9, no_clash 4, flow 13, r1 3, r9 8, sonos_window 10, d106 4, holds 6, ambient 7, notices 6, settings 7, prebuilt 10, tiers 3, push_cost 3, date_parity 4, import_bound 2. That is 99 across 16 keys.
  - The REQUIRED dict in validation/v1-ui-app-tests-pass.py is identical.
  - plan.json says 99 tests over 16 keys.
  - v1-planted-pass.xml has tests="105", which is 6 pre-existing tests plus 99 `test.test_ui_app` cases, and the per-key counts match. The `prebuilt[...]` bracket names are handled by the key parser.
- **Pin line:** `validationSha256: 0eb3994b…` is present in the spec header and is 64 hex characters. I cannot verify the hash value statically. That is the validator's `pin` step.
- **Check-writing rules:**
  - The planted pass is `synthetic`, which is justified because test/test_ui_app.py does not exist at base.
  - `timeout_s` is 320 against a PYTEST_LIMIT_S of 300.
  - The script uses a JUnit reporter, an isolated HOME/TMPDIR, `GIT_ALLOW_PROTOCOL=file` and `no_network`.
  - The 12 `release:` lines and `Ungated: none` are present.

### 5. card-items.md

It is accurate and complete for 14 items: D-13, D-14, D-30, D-43, D-6/D-48, D-31, D-38, B2 (FFwd/Rew held during Ambient), the TODAY IN HISTORY 3 s item, the 60 s Wi-Fi/Month text item, ui_demo brightness 0.65, `UI: classic` written into the options file, the D-45 reversal on classic, and the D-47 archive-update snapshot. B1-B4 reach the card through spec section 6.

Additions before the card goes up:
- Minor 3: commands wait during an archive update.
- Minor 4: the FFwd-on-last-track choice.
- Minor 5: the narrowing of ruling 10.
- Item 10: fix the source of the router text.

### 6. Not verified

I ran nothing. Left for the validator and engineer:
- the pin hash itself
- byte identity of `to_panel` against `push_image` for 90 and 270 (minor 1)
- thread safety of the prebuild caches
- the H1-H6 human checks

## Fix marks

Round 1 (fixed by the fix dispatch, D-41 to D-52): B-1 [fixed], M-1 [fixed], M-2 [fixed], M-3 [fixed], M-4 [fixed], M-5 [fixed], M-6 [fixed], M-7 [fixed: archive_lock, D-47], M-8 [fixed: T9a/T9b/T9c], minors 1-6 [fixed].
Round 2 (after the owner's answer M7, D-53 to D-56): 1 [fixed: pack_panel(image, rotation)], 2 [fixed: adapters.OwnedLock], 3 [fixed: card item], 4 [fixed: owner answer M7, D-55], 5 [fixed: card route-back], 6 [fixed], 7 [fixed: PLAN T7], 8 [fixed: D-56], 9 [open: wording only, timing conclusion holds], 10a-d [open: wording or covered by the risk table; 10d is a discovery-note error with no effect].
