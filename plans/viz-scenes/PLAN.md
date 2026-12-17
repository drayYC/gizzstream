# PLAN: viz-scenes

Spec: `plans/viz-scenes/spec.md` (owns WHAT; requirements R1-R29). This file owns HOW and order only.
Size: Standard. Gates: spec approval (C2), Phase 8 owner checks (H1-H4 in the spec). Memo answered.

Python is `~/.venvs/gizzstream/bin/python`. "Ref" is `plans/viz-scenes/design/`, read only.

## Tasks

Each task is one dispatch. "Check" is what the engineer runs in Phase 5, one run at a time in the checkout; scratch
checks live in the session's scratch folder, with HOME set to an empty folder there, and are not committed.

| Id | Title | Files (exclusive in its wave) | Pred. | Acceptance | Risk | Owner | Check |
|---|---|---|---|---|---|---|---|
| T1 | Color styles and the collection argument: OKLab, six styles, `Scene.__init__`, `make_scene` | `timemachine/ui/viz.py` | C2 | R8; R5 (argument part); shipped `Palette` methods and the nine scenes give the same bytes | Med: a style off by one step shows in every later parity check | engineer | `test/test_ui_engine.py` all green; scratch compare of each style with Ref |
| T2 | Art packs: `artpack.py`, 27 files copied, packaging | `timemachine/ui/artpack.py`, `timemachine/ui/art/`, `setup.py` | C2 | R19, R20, R22 (`icon_mask`), R23, R21 (`wallpaper_motifs`) | High: odd owner files; one lock shared by two threads | engineer | scratch pass over R20's list; sprites and stencils equal Ref's `convert_*`; copies compared by hash |
| T3 | Scenes 1 of 4: helpers `_Drift`, `_Glow`, `_Points`, `_Roto`; `Liquid`, `Milk`, `Scope`, `Strings`, `Infinity` | `timemachine/ui/scenes.py` | T1 | R1 for these five; no shipped class in the diff; classes not yet in `SCENES` | Med: order of random draws | engineer | scratch parity against Ref at R1's times, both geometries, two bands |
| T4 | Scenes 2 of 4: `Stars`, `Fire`, `Drip`, `Storm`, `Aurora`, `Fuse` | `timemachine/ui/scenes.py` | T3 | R1 for these six | Med: `Fire` and `Drip` keep state between frames | engineer | as T3 |
| T5 | Scenes 3 of 4: `Lino`, `Rings`, `Scales`, `Fuzz`, `TieDye` | `timemachine/ui/scenes.py` | T4 | R1 for these five | Low | engineer | as T3 |
| T6 | Scenes 4 of 4: `_Wallpaper`, `Roses`, `Flash`, `Dvd` | `timemachine/ui/scenes.py` | T2, T5 | R1 for these three; R21; R22 (scene part) | Med: pack and scene must agree on sizes | engineer | as T3, with the same collection on both sides; a band with stencils only falls back |
| T7 | Tables and rules: `SCENES`, lists, `DEEP`, `BAND_DEEP`, `NOT_HOME`, `CUES`, `cue_words`, `cue_for`, `next_scene`, `other_scene`; `viz.show_scenes` | `timemachine/ui/scenes.py`, `timemachine/ui/viz.py` (`show_scenes` only) | T6 | R6, R7, R13, R14; R5 (28 names) | Med: home scenes move for five bands | engineer | scratch table of every rule; `test/test_ui_engine.py` fails only as listed below |
| T8 | Colors by band and era: two `BANDS` rows, `ERAS`, `show_colors`; `records.art`; `screens.scene_for` | `timemachine/ui/theme.py`, `timemachine/ui/records.py`, `timemachine/ui/screens.py` | T7 | R9, R10, R11, R12 | Med: Travel must keep the band palette | engineer | scratch remake of `eras.png` and `records.png` |
| T9 | Settings: `eras` and `cues` | `timemachine/ui/settings.py` | T7 | R24 | Low | engineer | scratch good and bad values; the settings tests of `test/test_ui_app.py` |
| T10 | Warm path: `Ambient`, `warmed_scene`, `_live`; `SceneWarm`; `App.warm_scene` (not yet passed to the controller) | `timemachine/ui/anim.py`, `timemachine/ui/prebuild.py`, `timemachine/ui/app.py` | C2 | R16; R17, R18 (holder parts: a cancel before, during or after the build keeps no scene); `App._receive`, `render.py` and class `Builder` not in the diff | High: the scene crosses two threads | engineer | `test/test_ui_render.py`, `test/test_ui_app.py`, `test/test_ui_menus.py` green |
| T11 | Controller: shown and wanted, `next_scene` inputs, repeat rule, caption; `warm_for` passed in by `app.py` | `timemachine/ui/states.py`, `timemachine/ui/app.py` (the `Controller(...)` call) | T7, T10 | R15, R18, R17 (whole path); `__init__` sets every `_amb_*` field, the pending record and the last melt's time before `_enter("boot")`; `on_position` not in the diff; edits clear of show-end's hunks | High: step, caption and cancel must hold on every path | engineer | scratch walk of every row of the spec's controller table with the fake clock |
| T12 | Existing engine tests updated by design | `test/test_ui_engine.py` | T7, T8 | R27, R3 (golden part), R4 (rule tests over 28) for this file | Med: a pin must not be loosened to pass | engineer | `test/test_ui_engine.py` green |
| T13 | Existing app tests updated by design; pictures | `test/test_ui_app.py`, `test/reference/ui/` | T8, T9, T11 | R27 for this file; R28: every FAIL of `tools/render_screens.py` explained by rulings 4 to 6 before `--update-references`; list kept for REPORT.md | Med: a real defect could hide in a rewritten picture | engineer | the four `test/test_ui_*.py` files other than the engine one, green |
| T14 | Docs | `docs/UI.md`, `docs/CODEMAP.md`, `docs/ARCHITECTURE.md`, `docs/CONTEXT.md`, `agents/IMPLEMENTATION.md` | T7, T8, T9, T11 | R29 | Low | engineer | the docs example test of `test/test_ui_engine.py` |
| T15 | Tests 1 of 4: parity, strips, the nine hashes, scene rules, styles, frame time | `test/test_viz_scenes.py` | T12, T13 | R1, R2, R3, R4, R5, R8, R25 | Med: Ref changes module tables when asked to | engineer (Phase 9) | `test/test_viz_scenes.py` |
| T16 | Tests 2 of 4: lists, home, accents, eras, sheets, `next_scene`, settings, imports | `test/test_viz_scenes.py` | T15 | R6, R7, R9, R10, R11, R12, R13, R14, R24, R26 | Low | engineer (Phase 9) | same |
| T17 | Tests 3 of 4: packs, wallpapers, icon, packaging | `test/test_viz_scenes.py` | T16 | R19, R20, R21, R22, R23 | Med: each bad input needs its own file | engineer (Phase 9) | same |
| T18 | Tests 4 of 4: controller and renderer | `test/test_viz_scenes.py` | T17 | R15, R16, R17, R18 | High: must use events and the fake clock, never a sleep | engineer (Phase 9) | same |
| T19 | Full suite and scope check | none (reads only) | T14, T18 | no test failed; `test_viz_scenes.py` has a passing test for each of R1 to R26 and a case for each scene of R1 to R3; R27: no test name at 0ded49c is missing; changed files inside the `release:` list; spec's out-of-scope list holds | Low | executor (Phase 9) | full suite once, JUnit XML |

