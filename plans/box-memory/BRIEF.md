# Brief: box-memory

size: small
build-type: feature
prompt-token-budget: 60M

A small build between builds 5 and 6 of the graphics overhaul. The new look must fit on the gift box, which has
1 GB, and two small faults in starting a show are fixed on the way. Checked on 2026-12-25 against 9716f03
(pull request 26 merged).

**One build, no split, no open questions.** Everything below is settled. Plan it, stop once with the approval card,
and write no memo: where two ways are open, take the one that changes less of today's code, and list it on the card
as a default.

## How it runs

After the approval the build runs to its end without questions. When Close says ready, the owner merges it into
`main` with a merge commit. `stable` does not move: it waits for the checks of this build and of `paper-release`.

- **Checks at the box come after the merge.** No `owner-step:` lines anywhere. The spec carries these two lines,
  each at the very start of its line:

after-merge: H1
after-merge: H2

- **No ssh, no deploy, no push to `stable`** in the build.
- **Files are changed with Edit and Write only,** never by a script, `sed` or a heredoc, by any agent, also outside
  the repo.
- **Tests run as a command of their own,** in the foreground, under 9 minutes each. Split what is longer.
- **Each finished step is committed on the build branch,** without pushing, and always before a stop.
- **Reuse the two checks of build 5** (`suite.py`, V1 and V2 in `plans/paper-release/validation/`): copy them to this
  plan's folder and change names, requirement numbers, base count and the lists of what may change. They find their
  starting point from git; put no commit id of this build in them. The base count is measured at the base (9,998
  expected).
- **Before the final validation** run these two commands once and fix what fails:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

## At a fork, don't ask

| If this happens | Do this |
| --- | --- |
| An older test fails | See if it fails at the merge base too. If yes: leave it, REPORT.md. If no: change the new code, not the test. |
| An older test holds that sound after "This show didn't load" leaves the message up, or that a speaker change while a show loads sends the earlier show's place | Change that test, and only that part of it. List each one in REPORT.md. |
| A test passes alone and fails with others | Find what leaks. If the new tests leak, clean up there. If an older file leaks, protect the new test from it. |
| A test with real time fails on a loaded Mac | Run that file again alone, up to 3 times. Then make the new test use the fake clock. Loosen no older limit. |
| A fact or line number here is wrong | Use what the code says, correct it in the spec, go on. |
| A path outside the release list seems needed | Do without it and note it in REPORT.md. |
| A scripted edit is denied | Make it once with Edit or Write. |
| Any other call is denied | Do not repeat it and do not work round it. If the build can be finished without it, leave it out and say so in REPORT.md. |
| A review finds something minor | Fix it if it is quick and inside the spec, else REPORT.md. |
| Something else is open | The choice that leaves both looks and the controls as they are. Note it in AMENDMENTS.md. |

**Only these stop the build:** a requirement still fails after three honest tries; a denied call without which the
build cannot be finished; the token budget is reached; files of the owner would be lost. Commit first, then say in
one paragraph what is missing.

## Why

In a night of tour mode with the art on, the app on unit 1 went from 355 to 636 MB and the whole box used 741 MB. A
1 GB box would have about 165 MB left; `paper-release` asks for 200. A map of the app's memory showed some 350 MB
in about 15 pools of the C library, one for each few threads, which are given back late or never.

With `MALLOC_ARENA_MAX=2` in the environment the same mode was at 443, 460 and 471 MB after 1.2, 2.2 and 3.2 hours, where
the night without it was at about 485, 523 and 537 MB. The pictures stayed at 29 a second or more. The art then stopped,
so the later hours, flat at 473 MB, prove nothing. H2 is the proof; this build makes the two changes that can be made.

The two faults: on 2026-12-25 the gift box played a show while the screen went on saying that it could not play. And
`paper-release` showed on simulated players that a speaker change during a load starts the new show at the old
show's place.

## Facts about the repo (read 2026-12-25 at 9716f03)

A line number that has moved is a fact to correct, not a stop.

- **The start:** `ExecStart` runs the console script `timemachine`, which imports `timemachine/main.py`. That imports
  `config` and `GD` at its top (:20), and with them mpv. `ui/app.main` (:1446) comes later and draws a trial picture
  before the panel starts. The service file is written by the installer, which the owner cannot run again on the gift
  box. A menu update brings only new code.
- **mpv** is set up in `GD.GDPlayer.__init__` (:130): `audio-buffer` 10, `cache` yes. No size is set for its stream
  cache, so mpv's own defaults count.
- **A load given up:** `Controller.step` calls `_cant_play` (states.py :940) after `NO_AUDIO` (60 s). `loading` stays,
  because Select tries the same show again (`_retry`, :965). If its sound comes after that, `on_playing` (:424) accepts it, clears
  `loading` and sets the show, but takes the screen only when `_arriving()` (:1506) is true, and "cantplay" is not in it.
  The message stays, and Select does nothing because `loading` is None.
- **A speaker change:** `_speaker_switch` (states.py :2169) emits `track`, `_pos` and `play_state` of the show on the screen.
  While another show is loading those are the earlier show's. `App._do_switch` moves `self._tape`, which by then is the new
  show, and puts it at that place with that play state (`_restore`, :1026). All player calls run in one queue.
