# Test review findings: artists (Phase 10)

Reviewer verdict: CHANGES-REQUESTED. One major, four minor.

1. [MAJOR, high] test/test_artists.py:1839-1857: the "nothing above row 105 changes" test reads base pictures with git and skips without that commit. Fix: store the two top crops as fixtures, drop git and the skip. [fixed]
2. [MINOR, medium] test/test_artists.py:631, :923: `today` is computed apart from the code's own clock; a run across midnight fails. [fixed]
3. [MINOR, medium] test/test_artists.py:1499-1514: the broken-list `main` test passes if `main` never calls `set_listed`. [fixed]
4. [MINOR, medium] test/test_artists.py:62-65: the request guard covers `requests.get` only. [fixed]
5. [MINOR, medium] test/test_artists.py:904-914: a performer folder with every stored item filtered out gives no newest date and gets no top-up. [rejected: `load_tapes` skipped the top-up of a folder that loads nothing before this build too; the spec asks for the newest date from the raw items, which holds whenever something loads. Recorded in AMENDMENTS 25]

Checked and right: refresh tests run the real swap code; the thread test cannot pass without the lock; home folder and options file are never the real ones; query strings; footer tests.

## Re-review

PASS: findings 1 to 4 fixed, nothing broken by the fixes, 5 accepted as rejected. The stored crops were compared with commit 7a55bf8 by the orchestrator.
