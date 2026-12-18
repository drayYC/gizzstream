# Plan: art-packs

Spec: `plans/art-packs/spec.md` (requirements R1-R18, delta 3.1-3.12, D-626..D-634). Memo: `MEMO.md`.
This plan says only order, files and ownership; every behaviour is in the spec.

## Assumptions

- The spec is approved (C2) before T1 starts; the approval covers `timemachine/ui/`, `tools/art_pack.py`,
  `tools/pi_bench.py`, `docs/`, `README.md`, `agents/IMPLEMENTATION.md`, `test/`.
- One shared checkout: test runs go one at a time (`pytest` of the files named, not the full suite, until T9).
- `test/test_art_packs.py` is shared by T1-T5 and T7, so those tasks never run at the same time.

## Tasks

| # | Task | Files | Serves | Predecessors | Owner |
| --- | --- | --- | --- | --- | --- |
| T1 | artpack additions: `peek`, `inspect` recorder, `PREVIEW_ROOTS`, `preview` | `timemachine/ui/artpack.py`, `test/test_art_packs.py` (new: fixtures, R8 peek, R11 recorder unit, R12 preview reset) | 3.2, R8, R11, R12 | approval | mason:engineer |
| T2 | `overlay.py` port: constants, `Art`, `prepare`, `prepared`, `warm`, switch, `for_scene`, `Overlay`, `clear` | `timemachine/ui/overlay.py` (new), `test/test_art_packs.py` (reference loader, R1, R2, R4) | 3.1, R1, R2, R4 | T1 | mason:engineer |
| T3 | Wiring: `screens.scene_frame`/`ambient`, `anim._Live`/`_live`/`_AmbientRun.frame`, `prebuild.ArtWarm` and `SceneWarm.build`, `App._warm`, `settings.art` | `timemachine/ui/screens.py`, `anim.py`, `prebuild.py`, `app.py`, `settings.py`, `test/test_art_packs.py` (R5-R9) | 3.3-3.7, R5-R9 | T2 | mason:engineer |
| T4 | `tools/art_pack.py`: CLI frame, help, `add`, `check` | `tools/art_pack.py` (new), `test/test_art_packs.py` (R10, R11, R14) | 3.8, R10, R11, R14 | T1 | mason:engineer |
| T5 | `tools/art_pack.py`: `sheet`, `push` | `tools/art_pack.py`, `test/test_art_packs.py` (R12 sheet, R13) | 3.8, 4, R12, R13 | T3, T4 | mason:engineer |
| T6 | `pi_bench.py`: `run_packs`, `run_art`, `main` order; bench tests | `tools/pi_bench.py`, `test/test_ui_engine.py` | 3.9, R15 | T3 | mason:engineer |
| T7 | Band-frame row 2, speed within 2x, no new art files | `test/test_art_packs.py` (R3, R16, R17) | R3, R16, R17 | T5 | mason:engineer |
| T8 | Docs | `docs/UI.md`, `docs/CODEMAP.md`, `docs/ARCHITECTURE.md`, `agents/IMPLEMENTATION.md` | R18, 3.11 | T5, T6 | mason:engineer |
| T9 | Full suite once, import-bound test, git checkpoint on the build branch (no push) | none new | all | T6, T7, T8 | mason:executor, then orchestrator |
| Close | `REPORT.md`: quotes the `R16 <kind>:` and `R8:` lines V1's run echoes | `plans/art-packs/REPORT.md` | R8, R16 | V1 | orchestrator |

Parallel without file overlap: T6 and T7 (distinct files); T8 follows T6, whose bench lines it documents. T4 may run beside T2 or T3 only if
it writes its tests to a scratch file merged by the next serial task; default is serial T1 > T2 > T3 > T4 > T5.

## Acceptance and risk per task

- **T1.** Acceptance: R8 `peek` test passes with the lock held by another thread; `inspect` returns every
  problem even after the same one was logged; `PREVIEW_ROOTS is None` after `preview` raises; existing
  `test_ui_*` artpack tests pass unchanged. Risk: changing default-state behaviour of `_note`/`_key`; watch
  that the log line count stays once per process.
- **T2.** Acceptance: R1, R2, R4 pass against the reference loaded from `plans/viz-scenes/design/`. Risk:
  uint8 overflow in fade tables (cast to uint16 first); `stencils`/`sprites` must stay assignable lists for
  `overlay_frame`.
- **T3.** Acceptance: R5-R9 pass (with R8's warm-raises and prepare-mid-build tests, R9's new and broken file); `test_ui_screens.py`, `test_ui_app.py` (import bound), `test_viz_scenes.py`
  pass unchanged. Risk: an overlay reaching Opening's pre-built frames (R5 byte test catches it); `settings`
  import cycle (overlay imports only artpack, viz).
- **T4.** Acceptance: R10, R11, R14. Risk: writing outside `<root>/<Collection>/`; name check must run
  before any `mkdir`.
- **T5.** Acceptance: R12, R13; no real `rsync`/`ssh` is run by any test (injected `run`; V1's `PATH` shims fail a real call). Risk: `--delete`
  target; `PREVIEW_ROOTS` left set after an error.
- **T6.** Acceptance: R15; `test_pi_bench_imports` unchanged. Risk: `run_packs` must run before `run_math`.
- **T7.** Acceptance: R3 under 2/255 per band, R16 best of 5 within 2x, R17. Risk: timing flake: best-of-N
  only, no absolute ms.
- **T8.** Acceptance: R18 items present (the four bench lines as T6 prints them); counts in CODEMAP right;
  `docs/UI.md` adds no `python`-fenced block: it must keep exactly one (`test/test_ui_engine.py:1668-1672`), so
  new examples use `text` or plain fences. Risk: docs claiming behaviour the code lacks.
- **T9.** Acceptance: full suite green; one commit on a `build/art-packs` branch. Risk: a slow suite: run once
  in the foreground with the longest timeout.

## HITL

Memo answered. Gates left: spec approval (before T1), Phase 8 (after T9). H1-H4 (brief) are owner steps on
the box after merge-ready.