- `REPORT.md` of `paper-release`, "Open findings", describes how the second fault was reproduced.

## Rulings (settled; not memo choices)

1. **GZ-D-069. The pools are limited to two.** The first thing `timemachine/main.py` does, before any other import of the
   package or of a library, is a call of `mallopt(M_ARENA_MAX, 2)` through `ctypes` (`M_ARENA_MAX` is -8). It lives in a
   small module of its own that imports only the standard library. An environment that already sets
   `MALLOC_ARENA_MAX` wins, and nothing is called. Where the call is missing (macOS) or says no, the program goes on. One line in the log
   says what was done, once logging is set up. The service file and the installer stay as they are. It holds for every UI.
2. **GZ-D-070. Late sound clears the message.** When the sound of the show that was given up arrives while "This show
   didn't load" is on the screen, the box goes to Playing in the same way as from the flight, in both looks. A show that was
   cancelled or replaced in the meantime still changes nothing. Select, Stop and Month on the message do what they do today.
   A quiet load of tour mode that was given up stays given up. A show that tour mode started from Playing or the art gets the
   same way out of the message, and at its end the tour goes on: today it ends there, as "cantplay" is no state it goes on from.
3. **GZ-D-071. A speaker change during a load belongs to the new show.** If the show in the player is not the one whose
   place was sent, it starts on the new speaker at its first song, 0:00, playing. If the new show has not reached the player
   (its load failed or was cancelled), the earlier show moves with its own place and play state, as today. The screen shows a
   show as playing only once it has sound, on the new speaker as on the old one, and the limit of 60 s goes on counting from
   the start of the load.
4. **GZ-D-072. mpv's stream cache has a limit on the jack:** `demuxer-max-bytes` 64 MiB and `demuxer-max-back-bytes` 16 MiB. mpv's
   own limits are 150 and 50 MiB, so one long song could take 200 MB, a fifth of the gift box. The values are set once on the
   jack's player when `timemachine/ui/` makes it (`default_player`, app.py :1340, and `_make_jack`), before its first file.
   `GD.py` is not changed. If mpv refuses a value, one log line, and the player works as before. Nothing else of mpv changes.

For D numbers, `grep` for the highest in `docs/` and `plans/` and go on from there. No other behaviour changes.

## Owner setup before the build

None. Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/main.py
release: timemachine/memory.py
release: timemachine/ui/
release: docs/
release: agents/
release: test/
Ungated: none
test-file: test/test_box_memory.py

- `ui/papermoon/`, `updater.py`, the service files, the installer: not touched.

## Validation

- `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge checks:** H1, H2, as `after-merge:` lines in the spec (see "How it runs").
- `test/test_box_memory.py` takes at most 60 s.
- **Agent-run:** pytest over `test/`, read from JUnit XML; it passes only if `test/test_box_memory.py` ran and nothing
  failed (planted pass). No network, fake clock, `HOME` in a folder of its own. At least:
  - the limit: called once, with -8 and 2, before `config`, `GD`, numpy or mpv is imported (shown in a fresh process); not
    called when the environment sets it; a library without `mallopt`, one that returns 0 and one that raises all start;
  - late sound 1 s and 60 s after the message, in both looks, for a chosen show, a random one, one of the tape list and a favorite:
    Playing is on the screen and every control works; the same after Stop, after a retry and after another show was
    chosen: the old sound changes nothing; in tour mode the show plays to its end and the next one follows;
  - the cache limits: set once on the jack, before a file is loaded, also when the jack is made by a speaker change; never on a
    room; a player that refuses them still plays;
  - a speaker change while show B loads and A was playing, or was paused, or there was no A; to a room and to the jack; with B
    arriving before the change, after it, and never; a change that fails.
- **Owner-run (human) checks, after the merge,** on unit 1 (Wi-Fi "This One", Sonos room "Office"). Log in with
  `caffeinate -i ssh drayensor@tm1.local`. The gift box is `tm2.local` and is never used for checks; write no IP address
  and no older name in any command. Deploy:
  `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync && ~/tm-env/bin/python tools/ui_look.py paper`
  Use Settings > Restart, never pull the power.

  | Check | sudo over SSH | At the box | Sound | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | jack and Sonos | no | no |
  | H2 | yes | yes | jack | no | no |

  - **H1 (speaker, 3 minutes):** play a show for a minute, choose another one, and change the speaker to the Office while it
    is still loading. Then the same back to This box. Pass: the new show starts at its first song each time, and the
    screen shows that show.
  - **H2 (memory of the gift box, a night):** this is H2 of `paper-release`, run once for both builds, with its commands
    from `plans/paper-release/REPORT.md`. Pass: no restart of the app, 200 MB or more available all night, 29 a second or more.

## Brief's list (answer each in REPORT.md, in this order)

1. Where in the start the limit is set, and what has been imported by then.
2. What the log says in each case.
3. What the screen does when sound comes late, step by step, in both looks.
4. What happens to the show, the place and the screen for each speaker change in the tests.
5. The commands for H1 and H2.
6. Every older test that changed, with the old and the new claim, and every fork taken.
