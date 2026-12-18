# Test review: art-packs (Phase 10)

One mason:reviewer, static, on HEAD 8451dfb (base 49497354). Saved verbatim.

VERDICT: PASS with fixes. No blockers. Every spec-named test (R1-R17) exists under the spec's name and ids, and the injected `run` is the only thing `push` can reach. One MAJOR gap in the refusal-ruling coverage and several MINOR gaps remain. This was static inspection only; nothing was run. I did not re-report V1's passing behaviour.

FINDINGS

1. MAJOR · high · test/test_art_packs.py:1102-1105 (with tools/art_pack.py:121-137)
   - Defect: The owner's ruling (AMENDMENTS 30) refuses a pack.json that "can't be read". The shapes covered are bad JSON (trailing comma), a JSON list, `sprites` that is not a list, a sprite entry that is not an object, a stencil entry that is not an object. No test makes the file itself unreadable. A grep of the test file for PermissionError, IsADirectory, chmod, `\xff` or invalid-UTF-8 finds nothing. This leaves the `except (OSError, ValueError)` branch uncovered for its OSError half, and for UnicodeDecodeError.
   - Failure scenario: Someone narrows `except (FileNotFoundError, NotADirectoryError)` to a wider `OSError`, or drops OSError from the second clause. A pack.json that is a directory, mode 000, or non-UTF-8 would then start a fresh manifest and overwrite or lose the owner's file, or raise a traceback. All current tests would still pass.
   - Recommendation: Add parametrized cases to `test_r10_add_refuses_a_pack_json_it_cannot_use`, each asserting the same exact line, exit 1, and the folder holding only `pack.json` with its content unchanged. Case 1: `pack.json` as a directory (IsADirectoryError). Case 2: `write_bytes(b"\xff\xfe\x00")` (UnicodeDecodeError). Case 3, optional: a monkeypatched `open` raising PermissionError for that path (avoids chmod, which fails under root). For the directory case, assert `(folder / "pack.json").is_dir()` and that no sibling files exist.

2. MINOR · medium · test_art_packs.py:1312-1321 (`test_r12_sheet_writes_png`); no test for D-631
   - Defect: The test only checks the PNG size and that the image is not blank. It cannot fail if the stencil tiles at t=24, the sprite tiles at t=62, the BARE tiles or the dvd tile are wrong, missing or blank. There is also no test of a band whose pack is None (D-631: a row of BARE tiles only).
   - Failure scenario: `sheet` drops the overlay (passes `None` to `scene_frame`) or misorders tiles. The test stays green.
   - Recommendation: Crop one tile and compare it to `viz.to_panel(screens.scene_frame(...))` x2 NEAREST, built by hand for one band. Assert a stencil tile differs from the same tile drawn without an overlay. Add a band folder whose pack.json yields no pack (e.g. `{"pack": 2}`) and assert the row has only BARE tiles and exit 0.

3. MINOR · medium · test_art_packs.py:1385-1396 and 1501-1507 (`test_r13_prints_each_command`)
   - Defect: R13 says "prints each command first". `RunRecorder` records calls but not when they happen relative to the printing.
   - Failure scenario: `push` prints `$ ...` after `run()` returns, or only the ones that succeed. The test still passes.
   - Recommendation: In `RunRecorder.__call__`, read `capsys.readouterr().out` (or pass a callable) and record the last `$ ` line at call time. Assert it equals `"$ " + shlex.join(argv)`.

4. MINOR · medium · test_art_packs.py:612-634 (`test_r5_only_ambient_passes_an_overlay`)
   - Defect: The spec lists Opening (live and pre-built), Travel, Landing and Closing. The test never runs an `anim.Landing` frame or `screens.landing`.
   - Failure scenario: A later change makes Landing call `scene_frame` or `ambient` with an overlay. The test misses it.
   - Recommendation: Add `anim.Landing(...).start({}).frame(i)` over `LANDING_FRAMES`, and a `Prebuilt("Landing")` frame if it draws a scene. If Landing never reaches `scene_frame`, say so in a one-line comment.

5. MINOR · medium · test/test_ui_engine.py:1594-1667 and 1580-1582
   - Defect: `test_pi_bench_screen_on_fakes` fakes both `run_art` and `run_packs`. Not covered: the `-` output for a band with no pack (R15), the `max(0.0, ...)` clamp, the `/proc` branch of `resident_mb`, and that `run_packs` runs before `run_math`.
   - Failure scenario: `run_packs` is moved after `run_math`; `art packs:` then reports 0 ms. All tests pass.
   - Recommendation: Record call order in the fakes and assert `packs` comes before `math`. Add a test of `run_art` with `artpack.pack_for` patched to return None; assert `stencil=-`/`sprites=-` and `plain` still numeric.

6. MINOR · medium · test_art_packs.py:313-322 (`test_r1_index_matches_reference`, `test_r1_paint_matches_reference`)
   - Defect: The parity loops assert only equality with the reference, never that the overlay changed anything for a given scene.
   - Failure scenario: Both implementations draw nothing for some scene; the test compares `base == base` and passes.
   - Recommendation: Collect `drew` in the loops; after the loop `assert drew` for every scene except `roses`, and for `drip` the paint side only.

