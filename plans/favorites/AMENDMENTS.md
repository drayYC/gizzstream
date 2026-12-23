# Amendments: favorites

Numbered entries, appended in order. Each names the spec section or requirement it changes, the reason, and,
for a new path, its `release:` line for the owner to approve.

1. R20, R29 (memo 1b, owner's answer, GZ-D-045). The copy is MP3 first, per track, and Ogg only for a track with no MP3.
   This overrides ruling 8's "same files the headphone jack streams". A saved track plays on the jack as MP3, where a
   streamed one is Ogg when the show has it. No release line.
2. R32 (memo architect decision). Ogg from the box is declared `application/ogg`. What is declared for archive.org Ogg
   stays `audio/ogg`. No release line.
3. R1, R4 (memo architect decision). A save from the Dial is settled on ui-player, then the notice appears, so its hint is
   right. While a load runs, the notice waits for it. No release line.
4. R2 (memo architect decision). The Year hold also works on Stopped and End of show, which share the Paused state and its
   holds. The owner would notice it, so it is also route-back B3. No release line.
5. R4 (memo architect decision). If a show ends under the save notice, the return draws End of show, not Playing. No
   release line.
6. R19, R37 (memo architect decision). The file server keeps serving a removed show while it is held. No release line.
7. R30 (memo architect decision, D-650). The archive.org check has its own 5 s limit, as a Sonos load can make no network
   call at all. It is made only when the box has a fully saved copy to use instead, so other loads are not delayed. No
   release line.
8. Section 3 (D-647). One module, `timemachine/favorites.py`, holds the store, the tape builder, the copier, the probe and
   the server. The app gets one object by a keyword that is None by default, so older tests run with the feature off. No
   release line.
9. Section 2, R12 to R15 (D-648). Identity is carried by the band. `foreign` is worked out from the Dial's snapshot at
   load, so it also covers a show that left the lists. Date and `shownum` cannot tell two shows on one date apart. No
   release line.
10. Section 4 (D-648). A pick from the list uses the counted command `play` with the band as an extra argument. A new
    command name would need its own entry in every place that waits for `play`. No release line.
11. R28 (D-649). A favorite plays from a tape object of its own. The archive's objects are swapped by the refresh, and
    reading their tracks changes them. For a favorite the lock is not held while tracks are read. No release line.
12. R1 (architect decision; corrected after spec-1.3). From the playing screens the loaded tape is saved. From the Dial it
    is saved only while it plays or is paused and its band and date match, because only then does Select return to it.
    Otherwise the tape Select would start is saved. No release line.
13. R17 (architect decision). Files are named by number, folders by date and a hash. The broken index is
    numbered, so a second one does not replace the first. (Corrected after spec-1.1: a folder that no entry names is never
    deleted by the box; see entry 26.) No release line.
14. R19 (architect decision). After a completed switch to a room the idle jack does not hold the show, because a switch
    back always loads again. Otherwise a box that plays on Sonos would keep removed files until a restart. No release line.
15. R23 (architect decision). 408, 425, 429 and 5xx are waited out like a lost network. Any other 4xx refuses the file until
    the next start, as does a wrong length 3 times. No release line.
16. R25 (architect decision). 2 GB is 2,000,000,000 bytes. A full show is passed over and the next is tried, as a smaller
    one may fit. No release line.
17. R21 (architect decision). A save copies the item's cached page when it is good; otherwise the copier fetches it, so
    ui-player never waits on the network for a save. No release line.
18. R35, R36 (D-651). The port is given by the system, the bind address is the one towards the room, and the path starts
    with a random token. The original file name is only the end of the address, as the Sonos player finds its place by it.
    No release line.
19. R36 (architect decision). A malformed or multiple range gives the whole file with 200, which HTTP allows. No release
    line.
20. R32 (architect decision). A reload after a lost queue sends the addresses the show was loaded with. The source is
    chosen again only at a load or a speaker switch. No release line.
21. R38 (GZ-D-046). A None title counts as missing when it is read, so pages already cached are healed with no download.
    The page is now written the safe way. No release line.
22. R8 (architect decision, route-back B4). `Waiting to save` does not fit beside two dates in three at 11 px. A favorites
    row uses 10 px when that makes it fit. No release line.
23. R5 (architect decision). The heart's left edge is 3 px right of the name, so the name gives up 10 px. Measured in
    scratch: the longest name ends in an ellipsis with the heart at x 145 to 151. No release line.
24. R39 (architect decision). New pictures are S25a to S25h, the next free prefix. The picture count goes from 70 to 78.
    No release line.
25. R27 (architect decision). Up to 5 offline candidates are kept, so a tape whose page is refused does not leave a
    stream-only favorite without a copy. The save hint speaks of the first one. No release line.
26. R17, R18, R40 (spec-1.1, route-back B6). Start deletes only part files and the folders of entries marked `removed`. A
    first save after a bad index makes a good index, so a rule that trusts a good index would lose the old copies one start
    later. The cost is space that only the owner frees; start logs how many such folders there are, and `docs/UI.md` has the
    commands. A bad entry is written back as it was, so a newer program can still read it. No release line.
27. R19 (architect decision). A folder is kept while another entry names it, as two entries can hold one tape (two bands'
    lists, or a removed show that is still held). A `removed` entry does not stop another tape of that show from being saved.
    No release line.
28. R13, R15, section 4 (spec-1.2). `Tape.index` is -1 when the loaded tape is foreign or not in the date's list, and the
    tape list then has no playing row. So Select on its first row starts that tape and never returns to another band's show.
    No release line.
29. R38 (spec-1.4). A copy-first tape listed out of track order is now put in order, as its original-first twin is. The
    guard against losing or doubling a track covers only tapes the base does not reorder. A guard for all tapes would
    change the track lists some original-first tapes have today. No release line.
30. R38, section 3 (found while fixing spec-1.4). `golden-tracks.json` pins `track` as null for the copy-first cantor tape.
    With numbers read first these 25 values become 1 to 25, in both lists. Measured in a scratch copy: titles, originals,
    files and order stay equal, as do the other two tapes. The fixture changes on purpose; its test does not. The path is
    inside `release: test/`. No release line.
31. R28, R31 (spec-1.5). `BaseTape.page` holds the page the tape was built from, and the Sonos code reads the FLAC files and
    lengths there first. A favorite built from the store's page has no need of the item's cached page. No release line.
32. R30, R33, R34 (spec-1.6, route-back B7). A speaker switch keeps the loaded tape object and decides only where its files
    come from. A swap would change titles, kind, count and track places in the middle of a show, and what is held. (Corrected
    after spec-2.1: a stream-only tape with archive.org down is silent after a switch, and the switch itself mostly goes
    through; the offline tape needs Stop, then a new pick.) No release line.
33. R16, R30, R33 (spec-1.7). A row of the Tapes list is never swapped for another tape: ruling 7 says it plays that tape,
    and `_is_current_load` drops the report of any other. So a stream-only saved tape picked there streams or fails; from
    every other route it can give way to the offline tape. Retry repeats the load it retries, with its row. No release line.
34. R22 (spec-1.8). The copier refuses any address that is not https before it opens it, the first one included. The allowed
    scheme and host are arguments, so tests can use a fake on localhost. No release line.
35. R21, R30 (spec-1.9). The after-stop thread check names `fav-copier`, `fav-server*` and `ui-*`. `fav-probe` is left out:
    a hung name look-up cannot be stopped, and the thread is a daemon. No release line.
36. R40, Close (spec-1.10). `plans/artists-fixes/` is outside the release list, so the change log entry and `REPORT.md` item 7
    record that its open finding 43 is closed. No release line.
37. PLAN T8, T9 (spec-1.11). What needs `Loading.band` or `Tape.foreign` moves to T9, and what the menu rows need
    (`Snapshot.unsavable`, `Tape.savable`) moves to T8, so each task is tested alone. No release line.
38. Section 1, V1; PLAN T12 (architect decision). V1 runs the test files in three pytest processes side by side, then one
    more for the files with tight real-time limits and for any file it has no time for, `test_favorites.py` included. The
    same 7307 base tests run and are judged as before, and each group must also report all it collected. 141 to 315 s in
    six runs, where one process took 381 to 583 s. `timeout_s` goes from 1860 to 1200. No release line.
39. R38 (T1 engineer decision). `reorder_tracks` also takes the track numbers known at first listing, so the base's choice to
    reorder is reproduced exactly. No release line.
40. R38 (T1 engineer decision). The page's part file is named by process and thread, as two threads can load one tape, and is
    removed on failure. There is no `fsync` on the item cache: an unreadable page is fetched again. No release line.
41. Tests (T1 engineer decision). The harness stays inside `test/test_favorites.py`; its network guard is active only for that
    file's tests. No release line.
42. R20 (T2 engineer decision). `CopyFile.url` is the track's own unencoded address, so it can key `tape.saved`; the copier
    encodes it. Card numbers start at 001 and count only tracks that have a file. No release line.
43. R20 (T2 engineer decision). A phish.in `length` is None, as the unit of the page's duration is not verified. An address
    that is not https stays in the plan, for the copier to refuse. Set breaks are known by the file's `path`. No release line.
44. R28 (T2 engineer decision). A page is good when it has a `files` list (archive.org) or `total_pages` and `data.tracks`
    (phish.in). With no page anywhere the tape fetches and writes the item cache as any tape does. No release line.
45. R27 (T2 engineer decision). Offline candidates are unique by identifier and leave out tapes with no record. No release
    line.
46. R17 (T3 engineer decision). The store reads nothing before an explicit `start()`, so an index not read is never
    overwritten. An index that cannot be read is treated like a failed set-aside: no write and no delete in that run. No
    release line.
47. R17, R19 (T3 engineer decision). Only `start()` and `held()` delete, and only once the `removed` mark is on the card. A
    second live entry for a key, and a bad entry's folder name, are kept. No release line.
48. R1, B2 (T3 engineer decision). A save still succeeds when only the page cannot be written, as the copier can fetch it. No
    release line.
49. Section 4 (T3 engineer decision). An entry also holds `offline` (the chosen candidate) and each file `done`, as a file of
    the right name alone proves nothing. Card full, passed-over shows and partial bytes are kept in memory only. No release
    line.
50. R17 (T3 engineer decision). `saved_files`, `fully_saved` and `tape_for` look up the entry as it is now, so an older
    snapshot gives the right files. No release line.
51. R22 (T4 engineer decision). The copier uses `http.client`, as `stop()` needs the socket to end a blocked read. The CA list
    is the one of requests; system proxy settings are not used. Connect 10 s, read 30 s. No release line.
52. R22, R23 (T4 engineer decision). A file's size is the server's `Content-Length`, not the page's; 0 is a wrong length. A
    connection closed early is a wrong length (3 tries); a reset or a time-out is tried again without limit. An item page over
    32 MB, or a 200 answer that is no page, is refused. No release line.
53. R25 (T4 engineer decision). A failed attempt leaves its `.part` until it is overwritten or until the next start, so the
    copier deletes nothing. No release line.
54. R23 (T4 engineer decision). `wake()` ends a wait early. After an unexpected error the show is passed over until the next
    start. No release line.
55. R27 (T4 engineer decision). An offline tape is recorded only once its page is good and has files to copy. No release line.
56. R21 (T4 engineer decision). `os.nice(10)` on Linux only, as elsewhere it would slow the whole program. `stop()` cannot cut
    a name look-up or a connect in progress; the thread is a daemon and does nothing late. The after-stop check uses a
    connected fake. No release line.
57. R36, R37 (T5 engineer decision). The server reads requests itself on `socketserver.TCPServer`, one per connection, so the
    10 s limit covers the whole request. A request over 16 KB or too late is closed with no answer. No release line.
58. R37 (T5 engineer decision). The 17th connection gets its 503 after at most 0.2 s of reading, so that a reset does not
    swallow it. No release line.
59. R35 (T5 engineer decision). There is no extra check for ports 80 and 9090, as the system does not give them out for port
    0. A restart for a new address drops every old path. No route, `0.0.0.0` or a host name is a failed start. No release line.
60. R29, R31 (T6 engineer decision). A saved path is used only if it is still a file when the show loads. An empty `tape.box`
    counts as unset. No release line.
61. R32 (T6 engineer decision). The loaded show keeps its own copy of `tape.box`, so a reload sends what the load sent. The
    room's address comes from `SonosPlayer.coordinator_address()`. No release line.
62. Tests (owner ruling, 2026-12-23). `progress_archive` in test/test_ui_app.py now works from the test's temporary folder; what
    the two tests check is unchanged. `plans/favorites/guard/` is committed with the plan files. No release line.
63. R5 (T7 engineer decision). The heart starts 3 px after the band's name, at most at the end of the name's room. While the
    Dial's heart is hidden (rolling, or an empty date) the name keeps its full room. No release line.
64. R8, R39 (T7 engineer decision). The notice's title has the band's accent, as "Speaker changed" has. No release line.
65. R5 (T7 engineer decision). The old test that lists the last fields of `ShowView` gains `fav`; the field is required by R5.
    No release line.
66. R6 (T8 engineer decision). `Controller.favorites` is None (off) until the first rows arrive, so the app without favorites
    behaves as before. No release line.
67. R9, R11 (T8 engineer decision). The list shows the last rows posted: a removed show goes when the new rows arrive, and
    turns and presses act on the rows drawn. Only redraws caused by new facts are held to one a second. No release line.
68. R2 (T8 engineer decision). A show is unsavable when its first tape has no `raw` record (Plex, local files). A favorite with
    no venue shows its date only. No release line.
69. R1, R2 (T9 engineer decision). The hold on YEAR and SAVE THIS SHOW use one rule for which show is meant. An open YEAR
    label is refreshed when the favorites arrive or a tour load is given up. No release line.
70. R11 (T9 engineer decision). The remove question has the accent of the show it is about. No release line.
71. R12 to R15 (T9 engineer decision). A retry, or a pick that reuses a tour's running load, keeps the band. A tape list with
    no playing row highlights its first row. No release line.
72. R1, R4 (T10 engineer decision). The player thread posts the rows itself before `fav_saved` and after a remove, so the heart
    does not wait for the copier. A save of the loaded show uses the venue on the screen. A second save of a show answers with
    the stored entry's hint; a save that raises answers "failed". No release line.
73. R21, R41 (T10 engineer decision). The copier starts just after "loaded", before the updater. Favorites stop after the app
    has joined its own threads. No release line.
74. R16, R28, R30 (T11 engineer decision). The choice of source is in favorites.py; the app only puts the steps in order. The
    probe asks for the address of the first copied file. A row of the tape list that is the copied tape loads the favorite's
    own tape, built from the card. No release line.
75. R19, R34 (T11 engineer decision). A removed show that is still loaded keeps its card copy on a speaker switch. A refused
    switch logs the old output's source. No release line.
76. R33 (T11 engineer decision). The log line gives only the last part of an identifier, as a local tape's is a path.
    No release line.
77. R40 (T12 engineer decision). The documented list and clear commands do nothing without `index.json`, so a lost list cannot
    mark every copy for deletion. The test runs only the listing command. No release line.
78. R21 (code-1.1). When a show has no set data and its cached page cannot be read, a save takes the venue from the record's
    `place`, with no request. No release line.
