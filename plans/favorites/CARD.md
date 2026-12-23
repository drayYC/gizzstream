- New screen only: hold YEAR on the Dial, Playing or Paused to save a show; a heart by the band name; hold again to remove it (CANCEL first). Menu > Favorites lists every band's favorites, with RANDOM FAVORITE; they play without changing the Artist or restarting.
- A background copy to `~/.gizzstream/favorites/`, one file per track, 2 GB kept free; it goes on after a restart. A stream-only show copies another tape of it.
- The jack plays the saved files. Sonos streams as today, and gets them from a small read-only server on the box when archive.org does not answer. Missing track titles are fixed too.
release: timemachine/ui/, timemachine/favorites.py, timemachine/Archivary.py, timemachine/GD.py, timemachine/sonos.py, docs/, agents/IMPLEMENTATION.md, test/
ungated: none
Validation: 2 agent checks (V1 suite, V2 pictures), 5 human checks H1-H5 on unit 1. dry run: run by the session
    VALIDATION dry-run favorites
    verdict: CLEAN
    run: 20261223T063155Z-dry-319d33 ended 2026-12-23T06:40:59.916Z
    pin: 05e2b3a54dc35a8ff0fdf194ce2d7ad4827b7a09691020606b1610c3d21f82cf
    code: head fc826bd818b0 clean false
    counts: AS-EXPECTED 2, HUMAN 5
    not passing: [HUMAN] H1 H1 (save and copy)
    not passing: [HUMAN] H2 H2 (offline on the jack)
    not passing: [HUMAN] H3 H3 (offline on Sonos)
    not passing: [HUMAN] H4 H4 (another band)
    not passing: [HUMAN] H5 H5 (remove)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: 1b MP3 first, Ogg for a track with no MP3 · 2a no Plex/Local favorites · 3a remove question as drafted · 4a a refused track leaves `Saving 96%`, retried at next start
Open: spec-3.1, R34 wording only: when a room refuses a switch, the old output resumes, not always the jack; built that way
B1 TAPES row for a favorite of another band: stays, muted, `Not for this favorite` · B2 card can't be written: 2 s notice `Couldn't add it`, nothing saved · B3 the YEAR hold also works on Stopped and End of show · B4 a status that doesn't fit is drawn one size smaller · B5 after a restart the Dial opens on that date with the chosen band's show · B6 copies the list no longer names are kept until you clear them, never deleted by the box
B7 archive.org down, stream-only tape loaded, speaker switched: no sound; press Stop and pick the favorite again to hear the copied tape
spec sha256 6f29fe5c3ea569260388fbceccb4352a0d50a8f16da80ac803214f3e8576fd68 400L
tokens: 23629749 prompt tokens so far (planning); budget 120000000 (20%)
approve favorites 6f29fe5c
Send these, one message each, waiting for each reply:
1. approve favorites 6f29fe5c
2. /clear
3. build favorites
