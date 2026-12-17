# Approval card: show-end
1. Changes:
   - The jack's end: `-1` after the last track, with a show loaded and no load, jump, switch or stop in flight, now shows Ended or starts the tour. Any other `-1` is ignored.
   - Play after the end starts the show again at track 1. Every wait inside the player is limited to 10 s, so a stuck player cannot hold the queue.
   - A load that is slow to start keeps Travel up until sound starts; "Couldn't play" still comes at 20 s.
   - The save never holds a negative track. THIS DAY rows: band alone on the big line, `year · venue` below; only S22a and S22b change.
2. Release: timemachine/ui/, docs/, agents/IMPLEMENTATION.md, test/
   ungated: none
3. Validation: 5 checks: V1 (agent-run pytest) and human checks H1, H1b, H2, H3 (owner, on unit 1).
   VALIDATION dry-run show-end
   verdict: CLEAN
   run: 20261217T145124Z-dry-afcd18 ended 2026-12-17T14:57:16.504Z
   pin: 1573e6a4d599ddffe9210b603974448d669bbdde6b7c0aaefce7aea4b5dca4e2
   code: head 0ded49c24c42 clean false | counts: AS-EXPECTED 1, HUMAN 4 | planted passes: 1 (0 synthetic)
   dry run: run by the session
   Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
4. Memo decisions: none (no memo; Rulings 1-5 settle the behaviour; D-517..D-529 in AMENDMENTS.md).
5. Open items:
   - Four production files change, one over the Small mark. Small is kept because the brief sets it, so the spec had no separate reviewer.
   - Not limited without `GD.py`: mpv's own calls and the pulseaudio restart. A play after sleep can wait about 20 s, or about 90 s if no audio output opens.
   - RB1: after the end the save holds `null`, which is what Sonos writes, not the last track. RB2: Rewind and FFwd do nothing on an Ended jack.
   - RB3: with tour off, a show that ends under the Dial, Tapes, a notice or sleep is not marked Ended (as today).
6. spec sha256: 3674bedb57b89c6a3a590ef6c13fdeaa809f9ef13e4ad9ca31d51b7d62718829 (58L)
   tokens: 5238138 prompt tokens so far (planning); budget 30000000 (17%)
7. approve show-end 3674bedb
Send these, one message each, waiting for each reply:
1. approve show-end 3674bedb
2. /clear
3. build show-end