### Waves and shared files
- W1: T1, T2, T10. W2: T3. W3: T4. W4: T5. W5: T6. W6: T7. W7: T8, T9, T11. W8: T12, T13. W9: T14. Phase 9: T15 to
  T19 in order.
- Independent of each other: T1, T2 and T10; then T8, T9 and T11; then T12 and T13. They touch different files, but share
  one checkout: test runs still go one at a time.
- Not independent: T3 to T7 all edit `scenes.py`; T1 and T7 both edit `viz.py`; T10 and T11 both edit `app.py`; T15 to T18
  all edit `test_viz_scenes.py`.

### The existing suite during Phase 5
| After | Fails by design | Put right by |
|---|---|---|
| T1 to T6, T10 | nothing | a failure here is a defect |
| T7 | `test_ui_engine.py`: scene names, order and count, lists, home scene, textures and records of the five bands, scratch buffers; `test_ui_app.py`: the scene count; pictures of shows whose home scene moved | T12; T13 |
| T8 | `test_ui_engine.py`: band table, record pins; pictures of Billy Strings, Panic, Dead and Gizz shows | T12; T13 |
| T9, T11 | `test_ui_app.py`: field list of a band; a melt expected in the tick of the track change, where the real `App` is used | T13 |
| T13 | nothing | a failure here is a defect |

