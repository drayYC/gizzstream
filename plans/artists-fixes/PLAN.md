# Plan: artists-fixes

Spec: `plans/artists-fixes/spec.md` (R1-R16, delta 2.1-2.13, D-641..D-646). Memo: `MEMO.md` (as recommended).
Amendments: `AMENDMENTS.md`. This plan gives only order, files and ownership; every behaviour is in the spec.

## Gates and assumptions

- HITL: memo answered (done). The spec approval (C2, by the owner) comes before T1 and covers the spec's `release:`
  lines. Phase 8 (owner review of the built work) comes after T9. Close then writes REPORT, and H1-H5 run on unit 1.
- The work is on `build/artists-fixes`, in one shared checkout. Test runs go one at a time. Each task runs the test
  files it names, and the full suite runs once, in T9.
- `test/test_artists_fixes.py` is shared by every task. Each adds its own `test_r<n>_` section.
- `~/.venvs/gizzstream` has Pillow with raqm, so references are drawn on the Mac.
- Live archive.org use is read-only: T6 (three item pages, plus at most one scrape query and one item page for H4's
  date) and T7 (`tools/artists.py check` for four ids). Never `GIZZ_ARCHIVE_TESTS=1`.

## Tasks

| # | Task | Files | Serves | Pred. | Owner |
| --- | --- | --- | --- | --- | --- |
| T1 | Base pins and the freeze measurement before any fix (ruling 9a): `reference-sha256.json` of the 73 PNGs under `test/reference/` at 07a810b other than S18 (67 screens, 6 anim strips; spec R14); the R11 harness (fake slow loader with at least 5 pages, an 18,000-record parse and store, the real render thread); the before numbers and the cause written to `freeze-measure.txt`; the R12 held-fade test written and shown failing. No production change. | `test/test_artists_fixes.py`, `test/fixtures/artists_fixes/reference-sha256.json`, `plans/artists-fixes/freeze-measure.txt` | R11, R12, R14 | approval | mason:engineer |
| T2 | Loader: per-call page size (1,000 for the waiting load only), per-page progress, the `started` keyword through `Archivary.__init__`, Phish as band 1, the :520 lambda, `_receive`, `on_collecting` and `Collecting.order`, `default_archive` adapter, the freeze fix from T1's cause | `timemachine/Archivary.py`, `timemachine/ui/app.py`, `timemachine/ui/states.py`, `timemachine/ui/anim.py`, `test/test_ui_app.py` (:3532 helper only), `test/test_artists_fixes.py` | 2.3 (page, reports, freeze), 2.9 loader side, R11, R13 (loader rows) | T1 | mason:engineer |
| T3 | Collecting screen: no crossfade, a carried angle, 0.15 s stepping, the 9+ window with `+N`, boxes, the S03b and S03c samples and references, the after numbers in `freeze-measure.txt`; listed tests updated | `timemachine/ui/anim.py`, `render.py`, `screens.py`, `app.py`, `test/ui_samples.py`, `test/reference/ui/screens/S03b-collecting-many.png`, `S03c-collecting-many-start.png`, `test/test_ui_render.py`, `test/test_ui_screens.py`, `test/test_artists_fixes.py` (test_ui_app.py:380 and test_fix_pack.py :838, :2042 stay unchanged) | 2.9, R11-R14 | T2 | mason:engineer (Mac, raqm) |
| T4 | Year knob over show-years; footer, name and dots on an empty date with one band; the parity tests updated; the `rig.turn("year")` users rerun and the failures updated | `timemachine/ui/adapters.py`, `timemachine/ui/states.py`, `test/test_ui_app.py`, `test/test_fix_pack.py`, `test/test_this_day.py`, `test/test_ui_menus.py`, `test/test_ui_input.py` (only those that fail), `test/test_artists_fixes.py` | 2.1, 2.2, R1, R2 | T3 | mason:engineer |
| T5 | Couldn't play hint, Stop and Month; `map_track`; the S18 sample and reference redrawn; the glyph checked on the picture | `timemachine/ui/states.py`, `timemachine/ui/app.py`, `test/ui_samples.py`, `test/reference/ui/screens/S18-fetch-failed.png`, `test/test_ui_app.py` (:2520), `test/test_artists_fixes.py` | 2.7, 2.8, R9, R10, R14 | T4 | mason:engineer (Mac, raqm) |
| T6 | MP3-only tracks. First the fixtures: copy four pages from `live/` minus `reviews`; fetch the three FLAC-shaped pages once; make `golden-tracks.json` with the base code (`git stash` is not used; a scratch worktree at 07a810b). Then the admission rule. | `timemachine/Archivary.py`, `test/fixtures/artists_fixes/meta-*.json`, `golden-tracks.json`, `test/test_artists_fixes.py` | 2.4, 2.11, R8, R9 (H4 route), Brief's list 5 and 6 (H4 date) | T5 | mason:engineer |
| T7 | Title scraped and kept; `title_place`; venue precedence; `fields-v3`; tool FIELDS and venue line; the live `check` run for the four ids; `titles.json` with expected lines reviewed row by row; pins updated | `timemachine/Archivary.py`, `timemachine/showdata.py`, `tools/artists.py`, `test/fixtures/artists_fixes/titles.json`, `test/test_artists.py`, `test/test_best_tape.py`, `test/test_showdata.py`, `test/test_artists_fixes.py` | 2.3 (title, marker), 2.5, 2.6, R3-R7, Brief's list 3, 4 | T6 | mason:engineer |
| T8 | Docs and the change log (D-641..D-646; the `fields-v2` history entry kept; no `19 px`) | `docs/ARCHITECTURE.md`, `docs/UI.md`, `docs/CODEMAP.md`, `agents/IMPLEMENTATION.md` | 2.12, R15 | T7 | mason:engineer |
| T9 | Full suite once (foreground, longest timeout); R14 exact check; a scope check of the diff against the release list and section 4; git checkpoint commits on `build/artists-fixes` (no push) | none new | R14, R16, section 4 | T8 | mason:executor, then orchestrator |
| V | The validation plan and pin (second architect dispatch), then the validator's run | `plans/artists-fixes/validation/` | V1, V2 | spec approved; run after T9 | mason:architect, mason:validator |
| Close | `REPORT.md` answers the Brief's list 1-8 in order | `plans/artists-fixes/REPORT.md` | all | Phase 8 | orchestrator |

