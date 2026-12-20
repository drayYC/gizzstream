# Approval card: artists
1. Changes:
   - One list, `timemachine/metadata/artists.json`, feeds the Artist menu, ALL BANDS, names, years and the 1960 start year, in place of card folders.
   - Allman Brothers Band, Jerry Garcia Band, Osees and Gov't Mule are found by performer; only wanted recordings are stored, tagged with the artist's id.
   - Dial year bars: 45% color, 15 px at most (20 today), a year without shows 1 px (2 today), chosen year amber with a triangle. Footer years grow only to a year with a recording on the box, never to an empty one.
   - `tools/artists.py` (`check`, `list`) writes nothing. Docs say how to add an artist. Nine existing footer tests get new values. Jerry Garcia Band gets its set breaks and venues from the file already in the repo.
2. Release: timemachine/Archivary.py, timemachine/artists.py (not in the brief: the Mac tool cannot load config.py), timemachine/metadata/artists.json, timemachine/ui/, timemachine/config.py (unchanged), tools/artists.py, setup.py, README.md, docs/, agents/IMPLEMENTATION.md, test/
   size-ok: plans/artists/validation/v1-planted-pass.xml
   ungated: none
3. Validation: V1 full suite offline; V2 only the nine year-bar pictures change; H1-H4 on unit 1.
   VALIDATION dry-run artists
   verdict: CLEAN
   run: 20261220T052056Z-dry-390204 ended 2026-12-20T05:30:38.424Z
   pin: 13cb9b6da1ea81f2a1a2ab9518a0e8bd18065f246687083bc65b6d87abd20a50
   code: head 7a55bf8fa62e clean false
   counts: AS-EXPECTED 2, HUMAN 4
   planted passes: 2 (1 synthetic)
   dry run: run by the session
   Close limit: expected to exceed; Close cites the validator's run (R5).
   Without a covering run, Close parks before it commits and starts no run.
4. Memo: 1a Jerry Garcia Band is searched as "Jerry Garcia" with `jgb` in the recording's name; 2a `null` last year means still playing; 3a its set breaks match; 4a Osees skips four non-concerts, 18 kept.
5. Open items:
   - A box on ALL BANDS gets the new artists only after ALL BANDS is picked again. A list cut off mid-download whose entry is later narrowed can fail its refresh at each start; the old list still loads. Moving its folder away cures it (in the docs).
6. spec sha256: 7fb12fc8dd1b6ea4236c501e7dddc6e36ce55321cee1104cf1fe063b95430d0b (379 lines)
   tokens: 23537007 prompt tokens so far (planning); budget 120000000 (20%)
7. approve artists 7fb12fc8
Send these, one message each, waiting for each reply:
1. approve artists 7fb12fc8
2. /clear
3. build artists