7. MINOR · medium · test_art_packs.py:819-821, 832, 855, 399, 1612 (timing and flake risk)
   - Defect (a): The `while not held.finished.is_set()` loop in `test_r8_slow_pack_no_long_render_frame` has no deadline; a dead builder thread hangs the test.
   - Defect (b): Real-time bounds that could flake on a loaded runner: `longest_real < 0.25`; `prepared`/`for_scene` under 50 ms; tracemalloc peak under 150 KB; the R16 2x ratio.
   - Recommendation: Add `deadline = time.monotonic() + 5` and a `pytest.fail` inside the loop. Keep the thresholds; no change needed if the suite is run serially, as in V1.

8. MINOR · medium · test_art_packs.py:1262-1296 and 34-44
   - Defect: `test_r11_main_restores_artpack_log_level` and `test_r11_main_restores_the_log_level_when_a_command_raises` restore the logger level outside any `finally`. The autouse `empty_home` fixture resets neither the artpack logger level nor `artpack.PREVIEW_ROOTS`.
   - Failure scenario: One failing test leaks a level or a preview root into later tests.
   - Recommendation: Use `monkeypatch`/`caplog.set_level`, or put the restore in `finally`. Reset `PREVIEW_ROOTS` and the logger level in the autouse fixture.

9. INFO · medium · test_art_packs.py:921-925 (`test_r9_false_keeps_wallpapers_and_icon`)
   - Defect: `roses.frame(0.0) is not None` cannot fail if `roses` ignores the pack.
   - Recommendation: Compare `roses.frame(0.0)` under `art=False` with `art=True` (equal, and different from a pack-less band), or spy on `artpack.wallpaper_motifs`.

10. INFO · high · test_art_packs.py:1385-1396 (fakes)
    - Checked and clean: `RunRecorder` asserts `isinstance(argv, list) and not kwargs`. Every `push` test passes `run=` explicitly; no test calls `main(["push", ...])` with the default `subprocess.run`. `test_r13_bad_host_exits_2` asserts `run.calls == []`.

Isolation, checked and clean: HOME is a temp dir and honoured; artpack and overlay caches cleared before and after each test; the module-scoped `dead_art` fixture clears caches in `finally`; `sys.path` restored through monkeypatch; design modules load with no bytecode and `sys.modules` patched inside a context; no test relies on another's state.

Refusal ruling (entries 30-31): "nothing written" is asserted by listing the folder and re-reading the unchanged text for all 5 JSON-level shapes. Missing pack.json covered by the first `add` in sibling tests. File-in-place-of-folder keeps its `cannot write` line. Only the unreadable file in finding 1 is uncovered.

Counts: 0 blockers, 1 major, 7 minor, 2 info.

## Marks (fix round, test files only, product code unchanged)

1 [fixed: `test_r10_add_refuses_a_pack_json_it_cannot_read`, directory / not-utf8 / permission-denied] · 2 [fixed: tile compared to a hand-built tile and to the no-overlay tile; no-pack band gives a BARE-only row] · 3 [fixed: `RunRecorder` records the printed `$ ` line at call time] · 4 [fixed: Landing driven over `LANDING_FRAMES`] · 5 [fixed: call order asserted packs, math, art; no-pack `run_art` and clamp tests added; `/proc` branch of `resident_mb` not covered, as it is platform-specific] · 6 [fixed: `drew` guard, roses and drip exempt as recommended] · 7 [fixed (a): 5 s deadline; (b) rejected: thresholds kept, V1 runs serially] · 8 [fixed: autouse fixture resets `PREVIEW_ROOTS` and the logger level; restores in `finally`] · 9 [fixed: spy on `wallpaper_motifs`, roses frame identical with art on] · 10 [no change needed]

641 passed (art_packs, ui_engine); full suite "4903 passed, 1 warning in 252.64s".

## Re-review

One mason:reviewer on the fix diff only (test files). Static.

VERDICT: PASS (two minor notes, neither blocks). Findings 1-9 confirmed resolved as marked, 7b rejection accepted, 10 agreed. The permission-case patch is function-scoped and path-matched, so it cannot leak. The `drew` exemptions are justified by the code (roses is BARE; drip has no stencil mode, so its index returns early). The autouse fixture isolates without hiding failures. No new timing flake; no plan IDs in comments; only the two test files changed; AMENDMENTS 32 matches the diff.

1. MINOR · medium · test/test_art_packs.py (`deny` in `test_r10_add_refuses_a_pack_json_it_cannot_read`): `os.fspath(file)` raises TypeError if something opens an integer fd through the patched `open` while it is active. Recommendation: `isinstance(file, (str, os.PathLike)) and os.fspath(file) == str(target)`. No change needed today. [open]
2. MINOR · medium · test/test_ui_engine.py (`test_pi_bench_run_packs_never_reports_a_negative_growth`): the regexp hard-codes `5 bands`, the shipped built-in count; a sixth band fails it for a reason unrelated to the clamp. Recommendation: match `\d+ bands` or derive the count. [open]
