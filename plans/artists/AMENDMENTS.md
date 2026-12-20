# Amendments: artists

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and,
for a new path, its `release:` line for the owner to approve.

1. 3.1, R3 (architect decision, D-638). The reader is a new module, `timemachine/artists.py`: `config.py` imports the
   box's player libraries, which the Mac tool cannot load. The line is already in the spec's release list, beyond the
   brief's: `release: timemachine/artists.py`.
2. Section 2, R2 (architect decision). One bad entry is dropped and the rest is used, so a typo does not take away every
   artist; a file with no valid entry counts as broken. One warning in all. No release line.
3. Section 2 (architect decision). A `collection` entry's value must equal its `id`: the folder name is the collection
   everywhere else. No release line.
4. 3.1, 3.2, R4, R5 (architect decision, D-639). `identifier`, `years` and `skip` are applied to items, not put in the
   query; the query stays ruling 4's and the tool can name the reason. No release line.
5. 3.1, R5 (architect decision). An item without `addeddate` is not stored: loading a period file reads that field from
   every item and would fail. No release line.
6. 3.2, R6 (architect decision). Paging for performer entries counts and dates from the raw page and stops when a page
   brings no new identifier. The loop for collections is unchanged. No release line.
7. 3.2, R7 (architect decision). The same filter and tag run when a performer folder is loaded, which covers a folder
   downloaded earlier without the tag and makes a `skip` edit work at the next start. No release line.
8. 3.2, R4 (architect decision). `_get_chunk` and `_get_tapes_year` have no caller, but honour `find` because ruling 4
   names them. No release line.
9. 3.2, R9 (memo 3a). Set-break rows match with the spaces removed from the file's artist name; only `Jerry Garcia Band`
   has any. No release line.
10. 3.3, R10 (architect decision). `check` leaves the date window out of its query, so undated and out-of-range items
    are listed with a reason. Exit codes 0, 1, 2. No release line.
11. 3.4, R12 (architect decision, D-640). `app.py` hands names and years to `theme.set_listed`; `theme.py` reads no file.
    No release line.
12. 3.4, R12 (architect decision). Hold Play's 20 passing years end at the last recorded year for a band whose last year
    is `null`. No release line.
13. 3.5, R14 (told to the owner after the memo, GZ-D-044). The footer's span grows only to years with a recording on the
    box. This replaces the earlier idea of stretching it to the chosen year. No release line.
14. 3.5, R15 (architect decision). Heights are drawn rows; the gap rule holds for a whole footer (gap up to 37 years);
    the triangle uses rows 105-107 and rounds left on an even bar. No release line.
15. 3.7 (architect decision). Existing footer tests in `test_ui_screens.py` and `test_fix_pack.py` change to the new
    drawing; they are under the released `test/`. No release line.
16. 3.7, PLAN T6 (spec review 1, finding 1). The existing tests to change are named one by one, nine in all, from a run
    of the whole suite on a scratch copy with the new footer. Makes entry 15 exact. No release line.
17. 3.2, R6 (finding 3, architect decision). The next page's date comes from the raw page's last item with a usable
    date, so a list or a broken date cannot spoil the query. No release line.
18. 3.5, R14, R15 (findings 4 to 6). The combined footer is any box with more than one band loaded; the triangle's clamp
    is a guard, tested through the helper; a year without shows goes from 2 rows to 1. No release line.
19. 3.2, 3.6, R6 (review's open questions, architect decision). The refresh's 98% check stays, as the brief rules; the
    one rare case that fails at every start, and its cure, are stated. Nothing kept writes no marker. No release line.
20. 3.3 (architect decision). The tool puts the reader in `sys.modules` before running it; without that its dataclass
    does not load by file path. No release line.
21. Section 2, R1 (PLAN T4, live check 2026-12-20). `GovtMule` gets a `skip` of four recordings titled as Warren Haynes
    (2019-12-27) and Trey Anastasio (2025-04-04, three), judged by title; 446 kept. No other entry changed and no pick was
    left out. No release line.
22. 3.1 (engineer decision, T2). `performer_entry` and `usable_date` are public in the reader, because `Archivary.py`
    and the tool use them. No release line.
23. 3.3 (engineer decisions, T3). An answer that cannot be read prints `archive.org did not answer (ValueError)`; a
    cursor that repeats or runs past 500 pages prints `(endless paging)`; both exit 1. No release line.
24. 3.7, R15, R16 (engineer decisions, T6). "Equal above row 105" is tested against the nine pictures at the base commit
    with the suite's own picture comparison, since the stored PNGs differ from a fresh drawing by font noise; a combined
    footer with no recorded year is the chosen year alone. No release line.
25. 3.2, R7 (orchestrator decision, Phase 10). A performer folder whose every stored item is filtered out loads nothing
    and gets no top-up until its entry is widened or the folder is moved away, because `load_tapes` skips a folder that
    loads nothing, as before this build. A refresh is refused while a stored period holds only filtered items (the limit
    3.2 accepts). Both are pinned by tests. No release line.
