# Memo: fix-pack

1. Roses/flash pixel parity (gap: ruling 5 names only the strip test; `test_r1_parity_with_reference`, test/test_viz_scenes.py:151-161, asserts every pixel equal to the design's `gizz_viz2` Roses/Flash, which cut the same dots, so the fix fails 8 roses/flash cases).
   a. Keep exact parity: for roses/flash only, test_r1 runs the design class with its dots drawn through the same wrap loop by a test-side shim (the design file is not edited); every pixel must still match.
   b. Exempt the seam dots: roses/flash compare every pixel except those inside the wrapped dot boxes at the seams, which must equal the dot colour.
   c. Stop: leave the dots as they are (bug 5 not fixed in this build).
   Recommendation: a (the strictest check that still lets the fix land; r2 strips are unaffected either way).
2. ALL BANDS bar colour (gap: ruling 3 says "the ALL BANDS accent from theme.NEUTRAL", but NEUTRAL[0] (255,190,40) equals AMBER, and the menu row passes the whole list, no single accent).
   a. NEUTRAL[1] (244,244,236), near-white: clear against AMBER and the empty-bar OFF (46,46,58).
   b. NEUTRAL[2] (96,96,120), slate: quieter, but close to OFF, so low years read as empty.
   Recommendation: a.

## Facts from the brief check
- Ruling 5 test method: "compare the tile wrapped by half a tile with itself" fails even when fixed (the dot grid is not half-tile symmetric). Tests use the dots-only tile (art-pack broken-sprite fixture): every dot whole, seam mirror symmetry, dot-pixel count.
- The cut dots are half dots (x = 0 on even rows, y = 0 on the last row); no quarter dots.
- Ruling 6 boot restore: the new UI never restores a show at boot, so there is no path to map; only `_do_switch` maps between outputs. Nothing is added.
- `Controller.on_ended` does not read `len(titles)`; the readers are the jack end check (`on_player_idle`), the skip clamp `_target`, the view's N/title and `_pick_scene`. `_do_switch` never updates the controller's titles; the `switched` message must carry them.
- Sonos seek errors are already logged once at ERROR with `_describe` by `_command`; the silent drops are `_fseek`'s plain returns. `_window_open` is sonos.py:618.
- The startup hold must cover `loading` as well as `collecting` (a cached archive posts no collecting message).
- Per-band tape counts per date are not in `Snapshot`; `tapes[iso]` is the total.
- Screen count goes 65 -> 68 (`test_ui_screens.py`, docs/CODEMAP.md, docs/UI.md).
- Two real two-band dates for H3 were not found by discovery; the build names them from the archive in REPORT.md.

Reply with the numbers you want changed, or 'as recommended'.

Owner answer:
as recommended
