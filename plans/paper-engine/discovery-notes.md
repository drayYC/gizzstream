# paper-engine: discovery notes (index)

## Brief claims checked

Every claim in "Facts about the repo" holds at 23cd9d8, except these:

| Claim | Found | Where |
| --- | --- | --- |
| Every run today has `rate = 20.0` | `_MenuRun.rate = 2.5`; all others 20.0 | `timemachine/ui/anim.py:878` |
| `_push` has four ways of sending | a fifth: boxes with no `ready`, cropped from the image | `timemachine/ui/render.py:817-822` |
| Reference tests are "skipped or failed" without `raqm` | they fail, never skip | `test/test_ui_screens.py:31-35` |
| `fps_cap: 20` is in the file of most boxes | the write is confirmed; how many boxes have it cannot be read from the repo | `timemachine/ui/settings.py:234-243` |

No requirement rests on a claim that differs. The first row does not hurt ruling 6: a run never goes faster than its own `rate`.

Run by the orchestrator on this Mac (Python 3.13.18, Pillow 13.0.0, numpy 2.5.5, raqm on): `check.py states`, `bands` and `shows` find 0 problems (1 s, 35 s, 44 s). `render.py --compare` redraws everything in 3 s; see the last section. Design references: screens 2.2 MB, strips 2.8 MB; no file over 500 KB; no `core.hooksPath`, so no pre-commit hook runs here.

## The four areas

- `discovery-notes-renderer.md`: render.py, display.py, anim.py: state, Display calls, push paths, frame kinds, timing.
- `discovery-notes-app.md`: settings, `app.main`, the first load, callbacks, `ui_switch.py`.
- `discovery-notes-design.md`: the design package: imports, paths, tools, RGB565, `Sender`, where the brief differs from it.
- `discovery-notes-tests.md`: test rig, packaging, demo tool, validation pattern, stale docs.

## What the design must settle (from all four)

1. `test/test_artists_fixes.py:292` fails on any new PNG under `test/reference/`, and `test/test_wifi_packaging.py:32-40` fails until `papermoon` is in `setup.py`.
2. `tools/papermoon/soak.py` imports `hands` in one mode, and ruling 10 keeps `hands.py` in the design folder.
3. `render.py --compare` treats a missing strip as a difference; ruling 11 wants only the present ones compared. Its `REFERENCE` path and the tools' `sys.path` lines change with the move.
4. An RGB565 picture turned into RGB by `core.from565` and dithered again is not the same picture. This touches the hold bar and crossfade over such a frame.
5. Today's `Pillow` frames must keep `viz.to_panel` in the paper look, because `core.to565` differs in a few pixels.
6. The model `Sender` loses the newer picture when its wait times out. What the renderer does with a picture when the bounded wait ends is open.
7. The state set from a push's result today (`_drawn`, `_resend_at`, `_light_after`, `_told`, tiers, stats) becomes known late.
8. `_Tiers.add` is written for exactly three tiers.
9. `settings.save` writes every `SETTING_KEYS` key on a box with no file, so `look` and `paper_fps` need the care `art` gets. It also writes from the picture taken at start, so a running app can undo `ui_look.py --no-restart`.
10. A test that calls `app._load()` with paper settings would freeze the test process's objects unless that is guarded.
11. `docs/UI.md` must hold exactly one python block.
12. The demo tour through `ui_demo.main` is not deterministic; the pinned byte stream needs a driven clock and `step()`.
13. H3 runs the design folder's own copy and its own `Sender`, not the installed code.
