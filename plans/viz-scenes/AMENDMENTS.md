# Amendments: viz-scenes

Decisions continue from D-545. D-542 to D-544 and GZ-D-029 are on the show-end branch (PR 15) only, so main has a gap
until it merges. The spec's route-backs RB1 to RB7 are open to the owner; their defaults are built unless changed.

## Owner rulings
- Memo, "as recommended": choice 1a. `roses` and `flash` show the show's own band's art if it has any, else the scene's
  own set. H2, H3 and H4 are checked with the memo's corrected wording.
- GZ-D-030 to GZ-D-042 are the owner's VZ-1 to VZ-13, in order (brief, ruling 1):

| Id | Ruling | In this build |
|---|---|---|
| GZ-D-030 | 19 new scenes; the nine shipped ones are not edited | yes |
| GZ-D-031 | new lists for five bands and a longer general list; Dead & Co, JRAD and DSO unchanged | yes |
| GZ-D-032 | color rules: OKLab styles; new Billy Strings and Panic palettes and accents | yes |
| GZ-D-033 | era palettes for the Dead and Gizz; accents stay; `ui.json` can replace them | yes |
| GZ-D-034 | the home scene is never one of the ten in `NOT_HOME` | yes |
| GZ-D-035 | `next_scene` picks what ambient melts to; `cues` add words | yes |
| GZ-D-036 | the owner's art stays on the card; the repo ships original drawings only | yes |
| GZ-D-037 | four uses of band art | wallpaper and icon; stencil and parade in build 2 |
| GZ-D-038 | the overlay's clock | build 2 |
| GZ-D-039 | art pack format 1; the owner's, then the built-in one | yes |
| GZ-D-040 | `ui.json` keys `art`, `eras`, `cues` | `eras` and `cues`; `art` in build 2 |
| GZ-D-041 | no heavy effect, no new pre-built frames | yes |
| GZ-D-042 | a scene knows its band | yes |

## Decisions made (Phase 2, architect)
- D-545. `Ambient` gains `scene=""` and `warm=None`, last; step 0 always has `scene=""`; `warm` is left out of equality.
  Reason: the request still equals `Opening.after`, so no second post interrupts the Opening, and `tools/ui_demo.py`
  needs no edit.
- D-546. The controller waits for the warm scene and posts the melt after it. Reason: `render.py` stays untouched and no
  thread blocks.
- D-547. The scene is warmed by a `SceneWarm` on the existing `ui-prebuild` builder. Reason: no new thread on a small
  board, and stop and error logging exist there already.
- D-548. A new scene belongs to the builder until `finished` is set, then to the render thread, handed over once by
  `take()`. Reason: no lock in the render loop and no scene used by two threads.
- D-549. Reposts carry the shown step and scene, with the same holder, until the melt is posted. Reason: the controller
  reposts once a second; the holder stays because the renderer keeps only the latest request and may skip the first one.
- D-550. Steps are numbered by a counter that only goes up. Reason: with skipped or failed warms, the shown step plus one
  could repeat a number and the renderer would see no change.
- D-551. A newer step cancels the older warm, and a ready one waits until 1.0 s after the last melt was posted. Reason: a
  melt is 20 frames at 20 a second, and a new step inside it would cut it.
- D-552. `_enter` cancels the pending warm. Reason: every change of state goes through it, so no path is missed.
- D-553. Coming back from a menu or sleep is a cut to the shown scene, made on the render thread. Reason: that is today's
  behaviour, and nothing is moving yet that could stutter.
- D-554. `elapsed_s` is 0.0 at a track change, and at a timer step when not playing, offline or unknown. Reason: on the
  jack the position read in that tick can be the old track's, and the deep list must never follow a guess.
- D-555. A missing or negative track index gives an empty title and an `n` that cannot be the last. Reason: no cue and no
  last-track rule on bad data, and no exception.
- D-556. The repeat rule is its own function, `other_scene`, used only at 3-minute steps. Reason: ruling 7 names that melt
  only; a track change has a new seed, so the same scene name is a new picture.
- D-557. Owner cues come before `CUES` rather than in place of them. Reason: ruling 7 says "before"; the reference code
  replaces them, and the spec wins for behaviour.
- D-558. Cue words pass through the clean-up a title gets. Reason: `"St. Stephen"` written in `ui.json` then matches.
- D-559. `eras` has at most 32 rows, `cues` at most 64 rows of 32 words; one bad row drops the field. Reason: that is how
  `validate_bands` treats a bad field now, and a limit keeps a bad file cheap.
- D-560. `show_scenes` works by position in the list. Reason: a list with a name twice keeps its present order.
- D-561. A year before the first era row gives the band palette. Reason: no row covers it, and the band palette is the
  present look.
- D-562. Travel's tunnel keeps the band palette through a test in `scene_for` (a named scene at step 0). Reason: "Travel is
  untouched" and its code need not change.