**Order.** T1 comes before T2 because ruling 9a's measurement must exist before the fix it justifies. `Archivary.py`
is shared by T2, T6 and T7; `states.py` by T4 and T5; `app.py` by T2, T3 and T5; and all tasks share the test slot.
The tasks therefore run one after another, in this order. The only safe overlap is T8's prose, which may be drafted
during T6 or T7 (no tests, no counts).

## Acceptance and risk per task

- **T1.**
  - Acceptance: R11's harness runs and records a before number. The R12 test fails at the base for the stated reason.
    `reference-sha256.json` holds 73 entries, S18 not among them.
  - Risk: timing noise. Use best-of-3, and record the machine and the Python version.
- **T2.**
  - Acceptance:
    - R13's loader rows pass.
    - test_ui_app.py:3537 is untouched and passes; only the helper fake at :3532 gains `**kw`.
    - The fake loaders at test_ui_app.py:1311 and test_best_tape_app.py:243, the fake downloader at
      test_best_tape.py:662, test_ui_app.py:380 and test_fix_pack.py :838 and :2042 are unchanged and pass.
    - R11 at most 0.5 s as the best of 3 runs. The fix aims at 0.25 s, so V1's loaded full run keeps a margin.
  - Risk: a slower first download (memo 1a: Dead 34 s). `store_metadata` rewrites the period file every page, so
    measure that cost in T1's harness.
