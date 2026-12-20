# Plan: artists

Spec: `plans/artists/spec.md` (R1-R18, delta 3.1-3.8, GZ-D-044, D-638..D-640). Memo: `MEMO.md`. Amendments:
`AMENDMENTS.md`. This plan says only order, files and ownership; every behaviour is in the spec.

## Assumptions

- The spec is approved (C2) before T1. The approval covers the spec's `release:` lines, including the added
  `timemachine/artists.py`.
- Work is on `build/artists`, one shared checkout: test runs go one at a time. Each task runs the files it names; the
  full suite runs once, in T8.
- `test/test_artists.py` is shared by T1-T3, T5 and T6. Each adds its own `test_r<n>_` section.
- `~/.venvs/gizzstream` has Pillow 13.0.0 with raqm (checked 2026-12-19), so T6 can redraw references on the Mac.
- T4 needs archive.org from the Mac: read-only queries through the tool only.

## Tasks

| # | Task | Files | Serves | Predecessors | Owner |
| --- | --- | --- | --- | --- | --- |
| T1 | Reader, and the list with section 2's expected content | `timemachine/artists.py`, `timemachine/metadata/artists.json`, `setup.py`, `test/test_artists.py` (new: fixture, R1, R2, R3, R5 for `reason`/`kept`) | 2, 3.1, R1-R3, R5 | approval | mason:engineer |
| T2 | Performer query, filter, tag, paging, load filter, JGB set breaks | `timemachine/Archivary.py`, `test/test_artists.py` (R4-R9) | 3.2, R4-R9 | T1 | mason:engineer |
| T3 | The tool | `tools/artists.py`, `test/test_artists.py` (R10) | 3.3, R10 | T2 | mason:engineer |
| T4 | Live check of the 18 new artists; correct `artists.json`; keep the output | `timemachine/metadata/artists.json`, `test/test_artists.py` (R1), `plans/artists/live-check.txt` | 2, R1, Brief's list 1-3 | T3 | mason:engineer |
| T5 | Names, years, Artist list, start year, hold Play | `timemachine/ui/theme.py`, `app.py`, `states.py`, `test/test_artists.py` (R11-R13) | 3.4, R11-R13 | T4 | mason:engineer |
| T6 | Year bars, changed footer tests, nine references | `timemachine/ui/screens.py`, `test/test_ui_screens.py`, `test/test_fix_pack.py`, `test/reference/ui/screens/` (9 PNGs), `test/test_artists.py` (R14-R16) | 3.5, 3.7, R14-R16 | T5 | mason:engineer (on the Mac, raqm) |
| T7 | Docs and change log | `docs/AddingArchives.md`, `docs/ARCHITECTURE.md`, `docs/CODEMAP.md`, `docs/UI.md`, `README.md`, `agents/IMPLEMENTATION.md`, `test/test_artists.py` (R17) | 3.6, R17 | T6 | mason:engineer |
| T8 | Full suite once; scope check; git checkpoint on `build/artists` (no push) | none new | R18, section 5 | T7 | mason:executor, then orchestrator |
| Close | `REPORT.md` answers the Brief's list 1, 1b, 2-6 | `plans/artists/REPORT.md` | all | validation | orchestrator |

**Parallel work.** The tasks run one after another. The one safe overlap: the prose of T7 (not its test, not the
CODEMAP counts) may be drafted during T5 or T6, since it shares no file with them and runs nothing. T6's drawing code
shares no source file with T2-T4, but it shares `test/test_artists.py` and the test slot, so it stays in line.

## Acceptance and risk per task

- **T1.** Acceptance: R1-R3 and the R5 unit tests pass; `load` gives no problem for the shipped file. Risk: syntax newer
  than the box's Python; check the version the repo states before using `X | None` outside annotations.
- **T2.** Acceptance: R4-R9 pass. The literal `GratefulDead` query tests and the collection paging test are written and
  pass on the unchanged code first. `test/test_best_tape.py` and
  `test/test_best_tape_app.py` (refresh) still pass. Do not run `test/test_archivary.py` or set `GIZZ_ARCHIVE_TESTS`: it
  uses sudo and the network and deletes cached show lists. Risk: an
  endless paging loop (the stop rule needs the set of raw identifiers seen), and the tag missing in the refresh folder
  (its name is not the id).
- **T3.** Acceptance: R10 passes; `python tools/artists.py list` runs outside the box's environment. Risk: a traceback or
  URL in failure text.
- **T4.** Acceptance: `check` run live for AllmanBrothersBand, JerryGarciaBand, Osees and the 15 picks, output and run
  time saved in `live-check.txt`; list corrected per section 2 with Edit; R1 passes; Osees keeps 18 unless archive.org
  changed. Report: ids, kept counts, years, anything left out or narrowed, exact queries. Risk: archive.org slow or
  down. Then stop and report, do not write unconfirmed years. A difference that changes which artists are offered,
  other than the under-10 rule, goes to the orchestrator.
- **T5.** Acceptance: R11-R13 pass; `test_ui_app.py`, `test_ui_menus.py`, `test_ui_engine.py` pass with no edit. Risk:
  `set_listed` leaking between tests (the fixture clears it); `theme` importing the reader (the import test fails).
- **T6.** Acceptance: R14-R16 pass; `test/test_fix_pack.py` and `test/test_ui_screens.py` run whole and pass, with only
  the nine tests of spec 3.7 edited; `test_ui_app.py`, `test_ui_menus.py`, `test_ui_render.py` and `test_ui_engine.py`
  pass with no edit; `git diff --name-only` shows exactly the nine PNGs; the engineer looks at S04b, S04g
  and S15 and describes them. Every changed existing assertion is listed with old and new value. Risk: other references
  redrawn by mistake (name them on the command line); a Pillow without raqm (the tool must say so: stop).
- **T7.** Acceptance: R17 passes; CODEMAP counts taken from the tree; no doc still describes 19 px bars, folders as the
  Artist list, or the 1880 rule for listed ids. Risk: stale line references.
- **T8.** Acceptance: full suite passes once, count at least the base's plus the new tests; nothing of section 5 in
  `git diff --stat main`. Risk: the run takes about 5 minutes; one foreground run with the longest timeout.

## Human steps (HITL)

1. Memo: answered (1a, 2a, 3a, 4a).
2. Spec approval (C2), before T1. The card shows the added release path.
3. Phase 8, and the checks H1-H4 on unit 1, as in the brief. Merge and the move to `stable` are the owner's.

## Watch for

- Ruling 12 on denials applies to every task (spec section 8).
- No agent reads `.env*`, writes under `~/.mason`, or pushes.
- The validation plan is a separate architect dispatch; it adds only its pin line and listing to the spec.
