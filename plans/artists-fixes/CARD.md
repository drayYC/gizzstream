- Year knob steps over show-years only; with one band, footer, name and dots stay that band's on an empty date.
- Venue line from the archive.org title when a date has no venue (`fields-v3`: id folders refresh once).
- MP3-only tapes play (FLAC/Shorten unchanged); speaker switch keeps the k-th repeated title (`map_track`); Couldn't play: Stop → Dial on the failed date, Month → menu.
- Collecting: no crossfade, record keeps turning, count climbs per 1,000-record page, 7-record window from 9 bands.
release: timemachine/ui/, timemachine/Archivary.py, timemachine/showdata.py, timemachine/artists.py, tools/artists.py, docs/, agents/IMPLEMENTATION.md, test/
ungated: none
Validation: 2 agent checks (V1 suite, V2 pictures), 5 human checks H1-H5 on unit 1. dry run: run by the session
    VALIDATION dry-run artists-fixes
    verdict: CLEAN
    run: 20261220T212524Z-dry-5cddb6 ended 2026-12-20T21:36:13.315Z
    pin: 9860863b41c7a5e3eba433c5cadf43bbc95df66c57654a34abd3b2c05fce3bc3
    code: head 07a810b0a045 clean false
    counts: AS-EXPECTED 2, HUMAN 5
    not passing: [HUMAN] H1 H1 (Year knob)
    not passing: [HUMAN] H2 H2 (venues)
    not passing: [HUMAN] H3 H3 (MP3-only tape)
    not passing: [HUMAN] H4 H4 (Couldn't play)
    not passing: [HUMAN] H5 H5 (Collecting)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: 1a 1,000-record pages for the waiting load · 2a window from 9 bands · 3a `+N` on the "First time only" line · 4a name and dots too
Open: spec 2.1 line refs one off (:137-140) · `_get_piece` needs no `on_page` · x/N total when a band never reports (Phish missing, local)
Route-backs, defaults stand: D-641 year clamp · D-642 title venue scope · D-643 MP3 admission · D-644 Collecting · D-645 Stop/Month · D-646 map_track
spec sha256 cce84a51d9bd0d0cedf8fa8accef184431b812eff3c24720102d5b82aeb3e6b3 399L
tokens: 36424783 prompt tokens so far (planning); budget 120000000 (30%)
approve artists-fixes cce84a51
Send these, one message each, waiting for each reply:
1. approve artists-fixes cce84a51
2. /clear
3. build artists-fixes
