# paper-stage: discovery notes (index)

## Brief claims checked

`main`, `origin/main` and `origin/stable` are all 35c53e5 (checked by the orchestrator with git; there is no local `stable` branch). Every claim in "Facts about the repo" holds, except these:

| Claim | Found | Where |
| --- | --- | --- |
| Every post begins a new run | in part: a post can wait (`_defer`), be kept while asleep, be replaced in the one slot before the next round, or be dropped (`_Poster`, the Ambient after an Opening) | `render.py:355`, `:446-488`; `app.py:78-80` |
| Every post of the controller passes `_Poster` | `post` does; `wake(request)` goes past it, and so do `hold` and `release` | `app.py:84-85`; `states.py:1264`, `:2074` |
| The renderer finds some requests by name (five places) | also by class, and `after` is made inside `anim.py`, past `_Poster` | `discovery-notes-renderer.md`, item 2 |
| `_combined` replaces `_year_counts` | `Dial` carries both | `states.py:340-344`, `:728-730` |
| Today's renderer is held equal to a frozen copy | its output over the demo tour is, not its source; `render.py` and `push.py` may change | `test/test_paper_engine.py:162-172` |
| A random show has no Dial before it | holding Play on the Dial starts one straight from a Dial | `states.py:1167-1175`, `:2167-2169` |
| The two test files of build 1 run with the late files | only the edges file does today; the copy must see to both | `plans/paper-engine/validation/suite.py:28-45` |
| Load times to test include 60 s | today's rule ends a flight after 20 s without sound (`NO_AUDIO`) | `states.py:32`, `:624-630` |

None of them stops the build: the brief says a wrong fact is corrected in the spec and the work goes on.

## The five areas

- `discovery-notes-renderer.md`: life of a post, names and classes, hold bar, crossfade, the two threads.
- `discovery-notes-app.md`: every post of the controller, `app.py`, `kind` and `saved`, favorites, art, Playing's states.
- `discovery-notes-package.md`: `papermoon` signatures, caches, clocks, sample calls, how `hands.py` drives them.
- `discovery-notes-design.md`: the OV rules, OV-28, OV-48, costs, conflicts, 24 open points with the brief's default.
- `discovery-notes-tests.md`: prebuild, pinning tests, test rig, validation pattern, stale docs. (Its word-for-word copy of build 1's `plan.json` is left out here; the file is in the repo.)

## What the design must settle (from all five)

1. One slot between controller and renderer: 30 clicks must give 30 turns, and a Landing must reach the running trip, even when a round is slow.
2. A same-date update has no API in `Dialer`; `face` is compared by identity and the words cache lacks venue, tapes and bands.
3. A progress `Spin` right after `Landing` must not cut the flight; paper requests need their own `after`; `wake` must give a paper request.
4. The flight's `ShowView` lacks song, kind, room, FLAC and saved, so the stage can change at landing.
5. The save flow is a `Static` notice whose text sits in a lambda; the postmark needs the screen under it.
6. The hold bar: 24 rows, chosen by the paper run and not by "packed"; float picture needed; today's path unchanged.
7. Today's pre-built jobs would sit ahead of the paper jobs in the one FIFO queue.
8. `kind` must go through the display names (`showdata.KIND_NAMES`), and `fav` must stay the last `ShowView` field.
9. In today's look neither `push` nor `papermoon` may be loaded, not even through `ui/paper.py`.
10. "Random favorite" (OV-25 text, SPEC line 180) has no flag in `RandomTrip`.
11. Venue at once on the Dial in the paper look, while today's posted requests stay the same.