- **T3.**
  - Acceptance:
    - R12 and R13 pass.
    - `S03-collecting` keeps its base SHA-256.
    - Two new references are made with `--update-references NAME`.
    - The count at :543 is 70.
  - Risk: a blend left by the slot keeping only the newest unread post (render.py:312). Test with the held thread.
- **T4.**
  - Acceptance: R1 and R2 pass. S04c and S04d keep their base SHA-256. Each updated test is named in the report.
  - Risk: many year-knob tests fail. Update only those that fail, with the new expected date, and never delete one.
- **T5.**
  - Acceptance: R9, R10 and R14 pass for S18. The S18 sample's hint (test/ui_samples.py:197) equals `_cant_play`'s.
  - Risk: `·` is missing in Inter Medium 12, or `text.wrap` splits on it. If the glyph is missing, stop and report:
    that is a behaviour question, not a substitution to make.
- **T6.**
  - Acceptance:
    - R8 passes. `golden-tracks.json` was made by base code, and the report says how.
    - Brief's list 5: the number of the 126 rows of `live/mp3-only.json` that the 2.4 rule admits (format lists hold
      `VBR MP3`, `MP3` or `Ogg Vorbis` and no lossless format), per artist, labelled an estimate from scrape format
      lists, in the task report for REPORT 5.
    - H4's date: one date in the 26 lists whose only tape still gives no track under 2.4 (for example no `files`, or
      only non-audio or `64Kbps MP3` files). Confirm the date has one tape with at most one read-only scrape query,
      fetch its item page once minus `reviews` as a fixture, and prove with a `test_r9_` case that it reaches
      `cantplay`. Name it in the task report for REPORT 6.
  - Risk: an identifier is gone. Take the nearest item of the same shape and name it. If the jack or Sonos would need
    `GD.py` or `sonos.py` changed, stop: those files are outside the release.
- **T7.**
  - Acceptance:
    - R3-R7 pass.
    - The `test_showdata.py` purity and adversarial tests pass.
    - Every `titles.json` row has its `expected` value written down and checked by eye, with the rows that give no
      venue listed for REPORT 3.
    - Brief's list 4: the refresh time for all 26 folders, estimated from the request count (pages per artist at
      10,000 rows from `live/summary.txt`'s found counts) and that file's per-artist scrape times, beside R6's run of
      the real refresh over fixture folders; in the task report for REPORT 4.
  - Risk: a date form not seen in the four lists. Add it to the table with its source.
- **T8.**
  - Acceptance: R15 passes. The reviewer reads the docs against 2.12.
- **T9.**
  - Acceptance: the suite has no failure, and `test_artists_fixes.py` ran. `git diff --name-only 07a810b` holds only
    released paths and no section 4 path.
  - Checkpoint commits: one per task, or one in all, message `artists-fixes: <task>`.
  - The suite's wall time is recorded. Over 340 s (a third of V1's `timeout_s` 1020; base 307 s), stop and route
    back so V1's timeout is re-pinned before the validator runs.
  - H5's commands, for REPORT: move three `<id>_ids` folders (one of them `GratefulDead_ids`) from the box's metadata
    folder to a side folder, and put them back. Folder names are checked against `idpath` (Archivary.py:583); the
    commands are shown, not run.
  - Risk: the suite takes over 240 s. That is expected: the spec's Close limit line applies.

## Docs and git

- The docs change in T8 only. CODEMAP counts are refreshed after T7.
- Branch: `build/artists-fixes` from `main` at 07a810b. There is no push before Phase 8.
- The owner pushes and merges after H1-H5, as the brief says.

## Rollback

- Every change is in the box's code. Returning to `stable` (Brief's list 8) undoes it.
- `fields-v3` folders still load on old code: the extra `title` field is ignored, and an old box reads the marker as
  missing and refreshes once.
