# Amendments: art-packs

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and,
for a new path, its `release:` line for the owner to approve.

1. R8 and R16 (card open item 1; re-review findings 1-2). The `R8: longest render frame <n> ms` line and each
   `R16 <kind>: ...` line are printed under `capsys.disabled()` and begin with a newline, so each lands on a
   line of its own in pytest's plain output and V1's `^`-anchored `MEASURED` pattern echoes it. No release line.
2. §3.1 and R2 (card open item 2; re-review findings 3-4). The signature reads
   `for_scene(scene, show, step) -> (Overlay | None, bool)`, as the prose already says (`(overlay, pending)`).
   `test_r2_new_pack_after_clear_never_gets_old_art` asserts that after `artpack.clear()` a new Pack gets a new
   `Art` whose `.pack is` the new Pack; it makes no claim about `id()` reuse. No release line.
3. §3.2 `peek` (T1 decision). A name `_key` refuses returns `(True, None)`: nothing will ever be built for it, so
   `for_scene` does not mark it pending. No release line.
4. §3.2 `inspect` (T1 decision). Duplicates inside one `inspect` result are dropped, order kept, matching the
   log's own pair dedup, so problems still equal the log lines. No release line.
5. §3.2 `inspect` (T1 decision). Holds `_lock` for the whole read and leaves no cache entry (key popped before
   and after); it cannot reuse `pack_for`/`icon_mask` because the lock is not reentrant. No release line.
6. §3.2 `preview` (T1 decision). Keeps `root` as given (`os.fspath`, no `expanduser`); the tool expands it.
   No release line.
7. §3.1 `for_scene` (T2 decision). Returns `(None, False)` for art off, a BARE scene, or a pack `peek` reports
   done with none (refused names included); `(None, True)` while the pack is not built or the Art not prepared.
   No release line.
8. §3.1 `prepare` (T2 decision). Checks `prepared` without the lock, then again under it, and stores the Art only
   after every table is made, so a failure leaves nothing half-built. No release line.
9. R4 `test_r4_parade_off_by_78` (T2 decision). Asserts at most 2 edge columns visible at u=77.99 and none at
   u=78: the reference itself reaches the edge exactly at 78, and the port is byte-equal to it. No release line.
10. R2 `test_r2_no_float_arrays_per_frame` (T2 decision). Asserts every table is uint8 and the tracemalloc peak
   over index+paint is under 150 KB (below one float64 frame, 160 KB); the reference's own fancy-index
   temporaries peak near 89 KB. No release line.
11. R4 `test_r4_run_on_keeps_the_cycle` (T2 decision). Drives `anim._Live.at` past 80 s; passes once T3 wires
   `_Live`. No release line.
12. Tests (T2 decision). The built-in Grateful Dead pack is converted once per module in a shared fixture; the
   autouse fixtures clear the artpack and overlay caches around it. No release line.
13. §3.7 `settings.save` (T3 decision). Writes `art` only when it differs from `loaded.get("art", True)`; an
   owner's own `art` line is already carried through `dict(settings.file)`, and a wrong-typed one stays as
   written. Same outcomes as R9, including a missing or broken file. No release line.
14. §3.4 imports (T3 decision). `anim` imports `overlay` at module level (overlay imports only artpack and viz,
   no cycle); `prebuild` imports it inside `ArtWarm.build`/`SceneWarm.build`, as it does `anim`. No release line.
15. §3.5 `ArtWarm` (T3 decision). Same holder shape as `SceneWarm`: `frames` is `{0: True}` when done and
   `missing()` is `[0]` until then; a warm failure in `SceneWarm.build` logs at WARNING on `prebuild.LOG`.
   No release line.
16. §3.4 `_Live` (T3 decision). `overlay` and `pending` are class-level defaults (`None`, `False`), so code that
   builds a `_Live` another way still works. No release line.
17. Existing tests (orchestrator decision). Five tests that assert the exact builder queue
   (`test_ui_app.py` 3, `test_ui_menus.py` 2) gain `"Art pack"` right after `"Landing"`: §3.6 queues an
   `ArtWarm` (kind `"Art pack"`) after the Landing holder, and the spec's "unchanged" rule covers only the
   `test_ui_screens.py` reference tests; PLAN T3's "pass unchanged" for `test_ui_app.py` was broader than the
   spec. Nothing else in those tests changes. No release line (`test/` is released). As made: 10 assert lines;
   in `test_transitions__the_landing_is_queued_when_the_dial_settles_on_a_show_and_select_queues_no_other` the
   Dial settle still queues the Landing holder alone, and the after-Select assert reads
   `tr_queued(builder) == ["Landing", "Art pack"] and builder.queued[0] is holder`, since `_warm` runs at Select.
18. §3.8 CLI (T4 decision). A bare call with no command prints the help and exits 0 (a request for help; exit 2
   stays for usage errors). No release line.
19. §3.8 `add` (T4 decision). Extra words are parsed strictly (`stencil`, `sprite`, `both`, `dark`, or a whole
   number >= 1); anything else is a usage error, exit 2, where the reference silently ignored it. No release line.
20. §3.8 `add` (T4 decision). Resize cap is `min(512 * frames, artpack.MAX_SIDE)`: the reference's `512 * frames`
   passes 1024 at 3+ frames, which the box's reader refuses; frames 1-2 are unchanged. No release line.
