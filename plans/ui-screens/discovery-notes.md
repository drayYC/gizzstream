# Discovery notes: ui-screens (index)

Full reports, saved as returned: `discovery-notes-design.md`, `discovery-notes-ui-package.md`, `discovery-notes-tests-docs.md`. Where this index and a report differ, this index wins: it holds what the orchestrator checked by running it.

## Brief claims checked

Everything the three reports checked is true except:

1. **DIFFERS, and ruling 3 rests on it.** The brief expects any difference on the Mac to come from FreeType. Measured here with the unchanged `render_all.py`: 44 of 46 screens are over the 2/255 limit (worst S13b-confirm-restart 24.07, S16b-speaker 23.65), and 4 of 6 strips. Cause: this Mac's Pillow has no `raqm` text layout (`features.check('raqm')` is False, `fribidi` is not installed), so text has no kerning and every string is the sum of its letter widths. Screens with no text (S20a, S20c, strip A1) differ by 0.00. Whether the references match exactly once `raqm` is on was not tested (fetching `fribidi` was denied). Whether the box has `raqm` is unknown: nothing in the repo says, and `docs/Trixie Setup.md` installs `mpv` from apt, which probably brings `fribidi` with it (assumption).
2. DIFFERS, not covered by any ruling: the seek chip uses the minus sign U+2212 for rewind (`gizz_ui.py:228`). Checked: that glyph is missing from all three Inter files, so rewinding would draw a blank gap (` 15s`; corrected by the architect, who drew it). No reference shows it (S06e is `+30s`). Build 1 handed this to `ui-screens` (`plans/ui-engine/spec.md:244`). `-` and `–` are present.
3. DIFFERS, small: `travel_years` returns exactly 20 values; the hold is done by the caller (`render_all.py:164`).
4. DIFFERS, small: the reference has 3x single previews and 2x contact sheets, not a 3x contact sheet.
5. DIFFERS, small: CODEMAP ranges are 38-45, 76-87 and 89-91.
6. "Nothing is drawn outside 160x128" can only be tested as image size, or as text measured against its box.

## Facts checked by running them

| Fact | Result |
|---|---|
| Mac | Python 3.13.18, Pillow 13.0.0, numpy 2.5.5, FreeType 2.14.3, raqm off |
| All 46 screens, reference code | 1.4 s |
| All animation frames, reference code | 4.6 s (far more frames than the strips use) |
| Suite on `main` | 1218 passed, 93.6 s |
| Tracked files on `main` | 265 |
| Scenes used by the samples | see the last lines of this file |

## Gaps the brief does not cover

- Release list: `timemachine/ui/__init__.py` (its docstring is the module list), `.gitignore` (`ui-renders/`) and `agents/IMPLEMENTATION.md` are not in it. `theme.py` is not either, and it holds the one `truetype` call.
- `zoomed_record` in `records.py` needs `REC_C` and `REC_R`; `records.py` cannot import `screens.py`.
- `scene_for` keeps a cache of live scenes; ruling 9 puts caches in build 4.
- `docs/UI.md` may hold only one python code block, and must keep the `## Input model` section and the `input.py` row (two test files read them).
- `theme.year_range` gives `None` for an unknown band; the dial needs the reference's fallback.
- Ruling 7 is open on: lower-case titles with no file prefix, a name and date with no track token, brackets left behind by a removed URL, `03.mp3`.
- Field defaults must match the reference: `tapes` 1, `frac` 0, `year_text` None.
- Dead parameters in the reference: `playing_ui(pending=)`, `info(acc=)`, `_status_icon(y0=)`.

## Scenes used by the samples

- GratefulDead (5, 8, 1977): ['swirl', 'trails', 'oil', 'sunburst']; home is swirl, step 1 is trails
- KingGizzardAndTheLizardWizard (9, 14, 2024): ['ripple', 'nonagon', 'tunnel', 'plasma']; home is ripple, step 1 is nonagon
- Scenes that keep history between frames: ['trails']

## After the memo (choice 1a, fribidi installed by the owner)

`features.check('raqm')` is True on the Mac (raqm 0.11.0, fribidi 1.0.18, harfbuzz 14.5.0), also with an empty environment. The unchanged `render_all.py` then gives all 46 screens with a difference of exactly 0. Strips: A14-closing 0.0046 (largest single pixel 9), the other five round to 0.0. No reference needs regenerating. This replaces the open points under claim 1 for the Mac; the box is still unknown.
