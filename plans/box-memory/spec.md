---
brief: plans/box-memory/BRIEF.md
briefSha256: 3a5a6cda7c529f5a39e333e97fcc249cbf60f0c79885448547876629bc44c3c6
validationSha256: bd7d24c3521f42809b191b9f1c1efcc95e58fbf0fcde290da14c8551c4386d55
---
# Spec: box-memory
size: small
build-type: feature
release: timemachine/main.py
release: timemachine/memory.py
release: timemachine/ui/
release: docs/
release: agents/
release: test/
Ungated: none
test-file: test/test_box_memory.py
Close limit: expected to exceed; Close cites the validator's run (R5).
after-merge: H1
after-merge: H2
## Requirements (rulings GZ-D-069 to 072 of the brief; tests of R1 to R13 are `test_r<n>_...` in `test/test_box_memory.py`)
- **R1** `main.py`'s first statement after its docstring brings in `timemachine/memory.py` (standard library only) and calls `limit_pools()`: `mallopt(-8, 2)` through `ctypes`, exactly once, before `config`, `GD`, numpy or mpv is in `sys.modules`. Shown in a fresh process.
- **R2** With `MALLOC_ARENA_MAX` set in the environment nothing is called. An empty value counts as not set (D1).
- **R3** A library without `mallopt`, one that returns 0 and one that raises: the program goes on. In every case of R1 to R3 one INFO line `memory pools: <text>` after logging is set up; `<text>` is `limited to 2`, `left as the environment sets them`, `not limited: no mallopt here`, `not limited: refused` or `not limited: <exception type>`.
- **R4** Sound 1 s and 60 s after "This show didn't load" / "COULDN'T PLAY": the box goes to Playing as from the flight, message gone, every control of Playing works. Both looks; a chosen show, a random one, one of the tape list, a favorite.
- **R5** After Stop, Month, a retry or another choice, the sound of the replaced play changes nothing, also when its report was already waiting; the retry's own sound brings Playing. Until sound comes, Select, Stop and Month on the message do what they do today.
- **R6** Tour mode: a quiet load that was given up stays given up. A show that tour mode started from Playing or the art gets R4's way out, plays to its end, and the next show follows.
- **R7** The jack's player gets `demuxer-max-bytes` 67108864 and `demuxer-max-back-bytes` 16777216, each once, before its first file, for the default player and for one made by a speaker change. A room never gets them.
- **R8** If the player refuses a value: one warning per refused value, the other is still tried, and the show plays.
- **R9** Speaker change while show B loads, B in the player: B starts on the new speaker at track 1, 0:00, playing, whatever A was (playing, paused, none); A's place is never sent. To a room and to the jack; B's sound before the change, after it, and never.
- **R10** B never reached the player (load failed or cancelled): A moves with its own track, place and play state, as today; with no A nothing plays.
- **R11** The screen shows B as playing only once B has sound on the new speaker, then with B's titles, track 1 and the new room. The 60 s count on from the start of the load. No play or switch stays counted as under way after its sound or its replacement.
- **R12** A change that fails with B in the player: "Couldn't switch" as today, nothing saved, B starts again at track 1, 0:00 on the old speaker, and R11 holds there. With B not in the player: A plays on, as today.
- **R13** The docs under Modified say what R1 to R12 do and name GZ-D-069 to GZ-D-072; no doc names the environment variable (D7).
- **R14** (V2) Only the files below change. **R15** (V1) The whole suite passes offline with at least the 9998 older tests; the new file takes at most 60 s, with no network, a fake clock and its own `HOME`.
## Delta
- **Added:** `timemachine/memory.py`: `limit_pools() -> str`, never raises. `test/test_box_memory.py`.
- **Modified `timemachine/main.py`:** R1 above `import logging`; the log line right after `logger` is made (:44).
- **Modified `timemachine/ui/states.py`:** `_arriving` (:1506) also true in "cantplay". `Tape` gets `load: int = 0`, out of comparisons, the number of the play that made it; put it before `savable` (:110), as older tests hold the last three fields.
- **Modified `timemachine/ui/app.py`:** `limit_stream(player)`, called by `wire_player` (:131) when not a room and before a file. `_dispatch` (:485): each "play" takes a new number, so it replaces all earlier ones. `_receive`: a "playing" with an older number than `_cancelled` is dropped. `_load_show` (:758) notes the number of the show now in the player. `_dispatch` of "switch" notes the number of the controller's show on the side; the queued command keeps its form, as older tests hold it. `_do_switch` (:944): the two numbers differ = R9, equal = as today. `execute` (:725) keeps a wanted late load open over a switch, `_do_switch` reports or keeps it after "switched"; "switched" then carries no titles or track. A load that finds a switch waiting stays late and leaves its report to that switch. `_restore` (:1026) says whether sound started, and does no seek at 0:00 in a room.
- **Modified docs:** `docs/ARCHITECTURE.md` (start :22, tests :288, the jack :178, a slow show :228), `docs/CODEMAP.md` (both lists), `docs/UI.md` (Travel and message, decisions :1379, Speaker :1443), `agents/IMPLEMENTATION.md` (state :20, one entry). New D numbers start at D-654.
- **Modified `test/test_paper_release.py`,** these three only: `test_r9_a_chosen_show_has_60_s_and_sound_after_the_message_still_plays` (:651) and `test_r9_through_the_app_sound_that_is_59_or_61_s_late_still_plays` (:687): sound at 61 s leaves "cantplay" up -> it gives "playing" with the message gone. `test_r19_no_file_of_the_program_the_services_or_the_docs_names_the_malloc_setting` (:1887): no file names it -> only `timemachine/memory.py` does.
- **Removed:** nothing.
## Out of scope (absent from the diff)
`GD.py`, `sonos.py`, `updater.py`, `ui/papermoon/`, `tools/`, service files, installer, `test/reference/`; `NO_AUDIO` and every other named number; every text on the screen; any other mpv option.
## Decisions beyond the brief (defaults; recommended as they stand)
- **D1** An empty `MALLOC_ARENA_MAX` counts as not set: the C library reads it so too.
- **D2** A retry replaces its first try: the first try's sound no longer shows as Playing. Else a retry could show Playing while its own load is silent.
- **D3** B cancelled after it reached the player: B, not A, is what the player holds, so it moves silent at 0:00.
- **D4** As today, no load is given up while a menu, "Changing speaker" or a notice is up; it is given up at the first step on the Dial after 60 s.
- **D5** A failed change starts B again at 0:00: the old player was stopped for the change, and B's place was at most seconds.
- **D6** Owner on the Dial when late sound comes: the Dial stays and goes back to Playing after its 30 s, as today.
- **D7** Docs say "the C library's memory pools", so the older test above stays strict for docs.
## Tasks (engineer, in this order; commit after each)
- **T1** `memory.py`, `main.py`; tests R1 to R3; the `test_r19` claim. **T2** `limit_stream`; tests R7, R8.
- **T3** Late sound: `_arriving`, play numbers, the drop in `_receive`; tests R4 to R6; the two `test_r9` claims. **T4** Speaker change; tests R9 to R12, with `sonos` and jack fakes of the older files.
- **T5** Docs and test R13. **T6** The two full test commands of the brief, then `REPORT.md` with its six answers.
