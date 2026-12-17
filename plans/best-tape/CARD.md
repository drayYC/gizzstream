1. Changes (best-tape, Standard, feature): new stdlib `timemachine/showdata.py` (source kind, weighted rating with a fixed 3.5 prior `(n*avg + 2*3.5)/(n + 2)` and tiered pick, venue/city and track-title cleaners) · `Archivary.py`: new score, kept/scraped fields, one-time `fields-v2` id refresh in the background with a crash-safe swap · Tapes rows show kind + 5 drawn stars + review count; chips SBD/MTX by kind, FLAC only when Sonos queued FLAC · Sonos queue gets the cleaned titles · `ui-player` waits for the network, then 3 Sonos tries before S17 · docs, tests, references S08b/S08c/S08d.

2. release: timemachine/showdata.py, timemachine/Archivary.py, timemachine/sonos.py, timemachine/ui/, tools/render_screens.py, docs/, README.md, agents/IMPLEMENTATION.md, test/
ungated: none

3. Validation: 6 checks: V1 agent-run (the whole suite offline; test_best_tape, test_showdata and test_best_tape_app must pass) and human checks H1 to H5 on unit 1. dry run: run by the session
```
VALIDATION dry-run best-tape
verdict: CLEAN
run: 20261217T004537Z-dry-7b2083 ended 2026-12-17T00:52:08.290Z
pin: 938f0bba6fcbe0dc326ee7296a6fc41510fa775b2cef098cdec5f2dcd913e587
code: head 811c629b3c62 clean false
counts: AS-EXPECTED 1, HUMAN 5
not passing: [HUMAN] H1 Deploy the build branch; the box reaches the Dial as fast as before, the id refresh finishes in the background, and a restart does not refresh again
not passing: [HUMAN] H2 The box picks the best tape: SOUNDBOARD first on 10/10/2022, not the WEBCAST on 8/30/2024, 5 stars first on 10/2/2022, and the first tape sounds best
not passing: [HUMAN] H3 The screen shows a clean venue and city for never-played Gizz dates, no odd characters for Asheville, and clean track titles
not passing: [HUMAN] H4 On Sonos "Office", the Sonos app's queue shows the same clean titles as the box
not passing: [HUMAN] H5 After Wi-Fi comes back from setup, no "Sonos missing" notice and the show plays on "Office", not the jack (the Dec 16 bug)
planted passes: 1 (0 synthetic)
```
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.

4. Memo decisions: none (no memo; the rulings settle every choice). Owner rulings: no Relisten credit anywhere (R16); ruling 3 corrected to the fixed 3.5 prior (2016-05-23 picks ccm4.flac16, 3.83 vs 3.5; D-387's show average superseded).

5. Open: (a) re-review blocker 1 (`reload_from_disk` built straight from the id files, assigned last), minors 2-4 and the ruling-3 correction were edited after the last allowed review, so they were not re-reviewed; Phase 6 reviews them in code. (b) The expected winners are tested on real archive.org records fetched once; if the real data ranks another tape first, Phase 5 stops and routes back, with no fudge term. With the prior, beating an unrated soundboard needs weighted >= 4.5 from 3+ starred reviews (5.0 from 4 reviews). (c) Fact: the refresh swap waits only while a show is playing, as the updater does today; Play pressed while paused can wait behind a reload. Route-backs: RB1 lossless tie-break counts Flac/24bit Flac whatever the output (default: yes); RB2 only the new screen runs the refresh (default: yes); RB3 the 1-star/3-review override only against the top tier (default: yes); RB4 city dropped only when its first part is a whole word in the venue (default: as pinned, Asheville keeps its city); RB5 stars round to the nearest half (default: 4.67 shows 4.5).

6. spec sha256: f6d25b00739d6c0449069fc84a650bea43819394418787030d2b81ca331d3e30, 400 lines
tokens: 29558325 prompt tokens so far (planning); budget 120000000 (25%)

7. `approve best-tape f6d25b00`

Send these, one message each, waiting for each reply:
1. `approve best-tape f6d25b00`
2. `/clear`
3. `build best-tape`
