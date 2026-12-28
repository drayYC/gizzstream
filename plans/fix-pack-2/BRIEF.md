# Brief: fix-pack-2

size: small
build-type: feature
prompt-token-budget: 60M

Six small faults in how the box shows what it plays. Checked on 2026-12-28 against 4cac4de (pull request 27 merged).
All six were reproduced there with the simulated players of `test/`.

**One build, no split, no open questions.** Everything below is settled. Plan it, stop once with the approval card,
and write no memo: where two ways are open, take the one that changes less of today's code, and list it on the card
as a default.

## How it runs

After the approval the build runs to its end without questions. When Close says ready, the owner merges it into
`main` with a merge commit. (The release of 2026-12-28 is out: `stable` = `main` = 4cac4de.)

- **Checks at the box come after the merge.** No `owner-step:` lines anywhere. The spec carries this line, at the very
  start of its line:

after-merge: H1

- **No ssh, no deploy, no push to `stable`** in the build.
- **Files are changed with Edit and Write only,** never by a script, `sed` or a heredoc, by any agent, also outside
  the repo.
- **Tests run as a command of their own,** in the foreground, under 9 minutes each. Split what is longer.
- **Each finished step is committed on the build branch,** without pushing, and always before a stop.
- **Reuse the two checks of the last build** (`suite.py`, V1 and V2 in `plans/box-memory/validation/`): copy them to this
  plan's folder and change names, requirement numbers, base count and the lists of what may change. They find their
  starting point from git; put no commit id of this build in them. The base count is measured at the base.
- **Before the final validation** run these two commands once and fix what fails:
  1. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test -q -p no:cacheprovider --ignore=test/test_ui_polish.py`
  2. `export HOME="$(mktemp -d)" PYTHONDONTWRITEBYTECODE=1 P=/Users/drayensor/.venvs/gizzstream/bin/python; $P -m pytest test/test_ui_polish.py -q -p no:cacheprovider`

## At a fork, don't ask

| If this happens | Do this |
| --- | --- |
| One of the four older tests under "Older tests that change" fails | Change that test, and only the part named there. List it in REPORT.md. |
| Another older test fails | See if it fails at the merge base too. If yes: leave it, REPORT.md. If no: change the new code, not the test. |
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

## Why, and what was seen

A is the show that plays, B the one chosen next, which has no sound yet.

1. **False "offline" after a speaker change.** Room to This box: the jack needs a while for its first sound. `_restore`
   (app.py :1101) waits 10 s for it, then the switch ends. From there `_idle` (:1236) posts a position that stands still, and
   after `STALL` (3 s, states.py :33) the screen says offline until the sound comes. Seen on unit 1 on Dec 26 for some 20 s.
   An ordinary load does not have this: while it is late, `_idle` posts no position.
2. **A load that nothing ends.** While B loads, turn a knob to the Dial, go back to A's date and press Select. The box shows
   A as playing (`_dial_select`, states.py :805), but the player already has B. The 60 s limit (:658) runs on Travel and the Dial only,
   so B stays "loading" without end and skips are held back. **Two presses are enough: neither the speaker change nor the
   Pause that `plans/box-memory/REPORT.md` (code-2.1) names is needed.** The tape list (:1160) and the list of bands (:1203) have the
   same way in.
3. **Stop or Pause on the Dial while B loads** shows B as playing, in silence, and after a while "offline" (`execute`, app.py :754,
   settles the late load as a play; code-1.2). With no A, Stop there does nothing at all, and B goes on loading.
4. **After that Stop, a change of speaker starts B** on the new speaker. `_do_switch` (:988) gives a show that was not
   cancelled the play state "play".
5. **The FLAC badge stays that of the old speaker** after every speaker change, not only in the rare case of code-1.1:
   jack to a FLAC room shows none, room to jack keeps it. "switched" carries titles, track and "saved", not the badge.
6. **A show that ends by itself under Tapes still counts as playing** with tour mode off. So it does under the Dial, the
   list of bands, most notices and sleep: `on_ended` (states.py :506) marks it only on Playing, Paused, the art and in the menus. From
   the Dial the box then goes back to a "playing" show that is over, and Play has to be pressed twice.

## Rulings (settled; not memo choices)

1. **GZ-D-073. After a speaker change the jack counts as loading until its first sound.** While a show that should play has had
   no sound on the jack since the change, no stall is judged, for 60 s at most. After that, or after the first sound, the 3 s
   count as today. A real loss of the network during play still says offline. A skip or seek is judged as today.
2. **GZ-D-074. Choosing A again while B loads loads A again.** From the Dial, the tape list and the list of bands. A goes through
   Travel and starts at its first song; B is dropped. If B failed before it reached the player, A is still there and
   plays on, and B is dropped. As a net, the 60 s limit also runs on Playing, Paused and the art.
3. **GZ-D-075. Stop on the Dial while B loads cancels B,** as Stop in Travel does. The box is silent and A, if there is one, is
   stopped. If B never reached the player, A is stopped too, as Stop says. **Play/Pause does nothing while a load may be on
   its way to the player,** also a load of tour mode. And in general no command shows a late load as playing before it has sound,
   with or without a speaker change.
4. **GZ-D-076. What was stopped stays stopped.** A speaker change after that Stop moves the show silent. With ruling 3 this
   needs no code of its own; a test holds it.
5. **GZ-D-077. The FLAC badge follows the speaker** after every change that succeeds. After one that fails it stays.
   It is read by the thread that owns the player, not by the screen's.
6. **GZ-D-078. A show that ends by itself is marked ended on every screen,** tour mode off, jack and Sonos, both looks. The
   screen stays the one it is. The Dial loses its "now playing" and one press of Play starts the show again; the tape list
   loses its playing mark; after a notice, sleep or a list, Playing comes back as the end of the show. This replaces RB3 of
   `plans/show-end/`. A quiet load of tour mode is not touched.

For D numbers, `grep` for the highest in `docs/` and `plans/` and go on from there. No other behaviour changes.

## Older tests that change (found by trying the fixes on a throwaway copy)

| Test | Today it holds | Then |
| --- | --- | --- |
| `test_paper_release.py`: `test_r10_select_on_the_show_playing_leaves_the_load_with_no_limit_until_the_dial` | Select on A shows A as playing, B loads without a limit | Travel to A, B dropped, 60 s run (ruling 2) |
| `test_box_memory.py`: `test_r11_stop_or_pause_after_a_speaker_change_never_shows_a_silent_show_as_playing` | Stop and Pause are sent, B goes on loading | Stop cancels B; Play/Pause sends nothing (ruling 3) |
| `test_show_end.py`: `test_a_failing_command_after_a_late_load_still_counts_once` | a Pause settles the late load | it stays late and is counted once when it ends (ruling 3) |
| `test_show_end.py`: `test_the_end_under_the_dial_with_tour_off_is_not_marked_and_play_twice_restarts_the_show` | not marked, Play twice | marked, Play once (ruling 6) |

With the fixes in, these were the only new failures among 10,101 tests (without `test_ui_polish.py`, which was not run,
and `test_archivary.py`).

## Owner setup before the build

None. Quit Docker and other heavy apps before validation.

## Work (paths the build may touch)

release: timemachine/ui/
release: docs/
release: agents/
release: test/
Ungated: none
test-file: test/test_fix_pack_2.py

- `ui/papermoon/`, `GD.py`, `sonos.py`, `updater.py`, the service files, the installer: not touched.
- `docs/UI.md`: the lines on OFFLINE (:945), Travel (:898), the Dial during a load (:920) and the end of a show follow the rulings.

## Validation

- `Close limit: expected to exceed; Close cites the validator's run (R5).`
- **After-merge check:** H1, as an `after-merge:` line in the spec.
- `test/test_fix_pack_2.py` takes at most 60 s. `Move` and `Late` in `test/test_box_memory.py` and `Rig` in `test/test_show_end.py`
  reach every case below.
