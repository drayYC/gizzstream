- Memory: the program limits the C library's pools to two before anything else loads, and says in the log what it did. The jack's stream cache is limited to 64 MiB ahead and 16 MiB behind.
- Late sound: when the show that "didn't load" makes sound after all, the message goes and Playing comes, in both looks. In tour mode the tour then goes on.
- Speaker change during a load: the new show starts on the new speaker at its first song, 0:00, playing. The earlier show's place is never used for it.
- Three older tests in `test/test_paper_release.py` change. Two are the kind your fork table allows (sound after the message). The third is not on it: it says that no file names the malloc setting, and ruling 1 makes `memory.py` name it.
release: timemachine/main.py, timemachine/memory.py, timemachine/ui/, docs/, agents/, test/
ungated: none
Validation: 2 agent checks (V1 whole suite, V2 allowed files only), 2 human checks H1 and H2 on unit 1 after the merge. dry run: run by the session
    VALIDATION dry-run box-memory
    verdict: CLEAN
    run: 20261226T060421Z-dry-f1e6bf ended 2026-12-26T06:15:30.777Z
    pin: bd7d24c3521f42809b191b9f1c1efcc95e58fbf0fcde290da14c8551c4386d55
    code: head 9716f03e965c clean false
    counts: AS-EXPECTED 2, HUMAN 2
    not passing: [HUMAN] H1 H1 (speaker)
    not passing: [HUMAN] H2 H2 (memory of the gift box, a night)
    planted passes: 2 (0 synthetic)
Close limit: expected to exceed; Close cites the validator's run (R5). Without a covering run, Close parks before it commits and starts no run.
Memo: none, as the brief asks. Defaults: D1 an empty `MALLOC_ARENA_MAX` counts as not set · D2 after a retry, only the retry's own sound counts · D3 a new show cancelled after it reached the player moves silent, at 0:00
Defaults, continued: D4 as today, nothing is given up at 60 s while a menu or notice is up · D5 if the speaker change fails, the new show starts again at 0:00 on the old speaker · D6 if you are on the Dial when late sound comes, the Dial stays up to 30 s, as today · D7 the docs do not name the setting
Open: (1) real mpv, Sonos and the Pi are proven only by H1 and H2; the tests use fakes · (2) H1 of `paper-release` needs a box that still has the older version, so do it before you deploy this build
spec sha256 411bf709565cd9d48a772717183541420180bb36fd3d46fdb2256aafc5c44159 56L
tokens: 7120939 prompt tokens so far (planning); budget 60000000 (12%)
approve box-memory 411bf709
Send these, one message each, waiting for each reply:
1. approve box-memory 411bf709
2. /clear
3. build box-memory
