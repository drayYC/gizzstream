# Review findings: ui-engine

## Phase 3, round one (spec blob 470eaf07)

CHANGES-REQUESTED is not warranted: PASS, 0 blockers. There are 2 major and 3 minor findings. I read everything in scope and found no blocker in the brief mapping, the contracts or the validation files.

What I checked and found sound:
- **Brief coverage:** all nine rulings, every validation bullet and all six list items trace to a requirement and a task. T3 to T10 cover all 27 section 7 keys exactly once.
- **Scope:** nothing exceeds ruling 9. `year_range`, `band_scenes`, `clear_art` and the `overrides` argument on `show_scenes` are needed to make ruling 2's overrides readable and testable (D-6, D-9).
- **Contracts:** these match the reference.
  - The `to_panel` x-before-y order and the other y-before-x signatures.
  - `Geom`, `Palette` dtypes and `Rand` (I hand-checked `Rand(1)` first value 270369).
  - The constants and the `art()` key `(collection, tuple(date), scene)`.
  - `band()` staying a 3-tuple.
  - The R24 paste at (2, -16): record centre (136,34) minus radius 50, minus the box origin (84,0).
- **Validation files, per Phase 3 item 5:**
  - V1 makes no secret-store call and has no network path. The `no_network` audit hook is the only network code.
  - It reads nothing outside the repo except the `~/.venvs/gizzstream` interpreter. It never touches `MASON_SESSION_STATE`.
  - It prints only test names and first error lines.
  - `target_free` is true, and the script reaches no server.
  - The REQUIRED dict, section 7 and the planted XML all hold the same 27 keys.
  - The before signature `V1: no test from test/test_ui_engine.py passed` is what `judge()` prints with `engine == 0`.
  - `synthetic` is justified, and the reason is stated in section 12. The timeouts exceed 1.5 times the slower timed run (21.6 s).
- **H1 and H2:** I judge them correct and safe. Checkout failure stops the `&&` chain before the service is touched. H2 is told to run even after an H1 failure. Pin 19 matches `config.screen_led_pin`. The `~/.screen_desc` bgr parse matches `controls.py:870`.

Findings:

1. MAJOR, high. spec.md:79, spec.md:124, and the R29 table at spec.md:142-152. `fog()`, `smooth_rgb()` and the `Tunnel.fog` table have no golden case and no digest. [fixed: R29 gains digests for smooth_rgb(), fog() and the Tunnel.fog table; test_parity_digests__fog]
   - Frames, luts, `texture` (which skips fog), `record`, `to_panel` and the SHA list never exercise `fog()`. Neither GratefulDead nor Osees is shown to have `tunnel` as its home scene.
   - R19's "only Tunnel has fog" rests on "parity tests or code review".
   - A wrong `fog()` (for example `rgb * scene.fog`, or a changed clip constant) passes every required test. Both are brief-named functions in ruling 3's exact-port set.
   - Fix: add to R29 a case for `fog(tunnel, smooth_rgb(...))`, stored as an array or a SHA, for one show. Add a pass-through case for a non-tunnel scene. Name it in `parity_digests` or `parity_frames`.

2. MAJOR, medium. spec.md:110 (R12), spec.md:140-156 (R29, R31). R12 says the Trails curve points equal the reference's as floats and are "tested", but nothing can test it. [fixed: the fixture holds six float64 _curve arrays; test_parity_trails_sequences__curve_points]
   - The fixture holds no curve data. R31 forbids reading `plans/`, so the test cannot call the reference `_curve`.
   - Only drawn pixels (frames and hashes) are compared. A reordered float operation (an ulp off) passes unless it flips a pixel. The spec's own justification (section 8, 24,000 curves) is architect-side evidence, not a committed test.
   - Fix: either store the reference's `_curve` output (x and y float64) in the fixture for a few `t` values and both Geoms and compare with `np.array_equal`. Or restate R12 as "checked by the architect's run and code review" and drop it from `parity_trails_sequences`.