- **Agent-run:** pytest over `test/`, read from JUnit XML; it passes only if the new file ran and nothing failed (planted
  pass). No network, fake clock, `HOME` in a folder of its own. At least:
  - ruling 1: sound 0, 5, 20 and 61 s after a change to the jack, A playing or paused; a stall later in the show still says
    offline; a Pause, a skip and a second change during the wait;
  - ruling 2: from the Dial, the tape list and the list of bands; with and without a speaker change; B silent, B with
    sound in that moment, B failed; skips work afterwards;
  - ruling 3 and 4: Stop, Play/Pause and Play twice on the Dial, with A playing, paused and absent, with and without a
    speaker change, in tour mode too; each play is counted once; then a speaker change to a room and to the jack stays silent;
  - ruling 5: jack to a FLAC room and to an MP3 room, room to jack, room to room, a change that fails;
  - ruling 6: every screen, jack and Sonos, both looks, tour off; with tour on nothing changes.
- **Owner-run (human) check, after the merge,** on unit 1 (Wi-Fi "This One", Sonos room "Office"), about 5 minutes. Log in with
  `ssh tm1`. The gift box is `tm2` and is never used for checks. Deploy:
  `[ "$(hostname)" = tm1 ] && cd ~/gizzstream && git fetch origin && git checkout --detach origin/main && ~/tm-env/bin/pip install -e . -q && ~/tm-env/bin/python -c 'import json,os;p=os.path.expanduser("~/.timemachine_options.txt");d=json.load(open(p));d["UPDATE_BRANCH"]="main";json.dump(d,open(p,"w"),indent=1)' && sync`
  Then Settings > Restart, never pull the power.

  | Check | sudo over SSH | At the box | Sound | Ethernet unplugged | Phone |
  | --- | --- | --- | --- | --- | --- |
  | H1 | no | yes | jack and Sonos | no | no |

  - **H1:** (a) play a show on the Office, then change to This box. Pass: no "offline" before the sound comes, and the FLAC
    badge is gone. (b) While a show plays, choose another one, turn a knob at once, go back to the first show's date and press Select.
    Pass: the first show loads and plays from its first song. (c) Choose another show, turn a knob at once and press Stop.
    Pass: silence, and nothing says it is playing.

## Not in this build

- The untracked drafts `plans/favorite-retry-text`, `quiet-wifi-log`, `steady-tests` and `stuck-favorite`: leave them as they are.
- The names in the sample data, `pyproject.toml`, and the reachability of unit 1 on the Wi-Fi.

## Brief's list (answer each in REPORT.md, in this order)

1. For each of the six faults: what the screen did, what it does now, and the test that shows it.
2. What ends the wait of ruling 1, and what the screen says meanwhile in both looks.
3. Every way to leave a load that is on its way, and what each does to A.
4. Every older test that changed, with the old and the new claim, and every fork taken.
5. The commands for H1.
