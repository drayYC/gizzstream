# Amendments and decisions: ui-screens

Implementation decisions made while writing `spec.md`, each with its reason. Later entries continue the numbering. D-3 to D-14 are the differences from `gizz_ui.py`, for REPORT question 3.

- **D-1** The classic fix is part of this build, in `timemachine/controls.py`. Reason: the owner said "Yes, add the classic font fix in controls.py to this build." (end of `MEMO.md`). Without it the existing test `test_status_text_fits[Update failed]` fails wherever a newer `raqm` is on. It is the one exception to the brief's "no other behaviour changes". The method is D-2's, not the one the memo names.
- **D-2** The fix is in `_getfontsize`, not at the seven font calls: when measuring raises `RuntimeError`, it measures again with each run of `\n` as one space. Reason: the memo's method, the basic layout, would change the classic pixels on the box, where the owner found `raqm` on (2026-12-14); the owner's condition was that the classic screen keeps its look. This replaces the earlier D-2. Shown to the owner as B1.
- **D-3** Dataclasses replace the dicts, as ruling 2 asks. `year_text`, `tapes` and `frac` have defaults of `None`, 1 and 0. Reason: these are the values the reference falls back to.
- **D-4** `zoomed_record(tex, rot, k, ring)` takes a picture and a colour instead of a show. Reason: `records.py` must not import `screens.py`, and `record` already works this way.
- **D-5** `scene_for` keeps no cache; `travel` and `opening` gain an optional `sc`. Reason: caches belong to build 4, and the reference's grew for ever. All references match without it.
- **D-6** Dead parameters are dropped: `pending` of `playing_ui`, `acc` of `info`, `y0` of `_status_icon`. Reason: the reference never uses them.
- **D-7** `hold_bar` draws on a copy. Reason: the others are pure, and build 4 may reuse the picture underneath.
- **D-8** The seek chip uses an en dash for going back. Reason: memo 2a.
- **D-9** `one_line` runs before any text is measured or drawn. Reason: `raqm` raises on line breaks, also U+0085, U+001C to U+001E and U+2029. Whole categories are replaced, not only these, because the others draw as empty boxes or nothing.
- **D-10** `clean_track` gains ruling 7's steps in the order of spec 2.2. Reason: URLs go first because one can end in `.mp3`; the prefix goes before the number rule because a number can follow it.
- **D-11** Capitals only after a removed prefix; a name and date with no track token stays; `03.mp3` gives `03`. Reason: ruling 7 names these cases loosely, and leaving a title alone is the safer reading. Shown to the owner as B2.
- **D-12** Text the design left unfitted is truncated (spec S8). Reason: "nothing is drawn outside 160x128". The limits are wide enough for every reference. Shown to the owner as B3.
- **D-13** The edge inputs of S9 have fixed results instead of errors. Reason: the app will pass half-known data while a show loads, and a drawing error would stop the screen.
- **D-14** The year footer asks `theme.year_range` instead of reading the band table. Reason: same result, and the table's layout stays inside `theme.py`.
- **D-15** `REC_C` and `REC_R` live in `records.py`, the other layout constants in `screens.py`, `SOURCES` in `text.py`. Reason: each sits with its first user, with no import circle.
- **D-16** Where the design's `SPEC.md` and its code differ, the code wins. Reason: GZ-D-025.
- **D-17** Parity tests fail without `raqm`; they never skip. Reason: memo 1a, and a skipped comparison looks like a pass.
- **D-18** Strips are compared frame by frame, one test per strip. Reason: an average over 36 frames hides one bad frame; a test per frame would add 106 tests and no information.
- **D-19** `test/ui_samples.py` holds the limit, the comparison and the `raqm` message. Reason: the tests and the tool must not disagree.
- **D-20** The tool compares and writes difference images on every run, and takes names after `--update-references`. Reason: ruling 3 asks for a review of each changed file, and memo 1a allows only the failing ones to be regenerated.
- **D-21** The tool refuses `--out` inside `test/` even with `--update-references`. Reason: the flag then has one meaning, and output never mixes with references.
- **D-22** The contact sheet is 3x, as ruling 5 asks; the design's own was 2x. No separate 3x picture per screen. Reason: any viewer can zoom one.
- **D-23** `info` takes four pairs and ignores more. Reason: the fifth starts at y 124. The app has four.
- **D-24** Screens take no per-band overrides. Reason: the settings file belongs to a later build, and an optional argument can be added then without breaking a caller.
- **D-25** Paths beyond the brief's list: `controls.py` (D-1), `ui/__init__.py`, `.gitignore`, `DEVELOP.md`, `docs/Trixie Setup.md` (named in the memo) and `agents/IMPLEMENTATION.md` (every build's log).
- **D-26** The setup guide gives the `raqm` check and says that nothing has to be installed on a box set up with its steps. `libfribidi0` is named only for a box where the check says `False`, with the advice to update this program first. Reason: `raqm` is on in the owner's box; on another box an older version of this program can crash once a newer `raqm` is switched on.
- **D-27** (V1) One check only. The optional V2 of spec section 10 (`diff -r` of the reference folders) is left out. Reason: it would fail if spec S6 had to regenerate one reference, and `references_complete` already checks the set of files.
- **D-28** (V1) The check is the updater's, with new names, keys and limit. It keeps the test that git works and `GIT_ALLOW_PROTOCOL=file`. Reason: the whole suite includes the updater's tests, which use the real git.
- **D-29** (V1) Without `raqm` the check fails; it does not say "cannot evaluate". Reason: memo 1a wants a failure with the install command, and the tests print it.
- **D-30** (V1) The missing tests come first in the failure message. Reason: at the base `test_status_text_fits[Update failed]` fails too where `raqm` is on, and the stated signature must still be what the message begins with.
- **D-31** (V1) pytest's own limit is 155 s and the check's `timeout_s` is 170. Reason: Close allows the whole validation run 180 s by default, so the check must end before that; no `close.json` is added. Two runs of today's suite took 77 s and 62 s, and 1.5 times the slower is 116 s. The slowest run seen is 127 s; with the 15 s that PLAN allows the new tests it is 142 s. A run over 155 s says "cannot evaluate", not "fail", and may be retried once.
- **D-32** (V1) The required key `classic_fonts_basic` is replaced by `classic_text_unchanged`; there are still 26. Reason: `raqm` is on in the box, so the basic layout would change the classic pixels. The spec's S15 and section 4 match.
- **D-33** The classic fix covers `\n` only. `\r`, U+001C to U+001E, U+0085 and U+2029 still raise where `raqm` refuses them. Reason: `draw.text` raises on them too (tried), so `_getfontsize` alone cannot help, and cleaning the drawn text would widen the classic change beyond what the owner approved.
- **D-34** `classic_text_unchanged` compares with fonts the test loads itself, and compares the layout engine by itself. Reason: the expected values must not come from `controls.py`, and `FreeMono` gave the same pixels in both layouts, so pixels alone would miss three of the seven fonts.

