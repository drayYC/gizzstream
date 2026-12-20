# Code review findings: artists (Phase 6)

Reviewer verdict: PASS. No blocker, no major, three minor.

1. [MINOR, high] test/test_artists.py:1769-1774: the R17 test pins this build's change-log entry as the newest, so the next build's entry fails it. Fix: find the entry anywhere in the change log. [fixed]
2. [MINOR, high] test/test_artists.py:1533, 1602, 1728, 1746: section comments name requirement numbers. Fix: say what the group covers. [fixed]
3. [MINOR, medium] test/test_artists.py:1707-1725: the before/after picture test reads commit 7a55bf8 and skips when a clone lacks it. [fixed: first rejected, then raised again as major in the test review and fixed there]

Checked and right: query strings; first download, top-up, refresh, reload, load; paging; the reader; the tool's output and exit codes; names, years, start year; footer geometry; docs against the code.

Observations, as the spec has it: a `Local_` or `Plex_` name chosen earlier still loads but has no row in the Artist menu; a performer folder whose stored items are all filtered out gets no top-up until the list is widened or the folder is moved away.
