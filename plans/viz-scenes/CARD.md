# Approval card: viz-scenes
1. Changes: 19 new scenes drawn exactly like your reference (28 in all); the nine shipped scenes stay pixel for pixel. New colors: per-show era palettes for the record and ambient, new looks for Billy Strings and Widespread Panic, and home scenes only from those that make a good record.
   - Ambient picks its next scene by song cue, last track, then time (deep scenes from 9 minutes), and a 3-minute melt always changes the picture. Each next scene is made off the render thread, so melts don't stutter.
   - Art packs: built-in art in `timemachine/ui/art/`, your own read (never written) from `~/.gizzstream/art/`, drawn by `roses`, `flash` and `dvd`. `ui.json` bands take `eras` and `cues`.
   - The tests and reference pictures that the rulings change are updated and listed in REPORT.md. No test is removed.
2. Release: timemachine/ui/, plans/viz-scenes/design/ (as delivered), setup.py, tools/pi_bench.py, tools/render_screens.py, docs/, README.md, agents/IMPLEMENTATION.md, test/
   size-ok: test/reference/ui/anim/A13-opening-strip.png (538167 bytes, limit 512000; added after Close parked, as the owner allowed)
   ungated: none
3. Validation: 5 checks: V1 (agent-run, the full test suite offline) and human checks H1-H4 (you, on unit 1, before the merge).
   VALIDATION dry-run viz-scenes | verdict: CLEAN | run: 20261217T171645Z-dry-51ba3b ended 2026-12-17T17:22:37.761Z
   pin: 7e5722f110ef2d4edd0b91d04d58dde0eb7c6266fa3b2a30187cd694f873c9bc | code: head 0ded49c24c42 clean false
   counts: AS-EXPECTED 1, HUMAN 4 | not passing: H1, H2, H3, H4 (human, run at the review sitting) | planted passes: 1 (0 synthetic)
   dry run: run by the session
   Close limit: expected to exceed; Close cites the validator's run (R5).
   Without a covering run, Close parks before it commits and starts no run.
4. Memo decisions: 1a, as you answered: `roses` and `flash` show the show's own band's art if it has any, else the scene's own set.
5. Open items: on Sonos, a show with set-break gaps can put the track title off by one (as today), so a cue or the last-track rule can miss. Defaults I'll build unless you change them:
   - RB1: if a band's `scenes` list has only one scene, it runs on at 3 minutes instead of melting to itself.
   - RB2: if the next scene can't be made, the current one stays, with no caption, and the next change tries again.
   - RB3: a Panic picture with no date uses `liquid`, because `fuse` starts nearly black.
   - RB4: the track name appears with the melt, up to about a second later than today (an estimate).
   - RB5: your sprites drawn in "band" colors use the band's palette, not the era's.
   - RB6: `"replace": true` in a pack always turns off the built-in art, even if nothing in your pack is usable.
   - RB7: a pack with 8 or more sprites leaves no room for built-in ones. Your Dead pack has 2.
6. spec sha256: 57f842e82b7cb464d8646f7d7498b1b8198a39ca5031a6aab559553da82b0532 (401L)
   tokens: 27339891 prompt tokens so far (planning); budget 120000000 (23%)
7. approve viz-scenes 57f842e8
Send these, one message each, waiting for each reply:
1. approve viz-scenes 57f842e8
2. build viz-scenes