From the review (round one, findings 1 to 10):

- **D-35** (finding 1) Parity has a second limit: fewer than 10 pixels that differ by more than 24 in any channel, per screen and per strip frame. The brief's mean limit of 2 stays. Reason: the mean misses small errors (a wrong icon colour gives 0.3). 24 is nearly three times the largest difference seen without a change (9), and the smallest named change gives 46 pixels. A change under 10 pixels is still not caught.
- **D-36** (finding 2) V1 counts passing cases named `test_<key>[<id>]`: 46 `screen_parity`, 6 `strip_parity`, 29 `clean_track`. Reason: one empty test per key could pass before. The count is checked only when the file has a passing test, so the message at the base does not change.
- **D-37** (finding 3) The tool's one seam is `main(argv=None, references=None)`. It is not a command-line option, and the `--out` refusal ignores it. Reason: a test can then use a temporary copy, and nobody can turn the refusal off.
- **D-38** (finding 4) Small rules now stated: the collecting count fits 150 px; a searching row keeps room for three dots; seconds round down; a file-name prefix is a letter, then letters, digits, `_`, `&`, `'` or `-` (letters only before a date without separators); `text_stays_in_picture` wraps `ImageDraw.ImageDraw.text`.
- **D-39** (finding 5) Top-row titles keep 6 px free before the text at the right, and the confirm title gets 109 px. Reason: 6 px is a clear gap in the label font, and the black box starts at x 120. All 46 references stay the same. `WIDESPREAD PANIC` beside `9 TAPES` is a real case, where the design's texts overlap by 5 px.
- **D-40** (found while checking finding 5) When `OFFLINE` would not fit on Playing, `FLAC` is left out first, then `SBD`. Reason: being offline is what the owner needs to know then, and the kind of source says more than the file format. It is on the approval card under B3.
- **D-41** (finding 7) Ruling 8 is tested: every reference name must stand in a docstring in `screens.py`.
- **D-42** (finding 8) 15 s for `test_ui_screens.py` alone is a hard limit in PLAN T9. V1 keeps 155 s and 170 s: 127 s (the slowest suite run seen) plus 15 s is 142 s.
- **D-43** (finding 9) `--update-references` without names rewrites only references that fail. Reason: memo 1a. A named one is rewritten if it differs at all, because naming it is a clear request.
- **D-44** `tape_list_back` also checks the mark on the playing tape's row. Reason: no reference shows a mark in that list, so parity cannot catch its loss.
- **D-45** (V1's time; corrects D-31 and D-42) pytest's limit is 210 s and `timeout_s` is 225. Reason: the dry run `20261214T033433Z-dry-beb068` measured V1 at 138 s and 72 s at load 9 to 10, so 127 s was not the slowest. With the 15 s allowed for the new tests a slow run takes about 153 s, too near 155 s; 225 s is also over 1.5 times 138 s (207 s). This is above Close's default 180 s. No `close.json` is added: it lies outside this build's releases and would change the limit for every feature. Instead the spec carries the `Close limit: expected to exceed` line, and Close cites the validator's final run (R5). That run stops counting if a file outside `plans/`, or one under `plans/ui-screens/validation/`, changes after it, so PLAN moves the last docs writes before it (T10). The 15 s hard limit of D-42 stays.

From the build (T3 to T5):

- **D-46** (T3) The `raqm_message` test catches any exception and asserts that it is a failure. Reason: a guard that skips would otherwise show as a skipped test.
- **D-47** (T4) `clean_track` details: after an extension is removed the trim uses step 2's characters; only round, square and curly pairs count as empty brackets, nested ones included; the disc token is `d` or `s` with 1 or 2 digits, the track token `t` with 1 to 3 digits, both glued to the date. Reason: the spec leaves these open, and each choice keeps the time linear.
- **D-48** (T4) One test beyond the 29 titles fixes the order of steps 2 and 3 (`Sugaree.mp3 http://archive.org/x` gives `Sugaree`). Reason: none of the 29 titles notices a swap.
- **D-49** (T4) The break characters tested include U+0001. Reason: Python's `split` treats the others as white space, so `wrap` passed without `one_line`.
- **D-50** (T5) `screens.py` reaches the scenes through `viz.make_scene` and does not import `scenes`. Reason: it needs nothing else from it.
- **D-51** (T5) Strip frames are not cached between tests. Reason: a cache could hide a changed drawing.
- **D-52** (T6) The import scan of `not_wired` takes the folder to scan, so a test can plant an import in a temporary folder. Reason: its deliberate break needed a file outside the released paths, which the approval gate rightly blocked.
- **D-53** (T6) Values outside their range are limited, not refused: the seek position to 0..length (time text and bar), `done` and `sel` to their lists, frame numbers to 0..last. A count or seek value that is not a number is treated as missing. Reason: S9's rule that odd input gives a plain picture.
- **D-54** (T6) `collecting` with no bands but a count still draws the count; only a missing count leaves the large number out. Reason: S9 names the two cases with two results.
- **D-55** (T6) The collecting count is cut at 150 px if size 30 is still too wide, the travel year fits 140 px, and an empty `year_text` shows the year. Reason: nothing may be drawn outside the picture, and a blank year helps nobody.
- **D-56** (T6) The `OFFLINE` fit uses the right edge of the chip's box. Reason: S8 says where the chip ends, not the space after it.
- **D-57** (T6) `current` in `list_menu` is compared on `one_line` text. Reason: otherwise a name with a line break loses its mark.
- **D-58** (T6) `one_line_text` also covers a band's name that holds a break character. Reason: the first break planted in `switching` was not caught.
- **D-59** (T7) The tool exits 2 for an unknown name, and counts a missing or unreadable reference as failing, shown black in the difference image. Reason: the spec gives no code for the first, and the second must not stop the tool.
- **D-60** (T7) The `--out` refusal also compares folders by file identity. Reason: on a Mac `TEST` and `test` are the same folder.
- **D-61** (T7) One test run renders everything; the other tool tests use five screens and one strip. Reason: the 15 s limit.
- **D-62** (T8) `docs/CODEMAP.md` also corrects the old count of `agents/` from 2 to 3. Reason: the counts come from `git ls-files`.
- **D-63** (code review) On Playing a counter too wide for its line is cut, after `FLAC` and `SBD` are left out, also online. Up to `9999/9999` nothing changes. Reason: nothing may be drawn outside the picture, and `OFFLINE` must stay whole.
- **D-64** (code review) A seek jump that is missing or not a number, or 0, reads `+0s`; the time text is cut at x 155. The chip itself is not cut. Reason: S9's plain result; jumps are fixed small numbers.
- **D-65** (code review) `text_stays_in_picture` also checks the top and bottom edges, except inside a rolling reel's tile. Reason: the reel slides its digits across its own edge by design.
