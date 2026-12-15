# Review findings: sonos-length (Phase 6, Small: code + tests)

Verdict: PASS, no major issues. Static review.

- F1 · minor · `timemachine/sonos.py` `_length_text`: a huge digit string or int raises OverflowError instead of returning None, which would abort the whole load. [fixed]
- F2 · nit · `test/test_sonos_length.py` `test_known_length__an_address_with_another_extension_is_still_queued_by_address`: tests the .wav fallback but counts toward `known_length`; rename it out of that key. [fixed]
- F3 · nit · `timemachine/sonos.py` `_lengths_of`: a non-string `url` would raise AttributeError; skip non-str urls. [fixed]

Round 2 (same reviewer, resumed): F1-F3 fixed, no new findings, no major issues.
