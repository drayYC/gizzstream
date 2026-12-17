# Review findings: viz-scenes (Phase 3)

## Round one (spec blob b6be4e6b)

1. MAJOR, medium. spec.md, `next_scene`/`other_scene`, R15. At step 0 `_amb_scene` is "" while the home scene `names[0]` is on screen, so a first 3-minute pick that equals the home scene is not caught (deep list `stars, milk, trails` with home `trails`). Fix: when `_amb_scene == ""` pass `names[0]` as current; say the rule applies only when `next_scene` returns the current scene. [fixed]
2. MAJOR, medium. spec.md, `__init__` and `_enter`, against states.py:172 and :179. `__init__` calls `_enter("boot")` before the `_amb_*` fields exist, so `_enter` cancelling the pending record raises AttributeError at construction. Fix: set the fields before the first `_enter`; say it in T11 too. [fixed]
3. MAJOR, medium. validation V1. One trivial passing test in `test_viz_scenes.py` satisfies V1. Fix: require named tests (per scene, pinned hashes, warm path) or a floor. [fixed]
4. MINOR, medium. spec.md, `SceneWarm`. How a cancelled holder drops its scene is not said (`Builder.step` clears `frames`); a job queued after `Builder.stop()` never finishes. Fix: hold the scene in `frames`, cleared on cancel; a pending record is dropped by `_enter` or a newer step and never waits on a dead builder. [fixed]
5. MINOR, medium. spec.md R17. Under a fake clock the printed longest frame is fake time. Fix: say what the test measures, and that real frame times are H1's. [fixed]
6. MINOR, medium. spec.md, controller table. The first "last melt posted" time after `_open_ambient` is not given. Fix: state it. [fixed]

Not read by this reviewer: settings.py, records.py, SPEC-VIZ.md, render_viz2.py, test/ internals, the area notes files.

## Re-review (fix diff, spec blob c079f27e)

No findings. The reviewer read the spec diff, every validation file, and the code the fixes rest on (`states.py`, `prebuild.py`, `anim.py`, `render.py`). Left for the code review: that each `test_r<n>_` test proves its requirement, and that every wait on an event in the R17 test has a limit.