- D-563. The pack cache key is the collection and the two roots, under one lock, with "no pack" kept. Reason: two threads
  can ask at once, and a missing folder must not be looked for at every scene.
- D-564. "Has any" means one converted sprite with `wallpaper` true in the band's pack. Reason: a band with only stencils
  would otherwise get an empty wallpaper.
- D-565. Icon order: owner icon, owner first stencil, built-in icon, built-in first stencil, then the record; a broken one
  falls to the next. Reason: ruling 11's order within ruling 10's owner-first rule.
- D-566. Pack files are read with a size limit and decoded from memory, PNG only; `pack.json` is at most 64 KB. Reason: a
  link to a device or a huge file cannot hang or fill the box.
- D-567. Links are followed if they lead to a regular file inside the limits. Reason: the owner's own card; the limits
  already cover the harm, and a refusal would surprise.
- D-568. Pack log lines use fixed text or an error's type name, with the entry's kind and number. Reason: exception text
  can hold a path.
- D-569. `_Wallpaper` names its own set in `art`, not `collection`. Reason: `collection` is now the show's band, which is
  what memo 1a needs to tell apart.
- D-570. `artpack.py` is imported by `scenes.py` inside methods, and reads nothing at import. Reason: the import-order test
  and a quick start.
- D-571. New scenes join `SCENES` only with the tables (T7). Reason: until then the existing suite stays green and shows
  real defects.
- D-572. The 2x frame-time test takes the reference as at least 0.05 ms and compares medians of interleaved runs. Reason:
  several scenes take about 0.01 ms on the Mac, where a ratio is noise.
- D-573. `tools/pi_bench.py` is not edited. Reason: it reads `SCENES`; its math over 28 scenes took 1.1 s on the Mac, far
  inside the test's 60 s.
- D-574. The overlay's fade tables stay out of `artpack.py`. Reason: only build 2 uses them.

## Decisions made (Phase 2, validation plan)
- D-575. (Superseded by D-582.)
  V1's planted pass is marked `synthetic`. Reason: its 3569 base test names and their format are pytest's own at 0ded49c
  (`--setup-plan`, which lists the tests without running them), but the outcomes were not observed, and the 26
  `test_viz_scenes` cases are made up. A real capture needs a full suite run, which this dispatch did not make.
- D-576. V1 gives pytest 1500 s and the check 1560 s. Reason: seven runs of nearly this suite took 214 to 271 s, and 3
  times the slowest is 813 s; the limit allows the suite to grow to about 500 s, times 3. A hung suite costs 25 minutes.
- D-577. V1 fails a suite that is cut short: fewer than the base's 3569 tests in the XML, or fewer than pytest collected
  (`count_collected.py`, a small plugin). Reason: pytest can stop early and still exit 0 and write its XML.
- D-578. No scope check in the plan. Reason: most out-of-scope items (no overlay, no new thread, no logo, no edit inside
  a shipped class) need a reader, and the rest would hang on git state that differs between the base, the uncommitted
  tree and the branch. The code review asserts the list, T19 checks it again, and Close holds changes to the releases.

## Decisions made (Phase 3, fix round one; the findings are in `review-findings.md`)
- D-579 (finding 1). The scene on screen is `names[0]` while `_amb_scene` is `""`, and the repeat rule replaces only a pick
  equal to the scene on screen. Reason: a Dead show with home `trails` picks `trails` again 900 s into a track.
- D-580 (finding 2). `__init__` sets the ambient fields, the pending record and the last melt's time before the first
  `_enter`. Reason: `_enter` cancels the pending record, and nothing else it newly reads is unset there.
- D-581 (finding 3). Tests in `test_viz_scenes.py` are named `test_r<n>_...`; R1, R2 and R3 have a case per scene; V1
  requires a pass for each. Reason: one trivial test satisfied V1. V1 still cannot tell whether a test proves its
  requirement; the code review does.
- D-582 (supersedes D-575). V1's planted pass is `base-output`: the JUnit XML of a full run at 0ded49c (3569 passed, 173 s)
  with 70 passing `test_viz_scenes` cases added, named by D-581. The test count is updated and the Mac's host name is
  replaced by `localhost`. The limits of D-576 stay: 3 times a suite grown to 500 s is longer than 3 times any run so far.
- D-583 (finding 4). The warm scene is held only in `frames[0]`, so `Builder`'s own clearing covers a cancel during a build,
  and `Builder` is not changed. The controller polls and never waits, so a holder that never finishes costs one melt.
  Reason: `App.stop` ends the controller's thread before it stops the builder, so this is a shutdown case only.
- D-584 (finding 5). R17 asserts threads, frame counts and fake-clock time; the Mac's real longest step is printed and not
  asserted. Reason: a real-time limit fails on a busy Mac, and says nothing about the box (H1, H2).
- D-585 (finding 6). Opening ambient counts as a melt: the last melt's time starts at `now`. Reason: one rule for every
  melt, and the first step cannot come in the middle of the Opening's hand-over.