3. MINOR, medium. PLAN.md:21-22. T6's done-when requires `import_order` to pass, but R2 and spec.md:194 cover all four modules, including `records.py`, which T7 creates later. [fixed: import_order moved from T6 to T7]
   - T6's Check cannot pass as the spec words it. Either the engineer writes a three-module test that nobody owns extending, or T6 fails.
   - Fix: move `import_order` to T7's key list, or say it is parametrised over the existing modules at T6 and gains `records` in T7.

4. MINOR, medium. spec.md:139 (R28), AMENDMENTS D-14, PLAN T9. The brief (ruling 8) says "DEVELOP.md gets one line". The spec makes two edits: a new pointer line and a changed venv command (numpy). The D-14 reason is sound, and ruling 9 allows the file. [fixed: spec section 9 and the approval card list it]
   - Fix: it sits close to a brief wording, so list it on the approval card rather than treat it as settled in AMENDMENTS. Spec section 9 currently says "none".

5. MINOR, medium. plan.json:24-25 (H1). The text says all nine patterns are "in the same colors: red, cream, bright blue and dark blue". [fixed: H1 describes trails apart from the other eight]
   - `Palette.glow` (gizz_viz.py:77-82) runs `trails` black, dim red, red, cream, white, with no blue. `sunburst` has dark gaps.
   - An owner could read a correct `trails` as wrong colours, or fail it.
   - Fix: say that `trails` is a glow in red, cream and white on black, and that the colour-order test is the cream not turning pale blue.

What I could not check without running code:
- Whether `LittleFeat`'s md5 hue falls in the nudged range (R3 and R29 depend on it).
- The claim that pure white through `to_panel` gives levels 246 and 255. By hand, tie-rounding on 62.5 could give 250 on green, so the claim depends on float residue (R15).
- The fixture size (about 473 KB estimated against the 500,000 limit).
- That the spy catches what section 6 says, and that the `Trails` rewrite is bit-identical (section 8 evidence is the architect's).
- The `np.diff` or `cumsum` round trip for R29's row differences.
- Whether `test/` passes cleanly at base, and the family names of the fonts.
- numpy 2.5.5 and Pillow 13.0.0 behaviour.

Files:
- /Users/drayensor/dev/gizzstream/plans/ui-engine/spec.md
- /Users/drayensor/dev/gizzstream/plans/ui-engine/PLAN.md
- /Users/drayensor/dev/gizzstream/plans/ui-engine/validation/plan.json

# Phase 6: code review

Verdict: no blockers. Read only; the reviewer ran nothing.

1. MINOR, medium. `test/test_ui_engine.py` `BrokenOperator`: the fancy index after the operator trips the spy by itself, so no broken scene proves that an operator on a float table is caught. Fix: a variant whose float result is reduced to a Python number. [fixed]
2. MINOR, low. `test/test_ui_engine.py` `test_import_order`: the child process has no `PYTHONDONTWRITEBYTECODE`, so it can write `__pycache__` in the repo. Fix: set it, as `bench_env` does. [fixed]
3. MINOR, low. `test/test_ui_engine.py` about line 1111: a docstring says "R8's Pillow rule", a requirement ID. Fix: "the Pillow rule". (The reviewer reported it inside finding 2.) [fixed]

# Phase 10: test review

Verdict: no blockers, no majors. Read only; the reviewer ran nothing.

1. MINOR, medium. `test/test_ui_engine.py` `test_parity_trails_sequences__jump_limit_is_five_seconds`: it tells a restart from a continued trail by faint leftover pixels, which depend on Pillow's rounding. Fix: also assert the tick count, 140 without a restart and 50 with one. [fixed]
2. MINOR, medium. No test shows that a scene leaves its own tables unchanged; a scene that adds into `self.base` in place would pass the whole file. Fix: call each scene at 7.3, 0 and 7.3 again and compare with the first call and with a fresh scene. [fixed]
