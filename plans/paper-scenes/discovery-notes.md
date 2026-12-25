# paper-scenes: discovery notes, index

Read at main e8965d5 (builds 1 to 3 merged). Six areas, one report each, saved as delivered:

- `discovery-notes-scene.md`: `ui/paper.py`, the art path, jobs, covers, memory
- `discovery-notes-controller.md`: `states.py`, `anim.py`, `app.py`, the guard, venues
- `discovery-notes-package.md`: `papermoon/program.py`, the sixteen scenes, `hands.Art`, the design text
- `discovery-notes-settings.md`: scene names, `ui.json`, docs, decision numbers, import rules
- `discovery-notes-packs.md`: art packs, `tools/art_pack.py sheet`, the drive, `art: false`
- `discovery-notes-tests.md`: the two checks, the test rigs, tests that hold the rose, times

## Brief claims checked

Nearly every claim holds; each report opens with its own list. These differ:

1. **Ruling 12 against "No other older test changes".** A paper sheet by default cannot pass `test/test_art_packs.py:1389` and `:1414`, which call `sheet`
   with no `--look` and pin today's sheet. The orchestrator read both tests: the conflict is real. Way out with the least change, for the card as a default:
   the calls in those tests get `--look now`; every claim in them stays word for word. Only the tests that cannot pass otherwise are touched.
2. **The seed of the show's `Night` (ruling 1).** Two reports disagreed. The orchestrator read `papermoon/night.py:117-127`: `seed` is drawn after 34 bits
   when the weather is snow and after 13 otherwise, and the weather comes from the date and the place read from the venue line. So a venue that becomes known
   later can change the seed. The spec must fix one seed and one order for a show.
3. **"The others less" than Band art's 0.5 s** (facts, `ui-prebuild`). The Drive and the Paper sea take about 1.1 s each, the Works about 0.45 s (`COSTS.md:82-101`, all guesses).
4. **"They find their starting point from git"**: true for V2. V1 has a written base count and `suite.py` uses no git. Neither holds a commit id.
5. **"At most two made scenes beside the one on show"** (ruling 4) is one more than `COSTS.md:103` allows. The brief wins: about 45 MB at worst.
6. `_checked_field` is at `settings.py:83`, its `scenes` check at `:93-96`. All other line numbers hold.

## Traps the spec must answer

- `scene_for` gives cue and deep-list scenes that are not in the show's list, so `art: false`, a slow scene and a failed one cannot be handled by the list alone.
- `_Poster` swallows the first `Ambient` after `Opening`, so the first scene must travel on `Opening`.
- A field filled only in the paper look must be called `data`: `test_r1_both_looks_post_the_same_requests` leaves out only `pre`, `warm` and `data`.
  The same test wants the same sequence of requests in both looks.
- Scenes need a whole `Night`; the live one is changed in place by another thread. `Shirt` reads the song number when it is made. Living `Night`s are capped by an older test (`test_paper_stage.py:3791`).
- `test_paper_stage.py:3547` pins the exact list of makers that run on `ui-prebuild`.
- The guard's report carries no scene name.
- A song that changes under a menu brings no new scene today (`states.py:1090`).
- `_asked` is never cleared with `_facts`, and a failed read posts nothing: a chain that waits for a reply can stall.
- The venue is one per date, not per band.
- Cue words with no Latin letter or digit become an empty word in `program.cue` and may match wrongly (not run).
- 16 scenes times 2,000 pictures may not fit in 60 s with everything else: measure early.
- Every requirement needs a `test_r<n>_` test before Phase 7; an xfail counts as skipped.
