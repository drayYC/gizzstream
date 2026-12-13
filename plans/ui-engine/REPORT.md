# Report: ui-engine

## Built

- `timemachine/ui/`: colors, bands, fonts, nine art scenes, record art and panel dithering, equal to the design package pixel for pixel. Nothing in the program uses it yet, so the box looks and works as before.
- Four fonts with two licence texts, `numpy` as a requirement, `tools/pi_bench.py`, `docs/UI.md`, two edits to `DEVELOP.md`, and the tests with their stored data. `plans/ui-engine/design/` is unedited (63 file hashes checked).
- Verdicts: V1 passes (the last full suite run had 714 tests, none skipped). Code review and test review: no blockers; all five minor findings fixed. H1 and H2 are waiting for the owner, on the Pi, before the merge.

## Decisions made

D-1 to D-31 were made before approval and are in `AMENDMENTS.md`. Made during the build:
- D-32: frames are stored as row and column differences, `kaleido` and `nonagon` plain. Row differences alone were over the size limit.
- D-33: the fixture has fixed zip dates and sorted keys, so making it again gives the same bytes.
- D-34: the Playing screen pictures used as input are in the fixture, because that screen is not ported and tests may not read `plans/`.
- D-35: the packaging test reads only the literal arguments of `setup()`, because the version is a variable.
- D-36, D-39: an override that is `None` or empty counts as not set. `scenes.py` repeats that rule, because it may import only `viz`, and returns a new list so callers cannot change the tables.
- D-37: the font folder is a public name in `theme.py`, so a test can point it at an empty folder.
- D-38: `band()` returns the table's own palette list, as the reference does.
- D-40: the `trails` curve always has 120 points, because its buffers are made for that number.
- D-41, D-48: the float check also counts arrays made from a fresh numpy result, and watches the example scene's own numpy. Otherwise it would miss some.
- D-42: `neutral_art()` must match exactly on every Pillow version, because Pillow resamples nothing there.
- D-43: import tests run in a short environment with a 60 s limit, so they cannot depend on the owner's shell or hang.
- D-44: the `DEVELOP.md` pointer is a list item (one added line), and the Pi commands in `docs/UI.md` name no branch, because a branch name goes stale.
- D-45: the bench ends on a swirl picture, because the Playing screen is not ported. It holds the backlight object so the light stays on, and shows at least one frame per scene so a short play time works.
- D-46, D-47: the bench reads the color order by the classic screen's rule, so both show the same colors. Its screen test skips the math part to stay fast.
- D-49: 35 planted port mistakes; three kinds got past the tests and now have tests. The one left cannot change any output.
- D-50: the 5 s limit of `trails` is judged by its tick count, not by faint pixels, and a new test shows no scene changes its own tables.
- D-51: Phase 9 had no dispatch of its own; the engineer who fixed the code review findings had already completed the tests.

## Open findings

None. Not checked: the repo's formatters are not installed on this Mac, so no lint tool ran. Real frame rates, colors and tearing are H1.

## Brief's list

1. **Module map.** `__init__.py`: a docstring only.
   - `theme.py`: `BLACK INK MUTE FAINT OFF AMBER` colors; `MON`, `fmt_date` dates; `BANDS` band table; `NEUTRAL` boot colors; `band` name, accent and palette; `year_range` first and last year; `FONTS_DIR` font folder; `DISPLAY`, `TEXT`, `LABEL` fonts.
   - `viz.py`, base: `W H FULL_R TAU` sizes; `seed` number from a name; `Rand` random stream; `bayer_map`, `quantize565` dithering; `Palette` 256 colors and their tables; `Geom` pixel grid; `u8`, `phase`, `sin_lut`, `time_phase` helpers for scene authors.
   - `viz.py`, scenes and output: `Scene` base class; `show_scenes` a show's scenes, home first; `make_scene` a ready scene; `to_rgb`, `smooth_rgb` frame to colors; `fog` tunnel fade; `to_panel_bytes` frame to panel bytes; `texture` square still; `rgb_to_panel`, `to_panel` picture to panel colors.
   - `scenes.py`: `Swirl Sunburst Plasma Oil Kaleido Nonagon Ripple Tunnel Trails`; `SCENES` by name; `GENERAL` default list; `BAND_SCENES` per band; `band_scenes` a band's list.
   - `records.py`: `art` cached record art; `clear_art` empties that cache; `neutral_art` boot art; `record` round record; `mini_record` 16x16 record.
2. **Differences from the reference.** `Trails` fills buffers made in `setup()`, because `frame()` may not create float arrays. `_u8 _phase _sin_lut _tp` lost the underscore, because scene authors use them. Added: `overrides` arguments, `year_range`, `band_scenes`, `clear_art`. `viz` imports `scenes` inside two functions, to avoid an import circle. Fonts load from the package. The bench times the record on a black box, because the Playing screen is not ported. No pixel changed: every stored frame, table, curve and digest matches exactly.
3. **Fixture.** Made from `gizz_viz.py` and `gizz_ui.py` alone, 488,336 bytes; a second run gave the same bytes. Command: `~/.venvs/gizzstream/bin/python test/fixtures/make_ui_engine_golden.py`.
4. **Mac timings, ms per frame.** swirl 0.19, sunburst 0.15, plasma 0.12, oil 0.11, kaleido 0.32, nonagon 0.32, ripple 0.12, tunnel 0.14, trails 0.32; record spin 2.65; new show art 2.
5. **Float check.** A spy on each scene's arrays and on `np` records every new float array while `frame()` runs, at two sizes and four times. It finds none here and 3,120 in the reference's `Trails` (three calls). It catches all nine broken scenes in the tests. It cannot see inside Pillow.
6. **Pi commands.** Log in with `ssh drayensor@timemachine1.local`, and note the branch with `cd ~/gizzstream && git branch --show-current`.
   - Deploy and run: `cd ~/gizzstream && git fetch && git checkout build/ui-engine && sudo systemctl stop timemachine && ~/tm-env/bin/python tools/pi_bench.py --screen`
   - Return: `cd ~/gizzstream && git checkout main && sudo systemctl start timemachine` (run `git pull` before the start if git says `main` is behind).
