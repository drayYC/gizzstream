# Discovery notes: ui-engine (index)

Reports, saved verbatim: `discovery-notes-engine.md` (gizz_viz.py), `discovery-notes-theme.md` (gizz_ui.py, fonts, pi_bench.py), `discovery-notes-repo.md` (packaging, deploy, tests, validation, docs).

## Brief claims checked (merged; only those that differ)

- `controls.py:814-819` loads fonts: the calls run from 813 to 823. No effect.
- Display is `width=128, height=160`: `controls.py:791-803` adds `x_offset`/`y_offset` (1 px on `psychedelic_row` panels). pi_bench ignores them, as the reference does.
- "No float array allocation in `frame()`" (ruling 4): `Trails._curve` allocates float64 arrays in the reference. Ruling 3 forbids a pixel change. See engine notes, section 3.
- Ruling 4 cites SPEC section 9 for the frame() rules; they are in section 6 (SPEC.md:596).
- The brief's viz.py list leaves out constants and helpers other code needs (`W`, `H`, `FULL_R`, `TAU`, `_u8`, `_phase`, `_sin_lut`, `_tp`).
- Band scenes live only in `gizz_viz.BAND_SCENES`; `band()` returns `(name, accent, palette)`, no years and no scenes. The overrides mapping has no reference path to `show_scenes()` or `art()`.
- All other brief claims hold.

## Measured by the orchestrator (2026-12-13, Mac test venv: Python 3.13, numpy 2.5.5, Pillow 13.0.0; FreeType 2.14.3, no raqm)

- The owner setup is done: the design package is in place (2.6 MB, 46 screens, no file over 490 KB) and numpy is in the venv.
- `Rand(1)` first four `_next()`: 270369, 67634689, 2647435461, 307599695.
- `Image.AFFINE` and `Image.BILINEAR` exist in Pillow 13. The reference runs with no warning shown.
- `to_panel` of pure white gives levels 246 and 255.
- Trails at t = 0, 1.0, 7.3: one reused scene differs from a fresh scene at t = 1.0 only. The returned array is read-only.
- All 54 golden index frames (9 scenes, 3 times, 2 shows) take 0.2 s to draw. Stored as full frames they are 729 KB with `np.savez_compressed` and 483 KB as one LZMA stream, before the other golden data (one record plus one texture: 71 KB). The limit is 512 KB, and the pre-commit hook's default is 500 KB.
- The reference pi_bench math-only run takes 0.4 s on the Mac.
- Glyphs compared with the missing-glyph box: U+2212 (minus) looks missing from all three Inter files; U+2026, U+2013, U+2019 and é are present in all. League Gothic has all five. The reference draws U+2212 in `playing_ui` (gizz_ui.py:228), a later build's code.