The spec's "Existing tests and pictures" section says what each file may change. Any other failure is reported, not
edited away.

### Notes for the tasks
- T3 to T6, T15: Ref keeps its scenes out of `SCENES` until `register()` is called, and that call changes the repo's own
  tables. A scratch process may call it; a test never does. A test builds Ref classes directly.
- After T1, `Scene` sets `self.collection`, which hides the class attribute `collection` of Ref's `_Wallpaper`: pass
  `collection=cls.collection`. Ref's `Dvd` reads `gizz_viz2._context["collection"]`: set it, and put it back.
- After T7, Ref's `GENERAL2` is built from a table that already has its names: pin lists as literals in the tests.
- T15's strips repeat `render_viz2.run()`'s calls exactly, the repeated first call of each interval included; scenes that
  keep state differ otherwise.
- T15's nine hashes are taken from a checkout of 0ded49c in the scratch folder, not from the build branch.
- T13: `tools/render_screens.py` always exits 0; read its FAIL lines.
- T11: today `_amb_*` is set after `_enter("boot")`; move that line up, and do not set the fields again after it. `_pending`
  is already the player commands' name in `states.py`; give the pending record another.
- T15 to T18: V1 fails without the spec's naming rule. Name each test `test_r<n>_...` after the requirement it proves, at
  least one for each "Tests: V" requirement of the task. T15: R1, R2 and R3 are parametrized by scene name, the name being
  a whole part of the id between dashes. A test that proves two requirements is written as two. Code review checks that
  each test proves its requirement; V1 cannot.
- T18, R17: hold the fake first frame with events, and only on `ui-prebuild`. On any other thread it adds 150 ms to the fake
  clock and returns, so wrong code fails and does not hang. Every wait on an event has a limit that fails the test.
- T18, R15: pick a Dead date whose home scene is `trails` through `show_scenes`; do not write one in from memory.
- An engineer whose scripted file change is denied makes it once with Edit or Write, then reports (brief, ruling 13).

## Phase steps
1. Phase 3: reviewer reads spec, PLAN and AMENDMENTS. The second architect dispatch then writes
   `plans/viz-scenes/validation/` and the `validationSha256:` pin; the spec is otherwise unchanged.
2. C2 approval by the owner. Phase 4: branch `build/viz-scenes` from main; `plans/viz-scenes/`, with `design/` as
   delivered, is committed there. It needs no task.
3. Phase 5: T1 to T14 by wave. Phase 6: review. Phase 7: the validator runs the pinned plan; checks that need
   `test_viz_scenes.py` run after Phase 9, in Phase 11.
4. Phase 8: owner checks H1 to H4 on the box. Phase 9: T15 to T19. Phase 10: test review. Phase 11: validation.
5. `REPORT.md` answers the brief's seven points in order, and has `## Mason friction` (ruling 13).

## Assumptions
- show-end (PR 15) may merge first. Then main is merged into the build branch, not the other way round, and T11's and
  T10's diffs are looked at again for `states.py` and `app.py`.
- Reference pictures are made on the Mac with raqm, as in earlier builds.
- The box's speed is known only at H1. If a scene is under 19.5 fps there, that is a fix in this build or a waiver.