21. §3.8 `add` (T4 decision). A stencil asked for with frames > 1 prints `no stencil: a stencil is made from one
   picture, not a strip of frames` (the reference was silent); an unreadable picture prints
   `cannot read the picture: <path>`, exit 1 (the reference raised). The band folder is made only after the
   picture is decoded and cut, so a refusal leaves no empty folder. No release line.
22. §3.8 `check` (T4 decision). A band's KB is the sum of its folder's top-level file sizes, rounded to whole KB;
   the total is the sum over bands. No release line.
23. §3.8 `sheet` (T5 decision). A root with no band folder prints `no band folder with a pack.json in <root>`,
   exit 1, writes no file (as `check`). `sheet` expands `~` in `<root>` and `<out>`; `<out>`'s parent is not
   made. No release line.
24. §3.8 `push` (T5 decision). The host is checked by an argparse `type=`: each side of `@` present, ASCII
   letters, digits, `.`, `_`, `-`, not starting with `-`; a bad host exits 2. A missing `rsync`/`ssh` prints
   `<tool> not found`, exit 1. Argv: `rsync -av --delete [-n] <abs root>/ <host>:.gizzstream/art/`, then
   `ssh <host> sudo -n systemctl restart --no-block timemachine.service` (skipped on `--dry-run`); each printed
   as `$ ` + `shlex.join` before it runs. No release line.
25. Tests (T5 decision). Extra tests beyond the spec's list: relative root becomes an absolute source, a root that
   is one pack is refused with no run, sheet with no band folder exits 1; the `--delete` target test is
   parametrized over normal and dry-run pushes. No release line.
26. §3.9 `pi_bench` (T6 decision). `resident_mb` reads `VmRSS` from `/proc/self/status`, falling back to
   `ru_maxrss` (bytes on macOS, KB elsewhere); the `+<MB>` growth is clamped at 0.0. `run_art` always prints
   `plain`; only `stencil`/`sprites` print `-` with no art. The overlay is built as `Overlay(art, "swirl", ...)`
   directly (no show object for `for_scene`); the ambient picture goes through `screens.scene_frame` and
   `viz.to_panel`. `run_packs` converts every sub-folder of `BUILTIN_ROOT` (5 today). `test_pi_bench_math_only`
   expects 6 lines and its timeout is 120 s. No release line.
27. R3, R16, R17 tests (T7 decision). R3's mean difference is over the whole 1120x128 row 2 of each band; the
   design's `gizz_viz2`/`render_viz2` load through a new `_load_design` helper inside a MonkeyPatch context.
   R16 frames use t = 20 + 0.1i for the stencil kinds (10-40 s window) and t = 46 + 0.15i for sprites (44-78 s
   parade), 200 frames x 5 runs, alternating, best-of-5 ratio only, and assert something was drawn. R17's
   "no image added" check reads `git status --porcelain` of the working tree, with no base commit. No release
   line.
28. Docs (T8 decision). `docs/UI.md` "Art packs" documents the `pack.json` fields from the `artpack` reader's
   actual limits; GZ-D-037/038 get pointer lines and GZ-D-040 no longer says the art is not built. CODEMAP counts
   already stale before this build (root, `test/`, `reference/ui`, `screens`, `ui-app`, plans) were corrected
   against `git ls-files`; the `art-packs/` plans count (19) assumes the folder as tracked after T9, so it rises
   by 1 if Close adds `REPORT.md`. README.md unchanged. No release line.
29. Phase 6 fix round (code review findings 1, 3, 4, 5, 6, 9). R17's test keeps only the on-disk checks (the
   `git status` half is dropped). `add` and `sheet` catch `OSError` on their writes: one line
   `cannot write <path>: <reason>` (or `the output` with no filename), exit 1; `add` is a thin wrapper around
   the unchanged body `_add`. `sheet` prints no problem count, because §3.8 pins its output to `wrote <out>`.
   `docs/UI.md` says push copies everything under `<root>` and `--delete` mirrors it; the argv is unchanged.
   No release line.
30. §3.8 `add`, code review finding 2 (owner ruling, 2026-12-18; departs from BRIEF ruling 9 "as is"). Owner's
   answer, verbatim: "2: refuse. If an existing pack.json can't be read, add prints "pack.json in <folder> is not
   valid; fix it or remove it", exits 1 and writes nothing. A missing pack.json still starts a new one."
   Orchestrator decision under it: a `pack.json` that parses but is not a JSON object, or whose `stencils` or
   `sprites` is present and not a list, counts as not valid too (same line, exit 1, nothing written), since
   `add` cannot use it without a traceback. Engineer decision: `NotADirectoryError` (a file where the band
   folder should be) counts as missing, so that case keeps its `cannot write ...` line; the check runs before
   `makedirs` and before any save, in a helper `_load_manifest`. No release line.
31. Phase 9 (re-review items 1-2). Under entry 30, a `stencils`/`sprites` entry that is not a JSON object also
   makes `pack.json` not valid (same line, exit 1, nothing written); `docs/UI.md` says so. A test is renamed
   `test_r10_add_refusing_a_bad_pack_json_adds_no_files_beside_it`. New edge tests: a non-bool `art` is kept as
   written on save; `check` of a missing root is one plain line, exit 1, root not created. No release line.
32. Phase 10 test fix round (test files only). `run_both` yields the untouched input as a fourth item for the
   parity `drew` guard; the permission-denied refusal case patches `builtins.open` (no chmod); the no-pack
   `run_art` test uses a fixed-value `bench.ms`; the `/proc` branch of `resident_mb` stays untested (macOS runs
   the fallback). Timing thresholds unchanged. No release line.
