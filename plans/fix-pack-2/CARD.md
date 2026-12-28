- Your three points (A = the show on the screen, B = the one chosen next): after the cancel of a B that may have reached the player, Play/Pause loads A again through Travel, and skips and seeks send nothing until a show plays. Favorites and This day follow the same rule as the Dial. A loaded again is the same tape, by its row or its band.
- Speaker change: to the jack, no "offline" before the first sound, for 60 s at most. The FLAC badge follows the speaker.
- Choosing A again while B loads loads A from its first song and drops B; the 60 s limit also runs on Playing, Paused and the art. Stop on the Dial cancels B; Play/Pause does nothing while B may be on its way. No command shows a late load as playing before it has sound.
- A show that ends by itself (tour mode off) is marked ended on every screen, and one Play starts it again.
- Four older tests change, the four your brief names. Code changes only in `app.py` and `states.py`.
release: timemachine/ui/, docs/, agents/, test/
ungated: none
Validation: 2 agent checks (V1 whole suite, V2 allowed files only), 1 human check H1 on unit 1 after the merge. dry run: run by the session
    VALIDATION dry-run fix-pack-2
    verdict: CLEAN
    run: 20261228T210933Z-dry-f77d5c ended 2026-12-28T21:21:20.725Z
    pin: c6d9807a77967a74078625413bccd1efdd883d6fa8770ef69dccef180976bd20
    code: head 4cac4de1abdf clean false
    counts: AS-EXPECTED 2, HUMAN 1
    not passing: [HUMAN] H1 H1 (speaker)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: none, as the brief asks. D5, D8 and D9 are yours now; D1 to D4, D6, D7, D10 and D11 stay as on the first card.
chosen without you: 13
New: D12 B replaced by a third show or tried again, and that load fails: Play loads A too · D13 the same after a load of tour mode that is given up · D14 a B that failed on the jack, or in a room whose queue was already touched, counts as having reached the player · D15 A's row is gone: the saved tape of its band, else the band's best · D16 the row counts by its number, so a refresh of the show lists in between can make it another tape
Open: (1) my reading of point 3: Select on an A that was only stopped or is over, with nothing cancelled, still loads the date's best tape, as today · (2) real mpv, Sonos and the Pi are proven only by H1, and H1 does not press Play after its Stop; the tests use fakes
spec sha256 845f20b3b9f365075d0df628968d19612c58c9891c85d6ea8b509fbfd0f53cc0 60L
tokens: 9059768 prompt tokens so far (planning); budget 60000000 (15%)
approve fix-pack-2 845f20b3
Send these, one message each, waiting for each reply:
1. approve fix-pack-2 845f20b3
2. /clear
3. build fix-pack-2
