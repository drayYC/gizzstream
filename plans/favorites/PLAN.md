# Plan: favorites

Companion of `plans/favorites/spec.md`: the spec says what, this file says in which order, by whom and how it is checked.
Decisions are in `plans/favorites/AMENDMENTS.md`.

## Gates and assumptions

- No code before the owner's recorded approval of the spec (C2). Route-backs B1 to B7 are built at their defaults unless
  the owner changes them on the approval card.
- Branch `build/favorites` from `main` at fc826bd. One checkout, so tasks and test runs go one after another.
- Python is `~/.venvs/gizzstream/bin/python`. `GIZZ_ARCHIVE_TESTS=1` is never set. No test reaches the outside network.
- No task runs with secrets loaded. A denied call is reported, not routed around (spec R43).
- "Focused run" means `test/test_favorites.py` and the files the task names. Each task ends with one. The full suite runs
  once, in T12.

## Tasks

All owners are `mason:engineer` but where said. Every task writes its own tests in `test/test_favorites.py`, first.

| # | Task | Files | Serves | Pred. |
| --- | --- | --- | --- | --- |
| T1 | Test file and its harness: temp HOME and store root, a guard that refuses any address but localhost, a fake archive.org on localhost (pages, files, 302, 404, 503, short, cut, slow, no length), fake clock, fixture pages (one copy-first with an unnumbered original, one with a `_vbr` stem, one out of order). Then the title fix, the reorder guard and the atomic page write. | `test/test_favorites.py`, `test/fixtures/favorites/`, `test/fixtures/artists_fixes/golden-tracks.json`, `timemachine/Archivary.py` | R38 | approval |
| T2 | `BaseTape` `raw`, `page`, `saved`, `box`; `build_tape` for archive.org and phish.in; `copy_plan`; offline candidates | `timemachine/Archivary.py`, `timemachine/favorites.py` | R20, R27 (plan), R28 (build) | T1 |
| T3 | `Store`: layout, index, set-aside, purge of `removed` entries only, unlisted copies kept, card names, safe delete, `held`, `rows` | `timemachine/favorites.py` | R1 (one per key), R17, R18, R19 (store), R26 (rows) | T2 |
| T4 | `Copier`: https-only requests (allowed origin injected in tests), waits, refusals, sizes, 2 GB rule, restart, stop, messages | `timemachine/favorites.py` | R21 to R27 | T3 |
| T5 | `answers` and `FileServer` | `timemachine/favorites.py` | R30 (probe), R35 to R37 | T3 |
| T6 | Player seams: jack paths, box addresses with their MIME types and lengths, `_saved_files` from the tape's own page, the coordinator's address | `timemachine/GD.py`, `timemachine/sonos.py` | R29, R31, R32 | T5 |
| T7 | Drawing: heart, `ShowView.fav`, `text_key`, row kind `favorite`; samples and the 8 references | `timemachine/ui/screens.py`, `timemachine/ui/prebuild.py`, `test/ui_samples.py`, `test/reference/ui/screens/S25*.png`, `test/test_ui_screens.py`, `test/test_fix_pack.py`, `test/test_artists_fixes.py` | R5 (draw), R8, R39 (new) | T1 |
| T8 | Menu: FAVORITES row, level and rows (no loaded dot yet), the helper that gives the show the box is on, `Snapshot.unsavable`, `Tape.savable`, highlight, progress on the list, remove asked from the list; S10a-c redrawn, their pins and the old row lists | `timemachine/ui/menus.py`, `timemachine/ui/states.py`, `timemachine/ui/adapters.py`, `test/reference/ui/screens/S10*.png`, `test/fixtures/artists_fixes/reference-sha256.json`, `test/test_ui_menus.py`, `test/test_this_day.py`, `test/ui_samples.py`, `test/test_artists_fixes.py`, `test/ui_fakes.py` | R6, R7 (all but the dot), R9 (the list), R11 (from the list), R39 (S10) | T7 |
| T9 | Controller: the Controller half of R1 (deciding `loaded` from the playing screens and from the Dial, and the SAVE THIS SHOW action, which sends `fav_save` for the menu's origin), `Loading.band`, `Tape.foreign`, the `play` command with a band, foreign rules, list controls and random, the loaded dot; labels, YEAR hold and press, remove asked from the hold, notice, heart on the views | `timemachine/ui/states.py`, `timemachine/ui/menus.py` | R1 (Controller half), R2 to R5, R7 (dot), R9 (the heart on other screens), R10, R11 (from the hold), R12 to R15 | T8 |
| T10 | App, first half: the `Favorites` object and the seam, save (`loaded` or `_pick`) and remove, boot order, stop, `main` | `timemachine/ui/app.py`, `timemachine/favorites.py` | R1 (app half), R4, R21, R41, R42 | T4, T9 |
| T11 | App, second half: which tape plays, the lock, the probe on a load and on a switch to a room, the switch that keeps its tape, `held`, warm-up, the log line | `timemachine/ui/app.py`, `timemachine/favorites.py` | R14, R16, R19, R28, R30, R31, R33, R34 | T6, T10 |
| T12 | Docs and the change log, from GZ-D-045 and D-647; the log entry says R38 closes open finding 43 of artists-fixes. Then the full suite once, in the foreground (`mason:executor`), in V1's parallel groups: `python3 plans/favorites/validation/v1-favorites-tests-pass.py` from the repo root. Then the picture hashes, and the diff against the release list and spec section 7 | `docs/UI.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/CONTEXT.md`, `agents/IMPLEMENTATION.md`, `test/test_favorites.py` | R39, R40, all | T11 |
| V | Validation plan and pin (second architect dispatch, before the approval card), then the validator's run after T12 | `plans/favorites/validation/` | Brief, Validation | spec review |
| Close | `REPORT.md` answers the Brief's list 1 to 9 in order, with the block and unblock commands; item 7 says finding 43 of artists-fixes is closed (its own folder is not edited) | `plans/favorites/REPORT.md` | R43, all | review |

**Order.** T1 to T12 as numbered. The pure pieces (T1 to T5) come before anything that uses them. The Controller (T8, T9)
comes before the app (T10, T11), as its commands and messages are the contract. `favorites.py` is shared by T2 to T5, T10
and T11, and `states.py` by T8 and T9, so no two tasks run at the same time.

## Acceptance and risk per task

- **T1.** Accept: R38's tests pass; in `golden-tracks.json` only the 25 null `track` values of the cantor tape change, in both
  its lists, and its test is untouched. The digest test of R38 has the constant
  `4c414c397eec1a0cfc5560706ac1d92d1ae6b1b202955f10a18cb77bedd6ccca`, computed from the fc826bd file. The copy-first tests are first seen to fail on the base. Risk: a reorder that drops
  an unnumbered track; a KeyError path or the `_78` skip changed by the split; keep both in the second pass.
- **T2.** Accept: a tape built from a record gives the same tracks as the archive's own object for every fixture page; the
  network guard is never hit. Risk: `place` and the set data: set both before `venue()` is read.
- **T3.** Accept: the store tests of R17 to R19, and an import that makes no folder. Risk: deleting. The delete helper has
  its own tests before anything calls it, and no code path deletes a folder that no entry names.
- **T4.** Accept: R21 to R27 with no real sleep, as clock and wait are injected. Risk: a stop during a blocked read; `stop()`
  closes the response.
- **T5.** Accept: R35 to R37 on 127.0.0.1. A server that a test starts is stopped in that test. Risk: one time-out over a
  whole `sendall`; test with a slow reader.
- **T6.** Accept: `test/test_sonos.py` and the jack tests pass unchanged. Risk: `_judge` by name with duplicates; use the
  `World` fake for offline loads.
- **T7.** Accept: every old reference is equal before S25 is added; the new ones are looked at, not only pinned. Risk: a
  picture drawn with a text engine other than raqm; use the named Python.
- **T8.** Accept: S10a-c are the only old pictures changed (`git diff --stat`). Row lists in old tests change by the one row
  only. Risk: the `sel` of S10c moves with the row; pick the same row as before by name.
  T8's tests feed rows and a loaded show by hand; nothing in them needs `Loading.band` or `Tape.foreign`.
- **T9.** Accept: `fav_save` carries the right band, date and `loaded` from Playing, Paused, Stopped, End of show and the Dial
  (playing, stopped, another band's show), by the hold and by SAVE THIS SHOW; the same-date tests of R12 and R13; `test/test_ui_app.py` passes unchanged. Risk: a place that sets the
  Dial's date is missed; the test lists every `model.set_date` call in `states.py` and covers each.
- **T10.** Accept: with `favorites=None` the old app tests pass unchanged; no `fav-copier`, `fav-server*` or `ui-*` thread is
  left after `App.stop`. Risk: a store
  error that stops the boot; test with an unreadable folder.
- **T11.** Accept: a load of a show that is not a favorite makes the same calls as the base, and a switch
  leaves the loaded tape's identifier, kind and count as they were; R34's route Stop, then Select, gives the offline tape. Risk: `archive_lock` held over
  the network; the lock spy fails the test.
- **T12.** Accept: R40's test and the old doc tests pass; counts in `docs/CODEMAP.md` are measured; nothing failed in the full
  suite, `test/test_favorites.py` ran, and no path is outside the release list.

## Docs and git

- One checkpoint commit per task on `build/favorites`. The orchestrator pushes that branch and opens the pull request at
  Close. No agent pushes the default branch.
- `coding-flow-state.md` is the orchestrator's.

## Rollback

Revert the merge commit. The older program ignores `~/.gizzstream/favorites/`; the clear command in `docs/UI.md` frees the
space. The options file is not changed, and the older program can read pages written by the title fix.
