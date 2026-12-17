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

## Decisions made (Phase 5, engineers)
- D-586 (T1). The OKLab helpers and the six styles are module functions of `viz.py`, not `Palette` methods. Reason: `Palette.glow` exists and must not change.
- D-587 (T3). A dtype used inside `frame()` is stored in `setup()` (`self.byte`, `self.index`). Reason: the engine test's float-allocation spy replaces `np` while `frame()` runs, and a dtype named through it fails.
- D-588 (T3). The reference's `home = False` class attributes are dropped. Reason: nothing reads them; `NOT_HOME` is the rule.
- D-589 (T10). `SceneWarm.take()` gives `None` after a cancel even if a scene is held, and `build` stores no scene once cancelled. Reason: no gap in which a cancelled holder hands out or keeps a scene.
- D-590 (T2). Pack files are opened non-blocking, checked with `fstat`, then read up to the limit; PNG size comes from the header before any decode. Reason: a link to a pipe or device cannot hang the box, and a bomb is refused before it is unpacked.
- D-591 (T2). A value that is not a finite number takes the default and logs one "bad number" line; a finite one outside its limits is clamped with no line. Reason: the first is a mistake in the file, the second is what the reference does.
- D-592 (T2). Only the first 8 raw entries of each list in a `pack.json` are read, with no line for the rest. Reason: as in the reference.
- D-593 (T2). `replace` counts only as `true` in a `pack.json` that is an object with `"pack": 1`. Reason: a file that is not a pack rules nothing.
- D-594 (T2). `icon_mask` decodes only the one image it needs and keeps the scaled mask per box size. Reason: `dvd` must not pay for converting sprites.
- D-595 (T5). `Lino.stencil_shift` and an unused grid line in `TieDye.setup` are dropped. Reason: nothing reads them and neither draws a random number.
- D-596 (T6). `_Wallpaper.art` is `""` on the base class; the reference's unused `stencil` and `order` are dropped, and `bisect` is imported at the top. Reason: only `Roses` and `Flash` name a set, and the same motif comes up at the same place.
- D-597 (T7). `cue_for` cleans cue words again when it matches, and an empty word matches nothing. Reason: a raw word and a stored one then behave the same, and an empty one would match every title.
- D-598 (T7). `next_scene` and `other_scene` do not guard against an empty list of names. Reason: `band_scenes` never returns one.
- D-599 (T9). A dropped `eras` or `cues` uses the existing log line unchanged: `ui.json: bands field <band>.<field> is not valid; dropped`. The spec's "(band, field, type name)" describes it wrongly: it has never held a type name. Reason: the spec asks for the existing line; tests check band and field only.
- D-600 (T9). A bare string where a cue row's list of words belongs is refused, and repeated words or rows are allowed. Reason: a string would be read as its letters; a repeat does no harm.
- D-601 (T8). A year before the first row of an owner's `eras` gives the band palette, not the built-in `ERAS`. Reason: the owner's table replaces the built-in one, and D-561 covers years before a table.
- D-602 (T11). Coming back to ambient from a menu or sleep counts as a melt for the 1.0 s gap. Reason: the cut is drawn by the renderer, and a melt right on top of it would cut it short.
- D-603 (T11). When a 3-minute step has no other scene to go to, no step is taken and the 180 s start again. Reason: `other_scene` returns None and a melt to the same scene would restart it.
- D-604 (T11). With no `warm_for`, `closing` is asked for before the melt is posted in the same tick. Reason: both orders draw the same; this one needs no second path.
- D-605 (T12). The stored record pictures are drawn with the scene they were stored with, passed as `scene=`; the new home scenes have pins and one new test of their own. Reason: the old pixels go on proving the record drawing after a home scene moves.
- D-606 (T12). `view` is named in each scratch set that has `pad`. Reason: it is a view of `pad`, which the spec's list leaves out.
- D-607 (T13). No test needed to wait for the builder: no existing test of the real `App` expects a melt at a track change. The checks of `eras` and `cues` went into the existing band tests. Reason: no separate field-list test exists.
- D-608 (T13). 20 reference pictures were rewritten, each named and explained. Rulings 4 to 6 explain them together with ruling 3 (the new scene lists), which ruling 6 draws the home scene from. Reason: a home scene is picked from the list, so the two cannot be told apart.
- D-609 (T14). `docs/UI.md` gains a table of the 28 scenes, which the spec names but the file did not have. `README.md` is unchanged.
- D-610 (orchestrator). T15, the first task of Phase 9, starts while the code review of Phase 6 reads. Reason: the Phase 5 check asks for `test/test_viz_scenes.py`, which PLAN writes in Phase 9, and the two touch different files. The phases are logged in their order; tests for code that the fix round changes are run again after it.
- D-611 (T15). The frame-time test keeps the quietest of 4 rounds of medians. Reason: a busy machine only slows a round, and a scene that is truly over twice the time is over it in every round. The limit is unchanged.
- D-612 (T15). "Any Geom" is tested down to 61x41. Reason: the reference's `dvd` cannot fit its 46x30 icon box into a smaller one either, and the box draws only 160x128 and the 200 square.
- D-613 (Phase 6 fix round). A PNG's size is checked again on the opened image, before any pixel is decoded. Reason: Pillow takes the size from the last IHDR chunk; a crafted 79 KB file took 769 MB.
- D-614 (orchestrator). A sprite is at most 120 px wide: wider art, such as a band's name, is shrunk to fit and is not dropped. Reason: a wallpaper tile is 124 px wide; a wide logo is sensible owner art, and dropping it would only leave a log line.
- D-615 (orchestrator). The art pack lock stays as it is: one lock, held while a pack is read. Reason: a pack is read once per start; the scenes of ambient melts are made on `ui-prebuild`. The built-in packs take 4 to 50 ms on the Mac and the largest the limits allow about 0.55 s. If the first record of a `roses` or `flash` show is drawn before anything was pre-built, the screen waits that long, once.
- D-616 (T16). An era year such as `1990.0` is refused. Reason: "whole years" is read as JSON integers, as `years` already is.
- D-617 (orchestrator). T18 runs before T17. Reason: both write the same file, and `artpack.py`, which T17 tests, is still in the fix round.
- D-618 (T18). The holder tests call `App.warm_scene` with a stand-in that has only a builder. Reason: the real code runs without starting a whole app.
- D-619 (T18). The controller tests without a builder thread use a holder whose event fails the test if it is waited on. Reason: a controller that blocks then fails at once and does not hang.
- D-620 (T18). Sleep and pause are entered directly in the exit tests. Reason: no public input leads from ambient to sleep in one step.
- D-621 (T18). The time limit of R17 is asserted on the fake clock; the Mac's real time is only printed. Reason: real time depends on what else the computer is doing.
- D-622 (T17). The sizes of the built-in sprites are a fixed table in the tests, measured from the shipped files. Reason: a changed art file then fails a test.
- D-623 (T17). The packaging test reads `package_data` from the text of `setup.py` and does not run it. Reason: no install and no side effects in a test.
- D-624 (Phase 10 fixes). The test of a track index outside the titles checks the name against `scenes.SCENES`. Reason: that is the one table of scenes.
- D-625 (owner, after Close parked `size-guard`). `A13-opening-strip.png` may be over 512000 bytes: one `size-ok:` line is added to the spec, which changes its sha256 from 70df2865 to 57f842e8 and needs a new approval. Nothing else in the spec changed.
